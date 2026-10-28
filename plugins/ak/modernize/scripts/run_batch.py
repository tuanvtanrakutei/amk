#!/usr/bin/env python3
"""Run the groups of a planned batch unattended, one headless `claude -p` session each.

`plan_batch.py` writes `batch.json` and one envelope per group. Until now the parent
started every group by hand and judged each by reading its final message. This script
starts them, bounded by `--max-parallel`, and records what happened to each:

    claude -p --output-format json --model M --max-budget-usd B --permission-mode P
           [--add-dir D ...] --allowedTools T ...      (working directory: the repo)

The prompt goes in on stdin, from `logs/<group>.prompt.md`: it is the group agent prompt
(`modernize/templates/group-agent-prompt.md`, `${CLAUDE_PLUGIN_ROOT}` replaced by the real
path, because a headless session does not expand it) followed by a short block naming the
envelope, saying that nobody can be asked a question, where the handoffs go, and that the
stage agents may be dispatched or the stages run inline from the cards. Stdin keeps a
multi-line prompt out of the command line, where a Windows `.cmd` launcher would mangle it.

Success is read from the JSON on stdout and never from the exit code. Measured with
claude 2.1.290: a run that exhausted its budget printed
`{"is_error": true, "subtype": "error_max_budget_usd", "terminal_reason": "budget_exhausted",
"total_cost_usd": 0.151, ...}` and exited 0. A group is therefore

  finished     stdout is one JSON object, `is_error` is false, exit code 0
  budget       `is_error` true and the subtype says the budget ran out
  failed       any other `is_error`, unparseable stdout, a non-zero exit, a launch error
  timeout      `--timeout-min` passed; the process tree was killed
  not_started  excluded by `--only`

Cost. A session with no work already costs about $0.15 (some 46K tokens of system prompt,
plugins and tools) and uses the user's configured model unless told otherwise (an Opus
here). That is why `--model` defaults to `sonnet` and `--budget-usd` (per group, not per
batch) to a generous 10: a small budget is spent before the first card is read.

The default tool list is NOT a sandbox. It lets the session read, write and edit anywhere
its working directory and `--add-dir` folders reach, and run the envelope's
`commands_allowed`, the lock wrapper and the kit's own `screen_*.py`, `stack_lock.py` and
`dev_stack.py`. Write scope (`write_paths`) is enforced after the fact, by
`collect_batch.py --repo`, which compares what changed with what each group was allowed.
Override the list with `--allowed-tools`.

When any group ran, `collect_batch.py` is run on the batch (it writes `report.md` and
`report.json`) and its summary printed; its exit status does not change this script's.
This script never writes the registry or the issue log and never prompts.

Output: `run.json` in the batch folder (written atomically) and a table; `--json` prints
the `run.json` content alone. `--dry-run` prints each command, the start of each prompt
and the sum of the budgets, and spawns nothing. Exit status: 0 every group finished,
1 any group did not, 2 unusable input (no `batch.json`, a group without an envelope, an
unknown `--only`, `claude` not found).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
PLUGIN_ROOT = SCRIPTS.parents[1]
PROMPT_TEMPLATE = PLUGIN_ROOT / "modernize" / "templates" / "group-agent-prompt.md"
ROOT_VAR = "${CLAUDE_PLUGIN_ROOT}"
BASE_TOOLS = ("Read", "Write", "Edit", "Glob", "Grep", "Agent")
KIT_SCRIPTS = ("stack_lock.py", "dev_stack.py")
BUDGET_SUBTYPE = "error_max_budget_usd"
BUDGET_REASON = "budget_exhausted"
STATUSES = ("finished", "failed", "budget", "timeout", "not_started")


class Unusable(Exception):
    """Input the run cannot start from (exit status 2)."""


def posix(path: str | Path) -> str:
    return str(path).replace("\\", "/")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sub_root(text: str) -> str:
    return text.replace(ROOT_VAR, posix(PLUGIN_ROOT))


def read_json(path: Path, what: str) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise Unusable(f"cannot read {what} {path}: {exc}") from exc
    except ValueError as exc:
        raise Unusable(f"{what} {path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise Unusable(f"{what} {path} is not a JSON object")
    return data


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
            out.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def safe_name(group_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.+-]", "_", group_id)


def resolve_claude(explicit: str | None, dry_run: bool) -> list[str]:
    """The argv prefix that starts claude. A `.py` is run by this interpreter (test fakes)."""
    if explicit:
        found = explicit if Path(explicit).is_file() else shutil.which(explicit)
        if not found:
            raise Unusable(f"--claude {explicit}: no such file")
    else:
        found = shutil.which("claude")
        if not found:
            if dry_run:
                print("note: claude was not found on PATH; the commands below say `claude`", file=sys.stderr)
                return ["claude"]
            raise Unusable("claude was not found on PATH (pass --claude PATH)")
    if found.lower().endswith(".py"):
        return [sys.executable, found]
    return [found]


# ---------------------------------------------------------------- tools and folders


def bash_rule(prefix: str) -> str:
    return f"Bash({prefix}:*)"


def default_tools(envelope: dict) -> list[str]:
    """Claude Code allow rules for one group: file tools, its commands, the kit's scripts."""
    tools = list(BASE_TOOLS)
    prefixes: list[str] = []
    for command in envelope.get("commands_allowed") or []:
        command = sub_root(str(command)).strip()
        if command and command.lower() != "n/a":
            prefixes.append(command)
    wrap = [sub_root(str(part)) for part in (envelope.get("stack_lock") or {}).get("wrap") or []]
    interpreter = wrap[0] if wrap else "python"
    for index, part in enumerate(wrap):
        if posix(part).endswith("stack_lock.py"):
            prefixes.append(" ".join(wrap[: index + 1]))
            break
    scripts = SCRIPTS
    gate_scripts = sorted(path.name for path in scripts.glob("screen_*.py"))
    for name in (*gate_scripts, *KIT_SCRIPTS):
        prefixes.append(f"{interpreter} {posix(scripts / name)}")
    for prefix in prefixes:
        rule = bash_rule(prefix)
        if rule not in tools:
            tools.append(rule)
    return tools


