from __future__ import annotations

import json
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "modernize" / "scripts"))

import dev_stack  # noqa: E402
import stage_brief  # noqa: E402

REGISTRY = """# Registry

| screen | screen_key | url_segment | module | module_prefix | fe_route | status_be | status_fe |
|---|---|---|---|---|---|---|---|
| Widget Entry | widget-entry | widgets | sales | SAL | /widgets | implemented | not_started |
| Other Screen | other-screen | others | sales | SAL | /others | not_started | not_started |
"""


def make_docs(tmp_path: Path, stage: str = "code-be", missing: str = "", unfilled: str = "",
              values: dict[str, str] | None = None) -> Path:
    """`values` replaces the invented `value-of-<KEY>` of a row, and adds a row the card does not use."""
    docs = tmp_path / "docs"
    docs.mkdir(parents=True)
    (docs / "Screens_Registry.md").write_text(REGISTRY, encoding="utf-8", newline="\n")
    rows = ["| Key | Value | Note |", "|---|---|---|"]
    given = values or {}
    for key in sorted(set(stage_brief.card_keys(stage)) | {"AK_RUN_DIR"} | set(given)):
        if key == missing:
            continue
        value = "{{%s}}" % key if key == unfilled else given.get(key, "n/a" if key == "AK_RUN_DIR" else f"value-of-{key}")
        rows.append(f"| `{key}` | `{value}` | note |")
    (docs / "PROJECT_CONFIG.md").write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    return docs


def make_worktree(tmp_path: Path, slug: str, stage: str = "code-be", values: dict[str, str] | None = None) -> tuple[Path, Path]:
    """(docs, main checkout): `repo/.git` is a folder, `repo/.claude/worktrees/<slug>/.git` a file that
    points into it, as git writes them; the docs are `repo/docs`."""
    repo = (tmp_path / "repo").resolve()
    (repo / ".git").mkdir(parents=True)
    tree = repo / ".claude" / "worktrees" / slug
    tree.mkdir(parents=True)
    (tree / ".git").write_text(f"gitdir: {repo / '.git' / 'worktrees' / slug}\n", encoding="utf-8", newline="\n")
    return make_docs(repo, stage, values=values), repo


def run(capsys, docs: Path, *extra: str, screen: str = "Widget Entry", stage: str = "code-be") -> tuple[int, str, str]:
    code = stage_brief.main(["--docs", str(docs), "--screen", screen, "--stage", stage, *extra])
    out = capsys.readouterr()
    return code, out.out, out.err


@pytest.fixture(autouse=True)
def no_env_run_dir(monkeypatch):
    monkeypatch.delenv("AK_RUN_DIR", raising=False)


def test_key_used_by_the_card_is_resolved(tmp_path, capsys):
    keys = stage_brief.card_keys("code-be")
    assert keys
    code, out, _ = run(capsys, make_docs(tmp_path))
    assert code == 0
    first = next(k for k in keys if k != "AK_RUN_DIR")
    assert f"{first} = value-of-{first}" in out


def test_missing_and_unfilled_keys_are_marked(tmp_path, capsys):
    keys = [k for k in stage_brief.card_keys("code-be") if k != "AK_RUN_DIR"]
    docs = make_docs(tmp_path, missing=keys[0], unfilled=keys[1])
    code, out, _ = run(capsys, docs)
    assert code == 0
    assert f"{keys[0]} = MISSING" in out
    assert f"{keys[1]} = UNFILLED" in out
    assert "stops the stage" in out


def test_screen_found_by_name_and_by_key(tmp_path, capsys):
    docs = make_docs(tmp_path)
    for given in ("Widget Entry", "widget-entry"):
        code, out, _ = run(capsys, docs, screen=given)
        assert code == 0
        assert "screen_key = widget-entry" in out
        assert "fe_route = /widgets" in out
        assert "status_fe = not_started" in out
        assert "Other Screen" not in out


def test_unknown_screen_and_unknown_card_exit_2(tmp_path, capsys):
    docs = make_docs(tmp_path)
    assert run(capsys, docs, screen="No Such")[0] == 2
    code, _, err = run(capsys, docs, stage="no-such-card")
    assert code == 2 and "unknown card" in err


