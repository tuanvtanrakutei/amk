"""run_batch.py against a fake claude: no test starts the real CLI, which costs money.

The fake is a small Python script that reads the prompt on stdin like `claude -p` does,
finds the group and the envelope the prompt names, writes the handoffs the prompt asked
for, records its arguments and its start and end times, and prints one JSON result - or
misbehaves the way a measured run did (a failed run that exits 0).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "modernize" / "scripts"))

import run_batch  # noqa: E402

REAL_COLLECT = run_batch.collect

FAKE = '''
import json, os, re, sys, time

here = os.path.dirname(os.path.abspath(__file__))
config = json.load(open(os.path.join(here, "fake.json")))
prompt = sys.stdin.read()
group = re.search(r"^- Group: (.+)$", prompt, re.M).group(1).strip()
envelope_path = re.search(r"^- Envelope: (.+)$", prompt, re.M).group(1).strip()
behaviour = config.get("groups", {}).get(group, config.get("default", {}))


def note(event):
    line = json.dumps({"group": group, "event": event, "time": time.time(), "argv": sys.argv[1:],
                       "cwd": os.getcwd()})
    os.makedirs(os.path.join(here, "calls"), exist_ok=True)
    with open(os.path.join(here, "calls", group + "-" + event + ".json"), "w") as out:
        out.write(line)


note("start")
if config.get("marker"):
    open(config["marker"], "w").write("spawned")
time.sleep(behaviour.get("sleep", 0))
mode = behaviour.get("mode", "ok")
if behaviour.get("handoff", True) and mode in ("ok", "error", "budget"):
    envelope = json.load(open(envelope_path))
    for screen in envelope["screens"]:
        path = envelope["handoff_path"].replace("{screen_key}", screen["screen_key"])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        json.dump({"screen": screen["screen"], "group": group, "status": "complete"}, open(path, "w"))
note("end")
result = {"type": "result", "subtype": "success", "is_error": False, "result": "done",
          "total_cost_usd": behaviour.get("cost", 0.25), "session_id": "session-" + group, "num_turns": 3}
code = 0
if mode == "error":
    result.update(subtype="error_during_execution", is_error=True, terminal_reason="aborted")
elif mode == "budget":
    result.update(subtype="error_max_budget_usd", is_error=True, terminal_reason="budget_exhausted",
                  errors=["Reached maximum budget"])
elif mode == "garbage":
    print("this is not json at all")
    sys.exit(0)
elif mode == "exit3":
    code = 3
print(json.dumps(result))
sys.exit(code)
'''


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8", newline="\n")


def make_batch(tmp_path: Path, groups: dict[str, list[str]], behaviours: dict | None = None,
               default: dict | None = None) -> dict:
    repo = tmp_path / "repo"
    docs = repo / "docs"
    batch_dir = repo / ".ak" / "batches" / "b1"
    docs.mkdir(parents=True)
    (docs / "Screens_Registry.md").write_text("registry\n", encoding="utf-8", newline="\n")
    (docs / "Known_Issues.md").write_text("issues\n", encoding="utf-8", newline="\n")
    entries = []
    for group_id, screens in groups.items():
        envelope = {
            "task_id": f"b1-GRP-{group_id}", "run_id": "b1", "role": "screen_group", "module": group_id,
            "screens": [{"screen": s, "screen_key": s.lower()} for s in screens],
            "screen_order": screens, "stages": ["1", "2", "3a", "3b", "4a", "4b"], "stops_after": "4b",
            "input_paths": [f"{docs.as_posix()}/PROJECT_CONFIG.md"],
            "write_paths": [f"{docs.as_posix()}/Screen_plans/{s}.md" for s in screens]
            + [f"{(tmp_path / 'backend' / group_id).as_posix()}/"],
            "forbidden_writes": [f"{docs.as_posix()}/Screens_Registry.md"],
            "commands_allowed": ["docker compose exec backend pytest", "pnpm lint"],
            "stack_lock": {"lock": (repo / ".ak" / "locks" / "stack.lock").as_posix(),
                           "wrap": ["python", "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/stack_lock.py",
                                    "--lock", "X", "--"],
                           "stages": ["4a", "4b"]},
            "handoff_path": f"{batch_dir.as_posix()}/handoffs/{{screen_key}}.json",
        }
        write_json(batch_dir / f"envelope-{group_id}.json", envelope)
        entries.append({"id": group_id, "module": group_id, "screens": screens,
                        "envelope": f"envelope-{group_id}.json", "handoffs_dir": "handoffs"})
    write_json(batch_dir / "batch.json", {
        "version": 1, "batch_id": "b1", "repo": str(repo), "docs_dir": str(docs), "batch_dir": str(batch_dir),
        "requested": [s for screens in groups.values() for s in screens], "groups": entries, "held": []})
    fake_dir = tmp_path / "fake"
    fake_dir.mkdir()
    (fake_dir / "fake.py").write_text(FAKE, encoding="utf-8", newline="\n")
    write_json(fake_dir / "fake.json", {"groups": behaviours or {}, "default": default or {},
                                        "marker": str(fake_dir / "marker.txt")})
    return {"repo": repo, "docs": docs, "batch": batch_dir, "fake": fake_dir / "fake.py",
            "fake_dir": fake_dir}


@pytest.fixture(autouse=True)
def no_collect(monkeypatch):
    """collect_batch.py is another worker's file; these tests only record that it would run."""
    calls = []
    monkeypatch.setattr(run_batch, "collect", lambda batch_dir, repo, json_mode: calls.append((batch_dir, repo)))
    return calls


