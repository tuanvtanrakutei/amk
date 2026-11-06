"""The conformance checker, and the one regression that keeps it honest.

A checker written against a template measures conformance to that template. This
one is written against what a phase document must *establish*, and the way to prove
the difference is to run it over the reference set the kit was built from: if the
gold standard fails a content check, the contract is wrong and the document is not.

That regression runs here whenever the reference set is on this machine, and is
skipped rather than faked when it is not - a test that quietly passes because its
subject is absent is worse than no test.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "scripts"))

import validate_phase_conformance as checker  # noqa: E402

# The reference set the kit is calibrated on is not in the repository. Point
# AK_REFERENCE_SET at its directory to run the regressions below; unset, they skip.
_REFERENCE_ENV = os.environ.get("AK_REFERENCE_SET", "").strip()
REFERENCE = Path(_REFERENCE_ENV) if _REFERENCE_ENV else None
HAS_REFERENCE = REFERENCE is not None and REFERENCE.is_dir()


def write(root: Path, name: str, body: str) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    path = root / name
    path.write_text(body, encoding="utf-8")
    return path


def run(outputs: Path, *extra: str) -> int:
    argv = sys.argv
    sys.argv = ["validate_phase_conformance.py", "--outputs", str(outputs), *extra]
    try:
        return checker.main()
    finally:
        sys.argv = argv


# --- content checks ---------------------------------------------------------

def test_a_document_with_no_diagram_fails() -> None:
    results = checker.content_checks(1, "# X\n\nNaming convention: production names.\n\nOB-01 something.\n")
    failed = {r["check"] for r in results if r["status"] == "FAIL"}
    assert "diagram_present" in failed


def test_a_document_whose_findings_have_no_address_fails() -> None:
    """A finding no later phase can cite is a finding Phase 6 cannot consolidate."""
    body = "# X\n\nProduction names are kept.\n\n```mermaid\ngraph TD\n```\n"
    results = checker.content_checks(4, body)
    failed = {r["check"] for r in results if r["status"] == "FAIL"}
    assert "identifiers:WF-" in failed and "identifiers:BR-" in failed


def test_a_document_that_never_says_how_it_treats_names_fails() -> None:
    results = checker.content_checks(2, "# X\n\n```mermaid\ngraph TD\n```\n\nF-001 something.\n")
    failed = {r["check"] for r in results if r["status"] == "FAIL"}
    assert "naming_convention" in failed


def test_unfilled_placeholders_and_left_in_instructions_fail() -> None:
    body = (
        "# {{APP_ID}}\n\nProduction names.\n\n<!-- delete this -->\n"
        "```mermaid\ngraph TD\n```\n\nOB-01 x.\n"
    )
    results = checker.content_checks(1, body)
    failed = {r["check"] for r in results if r["status"] == "FAIL"}
    assert {"no_unfilled_placeholders", "no_template_instructions"} <= failed


def test_a_generated_facts_block_is_not_a_template_instruction() -> None:
    body = (
        "# A\n\nProduction names.\n\n<!-- ak:facts identifiers -->\nOB-01 x.\n<!-- /ak:facts -->\n"
        "```mermaid\ngraph TD\n```\n"
    )
    results = checker.content_checks(1, body)
    assert "no_template_instructions" not in {r["check"] for r in results if r["status"] == "FAIL"}
    left_in = checker.content_checks(1, body + "\n<!-- delete this -->\n")
    assert "no_template_instructions" in {r["check"] for r in left_in if r["status"] == "FAIL"}


def test_phase4_needs_a_diagram_for_every_workflow() -> None:
    body = (
        "Production names.\n\n```mermaid\ngraph TD\n```\n\n"
        "WF-001 WF-002 WF-003 and BR-ORD-01.\n"
    )
    results = checker.content_checks(4, body)
    result = next(r for r in results if r["check"] == "diagram_per_workflow")
    assert result["status"] == "FAIL"
    assert "1 diagram(s) for 3 workflow(s)" in result["detail"]


def test_a_complete_phase1_document_passes_content() -> None:
    body = (
        "## Naming Convention\n\nProduction names, never translate. Romaji alias.\n\n"
        "```mermaid\nerDiagram\n```\n\n| OB-01 | something | evidence |\n"
    )
    results = checker.content_checks(1, body)
    assert all(r["status"] == "PASS" for r in results), [r for r in results if r["status"] == "FAIL"]


# --- apparatus checks -------------------------------------------------------

def test_a_document_citing_evidence_that_does_not_exist_fails_apparatus() -> None:
    registers = {"evidence_ids": {"A99-P1-NAV-001"}}
    results = checker.apparatus_checks(1, "See `A99-P1-NAV-007`.", registers)
    result = next(r for r in results if r["check"] == "evidence_citations_resolve")
    assert result["status"] == "FAIL" and "A99-P1-NAV-007" in result["detail"]


def test_a_document_with_no_source_coverage_fails_apparatus() -> None:
    results = checker.apparatus_checks(1, "# X", {})
    failed = {r["check"] for r in results if r["status"] == "FAIL"}
    assert "source_coverage" in failed


def test_a_retired_phase_document_is_named_and_not_checked(
        tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    """A78. An old workspace keeps its Phase 6, and no contract is left to hold it to."""
    outputs = tmp_path / "outputs"
    write(outputs, "A99_Phase1_DataUnderstanding_EN.md",
          "## Naming Convention\n\nProduction names.\n\n```mermaid\ngraph TD\n```\n\nOB-01 x.\n")
    write(outputs, "A99_Phase6_Synthesis_EN.md", "# Synthesis\n")
    assert run(outputs) == 0
    captured = capsys.readouterr()
    assert "A99_Phase6_Synthesis_EN.md belongs to a retired phase" in captured.err
    assert "1 phase document(s)" in captured.out


# --- end to end -------------------------------------------------------------

def test_content_failures_fail_the_run_and_apparatus_alone_does_not(tmp_path: Path) -> None:
    outputs = tmp_path / "outputs"
    write(outputs, "A99_Phase1_DataUnderstanding_EN.md",
          "## Naming Convention\n\nProduction names.\n\n```mermaid\ngraph TD\n```\n\nOB-01 x.\n")
    # Content complete, apparatus absent: passes by default, fails under --strict.
    assert run(outputs) == 0
    assert run(outputs, "--strict") == 1


def test_a_pass_says_it_does_not_count_apparatus_failures(tmp_path: Path, capsys) -> None:
    outputs = tmp_path / "outputs"
    write(outputs, "A99_Phase1_DataUnderstanding_EN.md",
          "## Naming Convention\n\nProduction names.\n\n```mermaid\ngraph TD\n```\n\nOB-01 x.\n")
    run(outputs)
    assert "PASS does not count the" in capsys.readouterr().out
    run(outputs, "--strict")
    assert "PASS does not count" not in capsys.readouterr().out


def test_a_missing_outputs_directory_is_an_error_not_a_pass(tmp_path: Path) -> None:
    assert run(tmp_path / "nowhere") == 2


def test_a_directory_with_no_phase_documents_is_an_error(tmp_path: Path) -> None:
    outputs = tmp_path / "outputs"
    write(outputs, "notes.md", "hello")
    assert run(outputs) == 2


# --- the regression the contract is judged by -------------------------------

@pytest.mark.skipif(not HAS_REFERENCE, reason="needs the reference set: runs before every release, AK_REFERENCE_SET=<reference folder> python plugins/ak/scripts/check_release.py")
def test_the_reference_set_passes_every_content_check() -> None:
    """If this fails, the contract is wrong - not the reference.

    The reference set is the standard the kit was built from. A content check it
    cannot satisfy is a check demanding something that was never necessary to
    produce a document a migration team could use.
    """
    assert run(REFERENCE, "--group", "content") == 0


@pytest.mark.skipif(not HAS_REFERENCE, reason="needs the reference set: runs before every release, AK_REFERENCE_SET=<reference folder> python plugins/ak/scripts/check_release.py")
def test_the_reference_set_fails_apparatus_and_that_is_the_point() -> None:
    """It cites its sources in prose and has no machine-checkable trail.

    Which is precisely the gap this kit exists to close: excellent content with no
    way to verify a single citation mechanically. Asserting the failure keeps the
    two groups from quietly merging.
    """
    assert run(REFERENCE, "--strict") == 1


# --- the finder table against the scheme ------------------------------------
#
# The finder table used to be a hand-written copy of the scheme's namespaces, and it
# drifted: `RA-`, `RW-`, `RS-` and `Q` were declared in the scheme and absent here, so
# the first Phase 3 this kit produced allocated eight risks and four questions that no
# check could see. Deriving the finders from the scheme instead was worse - it made the
# finder as strict as the scheme, which hides a malformed identifier rather than
# reporting it, and failed the reference set. So the two tables stay separate and these
# tests hold them together.


def test_every_scheme_namespace_has_a_finder() -> None:
    missing = sorted(set(checker.SCHEME_PATTERNS) - set(checker.NAMESPACE_PATTERNS))
    assert not missing, (
        f"{missing} are declared in identifier-scheme.yaml but nothing looks for them, "
        "so identifiers in those namespaces are invisible to every check"
    )


def test_every_finder_has_a_scheme_namespace() -> None:
    unknown = sorted(set(checker.NAMESPACE_PATTERNS) - set(checker.SCHEME_PATTERNS))
    assert not unknown, f"{unknown} are looked for but the scheme does not declare them"


@pytest.mark.parametrize(
    "identifier",
    [
        "OB-01", "F-123", "BR-ORD-06", "BR-W001-03", "WF-004", "WF-004a", "DISC-02",
        "RD-01", "RA-08", "RW-03", "RS-02", "UK-D04", "UK-L01", "AS-05", "E-06",
        "Q16", "d01", "r07",
    ],
)
def test_the_finder_accepts_what_the_scheme_accepts(identifier: str) -> None:
    """A well-formed identifier the finder misses is one no check will ever see."""
    namespace = next(
        key for key, pattern in checker.SCHEME_PATTERNS.items()
        if pattern.match(identifier)
    )
    found = checker.NAMESPACE_PATTERNS[namespace].findall(f"see {identifier} above")
    assert identifier in found, (
        f"{identifier} matches the scheme for {namespace} but the finder does not find it"
    )


def test_the_finder_is_looser_than_the_scheme_so_malformed_ids_are_reported() -> None:
    """`BR-M01` is in the reference set and off-scheme. It must be found, then faulted.

    If the finder rejected it the document would appear clean, which is the failure
    mode this split exists to prevent.
    """
    assert checker.NAMESPACE_PATTERNS["BR-"].findall("rule BR-M01 applies") == ["BR-M01"]
    assert not checker.SCHEME_PATTERNS["BR-"].match("BR-M01")


def _register(items: list[dict]) -> dict:
    return {"app_id": "SYN", "generated_at": "2026-09-04T00:00:00+00:00",
            "items": items}


def _item(**overrides) -> dict:
    base = {
        "id": "SYN-P1-TABLE_INVENTORY-001", "run_id": "R", "app_id": "SYN",
        "phase": 1, "role": "data_understanding", "task_id": "SYN-P1-TABLE_INVENTORY",
        "statement": "22 tables carry 161 columns.", "status": "EXTRACTED",
        "source_type": "RUNTIME", "source_path": "databases/tables.json",
        "confidence": 1.0, "created_at": "2026-09-04T00:00:00+00:00",
    }
    return base | overrides


def test_evidence_register_must_conform_to_its_schema(tmp_path: Path) -> None:
    """The register carried an evidence CLASS in the source_type field for months.

    `validate_structure.py` checks that `schemas/evidence.schema.json` exists; nothing
    checked any register against it, so fifteen items whose `source_type` was
    DOCUMENT, UI_DEFINITION or OPERATOR_DECLARATION - none of them a medium the schema
    permits - passed every gate the kit has.
    """
    import json

    outputs = tmp_path / "output"
    (outputs / "registers").mkdir(parents=True)
    (outputs / "registers" / "SYN_Evidence.json").write_text(
        json.dumps(_register([_item(source_type="DOCUMENT")])), encoding="utf-8")

    errors = checker._schema_errors(outputs)
    assert errors, "an evidence class in the source_type field must be reported"
    assert "source_type" in errors[0]

    (outputs / "registers" / "SYN_Evidence.json").write_text(
        json.dumps(_register([_item(source_type="XLSX", evidence_class="DOCUMENT")])),
        encoding="utf-8")
    assert checker._schema_errors(outputs) == []


def test_ec01_is_evaluated(tmp_path: Path) -> None:
    """Rule EC-01 was prose against two fields no register populated.

    So the rule had never been evaluated once. Its first real run found three
    violations: two BEHAVIOUR statements labelled INTENT, and a BEHAVIOUR conclusion
    drawn from a screenshot.
    """
    import json

    outputs = tmp_path / "output"
    (outputs / "registers").mkdir(parents=True)

    # SCHEMA cannot support MEANING: a table name is not a statement of its role.
    (outputs / "registers" / "SYN_Evidence.json").write_text(
        json.dumps(_register([
            _item(evidence_class="SCHEMA", claim_kind="MEANING")])), encoding="utf-8")
    violations = checker._class_kind_violations(outputs)
    assert violations and "SCHEMA cannot support MEANING" in violations[0]

    (outputs / "registers" / "SYN_Evidence.json").write_text(
        json.dumps(_register([
            _item(evidence_class="SCHEMA", claim_kind="STRUCTURE")])), encoding="utf-8")
    assert checker._class_kind_violations(outputs) == []


def test_an_unclassified_register_is_reported(tmp_path: Path) -> None:
    """An item stating no class cannot be checked against EC-01 to EC-06 at all."""
    import json

    outputs = tmp_path / "output"
    (outputs / "registers").mkdir(parents=True)
    (outputs / "registers" / "SYN_Evidence.json").write_text(
        json.dumps(_register([_item(), _item(id="SYN-P1-TABLE_INVENTORY-002",
                                            evidence_class="SCHEMA")])),
        encoding="utf-8")
    registers = checker.load_registers(outputs)
    assert registers["evidence_total"] == 2
    assert registers["evidence_unclassified"] == 1


# --- A49: the gate could only read English -----------------------------------------

CONFORMANT = {
    "EN": "# Phase 1\n\n## Naming Convention\n\nProduction names remain authoritative.\n"
          "\n## Source Coverage\n\n| Evidence class | Supplied |\n",
    "VI": "# Giai đoạn 1\n\n## Quy ước đặt tên\n\nTên production vẫn là tên có thẩm quyền.\n"
          "\n## Mức độ bao phủ nguồn\n\n| Lớp bằng chứng | Có |\n",
    "JA": "# フェーズ1\n\n## 命名規則\n\n本番名をそのまま使う。\n\n## ソースカバレッジ\n\n証拠クラス\n",
}
SILENT = "# Phase 1\n\n## Overview\n\nA document that says nothing about either.\n"


def status(results: list, name: str) -> str:
    return [r for r in results if r["check"] == name][0]["status"]


def both(tmp_path: Path, filename: str, body: str) -> tuple[str, str]:
    path = tmp_path / filename
    path.write_text(body, encoding="utf-8")
    return (status(checker.content_checks(1, body, path), "naming_convention"),
            status(checker.apparatus_checks(1, body, {}, path), "source_coverage"))


@pytest.mark.parametrize("language", ["EN", "VI", "JA"])
def test_a_conformant_document_passes_in_every_output_language(language, tmp_path) -> None:
    """A49. `NAMING_SIGNALS` was four English substrings and `source_coverage` tested
    `"source coverage" in lower`, while `$ak init --languages EN,JA,VI` offers three.

    A Vietnamese Phase 1 failed both with sections `## Quy ước đặt tên` and
    `## Mức độ bao phủ nguồn` present, and the failure text said the document held no
    such statement - which a reader would act on by adding a section already there.
    """
    assert both(tmp_path, f"A99_Phase1_X_{language}.md",
                CONFORMANT[language]) == ("PASS", "PASS")


@pytest.mark.parametrize("language", ["EN", "VI", "JA"])
def test_a_document_that_really_lacks_them_still_fails(language, tmp_path) -> None:
    """The point is to read three languages, not to stop checking."""
    assert both(tmp_path, f"A99_Phase1_X_{language}.md", SILENT) == ("FAIL", "FAIL")


def test_a_document_with_no_language_suffix_is_read_as_english(tmp_path) -> None:
    assert both(tmp_path, "A99_Phase1_X.md", CONFORMANT["EN"]) == ("PASS", "PASS")


def test_an_unknown_language_searches_every_phrase_rather_than_failing(tmp_path) -> None:
    """Degrade to looser, never to a failure about a section the document has.

    Reporting a document as non-conformant because nobody has translated the checker
    is a defect in the checker.
    """
    assert both(tmp_path, "A99_Phase1_X_DE.md", CONFORMANT["VI"]) == ("PASS", "PASS")


def test_every_output_language_the_kit_offers_has_signals() -> None:
    """A language in `output_languages` with no phrases is the defect coming back."""
    import yaml

    spec = yaml.safe_load(
        (PACKAGE / "specifications" / "language-support.yaml").read_text(encoding="utf-8"))
    human = spec["human_languages"]
    for check, by_language in human["conformance_signals"].items():
        for language in human["output_languages"]:
            assert by_language.get(language), f"{check} has no {language} phrases"


# --- A52: a column name shaped like an identifier -----------------------------------

def test_a_column_name_in_backticks_is_not_an_identifier(tmp_path: Path) -> None:
    """A Phase 1 once named the SQL Server table 受注年月商品, whose columns are `d1` …
    `d31` - and `d31` is exactly the shape of the `d-` namespace. The checker reported a
    dangling identifier against a document that had allocated everything it cited.

    The reference set settles which way to resolve it: it writes namespace identifiers
    as plain prose in table cells (`| d01 | 店舗受注データ | …`) and column names inside
    backticks (`` `d31` ``). The same collision, already distinguished by the gold
    standard's own typography.
    """
    text = "# Phase 1\n\nThe columns are `d1` … `d31`, plus `合計数量 = d1+d2+...+d31`.\n"
    assert "d31" not in checker.prose(text)
    assert "d31" in text, "the document is untouched; only the scan is narrowed"


def test_an_identifier_in_prose_is_still_found() -> None:
    """Narrowing the scan must not stop it finding what it is for."""
    text = "| d01 | 店舗受注データ | .dat | Store ordering |\n\nSee OB-01 and WF-003.\n"
    scanned = checker.prose(text)
    assert "d01" in scanned and "OB-01" in scanned and "WF-003" in scanned


def test_a_fenced_block_is_not_scanned() -> None:
    """A mermaid diagram or a VBA excerpt is code, whatever it happens to contain."""
    text = "# Phase 1\n\n```vb\nDim d31 As Double   ' WF-999 is not a citation here\n```\n"
    scanned = checker.prose(text)
    assert "d31" not in scanned and "WF-999" not in scanned


def test_blanking_preserves_length(tmp_path: Path) -> None:
    """Blanked rather than removed, so nothing downstream depends on offsets shifting."""
    text = "a `d31` b\n\n```\nd31\n```\n"
    assert len(checker.prose(text)) == len(text)


# --- A54: malformed identifiers were invisible to the check that judges them ---------

def test_a_namespace_prefix_with_the_wrong_shape_is_reported() -> None:
    """`identifiers_wellformed` judges what the finder found, and for most namespaces the
    finder *is* the scheme - `OB-` is the same pattern on both sides. So `OB-S01` was not
    a malformed OB identifier, it was not an identifier at all, and eight of them passed
    unreported in one Phase 2.

    The module's own comment says deriving the finder from the scheme "means a malformed
    identifier becomes invisible rather than reported". That was fixed for `BR-` and left
    standing everywhere else.
    """
    assert checker.malformed_identifiers("See OB-S01 and RS-1 here.") == ["OB-S01", "RS-1"]


def test_a_well_formed_identifier_is_not_reported() -> None:
    assert checker.malformed_identifiers("See OB-01, RS-02, WF-003 and F-001.") == []


def test_a_word_that_merely_starts_with_a_prefix_is_not_an_identifier() -> None:
    """`E-` is a namespace. `E-mail` is not a finding, and requiring a digit is what
    separates them."""
    assert checker.malformed_identifiers("Reach us by E-mail, or by e-mail.") == []


def test_the_gold_standard_allocates_nothing_off_scheme() -> None:
    """Calibration, the same way the content checks are calibrated: if the reference set
    trips this, the scheme is written wrong and the documents are not."""
    if not HAS_REFERENCE:
        pytest.skip("needs the reference set: runs before every release, AK_REFERENCE_SET=<reference folder> python plugins/ak/scripts/check_release.py")
    offenders = {}
    for path in sorted(REFERENCE.glob("*.md")):
        if not checker.PHASE_FILE.search(path.name):
            continue
        found = checker.malformed_identifiers(checker.prose(checker.read(path)))
        if found:
            offenders[path.name] = found
    assert not offenders, offenders


def test_code_spans_are_excluded_here_too(tmp_path: Path) -> None:
    """A52's rule applies: a namespace-shaped token inside backticks is code."""
    assert checker.malformed_identifiers(checker.prose("the column `OB-S01` is text")) == []


