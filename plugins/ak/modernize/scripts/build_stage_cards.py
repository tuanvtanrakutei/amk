#!/usr/bin/env python3
"""Generate the stage cards: the part of the manuals one stage needs, cut out by markers.

    python3 build_stage_cards.py [--docs DIR] [--cards DIR] [--check] [--json]

Every modernize skill used to say "read MASTER_WORKFLOW.md in full and the rule documents", tens of
thousands of tokens of which one stage needs a fraction. A hand-copied summary would drift from the
manuals, so the cards are generated: the manuals stay the only source and mark which stage reads
which part. A marker is a line of its own, an HTML comment, invisible when rendered:

    <!-- card: s2 s3a -->
    ...one or more whole sections, verbatim...
    <!-- /card -->

Stage ids: pre s1 s2 s3a s3b s4a s4b s5 s6 orch. `<!-- card: none -->` marks content no stage agent
acts on (a contents table, history, rationale for humans): a decision, not a default. Blocks never
nest, open on the line before a heading, and every heading of level 2 or deeper must sit inside
exactly one block. Headings inside fenced code are not headings.

`<cards>/cards.json` says which sources are read and which stages each card holds. The cards are
written to `<cards>/<card>.md`. Default mode writes them; `--check` writes nothing and reports
a card that differs from what would be generated, is missing, or has no entry in cards.json.
Per card the size in bytes and its share of the sources is printed (`--json` for a machine).

Exit status: 0 ok (or check clean), 1 check found stale cards, 2 invalid markers or config
(nothing is written). Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

STAGES = ("pre", "s1", "s2", "s3a", "s3b", "s4a", "s4b", "s5", "s6", "orch")
OPEN = re.compile(r"^<!--\s*card:(.*?)-->\s*$")
CLOSE = re.compile(r"^<!--\s*/card\s*-->\s*$")
LOOSE = re.compile(r"^\s*<!--\s*/?card\b")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")
GENERATOR = "modernize/scripts/build_stage_cards.py"


def read_lines(path: Path) -> list[str]:
    text = path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
    lines = text.split("\n")
    return lines[:-1] if lines and lines[-1] == "" else lines


def parse_source(name: str, lines: list[str], problems: list[str]) -> list[dict[str, Any]]:
    """The blocks of one manual: {stages, lines, heading}. Findings go to `problems` as FILE:LINE: message."""
    blocks: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    fenced = False
    for n, line in enumerate(lines, start=1):
        if FENCE.match(line):
            fenced = not fenced
        if fenced or FENCE.match(line):
            if cur is not None:
                cur["lines"].append(line)
            continue
        if LOOSE.match(line):
            m, c = OPEN.match(line), CLOSE.match(line)
            if m:
                words = m.group(1).split()
                bad = [w for w in words if w != "none" and w not in STAGES]
                if not words:
                    problems.append(f"{name}:{n}: card marker names no stage")
                elif "none" in words and len(words) > 1:
                    problems.append(f"{name}:{n}: `none` cannot be combined with stage ids")
                for w in bad:
                    problems.append(f"{name}:{n}: unknown stage id `{w}`")
                if cur is not None:
                    problems.append(f"{name}:{n}: block opened at line {cur['line']} is not closed before this one (blocks never nest)")
                    blocks.append(cur)
                nxt = lines[n] if n < len(lines) else ""
                if not HEADING.match(nxt):
                    problems.append(f"{name}:{n}: a block must open on the line directly before a heading")
                cur = {"stages": set() if "none" in words else {w for w in words if w in STAGES}, "lines": [], "line": n, "none": "none" in words}
            elif c:
                if cur is None:
                    problems.append(f"{name}:{n}: closing marker with no open block")
                else:
                    blocks.append(cur)
                    cur = None
            else:
                problems.append(f"{name}:{n}: card marker does not parse: {line.strip()}")
            continue
        h = HEADING.match(line)
        if cur is None:
            if h and len(h.group(1)) >= 2:
                problems.append(f"{name}:{n}: heading `{line.strip()}` is outside every card block")
            continue
        cur["lines"].append(line)
    if cur is not None:
        problems.append(f"{name}:{cur['line']}: block is never closed")
        blocks.append(cur)
    out = []
    for b in blocks:
        heading = next((HEADING.match(x).group(2) for x in b["lines"] if HEADING.match(x)), "")
        body = list(b["lines"])
        while body and not body[-1].strip():
            body.pop()
        out.append({"stages": b["stages"], "lines": body, "heading": heading})
    return out


def load_config(cards: Path, problems: list[str]) -> dict[str, Any]:
    path = cards / "cards.json"
    try:
        cfg = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as err:
        problems.append(f"{path}:0: cannot be read: {err}")
        return {"sources": [], "cards": {}}
    if not isinstance(cfg.get("sources"), list) or not isinstance(cfg.get("cards"), dict):
        problems.append(f"{path}:0: needs a `sources` list and a `cards` object")
        return {"sources": [], "cards": {}}
    for name, spec in cfg["cards"].items():
        for s in (spec or {}).get("stages", []):
            if s not in STAGES:
                problems.append(f"{path}:0: card `{name}` names unknown stage id `{s}`")
    return cfg


def render(card: str, stages: list[str], parsed: dict[str, list[dict[str, Any]]], sources: list[str]) -> str:
    out = [f"# Stage card: {card}", "",
           f"> Generated by `{GENERATOR}` from the manuals in `modernize/docs/`. Do not edit it by hand: change the manual and regenerate.",
           f"> Stages held: {', '.join(stages)}. The manual named above each block is the authority; open it when this card is not enough.", ""]
    for src in sources:
        for b in parsed[src]:
            if b["stages"] & set(stages):
                out += [f"<!-- from {src} -->", f"> Source: {src} § {b['heading']}", "", *b["lines"], ""]
    while out[-1] == "":
        out.pop()
    return "\n".join(out) + "\n"


def build(docs: Path, cards: Path) -> tuple[dict[str, str], dict[str, Any], list[str]]:
    problems: list[str] = []
    cfg = load_config(cards, problems)
    parsed: dict[str, list[dict[str, Any]]] = {}
    total = 0
    for src in cfg["sources"]:
        path = docs / src
        if not path.is_file():
            problems.append(f"{src}:0: source listed in cards.json does not exist in {docs}")
            continue
        total += len(path.read_bytes())
        parsed[src] = parse_source(src, read_lines(path), problems)
    if problems:
        return {}, {}, problems
    files = {f"{name}.md": render(name, list(spec["stages"]), parsed, cfg["sources"]) for name, spec in cfg["cards"].items()}
    report = {"cards": {f[:-3]: {"bytes": len(t.encode("utf-8")), "share": round(len(t.encode("utf-8")) / total, 4) if total else 0.0}
                        for f, t in files.items()}, "sources_bytes": total}
    return files, report, problems


def main(argv: list[str] | None = None) -> int:
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--docs", type=Path, default=here.parent / "docs", help="the manuals (default: ../docs)")
    ap.add_argument("--cards", type=Path, default=here.parent / "cards", help="holds cards.json and the generated cards (default: ../cards)")
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 when a card is stale, missing or extra")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    files, report, problems = build(args.docs, args.cards)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 2
    stale: list[str] = []
    if args.check:
        for name, text in files.items():
            path = args.cards / name
            if not path.is_file():
                stale.append(f"{name}: missing")
            elif path.read_bytes() != text.encode("utf-8"):
                stale.append(f"{name}: differs from what the manuals generate")
        stale += [f"{p.name}: not a card of cards.json" for p in sorted(args.cards.glob("*.md")) if p.name not in files]
    else:
        for name, text in files.items():
            with open(args.cards / name, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
    if args.json:
        sys.stdout.write(json.dumps({**report, "stale": stale}, ensure_ascii=False, indent=1) + "\n")
    else:
        for name, r in report["cards"].items():
            print(f"{name:<10} {r['bytes']:>8} bytes  {r['share'] * 100:5.1f}% of the sources ({report['sources_bytes']} bytes)")
        for s in stale:
            print(f"stale: {s}")
    return 1 if stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
