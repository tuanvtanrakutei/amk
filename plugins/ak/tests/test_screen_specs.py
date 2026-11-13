"""`screen_specs.py` tells Stage 4b which end-to-end specs to run from the changed paths.

The whole suite after every round costs minutes; the screen's own spec alone can miss a regression in
a neighbour. The script selects less only by a rule, and every path it cannot place selects the whole
suite. The tests are the ways that goes wrong:

  a path is placed by a later rule than the first one that matches, or placed nowhere and dropped
  a file another module imports, or a file shared code imports, does not widen the selection
  a deleted, untracked or working-tree change is not counted
  a path added to the changes removes a spec
  a missing spec, or arguments the runner cannot take, is passed as a clean run
  the script writes a file, or its JSON loses a key the manuals name

Every fixture name is invented. The repository is a temporary git repository: its identity and its
branch are set here, never read from the machine.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE / "modernize" / "scripts" / "screen_specs.py"

REGISTRY = """# Screens Registry

## Active Screens

| # | screen | screen_key | url_segment | module | module_prefix | fe_route | status_be | status_fe |
|---|---|---|---|---|---|---|---|---|
| 1 | `OrderEntry` | `order-entry` | `entry` | `orders` | `orders/` | `/orders/entry` | `verified` | `verified` |
| 2 | `OrderInquiry` | `order-inquiry` | `inquiry` | `orders` | `orders/` | `/orders/inquiry` | `implemented` | `implemented` |
| 3 | `StockList` | `stock-list` | `list` | `stock` | `stock/` | `/stock/list` | `implemented` | `implemented` |
| 4 | `StockAudit` | `stock-audit` | `audit` | `stock` | `stock/` | `/stock/audit` | `not_started` | `not_started` |
"""

CONFIG = {
    "DOCS_DIR": "docs",
    "BACKEND_ROOT": "backend/app",
    "FRONTEND_ROOT": "frontend/src",
    "FE_PAGE_DIR": "frontend/src/pages",
    "FE_API_DIR": "frontend/src/api",
    "FE_E2E_TEST_CMD": "pnpm run test:e2e",
    "FE_E2E_SPEC": "frontend/e2e/{screen_key}.spec.ts",
    "FE_E2E_SPEC_ARGS": "append",
    "FE_E2E_SELECTS_NONE": "frontend/src/router.tsx",
}

FILES = {
    "frontend/package.json": "{}\n",
    "frontend/playwright.config.ts": "export default {};\n",
    "frontend/src/router.tsx": 'import Entry from "./pages/orders/Entry";\nimport List from "./pages/orders/List";\n'
                               'import Stock from "./pages/stock/List";\n',
    "frontend/src/components/Table.tsx": "export const Table = 1;\n",
    "frontend/src/pages/orders/Entry.tsx": "export default 1;\n",
    "frontend/src/pages/orders/List.tsx": "export default 2;\n",
    "frontend/src/pages/stock/List.tsx": "export default 3;\n",
    "frontend/src/pages/stock/Audit.tsx": "export default 4;\n",
    "frontend/src/api/orders/client.ts": "export const get = 1;\n",
    "frontend/e2e/helpers.ts": "export const wait = 1;\n",
    "frontend/e2e/order-entry.spec.ts": "test('a', () => {});\n",
    "frontend/e2e/order-inquiry.spec.ts": "test('b', () => {});\n",
    "frontend/e2e/stock-list.spec.ts": "test('c', () => {});\n",
    "backend/app/orders/models.py": "class Order: pass\n",
    "backend/app/orders/views.py": "from .models import Order\n",
    "backend/app/stock/models.py": "class Item: pass\n",
    "backend/app/stock/views.py": "from .models import Item\n",
    "backend/app/common/utils.py": "def helper(): pass\n",
    ".docker/compose.yml": "services: {}\n",
}

DOCUMENTED = {"screen", "screenKey", "base", "selection", "whole", "reasons", "ownSpecs", "selected", "runnerRoot",
              "runnerArgs", "paths", "notes", "findings"}


def put(root: Path, rel: str, text: str | None) -> None:
    path = root / rel
    if text is None:
        path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def config_text(config: dict[str, str | None]) -> str:
    rows = [f"| `{k}` | `{v}` | |" for k, v in config.items() if v is not None]
    return "# PROJECT_CONFIG\n\n| Key | Value | Notes |\n|---|---|---|\n" + "\n".join(rows) + "\n"


def git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=True)
    return done.stdout


@pytest.fixture(scope="session")
def template(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("template") / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "symbolic-ref", "HEAD", "refs/heads/main")
    for key, value in (("user.name", "Test"), ("user.email", "test@example.invalid"), ("commit.gpgsign", "false"),
                       ("core.autocrlf", "false")):
        git(root, "config", key, value)
    put(root, "docs/Screens_Registry.md", REGISTRY)
    put(root, "docs/PROJECT_CONFIG.md", config_text(CONFIG))
    for rel, text in FILES.items():
        put(root, rel, text)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    git(root, "checkout", "-q", "-b", "feature")
    return root


@pytest.fixture
def repo(tmp_path, template) -> Path:
    target = tmp_path / "repo"
    shutil.copytree(template, target)
    return target


def set_config(repo: Path, **changes: str | None) -> None:
    put(repo, "docs/PROJECT_CONFIG.md", config_text({**CONFIG, **changes}))


def into_base(repo: Path, files: dict[str, str]) -> None:
    """Files the screen's branch did not change: committed, and `main` moved to them."""
    for rel, text in files.items():
        put(repo, rel, text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "more base")
    git(repo, "branch", "-f", "main", "HEAD")