def test_missing_config_or_registry_exits_2(tmp_path, capsys):
    docs = make_docs(tmp_path)
    (docs / "PROJECT_CONFIG.md").unlink()
    assert run(capsys, docs)[0] == 2
    docs2 = make_docs(tmp_path / "second")
    (docs2 / "Screens_Registry.md").unlink()
    assert run(capsys, docs2)[0] == 2


def test_card_names_come_from_cards_json_and_every_card_has_files():
    names = stage_brief.card_names()
    assert "parent" in names and "code-be" in names
    for name in names:
        assert stage_brief.card_files(name)


def test_tier_phase_gates(tmp_path, capsys):
    run_dir = tmp_path / "ak"
    run_dir.mkdir()
    (run_dir / "run-state.json").write_text(
        json.dumps({"phase_gates": {"phase2": "PUBLISHED", "phase4": "NOT_REQUESTED", "phase5": "PENDING"}}),
        encoding="utf-8", newline="\n")
    code, out, _ = run(capsys, make_docs(tmp_path), "--ak", str(run_dir))
    assert code == 0
    assert "tier = phase_gates" in out
    assert "phase2 = PUBLISHED" in out and "phase4 = NOT_REQUESTED" in out and "phase5 = PENDING" in out


def test_tier_lock(tmp_path, capsys):
    run_dir = tmp_path / "repo" / "extraction"
    run_dir.mkdir(parents=True)
    (run_dir / "extraction.lock.json").write_text(
        json.dumps({"workspace": "/some/workspace", "phases": {"2": "PUBLISHED"}}), encoding="utf-8", newline="\n")
    code, out, _ = run(capsys, make_docs(tmp_path), "--ak", str(run_dir))
    assert code == 0
    assert "tier = lock" in out
    assert "2: PUBLISHED" in out
    assert "sync_extraction.py" in out and "--check" in out and "/some/workspace" in out


def test_tier_conformance(tmp_path, capsys):
    run_dir = tmp_path / "ws"
    (run_dir / "output").mkdir(parents=True)
    (run_dir / "manifest.yaml").write_text("app: x\n", encoding="utf-8", newline="\n")
    code, out, _ = run(capsys, make_docs(tmp_path), "--ak", str(run_dir))
    assert code == 0
    assert "tier = conformance" in out
    root = stage_brief.PLUGIN_ROOT
    assert f'python "{root / "scripts" / "ak.py"}" conformance --outputs {run_dir / "output"}' in out


def test_tier_none_for_empty_folder_na_and_environment(tmp_path, capsys, monkeypatch):
    docs = make_docs(tmp_path)
    empty = tmp_path / "empty"
    empty.mkdir()
    assert "tier = none" in run(capsys, docs, "--ak", str(empty))[1]
    assert "tier = none" in run(capsys, docs)[1]  # config says n/a
    run_dir = tmp_path / "envrun"
    run_dir.mkdir()
    (run_dir / "run-state.json").write_text('{"phase_gates": {}}', encoding="utf-8", newline="\n")
    monkeypatch.setenv("AK_RUN_DIR", str(run_dir))
    assert "tier = phase_gates" in run(capsys, docs)[1]


def test_plugin_root_is_absolute_and_holds_the_cards(tmp_path, capsys):
    code, out, _ = run(capsys, make_docs(tmp_path))
    first = out.splitlines()[1]
    root = Path(first)
    assert root.is_absolute()
    assert (root / "modernize" / "cards").is_dir() and (root / "scripts").is_dir()
    assert "${CLAUDE_PLUGIN_ROOT}" in out


def test_json_parses(tmp_path, capsys):
    code, out, _ = run(capsys, make_docs(tmp_path), "--json", stage="parent")
    brief = json.loads(out)
    assert code == 0
    assert brief["registry"]["screen_key"] == "widget-entry"
    assert Path(brief["plugin_root"]).is_absolute()
    assert brief["evidence"]["tier"] == "none"
    assert brief["stage"] == "parent"


