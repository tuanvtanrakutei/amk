#!/usr/bin/env python3
"""Write one phase's findings into the three machine registers (A124).

    $ak register --app-root P --findings F             merge phase findings into the registers
    $ak register --app-root P --findings F --dry-run   run every check, say what would change, write nothing
    $ak register --app-root P --findings F --replace   replace an item whose content changed
    $ak register --app-root P --findings F --json      the summary as JSON

An investigation worked by one agent, phase by phase, has to produce for each phase the evidence
items (`{APP}_Evidence.json`), the identifiers (`{APP}_Identifiers.json`) and the traceability
matrix (`{APP}_TraceabilityMatrix.csv`). Nothing wrote them, so every phase began with a throwaway
script in which a small mechanism - a source hash, an id prefix, a file shape, an append - wrapped
the findings, and that mechanism was re-derived each time. A register that fails its schema or
cites a path that does not exist is the defect class (A13b, A50). This is the mechanism, once; the
findings file holds only content.

The findings file is JSON, one per phase: `phase`, optionally `run_id` and `role`, and the lists
`evidence`, `identifiers` and `matrix`. Evidence ids are written bare (`CODE-001`) and stored as
`<APP>-P<phase>-CODE-001`. A reference to an item of this phase is the bare id; one to another
phase's item is given in full. Both must resolve to an item of the merged register.

Merge, never overwrite. Existing items keep their order and their `created_at`; new ones are
appended in file order. An item with the same id and the same content is a no-op, a different one
is a finding unless `--replace`, which replaces it and lists it. Every check runs before anything
is written: one finding and nothing is. A register is written in the format the other commands
rewrite it in (indent 1, sorted keys, final newline, LF), so a later `$ak decisions --decide`
leaves nothing but its own change in a diff, and the previous file is kept under `.ak/backups/`.

Exit 0 when written (or, with `--dry-run`, when it would be), 1 on findings, 2 when the command
cannot run (no workspace or manifest, an unreadable findings file, an unknown app id, a register
it cannot read).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

PACKAGE = Path(__file__).resolve().parents[1]
if str(PACKAGE / "contracts") not in sys.path:
    sys.path.insert(0, str(PACKAGE / "contracts"))

import decision_register as dr  # noqa: E402
import evidence_classes  # noqa: E402
import workspace as workspace_contract  # noqa: E402

# What a phase's agent is called in the registers of a finished workspace.
ROLE_BY_PHASE = {1: "data_analyst", 2: "ui_analyst", 3: "logic_analyst",
                 4: "workflow_analyst", 5: "document_analyst"}
MATRIX_COLUMNS = ("run_id", "app_id", "task_id", "workflow_id", "step", "user_action", "screen",
                  "vba_event", "processing", "data_target", "output", "evidence_ids")
MATRIX_TEXT = ("user_action", "screen", "vba_event", "processing", "data_target", "output")

TOP_KEYS = {"phase", "run_id", "role", "evidence", "identifiers", "matrix"}
EVIDENCE_KEYS = {"id", "task", "statement", "status", "source_type", "evidence_class", "claim_kind",
                 "path", "location", "confidence", "language", "attribution", "related_nodes", "notes"}
EVIDENCE_REQUIRED = ("id", "task", "statement", "status", "source_type", "evidence_class",
                     "claim_kind", "path", "confidence")
# `path` here is the file a legacy data or output file lives at, not a citation into the workspace.
IDENTIFIER_KEYS = {"id", "title", "evidence", "severity", "needs", "if_wrong", "resolved_by",
                   "superseded_by", "cadence", "format", "path", "source", "destination"}
IDENTIFIER_TEXT = ("if_wrong", "cadence", "format", "path", "source", "destination")
MATRIX_KEYS = {"workflow", "step", *MATRIX_TEXT, "evidence"}
SEVERITIES = ("HIGH", "MEDIUM", "LOW")
BARE_ID = re.compile(r"[A-Z][A-Z0-9_]*-[0-9]{3,}")
APP_ID = re.compile(r"[A-Z][A-Z0-9_-]{1,15}")
WORKFLOW_ID = re.compile(r"WF-[0-9]{3}[a-z]?")


class Unusable(Exception):
    """Input the command cannot run on: said in one line, exit 2."""


def jsonschema_module() -> Any:
    try:
        import jsonschema
    except ImportError:
        raise Unusable("jsonschema is not installed (pip install -r requirements.txt)") from None
    return jsonschema


def load_schema(name: str) -> dict[str, Any]:
    return json.loads((PACKAGE / "schemas" / name).read_text(encoding="utf-8"))


def scheme() -> dict[str, dict[str, Any]]:
    """Namespace key -> its entry in identifier-scheme.yaml (pattern, owned_by, requirements)."""
    try:
        import yaml

        data = yaml.safe_load((PACKAGE / "specifications" / "identifier-scheme.yaml")
                              .read_text(encoding="utf-8")) or {}
    except Exception as error:  # noqa: BLE001
        raise Unusable(f"identifier-scheme.yaml is unreadable: {error}") from None
    return {str(k): v for k, v in (data.get("namespaces") or {}).items()
            if isinstance(v, dict) and v.get("pattern")}


def read_app_id(root: Path, override: str | None) -> str:
    manifest = root / "manifest.yaml"
    if not manifest.is_file():
        raise Unusable(f"no manifest.yaml in {root}: not a workspace")
    app = override
    if not app:
        try:
            import yaml

            data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
            app = str((data.get("app") or {}).get("id") or "")
        except Exception as error:  # noqa: BLE001
            raise Unusable(f"manifest.yaml is unreadable: {error}") from None
    if not app or not APP_ID.fullmatch(app):
        raise Unusable(f"unknown app id {app!r}: manifest.yaml has no app.id, or it is not like A99 "
                       "(pass --app-id)")
    return app


def read_now(text: str | None) -> str:
    if text is None:
        return datetime.now(timezone.utc).isoformat()
    try:
        moment = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        raise Unusable(f"--now {text!r} is not an ISO 8601 date-time") from None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.isoformat()


def read_findings(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise Unusable(f"cannot read the findings file {path}: {error}") from None
    if not isinstance(data, dict):
        raise Unusable(f"{path}: the findings file is a JSON object with `phase` and the lists")
    return data


def is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


class Findings:
    """What stops the write, as `WHERE: message` lines."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.lines: list[str] = []

    def add(self, where: str, message: str) -> None:
        self.lines.append(f"{self.name}{where}: {message}")

    def at(self, kind: str, n: int, ident: Any = None):
        label = f":{kind}[{n}]" + (f" {ident}" if is_text(ident) else "")
        return lambda message: self.add(label, message)


