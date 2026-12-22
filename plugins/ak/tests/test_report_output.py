"""The report-output capture's inputs and outputs that do not need Access (A115).

Running a report needs a Windows host with Access; what is checked here is everything around
it: which cases are accepted, how the code-behind decision is made, which file holds the
report, and the bytes the parity comparator reads.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
for _path in (PACKAGE / "contracts", PACKAGE / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import capture_report_output as report  # noqa: E402


def _cases(tmp_path: Path, data: object) -> Path:
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_without_a_cases_file_the_supplied_data_is_printed_once() -> None:
    assert report.read_cases(None) == [{"id": "supplied", "kind": "supplied", "tables": None}]


def test_a_case_keeps_its_id_kind_and_tables(tmp_path: Path) -> None:
    path = _cases(tmp_path, {"cases": [{"id": "empty", "kind": "empty", "tables": {"orders": []}},
                                       {"id": "two-rows", "tables": {"orders": [{"code": 1}, {"code": 2}]}}]})
    found = report.read_cases(path)
    assert [c["id"] for c in found] == ["empty", "two-rows"]
    assert found[1]["kind"] == "" and found[1]["tables"]["orders"][1] == {"code": 2}


@pytest.mark.parametrize("data", [
    [],
    {"cases": []},
    {"cases": [{"id": "a b", "tables": {"t": []}}]},
    {"cases": [{"id": "../up", "tables": {"t": []}}]},
    {"cases": [{"id": "x", "tables": {"t": []}}, {"id": "x", "tables": {"t": []}}]},
    {"cases": [{"id": "x", "tables": {}}]},
    {"cases": [{"id": "x", "tables": {"t": [1, 2]}}]},
    {"cases": ["x"]},
])
def test_a_case_that_cannot_name_a_file_or_fill_a_table_is_refused(tmp_path: Path, data: object) -> None:
    with pytest.raises(report.CaseError):
        report.read_cases(_cases(tmp_path, data))


def test_auto_keeps_code_only_where_a_runtime_capture_loaded_it(tmp_path: Path) -> None:
    assert report.code_mode(tmp_path, "auto")[0] == "strip"
    record = tmp_path / report.RUNTIME_VIEW
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({"code_removed": True}), encoding="utf-8")
    assert report.code_mode(tmp_path, "auto")[0] == "strip"
    record.write_text(json.dumps({"code_removed": False}), encoding="utf-8")
    assert report.code_mode(tmp_path, "auto")[0] == "keep"
    assert report.code_mode(tmp_path, "keep") == ("keep", "--code keep")


def test_code_stripped_by_choice_is_not_reported_as_code_that_does_not_load(tmp_path: Path) -> None:
    record = tmp_path / report.RUNTIME_VIEW
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({"code_removed": True, "vba": {"APP": {"status": "untested"}}}), encoding="utf-8")
    mode, why = report.code_mode(tmp_path, "auto")
    assert mode == "strip" and "--code strip" in why and "--code keep" in why
    record.write_text(json.dumps({"code_removed": True, "vba": {"APP": {"status": "fails"}}}), encoding="utf-8")
    assert "could not load" in report.code_mode(tmp_path, "auto")[1]


def test_rows_are_written_as_the_comparator_reads_them() -> None:
    data = report.rows_bytes([{"発注日": "2026-09-30", "店舗コード": 100001, "店舗名": "試験 店"}])
    assert data.endswith(b"]\n") and b"\r" not in data
    assert json.loads(data.decode("utf-8"))[0]["店舗名"] == "試験 店"
    assert report.rows_bytes([]) == b"[]\n"


def test_a_named_database_is_found_by_file_name_or_stem(tmp_path: Path) -> None:
    files = [tmp_path / "front.mdb", tmp_path / "back.mdb"]
    assert report.front_file(tmp_path, files, "back") == files[1]
    assert report.front_file(tmp_path, files, "front.mdb") == files[0]
    assert report.front_file(tmp_path, files, "missing") is None


def test_with_no_bundle_only_a_single_file_is_taken_without_a_name(tmp_path: Path) -> None:
    one = [tmp_path / "only.mdb"]
    assert report.front_file(tmp_path, one, None) == one[0]
    assert report.front_file(tmp_path, [tmp_path / "a.mdb", tmp_path / "b.mdb"], None) is None


def test_printing_needs_the_authorization(capsys: pytest.CaptureFixture[str]) -> None:
    assert report.main(["--app-root", ".", "--report", "R"]) == 2
    assert "access_snapshot_extract" in capsys.readouterr().err


def test_a_preview_short_of_its_pages_is_missing_them() -> None:
    run = {"output_kind": "preview-png", "pages_total": 40, "pages_captured": 1}
    assert report.missing_pages(run, 0) == 39
    # Fewer pages on request is not a gap; fewer than requested is.
    assert report.missing_pages({**run, "pages_captured": 5}, 5) == 0
    assert report.missing_pages(run, 5) == 4
    assert report.missing_pages({**run, "pages_captured": 40}, 60) == 0
    assert report.missing_pages({"output_kind": "pdf"}, 0) == 0


def test_a_form_value_needs_the_form_that_holds_it() -> None:
    assert report.read_form_values([], None) == {}
    assert report.read_form_values(["person=A=B", "month="], "F") == {"person": "A=B", "month": ""}
    with pytest.raises(report.CaseError):
        report.read_form_values(["person=A"], None)
    with pytest.raises(report.CaseError):
        report.read_form_values(["person"], "F")


def _print_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answers: list, *, outside: bool = False,
               **options: object) -> tuple[int, dict, list[list[str]]]:
    """Run `capture` with Access replaced by canned answers: (exit code, the run's record, commands)."""
    front = tmp_path / "input" / ("App.mdb" if outside else "access/App.mdb")
    front.parent.mkdir(parents=True, exist_ok=True)
    front.write_bytes(b"synthetic")
    commands: list[list[str]] = []

    def run(command: list[str], *_args: object) -> tuple[str, str]:
        commands.append(command)
        payload, ended = answers[len(commands) - 1]
        if payload is not None:
            for name in payload.get("files", []):
                (Path(command[command.index("-OutDir") + 1]) / name).write_bytes(b"png")
            Path(command[command.index("-Out") + 1]).write_text(json.dumps(payload), encoding="utf-8")
        return "", ended
    monkeypatch.setattr(report.access_watch, "run_watched", run)
    monkeypatch.setattr(report.access_runtime, "inspect_access_runtime",
                        lambda: {"selected_host": {"status": "READY", "path": "powershell"}})
    monkeypatch.setattr(report.mockup, "access_files", lambda _root: [] if outside else [front])
    monkeypatch.setattr(report, "front_file", lambda *_a: front)
    code = report.capture(tmp_path, "Orders", report.read_cases(None), None, "keep", 30, **options)
    record = json.loads((tmp_path / report.OUTPUT).read_text(encoding="utf-8"))
    return code, record["reports"][0]["runs"][0], commands


WHOLE = {"output_kind": "preview-png", "files": ["supplied-p001.png", "supplied-p002.png"], "pages_total": 2,
         "pages_captured": 2, "fields": ["id"], "rows": [{"id": 1}, {"id": 2}], "log": [], "error": ""}


def test_a_report_with_every_page_captured_succeeds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code, run, _ = _print_one(tmp_path, monkeypatch, [(WHOLE, "")])
    assert code == 0 and run["error"] == "" and run["row_count"] == 2 and run["pages_total"] == 2


def test_a_report_with_a_page_missing_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                            capsys: pytest.CaptureFixture[str]) -> None:
    code, run, _ = _print_one(tmp_path, monkeypatch, [({**WHOLE, "pages_total": 40}, "")])
    assert code == 1 and run["error"] == "38 of 40 page(s) not captured"
    assert "2 of 40 page(s)" in capsys.readouterr().out


