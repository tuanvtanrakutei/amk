#!/usr/bin/env python3
"""Validate a bootstrapped modernization project's documentation set.

Reports only. It never edits, formats, or creates a file - machine detects,
human decides, agent executes.

Every check here exists because the corresponding defect actually occurred in a
real project, not because it seemed plausible:

  unresolved-placeholder  a path was guessed because a config row was never filled
  missing-config-key      a document consumes a key PROJECT_CONFIG never defines
  dead-config-key         a key must be filled that nothing reads, implying a
                          capability the pipeline does not have
  dangling-doc-ref        a document cites a file that does not exist
  issue-row-malformed     an issue row had 9 columns instead of 10 and rendered wrong
  issue-status-unknown    a status outside the documented vocabulary
  issue-number-duplicate  two rows claimed the same number
  dangling-issue-ref      source code cited an issue number with no row; this
                          happened with five code comments pointing at nothing
  stale-resolved-anchor   a row marked resolved cites a file that no longer
                          exists, which is how a row came to describe code that
                          had been reverted
  registry-*              the registry is the single source of truth for screen
                          identity; a parse failure there silently mis-scopes work,
                          and a malformed or repeated rule_prefix mints rule ids
                          two screens share or nothing can read back
  external-*              an External_Dependencies.md row with a state outside the
                          template's vocabulary, an ID used twice, or a `sent` /
                          `in-progress` row with no `Sent on` date, from which the
                          review queue counts its due date (A114)
  missing-folder/readme   a per-screen artifact folder or its README is absent. A project in the
                          new layout has one `screens/` folder in place of the stage folders and
                          is not reported for their absence (A140)
  checklist-required-na   a key a stage's closing gate runs was `n/a`: the e2e command
                          was left `n/a` on a project that had the runner installed but
                          no config, so every screen's Stage 4b could only end blocked
  checklist-*             a PROJECT_CONFIG module with no app directory, a pattern or
                          design document that is not there, an evidence
                          directory that is missing or empty, an empty registry: the
                          Validation Checklist items a file read can settle
  config-section-missing  a section of the template's PROJECT_CONFIG is absent: a project
                          upgraded past the release that added Standing Permissions had no
                          such section, and the run asked with no row to record the answer

Output is written as UTF-8 to a report file; the console summary stays ASCII so a
cp932 console cannot turn a passing run into a UnicodeEncodeError.

Exit status: 0 clean, 1 findings, 2 could not run.
"""

from __future__ import annotations

import argparse
import io
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen_decisions as sd  # noqa: E402  (a sibling script: one resolver for the extraction folder)
import screen_paths as sp  # noqa: E402  (a sibling script: the new layout's folder name)

ISSUE_STATUSES = {"open", "in_progress", "resolved", "deferred", "wont_fix"}
REGISTRY_STATUSES = {"not_started", "implemented", "verified", "partial", "blocked"}
TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates")
DEPENDENCIES = "External_Dependencies.md"
# States of a dependency that say it was sent, so `Sent on` must hold the date it was.
SENT_STATES = {"sent", "in-progress"}
ARTIFACT_FOLDERS = [
    "Screen_plans",
    "Coding_Records",
    "Test_Instruction",
    "Code_Review",
    "Final_Acceptance",
    "Bug_Reports",
]
SEVERITY_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
# `screen-F003`, `screen_F003`: what bootstrap writes for a screen whose object name is not ASCII and which has no English name.
ROW_ID_SEGMENT = re.compile(r"screen[-_][A-Za-z]{0,2}\d+")
# Tokens appearing in method documents as illustrations, not as config lookups.
DOC_EXAMPLE_TOKENS = {"PLACEHOLDER", "KEY", "SCREEN", "FIELD", "VALUE", "FILL"}
# Per-row example tokens inside templates, e.g. {{SCREEN_1_KEY}}, {{SCREEN_2_URL}}.
ROW_TOKEN_RE = re.compile(r"^SCREEN_\d+(_[A-Z_]+)?$")

# `A99 Known_Issues.md #41` - a row in another subsystem's log. A system family copies
# code between subsystems, and the comment that explains why a helper exists is worth
# more with its origin attached than with the origin stripped to keep a checker quiet.
# `A99 (Known_Issues.md #41)` is the same qualification in parentheses.
EXTERNAL_ISSUE_RE = re.compile(r"\b[A-Z]\d{2}(?:'s)?\s+\(?Known_Issues\.md\s*#\d+")
# A bare lowercase single-word .md in prose is an illustration, not a reference:
# "instead of splitting `legacy.md` and `new.md`" must not be read as two refs.
PROSE_DOC_RE = re.compile(r"^[a-z][a-z0-9-]*\.md$")