def source_type_for(value: str, path: str) -> str:
    """The shorthand `CODE` and `DOCUMENT` the throwaway scripts used, mapped to the schema's media."""
    suffix = Path(path).suffix.lower()
    if value == "CODE":
        return "SQL" if suffix == ".sql" else "VBA"
    if value == "DOCUMENT":
        return "XLSX" if suffix in (".xlsx", ".xls") else "PDF" if suffix == ".pdf" else "TXT"
    return value


class Context:
    def __init__(self, root: Path, app: str, phase: int, run_id: str, role: str, now: str,
                 allow_missing: bool, found: Findings) -> None:
        self.root, self.app, self.phase, self.run_id, self.role = root, app, phase, run_id, role
        self.now, self.allow_missing, self.found = now, allow_missing, found
        self.prefix = f"{app}-P{phase}-"
        self.full_id = re.compile(rf"{re.escape(app)}-P[1-6]-[A-Z0-9_]+-[0-9]{{3,}}")
        self.hashes: dict[str, str | None] = {}
        # (list, merge key) -> (position, id) in the findings file, so a merge conflict names its item.
        self.positions: dict[tuple[str, str], tuple[int, Any]] = {}
        self.unhashed: list[str] = []

    def resolve(self, ref: Any) -> str | None:
        """A reference as the full evidence id it names, or None when it is not an id at all."""
        if not isinstance(ref, str):
            return None
        if self.full_id.fullmatch(ref):
            return ref
        if BARE_ID.fullmatch(ref):
            return self.prefix + ref
        return None

    def digest(self, rel: str, say) -> tuple[str, str | None]:
        """The path as stored (forward slashes) and the sha256 of the file it names."""
        rel = rel.replace("\\", "/")
        if rel in self.hashes:
            return rel, self.hashes[rel]
        target = (self.root / rel).resolve()
        inside = target == self.root or self.root in target.parents
        if inside and target.is_file():
            self.hashes[rel] = hashlib.sha256(target.read_bytes()).hexdigest()
        elif self.allow_missing:
            self.hashes[rel] = None
        elif not inside:
            say(f"path {rel!r} is outside the app root (pass --allow-missing-paths to cite it unhashed)")
            self.hashes[rel] = None
        else:
            say(f"path {rel!r} is not a file under the app root (pass --allow-missing-paths to "
                "cite it unhashed)")
            self.hashes[rel] = None
        return rel, self.hashes[rel]


