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
