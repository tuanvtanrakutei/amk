"""A Q&A register imported from a connector's output, read back by the checker.

The gap this closes (A47): a "Markdown & CSV" export drops Notion comments, and the answer
to a Q&A lives in a comment, so the checker saw a question marked answered with no answer
in it. `import_qa.py` takes a normalized file any connector's output can be mapped into
and writes what `check_interview_register.py` reads: the round trip is the test.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "scripts"))
sys.path.insert(0, str(PACKAGE / "contracts"))

import check_interview_register as checker  # noqa: E402
import import_qa  # noqa: E402
import workspace as workspace_contract  # noqa: E402

SCRIPT = PACKAGE / "scripts" / "import_qa.py"
BOM = "﻿"


def source_data() -> dict:
    return {
        "source": "Notion database Q&A, read through a connector on 2026-10-27",
        "rows": [
            {"ID": "7", "Status": "Answered", "Asker": "Asker One", "Respondent": "Respondent One",
             "Question date": "2026/08/30", "Answer date": "2026/09/02", "Screen": "受注登録",
             "Title": "Is deletion used?", "URL": "https://example.invalid/7"},
            {"ID": "8", "Status": "Answered", "Asker": "Asker Two", "Respondent": "Respondent Two",
             "Question date": "2026/09/03", "Answer date": "2026/09/04", "Screen": "",
             "Title": "Answered, no comment", "Priority": "High"},
            {"ID": "9", "Status": "In Progress", "Asker": "Asker One", "Respondent": "",
             "Question date": "2026/09/05", "Answer date": "", "Screen": "", "Title": "Open"},
        ],
        "pages": [
            {"id": "7", "title": "Is deletion used?",
             "properties": {"Status": "Answered", "Asker": "Asker One"},
             "body": "Is deletion ever used in this screen?",
             "comments": [
                 {"author": "Respondent One", "date": "2026/9/2", "text": "Never used.\n\nThe 99 default hides it."},
                 {"author": "Asker One", "date": "2026-09-03T10:00:00.000Z", "text": "Thanks."},
             ]},
            {"id": "8", "title": "Answered, no comment", "properties": {"Status": "Answered"},
             "body": "Question only."},
            {"id": "9", "title": "Open", "properties": {"Status": "In Progress"}, "body": "Waiting."},
        ],
    }


def write_input(tmp_path: Path, data: dict | None = None, name: str = "input.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(data if data is not None else source_data(), ensure_ascii=False),
                    encoding="utf-8")
    return path


def app_root(tmp_path: Path) -> Path:
    root = tmp_path / "app"
    (root / "input").mkdir(parents=True)
    return root


def run(root: Path, input_file: Path, *flags: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--app-root", str(root), "--input", str(input_file), *flags],
        capture_output=True, text=True, encoding="utf-8",
    )


def register_dir(root: Path) -> Path:
    return root / "input" / "interviews" / "qa-register"


def tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def imported(tmp_path: Path, data: dict | None = None) -> tuple[Path, dict]:
    root = app_root(tmp_path)
    result = run(root, write_input(tmp_path, data), "--json")
    assert result.returncode == 0, result.stderr
    return root, json.loads(result.stdout)


# --- the round trip ----------------------------------------------------------------

def test_the_checker_reads_the_answer_that_was_a_comment(tmp_path: Path) -> None:
    """A47. The answer was a comment; after the import it is an answer with a person and a date."""
    root, _ = imported(tmp_path)
    result = checker.observe(workspace_contract.Workspace(root))
    page = next(p for p in result["pages"] if p["id"] == "7")
    assert [(a["recorded_on"], a["person"]) for a in page["answers"]] == [
        ("2026-09-02", "Respondent One"), ("2026-09-03", "Asker One")]
    assert all(a["recorded_in"].endswith("7/answers.md") for a in page["answers"])
    codes = {(f["id"], f["code"]) for f in result["findings"]}
    assert ("7", "ANSWERED_WITHOUT_AN_ANSWER") not in codes
    assert not result.get("unreadable")


def test_an_answered_page_without_a_comment_is_still_reported(tmp_path: Path) -> None:
    root, _ = imported(tmp_path)
    codes = {(f["id"], f["code"]) for f in checker.observe(workspace_contract.Workspace(root))["findings"]}
    assert ("8", "ANSWERED_WITHOUT_AN_ANSWER") in codes
    assert ("9", "NOT_ANSWERED") in codes
    assert not [c for c in codes if c[1] in ("NO_PAGE", "NOT_IN_REGISTER")]
    assert not (register_dir(root) / "8" / "answers.md").exists()


def test_the_register_carries_the_columns_the_checker_matches(tmp_path: Path) -> None:
    root, _ = imported(tmp_path)
    result = checker.observe(workspace_contract.Workspace(root))
    row = next(r for r in result["register"] if r["id"] == "7")
    assert row == {
        "id": "7", "title": "Is deletion used?", "status": "Answered", "asker": "Asker One",
        "respondent": "Respondent One", "ask_date": "2026/08/30", "answer_date": "2026/09/02",
        "screen": "受注登録",
    }
    header = (register_dir(root) / "register.csv").read_text(encoding="utf-8").splitlines()[0]
    assert header.split(",")[0] == "ID"
    assert "Priority" in header, "a key beyond the listed ones is kept as a column"


def test_a_property_block_is_read_back_and_the_marker_is_not_a_property(tmp_path: Path) -> None:
    root, _ = imported(tmp_path)
    page_file = register_dir(root) / "7" / "Is deletion used.md"
    assert page_file.exists(), "the question mark is stripped from the name, not from the title"
    page = checker.read_page(page_file)
    assert page["title"] == "Is deletion used?"
    assert page["properties"] == {"ID": "7", "Status": "Answered", "Asker": "Asker One"}


def test_pages_alone_are_a_register_of_their_own(tmp_path: Path) -> None:
    data = source_data()
    del data["rows"]
    root, _ = imported(tmp_path, data)
    assert not (register_dir(root) / "register.csv").exists()
    result = checker.observe(workspace_contract.Workspace(root))
    assert result["register_from_pages"] is True
    assert {r["id"] for r in result["register"]} == {"7", "8", "9"}


# --- ownership -------------------------------------------------------------------

def test_a_hand_written_answers_file_is_kept_byte_for_byte(tmp_path: Path) -> None:
    """Pasting the thread into `answers.md` is how answers were kept before this."""
    root = app_root(tmp_path)
    mine = register_dir(root) / "7" / "answers.md"
    mine.parent.mkdir(parents=True)
    handwritten = "Pasted by hand.\n\r\n【2026/09/02：Respondent One】typed answer\r\n".encode("utf-8")
    mine.write_bytes(handwritten)
    result = run(root, write_input(tmp_path), "--json")
    assert result.returncode == 0
    summary = json.loads(result.stdout)
    assert mine.read_bytes() == handwritten
    assert {"path": "input/interviews/qa-register/7/answers.md", "reason": "hand-written"} in summary["kept"]
    assert (register_dir(root) / "7" / "Is deletion used.md").exists()


def test_a_hand_written_page_file_is_kept_and_nothing_is_written_for_it(tmp_path: Path) -> None:
    root = app_root(tmp_path)
    page = register_dir(root) / "8" / "Answered, no comment.md"
    page.parent.mkdir(parents=True)
    page.write_bytes(b"# Answered, no comment\n\nID: 8\nStatus: Answered\n\nmine\n")
    before = page.read_bytes()
    summary = json.loads(run(root, write_input(tmp_path), "--json").stdout)
    assert page.read_bytes() == before
    assert any(k["path"].endswith("8/Answered, no comment.md") for k in summary["kept"])


def test_a_generated_file_is_refreshed(tmp_path: Path) -> None:
    root, _ = imported(tmp_path)
    data = source_data()
    data["pages"][0]["comments"][0]["text"] = "Corrected answer."
    data["pages"][0]["body"] = "A better question."
    result = run(root, write_input(tmp_path, data), "--json")
    summary = json.loads(result.stdout)
    assert summary["kept"] == []
    assert "Corrected answer." in (register_dir(root) / "7" / "answers.md").read_text(encoding="utf-8")
    assert "A better question." in next((register_dir(root) / "7").glob("Is deletion*.md")).read_text(encoding="utf-8")


def test_a_renamed_page_does_not_leave_a_second_page_in_its_directory(tmp_path: Path) -> None:
    """The checker lends a directory's answers only to a page that is alone in it."""
    root, _ = imported(tmp_path)
    data = source_data()
    data["pages"][0]["title"] = "Renamed question"
    summary = json.loads(run(root, write_input(tmp_path, data), "--json").stdout)
    assert len(summary["removed"]) == 1
    assert sorted(p.name for p in (register_dir(root) / "7").glob("*.md")) == ["Renamed question.md", "answers.md"]
    page = next(p for p in checker.observe(workspace_contract.Workspace(root))["pages"] if p["id"] == "7")
    assert len(page["answers"]) == 2


