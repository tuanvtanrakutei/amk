"""screen_paths.py: one resolver for a screen's artifacts in the stage-folder and the per-screen layout (A140)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "modernize" / "scripts"))

import screen_paths as sp  # noqa: E402

SCREEN, KEY = "Order Entry", "order-entry"


def touch(path: Path, text: str = "x\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_a_new_screen_gets_the_per_screen_layout(tmp_path):
    assert sp.layout(tmp_path, SCREEN, KEY) == "screens"
    assert sp.artifact(tmp_path, SCREEN, KEY, "contract") == tmp_path / "screens" / KEY / "contract.md"
    assert sp.artifact(tmp_path, SCREEN, KEY, "evidence") == tmp_path / "screens" / KEY / "evidence"
    assert sp.artifact(tmp_path, SCREEN, KEY, "owner-answer") == tmp_path / "screens" / KEY / "owner-review.json"


def test_a_screen_in_the_old_layout_stays_there(tmp_path):
    touch(tmp_path / "Screen_plans" / f"{SCREEN}.md")

    assert sp.layout(tmp_path, SCREEN, KEY) == "stages"
    assert sp.artifact(tmp_path, SCREEN, KEY, "contract") == tmp_path / "Screen_plans" / f"{SCREEN}.md"
    # Not written yet, still in the screen's own layout: a screen is never split across the two.
    assert sp.artifact(tmp_path, SCREEN, KEY, "code-review") == tmp_path / "Code_Review" / f"{SCREEN}.md"
    assert sp.artifact(tmp_path, SCREEN, KEY, "evidence") == tmp_path / "Test_Instruction" / KEY
    assert sp.artifact(tmp_path, SCREEN, KEY, "owner-review") == tmp_path / "Final_Acceptance" / f"{SCREEN}.md"


def test_the_new_path_wins_when_both_exist(tmp_path):
    touch(tmp_path / "Screen_plans" / f"{SCREEN}.md")
    new = touch(tmp_path / "screens" / KEY / "contract.md")

    assert sp.layout(tmp_path, SCREEN, KEY) == "screens"
    assert sp.artifact(tmp_path, SCREEN, KEY, "contract") == new


def test_a_kind_one_layout_lacks_resolves_to_none(tmp_path):
    assert sp.artifact(tmp_path, SCREEN, KEY, "coding-record") is None
    touch(tmp_path / "Coding_Records" / f"{SCREEN}.md")
    assert sp.artifact(tmp_path, SCREEN, KEY, "coding-record") == tmp_path / "Coding_Records" / f"{SCREEN}.md"
    assert sp.artifact(tmp_path, SCREEN, KEY, "assets") is None


def test_an_unknown_kind_is_refused(tmp_path):
    with pytest.raises(ValueError):
        sp.artifact(tmp_path, SCREEN, KEY, "plan")


def test_the_ui_state_record_reads_either_name(tmp_path):
    old = tmp_path / "Test_Instruction" / KEY
    touch(old / "ui-signoff.json", "[]")
    assert sp.ui_states(old) == old / "ui-signoff.json"
    new = tmp_path / "screens" / KEY / "evidence"
    new.mkdir(parents=True)
    assert sp.ui_states(new) == new / "ui-states.json"
    touch(new / "ui-states.json", "[]")
    assert sp.ui_states(new) == new / "ui-states.json"


def test_the_command_lists_every_kind(tmp_path, capsys):
    touch(tmp_path / "screens" / KEY / "contract.md")

    assert sp.main(["--docs", str(tmp_path), "--screen", SCREEN, "--key", KEY, "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["layout"] == "screens"
    assert set(out["paths"]) == set(sp.KINDS)
    assert out["exists"]["contract"] is True and out["exists"]["tests"] is False
    assert out["paths"]["coding-record"] is None


def test_an_unusable_docs_folder_exits_2(tmp_path):
    assert sp.main(["--docs", str(tmp_path / "nope"), "--screen", SCREEN, "--key", KEY]) == 2


def test_a_mixed_screen_has_one_coding_target_and_it_is_the_evidence_folder(tmp_path):
    touch(tmp_path / "screens" / KEY / "contract.md")
    old = touch(tmp_path / "Coding_Records" / f"{SCREEN}.md")

    assert sp.coding_target(tmp_path, SCREEN, KEY) == tmp_path / "screens" / KEY / "evidence" / "coding.json"
    assert sp.coding_target(tmp_path, SCREEN, KEY) == sp.artifact(tmp_path, SCREEN, KEY, "coding-facts")
    assert sp.artifact(tmp_path, SCREEN, KEY, "coding-record") == old   # readable, never the write target


def test_the_coding_target_of_an_old_layout_screen_is_its_coding_record(tmp_path):
    touch(tmp_path / "Screen_plans" / f"{SCREEN}.md")

    assert sp.coding_target(tmp_path, SCREEN, KEY) == tmp_path / "Coding_Records" / f"{SCREEN}.md"
    assert sp.coding_target(tmp_path / "empty", SCREEN, KEY) == tmp_path / "empty" / "screens" / KEY / "evidence" / "coding.json"
