"""The change digest: what the phase documents say now that they did not when a person last accepted them."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "contracts"))

import phase_changes as pc  # noqa: E402

NL = chr(10)
OLD = NL.join([
    "# Z99", "", "## One", "", "| ID | Note | Evidence |", "|---|---|---|",
    "| BR-01 | Keeps the rows | [Z99-P1-CODE-001](#ev-z99-p1-code-001) |", "| BR-02 | Drops a day | Z99-P1-CODE-002 |", "",
    "The import runs at night.", "", "## Evidence Register", "", "| ID | Source |", "|---|---|",
    "| <a id=\"ev-z99-p1-code-001\"></a>Z99-P1-CODE-001 | a.bas |", ""])
NEW = NL.join([
    "# Z99", "", "## One", "", "| ID | Note | Evidence |", "|---|---|---|",
    "| BR-01 | Keeps the rows, sorted (E-02) | [Z99-P1-CODE-001](#ev-z99-p1-code-001) |", "| BR-03 | New rule | Z99-P1-CODE-003 |", "",
    "The import runs at night. RA-04 is fix.", "", "## Evidence Register", "", "| ID | Source |", "|---|---|",
    "| <a id=\"ev-z99-p1-code-001\"></a>Z99-P1-CODE-001 | changed.bas |", ""])


def test_a_changed_added_and_removed_row_and_a_changed_sentence_are_each_one_row() -> None:
    changes = {(c.item, c.kind): c for c in pc.compare(OLD, NEW)}
    assert set(changes) == {("BR-01", "changed"), ("BR-03", "added"), ("BR-02", "removed"), ("text", "changed")}
    assert "E-02" in changes[("BR-01", "changed")].codes() and "Z99-P1-CODE-001" in changes[("BR-01", "changed")].codes()
    assert "RA-04" in changes[("text", "changed")].codes()


def test_the_evidence_register_is_not_compared() -> None:
    assert not [c for c in pc.compare(OLD, NEW) if c.section == "Evidence Register"]


def test_equal_documents_have_no_change_and_the_page_says_so() -> None:
    assert pc.compare(OLD, OLD) == []
    assert "No change since the last accepted state." in pc.render("Z99", {"Z99_Phase1_X_EN.md": []}, baseline=True)


def test_without_an_accepted_state_the_page_says_nothing_can_be_compared() -> None:
    assert "no accepted state exists yet" in pc.render("Z99", {}, baseline=False).lower()


def run(root: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(PACKAGE / "scripts" / "phase_changes.py"), "--app-root", str(root), *extra],
                          capture_output=True, text=True, encoding="utf-8")


def test_accept_then_edit_then_the_page_lists_the_edit(tmp_path: Path) -> None:
    (tmp_path / "input").mkdir()
    out = tmp_path / "output"
    out.mkdir()
    doc = out / "Z99_Phase1_DataUnderstanding_EN.md"
    doc.write_text(OLD, encoding="utf-8")

    first = run(tmp_path)
    assert first.returncode == 0 and "no accepted state yet" in first.stdout
    assert run(tmp_path, "--accept").returncode == 0
    assert "No change since" in (out / "Z99_Changes.md").read_text(encoding="utf-8")

    doc.write_text(NEW, encoding="utf-8")
    assert run(tmp_path).returncode == 0
    page = (out / "Z99_Changes.md").read_text(encoding="utf-8")
    assert page.startswith("<!-- generated-by: ak changes -->") and "Audience: person" in page
    assert "| BR-03 |" in page and "| BR-02 |" in page and "BR-01" in page


def test_a_changes_page_nobody_generated_is_not_overwritten(tmp_path: Path) -> None:
    (tmp_path / "input").mkdir()
    out = tmp_path / "output"
    out.mkdir()
    (out / "Z99_Phase1_DataUnderstanding_EN.md").write_text(OLD, encoding="utf-8")
    (out / "Z99_Changes.md").write_text("# mine" + NL, encoding="utf-8")
    assert run(tmp_path).returncode == 2
    assert (out / "Z99_Changes.md").read_text(encoding="utf-8") == "# mine" + NL