def test_the_marker_names_the_source(tmp_path: Path) -> None:
    root, _ = imported(tmp_path)
    answers = (register_dir(root) / "7" / "answers.md").read_text(encoding="utf-8")
    first = answers.splitlines()[0]
    assert first.startswith("<!-- imported by import_qa.py from: Notion database Q&A")
    assert first.endswith("a rerun refreshes this file; a hand-written file is never overwritten -->")
    sidecar = (register_dir(root) / "register.csv.source.txt").read_text(encoding="utf-8")
    assert sidecar.splitlines()[0] == first


def test_a_source_cannot_close_the_marker_early(tmp_path: Path) -> None:
    data = source_data()
    data["source"] = "x --> y\nz 【2026/01/01：Nobody】"
    root, _ = imported(tmp_path, data)
    answers = (register_dir(root) / "7" / "answers.md").read_text(encoding="utf-8")
    assert answers.splitlines()[0].count("-->") == 1
    page = next(p for p in checker.observe(workspace_contract.Workspace(root))["pages"] if p["id"] == "7")
    assert "Nobody" not in {a["person"] for a in page["answers"]}


# --- idempotence, merge, names ----------------------------------------------------

def test_a_rerun_changes_nothing_and_the_bytes_are_stable(tmp_path: Path) -> None:
    root, first = imported(tmp_path)
    before = tree(root)
    again = json.loads(run(root, write_input(tmp_path), "--json").stdout)
    assert tree(root) == before
    assert again["counts"]["written"] == 0
    assert again["counts"]["unchanged"] == first["counts"]["written"]


