#!/usr/bin/env python3
"""Generate the exhaustive catalogues: every table, every screen, every query.

A phase document is a narrative - it says what matters and why. Measured against the
bundle, one project's narratives named 20 of 118 tables, 4 of 328 distinct column names, 22
of 51 forms and 5 of 77 queries. That is not a writing failure; a narrative that
listed 1,055 columns would stop being one.

The reference set answers this with a companion document. `A01_Table_Definitions.md`
is 83 KB - the second largest file in that set - and holds every table with every
column. Its Phase 1 narrative is the *shortest* phase document in the set precisely
because the enumeration lives beside it. The kit had no counterpart at all.

These catalogues are generated, never written, and that is the point. Three wrong
counts in one session (QA18, QA18a, E-06) were all the same mistake: a set counted
by one key and then described from a subset of it. Writing 118 rows by hand is that
mistake with more chances to make it. Generated from the bundle, a catalogue is right
by construction and stays right when the bundle is re-acquired.

Three files, one per phase that has an inventory:

    <APP>_DataCatalogue.md     every table, every column, every index      Phase 1
    <APP>_ScreenCatalogue.md   every form and report, what each binds to   Phase 2
    <APP>_LogicCatalogue.md    every query and module, what each does      Phase 3

Columns the evidence cannot fill are present and marked, not omitted. A catalogue
carrying 118 rows with an empty business-role column states the cost of the missing
documents once per row, which is a far harder thing to overlook than one sentence at
the end of a phase document - and it is the file the migration team fills in, which is
what the reference set's conversion table actually is.
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "contracts"))

import bilingual as bilingual_contract  # noqa: E402
import export_completeness as completeness_contract  # noqa: E402
import feed_samples as feeds_contract  # noqa: E402
import link_targets as link_contract  # noqa: E402
import meanings as meanings_contract  # noqa: E402
import screen_behaviour as behaviour_contract  # noqa: E402
import sql_relationships as sql_contract  # noqa: E402
import wireframe as wireframe_contract  # noqa: E402
import workspace as workspace_contract  # noqa: E402

# What a cell says when the evidence class that would fill it was not supplied. One
# spelling, so a reader learns it once and a grep finds every instance.
NEEDS_DOC = "_needs DOCUMENT_"
NEEDS_INTERVIEW = "_needs INTERVIEW_"
NEEDS_DECISION = "_design decision_"
NOT_EXTRACTED = "_not extracted_"


# The deriver slugifies node ids (`table_data_4a6c58e8_c_0ddcf6d8`), so a catalogue
# cannot build one from a name. It maps back through the node list instead: each node
# carries its real `label` and a `source_file` prefixed with the database id.
#
# The first version of this file guessed the id format as `{database}:{kind}:{name}`.
# Every lookup missed, so every object read "referenced by 0" and the unreferenced
# list claimed all 118 - against 37 that Phase 2 had established. A miss in a dict is
# silent, which is the third time that shape has cost something in this kit.
NODE_KIND = {"table": "table", "query": "query", "form": "form", "report": "report",
             "module": "module", "macro": "macro"}


def reference_counts(derived: dict | None) -> dict[tuple[str, str, str], int]:
    """How many edges point at each (database, kind, label)."""
    if not derived:
        return {}
    identity: dict[str, tuple[str, str, str]] = {}
    for node in derived.get("nodes") or []:
        node_id, label = node.get("id") or "", node.get("label") or ""
        source = node.get("source_file") or ""
        database = source.split(":", 1)[0] if ":" in source else ""
        kind = next((v for k, v in NODE_KIND.items() if node_id.startswith(k + "_")), "")
        if node_id and label and kind:
            identity[node_id] = (database, kind, label)
    counts: dict[tuple[str, str, str], int] = defaultdict(int)
    for edge in derived.get("edges") or []:
        key = identity.get(str(edge.get("target") or ""))
        if key:
            counts[key] += 1
    return counts


# `metadata.returns_records` is True even for an UPDATE, so it cannot separate a read
# from a write - the first version of this file trusted it and reported "0 of 79
# queries write" for a database with four writers, one of which multiplies a quantity.
# The verb comes from the SQL the bundle stores beside the inventory.
SQL_VERB = re.compile(
    r"^\s*(?:PARAMETERS[^;]*;\s*)?(SELECT|UPDATE|INSERT|DELETE|TRANSFORM)\b",
    re.IGNORECASE | re.DOTALL,
)


def query_verb(bundle: Path, query: dict) -> str:
    """The statement a saved query actually is, read from its SQL."""
    relative = query.get("path")
    if not relative:
        return "_no SQL in bundle_"
    text = ""
    for candidate in (bundle / "code" / "access-sql" / relative,
                      bundle / "code" / "sql-server" / relative):
        if candidate.is_file():
            for encoding in ("utf-8-sig", "utf-8", "cp932"):
                try:
                    text = candidate.read_text(encoding=encoding)
                    break
                except (UnicodeDecodeError, OSError):
                    continue
            break
    if not text:
        return "_no SQL in bundle_"
    match = SQL_VERB.search(text)
    if not match:
        return "_unrecognised_"
    # A make-table query begins with SELECT and writes: it creates or replaces its
    # target. Read by its first word alone it was counted as a read.
    if match.group(1).upper() == "SELECT" and sql_contract.make_table_target(text):
        return MAKE_TABLE
    return match.group(1).upper()


MAKE_TABLE = "SELECT INTO"
WRITE_VERBS = {"UPDATE", "INSERT", "DELETE", MAKE_TABLE}


def read_bundle_text(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp932"):
        try:
            return path.read_text(encoding=encoding)
        except (UnicodeDecodeError, OSError):
            continue
    return ""


def sql_sources(bundle: Path, facts_dir: Path) -> dict[str, str]:
    """Every complete SQL statement the acquisition holds, labelled by where it is.

    Saved queries and screen record sources. VBA is deliberately excluded: its SQL is
    built by string concatenation, so a scan of it would report fragments as if they
    were statements.
    """
    sources: dict[str, str] = {}
    for query in rows_of(read_json(bundle / "code" / "access-sql" / "inventory.json")):
        relative = query.get("path")
        if relative:
            sources[f"query {query.get('name', '')}"] = read_bundle_text(
                bundle / "code" / "access-sql" / relative)
    for path in sorted(facts_dir.glob("*.md")) if facts_dir.is_dir() else []:
        fact = parse_fact(read_bundle_text(path))
        if fact and fact.get("record_source"):
            sources[f"{fact['kind']} {fact['name']}"] = str(fact["record_source"])
    return sources


def analyse_sql(bundle: Path, facts_dir: Path) -> Any:
    tables = {r.get("name", "") for r in rows_of(
        read_json(bundle / "databases" / "tables.json"))}
    queries = {r.get("name", "") for r in rows_of(
        read_json(bundle / "code" / "access-sql" / "inventory.json"))}
    return sql_contract.analyse(sql_sources(bundle, facts_dir), tables, queries)


def code_sources(space: Any, bundle: Path, facts_dir: Path) -> dict[str, str]:
    """Every text a write could be hiding in: query SQL, and the VBA of each object.

    Screen record sources are not enough here. In this application family every write
    performed in normal operation is in VBA - the four saved queries that write are
    manual leftovers - so the module, form and report definition text is where the
    writers are.
    """
    sources = dict(sql_sources(bundle, facts_dir))
    staging = space.staging_root()
    if staging.is_dir():
        for kind, label in (("vba", "module"), ("forms", "form"), ("reports", "report"),
                            ("macros", "macro")):
            for path in sorted(staging.glob(f"*/*/{kind}/*.txt")):
                sources[f"{label} {path.stem}"] = read_bundle_text(path)
    return sources


class Naming:
    """Renders every production name with its English proposal beside it."""

    def __init__(self, package: Path, glossary: Path) -> None:
        self.terms = bilingual_contract.load_terms(package, glossary)
        self.accepted = bilingual_contract.load_accepted(glossary)
        self.sections = bilingual_contract.load_accepted_sections(glossary)
        self._cache: dict[str, Any] = {}

    def of(self, name: str) -> Any:
        if name not in self._cache:
            self._cache[name] = bilingual_contract.compose(
                name, self.terms, self.accepted)
        return self._cache[name]

    def render(self, name: str) -> str:
        """`商品コード (product_cd?)` - the `?` marks a proposal nobody has accepted."""
        return self.of(name).bilingual()

    def english(self, name: str, kind: str = "") -> str:
        """`kind` is the glossary section of the object printed (`tables`, `columns`,
        `screens`, `queries`, `modules`); a name accepted there wins, so a form and the
        table it shows can carry different English names."""
        accepted = self.sections.get(kind, {}).get(name) if kind else None
        if accepted:
            return f"`{accepted}`"
        rendered = self.of(name)
        if not rendered.english:
            return "_no term matched_"
        # No marker. The column header says these are proposals, and the glossary
        # records which are accepted; a `?` on almost every row said nothing.
        partial = "" if rendered.is_complete else " _partial_"
        return f"`{rendered.english}`{partial}"

    def stats(self) -> dict[str, int]:
        complete = sum(1 for r in self._cache.values() if r.is_complete)
        accepted = sum(1 for r in self._cache.values() if r.accepted)
        return {"names": len(self._cache), "complete": complete, "accepted": accepted}


def load_types() -> dict[int, dict[str, str]]:
    import yaml

    spec = PACKAGE / "specifications" / "dao-field-types.yaml"
    data = yaml.safe_load(spec.read_text(encoding="utf-8")) or {}
    return {int(k): v for k, v in (data.get("types") or {}).items()}


def read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def rows_of(data: Any) -> list[dict]:
    """The list inside a bundle file, whatever the file calls it."""
    if data is None:
        return []
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    for value in data.values():
        if isinstance(value, list) and value and isinstance(value[0], dict):
            return value
    return []


def escape(text: Any) -> str:
    """A production name may contain a pipe, which would break the table it sits in."""
    return str(text if text is not None else "").replace("|", "\\|").replace("\n", " ")


def declared_type(field: dict, types: dict[int, dict[str, str]]) -> tuple[str, str]:
    code = field.get("type")
    entry = types.get(code) if isinstance(code, int) else None
    if entry is None:
        return f"_unknown DAO type {code}_", ""
    name = entry.get("access_type", entry.get("dao_constant", str(code)))
    size = field.get("size")
    if entry.get("dao_constant") in ("dbText", "dbChar") and size:
        return f"{name}({size})", entry.get("dao_constant", "")
    return name, entry.get("dao_constant", "")


def table_meaning(meaning: Any, name: str) -> str:
    """A recorded meaning, or the marker saying what would fill it."""
    entry = meaning.table(name)
    if entry is None:
        return NEEDS_DOC
    role = f"**{escape(entry.role)}** — " if entry.role else ""
    return role + escape(entry.cite())


def column_meaning(meaning: Any, table: str, column: str) -> str:
    entry = meaning.column(table, column)
    return escape(entry.cite()) if entry else NEEDS_DOC


def boundary_meaning(meaning: Any, name: str) -> str:
    """What a file crossing the boundary is for. The table had no column for it.

    It carried the path, the direction and the declared format - everything a
    declaration states, and nothing about who sends the file, how often, or what
    happens when it does not arrive. Those are USAGE and INTENT claims, so the column
    reads the marker until a document or an interview fills it.
    """
    entry = meaning.boundary(name)
    return escape(entry.cite()) if entry else NEEDS_DOC


def screen_meaning(meaning: Any, kind: str, name: str) -> str:
    """What a form or report is for. Hard-coded to the marker until 2.10.

    Tables and columns could be filled from `meanings.yaml` since that file existed;
    screens could not, so every row of this catalogue's `Business purpose` column read
    `_needs DOCUMENT_` whatever anybody recorded. A column that cannot change is not a
    gap being reported, it is a gap being asserted.
    """
    entry = meaning.screen(kind, name)
    return escape(entry.cite()) if entry else NEEDS_DOC


def target_proposal(field: dict, types: dict[int, dict[str, str]]) -> str:
    """A proposed target type, carrying the declared size and nothing else.

    A text size is declared in **characters**, and a per-row byte figure used to be
    printed beside it. The operator removed it on 2026-09-13, having seen it on 108
    rows: the replacement's target is PostgreSQL, which sizes `varchar(n)` in
    characters, so `n` carries over unchanged and the annotation was noise on every
    row it appeared on.

    The trap it warned about is real and did not go away - SQL Server `varchar(n)` and
    Oracle's default `VARCHAR2(n)` size in bytes, where a CP932 column re-declared at
    its character count truncates real Japanese data. That belongs in the one place a
    target type is actually chosen, so the catalogue legend states it once for the set
    instead of repeating a number on every text column.
    """
    entry = types.get(field.get("type")) if isinstance(field.get("type"), int) else None
    if entry is None:
        return NEEDS_DECISION
    hint = str(entry.get("target_hint", "")).strip()
    if not hint:
        return NEEDS_DECISION
    size = field.get("size")
    if "size" in hint and size:
        hint = hint.replace("size", str(size))
    # No marker, for the same reason the English names carry none: a `?` on all 1,055
    # rows is wallpaper. The column heading and the legend say these are proposals.
    return hint


def _connection_summary(linked: list[dict[str, Any]]) -> list[str]:
    """What this application connects to, one row per target rather than per link.

    A41: the bundle section named for this - `interfaces/connections.redacted.json` -
    was created as an adapter bucket, written out, and appended to by nothing, so it
    answered `[]` for an application holding three ODBC links to two SQL Server
    databases. Derived from the links here for the same reason it is derived during
    assembly: one rule, two readers, no drift.
    """
    connections = link_contract.connections(linked)
    if not connections:
        return []
    reachable = [row for row in connections if row["unreadable_link_count"] < row["link_count"]]
    out = ["", f"## Connections ({len(connections)})", "",
           f"Distinct targets behind {len(linked)} links. "
           f"{len(reachable)} of {len(connections)} answered at least one link; a target "
           "that answered none is a path this application still names and no longer "
           "reaches.", "",
           "| Target | Kind | Links | Duplicate links | Unreadable links | Source tables | Named by |",
           "|---|---|---:|---:|---:|---:|---|"]
    for row in connections:
        target = row["database"] or row["target"]
        kind = row["kind"] if not row["dsn"] else f"{row['kind']} `{escape(row['dsn'])}`"
        out.append(
            f"| `{escape(target)}` | {kind} | {row['link_count']} | "
            f"{row['autonumbered_duplicate_link_count']} | {row['unreadable_link_count']} | "
            f"{len(row['source_tables'])} | {', '.join(escape(d) for d in row['linked_from'])} |"
        )
    return out


def _source_table_cell(table: dict[str, Any]) -> str:
    """What a link points at, and whether Access chose its name.

    A duplicate is marked rather than removed. The row is a real object in the
    database, and a reader who has just been told 188 objects are 35 tables needs to
    see which 153 rows account for the difference.
    """
    connect = link_contract.field(table, "connect")
    if not connect:
        return "—"
    name = str(table.get("name") or "")
    source = link_contract.field(table, "source_table_name")
    if not source:
        return NOT_EXTRACTED
    if link_contract.is_autonumbered_duplicate(name, source):
        return f"`{escape(source)}` **dup**"
    return f"`{escape(source)}`"


def _table_reconciliation(tables: list[dict[str, Any]]) -> list[str]:
    """Objects to tables, per database, with the step that is not the kit's to take.

    Two totals, because the gap between them is an open question about the estate and
    not a rounding choice: the same backend is linked by drive letter and by UNC, and
    under two generations of filename. Collapsing those is a judgement, so both
    readings are given and the aliases are named.
    """
    summary = link_contract.summarise(tables)
    out = [
        f"{len(tables)} table objects across {len(summary)} "
        f"{'database' if len(summary) == 1 else 'databases'}. An object is not a table: "
        "a table linked twice is two objects, and a table in a backend is also an object "
        "in every frontend that links it.",
        "",
        # Deliberately not summed. Adding the rows would decide the question the last
        # paragraph of this section refuses to decide - on one project the sum read 56-103,
        # because 20 of the backend's 21 tables are also the frontend's link targets,
        # and whether the supplied backend is the database those links name is not a
        # fact in a connect string. Per database is the largest true statement here.
        "Per database, because summing these rows would answer the question at the end "
        "of this section:",
        "",
        "| Database | Objects | Local | Links | Auto-numbered duplicate links | "
        "Distinct source tables | Tables (targets are copies) | Tables (targets are distinct) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summary:
        out.append(
            f"| {escape(row['database_id'])} | {row['table_objects']} | "
            f"{row['local_tables']} | {row['link_objects']} | "
            f"{row['autonumbered_duplicate_links']} | "
            f"{row['distinct_source_table_names']} | "
            f"{row['tables_if_targets_are_copies']} | "
            f"{row['tables_if_targets_are_distinct']} |"
        )
    duplicates = sum(row["autonumbered_duplicate_links"] for row in summary)
    if duplicates:
        out += [
            "",
            f"{duplicates} links are named `<source table><digits>`, which is how Access "
            "names a link when the name it wants is taken. They are marked **dup** in the "
            "list below. A link whose source table itself carries digits is not one of "
            "them - the two names are compared, not the suffix guessed.",
        ]
    aliases = link_contract.unresolved_aliases(
        [table for table in tables if link_contract.field(table, "connect")]
    )
    if aliases:
        out += [
            "",
            f"**{len(aliases)} source tables are reached through more than one target.** "
            "Whether two paths are one database cannot be read from a connect string, and "
            "for ODBC it cannot be read at all, a DSN being a client-side alias. That is "
            "the difference between the two totals above, and it needs an answer from "
            f"whoever owns the estate: {NEEDS_DECISION}.",
        ]
    return out + [""]


def _column_list(columns: tuple[str, ...]) -> str:
    """One backticked column for a single-column join; a bracketed list for a composite one."""
    rendered = ", ".join(f"`{escape(column)}`" for column in columns)
    return f"({rendered})" if len(columns) > 1 else rendered


def referenced_side(table: str, column: str, relationships: list,
                    key_fields: dict[tuple[str, str], dict[str, list[str]]],
                    ) -> str | None:
    """Why `table` is only the referencing side of its joins on `column`, or None.

    A join has a referencing side and a referenced side, and only the referenced side's
    column is a key. §2.2 flagged both, so an order table's store-code column joined to
    the store master read "a key is expected here" (A109). The SQL does not say which
    side is which, so two signals decide it, and either is enough:

      - the other side's columns are declared as its primary key or a unique index;
      - the other side is joined on those columns by more tables than this one is on
        `column`. A master is what several tables point at; the tables pointing at it
        join to it alone.

    `table` is the referencing side only when every join it makes on `column` reads that
    way. Otherwise - two tables joined to each other and nothing else, say - both stay
    plausible keys and the caller keeps flagging them.
    """
    def sides(relationship: Any) -> list[tuple[str, str, str, tuple[str, ...]]]:
        return [(relationship.left_table, relationship.left_column,
                 relationship.right_table, relationship.right_columns),
                (relationship.right_table, relationship.right_column,
                 relationship.left_table, relationship.left_columns)]

    partners: dict[tuple[str, str], set[str]] = defaultdict(set)
    for relationship in relationships:
        for mine, my_columns, other, _ in sides(relationship):
            partners[(mine, my_columns)].add(other)

    def declared_key(name: str, columns: tuple[str, ...]) -> bool:
        # `unique` pools the fields of every unique index, so only a single column can
        # be matched against it; a primary key is matched as the whole column set.
        wanted = set(columns)
        return any(wanted == set(keys["primary"])
                   or (len(wanted) == 1 and wanted <= set(keys["unique"]))
                   for (_, keyed), keys in list(key_fields.items()) if keyed == name)

    reasons: set[str] = set()
    for relationship in relationships:
        for mine, my_columns, other, other_columns in sides(relationship):
            if mine != table or my_columns != column or other == table:
                continue
            if declared_key(other, other_columns):
                reasons.add("a declared key")
            elif len(partners[(other, ", ".join(other_columns))]) > len(partners[(table, column)]):
                reasons.add("a column more tables join to")
            else:
                return None
    return " or ".join(sorted(reasons)) or None


def row_count_cells(bundle: Path) -> tuple[dict[tuple[str, str], str], set[str]]:
    """The `Rows at export` cell per (database, table), and the databases that were counted.

    Read from `databases/row-counts.json`, which only the export route writes. A count is
    DATA_STATE: what the table held when the export ran. It corroborates usage and never
    establishes a meaning, so the cell carries a number or a marker and nothing more.
    """
    cells: dict[tuple[str, str], str] = {}
    databases: set[str] = set()
    for row in rows_of(read_json(bundle / "databases" / "row-counts.json")):
        database = str(row.get("database_id", ""))
        databases.add(database)
        key = (database, str(row.get("table", "")))
        rows = row.get("rows")
        if row.get("counted") and isinstance(rows, int) and not isinstance(rows, bool):
            cells[key] = "**empty**" if rows == 0 else f"{rows:,}"
        else:
            cells[key] = "_not counted_"
    return cells, databases


def row_count_cell(cells: dict[tuple[str, str], str], counted: set[str],
                   key: tuple[str, str]) -> str:
    if key in cells:
        return cells[key]
    # A database that was counted but has no row for this table: the exporter lists every
    # table it saw, so this one was not counted. A database never counted: not collected.
    return "_not counted_" if key[0] in counted else "_not collected_"


def project_contexts(bundle: Path) -> list[dict[str, Any]]:
    """One record per database: startup options, AutoExec presence, VBA references.

    `databases/project-context.json`, written from the export's schema/project-context.json
    or from the live extraction's `project_context`. Absent from a bundle made before 2.34.
    """
    return sorted(rows_of(read_json(bundle / "databases" / "project-context.json")),
                  key=lambda row: str(row.get("database_id", "")))


def entry_points(bundle: Path) -> list[str]:
    """The screen catalogue's entry-point section: what Access opens before any code runs."""
    contexts = project_contexts(bundle)
    out = ["## Entry points", ""]
    if not contexts:
        return out + [
            "_not collected_: this bundle carries no `databases/project-context.json` (an "
            "export made before exporter 2.34, or an acquisition before kit 2.34), so the "
            "startup form and AutoExec presence are unknown, not absent.", ""]
    out += [
        "What Access opens on its own when the database starts: the form named by the "
        "database's `StartupForm` property, and a macro named `AutoExec`. Neither appears in "
        "any definition, which is why a startup form can sit in the unreferenced list below "
        "and still be the first screen every operator sees.",
        "",
        "| Database | Startup form | AutoExec macro | Database window shown |",
        "|---|---|---|---|",
    ]
    for context in contexts:
        startup = str(context.get("startup_form") or "")
        shown = context.get("startup_show_db_window")
        shown = "" if shown in (None, "") else str(shown)
        out.append(
            f"| {escape(context.get('database_id', ''))} | "
            f"{('`' + escape(startup) + '`') if startup else '**none declared**'} | "
            f"{'present' if context.get('autoexec_present') else 'absent'} | "
            f"{escape(shown) if shown else '—'} |")
    return out + [""]


