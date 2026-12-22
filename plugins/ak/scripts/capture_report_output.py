#!/usr/bin/env python3
"""Print a report of the legacy application as its preview shows it, with the rows it printed (A115).

A screen's print button usually opens a report in preview. Parity for that output needs
what the legacy system actually printed, and a design-view screenshot shows field
placeholders, not rows. This runs the report on copies, the way `$ak runtime-view` runs
forms, and keeps two things per case:

- the rendered output, the visual baseline for layout, headings and page breaks:
  `<case>.pdf` where this Access writes PDF (2007 and later), otherwise one capture of the
  preview window per page, `<case>-p001.png`, ... (Access 2003 has no PDF output; its
  preview is what the operator saw). The pages are counted first, each turn is confirmed by
  the report's own page number, and a run that captured fewer pages than the report has fails
  unless `--max-pages` asked for fewer;
- `<case>.rows.json`: the rows its RecordSource returned, as UTF-8 JSON with LF endings
  (a date at midnight written `YYYY-MM-DD`), which the replacement's rows are compared
  with byte for byte by `screen_parity.py`. The group levels, which decide the printed
  order, are kept in the record beside it.

`--cases <file.json>` runs each case on a fresh copy, after replacing the named tables'
rows with the case's:

    {"cases": [{"id": "empty", "kind": "empty", "tables": {"<table>": []}},
               {"id": "two-dates", "kind": "order", "tables": {"<table>": [{"<field>": "..."}]}}]}

so an input written for the replacement runs on the legacy system too: that is what makes
it a fresh case for `screen_parity.py --min-fresh`. A date is written as ISO text, a field the
row leaves out keeps the table's default. Without `--cases` the supplied data is printed
once, as case `supplied`.

Everything runs on copies in a temporary folder: the frontend and every other Access file
under `input/access/` are copied, links whose target has the name of a copy are re-pointed
at it, and the start-up form is removed. Where this host cannot load the application's VBA,
opening a report with a module raises the VBA editor's error dialog, which waits for a
person rather than failing. So `--code auto` (the default) does not try: it keeps the
report's code only when `$ak runtime-view` already ran on this application and the forms'
code loaded, and removes it on the copy otherwise; the record names the event procedures
that went with it. A `NoData` handler is one of them: a stripped report with no rows prints
an empty page where the legacy system shows a message, and `row_count` 0 says so. A dialog
that stays open ends the run after a few seconds: its Access process is closed, the dialog's
own words are the error, and the case is not tried again.

`--open-form <FORM>` opens a form, hidden, before the report, for a report whose code or
controls read `[Forms]![<FORM>]`; `--form-value CONTROL=VALUE` fills one of its controls, and
the record keeps what was filled. Without a value the control is as the form opens it.
`--set-variable NAME=VALUE` gives a public variable of the application a value first, for a
report whose code reads one (a page-break switch, the person signed in).

The preview capture shows the Access window on the desktop. The page turns go to that
window alone, so the machine can be used meanwhile; do not close or minimise Access.

Writes `input/report-samples/runtime/<report-index>/` (outputs, rows and
`capture-log.txt`) and `.ak/extracted/report-output.json` (no row data: counts, hashes,
group levels). Both stay out of version control with the rest of `input/` and `.ak/`.
Needs `access_snapshot_extract`. Windows only.

    python scripts/capture_report_output.py --app-root <APP_ROOT> --report <NAME> \\
        --authorize access_snapshot_extract [--cases cases.json] [--code auto|keep|strip] \\
        [--open-form FORM [--form-value CONTROL=VALUE]] [--max-pages N] \\
        [--set-variable NAME=VALUE]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PACKAGE = Path(__file__).resolve().parents[1]
for _path in (PACKAGE / "scripts", PACKAGE / "contracts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import access_runtime  # noqa: E402
import access_watch  # noqa: E402
import collect_mockup_data as mockup  # noqa: E402
import derive_graph_facts as deriver  # noqa: E402
from capture_runtime_view import VARIABLE_HELP, read_variables, supplied_files, write_state  # noqa: E402

AUTHORIZATION = "access_snapshot_extract"
OUTPUT = Path(".ak") / "extracted" / "report-output.json"
RUNTIME_VIEW = Path(".ak") / "extracted" / "runtime-view.json"
SAMPLES = Path("input") / "report-samples" / "runtime"
CASE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class CaseError(Exception):
    """The cases file cannot be used; nothing is run."""


def read_cases(path: Path | None) -> list[dict[str, Any]]:
    """The cases to run, each `{id, kind, tables}`; one `supplied` case without a file."""
    if path is None:
        return [{"id": "supplied", "kind": "supplied", "tables": None}]
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise CaseError(f"{path}: {exc}") from exc
    cases = data.get("cases") if isinstance(data, dict) else None
    if not isinstance(cases, list) or not cases:
        raise CaseError(f"{path}: expected {{\"cases\": [...]}} with at least one case")
    seen: set[str] = set()
    found = []
    for number, case in enumerate(cases, 1):
        where = f"{path} case {number}"
        if not isinstance(case, dict):
            raise CaseError(f"{where}: not an object")
        ident = str(case.get("id") or "")
        # The id names the output files, so it stays a portable file name.
        if not CASE_ID.match(ident) or ident in seen:
            raise CaseError(f"{where}: id {ident!r} must be unique, 1-64 of A-Z a-z 0-9 _ -")
        seen.add(ident)
        tables = case.get("tables")
        if not isinstance(tables, dict) or not tables:
            raise CaseError(f"{where}: `tables` must name at least one table")
        for table, rows in tables.items():
            if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
                raise CaseError(f"{where}: table {table!r} must be a list of row objects")
        found.append({"id": ident, "kind": str(case.get("kind") or ""), "tables": tables})
    return found


def code_mode(app_root: Path, code: str) -> tuple[str, str]:
    """`keep` or `strip`, and why: `auto` keeps only what a runtime capture proved loads."""
    if code != "auto":
        return code, f"--code {code}"
    try:
        record = json.loads((app_root / RUNTIME_VIEW).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        record = None
    record = record if isinstance(record, dict) else {}
    removed = record.get("code_removed")
    if removed is False:
        return "keep", "the runtime capture loaded the forms' code on this application"
    if removed is True:
        # `--code strip` removes code that may load perfectly well: only `fails` says it does not.
        states = [v.get("status") for v in (record.get("vba") or {}).values() if isinstance(v, dict)]
        if states and "fails" not in states:
            return "strip", ("the runtime capture ran with --code strip, so whether the code loads here is not known; "
                             "pass --code keep to try it")
        return "strip", "the runtime capture could not load the forms' code on this application"
    return "strip", "no runtime capture shows that the application's code loads here"


def rows_bytes(rows: list[dict[str, Any]]) -> bytes:
    """The rows as the file `screen_parity.py` compares: stable, UTF-8, LF."""
    return (json.dumps(rows, ensure_ascii=False, indent=1) + "\n").encode("utf-8")


def _listed(value: Any) -> list[Any]:
    """PowerShell 5.1 writes a one-element array as the element itself."""
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def front_file(app_root: Path, files: list[Path], database: str | None) -> Path | None:
    """The supplied file that holds the report: the one named, else the file behind the
    bundle's forms (the frontend), else the only file supplied."""
    if database:
        named = [p for p in files if p.name == database or p.stem == database]
        return named[0] if named else None
    bundle = deriver.newest_bundle(app_root)
    inventory = bundle / "ui" / "forms" / "inventory.json" if bundle else None
    if inventory is not None and inventory.is_file():
        rows = json.loads(inventory.read_text(encoding="utf-8"))
        for ident in sorted({str(r.get("database_id") or "") for r in rows if isinstance(r, dict)}):
            found = mockup.database_file(app_root, ident, files)
            if found is not None:
                return found
    return files[0] if len(files) == 1 else None