# --- the two scheme fields nothing read until A56 ----------------------------
#
# `owned_by` and `requires_severity` were declared on every risk namespace and opened
# by no code. A Phase 2 allocated five findings into RS - Phase 5's namespace,
# named "security and compliance", one of them about line and rectangle controls -
# and eight into OB, and published them twice with nothing objecting.


def test_a_phase_allocating_outside_its_namespaces_fails_apparatus() -> None:
    registers = {"identifier_entries": [
        {"id": "RS-01", "namespace": "RS-", "phase": 2, "severity": "HIGH"},
    ]}
    results = checker.apparatus_checks(2, "# X", registers)
    result = next(r for r in results if r["check"] == "identifier_namespace_owned")
    assert result["status"] == "FAIL" and "RS-01" in result["detail"]


def test_the_owning_phase_may_allocate() -> None:
    registers = {"identifier_entries": [
        {"id": "RS-01", "namespace": "RS-", "phase": 5, "severity": "HIGH"},
    ]}
    results = checker.apparatus_checks(5, "# X", registers)
    result = next(r for r in results if r["check"] == "identifier_namespace_owned")
    assert result["status"] == "PASS"


def test_a_risk_without_a_severity_fails_apparatus() -> None:
    """Phase 6 consolidates from the register, not from the prose table, so a severity
    printed in a document and absent from the register leaves nothing to rank by."""
    registers = {"identifier_entries": [
        {"id": "RD-05", "namespace": "RD-", "phase": 1},
        {"id": "RD-06", "namespace": "RD-", "phase": 1, "severity": "  "},
        {"id": "OB-01", "namespace": "OB-", "phase": 1},
    ]}
    results = checker.apparatus_checks(1, "# X", registers)
    result = next(r for r in results if r["check"] == "severity_recorded")
    assert result["status"] == "FAIL"
    assert "RD-05" in result["detail"] and "RD-06" in result["detail"]
    # OB- does not require one, so it must not be accused of lacking it.
    assert "OB-01" not in result["detail"]


