"""Read the exports a legacy application's code makes, and which of them a procedure reaches.

A screen's export button usually runs a procedure that rebuilds a work table with an action
query and writes it out with `DoCmd.TransferSpreadsheet acExport`, `TransferText acExport` or
`OutputTo`. The call is often not in the form: the click handler calls a procedure of another
module. Two readers need the same answer to "which exports does this code make", and a second
copy would drift from the first (the A33 rule): `$ak export-output` (`capture_export_output.py`),
which replays the steps, and `screen_scope.py`, which names a screen's outputs.

Nothing here runs the application or needs Access, so it also runs on macOS and Linux. A call is
followed only when it names a procedure of the acquired code that is declared once: a call
qualified by a module name, one that passes arguments, a name declared twice and `Application.Run`
are not followed, which is why a reader must not take "no export reached" for "no export".

Stdlib only.
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import feed_samples as fs  # noqa: E402

PROC_START = re.compile(r"(?i)^\s*(?:(?:Public|Private|Friend)\s+)?(?:Static\s+)?(?:Sub|Function)\s+([^\s(]+)")
PROC_END = re.compile(r"(?i)^\s*End\s+(?:Sub|Function)\b")
DELETE = re.compile(r"(?i)\bDoCmd\.DeleteObject\b")
OPEN_QUERY = re.compile(r"(?i)\bDoCmd\.OpenQuery\b")
RUN_SQL = re.compile(r"(?i)\bDoCmd\.RunSQL\b")
EXECUTE = re.compile(r"(?i)\b\w+(?:\(\))?\.Execute\b")
TRANSFER = re.compile(r"(?i)\b(?:DoCmd\.)?(TransferSpreadsheet|TransferText)\b")
OUTPUT_TO = re.compile(r"(?i)\b(?:DoCmd\.)?OutputTo\b")
CALL = re.compile(r"(?i)^\s*(?:Call\s+)?([^\s(=.,'\"]+)\s*(?:\(\s*\))?\s*$")
# Lines that change nothing a file is written from. A label (`Excel変換_Exit:`) included.
IGNORED = re.compile(r"(?i)^\s*(?:(?:Dim|Const|On\s+Error|Exit|Resume|If|Else|ElseIf|End\s+If|Select|Case|"
                     r"End\s+Select|For|Next|Do|Loop|While|Wend|With|End\s+With|Option|DoEvents|MsgBox|"
                     r"DoCmd\.(?:SetWarnings|Echo|Hourglass))\b|[^\s:'\"]+:\s*$)")
# `If <condition> Then <statement>` on one line: the statement is a step like any other.
ONE_LINE_IF = re.compile(r"(?i)^\s*If\b.*?\bThen\s+(\S.*)$")

SPREADSHEET_TYPES = {"acspreadsheettypeexcel3": 0, "acspreadsheettypeexcel4": 6, "acspreadsheettypeexcel5": 5,
                     "acspreadsheettypeexcel7": 5, "acspreadsheettypeexcel8": 8, "acspreadsheettypeexcel9": 8,
                     "acspreadsheettypeexcel12": 9, "acspreadsheettypeexcel12xml": 10}
TEXT_TYPES = {"acexportdelim": 2, "acexportfixed": 3, "acexportmerge": 4, "acexporthtml": 8}
OUTPUT_OBJECTS = {"acoutputtable": 0, "acoutputquery": 1}
OUTPUT_FORMATS = {"acformatxls": "Microsoft Excel (*.xls)", "acformattxt": "MS-DOS Text (*.txt)",
                  "acformatrtf": "Rich Text Format (*.rtf)", "acformathtml": "HTML (*.html)"}
# The file Access writes when the code's path is not a literal, by what is exported.
DEFAULT_SUFFIX = {"TransferSpreadsheet": ".xls", "TransferText": ".txt"}
UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@dataclass
class Procedure:
    name: str
    declared_in: str
    steps: list[dict[str, Any]] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    @property
    def exports(self) -> list[dict[str, Any]]:
        return [s for s in self.steps if s["kind"] == "export"]


def _number(text: str, names: dict[str, int], default: int | None) -> int | None:
    value = text.strip()
    if not value:
        return default
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    return names.get(value.casefold())


def _flag(text: str) -> bool | None:
    value = text.strip().casefold()
    return True if value in {"true", "-1"} else False if value in {"false", "0"} else None


def _arguments(line: str, match: re.Match[str]) -> list[str]:
    text = line[match.end():].strip()
    if text.startswith("(") and text.endswith(")"):
        text = text[1:-1].strip()
    return fs._vba_arguments(text)


def shared_constants(records: list[dict[str, Any]]) -> dict[str, str]:
    """String constants of every definition, a name kept only where all agree on its value:
    a path module usually declares what the export module writes to."""
    seen: dict[str, str] = {}
    clash: set[str] = set()
    for record in records:
        for name, value in fs._constants(str(record.get("text") or "")).items():
            if name in seen and seen[name] != value:
                clash.add(name)
            seen[name] = value
    return {name: value for name, value in seen.items() if name not in clash}


def _statement(line: str, constants: dict[str, str]) -> dict[str, Any] | str | None:
    """One code line as a step, `None` when it does nothing to replay, or the line itself
    when it does something the replay leaves out."""
    inline = ONE_LINE_IF.match(line)
    if inline:
        line = inline.group(1)
    if not line.strip() or IGNORED.match(line):
        return None
    match = TRANSFER.search(line)
    if match:
        args = _arguments(line, match)
        if len(args) < 4 or not args[0].strip().casefold().startswith(("acexport", "1")):
            return line.strip()   # an import or a link changes data the replay does not have
        verb = match.group(1)
        is_text = verb.casefold() == "transfertext"
        path, literal = fs._resolve_path(args[3], constants)
        step: dict[str, Any] = {
            "kind": "export", "verb": "TransferText" if is_text else "TransferSpreadsheet",
            "source": fs._vba_literal(args[2]) or constants.get(args[2].strip(), ""),
            "path_expression": path or args[3].strip(), "path_literal": literal,
            "has_field_names": _flag(args[4]) if len(args) > 4 else None,
        }
        if is_text:
            step["type"] = _number(args[0], TEXT_TYPES, None)
            step["spec"] = fs._vba_literal(args[1])
        else:
            step["type"] = _number(args[1], SPREADSHEET_TYPES, 8)
            step["range"] = fs._vba_literal(args[5]) if len(args) > 5 else ""
        return step if step["source"] and step["type"] is not None else line.strip()
    match = OUTPUT_TO.search(line)
    if match:
        args = _arguments(line, match)
        kind = _number(args[0], OUTPUT_OBJECTS, None) if args else None
        if kind is None:
            return line.strip()   # a report or a form: `$ak report-output` prints those
        fmt = args[2].strip() if len(args) > 2 else ""
        fmt = OUTPUT_FORMATS.get(fmt.casefold(), fs._vba_literal(fmt))
        path, literal = fs._resolve_path(args[3], constants) if len(args) > 3 else ("", False)
        source = fs._vba_literal(args[1]) if len(args) > 1 else ""
        if not source or not fmt:
            return line.strip()
        return {"kind": "export", "verb": "OutputTo", "object_type": kind, "source": source, "format": fmt,
                "path_expression": path or (args[3].strip() if len(args) > 3 else ""), "path_literal": literal}
    for pattern, kind in ((DELETE, "delete_table"), (OPEN_QUERY, "open_query")):
        match = pattern.search(line)
        if match:
            args = _arguments(line, match)
            if kind == "delete_table":
                if len(args) < 2 or args[0].strip().casefold() not in {"actable", "0"}:
                    return line.strip()
                name = fs._vba_literal(args[1])
            else:
                name = fs._vba_literal(args[0]) if args else ""
            return {"kind": kind, "name": name} if name else line.strip()
    for pattern, kind in ((RUN_SQL, "run_sql"), (EXECUTE, "execute")):
        match = pattern.search(line)
        if match:
            args = _arguments(line, match)
            sql, literal = fs._resolve_path(args[0], constants) if args else ("", False)
            return {"kind": kind, "sql": sql} if literal and sql else line.strip()
    return line.strip()


def _bodies(records: list[dict[str, Any]]) -> dict[str, tuple[str, list[str]]]:
    """Every procedure's code lines, by name; a name declared twice is left out."""
    found: dict[str, tuple[str, list[str]]] = {}
    twice: set[str] = set()
    for record in records:
        declared_in = str(record.get("name") or record.get("object_name") or "")
        current: str | None = None
        lines: list[str] = []
        for line in fs._vba_code_lines(str(record.get("text") or "")):
            if current is None:
                start = PROC_START.match(line)
                if start:
                    current, lines = start.group(1), []
                continue
            if PROC_END.match(line):
                if current in found:
                    twice.add(current)
                found[current] = (declared_in, lines)
                current = None
                continue
            lines.append(line)
    return {name: body for name, body in found.items() if name not in twice}


