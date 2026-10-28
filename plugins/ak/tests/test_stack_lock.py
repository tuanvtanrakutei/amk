"""The stack lock that keeps two groups' test suites from overlapping, run as a real process."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE / "modernize" / "scripts" / "stack_lock.py"

# Appends "<label> start <t>" and "<label> end <t>" to a log, with a pause between.
TIMED = (
    "import sys, time\n"
    "log, label, pause = sys.argv[1], sys.argv[2], float(sys.argv[3])\n"
    "open(log, 'a').write('%s start %f\\n' % (label, time.time()))\n"
    "time.sleep(pause)\n"
    "open(log, 'a').write('%s end %f\\n' % (label, time.time()))\n"
)


def lock_cmd(lock: Path, *options: str, command: list[str]) -> list[str]:
    return [sys.executable, str(SCRIPT), "--lock", str(lock), *options, "--", *command]


def run(lock: Path, *options: str, command: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(lock_cmd(lock, *options, command=command), capture_output=True,
                          text=True, timeout=60)


def py(code: str, *args: str) -> list[str]:
    return [sys.executable, "-c", code, *args]


def test_it_runs_the_command_and_returns_its_exit_code(tmp_path):
    lock = tmp_path / "locks" / "stack.lock"

    ok = run(lock, command=py("print('hello')"))
    bad = run(lock, command=py("import sys; sys.exit(7)"))

    assert ok.returncode == 0
    assert "hello" in ok.stdout
    assert bad.returncode == 7


def test_the_locks_folder_is_created_and_the_lock_is_released(tmp_path):
    lock = tmp_path / "a" / "b" / "stack.lock"
    seen = tmp_path / "seen.txt"

    result = run(lock, command=py("import sys, os; open(sys.argv[1], 'w').write(str(os.path.exists(sys.argv[2])))",
                                  str(seen), str(lock)))

    assert result.returncode == 0
    assert seen.read_text() == "True"          # held while the command ran
    assert lock.parent.is_dir()
    assert not lock.exists()                   # released afterwards


def test_the_lock_is_released_when_the_command_fails(tmp_path):
    lock = tmp_path / "stack.lock"

    result = run(lock, command=py("import sys; sys.exit(3)"))

    assert result.returncode == 3
    assert not lock.exists()


def test_a_command_that_cannot_start_exits_127_and_releases(tmp_path):
    lock = tmp_path / "stack.lock"

    result = run(lock, command=[str(tmp_path / "no-such-program")])

    assert result.returncode == 127
    assert "cannot start" in result.stderr
    assert not lock.exists()


def test_two_processes_serialize(tmp_path):
    lock = tmp_path / "stack.lock"
    log = tmp_path / "log.txt"
    script = tmp_path / "timed.py"
    script.write_text(TIMED, encoding="utf-8", newline="\n")

    first = subprocess.Popen(lock_cmd(lock, "--poll", "0.05", command=[sys.executable, str(script), str(log), "a", "1.0"]),
                             stderr=subprocess.PIPE, text=True)
    deadline = time.time() + 20
    while not log.exists() and time.time() < deadline:   # the first holds the lock once it logs
        time.sleep(0.02)
    second = subprocess.Popen(lock_cmd(lock, "--poll", "0.05", command=[sys.executable, str(script), str(log), "b", "0.1"]),
                              stderr=subprocess.PIPE, text=True)
    first.wait(timeout=60)
    second.wait(timeout=60)

    events = {}
    for line in log.read_text().splitlines():
        label, kind, stamp = line.split()
        events[(label, kind)] = float(stamp)
    assert first.returncode == 0 and second.returncode == 0
    assert events[("b", "start")] >= events[("a", "end")]


def test_a_wait_that_times_out_exits_2_and_names_the_holder(tmp_path):
    lock = tmp_path / "stack.lock"
    lock.write_text("pid=4242\nstarted=1\ntoken=other\n", encoding="utf-8")
    marker = tmp_path / "ran.txt"

    result = run(lock, "--timeout", "0.5", "--poll", "0.1",
                 command=py("open(__import__('sys').argv[1], 'w').write('x')", str(marker)))

    assert result.returncode == 2
    assert "timed out" in result.stderr
    assert "pid 4242" in result.stderr
    assert not marker.exists()                 # the command never ran
    assert lock.exists()                       # and the other holder's lock is untouched


def test_a_stale_lock_is_removed_with_a_note(tmp_path):
    lock = tmp_path / "stack.lock"
    lock.write_text("pid=4242\nstarted=1\ntoken=other\n", encoding="utf-8")
    old = time.time() - 100
    os.utime(lock, (old, old))

    result = run(lock, "--stale-after", "5", "--timeout", "5", command=py("print('ran')"))

    assert result.returncode == 0
    assert "ran" in result.stdout
    assert "stale" in result.stderr
    assert not lock.exists()
    assert not list(tmp_path.glob("stack.lock.stale-*"))


def test_a_fresh_lock_is_not_treated_as_stale(tmp_path):
    lock = tmp_path / "stack.lock"
    lock.write_text("pid=4242\nstarted=1\ntoken=other\n", encoding="utf-8")

    result = run(lock, "--stale-after", "600", "--timeout", "0.3", "--poll", "0.1", command=py("print('ran')"))

    assert result.returncode == 2
    assert "stale" not in result.stderr


def test_a_lock_taken_over_meanwhile_is_not_deleted_on_release(tmp_path):
    lock = tmp_path / "stack.lock"

    # The command stands in for a waiter that judged this holder stale and took the lock.
    result = run(lock, command=py("import sys; open(sys.argv[1], 'w').write('pid=1\\ntoken=other\\n')", str(lock)))

    assert result.returncode == 0
    assert lock.read_text() == "pid=1\ntoken=other\n"


def test_no_command_is_a_usage_error(tmp_path):
    result = subprocess.run([sys.executable, str(SCRIPT), "--lock", str(tmp_path / "x.lock")],
                            capture_output=True, text=True, timeout=60)

    assert result.returncode == 2
    assert "COMMAND" in result.stderr


def test_the_script_is_lf_only():
    assert b"\r" not in SCRIPT.read_bytes()
