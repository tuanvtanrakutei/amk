#!/usr/bin/env python3
"""Collect a multi-screen batch: check what each group did and aggregate what the parent must act on.

    python collect_batch.py --batch DIR [--repo DIR] [--json] [--write]

A batch (`plan_batch.py`) is several screen groups running in parallel, each with an
envelope that names the paths it may write and one handoff per screen it finished. The
parent used to read every handoff by eye, take each group's word that it stayed inside its
`write_paths`, and assemble the HIGH findings for the user by hand. This does it the same way
every time:

  * every screen of every group has a handoff; a missing one means the group did not finish
  * every handoff validates against `schemas/screen-handoff.schema.json` and names a screen
    and group of this batch
  * scope: each path in a handoff's `artifacts_written` lies under that group's `write_paths`
    and under none of `forbidden_writes`. With `--repo`, `git status` is read as well and EVERY
    changed or untracked path (outside the batch folder and `.ak/`) must lie under the union of
    all groups' `write_paths`: a file a group wrote but did not report is invisible to the
    handoff check, and a group's word is exactly what the envelope exists not to rely on. A
    path under a group's paths that its handoffs do not list is only `unreported change` (info).
    Ignored files are not listed by git and are never flagged.
  * the aggregate, in this order, in `report.md` and as keys of `report.json`: `blockers`
    (missing and invalid handoffs, blocked and partial screens, scope violations, held screens
    from batch.json), `high_findings` numbered 1..n across all groups (the parent asks the user
    ONCE with this list), `ui_sign_off` (screens with a sheet, waiting on the user before
    Stage 5), `ready_for_review` (complete screens with no finding or blocker; those with a
    sheet are marked `after sign-off`), `intended_registry_rows` and `intended_issue_rows`
    (as the handoffs gave them - the parent writes them; this script never edits
    `Screens_Registry.md` or `Known_Issues.md`), `intended_records` (the `adr.py record` and
    `errata.py record` commands the handoffs return, grouped by screen, decisions before errata;
    the parent runs them, this script runs nothing), the per-screen table, then one closing line
    on whether the green screens can proceed without the blocked ones.

Nothing is written unless `--write`, which writes `report.md` and `report.json` into the
batch folder. Relative paths in a handoff resolve against `--repo` (else batch.json's `repo`)
and, failing that, the batch's `docs_dir`; the agent prompt's own example lists docs-relative
paths. Comparison is on `/`-normalised paths, case-insensitive on Windows.

`report.md` is read by the run parent (an agent); `report.json` is for scripts. `--json`
prints `report.json`'s content to stdout instead of the page.

Exit status: 0 nothing in `blockers` and no HIGH finding; 1 otherwise; 2 unusable (no
batch.json, unreadable JSON, an envelope missing, `--repo` not a git repository).
"""
from __future__ import annotations

import argparse
import json
import os
import posixpath
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas" / "screen-handoff.schema.json"

# Order of kinds inside `blockers`: an unfinished group first, then what a finished one got wrong.
KIND_ORDER = ("missing handoff", "invalid handoff", "blocked", "partial",
              "scope violation", "invalid record", "held", "unplanned")

# A returned record command: an optional interpreter and path, then the script and `record`.
RECORD_COMMAND = re.compile(r"^(?:python3?\s+)?(?:\S*[/\\])?(adr|errata)\.py\s+record(?:\s|$)")
RECORD_ORDER = {"adr": 0, "errata": 1}


def record_screens(command: str, script: str) -> list[str] | None:
    """The screen keys a record command names: `--screens a,b` for adr.py, `--screen a` for errata.py.
    None when it names none or cannot be split into words."""
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    flag = "--screens" if script == "adr" else "--screen"
    for index, word in enumerate(words):
        if word == flag and index + 1 < len(words):
            value = words[index + 1]
        elif word.startswith(flag + "="):
            value = word[len(flag) + 1:]
        else:
            continue
        keys = [k.strip() for k in value.split(",") if k.strip()]
        return keys or None
    return None


