#!/usr/bin/env python3
"""Record what happened in a screen run, and print how automated the run was.

    python3 screen_metrics.py --docs DIR --screen-key KEY begin
    python3 screen_metrics.py --docs DIR --screen-key KEY stage NAME start|end
    python3 screen_metrics.py --docs DIR --screen-key KEY gate NAME pass|fail
    python3 screen_metrics.py --docs DIR --screen-key KEY question "TEXT" [--to WHO]
    python3 screen_metrics.py --docs DIR --screen-key KEY report [--json]

"How automated" is three numbers, and a number an agent types from memory is a guess. So the run's
parent records each event when it happens, one command per event, and `report` computes the numbers
from the events alone:

  questions put to a person   how many `question` events the run holds
  minutes                     from the first event to the last, and the part spent inside stages
                              (each `stage NAME start` to the next `stage NAME end`)
  gates passed first time     of the gates that were run, how many passed on their first run

The events are one JSON object per line in `run-events.jsonl` in the screen's evidence folder
(`screens/<screen_key>/evidence/`, or `Test_Instruction/<screen_key>/` in the old layout; the folder
is created when missing). `begin` starts a new run of a screen that already has one: the existing file
is kept as `run-events.<n>.jsonl` and a new one is started. Without `begin`, events are appended, so a
review iteration that sends the screen back to a coding stage stays in the same run.

A measure with nothing recorded says `not measured: ...` and is never guessed. A stage started and
not ended is named, and its time is left out of the stage minutes. A gate is counted by its first
recorded result; the later runs are shown beside it.

`--at` gives the event's time (ISO 8601, UTC) instead of the clock, for a test or a run recorded
afterwards from its log.

Exit status: 0 the event was recorded, or the report printed with at least one event; 1 (report) no
event is recorded; 2 an input cannot be used (no docs folder, a line of the file is not an event).
Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_paths  # noqa: E402

EVENTS = "run-events.jsonl"
KINDS = ("run", "stage", "gate", "question")


class Unusable(Exception):
    """An input cannot be used; nothing is recorded or reported."""


def parse_time(text: str) -> datetime:
    try:
        when = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise Unusable(f"not a time: {text!r} (want ISO 8601, such as 2026-01-31T09:30:00Z)") from exc
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(timezone.utc)


def stamp(when: datetime) -> str:
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def events_file(docs: Path, key: str) -> Path:
    if not docs.is_dir():
        raise Unusable(f"no docs folder: {docs}")
    evidence = screen_paths.artifact(docs, key, key, "evidence")
    if evidence is None:
        raise Unusable(f"no evidence folder for {key}")
    return evidence / EVENTS


def append(path: Path, event: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")


def begin(path: Path) -> Path | None:
    """Keep an existing events file under the next free number; return where it went."""
    if not path.is_file():
        return None
    n = 1
    while (kept := path.with_name(f"run-events.{n}.jsonl")).exists():
        n += 1
    path.rename(kept)
    return kept


def load(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    events = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError as exc:
            raise Unusable(f"{path}: line {number} is not JSON") from exc
        if not isinstance(event, dict) or event.get("event") not in KINDS or "at" not in event:
            raise Unusable(f"{path}: line {number} is not an event")
        event["_at"] = parse_time(str(event["at"]))
        events.append(event)
    return events


def minutes(seconds: float) -> float:
    return round(seconds / 60, 1)


def measure(key: str, events: list[dict[str, Any]]) -> dict[str, Any]:
    notes: list[str] = []
    times = [e["_at"] for e in events]
    result: dict[str, Any] = {"screen_key": key, "events": len(events), "notes": notes}
    if not events:
        notes.append("not measured: no event is recorded for this screen")
        return result
    result["first"], result["last"] = stamp(min(times)), stamp(max(times))

    result["questions"] = sum(1 for e in events if e["event"] == "question")

    inside, opened, stages = 0.0, {}, 0
    for e in events:
        if e["event"] != "stage":
            continue
        name = e.get("stage", "")
        if e.get("state") == "start":
            if name in opened:
                notes.append(f"stage {name} was started twice without an end; the first start is left out")
            opened[name] = e["_at"]
        elif name in opened:
            inside += (e["_at"] - opened.pop(name)).total_seconds()
            stages += 1
        else:
            notes.append(f"stage {name} has an end and no start; it is left out")
    for name in opened:
        notes.append(f"stage {name} was started and not ended; its time is left out")
    result["minutes"] = {"first_to_last": minutes((max(times) - min(times)).total_seconds()),
                         "in_stages": minutes(inside) if stages else None}
    if not stages:
        notes.append("minutes in stages not measured: no stage has both a start and an end")

    gates: dict[str, list[str]] = {}
    for e in events:
        if e["event"] == "gate":
            gates.setdefault(e.get("gate", ""), []).append(e.get("result", ""))
    detail = [{"gate": name, "first": runs[0], "runs": len(runs), "last": runs[-1]} for name, runs in gates.items()]
    result["gates"] = {"measured": len(detail), "passed_first_time": sum(1 for g in detail if g["first"] == "pass"),
                       "detail": detail}
    if not detail:
        notes.append("gates passed first time not measured: no gate result is recorded")
    return result


def render(result: dict[str, Any]) -> str:
    lines = [f"Screen run measures for {result['screen_key']}"]
    if result["events"]:
        lines[0] += f" ({result['events']} events, {result['first']} to {result['last']})"
        lines.append(f"  questions put to a person: {result['questions']}")
        spent = result["minutes"]
        inside = "not measured" if spent["in_stages"] is None else f"{spent['in_stages']}"
        lines.append(f"  minutes: {spent['first_to_last']} from the first event to the last; {inside} inside stages")
        gates = result["gates"]
        if gates["measured"]:
            each = ", ".join(
                f"{g['gate']} {g['first']}" + (f" (then {g['last']} after {g['runs']} runs)" if g["runs"] > 1 else "")
                for g in gates["detail"])
            lines.append(f"  gates passed first time: {gates['passed_first_time']} of {gates['measured']} ({each})")
        else:
            lines.append("  gates passed first time: not measured")
    lines.extend(f"  note: {note}" for note in result["notes"])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Record a screen run's events and print its measures.")
    parser.add_argument("--docs", type=Path, required=True, help="the project's docs folder")
    parser.add_argument("--screen-key", required=True, help="the screen's key in Screens_Registry.md")
    parser.add_argument("--at", help="the event's time, ISO 8601 UTC (default: now)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("begin", help="start a new run; an existing events file is kept under a number")
    p = sub.add_parser("stage", help="a stage started or ended")
    p.add_argument("name")
    p.add_argument("state", choices=("start", "end"))
    p = sub.add_parser("gate", help="a gate was run")
    p.add_argument("name")
    p.add_argument("result", choices=("pass", "fail"))
    p = sub.add_parser("question", help="a person was asked something")
    p.add_argument("text")
    p.add_argument("--to", default="owner", help="who was asked (default: owner)")
    p = sub.add_parser("report", help="print the measures")
    p.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        path = events_file(args.docs, args.screen_key)
        if args.command == "report":
            result = measure(args.screen_key, load(path))
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print(render(result))
            return 0 if result["events"] else 1
        at = stamp(parse_time(args.at) if args.at else datetime.now(timezone.utc))
        if args.command == "begin":
            kept = begin(path)
            event: dict[str, Any] = {"at": at, "event": "run"}
            if kept is not None:
                print(f"kept the earlier run as {kept.name}")
        elif args.command == "stage":
            event = {"at": at, "event": "stage", "stage": args.name, "state": args.state}
        elif args.command == "gate":
            event = {"at": at, "event": "gate", "gate": args.name, "result": args.result}
        else:
            event = {"at": at, "event": "question", "to": args.to, "text": args.text}
        append(path, event)
        return 0
    except Unusable as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
