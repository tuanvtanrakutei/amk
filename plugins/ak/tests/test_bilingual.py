"""Composing an English name from Japanese terms, and never overclaiming one.

A composed name is a proposal. The tests that matter here are the ones that keep it
labelled as one, and the two defects the first coverage measurement exposed:

  - `商品マスタ20241231バックアップ` rendered as `..._2_0_2_4_1_2_3_1`, because
    Latin characters were taken one at a time instead of as runs. That is not a name
    anybody would accept, and it hid the real finding: a date inside a table name.
  - The term dictionary contained a column called `No`, which YAML 1.1 reads as the
    boolean false. Loading it raised from inside a normaliser three calls away.
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "contracts"))

import bilingual as bl  # noqa: E402

TERMS = {
    "商品": {"en": "product", "provenance": "reference"},
    "店舗": {"en": "store", "provenance": "reference"},
    "コード": {"en": "cd", "provenance": "reference"},
    "ＳＫコード": {"en": "sk_cd", "provenance": "analysis"},
    "名": {"en": "name", "provenance": "reference"},
    "数量": {"en": "quantity", "provenance": "reference"},
    "マスタ": {"en": "master", "provenance": "reference"},
    "元": {"en": "source", "provenance": "analysis"},
    "移動元": {"en": "movement_source", "provenance": "reference"},
    "バックアップ": {"en": "backup", "provenance": "analysis"},
    "の": {"en": "", "provenance": "analysis"},
}


def compose(name: str, accepted: dict[str, str] | None = None):
    return bl.compose(name, TERMS, accepted)


def test_a_name_composes_from_its_terms_in_source_order() -> None:
    assert compose("商品コード").english == "product_cd"
    assert compose("店舗マスタ").english == "store_master"


def test_a_trailing_index_is_a_position_not_a_word() -> None:
    """`数量1` … `数量21` are one term twenty-one times."""
    assert compose("数量12").english == "quantity_12"
    assert compose("店舗コード21").english == "store_cd_21"


def test_a_full_width_index_is_read_as_an_index() -> None:
    assert compose("数量２").english == "quantity_2"


def test_the_longest_term_wins() -> None:
    """`移動元` must not be read as `移動` plus `元`, nor `ＳＫコード` as `コード`."""
    assert compose("移動元").english == "movement_source"
    assert compose("ＳＫコード").english == "sk_cd"


def test_width_is_normalised_before_matching() -> None:
    """One application's most-joined pair is `SKコード` against `ＳＫコード`. Both are the term."""
    assert compose("SKコード").english == "sk_cd"


def test_an_interior_digit_run_stays_one_token() -> None:
    rendered = compose("商品マスタ20241231バックアップ")
    assert rendered.english == "product_master_20241231_backup"
    assert "2_0_2_4" not in rendered.english


def test_a_partial_name_is_flagged_on_the_object_even_though_nothing_is_printed() -> None:
    """A partial name is never printed inline; the appendix is where it is marked."""
    rendered = compose("商品ワケワカラン")
    assert not rendered.is_complete
    assert rendered.covered < 1.0


def test_a_name_from_reference_precedent_alone_carries_no_question_mark() -> None:
    """`?` must mean "this analysis made this up", or it means nothing.

    `商品コード` composes from `商品` and `コード`, both decided in the reference conversion
    table. That is precedent applied, not a proposal, and on one real application
    nearly a quarter of the names are in that position.
    """
    rendered = compose("商品コード")
    assert rendered.provenance == bl.REFERENCE
    assert rendered.is_settled and not rendered.accepted
    assert rendered.bilingual() == "商品コード (product_cd)"


def test_no_rendered_name_carries_a_marker() -> None:
    """Removed on request: the reader corrects names in the glossary, not inline."""
    for name in ("商品コード", "ＳＫコード商品", "商品ワケワカラン", "数量12"):
        assert "?" not in compose(name).bilingual(), name


def test_a_name_using_any_analysis_term_records_that_in_its_provenance() -> None:
    """The standing is on the object and in the appendix, not in the printed name.

    A `?` inline went on 500 of 649 names, which is wallpaper rather than a warning.
    `provenance` and `is_settled` still carry the distinction for anything that needs
    to act on it.
    """
    rendered = compose("ＳＫコード商品")
    assert rendered.is_complete
    assert rendered.provenance == bl.REFERENCE_MIX
    assert not rendered.is_settled
    assert rendered.bilingual() == "ＳＫコード商品 (sk_cd_product)"


