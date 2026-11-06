"""The route an owner without Windows takes: one zip from the export machine, `init --source` here.

Everything is synthetic (invented object names and values) and uses only pathlib, zipfile
and subprocess with ``sys.executable``, so the same test runs on Windows, Linux and macOS.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import yaml
from adapters.base import AcquisitionRequest
from adapters.imported_sources.adapter import ImportedSourcesAdapter

PACKAGE = Path(__file__).resolve().parents[1]
CLASSIFICATION = {
    "topology": "monolith", "frontend_format": "exported",
    "source_availability": "exported_only", "backend_kinds": ["unknown_boundary"],
}
TABLES = [{
    "name": "tblWidget", "source_table_name": "", "connect": "", "attributes": 0,
    "fields": [{"name": "WidgetId", "type": "Long", "size": 4, "required": True},
               {"name": "Label", "type": "Text", "size": 40, "required": False}],
    "indexes": [{"name": "PrimaryKey", "primary": True, "unique": True, "fields": ["WidgetId"]}],
}]


def _export(root: Path) -> Path:
    """An export folder in the shape tools/ExportAccessObjects.bas writes."""
    for folder in ("forms", "queries", "vba", "schema", "ui"):
        (root / folder).mkdir(parents=True)
    (root / "forms" / "frmWidgetEntry.txt").write_text("Version =20\nCaption = \"Widget entry\"\n", encoding="utf-8", newline="\n")
    (root / "queries" / "qWidgetsByLabel.sql").write_text("SELECT * FROM tblWidget;\n", encoding="utf-8", newline="\n")
    (root / "vba" / "modWidgets.txt").write_text("Option Explicit\n", encoding="utf-8", newline="\n")
    (root / "schema" / "tables.json").write_text(json.dumps(TABLES), encoding="utf-8")
    (root / "ui" / "controls.json").write_text("[]", encoding="utf-8")
    (root / "export-manifest.txt").write_text("forms=1\nskipped=\n", encoding="utf-8", newline="\n")
    return root


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=False)


def _pack(export: Path, target: Path, database: Path | None = None) -> subprocess.CompletedProcess:
    args = [str(PACKAGE / "scripts" / "ak.py"), "import-sources", "--source", str(export),
            "--producer-id", "ExportAccessObjects.bas", "--producer-version", "test",
            "--logical-id-prefix", "SYNAPP", "--zip", str(target)]
    if database:
        args += ["--source-database", str(database)]
    return _run(*args)


def _init(app_root: Path, source: Path) -> subprocess.CompletedProcess:
    return _run(str(PACKAGE / "scripts" / "init_app.py"), "--app-root", str(app_root),
                "--app-id", app_root.name, "--name-en", "Synthetic App", "--source", str(source))


def _acquire(app_root: Path):
    manifest = yaml.safe_load((app_root / "manifest.yaml").read_text(encoding="utf-8"))
    adapter = ImportedSourcesAdapter()
    plan = adapter.plan(AcquisitionRequest("SYNAPP", CLASSIFICATION, tuple(manifest["artifacts"]), app_root))
    return manifest, adapter, adapter.acquire(plan)


def test_a_package_zip_round_trips_through_init_and_verification(tmp_path: Path) -> None:
    database = tmp_path / "legacy.mdb"
    database.write_bytes(b"synthetic stand-in for a database file")
    packed = _pack(_export(tmp_path / "export"), tmp_path / "SYNAPP-export.zip", database)
    assert packed.returncode == 0, packed.stderr or packed.stdout

    with zipfile.ZipFile(tmp_path / "SYNAPP-export.zip") as archive:
        names = archive.namelist()
    assert "import-source-manifest.yaml" in names
    assert all("\\" not in name for name in names)
    assert len(names) == 7  # six exported files and the manifest

    app_root = tmp_path / "SYNAPP"
    initialised = _init(app_root, tmp_path / "SYNAPP-export.zip")
    assert initialised.returncode == 0, initialised.stderr or initialised.stdout
    manifest, adapter, result = _acquire(app_root)
    [artifact] = manifest["artifacts"]
    assert artifact["format"] == "directory" and artifact["acquisition"] == "imported"
    assert (app_root / Path(*artifact["source_ref"]["value"].split("/")) / "import-source-manifest.yaml").is_file()

    assert result.failures == () and result.status == "VALID"
    contribution = adapter.normalize(result)
    assert len(contribution["ui"]["forms"]) == 1
    assert len(contribution["code"]["access_sql"]) == 1
    assert {"access_schema_inventory", "field_inventory", "key_index_inventory"} <= set(
        contribution["provenance"]["capabilities"])
    # The database digest travels with the package, which is what a later drift check reads.
    digests = {item["sha256"] for item in contribution["provenance"]["exported_from"].values()}
    assert digests == {hashlib.sha256(database.read_bytes()).hexdigest()}


def test_the_zip_is_the_same_bytes_every_time(tmp_path: Path) -> None:
    export = _export(tmp_path / "export")
    assert _pack(export, tmp_path / "one.zip").returncode == 0
    assert _pack(export, tmp_path / "two.zip").returncode == 0
    assert (tmp_path / "one.zip").read_bytes() == (tmp_path / "two.zip").read_bytes()


def test_an_edited_or_extended_package_is_refused(tmp_path: Path) -> None:
    assert _pack(_export(tmp_path / "export"), tmp_path / "SYNAPP-export.zip").returncode == 0
    app_root = tmp_path / "SYNAPP"
    assert _init(app_root, tmp_path / "SYNAPP-export.zip").returncode == 0
    manifest, _, _ = _acquire(app_root)
    package = app_root / Path(*manifest["artifacts"][0]["source_ref"]["value"].split("/"))

    (package / "forms" / "frmWidgetEntry.txt").write_text("Version =20\nCaption = \"edited\"\n", encoding="utf-8", newline="\n")
    assert {item["reason"] for item in _acquire(app_root)[2].failures} == {"HASH_MISMATCH"}

    (package / "notes.txt").write_text("added by hand\n", encoding="utf-8")
    assert {item["reason"] for item in _acquire(app_root)[2].failures} == {"UNDECLARED_PACKAGE_MEMBER"}


def test_a_zip_without_the_manifest_is_still_read_as_loose_files(tmp_path: Path) -> None:
    export = _export(tmp_path / "export")
    loose = tmp_path / "loose.zip"
    with zipfile.ZipFile(loose, "w") as archive:
        archive.write(export / "queries" / "qWidgetsByLabel.sql", "queries/qWidgetsByLabel.sql")
    app_root = tmp_path / "SYNAPP"
    assert _init(app_root, loose).returncode == 0
    manifest = yaml.safe_load((app_root / "manifest.yaml").read_text(encoding="utf-8"))
    assert [item["format"] for item in manifest["artifacts"]] == ["access_sql"]


def test_a_package_zip_may_not_be_written_inside_the_export(tmp_path: Path) -> None:
    export = _export(tmp_path / "export")
    packed = _pack(export, export / "inside.zip")
    assert packed.returncode != 0
    assert not (export / "inside.zip").exists()


def _unpacked(tmp_path: Path, name: str, prefix: str) -> Path:
    """A package as an owner would have it unpacked, under the given folder name."""
    export = _export(tmp_path / f"export-{name}")
    zipped = tmp_path / f"{name}.zip"
    args = [str(PACKAGE / "scripts" / "ak.py"), "import-sources", "--source", str(export),
            "--producer-id", "ExportAccessObjects.bas", "--producer-version", "test",
            "--logical-id-prefix", prefix, "--zip", str(zipped)]
    assert _run(*args).returncode == 0
    target = tmp_path / "both" / name
    with zipfile.ZipFile(zipped) as archive:
        archive.extractall(target)
    return target


def test_two_packages_are_a_split_application_with_roles_left_to_the_owner(tmp_path: Path) -> None:
    _unpacked(tmp_path, "FRONT", "SYNFRONT")
    _unpacked(tmp_path, "DATA", "SYNDATA")
    app_root = tmp_path / "SYNAPP"
    initialised = _init(app_root, tmp_path / "both")
    assert initialised.returncode == 0, initialised.stderr or initialised.stdout
    manifest = yaml.safe_load((app_root / "manifest.yaml").read_text(encoding="utf-8"))
    assert [item["format"] for item in manifest["artifacts"]] == ["directory", "directory"]
    assert {item["role"] for item in manifest["artifacts"]} == {"unknown"}
    assert manifest["project"]["classification"]["topology"] == "split_file"
    assert "Split application detected" in initialised.stdout
    # Once the owner has set the roles the packages still verify.
    for item, role in zip(manifest["artifacts"], ("frontend", "backend")):
        item["role"] = role
    (app_root / "manifest.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    assert _acquire(app_root)[2].status == "VALID"


def test_one_package_keeps_the_frontend_role(tmp_path: Path) -> None:
    _unpacked(tmp_path, "FRONT", "SYNFRONT")
    app_root = tmp_path / "SYNAPP"
    assert _init(app_root, tmp_path / "both").returncode == 0
    manifest = yaml.safe_load((app_root / "manifest.yaml").read_text(encoding="utf-8"))
    assert [item["role"] for item in manifest["artifacts"]] == ["frontend"]


def test_a_manifest_at_the_root_of_input_is_refused_with_the_fix(tmp_path: Path) -> None:
    import init_app
    import pytest

    app_root = tmp_path / "SYNAPP"
    package = _unpacked(tmp_path, "FRONT", "SYNFRONT")
    (app_root / "input").mkdir(parents=True)
    for path in package.rglob("*"):
        if path.is_file():
            target = app_root / "input" / path.relative_to(package)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(path.read_bytes())
    with pytest.raises(SystemExit) as refused:
        init_app.discover_sources(app_root)
    assert "own" in str(refused.value) and "import-source-manifest.yaml" in str(refused.value)
