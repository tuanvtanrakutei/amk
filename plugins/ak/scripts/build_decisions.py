#!/usr/bin/env python3
"""Build the decision queue, the question list and the decisions page from the registers (A75, A110).

    $ak decisions --app-root P                  write {APP}_QuestionList.md, {APP}_DecisionQueue.json
                                                and {APP}_Decisions.md
    $ak decisions --app-root P --dry-run        say what they would hold, write nothing
    $ak decisions --app-root P --party 常温庫   print one party's agenda, ready to paste, write nothing
    $ak decisions --app-root P --link Q5=5      record that Q5 was posted as Q&A 5, then build
    $ak decisions --app-root P --decide --by N  put the decider's open dispositions to them,
                                                record the answers, then build
    $ak decisions --app-root P --record FILE    turn a hand-written record in input/target-intent/
                                                into evidence and close the items its rows decide

The register already says who can answer each open item, what waits on it, and what the
pipeline proceeds on meanwhile (slice 1). This puts that in the order a person works in:
one agenda per party, dependencies first, what stops work before what merely risks rework,
and the three things the machine has already done for them - items closed by evidence
already in hand, items already with the customer, items the customer has answered and
nobody has recorded.

Three outputs. `{APP}_QuestionList.md` is read by a person: the developer relaying questions
and the party each agenda is addressed to. `{APP}_DecisionQueue.json` is read by agents and
sits beside the other registers. `{APP}_Decisions.md` (A110) is the bridge between the two
layers: one row per decided item with the decision in force, beside the phase documents,
so a phase can cite a decision by its item code and say nothing about how it was reached.
None carries a date, so the same registers give the same bytes and a change to any is a
change to a register.

Reads the Q&A register fresh rather than the record `$ak interviews` stored, because the
record is a snapshot and the customer's register is not: one was five rows when the CSV
beside it had six.

Standing policy (`input/decisions/policy.yaml`, slice 3) is applied as the queue is built: a
risk whose class a decided rule covers is settled by it, leaves every agenda, and is listed
under the rule. `--decide` is the decider's turn for what policy leaves: `ok` accepts every
default, `N=<choice>` overrides one. Each answer is a row of a TARGET_INTENT record written to
`input/target-intent/` and an evidence item citing it, and the item is closed against that
evidence - an answer is evidence, never queue text.

`--record` (A148) is for a decision a person wrote: a customer's change of scope arrives as a
document, and nothing made it evidence. The record must name `Decided by` and `Decided on` and
hold a table with `Item` and `Decision` columns; each row becomes one TARGET_INTENT item citing the
file by its SHA-256, and closes the register item of that code when it is open. The file itself is
never written, and a record already cited is refused.

Writes nothing but its own three outputs - the register only for `--link`, `--decide` and
`--record`, and the evidence register for `--decide` and `--record` (a target-intent record only
for `--decide`), with every previous register kept under `.ak/backups/`. It will not overwrite a QuestionList.md or a Decisions.md
it did not write: one project's question list was written by hand with its own question
numbers, which is how A12 happened.

Exit 0 when the register is routable, 1 when it is not (an open question with no `needs`, a
reference that points nowhere), 2 when the command cannot run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

PACKAGE = Path(__file__).resolve().parents[1]
for _path in (PACKAGE / "contracts", PACKAGE / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import check_interview_register as interview_register  # noqa: E402
import decision_agenda as da  # noqa: E402
import decision_assume as da_assume  # noqa: E402
import decision_place as da_place  # noqa: E402
import decision_batch as batch  # noqa: E402
import decision_page as dpage  # noqa: E402
import decision_precheck as dp  # noqa: E402
import decision_record as drec  # noqa: E402
import decision_queue as dq  # noqa: E402
import decision_register as dr  # noqa: E402
import workspace as workspace_contract  # noqa: E402

Problem = dr.RegisterProblem


def parse_notes(specs: list[str]) -> dict[str, str]:
    """`ITEM=text`: what narrows a decision's commitment, written beside it in the record."""
    notes: dict[str, str] = {}
    for spec in specs:
        item, separator, text = spec.partition("=")
        if not separator or not item.strip() or not text.strip():
            raise Problem(f"--note wants ITEM=text, for example RA-04='one transaction, no files kept'; got {spec!r}")
        notes[item.strip()] = text.strip()
    return notes


