#!/usr/bin/env python3
"""Print, in one call, what a stage agent of the modernize pipeline needs resolved.

A stage agent spends tool calls finding its context, and three things go wrong without help:
its shell does not set `CLAUDE_PLUGIN_ROOT`, so every `${CLAUDE_PLUGIN_ROOT}/...` command in its
card fails as written; it skims `PROJECT_CONFIG.md` instead of reading the keys its stage uses;
and a free-text pre-flight brief once covered only one evidence tier. This script prints, in this
order:

  1. the plugin root, as an absolute path, to use wherever a card says `${CLAUDE_PLUGIN_ROOT}`;
  2. the screen's row of `Screens_Registry.md`;
  3. every `{{KEY}}` the stage's card files use, with its value from `PROJECT_CONFIG.md`
     (`MISSING` when the config declares no such row, `UNFILLED` when it is empty or still the
     placeholder; either stops the stage);
  4. the evidence tier of the extraction folder, decided as pre-flight step 5 of
     `MASTER_WORKFLOW.md` decides it, with the command that checks it.

It never writes a file, never runs a command (it prints them), and never decides whether a stage
may go on: it resolves, the stage's card and the parent judge. The tier is always printed, not only
for the parent card, so a stage agent that is handed the brief sees the same evidence line.

Console output is UTF-8: stdout and stderr are reconfigured, so a registry cell or a config value
in Japanese is printed as it is. (The sibling `validate_docs.py` keeps its console ASCII and writes
text to a file; this script writes no file, so the console is the only place the values can go.)

Exit status: 0 printed; 2 unusable input (no `PROJECT_CONFIG.md`, no registry, screen not found,
unknown card).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_decisions as sd  # noqa: E402  (a sibling script: one resolver for the extraction folder)
import screen_record as sr  # noqa: E402  (a sibling script: the registry's table reader)
import validate_docs as vd  # noqa: E402  (a sibling script: config rows and the illustration tokens)

SCRIPTS = Path(__file__).resolve().parent
MODERNIZE = SCRIPTS.parent
PLUGIN_ROOT = MODERNIZE.parent
CARDS = MODERNIZE / "cards"
KEY_RE = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")
REGISTRY_FIELDS = ("screen", "screen_key", "url_segment", "module", "module_prefix", "fe_route",
                   "status_be", "status_fe")
GATE_PHASES = ("phase2", "phase4", "phase5")


class Unusable(Exception):
    """An input the brief cannot be built from. The message says which."""


def card_names() -> list[str]:
    try:
        data = json.loads((CARDS / "cards.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise Unusable(f"cannot read {CARDS / 'cards.json'}: {err}")
    return list(data.get("cards", {}))


def card_files(card: str) -> list[Path]:
    """`<card>.md` and its parts `<card>.2.md`, `<card>.3.md`, ... in part order."""
    parts = []
    for path in CARDS.glob(f"{card}.*md"):
        m = re.fullmatch(re.escape(card) + r"(?:\.(\d+))?\.md", path.name)
        if m:
            parts.append((int(m.group(1) or 1), path))
    return [p for _, p in sorted(parts)]


def card_keys(card: str) -> list[str]:
    keys: set[str] = set()
    for path in card_files(card):
        for key in KEY_RE.findall(path.read_text(encoding="utf-8", errors="replace")):
            if key not in vd.DOC_EXAMPLE_TOKENS and not vd.ROW_TOKEN_RE.match(key):
                keys.add(key)
    return sorted(keys)


def registry(docs: Path, screen: str) -> dict[str, str]:
    path = docs / "Screens_Registry.md"
    if not path.is_file():
        raise Unusable(f"{path} does not exist")
    rows: list[dict[str, str]] = []
    for _, header, data in sr.find_tables(sr.read_text(path).split("\n")):
        if {"screen", "screen_key", "status_be", "status_fe"} <= set(header):
            rows += [{k: sr.plain(v) for k, v in sr.row_dict(header, r).items()} for r in data]
    if not rows:
        raise Unusable(f"{path.name} has no table with screen, screen_key, status_be and status_fe columns")
    wanted = sr.norm(screen)
    mine = [r for r in rows if wanted in (sr.norm(r["screen"]), sr.norm(r["screen_key"]))]
    if not mine:
        raise Unusable(f"{path.name} has no row for `{screen}` (matched against screen and screen_key)")
    if len(mine) > 1:
        raise Unusable(f"{path.name} has more than one row for `{screen}`")
    return {f: mine[0].get(f, "") for f in REGISTRY_FIELDS}


def config(docs: Path, keys: list[str]) -> tuple[dict[str, str], str]:
    path = docs / "PROJECT_CONFIG.md"
    if not path.is_file():
        raise Unusable(f"{path} does not exist")
    text = vd.read(str(path))
    declared, unfilled = vd.parse_config_keys(text), vd.unfilled_config_keys(text)
    out = {}
    for key in keys:
        if key not in declared:
            out[key] = "MISSING"
        elif key in unfilled:
            out[key] = "UNFILLED"
        else:
            out[key] = vd.config_value(text, key)
    return out, text


def evidence(run_value: str, plugin_root: Path) -> dict:
    ak = str(plugin_root / "scripts" / "ak.py")
    if not run_value or run_value.lower().startswith("n/a"):
        return {"tier": "none", "run_dir": None, "note": "AK_RUN_DIR is n/a: no extraction to read"}
    run = sd.resolve_run_dir(run_value)
    if run is None or not run.is_dir():
        return {"tier": "none", "run_dir": str(run), "note": "the extraction folder does not exist"}
    base: dict = {"run_dir": str(run)}
    state, lock, manifest = run / "run-state.json", run / "extraction.lock.json", run / "manifest.yaml"
    if state.is_file():
        try:
            gates = (json.loads(state.read_text(encoding="utf-8-sig")).get("phase_gates") or {})
        except (OSError, ValueError):
            gates = {}
        return {**base, "tier": "phase_gates", "phase_gates": {p: gates.get(p, "absent") for p in GATE_PHASES}}
    if lock.is_file():
        try:
            data = json.loads(lock.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            data = {}
        workspace = data.get("workspace") or "<workspace>"
        check = (f'python "{plugin_root / "modernize" / "scripts" / "sync_extraction.py"}" --workspace "{workspace}" '
                 f'--repo "{run.parent}" --to "{run.name}" --check')
        return {**base, "tier": "lock", "phases": data.get("phases") or {}, "check_command": check}
    if manifest.is_file() and (run / "output").is_dir():
        return {**base, "tier": "conformance",
                "command": f'python "{ak}" conformance --outputs {run / "output"}'}
    return {**base, "tier": "none", "note": "no run-state.json, extraction.lock.json or manifest.yaml beside output/"}


def build(args: argparse.Namespace) -> dict:
    if args.stage not in card_names():
        raise Unusable(f"unknown card `{args.stage}`; the cards are: {', '.join(card_names())}")
    docs = Path(args.docs)
    if not docs.is_dir():
        raise Unusable(f"{docs} is not a folder")
    row = registry(docs, args.screen)
    values, _ = config(docs, card_keys(args.stage) + ["AK_RUN_DIR"])
    run_value = args.ak or os.environ.get("AK_RUN_DIR", "").strip() or values.get("AK_RUN_DIR", "")
    if run_value in ("MISSING", "UNFILLED"):
        run_value = ""
    shown = {k: v for k, v in values.items() if k in card_keys(args.stage)}
    return {
        "plugin_root": str(PLUGIN_ROOT),
        "stage": args.stage,
        "registry": row,
        "config": shown,
        "stopped_by": sorted(k for k, v in shown.items() if v in ("MISSING", "UNFILLED")),
        "evidence": evidence(run_value, PLUGIN_ROOT),
    }


def render(brief: dict) -> str:
    out = ["# Plugin root", brief["plugin_root"],
           "Use this path wherever a card says ${CLAUDE_PLUGIN_ROOT}.", "",
           "# Registry row"]
    out += [f"{k} = {v}" for k, v in brief["registry"].items()]
    out += ["", f"# Config for stage {brief['stage']}"]
    out += [f"{k} = {v}" for k, v in brief["config"].items()] or ["(the card uses no config key)"]
    out.append("A MISSING or UNFILLED key stops the stage." +
               (f" Stopped now by: {', '.join(brief['stopped_by'])}." if brief["stopped_by"] else ""))
    ev = brief["evidence"]
    out += ["", "# Evidence tier", f"tier = {ev['tier']}"]
    if ev.get("run_dir"):
        out.append(f"run dir = {ev['run_dir']}")
    for phase, status in (ev.get("phase_gates") or {}).items():
        out.append(f"{phase} = {status}")
    if "phases" in ev:
        out.append("phases = " + ", ".join(f"{k}: {v}" for k, v in ev["phases"].items()))
    for label, name in (("check", "check_command"), ("command", "command")):
        if ev.get(name):
            out.append(f"{label}: {ev[name]}")
    if ev.get("note"):
        out.append(ev["note"])
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Print what a modernize stage agent needs resolved, in one call.")
    ap.add_argument("--docs", required=True, help="the project's docs folder (PROJECT_CONFIG.md, Screens_Registry.md)")
    ap.add_argument("--screen", required=True, help="the screen name or its screen_key")
    ap.add_argument("--stage", required=True, help="a card name from modernize/cards/cards.json")
    ap.add_argument("--ak", help="the extraction folder (default: AK_RUN_DIR from the environment, then the config)")
    ap.add_argument("--json", action="store_true", help="print the brief as one JSON object")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        brief = build(args)
    except Unusable as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(brief, ensure_ascii=False, indent=1) + "\n" if args.json else render(brief))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
