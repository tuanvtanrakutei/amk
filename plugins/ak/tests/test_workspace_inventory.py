"""The registry seeder reading a five-phase workspace that has no run-state.json.

The first project bootstrapped from a phase-by-phase workspace stopped at Step 3 with
"run-state.json not found", and its registry was typed by hand from the Phase 2 prose.
Everything the registry needs was already in the workspace's registers; these tests build
a small workspace of that shape and read it back.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "modernize" / "scripts"))

import scan_phase2_inventory as scanner  # noqa: E402
import workspace_inventory  # noqa: E402

TEMPLATE_REGISTRY = PACKAGE / "modernize" / "templates" / "Screens_Registry.md"

FORMS = ["Menu", "Orders", "OrderLines", "OldOrders", "Errors", "Stores"]
REPORTS = ["OrderList", "ErrorList", "Orphan"]


def make_workspace(tmp_path: Path) -> Path:
    ws = tmp_path / "ws"
    (ws / "output" / "registers").mkdir(parents=True)
    (ws / ".ak" / "extracted").mkdir(parents=True)
    (ws / "input" / "target-intent").mkdir(parents=True)
    (ws / "manifest.yaml").write_text("app:\n  id: A99\n", encoding="utf-8")
    (ws / "output" / "A99_Phase2_ScreenAnalysis_EN.md").write_text(
        "# A99\n\n## 1. Screen, Form, and Report Inventory\n\n### 1.3 Entry points\n\n"
        "| ID | Object | Type | Business purpose | Entry path | Evidence |\n"
        "|---|---|---|---|---|---|\n| F-001 | `Menu` | form | menu | startup | E1 |\n\n## 2. Next\n",
        encoding="utf-8")
    ids = ["Menu", "Orders", "OrderLines", "OldOrders", "Errors", "Stores",
           "OrderList", "ErrorList", "Orphan"]
    (ws / "output" / "registers" / "A99_Identifiers.json").write_text(json.dumps({"entries": [
        {"id": f"F-{i:03d}", "namespace": "F-", "title": name} for i, name in enumerate(ids, 1)
    ]}), encoding="utf-8")
    nodes = [{"id": f"form_{n.lower()}", "label": n} for n in FORMS]
    nodes += [{"id": f"report_{n.lower()}", "label": n} for n in REPORTS]

    def edge(src, dst):
        return {"source": src, "target": dst, "relation": "references"}

    edges = [edge("form_menu", "form_orders"), edge("form_menu", "form_errors"),
             edge("form_menu", "form_stores"), edge("form_orders", "form_orderlines"),
             edge("form_orderlines", "report_orderlist"), edge("form_errors", "report_errorlist")]
    (ws / ".ak" / "extracted" / "derived-extraction.json").write_text(
        json.dumps({"nodes": nodes, "edges": edges}), encoding="utf-8")
    (ws / "output" / "registers" / "A99_ScreenModel.json").write_text(json.dumps({"screens": [
        {"id": "F-002", "name": "Orders", "controls": [
            {"name": "sub", "kind": "subform", "style": {"SourceObject": "Form.OrderLines"}}]},
    ]}), encoding="utf-8")
    (ws / "input" / "target-intent" / "scope.md").write_text(
        "| Object | Kind | In the replacement |\n|---|---|---|\n"
        "| Errors (F-005) | form | out of scope |\n| ErrorList (F-008) | report | out of scope |\n",
        encoding="utf-8")
    return ws


@pytest.fixture
def conforming(monkeypatch):
    monkeypatch.setattr(workspace_inventory, "conformance_gate", lambda root, doc: ("CONFORMS", ""))


def test_a_workspace_sorts_its_objects_into_active_future_and_excluded(tmp_path, conforming):
    found = workspace_inventory.inventory(str(make_workspace(tmp_path)))

    assert [r["object"] for r in found["active"]] == ["Menu", "Orders", "Stores"]
    assert [r["object"] for r in found["future"]] == ["OldOrders", "Orphan"]
    assert sorted(r["object"] for r in found["excluded"]) == ["ErrorList", "Errors"]
    orders = found["active"][1]
    assert orders["embeds"] == ["F-003 OrderLines"]
    assert orders["prints"] == ["F-007 OrderList"]
    assert found["entry_points"] == ["Menu"]


def test_a_deferred_screen_goes_to_future_scope_with_its_reason(tmp_path, conforming):
    ws = make_workspace(tmp_path)
    (ws / "input" / "target-intent" / "later.md").write_text(
        "| Object | Kind | In the replacement |\n|---|---|---|\n| Stores (F-006) | form | deferred (future scope) |\n",
        encoding="utf-8")
    found = workspace_inventory.inventory(str(ws))

    assert [r["object"] for r in found["active"]] == ["Menu", "Orders"]
    stores = next(r for r in found["future"] if r["object"] == "Stores")
    assert stores["reason"] == "deferred by a recorded decision"


def test_a_later_record_brings_a_deferred_screen_back_whatever_the_file_names(tmp_path, conforming):
    """Name order says `a_back` is first; its decision date says it is the later record."""
    ws = make_workspace(tmp_path)
    header = "| Decided by | Someone |\n| Decided on | {} |\n\n"
    table = "| Object | Kind | In the replacement |\n|---|---|---|\n| Stores (F-006) | form | {} |\n"
    (ws / "input" / "target-intent" / "z_deferred.md").write_text(
        header.format("2026-10-01") + table.format("deferred"), encoding="utf-8")
    (ws / "input" / "target-intent" / "a_back.md").write_text(
        header.format("2026-10-09") + table.format("in scope"), encoding="utf-8")
    found = workspace_inventory.inventory(str(ws))

    assert [r["object"] for r in found["active"]] == ["Menu", "Orders", "Stores"]


def test_a_workspace_whose_phase2_does_not_conform_is_not_seeded(tmp_path, monkeypatch):
    ws = make_workspace(tmp_path)
    monkeypatch.setattr(workspace_inventory, "conformance_gate", lambda root, doc: ("FAILS", "diagram_present"))
    monkeypatch.setattr(sys, "argv", ["scan", "--ak-run-dir", str(ws), "--out", str(tmp_path / "p.json")])

    assert scanner.main() == 1
    assert not (tmp_path / "p.json").exists()


def test_the_seeder_writes_the_registry_with_modules_the_config_names(tmp_path, monkeypatch, conforming):
    ws = make_workspace(tmp_path)
    config = tmp_path / "PROJECT_CONFIG.md"
    config.write_text(
        "| `FE_ROUTE_BASE` | `/a99` | x |\n\n### Modules\n\n| module | url prefix | owns |\n|---|---|---|\n"
        "| `orders` | `orders/` | WF-003 imports; Menu, Orders (F-002) |\n"
        "| `master` | `master/` | Stores |\n\n### Shared Backend Components\n", encoding="utf-8")
    registry = tmp_path / "Screens_Registry.md"
    registry.write_text(TEMPLATE_REGISTRY.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [
        "scan", "--ak-run-dir", str(ws), "--screen-key-case", "kebab-case",
        "--project-config", str(config), "--out", str(tmp_path / "p.json"),
        "--write-registry", str(registry)])

    assert scanner.main() == 0
    text = registry.read_text(encoding="utf-8")
    assert "| 1 | `Menu` | `menu` | `menu` | `orders` | `orders/` | `/a99/menu` | `not_started` | `not_started` |" in text
    assert "| 3 | `Stores` | `stores` | `stores` | `master` | `master/` |" in text
    assert "| 1 | `OldOrders` | `old-orders` | `UNASSIGNED` |" in text
    assert "{{SCREEN_1}}" not in text
    proposal = json.loads((tmp_path / "p.json").read_text(encoding="utf-8"))
    assert [r["object"] for r in proposal["excluded"]] == ["Errors", "ErrorList"]


def test_an_id_inside_a_longer_token_does_not_name_a_module():
    modules = [("orders", "orders/", "WF-002 and WF-003")]

    assert scanner.named_module(["Orders", "F-002"], modules) is None
    assert scanner.named_module(["Orders", "F-002"], [("orders", "orders/", "screens F-002, F-004")]) == ("orders", "orders/")


def test_the_writer_refuses_a_registry_someone_has_edited(tmp_path, monkeypatch, conforming):
    ws = make_workspace(tmp_path)
    registry = tmp_path / "Screens_Registry.md"
    edited = TEMPLATE_REGISTRY.read_text(encoding="utf-8").replace("`{{SCREEN_1}}`", "`Hand typed`")
    registry.write_text(edited, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["scan", "--ak-run-dir", str(ws), "--out", str(tmp_path / "p.json"),
                                      "--write-registry", str(registry)])

    assert scanner.main() == 2
    assert registry.read_text(encoding="utf-8") == edited


def test_a_synced_copy_takes_the_phase2_gate_from_its_lock(tmp_path):
    root = make_workspace(tmp_path)
    phase2 = next((root / "output").glob("*_Phase2_*.md"))
    lock = root / "extraction.lock.json"

    lock.write_text(json.dumps({"version": 1, "phases": {"2": "PUBLISHED"}}), encoding="utf-8")
    assert workspace_inventory.conformance_gate(root, phase2) == ("CONFORMS", "")

    lock.write_text(json.dumps({"version": 1, "phases": {"2": "REJECTED"}}), encoding="utf-8")
    gate, detail = workspace_inventory.conformance_gate(root, phase2)
    assert gate == "FAILS" and "REJECTED" in detail

    lock.write_text("{not json", encoding="utf-8")
    assert workspace_inventory.conformance_gate(root, phase2)[0] == "UNKNOWN"


CATALOGUE_HEADER = ("| No. | Phase 2 | Object (production name) | Caption | English (proposed) | Database |\n"
                    "|---:|---|---|---|---|---|\n")


def write_catalogue(ws: Path, rows: list[tuple[str, str, str]]) -> None:
    body = "".join(f"| {i} | **{ident}** | `{name}` | `{name}` | `{english}` | A99 |\n"
                   for i, (ident, name, english) in enumerate(rows, 1))
    (ws / "output" / "A99_ScreenCatalogue.md").write_text(
        "# Catalogue\n\n" + CATALOGUE_HEADER + body + "\n## Next\n", encoding="utf-8")


def proposal_of(tmp_path: Path, conforming_ws: Path, monkeypatch, case: str = "kebab-case") -> dict:
    out = tmp_path / "p.json"
    monkeypatch.setattr(sys, "argv", ["scan", "--ak-run-dir", str(conforming_ws), "--screen-key-case", case,
                                      "--out", str(out)])
    assert scanner.main() == 0
    return {r["screen"]: r for r in json.loads(out.read_text(encoding="utf-8"))["rows"]}


def test_the_catalogues_english_name_is_the_api_path_and_the_route(tmp_path, monkeypatch, conforming):
    ws = make_workspace(tmp_path)
    write_catalogue(ws, [("F-001", "Menu", "main_menu"), ("F-002", "Orders", "order_entry")])

    rows = proposal_of(tmp_path, ws, monkeypatch)

    assert rows["Menu"]["url_segment"] == "main-menu"
    assert rows["Orders"]["url_segment"] == "order-entry"
    assert rows["Orders"]["fe_route"] == "/order-entry"
    assert rows["Orders"]["screen_key"] == "orders"
    assert rows["Stores"]["url_segment"] == "stores"


def test_the_english_name_follows_the_screen_key_case(tmp_path, monkeypatch, conforming):
    ws = make_workspace(tmp_path)
    write_catalogue(ws, [("F-002", "Orders", "order_entry")])

    rows = proposal_of(tmp_path, ws, monkeypatch, case="snake_case")

    assert rows["Orders"]["url_segment"] == "order_entry"


def test_a_name_that_is_not_an_identifier_never_becomes_a_url(tmp_path, monkeypatch, conforming):
    ws = make_workspace(tmp_path)
    write_catalogue(ws, [("F-002", "Orders", "Order entry!")])

    rows = proposal_of(tmp_path, ws, monkeypatch)

    assert rows["Orders"]["url_segment"] == "orders"


def test_two_screens_with_one_english_name_keep_the_first(tmp_path, monkeypatch, conforming):
    ws = make_workspace(tmp_path)
    write_catalogue(ws, [("F-002", "Orders", "order_list"), ("F-006", "Stores", "order_list")])

    rows = proposal_of(tmp_path, ws, monkeypatch)

    assert rows["Orders"]["url_segment"] == "order-list"
    assert rows["Stores"]["url_segment"] == "stores"
    assert "url_segment_english_name_duplicated" in rows["Stores"]["flags"]


def test_a_japanese_object_without_an_english_name_is_flagged(tmp_path):
    records = [{"id": "F-003", "object": "食材", "type": "form"},
               {"id": "F-004", "object": "青果", "type": "form", "english": "produce_list"}]

    rows = scanner.records_to_proposal(records, "kebab-case", [], "/a99")

    assert rows[0]["url_segment"] == "screen-F003"
    assert "url_segment_not_english" in rows[0]["flags"]
    assert rows[1]["url_segment"] == "produce-list"
    assert rows[1]["fe_route"] == "/a99/produce-list"
    assert "url_segment_not_english" not in rows[1]["flags"]


def test_a_workspace_without_a_catalogue_keeps_the_screen_key(tmp_path, monkeypatch, conforming):
    rows = proposal_of(tmp_path, make_workspace(tmp_path), monkeypatch)

    assert rows["Orders"]["url_segment"] == "orders"
