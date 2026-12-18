#!/usr/bin/env python3
"""Print, in one call, what a stage agent of the modernize pipeline needs resolved.

A stage agent spends tool calls finding its context, and three things go wrong without help:
its shell does not set `CLAUDE_PLUGIN_ROOT`, so every `${CLAUDE_PLUGIN_ROOT}/...` command in its
card fails as written; it skims `PROJECT_CONFIG.md` instead of reading the keys its stage uses;
and a free-text pre-flight brief once covered only one evidence tier. This script prints, in this
order:

  1. the plugin root, as an absolute path, to use wherever a card says `${CLAUDE_PLUGIN_ROOT}`;
  2. the screen's row of `Screens_Registry.md`;
  3. every `{{KEY}}` the stage's card files use, with its value from `PROJECT_CONFIG.md`
     (`MISSING` when the config declares no such row, `UNFILLED` when it is empty or still the
     placeholder; either stops the stage). With `--worktree <slug>`, the stage's commands
     (`LINT_CMD`, `TEST_CMD`, `FE_LINT_CMD`, `FE_UNIT_TEST_CMD`, `FE_E2E_TEST_CMD`) are printed as the
     `dev_stack.py worktree exec` and `worktree e2e` commands that reach that worktree's containers;
     a command it cannot rewrite with certainty is printed as it is, with the reason; it also says to
     enter the worktree first when the session's host isolates it in one, and, when the docs folder is
     outside the worktree, how a stage writes its documents there;
  4. the evidence tier of the extraction folder, decided as pre-flight step 5 of
     `MASTER_WORKFLOW.md` decides it, with the command that checks it.

It never writes a file, never runs a command (it prints them), and never decides whether a stage
may go on: it resolves, the stage's card and the parent judge. The tier is always printed, not only
for the parent card, so a stage agent that is handed the brief sees the same evidence line.

Console output is UTF-8: stdout and stderr are reconfigured, so a registry cell or a config value
in Japanese is printed as it is. (The sibling `validate_docs.py` keeps its console ASCII and writes
text to a file; this script writes no file, so the console is the only place the values can go.)

Exit status: 0 printed; 2 unusable input (no `PROJECT_CONFIG.md`, no registry, screen not found,
unknown card, a `--worktree` that is not a worktree of the checkout).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dev_stack as ds  # noqa: E402  (a sibling script: the compose line parser and the slug rule)
import screen_decisions as sd  # noqa: E402  (a sibling script: one resolver for the extraction folder)
import screen_record as sr  # noqa: E402  (a sibling script: the registry's table reader)
import validate_docs as vd  # noqa: E402  (a sibling script: config rows and the illustration tokens)

SCRIPTS = Path(__file__).resolve().parent
MODERNIZE = SCRIPTS.parent
PLUGIN_ROOT = MODERNIZE.parent
CARDS = MODERNIZE / "cards"
KEY_RE = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")
REGISTRY_FIELDS = ("screen", "screen_key", "url_segment", "module", "module_prefix", "fe_route",
                   "status_be", "status_fe")
GATE_PHASES = ("phase2", "phase4", "phase5")
DEV_STACK = SCRIPTS / "dev_stack.py"
COMMAND_KEYS = ("LINT_CMD", "TEST_CMD", "FE_LINT_CMD", "FE_UNIT_TEST_CMD", "FE_E2E_TEST_CMD")
# Compose options `worktree exec` has no use for (it allocates no terminal, starts no new container
# and no dependency), and the ones it takes under their short names.
DROPPED_OPTIONS = {"-T", "--no-TTY", "-i", "--interactive", "--rm", "--no-deps"}
CARRIED_OPTIONS = {"-e": "-e", "--env": "-e", "-w": "-w", "--workdir": "-w", "-u": "-u", "--user": "-u"}
COMPOSE_LINE = re.compile(r"^\s*docker[ -]compose\b")
DOCKER_WORD = re.compile(r"\bdocker\b")


class Unusable(Exception):
    """An input the brief cannot be built from. The message says which."""


def card_names() -> list[str]:
    try:
        data = json.loads((CARDS / "cards.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise Unusable(f"cannot read {CARDS / 'cards.json'}: {err}")
    return list(data.get("cards", {}))


def card_files(card: str) -> list[Path]:
    """`<card>.md` and its parts `<card>.2.md`, `<card>.3.md`, ... in part order."""
    parts = []
    for path in CARDS.glob(f"{card}.*md"):
        m = re.fullmatch(re.escape(card) + r"(?:\.(\d+))?\.md", path.name)
        if m:
            parts.append((int(m.group(1) or 1), path))
    return [p for _, p in sorted(parts)]


def card_keys(card: str) -> list[str]:
    keys: set[str] = set()
    for path in card_files(card):
        for key in KEY_RE.findall(path.read_text(encoding="utf-8", errors="replace")):
            if key not in vd.DOC_EXAMPLE_TOKENS and not vd.ROW_TOKEN_RE.match(key):
                keys.add(key)
    return sorted(keys)


def registry(docs: Path, screen: str) -> dict[str, str]:
    path = docs / "Screens_Registry.md"
    if not path.is_file():
        raise Unusable(f"{path} does not exist")
    rows: list[dict[str, str]] = []
    for _, header, data in sr.find_tables(sr.read_text(path).split("\n")):
        if {"screen", "screen_key", "status_be", "status_fe"} <= set(header):
            rows += [{k: sr.plain(v) for k, v in sr.row_dict(header, r).items()} for r in data]
    if not rows:
        raise Unusable(f"{path.name} has no table with screen, screen_key, status_be and status_fe columns")
    wanted = sr.norm(screen)
    mine = [r for r in rows if wanted in (sr.norm(r["screen"]), sr.norm(r["screen_key"]))]
    if not mine:
        raise Unusable(f"{path.name} has no row for `{screen}` (matched against screen and screen_key)")
    if len(mine) > 1:
        raise Unusable(f"{path.name} has more than one row for `{screen}`")
    return {f: mine[0].get(f, "") for f in REGISTRY_FIELDS}


def config(docs: Path, keys: list[str]) -> tuple[dict[str, str], str]:
    path = docs / "PROJECT_CONFIG.md"
    if not path.is_file():
        raise Unusable(f"{path} does not exist")
    text = vd.read(str(path))
    declared, unfilled = vd.parse_config_keys(text), vd.unfilled_config_keys(text)
    out = {}
    for key in keys:
        if key not in declared:
            out[key] = "MISSING"
        elif key in unfilled:
            out[key] = "UNFILLED"
        else:
            out[key] = vd.config_value(text, key)
    return out, text


def evidence(run_value: str, plugin_root: Path) -> dict:
    ak = str(plugin_root / "scripts" / "ak.py")
    if not run_value or run_value.lower().startswith("n/a"):
        return {"tier": "none", "run_dir": None, "note": "AK_RUN_DIR is n/a: no extraction to read"}
    run = sd.resolve_run_dir(run_value)
    if run is None or not run.is_dir():
        return {"tier": "none", "run_dir": str(run), "note": "the extraction folder does not exist"}
    base: dict = {"run_dir": str(run)}
    state, lock, manifest = run / "run-state.json", run / "extraction.lock.json", run / "manifest.yaml"
    if state.is_file():
        try:
            gates = (json.loads(state.read_text(encoding="utf-8-sig")).get("phase_gates") or {})
        except (OSError, ValueError):
            gates = {}
        return {**base, "tier": "phase_gates", "phase_gates": {p: gates.get(p, "absent") for p in GATE_PHASES}}
    if lock.is_file():
        try:
            data = json.loads(lock.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            data = {}
        workspace = data.get("workspace") or "<workspace>"
        check = (f'python "{plugin_root / "modernize" / "scripts" / "sync_extraction.py"}" --workspace "{workspace}" '
                 f'--repo "{run.parent}" --to "{run.name}" --check')
        return {**base, "tier": "lock", "phases": data.get("phases") or {}, "check_command": check}
    if manifest.is_file() and (run / "output").is_dir():
        return {**base, "tier": "conformance",
                "command": f'python "{ak}" conformance --outputs {run / "output"}'}
    return {**base, "tier": "none", "note": "no run-state.json, extraction.lock.json or manifest.yaml beside output/"}


def main_checkout_of(path: Path) -> Path | None:
    """The main checkout holding `path`, read from the files (this script runs no command): the
    nearest `.git` folder's parent, or, from inside a worktree, the parent of the `.git` folder its
    `.git` file points into (`gitdir: <main>/.git/worktrees/<name>`). None when it cannot tell."""
    for folder in (path, *path.parents):
        marker = folder / ".git"
        if marker.is_dir():
            return folder
        if marker.is_file():
            try:
                text = marker.read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                return None
            if not text.startswith("gitdir:"):
                return None
            target = Path(text.split(":", 1)[1].strip())
            target = target if target.is_absolute() else (folder / target).resolve()
            if target.parent.name == "worktrees" and target.parent.parent.name == ".git":
                return target.parent.parent.parent
            return None
    return None


def worktree_paths(docs: Path, repo: str | None, slug: str) -> tuple[Path, Path]:
    """(main checkout, worktree folder); Unusable, with what to do, when there is none."""
    if not ds.SLUG_RE.match(slug):
        raise Unusable(f"--worktree {slug!r}: use 1-40 lower-case letters, digits and '-'")
    where = Path(repo or docs).resolve()
    main = main_checkout_of(where)
    if main is None:
        raise Unusable(f"--worktree {slug}: {where} is not inside a git checkout; pass --repo <main checkout>")
    tree = main / ds.WORKTREES_DIR / slug
    if not tree.is_dir():
        raise Unusable(f"--worktree {slug}: no worktree at {tree}; run dev_stack.py worktree up <branch> --name {slug} first")
    return main, tree


# A whole argument `<name>`: the placeholder the config template asks for (`<module_path>`,
# `<backend service>` is two words and stays shell syntax). The agent that runs the line fills it in.
PLACEHOLDER = re.compile(r"<[A-Za-z][A-Za-z0-9_-]*>")


def placeholder_at(value: str, i: int) -> int:
    """The length of a `<name>` placeholder that is a whole argument at `value[i]`, else 0."""
    match = PLACEHOLDER.match(value, i)
    if not match or (i and not value[i - 1].isspace()):
        return 0
    end = match.end()
    return end - i if end == len(value) or value[end].isspace() else 0


def shell_syntax(value: str) -> str | None:
    """What in `value` a shell reads before the command starts (a pipe, a redirect, a command list,
    an expansion, a glob), or None. Quoting the words again would change what such a line does. A
    whole `<name>` argument is a placeholder, not a redirect."""
    quote = ""
    i = 0
    while i < len(value):
        ch = value[i]
        if not quote and ch == "<" and (size := placeholder_at(value, i)):
            i += size
            continue
        if quote == "'":
            quote = "" if ch == "'" else quote
        elif ch == "\\":
            i += 1
        elif quote == '"':
            if ch == '"':
                quote = ""
            elif ch in "$`":
                return "an expansion ($ or a backtick)"
        elif ch in "'\"":
            quote = ch
        elif ch in "|&;<>()\n":
            return "a pipe, a redirect or a command list"
        elif ch in "$`":
            return "an expansion ($ or a backtick)"
        elif ch in "*?[{~#":
            return f"the shell character {ch!r}"
        i += 1
    return None


def printed_word(word: str) -> str:
    """One word of a printed command: a `<name>` placeholder as it is, so the agent that fills it in
    sees it (quoted, it would look like the value); any other word quoted for a POSIX shell."""
    return word if PLACEHOLDER.fullmatch(word) else shlex.quote(word)


def quoted_path(path: Path | str) -> str:
    """The path in double quotes, as the other commands of the brief print one; a path a double
    quote would not protect is quoted the POSIX way."""
    text = str(path)
    return shlex.quote(text) if any(c in text for c in '"$`') else f'"{text}"'


def kept(value: str, why: str) -> tuple[str, str]:
    """The command as it is, and the reason, with the warning a compose or docker line needs: run as
    it is, it reaches the main stack's containers."""
    if COMPOSE_LINE.match(value) or DOCKER_WORD.search(value):
        why += "; a docker line run as it is reaches the main stack's containers, not the worktree's"
    return value, why


