#!/usr/bin/env python3
"""Stop hook: do not let a turn end on a document a script would reject.

The mistake it exists for: a row that loses a column still renders as a table, and a
malformed registry or issue log survived for weeks until a later stage tripped on it.
So when a turn changed the registry, the issue log, the dependency log or a screen
plan (`Screen_plans/<screen>.md`, or `screens/<key>/contract.md` in the new layout), the
same checks validate-docs and the plan gate run are run once, on those files only, before
the turn is allowed to end.

It never edits, formats or creates a file. Machine detects, human decides.

Deliberately NOT done here:

  Findings in a file this session did not change, and LOW findings. A project may carry
  a backlog of them; a hook that blocked on the backlog would be turned off, and a
  disabled gate is worse than none. validate-docs remains the whole-set check.

  Asking twice. `stop_hook_active` means the turn is already continuing because of a
  Stop hook; the hook then returns at once, so it costs at most one extra turn.

  Anything outside a modernization project. The plugin is installed for every project,
  so without a PROJECT_CONFIG.md (the search scope_sensor uses) this exits at once,
  silently.

Any failure to run a check skips that check. Always exits 0; a block is expressed as
a JSON decision on stdout, not as an exit status.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

HOOKS_DIR = os.path.dirname(os.path.abspath(__file__))
if HOOKS_DIR not in sys.path:
    sys.path.insert(0, HOOKS_DIR)

from session_context import find_project, payload, read, registry_rows, table_value  # noqa: E402

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = PLUGIN_ROOT / "modernize" / "scripts"
sys.path.append(str(SCRIPTS))   # after the hooks folder: a script must not shadow a hook's module
import screen_paths as sp  # noqa: E402  (a sibling of the scripts: where a screen's plan lives)
WATCHED = ("Screens_Registry.md", "Known_Issues.md", "External_Dependencies.md")
SHOWN = 10
BUDGET = 9.0


def plan_stem(name: str) -> str:
    """The screen a docs-relative name is the plan of (its file stem, or its key in the new layout); else ""."""
    parts = name.split("/")
    if len(parts) == 2 and parts[0] == "Screen_plans" and parts[1].endswith(".md") and parts[1] != "README.md":
        return parts[1][:-3]
    if len(parts) == 3 and parts[0] == sp.SCREENS and parts[2] == sp.KINDS["contract"][0]:
        return parts[1]
    return ""


def changed_files(docs: str, deadline: float) -> tuple[list[str], str]:
    """Docs-dir-relative names of watched files that are modified or untracked, and the repo root."""
    def git(*args: str) -> str:
        left = min(5.0, deadline - time.monotonic())
        if left <= 0:
            raise TimeoutError("budget spent")
        out = subprocess.run(["git", "-C", docs, *args], capture_output=True, timeout=left,
                             encoding="utf-8", errors="replace")
        if out.returncode != 0:
            raise RuntimeError(out.stderr)
        return out.stdout

    root = os.path.abspath(git("rev-parse", "--show-toplevel").strip())
    entries = git("status", "--porcelain", "-z", "-uall", "--", ".").split("\0")
    found: list[str] = []
    skip = False
    for entry in entries:
        if skip:
            skip = False
            continue
        if len(entry) < 4:
            continue
        status, name = entry[:2], entry[3:]
        if "R" in status or "C" in status:
            skip = True  # -z lists the rename's old path next
        if "D" in status:
            continue
        rel = os.path.relpath(os.path.join(root, name), docs).replace(os.sep, "/")
        if rel.startswith("..") or rel.count("/") > 2:
            continue
        if rel in WATCHED or plan_stem(rel):
            found.append(rel)
    return sorted(set(found)), root


def document_findings(docs: str, changed: list[str]) -> list[tuple[str, str, str, str]]:
    sys.path.insert(0, str(SCRIPTS))
    import validate_docs as vd

    f = vd.Findings()
    if "Known_Issues.md" in changed:
        vd.check_issues(f, docs, os.path.join(docs, "Known_Issues.md"), None)
    if "External_Dependencies.md" in changed:
        vd.check_dependencies(f, docs, os.path.join(docs, "External_Dependencies.md"), vd.dependency_states())
    if "Screens_Registry.md" in changed:
        vd.check_registry(f, docs, os.path.join(docs, "Screens_Registry.md"))
    watched = set(changed)
    return [r for r in f.sorted_rows() if r[0] in ("HIGH", "MEDIUM") and r[2].split(":")[0] in watched]


def run_dir(config_text: str, docs: str, root: str) -> str:
    value = table_value(config_text, "AK_RUN_DIR")
    if not value or value.lower().startswith("n/a") or value.startswith("{{"):
        return ""
    for base in (root, os.path.dirname(os.path.abspath(docs))):
        path = value if os.path.isabs(value) else os.path.join(base, value)
        if os.path.isdir(path) and (any(Path(path).glob("*_DecisionQueue.json"))
                                    or any(Path(path).glob("*_Identifiers.json"))):
            return path
    return ""


def plan_findings(docs: str, root: str, plans: list[str], deadline: float) -> list[tuple[str, str, str, str]]:
    config = os.path.join(docs, "PROJECT_CONFIG.md")
    ak = run_dir(read(config), docs, root)
    registry = os.path.join(docs, "Screens_Registry.md")
    if not ak or not os.path.isfile(registry):
        return []
    rows = registry_rows(registry)
    out: list[tuple[str, str, str, str]] = []
    for plan in plans:
        stem = plan_stem(plan)
        row = next((r for r in rows if stem in (r.get("screen_key", ""), r.get("screen", ""))), None) or \
            next((r for r in rows if stem.casefold() in (r.get("screen_key", "").casefold(),
                                                          r.get("screen", "").casefold())), None)
        left = min(8.0, deadline - time.monotonic())
        if row is None or left <= 1:
            continue
        path = sp.artifact(docs, row["screen"], row.get("screen_key", ""), "contract")
        if path is None or not path.is_file():
            path = Path(docs) / plan
        try:
            done = subprocess.run(
                [sys.executable, str(SCRIPTS / "screen_scope.py"), "--ak", ak, "--screen", row["screen"],
                 "--plan", str(path), "--json"],
                capture_output=True, timeout=left, encoding="utf-8", errors="replace")
            report = json.loads(done.stdout)
        except Exception:
            continue
        for item in report.get("findings") or []:
            if isinstance(item, dict) and item.get("gate") == "G2":
                out.append(("MEDIUM", "plan-gate-G2", plan, str(item.get("text", ""))))
    return out


def reason(changed: list[str], findings: list[tuple[str, str, str, str]]) -> str:
    lines = ["stop check: %s changed this session and a script rejects %s as %s stands:"
             % (", ".join(changed), "it" if len(changed) == 1 else "them", "it" if len(changed) == 1 else "they")]
    for sev, kind, where, detail in findings[:SHOWN]:
        lines.append("- %s %s %s: %s" % (sev, kind, where, detail))
    if len(findings) > SHOWN:
        lines.append("(+%d more)" % (len(findings) - SHOWN))
    lines.append("fix these now, or tell the user why not; this check runs once per turn end "
                 "and will not block again")
    return "\n".join(lines)


def main() -> int:
    deadline = time.monotonic() + BUDGET
    data = payload()
    if data.get("stop_hook_active"):
        return 0
    config = find_project(data)
    if not config:
        return 0
    docs = os.path.dirname(os.path.abspath(config))
    try:
        changed, root = changed_files(docs, deadline)
    except Exception:
        return 0
    if not changed:
        return 0

    findings: list[tuple[str, str, str, str]] = []
    if any(name in WATCHED for name in changed):
        try:
            findings += document_findings(docs, changed)
        except Exception:
            pass
    plans = [n for n in changed if plan_stem(n)]
    if plans:
        try:
            findings += plan_findings(docs, root, plans, deadline)
        except Exception:
            pass
    if not findings:
        return 0
    sys.stdout.write(json.dumps({"decision": "block", "reason": reason(changed, findings)}) + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