def check_keys(item: dict[str, Any], allowed: set[str], say) -> None:
    for key in sorted(set(item) - allowed):
        say(f"unknown key `{key}` (allowed: {', '.join(sorted(allowed))})")


def build_evidence(ctx: Context, entries: Any, contract: dict[str, Any]) -> list[dict[str, Any]]:
    jsonschema = jsonschema_module()
    schema = load_schema("evidence.schema.json")
    validator = jsonschema.Draft202012Validator({"$ref": "#/$defs/evidenceItem", "$defs": schema["$defs"]})
    built: list[dict[str, Any]] = []
    seen: set[str] = set()
    if not isinstance(entries, list):
        ctx.found.add(":evidence", "`evidence` is a list of items")
        return built
    for n, raw in enumerate(entries):
        say = ctx.found.at("evidence", n, raw.get("id") if isinstance(raw, dict) else None)
        if not isinstance(raw, dict):
            say("an evidence item is an object")
            continue
        problems = len(ctx.found.lines)
        check_keys(raw, EVIDENCE_KEYS, say)
        for key in EVIDENCE_REQUIRED:
            if raw.get(key) is None or raw.get(key) == "":
                say(f"missing `{key}`")
        bare = raw.get("id")
        if is_text(bare) and bare.startswith(ctx.prefix):
            bare = bare[len(ctx.prefix):]
        if is_text(bare) and not BARE_ID.fullmatch(bare):
            say(f"id {raw.get('id')!r} is not like CODE-001 (a bare id: the prefix {ctx.prefix} is added)")
        elif is_text(bare):
            if bare in seen:
                say("duplicate id in the findings file")
            seen.add(bare)
        attribution = raw.get("attribution")
        interview = "INTERVIEW" in (raw.get("evidence_class"), raw.get("source_type"))
        if interview and not isinstance(attribution, dict):
            say("an INTERVIEW item needs `attribution` (person, recorded_on): an answer that names "
                "nobody cannot be taken back to them")
        if isinstance(attribution, dict):
            try:
                date.fromisoformat(str(attribution.get("recorded_on")))
            except ValueError:
                say(f"attribution.recorded_on {attribution.get('recorded_on')!r} is not YYYY-MM-DD")
        if len(ctx.found.lines) > problems:
            continue
        rel, digest = ctx.digest(str(raw["path"]), say)
        if digest is None:
            ctx.unhashed.append(ctx.prefix + bare)
        klass = raw["evidence_class"]
        confidence = raw["confidence"]
        item: dict[str, Any] = {
            "id": ctx.prefix + bare, "run_id": ctx.run_id, "app_id": ctx.app, "phase": ctx.phase,
            "role": ctx.role, "task_id": f"{ctx.run_id}-{raw['task']}", "statement": raw["statement"],
            "status": raw["status"], "source_type": source_type_for(str(raw["source_type"]), rel),
            "source_path": rel, "source_location": raw.get("location"), "source_sha256": digest,
            "source_language": raw.get("language") or ("JA" if klass in ("DOCUMENT", "INTERVIEW") else "EN"),
            "confidence": float(confidence) if isinstance(confidence, (int, float))
            and not isinstance(confidence, bool) else confidence,
            "agent_runtime": "claude", "agent_id": None,
            "related_nodes": raw.get("related_nodes") if raw.get("related_nodes") is not None else [],
            "notes": raw.get("notes") if raw.get("notes") is not None else "",
            "created_at": ctx.now, "evidence_class": klass, "claim_kind": raw["claim_kind"],
        }
        if attribution is not None:
            item["attribution"] = attribution
        errors = sorted(validator.iter_errors(item), key=lambda e: list(map(str, e.path)))
        for error in errors:
            say("schema: " + ".".join(map(str, error.path or ["item"])) + ": " + error.message)
        if errors:
            continue
        entry = (contract.get("evidence_classes") or {}).get(klass) or {}
        kind = item["claim_kind"]
        if (kind in (entry.get("cannot_support") or [])
                or kind not in [*(entry.get("supports") or []), *(entry.get("corroborates") or [])]):
            say(f"{klass} cannot carry a {kind} claim (evidence-classes.yaml: EC-01, EC-07)")
            continue
        ctx.positions[("evidence", item["id"])] = (n, raw.get("id"))
        built.append(item)
    return built