def worktree_command(key: str, value: str, slug: str, main: Path) -> tuple[str, str]:
    """(the command that reaches the worktree's containers, "") or (the value as it is, why it was kept)."""
    try:
        parsed = ds.parse_compose_command(value, key)
    except (ds.WorktreeError, ValueError):
        return kept(value, "not a docker compose exec or run line; run it from the worktree folder")
    syntax = shell_syntax(value)
    if syntax:
        return kept(value, f"the line has {syntax}, which re-quoting would change")
    head = f"python {quoted_path(DEV_STACK)} worktree"
    where = f"{slug} --repo {quoted_path(main)}"
    if key == "FE_E2E_TEST_CMD":
        # Ends in `--`: FE_E2E_SPEC_ARGS `append` and `after --` both put their words after it.
        return f"{head} e2e {where} --", ""
    carried: list[str] = []
    words, i = parsed["options"], 0
    while i < len(words):
        word = words[i]
        name, eq, inline = word.partition("=")
        if word in DROPPED_OPTIONS:
            i += 1
            continue
        if word in CARRIED_OPTIONS and i + 1 < len(words):
            flag, given, i = CARRIED_OPTIONS[word], words[i + 1], i + 2
        elif eq and name in ("--env", "--workdir", "--user"):
            flag, given, i = CARRIED_OPTIONS[name], inline, i + 1
        else:
            return kept(value, f"option {word} has no worktree equivalent")
        if flag == "-e":
            valid = bool(ds.ENV_NAME_RE.match(given.partition("=")[0])) and "=" in given
        else:
            valid = bool(given) and not given.startswith("-")
        if not valid:
            return kept(value, f"option {flag} {given} is not a form worktree exec takes")
        carried += [flag, shlex.quote(given)]
    if not parsed["command"]:
        return kept(value, "the line names no command after the service")
    command = " ".join(printed_word(w) for w in parsed["command"])
    return " ".join([f"{head} exec {where} --service {shlex.quote(parsed['service'])}", *carried, "--", command]), ""


