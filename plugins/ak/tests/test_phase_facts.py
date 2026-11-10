"""Phase documents carry generated blocks of what the registers hold (`phase_facts.py`).

A phase document restates the registers by hand and then drifts from them. The tests are the ways
that comes back:

  a block is written from something other than the registers, or a missing input is guessed
  prose outside a block is touched, a second write changes the file, or a stale block passes --check
  a hostile label breaks a diagram, or a relationship nobody declared is drawn
  a generated table is read as the phase's own Questions table by the decision comparison
  a block lands under a title, inside another block, or twice under the fallback heading
"""
from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE / "scripts" / "phase_facts.py"
sys.path.insert(0, str(PACKAGE / "scripts"))

import phase_facts as pf  # noqa: E402

BACKSLASH = chr(92)

IDENTIFIERS = {
    "app_id": "X1",
    "entries": [
        {"id": "OB-01", "namespace": "OB-", "phase": 1, "title": "One batch at a time", "evidence_ids": ["X1-P1-CODE-001"]},
        {"id": "RD-01", "namespace": "RD-", "phase": 1, "title": "Keys are missing", "severity": "HIGH",
         "evidence_ids": ["X1-P1-SCHEMA-001"], "resolved_by": "X1-P5-TARGET-001",
         "needs": {"kind": "DISPOSITION", "party": "decider", "blocks": [], "default": "mitigation"}},
        {"id": "Q1", "namespace": "Q", "phase": 1, "title": "Is the copy current?",
         "needs": {"kind": "FACT", "party": "Orders", "blocks": ["RD-01", "object:Stores"], "default": "AS-01"}},
        {"id": "AS-01", "namespace": "AS-", "phase": 1, "title": "The copy is current", "if_wrong": "Redo the key check"},
        {"id": "F-001", "namespace": "F-", "phase": 2, "title": "Main menu", "evidence_ids": ["X1-P2-UI-001"]},
        {"id": "F-002", "namespace": "F-", "phase": 2, "title": "Order list", "evidence_ids": ["X1-P2-UI-002"]},
        {"id": "BR-ORD-01", "namespace": "BR-", "phase": 3, "title": "Orders are numbered", "evidence_ids": ["X1-P3-CODE-001"]},
        {"id": "WF-001", "namespace": "WF-", "phase": 4, "title": "Import a batch", "evidence_ids": ["X1-P4-DOC-001"]},
        {"id": "DISC-01", "namespace": "DISC-", "phase": 5, "title": "Document and code differ", "evidence_ids": ["X1-P5-DOC-001"]},
    ],
}


def ev(identifier: str, phase: int, klass: str, source: str, statement: str = "x") -> dict:
    return {"id": identifier, "phase": phase, "evidence_class": klass, "source_type": source, "statement": statement}


EVIDENCE = {"app_id": "X1", "items": [
    ev("X1-P1-CODE-001", 1, "CODE", "VBA"), ev("X1-P1-SCHEMA-001", 1, "SCHEMA", "RUNTIME"),
    ev("X1-P2-UI-001", 2, "UI_DEFINITION", "FORM"), ev("X1-P2-UI-002", 2, "UI_DEFINITION", "FORM"),
    ev("X1-P3-CODE-001", 3, "CODE", "VBA"), ev("X1-P4-DOC-001", 4, "DOCUMENT", "PDF"),
    ev("X1-P5-DOC-001", 5, "DOCUMENT", "PDF"),
    ev("X1-P5-TARGET-001", 5, "TARGET_INTENT", "DECISION", "Disposition of RD-01: fix. Add the keys."),
]}

QUEUE = {"app_id": "X1", "unrouted": [], "items": [
    {"id": "Q1", "phase": 1, "namespace": "Q", "title": "Is the copy current?", "kind": "FACT", "party": "Orders",
     "also": ["Admin"], "blocks": [{"id": "RD-01", "title": "Keys are missing"}, {"object": "Stores"}],
     "default": {"id": "AS-01", "title": "The copy is current", "if_wrong": "Redo the key check"}, "settled_by": None},
    {"id": "UK-L01", "phase": 1, "namespace": "UK-", "title": "Nobody knows", "kind": "FACT", "party": "Orders",
     "also": [], "blocks": [], "default": None, "settled_by": None},
]}

