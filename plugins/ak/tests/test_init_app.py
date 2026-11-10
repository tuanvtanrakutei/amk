from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import init_app

PACKAGE = Path(__file__).resolve().parents[1]


def run_init(app_root: Path, app_id: str, *extra: str) -> str:
    result = subprocess.run(
        [sys.executable, str(PACKAGE / "scripts" / "init_app.py"),
         "--app-root", str(app_root), "--app-id", app_id,
         "--name-en", "Test App", *extra],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    assert result.returncode == 0, result.stderr or result.stdout
    return result.stdout


def _sources(root: Path) -> Path:
    """A source tree in the shape this kit's own extractor produces."""
    (root / "access").mkdir(parents=True)
    (root / "forms").mkdir()
    (root / "queries").mkdir()
    (root / "schema").mkdir()
    return root


# Two Access databases are a split application, not a monolith with two frontends.
# The wrong role is the costly part: nothing then declares an authoritative backend,
# so Phase 1 can never leave BLOCKED however complete the extraction is.
def test_two_access_databases_are_classified_as_a_split_application(tmp_path: Path) -> None:
    app_root = tmp_path / "A98"
    sources = _sources(app_root / "sources")
    (sources / "access" / "frontend.mdb").write_bytes(b"x")
    (sources / "access" / "data.mdb").write_bytes(b"x")

    classification, artifacts = init_app.discover_sources(app_root)

    assert classification["topology"] == "split_file"
    assert classification["backend_kinds"] == ["access_file"]
    databases = [item for item in artifacts if item["kind"] == "access_database"]
    assert len(databases) == 2
    # Which file is authoritative cannot be read off the filesystem, so the role is
    # left explicitly unknown for a human rather than guessed from a filename.
    assert {item["role"] for item in databases} == {"unknown"}


def test_a_single_access_database_stays_a_monolith(tmp_path: Path) -> None:
    app_root = tmp_path / "A98"
    sources = _sources(app_root / "sources")
    (sources / "access" / "only.mdb").write_bytes(b"x")

    classification, artifacts = init_app.discover_sources(app_root)

    assert classification["topology"] == "monolith"
    assert classification["backend_kinds"] == ["embedded_access"]
    assert [item["role"] for item in artifacts if item["kind"] == "access_database"] == ["frontend"]


# A Japanese name - the norm in this kit's target systems - lost every character to
# the id sanitize, so distinct objects collapsed onto one base and were separated by
# an arrival-order counter that changed whenever the file order did.
def test_non_ascii_names_get_stable_distinct_ids(tmp_path: Path) -> None:
    app_root = tmp_path / "A98"
    sources = _sources(app_root / "sources")
    (sources / "forms" / "共通ルーチン.txt").write_text("Version =20", encoding="utf-8")
    (sources / "forms" / "印刷設定.txt").write_text("Version =20", encoding="utf-8")

    _, first = init_app.discover_sources(app_root)
    _, second = init_app.discover_sources(app_root)

    ids = [item["id"] for item in first]
    assert len(set(ids)) == 2, ids
    assert not any(item["id"] == "ART" for item in first)
    # Derived from the name, so a second pass produces the same ids.
    assert ids == [item["id"] for item in second]


# extract_access.ps1 writes object definitions as .txt under forms/, reports/,
# macros/ and vba/. Classifying by extension alone dropped all of it into the
# catch-all sample bucket, so the package did not recognize its own output.
def test_the_kits_own_export_layout_is_recognized(tmp_path: Path) -> None:
    app_root = tmp_path / "A98"
    sources = _sources(app_root / "sources")
    (sources / "forms" / "OrderEntry.txt").write_text("Version =20", encoding="utf-8")
    (sources / "schema" / "tables.txt").write_text("{}", encoding="utf-8")
    (sources / "queries" / "qOrders.sql").write_text("SELECT 1;", encoding="utf-8")

    classification, artifacts = init_app.discover_sources(app_root)

    by_id = {item["id"]: item for item in artifacts}
    assert by_id["ORDERENTRY"]["format"] == "form"
    assert by_id["ORDERENTRY"]["kind"] == "source_export"
    assert by_id["TABLES"]["format"] == "table_schema"
    # Query SQL exported out of an Access database is not evidence of a SQL Server
    # backend; only .sql outside a queries/ folder implies a server.
    assert classification["backend_kinds"] == ["embedded_access"]


def test_the_evidence_directory_decides_what_a_document_is(tmp_path: Path) -> None:
    """A89. A setup guide (.txt) and a legacy workbook (.xls) were filed as samples."""
    app_root = tmp_path / "A97"
    for relative in ("input/documents/setup-guide.txt", "input/shared-docs/system-list.xls",
                     "input/samples/order-sheet.xls"):
        path = app_root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")

    _, artifacts = init_app.discover_sources(app_root)

    kinds = {item["source_ref"]["value"]: (item["kind"], item["format"]) for item in artifacts}
    assert kinds["input/documents/setup-guide.txt"] == ("document", "txt")
    assert kinds["input/shared-docs/system-list.xls"] == ("document", "xls")
    assert kinds["input/samples/order-sheet.xls"] == ("sample", "xls")


def test_sql_outside_a_queries_folder_still_implies_a_server(tmp_path: Path) -> None:
    app_root = tmp_path / "A98"
    sources = _sources(app_root / "sources")
    (sources / "sql").mkdir()
    (sources / "sql" / "schema.sql").write_text("CREATE TABLE t (id int);", encoding="utf-8")

    classification, _ = init_app.discover_sources(app_root)

    assert classification["backend_kinds"] == ["sql_server"]


# A generated manifest declared a graph runtime, its version and its refresh policy.
# None of it survives: derivation needs no runtime, no version pin and no policy, so a
# manifest that still carried the block would be describing machinery that is gone.
def test_generated_v22_manifest_declares_no_graph_runtime() -> None:
    import yaml

    text = init_app.manifest_v22_text(
        "A98", "Order Support",
        {"topology": "monolith", "frontend_format": "mdb", "source_availability": "full", "backend_kinds": ["embedded_access"]},
        [],
    )
    data = yaml.safe_load(text)
    assert "graphify" not in data
    assert set(data) == {"version", "app", "project", "artifacts"}


# --- the guide to input/ ------------------------------------------------------
#
# It belongs to the kit, not to a project: it explains what each evidence class can
# establish, which is the same in every workspace. What a particular project still
# needs is the evidence request in output/, regenerated as the run learns - so the
# two must not merge, and this guide must name no project.


def test_init_writes_the_input_guide(tmp_path: Path) -> None:
    root = tmp_path / "T01"
    run_init(root, "T01")
    guide = root / "input" / "README.md"
    assert guide.is_file(), "init must write input/README.md"
    text = guide.read_text(encoding="utf-8")
    assert "DOCUMENT" in text and "SCREENSHOT" in text and "SAMPLE_DATA" in text
    assert "ExportAccessObjects" in text


def test_the_guide_names_no_project(tmp_path: Path) -> None:
    """A shared template carrying one project's counts is a template nobody trusts."""
    text = (PACKAGE / "templates" / "input.README.md").read_text(encoding="utf-8")
    # Any project id, not only the one that once leaked: a guard keyed to one name
    # would itself be a record of that project.
    found = re.findall(r"\bA0[0-9]\b", text)
    assert not found, f"the shared guide must not name a project id: {found}"
    for leaked in ("受注データ", "L:"):
        assert leaked not in text, f"the shared guide must not name {leaked!r}"


def test_adopting_a_workspace_does_not_overwrite_an_edited_guide(tmp_path: Path) -> None:
    """`init` refuses a workspace that already holds kit-owned files, so the case
    that matters is adopting a directory somebody laid out by hand and annotated."""
    root = tmp_path / "T02"
    (root / "input").mkdir(parents=True)
    guide = root / "input" / "README.md"
    guide.write_text("notes I wrote myself\n", encoding="utf-8")
    run_init(root, "T02", "--adopt-existing")
    assert guide.read_text(encoding="utf-8") == "notes I wrote myself\n"


def test_migrating_an_older_workspace_adds_the_guide(tmp_path: Path) -> None:
    """A workspace created before the guide existed should gain one on migration."""
    import migrate_workspace as migrate

    root = tmp_path / "T03"
    (root / "sources" / "access").mkdir(parents=True)
    (root / "sources" / "access" / "x.mdb").write_text("db", encoding="utf-8")
    migrate.apply(root, migrate.plan(root))
    assert (root / "input" / "README.md").is_file()


def test_the_workspace_gitignore_covers_what_init_actually_creates(tmp_path: Path) -> None:
    """The template drifted a whole layout behind the workspace it is written into.

    2.10.0 renamed `sources/` to `input/` and moved `runs/`, `snapshots/` and
    `staging/` under `.ak/`, and `templates/app.gitignore` kept only the older names.
    Nothing failed, which is why it survived: a rule that matches no path is
    indistinguishable from a rule that matches nothing worth ignoring. The cost showed
    up on a real project - two production Access databases sitting untracked but not
    ignored inside an application repository shared with another developer, one
    `git add .` away from being pushed.

    This asserts the semantics rather than the text, because the defect was that the
    text looked entirely reasonable.
    """
    if not shutil.which("git"):
        pytest.skip("git is not on PATH; this test asserts real ignore semantics")
    app_root = tmp_path / "A99"
    run_init(app_root, "A99")

    (app_root / "input" / "access" / "app.mdb").write_bytes(b"not a real database")
    (app_root / "input" / "access" / "DATA.MDB").write_bytes(b"not a real database")
    snapshot = app_root / ".ak" / "snapshots" / "acquire-1"
    snapshot.mkdir(parents=True, exist_ok=True)
    (snapshot / "copy.mdb").write_bytes(b"not a real database")
    bundle = app_root / ".ak" / "bundles" / "2026-01-01-abcdef12"
    bundle.mkdir(parents=True, exist_ok=True)
    (bundle / "bundle.json").write_text("{}", encoding="utf-8")

    subprocess.run(["git", "init", "--quiet"], cwd=app_root, check=True,
                   capture_output=True, text=True)
    listed = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=app_root, check=True, capture_output=True, text=True, encoding="utf-8",
        errors="replace").stdout

    databases = [line for line in listed.splitlines() if line.lower().endswith(".mdb")]
    assert databases == [], databases
    # The sealed bundle is the evidence a later phase cites. Ignoring the raw
    # databases must not take it with them.
    assert any("bundle.json" in line for line in listed.splitlines()), listed


