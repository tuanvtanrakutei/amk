"""The UI sign-off sheet shows a person the accepted look beside the candidate look (`screen_ui_sheet.py`).

The look of a screen is judged from pictures, and the accepted look is what git holds. The tests are
the ways the sheet goes wrong:

  a state's status is wrong: a changed file called unchanged, a deleted one dropped
  the baseline is taken from the wrong revision, or from a path that is not the folder's own
  a reference is embedded when it is a link, or the other way round
  a name is not escaped, or the output differs between two runs of the same input
  an unusable input is written anyway instead of exit 2
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE / "modernize" / "scripts" / "screen_ui_sheet.py"

SCREEN = "order-list"
PNG_HEAD = b"\x89PNG\r\n\x1a\n"


def png(tag: str) -> bytes:
    return PNG_HEAD + tag.encode()


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args],
                          cwd=repo, capture_output=True, text=True, check=True)
    return done.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    return root


def commit(repo: Path, message: str = "c") -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def put(folder: Path, name: str, tag: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(png(tag))


def shots_with_history(repo: Path) -> Path:
    shots = repo / "frontend" / "e2e" / "order-list.spec.ts-snapshots"
    put(shots, "order-list-first-load.png", "a1")
    put(shots, "order-list-empty.png", "b1")
    put(shots, "order-list-error.png", "c1")
    put(shots, "order-list-dialog.png", "d1")
    commit(repo)
    put(shots, "order-list-first-load.png", "a2")
    (shots / "order-list-error.png").unlink()
    put(shots, "order-list-refreshing.png", "e1")
    return shots


def run(shots: Path, out: Path, *extra: str, screen: str = SCREEN) -> tuple[int, dict | None, str]:
    done = subprocess.run([sys.executable, str(SCRIPT), "--screen", screen, "--shots", str(shots), "--out", str(out), *extra],
                          capture_output=True, text=True, encoding="utf-8")
    data = json.loads(done.stdout) if "--json" in extra and done.returncode == 0 else None
    return done.returncode, data, done.stderr


def test_statuses_against_head(repo: Path, tmp_path: Path) -> None:
    shots = shots_with_history(repo)
    code, data, _ = run(shots, tmp_path / "sheet.html", "--json")
    assert code == 0 and data is not None
    assert data["changed"] == ["order-list-first-load.png"]
    assert data["new"] == ["order-list-refreshing.png"]
    assert data["removed"] == ["order-list-error.png"]
    assert data["unchanged"] == ["order-list-dialog.png", "order-list-empty.png"]
    assert data["screen"] == SCREEN and data["against"] == "HEAD" and data["out"] == str(tmp_path / "sheet.html")


def test_against_an_earlier_commit(repo: Path, tmp_path: Path) -> None:
    shots = shots_with_history(repo)
    first = git(repo, "rev-parse", "HEAD")
    commit(repo, "accept the candidates")
    put(shots, "order-list-empty.png", "b2")
    code, data, _ = run(shots, tmp_path / "sheet.html", "--against", first, "--json")
    assert code == 0 and data is not None
    assert data["changed"] == ["order-list-empty.png", "order-list-first-load.png"]
    assert data["new"] == ["order-list-refreshing.png"]
    assert data["removed"] == ["order-list-error.png"]
    code, data, _ = run(shots, tmp_path / "sheet2.html", "--json")
    assert data is not None and data["changed"] == ["order-list-empty.png"] and data["new"] == [] and data["removed"] == []


def test_images_of_both_sides_are_embedded(repo: Path, tmp_path: Path) -> None:
    import base64
    shots = shots_with_history(repo)
    out = tmp_path / "sheet.html"
    assert run(shots, out)[0] == 0
    text = out.read_text(encoding="utf-8")
    for tag in ("a1", "a2", "c1", "e1"):
        assert base64.b64encode(png(tag)).decode() in text
    assert "http://" not in text and "https://" not in text and "<script" not in text


def test_order_and_state_names(repo: Path, tmp_path: Path) -> None:
    shots = shots_with_history(repo)
    out = tmp_path / "sheet.html"
    assert run(shots, out)[0] == 0
    text = out.read_text(encoding="utf-8")
    spots = [text.index(f"<h2>{h}") for h in ("Changed", "New", "Removed")] + [text.index("<details>")]
    assert spots == sorted(spots)
    assert "<h3>first-load " in text and "<h3>order-list-first-load " not in text
    unchanged = text[text.index("<details>"):text.index("<footer>")]
    assert "<h3>empty " in unchanged and "<h3>dialog " in unchanged and "first-load" not in unchanged


def test_title_and_footer(repo: Path, tmp_path: Path) -> None:
    shots = shots_with_history(repo)
    out = tmp_path / "sheet.html"
    assert run(shots, out)[0] == 0
    text = out.read_text(encoding="utf-8")
    assert f"<title>{SCREEN} — UI sign-off</title>" in text
    footer = text[text.index("<footer>"):]
    assert "accepted" in footer and "numbered list" in footer


def test_references_are_embedded_or_linked(repo: Path, tmp_path: Path) -> None:
    import base64
    shots = shots_with_history(repo)
    asis = tmp_path / "asis.png"
    asis.write_bytes(png("legacy"))
    wire = tmp_path / "wireframe.html"
    wire.write_text("<html></html>", encoding="utf-8")
    out = tmp_path / "sheet.html"
    code, _, _ = run(shots, out, "--ref", f"As-is={asis}", "--ref", f"To-be={wire}#list", "--ref", "Spec=https://example.invalid/x.html#a")
    assert code == 0
    text = out.read_text(encoding="utf-8")
    assert base64.b64encode(png("legacy")).decode() in text
    assert '<a href="file:///' in text and "wireframe.html#list" in text
    assert '<a href="https://example.invalid/x.html#a">Spec</a>' in text
    assert text.index("References") < text.index("<h2>Changed")


def test_unreadable_reference_image_is_exit_2(repo: Path, tmp_path: Path) -> None:
    shots = shots_with_history(repo)
    out = tmp_path / "sheet.html"
    code, _, err = run(shots, out, "--ref", f"As-is={tmp_path / 'missing.png'}")
    assert code == 2 and "missing.png" in err and not out.exists()


def test_reference_without_label_is_exit_2(repo: Path, tmp_path: Path) -> None:
    shots = shots_with_history(repo)
    assert run(shots, tmp_path / "sheet.html", "--ref", "no-equals-sign")[0] == 2


def test_screen_name_is_escaped(repo: Path, tmp_path: Path) -> None:
    shots = shots_with_history(repo)
    name = 'a<b>&"c'
    out = tmp_path / "sheet.html"
    assert run(shots, out, screen=name)[0] == 0
    text = out.read_text(encoding="utf-8")
    assert "<title>a&lt;b&gt;&amp;&quot;c — UI sign-off</title>" in text
    assert name not in text and "<b>" not in text


def test_label_is_escaped(repo: Path, tmp_path: Path) -> None:
    shots = shots_with_history(repo)
    out = tmp_path / "sheet.html"
    assert run(shots, out, "--ref", 'x"><script>=https://example.invalid/')[0] == 0
    text = out.read_text(encoding="utf-8")
    assert "<script" not in text and "&lt;script&gt;" in text


def test_output_is_byte_stable_and_lf(repo: Path, tmp_path: Path) -> None:
    shots = shots_with_history(repo)
    first, second = tmp_path / "one.html", tmp_path / "two.html"
    assert run(shots, first)[0] == 0 and run(shots, second)[0] == 0
    assert first.read_bytes() == second.read_bytes()
    raw = first.read_bytes()
    assert b"\r" not in raw
    raw.decode("utf-8")


def test_non_png_and_subfolders_are_ignored(repo: Path, tmp_path: Path) -> None:
    shots = shots_with_history(repo)
    (shots / "notes.txt").write_text("x", encoding="utf-8")
    put(shots / "nested", "inner.png", "z")
    code, data, _ = run(shots, tmp_path / "sheet.html", "--json")
    assert code == 0 and data is not None
    everything = data["new"] + data["changed"] + data["unchanged"] + data["removed"]
    assert "notes.txt" not in everything and "inner.png" not in everything


def test_only_removed_is_still_a_sheet(repo: Path, tmp_path: Path) -> None:
    shots = repo / "snaps"
    put(shots, "order-list-empty.png", "b1")
    commit(repo)
    (shots / "order-list-empty.png").unlink()
    code, data, _ = run(shots, tmp_path / "sheet.html", "--json")
    assert code == 0 and data is not None and data["removed"] == ["order-list-empty.png"]


def test_folder_at_repo_root(repo: Path, tmp_path: Path) -> None:
    put(repo, "order-list-empty.png", "b1")
    commit(repo)
    put(repo, "order-list-empty.png", "b2")
    code, data, _ = run(repo, tmp_path / "sheet.html", "--json")
    assert code == 0 and data is not None and data["changed"] == ["order-list-empty.png"]


def test_missing_folder_is_exit_2(repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "sheet.html"
    code, _, err = run(repo / "nope", out)
    assert code == 2 and "not a folder" in err and not out.exists()


def test_no_png_and_nothing_removed_is_exit_2(repo: Path, tmp_path: Path) -> None:
    shots = repo / "snaps"
    shots.mkdir()
    (shots / "readme.txt").write_text("x", encoding="utf-8")
    (repo / "seed.txt").write_text("x", encoding="utf-8")
    commit(repo)
    out = tmp_path / "sheet.html"
    code, _, err = run(shots, out)
    assert code == 2 and "no PNG" in err and not out.exists()


def test_outside_a_git_repository_is_exit_2(tmp_path: Path) -> None:
    shots = tmp_path / "plain" / "snaps"
    put(shots, "order-list-empty.png", "b1")
    out = tmp_path / "sheet.html"
    code, _, err = run(shots, out)
    assert code == 2 and "git" in err and not out.exists()


def test_unknown_revision_is_exit_2(repo: Path, tmp_path: Path) -> None:
    shots = shots_with_history(repo)
    out = tmp_path / "sheet.html"
    code, _, err = run(shots, out, "--against", "no-such-rev")
    assert code == 2 and "no-such-rev" in err and not out.exists()


def test_repository_without_a_commit_is_exit_2(repo: Path, tmp_path: Path) -> None:
    shots = repo / "snaps"
    put(shots, "order-list-empty.png", "b1")
    assert run(shots, tmp_path / "sheet.html")[0] == 2


def test_help_lists_the_flags() -> None:
    done = subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0
    for flag in ("--screen", "--shots", "--against", "--ref", "--out", "--json"):
        assert flag in done.stdout


def test_git_state_is_untouched(repo: Path, tmp_path: Path) -> None:
    shots = shots_with_history(repo)
    before = git(repo, "status", "--porcelain")
    assert run(shots, tmp_path / "sheet.html")[0] == 0
    assert git(repo, "status", "--porcelain") == before
