"""Defects a first run on an Access-only database met, each pinned on a synthetic fixture.

The database in question held only local tables: no linked table, no declared index, no
primary key. Nothing here names a real application; every table is invented.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE))
sys.path.insert(0, str(PACKAGE / "contracts"))
AK = PACKAGE / "scripts" / "ak.py"

from adapters.base import empty_sections  # noqa: E402
from adapters.imported_sources.adapter import _content_capabilities, _route_schema_tables  # noqa: E402
from adapters.managed_access.adapter import ManagedAccessAdapter, _access_capabilities  # noqa: E402
import manifest_v22  # noqa: E402
import migration  # noqa: E402
import sql_relationships as sql  # noqa: E402


def ak(*args: str, cwd: Path = PACKAGE) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(AK), *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
    )


# --- 1. the manifest `init` writes ---------------------------------------------------------


def test_the_manifest_init_writes_validates_against_the_kits_own_schema(tmp_path: Path) -> None:
    done = ak("init", "--root", str(tmp_path), "--app-id", "Z01")
    assert done.returncode == 0, done.stdout + done.stderr
    manifest = tmp_path / "Z01" / "manifest.yaml"
    text = manifest.read_text(encoding="utf-8")
    assert "refresh_policy" not in text and "corpus_policy" not in text
    assert manifest_v22.load_manifest(manifest).version == "2.1"


def test_a_manifest_written_by_an_older_init_still_validates(tmp_path: Path) -> None:
    ak("init", "--root", str(tmp_path), "--app-id", "Z01")
    manifest = tmp_path / "Z01" / "manifest.yaml"
    text = manifest.read_text(encoding="utf-8")
    older = text.replace(
        "multi_agent:", '  refresh_policy: "before_each_phase"\n  corpus_policy: "binary_free_normalized"\nmulti_agent:')
    assert older != text
    manifest.write_text(older, encoding="utf-8")
    assert manifest_v22.load_manifest(manifest).version == "2.1"


def test_acquire_plan_on_a_v21_manifest_says_what_to_run_instead_of_a_traceback(tmp_path: Path) -> None:
    ak("init", "--root", str(tmp_path), "--app-id", "Z01")
    done = ak("acquire", "plan", str(tmp_path / "Z01"))
    assert done.returncode == 2
    assert "Traceback" not in done.stdout + done.stderr
    assert "manifest migrate" in done.stdout and "--write" in done.stdout


V21_WITH_DATABASE = (
    'version: "2.1"\napp:\n  id: "Z01"\n  name_en: "Z01"\n'
    'sources:\n  access_databases:\n    - database_id: "MAIN"\n      path: "input/Main.mdb"\n      format: "mdb"\n'
    'outputs:\n  root: "outputs"\n  languages: ["EN"]\n  derived:\n    e2e_html: true\n    boundary_html: true\n'
    '  phases:\n    phase4: false\n'
)


def test_manifest_migrate_write_produces_a_manifest_that_loads_and_keeps_the_old_one(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.yaml"
    manifest.write_text(V21_WITH_DATABASE, encoding="utf-8")
    done = ak("manifest", "migrate", "--manifest", str(manifest), "--write")
    assert done.returncode == 0, done.stdout + done.stderr
    loaded = manifest_v22.load_manifest(manifest)
    assert loaded.version == "2.2" and loaded.classification is not None
    assert loaded.classification.topology == "monolith"
    assert [a.id for a in loaded.artifacts] == ["MAIN"]
    # The choice the operator made in V2.1 is carried over, not reset.
    assert manifest_v22.requested_phases(manifest.read_text(encoding="utf-8"))["phase4"] is False
    assert (tmp_path / "manifest.v2.1.yaml").read_text(encoding="utf-8") == V21_WITH_DATABASE


def test_manifest_migrate_write_to_another_file_leaves_the_source_alone(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.yaml"
    manifest.write_text(V21_WITH_DATABASE, encoding="utf-8")
    target = tmp_path / "out" / "manifest.v22.yaml"
    assert ak("manifest", "migrate", "--manifest", str(manifest), "--output", str(target), "--write").returncode == 0
    assert manifest.read_text(encoding="utf-8") == V21_WITH_DATABASE
    assert yaml.safe_load(target.read_text(encoding="utf-8"))["version"] == "2.2"


def test_manifest_migrate_write_refuses_to_guess_a_topology(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.yaml"
    manifest.write_text(V21_WITH_DATABASE.replace(
        'access_databases:\n    - database_id: "MAIN"\n      path: "input/Main.mdb"\n      format: "mdb"\n',
        "access_databases: []\n"), encoding="utf-8")
    with pytest.raises(migration.MigrationBlocked):
        migration.migrated_manifest(manifest)
    done = ak("manifest", "migrate", "--manifest", str(manifest), "--write")
    assert done.returncode == 2 and "ERROR" in done.stdout
    assert yaml.safe_load(manifest.read_text(encoding="utf-8"))["version"] == "2.1"


# --- 2. the commands the guide names --------------------------------------------------------


def test_init_takes_the_languages_the_guide_names(tmp_path: Path) -> None:
    assert ak("init", "--root", str(tmp_path), "--app-id", "Z01", "--languages", "EN,JA").returncode == 0
    text = (tmp_path / "Z01" / "manifest.yaml").read_text(encoding="utf-8")
    assert 'languages: ["EN", "JA"]' in text
    assert ak("init", "--root", str(tmp_path), "--app-id", "Z02", "--languages", "XX").returncode != 0


def test_init_languages_reach_a_manifest_written_from_a_source(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    (source / "Main.mdb").write_bytes(b"synthetic")
    assert ak("init", "--root", str(tmp_path), "--app-id", "Z03", "--source", str(source),
              "--languages", "EN,VI").returncode == 0
    data = yaml.safe_load((tmp_path / "Z03" / "manifest.yaml").read_text(encoding="utf-8"))
    assert data["outputs"]["languages"] == ["EN", "VI"]


def test_the_guide_says_which_verbs_have_no_subcommand() -> None:
    guide = (PACKAGE / "skills" / "investigate" / "SKILL.md").read_text(encoding="utf-8")
    assert "have no `ak.py` subcommand of their own" in guide
    helped = ak("--help").stdout
    for verb in ("assess", "next", "run"):
        assert f"\n    {verb} " not in helped


# --- 4. an empty boundary or key inventory is a finding -------------------------------------


def _managed_sections(tables: list[dict]) -> dict:
    sections = empty_sections()
    sections["databases"]["tables"] = tables
    sections["databases"]["fields"] = [{"table": "Items", "name": "Code"}]
    return sections


def test_a_managed_database_with_no_linked_table_still_answers_the_boundary_question() -> None:
    capabilities = _access_capabilities(_managed_sections([{"name": "Items", "connect": ""}]))
    assert "boundary_inventory" in capabilities


def test_a_managed_database_whose_tables_list_no_index_still_answers_the_key_question() -> None:
    sections = _managed_sections([{"name": "Items"}])
    assert "key_index_inventory" not in _access_capabilities(sections)
    assert "key_index_inventory" in _access_capabilities(sections, indexes_read=True)


def test_no_tables_read_means_no_boundary_answer() -> None:
    assert "boundary_inventory" not in _access_capabilities(empty_sections())


def test_an_export_that_states_a_connect_value_for_its_tables_has_read_the_boundary() -> None:
    sections = empty_sections()
    record = {"logical_id": "MAIN:schema/tables.json", "path": "schema/tables.json",
              "text": json.dumps([{"name": "Items", "connect": "", "fields": [{"name": "Code"}], "indexes": []}])}
    assert _route_schema_tables(sections, record)
    capabilities = _content_capabilities(sections)
    assert "boundary_inventory" in capabilities and "key_index_inventory" in capabilities
    assert sections["interfaces"]["linked_tables"] == []


def test_an_export_that_never_said_stays_unanswered() -> None:
    sections = empty_sections()
    record = {"logical_id": "MAIN:schema/tables.json", "path": "schema/tables.json",
              "text": json.dumps([{"name": "Items", "fields": [{"name": "Code"}]}])}
    assert _route_schema_tables(sections, record)
    capabilities = _content_capabilities(sections)
    assert "boundary_inventory" not in capabilities and "key_index_inventory" not in capabilities


# --- 5. names as Jet compares them ----------------------------------------------------------

TABLES = {"ＯrderM", "Unit", "Stock"}  # the first is spelled with a full-width O and M


def test_two_spellings_that_differ_only_in_width_are_one_table() -> None:
    result = sql.analyse(
        {"q1": "SELECT * FROM OrderM INNER JOIN Stock ON OrderM.Code = Stock.Code;",
         "q2": "SELECT * FROM [ＯrderＭ] INNER JOIN Stock ON ＯrderＭ.Code = Stock.Code;"},
        TABLES)
    assert result.dangling == {} and result.unresolved_aliases == {}
    [relationship] = result.relationships
    assert relationship.occurrences == 2
    assert {relationship.left_table, relationship.right_table} == {"ＯrderM", "Stock"}


def test_a_name_differing_only_in_case_is_the_same_table() -> None:
    result = sql.analyse({"q": "SELECT * FROM unit INNER JOIN STOCK ON unit.Code = STOCK.Code;"}, TABLES)
    assert result.dangling == {} and len(result.relationships) == 1


def test_an_auto_numbered_alias_is_not_a_missing_table() -> None:
    result = sql.analyse(
        {"q": "SELECT * FROM Stock INNER JOIN Unit AS Unit_1 ON Stock.Code = Unit_1.Code "
              "INNER JOIN Unit AS Unit_2 ON Unit_1.Parent = Unit_2.Code;"},
        TABLES)
    assert result.dangling == {} and result.unresolved_aliases == {}
    assert any({r.left_table, r.right_table} == {"Stock", "Unit"} for r in result.relationships)


def test_an_auto_numbered_alias_with_a_wide_name_resolves_to_the_table() -> None:
    result = sql.analyse(
        {"q": "SELECT * FROM Stock INNER JOIN ＵnitＭ AS ＵnitＭ_1 ON Stock.Code = ＵnitＭ_1.Code;"},
        TABLES | {"UnitM"})
    assert result.dangling == {} and result.unresolved_aliases == {}
    assert {(r.left_table, r.right_table) for r in result.relationships} == {("Stock", "UnitM")}


def test_a_number_suffixed_name_with_no_base_table_is_still_reported_missing() -> None:
    result = sql.analyse({"q": "SELECT * FROM Missing_1;"}, TABLES)
    assert result.dangling == {"q": ["Missing_1"]}


def test_a_table_really_named_with_a_number_wins_over_its_base() -> None:
    result = sql.analyse({"q": "SELECT * FROM Unit_1 INNER JOIN Stock ON Unit_1.Code = Stock.Code;"},
                         TABLES | {"Unit_1"})
    assert {(r.left_table, r.right_table) for r in result.relationships} == {("Stock", "Unit_1")}


def test_a_recordset_source_is_matched_the_same_way() -> None:
    assert sql.recordset_source_table("ＯrderM", {"OrderM"}) == "OrderM"
    assert sql.recordset_source_table("SELECT * FROM stock", {"Stock"}) == "Stock"
    assert sql.recordset_source_table("Absent", {"Stock"}) is None


# --- 6. row counts on the managed route -----------------------------------------------------


def _extraction(tables: list[dict]) -> dict:
    return {"database_id": "MAIN", "status": "EXTRACTED", "source": {"sha256": "a" * 64},
            "components": [], "tables": tables, "warnings": []}


def test_the_managed_route_carries_the_row_counts_the_extractor_took() -> None:
    adapter = ManagedAccessAdapter()
    contribution = adapter.normalize(adapter.result_from_extraction("SYN", _extraction([
        {"name": "Items", "connect": "", "fields": [], "indexes": [], "rows": 2, "rows_counted": True, "rows_reason": ""},
        {"name": "Empty1", "connect": "", "fields": [], "indexes": [], "rows": 0, "rows_counted": True, "rows_reason": ""},
        {"name": "Linked1", "connect": "ODBC;DSN=x", "fields": [], "indexes": [], "rows": None,
         "rows_counted": False, "rows_reason": "linked table: not counted"},
    ])))
    rows = {row["table"]: row for row in contribution["databases"]["row_counts"]}
    assert rows["Items"]["rows"] == 2 and rows["Items"]["counted"] is True
    assert rows["Empty1"]["rows"] == 0 and rows["Empty1"]["counted"] is True
    assert rows["Linked1"]["counted"] is False and rows["Linked1"]["linked"] is True
    assert rows["Linked1"]["rows"] is None and "not counted" in rows["Linked1"]["reason"]
    assert "row_count_inventory" in contribution["provenance"]["capabilities"]


def test_an_extraction_written_before_the_count_existed_still_says_not_collected() -> None:
    adapter = ManagedAccessAdapter()
    contribution = adapter.normalize(adapter.result_from_extraction("SYN", _extraction([
        {"name": "Items", "connect": "", "fields": [], "indexes": []}])))
    assert contribution["databases"]["row_counts"] == []
    assert "row_count_inventory" not in contribution["provenance"]["capabilities"]


def test_nothing_counted_does_not_report_the_class() -> None:
    adapter = ManagedAccessAdapter()
    contribution = adapter.normalize(adapter.result_from_extraction("SYN", _extraction([
        {"name": "Items", "connect": "", "fields": [], "indexes": [], "rows": None,
         "rows_counted": False, "rows_reason": "permission denied"}])))
    assert "row_count_inventory" not in contribution["provenance"]["capabilities"]
    assert contribution["databases"]["row_counts"][0]["reason"] == "permission denied"


def test_the_extractor_counts_local_tables_and_not_linked_ones() -> None:
    script = (PACKAGE / "scripts" / "extract_access.ps1").read_text(encoding="utf-8")
    assert "SELECT Count(*) AS n FROM" in script
    assert "rows_counted = $rowsCounted" in script
    assert "if ($linked)" in script


# --- 7. the Romaji alias ---------------------------------------------------------------------


@pytest.mark.parametrize("name", [
    "phase1-data-understanding", "phase2-screen-analysis", "phase3-logic-processing",
    "phase4-workflow-reconstruction", "phase5-document-integration",
])
def test_no_template_requires_a_romaji_alias_nothing_generates(name: str) -> None:
    text = (PACKAGE / "templates" / f"{name}.md").read_text(encoding="utf-8")
    assert "Romaji alias (optional)" in text
    assert "| Romaji alias |" not in text