def resolve_backends(specs: list[str], app_root: Path, files: list[Path], front: Path) -> dict[str, Path]:
    """`--backend KEY=FILE` as {KEY: the supplied file}.

    KEY is a linked table's name, or the file name its link points at; FILE is one of the
    supplied files other than the frontend, by name or by a path ending the way its path under
    the application root does. A link is re-pointed at a supplied file by the file name its link
    names, which is not enough when two supplied files carry one name or a link must go to a
    file of another name.
    """
    pins: dict[str, Path] = {}
    candidates = [p for p in files if p != front]
    for spec in specs:
        key, sep, value = spec.partition("=")
        key, value = key.strip(), value.strip()
        if not sep or not key or not value:
            raise CaseError(f"--backend {spec!r}: expected KEY=FILE (a table or file name the link has, and a supplied file)")
        wanted = value.replace("\\", "/").casefold()
        found = []
        for path in candidates:
            try:
                shown = path.relative_to(app_root).as_posix()
            except ValueError:
                shown = path.as_posix()
            if path.name.casefold() == wanted or ("/" + shown.casefold()).endswith("/" + wanted.lstrip("/")):
                found.append(path)
        if not found:
            raise CaseError(f"--backend {spec!r}: no supplied file matches {value!r} (supplied backends: "
                            + (", ".join(p.name for p in candidates) or "none") + ")")
        if len(found) > 1:
            raise CaseError(f"--backend {spec!r}: {value!r} matches {len(found)} supplied files ("
                            + ", ".join(str(p) for p in found) + "); give a longer path")
        pins[key] = found[0]
    return pins


