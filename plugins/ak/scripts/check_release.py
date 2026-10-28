#!/usr/bin/env python3
"""Check a release before it is tagged: one version everywhere, and the reference set still passes.

    python plugins/ak/scripts/check_release.py [--repo DIR] [--skip-reference REASON]

Two things a pull request's CI cannot settle, and a release must not go out without:

  one version     the version is written in eight places (the plugin manifests, the marketplace,
                  the package specification, CITATION.cff, the changelog's top entry, the investigate
                  skill's heading). A release once shipped with the skill heading turned back to the
                  previous version by a stray edit; nothing compared them.
  reference set   three tests calibrate the phase contract against the reference set, documents
                  written by people that the kit's checks were built from. They read customer
                  documents, which cannot be in a public repository, so on every pull request they
                  skip. Here they must run and pass: `AK_REFERENCE_SET` names the folder that holds
                  the reference phase documents, and a release with the variable unset stops.

`--skip-reference REASON` releases without the reference run, for a machine that does not hold the
set; the reason is printed, so the release notes can say the calibration was not run.

Exit status: 0 ready to tag, 1 a check failed (each is printed), 2 could not run.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
REFERENCE_TESTS = (
    "tests/test_phase_conformance.py::test_the_reference_set_passes_every_content_check",
    "tests/test_phase_conformance.py::test_the_reference_set_fails_apparatus_and_that_is_the_point",
    "tests/test_phase_conformance.py::test_the_gold_standard_allocates_nothing_off_scheme",
)


def versions(repo: Path) -> dict[str, str | None]:
    """Each place the release version is written, and the version found there."""
    def json_version(path: Path, *keys: str) -> str | None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        for key in keys:
            data = data[key] if isinstance(data, dict) and key in data else (
                data[int(key)] if isinstance(data, list) and key.isdigit() and int(key) < len(data) else None)
            if data is None:
                return None
        return data if isinstance(data, str) else None

    def first(path: Path, pattern: str) -> str | None:
        try:
            match = re.search(pattern, path.read_text(encoding="utf-8"), re.MULTILINE)
        except OSError:
            return None
        return match.group(1) if match else None

    marketplace = repo / ".claude-plugin" / "marketplace.json"
    found = {
        "plugins/ak/.claude-plugin/plugin.json": json_version(PACKAGE / ".claude-plugin" / "plugin.json", "version"),
        "plugins/ak/.codex-plugin/plugin.json": json_version(PACKAGE / ".codex-plugin" / "plugin.json", "version"),
        "plugins/ak/specifications/package.json": json_version(PACKAGE / "specifications" / "package.json", "version"),
        ".claude-plugin/marketplace.json (metadata)": json_version(marketplace, "metadata", "version"),
        "CITATION.cff": first(repo / "CITATION.cff", r"^version:\s*([0-9][^\s]*)"),
        "CHANGELOG.md (top entry)": first(repo / "CHANGELOG.md", r"^## \[([0-9][^\]]*)\]"),
        "plugins/ak/skills/investigate/SKILL.md (heading)":
            first(PACKAGE / "skills" / "investigate" / "SKILL.md", r"^# Access Modernization Kit V([0-9][^\s]*)"),
    }
    try:
        plugins = json.loads(marketplace.read_text(encoding="utf-8")).get("plugins") or []
    except (OSError, json.JSONDecodeError):
        plugins = []
    for entry in plugins:
        if isinstance(entry, dict) and entry.get("name") == "ak":
            found[".claude-plugin/marketplace.json (plugin ak)"] = entry.get("version")
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", default=str(PACKAGE.parents[1]), help="the kit repository root")
    ap.add_argument("--skip-reference", metavar="REASON",
                    help="release without the reference-set run, saying why")
    args = ap.parse_args(argv)
    repo = Path(args.repo).resolve()
    if not (repo / "CHANGELOG.md").is_file():
        print(f"cannot run: {repo} holds no CHANGELOG.md; pass --repo")
        return 2

    failed = False
    found = versions(repo)
    expected = found["plugins/ak/.claude-plugin/plugin.json"]
    print(f"version  {expected or 'unreadable'} (plugins/ak/.claude-plugin/plugin.json)")
    for place, value in found.items():
        if value != expected:
            print(f"  MISMATCH {place}: {value or 'not found'}")
            failed = True
    if not failed:
        print(f"  the same in all {len(found)} places")

    if args.skip_reference:
        print(f"reference set  NOT RUN: {args.skip_reference}")
    else:
        reference = os.environ.get("AK_REFERENCE_SET", "").strip()
        if not reference or not Path(reference).is_dir():
            print("reference set  cannot run: set AK_REFERENCE_SET to the folder holding the reference phase "
                  "documents, or pass --skip-reference with the reason")
            return 2
        proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", *REFERENCE_TESTS],
                              cwd=str(PACKAGE), capture_output=True, text=True, encoding="utf-8", errors="replace")
        summary = (proc.stdout.strip().splitlines() or [""])[-1]
        skipped = "skipped" in summary
        ok = proc.returncode == 0 and not skipped
        print(f"reference set  {'ok' if ok else 'FAILED'} {summary} ({reference})")
        if not ok:
            print((proc.stdout + proc.stderr).strip()[-2000:])
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
