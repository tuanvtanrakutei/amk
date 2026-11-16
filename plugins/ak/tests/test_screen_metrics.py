"""The screen run measures: recorded events in, three numbers out, run as a real process."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE / "modernize" / "scripts" / "screen_metrics.py"
KEY = "order_list"


def run(docs: Path, *args: str, at: str | None = None) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SCRIPT), "--docs", str(docs), "--screen-key", KEY]
    if at:
        cmd += ["--at", at]
    return subprocess.run([*cmd, *args], capture_output=True, text=True, timeout=60)


def events(docs: Path) -> Path:
    return docs / "screens" / KEY / "evidence" / "run-events.jsonl"


def record_run(docs: Path) -> None:
    steps = [
        ("09:00:00", ("stage", "plan", "start")),
        ("09:05:00", ("gate", "G1", "pass")),
        ("09:10:00", ("gate", "G2", "fail")),
        ("09:12:00", ("gate", "G2", "pass")),
        ("09:15:00", ("stage", "plan", "end")),
        ("09:20:00", ("question", "Accept the default sort order?")),
        ("09:30:00", ("stage", "code-be", "start")),
        ("09:50:00", ("stage", "code-be", "end")),
        ("10:00:00", ("gate", "G4", "pass")),
    ]
    for clock, args in steps:
        done = run(docs, *args, at=f"2026-01-31T{clock}Z")
        assert done.returncode == 0, done.stderr


def test_the_report_computes_the_three_measures_from_the_events(tmp_path):
    record_run(tmp_path)

    done = run(tmp_path, "report", "--json")

    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout)
    assert result["questions"] == 1
    assert result["minutes"] == {"first_to_last": 60.0, "in_stages": 35.0}
    assert result["gates"]["measured"] == 3
    assert result["gates"]["passed_first_time"] == 2
    g2 = next(g for g in result["gates"]["detail"] if g["gate"] == "G2")
    assert g2 == {"gate": "G2", "first": "fail", "runs": 2, "last": "pass"}
    assert result["notes"] == []


def test_the_text_report_names_each_measure(tmp_path):
    record_run(tmp_path)

    out = run(tmp_path, "report").stdout

    assert "questions put to a person: 1" in out
    assert "minutes: 60.0 from the first event to the last; 35.0 inside stages" in out
    assert "gates passed first time: 2 of 3 (G1 pass, G2 fail (then pass after 2 runs), G4 pass)" in out


def test_events_are_written_with_unix_line_endings_in_the_evidence_folder(tmp_path):
    run(tmp_path, "question", "Which printer?", "--to", "lead", at="2026-01-31T09:00:00Z")

    raw = events(tmp_path).read_bytes()

    assert b"\r" not in raw
    assert json.loads(raw) == {"at": "2026-01-31T09:00:00Z", "event": "question", "to": "lead",
                               "text": "Which printer?"}


def test_the_old_layout_keeps_the_events_beside_the_test_results(tmp_path):
    old = tmp_path / "Test_Instruction" / KEY
    old.mkdir(parents=True)

    run(tmp_path, "gate", "G1", "pass", at="2026-01-31T09:00:00Z")

    assert (old / "run-events.jsonl").is_file()
    assert not (tmp_path / "screens").exists()


def test_a_screen_with_no_event_is_not_measured_and_exits_1(tmp_path):
    done = run(tmp_path, "report")

    assert done.returncode == 1
    assert "not measured: no event is recorded" in done.stdout


def test_nothing_is_guessed_for_a_stage_left_open_or_a_run_without_gates(tmp_path):
    run(tmp_path, "stage", "plan", "start", at="2026-01-31T09:00:00Z")
    run(tmp_path, "question", "Scope?", at="2026-01-31T09:30:00Z")

    result = json.loads(run(tmp_path, "report", "--json").stdout)

    assert result["minutes"] == {"first_to_last": 30.0, "in_stages": None}
    assert result["gates"]["measured"] == 0
    assert "stage plan was started and not ended; its time is left out" in result["notes"]
    assert any("gates passed first time not measured" in n for n in result["notes"])


def test_begin_keeps_the_earlier_run_and_starts_a_new_one(tmp_path):
    record_run(tmp_path)

    done = run(tmp_path, "begin", at="2026-02-01T09:00:00Z")
    run(tmp_path, "gate", "G1", "fail", at="2026-02-01T09:05:00Z")

    assert "run-events.1.jsonl" in done.stdout
    assert (events(tmp_path).with_name("run-events.1.jsonl")).is_file()
    result = json.loads(run(tmp_path, "report", "--json").stdout)
    assert result["events"] == 2
    assert result["gates"]["passed_first_time"] == 0


def test_a_line_that_is_not_an_event_stops_the_report(tmp_path):
    record_run(tmp_path)
    with events(tmp_path).open("a", encoding="utf-8", newline="\n") as out:
        out.write('{"event": "lunch"}\n')

    done = run(tmp_path, "report")

    assert done.returncode == 2
    assert "line 10 is not an event" in done.stderr


def test_a_missing_docs_folder_and_a_bad_time_are_refused(tmp_path):
    missing = run(tmp_path / "nowhere", "gate", "G1", "pass")
    bad_time = run(tmp_path, "gate", "G1", "pass", at="yesterday")

    assert missing.returncode == 2 and "no docs folder" in missing.stderr
    assert bad_time.returncode == 2 and "not a time" in bad_time.stderr
    assert not events(tmp_path).exists()


# Pauses and tokens (A147). The helpers record events at a given clock on 2026-01-31, or at a full time.

def at(clock: str) -> str:
    return clock if "T" in clock else f"2026-01-31T{clock}Z"


def record(docs: Path, steps: list[tuple[str, tuple[str, ...]]]) -> None:
    for clock, args in steps:
        done = run(docs, *args, at=at(clock))
        assert done.returncode == 0, (args, done.stderr)


def report(docs: Path) -> dict:
    done = run(docs, "report", "--json")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_tokens_on_a_stage_end_are_summed_per_stage_and_in_total(tmp_path):
    record(tmp_path, [
        ("09:00:00", ("stage", "plan", "start")),
        ("09:10:00", ("stage", "plan", "end", "--tokens", "300000", "--model", "opus")),
        ("09:10:00", ("stage", "code-be", "start")),
        ("09:30:00", ("stage", "code-be", "end", "--tokens", "200000", "--model", "sonnet")),
    ])

    tokens = report(tmp_path)["tokens"]
    text = run(tmp_path, "report").stdout

    assert tokens["recorded"] and tokens["total"] == 500000
    assert tokens["by_stage"] == [
        {"stage": "plan", "tokens": 300000, "entries": 1, "ends": 1, "models": ["opus"]},
        {"stage": "code-be", "tokens": 200000, "entries": 1, "ends": 1, "models": ["sonnet"]}]
    assert tokens["not_recorded"] == []
    assert "tokens: 500000 in all" in text
    assert "stage plan: 300000 (opus, 1 entry)" in text
    assert "stage code-be: 200000 (sonnet, 1 entry)" in text


def test_two_ends_of_one_stage_are_two_entries_that_add_up(tmp_path):
    record(tmp_path, [
        ("09:00:00", ("stage", "test-fe", "start")),
        ("09:30:00", ("stage", "test-fe", "end", "--tokens", "350000", "--model", "sonnet")),
        ("09:40:00", ("stage", "test-fe", "start")),
        ("09:50:00", ("stage", "test-fe", "end", "--tokens", "149000")),
    ])

    stage = report(tmp_path)["tokens"]["by_stage"][0]

    assert stage["tokens"] == 499000 and stage["entries"] == 2 and stage["ends"] == 2
    assert "stage test-fe: 499000 (sonnet, 2 entries)" in run(tmp_path, "report").stdout


def test_a_stage_that_ended_without_a_figure_is_listed_and_nothing_is_estimated(tmp_path):
    record(tmp_path, [
        ("09:00:00", ("stage", "plan", "start")),
        ("09:10:00", ("stage", "plan", "end", "--tokens", "300000")),
        ("09:10:00", ("stage", "code-be", "start")),
        ("09:30:00", ("stage", "code-be", "end")),
        ("09:30:00", ("stage", "review", "start")),
        ("09:40:00", ("stage", "review", "end", "--tokens", "100000")),
        ("09:40:00", ("stage", "review", "start")),
        ("09:50:00", ("stage", "review", "end")),
    ])

    tokens = report(tmp_path)["tokens"]
    text = run(tmp_path, "report").stdout

    assert tokens["total"] == 400000
    code = next(s for s in tokens["by_stage"] if s["stage"] == "code-be")
    assert code["tokens"] is None and code["entries"] == 0
    assert tokens["not_recorded"] == [{"stage": "code-be", "ends_without": 1},
                                      {"stage": "review", "ends_without": 1}]
    assert "not recorded: code-be, review (1 of 2 ends)" in text
    assert "stage code-be:" not in text.split("tokens:")[1]


def test_tokens_with_who_are_counted_outside_stages(tmp_path):
    record(tmp_path, [
        ("09:00:00", ("stage", "plan", "start")),
        ("09:10:00", ("stage", "plan", "end", "--tokens", "300000")),
        ("09:20:00", ("tokens", "500000", "--who", "parent", "--model", "fable")),
        ("09:30:00", ("tokens", "20000", "--who", "gate-runner", "--note", "pre-flight")),
        ("09:40:00", ("tokens", "5000", "--who", "gate-runner")),
    ])

    tokens = report(tmp_path)["tokens"]
    text = run(tmp_path, "report").stdout

    assert tokens["total"] == 825000
    assert tokens["outside_stages"] == [
        {"who": "parent", "tokens": 500000, "entries": 1, "models": ["fable"], "notes": []},
        {"who": "gate-runner", "tokens": 25000, "entries": 2, "models": [], "notes": ["pre-flight"]}]
    assert "outside stages, parent: 500000 (fable, 1 entry)" in text
    assert "outside stages, gate-runner: 25000 (2 entries; pre-flight)" in text
    assert json.loads(events(tmp_path).read_text(encoding="utf-8").splitlines()[2]) == {
        "at": "2026-01-31T09:20:00Z", "event": "tokens", "model": "fable", "tokens": 500000, "who": "parent"}


def test_a_token_count_that_is_not_a_whole_number_of_at_least_zero_is_refused(tmp_path):
    for bad in ("-5", "1.5", "abc", "1e3", ""):
        stage = run(tmp_path, "stage", "plan", "end", f"--tokens={bad}", at=at("09:00:00"))
        other = run(tmp_path, "tokens", bad, "--who", "parent", at=at("09:00:00"))
        assert stage.returncode == 2 and other.returncode == 2, bad
    assert not events(tmp_path).exists()
    assert run(tmp_path, "tokens", "0", "--who", "parent", at=at("09:00:00")).returncode == 0
    assert report(tmp_path)["tokens"]["total"] == 0


def test_tokens_belong_to_an_end_and_not_to_a_start(tmp_path):
    done = run(tmp_path, "stage", "plan", "start", "--tokens", "10", at=at("09:00:00"))

    assert done.returncode == 2 and "go with `end`" in done.stderr
    assert not events(tmp_path).exists()


def test_a_pause_inside_one_stage_comes_off_the_stage_the_stages_and_the_run(tmp_path):
    record(tmp_path, [
        ("09:00:00", ("begin",)),
        ("09:00:00", ("stage", "plan", "start")),
        ("09:30:00", ("gate", "G1", "pass")),
        ("10:00:00", ("pause", "usage limit", "--from", at("09:30:00"))),
        ("10:30:00", ("stage", "plan", "end")),
    ])

    result = report(tmp_path)
    text = run(tmp_path, "report").stdout

    assert result["minutes"] == {"first_to_last": 90.0, "in_stages": 90.0}  # the old numbers are as they were
    assert result["work_minutes"] == 60.0
    assert result["pauses"] == {"recorded": True, "count": 1, "minutes": 30.0, "detail": [
        {"reason": "usage limit", "from": "2026-01-31T09:30:00Z", "to": "2026-01-31T10:00:00Z", "minutes": 30.0}]}
    assert result["stage_minutes"] == {"summed": 90.0, "counted_once": 60.0, "by_stage": [
        {"stage": "plan", "minutes": 60.0, "paused_inside": 30.0}]}
    assert "minutes of work: 60.0 (the run's 90.0 minus 30.0 paused)" in text
    assert "pause: usage limit, 2026-01-31T09:30:00Z to 2026-01-31T10:00:00Z (30.0 minutes)" in text
    assert "inside stages counted once: 60.0" in text and "summed over stages: 90.0" in text
    assert "stage plan: 60.0 minutes, 30.0 paused inside left out" in text


def test_a_pause_spanning_two_stages_comes_off_each_of_them(tmp_path):
    record(tmp_path, [
        ("09:00:00", ("stage", "plan", "start")),
        ("09:40:00", ("stage", "plan", "end")),
        ("09:40:00", ("stage", "code-be", "start")),
        ("10:20:00", ("pause", "machine off", "--from", at("09:30:00"))),
        ("11:00:00", ("stage", "code-be", "end")),
    ])

    result = report(tmp_path)

    assert result["pauses"]["minutes"] == 50.0
    assert result["stage_minutes"]["by_stage"] == [
        {"stage": "plan", "minutes": 30.0, "paused_inside": 10.0},
        {"stage": "code-be", "minutes": 40.0, "paused_inside": 40.0}]
    assert result["stage_minutes"]["counted_once"] == 70.0
    assert result["work_minutes"] == 70.0


def test_overlapping_pauses_are_counted_once(tmp_path):
    record(tmp_path, [
        ("09:00:00", ("begin",)),
        ("10:00:00", ("pause", "usage limit", "--from", at("09:10:00"))),
        ("10:00:00", ("pause", "person away", "--from", at("09:30:00"), "--to", at("10:30:00"))),
        ("11:00:00", ("gate", "G1", "pass")),
    ])

    result = report(tmp_path)

    assert result["pauses"]["count"] == 2
    assert result["pauses"]["minutes"] == 80.0  # 09:10 to 10:30, not 50 + 60
    assert result["work_minutes"] == 40.0  # 120 minutes from first to last


def test_since_last_starts_the_pause_at_the_last_recorded_event(tmp_path):
    record(tmp_path, [
        ("09:00:00", ("begin",)),
        ("09:45:00", ("gate", "G1", "pass")),
        ("2026-02-01T08:00:00Z", ("pause", "stopped overnight", "--since-last")),
    ])

    pause = report(tmp_path)["pauses"]["detail"][0]

    assert pause["from"] == "2026-01-31T09:45:00Z" and pause["to"] == "2026-02-01T08:00:00Z"
    assert pause["minutes"] == 1335.0


def test_a_pause_that_cannot_belong_to_the_run_is_refused_and_not_recorded(tmp_path):
    record(tmp_path, [("09:00:00", ("begin",)), ("10:00:00", ("gate", "G1", "pass"))])
    before = events(tmp_path).read_text(encoding="utf-8")

    backwards = run(tmp_path, "pause", "x", "--from", at("09:50:00"), "--to", at("09:40:00"), at=at("10:30:00"))
    early = run(tmp_path, "pause", "x", "--from", at("08:00:00"), at=at("10:30:00"))
    since_last_in_the_past = run(tmp_path, "pause", "x", "--since-last", at=at("09:30:00"))
    neither = run(tmp_path, "pause", "x", at=at("10:30:00"))
    both = run(tmp_path, "pause", "x", "--since-last", "--from", at("09:30:00"), at=at("10:30:00"))

    assert backwards.returncode == 2 and "before it starts" in backwards.stderr
    assert early.returncode == 2 and "before the run's first event" in early.stderr
    assert since_last_in_the_past.returncode == 2 and "before it starts" in since_last_in_the_past.stderr
    assert neither.returncode == 2 and both.returncode == 2
    assert events(tmp_path).read_text(encoding="utf-8") == before


def test_a_pause_with_no_event_in_the_run_is_refused(tmp_path):
    done = run(tmp_path, "pause", "x", "--since-last", at=at("10:30:00"))

    assert done.returncode == 2 and "no event is recorded yet" in done.stderr
    assert not events(tmp_path).exists()


def test_stages_side_by_side_count_once_in_the_union_and_twice_in_the_sum(tmp_path):
    record(tmp_path, [
        ("09:00:00", ("stage", "code-be", "start")),
        ("09:00:00", ("stage", "code-fe", "start")),
        ("10:00:00", ("stage", "code-be", "end")),
        ("10:30:00", ("stage", "code-fe", "end")),
    ])

    result = report(tmp_path)

    assert result["minutes"] == {"first_to_last": 90.0, "in_stages": 150.0}
    assert result["stage_minutes"]["summed"] == 150.0
    assert result["stage_minutes"]["counted_once"] == 90.0
    assert result["pauses"]["recorded"] is False


def test_a_file_written_before_pauses_and_tokens_prints_the_old_numbers_and_says_nothing_was_recorded(tmp_path):
    record_run(tmp_path)

    result = report(tmp_path)
    out = run(tmp_path, "report").stdout

    assert result["minutes"] == {"first_to_last": 60.0, "in_stages": 35.0}
    assert result["pauses"] == {"recorded": False, "count": 0, "minutes": None, "detail": []}
    assert result["work_minutes"] is None
    assert result["tokens"] == {"recorded": False, "total": None, "by_stage": [
        {"stage": "plan", "tokens": None, "entries": 0, "ends": 1, "models": []},
        {"stage": "code-be", "tokens": None, "entries": 0, "ends": 1, "models": []}],
        "outside_stages": [], "not_recorded": []}
    assert "questions put to a person: 1" in out
    assert "minutes: 60.0 from the first event to the last; 35.0 inside stages" in out
    assert "gates passed first time: 2 of 3 (G1 pass, G2 fail (then pass after 2 runs), G4 pass)" in out
    assert "pauses: no pause recorded" in out
    assert "tokens: no tokens recorded" in out
    assert "minutes of work" not in out and "not recorded:" not in out
    assert not any(line.startswith("# ") for line in out.splitlines())


def test_a_pause_or_token_line_the_file_cannot_hold_stops_the_report(tmp_path):
    record_run(tmp_path)
    with events(tmp_path).open("a", encoding="utf-8", newline="\n") as out:
        out.write('{"at": "2026-01-31T10:01:00Z", "event": "pause", "reason": "x"}\n')

    done = run(tmp_path, "report")

    assert done.returncode == 2 and "a pause needs from and to" in done.stderr
    with events(tmp_path).open("w", encoding="utf-8", newline="\n") as out:
        out.write('{"at": "2026-01-31T10:01:00Z", "event": "tokens", "who": "parent", "tokens": -3}\n')
    done = run(tmp_path, "report")
    assert done.returncode == 2 and "tokens must be a whole number" in done.stderr


def test_the_json_keys_are_stable(tmp_path):
    record(tmp_path, [
        ("09:00:00", ("stage", "plan", "start")),
        ("09:10:00", ("pause", "x", "--from", at("09:05:00"))),
        ("09:30:00", ("stage", "plan", "end", "--tokens", "10", "--model", "opus")),
        ("09:30:00", ("tokens", "5", "--who", "parent")),
    ])

    result = report(tmp_path)

    assert {"screen_key", "events", "notes", "first", "last", "questions", "minutes", "gates",
            "pauses", "work_minutes", "stage_minutes", "tokens"} <= set(result)
    assert set(result["pauses"]) == {"recorded", "count", "minutes", "detail"}
    assert set(result["pauses"]["detail"][0]) == {"reason", "from", "to", "minutes"}
    assert set(result["stage_minutes"]) == {"summed", "counted_once", "by_stage"}
    assert set(result["stage_minutes"]["by_stage"][0]) == {"stage", "minutes", "paused_inside"}
    assert set(result["tokens"]) == {"recorded", "total", "by_stage", "outside_stages", "not_recorded"}
    assert set(result["tokens"]["by_stage"][0]) == {"stage", "tokens", "entries", "ends", "models"}
    assert set(result["tokens"]["outside_stages"][0]) == {"who", "tokens", "entries", "models", "notes"}


def test_a_run_of_overlapping_stage_pairs_with_a_night_stopped_by_a_limit(tmp_path):
    # Invented numbers in the shape of a real run: 3a beside 3b, 4a beside 4b, a usage limit that
    # stopped both tests overnight, a fresh agent after a lost one, the parent's own tokens.
    record(tmp_path, [
        ("09:00:00", ("begin",)),
        ("09:00:00", ("stage", "plan", "start")),
        ("09:30:00", ("stage", "plan", "end", "--tokens", "300000", "--model", "opus")),
        ("09:30:00", ("stage", "code-be", "start")),
        ("09:30:00", ("stage", "code-fe", "start")),
        ("10:30:00", ("stage", "code-be", "end", "--tokens", "200000", "--model", "sonnet")),
        ("11:00:00", ("stage", "code-fe", "end", "--tokens", "250000", "--model", "sonnet")),
        ("11:00:00", ("stage", "test-be", "start")),
        ("11:00:00", ("stage", "test-fe", "start")),
        ("12:00:00", ("gate", "G3", "pass")),
        ("2026-02-01T08:00:00Z", ("pause", "usage limit, stopped overnight", "--since-last")),
        ("2026-02-01T09:00:00Z", ("stage", "test-be", "end", "--tokens", "350000", "--model", "sonnet")),
        ("2026-02-01T09:20:00Z", ("tokens", "149000", "--who", "tester-2", "--model", "sonnet",
                                  "--note", "fresh agent after a lost one")),
        ("2026-02-01T09:30:00Z", ("stage", "test-fe", "end", "--tokens", "400000", "--model", "sonnet")),
        ("2026-02-01T09:35:00Z", ("gate", "G4", "pass")),
        ("2026-02-01T09:35:00Z", ("tokens", "500000", "--who", "parent", "--model", "fable")),
    ])

    result = report(tmp_path)

    wall = result["minutes"]["first_to_last"]
    assert wall == 1475.0
    assert result["work_minutes"] == 275.0 < wall
    stages = result["stage_minutes"]
    assert stages["summed"] == 2850.0
    assert stages["counted_once"] == 270.0 < stages["summed"]
    assert [(s["stage"], s["minutes"]) for s in stages["by_stage"]] == [
        ("plan", 30.0), ("code-be", 60.0), ("code-fe", 90.0), ("test-be", 120.0), ("test-fe", 150.0)]
    assert result["tokens"]["total"] == 300000 + 200000 + 250000 + 350000 + 400000 + 149000 + 500000
    assert result["tokens"]["not_recorded"] == []
