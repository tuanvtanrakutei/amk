from __future__ import annotations

import json
import subprocess
import zipfile
from pathlib import Path

import export_package as ep
import pytest


def _db(tmp_path: Path) -> Path:
    path = tmp_path / "A99.mdb"
    path.write_bytes(b"not a real database")
    return path


def _run(tmp_path: Path, *extra: str) -> int:
    return ep.main(["--database", str(_db(tmp_path)), "--app-id", "A99", "--zip", str(tmp_path / "out.zip"), *extra])


def test_refuses_off_windows(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(ep.platform, "system", lambda: "Linux")
    assert _run(tmp_path, "--authorize", ep.AUTHORIZATION) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "NOT_APPLICABLE"


def test_refuses_without_authorization(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(ep.platform, "system", lambda: "Windows")
    assert _run(tmp_path) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "REFUSED"
    assert not (tmp_path / "out.zip").exists()


def test_refuses_to_overwrite_existing_zip(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(ep.platform, "system", lambda: "Windows")
    (tmp_path / "out.zip").write_bytes(b"keep")
    assert _run(tmp_path, "--authorize", ep.AUTHORIZATION) == 2
    assert (tmp_path / "out.zip").read_bytes() == b"keep"


def _fake_extraction(tiers_objects: bool, status: str = "EXTRACTED"):
    """Stand in for extract_access.py: write the tree it would, never touch Access."""

    def fake(command, **kwargs):
        if "extract_access.py" not in command[1]:
            return real(command, **kwargs)
        stage = Path(command[command.index("--output-dir") + 1]) / "A99" / ep.SESSION_ID
        (stage / "schema").mkdir(parents=True)
        (stage / "queries").mkdir()
        (stage / "schema" / "tables.json").write_text("[]", encoding="utf-8")
        (stage / "schema" / "relations.json").write_text("[]", encoding="utf-8")
        (stage / "queries" / "q1.sql").write_text("SELECT 1;\n", encoding="utf-8")
        (stage / "access-extraction.json").write_text("{}", encoding="utf-8")  # receipt: must not travel
        if tiers_objects:
            (stage / "forms").mkdir()
            (stage / "forms" / "F1.txt").write_text("Version =20\n", encoding="utf-8")
        receipt = {"status": status, "warnings": [], "runtime": {
            "dao_tier": {"used": True}, "object_export_tier": {"used": tiers_objects}}}
        (stage / "access-extraction.json").write_text(json.dumps(receipt), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, "", "")

    real = subprocess.run
    return fake


def test_packs_the_extraction_into_a_verified_zip_and_cleans_up(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(ep.platform, "system", lambda: "Windows")
    monkeypatch.setattr(ep.subprocess, "run", _fake_extraction(True))
    seen: list[Path] = []
    original = ep.tempfile.mkdtemp

    def tracked(prefix: str) -> str:
        seen.append(Path(original(prefix=prefix)))
        return str(seen[-1])

    monkeypatch.setattr(ep.tempfile, "mkdtemp", tracked)
    assert _run(tmp_path, "--authorize", ep.AUTHORIZATION) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["status"] == "WRITTEN"
    assert summary["tiers"] == {"dao": True, "access_host_object_export": True}
    names = set(zipfile.ZipFile(tmp_path / "out.zip").namelist())
    assert names == {"import-source-manifest.yaml", "export-manifest.txt", "forms/F1.txt",
                     "queries/q1.sql", "schema/tables.json", "schema/relations.json"}
    assert "access-extraction.json" not in names
    assert not seen[0].exists()
    manifest = zipfile.ZipFile(tmp_path / "out.zip").read("import-source-manifest.yaml").decode()
    assert "source_database" in manifest and "A99.mdb" in manifest


def test_dao_only_run_says_what_it_lacks(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(ep.platform, "system", lambda: "Windows")
    monkeypatch.setattr(ep.subprocess, "run", _fake_extraction(False, "PARTIAL"))
    assert _run(tmp_path, "--authorize", ep.AUTHORIZATION) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["status"] == "PARTIAL"
    assert any("Access host tier did not run" in item for item in summary["lacks"])


def test_blocked_extraction_writes_no_zip(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(ep.platform, "system", lambda: "Windows")

    def blocked(command, **kwargs):
        return subprocess.CompletedProcess(command, 3, '{"status": "BLOCKED"}', "")

    monkeypatch.setattr(ep.subprocess, "run", blocked)
    assert _run(tmp_path, "--authorize", ep.AUTHORIZATION) == 3
    assert json.loads(capsys.readouterr().out)["status"] == "BLOCKED"
    assert not (tmp_path / "out.zip").exists()


def test_extras_are_added_and_only_the_declared_folders(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(ep.platform, "system", lambda: "Windows")
    monkeypatch.setattr(ep.subprocess, "run", _fake_extraction(True))
    extras = tmp_path / "input"
    (extras / "documents").mkdir(parents=True)
    (extras / "documents" / "spec.txt").write_text("x", encoding="utf-8")
    (extras / "notes").mkdir()
    (extras / "notes" / "a.txt").write_text("y", encoding="utf-8")
    assert _run(tmp_path, "--authorize", ep.AUTHORIZATION, "--extras", str(extras)) == 0
    names = set(zipfile.ZipFile(tmp_path / "out.zip").namelist())
    assert "documents/spec.txt" in names
    assert not any(name.startswith("notes/") for name in names)


def test_extras_carry_interview_records(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(ep.platform, "system", lambda: "Windows")
    monkeypatch.setattr(ep.subprocess, "run", _fake_extraction(True))
    extras = tmp_path / "input"
    (extras / "interviews").mkdir(parents=True)
    (extras / "interviews" / "Order Support 2026-01-05.md").write_text("Q1: A: yes", encoding="utf-8")
    (extras / "interviews" / "受注確認.md").write_text("synthetic", encoding="utf-8")
    assert _run(tmp_path, "--authorize", ep.AUTHORIZATION, "--extras", str(extras)) == 0
    names = set(zipfile.ZipFile(tmp_path / "out.zip").namelist())
    assert "interviews/Order Support 2026-01-05.md" in names
    assert "interviews/受注確認.md" in names


def test_extras_carry_scope_decisions(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(ep.platform, "system", lambda: "Windows")
    monkeypatch.setattr(ep.subprocess, "run", _fake_extraction(True))
    extras = tmp_path / "input"
    (extras / "target-intent").mkdir(parents=True)
    (extras / "target-intent" / "TI-001 drop the fax export.md").write_text("# TI-001", encoding="utf-8")
    assert _run(tmp_path, "--authorize", ep.AUTHORIZATION, "--extras", str(extras)) == 0
    names = set(zipfile.ZipFile(tmp_path / "out.zip").namelist())
    assert "target-intent/TI-001 drop the fax export.md" in names
