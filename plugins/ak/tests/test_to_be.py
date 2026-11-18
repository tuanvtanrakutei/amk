"""The neutral to-be proposed from a legacy screen model (A92)."""
from __future__ import annotations

import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "contracts"))

import to_be  # noqa: E402


def _c(name: str, role: str, section: int = 0, left: int = 0, top: int = 0, width: int = 60, **extra) -> dict:
    return {"name": name, "role": role, "section": section, "left": left, "top": top,
            "width": width, "height": 16, "visible": True, "caption": extra.pop("caption", ""), **extra}


MENU_TEXT = """Begin Form
End
CodeBehindForm
Private Sub cmdList_Click()
    DoCmd.OpenForm "List"
End Sub
Private Sub cmdErrors_Click()
    DoCmd.OpenForm "Errors"
End Sub
"""


def test_a_form_of_buttons_is_a_menu_and_out_of_scope_targets_are_dropped() -> None:
    screen = {"name": "Menu", "id": "F-001", "caption": "Menu", "mode": {"view": "single"},
              "controls": [_c("cmdList", "button", caption="List"),
                           _c("cmdErrors", "button (disabled)", caption="Errors"),
                           _c("txtLast", "display", source="LAST_RUN")]}
    proposal = to_be.propose(screen, MENU_TEXT, {"List": "F-002"}, {"Errors"})
    assert proposal["pattern"] == "menu"
    actions = [a for r in proposal["regions"] if r["kind"] == "actions" for a in r["actions"]]
    assert [a["label"] for a in actions] == ["List"]
    assert actions[0]["does"] == ["open form List (F-002)"]
    status = {m["legacy"]: m["status"] for m in proposal["mapping"]}
    assert status["cmdErrors"] == "out of scope"


def test_a_continuous_form_is_a_table_headed_by_the_labels_above_its_columns() -> None:
    screen = {"name": "Stores", "caption": "Stores", "mode": {"view": "continuous", "edits": True,
                                                              "additions": True, "deletions": False},
              "data": {"rows": [{"CODE": 101, "NAME": "A"}]},
              "controls": [_c("lblCode", "text", section=1, left=0, caption="Code"),
                           _c("lblName", "text", section=1, left=70, caption="Name"),
                           _c("txtCode", "display", left=0, source="CODE"),
                           _c("txtName", "input", left=70, source="NAME"),
                           _c("lnTop", "decoration", section=1),
                           _c("txtSecret", "input", left=140, source="X", visible=False)]}
    proposal = to_be.propose(screen, "", {}, ())
    assert proposal["pattern"] == "editable list"
    table = next(r for r in proposal["regions"] if r["kind"] == "table")
    assert [(c["label"], c["component"], c["editable"]) for c in table["columns"]] == [
        ("Code", "number", False), ("Name", "text", True)]
    assert table["allow_add"] is True and table["allow_delete"] is False
    status = {m["legacy"]: m["status"] for m in proposal["mapping"]}
    assert status["txtSecret"] == "dropped" and status["lnTop"] == "dropped"


def test_a_recorded_out_of_scope_object_is_read_from_the_decision_table() -> None:
    record = "| Object | Kind | In the replacement |\n|---|---|---|\n| Errors (F-005) | form | out of scope |\n"
    assert to_be.out_of_scope_objects([record]) == {"Errors"}


def test_a_disposition_is_read_from_the_start_of_its_cell() -> None:
    """`out of scope; the table stays` is out of scope; a field can be named `<screen>.<field>`."""
    record = ("| Object | Kind | In the replacement |\n|---|---|---|\n"
              "| Sheet (F-016) | form | out of scope; the table itself stays |\n"
              "| Stores (F-010) | form | deferred: may come back |\n"
              "| NewStore | form | Future Scope |\n"
              "| Totals.ArrivalDate | field | read-only: shown, not edited |\n"
              "| Orders | form | in scope |\n")
    assert to_be.scope_dispositions([record]) == {
        "Sheet": "out of scope", "Stores": "deferred", "NewStore": "deferred",
        "Totals.ArrivalDate": "read-only"}
    assert to_be.out_of_scope_objects([record]) == {"Sheet"}
    assert to_be.deferred_objects([record]) == {"Stores", "NewStore"}


