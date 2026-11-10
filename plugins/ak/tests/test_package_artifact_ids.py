"""A package's artifact is named after the id its rows carry, not after its folder.

The imported adapter records a package's tables under the manifest's logical-id prefix
(`OBE:metadata:schema/tables.json` gives `database_id` OBE), and the acquisition counts a
declared backend as read only when its artifact id is among the database ids that yielded
rows. `init` named the artifact after the folder (`orderbe-export/` became ORDERBE_EXPORT),
so an exported split application's backend declaration never counted and Phase 1 stayed
BLOCKED on `backend_authority_declared` until the owner renamed something by hand.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import yaml

PACKAGE = Path(__file__).resolve().parents[1]
for folder in (PACKAGE, PACKAGE / "scripts", PACKAGE / "contracts"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import build_import_manifest as bim  # noqa: E402


def _package(root: Path, folder: str, prefix: str, tables: list[dict]) -> Path:
    source = root / folder
    (source / "schema").mkdir(parents=True)
    (source / "schema" / "tables.json").write_text(json.dumps(tables), encoding="utf-8")
    (source / "schema" / "relations.json").write_text("[]", encoding="utf-8")
    if prefix == "OFE":
        (source / "forms").mkdir()
        (source / "forms" / "OrderEntry.txt").write_text("Version =20", encoding="utf-8")
        (source / "vba").mkdir()
        (source / "vba" / "OrderRules.bas").write_text("Option Explicit", encoding="utf-8")
        (source / "documents").mkdir()
        (source / "documents" / "order-support-manual.txt").write_text("synthetic manual", encoding="utf-8")
    args = argparse.Namespace(
        producer_id="ExportAccessObjects.bas", producer_version="test", logical_id_prefix=prefix,
        output=None, allow_unclassified=False, dry_run=False, source_database=None)
    manifest, unclassified = bim.build_manifest(source, args)
    assert unclassified == []
    (source / bim.MANIFEST_NAME).write_bytes(
        yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True).encode("utf-8"))
    return source


def _table(name: str) -> dict:
    return {"name": name, "source_table_name": "", "connect": "", "attributes": 0,
            "fields": [{"name": "Id", "type": 4, "size": 4, "required": True}],
            "indexes": [{"name": "PrimaryKey", "primary": True, "unique": True, "fields": ["Id"]}]}


def test_a_split_export_reaches_phase1_with_folders_named_unlike_their_prefixes(tmp_path: Path) -> None:
    from acquisition_orchestrator import run_acquisition

    app_root = tmp_path / "A99"
    inputs = app_root / "input"
    linked = {**_table("OrderHeader"), "source_table_name": "OrderHeader",
              "connect": ";DATABASE=C:/data/order_be.mdb", "attributes": 1073741824}
    _package(inputs, "orderfe-export", "OFE", [_table("LocalSetting"), linked])
    _package(inputs, "orderbe-export", "OBE", [_table("OrderHeader"), _table("Customer")])
    done = subprocess.run(
        [sys.executable, str(PACKAGE / "scripts" / "init_app.py"), "--app-root", str(app_root),
         "--app-id", "A99", "--name-en", "Order Support", "--adopt-existing"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    assert done.returncode == 0, done.stderr

    manifest_path = app_root / "manifest.yaml"
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    by_id = {artifact["id"]: artifact for artifact in manifest["artifacts"]}
    assert {"OFE", "OBE"} <= set(by_id), sorted(by_id)

    # What the owner answers once `init` has asked which package is which.
    by_id["OFE"]["role"] = "frontend"
    by_id["OBE"].update({"role": "backend", "backend_kind": "access_file"})
    manifest["project"]["classification"] = {
        "topology": "split_file", "frontend_format": "exported",
        "source_availability": "exported_only", "backend_kinds": ["access_file"]}
    manifest_path.write_text(yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True), encoding="utf-8")

    result = run_acquisition(manifest_path, app_root / ".ak", (), "run-1")
    assert result.get("bundle_dir"), result
    readiness = json.loads((Path(result["bundle_dir"]) / "phase-readiness.json").read_text(encoding="utf-8"))
    phase1 = readiness["phase1"]
    assert "backend_authority_declared" not in json.dumps(phase1.get("missing", phase1)), phase1
    assert phase1["status"] == "READY", phase1["reasons"]


def test_a_package_whose_manifest_mixes_prefixes_keeps_its_folder_name(tmp_path: Path) -> None:
    import init_app

    source = _package(tmp_path, "mixed-export", "OFE", [_table("LocalSetting")])
    manifest = yaml.safe_load((source / bim.MANIFEST_NAME).read_text(encoding="utf-8"))
    manifest["files"][0]["logical_id"] = "OTHER:" + manifest["files"][0]["logical_id"].split(":", 1)[1]
    (source / bim.MANIFEST_NAME).write_text(yaml.safe_dump(manifest), encoding="utf-8")
    assert init_app._package_prefix(source) is None
    assert init_app._package_id(source, set()) == "MIXED_EXPORT"
    # A prefix already taken by another artifact falls back to the folder name too.
    clean = _package(tmp_path, "orderfe-export", "OFE", [_table("LocalSetting")])
    assert init_app._package_id(clean, {"OFE"}) == "ORDERFE_EXPORT"
