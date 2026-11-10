"""Every document the kit generates says who reads it (`references/technical-writing.md` §0).

The catalogues and the references page declared `Audience: record`; the meanings and glossary
files, the wireframes, the imported Q&A pages and the UI sign-off sheet declared nothing, so a
reader could not tell a worklist for a person from a record for an agent. The phase documents
are checked by `validate_phase_conformance.py`; this checks the generators.

The guard is static so that the next generator cannot miss it: any module that builds a
Markdown heading (`"# ..."`) or an HTML `<h1>` must carry an `Audience:` line, or be listed in
NOT_A_DOCUMENT with the reason it writes no document a reader opens.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
for folder in (PACKAGE / "scripts", PACKAGE / "contracts", PACKAGE / "modernize" / "scripts"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

AUDIENCE = re.compile(r"Audience: (person|record|bridge|the run parent)\b")
# A string literal that opens a Markdown document or section: `"# Title"`, `f"# {app} ..."`,
# at the start of a line or after `[`, `(`, `=` or `,`. Comments in the code do not match.
HEADING = re.compile(r'''(?m)(^\s*|[\[(=,]\s*)f?["']# [A-Za-z{`]''')
H1 = re.compile(r"<h1[ >]")

# Modules that build a heading but write no document a reader opens.
NOT_A_DOCUMENT = {
    "contracts/phase_evidence.py": "prints shell comments (`# Copy files ...`) beside a command",
    "modernize/scripts/stage_brief.py": "assembles an agent's prompt from labelled sections",
    "modernize/scripts/template_sync.py": "compares template titles; writes no document",
    "scripts/derive_graph_facts.py": "intermediate fact files under .ak/extracted, parsed back by the "
                                     "catalogue generator and never opened by a reader",
    "modernize/scripts/build_stage_cards.py": "stage cards are instructions an agent loads, generated "
                                              "from the workflow and pinned by --check, not a document "
                                              "about the application",
}


def _generators() -> list[Path]:
    roots = [PACKAGE / "scripts", PACKAGE / "contracts", PACKAGE / "modernize" / "scripts"]
    return sorted(p for root in roots for p in root.rglob("*.py") if "tests" not in p.parts)


def test_every_generator_of_a_document_declares_its_reader() -> None:
    missing = []
    for path in _generators():
        text = path.read_text(encoding="utf-8")
        relative = path.relative_to(PACKAGE).as_posix()
        if not (HEADING.search(text) or H1.search(text)) or relative in NOT_A_DOCUMENT:
            continue
        if not AUDIENCE.search(text):
            missing.append(relative)
    assert not missing, (
        "these modules write a document with no `Audience:` line; add `Audience: person`, "
        "`record` or `bridge` near the top of what they write (references/technical-writing.md "
        f"section 0), or list them in NOT_A_DOCUMENT with the reason: {missing}")


def test_every_exemption_is_still_needed() -> None:
    """An exemption for a module that no longer builds a heading, or that now declares its
    reader, is a hole the next change could hide in."""
    for relative in NOT_A_DOCUMENT:
        text = (PACKAGE / relative).read_text(encoding="utf-8")
        assert HEADING.search(text) or H1.search(text), relative
        assert not AUDIENCE.search(text), relative


def test_html_templates_declare_their_reader_visibly() -> None:
    for template in sorted((PACKAGE / "templates").glob("*.html")):
        text = template.read_text(encoding="utf-8")
        if H1.search(text):
            body = text.split("<body", 1)[-1]
            assert AUDIENCE.search(re.sub(r"<[^>]+>", " ", body)), template.name


# --------------------------------------------------------------- the outputs themselves

def _head(text: str, lines: int = 8) -> str:
    return "\n".join(text.splitlines()[:lines])


def test_the_meanings_and_glossary_files_are_bridge_documents() -> None:
    import build_glossary
    import build_meanings
    assert "Audience: bridge" in _head(build_meanings.HEADER, 3)
    assert "Audience: bridge" in _head(build_glossary.HEADER, 3)


def test_the_wireframes_page_says_who_reads_it_where_a_reader_sees_it() -> None:
    import build_wireframes
    page = build_wireframes.page("A99", [])
    header = page.split("<header>", 1)[1].split("</header>", 1)[0]
    assert "<p>Audience: person." in header


def test_the_ui_sign_off_sheet_says_who_reads_it(tmp_path: Path) -> None:
    import screen_ui_sheet
    groups = {key: [] for key in screen_ui_sheet.ORDER}
    sheet = screen_ui_sheet.render("OrderEntry", "HEAD", groups, {}, {}, [])
    assert re.search(r"</h1><p class=\"sub\">Audience: person\.", sheet.replace("\n", ""))


def test_an_imported_qa_page_and_its_answers_declare_record_and_still_read(tmp_path: Path) -> None:
    root = tmp_path / "A99"
    (root / "input").mkdir(parents=True)
    source = tmp_path / "qa.json"
    source.write_text(json.dumps({"source": "synthetic export", "pages": [{
        "id": "7", "title": "Order cut-off", "properties": {"Status": "Answered"},
        "body": "When is the daily cut-off?",
        "comments": [{"author": "Order Support", "date": "2026/09/02", "text": "At 15:00."}]}]}),
        encoding="utf-8")
    done = subprocess.run([sys.executable, str(PACKAGE / "scripts" / "import_qa.py"),
                           "--app-root", str(root), "--input", str(source)],
                          capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    folder = root / "input" / "interviews" / "qa-register" / "7"
    page = (folder / "Order cut-off.md").read_text(encoding="utf-8")
    answers = (folder / "answers.md").read_text(encoding="utf-8")
    for text in (page, answers):
        assert "Audience: record." in _head(text, 10)

    import check_interview_register as checker
    read = checker.read_page(folder / "Order cut-off.md")
    assert read is not None and read["id"] == "7"
    assert "Audience" not in json.dumps(read.get("properties", {}))
    # A rerun recognises its own files and changes nothing.
    again = subprocess.run([sys.executable, str(PACKAGE / "scripts" / "import_qa.py"),
                            "--app-root", str(root), "--input", str(source)],
                           capture_output=True, text=True, encoding="utf-8")
    assert again.returncode == 0, again.stderr
    assert (folder / "Order cut-off.md").read_text(encoding="utf-8") == page


@pytest.mark.parametrize("module, needle", [
    ("triage_suite", "Audience: record"),
    ("validate_docs", "Audience: record"),
])
def test_reports_say_who_reads_them(module: str, needle: str) -> None:
    text = (PACKAGE / "modernize" / "scripts" / f"{module}.py").read_text(encoding="utf-8")
    assert needle in text