def test_a_deferred_screen_is_not_proposed_and_a_button_to_it_is_dropped() -> None:
    screen = {"name": "List", "caption": "List", "mode": {"view": "continuous"},
              "controls": [_c("txtCode", "display", source="CODE")]}
    proposal = to_be.propose(screen, "", {}, dispositions={"List": "deferred"})
    assert proposal["pattern"] == "deferred" and proposal["regions"] == []
    assert {m["status"] for m in proposal["mapping"]} == {"deferred"}

    menu = {"name": "Menu", "caption": "Menu", "mode": {"view": "single"}, "controls": [
        _c("cmdList", "button", caption="List"), _c("cmdErrors", "button", top=30, caption="Errors")]}
    proposal = to_be.propose(menu, MENU_TEXT, {}, dispositions={"List": "deferred"})
    status = {m["legacy"]: m["status"] for m in proposal["mapping"]}
    assert status == {"cmdList": "deferred", "cmdErrors": "kept"}


def test_a_button_that_does_more_keeps_its_work_without_opening_a_deferred_screen() -> None:
    """An import button that opens a new-record form at its end is still the import."""
    text = ("Begin Form\nEnd\nCodeBehindForm\nPrivate Sub cmdImport_Click()\n"
            "    DoCmd.TransferSpreadsheet acImport, 8, \"Orders\", \"x.xls\"\n"
            "    DoCmd.OpenForm \"NewStore\"\nEnd Sub\n")
    menu = {"name": "Menu", "caption": "Menu", "mode": {"view": "single"},
            "controls": [_c("cmdImport", "button", caption="Import")]}
    proposal = to_be.propose(menu, text, {}, dispositions={"NewStore": "deferred"})
    row = next(m for m in proposal["mapping"] if m["legacy"] == "cmdImport")
    assert row["status"] == "changed" and "no longer opens NewStore (deferred)" in row["reason"]
    action = next(a for r in proposal["regions"] if r["kind"] == "actions" for a in r["actions"])
    assert action["opens"] == [] and all("NewStore" not in d for d in action["does"])


def test_one_control_recorded_out_of_scope_is_not_proposed() -> None:
    menu = {"name": "Menu", "caption": "Menu", "mode": {"view": "single"},
            "controls": [_c("cmdList", "button", caption="List"), _c("cmdErrors", "button", top=30, caption="Errors")]}
    proposal = to_be.propose(menu, MENU_TEXT, {}, dispositions={"Menu.cmdList": "out of scope"})
    status = {m["legacy"]: m["status"] for m in proposal["mapping"]}
    assert status == {"cmdList": "out of scope", "cmdErrors": "kept"}
    assert [a["from"] for r in proposal["regions"] if r["kind"] == "actions" for a in r["actions"]] == ["cmdErrors"]


def test_a_field_recorded_read_only_is_shown_and_not_edited() -> None:
    screen = {"name": "Totals", "caption": "Totals", "mode": {"view": "continuous", "additions": True},
              "controls": [_c("txtCode", "display", source="CODE"),
                           _c("txtDate", "input", left=70, source="ArrivalDate")]}
    proposal = to_be.propose(screen, "", {}, dispositions={"Totals.ArrivalDate": "read-only"})
    assert proposal["pattern"] == "list"
    table = next(r for r in proposal["regions"] if r["kind"] == "table")
    assert [c["editable"] for c in table["columns"]] == [False, False]
    assert table["allow_add"] is False
    assert not any("read_only_by_decision" in c for c in table["columns"])
    row = next(m for m in proposal["mapping"] if m["legacy"] == "txtDate")
    assert row["status"] == "changed" and "recorded decision" in row["reason"]


