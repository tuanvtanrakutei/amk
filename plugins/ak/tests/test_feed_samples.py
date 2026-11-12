"""An import specification against the sample it describes - and what that cannot say.

A17 predicted this check and did not build it. A21 made it possible by proving both
acquisition routes read the two specification tables, and A23 found something on the
first application it saw: a product file carrying one field more than its saved
specification declares.

The tests are as much about the limits as the catch. A count check alone would have
found that file and would not find a sender who renames a column without changing the
count, which is why the header comparison is here. And where a first record cannot be
told apart from data, nothing is reported at all - "no header" and "a header this
cannot recognise" are the same observation, and reporting a `StartRow` disagreement on
that basis would be a claim about the sender that the file does not support.
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "scripts"))
sys.path.insert(0, str(PACKAGE / "contracts"))

import feed_samples as feeds  # noqa: E402
import check_feed_samples as checker  # noqa: E402

DB = "DATA_4A6C58E8"
SPEC = "ITEMFEED ﾘﾝｸの定義"
CONNECT = f"Text;DSN={SPEC};FMT=Delimited;HDR=NO;IMEX=2;DATABASE=C:\\example\\app"

# dbLong and dbText, the two types every declared column of the first application used.
LONG = 4
TEXT = 10


def spec_row(name: str = SPEC, spec_id: str = "28", start_row: int = 0,
             separator: str = ",", quote: str = '"') -> dict:
    return {"SpecID": spec_id, "SpecName": name, "StartRow": str(start_row),
            "FieldSeparator": separator, "TextDelim": quote, "FileType": "0",
            "SpecType": "1"}


def column_row(name: str, start: int, data_type: int = TEXT,
               spec_id: str = "28") -> dict:
    return {"SpecID": spec_id, "FieldName": name, "Start": str(start),
            "DataType": str(data_type), "Width": "10", "SkipColumn": "False"}


def records(specs: list[dict], columns: list[dict], status: str = "read") -> list[dict]:
    return [{"table": "MSysIMEXSpecs", "status": status, "reason": "", "rows": specs},
            {"table": "MSysIMEXColumns", "status": status, "reason": "", "rows": columns}]


def three_columns(start_row: int = 0) -> feeds.Specification:
    """A specification shaped like a typical feed's: an id, a name, a quantity."""
    return feeds.specifications(records(
        [spec_row(start_row=start_row)],
        [column_row("店舗名", start=8, data_type=TEXT),
         column_row("伝票番号", start=0, data_type=LONG),
         column_row("数量", start=40, data_type=LONG)],
    ))[SPEC]


# --- the join, and the order the columns come back in ------------------------

def test_columns_are_ordered_by_start_and_not_by_row_order() -> None:
    """The fact every file with a header independently confirms.

    `MSysIMEXColumns` rows arrive in no useful order - one bundle's first row was column
    20 of 26 - and the files that carry a header carry the declared names *in order*. That agreement is only reachable by sorting on
    `Start`, and it is what makes the header comparison possible at all.
    """
    assert three_columns().names == ["伝票番号", "店舗名", "数量"]


def test_the_declared_format_travels_with_the_specification() -> None:
    spec = three_columns(start_row=1)
    assert spec.start_row == 1 and spec.delimiter == "," and spec.quote == '"'
    assert spec.spec_id == "28" and spec.file_type == "0"


@pytest.mark.parametrize("status", ["absent", "read_error"])
def test_an_unread_specification_table_contributes_nothing(status: str) -> None:
    """The reason is recorded so it survives, not so it counts."""
    assert feeds.specifications(records([spec_row()], [column_row("a", 0)],
                                        status=status)) == {}


def test_a_specification_with_no_columns_still_appears() -> None:
    """A layout somebody created and never filled in reads differently from one the
    database does not hold, and only one of those two is this."""
    found = feeds.specifications(records([spec_row()], []))
    assert found[SPEC].columns == ()


# --- which file a link points at --------------------------------------------

def test_a_link_is_read_in_either_shape_the_bundle_stores_it_in() -> None:
    """Both shapes have been seen side by side in one bundle file.

    The managed route writes linked tables flat; the derived graph nests them under
    `metadata`. A reader of one shape sees half the boundary.
    """
    found = feeds.feeds([
        {"name": "元商品マスタ", "database_id": DB, "connect": CONNECT,
         "source_table_name": "itemfeed.csv"},
        {"name": "元店舗マスタ", "database_id": DB,
         "metadata": {"connect": CONNECT, "source_table_name": "shopfeed.csv"}},
    ])
    assert [feed.file_name for feed in found] == ["itemfeed.csv", "shopfeed.csv"]
    assert {feed.spec_name for feed in found} == {SPEC}