def test_the_same_input_gives_the_same_bytes_in_another_workspace(tmp_path: Path) -> None:
    one, _ = imported(tmp_path / "a")
    two, _ = imported(tmp_path / "b")
    assert tree(one) == tree(two)


def test_the_csv_merge_keeps_rows_only_the_old_file_has(tmp_path: Path) -> None:
    root, _ = imported(tmp_path)
    data = source_data()
    data["rows"] = [{"ID": "9", "Status": "Answered", "Respondent": "Respondent Two",
                     "Answer date": "2026/10/01", "Title": "Open", "Newcol": "x"},
                    {"ID": "10", "Status": "New", "Title": "Fresh"}]
    data["pages"] = []
    run(root, write_input(tmp_path, data))
    rows = {r["id"]: r for r in checker.read_register(register_dir(root) / "register.csv")}
    assert list(rows) == ["7", "8", "9", "10"]
    assert rows["9"]["status"] == "Answered" and rows["9"]["respondent"] == "Respondent Two"
    assert rows["7"]["title"] == "Is deletion used?"
    header = (register_dir(root) / "register.csv").read_text(encoding="utf-8").splitlines()[0]
    assert "Priority" in header and "Newcol" in header


def test_a_hand_written_register_csv_is_kept(tmp_path: Path) -> None:
    root = app_root(tmp_path)
    csv_path = register_dir(root) / "register.csv"
    csv_path.parent.mkdir(parents=True)
    csv_path.write_bytes((BOM + "ID,Status\n1,Answered\n").encode("utf-8"))
    summary = json.loads(run(root, write_input(tmp_path), "--json").stdout)
    assert csv_path.read_bytes() == (BOM + "ID,Status\n1,Answered\n").encode("utf-8")
    assert any(k["path"].endswith("register.csv") for k in summary["kept"])
    assert not (register_dir(root) / "register.csv.source.txt").exists()


def test_file_names_are_safe_on_windows(tmp_path: Path) -> None:
    data = source_data()
    data["rows"] = []
    data["pages"] = [
        {"id": "21", "title": 'a/b\\c:d*e?f"g<h>i|j', "properties": {}, "body": "x"},
        {"id": "22", "title": "t" * 200, "properties": {}, "body": "x"},
        {"id": "23", "title": "???", "properties": {}, "body": "x"},
        {"id": "24", "title": "CON", "properties": {}, "body": "x"},
        {"id": "25", "title": "answers", "properties": {}, "body": "x"},
        {"id": "26:a", "title": "Trailing dot.", "properties": {}, "body": "x"},
    ]
    root, _ = imported(tmp_path, data)
    base = register_dir(root)
    assert (base / "21" / "abcdefghij.md").exists()
    assert (base / "22" / (("t" * 80) + ".md")).exists()
    assert (base / "23" / "23.md").exists(), "an empty name falls back to the ID"
    assert (base / "24" / "_CON.md").exists()
    assert (base / "25" / "25-page.md").exists(), "a page never takes the name of the answers file"
    assert (base / "26a" / "Trailing dot.md").exists()
    ids = {p["id"] for p in checker.observe(workspace_contract.Workspace(root))["pages"]}
    assert ids == {"21", "22", "23", "24", "25", "26:a"}, "the ID in the property block stays as given"
    for path in base.rglob("*"):
        assert not set('\\:*?"<>|') & set(path.name)


