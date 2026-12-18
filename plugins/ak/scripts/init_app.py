#!/usr/bin/env python3
"""Create or safely adopt an isolated workspace for one legacy app without analyzing it."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
import yaml


APP_ID_RE = re.compile(r"^[A-Z][A-Z0-9_-]{1,15}$")
# Folder names this kit's own extractor writes object definitions into.
_EXPORT_CONTAINERS = {"forms": "form", "reports": "report", "macros": "macro", "vba": "vba"}
# A89. The directory a person (or the agent sorting their folder) put a file in says what
# it is, and the extension does not: a setup guide is `.txt`, a scope note is `.txt`, a
# legacy workbook is `.xls`, and all three were filed as samples. Under these directories
# the directory decides; everywhere else the extension still does.
_DOCUMENT_DIRECTORIES = {"documents", "shared-docs"}
_ACCESS_SUFFIXES = (".mdb", ".accdb", ".adp")


# Organised by who owns it, not by which stage of the pipeline produced it. An
# operator used to meet seven top-level directories, four of which they never open,
# with the five phase documents two levels down inside runs/<run-id>/outputs/. There
# are three things here now: the file you edit, what you supply, and what you read -
# everything the kit owns is under .ak/ and is never opened by hand.
#
# Declared by the workspace section of specifications/evidence-layout.yaml, and
# resolved for both layouts by contracts/workspace.py, which is the only place that
# knows a pre-2.10.0 workspace calls these sources/, acquired/, extracted/ and runs/.
SOURCE_DIRS = (
    "input/access",
    # V2.1 declares exported sources at two fixed paths. A V2.2 project receives them
    # as a declared package under its own artifact id instead, but the legacy contract
    # still names these, so they stay as input containers.
    "input/vba",
    "input/sql",
    "input/documents",
    "input/screenshots",
    "input/samples",
    # Samples of what the application produced. `reports/` inside an export package
    # already means report definitions, and `reports-out` dodged that collision with
    # a suffix that told a reader nothing.
    "input/report-samples",
    # A recorded answer from a named person carries findings nothing else in the
    # corpus can. It had no home, so it had no shape either.
    "input/interviews",
    "input/shared-docs",
    "input/decisions",
    "output",
    ".ak/extracted/build-context",
    ".ak/extracted/module-plan",
    ".ak/runs",
)
OWNED_FILES = (
    "manifest.yaml",
    ".gitignore",
    ".investigationignore",
)


def safe_extract_zip(zip_path: Path, dest_dir: Path) -> None:
    with zipfile.ZipFile(zip_path, "r") as archive:
        for info in archive.infolist():
            member_path = PurePosixPath(info.filename.replace(chr(92), "/"))
            if member_path.is_absolute() or ".." in member_path.parts:
                raise ValueError(f"Unsafe zip member path: {info.filename}")
            target = (dest_dir / member_path).resolve()
            try:
                target.relative_to(dest_dir.resolve())
            except ValueError:
                raise ValueError(f"Zip path escape attempt: {info.filename}")
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)


def _input_root(app_root: Path) -> Path:
    """Where a person puts things: `input/`, or `sources/` in a pre-2.10.0 workspace.

    Adopting an existing workspace must not create a second plausible place to look,
    which is the defect this whole layout change is against.
    """
    legacy = app_root / "sources"
    return legacy if legacy.is_dir() and not (app_root / "input").is_dir() else app_root / "input"


PACKAGE_MANIFEST = "import-source-manifest.yaml"


def _package_id(package_root: Path, seen_ids: set[str]) -> str:
    """A package's artifact id: its manifest's logical-id prefix when free, else its folder name."""
    prefix = _package_prefix(package_root)
    if prefix and prefix not in seen_ids:
        seen_ids.add(prefix)
        return prefix
    return _artifact_id(package_root.name, seen_ids)


def _artifact_id(stem: str, seen_ids: set[str]) -> str:
    """A unique, run-stable artifact id from a file or package name, recorded in seen_ids.

    A Japanese name - the norm in this kit's target systems - loses every character to
    the sanitize, so distinct objects collapsed onto the same base and were then
    separated by an arrival-order counter: ART, ART_1, ART_2, unstable between runs
    whenever the file order changed. A short digest of the original name keeps the id
    unique and reproducible, the same technique extract_access.ps1 already uses for its
    filenames.
    """
    base_id = re.sub(r"[^A-Z0-9_]+", "_", stem.upper()).strip("_")
    if not stem.isascii() or not base_id:
        digest = hashlib.sha1(stem.encode("utf-8")).hexdigest()[:8].upper()
        base_id = f"{base_id}_{digest}" if base_id else f"ART_{digest}"
    art_id = base_id
    idx = 1
    while art_id in seen_ids:
        art_id = f"{base_id}_{idx}"
        idx += 1
    seen_ids.add(art_id)
    return art_id


def _package_prefix(package_root: Path) -> str | None:
    """The one logical-id prefix a package's manifest gives every member, else None.

    The imported adapter records a package's tables under that prefix (`X:kind:path` gives
    `database_id` X), and the acquisition reads a declared backend as read only when its
    artifact id is among the database ids that yielded rows. A folder `X-export/` named
    the artifact `X_EXPORT`, so a split application's backend declaration never counted
    and Phase 1 stayed blocked on `backend_authority_declared` until somebody renamed
    the artifact by hand. The prefix is the id the package already answers to.
    A prefix that is not a plain id, or a manifest mixing prefixes, keeps the folder name.
    """
    import yaml

    try:
        manifest = yaml.safe_load((package_root / PACKAGE_MANIFEST).read_text(encoding="utf-8")) or {}
    except (OSError, UnicodeError, yaml.YAMLError):
        return None
    prefixes = {str(item.get("logical_id", "")).split(":", 1)[0]
                for item in manifest.get("files") or [] if isinstance(item, dict)}
    if len(prefixes) != 1:
        return None
    prefix = prefixes.pop()
    return prefix if re.fullmatch(r"[A-Za-z0-9_]+", prefix) else None


def _package_roots(sources_dir: Path) -> list[Path]:
    """Directories below the input root that carry a producer manifest, outermost only."""
    roots: list[Path] = []
    for manifest in sorted(sources_dir.rglob(PACKAGE_MANIFEST)):
        root = manifest.parent
        if root == sources_dir or any(found in root.parents for found in roots):
            continue
        roots.append(root)
    return roots


def _zip_is_package(zip_path: Path) -> bool:
    with zipfile.ZipFile(zip_path) as archive:
        return any(
            info.filename.replace(chr(92), "/") == PACKAGE_MANIFEST for info in archive.infolist()
        )


# What a verified package carries for the evidence classes that only a person can
# supply. Evidence classes are read from `input/<folder>` (contracts/evidence_classes.py),
# and a package is unpacked into a folder of its own, so a sample, a screenshot or a
# document inside it counted as nothing. Copying these folders out, after checking every
# file against the manifest, makes them count without changing what a class is or where
# it is read from. The package itself is left untouched, so the adapter still verifies it.
PACKAGE_EVIDENCE_FOLDERS = ("documents", "screenshots", "samples", "report-samples", "interviews",
                            "target-intent")


def _sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def lift_package_evidence(package_dir: Path, input_root: Path) -> list[str]:
    """Copy a package's evidence folders into `input/`, hash-checked; return what was copied.

    Everything is verified before anything is copied: a file the manifest does not
    declare, one whose digest differs, or one whose destination already holds different
    content stops the lift with the file named. A package without these folders lifts
    nothing and is left exactly as it was.
    """
    import yaml

    candidates: list[tuple[Path, Path]] = []
    for folder in sorted(p for p in package_dir.iterdir() if p.is_dir()):
        if folder.name.lower() in PACKAGE_EVIDENCE_FOLDERS:
            candidates += [(item, folder) for item in sorted(folder.rglob("*")) if item.is_file()]
    if not candidates:
        return []
    manifest = yaml.safe_load((package_dir / PACKAGE_MANIFEST).read_text(encoding="utf-8")) or {}
    declared = {str(item.get("path")): str(item.get("sha256")) for item in manifest.get("files") or []}
    plan: list[tuple[Path, Path]] = []
    for item, folder in candidates:
        relative = item.relative_to(package_dir).as_posix()
        expected = declared.get(relative)
        if expected is None:
            raise SystemExit(f"Package member {relative} is not declared in {PACKAGE_MANIFEST}; refusing to use it as evidence.")
        if _sha256_of(item) != expected:
            raise SystemExit(f"Package member {relative} does not match its digest in {PACKAGE_MANIFEST}; refusing to use it as evidence.")
        target = input_root / folder.name.lower() / item.relative_to(folder)
        if target.exists() and _sha256_of(target) != expected:
            raise SystemExit(f"{target.relative_to(input_root).as_posix()} already exists in input/ with different content; move it and run init again.")
        plan.append((item, target))
    lifted: list[str] = []
    for item, target in plan:
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)
        lifted.append(target.relative_to(input_root).as_posix())
    return lifted


def discover_sources(app_root: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    sources_dir = _input_root(app_root)
    if not sources_dir.exists():
        return {
            "topology": "monolith",
            "frontend_format": "exported",
            "source_availability": "exported_only",
            "backend_kinds": ["embedded_access"],
        }, []

    artifacts: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    found_db = False
    found_sql = False
    frontend_fmt = "exported"

    # A package declared by its own producer manifest is one artifact, not a pile of
    # loose files: the adapter then checks every member against the manifest's digests
    # and refuses a truncated or edited package. Read as loose files the manifest was
    # skipped, so an export handed over as a package lost exactly that protection.
    if (sources_dir / PACKAGE_MANIFEST).is_file():
        # input/ also holds what the owner adds beside the package (documents,
        # screenshots) and the guides init writes, none of which the manifest declares,
        # so verifying input/ as one package would fail on the owner's own files and
        # reading it as loose files would skip the verification. Neither is safe.
        raise SystemExit(
            f"{PACKAGE_MANIFEST} sits at the root of {sources_dir}. Move the package's files and that "
            f"manifest into a folder of their own, for example {sources_dir / 'export'}, and run init again "
            "with --adopt-existing; or hand `init --source` the package zip or folder, which does it for you."
        )
    package_roots = _package_roots(sources_dir)
    # Two or more packages are two databases, a split application. Which one is the
    # frontend cannot be read off the filesystem, so the role is left unknown for the
    # owner, as it is for two .mdb files.
    many_packages = len(package_roots) > 1
    for package_root in package_roots:
        artifacts.append({
            "id": _package_id(package_root, seen_ids),
            "kind": "source_export",
            "role": "unknown" if many_packages else "frontend",
            "acquisition": "imported",
            "required": True,
            "format": "directory",
            "source_ref": {"type": "local_path", "value": package_root.relative_to(app_root).as_posix()},
        })

    for file_path in sorted(sources_dir.rglob("*")):
        if file_path.is_dir():
            continue
        if any(root in file_path.parents for root in package_roots):
            continue
        rel_path = file_path.relative_to(app_root).as_posix()
        if rel_path in OWNED_FILES or rel_path.endswith(".yaml") or rel_path.startswith("."):
            continue
        suffix = file_path.suffix.lower()
        stem = file_path.stem

        # This kit's own extractor writes object definitions as .txt under forms/,
        # reports/, macros/ and vba/, and query SQL under queries/. Classifying by
        # extension alone dropped all of it into the catch-all "sample" bucket, so the
        # package did not recognize the output it had produced itself.
        container = file_path.parent.name.lower()
        evidence_dir = file_path.relative_to(sources_dir).parts[0].lower()
        if evidence_dir in _DOCUMENT_DIRECTORIES and suffix not in _ACCESS_SUFFIXES:
            kind, fmt, role, acq = "document", suffix[1:] if suffix else "text", "documentation", "imported"
        elif suffix == ".txt" and container in _EXPORT_CONTAINERS:
            kind, fmt, role, acq = "source_export", _EXPORT_CONTAINERS[container], "frontend", "imported"
        elif suffix == ".txt" and container == "schema":
            kind, fmt, role, acq = "source_export", "table_schema", "backend", "imported"
        elif suffix in (".bas", ".cls", ".vba"):
            kind, fmt, role, acq = "source_export", "vba", "frontend", "imported"
        elif suffix == ".sql":
            kind, fmt, role, acq = "source_export", "access_sql", "backend", "imported"
            # Query SQL exported out of an Access database is not evidence of a SQL
            # Server backend. Only .sql outside a queries/ folder - the V2.1 layout's
            # sources/sql/ - implies a server.
            found_sql = found_sql or container != "queries"
        elif suffix in (".form", ".fmt", ".frm"):
            kind, fmt, role, acq = "source_export", "form", "frontend", "imported"
        elif suffix in (".report", ".rpt"):
            kind, fmt, role, acq = "source_export", "report", "frontend", "imported"
        elif suffix in (".macro", ".mcr"):
            kind, fmt, role, acq = "source_export", "macro", "frontend", "imported"
        elif suffix in (".mdb", ".accdb", ".adp"):
            kind, fmt, role, acq = "access_database", suffix[1:], "frontend", "managed"
            found_db = True
            frontend_fmt = suffix[1:]
        elif suffix in (".png", ".jpg", ".jpeg", ".bmp"):
            kind, fmt, role, acq = "screenshot", suffix[1:], "interface", "imported"
        elif suffix in (".pdf", ".docx", ".xlsx", ".md"):
            kind, fmt, role, acq = "document", suffix[1:], "documentation", "imported"
        else:
            kind, fmt, role, acq = "sample", suffix[1:] if suffix else "text", "interface", "imported"

        art_id = _artifact_id(stem, seen_ids)

        artifacts.append({
            "id": art_id,
            "kind": kind,
            "role": role,
            "acquisition": acq,
            "required": True,
            "format": fmt,
            "source_ref": {
                "type": "local_path",
                "value": rel_path,
            },
        })

    # More than one Access database is a split application: a frontend holding the UI
    # and code, and a separate file holding the data. Declaring it a monolith with two
    # frontends - which is what this returned for every such app - is wrong three
    # times over, and the wrong role is the costly one: nothing then declares an
    # authoritative backend, so Phase 1 can never leave BLOCKED.
    access_ids = [item["id"] for item in artifacts if item["kind"] == "access_database"]
    split = len(access_ids) > 1 or many_packages
    if split:
        # Which file is authoritative cannot be read off the filesystem, and guessing
        # wrong carries real rework, so the role is left explicitly unknown for a
        # human to resolve rather than assigned by filename.
        for item in artifacts:
            if item["kind"] == "access_database":
                item["role"] = "unknown"
    if found_sql or frontend_fmt == "adp":
        backend_kinds = ["sql_server"]
    elif split:
        backend_kinds = ["access_file"]
    else:
        backend_kinds = ["embedded_access"]
    source_avail = "full" if found_db else "exported_only"
    classification = {
        "topology": "split_file" if split else "monolith",
        "frontend_format": frontend_fmt,
        "source_availability": source_avail,
        "backend_kinds": backend_kinds,
    }
    return classification, artifacts


# Mirrors contracts/acquisition_preview.observed_mode. The two are pinned together by
# a test rather than shared through an import, because this script is run standalone
# from a path that does not carry the contracts package.
def acquisition_mode(artifacts: list[dict[str, Any]]) -> str:
    has_extract = any(a.get("kind") == "access_database" or a.get("acquisition") == "managed" for a in artifacts)
    has_export = any(a.get("kind") in {"source_export", "producer_export"} for a in artifacts)
    if has_extract and has_export:
        return "mixed"
    if has_extract:
        return "extract"
    return "export" if has_export else "none"


# Written above the generated YAML because the two decisions an operator must still
# make - which database is authoritative, and whether to start an Access host - are
# invisible otherwise: one shows up as the word "unknown", the other as a switch that
# could previously be discovered only by reading adapter source.
_MANIFEST_HEADER = """\
# Generated by ak.py init. Two things still need a human before acquisition:
#
#   1. role: unknown on an Access database or an export package - say which is the
#      frontend and which is the authoritative backend (set role: and, on the backend,
#      backend_kind: in its artifact entry below). Nothing on disk states it, and guessing
#      wrong is expensive to undo later.
#
#   2. runtime.skip_object_export on each managed artifact - decides whether this
#      run starts an Access host:
#        true  - DAO tier only. Schema, queries and the object-name inventory are
#                collected. No AutoExec, no VBA project load, no modal dialog, and
#                no administrator requirement. Object definition text is not exported.
#        false - also exports object definition text, which starts an Access host and
#                needs COM activation to succeed (an executable carrying RUNASADMIN
#                fails with 0x800702E4 until the flag is removed or the run is elevated).
#
# Run `ak.py acquire plan` to see which capabilities and phases this manifest can
# reach before acquiring anything.
"""


def manifest_v22_text(
    app_id: str,
    name_en: str,
    classification: dict[str, Any],
    artifacts: list[dict[str, Any]],
    languages: list[str] | None = None,
) -> str:
    data = {
        "version": "2.2",
        "app": {
            "id": app_id,
            "name_en": name_en,
            "name_ja": "",
            "name_vi": "",
        },
        "project": {
            "acquisition_mode": acquisition_mode(artifacts),
            "classification": classification,
        },
        "artifacts": artifacts,
    }
    if languages:
        data["outputs"] = {"languages": languages}
    rendered = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    # safe_dump cannot carry comments, so the one field a human must resolve is marked
    # after the fact. The token is distinctive enough that this cannot hit anything else.
    rendered = rendered.replace(
        "role: unknown\n",
        "role: unknown  # TODO: set frontend or backend before acquiring\n",
    )
    return _MANIFEST_HEADER + rendered


def manifest_text(app_id: str, name_en: str, languages: list[str], runtime: str, max_parallel: int) -> str:
    language_list = ", ".join(f'"{lang}"' for lang in languages)
    return f'''version: "2.1"
app:
  id: "{app_id}"
  name_en: "{name_en}"
  name_ja: ""
  name_vi: ""
scope:
  legacy_only: true
  current_implementation: "excluded"
  notes: "Analyze legacy Access VBA and SQL Server behavior only."
sources:
  access_databases: []
  vba_exports: ["input/vba"]
  sql_server:
    exported_paths: ["input/sql"]
    live:
      enabled: false
      connection_ref: ""
  screenshots: ["input/screenshots"]
  reports: ["input/report-samples"]
  sample_files: ["input/samples"]
  app_documents: ["input/documents"]
  japanese_documents:
    operational_functions_xlsx: "input/shared-docs/operational-functions.xlsx"
    training_manual_xlsx: "input/shared-docs/training-manual.xlsx"
    business_flow_pdf: "input/shared-docs/business-flows.pdf"
    architecture_pdf: "input/shared-docs/replacement-overview.pdf"
analysis:
  source_policy:
    ignore_file: ".investigationignore"
    include_patterns: []
    ignore_patterns: []
  build_context:
    compilation_databases: []
    compile_flags: []
    projects: []
    execute_commands: false
  module_planning:
    enabled: true
    strategy: "hierarchical_leaf_first"
    incremental_refresh: true
shared_context:
  global_sms_graph: ""
  shared_decisions: []
outputs:
  root: "outputs"
  languages: [{language_list}]
  derived:
    e2e_html: true
    boundary_html: true
  # Phases 4 and 5 are asked for, not assumed: each degrades without DOCUMENT or INTERVIEW
  # evidence that nothing upstream collects. Set one to `false` and its gate reads
  # NOT_REQUESTED for the whole run. Phases 1-3 are not listed - an acquisition can
  # support them unaided.
  phases:
    phase4: true
    phase5: true
multi_agent:
  enabled: true
  preferred_runtime: "{runtime}"
  max_parallel: {max_parallel}
  coordinator_only_merge: true
  independent_qa: true
  evidence_collection_parallel: true
  phase_publication_sequential: true
  conflict_policy: "record_and_escalate"
  human_checkpoints: ["inventory", "context_extraction", "module_plan", "phase1_phase2", "phase3", "phase4_phase5", "qa"]
'''


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    location = parser.add_mutually_exclusive_group()
    location.add_argument("--root", help="Parent directory for a new app workspace (default: the current directory)")
    location.add_argument("--app-root", help="Existing or new app workspace directory")
    parser.add_argument("--app-id", required=True, help="App identifier such as A99")
    parser.add_argument("--name-en", help="English business name (default: the app id)")
    parser.add_argument(
        "--languages",
        default="EN",
        help="Comma-separated output languages from EN,JA,VI (default: EN)",
    )
    parser.add_argument("--source", help="Path to source directory or ZIP archive for automatic imported_sources discovery")
    parser.add_argument("--dry-run", action="store_true", help="Print planned paths only")
    parser.add_argument(
        "--adopt-existing",
        action="store_true",
        help="Allow safe initialization of a non-empty --app-root without modifying existing files",
    )
    parser.add_argument("--runtime", choices=("codex", "claude", "generic"), default="generic")
    parser.add_argument("--max-parallel", type=int, default=4)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    app_id = args.app_id.upper()
    if not APP_ID_RE.fullmatch(app_id):
        raise SystemExit("Invalid --app-id. Use 2-16 uppercase letters, digits, underscores, or hyphens.")

    languages = [item.strip().upper() for item in args.languages.split(",") if item.strip()]
    invalid = sorted(set(languages) - {"EN", "JA", "VI"})
    if not languages or invalid:
        raise SystemExit(f"Invalid --languages: {invalid or 'empty list'}")
    if args.max_parallel < 1:
        raise SystemExit("--max-parallel must be at least 1")

    if args.name_en is None:
        args.name_en = app_id
        defaults_used = [f"--name-en {app_id}"]
    else:
        defaults_used = []
    if args.app_root:
        app_root = Path(args.app_root).expanduser().resolve()
    else:
        if args.root is None:
            defaults_used.append(f"--root {Path.cwd()}")
        app_root = Path(args.root or Path.cwd()).expanduser().resolve() / app_id
    if args.app_root and app_root.name.upper() != app_id:
        raise SystemExit("--app-root directory name must match --app-id")

    planned = [app_root / item for item in SOURCE_DIRS]
    planned += [app_root / item for item in OWNED_FILES]
    if args.dry_run:
        print(json.dumps({
            "app_root": str(app_root),
            "planned": [str(path) for path in planned],
            "adopt_existing": args.adopt_existing,
        }, indent=2))
        return 0

    existing_nonempty = app_root.exists() and any(app_root.iterdir())
    if existing_nonempty and not args.adopt_existing:
        raise SystemExit(f"Refusing to initialize non-empty directory without --adopt-existing: {app_root}")
    if existing_nonempty:
        already_initialized = [relative for relative in OWNED_FILES if (app_root / relative).exists()]
        if already_initialized:
            raise SystemExit(
                "Workspace already contains kit-owned files; use preflight instead: "
                + ", ".join(already_initialized)
            )

    for directory in SOURCE_DIRS:
        (app_root / directory).mkdir(parents=True, exist_ok=True)

    if args.source:
        src_path = Path(args.source).expanduser().resolve()
        if not src_path.exists():
            raise SystemExit(f"Source path does not exist: {src_path}")
        sources_dest = _input_root(app_root)
        sources_dest.mkdir(parents=True, exist_ok=True)
        if src_path.is_file() and (src_path.suffix.lower() == ".zip" or zipfile.is_zipfile(src_path)):
            if _zip_is_package(src_path):
                # Kept in a folder of its own so the manifest still sits beside the
                # contents it declares, and the workspace's own files never join it.
                safe_extract_zip(src_path, sources_dest / src_path.stem)
                lift_package_evidence(sources_dest / src_path.stem, sources_dest)
            else:
                safe_extract_zip(src_path, sources_dest)
        elif src_path.is_dir() and (src_path / PACKAGE_MANIFEST).is_file():
            shutil.copytree(src_path, sources_dest / src_path.name)
            lift_package_evidence(sources_dest / src_path.name, sources_dest)
        elif src_path.is_dir() and src_path.resolve() != sources_dest.resolve():
            for item in src_path.iterdir():
                dest_item = sources_dest / item.name
                if item.is_dir():
                    if dest_item.exists():
                        shutil.rmtree(dest_item)
                    shutil.copytree(item, dest_item)
                else:
                    shutil.copy2(item, dest_item)
        elif src_path.is_file():
            shutil.copy2(src_path, sources_dest / src_path.name)

    classification, discovered_artifacts = discover_sources(app_root)
    if discovered_artifacts:
        manifest_content = manifest_v22_text(app_id, args.name_en, classification, discovered_artifacts, languages)
    else:
        manifest_content = manifest_text(app_id, args.name_en, languages, args.runtime, args.max_parallel)

    (app_root / "manifest.yaml").write_text(manifest_content, encoding="utf-8")
    package_root = Path(__file__).resolve().parent.parent
    for source_name, target_name in (
        ("app.gitignore", ".gitignore"),
        ("app.investigationignore", ".investigationignore"),
    ):
        shutil.copy2(package_root / "templates" / source_name, app_root / target_name)

    # The guide to input/ belongs beside the folders it describes, and it belongs to
    # the kit rather than to a project: it explains what each evidence class can
    # establish, which is the same everywhere. What a particular project still needs
    # is the evidence request in output/, which is regenerated as the run learns.
    guide = _input_root(app_root) / "README.md"
    guide.parent.mkdir(parents=True, exist_ok=True)
    if not guide.exists():
        shutil.copy2(package_root / "templates" / "input.README.md", guide)
    # `interviews/` is the one class no command in this kit can produce, and the one
    # an empty directory teaches nothing about: the schema requires a name and a date
    # inside the file, and an operator meeting a bare folder has no way to know that.
    # Safe to place because `evidence_classes._has_files` skips the kit's own guides -
    # without that, writing this file would report INTERVIEW evidence present on a
    # project that has none, which is the failure the class exists to prevent.
    interview_guide = _input_root(app_root) / "interviews" / "README.md"
    interview_guide.parent.mkdir(parents=True, exist_ok=True)
    if not interview_guide.exists():
        shutil.copy2(package_root / "templates" / "interviews.README.md", interview_guide)
    # `target-intent/` needs the same treatment for the same two reasons: it requires
    # attribution inside the file, which a bare folder cannot say, and rule EC-07 makes
    # it the one class that carries nothing about the legacy application - an operator
    # who does not know that will file a usage claim here and lose it.
    intent_guide = _input_root(app_root) / "target-intent" / "README.md"
    intent_guide.parent.mkdir(parents=True, exist_ok=True)
    if not intent_guide.exists():
        shutil.copy2(package_root / "templates" / "target-intent.README.md", intent_guide)
    verb = "Adopted existing workspace" if existing_nonempty else "Initialized"
    print(f"{verb} {app_root}")
    if defaults_used:
        print(f"Defaults used: {', '.join(defaults_used)}")
    # A role left unknown blocks Phase 1 by design, so say so here rather than letting
    # it surface much later as an unexplained readiness failure.
    undeclared = [item["id"] for item in discovered_artifacts if item.get("role") == "unknown"]
    if undeclared:
        print(
            f"Split application detected ({classification['topology']}). Set role: backend and "
            f"backend_kind on the authoritative database in manifest.yaml - Phase 1 stays BLOCKED "
            f"until one is declared. Undeclared: {', '.join(undeclared)}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