def build(args: argparse.Namespace) -> dict:
    if args.stage not in card_names():
        raise Unusable(f"unknown card `{args.stage}`; the cards are: {', '.join(card_names())}")
    docs = Path(args.docs)
    if not docs.is_dir():
        raise Unusable(f"{docs} is not a folder")
    row = registry(docs, args.screen)
    values, _ = config(docs, card_keys(args.stage) + ["AK_RUN_DIR"])
    run_value = args.ak or os.environ.get("AK_RUN_DIR", "").strip() or values.get("AK_RUN_DIR", "")
    if run_value in ("MISSING", "UNFILLED"):
        run_value = ""
    shown = {k: v for k, v in values.items() if k in card_keys(args.stage)}
    brief = {
        "plugin_root": str(PLUGIN_ROOT),
        "stage": args.stage,
        "registry": row,
        "config": shown,
        "stopped_by": sorted(k for k, v in shown.items() if v in ("MISSING", "UNFILLED")),
        "evidence": evidence(run_value, PLUGIN_ROOT),
    }
    if args.worktree:
        main, tree = worktree_paths(docs, args.repo, args.worktree)
        rewritten: dict[str, str] = {}
        not_rewritten: dict[str, str] = {}
        for key in COMMAND_KEYS:
            value = shown.get(key, "MISSING")
            if value in ("MISSING", "UNFILLED") or value.lower().startswith("n/a"):
                continue
            new, why = worktree_command(key, value, args.worktree, main)
            if why:
                not_rewritten[key] = why
            else:
                rewritten[key] = value
            shown[key] = new
        docs_resolved = docs.resolve()
        brief["worktree"] = {"slug": args.worktree, "dir": str(tree), "main": str(main),
                             "docs": str(docs_resolved), "docs_outside": not docs_resolved.is_relative_to(tree),
                             "rewritten": rewritten, "kept": not_rewritten}
    return brief


