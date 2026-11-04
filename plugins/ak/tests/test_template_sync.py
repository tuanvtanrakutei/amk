"""template_sync.py: classify a project's stage READMEs against the plugin templates, make them thin (A129).

Fixtures are built from the REAL templates in the package: a thin file, a current copy with a filled
placeholder and an index with rows, a drifted copy (changed / missing / added sections), a missing file.
Everything else is invented, in tmp dirs.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE / "modernize" / "scripts" / "template_sync.py"
TEMPLATES = PACKAGE / "modernize" / "templates"
sys.path.insert(0, str(SCRIPT.parent))

import template_sync as ts  # noqa: E402

ROWS = "| OrderEntry | [plan](OrderEntry.md) | [record](../Coding_Records/OrderEntry.md) | | |"


def template(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")


def run(*args: str | Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8")


def status(docs: Path, rel: str) -> dict:
    out = json.loads(run("--docs", docs, "--json").stdout)
    return next(f for f in out["files"] if f["file"] == rel)


def current_copy(name: str) -> str:
    """The template with one placeholder filled and the index given a row."""
    text = template(name)
    text = text.replace("{{DOCS_DIR}}", "docs", 1) if "{{DOCS_DIR}}" in text else text
    head, sep, tail = text.partition("\n## Current ")
    if not sep:  # a stage with no index section of its own
        return text
    section, nxt, rest = tail.partition("\n## ")
    section = section.replace("| | | | | |", ROWS)
    return head + sep + section + nxt + rest


@pytest.fixture()
def docs(tmp_path: Path) -> Path:
    d = tmp_path / "docs"
    for rel, name in ts.MAPPING:
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(current_copy(name) if name != "DOCS_README.md" else template(name),
                             encoding="utf-8", newline="\n")
    return d


def write(docs: Path, rel: str, text: str) -> None:
    (docs / rel).write_text(text, encoding="utf-8", newline="\n")


def test_mapping_matches_the_bootstrap_table():
    skill = (PACKAGE / "skills" / "bootstrap-project" / "SKILL.md").read_text(encoding="utf-8")
    for rel, name in ts.MAPPING:
        assert f"| `{name}` | `{{{{DOCS_DIR}}}}/{rel}` |" in skill
        assert (TEMPLATES / name).is_file()


def test_current_copy_with_filled_placeholder_and_index_rows(docs):
    rec = status(docs, "Screen_plans/README.md")
    assert rec["status"] == "copy-current"
    # a template with {{...}} text filled by the project is still current
    text = (docs / "Code_Review/README.md").read_text(encoding="utf-8")
    filled = text.replace("{{DOCS_DIR}}", "documentation")
    write(docs, "Code_Review/README.md", filled)
    assert status(docs, "Code_Review/README.md")["status"] == "copy-current"


def test_crlf_and_trailing_whitespace_are_normalised(docs):
    text = (docs / "Screen_plans/README.md").read_bytes().replace(b"\n", b"  \r\n")
    (docs / "Screen_plans/README.md").write_bytes(text)
    assert status(docs, "Screen_plans/README.md")["status"] == "copy-current"


def test_missing_file(docs):
    (docs / "Bug_Reports/README.md").unlink()
    assert status(docs, "Bug_Reports/README.md")["status"] == "missing"


def test_drifted_copy_lists_changed_missing_added(docs):
    path = docs / "Screen_plans/README.md"
    t = template("Screen_plans_README.md")
    text = path.read_text(encoding="utf-8")
    text = text.replace("## File Naming", "## File Naming Rules", 1)  # missing + added
    text = text.replace("One authoritative file per screen.", "One file per screen.", 1)  # changed
    path.write_text(text, encoding="utf-8", newline="\n")
    rec = status(docs, "Screen_plans/README.md")
    assert rec["status"] == "copy-drifted"
    by = {(s["state"], s["section"]) for s in rec["sections"]}
    assert ("missing", "## File Naming") in by
    assert ("added", "## File Naming Rules") in by
    assert ("changed", "## Writing Rules") in by
    changed = next(s for s in rec["sections"] if s["state"] == "changed")
    assert any(l.startswith("-6. ") for l in changed["diff"]) and any(l.startswith("+6. ") for l in changed["diff"])
    assert len(changed["diff"]) <= 31
    assert "person decides" in rec["note"]
    assert t  # the template is untouched


def test_index_section_changes_are_not_drift(docs):
    path = docs / "Screen_plans/README.md"
    path.write_text(path.read_text(encoding="utf-8").replace(ROWS, ROWS + "\n" + ROWS), encoding="utf-8", newline="\n")
    assert status(docs, "Screen_plans/README.md")["status"] == "copy-current"


def test_default_run_writes_nothing_and_exits_0(docs):
    write(docs, "Screen_plans/README.md", "# my own\n")
    before = {p: p.read_bytes() for p in docs.rglob("*.md")}
    r = run("--docs", docs)
    assert r.returncode == 0
    assert "copy-drifted" in r.stdout
    assert before == {p: p.read_bytes() for p in docs.rglob("*.md")}


def test_thin_rewrites_only_current_copies_and_carries_the_index(docs):
    name = "Screen_plans_README.md"
    index_before = (docs / "Screen_plans/README.md").read_text(encoding="utf-8")
    index_before = ts.drop_card_markers(
        index_before[index_before.index("## Current Screen Plans"):index_before.index("## Related Documents")])
    drifted = (docs / "Coding_Records/README.md").read_text(encoding="utf-8").replace(
        "## Writing Rules", "## Writing Rules\n\nProject extra rule.", 1)
    write(docs, "Coding_Records/README.md", drifted)
    r = run("--docs", docs, "--thin")
    assert r.returncode == 0
    thin = (docs / "Screen_plans/README.md").read_text(encoding="utf-8")
    lines = thin.split("\n")
    assert lines[0] == f"<!-- ak:template {name} -->"
    assert lines[1] == "# Screen Plans"
    assert "`${CLAUDE_PLUGIN_ROOT}/modernize/templates/Screen_plans_README.md`" in thin
    assert "## Project overrides\n\nNone.\n" in thin
    assert index_before.rstrip("\n") in thin
    assert ROWS in thin
    assert "## Agent Prompt" not in thin and len(thin) < 1500
    assert "<!-- card" not in thin and "<!-- /card" not in thin
    assert thin.endswith("\n") and "\r" not in thin
    # a drifted file is never rewritten
    assert (docs / "Coding_Records/README.md").read_text(encoding="utf-8") == drifted
    assert status(docs, "Screen_plans/README.md")["status"] == "thin"
    assert status(docs, "Coding_Records/README.md")["status"] == "copy-drifted"
    # idempotent
    again = (docs / "Screen_plans/README.md").read_bytes()
    run("--docs", docs, "--thin")
    assert (docs / "Screen_plans/README.md").read_bytes() == again


def test_thin_keeps_crlf_and_index_bytes(docs):
    p = docs / "Screen_plans/README.md"
    p.write_bytes(p.read_bytes().replace(b"\n", b"\r\n"))
    run("--docs", docs, "--thin")
    data = p.read_bytes()
    assert data.count(b"\n") == data.count(b"\r\n")
    assert ROWS.encode() in data


def test_docs_readme_numbered_current_status_is_the_index(docs):
    p = docs / "README.md"
    text = template("DOCS_README.md").replace("{{fill: count}}", "3")
    p.write_text(text, encoding="utf-8", newline="\n")
    assert status(docs, "README.md")["status"] == "copy-current"
    run("--docs", docs, "--thin")
    thin = p.read_text(encoding="utf-8")
    assert "## 7. Current Status" in thin and "**Active screens:** 3" in thin
    assert "## 4. Doc Map" not in thin


def test_thin_docs_readme_keeps_the_projects_title(docs):
    p = docs / "README.md"
    text = template("DOCS_README.md").replace("{{fill: count}}", "3").replace("{{PROJECT_NAME}}", "Order Desk", 1)
    p.write_text(text, encoding="utf-8", newline="\n")
    assert status(docs, "README.md")["status"] == "copy-current"
    run("--docs", docs, "--thin")
    lines = p.read_text(encoding="utf-8").split("\n")
    assert lines[1] == "# Order Desk Documentation"
    assert "{{" not in lines[1]


def test_thin_title_falls_back_to_the_template_when_the_project_has_none():
    out = ts.build_thin("Bug_Reports_README.md", template("Bug_Reports_README.md"), "no heading here\n")
    assert out.split("\n")[1] == ts.template_h1(ts.norm(template("Bug_Reports_README.md")))


def test_thin_with_no_index_in_project_takes_the_templates(docs):
    p = docs / "Bug_Reports/README.md"
    run("--docs", docs, "--thin")
    assert p.read_text(encoding="utf-8").startswith("<!-- ak:template Bug_Reports_README.md -->")


def test_thin_file_with_valid_overrides(docs):
    run("--docs", docs, "--thin")
    p = docs / "Screen_plans/README.md"
    text = p.read_text(encoding="utf-8").replace(
        "None.\n", "### Writing Rules\n\nWe also require a reviewer name.\n", 1)
    p.write_text(text, encoding="utf-8", newline="\n")
    rec = status(docs, "Screen_plans/README.md")
    assert rec["status"] == "thin" and rec["orphaned"] == []
    assert run("--docs", docs, "--check").returncode == 0


def test_override_orphaned(docs):
    run("--docs", docs, "--thin")
    p = docs / "Screen_plans/README.md"
    text = p.read_text(encoding="utf-8").replace("None.\n", "### Retired Section That No Longer Exists\n\nx\n", 1)
    p.write_text(text, encoding="utf-8", newline="\n")
    rec = status(docs, "Screen_plans/README.md")
    assert rec["orphaned"] == ["Retired Section That No Longer Exists"]
    assert rec["findings"][0]["code"] == "override-orphaned"
    r = run("--docs", docs, "--check")
    assert r.returncode == 1 and "override-orphaned" in r.stdout


# The stage README templates carry stage-card markers (build_stage_cards.py cuts them into the cards).
# A copy made before the markers existed has none, a copy made after has them: both are the method,
# so the markers count on neither side, and a thin file never carries one.
STAGE_TEMPLATES = [n for _, n in ts.MAPPING if n != "DOCS_README.md"]


def test_the_stage_templates_carry_card_markers():
    for name in STAGE_TEMPLATES:
        assert template(name).startswith("<!-- card: "), name
        if "\n## Current " in template(name):  # an index section is the project's, in no card
            assert "<!-- card: none -->\n## Current " in template(name), name


@pytest.mark.parametrize("name", STAGE_TEMPLATES)
def test_a_copy_without_the_card_markers_is_current(docs, name):
    rel = next(r for r, n in ts.MAPPING if n == name)
    write(docs, rel, ts.drop_card_markers(current_copy(name)))
    assert "<!-- card" not in (docs / rel).read_text(encoding="utf-8")
    assert status(docs, rel)["status"] == "copy-current"


def test_a_copy_with_the_card_markers_is_current_and_markers_alone_are_no_drift(docs):
    rel, name = "Coding_Records/README.md", "Coding_Records_README.md"
    assert "<!-- /card -->" in (docs / rel).read_text(encoding="utf-8")
    assert status(docs, rel)["status"] == "copy-current"
    moved = current_copy(name).replace("<!-- card: s3a s3b -->", "<!-- card: s5 -->", 1)
    write(docs, rel, moved)
    assert status(docs, rel)["status"] == "copy-current"


def test_card_markers_do_not_hide_a_real_change(docs):
    rel = "Code_Review/README.md"
    text = (docs / rel).read_text(encoding="utf-8").replace("## Writing Rules\n", "## Writing Rules\n\nProject rule.\n", 1)
    write(docs, rel, text)
    rec = status(docs, rel)
    assert rec["status"] == "copy-drifted" and ("changed", "## Writing Rules") in {(s["state"], s["section"]) for s in rec["sections"]}


def test_thin_built_from_a_marked_copy_or_from_the_template_has_no_markers(docs):
    run("--docs", docs, "--thin")
    for rel, _ in ts.MAPPING:
        text = (docs / rel).read_text(encoding="utf-8")
        assert text.startswith("<!-- ak:template "), rel
        assert "<!-- card" not in text and "<!-- /card" not in text, rel


def test_drop_card_markers_keeps_everything_else_byte_for_byte():
    text = "a  \r\n<!-- card: s2 s3a -->\r\n## H\r\n<!-- /card -->\r\n<!-- card-ish comment -->\r\n"
    assert ts.drop_card_markers(text) == "a  \r\n## H\r\n<!-- card-ish comment -->\r\n"


def test_check_exit_codes_and_writes_nothing(docs):
    assert run("--docs", docs, "--check").returncode == 0  # everything current
    write(docs, "Screen_plans/README.md", "# my own\n")
    before = {p: p.read_bytes() for p in docs.rglob("*.md")}
    assert run("--docs", docs, "--check").returncode == 1  # drifted
    assert before == {p: p.read_bytes() for p in docs.rglob("*.md")}
    write(docs, "Screen_plans/README.md", current_copy("Screen_plans_README.md"))
    (docs / "Test_Instruction/README.md").unlink()
    assert run("--docs", docs, "--check").returncode == 1  # missing


def test_check_with_thin_is_unusable(docs):
    assert run("--docs", docs, "--check", "--thin").returncode == 2


def test_unusable_docs_directory(tmp_path):
    r = run("--docs", tmp_path / "nope")
    assert r.returncode == 2 and "unusable" in r.stderr


# --- the layout picks the files (A140) ------------------------------------------------

def screens_docs(root: Path, *, stages: bool = False) -> Path:
    """Docs of a project with one folder per screen: `screens/README.md` and the docs README."""
    d = root / "docs"
    (d / "screens").mkdir(parents=True)
    write(d, "README.md", template("DOCS_README.md"))
    write(d, "screens/README.md", current_copy("screens_README.md"))
    if stages:
        for rel, name in ts.MAPPING:
            if rel != "README.md":
                (d / rel).parent.mkdir(parents=True, exist_ok=True)
                write(d, rel, current_copy(name))
    return d


def files_of(docs: Path) -> list[str]:
    return [f["file"] for f in json.loads(run("--docs", docs, "--json").stdout)["files"]]


def test_the_screens_set_is_a_second_constant_and_mapping_is_unchanged():
    assert ts.MAPPING_SCREENS == [("README.md", "DOCS_README.md"), ("screens/README.md", "screens_README.md")]
    assert len(ts.MAPPING) == 7 and ("screens/README.md", "screens_README.md") not in ts.MAPPING
    assert all((TEMPLATES / n).is_file() for _, n in ts.MAPPING_SCREENS)


def test_a_new_layout_project_checks_the_screens_readme_and_not_the_stage_ones(tmp_path):
    docs = screens_docs(tmp_path)
    out = json.loads(run("--docs", docs, "--json").stdout)
    assert out["layout"] == "screens" and "note" not in out
    assert [f["file"] for f in out["files"]] == ["README.md", "screens/README.md"]
    assert {f["status"] for f in out["files"]} == {"copy-current"}
    assert run("--docs", docs, "--check").returncode == 0     # no six missing stage files


def test_a_new_layout_screens_readme_missing_or_drifted_fails_check(tmp_path):
    docs = screens_docs(tmp_path)
    (docs / "screens" / "README.md").unlink()
    assert status(docs, "screens/README.md")["status"] == "missing"
    assert run("--docs", docs, "--check").returncode == 1
    write(docs, "screens/README.md", "# my own\n")
    assert status(docs, "screens/README.md")["status"] == "copy-drifted"
    assert run("--docs", docs, "--check").returncode == 1


def test_thin_works_on_the_screens_set(tmp_path):
    docs = screens_docs(tmp_path)
    assert run("--docs", docs, "--thin").returncode == 0
    thin = (docs / "screens" / "README.md").read_text(encoding="utf-8")
    assert thin.startswith("<!-- ak:template screens_README.md -->\n# Screens\n")
    assert "## Project overrides\n\nNone.\n" in thin and "<!-- card" not in thin
    assert status(docs, "screens/README.md")["status"] == "thin"
    assert run("--docs", docs, "--check").returncode == 0


def test_an_old_layout_project_keeps_todays_mapping(docs):
    out = json.loads(run("--docs", docs, "--json").stdout)
    assert out["layout"] == "stages" and "note" not in out
    assert [f["file"] for f in out["files"]] == [rel for rel, _ in ts.MAPPING]
    assert "screens/README.md" not in files_of(docs)
    assert run("--docs", docs, "--check").returncode == 0


def test_a_docs_folder_with_neither_layout_is_read_as_the_stage_layout(tmp_path):
    (tmp_path / "docs").mkdir()
    assert files_of(tmp_path / "docs") == [rel for rel, _ in ts.MAPPING]


def test_a_mixed_project_checks_both_sets_and_says_so(docs):
    (docs / "screens").mkdir()
    write(docs, "screens/README.md", current_copy("screens_README.md"))
    out = json.loads(run("--docs", docs, "--json").stdout)
    assert out["layout"] == "mixed" and "both layouts" in out["note"]
    assert [f["file"] for f in out["files"]] == [rel for rel, _ in ts.MAPPING] + ["screens/README.md"]
    assert "README.md" in [f["file"] for f in out["files"]] and files_of(docs).count("README.md") == 1
    assert "note: both layouts" in run("--docs", docs).stdout
    assert run("--docs", docs, "--check").returncode == 0
    (docs / "screens" / "README.md").unlink()
    assert run("--docs", docs, "--check").returncode == 1


def test_thin_on_a_mixed_project_thins_both_sets(docs):
    (docs / "screens").mkdir()
    write(docs, "screens/README.md", current_copy("screens_README.md"))
    assert run("--docs", docs, "--thin").returncode == 0
    for rel in ("screens/README.md", "Screen_plans/README.md"):
        assert status(docs, rel)["status"] == "thin"


def test_placeholder_may_span_lines_and_regex_characters_are_literal():
    assert ts.body_matches("use {{fill: a\nlong thing}} here (a+b) [x]", "use one\nline here (a+b) [x]")
    assert not ts.body_matches("use {{K}} here (a+b)", "use x here (aab)")


def test_fenced_headings_are_not_sections():
    secs = ts.split_sections("# T\n\n## Real\n\n```\n## Not a section\n```\n\n## Next\n")
    assert [h for h, _ in secs] == [ts.PREAMBLE, "## Real", "## Next"]


def test_new_pattern_template_and_extends_lines():
    line = "Extends: nothing. A project copies this file and fills it; agents read the project's copy."
    for name in ("UI_DESIGN_TEMPLATE.md", "FRONTEND_API_PATTERNS_TEMPLATE.md", "FRONTEND_UI_PATTERNS_TEMPLATE.md",
                 "BACKEND_PATTERNS_TEMPLATE.md"):
        text = template(name)
        assert text.split("\n")[2] == line, name
        assert text.count(line) == 1
    backend = template("BACKEND_PATTERNS_TEMPLATE.md")
    assert backend.startswith("# Backend Patterns\n")
    assert len(backend) < 6000
    for word in ("Layout", "Serializer", "Response Shape", "Pagination", "Query Keys", "Tests", "Export"):
        assert word in backend


def test_files_are_lf_only():
    for p in [SCRIPT, Path(__file__), *TEMPLATES.glob("*.md")]:
        assert b"\r" not in p.read_bytes(), p