SCREEN_MODEL = {"screens": [
    {"id": "F-001", "name": "Main menu", "caption": "Main menu", "roles": {"button": 3, "text": 1}},
    {"id": "F-002", "name": "Order list", "caption": "Order list", "roles": {"display": 4}},
]}
TO_BE = {"screens": [
    {"id": "F-001", "screen": "Main menu", "pattern": "menu", "mapping": [{"status": "kept"}, {"status": "kept"}, {"status": "dropped"}],
     "regions": [{"kind": "actions", "actions": [{"label": "Orders", "opens": ["Order list"], "disabled": False}]}]},
    {"id": "F-002", "screen": "Order list", "pattern": "list", "mapping": [], "regions": []},
]}

MATRIX_HEADER = ["run_id", "app_id", "task_id", "workflow_id", "step", "user_action", "screen", "vba_event",
                 "processing", "data_target", "output", "evidence_ids"]

PROSE = {
    1: "# X1 - Phase 1: Data\n\nIntro prose, kept.\n\n## Findings\n\nHand-written findings.\n\n## Open Questions\n\nHand-written questions.\n\n## Evidence Register\n\nHand.\n",
    2: "# X1 - Phase 2: Screens\n\nIntro.\n\n## Screen Inventory\n\nHand inventory.\n\n## Questions\n\nHand.\n\n## Sources\n\nHand.\n",
    3: "# X1 - Phase 3: Logic\n\nIntro.\n\n## Rules\n\nHand.\n",
    4: "# X1 - Phase 4: Workflows\n\nIntro.\n\n## Workflow Map\n\nHand map.\n",
    5: "# X1 - Phase 5: Integration\n\nIntro.\n\n## Discrepancies\n\nHand.\n",
}
NAMES = {1: "Phase1_DataUnderstanding", 2: "Phase2_ScreenAnalysis", 3: "Phase3_LogicProcessing",
         4: "Phase4_WorkflowReconstruction", 5: "Phase5_DocumentIntegration"}


def put_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


def put_matrix(root: Path, rows: list[list[str]]) -> None:
    path = root / "output" / "X1_TraceabilityMatrix.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(MATRIX_HEADER)
        writer.writerows(rows)


def make(tmp_path: Path, *, phases=(1, 2, 3, 4, 5), queue=True, screens=True, matrix=True, evidence=True) -> Path:
    root = tmp_path / "app"
    (root / "input").mkdir(parents=True)
    out = root / "output"
    put_json(out / "registers" / "X1_Identifiers.json", IDENTIFIERS)
    if evidence:
        put_json(out / "registers" / "X1_Evidence.json", EVIDENCE)
    if queue:
        put_json(out / "registers" / "X1_DecisionQueue.json", QUEUE)
    if screens:
        put_json(out / "registers" / "X1_ScreenModel.json", SCREEN_MODEL)
        put_json(out / "registers" / "X1_ToBe.json", TO_BE)
    if matrix:
        put_matrix(root, [
            ["r", "X1", "t", "WF-001", "2", "Press import", "F-001 Main menu", "Click", "load the file", "Orders", "a batch", "X1-P4-DOC-001"],
            ["r", "X1", "t", "WF-001", "1", "Copy files", "—", "—", "—", "folder", "files ready", "X1-P4-DOC-001;X1-P1-CODE-001"],
        ])
    for phase in phases:
        (out / f"X1_{NAMES[phase]}_EN.md").write_text(PROSE[phase], encoding="utf-8", newline="\n")
    return root


def run(root: Path, *args: str, phase: str = "all") -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), "--app-root", str(root), "--phase", phase, *args],
                          capture_output=True, text=True, encoding="utf-8")


def doc(root: Path, phase: int) -> str:
    return (root / "output" / f"X1_{NAMES[phase]}_EN.md").read_bytes().decode("utf-8")


def block(text: str, name: str) -> str:
    match = re.search(rf"<!-- ak:facts {name} -->\n(.*?)\n<!-- /ak:facts -->", text, re.S)
    assert match, f"no block {name}"
    return match.group(1)


def outside(text: str) -> str:
    text = re.sub(r"\n?<!-- ak:facts [a-z]+ -->.*?<!-- /ak:facts -->\n?", "", text, flags=re.S)
    return re.sub(r"\n+## Generated facts\n*", "\n", text)


# ---------------------------------------------------------------- the blocks

