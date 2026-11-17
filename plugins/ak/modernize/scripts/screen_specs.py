#!/usr/bin/env python3
"""Stage 4b: say which end-to-end specs to run for one screen, from the paths its branch changed.

    python3 screen_specs.py --docs DIR --screen <screen> [--repo DIR] [--base REV] [--json]

The whole end-to-end suite after every round costs minutes and found nothing on measured runs, while
running only the screen's own spec can miss a regression in a neighbour. This script reads the changed
paths (the branch against `--base`, the working tree and untracked files) and places each one:

  not code      under the docs folder, `.ak/` or `.claude/`: selects nothing
  registration  matches `FE_E2E_SELECTS_NONE` (a router, a constants index): selects nothing
  a spec        a screen's spec or its snapshots: selects that screen
  runner        anything else under the spec folder (helpers, fixtures, page objects): whole suite
  owned         under a module's frontend pages, frontend api or backend folder: selects every
                screen of that module, and the screens of other modules whose code imports the file;
                or under a path a screen's `owns` cell names: selects that screen (and any other
                screen that owns it), and the screens whose code imports the file
  shared        under the frontend or backend root and owned by no module: whole suite
  unknown       anything else: whole suite

The screen's own spec always runs. Whatever cannot be placed selects the whole suite and the output
says why: the script never selects less without a rule that says so, and a path added to the changes
never removes a spec. Selection needs the config row `FE_E2E_SPEC` (a screen's spec path with
`{screen_key}`, `{module}` or `{url_segment}` in it) or an `e2e_spec` cell in at least one row of the
registry's Active Screens table; without either selection is off and the whole suite runs.
`FE_E2E_SPEC_ARGS` says how spec paths reach the runner (`append`, `after --`, `n/a`).

Two optional registry columns say what a pattern and a module folder cannot:
  e2e_spec  the screen's spec, one repository-relative path; it wins over `FE_E2E_SPEC` for that row
  owns      comma-separated repository-relative paths the screen owns (`dir/` a folder, otherwise a
            file); it replaces the module folders as that row's ownership. A path some row's `owns`
            covers belongs to those rows alone; the module folders only place the paths no `owns`
            covers, and only for rows without `owns`. A path under a module folder that nothing owns
            is shared
For a backend `.py` file owned through `owns` the importers are matched by file (its dotted module path
or the tail of it), not by module: an importer owned by another screen adds that screen, one in
`FE_E2E_SELECTS_NONE` adds nothing, any other importer selects the whole suite. A backend file of
another kind owned through `owns` has no importers to check.

The import check is a text scan, not a resolver: it follows relative and aliased specifiers and
module-level Python imports, and treats a file it cannot read as unplaced. A project that loads
files some other way (a registry built from file names, string paths) should list them in
`FE_E2E_SELECTS_NONE` only when they truly select nothing.

Exit status: 0 a report, including a whole-suite selection for a stated reason and selection off;
1 findings exist (the own spec is missing, a selected screen past `not_started` has no spec, `npm run`
with `append`), always with the whole suite; 2 an input cannot be used, in which case run the whole
suite. Reads files, writes nothing. Stdlib only.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import posixpath
import re
import shlex
import sys
from pathlib import Path
from typing import Any, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_batch as pb  # noqa: E402  (a sibling script: config rows and their `{{KEY}}` resolution)
import screen_record as sr  # noqa: E402  (a sibling script: the registry tables, the changed paths)

Problem = sr.Problem

CODE_SUFFIXES = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte")
SPECIFIER = re.compile(r"""(?:from\s+|import\s*\(\s*|import\s+|require\s*\(\s*)["']([^"']+)["']""")
PY_FROM = re.compile(r"^[ \t]*from[ \t]+([\w.]+)[ \t]+import[ \t]+([^\n#]*)", re.M)
PY_IMPORT = re.compile(r"^[ \t]*import[ \t]+([^\n#]*)", re.M)
# The file-level check also reads a parenthesised name list that runs over several lines.
PY_FROM_FILE = re.compile(r"^[ \t]*from[ \t]+(\.*[\w.]*)[ \t]+import[ \t]+(\([^)]*\)|(?:[^\n#\\]|\\\n)*)", re.M)
NPM_RUN = re.compile(r"(?<![\w.-])npm\s+run\b")   # not `pnpm run`, which takes the paths as they are
TOKENS = ("{screen_key}", "{module}", "{url_segment}")
SKIP_DIRS = {"node_modules", ".git"}
NOT_CODE = (".ak", ".claude")
CAP = 20
OFF_TEXT = ("Selection is off: PROJECT_CONFIG.md sets no FE_E2E_SPEC and no registry row has an e2e_spec, so run the whole suite. "
            "To turn it on, add the row\n  `FE_E2E_SPEC` with the path of a screen's spec, `{screen_key}` in it "
            "(e.g. frontend/e2e/{screen_key}.spec.ts), or give each screen's spec in the registry column `e2e_spec`.")


# ---------------------------------------------------------------- small helpers

def norm_path(value: str) -> str:
    out = value.replace("\\", "/").strip()
    while out.startswith("./"):
        out = out[2:]
    out = out.strip("/")
    return "" if out == "." else out


def under(path: str, folder: str | None) -> bool:
    """`folder` None is a setting that is not set: nothing is under it. "" is the repository root."""
    return folder is not None and (folder == "" or path == folder or path.startswith(folder + "/"))


def join(*parts: str) -> str:
    return "/".join(p for p in parts if p)


def strip_code(path: str) -> str:
    for suffix in CODE_SUFFIXES:
        if path.endswith(suffix):
            path = path[: -len(suffix)]
            break
    return path[: -len("/index")] if path.endswith("/index") else path


def listed(items: list[str]) -> str:
    shown = ", ".join(items[:CAP])
    return shown + (f" and {len(items) - CAP} more" if len(items) > CAP else "")


def spec_regex(template: str, row: dict[str, str]) -> re.Pattern[str]:
    """The template as a regular expression: `*` inside a name, `**` across folders, tokens filled from the row."""
    parts = re.split("(" + "|".join(re.escape(t) for t in TOKENS) + ")", template)
    out = []
    for part in parts:
        if part in TOKENS:
            out.append(re.escape(row.get(part[1:-1], "")))
            continue
        i = 0
        while i < len(part):
            if part.startswith("**/", i):
                out.append("(?:.*/)?")
                i += 3
            elif part.startswith("**", i):
                out.append(".*")
                i += 2
            elif part[i] == "*":
                out.append("[^/]*")
                i += 1
            else:
                out.append(re.escape(part[i]))
                i += 1
    return re.compile("".join(out) + r"\Z")


def spec_folder_of(template: str) -> str:
    """The literal folders of the template, before its first `{` or `*`."""
    prefix = re.split(r"[{*]", template, maxsplit=1)[0]
    return norm_path(prefix.rsplit("/", 1)[0]) if "/" in prefix else ""


def walk_files(repo: Path, folder: str) -> list[str]:
    found: list[str] = []
    start = repo / folder if folder else repo
    for root, dirs, files in os.walk(start):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in files:
            found.append(os.path.relpath(os.path.join(root, name), repo).replace(os.sep, "/"))
    return sorted(found)


def package_folder(repo: Path, folder: str | None) -> str | None:
    """The nearest folder at or above `folder` that holds a package.json, inside the repository."""
    if folder is None:
        return None
    parts = folder.split("/") if folder else []
    while True:
        here = "/".join(parts)
        if (repo / here / "package.json" if here else repo / "package.json").is_file():
            return here
        if not parts:
            return None
        parts.pop()


# ---------------------------------------------------------------- inputs

def read_registry(docs: Path) -> list[dict[str, str]]:
    path = docs / "Screens_Registry.md"
    if not path.is_file():
        raise Problem(f"{path} does not exist")
    rows: list[dict[str, str]] = []
    for _, header, data in sr.find_tables(sr.read_text(path).split("\n")):
        if {"screen", "screen_key", "status_be", "status_fe"} <= set(header):
            for r in data:
                row = {k: sr.plain(v) for k, v in sr.row_dict(header, r).items()}
                if row.get("screen_key") and not any("{{" in v for v in row.values()):
                    rows.append(row)
    if not rows:
        raise Problem(f"{path.name} has no table with screen, screen_key, status_be and status_fe columns")
    return rows


def read_config(docs: Path, repo: Path) -> dict[str, str]:
    path = docs / "PROJECT_CONFIG.md"
    if not path.is_file():
        raise Problem(f"{path} does not exist")
    try:
        shown = docs.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        shown = docs.resolve().as_posix()
    return pb.resolve_values(pb.config_values(sr.read_text(path)), shown)


def parse_owns(cell: str) -> list[str]:
    """The paths of an `owns` cell. An entry that names the repository root is dropped: it would own everything."""
    out: list[str] = []
    for item in cell.split(","):
        path = norm_path(item)
        if path and path not in out:
            out.append(path)
    return out


class Claim(NamedTuple):
    """Who owns a changed path, and how: `rows` are screen keys, `via` says where the ownership was declared."""
    kind: str                 # `frontend` or `backend`
    rows: tuple[str, ...]
    via: str                  # `module default` or `registry owns`
    module: str | None


class Context:
    """What one run knows: the config, the registry, the changed paths and the file indexes it builds on demand."""

    def __init__(self, repo: Path, docs: Path, rows: list[dict[str, str]], own: dict[str, str], values: dict[str, str]):
        self.repo, self.rows, self.own, self.values = repo, rows, own, values
        self.template = norm_path(self.raw("FE_E2E_SPEC") or "")
        self.row_spec = {r["screen_key"]: norm_path(r["e2e_spec"]) for r in rows if norm_path(r.get("e2e_spec", ""))}
        self.row_owns = {r["screen_key"]: parse_owns(r["owns"]) for r in rows if parse_owns(r.get("owns", ""))}
        self.selection_on = bool(self.template or self.row_spec)
        # None: no pattern, so no folder is a spec folder because of it ("" would be the repository root).
        self.spec_folder = spec_folder_of(self.template) if self.template else None
        self.spec_dirs = [self.spec_folder] if self.spec_folder is not None else []
        for spec in self.row_spec.values():
            folder = posixpath.dirname(spec)
            # A spec at the repository root names no folder: every path would be runner code.
            if folder and folder not in self.spec_dirs:
                self.spec_dirs.append(folder)
        self.frontend = self.path("FRONTEND_ROOT")
        self.backend = self.path("BACKEND_ROOT")
        self.page_dir = self.path("FE_PAGE_DIR")
        self.api_dir = self.path("FE_API_DIR")
        self.none_entries = [e.strip().replace("\\", "/") for e in (self.raw("FE_E2E_SELECTS_NONE") or "").split(",") if e.strip()]
        self.modules: dict[str, list[dict[str, str]]] = {}
        for r in rows:
            if r.get("module"):
                self.modules.setdefault(r["module"], []).append(r)
        skipped = [n for n in NOT_CODE]
        configured = self.path("DOCS_DIR")
        if configured:
            skipped.append(configured)
        try:
            actual = docs.resolve().relative_to(repo.resolve()).as_posix()
            if actual != ".":
                skipped.append(actual)
        except ValueError:
            pass
        self.not_code = tuple(skipped)
        self.changed: dict[str, str] = {}
        self.package: str | None = None
        self._spec_files: list[str] | None = None
        self._rx: dict[str, re.Pattern[str]] = {}
        self._specs: dict[str, list[str]] = {}
        self._claims: dict[str, list[Claim]] = {}
        self._frontend_index: list[tuple[str, list[str]]] | None = None
        self._backend_index: list[tuple[str, str]] | None = None
        self._backend_hits: dict[str, list[str]] = {}
        self._file_hits: dict[str, list[str]] = {}
        self.unreadable: list[str] = []

    def raw(self, key: str) -> str | None:
        value = self.values.get(key)
        return value if value is not None and pb.applicable(value) else None

    def path(self, key: str) -> str | None:
        value = self.raw(key)
        return None if value is None else norm_path(value)

    # -- specs

    def spec_files(self) -> list[str]:
        if self._spec_files is None:
            self._spec_files = walk_files(self.repo, self.spec_folder) if self.spec_folder is not None else []
        return self._spec_files

    def spec_source(self, row: dict[str, str]) -> str:
        """Where the row's spec comes from: its own registry cell, the config pattern, or nowhere."""
        if row["screen_key"] in self.row_spec:
            return "registry e2e_spec"
        return "FE_E2E_SPEC" if self.template else "none"

    def spec_hint(self, row: dict[str, str]) -> str | None:
        """What a finding names as the place of the row's spec."""
        return self.row_spec.get(row["screen_key"]) or self.template or None

    def regex_of(self, row: dict[str, str]) -> re.Pattern[str]:
        key = row["screen_key"]
        if key not in self._rx:
            self._rx[key] = spec_regex(self.template, row)
        return self._rx[key]

    def specs_of(self, row: dict[str, str]) -> list[str]:
        key = row["screen_key"]
        if key not in self._specs:
            if key in self.row_spec:
                spec = self.row_spec[key]
                self._specs[key] = [spec] if (self.repo / spec).is_file() else []
            elif self.template:
                rx = self.regex_of(row)
                self._specs[key] = [f for f in self.spec_files() if rx.match(f)]
            else:
                self._specs[key] = []
        return self._specs[key]

    def spec_hits(self, path: str) -> list[dict[str, str]]:
        return [r for r in self.rows if self.is_spec_of(r, path)]

    def is_spec_of(self, row: dict[str, str], path: str) -> bool:
        spec = self.row_spec.get(row["screen_key"])
        if spec:
            # The file, its snapshot folder (`<name>-snapshots`) or a folder named after it, beside the spec.
            if path == spec:
                return True
            folder = posixpath.dirname(spec)
            if not under(path, folder):
                return False
            name = posixpath.basename(spec)
            rest = path[len(folder) + 1:] if folder else path
            return any(seg == name or seg.startswith(name + "-") for seg in rest.split("/"))
        if not self.template:
            return False
        if self.regex_of(row).match(path):
            return True
        if not under(path, self.spec_folder):
            return False
        names = {posixpath.basename(f) for f in self.specs_of(row)}
        rest = path[len(self.spec_folder) + 1:] if self.spec_folder else path
        return any(seg == n or seg.startswith(n + "-") for seg in rest.split("/") for n in names)

    def in_spec_folder(self, path: str) -> bool:
        return any(under(path, folder) for folder in self.spec_dirs)

    # -- ownership

    def owns_source(self, row: dict[str, str]) -> str:
        if row["screen_key"] in self.row_owns:
            return "registry owns"
        return "module default" if row.get("module") else "none"

    def claims_of(self, path: str) -> list[Claim]:
        """Who owns the path. `owns` first: a path some row's `owns` covers belongs to those rows alone. Only a
        path no `owns` covers falls to the module default of the rows that declare no `owns`."""
        if path not in self._claims:
            found: list[Claim] = []
            for r in self.rows:
                key = r["screen_key"]
                # `under` for a file entry too: a file has no children, so it still means only that file, and a
                # folder written without its closing slash is not missed.
                if any(under(path, p) for p in self.row_owns.get(key, ())):
                    kind = "backend" if self.backend and under(path, self.backend) else "frontend"
                    found.append(Claim(kind, (key,), "registry owns", r.get("module") or None))
            if not found:
                for module in sorted(self.modules):
                    rows = tuple(r["screen_key"] for r in self.modules[module] if r["screen_key"] not in self.row_owns)
                    kind = None
                    for base, k in ((self.page_dir, "frontend"), (self.api_dir, "frontend"), (self.backend, "backend")):
                        if base is not None and under(path, join(base, module)):
                            kind = k
                    if rows and kind:
                        found.append(Claim(kind, rows, "module default", module))
            self._claims[path] = found
        return self._claims[path]

    def rows_of(self, path: str) -> set[str]:
        return {key for claim in self.claims_of(path) for key in claim.rows}

    def selects_none(self, path: str) -> bool:
        for entry in self.none_entries:
            if entry.endswith("/"):
                if path == entry.rstrip("/") or path.startswith(entry):
                    return True
            elif path == entry or fnmatch.fnmatchcase(path, entry):
                return True
        return False

    # -- the import scans

    def read(self, rel: str) -> str | None:
        try:
            return (self.repo / rel).read_bytes().decode("utf-8", "replace")
        except OSError:
            self.unreadable.append(rel)
            return None

    def frontend_index(self) -> list[tuple[str, list[str]]]:
        if self._frontend_index is None:
            index = []
            for rel in walk_files(self.repo, self.frontend or ""):
                if rel.endswith(CODE_SUFFIXES):
                    text = self.read(rel)
                    if text is not None:
                        index.append((rel, SPECIFIER.findall(text)))
            self._frontend_index = index
        return self._frontend_index

    def backend_index(self) -> list[tuple[str, str]]:
        if self._backend_index is None:
            index = []
            for rel in walk_files(self.repo, self.backend or ""):
                if rel.endswith(".py"):
                    text = self.read(rel)
                    if text is not None:
                        index.append((rel, text))
            self._backend_index = index
        return self._backend_index

    def frontend_importers(self, path: str) -> list[str]:
        target = strip_code(path)
        tail = target.split("/")
        hits = []
        for importer, specs in self.frontend_index():
            if importer == path:
                continue
            for spec in specs:
                if spec.startswith("."):
                    same = strip_code(posixpath.normpath(posixpath.join(posixpath.dirname(importer), spec))) == target
                else:
                    segs = [s for s in strip_code(spec).split("/") if s]
                    # An alias (`@/`, `~/`) stands for a folder, so the specifier is matched without its first
                    # segment as well as whole; a short tail only widens the selection.
                    same = any(k >= 1 and len(tail) >= k and tail[-k:] == segs[-k:] for k in {len(segs) - 1, len(segs)})
                if same:
                    hits.append(importer)
                    break
        return hits

    def backend_importers(self, module: str) -> list[str]:
        """Files that import the module (its own files too: the caller drops the ones its screens own)."""
        if module not in self._backend_hits:
            quoted = re.compile(r"""["']%s\.[A-Z]\w*["']""" % re.escape(module))
            hits = []
            for importer, text in self.backend_index():
                if quoted.search(text) or python_names(text, module):
                    hits.append(importer)
            self._backend_hits[module] = hits
        return self._backend_hits[module]

    def backend_file_importers(self, path: str) -> list[str]:
        """Files that import the one `.py` file: its dotted module path under the backend root, or a tail of it."""
        if path not in self._file_hits:
            rel = path[len(self.backend) + 1:] if self.backend else path
            target = [s for s in rel[: -len(".py")].split("/") if s]
            if target and target[-1] == "__init__":
                target.pop()
            self._file_hits[path] = [importer for importer, text in self.backend_index()
                                     if importer != path and target and imports_file(text, target)]
        return self._file_hits[path]

    def importers(self, claim: Claim, path: str) -> list[str]:
        if claim.kind == "frontend":
            return self.frontend_importers(path)
        if claim.via == "module default":
            return self.backend_importers(claim.module or "")
        # Declared by `owns`: a Python file is matched by file; any other file is not imported by name.
        return self.backend_file_importers(path) if path.endswith(".py") else []


def imports_file(text: str, target: list[str]) -> bool:
    """A module-level or nested import whose dotted path is, or ends with, the target's (a relative import too)."""
    def ends(parts: list[str]) -> bool:
        return bool(parts) and len(parts) <= len(target) and target[-len(parts):] == parts

    for m in PY_FROM_FILE.finditer(text):
        module = [s for s in m.group(1).lstrip(".").split(".") if s]
        listed = re.sub(r"#[^\n]*", "", m.group(2)).replace("(", " ").replace(")", " ").replace("\\", " ")
        names = [n.split(" as ")[0].strip() for n in listed.replace("\n", " ").split(",")]
        # `from pkg import name` may name a submodule, so the name is tried as one more segment.
        if ends(module) or any(n and n != "*" and ends(module + n.split()[:1]) for n in names):
            return True
    for m in PY_IMPORT.finditer(text):
        for item in m.group(1).split(","):
            if ends([s for s in item.split(" as ")[0].strip().split(".") if s]):
                return True
    return False


def python_names(text: str, module: str) -> bool:
    """A module-level import that names `module` as a dotted segment or as an imported name."""
    for m in PY_FROM.finditer(text):
        names = [n.split(" as ")[0].strip(" ()\\") for n in m.group(2).split(",")]
        if module in m.group(1).split(".") or module in names:
            return True
    for m in PY_IMPORT.finditer(text):
        for item in m.group(1).split(","):
            if module in item.split(" as ")[0].strip().split("."):
                return True
    return False


# ---------------------------------------------------------------- selection

def place(ctx: Context) -> dict[str, Any]:
    own_key = ctx.own["screen_key"]
    order = {r["screen_key"]: n for n, r in enumerate(ctx.rows)}
    selected: dict[str, dict[str, Any]] = {}
    reasons: list[dict[str, str]] = []
    paths: list[dict[str, Any]] = []

    def pick(key: str, path: str, tag: str, rec_screens: set[str]) -> None:
        rec_screens.add(key)
        if key == own_key:
            return
        entry = selected.setdefault(key, {"because": [], "tags": []})
        if path not in entry["because"]:
            entry["because"].append(path)
        if tag not in entry["tags"]:
            entry["tags"].append(tag)

    def whole(path: str, why: str, text: str) -> None:
        reasons.append({"path": path, "why": why, "text": text})

    for path, status in sorted(ctx.changed.items()):
        screens: set[str] = set()
        via: set[str] = set()
        if any(under(path, p) for p in ctx.not_code):
            cls = "not-code"
        elif ctx.selects_none(path):
            cls = "selects-none"
        elif spec_hits := ctx.spec_hits(path):
            for r in spec_hits:
                pick(r["screen_key"], path, "its spec changed", screens)
            cls = "own" if screens == {own_key} else "screen"
        elif ctx.in_spec_folder(path):
            cls = "runner"
            whole(path, "runner", f"{path} is runner code (a helper, fixture or config of the e2e suite)")
        elif claims := ctx.claims_of(path):
            for claim in claims:
                via.add(claim.via)
                if claim.via == "registry owns":
                    tag = "owns the changed path"
                else:
                    tag = "same module" if claim.module == ctx.own.get("module") else f"module {claim.module} changed"
                for key in claim.rows:
                    pick(key, path, tag, screens)
                shared_done = False
                for importer in ctx.importers(claim, path):
                    theirs = ctx.rows_of(importer)
                    others = theirs - set(claim.rows)
                    if others:
                        for key in sorted(others, key=lambda k: order.get(k, 0)):
                            pick(key, path, "imports the changed file", screens)
                    elif theirs:
                        continue    # the same screens own the importer: nothing new
                    elif ctx.selects_none(importer):
                        continue
                    elif not shared_done:
                        shared_done = True
                        whole(path, "imported-by-shared", f"{importer} (shared) imports {path}")
            cls = "own" if screens == {own_key} else "screen"
        elif under(path, ctx.frontend) or under(path, ctx.package) or under(path, ctx.backend):
            cls = "shared"
            owner = "module or `owns`" if ctx.row_owns else "module"
            whole(path, "shared", f"{path} is shared code (no {owner} owns it)")
        else:
            cls = "unknown"
            whole(path, "unknown", f"{path} is not placed: it is no screen's, no registration file and no known shared folder")
        paths.append({"path": path, "status": status, "class": cls, "via": sorted(via),
                      "screens": sorted(screens, key=lambda k: order.get(k, 0))})
    for rel in ctx.unreadable:
        whole(rel, "unknown", f"{rel} cannot be read, so what imports the changed files is unknown")
    ordered = sorted(selected, key=lambda k: order.get(k, 0))
    return {"selected": {k: selected[k] for k in ordered}, "reasons": reasons, "paths": paths}


def runner_args(ctx: Context, specs: list[str], root: str | None, after_dashdash: bool) -> list[str]:
    rel = [s[len(root) + 1:] if root and s.startswith(root + "/") else s for s in specs]
    return (["--"] if after_dashdash and rel else []) + rel


def build(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    docs: Path = args.docs
    if not docs.is_dir():
        raise Problem(f"{docs} is not a folder")
    rows = read_registry(docs)
    config_path = docs / "PROJECT_CONFIG.md"
    if not config_path.is_file():
        raise Problem(f"{config_path} does not exist")
    repo = sr.repo_root(docs, args.repo)
    if not repo.is_dir() or sr.git(repo, "rev-parse", "--git-dir")[0]:
        raise Problem(f"no git repository at {repo}")
    wanted = sr.norm(args.screen)
    mine = [r for r in rows if sr.norm(r["screen"]) == wanted]
    if len(mine) != 1:
        raise Problem(f"Screens_Registry.md has {'no' if not mine else 'more than one'} row for `{args.screen}`")
    own = mine[0]
    values = read_config(docs, repo)
    ctx = Context(repo, docs, rows, own, values)
    base = args.base or sr.recorded_base(docs, own["screen"], own["screen_key"])
    report: dict[str, Any] = {
        "screen": own["screen"], "screenKey": own["screen_key"], "base": base, "selection": "off", "whole": True,
        "reasons": [], "ownSpecs": [], "selected": [], "runnerRoot": None,
        "runnerArgs": {"own": [], "others": []}, "paths": [], "notes": [], "findings": [],
        "ownSpecFrom": ctx.spec_source(own), "ownershipFrom": ctx.owns_source(own)}
    if not ctx.selection_on:
        report["reasons"].append({"path": "", "why": "off", "text": OFF_TEXT.replace("\n  ", " ")})
        return report, 0
    if ctx.template and not any(t in ctx.template for t in TOKENS):
        raise Problem("FE_E2E_SPEC has none of {screen_key}, {module}, {url_segment}, so it names one spec for every screen")
    given = values.get("FE_E2E_SPEC_ARGS", "")
    mode = " ".join(given.lower().split()) if given and "{{" not in given else "append"
    if mode not in ("append", "after --", "n/a") and not mode.startswith("n/a"):
        raise Problem(f"FE_E2E_SPEC_ARGS is `{mode}`: use append, after -- or n/a")
    if not base:
        raise Problem("no --base and the coding record holds none: pass the branch the screen started from (--base <branch>)")
    changed, why = sr.changed_files(docs, repo, base)
    if changed is None:
        raise Problem(why)
    ctx.changed = changed
    ctx.package = package_folder(repo, ctx.frontend)
    report["selection"] = "specs"

    placed = place(ctx)
    reasons, findings, notes = placed["reasons"], report["findings"], report["notes"]
    own_specs = ctx.specs_of(own)
    if not own_specs:
        hint = ctx.spec_hint(own)
        text = (f"the own spec of `{own['screen']}` is not at `{hint}`" if hint else
                f"`{own['screen']}` has no spec: its registry row has no `e2e_spec` and PROJECT_CONFIG.md sets no FE_E2E_SPEC")
        findings.append({"text": text})
        reasons.append({"path": "", "why": "own-spec-missing", "text": text})
    others: list[str] = []
    selected = []
    for key, entry in placed["selected"].items():
        row = next(r for r in rows if r["screen_key"] == key)
        specs = ctx.specs_of(row)
        if not specs:
            if row.get("status_fe", "").strip().lower() == "not_started":
                notes.append(f"`{row['screen']}` is selected but has no spec and its frontend is not_started: nothing to run")
            else:
                hint = ctx.spec_hint(row)
                text = (f"`{row['screen']}`'s code changed and no spec is at `{hint}`" if hint else
                        f"`{row['screen']}`'s code changed and it has no spec (no `e2e_spec` in its registry row, no FE_E2E_SPEC)")
                findings.append({"text": text})
                reasons.append({"path": entry["because"][0], "why": "no-spec", "text": text})
        for spec in specs:
            if spec not in own_specs and spec not in others:
                others.append(spec)
        selected.append({"screen": row["screen"], "screenKey": key, "specs": specs, "because": entry["because"],
                         "tags": entry["tags"], "specFrom": ctx.spec_source(row), "ownershipFrom": ctx.owns_source(row)})

    # The runner folder is the own spec's; a spec elsewhere is passed as it is, from the repository root.
    own_spec = ctx.row_spec.get(own["screen_key"])
    if own_spec:
        runner_folder = posixpath.dirname(own_spec)
    elif ctx.spec_folder is not None:
        runner_folder = ctx.spec_folder
    else:
        runner_folder = ctx.spec_dirs[0] if ctx.spec_dirs else ""
    root = package_folder(repo, runner_folder)
    report["runnerRoot"] = (root or ".") if root is not None else None
    if root is None:
        notes.append("no package.json at or above the spec folder: spec paths are relative to the repository root")
    else:
        outside = [x for x in [*own_specs, *others] if root and not x.startswith(root + "/")]
        if outside:
            notes.append(f"{listed(outside)} is outside `{root}`, the folder the runner starts in: "
                         "passed relative to the repository root")
    after = mode == "after --"
    if mode == "append" and NPM_RUN.search(ctx.raw("FE_E2E_TEST_CMD") or ""):
        text = "npm run passes arguments only after `--`; set `FE_E2E_SPEC_ARGS` to `after --`"
        findings.append({"text": text})
        reasons.append({"path": "", "why": "args-off", "text": text})
    if mode.startswith("n/a"):
        reasons.append({"path": "", "why": "args-off", "text": "`FE_E2E_TEST_CMD` takes no spec paths (`FE_E2E_SPEC_ARGS` is n/a)"})
    is_whole = bool(reasons)
    report.update({"selection": "whole" if is_whole else "specs", "whole": is_whole, "reasons": reasons,
                   "ownSpecs": own_specs, "selected": selected, "paths": placed["paths"]})
    report["runnerArgs"] = {"own": runner_args(ctx, own_specs, root, after),
                            "others": [] if is_whole else runner_args(ctx, others, root, after)}
    return report, 1 if findings else 0


# ---------------------------------------------------------------- output

def render(r: dict[str, Any]) -> str:
    out: list[str] = []
    if r["selection"] == "off":
        out += [f"E2E specs for `{r['screen']}` (selection is off)", "- " + OFF_TEXT, "## Findings (0)"]
        return "\n".join(out) + "\n"
    out.append(f"E2E specs for `{r['screen']}` (base {r['base']}, {sr.many(len(r['paths']), 'changed path')})")
    reasons = r["reasons"]
    others = [s for s in r["selected"] if s["specs"]]
    if r["whole"]:
        out.append(f"- Selection: the whole suite, because {reasons[0]['text']}")
        out += [f"- Also the whole suite because {x['text']}" for x in reasons[1:CAP]]
        if len(reasons) > CAP:
            out.append(f"- and {len(reasons) - CAP} more reasons")
    else:
        spec_count = len({f for s in others for f in s["specs"]} - set(r["ownSpecs"]))
        extra = f" and {sr.many(spec_count, 'other spec')}" if spec_count else " only"
        out.append(f"- Selection: the own spec{extra}, not the whole suite")
    own_args = " ".join(shlex.quote(a) for a in r["runnerArgs"]["own"])
    out.append(f"- Own spec, run twice: {own_args}" if own_args else "- Own spec: none found")
    out.append(f"- Sources: own spec from {r['ownSpecFrom']}; own paths from {r['ownershipFrom']}")
    if r["whole"]:
        out.append("- Then once: the whole suite")
    elif r["runnerArgs"]["others"]:
        out.append("- Then once: " + " ".join(shlex.quote(a) for a in r["runnerArgs"]["others"]))
        for s in others:
            out.append(f"  {s['screen']}: {listed(s['because'])}, {' and '.join(s['tags'])} (spec from {s['specFrom']})")
    else:
        out.append("- Then once: nothing more, no other screen's spec is selected")
    none_paths = [p["path"] for p in r["paths"] if p["class"] == "selects-none"]
    not_code = [p for p in r["paths"] if p["class"] == "not-code"]
    parts = []
    if none_paths:
        parts.append(f"{listed(none_paths)} (FE_E2E_SELECTS_NONE)")
    if not_code:
        parts.append(f"{sr.many(len(not_code), 'path')} not code")
    if parts:
        out.append("- Selects nothing: " + "; ".join(parts))
    out += [f"- Note: {n}" for n in r["notes"]]
    out.append(f"## Findings ({len(r['findings'])})")
    out += [f"- {f['text']}" for f in r["findings"]]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="Exit status: 0 a report; 1 findings exist (always the whole suite); 2 an input "
                                 "cannot be used (run the whole suite).")
    ap.add_argument("--docs", required=True, type=Path, help="the project's docs folder (Screens_Registry.md, PROJECT_CONFIG.md)")
    ap.add_argument("--screen", required=True, help="the `screen` value of the registry, verbatim")
    ap.add_argument("--repo", type=Path, help="the git repository (default: the one holding --docs; in a worktree, the worktree)")
    ap.add_argument("--base", help="the revision the screen started from (default: the one the coding record holds)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        report, code = build(args)
    except Problem as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=1) + "\n" if args.json else render(report))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
