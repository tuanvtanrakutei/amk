"""plan_from_twin.py drafts a screen's plan from its twin's, marks it, and says what is left of the twin."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE / "modernize" / "scripts" / "plan_from_twin.py"

REGISTRY = """# Screens Registry

| screen | screen_key | url_segment | module | module_prefix | fe_route | status_be | status_fe |
|---|---|---|---|---|---|---|---|
| FoodOrder | screen-F002 | food-order | orders | FO | /orders/food-order | verified | verified |
| ProduceOrder | screen-F007 | produce-order | orders | PO | /orders/produce-order | planned | planned |
| Stray | screen-F009 | stray | orders | FO | /orders/stray | verified | verified |
"""

PLAN = """# FoodOrder plan

Screen FoodOrder, key screen-F002, served at food-order and routed at /orders/food-order.

<!-- ak:facts status -->
| k | v |
|---|---|
| screen | FoodOrder |
<!-- /ak:facts -->

F-002 and F002 are the inventory ids; F-0021 is not.
Decision D-F002-ORDER holds. TblFoodHeader joins TblFood on FoodId.
"""


def docs_with(tmp_path: Path, registry: str = REGISTRY, plan: bytes | None = None, with_plan: bool = True) -> Path:
    docs = tmp_path / "docs"
    (docs / "Screen_plans").mkdir(parents=True)
    (docs / "Screens_Registry.md").write_text(registry, encoding="utf-8")
    if with_plan:
        (docs / "Screen_plans" / "FoodOrder.md").write_bytes(PLAN.encode("utf-8") if plan is None else plan)
    return docs


def run(docs: Path, *extra: str, twin: str = "FoodOrder", screen: str = "ProduceOrder") -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), "--docs", str(docs), "--twin", twin, "--screen", screen, *extra],
                          capture_output=True, text=True, encoding="utf-8")


def produce_plan(docs: Path) -> Path:
    """The new screen has no file in either layout, so its plan is written in the new one (A140)."""
    return docs / "screens" / "screen-F007" / "contract.md"


def draft(docs: Path) -> bytes:
    return produce_plan(docs).read_bytes()


def data_of(done: subprocess.CompletedProcess) -> dict:
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def counts(data: dict) -> dict[str, int]:
    return {s["old"]: s["count"] for s in data["substitutions"]}


def test_the_twins_registry_identifiers_become_the_screens_with_their_counts(tmp_path: Path) -> None:
    docs = docs_with(tmp_path)
    data = data_of(run(docs, "--json"))
    text = draft(docs).decode("utf-8")
    # the route holds the url segment: the longer string is replaced whole, the segment only where it stands alone
    assert counts(data)["FoodOrder"] == 3 and counts(data)["screen-F002"] == 1
    assert counts(data)["/orders/food-order"] == 1 and counts(data)["food-order"] == 1
    assert "ProduceOrder plan" in text and "key screen-F007" in text and "routed at /orders/produce-order." in text
    assert "served at produce-order and" in text and "food-order" not in text


def test_the_same_module_prefix_is_not_a_substitution(tmp_path: Path) -> None:
    docs = docs_with(tmp_path)
    data = data_of(run(docs, "--json", screen="Stray"))
    assert "module_prefix" not in {s["source"] for s in data["substitutions"]}
    assert Path(data["written"]).as_posix().endswith("screens/screen-F009/contract.md")


def test_a_different_module_prefix_is_a_substitution(tmp_path: Path) -> None:
    docs = docs_with(tmp_path, plan=b"# Plan\n\nRules FO-01 and FO-02.\n")
    data = data_of(run(docs, "--json"))
    assert counts(data)["FO"] == 2 and "PO-01 and PO-02" in draft(docs).decode("utf-8")


def test_the_twin_and_the_screen_may_be_given_by_key(tmp_path: Path) -> None:
    docs = docs_with(tmp_path)
    data = data_of(run(docs, "--json", twin="screen-F002", screen="screen-F007"))
    assert data["twin"] == "screen-F002" and data["screen"] == "screen-F007"
    assert (produce_plan(docs)).is_file()


def test_map_applies_exact_strings_and_the_longest_goes_first(tmp_path: Path) -> None:
    docs = docs_with(tmp_path)
    # given shortest first: replacing in that order would turn TblFoodHeader into TblProduceHeader
    data = data_of(run(docs, "--json", "--map", "TblFood=TblProduce", "--map", "TblFoodHeader=TblPHead"))
    assert "TblPHead joins TblProduce on FoodId" in draft(docs).decode("utf-8")
    assert counts(data)["TblFoodHeader"] == 1 and counts(data)["TblFood"] == 1


def test_a_replacement_is_never_replaced_again_and_a_map_is_not_a_pattern(tmp_path: Path) -> None:
    docs = docs_with(tmp_path)
    data = data_of(run(docs, "--json", "--map", "FoodId=TblFood", "--map", "Tbl.*Header=X"))
    text = draft(docs).decode("utf-8")
    assert "on TblFood." in text and "TblFoodHeader joins" in text
    assert counts(data)["Tbl.*Header"] == 0


def test_a_map_without_equals_is_exit_2(tmp_path: Path) -> None:
    docs = docs_with(tmp_path)
    done = run(docs, "--map", "nothing")
    assert done.returncode == 2 and "OLD=NEW" in done.stderr
    assert not (produce_plan(docs)).exists()


def test_what_still_names_the_twin_is_reported_by_line_with_its_decisions(tmp_path: Path) -> None:
    docs = docs_with(tmp_path)
    data = data_of(run(docs, "--json"))
    lines = draft(docs).decode("utf-8").split("\n")
    got = [(r["line"], r["kind"], r["token"]) for r in data["remaining"]]
    id_line = next(n for n, line in enumerate(lines, 1) if "inventory ids" in line)
    assert got == [(id_line, "id", "F-002"), (id_line, "id", "F002"), (id_line + 1, "decision", "D-F002-ORDER")]
    assert "F-0021" in lines[id_line - 1]


def test_a_twin_name_the_registry_cannot_replace_is_reported(tmp_path: Path) -> None:
    registry = REGISTRY.replace("| produce-order |", "|  |")
    docs = docs_with(tmp_path, registry=registry, plan=b"# Plan\n\nServed at food-order, form FoodOrder.\n")
    data = data_of(run(docs, "--json", "--map", "FoodOrder=ProduceOrder"))
    assert [(r["kind"], r["token"]) for r in data["remaining"]] == [("twin", "food-order")]


def test_the_report_in_text_names_each_substitution_and_leftover(tmp_path: Path) -> None:
    done = run(docs_with(tmp_path))
    assert done.returncode == 0
    assert "`FoodOrder` -> `ProduceOrder`" in done.stdout and "D-F002-ORDER" in done.stdout
    assert "Still specific to the twin (3)" in done.stdout


def test_an_existing_target_is_exit_2_until_force(tmp_path: Path) -> None:
    docs = docs_with(tmp_path)
    target = produce_plan(docs)
    target.parent.mkdir(parents=True)
    target.write_text("mine\n", encoding="utf-8")
    done = run(docs)
    assert done.returncode == 2 and "--force" in done.stderr and target.read_text(encoding="utf-8") == "mine\n"
    assert run(docs, "--force").returncode == 0
    assert target.read_text(encoding="utf-8").startswith("<!-- ak:twin-draft")


def test_a_missing_row_or_plan_is_exit_2(tmp_path: Path) -> None:
    docs = docs_with(tmp_path)
    assert run(docs, twin="Nowhere").returncode == 2
    assert run(docs, screen="Nowhere").returncode == 2
    assert run(docs, twin="FoodOrder", screen="FoodOrder").returncode == 2
    assert run(docs, twin="ProduceOrder", screen="Stray").returncode == 2  # the twin has no plan file


def test_crlf_is_kept_and_so_is_everything_else(tmp_path: Path) -> None:
    docs = docs_with(tmp_path, plan=PLAN.replace("\n", "\r\n").encode("utf-8"))
    assert run(docs).returncode == 0
    raw = draft(docs)
    assert b"\r\n" in raw and raw.replace(b"\r\n", b"").count(b"\n") == 0
    facts = b"<!-- ak:facts status -->\r\n| k | v |\r\n|---|---|\r\n| screen | ProduceOrder |\r\n<!-- /ak:facts -->\r\n"
    assert facts in raw


def test_lf_stays_lf_and_an_unchanged_body_is_byte_for_byte(tmp_path: Path) -> None:
    body = "# Plan\n\nNothing to rename here.\n\n```\ntabs\tand  spaces  \n```\n"
    docs = docs_with(tmp_path, plan=body.encode("utf-8"))
    assert run(docs).returncode == 0
    raw = draft(docs)
    assert b"\r" not in raw
    assert raw.decode("utf-8").endswith("\n\nNothing to rename here.\n\n```\ntabs\tand  spaces  \n```\n")


def test_the_marker_is_the_first_line_and_the_note_follows_the_h1(tmp_path: Path) -> None:
    docs = docs_with(tmp_path)
    assert run(docs).returncode == 0
    lines = draft(docs).decode("utf-8").split("\n")
    assert lines[0] == "<!-- ak:twin-draft from=screen-F002 -->"
    assert lines[1] == "# ProduceOrder plan" and lines[2] == "" and lines[3].startswith("> Drafted from the twin")
    assert "delete" in lines[3] and lines[4] == ""
    assert "screen-F002" not in "\n".join(lines[1:5])


def test_g2_fails_on_the_draft_and_passes_once_the_marker_is_removed(tmp_path: Path) -> None:
    docs = docs_with(tmp_path, plan=b"# Plan\n\n## Legacy-To-New Mapping\n\nnone\n\n## Gap Matrix\n\nnone\n")
    assert run(docs).returncode == 0
    plan = produce_plan(docs)
    out = tmp_path / "output"
    out.mkdir()
    (out / "A99_Identifiers.json").write_text(json.dumps({"entries": []}), encoding="utf-8")
    (out / "A99_TraceabilityMatrix.csv").write_text(
        "workflow_id,step,screen,evidence_ids\nWF-001,1,ProduceOrder,EV-1\n", encoding="utf-8")
    scope = PACKAGE / "modernize" / "scripts" / "screen_scope.py"

    def gate() -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(scope), "--ak", str(out), "--screen", "ProduceOrder", "--plan", str(plan)],
                              capture_output=True, text=True, encoding="utf-8")

    failed = gate()
    assert failed.returncode == 1 and "drafted from a twin" in failed.stdout
    lines = plan.read_text(encoding="utf-8").split("\n")
    plan.write_text("\n".join(lines[1:]), encoding="utf-8", newline="")
    assert gate().returncode == 0


def test_a_twin_that_is_not_verified_warns_and_still_drafts(tmp_path: Path) -> None:
    docs = docs_with(tmp_path)
    registry = REGISTRY.replace("| verified | verified |\n| ProduceOrder", "| verified | planned |\n| ProduceOrder")
    (docs / "Screens_Registry.md").write_text(registry, encoding="utf-8")
    data = data_of(run(docs, "--json"))
    assert data["warnings"] == ["the twin's fe status is `planned`, not verified"]
    assert (produce_plan(docs)).is_file()


def test_a_twin_in_the_new_layout_is_read_from_its_folder(tmp_path: Path) -> None:
    docs = docs_with(tmp_path, with_plan=False)
    twin = docs / "screens" / "screen-F002" / "contract.md"
    twin.parent.mkdir(parents=True)
    twin.write_bytes(PLAN.encode("utf-8"))
    assert run(docs).returncode == 0
    assert draft(docs).decode("utf-8").startswith("<!-- ak:twin-draft from=screen-F002")
    assert not (docs / "Screen_plans" / "ProduceOrder.md").exists()


REMOVED_REGISTRY = """# Screens Registry

