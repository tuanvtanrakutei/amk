"""Collecting a multi-screen batch: handoffs, scope, aggregation, exit status.

The batch folders are built by hand in the shared formats (batch.json, envelope-<group>.json,
handoffs/<screen_key>.json). Screen and group names are invented.
"""
from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPTS = PACKAGE / "modernize" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import collect_batch  # noqa: E402

STAGES = ["1", "2", "3a", "3b", "4a", "4b"]
GROUPS = {
    "order": [("OrderEntry", "order_entry"), ("OrderList", "order_list")],
    "stock": [("StockCheck", "stock_check")],
}
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


class Batch:
    def __init__(self, root: Path):
        self.repo = root.resolve() / "repo"
        self.docs = self.repo / "docs"
        self.dir = self.repo / ".ak" / "batches" / "B1"
        self.handoffs = self.dir / "handoffs"
        self.handoffs.mkdir(parents=True)
        self.docs.mkdir(parents=True, exist_ok=True)
        (self.docs / "Screens_Registry.md").write_text("| screen |\n|---|\n| OrderEntry |\n", encoding="utf-8", newline="\n")
        (self.docs / "Known_Issues.md").write_text("| # |\n|---|\n", encoding="utf-8", newline="\n")
        self.envelopes = {}
        for group, screens in GROUPS.items():
            self.envelopes[group] = self.envelope(group, screens)
            (self.dir / f"envelope-{group}.json").write_text(json.dumps(self.envelopes[group], indent=2),
                                                             encoding="utf-8")
        self.batch = {
            "version": 1, "batch_id": "B1", "created_by": "plan_batch.py", "repo": self.repo.as_posix(),
            "docs_dir": self.docs.as_posix(), "batch_dir": self.dir.as_posix(),
            "requested": [s for screens in GROUPS.values() for s, _ in screens],
            "groups": [{"id": g, "module": g, "screens": [s for s, _ in screens],
                        "envelope": f"envelope-{g}.json", "handoffs_dir": "handoffs"}
                       for g, screens in GROUPS.items()],
            "held": [], "group_stages": STAGES, "after_group": ["5", "owner_review"],
        }
        self.save_batch()

    def envelope(self, group: str, screens: list[tuple[str, str]]) -> dict:
        docs = self.docs.as_posix()
        write = []
        for screen, key in screens:
            write += [f"{docs}/Screen_plans/{screen}.md", f"{docs}/Coding_Records/{screen}.md",
                      f"{docs}/Test_Instruction/{screen}.md", f"{docs}/Test_Instruction/{key}/",
                      f"{docs}/Code_Review/{screen}.md", f"{docs}/Code_Review/{screen}.history.md"]
        write += [f"{self.repo.as_posix()}/backend/{group}/", f"{self.repo.as_posix()}/frontend/{group}/",
                  f"{self.handoffs.as_posix()}/"]
        return {"task_id": f"B1-GRP-{group}", "run_id": "B1", "role": "screen_group", "module": group,
                "screens": [{"screen": s, "screen_key": k} for s, k in screens],
                "screen_order": [s for s, _ in screens], "stages": STAGES, "stops_after": "4b",
                "write_paths": write,
                "forbidden_writes": [f"{docs}/Screens_Registry.md", f"{docs}/Known_Issues.md"]}

    def save_batch(self) -> None:
        (self.dir / "batch.json").write_text(json.dumps(self.batch, indent=2), encoding="utf-8")

    def handoff(self, screen: str, **override) -> dict:
        group, key = next((g, k) for g, screens in GROUPS.items() for s, k in screens if s == screen)
        data = {
            "screen": screen, "group": group, "stages_completed": list(STAGES),
            "artifacts_written": [f"{self.docs.as_posix()}/Screen_plans/{screen}.md",
                                  f"{self.repo.as_posix()}/backend/{group}/views.py"],
            "gate_verdicts": {"G1": "pass", "G2": "pass", "G3": "pass", "G4": "pass"},
            "commands_run": [{"command": "pytest", "result": "pass", "detail": "12 passed"}],
            "intended_registry_row": {"screen": screen, "status_be": "verified", "status_fe": "implemented"},
            "intended_issue_rows": [], "high_findings": [], "blockers": [], "sheet_path": None,
            "status": "complete",
        }
        data.update(override)
        self.put(key, data)
        return data

    def put(self, key: str, data) -> None:
        (self.handoffs / f"{key}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")

    def all_complete(self) -> None:
        for screens in GROUPS.values():
            for screen, _ in screens:
                self.handoff(screen)

    def run(self, *args: str, capsys=None):
        code = collect_batch.main(["--batch", str(self.dir), *args])
        return code, capsys.readouterr() if capsys else None


