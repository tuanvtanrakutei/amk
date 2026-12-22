"""The runtime capture and the mockup's agreement with it (A93).

Each fidelity case is one the mockup once drew differently from the running application,
measured on a real one: a form whose text boxes are transparent by its default block, a
border written as OldBorderStyle, a special effect over a transparent border, a label's
own effect, and a system colour on a button.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
for _path in (PACKAGE / "contracts", PACKAGE / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import capture_runtime_view as capture  # noqa: E402
import runtime_fidelity as fidelity  # noqa: E402


def _model(name: str, kind: int, style: dict, role: str = "display", **extra) -> dict:
    return {"name": name, "type": kind, "kind": str(kind), "style": style, "role": role, "visible": True,
            "left": 4, "top": 4, "width": 100, "height": 20, **extra}


def _runtime(name: str, **props) -> dict:
    base = {"name": name, "Visible": "-1", "Enabled": "-1", "Left": "60", "Top": "60", "Width": "1500",
            "Height": "300", "ForeColor": "0", "BackColor": "16777215", "BackStyle": "1", "FontBold": "0",
            "FontSize": "9", "SpecialEffect": "0", "BorderStyle": "1"}
    base.update(props)
    return base


def test_a_transparent_flat_text_box_agrees_with_access() -> None:
    drawn = fidelity.drawn(_model("txt", 109, {"BackStyle": "0", "BorderStyle": "0"}))
    actual = fidelity.actual(_runtime("txt", BackStyle="0", SpecialEffect="0", BorderStyle="0"), 109)
    assert (drawn["transparent"], drawn["border"]) == (actual["transparent"], actual["border"]) == (True, False)


def test_a_sunken_effect_shows_over_a_transparent_border() -> None:
    drawn = fidelity.drawn(_model("txt", 109, {"SpecialEffect": "2", "BorderStyle": "0"}))
    actual = fidelity.actual(_runtime("txt", SpecialEffect="2", BorderStyle="0"), 109)
    assert drawn["border"] is actual["border"] is True


def test_a_label_draws_an_edge_only_for_its_own_effect() -> None:
    assert fidelity.drawn(_model("lbl", 100, {"SpecialEffect": "1"}))["border"] is True
    assert fidelity.drawn(_model("lbl", 100, {}))["border"] is False


def test_a_system_colour_compares_as_written() -> None:
    system = "-2147483630"
    drawn = fidelity.drawn(_model("cmd", 104, {"ForeColor": system}, role="button"))
    actual = fidelity.actual(_runtime("cmd", ForeColor=system), 104)
    assert drawn["fore"] == actual["fore"] == int(system)


def test_compare_counts_agreement_and_names_each_disagreement() -> None:
    screens = [{"name": "List", "id": "F-002", "controls": [
        _model("txtCode", 109, {"BackStyle": "0", "BorderStyle": "0"}),
        _model("txtName", 109, {})]}]
    runtime = {"forms": [
        {"name": "List", "controls": [
            _runtime("txtCode", BackStyle="0", BorderStyle="0"),
            _runtime("txtName", BackStyle="0", BorderStyle="0")]},
        {"name": "Missing", "error": "The OpenForm action was canceled.", "controls": []}]}
    result = fidelity.compare(screens, runtime)
    wrong = {(m["control"], m["property"]) for m in result["disagreements"]}
    assert ("txtName", "transparent") in wrong and ("txtName", "border") in wrong
    assert not any(c == "txtCode" for c, _ in wrong)
    assert result["agreed"] == result["compared"] - len(result["disagreements"])
    lines = fidelity.summary(result)
    assert lines[0].startswith("runtime agreement:")
    assert any("Missing" in line and "not compared" in line for line in lines)


FORM = """Version =17
Begin Form
    DefaultView =2
    RecordSource ="T"
    Begin Section
        Begin
            Begin TextBox
                Name ="txtCode"
                ControlSource ="CODE"
            End
        End
    End
End
CodeBehindForm
Option Compare Database
Private Sub Form_Open(Cancel As Integer)
    DoCmd.Maximize