def startup_forms(bundle: Path) -> set[tuple[str, str]]:
    return {(str(c.get("database_id", "")), str(c.get("startup_form")))
            for c in project_contexts(bundle) if c.get("startup_form")}


def vba_references(bundle: Path) -> list[str]:
    """The logic catalogue's dependency section: the libraries the VBA project references."""
    contexts = project_contexts(bundle)
    out = ["## VBA references", ""]
    if not contexts:
        return out + [
            "_not collected_: this bundle carries no `databases/project-context.json`, so "
            "the libraries the VBA project depends on are unknown, not absent.", ""]
    rows = [(str(c.get("database_id", "")), ref) for c in contexts
            for ref in (c.get("references") or []) if isinstance(ref, dict)]
    broken = [ref for _database, ref in rows if ref.get("broken")]
    out += [
        "Every library the VBA project references, as the Access host reported it. A "
        "**broken** reference is one the exporting machine could not resolve: code that "
        "calls into it does not compile there, and the rebuild has to replace what it "
        "provided. `Path` is the exporting machine's path, kept as evidence; it says nothing "
        "about where the library lives on another machine.",
        "",
        f"**{len(rows)} reference(s), {len(broken)} broken.**",
        "",
    ]
    if rows:
        out += ["| Database | Reference | Version | GUID | Broken | Path |",
                "|---|---|---|---|---|---|"]
        for database, ref in rows:
            out.append(
                f"| {escape(database)} | `{escape(ref.get('name', ''))}` | "
                f"{escape(ref.get('major', ''))}.{escape(ref.get('minor', ''))} | "
                f"{escape(ref.get('guid', '')) or '—'} | "
                f"{'**broken**' if ref.get('broken') else 'no'} | "
                f"{('`' + escape(ref.get('full_path')) + '`') if ref.get('full_path') else '—'} |")
        out.append("")
    without = [str(c.get("database_id", "")) for c in contexts if not c.get("references")]
    if without:
        out += [
            "_not collected_ for " + ", ".join(escape(d) for d in without) + ": only the "
            "Access host reads references (the live route's second tier, or the VBA "
            "exporter), and none were recorded for these databases.", ""]
    return out