@pytest.fixture
def batch(tmp_path):
    return Batch(tmp_path)


def collect(batch: Batch, capsys, *args: str) -> tuple[int, dict]:
    code = collect_batch.main(["--batch", str(batch.dir), "--json", *args])
    out = capsys.readouterr().out
    return code, json.loads(out)


def kinds(report: dict) -> list[str]:
    return [b["kind"] for b in report["blockers"]]


def tree_state(root: Path) -> dict:
    return {str(p): (p.stat().st_mtime_ns, p.read_bytes()) for p in sorted(root.rglob("*")) if p.is_file()}


# --- the happy path -----------------------------------------------------------------------

def test_a_complete_batch_exits_0(batch, capsys):
    batch.all_complete()

    code, report = collect(batch, capsys)

    assert code == 0
    assert report["blockers"] == [] and report["high_findings"] == []
    assert [r["screen"] for r in report["ready_for_review"]] == ["OrderEntry", "OrderList", "StockCheck"]
    assert report["exit_code"] == 0
    assert "none blocks another" in report["closing"]


def test_the_page_lists_sections_in_the_documented_order(batch, capsys):
    batch.all_complete()

    code, out = batch.run(capsys=capsys)

    headings = [line for line in out.out.splitlines() if line.startswith("## ")]
    assert [h.split(" (")[0] for h in headings] == [
        "## Blockers", "## HIGH findings", "## UI sign-off", "## Ready for review",
        "## Intended registry rows", "## Intended issue rows", "## Intended records", "## Screens"]
    assert code == 0
    assert out.out.rstrip().splitlines()[-1].startswith("All 3 screen(s) are complete")


# --- handoffs -----------------------------------------------------------------------------

def test_a_missing_handoff_is_listed_first(batch, capsys):
    batch.all_complete()
    batch.handoff("StockCheck", status="blocked", blockers=["table not found"])
    (batch.handoffs / "order_list.json").unlink()

    code, report = collect(batch, capsys)

    assert code == 1
    assert kinds(report) == ["missing handoff", "blocked"]
    assert report["blockers"][0]["screen"] == "OrderList"
    assert "did not finish" in report["blockers"][0]["detail"]
    assert "OrderList" not in [r["screen"] for r in report["ready_for_review"]]


def test_a_blocked_screen_carries_its_reasons_and_is_not_ready(batch, capsys):
    batch.all_complete()
    batch.handoff("OrderList", status="blocked", blockers=["table map lacks orders", "no evidence for step 3"],
                  stages_completed=["1", "2"])

    code, report = collect(batch, capsys)

    assert code == 1
    blocked = [b for b in report["blockers"] if b["kind"] == "blocked"]
    assert blocked[0]["detail"] == "table map lacks orders; no evidence for step 3"
    assert [r["screen"] for r in report["ready_for_review"]] == ["OrderEntry", "StockCheck"]
    assert "2 screen(s) are green and can go on independently" in report["closing"]


def test_a_partial_screen_is_a_blocker(batch, capsys):
    batch.all_complete()
    batch.handoff("StockCheck", status="partial", stages_completed=["1", "2", "3a"])

    code, report = collect(batch, capsys)

    assert code == 1
    assert kinds(report) == ["partial"]


def test_an_invalid_handoff_is_a_blocker_not_a_crash(batch, capsys):
    batch.all_complete()
    bad = batch.handoff("OrderEntry")
    del bad["gate_verdicts"]
    bad["status"] = "done"
    batch.put("order_entry", bad)
    (batch.handoffs / "order_list.json").write_text("{not json", encoding="utf-8")
    other = batch.handoff("StockCheck")
    other["screen"] = "SomethingElse"
    batch.put("stock_check", other)
    batch.put("not_a_screen", {"screen": "X"})

    code, report = collect(batch, capsys)

    assert code == 1
    assert kinds(report).count("invalid handoff") == 4
    details = " | ".join(b["detail"] for b in report["blockers"])
    assert "missing required key 'gate_verdicts'" in details
    assert "'done' is not one of" in details
    assert "not readable JSON" in details
    assert "names screen 'SomethingElse', expected 'StockCheck'" in details
    assert "not_a_screen.json: names no screen of this batch" in details


