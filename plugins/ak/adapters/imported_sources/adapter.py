from __future__ import annotations

import hashlib
import json
import stat
import unicodedata
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

import jsonschema
import yaml

from adapters import declared_relationships
from adapters.base import (
    AcquisitionPlan, AcquisitionRequest, AcquisitionResult, BundleContribution,
    CapabilityReport, empty_sections, producer_version, validate_contribution,
)

ADAPTER_ID = "imported_sources"
# A45, for the same reason as `managed_access`: this module's routing decides what an
# export package becomes in the bundle - `_route_schema_tables` alone produces every
# table, field and index row and every linked-table entry - and a hand-written constant
# says nothing about it. The package's own files are hashed as artifacts; this covers
# the code that reads them.
_PRODUCER_SOURCES = ("adapters/imported_sources/adapter.py", "adapters/declared_relationships.py")
ADAPTER_VERSION = producer_version(_PRODUCER_SOURCES)
MAX_ARCHIVE_FILES = 10_000
MAX_ARCHIVE_BYTES = 2 * 1024 * 1024 * 1024
MAX_COMPRESSION_RATIO = 200
EXECUTABLE_SUFFIXES = {".exe", ".dll", ".com", ".bat", ".cmd", ".ps1", ".msi", ".scr"}
TEXT_KINDS = {"vba", "access_sql", "sql_server", "form", "report", "macro", "metadata"}

# ponytail: ZIP-only package support; add TAR only after equivalent traversal, link, and decompression-limit tests exist.
def safe_zip_members(archive: zipfile.ZipFile) -> tuple[zipfile.ZipInfo, ...]:
    infos = archive.infolist()
    if len(infos) > MAX_ARCHIVE_FILES:
        raise ValueError("ARCHIVE_FILE_LIMIT")
    total = 0
    accepted: list[zipfile.ZipInfo] = []
    for info in infos:
        member = PurePosixPath(info.filename.replace("\\", "/"))
        if member.is_absolute() or ".." in member.parts:
            raise ValueError("ARCHIVE_PATH_ESCAPE")
        mode = info.external_attr >> 16
        if stat.S_ISLNK(mode):
            raise ValueError("ARCHIVE_SYMLINK")
        if member.suffix.lower() in EXECUTABLE_SUFFIXES:
            raise ValueError("ARCHIVE_EXECUTABLE")
        total += info.file_size
        if total > MAX_ARCHIVE_BYTES:
            raise ValueError("ARCHIVE_SIZE_LIMIT")
        if info.compress_size and info.file_size / info.compress_size > MAX_COMPRESSION_RATIO:
            raise ValueError("ARCHIVE_COMPRESSION_RATIO")
        accepted.append(info)
    return tuple(accepted)

def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()

def decode_text(raw: bytes, declared_encoding: str | None) -> tuple[str, str]:
    if declared_encoding:
        try:
            return raw.decode(declared_encoding, errors="strict"), declared_encoding
        except UnicodeDecodeError as exc:
            raise ValueError("ENCODING_REQUIRED_OR_INVALID") from exc
    for marker, encoding in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be")):
        if raw.startswith(marker):
            return raw.decode(encoding, errors="strict"), encoding
    try:
        return raw.decode("utf-8", errors="strict"), "utf-8"
    except UnicodeDecodeError as exc:
        raise ValueError("ENCODING_REQUIRED_OR_INVALID") from exc

def confined(root: Path, declared: str) -> Path:
    base = root.expanduser().resolve()
    candidate = (base / declared).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise ValueError("PATH_ESCAPE") from exc
    return candidate

def _comparable_name(record: dict[str, Any]) -> str:
    """A name key for detecting two records that are really the same object.

    NFKC and casefold are the point: Access object names are case-insensitive, and
    half-width and full-width forms of the same name refer to one object. Non-ASCII
    characters are kept. An earlier version also replaced every non-``[a-z0-9._-]``
    run with an underscore, which collapsed every Japanese name onto the same key and
    made the adapter report ARTIFACT_CONFLICT between completely unrelated objects -
    blocking imported acquisition for exactly the applications this kit targets.
    Bundle files are named from a hash of the logical id, not from this value, so
    there is no filesystem collision to defend against here.
    """
    raw = str(record.get("object_name") or Path(record["logical_id"]).stem)
    return unicodedata.normalize("NFKC", raw).casefold()

