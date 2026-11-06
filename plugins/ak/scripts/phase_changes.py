#!/usr/bin/env python3
"""Write the change digest: what the phase documents say now that they did not when a person last accepted them.

    $ak changes --app-root P             write {APP}_Changes.md beside the phase documents
    $ak changes --app-root P --accept    record the current EN phase documents as the accepted state
    $ak changes --app-root P --dry-run   print the page, write nothing

Agents keep the phase documents current; a person reviews this page, not the documents. The accepted
state is a copy of each EN phase document under `.ak/review-baseline/`; `--accept` replaces it and is
what a person runs after reading the page. Without an accepted state the page says so and compares nothing.
Only the EN documents are compared: VI and JA mirror them (`translation_parity` checks that).

It will not overwrite a `_Changes.md` it did not write. Exit 0 when the page is written or current, 2 when the
command cannot run.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
for _path in (PACKAGE / "contracts", PACKAGE / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import phase_changes as pc  # noqa: E402
import workspace as workspace_contract  # noqa: E402

PHASE_EN = re.compile(r"^(?P<app>.+)_Phase[1-5]_.+_EN\.md$")
GENERATED = "<!-- generated-by: ak changes -->"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--app-root", required=True, type=Path)
    parser.add_argument("--accept", action="store_true", help="Record the current phase documents as the accepted state.")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    space = workspace_contract.Workspace(args.app_root)
    output = space.output_dir()
    documents = sorted(p for p in output.glob("*_Phase[1-5]_*_EN.md") if PHASE_EN.match(p.name))
    if not documents:
        print(f"no EN phase documents under {output}", file=sys.stderr)
        return 2
    app = PHASE_EN.match(documents[0].name).group("app")  # type: ignore[union-attr]
    baseline = Path(args.app_root) / ".ak" / "review-baseline"
    page = output / f"{app}_Changes.md"

    if args.accept:
        if not args.dry_run:
            baseline.mkdir(parents=True, exist_ok=True)
            for doc in documents:
                shutil.copyfile(doc, baseline / doc.name)
        print(f"{'would record' if args.dry_run else 'recorded'} {len(documents)} phase document(s) as the accepted state")

    has_baseline = baseline.is_dir() and any(baseline.glob("*_EN.md"))
    per_document = {}
    if has_baseline:
        for doc in documents:
            old = baseline / doc.name
            per_document[doc.name] = pc.compare(read(old), read(doc)) if old.is_file() else pc.compare("", read(doc))
    text = pc.render(app, per_document, baseline=has_baseline)

    if page.exists() and not read(page).startswith(GENERATED):
        print(f"{page.name} exists and this command did not write it; move it aside", file=sys.stderr)
        return 2
    total = sum(len(v) for v in per_document.values())
    print(f"{total} change(s) since the accepted state" if has_baseline else "no accepted state yet: nothing to compare")
    if args.dry_run:
        print(text)
        return 0
    if not (page.is_file() and read(page) == text):
        page.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {page}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
