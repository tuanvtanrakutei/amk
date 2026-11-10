"""The manual exporter's relationships, startup/references and row counts reach the bundle.

`ExportAccessObjects.bas` wrote none of these, so an owner working from an export had only
SQL-text inference for relationships, no startup or reference facts, and no row counts.
The JSON shapes below are the ones the exporter wrote against a synthetic two-table
database when it was run for real in Access; the static checks pin that the file still
contains the code that writes them, since Python cannot run VBA.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
BAS = PACKAGE / "tools" / "ExportAccessObjects.bas"
sys.path.insert(0, str(PACKAGE))
sys.path.insert(0, str(PACKAGE / "scripts"))

RELATIONS = [{"name": "CustomerOrderHeader", "table": "Customer", "foreign_table": "OrderHeader",
              "attributes": 0, "fields": [{"name": "CustomerId", "foreign_name": "CustomerId"}]}]
CONTEXT = {
    "startup_form": "frmMenu", "startup_show_db_window": "", "conditional_compilation_constants": "",
    "autoexec_present": False,
    "references": [{"name": "DAO", "guid": "{00025E01-0000-0000-C000-000000000046}", "major": 5, "minor": 0,
                    "full_path": "C:\\Common Files\\DAO\\dao360.dll", "built_in": False, "broken": True}],
}
ROW_COUNTS = [
    {"table": "Customer", "linked": False, "counted": True, "rows": 3, "reason": ""},
    {"table": "LinkedShipment", "linked": True, "counted": False, "rows": None,
     "reason": "linked table: not counted unless the exporter is run with CountLinkedRows True"},
]


def _bas() -> str:
    return BAS.read_bytes().decode("utf-8").replace("\r\n", "\n")


def _record(name: str, payload: object) -> dict:
    return {"kind": "metadata", "logical_id": f"A99:metadata:schema/{name}",
            "path": f"schema/{name}", "text": json.dumps(payload)}


# ----------------------------------------------------------------------- the .bas

def test_the_exporter_writes_the_three_files_and_names_them() -> None:
    text = _bas()
    for name in ("relations.json", "project-context.json", "row-counts.json"):
        assert f'"@@schema@@{name}"'.replace("@@", chr(92)) in text, name
    for key in ("relations=", "vba_references=", "row_counts=", "linked_row_counts="):
        assert f'"{key}" &' in text, key


def test_a_linked_table_is_counted_only_behind_an_argument_that_defaults_off() -> None:
    text = _bas()
    assert "Optional ByVal CountLinkedRows As Boolean = False" in text
    assert "If isLinked And Not countLinked Then" in text
    # Counts only: the one query is a Count(*), and no row is ever read from a table.
    assert "SELECT Count(*) FROM [" in text
    assert "SELECT * FROM [" not in text.replace('"SELECT * FROM [" & tableName', "")
    # And the header says so, where the operator reads it.
    assert 'ExportAccessObjects "<folder>", True' in text
    assert "LOCAL tables only by default" in text


def test_every_new_item_records_a_failure_instead_of_stopping() -> None:
    text = _bas()
    for kind in ("relations", "relation", "references", "reference", "autoexec", "row-count"):
        assert f'AddSkip "{kind}"' in text, kind


def test_the_references_carry_every_field_the_kit_reads() -> None:
    text = _bas()
    for key in ("name", "guid", "major", "minor", "full_path", "built_in", "broken"):
        assert f'Q & "{key}" & Q' in text, key
    assert "Application.References" in text


def test_the_exporter_version_moved_past_the_copy_that_wrote_none_of_this() -> None:
    match = re.search(r'EXPORTER_VERSION As String = "([\d.]+)"', _bas())
    assert match
    version = tuple(int(part) for part in match.group(1).split("."))
    assert version > (2, 12, 0)
    assert version >= (2, 34, 0)


def test_the_kit_tool_marker_and_entry_points_are_kept() -> None:
    text = _bas()
    assert 'KIT_TOOL_MARKER As String = "@ak-tool"' in text
    assert "Sub ExportAccessObjects(" in text


def test_the_file_is_still_crlf_with_no_bare_line_feed() -> None:
    raw = BAS.read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n")


# ----------------------------------------------------------------------- the import

def test_package_classification_routes_the_new_files_as_schema_metadata() -> None:
    import build_import_manifest as bim

    for name in ("relations.json", "project-context.json", "row-counts.json"):
        assert bim.classify(Path("schema") / name) == ("metadata", "backend"), name


def test_relations_become_declared_relationship_rows() -> None:
    from adapters.base import empty_sections
    from adapters.imported_sources.adapter import _route_record

    sections = empty_sections()
    _route_record(sections, _record("relations.json", RELATIONS))
    [row] = sections["databases"]["declared_relationships"]
    # The referencing column is `from`, the referenced one `to`: what the data catalogue
    # and the entity diagram read.
    assert (row["from"], row["to"], row["enforced"]) == ("OrderHeader.CustomerId", "Customer.CustomerId", True)
    assert row["database_id"] == "A99"
    assert sections["databases"]["objects"] == []


def test_attribute_bit_two_means_not_enforced() -> None:
    from adapters.base import empty_sections
    from adapters.imported_sources.adapter import _route_record

    sections = empty_sections()
    _route_record(sections, _record("relations.json", [{**RELATIONS[0], "attributes": 2}]))
    assert sections["databases"]["declared_relationships"][0]["enforced"] is False


def test_an_empty_relations_file_is_routed_and_adds_nothing() -> None:
    from adapters.base import empty_sections
    from adapters.imported_sources.adapter import _route_record

    sections = empty_sections()
    _route_record(sections, _record("relations.json", []))
    assert sections["databases"]["declared_relationships"] == []
    assert sections["databases"]["objects"] == []


def test_project_context_and_row_counts_are_carried_whole() -> None:
    from adapters.base import empty_sections
    from adapters.imported_sources.adapter import _route_record

    sections = empty_sections()
    _route_record(sections, _record("project-context.json", CONTEXT))
    _route_record(sections, _record("row-counts.json", ROW_COUNTS))
    [context] = sections["databases"]["project_context"]
    assert context["startup_form"] == "frmMenu" and context["references"][0]["broken"] is True
    assert [row["rows"] for row in sections["databases"]["row_counts"]] == [3, None]
    assert sections["databases"]["objects"] == []


@pytest.mark.parametrize("name", ["relations.json", "project-context.json", "row-counts.json"])
def test_a_malformed_file_is_not_half_read(name: str) -> None:
    from adapters.base import empty_sections
    from adapters.imported_sources.adapter import _route_record

    sections = empty_sections()
    _route_record(sections, {**_record(name, []), "text": "{not json"})
    assert sections["databases"]["declared_relationships"] == []
    assert sections["databases"]["project_context"] == []
    assert sections["databases"]["row_counts"] == []


def test_a_counted_table_reports_data_state_and_an_uncounted_list_does_not() -> None:
    from adapters.base import empty_sections
    from adapters.imported_sources.adapter import _content_capabilities
    from contracts import evidence_classes as ec

    sections = empty_sections()
    sections["databases"]["row_counts"] = [ROW_COUNTS[1]]
    assert "row_count_inventory" not in _content_capabilities(sections)
    sections["databases"]["row_counts"] = ROW_COUNTS
    capabilities = _content_capabilities(sections)
    assert "row_count_inventory" in capabilities
    assert "DATA_STATE" in ec.observe(set(capabilities))


def test_the_bundle_writes_the_two_new_inventories() -> None:
    from adapters.base import empty_sections

    assert {"project_context", "row_counts"} <= set(empty_sections()["databases"])
    assert '"project_context": "project-context.json"' in (PACKAGE / "contracts" / "bundle_assembly.py").read_text(encoding="utf-8")


# ----------------------------------------------------------------------- export-package

def test_export_package_writes_project_context_from_the_receipt() -> None:
    import export_package as ep

    receipt = {"project_context": {**CONTEXT, "access_version": "11.0", "process_bitness": "32-bit"}}
    written = ep.project_context_file(receipt)
    assert written == CONTEXT  # nothing about the machine travels
    assert ep.project_context_file({}) is None
    assert ep.project_context_file({"project_context": {"access_version": "11.0"}}) is None


def test_export_package_collects_it_beside_relations(tmp_path: Path) -> None:
    import export_package as ep

    stage, export = tmp_path / "stage", tmp_path / "export"
    (stage / "schema").mkdir(parents=True)
    export.mkdir()
    (stage / "schema" / "tables.json").write_text("[]", encoding="utf-8")
    (stage / "schema" / "relations.json").write_text("[]", encoding="utf-8")
    ep.collect_export(stage, export, {"project_context": CONTEXT})
    assert json.loads((export / "schema" / "project-context.json").read_text(encoding="utf-8")) == CONTEXT
    assert (export / "schema" / "relations.json").is_file()
    assert b"\r\n" not in (export / "schema" / "project-context.json").read_bytes()


def test_the_live_route_says_what_it_still_lacks() -> None:
    import export_package as ep

    lacking = " ".join(ep.lacks({"vba": 1}, {"objects": True}))
    assert "row-counts.json" in lacking and "takes no row counts" in lacking


def test_carried_decisions_and_interviews_are_not_document_evidence() -> None:
    """target-intent/ and interviews/ travel as kind `document`: the import must not read
    them as business documents, or a package holding only decisions or interview records
    would satisfy DOCUMENT."""
    from adapters.base import empty_sections
    from adapters.imported_sources.adapter import _content_capabilities
    sections = empty_sections()
    sections["evidence_sources"]["documents"]["inventory"].append(
        {"logical_id": "A99:document:target-intent/TI-001.md", "kind": "document", "role": "decision"})
    assert "document_inventory" not in _content_capabilities(sections)
    # An interview record, declared as 2.34 declares it and as a 2.33 package did.
    sections["evidence_sources"]["documents"]["inventory"] += [
        {"logical_id": "A99:document:interviews/Order Support.md", "kind": "document", "role": "interview"},
        {"logical_id": "A99:document:interviews/2026-01-05.md", "kind": "document", "role": "documentation"},
    ]
    assert "document_inventory" not in _content_capabilities(sections)
    sections["evidence_sources"]["documents"]["inventory"].append(
        {"logical_id": "A99:document:documents/spec.pdf", "kind": "document", "role": "documentation"})
    assert "document_inventory" in _content_capabilities(sections)
