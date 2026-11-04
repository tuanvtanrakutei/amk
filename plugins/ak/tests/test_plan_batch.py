"""plan_batch.py partitions a batch into module groups and writes the envelopes (A125).

The rules under test are deterministic ones, each of which was a paragraph the parent used to apply by
hand: group by module, merge only what the parent declares, hold what cannot be planned instead of
guessing, derive every write path from the registry and PROJECT_CONFIG.md, refuse when git would track
the batch folder. The project is invented: a temp git repository with a registry and a config built
from the templates' real table shapes.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE / "modernize" / "scripts" / "plan_batch.py"
TEMPLATES = PACKAGE / "modernize" / "templates"
sys.path.insert(0, str(SCRIPT.parent))

import plan_batch  # noqa: E402

ENTRY, LIST, STOCK, ITEM, REPORT = "OrderEntry", "OrderList", "StockView", "ItemMaster", "Report"
JAPANESE = "\u53d7\u6ce8\u5165\u529b"

REGISTRY = """# Screens Registry

## Identifier Definitions

| Column | Source | Used where |
|---|---|---|
| `screen` | name | file name |
| `status_be` | state | modes |

## Active Screens

| # | screen | screen_key | url_segment | module | module_prefix | fe_route | priority | status_be | status_fe |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `OrderList` | `order-list` | `order-list` | `orders` | `orders/` | `/app/order-list` | 2 | `not_started` | `not_started` |
| 2 | `OrderEntry` | `order-entry` | `order-entry` | `orders` | `orders/` | `/app/order-entry` | 1 | `implemented` | `not_started` |
| 3 | `StockView` | `stock-view` | `stock-view` | `stock` | `stock/` | `/app/stock-view` | 3 | `not_started` | `not_started` |
| 4 | `ItemMaster` | `item-master` | `item-master` | `catalog` | `catalog/` | `/app/item-master` | 4 | `verified` | `verified` |
| 5 | `{jp}` | `jp-entry` | `jp-entry` | `catalog` | `catalog/` | `/app/jp` | 5 | `partial` | `not_started` |
| 6 | `Stuck` | `stuck` | `stuck` | `stock` | `stock/` | `/app/stuck` | 6 | `blocked` | `not_started` |
| 7 | `Orphan` | `orphan` | `orphan` | `ghost` | `ghost/` | `/app/orphan` | 7 | `not_started` | `not_started` |
| 8 | `Flagged` | `flagged` | `flagged` | `stock` | `stock/` | `/app/flagged` | 8 | `not_started` | `not_started` |

## Future Scope

| # | screen | screen_key (proposed) | module (proposed) |
|---|---|---|---|
| 1 | `{report}` | `report` | `stock` |
""".replace("{jp}", JAPANESE).replace("{report}", REPORT)

ISSUES = """# Known Issues

## Active Log

| # | Date | Type | Title | Affects | Status | Owner | Decision / Next step |
|---|---|---|---|---|---|---|---|
| 3 | 2026-10-01 | traceability | G2 gap on flagged screen | Flagged, stock | open (HIGH) | — | |
| 2 | 2026-09-01 | traceability | Old gap | OrderEntry | resolved | — | closed |
| 1 | 2026-08-01 | traceability | Low gap | StockView | open (LOW) | — | |
"""


def config_text(overrides: dict[str, str] | None = None, drop: tuple[str, ...] = ()) -> str:
    values = {
        "DOCS_DIR": "docs", "AK_RUN_DIR": "analysis",
        "EVIDENCE_CODE_DIR": "analysis/code", "EVIDENCE_UI_DIR": "input/ui", "EVIDENCE_OUTPUT_DIR": "n/a",
        "EVIDENCE_INTERVIEW_DIR": "n/a", "EVIDENCE_DOCUMENT_DIR": "n/a",
        "BACKEND_ROOT": "backend/app", "TABLE_MAP_DOC": "n/a",
        "LINT_CMD": "docker compose exec -T api ./lint.sh",
        "TEST_CMD": "docker compose exec -T api ./test.sh <module_path>",
        "FRONTEND_ROOT": "frontend/src", "FE_PAGE_DIR": "frontend/src/pages", "FE_API_DIR": "frontend/src/api",
        "FE_LINT_CMD": "docker compose exec -T web pnpm run lint", "FE_UNIT_TEST_CMD": "n/a",
        "FE_E2E_TEST_CMD": "docker compose run --rm e2e npx playwright test",
        "FE_PATTERN_DOCS": "FE_PATTERNS.md", "UI_DESIGN_DOC": "UI-DESIGN.md",
        "BACKEND_RULES_DOC": "BACKEND_CODING.md", "FRONTEND_RULES_DOC": "FRONTEND_CODING.md",
        "CONVENTIONS_DOC": "CONVENTIONS.md", "API_COLLECTION_DIR": "backend/.api",
    }
    values.update(overrides or {})
    rows = "\n".join("| `%s` | `%s` | note |" % (k, v) for k, v in values.items() if k not in drop)
    return """# PROJECT_CONFIG

