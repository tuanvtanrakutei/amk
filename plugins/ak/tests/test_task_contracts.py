"""Contracts between task envelopes, role write scopes, and handoff validation.

Both defects covered here were found by actually executing a wave rather than by
reading the code: the kit asked a role for output its own write scope forbade, and
rejected a role for honestly reporting the inputs the kit itself handed it.
"""

from __future__ import annotations

import json
from pathlib import Path

import create_tasks
from validate_handoffs import validate_run_handoffs


# roles.json grants evidence/fragments only to the roles that produce phase evidence,
# and conflicts only to the two document roles. Every role was nonetheless told to
# return "evidence, gaps, conflicts, and artifacts", so a preparation role following
# its own instruction wrote outside its scope and validate_handoffs rejected it. The
# role could satisfy its instruction or its scope, never both.
def test_evidence_producing_role_is_asked_for_evidence() -> None:
    sentence = create_tasks._handoff_instruction(["work/sql_data", "evidence/fragments", "handoffs"])
    assert sentence == "Return a schema-valid handoff with evidence, gaps, and artifacts."


def test_conflict_writing_role_is_asked_for_conflicts() -> None:
    sentence = create_tasks._handoff_instruction(
        ["work/document_integration", "evidence/fragments", "conflicts", "handoffs"]
    )
    assert sentence == "Return a schema-valid handoff with evidence, gaps, conflicts, and artifacts."


def test_preparation_role_is_not_asked_for_evidence_it_cannot_write() -> None:
    sentence = create_tasks._handoff_instruction(["work/source_inventory", "handoffs"])
    assert "with gaps and artifacts." in sentence
    assert "evidence_ids empty" in sentence
    # The awkward two-item Oxford comma ("gaps, and artifacts") is not acceptable prose
    # in an instruction an agent is asked to follow literally.
    assert "gaps, and artifacts" not in sentence


def test_every_shipped_role_gets_an_instruction_matching_its_scope() -> None:
    """No role may be asked for output its own allowed_writes forbids."""
    package = Path(create_tasks.__file__).resolve().parent.parent
    data = json.loads((package / "orchestration" / "roles.json").read_text(encoding="utf-8"))
    roles = data["roles"] if isinstance(data, dict) and "roles" in data else data
    entries = roles.items() if isinstance(roles, dict) else ((r["id"], r) for r in roles)
    for role_id, role in entries:
        writes = role.get("allowed_writes") or []
        sentence = create_tasks._handoff_instruction(writes)
        if "evidence/fragments" not in writes:
            assert "with evidence" not in sentence, role_id
        if "conflicts" not in writes:
            assert "conflicts" not in sentence, role_id


# --- source_files_read vs the task's own input_paths -------------------------------

_TASK = "SYN-WAVE0_INVENTORY-SOURCE_INVENTORY"


def _write_run(tmp_path: Path, source_files_read: list[str]) -> Path:
    run = tmp_path / "run"
    (run / "tasks").mkdir(parents=True)
    (run / "handoffs").mkdir()
    (run / "work" / "source_inventory").mkdir(parents=True)
    (run / "work" / "source_inventory" / "inventory-analysis.json").write_text("{}", encoding="utf-8")
    (run / "run-state.json").write_text(json.dumps({
        "run_id": "SYN-RUN", "package_version": "2.8.0", "app_id": "SYN",
        "manifest_path": "manifest.lock.yaml", "manifest_sha256": "a" * 64,
        "runtime": "generic", "max_parallel": 1, "status": "RUNNING",
        "current_wave": "wave0_inventory", "wave_status": {"wave0_inventory": "RUNNING"},
        "phase_gates": {f"phase{n}": "PENDING" for n in range(1, 7)},
        "created_at": "2026-08-10T00:00:00Z", "updated_at": "2026-08-10T00:00:00Z",
    }), encoding="utf-8")
    (run / "source-inventory.json").write_text(json.dumps({
        "app_id": "SYN", "generated_at": "2026-08-10T00:00:00Z",
        "policy": {"ignore_file": ".investigationignore", "source_roots": [],
                   "include_patterns": [], "ignore_patterns": []},
        "files": [], "ignored": [],
    }), encoding="utf-8")
    (run / "tasks" / f"{_TASK}.json").write_text(json.dumps({
        "task_id": _TASK, "run_id": "SYN-RUN", "app_id": "SYN",
        "wave_id": "wave0_inventory", "role": "source_inventory",
        "phase_targets": [], "module_targets": [], "module_order": [], "dependencies": [],
        # Exactly what create_tasks.py hands this role: run control files, which the
        # immutable inventory - app sources only - can never contain.
        "input_paths": ["manifest.lock.yaml", "source-inventory.json"],
        "write_paths": ["work/source_inventory", "handoffs"],
        "evidence_namespace": "SYN-P0-SOURCE_INVENTORY",
        "instructions": ["x"], "status": "PENDING", "attempt": 0, "max_attempts": 2,
        "token_budget": None, "created_at": "2026-08-10T00:00:00Z",
    }), encoding="utf-8")
    (run / "handoffs" / f"{_TASK}.json").write_text(json.dumps({
        "task_id": _TASK, "run_id": "SYN-RUN", "app_id": "SYN", "role": "source_inventory",
        "agent_runtime": "generic", "agent_id": None, "status": "COMPLETED",
        "summary": "Inventoried the workspace.",
        "artifacts": ["work/source_inventory/inventory-analysis.json"],
        "evidence_ids": [], "gaps": [], "conflict_ids": [],
        "source_files_read": source_files_read,
        "completed_at": "2026-08-10T00:00:00Z",
    }), encoding="utf-8")
    return run