def namespace_of(ident: str, patterns: dict[str, re.Pattern[str]]) -> str | None:
    for key, pattern in patterns.items():
        if pattern.fullmatch(ident):
            # The register writes `OB-`, `UK-` and `Q`, `d`: the dash only where the id carries one.
            return key + "-" if ident.startswith(key + "-") else key
    return None


def build_identifiers(ctx: Context, entries: Any, rules: dict[str, dict[str, Any]],
                      evidence_ids: set[str], other_ids: set[str]) -> list[dict[str, Any]]:
    jsonschema = jsonschema_module()
    needs_validator = jsonschema.Draft202012Validator(load_schema("decision-needs.schema.json"))
    patterns = {key: re.compile(rule["pattern"]) for key, rule in rules.items()}
    built: list[dict[str, Any]] = []
    seen: set[str] = set()
    if not isinstance(entries, list):
        ctx.found.add(":identifiers", "`identifiers` is a list of entries")
        return built
    for n, raw in enumerate(entries):
        say = ctx.found.at("identifiers", n, raw.get("id") if isinstance(raw, dict) else None)
        if not isinstance(raw, dict):
            say("an identifier is an object")
            continue
        check_keys(raw, IDENTIFIER_KEYS, say)
        ident = raw.get("id")
        if not is_text(ident):
            say("missing `id`")
            continue
        if ident in seen:
            say("duplicate id in the findings file")
        seen.add(ident)
        prefix = re.match(r"[A-Za-z]+", ident)
        key = next((k for k in rules if prefix and k == prefix.group(0)), None)
        namespace = namespace_of(ident, patterns)
        if key is None:
            say(f"the prefix of {ident!r} is no namespace of identifier-scheme.yaml "
                f"({', '.join(sorted(rules))})")
            continue
        if key == "E":
            say("E- entries belong to the errata register, which this command does not write")
            continue
        if namespace is None:
            say(f"{ident!r} does not match the {key} pattern {rules[key]['pattern']}")
            continue
        rule = rules[key]
        owners = [str(p) for p in rule.get("owned_by") or []]
        if owners and f"phase{ctx.phase}" not in owners:
            say(f"{key} is allocated by {', '.join(owners)}, not phase{ctx.phase} (identifier-scheme.yaml)")
        if not is_text(raw.get("title")):
            say("missing `title`")
        refs: list[str] = []
        listed = raw.get("evidence", [])
        if not isinstance(listed, list):
            say("`evidence` is a list of evidence ids")
            listed = []
        for ref in listed:
            full = ctx.resolve(ref)
            if full is None or full not in evidence_ids:
                say(f"evidence {ref!r} resolves to no item of the evidence register")
            elif full not in refs:
                refs.append(full)
        if rule.get("requires_evidence") and not refs:
            say(f"a {key} entry cites at least one evidence item (ID-01)")
        severity = raw.get("severity")
        if severity is not None and severity not in SEVERITIES:
            say(f"severity {severity!r} is not one of {', '.join(SEVERITIES)}")
        if rule.get("requires_severity") and severity is None:
            say(f"a {key} entry carries a severity (ID-05)")
        for field in IDENTIFIER_TEXT:
            if raw.get(field) is not None and not isinstance(raw[field], str):
                say(f"`{field}` is a string")
        entry: dict[str, Any] = {"id": ident, "namespace": namespace, "phase": ctx.phase,
                                 "title": raw.get("title"), "created_at": ctx.now}
        if refs:
            entry["evidence_ids"] = refs
        for field in ("severity", "if_wrong", "cadence", "format", "path", "source", "destination"):
            if raw.get(field) is not None:
                entry[field] = raw[field]
        if raw.get("needs") is not None:
            for error in sorted(needs_validator.iter_errors(raw["needs"]), key=lambda e: list(map(str, e.path))):
                say("needs: " + ".".join(map(str, error.path or ["block"])) + ": " + error.message)
            entry["needs"] = raw["needs"]
        if raw.get("resolved_by") is not None:
            full = ctx.resolve(raw["resolved_by"])
            if full is None or full not in evidence_ids:
                say(f"resolved_by {raw['resolved_by']!r} resolves to no item of the evidence register")
            else:
                entry["resolved_by"] = full
        if raw.get("superseded_by") is not None:
            if raw["superseded_by"] not in other_ids:
                say(f"superseded_by {raw['superseded_by']!r} names no identifier or errata entry")
            else:
                entry["superseded_by"] = raw["superseded_by"]
        ctx.positions[("identifiers", ident)] = (n, ident)
        built.append(entry)
    return built


