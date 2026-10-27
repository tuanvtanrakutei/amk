#!/usr/bin/env python3
"""Run a command while holding an exclusive lock, so two groups never use the stack at once.

    python stack_lock.py --lock FILE [--timeout SECONDS] [--stale-after SECONDS] -- COMMAND [ARGS...]

Screen groups of one batch run in parallel in one checkout against ONE docker stack. Two
test suites in the same backend container share a test database: the second drops or
truncates what the first is reading, and both fail in ways that look like defects in the
screens. The batch envelope therefore tells a group to run the commands of stages 4a and 4b
through this wrapper; the commands of different groups then queue instead of overlapping.

The lock is a file created with O_CREAT|O_EXCL, which is atomic on Windows and POSIX alike.
It holds the holder's pid, start time and a random token. A waiter polls every 0.5 s up to
`--timeout` (default 3600). A lock file whose modification time is older than
`--stale-after` (default 7200 s) was left by a crashed holder: it is removed, with a line on
stderr, and the waiter carries on. Release happens in `finally`, also on Ctrl+C and SIGTERM,
and only when the file still carries this process's token - a lock someone else took after
treating this one as stale is not theirs to delete.

COMMAND runs with inherited stdio. Its exit code is this script's exit code.

Exit status: COMMAND's own code; 2 timed out waiting (the holder's pid and age are printed)
or a usage error; 127 COMMAND could not be started; 130 interrupted.
"""
from __future__ import annotations

import argparse
import os
import secrets
import signal
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_TIMEOUT = 3600.0
DEFAULT_STALE_AFTER = 7200.0
POLL = 0.5


def read_holder(lock: Path) -> dict[str, str]:
    try:
        text = lock.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    fields = {}
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep:
            fields[key.strip()] = value.strip()
    return fields


def age_of(lock: Path) -> float | None:
    try:
        return time.time() - lock.stat().st_mtime
    except OSError:
        return None


def describe_holder(lock: Path) -> str:
    holder = read_holder(lock)
    age = age_of(lock)
    pid = holder.get("pid", "unknown")
    return f"held by pid {pid} for {int(age) if age is not None else '?'} s"


def try_create(lock: Path, token: str) -> bool:
    """Create the lock file; False when someone else holds it."""
    try:
        fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    except PermissionError:
        # Windows reports a file that is being deleted as access denied, not as existing.
        return False
    try:
        body = f"pid={os.getpid()}\nstarted={time.time():.3f}\ntoken={token}\n"
        os.write(fd, body.encode("utf-8"))
    finally:
        os.close(fd)
    return True


def remove_if_stale(lock: Path, stale_after: float) -> bool:
    """Remove a lock older than `stale_after`. True when this call removed it."""
    age = age_of(lock)
    if age is None or age <= stale_after:
        return False
    # Rename first: of two waiters that see the same stale file only one rename succeeds.
    grave = lock.with_name(f"{lock.name}.stale-{os.getpid()}-{secrets.token_hex(4)}")
    try:
        os.replace(str(lock), str(grave))
    except OSError:
        return False
    moved_age = age_of(grave)
    if moved_age is not None and moved_age <= stale_after:
        # The holder was replaced between the check and the rename: put the fresh lock back.
        try:
            os.link(str(grave), str(lock))
        except OSError:
            pass
        _unlink(grave)
        return False
    holder = read_holder(grave)
    _unlink(grave)
    print(f"stack_lock: removed a stale lock {lock} (pid {holder.get('pid', 'unknown')}, "
          f"{int(age)} s old, over --stale-after {stale_after:g})", file=sys.stderr)
    return True


def _unlink(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def acquire(lock: Path, token: str, timeout: float, stale_after: float, poll: float) -> bool:
    lock.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    announced = False
    while True:
        if try_create(lock, token):
            return True
        if remove_if_stale(lock, stale_after):
            continue
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            print(f"stack_lock: timed out after {timeout:g} s waiting for {lock}, "
                  f"{describe_holder(lock)}", file=sys.stderr)
            return False
        if not announced:
            print(f"stack_lock: waiting for {lock}, {describe_holder(lock)}", file=sys.stderr)
            announced = True
        time.sleep(min(poll, remaining))


def release(lock: Path, token: str) -> None:
    if read_holder(lock).get("token") == token:
        _unlink(lock)


def split_command(argv: list[str]) -> tuple[list[str], list[str]]:
    if "--" not in argv:
        return argv, []
    index = argv.index("--")
    return argv[:index], argv[index + 1:]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="stack_lock.py",
        usage="stack_lock.py --lock FILE [--timeout SECONDS] [--stale-after SECONDS] -- COMMAND [ARGS...]",
        description="Run COMMAND while holding an exclusive lock on FILE.")
    parser.add_argument("--lock", required=True, help="lock file; its folder is created when absent")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT,
                        help="seconds to wait for the lock (default 3600)")
    parser.add_argument("--stale-after", type=float, default=DEFAULT_STALE_AFTER,
                        help="a lock file older than this many seconds is a crashed holder's (default 7200)")
    parser.add_argument("--poll", type=float, default=POLL, help=argparse.SUPPRESS)
    return parser


def on_sigterm(signum, frame):  # noqa: ARG001
    raise SystemExit(143)


def main(argv: list[str] | None = None) -> int:
    own, command = split_command(list(sys.argv[1:] if argv is None else argv))
    parser = build_parser()
    args = parser.parse_args(own)
    if not command:
        parser.error("no COMMAND: put it after `--`")
    if args.timeout < 0 or args.stale_after <= 0 or args.poll <= 0:
        parser.error("--timeout must be >= 0, --stale-after and --poll > 0")

    lock = Path(args.lock)
    token = secrets.token_hex(8)
    try:
        signal.signal(signal.SIGTERM, on_sigterm)
    except (ValueError, OSError):
        pass  # not the main thread, or a platform without it

    try:
        if not acquire(lock, token, args.timeout, args.stale_after, args.poll):
            return 2
        try:
            return subprocess.run(command).returncode
        except OSError as exc:
            print(f"stack_lock: cannot start {command[0]!r}: {exc}", file=sys.stderr)
            return 127
    except KeyboardInterrupt:
        return 130
    finally:
        release(lock, token)


if __name__ == "__main__":
    sys.exit(main())