def test_writes_no_file(tmp_path, capsys):
    docs = make_docs(tmp_path)
    before = sorted(p.name for p in tmp_path.rglob("*"))
    run(capsys, docs)
    assert sorted(p.name for p in tmp_path.rglob("*")) == before


# --- --worktree: the commands reach the worktree's containers --------------------------------------

COMPOSE_LINT = "docker compose -f .docker/c.yml exec -T web_backend ./scripts/lint.sh"
COMPOSE_E2E = "docker compose -f .docker/c.yml --profile e2e run --rm --no-deps -T web_e2e npx playwright test"


def brief_of(capsys, docs: Path, repo: Path, slug: str = "f-12", stage: str = "code-be") -> dict:
    code, out, err = run(capsys, docs, "--worktree", slug, "--repo", str(repo), "--json", stage=stage)
    assert code == 0, err
    return json.loads(out)


def test_without_worktree_the_commands_are_printed_as_configured(tmp_path, capsys):
    docs = make_docs(tmp_path, values={"LINT_CMD": COMPOSE_LINT})
    code, out, _ = run(capsys, docs)
    assert code == 0
    assert f"LINT_CMD = {COMPOSE_LINT}" in out
    assert "# Worktree" not in out and "worktree" not in json.loads(run(capsys, docs, "--json")[1])


def test_worktree_rewrites_a_compose_exec_command_into_worktree_exec(tmp_path, capsys):
    docs, repo = make_worktree(tmp_path, "f-12", values={"LINT_CMD": COMPOSE_LINT})
    code, out, _ = run(capsys, docs, "--worktree", "f-12")
    assert code == 0
    script = stage_brief.DEV_STACK
    assert f'LINT_CMD = python "{script}" worktree exec f-12 --repo "{repo}" --service web_backend -- ./scripts/lint.sh' in out
    assert "# Worktree\nWORKTREE = f-12\n" in out
    assert f"WORKTREE_DIR = {repo / '.claude' / 'worktrees' / 'f-12'}" in out
    assert f"LINT_CMD: rewritten from: {COMPOSE_LINT}" in out


def test_worktree_rewrites_the_e2e_command_into_worktree_e2e_ending_with_dashdash(tmp_path, capsys):
    docs, repo = make_worktree(tmp_path, "f-12", stage="test-fe", values={"FE_E2E_TEST_CMD": COMPOSE_E2E})
    brief = brief_of(capsys, docs, repo, stage="test-fe")
    assert brief["config"]["FE_E2E_TEST_CMD"] == f'python "{stage_brief.DEV_STACK}" worktree e2e f-12 --repo "{repo}" --'
    assert brief["worktree"]["rewritten"]["FE_E2E_TEST_CMD"] == COMPOSE_E2E


def test_worktree_carries_env_workdir_and_user_and_keeps_what_it_cannot_carry(tmp_path, capsys):
    docs, repo = make_worktree(tmp_path, "f-12", values={
        "LINT_CMD": "docker compose exec -T -e A=1 --workdir /app -u root web_backend sh -c 'ruff check .'",
        "FE_LINT_CMD": "docker compose exec --privileged web_frontend pnpm run lint"})
    brief = brief_of(capsys, docs, repo)
    assert brief["config"]["LINT_CMD"].endswith(
        "--service web_backend -e A=1 -w /app -u root -- sh -c 'ruff check .'")
    assert brief["config"]["FE_LINT_CMD"] == "docker compose exec --privileged web_frontend pnpm run lint"
    why = brief["worktree"]["kept"]["FE_LINT_CMD"]
    assert why.startswith("option --privileged has no worktree equivalent")
    assert "reaches the main stack's containers" in why