def detect_record_conflicts(records: list[dict[str, Any]]) -> list[dict[str, str]]:
    failures: list[dict[str, str]] = []
    logical_ids: dict[str, str] = {}
    safe_names: dict[tuple[str, str], tuple[str, str]] = {}
    for record in records:
        logical_id = record["logical_id"]
        digest = record["sha256"]
        if logical_id in logical_ids and logical_ids[logical_id] != digest:
            failures.append({"logical_id": logical_id, "reason": "DUPLICATE_MISMATCH"})
        logical_ids.setdefault(logical_id, digest)
        name_key = (record["kind"], _comparable_name(record))
        previous = safe_names.get(name_key)
        if previous and previous[0] != logical_id and previous[1] != digest:
            failures.append({"logical_id": logical_id, "reason": "ARTIFACT_CONFLICT"})
        safe_names.setdefault(name_key, (logical_id, digest))
    return sorted(failures, key=lambda item: (item["logical_id"], item["reason"]))

def load_import_manifest_bytes(raw: bytes) -> dict[str, Any]:
    data = yaml.safe_load(raw.decode("utf-8", errors="strict")) or {}
    schema_path = Path(__file__).resolve().parents[2] / "schemas" / "import-source-manifest.schema.json"
    jsonschema.validate(data, json.loads(schema_path.read_text(encoding="utf-8")))
    return data


def load_import_manifest(path: Path) -> dict[str, Any]:
    return load_import_manifest_bytes(path.read_bytes())


def _normalized_member_name(value: str) -> str:
    member = PurePosixPath(value.replace("\\", "/"))
    if member.is_absolute() or ".." in member.parts:
        raise ValueError("ARCHIVE_PATH_ESCAPE")
    return member.as_posix()


def _zip_member_map(archive: zipfile.ZipFile) -> dict[str, zipfile.ZipInfo]:
    result: dict[str, zipfile.ZipInfo] = {}
    for info in safe_zip_members(archive):
        if info.is_dir():
            continue
        name = _normalized_member_name(info.filename)
        if name in result:
            raise ValueError("ARCHIVE_MEMBER_CONFLICT")
        result[name] = info
    return result


def _read_directory_package(source: Path) -> tuple[dict[str, Any], dict[str, bytes]]:
    manifest_path = source / "import-source-manifest.yaml"
    if not manifest_path.is_file():
        raise ValueError("IMPORT_MANIFEST_REQUIRED")
    manifest = load_import_manifest(manifest_path)
    declared = {_normalized_member_name(item["path"]): item for item in manifest["files"]}
    actual = {
        path.relative_to(source).as_posix()
        for path in source.rglob("*")
        if path.is_file() and path != manifest_path
    }
    if actual != set(declared):
        raise ValueError("UNDECLARED_PACKAGE_MEMBER")
    payloads: dict[str, bytes] = {}
    for name in sorted(declared):
        path = source / Path(*PurePosixPath(name).parts)
        if path.is_symlink():
            raise ValueError("PACKAGE_SYMLINK")
        payloads[name] = confined(source, name).read_bytes()
    return manifest, payloads


def _read_zip_package(source: Path) -> tuple[dict[str, Any], dict[str, bytes]]:
    with zipfile.ZipFile(source) as archive:
        members = _zip_member_map(archive)
        manifest_info = members.get("import-source-manifest.yaml")
        if manifest_info is None:
            raise ValueError("IMPORT_MANIFEST_REQUIRED")
        manifest = load_import_manifest_bytes(archive.read(manifest_info))
        declared = {_normalized_member_name(item["path"]): item for item in manifest["files"]}
        if set(members) != set(declared) | {"import-source-manifest.yaml"}:
            raise ValueError("UNDECLARED_PACKAGE_MEMBER")
        return manifest, {name: archive.read(members[name]) for name in sorted(declared)}


def _read_package(source: Path) -> tuple[dict[str, Any], dict[str, bytes]]:
    return _read_directory_package(source) if source.is_dir() else _read_zip_package(source)

