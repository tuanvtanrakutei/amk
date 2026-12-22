#!/usr/bin/env python3
"""Capture every form as it runs, and read what each control shows at runtime (A93).

A design-view capture shows a list as one row and no data; a runtime mockup drawn from
definitions is only as faithful as the rules that draw it. This runs the application on
copies and opens each form the way an operator would - in the view it opens in - so the
two can be compared: `$ak wireframes --check-runtime` reports how far the mockup agrees.

What it does, in order, all on copies in a temporary folder:

- the frontend (wherever the manifest names it) and every other Access file under
  `input/access/` are copied, each copy is checked against its source's SHA-256 before
  anything opens it, and a linked table whose target has the name of a copy is re-pointed
  at it, so the application reads the supplied data wherever production keeps it (a
  mapped drive, a share);
- the start-up form is removed, so the application's own start-up code does not run;
- the Access window is maximised, and each form opens in its default view (a datasheet as
  a datasheet). A form that opens minimised is restored. A form whose controls (or
  datasheet columns) reach past its window is maximised, or a pop-up widened, and if it is
  still wider than the screen it is captured again after moving the focus right, as
  `form-NNN-2.png` and on, each part's range in the log. The same is done down the form: its
  header, its controls and its footer against the window's height. What no part shows, across
  or down, is logged as `CUT` and fails the run: a cut capture never passes silently. The window is captured
  with any pop-up form drawn where it sits, and each control's runtime properties are read
  (visibility, enabled, geometry, colours, back style, border and effect, font size and
  weight, conditional formats, column width and order); where the bundle names no control,
  the open form's own are read;
- whether a form has a module is read from the copy (SaveAsText), not from the bundle,
  whose form text can stop short of `CodeBehindForm`. With `--code auto` (the default), if
  this host cannot load the application's VBA - the first form with a module is cancelled
  on opening - every form's code-behind and code-calling event properties are removed on
  the copy before capturing: through SaveAsText / LoadFromText, and where that fails, by
  setting HasModule off in design view. The result records which forms lost it, by which
  route, why any could not, and which opening procedures (`Form_Open`, `Form_Load`,
  `Form_Activate`, `Form_Current`) went with it: a capture of such a form shows what its
  definition and data show, not what that code would have changed. `--code keep` never
  removes it; `--code strip` always does, and the record then says `untested`, not that the
  code fails;
- `--exclude-form <NAME>` (repeatable) leaves a form unopened: one whose opening code starts
  an import, asks for a file or reaches a drive. `--strip-form <NAME>` still captures such a
  form, without its code. The others keep theirs;
- a form held by a dialog fails alone: its Access process is closed after a few seconds, the
  dialog's own words are its error, and the remaining forms run on a fresh copy;
- `--set-variable NAME=VALUE` (repeatable) gives a public variable of the application a value
  before each form opens, for a form that reads what a sign-in form would have set. The record
  keeps the values: say in the phase document that they were set, not observed.

Writes `input/screenshots/runtime/` (one PNG per form, by index, and `capture-log.txt`
mapping each to its form) and `.ak/extracted/runtime-view.json` (properties only, no
row of data). Needs `access_snapshot_extract`. Windows only.

    python scripts/capture_runtime_view.py --app-root <APP_ROOT> \\
        --authorize access_snapshot_extract [--code auto|keep|strip] [--exclude-form NAME] [--strip-form NAME] \\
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
import time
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
import generate_catalogues as catalogues  # noqa: E402
import wireframe  # noqa: E402

AUTHORIZATION = "access_snapshot_extract"
OUTPUT = Path(".ak") / "extracted" / "runtime-view.json"
SHOTS = Path("input") / "screenshots" / "runtime"
OPENING = re.compile(r"^\s*(?:Private|Public)?\s*Sub\s+(Form_(?:Open|Load|Activate|Current))\s*\(", re.I | re.M)
# DoCmd.OpenForm views: acNormal opens a single or continuous form; a datasheet is acFormDS.
VIEW_NORMAL, VIEW_DATASHEET = 0, 3


def form_controls(rows: list[Any]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """The bundle's controls per (database, form name). A report can carry a form's name, and
    its controls are not the form's."""
    return {(str(r.get("database_id") or ""), str(r.get("object") or "")): r.get("controls") or []
            for r in rows if isinstance(r, dict) and str(r.get("kind") or "form") == "form"}