def data_catalogue(app_id: str, bundle: Path, types: dict[int, dict[str, str]],
                   sql: Any, naming: Any, writes: Any, meaning: Any) -> str:
    tables = rows_of(read_json(bundle / "databases" / "tables.json"))
    fields = rows_of(read_json(bundle / "databases" / "fields.json"))
    indexes = rows_of(read_json(bundle / "databases" / "indexes.json"))
    relationships = rows_of(read_json(bundle / "databases" / "declared-relationships.json"))
    linked = link_contract.collapse(
        rows_of(read_json(bundle / "interfaces" / "linked-tables.json")))
    counts, counted_databases = row_count_cells(bundle)

    by_table: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for field in fields:
        by_table[(field.get("database_id", ""), field.get("table", ""))].append(field)

    key_fields: dict[tuple[str, str], dict[str, list[str]]] = defaultdict(
        lambda: {"primary": [], "unique": []}
    )
    index_names: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for index in indexes:
        key = (index.get("database_id", ""), index.get("table", ""))
        index_names[key].append(index)
        for name in index.get("fields") or []:
            if index.get("primary"):
                key_fields[key]["primary"].append(name)
            elif index.get("unique"):
                key_fields[key]["unique"].append(name)

    linked_by_name = {(r.get("database_id", ""), r.get("name", r.get("table", ""))): r
                      for r in linked}
    # The legend printed a database id and a sentence about SQL Server that were true of
    # one application and false of the next (A89). Both are now read from this bundle.
    example_database = min((t.get("database_id", "") for t in tables), default="") or "APP"
    odbc_targets = [row for row in link_contract.connections(linked) if row["kind"] == "odbc"]
    if odbc_targets:
        target_rule = (f"This application reaches {len(odbc_targets)} ODBC target(s), so "
                       "check the target's rule once before applying this column.")
    else:
        target_rule = ("This application reaches no ODBC target, so the rule that matters "
                       "is the one of the target you choose.")

    out: list[str] = [
        f"# {app_id} — Data Catalogue",
        "",
        "Audience: record. An agent reads it; a person looks a row up, not the whole file.",
        "",
        "Every table and every column, generated from the acquisition bundle. This is "
        "the exhaustive reference; the reasoning about what matters is in "
        "`Phase1_DataUnderstanding`.",
        "",
        "**Generated, not written.** Re-running `$ak catalogues` after a new "
        "acquisition reproduces it from the bundle, so a count here cannot drift from "
        "the databases it describes.",
        "",
        "## How to read this catalogue",
        "",
        "This catalogue has two detail tables. The production Japanese name is always the "
        "authoritative identifier; English values are proposals for cross-reference unless "
        "explicitly accepted in the glossary.",
        "",
        "### Table List columns",
        "",
        "| Column | Values shown | Meaning |",
        "|---|---|---|",
        "| `No.` | Positive integer | Generated display row number. It is not a permanent identifier and may change when the bundle changes. |",
        "| `Table (production name)` | Exact Japanese object name in backticks | Authoritative name extracted from Access. Keep it unchanged when referring to the legacy object. |",
        "| `English (proposed)` | Backticked alias, `_partial_`, `_no term matched_`, or blank | English cross-reference composed from the JP-to-EN dictionary. It is not a business meaning or replacement table name. `_partial_` means only part of the Japanese matched. `_no term matched_` means the object exists but no dictionary term matched; it is not a missing object. |",
        f"| `Database` | Database ID such as `{escape(example_database)}` | Acquisition-bundle identity of the database that contains this table object. It answers where the object was found, not which system owns the business meaning. |",
        "| `Linked` | `yes` or `no` | `yes` means the Access object is a link to another database or an ODBC target. `no` means it is a local table object in the database named by `Database`. |",
        "| `Source table` | Source name, sometimes qualified as `dbo.name`, `—`, or `_not extracted_` | The table name at the other end of a link. `—` means not applicable because the object is local; `_not extracted_` means the object is linked but the target table name was not captured. |",
        "| `Columns` | Non-negative integer | Number of column records extracted for this table object. It is a structural count, not a count of business fields confirmed by an owner. |",
        "| `Rows at export` | Integer, `**empty**`, `_not counted_` or `_not collected_` | "
        "The table's `Count(*)` when the export ran (evidence class DATA_STATE). It is the "
        "state of one copy at one moment: it corroborates whether a table is used and never "
        "establishes what it means, and `**empty**` is not proof that nothing writes it. "
        "`_not counted_` means the exporter saw the table and took no count (a linked table, "
        "by default); `_not collected_` means no count was taken for this database at all "
        "(the live extraction route takes none). |",
        "| `Primary key` | One or more backticked column names, or `**none**` | Primary-key fields declared by the database. `**none**` means no primary key was declared for that object; it does not prove that users never treat another field as a key. |",
        "| `Written by` | `N writer(s): ` and the kinds of write, or `no writer attributable` | Writes attributable to extracted SQL/code: `INSERT`, `UPDATE`, `DELETE`, `SELECT INTO` (a make-table query, which creates or replaces the table), `RECORDSET` (VBA opening the table, or a `SELECT` on it alone, as a DAO/ADO recordset and calling `.AddNew`, `.Edit` or `.Delete`; attributed to the procedure) and `TRANSFER` (a `DoCmd.Transfer*` call naming the table). `no writer attributable` means no writer was identified in the scanned evidence, not that the table is never written: a recordset opened on a built string is not attributed. |",
        "| `Business role` | Recorded meaning, `_needs DOCUMENT_`, or another evidence marker | Business meaning or usage status. A recorded meaning must have an authoritative source. In Phase 1, `_needs DOCUMENT_` is an intentional open state for meanings to be updated from Phase 2 screen evidence, Phase 3 logic evidence, and Phase 4 workflow evidence; it is not a defect. |",
        "",
        "### Column Detail columns",
        "",
        "| Column | Values shown | Meaning |",
        "|---|---|---|",
        "| `No.` | Positive integer | Generated display position within one table object; not a stable column identifier. |",
        "| `Column (production name)` | Exact Japanese column name in backticks | Authoritative column identifier extracted from Access. |",
        "| `English (proposed)` | Backticked alias, `_partial_`, or `_no term matched_` | Dictionary-based English cross-reference only. A name match does not establish the field's business meaning. |",
        "| `Type (current)` | Access/DAO declaration such as `Number (Long Integer)` or `Short Text(20)` | Type and declared size observed in the legacy database. Different tables may declare the same Japanese column differently. |",
        "| `Target type` | Proposed target type, `_design decision_`, or `_not extracted_` | "
        "Migration guidance from the DAO type specification, carrying the size Access "
        "declares. It is not a final target-schema decision. **A text size is declared "
        "in characters, not bytes.** `varchar(255)` carries over unchanged to "
        "PostgreSQL and MySQL, which also size in characters. On SQL Server `varchar` "
        "or Oracle's default `VARCHAR2`, which size in bytes, the same column needs up "
        "to three times that many bytes for CP932 Japanese text, and re-declaring it at "
        f"the character figure truncates real data. {target_rule} |",
        "| `PK` | `PK` or `—` | `PK` means this column participates in the declared primary key of this table object. `—` means it does not. |",
        "| `FK` | `—` or a future declared marker | Foreign-key status from extracted schema. `—` currently means no foreign key is declared in the acquired schema; application joins may still exist. |",
        "| `Required` | `yes` or `no` | Access field-required attribute observed during extraction. It is not the same as a business rule that rejects every blank input. |",
        "| `Business meaning` | Recorded meaning, `_needs DOCUMENT_`, `_needs INTERVIEW_`, or another marker | Human-confirmed meaning or the evidence gap preventing one. In Phase 1 it may remain intentionally open until Phases 2–4 add screen, logic, and workflow evidence; it must not be inferred from the English alias or data type alone. |",
        "",
        "### Status markers and special values",
        "",
        "| Marker or value | Meaning and required interpretation |",
        "|---|---|",
        f"| {NEEDS_DOC} | No authorized document, interview, or operator declaration has established the business meaning. Record a sourced decision in `input/decisions/meanings.yaml`; an entry without a source is ignored. |",
        "| `_needs INTERVIEW_` | The required stakeholder question has not produced an answer. |",
        f"| {NEEDS_DECISION} | A person's design choice, not an analysis result; record the decision with its author. |",
        "| `_not extracted_` | The acquisition does not carry the information; do not treat it as proof that the original system had no such value. |",
        "| `_no term matched_` | The Japanese production name is present, but no JP-to-EN dictionary term matched. Add a dictionary term or an accepted full-name mapping when known. |",
        "| `_partial_` | The generated English alias covers only part of the Japanese name. Complete it manually or extend the dictionary. |",
        "| `_design decision_` | A target-system design choice that must be made by an owner, not inferred from legacy schema. |",
        "| `—` | Not applicable or not present for that row. In the Table List, `Linked: no` plus `Source table: —` specifically identifies a local table. |",
        "| `**none**` | No primary key was declared for the table object. This is a schema observation, not proof of no operational key. |",
        "",
        "### Indexed abbreviated column names",
        "",
        "Some legacy tables use an abbreviated Japanese prefix followed by a sequence "
        "number instead of a descriptive field name. An accepted glossary prefix may "
        "produce an alias such as `<prefix>1` → `<english>_1`, and the numbered "
        "columns of a table inherit the prefix its own name carries. The number is "
        "an ordinal slot only: the alias identifies position and origin, but does not "
        "establish the business meaning of that column. `Business meaning` therefore "
        "remains evidence-controlled.",
        "",
    ]

    out += ["## 1. Table list", ""]
    # A39. `len(tables)` counts table *objects*, and on one project that was 209 against 35
    # tables - 153 of the objects being the same tables linked again under a name
    # Access numbered itself. The count was never wrong about objects; it was read as
    # a count of tables, by a reader with no way to tell the difference. So the
    # reconciliation is printed before the list, and neither figure is dropped.
    out += _table_reconciliation(tables)
    out += [
        "How to read the location columns: `Linked: yes` identifies an Access or ODBC "
        "link, and `Source table` names the table at the other end. `Linked: no` with "
        "`Source table: —` identifies a local table whose rows and definition are "
        "stored in the database named by `Database`; it comes from that database's "
        "table inventory in the acquisition bundle, not from an unrecorded external "
        "source.",
        "",
        "| No. | Table (production name) | English (proposed) | Database | Linked | "
        "Source table | Columns | Rows at export | Primary key | Written by | Business role |",
        "|---:|---|---|---|---|---|---:|---:|---|---|---|",
    ]
    for number, table in enumerate(sorted(tables, key=lambda t: (t.get("database_id", ""),
                                                                 t.get("name", ""))), 1):
        database, name = table.get("database_id", ""), table.get("name", "")
        key = (database, name)
        metadata = table.get("metadata") or {}
        is_linked = bool(metadata.get("linked")) or key in linked_by_name
        primary = key_fields[key]["primary"]
        out.append(
            f"| {number} | `{escape(name)}` | {naming.english(name, 'tables')} | "
            f"{escape(database)} | {'yes' if is_linked else 'no'} | "
            f"{_source_table_cell(table)} | {len(by_table[key])} | "
            f"{row_count_cell(counts, counted_databases, key)} | "
            f"{'`' + '`, `'.join(escape(p) for p in primary) + '`' if primary else '**none**'} | "
            f"{escape(writes.summary(name))} | {table_meaning(meaning, name)} |"
        )

    without_key = [t for t in tables
                   if not key_fields[(t.get("database_id", ""), t.get("name", ""))]["primary"]]
    out += [
        "",
        f"**{len(without_key)} of {len(tables)} table objects have no primary key.** A "
        "table with no key cannot be updated by key, and a migration has to invent one "
        "or accept duplicates.",
        "",
        "## 2. Declared relationships",
        "",
    ]
    if relationships:
        out += ["| From | To | Enforced |", "|---|---|---|"]
        for relationship in relationships:
            out.append(
                f"| `{escape(relationship.get('from'))}` | `{escape(relationship.get('to'))}` "
                f"| {escape(relationship.get('enforced', '—'))} |"
            )
    else:
        out += [
            "**None. Zero relationships are declared in any acquired database.**",
            "",
            "This is a finding about the application, not a gap in the extraction. "
            "Referential integrity is not enforced anywhere by the database engine, so "
            "every join in this system is a convention held in a query or in VBA, and "
            "a migration that adds foreign keys will find rows that violate them.",
            "",
            "**The SQL still knows.** Section 2.1 reads the joins the application "
            "actually performs. A declared constraint says what is permitted; a join "
            "says what is done, which for a migration is the more useful of the two - "
            "but it constrains nothing, so every row there is INFERRED.",
        ]

    out += ["", "### 2.1 Relationships inferred from real joins", ""]
    if not sql.relationships:
        out += ["No `JOIN ... ON` clause resolved to a pair of tables.", ""]
    else:
        covered = sql.tables_in_a_join
        composite = [r for r in sql.relationships if r.is_composite]
        out += [
            f"{len(sql.relationships)} distinct joins, from "
            f"{sql.sources_scanned} SQL statements - every saved query and every screen "
            "record source. Confidence is the number of places that perform the join: a "
            "pair joined in one place may be a mistake, a pair joined in five is how "
            "the application works.",
            "",
            f"**{len(composite)} of them are composite**: the condition matches several "
            "columns at once (`ON a.x = b.x AND a.y = b.y`), and the row lists them in "
            "order on both sides. Neither column alone identifies the row, so a composite "
            "join is one relationship on the column set, never one per column.",
            "",
            f"**Coverage: {len(covered)} of {len(tables)} table objects appear in a "
            "join at all.** The rest are joined only in VBA, whose SQL is built by "
            "string concatenation and cannot be read as statements, or are not joined. "
            "Absence from this table is not evidence that a table stands alone.",
            "",
            "| Table | Column | Table | Column | Joined in | Status |",
            "|---|---|---|---|---:|---|",
        ]
        for relationship in sql.relationships:
            out.append(
                f"| `{escape(relationship.left_table)}` | "
                f"{_column_list(relationship.left_columns)} | "
                f"`{escape(relationship.right_table)}` | "
                f"{_column_list(relationship.right_columns)} | "
                f"{relationship.occurrences} | "
                f"{'INFERRED, composite' if relationship.is_composite else 'INFERRED'} |"
            )
        if sql.unresolved_aliases:
            out += [
                "",
                "**Names a join used that resolve to nothing:**",
                "",
                "| Name | Times | |",
                "|---|---:|---|",
            ]
            for name, count in sql.unresolved_aliases.items():
                note = ("an alias whose `FROM` this reader could not bind"
                        if len(name) <= 3 else
                        "**exists nowhere** - see the Logic Catalogue")
                out.append(f"| `{escape(name)}` | {count} | {note} |")

    out += ["", "### 2.2 Candidate keys, where none is declared", ""]
    real_candidates = []
    for table_object in tables:
        database, name = table_object.get("database_id", ""), table_object.get("name", "")
        if key_fields[(database, name)]["primary"]:
            continue
        columns = sql.candidate_keys.get(name)
        if columns:
            real_candidates.append((database, name, columns))
    if not real_candidates:
        out += ["No unkeyed table is joined on any column, so nothing can be "
                "suggested here.", ""]
    else:
        out += [
            f"{len(real_candidates)} table objects have no declared primary key but are "
            "joined on a column, which is that column acting as a key in practice.",
            "",
            "A join has two sides, and only the referenced side's column is a key. A row "
            "reads `referencing side` where the other side of every join it makes on "
            "that column is the master: its columns are a declared key, or more tables "
            "join to them than this table joins to. A row still flagged is one where "
            "either side could be the key.",
            "",
            "**This cannot be confirmed from the evidence supplied.** Proving a column "
            "is unique requires rows, which means SAMPLE_DATA. A join tells you the "
            "column is used to identify a row; it does not tell you that it does so "
            "uniquely.",
            "",
            "| Table | Database | Joined on | Times | Reads as |",
            "|---|---|---|---:|---|",
        ]
        for database, name, columns in sorted(real_candidates):
            column, count = columns[0]
            points_at = referenced_side(name, column, sql.relationships, key_fields)
            reads = ("work table by naming convention - no key expected"
                     if sql_contract.is_work_table(name) else
                     f"referencing side - it joins to {points_at} (§2.1), so no key "
                     "is expected here"
                     if points_at else
                     "**a key is expected here and none is declared**")
            out.append(f"| `{escape(name)}` | {escape(database)} | "
                       f"`{escape(column)}` | {count} | {reads} |")

    out += ["", "## 3. Column detail", "",
            f"{len(fields)} columns across {len(by_table)} tables.", ""]
    for table in sorted(tables, key=lambda t: (t.get("database_id", ""), t.get("name", ""))):
        database, name = table.get("database_id", ""), table.get("name", "")
        key = (database, name)
        columns = by_table[key]
        out += [f"### `{escape(name)}`", "",
                f"- database: `{escape(database)}`",
                f"- columns: {len(columns)}"]
        metadata = table.get("metadata") or {}
        if metadata.get("connect"):
            out.append(f"- linked, connect: `{escape(metadata['connect'])}`")
        if metadata.get("source_table_name"):
            out.append(f"- source table: `{escape(metadata['source_table_name'])}`")
        for index in index_names[key]:
            kind = "primary key" if index.get("primary") else (
                "unique" if index.get("unique") else "index")
            out.append(f"- {kind} `{escape(index.get('name'))}`: "
                       f"`{'`, `'.join(escape(f) for f in index.get('fields') or [])}`")
        if not columns:
            out += ["", "_No column detail in the bundle for this object._", ""]
            continue
        out += ["",
                "| No. | Column (production name) | English (proposed) | Type (current) | "
                "Target type | PK | FK | Required | Business meaning |",
                "|---:|---|---|---|---|---|---|---|---|"]
        primary = set(key_fields[key]["primary"])
        for number, field in enumerate(columns, 1):
            column = field.get("name", "")
            type_text, _ = declared_type(field, types)
            out.append(
                f"| {number} | `{escape(column)}` | {naming.english(column, 'columns')} | "
                f"{escape(type_text)} | {target_proposal(field, types)} | "
                f"{'PK' if column in primary else '—'} | — | "
                f"{'yes' if field.get('required') else 'no'} | "
                f"{column_meaning(meaning, name, column)} |"
            )
        out.append("")

    # A column name used in several tables with several declared types is the finding
    # a catalogue exists to surface: it cannot be seen by reading one table, and it
    # decides whether a single target type is even possible.
    shapes: dict[str, set[tuple[Any, Any]]] = defaultdict(set)
    holders: dict[str, set[str]] = defaultdict(set)
    for field in fields:
        column = field.get("name", "")
        shapes[column].add((field.get("type"), field.get("size")))
        holders[column].add(field.get("table", ""))
    inconsistent = {c: s for c, s in shapes.items() if len(s) > 1}

    out += ["", "## 4. Columns whose declared type differs between tables", ""]
    if not inconsistent:
        out += ["Every column name carries one declared type everywhere it appears.", ""]
    else:
        out += [
            f"**{len(inconsistent)} of {len(shapes)} column names are declared with "
            "more than one type.**",
            "",
            "This cannot be seen by reading any single table, and it decides whether "
            "one target type is even possible. Where two of these are joined, the "
            "database is coercing on every comparison; where a migration picks one "
            "type, the other side stops fitting.",
            "",
            "| Column | Declared as | In tables |",
            "|---|---|---:|",
        ]
        def described(shape: tuple[Any, Any]) -> str:
            code, size = shape
            entry = types.get(code) if isinstance(code, int) else None
            if entry is None:
                return f"_unknown DAO type {code}_"
            label = str(entry.get("access_type", code))
            if entry.get("dao_constant") in ("dbText", "dbChar") and size:
                return f"{label}({size})"
            return label

        for column, shape_set in sorted(inconsistent.items(),
                                        key=lambda kv: (-len(kv[1]), kv[0])):
            rendered = ", ".join(sorted(described(s) for s in shape_set))
            out.append(f"| `{escape(column)}` {naming.english(column, 'columns')} | "
                       f"{escape(rendered)} | {len(holders[column])} |")
        worst = max(inconsistent.items(), key=lambda kv: len(kv[1]))
        out += [
            "",
            f"The widest is `{escape(worst[0])}`, declared "
            f"{len(worst[1])} different ways across {len(holders[worst[0]])} tables. "
            "A key that is a number in one table and text in another is not one key.",
        ]

    out += [
        "## 5. What a target type needs before it can be chosen",
        "",
        "The `Target type` column is deliberately unfilled. Two of these decide "
        "correctness rather than style:",
        "",
        "- **Short Text sizes are in characters, not bytes.** A column declared "
        "`Short Text(10)` accepts ten Japanese characters, which under CP932 occupy up "
        "to twenty bytes. A target column sized in bytes at 10 truncates real data.",
        "- **A Long Integer may or may not be an AutoNumber.** The two are the same DAO "
        "type and differ only in field attributes this extraction does not collect, so "
        "no row here claims either way.",
        "",
        "`specifications/dao-field-types.yaml` carries the constraint each type "
        "actually imposes, and names everything the extraction does not carry.",
    ]
    return "\n".join(out) + "\n"


