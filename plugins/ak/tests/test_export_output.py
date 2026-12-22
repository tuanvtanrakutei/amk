"""The export-output capture's reading of the code, and what does not need Access.

Replaying a procedure needs a Windows host with Access; what is checked here is which
procedures count as exporting, the steps read out of them, how a path is resolved, and which
supplied workbook an export writes into.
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

import capture_export_output as export  # noqa: E402

PATHS = '''Option Compare Database
Public Const ListPath = "C:\\work\\item-list0.xls"
'Public Const ListPath = "C:\\test\\item-list0.xls"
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
    assert out["path_literal"] and out["path_expression"] == "C:\\work\\item-list0.xls"
    assert export.target_name(out) == "item-list0.xls"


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
    plain = documents / "item-list.xls"
    plain.write_bytes(b"x")
    assert export.find_template(tmp_path, "item-list0.xls", []) == plain
    exact = documents / "item-list0.xls"
    exact.write_bytes(b"y")
    assert export.find_template(tmp_path, "item-list0.xls", []) == exact
    assert export.find_template(tmp_path, "other.xls", []) is None
    given = tmp_path / "given" / "other.xls"
    given.parent.mkdir()
    given.write_bytes(b"z")
    assert export.find_template(tmp_path, "other.xls", [given]) == given


def test_an_earlier_capture_is_never_taken_for_a_workbook(tmp_path: Path) -> None:
    captured = tmp_path / export.SAMPLES / "export-001" / "item-list0.xls"
    captured.parent.mkdir(parents=True)
    captured.write_bytes(b"x")
    assert export.find_template(tmp_path, "item-list0.xls", []) is None


def test_replaying_needs_the_authorization(capsys: pytest.CaptureFixture[str]) -> None:
    assert export.main(["--app-root", ".", "--procedure", "P"]) == 2
    assert "access_snapshot_extract" in capsys.readouterr().err


def test_listing_needs_no_authorization_but_a_bundle(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert export.main(["--app-root", str(tmp_path), "--list"]) == 2
    assert "acquire" in capsys.readouterr().err


# --- which supplied backend a link is re-pointed at ---------------------------------------------------

def _supplied(tmp_path: Path, *names: str) -> tuple[Path, list[Path]]:
    folder = tmp_path / "input" / "access"
    folder.mkdir(parents=True)
    files = []
    for name in names:
        path = folder / name
        path.write_bytes(name.encode())
        files.append(path)
    return tmp_path, files


def test_backends_that_read_as_one_master_are_grouped_and_other_files_are_not(tmp_path: Path) -> None:
    _root, files = _supplied(tmp_path, "front.mdb", "master.mdb", "master2003.mdb", "lookup.mdb", "other.mdb")
    groups = export.report.similar_backends(files, files[0])
    assert [[p.name for p in g] for g in groups] == [["master.mdb", "master2003.mdb"]]
    # the frontend never joins a group, even when a backend carries its name
    assert export.report.similar_backends(files[:2], files[1]) == []


def test_the_pins_file_names_the_copies_and_the_groups_and_is_absent_with_nothing_to_say(tmp_path: Path) -> None:
    _root, files = _supplied(tmp_path, "front.mdb", "master.mdb", "master2003.mdb")
    copies = [tmp_path / "front" / "front.mdb", tmp_path / "back1" / "master.mdb", tmp_path / "back2" / "master2003.mdb"]
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    written = export.report.write_pins(scratch, {"Stores": files[2]}, files, copies, files[0])
    data = json.loads(Path(written).read_text(encoding="utf-8"))
    assert data == {"pins": {"Stores": str(copies[2])}, "groups": [{"files": [str(copies[1]), str(copies[2])]}]}
    _root, alone = _supplied(tmp_path / "x", "front.mdb", "master.mdb")
    assert export.report.write_pins(scratch, {}, alone, [tmp_path / "a", tmp_path / "b"], alone[0]) == ""


def test_a_backend_option_names_a_supplied_file_by_name_or_by_path(tmp_path: Path) -> None:
    root, files = _supplied(tmp_path, "front.mdb", "master.mdb", "master2003.mdb")
    pins = export.report.resolve_backends(["Stores=master2003.mdb", "MASTER.MDB=input/access/master.mdb"], root, files, files[0])
    assert pins == {"Stores": files[2], "MASTER.MDB": files[1]}


@pytest.mark.parametrize("spec", ["Stores", "=master.mdb", "Stores=", "Stores=missing.mdb", "Stores=front.mdb"])
def test_an_unusable_backend_option_stops_the_run(tmp_path: Path, spec: str) -> None:
    root, files = _supplied(tmp_path, "front.mdb", "master.mdb")
    with pytest.raises(export.report.CaseError):
        export.report.resolve_backends([spec], root, files, files[0])


def test_a_backend_option_matches_whole_names_not_the_end_of_one(tmp_path: Path) -> None:
    root, files = _supplied(tmp_path, "front.mdb", "a-master.mdb", "b-master.mdb")
    with pytest.raises(export.report.CaseError, match="no supplied file matches"):
        export.report.resolve_backends(["Stores=master.mdb"], root, files, files[0])


def _fake_access(monkeypatch: pytest.MonkeyPatch, files: list[Path], result: dict, seen: list[list[str]]) -> None:
    """A host whose Access `result` is read back, and the command line it was started with kept."""
    def run(command: list[str], *_args):
        seen.append(command)
        out = Path(command[command.index("-Out") + 1])
        steps = json.loads(Path(command[command.index("-Steps") + 1]).read_text(encoding="utf-8"))
        for step in steps:
            if step["kind"] == "export" and result.get("write"):
                Path(step["file"]).write_bytes(b"x")
        out.write_text(json.dumps({k: v for k, v in result.items() if k != "write"}), encoding="utf-8")
        return "", ""
    monkeypatch.setattr(export.report.access_watch, "run_watched", run)
    monkeypatch.setattr(export.report.access_runtime, "inspect_access_runtime",
                        lambda: {"selected_host": {"status": "READY", "path": "powershell"}})
    monkeypatch.setattr(export.report.mockup, "access_files", lambda _root: files)


def _list_procedure() -> export.Procedure:
    return _by_name()["ExportList"]


def test_the_pins_reach_the_access_side_and_an_ambiguous_link_fails_the_run_with_its_message(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    root, files = _supplied(tmp_path, "front.mdb", "master.mdb", "master2003.mdb")
    seen: list[list[str]] = []
    message = "ambiguous link: Stores -> master.mdb (could be master.mdb, master2003.mdb). Name the backend"
    _fake_access(monkeypatch, files, {"error": message, "exports": [], "log": []}, seen)
    code = export.capture(root, _list_procedure(), [{"id": "supplied", "kind": "supplied", "tables": None}],
                          "front.mdb", [], "keep", 30, [])
    assert code == 1
    assert "failed supplied: ambiguous link: Stores -> master.mdb" in capsys.readouterr().out
    assert "-Pins" in seen[0] and seen[0][seen[0].index("-Pins") + 1]   # the group is handed over without any option


def test_a_backend_option_is_handed_to_access_as_the_case_s_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root, files = _supplied(tmp_path, "front.mdb", "master.mdb", "master2003.mdb")
    seen: list[list[str]] = []
    pins_seen: list[dict] = []

    def run(command: list[str], *_args):
        seen.append(command)
        pins_seen.append(json.loads(Path(command[command.index("-Pins") + 1]).read_text(encoding="utf-8")))
        Path(command[command.index("-Out") + 1]).write_text(json.dumps({"exports": [], "log": []}), encoding="utf-8")
        return "", ""
    monkeypatch.setattr(export.report.access_watch, "run_watched", run)
    monkeypatch.setattr(export.report.access_runtime, "inspect_access_runtime",
                        lambda: {"selected_host": {"status": "READY", "path": "powershell"}})
    monkeypatch.setattr(export.report.mockup, "access_files", lambda _root: files)
    export.capture(root, _list_procedure(), [{"id": "supplied", "kind": "supplied", "tables": None}],
                   "front.mdb", [], "keep", 30, ["Stores=master2003.mdb"])
    assert pins_seen[0]["pins"]["Stores"].endswith("master2003.mdb")
    assert Path(pins_seen[0]["pins"]["Stores"]).parent.name.startswith("back")


def test_a_backend_option_that_matches_no_file_stops_before_access_starts(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    root, files = _supplied(tmp_path, "front.mdb", "master.mdb")
    seen: list[list[str]] = []
    _fake_access(monkeypatch, files, {"exports": [], "log": []}, seen)
    code = export.capture(root, _list_procedure(), [{"id": "supplied", "kind": "supplied", "tables": None}],
                          "front.mdb", [], "keep", 30, ["Stores=nothing.mdb"])
    assert code == 2 and seen == []
    assert "no supplied file matches 'nothing.mdb'" in capsys.readouterr().err


def test_an_export_that_wrote_no_rows_is_reported_with_the_way_to_name_the_backend(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    root, files = _supplied(tmp_path, "front.mdb", "master.mdb")
    seen: list[list[str]] = []
    result = {"write": True, "log": ["RELINK\tStores\tmaster.mdb"],
              "exports": [{"seq": 1, "ran": True, "rows": [], "fields": ["Id"]}]}
    _fake_access(monkeypatch, files, result, seen)
    code = export.capture(root, _list_procedure(), [{"id": "supplied", "kind": "supplied", "tables": None}],
                          "front.mdb", [], "keep", 30, [])
    out = capsys.readouterr().out
    assert code == 0
    assert "exported 0 rows: supplied/item-list0.xls" in out and "--backend" in out and "RELINK" in out
    result["exports"][0]["rows"] = [{"Id": 1}]
    export.capture(root, _list_procedure(), [{"id": "supplied", "kind": "supplied", "tables": None}],
                   "front.mdb", [], "keep", 30, [])
    assert "exported 0 rows" not in capsys.readouterr().out


def test_a_dialog_that_holds_an_export_is_named_in_its_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root, files = _supplied(tmp_path, "front.mdb")
    _fake_access(monkeypatch, files, {"exports": [], "log": []}, [])
    monkeypatch.setattr(export.report.access_watch, "run_watched",
                        lambda *_a: ("", "held by a dialog: Save As"))
    export.capture(root, _list_procedure(), [{"id": "supplied", "kind": "supplied", "tables": None}],
                   "front.mdb", [], "keep", 30)
    record = json.loads((root / export.OUTPUT).read_text(encoding="utf-8"))
    assert record["procedures"][0]["runs"][0]["error"].startswith("held by a dialog: Save As")
