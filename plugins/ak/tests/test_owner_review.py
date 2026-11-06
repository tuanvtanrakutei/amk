"""owner_review.py: the owner's one page per screen, written from the sources and answered in place (A137).

The failures it exists to prevent: a sign-off answered without the page being read, an answer recorded
against a page the sources no longer describe, a decision restated instead of cited, and a question asked
before the owner knows what the screen is for.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPTS = PACKAGE / "modernize" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import adr  # noqa: E402
import owner_review as orv  # noqa: E402

SCREEN, KEY = "Order Inquiry", "order-inquiry"
REGISTRY = """# Screens Registry

## Active Screens

| # | screen | screen_key | url_segment | module | module_prefix | fe_route | status_be | status_fe |
|---|---|---|---|---|---|---|---|---|
| 1 | `%s` | `%s` | `order-inquiry` | `order` | `order/` | `/order-inquiry` | `verified` | `verified` |
""" % (SCREEN, KEY)
PHASE4 = """# Phase 4

### WF-001 — Import the batch

- **Actor and business objective:** load the day's orders.

| Step | User action | Screen | Processing |
|---:|---|---|---|
| 1 | Import | F-001 | Read files |

### WF-003 — Check the batch

- **Actor and business objective:** read the batch per product.

| Step | User action | Screen | Processing |
|---:|---|---|---|
| 1 | Open an inquiry | F-002, F-012 | Read the batch |

### WF-004 — Unrelated

