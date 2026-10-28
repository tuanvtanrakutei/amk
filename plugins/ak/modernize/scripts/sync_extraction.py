#!/usr/bin/env python3
"""Copy into the repository only what the modernize half reads from the extraction workspace.

The investigation workspace is local to one machine; a teammate who clones the repository does
not have it. Copying the whole `output/` into the repository fixes that but ships ~1 MB nobody
reads and nothing says which copy is current. This script copies the small set the modernize
half actually opens, in the workspace's own layout (so every existing reader works by setting
`AK_RUN_DIR` to `<repo>/<to>`), and records a digest of each file plus the phase verdicts in
`extraction.lock.json`, which makes "is the copy current" a command instead of a guess.

Copied, each with the reader that needs it:

  manifest.yaml                        bootstrap (app id and name, `is_workspace`)
  output/registers/*_Identifiers.json  screen_scope.py, screen_decisions.py, screen_rule_ids.py,
                                       workspace_inventory.py
  output/registers/*_Evidence.json     screen_scope.py (gate G1)
  output/registers/*_DecisionQueue.json  screen_decisions.py, screen_scope.py, review_queue.py
  output/registers/*_Errata.json       review_queue.py
  output/registers/*_ToBe.json         the screen plan and review skills
  output/registers/*_ScreenModel.json  workspace_inventory.py, the screen plan skill
  output/*_TraceabilityMatrix.csv      screen_scope.py, screen_decisions.py
  output/*_Wireframes.html             the screen plan skill (the reviewer's page)
  output/*_Phase2_ScreenAnalysis_*.md  scan_phase2_inventory.py (the bootstrap inventory)

Never copied: `input/`, `.ak/`, the phase 1, 3, 4 and 5 narratives, the catalogues, references,
question list, decisions page, errata page, and any register nobody reads. `run-state.json` is
not copied either: its content that matters (the phase verdicts) goes into the lock, because
pre-flight step 5 needs the verdicts and the copy does not hold the documents conformance would
judge.

The lock (`<to>/extraction.lock.json`, LF, no timestamps, so the same workspace state gives the
same bytes):

  {"version": 1, "workspace": "<as given>", "app_id": "...", "synced_by": "sync_extraction.py",
   "files": {"<path relative to <to>>": "<sha256>"},
   "phases": {"1": "PUBLISHED|REJECTED|NOT_REQUESTED", ...}, "phase_source": "run-state|conformance"}

Phase verdicts: the workspace's `run-state.json` `phase_gates` when it exists; otherwise
`ak.py conformance --outputs <workspace>/output --json` (a phase document with a failing check is
REJECTED, one that passes PUBLISHED, no document NOT_REQUESTED).

Without --check it replaces changed files, removes files the previous lock listed that are no
longer in the set (and only those: a file the lock does not list is never deleted, it is
reported as kept), writes the lock and prints copied / unchanged / removed / kept. With --check
it writes nothing and lists every difference.

Usage:
  python sync_extraction.py --workspace DIR --repo DIR [--to extraction] [--check] [--json]

Exit status: 0 done / current, 1 --check found the copy stale, 2 unusable (no workspace or
manifest, the repository is not a git repository, `--to` is not a folder inside the repository,
the phase verdicts could not be determined).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

LOCK_NAME = "extraction.lock.json"
LOCK_VERSION = 1
SYNCED_BY = "sync_extraction.py"
PHASES = ("1", "2", "3", "4", "5")

REGISTER_SUFFIXES = ("Identifiers", "Evidence", "DecisionQueue", "Errata", "ToBe", "ScreenModel")
OUTPUT_PATTERNS = ("*_TraceabilityMatrix.csv", "*_Wireframes.html", "*_Phase2_ScreenAnalysis_*.md")


class Unusable(Exception):
    """The request cannot be carried out; the message says why."""


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def copy_set(workspace: Path) -> dict[str, Path]:
    """Relative posix path under the workspace -> source file, for everything modernize reads."""
    found: dict[str, Path] = {}
    manifest = workspace / "manifest.yaml"
    if manifest.is_file():
        found["manifest.yaml"] = manifest
    registers = workspace / "output" / "registers"
    if registers.is_dir():
        for suffix in REGISTER_SUFFIXES:
            for path in sorted(registers.glob(f"*_{suffix}.json")):
                found[f"output/registers/{path.name}"] = path
    output = workspace / "output"
    if output.is_dir():
        for pattern in OUTPUT_PATTERNS:
            for path in sorted(output.glob(pattern)):
                if path.is_file():
                    found[f"output/{path.name}"] = path
    return dict(sorted(found.items()))


def app_id_of(workspace: Path, files: dict[str, Path]) -> str:
    text = (workspace / "manifest.yaml").read_text(encoding="utf-8", errors="replace")
    match = re.search(r"^app:[ \t]*\n(?:[ \t]+[^\n]*\n)*?[ \t]+id:[ \t]*['\"]?([^'\"\s#]+)", text + "\n", re.M)
    if match:
        return match.group(1)
    for rel in files:
        if "_" in Path(rel).name and rel.startswith("output/"):
            return Path(rel).name.split("_", 1)[0]
    return ""


def verdicts_from_run_state(state: dict) -> dict[str, str]:
    gates = state.get("phase_gates") or {}
    out = {p: "NOT_REQUESTED" for p in PHASES}
    for key, value in gates.items():
        number = re.sub(r"^phase[ _-]*", "", str(key).strip(), flags=re.I)
        if number in out:
            out[number] = str(value).strip().upper() or "NOT_REQUESTED"
    return out


def verdicts_from_conformance(report: dict) -> dict[str, str]:
    out = {p: "NOT_REQUESTED" for p in PHASES}
    for phase in report.get("phases") or []:
        number = str(phase.get("phase"))
        if number not in out or not phase.get("document"):
            continue
        failed = any(c.get("status") == "FAIL" for c in phase.get("checks") or [])
        out[number] = "REJECTED" if failed else "PUBLISHED"
    return out


def run_conformance(workspace: Path) -> dict:
    ak = Path(__file__).resolve().parents[2] / "scripts" / "ak.py"
    if not ak.is_file():
        raise Unusable(f"conformance not available: {ak} not found")
    proc = subprocess.run(
        [sys.executable, str(ak), "conformance", "--outputs", str(workspace / "output"), "--json"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise Unusable("conformance gave no JSON: " + (proc.stderr or proc.stdout).strip()[-300:])


def phase_verdicts(workspace: Path) -> tuple[dict[str, str], str]:
    state_path = workspace / "run-state.json"
    if state_path.is_file():
        try:
            return verdicts_from_run_state(json.loads(state_path.read_text(encoding="utf-8"))), "run-state"
        except (OSError, json.JSONDecodeError) as exc:
            raise Unusable(f"run-state.json is unreadable: {exc}")
    return verdicts_from_conformance(run_conformance(workspace)), "conformance"


def render_lock(workspace_arg: str, app_id: str, digests: dict[str, str],
                phases: dict[str, str], source: str) -> str:
    lock = {"version": LOCK_VERSION, "workspace": workspace_arg.replace("\\", "/"), "app_id": app_id,
            "synced_by": SYNCED_BY, "files": dict(sorted(digests.items())), "phases": phases,
            "phase_source": source}
    return json.dumps(lock, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def read_lock(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def resolve_destination(repo: Path, to: str) -> Path:
    if not repo.is_dir():
        raise Unusable(f"repository not found: {repo}")
    proc = subprocess.run(["git", "-C", str(repo), "rev-parse", "--is-inside-work-tree"],
                          capture_output=True, text=True)
    if proc.returncode != 0 or proc.stdout.strip() != "true":
        raise Unusable(f"{repo} is not a git repository")
    root = repo.resolve()
    dest = (root / to).resolve()
    if dest == root or root not in dest.parents:
        raise Unusable(f"--to {to!r} is not a folder inside the repository")
    return dest


def sync(workspace_arg: str, repo_arg: str, to: str = "extraction", check: bool = False) -> dict:
    workspace = Path(workspace_arg)
    if not workspace.is_dir() or not (workspace / "manifest.yaml").is_file():
        raise Unusable(f"{workspace} is not an investigation workspace (no manifest.yaml)")
    dest = resolve_destination(Path(repo_arg), to)
    files = copy_set(workspace)
    if not any(rel.startswith("output/") for rel in files):
        raise Unusable(f"{workspace} has no output/ files modernize reads")
    digests = {rel: sha256_of(src) for rel, src in files.items()}
    phases, source = phase_verdicts(workspace)
    lock_text = render_lock(workspace_arg, app_id_of(workspace, files), digests, phases, source)

    lock_path = dest / LOCK_NAME
    previous = read_lock(lock_path)
    previously = set((previous or {}).get("files") or {})
    report = {"check": check, "destination": str(dest), "copied": [], "unchanged": [], "removed": [],
              "kept": [], "problems": []}

    for rel, src in files.items():
        target = dest / rel
        if not target.is_file():
            report["problems"].append(f"missing: {rel}")
            report["copied"].append(rel)
        elif sha256_of(target) != digests[rel]:
            report["problems"].append(f"differs from the workspace: {rel}")
            report["copied"].append(rel)
        else:
            report["unchanged"].append(rel)

    for rel in sorted(previously - set(files)):
        if (dest / rel).is_file():
            report["problems"].append(f"no longer in the set, would be removed: {rel}")
            report["removed"].append(rel)

    existing = sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()) if dest.is_dir() else []
    for rel in existing:
        if rel != LOCK_NAME and rel not in files and rel not in previously:
            report["kept"].append(f"{rel}: not synced by this script")

    current_lock = lock_path.read_text(encoding="utf-8") if lock_path.is_file() else None
    if current_lock is None:
        report["problems"].append(f"missing: {LOCK_NAME}")
    elif current_lock != lock_text:
        report["problems"].append(f"{LOCK_NAME} is stale")

    if not check:
        for rel in report["copied"]:
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(files[rel].read_bytes())
        for rel in report["removed"]:
            (dest / rel).unlink()
            parent = (dest / rel).parent
            while parent != dest and parent.is_dir() and not any(parent.iterdir()):
                parent.rmdir()
                parent = parent.parent
        dest.mkdir(parents=True, exist_ok=True)
        with open(lock_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(lock_text)
    report["current"] = True if not check else not report["problems"]
    if not check:
        report["problems"] = []
    report["reachable_note"] = reachable_note(workspace, Path(repo_arg), dest)
    return report


def reachable_note(workspace: Path, repo: Path, dest: Path) -> str:
    ws, rp = workspace.resolve(), repo.resolve()
    if ws == rp or ws in rp.parents or rp in ws.parents:
        return (f"the workspace {ws} is reachable from this repository: AK_RUN_DIR can point at it "
                "directly; the copy is only for teammates who do not have it")
    return ""


def print_report(report: dict) -> None:
    verb = "would copy" if report["check"] else "copied"
    removed = "would remove" if report["check"] else "removed"
    print(f"{verb} {len(report['copied'])} / unchanged {len(report['unchanged'])} / "
          f"{removed} {len(report['removed'])} / kept {len(report['kept'])}")
    for label, key in ((verb, "copied"), (removed, "removed"), ("kept", "kept")):
        for item in report[key]:
            print(f"  {label}: {item}")
    if report["check"]:
        print("current" if report["current"] else "STALE")
        for problem in report["problems"]:
            print(f"  - {problem}")
    if report["reachable_note"]:
        print("note: " + report["reachable_note"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workspace", required=True, help="the investigation workspace (manifest.yaml beside output/)")
    parser.add_argument("--repo", required=True, help="the project repository (a git work tree)")
    parser.add_argument("--to", default="extraction", help="folder inside the repository (default extraction)")
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 when the copy is stale")
    parser.add_argument("--json", action="store_true", help="print the summary as JSON")
    args = parser.parse_args(argv)
    try:
        report = sync(args.workspace, args.repo, args.to, args.check)
    except Unusable as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    else:
        print_report(report)
    return 1 if args.check and not report["current"] else 0


if __name__ == "__main__":
    sys.exit(main())
