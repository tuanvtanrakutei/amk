"""Architecture decision records: `adr.py new / decide / index / check` (A126).

Each subcommand, the numbering and slug, the pre-fill from a decision-queue item, the rules of
`decide` (only a proposed record; never writes the decision text by itself), supersede, the
index and its `--check`, the findings of `check`, and LF. Everything is invented, in tmp dirs.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE / "modernize" / "scripts" / "adr.py"
sys.path.insert(0, str(SCRIPT.parent))

import adr  # noqa: E402

REGISTRY = """# Screens Registry

## Active Screens

| # | screen | screen_key | status_be | status_fe |
|---|---|---|---|---|
| 1 | `OrderEntry` | `order-entry` | `implemented` | `implemented` |
| 2 | `OrderList` | `order-list` | `implemented` | `implemented` |
"""

QUEUE = {"app_id": "A99", "items": [
    {"id": "Q7", "title": "Which delivery date is the default", "kind": "SCOPE", "party": "decider",
     "bucket": "proceeding", "blocks": [{"id": "F-002", "title": "OrderEntry"}, {"object": "ORDERS"},
                                         {"id": "WF-001", "title": "Place order"}],
     "options": ["today", "next business day"],
     "default": {"id": "AS-01", "title": "today", "if_wrong": "the entry form must recompute totals"},
     "evidence_ids": ["A99-P3-CODE-002", "RD-05"]},
    {"id": "Q8", "title": "A question with nothing else", "kind": "FACT", "party": "Sales office",
     "bucket": "blocking", "blocks": [], "default": None, "evidence_ids": []},
]}
IDENTIFIERS = {"app_id": "A99", "entries": [
    {"id": "Q7", "title": "x"}, {"id": "Q8", "title": "y"}, {"id": "RD-05", "title": "z"},
    {"id": "RD-09", "title": "a risk only the register holds",
     "needs": {"kind": "DISPOSITION", "party": "decider", "blocks": ["F-001"], "default": "mitigation",
               "options": ["fix", "preserve"]}},
    {"id": "F-001", "title": "OrderList"},
]}
EVIDENCE = {"entries": [{"id": "A99-P3-CODE-002"}]}


def run(*args: str | Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8")


@pytest.fixture()
def docs(tmp_path: Path) -> Path:
    d = tmp_path / "docs"
    d.mkdir()
    (d / "Screens_Registry.md").write_text(REGISTRY, encoding="utf-8")
    return d


@pytest.fixture()
def ak(tmp_path: Path) -> Path:
    registers = tmp_path / "ws" / "output" / "registers"
    registers.mkdir(parents=True)
    (registers / "A99_DecisionQueue.json").write_text(json.dumps(QUEUE), encoding="utf-8")
    (registers / "A99_Identifiers.json").write_text(json.dumps(IDENTIFIERS), encoding="utf-8")
    (registers / "A99_Evidence.json").write_text(json.dumps(EVIDENCE), encoding="utf-8")
    return tmp_path / "ws"


def new(docs: Path, title: str, *extra: str | Path) -> Path:
    result = run("new", "--docs", docs, "--title", title, *extra)
    assert result.returncode == 0, result.stderr
    return Path(result.stdout.strip())


def fill(path: Path, **fields: str) -> None:
    """Complete a draft the way its author would: Screens, Evidence, Blocks and the three sections."""
    text = path.read_text(encoding="utf-8")
    for key, value in fields.items():
        lines = [ln for ln in text.split("\n") if ln.startswith(f"- **{key}**")]
        text = text.replace(lines[0], f"- **{key}**: {value}")
    path.write_text(text, encoding="utf-8", newline="\n")


# --- new ------------------------------------------------------------------------------

def test_new_numbers_from_the_highest_and_zero_pads(docs: Path) -> None:
    first = new(docs, "Use one database")
    assert first.name == "ADR-001-use-one-database.md" and first.parent == docs / "decisions"
    (docs / "decisions" / "ADR-009-old.md").write_text("# ADR-009: old\n", encoding="utf-8")
    assert new(docs, "Next one").name.startswith("ADR-010-")


def test_new_is_proposed_with_nothing_decided(docs: Path) -> None:
    text = new(docs, "Use one database").read_text(encoding="utf-8")
    parsed = adr.parse(new(docs, "Another"))
    assert text.startswith("# ADR-001: Use one database\n")
    assert parsed.fields["Status"] == "proposed"
    assert parsed.fields["Decided by"] == "" and parsed.fields["Date"] == ""
    assert "{{" not in text
    assert adr.parse(docs / "decisions" / "ADR-001-use-one-database.md").sections["Decision"].strip() == ""


def test_slug_is_ascii_safe_and_falls_back_to_the_number(docs: Path) -> None:
    assert new(docs, "Caching: Redis / memcached?!").name == "ADR-001-caching-redis-memcached.md"
    assert new(docs, "認証方式の選択").name == "ADR-002-002.md"
    assert new(docs, "x" * 120).name == "ADR-003-" + "x" * 50 + ".md"


def test_new_takes_screens_and_evidence(docs: Path) -> None:
    parsed = adr.parse(new(docs, "t", "--screens", "OrderEntry, OrderList", "--evidence", "RD-05;Q7"))
    assert parsed.list_of("Screens") == ["OrderEntry", "OrderList"]
    assert parsed.list_of("Evidence") == ["RD-05", "Q7"]


def test_new_needs_the_docs_folder_and_a_title(tmp_path: Path) -> None:
    assert run("new", "--docs", tmp_path / "missing", "--title", "t").returncode == 2
    assert run("new", "--docs", tmp_path, "--title", "  ").returncode == 2
    assert run("new", "--docs", tmp_path, "--title", "t", "--from-item", "Q7").returncode == 2   # no --ak


def test_from_item_fills_what_the_queue_holds(docs: Path, ak: Path) -> None:
    path = new(docs, "Default delivery date", "--from-item", "Q7", "--ak", ak)
    parsed = adr.parse(path)
    assert parsed.fields["Status"] == "proposed" and parsed.fields["Decided by"] == ""
    assert parsed.list_of("Screens") == ["OrderEntry"]                   # F- title in the registry; WF- is not a screen
    assert parsed.list_of("Blocks") == ["OrderEntry", "object:ORDERS", "WF-001"]
    assert parsed.list_of("Evidence") == ["Q7", "A99-P3-CODE-002", "RD-05", "AS-01"]
    assert [o.split(" —")[0] for o in parsed.options()] == ["today", "next business day"]
    recommendation, wrong = parsed.recommendation()
    assert "AS-01" in recommendation and wrong == "the entry form must recompute totals"
    assert "Which delivery date is the default" in parsed.context() and "SCOPE" in parsed.context()
    assert parsed.sections["Decision"].strip() == ""                    # never the decision


def test_from_item_leaves_prompts_for_what_the_source_lacks(docs: Path, ak: Path) -> None:
    parsed = adr.parse(new(docs, "A bare question", "--from-item", "Q8", "--ak", ak))
    assert parsed.options() == [] and parsed.recommendation() == ("", "")    # prompts are not content
    assert parsed.list_of("Screens") == [] and parsed.list_of("Blocks") == []
    assert "<option>" in parsed.sections["Options"]


def test_from_item_reads_an_identifier_when_the_queue_has_no_item(docs: Path, ak: Path) -> None:
    parsed = adr.parse(new(docs, "A risk", "--from-item", "RD-09", "--ak", ak))
    assert parsed.list_of("Screens") == ["OrderList"]
    assert [o.split(" —")[0] for o in parsed.options()] == ["fix", "preserve"]
    assert "Mitigation" in parsed.recommendation()[0]


def test_from_item_unknown_id_is_unusable(docs: Path, ak: Path) -> None:
    result = run("new", "--docs", docs, "--title", "t", "--from-item", "Q404", "--ak", ak)
    assert result.returncode == 2 and "Q404" in result.stderr
    assert not (docs / "decisions").exists()


# --- decide ---------------------------------------------------------------------------

def test_decide_records_who_and_when_and_only_the_note_given(docs: Path) -> None:
    path = new(docs, "Pick a queue")
    result = run("decide", "--docs", docs, "--adr", "ADR-001", "--status", "accepted", "--by", "A Person",
                 "--date", "2026-02-03", "--note", "Go with option 1.")
    assert result.returncode == 0, result.stderr
    parsed = adr.parse(path)
    assert (parsed.fields["Status"], parsed.fields["Decided by"], parsed.fields["Date"]) == \
        ("accepted", "A Person", "2026-02-03")
    assert parsed.sections["Decision"].strip() == "Go with option 1."
    assert "## Consequences" in path.read_text(encoding="utf-8")


def test_decide_without_a_note_writes_no_decision_text(docs: Path) -> None:
    path = new(docs, "Pick a queue")
    assert run("decide", "--docs", docs, "--adr", "ADR-001", "--status", "rejected", "--by", "A Person",
               "--date", "2026-02-03").returncode == 0
    assert adr.parse(path).sections["Decision"].strip() == ""


def test_decide_defaults_the_date_to_today(docs: Path) -> None:
    path = new(docs, "Pick a queue")
    run("decide", "--docs", docs, "--adr", "ADR-001", "--status", "accepted", "--by", "A Person")
    assert adr.parse(path).fields["Date"] == __import__("datetime").date.today().isoformat()


def test_decide_refuses_a_record_that_is_already_decided(docs: Path) -> None:
    path = new(docs, "Pick a queue")
    args = ("decide", "--docs", docs, "--adr", "ADR-001", "--by", "A Person", "--date", "2026-02-03")
    assert run(*args, "--status", "accepted").returncode == 0
    before = path.read_text(encoding="utf-8")
    again = run(*args, "--status", "rejected")
    assert again.returncode == 1 and "not proposed" in again.stderr
    assert path.read_text(encoding="utf-8") == before


@pytest.mark.parametrize("extra", [["--date", "2026-13-40"], ["--date", "yesterday"], ["--by", " "]])
def test_decide_validates_its_arguments(docs: Path, extra: list[str]) -> None:
    new(docs, "t")
    base = {"--by": "A Person", "--date": "2026-02-03"}
    base.update(dict(zip(extra[::2], extra[1::2])))
    flat = [x for kv in base.items() for x in kv]
    assert run("decide", "--docs", docs, "--adr", "ADR-001", "--status", "accepted", *flat).returncode == 2
    assert adr.parse(next((docs / "decisions").glob("ADR-001-*"))).fields["Status"] == "proposed"


def test_decide_unknown_adr_is_unusable(docs: Path) -> None:
    new(docs, "t")
    assert run("decide", "--docs", docs, "--adr", "ADR-042", "--status", "accepted", "--by", "A").returncode == 2
    assert run("decide", "--docs", docs, "--adr", "42", "--status", "accepted", "--by", "A").returncode == 2


def test_supersede_names_an_existing_newer_adr(docs: Path) -> None:
    old = new(docs, "Old way")
    args = ("decide", "--docs", docs, "--adr", "ADR-001", "--status", "superseded", "--by", "A Person",
            "--date", "2026-03-01")
    assert run(*args).returncode == 2                                   # no --by-adr
    assert run(*args, "--by-adr", "ADR-002").returncode == 2           # does not exist yet
    assert run(*args, "--by-adr", "ADR-001").returncode == 2           # itself
    new(docs, "New way")
    assert run(*args, "--by-adr", "ADR-002").returncode == 0
    assert adr.parse(old).fields["Status"] == "superseded by ADR-002"
    assert run("decide", "--docs", docs, "--adr", "ADR-002", "--status", "accepted", "--by", "A",
               "--by-adr", "ADR-001").returncode == 2                   # --by-adr only with superseded


# --- index ----------------------------------------------------------------------------

def test_index_lists_every_record(docs: Path) -> None:
    new(docs, "First | with a pipe")
    new(docs, "Second")
    run("decide", "--docs", docs, "--adr", "ADR-002", "--status", "accepted", "--by", "A Person",
        "--date", "2026-02-03")
    assert run("index", "--docs", docs).returncode == 0
    page = (docs / "decisions" / "README.md").read_text(encoding="utf-8")
    assert page.startswith(adr.GENERATED) and "Audience: person" in page
    assert "| [ADR-001](ADR-001-first-with-a-pipe.md) | First \\| with a pipe | proposed |" in page
    assert "| accepted | A Person | 2026-02-03 |" in page and "1 waiting on a person" in page
    assert "README" not in page.split("| ADR |")[1]                      # the index is not a record


def test_index_check_is_stale_until_rewritten(docs: Path) -> None:
    new(docs, "First")
    assert run("index", "--docs", docs, "--check").returncode == 1          # missing
    assert not (docs / "decisions" / "README.md").exists()                  # --check writes nothing
    run("index", "--docs", docs)
    assert run("index", "--docs", docs, "--check").returncode == 0
    run("decide", "--docs", docs, "--adr", "ADR-001", "--status", "accepted", "--by", "A", "--date", "2026-02-03")
    assert run("index", "--docs", docs, "--check").returncode == 1          # stale
    run("index", "--docs", docs)
    assert run("index", "--docs", docs, "--check").returncode == 0


def test_index_is_byte_stable_and_does_not_overwrite_a_hand_file(docs: Path) -> None:
    new(docs, "First")
    run("index", "--docs", docs)
    first = (docs / "decisions" / "README.md").read_bytes()
    run("index", "--docs", docs)
    assert (docs / "decisions" / "README.md").read_bytes() == first
    (docs / "decisions" / "README.md").write_text("my own notes\n", encoding="utf-8")
    assert run("index", "--docs", docs).returncode == 1
    assert (docs / "decisions" / "README.md").read_text(encoding="utf-8") == "my own notes\n"


def test_index_and_check_without_a_decisions_folder_are_unusable(docs: Path) -> None:
    assert run("index", "--docs", docs).returncode == 2
    assert run("check", "--docs", docs).returncode == 2


# --- check ----------------------------------------------------------------------------

def good(docs: Path, title: str = "Good") -> Path:
    path = new(docs, title, "--screens", "OrderEntry", "--evidence", "Q7")
    fill(path, Blocks="none")
    return path


def kinds(docs: Path, *extra: str | Path) -> list[tuple[str, str]]:
    result = run("check", "--docs", docs, "--json", *extra)
    assert result.returncode in (0, 1), result.stderr
    return [(f["adr"], f["kind"]) for f in json.loads(result.stdout)["findings"]]


def test_check_is_clean_for_a_good_record(docs: Path) -> None:
    good(docs)
    assert run("check", "--docs", docs).returncode == 0
    assert kinds(docs) == []


def test_check_a_fresh_draft_has_blank_fields_to_fill(docs: Path) -> None:
    new(docs, "Draft")
    assert {k for _a, k in kinds(docs)} == {"screens", "blocks"}


def test_check_decided_records_name_who_and_when(docs: Path) -> None:
    path = good(docs)
    fill(path, Status="accepted")
    assert ("ADR-001", "decided-by") in kinds(docs) and ("ADR-001", "date") in kinds(docs)
    fill(path, Status="accepted", **{"Decided by": "A Person", "Date": "2026-02-03"})
    assert kinds(docs) == []
    fill(path, Date="2026-02-30")
    assert ("ADR-001", "date") in kinds(docs)


def test_check_a_proposed_record_is_not_decided(docs: Path) -> None:
    fill(good(docs), **{"Decided by": "A Person"})
    assert ("ADR-001", "decided-by") in kinds(docs)


def test_check_status_vocabulary_and_supersede(docs: Path) -> None:
    path = good(docs)
    fill(path, Status="maybe")
    assert ("ADR-001", "status") in kinds(docs)
    fill(path, Status="superseded by ADR-007", **{"Decided by": "A", "Date": "2026-02-03"})
    assert ("ADR-001", "status") in kinds(docs)                              # ADR-007 does not exist
    good(docs, "Newer")
    (docs / "decisions" / "ADR-002-newer.md").rename(docs / "decisions" / "ADR-007-newer.md")
    text = (docs / "decisions" / "ADR-007-newer.md").read_text(encoding="utf-8").replace("ADR-002:", "ADR-007:")
    (docs / "decisions" / "ADR-007-newer.md").write_text(text, encoding="utf-8")
    assert kinds(docs) == []


def test_check_numbers_are_unique_and_match_the_file(docs: Path) -> None:
    good(docs)
    (docs / "decisions" / "ADR-001-duplicate.md").write_text(
        (docs / "decisions" / "ADR-001-good.md").read_text(encoding="utf-8"), encoding="utf-8")
    assert ("ADR-001", "number") in kinds(docs)
    (docs / "decisions" / "ADR-001-duplicate.md").unlink()
    path = docs / "decisions" / "ADR-001-good.md"
    path.write_text(path.read_text(encoding="utf-8").replace("# ADR-001:", "# ADR-002:"), encoding="utf-8")
    assert ("ADR-001", "number") in kinds(docs)


def test_check_missing_header_lines_and_sections(docs: Path) -> None:
    path = good(docs)
    path.write_text(path.read_text(encoding="utf-8").replace("- **Blocks**: none\n", "")
                    .replace("## Consequences\n", ""), encoding="utf-8")
    found = kinds(docs)
    assert ("ADR-001", "header") in found and ("ADR-001", "section") in found


def test_check_screens_are_registry_values_or_all(docs: Path) -> None:
    path = good(docs)
    fill(path, Screens="all")
    assert kinds(docs) == []
    fill(path, Screens="OrderEntry, NoSuchScreen")
    assert ("ADR-001", "screens") in kinds(docs)


def test_registry_screens_keeps_the_active_rows_when_a_heading_and_another_table_follow(docs: Path) -> None:
    (docs / "Screens_Registry.md").write_text(REGISTRY + """