def requests_for(forms: list[dict[str, Any]],
                 controls: dict[tuple[str, str], list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """What the capture needs per form: its name, the view it opens in, whether it has a
    module, the opening procedures that module holds, and the controls to read."""
    found = []
    for number, form in enumerate(forms, 1):
        text = str(form.get("text") or "")
        name = str(form.get("name") or "")
        code = wireframe.CODE_BEHIND.split(text, 1)[1] if wireframe.CODE_BEHIND.search(text) else ""
        names = [str(c.get("name") or "") for c in controls.get((str(form.get("database_id") or ""), name), [])
                 if c.get("name")]
        if not names:
            names = list(wireframe.definitions(text))
        found.append({
            "name": name,
            # The capture's file number, the same whichever forms a run leaves out.
            "index": number,
            "database": str(form.get("database_id") or ""),
            "view": VIEW_DATASHEET if wireframe.form_mode(text)["view"] == "datasheet" else VIEW_NORMAL,
            "has_module": bool(code.strip()),
            "opening": sorted(set(OPENING.findall(code))),
            "controls": names,
        })
    return found


def with_id(line: str, ids: dict[str, str]) -> str:
    """`OK<tab>form<tab>name<tab>file`, with the form's F- id appended when it has one."""
    cells = line.split("\t")
    if len(cells) >= 4 and cells[0] == "OK" and cells[1] == "form" and ids.get(cells[2]):
        return line + "\t" + ids[cells[2]]
    return line


def supplied_files(front: Path, files: list[Path]) -> list[Path]:
    """The front end first, then every other supplied Access file. The manifest may name a
    front end outside `input/access/` (`init --source` puts it under `input/`): it is
    copied with the others either way, and only once."""
    return [front, *(p for p in files if p.resolve() != front.resolve())]


def code_state(stripped: bool, vba: dict[str, dict[str, str]]) -> bool | None:
    """The record's `code_removed`: True when code was removed on a copy, False only when the
    forms' code was seen to run here, None when no form with code was opened to find out.
    `$ak report-output` keeps a report's code only on False."""
    if stripped:
        return True
    if vba and all(state.get("status") == "loads" for state in vba.values()):
        return False
    return None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _listed(value: Any) -> list[Any]:
    """PowerShell 5.1 writes a one-element array as the element itself."""
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


VARIABLE_HELP = ("Give a public variable of the application a value before anything opens, as its sign-in "
                 "would. A number, or text (in double quotes to force text). Repeatable.")
VARIABLE = re.compile(r"[^\W\d]\w*")
NUMBER = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+)?")


def read_variables(specs: list[str]) -> dict[str, str]:
    """`--set-variable NAME=VALUE` as {name: the value as a VBA literal}.

    A plain number is a number; anything else is text, and so is a value in double quotes."""
    found: dict[str, str] = {}
    for spec in specs:
        name, sep, value = spec.partition("=")
        name = name.strip()
        if not sep or not VARIABLE.fullmatch(name) or any(c in value for c in "\r\n"):
            raise ValueError(f"--set-variable {spec!r}: expected NAME=VALUE, NAME a public variable of the application")
        if len(value) >= 2 and value[0] == value[-1] == '"':
            value = value[1:-1]
        elif NUMBER.fullmatch(value):
            found[name] = value
            continue
        found[name] = '"' + value.replace('"', '""') + '"'
    return found


def write_state(root: Path, variables: dict[str, str] | None) -> str:
    """The module `-State` loads, or '' without variables. Option Explicit makes a name the
    application does not declare an error instead of a new variable nobody reads."""
    if not variables:
        return ""
    lines = ["Option Compare Database", "Option Explicit", "", "Public Sub AkSetState()",
             *[f"  {name} = {value}" for name, value in variables.items()], "End Sub", ""]
    target = root / "state.txt"
    target.write_bytes("\r\n".join(lines).encode("utf-8"))
    return str(target)


def run_forms(host: dict[str, Any], supplied: list[Path], requests: list[dict[str, Any]], out_dir: Path,
              code: str, timeout: float, variables: dict[str, str] | None = None) -> tuple[dict[str, Any] | None, str]:
    """One Access run over these forms on fresh copies: (its result, why it was ended or failed)."""
    with tempfile.TemporaryDirectory(prefix="ak-runtime-", ignore_cleanup_errors=True) as scratch:
        root = Path(scratch)
        copies = []
        for number, path in enumerate(supplied):
            folder = root / ("front" if number == 0 else f"back{number}")
            folder.mkdir()
            copy = Path(shutil.copy2(path, folder / path.name))
            # Only a copy proven identical is ever opened; the original never is.
            if _sha256(copy) != _sha256(path):
                return None, f"The copy of {path.name} does not match its source; nothing was opened."
            copies.append(copy)
        request_file, out_file, pid_file = root / "requests.json", root / "out.json", root / "access.pid"
        request_file.write_text(json.dumps(requests, ensure_ascii=False), encoding="utf-8")
        printed, ended = access_watch.run_watched(
            [host["path"], "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             str(PACKAGE / "scripts" / "capture_runtime_view.ps1"),
             "-Database", str(copies[0]), "-Backends", ";".join(str(c) for c in copies[1:]),
             "-Requests", str(request_file), "-OutDir", str(out_dir), "-Out", str(out_file), "-Code", code,
             "-PidFile", str(pid_file), "-State", write_state(root, variables)], pid_file, timeout)
        if not out_file.is_file():
            return None, ended or printed or "no result written"
        return json.loads(out_file.read_text(encoding="utf-8-sig")), ended


def capture_database(host: dict[str, Any], supplied: list[Path], mine: list[dict[str, Any]], out_dir: Path,
                     code: str, timeout: float, run: Any = None,
                     variables: dict[str, str] | None = None) -> dict[str, Any]:
    """Every form of one database, over as many runs as its dialogs make necessary.

    A dialog ends the run that met it. The form it held fails with the dialog's words, and the
    forms after it go on in a new run. When the dialog came up while the code was being tried
    (`--code auto`), it answers the question instead: a compile error means the code does not
    load here, anything else means it ran."""
    run = run or run_forms
    ends = time.monotonic() + timeout
    left, forms, log = list(mine), [], []
    vba, reason, stripped, error = "untested", "", False, ""
    while left:
        payload, ended = run(host, supplied, left, out_dir, code, max(1.0, ends - time.monotonic()), variables)
        if payload is None:
            error = ended
            break
        log += [str(line) for line in _listed(payload.get("log"))]
        if payload.get("vba") in ("loads", "fails"):
            vba, reason = str(payload["vba"]), str(payload.get("vba_reason") or "")
        stripped = stripped or bool(payload.get("stripped"))
        held = ended.startswith("held by")
        if payload.get("setting") and ended:
            # No form is at fault, and every later one would stop at the same place.
            error = f"setting the variables: {ended}"
            break
        if payload.get("probing"):
            if not held or code != "auto":
                error = ended or f"stopped while trying the code of {payload['probing']}"
                break
            code = "strip" if access_watch.is_compile_error(ended) else "keep"
            vba, reason = ("fails" if code == "strip" else "loads"), ended
            log.append(f"PROBE\t{payload['probing']}\t{ended}")
            continue
        done = _listed(payload.get("forms"))
        if ended and done:
            done[-1]["error"] = ended
            log.append(f"HELD\tform\t{done[-1].get('name')}\t{ended}")
        forms += done
        if not ended:
            break
        names = {str(f.get("name")) for f in done}
        rest = [r for r in left if r["name"] not in names]
        # The time is up, or the run got nowhere: going on would not end.
        if not held or len(rest) == len(left):
            error = ended
            break
        left = rest
        # What the first run found out about the code holds for the next one.
        if code == "auto" and vba != "untested":
            code = "keep" if vba == "loads" else "strip"
    if code != "strip" and any(f.get("has_module") and not f.get("code_removed") and not f.get("error") for f in forms):
        vba = "loads"
    return {"forms": forms, "log": log, "vba": vba, "vba_reason": reason, "stripped": stripped, "error": error}


def capture(app_root: Path, code: str, timeout: int, exclude: list[str] | None = None,
            strip: list[str] | None = None, variables: dict[str, str] | None = None) -> int:
    bundle = deriver.newest_bundle(app_root)
    if bundle is None:
        print("No acquisition bundle; run `$ak acquire` first.", file=sys.stderr)
        return 2
    inventory = json.loads((bundle / "ui" / "forms" / "inventory.json").read_text(encoding="utf-8"))
    forms = [row for row in inventory if isinstance(row, dict) and row.get("text")
             and str(row.get("kind") or "form") == "form"]
    if not forms:
        print("No form in the bundle carries definition text; nothing to capture.", file=sys.stderr)
        return 2
    controls_file = bundle / "ui" / "controls.json"
    rows = json.loads(controls_file.read_text(encoding="utf-8")) if controls_file.is_file() else []
    wanted = requests_for(forms, form_controls(rows))
    excluded = sorted(set(exclude or []))
    uncoded = sorted(set(strip or []))
    unknown = sorted({*excluded, *uncoded} - {r["name"] for r in wanted})
    if unknown:
        print(f"--exclude-form / --strip-form: no such form in the bundle: {', '.join(unknown)}", file=sys.stderr)
        return 2
    wanted = [{**r, "strip": r["name"] in uncoded} for r in wanted if r["name"] not in excluded]
    host = access_runtime.inspect_access_runtime().get("selected_host") or {}
    if host.get("status") != "READY":
        print(f"No Access host is ready: {host.get('reason') or host.get('status')}", file=sys.stderr)
        return 2
    files = mockup.access_files(app_root)
    out_dir = app_root / SHOTS
    out_dir.mkdir(parents=True, exist_ok=True)
    # Every capture in the folder belongs to the record this run writes.
    for old in out_dir.glob("form-*.png"):
        old.unlink()
    captured: list[dict[str, Any]] = []
    stripped_any = False
    vba: dict[str, dict[str, str]] = {}
    log_lines: list[str] = [f"EXCLUDED\tform\t{name}" for name in excluded]
    stopped: list[str] = []
    sources: dict[str, str] = {}
    for database in sorted({r["database"] for r in wanted}):
        front = mockup.database_file(app_root, database, files)
        if front is None:
            print(f"No supplied file for database {database or '(unnamed)'}; skipped.", file=sys.stderr)
            continue
        mine = [r for r in wanted if r["database"] == database]
        supplied = supplied_files(front, files)
        for path in supplied:
            sources[path.name] = _sha256(path)
        result = capture_database(host, supplied, mine, out_dir, code, timeout, variables=variables)
        log_lines += [f"SOURCE\t{front.name}\tsha256 {sources[front.name]}", *result["log"]]
        stripped_any = stripped_any or result["stripped"]
        vba[database or front.name] = {"status": result["vba"], "reason": result["vba_reason"]}
        captured += [settle(entry) for entry in result["forms"]]
        if result["error"]:
            stopped.append(f"{front.name}: {result['error']}")
            log_lines.append(f"STOPPED\t{front.name}\t{result['error']}")
        done = {str(entry.get("name")) for entry in result["forms"]}
        for request in mine:
            if request["name"] not in done:
                captured.append(settle({"name": request["name"], "error": "not reached: " + (result["error"] or "the run ended early")}))
    # A reader looks a capture up by its F- id: append it where the phase register has one.
    ids = catalogues.screen_indices(app_root / "output") if (app_root / "output").is_dir() else {}
    log_lines = [with_id(line, ids) for line in log_lines]
    (out_dir / "capture-log.txt").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    record = {
        "schema_version": "1.0",
        "evidence_class": "SCREENSHOT",
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "bundle": bundle.name,
        "source_sha256": sources,
        "code_requested": code,
        "excluded": excluded,
        "variables": variables or {},
        "code_removed": code_state(stripped_any, vba),
        "vba": vba,
        "forms": captured,
    }
    target = app_root / OUTPUT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ok = [f for f in captured if not f.get("error")]
    failed = [f["name"] for f in captured if f.get("error")]
    changed = [f["name"] for f in captured if f.get("opening_removed")]
    kept = [f"{f['name']} ({f['strip_error']})" for f in captured if f.get("strip_error")]
    parted = [f"{f['name']} ({len(f['parts'])} parts)" for f in captured if len(f.get("parts") or []) > 1]
    cut = [f for f in captured if f.get("cut")]
    print(f"captured {len(ok)} of {len(captured)} form(s) into {out_dir}; properties in {target}")
    for name, state in vba.items():
        if state["status"] == "fails":
            print(f"  this host cannot load the VBA of {name} ({state['reason']}): code-behind was removed on the copy"
                  + (f"; opening code that may change what is shown went with it on: {', '.join(changed)}" if changed else ""))
    if kept:
        print(f"  code could not be removed from {len(kept)}: {'; '.join(kept)}")
    if parted:
        print(f"  larger than the screen, captured in parts: {', '.join(parted)}")
    for form in cut:
        for size, way in ((form.get("width") or {}, "across"), (form.get("height") or {}, "down")):
            if _short(size):
                print(f"  CUT: {form['name']} shows {size.get('covered')} of {size.get('extent')} twips {way}; "
                      "the rest is in no capture")
    unread = [f"{f['name']} ({len(f['unread'])} of {len(f['controls'])})" for f in captured if f.get("unread")]
    if unread:
        print(f"  controls the bundle names that the open form does not have: {', '.join(unread)}")
    if variables:
        print("  set before each form, not observed: " + ", ".join(f"{k} = {v}" for k, v in variables.items()))
    if excluded:
        print(f"  left out by --exclude-form: {', '.join(excluded)}")
    for line in stopped:
        print(f"  stopped: {line}")
    if failed:
        print(f"  {len(failed)} could not be opened: {', '.join(failed)}; see capture-log.txt")
    return 0 if not failed and not cut else 1


def _short(size: dict[str, Any]) -> bool:
    """Whether what the captures cover stops short of what the form holds, one way."""
    return bool(size) and int(size.get("covered") or 0) < int(size.get("extent") or 0)


def settle(entry: dict[str, Any]) -> dict[str, Any]:
    """One form as the PowerShell side reported it, with PowerShell 5.1's one-element arrays
    made lists again and the opening procedures that went with removed code named."""
    for key in ("controls", "parts", "notes", "opening"):
        entry[key] = _listed(entry.get(key))
    entry["code_removed"] = bool(entry.get("code_removed"))
    entry["opening_removed"] = entry["opening"] if entry["code_removed"] else []
    # A form is cut when what its captures cover stops short of its controls' extent.
    entry["cut"] = _short(entry.get("width") or {}) or _short(entry.get("height") or {})
    # Every property of a control the open form does not have reads as an error.
    entry["unread"] = [] if entry.get("error") else [
        str(c.get("name")) for c in entry["controls"] if isinstance(c, dict) and c.get("ControlType") == "#ERR"]
    return entry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--app-root", required=True)
    parser.add_argument("--authorize", action="append", default=[])
    parser.add_argument("--code", choices=("auto", "keep", "strip"), default="auto",
                        help="Remove the forms' code-behind on the copy: when VBA does not load (auto), never, or always.")
    parser.add_argument("--exclude-form", action="append", default=[], metavar="NAME",
                        help="Leave this form unopened. Repeatable.")
    parser.add_argument("--strip-form", action="append", default=[], metavar="NAME",
                        help="Remove only this form's code, whatever --code says. Repeatable.")
    parser.add_argument("--set-variable", action="append", default=[], metavar="NAME=VALUE", help=VARIABLE_HELP)
    parser.add_argument("--timeout", type=int, default=1800,
                        help="Seconds for a database's forms; a form held by a dialog ends sooner, alone.")
    args = parser.parse_args(argv)
    if AUTHORIZATION not in args.authorize:
        print(f"Refused: capturing runs the application; pass --authorize {AUTHORIZATION}.", file=sys.stderr)
        return 2
    try:
        variables = read_variables(args.set_variable)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return capture(Path(args.app_root).resolve(), args.code, args.timeout, args.exclude_form, args.strip_form, variables)


if __name__ == "__main__":
    raise SystemExit(main())
