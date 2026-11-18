"""Every form is drawn from its definition, and nothing on the drawing is guessed (A79).

The PPTX that rendered Phase 6 was retired with it (A78). What a developer rebuilding a
screen lacks is a picture of it; the bundle holds every control's geometry and every
section's height, so the picture is generated. Each test is one way the drawing would
lie about the form.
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

import build_wireframes  # noqa: E402
import wireframe  # noqa: E402

FORM_TEXT = """Version =17
Begin Form
    Width =4500
    Caption ="Order entry"
    RecordSource ="SELECT * FROM T_ORDER"
    Begin
        Begin Label
            Width =1701
            Height =390
        End
    End
    Begin FormHeader
        Height =600
        Begin
            Begin Label
                Height =300
            End
        End
    End
    Begin Section
        Height =3000
        Begin
            Begin TextBox
                Height =315
            End
        End
    End
    Begin FormFooter
        Height =0
    End
End
"""


def ctl(name: str, code: int, section: int = 0, left: int = 150, top: int = 150,
        width: int = 1500, height: int = 300, **extra: object) -> dict:
    return {"name": name, "type": code, "section": str(section), "left": left, "top": top,
            "width": width, "height": height, "caption": "", "attached_label": "",
            "on_click": "", "tooltip": "", "visible": True, "parent": "F", **extra}


def test_the_layout_reads_form_properties_and_section_heights_at_their_own_depth() -> None:
    """A control's `Height` sits deeper than its section's; reading it would size the section."""
    shape = wireframe.layout(FORM_TEXT)
    assert shape["width"] == 300
    assert shape["caption"] == "Order entry"
    assert shape["record_source"] == "SELECT * FROM T_ORDER"
    assert shape["sections"] == {1: 40, 0: 200, 2: 0}


def test_a_control_height_written_before_the_section_height_is_not_taken_for_it() -> None:
    text = ("Begin Form\n    Width =1500\n    Begin Section\n        Begin\n"
            "            Begin TextBox\n                Height =9000\n            End\n"
            "        End\n        Height =1500\n    End\nEnd\n")
    assert wireframe.layout(text)["sections"] == {0: 100}


def test_twips_become_pixels_at_fifteen_to_one() -> None:
    assert wireframe.pixels(1500) == 100
    assert wireframe.pixels("15") == 1
    assert wireframe.pixels(None) == 0
    assert wireframe.pixels(-30) == 0


def test_sections_appear_in_the_order_a_screen_shows_them() -> None:
    form = {"name": "F", "kind": "form", "text": FORM_TEXT}
    s = wireframe.screen(form, [ctl("b", 104, 2), ctl("a", 109, 0), ctl("h", 100, 1)], "F-001", None)
    assert [sec["label"] for sec in s["sections"]] == ["Form header", "Detail", "Form footer"]
    assert [c["name"] for c in s["controls"]] == ["h", "a", "b"]


def test_a_section_with_no_declared_height_is_sized_to_its_controls_and_says_so() -> None:
    form = {"name": "F", "kind": "form", "text": "Begin Form\n    Width =1500\nEnd\n"}
    s = wireframe.screen(form, [ctl("a", 109, 0, top=1500, height=300)], "", None)
    detail, = s["sections"]
    assert detail["height"] == 120 and detail["height_declared"] is False


def test_a_control_past_its_section_is_flagged_not_clipped_silently() -> None:
    form = {"name": "F", "kind": "form", "text": FORM_TEXT}
    s = wireframe.screen(form, [ctl("far", 109, 0, top=6000)], "", None)
    detail = next(sec for sec in s["sections"] if sec["code"] == 0)
    assert detail["overflow"] is True


def test_the_page_header_is_marked_as_printed_only() -> None:
    form = {"name": "F", "kind": "form", "text": FORM_TEXT}
    s = wireframe.screen(form, [ctl("p", 100, 3)], "", None)
    page = next(sec for sec in s["sections"] if sec["code"] == 3)
    assert page["print_only"] is True


def test_every_control_type_is_named_and_119_is_not_a_toggle() -> None:
    """119 is an ActiveX custom control; reading it as a toggle hides a dependency."""
    assert wireframe.CONTROL_TYPES[119].startswith("custom control")
    assert wireframe.CONTROL_TYPES[122] == "toggle button"
    assert wireframe.control(ctl("x", 999))["kind"] == "type 999"


def test_a_hidden_control_is_drawn_and_counted_not_dropped() -> None:
    form = {"name": "F", "kind": "form", "text": FORM_TEXT}
    s = wireframe.screen(form, [ctl("ghost", 104, visible=False), ctl("seen", 104)], "", None)
    assert s["hidden"] == 1
    assert {c["name"] for c in s["controls"]} == {"ghost", "seen"}


def test_open_decisions_are_those_naming_the_form_directly() -> None:
    queue = {"items": [
        {"id": "Q1", "title": "by F-", "blocks": [{"id": "F-001", "title": "F"}]},
        {"id": "Q2", "title": "by object", "blocks": [{"object": "F"}]},
        {"id": "Q3", "title": "by workflow only", "blocks": [{"id": "WF-001"}]},
        {"id": "Q4", "title": "another form", "blocks": [{"id": "F-002"}]},
    ]}
    found = wireframe.decisions_for(queue, "F", "F-001")
    assert [d["id"] for d in found] == ["Q1", "Q2"]
    assert wireframe.decisions_for(None, "F", "F-001") == []


def test_reports_are_not_drawn_and_forms_sort_by_identifier() -> None:
    forms = [{"name": "Z", "kind": "form", "text": ""}, {"name": "A", "kind": "form", "text": ""},
             {"name": "R", "kind": "report", "text": ""}]
    screens = wireframe.build(forms, {}, {"Z": "F-001"}, None)
    assert [s["name"] for s in screens] == ["Z", "A"]


@pytest.mark.parametrize("name", ["</script><b>", "<!-- x", "a<b"])
def test_a_name_holding_markup_cannot_end_the_data_block(name: str) -> None:
    form = {"name": name, "kind": "form", "text": ""}
    text = build_wireframes.page("A99", wireframe.build([form], {}, {}, None))
    data = text.split('<script id="data" type="application/json">', 1)[1].split("</script>", 1)[0]
    assert "<" not in data
    assert json.loads(data)[0]["name"] == name


# --- tab pages and lists ----------------------------------------------------

TABBED_TEXT = """Begin Form
    Width =6000
    Begin
        Begin ComboBox
            FontName ="Arial"
        End
    End
    Begin Section
        Height =4500
        Begin
            Begin Tab
                PictureData = Begin
                    0x6801000068010000
                End
                Name ="tabs"
                Begin
                    Begin Page
                        Name ="pgB"
                        Caption ="Second"
                    End
                    Begin Page
                        Name ="pgA"
                        Caption ="First"
                    End
                End
            End
            Begin ComboBox
                ColumnCount =3
                ColumnWidths ="1134;0;3402"
                Name ="cboItem"
                RowSourceType ="Table/Query"
                RowSource ="SELECT T_ITEM.CODE, T_ITEM.ID, T_ITEM.NAME FROM T_ITEM WHERE T_ITEM.K"
                    "IND=1 ORDER BY T_ITEM.CODE;"
                LimitToList = NotDefault
                ControlSource ="ITEM_CODE"
            End
            Begin ComboBox
                Name ="cboLine"
                RowSourceType ="Value List"
                RowSource ="1;\\"North\\";2;\\"South\\""
                ColumnCount =2
                ColumnWidths ="0;1701"
            End
            Begin ListBox
                Name ="lstStaff"
            End
        End
    End