class ImportedSourcesAdapter:
    adapter_id = ADAPTER_ID
    adapter_version = ADAPTER_VERSION
    supported_profiles = ("*",)
    supported_artifact_kinds = ("source_export", "document", "screenshot", "report", "sample", "metadata")

    def probe(self, request: AcquisitionRequest) -> CapabilityReport:
        missing = tuple(
            artifact["id"] for artifact in request.artifacts
            if not confined(request.source_root, artifact["source_ref"]["value"]).exists()
        )
        return CapabilityReport(self.adapter_id, self.adapter_version, not missing, missing)

    def plan(self, request: AcquisitionRequest) -> AcquisitionPlan:
        operations: list[dict[str, Any]] = []
        for artifact in request.artifacts:
            path = confined(request.source_root, artifact["source_ref"]["value"])
            operations.append({"artifact": artifact, "source": str(path), "is_package": path.is_dir() or path.suffix.lower() == ".zip"})
        return AcquisitionPlan(
            self.adapter_id, self.adapter_version,
            tuple(item["artifact"]["id"] for item in operations),
            authorization_required=(),
            reads=tuple(item["source"] for item in operations),
            writes=(),
            operations=tuple(operations), app_id=request.app_id,
        )

    def acquire(self, plan: AcquisitionPlan) -> AcquisitionResult:
        records: list[dict[str, Any]] = []
        failures: list[dict[str, Any]] = []
        hashes: dict[str, str] = {}
        producers: dict[str, dict[str, str]] = {}
        exported_from: dict[str, dict[str, str]] = {}
        for operation in plan.operations:
            # Conflicts are detected within one package, never across packages. A split
            # application legitimately holds a same-named query in its frontend and its
            # backend, and each export carries its own schema and manifest summary;
            # pooling every artifact's records made those normal duplicates fail the
            # whole import.
            package_records: list[dict[str, Any]] = []
            artifact = operation["artifact"]
            source = Path(operation["source"])
            if operation["is_package"]:
                try:
                    manifest, payloads = _read_package(source)
                except (OSError, UnicodeError, ValueError, zipfile.BadZipFile, jsonschema.ValidationError) as exc:
                    reason = str(exc) if str(exc).isupper() else "INVALID_IMPORT_PACKAGE"
                    failures.append({"logical_id": artifact["id"], "reason": reason})
                    continue
                # The producer manifest exists to say what made this export and when.
                # Dropping that on the floor made a bundle unable to distinguish text
                # exported months ago from text read out of the database in this run.
                producer = {
                    "producer": str(manifest["producer"]["id"]),
                    "producer_version": str(manifest["producer"]["version"]),
                }
                declared_source = manifest.get("source_database") or {}
                for item in manifest["files"]:
                    name = _normalized_member_name(item["path"])
                    raw = payloads[name]
                    if sha256_bytes(raw) != item["sha256"]:
                        failures.append({"logical_id": item["logical_id"], "reason": "HASH_MISMATCH"})
                        continue
                    package_records.append(_record(item, raw))
                    hashes[item["logical_id"]] = item["sha256"]
                    producers[item["logical_id"]] = producer
                    if declared_source.get("sha256"):
                        # Digest only, deliberately. The bundle forbids any reference to a
                        # raw database binary, including its filename, and the digest is
                        # the whole of the evidence: it is what a drift check compares.
                        # The declared path stays in the producer manifest in the app
                        # workspace, which is outside the bundle.
                        exported_from[item["logical_id"]] = {"sha256": str(declared_source["sha256"])}
                failures.extend(detect_record_conflicts(package_records))
                records.extend(package_records)
                continue
            raw = source.read_bytes()
            digest = sha256_bytes(raw)
            item = {
                "logical_id": artifact["id"], "path": source.name,
                "kind": _declared_kind(artifact), "role": artifact["role"],
                "sha256": digest, "encoding": artifact.get("encoding"),
            }
            package_records.append(_record(item, raw))
            hashes[artifact["id"]] = digest
            # A single declared file is its own package for conflict purposes: the
            # DUPLICATE_MISMATCH check still applies if the same logical id is declared
            # twice with different content.
            failures.extend(detect_record_conflicts(package_records))
            records.extend(package_records)
        status = "INVALID" if failures else "VALID"
        return AcquisitionResult(
            plan.app_id, self.adapter_id, self.adapter_version, status,
            tuple(records), tuple(failures), hashes,
            metadata={"source_producers": producers, "exported_from": exported_from},
        )

    def normalize(self, result: AcquisitionResult) -> BundleContribution:
        sections = empty_sections()
        for record in result.records:
            _route_record(sections, record)
        contribution = {
            "adapter_id": self.adapter_id, "adapter_version": self.adapter_version,
            "app_id": result.app_id,
            "status": result.status, **sections, "failures": list(result.failures),
            "provenance": {
                "producer": "declared_import",
                # Per-source producers, because one run can import several packages
                # produced by different tools at different times. The contribution-level
                # producer above is only the fallback for a file declared directly in the
                # app manifest, where no producer manifest exists to name one.
                "source_producers": dict(sorted(result.metadata.get("source_producers", {}).items())),
                # The database each package was exported from, when its producer manifest
                # declares one. This is what lets a later run notice that the export is
                # stale relative to the database being acquired alongside it.
                "exported_from": dict(sorted(result.metadata.get("exported_from", {}).items())),
                "source_hashes": dict(sorted(result.source_hashes.items())),
                "capabilities": _content_capabilities(
                    sections, relations_read=any(
                        isinstance(_load_json(record, "schema/relations.json"), list)
                        for record in result.records)),
            },
        }
        return validate_contribution(contribution)