class Findings:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str, str]] = []

    def add(self, severity: str, kind: str, where: str, detail: str) -> None:
        self.rows.append((severity, kind, where, detail))

    def sorted_rows(self):
        return sorted(self.rows, key=lambda r: (SEVERITY_ORDER.get(r[0], 9), r[1], r[2]))

    def __len__(self) -> int:
        return len(self.rows)


def read(path: str) -> str:
    return io.open(path, encoding="utf-8", errors="replace").read()


def modernize_dir(given: str) -> str:
    """The plugin's `modernize` folder, from `--plugin-dir` or from where this script lives.

    The pipeline manuals are read from the installed plugin, not copied into a project, so a
    project cites `MASTER_WORKFLOW.md` with no copy of its own: without the plugin's tree every
    such citation was reported as dangling. The plugin root names the same tree as its
    `modernize` folder; given as the root, the templates were not found and every key read as dead.
    """
    if not given:
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    nested = os.path.join(given, "modernize")
    return nested if os.path.isfile(os.path.join(nested, "docs", "MASTER_WORKFLOW.md")) else given


def normalized_path(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


def md_files(root: str, ignored_paths: set[str] | None = None):
    ignored = {normalized_path(path) for path in ignored_paths or set()}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in {".git", "node_modules", "__pycache__"}]
        for name in filenames:
            if name.endswith(".md"):
                path = os.path.join(dirpath, name)
                if normalized_path(path) not in ignored:
                    yield path


def rel(path: str, base: str) -> str:
    try:
        return os.path.relpath(path, base).replace(os.sep, "/")
    except ValueError:
        return path


# ---------------------------------------------------------------- config checks


def parse_config_keys(config_text: str) -> set[str]:
    """Keys the project is asked to fill: rows shaped | `KEY` | value | note |."""
    return set(re.findall(r"^\|\s*`([A-Z][A-Z0-9_]*)`\s*\|", config_text, re.M))


def unfilled_config_keys(config_text: str) -> set[str]:
    """Rows whose value cell is still the literal placeholder or empty."""
    out = set()
    for m in re.finditer(r"^\|\s*`([A-Z][A-Z0-9_]*)`\s*\|([^|]*)\|", config_text, re.M):
        key, value = m.group(1), m.group(2).strip().strip("`")
        if not value or value == "{{%s}}" % key or value.lower() in {"fill", "{{fill}}", "tbd"}:
            out.add(key)
    return out


def check_config(
    f: Findings,
    docs_dir: str,
    plugin_dir: str,
    config_path: str,
    ignored_paths: set[str] | None = None,
) -> None:
    cfg = read(config_path)
    declared = parse_config_keys(cfg)
    unfilled = unfilled_config_keys(cfg)

    for key in sorted(unfilled):
        f.add("HIGH", "unresolved-placeholder", rel(config_path, docs_dir),
              "key %s has no value; a downstream stage would guess a path" % key)

    # Two different questions need two different consumer sets, and conflating them
    # produced false positives in both directions on the first two runs.
    #
    #   missing-config-key  asks "does a method document read a key nobody declares?"
    #                       Only method documents count. A template's row tokens such
    #                       as {{SCREEN_1_KEY}} are filled in when an author writes a
    #                       row, not resolved from config, so counting them reported
    #                       seven keys as missing that should never be declared.
    #
    #   dead-config-key     asks "must the project fill a key nothing ever reads?"
    #                       Here templates DO count - {{SUBSYSTEM_CODE}} and friends
    #                       are substituted at instantiation. Excluding templates
    #                       reported eighteen dead keys where nine are dead.
    consumed_docs: dict[str, set[str]] = {}
    consumed_any: set[str] = set()

    def scan(root: str, into_docs: bool) -> None:
        if not root or not os.path.isdir(root):
            return
        for path in md_files(root, ignored_paths):
            if os.path.basename(path) == "PROJECT_CONFIG.md":
                continue
            for key in set(re.findall(r"\{\{([A-Z][A-Z0-9_]*)\}\}", read(path))):
                if key in DOC_EXAMPLE_TOKENS or ROW_TOKEN_RE.match(key):
                    continue
                consumed_any.add(key)
                if into_docs:
                    consumed_docs.setdefault(key, set()).add(rel(path, root))

    scan(docs_dir, True)
    if plugin_dir:
        scan(os.path.join(plugin_dir, "docs"), True)
        scan(os.path.join(plugin_dir, "templates"), False)
        # A key a script reads by name (`REVIEW_DUE_DAYS` in review_queue.py) is consumed
        # although no document substitutes it.
        scripts = os.path.join(plugin_dir, "scripts")
        if os.path.isdir(scripts):
            for name in sorted(os.listdir(scripts)):
                if name.endswith(".py"):
                    consumed_any.update(k for k in re.findall(r"[\"']([A-Z][A-Z0-9_]*)[\"']",
                                                              read(os.path.join(scripts, name))) if k in declared)

    for key in sorted(k for k in consumed_docs if k not in declared):
        f.add("HIGH", "missing-config-key", ", ".join(sorted(consumed_docs[key])),
              "{{%s}} is consumed but PROJECT_CONFIG declares no such row" % key)

    # Only meaningful when a plugin tree is available to scan. A resolved project
    # instance has no placeholders left by definition, so every key would look dead.
    if plugin_dir and os.path.isdir(plugin_dir):
        for key in sorted(declared - consumed_any):
            f.add("LOW", "dead-config-key", rel(config_path, docs_dir),
                  "%s must be filled but no document or template reads it" % key)