def test_a_link_that_names_no_specification_is_not_a_feed() -> None:
    assert feeds.feeds([{"name": "操作履歴", "connect": ";DATABASE=C:\\example\\data.mdb"}]) == []


def test_the_file_name_loses_any_directory_it_arrived_with() -> None:
    assert feeds.base_name("C:\\example\\app\\order.txt") == "order.txt"
    assert feeds.base_name("in/order.txt") == "order.txt"
    assert feeds.base_name("") == ""


def test_code_imports_are_found_in_definition_text() -> None:
    found = feeds.code_feeds([{
        "database_id": "FE",
        "name": "受注取込",
        "text": '''
            ' DoCmd.TransferText acImportDelim, "ignored", "out", path, True
            DoCmd.TransferText acImportDelim, _
                "注文取込定義", "受注", inbound_path, True
            DoCmd.TransferSpreadsheet acImport, 8, "商品", "C:\\example\\商品.xls", True
        ''',
    }])
    assert len(found) == 2, "a commented-out call declares nothing"
    text, spreadsheet = found
    assert (text.spec_name, text.table, text.path_expression) == (
        "注文取込定義", "受注", "inbound_path")
    assert (text.origin, text.declared_format, text.header_declared) == (
        "code", "Delimited", "YES")
    # Which screen declares it. Applications have had three screens import the same
    # table from three places, and without this they are one row printed three times.
    assert text.declared_in == "受注取込"
    assert (spreadsheet.operation, spreadsheet.file_name, spreadsheet.spec_name) == (
        "TransferSpreadsheet acImport", "商品.xls", "")


def test_a_file_the_code_writes_is_a_boundary_too() -> None:
    """The section that prints these says *inbound and outbound*.

    The first version of A46 filtered to `acImport`, so an application's
    `acExportDelim` calls stayed invisible under a heading claiming completeness - and the bundle holds
    a saved specification named `商品マスタ ｴｸｽﾎﾟｰﾄ定義`, which is the database itself
    saying an export exists.
    """
    found = feeds.code_feeds([{"database_id": "FE", "name": "出力画面", "text": (
        'DoCmd.TransferText acExportDelim, , "棚卸リスト印刷データ", "C:\\在庫表.CSV", True')}])
    feed, = found
    assert (feed.direction, feed.file_name) == ("outbound", "在庫表.CSV")
    assert feed.spec_name == "", "an omitted argument names no specification"


def test_a_transfer_type_held_in_a_variable_is_not_guessed() -> None:
    """Which way the data moves decides which half of the boundary a file is in.

    Reading it as inbound because most calls are would put a file in the wrong half,
    and a wrong direction is worse than an absent row.
    """
    assert feeds.code_feeds([{"database_id": "FE", "text": (
        'DoCmd.TransferText transferMode, "spec", "tbl", path, True')}]) == []


def test_a_runtime_spreadsheet_link_is_a_file_crossing_the_boundary() -> None:
    """`acLink` attaches the file rather than copying it once, and the rows still
    arrive from outside. The transfer type is kept so the two are not conflated."""
    feed, = feeds.code_feeds([{"database_id": "FE", "name": "共通関数", "text": (
        'DoCmd.TransferSpreadsheet acLink, 8, sTableName, sFileName, True')}])
    assert feed.direction == "inbound"
    assert feed.operation == "TransferSpreadsheet acLink"


def test_one_reader_serves_the_catalogue_and_the_sample_check(tmp_path) -> None:
    """A33, on the pair that A46 first gave a copy each.

    The copies had already drifted: one decoded VBA as UTF-8 only, so a CP932 module -
    the ordinary encoding of a Japanese application's exported code - was listed by the
    catalogue and raised `UnicodeDecodeError` in `$ak samples`.
    """
    bundle = tmp_path / "bundle"
    (bundle / "code" / "vba").mkdir(parents=True)
    (bundle / "code" / "vba" / "inventory.json").write_text(json.dumps(
        [{"database_id": "FE", "name": "共通関数", "path": "m1.txt"}]), encoding="utf-8")
    (bundle / "code" / "vba" / "m1.txt").write_bytes(
        'DoCmd.TransferText acImportDelim, "注文取込定義", "受注", p, True'.encode("cp932"))
    feed, = feeds.code_feeds_of_bundle(bundle)
    assert feed.spec_name == "注文取込定義"
    assert feed.declared_in == "共通関数"