def definition_headline(shapes: dict[tuple[str, str, str], dict]) -> str:
    """One sentence at the top, because a per-row cell is no help to a reader who is
    looking for something that is not there.

    A consumer trace returns *absence*, and absence from an incomplete corpus reads
    exactly like absence from a complete one. On one project that turned "one screen imports
    every inbound file" into "no screen imports any of them", and nothing in the output
    hinted that a form had been cut to a third of its length (backlog A15).
    """
    if not shapes:
        return ("**Definition-text completeness was not measured.** Run `$ak "
                "completeness`; until then an absence found in this corpus cannot be "
                "told from an absence in a complete one.")
    suspect = [key for key, entry in shapes.items()
               if definition_note(entry).startswith("**")]
    if not suspect:
        return (f"Definition text measured for {len(shapes)} object(s); none is "
                "unbalanced and the routes agree wherever both read one.")
    return (f"**{len(suspect)} of {len(shapes)} object(s) have a definition text that "
            "does not balance, or that the two acquisition routes read differently.** "
            "Content lost from the middle of a file leaves a clean ending, so this is "
            "the signal and the last line is not. Named in the `Definition text` "
            "column.")


def definition_shapes(space: Any) -> dict[tuple[str, str, str], dict]:
    """What `$ak completeness` recorded about each object's definition text.

    Read here because a figure nobody reads is not a signal. `check_export_completeness`
    writes `.ak/extracted/object-shapes.json` and, until now, nothing consumed it - so a
    reader tracing a screen's consumers over an incomplete corpus got absence with no
    way to tell it from absence over a complete one. One project's startup form sat in the
    workspace twice, at 1,642 lines and at 4,886, and the two handlers that import every
    inbound file begin past line 4,000. Backlog A15: the figure has to travel with the
    corpus.

    Missing file, unreadable file, or an object with no record all answer the same way -
    nothing to say - because a catalogue that fails to generate over a missing side file
    would trade one silence for a louder one.
    """
    try:
        record = read_json(space.extracted("object-shapes.json")) or {}
    except (OSError, ValueError):
        return {}
    shapes: dict[tuple[str, str, str], dict] = {}
    for entry in (record.get("objects") or {}).values():
        if not isinstance(entry, dict):
            continue
        key = (str(entry.get("database_id", "")), str(entry.get("kind", "")),
               str(entry.get("name", "")))
        shapes[key] = entry
    return shapes