def run(env: dict, *extra: str, capsys=None) -> int:
    return run_batch.main(["--batch", str(env["batch"]), "--claude", str(env["fake"]), *extra])


def run_json(env: dict) -> dict:
    return json.loads((env["batch"] / "run.json").read_text(encoding="utf-8"))


def calls(env: dict) -> list[dict]:
    folder = env["fake_dir"] / "calls"
    if not folder.is_dir():
        return []
    items = [json.loads(path.read_text(encoding="utf-8")) for path in folder.glob("*.json")]
    return sorted(items, key=lambda item: item["time"])


def group_row(run_data: dict, group_id: str) -> dict:
    return next(row for row in run_data["groups"] if row["id"] == group_id)


def test_a_successful_group_is_finished_and_its_handoff_exists(tmp_path):
    env = make_batch(tmp_path, {"order": ["OrderEntry", "OrderList"]})

    assert run(env) == 0

    row = group_row(run_json(env), "order")
    assert row["status"] == "finished"
    assert row["is_error"] is False
    assert row["subtype"] == "success"
    assert row["session_id"] == "session-order"
    assert row["cost_usd"] == 0.25
    assert row["returncode"] == 0
    assert row["log"] == "logs/order.json"
    assert isinstance(row["duration_s"], float)
    assert (env["batch"] / "logs" / "order.json").is_file()
    assert (env["batch"] / "logs" / "order.err").is_file()
    assert (env["batch"] / "handoffs" / "orderentry.json").is_file()
    assert (env["batch"] / "handoffs" / "orderlist.json").is_file()


def test_run_json_has_the_documented_shape_and_sums_the_cost(tmp_path):
    env = make_batch(tmp_path, {"a": ["A1"], "b": ["B1"], "c": ["C1"]},
                     behaviours={"a": {"cost": 0.10}, "b": {"cost": 0.20}, "c": {"cost": 0.30}})

    assert run(env) == 0

    data = run_json(env)
    assert list(data) == ["batch_id", "started", "finished", "groups", "total_cost_usd"]
    assert data["batch_id"] == "b1"
    assert data["started"].endswith("Z") and data["finished"].endswith("Z")
    assert data["started"] <= data["finished"]
    assert [row["id"] for row in data["groups"]] == ["a", "b", "c"]
    assert set(data["groups"][0]) == {"id", "status", "subtype", "terminal_reason", "is_error", "cost_usd",
                                      "duration_s", "session_id", "log", "returncode"}
    assert data["total_cost_usd"] == pytest.approx(0.60)