def test_complete_must_have_reached_stops_after(batch, capsys):
    batch.all_complete()
    batch.handoff("StockCheck", stages_completed=["1", "2", "3a"])

    code, report = collect(batch, capsys)

    assert code == 1
    assert "stops_after '4b' is not in stages_completed" in report["blockers"][0]["detail"]


def test_a_handoff_naming_another_group_is_invalid(batch, capsys):
    batch.all_complete()
    batch.handoff("StockCheck", group="order")

    code, report = collect(batch, capsys)

    assert code == 1
    assert "names group 'order', expected 'stock'" in report["blockers"][0]["detail"]


def test_held_screens_from_the_batch_are_blockers_with_their_reasons(batch, capsys):
    batch.all_complete()
    batch.batch["held"] = [{"screen": "ShelfAudit", "reason": "unregistered"}]
    batch.batch["requested"].append("ShelfAudit")
    batch.save_batch()

    code, report = collect(batch, capsys)

    assert code == 1
    assert report["blockers"] == [{"kind": "held", "screen": "ShelfAudit", "group": None, "detail": "unregistered"}]
    assert [r["screen"] for r in report["ready_for_review"]] == ["OrderEntry", "OrderList", "StockCheck"]


def test_a_requested_screen_that_is_neither_grouped_nor_held_is_flagged(batch, capsys):
    batch.all_complete()
    batch.batch["requested"].append("Vanished")
    batch.save_batch()

    code, report = collect(batch, capsys)

    assert code == 1
    assert kinds(report) == ["unplanned"]


# --- aggregation --------------------------------------------------------------------------

def test_high_findings_are_numbered_across_groups(batch, capsys):
    batch.all_complete()
    batch.handoff("StockCheck", status="partial", stages_completed=["1", "2"], high_findings=[
        {"gate": "G2", "detail": "rounding differs from legacy", "options": ["keep legacy", "round half up"]}])
    batch.handoff("OrderEntry", high_findings=[
        {"gate": "G1", "detail": "an unmapped column", "options": ["drop it"]},
        {"gate": "G3", "detail": "a second finding", "options": []}])

    code, report = collect(batch, capsys)

    assert code == 1
    assert [(f["n"], f["screen"], f["group"], f["gate"]) for f in report["high_findings"]] == [
        (1, "OrderEntry", "order", "G1"), (2, "OrderEntry", "order", "G3"), (3, "StockCheck", "stock", "G2")]
    assert report["high_findings"][2]["options"] == ["keep legacy", "round half up"]
    assert "OrderEntry" not in [r["screen"] for r in report["ready_for_review"]]
    page = collect_batch.render(report)
    assert "1. OrderEntry (order), G1: an unmapped column" in page
    assert "   - option: round half up" in page


def test_a_high_finding_alone_makes_the_exit_1(batch, capsys):
    batch.all_complete()
    batch.handoff("OrderList", high_findings=[{"gate": "G2", "detail": "d", "options": ["a"]}])

    code, report = collect(batch, capsys)

    assert code == 1
    assert report["blockers"] == []


def test_a_sheet_is_listed_and_marks_the_screen_after_sign_off(batch, capsys):
    batch.all_complete()
    sheet = (batch.docs / "Test_Instruction" / "order_entry" / "ui-sheet.md").as_posix()
    batch.handoff("OrderEntry", sheet_path=sheet)

    code, report = collect(batch, capsys)

    assert code == 0
    assert report["ui_sign_off"] == [{"screen": "OrderEntry", "group": "order", "sheet_path": sheet}]
    ready = {r["screen"]: r["after_sign_off"] for r in report["ready_for_review"]}
    assert ready == {"OrderEntry": True, "OrderList": False, "StockCheck": False}
    assert f"- OrderEntry (order): {sheet}" in collect_batch.render(report)