def recorded_answers(space: Any) -> dict | None:
    """What `$ak interviews` recorded about the Q&A register, or None if it never ran.

    Read here because backlog A24 is about exactly this: `$ak samples` found a real
    contradiction on one project and left it in terminal output, where no document could state
    it and no citation could reach it. A register reading has the same problem and the
    same fix - the check writes `.ak/extracted/interview-register.json`, and this is
    the reader.

    Absent, unreadable, or empty all answer the same way, because a catalogue that
    refused to generate over a missing side file would trade one silence for a louder
    one.
    """
    try:
        record = read_json(space.extracted("interview-register.json")) or {}
    except (OSError, ValueError):
        return None
    return record if record.get("register") else None


def register_headline(record: dict | None) -> str:
    """One paragraph on what the recorded answers can be tied to, and what they cannot.

    The screen column is why this belongs in the Screen Catalogue rather than anywhere
    else: it is the only field in the register that joins an answer to a screen, and on
    the first real register it was empty in every row. Saying so is the point - an
    unanswerable question and an unasked one look identical from here otherwise.
    """
    if record is None:
        return ("**The Q&A register was not read.** Run `$ak interviews`; until then a "
                "screen with no recorded answer cannot be told from a screen whose "
                "answer nobody looked for.")
    register = record.get("register") or []
    findings = record.get("findings") or []
    with_screen = [row for row in register if str(row.get("screen") or "").strip()]
    unanswered = [f["id"] for f in findings if f.get("code") == "NOT_ANSWERED"]
    hollow = [f["id"] for f in findings if f.get("code") == "ANSWERED_WITHOUT_AN_ANSWER"]
    # Every figure says what it counts, and an id says it is a Q&A register ID. The line
    # read "2 recorded question(s) ... Still open: 7." and a reader could not tell that
    # the 7 was a question's ID rather than a count of seven (A109).
    def ids(values: list[str]) -> str:
        return ("Q&A ID " if len(values) == 1 else "Q&A IDs ") + ", ".join(values)

    parts = [f"The Q&A register records {len(register)} question(s); "
             f"{len(with_screen)} of them name a screen."]
    if not with_screen:
        parts.append("**None names a screen**, so no answer below can be attributed to "
                     "a row in this table; the register has the column and it is empty.")
    if hollow:
        parts.append(f"**{ids(hollow)}: recorded as answered, and the page holds "
                     "no answer** - not a closed question.")
    if unanswered:
        parts.append(f"Not yet answered: {len(unanswered)} question(s), "
                     f"{ids(unanswered)}.")
    return " ".join(parts)


def definition_note(entry: dict | None) -> str:
    """One cell saying whether this object's definition text can be trusted whole.

    Three answers, and the third is the one A15 is about. `_not extracted_` means no
    shape was recorded. A balanced text that both routes agree on says its size, which
    is what makes a later disagreement visible. Anything else names the problem, because
    an unbalanced definition lost content from the *middle* - one truncated main menu
    ended on a clean `End Sub` and reported 77 `Begin` against 68 `End`.
    """
    if not entry:
        return NOT_EXTRACTED
    from_bundle = completeness_contract.from_json(entry.get("bundle"))
    from_staging = completeness_contract.from_json(entry.get("staging"))
    best = from_bundle or from_staging
    if best is None:
        return NOT_EXTRACTED
    problems = []
    for label, shape in (("bundle", from_bundle), ("staging", from_staging)):
        if shape is not None and not shape.balanced:
            problems.append(f"{label}: {shape.imbalance}")
    if from_bundle is not None and from_staging is not None:
        for difference in completeness_contract.disagreements(from_staging, from_bundle):
            problems.append(f"routes disagree - {difference}")
    if problems:
        return "**" + escape("; ".join(problems)) + "**"
    return f"{best.lines} line(s), balanced"


def _view_cells(kind: str, text: str, controls: list[dict]) -> tuple[str, str]:
    """The `View` and `Editable fields` cells of one form (A91)."""
    if kind != "form":
        return "report", "—"
    if not text:
        return "_not extracted_", "—"
    mode = wireframe_contract.form_mode(text)
    can = [verb for verb, ok in (("edit", mode["edits"]), ("add", mode["additions"]),
                                 ("delete", mode["deletions"])) if ok]
    view = f"{mode['view']}; " + (", ".join(can) if can else "read-only")
    defs = wireframe_contract.definitions(text)
    fields = [c for c in controls if c.get("type") in (109, 111)]
    if not fields:
        return view, "—"
    editable = sum(
        1 for c in fields
        if wireframe_contract.control_role(
            wireframe_contract.control(c), (defs.get(str(c.get("name") or "")) or {}).get("props") or {},
            mode, {})[0] in ("input", "select"))
    return view, f"{editable} of {len(fields)}"


def controls_by_kind(bundle: Path) -> dict[tuple[str, str], list[dict]]:
    """`ui/controls.json` per (kind, object name).

    Keyed by name alone, a report sharing a form's name replaced the form's controls,
    and the form's buttons left the catalogue (A109). A record with no `kind` is read
    as a form, as `build_wireframes.py` reads it.
    """
    found: dict[tuple[str, str], list[dict]] = {}
    for record in rows_of(read_json(bundle / "ui" / "controls.json")):
        kind = str(record.get("kind") or "form")
        found[(kind, str(record.get("object") or ""))] = record.get("controls") or []
    return found


def screen_indices(output: Path) -> dict[str, str]:
    """`F-nnn` per form name, read from the phase register.

    Forms only: a report that shares a form's name has its own entry, read by
    `object_indices`, and a name-only map can hold one of the two (A109).
    """
    return {name: index for (kind, name), index in object_indices(output).items()
            if kind == "form"}


# Phase 2 gives a report that shares a form's name its own `F-` entry, titled
# `<name> (report)`; `modernize/scripts/workspace_inventory.py` reads the same suffix.
REPORT_TITLE_SUFFIX = " (report)"


