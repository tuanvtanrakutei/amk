"""The SessionStart summary and the Stop gate, run as the harness runs them: a script, a JSON payload on stdin.

Both hooks fire in every session on a machine that has the plugin, so the first thing pinned
is that they say nothing outside a project. Inside one, the Stop gate must block on what a
script would reject in a file the turn changed, and on nothing else.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
CONTEXT = PACKAGE / "hooks" / "session_context.py"
GATE = PACKAGE / "hooks" / "stop_gate.py"

CONFIG = """# Project Config

| Key | Value | Note |
|---|---|---|
| `KIT_VERSION` | `{floor}` | lowest plugin version |
| `AK_RUN_DIR` | `{run_dir}` | extraction |
"""

REGISTRY = """# Screens Registry

## Active Screens

| # | screen | screen_key | url_segment | module | module_prefix | fe_route | status_be | status_fe |
|---|---|---|---|---|---|---|---|---|
| 1 | `Alpha` | `alpha` | `alpha` | `core` | `core` | `/alpha` | `verified` | `implemented` |
| 2 | `Beta` | `beta` | `beta` | `core` | `core` | `/beta` | `implemented` | `not_started` |
| 3 | `Gamma` | `gamma` | `gamma` | `core` | `core` | `/gamma` | `not_started` | `not_started` |
"""

ISSUES = """# Known Issues

## Active Log