@pytest.mark.parametrize("line, reason", [
    ("docker compose exec -e NOVALUE web_backend ls", "option -e NOVALUE is not a form worktree exec takes"),
    ("docker compose exec -w -x web_backend ls", "option -w -x is not a form worktree exec takes"),
    ("docker compose exec web_backend", "names no command after the service"),
    ("docker compose exec -T web_backend ruff check . > out.txt", "a pipe, a redirect or a command list"),
    ("docker compose exec -T web_backend ruff check . >> out.txt", "a pipe, a redirect or a command list"),
    ("docker compose exec -T web_backend ruff check . 2>&1", "a pipe, a redirect or a command list"),
    ("docker compose exec -T web_backend ./scripts/test.sh < in.txt", "a pipe, a redirect or a command list"),
    ("docker compose exec -T web_backend ./scripts/test.sh <in.txt", "a pipe, a redirect or a command list"),
    ("docker compose exec -T web_backend ./scripts/test.sh a<b", "a pipe, a redirect or a command list"),
    ("docker compose exec -T web_backend ./scripts/test.sh a<b>", "a pipe, a redirect or a command list"),
    ("docker compose exec -T web_backend ./scripts/test.sh --path=<module_path>", "a pipe, a redirect or a command list"),
    ("docker compose exec -T web_backend ./scripts/test.sh <module_path>> out.txt", "a pipe, a redirect or a command list"),
    ("docker compose exec -T web_backend ./scripts/test.sh <module path>", "a pipe, a redirect or a command list"),
    ("docker compose exec web_backend ruff check . && echo done", "a pipe, a redirect or a command list"),
    ("docker compose exec web_backend echo $HOME", "an expansion"),
    ('docker compose exec web_backend echo "$HOME"', "an expansion"),
    ("docker compose exec web_backend pytest tests/*.py", "the shell character '*'"),
    ("docker compose up -d", "not a docker compose exec or run line"),
    ("docker-compose exec web_backend ls", "not a docker compose exec or run line"),
    ("docker exec shop_backend ls", "not a docker compose exec or run line"),
])
def test_a_command_it_cannot_rewrite_with_certainty_is_kept_and_says_it_still_reaches_the_main_stack(
        tmp_path, capsys, line, reason):
    docs, repo = make_worktree(tmp_path, "f-12", values={"LINT_CMD": line})
    brief = brief_of(capsys, docs, repo)
    assert brief["config"]["LINT_CMD"] == line
    assert "LINT_CMD" not in brief["worktree"]["rewritten"]
    why = brief["worktree"]["kept"]["LINT_CMD"]
    assert reason in why
    assert "reaches the main stack's containers, not the worktree's" in why


def test_a_pipeline_is_kept_whole(tmp_path):
    # A config table cell cannot hold a `|`, so this goes to the function that decides.
    line = "docker compose exec -T web_backend ruff check . | tee out.txt"
    value, why = stage_brief.worktree_command("LINT_CMD", line, "f-12", tmp_path)
    assert value == line and why.startswith("the line has a pipe, a redirect or a command list")


def test_a_quoted_shell_character_is_data_and_does_not_stop_the_rewrite(tmp_path):
    line = "docker compose exec -T web_backend sh -c 'ruff check . | tee out; echo $?'"
    value, why = stage_brief.worktree_command("LINT_CMD", line, "f-12", tmp_path)
    assert why == "" and value.endswith("-- sh -c 'ruff check . | tee out; echo $?'")


TEMPLATE_TEST_CMD = "docker compose -f <compose> exec -T web_backend ./scripts/test.sh <module_path>"


def test_a_whole_angle_bracket_argument_is_a_placeholder_and_is_carried_through_unquoted(tmp_path):
    # The config template itself writes TEST_CMD this way; reading `<module_path>` as a redirect kept
    # the command Stage 4a runs most as configured, reaching the main stack.
    value, why = stage_brief.worktree_command("TEST_CMD", TEMPLATE_TEST_CMD, "f-12", tmp_path)
    assert why == ""
    assert value.endswith("--service web_backend -- ./scripts/test.sh <module_path>")
    assert "'<" not in value
    value, why = stage_brief.worktree_command(
        "TEST_CMD", "docker compose exec -T web_backend ./scripts/test.sh <module_path> <case-name>", "f-12", tmp_path)
    assert why == "" and value.endswith("-- ./scripts/test.sh <module_path> <case-name>")


def test_the_worktree_section_says_a_name_argument_is_to_be_replaced(tmp_path, capsys):
    docs, repo = make_worktree(tmp_path, "f-12", stage="test-be", values={"TEST_CMD": TEMPLATE_TEST_CMD})
    _, out, _ = run(capsys, docs, "--worktree", "f-12", "--repo", str(repo), stage="test-be")
    assert "A `<name>` argument is a placeholder: replace it with a value." in out
    assert "TEST_CMD: rewritten from: " + TEMPLATE_TEST_CMD in out