# --- reading the bytes -------------------------------------------------------

def test_both_encodings_one_application_receives_are_read() -> None:
    """One application has received both CP932 and UTF-8 files, from senders who
    never agreed with each other."""
    text, codec, bom = feeds.decode("店舗名".encode("cp932"))
    assert (text, codec, bom) == ("店舗名", "cp932", False)
    text, codec, bom = feeds.decode("店舗名".encode("utf-8"))
    assert (text, codec, bom) == ("店舗名", "utf-8", False)


def test_a_utf8_file_without_a_bom_is_not_reported_as_having_one() -> None:
    """`utf-8-sig` decodes a BOM-less file just as happily, so the codec a file is
    reported under has to come from the bytes rather than from which attempt won."""
    assert feeds.decode(b"\xef\xbb\xbfa,b")[1:] == ("utf-8-sig", True)
    assert feeds.decode(b"a,b")[1:] == ("utf-8", False)


def test_a_file_no_encoding_in_the_ladder_reads_is_reported_not_raised() -> None:
    sample = feeds.sample_of(b"\x81\xff\xfe\x00\x81", three_columns())
    assert "decodes this file" in sample.problem
    assert feeds.disagreements(three_columns(), sample)[0].tag == "UNREADABLE"


def test_a_separator_inside_a_quoted_field_is_not_a_field_boundary() -> None:
    sample = feeds.sample_of('1,"本社, 中央店",3\n'.encode("cp932"), three_columns())
    assert sample.fields == 3


def test_the_records_are_streamed_rather_than_collected() -> None:
    """A real sample runs to megabytes, and a sample is whatever was copied off a share.

    Asserted on the shape rather than on a big file, because the regression to guard
    against is somebody folding this back into a list comprehension - which reads
    better and holds a list of lists for the whole file.
    """
    assert isinstance(feeds.records_of("1,2,3\n", ",", '"'), Iterator)


def test_the_field_count_comes_from_records_and_not_from_lines() -> None:
    """A quoted newline turns one record into two for anything splitting on lines,
    which is the difference between a field count and a guess."""
    sample = feeds.sample_of('1,"中央店\n2号",3\n'.encode("cp932"), three_columns())
    assert sample.records == 1 and sample.fields == 3


# --- what the first record is ------------------------------------------------

def test_a_header_of_the_declared_names_in_order_is_recognised() -> None:
    """A sender's headed product file, at 29 columns; the same reading at three."""
    sample = feeds.sample_of("伝票番号,店舗名,数量\n1,中央店,3\n".encode("utf-8"),
                            three_columns(start_row=1))
    assert sample.header.verdict == feeds.DECLARED
    assert sample.header.detail == "the declared names, in order"


def test_a_header_whose_names_were_all_changed_is_still_a_header() -> None:
    """The case a field-count check cannot reach.

    A sender who renames every column without changing their number leaves a header
    that matches nothing declared. It is still recognisable, because a column declared
    numeric cannot hold `伝票No` - and this is the whole reason the header comparison
    is part of the check rather than a refinement of it.
    """
    sample = feeds.sample_of("伝票No,店名,個数\n1,中央店,3\n".encode("utf-8"),
                            three_columns(start_row=1))
    assert sample.header.verdict == feeds.RENAMED
    finding = feeds.disagreements(three_columns(start_row=1), sample)
    assert [item.tag for item in finding] == ["HEADER"]
    assert "position 1: declared `伝票番号`, file `伝票No`" in finding[0].says


def test_the_declared_names_in_a_different_order_are_reported() -> None:
    """Which is a layout change, not a naming difference: the positions moved."""
    sample = feeds.sample_of("数量,店舗名,伝票番号\n3,中央店,1\n".encode("utf-8"),
                            three_columns(start_row=1))
    assert sample.header.verdict == feeds.REORDERED
    assert [item.tag for item in feeds.disagreements(three_columns(start_row=1),
                                                     sample)] == ["HEADER"]


