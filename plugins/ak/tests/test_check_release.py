"""A release stops on a version written differently anywhere, and on a reference set it did not run."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
REPO = PACKAGE.parents[1]
SCRIPT = PACKAGE / "scripts" / "check_release.py"
sys.path.insert(0, str(PACKAGE / "scripts"))

import check_release  # noqa: E402


def run(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                          encoding="utf-8", env=env)


def repo_copy(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / ".claude-plugin").mkdir(parents=True)
    shutil.copy(REPO / ".claude-plugin" / "marketplace.json", root / ".claude-plugin" / "marketplace.json")
    for name in ("CITATION.cff", "CHANGELOG.md"):
        shutil.copy(REPO / name, root / name)
    return root


def test_every_place_holds_the_same_version_in_this_repository():
    found = check_release.versions(REPO)
    assert len(set(found.values())) == 1, found
    assert None not in found.values(), found


def test_a_version_written_differently_stops_the_release(tmp_path):
    root = repo_copy(tmp_path)
    citation = root / "CITATION.cff"
    text = citation.read_text(encoding="utf-8")
    version = check_release.versions(REPO)["CITATION.cff"]
    citation.write_bytes(text.replace(f"version: {version}", "version: 0.0.1").encode("utf-8"))
    proc = run("--repo", str(root), "--skip-reference", "test")
    assert proc.returncode == 1
    assert "MISMATCH CITATION.cff: 0.0.1" in proc.stdout


def test_a_release_without_the_reference_set_cannot_run_unless_it_says_why(tmp_path):
    env = {k: v for k, v in __import__("os").environ.items() if k != "AK_REFERENCE_SET"}
    proc = run("--repo", str(REPO), env=env)
    assert proc.returncode == 2 and "AK_REFERENCE_SET" in proc.stdout
    skipped = run("--repo", str(REPO), "--skip-reference", "no reference set on this machine", env=env)
    assert skipped.returncode == 0
    assert "NOT RUN: no reference set on this machine" in skipped.stdout


def test_a_folder_without_a_changelog_is_not_a_repository(tmp_path):
    assert run("--repo", str(tmp_path), "--skip-reference", "x").returncode == 2