# ------------------------------------------------------------ reference checks


def check_placeholders_in_instance(
    f: Findings,
    docs_dir: str,
    ignored_paths: set[str] | None = None,
) -> None:
    """A project instance should carry no unresolved placeholder outside its config."""
    for path in md_files(docs_dir, ignored_paths):
        if os.path.basename(path) == "PROJECT_CONFIG.md":
            continue
        for line_no, line in enumerate(read(path).split("\n"), 1):
            for key in set(re.findall(r"\{\{([A-Z][A-Z0-9_]*)\}\}", line)):
                if key in DOC_EXAMPLE_TOKENS or ROW_TOKEN_RE.match(key):
                    continue
                f.add("MEDIUM", "unresolved-placeholder", "%s:%d" % (rel(path, docs_dir), line_no),
                      "{{%s}} was never substituted" % key)


def check_dangling_doc_refs(
    f: Findings,
    docs_dir: str,
    extra_roots: list[str],
    ignored_paths: set[str] | None = None,
) -> None:
    """A cited .md counts as present if it exists anywhere the project keeps documents.

    Screen artifacts legitimately cite design notes living beside the code, such as
    `backend/.../docs/purchasing_data.md`, and root files like `CLAUDE.md`. Searching
    only the docs directory reported those as dangling on the first run.
    """
    present = set()
    for root in [docs_dir] + [r for r in extra_roots if r and os.path.isdir(r)]:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in {".git", "node_modules", "__pycache__"}]
            for name in filenames:
                if name.endswith(".md"):
                    present.add(name)

    for path in md_files(docs_dir, ignored_paths):
        text = read(path)
        for name in sorted(set(re.findall(r"`([A-Za-z0-9_][A-Za-z0-9_./-]*\.md)`", text))):
            base = os.path.basename(name)
            # {screen}.md and similar are patterns, not filenames
            if "{" in name or base in present or PROSE_DOC_RE.match(base):
                continue
            f.add("MEDIUM", "dangling-doc-ref", rel(path, docs_dir),
                  "cites `%s`, which exists nowhere in the docs, source or extraction trees" % name)


# ---------------------------------------------------------------- issue checks


def issue_rows(text: str):
    for line_no, line in enumerate(text.split("\n"), 1):
        m = re.match(r"^\|\s*(\d+)\s*\|", line)
        if m:
            yield line_no, int(m.group(1)), line