End
CodeBehindForm
Option Compare Database

Private Sub Form_Open(Cancel As Integer)
    ' Me.cboItem.RowSource = "commented out"
    Me!lstStaff.RowSource = sql
End Sub

Private Sub Refill()
    lstStaff.RowSource = other
End Sub
"""


def tabbed_controls() -> list[dict]:
    return [
        ctl("tabs", 123, width=4500, height=3000),
        ctl("pgA", 124, parent="tabs"), ctl("pgB", 124, parent="tabs", visible=False),
        ctl("onA", 109, parent="pgA"), ctl("onB", 109, parent="pgB"),
        ctl("grp", 107, parent="pgB"), ctl("opt", 105, parent="grp"),
        ctl("cboItem", 111), ctl("cboLine", 111), ctl("lstStaff", 110),
    ]


def tabbed_screen() -> dict:
    form = {"name": "F", "kind": "form", "text": TABBED_TEXT}
    return wireframe.screen(form, tabbed_controls(), "", None)


def by_name(s: dict) -> dict[str, dict]:
    return {c["name"]: c for c in s["controls"]}


def test_a_long_property_is_joined_and_a_binary_one_does_not_close_a_block() -> None:
    """A row source split over lines, read as its first line only, is a different query."""
    defs = wireframe.definitions(TABBED_TEXT)
    assert defs["cboItem"]["props"]["RowSource"] == (
        "SELECT T_ITEM.CODE, T_ITEM.ID, T_ITEM.NAME FROM T_ITEM WHERE T_ITEM.KIND=1 ORDER BY T_ITEM.CODE;")
    assert defs["tabs"]["block"] == "Tab"
    assert "FontName" not in defs.get("", {}).get("props", {})


def test_a_control_on_a_tab_page_carries_its_page_even_through_an_option_group() -> None:
    c = by_name(tabbed_screen())
    assert c["onA"]["page"] == "pgA" and c["onB"]["page"] == "pgB"
    assert c["opt"]["page"] == "pgB"
    assert c["cboItem"]["page"] == ""


def test_pages_come_in_definition_order_and_are_drawn_as_the_tab_not_as_boxes() -> None:
    c = by_name(tabbed_screen())
    assert [p["caption"] for p in c["tabs"]["pages"]] == ["Second", "First"]
    assert c["tabs"]["pages"][0]["visible"] is False
    assert "pgA" not in c and "pgB" not in c


def test_a_list_shows_the_columns_with_a_width_and_binds_the_first_by_default() -> None:
    item = by_name(tabbed_screen())["cboItem"]["list"]
    assert item["columns"] == 3 and item["shown_columns"] == [1, 3]
    assert item["bound_column"] == 1
    assert item["limit_to_list"] is True and item["control_source"] == "ITEM_CODE"
    assert item["set_by_code"] == []


def test_a_value_list_is_split_into_rows() -> None:
    line = by_name(tabbed_screen())["cboLine"]["list"]
    assert line["values"] == [["1", "North"], ["2", "South"]]
    assert line["shown_columns"] == [2]
    assert line["limit_to_list"] is False


def test_a_row_source_assigned_in_code_names_its_procedures_and_not_a_comment() -> None:
    c = by_name(tabbed_screen())
    assert c["lstStaff"]["list"]["set_by_code"] == ["Form_Open", "Refill"]
    assert c["lstStaff"]["list"]["row_source"] == ""
    assert c["cboItem"]["list"]["set_by_code"] == []


def test_only_lists_carry_choices_and_only_tab_controls_carry_pages() -> None:
    c = by_name(tabbed_screen())
    assert "list" not in c["onA"] and "pages" not in c["onA"]


# --- the command ------------------------------------------------------------

def workspace(tmp_path: Path) -> Path:
    root = tmp_path / "A99"
    bundle = root / ".ak" / "bundles" / "B1"
    (bundle / "ui" / "forms").mkdir(parents=True)
    (root / "input").mkdir()
    (root / "output").mkdir()
    (bundle / "bundle.json").write_text("{}", encoding="utf-8")
    (bundle / "ui" / "forms" / "inventory.json").write_text(json.dumps(
        [{"name": "F", "kind": "form", "text": FORM_TEXT}]), encoding="utf-8")
    (bundle / "ui" / "controls.json").write_text(json.dumps(
        [{"object": "F", "kind": "form", "controls": [ctl("a", 109), ctl("b", 104, visible=False)]}]),
        encoding="utf-8")
    (root / "output" / "A99_Identifiers.json").write_text(json.dumps(
        {"app_id": "A99", "entries": [{"id": "F-001", "namespace": "F-", "title": "F"}]}),
        encoding="utf-8")
    return root


def run(monkeypatch: pytest.MonkeyPatch, root: Path, *args: str) -> int:
    monkeypatch.setattr(sys, "argv", ["build_wireframes.py", "--app-root", str(root),
                                      "--app-id", "A99", *args])
    return build_wireframes.main()


def test_the_command_writes_one_page_and_then_leaves_it(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    root = workspace(tmp_path)
    assert run(monkeypatch, root) == 0
    page = root / "output" / "A99_Wireframes.html"
    text = page.read_text(encoding="utf-8")
    assert build_wireframes.GENERATED in text and "{{" not in text
    assert '"id":"F-001"' in text and '"hidden":1' in text
    assert run(monkeypatch, root) == 0
    assert "unchanged" in capsys.readouterr().out


def test_a_dry_run_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = workspace(tmp_path)
    assert run(monkeypatch, root, "--dry-run") == 0
    assert not (root / "output" / "A99_Wireframes.html").exists()


def test_a_page_a_person_wrote_is_not_overwritten(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = workspace(tmp_path)
    page = root / "output" / "A99_Wireframes.html"
    page.write_text("<p>ours</p>", encoding="utf-8")
    assert run(monkeypatch, root) == 2
    assert page.read_text(encoding="utf-8") == "<p>ours</p>"
    assert run(monkeypatch, root, "--replace-handwritten") == 0


def test_a_later_record_brings_a_deferred_screen_back_into_the_proposal(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = workspace(tmp_path)
    folder = root / "input" / "target-intent"
    folder.mkdir()
    head = "| Decided by | Someone |\n| Decided on | {} |\n\n"
    row = "| Object | Kind | In the replacement |\n|---|---|---|\n| F (F-001) | form | {} |\n"
    (folder / "z_first.md").write_text(head.format("2026-10-01") + row.format("deferred"), encoding="utf-8")
    page = root / "output" / "A99_Wireframes.html"
    assert run(monkeypatch, root) == 0
    assert '"pattern":"deferred"' in page.read_text(encoding="utf-8")
    (folder / "a_later.md").write_text(head.format("2026-10-09") + row.format("in scope"), encoding="utf-8")
    assert run(monkeypatch, root) == 0
    assert '"pattern":"deferred"' not in page.read_text(encoding="utf-8")


def test_no_bundle_means_no_page(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "A99"
    (root / "input").mkdir(parents=True)
    (root / "output").mkdir()
    assert run(monkeypatch, root) == 2
    assert not (root / "output" / "A99_Wireframes.html").exists()


LIST_FORM = """Begin Form
    AllowAdditions = NotDefault
    AllowDeletions = NotDefault
    RecordSource ="T"
    Caption ="List"
    Begin
        Begin TextBox
            Width =1701
        End
    End
    Begin Section
        Height =400
        Begin
            Begin TextBox
                Left =100
                Name ="txtCode"
                ControlSource ="CODE"
            End
            Begin TextBox
                Enabled = NotDefault
                Locked = NotDefault
                Name ="txtName"
                ControlSource ="NAME"
            End
            Begin TextBox
                Name ="txtTotal"
                ControlSource ="=Sum([QTY])"
            End
            Begin CommandButton
                Enabled = NotDefault
                Name ="cmdErrors"
                Caption ="Errors"
            End
        End
    End