def test_an_accepted_name_loses_the_question_mark() -> None:
    rendered = compose("商品コード", {"商品コード": "item_code"})
    assert rendered.accepted
    assert rendered.english == "item_code"
    assert rendered.bilingual() == "商品コード (item_code)"


def test_an_accepted_base_name_carries_its_index() -> None:
    rendered = compose("数量12", {"数量": "qty"})
    assert rendered.english == "qty_12"
    assert rendered.accepted


def test_a_name_with_no_term_renders_as_the_japanese_alone() -> None:
    rendered = compose("ワケワカラン")
    assert rendered.english == ""
    assert rendered.bilingual() == "ワケワカラン"


def test_a_particle_carrying_no_word_still_counts_as_covered() -> None:
    rendered = compose("商品コードの数量")
    assert rendered.is_complete
    assert rendered.english == "product_cd_quantity"


# --- provenance -------------------------------------------------------------


def test_provenance_is_reference_when_every_term_is_precedent() -> None:
    assert compose("商品コード").provenance == bl.REFERENCE


def test_provenance_is_mixed_when_any_term_is_only_proposed() -> None:
    assert compose("ＳＫコード商品").provenance == bl.REFERENCE_MIX


def test_provenance_is_none_when_nothing_matched() -> None:
    assert compose("ワケワカラン").provenance == "none"


# --- loading ----------------------------------------------------------------


def test_the_real_term_dictionary_loads_and_has_no_boolean_keys() -> None:
    """`No`, `Yes`, `On`, `Off` are booleans in YAML 1.1, and `No` is a real column."""
    terms = bl.load_terms(PACKAGE)
    assert terms, "the shipped dictionary must load"
    assert all(isinstance(key, str) for key in terms)
    assert "No" in terms, "a column called `No` must survive the YAML loader"


def test_every_shipped_term_has_an_english_name_and_a_provenance() -> None:
    for key, entry in bl.load_terms(PACKAGE).items():
        assert isinstance(entry, dict), key
        assert "en" in entry, key
        assert entry.get("provenance") in ("reference", "analysis"), key


def test_a_missing_glossary_means_nothing_accepted_rather_than_an_error(
    tmp_path: Path,
) -> None:
    assert bl.load_accepted(tmp_path / "absent.yaml") == {}


def test_only_accepted_entries_are_honoured(tmp_path: Path) -> None:
    path = tmp_path / "glossary.yaml"
    io.open(path, "w", encoding="utf-8").write(
        'columns:\n'
        '  "商品コード": {en: "item_code", status: "accepted"}\n'
        '  "店舗コード": {en: "shop_code", status: "proposed"}\n'
    )
    accepted = bl.load_accepted(path)
    assert accepted == {"商品コード": "item_code"}, (
        "a proposed name must not be treated as decided"
    )


def test_accepted_names_are_kept_per_section(tmp_path: Path) -> None:
    """A table and the datasheet form over it share a name; each keeps its own English."""
    path = tmp_path / "glossary.yaml"
    io.open(path, "w", encoding="utf-8").write(
        'tables:\n'
        '  "注文データ": {en: "order", status: "accepted"}\n'
        'screens:\n'
        '  "注文データ": {en: "order_sheet", status: "accepted"}\n'
        '  "注文照会": {en: "order_inquiry", status: "proposed"}\n'
        'queries:\n'
        '  "注文集計作成": {en: "build_order_summary", status: "accepted"}\n'
        'modules:\n'
        '  "共通処理": {en: "common", status: "accepted"}\n'
    )
    sections = bl.load_accepted_sections(path)
    assert sections["tables"] == {"注文データ": "order"}
    assert sections["screens"] == {"注文データ": "order_sheet"}
    assert sections["queries"] == {"注文集計作成": "build_order_summary"}
    assert sections["modules"] == {"共通処理": "common"}
    assert bl.load_accepted_sections(tmp_path / "absent.yaml") == {}


