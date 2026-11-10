#!/usr/bin/env python3
"""Build the one-page UI sign-off sheet of a screen: the accepted look beside the candidate look, per state.

    python3 screen_ui_sheet.py --screen <screen> --shots DIR [--against REV] [--ref LABEL=PATH ...]
        [--out FILE.html] [--key KEY] [--round N] [--record FILE] [--json]

The look of a screen is a decision for a person, and a person decides it from pictures, not from
code. The screen's end-to-end spec writes one screenshot per visible state into its snapshot folder
(DIR). What git holds at REV (default HEAD) for each of those files is the accepted baseline; what
sits in the working tree is the candidate. This script lays the two side by side in one HTML file a
person opens in a browser and answers once: `accepted`, or a numbered list of changes naming states.

Each PNG directly inside DIR is one state, with a status against REV:

  new        not in REV
  changed    in REV, the bytes differ
  unchanged  in REV, identical
  removed    in REV under DIR, missing from the working tree

Non-PNG files and sub-folders of DIR are ignored. `--ref LABEL=PATH` (repeatable) adds a reference
shown once at the top, such as the as-is runtime screenshot or the to-be wireframe: an image file
(.png .jpg .jpeg .gif .webp) is embedded, anything else (an .html wireframe, with an optional
`#anchor`) is a link.

The output is one self-contained file: images embedded as base64, inline CSS, no script, no external
request. It carries no timestamp, so the same input gives the same bytes. Order: changed, new,
removed, then the unchanged states collapsed. It never touches git state and never decides anything.

A state's name is its file name without the `.png`, without the screen prefix and without the
suffix Playwright appends per browser and platform (`-chromium-linux`, `-chromium-win32`,
`-firefox-darwin`: `-<browser>-<platform>` at the end of the stem).

`--out` is optional. The default is `<repo>/.ak/ui-signoff/<key>-round-<N>.html`, where <repo> is the
git repository holding DIR, <key> is `--key` (default the screen) and N is `--round`. The sheet is
the only evidence of what a person was shown, so it never goes inside the e2e output folder: a test
rerun wipes that folder. A warning is printed when `--out` sits in a folder named `test-results`.

`--record FILE` writes the machine record of the round into FILE, a JSON list of rounds (the
screen's `Test_Instruction/<key>/ui-signoff.json`, or `screens/<key>/evidence/ui-states.json` in the
new layout: `screen_paths.ui_states()` says which). A round is
{"screen", "round", "states": {state: sha256 of the candidate PNG}, "files": {state: file name},
"shots": DIR relative to the repository root, "against", "sheet"}; a removed state has no entry.
`--round` defaults to one more than the last round already in FILE (1 for a new file). A round of
that number with no `decision` is replaced, so rerunning before the answer is safe; a round that
already holds a `decision` is never touched (exit 2). The parent adds `decision`, `by` and `date`
after the user answers; `screen_record.py` reads them back.

`--json` prints {"screen", "against", "new", "changed", "unchanged", "removed", "out"} (plus "record"
and "round" with `--record`), the four lists holding the PNG file names.

Exit status: 0 written, 2 unusable input (folder missing, no PNG and nothing removed, not inside a
git repository, REV unknown, a reference image unreadable, a record that is not a list of rounds or
whose round is already decided). Stdlib only.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import re
import subprocess
import sys
from pathlib import Path

IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
SUFFIX = re.compile(r"-[a-z0-9]+-(?:linux|win32|darwin|macos|windows)$", re.I)
ORDER = ("changed", "new", "removed", "unchanged")
BADGE = {"changed": "changed", "new": "new", "removed": "removed", "unchanged": "unchanged"}

CSS = """
:root{color-scheme:light dark;--fg:#1d2330;--bg:#fff;--mute:#5a6475;--line:#c9d0dc;--card:#f5f7fa}
@media (prefers-color-scheme:dark){:root{--fg:#e6e9ef;--bg:#14181f;--mute:#9aa4b5;--line:#364050;--card:#1c222c}}
body{font:15px/1.5 system-ui,Segoe UI,sans-serif;color:var(--fg);background:var(--bg);margin:0 auto;max-width:1400px;padding:16px}
h1{font-size:1.4rem;margin:0 0 4px}h2{font-size:1.1rem;margin:28px 0 8px}
.sub{color:var(--mute);margin:0 0 16px}
.state{border:1px solid var(--line);background:var(--card);border-radius:6px;padding:12px;margin:12px 0}
.state h3{font-size:1rem;margin:0 0 8px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.badge{font-size:.75rem;font-weight:600;border:1px solid currentColor;border-radius:4px;padding:0 6px;text-transform:uppercase}
.pair{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-start}
figure{margin:0;flex:1 1 320px;min-width:0}
figcaption{color:var(--mute);font-size:.85rem;margin-bottom:4px}
img{max-width:100%;height:auto;border:1px solid var(--line);background:#fff}
details>summary{cursor:pointer;font-weight:600;margin:20px 0 4px}
.refs li{margin:4px 0}
footer{margin-top:32px;border-top:1px solid var(--line);padding-top:12px}
code{background:var(--card);border:1px solid var(--line);border-radius:3px;padding:0 4px}
""".strip()


class Problem(Exception):
    pass


def git(cwd: Path, *args: str) -> bytes:
    try:
        done = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True)
    except OSError as err:
        raise Problem(f"git cannot be run: {err}")
    if done.returncode != 0:
        raise Problem(f"git {' '.join(args)}: " + (done.stderr.decode("utf-8", "replace").strip() or f"exit {done.returncode}"))
    return done.stdout


def repo_of(shots: Path) -> tuple[Path, str]:
    """(repository root, DIR's path inside it with a trailing slash, or "")."""
    try:
        root = Path(git(shots, "rev-parse", "--show-toplevel").decode("utf-8").strip())
        prefix = git(shots, "rev-parse", "--show-prefix").decode("utf-8").strip()
    except Problem as err:
        raise Problem(f"{shots} is not inside a git repository ({err})")
    return root, prefix


def accepted_blobs(shots: Path, rev: str) -> dict[str, str]:
    """{file name: blob id} of the PNG files directly inside `shots` at `rev`."""
    if rev.startswith("-"):
        raise Problem(f"`{rev}` is not a revision")
    root, prefix = repo_of(shots)
    try:
        git(root, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}")
    except Problem:
        raise Problem(f"revision `{rev}` is unknown in {root}")
    listing = git(root, "ls-tree", "-z", rev, *([prefix] if prefix else []))
    out: dict[str, str] = {}
    for entry in listing.split(b"\0"):
        if not entry:
            continue
        meta, _, path = entry.decode("utf-8", "replace").partition("\t")
        _, kind, blob = meta.split()
        name = path[len(prefix):]
        if kind == "blob" and name.lower().endswith(".png"):
            out[name] = blob
    return out


def classify(shots: Path, rev: str) -> tuple[dict[str, list[str]], dict[str, bytes | None], dict[str, bytes | None]]:
    held = accepted_blobs(shots, rev)
    working = {p.name: p for p in shots.iterdir() if p.is_file() and p.suffix.lower() == ".png"}
    groups: dict[str, list[str]] = {k: [] for k in ORDER}
    accepted: dict[str, bytes | None] = {}
    candidate: dict[str, bytes | None] = {}
    for name in sorted(working):
        candidate[name] = working[name].read_bytes()
        if name not in held:
            groups["new"].append(name)
            accepted[name] = None
            continue
        accepted[name] = git(shots, "cat-file", "blob", held[name])
        groups["unchanged" if accepted[name] == candidate[name] else "changed"].append(name)
    for name in sorted(set(held) - set(working)):
        groups["removed"].append(name)
        accepted[name] = git(shots, "cat-file", "blob", held[name])
        candidate[name] = None
    return groups, accepted, candidate


def state_name(file: str, screen: str) -> str:
    stem = file[:-4]
    for sep in ("-", "_"):
        if stem.startswith(screen + sep) and len(stem) > len(screen) + 1:
            stem = stem[len(screen) + 1:]
            break
    return SUFFIX.sub("", stem) or stem


def data_uri(blob: bytes, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(blob).decode("ascii")


def img(blob: bytes, alt: str) -> str:
    return f'<img src="{data_uri(blob, "image/png")}" alt="{html.escape(alt, quote=True)}">'


def parse_ref(text: str) -> tuple[str, str]:
    label, sep, path = text.partition("=")
    if not sep or not label.strip() or not path.strip():
        raise argparse.ArgumentTypeError(f"`{text}` is not LABEL=PATH")
    return label.strip(), path.strip()


def ref_html(label: str, path: str) -> str:
    safe = html.escape(label, quote=True)
    target, hash_, anchor = path.partition("#")
    mime = IMAGE_TYPES.get(Path(target).suffix.lower())
    if mime and not hash_:
        try:
            blob = Path(path).read_bytes()
        except OSError as err:
            raise Problem(f"reference `{label}`: {path} cannot be read: {err}")
        return f'<li><figure><figcaption>{safe}</figcaption><img src="{data_uri(blob, mime)}" alt="{safe}"></figure></li>'
    href = path
    if "://" not in target and Path(target).is_file():
        href = Path(target).resolve().as_uri() + (hash_ + anchor)
    return f'<li><a href="{html.escape(href, quote=True)}">{safe}</a> <span class="sub">{html.escape(path)}</span></li>'


def state_html(file: str, status: str, screen: str, accepted: bytes | None, candidate: bytes | None) -> str:
    name = state_name(file, screen)
    head = f'<h3>{html.escape(name)} <span class="badge">{BADGE[status]}</span> <span class="sub">{html.escape(file)}</span></h3>'
    if status == "unchanged":
        body = f'<figure><figcaption>accepted = candidate</figcaption>{img(candidate, name)}</figure>'
    else:
        left = f'<figure><figcaption>accepted</figcaption>{img(accepted, name + " (accepted)")}</figure>' if accepted is not None else \
            '<figure><figcaption>accepted</figcaption><p class="sub">none: this state is new</p></figure>'
        right = f'<figure><figcaption>candidate</figcaption>{img(candidate, name + " (candidate)")}</figure>' if candidate is not None else \
            '<figure><figcaption>candidate</figcaption><p class="sub">none: the file is gone from the working tree</p></figure>'
        body = left + right
    return f'<section class="state" id="{html.escape(name, quote=True)}">{head}<div class="pair">{body}</div></section>'


def render(screen: str, rev: str, groups: dict[str, list[str]], accepted: dict, candidate: dict, refs: list[tuple[str, str]]) -> str:
    title = html.escape(f"{screen} — UI sign-off")
    counts = ", ".join(f"{len(groups[k])} {k}" for k in ORDER)
    out = ['<!doctype html>', '<html lang="en">', '<head>', '<meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">',
           f'<title>{title}</title>', f'<style>{CSS}</style>', '</head>', '<body>',
           f'<h1>{title}</h1>', '<p class="sub">Audience: person. The owner answers it once: accepted, or a numbered list of changes.</p>',
           f'<p class="sub">accepted baseline: <code>{html.escape(rev)}</code>. States: {html.escape(counts)}.</p>']
    if refs:
        out += ['<h2>References</h2>', '<ul class="refs">' + "".join(ref_html(l, p) for l, p in refs) + '</ul>']
    for status in ("changed", "new", "removed"):
        if groups[status]:
            out.append(f"<h2>{status.capitalize()} ({len(groups[status])})</h2>")
            out += [state_html(f, status, screen, accepted[f], candidate[f]) for f in groups[status]]
    if groups["unchanged"]:
        out.append(f"<details><summary>Unchanged ({len(groups['unchanged'])})</summary>")
        out += [state_html(f, "unchanged", screen, accepted[f], candidate[f]) for f in groups["unchanged"]]
        out.append("</details>")
    out += ['<footer><h2>How to answer</h2>',
            '<p>Answer on the owner review page of this screen, section 7, in its <code>FINAL</code> line: <code>accept</code> to accept every '
            'candidate shown here, or <code>changes: &lt;list&gt;</code> naming the state each change applies to '
            '(for example: <code>changes: first-load: the toolbar sits above the table</code>).</p>',
            '</footer>', '</body>', '</html>']
    return "\n".join(out) + "\n"


def safe_name(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', "_", text).strip("._") or "screen"


def read_rounds(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as err:
        raise Problem(f"--record {path} cannot be read: {err}")
    if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
        raise Problem(f"--record {path} is not a JSON list of rounds")
    return data


def round_number(entry: dict) -> int | None:
    try:
        return int(str(entry.get("round")).strip())
    except ValueError:
        return None


def next_round(rounds: list[dict]) -> int:
    seen = [n for n in map(round_number, rounds) if n is not None]
    return (max(seen) + 1) if seen else 1


def write_record(path: Path, entry: dict, rounds: list[dict]) -> None:
    kept = []
    for old in rounds:
        if round_number(old) == entry["round"]:
            if old.get("decision"):
                raise Problem(f"round {entry['round']} in {path} already holds a decision; use a later --round")
            continue
        kept.append(old)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(kept + [entry], ensure_ascii=False, indent=1) + "\n")


def build(screen: str, shots: Path, rev: str, refs: list[tuple[str, str]], out: Path | None, key: str | None = None,
          round_no: int | None = None, record: Path | None = None) -> dict:
    if not shots.is_dir():
        raise Problem(f"{shots} is not a folder")
    groups, accepted, candidate = classify(shots, rev)
    if not groups["new"] and not groups["changed"] and not groups["unchanged"] and not groups["removed"]:
        raise Problem(f"{shots} holds no PNG and `{rev}` holds none for it either")
    rounds = read_rounds(record) if record else []
    number = round_no if round_no is not None else next_round(rounds)
    root, prefix = repo_of(shots)
    if out is None:
        out = root / ".ak" / "ui-signoff" / f"{safe_name(key or screen)}-round-{number}.html"
    if "test-results" in {part.lower() for part in out.parts[:-1]}:
        print(f"warning: {out} is inside a folder named test-results; a test rerun wipes such a folder", file=sys.stderr)
    text = render(screen, rev, groups, accepted, candidate, refs)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    result = {"screen": screen, "against": rev, **{k: groups[k] for k in ("new", "changed", "unchanged", "removed")}, "out": str(out)}
    if record:
        states: dict[str, str] = {}
        files: dict[str, str] = {}
        for file in sorted(candidate):
            if candidate[file] is not None:
                name = state_name(file, screen)
                states[name] = hashlib.sha256(candidate[file]).hexdigest()
                files[name] = file
        try:
            sheet = out.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            sheet = str(out)
        entry = {"screen": screen, "round": number, "states": states, "files": files,
                 "shots": prefix.rstrip("/"), "against": rev, "sheet": sheet}
        write_record(record, entry, rounds)
        result.update(record=str(record), round=number)
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--screen", required=True, help="the screen's name, shown in the title; also stripped from state names as a file prefix")
    ap.add_argument("--shots", required=True, type=Path, help="the e2e spec's snapshot folder in the working tree")
    ap.add_argument("--against", default="HEAD", help="the revision whose files are the accepted baseline (default HEAD)")
    ap.add_argument("--ref", action="append", default=[], type=parse_ref, metavar="LABEL=PATH",
                    help="a reference shown beside every state: an image is embedded, anything else is linked; repeatable")
    ap.add_argument("--out", type=Path, help="the HTML file to write (default <repo>/.ak/ui-signoff/<key>-round-<N>.html, outside the e2e output folder)")
    ap.add_argument("--key", help="the screen's key, for the default file name (default the screen)")
    ap.add_argument("--round", type=int, dest="round_no", metavar="N", help="the round number (default: one after the last round in --record, else 1)")
    ap.add_argument("--record", type=Path, metavar="FILE", help="write the machine record of this round into FILE, a JSON list of rounds (ui-signoff.json)")
    ap.add_argument("--json", action="store_true", help="print the result as JSON")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        result = build(args.screen, args.shots, args.against, args.ref, args.out, args.key, args.round_no, args.record)
    except Problem as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    if args.json:
        sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    else:
        counts = ", ".join(f"{len(result[k])} {k}" for k in ORDER)
        print(f"UI sign-off sheet of `{args.screen}` against {args.against}: {counts}\nwritten: {result['out']}")
        if args.record:
            print(f"record: round {result['round']} in {args.record}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