def test_every_risk_namespace_is_owned_by_some_phase() -> None:
    """A risk namespace nobody owns is one a phase will take from another - which is
    what Phase 2 did, there being no risk namespace owned by phase 2 at all."""
    risks = {n: r for n, r in checker.SCHEME_RULES.items() if r["requires_severity"]}
    assert risks, "no namespace declares requires_severity; the rule has gone missing"
    owners = {phase for rule in risks.values() for phase in rule["owned_by"]}
    for phase in ("phase1", "phase2", "phase3", "phase4", "phase5"):
        assert phase in owners, (
            f"{phase} owns no risk namespace, so a risk it finds has nowhere to go"
        )


# --- carrying the earlier phases' unknowns ----------------------------------
#
# Requested by the operator before Phase 3. Measured at that moment, a Phase 2
# mentioned none of Phase 1's open UK-/Q items, and the cost was already in the
# register: Q108 asks what Q103 already asked of the same owner about the same file.


def test_a_phase_that_ignores_an_earlier_open_question_fails_apparatus() -> None:
    registers = {"identifier_entries": [
        {"id": "Q103", "namespace": "Q", "phase": 1},
        {"id": "UK-D02", "namespace": "UK-", "phase": 1},
    ]}
    results = checker.apparatus_checks(2, "# X", registers)
    result = next(r for r in results if r["check"] == "prior_unknowns_accounted")
    assert result["status"] == "FAIL"
    assert "Q103" in result["detail"] and "UK-D02" in result["detail"]


