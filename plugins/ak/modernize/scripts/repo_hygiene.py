#!/usr/bin/env python3
"""Report what a project repository tracks that should not be tracked, and what it fails to ignore.

    python3 repo_hygiene.py --repo DIR [--docs DIR] [--json]

Extraction writes a lot, and a project repository tends to collect all of it: a copy of the
workspace's output, parity case inputs by the hundred under a screen's Test_Instruction folder, a
file called `nul` from a shell redirect on Windows, and no ignore rule for the folder the batch
runner keeps its state in. This script reads `git ls-files` and says which of those are present.
It is a report only: it never deletes, moves or edits anything, and it prints the `git rm` and
`.gitignore` lines a person can run once they agree.

Findings (severity, kind):

  HIGH    ak-not-ignored      `.ak/` exists (or is tracked) and git does not ignore it: the batch,
                              the register backups and the locks live there.
  MEDIUM  extraction-copy     tracked extraction outputs (phase documents, catalogues, question
                              list, decisions, errata, registers) in a folder that holds no
                              `extraction.lock.json`: a copy nothing keeps current. Use
                              `sync_extraction.py`, which copies only what modernize reads and
                              records digests.
  MEDIUM  stray-file          tracked zero-byte files (an empty source module such as `__init__.py` is not one), files named nul/con/prn/aux (Windows device
                              names), `*.bak`, `*.orig`, `*.rej`, `*~`, Thumbs.db, .DS_Store.
  LOW     fixture-in-docs     more than 20 tracked files under one `Test_Instruction/<folder>/` (new
                              layout: one `screens/<key>/evidence/`), or tracked `inputs/` or
                              `cases*.json` there: test inputs belong beside
                              the tests that read them. The results `screen_record.py` reads
                              (`*.junit.xml`, `g4.json`, `rule-tests.json`, `canary-*.json`,
                              `parity.json`, with or without a `<key>.` prefix) are not findings.
  LOW     generated-tracked   tracked files regenerated on every run: `.ak/**`, a batch's
                              `report.json`, `*.pyc`, `__pycache__`.
  LOW     large-file          a tracked file over 5 MB outside the code folders.

`Review_Queue.md`, `review_queue.json` and `decisions/README.md` are generated but are the owner's
pages, kept by design: they are listed as `generated, kept: an owner page` and are never findings.

--docs is the project's docs folder (relative to --repo or absolute); when given, `Test_Instruction`
and `screens` are looked for under it only, otherwise anywhere in the repository.

Exit status: 0 no finding above LOW, 1 a HIGH or MEDIUM finding, 2 not a git repository.
Stdlib only. Never writes to the repository.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_paths as sp  # noqa: E402  (a sibling script: the evidence folder's name in the new layout)

SEVERITY = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
LARGE_BYTES = 5 * 1024 * 1024
FIXTURE_LIMIT = 20
CODE_DIRS = {"src", "backend", "frontend", "app", "lib", "plugins", "scripts", "tests", "node_modules", "vendor"}
SOURCE_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx", ".css", ".scss"}  # an empty module is legitimate
DEVICE_NAMES = {"nul", "con", "prn", "aux"}
STRAY_NAMES = {"thumbs.db", ".ds_store"}
STRAY_SUFFIXES = (".bak", ".orig", ".rej", "~")
OWNER_PAGES = ("Review_Queue.md", "review_queue.json", "decisions/README.md")
LOCK = "extraction.lock.json"

EXTRACTION_RE = re.compile(
    r"(_Phase[1-5]_.*\.md|_(Data|Screen|Logic)Catalogue\.md|_References\.md|_QuestionList\.md|_Decisions\.md"
    r"|_Errata\.md|_(Evidence|Identifiers|DecisionQueue|ToBe|ScreenModel|Errata)\.json|_TraceabilityMatrix\.csv"
    r"|_Wireframes\.html)$")
RESULT_RE = re.compile(r"(^|\.)(junit\.xml|g4\.json|rule-tests\.json|parity\.json)$|(^|\.)canary-.*\.json$")


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True)


def tracked(repo: Path) -> list[str]:
    out = git(repo, "ls-files", "-z").stdout.decode("utf-8", "replace")
    return sorted(p for p in out.split("\0") if p)


def ignored(repo: Path, rel: str) -> bool:
    return git(repo, "check-ignore", "-q", "--no-index", rel).returncode == 0


def quote(path: str) -> str:
    return '"' + path.replace('"', '\\"') + '"'


def finding(kind: str, severity: str, path: str, why: str, files: list[str] | None = None, fix: str = "") -> dict[str, Any]:
    return {"kind": kind, "severity": severity, "path": path, "why": why, "files": files or [], "fix": fix}


def rm_cmd(files: list[str]) -> str:
    return "git rm --cached -- " + " ".join(quote(f) for f in files)


def collect(repo: Path, docs: str | None) -> tuple[list[dict[str, Any]], list[str]]:
    files = tracked(repo)
    found: list[dict[str, Any]] = []

    # ak-not-ignored
    ak_tracked = [f for f in files if f.startswith(".ak/")]
    if ((repo / ".ak").exists() or ak_tracked) and not (ignored(repo, ".ak/") or ignored(repo, ".ak/probe")):
        found.append(finding("ak-not-ignored", "HIGH", ".ak/",
                             "git does not ignore .ak/: the batch, the register backups and the locks live there.",
                             fix="echo '.ak/' >> .gitignore"))

    # extraction-copy: group by folder, skip folders under one that holds a lock
    lock_dirs = {str(PurePosixPath(f).parent) for f in files if PurePosixPath(f).name == LOCK}
    lock_dirs |= {str(PurePosixPath(p.relative_to(repo).as_posix()).parent) for p in repo.rglob(LOCK)
                  if ".git" not in p.parts}

    by_dir: dict[str, list[str]] = {}
    for f in files:
        if EXTRACTION_RE.search(PurePosixPath(f).name) and not f.startswith(".ak/"):
            folder = str(PurePosixPath(f).parent)
            if not any(folder == d or folder.startswith(d.rstrip("/") + "/") or d == "." for d in lock_dirs):
                by_dir.setdefault(folder, []).append(f)
    for folder, fs in sorted(by_dir.items()):
        found.append(finding("extraction-copy", "MEDIUM", folder,
                             f"{len(fs)} tracked extraction output(s) in a folder with no {LOCK}: a copy nothing keeps "
                             "current. Use sync_extraction.py, which copies only what modernize reads and records digests.",
                             fs, rm_cmd(fs)))

    # stray-file
    for f in files:
        name = PurePosixPath(f).name
        low = name.lower()
        stem = low.split(".")[0]
        why = None
        if stem in DEVICE_NAMES:
            why = "a Windows device name, written by a shell redirect"
        elif low in STRAY_NAMES or low.endswith(STRAY_SUFFIXES):
            why = "an editor, backup or operating-system leftover"
        elif (repo / f).is_file() and (repo / f).stat().st_size == 0 and name not in {".gitkeep", ".keep"}                 and PurePosixPath(f).suffix not in SOURCE_SUFFIXES:
            why = "a zero-byte file (not a source module)"
        if why:
            found.append(finding("stray-file", "MEDIUM", f, why, [f], rm_cmd([f])))

    # fixture-in-docs
    root = (docs or "").strip("/\\").replace("\\", "/")
    groups: dict[str, list[str]] = {}
    for f in files:
        parts = PurePosixPath(f).parts
        if "Test_Instruction" in parts:   # old layout: Test_Instruction/<key>/<file>
            i = parts.index("Test_Instruction")
            depth = i + 2
        elif sp.SCREENS in parts:         # new layout: screens/<key>/evidence/<file>
            i = parts.index(sp.SCREENS)
            depth = i + 3
            if parts[i + 2:i + 3] != (sp.KINDS["evidence"][0],):
                continue
        else:
            continue
        if root and "/".join(parts[:i]) != root:
            continue
        if len(parts) <= depth or RESULT_RE.search(parts[-1]):
            continue
        groups.setdefault("/".join(parts[:depth]), []).append(f)
    for folder, fs in sorted(groups.items()):
        inputs = [f for f in fs if "inputs" in PurePosixPath(f).parts or re.match(r"cases.*\.json$", PurePosixPath(f).name)]
        if len(fs) > FIXTURE_LIMIT or inputs:
            hit = fs if len(fs) > FIXTURE_LIMIT else inputs
            found.append(finding("fixture-in-docs", "LOW", folder,
                                 f"{len(hit)} tracked test input/fixture file(s): test inputs belong beside the tests that "
                                 "read them; results screen_record.py reads are not counted.", hit, rm_cmd(hit)))

    # generated-tracked
    gen = []
    for f in files:
        p = PurePosixPath(f)
        if (f.startswith(".ak/") or p.suffix == ".pyc" or "__pycache__" in p.parts
                or (p.name == "report.json" and ({"batch", "batches", ".ak"} & set(p.parts)))):
            gen.append(f)
    if gen:
        found.append(finding("generated-tracked", "LOW", ".", f"{len(gen)} tracked file(s) regenerated on every run.",
                             gen, rm_cmd(gen)))

    # large-file
    for f in files:
        p = repo / f
        if set(PurePosixPath(f).parts) & CODE_DIRS or not p.is_file():
            continue
        if p.stat().st_size > LARGE_BYTES:
            found.append(finding("large-file", "LOW", f, f"{p.stat().st_size / 1048576:.1f} MB tracked outside the code folders.",
                                 [f]))

    info = [f for f in files if any(f == o or f.endswith("/" + o) for o in OWNER_PAGES)]
    found.sort(key=lambda x: (SEVERITY[x["severity"]], x["kind"], x["path"]))
    return found, info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--docs", "--docs-dir", dest="docs")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    repo = Path(a.repo).resolve()
    if not repo.is_dir() or git(repo, "rev-parse", "--is-inside-work-tree").returncode != 0:
        print(f"not a git repository: {a.repo}", file=sys.stderr)
        return 2
    top = git(repo, "rev-parse", "--show-toplevel").stdout.decode().strip()
    if top and Path(top).resolve() != repo:
        repo = Path(top).resolve()
    docs = a.docs
    if docs:
        d = Path(docs)
        try:
            docs = (d.resolve().relative_to(repo).as_posix() if d.is_absolute() else d.as_posix())
        except ValueError:
            docs = d.as_posix()
    found, info = collect(repo, docs)
    fail = any(f["severity"] in ("HIGH", "MEDIUM") for f in found)
    if a.json:
        sys.stdout.write(json.dumps({"repo": repo.as_posix(), "findings": found,
                                     "generated_kept": info, "exit": int(fail)}, indent=2, ensure_ascii=False) + "\n")
        return int(fail)
    out: list[str] = []
    for sev in ("HIGH", "MEDIUM", "LOW"):
        for f in (x for x in found if x["severity"] == sev):
            out.append(f"{sev} {f['kind']} {f['path']}: {f['why']}")
    if not found:
        out.append("no finding.")
    for f in info:
        out.append(f"info {f}: generated, kept: an owner page")
    cmds = [f["fix"] for f in found if f["fix"]]
    if cmds:
        out += ["", "Suggested commands (nothing was run):"] + cmds
    sys.stdout.write("\n".join(out) + "\n")
    return int(fail)


if __name__ == "__main__":
    sys.exit(main())