def test_init_writes_the_interview_guide_without_claiming_interview_evidence(
    tmp_path: Path,
) -> None:
    """Two changes that only work together, so they are asserted together.

    `input/interviews/` is the one evidence class no command in this kit produces, and
    the schema requires a name and a date *inside* the file - which a bare directory
    cannot tell anybody. So `init` writes a guide there. That is only safe because
    `evidence_classes._has_files` skips the kit's own guides: writing this file
    without that rule would report INTERVIEW evidence present on every freshly
    initialized project, and Phases 5 and 6 would read better than they are.
    """
    import sys

    sys.path.insert(0, str(PACKAGE / "contracts"))
    import evidence_classes

    app_root = tmp_path / "A99"
    run_init(app_root, "A99")

    guide = app_root / "input" / "interviews" / "README.md"
    assert guide.is_file(), "init must write input/interviews/README.md"
    text = guide.read_text(encoding="utf-8")
    assert "recorded_on" in text, "the guide must name what the schema requires"
    assert "EC-01" in text, "and why the class carries the weight it does"

    assert "INTERVIEW" not in evidence_classes.observe(set(), app_root)


# An owner on macOS or Linux receives the export as a .zip made on a Windows host. Windows
# archivers write member names with a backslash, which a Unix extractor takes for part of a
# file name; the package must still land in forms/, queries/ and schema/ and be classified
# from there, exactly as it is on the machine that made it.
def test_a_zip_made_on_windows_initializes_the_same_on_any_platform(tmp_path: Path) -> None:
    import zipfile

    SEP = chr(92)  # the separator a Windows archiver writes
    archive = tmp_path / "export.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(f"forms{SEP}OrderEntry.txt", "Version =20")
        bundle.writestr(f"forms{SEP}印刷設定.txt", "Version =20")
        bundle.writestr(f"queries{SEP}qOrders.sql", "SELECT 1;")
        bundle.writestr(f"schema{SEP}tables.txt", "{}")

    app_root = tmp_path / "A97"
    run_init(app_root, "A97", "--source", str(archive))

    inputs = app_root / "input"
    assert (inputs / "forms" / "OrderEntry.txt").is_file()
    assert (inputs / "forms" / "印刷設定.txt").is_file()
    assert (inputs / "queries" / "qOrders.sql").is_file()
    assert not [p for p in inputs.iterdir() if "\\" in p.name], "a backslash must never end up in a file name"

    _, artifacts = init_app.discover_sources(app_root)
    by_id = {a["id"]: a for a in artifacts}
    assert by_id["ORDERENTRY"]["kind"] == "source_export"
    assert by_id["ORDERENTRY"]["acquisition"] == "imported"
    assert all(a["acquisition"] == "imported" for a in artifacts), "an export needs no Access runtime"


