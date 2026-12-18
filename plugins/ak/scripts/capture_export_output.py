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
        --authorize access_snapshot_extract [--cases cases.json] [--template FILE] [--code auto|keep|strip] \\
        [--backend KEY=FILE]

A table link is re-pointed at the supplied backend whose file name its target has. Supplied backends
that read as one master (`master.mdb` and `master2003.mdb`: the same name without the digits ending
it) make that ambiguous, and the run stops on it; `--backend KEY=FILE` (KEY: the linked table's name
or the file name its link has) names the file for a link, and also sends a link to a backend of
another name. An export that writes 0 rows is reported, since a wrong backend shows
as nothing else.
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
from export_calls import Procedure, procedures, target_name  # noqa: E402,F401  (read by tests)

AUTHORIZATION = report.AUTHORIZATION
OUTPUT = Path(".ak") / "extracted" / "export-output.json"
SAMPLES = report.SAMPLES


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
             case: dict[str, Any], mode: str, timeout: int, pins: dict[str, Path] | None = None) -> dict[str, Any] | str:
    with tempfile.TemporaryDirectory(prefix="ak-export-") as scratch:
        root = Path(scratch)
        copies = []
        for path in files:
            sub = root / ("front" if path == front else f"back{len(copies)}")
            sub.mkdir()
            copies.append(Path(shutil.copy2(path, sub / path.name)))
        front_copy = next(c for c in copies if c.parent.name == "front")
        pins_file = report.write_pins(root, pins or {}, files, copies, front)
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
                 "-Out", str(out_file), "-PidFile", str(pid_file), "-Code", mode, "-Pins", pins_file],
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
            templates: list[Path], code: str, timeout: int, backends: list[str] | None = None) -> int:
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
    try:
        pins = report.resolve_backends(backends or [], app_root, files, front)
    except report.CaseError as exc:
        print(str(exc), file=sys.stderr)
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
        payload = run_case(host, files, front, steps, case, mode, timeout, pins)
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
    empty = sorted({f"{r['case']}/{e['name']}" for r in runs for e in r["exports"] if e.get("file") and not e["row_count"]})
    if empty:
        print("  exported 0 rows: " + ", ".join(empty) + ". An empty source is not an error to Access. If the source reads "
              "a linked table, the link may have been re-pointed at the wrong supplied backend: check the RELINK lines "
              "of capture-log.txt, and name the file with --backend <table or file name>=<supplied file>")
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
    parser.add_argument("--backend", action="append", default=[], metavar="KEY=FILE", help=report.BACKEND_HELP)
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
    return capture(app_root, procedure, cases, args.database, templates, args.code, args.timeout, args.backend)


if __name__ == "__main__":
    raise SystemExit(main())