def object_indices(output: Path) -> dict[tuple[str, str], str]:
    """`F-nnn` per (kind, object name), read from the phase register.

    The catalogue and Phase 2 had no shared key. Phase 2 calls a screen `F-006` and the
    catalogue listed it under its Japanese name with a `No.` column that is a display row
    number and changes when the bundle does - so a reader holding an `F-nnn` could not
    find the row, and a reader holding a row could not find the analysis. The index is
    allocated by the phase, so the catalogue reads it rather than inventing one.

    Keyed by kind as well as name, because Access lets a form and a report share a name
    and Phase 2 indexes them apart. Keyed by name alone, the report's row showed the
    form's `F-` and its own never appeared (A109). An entry with a `kind` of `form` or
    `report`, or a title ending ` (report)`, names one kind. A plain title names
    whichever object carries that name, so it answers for both kinds unless an entry
    names the other kind explicitly.
    """
    # The register lives in `output/registers/` (output-contract `registers_subdirectory`),
    # and only `output/` was searched, so every `Phase 2` cell read `—` (A90). Both
    # places are read, as the contract says a checker must.
    matches = sorted([*output.glob("*_Identifiers.json"),
                      *output.glob("registers/*_Identifiers.json")]) if output.is_dir() else []
    if len(matches) != 1:
        return {}
    try:
        data = json.loads(matches[0].read_text(encoding="utf-8") or "{}")
    except json.JSONDecodeError:
        return {}
    explicit: dict[tuple[str, str], str] = {}
    plain: dict[str, str] = {}
    for e in data.get("entries") or data.get("items") or []:
        if not isinstance(e, dict) or str(e.get("namespace") or "") != "F-":
            continue
        title, index = str(e.get("title") or ""), str(e.get("id") or "")
        kind = str(e.get("kind") or "").lower()
        if kind not in ("form", "report") and title.endswith(REPORT_TITLE_SUFFIX):
            kind, title = "report", title[: -len(REPORT_TITLE_SUFFIX)]
        if kind in ("form", "report"):
            explicit.setdefault((kind, title), index)
        else:
            plain.setdefault(title, index)
    indices = dict(explicit)
    for title, index in plain.items():
        for kind in ("form", "report"):
            indices.setdefault((kind, title), index)
    return indices


def _interactive_controls(bundle: Path, forms: list, reports: list,
                          naming: Any) -> list[str]:
    """Per object, the controls a reader has to decide about - and what they offer.

    `ui/controls.json` reached the bundle in A55 and only counts were ever read out of
    it. The cost was concrete: Phase 2 asked an operator `What are the option-group
    values behind 入庫検品リスト?` and routed it to warehouse operations, while the
    answer sat in the bundle - two choices, `バラのみ` at 1 and `ケースとバラ` at 2.

    Decoration is counted and not listed. 448 labels, 135 lines and 87 rectangles
    position the eye and carry no decision; the grouping they imply is a screenshot
    question, not a row here.
    """
    controls_by_object = controls_by_kind(bundle)

    body: list[str] = []
    groups_seen = decoration = interactive = fields = choices_shown = 0
    for kind, items in (("form", forms), ("report", reports)):
        for item in sorted(items, key=lambda i: (i.get("database_id", ""), i.get("name", ""))):
            name = str(item.get("name") or "")
            controls = controls_by_object.get((kind, name), [])
            if not controls:
                continue
            text = item.get("text") or ""
            choices = {g["group"]: g
                       for g in behaviour_contract.option_choices(text, controls)}
            rows: list[str] = []
            for control in sorted(controls, key=lambda c: str(c.get("name") or "")):
                code = control.get("type")
                if code in behaviour_contract.TYPE_DECORATION:
                    decoration += 1
                    continue
                if code == behaviour_contract.TYPE_TEXTBOX:
                    fields += 1
                    continue
                if code == behaviour_contract.TYPE_OPTION_BUTTON:
                    # Listed, but inside its group's `Offers` rather than as its own
                    # row - so it is neither interactive-listed nor unlisted, and the
                    # four figures have to add up to the inventory or one of them lies.
                    choices_shown += 1
                    continue
                label = behaviour_contract.TYPE_INTERACTIVE.get(code)
                if label is None:
                    continue
                interactive += 1
                cname = str(control.get("name") or "")
                offers = ""
                if code == behaviour_contract.TYPE_OPTION_GROUP:
                    group = choices.get(cname)
                    if group:
                        groups_seen += 1
                        offers = ", ".join(
                            f"`{escape(c['value'])}` = {escape(c['label'])}"
                            for c in group["choices"]) or "—"
                        if group["default"]:
                            offers += f" (default `{escape(group['default'])}`)"
                caption = str(control.get("caption") or
                              control.get("attached_label") or "").strip()
                hook = str(control.get("on_click") or "").strip()
                rows.append(
                    f"| `{escape(name)}` | `{escape(cname)}` | {label} | "
                    f"{('`' + escape(caption) + '`') if caption else '—'} | "
                    f"{offers or '—'} | "
                    f"{('`' + escape(hook) + '`') if hook else '—'} | "
                    f"{'hidden' if control.get('visible') is False else 'visible'} |")
            body += rows

    return [
        f"## Interactive controls ({interactive} of "
        f"{interactive + decoration + fields + choices_shown} controls)",
        "",
        "Every control a reader has to decide about: buttons, option groups and their "
        "choices, combo and list boxes, check boxes, toggles, custom (ActiveX) controls, "
        "and embedded subforms. "
        f"A further {choices_shown} option button(s) appear as the choices inside their "
        f"group's `Offers` rather than as rows of their own. The rest are not listed: "
        f"{fields} text boxes, which are the objects' fields and are counted under "
        f"`Bound fields` above, and {decoration} decoration - labels, lines and "
        "rectangles - which position the eye and carry no decision. What grouping the "
        "decoration implies is a SCREENSHOT question, not a row here.",
        "",
        f"**`Offers`** expands the {groups_seen} option group(s) into the choices each "
        "presents, as `value` = label, with the default where one is declared. The value "
        "is what the code receives: a screen opening `\"<name>\" & <group>` opens "
        "exactly the objects these values name, and nothing else. A `DefaultValue` "
        "beginning `=` is an Access expression and is printed as the definition writes it.",
        "",
        "`On click` is the handler named in the definition (its `OnClick` property). `—` means "
        "that property is empty, so nothing runs when the control is clicked. It does not say "
        "whether a procedure of the right name sits in the form's module: one can, and never "
        "have been connected, so an empty cell is neither evidence that a handler exists nor "
        "that one was removed. Search the module for `<control>_Click` before concluding "
        "either.",
        "",
        "| Object | Control | Type | Caption | Offers | On click | Visible |",
        "|---|---|---|---|---|---|---|",
        *body,
        "",
    ]


def screen_catalogue(app_id: str, bundle: Path, facts_dir: Path,
                     derived: dict | None, naming: Any, meaning: Any,
                     shapes: dict[tuple[str, str, str], dict] | None = None,
                     answers: dict | None = None,
                     indices: dict[tuple[str, str], str] | None = None) -> str:
    forms = rows_of(read_json(bundle / "ui" / "forms" / "inventory.json"))
    reports = rows_of(read_json(bundle / "ui" / "reports" / "inventory.json"))
    macros = rows_of(read_json(bundle / "ui" / "macros" / "inventory.json"))

    # The distilled facts, keyed the way the deriver names its files.
    facts: dict[tuple[str, str, str], dict[str, list[str] | str]] = {}
    for path in sorted(facts_dir.glob("*.md")) if facts_dir.is_dir() else []:
        parsed = parse_fact(path.read_text(encoding="utf-8"))
        if parsed:
            facts[(parsed["database"], parsed["kind"], parsed["name"])] = parsed

    referenced = reference_counts(derived)

    out: list[str] = [
        f"# {app_id} — Screen Catalogue",
        "",
        "Audience: record. An agent reads it; a person looks a row up, not the whole file.",
        "",
        f"Every form and report: {len(forms)} forms, {len(reports)} reports, "
        f"{len(macros)} macro(s). Generated from the acquisition bundle and the "
        "distilled object facts. The reasoning is in `Phase2_ScreenAnalysis`.",
        "",
        "`Record source` and `Bound fields` are read from the object definition. They "
        "say what the screen is connected to, which is not the same as what it is for: "
        f"a purpose needs a document or an interview ({NEEDS_DOC}).",
        "",
        "`Phase 2` is the `F-nnn` that document gives the object, so a reader holding "
        "one can find the other. It is an index rather than an identifier - it means "
        "nothing on its own - and `—` marks an object Phase 2 has not given one, which "
        "is a statement about that document and not about the object.",
        "",
        "`Caption` is the title the operator reads, and it is **not** the object name. "
        "An interview or an operating procedure names the caption, because that is what "
        "the person at the screen sees - so a screen an operator calls by one name is "
        "filed here under another, and matching the two is what this column is for. "
        "`—` means the object declares no caption and Access shows its name instead.",
        "",
        "**Layout is invisible here and everywhere.** A definition carries control "
        "positions but not what an operator can see, reach by tab order, or read as "
        "grouped. That needs SCREENSHOT evidence.",
        "",
        definition_headline(shapes or {}),
        "",
        register_headline(answers),
        "",
    ]

    controls_by_object = controls_by_kind(bundle)
    out += [
        "`View` is how the form presents its records and what it lets an operator change. "
        "A form whose definition does not state a view is a **continuous** form: its Detail "
        "section repeats once per record, so a design-view drawing of one row is a list on "
        "screen. `Editable fields` counts the text and combo boxes an operator can type in "
        "against all of them; the rest show a value and cannot be changed (locked, disabled, "
        "calculated, or the form refuses edits).",
        "",
    ]

    for kind, items in (("form", forms), ("report", reports)):
        out += [
            f"## {kind.capitalize()}s ({len(items)})",
            "",
            "| No. | Phase 2 | Object (production name) | Caption | View | Editable fields | "
            "English (proposed) | Database | Record source | Bound fields | "
            "Event procedures | Embedded controls | Referenced by | Definition text | "
            "Business purpose |",
            "|---:|---|---|---|---|---:|---|---|---|---:|---:|---|---:|---|---|",
        ]
        for number, item in enumerate(sorted(items, key=lambda i: (i.get("database_id", ""),
                                                                   i.get("name", ""))), 1):
            database, name = item.get("database_id", ""), item.get("name", "")
            fact = facts.get((database, kind, name), {})
            source = fact.get("record_source") or ""
            bound = fact.get("bound_fields") or []
            events = fact.get("event_procedures") or []
            controls = fact.get("embedded_controls") or []
            title = behaviour_contract.caption(item.get("text") or "")
            index = (indices or {}).get((kind, name), "")
            view, editable = _view_cells(kind, str(item.get("text") or ""),
                                         controls_by_object.get((kind, name), []))
            out.append(
                f"| {number} | {('**' + index + '**') if index else '—'} | "
                f"`{escape(name)}` | "
                f"{('`' + escape(title) + '`') if title else '—'} | "
                f"{view} | {editable} | "
                f"{naming.english(name, 'screens')} | "
                f"{escape(database)} | "
                f"{('`' + escape(source) + '`') if source else '**none declared**'} | "
                f"{len(bound)} | {len(events)} | "
                f"{('`' + '`, `'.join(escape(c) for c in controls) + '`') if controls else '—'} | "
                f"{referenced.get((database, kind, name), 0)} | "
                f"{definition_note((shapes or {}).get((database, kind, name)))} | "
                f"{screen_meaning(meaning, kind, name)} |"
            )
        out.append("")

    out += entry_points(bundle)
    out += _per_object_behaviour(bundle, forms, reports, naming)
    out += _interactive_controls(bundle, forms, reports, naming)

    unreached = [
        (item.get("database_id", ""), item.get("name", ""), kind)
        for kind, items in (("form", forms), ("report", reports))
        for item in items
        if referenced.get((item.get("database_id", ""), kind, item.get("name", "")), 0) == 0
    ]
    out += [
        f"## Objects referenced by nothing ({len(unreached)})",
        "",
        "No module, macro, form or report definition names these. That means "
        "unreachable **by code**, not unused, and the difference matters here: Access "
        "opens an object from the navigation pane, from a custom menu, or from the "
        "database's own startup property, none of which appears in any definition. "
        "**A startup form belongs in this list and is not dead** - it is opened by a "
        "database property rather than by code. Rule EC-05: absence of a reference is "
        "unreachability, not disuse, and settling it needs an interview.",
        "",
        "| Object | Database | Kind |",
        "|---|---|---|",
    ]
    startup = startup_forms(bundle)
    for database, name, kind in sorted(unreached):
        marker = " (startup form)" if kind == "form" and (database, name) in startup else ""
        out.append(f"| `{escape(name)}` | {escape(database)} | {kind}{marker} |")

    if macros:
        out += ["", f"## Macros ({len(macros)})", "", "| Macro | Database |", "|---|---|"]
        for macro in sorted(macros, key=lambda m: m.get("name", "")):
            out.append(f"| `{escape(macro.get('name'))}` | {escape(macro.get('database_id'))} |")
    return "\n".join(out) + "\n"


