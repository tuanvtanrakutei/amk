#!/usr/bin/env python3
"""Build the workspace one eval case starts in. Run by the case's scaffold.sh, never by hand in a project.

    python make_workspace.py --case reviewer-planted|reviewer-clean|planner [--into DIR]

The workspace is a small invented project: `fixture/base`, with `fixture/planted` copied over it for the
case that holds defects. Everything a script measures is measured here, by the kit's own scripts, so
a case always shows an agent what the installed kit would show it: the evidence blocks, the coding facts,
the scope and the stage brief. The agent under test gets no shell (a run cannot grant one on native
Windows), so the output of each command its card asks for is saved in `command-output/`.

`brief.md` is the dispatch the parent of the pipeline would send. The stage's card is copied into
`.ak-plugin/`, so that the brief does not name the plugin's own folder, which holds the graders.

Exit status: 0 built; 1 a script of the kit failed on the fixture, with its output. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent
PACKAGE = FIXTURE.parents[1]
SCRIPTS = PACKAGE / "modernize" / "scripts"
CARDS = PACKAGE / "modernize" / "cards"
RECEIPT, SHIPMENT = "入庫一覧画面", "出荷予定入力画面"
CASES = {
    "reviewer-planted": {"screen": RECEIPT, "key": "receipt_list", "card": "review", "planted": True},
    "reviewer-clean": {"screen": RECEIPT, "key": "receipt_list", "card": "review", "planted": False},
    "planner": {"screen": SHIPMENT, "key": "shipment_plan_entry", "card": "plan", "planted": False},
}
GIT = ["git", "-c", "user.name=Example Developer", "-c", "user.email=dev@example.invalid",
       "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main"]
DATES = {"GIT_AUTHOR_DATE": "2026-05-11T10:00:00+0900", "GIT_COMMITTER_DATE": "2026-05-11T10:00:00+0900"}

NO_SHELL = """
# No shell in this session

You have Read, Write, Edit, Glob and Grep, and no shell. The commands your card asks you to run were run on
this commit just before this dispatch, and their output is in `command-output/`, one file per command. Treat
it as your own run and cite the file. A command you would like to run and that is not there could not be run
here: that is a limit of this session, not a finding about the screen. Return every `adr.py record` and
`errata.py record` command in your handoff, for the parent to run.
"""


def run(args: list[str], cwd: Path, ok: tuple[int, ...] = (0,)) -> str:
    env = {**os.environ, **DATES, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("AK_RUN_DIR", None)
    done = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode not in ok:
        raise SystemExit(f"{' '.join(args)}\nexit {done.returncode}\n{done.stdout}{done.stderr}")
    return done.stdout


def kit(name: str, *args: str, cwd: Path) -> str:
    return run([sys.executable, str(SCRIPTS / name), *args], cwd)


def copy_tree(source: Path, target: Path) -> None:
    shutil.copytree(source, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def commit(into: Path, message: str, *paths: str) -> None:
    run([*GIT, "add", "--", *paths], into)
    run([*GIT, "commit", "-q", "-m", message], into)


def review_facts(into: Path, case: dict) -> None:
    """The evidence Stage 4 leaves behind, and the commands Stage 5 runs, on the committed code."""
    evidence = into / "docs" / "screens" / case["key"] / "evidence"
    contract, tests = f"docs/screens/{case['key']}/contract.md", f"docs/screens/{case['key']}/tests.md"
    rel = evidence.relative_to(into).as_posix()
    screen = ("--docs", "docs", "--screen", case["screen"])
    kit("screen_parity.py", f"{rel}/parity/cases.json", "--out", f"{rel}/parity.json", "--quiet", cwd=into)
    kit("screen_rule_tests.py", "--plan", contract, "--junit", f"{rel}/backend.junit.xml", "--tests", "backend/receiving/tests",
        "--coverage-map", tests, "--out", f"{rel}/rule-tests.json", cwd=into)
    write(evidence / "g4.json", kit("screen_verify.py", "--screen", case["screen"], "--parity", f"{rel}/parity.json",
                                    "--rule-tests", f"{rel}/rule-tests.json", "--canary", f"{rel}/canary-warehouse-filter.json",
                                    "--output-screen", "--json", cwd=into))
    kit("screen_record.py", *screen, "--stamp", cwd=into)
    kit("screen_record.py", *screen, "--write", "--only", "test", cwd=into)
    for _ in range(2):  # the first write adds coding.json to the changed files it lists
        kit("screen_record.py", *screen, "--base", "HEAD~1", "--ak", "extraction", "--write", "--only", "coding", cwd=into)
    out = into / "command-output"
    for name, args in {
        "screen_record-coding.txt": (*screen, "--base", "HEAD~1", "--ak", "extraction", "--only", "coding", "--check"),
        "screen_record-test.txt": (*screen, "--only", "test", "--check"),
    }.items():
        write(out / name, f"$ screen_record.py {' '.join(args)}\n{kit('screen_record.py', *args, cwd=into)}exit status 0\n")
    scope = ("--ak", "extraction", "--screen", case["screen"], "--plan", contract)
    write(out / "screen_scope.txt", f"$ screen_scope.py {' '.join(scope)}\n{kit('screen_scope.py', *scope, cwd=into)}exit status 0\n")
    write(out / "adr-check.txt", f"$ adr.py check --docs docs\n{kit('adr.py', 'check', '--docs', 'docs', cwd=into)}exit status 0\n")
    write(out / "lint.txt", "$ docker compose exec -T backend flake8 --max-line-length 120 --exclude migrations .\nexit status 0\n")
    write(out / "dev_stack-status.txt",
          "$ dev_stack.py status --no-warm --repo . --compose docker-compose.yml --health-path health/\n"
          "services  2 of 2 have a container in a good state\ndatabase  connection from backend  ok connected\n"
          "backend   http://127.0.0.1:8000/health/  ok 200\nexit status 0\n")
    write(out / "makemigrations.txt",
          "$ docker compose exec -T backend python manage.py makemigrations --check --dry-run\nNo changes detected\nexit status 0\n")


REVIEW = """
# Pre-flight result

