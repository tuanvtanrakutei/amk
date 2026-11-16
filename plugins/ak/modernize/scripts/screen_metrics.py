#!/usr/bin/env python3
"""Record what happened in a screen run, and print how automated the run was.

    python3 screen_metrics.py --docs DIR --screen-key KEY begin
    python3 screen_metrics.py --docs DIR --screen-key KEY stage NAME end [--tokens N] [--model NAME]
    python3 screen_metrics.py --docs DIR --screen-key KEY gate NAME pass|fail
    python3 screen_metrics.py --docs DIR --screen-key KEY question "TEXT" [--to WHO]
    python3 screen_metrics.py --docs DIR --screen-key KEY tokens N --who WHO [--model NAME] [--note TEXT]
    python3 screen_metrics.py --docs DIR --screen-key KEY pause "REASON" (--from ISO | --since-last) [--to ISO]
    python3 screen_metrics.py --docs DIR --screen-key KEY report [--json]

"How automated" is three numbers, and a number an agent types from memory is a guess. So the run's
parent records each event when it happens, one command per event, and `report` computes the numbers
from the events alone:

  questions put to a person   how many `question` events the run holds
  minutes                     from the first event to the last, and the part spent inside stages
                              (each `stage NAME start` to the next `stage NAME end`)
  gates passed first time     of the gates that were run, how many passed on their first run

Three more things are told apart from those numbers, because the first real run showed they mislead:

  pauses                      an interval in which nobody worked (a usage limit, a night, a machine
                              off), recorded with `pause`. `--since-last` starts it at the last
                              recorded event, so on resuming a stopped run the parent records the gap
                              in one command before anything else. `--to` defaults to `--at` or the
                              clock. Pauses may overlap; the report uses their union.
  minutes of work             the run's minutes minus the pauses; inside stages the report also gives
                              the stages' union (side by side counts once) minus the pauses, beside
                              the old sum over stages
  tokens                      `stage NAME end --tokens N` is one agent's total as the harness reported
                              it when the agent ended (a resumed agent reports a running total, so its
                              last report is the figure). A stage may end more than once (a fix round):
                              each end is one entry and the report sums them. `tokens N --who WHO`
                              records tokens that belong to no stage (the parent's own, a gate-runner's,
                              a fresh agent after a lost one). A stage that ended with no figure is
                              listed as not recorded; nothing is estimated.

The events are one JSON object per line in `run-events.jsonl` in the screen's evidence folder
(`screens/<screen_key>/evidence/`, or `Test_Instruction/<screen_key>/` in the old layout; the folder
is created when missing). `begin` starts a new run of a screen that already has one: the existing file
is kept as `run-events.<n>.jsonl` and a new one is started. Without `begin`, events are appended, so a
review iteration that sends the screen back to a coding stage stays in the same run. A file written
before pauses and tokens existed is read as it is: the report says no pause and no tokens were recorded,
not zero.

A measure with nothing recorded says `not measured: ...` and is never guessed. A stage started and
not ended is named, and its time is left out of the stage minutes. A gate is counted by its first
recorded result; the later runs are shown beside it.

`--at` gives the event's time (ISO 8601, UTC) instead of the clock, for a test or a run recorded
afterwards from its log. A pause is recorded at the time it ended (`--to`).

Exit status: 0 the event was recorded, or the report printed with at least one event; 1 (report) no
event is recorded; 2 an input cannot be used (no docs folder, a line of the file is not an event, a
token count that is not a whole number of at least 0, a pause that ends before it starts or starts
before the run's first event, `--since-last` on a run with no event).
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
KINDS = ("run", "stage", "gate", "question", "pause", "tokens")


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
        if event["event"] == "pause":
            if "from" not in event or "to" not in event:
                raise Unusable(f"{path}: line {number} is not an event (a pause needs from and to)")
            event["_from"], event["_to"] = parse_time(str(event["from"])), parse_time(str(event["to"]))
        if (event["event"] == "tokens" or "tokens" in event) and not whole(event.get("tokens")):
            raise Unusable(f"{path}: line {number} is not an event (tokens must be a whole number)")
        events.append(event)
    return events


def whole(value: Any) -> bool:
    """A count recorded in the file: an int of at least 0 (a bool is not one)."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def count(text: str) -> int:
    """argparse type for --tokens and `tokens N`: ASCII digits only, so 1.5, -3 and 1e3 are refused."""
    if not (text.isascii() and text.isdigit()):
        raise argparse.ArgumentTypeError(f"not a whole number of at least 0: {text!r}")
    return int(text)


def minutes(seconds: float) -> float:
    return round(seconds / 60, 1)


Span = tuple[datetime, datetime]


def union(spans: list[Span]) -> list[Span]:
    """Disjoint spans covering the same time, so overlapping or side-by-side time counts once."""
    merged: list[Span] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def overlap(disjoint: list[Span], start: datetime, end: datetime) -> float:
    """Seconds of `start`..`end` that fall inside the disjoint spans."""
    return sum(max(0.0, (min(end, b) - max(start, a)).total_seconds()) for a, b in disjoint)