def build_matrix(ctx: Context, entries: Any, evidence_ids: set[str]) -> list[dict[str, str]]:
    jsonschema = jsonschema_module()
    validator = jsonschema.Draft202012Validator(load_schema("traceability-row.schema.json"))
    built: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    if not isinstance(entries, list):
        ctx.found.add(":matrix", "`matrix` is a list of rows")
        return built
    for n, raw in enumerate(entries):
        say = ctx.found.at("matrix", n, raw.get("workflow") if isinstance(raw, dict) else None)
        if not isinstance(raw, dict):
            say("a matrix row is an object")
            continue
        problems = len(ctx.found.lines)
        check_keys(raw, MATRIX_KEYS, say)
        workflow, step = raw.get("workflow"), raw.get("step")
        if not is_text(workflow) or not WORKFLOW_ID.fullmatch(workflow):
            say(f"workflow {workflow!r} is not WF-nnn")
        if isinstance(step, bool) or not isinstance(step, int) or step < 1:
            say(f"step {step!r} is a whole number from 1")
        for field in MATRIX_TEXT:
            if raw.get(field) is not None and not isinstance(raw[field], str):
                say(f"`{field}` is a string")
        refs: list[str] = []
        listed = raw.get("evidence")
        if not isinstance(listed, list) or not listed:
            say("`evidence` lists at least one evidence id")
            listed = []
        for ref in listed:
            full = ctx.resolve(ref)
            if full is None or full not in evidence_ids:
                say(f"evidence {ref!r} resolves to no item of the evidence register")
            elif full not in refs:
                refs.append(full)
        if len(ctx.found.lines) > problems:
            continue
        key = (workflow, str(step))
        if key in seen:
            say(f"duplicate row: {workflow} step {step} appears twice in the findings file")
        seen.add(key)
        row = {"run_id": ctx.run_id, "app_id": ctx.app, "task_id": f"{ctx.run_id}-WORKFLOW",
               "workflow_id": workflow, "step": str(step),
               **{field: raw.get(field) or "" for field in MATRIX_TEXT}, "evidence_ids": ";".join(refs)}
        for error in validator.iter_errors({**row, "step": step, "evidence_ids": refs}):
            say("schema: " + ".".join(map(str, error.path or ["row"])) + ": " + error.message)
        ctx.positions[("matrix", f"{workflow} step {step}")] = (n, workflow)
        built.append(row)
    return built