def test_a_roman_numeral_term_does_not_capture_the_plain_letter() -> None:
    """NFKC makes `Ⅰ` and `I` the same character.

    A term mapping `Ⅰ` to "1" therefore also matched the plain letter, and
    `元受注データI` - the test-side staging table - rendered as `source_order_data_1`.
    The shipped dictionary leaves both Roman numerals out for that reason.
    """
    terms = bl.load_terms(PACKAGE)
    assert "Ⅰ" not in terms and "Ⅱ" not in terms
    assert bl.compose("元受注データI", terms).english == "source_order_data_i"
    assert bl.compose("元受注データC", terms).english == "source_order_data_c"
    assert bl.compose("備品Ⅱ分類コード", terms).english == "supplies_ii_category_cd"


def test_no_shipped_term_collides_with_another_under_nfkc() -> None:
    """Two keys that normalise to the same text must agree on the English name.

    `ＦＬＧ` and `FLG` are the same term written two ways and both map to `flg`, which
    is fine. Two keys normalising alike with different values would make the result
    depend on dictionary order.
    """
    import unicodedata
    from collections import defaultdict

    by_normal = defaultdict(set)
    for key, entry in bl.load_terms(PACKAGE).items():
        by_normal[unicodedata.normalize("NFKC", key)].add(str(entry.get("en")))
    clashes = {k: v for k, v in by_normal.items() if len(v) > 1}
    assert not clashes, clashes


# --- the project's own vocabulary, and the wrong names it was needed for -----------

GLOSSARY = "\n".join([
    "terms:",
    '  "仕入": {en: "purchase", status: "accepted"}',
    '  "月初": {en: "beginning_of_month", status: "accepted"}',
    '  "金額": {en: "amount", status: "accepted"}',
    '  "棚卸": {en: "stocktake", status: "guessed_by_the_kit"}',
    "columns:",
    '  "受注日": {en: "order_date", status: "accepted"}',
    "",
])


def glossary_file(tmp_path: Path) -> Path:
    path = tmp_path / "glossary.yaml"
    io.open(path, "w", encoding="utf-8", newline="\n").write(GLOSSARY)
    return path


def test_a_project_term_composes_inside_a_longer_name(tmp_path: Path) -> None:
    """`glossary.yaml` has always had a `terms:` section, and `load_accepted` has
    always read it - as a whole-name override, which is the one thing a *term* is not.

    So a project that added `仕入` got it translated when a column was called exactly
    that, and `仕入単位` still came out `unit`.
    """
    terms = bl.load_terms(PACKAGE, glossary_file(tmp_path))
    assert bl.compose("仕入単位", terms, {}).english == "purchase_unit"


def test_a_vocabulary_hole_returns_a_wrong_name_not_an_empty_one(tmp_path: Path) -> None:
    """Why the section above is worth more than coverage.

    One application has seven columns named for a weekday (one weekday character plus a common word), so `月` and `金`
    are single-character terms. Without a longer term above them the composer read
    `月初在庫` as `monday_stock` and `合計金額` as `total_friday` - and labelled both
    `_partial_`, which a reader takes for *unfinished* rather than *wrong*.
    """
    kit = bl.load_terms(PACKAGE)
    assert bl.compose("合計金額", kit, {}).english == "total_friday", (
        "if this stops being wrong the kit spec changed; the test below is the fix")
    with_project = bl.load_terms(PACKAGE, glossary_file(tmp_path))
    assert bl.compose("合計金額", with_project, {}).english == "total_amount"
    assert bl.compose("月初在庫", with_project, {}).english == "beginning_of_month_stock"


def test_only_an_accepted_term_becomes_vocabulary(tmp_path: Path) -> None:
    """A `proposed` row is what the kit guessed. Feeding a guess back in as vocabulary
    would let one bad proposal spread across every name containing it."""
    terms = bl.load_terms(PACKAGE, glossary_file(tmp_path))
    assert "棚卸" not in terms
    # And a `columns:` entry is a name, not a term - it must not compose either.
    assert "受注日" not in terms


def test_no_glossary_is_not_an_error() -> None:
    assert bl.load_terms(PACKAGE, None) == bl.load_terms(PACKAGE)
    assert bl.project_terms(Path("nowhere.yaml")) == {}


# --- A53: a separator is not an untranslated word ----------------------------------