# A package must be able to carry the evidence only a person can supply. Evidence classes
# are read from input/<folder>, and a package unpacks into a folder of its own, so these
# members used to count as nothing and Phase 4 stayed blocked for an owner holding only
# the package.
def _evidence_package(tmp_path: Path, with_evidence: bool = True, with_interviews: bool = False,
                      with_target_intent: bool = False) -> Path:
    import argparse
    import build_import_manifest as bim

    source = tmp_path / "export"
    (source / "forms").mkdir(parents=True)
    (source / "forms" / "OrderEntry.txt").write_text("Version =20", encoding="utf-8")
    if with_evidence:
        for folder, name in (("samples", "受注サンプル.csv"), ("screenshots", "order-entry.png"),
                             ("documents", "spec.pdf"), ("report-samples", "invoice.pdf")):
            (source / folder).mkdir()
            (source / folder / name).write_bytes(b"synthetic " + name.encode("utf-8"))
    if with_interviews:
        (source / "interviews").mkdir()
        (source / "interviews" / "Order Support 2026-01-05.md").write_bytes(b"Q1: Is the form used? A: yes (synthetic)")
        (source / "interviews" / "受注確認.md").write_bytes("合成の回答".encode("utf-8"))
    if with_target_intent:
        (source / "target-intent").mkdir()
        (source / "target-intent" / "TI-001 drop the fax export.md").write_bytes(
            b"# TI-001\n\nDecided by: Order Support lead (synthetic), 2026-10-01. The fax export is dropped.\n")
    args = argparse.Namespace(
        producer_id="ExportAccessObjects.bas", producer_version="test", logical_id_prefix="APP",
        output=None, allow_unclassified=False, dry_run=False, source_database=None)
    manifest, unclassified = bim.build_manifest(source, args)
    assert unclassified == []
    import yaml
    manifest_path = source / bim.MANIFEST_NAME
    manifest_path.write_bytes(yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True).encode("utf-8"))
    archive = tmp_path / "pkg.zip"
    bim.write_package_zip(source, manifest_path, manifest["files"], archive)
    return archive