def similar_backends(files: list[Path], front: Path) -> list[list[Path]]:
    """Groups of two or more supplied backends that read as one master: the same file name once
    the extension and the digits ending the stem (a year, a copy number) are taken off, so
    `master.mdb` and `master2003.mdb` are one group. A link is re-pointed by exact file name, and
    when the name it has is one of such a group the match cannot tell which file was meant."""
    groups: dict[str, list[Path]] = {}
    for path in files:
        if path != front:
            groups.setdefault(re.sub(r"\d+$", "", path.stem).casefold(), []).append(path)
    return [paths for _stem, paths in sorted(groups.items()) if len(paths) > 1]


def write_pins(root: Path, pins: dict[str, Path], files: list[Path], copies: list[Path], front: Path) -> str:
    """`root/pins.json` for `-Pins`: {"pins": {KEY: the case's copy of that file}, "groups": [{"files":
    [copies that read as one master]}]}; '' when there is nothing to say."""
    copy_of = dict(zip(files, copies))
    groups = [{"files": [str(copy_of[p]) for p in paths]} for paths in similar_backends(files, front)]
    if not pins and not groups:
        return ""
    target = root / "pins.json"
    target.write_text(json.dumps({"pins": {key: str(copy_of[path]) for key, path in pins.items()}, "groups": groups},
                                 ensure_ascii=False), encoding="utf-8")
    return str(target)


AMBIGUOUS = "ambiguous link"
BACKEND_HELP = ("Re-point a link at a named supplied backend: KEY is a linked table's name or the file name its "
                "link has, FILE a supplied file. Repeatable. Needed when supplied files read as one master "
                "(master.mdb and master2003.mdb: the run stops on that) or a link must go to a file of another name.")


def read_form_values(specs: list[str], form: str | None) -> dict[str, str]:
    """`--form-value CONTROL=VALUE` as {control: value}; only with a form to write them in."""
    if specs and not form:
        raise CaseError("--form-value needs --open-form: name the form that holds the control")
    values: dict[str, str] = {}
    for spec in specs:
        control, sep, value = spec.partition("=")
        if not sep or not control.strip():
            raise CaseError(f"--form-value {spec!r}: expected CONTROL=VALUE")
        values[control.strip()] = value
    return values