# The role read exactly the two input_paths the kit issued it. Validated against the
# immutable inventory alone, that honest report failed: the inventory holds app sources,
# never run control files. The role could pass only by under-reporting what it read.
def test_declared_input_paths_are_accepted_as_sources_read(tmp_path: Path) -> None:
    run = _write_run(tmp_path, ["manifest.lock.yaml", "source-inventory.json"])
    errors, checked, _ = validate_run_handoffs(run, wave="wave0_inventory", require_complete=True)
    assert errors == []
    assert checked == 1


# The relaxation is scoped to that task's own declared inputs and nothing wider: an
# arbitrary path still has to be in the inventory.
def test_undeclared_path_absent_from_inventory_is_still_rejected(tmp_path: Path) -> None:
    run = _write_run(tmp_path, ["manifest.lock.yaml", "sources/not-inventoried.sql"])
    errors, _, _ = validate_run_handoffs(run, wave="wave0_inventory", require_complete=True)
    assert any("absent from immutable inventory: sources/not-inventoried.sql" in e for e in errors)
    assert not any("manifest.lock.yaml" in e for e in errors)


# --- V2.2 manifests must reach the evidence roles ----------------------------------

_DEFAULTS = {
    "vba": ["../../sources/vba"], "sql": ["../../sources/sql"],
    "documents": ["../../sources/documents"], "japanese_documents": ["../../shared-docs"],
}


# manifest_source_inputs read only the V2.1 `sources.*` keys, so on a V2.2 manifest -
# the only shape acquisition accepts - every bucket came back empty and each evidence
# role was handed no source path at all. sql_data was left pointing only at
# extracted/access, a directory init creates and nothing ever writes.
def test_v22_export_package_feeds_both_vba_and_sql() -> None:
    data = {"version": "2.2", "artifacts": [
        {"id": "FE", "kind": "source_export", "format": "directory",
         "source_ref": {"type": "local_path", "value": "sources/A99_FRONTEND"}},
    ]}
    buckets = create_tasks._v22_source_inputs(data, _DEFAULTS)
    assert buckets["vba"] == ["../../sources/A99_FRONTEND"]
    assert buckets["sql"] == ["../../sources/A99_FRONTEND"]


def test_v22_document_artifact_reaches_the_document_bucket() -> None:
    data = {"version": "2.2", "artifacts": [
        {"id": "DOC", "kind": "document", "format": "xlsx",
         "source_ref": {"type": "local_path", "value": "sources/documents/一覧.xlsx"}},
    ]}
    assert create_tasks._v22_source_inputs(data, _DEFAULTS)["documents"] == ["../../sources/documents"]


# `init --source` declares one artifact per exported object, so a real application yields
# dozens. Listing each would bury the role's guidance under a path list it cannot use.
def test_per_file_artifacts_collapse_to_their_directory() -> None:
    data = {"version": "2.2", "artifacts": [
        {"id": f"Q{n}", "kind": "source_export", "format": "access_sql",
         "source_ref": {"type": "local_path", "value": f"sources/queries/q{n}.sql"}}
        for n in range(40)
    ]}
    assert create_tasks._v22_source_inputs(data, _DEFAULTS)["sql"] == ["../../sources/queries"]


def test_empty_bucket_falls_back_to_the_conventional_path() -> None:
    data = {"version": "2.2", "artifacts": [
        {"id": "SHOT", "kind": "screenshot", "format": "png",
         "source_ref": {"type": "local_path", "value": "sources/screenshots/a.png"}},
    ]}
    buckets = create_tasks._v22_source_inputs(data, _DEFAULTS)
    assert buckets["sql"] == ["../../sources/sql"]
    assert buckets["documents"] == ["../../sources/documents"]