def test_identifiers_by_namespace_with_the_decision_in_force(tmp_path: Path) -> None:
    root = make(tmp_path)
    assert run(root, "--write").returncode == 0
    body = block(doc(root, 1), "identifiers")
    assert body.startswith("> Generated by phase_facts.py from X1_Identifiers.json, X1_Evidence.json; do not edit - rerun it.")
    assert body.index("**OB - Technical observation**") < body.index("**RD - Risk - data and integrity**") < body.index("**Q - ")
    assert "| 1 | RD-01 | Keys are missing | HIGH | X1-P1-SCHEMA-001 | fix (X1-P5-TARGET-001) |" in body
    assert "| 1 | OB-01 | One batch at a time | X1-P1-CODE-001 | — |" in body        # no Severity column without a severity
    assert "Severity" not in body.split("**RD")[0]
    assert "| 1 | Q1 | Is the copy current? | — | — |" in body                  # open: no decision in force


def test_identifiers_link_evidence_the_document_registers(tmp_path: Path) -> None:
    root = make(tmp_path)
    path = root / "output" / f"X1_{NAMES[1]}_EN.md"
    path.write_text(PROSE[1] + '\n| <a id="ev-x1-p1-code-001"></a>X1-P1-CODE-001 | CODE |\n', encoding="utf-8", newline="\n")
    run(root, "--write", phase="1")
    body = block(doc(root, 1), "identifiers")
    assert "[X1-P1-CODE-001](#ev-x1-p1-code-001)" in body
    assert "[X1-P1-SCHEMA-001]" not in body


def test_open_items_say_what_they_block_and_proceed_on(tmp_path: Path) -> None:
    root = make(tmp_path)
    run(root, "--write", phase="1")
    body = block(doc(root, 1), "open")
    assert "| 1 | Q1 | Is the copy current? | RD-01 Keys are missing, object: Stores | AS-01 The copy is current | Redo the key check | Orders, Admin |" in body
    assert "| 2 | UK-L01 | Nobody knows | — | nothing: blocked until answered | — | Orders |" in body


def test_open_block_is_not_measured_without_a_queue_and_empty_for_a_phase_with_none(tmp_path: Path) -> None:
    root = make(tmp_path, queue=False)
    run(root, "--write", phase="1")
    assert block(doc(root, 1), "open").endswith("not measured: no decision queue; run `$ak decisions`")
    root2 = make(tmp_path / "b")
    run(root2, "--write", phase="3")
    assert "No item of phase 3 is open in the decision queue." in block(doc(root2, 3), "open")


def test_sources_count_classes_and_say_which_required_class_is_present(tmp_path: Path) -> None:
    root = make(tmp_path)
    run(root, "--write", phase="4")
    body = block(doc(root, 4), "sources")
    assert "| DOCUMENT | PDF | 1 |" in body
    assert "| CODE | required | no | yes | the phase cannot proceed |" in body
    assert "| DOCUMENT | one of DOCUMENT / INTERVIEW | yes | yes |" in body
    assert "| INTERVIEW | one of DOCUMENT / INTERVIEW | no | no |" in body


def test_workflows_draw_each_workflow_in_step_order_with_a_step_table(tmp_path: Path) -> None:
    root = make(tmp_path)
    run(root, "--write", phase="4")
    body = block(doc(root, 4), "workflows")
    assert "**WF-001** Import a batch" in body
    diagram = re.search(r"```mermaid\n(.*?)```", body, re.S).group(1)
    assert diagram.startswith("flowchart TD")
    assert diagram.index('"Copy files"') < diagram.index('"Press import"')       # step 1 before step 2
    assert "w1s1 --> w1s2" in diagram
    assert "—" not in diagram                                                   # blank cells are not nodes
    assert "| 1 | Copy files | — | — | — | folder | files ready | X1-P4-DOC-001, X1-P1-CODE-001 |" in body


def test_screens_table_and_navigation_from_the_entry_point(tmp_path: Path) -> None:
    root = make(tmp_path)
    run(root, "--write", phase="2")
    body = block(doc(root, 2), "screens")
    assert "| F-001 | Main menu | button 3, text 1 | menu | dropped 1, kept 2 |" in body
    assert "Entry point: F-001 Main menu" in body
    assert 'n0 -->|"Orders"| n1' in body
    assert "Every screen of the model is reached from the entry point." in body


