#!/usr/bin/env python3
"""Turn an Access database into the verified hand-over ``.zip`` with one command.

This replaces the manual route (open the database, import ``ExportAccessObjects.bas``,
run it in the Immediate window, then ``import-sources --zip``) on a Windows machine that
has Access. It adds no extraction of its own. It runs the extraction the kit already has
(``extract_access.py``) and packs the result with ``build_import_manifest.py``:

1. refuse unless ``--authorize access_snapshot_extract`` is given, and refuse off Windows;
2. ``extract_access.py --execute`` copies the database byte for byte, verifies the copy
   by SHA-256 and reads only the copy. The original is never opened by Access. Its bytes
   are read only to hash them;
3. the container files the extraction wrote (``forms/``, ``reports/``, ``macros/``,
   ``vba/``, ``queries/``, ``schema/``) are copied into a temporary export folder, and the
   extractor's own receipt files stay behind;
4. ``build_import_manifest.py`` writes the producer manifest, records the source database
   so a stale export is detected, and packs the folder into the zip.

Everything else lives in a temporary folder that is removed, snapshot included. The only
thing written outside it is the zip.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parent
AUTHORIZATION = "access_snapshot_extract"
PRODUCER_ID = "ak export-package (extract_access.ps1)"
SESSION_ID = "export"
APP_ID_PATTERN = r"[A-Za-z0-9_-]+"
# Folders the extraction writes that carry evidence under the layout both routes share
# (specifications/evidence-layout.yaml). Everything else in its output is its own receipt.
CONTAINERS = ("forms", "reports", "macros", "vba", "queries")
EXTRA_FOLDERS = ("documents", "screenshots", "samples", "report-samples", "interviews", "target-intent")
SCHEMA_FILES = ("tables.json", "relations.json")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database", required=True, help="The .mdb/.accdb to export. Never opened; a verified copy is.")
    parser.add_argument("--app-id", required=True, help="Application id; names the default zip and prefixes every logical id.")
    parser.add_argument("--zip", help="Output zip. Default: <app-id>-export.zip in the current directory.")
    parser.add_argument("--authorize", action="append", default=[], help=f"Required: {AUTHORIZATION}.")
    parser.add_argument("--password-env", help="Environment variable holding the database password; never passed on a command line.")
    parser.add_argument("--timeout", type=int, default=1800, help="Seconds before a hung Access host is stopped (default 1800).")
    parser.add_argument("--skip-object-export", action="store_true",
                        help="DAO tier only: schema and queries, no forms, reports, macros or modules.")
    parser.add_argument("--extras", help="A folder (for example an app's input/) whose documents/, screenshots/, samples/, "
                        "report-samples/, interviews/ and target-intent/ subfolders are added to the zip. "
                        "Nothing else in it is read.")
    parser.add_argument("--overwrite", action="store_true", help="Replace an existing zip.")
    return parser.parse_args(argv)


def fail(status: str, message: str, code: int = 2, **extra: Any) -> int:
    print(json.dumps({"status": status, "message": message, **extra}, ensure_ascii=False, indent=2))
    return code


def package_version() -> str:
    spec = SCRIPTS.parent / "specifications" / "package.json"
    try:
        return str(json.loads(spec.read_text(encoding="utf-8"))["version"])
    except (OSError, ValueError, KeyError):
        return "unknown"


# The startup facts and VBA references the extraction keeps in its receipt, written out as
# the same schema/project-context.json the VBA exporter writes, so a package reads alike
# whichever route made it.
PROJECT_CONTEXT_KEYS = ("startup_form", "startup_show_db_window", "conditional_compilation_constants",
                        "autoexec_present", "references")


def project_context_file(receipt: dict[str, Any]) -> dict[str, Any] | None:
    """The package's project-context record from an extraction receipt, or None when it has none."""
    context = receipt.get("project_context")
    if not isinstance(context, dict) or not any(key in context for key in PROJECT_CONTEXT_KEYS):
        return None
    return {key: context[key] for key in PROJECT_CONTEXT_KEYS if key in context}


