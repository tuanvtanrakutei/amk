"""The catalogues, and the two defects that got past reading the code.

Both were found by comparing generated output against numbers already established,
not by review, and both were silent:

  - Node ids are slugs, so a lookup built from `{database}:{kind}:{name}` missed every
    time. Every object read "referenced by 0" and the unreferenced list claimed all
    118 against 26. A dict miss returns a default; nothing raises.
  - `metadata.returns_records` is True for an UPDATE, so trusting it reported "0 of 79
    queries write" about a database with four writers, one of which multiplies a
    quantity by 1.5 with no guard.

Each has a test here that fails if the shortcut comes back.
"""
from __future__ import annotations

import io
import json
import re
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "scripts"))
sys.path.insert(0, str(PACKAGE / "contracts"))

import generate_catalogues as catalogues  # noqa: E402

FE, BE = "FRONT_1111", "BACK_2222"


def write(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    io.open(path, "w", encoding="utf-8", newline="\n").write(
        json.dumps(payload, ensure_ascii=False, indent=1))


@pytest.fixture()
def workspace(tmp_path: Path) -> Path:
    root = tmp_path / "T01"
    bundle = root / ".ak" / "bundles" / "bundle-abc"
    write(bundle / "bundle.json", {"id": "bundle-abc"})
    write(bundle / "databases" / "tables.json", [
        {"database_id": BE, "name": "受注データ", "kind": "table",
         "metadata": {"linked": False, "connect": "", "source_table_name": ""}},
        {"database_id": BE, "name": "元受注データ", "kind": "table",
         "metadata": {"linked": True, "connect": "Text;FMT=Delimited;HDR=NO",
                      "source_table_name": "order#txt"}},
        {"database_id": FE, "name": "商品情報", "kind": "table", "metadata": {}},
    ])
    write(bundle / "databases" / "fields.json", [
        {"database_id": BE, "name": "伝票番号", "table": "受注データ", "type": 4,
         "size": 4, "required": True},
        {"database_id": BE, "name": "出荷日付", "table": "受注データ", "type": 10,
         "size": 8, "required": False},
        {"database_id": BE, "name": "出荷数量", "table": "受注データ", "type": 7,
         "size": 8, "required": False},
        {"database_id": FE, "name": "商品コード", "table": "商品情報", "type": 4,
         "size": 4, "required": True},
    ])
    write(bundle / "databases" / "indexes.json", [
        {"database_id": BE, "name": "key_1", "table": "受注データ",
         "fields": ["伝票番号"], "primary": True, "unique": True},
    ])
    write(bundle / "databases" / "declared-relationships.json", [])
    # The link declares a DSN, which is what makes the specification tables worth
    # reading: with HDR=NO the columns are positional and the spec is the only
    # declaration of what those positions mean.
    write(bundle / "interfaces" / "linked-tables.json", [
        {"database_id": BE, "name": "元受注データ", "connect": "Text;FMT=Delimited;HDR=NO;IMEX=2;DSN=order_spec;DATABASE=L:\\x"},
    ])
    # Every field of every row, the way the extractor emits them.
    write(bundle / "interfaces" / "imex-specs.json", [
        {"database_id": BE, "table": "MSysIMEXSpecs", "status": "read", "reason": "",
         "rows": [{"SpecID": "1", "SpecName": "order_spec", "FileType": "932"}]},
        {"database_id": BE, "table": "MSysIMEXColumns", "status": "read", "reason": "",
         "rows": [
             {"SpecID": "1", "FieldName": "商品コード", "Start": "1", "Width": "7"},
             {"SpecID": "1", "FieldName": "数量", "Start": "8", "Width": "5"},
         ]},
    ])
    # Two boundary files, one each way. The outbound one declares no format, which is
    # the normal state: a declaration says where a file goes, not what is in it.
    write(bundle / "interfaces" / "file-interfaces.json", [
        {"database_id": FE, "name": "order.txt", "path": "L:/in/order.txt",
         "direction": "inbound", "format": "Delimited;HDR=NO"},
        {"database_id": FE, "name": "shipping.dat", "path": "L:/out/shipping.dat",
         "direction": "outbound"},
    ])
    write(bundle / "ui" / "forms" / "inventory.json", [
        {"database_id": FE, "name": "メインメニュー", "kind": "form"},
        {"database_id": FE, "name": "商品検索", "kind": "form"},
    ])
    write(bundle / "ui" / "reports" / "inventory.json", [
        {"database_id": FE, "name": "ピッキングリスト", "kind": "report"},
        {"database_id": BE, "name": "ピッキングリスト", "kind": "report"},
    ])
    write(bundle / "ui" / "macros" / "inventory.json", [
        {"database_id": FE, "name": "AutoExec", "kind": "macro"},
    ])
    write(bundle / "code" / "access-sql" / "inventory.json", [
        {"database_id": BE, "name": "q受注データ", "kind": "query", "path": "aaa.txt",
         "metadata": {"returns_records": True}},
        {"database_id": BE, "name": "カクテキ倍数", "kind": "query", "path": "bbb.txt",
         # True even though the SQL is an UPDATE. This is what the real bundle records.
         "metadata": {"returns_records": True}},
        {"database_id": BE, "name": "配送コースマスタ追加", "kind": "query",
         "path": "ccc.txt", "metadata": {"returns_records": True}},
    ])
    sql = bundle / "code" / "access-sql"
    io.open(sql / "aaa.txt", "w", encoding="utf-8").write("SELECT * FROM 受注データ;")
    io.open(sql / "bbb.txt", "w", encoding="utf-8").write(
        'UPDATE 受注データ SET 出荷数量 = Format(([出荷数量]*1.5),"0");')
    io.open(sql / "ccc.txt", "w", encoding="utf-8").write(
        "INSERT INTO 配送コースマスタ SELECT * FROM 店舗マスタ;")
    write(bundle / "code" / "vba" / "inventory.json", [
        {"database_id": FE, "name": "AutoExec", "kind": "module"},
        {"database_id": FE, "name": "印刷設定", "kind": "module"},
    ])

    # A derived graph in the deriver's real shape: slug ids, DATABASE_ID:path source.
    extracted = root / ".ak" / "extracted"
    write(extracted / "derived-extraction.json", {
        "nodes": [
            {"id": "form_front_1111_a_1111", "label": "メインメニュー",
             "source_file": f"{FE}:.ak/staging/{FE}/fresh-01/forms/メインメニュー.txt"},
            {"id": "form_front_1111_b_2222", "label": "商品検索",
             "source_file": f"{FE}:.ak/staging/{FE}/fresh-01/forms/商品検索.txt"},
            {"id": "report_front_1111_c_3333", "label": "ピッキングリスト",
             "source_file": f"{FE}:.ak/staging/{FE}/fresh-01/reports/ピッキングリスト.txt"},
            {"id": "report_back_2222_d_4444", "label": "ピッキングリスト",
             "source_file": f"{BE}:.ak/staging/{BE}/fresh-01/reports/ピッキングリスト.txt"},
            {"id": "query_back_2222_e_5555", "label": "q受注データ",
             "source_file": f"{BE}:.ak/staging/{BE}/fresh-01/queries/q受注データ.sql"},
            {"id": "module_front_1111_f_6666", "label": "印刷設定",
             "source_file": f"{FE}:.ak/staging/{FE}/fresh-01/vba/印刷設定.txt"},
            {"id": "table_back_2222_g_7777", "label": "受注データ",
             "source_file": f"{BE}:schema/tables.json"},
        ],
        "edges": [
            # メインメニュー opens 商品検索, and both copies of the shared report name.
            {"source": "form_front_1111_a_1111", "target": "form_front_1111_b_2222",
             "relation": "references"},
            {"source": "form_front_1111_b_2222", "target": "report_front_1111_c_3333",
             "relation": "references"},
            {"source": "form_front_1111_b_2222", "target": "report_back_2222_d_4444",
             "relation": "references"},
            {"source": "query_back_2222_e_5555", "target": "table_back_2222_g_7777",
             "relation": "references"},
        ],
    })
    facts = extracted / "ui-facts"
    facts.mkdir(parents=True, exist_ok=True)
    io.open(facts / "a.md", "w", encoding="utf-8", newline="\n").write(
        "# メインメニュー\n\n- database: FRONT_1111\n- kind: form\n"
        "- record source: select * from 集計商品マスタ\n"
        "- bound fields:\n  - 商品コード\n  - 商品名\n"
        "- event procedures:\n  - 終了_Click\n"
        "- embedded controls:\n  - BARCODE.BarCodeCtrl.1\n")
    io.open(root / "manifest.yaml", "w", encoding="utf-8").write(
        "version: '2.2'\napp:\n  id: T01\n")
    # `input/` is what makes Workspace read this as the current layout. Without it
    # every accessor answers with the pre-2.10.0 paths and the bundle is not found.
    (root / "input" / "access").mkdir(parents=True, exist_ok=True)
    return root


def build(workspace: Path) -> dict[str, str]:
    import subprocess

    result = subprocess.run(
        [sys.executable, str(PACKAGE / "scripts" / "generate_catalogues.py"),
         "--app-root", str(workspace)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    assert result.returncode == 0, result.stderr
    output = workspace / "output"
    return {p.name: p.read_text(encoding="utf-8") for p in output.glob("*.md")}


def test_every_catalogue_says_who_reads_it(workspace: Path) -> None:
    pages = build(workspace)
    assert len(pages) == 3
    for name, text in pages.items():
        assert "Audience: record" in text.split("## ", 1)[0], name


def test_a_catalogue_with_open_cells_says_how_many_at_the_top(workspace: Path) -> None:
    pages = build(workspace)
    data = next(text for name, text in pages.items() if "Data" in name)
    head = data.split("## ", 1)[0]
    assert "still read" in head and "$ak meanings" in head


# --- the two silent defects -------------------------------------------------


def test_reference_counts_resolve_against_slug_node_ids(workspace: Path) -> None:
    """The ids are slugs. A count built from a guessed id format reads zero for all."""
    derived = json.loads(
        (workspace / ".ak" / "extracted" / "derived-extraction.json").read_text(
            encoding="utf-8"))
    counts = catalogues.reference_counts(derived)
    assert counts[("FRONT_1111", "form", "商品検索")] == 1
    assert counts[("FRONT_1111", "report", "ピッキングリスト")] == 1
    assert counts[("BACK_2222", "report", "ピッキングリスト")] == 1
    assert counts[("BACK_2222", "table", "受注データ")] == 1
    assert ("FRONT_1111", "form", "メインメニュー") not in counts


def test_a_shared_name_is_counted_per_object_not_per_name(workspace: Path) -> None:
    """E-06: a form and a report may share a name, and so may two reports."""
    screens = build(workspace)["T01_ScreenCatalogue.md"]
    assert screens.count("| `ピッキングリスト` |") == 2, (
        "both objects carrying the shared name must appear as their own row"
    )


def test_the_statement_comes_from_the_sql_not_the_metadata(workspace: Path) -> None:
    """Every fixture query says returns_records: true; two of the three write."""
    logic = build(workspace)["T01_LogicCatalogue.md"]
    assert "**UPDATE**" in logic
    assert "**INSERT**" in logic
    assert "2 of 3 queries write" in logic


def test_code_imports_are_listed_as_boundary_files(workspace: Path) -> None:
    """A46. A feed the code declares is a feed.

    Every reader of the specifications began at a link's connect string, so one
    application's live CSV inputs - each named in a `TransferText` call, each with its layout saved in
    the database - appeared in no document at all.
    """
    bundle = workspace / ".ak" / "bundles" / "bundle-abc"
    forms = json.loads((bundle / "ui" / "forms" / "inventory.json").read_text(
        encoding="utf-8"))
    forms.append({"database_id": FE, "name": "受注取込", "kind": "form",
                  "text": 'DoCmd.TransferText acImportDelim, "order_spec", '
                          '"受注", inbound_path, True\n'
                          'DoCmd.TransferText acExportDelim, , "在庫", "C:\\stock.CSV", True'})
    write(bundle / "ui" / "forms" / "inventory.json", forms)
    logic = build(workspace)["T01_LogicCatalogue.md"]
    assert "`受注取込` TransferText acImportDelim -> `受注`" in logic
    assert "`order_spec`: 2 column(s)" in logic
    # The path is the subject of this table, so it is the row's first cell - as the
    # expression itself where the code builds it from variables, because the code says
    # exactly that much and `_not extracted_` would hide it.
    assert "| `inbound_path` |" in logic
    assert "| inbound code |" in logic
    # And the other direction, under a heading that promises both. A65 changed the shape
    # of this cell: a path the scan resolved is printed as a path, without VBA's quotes,
    # which is what the link rows above it already print. Quotes survive only inside an
    # expression that did NOT resolve, where they are what separates literal text from
    # code - `"\\server\user\物流部\" & Format(Me.受注日, "yyyymmdd") & ".csv"`.
    assert "| `C:\\stock.CSV` |" in logic
    assert "| outbound code |" in logic


def test_the_path_expression_stays_out_of_the_evidence_column(workspace: Path) -> None:
    """`What it is for` is graded by evidence class, and a path is not evidence of it.

    The first version appended the expression to that cell, so a measured code fact sat
    inside the marker that decides whether a MEANING claim may be made.
    """
    bundle = workspace / ".ak" / "bundles" / "bundle-abc"
    forms = json.loads((bundle / "ui" / "forms" / "inventory.json").read_text(
        encoding="utf-8"))
    forms.append({"database_id": FE, "name": "受注取込", "kind": "form",
                  "text": 'DoCmd.TransferText acImportDelim, "order_spec", '
                          '"受注", inbound_path, True'})
    write(bundle / "ui" / "forms" / "inventory.json", forms)
    logic = build(workspace)["T01_LogicCatalogue.md"]
    row, = [line for line in logic.splitlines() if "inbound code" in line]
    assert row.rstrip().endswith(f"{catalogues.NEEDS_DOC} |")


def test_a_query_with_no_sql_in_the_bundle_says_so(workspace: Path) -> None:
    bundle = workspace / ".ak" / "bundles" / "bundle-abc"
    inventory = bundle / "code" / "access-sql" / "inventory.json"
    rows = json.loads(inventory.read_text(encoding="utf-8"))
    rows.append({"database_id": BE, "name": "missing", "kind": "query",
                 "metadata": {"returns_records": True}})
    write(inventory, rows)
    logic = build(workspace)["T01_LogicCatalogue.md"]
    assert "_no SQL in bundle_" in logic


# --- completeness, which is the whole point ---------------------------------


def test_every_table_and_every_column_appears(workspace: Path) -> None:
    data = build(workspace)["T01_DataCatalogue.md"]
    for name in ("受注データ", "元受注データ", "商品情報"):
        assert f"`{name}`" in data
    for column in ("伝票番号", "出荷日付", "出荷数量", "商品コード"):
        assert f"`{column}`" in data


def test_every_form_report_query_and_module_appears(workspace: Path) -> None:
    built = build(workspace)
    screens, logic = built["T01_ScreenCatalogue.md"], built["T01_LogicCatalogue.md"]
    for name in ("メインメニュー", "商品検索", "ピッキングリスト"):
        assert f"`{name}`" in screens
    for name in ("q受注データ", "カクテキ倍数", "配送コースマスタ追加", "印刷設定"):
        assert f"`{name}`" in logic


# --- what the evidence cannot fill -----------------------------------------


def test_a_dao_type_code_is_translated(workspace: Path) -> None:
    """Publishing `10` for 421 of 1055 columns told a migration team nothing."""
    data = build(workspace)["T01_DataCatalogue.md"]
    assert "Short Text(8)" in data, "dbText must carry its declared size"
    assert "Number (Long Integer)" in data
    assert "Number (Double)" in data
    assert "| 10 |" not in data
    # The per-row byte figure was removed on 2026-09-13: the target is PostgreSQL,
    # which sizes varchar in characters, so it was noise on every text row. The
    # trap it warned about is stated once in the legend instead.
    assert "24B" not in data and "72B" not in data
    assert "A text size is declared in characters, not bytes" in data


def test_unfillable_columns_are_present_and_marked(workspace: Path) -> None:
    data = build(workspace)["T01_DataCatalogue.md"]
    assert catalogues.NEEDS_DOC in data, "an English name needs a document; EC-01"
    assert catalogues.NEEDS_DECISION in data, "a target type is a person's decision"


def test_table_location_and_unmatched_names_are_explained(workspace: Path) -> None:
    data = build(workspace)["T01_DataCatalogue.md"]
    assert "## How to read this catalogue" in data
    assert "### Table List columns" in data
    assert "### Column Detail columns" in data
    assert "### Status markers and special values" in data
    assert "### Indexed abbreviated column names" in data
    assert "`<prefix>1` → `<english>_1`" in data
    assert "updated from Phase 2 screen evidence" in data
    assert "identifies a local table whose rows and definition are stored" in data
    assert "`Linked` | `yes` or `no`" in data
    assert "`Linked: no` plus `Source table: —`" in data
    assert "`_not extracted_` means the object is linked" in data
    assert "no dictionary term matched" in data
    assert "it is not a missing object" in data


def test_the_legend_describes_this_bundle_not_another_application(workspace: Path) -> None:
    """A89. The legend named another application's database id, said every application
    reaches two SQL Server databases over ODBC, and the logic catalogue retold another
    application's errata entry by its procedure names. A legend is generated; nothing in
    it may be true of one application only."""
    outputs = build(workspace)
    data, logic = outputs["T01_DataCatalogue.md"], outputs["T01_LogicCatalogue.md"]
    assert f"Database ID such as `{BE}`" in data or f"Database ID such as `{FE}`" in data
    assert "two SQL Server" not in data
    assert "reaches no ODBC target" in data
    assert "E-16" not in logic
    assert "`Call <procedure>`" in logic


def test_the_legend_counts_the_odbc_targets_it_names(workspace: Path) -> None:
    links = workspace / ".ak" / "bundles" / "bundle-abc" / "interfaces" / "linked-tables.json"
    rows = json.loads(links.read_text(encoding="utf-8"))
    rows.append({"database_id": FE, "name": "dbo_商品", "connect": "ODBC;DSN=server_dsn;DATABASE=SALES"})
    write(links, rows)
    assert "reaches 1 ODBC target(s)" in build(workspace)["T01_DataCatalogue.md"]


def test_zero_declared_relationships_is_stated_as_a_finding(workspace: Path) -> None:
    data = build(workspace)["T01_DataCatalogue.md"]
    assert "Zero relationships are declared" in data
    assert "finding about the application, not a gap in the extraction" in data


def test_tables_without_a_primary_key_are_counted(workspace: Path) -> None:
    data = build(workspace)["T01_DataCatalogue.md"]
    assert "2 of 3 table objects have no primary key" in data


def test_the_unreferenced_list_says_it_is_not_a_list_of_dead_objects(
    workspace: Path,
) -> None:
    """メインメニュー is unreferenced and is the startup form. Both are true."""
    screens = build(workspace)["T01_ScreenCatalogue.md"]
    assert "referenced by nothing (1)" in screens
    assert "startup form belongs in this list and is not dead" in screens


def test_a_production_name_containing_a_pipe_cannot_break_its_table(
    workspace: Path,
) -> None:
    bundle = workspace / ".ak" / "bundles" / "bundle-abc"
    tables = bundle / "databases" / "tables.json"
    rows = json.loads(tables.read_text(encoding="utf-8"))
    rows.append({"database_id": BE, "name": "a|b", "kind": "table", "metadata": {}})
    write(tables, rows)
    data = build(workspace)["T01_DataCatalogue.md"]
    assert "`a\\|b`" in data


def test_regenerating_is_byte_identical(workspace: Path) -> None:
    """A catalogue is generated, so two runs on one bundle must not differ."""
    first = build(workspace)
    second = build(workspace)
    assert first == second


# --- what the SQL fills in when the schema declares nothing ------------------


def test_inferred_relationships_appear_when_none_are_declared(workspace: Path) -> None:
    bundle = workspace / ".ak" / "bundles" / "bundle-abc"
    io.open(bundle / "code" / "access-sql" / "aaa.txt", "w", encoding="utf-8").write(
        "SELECT * FROM 受注データ INNER JOIN 商品情報 "
        "ON 受注データ.伝票番号 = 商品情報.商品コード;")
    data = build(workspace)["T01_DataCatalogue.md"]
    assert "Relationships inferred from real joins" in data
    assert "| 1 | INFERRED |" in data
    assert "The SQL still knows" in data


def test_a_candidate_key_is_offered_only_where_none_is_declared(
    workspace: Path,
) -> None:
    bundle = workspace / ".ak" / "bundles" / "bundle-abc"
    io.open(bundle / "code" / "access-sql" / "aaa.txt", "w", encoding="utf-8").write(
        "SELECT * FROM 受注データ INNER JOIN 商品情報 "
        "ON 受注データ.伝票番号 = 商品情報.商品コード;")
    data = build(workspace)["T01_DataCatalogue.md"]
    section = data.split("### 2.2")[1].split("## 3.")[0]
    # 受注データ declares a primary key in the fixture, so it must not be suggested one.
    assert "`商品情報`" in section
    assert "`受注データ`" not in section


def test_a_candidate_key_says_it_cannot_be_confirmed(workspace: Path) -> None:
    """A join proves the column identifies a row, not that it does so uniquely."""
    bundle = workspace / ".ak" / "bundles" / "bundle-abc"
    io.open(bundle / "code" / "access-sql" / "aaa.txt", "w", encoding="utf-8").write(
        "SELECT * FROM 受注データ JOIN 商品情報 ON 受注データ.伝票番号 = 商品情報.商品コード;")
    data = build(workspace)["T01_DataCatalogue.md"]
    assert "requires rows, which means SAMPLE_DATA" in data


def test_sql_naming_a_nonexistent_object_is_reported(workspace: Path) -> None:
    bundle = workspace / ".ak" / "bundles" / "bundle-abc"
    io.open(bundle / "code" / "access-sql" / "aaa.txt", "w", encoding="utf-8").write(
        "SELECT * FROM 元受注データC LEFT JOIN 元受注データI "
        "ON 元受注データC.伝票番号 = 元受注データI.伝票番号;")
    logic = build(workspace)["T01_LogicCatalogue.md"]
    assert "SQL naming an object that does not exist" in logic
    assert "`元受注データC`" in logic and "`元受注データI`" in logic
    assert "cannot run" in logic


def test_a_screen_record_source_is_checked_too(workspace: Path) -> None:
    """The fixture's main menu binds to a table that is not in the inventory.

    Which is a real case: two screens of one application bound to a table that
    existed nowhere - so neither screen could open, and nothing said so.
    """
    logic = build(workspace)["T01_LogicCatalogue.md"]
    assert "form メインメニュー" in logic
    assert "`集計商品マスタ`" in logic
    assert "cannot open" in logic


def test_a_clean_application_says_so_rather_than_showing_an_empty_table(
    workspace: Path,
) -> None:
    bundle = workspace / ".ak" / "bundles" / "bundle-abc"
    tables = bundle / "databases" / "tables.json"
    rows = json.loads(tables.read_text(encoding="utf-8"))
    rows.append({"database_id": FE, "name": "集計商品マスタ",
                 "kind": "table", "metadata": {}})
    write(tables, rows)
    io.open(bundle / "code" / "access-sql" / "ccc.txt", "w", encoding="utf-8").write(
        "INSERT INTO 商品情報 SELECT * FROM 受注データ;")
    logic = build(workspace)["T01_LogicCatalogue.md"]
    assert "SQL naming an object that does not exist (0)" in logic
    assert "Every table and query named in a saved query or a screen record "            "source exists" in logic


def test_a_recorded_screen_meaning_reaches_the_catalogue(workspace: Path) -> None:  # noqa: F811
    """`Business purpose` was hard-coded to the marker, so the column could not change.

    Tables and columns have been fillable from `meanings.yaml` since that file existed;
    screens could not, so every row of this catalogue asserted a gap rather than
    reporting one - and `$ak meanings` had nothing to write a screen entry into. A
    column that cannot change is worse than a missing column, because it looks answered
    when somebody answers it and it is not.
    """
    screens = build(workspace)["T01_ScreenCatalogue.md"]
    assert catalogues.NEEDS_DOC in screens

    target = workspace / "input" / "decisions" / "meanings.yaml"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("""
screens:
  "form メインメニュー":
    meaning: The startup form; every day's work begins by choosing a task here.
    evidence_class: INTERVIEW
    source: 業務課 (Respondent One), 2026-09-07, asked by Asker One
""", encoding="utf-8")

    screens = build(workspace)["T01_ScreenCatalogue.md"]
    assert "every day's work begins by choosing a task here" in screens
    # The citation travels with it - a meaning without its source is the claim this
    # kit exists to refuse.
    assert "INTERVIEW: 業務課 (Respondent One), 2026-09-07" in screens
    # A form and a report share a name in this fixture; only the form was answered.
    row = next(line for line in screens.splitlines()
               if "ピッキングリスト" in line and line.startswith("|"))
    assert catalogues.NEEDS_DOC in row


def test_a_recorded_boundary_meaning_reaches_the_catalogue(workspace: Path) -> None:  # noqa: F811
    """The boundary table had no column for what a file is for at all.

    It carried the path, the direction and the declared format - everything a
    declaration states. Who sends the file, how often, and what happens when it does
    not arrive are USAGE and INTENT, and there was nowhere for an answer to them to go.
    """
    logic = build(workspace)["T01_LogicCatalogue.md"]
    assert "| What it is for |" in logic
    row = next(line for line in logic.splitlines() if "`order.txt`" in line)
    assert catalogues.NEEDS_DOC in row

    target = workspace / "input" / "decisions" / "meanings.yaml"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("""
boundaries:
  "order.txt":
    meaning: Yesterday's orders from the warehouse system; absent means the night job failed.
    evidence_class: INTERVIEW
    source: 業務課 (Respondent One), 2026-09-08, asked by Asker One
""", encoding="utf-8")

    logic = build(workspace)["T01_LogicCatalogue.md"]
    row = next(line for line in logic.splitlines() if "`order.txt`" in line)
    assert "absent means the night job failed" in row
    assert "INTERVIEW: 業務課 (Respondent One), 2026-09-08" in row
    # The other file was not answered, and says so.
    other = next(line for line in logic.splitlines() if "`shipping.dat`" in line)
    assert catalogues.NEEDS_DOC in other


def test_a_linked_table_shows_the_meaning_it_already_has(workspace: Path) -> None:  # noqa: F811
    """One subject, one question. A linked table's row reads the `tables:` answer.

    Giving the boundary table its own question for a linked table would have been the
    obvious symmetry and the wrong one: the same file would appear twice in
    `meanings.yaml` with no way for a reader to know which answer wins.
    """
    target = workspace / "input" / "decisions" / "meanings.yaml"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("""
tables:
  "元受注データ":
    meaning: The previous day's orders, linked from the share rather than stored here.
    evidence_class: DOCUMENT
    source: operations manual, page 4
""", encoding="utf-8")
    logic = build(workspace)["T01_LogicCatalogue.md"]
    row = next(line for line in logic.splitlines()
               if "元受注データ" in line and "inbound link" in line)
    assert "linked from the share rather than stored here" in row


# --- the figure has to travel with the corpus (A15) -------------------------

TRUNCATED_MAIN_MENU = {
    "database_id": FE, "kind": "form", "name": "メインメニュー",
    # The corrected export, in the bundle.
    "bundle": {"lines": 4886, "characters": 200000, "blocks": 114,
               "block_ends": 114, "procedures": 45, "procedure_ends": 45},
    # The first, incomplete one, still in staging: content lost from the middle, so it
    # ends on a clean `End Sub` and only the block balance shows it.
    "staging": {"lines": 1642, "characters": 91119, "blocks": 77,
                "block_ends": 68, "procedures": 21, "procedure_ends": 21},
}
COMPLETE_SEARCH = {
    "database_id": FE, "kind": "form", "name": "商品検索",
    "bundle": {"lines": 120, "characters": 4000, "blocks": 8, "block_ends": 8,
               "procedures": 3, "procedure_ends": 3},
}


def record_shapes(workspace: Path, *entries: dict) -> None:  # noqa: F811
    write(workspace / ".ak" / "extracted" / "object-shapes.json",
          {"objects": {f"{e['database_id']}:{e['kind']}:{e['name']}": e for e in entries}})


def test_an_unmeasured_corpus_says_so_where_a_reader_will_see_it(
    workspace: Path,  # noqa: F811
) -> None:
    """A consumer trace returns absence, and absence reads the same either way.

    On one application that turned "one screen imports every inbound file" into "no
    screen imports any of them" - both handlers began thousands of lines into a form
    the staging copy had cut short - and nothing in the output hinted that anything was missing.
    """
    screens = build(workspace)["T01_ScreenCatalogue.md"]
    assert "Definition-text completeness was not measured" in screens
    assert "$ak completeness" in screens


def test_a_disagreement_is_named_in_the_headline_and_in_the_row(
    workspace: Path,  # noqa: F811
) -> None:
    record_shapes(workspace, TRUNCATED_MAIN_MENU, COMPLETE_SEARCH)
    screens = build(workspace)["T01_ScreenCatalogue.md"]

    assert "1 of 2 object(s) have a definition text" in screens
    row = next(line for line in screens.splitlines()
               if line.startswith("|") and "メインメニュー" in line and "form" not in line[:6])
    # Block balance fires even though the file ends cleanly, which is the whole point.
    assert "77 Begin against 68 End" in row
    # And both routes' readings are compared, in the direction a real export moved: the
    # correction arrived as a rise, so a rule watching only for drops says nothing.
    assert "21 then, 45 now" in row


def test_an_object_the_routes_agree_on_reports_its_size(workspace: Path) -> None:  # noqa: F811
    """Saying the size is what makes a later disagreement visible at all."""
    record_shapes(workspace, COMPLETE_SEARCH)
    screens = build(workspace)["T01_ScreenCatalogue.md"]
    assert "none is unbalanced and the routes agree" in screens
    row = next(line for line in screens.splitlines()
               if line.startswith("|") and "商品検索" in line)
    assert "120 line(s), balanced" in row


def test_an_object_with_no_record_says_nothing_rather_than_guessing(
    workspace: Path,  # noqa: F811
) -> None:
    record_shapes(workspace, COMPLETE_SEARCH)
    screens = build(workspace)["T01_ScreenCatalogue.md"]
    row = next(line for line in screens.splitlines()
               if line.startswith("|") and "ピッキングリスト" in line)
    assert catalogues.NOT_EXTRACTED in row


def test_an_unreadable_record_does_not_stop_the_catalogue(workspace: Path) -> None:  # noqa: F811
    """Trading one silence for a louder one would be the wrong repair.

    A catalogue that fails to generate over a malformed side file tells a reader
    nothing about the corpus either, and is harder to recover from.
    """
    target = workspace / ".ak" / "extracted" / "object-shapes.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("{not json", encoding="utf-8")
    screens = build(workspace)["T01_ScreenCatalogue.md"]
    assert "Definition-text completeness was not measured" in screens


# --- the table has to be a table --------------------------------------------


CELL_SPLIT = re.compile(r"(?<!\\)\|")


def table_widths(text: str) -> list[tuple[int, list[int]]]:
    """Every markdown table in the document, as (line number, cell counts per row)."""
    tables: list[tuple[int, list[int]]] = []
    current: list[int] = []
    start = 0
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|"):
            if not current:
                start = number
            current.append(len(CELL_SPLIT.split(stripped.strip("|"))))
            continue
        if current:
            tables.append((start, current))
            current = []
    if current:
        tables.append((start, current))
    return tables


def test_every_generated_row_has_as_many_cells_as_its_header(workspace: Path) -> None:
    """A row wider than its header does not render as a wider row - it renders wrong.

    The screen catalogue emitted ten cells per row under a nine-column header: the
    English name was written per row and never declared, so every column from
    `Database` rightwards was reading under its neighbour's title and `Business
    meaning` fell off the end. The generator is the one part of this kit that cannot
    be wrong about enumeration - it exists because the narratives were (A14) - and
    nothing checked the shape of what it wrote.
    """
    for name, text in build(workspace).items():
        for line, widths in table_widths(text):
            assert len(set(widths)) == 1, (
                f"{name}: table at line {line} has rows of {sorted(set(widths))} "
                f"cells; a header and its rows must agree"
            )


def test_an_empty_on_click_is_not_read_as_a_removed_handler(tmp_path: Path) -> None:
    """The legend said an empty `On click` is how a button whose handler was removed looks.

    A real `発注点更新ボタン` showed the other case. Its definition has no `OnClick`, so the
    cell is empty, and the form's module still holds `発注点更新ボタン_Click`, which opens
    `発注点更新画面`: the handler was never connected, not removed. Phase 2 took the legend's
    one reading as fact and asked a customer what a deleted function used to do (E-13).

    The legend now says what an empty cell is - an empty property, so nothing runs - and
    that it neither shows a handler exists nor that one was removed.
    """
    bundle = tmp_path / "bundle"
    write(bundle / "ui" / "controls.json", [
        {"object": "メイン", "controls": [
            {"name": "未接続ボタン", "type": 104, "caption": "更新", "on_click": "", "visible": False},
            {"name": "接続済みボタン", "type": 104, "caption": "取込", "on_click": "[Event Procedure]",
             "visible": True},
        ]},
    ])
    form = {"database_id": FE, "name": "メイン", "kind": "form", "text": ""}
    lines = catalogues._interactive_controls(bundle, [form], [], None)
    text = "\n".join(lines)

    assert "handler was removed still looks like a button" not in text
    assert "that property is empty, so nothing runs when the control is clicked" in text
    assert "neither evidence that a handler exists nor that one was removed" in text
    # The cell itself is unchanged: a dash for the empty property, the name for the wired one.
    unwired = next(line for line in lines if "未接続ボタン" in line)
    wired = next(line for line in lines if "接続済みボタン" in line)
    assert unwired.split(" | ")[5] == "—"
    assert "[Event Procedure]" in wired


def test_custom_and_toggle_controls_are_listed_under_their_own_type(tmp_path: Path) -> None:
    """Type 119 is an ActiveX control and 122 a toggle button, as Access numbers them.

    The table once had 119 as the toggle: a calendar control printed as `toggle`, and a
    real toggle, unknown under 122, was dropped from the inventory and from its count.
    """
    bundle = tmp_path / "bundle"
    write(bundle / "ui" / "controls.json", [
        {"object": "A99_Form", "controls": [
            {"name": "ctlCalendar", "type": 119, "visible": True},
            {"name": "tglShowAll", "type": 122, "caption": "all", "visible": True},
        ]},
    ])
    form = {"database_id": FE, "name": "A99_Form", "kind": "form", "text": ""}
    lines = catalogues._interactive_controls(bundle, [form], [], None)

    custom = next(line for line in lines if "`ctlCalendar`" in line)
    toggle = next(line for line in lines if "`tglShowAll`" in line)
    assert custom.split(" | ")[2] == "custom control (ActiveX)"
    assert toggle.split(" | ")[2] == "toggle"
    assert lines[0] == "## Interactive controls (2 of 2 controls)"


def test_the_screen_index_is_read_from_the_registers_directory(tmp_path: Path) -> None:
    """A90. The register lives in output/registers/, and only output/ was searched."""
    registers = tmp_path / "registers"
    registers.mkdir()
    write(registers / "T01_Identifiers.json",
          {"entries": [{"id": "F-001", "namespace": "F-", "title": "メイン"}]})
    assert catalogues.screen_indices(tmp_path) == {"メイン": "F-001"}


# --- A105: make-table writers, recordset writers, composite joins ------------


def _add_make_table_query(workspace: Path) -> None:
    """A fourth saved query that creates a work table, joined on two columns."""
    bundle = workspace / ".ak" / "bundles" / "bundle-abc"
    tables = json.loads((bundle / "databases" / "tables.json").read_text(encoding="utf-8"))
    tables.append({"database_id": BE, "name": "WK出荷集計", "kind": "table", "metadata": {}})
    write(bundle / "databases" / "tables.json", tables)
    inventory = bundle / "code" / "access-sql" / "inventory.json"
    queries = json.loads(inventory.read_text(encoding="utf-8"))
    queries.append({"database_id": BE, "name": "出荷集計作成", "kind": "query",
                    "path": "ddd.txt", "metadata": {"returns_records": True}})
    write(inventory, queries)
    io.open(bundle / "code" / "access-sql" / "ddd.txt", "w", encoding="utf-8").write(
        "SELECT 受注データ.伝票番号, 受注データ.出荷日付, Sum(受注データ.出荷数量) AS 数量 "
        "INTO WK出荷集計 FROM 受注データ INNER JOIN 商品情報 "
        "ON 受注データ.伝票番号 = 商品情報.伝票番号 AND 受注データ.出荷日付 = 商品情報.出荷日付 "
        "GROUP BY 受注データ.伝票番号, 受注データ.出荷日付;")


def test_a_make_table_query_is_counted_as_a_write(workspace: Path) -> None:
    """`SELECT ... INTO` begins with SELECT and creates its target. It writes."""
    _add_make_table_query(workspace)
    built = build(workspace)
    logic = built["T01_LogicCatalogue.md"]
    assert "**SELECT INTO**" in logic
    assert "3 of 4 queries write" in logic
    data = built["T01_DataCatalogue.md"]
    row = next(line for line in data.splitlines() if line.startswith("| ")
               and "| `WK出荷集計` |" in line)
    assert "1 writer(s): SELECT INTO" in row


def test_a_composite_join_is_one_row_on_both_columns(workspace: Path) -> None:
    _add_make_table_query(workspace)
    data = build(workspace)["T01_DataCatalogue.md"]
    rows = [line for line in data.splitlines()
            if line.startswith("| `受注データ` |") or line.startswith("| `商品情報` |")]
    joins = [line for line in rows if "INFERRED" in line]
    assert len(joins) == 1, joins
    assert "INFERRED, composite" in joins[0]
    assert "(`伝票番号`, `出荷日付`)" in joins[0]


def test_a_recordset_writer_reaches_the_written_by_column(workspace: Path) -> None:
    """A table filled only through a recordset showed its DELETE and nothing else."""
    _add_make_table_query(workspace)
    session = workspace / ".ak" / "staging" / BE / "fresh-01" / "vba"
    session.mkdir(parents=True)
    io.open(session / "集計処理.txt", "w", encoding="utf-8", newline="\n").write(
        'Public Sub 集計クリア()\n'
        '    CurrentDb.Execute "DELETE * FROM WK出荷集計"\n'
        'End Sub\n'
        'Public Sub 集計追加()\n'
        '    Dim rs As DAO.Recordset\n'
        '    Set rs = CurrentDb.OpenRecordset("SELECT * FROM WK出荷集計 WHERE 1=0")\n'
        '    rs.AddNew\n'
        '    rs!数量 = 1\n'
        '    rs.Update\n'
        'End Sub\n')
    data = build(workspace)["T01_DataCatalogue.md"]
    row = next(line for line in data.splitlines() if line.startswith("| ")
               and "| `WK出荷集計` |" in line)
    assert "3 writer(s): DELETE, RECORDSET, SELECT INTO" in row


def test_an_accepted_name_is_read_from_the_section_of_its_object(tmp_path: Path) -> None:
    """A form named like its table, and a query or module, print the name accepted for them."""
    glossary = tmp_path / "glossary.yaml"
    io.open(glossary, "w", encoding="utf-8").write(
        'tables:\n'
        '  "注文データ": {en: "order", status: "accepted"}\n'
        'screens:\n'
        '  "注文データ": {en: "order_sheet", status: "accepted"}\n'
        'queries:\n'
        '  "注文集計作成": {en: "build_order_summary", status: "accepted"}\n')
    naming = catalogues.Naming(PACKAGE, glossary)
    assert naming.english("注文データ", "tables") == "`order`"
    assert naming.english("注文データ", "screens") == "`order_sheet`"
    assert naming.english("注文集計作成", "queries") == "`build_order_summary`"
    assert naming.english("注文集計作成", "modules") != "`build_order_summary`"


# --- A109: a form and a report sharing a name, open-question ids, referencing side ---


def _form_and_report_sharing_a_name(workspace: Path) -> None:
    """A form and a report both named `OrderSlip`, each with its own `F-` in Phase 2."""
    bundle = workspace / ".ak" / "bundles" / "bundle-abc"
    write(bundle / "ui" / "forms" / "inventory.json", [
        {"database_id": FE, "name": "メインメニュー", "kind": "form"},
        {"database_id": FE, "name": "OrderSlip", "kind": "form"},
    ])
    write(bundle / "ui" / "reports" / "inventory.json", [
        {"database_id": FE, "name": "OrderSlip", "kind": "report"},
    ])
    # The report's record comes last, which is the order that hid the form's button.
    write(bundle / "ui" / "controls.json", [
        {"database_id": FE, "kind": "form", "object": "OrderSlip", "controls": [
            {"name": "txtCode", "type": 109},
            {"name": "btnPrint", "type": 104, "caption": "Print",
             "on_click": "[Event Procedure]"},
        ]},
        {"database_id": FE, "kind": "report", "object": "OrderSlip", "controls": [
            {"name": "lblTitle", "type": 100},
            {"name": "txtCode", "type": 109},
        ]},
    ])
    write(workspace / "output" / "registers" / "T01_Identifiers.json", {"entries": [
        {"id": "F-001", "namespace": "F-", "title": "メインメニュー"},
        {"id": "F-002", "namespace": "F-", "title": "OrderSlip"},
        {"id": "F-003", "namespace": "F-", "title": "OrderSlip (report)"},
    ]})


def test_a_report_sharing_a_forms_name_keeps_its_own_phase2_id(workspace: Path) -> None:
    """A109. Keyed by name alone, the report showed the form's `F-` and its own vanished."""
    _form_and_report_sharing_a_name(workspace)
    screens = build(workspace)["T01_ScreenCatalogue.md"]
    forms = screens.split("## Forms")[1].split("## Reports")[0]
    reports = screens.split("## Reports")[1].split("\n## ")[0]
    form_row = next(line for line in forms.splitlines() if "| `OrderSlip` |" in line)
    report_row = next(line for line in reports.splitlines() if "| `OrderSlip` |" in line)
    assert "**F-002**" in form_row
    assert "**F-003**" in report_row
    # A title with no suffix still answers for the one object carrying that name.
    assert catalogues.object_indices(workspace / "output")[("form", "メインメニュー")] == "F-001"
    assert catalogues.screen_indices(workspace / "output")["OrderSlip"] == "F-002"


def test_a_report_sharing_a_forms_name_does_not_hide_the_forms_controls(
    workspace: Path,
) -> None:
    """A109. The report's controls replaced the form's, so the form's button was not listed."""
    _form_and_report_sharing_a_name(workspace)
    screens = build(workspace)["T01_ScreenCatalogue.md"]
    controls = screens.split("## Interactive controls")[1].split("\n## ")[0]
    assert "| `OrderSlip` | `btnPrint` | button |" in controls


def test_the_open_questions_say_they_are_register_ids() -> None:
    """A109. "Still open: 7." read as a count of seven; it was the ID of one question."""
    record = {
        "register": [{"id": "3", "screen": ""}, {"id": "7", "screen": ""}],
        "findings": [{"id": "7", "code": "NOT_ANSWERED"},
                     {"id": "3,7", "code": "NO_SCREEN_NAMED"}],
    }
    text = catalogues.register_headline(record)
    assert "Still open: 7." not in text
    assert "The Q&A register records 2 question(s); 0 of them name a screen." in text
    assert "Not yet answered: 1 question(s), Q&A ID 7." in text


def test_the_referencing_side_of_a_join_is_not_asked_for_a_key(workspace: Path) -> None:
    """A109. An order table's store-code column, joined to the store master, read
    "a key is expected here". Only the referenced side - the master - is flagged."""
    bundle = workspace / ".ak" / "bundles" / "bundle-abc"
    tables = json.loads((bundle / "databases" / "tables.json").read_text(encoding="utf-8"))
    fields = json.loads((bundle / "databases" / "fields.json").read_text(encoding="utf-8"))
    for table in ("StoreMaster", "OrderLines", "ReturnLines"):
        tables.append({"database_id": BE, "name": table, "kind": "table", "metadata": {}})
        fields.append({"database_id": BE, "name": "StoreCode", "table": table, "type": 4,
                       "size": 4, "required": False})
    write(bundle / "databases" / "tables.json", tables)
    write(bundle / "databases" / "fields.json", fields)
    sql = bundle / "code" / "access-sql"
    io.open(sql / "aaa.txt", "w", encoding="utf-8").write(
        "SELECT * FROM OrderLines LEFT JOIN StoreMaster "
        "ON OrderLines.StoreCode = StoreMaster.StoreCode;")
    io.open(sql / "bbb.txt", "w", encoding="utf-8").write(
        "SELECT * FROM ReturnLines INNER JOIN StoreMaster "
        "ON ReturnLines.StoreCode = StoreMaster.StoreCode;")
    data = build(workspace)["T01_DataCatalogue.md"]
    section = data.split("### 2.2")[1].split("## 3.")[0]
    rows = {line.split(" | ")[0]: line for line in section.splitlines() if line.startswith("| `")}
    assert "**a key is expected here and none is declared**" in rows["| `StoreMaster`"]
    assert "a key is expected" not in rows["| `OrderLines`"]
    assert "a key is expected" not in rows["| `ReturnLines`"]
    assert "referencing side - it joins to a column more tables join to" in rows["| `OrderLines`"]


def _with_context(workspace: Path) -> Path:
    bundle = workspace / ".ak" / "bundles" / "bundle-abc"
    write(bundle / "databases" / "row-counts.json", [
        {"database_id": BE, "table": "受注データ", "linked": False, "counted": True, "rows": 1250, "reason": ""},
        {"database_id": BE, "table": "元受注データ", "linked": True, "counted": False, "rows": None,
         "reason": "linked table: not counted unless the exporter is run with CountLinkedRows True"},
    ])
    write(bundle / "databases" / "project-context.json", [
        {"database_id": FE, "startup_form": "メインメニュー", "startup_show_db_window": False,
         "autoexec_present": True,
         "references": [
             {"name": "VBA", "guid": "{000204EF-0000-0000-C000-000000000046}", "major": 4, "minor": 0,
              "full_path": "C:/Shared/VBE6.DLL", "built_in": True, "broken": False},
             {"name": "BarCodeLib", "guid": "{11111111-2222-3333-4444-555555555555}", "major": 1,
              "minor": 0, "full_path": "C:/Vendor/barcode.ocx", "built_in": False, "broken": True}]},
        {"database_id": BE, "startup_form": "", "autoexec_present": False, "references": []},
    ])
    return workspace


def _table_row(page: str, name: str) -> list[str]:
    line = next(line for line in page.splitlines() if line.startswith("| ") and f"| `{name}` |" in line)
    return [cell.strip() for cell in line.strip("|").split("|")]


def test_row_counts_are_a_column_with_a_marker_for_every_missing_number(workspace: Path) -> None:
    """A count is DATA_STATE: shown as observed at export, never as a meaning; a missing
    number says whether the table was skipped or the database was never counted."""
    pages = build(_with_context(workspace))
    data = next(text for name, text in pages.items() if "Data" in name)
    header = next(line for line in data.splitlines() if line.startswith("| No. | Table"))
    column = [cell.strip() for cell in header.strip("|").split("|")].index("Rows at export")
    assert _table_row(data, "受注データ")[column] == "1,250"
    assert _table_row(data, "元受注データ")[column] == "_not counted_"
    assert _table_row(data, "商品情報")[column] == "_not collected_"
    assert "DATA_STATE" in data and "never establishes what it means" in data


def test_a_counted_table_with_no_rows_reads_empty(workspace: Path) -> None:
    bundle = workspace / ".ak" / "bundles" / "bundle-abc"
    write(bundle / "databases" / "row-counts.json", [
        {"database_id": FE, "table": "商品情報", "linked": False, "counted": True, "rows": 0, "reason": ""}])
    data = next(text for name, text in build(workspace).items() if "Data" in name)
    assert "| **empty** |" in data


def test_without_row_counts_every_table_reads_not_collected(workspace: Path) -> None:
    data = next(text for name, text in build(workspace).items() if "Data" in name)
    assert data.count("| _not collected_ |") == 3


def test_entry_points_and_the_startup_form_in_the_unreferenced_list(workspace: Path) -> None:
    pages = build(_with_context(workspace))
    screens = next(text for name, text in pages.items() if "Screen" in name)
    assert "## Entry points" in screens
    assert f"| {FE} | `メインメニュー` | present | False |" in screens
    assert f"| {BE} | **none declared** | absent | — |" in screens
    # メインメニュー is opened by nothing in code, and the property says why that is fine.
    assert f"| `メインメニュー` | {FE} | form (startup form) |" in screens


def test_a_bundle_without_a_project_context_says_not_collected(workspace: Path) -> None:
    pages = build(workspace)
    screens = next(text for name, text in pages.items() if "Screen" in name)
    logic = next(text for name, text in pages.items() if "Logic" in name)
    for page in (screens, logic):
        assert "unknown, not absent" in page


def test_vba_references_and_broken_ones_are_listed_as_dependencies(workspace: Path) -> None:
    pages = build(_with_context(workspace))
    logic = next(text for name, text in pages.items() if "Logic" in name)
    assert "## VBA references" in logic
    assert "**2 reference(s), 1 broken.**" in logic
    assert "| `BarCodeLib` | 1.0 |" in logic and "| **broken** |" in logic
    assert f"_not collected_ for {BE}" in logic
