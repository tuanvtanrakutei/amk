"""Read a hand-written decision record so it can become evidence (A148).

`$ak decisions --decide` writes a TARGET_INTENT record and the evidence citing it in one go.
A customer's decision that arrives as a document - a scope change, a list of screens dropped -
is written by a person, and nothing turned it into evidence: a project appended the items with
a throwaway script. This reads such a record the way the kit's own records are shaped (the
header rows `Decided by` and `Decided on`, then a table with an `Item` column and a `Decision`
column) and says what each row is. It reads nothing from a workspace and writes nothing, so every
rule is testable without one.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import decision_queue as dq
import to_be

HEADER_ROW = re.compile(r"^\s*\|\s*decided by\s*\|\s*(.*?)\s*\|\s*$", re.IGNORECASE)
ROLE = re.compile(r"\s*\([^()]*\)\s*$")


class RecordProblem(Exception):
    """A record that cannot be recorded. Nothing is written when one is raised."""


@dataclass
class Row:
    code: str
    decision: str
    about: str
    line: int


@dataclass
class Record:
    decided_by: str
    decided_on: str
    rows: list[Row]
    decided_on_cell: str = ""      # as written: a person may add who confirmed it, or when

    def person(self, people: list[str]) -> str:
        """Who decided, as the register names them.

        The kit's own records write `Name (decider)`; a customer's may write `Name (customer)`.
        The trailing parenthesis is a role, not part of the name, so it is dropped before the
        name is matched against `parties.yaml`, and the matching name is what the evidence keeps.
        """
        bare = ROLE.sub("", self.decided_by).strip() or self.decided_by
        for candidate in (self.decided_by, bare):
            if candidate in people:
                return candidate
        if people:
            raise RecordProblem(f"`Decided by` {self.decided_by!r} is not one of the decider's people "
                                "in parties.yaml: " + ", ".join(people))
        return bare


def _flat(cell: str) -> str:
    return re.sub(r"\s+", " ", cell).strip()


def code_of(cell: str) -> str:
    return cell.strip().strip("`*").strip()


def parse(text: str) -> Record:
    decided_by = ""
    for line in text.splitlines():
        found = HEADER_ROW.match(line)
        if found:
            decided_by = _flat(found.group(1))
            break
    if not decided_by:
        raise RecordProblem("the record has no `| Decided by | ... |` row: a decision that names "
                            "nobody cannot be taken back to whoever made it")
    # The same reading as the record order (`to_be.decided_on`): the date the cell starts with.
    decided_on = to_be.decided_on(text)
    cell = to_be.decided_on_cell(text)
    if not decided_on:
        raise RecordProblem("the record's `| Decided on | ... |` row must start with a date, YYYY-MM-DD; "
                            f"found {cell!r}" if cell is not None else
                            "the record has no `| Decided on | ... |` row with a date, YYYY-MM-DD")
    rows: list[Row] = []
    for table in dq.tables(text):
        names = [h.strip().casefold() for h in table.header]
        if "decision" not in names:
            continue
        key = names.index("item") if "item" in names else 0
        for row in table.rows:
            where = f"the row at line {row.line}"
            if not row.wellformed:
                raise RecordProblem(f"{where} has {len(row.cells)} cell(s) where its table has {len(names)}")
            by_name = dict(zip(names, row.cells))
            code = code_of(row.cells[key])
            if not code:
                raise RecordProblem(f"{where} has no code in its {names[key] or 'first'} column: "
                                    "every row is cited by its code")
            decision = _flat(by_name["decision"])
            if not decision:
                raise RecordProblem(f"{where} ({code}) has an empty Decision cell")
            rows.append(Row(code, decision, _flat(by_name.get("about", "")), row.line))
    if not rows:
        raise RecordProblem("the record has no table with a `Decision` column")
    seen: dict[str, int] = {}
    for row in rows:
        if row.code in seen:
            raise RecordProblem(f"{row.code} is a row twice (lines {seen[row.code]} and {row.line}): "
                                "one row is one decision")
        seen[row.code] = row.line
    return Record(decided_by, decided_on, rows, cell or "")


def statement(row: Row) -> str:
    """The evidence statement: the Decision cell, then what the row is about."""
    head = dq.disposition_statement(row.code, row.decision.rstrip(" ."), "")
    return f"{head} {row.about}".strip()