def test_a_headerless_file_reads_as_data() -> None:
    """Several headerless feeds, all `StartRow=0`."""
    sample = feeds.sample_of("1,中央店,3\n2,駅前西店,4\n".encode("cp932"),
                             three_columns())
    assert sample.header.verdict == feeds.DATA
    assert feeds.disagreements(three_columns(), sample) == []


def test_a_first_record_that_cannot_be_told_apart_claims_nothing() -> None:
    """An all-text specification gives no signal, so neither does this.

    Reporting `StartRow` against a guess would be a claim about the sender that the
    file does not support.
    """
    spec = feeds.specifications(records(
        [spec_row(start_row=1)],
        [column_row("店舗名", 0, TEXT), column_row("略称", 8, TEXT)]))[SPEC]
    sample = feeds.sample_of("中央店,中央\n駅前西店,駅前西\n".encode("cp932"), spec)
    assert sample.header.verdict == feeds.UNKNOWN
    assert feeds.disagreements(spec, sample) == []


# --- the three reports -------------------------------------------------------

def test_an_extra_column_in_the_file_is_reported() -> None:
    """Spec 28, file 29: the first thing this ever found."""
    sample = feeds.sample_of("1,中央店,3,酒\n2,駅前西店,4,酒\n".encode("cp932"),
                             three_columns())
    finding = feeds.disagreements(three_columns(), sample)
    assert [item.tag for item in finding] == ["FIELDS"]
    assert "declares 3 column(s), the file carries 4" in finding[0].says


def test_startrow_0_against_a_header_imports_the_names_as_a_record() -> None:
    sample = feeds.sample_of("伝票番号,店舗名,数量\n1,中央店,3\n".encode("utf-8"),
                            three_columns(start_row=0))
    tags = [item.tag for item in feeds.disagreements(three_columns(), sample)]
    assert tags == ["STARTROW"]


def test_startrow_1_against_a_headerless_file_drops_a_record() -> None:
    """The direction that loses data silently, and the reason the check is per feed:
    `StartRow` differs *within* this one application, so a rule assuming one answer
    would be wrong half the time."""
    spec = three_columns(start_row=1)
    sample = feeds.sample_of("1,中央店,3\n2,駅前西店,4\n".encode("cp932"), spec)
    finding = feeds.disagreements(spec, sample)
    assert [item.tag for item in finding] == ["STARTROW"]
    assert "1 record(s) of data are dropped" in finding[0].says


def test_a_header_and_a_startrow_that_agree_report_nothing() -> None:
    """Every headed feed whose specification says so."""
    spec = three_columns(start_row=1)
    sample = feeds.sample_of("伝票番号,店舗名,数量\n1,中央店,3\n".encode("utf-8"), spec)
    assert feeds.disagreements(spec, sample) == []


def test_records_that_disagree_about_field_count_are_reported() -> None:
    sample = feeds.sample_of("1,中央店,3\n2,駅前西店,4,酒\n1,中,3\n".encode("cp932"),
                             three_columns())
    tags = [item.tag for item in feeds.disagreements(three_columns(), sample)]
    assert "RAGGED" in tags
    says = [item.says for item in feeds.disagreements(three_columns(), sample)
            if item.tag == "RAGGED"][0]
    assert "4 field(s) in 1 record(s), first at record 2" in says


def test_an_empty_file_is_reported_as_empty_and_not_as_a_layout_change() -> None:
    sample = feeds.sample_of(b"", three_columns())
    assert [item.tag for item in feeds.disagreements(three_columns(), sample)] == ["EMPTY"]


@pytest.mark.parametrize("separator", ["", "\\t"])
def test_a_separator_that_is_not_one_character_is_reported_not_guessed(
    separator: str,
) -> None:
    """A wrong delimiter turns every number this module reports into fiction.

    Both cases are the same defect from opposite ends: a row an Access version stores
    the field under a different name, so nothing is read, and a tab stored as the two
    characters `\\t`. Defaulting either to `,` would report one field per record as a
    layout finding about the sender.
    """
    spec = feeds.specifications(records([spec_row(separator=separator)],
                                        [column_row("a", 0)]))[SPEC]
    sample = feeds.sample_of(b"1,2\n", spec)
    assert "not one character" in sample.problem
    assert feeds.disagreements(spec, sample)[0].tag == "UNREADABLE"