def collect_export(stage: Path, export: Path, receipt: dict[str, Any] | None = None) -> dict[str, int]:
    """Copy the layout's container files from the extraction output; return counts."""
    counts: dict[str, int] = {}
    for name in CONTAINERS:
        source = stage / name
        files = sorted(path for path in source.glob("*") if path.is_file()) if source.is_dir() else []
        if not files:
            continue
        (export / name).mkdir(parents=True)
        for path in files:
            shutil.copyfile(path, export / name / path.name)
        counts[name] = len(files)
    (export / "schema").mkdir(parents=True, exist_ok=True)
    for name in SCHEMA_FILES:
        path = stage / "schema" / name
        if path.is_file():
            shutil.copyfile(path, export / "schema" / name)
    context = project_context_file(receipt or {})
    if context is not None:
        (export / "schema" / "project-context.json").write_bytes(
            (json.dumps(context, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    return counts


def collect_extras(extras: Path, export: Path) -> dict[str, int]:
    """Copy the person-supplied evidence folders the layout declares; ignore everything else."""
    counts: dict[str, int] = {}
    for name in EXTRA_FOLDERS:
        source = extras / name
        files = sorted(path for path in source.rglob("*") if path.is_file()) if source.is_dir() else []
        for path in files:
            target = export / name / path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
        if files:
            counts[name] = len(files)
    return counts


def write_summary(export: Path, counts: dict[str, int], tiers: dict[str, Any], warnings: int) -> None:
    """The producer's own account, written at the package root as the VBA exporter does."""
    lines = [
        f"exporter_version={package_version()}",
        "exporter=ak export-package",
        f"dao_tier_used={str(bool(tiers.get('dao'))).lower()}",
        f"object_export_tier_used={str(bool(tiers.get('objects'))).lower()}",
        f"warnings={warnings}",
        *(f"{name}={count}" for name, count in sorted(counts.items())),
    ]
    (export / "export-manifest.txt").write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def lacks(counts: dict[str, int], tiers: dict[str, Any]) -> list[str]:
    """What the package cannot carry, stated rather than left to be discovered."""
    missing = [
        "ui/controls.json (per-control labels and visibility; the VBA exporter writes it). "
        "Controls are still read from the form definitions on import",
        "schema/row-counts.json (this route takes no row counts; the VBA exporter does, for local tables). "
        "Startup options and VBA references come from the extraction receipt, and the references only when the Access host tier ran",
    ]
    if not tiers.get("objects"):
        missing.insert(0, "forms, reports, macros and modules: the Access host tier did not run")
    elif not counts.get("vba"):
        missing.append("vba/: no standalone module was exported")
    return missing


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if platform.system() != "Windows":
        return fail("NOT_APPLICABLE", "Exporting needs Microsoft Access, which runs on Windows. Run this on the Windows host that has the database.")
    if AUTHORIZATION not in args.authorize:
        return fail("REFUSED", f"Pass --authorize {AUTHORIZATION}. Extraction copies the database and opens the copy in Access.")
    if args.extras and not Path(args.extras).expanduser().is_dir():
        return fail("REFUSED", f"--extras is not a folder: {args.extras}")
    if not re.fullmatch(APP_ID_PATTERN, args.app_id):
        return fail("REFUSED", "--app-id may contain only letters, digits, underscores and hyphens.")
    database = Path(args.database).expanduser().resolve()
    if not database.is_file():
        return fail("REFUSED", f"Database not found: {database}")
    target = Path(args.zip).expanduser().resolve() if args.zip else (Path.cwd() / f"{args.app_id}-export.zip")
    if target.exists() and not args.overwrite:
        return fail("REFUSED", f"{target} exists; pass --overwrite to replace it.")

    work = Path(tempfile.mkdtemp(prefix="ak-export-"))
    try:
        stage_root = work / "stage"
        command = [sys.executable, str(SCRIPTS / "extract_access.py"), "--database", str(database),
                   "--database-id", args.app_id, "--output-dir", str(stage_root), "--session-id", SESSION_ID,
                   "--snapshot-dir", str(work / "snapshot"), "--timeout", str(args.timeout), "--execute"]
        if args.password_env:
            command += ["--password-env", args.password_env]
        if args.skip_object_export:
            command.append("--skip-object-export")
        completed = subprocess.run(command, check=False, capture_output=True, text=True, encoding="utf-8", errors="replace")
        stage = stage_root / args.app_id / SESSION_ID
        receipt_path = stage / "access-extraction.json"
        receipt: dict[str, Any] = {}
        if receipt_path.is_file():
            receipt = json.loads(receipt_path.read_text(encoding="utf-8-sig"))
        status = str(receipt.get("status") or "")
        if completed.returncode != 0 or status in {"", "BLOCKED"} or not (stage / "schema" / "tables.json").is_file():
            detail = (completed.stdout or "").strip()[-3000:] or (completed.stderr or "").strip()[-3000:]
            return fail("BLOCKED", "Extraction did not produce a usable export; no zip was written.",
                        code=3, extraction_status=status or None, exit_code=completed.returncode,
                        warnings=receipt.get("warnings", [])[:20], detail=detail)

        runtime = receipt.get("runtime") or {}
        tiers = {"dao": (runtime.get("dao_tier") or {}).get("used"),
                 "objects": (runtime.get("object_export_tier") or {}).get("used")}
        export = work / "export"
        export.mkdir()
        counts = collect_export(stage, export, receipt)
        warnings = receipt.get("warnings") or []
        extra_counts = collect_extras(Path(args.extras).expanduser().resolve(), export) if args.extras else {}
        write_summary(export, {**counts, **extra_counts}, tiers, len(warnings))

        target.parent.mkdir(parents=True, exist_ok=True)
        packed = subprocess.run(
            [sys.executable, str(SCRIPTS / "build_import_manifest.py"), "--source", str(export),
             "--producer-id", PRODUCER_ID, "--producer-version", package_version(),
             "--logical-id-prefix", args.app_id, "--source-database", str(database), "--zip", str(target)],
            check=False, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if packed.returncode != 0:
            return fail("BLOCKED", "Packing the export failed; no zip was written.", code=3,
                        detail=(packed.stdout or packed.stderr).strip()[-3000:])
        packed_summary = json.loads(packed.stdout)
        print(json.dumps({
            "status": "PARTIAL" if status == "PARTIAL" else "WRITTEN",
            "zip": str(target),
            "zip_members": packed_summary.get("zip_members"),
            "tiers": {"dao": bool(tiers["dao"]), "access_host_object_export": bool(tiers["objects"])},
            "exported": {**counts, **extra_counts},
            "kinds": packed_summary.get("kinds"),
            "extraction_warnings": warnings[:20],
            "lacks": lacks(counts, tiers),
            "next": f"Send {target.name} to the owner; they run: ak init {args.app_id} --source {target.name}",
        }, ensure_ascii=False, indent=2))
        return 0
    finally:
        # The snapshot lives here; a held lock only delays its removal, never the result.
        shutil.rmtree(work, ignore_errors=True)
        if work.exists():
            print(f"Warning: could not remove the temporary folder {work}; delete it by hand.", file=sys.stderr)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    raise SystemExit(main())