def test_worktree_keeps_a_command_that_is_not_a_compose_line(tmp_path, capsys):
    docs, repo = make_worktree(tmp_path, "f-12", values={"LINT_CMD": "pnpm run lint", "FE_LINT_CMD": "n/a - none"})
    brief = brief_of(capsys, docs, repo)
    assert brief["config"]["LINT_CMD"] == "pnpm run lint"
    assert brief["worktree"]["kept"]["LINT_CMD"] == (
        "not a docker compose exec or run line; run it from the worktree folder")
    assert "FE_LINT_CMD" not in brief["worktree"]["rewritten"] | brief["worktree"]["kept"]
    _, out, _ = run(capsys, docs, "--worktree", "f-12", "--repo", str(repo))
    assert "LINT_CMD: kept: not a docker compose exec or run line; run it from the worktree folder" in out


def test_an_unfilled_command_is_not_rewritten(tmp_path, capsys):
    docs, repo = make_worktree(tmp_path, "f-12", values={"LINT_CMD": COMPOSE_LINT, "FE_LINT_CMD": "{{FE_LINT_CMD}}"})
    brief = brief_of(capsys, docs, repo)
    assert brief["config"]["FE_LINT_CMD"] == "UNFILLED" and "FE_LINT_CMD" in brief["stopped_by"]
    assert list(brief["worktree"]["rewritten"]) == ["LINT_CMD"] and "FE_LINT_CMD" not in brief["worktree"]["kept"]


def test_the_main_checkout_is_found_from_a_folder_of_it_or_of_a_worktree(tmp_path):
    docs, repo = make_worktree(tmp_path, "f-12")
    tree = repo / ".claude" / "worktrees" / "f-12"
    (tree / "frontend").mkdir()
    assert stage_brief.main_checkout_of(docs) == repo
    assert stage_brief.main_checkout_of(repo) == repo
    assert stage_brief.main_checkout_of(tree) == repo
    assert stage_brief.main_checkout_of(tree / "frontend") == repo
    # git can also write the pointer relative to the worktree
    (tree / ".git").write_text("gitdir: ../../../.git/worktrees/f-12\n", encoding="utf-8", newline="\n")
    assert stage_brief.main_checkout_of(tree) == repo
    # a submodule's pointer is not a worktree's: it cannot be told, so it is not guessed
    (tree / ".git").write_text("gitdir: /elsewhere/.git/modules/sub\n", encoding="utf-8", newline="\n")
    assert stage_brief.main_checkout_of(tree) is None


def test_an_unknown_worktree_or_a_bad_slug_exits_2_and_says_what_to_do(tmp_path, capsys):
    docs, repo = make_worktree(tmp_path, "f-12")
    code, _, err = run(capsys, docs, "--worktree", "other", "--repo", str(repo))
    assert code == 2
    assert f"no worktree at {repo / '.claude' / 'worktrees' / 'other'}" in err
    assert "dev_stack.py worktree up <branch> --name other first" in err
    code, _, err = run(capsys, docs, "--worktree", "Bad Slug")
    assert code == 2 and "use 1-40 lower-case letters, digits and '-'" in err


def test_a_folder_in_no_checkout_exits_2_and_asks_for_repo(tmp_path, capsys, monkeypatch):
    docs = make_docs(tmp_path / "plain")
    monkeypatch.setattr(stage_brief, "main_checkout_of", lambda path: None)
    code, _, err = run(capsys, docs, "--worktree", "f-12")
    assert code == 2 and "is not inside a git checkout; pass --repo <main checkout>" in err


def test_json_carries_the_worktree_and_the_original_commands(tmp_path, capsys):
    docs, repo = make_worktree(tmp_path, "f-12", values={"LINT_CMD": COMPOSE_LINT})
    wt = brief_of(capsys, docs, repo)["worktree"]
    assert wt["slug"] == "f-12" and wt["main"] == str(repo)
    assert wt["dir"] == str(repo / ".claude" / "worktrees" / "f-12")
    assert wt["rewritten"]["LINT_CMD"] == COMPOSE_LINT


