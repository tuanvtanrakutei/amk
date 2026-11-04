#!/usr/bin/env python3
"""Compare a project's stage READMEs with the plugin's templates, and make them thin (A129).

Bootstrap used to copy seven stage READMEs into every project. They are the METHOD (identical for
every project) plus one index section of the project's own ("Current ..."). Copies drift: a later
release changes a template and no project ever sees it. A thin README keeps only the index and an
empty "Project overrides" section and points at the plugin's template, so the method is read from
the plugin and a release reaches every project.

Usage:
    python template_sync.py --docs DIR [--check] [--thin] [--json]

The files checked follow the project's layout. A docs folder with a `screens/` folder (one folder
per screen) checks `README.md` and `screens/README.md`. One with stage folders (`Screen_plans/`,
`Coding_Records/`, ...) checks `Screen_plans/README.md`, `Coding_Records/README.md`,
`Test_Instruction/README.md`, `Code_Review/README.md`, `Final_Acceptance/README.md`,
`Bug_Reports/README.md` and `README.md`, as before. One with both checks both sets and says so;
one with neither is read as the stage layout. Each file is classified against the CURRENT plugin
template:

  thin           first line is the `<!-- ak:template NAME -->` marker. Its "Project overrides"
                 headings (`### ...`) must still name a template section that exists, else the
                 finding `override-orphaned` (the template renamed or dropped that section).
  copy-current   a full copy whose method part equals the template. The method part is everything
                 except the index sections ("## Current ...", also "## 7. Current ...") and the
                 `{{...}}` placeholders the project filled in. Safe to thin. Stage-card marker
                 lines (`<!-- card: ... -->`, `<!-- /card -->`) are ignored on both sides.
  copy-drifted   a full copy whose method part differs. Per template section: `changed`, `missing`
                 or `added`, with a short unified diff (30 lines) for a changed one. A drifted
                 section is either an outdated copy or a deliberate project change; this script
                 cannot tell which (no git archaeology), so a person decides.
  missing        no file.

`--thin` rewrites only `copy-current` files; the index sections are carried over byte-for-byte
(the file's own line endings are kept). It never touches a drifted file. `--check` writes nothing
and fails when any file is `copy-drifted`, `override-orphaned` or `missing`. Without a flag the
report is printed and nothing is written.

Why: the method belongs to the plugin; a project's copy can only get stale. What the project owns
(its index, its deliberate changes) must stay visible and be the only thing in the file.

Exit status: 0 ok, 1 (`--check`) a file is drifted, orphaned or missing, 2 unusable (no docs
directory, no templates).
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"

# Source of truth: the copy table of skills/bootstrap-project/SKILL.md (READMEs only; the other
# templates are filled by the project and have no method part to share).
MAPPING = [
    ("README.md", "DOCS_README.md"),
    ("Screen_plans/README.md", "Screen_plans_README.md"),
    ("Coding_Records/README.md", "Coding_Records_README.md"),
    ("Test_Instruction/README.md", "Test_Instruction_README.md"),
    ("Code_Review/README.md", "Code_Review_README.md"),
    ("Final_Acceptance/README.md", "Final_Acceptance_README.md"),
    ("Bug_Reports/README.md", "Bug_Reports_README.md"),
]

# The files a project with one folder per screen keeps: the docs README and `screens/README.md`.
# MAPPING above stays the stage-folder set; `mapping_for` picks by the project's layout.
MAPPING_SCREENS = [
    ("README.md", "DOCS_README.md"),
    ("screens/README.md", "screens_README.md"),
]
STAGE_FOLDERS = ("Screen_plans", "Coding_Records", "Test_Instruction", "Code_Review", "Final_Acceptance",
                 "Bug_Reports")
MIXED_NOTE = ("both layouts are present (a `screens/` folder and stage folders): both sets of READMEs "
              "are checked")

MARKER_RE = re.compile(r"^<!--\s*ak:template\s+(\S+?)\s*-->\s*$")
INDEX_RE = re.compile(r"^##\s+(?:\d+\.\s+)?Current\s")
PLACEHOLDER_RE = re.compile(r"\{\{.*?\}\}", re.S)
FENCE_RE = re.compile(r"^\s{0,3}(```|~~~)")
CARD_MARKER_RE = re.compile(r"^\s*<!--\s*(?:card:.*?|/card\s*)-->\s*$")
PREAMBLE = "(preamble)"
OVERRIDES = "## Project overrides"
DIFF_CAP = 30

THIN_BODY = (
    "This folder follows the plugin's template, read from the installed plugin:\n"
    "`${{CLAUDE_PLUGIN_ROOT}}/modernize/templates/{name}`. Read it first; this file holds only what is this\n"
    "project's own.\n"
)

def drop_card_markers(text: str) -> str:
    """The text without its stage-card marker lines (`<!-- card: ... -->`, `<!-- /card -->`).

    The templates carry them so `build_stage_cards.py` can cut a template into a stage card; a copy
    made before they were added has none. They are not method, so neither side's markers count.
    """
    return "".join(line for line in text.splitlines(keepends=True) if not CARD_MARKER_RE.match(line))


def norm(text: str) -> str:
    """CRLF to LF, trailing whitespace stripped per line, card markers dropped."""
    lines = (line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"))
    return "\n".join(line for line in lines if not CARD_MARKER_RE.match(line))


def split_sections(text: str) -> list[tuple[str, str]]:
    """[(heading line or PREAMBLE, body text with its trailing newline)], fence-aware."""
    out: list[tuple[str, list[str]]] = [(PREAMBLE, [])]
    fenced = False
    for line in text.split("\n"):
        if FENCE_RE.match(line):
            fenced = not fenced
        if not fenced and line.startswith("## "):
            out.append((line.rstrip(), []))
        else:
            out[-1][1].append(line)
    return [(h, "\n".join(b)) for h, b in out]


def template_regex(text: str) -> re.Pattern:
    parts = PLACEHOLDER_RE.split(text)
    return re.compile(".*?".join(re.escape(p) for p in parts), re.S)


def body_matches(template_body: str, project_body: str) -> bool:
    tb, pb = template_body.strip("\n"), project_body.strip("\n")
    if "{{" not in tb:
        return tb == pb
    return template_regex(tb).fullmatch(pb) is not None


def diff_lines(template_body: str, project_body: str) -> list[str]:
    """Unified diff, a project line that fills a template placeholder counting as equal."""
    t_lines = template_body.strip("\n").split("\n")
    regs = [(t, template_regex(t)) for t in t_lines if "{{" in t]
    p_lines = []
    for p in project_body.strip("\n").split("\n"):
        for t, rx in regs:
            if rx.fullmatch(p):
                p = t
                break
        p_lines.append(p)
    d = list(difflib.unified_diff(t_lines, p_lines, "template", "project", lineterm="", n=1))
    if len(d) > DIFF_CAP:
        d = d[:DIFF_CAP] + [f"... ({len(d) - DIFF_CAP} more diff lines)"]
    return d


def heading_text(heading: str) -> str:
    return heading.lstrip("#").strip().replace("`", "")


def template_h1(text: str) -> str:
    fenced = False
    for line in text.split("\n"):
        if FENCE_RE.match(line):
            fenced = not fenced
        if not fenced and line.startswith("# "):
            return line.rstrip()
    return "# README"


def compare(template: str, project: str) -> dict:
    t_secs = [(h, b) for h, b in split_sections(norm(template)) if not INDEX_RE.match(h)]
    p_secs = [(h, b) for h, b in split_sections(norm(project)) if not INDEX_RE.match(h)]
    p_map: dict[str, str] = {}
    for h, b in p_secs:
        p_map.setdefault(h, b)
    t_heads = {h for h, _ in t_secs}
    sections = []
    for h, tb in t_secs:
        if h not in p_map:
            if h == PREAMBLE and not tb.strip():
                continue
            sections.append({"section": h, "state": "missing"})
        elif not body_matches(tb, p_map[h]):
            sections.append({"section": h, "state": "changed", "diff": diff_lines(tb, p_map[h])})
    for h, _ in p_secs:
        if h not in t_heads:
            sections.append({"section": h, "state": "added"})
    return {"sections": sections}


def override_headings(text: str) -> list[str]:
    for h, b in split_sections(norm(text)):
        if h == OVERRIDES:
            fenced, out = False, []
            for line in b.split("\n"):
                if FENCE_RE.match(line):
                    fenced = not fenced
                if not fenced and line.startswith("### "):
                    out.append(line[4:].strip())
            return out
    return []


def names_section(heading: str, template_heads: list[str]) -> bool:
    h = heading.replace("`", "").strip().lstrip("#").strip().lower()
    return any(t and (h == t.lower() or t.lower() in h) for t in template_heads)


def index_sections(text: str, fallback: str) -> str:
    """The index sections of `text` (kept as written, LF), else those of `fallback`."""
    secs = [(h, b) for h, b in split_sections(drop_card_markers(text.replace("\r\n", "\n"))) if INDEX_RE.match(h)]
    if not secs:
        secs = [(h, b) for h, b in split_sections(drop_card_markers(fallback.replace("\r\n", "\n"))) if INDEX_RE.match(h)]
    return "".join(h + "\n" + b.rstrip("\n") + "\n\n" for h, b in secs).rstrip("\n") + "\n" if secs else ""


def build_thin(name: str, template: str, project: str) -> str:
    # The project's own title: the template's carries `{{PROJECT_NAME}}`, which a thin copy
    # then left unsubstituted for validate_docs to report.
    title = template_h1(norm(project))
    if title == "# README" or "{{" in title:
        title = template_h1(norm(template))
    parts = [
        f"<!-- ak:template {name} -->\n",
        title + "\n\n",
        THIN_BODY.format(name=name) + "\n",
        OVERRIDES + "\n\n",
        "None.\n",
    ]
    idx = index_sections(project, template)
    if idx:
        parts.append("\n" + idx)
    return "".join(parts)


def read(path: Path) -> str:
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def classify(docs: Path, rel: str, name: str, template: str) -> dict:
    path = docs / rel
    rec: dict = {"file": rel, "template": name}
    if not path.is_file():
        rec["status"] = "missing"
        return rec
    text = read(path)
    first = norm(text).split("\n", 1)[0]
    if MARKER_RE.match(first):
        rec["status"] = "thin"
        heads = [heading_text(h) for h, _ in split_sections(norm(template)) if h != PREAMBLE]
        orphans = [h for h in override_headings(text) if not names_section(h, heads)]
        rec["orphaned"] = orphans
        if orphans:
            rec["findings"] = [{"code": "override-orphaned", "heading": h} for h in orphans]
        return rec
    cmp = compare(template, text)
    rec["sections"] = cmp["sections"]
    rec["status"] = "copy-drifted" if cmp["sections"] else "copy-current"
    if cmp["sections"]:
        rec["note"] = ("a drifted section is either an outdated copy or a deliberate project change; "
                       "this script cannot tell which - a person decides")
    return rec


def layout_of(docs: Path) -> str:
    """`screens` (a `screens/` folder, no stage folders), `mixed` (both), else `stages`.

    A docs folder with neither is `stages`: the files bootstrap used to copy are the ones expected."""
    has_screens = (docs / "screens").is_dir()
    has_stages = any((docs / folder).is_dir() for folder in STAGE_FOLDERS)
    if has_screens and has_stages:
        return "mixed"
    return "screens" if has_screens else "stages"


def mapping_for(docs: Path) -> list[tuple[str, str]]:
    """The (file, template) pairs to check for this project's layout."""
    kind = layout_of(docs)
    if kind == "screens":
        return list(MAPPING_SCREENS)
    if kind == "mixed":
        return list(MAPPING) + [pair for pair in MAPPING_SCREENS if pair not in MAPPING]
    return list(MAPPING)


