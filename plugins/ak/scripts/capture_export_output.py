#!/usr/bin/env python3
"""Run an exporting procedure of the legacy application on copies, and keep the files it wrote.

A screen's export button usually runs a procedure that rebuilds a work table with an action
query and writes it out with `DoCmd.TransferSpreadsheet acExport`, `TransferText acExport` or
`OutputTo`, often into an existing workbook whose other sheets (a pivot, a print layout) read
the sheet just replaced. Parity for that output needs the file the legacy system wrote, and the
code shows only the call. `$ak report-output` covers reports; this covers the files.

The procedure is read out of the acquired code, not run: on a host whose Access cannot load
the application's VBA it would never start. Its steps are replayed in order on a copy:

- `DoCmd.DeleteObject acTable` (a missing table is not an error, as the code's
  `On Error Resume Next` around it makes it), `DoCmd.OpenQuery`, `DoCmd.RunSQL` and
  `<db>.Execute` with a literal or constant statement;
- every export, written to a file of its own instead of the path in the code. Where that
  path names a workbook the legacy system writes into, and a file of that name is supplied
  under `input/` (`食材一覧表0.xls` also matches a supplied `食材一覧表.xls`), the supplied
  file is copied first, so the export replaces its sheet as it does in production; otherwise
  Access creates a new file, and the record says so;
- a call to another procedure of the application is followed, once.

Everything else (`MsgBox`, `Shell` opening Excel, conditions, loops) is not replayed: the
steps run in the order they are written, and the record lists the lines left out.

Per export it keeps the file and `<case>-<seq>.rows.json`, the rows of the exported table or
query as it was written (UTF-8, LF, a date at midnight `YYYY-MM-DD`), which the replacement's
rows are compared with byte for byte. `--cases` works as for `$ak report-output`: each case
runs on a fresh copy after replacing the named tables' rows.

`--list` prints the exporting procedures found and the files they write, and needs neither
Access nor an authorization, so it also runs on macOS and Linux.

Writes `input/report-samples/runtime/<export-index>/` (files, rows and `capture-log.txt`) and
`.ak/extracted/export-output.json` (no row data: counts, hashes, steps). Running needs
`access_snapshot_extract` and Windows with Access.

    python scripts/capture_export_output.py --app-root <APP_ROOT> --list
    python scripts/capture_export_output.py --app-root <APP_ROOT> --procedure <NAME> \\
        --authorize access_snapshot_extract [--cases cases.json] [--template FILE] [--code auto|keep|strip]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Any

PACKAGE = Path(__file__).resolve().parents[1]
for _path in (PACKAGE / "scripts", PACKAGE / "contracts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import capture_report_output as report  # noqa: E402
import derive_graph_facts as deriver  # noqa: E402
import feed_samples as fs  # noqa: E402

AUTHORIZATION = report.AUTHORIZATION
OUTPUT = Path(".ak") / "extracted" / "export-output.json"
SAMPLES = report.SAMPLES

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


def procedures(records: list[dict[str, Any]]) -> list[Procedure]:
    """The procedures that export something, each with the steps the replay runs."""
    constants = shared_constants(records)
    bodies = _bodies(records)

    def expand(name: str, visiting: tuple[str, ...]) -> tuple[list[dict[str, Any]], list[str]]:
        steps: list[dict[str, Any]] = []
        skipped: list[str] = []
        for line in bodies[name][1]:
            call = CALL.match(line)
            if call and call.group(1) in bodies and call.group(1) != name:
                callee = call.group(1)
                if callee in visiting:
                    skipped.append(line.strip())
                    continue
                more, left = expand(callee, (*visiting, callee))
                steps += more
                skipped += left
                continue
            step = _statement(line, constants)
            if isinstance(step, dict):
                steps.append(step)
            elif isinstance(step, str):
                skipped.append(step)
        return steps, skipped

    found = []
    for name, (declared_in, _lines) in bodies.items():
        steps, skipped = expand(name, (name,))
        if any(s["kind"] == "export" for s in steps):
            for seq, step in enumerate((s for s in steps if s["kind"] == "export"), 1):
                step["seq"] = seq
            found.append(Procedure(name, declared_in, steps, skipped))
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


def _trimmed(name: str) -> str:
    path = PureWindowsPath(name)
    return (re.sub(r"\d+$", "", path.stem) + path.suffix).casefold()


def find_template(app_root: Path, name: str, supplied: list[Path]) -> Path | None:
    """A supplied file the export writes into: named on the command line, or found under
    `input/` (outside the captures) by the target's name, or by that name with the digits
    that end its stem removed."""
    candidates = list(supplied)
    inputs = app_root / "input"
    if inputs.is_dir():
        candidates += sorted(p for p in inputs.rglob("*") if p.is_file()
                             and not p.relative_to(app_root).as_posix().startswith(SAMPLES.as_posix() + "/"))
    for key in (name.casefold(), _trimmed(name)):
        for path in candidates:
            if path.name.casefold() == key or (key == _trimmed(name) and _trimmed(path.name) == key):
                return path
    return None


def run_case(host: dict[str, Any], files: list[Path], front: Path, steps: list[dict[str, Any]],
             case: dict[str, Any], mode: str, timeout: int) -> dict[str, Any] | str:
    with tempfile.TemporaryDirectory(prefix="ak-export-") as scratch:
        root = Path(scratch)
        copies = []
        for path in files:
            sub = root / ("front" if path == front else f"back{len(copies)}")
            sub.mkdir()
            copies.append(Path(shutil.copy2(path, sub / path.name)))
        front_copy = next(c for c in copies if c.parent.name == "front")
        steps_file = root / "steps.json"
        steps_file.write_text(json.dumps(steps, ensure_ascii=False), encoding="utf-8")
        data_file = root / "case.json"
        if case["tables"] is not None:
            data_file.write_text(json.dumps({"tables": case["tables"]}, ensure_ascii=False), encoding="utf-8")
        out_file, pid_file = root / "out.json", root / "access.pid"
        try:
            completed = subprocess.run(
                [host["path"], "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                 str(PACKAGE / "scripts" / "capture_export_output.ps1"),
                 "-Database", str(front_copy), "-Backends", ";".join(str(c) for c in copies if c != front_copy),
                 "-Steps", str(steps_file), "-Data", str(data_file) if case["tables"] is not None else "",
                 "-Out", str(out_file), "-PidFile", str(pid_file), "-Code", mode],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            report.end_process(pid_file)
            return (f"Access did not finish in {timeout}s, most likely held by a dialog; "
                    "its process was closed. Retry with --code strip.")
        if not out_file.is_file():
            return completed.stderr.strip() or completed.stdout.strip() or "no result written"
        return json.loads(out_file.read_text(encoding="utf-8-sig"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture(app_root: Path, procedure: Procedure, cases: list[dict[str, Any]], database: str | None,
            templates: list[Path], code: str, timeout: int) -> int:
    host = report.access_runtime.inspect_access_runtime().get("selected_host") or {}
    if host.get("status") != "READY":
        print(f"No Access host is ready: {host.get('reason') or host.get('status')}", file=sys.stderr)
        return 2
    files = report.mockup.access_files(app_root)
    front = report.front_file(app_root, files, database)
    if front is None:
        print("No supplied Access file under input/access/ holds the procedure"
              + (f" (looked for {database})" if database else "; name it with --database") + ".", file=sys.stderr)
        return 2
    sources = {path.name: _sha(path) for path in files}
    mode, why = report.code_mode(app_root, code)
    record_file = app_root / OUTPUT
    previous = json.loads(record_file.read_text(encoding="utf-8")) if record_file.is_file() else {}
    entries = previous.get("procedures") if isinstance(previous.get("procedures"), list) else []
    index = next((i for i, e in enumerate(entries, 1) if e.get("procedure") == procedure.name), len(entries) + 1)
    folder = SAMPLES / f"export-{index:03d}"
    out_dir = app_root / folder
    out_dir.mkdir(parents=True, exist_ok=True)
    log_lines = [f"PROCEDURE\t{procedure.name}\t{procedure.declared_in}",
                 f"SOURCE\t{front.name}\tsha256 {sources[front.name]}", f"CODE\t{mode}\t{why}",
                 *[f"NOT-REPLAYED\t{line}" for line in procedure.skipped]]
    runs: list[dict[str, Any]] = []
    for case in cases:
        steps = [dict(s) for s in procedure.steps]
        planned: dict[int, dict[str, Any]] = {}
        for step in steps:
            if step["kind"] != "export":
                continue
            target = out_dir / f"{case['id']}-{step['seq']:02d}-{target_name(step)}"
            target.unlink(missing_ok=True)
            template = find_template(app_root, target_name(step), templates) if step["verb"] != "OutputTo" else None
            if template is not None:
                shutil.copy2(template, target)
            step["file"] = str(target)
            planned[step["seq"]] = {"target": target, "template": template}
        payload = run_case(host, files, front, steps, case, mode, timeout)
        if isinstance(payload, str):
            log_lines += [f"CASE\t{case['id']}", f"FAIL\t{payload}"]
            runs.append({"case": case["id"], "kind": case["kind"], "error": payload, "exports": []})
            for item in planned.values():
                item["target"].unlink(missing_ok=True)
            continue
        log_lines += [f"CASE\t{case['id']}", *[str(line) for line in report._listed(payload.get("log"))]]
        results = {int(e.get("seq") or 0): e for e in report._listed(payload.get("exports"))}
        exports = []
        for step in (s for s in steps if s["kind"] == "export"):
            item, got = planned[step["seq"]], results.get(step["seq"]) or {}
            target, template = item["target"], item["template"]
            entry: dict[str, Any] = {
                "seq": step["seq"], "verb": step["verb"], "source": step["source"],
                "path_expression": step["path_expression"], "name": target_name(step),
                "template": template.relative_to(app_root).as_posix() if template and template.is_relative_to(app_root)
                else (str(template) if template else ""),
                "error": str(got.get("error") or ("not reached" if not got else "")),
            }
            if got.get("ran") and target.is_file():
                rows = report._listed(got.get("rows"))
                rows_path = out_dir / f"{case['id']}-{step['seq']:02d}.rows.json"
                rows_path.write_bytes(report.rows_bytes(rows))
                entry.update({
                    "range_dropped": bool(got.get("range_dropped")),
                    "file": target.relative_to(app_root).as_posix(), "sha256": _sha(target),
                    "row_count": len(rows), "fields": report._listed(got.get("fields")),
                    "rows_file": rows_path.relative_to(app_root).as_posix(), "rows_sha256": _sha(rows_path),
                })
                log_lines.append(f"FILE\t{step['seq']}\t{target.name}\t"
                                 + (f"written into {template.name}" if template else "new file")
                                 + (f", without the range {step.get('range')}" if got.get("range_dropped") else ""))
            else:
                target.unlink(missing_ok=True)
            exports.append(entry)
        runs.append({
            "case": case["id"], "kind": case["kind"], "loaded": payload.get("loaded") or {},
            "code_removed": bool(payload.get("stripped")), "modules_removed": report._listed(payload.get("removed")),
            "error": str(payload.get("error") or ""), "exports": exports,
        })
    (out_dir / "capture-log.txt").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    entry = {"procedure": procedure.name, "declared_in": procedure.declared_in, "folder": folder.as_posix(),
             "steps": procedure.steps, "not_replayed": procedure.skipped, "runs": runs}
    if index <= len(entries):
        entries[index - 1] = entry
    else:
        entries.append(entry)
    record = {"schema_version": "1.0", "evidence_class": "OUTPUT_SAMPLE",
              "collected_at": datetime.now(timezone.utc).isoformat(), "source_sha256": sources,
              "procedures": entries}
    record_file.parent.mkdir(parents=True, exist_ok=True)
    record_file.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    written = [e for r in runs for e in r["exports"] if e.get("file")]
    total = sum(len(r["exports"]) for r in runs) or len(procedure.exports) * len(runs)
    print(f"{len(written)} of {total} export(s) written into {out_dir}; record in {record_file}")
    new = sorted({e["name"] for e in written if not e["template"]})
    if new:
        print("  written as new files, no supplied workbook to write into: " + ", ".join(new)
              + " (supply the workbook under input/report-samples/ or pass --template)")
    dropped = sorted({e["name"] for e in written if e.get("range_dropped")})
    if dropped:
        print("  written without the code's sheet range, which needs the existing workbook: " + ", ".join(dropped))
    if any(r.get("code_removed") for r in runs):
        print(f"  the standard modules were removed on the copy ({why})")
    if procedure.skipped:
        print(f"  {len(procedure.skipped)} line(s) not replayed; see capture-log.txt")
    failed = [f"{r['case']}: {r['error'] or 'an export failed'}" for r in runs
              if r["error"] or any(e["error"] for e in r["exports"])]
    for line in failed:
        print(f"  failed {line}")
    return 0 if not failed else 1


def list_procedures(found: list[Procedure]) -> None:
    if not found:
        print("No procedure in the acquired code exports a table or a query.")
        return
    for procedure in found:
        print(f"{procedure.name}  ({procedure.declared_in})")
        for step in procedure.exports:
            print(f"  {step['seq']:>2}. {step['verb']} {step['source']} -> {step['path_expression']}")
        if procedure.skipped:
            print(f"      {len(procedure.skipped)} line(s) not replayed")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--app-root", required=True)
    parser.add_argument("--list", action="store_true", help="Print the exporting procedures; runs nothing.")
    parser.add_argument("--procedure", help="The procedure's name in the code, verbatim.")
    parser.add_argument("--cases", help="JSON file of cases, each replacing named tables' rows on its own copy.")
    parser.add_argument("--database", help="The supplied file holding the procedure, when the bundle does not say.")
    parser.add_argument("--template", action="append", default=[],
                        help="A workbook the export writes into, matched to it by file name.")
    parser.add_argument("--authorize", action="append", default=[])
    parser.add_argument("--code", choices=("auto", "keep", "strip"), default="auto",
                        help="Keep the standard modules on the copy, remove them, or decide from the runtime capture.")
    parser.add_argument("--timeout", type=int, default=600, help="Seconds per case before its Access process is closed.")
    args = parser.parse_args(argv)
    app_root = Path(args.app_root).resolve()
    if not args.list and not args.procedure:
        parser.error("name the procedure with --procedure, or pass --list")
    if not args.list and AUTHORIZATION not in args.authorize:
        print(f"Refused: replaying an export runs the application; pass --authorize {AUTHORIZATION}.",
              file=sys.stderr)
        return 2
    bundle = deriver.newest_bundle(app_root)
    if bundle is None:
        print(f"No acquired bundle under {app_root}; run acquire first.", file=sys.stderr)
        return 2
    found = procedures(fs.definition_records(bundle))
    if args.list:
        list_procedures(found)
        return 0
    procedure = next((p for p in found if p.name == args.procedure), None)
    if procedure is None:
        names = ", ".join(p.name for p in found) or "none"
        print(f"{args.procedure} is not an exporting procedure of the acquired code (found: {names}).",
              file=sys.stderr)
        return 2
    templates = [Path(t).resolve() for t in args.template]
    missing = [str(t) for t in templates if not t.is_file()]
    if missing:
        print("No such template: " + ", ".join(missing), file=sys.stderr)
        return 2
    try:
        cases = report.read_cases(Path(args.cases) if args.cases else None)
    except report.CaseError as exc:
        print(f"Cases unusable: {exc}", file=sys.stderr)
        return 2
    return capture(app_root, procedure, cases, args.database, templates, args.code, args.timeout)


if __name__ == "__main__":
    raise SystemExit(main())