def test_mentioning_the_item_is_enough_to_account_for_it() -> None:
    """The check asks that the phase SAY something, not that it close anything.
    `unchanged`, recorded deliberately, is information."""
    registers = {"identifier_entries": [{"id": "Q103", "namespace": "Q", "phase": 1}]}
    results = checker.apparatus_checks(
        2, "| Q103 | Phase 1 | unchanged | no screen bears on it |", registers)
    result = next(r for r in results if r["check"] == "prior_unknowns_accounted")
    assert result["status"] == "PASS"


def test_a_resolved_or_superseded_item_is_not_carried() -> None:
    registers = {"identifier_entries": [
        {"id": "Q6", "namespace": "Q", "phase": 1, "resolved_by": "A99-P1-INTERVIEW-001"},
        {"id": "Q108", "namespace": "Q", "phase": 1, "superseded_by": "Q103"},
    ]}
    results = checker.apparatus_checks(3, "# X", registers)
    result = next(r for r in results if r["check"] == "prior_unknowns_accounted")
    assert result["status"] == "PASS"


def test_phase_one_carries_nothing() -> None:
    """There is no earlier phase, so the check must not run and must not invent a pass
    that hides a later regression."""
    registers = {"identifier_entries": [{"id": "Q1", "namespace": "Q", "phase": 1}]}
    names = {r["check"] for r in checker.apparatus_checks(1, "# X", registers)}
    assert "prior_unknowns_accounted" not in names