class Unusable(Exception):
    """The batch cannot be collected at all (exit 2)."""


# --- reading ---------------------------------------------------------------------------

def read_json(path: Path, what: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise Unusable(f"{what} not found: {path}")
    except (OSError, ValueError) as exc:
        raise Unusable(f"{what} unreadable ({path}): {exc}")


def json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    return "object"


def validate(value: Any, schema: dict, where: str = "$") -> list[str]:
    """The keywords screen-handoff.schema.json uses: type, enum, required, properties,
    additionalProperties (as a schema), items, minLength. Stdlib only, like the rest of this half."""
    errors: list[str] = []
    wanted = schema.get("type")
    if wanted is not None:
        names = wanted if isinstance(wanted, list) else [wanted]
        actual = json_type(value)
        if not any(actual == name or (name == "number" and actual == "integer") for name in names):
            return [f"{where}: expected {' or '.join(names)}, got {actual}"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{where}: {value!r} is not one of {schema['enum']}")
    if isinstance(value, str) and len(value) < schema.get("minLength", 0):
        errors.append(f"{where}: must not be empty")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{where}: missing required key {key!r}")
        properties = schema.get("properties", {})
        extra = schema.get("additionalProperties")
        for key, item in value.items():
            if key in properties:
                errors += validate(item, properties[key], f"{where}.{key}")
            elif isinstance(extra, dict):
                errors += validate(item, extra, f"{where}.{key}")
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for index, item in enumerate(value):
            errors += validate(item, schema["items"], f"{where}[{index}]")
    return errors


# --- paths -----------------------------------------------------------------------------

def slash(path: Any) -> str:
    return str(path).replace("\\", "/")


def norm(path: Any) -> str:
    text = posixpath.normpath(slash(path))
    return text.casefold() if os.name == "nt" else text


def is_absolute(text: str) -> bool:
    return bool(re.match(r"^([A-Za-z]:)?/", text))


def candidates(path: Any, bases: list[str]) -> list[str]:
    """The normalised forms a handoff path can mean: itself when absolute, else under each base."""
    text = slash(path)
    if is_absolute(text):
        return [norm(text)]
    seen: list[str] = []
    for base in bases:
        form = norm(posixpath.join(base, text))
        if form not in seen:
            seen.append(form)
    return seen


class Scope:
    """Entries of an envelope's path list: a trailing `/` marks a folder, else a file."""

    def __init__(self, entries: list[Any]):
        self.files: set[str] = set()
        self.folders: list[str] = []
        for entry in entries:
            text = slash(entry)
            if text.endswith("/"):
                self.folders.append(norm(text))
            else:
                self.files.add(norm(text))

    def contains(self, path: str) -> bool:
        if path in self.files:
            return True
        return any(path == folder or path.startswith(folder + "/") for folder in self.folders)


# --- batch -----------------------------------------------------------------------------

class Group:
    def __init__(self, entry: dict, envelope: dict, handoffs_dir: Path):
        self.id = str(entry.get("id", ""))
        self.envelope = envelope
        self.handoffs_dir = handoffs_dir
        keys = {str(s.get("screen")): str(s.get("screen_key") or s.get("screen"))
                for s in envelope.get("screens", []) if isinstance(s, dict)}
        names = [str(s) for s in entry.get("screens") or envelope.get("screen_order") or list(keys)]
        self.screens = [(name, keys.get(name, name)) for name in names]
        self.write = Scope(envelope.get("write_paths") or [])
        self.forbidden = Scope(envelope.get("forbidden_writes") or [])
        self.stops_after = envelope.get("stops_after")


def load_batch(batch_dir: Path) -> tuple[dict, list[Group]]:
    batch = read_json(batch_dir / "batch.json", "batch.json")
    if not isinstance(batch, dict) or not isinstance(batch.get("groups"), list):
        raise Unusable(f"batch.json has no `groups` list: {batch_dir / 'batch.json'}")
    groups = []
    for entry in batch["groups"]:
        if not isinstance(entry, dict) or not entry.get("id"):
            raise Unusable("batch.json: a group has no `id`")
        envelope = read_json(batch_dir / str(entry.get("envelope") or f"envelope-{entry['id']}.json"),
                             f"envelope of group {entry['id']}")
        if not isinstance(envelope, dict):
            raise Unusable(f"envelope of group {entry['id']} is not a JSON object")
        groups.append(Group(entry, envelope, batch_dir / str(entry.get("handoffs_dir") or "handoffs")))
    return batch, groups


def git_changes(repo: Path) -> tuple[str, list[str]]:
    """The repo's top folder and every changed or untracked path, relative to it."""
    def git(*args: str) -> bytes:
        try:
            proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=120)
        except (OSError, subprocess.SubprocessError) as exc:
            raise Unusable(f"git could not run in {repo}: {exc}")
        if proc.returncode != 0:
            raise Unusable(f"--repo {repo} is not a git repository: {proc.stderr.decode('utf-8', 'replace').strip()}")
        return proc.stdout

    top = slash(git("rev-parse", "--show-toplevel").decode("utf-8", "replace").strip())
    raw = git("status", "--porcelain", "-z", "-uall").split(b"\0")
    paths: list[str] = []
    index = 0
    while index < len(raw):
        entry = raw[index]
        index += 1
        if len(entry) < 4:
            continue
        paths.append(entry[3:].decode("utf-8", "replace"))
        if entry[0:1] in b"RC" or entry[1:2] in b"RC":   # a rename lists the old path next
            if index < len(raw) and raw[index]:
                paths.append(raw[index].decode("utf-8", "replace"))
            index += 1
    return top, sorted(set(paths))


# --- collecting ------------------------------------------------------------------------

def collect(batch_dir: Path, repo_arg: str | None) -> dict:
    batch, groups = load_batch(batch_dir)
    schema = read_json(SCHEMA_PATH, "screen-handoff schema")
    repo = slash(repo_arg or batch.get("repo") or "")
    bases = [b for b in (slash(Path(repo).resolve()) if repo else "", slash(batch.get("docs_dir") or "")) if b]

    blockers: list[dict] = []
    high: list[dict] = []
    sheets: list[dict] = []
    registry_rows: list[dict] = []
    issue_rows: list[dict] = []
    records: list[dict] = []
    batch_keys = {s for g in groups for pair in g.screens for s in pair}
    table: list[dict] = []
    ready: list[dict] = []
    reported: dict[str, Scope] = {}
    violators: set[str] = set()

    def blocker(kind: str, detail: str, screen: str | None = None, group: str | None = None) -> None:
        blockers.append({"kind": kind, "screen": screen, "group": group, "detail": detail})

    known_files: dict[str, set[str]] = {}
    for group in groups:
        known_files[group.id] = {key + ".json" for _, key in group.screens}
        reported_entries: list[str] = []
        for screen, key in group.screens:
            path = group.handoffs_dir / f"{key}.json"
            row = {"screen": screen, "group": group.id, "stages_completed": [], "gate_verdicts": {},
                   "status": "missing"}
            table.append(row)
            if not path.is_file():
                blocker("missing handoff", f"no handoff at {path.name}: the group did not finish this screen",
                        screen, group.id)
                continue
            try:
                handoff = json.loads(path.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError) as exc:
                row["status"] = "invalid"
                blocker("invalid handoff", f"{path.name} is not readable JSON: {exc}", screen, group.id)
                continue
            problems = validate(handoff, schema)
            if isinstance(handoff, dict):
                if handoff.get("screen") != screen:
                    problems.append(f"names screen {handoff.get('screen')!r}, expected {screen!r}")
                if handoff.get("group") != group.id:
                    problems.append(f"names group {handoff.get('group')!r}, expected {group.id!r}")
                if (handoff.get("status") == "complete" and group.stops_after
                        and group.stops_after not in (handoff.get("stages_completed") or [])):
                    problems.append(f"status complete but stops_after {group.stops_after!r} "
                                    "is not in stages_completed")
            if not isinstance(handoff, dict):
                row["status"] = "invalid"
                blocker("invalid handoff", f"{path.name}: {'; '.join(problems)}", screen, group.id)
                continue

            artifacts = handoff.get("artifacts_written")
            written = [a for a in artifacts if isinstance(a, str)] if isinstance(artifacts, list) else []
            scope_hit = False
            for artifact in written:
                forms = candidates(artifact, bases)
                reported_entries += [slash(f) + ("/" if slash(artifact).endswith("/") else "") for f in forms]
                if any(group.forbidden.contains(f) for f in forms):
                    scope_hit = True
                    blocker("scope violation", f"{artifact}: a forbidden path (the parent writes it)",
                            screen, group.id)
                elif not any(group.write.contains(f) for f in forms):
                    scope_hit = True
                    blocker("scope violation", f"{artifact}: outside the group's write_paths", screen, group.id)
            if scope_hit:
                violators.add(screen)

            if problems:
                row["status"] = "invalid"
                blocker("invalid handoff", f"{path.name}: {'; '.join(problems)}", screen, group.id)
                continue

            row["status"] = handoff["status"]
            row["stages_completed"] = handoff["stages_completed"]
            row["gate_verdicts"] = handoff["gate_verdicts"]
            if handoff["status"] == "blocked":
                blocker("blocked", "; ".join(handoff["blockers"]) or "blocked, no reason given", screen, group.id)
            elif handoff["status"] == "partial":
                blocker("partial", "; ".join(handoff["blockers"]) or "stopped before "
                        f"{group.stops_after or 'its last stage'}", screen, group.id)
            for finding in handoff["high_findings"]:
                high.append({"screen": screen, "group": group.id, "gate": finding["gate"],
                             "detail": finding["detail"], "options": finding["options"]})
            if handoff["sheet_path"]:
                sheets.append({"screen": screen, "group": group.id, "sheet_path": handoff["sheet_path"]})
            if handoff["intended_registry_row"]:
                registry_rows.append({"screen": screen, "group": group.id, "row": handoff["intended_registry_row"]})
            for issue in handoff["intended_issue_rows"]:
                issue_rows.append({"screen": screen, "group": group.id, "row": issue})
            raw_records = handoff.get("intended_records", [])
            if not isinstance(raw_records, list):
                blocker("invalid record", "intended_records is not a list: nothing from it is listed", screen, group.id)
                raw_records = []
            for command in raw_records:
                if not isinstance(command, str) or not command.strip():
                    blocker("invalid record", f"an intended_records entry is not a command string: {command!r}",
                            screen, group.id)
                    continue
                match = RECORD_COMMAND.match(command.strip())
                if not match:
                    blocker("invalid record", f"not an `adr.py record` or `errata.py record` command, not listed: {command}",
                            screen, group.id)
                    continue
                script = match.group(1)
                named = record_screens(command, script)
                if not named:
                    blocker("invalid record", f"names no screen key (--{'screens' if script == 'adr' else 'screen'}), "
                            f"not listed: {command}", screen, group.id)
                    continue
                outside = [k for k in named if k not in batch_keys]
                if outside:
                    blocker("invalid record", f"names {', '.join(outside)}, not a screen of this batch, "
                            f"not listed: {command}", screen, group.id)
                    continue
                records.append({"screen": screen, "group": group.id, "script": script, "command": command.strip()})
        reported[group.id] = Scope(reported_entries)

    # Handoff files that belong to no screen of the batch.
    for group_dir in sorted({g.handoffs_dir for g in groups}, key=str):
        names = set().union(*(known_files[g.id] for g in groups if g.handoffs_dir == group_dir))
        if group_dir.is_dir():
            for stray in sorted(p.name for p in group_dir.glob("*.json") if p.name not in names):
                blocker("invalid handoff", f"{stray}: names no screen of this batch")

    unreported: list[dict] = []
    if repo_arg:
        top, changed = git_changes(Path(repo_arg))
        skip = [norm(batch_dir.resolve().as_posix()), norm(top + "/.ak")]
        every_write = [g.write for g in groups]
        for rel in changed:
            absolute = norm(top + "/" + rel)
            if any(absolute == s or absolute.startswith(s + "/") for s in skip):
                continue
            if any(g.forbidden.contains(absolute) for g in groups):
                blocker("scope violation", f"{rel}: a forbidden path changed (the parent writes it)")
            elif not any(scope.contains(absolute) for scope in every_write):
                blocker("scope violation", f"{rel}: changed outside every group's write_paths")
            else:
                owners = [g.id for g in groups if g.write.contains(absolute)]
                if not any(reported[o].contains(absolute) for o in owners):
                    unreported.append({"path": rel, "groups": owners})

    for held in batch.get("held") or []:
        blocker("held", str(held.get("reason", "")), str(held.get("screen", "")))
    planned = {s for g in groups for s, _ in g.screens} | {str(h.get("screen")) for h in batch.get("held") or []}
    for screen in batch.get("requested") or []:
        if screen not in planned:
            blocker("unplanned", "requested, but in no group and not held", screen)

    blockers.sort(key=lambda b: KIND_ORDER.index(b["kind"]))   # stable: batch order inside a kind
    order = {s: i for i, s in enumerate(dict.fromkeys(r["screen"] for r in records))}
    records.sort(key=lambda r: (order[r["screen"]], RECORD_ORDER[r["script"]]))   # stable: handoff order inside
    for number, finding in enumerate(high, 1):
        finding["n"] = number
    high = [{"n": f["n"], "screen": f["screen"], "group": f["group"], "gate": f["gate"],
             "detail": f["detail"], "options": f["options"]} for f in high]

    stopped = {b["screen"] for b in blockers if b["screen"] and b["kind"] != "held"} | {f["screen"] for f in high}
    sheet_screens = {s["screen"] for s in sheets}
    for row in table:
        if row["status"] == "complete" and row["screen"] not in stopped:
            ready.append({"screen": row["screen"], "group": row["group"],
                          "after_sign_off": row["screen"] in sheet_screens})

    report = {
        "batch_id": batch.get("batch_id", ""),
        "blockers": blockers,
        "high_findings": high,
        "ui_sign_off": sheets,
        "ready_for_review": ready,
        "intended_registry_rows": registry_rows,
        "intended_issue_rows": issue_rows,
        "intended_records": records,
        "screens": table,
        "unreported_changes": unreported,
    }
    report["closing"] = closing_line(report)
    report["exit_code"] = 1 if blockers or high else 0
    return report


def closing_line(report: dict) -> str:
    ready = [r["screen"] for r in report["ready_for_review"]]
    bad: list[str] = []
    for source in (report["blockers"], report["high_findings"]):
        for item in source:
            if item.get("screen") and item["screen"] not in bad:
                bad.append(item["screen"])
    unattributed = any(b["kind"] == "scope violation" and not b["screen"] for b in report["blockers"])
    if not report["screens"] and not report["blockers"]:
        return "The batch has no screens."
    if not report["blockers"] and not report["high_findings"]:
        return f"All {len(ready)} screen(s) are complete and none blocks another: {', '.join(ready)}."
    if not ready:
        return "No screen is ready: nothing can proceed until the blockers and HIGH findings above are settled."
    line = (f"{len(ready)} screen(s) are green and can go on independently of the {len(bad)} with "
            f"blockers or HIGH findings: {', '.join(ready)}.")
    if unattributed:
        line += (" A change outside every group's write_paths is tied to no screen: settle it before "
                 "any green screen goes on.")
    return line


# --- rendering -------------------------------------------------------------------------

def cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def render(report: dict) -> str:
    out = [f"# Batch report {report['batch_id']}".rstrip(), "",
           "Audience: the run parent (an agent). Generated by collect_batch.py from batch.json, the "
           "envelopes and the handoffs; do not edit.", ""]

    out += ["## Blockers", ""]
    if report["blockers"]:
        out += ["| Kind | Screen | Group | Detail |", "|---|---|---|---|"]
        out += [f"| {b['kind']} | {cell(b['screen'] or '-')} | {cell(b['group'] or '-')} | {cell(b['detail'])} |"
                for b in report["blockers"]]
    else:
        out.append("None.")
    out.append("")

    out += ["## HIGH findings", ""]
    if report["high_findings"]:
        for f in report["high_findings"]:
            out.append(f"{f['n']}. {f['screen']} ({f['group']}), {f['gate']}: {f['detail']}")
            out += [f"   - option: {option}" for option in f["options"]]
    else:
        out.append("None.")
    out.append("")

    out += ["## UI sign-off (waits on the user before Stage 5)", ""]
    out += [f"- {s['screen']} ({s['group']}): {s['sheet_path']}" for s in report["ui_sign_off"]] or ["None."]
    out.append("")

    out += ["## Ready for review", ""]
    out += [f"- {r['screen']} ({r['group']})" + (" - after sign-off" if r["after_sign_off"] else "")
            for r in report["ready_for_review"]] or ["None."]
    out.append("")

    out += ["## Intended registry rows (the parent writes them)", ""]
    out += [f"- {r['screen']} ({r['group']}): {json.dumps(r['row'], ensure_ascii=False, sort_keys=True)}"
            for r in report["intended_registry_rows"]] or ["None."]
    out.append("")

    out += ["## Intended issue rows (the parent writes them)", ""]
    out += [f"- {r['screen']} ({r['group']}): {json.dumps(r['row'], ensure_ascii=False, sort_keys=True)}"
            for r in report["intended_issue_rows"]] or ["None."]
    out.append("")

    out += ["## Intended records (the parent runs them; each screen's decisions come before its errata)", ""]
    if report["intended_records"]:
        current = None
        for r in report["intended_records"]:
            if r["screen"] != current:
                current = r["screen"]
                out += [f"### {current} ({r['group']})", ""]
            out.append(f"- `{r['command']}`")
    else:
        out.append("None.")
    out.append("")

    out += ["## Screens", "", "| Screen | Group | Stages completed | Gates | Status |", "|---|---|---|---|---|"]
    for row in report["screens"]:
        gates = ", ".join(f"{k} {v}" for k, v in sorted(row["gate_verdicts"].items())) or "-"
        out.append(f"| {cell(row['screen'])} | {cell(row['group'])} | "
                   f"{cell(', '.join(row['stages_completed']) or '-')} | {cell(gates)} | {row['status']} |")
    out.append("")

    if report["unreported_changes"]:
        out += ["## Unreported changes (info)", "",
                "Inside a group's write_paths but not listed in its handoffs.", ""]
        out += [f"- {u['path']} ({', '.join(u['groups'])})" for u in report["unreported_changes"]]
        out.append("")

    out += [report["closing"], ""]
    return "\n".join(out)


def write_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))
    os.replace(tmp, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect a multi-screen batch: scope check and aggregation.")
    parser.add_argument("--batch", required=True, help="the batch folder (holds batch.json)")
    parser.add_argument("--repo", help="check git status against every group's write_paths")
    parser.add_argument("--json", action="store_true", help="print report.json's content instead of the page")
    parser.add_argument("--write", action="store_true", help="write report.md and report.json into the batch folder")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

    batch_dir = Path(args.batch)
    try:
        report = collect(batch_dir, args.repo)
    except Unusable as exc:
        print(f"collect_batch: {exc}", file=sys.stderr)
        return 2

    as_json = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    page = render(report)
    if args.write:
        write_atomic(batch_dir / "report.md", page)
        write_atomic(batch_dir / "report.json", as_json)
        print(f"wrote {batch_dir / 'report.md'} and {batch_dir / 'report.json'}", file=sys.stderr)
    sys.stdout.write(as_json if args.json else page)
    return report["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