## Active Screens

| # | screen | screen_key | url_segment | module | module_prefix | fe_route | status_be | status_fe |
|---|---|---|---|---|---|---|---|---|
| 1 | FoodOrder | screen-F002 | food-order | orders | FO | /orders/food-order | verified | verified |
| 2 | ProduceOrder | screen-F007 | produce-order | orders | PO | /orders/produce-order | planned | planned |

## Removed From Scope

| # | screen | screen_key | status when dropped | decision | built code |
|---|---|---|---|---|---|
| 1 | DroppedOrder | screen-F010 | verified | Scope_2026-11-01.md | backend/app/orders/dropped.py |

## Future Scope

| # | screen | screen_key (proposed) | module (proposed) |
|---|---|---|---|
| 1 | LaterOrder | screen-F011 | orders |
"""


def test_a_removed_or_future_screen_is_never_a_twin(tmp_path: Path) -> None:
    docs = docs_with(tmp_path, registry=REMOVED_REGISTRY)
    (docs / "Screen_plans" / "DroppedOrder.md").write_bytes(PLAN.encode("utf-8"))
    for dropped in ("DroppedOrder", "screen-F010"):
        done = run(docs, twin=dropped)
        assert done.returncode == 2 and "no row for the twin" in done.stderr
    done = run(docs, screen="DroppedOrder")
    assert done.returncode == 2 and "no row for the screen" in done.stderr
    assert data_of(run(docs, "--json"))["twin"] == "screen-F002"
