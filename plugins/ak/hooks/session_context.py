#!/usr/bin/env python3
"""SessionStart hook: hand the agent the project's state it would otherwise look up by hand.

This is a sensor. It prints a short summary as additional context, never edits,
never formats, never creates a file, never runs docker or touches the network.

The plugin is installed for every project on the machine, so this fires in every
session. Outside a modernization project (no PROJECT_CONFIG.md within the same
search scope_sensor uses) it prints nothing and returns at once.

Each line exists because the corresponding thing was forgotten or done by hand:

  version floor   A project declares the lowest plugin version it runs on, and the
                  pipeline manuals are read from the installed plugin. An older install
                  reads manuals that do not match the project; the first stage then fails
                  in a way that looks like a project defect. Saying so at session start
                  costs one line.

  screen counts   An agent opened a session and asked what state the registry was in,
                  which a file read answers. The counts are only a summary: the
                  pre-flight of a stage still runs once per screen.

  open issues     The same for the issue log: a count of rows still open, with the
                  traceability ones apart, because a gate wrote them.

Deliberately NOT done here:

  Running validate-docs or any checker. Those take seconds on a large docs set and a
  hook that slows every session start gets turned off. The Stop hook runs the cheap
  checks on what changed.

  Anything that needs a subprocess other than `git`. Anything unreadable is skipped
  and the line is left out; a wrong number is worse than a missing one.

Always exits 0. A hook that crashes must not become the user's problem.
"""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HOOKS_DIR = os.path.dirname(os.path.abspath(__file__))
if HOOKS_DIR not in sys.path:
    sys.path.insert(0, HOOKS_DIR)

STATUS_ORDER = ("verified", "implemented", "partial", "blocked", "not_started")
OPEN_STATUSES = {"open", "in_progress"}
LAST_LINE = "pre-flight still runs once per screen (MASTER_WORKFLOW.md); this is only a summary"


def payload() -> dict:
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        data = json.loads(raw) if raw.strip() else {}
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def find_project(data: dict) -> str:
    """Path of PROJECT_CONFIG.md for the session's folder, or "".

    Searched the way scope_sensor.find_config does (the folder, then one level below it), but only
    from the session's folder up to the top of its git repository, and in that folder alone when it
    is not in one. Climbing past the repository looked one level below every parent, so any folder
    beside any parent that held a PROJECT_CONFIG.md made every session under that tree report a
    project that was not its own.
    """
    from scope_sensor import CONFIG_NAME

    start = data.get("cwd")
    if not isinstance(start, str) or not start.strip() or not os.path.isdir(start):
        start = os.getcwd()
    here = os.path.abspath(start)
    try:
        top = subprocess.run(["git", "-C", here, "rev-parse", "--show-toplevel"], capture_output=True,
                             text=True, timeout=2).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        top = ""
    stop = os.path.normcase(os.path.abspath(top)) if top else os.path.normcase(here)
    while True:
        direct = os.path.join(here, CONFIG_NAME)
        if os.path.isfile(direct):
            return direct
        try:
            for name in sorted(os.listdir(here)):
                nested = os.path.join(here, name, CONFIG_NAME)
                if os.path.isfile(nested):
                    return nested
        except OSError:
            pass
        parent = os.path.dirname(here)
        if os.path.normcase(here) == stop or parent == here:
            return ""
        here = parent


def read(path: str) -> str:
    return io.open(path, encoding="utf-8", errors="replace").read()


def table_value(text: str, key: str) -> str:
    m = re.search(r"^\|\s*`%s`\s*\|\s*`?([^|`]*)`?\s*\|" % re.escape(key), text, re.M)
    return m.group(1).strip() if m else ""


def version_tuple(text: str):
    text = text.strip()
    if not re.fullmatch(r"\d+(\.\d+)*", text):
        return None
    return tuple(int(p) for p in text.split("."))


def installed_version() -> str:
    path = Path(__file__).resolve().parents[1] / ".claude-plugin" / "plugin.json"
    try:
        value = json.loads(path.read_text(encoding="utf-8")).get("version")
    except Exception:
        return ""
    return value if isinstance(value, str) else ""