FACT_FIELDS = {
    "record source": "record_source",
    "bound fields": "bound_fields",
    "event procedures": "event_procedures",
    "embedded controls": "embedded_controls",
}


def parse_fact(text: str) -> dict[str, Any] | None:
    """Read one distilled object fact back. The deriver writes it; this reads it."""
    lines = text.splitlines()
    if not lines or not lines[0].startswith("# "):
        return None
    parsed: dict[str, Any] = {"name": lines[0][2:].strip(), "database": "", "kind": "",
                              "record_source": "", "bound_fields": [],
                              "event_procedures": [], "embedded_controls": []}
    current: str | None = None
    for line in lines[1:]:
        single = re.match(r"^- ([a-z ]+): (.*)$", line)
        if single:
            label, value = single.group(1).strip(), single.group(2).strip()
            if label == "database":
                parsed["database"] = value
            elif label == "kind":
                parsed["kind"] = value
            elif label == "record source":
                parsed["record_source"] = "" if value.startswith("(") else value
            current = None
            continue
        header = re.match(r"^- ([a-z ]+):$", line)
        if header:
            current = FACT_FIELDS.get(header.group(1).strip())
            continue
        member = re.match(r"^  - (.+)$", line)
        if member and current:
            parsed[current].append(member.group(1).strip())
    return parsed



def _per_object_behaviour(bundle: Path, forms: list[dict], reports: list[dict],
                          naming: Any) -> list[str]:
    """What each object opens, writes and hides - for all of them, not a chosen few.

    A phase document carries claims and a catalogue carries enumeration (A14). Until
    this existed the enumeration half was in the phase document, written out for the
    twelve screens somebody chose to analyse, and absent for the other thirty-nine.

    Every column here answers a question one project got wrong without it. `Opens a built name`
    is why "referenced by nothing" is not a deletion list - four of one project's nine were
    opened as `"在庫確認リスト" & Me.fraMode`, a name no search can find. `Writes`
    is how an entry form turned out to write eleven tables while its recorded purpose
    was "not established beyond the name".
    """
    tables = {str(row.get("name") or "")
              for row in rows_of(read_json(bundle / "databases" / "tables.json"))}
    controls_by_object = controls_by_kind(bundle)

    body: list[str] = []
    totals = {"opens": 0, "built": 0, "writes": 0, "hidden": 0}
    for kind, items in (("form", forms), ("report", reports)):
        for item in sorted(items, key=lambda i: (i.get("database_id", ""), i.get("name", ""))):
            name = str(item.get("name") or "")
            text = item.get("text") or ""
            opens = behaviour_contract.opens(text)
            built = behaviour_contract.built_opens(text)
            writes = behaviour_contract.writes(text, tables)
            hidden = behaviour_contract.hidden_controls(controls_by_object.get((kind, name), []))
            if not (opens or built or writes or hidden):
                continue
            totals["opens"] += len(opens)
            totals["built"] += len(built)
            totals["writes"] += len(writes)
            totals["hidden"] += len(hidden)
            body.append(
                f"| `{escape(name)}` | {naming.english(name, 'screens')} | {kind} | "
                + (", ".join(f"`{escape(n)}`" for _, n in opens) or "—") + " | "
                + (", ".join(f"`{escape(e)}`" for _, e in built) or "—") + " | "
                + (", ".join(f"{v} `{escape(n)}`" for v, n in writes) or "—") + " | "
                + (", ".join(f"`{escape(c)}`" for c in hidden) or "—") + " |"
            )
    return [
        f"## Per-object behaviour ({len(body)} of "
        f"{len(forms) + len(reports)} objects do something)",
        "",
        "Read from each object's own definition text. An object with nothing in any "
        "column is omitted rather than printed as four dashes.",
        "",
        f"**{totals['opens']} literal open call(s)**, **{totals['built']} built-name open "
        f"call(s)**, **{totals['writes']} write(s)** and **{totals['hidden']} hidden "
        "control(s)**.",
        "",
        "`Opens` counts `DoCmd.OpenForm` and `DoCmd.OpenReport` only. `DoCmd.OpenQuery` "
        "and `DoCmd.OpenTable` open a query or a table rather than a screen, and a recount "
        "that includes them will not match this total.",
        "",
        "`Opens a built name` is an open call whose target is concatenated at run time. "
        "The name is never written down, so no reference search finds it and the object "
        "it opens appears in *Objects referenced by nothing* below while being in use. "
        "The target is what the expression produces, never the quoted fragment before the "
        "`&`: `\"<name>\" & Me.<option group>` opens `<name>1` or `<name>2`, and no "
        "object is called `<name>`. Which of them a "
        "given run produces depends on a control's value and is a question for an "
        "operator, not a fact in the code.",
        "",
        "`Writes` is **a lower bound**. A target is kept only when it matches a table "
        "this bundle knows - which is what discards the `UPDATE cnt` a raw scan returns "
        "as SQL, and which also discards any statement assembled entirely from "
        "concatenated fragments.",
        "",
        "`Hidden controls` is reachability evidence and **not** usage evidence: a "
        "developer can unhide a control and an operator may reach the function another "
        "way. What this column supports is a question, never a conclusion that a "
        "function is gone.",
        "",
        "| Object (production name) | English (proposed) | Kind | Opens | Opens a built name | Writes | Hidden controls |",
        "|---|---|---|---|---|---|---|",
        *body,
        "",
    ]


def imex_columns(records: list[dict]) -> dict[str, list[str]]:
    """How many columns each import specification declares, by specification name.

    The join `MSysIMEXSpecs` to `MSysIMEXColumns` on `SpecID` is done here rather than
    in the extractor, because here it can be tested. The extractor emits every field of
    every row without interpreting them, so a version whose column names differ still
    reaches the bundle and shows up as an unjoinable spec rather than as nothing.

    Why it is worth having at all: a text link declaring `HDR=NO` has no header row, so
    its columns are positional and the specification is the only declaration of what
    those positions mean. On one project all six links reported `read_error` with `columns: 0`
    because the share was unmounted at acquisition - Access cannot enumerate a text
    link's columns without reading the file - so this was the only copy of the inbound
    boundary's layout that did not depend on the file being reachable. Backlog A17.

    The join itself is `contracts/feed_samples.specifications`, which is also what
    `$ak samples` reads a supplied file through. Two joins of the same two tables
    disagreeing about a layout is precisely the class of defect this cell exists to
    make visible, so there is one. It orders columns by `Start` - the file's own column
    order, which only that command needs - and this cell uses the count.
    """
    return {name: spec.names
            for name, spec in feeds_contract.specifications(records).items()}


def declared_specification(spec_name: str, imex: dict[str, list[str]]) -> str:
    if not spec_name:
        return ""
    fields = imex.get(spec_name)
    if fields is None:
        return f"`{escape(spec_name)}` **not in the database**"
    return f"`{escape(spec_name)}`: {len(fields)} column(s)"


def declared_layout(connect: str, imex: dict[str, list[str]]) -> str:
    """What the link's own specification says its columns are, if it names one."""
    name = feeds_contract.specification_name(connect)
    if not name:
        return ""
    return declared_specification(name, imex)


