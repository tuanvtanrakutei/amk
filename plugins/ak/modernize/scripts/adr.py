#!/usr/bin/env python3
"""Architecture decision records: one Markdown file per decision, in `<docs>/decisions/` (A126).

    python3 adr.py new    --docs DIR --title "..." [--from-item ID --ak DIR] [--screens A,B] [--evidence X,Y]
    python3 adr.py decide --docs DIR --adr ADR-NNN --status accepted|rejected|superseded --by NAME
                          [--date YYYY-MM-DD] [--note TEXT] [--by-adr ADR-MMM]
    python3 adr.py record --docs DIR --id D-... --question ... --answer ... --kind default|difference|deviation|design
                          --screens KEY,KEY|all [--evidence X,Y] [--rests-on X,Y] [--if-wrong T] [--cost T]
                          [--adr ADR-NNN] [--state default|proposed]
    python3 adr.py answer --docs DIR --id D-... --by NAME [--date YYYY-MM-DD] (--accept | --change TEXT) [--note TEXT]
    python3 adr.py supersede --docs DIR --id D-... --by-id D-... --by NAME [--date YYYY-MM-DD] [--note TEXT]
    python3 adr.py cites  --docs DIR --id D-... [--screens KEY,KEY]
    python3 adr.py index  --docs DIR [--check]
    python3 adr.py check  --docs DIR [--ak DIR] [--json]

An architecture decision was spread over phase prose, `Decisions.md`, the question list, the
decision queue and `ARCHITECTURE.md`, and the owner had to open each to decide. One ADR holds
the question, the options with their consequences, a recommendation and, once the owner has
answered, the answer. `review_queue.py` lists every `proposed` ADR on the owner's page.

The file is authored and committed; the header is the only part a program reads:

    # ADR-007: <title>
    - **Status**: proposed | accepted | rejected | superseded by ADR-MMM
    - **Decided by**:   a person's name; empty while proposed
    - **Date**:         YYYY-MM-DD of the decision; empty while proposed
    - **Screens**:      registry screen names, comma separated, or `all`
    - **Evidence**:     evidence / identifier ids, comma separated
    - **Blocks**:       screens or stages that wait on it, or `none`

  new     writes the next free number (highest + 1), always `proposed`. `--from-item ID --ak DIR`
          pre-fills Context, Options, Recommendation, Evidence, Screens and Blocks from that item of
          `*_DecisionQueue.json` (else the entry of `*_Identifiers.json`) under `--ak`; a field the
          source does not hold keeps the template's prompt. It never sets Decided by, Date or Decision.
          Prints the path.
  decide  only for a `proposed` ADR: sets Status, Decided by and Date (default today). `--note` is
          written under `## Decision`: the owner's words, quoted by whoever records them. This script
          never makes up the decision text. `--status superseded` needs `--by-adr`, the newer ADR,
          which must exist.
  record  adds an entry to `decisions/register.json` (below), state `default` unless `--state proposed`.
          Refuses (exit 1) an id already there. It never sets `decided_by`, `date` or `note`.
  answer  only for an entry in state `default` or `proposed`: `--accept` makes it `accepted`; `--change TEXT`
          makes it `changed`, TEXT becomes `answer` and the old answer is kept in `note` after `--note`.
          Sets `decided_by` and `date`. It records what the owner said; it never invents it.
  supersede  an entry a later one replaces (any state but superseded): state `superseded`, `superseded_by`
          the later id (which must be recorded and must not be superseded itself), who and when; the
          old state goes into `note`. `register_for_screen` leaves superseded entries out, so the owner
          page shows only the entry that holds.
  cites   prints `file:line: text` for every line of `screens/<key>/` (the entry's own screens, or
          `--screens`) that names the id as a whole token, the evidence folder and the generated owner
          page excepted. Run it for a
          decision answered `change:`: every line it prints restates the old answer and is read again.
  index   writes `decisions/README.md` (generated, `Audience: person`): the ADR table, then the register
          grouped by state, waiting entries (proposed, default) first. `--check` writes nothing and exits 1
          when the file is missing or stale.
  check   header fields present and in vocabulary; accepted, rejected and superseded name who and
          when; a proposed one does not; superseded names an existing ADR; numbers unique and equal
          to the file name; the five sections present; Screens are registry values or `all`; with
          `--ak`, every Evidence id resolves in the registers there. Also the register: every field present
          and in vocabulary, ids unique, accepted/changed name who and when and default/proposed do not,
          `adr` names an existing file, `screens` are `screen_key` values of the registry or `all`.

The register, `decisions/register.json`, holds every decision of the modernization, large or small, beside
the ADRs (an ADR is the long form of one entry, linked by `adr`). `{"version": 1, "decisions": [...]}`, each:
id, question, answer, state (default | proposed | accepted | changed | superseded), kind (default: a stage applied it
and goes on; difference: an accepted difference from the legacy, evidence is the parity case file;
deviation: a change from the screen's contract; design: anything else), screens (keys or `all`), evidence,
rests_on (extraction decision or errata ids, never their text), adr, decided_by, date, note, if_wrong,
cost_to_change, and `superseded_by` on a superseded entry only. Other scripts read it with `load_register(docs)` and `register_for_screen(docs, key)`.

Exit status: 0 done / clean, 1 findings (check) or a stale index (index --check) or a refused
change (decide), 2 when an input cannot be used.

Stdlib only. Files are written with LF.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_decisions as sd  # noqa: E402  (a sibling script: one resolver for the extraction folder)

FOLDER = "decisions"
INDEX = "README.md"
GENERATED = "<!-- generated-by: ak adr index -->"
TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "ADR_TEMPLATE.md"
FILE = re.compile(r"^ADR-([0-9]{3,})-(.+)\.md$")
ADR_ID = re.compile(r"^ADR-[0-9]{3,}$")
TITLE = re.compile(r"^#\s+ADR-([0-9]{3,})\s*:\s*(.*)$", re.M)
FIELDS = ("Status", "Decided by", "Date", "Screens", "Evidence", "Blocks")
STATUSES = ("proposed", "accepted", "rejected", "superseded")
SECTIONS = ("Context", "Options", "Recommendation", "Decision", "Consequences")
DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
QUEUE_GLOB, IDENT_GLOB, EVIDENCE_GLOB = "*_DecisionQueue.json", "*_Identifiers.json", "*_Evidence.json"

PROMPT_CONTEXT = "<why this decision is needed now, and what waits on it>"
PROMPT_OPTION = "<option> — consequence"
PROMPT_RECOMMENDATION = "<one option, why, and what changes if it is wrong>"


class CannotRun(Exception):
    """An input that cannot be used. The message says which."""


# --- reading ----------------------------------------------------------------------

def norm(text: Any) -> str:
    return " ".join(unicodedata.normalize("NFC", str(text if text is not None else "")).split())


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def split_list(value: str) -> list[str]:
    return [norm(p) for p in re.split(r"[,;]", value) if norm(p)]


def is_prompt(line: str) -> bool:
    """A line of the template that nobody has filled in."""
    text = line.strip()
    return bool(re.fullmatch(r"<[^<>]*>", text) or re.fullmatch(r"[0-9]+\.\s*<option>.*", text))


@dataclass
class Adr:
    path: Path
    number: int
    file_number: int
    title: str
    fields: dict[str, str]
    sections: dict[str, str]
    problems: list[str] = field(default_factory=list)

    @property
    def ident(self) -> str:
        return f"ADR-{self.file_number:03d}"

    @property
    def status_word(self) -> str:
        return self.fields.get("Status", "").split(" by ")[0].strip().casefold()

    @property
    def superseded_by(self) -> str:
        match = re.search(r"\bby\s+(ADR-[0-9]{3,})\b", self.fields.get("Status", ""), re.I)
        return match.group(1).upper() if match else ""

    def list_of(self, name: str) -> list[str]:
        return split_list(self.fields.get(name, ""))

    def options(self) -> list[str]:
        """The filled-in option lines, numbering removed."""
        found = []
        for line in self.sections.get("Options", "").split("\n"):
            match = re.match(r"^\s*(?:[0-9]+[.)]|[-*])\s+(.*)$", line)
            if match and not is_prompt(line) and norm(match.group(1)):
                found.append(norm(match.group(1)))
        return found

    def recommendation(self) -> tuple[str, str]:
        """(recommendation text, the `If wrong:` line, when there is one); prompts are left out."""
        text, wrong = [], ""
        for line in self.sections.get("Recommendation", "").split("\n"):
            if is_prompt(line):
                continue
            match = re.match(r"^\s*If wrong\s*:\s*(.*)$", line, re.I)
            if match:
                wrong = norm(match.group(1))
            elif line.strip():
                text.append(line.strip())
        return norm(" ".join(text)), wrong

    def context(self) -> str:
        return norm(" ".join(line for line in self.sections.get("Context", "").split("\n")
                             if line.strip() and not is_prompt(line)))


def parse(path: Path) -> Adr:
    text = read_text(path)
    name = FILE.match(path.name)
    file_number = int(name.group(1)) if name else 0
    heading = TITLE.search(text)
    fields: dict[str, str] = {}
    for key in FIELDS:
        match = re.search(r"^-\s+\*\*%s\*\*\s*:[ \t]*(.*)$" % re.escape(key), text, re.M)
        if match:
            fields[key] = norm(match.group(1))
    sections: dict[str, str] = {}
    parts = re.split(r"^##\s+(.*?)\s*$", text, flags=re.M)
    for i in range(1, len(parts) - 1, 2):
        sections.setdefault(parts[i].strip(), parts[i + 1].strip("\n"))
    return Adr(path, int(heading.group(1)) if heading else 0, file_number,
               norm(heading.group(2)) if heading else "", fields, sections)


def decisions_dir(docs: Path) -> Path:
    return docs / FOLDER


def load_adrs(docs: Path) -> list[Adr]:
    """Every `ADR-NNN-*.md` in `<docs>/decisions/`, by number. A missing folder is no ADRs."""
    where = decisions_dir(docs)
    if not where.is_dir():
        return []
    found = [parse(p) for p in where.iterdir() if p.is_file() and FILE.match(p.name)]
    return sorted(found, key=lambda a: (a.file_number, a.path.name))


def registry_screens(docs: Path, header: str = "screen") -> set[str] | None:
    """Values of the `header` column (`screen`, or `screen_key`) of `Screens_Registry.md` Active Screens.
    None when there is no registry (or, for `screen_key`, no such column)."""
    path = docs / "Screens_Registry.md"
    if not path.is_file():
        return None
    names: set[str] = set()
    inside, column, found = False, None, False
    for line in read_text(path).split("\n"):
        mark = re.match(r"^#{1,6}\s+(.*)$", line)
        if mark:
            inside, column = bool(re.match(r"Active Screens\b", mark.group(1), re.I)), None
            continue
        if not inside:
            continue
        if not line.startswith("|"):
            column = None  # a table ends at its first line that is not a row, as screen_record.find_tables reads it
            continue
        cells = [norm(c).replace("`", "") for c in line.strip().strip("|").split("|")]
        if column is None:
            column = next((i for i, c in enumerate(cells) if c.casefold() == header), None)
            found = found or column is not None  # a later heading resets `column`, but not what was found
        elif column < len(cells) and cells[column] and not set(cells[column]) <= set("-: ") \
                and "{{" not in cells[column]:
            names.add(cells[column])
    return names if (found or header == "screen") else None


# --- the register side (--ak) ---------------------------------------------------------

def find_register(ak: Path, pattern: str) -> Path | None:
    if ak.is_file():
        return ak if ak.match(pattern) else None
    for where in (ak, *sorted(p for p in ak.glob("*") if p.is_dir()), ak / "output" / "registers"):
        found = sorted(where.glob(pattern)) if where.is_dir() else []
        if found:
            return found[0]
    return None


def read_json(path: Path) -> Any:
    try:
        return json.loads(read_text(path))
    except (OSError, json.JSONDecodeError) as error:
        raise CannotRun(f"{path} cannot be read: {error}") from error


def collect_ids(node: Any, into: set[str]) -> None:
    if isinstance(node, dict):
        if isinstance(node.get("id"), str):
            into.add(node["id"])
        for value in node.values():
            collect_ids(value, into)
    elif isinstance(node, list):
        for value in node:
            collect_ids(value, into)


def known_ids(ak: Path) -> set[str]:
    """Every id the identifier and evidence registers under `ak` hold."""
    found: set[str] = set()
    sources = [find_register(ak, g) for g in (IDENT_GLOB, EVIDENCE_GLOB, QUEUE_GLOB)]
    sources = [s for s in sources if s is not None]
    if not sources:
        raise CannotRun(f"--ak {ak} holds no identifier, evidence or decision-queue register")
    for path in sources:
        collect_ids(read_json(path), found)
    return found


# --- new ---------------------------------------------------------------------------

def slugify(title: str, number: int) -> str:
    folded = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")[:50].strip("-")
    return slug or f"{number:03d}"


def next_number(docs: Path) -> int:
    return max([a.file_number for a in load_adrs(docs)] + [0]) + 1


def from_item(ak: Path, wanted: str, registry: set[str] | None) -> dict[str, Any]:
    """What the decision queue (else the identifier register) holds about `wanted`."""
    queue, idents = find_register(ak, QUEUE_GLOB), find_register(ak, IDENT_GLOB)
    item: dict[str, Any] | None = None
    if queue is not None:
        data = read_json(queue)
        item = next((i for i in (data.get("items") if isinstance(data, dict) else None) or []
                     if isinstance(i, dict) and str(i.get("id")) == wanted), None)
    entry = None
    titles: dict[str, str] = {}
    if idents is not None:
        data = read_json(idents)
        titles = {str(e.get("id")): norm(e.get("title")) for e in (data.get("entries") if isinstance(data, dict)
                  else None) or [] if isinstance(e, dict) and str(e.get("id") or "").startswith("F-")}
        entry = next((e for e in (data.get("entries") if isinstance(data, dict) else None) or []
                      if isinstance(e, dict) and str(e.get("id")) == wanted), None)
    if item is None and entry is None:
        raise CannotRun(f"{wanted} is in neither the decision queue nor the identifier register under {ak}")
    source = item or entry or {}
    needs = (entry or {}).get("needs") if isinstance((entry or {}).get("needs"), dict) else {}
    title = norm(source.get("title"))
    kind = norm(source.get("kind") or needs.get("kind"))
    party = norm(source.get("party") or needs.get("party"))

    screens: list[str] = []
    blocks: list[str] = []
    refs = source.get("blocks") if item is not None else needs.get("blocks")
    for ref in refs or []:
        if isinstance(ref, dict):
            if "object" in ref:
                blocks.append(f"object:{norm(ref['object'])}")
                continue
            ident, label = norm(ref.get("id")), norm(ref.get("title"))
            if ident.startswith("F-"):
                blocks.append(label or ident)
                if label and (registry is None or label in registry):
                    screens.append(label)
            elif ident:
                blocks.append(ident)
        elif norm(ref):
            ident = norm(ref)
            label = titles.get(ident, "")
            blocks.append(label or ident)
            if label and (registry is None or label in registry):
                screens.append(label)

    default = source.get("default") if item is not None else needs.get("default")
    evidence = [wanted] + [norm(e) for e in source.get("evidence_ids") or []]
    recommendation, wrong = "", ""
    if isinstance(default, dict) and default.get("mitigation"):
        recommendation = "Proceed on the Mitigation the risk already carries."
    elif isinstance(default, dict) and default.get("id"):
        recommendation = f"Proceed on {norm(default['id'])}" + (f" ({norm(default.get('title'))})"
                                                                if norm(default.get("title")) else "")
        recommendation += ", as the pipeline already does."
        evidence.append(norm(default["id"]))
        wrong = norm(default.get("if_wrong"))
    elif isinstance(default, str) and norm(default) == "mitigation":
        recommendation = "Proceed on the Mitigation the risk already carries."
    elif isinstance(default, str) and norm(default):
        recommendation = f"Proceed on {norm(default)}, as the pipeline already does."
        evidence.append(norm(default))

    context = [f"{wanted}: {title}." if title else f"{wanted}."]
    if kind or party:
        context.append("Kind " + (kind or "not stated") + (f"; who can answer: {party}." if party else "."))
    if blocks:
        context.append("Waiting on it: " + ", ".join(blocks) + ".")
    options = source.get("options") if item is not None else needs.get("options")
    return {"context": " ".join(context),
            "options": [norm(o) for o in options if norm(o)] if isinstance(options, list) else [],
            "recommendation": recommendation, "if_wrong": wrong,
            "evidence": list(dict.fromkeys(evidence)), "screens": list(dict.fromkeys(screens)),
            "blocks": list(dict.fromkeys(blocks)), "title": title}


def cmd_new(args: argparse.Namespace) -> int:
    docs = args.docs
    if not docs.is_dir():
        raise CannotRun(f"--docs {docs} is not a directory")
    if not norm(args.title):
        raise CannotRun("--title is empty")
    if not TEMPLATE.is_file():
        raise CannotRun(f"the template {TEMPLATE} is missing")
    if args.from_item and args.ak is None:
        raise CannotRun("--from-item needs --ak, the workspace or registers folder to read it from")
    filled = {"context": PROMPT_CONTEXT, "options": [], "recommendation": PROMPT_RECOMMENDATION, "if_wrong": "",
              "evidence": [], "screens": [], "blocks": []}
    if args.from_item:
        pulled = from_item(args.ak, args.from_item, registry_screens(docs))
        for key, value in pulled.items():
            if value and key != "title":
                filled[key] = value
    screens = split_list(args.screens) if args.screens else filled["screens"]
    evidence = split_list(args.evidence) if args.evidence else filled["evidence"]
    number = next_number(docs)
    options = filled["options"]
    options_text = "\n".join(f"{i}. {o} — " for i, o in enumerate(options, 1)) if options else \
        f"1. {PROMPT_OPTION}\n2. {PROMPT_OPTION}"
    recommendation = filled["recommendation"] + (f"\nIf wrong: {filled['if_wrong']}" if filled["if_wrong"] else "")
    text = read_text(TEMPLATE)
    for key, value in (("{{NUMBER}}", f"{number:03d}"), ("{{TITLE}}", norm(args.title)),
                       ("{{SCREENS}}", ", ".join(screens)), ("{{EVIDENCE}}", ", ".join(evidence)),
                       ("{{BLOCKS}}", ", ".join(filled["blocks"])), ("{{CONTEXT}}", filled["context"]),
                       ("{{OPTIONS}}", options_text), ("{{RECOMMENDATION}}", recommendation)):
        text = text.replace(key, value)
    text = re.sub(r"(?m)^(- \*\*[^*]+\*\*:)[ \t]+$", r"\1", text)
    path = decisions_dir(docs) / f"ADR-{number:03d}-{slugify(args.title, number)}.md"
    write_text(path, text)
    print(path)
    return 0


# --- decide ------------------------------------------------------------------------

def find_adr(docs: Path, ident: str) -> Adr:
    if not ADR_ID.match(ident):
        raise CannotRun(f"--adr wants ADR-NNN, got {ident!r}")
    number = int(ident[4:])
    found = [a for a in load_adrs(docs) if a.file_number == number]
    if not found:
        raise CannotRun(f"{ident} does not exist in {decisions_dir(docs)}")
    return found[0]


def set_field(text: str, key: str, value: str) -> str:
    pattern = re.compile(r"^(-\s+\*\*%s\*\*\s*:)[ \t]*.*$" % re.escape(key), re.M)
    if not pattern.search(text):
        raise CannotRun(f"the ADR has no `{key}` line")
    return pattern.sub(lambda m: f"{m.group(1)} {value}".rstrip(), text, count=1)


def set_decision(text: str, note: str) -> str:
    match = re.search(r"^##\s+Decision\s*$", text, re.M)
    if not match:
        raise CannotRun("the ADR has no `## Decision` section")
    rest = text[match.end():]
    following = re.search(r"^##\s", rest, re.M)
    tail = rest[following.start():] if following else ""
    return text[: match.end()] + "\n\n" + note.strip() + "\n\n" + tail


def cmd_decide(args: argparse.Namespace) -> int:
    docs = args.docs
    if not docs.is_dir():
        raise CannotRun(f"--docs {docs} is not a directory")
    when = args.date or date.today().isoformat()
    if not DATE.match(when):
        raise CannotRun(f"--date wants YYYY-MM-DD, got {when!r}")
    try:
        date.fromisoformat(when)
    except ValueError as error:
        raise CannotRun(f"--date {when!r}: {error}") from error
    if not norm(args.by):
        raise CannotRun("--by names the person who decided; it is empty")
    adr = find_adr(docs, args.adr)
    if adr.status_word != "proposed":
        print(f"adr: {adr.ident} is `{adr.fields.get('Status', '')}`, not proposed; a decided record is not "
              "rewritten (write a new ADR and supersede this one)", file=sys.stderr)
        return 1
    status = args.status
    if status == "superseded":
        if not args.by_adr:
            raise CannotRun("--status superseded needs --by-adr ADR-MMM, the newer record")
        newer = find_adr(docs, args.by_adr.upper())
        if newer.ident == adr.ident:
            raise CannotRun("an ADR cannot supersede itself")
        status = f"superseded by {newer.ident}"
    elif args.by_adr:
        raise CannotRun("--by-adr is only for --status superseded")
    text = read_text(adr.path)
    text = set_field(text, "Status", status)
    text = set_field(text, "Decided by", norm(args.by))
    text = set_field(text, "Date", when)
    if args.note and args.note.strip():
        text = set_decision(text, args.note)
    write_text(adr.path, text)
    print(f"{adr.ident}: {status}, by {norm(args.by)}, {when}")
    return 0


# --- the decisions register: `<docs>/decisions/register.json` ----------------------------

REGISTER = "register.json"
STATES = ("default", "proposed", "accepted", "changed", "superseded")
KINDS = ("default", "difference", "deviation", "design")
WAITING = ("proposed", "default")
RENDER_ORDER = ("proposed", "default", "changed", "accepted", "superseded")
ENTRY_KEYS = ("id", "question", "answer", "state", "kind", "screens", "evidence", "rests_on", "adr",
              "decided_by", "date", "note", "if_wrong", "cost_to_change")
OPTIONAL_KEYS = ("superseded_by",)  # written only by `supersede`; an older register has no such field
LIST_KEYS = ("screens", "evidence", "rests_on")
TEXT_KEYS = ("question", "answer")
OPTIONAL_TEXT = ("decided_by", "date", "note", "if_wrong", "cost_to_change")


def register_path(docs: Path) -> Path:
    return decisions_dir(docs) / REGISTER


def load_register(docs: Path) -> list[dict[str, Any]]:
    """Every entry of `<docs>/decisions/register.json`, in file order. No file is no entries.
    Raises CannotRun when the file is not a `{"version": 1, "decisions": [...]}` object."""
    path = register_path(docs)
    if not path.is_file():
        return []
    data = read_json(path)
    if not isinstance(data, dict) or not isinstance(data.get("decisions"), list):
        raise CannotRun(f'{path} is not {{"version": 1, "decisions": [...]}}')
    return [e for e in data["decisions"] if isinstance(e, dict)]


def register_for_screen(docs: Path, screen_key: str, superseded: bool = False) -> list[dict[str, Any]]:
    """The entries that name `screen_key`, and those for `all` screens; a superseded entry only on request,
    since the entry that replaced it says what holds now."""
    return [e for e in load_register(docs)
            if isinstance(e.get("screens"), list) and (screen_key in e["screens"] or "all" in e["screens"])
            and (superseded or e.get("state") != "superseded")]


def _ordered(entry: dict[str, Any]) -> dict[str, Any]:
    out = {key: entry.get(key) for key in ENTRY_KEYS}
    out.update({k: entry[k] for k in OPTIONAL_KEYS if k in entry})
    out.update({k: v for k, v in entry.items() if k not in out})
    return out


def save_register(docs: Path, entries: list[dict[str, Any]]) -> None:
    text = json.dumps({"version": 1, "decisions": [_ordered(e) for e in entries]}, ensure_ascii=False, indent=2)
    write_text(register_path(docs), text + "\n")


def cmd_record(args: argparse.Namespace) -> int:
    docs = args.docs
    if not docs.is_dir():
        raise CannotRun(f"--docs {docs} is not a directory")
    ident, question, answer = norm(args.id), norm(args.question), norm(args.answer)
    if not ident:
        raise CannotRun("--id is empty")
    if not question or not answer:
        raise CannotRun("--question and --answer must both be filled in")
    screens = split_list(args.screens)
    if not screens:
        raise CannotRun("--screens is empty: screen keys, or `all`")
    if args.adr:
        find_adr(docs, args.adr.upper())
    entries = load_register(docs)
    if any(e.get("id") == ident for e in entries):
        print(f"adr: {ident} is already in the register; ids are unique", file=sys.stderr)
        return 1
    entries.append(_ordered({
        "id": ident, "question": question, "answer": answer, "state": args.state, "kind": args.kind,
        "screens": screens, "evidence": split_list(args.evidence or ""), "rests_on": split_list(args.rests_on or ""),
        "adr": args.adr.upper() if args.adr else None, "decided_by": None, "date": None, "note": None,
        "if_wrong": norm(args.if_wrong) or None, "cost_to_change": norm(args.cost) or None}))
    save_register(docs, entries)
    print(f"{ident}: {args.state}")
    return 0


def cmd_answer(args: argparse.Namespace) -> int:
    docs = args.docs
    if not docs.is_dir():
        raise CannotRun(f"--docs {docs} is not a directory")
    when = args.date or date.today().isoformat()
    if not (DATE.match(when) and _real_date(when)):
        raise CannotRun(f"--date wants YYYY-MM-DD, got {when!r}")
    if not norm(args.by):
        raise CannotRun("--by names the person who decided; it is empty")
    new_answer = norm(args.change) if args.change is not None else None
    if args.change is not None and not new_answer:
        raise CannotRun("--change is empty: it carries the owner's new answer")
    entries = load_register(docs)
    entry = next((e for e in entries if e.get("id") == norm(args.id)), None)
    if entry is None:
        raise CannotRun(f"{args.id} is not in {register_path(docs)}")
    if entry.get("state") not in WAITING:
        print(f"adr: {entry['id']} is `{entry.get('state')}`, not default or proposed; an answered entry is not "
              "rewritten (record a new entry)", file=sys.stderr)
        return 1
    note = norm(args.note) if args.note and args.note.strip() else None
    if new_answer is None:
        entry["state"] = "accepted"
        entry["note"] = note or entry.get("note")
    else:
        entry["state"] = "changed"
        was = f"Was: {entry.get('answer')}"
        entry["note"] = f"{note} {was}" if note else was
        entry["answer"] = new_answer
    entry["decided_by"], entry["date"] = norm(args.by), when
    save_register(docs, entries)
    print(f"{entry['id']}: {entry['state']}, by {entry['decided_by']}, {when}")
    return 0


def cmd_supersede(args: argparse.Namespace) -> int:
    """An entry a later one replaces: `superseded`, `superseded_by` the later id, who and when.

    Without it the replaced entry stayed `accepted` beside the one that replaced it, and the owner's page
    showed both as holding."""
    docs = args.docs
    if not docs.is_dir():
        raise CannotRun(f"--docs {docs} is not a directory")
    when = args.date or date.today().isoformat()
    if not (DATE.match(when) and _real_date(when)):
        raise CannotRun(f"--date wants YYYY-MM-DD, got {when!r}")
    if not norm(args.by):
        raise CannotRun("--by names the person who decided; it is empty")
    entries = load_register(docs)
    by_id = {e.get("id"): e for e in entries}
    old, new = norm(args.id), norm(args.by_id)
    if old not in by_id:
        raise CannotRun(f"{old} is not in {register_path(docs)}")
    if new not in by_id:
        raise CannotRun(f"--by-id {new} is not in {register_path(docs)}: record the entry that replaces it first")
    if old == new:
        raise CannotRun("an entry cannot replace itself")
    if by_id[new].get("state") == "superseded":
        raise CannotRun(f"{new} is superseded itself; name the entry that holds now")
    entry = by_id[old]
    if entry.get("state") == "superseded":
        print(f"adr: {old} is already superseded by {entry.get('superseded_by')}", file=sys.stderr)
        return 1
    note = norm(args.note) if args.note and args.note.strip() else None
    was = f"Was {entry.get('state')}"
    entry["note"] = " ".join(x for x in (note, was, entry.get("note")) if x)
    entry["state"], entry["superseded_by"] = "superseded", new
    entry["decided_by"], entry["date"] = norm(args.by), when
    save_register(docs, entries)
    print(f"{old}: superseded by {new}, by {entry['decided_by']}, {when}")
    return 0


CITE_SUFFIXES = (".md", ".json")


def cite_pattern(ident: str) -> re.Pattern[str]:
    """The id as a whole token: D-2 is not D-20 nor D-2a."""
    return re.compile(r"(?<![\w-])" + re.escape(ident) + r"(?![\w-])")


def cites(docs: Path, ident: str, screens: list[str] | None = None) -> list[tuple[Path, int, str]]:
    """(file, line number, line) for every line that names `ident` in the folders of the screens it is for.

    A changed decision is restated in prose across a screen's contract and tests. Editing one section and
    leaving the others cost a review iteration; this lists every line to read, the register excepted."""
    entry = next((e for e in load_register(docs) if e.get("id") == ident), None)
    keys = screens if screens else (entry.get("screens") if entry and isinstance(entry.get("screens"), list) else [])
    folders: list[Path] = []
    root = docs / "screens"
    if "all" in keys or not keys:
        folders = [p for p in sorted(root.iterdir()) if p.is_dir()] if root.is_dir() else []
    else:
        folders = [root / k for k in keys if (root / k).is_dir()]
    pattern = cite_pattern(ident)
    found: list[tuple[Path, int, str]] = []
    for folder in folders:
        for path in sorted(folder.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in CITE_SUFFIXES or "evidence" in path.relative_to(folder).parts \
                    or path.name.startswith("owner-review."):  # the owner page is generated from the register
                continue
            try:
                lines = read_text(path).split("\n")
            except (OSError, UnicodeDecodeError):
                continue
            found += [(path, n, line.strip()) for n, line in enumerate(lines, 1) if pattern.search(line)]
    return found


def cmd_cites(args: argparse.Namespace) -> int:
    docs = args.docs
    if not docs.is_dir():
        raise CannotRun(f"--docs {docs} is not a directory")
    ident = norm(args.id)
    rows = cites(docs, ident, split_list(args.screens) if args.screens else None)
    for path, n, line in rows:
        try:
            shown = path.relative_to(docs).as_posix()
        except ValueError:
            shown = str(path)
        print(f"{shown}:{n}: {line}")
    if not rows:
        print(f"{ident}: no line in the screen folders names it")
    return 0


def check_register(docs: Path) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    try:
        entries = load_register(docs)
    except CannotRun as problem:
        return [{"adr": REGISTER, "file": REGISTER, "kind": "register", "message": str(problem)}]
    keys = registry_screens(docs, "screen_key")
    adr_files = {a.ident for a in load_adrs(docs)}
    seen: set[str] = set()
    for index, entry in enumerate(entries, 1):
        ident = entry.get("id") if isinstance(entry.get("id"), str) and entry.get("id") else f"#{index}"

        def add(kind: str, message: str) -> None:
            findings.append({"adr": ident, "file": REGISTER, "kind": kind, "message": message})

        if ident.startswith("#"):
            add("id", "no `id`")
        elif ident in seen:
            add("id", "the id is used twice")
        seen.add(ident)
        unknown = sorted(set(entry) - set(ENTRY_KEYS) - set(OPTIONAL_KEYS))
        if unknown:
            add("schema", "unknown field(s): " + ", ".join(unknown))
        missing = [k for k in ENTRY_KEYS if k not in entry]
        if missing:
            add("schema", "missing field(s): " + ", ".join(missing))
        for key in TEXT_KEYS:
            if key in entry and not (isinstance(entry[key], str) and norm(entry[key])):
                add("schema", f"`{key}` is empty")
        for key in LIST_KEYS:
            value = entry.get(key)
            if key in entry and not (isinstance(value, list) and all(isinstance(v, str) and v for v in value)):
                add("schema", f"`{key}` must be a list of strings")
        for key in OPTIONAL_TEXT + ("adr",):
            if key in entry and entry[key] is not None and not isinstance(entry[key], str):
                add("schema", f"`{key}` must be a string or null")
        state, kind = entry.get("state"), entry.get("kind")
        if "state" in entry and state not in STATES:
            add("state", f"state {state!r} is not default, proposed, accepted, changed or superseded")
        later = entry.get("superseded_by")
        if state == "superseded":
            if not (isinstance(later, str) and later):
                add("superseded-by", "superseded but `superseded_by` names no entry")
            elif not any(e.get("id") == later for e in entries):
                add("superseded-by", f"superseded by {later}, which is not in the register")
        elif later is not None:
            add("superseded-by", f"`superseded_by` is set but the state is {state!r}")
        if "kind" in entry and kind not in KINDS:
            add("kind", f"kind {kind!r} is not default, difference, deviation or design")
        who, when = entry.get("decided_by"), entry.get("date")
        if state in ("accepted", "changed", "superseded"):
            if not who:
                add("decided-by", f"{state} but `decided_by` is empty")
            if not when:
                add("date", f"{state} but `date` is empty")
        elif state in WAITING and (who or when):
            add("decided-by", f"{state} but `decided_by` or `date` is set: it is answered, or it is not")
        if isinstance(when, str) and when and not (DATE.match(when) and _real_date(when)):
            add("date", f"`date` {when!r} is not YYYY-MM-DD")
        if isinstance(entry.get("adr"), str) and entry["adr"] and entry["adr"] not in adr_files:
            add("adr", f"{entry['adr']} has no file in {FOLDER}/")
        screens = entry.get("screens")
        if isinstance(screens, list):
            if not screens:
                add("screens", "`screens` is empty: screen keys, or `all`")
            elif keys is not None:
                bad = [s for s in screens if s != "all" and s not in keys]
                if bad:
                    add("screens", "not a registry screen_key: " + ", ".join(map(str, bad)))
    return findings


def render_register(entries: list[dict[str, Any]], adr_names: dict[str, str]) -> list[str]:
    if not entries:
        return []
    out = ["", "## Decisions register", ""]
    waiting = sum(1 for e in entries if e.get("state") in WAITING)
    out += [f"{len(entries)} decision(s), {waiting} waiting on a person. From `register.json`; "
            "`adr.py answer` records the owner's reply.", ""]
    states = list(RENDER_ORDER) + sorted({str(e.get("state")) for e in entries} - set(RENDER_ORDER))
    for state in states:
        group = [e for e in entries if e.get("state") == state]
        if not group:
            continue
        out += [f"### {state} ({len(group)})", "",
                "| Id | Question | Answer | Kind | Screens | ADR | Decided by | Date | Note |",
                "|---|---|---|---|---|---|---|---|---|"]
        for e in group:
            screens = e.get("screens")
            adr_id = e.get("adr")
            link = f"[{adr_id}]({adr_names[adr_id]})" if adr_id in adr_names else adr_id
            row = [e.get("id"), e.get("question"), e.get("answer"), e.get("kind"),
                   ", ".join(map(str, screens)) if isinstance(screens, list) else "", link,
                   e.get("decided_by"), e.get("date"), e.get("note")]
            out.append("| " + " | ".join(_cell(norm(v) if v else "") for v in row) + " |")
        out.append("")
    return out[:-1]


# --- index -------------------------------------------------------------------------

def _cell(text: str) -> str:
    return text.replace("|", chr(92) + "|") if text else "—"


def render_index(adrs: list[Adr], entries: list[dict[str, Any]] | None = None) -> str:
    out = [GENERATED, "# Architecture decisions", "", "Audience: person", ""]
    entries = entries or []
    if not adrs and not entries:
        return "\n".join(out + ["No architecture decision is recorded yet.", ""])
    if adrs:
        waiting = sum(1 for a in adrs if a.status_word == "proposed")
        out += [f"{len(adrs)} record(s), {waiting} waiting on a person. Generated by `adr.py index` from the "
                "files beside this one; edit those, not this page.", "",
                "| ADR | Title | Status | Decided by | Date | Screens | Blocks |", "|---|---|---|---|---|---|---|"]
        for adr in adrs:
            row = [f"[{adr.ident}]({adr.path.name})", adr.title, adr.fields.get("Status", ""),
                   adr.fields.get("Decided by", ""), adr.fields.get("Date", ""), adr.fields.get("Screens", ""),
                   adr.fields.get("Blocks", "")]
            out.append("| " + " | ".join(_cell(v) for v in row) + " |")
    else:
        out += ["No architecture decision record is written yet."]
    out += render_register(entries, {a.ident: a.path.name for a in adrs})
    return "\n".join(out) + "\n"


def cmd_index(args: argparse.Namespace) -> int:
    if not args.docs.is_dir():
        raise CannotRun(f"--docs {args.docs} is not a directory")
    if not decisions_dir(args.docs).is_dir():
        raise CannotRun(f"{decisions_dir(args.docs)} does not exist; `adr.py new` creates it")
    target = decisions_dir(args.docs) / INDEX
    text = render_index(load_adrs(args.docs), load_register(args.docs))
    current = read_text(target) if target.is_file() else None
    if args.check:
        if current == text:
            print("index is current")
            return 0
        print(f"adr: {target} is {'missing' if current is None else 'stale'}; run `adr.py index`")
        return 1
    if current is not None and not current.startswith(GENERATED):
        print(f"adr: {target} exists and this script did not write it; move it aside", file=sys.stderr)
        return 1
    if current != text:
        write_text(target, text)
    print(f"wrote {target}")
    return 0


# --- check -------------------------------------------------------------------------

def check(docs: Path, ak: Path | None = None) -> list[dict[str, str]]:
    adrs = load_adrs(docs)
    registry = registry_screens(docs)
    known = known_ids(ak) if ak is not None else None
    findings: list[dict[str, str]] = []

    def add(adr: Adr, kind: str, message: str) -> None:
        findings.append({"adr": adr.ident, "file": adr.path.name, "kind": kind, "message": message})

    seen: dict[int, Adr] = {}
    for adr in adrs:
        if adr.number != adr.file_number:
            add(adr, "number", f"the heading says ADR-{adr.number:03d}, the file name ADR-{adr.file_number:03d}"
                if adr.number else "no `# ADR-NNN: title` heading")
        if adr.file_number in seen:
            add(adr, "number", f"the number is also used by {seen[adr.file_number].path.name}")
        seen.setdefault(adr.file_number, adr)
        if not adr.title:
            add(adr, "title", "the heading has no title")
        missing = [k for k in FIELDS if k not in adr.fields]
        if missing:
            add(adr, "header", "missing header line(s): " + ", ".join(missing))
        status = adr.status_word
        if "Status" in adr.fields and status not in STATUSES:
            add(adr, "status", f"Status `{adr.fields['Status']}` is not proposed, accepted, rejected or "
                               "superseded by ADR-MMM")
        if status == "superseded":
            newer = adr.superseded_by
            if not newer:
                add(adr, "status", "`superseded` must read `superseded by ADR-MMM`")
            elif not any(a.ident == newer for a in adrs):
                add(adr, "status", f"superseded by {newer}, which does not exist")
            elif newer == adr.ident:
                add(adr, "status", "an ADR cannot supersede itself")
        decided = status in ("accepted", "rejected", "superseded")
        who, when = adr.fields.get("Decided by", ""), adr.fields.get("Date", "")
        if decided and not who:
            add(adr, "decided-by", f"{status} but `Decided by` is empty")
        if decided and not when:
            add(adr, "date", f"{status} but `Date` is empty")
        if status == "proposed" and (who or when):
            add(adr, "decided-by", "proposed but `Decided by` or `Date` is set: it is decided, or it is not")
        if when and not (DATE.match(when) and _real_date(when)):
            add(adr, "date", f"`Date` {when!r} is not YYYY-MM-DD")
        for name in SECTIONS:
            if name not in adr.sections:
                add(adr, "section", f"no `## {name}` section")
        if "Screens" in adr.fields:
            screens = adr.list_of("Screens")
            if not screens:
                add(adr, "screens", "`Screens` is empty: registry screen names, or `all`")
            elif registry is not None:
                bad = [s for s in screens if s != "all" and s not in registry]
                if bad:
                    add(adr, "screens", "not a registry screen: " + ", ".join(bad))
        if "Blocks" in adr.fields and not adr.list_of("Blocks"):
            add(adr, "blocks", "`Blocks` is empty: screens or stages that wait on it, or `none`")
        if known is not None:
            gone = [e for e in adr.list_of("Evidence") if e not in known]
            if gone:
                add(adr, "evidence", "does not resolve in the registers: " + ", ".join(gone))
    return findings + check_register(docs)


def _real_date(text: str) -> bool:
    try:
        date.fromisoformat(text)
        return True
    except ValueError:
        return False


def _safe_register(docs: Path) -> list[dict[str, Any]]:
    try:
        return load_register(docs)
    except CannotRun:
        return []


def cmd_check(args: argparse.Namespace) -> int:
    if not args.docs.is_dir():
        raise CannotRun(f"--docs {args.docs} is not a directory")
    if not decisions_dir(args.docs).is_dir():
        raise CannotRun(f"{decisions_dir(args.docs)} does not exist; `adr.py new` creates it")
    findings = check(args.docs, args.ak)
    if args.json:
        print(json.dumps({"checked": len(load_adrs(args.docs)), "register": len(_safe_register(args.docs)),
                          "findings": findings}, indent=1,
                         ensure_ascii=False))
    else:
        for f in findings:
            print(f"{f['adr']} {f['kind']}: {f['message']}")
        print(f"{len(findings)} finding(s) in {len(load_adrs(args.docs))} record(s) and "
              f"{len(_safe_register(args.docs))} register entries")
    return 1 if findings else 0


# --- main --------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    new = sub.add_parser("new", help="write the next ADR as `proposed`")
    new.add_argument("--docs", "--docs-dir", dest="docs", required=True, type=Path)
    new.add_argument("--title", required=True)
    new.add_argument("--from-item", help="a decision-queue item or identifier id to pre-fill from")
    new.add_argument("--ak", "--queue", dest="ak", type=Path, help="the workspace or registers folder --from-item reads")
    new.add_argument("--screens", help="comma list of registry screens, or `all`")
    new.add_argument("--evidence", help="comma list of evidence / identifier ids")
    decide = sub.add_parser("decide", help="record the owner's answer on a proposed ADR")
    decide.add_argument("--docs", "--docs-dir", dest="docs", required=True, type=Path)
    decide.add_argument("--adr", required=True)
    decide.add_argument("--status", required=True, choices=("accepted", "rejected", "superseded"))
    decide.add_argument("--by", required=True, help="the person who decided")
    decide.add_argument("--date", help="YYYY-MM-DD; default today")
    decide.add_argument("--note", help="the owner's words, written under ## Decision")
    decide.add_argument("--by-adr", help="with --status superseded: the newer ADR")
    record = sub.add_parser("record", help="add an entry to decisions/register.json")
    record.add_argument("--docs", "--docs-dir", dest="docs", required=True, type=Path)
    record.add_argument("--id", required=True, help="unique id, e.g. D-014")
    record.add_argument("--question", required=True)
    record.add_argument("--answer", required=True, help="the decision; for a default, the default applied")
    record.add_argument("--kind", required=True, choices=KINDS)
    record.add_argument("--screens", required=True, help="comma list of registry screen_key values, or `all`")
    record.add_argument("--evidence", help="comma list of evidence ids or repo-relative paths")
    record.add_argument("--rests-on", help="comma list of extraction decision or errata ids")
    record.add_argument("--if-wrong", help="what happens if it is wrong")
    record.add_argument("--cost", help="the stages that rerun if it changes")
    record.add_argument("--adr", help="ADR-NNN, an existing record that holds the long form")
    record.add_argument("--state", choices=("default", "proposed"), default="default")
    answer = sub.add_parser("answer", help="record the owner's reply to a default or proposed entry")
    answer.add_argument("--docs", "--docs-dir", dest="docs", required=True, type=Path)
    answer.add_argument("--id", required=True)
    answer.add_argument("--by", required=True, help="the person who decided")
    answer.add_argument("--date", help="YYYY-MM-DD; default today")
    which = answer.add_mutually_exclusive_group(required=True)
    which.add_argument("--accept", action="store_true", help="the owner agrees with the answer as recorded")
    which.add_argument("--change", help="the owner's own answer; the old one is kept in the note")
    answer.add_argument("--note", help="the owner's words, quoted")
    sup = sub.add_parser("supersede", help="mark an entry replaced by a later one")
    sup.add_argument("--docs", "--docs-dir", dest="docs", required=True, type=Path)
    sup.add_argument("--id", required=True, help="the entry that no longer holds")
    sup.add_argument("--by-id", required=True, help="the entry that replaces it; it must be recorded")
    sup.add_argument("--by", required=True, help="the person who decided")
    sup.add_argument("--date", help="YYYY-MM-DD; default today")
    sup.add_argument("--note", help="why, in the owner's words")
    cite = sub.add_parser("cites", help="list the lines of the screen folders that name a decision id")
    cite.add_argument("--docs", "--docs-dir", dest="docs", required=True, type=Path)
    cite.add_argument("--id", required=True)
    cite.add_argument("--screens", help="comma list of screen_key values; default: the entry's own screens")
    index = sub.add_parser("index", help="write decisions/README.md")
    index.add_argument("--docs", "--docs-dir", dest="docs", required=True, type=Path)
    index.add_argument("--check", action="store_true", help="write nothing; exit 1 when it is stale")
    chk = sub.add_parser("check", help="check the records")
    chk.add_argument("--docs", "--docs-dir", dest="docs", required=True, type=Path)
    chk.add_argument("--ak", "--queue", dest="ak", type=Path, help="resolve Evidence ids in the registers under this folder")
    chk.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    if getattr(args, "ak", None) is not None:
        args.ak = sd.resolve_run_dir(args.ak)
    handlers = {"new": cmd_new, "decide": cmd_decide, "record": cmd_record, "answer": cmd_answer,
                "supersede": cmd_supersede, "cites": cmd_cites, "index": cmd_index, "check": cmd_check}
    try:
        return handlers[args.command](args)
    except CannotRun as problem:
        print(f"adr: {problem}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