def test_a_menu_keeps_its_tabs_order_and_colours() -> None:
    """Familiar first: an operator finds each button where it was, in its colour."""
    tab = _c("tabMain", "tabs", top=40, pages=[{"name": "p1", "caption": "Food"}, {"name": "p2", "caption": "Veg"}])
    screen = {"name": "Menu", "caption": "Menu", "mode": {"view": "single"}, "controls": [
        _c("cmdImport", "button", top=0, caption="Import", style={"ForeColor": "255"}),
        tab,
        _c("cmdVeg", "button", top=60, caption="Veg list", page="p2"),
        _c("cmdFood", "button", top=60, caption="Food list", page="p1", style={"ForeColor": "32768"}),
        _c("cmdStores", "button", top=200, caption="Stores")]}
    proposal = to_be.propose(screen, "", {}, ())
    kinds = [r["kind"] for r in proposal["regions"]]
    assert kinds == ["actions", "tabs", "actions"]
    tabs = proposal["regions"][1]["tabs"]
    assert [t["title"] for t in tabs] == ["Food", "Veg"]
    assert tabs[0]["actions"][0]["color"] == "#008000"
    assert proposal["regions"][0]["actions"][0]["color"] == "#ff0000"
    assert {m["legacy"]: m["status"] for m in proposal["mapping"]}["tabMain"] == "kept"


def test_an_instruction_naming_a_folder_on_the_pc_becomes_an_upload() -> None:
    """A technical gap: a browser application cannot read the operator's disk."""
    screen = {"name": "Menu", "caption": "Menu", "mode": {"view": "single"}, "controls": [
        _c("cmdImport", "button", caption="Import"),
        _c("lblA", "text", left=70, width=40, caption="Before importing, copy to "),
        _c("lblB", "text", left=110, width=80, caption="C:" + chr(165) + "data" + chr(165)),
        _c("lblC", "text", left=70, top=16, width=120, caption=" first."),
        _c("lblFar", "text", top=300, caption="Last run")]}
    proposal = to_be.propose(screen, "", {}, ())
    upload = next(r for r in proposal["regions"] if r["kind"] == "upload")
    assert upload["note"] == "Before importing, copy to C:" + chr(165) + "data" + chr(165) + " first."
    status = {m["legacy"]: m["status"] for m in proposal["mapping"]}
    assert status["lblA"] == status["lblB"] == status["lblC"] == "changed"
    assert status["lblFar"] == "kept"


def test_a_list_is_paged_as_a_web_list_and_the_mapping_says_what_the_legacy_one_did() -> None:
    screen = {"name": "Stores", "caption": "Stores", "mode": {"view": "continuous"},
              "window": {"height": 420, "maximized": False}, "form": {},
              "sections": [{"code": 1, "height": 20}, {"code": 0, "height": 25}],
              "data": {"rows": [], "total": 54},
              "controls": [_c("txtCode", "display", source="CODE")]}
    proposal = to_be.propose(screen, "", {}, ())
    page = next(r for r in proposal["regions"] if r["kind"] == "table")["pagination"]
    # A current-day pager, not the legacy navigator: the legacy rows only explain the change.
    assert (page["page_size"], page["sizes"], page["legacy_rows"], page["total"]) == (20, [20, 50, 100], 15, 54)
    assert any(m["role"] == "navigation" and m["status"] == "changed" for m in proposal["mapping"])


def test_a_list_page_is_paged_even_when_the_sample_is_short() -> None:
    """Today's three rows say nothing about tomorrow's; the pager is the list page's."""
    screen = {"name": "Shops", "caption": "Shops", "mode": {"view": "continuous"}, "form": {},
              "sections": [{"code": 0, "height": 20}], "data": {"rows": [], "total": 3},
              "controls": [_c("txtCode", "display", source="CODE")]}
    proposal = to_be.propose(screen, "", {}, ())
    page = next(r for r in proposal["regions"] if r["kind"] == "table")["pagination"]
    assert (page["page_size"], page["total"]) == (20, 3)
    assert any(m["role"] == "navigation" for m in proposal["mapping"])


def test_a_heading_over_two_columns_stays_the_legacy_heading() -> None:
    screen = {"name": "Lines", "caption": "Lines", "mode": {"view": "continuous"},
              "data": {"rows": [], "total": 1},
              "controls": [_c("lblItem", "text", section=1, left=0, width=130, caption="Item"),
                           _c("txtCode", "display", left=0, source="CODE"),
                           _c("txtName", "display", left=0, top=20, source="NAME")]}
    proposal = to_be.propose(screen, "", {}, ())
    columns = next(r for r in proposal["regions"] if r["kind"] == "table")["columns"]
    assert [(c["label"], c.get("shared_heading")) for c in columns] == [("Item", True), ("Item", True)]
    rows = {m["legacy"]: m["to_be"] for m in proposal["mapping"]}
    assert "field CODE" in rows["txtCode"] and "field NAME" in rows["txtName"]