# --- the shapes the first application did not have -------------------------
#
# Every declaration that matters here had exactly one value across its feeds, so
# these are the cases a check calibrated on this one application would get wrong. They
# are tests rather than a note because the failure mode is a false finding on somebody
# else's application, which is worse than no check.

def test_a_fixed_width_link_is_reported_and_not_read_as_delimited() -> None:
    """Counting separators in a file that has none reports one field per record.

    On an application whose links are fixed-width that is every feed, and a check that
    fires on everything is one nobody reads twice.
    """
    feed = feeds.feeds([{"name": "元受注データ", "connect":
                         f"Text;DSN={SPEC};FMT=Fixed;HDR=NO;IMEX=2"}])[0]
    assert not feed.is_delimited
    sample = feeds.sample_of("1  中央店   3\n".encode("cp932"), three_columns())
    finding = feeds.disagreements(three_columns(), sample, feed)
    assert [item.tag for item in finding] == ["FORMAT"]
    assert "Start and Width" in finding[0].says


def test_a_delimited_link_and_a_link_declaring_no_format_are_both_read() -> None:
    """The first application declared `FMT=Delimited`; refusing to read a link that declares nothing
    would turn the common case into silence."""
    for connect in (f"Text;DSN={SPEC};FMT=Delimited;HDR=NO", f"Text;DSN={SPEC};HDR=NO"):
        feed = feeds.feeds([{"name": "元商品マスタ", "connect": connect}])[0]
        assert feed.is_delimited and feeds.format_problem(feed) is None


def test_hdr_yes_makes_a_header_expected_rather_than_a_finding() -> None:
    """With `HDR=YES` Access reads the header itself.

    The first application's feeds all declared `HDR=NO`, so the `StartRow=0` finding is right there and
    would be a false claim about any application declaring the other value.
    """
    feed = feeds.feeds([{"name": "元商品マスタ", "connect":
                         f"Text;DSN={SPEC};FMT=Delimited;HDR=YES"}])[0]
    assert feed.expects_header
    sample = feeds.sample_of("伝票番号,店舗名,数量\n1,中央店,3\n".encode("utf-8"),
                             three_columns(start_row=0))
    assert feeds.disagreements(three_columns(start_row=0), sample, feed) == []


def test_hdr_yes_against_a_file_with_no_header_is_the_finding() -> None:
    feed = feeds.feeds([{"name": "元商品マスタ", "connect":
                         f"Text;DSN={SPEC};FMT=Delimited;HDR=YES"}])[0]
    sample = feeds.sample_of("1,中央店,3\n2,駅前西店,4\n".encode("cp932"),
                             three_columns())
    finding = feeds.disagreements(three_columns(), sample, feed)
    assert [item.tag for item in finding] == ["HEADER"]
    assert "read as the column names" in finding[0].says


def test_a_specification_that_states_no_order_is_compared_as_a_set() -> None:
    """`Start` is how the order is recovered, and a version difference loses it.

    Every column then reads as position zero, and a positional comparison would report
    all of them as moved - on a file whose header is in fact the declared names.
    """
    spec = feeds.specifications(records(
        [spec_row(start_row=1)],
        [{"SpecID": "28", "FieldName": name, "DataType": str(kind)}
         for name, kind in (("伝票番号", LONG), ("店舗名", TEXT), ("数量", LONG))]))[SPEC]
    assert not spec.order_known
    sample = feeds.sample_of("伝票番号,店舗名,数量\n1,中央店,3\n".encode("utf-8"), spec)
    assert sample.header.verdict == feeds.DECLARED
    assert "does not state what order" in sample.header.detail
    assert feeds.disagreements(spec, sample) == []


def test_an_unordered_specification_names_no_positions() -> None:
    """A position this cannot place is a position it must not name."""
    spec = feeds.specifications(records(
        [spec_row(start_row=1)],
        [{"SpecID": "28", "FieldName": name, "DataType": str(kind)}
         for name, kind in (("伝票番号", LONG), ("店舗名", TEXT), ("数量", LONG))]))[SPEC]
    sample = feeds.sample_of("伝票No,店名,個数\n1,中央店,3\n".encode("utf-8"), spec)
    assert sample.header.verdict == feeds.RENAMED
    assert sample.header.differences == ()
    assert "position" not in feeds.disagreements(spec, sample)[0].says


# --- the encoding the specification does not declare -------------------------