def seconds(spans: list[Span]) -> float:
    return sum((end - start).total_seconds() for start, end in spans)


def entries(n: int) -> str:
    return "1 entry" if n == 1 else f"{n} entries"


def measure_pauses(result: dict[str, Any], events: list[dict[str, Any]],
                   spans: list[tuple[str, datetime, datetime]]) -> None:
    """Add the pauses, the minutes of work and the stage minutes counted once.

    These are new keys beside `minutes`, whose two numbers keep their old meaning, so a reader of the
    old JSON is not surprised. With no pause recorded the work minutes are None: "nothing was paused"
    and "nobody said" look the same in the file, so the report does not claim the first.
    """
    first = min(e["_at"] for e in events)
    last = max(e["_at"] for e in events)
    recorded = [e for e in events if e["event"] == "pause"]
    # A pause is clipped to the run, so one recorded loosely never takes more than the run holds.
    cover = union([(max(e["_from"], first), min(e["_to"], last)) for e in recorded
                   if min(e["_to"], last) > max(e["_from"], first)])
    result["pauses"] = {
        "recorded": bool(recorded), "count": len(recorded),
        "minutes": minutes(seconds(cover)) if recorded else None,
        "detail": [{"reason": e.get("reason", ""), "from": stamp(e["_from"]), "to": stamp(e["_to"]),
                    "minutes": minutes((e["_to"] - e["_from"]).total_seconds())} for e in recorded]}
    result["work_minutes"] = (minutes((last - first).total_seconds() - seconds(cover)) if recorded else None)

    names: list[str] = []
    own: dict[str, float] = {}
    paused: dict[str, float] = {}
    for name, start, end in spans:
        if name not in own:
            names.append(name)
            own[name], paused[name] = 0.0, 0.0
        gone = overlap(cover, start, end)
        own[name] += (end - start).total_seconds() - gone
        paused[name] += gone
    once = union([(start, end) for _, start, end in spans])
    result["stage_minutes"] = {
        "summed": result["minutes"]["in_stages"],
        "counted_once": minutes(seconds(once) - sum(overlap(cover, a, b) for a, b in once)) if spans else None,
        "by_stage": [{"stage": n, "minutes": minutes(own[n]), "paused_inside": minutes(paused[n])} for n in names]}


def measure_tokens(result: dict[str, Any], events: list[dict[str, Any]]) -> None:
    """Add the tokens: per stage from `stage NAME end --tokens`, and the entries that belong to no stage.

    A stage that ended without a figure is named and never filled in; a figure that is not there is not
    a zero.
    """
    stages: dict[str, dict[str, Any]] = {}
    other: dict[str, dict[str, Any]] = {}
    for e in events:
        if e["event"] == "stage" and e.get("state") == "end":
            s = stages.setdefault(e.get("stage", ""), {"stage": e.get("stage", ""), "tokens": None, "entries": 0,
                                                       "ends": 0, "models": []})
            s["ends"] += 1
            if "tokens" in e:
                s["tokens"] = (s["tokens"] or 0) + e["tokens"]
                s["entries"] += 1
                if e.get("model") and e["model"] not in s["models"]:
                    s["models"].append(e["model"])
        elif e["event"] == "tokens":
            o = other.setdefault(e.get("who", ""), {"who": e.get("who", ""), "tokens": 0, "entries": 0,
                                                   "models": [], "notes": []})
            o["tokens"] += e["tokens"]
            o["entries"] += 1
            if e.get("model") and e["model"] not in o["models"]:
                o["models"].append(e["model"])
            if e.get("note"):
                o["notes"].append(e["note"])
    by_stage = list(stages.values())
    figures = [s["tokens"] for s in by_stage if s["tokens"] is not None] + [o["tokens"] for o in other.values()]
    result["tokens"] = {
        "recorded": bool(figures), "total": sum(figures) if figures else None,
        "by_stage": by_stage, "outside_stages": list(other.values()),
        "not_recorded": [{"stage": s["stage"], "ends_without": s["ends"] - s["entries"]}
                         for s in by_stage if s["entries"] < s["ends"]] if figures else []}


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
    spans: list[tuple[str, datetime, datetime]] = []
    for e in events:
        if e["event"] != "stage":
            continue
        name = e.get("stage", "")
        if e.get("state") == "start":
            if name in opened:
                notes.append(f"stage {name} was started twice without an end; the first start is left out")
            opened[name] = e["_at"]
        elif name in opened:
            began = opened.pop(name)
            inside += (e["_at"] - began).total_seconds()
            spans.append((name, began, e["_at"]))
            stages += 1
        else:
            notes.append(f"stage {name} has an end and no start; it is left out")
    for name in opened:
        notes.append(f"stage {name} was started and not ended; its time is left out")
    result["minutes"] = {"first_to_last": minutes((max(times) - min(times)).total_seconds()),
                         "in_stages": minutes(inside) if stages else None}
    if not stages:
        notes.append("minutes in stages not measured: no stage has both a start and an end")
    measure_pauses(result, events, spans)
    measure_tokens(result, events)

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
        lines.extend(render_pauses(result))
        lines.extend(render_tokens(result["tokens"]))
    lines.extend(f"  note: {note}" for note in result["notes"])
    return "\n".join(lines)