def test_screens_without_navigation_say_so_in_one_line(tmp_path: Path) -> None:
    root = make(tmp_path)
    no_nav = json.loads(json.dumps(TO_BE))
    no_nav["screens"][0]["regions"] = []
    put_json(root / "output" / "registers" / "X1_ToBe.json", no_nav)
    run(root, "--write", phase="2")
    body = block(doc(root, 2), "screens")
    assert "no action opens another screen, so no map is drawn." in body
    assert "```mermaid" not in body


def test_a_declared_startup_form_is_the_entry_point_and_is_stated(tmp_path: Path) -> None:
    """The startup form is what Access opens, so it is the entry point when it has an action.

    Without a project context the block is exactly what it was, so a bundle made before
    2.34 does not turn a current block stale."""
    root = make(tmp_path)
    to_be = json.loads(json.dumps(TO_BE))
    # Two screens that open each other: no menu pattern, and either could be guessed.
    to_be["screens"][0]["pattern"] = "form"
    to_be["screens"][1]["regions"] = [{"kind": "actions", "actions": [
        {"label": "Back", "opens": ["Main menu"], "disabled": False}]}]
    put_json(root / "output" / "registers" / "X1_ToBe.json", to_be)
    bundle = root / ".ak" / "bundles" / "b1"
    put_json(bundle / "bundle.json", {})
    put_json(bundle / "databases" / "project-context.json", [
        {"database_id": "FRONT", "startup_form": "Order list", "autoexec_present": True},
        {"database_id": "BACK", "startup_form": "", "autoexec_present": False},
    ])
    run(root, "--write", phase="2")
    body = block(doc(root, 2), "screens")
    assert "Entry point: F-002 Order list (the database's startup form)" in body
    assert "- FRONT: startup form `Order list` = F-002; an AutoExec macro runs at open." in body
    assert "- BACK: no startup form declared; no AutoExec macro." in body

    (bundle / "databases" / "project-context.json").unlink()
    run(root, "--write", phase="2")
    body = block(doc(root, 2), "screens")
    assert "startup form" not in body and "Opened by the database itself" not in body


def test_entities_draw_declared_relationships_and_never_invent_one(tmp_path: Path) -> None:
    root = make(tmp_path)
    run(root, "--write", phase="1")
    assert "not measured: no relationship source exists" in block(doc(root, 1), "entities")
    assert "erDiagram" not in doc(root, 1)

    bundle = root / ".ak" / "bundles" / "b1"
    put_json(bundle / "bundle.json", {})
    put_json(bundle / "databases" / "declared-relationships.json",
             [{"from": "Orders.StoreCode", "to": "Stores.StoreCode", "enforced": True}])
    run(root, "--write", phase="1")
    body = block(doc(root, 1), "entities")
    assert "1 declared and 0 inferred" in body
    assert 'E1 }o--o{ E2 : "declared: StoreCode = StoreCode"' in body
    assert 'E1["Orders"]' in body and 'E2["Stores"]' in body


def test_a_bundle_that_declares_nothing_draws_nothing(tmp_path: Path) -> None:
    root = make(tmp_path)
    bundle = root / ".ak" / "bundles" / "b1"
    put_json(bundle / "bundle.json", {})
    put_json(bundle / "databases" / "declared-relationships.json", [])
    run(root, "--write", phase="1")
    assert "not measured: no relationship source exists" in block(doc(root, 1), "entities")


# ---------------------------------------------------------------- mermaid

HOSTILE = 'He said "hi" | <b>x</b> [a](b) {c} `g` #h %% end ' + BACKSLASH + "path"


def test_a_hostile_label_cannot_end_or_bend_a_quoted_label() -> None:
    label = pf.mermaid_label(HOSTILE, 200)
    inner = label[1:-1]
    assert label.startswith('"') and label.endswith('"')
    assert '"' not in inner and "|" not in inner and "<" not in inner and ">" not in inner
    assert "[" not in inner and "]" not in inner and "{" not in inner and "`" not in inner
    assert BACKSLASH not in inner and "%" not in inner
    assert "#quot;" in inner and "#124;" in inner and "#35;h" in inner
    assert "\n" not in pf.mermaid_label("two\nlines")


def test_hostile_text_in_the_matrix_stays_inside_the_diagram(tmp_path: Path) -> None:
    root = make(tmp_path)
    put_matrix(root, [["r", "X1", "t", "WF-001", "1", HOSTILE, "F-001", "Click", "a | b", "T", "o", "X1-P4-DOC-001"]])
    run(root, "--write", phase="4")
    body = block(doc(root, 4), "workflows")
    diagram = re.search(r"```mermaid\n(.*?)```", body, re.S).group(1)
    for line in diagram.splitlines():
        assert line.count('"') % 2 == 0, line
        assert line.count('"') <= 2, line
    assert "a \\| b" in body                                                    # a pipe in the step table is escaped


