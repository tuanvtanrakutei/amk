"""Every reader of Screens_Registry.md still reads the Active rows, and only them, once the
registry has a Removed From Scope section (A148).

A customer dropped screens that were already built. The registry got a third table for them,
and two readers took it for screens: one could pick a removed screen as a twin, one reported a
duplicate key. This keeps all of the readers on one fixture, so a new reader or a changed one
that reads the Removed table fails here.
"""
from __future__ import annotations

import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
for _path in (PACKAGE / "modernize" / "scripts", PACKAGE / "hooks"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import adr  # noqa: E402
import plan_batch  # noqa: E402
import plan_from_twin  # noqa: E402
import review_queue  # noqa: E402
import screen_record  # noqa: E402
import screen_rule_ids  # noqa: E402
import screen_specs  # noqa: E402
import session_context  # noqa: E402
import stage_brief  # noqa: E402
import validate_docs  # noqa: E402

REGISTRY = """# Screens Registry

## Active Screens

| # | screen | screen_key | url_segment | module | module_prefix | fe_route | rule_prefix | status_be | status_fe | e2e_spec | owns |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `OrderEntry` | `order-entry` | `order-entry` | `orders` | `orders/` | `/orders/entry` | ORD | `verified` | `verified` | e2e/order-entry.spec.ts | |
| 2 | `OrderList` | `order-list` | `order-list` | `orders` | `orders/` | `/orders/list` | OLS | `implemented` | `not_started` | | |

## Removed From Scope

A screen that was built and then dropped by a recorded decision.

| # | screen | screen_key | status when dropped | decision | built code |
|---|---|---|---|---|---|
| 1 | `OldReport` | `old-report` | `verified` | `Scope_Change_2026-11-01.md` | `backend/app/orders/old_report.py` |
| 2 | `OldQuery` | `old-query` | `verified` | `Scope_Change_2026-11-01.md` | none |

## Future Scope

| # | screen | screen_key (proposed) | module (proposed) |
|---|---|---|---|
| 1 | LaterScreen | later-screen | orders |
"""

ACTIVE = {"OrderEntry", "OrderList"}
KEYS = {"order-entry", "order-list"}


def docs_with(tmp_path: Path) -> Path:
    docs = tmp_path / "docs"
    docs.mkdir()
    with open(docs / "Screens_Registry.md", "w", encoding="utf-8", newline="\n") as handle:
        handle.write(REGISTRY)
    return docs


def names(rows: list[dict[str, str]]) -> set[str]:
    return {r["screen"] for r in rows}


def test_the_text_readers_see_the_active_rows_only(tmp_path: Path) -> None:
    docs = docs_with(tmp_path)
    path = docs / "Screens_Registry.md"
    assert names(plan_batch.registry_rows(REGISTRY)) == ACTIVE
    assert names(session_context.registry_rows(str(path))) == ACTIVE
    assert names(plan_from_twin.registry_rows(docs)) == ACTIVE
    assert names(screen_specs.read_registry(docs)) == ACTIVE
    assert {r["screen"] for r in screen_rule_ids.registry_rows(path)} == ACTIVE


def test_the_readers_that_look_a_screen_up_find_an_active_one_and_not_a_removed_one(tmp_path: Path) -> None:
    docs = docs_with(tmp_path)
    assert screen_record.registry_row(docs, "OrderList")["screen_key"] == "order-list"
    assert stage_brief.registry(docs, "OrderEntry")["screen_key"] == "order-entry"
    for lookup in (lambda: screen_record.registry_row(docs, "OldReport"),
                   lambda: stage_brief.registry(docs, "OldReport")):
        try:
            lookup()
        except (screen_record.Problem, stage_brief.Unusable):
            pass
        else:
            raise AssertionError("a removed screen was found in the registry")


def test_the_heading_readers_see_the_active_rows_only(tmp_path: Path) -> None:
    docs = docs_with(tmp_path)
    assert adr.registry_screens(docs) == ACTIVE
    assert adr.registry_screens(docs, "screen_key") == KEYS
    (docs / "PROJECT_CONFIG.md").write_text("# config\n", encoding="utf-8")
    project = review_queue.Project(tmp_path, docs, None)
    assert {s["screen"] for s in project.screens} == ACTIVE


def test_the_validator_is_quiet_about_a_registry_with_a_removed_section(tmp_path: Path) -> None:
    docs = docs_with(tmp_path)
    findings = validate_docs.Findings()
    validate_docs.check_registry(findings, str(docs), str(docs / "Screens_Registry.md"))
    assert findings.rows == []


def test_the_template_registry_still_reads_as_a_registry(tmp_path: Path) -> None:
    """The unfilled template has the new section, and its sample row is still the Active one."""
    template = (PACKAGE / "modernize" / "templates" / "Screens_Registry.md").read_text(encoding="utf-8")
    assert "## Removed From Scope" in template
    assert template.index("## Active Screens") < template.index("## Removed From Scope") < template.index("## Future Scope")
    assert [r["screen"] for r in plan_batch.registry_rows(template)] == []   # {{SCREEN_n}} rows are skipped
    findings = validate_docs.Findings()
    path = tmp_path / "Screens_Registry.md"
    path.write_text(template, encoding="utf-8", newline="\n")
    validate_docs.check_registry(findings, str(tmp_path), str(path))
    assert findings.rows == []