def test_an_identifier_from_the_same_phase_is_not_carried() -> None:
    """Only EARLIER phases. A phase does not have to cite its own unknowns twice."""
    registers = {"identifier_entries": [{"id": "UK-S01", "namespace": "UK-", "phase": 2}]}
    results = checker.apparatus_checks(2, "# X", registers)
    result = next(r for r in results if r["check"] == "prior_unknowns_accounted")
    assert result["status"] == "PASS"


# --- A67: a correction announced in the prose and registered nowhere ----------
#
# A Phase 3 corrected two published Phase 1 risks - the actor behind the `99`
# placeholders, and what destroys 準備数 - wrote `**corrected**` in its carried-forward
# table, and registered neither. Errata was checked in Phase 6 only, and `E-` was owned
# by Phase 6 alone, so the remedy could not be carried out at the phase that found it.


def test_a_phase_that_announces_a_correction_and_registers_none_fails() -> None:
    results = checker.apparatus_checks(3, "| RD-05 | Phase 1 | **corrected** | \u00a76 |", {})
    result = next(r for r in results if r["check"] == "corrections_registered")
    assert result["status"] == "FAIL"
    assert "E-" in result["detail"]


def test_the_same_correction_with_an_entry_passes() -> None:
    registers = {"errata_ids": {"E-02"}}
    results = checker.apparatus_checks(
        3, "| RD-05 | Phase 1 | **corrected** | E-02, \u00a76 |", registers)
    result = next(r for r in results if r["check"] == "corrections_registered")
    assert result["status"] == "PASS"