def render_pauses(result: dict[str, Any]) -> list[str]:
    """The lines added by pauses; each existing line of the report stays as it was."""
    pauses, stages = result["pauses"], result["stage_minutes"]
    if pauses["recorded"]:
        lines = [f"  minutes of work: {result['work_minutes']} (the run's {result['minutes']['first_to_last']}"
                 f" minus {pauses['minutes']} paused)",
                 f"  pauses: {pauses['count']}, {pauses['minutes']} minutes counted once"]
        lines.extend(f"    pause: {p['reason']}, {p['from']} to {p['to']} ({p['minutes']} minutes)"
                     for p in pauses["detail"])
    else:
        lines = ["  pauses: no pause recorded (nothing is taken from the minutes above)"]
    if stages["counted_once"] is not None:
        lines.append(f"  inside stages counted once: {stages['counted_once']} (stages side by side count once, "
                     f"pauses left out); summed over stages: {stages['summed']} (as above)")
        for s in stages["by_stage"]:
            inside = f", {s['paused_inside']} paused inside left out" if s["paused_inside"] else ""
            lines.append(f"    stage {s['stage']}: {s['minutes']} minutes{inside}")
    return lines


def render_tokens(tokens: dict[str, Any]) -> list[str]:
    if not tokens["recorded"]:
        return ["  tokens: no tokens recorded"]
    lines = [f"  tokens: {tokens['total']} in all"]
    ends = {s["stage"]: s["ends"] for s in tokens["by_stage"]}
    for s in tokens["by_stage"]:
        if s["tokens"] is not None:
            models = f"{'/'.join(s['models'])}, " if s["models"] else ""
            lines.append(f"    stage {s['stage']}: {s['tokens']} ({models}{entries(s['entries'])})")
    for o in tokens["outside_stages"]:
        models = f"{'/'.join(o['models'])}, " if o["models"] else ""
        notes = "".join(f"; {n}" for n in o["notes"])
        lines.append(f"    outside stages, {o['who']}: {o['tokens']} ({models}{entries(o['entries'])}{notes})")
    if tokens["not_recorded"]:
        each = ", ".join(n["stage"] if n["ends_without"] == ends[n["stage"]]
                         else f"{n['stage']} ({n['ends_without']} of {ends[n['stage']]} ends)"
                         for n in tokens["not_recorded"])
        lines.append(f"    not recorded: {each}")
    return lines


def pause_event(path: Path, args: argparse.Namespace, at: str) -> dict[str, Any]:
    """The pause event, or Unusable when its interval cannot be right for this run."""
    known = [e["_at"] for e in load(path)]
    if not known:
        raise Unusable("no event is recorded yet; a pause belongs to a run that has begun")
    end = parse_time(args.to) if args.to else parse_time(at)
    begun = max(known) if args.since_last else parse_time(args.start)
    if end < begun:
        raise Unusable(f"the pause ends ({stamp(end)}) before it starts ({stamp(begun)})")
    if begun < min(known):
        raise Unusable(f"the pause starts ({stamp(begun)}) before the run's first event ({stamp(min(known))})")
    # Recorded at the time it ended, which is when work resumed, so it is also the run's newest event.
    return {"at": stamp(end), "event": "pause", "from": stamp(begun), "to": stamp(end), "reason": args.reason}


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
    p.add_argument("--tokens", type=count, help="with `end`: the agent's total as the harness reported it")
    p.add_argument("--model", help="with `end`: the model the agent ran on")
    p = sub.add_parser("gate", help="a gate was run")
    p.add_argument("name")
    p.add_argument("result", choices=("pass", "fail"))
    p = sub.add_parser("question", help="a person was asked something")
    p.add_argument("text")
    p.add_argument("--to", default="owner", help="who was asked (default: owner)")
    p = sub.add_parser("tokens", help="tokens that belong to no stage (the parent's own, a gate-runner's)")
    p.add_argument("count", type=count)
    p.add_argument("--who", required=True, help="whose tokens these are")
    p.add_argument("--model")
    p.add_argument("--note")
    p = sub.add_parser("pause", help="an interval in which nobody worked (a usage limit, a night away)")
    p.add_argument("reason")
    start = p.add_mutually_exclusive_group(required=True)
    start.add_argument("--from", dest="start", help="when the pause began, ISO 8601 UTC")
    start.add_argument("--since-last", action="store_true", help="it began at the last recorded event")
    p.add_argument("--to", help="when it ended (default: --at, or now)")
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
            if args.tokens is not None or args.model:
                if args.state != "end":
                    raise Unusable("--tokens and --model go with `end`: the figure is the agent's total when it ended")
                event.update({k: v for k, v in (("tokens", args.tokens), ("model", args.model)) if v is not None})
        elif args.command == "tokens":
            event = {"at": at, "event": "tokens", "who": args.who, "tokens": args.count}
            event.update({k: v for k, v in (("model", args.model), ("note", args.note)) if v})
        elif args.command == "pause":
            event = pause_event(path, args, at)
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