def run(repo: Path, *extra: str, screen: str = "OrderEntry", base: str | None = "main", as_json: bool = True):
    argv = [sys.executable, str(SCRIPT), "--docs", str(repo / "docs"), "--repo", str(repo), "--screen", screen]
    if base is not None:
        argv += ["--base", base]
    if as_json:
        argv.append("--json")
    done = subprocess.run(argv + list(extra), capture_output=True, text=True, encoding="utf-8")
    if as_json and done.returncode in (0, 1):
        return done.returncode, json.loads(done.stdout), done.stderr
    return done.returncode, done.stdout, done.stderr


def classes(report: dict) -> dict[str, str]:
    return {p["path"]: p["class"] for p in report["paths"]}


def keys(report: dict) -> list[str]:
    return [s["screenKey"] for s in report["selected"]]


def whys(report: dict) -> set[str]:
    return {r["why"] for r in report["reasons"]}


OWN_ARGS = ["e2e/order-entry.spec.ts"]
INQUIRY_ARGS = ["e2e/order-inquiry.spec.ts"]


# --- off, and nothing to run beyond the own spec ----------------------------------------------------

@pytest.mark.parametrize("value", [None, "n/a"])
def test_selection_is_off_without_FE_E2E_SPEC_and_says_how_to_turn_it_on(repo, value):
    set_config(repo, FE_E2E_SPEC=value)
    code, report, _ = run(repo)
    assert code == 0 and report["selection"] == "off" and report["whole"] is True
    assert report["reasons"][0]["why"] == "off"
    code, text, _ = run(repo, as_json=False)
    assert code == 0 and "To turn it on, add the row" in text and "frontend/e2e/{screen_key}.spec.ts" in text


def test_only_the_own_spec_runs_when_only_docs_changed(repo):
    put(repo, "docs/notes.md", "x\n")
    put(repo, ".ak/batches/one.json", "{}\n")
    nested = repo / ".claude" / "worktrees" / "x"
    nested.mkdir(parents=True)
    git(nested, "init", "-q")
    put(nested, "a.txt", "x\n")
    code, report, _ = run(repo)
    assert code == 0 and report["selection"] == "specs" and report["whole"] is False
    assert set(classes(report).values()) == {"not-code"} and len(report["paths"]) == 3
    assert report["runnerArgs"] == {"own": OWN_ARGS, "others": []} and report["selected"] == []


# --- placing a path ----------------------------------------------------------------------------------

def test_a_change_in_the_screens_module_selects_its_module_siblings_only(repo):
    put(repo, "frontend/src/pages/orders/List.tsx", "export default 22;\n")
    code, report, _ = run(repo)
    assert code == 0 and report["whole"] is False
    assert keys(report) == ["order-inquiry"] and report["selected"][0]["because"] == ["frontend/src/pages/orders/List.tsx"]
    assert report["runnerArgs"] == {"own": OWN_ARGS, "others": INQUIRY_ARGS}
    code, text, _ = run(repo, as_json=False)
    assert "Selection: the own spec and 1 other spec, not the whole suite" in text
    assert "Own spec, run twice: e2e/order-entry.spec.ts" in text and "Then once: e2e/order-inquiry.spec.ts" in text
    assert "same module" in text and "## Findings (0)" in text
    assert not any(line.startswith("# ") for line in text.splitlines())