## Future Scope

| # | screen | screen_key | status_be | status_fe |
|---|---|---|---|---|
| 3 | `Planned` | `planned` | `not started` | `not started` |
""", encoding="utf-8", newline="\n")
    assert adr.registry_screens(docs) == {"OrderEntry", "OrderList"}
    # The `screen_key` column read as None once a heading followed the table.
    assert adr.registry_screens(docs, "screen_key") == {"order-entry", "order-list"}


def test_check_evidence_resolves_only_when_ak_is_given(docs: Path, ak: Path) -> None:
    path = good(docs)
    fill(path, Evidence="Q7, RD-05, A99-P3-CODE-002")
    assert kinds(docs, "--ak", ak) == []
    fill(path, Evidence="Q7, Q404")
    assert kinds(docs) == []
    found = json.loads(run("check", "--docs", docs, "--json", "--ak", ak).stdout)["findings"]
    assert [f["kind"] for f in found] == ["evidence"] and "Q404" in found[0]["message"]
    assert run("check", "--docs", docs, "--ak", docs / "decisions").returncode == 2   # no registers there


def test_check_text_output_and_exit_codes(docs: Path) -> None:
    new(docs, "Draft")
    result = run("check", "--docs", docs)
    assert result.returncode == 1 and "ADR-001 screens" in result.stdout and "finding(s)" in result.stdout


# --- files ----------------------------------------------------------------------------

def test_everything_written_is_lf(docs: Path, ak: Path) -> None:
    path = new(docs, "Default delivery date", "--from-item", "Q7", "--ak", ak)
    run("decide", "--docs", docs, "--adr", "ADR-001", "--status", "accepted", "--by", "A Person",
        "--note", "Line one\nLine two")
    run("index", "--docs", docs)
    for file in (path, docs / "decisions" / "README.md"):
        assert b"\r" not in file.read_bytes(), file.name


def test_a_crlf_record_is_read_and_rewritten_as_lf(docs: Path) -> None:
    path = new(docs, "t")
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert run("decide", "--docs", docs, "--adr", "ADR-001", "--status", "accepted", "--by", "A",
               "--date", "2026-02-03").returncode == 0
    assert b"\r" not in path.read_bytes() and adr.parse(path).fields["Status"] == "accepted"


# --- the decisions register (A138) -------------------------------------------------------

def record(docs: Path, ident: str, *extra: str | Path) -> subprocess.CompletedProcess:
    base = ["record", "--docs", docs, "--id", ident, "--question", f"Question of {ident}?",
            "--answer", f"Answer of {ident}", "--kind", "default", "--screens", "order-entry"]
    return run(*base, *extra)


def register(docs: Path) -> dict:
    return json.loads((docs / "decisions" / "register.json").read_text(encoding="utf-8"))


def answer(docs: Path, ident: str, *extra: str | Path) -> subprocess.CompletedProcess:
    return run("answer", "--docs", docs, "--id", ident, "--by", "Pat Owner", "--date", "2026-03-04", *extra)


def test_record_adds_a_default_entry_with_a_stable_key_order(docs: Path) -> None:
    result = record(docs, "D-001", "--evidence", "P-1,docs/x.md", "--rests-on", "Q7,E-2", "--if-wrong", "recompute",
                    "--cost", "stages 3a, 4a")
    assert result.returncode == 0, result.stderr
    data = register(docs)
    assert data["version"] == 1
    entry = data["decisions"][0]
    assert list(entry) == list(adr.ENTRY_KEYS)
    assert entry["state"] == "default" and entry["kind"] == "default"
    assert entry["screens"] == ["order-entry"] and entry["evidence"] == ["P-1", "docs/x.md"]
    assert entry["rests_on"] == ["Q7", "E-2"] and entry["adr"] is None
    assert entry["decided_by"] is None and entry["date"] is None and entry["note"] is None
    assert entry["if_wrong"] == "recompute" and entry["cost_to_change"] == "stages 3a, 4a"


def test_record_proposed_and_non_ascii_text_are_kept_as_written(docs: Path) -> None:
    assert record(docs, "D-002", "--state", "proposed", "--answer", "Giao hang sau 2 ngay").returncode == 0
    raw = (docs / "decisions" / "register.json").read_bytes()
    assert b"\r" not in raw and raw.endswith(b"\n") and "Giao hang".encode() in raw
    assert register(docs)["decisions"][0]["state"] == "proposed"


def test_record_refuses_a_duplicate_id_and_changes_nothing(docs: Path) -> None:
    assert record(docs, "D-001").returncode == 0
    before = (docs / "decisions" / "register.json").read_bytes()
    again = record(docs, "D-001", "--answer", "something else")
    assert again.returncode == 1 and "already" in again.stderr
    assert (docs / "decisions" / "register.json").read_bytes() == before


def test_record_refuses_bad_input(docs: Path) -> None:
    assert record(docs, "D-001", "--kind", "bogus").returncode == 2  # argparse vocabulary
    assert record(docs, "D-001", "--state", "accepted").returncode == 2  # never answered by `record`
    assert run("record", "--docs", docs, "--id", "D-1", "--question", " ", "--answer", "a", "--kind", "design",
               "--screens", "all").returncode == 2
    assert record(docs, "D-003", "--adr", "ADR-009").returncode == 2  # no such ADR file


def test_record_links_an_existing_adr(docs: Path) -> None:
    new(docs, "Long form")
    assert record(docs, "D-004", "--adr", "adr-001").returncode == 0
    assert register(docs)["decisions"][0]["adr"] == "ADR-001"


def test_answer_accept(docs: Path) -> None:
    record(docs, "D-001")
    result = answer(docs, "D-001", "--accept", "--note", "Fine by me")
    assert result.returncode == 0, result.stderr
    entry = register(docs)["decisions"][0]
    assert entry["state"] == "accepted" and entry["answer"] == "Answer of D-001"
    assert entry["decided_by"] == "Pat Owner" and entry["date"] == "2026-03-04" and entry["note"] == "Fine by me"


def test_answer_change_keeps_the_old_answer_in_the_note(docs: Path) -> None:
    record(docs, "D-001", "--state", "proposed")
    assert answer(docs, "D-001", "--change", "Next business day", "--note", "Not today").returncode == 0
    entry = register(docs)["decisions"][0]
    assert entry["state"] == "changed" and entry["answer"] == "Next business day"
    assert entry["note"] == "Not today Was: Answer of D-001"
    assert entry["decided_by"] == "Pat Owner" and entry["date"] == "2026-03-04"


def test_answer_change_without_a_note_still_keeps_the_old_answer(docs: Path) -> None:
    record(docs, "D-001")
    assert answer(docs, "D-001", "--change", "Other").returncode == 0
    assert register(docs)["decisions"][0]["note"] == "Was: Answer of D-001"


def test_answer_refuses_an_answered_entry_and_changes_nothing(docs: Path) -> None:
    record(docs, "D-001")
    answer(docs, "D-001", "--accept")
    before = (docs / "decisions" / "register.json").read_bytes()
    result = answer(docs, "D-001", "--change", "Later thought")
    assert result.returncode == 1 and "not default or proposed" in result.stderr
    assert (docs / "decisions" / "register.json").read_bytes() == before


def test_answer_unusable_inputs(docs: Path) -> None:
    record(docs, "D-001")
    assert answer(docs, "D-404", "--accept").returncode == 2
    assert run("answer", "--docs", docs, "--id", "D-001", "--by", "X", "--accept", "--date", "2026-13-40").returncode == 2
    assert run("answer", "--docs", docs, "--id", "D-001", "--by", " ", "--accept").returncode == 2
    assert run("answer", "--docs", docs, "--id", "D-001", "--by", "X").returncode == 2  # neither flag
    assert run("answer", "--docs", docs, "--id", "D-001", "--by", "X", "--accept", "--change", "y").returncode == 2


def populate(docs: Path) -> None:
    record(docs, "D-001", "--screens", "all")
    record(docs, "D-002", "--state", "proposed", "--kind", "design")
    record(docs, "D-003", "--kind", "difference", "--screens", "order-list")
    record(docs, "D-004", "--kind", "deviation")
    answer(docs, "D-003", "--accept")
    answer(docs, "D-004", "--change", "Other", "--note", "Pipe | here")


def test_index_renders_the_register_with_waiting_entries_first(docs: Path) -> None:
    populate(docs)
    assert run("index", "--docs", docs).returncode == 0
    text = (docs / "decisions" / "README.md").read_text(encoding="utf-8")
    assert "## Decisions register" in text and "4 decision(s), 2 waiting on a person" in text
    order = [text.index(f"### {s} (") for s in ("proposed", "default", "changed", "accepted")]
    assert order == sorted(order)
    assert text.index("D-002") < text.index("D-001") < text.index("D-004") < text.index("D-003")
    assert "Pipe " + chr(92) + "| here" in text
    assert "No architecture decision record is written yet." in text


def test_index_shows_the_register_beside_the_adr_table(docs: Path) -> None:
    new(docs, "Long form")
    record(docs, "D-001", "--adr", "ADR-001")
    run("index", "--docs", docs)
    text = (docs / "decisions" / "README.md").read_text(encoding="utf-8")
    assert "| [ADR-001](ADR-001-long-form.md)" in text
    assert text.index("| ADR | Title") < text.index("## Decisions register")
    assert "[ADR-001](ADR-001-long-form.md)" in text.split("## Decisions register")[1]


def test_index_check_notices_a_register_change(docs: Path) -> None:
    populate(docs)
    run("index", "--docs", docs)
    assert run("index", "--docs", docs, "--check").returncode == 0
    answer(docs, "D-001", "--accept")
    stale = run("index", "--docs", docs, "--check")
    assert stale.returncode == 1 and "stale" in stale.stdout
    run("index", "--docs", docs)
    assert run("index", "--docs", docs, "--check").returncode == 0


def test_index_of_a_register_only_folder_has_no_empty_message(docs: Path) -> None:
    record(docs, "D-001")
    run("index", "--docs", docs)
    assert "No architecture decision is recorded yet." not in (docs / "decisions" / "README.md").read_text(encoding="utf-8")


def test_check_a_clean_register(docs: Path) -> None:
    populate(docs)
    result = run("check", "--docs", docs)
    assert result.returncode == 0, result.stdout
    assert "4 register entries" in result.stdout


def write_register(docs: Path, *entries: dict) -> None:
    (docs / "decisions").mkdir(exist_ok=True)
    (docs / "decisions" / "register.json").write_text(json.dumps({"version": 1, "decisions": list(entries)}),
                                                      encoding="utf-8")


def entry(**over: object) -> dict:
    base = {k: None for k in adr.ENTRY_KEYS}
    base.update({"id": "D-001", "question": "Q?", "answer": "A", "state": "default", "kind": "default",
                 "screens": ["order-entry"], "evidence": [], "rests_on": []})
    base.update(over)
    return base


def register_kinds(docs: Path, *entries: dict) -> list[str]:
    write_register(docs, *entries)
    result = run("check", "--docs", docs, "--json")
    return [f["kind"] for f in json.loads(result.stdout)["findings"]]


def test_check_register_clean_entry_and_exit_codes(docs: Path) -> None:
    assert register_kinds(docs, entry()) == []
    write_register(docs, entry(state="bogus"))
    assert run("check", "--docs", docs).returncode == 1


def test_check_register_schema_and_vocabulary(docs: Path) -> None:
    assert register_kinds(docs, entry(state="bogus")) == ["state"]
    assert register_kinds(docs, entry(kind="bogus")) == ["kind"]
    gone = entry()
    del gone["if_wrong"]
    assert register_kinds(docs, gone) == ["schema"]
    assert register_kinds(docs, dict(entry(), extra="x")) == ["schema"]
    assert register_kinds(docs, entry(question=" ")) == ["schema"]
    assert register_kinds(docs, entry(evidence="not-a-list")) == ["schema"]
    assert register_kinds(docs, entry(note=5)) == ["schema"]


def test_check_register_ids_are_unique(docs: Path) -> None:
    assert register_kinds(docs, entry(), entry()) == ["id"]
    assert register_kinds(docs, entry(id="")) == ["id"]


def test_check_register_who_and_when(docs: Path) -> None:
    assert register_kinds(docs, entry(state="accepted")) == ["decided-by", "date"]
    assert register_kinds(docs, entry(state="changed", decided_by="Pat")) == ["date"]
    assert register_kinds(docs, entry(state="accepted", decided_by="Pat", date="2026-01-02")) == []
    assert register_kinds(docs, entry(state="default", decided_by="Pat")) == ["decided-by"]
    assert register_kinds(docs, entry(state="proposed", date="2026-01-02")) == ["decided-by"]
    assert register_kinds(docs, entry(state="accepted", decided_by="Pat", date="2026-02-30")) == ["date"]


def test_check_register_adr_must_exist(docs: Path) -> None:
    assert register_kinds(docs, entry(adr="ADR-001")) == ["adr"]
    good(docs, "Long form")
    assert register_kinds(docs, entry(adr="ADR-001")) == []


def test_check_register_screens_are_registry_keys_or_all(docs: Path) -> None:
    assert register_kinds(docs, entry(screens=["all"])) == []
    assert register_kinds(docs, entry(screens=["order-entry", "order-list"])) == []
    assert register_kinds(docs, entry(screens=["OrderEntry"])) == ["screens"]  # a name, not a key
    assert register_kinds(docs, entry(screens=["no-such"])) == ["screens"]
    assert register_kinds(docs, entry(screens=[])) == ["screens"]


def test_check_register_screens_skip_without_a_registry(docs: Path) -> None:
    (docs / "Screens_Registry.md").unlink()
    assert register_kinds(docs, entry(screens=["anything"])) == []


def test_check_register_that_is_not_the_expected_object(docs: Path) -> None:
    (docs / "decisions").mkdir()
    (docs / "decisions" / "register.json").write_text("[1, 2]", encoding="utf-8")
    result = run("check", "--docs", docs, "--json")
    assert result.returncode == 1
    assert [f["kind"] for f in json.loads(result.stdout)["findings"]] == ["register"]
    assert run("index", "--docs", docs).returncode == 2


def test_register_for_screen_includes_all(docs: Path) -> None:
    write_register(docs, entry(id="D-1", screens=["order-entry"]), entry(id="D-2", screens=["order-list"]),
                   entry(id="D-3", screens=["all"]), entry(id="D-4", screens=["order-list", "order-entry"]))
    assert [e["id"] for e in adr.register_for_screen(docs, "order-entry")] == ["D-1", "D-3", "D-4"]
    assert [e["id"] for e in adr.register_for_screen(docs, "order-list")] == ["D-2", "D-3", "D-4"]
    assert [e["id"] for e in adr.register_for_screen(docs, "elsewhere")] == ["D-3"]
    assert [e["id"] for e in adr.load_register(docs)] == ["D-1", "D-2", "D-3", "D-4"]


def test_load_register_without_a_file_is_empty(docs: Path) -> None:
    assert adr.load_register(docs) == [] and adr.register_for_screen(docs, "order-entry") == []
    (docs / "decisions").mkdir()
    (docs / "decisions" / "register.json").write_text("{bad", encoding="utf-8")
    with pytest.raises(adr.CannotRun):
        adr.load_register(docs)


def test_register_is_written_lf_with_two_space_indent(docs: Path) -> None:
    populate(docs)
    raw = (docs / "decisions" / "register.json").read_bytes()
    assert b"\r" not in raw and raw.startswith(b'{\n  "version": 1,\n  "decisions": [')