def test_feeds_that_disagree_about_encoding_are_reported_once() -> None:
    """One application's did: some CP932 and some UTF-8, every specification
    declaring `FileType=0`. An importer written against either half breaks the other."""
    spec = three_columns()
    cp932 = feeds.sample_of("1,中央店,3\n".encode("cp932"), spec)
    utf8 = feeds.sample_of("1,駅前西店,4\n".encode("utf-8"), spec)
    note = feeds.encoding_spread([(spec, cp932), (spec, utf8)])
    assert "cp932 (1)" in note and "utf-8 (1)" in note
    assert "FileType=0" in note and "not established" in note


def test_feeds_that_share_an_encoding_say_nothing() -> None:
    spec = three_columns()
    sample = feeds.sample_of("1,中央店,3\n".encode("cp932"), spec)
    assert feeds.encoding_spread([(spec, sample), (spec, sample)]) == ""


def test_the_numeric_types_are_the_ones_the_kit_documents() -> None:
    """A typo in a type code would silently stop recognising headers.

    Checked against `specifications/dao-field-types.yaml` in both directions, because
    a code missing from the set is a header this stops finding and a code wrongly in it
    is a header it invents.
    """
    yaml = pytest.importorskip("yaml")
    types = yaml.safe_load(
        (PACKAGE / "specifications" / "dao-field-types.yaml").read_text(
            encoding="utf-8"))["types"]
    documented = {code for code, entry in types.items()
                  if str(entry["access_type"]).startswith("Number")
                  or entry["access_type"] == "Currency"}
    assert feeds.NUMERIC_TYPES == documented


# --- the command -------------------------------------------------------------

def workspace(tmp_path: Path, *, files: dict[str, bytes],
              links: list[dict] | None = None,
              specs: list[dict] | None = None) -> Path:
    root = tmp_path / "A99"
    # `input/` is what tells `Workspace` this is the post-2.10.0 layout.
    samples = root / "input" / "samples"
    samples.mkdir(parents=True)
    for name, raw in files.items():
        (samples / name).write_bytes(raw)
    interfaces = root / ".ak" / "bundles" / "b1" / "interfaces"
    interfaces.mkdir(parents=True)
    io.open(interfaces.parent / "bundle.json", "w", encoding="utf-8").write("{}")
    write = lambda path, data: io.open(  # noqa: E731
        path, "w", encoding="utf-8", newline="\n").write(
            json.dumps(data, ensure_ascii=False))
    write(interfaces / "linked-tables.json", links if links is not None else [
        {"name": "元商品マスタ", "database_id": DB, "connect": CONNECT,
         "source_table_name": "itemfeed.csv"}])
    write(interfaces / "imex-specs.json", records(
        [spec_row()], specs if specs is not None else [
            column_row("店舗名", 8, TEXT), column_row("伝票番号", 0, LONG),
            column_row("数量", 40, LONG)]))
    return root


def run(root: Path) -> tuple[int, str]:
    sys.argv = ["check_feed_samples.py", "--app-root", str(root)]
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        code = checker.main()
    return code, captured.getvalue()


def test_the_command_names_the_file_the_declaration_disagrees_with(
    tmp_path: Path,
) -> None:
    """The first real run, at test scale: an extra column in the file nobody declared."""
    root = workspace(tmp_path, files={
        "Itemfeed.csv": "1,中央店,3,酒\n2,駅前西店,4,酒\n".encode("cp932")})
    code, output = run(root)
    assert code == 1
    assert "FIELDS" in output and "元商品マスタ (itemfeed.csv)" in output
    # The name on the share is capitalised and the link is not. Matching case would
    # report every feed of the first application as a missing sample.
    assert "NO SAMPLE" not in output


def test_the_command_reports_a_feed_whose_specification_is_not_in_the_bundle(
    tmp_path: Path,
) -> None:
    """A17's case: the layout of a headerless file is then declared nowhere."""
    root = workspace(tmp_path, files={"itemfeed.csv": b"1,2,3\n"},
                     links=[{"name": "元受注データ", "database_id": DB,
                             "connect": "Text;DSN=Order ﾘﾝｸの定義2;HDR=NO",
                             "source_table_name": "order.txt"}])
    code, output = run(root)
    assert code == 1
    assert "NO SPEC" in output and "Order ﾘﾝｸの定義2" in output