# --- findings ----------------------------------------------------------------------

def test_a_comment_without_author_or_date_is_written_flagged_and_not_an_answer(tmp_path: Path) -> None:
    data = source_data()
    data["pages"][0]["comments"] = [
        {"author": "", "date": "2026/09/02", "text": "Anonymous answer."},
        {"author": "Respondent One", "text": "Undated answer."},
        {"author": "Respondent One", "date": "not a date", "text": "Bad date."},
        {"author": "Respondent One", "date": "2026/09/02", "text": "Proper answer."},
    ]
    root, summary = imported(tmp_path, data)
    kinds = [f for f in summary["findings"] if f["kind"] == "comment-unattributed"]
    assert [f["where"] for f in kinds] == [
        "pages[7].comments[0]", "pages[7].comments[1]", "pages[7].comments[2]"]
    assert "author" in kinds[0]["message"] and "date" in kinds[1]["message"]
    text = (register_dir(root) / "7" / "answers.md").read_text(encoding="utf-8")
    assert "Anonymous answer." in text and "Undated answer." in text
    page = next(p for p in checker.observe(workspace_contract.Workspace(root))["pages"] if p["id"] == "7")
    assert [(a["recorded_on"], a["person"]) for a in page["answers"]] == [("2026-09-02", "Respondent One")]


def test_only_unattributed_comments_leave_the_question_without_an_answer(tmp_path: Path) -> None:
    data = source_data()
    data["pages"][0]["comments"] = [{"text": "Nobody signed this."}]
    root, summary = imported(tmp_path, data)
    assert summary["counts"]["findings"] == 1
    codes = {(f["id"], f["code"]) for f in checker.observe(workspace_contract.Workspace(root))["findings"]}
    assert ("7", "ANSWERED_WITHOUT_AN_ANSWER") in codes


def test_no_comments_now_leaves_the_earlier_answers_file_and_says_so(tmp_path: Path) -> None:
    root, _ = imported(tmp_path)
    data = source_data()
    del data["pages"][0]["comments"]
    before = (register_dir(root) / "7" / "answers.md").read_bytes()
    summary = json.loads(run(root, write_input(tmp_path, data), "--json").stdout)
    assert (register_dir(root) / "7" / "answers.md").read_bytes() == before
    assert [f["kind"] for f in summary["findings"]] == ["no-comments-now"]


def test_an_unusable_property_is_reported_not_written(tmp_path: Path) -> None:
    data = source_data()
    data["pages"][0]["properties"] = {"Bad: key": "x", "ID": "99", "Multi": "a\nb", "Status": "Answered"}
    root, summary = imported(tmp_path, data)
    assert {f["kind"] for f in summary["findings"]} == {"property-skipped", "property-id-differs"}
    page = checker.read_page(next((register_dir(root) / "7").glob("Is deletion*.md")))
    assert page["properties"] == {"ID": "7", "Multi": "a b", "Status": "Answered"}


# --- exit codes, dry run, line endings ----------------------------------------------

def test_unusable_input_exits_2_and_writes_nothing(tmp_path: Path) -> None:
    root = app_root(tmp_path)
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    cases = [
        (broken, root),
        (tmp_path / "missing.json", root),
        (write_input(tmp_path, {"source": "x"}, "empty.json"), root),
        (write_input(tmp_path, {"rows": [], "pages": []}, "empty2.json"), root),
        (write_input(tmp_path, {"rows": [{"ID": ""}]}, "noid.json"), root),
        (write_input(tmp_path, {"rows": [{"Status": "x"}]}, "nokey.json"), root),
        (write_input(tmp_path, {"rows": [{"ID": "a/b"}]}, "slash.json"), root),
        (write_input(tmp_path, {"pages": [{"id": "a\\b"}]}, "backslash.json"), root),
        (write_input(tmp_path, {"pages": [{"id": ".."}]}, "dots.json"), root),
        (write_input(tmp_path, {"rows": [{"ID": "1"}, {"ID": "1"}]}, "dup.json"), root),
        (write_input(tmp_path, {"pages": [{"id": "1"}, {"id": "1"}]}, "duppage.json"), root),
        (write_input(tmp_path, {"pages": [{"id": "a:b"}, {"id": "ab"}]}, "samedir.json"), root),
        (write_input(tmp_path, {"pages": "nope"}, "notlist.json"), root),
        (write_input(tmp_path), tmp_path / "no-such-root"),
    ]
    for input_file, target in cases:
        result = run(target, input_file)
        assert result.returncode == 2, (input_file.name, result.stdout, result.stderr)
        assert result.stderr.startswith("unusable input:")
    assert tree(root) == {}