def test_a_separator_does_not_make_a_complete_name_partial(tmp_path: Path) -> None:
    """`受付・結果更新` composed as `reception_result_update` - correct and complete - and
    still read `_partial_`, because the katakana middle dot matched no term and never
    will. A reader chasing that marker looks for a missing word that does not exist.
    """
    terms = {"受付": {"en": "reception"}, "結果": {"en": "result"}, "更新": {"en": "update"}}
    rendered = bl.compose("受付・結果更新", terms, {})
    assert rendered.english == "reception_result_update"
    assert rendered.is_complete


def test_a_real_gap_is_still_partial() -> None:
    """Narrowing what counts must not stop coverage falling when a word is missing."""
    terms = {"受付": {"en": "reception"}, "更新": {"en": "update"}}
    rendered = bl.compose("受付・結果更新", terms, {})
    assert not rendered.is_complete, "結果 is genuinely untranslated"


def test_separators_are_decided_by_category_not_by_a_list() -> None:
    """The next application will separate its words with something this one does not."""
    assert bl._is_separator("・") and bl._is_separator("／") and bl._is_separator(" ")
    assert not bl._is_separator("商") and not bl._is_separator("A") and not bl._is_separator("1")


def test_a_name_that_is_only_separators_is_not_claimed_as_covered() -> None:
    """Dividing by an empty countable set must not read as 100%."""
    assert bl.compose("・・", {"商品": {"en": "product"}}, {}).covered == 0.0


# --- the label before the rename ---------------------------------------------

def test_a_glossary_written_before_the_rename_is_read_with_the_new_label() -> None:
    """Terms and glossaries written before the rename say `A01`. They still count as
    precedent, so an existing workspace renders the same names with the same standing."""
    legacy = {key: {**value, "provenance": "A01" if value["provenance"] == "reference"
                    else value["provenance"]} for key, value in TERMS.items()}
    assert bl.compose("商品コード", legacy, {}).provenance == bl.REFERENCE
    assert bl.compose("商品コード", legacy, {}).is_settled
    assert bl.compose("ＳＫコード商品", legacy, {}).provenance == bl.REFERENCE_MIX
    assert bl.normalize_provenance("A01+analysis") == bl.REFERENCE_MIX
    assert bl.normalize_provenance("analysis") == "analysis"


# --- A104: common business words, and a Latin name carved by a one-letter term ----

def test_a_latin_name_is_not_carved_by_a_one_letter_term() -> None:
    """`Ｐ` is a term and NFKC makes it `P`, so `PaperSize` came out `p`, 11% covered."""
    terms = {"Ｐ": {"en": "p"}, "コード": {"en": "cd"}}
    rendered = bl.compose("PaperSize", terms, {})
    assert rendered.english == "papersize"
    assert rendered.is_complete


def test_a_latin_term_still_matches_beside_japanese() -> None:
    """The edge rule binds only where the neighbour is Latin too."""
    terms = {"SK": {"en": "sk"}, "ＳＫコード": {"en": "sk_cd"}, "品": {"en": "goods"},
             "C品": {"en": "c_goods"}, "Ｐ": {"en": "p"}, "数": {"en": "count"}}
    assert bl.compose("ＳＫコード", terms, {}).english == "sk_cd"
    assert bl.compose("C品", terms, {}).english == "c_goods"
    assert bl.compose("Ｐ数", terms, {}).english == "p_count"


def test_common_business_words_compose_completely() -> None:
    """Without `納品` the composer took `品` alone and printed a wrong name as partial."""
    terms = bl.load_terms(PACKAGE)
    for japanese, english in {
        "納品希望日": "goods_delivery_requested_date",
        "納品予定日の最小": "goods_delivery_scheduled_date_min",
        "入荷予定日": "receiving_scheduled_date",
        "用紙サイズマスタ": "paper_size_master",
        "希望種別": "requested_kind",
        "用紙設定マスタ": "paper_settings_master",
        "管理マスタ": "management_master",
        "雑貨データ": "sundries_data",
        "サラダバー備品データ": "salad_bar_supplies_data",
        "商品マスタ保守": "product_master_maintenance",
        "雑貨翌日分受注照会": "sundries_next_day_portion_order_inquiry",
        "雑貨受発注品合計表": "sundries_order_purchase_order_goods_total_report",
        "初期処理": "initial_processing",
    }.items():
        rendered = bl.compose(japanese, terms, {})
        assert (rendered.english, rendered.is_complete) == (english, True), japanese
