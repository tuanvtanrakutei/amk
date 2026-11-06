"""The hand-over from a finished investigation to the modernize repository runs without typing.

Everything is invented and built in tmp dirs: a workspace of an app `Z99` ("Order Support") and
a throw-away git repository holding a `PROJECT_CONFIG.md`.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPT_DIR = PACKAGE / "modernize" / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import handover as ho  # noqa: E402
import sync_extraction as se  # noqa: E402

APP = "Z99"
PROBE = f"output/registers/{APP}_Identifiers.json"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def config(code=APP, run_dir="extraction", floor="1.0.0") -> str:
    return (f"# PROJECT_CONFIG\n\n| Key | Value | Notes |\n|---|---|---|\n"
            f"| `SUBSYSTEM_CODE` | `{code}` | x |\n| `KIT_VERSION` | `{floor}` | x |\n"
            f"| `AK_RUN_DIR` | `{run_dir}` | x |\n")


def make_workspace(root: Path, gates=None) -> Path:
    ws = root / "ws"
    write(ws / "manifest.yaml", f"version: '2.2'\napp:\n  id: {APP}\n  name: Order Support\n")
    for suffix in se.REGISTER_SUFFIXES:
        write(ws / f"output/registers/{APP}_{suffix}.json", f"{suffix} v1\n")
    write(ws / f"output/{APP}_TraceabilityMatrix.csv", "a,b\n")
    write(ws / f"output/{APP}_Phase2_ScreenAnalysis_EN.md", "# Phase 2\n")
    gates = gates if gates is not None else {"phase2": "PUBLISHED", "phase4": "PUBLISHED", "phase5": "PUBLISHED"}
    write(ws / "run-state.json", json.dumps({"phase_gates": gates}))
    return ws


def make_repo(path: Path, cfg: str | None = None) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    write(path / "docs" / "PROJECT_CONFIG.md", cfg if cfg is not None else config())
    return path


@pytest.fixture
def world(tmp_path):
    return make_workspace(tmp_path), make_repo(tmp_path / "proj"), tmp_path


def apply(ws, *extra):
    return ho.main(["--workspace", str(ws), "--apply", *extra])


def test_happy_path_copies_beside_the_workspace_without_arguments(world, capsys):
    ws, repo, _ = world
    assert apply(ws) == 0
    assert (repo / "extraction" / PROBE).read_text() == "Identifiers v1\n"
    assert (repo / "extraction" / se.LOCK_NAME).is_file()
    log = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "-q", "HEAD"], capture_output=True)
    assert log.returncode != 0  # nothing committed
    assert "nothing was committed" in capsys.readouterr().out


def test_dry_run_is_the_default_and_writes_nothing(world, capsys):
    ws, repo, _ = world
    assert ho.main(["--workspace", str(ws)]) == 1
    assert not (repo / "extraction").exists()
    assert "dry run" in capsys.readouterr().out


def test_run_twice_second_is_current(world, capsys):
    ws, repo, _ = world
    assert apply(ws) == 0
    before = (repo / "extraction" / se.LOCK_NAME).read_bytes()
    assert apply(ws) == 0
    assert (repo / "extraction" / se.LOCK_NAME).read_bytes() == before
    capsys.readouterr()
    assert ho.main(["--workspace", str(ws)]) == 0
    assert "current" in capsys.readouterr().out


def test_workspace_change_is_picked_up_on_the_next_run(world):
    ws, repo, _ = world
    apply(ws)
    write(ws / PROBE, "Identifiers v2\n")
    assert apply(ws) == 0
    assert (repo / "extraction" / PROBE).read_text() == "Identifiers v2\n"


def test_person_edited_copy_is_refused_and_kept(world, capsys):
    ws, repo, _ = world
    apply(ws)
    edited = repo / "extraction" / PROBE
    write(edited, "reviewed by a person\n")
    write(ws / PROBE, "Identifiers v2\n")
    capsys.readouterr()
    assert apply(ws) == 2
    assert edited.read_text() == "reviewed by a person\n"
    assert PROBE in capsys.readouterr().err


def test_existing_file_not_from_a_sync_is_refused(world):
    ws, repo, _ = world
    write(repo / "extraction" / PROBE, "someone's own register\n")
    assert apply(ws) == 2
    assert (repo / "extraction" / PROBE).read_text() == "someone's own register\n"


def test_unrelated_files_in_the_folder_survive(world):
    ws, repo, _ = world
    write(repo / "extraction" / "notes.md", "mine\n")
    assert apply(ws) == 0
    assert (repo / "extraction" / "notes.md").read_text() == "mine\n"


def test_two_candidate_projects_are_refused(world, capsys):
    ws, repo, tmp = world
    make_repo(tmp / "other")
    assert apply(ws) == 2
    err = capsys.readouterr().err
    assert "--repo" in err and not (repo / "extraction").exists()


def test_repo_given_once_is_remembered(world):
    ws, repo, tmp = world
    make_repo(tmp / "other")
    assert apply(ws, "--repo", str(repo)) == 0
    assert (ws / ho.MEMORY).is_file()
    assert apply(ws) == 0  # no --repo, two candidates, still resolved


def test_older_install_than_the_floor_is_refused(world, capsys):
    ws, repo, _ = world
    write(repo / "docs" / "PROJECT_CONFIG.md", config(floor="999.0.0"))
    assert apply(ws) == 2
    assert "plugin update" in capsys.readouterr().err
    assert not (repo / "extraction").exists()


def test_no_project_is_a_quiet_noop(tmp_path, capsys):
    ws = make_workspace(tmp_path)
    assert apply(ws) == 0
    assert "nothing to hand over" in capsys.readouterr().out
    assert sorted(p.name for p in tmp_path.iterdir()) == ["ws"]


def test_investigation_not_finished_is_a_noop(tmp_path, capsys):
    ws = make_workspace(tmp_path, {"phase2": "PUBLISHED", "phase5": "REJECTED"})
    repo = make_repo(tmp_path / "proj")
    assert apply(ws) == 0
    assert "phase 5" in capsys.readouterr().out
    assert not (repo / "extraction").exists()


def test_other_apps_project_is_not_a_candidate(tmp_path):
    ws = make_workspace(tmp_path)
    repo = make_repo(tmp_path / "proj", config(code="Y11"))
    assert apply(ws) == 0
    assert not (repo / "extraction").exists()


def test_run_dir_pointing_at_the_workspace_needs_no_copy(world, capsys):
    ws, repo, _ = world
    write(repo / "docs" / "PROJECT_CONFIG.md", config(run_dir=ws.as_posix()))
    assert apply(ws) == 0
    assert "no copy needed" in capsys.readouterr().out
    assert not (repo / "extraction").exists()


def test_run_dir_elsewhere_outside_the_repo_is_refused(world, tmp_path):
    ws, repo, _ = world
    write(repo / "docs" / "PROJECT_CONFIG.md", config(run_dir=(tmp_path / "somewhere").as_posix()))
    assert apply(ws) == 2


def test_run_dir_inside_repo_is_used_and_na_defaults_with_a_note(world, capsys):
    ws, repo, _ = world
    write(repo / "docs" / "PROJECT_CONFIG.md", config(run_dir="n/a (manual export)"))
    assert apply(ws) == 0
    assert (repo / "extraction" / PROBE).is_file()
    assert "AK_RUN_DIR" in capsys.readouterr().out
    assert "n/a" in (repo / "docs" / "PROJECT_CONFIG.md").read_text()  # config untouched


def test_files_are_written_with_lf(world):
    ws, repo, _ = world
    apply(ws)
    assert b"\r" not in (repo / "extraction" / se.LOCK_NAME).read_bytes()
    assert b"\r" not in (ws / ".ak").joinpath("x").read_bytes() if (ws / ".ak" / "x").exists() else True