def test_is_error_true_with_exit_zero_is_a_failure(tmp_path):
    env = make_batch(tmp_path, {"a": ["A1"], "b": ["B1"]}, behaviours={"a": {"mode": "error"}})

    assert run(env) == 1

    data = run_json(env)
    failed = group_row(data, "a")
    assert failed["status"] == "failed"
    assert failed["returncode"] == 0
    assert failed["is_error"] is True
    assert failed["subtype"] == "error_during_execution"
    assert failed["terminal_reason"] == "aborted"
    assert group_row(data, "b")["status"] == "finished"


def test_a_spent_budget_is_reported_as_budget(tmp_path):
    env = make_batch(tmp_path, {"a": ["A1"]}, behaviours={"a": {"mode": "budget", "cost": 0.151}})

    assert run(env) == 1

    row = group_row(run_json(env), "a")
    assert row["status"] == "budget"
    assert row["subtype"] == "error_max_budget_usd"
    assert row["terminal_reason"] == "budget_exhausted"
    assert row["cost_usd"] == pytest.approx(0.151)


def test_stdout_that_is_not_json_fails_even_with_exit_zero(tmp_path):
    env = make_batch(tmp_path, {"a": ["A1"]}, behaviours={"a": {"mode": "garbage"}})

    assert run(env) == 1

    row = group_row(run_json(env), "a")
    assert row["status"] == "failed"
    assert row["returncode"] == 0
    assert row["is_error"] is None
    assert row["cost_usd"] is None
    assert row["terminal_reason"] == "unparseable_stdout"


def test_a_nonzero_exit_fails_even_when_the_json_says_success(tmp_path):
    env = make_batch(tmp_path, {"a": ["A1"]}, behaviours={"a": {"mode": "exit3"}})

    assert run(env) == 1

    row = group_row(run_json(env), "a")
    assert row["status"] == "failed"
    assert row["returncode"] == 3
    assert row["is_error"] is False


def test_a_group_past_the_timeout_is_killed(tmp_path):
    env = make_batch(tmp_path, {"slow": ["S1"], "quick": ["Q1"]}, behaviours={"slow": {"sleep": 30}})

    assert run(env, "--timeout-min", "0.03") == 1

    data = run_json(env)
    slow = group_row(data, "slow")
    assert slow["status"] == "timeout"
    assert slow["duration_s"] < 20
    assert group_row(data, "quick")["status"] == "finished"
    assert not (env["batch"] / "handoffs" / "s1.json").exists()


def test_concurrency_is_bounded_by_max_parallel(tmp_path):
    names = {f"g{i}": [f"S{i}"] for i in range(5)}
    env = make_batch(tmp_path, names, default={"sleep": 0.8})

    assert run(env, "--max-parallel", "2") == 0

    spans: dict[str, list[float]] = {}
    for call in calls(env):
        spans.setdefault(call["group"], [None, None])[0 if call["event"] == "start" else 1] = call["time"]
    assert len(spans) == 5
    points = sorted([(s, 1) for s, _ in spans.values()] + [(e, -1) for _, e in spans.values()],
                    key=lambda item: (item[0], item[1]))
    running = peak = 0
    for _, delta in points:
        running += delta
        peak = max(peak, running)
    assert peak == 2


def test_only_runs_the_named_groups_and_lists_the_rest_as_not_started(tmp_path):
    env = make_batch(tmp_path, {"a": ["A1"], "b": ["B1"], "c": ["C1"]})

    code = run(env, "--only", "b")

    data = run_json(env)
    assert [row["status"] for row in data["groups"]] == ["not_started", "finished", "not_started"]
    assert {call["group"] for call in calls(env)} == {"b"}
    assert group_row(data, "a")["log"] is None
    assert code == 1