def run(docs: Path, thin: bool) -> list[dict]:
    results = []
    for rel, name in mapping_for(docs):
        template = read(TEMPLATES / name)
        rec = classify(docs, rel, name, template)
        if thin and rec["status"] == "copy-current":
            path = docs / rel
            old = read(path)
            new = build_thin(name, template, old)
            if "\r\n" in old:
                new = new.replace("\n", "\r\n")
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(new)
            rec["rewritten"] = True
        results.append(rec)
    return results


def failing(rec: dict) -> bool:
    return rec["status"] in ("copy-drifted", "missing") or bool(rec.get("orphaned"))


def render(results: list[dict]) -> str:
    lines = []
    for r in results:
        extra = " (rewritten to thin)" if r.get("rewritten") else ""
        lines.append(f"{r['status']:13} {r['file']}{extra}")
        for f in r.get("findings", []):
            lines.append(f"    override-orphaned: '### {f['heading']}' names no section of {r['template']}")
        for s in r.get("sections", []):
            lines.append(f"    {s['state']}: {s['section']}")
            for d in s.get("diff", []):
                lines.append("        " + d)
        if r.get("note"):
            lines.append("    note: " + r["note"])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--docs", "--docs-dir", dest="docs", required=True, help="the project's docs directory")
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 when drifted, orphaned or missing")
    ap.add_argument("--thin", action="store_true", help="rewrite copy-current files to the thin shape")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # the diffs carry the templates' dashes
    docs = Path(args.docs)
    if not docs.is_dir():
        print(f"unusable: docs directory not found: {docs}", file=sys.stderr)
        return 2
    if not all((TEMPLATES / n).is_file() for _, n in mapping_for(docs)):
        print(f"unusable: templates missing under {TEMPLATES}", file=sys.stderr)
        return 2
    if args.check and args.thin:
        print("unusable: --check writes nothing; do not combine it with --thin", file=sys.stderr)
        return 2
    results = run(docs, thin=args.thin)
    if args.json:
        kind = layout_of(docs)
        out = {"docs": str(docs), "layout": kind, "files": results}
        if kind == "mixed":
            out["note"] = MIXED_NOTE
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        if layout_of(docs) == "mixed":
            print("note: " + MIXED_NOTE)
        print(render(results))
    return 1 if args.check and any(failing(r) for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
