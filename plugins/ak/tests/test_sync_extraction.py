"""The extraction handoff copies only what modernize reads and records digests and verdicts (A127).

The workspace and the repository are invented, in tmp dirs. The conformance path is tested with
an injected report (the real conformance does not have to pass a fixture); the run-state path
reads a real `run-state.json` file.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE / "modernize" / "scripts" / "sync_extraction.py"
sys.path.insert(0, str(SCRIPT.parent))

import sync_extraction as se  # noqa: E402

APP = "Z01"
COPIED = {
    "manifest.yaml",
    f"output/registers/{APP}_Identifiers.json",
    f"output/registers/{APP}_Evidence.json",
    f"output/registers/{APP}_DecisionQueue.json",
    f"output/registers/{APP}_Errata.json",
    f"output/registers/{APP}_ToBe.json",
    f"output/registers/{APP}_ScreenModel.json",
    f"output/{APP}_TraceabilityMatrix.csv",
    f"output/{APP}_Wireframes.html",
    f"output/{APP}_Phase2_ScreenAnalysis_EN.md",
}
NOT_COPIED = [
    f"output/{APP}_Phase1_DataUnderstanding_EN.md", f"output/{APP}_Phase3_LogicProcessing_EN.md",
    f"output/{APP}_Phase4_WorkflowReconstruction_EN.md", f"output/{APP}_Phase5_DocumentIntegration_EN.md",
    f"output/{APP}_DataCatalogue.md", f"output/{APP}_ScreenCatalogue.md", f"output/{APP}_LogicCatalogue.md",
    f"output/{APP}_References.md", f"output/{APP}_QuestionList.md", f"output/{APP}_Decisions.md",
    f"output/{APP}_Errata.md", f"output/registers/{APP}_RuntimeFidelity.json",
    "input/source.mdb", ".ak/extracted/derived-extraction.json", "run-state.json.bak",
]
CONFORMANCE = {"phases": [
    {"phase": 1, "document": "d1.md", "checks": [{"check": "a", "status": "PASS"}]},
    {"phase": 2, "document": "d2.md", "checks": [{"check": "a", "status": "PASS"}, {"check": "b", "status": "FAIL"}]},
    {"phase": 4, "document": "d4.md", "checks": []},
]}


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


@pytest.fixture
def ws(tmp_path):
    root = tmp_path / "ws"
    write(root / "manifest.yaml", f"version: '2.2'\napp:\n  id: {APP}\n  name: Demo\n")
    for rel in COPIED - {"manifest.yaml"}:
        write(root / rel, f"content of {rel}\n")
    for rel in NOT_COPIED:
        write(root / rel, f"narrative {rel}\n")
    return root


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "repo"
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    return path


@pytest.fixture(autouse=True)
def stub_conformance(monkeypatch):
    monkeypatch.setattr(se, "run_conformance", lambda workspace: CONFORMANCE)


def run(ws, repo, *extra):
    return se.main(["--workspace", str(ws), "--repo", str(repo), *extra])


def tree(folder: Path) -> set[str]:
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}


def lock_of(repo: Path) -> dict:
    return json.loads((repo / "extraction" / se.LOCK_NAME).read_text(encoding="utf-8"))


def test_copies_only_what_modernize_reads(ws, repo, capsys):
    assert run(ws, repo) == 0
    assert tree(repo / "extraction") == COPIED | {se.LOCK_NAME}
    for rel in COPIED:
        assert (repo / "extraction" / rel).read_bytes() == (ws / rel).read_bytes()
    out = capsys.readouterr().out
    assert "copied 10 / unchanged 0 / removed 0 / kept 0" in out


def test_lock_content(ws, repo):
    run(ws, repo)
    lock = lock_of(repo)
    assert lock["version"] == 1 and lock["app_id"] == APP and lock["synced_by"] == "sync_extraction.py"
    assert lock["workspace"] == str(ws).replace("\\", "/")
    assert set(lock["files"]) == COPIED
    assert lock["files"]["manifest.yaml"] == se.sha256_of(ws / "manifest.yaml")
    assert lock["phases"] == {"1": "PUBLISHED", "2": "REJECTED", "3": "NOT_REQUESTED",
                              "4": "PUBLISHED", "5": "NOT_REQUESTED"}
    assert lock["phase_source"] == "conformance"
    assert "synced_at" not in lock and "timestamp" not in lock


def test_lock_is_deterministic_and_lf(ws, repo):
    run(ws, repo)
    first = (repo / "extraction" / se.LOCK_NAME).read_bytes()
    run(ws, repo)
    assert (repo / "extraction" / se.LOCK_NAME).read_bytes() == first
    assert b"\r" not in first and first.endswith(b"\n")


def test_run_state_is_the_verdict_source_when_present(ws, repo, monkeypatch):
    monkeypatch.setattr(se, "run_conformance", lambda w: pytest.fail("conformance must not run"))
    write(ws / "run-state.json", json.dumps({"phase_gates": {
        "phase1": "PUBLISHED", "phase2": "PUBLISHED", "phase3": "PENDING", "phase4": "REJECTED", "phase6": "PUBLISHED"}}))
    run(ws, repo)
    lock = lock_of(repo)
    assert lock["phases"] == {"1": "PUBLISHED", "2": "PUBLISHED", "3": "PENDING", "4": "REJECTED",
                              "5": "NOT_REQUESTED"}
    assert lock["phase_source"] == "run-state"
    assert "run-state.json" not in tree(repo / "extraction")


def test_verdicts_from_conformance_report():
    assert se.verdicts_from_conformance(CONFORMANCE) == {
        "1": "PUBLISHED", "2": "REJECTED", "3": "NOT_REQUESTED", "4": "PUBLISHED", "5": "NOT_REQUESTED"}


def test_check_clean_changed_missing_stale(ws, repo, capsys):
    assert run(ws, repo, "--check") == 1  # nothing copied yet
    run(ws, repo)
    before = tree(repo)
    assert run(ws, repo, "--check") == 0
    assert tree(repo) == before

    write(ws / f"output/{APP}_Wireframes.html", "changed\n")
    capsys.readouterr()
    assert run(ws, repo, "--check") == 1
    out = capsys.readouterr().out
    assert f"differs from the workspace: output/{APP}_Wireframes.html" in out and "STALE" in out
    assert "is stale" in out  # the lock digests moved too
    assert (repo / "extraction" / f"output/{APP}_Wireframes.html").read_text() != "changed\n"

    run(ws, repo)
    (repo / "extraction" / f"output/{APP}_TraceabilityMatrix.csv").unlink()
    capsys.readouterr()
    assert run(ws, repo, "--check") == 1
    assert f"missing: output/{APP}_TraceabilityMatrix.csv" in capsys.readouterr().out
    assert not (repo / "extraction" / f"output/{APP}_TraceabilityMatrix.csv").exists()


def test_check_flags_a_stale_lock_alone(ws, repo, capsys):
    run(ws, repo)
    write(ws / "run-state.json", json.dumps({"phase_gates": {"phase2": "PUBLISHED"}}))
    capsys.readouterr()
    assert run(ws, repo, "--check") == 1
    out = capsys.readouterr().out
    assert se.LOCK_NAME + " is stale" in out and "differs" not in out


def test_removes_only_previously_synced_files(ws, repo, capsys):
    run(ws, repo)
    hand = repo / "extraction" / "notes" / "hand.md"
    write(hand, "mine\n")
    gone = f"output/{APP}_Wireframes.html"
    (ws / gone).unlink()
    capsys.readouterr()
    assert run(ws, repo, "--check") == 1
    assert f"would be removed: {gone}" in capsys.readouterr().out
    assert (repo / "extraction" / gone).exists()

    assert run(ws, repo) == 0
    out = capsys.readouterr().out
    assert not (repo / "extraction" / gone).exists()
    assert hand.read_text() == "mine\n"
    assert "removed 1" in out and "kept 1" in out and "notes/hand.md: not synced by this script" in out
    assert se.LOCK_NAME and gone not in lock_of(repo)["files"]


def test_hand_file_in_the_way_of_a_new_name_is_not_deleted_later(ws, repo):
    run(ws, repo)
    hand = repo / "extraction" / "output" / "mine.txt"
    write(hand, "x\n")
    run(ws, repo)
    run(ws, repo)
    assert hand.exists()


def test_empty_folders_left_by_removal_are_pruned(ws, repo):
    write(ws / "output" / "registers" / f"{APP}_Errata.json", "{}\n")
    run(ws, repo)
    for p in (ws / "output" / "registers").glob("*"):
        p.unlink()
    (ws / "output" / "registers").rmdir()
    run(ws, repo)
    assert not (repo / "extraction" / "output" / "registers").exists()


def test_changed_file_is_replaced(ws, repo, capsys):
    run(ws, repo)
    write(ws / f"output/{APP}_Phase2_ScreenAnalysis_EN.md", "new inventory\n")
    capsys.readouterr()
    run(ws, repo)
    assert (repo / "extraction" / f"output/{APP}_Phase2_ScreenAnalysis_EN.md").read_text() == "new inventory\n"
    assert "copied 1 / unchanged 9" in capsys.readouterr().out
    assert run(ws, repo, "--check") == 0


def test_crlf_source_is_copied_byte_for_byte(ws, repo):
    (ws / f"output/{APP}_TraceabilityMatrix.csv").write_bytes(b"a,b\r\n1,2\r\n")
    run(ws, repo)
    assert (repo / "extraction" / f"output/{APP}_TraceabilityMatrix.csv").read_bytes() == b"a,b\r\n1,2\r\n"


def test_json_summary(ws, repo, capsys):
    assert run(ws, repo, "--json") == 0
    data = json.loads(capsys.readouterr().out)
    assert len(data["copied"]) == 10 and data["current"] is True and data["problems"] == []


def test_custom_destination(ws, repo):
    assert run(ws, repo, "--to", "handoff/ak") == 0
    assert (repo / "handoff" / "ak" / se.LOCK_NAME).is_file()


def test_exit_2_cases(ws, repo, tmp_path, capsys):
    assert run(tmp_path / "nope", repo) == 2
    bare = tmp_path / "bare"
    bare.mkdir()
    assert run(bare, repo) == 2
    plain = tmp_path / "plain"
    plain.mkdir()
    assert run(ws, plain) == 2
    assert run(ws, repo, "--to", "..") == 2
    assert run(ws, repo, "--to", ".") == 2
    assert run(ws, repo, "--to", str(tmp_path / "elsewhere")) == 2
    assert not (tmp_path / "elsewhere").exists()
    assert "error:" in capsys.readouterr().err


def test_reachable_note_when_repo_is_inside_the_workspace(ws, tmp_path, capsys):
    inner = ws / "project"
    inner.mkdir()
    subprocess.run(["git", "init", "-q", str(inner)], check=True)
    run(ws, inner)
    assert "AK_RUN_DIR can point at it directly" in capsys.readouterr().out


def test_no_note_when_apart(ws, repo, capsys):
    run(ws, repo)
    assert "note:" not in capsys.readouterr().out


def test_cli_exit_codes_and_lf(ws, repo):
    # the real script as a process; conformance is not stubbed there, so give it run-state
    write(ws / "run-state.json", json.dumps({"phase_gates": {"phase2": "PUBLISHED"}}))
    cmd = [sys.executable, str(SCRIPT), "--workspace", str(ws), "--repo", str(repo)]
    assert subprocess.run(cmd, capture_output=True).returncode == 0
    assert subprocess.run(cmd + ["--check"], capture_output=True).returncode == 0
    bad = subprocess.run([sys.executable, str(SCRIPT), "--workspace", str(ws / "x"), "--repo", str(repo)],
                         capture_output=True)
    assert bad.returncode == 2
    assert b"\r" not in SCRIPT.read_bytes() and b"\r" not in Path(__file__).read_bytes()
    assert b"\r" not in (repo / "extraction" / se.LOCK_NAME).read_bytes()