def inside(path: Path, folder: Path) -> bool:
    try:
        path.resolve().relative_to(folder.resolve())
    except ValueError:
        return False
    return True


def extra_dirs(repo: Path, envelope: dict, batch_dir: Path, docs_dir: str | None) -> list[str]:
    """Folders outside the repo the group has to reach: the plugin (cards), docs, its paths."""
    wanted: list[Path] = [PLUGIN_ROOT, batch_dir]
    if docs_dir:
        wanted.append(Path(docs_dir))
    for key in ("input_paths", "write_paths"):
        for raw in envelope.get(key) or []:
            raw = sub_root(str(raw))
            if not raw or raw.startswith("{{"):
                continue
            path = Path(raw)
            wanted.append(path if raw.endswith(("/", "\\")) or path.is_dir() else path.parent)
    chosen: list[Path] = []
    for path in wanted:
        if inside(path, repo) or any(inside(path, kept) for kept in chosen):
            continue
        chosen = [kept for kept in chosen if not inside(kept, path)]
        chosen.append(path)
    return sorted({str(path) for path in chosen})


# ---------------------------------------------------------------- prompt and command


def build_prompt(group: dict, envelope_path: Path) -> str:
    template = PROMPT_TEMPLATE.read_text(encoding="utf-8")
    block = f"""

## This run

You are running headless (`claude -p`): nobody is there to answer a question, so never ask one.
A HIGH finding, a missing input or a write outside `write_paths` goes in the handoff as
described above, and you continue with the next screen.

- Group: {group['id']}
- Envelope: {posix(envelope_path)}
- CLAUDE_PLUGIN_ROOT is {posix(PLUGIN_ROOT)}. Wherever the envelope or a card says
  `${{CLAUDE_PLUGIN_ROOT}}`, read it as that path.
- Write one handoff per screen at the envelope's `handoff_path`, replacing `{{screen_key}}`
  with the screen's key, as the last thing you do for that screen, even when it is blocked.
- Stop after the stage in `stops_after`. Run the commands of the stages named in
  `stack_lock.stages` through `stack_lock.wrap`.
- You may dispatch the stage agents (for example `ak:backend-coder`) with the Agent tool, or
  run the stages yourself from the cards. A stage agent writes inside the same
  `write_paths` and no further.
"""
    return sub_root(template).rstrip("\n") + block


