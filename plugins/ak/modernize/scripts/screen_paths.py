#!/usr/bin/env python3
"""Where a screen's artifact lives: one resolver for both layouts (A140).

    python3 screen_paths.py --docs <docs> --screen <screen> --key <screen_key> [--kind KIND] [--json]

A screen's artifacts used to be spread over six folders named for the stage that wrote them
(`Screen_plans/<screen>.md`, `Coding_Records/`, `Test_Instruction/`, `Code_Review/`,
`Final_Acceptance/`, `Bug_Reports/`). They now live in one folder per screen, named by its key, each
file named for what it does:

    screens/<screen_key>/contract.md          what is built
    screens/<screen_key>/tests.md             how it is tested
    screens/<screen_key>/evidence/            what the tests proved
    screens/<screen_key>/code-review.md       the Stage 5 verdict (code-review.history.md beside it)
    screens/<screen_key>/owner-review.md      the owner's page (owner-review.json holds the answer)
    screens/<screen_key>/assets/              the legacy pictures the owner's page shows

Every script, card and manual names an artifact through `artifact()`, never by joining folder names, so
the two layouts are read the same way. A screen verified before the change keeps its old files, and a
new screen gets the new layout. The rule, per artifact:

  1. the new path when it exists;
  2. else the old path when it exists;
  3. else the path in the screen's layout: the new one, unless the screen already has files in the old
     layout and none in the new. A screen is never split across the two.

A kind that one layout does not have resolves to None there: the coding record and the bug report exist
only in the old layout, the owner's answer and the assets only in the new one. The one exception to "a
screen is never split" is read-only: the old coding record of a screen already in the new layout is still
found by `--kind coding-record`, but the coding facts are written where `coding_target()` says, the
evidence folder, and the old record is left as it is.

Reads the file system only. Writes nothing. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCREENS = "screens"

# kind -> (new path inside screens/<key>/, old path with {screen} and {key}); None where a layout has none.
KINDS: dict[str, tuple[str | None, str | None]] = {
    "contract": ("contract.md", "Screen_plans/{screen}.md"),
    "tests": ("tests.md", "Test_Instruction/{screen}.md"),
    "evidence": ("evidence", "Test_Instruction/{key}"),
    "code-review": ("code-review.md", "Code_Review/{screen}.md"),
    "code-review-history": ("code-review.history.md", "Code_Review/{screen}.history.md"),
    "owner-review": ("owner-review.md", "Final_Acceptance/{screen}.md"),
    "owner-answer": ("owner-review.json", None),
    "assets": ("assets", None),
    "coding-record": (None, "Coding_Records/{screen}.md"),
    # The coding facts (status, files, decisions) the coding record's blocks held, as data.
    "coding-facts": ("evidence/coding.json", None),
    "bug-report": (None, "Bug_Reports/{screen}.md"),
}
# The UI state hashes: `ui-states.json` in the new evidence folder, `ui-signoff.json` in the old one.
UI_STATES = ("ui-states.json", "ui-signoff.json")


def _new(docs: Path, key: str, kind: str) -> Path | None:
    rel = KINDS[kind][0]
    return docs / SCREENS / key / rel if rel else None


def _old(docs: Path, screen: str, key: str, kind: str) -> Path | None:
    rel = KINDS[kind][1]
    return docs / rel.format(screen=screen, key=key) if rel else None


def layout(docs: Path, screen: str, key: str) -> str:
    """`screens` or `stages`: the layout this screen's artifacts are in, or will be written in."""
    if (docs / SCREENS / key).is_dir():
        return "screens"
    for kind in KINDS:
        old = _old(docs, screen, key, kind)
        if old is not None and old.exists():
            return "stages"
    return "screens"


def artifact(docs: Path | str, screen: str, key: str, kind: str) -> Path | None:
    """The path of one artifact of a screen: where it is, or where it is to be written."""
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}; one of {', '.join(KINDS)}")
    docs = Path(docs)
    new, old = _new(docs, key, kind), _old(docs, screen, key, kind)
    if new is not None and new.exists():
        return new
    if old is not None and old.exists():
        return old
    return new if layout(docs, screen, key) == "screens" else old


def coding_target(docs: Path | str, screen: str, key: str) -> Path:
    """Where the coding facts are written: `evidence/coding.json` in the new layout, else the old coding record.

    One rule for the path tool and `screen_record.py`. A screen with any file in the new layout (a
    `screens/<key>/` folder) writes its coding facts to the evidence folder even when an old coding
    record is still there: that record is an archive, read, never written. `artifact()` still finds it
    for a reader that wants it.
    """
    docs = Path(docs)
    if layout(docs, screen, key) == "screens":
        return docs / SCREENS / key / KINDS["coding-facts"][0]
    return docs / KINDS["coding-record"][1].format(screen=screen, key=key)


def ui_states(evidence: Path | None) -> Path | None:
    """The UI state record inside an evidence folder, the new name first."""
    if evidence is None:
        return None
    for name in UI_STATES:
        if (evidence / name).is_file():
            return evidence / name
    return evidence / UI_STATES[0] if evidence.name == "evidence" else evidence / UI_STATES[1]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Where a screen's artifacts live, in either layout.")
    ap.add_argument("--docs", "--docs-dir", dest="docs", required=True, help="the project's docs folder")
    ap.add_argument("--screen", required=True, help="the screen's registry name")
    ap.add_argument("--key", required=True, help="the screen's screen_key")
    ap.add_argument("--kind", choices=sorted(KINDS), help="one kind; every kind without it")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    docs = Path(args.docs)
    if not docs.is_dir():
        print(f"cannot run: {docs} is not a folder", file=sys.stderr)
        return 2
    kinds = [args.kind] if args.kind else list(KINDS)
    found = {k: artifact(docs, args.screen, args.key, k) for k in kinds}
    out = {"layout": layout(docs, args.screen, args.key),
           "paths": {k: (str(p) if p else None) for k, p in found.items()},
           "exists": {k: bool(p and p.exists()) for k, p in found.items()}}
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"layout: {out['layout']}")
        for k in kinds:
            mark = "exists" if out["exists"][k] else ("-" if out["paths"][k] is None else "to write")
            print(f"{k:20} {mark:9} {out['paths'][k] or '(none in this layout)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