# ---------------------------------------------------------------- the files

def test_prose_is_untouched_byte_for_byte_and_a_second_write_changes_nothing(tmp_path: Path) -> None:
    root = make(tmp_path)
    original = {p: doc(root, p) for p in (1, 2, 3, 4, 5)}
    assert run(root, "--write").returncode == 0
    first = {p: doc(root, p) for p in (1, 2, 3, 4, 5)}
    for p in original:
        assert "<!-- ak:facts identifiers -->" in first[p]
        assert outside(first[p]).replace("\n\n\n", "\n\n") == original[p].replace("\n\n\n", "\n\n")
        for line in original[p].splitlines():
            assert line in first[p].splitlines()
    run(root, "--write")
    assert {p: doc(root, p) for p in first} == first
    assert run(root, "--check").returncode == 0


def test_check_writes_nothing_and_reports_missing_then_stale(tmp_path: Path) -> None:
    root = make(tmp_path)
    before = doc(root, 3)
    result = run(root, "--check", phase="3")
    assert result.returncode == 1
    assert "block identifiers missing" in result.stdout
    assert doc(root, 3) == before
    run(root, "--write", phase="3")
    path = root / "output" / f"X1_{NAMES[3]}_EN.md"
    path.write_bytes(doc(root, 3).replace("Orders are numbered", "Hand edited").encode("utf-8"))
    stale = run(root, "--check", phase="3")
    assert stale.returncode == 1 and "block identifiers stale" in stale.stdout
    run(root, "--write", phase="3")
    assert "Hand edited" not in doc(root, 3)
    assert run(root, "--check", phase="3").returncode == 0


def test_no_flag_reports_and_writes_nothing(tmp_path: Path) -> None:
    root = make(tmp_path)
    before = doc(root, 1)
    result = run(root, phase="1")
    assert result.returncode == 0 and "missing" in result.stdout
    assert doc(root, 1) == before


def test_blocks_are_placed_after_the_heading_that_names_them_never_the_title(tmp_path: Path) -> None:
    root = make(tmp_path)
    run(root, "--write", phase="1")
    lines = doc(root, 1).splitlines()
    assert lines.index("<!-- ak:facts identifiers -->") == lines.index("## Findings") + 2
    assert lines.index("<!-- ak:facts open -->") == lines.index("## Open Questions") + 2
    assert lines.index("<!-- ak:facts sources -->") == lines.index("## Evidence Register") + 2
    run(root, "--write", phase="2")
    lines = doc(root, 2).splitlines()
    assert lines.index("<!-- ak:facts screens -->") == lines.index("## Screen Inventory") + 2
    assert lines.index("# X1 - Phase 2: Screens") == 0                         # nothing went under the title


def test_a_block_without_a_matching_heading_goes_under_one_generated_heading(tmp_path: Path) -> None:
    root = make(tmp_path)
    run(root, "--write", phase="3")
    text = doc(root, 3)
    assert text.count("## Generated facts") == 1
    assert text.index("## Generated facts") > text.index("## Rules")
    for name in ("identifiers", "open", "sources"):
        assert text.index("## Generated facts") < text.index(f"<!-- ak:facts {name} -->")
    path = root / "output" / f"X1_{NAMES[3]}_EN.md"
    path.write_bytes(text.replace("<!-- ak:facts sources -->", "<!-- ak:facts sourcesx -->")
                     .replace("<!-- /ak:facts -->\n", "<!-- /ak:facts -->\n", 1).encode("utf-8"))
    # a heading inside a block or a code fence is not an anchor
    fenced = "# T\n\n```\n## Findings\n```\n\n## Other\n"
    path.write_text(fenced, encoding="utf-8", newline="\n")
    run(root, "--write", phase="3")
    assert doc(root, 3).startswith(fenced.rstrip("\n"))
    assert doc(root, 3).count("## Generated facts") == 1


def test_phase_all_covers_only_the_documents_present(tmp_path: Path) -> None:
    root = make(tmp_path, phases=(1, 4))
    result = run(root, "--check")
    files = {line.split(":")[0] for line in result.stdout.splitlines()}
    assert files == {f"X1_{NAMES[1]}_EN.md", f"X1_{NAMES[4]}_EN.md"}


