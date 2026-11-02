from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "modernize" / "scripts"))

import stage_brief  # noqa: E402

REGISTRY = """# Registry

| screen | screen_key | url_segment | module | module_prefix | fe_route | status_be | status_fe |
|---|---|---|---|---|---|---|---|
| Widget Entry | widget-entry | widgets | sales | SAL | /widgets | implemented | not_started |
| Other Screen | other-screen | others | sales | SAL | /others | not_started | not_started |
"""


def make_docs(tmp_path: Path, stage: str = "code-be", missing: str = "", unfilled: str = "") -> Path:
    docs = tmp_path / "docs"
    docs.mkdir(parents=True)
    (docs / "Screens_Registry.md").write_text(REGISTRY, encoding="utf-8", newline="\n")
    rows = ["| Key | Value | Note |", "|---|---|---|"]
    for key in sorted(set(stage_brief.card_keys(stage)) | {"AK_RUN_DIR"}):
        if key == missing:
            continue
        value = "{{%s}}" % key if key == unfilled else ("n/a" if key == "AK_RUN_DIR" else f"value-of-{key}")
        rows.append(f"| `{key}` | `{value}` | note |")
    (docs / "PROJECT_CONFIG.md").write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    return docs


def run(capsys, docs: Path, *extra: str, screen: str = "Widget Entry", stage: str = "code-be") -> tuple[int, str, str]:
    code = stage_brief.main(["--docs", str(docs), "--screen", screen, "--stage", stage, *extra])
    out = capsys.readouterr()
    return code, out.out, out.err


@pytest.fixture(autouse=True)
def no_env_run_dir(monkeypatch):
    monkeypatch.delenv("AK_RUN_DIR", raising=False)


def test_key_used_by_the_card_is_resolved(tmp_path, capsys):
    keys = stage_brief.card_keys("code-be")
    assert keys
    code, out, _ = run(capsys, make_docs(tmp_path))
    assert code == 0
    first = next(k for k in keys if k != "AK_RUN_DIR")
    assert f"{first} = value-of-{first}" in out


def test_missing_and_unfilled_keys_are_marked(tmp_path, capsys):
    keys = [k for k in stage_brief.card_keys("code-be") if k != "AK_RUN_DIR"]
    docs = make_docs(tmp_path, missing=keys[0], unfilled=keys[1])
    code, out, _ = run(capsys, docs)
    assert code == 0
    assert f"{keys[0]} = MISSING" in out
    assert f"{keys[1]} = UNFILLED" in out
    assert "stops the stage" in out


def test_screen_found_by_name_and_by_key(tmp_path, capsys):
    docs = make_docs(tmp_path)
    for given in ("Widget Entry", "widget-entry"):
        code, out, _ = run(capsys, docs, screen=given)
        assert code == 0
        assert "screen_key = widget-entry" in out
        assert "fe_route = /widgets" in out
        assert "status_fe = not_started" in out
        assert "Other Screen" not in out


def test_unknown_screen_and_unknown_card_exit_2(tmp_path, capsys):
    docs = make_docs(tmp_path)
    assert run(capsys, docs, screen="No Such")[0] == 2
    code, _, err = run(capsys, docs, stage="no-such-card")
    assert code == 2 and "unknown card" in err


def test_missing_config_or_registry_exits_2(tmp_path, capsys):
    docs = make_docs(tmp_path)
    (docs / "PROJECT_CONFIG.md").unlink()
    assert run(capsys, docs)[0] == 2
    docs2 = make_docs(tmp_path / "second")
    (docs2 / "Screens_Registry.md").unlink()
    assert run(capsys, docs2)[0] == 2


def test_card_names_come_from_cards_json_and_every_card_has_files():
    names = stage_brief.card_names()
    assert "parent" in names and "code-be" in names
    for name in names:
        assert stage_brief.card_files(name)


def test_tier_phase_gates(tmp_path, capsys):
    run_dir = tmp_path / "ak"
    run_dir.mkdir()
    (run_dir / "run-state.json").write_text(
        json.dumps({"phase_gates": {"phase2": "PUBLISHED", "phase4": "NOT_REQUESTED", "phase5": "PENDING"}}),
        encoding="utf-8", newline="\n")
    code, out, _ = run(capsys, make_docs(tmp_path), "--ak", str(run_dir))
    assert code == 0
    assert "tier = phase_gates" in out
    assert "phase2 = PUBLISHED" in out and "phase4 = NOT_REQUESTED" in out and "phase5 = PENDING" in out


def test_tier_lock(tmp_path, capsys):
    run_dir = tmp_path / "repo" / "extraction"
    run_dir.mkdir(parents=True)
    (run_dir / "extraction.lock.json").write_text(
        json.dumps({"workspace": "/some/workspace", "phases": {"2": "PUBLISHED"}}), encoding="utf-8", newline="\n")
    code, out, _ = run(capsys, make_docs(tmp_path), "--ak", str(run_dir))
    assert code == 0
    assert "tier = lock" in out
    assert "2: PUBLISHED" in out
    assert "sync_extraction.py" in out and "--check" in out and "/some/workspace" in out


def test_tier_conformance(tmp_path, capsys):
    run_dir = tmp_path / "ws"
    (run_dir / "output").mkdir(parents=True)
    (run_dir / "manifest.yaml").write_text("app: x\n", encoding="utf-8", newline="\n")
    code, out, _ = run(capsys, make_docs(tmp_path), "--ak", str(run_dir))
    assert code == 0
    assert "tier = conformance" in out
    root = stage_brief.PLUGIN_ROOT
    assert f'python "{root / "scripts" / "ak.py"}" conformance --outputs {run_dir / "output"}' in out


def test_tier_none_for_empty_folder_na_and_environment(tmp_path, capsys, monkeypatch):
    docs = make_docs(tmp_path)
    empty = tmp_path / "empty"
    empty.mkdir()
    assert "tier = none" in run(capsys, docs, "--ak", str(empty))[1]
    assert "tier = none" in run(capsys, docs)[1]  # config says n/a
    run_dir = tmp_path / "envrun"
    run_dir.mkdir()
    (run_dir / "run-state.json").write_text('{"phase_gates": {}}', encoding="utf-8", newline="\n")
    monkeypatch.setenv("AK_RUN_DIR", str(run_dir))
    assert "tier = phase_gates" in run(capsys, docs)[1]


def test_plugin_root_is_absolute_and_holds_the_cards(tmp_path, capsys):
    code, out, _ = run(capsys, make_docs(tmp_path))
    first = out.splitlines()[1]
    root = Path(first)
    assert root.is_absolute()
    assert (root / "modernize" / "cards").is_dir() and (root / "scripts").is_dir()
    assert "${CLAUDE_PLUGIN_ROOT}" in out


def test_json_parses(tmp_path, capsys):
    code, out, _ = run(capsys, make_docs(tmp_path), "--json", stage="parent")
    brief = json.loads(out)
    assert code == 0
    assert brief["registry"]["screen_key"] == "widget-entry"
    assert Path(brief["plugin_root"]).is_absolute()
    assert brief["evidence"]["tier"] == "none"
    assert brief["stage"] == "parent"


def test_writes_no_file(tmp_path, capsys):
    docs = make_docs(tmp_path)
    before = sorted(p.name for p in tmp_path.rglob("*"))
    run(capsys, docs)
    assert sorted(p.name for p in tmp_path.rglob("*")) == before