def check_issues(
    f: Findings,
    docs_dir: str,
    issues_path: str,
    source_dir: str | None,
    plugin_dir: str | None = None,
) -> None:
    text = read(issues_path)
    where_base = rel(issues_path, docs_dir)
    seen: dict[int, int] = {}

    for line_no, num, line in issue_rows(text):
        fields = line.split("|")
        if len(fields) != 10:
            f.add("MEDIUM", "issue-row-malformed", "%s:%d" % (where_base, line_no),
                  "row #%d has %d pipe-separated fields, expected 10" % (num, len(fields)))
            continue

        status_cell = fields[6].strip()
        status_word = status_cell.split("(")[0].strip()
        if status_word and status_word not in ISSUE_STATUSES:
            f.add("MEDIUM", "issue-status-unknown", "%s:%d" % (where_base, line_no),
                  "row #%d status %r is outside the documented vocabulary" % (num, status_cell))

        if num in seen:
            f.add("HIGH", "issue-number-duplicate", "%s:%d" % (where_base, line_no),
                  "row #%d also appears at line %d" % (num, seen[num]))
        else:
            seen[num] = line_no

        if status_word == "resolved":
            for path_ref in set(re.findall(r"`([A-Za-z0-9_][A-Za-z0-9_/.-]*\.(?:py|ts|tsx|vb|sql))`", line)):
                if "{" in path_ref or "*" in path_ref:
                    continue
                # A row may cite one of the plugin's own scripts, which lives beside the
                # docs' tooling rather than in the project's source tree.
                if (source_dir and not _exists_under(source_dir, path_ref)
                        and not (plugin_dir and _exists_under(plugin_dir, path_ref))):
                    f.add("LOW", "stale-resolved-anchor", "%s:%d" % (where_base, line_no),
                          "row #%d is resolved but cites `%s`, not found under the source tree"
                          % (num, path_ref))

    if source_dir and os.path.isdir(source_dir):
        cited: dict[int, set[str]] = {}
        for dirpath, dirnames, filenames in os.walk(source_dir):
            dirnames[:] = [d for d in dirnames if d not in {"__pycache__", "node_modules", ".git"}]
            # `.claude` holds runtime symlinks to the plugin itself on some projects, and
            # the plugin's own test fixtures cite issue numbers that are fixtures, not
            # rows. Walking into it reported three dangling references to this checker's
            # own tests.
            dirnames[:] = [d for d in dirnames if d != ".claude"]
            for name in filenames:
                if not name.endswith((".py", ".ts", ".tsx")):
                    continue
                p = os.path.join(dirpath, name)
                # A citation qualified by another subsystem's code is that subsystem's
                # row, not a broken one here. One subsystem's backend inherits code from another
                # and carries that one's issue numbers in the comments that explain why the code
                # is shaped the way it is - removing the qualified ones before the scan
                # keeps that provenance readable instead of making it a finding.
                text = EXTERNAL_ISSUE_RE.sub("", read(p))
                for n in re.findall(r"Known_Issues\.md\s*#(\d+)", text):
                    cited.setdefault(int(n), set()).add(rel(p, source_dir))
        for num in sorted(n for n in cited if n not in seen):
            f.add("HIGH", "dangling-issue-ref", ", ".join(sorted(cited[num])),
                  "code cites Known_Issues.md #%d but no such row exists" % num)


def _exists_under(root: str, needle: str) -> bool:
    tail = needle.replace("/", os.sep)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in {"__pycache__", "node_modules", ".git"}]
        for name in filenames:
            if os.path.join(dirpath, name).endswith(tail):
                return True
    return False


# --------------------------------------------------------- dependency checks


def vocabulary(text: str, heading: str) -> set[str]:
    """The backticked first-column values of the table under `## <heading>`.

    A checker holding its own copy of a template's vocabulary drifts from it (A103), so the
    vocabulary is read from the template that documents it.
    """
    block = text.split("## %s" % heading, 1)[1].split("\n#", 1)[0] if "## %s" % heading in text else ""
    return set(re.findall(r"^\|\s*`([^`|]+)`\s*\|", block, re.M))


def dependency_states(templates_dir: str = TEMPLATES_DIR) -> set[str]:
    path = os.path.join(templates_dir, DEPENDENCIES)
    return vocabulary(read(path), "State Vocabulary") if os.path.isfile(path) else set()


def check_dependencies(f: Findings, docs_dir: str, path: str, states: set[str]) -> None:
    where_base = rel(path, docs_dir)
    header = None
    seen: dict[str, int] = {}
    for line_no, line in enumerate(read(path).split("\n"), 1):
        if not line.startswith("|"):
            header = None
            continue
        cells = [c.strip().strip("`").strip() for c in line.strip().strip("|").split("|")]
        if header is None:
            lowered = [c.lower() for c in cells]
            header = lowered if "id" in lowered and "state" in lowered else []
            continue
        if not header or set(line.strip()) <= set("|-: "):
            continue
        row = dict(zip(header, cells))
        ident, state = row.get("id", ""), row.get("state", "")
        if not ident or "{{" in ident:
            continue
        if ident in seen:
            f.add("HIGH", "external-id-duplicate", "%s:%d" % (where_base, line_no),
                  "%s also appears at line %d" % (ident, seen[ident]))
        else:
            seen[ident] = line_no
        if states and state not in states:
            f.add("MEDIUM", "external-state-unknown", "%s:%d" % (where_base, line_no),
                  "%s state %r is not one of %s" % (ident, state, ", ".join(sorted(states))))
        if state in SENT_STATES and not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", row.get("sent on", "")):
            f.add("MEDIUM", "external-sent-on-missing", "%s:%d" % (where_base, line_no),
                  "%s is %s but `Sent on` holds no YYYY-MM-DD date; its due date cannot be counted"
                  % (ident, state))