| Step | User action | Screen | Processing |
|---:|---|---|---|
| 1 | Other | F-0021 | x |
"""


def project(tmp_path: Path) -> tuple[Path, Path]:
    repo = tmp_path / "repo"
    docs = repo / "docs"
    (docs / "screens" / KEY / "evidence").mkdir(parents=True)
    (docs / "Screens_Registry.md").write_text(REGISTRY, encoding="utf-8")
    shots = repo / "frontend" / "e2e" / "snaps"
    shots.mkdir(parents=True)
    (shots / "loaded.png").write_bytes(b"png")
    (docs / "screens" / KEY / "evidence" / "ui-states.json").write_text(json.dumps(
        [{"screen": SCREEN, "round": 1, "states": {"loaded": "0" * 64}, "files": {"loaded": "loaded.png"},
          "shots": "frontend/e2e/snaps", "against": "HEAD"}]), encoding="utf-8")
    ak = tmp_path / "ws"
    (ak / "output" / "registers").mkdir(parents=True)
    (ak / "manifest.yaml").write_text("app:\n  id: X99\n", encoding="utf-8")
    (ak / "output" / "X99_Phase2_ScreenAnalysis_EN.md").write_text("# p2\n", encoding="utf-8")
    (ak / "output" / "X99_Phase4_WorkflowReconstruction_EN.md").write_text(PHASE4, encoding="utf-8")
    (ak / "output" / "registers" / "X99_Identifiers.json").write_text(json.dumps({"entries": [
        {"id": "F-002", "title": "Other Screen"}, {"id": "F-012", "title": SCREEN}]}), encoding="utf-8")
    return docs, ak


def record(docs: Path, ident: str, kind: str = "default") -> None:
    assert adr.main(["record", "--docs", str(docs), "--id", ident, "--question", f"{ident}?", "--answer", "as legacy",
                     "--kind", kind, "--screens", KEY, "--if-wrong", "rows reorder", "--cost", "3b, 4b"]) == 0


def write(docs: Path, ak: Path, *extra: str) -> int:
    return orv.main(["write", "--docs", str(docs), "--screen", SCREEN, "--ak", str(ak), "--repo", str(docs.parent), *extra])


def page_of(docs: Path) -> Path:
    return docs / "screens" / KEY / "owner-review.md"


def answer(docs: Path, **values: str) -> None:
    page = page_of(docs)
    text = page.read_text(encoding="utf-8")
    for ident, value in values.items():
        text = text.replace(f"\n{ident}:\n", f"\n{ident}: {value}\n")
    page.write_text(text, encoding="utf-8")


def test_the_page_opens_with_the_workflows_that_name_the_screen(tmp_path):
    docs, ak = project(tmp_path)

    assert write(docs, ak) == 0
    text = page_of(docs).read_text(encoding="utf-8")
    assert text.index("## 0. What the screen does") < text.index("## 1. Recommendation")
    assert "WF-003" in text and "read the batch per product" in text
    assert "WF-001" not in text and "WF-004" not in text  # F-0021 is not F-002 or F-012
    assert "![loaded](../../../frontend/e2e/snaps/loaded.png)" in text


def test_a_screen_no_workflow_names_says_so(tmp_path):
    docs, ak = project(tmp_path)
    (ak / "output" / "X99_Phase4_WorkflowReconstruction_EN.md").write_text("# Phase 4\n", encoding="utf-8")

    write(docs, ak)
    assert "Not stated: Phase 4 names no workflow for F-012" in page_of(docs).read_text(encoding="utf-8")


def test_decisions_are_cited_from_the_register_and_waiting_ones_get_an_answer_line(tmp_path):
    docs, ak = project(tmp_path)
    record(docs, "D-ORDER")
    record(docs, "D-ROWS", kind="difference")

    write(docs, ak)
    text = page_of(docs).read_text(encoding="utf-8")
    assert "| D-ORDER | D-ORDER? | as legacy | default | rows reorder | 3b, 4b |" in text
    section4 = text.split("## 4. Differences from the legacy", 1)[1].split("## 5.", 1)[0]
    assert "D-ROWS" in section4 and "D-ORDER" not in section4
    block = text.split(orv.ANSWERS_OPEN, 1)[1]
    assert "\nD-ORDER:\n" in block and "\nD-ROWS:\n" in block and "\nFINAL:\n" in block


def test_answers_survive_a_rewrite(tmp_path):
    docs, ak = project(tmp_path)
    record(docs, "D-ORDER")
    write(docs, ak)
    answer(docs, **{"D-ORDER": "ok"})

    write(docs, ak)
    assert "\nD-ORDER: ok\n" in page_of(docs).read_text(encoding="utf-8")


def test_reading_back_records_every_answer_where_it_lives(tmp_path):
    docs, ak = project(tmp_path)
    record(docs, "D-ORDER")
    record(docs, "D-ROWS", kind="difference")
    (docs / "errata.json").write_text(json.dumps({"errata": [
        {"id": "ERR-1", "screens": [KEY], "extraction_id": "D-SORT", "believed": "sorted", "measured": "unsorted",
         "evidence": ["evidence/order.json"], "state": "proposed"}]}), encoding="utf-8")
    write(docs, ak)
    answer(docs, **{"D-ORDER": "ok", "D-ROWS": "change: sort by code", "ERR-1": "agree", "FINAL": "accept"})

    assert orv.main(["read", "--docs", str(docs), "--screen", SCREEN, "--by", "Pat Owner", "--date", "2026-11-02"]) == 0
    entries = {e["id"]: e for e in adr.load_register(docs)}
    assert entries["D-ORDER"]["state"] == "accepted" and entries["D-ORDER"]["decided_by"] == "Pat Owner"
    assert entries["D-ROWS"]["state"] == "changed" and entries["D-ROWS"]["answer"] == "sort by code"
    errata = json.loads((docs / "errata.json").read_text(encoding="utf-8"))["errata"][0]
    assert errata["state"] == "accepted" and errata["date"] == "2026-11-02"
    rec = json.loads((docs / "screens" / KEY / "owner-review.json").read_text(encoding="utf-8"))
    assert rec["final"] == "accept" and rec["by"] == "Pat Owner"


def test_an_answer_to_a_page_that_changed_is_refused(tmp_path):
    docs, ak = project(tmp_path)
    write(docs, ak)
    page = page_of(docs)
    page.write_text(page.read_text(encoding="utf-8").replace("## 3. The look", "## 3. The look (edited)"), encoding="utf-8")
    answer(docs, FINAL="accept")

    assert orv.main(["read", "--docs", str(docs), "--screen", SCREEN, "--by", "Pat Owner"]) == 1
    assert "final" not in json.loads((docs / "screens" / KEY / "owner-review.json").read_text(encoding="utf-8"))


def test_no_final_answer_is_not_an_acceptance(tmp_path):
    docs, ak = project(tmp_path)
    write(docs, ak)

    assert orv.main(["read", "--docs", str(docs), "--screen", SCREEN, "--by", "Pat Owner"]) == 1


def test_a_page_whose_answer_was_read_is_not_rewritten_without_force(tmp_path):
    docs, ak = project(tmp_path)
    write(docs, ak)
    answer(docs, FINAL="accept")
    orv.main(["read", "--docs", str(docs), "--screen", SCREEN, "--by", "Pat Owner"])

    assert write(docs, ak) == 1
    assert write(docs, ak, "--force") == 0


def test_check_says_current_then_stale(tmp_path):
    docs, ak = project(tmp_path)
    check = ["check", "--docs", str(docs), "--screen", SCREEN, "--ak", str(ak), "--repo", str(docs.parent)]
    assert orv.main(check) == 1  # missing
    write(docs, ak)
    assert orv.main(check) == 0
    record(docs, "D-NEW")
    assert orv.main(check) == 1


def test_a_screen_in_the_stage_layout_gets_its_page_there(tmp_path):
    docs, ak = project(tmp_path)
    old = docs / "Screen_plans"
    old.mkdir()
    (old / f"{SCREEN}.md").write_text("# plan\n", encoding="utf-8")
    import shutil
    shutil.rmtree(docs / "screens")

    assert write(docs, ak) == 0
    assert (docs / "Final_Acceptance" / f"{SCREEN}.md").is_file()
    assert (docs / "Final_Acceptance" / f"{SCREEN}.review.json").is_file()


def proposing_cases(docs: Path) -> Path:
    """A parity case file of the screen's evidence folder: two cases propose D-ROWS, one proposes another, one is plain."""
    evidence = docs / "screens" / KEY / "evidence"
    path = evidence / "parity" / "cases.json"
    path.parent.mkdir()
    cases = [{"id": "P01", "legacy": "a.old", "new": "a.new", "proposedDifference": "D-ROWS"},
             {"id": "P02", "legacy": "b.old", "new": "b.new", "proposedDifference": "D-ROWS"},
             {"id": "P03", "legacy": "c.old", "new": "c.new", "proposedDifference": "D-OTHER"},
             {"id": "P04", "legacy": "d.old", "new": "d.new"}]
    path.write_text(json.dumps({"cases": cases}, indent=2) + "\n", encoding="utf-8", newline="\n")
    # the parity result repeats the proposal, and is not a case file
    (evidence / "parity.json").write_text(json.dumps({"verdict": "PARITY PENDING", "cases": [
        {"id": "P01", "state": "differs-proposed", "proposedDifference": "D-ROWS"}]}), encoding="utf-8")
    return path