| # | Date | Type | Title | Affects | Status | Owner | Decision / Next step |
|---|---|---|---|---|---|---|---|
| 3 | 2026-01-03 | traceability | gap | Alpha | open (HIGH) | - | look |
| 2 | 2026-01-02 | tech-stack | slow build | all | in_progress | me | fixing |
| 1 | 2026-01-01 | data | old | Beta | resolved | - | Closed: 2026-01-02 |
"""

# The same row with one column dropped: it still renders as a table row.
BROKEN_ROW = "| 4 | 2026-01-04 | data | lost a column | Beta | open | - |"


def run(script: Path, payload, cwd: Path) -> subprocess.CompletedProcess:
    stdin = payload if isinstance(payload, str) else json.dumps(payload)
    return subprocess.run([sys.executable, str(script)], input=stdin, capture_output=True, text=True,
                          cwd=str(cwd), encoding="utf-8", timeout=30)


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=str(repo),
                          capture_output=True, text=True, encoding="utf-8", check=True)
    return done.stdout


def build(tmp_path: Path, floor: str = "0.0.1", run_dir: str = "n/a") -> tuple[Path, Path]:
    repo = tmp_path / "repo"
    docs = repo / "docs"
    (docs / "Screen_plans").mkdir(parents=True)
    (docs / "PROJECT_CONFIG.md").write_text(CONFIG.format(floor=floor, run_dir=run_dir), encoding="utf-8", newline="\n")
    (docs / "Screens_Registry.md").write_text(REGISTRY, encoding="utf-8", newline="\n")
    (docs / "Known_Issues.md").write_text(ISSUES, encoding="utf-8", newline="\n")
    (docs / "Screen_plans" / "alpha.md").write_text("# Plan\n", encoding="utf-8", newline="\n")
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "init")
    return repo, docs


def append(path: Path, text: str) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def blocked(out: subprocess.CompletedProcess) -> dict:
    assert out.returncode == 0, out.stderr
    data = json.loads(out.stdout)
    assert data["decision"] == "block"
    return data


@pytest.fixture
def project(tmp_path):
    return build(tmp_path)


# ---------------------------------------------------------------- SessionStart


def test_session_start_is_silent_outside_a_project(tmp_path):
    # Not under pytest's shared base folder: the hook also looks one level below each parent, and
    # other tests leave a PROJECT_CONFIG.md at the top of their own tmp_path, a sibling of this one.
    import shutil
    import tempfile
    root = Path(tempfile.mkdtemp(prefix="ak-no-project-"))
    try:
        empty = root / "a" / "b" / "empty"
        empty.mkdir(parents=True)
        out = run(CONTEXT, {"cwd": str(empty)}, empty)
        assert (out.returncode, out.stdout) == (0, "")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_session_start_summarises_the_project(project):
    repo, _ = project
    out = run(CONTEXT, {"cwd": str(repo), "hook_event_name": "SessionStart"}, repo)
    assert out.returncode == 0
    data = json.loads(out.stdout)["hookSpecificOutput"]
    assert data["hookEventName"] == "SessionStart"
    lines = data["additionalContext"].split("\n")
    assert len(lines) <= 8
    assert lines[0].startswith("modernization project: docs; plugin ")
    assert "(project floor 0.0.1)" in lines[0]
    assert "STOP" not in data["additionalContext"]
    assert ("screens: 3 active; backend verified 1, implemented 1, not_started 1; "
            "frontend implemented 1, not_started 2") in lines
    assert "issues: 2 open (1 traceability)" in lines
    assert lines[-1].startswith("pre-flight still runs once per screen")
    assert "|" not in data["additionalContext"]


def test_session_start_stops_when_the_plugin_is_older_than_the_floor(tmp_path):
    repo, _ = build(tmp_path, floor="999.0.0")
    out = run(CONTEXT, {"cwd": str(repo)}, tmp_path)
    text = json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "STOP: the installed plugin is older than the project's KIT_VERSION" in text
    assert "(project floor 999.0.0)" in text


def test_session_start_says_nothing_about_a_version_it_cannot_compare(tmp_path):
    repo, _ = build(tmp_path, floor="latest")
    out = run(CONTEXT, {"cwd": str(repo)}, tmp_path)
    text = json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "plugin " not in text and "STOP" not in text
    assert "screens: 3 active" in text


def test_session_start_falls_back_to_the_process_cwd(project):
    repo, _ = project
    out = run(CONTEXT, "", repo)
    assert "modernization project" in json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"]


# ------------------------------------------------------------------- Stop gate


def test_stop_is_silent_outside_a_project(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    out = run(GATE, {"cwd": str(empty)}, empty)
    assert (out.returncode, out.stdout) == (0, "")


def test_stop_does_not_ask_twice(project):
    repo, docs = project
    append(docs / "Known_Issues.md", BROKEN_ROW + "\n")
    out = run(GATE, {"cwd": str(repo), "stop_hook_active": True}, repo)
    assert (out.returncode, out.stdout) == (0, "")


def test_stop_is_silent_when_nothing_changed(project):
    repo, _ = project
    out = run(GATE, {"cwd": str(repo)}, repo)
    assert (out.returncode, out.stdout) == (0, "")


def test_stop_ignores_a_low_finding_in_a_changed_file(project):
    repo, docs = project
    # resolved, citing a source file that exists nowhere: LOW at most, never a block
    append(docs / "Known_Issues.md", "| 5 | 2026-01-05 | data | stale | Beta | resolved | - | `gone/file.py` |\n")
    out = run(GATE, {"cwd": str(repo)}, repo)
    assert (out.returncode, out.stdout) == (0, "")


def test_stop_blocks_on_a_row_that_lost_a_column(project):
    repo, docs = project
    append(docs / "Known_Issues.md", BROKEN_ROW + "\n")
    data = blocked(run(GATE, {"cwd": str(repo)}, repo))
    first, *rest = data["reason"].split("\n")
    assert "Known_Issues.md" in first
    assert any("MEDIUM issue-row-malformed Known_Issues.md:" in line and "row #4" in line for line in rest)
    assert "will not block again" in rest[-1]
    line_no = next(i for i, text in enumerate((docs / "Known_Issues.md").read_text().split("\n"), 1)
                   if text == BROKEN_ROW)
    assert "Known_Issues.md:%d" % line_no in data["reason"]


def test_stop_ignores_the_same_defect_in_an_unchanged_file(tmp_path):
    repo, docs = build(tmp_path)
    append(docs / "Known_Issues.md", BROKEN_ROW + "\n")
    git(repo, "commit", "-q", "-am", "pre-existing defect")
    append(docs / "Screens_Registry.md", "\nA note.\n")
    out = run(GATE, {"cwd": str(repo)}, repo)
    assert (out.returncode, out.stdout) == (0, "")


def test_stop_blocks_on_a_duplicated_registry_key(project):
    repo, docs = project
    append(docs / "Screens_Registry.md",
           "| 4 | `Alpha2` | `alpha` | `a2` | `core` | `core` | `/a2` | `not_started` | `not_started` |\n")
    data = blocked(run(GATE, {"cwd": str(repo)}, repo))
    assert "HIGH registry-duplicate-key Screens_Registry.md:" in data["reason"]


def test_stop_counts_an_untracked_plan_but_skips_its_gate_without_a_run_dir(project):
    repo, docs = project
    (docs / "Screen_plans" / "beta.md").write_text("# Plan\n", encoding="utf-8", newline="\n")
    (docs / "Screen_plans" / "alpha.md").write_text("# Plan\nchanged\n", encoding="utf-8", newline="\n")
    out = run(GATE, {"cwd": str(repo)}, repo)
    assert (out.returncode, out.stdout) == (0, "")


def test_stop_caps_the_findings_it_lists(project):
    repo, docs = project
    append(docs / "Known_Issues.md", "".join("| %d | d | t | x | y | open | -\n" % n for n in range(10, 25)))
    reason = blocked(run(GATE, {"cwd": str(repo)}, repo))["reason"].split("\n")
    assert sum(1 for line in reason if line.startswith("- ")) == 10
    assert "(+5 more)" in reason


# --------------------------------------------------------------------- shared


def test_neither_hook_writes_anything(project):
    repo, docs = project
    append(docs / "Known_Issues.md", BROKEN_ROW + "\n")
    before = git(repo, "status", "--porcelain", "-uall")
    snapshot = {p: p.read_bytes() for p in repo.rglob("*") if p.is_file() and ".git" not in p.parts}
    for script in (CONTEXT, GATE):
        run(script, {"cwd": str(repo)}, repo)
    assert git(repo, "status", "--porcelain", "-uall") == before
    assert {p: p.read_bytes() for p in repo.rglob("*") if p.is_file() and ".git" not in p.parts} == snapshot


@pytest.mark.parametrize("script", [CONTEXT, GATE])
@pytest.mark.parametrize("stdin", ["", "not json", "[1, 2]", "null", '{"cwd": 5}', "{\"cwd\": \"\\ud800\"}"])
def test_garbage_input_exits_zero(script, stdin, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    out = run(script, stdin, empty)
    assert out.returncode == 0
    assert out.stdout == ""


def test_output_is_one_valid_json_object(project):
    repo, docs = project
    append(docs / "Known_Issues.md", BROKEN_ROW + "\n")
    for script in (CONTEXT, GATE):
        out = run(script, {"cwd": str(repo)}, repo)
        assert out.returncode == 0
        assert out.stdout.count("\n") == 1
        assert isinstance(json.loads(out.stdout), dict)
        out.stdout.encode("ascii")


def test_hooks_json_registers_both_hooks():
    config = json.loads((PACKAGE / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    start, stop = config["SessionStart"][0], config["Stop"][0]
    assert start["matcher"] == "startup|resume|clear|compact"
    assert start["hooks"][0]["command"].endswith("hooks/session_context.py\"")
    assert stop["hooks"][0]["command"].endswith("hooks/stop_gate.py\"")
    assert "matcher" not in stop
    assert config["PostToolUse"][0]["hooks"][0]["command"].endswith("hooks/scope_sensor.py\"")
    assert all(entry["hooks"][0]["timeout"] == 10 for key in config for entry in config[key])


def test_a_project_beside_a_parent_folder_is_not_this_sessions_project(tmp_path):
    # Every session under a tree used to report a project that only sat beside one of its parents.
    (tmp_path / "other" ).mkdir()
    (tmp_path / "other" / "PROJECT_CONFIG.md").write_text("| `KIT_VERSION` | `1.0.0` |\n", encoding="utf-8")
    here = tmp_path / "work" / "deep"
    here.mkdir(parents=True)
    out = run(CONTEXT, {"cwd": str(here)}, here)
    assert (out.returncode, out.stdout) == (0, "")


# ----------------------------------------------------- the plan in the new layout (A140)

def test_stop_counts_a_plan_in_the_screens_folder(project):
    repo, docs = project
    plan = docs / "screens" / "alpha" / "contract.md"
    plan.parent.mkdir(parents=True)
    plan.write_text("# Plan\n", encoding="utf-8", newline="\n")
    append(docs / "Known_Issues.md", BROKEN_ROW + "\n")
    first = blocked(run(GATE, {"cwd": str(repo)}, repo))["reason"].split("\n")[0]
    assert "screens/alpha/contract.md" in first and "Known_Issues.md" in first
    other = docs / "screens" / "alpha" / "tests.md"      # only the plan is watched
    other.write_text("# Tests\n", encoding="utf-8", newline="\n")
    assert "tests.md" not in blocked(run(GATE, {"cwd": str(repo)}, repo))["reason"].split("\n")[0]


def test_stop_runs_the_plan_gate_on_a_draft_in_the_screens_folder(tmp_path):
    out = tmp_path / "output"
    out.mkdir()
    (out / "A99_Identifiers.json").write_text(json.dumps({"entries": []}), encoding="utf-8")
    (out / "A99_TraceabilityMatrix.csv").write_text(
        "workflow_id,step,screen,evidence_ids\nWF-001,1,Alpha,EV-1\n", encoding="utf-8")
    repo, docs = build(tmp_path, run_dir=str(out))
    plan = docs / "screens" / "alpha" / "contract.md"
    plan.parent.mkdir(parents=True)
    plan.write_text("<!-- ak:twin-draft from=beta -->\n# Plan\n", encoding="utf-8", newline="\n")
    reason = blocked(run(GATE, {"cwd": str(repo)}, repo))["reason"]
    assert "plan-gate-G2 screens/alpha/contract.md: " in reason and "drafted from a twin" in reason


# A macOS or Linux machine often has `python3` and no `python`; every hook command starts
# whichever works. The commands are run through `sh` against stand-in interpreters on a PATH
# of their own, so the choice is shown rather than assumed.
@pytest.mark.skipif(shutil.which("sh") is None, reason="the launcher is a POSIX sh line, run by the harness through sh")
@pytest.mark.parametrize("python3_works, python_exists, expected", [
    (True, True, "python3"),
    (True, False, "python3"),
    (False, True, "python"),
])
def test_hook_commands_start_python3_when_it_works_and_python_otherwise(tmp_path, python3_works, python_exists, expected):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()

    def interpreter(name: str, works: bool) -> None:
        path = bin_dir / name
        path.write_text(
            "#!/bin/sh" + chr(10)
            + ('[ "$1" = "-c" ] && exit ' + ("0" if works else "1") + chr(10))
            + 'echo "' + name + ' ran $1"' + chr(10),
            encoding="utf-8",
        )
        path.chmod(0o755)

    interpreter("python3", python3_works)
    if python_exists:
        interpreter("python", True)
    config = json.loads((PACKAGE / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    commands = [entry["hooks"][0]["command"] for key in config for entry in config[key]]
    assert len(commands) == 3
    for command in commands:
        done = subprocess.run(
            [shutil.which("sh"), "-c", command.replace("${CLAUDE_PLUGIN_ROOT}", str(PACKAGE))],
            capture_output=True, text=True,
            env={"PATH": os.pathsep.join([str(bin_dir), str(Path(shutil.which("sh")).parent)])},
        )
        assert done.returncode == 0, done.stderr
        assert done.stdout.startswith(expected + " ran "), (command, done.stdout)
        assert done.stdout.strip().endswith(".py"), "the hook script is the argument"
