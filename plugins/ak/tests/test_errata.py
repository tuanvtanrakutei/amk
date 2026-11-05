"""errata.py: facts a screen run measured, agreed by the owner, applied to the extraction by a script (A139).

The failures it exists to prevent: a measured fact left in the screen's own documents so the next planner
reads the stale extraction, a row with no proof, an apply that edits a generated file or invents a field,
and an apply that half-writes a workspace.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "modernize" / "scripts"))

import errata as er  # noqa: E402
import owner_review as orv  # noqa: E402
from test_owner_review import KEY, SCREEN, answer, page_of, project, write  # noqa: E402

PHASE1 = "# X1 - Phase 1: Data\n\nIntro prose, kept.\n\n## Findings\n\nHand-written findings.\n\n## Evidence Register\n\nHand.\n"


def evidence_item(ident: str = "X1-P3-CODE-002", **over) -> dict:
    item = {
        "id": ident, "run_id": "R1", "app_id": "X1", "phase": 3, "role": "logic_analyst", "task_id": "R1-T1",
        "statement": "The record source is a UNION query.", "status": "EXTRACTED", "source_type": "SQL",
        "source_path": "queries/q.sql", "source_location": "line 1", "source_sha256": None,
        "source_language": "EN", "confidence": 1.0, "agent_runtime": "claude", "agent_id": None,
        "related_nodes": [], "notes": "", "created_at": "2026-11-01T00:00:00+00:00",
        "evidence_class": "CODE", "claim_kind": "STRUCTURE",
    }
    item.update(over)
    return item


def workspace(tmp_path: Path) -> Path:
    ak = tmp_path / "ak"
    (ak / "input").mkdir(parents=True)
    registers = ak / "output" / "registers"
    registers.mkdir(parents=True)
    (ak / "output" / "X1_Phase1_DataUnderstanding_EN.md").write_text(PHASE1, encoding="utf-8")
    (registers / "X1_Evidence.json").write_text(json.dumps(
        {"app_id": "X1", "generated_at": "2026-11-01T00:00:00+00:00", "items": [evidence_item("X1-P3-CODE-001")]},
        indent=1, sort_keys=True) + "\n", encoding="utf-8")
    (registers / "X1_Identifiers.json").write_text(json.dumps({"app_id": "X1", "entries": [
        {"id": "Q1", "namespace": "Q", "phase": 1, "title": "Is the sort applied?"},
        {"id": "Q2", "namespace": "Q", "phase": 1, "title": "Closed already", "resolved_by": "X1-P3-CODE-001"},
        {"id": "RD-01", "namespace": "RD-", "phase": 1, "title": "Keys are missing"},
    ]}, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return ak


def docs_of(tmp_path: Path) -> Path:
    docs = tmp_path / "repo" / "docs"
    docs.mkdir(parents=True)
    (tmp_path / "repo" / ".git").mkdir()
    (docs / "screens" / KEY / "evidence").mkdir(parents=True)
    (docs / "screens" / KEY / "evidence" / "sort.txt").write_text("measured", encoding="utf-8")
    return docs


def rec(docs: Path, ident: str = "ERR-1", patch: dict | None = None, **over) -> int:
    argv = ["record", "--docs", str(docs), "--id", ident, "--screen", over.get("screen", KEY),
            "--extraction-id", over.get("extraction_id", "Q1"), "--believed", "sorted by name",
            "--measured", "not sorted", "--evidence", over.get("evidence", f"screens/{KEY}/evidence/sort.txt")]
    if patch is not None:
        argv += ["--patch", json.dumps(patch)]
    return er.main(argv)


def rows(docs: Path) -> dict:
    return {r["id"]: r for r in json.loads((docs / "errata.json").read_text(encoding="utf-8"))["errata"]}


def accept(docs: Path, *ids: str) -> None:
    data = json.loads((docs / "errata.json").read_text(encoding="utf-8"))
    for r in data["errata"]:
        if r["id"] in ids:
            r.update({"state": "accepted", "decided_by": "Owner", "date": "2026-11-02"})
    (docs / "errata.json").write_text(er.dump(data), encoding="utf-8", newline="\n")


def register(ak: Path, name: str) -> dict:
    return json.loads(next((ak / "output" / "registers").glob(f"*_{name}.json")).read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def no_ak(monkeypatch):
    """The real rebuild is a subprocess; tests that want its codes say so."""
    calls: list[tuple[str, ...]] = []
    monkeypatch.setattr(er, "run_ak", lambda *w: calls.append(w) or 0)
    monkeypatch.delenv("AK_RUN_DIR", raising=False)
    return calls


# ------------------------------------------------------------------ record


def test_record_adds_a_proposed_row_with_the_names_owner_review_reads(tmp_path):
    docs = docs_of(tmp_path)
    assert rec(docs, patch={"kind": "question-close", "id": "Q1", "answer": "no", "evidence": ["X1-P3-CODE-001"]}) == 0

    row = rows(docs)["ERR-1"]
    assert row["state"] == "proposed" and row["screens"] == [KEY] and row["extraction_id"] == "Q1"
    assert row["evidence"] == [f"screens/{KEY}/evidence/sort.txt"] and row["patch"]["kind"] == "question-close"
    text = (docs / "errata.json").read_text(encoding="utf-8")
    assert "\r" not in text and text.endswith("}\n") and json.loads(text)["version"] == 1


def test_record_refuses_a_duplicate_id(tmp_path, capsys):
    docs = docs_of(tmp_path)
    assert rec(docs) == 0
    assert rec(docs) == 1
    assert "already" in capsys.readouterr().err
    assert len(rows(docs)) == 1


def test_record_refuses_a_row_with_no_evidence(tmp_path):
    docs = docs_of(tmp_path)
    assert rec(docs, evidence=" , ") == 2
    assert not (docs / "errata.json").exists()


def test_record_refuses_a_patch_it_cannot_apply_later(tmp_path):
    docs = docs_of(tmp_path)
    assert rec(docs, patch={"kind": "rewrite-everything"}) == 2
    assert rec(docs, patch={"kind": "question-close", "id": "Q1"}) == 2
    assert er.main(["record", "--docs", str(docs), "--id", "E", "--screen", KEY, "--extraction-id", "Q1",
                    "--believed", "a", "--measured", "b", "--evidence", "x", "--patch", "{not json"]) == 2


# ------------------------------------------------------------------ list


def test_list_filters_by_screen_and_state(tmp_path, capsys):
    docs = docs_of(tmp_path)
    rec(docs, "ERR-1")
    rec(docs, "ERR-2", screen="other")
    accept(docs, "ERR-2")
    capsys.readouterr()

    assert er.main(["list", "--docs", str(docs), "--screen", KEY, "--json"]) == 0
    assert [r["id"] for r in json.loads(capsys.readouterr().out)] == ["ERR-1"]
    er.main(["list", "--docs", str(docs), "--state", "accepted", "--json"])
    assert [r["id"] for r in json.loads(capsys.readouterr().out)] == ["ERR-2"]
    er.main(["list", "--docs", str(docs), "--state", "applied"])
    assert capsys.readouterr().out.strip() == "no errata"
    er.main(["list", "--docs", str(docs)])
    assert "ERR-1\tproposed" in capsys.readouterr().out


# ------------------------------------------------------------------ apply


def test_apply_adds_an_evidence_item_through_the_register_writer(tmp_path, no_ak, capsys):
    docs, ak = docs_of(tmp_path), workspace(tmp_path)
    rec(docs, patch={"kind": "evidence-add", "item": evidence_item()})
    accept(docs, "ERR-1")

    assert er.main(["apply", "--docs", str(docs), "--ak", str(ak), "--date", "2026-11-03"]) == 0

    ids = [i["id"] for i in register(ak, "Evidence")["items"]]
    assert ids == ["X1-P3-CODE-001", "X1-P3-CODE-002"]
    assert rows(docs)["ERR-1"]["state"] == "applied" and rows(docs)["ERR-1"]["applied"] == "2026-11-03"
    assert list((ak / ".ak" / "backups").glob("X1_Evidence.*.json"))  # the previous file is kept
    assert [c[0] for c in no_ak] == ["facts", "conformance"]
    assert "ak facts: exit 0" in capsys.readouterr().out


def test_apply_refuses_an_evidence_item_that_breaks_the_schema(tmp_path, capsys):
    docs, ak = docs_of(tmp_path), workspace(tmp_path)
    rec(docs, patch={"kind": "evidence-add", "item": evidence_item(source_type="HEARSAY")})
    accept(docs, "ERR-1")

    assert er.main(["apply", "--docs", str(docs), "--ak", str(ak)]) == 1
    assert "not schema-valid" in capsys.readouterr().out
    assert rows(docs)["ERR-1"]["state"] == "accepted"
    assert len(register(ak, "Evidence")["items"]) == 1


def test_apply_closes_a_question_with_evidence_added_by_an_earlier_row(tmp_path):
    docs, ak = docs_of(tmp_path), workspace(tmp_path)
    rec(docs, "ERR-1", patch={"kind": "evidence-add", "item": evidence_item()})
    rec(docs, "ERR-2", patch={"kind": "question-close", "id": "Q1", "answer": "not sorted", "evidence": ["X1-P3-CODE-002"]})
    accept(docs, "ERR-1", "ERR-2")

    assert er.main(["apply", "--docs", str(docs), "--ak", str(ak)]) == 0

    entry = {e["id"]: e for e in register(ak, "Identifiers")["entries"]}["Q1"]
    assert entry["resolved_by"] == "X1-P3-CODE-002"
    assert rows(docs)["ERR-2"]["state"] == "applied"


def test_apply_refuses_to_close_a_closed_question_or_cite_unknown_evidence(tmp_path, capsys):
    docs, ak = docs_of(tmp_path), workspace(tmp_path)
    rec(docs, "ERR-1", patch={"kind": "question-close", "id": "Q2", "answer": "x", "evidence": ["X1-P3-CODE-001"]})
    rec(docs, "ERR-2", patch={"kind": "question-close", "id": "Q1", "answer": "x", "evidence": ["X1-P3-NOPE-009"]})
    accept(docs, "ERR-1", "ERR-2")

    assert er.main(["apply", "--docs", str(docs), "--ak", str(ak)]) == 1
    out = capsys.readouterr().out
    assert "Q2 is already closed" in out and "not in the evidence register" in out
    assert {r["state"] for r in rows(docs).values()} == {"accepted"}
    assert not (ak / ".ak" / "backups").exists()


def test_a_kind_the_registers_cannot_take_stays_accepted_and_needs_a_person(tmp_path, capsys):
    docs, ak = docs_of(tmp_path), workspace(tmp_path)
    rec(docs, "ERR-1", patch={"kind": "decision-note", "id": "RD-01", "note": "measured otherwise"})
    rec(docs, "ERR-2", patch={"kind": "runtime-fidelity", "id": "disabled", "value": "agreed"})
    accept(docs, "ERR-1", "ERR-2")
    before = (ak / "output" / "registers" / "X1_Identifiers.json").read_bytes()

    assert er.main(["apply", "--docs", str(docs), "--ak", str(ak)]) == 0

    out = capsys.readouterr().out
    assert out.count("needs a person") == 2 and "decision-note" in out and "runtime-fidelity" in out
    assert {r["state"] for r in rows(docs).values()} == {"accepted"}
    assert (ak / "output" / "registers" / "X1_Identifiers.json").read_bytes() == before


def test_a_row_with_no_patch_stays_accepted_and_is_pending(tmp_path, capsys):
    docs, ak = docs_of(tmp_path), workspace(tmp_path)
    rec(docs)
    accept(docs, "ERR-1")

    assert er.main(["apply", "--docs", str(docs), "--ak", str(ak)]) == 0
    assert "needs a person: ERR-1 (no patch" in capsys.readouterr().out
    assert [r["id"] for r in er.pending(docs)] == ["ERR-1"]


def test_only_accepted_rows_are_applied(tmp_path, capsys):
    docs, ak = docs_of(tmp_path), workspace(tmp_path)
    rec(docs, patch={"kind": "evidence-add", "item": evidence_item()})  # proposed
    er.main(["apply", "--docs", str(docs), "--ak", str(ak)])
    assert "nothing to apply" in capsys.readouterr().out
    assert len(register(ak, "Evidence")["items"]) == 1


def test_dry_run_prints_the_change_and_writes_nothing(tmp_path, no_ak, capsys):
    docs, ak = docs_of(tmp_path), workspace(tmp_path)
    rec(docs, patch={"kind": "evidence-add", "item": evidence_item()})
    accept(docs, "ERR-1")
    errata_before = (docs / "errata.json").read_bytes()
    evidence_before = (ak / "output" / "registers" / "X1_Evidence.json").read_bytes()

    assert er.main(["apply", "--docs", str(docs), "--ak", str(ak), "--dry-run"]) == 0

    out = capsys.readouterr().out
    assert "would apply ERR-1" in out and "dry run: 1 row(s) would be applied" in out
    assert (docs / "errata.json").read_bytes() == errata_before
    assert (ak / "output" / "registers" / "X1_Evidence.json").read_bytes() == evidence_before
    assert no_ak == [] and not (ak / ".ak").exists()


def test_an_absent_workspace_is_not_an_error(tmp_path, capsys):
    docs = docs_of(tmp_path)
    rec(docs, patch={"kind": "evidence-add", "item": evidence_item()})
    accept(docs, "ERR-1")

    assert er.main(["apply", "--docs", str(docs), "--ak", str(tmp_path / "gone")]) == 0
    assert "stay accepted" in capsys.readouterr().out
    assert er.main(["apply", "--docs", str(docs)]) == 0  # no AK_RUN_DIR and no project config either
    assert rows(docs)["ERR-1"]["state"] == "accepted"


def test_the_workspace_is_found_from_ak_run_dir(tmp_path, monkeypatch):
    docs, ak = docs_of(tmp_path), workspace(tmp_path)
    rec(docs, patch={"kind": "evidence-add", "item": evidence_item()})
    accept(docs, "ERR-1")
    monkeypatch.setenv("AK_RUN_DIR", str(ak))

    assert er.main(["apply", "--docs", str(docs)]) == 0
    assert rows(docs)["ERR-1"]["state"] == "applied"


def test_an_unwritable_workspace_leaves_the_rows_accepted(tmp_path, monkeypatch, capsys):
    docs, ak = docs_of(tmp_path), workspace(tmp_path)
    rec(docs, patch={"kind": "evidence-add", "item": evidence_item()})
    accept(docs, "ERR-1")

    def deny(*_a, **_k):
        raise PermissionError("read-only share")

    monkeypatch.setattr(er.Registers, "write", deny)
    assert er.main(["apply", "--docs", str(docs), "--ak", str(ak)]) == 0
    assert "cannot be written" in capsys.readouterr().out
    assert rows(docs)["ERR-1"]["state"] == "accepted"


def test_apply_runs_the_real_rebuild_and_conformance(tmp_path, monkeypatch, capsys):
    """Without the stub: the exit codes of `ak facts` and `ak conformance` are printed, and a phase document survives."""
    monkeypatch.undo()
    monkeypatch.delenv("AK_RUN_DIR", raising=False)
    docs, ak = docs_of(tmp_path), workspace(tmp_path)
    rec(docs, patch={"kind": "evidence-add", "item": evidence_item()})
    accept(docs, "ERR-1")

    assert er.main(["apply", "--docs", str(docs), "--ak", str(ak)]) == 0

    out = capsys.readouterr().out
    assert "ak facts: exit " in out and "ak conformance: exit " in out
    text = (ak / "output" / "X1_Phase1_DataUnderstanding_EN.md").read_text(encoding="utf-8")
    assert "Hand-written findings." in text


# ------------------------------------------------------------------ check


def test_check_is_clean_for_a_proposed_and_an_applied_row(tmp_path, capsys):
    docs = docs_of(tmp_path)
    rec(docs, "ERR-1")
    rec(docs, "ERR-2")
    accept(docs, "ERR-2")
    data = json.loads((docs / "errata.json").read_text(encoding="utf-8"))
    data["errata"][1].update({"state": "applied", "applied": "2026-11-03"})
    (docs / "errata.json").write_text(er.dump(data), encoding="utf-8")

    assert er.main(["check", "--docs", str(docs)]) == 0
    assert "clean" in capsys.readouterr().out


def test_check_names_each_defect(tmp_path, capsys):
    docs = docs_of(tmp_path)
    bad = [
        {"id": "A", "screens": [KEY], "extraction_id": "Q1", "believed": "x", "measured": "y",
         "evidence": ["nowhere/missing.txt"], "state": "accepted"},
        {"id": "A", "screens": [], "extraction_id": "Q1", "believed": "x", "measured": "y",
         "evidence": [f"screens/{KEY}/evidence/sort.txt"], "state": "rejected", "decided_by": "O", "date": "2026-11-02"},
        {"id": "C", "screens": [KEY], "extraction_id": "", "believed": "x", "measured": "y",
         "evidence": [f"screens/{KEY}/evidence/sort.txt"], "state": "applied", "decided_by": "O", "date": "2026-11-02"},
        {"id": "D", "screens": [KEY], "extraction_id": "Q1", "believed": "x", "measured": "y",
         "evidence": [f"screens/{KEY}/evidence/sort.txt"], "state": "maybe", "patch": {"kind": "nope"}, "extra": 1},
    ]
    (docs / "errata.json").write_text(json.dumps({"version": 1, "errata": bad}), encoding="utf-8")

    assert er.main(["check", "--docs", str(docs)]) == 1

    out = capsys.readouterr().out
    for expected in ("A: evidence path does not exist: nowhere/missing.txt", "A: a accepted row names `decided_by`",
                     "A: duplicate id", "A: `screens` is a non-empty list", "C: `extraction_id` is missing or empty",
                     "C: an applied row names `applied`", "D: state 'maybe'", "D: patch kind 'nope' is unknown",
                     "D: unknown field `extra`"):
        assert expected in out, expected


def test_check_finds_evidence_relative_to_the_repository_too(tmp_path):
    docs = docs_of(tmp_path)
    (tmp_path / "repo" / "frontend").mkdir()
    (tmp_path / "repo" / "frontend" / "trace.txt").write_text("t", encoding="utf-8")
    rec(docs, evidence="frontend/trace.txt")
    assert er.main(["check", "--docs", str(docs)]) == 0


def test_check_without_a_file_has_nothing_to_check(tmp_path):
    assert er.main(["check", "--docs", str(docs_of(tmp_path))]) == 0


# ------------------------------------------------------------------ pending and owner_review


def test_pending_lists_accepted_rows_not_applied(tmp_path):
    docs = docs_of(tmp_path)
    assert er.pending(docs) == []  # no file
    for n in (1, 2, 3):
        rec(docs, f"ERR-{n}")
    accept(docs, "ERR-1", "ERR-2")
    data = json.loads((docs / "errata.json").read_text(encoding="utf-8"))
    data["errata"][1].update({"state": "applied", "applied": "2026-11-03"})
    (docs / "errata.json").write_text(er.dump(data), encoding="utf-8")

    assert [r["id"] for r in er.pending(docs)] == ["ERR-1"]


def test_owner_review_still_reads_and_decides_a_row_with_the_extra_fields(tmp_path):
    docs, ak = project(tmp_path)
    assert rec(docs, patch={"kind": "evidence-add", "item": evidence_item()}, screen=KEY, evidence="Screens_Registry.md") == 0
    assert [r["id"] for r in orv.load_errata(docs, KEY)] == ["ERR-1"]

    assert write(docs, ak) == 0
    assert "ERR-1" in page_of(docs).read_text(encoding="utf-8")
    answer(docs, **{"ERR-1": "agree", "FINAL": "accept"})
    assert orv.main(["read", "--docs", str(docs), "--screen", SCREEN, "--by", "Owner", "--date", "2026-11-02"]) == 0

    row = rows(docs)["ERR-1"]
    assert row["state"] == "accepted" and row["decided_by"] == "Owner" and row["patch"]["kind"] == "evidence-add"
    assert [r["id"] for r in er.pending(docs)] == ["ERR-1"]
    assert er.main(["check", "--docs", str(docs)]) == 0


# ------------------------------------------------------------------ supersede


def test_a_row_a_later_row_corrects_is_superseded_and_never_applied(tmp_path, capsys):
    """ERR-2 was partly wrong and ERR-3 corrected it; ERR-2 stayed accepted beside it (A142, gap 8)."""
    docs = docs_of(tmp_path)
    rec(docs, "ERR-2")
    rec(docs, "ERR-3")
    accept(docs, "ERR-2", "ERR-3")

    assert er.main(["supersede", "--docs", str(docs), "--id", "ERR-2", "--by-id", "ERR-3", "--by", "Pat Owner",
                    "--date", "2026-11-05", "--note", "key order corrected"]) == 0
    row = rows(docs)["ERR-2"]
    assert row["state"] == "superseded" and row["superseded_by"] == "ERR-3" and row["decided_by"] == "Pat Owner"
    assert "Was accepted." in row["note"] and "key order corrected" in row["note"]
    assert [r["id"] for r in er.pending(docs)] == ["ERR-3"]
    assert er.main(["check", "--docs", str(docs)]) == 0


def test_supersede_refuses_an_unknown_or_superseded_target(tmp_path, capsys):
    docs = docs_of(tmp_path)
    rec(docs, "ERR-1")
    rec(docs, "ERR-2")
    base = ["supersede", "--docs", str(docs), "--by", "Pat Owner"]
    assert er.main(base + ["--id", "ERR-1", "--by-id", "ERR-9"]) == 2
    assert er.main(base + ["--id", "ERR-1", "--by-id", "ERR-1"]) == 2
    assert er.main(base + ["--id", "ERR-1", "--by-id", "ERR-2"]) == 0
    assert er.main(base + ["--id", "ERR-1", "--by-id", "ERR-2"]) == 1
    assert er.main(base + ["--id", "ERR-2", "--by-id", "ERR-1"]) == 2


def test_the_owner_page_leaves_a_superseded_row_out(tmp_path):
    docs, ak = project(tmp_path)
    (docs / "errata.json").write_text(json.dumps({"errata": [
        {"id": "ERR-OLD", "screens": [KEY], "extraction_id": "Q1", "believed": "a", "measured": "b",
         "evidence": ["x"], "state": "superseded", "superseded_by": "ERR-NEW", "decided_by": "P", "date": "2026-11-05"},
        {"id": "ERR-NEW", "screens": [KEY], "extraction_id": "Q1", "believed": "a", "measured": "c",
         "evidence": ["x"], "state": "proposed"}]}), encoding="utf-8")
    write(docs, ak)
    text = page_of(docs).read_text(encoding="utf-8")
    assert "ERR-NEW" in text and "ERR-OLD" not in text