def parse_links(specs: list[str]) -> dict[str, list[int]]:
    links: dict[str, list[int]] = {}
    for spec in specs:
        item, separator, numbers = spec.partition("=")
        if not separator or not item.strip() or not numbers.strip():
            raise Problem(f"--link wants ITEM=ID[,ID], for example Q5=5; got {spec!r}")
        try:
            wanted = [int(n) for n in re.split(r"[,\s]+", numbers.strip()) if n]
        except ValueError:
            raise Problem(f"--link {spec!r}: the Q&A ids are the register's numbers") from None
        links.setdefault(item.strip(), []).extend(wanted)
    return links


def apply_links(entries: list[dict[str, Any]], links: dict[str, list[int]],
                interviews: dict[str, Any], parties: dq.Parties | None) -> list[str]:
    """Set `needs.qa` in place. Returns what changed; raises on anything that cannot be linked."""
    by_id = {str(e["id"]): e for e in entries if e.get("id")}
    ids = set(by_id)
    known = {str(r.get("id")) for r in interviews.get("register") or []}
    changed: list[str] = []
    for item, numbers in links.items():
        entry = by_id.get(item)
        if entry is None:
            raise Problem(f"{item}: not in the register")
        if not isinstance(entry.get("needs"), dict):
            raise Problem(f"{item}: has no `needs`, so there is nothing to link a Q&A to "
                          "(`$ak backfill-needs`)")
        missing = [n for n in numbers if known and str(n) not in known]
        if missing:
            raise Problem(f"{item}: Q&A {missing} is not in the Q&A register, so the link would "
                          "point at nothing")
        merged = sorted(set(entry["needs"].get("qa") or []) | set(numbers))
        if merged != list(entry["needs"].get("qa") or []):
            entry["needs"]["qa"] = merged
            changed.append(f"{item} -> Q&A {merged}")
        found = dq.validate_needs(entry, ids, parties)
        if found:
            raise Problem("; ".join(found))
    return changed


def read_answers() -> str:
    try:
        return input("answers> ")
    except EOFError:
        return ""