def render(brief: dict) -> str:
    out = ["# Plugin root", brief["plugin_root"],
           "Use this path wherever a card says ${CLAUDE_PLUGIN_ROOT}.", "",
           "# Registry row"]
    out += [f"{k} = {v}" for k, v in brief["registry"].items()]
    out += ["", f"# Config for stage {brief['stage']}"]
    out += [f"{k} = {v}" for k, v in brief["config"].items()] or ["(the card uses no config key)"]
    out.append("A MISSING or UNFILLED key stops the stage." +
               (f" Stopped now by: {', '.join(brief['stopped_by'])}." if brief["stopped_by"] else ""))
    wt = brief.get("worktree")
    if wt:
        out += ["", "# Worktree", f"WORKTREE = {wt['slug']}", f"WORKTREE_DIR = {wt['dir']}",
                "A command with a `rewritten from` line below runs in this worktree's containers "
                "(dev_stack.py worktree exec / e2e). A kept command is printed as configured: read its "
                "reason before you run it. A `<name>` argument is a placeholder: replace it with a value. "
                "Edit and commit inside WORKTREE_DIR. If your session runs in a worktree its host made "
                "(Claude Code: EnterWorktree), enter WORKTREE_DIR first: the host refuses edits outside the "
                "worktree a session is in, and an agent dispatched from it needs the same step."]
        if wt.get("docs_outside"):
            out.append(f"DOCS = {wt['docs']} is outside WORKTREE_DIR: write its documents with the kit's scripts or "
                       "the shell, or write a scratch copy for the parent to move there, and run the gates on the final path.")
        out += [f"{k}: rewritten from: {v}" for k, v in wt["rewritten"].items()]
        out += [f"{k}: kept: {v}" for k, v in wt["kept"].items()]
    ev = brief["evidence"]
    out += ["", "# Evidence tier", f"tier = {ev['tier']}"]
    if ev.get("run_dir"):
        out.append(f"run dir = {ev['run_dir']}")
    for phase, status in (ev.get("phase_gates") or {}).items():
        out.append(f"{phase} = {status}")
    if "phases" in ev:
        out.append("phases = " + ", ".join(f"{k}: {v}" for k, v in ev["phases"].items()))
    for label, name in (("check", "check_command"), ("command", "command")):
        if ev.get(name):
            out.append(f"{label}: {ev[name]}")
    if ev.get("note"):
        out.append(ev["note"])
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Print what a modernize stage agent needs resolved, in one call.")
    ap.add_argument("--docs", required=True, help="the project's docs folder (PROJECT_CONFIG.md, Screens_Registry.md)")
    ap.add_argument("--screen", required=True, help="the screen name or its screen_key")
    ap.add_argument("--stage", required=True, help="a card name from modernize/cards/cards.json")
    ap.add_argument("--ak", help="the extraction folder (default: AK_RUN_DIR from the environment, then the config)")
    ap.add_argument("--worktree", metavar="SLUG",
                    help="the worktree slug when the screen's code is in a worktree (dev_stack.py worktree up): "
                         "the stage's commands are printed to run in its containers")
    ap.add_argument("--repo", help="the main checkout or a worktree of it, for --worktree (default: the --docs folder)")
    ap.add_argument("--json", action="store_true", help="print the brief as one JSON object")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        brief = build(args)
    except Unusable as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(brief, ensure_ascii=False, indent=1) + "\n" if args.json else render(brief))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