def missing_pages(run: dict[str, Any], max_pages: int) -> int:
    """How many pages of the preview the run should have captured and did not."""
    if run.get("output_kind") != "preview-png":
        return 0
    total = int(run.get("pages_total") or 0)
    wanted = min(total, max_pages) if max_pages > 0 else total
    return max(0, wanted - int(run.get("pages_captured") or 0))


def run_case(host: dict[str, Any], files: list[Path], front: Path, report: str, case: dict[str, Any],
             out_dir: Path, mode: str, timeout: int, pins: dict[str, Path] | None = None,
             form: str | None = None, form_values: dict[str, str] | None = None,
             max_pages: int = 0, variables: dict[str, str] | None = None) -> dict[str, Any] | str:
    """One case on its own copies; the PowerShell side's result, or why there is none."""
    for old in [*out_dir.glob(f"{case['id']}.pdf"), *out_dir.glob(f"{case['id']}-p*.png")]:
        old.unlink()
    # An Access process just closed can hold its lock file a moment longer than the run.
    with tempfile.TemporaryDirectory(prefix="ak-report-", ignore_cleanup_errors=True) as scratch:
        root = Path(scratch)
        copies = []
        for path in files:
            sub = root / ("front" if path == front else f"back{len(copies)}")
            sub.mkdir()
            copies.append(Path(shutil.copy2(path, sub / path.name)))
        front_copy = next(c for c in copies if c.parent.name == "front")
        pins_file = write_pins(root, pins or {}, files, copies, front)
        data_file = root / "case.json"
        if case["tables"] is not None:
            data_file.write_text(json.dumps({"tables": case["tables"]}, ensure_ascii=False), encoding="utf-8")
        out_file, pid_file = root / "out.json", root / "access.pid"
        values_file = root / "form.json"
        if form_values:
            values_file.write_text(json.dumps(form_values, ensure_ascii=False), encoding="utf-8")
        printed, ended = access_watch.run_watched(
            [host["path"], "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             str(PACKAGE / "scripts" / "capture_report_output.ps1"),
             "-Database", str(front_copy), "-Backends", ";".join(str(c) for c in copies if c != front_copy),
             "-Report", report, "-Data", str(data_file) if case["tables"] is not None else "",
             "-OutDir", str(out_dir), "-Case", case["id"], "-Out", str(out_file),
             "-PidFile", str(pid_file), "-Code", mode, "-Pins", pins_file,
             "-OpenForm", form or "", "-FormValues", str(values_file) if form_values else "",
             "-MaxPages", str(max_pages), "-State", write_state(root, variables)], pid_file, timeout)
        payload = None
        if out_file.is_file():
            try:
                payload = json.loads(out_file.read_text(encoding="utf-8-sig"))
            except ValueError:
                payload = None
        if ended:
            # What was read before the dialog is kept; the error says why the rest is missing.
            why = f"{ended}; its Access process was closed"
            return {**payload, "error": why, "held": True} if isinstance(payload, dict) else {"error": why, "held": True}
        return payload if isinstance(payload, dict) else (printed or "no result written")


