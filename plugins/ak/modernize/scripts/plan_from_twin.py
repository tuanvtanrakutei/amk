#!/usr/bin/env python3
"""Draft a screen's plan from its verified twin's plan, so the planner checks a draft instead of writing one.

Many legacy screens are twins: the same screen over another table. Stage 2 writes the plan from
evidence on the strongest model, and for a twin most of that plan is the twin's with the names
changed. This script makes that copy, mechanically:

  1. reads both screens' rows of `Screens_Registry.md` and the twin's plan (`Screen_plans/<twin>.md`,
     or `screens/<twin key>/contract.md` in the new layout);
  2. writes the screen's plan (`Screen_plans/<screen>.md`, or `screens/<screen key>/contract.md`: the
     layout is `screen_paths.py`'s to say), the twin's text with the twin's registry identifiers
     (screen name, screen_key, url_segment, fe_route, and module_prefix when it differs) replaced
     by the new screen's, and every `--map OLD=NEW` applied. Exact strings only - no regex, no
     guessing at words. Longer strings go first and the text is read once, so a string that holds
     another is never half replaced and a replacement is never replaced again;
  3. marks the draft: a first line `<!-- ak:twin-draft from=<twin screen_key> -->` and a note under
     the H1. Everything else is kept byte for byte, `ak:facts` blocks and line endings included;
  4. reports the count of every substitution and every line that still holds something specific to
     the twin: its name, key or url segment, its inventory id, and decision ids built on that id.
     Those decisions may hold for this screen too, but the planner has to decide and cite them.

The draft is not a plan. `screen_scope.py --plan` fails gate G2 on the marker until the planner has
checked every line and removed it.

Exit status: 0 written, 2 an input cannot be used (a row or the plan missing, a target that exists
without --force, a screen given as its own twin).

Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_paths as sp  # noqa: E402  (a sibling script: where each artifact of a screen lives)
import screen_record as sr  # noqa: E402

MARKER_PREFIX = "<!-- ak:twin-draft"
NOTE = ("> Drafted from the twin screen's plan. Check every line against this screen's own evidence, "
        "and delete the `ak:twin-draft` marker on the first line once you have; the gate fails while it stays.")
H1 = re.compile(r"^#\s+\S")
HEADING = re.compile(r"^#{1,6}\s+\S")
ACTIVE_HEADING = re.compile(r"^#{1,6}\s+Active Screens\b", re.IGNORECASE)
WORD = re.compile(r"[A-Za-z0-9_]+(?:-[A-Za-z0-9_]+)*")
IDENTIFIERS = ("screen", "screen_key", "url_segment", "fe_route", "module_prefix")


def registry_rows(docs: Path) -> list[dict[str, str]]:
    path = docs / "Screens_Registry.md"
    if not path.is_file():
        raise sr.Problem(f"{path} does not exist")
    lines = sr.read_text(path).split("\n")
    headings = [(n, ACTIVE_HEADING.match(line) is not None) for n, line in enumerate(lines)
                if HEADING.match(line)]
    # Only the Active Screens table. A screen moved to Removed From Scope, or still in Future Scope,
    # has no plan to copy and no code to be a twin of. A registry with no such heading at all is read
    # as before, every table with both columns.
    only_active = any(active for _, active in headings)
    rows: list[dict[str, str]] = []
    for at, header, data in sr.find_tables(lines):
        if only_active and not next((a for n, a in reversed(headings) if n < at), False):
            continue
        if {"screen", "screen_key"} <= set(header):
            rows += [{k: sr.plain(v) for k, v in sr.row_dict(header, r).items()} for r in data]
    if not rows:
        raise sr.Problem(f"{path.name} has no table with screen and screen_key columns")
    return rows


def find_row(rows: list[dict[str, str]], wanted: str, role: str) -> dict[str, str]:
    name = sr.norm(wanted)
    mine = [r for r in rows if name in (sr.norm(r.get("screen")), sr.norm(r.get("screen_key")))]
    if len(mine) != 1:
        raise sr.Problem(f"Screens_Registry.md has {'no' if not mine else 'more than one'} row for the {role} `{wanted}`")
    if not mine[0].get("screen_key"):
        raise sr.Problem(f"the registry row of the {role} `{wanted}` has no screen_key")
    return mine[0]


def parse_maps(items: list[str]) -> list[tuple[str, str]]:
    out = []
    for item in items:
        old, sep, new = item.partition("=")
        if not sep or not old:
            raise sr.Problem(f"--map takes OLD=NEW, got `{item}`")
        out.append((old, new))
    return out


def substitutions(twin: dict[str, str], new: dict[str, str], maps: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """The replacements, as given: the --map ones first in the order given, then the registry's.
    The first to name an OLD string keeps it."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for old, repl in maps:
        if old not in seen:
            seen.add(old)
            out.append({"old": old, "new": repl, "source": "--map"})
    for field in IDENTIFIERS:
        old, repl = twin.get(field, ""), new.get(field, "")
        if old and repl and old != repl and old not in seen:
            seen.add(old)
            out.append({"old": old, "new": repl, "source": field})
    return out


def substitute(text: str, subs: list[dict[str, Any]]) -> str:
    """One pass over the text, longest OLD first, so nothing is half replaced or replaced twice."""
    for s in subs:
        s["count"] = 0
    if not subs:
        return text
    by_old = {s["old"]: s for s in subs}
    pattern = re.compile("|".join(re.escape(o) for o in sorted(by_old, key=len, reverse=True)))

    def swap(match: re.Match[str]) -> str:
        entry = by_old[match.group(0)]
        entry["count"] += 1
        return str(entry["new"])

    return pattern.sub(swap, text)