End
"""


def test_a_form_that_states_no_view_is_a_continuous_list() -> None:
    """A91. SaveAsText omits DefaultView at 1, so a design view shows one row of a list."""
    mode = wireframe.form_mode(LIST_FORM)
    assert mode["view"] == "continuous"
    assert (mode["edits"], mode["additions"], mode["deletions"]) == (True, False, False)
    assert wireframe.form_mode("Begin Form\n    DefaultView =0\nEnd\n")["view"] == "single"


def test_each_control_is_given_the_role_an_operator_meets() -> None:
    mode = wireframe.form_mode(LIST_FORM)
    defs = wireframe.definitions(LIST_FORM)

    def role(name: str, kind: int) -> str:
        c = {"name": name, "type": kind}
        return wireframe.control_role(c, defs[name]["props"], mode, {})[0]

    assert role("txtCode", 109) == "input"
    assert role("txtName", 109) == "display"
    assert role("txtTotal", 109) == "computed"
    assert role("cmdErrors", 104) == "button (disabled)"
    read_only = dict(mode, edits=False)
    assert wireframe.control_role({"name": "txtCode", "type": 109},
                                  defs["txtCode"]["props"], read_only, {})[0] == "display"


def test_a_list_form_marks_its_detail_controls_as_repeating() -> None:
    controls = [{"name": "txtCode", "type": 109, "section": 0, "visible": True}]
    model = wireframe.screen({"name": "List", "text": LIST_FORM}, controls, "", None)
    assert model["mode"]["view"] == "continuous"
    assert model["controls"][0]["repeats"] is True
    assert model["controls"][0]["role"] == "input"


def test_a_backslash_escaped_by_the_export_reads_single() -> None:
    """A91. SaveAsText writes a backslash as two; the caption printed both."""
    doubled = chr(92) * 2
    text = "Begin Form\n    Caption =\"C:" + doubled + "data" + doubled + "\"\nEnd\n"
    assert wireframe.layout(text)["caption"] == "C:" + chr(92) + "data" + chr(92)


STYLED_LIST = """Begin Form
    Left =300
    Top =150
    Right =6300
    Bottom =4650
    RecordSource ="T"
    Begin
        Begin TextBox
            BackStyle =0
            FontSize =9
        End
    End
    Begin Section
        Height =400
        Begin
            Begin TextBox
                OldBorderStyle =0
                FontSize =14
                Name ="txtCode"
                ControlSource ="CODE"
            End
        End
    End
End
CodeBehindForm
Private Sub Form_Open(Cancel As Integer)
    DoCmd.Maximize
End Sub
"""


def test_a_control_takes_its_forms_default_style_and_the_exported_border_name() -> None:
    """A92. Measured against the running application: a form whose text boxes are all
    transparent wrote that once, in its default block, and each box drew white and sunken."""
    controls = [{"name": "txtCode", "type": 109, "section": 0, "visible": True}]
    style = wireframe.screen({"name": "List", "text": STYLED_LIST}, controls, "", None)["controls"][0]["style"]
    assert style["BackStyle"] == "0"
    assert style["FontSize"] == "14"
    assert style["BorderStyle"] == "0"


def test_the_window_a_form_opens_in_is_its_saved_size_and_its_own_maximize() -> None:
    """A92. A list shows what its window holds; the rest scrolls."""
    shape = wireframe.window(STYLED_LIST)
    assert (shape["width"], shape["height"]) == (400, 300)
    assert shape["maximized"] is True
    assert wireframe.window("Begin Form\nEnd\n") == {"maximized": False}