def capture(app_root: Path, report: str, cases: list[dict[str, Any]], database: str | None,
            code: str, timeout: int, backends: list[str] | None = None, form: str | None = None,
            form_values: dict[str, str] | None = None, max_pages: int = 0,
            variables: dict[str, str] | None = None) -> int:
    host = access_runtime.inspect_access_runtime().get("selected_host") or {}
    if host.get("status") != "READY":
        print(f"No Access host is ready: {host.get('reason') or host.get('status')}", file=sys.stderr)
        return 2
    files = mockup.access_files(app_root)
    front = front_file(app_root, files, database)
    if front is None:
        print("No supplied Access file under input/access/ holds the report"
              + (f" (looked for {database})" if database else "; name it with --database") + ".", file=sys.stderr)
        return 2
    # The manifest may name a front end outside input/access/: it is copied like the others.
    files = supplied_files(front, files)
    try:
        pins = resolve_backends(backends or [], app_root, files, front)
    except CaseError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    sources = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in files}
    mode, why = code_mode(app_root, code)
    record_file = app_root / OUTPUT
    previous = json.loads(record_file.read_text(encoding="utf-8")) if record_file.is_file() else {}
    reports = previous.get("reports") if isinstance(previous.get("reports"), list) else []
    # A report keeps its folder across runs: the index is its place in the record.
    index = next((i for i, r in enumerate(reports, 1) if r.get("report") == report), len(reports) + 1)
    folder = SAMPLES / f"report-{index:03d}"
    out_dir = app_root / folder
    out_dir.mkdir(parents=True, exist_ok=True)
    log_lines = [f"REPORT\t{report}", f"SOURCE\t{front.name}\tsha256 {sources[front.name]}", f"CODE\t{mode}\t{why}"]
    runs: list[dict[str, Any]] = []
    record_source, group_levels = "", []
    for case in cases:
        payload = run_case(host, files, front, report, case, out_dir, mode, timeout, pins, form, form_values, max_pages,
                           variables)
        # One retry, recorded: back-to-back runs occasionally fail to open the fresh copy
        # (DAO "Not a valid password"), and the same case then runs clean. An ambiguous link
        # is no such error, and neither is a dialog: a second run stops at the same place.
        if isinstance(payload, str) or (payload.get("error") and not payload.get("held")
                                        and not str(payload["error"]).startswith(AMBIGUOUS)):
            first = payload if isinstance(payload, str) else str(payload.get("error"))
            log_lines.append(f"RETRY\t{case['id']}\t{first.splitlines()[0] if first else ''}")
            payload = run_case(host, files, front, report, case, out_dir, mode, timeout, pins, form, form_values, max_pages,
                           variables)
        if isinstance(payload, str):
            log_lines += [f"CASE\t{case['id']}", f"FAIL\t{payload}"]
            runs.append({"case": case["id"], "kind": case["kind"], "error": payload})
            continue
        rows, fields = _listed(payload.get("rows")), _listed(payload.get("fields"))
        rows_path = out_dir / f"{case['id']}.rows.json"
        rows_path.unlink(missing_ok=True)
        # No field was read when the run stopped before its rows: that is not a report with no rows.
        if fields:
            rows_path.write_bytes(rows_bytes(rows))
        outputs = [out_dir / str(name) for name in _listed(payload.get("files")) if (out_dir / str(name)).is_file()]
        log_lines += [f"CASE\t{case['id']}", *[str(line) for line in _listed(payload.get("log"))]]
        if payload.get("held"):
            log_lines.append(f"HELD\t{case['id']}\t{payload['error']}")
        run = {
            "case": case["id"],
            "kind": case["kind"],
            "loaded": payload.get("loaded") or {},
            "row_count": len(rows) if fields else None,
            "fields": fields,
            "rows_file": rows_path.relative_to(app_root).as_posix() if fields else "",
            "rows_sha256": hashlib.sha256(rows_path.read_bytes()).hexdigest() if fields else "",
            "output_kind": str(payload.get("output_kind") or ""),
            "outputs": [{"file": p.relative_to(app_root).as_posix(), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                        for p in outputs],
            "pages_total": int(payload.get("pages_total") or 0),
            "pages_captured": int(payload.get("pages_captured") or 0),
            "form": {"name": form, "values": payload.get("form") or {}} if form else None,
            "variables": variables or {},
            "code_removed": bool(payload.get("stripped")),
            "procedures_removed": _listed(payload.get("removed")),
            "error": str(payload.get("error") or ""),
        }
        short = missing_pages(run, max_pages)
        if short:
            log_lines.append(f"MISSING\t{case['id']}\t{short} page(s) of {run['pages_total']}")
            run["error"] = run["error"] or f"{short} of {run['pages_total']} page(s) not captured"
        runs.append(run)
        record_source = record_source or str(payload.get("record_source") or "")
        group_levels = group_levels or _listed(payload.get("group_levels"))
    (out_dir / "capture-log.txt").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    entry = {"report": report, "folder": folder.as_posix(), "record_source": record_source,
             "group_levels": group_levels, "runs": runs}
    if index <= len(reports):
        reports[index - 1] = entry
    else:
        reports.append(entry)
    record = {
        "schema_version": "1.0",
        "evidence_class": "OUTPUT_SAMPLE",
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "source_sha256": sources,
        "reports": reports,
    }
    record_file.parent.mkdir(parents=True, exist_ok=True)
    record_file.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    failed = [r["case"] for r in runs if r["error"] or not r.get("outputs")]
    print(f"{len(runs) - len(failed)} of {len(runs)} case(s) printed into {out_dir}; record in {record_file}")
    removed = sorted({p for r in runs for p in r.get("procedures_removed", [])})
    if any(r.get("code_removed") for r in runs):
        print("  the report's code was removed on the copy (" + why + ")"
              + (f"; procedures that went with it: {', '.join(removed)}" if removed else ""))
    for run in runs:
        total, got = run.get("pages_total") or 0, run.get("pages_captured") or 0
        if total:
            print(f"  {run['case']}: {got} of {total} page(s)"
                  + (f" (--max-pages {max_pages})" if 0 < max_pages < total else ""))
    empty = [r["case"] for r in runs if r.get("row_count") == 0 and not r["error"]]
    if empty:
        print(f"  no rows in: {', '.join(empty)} (the legacy system may show a message instead of printing; "
              "or a link was re-pointed at the wrong supplied backend: see the RELINK lines of capture-log.txt "
              "and name the file with --backend)")
    if failed:
        reasons = "; ".join(f"{r['case']}: {r['error'] or 'no output'}" for r in runs if r["case"] in failed)
        print(f"  {len(failed)} incomplete or not printed: {reasons}; see capture-log.txt")
    return 0 if not failed else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--app-root", required=True)
    parser.add_argument("--report", required=True, help="The report's name in the Access file, verbatim.")
    parser.add_argument("--cases", help="JSON file of cases, each replacing named tables' rows on its own copy.")
    parser.add_argument("--database", help="The supplied file holding the report, when the bundle does not say.")
    parser.add_argument("--authorize", action="append", default=[])
    parser.add_argument("--code", choices=("auto", "keep", "strip"), default="auto",
                        help="Keep the report's code-behind on the copy, remove it, or decide from the runtime capture (auto).")
    parser.add_argument("--backend", action="append", default=[], metavar="KEY=FILE",
                        help=BACKEND_HELP)
    parser.add_argument("--open-form", help="A form to open, hidden, before the report: its code or controls read it.")
    parser.add_argument("--form-value", action="append", default=[], metavar="CONTROL=VALUE",
                        help="Fill one control of the --open-form form. Repeatable.")
    parser.add_argument("--set-variable", action="append", default=[], metavar="NAME=VALUE", help=VARIABLE_HELP)
    parser.add_argument("--max-pages", type=int, default=0, help="Capture only the first N pages (default: all of them).")
    parser.add_argument("--timeout", type=int, default=600,
                        help="Seconds per case before its Access process is closed; a dialog ends it sooner.")
    args = parser.parse_args(argv)
    if AUTHORIZATION not in args.authorize:
        print(f"Refused: printing runs the application; pass --authorize {AUTHORIZATION}.", file=sys.stderr)
        return 2
    try:
        cases = read_cases(Path(args.cases) if args.cases else None)
        form_values = read_form_values(args.form_value, args.open_form)
        variables = read_variables(args.set_variable)
    except (CaseError, ValueError) as exc:
        print(f"Not run: {exc}", file=sys.stderr)
        return 2
    return capture(Path(args.app_root).resolve(), args.report, cases, args.database, args.code, args.timeout,
                   args.backend, args.open_form, form_values, args.max_pages, variables)


if __name__ == "__main__":
    raise SystemExit(main())