def test_a_dialog_ends_the_case_without_a_retry_and_its_words_are_kept(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    held = "held by a dialog: Microsoft Visual Basic: Run-time error '2427'"
    broken = {**WHOLE, "files": [], "pages_captured": 0, "pages_total": 0, "fields": [], "rows": [], "error": "RPC failed"}
    code, run, commands = _print_one(tmp_path, monkeypatch, [(broken, held)])
    assert code == 1 and len(commands) == 1
    assert run["error"].startswith(held)
    # The rows were never read: that is not a report with no rows.
    assert run["row_count"] is None and run["rows_file"] == ""


def test_any_other_failure_is_still_tried_twice(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code, _run, commands = _print_one(tmp_path, monkeypatch, [({"error": "Not a valid password.", "log": []}, ""), (WHOLE, "")])
    assert code == 0 and len(commands) == 2


def test_a_front_end_outside_input_access_is_printed_too(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code, run, commands = _print_one(tmp_path, monkeypatch, [(WHOLE, "")], outside=True, form="Orders",
                                     form_values={"person": "x"}, max_pages=2)
    assert code == 0 and run["form"]["name"] == "Orders"
    command = commands[0]
    assert Path(command[command.index("-Database") + 1]).name == "App.mdb"
    assert command[command.index("-OpenForm") + 1] == "Orders" and command[command.index("-MaxPages") + 1] == "2"