def read_back(docs: Path, capsys) -> str:
    assert orv.main(["read", "--docs", str(docs), "--screen", SCREEN, "--by", "Pat Owner", "--date", "2026-11-02"]) == 0
    return capsys.readouterr().out


def test_accepting_a_difference_sets_approved_difference_on_the_cases_that_proposed_it(tmp_path, capsys):
    docs, ak = project(tmp_path)
    record(docs, "D-ROWS", kind="difference")
    cases = proposing_cases(docs)
    write(docs, ak)
    answer(docs, **{"D-ROWS": "ok", "FINAL": "accept"})
    capsys.readouterr()

    out = read_back(docs, capsys)
    text = cases.read_text(encoding="utf-8")
    by_id = {c["id"]: c for c in json.loads(text)["cases"]}
    assert by_id["P01"]["approvedDifference"] == "D-ROWS: accepted by Pat Owner, 2026-11-02"
    assert by_id["P02"]["approvedDifference"] == by_id["P01"]["approvedDifference"]
    assert "approvedDifference" not in by_id["P03"] and "approvedDifference" not in by_id["P04"]
    assert by_id["P03"]["proposedDifference"] == "D-OTHER"
    assert text.endswith("}\n") and '\n  "cases": [' in text and "\r" not in text   # 2-space JSON, LF
    assert str(cases) in out and "run parity and G4 again" in out
    assert "approvedDifference" not in (docs / "screens" / KEY / "evidence" / "parity.json").read_text(encoding="utf-8")


def test_changing_a_difference_leaves_the_cases_and_says_the_code_must_change(tmp_path, capsys):
    docs, ak = project(tmp_path)
    record(docs, "D-ROWS", kind="difference")
    cases = proposing_cases(docs)
    before = cases.read_bytes()
    write(docs, ak)
    answer(docs, **{"D-ROWS": "change: sort by code", "FINAL": "accept"})
    capsys.readouterr()

    out = read_back(docs, capsys)
    assert cases.read_bytes() == before
    assert "the code must change" in out and "approvedDifference" not in out.replace("approvedDifference set", "")


def test_a_decision_that_is_not_a_difference_touches_no_case_file(tmp_path, capsys):
    docs, ak = project(tmp_path)
    record(docs, "D-ROWS")      # kind default
    cases = proposing_cases(docs)
    before = cases.read_bytes()
    write(docs, ak)
    answer(docs, **{"D-ROWS": "ok", "FINAL": "accept"})
    capsys.readouterr()

    read_back(docs, capsys)
    assert cases.read_bytes() == before


