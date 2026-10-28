"""One name per flag: every script that takes the docs folder takes `--docs` and `--docs-dir`, every script that
takes the extraction folder takes `--ak` and `--queue`, and a relative extraction folder means the same thing
wherever the script is started from (it is looked for from the repository root when the working directory has none).

A flag that exists under one name in one script and another name in the next made each agent read the script.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPTS = PACKAGE / "modernize" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import screen_decisions as sd  # noqa: E402


def help_text(script: str, *sub: str) -> str:
    done = subprocess.run([sys.executable, str(SCRIPTS / script), *sub, "--help"], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    return done.stdout


@pytest.mark.parametrize("script,sub", [
    ("validate_docs.py", ()), ("review_queue.py", ()), ("screen_record.py", ()), ("plan_batch.py", ()),
    ("repo_hygiene.py", ()), ("template_sync.py", ()),
    ("adr.py", ("new",)), ("adr.py", ("decide",)), ("adr.py", ("index",)), ("adr.py", ("check",)),
])
def test_the_docs_folder_has_both_names(script: str, sub: tuple[str, ...]) -> None:
    out = help_text(script, *sub)
    assert "--docs-dir" in out and "--docs" in out.replace("--docs-dir", "")


@pytest.mark.parametrize("script,sub", [
    ("screen_scope.py", ()), ("screen_decisions.py", ()), ("screen_rule_ids.py", ()), ("screen_record.py", ()),
    ("screen_rule_tests.py", ()), ("validate_docs.py", ()), ("adr.py", ("new",)), ("adr.py", ("check",)),
])
def test_the_extraction_folder_has_both_names(script: str, sub: tuple[str, ...]) -> None:
    out = help_text(script, *sub)
    assert "--ak" in out and "--queue" in out


def test_a_relative_folder_missing_from_the_working_directory_is_looked_for_from_the_repo_root(tmp_path, monkeypatch) -> None:
    repo = tmp_path / "repo"
    (repo / "deep" / "er").mkdir(parents=True)
    (repo / "run").mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    monkeypatch.chdir(repo / "deep" / "er")
    resolved = sd.resolve_run_dir("run")
    assert resolved is not None and resolved.resolve() == (repo / "run").resolve()
    # one that exists from the working directory wins, and a folder found nowhere is handed back for the caller to report
    (repo / "deep" / "er" / "run").mkdir()
    assert sd.resolve_run_dir("run").resolve() == (repo / "deep" / "er" / "run").resolve()
    assert sd.resolve_run_dir("nowhere") == Path("nowhere")
    assert sd.resolve_run_dir(None) is None


def test_ak_run_dir_in_the_environment_is_resolved_the_same_way(tmp_path, monkeypatch) -> None:
    repo = tmp_path / "repo"
    (repo / "sub").mkdir(parents=True)
    (repo / "run").mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    monkeypatch.chdir(repo / "sub")
    monkeypatch.setenv("AK_RUN_DIR", "run")
    assert sd.run_dir_from_environment().resolve() == (repo / "run").resolve()
    monkeypatch.delenv("AK_RUN_DIR")
    assert sd.run_dir_from_environment() is None


def test_a_relative_ak_works_from_a_subfolder_for_the_decisions_script(tmp_path) -> None:
    repo = tmp_path / "repo"
    (repo / "sub").mkdir(parents=True)
    (repo / "ws").mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "ws" / "A99_DecisionQueue.json").write_text('{"app_id": "A99", "items": [], "counts": {}}', encoding="utf-8")
    for flag in ("--queue", "--ak"):
        done = subprocess.run([sys.executable, str(SCRIPTS / "screen_decisions.py"), flag, "ws", "--screen", "X"],
                              cwd=repo / "sub", capture_output=True, text=True, encoding="utf-8")
        assert done.returncode == 0, done.stderr
