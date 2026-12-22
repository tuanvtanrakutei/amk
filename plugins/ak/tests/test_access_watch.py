"""Ending a run that a dialog of the application holds.

The windows themselves need a Windows desktop with Access; what is checked here is which
dialogs count, how long one must stand, and that the script being watched is ended.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
if str(PACKAGE / "scripts") not in sys.path:
    sys.path.insert(0, str(PACKAGE / "scripts"))

import access_watch as watch  # noqa: E402

ERROR = {"title": "Microsoft Visual Basic", "text": ["Run-time error '2427':\n\nNo value."],
         "buttons": ["&End", "&Debug", "&Help"]}
PROGRESS = {"title": "Printing", "text": ["Now outputting page 3"], "buttons": ["Cancel"]}


def test_a_progress_window_does_not_wait_for_a_person() -> None:
    assert watch.waits_for_a_person(ERROR) is True
    assert watch.waits_for_a_person(PROGRESS) is False
    assert watch.waits_for_a_person({"title": "", "buttons": []}) is False
    assert watch.waits_for_a_person({"title": "x", "buttons": ["&Cancel", "OK"]}) is True


def test_a_dialog_holds_only_once_it_has_stood_unchanged() -> None:
    hold = watch.Hold(10)
    assert hold.look([ERROR], 0) == "" and hold.look([ERROR], 9) == ""
    assert "Run-time error '2427': No value." in hold.look([ERROR], 10)
    # Another dialog, or none in between, starts the time again.
    hold = watch.Hold(10)
    hold.look([ERROR], 0)
    assert hold.look([], 5) == "" and hold.look([ERROR], 11) == "" and hold.look([ERROR], 20) == ""
    assert hold.look([ERROR], 21) != ""


def test_a_compile_error_is_told_from_a_run_time_error() -> None:
    assert watch.is_compile_error(watch.describe(ERROR)) is False
    assert watch.is_compile_error("Microsoft Visual Basic: Compile error: Variable not defined") is True
    assert watch.is_compile_error("Microsoft Office Access: pick a file") is False


def test_a_run_that_ends_by_itself_has_no_reason(tmp_path: Path) -> None:
    printed, ended = watch.run_watched([sys.executable, "-c", "print('done')"], tmp_path / "pid", 30)
    assert printed == "done" and ended == ""


def test_a_held_run_is_ended_and_says_what_held_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    closed: list[Path] = []
    monkeypatch.setattr(watch, "open_dialogs", lambda _pid: [ERROR])
    monkeypatch.setattr(watch, "end_process", closed.append)
    # Closing Access lets the script finish: here it ends on its own a moment later.
    _printed, ended = watch.run_watched([sys.executable, "-c", "import time; time.sleep(2)"], tmp_path / "pid", 30, 0.2)
    assert ended.startswith("held by a dialog: Microsoft Visual Basic") and closed == [tmp_path / "pid"]


def test_a_run_past_its_time_is_ended(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(watch, "open_dialogs", lambda _pid: [])
    _printed, ended = watch.run_watched([sys.executable, "-c", "import time; time.sleep(2)"], tmp_path / "pid", 0.3)
    assert ended == "not finished in 0.3s"