def test_a_change_in_another_module_selects_that_module(repo):
    put(repo, "frontend/src/api/orders/client.ts", "export const get = 2;\n")
    put(repo, "frontend/src/pages/stock/Audit.tsx", "export default 44;\n")
    code, report, _ = run(repo, screen="OrderInquiry")
    assert code == 0 and keys(report) == ["order-entry", "stock-list", "stock-audit"]
    assert report["runnerArgs"]["others"] == ["e2e/order-entry.spec.ts", "e2e/stock-list.spec.ts"]
    assert any("StockAudit" in n for n in report["notes"])


def test_shared_frontend_code_selects_the_whole_suite_and_names_the_path(repo):
    put(repo, "frontend/src/components/Table.tsx", "export const Table = 2;\n")
    code, report, _ = run(repo)
    assert code == 0 and report["selection"] == "whole" and report["whole"] is True
    assert whys(report) == {"shared"} and "frontend/src/components/Table.tsx" in report["reasons"][0]["text"]
    assert report["runnerArgs"] == {"own": OWN_ARGS, "others": []}
    code, text, _ = run(repo, as_json=False)
    assert "the whole suite, because frontend/src/components/Table.tsx is shared code (no module owns it)" in text
    assert "Then once: the whole suite" in text


@pytest.mark.parametrize("path,why", [("frontend/playwright.config.ts", "shared"), ("frontend/e2e/helpers.ts", "runner"),
                                      ("frontend/e2e/fixtures/data.json", "runner")])
def test_a_runner_file_selects_the_whole_suite(repo, path, why):
    put(repo, path, "x\n")
    code, report, _ = run(repo)
    assert code == 0 and report["whole"] is True and whys(report) == {why}


def test_a_declared_registration_file_selects_nothing(repo):
    put(repo, "frontend/src/router.tsx", "export const routes = [];\n")
    code, report, _ = run(repo)
    assert code == 0 and report["whole"] is False and classes(report) == {"frontend/src/router.tsx": "selects-none"}
    assert report["runnerArgs"]["others"] == []
    code, text, _ = run(repo, as_json=False)
    assert "Selects nothing: frontend/src/router.tsx (FE_E2E_SELECTS_NONE)" in text


def test_an_undeclared_router_change_selects_the_whole_suite(repo):
    set_config(repo, FE_E2E_SELECTS_NONE=None)
    put(repo, "frontend/src/router.tsx", "export const routes = [];\n")
    code, report, _ = run(repo)
    assert code == 0 and report["whole"] is True and whys(report) == {"shared"}


@pytest.mark.parametrize("path", [".docker/compose.yml", "test-results/x", "README.md"])
def test_an_unknown_path_selects_the_whole_suite(repo, path):
    put(repo, path, "changed\n")
    code, report, _ = run(repo)
    assert code == 0 and report["whole"] is True and whys(report) == {"unknown"} and classes(report)[path] == "unknown"


def test_a_backend_module_change_selects_that_modules_screens(repo):
    put(repo, "backend/app/stock/models.py", "class Item:\n    pass\n")
    code, report, _ = run(repo, screen="StockList")
    assert code == 0 and report["whole"] is False and keys(report) == ["stock-audit"]
    assert report["runnerArgs"]["others"] == [] and any("not_started" in n for n in report["notes"])
    put(repo, "backend/app/orders/models.py", "class Order:\n    pass\n")
    code, report, _ = run(repo, screen="StockList")
    assert keys(report) == ["order-entry", "order-inquiry", "stock-audit"]


def test_shared_backend_code_selects_the_whole_suite(repo):
    put(repo, "backend/app/common/utils.py", "def helper():\n    return 1\n")
    code, report, _ = run(repo)
    assert code == 0 and report["whole"] is True and whys(report) == {"shared"}