def test_only_naming_an_unknown_group_is_unusable(tmp_path, capsys):
    env = make_batch(tmp_path, {"a": ["A1"]})

    assert run(env, "--only", "zzz") == 2

    assert "zzz" in capsys.readouterr().err
    assert calls(env) == []


def test_dry_run_spawns_nothing_and_sums_the_budgets(tmp_path, capsys):
    env = make_batch(tmp_path, {"a": ["A1"], "b": ["B1"]})

    assert run(env, "--dry-run", "--budget-usd", "4") == 0

    out = capsys.readouterr().out
    assert not (env["fake_dir"] / "marker.txt").exists()
    assert calls(env) == []
    assert not (env["batch"] / "run.json").exists()
    assert not (env["batch"] / "logs").exists()
    assert "group a" in out and "group b" in out
    assert "--max-budget-usd 4" in out
    assert "8 in all" in out
    for line in out.splitlines():
        if "prompt on stdin" in line:
            assert len(line.split(": ", 1)[1]) <= 80


def test_dry_run_json_lists_commands_and_the_total(tmp_path, capsys):
    env = make_batch(tmp_path, {"a": ["A1"], "b": ["B1"]})

    assert run(env, "--dry-run", "--budget-usd", "2.5", "--json") == 0

    plan = json.loads(capsys.readouterr().out)
    assert plan["total_budget_usd"] == 5.0
    assert [item["id"] for item in plan["groups"]] == ["a", "b"]
    assert all(len(item["prompt_start"]) <= 80 for item in plan["groups"])


def test_the_command_line_carries_the_flags_and_the_default_tools(tmp_path):
    env = make_batch(tmp_path, {"order": ["OrderEntry"]})

    assert run(env, "--model", "haiku", "--budget-usd", "3", "--permission-mode", "acceptEdits") == 0

    argv = calls(env)[0]["argv"]
    assert argv[0] == "-p"
    assert argv[argv.index("--output-format") + 1] == "json"
    assert argv[argv.index("--model") + 1] == "haiku"
    assert argv[argv.index("--max-budget-usd") + 1] == "3"
    assert argv[argv.index("--permission-mode") + 1] == "acceptEdits"
    assert "--allowedTools" in argv
    tools = argv[argv.index("--allowedTools") + 1:]
    for base in ("Read", "Write", "Edit", "Glob", "Grep", "Agent"):
        assert base in tools
    assert "Bash(docker compose exec backend pytest:*)" in tools
    assert "Bash(pnpm lint:*)" in tools
    scripts = (PACKAGE / "modernize" / "scripts").as_posix()
    assert f"Bash(python {scripts}/stack_lock.py:*)" in tools
    assert f"Bash(python {scripts}/dev_stack.py:*)" in tools
    assert f"Bash(python {scripts}/screen_check.py:*)" in tools
    assert not any("${CLAUDE_PLUGIN_ROOT}" in tool for tool in tools)
    assert not any("Screens_Registry" in item for item in argv)
    assert str(Path(calls(env)[0]["cwd"]).resolve()) == str(env["repo"].resolve())


def test_folders_outside_the_repo_are_added_for_the_group(tmp_path):
    env = make_batch(tmp_path, {"order": ["OrderEntry"]})

    assert run(env) == 0

    argv = calls(env)[0]["argv"]
    added = argv[argv.index("--add-dir") + 1:argv.index("--allowedTools")]
    assert str(PACKAGE) in added
    assert str(tmp_path / "backend" / "order") in added
    assert not any(Path(item) == env["repo"] or Path(item).is_relative_to(env["repo"]) for item in added)


