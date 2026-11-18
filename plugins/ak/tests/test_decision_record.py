"""A hand-written decision record becomes evidence: `$ak decisions --record <file>` (A148).

A customer changed scope after screens were built and the decision arrived as a document.
Only `--decide` wrote TARGET_INTENT evidence, so nothing could cite that document. The
workspace here is the one the `--decide` tests use.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
for _path in (PACKAGE / "contracts", PACKAGE / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import build_decisions  # noqa: E402
import decision_queue as dq  # noqa: E402
import decision_register as dr  # noqa: E402
from test_decision_policy import make_workspace, registers, run  # noqa: E402

RECORD = "input/target-intent/Scope_Change_2026-11-01.md"

HEADER = "| Decided by | {by} |\n| Decided on | {on} |\n| Source | a customer email |\n\n"
TABLE = "| Item | About | Decision |\n|---|---|---|\n{rows}"


def write_record(root: Path, rows: str, *, by: str = "Person One (customer)", on: str = "2026-11-01",
                 header: str | None = None, name: str = "Scope_Change_2026-11-01.md") -> Path:
    folder = root / "input" / "target-intent"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    text = (HEADER.format(by=by, on=on) if header is None else header) + TABLE.format(rows=rows)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return path


def snapshot(root: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in (root / "output").glob("A99_*.json")}


def new_items(root: Path) -> list[dict]:
    _entries, evidence = registers(root)
    return [i for i in evidence["items"] if i.get("task_id") == "decisions"]


TWO_OPEN = "| RW-01 | the import | drop |\n| RW-04 | the report | defer |\n"


def test_two_rows_close_two_open_items_with_the_records_attribution(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_workspace(tmp_path)
    path = write_record(root, TWO_OPEN)
    assert run(monkeypatch, root, "--record", str(path)) == 0
    entries, evidence = registers(root)
    made = new_items(root)
    assert [i["id"] for i in made] == ["A99-P4-TARGET-002", "A99-P4-TARGET-003"]
    for item, code in zip(made, ("RW-01", "RW-04")):
        assert item["evidence_class"] == "TARGET_INTENT" and item["claim_kind"] == "SCOPE"
        # The trailing `(customer)` is a role, not part of the name.
        assert item["attribution"] == {"person": "Person One", "recorded_on": "2026-11-01",
                                       "role": "decider", "question_id": code}
        assert item["source_path"] == RECORD and item["source_location"] == f"row {code}"
        assert entries[code]["resolved_by"] == item["id"]
    assert made[0]["statement"] == "Disposition of RW-01: drop. the import"
    pytest.importorskip("jsonschema")
    assert build_decisions._schema_problems(made) == []


def test_a_new_decision_code_is_evidence_and_closes_nothing(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    root = make_workspace(tmp_path)
    before, _ = registers(root)
    path = write_record(root, "| D-NEW-1 | the month-end screens | out of scope |\n"
                              "| UK-S04 | an item already closed | defer |\n")
    assert run(monkeypatch, root, "--record", str(path)) == 0
    out = capsys.readouterr().out
    assert "D-NEW-1: A99-P4-TARGET-002 (in no register, nothing closed)" in out
    assert "UK-S04: A99-P4-TARGET-003 (already closed, nothing closed)" in out
    after, _ = registers(root)
    assert after == before
    assert [i["attribution"]["question_id"] for i in new_items(root)] == ["D-NEW-1", "UK-S04"]


def test_a_row_with_no_code_writes_nothing(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    root = make_workspace(tmp_path)
    path = write_record(root, "| RW-01 | the import | drop |\n|  | the screens | out of scope |\n")
    before = snapshot(root)
    assert run(monkeypatch, root, "--record", str(path)) == 2
    err = capsys.readouterr().err
    assert "has no code" in err and "line 8" in err
    assert snapshot(root) == before


@pytest.mark.parametrize("header, expected", [
    ("| Decided on | 2026-11-01 |\n\n", "no `| Decided by | ... |` row"),
    ("| Decided by | Person One |\n\n", "a date, YYYY-MM-DD"),
    ("| Decided by | Person One |\n| Decided on | 1 Nov |\n\n", "a date, YYYY-MM-DD"),
])
def test_a_record_that_says_not_who_or_when_is_refused(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture,
        header: str, expected: str) -> None:
    root = make_workspace(tmp_path)
    path = write_record(root, TWO_OPEN, header=header)
    before = snapshot(root)
    assert run(monkeypatch, root, "--record", str(path)) == 2
    assert expected in capsys.readouterr().err
    assert snapshot(root) == before


def test_an_unknown_decider_is_refused(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    root = make_workspace(tmp_path)
    (root / "input" / "decisions" / "parties.yaml").write_text(
        "parties:\n  Operations: {}\n  decider:\n    people: [Person Two]\n", encoding="utf-8")
    path = write_record(root, TWO_OPEN)
    before = snapshot(root)
    assert run(monkeypatch, root, "--record", str(path)) == 2
    assert "not one of the decider's people" in capsys.readouterr().err
    assert snapshot(root) == before


def test_a_decider_in_parties_is_accepted_by_name_with_or_without_a_role(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_workspace(tmp_path)
    (root / "input" / "decisions" / "parties.yaml").write_text(
        "parties:\n  Operations: {}\n  decider:\n    people: [Person One]\n", encoding="utf-8")
    path = write_record(root, TWO_OPEN, by="Person One (decider)")
    assert run(monkeypatch, root, "--record", str(path)) == 0
    assert {i["attribution"]["person"] for i in new_items(root)} == {"Person One"}


def test_the_same_record_is_not_recorded_twice(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    root = make_workspace(tmp_path)
    path = write_record(root, TWO_OPEN)
    assert run(monkeypatch, root, "--record", str(path)) == 0
    capsys.readouterr()
    before = snapshot(root)
    assert run(monkeypatch, root, "--record", str(path)) == 2
    err = capsys.readouterr().err
    assert "already recorded as A99-P4-TARGET-002, A99-P4-TARGET-003" in err
    assert snapshot(root) == before


def test_a_dry_run_says_what_it_would_write_and_writes_nothing(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    root = make_workspace(tmp_path)
    path = write_record(root, TWO_OPEN)
    before = snapshot(root)
    assert run(monkeypatch, root, "--record", str(path), "--dry-run") == 0
    out = capsys.readouterr().out
    assert "RW-01: A99-P4-TARGET-002 (closes it)" in out
    assert "dry run: would write 2 evidence item(s) citing " + RECORD + ", closing 2 item(s)" in out
    assert snapshot(root) == before
    assert not (root / ".ak" / "backups").exists()


def test_ids_continue_after_the_existing_target_ids_and_the_hash_is_the_files(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_workspace(tmp_path)
    path = write_record(root, TWO_OPEN)
    assert run(monkeypatch, root, "--record", str(path)) == 0
    # The workspace already holds A99-P1-TARGET-001; a run numbers per class across phases.
    made = new_items(root)
    assert made[0]["id"] == "A99-P4-TARGET-002"
    assert {i["source_sha256"] for i in made} == {hashlib.sha256(path.read_bytes()).hexdigest()}
    # A second record carries on from the first.
    second = write_record(root, "| RW-02 | the other import | defer |\n", name="Scope_Change_2026-11-02.md")
    assert run(monkeypatch, root, "--record", str(second)) == 0
    assert new_items(root)[-1]["id"] == "A99-P4-TARGET-004"


def test_the_record_is_not_rewritten_and_the_registers_keep_their_format(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_workspace(tmp_path)
    path = write_record(root, TWO_OPEN)
    kept = path.read_bytes()
    assert run(monkeypatch, root, "--record", str(path)) == 0
    assert path.read_bytes() == kept
    for name in ("A99_Evidence.json", "A99_Identifiers.json"):
        raw = (root / "output" / name).read_bytes()
        assert b"\r" not in raw and raw.endswith(b"\n")
        assert raw.decode("utf-8") == dr.format_register(json.loads(raw))    # indent 1, sorted keys
    assert list((root / ".ak" / "backups").glob("A99_Evidence.*.json"))
    # The queue and the decisions page are rebuilt, as after --decide.
    assert (root / "output" / "A99_Decisions.md").is_file()


def test_a_record_outside_the_target_intent_folder_is_refused(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    root = make_workspace(tmp_path)
    path = write_record(root, TWO_OPEN)
    elsewhere = root / "elsewhere.md"
    elsewhere.write_bytes(path.read_bytes())
    before = snapshot(root)
    assert run(monkeypatch, root, "--record", str(elsewhere)) == 2
    assert "input/target-intent/" in capsys.readouterr().err
    assert snapshot(root) == before


def test_the_flag_is_read_from_a_path_relative_to_the_workspace(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_workspace(tmp_path)
    write_record(root, TWO_OPEN)
    assert run(monkeypatch, root, "--record", RECORD) == 0
    assert len(new_items(root)) == 2


def test_a_row_decided_twice_or_without_a_decision_is_refused(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    root = make_workspace(tmp_path)
    before = snapshot(root)
    path = write_record(root, "| RW-01 | a | drop |\n| RW-01 | a | defer |\n")
    assert run(monkeypatch, root, "--record", str(path)) == 2
    assert "RW-01 is a row twice" in capsys.readouterr().err
    path = write_record(root, "| RW-01 | a |  |\n")
    assert run(monkeypatch, root, "--record", str(path)) == 2
    assert "empty Decision cell" in capsys.readouterr().err
    assert snapshot(root) == before


def test_a_closed_item_is_never_closed_again(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_workspace(tmp_path)
    path = write_record(root, "| UK-S04 | already closed | defer |\n")
    assert run(monkeypatch, root, "--record", str(path)) == 0
    entries, _ = registers(root)
    assert entries["UK-S04"]["resolved_by"] == "A99-P4-CODE-001" and not dq.is_open(entries["UK-S04"])


def test_a_decided_on_cell_may_say_more_after_its_date(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_workspace(tmp_path)
    cell = "2026-11-13 (customer); confirmed 2026-11-18"
    path = write_record(root, TWO_OPEN, on=cell)
    assert run(monkeypatch, root, "--record", str(path)) == 0
    made = new_items(root)
    assert {i["attribution"]["recorded_on"] for i in made} == {"2026-11-13"}
    assert all(cell in i["notes"] for i in made)
    pytest.importorskip("jsonschema")
    assert build_decisions._schema_problems(made) == []


def test_a_decided_on_cell_with_no_leading_date_is_refused(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    root = make_workspace(tmp_path)
    path = write_record(root, TWO_OPEN, on="confirmed 2026-11-18")
    before = snapshot(root)
    assert run(monkeypatch, root, "--record", str(path)) == 2
    assert "must start with a date" in capsys.readouterr().err
    assert snapshot(root) == before


def test_the_record_order_and_the_command_read_one_decided_on_cell_one_way(tmp_path: Path) -> None:
    import decision_record
    import to_be
    later = write_record(tmp_path, TWO_OPEN, on="2026-11-13 (customer); confirmed 2026-11-18",
                         name="a_2026-01-01.md")
    earlier = write_record(tmp_path, TWO_OPEN, on="2026-11-02", name="z_2026-12-31.md")
    undated_cell = write_record(tmp_path, TWO_OPEN, on="confirmed 2026-11-18", name="m_2026-11-20.md")
    assert decision_record.parse(later.read_text(encoding="utf-8")).decided_on == "2026-11-13"
    # Ordered by the leading date of the cell, not the file name's and not the second date in the cell.
    # With no leading date the cell is not read, and the file name's date orders the record.
    assert [p.name for p in to_be.target_intent_records(tmp_path / "input" / "target-intent")] == [
        earlier.name, later.name, undated_cell.name]