def test_a_package_carries_samples_screenshots_and_documents_as_evidence(tmp_path: Path) -> None:
    import evidence_classes

    archive = _evidence_package(tmp_path)
    app_root = tmp_path / "A96"
    run_init(app_root, "A96", "--source", str(archive))

    found = evidence_classes.observe(set(), app_root)
    for name in ("SAMPLE_DATA", "SCREENSHOT", "DOCUMENT", "OUTPUT_SAMPLE"):
        assert name in found, (name, found)
    inventory = {(r["evidence_class"], Path(r["path"]).name) for r in evidence_classes.supplied_inventory(app_root)}
    assert ("SAMPLE_DATA", "受注サンプル.csv") in inventory
    # The package itself stays whole, so the adapter still verifies every member.
    assert (app_root / "input" / "pkg" / "samples" / "受注サンプル.csv").is_file()


def test_a_package_carries_interview_records_as_interview_evidence(tmp_path: Path) -> None:
    import evidence_classes

    archive = _evidence_package(tmp_path, with_evidence=False, with_interviews=True)
    app_root = tmp_path / "A99"
    run_init(app_root, "A99", "--source", str(archive))

    assert (app_root / "input" / "interviews" / "Order Support 2026-01-05.md").is_file()
    assert (app_root / "input" / "interviews" / "受注確認.md").is_file()
    assert "INTERVIEW" in evidence_classes.observe(set(), app_root)
    # The package stays whole, so the adapter still verifies every member.
    assert (app_root / "input" / "pkg" / "interviews" / "受注確認.md").is_file()