def _ui_rows_carry_text(sections: dict[str, Any]) -> bool:
    """Whether the ui rows hold definitions, not only the names of objects.

    A36: both routes reported `ui_object_inventory` for the presence of ui rows, and
    the DAO tier produces those from object names alone. UI_DEFINITION is defined as
    the SaveAsText definitions, so it needs a capability that can only be true when
    one was read.
    """
    return any(
        (row.get("text") or row.get("source_paths"))
        for rows in sections["ui"].values()
        for row in rows
    )


_NOT_DOCUMENT_ROLES = {"decision", "interview"}
_NOT_DOCUMENT_FOLDERS = ("interviews/", "target-intent/")


def _is_business_document(record: dict[str, Any]) -> bool:
    if record.get("role") in _NOT_DOCUMENT_ROLES:
        return False
    member = str(record.get("logical_id", "")).split(":", 2)[-1].replace("\\", "/").lower()
    return not member.startswith(_NOT_DOCUMENT_FOLDERS)


def _content_capabilities(sections: dict[str, Any], relations_read: bool = False) -> list[str]:
    capabilities: set[str] = set()
    # Read, not found: a schema/relations.json holding [] is a database that declares no
    # relationship, which is an answer. The rows alone cannot say so.
    if relations_read:
        capabilities.add("declared_relationship_inventory")
    # An export carrying schema/tables.json supplies the same schema evidence a
    # runtime extraction does, which is what makes the two routes interchangeable.
    if sections["databases"]["tables"]:
        capabilities.add("access_schema_inventory")
    if sections["databases"]["fields"]:
        capabilities.add("field_inventory")
    # Read, not found: a database whose tables each listed their indexes and none has one
    # has answered the question, which is a finding about its integrity rather than a gap.
    if sections["databases"]["indexes"] or any("index_count" in row for row in sections["databases"]["tables"]):
        capabilities.add("key_index_inventory")
    if sections["code"]["vba"] or sections["code"]["access_sql"]:
        capabilities.add("vba_query_inventory")
    if any(sections["ui"].values()):
        capabilities.add("ui_object_inventory")
    if _ui_rows_carry_text(sections):
        capabilities.add("ui_definition_text")
    # A carried interview record is INTERVIEW evidence and a target-intent/ record a
    # decision about the replacement; neither is a document about the legacy system, so
    # neither stands in for DOCUMENT. By role, and by folder for a package built before
    # 2.34, whose interviews/ members were declared `documentation`.
    if any(_is_business_document(record)
           for record in sections["evidence_sources"]["documents"]["inventory"]):
        capabilities.add("document_inventory")
    # An export whose tables each state a `connect` value (empty for a local table) read
    # the boundary and found none; that is a finding, not a missing capability.
    if (
        sections["interfaces"]["linked_tables"] or sections["interfaces"]["file_interfaces"]
        or any("connect" in row for row in sections["databases"]["tables"])
    ):
        capabilities.add("boundary_inventory")
    # Only a table that was really counted: an export that listed every table as "not
    # counted" read no data and must not report the class.
    if any(row.get("counted") for row in sections["databases"]["row_counts"]):
        capabilities.add("row_count_inventory")
    return sorted(capabilities)

def _declared_kind(artifact: dict[str, Any]) -> str:
    return {
        "source_export": "vba" if artifact.get("format") == "vba" else "metadata",
        "document": "document", "screenshot": "screenshot", "report": "report", "sample": "sample",
    }.get(artifact["kind"], "metadata")

