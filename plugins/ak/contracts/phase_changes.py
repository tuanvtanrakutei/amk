"""What changed in the phase documents since a person last accepted them (the change digest).

The phase documents are kept current by agents when a decision or an erratum lands. A person
does not reread 500 to 850 lines to check that: they read what changed, one row per changed
claim, with the item codes and evidence ids it rests on. This module compares a phase document
with the copy a person accepted last and returns those rows. It reads text only and decides
nothing; the page is `{APP}_Changes.md`, written by `phase_changes.py`.

A unit of comparison is a table row (keyed by its first cell, usually an identifier) or a line of
prose (matched by position inside its section). The Evidence Register is not compared: a changed
claim shows the evidence ids it cites, and a register row is not something a person reviews.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

LINK = re.compile(r"\[([^\]]+)\]\(#[^)]*\)")
ANCHOR = re.compile(r"<a\s+id=\"[^\"]*\"\s*></a>")
FENCE = re.compile(r"```.*?```", re.DOTALL)
EVIDENCE_ID = re.compile(r"\b[A-Z][A-Z0-9]*-P[1-6]-[A-Z][A-Z0-9_]*-\d{3,}\b")
ITEM_CODE = re.compile(r"\b(?:BR|WF|F|RA|RD|RW|RS|AS|UK|DISC|OB|E)-\d+\b|\bQ\d+\b|\bD-[A-Z0-9-]+\b")
REGISTER_HEAD = re.compile(r"(?i)^evidence register$")
SHOWN = 300


@dataclass(frozen=True)
class Change:
    section: str
    item: str
    kind: str  # added | changed | removed
    was: str
    now: str

    def codes(self) -> list[str]:
        text = f"{self.was} {self.now}"
        return sorted(set(ITEM_CODE.findall(text)) | set(EVIDENCE_ID.findall(text)))


def clean(text: str) -> str:
    return " ".join(ANCHOR.sub("", LINK.sub(r"\1", text)).split())


def sections(text: str) -> list[tuple[str, list[str]]]:
    """(heading, lines) for each `## ` section; the lines before the first one are the preface."""
    out: list[tuple[str, list[str]]] = [("(preface)", [])]
    for line in FENCE.sub("", text).splitlines():
        if line.startswith("## "):
            out.append((clean(line[3:]), []))
        else:
            out[-1][1].append(line)
    return out


def units(lines: list[str]) -> tuple[dict[str, str], list[str]]:
    """Table rows by first cell, and the prose lines in order."""
    rows: dict[str, str] = {}
    prose: list[str] = []
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("<!--"):
            continue
        if line.startswith("|"):
            cells = [clean(c) for c in line.strip("|").split("|")]
            if not cells or set("".join(cells)) <= set("-: "):
                continue
            key = cells[0] or "(row)"
            while key in rows:  # a repeated key stays visible as its own row
                key += "'"
            rows[key] = " | ".join(cells[1:])
        else:
            prose.append(clean(line))
    return rows, prose


def compare(old: str, new: str) -> list[Change]:
    before = {h: units(lines) for h, lines in sections(old)}
    after = {h: units(lines) for h, lines in sections(new)}
    order = [h for h, _ in sections(new)] + [h for h, _ in sections(old) if h not in after]
    changes: list[Change] = []
    for head in order:
        if REGISTER_HEAD.match(head):
            continue
        old_rows, old_prose = before.get(head, ({}, []))
        new_rows, new_prose = after.get(head, ({}, []))
        for key, now in new_rows.items():
            if key not in old_rows:
                changes.append(Change(head, key, "added", "", now))
            elif old_rows[key] != now:
                changes.append(Change(head, key, "changed", old_rows[key], now))
        changes += [Change(head, key, "removed", was, "") for key, was in old_rows.items() if key not in new_rows]
        matcher = difflib.SequenceMatcher(a=old_prose, b=new_prose, autojunk=False)
        for tag, a0, a1, b0, b1 in matcher.get_opcodes():
            if tag == "equal":
                continue
            gone, came = old_prose[a0:a1], new_prose[b0:b1]
            for i in range(max(len(gone), len(came))):
                was = gone[i] if i < len(gone) else ""
                now = came[i] if i < len(came) else ""
                kind = "changed" if was and now else ("added" if now else "removed")
                changes.append(Change(head, "text", kind, was, now))
    return changes


def shown(text: str) -> str:
    text = text.replace("|", "\\|")
    return text if len(text) <= SHOWN else text[:SHOWN].rsplit(" ", 1)[0] + " ..."


def render(app: str, per_document: dict[str, list[Change]], *, baseline: bool) -> str:
    out = ["<!-- generated-by: ak changes -->", f"# {app} — Changes since the last accepted state", "",
           "Audience: person", ""]
    if not baseline:
        out += ["No accepted state exists yet, so there is nothing to compare with. After you have read the "
                "phase documents, run `$ak changes --accept` to record them as the state to compare against.", ""]
        return "\n".join(out) + "\n"
    total = sum(len(v) for v in per_document.values())
    out += ["What changed in the phase documents since a person last accepted them: one row per changed claim, "
            "with the item codes and evidence ids it rests on. Generated by `$ak changes`; read it instead of "
            "rereading the documents, then run `$ak changes --accept`. It has no date on purpose.", ""]
    if not total:
        return "\n".join(out + ["No change since the last accepted state.", ""]) + "\n"
    out += ["| Document | Added | Changed | Removed |", "|---|---:|---:|---:|"]
    for name, changes in per_document.items():
        count = {k: sum(1 for c in changes if c.kind == k) for k in ("added", "changed", "removed")}
        out.append(f"| {name} | {count['added']} | {count['changed']} | {count['removed']} |")
    for name, changes in per_document.items():
        if not changes:
            continue
        out += ["", f"## {name}", "", "| Section | Item | Change | Was | Now | Codes |", "|---|---|---|---|---|---|"]
        for c in changes:
            out.append(f"| {shown(c.section)} | {shown(c.item)} | {c.kind} | {shown(c.was) or '-'} | "
                       f"{shown(c.now) or '-'} | {', '.join(c.codes()) or '-'} |")
    return "\n".join(out) + "\n"