def test_allowed_tools_can_be_replaced(tmp_path):
    env = make_batch(tmp_path, {"a": ["A1"]})

    assert run(env, "--allowed-tools", "Read,Bash(make check:*) Grep") == 0

    argv = calls(env)[0]["argv"]
    assert argv[argv.index("--allowedTools") + 1:] == ["Read", "Bash(make check:*)", "Grep"]


def test_split_tools_keeps_a_rule_with_spaces_whole():
    assert run_batch.split_tools(["Read", "Bash(git log --oneline:*),Edit"]) == [
        "Read", "Bash(git log --oneline:*)", "Edit"]


def test_the_prompt_is_the_template_plus_the_run_block(tmp_path):
    env = make_batch(tmp_path, {"order": ["OrderEntry"]})

    assert run(env) == 0

    prompt = (env["batch"] / "logs" / "order.prompt.md").read_text(encoding="utf-8")
    template = (PACKAGE / "modernize" / "templates" / "group-agent-prompt.md").read_text(encoding="utf-8")
    assert prompt.startswith(template.split("${CLAUDE_PLUGIN_ROOT}")[0])
    assert "${CLAUDE_PLUGIN_ROOT}" not in prompt.split("## This run")[0]
    assert "- Group: order" in prompt
    assert f"- Envelope: {(env['batch'] / 'envelope-order.json').as_posix()}" in prompt
    assert "handoff_path" in prompt and "headless" in prompt and "Agent tool" in prompt
    assert "\r" not in prompt


def test_the_registry_and_the_issue_log_are_left_alone(tmp_path):
    env = make_batch(tmp_path, {"a": ["A1"]})
    before = {p.name: p.read_bytes() for p in env["docs"].iterdir()}

    assert run(env) == 0

    assert {p.name: p.read_bytes() for p in env["docs"].iterdir()} == before


def test_the_batch_is_collected_when_a_group_ran(tmp_path, no_collect):
    env = make_batch(tmp_path, {"a": ["A1"]})

    run(env)

    assert no_collect == [(env["batch"].resolve(), env["repo"])]


def test_nothing_is_collected_when_no_group_ran(tmp_path, no_collect):
    env = make_batch(tmp_path, {"a": ["A1"]})

    run(env, "--dry-run")

    assert no_collect == []


def test_a_missing_collect_script_is_skipped_with_a_note(tmp_path, monkeypatch, capsys):
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setattr(run_batch, "SCRIPTS", empty)

    REAL_COLLECT(tmp_path, tmp_path, False)

    assert "collect_batch.py is not present" in capsys.readouterr().err


def test_json_mode_prints_run_json_alone(tmp_path, capsys):
    env = make_batch(tmp_path, {"a": ["A1"]})

    assert run(env, "--json") == 0

    assert json.loads(capsys.readouterr().out) == run_json(env)


def test_unusable_input_exits_two(tmp_path, capsys):
    env = make_batch(tmp_path, {"a": ["A1"]})

    assert run_batch.main(["--batch", str(tmp_path / "nowhere"), "--claude", str(env["fake"])]) == 2
    assert run_batch.main(["--batch", str(env["batch"]), "--claude", str(tmp_path / "no-claude.py")]) == 2
    (env["batch"] / "envelope-a.json").unlink()
    assert run(env) == 2

    assert calls(env) == []
    assert "error:" in capsys.readouterr().err


def test_claude_missing_from_path_is_unusable(tmp_path, monkeypatch):
    env = make_batch(tmp_path, {"a": ["A1"]})
    monkeypatch.setattr(run_batch.shutil, "which", lambda name: None)

    assert run_batch.main(["--batch", str(env["batch"])]) == 2


def test_files_are_written_with_lf_only(tmp_path):
    env = make_batch(tmp_path, {"a": ["A1"]})

    run(env)

    for name in ("run.json", "logs/a.prompt.md"):
        assert b"\r" not in (env["batch"] / name).read_bytes()
    assert (env["batch"] / "run.json").read_bytes().endswith(b"}\n")
    assert not list(env["batch"].glob("run.json.*"))
