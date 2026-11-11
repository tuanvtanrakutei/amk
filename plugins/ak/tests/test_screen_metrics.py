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