def _expand(name: str, lines: list[str], lookup: Callable[[str], list[str] | None], constants: dict[str, str],
            visiting: tuple[str, ...]) -> tuple[list[dict[str, Any]], list[str]]:
    """The steps of one procedure's `lines`, a call to a procedure `lookup` knows replaced by
    that procedure's steps (a call already being followed is left out), and the lines left out."""
    steps: list[dict[str, Any]] = []
    skipped: list[str] = []
    for line in lines:
        call = CALL.match(line)
        callee_lines = lookup(call.group(1)) if call and call.group(1) != name else None
        if callee_lines is not None:
            callee = call.group(1)
            if callee in visiting:
                skipped.append(line.strip())
                continue
            more, left = _expand(callee, callee_lines, lookup, constants, (*visiting, callee))
            steps += more
            skipped += left
            continue
        step = _statement(line, constants)
        if isinstance(step, dict):
            steps.append(step)
        elif isinstance(step, str):
            skipped.append(step)
    return steps, skipped


def procedures(records: list[dict[str, Any]]) -> list[Procedure]:
    """The procedures that export something, each with the steps the replay runs."""
    constants = shared_constants(records)
    bodies = _bodies(records)

    def lookup(name: str) -> list[str] | None:
        return bodies[name][1] if name in bodies else None

    found = []
    for name, (declared_in, lines) in bodies.items():
        steps, skipped = _expand(name, lines, lookup, constants, (name,))
        if any(s["kind"] == "export" for s in steps):
            for seq, step in enumerate((s for s in steps if s["kind"] == "export"), 1):
                step["seq"] = seq
            found.append(Procedure(name, declared_in, steps, skipped))
    return found