def test_another_screens_spec_or_its_snapshots_select_that_screen(repo):
    for path in ("frontend/e2e/order-inquiry.spec.ts", "frontend/e2e/order-inquiry.spec.ts-snapshots/a.png",
                 "frontend/e2e/__screenshots__/order-inquiry.spec.ts/a.png"):
        put(repo, path, "x\n")
        code, report, _ = run(repo)
        assert code == 0 and report["whole"] is False and keys(report) == ["order-inquiry"], path
        assert classes(report)[path] == "screen"
        git(repo, "clean", "-fdq", "frontend/e2e")
        git(repo, "checkout", "-q", "--", "frontend/e2e")
    put(repo, "frontend/e2e/order.spec.ts", "x\n")
    code, report, _ = run(repo)
    assert report["whole"] is True and whys(report) == {"runner"} and report["selected"] == []


def test_the_own_spec_changing_selects_nothing_else(repo):
    put(repo, "frontend/e2e/order-entry.spec.ts", "test('a2', () => {});\n")
    code, report, _ = run(repo)
    assert code == 0 and report["whole"] is False and classes(report) == {"frontend/e2e/order-entry.spec.ts": "own"}


def test_a_deleted_file_is_placed_like_a_changed_one(repo):
    put(repo, "frontend/src/pages/orders/List.tsx", None)
    code, report, _ = run(repo)
    assert report["paths"][0]["status"] == "D" and keys(report) == ["order-inquiry"] and report["whole"] is False
    put(repo, "frontend/src/components/Table.tsx", None)
    code, report, _ = run(repo)
    assert report["whole"] is True and whys(report) == {"shared"}


# --- what imports the changed file -------------------------------------------------------------------

@pytest.mark.parametrize("importer", ['import X from "@/pages/orders/List";\n', 'import X from "../orders/List";\n',
                                      'import X from "../orders/List.tsx";\n', "const X = await import('../orders/List');\n"])
def test_a_frontend_file_another_module_imports_selects_the_importers_screens(repo, importer):
    into_base(repo, {"frontend/src/pages/stock/List.tsx": importer})
    put(repo, "frontend/src/pages/orders/List.tsx", "export default 22;\n")
    code, report, _ = run(repo)
    assert code == 0 and report["whole"] is False
    assert keys(report) == ["order-inquiry", "stock-list", "stock-audit"]
    assert report["runnerArgs"]["others"] == INQUIRY_ARGS + ["e2e/stock-list.spec.ts"]


@pytest.mark.parametrize("importer", ["from app.orders.models import Order\n", "import app.orders\n",
                                      "from app import orders\n", 'owner = models.ForeignKey("orders.Order")\n'])
def test_a_backend_module_another_module_imports_selects_the_importers_screens(repo, importer):
    into_base(repo, {"backend/app/stock/views.py": importer})
    put(repo, "backend/app/orders/models.py", "class Order:\n    pass\n")
    code, report, _ = run(repo)
    assert code == 0 and report["whole"] is False and "stock-list" in keys(report) and "order-inquiry" in keys(report)


def test_a_screen_file_imported_by_shared_code_selects_the_whole_suite(repo):
    into_base(repo, {"frontend/src/components/Panel.tsx": 'import List from "../pages/orders/List";\n'})
    put(repo, "frontend/src/pages/orders/List.tsx", "export default 22;\n")
    code, report, _ = run(repo)
    assert code == 0 and report["whole"] is True and whys(report) == {"imported-by-shared"}
    assert "frontend/src/components/Panel.tsx (shared) imports frontend/src/pages/orders/List.tsx" in report["reasons"][0]["text"]


def test_an_import_from_a_registration_file_does_not_widen_the_selection(repo):
    put(repo, "frontend/src/pages/orders/List.tsx", "export default 22;\n")
    code, report, _ = run(repo)    # the router imports it and is declared
    assert report["whole"] is False
    set_config(repo, FE_E2E_SELECTS_NONE=None)
    code, report, _ = run(repo)
    assert report["whole"] is True and whys(report) == {"imported-by-shared"}


# --- findings ----------------------------------------------------------------------------------------

def test_a_missing_own_spec_is_a_finding_and_selects_the_whole_suite(repo):
    put(repo, "frontend/e2e/order-entry.spec.ts", None)
    code, report, _ = run(repo)
    assert code == 1 and report["whole"] is True and report["ownSpecs"] == [] and "own-spec-missing" in whys(report)
    assert report["findings"] and report["runnerArgs"] == {"own": [], "others": []}
    code, text, _ = run(repo, as_json=False)
    assert code == 1 and "## Findings (1)" in text


