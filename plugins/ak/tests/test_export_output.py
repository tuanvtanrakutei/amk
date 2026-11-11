"""The export-output capture's reading of the code, and what does not need Access.

Replaying a procedure needs a Windows host with Access; what is checked here is which
procedures count as exporting, the steps read out of them, how a path is resolved, and which
supplied workbook an export writes into.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
for _path in (PACKAGE / "contracts", PACKAGE / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import capture_export_output as export  # noqa: E402

PATHS = '''Option Compare Database
Public Const ListPath = "C:\\work\\order-list0.xls"
'Public Const ListPath = "C:\\test\\order-list0.xls"
Public Const CsvPath = "C:\\work\\"
'''

EXPORTS = '''Option Compare Database

Function ExportList()
    DoCmd.SetWarnings False
On Error Resume Next
    DoCmd.DeleteObject acTable, "ListOut"
On Error GoTo Err_
    DoCmd.OpenQuery "Make ListOut", acNormal, acEdit
    If (True) Then
        DoCmd.TransferSpreadsheet acExport, 8, "ListOut", _
                                   ListPath, True, "Data!A:J"
    End If
    Call Shell("excel.exe " & ListPath, 1)
Exit_:
    Exit Function
Err_:
    MsgBox Error$
    Resume Exit_
End Function

Sub ExportCsv()
    CurrentDb.Execute "DELETE FROM Staging"
    DoCmd.RunSQL "INSERT INTO Staging SELECT * FROM Orders"
    DoCmd.TransferText acExportDelim, "Csv Spec", "Staging", CsvPath & "orders.csv", True
    If Me.Dirty Then DoCmd.OpenQuery "Touch"
    DoCmd.OutputTo acOutputQuery, "Totals", acFormatXLS, CsvPath & Format(Date, "yyyymmdd") & ".xls"
End Sub

Sub ImportOnly()
    DoCmd.TransferSpreadsheet acImport, 8, "Inbox", "C:\\in\\x.xls", True
End Sub
'''

FORM = '''Private Sub cmdExport_Click()
    ExportList
End Sub

Private Sub cmdPrint_Click()
    DoCmd.OpenReport "Daily", acViewPreview
End Sub
'''


def _records() -> list[dict]:
    return [{"name": "Paths", "text": PATHS}, {"name": "Exports", "text": EXPORTS},
            {"name": "Menu", "text": FORM}]


def _by_name() -> dict[str, export.Procedure]:
    return {p.name: p for p in export.procedures(_records())}


def test_only_procedures_that_write_a_file_are_listed() -> None:
    assert sorted(_by_name()) == ["ExportCsv", "ExportList", "cmdExport_Click"]


def test_the_steps_run_in_the_order_the_code_writes_them() -> None:
    steps = _by_name()["ExportList"].steps
    assert [s["kind"] for s in steps] == ["delete_table", "open_query", "export"]
    assert steps[0]["name"] == "ListOut" and steps[1]["name"] == "Make ListOut"
    out = steps[2]
    assert (out["verb"], out["type"], out["source"], out["range"], out["has_field_names"]) == \
        ("TransferSpreadsheet", 8, "ListOut", "Data!A:J", True)


def test_a_path_resolves_through_a_constant_of_another_module() -> None:
    out = _by_name()["ExportList"].exports[0]
    assert out["path_literal"] and out["path_expression"] == "C:\\work\\order-list0.xls"
    assert export.target_name(out) == "order-list0.xls"


def test_lines_left_out_of_the_replay_are_kept() -> None:
    assert _by_name()["ExportList"].skipped == ['Call Shell("excel.exe " & ListPath, 1)']


def test_a_call_to_an_application_procedure_is_followed() -> None:
    steps = _by_name()["cmdExport_Click"].steps
    assert [s["kind"] for s in steps] == ["delete_table", "open_query", "export"]
    assert _by_name()["cmdExport_Click"].skipped == ['Call Shell("excel.exe " & ListPath, 1)']


def test_a_label_ending_in_an_underscore_is_not_a_line_continuation() -> None:
    # `Resume Exit_` followed by `End Function` once read as one line, and the procedure
    # ran on into the next one.
    assert _by_name()["ExportList"].steps[-1]["kind"] == "export"
    assert "ExportCsv" in _by_name()


def test_sql_text_exports_and_one_line_ifs() -> None:
    proc = _by_name()["ExportCsv"]
    assert [s["kind"] for s in proc.steps] == ["execute", "run_sql", "export", "open_query", "export"]
    assert proc.steps[0]["sql"] == "DELETE FROM Staging"
    text = proc.steps[2]
    assert (text["verb"], text["type"], text["spec"], text["path_expression"]) == \
        ("TransferText", 2, "Csv Spec", "C:\\work\\orders.csv")
    out = proc.steps[4]
    assert (out["verb"], out["object_type"], out["format"], out["path_literal"]) == \
        ("OutputTo", 1, "Microsoft Excel (*.xls)", False)
    # A path known only at run time names the file after what is exported.
    assert export.target_name(out) == "Totals.xls"
    assert [s["seq"] for s in proc.exports] == [1, 2]


def test_a_constant_declared_twice_with_different_values_resolves_to_nothing() -> None:
    records = [{"name": "A", "text": 'Public Const P = "C:\\a.xls"'},
               {"name": "B", "text": 'Public Const P = "C:\\b.xls"\nSub X()\n'
                                     '    DoCmd.TransferSpreadsheet acExport, 8, "T", P\nEnd Sub\n'}]
    out = export.procedures(records)[0].exports[0]
    assert not out["path_literal"] and export.target_name(out) == "T.xls"


def test_a_supplied_workbook_is_found_by_name_or_without_its_trailing_digits(tmp_path: Path) -> None:
    documents = tmp_path / "input" / "documents"
    documents.mkdir(parents=True)
    plain = documents / "order-list.xls"
    plain.write_bytes(b"x")
    assert export.find_template(tmp_path, "order-list0.xls", []) == plain
    exact = documents / "order-list0.xls"
    exact.write_bytes(b"y")
    assert export.find_template(tmp_path, "order-list0.xls", []) == exact
    assert export.find_template(tmp_path, "other.xls", []) is None
    given = tmp_path / "given" / "other.xls"
    given.parent.mkdir()
    given.write_bytes(b"z")
    assert export.find_template(tmp_path, "other.xls", [given]) == given


def test_an_earlier_capture_is_never_taken_for_a_workbook(tmp_path: Path) -> None:
    captured = tmp_path / export.SAMPLES / "export-001" / "order-list0.xls"
    captured.parent.mkdir(parents=True)
    captured.write_bytes(b"x")
    assert export.find_template(tmp_path, "order-list0.xls", []) is None


def test_replaying_needs_the_authorization(capsys: pytest.CaptureFixture[str]) -> None:
    assert export.main(["--app-root", ".", "--procedure", "P"]) == 2
    assert "access_snapshot_extract" in capsys.readouterr().err


def test_listing_needs_no_authorization_but_a_bundle(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert export.main(["--app-root", str(tmp_path), "--list"]) == 2
    assert "acquire" in capsys.readouterr().err
