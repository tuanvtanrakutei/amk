#!/usr/bin/env python3
"""Write a Q&A register and its pages, answers included, from a normalized input file.

    python import_qa.py --app-root DIR --input FILE [--dry-run] [--json]

A project keeps its customer Q&A in a database somewhere (Notion, in the case that
made this), and the answers are *comments* on the pages. A "Markdown & CSV" export drops
comments (A47), so `check_interview_register.py` saw a question marked answered and no
answer in it. A connector that reads pages and their comments does not have that gap,
but this script must not depend on any one of them: it takes the shape any connector's
output can be mapped into, and writes exactly what the checker reads.

Input (JSON; both lists optional, at least one must hold something):

    {"source": "which database, which tool, when it was read",
     "rows":  [{"ID": "7", "Status": "Answered", "Asker": "..", "Respondent": "..",
                "Question date": "2026/08/30", "Answer date": "2026/09/02",
                "Screen": "..", "Title": "..", "URL": ".."}],
     "pages": [{"id": "7", "title": "..", "properties": {"Status": "Answered"},
                "body": "markdown",
                "comments": [{"author": "..", "date": "2026/09/02", "text": ".."}]}]}

Written under `<app-root>/input/interviews/qa-register/` (the interviews directory of the
workspace's own layout):

    register.csv         only when `rows` is given; one row per question, ID first, the
                         columns named the way the checker matches them (Title becomes
                         `Detail`, Question date `Ask date`, Screen `Funct/Scr`); merged by
                         ID with an earlier generated file, whose other rows are kept
    <ID>/<title>.md      the page: an H1, a `Key: value` property block, the body
    <ID>/answers.md      one `【YYYY/MM/DD：Author】` marker and the text per comment

Ownership. Every generated file carries `<!-- imported by import_qa.py from: ... -->`
(a CSV cannot, so its provenance sits in `register.csv.source.txt`). A file that exists
without it was written by hand - an `answers.md` pasted in is how answers were kept
before this - and is never overwritten or deleted: it is reported `kept`. In a page the
marker sits after the property block, not under the H1, because the checker reads any
`Key: value` line there as a property.

A comment with no author or no date is written, flagged `comment-unattributed`, and
carries no answer marker: an answer that names nobody or no date cannot be recorded as
interview evidence (the schema requires both), and a made-up name would be worse.

The output is deterministic: no timestamps, LF, UTF-8, the same input gives the same bytes.

Exit status: 0 done (kept files and findings are reported, not failures); 2 unusable
input - unreadable JSON, no rows and no pages, an empty ID or one that is a path, a
duplicate ID, the app root missing.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path
from typing import Any

MARKER_PREFIX = "<!-- imported by import_qa.py from:"
# A copy of the customer's Q&A, read by `check_interview_register.py` and cited as INTERVIEW
# evidence. The line sits after the property block, where the checker reads body text.
AUDIENCE = "Audience: record. An agent cites it; the customer's own Q&A tool is where a person reads it."
MARKER_RE = re.compile(r"^" + re.escape(MARKER_PREFIX), re.MULTILINE)
INTERVIEWS = Path("input") / "interviews" / "qa-register"
LEGACY_INTERVIEWS = Path("sources") / "interviews" / "qa-register"

# The names the checker matches, in the order the CSV is written. Input keys are mapped
# onto them: `check_interview_register.FIELDS` knows `Detail` and `Ask date`, not `Title`
# or `Question date`, so writing the input's own names would be read as no title and no date.
CANONICAL = ("ID", "Detail", "Status", "Asker", "Ask date", "Respondent",
             "Answer date", "Funct/Scr", "URL")
ALIASES = {
    "title": "Detail", "detail": "Detail", "name": "Detail",
    "question date": "Ask date", "ask date": "Ask date",
    "screen": "Funct/Scr", "funct/scr": "Funct/Scr",
}
PREFIXES = (("詳細", "Detail"), ("機能・画面", "Funct/Scr"))
NAMES = {name.casefold(): name for name in CANONICAL} | ALIASES

FORBIDDEN = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{n}" for n in range(1, 10)} \
    | {f"LPT{n}" for n in range(1, 10)}
DATE = re.compile(r"(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})")


class Unusable(Exception):
    """The input cannot be imported at all."""


def sanitize_name(text: str, limit: int = 80) -> str:
    """A name Windows accepts: forbidden characters removed, 80 characters, no trailing dot."""
    name = re.sub(r"\s+", " ", FORBIDDEN.sub("", text)).strip()[:limit].rstrip(" .")
    if name.split(".")[0].upper() in RESERVED:
        name = "_" + name
    return name


def inline(text: Any) -> str:
    """One line that cannot close an HTML comment or pass for an answer marker."""
    flat = re.sub(r"\s+", " ", str(text)).strip()
    return re.sub(r"-{2,}", "-", flat.replace("【", "[").replace("】", "]"))


def marker(source: str) -> str:
    return (f"{MARKER_PREFIX} {inline(source)}; a rerun refreshes this file; "
            "a hand-written file is never overwritten -->")


def text_of(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value).replace("\r\n", "\n").replace("\r", "\n").strip()


def canonical(key: Any) -> str:
    plain = str(key).strip()
    if plain.casefold() in NAMES:
        return NAMES[plain.casefold()]
    for prefix, name in PREFIXES:
        if plain.startswith(prefix):
            return name
    return plain


def normalize_date(value: Any) -> str | None:
    found = DATE.match(text_of(value))
    if not found:
        return None
    year, month, day = found.groups()
    return f"{year}/{int(month):02d}/{int(day):02d}"


def identifier(raw: Any, where: str) -> str:
    value = text_of(raw)
    if not value:
        raise Unusable(f"{where}: the ID is empty")
    if "/" in value or "\\" in value:
        raise Unusable(f"{where}: the ID {value!r} contains a path separator")
    if not sanitize_name(value):
        raise Unusable(f"{where}: the ID {value!r} cannot name a directory")
    return value


# --- existing files ---------------------------------------------------------------

def existing(path: Path) -> tuple[str | None, bool]:
    """(text, generated) of a file that is there; (None, False) when it is not.

    A file that cannot be read as UTF-8 is not ours: this script writes nothing else.
    """
    if not path.is_file():
        return None, False
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return "", False
    return text, bool(MARKER_RE.search(text))


class Plan:
    """What would change, collected before anything is written."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.writes: dict[Path, str] = {}
        self.removals: list[Path] = []
        self.unchanged: list[str] = []
        self.kept: list[dict[str, str]] = []
        self.findings: list[dict[str, str]] = []

    def rel(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def place(self, path: Path, content: str) -> None:
        text, generated = existing(path)
        if text is None:
            self.writes[path] = content
        elif not generated:
            self.kept.append({"path": self.rel(path), "reason": "hand-written"})
        elif text == content:
            self.unchanged.append(self.rel(path))
        else:
            self.writes[path] = content

    def finding(self, kind: str, where: str, message: str) -> None:
        self.findings.append({"kind": kind, "where": where, "message": message})


# --- register.csv -----------------------------------------------------------------

def clean_rows(rows: list[Any]) -> list[dict[str, str]]:
    cleaned: list[dict[str, str]] = []
    seen: set[str] = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise Unusable(f"rows[{index}] is not an object")
        out: dict[str, str] = {}
        for key, value in row.items():
            name = canonical(key)
            if name not in out or not out[name]:
                out[name] = text_of(value)
        out["ID"] = identifier(out.get("ID"), f"rows[{index}]")
        if out["ID"] in seen:
            raise Unusable(f"rows[{index}]: the ID {out['ID']!r} appears twice")
        seen.add(out["ID"])
        cleaned.append(out)
    return cleaned


def render_csv(header: list[str], rows: list[dict[str, str]]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([row.get(column, "") for column in header])
    return buffer.getvalue()


def plan_register(plan: Plan, directory: Path, rows: list[dict[str, str]], source: str) -> None:
    csv_path = directory / "register.csv"
    source_path = directory / "register.csv.source.txt"
    provenance = marker(source) + "\n"
    old_text, _ = existing(csv_path)
    # Only a CSV this script wrote may be merged into and refreshed; its sibling says so.
    sibling_text, owned = existing(source_path)
    if old_text is not None and not owned:
        plan.kept.append({"path": plan.rel(csv_path), "reason": "hand-written"})
        return
    old_header: list[str] = []
    merged: dict[str, dict[str, str]] = {}
    if old_text is not None:
        try:
            reader = csv.DictReader(io.StringIO(old_text, newline=""))
            old_header = list(reader.fieldnames or [])
            if "ID" not in old_header:
                raise ValueError("no ID column")
            for old in reader:
                key = (old.get("ID") or "").strip()
                if key:
                    merged[key] = {k: v or "" for k, v in old.items() if k}
        except (csv.Error, ValueError):
            plan.kept.append({"path": plan.rel(csv_path), "reason": "hand-written"})
            return
    for row in rows:
        merged.setdefault(row["ID"], {}).update(row)
    header = list(CANONICAL)
    for column in old_header + [k for row in rows for k in row]:
        if column not in header:
            header.append(column)
    content = render_csv(header, list(merged.values()))
    if old_text == content:
        plan.unchanged.append(plan.rel(csv_path))
    else:
        plan.writes[csv_path] = content
    if sibling_text is None or sibling_text != provenance:
        plan.writes[source_path] = provenance
    else:
        plan.unchanged.append(plan.rel(source_path))


# --- pages ------------------------------------------------------------------------

def property_lines(plan: Plan, page_id: str, properties: Any, where: str) -> list[str]:
    lines = [f"ID: {page_id}"]
    if not isinstance(properties, dict):
        return lines
    for key, value in properties.items():
        name = re.sub(r"\s+", " ", str(key)).strip()
        if name == "ID":
            if text_of(value) != page_id:
                plan.finding("property-id-differs", where,
                             f"properties.ID {text_of(value)!r} differs from the page id; the id is used")
            continue
        # The checker's own rule for what a property key is (read_page).
        if not name or ":" in name or len(name) > 40 or name.startswith(("#", "-", "*", "[", "!")):
            plan.finding("property-skipped", where,
                         f"the property {name!r} cannot be written as `Key: value` and is left out")
            continue
        lines.append(f"{name}: {text_of(value).replace(chr(10), ' ')}".rstrip())
    return lines


def render_page(plan: Plan, page: dict[str, Any], page_id: str, source: str, where: str) -> str:
    title = re.sub(r"\s+", " ", text_of(page.get("title"))) or page_id
    body = text_of(page.get("body"))
    parts = [f"# {title}", "", *property_lines(plan, page_id, page.get("properties"), where),
             "", marker(source), "", AUDIENCE]
    if body:
        parts += ["", body]
    return "\n".join(parts) + "\n"


def render_answers(plan: Plan, comments: list[Any], source: str, page_id: str) -> str:
    parts = [marker(source), "", AUDIENCE]
    for index, raw in enumerate(comments):
        where = f"pages[{page_id}].comments[{index}]"
        comment = {str(k).casefold(): v for k, v in raw.items()} if isinstance(raw, dict) else {}
        author = re.sub(r"\s+", " ", text_of(comment.get("author"))).replace("】", ")").strip()
        author = author.replace("【", "(")
        date = normalize_date(comment.get("date"))
        text = text_of(comment.get("text"))
        if author and date:
            head = f"【{date}：{author}】"
        else:
            missing = " and ".join(name for name, ok in (("author", author), ("date", date)) if not ok)
            plan.finding("comment-unattributed", where,
                         f"the comment has no {missing}; it is written without an answer marker, "
                         "so it is not an answer the checker can read")
            head = f"<!-- comment-unattributed: missing {missing}; author: {inline(author) or '-'} -->"
        parts += ["", head, text] if text else ["", head]
    return "\n".join(parts) + "\n"


def plan_page(plan: Plan, directory: Path, page: Any, index: int, source: str) -> str:
    if not isinstance(page, dict):
        raise Unusable(f"pages[{index}] is not an object")
    properties = page.get("properties") if isinstance(page.get("properties"), dict) else {}
    raw_id = page.get("id") if text_of(page.get("id")) else properties.get("ID")
    page_id = identifier(raw_id, f"pages[{index}]")
    where = f"pages[{page_id}]"
    folder = directory / sanitize_name(page_id)
    stem = sanitize_name(text_of(page.get("title"))) or folder.name
    if stem.casefold() == "answers":
        stem = f"{folder.name}-page"
    page_path = folder / f"{stem}.md"
    plan.place(page_path, render_page(plan, page, page_id, source, where))
    # A renamed title would leave a second page file, and the checker only lends a
    # directory's answers to a page that is alone in it.
    if folder.is_dir():
        for other in sorted(folder.glob("*.md")):
            if other.name.casefold() in ("answers.md", page_path.name.casefold()):
                continue
            if existing(other)[1]:
                plan.removals.append(other)
    comments = page.get("comments")
    answers_path = folder / "answers.md"
    if isinstance(comments, list) and comments:
        plan.place(answers_path, render_answers(plan, comments, source, page_id))
    elif existing(answers_path)[1]:
        plan.finding("no-comments-now", where,
                     f"{plan.rel(answers_path)} was imported earlier and the page has no comments "
                     "now; the file is left as it is")
    return page_id


# --- the run ----------------------------------------------------------------------

def load(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_bytes().decode("utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Unusable(f"{path}: cannot be read as JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise Unusable(f"{path}: the top level must be an object")
    for key in ("rows", "pages"):
        if data.get(key) is not None and not isinstance(data[key], list):
            raise Unusable(f"{path}: `{key}` must be a list")
    if not data.get("rows") and not data.get("pages"):
        raise Unusable(f"{path}: holds neither rows nor pages")
    return data


def run(app_root: Path, data: dict[str, Any]) -> Plan:
    root = app_root.resolve()
    legacy = (root / "sources").is_dir() and not (root / "input").is_dir()
    directory = root / (LEGACY_INTERVIEWS if legacy else INTERVIEWS)
    source = text_of(data.get("source")) or "(source not stated)"
    plan = Plan(root)
    rows = clean_rows(data.get("rows") or [])
    if rows:
        plan_register(plan, directory, rows, source)
    seen: dict[str, str] = {}
    for index, page in enumerate(data.get("pages") or []):
        page_id = plan_page(plan, directory, page, index, source)
        folder = sanitize_name(page_id).casefold()
        if folder in seen:
            raise Unusable(f"pages[{index}]: the ID {page_id!r} and {seen[folder]!r} name the same directory")
        seen[folder] = page_id
    return plan


def apply(plan: Plan) -> None:
    for path, content in plan.writes.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8"))
    for path in plan.removals:
        path.unlink()


def summary(plan: Plan, source: str, dry_run: bool) -> dict[str, Any]:
    written = [plan.rel(path) for path in plan.writes]
    removed = [plan.rel(path) for path in plan.removals]
    return {
        "dry_run": dry_run, "source": source,
        "counts": {"written": len(written), "unchanged": len(plan.unchanged),
                   "kept": len(plan.kept), "removed": len(removed),
                   "findings": len(plan.findings)},
        "written": written, "unchanged": plan.unchanged, "kept": plan.kept,
        "removed": removed, "findings": plan.findings,
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--app-root", required=True, type=Path)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        if not args.app_root.is_dir():
            raise Unusable(f"{args.app_root}: the app root is not a directory")
        data = load(args.input)
        plan = run(args.app_root, data)
    except Unusable as exc:
        print(f"unusable input: {exc}", file=sys.stderr)
        return 2
    if not args.dry_run:
        apply(plan)
    result = summary(plan, text_of(data.get("source")) or "(source not stated)", args.dry_run)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    counts = result["counts"]
    verb = "would write" if args.dry_run else "written"
    print(f"{verb} {counts['written']}, unchanged {counts['unchanged']}, kept {counts['kept']}, "
          f"removed {counts['removed']}, findings {counts['findings']}")
    for path in result["written"]:
        print(f"  {verb} {path}")
    for entry in result["kept"]:
        print(f"  kept {entry['path']}: {entry['reason']}")
    for path in result["removed"]:
        print(f"  {'would remove' if args.dry_run else 'removed'} {path}: an earlier import of a renamed page")
    for entry in result["findings"]:
        print(f"  {entry['kind']} {entry['where']}: {entry['message']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