def test_a_caption_above_an_embedded_list_goes_with_that_list() -> None:
    sub = {"SourceObject": "Form.Shops"}
    screen = {"name": "Orders", "caption": "Orders", "mode": {"view": "single"}, "controls": [
        _c("lblShops", "text", left=0, top=0, width=100, caption="Shops"),
        _c("lblLines", "text", left=200, top=0, width=100, caption="Lines"),
        _c("subShops", "embedded list", left=0, top=20, width=180, style=sub),
        _c("subLines", "embedded list", left=200, top=20, width=300, style={"SourceObject": "Form.Lines"})]}
    proposal = to_be.propose(screen, "", {}, ())
    items = next(r for r in proposal["regions"] if r["kind"] == "embedded")["items"]
    assert {i["form"]: i["caption"]["text"] for i in items} == {"Shops": "Shops", "Lines": "Lines"}
    assert not any(r["kind"] == "text" for r in proposal["regions"])


def _row(name: str, disposition: str) -> str:
    return f"| Object | Kind | In the replacement |\n|---|---|---|\n| {name} | form | {disposition} |\n"


def test_a_later_in_scope_record_lifts_an_earlier_deferral_and_an_earlier_out_of_scope() -> None:
    older = _row("Stores (F-010)", "deferred") + "| Errors | form | out of scope |\n"
    newer = _row("Stores", "in scope: back in") + "| Errors | form | In Scope |\n"
    assert to_be.scope_dispositions([older, newer]) == {}
    assert to_be.scope_dispositions([older]) == {"Stores": "deferred", "Errors": "out of scope"}


def test_an_earlier_in_scope_record_does_not_override_a_later_deferral() -> None:
    assert to_be.scope_dispositions([_row("Stores", "in scope"), _row("Stores", "deferred")]) == {
        "Stores": "deferred"}


def _record(folder: Path, name: str, row: str, decided_on: str | None = None) -> Path:
    header = f"| Decided by | Someone |\n| Decided on | {decided_on} |\n\n" if decided_on else ""
    path = folder / name
    path.write_text(header + row, encoding="utf-8")
    return path


def _names(paths: list[Path]) -> list[str]:
    return [p.name for p in paths]


def test_records_are_read_by_the_decided_on_date_not_by_file_name(tmp_path: Path) -> None:
    _record(tmp_path, "a_first_by_name.md", _row("S", "deferred"), "2026-10-05")
    _record(tmp_path, "z_last_by_name.md", _row("S", "in scope"), "2026-10-01")
    assert _names(to_be.target_intent_records(tmp_path)) == ["z_last_by_name.md", "a_first_by_name.md"]


def test_a_same_day_second_batch_is_read_after_the_first(tmp_path: Path) -> None:
    _record(tmp_path, "X_Decisions_2026-10-02-2.md", _row("S", "in scope"))
    _record(tmp_path, "X_Decisions_2026-10-02.md", _row("S", "deferred"))
    _record(tmp_path, "X_Decisions_2026-10-02-10.md", _row("T", "deferred"))
    paths = to_be.target_intent_records(tmp_path)
    assert _names(paths) == ["X_Decisions_2026-10-02.md", "X_Decisions_2026-10-02-2.md",
                             "X_Decisions_2026-10-02-10.md"]
    assert to_be.scope_dispositions([p.read_text(encoding="utf-8") for p in paths]) == {"T": "deferred"}


def test_an_undated_record_loses_to_a_dated_one_and_the_readme_is_skipped(tmp_path: Path) -> None:
    _record(tmp_path, "zzz_undated.md", _row("S", "deferred"))
    _record(tmp_path, "aaa_dated.md", _row("S", "in scope"), "2026-01-01")
    _record(tmp_path, "README.md", _row("S", "out of scope"))
    _record(tmp_path, "notes.txt", "not a record")
    assert _names(to_be.target_intent_records(tmp_path)) == ["zzz_undated.md", "aaa_dated.md"]
