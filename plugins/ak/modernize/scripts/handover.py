#!/usr/bin/env python3
"""Hand a finished investigation over to the modernize repository, without a manual sync.

`sync_extraction.py` copies what the modernize half reads from a workspace into a repository. It
needs `--workspace`, `--repo` and `--to` typed by someone who knows all three. This wrapper finds
them, checks that the copy is safe, and runs it, so the end of Phase 5 needs no typing. It is
what the `investigate` skill calls at the end of Phase 5.

  python handover.py [--workspace DIR] [--repo DIR] [--apply] [--json]

Without `--apply` it is a dry run: it prints what would be copied and writes nothing. With
`--apply` it does the copy and nothing else: no `git add`, no commit, no push, no edit of
`PROJECT_CONFIG.md`, `Screens_Registry.md` or any other document of the project.

When it runs. A modernize project is configured when a `PROJECT_CONFIG.md` whose `SUBSYSTEM_CODE`
is this workspace's app id sits in a git work tree that is an ancestor of the workspace, or beside
it (the config at the root or one folder down). The project is taken, in this order, from
`--repo`, from `<workspace>/.ak/modernize-project.json` (written by an applied `--repo` run, so a
path is given once), then by that search. No project, or the phases not yet ready (phase 2
`PUBLISHED`, phases 4 and 5 not pending or rejected), is a quiet no-op: exit 0, one line.

Where it copies. `AK_RUN_DIR` of the project's config, when that is a folder inside the
repository; `extraction` when the row is `n/a` or unfilled (and it says to set the row, which it
does not edit). An `AK_RUN_DIR` that already points at the workspace needs no copy. One that
points anywhere else is a refusal.

What it refuses, each with the one thing to fix (exit 2, nothing written):

  - two or more projects match (name one with `--repo`)
  - the project's `KIT_VERSION` floor is newer than the installed plugin (update the plugin)
  - a file of the copy was edited by a person: it differs from the workspace and is not exactly
    what a previous sync wrote, or a file the lock lists would be removed but was edited. Registers
    and documents a person reviewed stay theirs; revert the edit, or keep it in a file the sync
    does not write
  - `AK_RUN_DIR` points outside the repository at something that is not this workspace

Safe to run twice: a second run finds nothing to copy and says the copy is current. Undo: the
copy is uncommitted files in `<repo>/<AK_RUN_DIR>`; `git -C <repo> clean -fd -- <folder>` and
`git -C <repo> checkout -- <folder>` put the folder back as committed.

Exit status: 0 done, current or nothing to do; 1 dry run with changes pending; 2 refused or unusable.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sync_extraction as se  # noqa: E402

MEMORY = Path(".ak") / "modernize-project.json"
CONFIG = "PROJECT_CONFIG.md"
DEFAULT_TO = "extraction"
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".claude"}
PLUGIN_JSON = Path(__file__).resolve().parents[2] / ".claude-plugin" / "plugin.json"


class Refused(Exception):
    """The hand-over must not run; the message is the one thing to fix."""


class NoOp(Exception):
    """Nothing to hand over; the message says why."""


def config_value(text: str, key: str) -> str:
    match = re.search(r"^\|\s*`" + re.escape(key) + r"`\s*\|\s*`?([^|`]*?)`?\s*\|", text, re.M)
    return match.group(1).strip() if match else ""


def filled(value: str) -> bool:
    return bool(value) and "{{" not in value


def version_tuple(text: str) -> tuple[int, ...] | None:
    match = re.match(r"\s*v?(\d+(?:\.\d+)*)", text)
    return tuple(int(p) for p in match.group(1).split(".")) if match else None


def installed_version() -> str:
    try:
        return str(json.loads(PLUGIN_JSON.read_text(encoding="utf-8")).get("version", ""))
    except (OSError, ValueError):
        return ""


def git_root(path: Path) -> Path | None:
    if not path.is_dir():
        return None
    proc = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    return Path(proc.stdout.strip()).resolve() if proc.returncode == 0 and proc.stdout.strip() else None


def configs_in(folder: Path) -> list[Path]:
    """PROJECT_CONFIG.md at the folder or one level below it."""
    found = []
    if (folder / CONFIG).is_file():
        found.append(folder / CONFIG)
    try:
        children = sorted(p for p in folder.iterdir() if p.is_dir() and p.name not in SKIP_DIRS)
    except OSError:
        children = []
    found += [c / CONFIG for c in children if (c / CONFIG).is_file()]
    return found


def discover(workspace: Path, app_id: str) -> list[Path]:
    """Config files of the projects that claim this app id, searched next to the workspace."""
    roots = list(workspace.parents)[:3]
    parent = workspace.parent
    try:
        roots += sorted(p for p in parent.iterdir() if p.is_dir() and p != workspace and p.name not in SKIP_DIRS)
    except OSError:
        pass
    seen: dict[Path, Path] = {}
    for root in roots:
        for cfg in configs_in(root):
            key = cfg.resolve()
            if key in seen or workspace.resolve() in key.parents:
                continue
            if config_value(cfg.read_text(encoding="utf-8", errors="replace"), "SUBSYSTEM_CODE").lower() == app_id.lower():
                seen[key] = cfg
    return list(seen.values())


def remembered(workspace: Path) -> Path | None:
    try:
        data = json.loads((workspace / MEMORY).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    repo = data.get("repo") if isinstance(data, dict) else None
    return Path(repo) if repo and Path(repo).is_dir() else None


def config_of_repo(repo: Path) -> Path:
    root = git_root(repo)
    if root is None:
        raise Refused(f"{repo} is not a git repository: give the modernize repository with --repo")
    found = configs_in(root)
    if not found:
        raise Refused(f"no {CONFIG} in {root}: bootstrap the project first (/ak:bootstrap-project)")
    if len(found) > 1:
        raise Refused(f"{len(found)} {CONFIG} files in {root}: " + ", ".join(str(f) for f in found))
    return found[0]


def pick_project(workspace: Path, app_id: str, repo_arg: str | None) -> tuple[Path, bool]:
    """(config file, was the project named by --repo)."""
    if repo_arg:
        return config_of_repo(Path(repo_arg)), True
    mem = remembered(workspace)
    if mem is not None:
        return config_of_repo(mem), False
    found = discover(workspace, app_id)
    if not found:
        raise NoOp(f"no modernize project for {app_id} found next to {workspace}")
    if len(found) > 1:
        raise Refused("more than one project matches " + app_id + ": " + ", ".join(str(f.parent) for f in found)
                      + ". Say which with --repo <the modernize repository>")
    return found[0], False


def ready(workspace: Path) -> tuple[dict[str, str], str]:
    verdicts, source = se.phase_verdicts(workspace)
    if verdicts.get("2") != "PUBLISHED":
        raise NoOp(f"phase 2 is {verdicts.get('2')}: nothing to hand over yet")
    for phase in ("4", "5"):
        if verdicts.get(phase) in ("PENDING", "REJECTED"):
            raise NoOp(f"phase {phase} is {verdicts[phase]}: the investigation is not finished")
    return verdicts, source


def destination(cfg_text: str, repo: Path, workspace: Path) -> tuple[str | None, str]:
    """(folder relative to the repository or None when no copy is needed, note)."""
    value = config_value(cfg_text, "AK_RUN_DIR")
    if not filled(value) or value.lower().startswith("n/a"):
        return DEFAULT_TO, (f"AK_RUN_DIR in {CONFIG} is not set: set it to `{DEFAULT_TO}` (this script does not "
                            "edit the project's documents)")
    target = Path(value)
    target = target if target.is_absolute() else repo / target
    if target.resolve() == workspace.resolve():
        return None, "AK_RUN_DIR already points at the workspace: no copy needed"
    inside = repo in target.resolve().parents
    if not inside:
        raise Refused(f"AK_RUN_DIR is {value}, outside the repository and not this workspace: point it at the "
                      f"workspace or at a folder inside the repository")
    return target.resolve().relative_to(repo).as_posix(), ""


def check_floor(cfg_text: str) -> None:
    floor_text = config_value(cfg_text, "KIT_VERSION")
    floor, have_text = version_tuple(floor_text) if filled(floor_text) else None, installed_version()
    have = version_tuple(have_text)
    if floor and have and floor > have:
        raise Refused(f"the project needs ak {floor_text} or newer and this install is {have_text}: run "
                      "`claude plugin update ak@access-modernization-kit`, restart the agent, then run this again")


def edited_by_a_person(workspace: Path, dest: Path) -> list[str]:
    files = se.copy_set(workspace)
    lock = se.read_lock(dest / se.LOCK_NAME) or {}
    locked = lock.get("files") or {}
    bad = []
    for rel, src in files.items():
        target = dest / rel
        if target.is_file() and se.sha256_of(target) != se.sha256_of(src) and se.sha256_of(target) != locked.get(rel):
            bad.append(rel)
    for rel in sorted(set(locked) - set(files)):
        target = dest / rel
        if target.is_file() and se.sha256_of(target) != locked[rel]:
            bad.append(rel)
    return bad


def remember(workspace: Path, repo: Path) -> None:
    path = workspace / MEMORY
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps({"repo": repo.as_posix()}, indent=1) + "\n")


def run(workspace_arg: str, repo_arg: str | None, apply: bool) -> dict:
    workspace = Path(workspace_arg).resolve()
    if not (workspace / "manifest.yaml").is_file():
        raise Refused(f"{workspace} is not an investigation workspace (no manifest.yaml): use --workspace")
    files = se.copy_set(workspace)
    app_id = se.app_id_of(workspace, files)
    ready(workspace)
    cfg, named = pick_project(workspace, app_id, repo_arg)
    cfg_text = cfg.read_text(encoding="utf-8", errors="replace")
    code = config_value(cfg_text, "SUBSYSTEM_CODE")
    if filled(code) and app_id and code.lower() != app_id.lower():
        raise Refused(f"{cfg} is the project of {code}, this workspace is {app_id}: use --repo for the right project")
    repo = git_root(cfg.parent)
    if repo is None:
        raise Refused(f"{cfg.parent} is not inside a git repository")
    check_floor(cfg_text)
    to, note = destination(cfg_text, repo, workspace)
    report = {"project": str(repo), "applied": False, "note": note, "to": to}
    if to is None:
        raise NoOp(note)
    dest = (repo / to).resolve()
    bad = edited_by_a_person(workspace, dest)
    if bad:
        raise Refused("these files in " + str(dest) + " were edited by a person and the sync would overwrite or "
                      "remove them: " + ", ".join(bad) + ". Revert the edit (git checkout), or keep it in a file the "
                      "sync does not write")
    try:
        sync = se.sync(str(workspace), str(repo), to, check=not apply)
    except se.Unusable as exc:
        raise Refused(str(exc))
    report.update(copied=sync["copied"], removed=sync["removed"], unchanged=len(sync["unchanged"]),
                  kept=sync["kept"], applied=apply)
    report["pending"] = bool(not apply and (sync["copied"] or sync["removed"] or not sync["current"]))
    if apply and named:
        remember(workspace, repo)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workspace", default=".", help="the investigation workspace (default: the current folder)")
    parser.add_argument("--repo", help="the modernize repository; remembered after an applied run")
    parser.add_argument("--apply", action="store_true", help="copy; without it, a dry run that writes nothing")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    args = parser.parse_args(argv)
    try:
        report = run(args.workspace, args.repo, args.apply)
    except NoOp as exc:
        out = {"noop": True, "reason": str(exc)}
        print(json.dumps(out) if args.json else f"nothing to hand over: {exc}")
        return 0
    except (Refused, se.Unusable) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    if args.json:
        sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    else:
        verb = "copied" if report["applied"] else "would copy"
        print(f"{report['project']} <- {report['to']}: {verb} {len(report['copied'])}, "
              f"unchanged {report['unchanged']}, {'removed' if report['applied'] else 'would remove'} {len(report['removed'])}")
        for rel in report["copied"] + report["removed"]:
            print(f"  {rel}")
        if report["note"]:
            print("note: " + report["note"])
        if not report["applied"]:
            print("dry run: add --apply to copy" if report["pending"] else "current")
        else:
            print("done: nothing was committed; review `git status` in the project")
    return 1 if report["pending"] else 0


if __name__ == "__main__":
    sys.exit(main())