def test_a_selected_screen_without_a_spec_selects_the_whole_suite_unless_not_started(repo):
    put(repo, "frontend/src/pages/stock/Audit.tsx", "export default 44;\n")
    code, report, _ = run(repo, screen="StockList")
    assert code == 0 and report["whole"] is False and report["findings"] == []
    registry = REGISTRY.replace("| `not_started` | `not_started` |", "| `implemented` | `partial` |")
    put(repo, "docs/Screens_Registry.md", registry)
    code, report, _ = run(repo, screen="StockList")
    assert code == 1 and report["whole"] is True and whys(report) == {"no-spec"}
    assert "`StockAudit`'s code changed and no spec is at `frontend/e2e/{screen_key}.spec.ts`" in report["findings"][0]["text"]


# --- how the paths reach the runner ------------------------------------------------------------------

def test_runner_args_are_relative_to_the_package_and_after_dashdash_prefixes_them(repo):
    put(repo, "frontend/src/pages/orders/List.tsx", "export default 22;\n")
    code, report, _ = run(repo)
    assert report["runnerRoot"] == "frontend" and report["runnerArgs"] == {"own": OWN_ARGS, "others": INQUIRY_ARGS}
    set_config(repo, FE_E2E_SPEC_ARGS="after --")
    code, report, _ = run(repo)
    assert report["runnerArgs"] == {"own": ["--"] + OWN_ARGS, "others": ["--"] + INQUIRY_ARGS}
    set_config(repo, FE_E2E_SPEC_ARGS=None)
    assert run(repo)[1]["runnerArgs"]["own"] == OWN_ARGS


def test_spec_paths_are_relative_to_the_repository_when_no_package_json_is_found(repo):
    set_config(repo, FE_E2E_SPEC="e2e/{screen_key}.spec.ts")
    put(repo, "e2e/order-entry.spec.ts", "x\n")
    code, report, _ = run(repo)
    assert report["runnerRoot"] is None and report["runnerArgs"]["own"] == ["e2e/order-entry.spec.ts"]
    assert any("package.json" in n for n in report["notes"])


def test_spec_args_na_prints_the_selection_and_runs_the_whole_suite(repo):
    set_config(repo, FE_E2E_SPEC_ARGS="n/a")
    put(repo, "frontend/src/pages/orders/List.tsx", "export default 22;\n")
    code, report, _ = run(repo)
    assert code == 0 and report["whole"] is True and whys(report) == {"args-off"}
    assert keys(report) == ["order-inquiry"] and report["runnerArgs"] == {"own": OWN_ARGS, "others": []}


def test_npm_run_with_append_is_a_finding(repo):
    set_config(repo, FE_E2E_TEST_CMD="npm run test:e2e")
    code, report, _ = run(repo)
    assert code == 1 and report["whole"] is True
    assert "npm run passes arguments only after `--`; set `FE_E2E_SPEC_ARGS` to `after --`" in report["findings"][0]["text"]
    set_config(repo, FE_E2E_TEST_CMD="npm run test:e2e", FE_E2E_SPEC_ARGS="after --")
    assert run(repo)[0] == 0


# --- which changes count -----------------------------------------------------------------------------

