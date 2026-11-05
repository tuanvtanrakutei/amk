#!/usr/bin/env python3
"""Plan a multi-screen batch: partition the screens into module groups and write one task envelope each.

The batch used to be planned by the parent agent reading prose: it partitioned the screens by
hand, wrote every envelope by hand, and the envelope template had drifted from the pipeline
(plugin manuals as inputs, Stage 5 inside the group, folders the stages now write missing, so a
correct group got a false BLOCKED). This script applies the same deterministic rules on every
run and writes data the later steps read:

  <batch dir>/batch.json              the partition, the held screens and why, the stack lock
  <batch dir>/envelope-<group>.json   one task envelope per group (scope = `write_paths`)
  <batch dir>/handoffs/               where the group agents write their handoffs

Rules (each one is a line of `MASTER_WORKFLOW.md`, nothing here is a judgement):

  1. A requested screen is HELD, never guessed, when it is absent from the registry's Active
     Screens (registration is the parent's Agent-Assisted Registration), has a `blocked` track,
     has an open blocker row in `Known_Issues.md`, is `verified` without `--refresh`, has no
     evidence directory to compute Stage 1 from, or belongs to a module whose backend or
     frontend directory the project's files do not declare.
  2. `be_mode` comes from `status_be`, `fe_mode` from `status_fe` (`not_started` Greenfield,
     `implemented` / `partial` Backfill, `verified` Refresh with `--refresh`). `doc_mode` is
     Refresh when the screen's plan (`Screen_plans/{screen}.md`, or `screens/{key}/contract.md` in the
     new layout) exists, else Backfill when either track already has
     code, else Greenfield.
  3. Screens of one module are one group. `--same-group A,B` merges screens the registry does not
     say share a frontend layout, route group or store; that is declared by the parent, never
     guessed. Inside a group the screens run by registry `priority`, then registry row order.
  4. `backend_contract_frozen` is true for a group only when every screen of it is in
     `--frozen-backend`.
  5. A group stops after Stage 4b. `batch.json`'s `after_group` lists what follows, run by the
     parent: `5` (a fresh reviewer), then `owner_review` (`owner_review.py write` per screen, the
     owner answers the page, `owner_review.py read --by`, then `errata.py apply`).

Scope. A group's `write_paths` are derived from the registry row and `PROJECT_CONFIG.md` only:
the docs folders per screen, `BACKEND_ROOT/<module>/`, `FE_PAGE_DIR/<module>/`,
`FE_API_DIR/<module>/` when set, `API_COLLECTION_DIR/<screen_key>/` when set, and the extra
paths a project declares in the optional `GROUP_EXTRA_WRITE_PATHS` config row or `--extra-write`
(a comma list; `{module}` and `{screen_key}` are replaced). A project whose stages write
elsewhere (an e2e folder, shared constants) must declare it there: a path the group needs and was
not given is a BLOCKED report, which is cheaper than a silent wrong scope. Nothing outside these
is ever listed, and `collect_batch.py --repo` checks the working tree against them afterwards.

Usage:
  python plan_batch.py --repo DIR --docs DIR --screens "A,B,C" [--out DIR] [--batch-id ID]
                       [--same-group "A,B"]... [--frozen-backend "A,B"] [--refresh "A,B"]
                       [--extra-write "PATH,PATH"] [--screens-file FILE] [--json]

`--out` defaults to <repo>/.ak/batches/<batch id>. It must be ignored by git (`.ak/` in
`.gitignore`): envelopes and logs must not reach the repository. `--json` prints batch.json's
content and nothing else.

Exit status: 0 planned (held screens are reported, not failures), 2 unusable (git does not ignore
the batch folder, an unfilled `{{...}}` in a config key the envelope needs, no plannable screen, a
name in a flag that is not a requested screen, files missing, a batch that already ran).
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import screen_paths as sp  # noqa: E402  (a sibling script: where each artifact of a screen lives)

STAGES = ["1", "2", "3a", "3b", "4a", "4b"]
STOPS_AFTER = "4b"
SERIALIZED = ["4a", "4b"]
# What a group does not run: Stage 5 (a fresh reviewer), then the owner review (the parent writes each
# screen's page, the owner answers it, the parent reads the answer and applies the errata).
AFTER_GROUP = ["5", "owner_review"]
PLUGIN = "${CLAUDE_PLUGIN_ROOT}"
TRACK_MODES = {"not_started": "Greenfield", "implemented": "Backfill", "partial": "Backfill"}
STATUSES = {"not_started", "implemented", "partial", "verified", "blocked"}
OPEN_ISSUE = {"open", "in_progress"}
# The artifacts a screen's stages write, in the old layout's order; the last two exist only in the new one.
WRITE_KINDS = ("contract", "coding-record", "tests", "evidence", "code-review", "code-review-history",
               "owner-review", "bug-report", "owner-answer", "assets")
FOLDER_KINDS = ("evidence", "assets")
BATCH_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
PLACEHOLDER = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")
COMMAND_KEYS = ("LINT_CMD", "FE_LINT_CMD", "TEST_CMD", "FE_UNIT_TEST_CMD", "FE_E2E_TEST_CMD")
EVIDENCE_KEYS = ("AK_RUN_DIR", "EVIDENCE_CODE_DIR", "EVIDENCE_UI_DIR", "EVIDENCE_OUTPUT_DIR",
                 "EVIDENCE_INTERVIEW_DIR", "EVIDENCE_DOCUMENT_DIR")
RULE_DOC_KEYS = ("BACKEND_RULES_DOC", "FRONTEND_RULES_DOC", "CONVENTIONS_DOC")
# Every key the envelope reads. An unfilled placeholder in any of them refuses the plan, because
# the path or command it would have produced is exactly the one an agent would invent.
NEEDED_KEYS = (("BACKEND_ROOT", "FRONTEND_ROOT", "FE_PAGE_DIR", "FE_API_DIR", "API_COLLECTION_DIR",
                "TABLE_MAP_DOC", "FE_PATTERN_DOCS", "UI_DESIGN_DOC", "GROUP_EXTRA_WRITE_PATHS")
               + RULE_DOC_KEYS + EVIDENCE_KEYS + COMMAND_KEYS)


class PlanError(Exception):
    """The plan cannot be made at all (exit 2)."""


def read(path: str) -> str:
    return io.open(path, encoding="utf-8-sig", errors="replace").read()


def norm(path: str) -> str:
    return os.path.abspath(path).replace("\\", "/")


def folder(path: str) -> str:
    return norm(path).rstrip("/") + "/"


# --------------------------------------------------------------------------- inputs


def table_cells(line: str) -> list[str]:
    return [c.strip().strip("*` ") for c in line.strip().strip("|").split("|")]


def registry_rows(text: str) -> list[dict[str, str]]:
    """Rows of the Active Screens table (the one carrying both status columns), by header name."""
    header: list[str] | None = None
    rows: list[dict[str, str]] = []
    for line in text.split("\n"):
        line = line.rstrip("\r")
        if not line.startswith("|"):
            if header is not None:
                break
            continue
        cells = table_cells(line)
        if header is None:
            lowered = [c.lower() for c in cells]
            if "status_be" in lowered and "status_fe" in lowered:
                header = lowered
            continue
        if set(line.strip()) <= set("|-: "):
            continue
        row = dict(zip(header, cells))
        if not row.get("screen") or any("{{" in v for v in row.values()):
            continue
        rows.append(row)
    return rows


def config_values(text: str) -> dict[str, str]:
    """`| KEY | value | notes |` rows, backticks stripped; later rows never replace earlier ones."""
    values: dict[str, str] = {}
    for m in re.finditer(r"^\|\s*`([A-Z][A-Z0-9_]*)`\s*\|([^|]*)\|", text, re.M):
        values.setdefault(m.group(1), m.group(2).strip().strip("`").strip())
    return values


def config_modules(text: str) -> dict[str, str]:
    """module -> url prefix, from the Modules table of section 3."""
    if "### Modules" not in text:
        return {}
    block = text.split("### Modules", 1)[1].split("\n#", 1)[0]
    modules: dict[str, str] = {}
    for line in block.split("\n"):
        line = line.rstrip("\r")
        if not line.startswith("|") or set(line.strip()) <= set("|-: "):
            continue
        cells = table_cells(line)
        if not cells[0] or cells[0].lower() == "module" or "{{" in cells[0]:
            continue
        modules.setdefault(cells[0], cells[1] if len(cells) > 1 else "")
    return modules


def resolve_values(values: dict[str, str], docs_value: str) -> dict[str, str]:
    """Replace `{{KEY}}` inside a value with another filled key; what stays `{{...}}` is unfilled."""
    known = dict(values)
    if "{{" in known.get("DOCS_DIR", "{{"):
        known["DOCS_DIR"] = docs_value

    def fill(m: re.Match) -> str:
        replacement = known.get(m.group(1), "{{")
        return m.group(0) if "{{" in replacement else replacement

    out = {}
    for key, value in values.items():
        for _ in range(3):
            value = PLACEHOLDER.sub(fill, value)
        out[key] = value
    return out


def applicable(value: str) -> bool:
    return bool(value) and not value.lower().startswith("n/a") and "{{" not in value


def blocker_rows(text: str) -> list[tuple[int, str, list[str]]]:
    """(row number, why, affected names) of the open rows that block: a `blocker` type, or a HIGH
    `traceability` row (`TRACEBACK_GATES.md`: HIGH blocks and prompts at once)."""
    found = []
    for line in text.split("\n"):
        m = re.match(r"^\|\s*(\d+)\s*\|", line)
        if not m:
            continue
        fields = line.rstrip("\r").split("|")
        if len(fields) != 10:
            continue
        kind = fields[3].strip().strip("*` ").lower()
        status = fields[6].strip().strip("*` ").lower()
        word = status.split("(")[0].strip()
        if word not in OPEN_ISSUE:
            continue
        if kind == "blocker" or (kind == "traceability" and "(high)" in status.replace(" ", "")):
            affected = [a.strip().strip("`") for a in re.split(r"[,;、]", fields[5])]
            found.append((int(m.group(1)), kind, [a for a in affected if a]))
    return found


# --------------------------------------------------------------------------- git


def git_ignored(repo: str, path: str) -> bool | None:
    """True ignored, False tracked-able, None when the path is outside the repository."""
    inside = os.path.normcase(os.path.abspath(path)).startswith(
        os.path.normcase(os.path.abspath(repo)) + os.sep)
    try:
        proc = subprocess.run(["git", "-C", repo, "check-ignore", "-q", path], capture_output=True)
    except OSError as exc:
        raise PlanError("git could not be run: %s" % exc)
    if proc.returncode == 0:
        return True
    if proc.returncode == 1:
        return False
    if not inside:
        return None
    raise PlanError("%s is not a git repository, so it cannot be checked that the batch folder is "
                    "ignored" % repo)


# --------------------------------------------------------------------------- planning


def split_list(text: str) -> list[str]:
    return [p.strip() for p in (text or "").split(",") if p.strip()]


def extra_path(under_repo, template: str, module: str, screen_key: str) -> str:
    """A declared extra write path: a trailing `/` or no extension means a folder."""
    path = under_repo(template.replace("{module}", module).replace("{screen_key}", screen_key))
    return folder(path) if template.endswith("/") or not os.path.splitext(template)[1] else norm(path)


def mode_of(status: str) -> str:
    """`verified` only reaches here for a screen the user asked to refresh."""
    return "Refresh" if status == "verified" else TRACK_MODES[status]


def build_plan(repo: str, docs: str, requested: list[str], out: str, batch_id: str,
               same_groups: list[list[str]], frozen: set[str], refresh: set[str],
               extra_write: list[str]) -> tuple[dict, dict[str, dict], list[str]]:
    registry_path = os.path.join(docs, "Screens_Registry.md")
    config_path = os.path.join(docs, "PROJECT_CONFIG.md")
    for path in (registry_path, config_path):
        if not os.path.isfile(path):
            raise PlanError("%s not found" % path)

    names = set(requested)
    for label, group in (("--frozen-backend", frozen), ("--refresh", refresh),
                         ("--same-group", {s for g in same_groups for s in g})):
        stray = sorted(group - names)
        if stray:
            raise PlanError("%s names %s, which %s not in --screens" %
                            (label, ", ".join(stray), "is" if len(stray) == 1 else "are"))

    ignored = git_ignored(repo, out)
    if ignored is False:
        raise PlanError("git does not ignore %s: envelopes and logs must not reach the repository; "
                        "add `.ak/` to .gitignore, or pass --out under an ignored folder" % out)

    config_text = read(config_path)
    docs_value = os.path.relpath(docs, repo).replace("\\", "/")
    raw = config_values(config_text)
    cfg = resolve_values(raw, docs_value)
    unfilled = sorted(k for k in NEEDED_KEYS if "{{" in cfg.get(k, ""))
    if unfilled:
        raise PlanError("PROJECT_CONFIG.md has an unfilled {{...}} in %s: fill it, or write `n/a` and "
                        "a reason; the envelope would otherwise carry a guessed path" % ", ".join(unfilled))
    modules = config_modules(config_text)

    def path_of(key: str) -> str | None:
        value = cfg.get(key, "")
        return value if applicable(value) else None

    def under_repo(value: str) -> str:
        return value if os.path.isabs(value) else os.path.join(repo, value)

    backend_root, page_dir, api_dir = path_of("BACKEND_ROOT"), path_of("FE_PAGE_DIR"), path_of("FE_API_DIR")
    collection = path_of("API_COLLECTION_DIR")
    extras = split_list(cfg.get("GROUP_EXTRA_WRITE_PATHS", "") if path_of("GROUP_EXTRA_WRITE_PATHS") else "")
    extras += extra_write
    docs_abs = norm(docs)

    rows = registry_rows(read(registry_path))
    by_name: dict[str, tuple[int, dict[str, str]]] = {}
    for index, row in enumerate(rows):
        by_name.setdefault(row["screen"], (index, row))
    issues_path = os.path.join(docs, "Known_Issues.md")
    blockers = blocker_rows(read(issues_path)) if os.path.isfile(issues_path) else []

    held: list[dict[str, str]] = []
    plannable: list[dict] = []
    warnings: list[str] = []
    no_evidence = cfg.get("AK_RUN_DIR", "").lower().startswith("n/a")

    def hold(screen: str, reason: str) -> None:
        held.append({"screen": screen, "reason": reason})

    for screen in requested:
        if screen not in by_name:
            hold(screen, "unregistered")
            continue
        index, row = by_name[screen]
        key, module = row.get("screen_key", ""), row.get("module", "")
        status_be, status_fe = row.get("status_be", ""), row.get("status_fe", "")
        bad = [s for s in (status_be, status_fe) if s not in STATUSES]
        if "blocked" in (status_be, status_fe):
            hold(screen, "status blocked")
        elif bad:
            hold(screen, "unknown status %s" % (bad[0] or "(empty)"))
        elif not key:
            hold(screen, "no screen_key in the registry row")
        elif not module:
            hold(screen, "no module in the registry row")
        else:
            hits = sorted(n for n, _kind, affected in blockers if screen in affected or key in affected)
            if hits:
                more = " (also %s)" % ", ".join("#%d" % n for n in hits[1:]) if hits[1:] else ""
                hold(screen, "open blocker row #%d%s" % (hits[0], more))
            elif "verified" in (status_be, status_fe) and screen not in refresh:
                hold(screen, "already verified; pass --refresh to refresh it")
            elif no_evidence:
                hold(screen, "no evidence")
            elif not (backend_root and page_dir and module in modules):
                hold(screen, "no backend/frontend directory declared for module %s" % module)
            else:
                plan = sp.artifact(docs, screen, key, "contract")
                plan_exists = os.path.isfile(plan)
                coded = "not_started" != status_be or "not_started" != status_fe
                priority = row.get("priority", "")
                plannable.append({
                    "screen": screen, "screen_key": key, "module": module, "order": index,
                    "doc_mode": "Refresh" if plan_exists else ("Backfill" if coded else "Greenfield"),
                    "be_mode": mode_of(status_be), "fe_mode": mode_of(status_fe),
                    "fe_route": row.get("fe_route", ""),
                    "priority": int(priority) if priority.isdigit() else None,
                })
    if not plannable:
        raise PlanError("no requested screen can be planned: %s" %
                        ("; ".join("%s (%s)" % (h["screen"], h["reason"]) for h in held) or "none requested"))

    # Union-find: same module, plus the groups the parent declared.
    parent = {p["screen"]: p["screen"] for p in plannable}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        parent[find(a)] = find(b)

    first_of_module: dict[str, str] = {}
    for p in plannable:
        union(p["screen"], first_of_module.setdefault(p["module"], p["screen"]))
    for group in same_groups:
        members = [s for s in group if s in parent]
        for other in members[1:]:
            union(members[0], other)

    members_by_root: dict[str, list[dict]] = {}
    for p in plannable:
        members_by_root.setdefault(find(p["screen"]), []).append(p)
    groups = []
    for members in members_by_root.values():
        members.sort(key=lambda p: (p["priority"] is None, p["priority"] or 0, p["order"]))
        group_modules = sorted({p["module"] for p in members})
        groups.append({"id": "+".join(group_modules), "modules": group_modules, "members": members})
    groups.sort(key=lambda g: g["id"])

    lock = norm(os.path.join(repo, ".ak", "locks", "stack.lock"))
    handoffs_abs = folder(os.path.join(out, "handoffs"))
    wrap = ["python", PLUGIN + "/modernize/scripts/stack_lock.py", "--lock", lock, "--"]

    def project_doc(name: str, owned_by_plugin: bool) -> str | None:
        for base in (docs, repo):
            candidate = os.path.join(base, name)
            if os.path.isfile(candidate):
                return norm(candidate)
        if not owned_by_plugin:
            warnings.append("%s is named in PROJECT_CONFIG.md but was not found; left out of input_paths" % name)
        return None

    inputs = [norm(config_path)]
    for key in RULE_DOC_KEYS:                       # a plugin default has no project file: left out
        value = path_of(key)
        found = project_doc(value, True) if value else None
        if found:
            inputs.append(found)
    for key in ("TABLE_MAP_DOC", "UI_DESIGN_DOC"):
        value = path_of(key)
        found = project_doc(value, False) if value else None
        if found:
            inputs.append(found)
    for name in split_list(path_of("FE_PATTERN_DOCS") or ""):
        found = project_doc(name.strip("`"), False)
        if found:
            inputs.append(found)
    for key in EVIDENCE_KEYS:
        value = path_of(key)
        if value:
            target = os.path.normpath(under_repo(value))
            inputs.append(folder(target))
    commands = [cfg[k] for k in COMMAND_KEYS if path_of(k)]
    inputs = list(dict.fromkeys(inputs))

    envelopes: dict[str, dict] = {}
    batch_groups = []
    for group in groups:
        gid, members = group["id"], group["members"]
        writes: list[str] = []
        for p in members:
            s, k = p["screen"], p["screen_key"]
            for kind in WRITE_KINDS:   # the screen's own artifacts, in the layout the screen is in
                path = sp.artifact(docs_abs, s, k, kind)
                if path is not None:
                    writes.append(folder(str(path)) if kind in FOLDER_KINDS else norm(str(path)))
            if collection:
                writes.append(folder(os.path.join(under_repo(collection), k)))
            writes += [extra_path(under_repo, e, p["module"], k) for e in extras]
        for module in group["modules"]:
            writes.append(folder(os.path.join(under_repo(backend_root), module)))
            writes.append(folder(os.path.join(under_repo(page_dir), module)))
            if api_dir:
                writes.append(folder(os.path.join(under_repo(api_dir), module)))
        writes.append(handoffs_abs)
        envelope_name = "envelope-%s.json" % gid
        screen_names = [p["screen"] for p in members]
        envelopes[envelope_name] = {
            "task_id": "%s-GRP-%s" % (batch_id, gid), "run_id": batch_id, "role": "screen_group",
            "module": gid,
            "screens": [{k: p[k] for k in ("screen", "screen_key", "doc_mode", "be_mode", "fe_mode",
                                           "fe_route", "priority")} for p in members],
            "screen_order": screen_names, "stages": list(STAGES), "stops_after": STOPS_AFTER,
            "backend_contract_frozen": all(s in frozen for s in screen_names),
            "cards_dir": PLUGIN + "/modernize/cards",
            "input_paths": inputs,
            "write_paths": list(dict.fromkeys(writes)),
            "forbidden_writes": [docs_abs + "/Screens_Registry.md", docs_abs + "/Known_Issues.md"],
            "commands_allowed": commands,
            "stack_lock": {"lock": lock, "wrap": wrap, "stages": list(SERIALIZED)},
            "handoff_path": handoffs_abs + "{screen_key}.json",
            "instructions": instructions(),
        }
        batch_groups.append({"id": gid, "module": gid, "screens": screen_names,
                             "envelope": envelope_name, "handoffs_dir": "handoffs"})

    batch = {
        "version": 1, "batch_id": batch_id, "created_by": "plan_batch.py", "repo": norm(repo),
        "docs_dir": docs_abs, "batch_dir": norm(out), "requested": requested,
        "groups": batch_groups, "held": held,
        "stack": {"lock": lock, "serialized_stages": list(SERIALIZED)},
        "group_stages": list(STAGES), "after_group": list(AFTER_GROUP),
    }
    return batch, envelopes, warnings


def instructions() -> list[str]:
    return [
        "Run the screens in screen_order sequentially. Never start a screen before the previous one reaches "
        "stops_after or is reported blocked.",
        "Write only inside write_paths. A needed path outside them is a blocked report to the parent, not a "
        "decision to make.",
        "Read the stage cards in cards_dir when you reach their stage, every part of each (part 1's header names "
        "them), and the project documents in input_paths. "
        "Do not read the plugin manuals unless a card's Source line sends you there.",
        "Registry rows and issue rows are returned in the handoff for the parent to write. Never edit "
        "forbidden_writes.",
        "Run 3a and 3b concurrently only when backend_contract_frozen is true.",
        "Run only the commands in commands_allowed, and only in check or read mode where the command has such a "
        "mode. Never run a formatter or a --fix flag over a whole change list.",
        "Run the commands of stages 4a and 4b through stack_lock.wrap: the wrap list, then the command. The "
        "groups share one backend container and its test database, so two suites must not overlap.",
        "Work on the branch the checkout is on, and never switch it: the groups and the parent share this "
        "checkout. Work that needs another branch is a blocked report; the parent runs it through "
        "dev_stack.py worktree.",
        "Stop each screen after stops_after (4b). On a frontend track return the UI states record's path as "
        "sheet_path and the intended rows; do not start Stage 5 or the owner review. Nobody asks the owner "
        "during a group. The parent starts a fresh Stage 5 reviewer, then writes each approved screen's owner "
        "review page (owner_review.py write); the owner answers the page, then the parent runs owner_review.py "
        "read --by and errata.py apply.",
        "Record each decision (adr.py record) and erratum (errata.py record) as a command and return it in the "
        "handoff's intended_records for the parent to run, in order; never run it yourself. Name only screens of "
        "this group.",
        "On a HIGH gate finding, stop that screen, record it in the handoff, and continue with the next screen. "
        "Do not prompt the user.",
        "Write one handoff per screen at handoff_path (replace {screen_key}): stages completed, artifacts "
        "written, gate verdicts, commands run, intended registry row, intended issue rows, HIGH findings, "
        "blockers, sheet_path, and status. complete means the screen reached stops_after.",
    ]


# --------------------------------------------------------------------------- output


def dump(obj: dict) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def write_atomic(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    os.replace(tmp, path)


def summary(batch: dict, envelopes: dict[str, dict], warnings: list[str]) -> str:
    lines = ["Batch %s" % batch["batch_id"], "  folder: %s" % batch["batch_dir"], "",
             "%-24s %-5s %-4s %-12s %-12s %-12s" % ("group / screen", "prio", "frz", "doc_mode", "be_mode", "fe_mode")]
    for group in batch["groups"]:
        envelope = envelopes[group["envelope"]]
        lines.append("%s  (%d screen%s)" % (group["id"], len(group["screens"]), "" if len(group["screens"]) == 1 else "s"))
        for item in envelope["screens"]:
            lines.append("  %-22s %-5s %-4s %-12s %-12s %-12s" % (
                item["screen"], item["priority"] if item["priority"] is not None else "-",
                "yes" if envelope["backend_contract_frozen"] else "no",
                item["doc_mode"], item["be_mode"], item["fe_mode"]))
    lines.append("")
    if batch["held"]:
        lines.append("Held (not planned):")
        lines += ["  %s: %s" % (h["screen"], h["reason"]) for h in batch["held"]]
    else:
        lines.append("Held: none")
    if warnings:
        lines += [""] + ["Note: " + w for w in warnings]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--repo", required=True, help="the project checkout")
    ap.add_argument("--docs", "--docs-dir", dest="docs", required=True, help="the project's docs folder (Screens_Registry.md, PROJECT_CONFIG.md)")
    ap.add_argument("--screens", default="", help="comma list of registry `screen` values, verbatim")
    ap.add_argument("--screens-file", help="one registry `screen` per line (# starts a comment)")
    ap.add_argument("--out", help="batch folder (default <repo>/.ak/batches/<batch id>); must be git-ignored")
    ap.add_argument("--batch-id", help="default: the UTC time, 20261027T101500Z")
    ap.add_argument("--same-group", action="append", default=[], metavar="A,B",
                    help="screens that share a frontend layout, route group or store; repeatable")
    ap.add_argument("--frozen-backend", default="", help="screens whose Stage 2 backend contract is frozen")
    ap.add_argument("--refresh", default="", help="verified screens to refresh")
    ap.add_argument("--extra-write", default="", help="more folders every group may write; {module}, {screen_key}")
    ap.add_argument("--json", action="store_true", help="print batch.json's content and nothing else")
    args = ap.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):        # a console that cannot show a screen name must not crash
        try:
            stream.reconfigure(errors="backslashreplace")
            if args.json and stream is sys.stdout:
                stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

    try:
        requested = split_list(args.screens)
        if args.screens_file:
            requested += [ln.strip() for ln in read(args.screens_file).split("\n")
                          if ln.strip() and not ln.strip().startswith("#")]
        requested = list(dict.fromkeys(requested))
        if not requested:
            raise PlanError("no screens requested: pass --screens or --screens-file")
        repo, docs = os.path.abspath(args.repo), os.path.abspath(args.docs)
        if not os.path.isdir(repo):
            raise PlanError("--repo %s is not a folder" % args.repo)
        batch_id = args.batch_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        if not BATCH_ID.fullmatch(batch_id):
            raise PlanError("--batch-id %r: use letters, digits, '.', '_' and '-'" % batch_id)
        out = os.path.abspath(args.out) if args.out else os.path.join(repo, ".ak", "batches", batch_id)
        batch, envelopes, warnings = build_plan(
            repo, docs, requested, out, batch_id,
            [split_list(g) for g in args.same_group], set(split_list(args.frozen_backend)),
            set(split_list(args.refresh)), split_list(args.extra_write))
        if os.path.isfile(os.path.join(out, "run.json")) or (
                os.path.isdir(os.path.join(out, "handoffs"))
                and any(n.endswith(".json") for n in os.listdir(os.path.join(out, "handoffs")))):
            raise PlanError("%s already ran (run.json or handoffs exist); use a new --batch-id" % out)
    except (PlanError, OSError) as exc:
        print("plan_batch: %s" % exc, file=sys.stderr)
        return 2

    for name, envelope in envelopes.items():
        write_atomic(os.path.join(out, name), dump(envelope))
    os.makedirs(os.path.join(out, "handoffs"), exist_ok=True)
    write_atomic(os.path.join(out, "batch.json"), dump(batch))

    if args.json:
        sys.stdout.write(dump(batch))
    else:
        sys.stdout.write(summary(batch, envelopes, warnings))
    return 0


if __name__ == "__main__":
    sys.exit(main())