## 1. Project Identity

| Key | Value | Notes |
|---|---|---|
%s

### Modules

| module | url prefix (after `API_PREFIX`) | owns |
|---|---|---|
| `orders` | `orders/` | orders |
| `stock` | `stock/` | stock |
| `catalog` | `catalog/` | catalog |
| `{{MODULE_4}}` | `{{MODULE_4_PREFIX}}` | `{{MODULE_4_SCOPE}}` |

## 5. Database
""" % rows


def make_project(tmp_path: Path, overrides=None, drop=(), registry=REGISTRY, issues=ISSUES,
                 gitignore=".ak/\n") -> tuple[Path, Path]:
    repo = tmp_path / "shop"
    docs = repo / "docs"
    docs.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    if gitignore is not None:
        (repo / ".gitignore").write_text(gitignore, encoding="utf-8", newline="\n")
    (docs / "PROJECT_CONFIG.md").write_text(config_text(overrides, drop), encoding="utf-8", newline="\n")
    (docs / "Screens_Registry.md").write_text(registry, encoding="utf-8", newline="\n")
    if issues is not None:
        (docs / "Known_Issues.md").write_text(issues, encoding="utf-8", newline="\n")
    (repo / "UI-DESIGN.md").write_text("# ui\n", encoding="utf-8")
    (repo / "FE_PATTERNS.md").write_text("# patterns\n", encoding="utf-8")
    (repo / "analysis" / "code").mkdir(parents=True)
    (repo / "input" / "ui").mkdir(parents=True)
    return repo, docs


def run(repo: Path, docs: Path, *extra: str, screens: str = "", batch_id: str = "B1"):
    cmd = [sys.executable, str(SCRIPT), "--repo", str(repo), "--docs", str(docs), "--batch-id", batch_id]
    if screens:
        cmd += ["--screens", screens]
    return subprocess.run(cmd + list(extra), capture_output=True, text=True, encoding="utf-8",
                          env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})


def plan(repo: Path, docs: Path, screens: str, *extra: str, batch_id: str = "B1") -> dict:
    proc = run(repo, docs, "--json", *extra, screens=screens, batch_id=batch_id)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def batch_dir(repo: Path, batch_id: str = "B1") -> Path:
    return repo / ".ak" / "batches" / batch_id


def envelope(repo: Path, group: str, batch_id: str = "B1") -> dict:
    return json.loads((batch_dir(repo, batch_id) / ("envelope-%s.json" % group)).read_text(encoding="utf-8"))


def groups(batch: dict) -> dict[str, list[str]]:
    return {g["id"]: g["screens"] for g in batch["groups"]}


def held(batch: dict) -> dict[str, str]:
    return {h["screen"]: h["reason"] for h in batch["held"]}


# ------------------------------------------------------------------ partition


def test_screens_of_one_module_form_one_group_ordered_by_priority(tmp_path):
    repo, docs = make_project(tmp_path)
    batch = plan(repo, docs, ",".join([LIST, ENTRY, STOCK]))
    assert groups(batch) == {"orders": [ENTRY, LIST], "stock": [STOCK]}      # priority 1 before 2
    assert [g["id"] for g in batch["groups"]] == ["orders", "stock"]


def test_row_order_breaks_a_missing_priority(tmp_path):
    registry = REGISTRY.replace(" | 2 | `not_started`", " |  | `not_started`").replace(" | 1 | `implemented`", " |  | `implemented`")
    repo, docs = make_project(tmp_path, registry=registry)
    batch = plan(repo, docs, ",".join([ENTRY, LIST]))
    assert groups(batch)["orders"] == [LIST, ENTRY]                           # registry row order: 1 then 2


NO_PRIORITY = """## Active Screens