def test_a_phase_that_corrects_nothing_is_not_asked_for_errata() -> None:
    """Most phases correct nothing. A check that fires on all of them would be noise
    and would teach the reader to skip it."""
    results = checker.apparatus_checks(3, "# X", {})
    result = next(r for r in results if r["check"] == "corrections_registered")
    assert result["status"] == "PASS"


def test_phase_one_is_never_asked_to_register_a_correction() -> None:
    """Nothing is published before it, so it can correct nothing."""
    names = {r["check"] for r in checker.apparatus_checks(1, "**corrected**", {})}
    assert "corrections_registered" not in names


def test_errata_cited_before_phase_six_must_resolve() -> None:
    """The check ran inside `if phase == 6`, so an E- cited by Phase 3 resolved to
    nothing and nobody was told."""
    results = checker.apparatus_checks(3, "corrected by E-09.", {"errata_ids": {"E-01"}})
    result = next(r for r in results if r["check"] == "errata_resolve")
    assert result["status"] == "FAIL" and "E-09" in result["detail"]


def test_an_errata_id_does_not_have_to_be_in_the_identifier_register() -> None:
    """It has its own register and its own check. Requiring both means registering
    every correction twice to satisfy two checkers."""
    registers = {"identifier_ids": {"RD-05"}, "errata_ids": {"E-02"}}
    results = checker.apparatus_checks(3, "RD-05 is corrected by E-02.", registers)
    result = next(r for r in results if r["check"] == "identifiers_resolve")
    assert result["status"] == "PASS", result["detail"]