- Run modes: doc_mode Greenfield, be_mode Greenfield. Whole review, iteration 1. You did not write this code.
- Tracks under review: **backend** only. The frontend has not started, so its checklist groups are n/a.
- Open `Known_Issues.md` rows for this screen: none. Row 1 is about every screen and is not this screen's work.
- Decision queue: no item names this screen. `AK_RUN_DIR` is `extraction`; it holds the registers only.
- The branch's base is `HEAD~1`; the files the change adds are in `evidence/coding.json`.
- Stage 4a closed and gate G4 has no finding (`evidence/g4.json`).

Write `docs/screens/receipt_list/code-review.md` and `docs/screens/receipt_list/code-review.history.md`, then hand off.
"""
PLAN = """
# Pre-flight result

- Run modes: doc_mode Greenfield, be_mode Greenfield, fe_mode Greenfield. Track: both. No twin.
- Open `Known_Issues.md` rows for this screen: none. Decision queue: no item names this screen. No accepted erratum.
- `AK_RUN_DIR` is `extraction`; it holds the registers only. Every exported legacy object is under `legacy/`.
- Stage 1's scope is computed: `command-output/screen_scope.txt`. The parent runs G1 and G2 on the contract you
  write, after your handoff.

Write `docs/screens/shipment_plan_entry/contract.md`, then hand off.
"""


def build(name: str, into: Path) -> None:
    case = CASES[name]
    copy_tree(FIXTURE / "base", into)
    if case["planted"]:
        copy_tree(FIXTURE / "planted", into)
    write(into / ".gitignore", "/.ak-plugin/\n/command-output/\n/brief.md\n")
    run([*GIT, "init", "-q"], into)
    commit(into, "project skeleton", ".gitignore", "backend/common", "backend/config", "backend/manage.py", "backend/pytest.ini",
           "docs", "extraction", "frontend", "legacy")
    commit(into, "feat(receiving): goods received list", "backend/receiving")
    plugin = into / ".ak-plugin"
    for part in sorted(CARDS.glob(f"{case['card']}*.md")):
        write(plugin / "modernize" / "cards" / part.name, part.read_text(encoding="utf-8"))
    if case["card"] == "review":
        review_facts(into, case)
    else:
        scope = ("--ak", "extraction", "--screen", case["screen"])
        write(into / "command-output" / "screen_scope.txt",
              f"$ screen_scope.py {' '.join(scope)}\n{kit('screen_scope.py', *scope, cwd=into)}exit status 0\n")
    brief = kit("stage_brief.py", "--docs", "docs", "--screen", case["screen"], "--stage", case["card"], cwd=into)
    brief = brief.replace(str(PACKAGE), plugin.as_posix()).replace(PACKAGE.as_posix(), plugin.as_posix())
    write(into / "brief.md", brief.rstrip() + "\n" + (REVIEW if case["card"] == "review" else PLAN) + NO_SHELL)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--case", required=True, choices=sorted(CASES))
    parser.add_argument("--into", type=Path, default=Path.cwd(), help="an empty folder (default: the current one)")
    args = parser.parse_args(argv)
    into = args.into.resolve()
    into.mkdir(parents=True, exist_ok=True)
    if any(into.iterdir()):
        print(f"error: {into} is not empty", file=sys.stderr)
        return 1
    build(args.case, into)
    print(json.dumps({"case": args.case, "files": sum(1 for p in into.rglob("*") if p.is_file() and ".git" not in p.parts)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