def logic_catalogue(app_id: str, bundle: Path, derived: dict | None,
                    sql: Any, naming: Any, meaning: Any) -> str:
    queries = rows_of(read_json(bundle / "code" / "access-sql" / "inventory.json"))
    modules = rows_of(read_json(bundle / "code" / "vba" / "inventory.json"))
    interfaces = rows_of(read_json(bundle / "interfaces" / "file-interfaces.json"))
    linked = link_contract.collapse(
        rows_of(read_json(bundle / "interfaces" / "linked-tables.json")))
    imex = imex_columns(rows_of(read_json(bundle / "interfaces" / "imex-specs.json")))
    transfers = feeds_contract.code_feeds_of_bundle(bundle)

    referenced = reference_counts(derived)
    verbs = {(q.get("database_id", ""), q.get("name", "")): query_verb(bundle, q)
             for q in queries}
    writes = WRITE_VERBS

    out: list[str] = [
        f"# {app_id} — Logic Catalogue",
        "",
        "Audience: record. An agent reads it; a person looks a row up, not the whole file.",
        "",
        f"Every saved query and every VBA module: {len(queries)} queries, "
        f"{len(modules)} modules. Generated from the acquisition bundle. The reasoning "
        "is in `Phase3_LogicProcessing`.",
        "",
        "`Statement` is read from the query's own SQL, not from its metadata: the "
        "bundle records `returns_records: true` even for an UPDATE, so the metadata "
        "cannot separate a read from a write. `SELECT INTO` is a make-table query: it "
        "begins with SELECT and writes, creating or replacing its target table, so it "
        "is counted with the writers. A query nothing references is still "
        "reachable from the navigation pane, so zero references is not evidence of "
        "disuse (rule EC-05).",
        "",
        f"## Saved queries ({len(queries)})",
        "",
        "| No. | Query (production name) | English (proposed) | Database | Statement | "
        "Referenced by | What it does |",
        "|---:|---|---|---|---|---:|---|",
    ]
    for number, query in enumerate(sorted(queries, key=lambda q: (q.get("database_id", ""),
                                                                  q.get("name", ""))), 1):
        database, name = query.get("database_id", ""), query.get("name", "")
        verb = verbs[(database, name)]
        out.append(
            f"| {number} | `{escape(name)}` | {naming.english(name, 'queries')} | "
            f"{escape(database)} | {('**' + verb + '**') if verb in writes else verb} | "
            f"{referenced.get((database, 'query', name), 0)} | {NEEDS_DOC} |"
        )

    writers = [q for q in queries
               if verbs[(q.get("database_id", ""), q.get("name", ""))] in writes]
    unreferenced_writers = [
        q for q in writers
        if referenced.get((q.get("database_id", ""), "query", q.get("name", "")), 0) == 0
    ]
    out += [
        "",
        f"**{len(writers)} of {len(queries)} queries write**, and "
        f"{len(unreferenced_writers)} of those are referenced by nothing. A write "
        "query reachable only from the navigation pane, with no guard and no "
        "idempotency, is the highest-consequence thing in a catalogue like this.",
        "",
        f"## VBA modules ({len(modules)})",
        "",
        "`Referenced by` counts text naming the **module**, and VBA calls a "
        "**procedure**: code writes `Call <procedure>`, never `<module>.<procedure>`. So a "
        "module referenced by nothing may hold procedures called from everywhere, and "
        "this column is not evidence about the module's contents.",
        "",
        "| No. | Module | English (proposed) | Database | Module name referenced by |",
        "|---:|---|---|---|---:|",
    ]
    for number, module in enumerate(sorted(modules, key=lambda m: (m.get("database_id", ""),
                                                                   m.get("name", ""))), 1):
        database, name = module.get("database_id", ""), module.get("name", "")
        out.append(f"| {number} | `{escape(name)}` | {naming.english(name, 'modules')} | "
                   f"{escape(database)} | "
                   f"{referenced.get((database, 'module', name), 0)} |")

    out += [""] + vba_references(bundle)
    out += ["", f"## SQL naming an object that does not exist ({len(sql.dangling)})", ""]
    if not sql.dangling:
        out += ["Every table and query named in a saved query or a screen record "
                "source exists.", ""]
    else:
        out += [
            "Each statement below reads from or writes to a name that is **not a "
            "table, not a saved query, and not created by the statement itself**. "
            "A saved query in this state cannot run; a screen whose record source is "
            "in this state cannot open.",
            "",
            "Checked against the full inventory of both databases, and against every "
            "`SELECT INTO` and `CREATE TABLE` in the acquisition - so a work table "
            "built at runtime is not reported here.",
            "",
            "| Statement | Names, which does not exist |",
            "|---|---|",
        ]
        for label, absent in sql.dangling.items():
            out.append(f"| {escape(label)} | "
                       f"`{'`, `'.join(escape(a) for a in absent)}` |")
        out += ["",
                "This is the check that has no counterpart in the phase documents: a "
                "name is only ever read in the context that uses it, so a reference to "
                "something absent reads exactly like a reference to something present.",
                ""]

    external = getattr(sql, "external_databases", {}) or {}
    out += ["", f"## SQL that runs against another database file ({len(external)})", ""]
    if not external:
        out += ["No statement carries an `IN` clause.", ""]
    else:
        targets: dict[str, int] = defaultdict(int)
        for names in external.values():
            for name in names:
                targets[name] += 1
        out += [
            f"{len(external)} statements carry an `IN \"…\"` clause, which makes the "
            "query run against **another database file named by absolute path** rather "
            "than against this application's linked tables. A table absent from the "
            "acquired copy is therefore not missing; it is expected at the end of that "
            "path, in a database this run never opened.",
            "",
            "| Target named in the clause | Statements |",
            "|---|---:|",
        ]
        for name, count in sorted(targets.items(), key=lambda kv: -kv[1]):
            note = ("**a variable** — check it is assigned"
                    if not ("\\" in name or "/" in name) else "")
            out.append(f"| `{escape(name)}` {note} | {count} |")
        out += [
            "",
            "**This is a boundary, and it is wider than the stored links.** A migration "
            "planned against the linked tables alone would miss every one of these.",
            "",
            "**Scope.** This counts stored record sources only. SQL that a form builds "
            "in VBA carries `IN` clauses too, and those cannot be counted as statements "
            "because the path is a variable rather than a literal. Trace where that variable "
            "is assigned before concluding anything about where these statements read.",
            "",
        ]

    # A39/A41. `len(linked)` counted link objects, and on one project that read 360 - two
    # routes describing 180 links, which A40 now collapses - for 27 source tables
    # behind 10 targets. Three numbers, and the heading used to carry the one that
    # answers no question a reader has. The connections come first, because "what does
    # this application connect to" is the question, and the section that was supposed
    # to answer it held `[]`.
    out += _connection_summary(linked)
    duplicates = [row for row in linked if link_contract.is_autonumbered_duplicate(
        str(row.get("name") or ""), link_contract.field(row, "source_table_name"))]
    listed = [row for row in linked if row not in duplicates]
    out += ["", f"## Files crossing the boundary ({len(listed) + len(interfaces) + len(transfers)})", "",
            "Every declared inbound and outbound file. A format claim about any of "
            f"these needs one real sample ({NOT_EXTRACTED} means the declaration says "
            "nothing about it).", ""]
    if duplicates:
        out += [
            f"{len(duplicates)} auto-numbered duplicate links are folded away here and "
            "listed in the data catalogue's table list, marked **dup**. They name tables "
            "already listed below and would otherwise be "
            f"{len(duplicates)} of {len(linked)} rows.", "",
        ]
    out += ["| File or link | Database | Direction | Declared by | Declared format | "
            "Declared columns | What it is for |",
            "|---|---|---|---|---|---|---|"]
    for row in sorted(listed, key=lambda r: str(r.get("name", ""))):
        connect = link_contract.field(row, "connect")
        # A linked table's meaning is asked once, in the `tables:` section, because a
        # linked table is a table. This cell reads it from there rather than opening a
        # second question about the same subject.
        out.append(f"| `{escape(row.get('name'))}` | {escape(row.get('database_id'))} | "
                   f"inbound link | the link object | `{escape(connect) or NOT_EXTRACTED}` | "
                   f"{declared_layout(connect, imex) or NOT_EXTRACTED} | "
                   f"{table_meaning(meaning, str(row.get('name') or ''))} |")
    for row in sorted(interfaces, key=lambda r: str(r.get("name", r.get("path", "")))):
        name = str(row.get("name") or row.get("path") or "")
        out.append(f"| `{escape(name)}` | "
                   f"{escape(row.get('database_id'))} | "
                   f"{escape(row.get('direction') or NEEDS_DOC)} | the link object | "
                   f"`{escape(row.get('format')) or NOT_EXTRACTED}` | "
                   f"{declared_layout(str(row.get('connect') or ''), imex) or NOT_EXTRACTED} | "
                   f"{boundary_meaning(meaning, name)} |")
    for feed in sorted(transfers, key=lambda item: (item.database_id, item.direction,
                                                    item.declared_in, item.table)):
        # The file is the subject of this table, so the path goes in the first column -
        # the expression itself where it is built from variables, because naming it
        # `_not extracted_` would hide that the code says exactly this much and no more.
        # `Declared by` carries the call: three screens can import one table from three
        # places, and without it they print as three identical rows.
        where = " ".join(part for part in (
            f"`{escape(feed.declared_in)}`" if feed.declared_in else "",
            f"{escape(feed.operation)} -> `{escape(feed.table)}`") if part)
        out.append(f"| `{escape(feed.path_expression)}` | "
                   f"{escape(feed.database_id)} | {feed.direction} code | {where} | "
                   f"`{escape(feed.declared_format) or NOT_EXTRACTED}` | "
                   f"{declared_specification(feed.spec_name, imex) or NOT_EXTRACTED} | "
                   f"{boundary_meaning(meaning, feed.file_name or feed.path_expression)} |")
    return "\n".join(out) + "\n"


AUDIENCE_LINE = "Audience: record. An agent reads it; a person looks a row up, not the whole file."


def with_open_count(text: str) -> str:
    """Say at the top how many cells are still open, so a reader knows the table is a worklist in part."""
    open_cells = text.count(NEEDS_DOC) + text.count(NEEDS_INTERVIEW)
    # the legend names the marker once per catalogue; it is not an open cell
    legend = sum(line.count(NEEDS_DOC) for line in text.splitlines() if line.startswith("| `Business role`"))
    open_cells -= legend
    if open_cells <= 0 or AUDIENCE_LINE not in text:
        return text
    note = (f"{open_cells} cell(s) below still read `{NEEDS_DOC}` or `{NEEDS_INTERVIEW}`: no source was supplied "
            "for them. `$ak meanings` lists them as a worklist.")
    return text.replace(AUDIENCE_LINE + "\n", AUDIENCE_LINE + "\n\n" + note + "\n", 1)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--app-root", required=True, type=Path)
    parser.add_argument("--app-id", help="Defaults to the manifest's app id, else the folder name.")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    space = workspace_contract.Workspace(args.app_root)
    bundles = workspace_contract.find_bundle_dirs(space)
    if not bundles:
        print(f"no acquisition bundle under {space.root}; run `$ak acquire` first")
        return 2
    bundle = max(bundles, key=lambda p: (p / "bundle.json").stat().st_mtime)

    app_id = args.app_id or read_app_id(space.root) or space.root.name
    derived = read_json(space.extracted("derived-extraction.json"))
    types = load_types()
    facts_dir = space.extracted("ui-facts")
    sql = analyse_sql(bundle, facts_dir)
    naming = Naming(PACKAGE, space.input_dir("decisions") / "glossary.yaml")
    table_names = {r.get("name", "") for r in rows_of(
        read_json(bundle / "databases" / "tables.json"))}
    writes = sql_contract.write_profile(
        code_sources(space, bundle, facts_dir), table_names)
    meaning = meanings_contract.load(
        space.input_dir("decisions") / "meanings.yaml")
    for problem in meaning.incomplete:
        print(f"meanings.yaml: ignored, {problem}")
    if meaning.unfilled:
        # One line, not one per subject: these are the blank entries `$ak meanings`
        # wrote, and a worklist is not a list of defects.
        print(f"meanings.yaml: {len(meaning.unfilled)} subject(s) still blank, so "
              f"their cells read {NEEDS_DOC}")

    written: list[str] = []
    catalogues = {
        f"{app_id}_DataCatalogue.md": data_catalogue(
            app_id, bundle, types, sql, naming, writes, meaning),
        f"{app_id}_ScreenCatalogue.md": screen_catalogue(
            app_id, bundle, space.extracted("ui-facts"), derived, naming, meaning,
            definition_shapes(space), recorded_answers(space),
            object_indices(space.output_dir())),
        f"{app_id}_LogicCatalogue.md": logic_catalogue(
            app_id, bundle, derived, sql, naming, meaning),
    }
    if args.dry_run:
        for name, text in catalogues.items():
            print(f"{name}: {len(text):,} bytes, {len(text.splitlines())} lines")
        return 0

    output = space.output_dir()
    output.mkdir(parents=True, exist_ok=True)
    for name, text in catalogues.items():
        text = with_open_count(text)
        io.open(output / name, "w", encoding="utf-8", newline="\n").write(text)
        written.append(f"{name} ({len(text):,} bytes)")
    for entry in written:
        print(f"wrote {entry}")
    print(f"into {output}")
    return 0


def read_app_id(root: Path) -> str | None:
    manifest = root / "manifest.yaml"
    if not manifest.is_file():
        return None
    try:
        import yaml

        data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
        return ((data.get("app") or {}).get("id")) or None
    except Exception:
        return None


if __name__ == "__main__":
    raise SystemExit(main())