def test_writes_no_file_with_a_worktree(tmp_path, capsys):
    docs, repo = make_worktree(tmp_path, "f-12", values={"LINT_CMD": COMPOSE_LINT})
    before = sorted(str(p) for p in tmp_path.rglob("*"))
    run(capsys, docs, "--worktree", "f-12")
    assert sorted(str(p) for p in tmp_path.rglob("*")) == before


def test_the_script_runs_no_command_with_a_worktree(tmp_path, capsys, monkeypatch):
    docs, _ = make_worktree(tmp_path, "f-12", values={"LINT_CMD": COMPOSE_LINT})

    def refuse(*args, **kwargs):
        raise AssertionError("stage_brief must run no command")

    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)
    assert run(capsys, docs, "--worktree", "f-12")[0] == 0


# --- what stage_brief prints is what dev_stack accepts ---------------------------------------------

STACK = {
    "name": "shop",
    "services": {
        "web_frontend": {"ports": [{"target": 3000, "published": "3000"}]},
        "web_backend": {"ports": [{"target": 8000, "published": "8001"}]},
    },
}
STACK_ROWS = {
    "COMPOSE_FILE": ".docker/c.yml", "FRONTEND_SERVICE": "web_frontend", "BACKEND_SERVICE": "web_backend",
    "LINT_CMD": "docker compose -f .docker/c.yml exec -T -e A=1 -w /app -u app web_backend ./scripts/lint.sh",
    "FE_LINT_CMD": "docker compose -f .docker/c.yml exec -T web_frontend pnpm run lint",
    "FE_E2E_TEST_CMD": "docker compose -f .docker/c.yml exec -T web_frontend npm run test:e2e",
    "TEST_CMD": "docker compose -f .docker/c.yml exec -T web_backend ./scripts/test.sh <module_path>",
}


@pytest.fixture
def stack(tmp_path, monkeypatch):
    """A main checkout with a worktree `f-12`, its docs, and a docker and git that answer 'nothing there'."""
    docs, repo = make_worktree(tmp_path, "f-12", stage="test-be", values=STACK_ROWS)
    (repo / ".docker").mkdir()
    (repo / ".docker" / "c.yml").write_text("services: {}\n", encoding="utf-8", newline="\n")
    calls: list[list[str]] = []

    def fake_run(cmd, cwd, check=False, timeout=None):
        calls.append(list(cmd))
        if cmd[:3] == ["git", "rev-parse", "--path-format=absolute"]:
            return subprocess.CompletedProcess(cmd, 0, str(repo / ".git") + "\n", "")
        return subprocess.CompletedProcess(cmd, 1, "", "")

    monkeypatch.setattr(dev_stack, "run", fake_run)
    monkeypatch.setattr(dev_stack, "compose_config", lambda root, files, profiles=None: STACK)
    monkeypatch.setattr(dev_stack.subprocess, "run", lambda *a, **k: pytest.fail("a real command was run"))
    return docs, repo, calls


def printed_words(capsys, docs: Path, repo: Path, key: str) -> list[str]:
    """The words of one printed command after `dev_stack.py`, split as a shell would."""
    words = shlex.split(brief_of(capsys, docs, repo, stage="test-be")["config"][key])
    assert words[0] == "python" and Path(words[1]) == stage_brief.DEV_STACK
    return words[2:]


def dev_stack_dry_run(words: list[str], tail: list[str] = ()) -> int:
    """What a shell does with a printed command: its words, `--dry-run` before the first `--`, then `tail`."""
    assert words[0] == "worktree"
    cut = words.index("--")
    return dev_stack.worktree_main(words[1:cut] + ["--dry-run"] + words[cut:] + list(tail))