def test_the_scheme_lets_a_middle_phase_allocate_an_errata_id() -> None:
    rules = checker.load_scheme_rules()
    if not rules:
        import pytest as _pytest
        _pytest.skip("no PyYAML")
    assert "phase3" in rules["E"]["owned_by"]
    assert "phase1" not in rules["E"]["owned_by"]


def test_a_middle_phase_errata_entry_is_not_a_namespace_trespass() -> None:
    """`identifier_namespace_owned` read `owned_by` and would have rejected the entry
    the contract asks that phase to write."""
    registers = {"identifier_entries": [
        {"id": "E-01", "namespace": "E-", "phase": 3, "title": "x"}]}
    results = checker.apparatus_checks(3, "# X", registers)
    result = next(r for r in results if r["check"] == "identifier_namespace_owned")
    assert result["status"] == "PASS", result["detail"]


# --- readability ------------------------------------------------------------
#
# `references/technical-writing.md` asks for diagrams before paragraphs, short sentences
# and no hedges. The checks warn and never fail, because the reference set does not
# pass them either, so what these tests pin is that they report and that they stay out
# of the exit status.

def readability(body: str, name: str = "X_Phase1_DataUnderstanding_EN.md") -> dict[str, dict]:
    return {r["check"]: r for r in checker.readability_checks(1, body, Path(name))}


def test_a_section_of_prose_with_no_diagram_warns() -> None:
    body = "## 1. Overview\n\n" + "The import writes the order table. " * 70 + "\n"
    result = readability(body)["prose_per_diagram"]
    assert result["status"] == "WARN" and "1. Overview" in result["detail"]


def test_a_diagram_pays_for_its_section() -> None:
    body = ("## 1. Overview\n\n" + "The import writes the order table. " * 70
            + "\n\n```mermaid\nflowchart LR\n```\n\n```mermaid\nsequenceDiagram\n```\n")
    assert readability(body)["prose_per_diagram"]["status"] == "PASS"


def test_tables_code_and_comments_are_not_prose() -> None:
    row = "| a | b | c | d | e | f | g | h | i | j |\n"
    body = ("## 1. Overview\n\n" + row * 40 + "```sql\n" + "SELECT x FROM y\n" * 80
            + "```\n<!-- " + "word " * 400 + "-->\n")
    assert readability(body)["prose_per_diagram"]["status"] == "PASS"


def test_list_items_are_separate_sentences() -> None:
    """A table of contents joined into one sentence read as an 80-word run-on."""
    body = "## Contents\n\n" + "".join(f"{i}. [Section {i} title here](#s{i})\n"
                                         for i in range(1, 30))
    sentences = checker.prose_sentences(body)
    assert len(sentences) == 29 and max(len(s.split()) for s in sentences) == 4


def test_many_long_sentences_warn() -> None:
    long = " ".join(["Word"] * 35) + ". "
    result = readability("## A\n\n" + long * 12 + "\n")["long_sentences"]
    assert result["status"] == "WARN" and "12 of 12" in result["detail"]


def test_a_hedge_warns_and_the_month_of_may_does_not() -> None:
    assert readability("## A\n\nThe screen should reject a blank date.\n")["hedges"]["status"] == "WARN"
    assert readability("## A\n\nThe client confirmed it in May 2025.\n")["hedges"]["status"] == "PASS"


def test_a_word_that_states_importance_warns_and_a_plain_sentence_does_not() -> None:
    assert readability("## A\n\nThe import is a crucial step.\n")["filler_words"]["status"] == "WARN"
    assert readability("## A\n\nThe import deletes the quantities typed the night before.\n")["filler_words"]["status"] == "PASS"


def test_a_dash_that_joins_two_ideas_warns() -> None:
    assert readability("## A\n\nThe import runs twice — the second run deletes edits.\n")["dash_joins"]["status"] == "WARN"
    assert readability("## A\n\nThe import runs twice. The second run deletes edits.\n")["dash_joins"]["status"] == "PASS"


def test_a_hedge_inside_code_is_not_prose() -> None:
    assert readability("## A\n\nThe flag is `may_skip`.\n")["hedges"]["status"] == "PASS"