def test_the_english_document_is_chosen_and_other_languages_are_left_alone(tmp_path: Path) -> None:
    root = make(tmp_path, phases=(3,))
    vi = root / "output" / f"X1_{NAMES[3]}_VI.md"
    vi.write_text(PROSE[3], encoding="utf-8", newline="\n")
    run(root, "--write", phase="3")
    assert "ak:facts" in doc(root, 3) and "ak:facts" not in vi.read_text(encoding="utf-8")


def test_json_summary_and_lf_only(tmp_path: Path) -> None:
    root = make(tmp_path)
    result = run(root, "--write", "--json")
    summary = json.loads(result.stdout)
    assert summary["mode"] == "write"
    assert {b["state"] for d in summary["documents"] for b in d["blocks"]} == {"inserted"}
    for p in (1, 2, 3, 4, 5):
        assert "\r" not in doc(root, p)
    assert "\r" not in SCRIPT.read_text(encoding="utf-8")
    assert "\r" not in Path(__file__).read_text(encoding="utf-8")


def test_a_crlf_document_keeps_its_line_endings(tmp_path: Path) -> None:
    root = make(tmp_path, phases=(3,))
    path = root / "output" / f"X1_{NAMES[3]}_EN.md"
    path.write_bytes(PROSE[3].replace("\n", "\r\n").encode("utf-8"))
    run(root, "--write", phase="3")
    raw = path.read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n")
    assert run(root, "--check", phase="3").returncode == 0


# ---------------------------------------------------------------- exit codes

def test_unusable_inputs_exit_two(tmp_path: Path) -> None:
    assert run(tmp_path / "nowhere").returncode == 2
    bare = tmp_path / "bare"
    (bare / "input").mkdir(parents=True)
    (bare / "output").mkdir()
    assert run(bare).returncode == 2                                            # no registers
    root = make(tmp_path / "a", phases=(1,))
    assert run(root, phase="4").returncode == 2                                 # no document for the phase
    assert run(root, phase="6").returncode == 2
    assert run(root, phase="x").returncode == 2
    assert run(make(tmp_path / "b", phases=()), phase="all").returncode == 2


def test_malformed_markers_exit_two_and_write_nothing(tmp_path: Path) -> None:
    root = make(tmp_path, phases=(3,))
    path = root / "output" / f"X1_{NAMES[3]}_EN.md"
    for broken in ("<!-- ak:facts open -->\nno close\n",
                   "<!-- ak:facts open -->\n<!-- ak:facts sources -->\n<!-- /ak:facts -->\n<!-- /ak:facts -->\n",
                   "<!-- /ak:facts -->\n",
                   "<!-- ak:facts open -->\n<!-- /ak:facts -->\n<!-- ak:facts open -->\n<!-- /ak:facts -->\n"):
        path.write_text(PROSE[3] + broken, encoding="utf-8", newline="\n")
        before = path.read_bytes()
        result = run(root, "--write", phase="3")
        assert result.returncode == 2 and result.stderr.startswith("error:")
        assert path.read_bytes() == before


# ---------------------------------------------------------------- what the other readers make of the blocks

def test_generated_tables_are_not_read_as_the_phases_decision_tables(tmp_path: Path) -> None:
    """`decision_queue.tables` reads a row opening with an identifier as the phase's own row, by column position."""
    import decision_queue as dq

    root = make(tmp_path)
    run(root, "--write", phase="1")
    text = doc(root, 1)
    for name in ("identifiers", "open"):
        for table in dq.tables(block(text, name)):
            assert all(row.identifier is None for row in table.rows), name


def test_the_facts_verb_is_wired_into_ak(tmp_path) -> None:
    import subprocess
    ak = Path(__file__).resolve().parents[1] / "scripts" / "ak.py"
    proc = subprocess.run([sys.executable, str(ak), "facts", "--app-root", str(tmp_path / "none"), "--phase", "1", "--check"],
                          capture_output=True, text=True, encoding="utf-8")
    assert proc.returncode == 2, proc.stdout + proc.stderr
    helped = subprocess.run([sys.executable, str(ak), "facts", "--help"], capture_output=True, text=True, encoding="utf-8")
    assert helped.returncode == 0 and "--phase" in helped.stdout