def repo_root(folder: str, timeout: float = 2.0) -> str:
    try:
        out = subprocess.run(["git", "-C", folder, "rev-parse", "--show-toplevel"], capture_output=True,
                             text=True, timeout=timeout, encoding="utf-8", errors="replace")
    except Exception:
        return ""
    return out.stdout.strip() if out.returncode == 0 else ""


def registry_rows(path: str) -> list[dict[str, str]]:
    """Rows of the table carrying both status columns, keyed by lower-cased header name."""
    header: list[str] | None = None
    rows: list[dict[str, str]] = []
    for line in read(path).split("\n"):
        if not line.startswith("|"):
            if header is not None:
                break
            continue
        cells = [c.strip().strip("*` ").lower() if header is None else c.strip().strip("*` ")
                 for c in line.strip().strip("|").split("|")]
        if header is None:
            if "status_be" in cells and "status_fe" in cells:
                header = cells
            continue
        if set(line.strip()) <= set("|-: "):
            continue
        row = dict(zip(header, cells))
        if not row.get("screen") or any("{{" in v for v in row.values()):
            continue
        rows.append(row)
    return rows


def counts_line(rows: list[dict[str, str]], column: str, label: str) -> str:
    counts: dict[str, int] = {}
    for row in rows:
        status = row.get(column, "")
        if status:
            counts[status] = counts.get(status, 0) + 1
    ordered = [s for s in STATUS_ORDER if s in counts] + sorted(s for s in counts if s not in STATUS_ORDER)
    return "%s %s" % (label, ", ".join("%s %d" % (s, counts[s]) for s in ordered)) if ordered else ""


def issue_counts(path: str) -> tuple[int, int]:
    """(open or in_progress rows, how many of those are `traceability`)."""
    text = read(path)
    i_type, i_status = 3, 6
    for line in text.split("\n"):
        if line.startswith("|"):
            cells = [c.strip().strip("*` ").lower() for c in line.split("|")]
            if "status" in cells and "type" in cells:
                i_type, i_status = cells.index("type"), cells.index("status")
                break
    opened = trace = 0
    for line in text.split("\n"):
        if not re.match(r"^\|\s*\d+\s*\|", line) or "YYYY-MM-DD" in line:
            continue
        fields = line.split("|")
        if len(fields) <= max(i_type, i_status):
            continue
        status = fields[i_status].strip().strip("*` ").split("(")[0].strip()
        if status in OPEN_STATUSES:
            opened += 1
            if fields[i_type].strip().strip("*` ") == "traceability":
                trace += 1
    return opened, trace


def summary(config_path: str) -> list[str]:
    docs = os.path.dirname(os.path.abspath(config_path))
    lines: list[str] = []

    try:
        floor_text = table_value(read(config_path), "KIT_VERSION")
        installed = installed_version()
        floor, have = version_tuple(floor_text), version_tuple(installed)
        if floor is not None and have is not None:
            root = repo_root(docs)
            where = os.path.relpath(docs, root).replace(os.sep, "/") if root else os.path.basename(docs)
            lines.append("modernization project: %s; plugin %s (project floor %s)" % (where, installed, floor_text))
            if have < floor:
                lines.append("STOP: the installed plugin is older than the project's KIT_VERSION; "
                             "update before any stage")
    except Exception:
        pass

    registry = os.path.join(docs, "Screens_Registry.md")
    if os.path.isfile(registry):
        try:
            rows = registry_rows(registry)
            if rows:
                parts = [p for p in (counts_line(rows, "status_be", "backend"),
                                     counts_line(rows, "status_fe", "frontend")) if p]
                lines.append("screens: %d active; %s" % (len(rows), "; ".join(parts)))
        except Exception:
            pass

    issues = os.path.join(docs, "Known_Issues.md")
    if os.path.isfile(issues):
        try:
            opened, trace = issue_counts(issues)
            lines.append("issues: %d open (%d traceability)" % (opened, trace))
        except Exception:
            pass

    return lines + [LAST_LINE] if lines else []


def main() -> int:
    config_path = find_project(payload())
    if not config_path:
        return 0
    lines = summary(config_path)
    if lines:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                            "additionalContext": "\n".join(lines[:8])}}) + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