def inventory_ids(key: str) -> list[str]:
    """`screen-F002` gives F-002 and F002: the trailing letters-and-digits run, with and without a hyphen."""
    match = re.search(r"([A-Za-z]+)([0-9]+)$", key)
    return [f"{match.group(1)}-{match.group(2)}", f"{match.group(1)}{match.group(2)}"] if match else []


def twin_tokens(lines: list[str], skip: set[int], twin: dict[str, str]) -> list[dict[str, Any]]:
    """Every place the draft still holds something specific to the twin, by line number (1-based)."""
    named = sorted({twin[f] for f in ("screen", "screen_key", "url_segment") if twin.get(f)}, key=len, reverse=True)
    ids = inventory_ids(twin["screen_key"])
    id_pattern = re.compile("|".join(re.escape(i) + r"(?![0-9])" for i in ids)) if ids else None
    found: list[dict[str, Any]] = []
    for number, line in enumerate(lines, 1):
        if number in skip:
            continue
        spans: list[tuple[int, int]] = []
        for token in named:
            for m in re.finditer(re.escape(token), line):
                if not any(a < m.end() and m.start() < b for a, b in spans):
                    spans.append((m.start(), m.end()))
                    found.append({"line": number, "kind": "twin", "token": token, "at": m.start()})
        if id_pattern is None:
            continue
        for word in WORD.finditer(line):
            if any(a < word.end() and word.start() < b for a, b in spans) or not id_pattern.search(word.group(0)):
                continue
            exact = id_pattern.fullmatch(word.group(0)) is not None
            found.append({"line": number, "kind": "id" if exact else "decision", "token": word.group(0), "at": word.start()})
    found.sort(key=lambda f: (f["line"], f["at"]))
    for f in found:
        f.pop("at")
        f["text"] = lines[f["line"] - 1].strip()
    return found


def mark(text: str, twin_key: str) -> tuple[str, set[int]]:
    """The text with the marker line and the note under the H1 added; the line numbers they take."""
    eol = "\r\n" if "\r\n" in text else "\n"
    bom = "﻿" if text.startswith("﻿") else ""
    lines = text[len(bom):].split(eol)
    marker = f"{MARKER_PREFIX} from={twin_key} -->"
    out, skip, placed = [marker], {1}, False
    for line in lines:
        out.append(line)
        if not placed and H1.match(line):
            out += ["", NOTE]
            skip.add(len(out))
            placed = True
    if not placed:
        out[1:1] = [NOTE, ""]
        skip.add(2)
    return bom + eol.join(out), skip


def build(args: argparse.Namespace) -> dict[str, Any]:
    docs = args.docs
    rows = registry_rows(docs)
    twin, new = find_row(rows, args.twin, "twin"), find_row(rows, args.screen, "screen")
    if twin["screen_key"] == new["screen_key"]:
        raise sr.Problem("the twin and the screen are the same screen")
    source = sp.artifact(docs, twin["screen"], twin["screen_key"], "contract")
    target = sp.artifact(docs, new["screen"], new["screen_key"], "contract")
    if not source.is_file():
        raise sr.Problem(f"the twin's plan {source} does not exist")
    if target.exists() and not args.force:
        raise sr.Problem(f"{target} exists; give --force to overwrite it")
    try:
        text = source.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise sr.Problem(f"{source} cannot be read: {err}") from err
    warnings = [f"the twin's {track} status is `{twin.get(f'status_{track}') or 'empty'}`, not verified"
                for track in ("be", "fe") if sr.norm(twin.get(f"status_{track}")).lower() != "verified"]
    subs = substitutions(twin, new, parse_maps(args.map))
    body = substitute(text, subs)
    draft, skip = mark(body, twin["screen_key"])
    eol = "\r\n" if "\r\n" in draft else "\n"
    remaining = twin_tokens(draft.lstrip("﻿").split(eol), skip, twin)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(draft.encode("utf-8"))
    return {"twin": twin["screen_key"], "screen": new["screen_key"], "written": str(target), "warnings": warnings,
            "substitutions": subs, "remaining": remaining}


def render(report: dict[str, Any]) -> str:
    out = [f"Drafted `{report['written']}` from the plan of `{report['twin']}`", ""]
    out += [f"warning: {w}" for w in report["warnings"]]
    out.append(f"Substitutions ({len(report['substitutions'])}):")
    out += [f"  {s['count']:>4}  `{s['old']}` -> `{s['new']}`  ({s['source']})" for s in report["substitutions"]]
    labels = {"twin": "twin's name/key/url", "id": "twin's inventory id", "decision": "twin's decision id"}
    out += ["", f"Still specific to the twin ({len(report['remaining'])}):"]
    out += [f"  line {r['line']}: {labels[r['kind']]} `{r['token']}`  | {sr.trunc(r['text'], 100)}" for r in report["remaining"]]
    out += ["", "The marker on line 1 stays until every line is checked; gate G2 fails while it does."]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--docs", "--docs-dir", dest="docs", type=Path, required=True, help="the project's docs directory")
    parser.add_argument("--twin", required=True, help="the twin's `screen` or `screen_key` in Screens_Registry.md")
    parser.add_argument("--screen", required=True, help="the new screen's `screen` or `screen_key`")
    parser.add_argument("--map", action="append", default=[], metavar="OLD=NEW",
                        help="also replace this exact string, e.g. a table or field name; repeatable")
    parser.add_argument("--force", action="store_true", help="overwrite an existing plan")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        report = build(args)
    except sr.Problem as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=1) + "\n" if args.json else render(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