def test_a_tampered_carried_interview_is_refused(tmp_path: Path) -> None:
    import zipfile

    good = _evidence_package(tmp_path, with_evidence=False, with_interviews=True)
    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(good) as source, zipfile.ZipFile(tampered, "w") as target:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename.startswith("interviews/"):
                data += b" edited"
            target.writestr(info.filename, data)

    app_root = tmp_path / "A98"
    result = subprocess.run(
        [sys.executable, str(PACKAGE / "scripts" / "init_app.py"), "--app-root", str(app_root),
         "--app-id", "A98", "--name-en", "Test App", "--source", str(tampered)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    assert result.returncode != 0
    assert "digest" in result.stderr
    assert not (app_root / "input" / "interviews").exists() or not any((app_root / "input" / "interviews").iterdir())


def test_a_different_interview_already_in_input_stops_init_before_anything_is_copied(tmp_path: Path) -> None:
    archive = _evidence_package(tmp_path, with_evidence=False, with_interviews=True)
    app_root = tmp_path / "A97"
    (app_root / "input" / "interviews").mkdir(parents=True)
    (app_root / "input" / "interviews" / "Order Support 2026-01-05.md").write_bytes(b"someone else's record")
    result = subprocess.run(
        [sys.executable, str(PACKAGE / "scripts" / "init_app.py"), "--app-root", str(app_root),
         "--app-id", "A97", "--name-en", "Test App", "--adopt-existing", "--source", str(archive)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    assert result.returncode != 0
    assert "already exists" in result.stderr
    assert not (app_root / "input" / "interviews" / "受注確認.md").exists()


def test_a_tampered_carried_sample_is_refused(tmp_path: Path) -> None:
    import zipfile

    good = _evidence_package(tmp_path)
    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(good) as source, zipfile.ZipFile(tampered, "w") as target:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename.startswith("samples/"):
                data += b" edited"
            target.writestr(info.filename, data)

    app_root = tmp_path / "A95"
    result = subprocess.run(
        [sys.executable, str(PACKAGE / "scripts" / "init_app.py"), "--app-root", str(app_root),
         "--app-id", "A95", "--name-en", "Test App", "--source", str(tampered)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    assert result.returncode != 0
    assert "digest" in result.stderr
    assert not (app_root / "input" / "samples").exists() or not any((app_root / "input" / "samples").iterdir())


def test_a_package_without_evidence_folders_is_unchanged(tmp_path: Path) -> None:
    import evidence_classes

    archive = _evidence_package(tmp_path, with_evidence=False)
    app_root = tmp_path / "A94"
    run_init(app_root, "A94", "--source", str(archive))

    assert evidence_classes.observe(set(), app_root) == {}
    assert not (app_root / "input" / "samples").exists() or not any((app_root / "input" / "samples").iterdir())


def test_init_defaults_root_to_cwd_and_name_to_app_id(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, str(PACKAGE / "scripts" / "init_app.py"), "--app-id", "A93"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        cwd=tmp_path)
    assert result.returncode == 0, result.stderr or result.stdout
    manifest = (tmp_path / "A93" / "manifest.yaml").read_text(encoding="utf-8")
    assert 'name_en: "A93"' in manifest
    assert "Defaults used: --name-en A93, --root" in result.stdout


def test_init_reports_no_defaults_when_everything_is_explicit(tmp_path: Path) -> None:
    assert "Defaults used" not in run_init(tmp_path / "A92", "A92")


# A hand-over to an owner who never had the workspace: the scope decisions already taken have
# to travel in the zip, or the owner's run reopens every one of them.
def test_a_package_carries_scope_decisions_as_target_intent_evidence(tmp_path: Path) -> None:
    import evidence_classes

    archive = _evidence_package(tmp_path, with_evidence=False, with_target_intent=True)
    app_root = tmp_path / "A99"
    run_init(app_root, "A99", "--source", str(archive))

    lifted = app_root / "input" / "target-intent" / "TI-001 drop the fax export.md"
    assert lifted.is_file()
    assert "TARGET_INTENT" in evidence_classes.observe(set(), app_root)
    # The package stays whole, so the adapter still verifies every member.
    assert (app_root / "input" / "pkg" / "target-intent" / "TI-001 drop the fax export.md").is_file()


def test_a_tampered_carried_decision_is_refused(tmp_path: Path) -> None:
    import zipfile

    good = _evidence_package(tmp_path, with_evidence=False, with_target_intent=True)
    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(good) as source, zipfile.ZipFile(tampered, "w") as target:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename.startswith("target-intent/"):
                data += b" edited"
            target.writestr(info.filename, data)

    app_root = tmp_path / "A98"
    result = subprocess.run(
        [sys.executable, str(PACKAGE / "scripts" / "init_app.py"), "--app-root", str(app_root),
         "--app-id", "A98", "--name-en", "Test App", "--source", str(tampered)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    assert result.returncode != 0
    assert "digest" in result.stderr
    assert not (app_root / "input" / "target-intent" / "TI-001 drop the fax export.md").exists()


def test_a_different_decision_already_in_input_stops_init(tmp_path: Path) -> None:
    archive = _evidence_package(tmp_path, with_evidence=False, with_target_intent=True)
    app_root = tmp_path / "A97"
    (app_root / "input" / "target-intent").mkdir(parents=True)
    (app_root / "input" / "target-intent" / "TI-001 drop the fax export.md").write_bytes(b"a different decision")
    result = subprocess.run(
        [sys.executable, str(PACKAGE / "scripts" / "init_app.py"), "--app-root", str(app_root),
         "--app-id", "A97", "--name-en", "Test App", "--adopt-existing", "--source", str(archive)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    assert result.returncode != 0
    assert "already exists" in result.stderr
    assert (app_root / "input" / "target-intent" / "TI-001 drop the fax export.md").read_bytes() == b"a different decision"