End Sub
Private Sub cmdPrint_Click()
End Sub
"""


def test_a_request_opens_a_datasheet_as_one_and_names_its_opening_code() -> None:
    forms = [{"name": "Data", "text": FORM, "database_id": "APP"},
             {"name": "Plain", "text": "Begin Form\n    DefaultView =0\nEnd\n", "database_id": "APP"}]
    requests = {r["name"]: r for r in capture.requests_for(forms, {})}
    assert requests["Data"]["view"] == capture.VIEW_DATASHEET
    assert requests["Data"]["has_module"] is True
    assert requests["Data"]["opening"] == ["Form_Open"]
    assert requests["Data"]["controls"] == ["txtCode"]
    assert requests["Plain"]["view"] == capture.VIEW_NORMAL and requests["Plain"]["has_module"] is False


def test_the_capture_log_carries_each_forms_identifier() -> None:
    ids = {"Data": "F-016"}
    assert capture.with_id("OK\tform\tData\tform-009.png", ids) == "OK\tform\tData\tform-009.png\tF-016"
    assert capture.with_id("STRIPPED\tData", ids) == "STRIPPED\tData"
    assert capture.with_id("OK\tform\tOther\tform-010.png", ids) == "OK\tform\tOther\tform-010.png"


def test_capturing_needs_the_snapshot_authorization(tmp_path: Path) -> None:
    assert capture.main(["--app-root", str(tmp_path)]) == 2


def test_a_front_end_outside_input_access_is_copied_first_and_once(tmp_path: Path) -> None:
    front = tmp_path / "input" / "App.mdb"
    back = tmp_path / "input" / "access" / "Data.mdb"
    for path in (front, back):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"synthetic")
    assert capture.supplied_files(front, [back]) == [front, back]
    assert capture.supplied_files(back, [back]) == [back]


def test_code_removed_is_false_only_when_the_code_was_seen_to_run() -> None:
    assert capture.code_state(True, {"APP": {"status": "fails"}}) is True
    assert capture.code_state(False, {"APP": {"status": "loads"}}) is False
    # No form with code was opened: nothing shows the code runs here.
    assert capture.code_state(False, {"APP": {"status": "untested"}}) is None
    assert capture.code_state(False, {}) is None


def test_a_capture_short_of_its_forms_extent_is_cut() -> None:
    wide = capture.settle({"name": "Wide", "code_removed": False, "opening": "Form_Open",
                           "parts": {"file": "form-001.png", "from": 0, "to": 28000},
                           "width": {"visible": 28000, "extent": 31250, "covered": 28000}})
    assert wide["cut"] is True and wide["parts"] == [{"file": "form-001.png", "from": 0, "to": 28000}]
    assert wide["opening_removed"] == []
    whole = capture.settle({"name": "Whole", "code_removed": True, "opening": ["Form_Load", "Form_Open"],
                            "width": {"visible": 28000, "extent": 31250, "covered": 31250}})
    assert whole["cut"] is False and whole["opening_removed"] == ["Form_Load", "Form_Open"]
    # A form that failed to open has no width and is not called cut: it is a failure.
    assert capture.settle({"name": "Failed", "error": "The OpenForm action was canceled."})["cut"] is False


def test_a_form_never_takes_the_controls_of_a_report_with_its_name() -> None:
    rows = [{"kind": "form", "object": "Orders", "database_id": "APP", "controls": [{"name": "txtPerson"}]},
            {"kind": "report", "object": "Orders", "database_id": "APP", "controls": [{"name": "lblTotal"}]},
            {"kind": "form", "object": "Orders", "database_id": "OLD", "controls": [{"name": "txtOld"}]}]
    forms = [{"name": "Orders", "text": "Begin Form\nEnd\n", "database_id": "APP"}]
    for order in (rows, rows[::-1]):
        request, = capture.requests_for(forms, capture.form_controls(order))
        assert request["controls"] == ["txtPerson"] and request["index"] == 1


def test_a_form_that_goes_on_below_its_window_is_cut() -> None:
    whole = {"visible": 9000, "extent": 9000, "covered": 9000}
    tall = capture.settle({"name": "Tall", "width": whole, "height": {"visible": 9000, "extent": 12000, "covered": 9000}})
    assert tall["cut"] is True
    assert capture.settle({"name": "Fits", "width": whole, "height": whole})["cut"] is False


def test_controls_the_open_form_does_not_have_are_named() -> None:
    form = capture.settle({"name": "F", "controls": [{"name": "a", "ControlType": "109"}, {"name": "b", "ControlType": "#ERR"}]})
    assert form["unread"] == ["b"]


def _runs(*answers: tuple):
    """`run_forms` answering in turn; what each call was asked is kept in `.calls`."""
    calls: list[tuple[list[str], str]] = []

    def run(_host, _supplied, requests, _out, code, _timeout, _variables=None):
        calls.append(([r["name"] for r in requests], code))
        return answers[len(calls) - 1]
    run.calls = calls
    return run


def _form(name: str, **extra) -> dict:
    return {"name": name, "has_module": True, "code_removed": False, "error": "", **extra}


REQUESTS = [{"name": "A"}, {"name": "B"}, {"name": "C"}]


def test_a_dialog_fails_its_own_form_and_the_rest_go_on() -> None:
    held = "held by a dialog: Microsoft Office Access: pick a file"
    run = _runs(({"vba": "loads", "forms": [_form("A"), _form("B", error="RPC failed")]}, held),
                ({"vba": "untested", "forms": [_form("C")]}, ""))
    result = capture.capture_database({}, [], REQUESTS, Path("."), "auto", 60, run)
    assert [(f["name"], f["error"]) for f in result["forms"]] == [("A", ""), ("B", held), ("C", "")]
    # The second run keeps what the first found out about the code.
    assert run.calls == [(["A", "B", "C"], "auto"), (["C"], "keep")]
    assert result["vba"] == "loads" and result["error"] == ""


def test_a_dialog_while_the_code_is_tried_says_whether_it_loads() -> None:
    fails = "held by a dialog: Microsoft Visual Basic: Compile error: User-defined type not defined"
    run = _runs(({"probing": "A", "forms": []}, fails), ({"stripped": True, "forms": [_form("A", code_removed=True)]}, ""))
    result = capture.capture_database({}, [], REQUESTS[:1], Path("."), "auto", 60, run)
    assert run.calls[1][1] == "strip" and result["vba"] == "fails" and result["stripped"] is True

    run = _runs(({"probing": "A", "forms": []}, "held by a dialog: Microsoft Office Access: Welcome"),
                ({"forms": [_form("A", error="RPC failed")]}, "held by a dialog: Microsoft Office Access: Welcome"))
    result = capture.capture_database({}, [], REQUESTS[:1], Path("."), "auto", 60, run)
    assert run.calls[1][1] == "keep" and result["vba"] == "loads"
    assert result["forms"][0]["error"].startswith("held by")


def test_a_run_out_of_time_stops_and_says_so() -> None:
    run = _runs(({"vba": "loads", "forms": [_form("A"), _form("B", error="RPC failed")]}, "not finished in 60s"))
    result = capture.capture_database({}, [], REQUESTS, Path("."), "keep", 60, run)
    assert len(run.calls) == 1 and result["error"] == "not finished in 60s"
    assert result["forms"][1]["error"] == "not finished in 60s"


def test_code_kept_on_request_that_ran_is_known_to_load() -> None:
    result = capture.capture_database({}, [], REQUESTS[:1], Path("."), "keep", 60,
                                      _runs(({"vba": "untested", "forms": [_form("A")]}, "")))
    assert result["vba"] == "loads" and capture.code_state(result["stripped"], {"APP": {"status": result["vba"]}}) is False


def test_a_variable_is_a_number_or_text_and_never_code(tmp_path: Path) -> None:
    given = capture.read_variables(["W_FLG=1", "W_USER=      ", "W_CODE=000012", 'W_TEXT="7"', 'W_Q=a"b', "\u5909\u6570=-1.5"])
    assert given == {"W_FLG": "1", "W_USER": '"      "', "W_CODE": '"000012"', "W_TEXT": '"7"', "W_Q": '"a""b"',
                     "\u5909\u6570": "-1.5"}
    text = Path(capture.write_state(tmp_path, given)).read_bytes().decode("utf-8")
    # A name the application does not declare must be an error, not a new variable.
    assert "Option Explicit\r\n" in text and '  W_USER = "      "\r\n' in text
    assert capture.write_state(tmp_path, {}) == ""
    for bad in ("W_FLG", "=1", "1A=1", "a b=1", "x: y=1", "W=1\nKill"):
        with pytest.raises(ValueError):
            capture.read_variables([bad])


def test_a_variable_that_cannot_be_set_stops_the_run_and_blames_no_form() -> None:
    held = "held by a dialog: Microsoft Visual Basic: Compile error: Variable not defined"
    run = _runs(({"setting": True, "probing": "A", "forms": [_form("A", error="RPC failed")]}, held))
    result = capture.capture_database({}, [], REQUESTS, Path("."), "auto", 60, run, {"W_X": "1"})
    assert len(run.calls) == 1 and result["forms"] == [] and "setting the variables" in result["error"]