| # | screen | screen_key | url_segment | module | module_prefix | fe_route | status_be | status_fe |
|---|---|---|---|---|---|---|---|---|
| 1 | `OrderList` | `order-list` | `order-list` | `orders` | `orders/` | `/app/order-list` | `not_started` | `not_started` |
| 2 | `OrderEntry` | `order-entry` | `order-entry` | `orders` | `orders/` | `/app/order-entry` | `not_started` | `not_started` |
"""


def test_a_registry_without_a_priority_column_is_planned_by_row_order(tmp_path):
    repo, docs = make_project(tmp_path, registry=NO_PRIORITY)
    batch = plan(repo, docs, ",".join([ENTRY, LIST]))
    assert groups(batch)["orders"] == [LIST, ENTRY]
    assert envelope(repo, "orders")["screens"][0]["priority"] is None


def test_same_group_merges_modules_into_one_sorted_group(tmp_path):
    repo, docs = make_project(tmp_path)
    batch = plan(repo, docs, ",".join([ENTRY, STOCK, ITEM, JAPANESE]), "--same-group", "%s,%s" % (STOCK, ENTRY),
                 "--refresh", ITEM)
    assert groups(batch)["orders+stock"] == [ENTRY, STOCK]
    assert groups(batch)["catalog"] == [ITEM, JAPANESE]
    env = envelope(repo, "orders+stock")
    assert env["task_id"] == "B1-GRP-orders+stock" and env["module"] == "orders+stock"
    writes = env["write_paths"]
    for module in ("orders", "stock"):
        assert any(p.endswith("/backend/app/%s/" % module) for p in writes)
        assert any(p.endswith("/frontend/src/pages/%s/" % module) for p in writes)


def test_different_modules_stay_separate_without_same_group(tmp_path):
    repo, docs = make_project(tmp_path)
    assert sorted(groups(plan(repo, docs, ",".join([ENTRY, STOCK])))) == ["orders", "stock"]


def test_same_group_naming_a_screen_that_was_not_requested_is_refused(tmp_path):
    repo, docs = make_project(tmp_path)
    proc = run(repo, docs, "--same-group", "%s,%s" % (ENTRY, STOCK), screens=ENTRY)
    assert proc.returncode == 2 and STOCK in proc.stderr
    assert not batch_dir(repo).exists()


# ------------------------------------------------------------------ held


def test_held_screens_carry_the_documented_reasons(tmp_path):
    repo, docs = make_project(tmp_path)
    batch = plan(repo, docs, ",".join([ENTRY, "Nowhere", REPORT, ITEM, "Stuck", "Flagged", "Orphan"]))
    reasons = held(batch)
    assert reasons["Nowhere"] == "unregistered"
    assert reasons[REPORT] == "unregistered"                                 # future scope is not active
    assert reasons["Stuck"] == "status blocked"
    assert reasons["Flagged"] == "open blocker row #3"
    assert reasons[ITEM] == "already verified; pass --refresh to refresh it"
    assert reasons["Orphan"] == "no backend/frontend directory declared for module ghost"
    assert groups(batch) == {"orders": [ENTRY]}
    assert batch["requested"] == [ENTRY, "Nowhere", REPORT, ITEM, "Stuck", "Flagged", "Orphan"]


def test_a_low_or_resolved_row_does_not_hold_a_screen(tmp_path):
    repo, docs = make_project(tmp_path)
    batch = plan(repo, docs, ",".join([ENTRY, STOCK]))                       # row 2 resolved, row 1 LOW
    assert not batch["held"]


def test_a_missing_issue_log_holds_nothing(tmp_path):
    repo, docs = make_project(tmp_path, issues=None)
    assert "Flagged" in groups(plan(repo, docs, "Flagged"))["stock"]


def test_verified_screen_is_refreshed_only_when_asked(tmp_path):
    repo, docs = make_project(tmp_path)
    batch = plan(repo, docs, "%s,%s" % (ITEM, STOCK), "--refresh", ITEM)
    assert not batch["held"]
    item = [s for s in envelope(repo, "catalog")["screens"] if s["screen"] == ITEM][0]
    assert (item["doc_mode"], item["be_mode"], item["fe_mode"]) == ("Backfill", "Refresh", "Refresh")


def test_no_evidence_directory_holds_every_screen_and_refuses(tmp_path):
    repo, docs = make_project(tmp_path, overrides={"AK_RUN_DIR": "n/a"})
    proc = run(repo, docs, screens=ENTRY)
    assert proc.returncode == 2 and "no evidence" in proc.stderr


def test_a_module_missing_from_the_module_table_is_held_not_guessed(tmp_path):
    repo, docs = make_project(tmp_path, drop=("FE_PAGE_DIR",))
    proc = run(repo, docs, screens=ENTRY)
    assert proc.returncode == 2 and "no backend/frontend directory declared for module orders" in proc.stderr


def test_exit_2_when_nothing_is_plannable_and_nothing_is_written(tmp_path):
    repo, docs = make_project(tmp_path)
    proc = run(repo, docs, screens="Nowhere,Stuck")
    assert proc.returncode == 2
    assert not batch_dir(repo).exists()


# ------------------------------------------------------------------ modes


def test_modes_follow_the_tracks_and_the_screen_plan(tmp_path):
    repo, docs = make_project(tmp_path)
    (docs / "Screen_plans").mkdir()
    (docs / "Screen_plans" / (LIST + ".md")).write_text("# plan\n", encoding="utf-8")
    plan(repo, docs, ",".join([ENTRY, LIST, JAPANESE]))
    screens = {s["screen"]: s for g in ("orders", "catalog") for s in envelope(repo, g)["screens"]}
    assert (screens[LIST]["doc_mode"], screens[LIST]["be_mode"], screens[LIST]["fe_mode"]) == (
        "Refresh", "Greenfield", "Greenfield")                                  # a plan exists: reconcile it
    assert (screens[ENTRY]["doc_mode"], screens[ENTRY]["be_mode"], screens[ENTRY]["fe_mode"]) == (
        "Backfill", "Backfill", "Greenfield")                                   # backend shipped, no plan
    assert (screens[JAPANESE]["be_mode"], screens[JAPANESE]["fe_mode"]) == ("Backfill", "Greenfield")  # partial


def test_greenfield_when_nothing_exists(tmp_path):
    repo, docs = make_project(tmp_path)
    plan(repo, docs, STOCK)
    only = envelope(repo, "stock")["screens"][0]
    assert (only["doc_mode"], only["be_mode"], only["fe_mode"]) == ("Greenfield",) * 3


def test_frozen_backend_flag_needs_every_screen_of_the_group(tmp_path):
    repo, docs = make_project(tmp_path)
    plan(repo, docs, ",".join([ENTRY, LIST, STOCK]), "--frozen-backend", "%s,%s" % (ENTRY, STOCK))
    assert envelope(repo, "orders")["backend_contract_frozen"] is False
    assert envelope(repo, "stock")["backend_contract_frozen"] is True
    plan(repo, docs, ",".join([ENTRY, LIST]), "--frozen-backend", "%s,%s" % (ENTRY, LIST), batch_id="B2")
    assert envelope(repo, "orders", "B2")["backend_contract_frozen"] is True


# ------------------------------------------------------------------ envelope


def test_a_screen_with_old_layout_files_keeps_writing_them(tmp_path):
    repo, docs = make_project(tmp_path)
    (docs / "Coding_Records").mkdir()
    (docs / "Coding_Records" / ("%s.md" % ENTRY)).write_text("# record\n", encoding="utf-8", newline="\n")
    plan(repo, docs, ",".join([ENTRY, LIST]))
    writes = envelope(repo, "orders")["write_paths"]
    base = (repo / "docs").resolve().as_posix()
    for expected in ("Screen_plans/%s.md" % ENTRY, "Coding_Records/%s.md" % ENTRY, "Test_Instruction/%s.md" % ENTRY,
                     "Test_Instruction/order-entry/", "Code_Review/%s.md" % ENTRY, "Code_Review/%s.history.md" % ENTRY,
                     "Final_Acceptance/%s.md" % ENTRY, "Bug_Reports/%s.md" % ENTRY):
        assert "%s/%s" % (base, expected) in writes
    assert not any("/screens/order-entry/" in w for w in writes)
    assert "%s/screens/order-list/contract.md" % base in writes     # the other screen has no file: the new layout


def test_envelope_content(tmp_path):
    repo, docs = make_project(tmp_path)
    batch = plan(repo, docs, ",".join([ENTRY, LIST, STOCK]))
    env = envelope(repo, "orders")
    base = (repo / "docs").resolve().as_posix()
    root = repo.resolve().as_posix()

    assert env["task_id"] == "B1-GRP-orders" and env["run_id"] == "B1" and env["role"] == "screen_group"
    assert env["screen_order"] == [ENTRY, LIST]
    assert env["screens"][0] == {"screen": ENTRY, "screen_key": "order-entry", "doc_mode": "Backfill",
                                 "be_mode": "Backfill", "fe_mode": "Greenfield", "fe_route": "/app/order-entry",
                                 "priority": 1}
    # Stage 5 is never the coding agent's, and a frontend track stops for the UI sign-off.
    assert env["stages"] == ["1", "2", "3a", "3b", "4a", "4b"] and env["stops_after"] == "4b"
    assert batch["group_stages"] == env["stages"] and batch["after_group"] == ["5", "owner_review"]
    assert env["cards_dir"] == "${CLAUDE_PLUGIN_ROOT}/modernize/cards"

    writes = env["write_paths"]
    for screen, key in ((ENTRY, "order-entry"), (LIST, "order-list")):
        # a screen with no file in either layout is a new screen: the new layout (A140)
        for expected in ("contract.md", "tests.md", "evidence/", "code-review.md", "code-review.history.md",
                         "owner-review.md", "owner-review.json", "assets/"):
            assert "%s/screens/%s/%s" % (base, key, expected) in writes
        assert not any("Screen_plans" in w or "Final_Acceptance" in w for w in writes)
        assert "%s/backend/.api/%s/" % (root, key) in writes
    assert "%s/backend/app/orders/" % root in writes
    assert "%s/frontend/src/pages/orders/" % root in writes and "%s/frontend/src/api/orders/" % root in writes
    assert (batch_dir(repo).resolve().as_posix() + "/handoffs/") in writes
    assert not any("stock" in p for p in writes)                                  # another group's directories
    assert all("\\" not in p and p.startswith(root[:3]) for p in writes)       # absolute, '/'-separated

    forbidden = env["forbidden_writes"]
    assert forbidden == ["%s/Screens_Registry.md" % base, "%s/Known_Issues.md" % base]
    assert not set(forbidden) & set(writes)

    assert env["commands_allowed"] == [
        "docker compose exec -T api ./lint.sh", "docker compose exec -T web pnpm run lint",
        "docker compose exec -T api ./test.sh <module_path>", "docker compose run --rm e2e npx playwright test"]
    assert env["handoff_path"] == "%s/.ak/batches/B1/handoffs/{screen_key}.json" % root


def test_input_paths_are_the_projects_own_documents_not_the_plugin_manuals(tmp_path):
    repo, docs = make_project(tmp_path)
    plan(repo, docs, ENTRY)
    inputs = envelope(repo, "orders")["input_paths"]
    root = repo.resolve().as_posix()
    assert inputs[0] == "%s/docs/PROJECT_CONFIG.md" % root
    assert "%s/UI-DESIGN.md" % root in inputs and "%s/FE_PATTERNS.md" % root in inputs
    assert "%s/analysis/" % root in inputs and "%s/analysis/code/" % root in inputs
    assert "%s/input/ui/" % root in inputs
    joined = "\n".join(inputs)
    for manual in ("MASTER_WORKFLOW", "TRACEBACK_GATES", "BACKEND_CODING", "FRONTEND_CODING", "CONVENTIONS"):
        assert manual not in joined                                             # no project copy: plugin default
    assert not any(p.endswith("/n/a") or "{{" in p for p in inputs)


def test_a_project_copy_of_a_rule_document_is_an_input(tmp_path):
    repo, docs = make_project(tmp_path)
    (docs / "BACKEND_CODING.md").write_text("# own rules\n", encoding="utf-8")
    plan(repo, docs, ENTRY)
    assert any(p.endswith("/docs/BACKEND_CODING.md") for p in envelope(repo, "orders")["input_paths"])


def test_stack_lock_is_in_the_envelope_and_the_batch(tmp_path):
    repo, docs = make_project(tmp_path)
    batch = plan(repo, docs, ",".join([ENTRY, STOCK]))
    lock = (repo.resolve() / ".ak" / "locks" / "stack.lock").as_posix()
    assert batch["stack"] == {"lock": lock, "serialized_stages": ["4a", "4b"]}
    for group in ("orders", "stock"):
        stack = envelope(repo, group)["stack_lock"]
        assert stack["lock"] == lock and stack["stages"] == ["4a", "4b"]
        assert stack["wrap"] == ["python", "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/stack_lock.py",
                                 "--lock", lock, "--"]


def test_extra_write_paths_come_from_the_config_row_and_the_flag(tmp_path):
    repo, docs = make_project(tmp_path, overrides={"GROUP_EXTRA_WRITE_PATHS": "frontend/e2e/{screen_key}.spec.ts, frontend/src/constants/{module}/"})
    plan(repo, docs, ENTRY, "--extra-write", "frontend/e2e/__snapshots__/")
    writes = envelope(repo, "orders")["write_paths"]
    root = repo.resolve().as_posix()
    assert "%s/frontend/e2e/order-entry.spec.ts" % root in writes
    assert "%s/frontend/src/constants/orders/" % root in writes
    assert "%s/frontend/e2e/__snapshots__/" % root in writes


def test_batch_json_shape(tmp_path):
    repo, docs = make_project(tmp_path)
    batch = plan(repo, docs, ",".join([ENTRY, "Nowhere"]))
    root = repo.resolve().as_posix()
    assert batch["version"] == 1 and batch["batch_id"] == "B1" and batch["created_by"] == "plan_batch.py"
    assert batch["repo"] == root and batch["docs_dir"] == root + "/docs"
    assert batch["batch_dir"] == root + "/.ak/batches/B1"
    assert batch["groups"] == [{"id": "orders", "module": "orders", "screens": [ENTRY],
                                "envelope": "envelope-orders.json", "handoffs_dir": "handoffs"}]
    assert (batch_dir(repo) / "handoffs").is_dir()
    on_disk = json.loads((batch_dir(repo) / "batch.json").read_text(encoding="utf-8"))
    assert on_disk == batch


def test_the_readable_table_names_groups_modes_and_held_reasons(tmp_path):
    repo, docs = make_project(tmp_path)
    proc = run(repo, docs, screens=",".join([ENTRY, "Nowhere"]))
    assert proc.returncode == 0
    assert "orders" in proc.stdout and "Backfill" in proc.stdout and "Greenfield" in proc.stdout
    assert "Nowhere: unregistered" in proc.stdout


# ------------------------------------------------------------------ refusals


def test_refuses_when_git_does_not_ignore_the_batch_folder(tmp_path):
    repo, docs = make_project(tmp_path, gitignore="")
    proc = run(repo, docs, screens=ENTRY)
    assert proc.returncode == 2 and ".ak/" in proc.stderr and ".gitignore" in proc.stderr
    assert not (repo / ".ak").exists()


def test_an_out_folder_outside_the_repository_needs_no_ignore_rule(tmp_path):
    repo, docs = make_project(tmp_path, gitignore="")
    out = tmp_path / "elsewhere" / "batch"
    proc = run(repo, docs, "--out", str(out), screens=ENTRY)
    assert proc.returncode == 0, proc.stderr
    assert (out / "batch.json").is_file()


def test_refuses_an_unfilled_placeholder_in_a_key_the_envelope_needs(tmp_path):
    repo, docs = make_project(tmp_path, overrides={"BACKEND_ROOT": "{{BACKEND_ROOT}}"})
    proc = run(repo, docs, screens=ENTRY)
    assert proc.returncode == 2 and "BACKEND_ROOT" in proc.stderr and "unfilled" in proc.stderr
    assert not batch_dir(repo).exists()


def test_a_placeholder_in_a_key_nothing_reads_is_not_a_refusal(tmp_path):
    repo, docs = make_project(tmp_path, overrides={"PDF_LIB": "{{PDF_LIB}}"})
    assert run(repo, docs, screens=ENTRY).returncode == 0


def test_a_placeholder_naming_a_filled_key_is_resolved(tmp_path):
    repo, docs = make_project(tmp_path, overrides={"FE_PAGE_DIR": "{{FRONTEND_ROOT}}/pages"})
    plan(repo, docs, ENTRY)
    assert any(p.endswith("/frontend/src/pages/orders/") for p in envelope(repo, "orders")["write_paths"])


def test_refuses_to_replan_a_batch_that_already_ran(tmp_path):
    repo, docs = make_project(tmp_path)
    plan(repo, docs, ENTRY)
    (batch_dir(repo) / "handoffs" / "order-entry.json").write_text("{}", encoding="utf-8")
    proc = run(repo, docs, screens=ENTRY)
    assert proc.returncode == 2 and "new --batch-id" in proc.stderr
    assert (batch_dir(repo) / "handoffs" / "order-entry.json").is_file()


def test_missing_registry_is_unusable(tmp_path):
    repo, docs = make_project(tmp_path)
    (docs / "Screens_Registry.md").unlink()
    assert run(repo, docs, screens=ENTRY).returncode == 2


def test_screens_file(tmp_path):
    repo, docs = make_project(tmp_path)
    listing = tmp_path / "screens.txt"
    listing.write_text("# batch\n%s\n\n%s\n" % (ENTRY, STOCK), encoding="utf-8")
    proc = run(repo, docs, "--json", "--screens-file", str(listing))
    assert proc.returncode == 0, proc.stderr
    assert sorted(groups(json.loads(proc.stdout))) == ["orders", "stock"]


# ------------------------------------------------------------------ bytes


def test_the_same_inputs_and_batch_id_give_the_same_bytes(tmp_path):
    repo, docs = make_project(tmp_path)
    args = (",".join([ENTRY, LIST, STOCK, "Nowhere"]),)
    first = run(repo, docs, "--json", screens=args[0])
    names = ["batch.json", "envelope-orders.json", "envelope-stock.json"]
    before = {n: (batch_dir(repo) / n).read_bytes() for n in names}
    second = run(repo, docs, "--json", screens=args[0])
    assert first.stdout == second.stdout
    assert before == {n: (batch_dir(repo) / n).read_bytes() for n in names}


def test_the_requested_order_does_not_change_the_plan(tmp_path):
    repo, docs = make_project(tmp_path)
    a = plan(repo, docs, ",".join([ENTRY, LIST, STOCK]))
    b = plan(repo, docs, ",".join([STOCK, LIST, ENTRY]))
    assert a["groups"] == b["groups"]


def test_written_files_are_lf_only_and_utf8(tmp_path):
    repo, docs = make_project(tmp_path)
    plan(repo, docs, ",".join([ENTRY, JAPANESE]), "--refresh", "")
    for path in batch_dir(repo).glob("*.json"):
        data = path.read_bytes()
        assert b"\r" not in data and data.endswith(b"\n")
        data.decode("utf-8")
    assert JAPANESE in envelope(repo, "catalog")["screen_order"]


def test_a_crlf_registry_and_issue_log_are_read(tmp_path):
    repo, docs = make_project(tmp_path)
    for name in ("Screens_Registry.md", "Known_Issues.md"):
        path = docs / name
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    batch = plan(repo, docs, ",".join([ENTRY, "Flagged"]))
    assert held(batch) == {"Flagged": "open blocker row #3"} and groups(batch) == {"orders": [ENTRY]}


# ------------------------------------------------------------------ never writes the shared files


def test_the_registry_and_the_issue_log_are_never_touched(tmp_path):
    repo, docs = make_project(tmp_path)
    before = {n: (docs / n).read_bytes() for n in ("Screens_Registry.md", "Known_Issues.md", "PROJECT_CONFIG.md")}
    plan(repo, docs, ",".join([ENTRY, "Nowhere", "Flagged"]))
    assert before == {n: (docs / n).read_bytes() for n in before}
    status = subprocess.run(["git", "status", "--porcelain", "-uall"], cwd=repo, capture_output=True, text=True).stdout
    assert ".ak" not in status                                                  # ignored: nothing reaches git


# ------------------------------------------------------------------ the shipped files


def test_the_envelope_example_is_valid_json_with_every_generated_key():
    example = json.loads((TEMPLATES / "group-task-envelope.json").read_text(encoding="utf-8"))
    generated = {"task_id", "run_id", "role", "module", "screens", "screen_order", "stages", "stops_after",
                 "backend_contract_frozen", "cards_dir", "input_paths", "write_paths", "forbidden_writes",
                 "commands_allowed", "stack_lock", "handoff_path", "instructions"}
    assert generated <= set(example)
    assert example["stages"][-1] == "4b" and "5" not in example["stages"]
    assert not any("MASTER_WORKFLOW" in p for p in example["input_paths"])
    assert plan_batch.STAGES == example["stages"]
    assert b"\r" not in (TEMPLATES / "group-task-envelope.json").read_bytes()


def test_parallelism_json_carries_the_stack_serialization():
    data = json.loads((PACKAGE / "modernize" / "orchestration" / "parallelism.json").read_text(encoding="utf-8"))
    assert data["stack_serialization"]["stages"] == ["4a", "4b"] and data["stack_serialization"]["why"]
    assert data["group_stages"] == plan_batch.STAGES and data["after_group"] == plan_batch.AFTER_GROUP
    assert "across_screens" in data and "high_finding_protocol" in data           # the rest is kept
    assert b"\r" not in (PACKAGE / "modernize" / "orchestration" / "parallelism.json").read_bytes()


def test_the_script_is_lf_only():
    assert b"\r" not in SCRIPT.read_bytes()


def test_template_table_shapes_are_still_what_the_parser_reads():
    registry = plan_batch.registry_rows((TEMPLATES / "Screens_Registry.md").read_text(encoding="utf-8"))
    assert registry == []                                                       # the template rows are placeholders
    config = (TEMPLATES / "PROJECT_CONFIG.md").read_text(encoding="utf-8")
    values = plan_batch.config_values(config)
    for key in plan_batch.NEEDED_KEYS:
        if key != "GROUP_EXTRA_WRITE_PATHS":
            assert key in values, key
    assert plan_batch.config_modules(config) == {}                              # {{MODULE_n}} rows are skipped


def test_after_group_is_stage_5_then_the_owner_review_in_code_and_json():
    data = json.loads((PACKAGE / "modernize" / "orchestration" / "parallelism.json").read_text(encoding="utf-8"))
    assert plan_batch.AFTER_GROUP == ["5", "owner_review"] == data["after_group"]
    assert "ui_sign_off" not in json.dumps(data) and "6" not in plan_batch.AFTER_GROUP


def test_printed_instructions_name_the_owner_review_not_sign_off_or_stage_6():
    text = " ".join(plan_batch.instructions())
    for needed in ("owner_review.py write", "owner_review.py read --by", "errata.py apply", "intended_records"):
        assert needed in text, needed
    assert "sign-off" not in text and "Stage 5 or 6" not in text