def _record(item: dict[str, Any], raw: bytes) -> dict[str, Any]:
    record = {key: item.get(key) for key in ("logical_id", "kind", "role", "sha256", "media_type", "object_name") if item.get(key) is not None}
    # Stated explicitly because consumers key on it and an imported record left it
    # empty. One run's screen catalogue looked up every one of its forms and reports
    # by (database, kind, name), missed all of them, and reported all as referenced
    # by nothing - a figure that says the join failed, not that the code is dead.
    database_id = str(item.get("database_id") or "")
    if not database_id:
        logical = str(item.get("logical_id") or "")
        database_id = logical.split(":", 1)[0] if ":" in logical else ""
    if database_id:
        record["database_id"] = database_id
    # Also spelled `name`, because the managed route spells it that way and every
    # consumer keys on (database_id, name). Two routes naming the same property two
    # ways is the defect; carrying both spellings is what fixes it without asking
    # each consumer to know which route produced the row.
    if item.get("object_name") is not None:
        record.setdefault("name", item["object_name"])
    if item["kind"] in TEXT_KINDS:
        text, encoding = decode_text(raw, item.get("encoding"))
        record.update({"text": text.replace("\r\n", "\n").replace("\r", "\n"), "source_encoding": encoding})
    else:
        record["external_only"] = True
    return record

def _route_schema_tables(sections: dict[str, Any], record: dict[str, Any]) -> bool:
    """Expand an imported schema/tables.json into the flat schema inventories.

    Declared by specifications/evidence-layout.yaml as the contract for both supply
    routes. Until this was read, field and index detail existed only in a runtime
    extraction, so Phase 1 could not be reached from an export no matter how complete
    the export was - the constraint looked like a property of exports and was in fact
    a consumer that never opened the file.
    """
    path = str(record.get("path") or record.get("logical_id") or "")
    if not path.replace("\\", "/").endswith("schema/tables.json"):
        return False
    try:
        tables = json.loads(record.get("text") or "[]")
    except (TypeError, ValueError):
        return False
    if not isinstance(tables, list):
        return False
    database_id = str(record.get("logical_id", "")).split(":", 1)[0]
    for table in tables:
        if not isinstance(table, dict):
            continue
        name = table.get("name", "")
        entry = {"database_id": database_id, **{k: v for k, v in table.items() if k not in {"fields", "indexes"}}}
        if isinstance(table.get("indexes"), list):
            # The export listed this table's indexes, so an empty list is the answer "none",
            # and the capability can say the question was asked.
            entry["index_count"] = len(table["indexes"])
        sections["databases"]["tables"].append(entry)
        if table.get("connect"):
            sections["interfaces"]["linked_tables"].append(entry)
        for field in table.get("fields") or []:
            sections["databases"]["fields"].append({"database_id": database_id, "table": name, **field})
        for index in table.get("indexes") or []:
            sections["databases"]["indexes"].append({"database_id": database_id, "table": name, **index})
    return True


def _route_imex_specs(sections: dict[str, Any], record: dict[str, Any]) -> bool:
    """Expand an imported schema/imex-specs.json into the interfaces section.

    Written by `tools/ExportAccessObjects.bas` when some link declares `DSN=`, and the
    same shape `extract_access.ps1` emits, so a bundle assembled from either route
    carries the same evidence - which is what `evidence-layout.yaml` asks of these two
    routes. A17 gave the runtime route this and A21 the exporter; without this function
    the exporter would write a file nothing reads, which is the defect A15 was about.
    """
    path = str(record.get("path") or record.get("logical_id") or "")
    if not path.replace("\\", "/").endswith("schema/imex-specs.json"):
        return False
    try:
        records = json.loads(record.get("text") or "[]")
    except (TypeError, ValueError):
        return False
    if not isinstance(records, list):
        return False
    database_id = str(record.get("logical_id", "")).split(":", 1)[0]
    for entry in records:
        if isinstance(entry, dict):
            sections["interfaces"]["imex_specs"].append(
                {"database_id": database_id, **entry})
    return True



def _load_json(record: dict[str, Any], suffix: str) -> Any:
    """The parsed text of an imported record whose path ends in `suffix`, else None."""
    path = str(record.get("path") or record.get("logical_id") or "")
    if not path.replace("\\", "/").endswith(suffix):
        return None
    try:
        return json.loads(record.get("text") or "null")
    except (TypeError, ValueError):
        return None