def test_the_command_line_runs(tmp_path):
    docs, ak = project(tmp_path)
    done = subprocess.run([sys.executable, str(SCRIPTS / "owner_review.py"), "write", "--docs", str(docs), "--screen", SCREEN,
                           "--ak", str(ak), "--repo", str(docs.parent)], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr


def test_a_forced_page_is_a_new_round_with_final_blank(tmp_path):
    """Prefilled with the answer read back, the owner edited the word and kept the old text (A142, gap 18)."""
    docs, ak = project(tmp_path)
    write(docs, ak)
    answer(docs, FINAL="changes: drop the unit column")
    assert orv.main(["read", "--docs", str(docs), "--screen", SCREEN, "--by", "Pat Owner", "--date", "2026-11-04"]) == 0

    assert write(docs, ak, "--force") == 0
    block = page_of(docs).read_text(encoding="utf-8").split(orv.ANSWERS_OPEN, 1)[1]
    assert "\nFINAL:\n" in block and "drop the unit column" not in block
    rec = json.loads((docs / "screens" / KEY / "owner-review.json").read_text(encoding="utf-8"))
    assert "final" not in rec
    assert rec["rounds"] == [{"final": "changes: drop the unit column", "by": "Pat Owner", "date": "2026-11-04", "answered": []}]

    answer(docs, FINAL="accept")
    assert orv.main(["read", "--docs", str(docs), "--screen", SCREEN, "--by", "Pat Owner"]) == 0


def test_check_is_current_after_the_acceptance_block_is_written_into_the_page(tmp_path):
    """screen_record.py --only accept puts its block into the page; check rebuilt it without (A142, gap 19)."""
    import screen_record as sr  # noqa: PLC0415
    docs, ak = project(tmp_path)
    check = ["check", "--docs", str(docs), "--screen", SCREEN, "--ak", str(ak), "--repo", str(docs.parent)]
    write(docs, ak)
    answer(docs, FINAL="accept")
    page = page_of(docs)
    text, _ = sr.apply(page.read_text(encoding="utf-8"), {"acceptance": ["- **Review**: approved"]}, set(), str(page))
    page.write_text(text, encoding="utf-8")
    assert "ak:facts acceptance" in page.read_text(encoding="utf-8")

    assert orv.main(check) == 0


def test_legacy_pictures_are_linked_from_the_assets_folder_so_check_agrees(tmp_path):
    """write --legacy linked the input path and check linked the copy, so the page was always stale (gap 19)."""
    docs, ak = project(tmp_path)
    shot = tmp_path / "input" / "legacy-form.png"
    shot.parent.mkdir()
    shot.write_bytes(b"png")
    check = ["check", "--docs", str(docs), "--screen", SCREEN, "--ak", str(ak), "--repo", str(docs.parent)]

    assert write(docs, ak, "--legacy", str(shot)) == 0
    text = page_of(docs).read_text(encoding="utf-8")
    assert "![legacy](assets/legacy-form.png)" in text and "input/" not in text
    assert orv.main(check) == 0


def test_a_legacy_picture_mapped_to_a_state_sits_beside_it_and_check_agrees(tmp_path):
    docs, ak = project(tmp_path)
    shot = tmp_path / "input" / "legacy-form.png"
    shot.parent.mkdir()
    shot.write_bytes(b"png")
    other = tmp_path / "input" / "legacy-other.png"
    other.write_bytes(b"png")
    check = ["check", "--docs", str(docs), "--screen", SCREEN, "--ak", str(ak), "--repo", str(docs.parent)]

    assert write(docs, ak, "--legacy", f"loaded={shot}", str(other)) == 0
    text = page_of(docs).read_text(encoding="utf-8")
    assert "| State | Legacy | New |" in text
    assert "| loaded | ![legacy](assets/legacy-form.png) | ![loaded](" in text
    assert "- **Legacy, legacy-other**" in text and "legacy-form" not in text.split("| State | Legacy | New |")[0]
    assert orv.main(check) == 0


def test_a_superseded_decision_is_left_off_the_page(tmp_path):
    """D-1 stayed accepted beside D-9, which replaced it, and the page showed both (A142, gap 7)."""
    docs, ak = project(tmp_path)
    record(docs, "D-1")
    record(docs, "D-9")
    assert adr.main(["supersede", "--docs", str(docs), "--id", "D-1", "--by-id", "D-9", "--by", "Pat Owner",
                     "--date", "2026-11-05"]) == 0
    entry = next(e for e in adr.load_register(docs) if e["id"] == "D-1")
    assert entry["state"] == "superseded" and entry["superseded_by"] == "D-9" and "Was default" in entry["note"]
    assert adr.check_register(docs) == []

    write(docs, ak)
    text = page_of(docs).read_text(encoding="utf-8")
    assert "| D-9 |" in text and "D-1 " not in text and "\nD-1:" not in text


def test_supersede_needs_a_recorded_later_entry_and_check_catches_a_dangling_one(tmp_path):
    docs, _ = project(tmp_path)
    record(docs, "D-1")
    assert adr.main(["supersede", "--docs", str(docs), "--id", "D-1", "--by-id", "D-9", "--by", "P"]) == 2
    data = json.loads((docs / "decisions" / "register.json").read_text(encoding="utf-8"))
    data["decisions"][0].update({"state": "superseded", "superseded_by": "D-404", "decided_by": "P", "date": "2026-11-05"})
    (docs / "decisions" / "register.json").write_text(json.dumps(data), encoding="utf-8")
    assert [f["kind"] for f in adr.check_register(docs)] == ["superseded-by"]


def test_cites_lists_every_line_of_the_screen_folder_that_names_the_id(tmp_path, capsys):
    """The parent edited section 4 for a changed decision; the review found it in 5, 6 and 7 (gap 20)."""
    docs, _ = project(tmp_path)
    record(docs, "D-2")
    folder = docs / "screens" / KEY
    (folder / "contract.md").write_text("# c\n\n## 4\nWidths per D-2.\n## 5\nD-20 is another.\n## 6\nUnit column (D-2).\n",
                                        encoding="utf-8")
    (folder / "tests.md").write_text("| T-1 | width | D-2 |\n", encoding="utf-8")
    (folder / "evidence" / "notes.json").write_text('{"x": "D-2"}', encoding="utf-8")

    found = [(p.name, n) for p, n, _ in adr.cites(docs, "D-2")]
    assert found == [("contract.md", 4), ("contract.md", 8), ("tests.md", 1)]
    assert adr.main(["cites", "--docs", str(docs), "--id", "D-2"]) == 0
    assert f"screens/{KEY}/contract.md:8: Unit column (D-2)." in capsys.readouterr().out


def test_reading_a_changed_decision_prints_the_lines_that_restate_it(tmp_path, capsys):
    docs, ak = project(tmp_path)
    record(docs, "D-2")
    (docs / "screens" / KEY / "contract.md").write_text("## 5\nThe unit column stays (D-2).\n", encoding="utf-8")
    write(docs, ak)
    answer(docs, **{"D-2": "change: drop the unit column", "FINAL": "changes: D-2"})

    assert orv.main(["read", "--docs", str(docs), "--screen", SCREEN, "--by", "Pat Owner"]) == 0
    out = capsys.readouterr().out
    assert "D-2: changed; 1 line(s) name it" in out and f"screens/{KEY}/contract.md:2: The unit column stays (D-2)." in out


def test_the_page_prints_its_facts_once_and_does_not_list_the_decisions_a_third_time(tmp_path):
    """The owner read section 5 twice, once after the answer block; sections 2 and 5 listed the same decisions."""
    import screen_record as sr  # noqa: PLC0415
    docs, ak = project(tmp_path)
    record(docs, "D-ORDER")
    write(docs, ak)
    before = page_of(docs).read_text(encoding="utf-8")

    sr.main(["--docs", str(docs), "--screen", SCREEN, "--only", "accept", "--write", "--ak", str(ak), "--repo", str(docs.parent)])
    after = page_of(docs).read_text(encoding="utf-8")

    assert after == before and "ak:facts" not in after
    assert "### Decisions you accept with the screen" not in after


def test_one_word_answers_every_line_and_the_older_words_still_read(tmp_path):
    docs, ak = project(tmp_path)
    record(docs, "D-ORDER")
    record(docs, "D-ROWS")
    (docs / "errata.json").write_text(json.dumps({"errata": [
        {"id": "ERR-1", "screens": [KEY], "extraction_id": "D-SORT", "believed": "a", "measured": "b",
         "evidence": ["evidence/order.json"], "state": "proposed"}]}), encoding="utf-8")
    write(docs, ak)
    text = page_of(docs).read_text(encoding="utf-8")
    assert "Every line: `accept`" in text and "`ok`, or" not in text
    answer(docs, **{"D-ORDER": "accept", "D-ROWS": "ok", "ERR-1": "reject", "FINAL": "change: drop the unit column"})
    assert orv.main(["read", "--docs", str(docs), "--screen", SCREEN, "--by", "Pat Owner", "--date", "2026-11-02"]) == 0
    entries = {e["id"]: e for e in adr.load_register(docs)}
    assert entries["D-ORDER"]["state"] == "accepted" and entries["D-ROWS"]["state"] == "accepted"
    assert json.loads((docs / "errata.json").read_text(encoding="utf-8"))["errata"][0]["state"] == "rejected"
    rec = json.loads((docs / "screens" / KEY / "owner-review.json").read_text(encoding="utf-8"))
    assert rec["final"] == "changes: drop the unit column"