def build_command(claude: list[str], args: argparse.Namespace, tools: list[str], add_dirs: list[str]) -> list[str]:
    command = [*claude, "-p", "--output-format", "json", "--model", args.model,
               "--max-budget-usd", f"{args.budget_usd:g}", "--permission-mode", args.permission_mode]
    if add_dirs:
        command += ["--add-dir", *add_dirs]
    command += ["--allowedTools", *tools]
    return command


# ---------------------------------------------------------------- running one group


class Runner:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.procs: set[subprocess.Popen] = set()
        self.stop = False

    def add(self, proc: subprocess.Popen) -> None:
        with self.lock:
            self.procs.add(proc)

    def remove(self, proc: subprocess.Popen) -> None:
        with self.lock:
            self.procs.discard(proc)

    def kill_all(self) -> None:
        with self.lock:
            self.stop = True
            procs = list(self.procs)
        for proc in procs:
            kill_tree(proc)


def kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, ProcessLookupError):
        pass
    try:
        proc.kill()
    except OSError:
        pass


def result_row(group_id: str, status: str, **fields) -> dict:
    row = {"id": group_id, "status": status, "subtype": None, "terminal_reason": None, "is_error": None,
           "cost_usd": None, "duration_s": None, "session_id": None, "log": None, "returncode": None}
    row.update(fields)
    return row


def judge(parsed: dict | None, returncode: int | None) -> tuple[str, str | None]:
    """Status and, when the JSON gave none, a reason. Never looks at the exit code alone."""
    if parsed is None:
        return "failed", "unparseable_stdout"
    if parsed.get("is_error") is True:
        if parsed.get("subtype") == BUDGET_SUBTYPE or parsed.get("terminal_reason") == BUDGET_REASON:
            return "budget", None
        return "failed", None
    if parsed.get("is_error") is not False:
        return "failed", "no_is_error_field"
    if returncode != 0:
        return "failed", "nonzero_exit"
    return "finished", None