def test_a_rewritten_command_is_one_dev_stack_accepts(stack, capsys):
    docs, repo, calls = stack
    words = printed_words(capsys, docs, repo, "LINT_CMD")
    assert words[:3] == ["worktree", "exec", "f-12"]
    assert dev_stack_dry_run(words) == 0
    # The service is the backend's: the worktree's backend container, never the main stack's.
    assert capsys.readouterr().out.strip() == "would run docker exec -e A=1 -w /app -u app shop-wtbe-f-12 ./scripts/lint.sh"
    assert not any(c[:2] == ["docker", "compose"] for c in calls)


def test_a_backend_test_command_with_a_placeholder_is_one_dev_stack_accepts_once_it_is_filled(stack, capsys):
    docs, repo, calls = stack
    words = printed_words(capsys, docs, repo, "TEST_CMD")
    assert words[:3] == ["worktree", "exec", "f-12"] and words[-1] == "<module_path>"
    # The agent replaces the placeholder word with a value, as it would in the printed line.
    filled = words[:-1] + ["orders/tests"]
    assert dev_stack_dry_run(filled) == 0
    assert capsys.readouterr().out.strip() == "would run docker exec shop-wtbe-f-12 ./scripts/test.sh orders/tests"
    assert not any(c[:2] == ["docker", "compose"] for c in calls)


def test_a_rewritten_frontend_command_targets_the_worktrees_frontend_container(stack, capsys):
    docs, repo, _ = stack
    assert dev_stack_dry_run(printed_words(capsys, docs, repo, "FE_LINT_CMD")) == 0
    assert capsys.readouterr().out.strip() == "would run docker exec shop-wt-f-12 pnpm run lint"


def test_the_rewritten_e2e_command_takes_spec_paths_appended_or_after_dashdash(stack, capsys):
    docs, repo, _ = stack
    words = printed_words(capsys, docs, repo, "FE_E2E_TEST_CMD")
    assert words[:3] == ["worktree", "e2e", "f-12"] and words[-1] == "--"
    # FE_E2E_SPEC_ARGS `append`: the paths follow the command as they are.
    assert dev_stack_dry_run(words, ["e2e/a.spec.ts"]) == 0
    # FE_E2E_SPEC_ARGS `after --`: screen_specs.py prints `-- <paths>`; the second `--` reaches the runner.
    assert dev_stack_dry_run(words, ["--", "e2e/a.spec.ts"]) == 0
    assert dev_stack_dry_run(words) == 0
    assert capsys.readouterr().out.strip().splitlines() == [
        "would run docker exec shop-wt-f-12 npm run test:e2e e2e/a.spec.ts",
        "would run docker exec shop-wt-f-12 npm run test:e2e -- e2e/a.spec.ts",
        "would run docker exec shop-wt-f-12 npm run test:e2e"]


def test_the_printed_main_checkout_is_the_one_dev_stack_resolves(stack, capsys):
    docs, repo, calls = stack
    words = printed_words(capsys, docs, repo, "LINT_CMD")
    assert words[words.index("--repo") + 1] == str(repo)
    assert dev_stack_dry_run(words) == 0
    assert dev_stack.main_checkout(Path(words[words.index("--repo") + 1])) == repo


def test_worktree_brief_says_to_enter_the_worktree_and_where_the_docs_are_written(tmp_path, capsys):
    docs, repo = make_worktree(tmp_path, "f-12")  # the docs are in the main checkout, outside the worktree
    code, out, _ = run(capsys, docs, "--worktree", "f-12")
    assert code == 0
    assert "EnterWorktree" in out and "enter WORKTREE_DIR first" in out
    assert f"DOCS = {docs.resolve()} is outside WORKTREE_DIR" in out
    assert "run the gates on the final path" in out
    brief = brief_of(capsys, docs, repo)
    assert brief["worktree"]["docs_outside"] is True and brief["worktree"]["docs"] == str(docs.resolve())


def test_worktree_brief_stays_quiet_about_docs_that_are_inside_the_worktree(tmp_path, capsys):
    _, repo = make_worktree(tmp_path, "f-12")
    tree = repo / ".claude" / "worktrees" / "f-12"
    inside = make_docs(tree)
    code, out, err = run(capsys, inside, "--worktree", "f-12", "--repo", str(repo))
    assert code == 0, err
    assert "enter WORKTREE_DIR first" in out
    assert "is outside WORKTREE_DIR" not in out