def test_intended_rows_pass_through_tagged_with_the_screen(batch, capsys):
    batch.all_complete()
    issue = {"type": "legacy-bug", "title": "double rounding", "affects": "OrderEntry", "severity": "medium"}
    batch.handoff("OrderEntry", intended_issue_rows=[issue])

    code, report = collect(batch, capsys)

    assert report["intended_issue_rows"] == [{"screen": "OrderEntry", "group": "order", "row": issue}]
    assert {r["screen"] for r in report["intended_registry_rows"]} == {"OrderEntry", "OrderList", "StockCheck"}
    assert report["intended_registry_rows"][0]["row"] == {
        "screen": "OrderEntry", "status_be": "verified", "status_fe": "implemented"}


def test_a_null_registry_row_is_allowed_and_skipped(batch, capsys):
    batch.all_complete()
    batch.handoff("OrderList", intended_registry_row=None, status="blocked", blockers=["x"])

    code, report = collect(batch, capsys)

    assert "OrderList" not in [r["screen"] for r in report["intended_registry_rows"]]
    assert kinds(report) == ["blocked"]


def test_nothing_ready_says_so(batch, capsys):
    for screens in GROUPS.values():
        for screen, _ in screens:
            batch.handoff(screen, status="blocked", blockers=["x"])

    code, report = collect(batch, capsys)

    assert report["closing"].startswith("No screen is ready")


# --- scope --------------------------------------------------------------------------------

def test_an_artifact_outside_the_groups_write_paths_is_a_scope_violation(batch, capsys):
    batch.all_complete()
    batch.handoff("StockCheck", artifacts_written=[f"{batch.repo.as_posix()}/backend/order/views.py"])
    batch.handoff("OrderList", artifacts_written=[f"{batch.repo.as_posix()}/backend/order/views.py",
                                                  f"{batch.docs.as_posix()}/Test_Instruction/order_list/shot.png"])

    code, report = collect(batch, capsys)

    assert code == 1
    assert [(b["kind"], b["screen"]) for b in report["blockers"]] == [("scope violation", "StockCheck")]
    assert "outside the group's write_paths" in report["blockers"][0]["detail"]
    assert "StockCheck" not in [r["screen"] for r in report["ready_for_review"]]


def test_a_forbidden_path_is_named_as_forbidden(batch, capsys):
    batch.all_complete()
    batch.handoff("OrderEntry", artifacts_written=[(batch.docs / "Screens_Registry.md").as_posix()])

    code, report = collect(batch, capsys)

    assert code == 1
    assert "a forbidden path" in report["blockers"][0]["detail"]


def test_handoff_paths_may_be_windows_style_relative_and_any_case_on_windows(batch, capsys):
    batch.all_complete()
    docs_relative = "Screen_plans/OrderEntry.md"
    repo_relative = "docs\\Coding_Records\\OrderList.md"
    batch.handoff("OrderEntry", artifacts_written=[docs_relative, str(batch.docs / "Screen_plans" / "OrderEntry.md")])
    batch.handoff("OrderList", artifacts_written=[repo_relative])

    code, report = collect(batch, capsys)

    assert code == 0, report["blockers"]


def test_a_folder_artifact_is_inside_a_folder_entry(batch, capsys):
    batch.all_complete()
    batch.handoff("OrderEntry", artifacts_written=[f"{batch.docs.as_posix()}/Test_Instruction/order_entry/"])

    code, report = collect(batch, capsys)

    assert code == 0


def git_init(batch: Batch) -> None:
    """A repo whose base commit holds the registry, the issue log and .gitignore, as a real project's would."""
    repo = str(batch.repo)
    subprocess.run(["git", "init", "-q", repo], check=True)
    (batch.repo / ".gitignore").write_text(".ak/\nignored/\n", encoding="utf-8", newline="\n")
    subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
    subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.com",
                    "commit", "-q", "-m", "base"], check=True)