# ------------------------------------------------------------- registry checks

# The shape screen_rule_ids.py accepts for a declared prefix (BR-<PREFIX>-nn).
RULE_PREFIX = re.compile(r"[A-Z][A-Z0-9]{0,5}")



def check_registry(f: Findings, docs_dir: str, registry_path: str) -> None:
    text = read(registry_path)
    where_base = rel(registry_path, docs_dir)

    # Pick the header of the table that actually carries both status columns. Taking
    # the first table mentioning "screen" matched a legend table earlier in the file
    # and declared a perfectly good registry unparseable.
    header = None
    header_line = 0
    for number, line in enumerate(text.split("\n"), 1):
        if not line.startswith("|"):
            continue
        cells = [c.strip().strip("*` ").lower() for c in line.split("|")]
        if "status_be" in cells and "status_fe" in cells:
            header = cells
            header_line = number
            break
    if header is None:
        f.add("HIGH", "registry-unparseable", where_base,
              "no table header row containing a screen column was found")
        return

    def col(name: str):
        return header.index(name) if name in header else None

    i_screen, i_key = col("screen"), col("screen_key")
    i_be, i_fe = col("status_be"), col("status_fe")
    i_prefix = col("rule_prefix")
    i_segment = col("url_segment")
    if i_be is None or i_fe is None:
        f.add("HIGH", "registry-unparseable", where_base,
              "expected both status_be and status_fe columns; header is %s" % header)
        return

    keys: dict[str, int] = {}
    prefixes: dict[str, int] = {}
    # Only the Active Screens table: the rows that follow its header, to its first line that is not
    # a row. Another table (Removed From Scope, Future Scope) has its own columns, and reading its
    # rows by these indexes raised a duplicate key for two rows that shared a status.
    for line_no, line in enumerate(text.split("\n"), 1):
        if line_no <= header_line:
            continue
        if not line.startswith("|"):
            break
        if set(line.strip()) <= set("|- "):
            continue
        cells = [c.strip() for c in line.split("|")]
        if len(cells) <= max(i_be, i_fe) or cells == header:
            continue
        if i_screen is not None and cells[i_screen].lower() == "screen":
            continue
        for idx, label in ((i_be, "status_be"), (i_fe, "status_fe")):
            value = cells[idx].strip("*` ")
            if value and value not in REGISTRY_STATUSES:
                f.add("MEDIUM", "registry-status-unknown", "%s:%d" % (where_base, line_no),
                      "%s is %r, outside the documented vocabulary" % (label, value))
        if i_key is not None and len(cells) > i_key:
            key = cells[i_key].strip("*` ")
            if key and key.lower() != "screen_key":
                if key in keys:
                    f.add("HIGH", "registry-duplicate-key", "%s:%d" % (where_base, line_no),
                          "screen_key %r also appears at line %d" % (key, keys[key]))
                else:
                    keys[key] = line_no
        if i_segment is not None and len(cells) > i_segment:
            segment = cells[i_segment].strip("*` ")
            if ROW_ID_SEGMENT.fullmatch(segment):
                f.add("LOW", "registry-url-segment-row-id", "%s:%d" % (where_base, line_no),
                      "url_segment %r is the screen's inventory row id, not a name: a client calling the "
                      "backend reads nothing from it. Use the screen's English name from the screen "
                      "catalogue, the word its fe_route already carries" % segment)
        if i_prefix is not None and len(cells) > i_prefix:
            prefix = cells[i_prefix].strip("*` ")
            if prefix and prefix not in ("-", "—") and "{{" not in prefix:
                if not RULE_PREFIX.fullmatch(prefix):
                    f.add("HIGH", "registry-rule-prefix-invalid", "%s:%d" % (where_base, line_no),
                          "rule_prefix %r is not one to six capitals or digits starting with a capital, "
                          "so the rule ids BR-<PREFIX>-nn built from it cannot be read back" % prefix)
                elif prefix in prefixes:
                    f.add("HIGH", "registry-rule-prefix-duplicate", "%s:%d" % (where_base, line_no),
                          "rule_prefix %r is also declared at line %d: two screens would mint the same rule ids"
                          % (prefix, prefixes[prefix]))
                else:
                    prefixes[prefix] = line_no
    check_removed(f, text, where_base, keys)