def test_a_dry_run_prints_and_writes_nothing(tmp_path: Path) -> None:
    root = app_root(tmp_path)
    result = run(root, write_input(tmp_path), "--dry-run")
    assert result.returncode == 0
    assert "would write" in result.stdout
    assert tree(root) == {}
    summary = json.loads(run(root, write_input(tmp_path), "--dry-run", "--json").stdout)
    assert summary["dry_run"] is True and summary["counts"]["written"] > 0
    assert tree(root) == {}
    real = json.loads(run(root, write_input(tmp_path), "--json").stdout)
    assert real["written"] == summary["written"]


def test_the_text_summary_names_kept_files_and_findings(tmp_path: Path) -> None:
    root = app_root(tmp_path)
    mine = register_dir(root) / "7" / "answers.md"
    mine.parent.mkdir(parents=True)
    mine.write_text("by hand\n", encoding="utf-8")
    data = source_data()
    data["pages"][0]["comments"] = [{"text": "unsigned"}]
    result = run(root, write_input(tmp_path, data))
    assert result.returncode == 0
    assert "kept input/interviews/qa-register/7/answers.md: hand-written" in result.stdout
    assert "comment-unattributed" in result.stdout


def test_files_are_lf_utf8_with_a_trailing_newline(tmp_path: Path) -> None:
    data = source_data()
    data["pages"][0]["body"] = "line one\r\nline two\r\n"
    data["rows"][0]["Title"] = "multi\r\nline"
    root, _ = imported(tmp_path, data)
    for path in register_dir(root).rglob("*"):
        if path.is_file():
            raw = path.read_bytes()
            assert b"\r" not in raw, path.name
            assert raw.endswith(b"\n") and not raw.startswith(b"\xef\xbb\xbf")
            raw.decode("utf-8")
    assert "受注登録" in (register_dir(root) / "register.csv").read_text(encoding="utf-8")


def test_a_legacy_workspace_is_written_where_the_checker_looks(tmp_path: Path) -> None:
    root = tmp_path / "old"
    (root / "sources").mkdir(parents=True)
    assert run(root, write_input(tmp_path)).returncode == 0
    assert (root / "sources" / "interviews" / "qa-register" / "register.csv").exists()
    result = checker.observe(workspace_contract.Workspace(root))
    assert {p["id"] for p in result["pages"]} == {"7", "8", "9"}


def test_the_module_functions_agree_with_the_script(tmp_path: Path) -> None:
    assert import_qa.normalize_date("2026-9-2T00:00:00Z") == "2026/09/02"
    assert import_qa.normalize_date("") is None
    assert import_qa.sanitize_name('a:b?c') == "abc"


def test_the_qa_import_verb_is_wired_into_ak(tmp_path: Path) -> None:
    root = app_root(tmp_path)
    ak = PACKAGE / "scripts" / "ak.py"
    base = [sys.executable, str(ak), "qa-import", "--app-root", str(root), "--input", str(write_input(tmp_path))]

    dry = subprocess.run(base + ["--dry-run", "--json"], capture_output=True, text=True, encoding="utf-8")
    assert dry.returncode == 0, dry.stderr
    assert json.loads(dry.stdout)["dry_run"] is True
    assert not (root / "input" / "interviews").exists()

    real = subprocess.run(base, capture_output=True, text=True, encoding="utf-8")
    assert real.returncode == 0, real.stderr
    assert (root / "input" / "interviews" / "qa-register" / "register.csv").is_file()

    missing = subprocess.run([sys.executable, str(ak), "qa-import", "--app-root", str(root), "--input", str(tmp_path / "none.json")],
                             capture_output=True, text=True, encoding="utf-8")
    assert missing.returncode == 2