def test_the_command_reports_a_declared_feed_with_no_sample(tmp_path: Path) -> None:
    root = workspace(tmp_path, files={})
    code, output = run(root)
    assert code == 1
    assert "NO SAMPLE" in output and "EC-02" in output


def test_the_command_reports_a_sample_no_link_names(tmp_path: Path) -> None:
    """An operator supplying a file nothing imports is worth one line: either the
    link is missing or the file is."""
    root = workspace(tmp_path, files={
        "itemfeed.csv": "1,中央店,3\n".encode("cp932"),
        "unknown.csv": b"1,2\n"})
    code, output = run(root)
    assert code == 1
    assert "UNCLAIMED" in output and "unknown.csv" in output


def test_two_files_of_one_name_are_reported_rather_than_one_of_them_chosen(
    tmp_path: Path,
) -> None:
    """An operator collecting from several senders puts each in a folder.

    Both may hold an `order.txt`, the link names only the file, and comparing the
    declaration against whichever one sorted first could report agreement about a file
    the application never reads.
    """
    root = workspace(tmp_path, files={"itemfeed.csv": "1,中央店,3\n".encode("cp932")})
    nested = root / "input" / "samples" / "sender-b"
    nested.mkdir()
    (nested / "itemfeed.csv").write_bytes("9,駅前西店,4,酒\n".encode("cp932"))
    code, output = run(root)
    assert code == 1
    assert "AMBIGUOUS" in output and "sender-b/itemfeed.csv" in output
    # And no comparison is published against either of them.
    assert "FIELDS" not in output and "spec 3" not in output


def test_a_bundle_whose_links_name_no_specification_is_not_a_failure(
    tmp_path: Path,
) -> None:
    """A frontend can be exactly this, and correctly: its linked tables all point at
    the backend `.mdb` and none declares a DSN."""
    root = workspace(tmp_path, files={}, links=[
        {"name": "操作履歴", "database_id": "BACKEND_0000FFFF",
         "connect": ";DATABASE=C:\\example\\app\\XP\\appdata.mdb"}])
    code, output = run(root)
    assert code == 0
    assert "nothing to compare" in output


def test_an_agreeing_feed_reports_nothing(tmp_path: Path) -> None:
    root = workspace(tmp_path, files={
        "itemfeed.csv": "1,中央店,3\n2,駅前西店,4\n".encode("cp932")})
    code, output = run(root)
    assert code == 0
    assert "every declared layout agrees" in output


def test_no_bundle_is_a_second_exit_code_and_not_a_clean_report(
    tmp_path: Path,
) -> None:
    (tmp_path / "A99" / "input").mkdir(parents=True)
    code, output = run(tmp_path / "A99")
    assert code == 2 and "run `$ak acquire` first" in output


# --- A64: Access's third export verb ----------------------------------------
#
# `code_feeds` knew TransferText and TransferSpreadsheet. A data-export screen wrote
# an Excel file through `DoCmd.OutputTo` and appeared in no boundary list, and a
# `共通関数` module held a generic exporter whose every argument is a variable. The
# published boundary count was two short.


def _record(text: str, name: str = "F"):
    return {"text": text, "name": name, "database_id": "DB1"}


def test_output_to_is_a_boundary_and_is_always_outbound() -> None:
    found = feeds.code_feeds([_record(
        'DoCmd.OutputTo acOutputQuery, "連携用データ", acFormatXLS, "C:" & FileName, False')])
    assert len(found) == 1
    feed = found[0]
    assert feed.direction == "outbound"
    assert feed.table == "連携用データ"
    assert feed.declared_format == "XLS"
    assert feed.operation.startswith("OutputTo")


def test_output_to_without_a_destination_is_still_a_boundary() -> None:
    """`共通関数` is a real line: Access prompts for the file at run time. Dropping it
    for want of a fourth argument would hide an exporter whose targets nobody knows."""
    found = feeds.code_feeds([_record(
        "DoCmd.OutputTo ParaOutType, ParaTBName, acFormatXLS", "共通関数")])
    assert len(found) == 1
    assert found[0].path_expression == "" and found[0].file_name == ""
    assert found[0].table == "ParaTBName"


def test_a_commented_output_to_is_not_a_boundary() -> None:
    """A switchboard has been seen carrying one, commented out. A comment is not a call."""
    assert feeds.code_feeds([_record(
        '\'    DoCmd.OutputTo acOutputQuery, "x", acFormatXLS, "C:\\y.xls", False')]) == []