def test_working_tree_and_untracked_changes_count(repo):
    put(repo, "frontend/src/pages/orders/List.tsx", "export default 22;\n")
    assert keys(run(repo)[1]) == ["order-inquiry"]
    git(repo, "checkout", "-q", "--", ".")
    put(repo, "frontend/src/pages/orders/New.tsx", "export default 5;\n")
    assert keys(run(repo)[1]) == ["order-inquiry"]
    git(repo, "clean", "-fdq")
    put(repo, "frontend/src/pages/stock/List.tsx", "export default 33;\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "stock")
    code, report, _ = run(repo)
    assert report["whole"] is False and keys(report) == ["stock-list", "stock-audit"]


def test_the_base_defaults_to_the_recorded_coding_base(repo):
    put(repo, "docs/screens/order-entry/evidence/coding.json", json.dumps({"files": {"base": "main"}}))
    put(repo, "frontend/src/pages/orders/List.tsx", "export default 22;\n")
    code, report, _ = run(repo, base=None)
    assert code == 0 and report["base"] == "main" and keys(report) == ["order-inquiry"]
    code, report, _ = run(repo, "--base", "HEAD", base=None)
    assert report["base"] == "HEAD" and keys(report) == ["order-inquiry"]


@pytest.mark.parametrize("what", ["no-docs", "no-registry", "no-config", "no-screen", "no-git", "no-base", "bad-base",
                                  "bad-args", "no-token"])
def test_unusable_inputs_exit_2(repo, tmp_path, what):
    base: str | None = "main"
    screen = "OrderEntry"
    if what == "no-docs":
        shutil.rmtree(repo / "docs")
    elif what == "no-registry":
        (repo / "docs" / "Screens_Registry.md").unlink()
    elif what == "no-config":
        (repo / "docs" / "PROJECT_CONFIG.md").unlink()
    elif what == "no-screen":
        screen = "Nothing"
    elif what == "no-git":
        elsewhere = tmp_path / "plain"
        shutil.copytree(repo / "docs", elsewhere / "docs")
        done = subprocess.run([sys.executable, str(SCRIPT), "--docs", str(elsewhere / "docs"), "--repo", str(elsewhere),
                               "--screen", screen, "--base", "main"], capture_output=True, text=True)
        assert done.returncode == 2 and done.stderr.startswith("error:") and not done.stdout
        return
    elif what == "no-base":
        base = None
    elif what == "bad-base":
        base = "no-such-branch"
    elif what == "bad-args":
        set_config(repo, FE_E2E_SPEC_ARGS="sometimes")
    elif what == "no-token":
        set_config(repo, FE_E2E_SPEC="frontend/e2e/one.spec.ts")
    code, out, err = run(repo, screen=screen, base=base)
    assert code == 2 and err.startswith("error:") and not out, (code, out, err)


# --- never less, never a write -----------------------------------------------------------------------

EXTRA = {"docs/notes.md": "x\n", "frontend/src/components/Table.tsx": "export const Table = 9;\n",
         "frontend/src/router.tsx": "export const r = 1;\n", "frontend/e2e/stock-list.spec.ts": "test('c2', () => {});\n",
         "frontend/src/pages/stock/List.tsx": "export default 33;\n", "backend/app/orders/models.py": "class Order:\n    pass\n",
         "backend/app/stock/views.py": "from .models import Item, Other\n", ".docker/compose.yml": "services: {a: 1}\n",
         "frontend/e2e/helpers.ts": "export const wait = 2;\n", "frontend/src/pages/orders/New.tsx": "export default 6;\n"}


def test_adding_a_path_never_removes_a_spec(repo, tmp_path):
    def selection(root: Path) -> tuple[bool, set[str]]:
        code, report, _ = run(root)
        assert code in (0, 1)
        return report["whole"], set(report["runnerArgs"]["others"])

    put(repo, "frontend/src/pages/orders/List.tsx", "export default 22;\n")
    whole, specs = selection(repo)
    assert not whole and specs == set(INQUIRY_ARGS)
    for n, (rel, text) in enumerate(EXTRA.items()):
        copy = tmp_path / f"copy{n}"
        shutil.copytree(repo, copy)
        put(copy, rel, text)
        more_whole, more = selection(copy)
        assert more_whole or specs <= more, rel


def tree_hashes(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file() and ".git" not in p.relative_to(root).parts}


def test_it_writes_nothing(repo):
    put(repo, "frontend/src/pages/orders/List.tsx", "export default 22;\n")
    put(repo, "frontend/src/new.ts", "x\n")
    before, status = tree_hashes(repo), git(repo, "status", "--porcelain")
    for extra in ((), ("--json",)):
        run(repo, *extra, as_json=False)
    assert tree_hashes(repo) == before and git(repo, "status", "--porcelain") == status


def test_the_json_has_the_documented_keys(repo):
    put(repo, "frontend/src/pages/orders/List.tsx", "export default 22;\n")
    code, report, _ = run(repo)
    assert DOCUMENTED <= set(report)
    assert {"screen", "screenKey", "specs", "because"} <= set(report["selected"][0])
    assert {"path", "status", "class", "screens"} <= set(report["paths"][0])
    assert report["screen"] == "OrderEntry" and report["screenKey"] == "order-entry" and report["base"] == "main"
    assert report["ownSpecs"] == ["frontend/e2e/order-entry.spec.ts"]
    set_config(repo, FE_E2E_TEST_CMD="npm run x")
    assert {"path", "why", "text"} <= set(run(repo)[1]["reasons"][0])
    assert {"text"} <= set(run(repo)[1]["findings"][0])
