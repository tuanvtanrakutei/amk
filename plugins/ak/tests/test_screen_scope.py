"""Stage 1 is computed, not written: what a screen has to cover, and gates G1 and G2 (A75, slice 4c).

Stage 1 was a business-flow document an agent wrote per screen, and gate G1 measured the copy.
Everything in it already exists in the extraction: workflows are `TraceabilityMatrix.csv` rows,
rules are `BR-` entries, legacy defects are risks with a Mitigation, and what is undecided is
the decision queue. `screen_scope.py` computes the scope from those, and G1 and G2 are read off
it. The tests are the ways that goes wrong:

  a rule or risk is linked to a screen it has nothing to do with, or to none it belongs to
  the screen name is matched loosely, so another screen's rules are planned against this one
  a gap is reported against a plan that covers it, or not reported against one that does not
  the script writes something, or reads a file it was not given

Run as a process, the way pre-flight runs it.
"""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE / "modernize" / "scripts" / "screen_scope.py"

SCREEN = "注文ファイル読込画面"
OTHER = "入庫検品リスト印刷画面"


def entry(eid: str, namespace: str, evidence: list[str], **extra: object) -> dict:
    return {"id": eid, "namespace": namespace, "phase": 3, "title": f"title of {eid}", "evidence_ids": evidence, **extra}


REGISTER = [
    entry("BR-ORD-01", "BR-", ["A99-P3-CODE-001"]),
    entry("BR-ORD-02", "BR-", ["A99-P3-CODE-001", "A99-P3-CODE-002"]),
    entry("BR-ORD-09", "BR-", ["A99-P2-UI-001"]),                       # the other screen's
    entry("BR-ORD-11", "BR-", ["A99-P3-CODE-001"], superseded_by="BR-ORD-01"),
    entry("RA-06", "RA-", ["A99-P3-CODE-001"], severity="HIGH"),
    entry("RW-02", "RW-", ["A99-P3-CODE-001"], severity="HIGH"),
    entry("RD-01", "RD-", ["A99-P1-SCHEMA-001"], severity="LOW"),        # linked to no screen
    entry("RA-10", "RA-", ["A99-P3-CODE-001"], severity="LOW", resolved_by="A99-P3-CODE-002"),
    entry("RW-09", "RW-", ["A99-P3-CODE-001"], severity="LOW"),
    entry("RW-08", "RW-", ["A99-P3-CODE-001"], severity="LOW"),
]
MATRIX = [
    {"workflow_id": "WF-001", "step": "1", "screen": SCREEN, "evidence_ids": "A99-P3-CODE-001"},
    {"workflow_id": "WF-001", "step": "2", "screen": SCREEN, "evidence_ids": "A99-P3-CODE-001, A99-P3-CODE-002"},
    {"workflow_id": "WF-002", "step": "1", "screen": OTHER, "evidence_ids": "A99-P2-UI-001"},
]
EVIDENCE = {"app_id": "A99", "items": [{"id": "A99-P3-CODE-001"}, {"id": "A99-P3-CODE-002"}, {"id": "A99-P2-UI-001"}]}


def qitem(eid: str, blocks: list[dict], *, posture: str = "PROCEEDS_ON_DEFAULT", bucket: str = "asking", **extra: object) -> dict:
    return {"id": eid, "kind": "FACT", "title": f"title of {eid}", "posture": posture, "bucket": bucket,
            "blocks": blocks, "default": None if posture == "BLOCKING" else {"id": "AS-01", "title": "x"}, "party": "常温庫", **extra}


F_SCREEN = {"id": "F-002", "title": SCREEN}
QUEUE = {"app_id": "A99", "counts": {}, "closed": [{"id": "RW-08", "disposition": "preserve"}],
         "items": [qitem("Q117", [{"id": "WF-001", "title": "import"}, F_SCREEN]),
                   qitem("UK-W04", [{"id": "WF-001", "title": "import"}]),
                   qitem("RA-06", [], bucket="settled", settled_by="P-1", disposition="fix")]}

PLAN = """# 注文ファイル読込画面

## 1. Evidence

BR-ORD-01 appears here, in prose, and that does not count as a mapping.

## 5. Legacy-To-New Mapping

| # | Rule | Legacy anchor | Status |
|---|---|---|---|
| 1 | BR-ORD-01 | x | implemented |
| 2 | BR-ORD-02 | y | planned |

### 5.1 Notes

BR-ORD-09 is another screen's and is cited here for no reason.

## 6. Gap Matrix

| Topic | Legacy | New | Status |
|---|---|---|---|
| Q117 which date | a | b | open |
| UK-W04 approval step | c | d | open |

## 7. Acceptance
"""


