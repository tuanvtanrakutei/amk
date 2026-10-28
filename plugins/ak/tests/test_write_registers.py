"""`$ak register`: one phase's findings written into the three machine registers (A124).

The easy path has one agent working phase by phase with no run-state, and nothing wrote the
evidence register, the identifier register or the traceability matrix: each phase began with a
throwaway script whose mechanism (hash, id prefix, file shape, append) was re-derived every time.
These tests hold the mechanism to what the readers of the registers accept, not to a private idea
of the shape: the files are read back by the schema, the conformance gate's own register checks,
the citation validator, the decision register and the queue validator.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "scripts"))
sys.path.insert(0, str(PACKAGE / "contracts"))

import decision_queue as dq  # noqa: E402
import decision_register as dr  # noqa: E402
import evidence_classes  # noqa: E402
import validate_phase_conformance as gate  # noqa: E402
import write_registers as writer  # noqa: E402

NOW = "2026-03-01T09:00:00+00:00"
LATER = "2026-03-02T10:30:00+00:00"
SOURCES = {
    "input/vba/Orders.bas": b"Sub Import()\nEnd Sub\n",
    "input/sql/schema.sql": b"CREATE TABLE T (A int);\n",
    "input/documents/spec.xlsx": b"PK\x03\x04 not a real workbook",
    "input/documents/guide.pdf": b"%PDF-1.4 not a real pdf",
    "input/documents/notes.txt": "受注の流れ\n".encode("utf-8"),
    "input/interviews/2026-01-05-owner.md": "# Interview\n".encode("utf-8"),
}


def workspace(root: Path, manifest: str = "version: '2.2'\napp:\n  id: A99\n  name_en: Sample\n") -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "manifest.yaml").write_text(manifest, encoding="utf-8")
    for rel, body in SOURCES.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
    return root


def evidence(ident: str, **over: Any) -> dict[str, Any]:
    item = {"id": ident, "task": "BOUNDARY", "statement": "The import empties the order table first.",
            "status": "EXTRACTED", "source_type": "CODE", "evidence_class": "CODE",
            "claim_kind": "BEHAVIOUR", "path": "input/vba/Orders.bas", "location": "line 2",
            "confidence": 1.0}
    item.update(over)
    return item


def phase1() -> dict[str, Any]:
    return {
        "phase": 1,
        "evidence": [
            evidence("CODE-001"),
            evidence("CODE-002", task="TABLES", source_type="CODE", path="input/sql/schema.sql",
                     evidence_class="CODE", claim_kind="STRUCTURE", status="INFERRED", confidence=0.8),
            evidence("DOC-001", task="RULES", source_type="DOCUMENT", path="input/documents/spec.xlsx",
                     evidence_class="DOCUMENT", claim_kind="MEANING", statement="受注は週二回。"),
            evidence("DOC-002", task="RULES", source_type="DOCUMENT", path="input/documents/guide.pdf",
                     evidence_class="DOCUMENT", claim_kind="USAGE"),
            evidence("DOC-003", task="RULES", source_type="DOCUMENT", path="input/documents/notes.txt",
                     evidence_class="DOCUMENT", claim_kind="MEANING", language="EN"),
            evidence("INT-001", task="MEANING", source_type="INTERVIEW",
                     path="input/interviews/2026-01-05-owner.md", evidence_class="INTERVIEW",
                     claim_kind="MEANING", attribution={"person": "A. Owner", "role": "owner",
                                                        "recorded_on": "2026-01-05"}),
        ],
        "identifiers": [
            {"id": "OB-01", "title": "One batch at a time.", "evidence": ["CODE-001", "CODE-002"]},
            {"id": "OB-02", "title": "Empty rows are dropped.", "evidence": ["CODE-001"]},
            {"id": "RD-01", "title": "The master is out of date.", "evidence": ["DOC-001"],
             "severity": "HIGH", "resolved_by": "INT-001",
             "needs": {"kind": "DISPOSITION", "party": "decider", "blocks": [], "class": "data",
                       "default": "mitigation"}},
            {"id": "UK-D01", "title": "Who owns the master?"},
            {"id": "AS-01", "title": "The master is current.", "if_wrong": "OB-01 changes."},
            {"id": "Q1", "title": "Can you supply the master?"},
        ],
        "matrix": [
            {"workflow": "WF-001", "step": 1, "user_action": "Press import", "screen": "Menu",
             "vba_event": "cmdImport_Click", "processing": "empty then import", "data_target": "Orders",
             "output": "a new batch", "evidence": ["CODE-001"]},
            {"workflow": "WF-001", "step": 2, "user_action": "Open the list", "screen": "List",
             "evidence": ["CODE-002", "DOC-001"]},
        ],
    }


def phase2() -> dict[str, Any]:
    return {
        "phase": 2,
        "evidence": [evidence("UI-001", task="SCREEN", source_type="VBA", evidence_class="UI_DEFINITION",
                              claim_kind="STRUCTURE", location="form Menu")],
        "identifiers": [
            {"id": "F-001", "title": "Menu", "evidence": ["UI-001", "A99-P1-CODE-001"]},
            {"id": "RA-01", "title": "No validation.", "evidence": ["UI-001"], "severity": "MEDIUM"},
        ],
        "matrix": [{"workflow": "WF-002", "step": 1, "evidence": ["UI-001", "A99-P1-CODE-001"]}],
    }


def write_findings(root: Path, body: dict[str, Any], name: str = "findings.json") -> Path:
    path = root.parent / f"{root.name}-{name}"
    path.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def register(root: Path, body: dict[str, Any] | Path, *flags: str, now: str | None = NOW,
             capsys: pytest.CaptureFixture[str] | None = None) -> tuple[int, str, str]:
    path = body if isinstance(body, Path) else write_findings(root, body)
    argv = ["--app-root", str(root), "--findings", str(path), *flags]
    if now:
        argv += ["--now", now]
    code = writer.main(argv)
    captured = capsys.readouterr() if capsys else None
    return code, captured.out if captured else "", captured.err if captured else ""


def files(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in sorted((root / "output").rglob("*")) if p.is_file()}


def evidence_register(root: Path) -> dict[str, Any]:
    return json.loads((root / "output/registers/A99_Evidence.json").read_text(encoding="utf-8"))


def identifier_register(root: Path) -> dict[str, Any]:
    return json.loads((root / "output/registers/A99_Identifiers.json").read_text(encoding="utf-8"))


def matrix_rows(root: Path) -> list[dict[str, str]]:
    with open(root / "output/A99_TraceabilityMatrix.csv", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return workspace(tmp_path / "app")


# --- what is written ---------------------------------------------------------------------------

def test_phase_one_writes_the_three_registers_and_an_empty_errata(root, capsys) -> None:
    code, out, _ = register(root, phase1(), capsys=capsys)
    assert code == 0, out
    assert sorted(files(root)) == [
        "output/A99_TraceabilityMatrix.csv", "output/registers/A99_Errata.json",
        "output/registers/A99_Evidence.json", "output/registers/A99_Identifiers.json"]
    assert json.loads((root / "output/registers/A99_Errata.json").read_text(encoding="utf-8"))["entries"] == []
    assert "evidence: 6 added, 0 replaced, 0 unchanged" in out
    assert "identifiers: 6 added" in out and "matrix: 2 added" in out


def test_an_evidence_item_carries_everything_the_schema_asks(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    items = {i["id"]: i for i in evidence_register(root)["items"]}
    assert list(items) == ["A99-P1-CODE-001", "A99-P1-CODE-002", "A99-P1-DOC-001", "A99-P1-DOC-002",
                           "A99-P1-DOC-003", "A99-P1-INT-001"]
    first = items["A99-P1-CODE-001"]
    assert first == {
        "agent_id": None, "agent_runtime": "claude", "app_id": "A99", "claim_kind": "BEHAVIOUR",
        "confidence": 1.0, "created_at": NOW, "evidence_class": "CODE",
        "id": "A99-P1-CODE-001", "notes": "", "phase": 1, "related_nodes": [], "role": "data_analyst",
        "run_id": "A99-P1", "source_language": "EN", "source_location": "line 2",
        "source_path": "input/vba/Orders.bas",
        "source_sha256": hashlib.sha256(SOURCES["input/vba/Orders.bas"]).hexdigest(),
        "source_type": "VBA", "statement": "The import empties the order table first.",
        "status": "EXTRACTED", "task_id": "A99-P1-BOUNDARY"}
    # CODE is VBA, or SQL for a .sql file; DOCUMENT follows the extension.
    assert [items[k]["source_type"] for k in items] == ["VBA", "SQL", "XLSX", "PDF", "TXT", "INTERVIEW"]
    # The language defaults to JA for the document and interview classes, EN otherwise, and is overridable.
    assert [items[k]["source_language"] for k in items] == ["EN", "EN", "JA", "JA", "EN", "JA"]
    assert items["A99-P1-INT-001"]["attribution"] == {"person": "A. Owner", "role": "owner",
                                                      "recorded_on": "2026-01-05"}
    assert evidence_register(root)["app_id"] == "A99" and evidence_register(root)["generated_at"] == NOW


def test_japanese_text_is_written_as_it_is_with_lf_and_a_final_newline(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    for name, body in files(root).items():
        assert b"\r" not in body, name
        assert body.endswith(b"\n"), name
    text = (root / "output/registers/A99_Evidence.json").read_text(encoding="utf-8")
    assert "受注は週二回。" in text and "\\u" not in text


def test_the_identifier_register_has_the_shape_the_decision_register_reads(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    reg = identifier_register(root)
    assert (reg["app_id"], reg["run_id"], reg["generated_at"]) == ("A99", "A99-P1", NOW)
    by_id = {e["id"]: e for e in reg["entries"]}
    assert [e["namespace"] for e in reg["entries"]] == ["OB-", "OB-", "RD-", "UK-", "AS-", "Q"]
    assert by_id["OB-01"] == {"created_at": NOW, "evidence_ids": ["A99-P1-CODE-001", "A99-P1-CODE-002"],
                              "id": "OB-01", "namespace": "OB-", "phase": 1,
                              "title": "One batch at a time."}
    risk = by_id["RD-01"]
    assert risk["severity"] == "HIGH" and risk["resolved_by"] == "A99-P1-INT-001"
    assert risk["needs"]["kind"] == "DISPOSITION"
    assert "evidence_ids" not in by_id["UK-D01"] and by_id["AS-01"]["if_wrong"] == "OB-01 changes."


def test_the_matrix_has_the_columns_of_the_template_and_full_evidence_ids(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    text = (root / "output/A99_TraceabilityMatrix.csv").read_text(encoding="utf-8")
    template = (PACKAGE / "templates" / "traceability-matrix.csv").read_text(encoding="utf-8")
    assert text.splitlines()[0] == template.splitlines()[0]
    rows = matrix_rows(root)
    assert rows[0] == {
        "run_id": "A99-P1", "app_id": "A99", "task_id": "A99-P1-WORKFLOW", "workflow_id": "WF-001",
        "step": "1", "user_action": "Press import", "screen": "Menu", "vba_event": "cmdImport_Click",
        "processing": "empty then import", "data_target": "Orders", "output": "a new batch",
        "evidence_ids": "A99-P1-CODE-001"}
    assert rows[1]["evidence_ids"] == "A99-P1-CODE-002;A99-P1-DOC-001"
    assert rows[1]["vba_event"] == "" and rows[1]["output"] == ""


# --- what the readers accept -------------------------------------------------------------------

def test_the_readers_of_the_registers_accept_what_was_written(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    register(root, phase2(), capsys=capsys)
    out = root / "output"
    assert gate._schema_errors(out) == []
    assert gate._class_kind_violations(out) == []
    registers = gate.load_registers(out)
    assert registers["evidence_total"] == 7 and registers["evidence_unclassified"] == 0
    assert {"OB-01", "RA-01", "Q1"} <= registers["identifier_ids"]
    assert dr.register_path(out).name == "A99_Identifiers.json"
    index = dr.evidence_index(out)
    assert index is not None and "A99-P2-UI-001" in index
    entries = dr.read_identifiers(dr.register_path(out))["entries"]
    assert [e["id"] for e in entries if e["namespace"] in ("OB-", "F-")] == ["OB-01", "OB-02", "F-001"]
    assert dq.validate_register([e for e in entries if e["namespace"] in ("OB-", "F-")], None) == []
    assert evidence_classes.trace_matrix_rows(root) == 1  # only the first row names a target and an output
    cited = subprocess.run(
        [sys.executable, str(PACKAGE / "scripts" / "validate_evidence_citations.py"), "--outputs",
         str(out), "--json"], capture_output=True, text=True, encoding="utf-8")
    report = json.loads(cited.stdout)
    assert cited.returncode == 0 and report["status"] == "PASS", cited.stdout
    assert report["dangling"] == {} and report["unresolvable_sources"] == {} and report["duplicate_ids"] == []
    assert report["items"] == 7 and report["matrix"] == "A99_TraceabilityMatrix.csv"


def test_the_written_registers_validate_against_the_schemas(root, capsys) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    register(root, phase1(), capsys=capsys)
    schema = json.loads((PACKAGE / "schemas" / "evidence.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(evidence_register(root))
    row_schema = json.loads((PACKAGE / "schemas" / "traceability-row.schema.json").read_text(encoding="utf-8"))
    for row in matrix_rows(root):
        jsonschema.Draft202012Validator(row_schema).validate(
            {**row, "step": int(row["step"]), "evidence_ids": row["evidence_ids"].split(";")})


# --- merging -----------------------------------------------------------------------------------

def test_phase_two_appends_to_phase_one_and_keeps_its_order(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    before = files(root)
    code, out, _ = register(root, phase2(), now=LATER, capsys=capsys)
    assert code == 0, out
    ids = [i["id"] for i in evidence_register(root)["items"]]
    assert ids[:6] == [f"A99-P1-{s}" for s in ("CODE-001", "CODE-002", "DOC-001", "DOC-002", "DOC-003", "INT-001")]
    assert ids[6:] == ["A99-P2-UI-001"]
    entries = identifier_register(root)["entries"]
    assert [e["id"] for e in entries][-2:] == ["F-001", "RA-01"]
    assert entries[-2]["evidence_ids"] == ["A99-P2-UI-001", "A99-P1-CODE-001"]
    assert entries[-2]["phase"] == 2 and entries[-2]["created_at"] == LATER
    # Items of phase 1 are untouched, including their created_at; the register's own run id stays.
    assert evidence_register(root)["items"][0]["created_at"] == NOW
    assert identifier_register(root)["run_id"] == "A99-P1"
    assert evidence_register(root)["generated_at"] == LATER
    assert [r["workflow_id"] for r in matrix_rows(root)] == ["WF-001", "WF-001", "WF-002"]
    assert matrix_rows(root)[2]["run_id"] == "A99-P2"
    assert evidence_register(root)["items"][-1]["role"] == "ui_analyst"
    old = json.loads(before["output/registers/A99_Evidence.json"])
    assert evidence_register(root)["items"][:6] == old["items"]


def test_a_rerun_changes_nothing_and_keeps_the_bytes(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    before = files(root)
    code, out, _ = register(root, phase1(), now=LATER, capsys=capsys)
    assert code == 0
    assert files(root) == before
    assert "evidence: 0 added, 0 replaced, 6 unchanged" in out
    assert "nothing to write" in out
    assert not (root / ".ak" / "backups").exists()


def test_a_changed_item_is_a_finding_and_nothing_is_written(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    before = files(root)
    changed = phase1()
    changed["evidence"][0]["statement"] = "The import keeps the order table."
    changed["evidence"].append(evidence("CODE-009"))
    code, out, _ = register(root, changed, now=LATER, capsys=capsys)
    assert code == 1
    assert ":evidence[0] CODE-001: already registered with different content (differs in: statement)" in out
    assert "statement" in out and "--replace" in out
    assert files(root) == before


def test_a_changed_identifier_or_row_names_its_position_in_the_findings(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    changed = phase1()
    changed["identifiers"][1]["title"] = "Other."
    changed["matrix"][1]["screen"] = "Elsewhere"
    code, out, _ = register(root, changed, now=LATER, capsys=capsys)
    assert code == 1
    assert ":identifiers[1] OB-02: already registered with different content (differs in: title)" in out
    assert ":matrix[1] WF-001: already registered with different content (differs in: screen)" in out


def test_replace_replaces_the_item_keeps_its_created_at_and_lists_it(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    changed = phase1()
    changed["evidence"][0]["statement"] = "The import keeps the order table."
    changed["evidence"].append(evidence("CODE-009", task="MORE"))
    changed["identifiers"][0]["title"] = "Two batches."
    changed["matrix"][0]["processing"] = "keep then import"
    code, out, _ = register(root, changed, "--replace", now=LATER, capsys=capsys)
    assert code == 0, out
    items = {i["id"]: i for i in evidence_register(root)["items"]}
    assert items["A99-P1-CODE-001"]["statement"] == "The import keeps the order table."
    assert items["A99-P1-CODE-001"]["created_at"] == NOW
    assert items["A99-P1-CODE-009"]["created_at"] == LATER
    assert list(items)[0] == "A99-P1-CODE-001" and list(items)[-1] == "A99-P1-CODE-009"
    assert identifier_register(root)["entries"][0]["title"] == "Two batches."
    assert identifier_register(root)["entries"][0]["created_at"] == NOW
    assert matrix_rows(root)[0]["processing"] == "keep then import"
    assert "replaced evidence A99-P1-CODE-001" in out
    assert "replaced identifiers OB-01" in out and "replaced matrix WF-001 step 1" in out
    assert "evidence: 1 added, 1 replaced, 5 unchanged" in out
    # The file a replacement overwrote is kept.
    assert list((root / ".ak" / "backups").glob("A99_Evidence.*.json"))


def test_a_changed_source_file_is_a_changed_item(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    (root / "input/vba/Orders.bas").write_bytes(b"Sub Import()\n  ' edited\nEnd Sub\n")
    code, out, _ = register(root, phase1(), now=LATER, capsys=capsys)
    assert code == 1 and "source_sha256" in out


def test_registers_found_at_the_top_of_output_are_appended_to_there(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    registers = root / "output" / "registers"
    for path in registers.glob("*.json"):
        path.replace(root / "output" / path.name)
    registers.rmdir()
    code, out, _ = register(root, phase2(), now=LATER, capsys=capsys)
    assert code == 0, out
    assert not registers.exists()
    assert len(json.loads((root / "output/A99_Evidence.json").read_text(encoding="utf-8"))["items"]) == 7


def test_a_phase_with_only_identifiers_can_cite_earlier_evidence(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    findings = {"phase": 3, "identifiers": [{"id": "BR-ORD-02", "title": "Again.", "evidence": ["A99-P1-CODE-002"]}]}
    code, out, _ = register(root, findings, now=LATER, capsys=capsys)
    assert code == 0, out
    assert "evidence: 0 added" in out
    assert identifier_register(root)["entries"][-1]["evidence_ids"] == ["A99-P1-CODE-002"]


def test_role_and_run_id_can_be_set_and_default_by_phase(root, capsys) -> None:
    findings = {"phase": 5, "run_id": "A99-RUN", "role": "reviewer", "evidence": [evidence("CODE-001")]}
    register(root, findings, capsys=capsys)
    item = evidence_register(root)["items"][0]
    assert (item["run_id"], item["role"], item["task_id"]) == ("A99-RUN", "reviewer", "A99-RUN-BOUNDARY")
    for phase, role in ((1, "data_analyst"), (2, "ui_analyst"), (3, "logic_analyst"),
                        (4, "workflow_analyst"), (5, "document_analyst")):
        assert writer.ROLE_BY_PHASE[phase] == role


# --- the checks --------------------------------------------------------------------------------

def mutate(body: dict[str, Any], where: str, change) -> dict[str, Any]:
    body = copy.deepcopy(body)
    change(body[where][0] if where != "top" else body)
    return body


CASES: list[tuple[str, Any, str]] = [
    ("bad status", lambda b: mutate(b, "evidence", lambda i: i.update(status="GUESSED")), "evidence[0] CODE-001: schema"),
    ("extracted below 1", lambda b: mutate(b, "evidence", lambda i: i.update(confidence=0.5)), "evidence[0] CODE-001: schema"),
    ("unknown source type", lambda b: mutate(b, "evidence", lambda i: i.update(source_type="WIKI")), "evidence[0] CODE-001: schema"),
    ("class cannot carry the claim", lambda b: mutate(b, "evidence", lambda i: i.update(evidence_class="SCHEMA", claim_kind="MEANING")), "cannot carry a MEANING claim"),
    ("missing statement", lambda b: mutate(b, "evidence", lambda i: i.pop("statement")), "missing `statement`"),
    ("unknown evidence key", lambda b: mutate(b, "evidence", lambda i: i.update(source="x")), "unknown key `source`"),
    ("path missing", lambda b: mutate(b, "evidence", lambda i: i.update(path="input/vba/Gone.bas")), "is not a file under the app root"),
    ("path is a folder", lambda b: mutate(b, "evidence", lambda i: i.update(path="input/vba")), "is not a file under the app root"),
    ("path outside", lambda b: mutate(b, "evidence", lambda i: i.update(path="../outside.bas")), "outside the app root"),
    ("bad bare id", lambda b: mutate(b, "evidence", lambda i: i.update(id="code-1")), "is not like CODE-001"),
    ("interview without attribution", lambda b: mutate(b, "evidence", lambda i: i.update(evidence_class="INTERVIEW", claim_kind="MEANING", source_type="INTERVIEW")), "needs `attribution`"),
    ("attribution without a date", lambda b: mutate(b, "evidence", lambda i: i.update(attribution={"person": "X", "recorded_on": "soon"})), "recorded_on"),
    ("identifier prefix is no namespace", lambda b: mutate(b, "identifiers", lambda i: i.update(id="ZZ-01")), "no namespace"),
    ("identifier malformed", lambda b: mutate(b, "identifiers", lambda i: i.update(id="OB-1")), "does not match the OB pattern"),
    ("identifier evidence unresolved", lambda b: mutate(b, "identifiers", lambda i: i.update(evidence=["CODE-404"])), "resolves to no item"),
    ("another phase given bare", lambda b: mutate(b, "identifiers", lambda i: i.update(evidence=["A99-P2-CODE-001"])), "resolves to no item"),
    ("another app's evidence", lambda b: mutate(b, "identifiers", lambda i: i.update(evidence=["A98-P1-CODE-001"])), "resolves to no item"),
    ("resolved_by unresolved", lambda b: mutate(b, "identifiers", lambda i: i.update(resolved_by="A99-P5-CODE-001")), "resolved_by"),
    ("identifier without evidence", lambda b: mutate(b, "identifiers", lambda i: i.update(evidence=[])), "at least one evidence item"),
    ("risk without severity", lambda b: b["identifiers"].__setitem__(2, {k: v for k, v in b["identifiers"][2].items() if k != "severity"}) or b, "carries a severity"),
    ("severity outside the set", lambda b: mutate(b, "identifiers", lambda i: i.update(severity="URGENT")), "severity 'URGENT'"),
    ("namespace owned by another phase", lambda b: b["identifiers"].__setitem__(3, {"id": "RS-01", "title": "x", "evidence": ["CODE-001"], "severity": "LOW"}) or b, "allocated by phase5"),
    ("errata belong elsewhere", lambda b: mutate(b, "identifiers", lambda i: i.update(id="E-01")), "errata register"),
    ("needs block malformed", lambda b: b["identifiers"].__setitem__(2, {**b["identifiers"][2], "needs": {"kind": "WHIM", "party": "x", "blocks": []}}) or b, "needs: kind"),
    ("identifier without a title", lambda b: mutate(b, "identifiers", lambda i: i.pop("title")), "missing `title`"),
    ("matrix workflow malformed", lambda b: mutate(b, "matrix", lambda r: r.update(workflow="WF-1")), "is not WF-nnn"),
    ("matrix step zero", lambda b: mutate(b, "matrix", lambda r: r.update(step=0)), "whole number from 1"),
    ("matrix evidence unresolved", lambda b: mutate(b, "matrix", lambda r: r.update(evidence=["CODE-404"])), "resolves to no item"),
    ("matrix evidence empty", lambda b: mutate(b, "matrix", lambda r: r.update(evidence=[])), "at least one evidence id"),
    ("duplicate evidence id", lambda b: b["evidence"].append(evidence("CODE-001", statement="again")) or b, "duplicate id in the findings file"),
    ("duplicate identifier id", lambda b: b["identifiers"].append({"id": "OB-01", "title": "again", "evidence": ["CODE-001"]}) or b, "duplicate id in the findings file"),
    ("duplicate matrix row", lambda b: b["matrix"].append(dict(b["matrix"][0])) or b, "duplicate row"),
    ("phase zero", lambda b: b.update(phase=0) or b, ":phase"),
    ("phase six", lambda b: b.update(phase=6) or b, ":phase"),
    ("phase a string", lambda b: b.update(phase="1") or b, ":phase"),
    ("no phase", lambda b: b.pop("phase") and b, ":phase"),
    ("unknown top-level key", lambda b: b.update(evidance=[]) or b, "unknown key `evidance`"),
    ("a list that is not a list", lambda b: b.update(evidence={"id": "x"}) or b, ":evidence: `evidence` is a list"),
]


@pytest.mark.parametrize("label,change,message", CASES, ids=[c[0] for c in CASES])
def test_every_check_stops_the_write(root, capsys, label, change, message) -> None:
    body = change(phase1())
    code, out, err = register(root, body, capsys=capsys)
    assert code == 1, (out, err)
    assert message in out, out
    assert "findings.json:" in out.splitlines()[0] or "-findings.json:" in out.splitlines()[0]
    assert not (root / "output").exists(), "a finding must leave nothing behind"
    assert "nothing was written" in out


def test_findings_name_the_list_the_position_and_the_id(root, capsys) -> None:
    body = phase1()
    body["evidence"][1]["path"] = "input/sql/Gone.sql"
    code, out, _ = register(root, body, capsys=capsys)
    assert code == 1
    assert out.splitlines()[0].endswith(
        ":evidence[1] CODE-002: path 'input/sql/Gone.sql' is not a file under the app root "
        "(pass --allow-missing-paths to cite it unhashed)")


def test_every_finding_is_listed_not_only_the_first(root, capsys) -> None:
    body = phase1()
    body["evidence"][0]["status"] = "GUESSED"
    body["evidence"][1]["path"] = "input/sql/Gone.sql"
    body["identifiers"][0]["evidence"] = ["CODE-404"]
    body["matrix"][0]["workflow"] = "WF-1"
    code, out, _ = register(root, body, capsys=capsys)
    assert code == 1
    assert out.count(":evidence[") == 2 and ":identifiers[0] OB-01" in out and ":matrix[0] WF-1" in out


def test_a_finding_in_one_list_stops_the_other_lists_being_written(root, capsys) -> None:
    body = phase1()
    body["matrix"][0]["workflow"] = "nope"
    code, _, _ = register(root, body, capsys=capsys)
    assert code == 1 and not (root / "output").exists()


def test_a_finding_leaves_earlier_phases_registers_as_they_were(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    before = files(root)
    body = phase2()
    body["identifiers"][0]["evidence"] = ["CODE-001"]  # bare: means this phase's CODE-001, which is absent
    code, _, _ = register(root, body, now=LATER, capsys=capsys)
    assert code == 1 and files(root) == before


def test_allow_missing_paths_cites_an_unhashed_item_and_lists_it(root, capsys) -> None:
    body = phase1()
    body["evidence"][0]["path"] = "input/vba/Gone.bas"
    body["evidence"][1]["path"] = ".ak/staging/forms"
    code, out, _ = register(root, body, "--allow-missing-paths", capsys=capsys)
    assert code == 0, out
    items = {i["id"]: i for i in evidence_register(root)["items"]}
    assert items["A99-P1-CODE-001"]["source_sha256"] is None
    assert items["A99-P1-CODE-001"]["source_path"] == "input/vba/Gone.bas"
    assert items["A99-P1-CODE-002"]["source_sha256"] is None
    assert items["A99-P1-DOC-001"]["source_sha256"] is not None
    assert "unhashed A99-P1-CODE-001" in out and "unhashed A99-P1-CODE-002" in out
    assert "unhashed A99-P1-DOC-001" not in out
    assert gate._schema_errors(root / "output") == []


def test_a_backslash_path_is_stored_with_forward_slashes_and_still_hashed(root, capsys) -> None:
    body = phase1()
    body["evidence"][0]["path"] = "input\\vba\\Orders.bas"
    code, out, _ = register(root, body, capsys=capsys)
    assert code == 0, out
    first = evidence_register(root)["items"][0]
    assert first["source_path"] == "input/vba/Orders.bas" and first["source_sha256"]


# --- dry run, json, determinism ----------------------------------------------------------------

def test_dry_run_checks_and_reports_but_writes_nothing(root, capsys) -> None:
    code, out, _ = register(root, phase1(), "--dry-run", capsys=capsys)
    assert code == 0
    assert "evidence: 6 added, 0 replaced, 0 unchanged" in out
    assert "would write" in out and "dry run: nothing was written" in out
    assert not (root / "output").exists() and not (root / ".ak").exists()


def test_dry_run_still_fails_on_a_finding(root, capsys) -> None:
    body = phase1()
    body["matrix"][0]["workflow"] = "x"
    code, out, _ = register(root, body, "--dry-run", capsys=capsys)
    assert code == 1 and "is not WF-nnn" in out


def test_dry_run_counts_against_what_is_already_registered(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    before = files(root)
    body = phase1()
    body["evidence"][0]["statement"] = "different"
    body["evidence"].append(evidence("CODE-010"))
    code, out, _ = register(root, body, "--dry-run", "--replace", capsys=capsys)
    assert code == 0
    assert "evidence: 1 added, 1 replaced, 5 unchanged" in out
    assert files(root) == before


def test_json_summary(root, capsys) -> None:
    code, out, err = register(root, phase1(), "--json", "--dry-run", capsys=capsys)
    assert code == 0 and err == ""
    summary = json.loads(out)
    assert summary["app_id"] == "A99" and summary["phase"] == 1 and summary["dry_run"] is True
    assert summary["registers"]["evidence"]["added"] == 6
    assert summary["registers"]["evidence"]["added_ids"][0] == "A99-P1-CODE-001"
    assert summary["registers"]["matrix"] == {"added": 2, "replaced": 0, "unchanged": 0,
                                              "added_ids": ["WF-001 step 1", "WF-001 step 2"],
                                              "replaced_ids": []}
    assert summary["findings"] == [] and summary["unhashed"] == []
    assert "output/registers/A99_Evidence.json" in summary["files"]


def test_json_summary_carries_the_findings_on_failure(root, capsys) -> None:
    body = phase1()
    body["evidence"][0]["status"] = "GUESSED"
    code, out, err = register(root, body, "--json", capsys=capsys)
    assert code == 1
    assert json.loads(out)["findings"] and "evidence[0] CODE-001" in err


def test_the_same_findings_and_now_give_the_same_bytes(tmp_path, capsys) -> None:
    first, second = workspace(tmp_path / "one"), workspace(tmp_path / "two")
    for target in (first, second):
        register(target, phase1(), capsys=capsys)
        register(target, phase2(), now=LATER, capsys=capsys)
    assert files(first) == files(second) and len(files(first)) == 4


# --- exit 2 ------------------------------------------------------------------------------------

def test_exit_two_for_input_the_command_cannot_run_on(tmp_path, root, capsys) -> None:
    good = write_findings(root, phase1())
    code, _, err = register(tmp_path / "missing", good, capsys=capsys)
    assert code == 2 and "no such directory" in err
    bare = tmp_path / "bare"
    bare.mkdir()
    code, _, err = register(bare, good, capsys=capsys)
    assert code == 2 and "manifest.yaml" in err
    code, _, err = register(root, tmp_path / "nothing.json", capsys=capsys)
    assert code == 2 and "cannot read the findings file" in err
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    code, _, err = register(root, broken, capsys=capsys)
    assert code == 2 and "cannot read the findings file" in err
    listy = tmp_path / "list.json"
    listy.write_text("[]", encoding="utf-8")
    code, _, err = register(root, listy, capsys=capsys)
    assert code == 2
    code, _, err = register(root, good, now="yesterday", capsys=capsys)
    assert code == 2 and "--now" in err
    assert not (root / "output").exists()


def test_an_unknown_app_id_is_exit_two_and_app_id_overrides_the_manifest(tmp_path, capsys) -> None:
    anon = workspace(tmp_path / "anon", manifest="version: '2.2'\napp:\n  name_en: Sample\n")
    code, _, err = register(anon, phase1(), capsys=capsys)
    assert code == 2 and "unknown app id" in err
    code, _, err = register(anon, phase1(), "--app-id", "not an id", capsys=capsys)
    assert code == 2 and "unknown app id" in err
    code, out, _ = register(anon, phase1(), "--app-id", "B07", capsys=capsys)
    assert code == 0, out
    assert (anon / "output/registers/B07_Evidence.json").is_file()
    assert evidence_register_of(anon, "B07")["items"][0]["id"] == "B07-P1-CODE-001"


def evidence_register_of(root: Path, app: str) -> dict[str, Any]:
    return json.loads((root / f"output/registers/{app}_Evidence.json").read_text(encoding="utf-8"))


def test_a_register_of_another_app_is_exit_two(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    path = root / "output/registers/A99_Evidence.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["app_id"] = "Z01"
    path.write_text(json.dumps(data), encoding="utf-8")
    code, _, err = register(root, phase2(), now=LATER, capsys=capsys)
    assert code == 2 and "belongs to 'Z01'" in err


def test_an_unreadable_register_is_exit_two_not_overwritten(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    path = root / "output/registers/A99_Identifiers.json"
    path.write_text("{truncated", encoding="utf-8")
    code, _, err = register(root, phase2(), now=LATER, capsys=capsys)
    assert code == 2 and "cannot read" in err
    assert path.read_text(encoding="utf-8") == "{truncated"


def test_a_matrix_with_other_columns_is_exit_two(root, capsys) -> None:
    register(root, phase1(), capsys=capsys)
    (root / "output/A99_TraceabilityMatrix.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    code, _, err = register(root, phase2(), now=LATER, capsys=capsys)
    assert code == 2 and "columns" in err


# --- the verb ----------------------------------------------------------------------------------

def test_the_register_verb_is_wired_into_ak(root) -> None:
    findings = write_findings(root, phase1())
    ak = PACKAGE / "scripts" / "ak.py"
    done = subprocess.run(
        [sys.executable, str(ak), "register", "--app-root", str(root), "--findings", str(findings),
         "--now", NOW, "--dry-run", "--json"], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stdout + done.stderr
    assert json.loads(done.stdout)["registers"]["evidence"]["added"] == 6
    assert not (root / "output").exists()
    done = subprocess.run(
        [sys.executable, str(ak), "register", "--app-root", str(root), "--findings", str(findings),
         "--now", NOW], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stdout + done.stderr
    assert (root / "output/registers/A99_Evidence.json").is_file()
    bad = write_findings(root, {"phase": 9}, "bad.json")
    done = subprocess.run(
        [sys.executable, str(ak), "register", "--app-root", str(root), "--findings", str(bad)],
        capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 1 and ":phase" in done.stdout


def test_the_verb_passes_every_flag_through() -> None:
    done = subprocess.run([sys.executable, str(PACKAGE / "scripts" / "ak.py"), "register", "--help"],
                          capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0
    for flag in ("--app-root", "--findings", "--app-id", "--replace", "--allow-missing-paths",
                 "--dry-run", "--now", "--json"):
        assert flag in done.stdout, flag


def test_the_matrix_round_trips_a_cell_with_a_comma_a_quote_and_a_newline(root, capsys) -> None:
    body = phase1()
    body["matrix"][0]["processing"] = 'empty, then "import"\nand log'
    register(root, body, capsys=capsys)
    assert matrix_rows(root)[0]["processing"] == 'empty, then "import"\nand log'
    raw = (root / "output/A99_TraceabilityMatrix.csv").read_bytes()
    assert b"\r" not in raw
    again, _, _ = register(root, body, now=LATER, capsys=capsys)
    assert again == 0 and (root / "output/A99_TraceabilityMatrix.csv").read_bytes() == raw
    assert list(csv.reader(io.StringIO(raw.decode("utf-8"), newline="")))[0][-1] == "evidence_ids"