def check_removed(f: Findings, text: str, where_base: str, active_keys: dict[str, int]) -> None:
    """The Removed From Scope table: a screen dropped after it was built. Nothing works on these rows.

    A key that is also in Active Screens is a screen the pipeline would still plan; a status
    outside the vocabulary is one no reader knows.
    """
    lines = text.split("\n")
    start = next((n for n, line in enumerate(lines)
                  if re.match(r"^#{1,6}\s+Removed From Scope\b", line, re.IGNORECASE)), None)
    if start is None:
        return
    header: list[str] | None = None
    for n in range(start + 1, len(lines)):
        line = lines[n]
        if re.match(r"^#{1,6}\s", line):
            return
        if not line.startswith("|"):
            if header is not None:
                return
            continue
        cells = [c.strip().strip("*` ") for c in line.strip().strip("|").split("|")]
        if header is None:
            header = [c.lower() for c in cells]
            continue
        if set(line.strip()) <= set("|-: "):
            continue
        row = dict(zip(header, cells))
        where = "%s:%d" % (where_base, n + 1)
        key = row.get("screen_key", "")
        if key and "{{" not in key and key in active_keys:
            f.add("HIGH", "registry-removed-and-active", where,
                  "screen_key %r is in Removed From Scope and in Active Screens (line %d): "
                  "it is dropped or it is active, not both" % (key, active_keys[key]))
        status = row.get("status when dropped", "")
        # One status, or `<back-end> / <front-end>` when the two tracks differed.
        parts = [part.strip("*` ") for part in status.split("/")]
        if status and "{{" not in status and (len(parts) > 2 or any(part not in REGISTRY_STATUSES for part in parts)):
            f.add("MEDIUM", "registry-status-unknown", where,
                  "status when dropped is %r: one status of the vocabulary, or two separated by `/`" % status)


# ----------------------------------------------------------- checklist checks

MODULE_TABLE_ROW = re.compile(r"^\|\s*`([A-Za-z_][A-Za-z0-9_]*)`\s*\|", re.M)
EVIDENCE_KEYS = ("EVIDENCE_CODE_DIR", "EVIDENCE_UI_DIR", "EVIDENCE_OUTPUT_DIR",
                 "EVIDENCE_INTERVIEW_DIR", "EVIDENCE_DOCUMENT_DIR")
# Keys a stage cannot run without: `n/a` here does not mean "does not apply", it means the
# stage that reads it ends blocked on every screen. The template marks the same rows.
REQUIRED_KEYS = {
    "AK_RUN_DIR": "Stage 1 is computed from the extraction's registers",
    "BACKEND_ROOT": "Stage 3a writes under it",
    "API_PREFIX": "every endpoint mounts under it",
    "LINT_CMD": "it closes Stage 3a",
    "TEST_CMD": "it closes Stage 4a",
    "FRONTEND_ROOT": "Stage 3b writes under it",
    "FE_LINT_CMD": "it closes Stage 3b",
    "FE_E2E_TEST_CMD": "it closes Stage 4b",
}


def config_value(config_text: str, key: str) -> str:
    m = re.search(r"^\|\s*`%s`\s*\|([^|]*)\|" % re.escape(key), config_text, re.M)
    return m.group(1).strip().strip("`").strip() if m else ""


def _not_applicable(value: str) -> bool:
    return not value or value.lower().startswith("n/a") or value.startswith("{{")


def _resolve(value: str, base: str) -> str:
    return value if os.path.isabs(value) else os.path.join(base, value)