def strip(item: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in item.items() if k != "created_at"}


def merge(existing: list[dict[str, Any]], new: list[dict[str, Any]], key, replace: bool,
          say) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    """Existing items first, in order; new ones appended. Returns the merged list and what happened."""
    merged = list(existing)
    where = {key(item): i for i, item in enumerate(merged)}
    done: dict[str, list[str]] = {"added": [], "replaced": [], "unchanged": []}
    for item in new:
        label = str(key(item))
        at = where.get(key(item))
        if at is None:
            where[key(item)] = len(merged)
            merged.append(item)
            done["added"].append(label)
        elif strip(merged[at]) == strip(item):
            done["unchanged"].append(label)
        else:
            changed = sorted(k for k in {*merged[at], *item} if k != "created_at"
                             and merged[at].get(k) != item.get(k))
            if not replace:
                say(label, f"already registered with different content (differs in: "
                           f"{', '.join(changed)}); pass --replace to replace it")
                continue
            merged[at] = {**item, **({"created_at": merged[at]["created_at"]}
                                     if "created_at" in merged[at] else {})}
            done["replaced"].append(label)
    return merged, done


def conflict(ctx: Context, kind: str, label: str, message: str) -> None:
    n, ident = ctx.positions[(kind, label)]
    ctx.found.at(kind, n, ident)(message)


def find_one(output: Path, pattern: str) -> Path | None:
    found = dr._find(output, pattern)
    if len(found) > 1:
        raise Unusable(f"expected one {pattern} under {output}, found {len(found)}")
    return found[0] if found else None


def read_json_register(path: Path, app: str, rows_key: str) -> dict[str, Any]:
    try:
        register = dr.read_identifiers(path) if rows_key == "entries" else dr.read_register(path)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise Unusable(f"cannot read {path}: {error}") from None
    if not isinstance(register, dict) or not isinstance(register.get(rows_key), list):
        raise Unusable(f"{path} has no `{rows_key}` list")
    if register.get("app_id") not in (None, app):
        raise Unusable(f"{path} belongs to {register.get('app_id')!r}, not {app!r}")
    return register


def read_matrix(path: Path | None) -> list[dict[str, str]]:
    if path is None:
        return []
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise Unusable(f"cannot read {path}: {error}") from None
    if not text.strip():
        return []
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if tuple(reader.fieldnames or ()) != MATRIX_COLUMNS:
        raise Unusable(f"{path} has the columns {list(reader.fieldnames or ())}, not "
                       f"{list(MATRIX_COLUMNS)}")
    return [{k: (v or "") for k, v in row.items()} for row in reader]


def matrix_text(rows: list[dict[str, str]]) -> str:
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(MATRIX_COLUMNS)
    for row in rows:
        writer.writerow([row[c] for c in MATRIX_COLUMNS])
    return out.getvalue()


def backup(space: workspace_contract.Workspace, path: Path) -> None:
    """Keep the file a write replaces, as every command that rewrites a register does."""
    if not path.is_file():
        return
    folder = space.owned("backups")
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = folder / f"{path.stem}.{stamp}{path.suffix}"
    counter = 1
    while target.exists():
        counter += 1
        target = folder / f"{path.stem}.{stamp}-{counter}{path.suffix}"
    target.write_bytes(path.read_bytes())