def workspace(tmp_path: Path, *, register: list[dict] | None = None, matrix: list[dict] | None = None,
              evidence: dict | None = ..., queue: dict | None = ...) -> Path:
    out = tmp_path / "output"
    out.mkdir()
    (out / "A99_Identifiers.json").write_text(json.dumps({"app_id": "A99", "entries": register or REGISTER}), encoding="utf-8")
    with (out / "A99_TraceabilityMatrix.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["workflow_id", "step", "screen", "evidence_ids"])
        writer.writeheader()
        writer.writerows(MATRIX if matrix is None else matrix)
    if evidence is ...:
        evidence = EVIDENCE
    if evidence is not None:
        (out / "A99_Evidence.json").write_text(json.dumps(evidence), encoding="utf-8")
    if queue is ...:
        queue = QUEUE
    if queue is not None:
        (out / "A99_DecisionQueue.json").write_text(json.dumps(queue, ensure_ascii=False), encoding="utf-8")
    return out


def run(*args: str | Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True, encoding="utf-8")


def report(out: Path, screen: str = SCREEN, *extra: str | Path) -> tuple[int, dict]:
    done = run("--ak", out, "--screen", screen, "--json", *extra)
    return done.returncode, (json.loads(done.stdout) if done.stdout.strip() else {})


# --- the scope ---------------------------------------------------------------------------------

def test_a_rule_belongs_to_a_screen_that_cites_the_evidence_it_cites(tmp_path: Path) -> None:
    _, data = report(workspace(tmp_path))
    rules = {r["id"]: r for r in data["scope"]["rules"]}
    assert set(rules) == {"BR-ORD-01", "BR-ORD-02"}
    assert rules["BR-ORD-02"]["through"] == ["A99-P3-CODE-001", "A99-P3-CODE-002"]


def test_another_screens_rule_and_a_superseded_rule_are_not_in_scope(tmp_path: Path) -> None:
    _, data = report(workspace(tmp_path))
    ids = {r["id"] for r in data["scope"]["rules"]}
    assert "BR-ORD-09" not in ids and "BR-ORD-11" not in ids
    assert data["scope"]["rules_in_register"] == 3          # the superseded one is not counted either


def test_a_risk_is_in_scope_while_open_and_not_once_resolved(tmp_path: Path) -> None:
    _, data = report(workspace(tmp_path))
    ids = {r["id"] for r in data["scope"]["risks"]}
    assert {"RA-06", "RW-02", "RW-09", "RW-08"} == ids      # RA-10 is resolved, RD-01 reaches no screen


def test_a_risks_disposition_is_read_from_the_queue(tmp_path: Path) -> None:
    _, data = report(workspace(tmp_path))
    state = {r["id"]: r["disposition"] for r in data["scope"]["risks"]}
    assert state["RA-06"] == "settled by P-1: fix"
    assert state["RW-08"] == "decided: preserve"
    assert state["RW-09"] == "not in the queue"


def test_without_a_queue_the_dispositions_say_so_and_nothing_fails(tmp_path: Path) -> None:
    code, data = report(workspace(tmp_path, queue=None))
    assert data["queue_present"] is False and code == 0
    assert {r["disposition"] for r in data["scope"]["risks"]} == {"no queue read"}


def test_the_report_says_how_many_screens_an_item_is_linked_to(tmp_path: Path) -> None:
    """A risk linked to most screens is a cross-cutting one the evidence cannot place on this
    screen in particular; on one application six risks reached 7 of 13 screens through one shared screenshot set."""
    shared = entry("RA-01", "RA-", ["A99-P3-CODE-001", "A99-P2-UI-001"], severity="HIGH")
    out = workspace(tmp_path, register=[*REGISTER, shared])
    _, data = report(out)
    risks = {r["id"]: r for r in data["scope"]["risks"]}
    assert risks["RA-06"]["screens"] == 1 and risks["RA-01"]["screens"] == 2
    assert data["scope"]["screens_in_matrix"] == 2
    done = run("--ak", out, "--screen", SCREEN)
    assert "(reaches 2 of 2 screens)" in done.stdout and "(reaches 1 of 2 screens)" in done.stdout


def test_workflows_and_their_steps_come_from_the_matrix(tmp_path: Path) -> None:
    _, data = report(workspace(tmp_path))
    assert data["scope"]["workflows"] == {"WF-001": 2} and data["scope"]["rows"] == 2


def test_the_screen_name_is_matched_exactly(tmp_path: Path) -> None:
    """Another screen's rows are not planned against this one, and a near miss is a finding."""
    out = workspace(tmp_path)
    _, data = report(out, OTHER)
    assert {r["id"] for r in data["scope"]["rules"]} == {"BR-ORD-09"}
    code, data = report(out, "注文ファイル読込")
    assert code == 1 and data["scope"]["rows"] == 0
    assert [f["gate"] for f in data["findings"]] == ["G1"]


def test_the_report_says_how_much_of_the_register_the_scope_is(tmp_path: Path) -> None:
    done = run("--ak", workspace(tmp_path), "--screen", SCREEN)
    assert "Business rules in scope: 2 of 3 in the register (placed by a person, or linked by evidence" in done.stdout


# --- G1 -----------------------------------------------------------------------------------------

def test_g1_names_evidence_the_matrix_cites_and_the_register_lacks(tmp_path: Path) -> None:
    short = {"app_id": "A99", "items": [{"id": "A99-P3-CODE-001"}]}
    code, data = report(workspace(tmp_path, evidence=short))
    assert code == 1 and data["scope"]["evidence_missing"] == ["A99-P3-CODE-002"]
    assert any(f["gate"] == "G1" and "A99-P3-CODE-002" in f["text"] for f in data["findings"])


def test_without_an_evidence_register_the_check_is_skipped_and_says_so(tmp_path: Path) -> None:
    done = run("--ak", workspace(tmp_path, evidence=None), "--screen", SCREEN)
    assert "no Evidence.json, so not checked" in done.stdout
    assert "G1" not in done.stdout.split("Findings")[-1]


def test_a_blocking_decision_that_names_the_screen_is_a_finding(tmp_path: Path) -> None:
    queue = {**QUEUE, "items": [*QUEUE["items"], qitem("Q5", [F_SCREEN], posture="BLOCKING", bucket="blocking")]}
    code, data = report(workspace(tmp_path, queue=queue))
    assert code == 1 and [f["gate"] for f in data["findings"]] == ["pre-flight"]


# --- G2 -----------------------------------------------------------------------------------------

def plan_file(tmp_path: Path, text: str = PLAN) -> Path:
    path = tmp_path / "plan.md"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_plan_that_maps_every_rule_and_cites_every_open_decision_passes(tmp_path: Path) -> None:
    code, data = report(workspace(tmp_path), SCREEN, "--plan", plan_file(tmp_path))
    assert code == 0 and data["findings"] == []
    assert data["plan"] == {"twin_draft": False, "mapping_section": True, "gap_section": True, "rules_uncovered": [], "decisions_uncited": []}


def test_a_rule_cited_only_in_prose_is_not_mapped(tmp_path: Path) -> None:
    text = PLAN.replace("| 2 | BR-ORD-02 | y | planned |\n", "")
    code, data = report(workspace(tmp_path), SCREEN, "--plan", plan_file(tmp_path, text))
    assert code == 1 and data["plan"]["rules_uncovered"] == ["BR-ORD-02"]


def test_a_rule_cited_under_a_subheading_of_the_mapping_section_is_mapped(tmp_path: Path) -> None:
    text = PLAN.replace("| 2 | BR-ORD-02 | y | planned |\n", "").replace("BR-ORD-09 is another", "BR-ORD-02 is mapped here; BR-ORD-09 is another")
    _, data = report(workspace(tmp_path), SCREEN, "--plan", plan_file(tmp_path, text))
    assert data["plan"]["rules_uncovered"] == []


def test_a_rule_cited_after_the_mapping_section_ends_does_not_count(tmp_path: Path) -> None:
    text = PLAN.replace("| 2 | BR-ORD-02 | y | planned |\n", "").replace("| Q117 which date |", "| BR-ORD-02 elsewhere | Q117 which date |")
    _, data = report(workspace(tmp_path), SCREEN, "--plan", plan_file(tmp_path, text))
    assert data["plan"]["rules_uncovered"] == ["BR-ORD-02"]


def test_a_decision_the_gap_matrix_leaves_out_is_a_finding(tmp_path: Path) -> None:
    text = PLAN.replace("| UK-W04 approval step | c | d | open |\n", "")
    code, data = report(workspace(tmp_path), SCREEN, "--plan", plan_file(tmp_path, text))
    assert code == 1 and data["plan"]["decisions_uncited"] == ["UK-W04"]
    assert any("UK-W04" in f["text"] for f in data["findings"])


def test_a_decision_cited_outside_the_gap_matrix_is_not_acknowledged(tmp_path: Path) -> None:
    text = PLAN.replace("| UK-W04 approval step | c | d | open |\n", "")
    text = text.replace("## 7. Acceptance", "## 7. Acceptance\n\nUK-W04 is discussed here.")
    _, data = report(workspace(tmp_path), SCREEN, "--plan", plan_file(tmp_path, text))
    assert data["plan"]["decisions_uncited"] == ["UK-W04"]


def test_a_decision_a_policy_settled_is_not_owed_a_row(tmp_path: Path) -> None:
    """RA-06 is settled by P-1; it is neither a Q nor a UK and the plan is not asked to cite it."""
    _, data = report(workspace(tmp_path), SCREEN, "--plan", plan_file(tmp_path))
    assert "RA-06" not in data["plan"]["decisions_uncited"]


def test_a_plan_with_no_mapping_or_no_gap_section_is_a_finding_for_each(tmp_path: Path) -> None:
    code, data = report(workspace(tmp_path), SCREEN, "--plan", plan_file(tmp_path, "# plan\n\nnothing here\n"))
    texts = [f["text"] for f in data["findings"] if f["gate"] == "G2"]
    assert code == 1 and any("Mapping section" in t for t in texts) and any("Gap Matrix section" in t for t in texts)


# --- inputs -------------------------------------------------------------------------------------

def test_a_directory_without_the_register_or_the_matrix_is_exit_2(tmp_path: Path) -> None:
    done = run("--ak", tmp_path, "--screen", SCREEN)
    assert done.returncode == 2 and "needs an Identifiers.json" in done.stderr


def test_a_plan_that_cannot_be_read_is_exit_2(tmp_path: Path) -> None:
    done = run("--ak", workspace(tmp_path), "--screen", SCREEN, "--plan", tmp_path / "missing.md")
    assert done.returncode == 2 and "cannot be read" in done.stderr


def test_two_registers_are_ambiguous_and_neither_is_read(tmp_path: Path) -> None:
    out = workspace(tmp_path)
    (out / "B77_Identifiers.json").write_text("{}", encoding="utf-8")
    done = run("--ak", out, "--screen", SCREEN)
    assert done.returncode == 2 and "more than one" in done.stderr


def test_the_script_writes_nothing(tmp_path: Path) -> None:
    out = workspace(tmp_path)
    plan = plan_file(tmp_path)
    before = {p.name: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    run("--ak", out, "--screen", SCREEN, "--plan", plan)
    assert {p.name: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


def test_the_production_name_survives_the_pipe(tmp_path: Path) -> None:
    done = run("--ak", workspace(tmp_path), "--screen", SCREEN)
    assert done.stdout.startswith(f"Scope of `{SCREEN}`")


# --- A82: broad evidence places nothing, and a person's placement decides --------------------

THIRD, FOURTH = "第三画面", "第四画面"
BROAD = "A99-P2-UI-ALL"                    # a whole export: three of four screens cite it
WIDE_MATRIX = [
    {"workflow_id": "WF-001", "step": "1", "screen": SCREEN, "evidence_ids": f"{BROAD}, A99-P3-CODE-001"},
    {"workflow_id": "WF-002", "step": "1", "screen": OTHER, "evidence_ids": f"{BROAD}, A99-P3-CODE-009"},
    {"workflow_id": "WF-003", "step": "1", "screen": THIRD, "evidence_ids": BROAD},
    {"workflow_id": "WF-004", "step": "1", "screen": FOURTH, "evidence_ids": "A99-P3-CODE-010"},
]
WIDE_REGISTER = [
    entry("F-002", "F-", [], title=SCREEN),
    entry("BR-X-01", "BR-", [BROAD]),                                    # only broad: cross-cutting
    entry("RA-20", "RA-", [BROAD, "A99-P3-CODE-009"], severity="LOW"),   # narrow says: the other screen
    entry("RA-21", "RA-", [BROAD, "A99-P3-CODE-001"], severity="LOW"),   # narrow says: this screen
    entry("RA-22", "RA-", [], severity="LOW", screens=["F-002"]),        # placed here, no evidence
    entry("RA-23", "RA-", ["A99-P3-CODE-001"], severity="LOW", screens=[f"object:{OTHER}"]),
]
WIDE_EVIDENCE = {"app_id": "A99", "items": [{"id": i} for i in
                                            (BROAD, "A99-P3-CODE-001", "A99-P3-CODE-009", "A99-P3-CODE-010")]}


def wide(tmp_path: Path, screen: str = SCREEN, *extra: str | Path) -> dict:
    tmp_path.mkdir(parents=True, exist_ok=True)
    out = workspace(tmp_path, register=WIDE_REGISTER, matrix=WIDE_MATRIX, evidence=WIDE_EVIDENCE, queue=None)
    return report(out, screen, *extra)[1]


def test_an_entry_linked_only_by_broad_evidence_is_cross_cutting_not_in_scope(tmp_path: Path) -> None:
    scope = wide(tmp_path)["scope"]
    assert "BR-X-01" not in {r["id"] for r in scope["rules"]}
    cross = {c["id"]: c for c in scope["cross_cutting"]}
    assert set(cross) == {"BR-X-01"} and cross["BR-X-01"]["screens"] == 3
    assert scope["broad_evidence"] == [BROAD] and scope["broad_threshold"] == 3


def test_narrow_evidence_says_where_an_entry_lives(tmp_path: Path) -> None:
    risks = {r["id"]: r for r in wide(tmp_path)["scope"]["risks"]}
    assert risks["RA-21"]["through"] == ["A99-P3-CODE-001"] and risks["RA-21"]["how"] == "evidence"
    assert "RA-20" not in risks, "its narrow evidence places it on another screen"
    assert "RA-20" not in {c["id"] for c in wide(tmp_path / "again")["scope"]["cross_cutting"]}


def test_a_placement_decides_alone(tmp_path: Path) -> None:
    here = {r["id"]: r for r in wide(tmp_path)["scope"]["risks"]}
    assert here["RA-22"]["how"] == "placed" and here["RA-22"]["through"] == ["F-002"]
    assert "RA-23" not in here, "placed on another screen, so shared evidence does not bring it here"
    there = {r["id"] for r in wide(tmp_path / "other", OTHER)["scope"]["risks"]}
    assert "RA-23" in there and "RA-22" not in there


def test_a_cross_cutting_rule_is_not_owed_a_mapping_row(tmp_path: Path) -> None:
    plan = tmp_path / "plan.md"
    plan.write_text("# x\n\n## Legacy-To-New Mapping\n\nnone\n\n## Gap Matrix\n\nnone\n", encoding="utf-8")
    data = wide(tmp_path / "ws", SCREEN, "--plan", plan)
    assert not [f for f in data["findings"] if "BR-X-01" in f["text"]]


def test_the_report_names_the_broad_evidence_and_how_to_place(tmp_path: Path) -> None:
    out = workspace(tmp_path, register=WIDE_REGISTER, matrix=WIDE_MATRIX, evidence=WIDE_EVIDENCE, queue=None)
    done = run("--ak", out, "--screen", SCREEN)
    assert "Cross-cutting, not placed on this screen: 1" in done.stdout
    assert BROAD in done.stdout and "$ak decisions --place" in done.stdout
    assert "(placed here by a person: F-002)" in done.stdout


def test_the_broad_threshold_is_half_the_screens_and_never_below_three() -> None:
    sys.path.insert(0, str(SCRIPT.parent))
    import screen_scope

    assert [screen_scope.broad_threshold(n) for n in (1, 2, 4, 6, 7, 13)] == [3, 3, 3, 3, 4, 7]


# --- a workspace's layout, its matrix cells, and what was decided (A102) ------------------------

def test_a_workspace_is_read_from_output_registers_and_its_cells_name_the_screen_by_f_id(tmp_path: Path) -> None:
    registers = tmp_path / "output" / "registers"
    registers.mkdir(parents=True)
    register = REGISTER + [entry("F-002", "F-", [], title=SCREEN), entry("F-006", "F-", [], title=OTHER)]
    (registers / "A99_Identifiers.json").write_text(json.dumps({"app_id": "A99", "entries": register}), encoding="utf-8")
    (registers / "A99_Evidence.json").write_text(json.dumps(EVIDENCE), encoding="utf-8")
    rows = [{**MATRIX[0], "screen": f"F-002 {SCREEN}"}, {**MATRIX[1], "screen": "F-002, F-006"}, MATRIX[2]]
    with (tmp_path / "output" / "A99_TraceabilityMatrix.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["workflow_id", "step", "screen", "evidence_ids"])
        writer.writeheader()
        writer.writerows(rows)
    code, data = report(tmp_path)
    assert code == 0, data
    assert data["scope"]["rows"] == 2
    assert {r["id"] for r in data["scope"]["rules"]} == {"BR-ORD-01", "BR-ORD-02"}


def test_a_decided_risk_stays_in_scope_with_its_decision(tmp_path: Path) -> None:
    evidence = {"app_id": "A99", "items": EVIDENCE["items"][:1] + [
        {"id": "A99-P3-CODE-002", "statement": "Disposition of RA-10: fix. Do what its Mitigation says."},
        EVIDENCE["items"][2]]}
    _, data = report(workspace(tmp_path, evidence=evidence))
    decided = {r["id"]: r for r in data["scope"]["decided_risks"]}
    assert decided["RA-10"]["decision"] == "Disposition of RA-10: fix. Do what its Mitigation says."
    assert "RA-10" not in {r["id"] for r in data["scope"]["risks"]}
    assert "Risks decided, which the plan implements: 1" in run("--ak", tmp_path / "output", "--screen", SCREEN).stdout


def test_the_cross_cutting_line_is_always_printed(tmp_path: Path) -> None:
    done = run("--ak", workspace(tmp_path), "--screen", SCREEN)
    assert done.returncode in (0, 1)
    assert "Cross-cutting: 0" in done.stdout or "Cross-cutting, not placed" in done.stdout


def test_an_empty_cross_cutting_list_says_zero(tmp_path: Path) -> None:
    matrix = [{"workflow_id": "WF-001", "step": "1", "screen": SCREEN, "evidence_ids": "A99-P3-CODE-001"}]
    done = run("--ak", workspace(tmp_path, matrix=matrix), "--screen", SCREEN)
    assert "- Cross-cutting: 0" in done.stdout


def test_queue_names_the_extraction_folder_too_and_a_relative_one_resolves_from_the_repo_root(tmp_path: Path) -> None:
    out = workspace(tmp_path)
    assert run("--queue", out, "--screen", SCREEN).stdout.startswith("Scope of")
    repo = tmp_path / "repo"
    (repo / "sub").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    out.rename(repo / "output")
    done = subprocess.run([sys.executable, str(SCRIPT), "--ak", "output", "--screen", SCREEN], cwd=repo / "sub",
                          capture_output=True, text=True, encoding="utf-8")
    assert done.stdout.startswith("Scope of"), done.stderr


# --- an unchecked twin draft ---------------------------------------------------------------------

DRAFT_MARKER = "<!-- ak:twin-draft from=screen-F009 -->\n"


def test_g2_fails_on_a_twin_draft_and_passes_once_the_marker_is_removed(tmp_path: Path) -> None:
    ws = workspace(tmp_path)
    code, data = report(ws, SCREEN, "--plan", plan_file(tmp_path, DRAFT_MARKER + PLAN))
    assert code == 1 and data["plan"]["twin_draft"] is True
    drafts = [f for f in data["findings"] if "twin" in f["text"]]
    assert len(drafts) == 1 and drafts[0]["gate"] == "G2" and drafts[0]["severity"] == "HIGH"
    code, data = report(ws, SCREEN, "--plan", plan_file(tmp_path))
    assert code == 0 and data["plan"]["twin_draft"] is False and data["findings"] == []


def test_the_marker_counts_as_first_line_after_blank_lines_and_a_bom_only(tmp_path: Path) -> None:
    ws = workspace(tmp_path)
    assert report(ws, SCREEN, "--plan", plan_file(tmp_path, "\n\n" + DRAFT_MARKER + PLAN))[0] == 1
    path = tmp_path / "bom.md"
    path.write_bytes(b"\xef\xbb\xbf" + (DRAFT_MARKER + PLAN).encode("utf-8"))
    assert report(ws, SCREEN, "--plan", path)[0] == 1
    # quoted further down, the text is just text
    assert report(ws, SCREEN, "--plan", plan_file(tmp_path, PLAN + "\n" + DRAFT_MARKER))[0] == 0


# --- the screen's outputs, from its form's definition in the bundle -------------------------------

REPORT_NAME = "rptDispatchList"
LITERAL_PRINT = f'Private Sub cmdPrint_Click()\n    DoCmd.OpenReport "{REPORT_NAME}", acViewPreview\nEnd Sub\n'
BUILT_PRINT = 'Private Sub cmdLabel_Click()\n    DoCmd.OpenReport "rptLabel" & Me.fraKind, acViewPreview\nEnd Sub\n'
OPENS_ONLY_A_FORM = 'Private Sub cmdBack_Click()\n    DoCmd.OpenForm "frmMenu"\nEnd Sub\n'


def bundle_with(tmp_path: Path, forms: list[dict] | None, files: dict[str, str] | None = None) -> Path:
    """A sealed bundle in the workspace layout `workspace()` sits in; `forms` None writes no form inventory."""
    (tmp_path / "input").mkdir(exist_ok=True)
    bundle = tmp_path / ".ak" / "bundles" / "b1"
    (bundle / "ui" / "forms").mkdir(parents=True)
    (bundle / "bundle.json").write_text("{}", encoding="utf-8")
    if forms is not None:
        (bundle / "ui" / "forms" / "inventory.json").write_text(json.dumps(forms, ensure_ascii=False), encoding="utf-8")
    for name, text in (files or {}).items():
        (bundle / "ui" / "forms" / name).write_text(text, encoding="utf-8")
    return bundle


def outputs(tmp_path: Path, forms: list[dict] | None | type(...), screen: str = SCREEN) -> dict:
    """The scope's `outputs` for a workspace holding a bundle of `forms` (`...`: no bundle at all)."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    out = workspace(tmp_path)
    if forms is not ...:
        bundle_with(tmp_path, forms)
    return report(out, screen)[1]["scope"]["outputs"]


def form(text: str | None, name: str = SCREEN) -> dict:
    return {"database_id": "db1", "name": name, **({} if text is None else {"text": text})}


def test_a_report_the_form_opens_by_a_literal_name_is_an_output(tmp_path: Path) -> None:
    found = outputs(tmp_path, [form(LITERAL_PRINT)])
    assert found["status"] == "found"
    assert found["items"] == [{"kind": "report", "name": REPORT_NAME, "how": "literal", "call": "DoCmd.OpenReport"}]
    text = run("--ak", tmp_path / "output", "--screen", SCREEN).stdout
    assert f"- Outputs: 1 report ({REPORT_NAME}, literal open call)" in text
    lines = text.splitlines()
    assert lines[lines.index(next(l for l in lines if l.startswith("- Traceability rows"))) + 1].startswith("- Outputs:")


def test_a_built_report_name_is_listed_as_written_and_marked_as_built(tmp_path: Path) -> None:
    found = outputs(tmp_path, [form(BUILT_PRINT)])
    assert found["status"] == "found"
    assert [(i["name"], i["how"]) for i in found["items"]] == [('"rptLabel" & Me.fraKind', "built")]
    text = run("--ak", tmp_path / "output", "--screen", SCREEN).stdout
    assert '"rptLabel" & Me.fraKind, name built at run time' in text


def test_a_literal_and_a_built_call_to_the_same_report_family_are_both_listed(tmp_path: Path) -> None:
    found = outputs(tmp_path, [form(LITERAL_PRINT + BUILT_PRINT)])
    assert sorted(i["how"] for i in found["items"]) == ["built", "literal"]


def test_a_commented_out_open_call_is_not_an_output(tmp_path: Path) -> None:
    found = outputs(tmp_path, [form(f"' DoCmd.OpenReport \"{REPORT_NAME}\"\n" + OPENS_ONLY_A_FORM)])
    assert found["status"] == "none"


def test_a_form_whose_definition_was_read_and_opens_no_report_says_none_and_not_unread(tmp_path: Path) -> None:
    found = outputs(tmp_path, [form(OPENS_ONLY_A_FORM)])
    assert found == {"status": "none", "reason": "", "detail": "", "items": []}
    line = next(l for l in run("--ak", tmp_path / "output", "--screen", SCREEN).stdout.splitlines()
                if l.startswith("- Outputs:"))
    assert line.startswith("- Outputs: none found in the form's own code or in the procedures it calls by name")
    # never a bare "none": it says what was not seen and where to look
    assert "not a statement that the screen outputs nothing" in line and "export-output --list" in line


def test_an_export_the_form_writes_is_an_output_and_an_import_is_not(tmp_path: Path) -> None:
    text = ('DoCmd.TransferText acExportDelim, "spec_x", "qryShipOut", "C:/example/out/ship.csv", True\n'
            'DoCmd.TransferText acImportDelim, "spec_y", "tblIn", "C:/example/in/order.csv", True\n'
            'DoCmd.TransferSpreadsheet acExport, 8, strQuery, "C:/example/out/stock.xls"\n')
    found = outputs(tmp_path, [form(text)])
    exports = {i["name"]: i for i in found["items"] if i["kind"] == "export"}
    assert set(exports) == {"qryShipOut", "strQuery"}
    assert exports["qryShipOut"]["how"] == "literal" and exports["qryShipOut"]["file"] == "ship.csv"
    assert exports["strQuery"]["how"] == "built"
    shown = run("--ak", tmp_path / "output", "--screen", SCREEN).stdout
    assert "2 exports (qryShipOut -> ship.csv, TransferText acExportDelim, literal call;" in shown
    assert "strQuery -> stock.xls, TransferSpreadsheet acExport, name built at run time" in shown


def test_a_definition_kept_in_a_file_beside_the_inventory_is_read(tmp_path: Path) -> None:
    out = workspace(tmp_path)
    bundle_with(tmp_path, [{"database_id": "db1", "name": SCREEN, "path": "screen.txt"}], {"screen.txt": LITERAL_PRINT})
    assert report(out)[1]["scope"]["outputs"]["status"] == "found"


def test_no_bundle_is_not_read_and_says_why(tmp_path: Path) -> None:
    found = outputs(tmp_path, ...)
    assert found["status"] == "not_read" and found["reason"] == "no_bundle" and found["items"] == []
    shown = run("--ak", tmp_path / "output", "--screen", SCREEN).stdout
    assert "- Outputs: not read (no acquisition bundle" in shown
    assert "Check the form's code by hand" in shown and "- Outputs: none" not in shown


def test_a_bundle_without_the_forms_definition_is_not_read(tmp_path: Path) -> None:
    for number, forms, reason in ((1, [form(None)], "no_definition"),                       # names only
                                  (2, [form(LITERAL_PRINT, name=OTHER)], "no_definition"),   # another form
                                  (3, [form("   \n")], "no_definition"),                     # blank text
                                  (4, None, "no_form_inventory")):
        found = outputs(tmp_path / str(number), forms)
        assert found["status"] == "not_read" and found["reason"] == reason, (number, found)
        assert found["items"] == [] and found["detail"]


def test_not_read_adds_no_finding_and_changes_no_exit_status(tmp_path: Path) -> None:
    for name in "abc":
        (tmp_path / name).mkdir()
    without = report(workspace(tmp_path / "a"))
    ws = workspace(tmp_path / "b")
    bundle_with(tmp_path / "b", [form(None)])
    unread = report(ws)
    ws = workspace(tmp_path / "c")
    bundle_with(tmp_path / "c", [form(LITERAL_PRINT)])
    read = report(ws)
    assert without[1]["scope"]["outputs"]["status"] == unread[1]["scope"]["outputs"]["status"] == "not_read"
    assert without[0] == unread[0] == read[0]
    assert without[1]["findings"] == unread[1]["findings"]


def test_the_bundle_is_found_from_the_workspace_and_from_its_output_folder(tmp_path: Path) -> None:
    ws = workspace(tmp_path)
    (ws / "registers").mkdir()
    for name in list(ws.iterdir()):
        if name.suffix == ".json":
            (ws / "registers" / name.name).write_bytes(name.read_bytes())
            name.unlink()
    bundle_with(tmp_path, [form(LITERAL_PRINT)])
    for ak in (tmp_path, ws):
        done = run("--ak", ak, "--screen", SCREEN, "--json")
        assert json.loads(done.stdout)["scope"]["outputs"]["status"] == "found", (ak, done.stderr)


def test_the_newest_bundle_is_the_one_read(tmp_path: Path) -> None:
    out = workspace(tmp_path)
    old = bundle_with(tmp_path, [form(LITERAL_PRINT)])
    newer = tmp_path / ".ak" / "bundles" / "b2"
    (newer / "ui" / "forms").mkdir(parents=True)
    (newer / "bundle.json").write_text("{}", encoding="utf-8")
    (newer / "ui" / "forms" / "inventory.json").write_text(json.dumps([form(OPENS_ONLY_A_FORM)]), encoding="utf-8")
    os.utime(old / "bundle.json", (1, 1))
    assert report(out)[1]["scope"]["outputs"]["status"] == "none"


def test_the_json_shape_of_outputs(tmp_path: Path) -> None:
    found = outputs(tmp_path, [form(LITERAL_PRINT + 'DoCmd.OutputTo acOutputQuery, "qryStock", acFormatXLS, "C:/example/out/s.xls"\n')])
    assert set(found) == {"status", "reason", "detail", "items"}
    kinds = {i["kind"]: i for i in found["items"]}
    assert set(kinds) == {"report", "export"}
    assert set(kinds["report"]) == {"kind", "name", "how", "call"}
    assert set(kinds["export"]) == {"kind", "name", "how", "call", "file"}
    assert kinds["export"]["call"] == "OutputTo acOutputQuery" and kinds["export"]["file"] == "s.xls"


# --- an export reached through a procedure the form's handler calls ---------------------------------

EXPORT_MODULE = (
    'Const OutPath = "C:/example/out/stock.xls"\n'
    'Public Sub WriteStock()\n'
    '    DoCmd.OpenQuery "qryBuildStock"\n'
    '    DoCmd.TransferSpreadsheet acExport, 8, "tblStock", OutPath, True\n'
    'End Sub\n'
    'Public Sub Tidy()\n'
    '    DoCmd.SetWarnings True\n'
    'End Sub\n')
CALLS_EXPORT = 'Private Sub cmdStock_Click()\n    WriteStock\nEnd Sub\n'
CALLS_NOTHING = 'Private Sub cmdStock_Click()\n    Tidy\nEnd Sub\n'
CALLS_QUALIFIED = 'Private Sub cmdStock_Click()\n    StockModule.WriteStock\nEnd Sub\n'


def scope_outputs(tmp_path: Path, forms: list[dict], modules: list[dict] | None = None) -> tuple[dict, str]:
    """The scope's `outputs` and its Outputs line for a bundle holding `forms` and VBA `modules`."""
    out = workspace(tmp_path)
    bundle = bundle_with(tmp_path, forms)
    if modules is not None:
        (bundle / "code" / "vba").mkdir(parents=True)
        (bundle / "code" / "vba" / "inventory.json").write_text(json.dumps(modules), encoding="utf-8")
    text = run("--ak", out, "--screen", SCREEN).stdout
    return report(out)[1]["scope"]["outputs"], next(l for l in text.splitlines() if l.startswith("- Outputs:"))


def test_an_export_a_handler_reaches_through_a_module_procedure_is_an_output(tmp_path: Path) -> None:
    found, line = scope_outputs(tmp_path, [form(CALLS_EXPORT)], [{"name": "StockModule", "text": EXPORT_MODULE}])
    assert found["status"] == "found"
    assert found["items"] == [{"kind": "export", "name": "tblStock", "how": "literal", "call": "TransferSpreadsheet",
                               "file": "stock.xls", "via": "cmdStock_Click"}]
    assert "1 export (tblStock -> stock.xls, TransferSpreadsheet, literal call, reached from cmdStock_Click)" in line


def test_a_handler_calling_a_procedure_that_exports_nothing_finds_none_and_names_the_ones_that_do(tmp_path: Path) -> None:
    found, line = scope_outputs(tmp_path, [form(CALLS_NOTHING)], [{"name": "StockModule", "text": EXPORT_MODULE}])
    assert found["status"] == "none" and found["items"] == []
    assert "1 exporting procedure(s) (WriteStock)" in found["detail"]
    assert "WriteStock" in line and "not a statement that the screen outputs nothing" in line


def test_a_call_the_reading_cannot_follow_is_not_taken_for_no_export(tmp_path: Path) -> None:
    found, line = scope_outputs(tmp_path, [form(CALLS_QUALIFIED)], [{"name": "StockModule", "text": EXPORT_MODULE}])
    assert found["status"] == "none"
    assert "qualified by a module name" in line and "export-output --list" in line
    assert "WriteStock" in found["detail"]


def test_a_handler_name_two_forms_share_does_not_hide_the_export(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    other = form(CALLS_NOTHING, name=OTHER)
    found, _line = scope_outputs(tmp_path / "a", [form(CALLS_EXPORT), other], [{"name": "StockModule", "text": EXPORT_MODULE}])
    assert [i["name"] for i in found["items"]] == ["tblStock"]
    swapped, _line = scope_outputs(tmp_path / "b", [form(CALLS_NOTHING), form(CALLS_EXPORT, name=OTHER)],
                                   [{"name": "StockModule", "text": EXPORT_MODULE}])
    assert swapped["status"] == "none"


def test_an_export_in_the_forms_own_text_is_listed_once_without_a_via(tmp_path: Path) -> None:
    text = 'Private Sub cmdStock_Click()\n    DoCmd.TransferSpreadsheet acExport, 8, "tblStock", "C:/example/out/stock.xls"\nEnd Sub\n'
    found, line = scope_outputs(tmp_path, [form(text)], [])
    assert [(i["name"], "via" in i) for i in found["items"]] == [("tblStock", False)]
    assert "reached from" not in line