def check_checklist(f: Findings, docs_dir: str, config_path: str, registry_path: str,
                    source_dir: str | None) -> None:
    """The readable half of PROJECT_CONFIG's Validation Checklist.

    The checklist used to be handed to the developer after bootstrap and read by nobody:
    a project was bootstrapped with two modules that did not exist as Django apps and
    stayed that way until the first screen's Stage 1 tripped over them. Running the lint
    and test commands is the bootstrap's own step; these are the items a file read can
    settle.
    """
    cfg = read(config_path)
    where = rel(config_path, docs_dir)
    base = source_dir or os.path.dirname(os.path.abspath(docs_dir))

    for key, why in REQUIRED_KEYS.items():
        value = config_value(cfg, key)
        if value.lower().startswith("n/a"):
            f.add("HIGH", "checklist-required-na", where,
                  "%s is `n/a`, but %s; set it up before the first screen" % (key, why))

    backend_root = config_value(cfg, "BACKEND_ROOT")
    block = cfg.split("### Modules", 1)[1].split("\n#", 1)[0] if "### Modules" in cfg else ""
    modules = [m for m in MODULE_TABLE_ROW.findall(block) if m.lower() != "module"]
    if not _not_applicable(backend_root):
        for module in modules:
            if not os.path.isdir(os.path.join(_resolve(backend_root, base), module)):
                f.add("MEDIUM", "checklist-module-missing", where,
                      "module `%s` in section 3 has no directory under %s; create the app before "
                      "its first screen is planned" % (module, backend_root))

    for key in EVIDENCE_KEYS + ("AK_RUN_DIR",):
        value = config_value(cfg, key)
        if _not_applicable(value):
            continue
        path = _resolve(value, base)
        if not os.path.isdir(path):
            f.add("HIGH" if key == "AK_RUN_DIR" else "MEDIUM", "checklist-evidence-missing", where,
                  "%s points at %s, which does not exist" % (key, value))
        elif key != "AK_RUN_DIR" and not any(files for _d, _s, files in os.walk(path)):
            f.add("MEDIUM", "checklist-evidence-missing", where,
                  "%s points at %s, which holds no file" % (key, value))

    for key in ("FE_PATTERN_DOCS", "UI_DESIGN_DOC"):
        value = config_value(cfg, key)
        if _not_applicable(value):
            continue
        for name in (n.strip().strip("`") for n in value.split(",")):
            if name and not os.path.isfile(_resolve(name, base)):
                f.add("MEDIUM", "checklist-doc-missing", where,
                      "%s names %s, which does not exist; the frontend stages read it" % (key, name))

    if os.path.isfile(registry_path):
        text = read(registry_path)
        active = text.split("## Active Screens", 1)[1].split("\n## ", 1)[0] if "## Active Screens" in text else ""
        rows = [line for line in active.split("\n")
                if re.match(r"^\|\s*\d+\s*\|\s*`?[^`|{\s]", line)]
        if not rows:
            f.add("MEDIUM", "checklist-registry-empty", rel(registry_path, docs_dir),
                  "Active Screens holds no screen row; seed it with bootstrap Step 3 or add rows by hand")


CONFIG_SECTION = re.compile(r"^##\s+(?:\d+\.\s*)?(.+?)\s*$", re.M)


def check_config_sections(f: Findings, docs_dir: str, plugin_dir: str, config_path: str) -> None:
    """A section of the template's PROJECT_CONFIG that the project's copy lacks.

    A project bootstrapped before a release that added a section never gets it: an upgrade copies no
    template. A project upgraded past the release that added Standing Permissions had no such section,
    so the run asked before its first legacy capture with no row to write the answer in. Sections are
    matched by title, so a renumbered one is not reported."""
    template = os.path.join(plugin_dir, "templates", "PROJECT_CONFIG.md")
    if not os.path.isfile(template):
        return
    have = {t.strip().lower() for t in CONFIG_SECTION.findall(read(config_path))}
    for title in CONFIG_SECTION.findall(read(template)):
        if title.strip().lower() not in have:
            f.add("MEDIUM", "config-section-missing", rel(config_path, docs_dir),
                  "section `%s` of the plugin's templates/PROJECT_CONFIG.md is not here; copy it from the "
                  "template and fill it in (a project upgraded past the release that added it has none)" % title)


# -------------------------------------------------------------- layout checks


def check_layout(f: Findings, docs_dir: str) -> None:
    per_screen = os.path.isdir(os.path.join(docs_dir, sp.SCREENS))   # the new layout: one folder per screen
    for folder in ARTIFACT_FOLDERS:
        path = os.path.join(docs_dir, folder)
        if not os.path.isdir(path):
            if not per_screen:
                f.add("HIGH", "missing-folder", folder, "per-screen artifact folder is absent")
        elif not os.path.isfile(os.path.join(path, "README.md")):
            f.add("MEDIUM", "missing-readme", folder + "/", "folder has no README.md agent prompt")