def output_dir(space: workspace_contract.Workspace) -> Path:
    """`output/`, or the newest run's outputs in a workspace laid out before 2.10.0 that has any."""
    if space.is_legacy and (space.root / "runs").is_dir():
        legacy = space.output_dir()
        if legacy != space.root / "runs":
            return legacy
    return space.root / "output"


def counts(done: dict[str, list[str]]) -> dict[str, Any]:
    return {"added": len(done["added"]), "replaced": len(done["replaced"]),
            "unchanged": len(done["unchanged"]), "added_ids": done["added"],
            "replaced_ids": done["replaced"]}


def run(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    root = Path(args.app_root).expanduser().resolve()
    if not root.is_dir():
        raise Unusable(f"no such directory: {root}")
    app = read_app_id(root, args.app_id)
    now = read_now(args.now)
    findings_path = Path(args.findings)
    data = read_findings(findings_path)
    found = Findings(str(args.findings))
    summary: dict[str, Any] = {"app_id": app, "dry_run": args.dry_run, "findings": found.lines}

    check_keys(data, TOP_KEYS, lambda message: found.add("", message))
    phase = data.get("phase")
    if isinstance(phase, bool) or not isinstance(phase, int) or not 1 <= phase <= 5:
        found.add(":phase", f"phase {phase!r} is a whole number from 1 to 5")
        return 1, summary
    run_id = data.get("run_id") or f"{app}-P{phase}"
    role = data.get("role") or ROLE_BY_PHASE[phase]
    for name, value in (("run_id", run_id), ("role", role)):
        if not is_text(value):
            found.add(f":{name}", f"`{name}` is a non-empty string")
    if found.lines:
        return 1, summary
    summary.update(phase=phase, run_id=run_id)

    space = workspace_contract.Workspace(root)
    output = output_dir(space)
    evidence_file = find_one(output, "*_Evidence.json")
    identifier_file = find_one(output, "*_Identifiers.json")
    errata_file = find_one(output, "*_Errata.json")
    matrix_file = find_one(output, "*TraceabilityMatrix.csv")
    evidence_register = read_json_register(evidence_file, app, "items") if evidence_file else None
    identifier_register = read_json_register(identifier_file, app, "entries") if identifier_file else None
    errata = (read_json_register(errata_file, app, "entries")["entries"] if errata_file else [])
    old_matrix = read_matrix(matrix_file)

    ctx = Context(root, app, phase, run_id, role, now, args.allow_missing_paths, found)
    contract = evidence_classes.load_contract(PACKAGE)
    rules = scheme()

    new_evidence = build_evidence(ctx, data.get("evidence", []), contract)
    old_items = evidence_register["items"] if evidence_register else []
    evidence, evidence_done = merge(
        old_items, new_evidence, lambda i: i["id"], args.replace,
        lambda label, message: conflict(ctx, "evidence", label, message))
    known = {str(i.get("id")) for i in evidence if isinstance(i, dict)}

    old_entries = identifier_register["entries"] if identifier_register else []
    other = {str(e.get("id")) for e in old_entries if isinstance(e, dict)} | {
        str(e.get("id")) for e in errata if isinstance(e, dict)}
    new_entries = build_identifiers(ctx, data.get("identifiers", []), rules, known,
                                    other | {str(e.get("id")) for e in data.get("identifiers", [])
                                             if isinstance(e, dict)})
    entries, entry_done = merge(
        old_entries, new_entries, lambda i: i["id"], args.replace,
        lambda label, message: conflict(ctx, "identifiers", label, message))

    new_rows = build_matrix(ctx, data.get("matrix", []), known)
    rows, row_done = merge(
        old_matrix, new_rows, lambda r: f"{r['workflow_id']} step {r['step']}", args.replace,
        lambda label, message: conflict(ctx, "matrix", label, message))

    summary["unhashed"] = ctx.unhashed
    summary["registers"] = {"evidence": counts(evidence_done), "identifiers": counts(entry_done),
                            "matrix": counts(row_done)}
    if found.lines:
        return 1, summary

    # Nothing is written for a list the findings do not carry, and nothing is rewritten that did not change.
    registers = output / "registers"
    plan: list[tuple[Path, str]] = []
    if evidence_done["added"] or evidence_done["replaced"]:
        body = {"app_id": app, **(evidence_register or {}), "generated_at": now, "items": evidence}
        plan.append((evidence_file or registers / f"{app}_Evidence.json", dr.format_register(body)))
    if entry_done["added"] or entry_done["replaced"]:
        body = {"app_id": app, "run_id": run_id, **(identifier_register or {}), "generated_at": now,
                "entries": entries}
        plan.append((identifier_file or registers / f"{app}_Identifiers.json", dr.format_register(body)))
    if row_done["added"] or row_done["replaced"]:
        plan.append((matrix_file or output / f"{app}_TraceabilityMatrix.csv", matrix_text(rows)))
    if plan and errata_file is None:
        body = {"app_id": app, "run_id": run_id, "generated_at": now, "entries": []}
        plan.append((registers / f"{app}_Errata.json", dr.format_register(body)))
    summary["files"] = [path.relative_to(root).as_posix() for path, _text in plan]
    if args.dry_run:
        return 0, summary
    for path, text in plan:
        path.parent.mkdir(parents=True, exist_ok=True)
        backup(space, path)
        dr.atomic_write(path, text)
    return 0, summary


def render(summary: dict[str, Any], root: Path) -> list[str]:
    lines: list[str] = []
    for label, row in (summary.get("registers") or {}).items():
        lines.append(f"{label}: {row['added']} added, {row['replaced']} replaced, "
                     f"{row['unchanged']} unchanged")
    for ident in (summary.get("registers") or {}).get("evidence", {}).get("replaced_ids", []):
        lines.append(f"replaced evidence {ident}")
    for label in ("identifiers", "matrix"):
        for ident in (summary.get("registers") or {}).get(label, {}).get("replaced_ids", []):
            lines.append(f"replaced {label} {ident}")
    for ident in summary.get("unhashed") or []:
        lines.append(f"unhashed {ident}: no file at its path, so source_sha256 is null")
    verb = "would write" if summary["dry_run"] else "wrote"
    for rel in summary.get("files") or []:
        lines.append(f"{verb} {root / rel}")
    if not summary.get("files"):
        lines.append("nothing to write: every item is already in the registers")
    if summary["dry_run"]:
        lines.append("dry run: nothing was written")
    return lines


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--app-root", required=True, type=Path)
    parser.add_argument("--findings", required=True, type=Path)
    parser.add_argument("--app-id", help="Defaults to the manifest's app id.")
    parser.add_argument("--replace", action="store_true",
                        help="Replace an item whose content differs from the one registered; "
                             "it keeps its created_at and is listed.")
    parser.add_argument("--allow-missing-paths", action="store_true",
                        help="Cite a path that is not a file under the app root, with a null "
                             "source_sha256; such items are listed as unhashed.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Run every check and say what would change; write nothing.")
    parser.add_argument("--now", help="The ISO 8601 time to stamp new items with (default: now, UTC).")
    parser.add_argument("--json", action="store_true", help="Print the summary as JSON.")
    args = parser.parse_args(argv)
    try:
        code, summary = run(args)
    except Unusable as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    root = Path(args.app_root).expanduser().resolve()
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        for line in summary["findings"]:
            print(line, file=sys.stderr)
    elif code:
        for line in summary["findings"]:
            print(line)
        print(f"{len(summary['findings'])} finding(s): nothing was written")
    else:
        for line in render(summary, root):
            print(line)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