# Acquisition writes receipts under acquired/staging and the bundle under
# acquired/bundle-<id>; nothing writes extracted/access.
def test_every_extraction_consuming_role_can_see_the_acquisition_output() -> None:
    for role in ("access_extractor", "module_decomposer", "sql_data", "vba_ui", "file_interfaces"):
        assert create_tasks.ACQUISITION_INPUT in create_tasks.ROLE_INPUTS[role], role


# --- the component index must see the real acquisition output ----------------------

import build_component_index  # noqa: E402


def _staging_index(app: Path, artifact: str, session: str, components: list[dict]) -> None:
    path = app / "acquired" / "staging" / artifact / session / "component-index.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "schema_version": "2.1", "app_id": "SYN",
        "generated_at": "2026-08-10T00:00:00+00:00", "components": components,
    }), encoding="utf-8")


def _table(name: str, connect: str = "") -> dict:
    metadata = {"linked": bool(connect), "source_table_name": name}
    if connect:
        metadata["connect"] = connect
    return {
        "id": f"SYN:table:{name}", "kind": "table", "name": name, "container": "data",
        "module_hint": "data", "source_paths": ["schema/tables.json"], "depends_on": [],
        "metadata": metadata,
    }


def _app(tmp_path: Path) -> Path:
    app = tmp_path / "SYN"
    (app / "sources").mkdir(parents=True)
    (app / "manifest.yaml").write_text("version: '2.2'\napp:\n  id: SYN\n", encoding="utf-8")
    return app


# Acquisition writes the per-artifact index under acquired/staging; nothing ever writes
# extracted/access. Reading only the legacy root produced an index with zero table
# components on every real project, so module decomposition - and the leaf-first
# processing order the whole pipeline follows - was computed with no schema at all.
def test_index_reads_the_acquisition_staging_output(tmp_path: Path, monkeypatch) -> None:
    app = _app(tmp_path)
    _staging_index(app, "SYN_DB", "acq-01", [_table("受注データ")])
    monkeypatch.setattr("sys.argv", ["build_component_index", "--app-root", str(app)])
    build_component_index.main()
    index = json.loads((app / "extracted" / "component-index.json").read_text(encoding="utf-8"))
    kinds = [c["kind"] for c in index["components"]]
    assert kinds.count("table") == 1
    assert index["extraction_indexes"] == ["acquired/staging/SYN_DB/acq-01/component-index.json"]


# Acquisition ids are operator-chosen and need not sort chronologically. Selecting the
# last name alphabetically indexed an older extraction on a workspace holding both.
def test_newest_session_wins_over_alphabetical_order(tmp_path: Path, monkeypatch) -> None:
    app = _app(tmp_path)
    _staging_index(app, "SYN_DB", "acq-prov-02", [_table("STALE")])
    _staging_index(app, "SYN_DB", "acq-evid-01", [_table("CURRENT")])
    stale = app / "acquired/staging/SYN_DB/acq-prov-02/component-index.json"
    current = app / "acquired/staging/SYN_DB/acq-evid-01/component-index.json"
    import os
    os.utime(stale, (1_000_000, 1_000_000))
    os.utime(current, (2_000_000, 2_000_000))
    monkeypatch.setattr("sys.argv", ["build_component_index", "--app-root", str(app)])
    build_component_index.main()
    index = json.loads((app / "extracted" / "component-index.json").read_text(encoding="utf-8"))
    assert [c["name"] for c in index["components"]] == ["CURRENT"]


# The bundle builds its linked-table records from components, so a connect string that
# reaches only the tables array leaves every boundary record without a target.
def test_linked_table_connect_survives_into_the_index(tmp_path: Path, monkeypatch) -> None:
    app = _app(tmp_path)
    _staging_index(app, "SYN_DB", "acq-01", [_table("操作履歴", r";DATABASE=C:\example\share\data.mdb")])
    monkeypatch.setattr("sys.argv", ["build_component_index", "--app-root", str(app)])
    build_component_index.main()
    index = json.loads((app / "extracted" / "component-index.json").read_text(encoding="utf-8"))
    assert index["components"][0]["metadata"]["connect"] == r";DATABASE=C:\example\share\data.mdb"


# The extractor captures connect for every table; both Add-Component call sites - the
# readable path and the read-error path - must pass it on.
def test_extractor_passes_connect_on_both_component_paths() -> None:
    script = (Path(build_component_index.__file__).resolve().parent / "extract_access.ps1")
    calls = [
        line for line in script.read_text(encoding="utf-8").splitlines()
        if "Add-Component $components 'table'" in line
    ]
    assert len(calls) == 2
    for line in calls:
        assert "connect = $connect" in line
