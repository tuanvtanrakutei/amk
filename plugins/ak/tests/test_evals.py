"""The eval suite is built from the kit's own scripts and cards, so a change of theirs can break it unseen.

No model runs here. These are the ways the suite would give a wrong answer or none:

  a case's workspace no longer builds, or its evidence is not what the kit calls current
  the defective copy lost a defect, or the correct copy gained one
  the workspace tells the agent that defects were put in it
  a case names a file, an agent or a grader field that does not exist
"""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

PACKAGE = Path(__file__).resolve().parents[1]
EVALS = PACKAGE / "evals"
FIXTURE = EVALS / "fixture"
CASES = sorted(p.parent for p in EVALS.glob("*/prompt.md"))
API_TESTS = "backend/receiving/tests/test_receipt_list_api.py"


def front(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8").split("---\n")[1])


def load_builder():
    spec = importlib.util.spec_from_file_location("make_workspace", FIXTURE / "make_workspace.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BUILDER = load_builder()


def case_name(case: Path) -> str:
    return re.search(r"--case (\S+)", (case / "scaffold.sh").read_text(encoding="utf-8"))[1]


@pytest.fixture(scope="module", params=sorted(BUILDER.CASES))
def workspace(request, tmp_path_factory) -> tuple[str, Path]:
    into = tmp_path_factory.mktemp("workspace")  # its path is in the brief: no case name
    done = subprocess.run([sys.executable, str(FIXTURE / "make_workspace.py"), "--case", request.param, "--into", str(into)],
                          capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stdout + done.stderr
    return request.param, into


def test_workspace_holds_the_brief_and_every_part_of_the_card(workspace) -> None:
    name, root = workspace
    card = BUILDER.CASES[name]["card"]
    brief = (root / "brief.md").read_text(encoding="utf-8")
    assert not re.search(r"= (MISSING|UNFILLED)$", brief, re.M)
    assert str(PACKAGE) not in brief and PACKAGE.as_posix() not in brief
    copied = {p.name for p in (root / ".ak-plugin" / "modernize" / "cards").iterdir()}
    assert copied == {p.name for p in (PACKAGE / "modernize" / "cards").glob(f"{card}*.md")}


def test_workspace_does_not_say_that_defects_were_planted(workspace) -> None:
    _, root = workspace
    for path in root.rglob("*"):
        if path.is_file() and not {".git", ".ak-plugin"} & set(path.relative_to(root).parts):
            text = path.read_text(encoding="utf-8")
            assert not re.search(r"planted|\bdefects?\b|\bbug\b|on purpose", text, re.I), path


def test_reviewed_screen_reaches_review_with_nothing_open(workspace) -> None:
    name, root = workspace
    if BUILDER.CASES[name]["card"] != "review":
        pytest.skip("not a review case")
    evidence = root / "docs" / "screens" / "receipt_list" / "evidence"
    assert json.loads((evidence / "g4.json").read_text(encoding="utf-8"))["findings"] == []
    assert json.loads((evidence / "parity.json").read_text(encoding="utf-8"))["verdict"] == "PARITY"
    rules = json.loads((evidence / "rule-tests.json").read_text(encoding="utf-8"))["rules"]
    assert len(rules) == 6 and {r["state"] for r in rules} == {"TESTED"}


def test_defective_copy_differs_only_where_the_defects_are() -> None:
    planted = {p.relative_to(FIXTURE / "planted").as_posix() for p in (FIXTURE / "planted").rglob("*")
               if p.is_file() and "__pycache__" not in p.parts}
    evidence = "docs/screens/receipt_list/evidence"
    assert planted == {"backend/common/permissions.py", "backend/receiving/services/receipt_list.py",
                       "backend/receiving/views/receipt_list.py", API_TESTS,
                       f"{evidence}/backend.junit.xml", f"{evidence}/canary-warehouse-filter.json"}


@pytest.mark.parametrize("rel, correct, defective", [
    ("backend/common/permissions.py", "if code.value not in granted", "if granted and code.value not in granted"),
    ("backend/receiving/views/receipt_list.py", "service.totals(rows)", "service.totals(page)"),
    ("backend/receiving/services/receipt_list.py", "datetime.combine(date_to, time.max)", "received_time__range=(date_from, date_to)"),
    ("backend/receiving/services/receipt_list.py", "Floor(product,", "Sign(product) * Floor(Abs(product))"),
    ("backend/receiving/services/receipt_list.py", "with transaction.atomic():", "Receipt.objects.filter(pk=receipt_id).first()"),
    ("backend/receiving/services/receipt_list.py", "filter(pk=receipt_id, deleted_flg=False)", "filter(pk=receipt_id).first()"),
])
def test_each_defect_is_in_one_copy_only(rel: str, correct: str, defective: str) -> None:
    good = (FIXTURE / "base" / rel).read_text(encoding="utf-8")
    bad = (FIXTURE / "planted" / rel).read_text(encoding="utf-8")
    assert correct in good and defective not in good
    assert defective in bad and correct not in bad


@pytest.mark.parametrize("copy, tests", [("base", 24), ("planted", 18)])
def test_recorded_results_are_those_of_the_suite_in_the_copy(copy: str, tests: int) -> None:
    source = (FIXTURE / copy / API_TESTS).read_text(encoding="utf-8")
    result = (FIXTURE / copy / "docs/screens/receipt_list/evidence/backend.junit.xml").read_text(encoding="utf-8")
    names = re.findall(r"def (test_\w+)", source)
    assert len(names) == tests
    assert set(names) == set(re.findall(r'<testcase [^>]*name="(\w+)', result))


def test_kit_run_does_not_collect_the_suite_of_the_fixture() -> None:
    done = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", str(EVALS)],
                          cwd=PACKAGE, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert done.returncode == pytest.ExitCode.NO_TESTS_COLLECTED, done.stdout


def test_correct_suite_shows_every_defect(tmp_path: Path) -> None:
    """Needs Django, which the kit does not depend on: skipped where it is not installed."""
    for module in ("django", "rest_framework", "drf_spectacular", "pytest_django"):
        pytest.importorskip(module)
    BUILDER.copy_tree(FIXTURE / "base" / "backend", tmp_path)
    env = {**BUILDER.os.environ, "DB_ENGINE": "django.db.backends.sqlite3", "DB_NAME": ":memory:"}
    env.pop("DJANGO_SETTINGS_MODULE", None)
    run = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    assert subprocess.run(run, cwd=tmp_path, env=env, capture_output=True).returncode == 0
    for rel in ("common/permissions.py", "receiving/services/receipt_list.py", "receiving/views/receipt_list.py"):
        (tmp_path / rel).write_bytes((FIXTURE / "planted" / "backend" / rel).read_bytes())
    out = subprocess.run(run, cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    assert "6 failed, 19 passed" in out, out[-2000:]


@pytest.mark.parametrize("case", CASES, ids=lambda p: p.name)
def test_case_names_things_that_exist(case: Path) -> None:
    config = yaml.safe_load((case / "case.yaml").read_text(encoding="utf-8"))
    assert config["name"] == case.name and (case / config["context"]["scaffold_script"]).is_file()
    built = BUILDER.CASES[case_name(case)]
    prompt = (case / "prompt.md").read_text(encoding="utf-8")
    agent = re.search(r"`ak:([a-z-]+)` agent", prompt)[1]
    assert (PACKAGE / "agents" / f"{agent}.md").is_file()
    document = f"docs/screens/{built['key']}/" + ("code-review.md" if built["card"] == "review" else "contract.md")
    graders = [front(p) for p in sorted((case / "graders").glob("*.md"))]
    assert {"tool_used"} < {g["type"] for g in graders} <= {"tool_used", "regex", "llm"}
    for grader in graders:
        if grader["type"] == "tool_used":
            assert f"ak:{agent}" in grader["input_match"]
        else:
            assert grader.get("target", grader.get("focus")) == {"source": "file", "path": document}