def _route_relations(sections: dict[str, Any], record: dict[str, Any]) -> bool:
    """Expand an imported schema/relations.json into the declared-relationship rows.

    Both routes write the file (`extract_access.ps1`, and `ExportAccessObjects.bas` since
    2.34), but nothing read it: it fell through to `databases/objects`, and the data
    catalogue and the Phase 1 entity diagram, which both read
    `databases/declared-relationships.json`, always saw an empty list and reported
    "zero relationships are declared" for a database that declared some.

    One row per field pair, in the shape those two consumers read: `from` is the
    referencing column (the foreign side) and `to` the referenced one (DAO's `Table`).
    An empty file is routed too, and means this database declares none.
    """
    relations = _load_json(record, "schema/relations.json")
    if not isinstance(relations, list):
        return False
    database_id = str(record.get("logical_id", "")).split(":", 1)[0]
    sections["databases"]["declared_relationships"].extend(
        declared_relationships.rows(database_id, relations))
    return True


def _route_project_context(sections: dict[str, Any], record: dict[str, Any]) -> bool:
    """Carry an imported schema/project-context.json into `databases/project-context.json`.

    Startup form, AutoExec presence and the VBA references. One record per database,
    kept whole: the reader of a bundle decides what a broken reference means.
    """
    context = _load_json(record, "schema/project-context.json")
    if not isinstance(context, dict):
        return False
    database_id = str(record.get("logical_id", "")).split(":", 1)[0]
    sections["databases"]["project_context"].append({"database_id": database_id, **context})
    return True


def _route_row_counts(sections: dict[str, Any], record: dict[str, Any]) -> bool:
    """Carry an imported schema/row-counts.json into `databases/row-counts.json`.

    One row per table. A table that was not counted (a linked table, by default) is kept
    with `counted: false` and the reason, so a missing number is stated.
    """
    counts = _load_json(record, "schema/row-counts.json")
    if not isinstance(counts, list):
        return False
    database_id = str(record.get("logical_id", "")).split(":", 1)[0]
    for entry in counts:
        if isinstance(entry, dict):
            sections["databases"]["row_counts"].append({"database_id": database_id, **entry})
    return True


def _route_controls(sections: dict[str, Any], record: dict[str, Any]) -> bool:
    """Expand an imported ui/controls.json into the UI section.

    A55. `tools/ExportAccessObjects.bas` writes a control inventory - one frontend had
    nearly two thousand controls with their captions, positions, visibility and event handlers - and
    `_route_record` had no branch for it, so it fell through to the `else` and landed in
    `databases/objects.json`: hundreds of KB of JSON inside a record, in the section a reader
    takes for a list of database objects.

    Nothing was lost and nothing could read it either. Every control figure in that
    project's Phase 2 was quoted from the unsealed export folder instead of from the bundle, which
    is weaker evidence than the document presented. Routed here, `ui/controls.json` is a
    bundle section like any other and the screen catalogue can carry hidden controls per
    object.
    """
    path = str(record.get("path") or record.get("logical_id") or "")
    if not path.replace("\\", "/").endswith("ui/controls.json"):
        return False
    try:
        records = json.loads(record.get("text") or "[]")
    except (TypeError, ValueError):
        return False
    if not isinstance(records, list):
        return False
    database_id = str(record.get("logical_id", "")).split(":", 1)[0]
    for entry in records:
        if isinstance(entry, dict):
            sections["ui"]["controls"].append({"database_id": database_id, **entry})
    return True


def _route_record(sections: dict[str, Any], record: dict[str, Any]) -> None:
    kind = record["kind"]
    if kind == "metadata" and _route_schema_tables(sections, record):
        return
    if kind == "metadata" and _route_imex_specs(sections, record):
        return
    if kind == "metadata" and _route_controls(sections, record):
        return
    if kind == "metadata" and (_route_relations(sections, record)
                               or _route_project_context(sections, record)
                               or _route_row_counts(sections, record)):
        return
    if kind == "vba": sections["code"]["vba"].append(record)
    elif kind == "access_sql": sections["code"]["access_sql"].append(record)
    elif kind == "sql_server": sections["code"]["sql_server"].append(record)
    elif kind == "form": sections["ui"]["forms"].append(record)
    elif kind == "report": sections["ui"]["reports"].append(record)
    elif kind == "macro": sections["ui"]["macros"].append(record)
    elif kind in {"document", "screenshot", "sample"}:
        bucket = {"document": "documents", "screenshot": "screenshots", "sample": "samples"}[kind]
        sections["evidence_sources"][bucket]["inventory"].append(record)
    else: sections["databases"]["objects"].append(record)