def touch(path: Path, text: str = "x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


@needs_git
def test_git_status_catches_a_change_outside_every_groups_paths(batch, capsys):
    batch.all_complete()
    git_init(batch)
    touch(batch.repo / "backend" / "order" / "views.py")        # reported by the handoff
    touch(batch.repo / "frontend" / "stock" / "page.tsx")        # inside, not reported: info
    touch(batch.repo / "shared" / "settings.py")                 # inside no group's paths
    touch(batch.repo / "ignored" / "cache.bin")                  # git ignores it
    touch(batch.dir / "logs" / "order.json")                     # the batch folder itself

    code, report = collect(batch, capsys, "--repo", str(batch.repo))

    assert code == 1
    violations = [b for b in report["blockers"] if b["kind"] == "scope violation"]
    assert [v["detail"] for v in violations] == ["shared/settings.py: changed outside every group's write_paths"]
    assert violations[0]["screen"] is None
    assert report["unreported_changes"] == [{"path": "frontend/stock/page.tsx", "groups": ["stock"]}]
    assert "A change outside every group's write_paths is tied to no screen" in report["closing"]


@needs_git
def test_an_unreported_change_is_info_only(batch, capsys):
    batch.all_complete()
    git_init(batch)
    touch(batch.repo / "frontend" / "order" / "page.tsx")
    touch(batch.docs / "Code_Review" / "OrderEntry.history.md")

    code, report = collect(batch, capsys, "--repo", str(batch.repo))

    assert code == 0
    assert report["blockers"] == []
    assert [u["path"] for u in report["unreported_changes"]] == [
        "docs/Code_Review/OrderEntry.history.md", "frontend/order/page.tsx"]
    assert "## Unreported changes (info)" in collect_batch.render(report)


@needs_git
def test_git_status_flags_a_change_to_the_registry(batch, capsys):
    batch.all_complete()
    git_init(batch)
    with (batch.docs / "Screens_Registry.md").open("a", encoding="utf-8", newline="\n") as handle:
        handle.write("| OrderList |\n")
    (batch.docs / "Known_Issues.md").unlink()

    code, report = collect(batch, capsys, "--repo", str(batch.repo))

    assert code == 1
    details = [b["detail"] for b in report["blockers"]]
    assert details == ["docs/Known_Issues.md: a forbidden path changed (the parent writes it)",
                       "docs/Screens_Registry.md: a forbidden path changed (the parent writes it)"]


@needs_git
def test_a_reported_change_is_neither_a_violation_nor_unreported(batch, capsys):
    batch.all_complete()
    git_init(batch)
    touch(batch.repo / "backend" / "order" / "views.py")
    touch(batch.docs / "Screen_plans" / "OrderEntry.md")

    code, report = collect(batch, capsys, "--repo", str(batch.repo))

    assert code == 0, report["blockers"]
    assert report["unreported_changes"] == []


def test_a_repo_that_is_not_git_is_unusable(batch, tmp_path, capsys):
    batch.all_complete()
    plain = tmp_path / "plain"
    plain.mkdir()

    code = collect_batch.main(["--batch", str(batch.dir), "--repo", str(plain)])

    assert code == 2
    assert "not a git repository" in capsys.readouterr().err


# --- unusable input -----------------------------------------------------------------------

def test_no_batch_json_exits_2(tmp_path, capsys):
    code = collect_batch.main(["--batch", str(tmp_path)])

    assert code == 2
    assert "batch.json not found" in capsys.readouterr().err


def test_unreadable_json_exits_2(batch, capsys):
    (batch.dir / "batch.json").write_text("{oops", encoding="utf-8")
    assert collect_batch.main(["--batch", str(batch.dir)]) == 2

    batch.save_batch()
    (batch.dir / "envelope-stock.json").write_text("[", encoding="utf-8")
    assert collect_batch.main(["--batch", str(batch.dir)]) == 2
    assert "envelope of group stock unreadable" in capsys.readouterr().err


# --- writing ------------------------------------------------------------------------------

def test_nothing_is_written_without_write(batch, capsys):
    batch.all_complete()
    before = tree_state(batch.repo)

    batch.run(capsys=capsys)
    batch.run("--json", capsys=capsys)

    assert tree_state(batch.repo) == before
    assert not (batch.dir / "report.md").exists()


def test_write_makes_report_md_and_json_and_leaves_everything_else(batch, capsys):
    batch.all_complete()
    before = tree_state(batch.repo)

    code, out = batch.run("--write", capsys=capsys)

    assert code == 0
    after = tree_state(batch.repo)
    assert set(after) - set(before) == {str(batch.dir / "report.md"), str(batch.dir / "report.json")}
    assert {k: v for k, v in after.items() if k in before} == before      # registry and issue log untouched
    on_disk = json.loads((batch.dir / "report.json").read_text(encoding="utf-8"))
    assert on_disk["batch_id"] == "B1" and on_disk["exit_code"] == 0
    assert (batch.dir / "report.md").read_text(encoding="utf-8") == out.out
    assert not list(batch.dir.glob("*.tmp"))


def test_the_report_is_deterministic_and_lf_only(batch, capsys):
    batch.all_complete()
    batch.handoff("OrderEntry", high_findings=[{"gate": "G2", "detail": "d", "options": ["a", "b"]}])

    batch.run("--write", capsys=capsys)
    first = {n: (batch.dir / n).read_bytes() for n in ("report.md", "report.json")}
    batch.run("--write", capsys=capsys)
    second = {n: (batch.dir / n).read_bytes() for n in ("report.md", "report.json")}

    assert first == second
    assert all(b"\r" not in data for data in first.values())
    assert b"\r" not in (SCRIPTS / "collect_batch.py").read_bytes()
    assert b"\r" not in (PACKAGE / "schemas" / "screen-handoff.schema.json").read_bytes()


def test_the_cli_exit_status_matches(batch):
    batch.all_complete()
    cmd = [sys.executable, str(SCRIPTS / "collect_batch.py"), "--batch", str(batch.dir)]
    assert subprocess.run(cmd, capture_output=True).returncode == 0

    batch.handoff("OrderEntry", status="blocked", blockers=["x"])
    assert subprocess.run(cmd, capture_output=True).returncode == 1

    assert subprocess.run([*cmd[:2], "--batch", str(batch.dir / "nowhere")], capture_output=True).returncode == 2


# --- the schema ---------------------------------------------------------------------------

def good_handoff() -> dict:
    return {
        "screen": "S", "group": "g", "stages_completed": ["1", "2"], "artifacts_written": ["a/b.md"],
        "gate_verdicts": {"G1": "pass", "G4": "not_reached"},
        "commands_run": [{"command": "pytest", "result": "fail"}],
        "intended_registry_row": {"screen": "S", "status_be": "x", "status_fe": "y", "extra": 1},
        "intended_issue_rows": [{"type": "t", "title": "x", "affects": "S", "severity": "low"}],
        "high_findings": [{"gate": "G2", "detail": "d", "options": ["a"]}],
        "blockers": [], "sheet_path": None, "status": "partial",
    }


def mutations() -> list[dict]:
    cases = [good_handoff()]
    for key in good_handoff():
        broken = good_handoff()
        del broken[key]
        cases.append(broken)

    def with_(**changes):
        data = good_handoff()
        data.update(changes)
        return data

    cases += [
        with_(status="done"), with_(screen=""), with_(screen=5), with_(stages_completed=["4"]),
        with_(stages_completed="1"), with_(gate_verdicts={"G1": "maybe"}), with_(gate_verdicts=[]),
        with_(commands_run=[{"command": "x", "result": "ok"}]), with_(commands_run=[{"result": "pass"}]),
        with_(intended_registry_row={"status_be": "x"}), with_(intended_registry_row="row"),
        with_(intended_issue_rows=[{"type": "t"}]), with_(high_findings=[{"gate": "G2"}]),
        with_(high_findings=[{"gate": "G2", "detail": "d", "options": "a"}]),
        with_(sheet_path="sheets/x.md"), with_(sheet_path=7), with_(blockers=[1]),
        with_(artifacts_written=[""]), with_(extra_key=True), "not an object", None, [],
    ]
    return cases


@pytest.mark.parametrize("case", mutations())
def test_the_builtin_validator_agrees_with_jsonschema(case):
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((PACKAGE / "schemas" / "screen-handoff.schema.json").read_text(encoding="utf-8"))

    expected = jsonschema.Draft202012Validator(schema).is_valid(case)
    ours = not collect_batch.validate(copy.deepcopy(case), schema)

    assert ours == expected


def test_the_good_handoff_validates():
    schema = json.loads((PACKAGE / "schemas" / "screen-handoff.schema.json").read_text(encoding="utf-8"))

    assert collect_batch.validate(good_handoff(), schema) == []


# --- intended_records ---------------------------------------------------------------------

ADR_CMD = "adr.py record --docs docs --id D-1 --kind default --screens order_entry --question q --answer a"
ERR_CMD = "errata.py record --docs docs --id ERR-order_entry-1 --screen order_entry --extraction-id X1"


def test_intended_records_are_grouped_by_screen_with_decisions_before_errata(batch, capsys):
    batch.all_complete()
    batch.handoff("OrderList", intended_records=[
        "errata.py record --docs docs --id ERR-order_list-1 --screen order_list --extraction-id X2",
        "python ${CLAUDE_PLUGIN_ROOT}/modernize/scripts/adr.py record --docs docs --id D-2 --kind design "
        "--screens order_list,order_entry --question q --answer a"])
    batch.handoff("OrderEntry", intended_records=[ERR_CMD, ADR_CMD])

    code, report = collect(batch, capsys)

    assert code == 0 and report["blockers"] == []
    assert [(r["screen"], r["script"]) for r in report["intended_records"]] == [
        ("OrderEntry", "adr"), ("OrderEntry", "errata"), ("OrderList", "adr"), ("OrderList", "errata")]
    page = collect_batch.render(report)
    assert page.index("### OrderEntry (order)") < page.index(f"`{ADR_CMD}`") < page.index(f"`{ERR_CMD}`")
    assert page.index("### OrderList (order)") > page.index(f"`{ERR_CMD}`")


def test_no_intended_records_prints_none(batch, capsys):
    batch.all_complete()

    _, report = collect(batch, capsys)

    assert report["intended_records"] == []
    assert "## Intended records" in collect_batch.render(report)


@pytest.mark.parametrize("command, why", [
    ("rm -rf docs", "not an `adr.py record`"),
    ("adr.py decide --docs docs --adr ADR-1 --status accepted --by x", "not an `adr.py record`"),
    ("errata.py apply --docs docs", "not an `adr.py record`"),
    ("adr.py record --docs docs --id D-1 --kind default --screens elsewhere --question q --answer a",
     "elsewhere, not a screen of this batch"),
    ("adr.py record --docs docs --id D-1 --kind default --screens all --question q --answer a",
     "all, not a screen of this batch"),
    ("errata.py record --docs docs --id E-1 --extraction-id X", "names no screen key"),
    ("errata.py record --docs docs --screen 'order_entry", "names no screen key"),
])
def test_a_malformed_record_is_a_blocker_and_is_not_listed(batch, capsys, command, why):
    batch.all_complete()
    batch.handoff("OrderEntry", intended_records=[command, ADR_CMD])

    code, report = collect(batch, capsys)

    assert code == 1
    assert kinds(report) == ["invalid record"]
    blocker = report["blockers"][0]
    assert blocker["screen"] == "OrderEntry" and why in blocker["detail"]
    assert [r["command"] for r in report["intended_records"]] == [ADR_CMD]   # the valid one still lists


def test_intended_records_of_the_wrong_shape_are_blockers(batch, capsys):
    batch.all_complete()
    batch.handoff("OrderEntry", intended_records="adr.py record --screens order_entry")
    batch.handoff("OrderList", intended_records=[42, ""])

    code, report = collect(batch, capsys)

    assert code == 1 and kinds(report) == ["invalid record"] * 3
    assert report["intended_records"] == []
    assert "not a list" in report["blockers"][0]["detail"]


def test_a_screen_name_is_as_good_as_its_key_in_a_record(batch, capsys):
    batch.all_complete()
    batch.handoff("OrderEntry", intended_records=["errata.py record --docs docs --screen OrderEntry --id E-1"])

    code, report = collect(batch, capsys)

    assert code == 0 and len(report["intended_records"]) == 1


def test_collecting_runs_no_record_command(batch, capsys, tmp_path):
    marker = tmp_path / "ran"
    batch.all_complete()
    batch.handoff("OrderEntry", intended_records=[f"adr.py record --screens order_entry --id {marker}"])

    collect(batch, capsys)

    assert not marker.exists() and not list(tmp_path.rglob("register.json"))