def test_output_to_naming_only_a_type_exports_the_active_object_and_is_skipped() -> None:
    """Nothing names what leaves, so there is no boundary to record."""
    assert feeds.code_feeds([_record("DoCmd.OutputTo acOutputForm")]) == []


def test_the_transfer_verbs_still_work_beside_it() -> None:
    found = feeds.code_feeds([_record(
        'DoCmd.TransferText acExportDelim, , "商品マスタ", "C:\\m.csv", True')])
    assert len(found) == 1 and found[0].direction == "outbound"
    assert found[0].operation.startswith("TransferText")


# --- A65: a path built from constants declared in the same file --------------
#
# `$ak samples` called `業務受注データパス & Format(Me.受注日, "yyyymmdd") & ".csv"`
# unresolvable, twelve lines below `Const 業務受注データパス = "\\server\user\物流部\"`,
# and said the same of four bare constant references that are complete literal paths.

CONSTS = (
    'Const \u696d\u52d9\u53d7\u6ce8\u30c7\u30fc\u30bf\u30d1\u30b9 = "' + chr(92) * 2 + 'server' + chr(92) + 'user' + chr(92) + '"\n'
    'Const LIQUOR = "C:' + chr(92) + '21.CSV"\n'
)


def test_a_bare_constant_resolves_to_a_literal_path() -> None:
    found = feeds.code_feeds([{"database_id": "DB", "name": "F", "text": CONSTS +
        'DoCmd.TransferText acImportDelim, "spec", "t", LIQUOR, True'}])
    assert len(found) == 1
    assert found[0].file_name == "21.CSV"
    assert found[0].path_expression == "C:" + chr(92) + "21.CSV"


def test_a_chain_holding_a_call_is_not_a_literal_path() -> None:
    """`Format(...)` is known at run time and not before. The constants are still
    substituted, because showing the directory beats showing a variable name - but the
    file is not matched by name, and claiming otherwise would be the overclaim."""
    found = feeds.code_feeds([{"database_id": "DB", "name": "F", "text": CONSTS +
        'DoCmd.TransferText acImportDelim, "spec", "t", '
        '\u696d\u52d9\u53d7\u6ce8\u30c7\u30fc\u30bf\u30d1\u30b9 & Format(Me.d, "yyyymmdd") & ".csv", True'}])
    assert len(found) == 1
    assert found[0].file_name == ""
    assert chr(92) * 2 + "server" in found[0].path_expression
    assert "Format(Me.d" in found[0].path_expression


def test_a_name_assigned_twice_resolves_to_nothing() -> None:
    """A data-output screen once assigned `ObjectName` two different literals for two
    different calls. Picking one would be right for one call and wrong for the other,
    which is why only a single-assignment constant resolves."""
    text = ('Const P = "C:' + chr(92) + 'a.csv"\n'
            'Const P = "C:' + chr(92) + 'b.csv"\n'
            'DoCmd.TransferText acImportDelim, "spec", "t", P, True')
    found = feeds.code_feeds([{"database_id": "DB", "name": "F", "text": text}])
    assert len(found) == 1 and found[0].file_name == ""


def test_a_commented_constant_does_not_resolve_anything() -> None:
    """An application has declared each path twice - a live block and a commented test block. If the
    commented one counted, every path would resolve to `C:` and the whole boundary
    would move onto the local disk."""
    text = ('Const P = "C:' + chr(92) + 'real.csv"\n'
            "'Const P = \"C:" + chr(92) + "test.csv\"\n"
            'DoCmd.TransferText acImportDelim, "spec", "t", P, True')
    found = feeds.code_feeds([{"database_id": "DB", "name": "F", "text": text}])
    assert len(found) == 1 and found[0].file_name == "real.csv"


def test_output_to_resolves_constants_too() -> None:
    """Wired into both scans, because OutputTo builds its destination the same way and
    a resolver in one verb and not the other is the drift A33 is about."""
    found = feeds.code_feeds([{"database_id": "DB", "name": "F", "text": CONSTS +
        'DoCmd.OutputTo acOutputQuery, "q", acFormatXLS, LIQUOR, False'}])
    assert len(found) == 1
    assert found[0].direction == "outbound" and found[0].file_name == "21.CSV"