@pytest.mark.parametrize("suffix", ["VI", "JA"])
def test_readability_is_measured_on_the_en_document_only(suffix: str) -> None:
    results = checker.readability_checks(1, "## A\n\nshould " * 50,
                                         Path(f"X_Phase1_DataUnderstanding_{suffix}.md"))
    # the prose rules are skipped; the structure check also skips, as there is no EN document beside it
    assert [(r["check"], r["status"]) for r in results] == [("readability", "SKIP"), ("translation_parity", "SKIP")]


def test_readability_warnings_do_not_fail_the_run(tmp_path: Path) -> None:
    body = (
        "## Naming Convention\n\nProduction names, never translate. Romaji alias.\n\n"
        "```mermaid\nerDiagram\n```\n\n| OB-01 | something | evidence |\n\n"
        "## 2. Notes\n\n" + "The import should write the order table. " * 70 + "\n"
    )
    write(tmp_path, "X_Phase1_DataUnderstanding.md", body)
    assert run(tmp_path, "--group", "readability") == 0
    assert run(tmp_path, "--group", "content") == 0


def test_render_is_skipped_rather_than_faked_without_mmdc(tmp_path: Path, monkeypatch) -> None:
    import shutil
    monkeypatch.setattr(shutil, "which", lambda name: None)
    path = write(tmp_path, "X_Phase1_DataUnderstanding.md", "```mermaid\nflowchart LR\n```\n")
    assert checker.render_check(path)["status"] == "SKIP"


def _has_mmdc() -> bool:
    import shutil
    return shutil.which("mmdc") is not None


@pytest.mark.skipif(not _has_mmdc(), reason="mermaid-cli not installed")
def test_a_diagram_that_does_not_render_fails_and_is_located(tmp_path: Path) -> None:
    body = ("# X\n\n```mermaid\nflowchart LR\n  A --> B\n```\n\n"
            "```mermaid\nflowchart LR\n  A[x] -->\n```\n")
    result = checker.render_check(write(tmp_path, "X_Phase1_DataUnderstanding.md", body))
    assert result["status"] == "FAIL" and "line 8" in result["detail"], result["detail"]


@pytest.mark.skipif(not _has_mmdc(), reason="mermaid-cli not installed")
def test_a_diagram_that_renders_passes(tmp_path: Path) -> None:
    body = "# X\n\n```mermaid\nflowchart LR\n  受注 --> 出荷\n```\n"
    result = checker.render_check(write(tmp_path, "X_Phase1_DataUnderstanding.md", body))
    assert result["status"] == "PASS", result["detail"]


def test_an_item_cited_in_backticks_is_accounted_for() -> None:
    """An item cited only in backticks was reported as never mentioned."""
    registers = {"identifier_entries": [{"id": "Q6", "namespace": "Q", "phase": 1},
                                        {"id": "UK-D05", "namespace": "UK-", "phase": 1}]}
    results = checker.apparatus_checks(
        3, "Settle `Q6`.\n\n| `UK-D05` | carried | unchanged |\n", registers)
    result = next(r for r in results if r["check"] == "prior_unknowns_accounted")
    assert result["status"] == "PASS", result["detail"]


def test_an_item_inside_a_longer_code_span_or_a_fence_is_not_a_citation() -> None:
    registers = {"identifier_entries": [{"id": "Q6", "namespace": "Q", "phase": 1}]}
    for text in ("Run `SELECT * FROM Q6` first.", "```\n`Q6`\n```\n"):
        results = checker.apparatus_checks(3, text, registers)
        result = next(r for r in results if r["check"] == "prior_unknowns_accounted")
        assert result["status"] == "FAIL", text


# --- translation parity -------------------------------------------------------


def parity(tmp_path: Path, vi_lines: list[str]) -> dict:
    en = (chr(10)).join(["# A99", "", "Audience: person", "", "## One", "", "| ID | Note |", "|---|---|", "| BR-01 | x |", "| BR-02 | y |", "", "Cites A99-P1-CODE-001."])
    outputs = tmp_path / "outputs"
    write(outputs, "A99_Phase1_DataUnderstanding_EN.md", en)
    path = write(outputs, "A99_Phase1_DataUnderstanding_VI.md", (chr(10)).join(vi_lines))
    return checker.translation_parity(path.read_text(encoding="utf-8"), path)


VI_SAME = ["# A99", "", "Audience: person", "", "## Mot", "", "| ID | Ghi chu |", "|---|---|", "| BR-01 | x |", "| BR-02 | y |", "", "Cites A99-P1-CODE-001."]


def test_a_translation_with_the_same_structure_passes(tmp_path: Path) -> None:
    assert parity(tmp_path, VI_SAME)["status"] == "PASS"


def test_a_translation_that_lost_a_row_an_id_or_the_audience_line_warns(tmp_path: Path) -> None:
    lost = [line for line in VI_SAME if "BR-02" not in line and "Audience" not in line]
    result = parity(tmp_path, lost)
    assert result["status"] == "WARN"
    assert "table row" in result["detail"] and "BR-02" in result["detail"] and "Audience" in result["detail"]