def reachable_exports(records: list[dict[str, Any]], own: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The exports that the procedures of `own` (a form's definitions) make, directly or through
    the procedures they call, in any module of `records`.

    Each is the step as `procedures` reads it plus `via`: the name of the own procedure it was
    reached from. A name the form declares is its own (two forms may both have `cmdX_Click`);
    any other is looked up among the procedures of `records` declared once.
    """
    constants = shared_constants([*records, *own])
    shared = _bodies(records)
    mine = _bodies(own)

    def lookup(name: str) -> list[str] | None:
        if name in mine:
            return mine[name][1]
        return shared[name][1] if name in shared else None

    found: list[dict[str, Any]] = []
    for name, (_declared_in, lines) in mine.items():
        steps, _skipped = _expand(name, lines, lookup, constants, (name,))
        found += [{**step, "via": name} for step in steps if step["kind"] == "export"]
    return found


def target_name(step: dict[str, Any]) -> str:
    """The file name the export writes: the code's, where its path is literal."""
    if step.get("path_literal") and step.get("path_expression"):
        leaf = PureWindowsPath(str(step["path_expression"])).name
        if leaf:
            return UNSAFE.sub("_", leaf)
    suffix = DEFAULT_SUFFIX.get(step["verb"], "")
    if step["verb"] == "OutputTo":
        match = re.search(r"\(\*(\.[A-Za-z0-9]+)\)", str(step.get("format") or ""))
        suffix = match.group(1) if match else ""
    return UNSAFE.sub("_", str(step["source"])) + suffix