def _schema_problems(made: list[dict[str, Any]]) -> list[str]:
    """What the new evidence items violate in the evidence schema; empty without jsonschema."""
    try:
        import jsonschema
    except ImportError:
        return []
    schema = json.loads((PACKAGE / "schemas" / "evidence.schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(
        {"$schema": schema.get("$schema"), "$defs": schema["$defs"], "$ref": "#/$defs/evidenceItem"})
    return [f"{item['id']}: {error.message}" for item in made for error in validator.iter_errors(item)]


def decide(space: workspace_contract.Workspace, output: Path, register_file: Path,
           register: dict[str, Any], parties: dq.Parties | None, interviews: dict[str, Any],
           policy: dq.Policy | None, args: argparse.Namespace) -> bool:
    """The decider's batch. Returns True when the registers were written."""
    entries = register["entries"]
    app = str(register.get("app_id") or "")
    decided_by = (args.by or "").strip()
    if not decided_by:
        raise Problem("--decide needs --by NAME: a decision that names nobody cannot be taken "
                      "back to whoever made it")
    people = ((parties.parties.get(dq.DECIDER) if parties else None) or {}).get("people") or []
    if people and decided_by not in people:
        raise Problem(f"--by {decided_by!r} is not one of the decider's people in parties.yaml: "
                      + ", ".join(people))
    decided_on = args.on or date.today().isoformat()
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", decided_on):
        raise Problem(f"--on wants a date, YYYY-MM-DD; got {decided_on!r}")

    evidence_file = dr.evidence_path(output)
    evidence = dr.read_register(evidence_file)
    existing = list(evidence.get("items") or [])
    queue = da.build_queue(entries, parties, interviews=interviews, app_id=app, policy=policy,
                           evidence={str(i["id"]): i for i in existing if i.get("id")})
    texts = dr.item_texts(output, entries, args.language, dr.closed_markers())
    shown = batch.listed(queue)
    known = batch.decidable(queue)
    sys.stdout.write(batch.render_listing(shown, texts, others=len(known) - len(shown)))
    if not known:
        return False
    answers = args.answers if args.answers is not None else read_answers()
    try:
        decisions = batch.parse(answers, shown, known)
    except batch.AnswerProblem as problem:
        raise Problem(f"nothing recorded: {problem}") from None
    if not decisions:
        print("nothing decided")
        return False
    notes = parse_notes(args.note or [])
    stray = sorted(set(notes) - set(decisions))
    if stray:
        raise Problem(f"nothing recorded: --note names {', '.join(stray)}, which these answers do not decide")

    items = {i["id"]: i for i in queue["items"]}
    target = space.input_dir("target-intent")
    taken = {p.name for p in target.glob("*")} if target.is_dir() else set()
    record_path = target / batch.record_name(app, decided_on, taken)
    record_text = batch.record_markdown(app, decisions, items, texts, decided_by=decided_by,
                                        decided_on=decided_on, answers=answers, notes=notes)
    phases = dr.phase_documents(output)
    made = batch.evidence_items(
        app, decisions, items, texts, existing, decided_by=decided_by, decided_on=decided_on,
        created_at=datetime.now().astimezone().isoformat(timespec="seconds"),
        # Recorded after the newest phase published, as later evidence has been: a TARGET-002
        # is P4 because Phase 4 recorded it. The phase in an id says when, not what about.
        phase=max(phases) if phases else 1,
        run_id=str((existing[-1] if existing else {}).get("run_id") or "decisions"),
        record_path=record_path.relative_to(space.root).as_posix(), record_text=record_text, notes=notes)
    problems = _schema_problems(made)
    if problems:
        raise Problem("nothing recorded: the evidence items would not validate: "
                      + "; ".join(problems[:3]))
    for item_id, choice in decisions.items():
        print(f"decided: {item_id} = {choice}")
    if args.dry_run:
        for evidence_item in made:
            print(f"would close: {evidence_item['attribution']['question_id']} -> {evidence_item['id']}")
        print(f"dry run: would write {record_path}, {len(made)} evidence item(s) and the register")
        return False
    for line in batch.close(entries, made):
        print(f"closes: {line}")
    target.mkdir(parents=True, exist_ok=True)
    with open(record_path, "x", encoding="utf-8", newline="\n") as handle:
        handle.write(record_text)
    print(f"wrote {record_path}")
    backup = dr.write_register(space, evidence_file, {**evidence, "items": existing + made})
    print(f"wrote {evidence_file}; the previous file is {backup}")
    backup = dr.write_register(space, register_file, register)
    print(f"wrote {register_file}; the previous file is {backup}")
    return True


def record_file(space: workspace_contract.Workspace, output: Path, register_file: Path,
                register: dict[str, Any], parties: dq.Parties | None, args: argparse.Namespace) -> bool:
    """Turn a hand-written decision record into evidence (A148). Returns True when written.

    The record is never touched: it is the customer's statement and the evidence carries its
    SHA-256. Each row becomes one TARGET_INTENT item; a row naming an open register item also
    closes it, and a row naming a closed item or none (a new decision code) closes nothing.
    """
    folder = space.input_dir("target-intent").resolve()
    path = Path(args.record)
    if not path.is_absolute() and not path.exists():
        path = space.root / path
    path = path.resolve()
    if folder not in path.parents:
        raise Problem(f"nothing recorded: {args.record} is not under {folder}; a decision record "
                      "lives in input/target-intent/")
    if not path.is_file():
        raise Problem(f"nothing recorded: {args.record} is not a file")
    raw = path.read_bytes()
    try:
        record = drec.parse(raw.decode("utf-8-sig"))
        people = ((parties.parties.get(dq.DECIDER) if parties else None) or {}).get("people") or []
        person = record.person(people)
    except (drec.RecordProblem, UnicodeDecodeError) as problem:
        raise Problem(f"nothing recorded: {problem}") from None

    relative = path.relative_to(space.root.resolve()).as_posix()
    evidence_file = dr.evidence_path(output)
    evidence = dr.read_register(evidence_file)
    existing = list(evidence.get("items") or [])
    already = [str(i.get("id")) for i in existing if str(i.get("source_path") or "") == relative]
    if already:
        raise Problem(f"nothing recorded: {relative} is already recorded as {', '.join(already)}; "
                      "record a change as a new record, not by recording this one again")

    entries = register["entries"]
    by_id = {str(e["id"]): e for e in entries if e.get("id")}
    phases = dr.phase_documents(output)
    serial = batch.next_serial(existing, str(register.get("app_id") or ""))
    app = str(register.get("app_id") or "")
    digest = hashlib.sha256(raw).hexdigest()
    created_at = datetime.now().astimezone().isoformat(timespec="seconds")
    made = [batch.target_item(
        app, serial=serial + offset, phase=max(phases) if phases else 1, code=row.code,
        statement=drec.statement(row),
        notes=(f"The decider's decision on {row.code}, read from a record a person wrote and recorded "
               "with `$ak decisions --record`. It says what the replacement does, and nothing about "
               "what the legacy application does (EC-07)."
               + ("" if record.decided_on_cell == record.decided_on else
                  f" The record's `Decided on` cell reads: {record.decided_on_cell}.")),
        decided_by=person, decided_on=record.decided_on, created_at=created_at,
        run_id=str((existing[-1] if existing else {}).get("run_id") or "decisions"),
        record_path=relative, digest=digest, source_location=f"row {row.code}")
        for offset, row in enumerate(record.rows)]
    problems = _schema_problems(made)
    if problems:
        raise Problem("nothing recorded: the evidence items would not validate: " + "; ".join(problems[:3]))

    closing = [m for m in made if m["attribution"]["question_id"] in by_id
               and dq.is_open(by_id[m["attribution"]["question_id"]])]
    for item in made:
        code = item["attribution"]["question_id"]
        if item in closing:  # the same dict, not an equal one
            state = "closes it"
        elif code in by_id:
            state = "already closed, nothing closed"
        else:
            state = "in no register, nothing closed"
        print(f"{code}: {item['id']} ({state})")
    if args.dry_run:
        print(f"dry run: would write {len(made)} evidence item(s) citing {relative}, "
              f"closing {len(closing)} item(s)")
        return False
    for line in batch.close(entries, closing):
        print(f"closes: {line}")
    backup = dr.write_register(space, evidence_file, {**evidence, "items": existing + made})
    print(f"wrote {evidence_file}; the previous file is {backup}")
    if closing:
        backup = dr.write_register(space, register_file, register)
        print(f"wrote {register_file}; the previous file is {backup}")
    return True


def assume(space: workspace_contract.Workspace, output: Path, register_file: Path,
           register: dict[str, Any], parties: dq.Parties | None, args: argparse.Namespace) -> None:
    """Allocate an assumption and make it the question's default (A80)."""
    try:
        made = da_assume.assume(register["entries"], args.assume, args.that, args.if_wrong,
                                args.by, args.on or date.today().isoformat(), parties)
    except da_assume.AssumeProblem as problem:
        raise Problem(f"nothing written: {problem}") from None
    entry = made.entry
    print(f"assumed: {entry['id']} for {args.assume} - {entry['title']}")
    print(f"  if wrong: {entry[dq.IF_WRONG]}")
    for warning in made.warnings:
        print(f"  WARNING {warning}")
    phase = made.item.get("phase")
    documents = sorted(p.name for p in output.glob(f"*_Phase{phase}_*.md")) if phase else []
    if args.dry_run:
        for line in da_assume.document_edits(made, documents):
            print(f"  would edit: {line}")
        print("dry run: the register and the documents are not written")
        return
    backup = dr.write_register(space, register_file, register)
    print(f"wrote {register_file}; the previous file is {backup}")
    # The English document is the one the conformance gate reads; a translation is edited
    # where its tables have the same shape, and named when they do not.
    for name in documents:
        path = output / name
        text, left = da_assume.apply_to_document(path.read_text(encoding="utf-8"), made)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        print(f"edited {path}" + ("" if not left else "; by hand: " + "; ".join(left)))
    if not documents:
        for line in da_assume.document_edits(made, documents):
            print(f"  edit by hand: {line}")


def decisions_page(space: workspace_contract.Workspace, output: Path, register_file: Path,
                   entries: list[dict[str, Any]], app: str) -> tuple[Path, str, dpage.Page]:
    """`{APP}_Decisions.md`: the decided items, beside the phase documents (A110)."""
    evidence = list((dr.evidence_index(output) or {}).values())
    errata = dr.errata_entries(output)
    page = dpage.build(entries, evidence, errata)
    titles = {str(e["id"]): str(e.get("title") or "") for e in entries if e.get("id")}
    sources = [register_file.name]
    if evidence:
        sources.append(dr.evidence_path(output).name)
    if errata is not None:
        sources += [p.name for p in dr._find(output, "*_Errata.json")]
    text = dpage.render(page, app, titles=titles, abouts=dpage.record_abouts(space.root, evidence),
                        sources=", ".join(f"`{s}`" for s in sources),
                        records=dpage.record_rows(space.root, evidence))
    return output / f"{app}_Decisions.md", text, page


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--app-root", required=True, type=Path)
    parser.add_argument("--language", help="Which phase documents the question text is read from "
                                           "(EN, JA, VI); a phase not written in it falls back to EN.")
    parser.add_argument("--party", help="Print only this party's agenda and write nothing.")
    parser.add_argument("--link", action="append", default=[], metavar="ITEM=ID[,ID]",
                        help="Record that an item was posted as these Q&A register ids.")
    parser.add_argument("--decide", action="store_true",
                        help="Put the decider's open dispositions to them and record the answers.")
    parser.add_argument("--by", help="With --decide: who is deciding. Required.")
    parser.add_argument("--on", help="With --decide: the date decided, YYYY-MM-DD. Default today.")
    parser.add_argument("--answers", help="With --decide: the answers, instead of reading them "
                                          "from the terminal (`ok 3=preserve`).")
    parser.add_argument("--note", action="append", default=[], metavar="ITEM=TEXT",
                        help="With --decide: what narrows the decision on ITEM, written beside it "
                             "in the record and its evidence, e.g. the part of a Mitigation not taken.")
    parser.add_argument("--record", metavar="FILE",
                        help="Turn a hand-written decision record in input/target-intent/ into "
                             "TARGET_INTENT evidence, closing the open items its rows decide. "
                             "Who and when come from the record.")
    parser.add_argument("--place", action="append", default=[], metavar="ID=F-nnn[,F-nnn]",
                        help="Place a business rule or a risk on the screens it belongs to, so the "
                             "modernize scope stops linking it by evidence; `ID=` removes it. Needs --by.")
    parser.add_argument("--assume", metavar="ITEM",
                        help="Give this open question a default: a new AS- the pipeline proceeds on "
                             "until it is answered. Needs --that, --if-wrong and --by.")
    parser.add_argument("--that", help="With --assume: what is assumed.")
    parser.add_argument("--if-wrong", help="With --assume: what stops holding if it is wrong.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--replace-handwritten", action="store_true",
                        help="Overwrite a QuestionList.md or Decisions.md this command did not write.")
    args = parser.parse_args()
    if args.decide and args.party:
        parser.error("--decide records answers and --party writes nothing; run them apart")
    if args.assume and (args.decide or args.party):
        parser.error("--assume writes the register; run it apart from --decide and --party")
    if args.assume and not (args.that and args.if_wrong and args.by):
        parser.error("--assume needs --that, --if-wrong and --by")
    if args.record and (args.decide or args.party or args.assume or args.place or args.by or args.on):
        parser.error("--record takes who decided and when from the record and writes the evidence; "
                     "run it apart from --decide, --party, --assume, --place, --by and --on")
    if args.place and (args.decide or args.party or args.assume):
        parser.error("--place writes the register; run it apart from --decide, --party and --assume")

    space = workspace_contract.Workspace(args.app_root)
    try:
        output = space.output_dir()
        register_file = dr.register_path(output)
        register = dr.read_identifiers(register_file)
        entries = register["entries"]
        app = str(register.get("app_id") or "")
        parties = dq.load_parties(space.input_dir("decisions") / "parties.yaml")
        policy = dq.load_policy(space.input_dir("decisions") / "policy.yaml")
        interviews = interview_register.observe(space)

        if args.link:
            changed = apply_links(entries, parse_links(args.link), interviews, parties)
            for line in changed or ["nothing to change: every link was already recorded"]:
                print(f"link: {line}")
            if changed and not args.dry_run:
                backup = dr.write_register(space, register_file, register)
                print(f"wrote {register_file}; the previous file is {backup}")

        if args.assume:
            assume(space, output, register_file, register, parties, args)

        if args.place:
            try:
                changed = da_place.place(register["entries"], da_place.parse(args.place), args.by or "",
                                         args.on or date.today().isoformat(), parties)
            except da_place.PlaceProblem as problem:
                raise Problem(f"nothing written: {problem}") from None
            for line in changed:
                print(f"placed: {line}")
            if args.dry_run:
                print("dry run: the register is not written")
            else:
                backup = dr.write_register(space, register_file, register)
                print(f"wrote {register_file}; the previous file is {backup}")

        if args.record:
            record_file(space, output, register_file, register, parties, args)

        if args.decide:
            decide(space, output, register_file, register, parties, interviews, policy, args)
            entries = register["entries"]

        problems = dq.validate_register(entries, parties)
        if parties is None and any(e.get("namespace") in ("Q", "UK-") and dq.is_open(e) for e in entries):
            problems.append("there is no input/decisions/parties.yaml, so no party can be checked")
        elif parties is not None:
            problems += [f"parties.yaml: {p}" for p in parties.problems]

        texts = dr.item_texts(output, entries, args.language, dr.closed_markers())
        offers, meanings = dp.load(output, space.input_dir("decisions"), app)
        flags = dp.precheck(texts, entries, offers, meanings)
        queue = da.build_queue(entries, parties, evidence=dr.evidence_index(output),
                               interviews=interviews, app_id=app, policy=policy, prechecks=flags)

        if args.party:
            name = (parties.lookup(args.party) if parties else None) or args.party
            sys.stdout.write(da.render_markdown(queue, parties=parties, texts=texts,
                                                source=register_file.name, only=name))
            return 0

        markdown = da.render_markdown(queue, parties=parties, texts=texts, source=register_file.name)
        document = da.render_json(queue)
        language = (args.language or "EN").upper()
        list_path = output / f"{app}_QuestionList{'' if language == 'EN' else '_' + language}.md"
        queue_path = register_file.parent / f"{app}_DecisionQueue.json"

        page_path, page_text, page = decisions_page(space, output, register_file, entries, app)

        for path, marker in ((list_path, da.GENERATED), (page_path, dpage.GENERATED)):
            if (path.exists() and not dr.read_text(path).startswith(marker)
                    and not args.replace_handwritten):
                raise Problem(f"{path.name} exists and this command did not write it; move it "
                              "aside, or pass --replace-handwritten")

        c = queue["counts"]
        print(f"{c['open']} open item(s): {c['blocking']} blocking, {c['proceeding_on_default']} "
              f"proceeding on a default, {c['with_customer']} with the customer, "
              f"{c['answered_not_recorded']} answered and not recorded")
        closed = c["closed"]
        print(f"{closed['total']} closed: {closed['by_person']} by a person, {closed['by_bundle']} by the "
              f"bundle, {closed['by_decision']} by a decision, {closed['superseded']} superseded")
        if policy is not None:
            print(f"{c['settled_by_policy']} settled by standing policy, "
                  f"{c['settled_once_policy_decided']} more once a proposed policy is decided")
        for party in queue["party_order"]:
            row = c["by_party"][party]
            print(f"  {party}: {row['to_ask_now']} to ask ({row['blocking']} blocking), "
                  f"{row['open'] - row['to_ask_now']} already moving"
                  + (f", {row['settled']} settled by policy" if row.get("settled") else ""))
        if c.get("prechecked"):
            print(f"{c['prechecked']} open item(s) name something the kit already holds "
                  "(ScreenCatalogue Offers, meanings.yaml): read before asking")
        if queue["untracked_qa"]:
            print(f"{len(queue['untracked_qa'])} Q&A open with the customer in no item: "
                  + ", ".join(q["id"] for q in queue["untracked_qa"]))
        for problem in problems + queue["problems"]:
            print(f"  PROBLEM {problem}")
        print(f"{len(page.rows)} decided item(s) in force, {len(page.superseded)} superseded decision(s)"
              + (f", {len(page.unplaced)} target-intent item(s) naming no item code"
                 if page.unplaced else ""))
        for note in page.problems:
            print(f"  note: {note}")

        if args.dry_run:
            print(f"dry run: would write {list_path}, {queue_path} and {page_path}")
        else:
            for path, text in ((list_path, markdown), (queue_path, document), (page_path, page_text)):
                same = path.is_file() and dr.read_text(path) == text
                if not same:
                    dr.atomic_write(path, text)
                print(f"{'unchanged' if same else 'wrote'} {path}")
        return 1 if problems or queue["problems"] else 0
    except Problem as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