# --------------------------------------------------------------------- runner


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Validate a modernization project's documentation set.")
    ap.add_argument("--docs-dir", "--docs", dest="docs_dir", required=True,
                    help="the project's per-screen artifact directory")
    ap.add_argument("--ak", "--queue", dest="ak", default="",
                    help="the extraction folder (AK_RUN_DIR); a citation of a document that lives there is "
                    "resolved there, not reported as dangling. Default: the AK_RUN_DIR environment variable")
    ap.add_argument("--plugin-dir", default="",
                    help="the plugin's `modernize` folder or the plugin root, to learn which config keys are "
                    "consumed and where the pipeline manuals are. Default: the plugin this script belongs to")
    ap.add_argument("--source-dir", default="",
                    help="the project repository's root, to resolve issue citations, anchors and the config's "
                    "relative paths. Default: the folder holding the docs directory")
    ap.add_argument("--report", default="", help="where to write the UTF-8 report (default: stdout only)")
    args = ap.parse_args(argv)

    docs = args.docs_dir
    if not os.path.isdir(docs):
        sys.stderr.write("cannot run: --docs-dir %s is not a directory\n" % docs)
        return 2
    config_path = os.path.join(docs, "PROJECT_CONFIG.md")
    plugin_dir = modernize_dir(args.plugin_dir)
    ak_dir = sd.resolve_run_dir(args.ak) or sd.run_dir_from_environment()
    if ak_dir is None and os.path.isfile(config_path):
        # The project's own AK_RUN_DIR: without it every `output/...` citation of an extraction
        # document kept outside the repository was reported as dangling.
        value = config_value(read(config_path), "AK_RUN_DIR")
        if not _not_applicable(value):
            ak_dir = Path(_resolve(value, args.source_dir or os.path.dirname(os.path.abspath(docs))))
    ak_root = str(ak_dir) if ak_dir is not None and ak_dir.is_dir() else ""

    f = Findings()
    ignored_paths = {args.report} if args.report else set()
    if os.path.isfile(config_path):
        check_config(f, docs, plugin_dir, config_path, ignored_paths)
    else:
        f.add("HIGH", "missing-config", "PROJECT_CONFIG.md",
              "not found in the docs directory; every stage reads it")

    check_placeholders_in_instance(f, docs, ignored_paths)
    check_dangling_doc_refs(
        f,
        docs,
        [args.source_dir, os.path.dirname(os.path.abspath(docs)), plugin_dir, ak_root],
        ignored_paths,
    )
    check_layout(f, docs)

    issues_path = os.path.join(docs, "Known_Issues.md")
    if os.path.isfile(issues_path):
        check_issues(f, docs, issues_path, args.source_dir or None, plugin_dir)
    else:
        f.add("MEDIUM", "missing-issue-log", "Known_Issues.md", "cross-screen issue log is absent")

    dependencies_path = os.path.join(docs, DEPENDENCIES)
    if os.path.isfile(dependencies_path):
        check_dependencies(f, docs, dependencies_path, dependency_states())

    registry_path = os.path.join(docs, "Screens_Registry.md")
    if os.path.isfile(registry_path):
        check_registry(f, docs, registry_path)
    else:
        f.add("HIGH", "missing-registry", "Screens_Registry.md",
              "the single source of truth for screen identity is absent")

    if os.path.isfile(config_path):
        check_checklist(f, docs, config_path, registry_path, args.source_dir or None)
        check_config_sections(f, docs, plugin_dir, config_path)

    lines = ["# validate-docs report", "", "Audience: record. The agent that fixes the docs reads it.", "",
             "docs-dir: %s" % docs, ""]
    if not len(f):
        lines.append("No findings.")
    else:
        counts: dict[str, int] = {}
        for sev, kind, where, detail in f.sorted_rows():
            counts[sev] = counts.get(sev, 0) + 1
        lines.append("| Severity | Kind | Where | Detail |")
        lines.append("|---|---|---|---|")
        for sev, kind, where, detail in f.sorted_rows():
            lines.append("| %s | %s | %s | %s |" % (sev, kind, where, detail.replace("|", "\\|")))
        lines.append("")
        lines.append("Totals: " + ", ".join("%s %d" % (s, counts[s]) for s in ("HIGH", "MEDIUM", "LOW") if s in counts))

    report = "\n".join(lines) + "\n"
    if args.report:
        io.open(args.report, "w", encoding="utf-8", newline="\n").write(report)

    # ASCII-only console summary: a cp932 console must not turn a pass into a crash
    counts = {}
    for sev, _, _, _ in f.rows:
        counts[sev] = counts.get(sev, 0) + 1
    if not len(f):
        sys.stdout.write("validate-docs: clean (0 findings)\n")
    else:
        sys.stdout.write("validate-docs: %d findings (%s)\n" % (
            len(f), ", ".join("%s=%d" % (s, counts[s]) for s in ("HIGH", "MEDIUM", "LOW") if s in counts)))
        for sev, kind, where, _ in f.sorted_rows()[:40]:
            sys.stdout.write("  %-6s %-24s %s\n" % (sev, kind, where))
        if len(f) > 40:
            sys.stdout.write("  ... %d more; see the report file\n" % (len(f) - 40))
    if args.report:
        sys.stdout.write("report: %s\n" % args.report)
    return 1 if len(f) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
