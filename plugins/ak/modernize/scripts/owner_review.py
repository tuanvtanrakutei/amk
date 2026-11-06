#!/usr/bin/env python3
"""The owner's one page per screen, after Stage 5: written from the sources, answered in place (A137).

    python3 owner_review.py write --docs DIR --screen SCREEN [--ak DIR] [--repo DIR] [--legacy [STATE=]PNG ...] [--force]
    python3 owner_review.py read  --docs DIR --screen SCREEN --by NAME [--date YYYY-MM-DD]
    python3 owner_review.py check --docs DIR --screen SCREEN [--ak DIR] [--repo DIR]

The owner was asked six question sets while one screen was built. One of them, the UI sign-off, was
answered `accepted` without the sheet being opened. On a later screen, the owner took the default of
every question that had one. So the owner now decides once, after Stage 5, from one page that starts
with what the screen is for. Every other question became a default that a stage applied and recorded.

The page (`screens/<key>/owner-review.md`, or `Final_Acceptance/<screen>.md` for a screen still in the
stage-folder layout) holds only what other sources hold. It never restates them:

  0. What the screen does: the Phase 4 workflow sections that name the screen's inventory id, with the
     workflow's own diagram, steps and rules. The screen catalogue's purpose column is not read; it is
     often `_needs DOCUMENT_`.
  1. The recommendation `screen_record.py` computes.
  2. The decisions of the screen, from the decision register (`decisions/register.json`).
  3. The look: each state's picture beside the legacy one.
  4. The differences from the legacy: the register's entries of kind `difference`.
  5. The facts: the acceptance block `screen_record.py` writes (review, tests, G4, UI round).
  6. What the screen corrected in the extraction: its rows in `errata.json`.
  7. The owner's answers: one line per item, in a fenced block between `ak:answers` markers.

`write` keeps any answer already typed in the block. It refuses to overwrite a page whose final answer
has been read back, unless `--force`; a forced page is a new round, so its FINAL line is left blank and
the answer read back moves to the record's `rounds` list. `--legacy` pictures are copied into the
screen's assets folder and linked from there, as `check` links them. `owner-review.json` beside the page (the screen's `owner-answer`)
records the sha256 of the page as written, without its answer block.

`read` refuses when the page changed after it was written. The owner may have answered a different
page from the one the sources describe, which is the failure this script exists to prevent. Otherwise it
applies the answers:
  - a decision answered `accept` (or the older `ok`) is accepted, and one answered `change: <text>` is changed, through
    `adr.py answer`; an accepted decision of kind `difference` also sets `approvedDifference` on every
    parity case whose `proposedDifference` is that id (in the case files of the screen's evidence
    folder), and says that parity and G4 must be run again; a changed one leaves the cases as they
    are and says that the code must change;
  - an errata row answered `accept` or `reject` (the older `agree`, `disagree`) becomes `accepted` or `rejected`;
  - `FINAL: accept` or `FINAL: changes: <text>` goes into `owner-review.json`, with who and when.
A blank answer is left as it is, and a missing FINAL is exit 1.

`check` exits 1 when the page is missing, or when writing it again would change its body. The
acceptance block `screen_record.py --only accept --write` puts into the page is not part of the body.

Exit status: 0 done; 1 refused or stale; 2 an input that cannot be used.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import screen_paths as sp  # noqa: E402
import screen_record as sr  # noqa: E402

ANSWERS_OPEN = "<!-- ak:answers -->"
ANSWERS_CLOSE = "<!-- /ak:answers -->"
# The words an answer may use. `accept` is the one word; the older `ok` and `agree` still read.
YES = ("accept", "ok", "agree")
NO = ("reject", "disagree")
ANSWER_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_.-]*):[ \t]*(.*)$")
WF_HEAD = re.compile(r"^###\s+(WF-\d+)\s+[—-]+\s+(.*)$")
WAITING = {"default", "proposed"}


class Refused(Exception):
    pass


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def split_answers(text: str) -> tuple[str, str]:
    """(the page without its answer block, the block's inner text)."""
    if ANSWERS_OPEN not in text:
        return text, ""
    head, rest = text.split(ANSWERS_OPEN, 1)
    inner, _, tail = rest.partition(ANSWERS_CLOSE)
    return head + tail, inner


FACTS_BLOCK = re.compile(r"\n?^<!--\s*ak:facts\s+[A-Za-z0-9_-]+\s*-->$.*?^<!--\s*/ak:facts\s*-->\n?", re.M | re.S)


def without_facts(text: str) -> str:
    """The page without the blocks `screen_record.py --only accept --write` inserts after the read-back.

    Those blocks are written into the page from other sources; the page as `write` built it does not hold them."""
    return FACTS_BLOCK.sub("\n", text).rstrip("\n") + "\n"


def parse_answers(inner: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in inner.splitlines():
        m = ANSWER_RE.match(line.strip())
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


# ------------------------------------------------------------------ sources


def load_register(docs: Path, key: str) -> list[dict[str, Any]]:
    try:
        import adr  # noqa: PLC0415
    except ImportError:
        return []
    fn = getattr(adr, "register_for_screen", None)
    return list(fn(docs, key)) if fn else []


def load_errata(docs: Path, key: str) -> list[dict[str, Any]]:
    path = docs / "errata.json"
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data.get("errata", []) if isinstance(data, dict) else data
    return [r for r in rows if isinstance(r, dict) and key in (r.get("screens") or [r.get("screen")])
            and r.get("state") != "superseded"]  # the row that corrects it says what holds


def run_dir(docs: Path) -> Path | None:
    """The extraction folder: `AK_RUN_DIR` from the environment, else the project's config row."""
    import screen_decisions as sd  # noqa: PLC0415
    found = sd.run_dir_from_environment()
    if found is None:
        config = docs / "PROJECT_CONFIG.md"
        if config.is_file():
            m = re.search(r"^\|\s*`AK_RUN_DIR`\s*\|\s*`?([^|`]*)`?\s*\|", config.read_text(encoding="utf-8"), re.M)
            value = m.group(1).strip() if m else ""
            if value and not value.lower().startswith("n/a") and "{{" not in value:
                found = Path(value) if Path(value).is_absolute() else docs.resolve().parent / value
    return found if found is not None and found.is_dir() else None


def inventory_id(ak: Path | None, screen: str) -> str:
    """The screen's Phase 2 id (F-nnn), from the extraction's identifier register."""
    if ak is None or not ak.is_dir():
        return ""
    import workspace_inventory as wi  # noqa: PLC0415
    phase2 = wi.phase2_document(ak)
    if phase2 is None:
        return ""
    for ident, name, kind in wi.identifiers(ak, wi.app_id_of(phase2)):
        if name == screen and kind != "report":
            return ident
    return ""


def workflows(ak: Path | None, ident: str) -> list[str]:
    """The Phase 4 workflow sections that name the screen's id, as written there."""
    if ak is None or not ident:
        return []
    found = sorted((ak / "output").glob("*_Phase4_*.md"))
    if not found:
        return []
    lines = found[0].read_text(encoding="utf-8").splitlines()
    sections: list[list[str]] = []
    current: list[str] | None = None
    for line in lines:
        if WF_HEAD.match(line):
            current = [line]
            sections.append(current)
        elif line.startswith("### ") or line.startswith("## "):
            current = None
        elif current is not None:
            current.append(line)
    pattern = re.compile(r"(?<![\w-])" + re.escape(ident) + r"(?![\w-]|\d)")
    return ["\n".join(s).rstrip() for s in sections if any(pattern.search(x) for x in s[1:])]


# ------------------------------------------------------------------ page


def rel_link(target: Path, page: Path) -> str:
    try:
        return os.path.relpath(target, page.parent).replace(os.sep, "/")
    except ValueError:  # another drive: a relative link cannot reach it
        return target.resolve().as_uri()


LEGACY_MAP = "legacy-states.json"


def load_legacy_map(asset_dir: Path | None) -> dict[str, str]:
    """State name -> legacy screenshot file name, as `write --legacy STATE=PNG` recorded it."""
    path = asset_dir / LEGACY_MAP if asset_dir else None
    if path is None or not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def legacy_for(state: str, mapping: dict[str, str]) -> str | None:
    """The legacy file mapped to a state: the exact name, else a mapped name the state ends with."""
    if state in mapping:
        return mapping[state]
    return next((v for k, v in sorted(mapping.items()) if state.endswith("-" + k)), None)


def look_lines(docs: Path, key: str, evidence: Path | None, repo: Path, page: Path, assets: list[Path],
               mapping: dict[str, str] | None = None) -> list[str]:
    mapping = mapping or {}
    by_name = {a.name: a for a in assets}
    states_files: dict[str, str] = {}
    record = sp.ui_states(evidence)
    last: dict[str, Any] = {}
    if record is not None and record.is_file():
        rounds = json.loads(record.read_text(encoding="utf-8"))
        if isinstance(rounds, list) and rounds:
            last = rounds[-1]
            states_files = dict(last.get("files") or {})
    paired = {legacy_for(s, mapping) for s in states_files} - {None}
    out: list[str] = []
    loose = [a for a in assets if a.name not in paired]
    if loose:
        note = "Legacy screens, as they are today."
        if not paired:
            note += (" Nothing maps a legacy screenshot to a state: compare each state below with the legacy screen "
                     "it replaces, or map them with `write --legacy STATE=PNG`.")
        out += [note, ""]
        out += [f"- **Legacy, {a.stem}**: ![legacy]({rel_link(a, page)})" for a in loose]
    if record is None or not record.is_file():
        return out + ["", "not measured: no UI state record in the evidence folder"]
    if not last:
        return out + ["", "not measured: the UI state record holds no round"]
    shots = repo / str(last.get("shots", ""))
    out += ["", f"New screen, round {last.get('round', '-')}: {len(states_files)} states, pictures from the committed baselines.", ""]
    if not paired:
        for state, file in sorted(states_files.items()):
            out.append(f"- **{state}**: ![{state}]({rel_link(shots / file, page)})")
        return out
    out += ["| State | Legacy | New |", "|---|---|---|"]
    for state, file in sorted(states_files.items()):
        name = legacy_for(state, mapping)
        legacy = f"![legacy]({rel_link(by_name[name], page)})" if name in by_name else "-"
        out.append(f"| {state} | {legacy} | ![{state}]({rel_link(shots / file, page)}) |")
    return out


def decision_rows(entries: list[dict[str, Any]]) -> list[str]:
    if not entries:
        return ["None recorded in the decision register."]
    rows = [[e.get("id", ""), e.get("question", ""), e.get("answer", ""), e.get("state", ""),
             e.get("if_wrong") or "-", e.get("cost_to_change") or "-"] for e in entries]
    return sr.table(["Id", "Question", "Answer applied", "State", "If wrong", "Cost to change"], rows)


def build(docs: Path, screen: str, ak: Path | None, repo: Path | None, legacy: list[Path]) -> tuple[Path, str, list[str]]:
    """(the page path, the page body without answers, the answer ids in order)."""
    row = sr.registry_row(docs, screen)
    key = row["screen_key"]
    page = sp.artifact(docs, screen, key, "owner-review")
    evidence = sp.artifact(docs, screen, key, "evidence")
    repo = sr.repo_root(docs, repo)
    asset_dir = sp.artifact(docs, screen, key, "assets")
    assets = sorted(asset_dir.glob("*.png")) if asset_dir and asset_dir.is_dir() else []
    assets += [p for p in legacy if p not in assets]
    mapping = load_legacy_map(asset_dir)
    facts = sr.gather(argparse.Namespace(docs=docs, screen=screen, results=None, repo=repo, base=None, ak=ak), {"test", "accept"})
    value, why = sr.recommend(facts)
    register = load_register(docs, key)
    differences = [e for e in register if e.get("kind") == "difference"]
    errata = load_errata(docs, key)
    ident = inventory_id(ak, screen)
    flows = workflows(ak, ident)

    body = [f"# {screen}: owner review", "",
            "> Audience: person. Generated by owner_review.py from the sources named in each section; do not edit",
            "> it, except for your answers in section 7. Answer once, after reading sections 0 to 6.", "",
            "## 0. What the screen does", ""]
    if flows:
        body += [f"Phase 4 workflows that open this screen ({ident}):", ""]
        for flow in flows:
            body += ["#" + flow.split("\n", 1)[0], *flow.split("\n")[1:], ""]
    else:
        body += [f"Not stated: Phase 4 names no workflow for {ident or 'this screen'}. Say in section 7 what the screen is for, or accept the screen without it.", ""]
    body += ["## 1. Recommendation", "", f"**{value}**: {why}", "",
             "## 2. Decisions of this screen", "", "From `decisions/register.json`. A `default` was applied by a stage and waits for your answer.", "",
             *decision_rows(register), "",
             "## 3. The look", "", *look_lines(docs, key, evidence, repo, page, assets, mapping), "",
             "## 4. Differences from the legacy", ""]
    body += (["These are the rows of section 2 whose kind is `difference`; answer them there.", ""] + decision_rows(differences)
             if differences else ["None recorded."])
    acceptance = [l for l in sr.block_acceptance(facts) if not l.startswith("- **Recommendation**")]
    if "### Decisions you accept with the screen" in acceptance:  # section 2 lists them: do not print them again
        acceptance = acceptance[:acceptance.index("### Decisions you accept with the screen")]
        while acceptance and not acceptance[-1].strip():
            acceptance.pop()
    body += ["", "## 5. Facts", "", *acceptance, "", "## 6. What this screen corrected in the extraction", ""]
    if errata:
        body += sr.table(["Id", "Extraction id", "Believed", "Measured", "Evidence", "State"],
                         [[e.get("id", ""), e.get("extraction_id", ""), e.get("believed", ""), e.get("measured", ""),
                           ", ".join(e.get("evidence") or []), e.get("state", "")] for e in errata])
    else:
        body += ["None recorded."]
    ids = [e["id"] for e in register if e.get("state") in WAITING and e.get("id")]
    ids += [e["id"] for e in errata if e.get("state") == "proposed" and e.get("id")]
    body += ["", "## 7. Your answers", "",
             "Every line: `accept`, or `change: <what instead>`. A correction may also be `reject`.",
             "FINAL is the whole screen: `accept`, or `change: <the list>`. Leave a line blank to answer it later.", ""]
    return page, "\n".join(body) + "\n", ids + ["FINAL"]


def answers_block(ids: list[str], kept: dict[str, str]) -> str:
    lines = [f"{i}: {kept.get(i, '')}".rstrip() for i in ids]
    return ANSWERS_OPEN + "\n```text\n" + "\n".join(lines) + "\n```\n" + ANSWERS_CLOSE + "\n"


def answer_record(docs: Path, screen: str, key: str) -> Path:
    path = sp.artifact(docs, screen, key, "owner-answer")
    if path is None:  # the stage-folder layout has no answer file: keep it beside the page
        page = sp.artifact(docs, screen, key, "owner-review")
        path = page.with_suffix(".review.json")
    return path


def read_record(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def write_record(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


# ------------------------------------------------------------------ commands


def cmd_write(args: argparse.Namespace) -> int:
    docs = Path(args.docs)
    key = sr.registry_row(docs, args.screen)["screen_key"]
    record_path = answer_record(docs, args.screen, key)
    record = read_record(record_path)
    page = sp.artifact(docs, args.screen, key, "owner-review")
    if record.get("final") and not args.force:
        raise Refused(f"{page.name} has a final answer already read back ({record['final']}); --force to write it again")
    # The pictures are copied first and linked from the assets folder, the place `check` links them from too.
    linked: list[Path] = []
    dest_dir = sp.artifact(docs, args.screen, key, "assets")
    mapped: dict[str, str] = {}
    for item in args.legacy or []:
        state, sep, legacy = item.partition("=")
        if not (sep and state and legacy and not any(c in state for c in "/\\:.")):
            state, legacy = "", item   # a plain path: `STATE=PNG` maps the picture to a state of the new screen
        if dest_dir is None:  # the stage-folder layout has no assets folder: link the file where it is
            linked.append(Path(legacy))
            continue
        dest_dir.mkdir(parents=True, exist_ok=True)
        (dest_dir / Path(legacy).name).write_bytes(Path(legacy).read_bytes())
        if state:
            mapped[state] = Path(legacy).name
    if mapped and dest_dir is not None:
        mapping = load_legacy_map(dest_dir) | mapped
        (dest_dir / LEGACY_MAP).write_text(json.dumps(mapping, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    page, body, ids = build(docs, args.screen, args.ak, args.repo, linked)
    kept = parse_answers(split_answers(page.read_text(encoding="utf-8"))[1]) if page.is_file() else {}
    if record.get("final"):
        # A new round: the answer read back belongs to the page before it. Prefilled, the owner edits the word
        # and keeps the old text, which `read` refuses. The earlier round is kept in the record's history.
        kept.pop("FINAL", None)
        record.setdefault("rounds", []).append({k: record.pop(k) for k in ("final", "by", "date", "answered") if k in record})
    page.parent.mkdir(parents=True, exist_ok=True)
    with open(page, "w", encoding="utf-8", newline="\n") as f:
        f.write(body + answers_block(ids, kept))
    record.update({"page_sha256": sha(without_facts(split_answers(body + answers_block(ids, kept))[0])), "written": dt.date.today().isoformat(), "screen": args.screen})
    write_record(record_path, record)
    print(f"wrote {page}")
    return 0


def run_adr(docs: Path, ident: str, value: str, by: str, date: str) -> None:
    cmd = [sys.executable, str(HERE / "adr.py"), "answer", "--docs", str(docs), "--id", ident, "--by", by, "--date", date]
    if value.lower() in YES:
        cmd.append("--accept")
    elif value.lower().startswith("change:"):
        cmd += ["--change", value.split(":", 1)[1].strip()]
    else:
        raise Refused(f"{ident}: answer `accept` or `change: <text>`, not {value!r}")
    done = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if done.returncode != 0:
        raise Refused(f"{ident}: adr.py answer refused: {(done.stderr or done.stdout).strip()}")


def case_files(evidence: Path | None, ident: str) -> list[Path]:
    """The parity case files of the evidence folder with a case that proposes `ident`.

    A case file is a JSON object with a `cases` list and no `verdict`; the parity result, which has both and
    repeats `proposedDifference`, is not one."""
    found = []
    for path in sorted(evidence.rglob("*.json")) if evidence is not None and evidence.is_dir() else []:
        try:
            doc = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict) and "verdict" not in doc and isinstance(doc.get("cases"), list) and any(
                isinstance(c, dict) and c.get("proposedDifference") == ident for c in doc["cases"]):
            found.append(path)
    return found


def accept_difference(evidence: Path | None, ident: str, by: str, date: str) -> list[Path]:
    """Set `approvedDifference` on every case that proposes `ident`; the files changed."""
    changed = []
    for path in case_files(evidence, ident):
        text = path.read_text(encoding="utf-8-sig")
        doc = json.loads(text)
        for case in doc["cases"]:
            if isinstance(case, dict) and case.get("proposedDifference") == ident:
                case["approvedDifference"] = f"{ident}: accepted by {by}, {date}"
        indent = re.search(r"^( +)\S", text, re.M)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(doc, f, ensure_ascii=False, indent=len(indent.group(1)) if indent else 2)
            f.write("\n")
        changed.append(path)
    return changed


def restating_lines(docs: Path, ident: str) -> list[str]:
    """The notes that list every line of the screen folders naming a changed decision (`adr.py cites`).

    The parent edited one section of the contract for a changed decision, and the review found the same
    fact in three more; the list is what the change batch reads, all of it."""
    import adr  # noqa: PLC0415
    rows = adr.cites(docs, ident)
    if not rows:
        return [f"{ident}: changed; no line of the screen folders names it, so search the contract for the old answer"]
    out = [f"{ident}: changed; {len(rows)} line(s) name it, each to read and edit with the change:"]
    for path, n, line in rows:
        try:
            shown = path.relative_to(docs).as_posix()
        except ValueError:
            shown = str(path)
        out.append(f"  {shown}:{n}: {line[:160]}")
    return out


def cmd_read(args: argparse.Namespace) -> int:
    docs = Path(args.docs)
    key = sr.registry_row(docs, args.screen)["screen_key"]
    page = sp.artifact(docs, args.screen, key, "owner-review")
    if page is None or not page.is_file():
        raise Refused(f"no owner review page for {args.screen}; write it first")
    body, inner = split_answers(page.read_text(encoding="utf-8"))
    body = without_facts(body)
    record_path = answer_record(docs, args.screen, key)
    record = read_record(record_path)
    if record.get("page_sha256") != sha(body):
        raise Refused("the page changed after it was written: the answers may be to another page. Write it again and answer that")
    answers = {k: v for k, v in parse_answers(inner).items() if v}
    final = answers.pop("FINAL", "")
    if not final:
        raise Refused("FINAL is not answered")
    if final.lower().startswith("change:"):  # the word every other line uses
        final = "changes:" + final[len("change:"):]
    if not (final.lower() == "accept" or final.lower().startswith("changes:")):
        raise Refused(f"FINAL: `accept` or `change: <list>`, not {final!r}")
    date = args.date or dt.date.today().isoformat()
    errata_path = docs / "errata.json"
    errata = json.loads(errata_path.read_text(encoding="utf-8")) if errata_path.is_file() else None
    rows = (errata.get("errata", []) if isinstance(errata, dict) else errata) if errata is not None else []
    by_id = {r.get("id"): r for r in rows if isinstance(r, dict)}
    applied = []
    kinds = {e.get("id"): e.get("kind") for e in load_register(docs, key)}
    evidence = sp.artifact(docs, args.screen, key, "evidence")
    notes: list[str] = []
    for ident, value in answers.items():
        if ident in by_id:
            if value.lower() not in YES + NO:
                raise Refused(f"{ident}: answer `accept` or `reject`, not {value!r}")
            by_id[ident].update({"state": "accepted" if value.lower() in YES else "rejected", "decided_by": args.by, "date": date})
        else:
            run_adr(docs, ident, value, args.by, date)
            if kinds.get(ident) == "difference":
                if value.lower() in YES:
                    files = accept_difference(evidence, ident, args.by, date)
                    shown = ", ".join(str(p) for p in files) or "none (no case file proposes it)"
                    notes.append(f"{ident}: approvedDifference set in {shown}; run parity and G4 again")
                else:
                    notes.append(f"{ident}: answered change, the cases are left as they are; the code must change")
            if value.lower().startswith("change:"):
                notes += restating_lines(docs, ident)
        applied.append(ident)
    if errata is not None and any(i in by_id for i in applied):
        write_record(errata_path, errata)
    record.update({"final": final, "by": args.by, "date": date, "answered": sorted(applied)})
    write_record(record_path, record)
    print(f"read {len(applied)} answers and FINAL: {final}")
    for note in notes:
        print(note)
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    docs = Path(args.docs)
    page, body, _ids = build(docs, args.screen, args.ak, args.repo, [])
    if not page.is_file():
        print(f"missing: {page}")
        return 1
    current, _ = split_answers(page.read_text(encoding="utf-8"))
    if without_facts(current) != without_facts(split_answers(body + answers_block(_ids, {}))[0]):
        print(f"stale: {page} no longer matches its sources; write it again")
        return 1
    print(f"current: {page}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="The owner's one page per screen, after Stage 5.")
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("write", "read", "check"):
        p = sub.add_parser(name)
        p.add_argument("--docs", "--docs-dir", dest="docs", required=True)
        p.add_argument("--screen", required=True, help="the screen's registry name")
        if name != "read":
            p.add_argument("--ak", "--queue", dest="ak", type=Path, help="the extraction folder (default AK_RUN_DIR)")
            p.add_argument("--repo", type=Path, help="the project repository (default: found from --docs)")
        if name == "write":
            p.add_argument("--legacy", nargs="*", help="legacy screenshots to copy into the screen's assets; STATE=PNG also pairs the picture with that state of the new screen")
            p.add_argument("--force", action="store_true")
        if name == "read":
            p.add_argument("--by", required=True, help="the owner's name")
            p.add_argument("--date", help="YYYY-MM-DD, default today")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if getattr(args, "ak", None) is None and args.command != "read":
        args.ak = run_dir(Path(args.docs))
    try:
        return {"write": cmd_write, "read": cmd_read, "check": cmd_check}[args.command](args)
    except Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    except (sr.Problem, FileNotFoundError, json.JSONDecodeError, ValueError) as exc:
        print(f"cannot run: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