def run_group(group: dict, command: list[str], prompt: str, cwd: Path, batch_dir: Path,
              timeout_s: float, runner: Runner) -> dict:
    if runner.stop:
        return result_row(group["id"], "not_started", terminal_reason="interrupted")
    name = safe_name(group["id"])
    logs = batch_dir / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    log_rel = f"logs/{name}.json"
    prompt_file = logs / f"{name}.prompt.md"
    prompt_file.write_text(prompt, encoding="utf-8", newline="\n")
    started = time.monotonic()
    try:
        with open(prompt_file, "rb") as stdin, open(batch_dir / log_rel, "wb") as out, \
                open(logs / f"{name}.err", "wb") as err:
            kwargs = {"start_new_session": True} if os.name != "nt" else {}
            proc = subprocess.Popen(command, cwd=cwd, stdin=stdin, stdout=out, stderr=err, **kwargs)
            runner.add(proc)
            timed_out = False
            try:
                proc.wait(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                timed_out = True
                kill_tree(proc)
                proc.wait()
            finally:
                runner.remove(proc)
    except OSError as exc:
        return result_row(group["id"], "failed", terminal_reason="spawn_error", log=log_rel,
                          duration_s=round(time.monotonic() - started, 2),
                          subtype=str(exc))
    duration = round(time.monotonic() - started, 2)
    base = {"log": log_rel, "returncode": proc.returncode, "duration_s": duration}
    if timed_out:
        return result_row(group["id"], "timeout", terminal_reason="timeout", **base)
    if runner.stop:
        return result_row(group["id"], "failed", terminal_reason="interrupted", **base)
    text = (batch_dir / log_rel).read_text(encoding="utf-8", errors="replace")
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if not isinstance(parsed, dict):
        parsed = None
    status, reason = judge(parsed, proc.returncode)
    info = parsed or {}
    cost = info.get("total_cost_usd")
    return result_row(
        group["id"], status, subtype=info.get("subtype"),
        terminal_reason=info.get("terminal_reason") or reason,
        is_error=info.get("is_error") if isinstance(info.get("is_error"), bool) else None,
        cost_usd=cost if isinstance(cost, (int, float)) and not isinstance(cost, bool) else None,
        session_id=info.get("session_id"), **base)


# ---------------------------------------------------------------- batch


def load_batch(batch_dir: Path) -> tuple[dict, Path]:
    batch = read_json(batch_dir / "batch.json", "batch.json")
    groups = batch.get("groups")
    if not isinstance(groups, list) or not groups:
        raise Unusable("batch.json has no groups")
    repo = Path(str(batch.get("repo") or ""))
    if not repo.is_dir():
        raise Unusable(f"batch.json repo {repo} is not a folder")
    return batch, repo


def select_groups(batch: dict, only: list[str]) -> list[dict]:
    ids = [group["id"] for group in batch["groups"]]
    unknown = [name for name in only if name not in ids]
    if unknown:
        raise Unusable(f"--only names no group of the batch: {', '.join(unknown)} (groups: {', '.join(ids)})")
    return [group for group in batch["groups"] if not only or group["id"] in only]


def prepare(batch: dict, repo: Path, batch_dir: Path, selected: list[dict], args, claude: list[str]) -> list[dict]:
    plans = []
    for group in selected:
        envelope_path = batch_dir / group["envelope"]
        envelope = read_json(envelope_path, f"envelope of group {group['id']}")
        tools = args.allowed_tools if args.allowed_tools else default_tools(envelope)
        add_dirs = extra_dirs(repo, envelope, batch_dir, batch.get("docs_dir"))
        prompt = build_prompt(group, envelope_path)
        plans.append({"group": group, "command": build_command(claude, args, tools, add_dirs), "prompt": prompt})
    return plans


def split_tools(values: list[str] | None) -> list[str]:
    tools: list[str] = []
    for value in values or []:
        tools += [part for part in re.split(r"[,\s]+(?![^()]*\))", value.strip()) if part]
    return tools


def dry_run(plans: list[dict], args) -> int:
    total = args.budget_usd * len(plans)
    if args.json:
        print(json.dumps({"dry_run": True, "total_budget_usd": round(total, 4), "groups": [
            {"id": plan["group"]["id"], "command": plan["command"], "budget_usd": args.budget_usd,
             "prompt_start": " ".join(plan["prompt"].split())[:80], "prompt_chars": len(plan["prompt"])}
            for plan in plans]}, indent=2, ensure_ascii=False))
        return 0
    for plan in plans:
        print(f"group {plan['group']['id']}")
        print("  " + shlex.join(plan["command"]))
        print(f"  prompt on stdin, {len(plan['prompt'])} chars: {' '.join(plan['prompt'].split())[:80]}")
    print(f"{len(plans)} group(s), budget {args.budget_usd:g} each, {total:g} in all; nothing was started")
    return 0


def table(rows: list[dict]) -> str:
    lines = [f"{'group':<24}{'status':<13}{'cost':>8}{'seconds':>9}  reason"]
    for row in rows:
        cost = "" if row["cost_usd"] is None else f"{row['cost_usd']:.3f}"
        secs = "" if row["duration_s"] is None else f"{row['duration_s']:.0f}"
        reason = row["terminal_reason"] or row["subtype"] or ""
        lines.append(f"{row['id']:<24}{row['status']:<13}{cost:>8}{secs:>9}  {reason}")
    return "\n".join(lines)


def collect(batch_dir: Path, repo: Path, json_mode: bool) -> None:
    script = SCRIPTS / "collect_batch.py"
    if not script.is_file():
        print("note: collect_batch.py is not present; the batch was not collected", file=sys.stderr)
        return
    done = subprocess.run([sys.executable, str(script), "--batch", str(batch_dir), "--repo", str(repo), "--write"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    text = (done.stdout or "") + (done.stderr or "")
    print(text, end="" if text.endswith("\n") or not text else "\n", file=sys.stderr if json_mode else sys.stdout)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run each group of a planned batch as one headless `claude -p` session. "
        "A session costs about $0.15 before any work, so --model defaults to sonnet and "
        "--budget-usd (per group) to 10.")
    parser.add_argument("--batch", required=True, help="the batch folder (holds batch.json)")
    parser.add_argument("--max-parallel", type=int, default=3, help="groups running at once (default 3)")
    parser.add_argument("--model", default="sonnet", help="model for every group (default sonnet)")
    parser.add_argument("--budget-usd", type=float, default=10.0,
                        help="--max-budget-usd of each group's session (default 10; start-up alone is ~0.15)")
    parser.add_argument("--timeout-min", type=float, default=120.0, help="kill a group after this many minutes")
    parser.add_argument("--permission-mode", default="acceptEdits", help="claude --permission-mode (default acceptEdits)")
    parser.add_argument("--allowed-tools", nargs="+", metavar="TOOL",
                        help="replace the default tool list (comma or space separated; not a sandbox)")
    parser.add_argument("--only", action="append", default=[], metavar="GROUP", help="run only this group (repeatable)")
    parser.add_argument("--claude", help="path to claude (a .py is run with this interpreter)")
    parser.add_argument("--dry-run", action="store_true", help="print the commands and the budget; start nothing")
    parser.add_argument("--json", action="store_true", help="print run.json (or the dry-run plan) as JSON")
    args = parser.parse_args(argv)
    args.allowed_tools = split_tools(args.allowed_tools)
    if args.max_parallel < 1 or args.budget_usd <= 0 or args.timeout_min <= 0:
        print("error: --max-parallel, --budget-usd and --timeout-min must be positive", file=sys.stderr)
        return 2

    batch_dir = Path(args.batch).resolve()
    try:
        batch, repo = load_batch(batch_dir)
        selected = select_groups(batch, args.only)
        claude = resolve_claude(args.claude, args.dry_run)
        plans = prepare(batch, repo, batch_dir, selected, args, claude)
    except Unusable as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.dry_run:
        return dry_run(plans, args)

    started = now_iso()
    runner = Runner()
    results: dict[str, dict] = {}
    timeout_s = args.timeout_min * 60

    def work(plan: dict) -> None:
        results[plan["group"]["id"]] = run_group(plan["group"], plan["command"], plan["prompt"], repo,
                                                 batch_dir, timeout_s, runner)

    pool = ThreadPoolExecutor(max_workers=args.max_parallel)
    futures = [pool.submit(work, plan) for plan in plans]
    try:
        for future in futures:
            future.result()
    except KeyboardInterrupt:
        runner.kill_all()
        pool.shutdown(wait=True, cancel_futures=True)
    else:
        pool.shutdown(wait=True)

    rows = [results.get(group["id"]) or result_row(group["id"], "not_started") for group in batch["groups"]]
    costs = [row["cost_usd"] for row in rows if row["cost_usd"] is not None]
    run = {"batch_id": batch.get("batch_id"), "started": started, "finished": now_iso(), "groups": rows,
           "total_cost_usd": round(sum(costs), 6)}
    write_atomic(batch_dir / "run.json", json.dumps(run, indent=2, ensure_ascii=False) + "\n")

    if args.json:
        print(json.dumps(run, indent=2, ensure_ascii=False))
    else:
        print(table(rows))
        print(f"total cost {run['total_cost_usd']:.3f} USD; run.json written to {batch_dir / 'run.json'}")
    if any(row["status"] != "not_started" for row in rows):
        collect(batch_dir, repo, args.json)
    return 0 if all(row["status"] == "finished" for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
