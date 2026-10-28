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
acts on (a contents table, history, rationale for humans, a project's own index): a decision, not a
default. Blocks never nest, open on the line before a heading, and every heading of level 2 or
deeper must sit inside exactly one block. Headings inside fenced code are not headings.

`<cards>/cards.json` says which sources are read and which stages each card holds. A source is a
manual in the docs directory (`MASTER_WORKFLOW.md`), or a path with a `/`, relative to the docs
directory's parent, `modernize/` (`templates/Coding_Records_README.md`): a stage's README template
holds its agent prompt and required structure, so the card carries it and the agent makes no second
read for it.

A card is written to `<cards>/<card>.md`. One Read returns about 60 KB of this markdown, so a card
larger than `PART_BYTES` (55,000 bytes, `part_bytes` in cards.json) is written as parts:
`<card>.md` is part 1 and `<card>.2.md`, `<card>.3.md`, ... follow. A card is split only between
blocks, never inside one, and part 1's header names every part and says to read all of them. A
block larger than a part is an error: split its section in the manual.

Default mode writes the cards (and removes parts a card no longer has); `--check` writes nothing
and reports a card or part that differs from what would be generated, is missing, or is not
generated from cards.json. Per card the size in bytes, its share of the sources and its parts are
printed (`--json` for a machine).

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
PART_BYTES = 55_000


def read_lines(path: Path) -> list[str]:
    text = path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
    lines = text.split("\n")
    return lines[:-1] if lines and lines[-1] == "" else lines


def source_path(docs: Path, src: str) -> Path:
    """A bare name is a manual in `docs`; a path with a `/` is relative to `docs`'s parent (`modernize/`)."""
    return docs.parent / src if "/" in src else docs / src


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
    part = cfg.get("part_bytes", PART_BYTES)
    if not isinstance(part, int) or isinstance(part, bool) or part < 1000:
        problems.append(f"{path}:0: `part_bytes` must be an integer of at least 1000")
    for name, spec in cfg["cards"].items():
        for s in (spec or {}).get("stages", []):
            if s not in STAGES:
                problems.append(f"{path}:0: card `{name}` names unknown stage id `{s}`")
    return cfg


def part_file(card: str, k: int) -> str:
    return f"{card}.md" if k == 1 else f"{card}.{k}.md"


def header(card: str, stages: list[str], k: int, n: int) -> str:
    title = f"# Stage card: {card}" if n == 1 else f"# Stage card: {card}, part {k} of {n}"
    lines = [title, "",
             f"> Generated by `{GENERATOR}` from the manuals in `modernize/docs/` and the stage README templates in `modernize/templates/`. Do not edit it by hand: change the source and regenerate.",
             f"> Stages held: {', '.join(stages)}. The source named above each block is the authority; open it when this card is not enough."]
    if n > 1:
        names = ", ".join(f"`{part_file(card, i)}`" for i in range(1, n + 1))
        lines.append(f"> This card has {n} parts: {names}. Read every part before you act: each holds different sections, and none repeats another.")
    return "\n".join(lines) + "\n\n"


def blocks_for(stages: list[str], parsed: dict[str, list[dict[str, Any]]], sources: list[str]) -> list[str]:
    out = []
    for src in sources:
        for b in parsed[src]:
            if b["stages"] & set(stages):
                out.append("\n".join([f"<!-- from {src} -->", f"> Source: {src} § {b['heading']}", "", *b["lines"]]))
    return out


def pack(blocks: list[str], limit: int) -> list[list[str]]:
    """Blocks in order, cut into groups whose text (blocks joined by a blank line) stays within `limit` bytes."""
    parts: list[list[str]] = [[]]
    size = 0
    for b in blocks:
        n = len(b.encode("utf-8"))
        if parts[-1] and size + 2 + n > limit:
            parts.append([])
            size = 0
        size += n + (2 if parts[-1] else 0)
        parts[-1].append(b)
    return parts


def render(card: str, stages: list[str], parsed: dict[str, list[dict[str, Any]]], sources: list[str],
           part_bytes: int = PART_BYTES, problems: list[str] | None = None) -> dict[str, str]:
    """{file name: text} for one card: one file, or its parts when it is larger than `part_bytes`."""
    blocks = blocks_for(stages, parsed, sources)
    n = 1
    while True:
        room = part_bytes - max(len(header(card, stages, k, n).encode("utf-8")) for k in range(1, n + 1)) - 1
        groups = pack(blocks, room)
        if len(groups) <= n:
            break
        n = len(groups)
    n = len(groups)
    for b in blocks:
        if len(b.encode("utf-8")) > room and problems is not None:
            problems.append(f"card `{card}`: block `{b.splitlines()[1]}` is larger than a part ({part_bytes} bytes); split its section in the source")
    return {part_file(card, k): (header(card, stages, k, n) + "\n\n".join(g)).rstrip("\n") + "\n"
            for k, g in enumerate(groups, start=1)}


def build(docs: Path, cards: Path) -> tuple[dict[str, str], dict[str, Any], list[str]]:
    problems: list[str] = []
    cfg = load_config(cards, problems)
    parsed: dict[str, list[dict[str, Any]]] = {}
    total = 0
    for src in cfg["sources"]:
        path = source_path(docs, src)
        if not path.is_file():
            problems.append(f"{src}:0: source listed in cards.json does not exist ({path})")
            continue
        total += len(path.read_bytes())
        parsed[src] = parse_source(src, read_lines(path), problems)
    if problems:
        return {}, {}, problems
    part_bytes = cfg.get("part_bytes", PART_BYTES)
    files: dict[str, str] = {}
    report: dict[str, Any] = {"cards": {}, "sources_bytes": total, "part_bytes": part_bytes}
    for name, spec in cfg["cards"].items():
        card_files = render(name, list(spec["stages"]), parsed, cfg["sources"], part_bytes, problems)
        files.update(card_files)
        sizes = [{"file": f, "bytes": len(t.encode("utf-8"))} for f, t in card_files.items()]
        whole = sum(p["bytes"] for p in sizes)
        report["cards"][name] = {"bytes": whole, "share": round(whole / total, 4) if total else 0.0, "parts": sizes}
    if problems:
        return {}, {}, problems
    return files, report, problems


def is_generated_name(name: str, cards: list[str]) -> bool:
    """A file name this script owns: `<card>.md` or `<card>.<n>.md` for a card of cards.json."""
    return any(name == f"{c}.md" or re.fullmatch(re.escape(c) + r"\.\d+\.md", name) for c in cards)


def main(argv: list[str] | None = None) -> int:
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--docs", type=Path, default=here.parent / "docs", help="the manuals (default: ../docs); a source with a `/` is read from its parent")
    ap.add_argument("--cards", type=Path, default=here.parent / "cards", help="holds cards.json and the generated cards (default: ../cards)")
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 when a card or part is stale, missing or extra")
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
    extra = [p for p in sorted(args.cards.glob("*.md")) if p.name not in files]
    if args.check:
        for name, text in files.items():
            path = args.cards / name
            if not path.is_file():
                stale.append(f"{name}: missing")
            elif path.read_bytes() != text.encode("utf-8"):
                stale.append(f"{name}: differs from what the manuals generate")
        stale += [f"{p.name}: not a card or part of cards.json" for p in extra]
    else:
        for name, text in files.items():
            with open(args.cards / name, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        for p in extra:  # a part the card no longer has: an agent told to read every part would read it
            if is_generated_name(p.name, list(report["cards"])):
                p.unlink()
    if args.json:
        sys.stdout.write(json.dumps({**report, "stale": stale}, ensure_ascii=False, indent=1) + "\n")
    else:
        for name, r in report["cards"].items():
            parts = "" if len(r["parts"]) == 1 else "  parts: " + ", ".join(f"{p['file']} {p['bytes']}" for p in r["parts"])
            print(f"{name:<10} {r['bytes']:>8} bytes  {r['share'] * 100:5.1f}% of the sources ({report['sources_bytes']} bytes){parts}")
        for s in stale:
            print(f"stale: {s}")
    return 1 if stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
