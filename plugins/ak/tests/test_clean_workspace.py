"""What `$ak clean` offers, tested on throwaway workspaces.

The risk here is one-directional. A command that offers too little wastes disk; a
command that offers too much destroys evidence that cannot be re-acquired - the
database may have changed, and on a customer site the kit may never see it again.
So most of what follows asserts a *refusal*: the cited session survives, the last
session survives, the newest export survives, the supplied file survives without
the flag that names it.

The first test is the case that decided the design. On a real workspace the
newest staging session for the frontend holds four files, because that acquisition
declared `skip_object_export`, while the session the register cites dozens of times
is three weeks older and holds every definition text. Any rule phrased as "keep the
newest" deletes the evidence and keeps the husk.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "scripts"))
sys.path.insert(0, str(PACKAGE / "contracts"))

import clean_workspace as clean  # noqa: E402
from workspace import Workspace  # noqa: E402

MANIFEST = """version: '2.2'
app:
  id: A99
artifacts:
- id: FRONTEND
  source_ref:
    type: local_path
    value: input/access/frontend.mdb
"""


def write(path: Path, text: str = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def space(tmp_path: Path) -> Workspace:
    """A current-layout workspace with one artifact and one published register."""
    write(tmp_path / "manifest.yaml", MANIFEST)
    write(tmp_path / "input" / "access" / "frontend.mdb")
    write(tmp_path / "output" / "registers" / "A97_Evidence.json", json.dumps({
        "items": [{"id": "E-1", "source": ".ak/staging/FRONTEND/fresh-01/forms/menu.txt"}],
    }))
    return Workspace(tmp_path)


def offered(space: Workspace) -> dict[str, dict]:
    return {item["path"]: item for item in clean.survey(space)}


# --- staging sessions --------------------------------------------------------


def test_the_cited_session_survives_a_newer_uncited_one(space: Workspace) -> None:
    old = write(space.root / ".ak/staging/FRONTEND/fresh-01/forms/menu.txt", "definition")
    new = write(space.root / ".ak/staging/FRONTEND/acquire-ff/schema/tables.txt", "names")
    # Explicit times, not `touch()`: see test_with_nothing_cited_the_newest_session_is_kept.
    os.utime(old.parent.parent, (1_700_000_000, 1_700_000_000))
    os.utime(new.parent.parent, (1_700_000_600, 1_700_000_600))  # newer than the cited session

    found = offered(space)
    assert ".ak/staging/FRONTEND/acquire-ff" in found
    assert ".ak/staging/FRONTEND/fresh-01" not in found
    assert old.is_file()


def test_a_databases_last_session_is_never_offered(space: Workspace) -> None:
    write(space.root / ".ak/staging/BACKEND/acquire-01/schema/tables.txt")
    assert ".ak/staging/BACKEND/acquire-01" not in offered(space)


def test_with_nothing_cited_the_newest_session_is_kept(space: Workspace) -> None:
    first = write(space.root / ".ak/staging/BACKEND/acquire-01/schema/tables.txt")
    second = write(space.root / ".ak/staging/BACKEND/acquire-02/schema/tables.txt")
    # Set both times rather than touching one. `touch()` leaves the two a few
    # microseconds apart, and Windows' clock granularity is about 16ms, so on CI they
    # arrived equal and the tie decided the test instead of the rule.
    os.utime(first.parent.parent, (1_700_000_000, 1_700_000_000))
    os.utime(second.parent.parent, (1_700_000_600, 1_700_000_600))

    found = offered(space)
    assert ".ak/staging/BACKEND/acquire-01" in found
    assert ".ak/staging/BACKEND/acquire-02" not in found
    assert second.is_file() and first.is_file()  # survey removes nothing


def test_sessions_written_in_the_same_clock_tick_keep_the_later_name(
        space: Workspace) -> None:
    """A tie is not hypothetical - it is what broke this file on Windows CI. With the
    clock unable to separate them the name is the only signal left, and offering the
    later session for deletion while keeping the earlier one is the wrong answer for a
    command whose whole promise is that it deletes nothing that is live."""
    write(space.root / ".ak/staging/BACKEND/acquire-01/schema/tables.txt")
    write(space.root / ".ak/staging/BACKEND/acquire-02/schema/tables.txt")
    for name in ("acquire-01", "acquire-02"):
        os.utime(space.root / ".ak/staging/BACKEND" / name,
                 (1_700_000_000, 1_700_000_000))

    found = offered(space)
    assert ".ak/staging/BACKEND/acquire-02" not in found
    assert ".ak/staging/BACKEND/acquire-01" in found


# --- kit directories in a place nothing resolves -----------------------------


def test_a_staging_outside_ak_is_offered(space: Workspace) -> None:
    write(space.root / ".ak/staging/FRONTEND/fresh-01/forms/menu.txt")
    write(space.root / "staging/FRONTEND/acquire-99/forms/menu.txt")
    assert "staging" in offered(space)


def test_it_is_not_offered_when_ak_has_no_counterpart(space: Workspace) -> None:
    """A half-migrated workspace, where the top-level directory is still the live one."""
    write(space.root / "staging/FRONTEND/acquire-99/forms/menu.txt")
    assert "staging" not in offered(space)


def test_a_legacy_workspace_keeps_its_own_layout(tmp_path: Path) -> None:
    write(tmp_path / "manifest.yaml", MANIFEST.replace("input/", "sources/"))
    write(tmp_path / "sources/access/frontend.mdb")
    write(tmp_path / "acquired/staging/FRONTEND/fresh-01/forms/menu.txt")
    write(tmp_path / "runs/A99-P1/tasks.json", "{}")

    found = offered(Workspace(tmp_path))
    assert "runs" not in found
    assert "acquired/staging" not in found


# --- export packages ---------------------------------------------------------


def test_a_superseded_export_package_is_offered_and_the_newest_is_not(space: Workspace) -> None:
    for name in ("FRONTEND-2026-09-01", "FRONTEND-2026-09-04", "FRONTEND-2026-09-08"):
        write(space.root / "input/exports" / name / "forms" / "menu.txt")
    write(space.root / "manifest.yaml", MANIFEST + """- id: FRONTEND_EXPORT
  source_ref:
    type: local_path
    value: input/exports/FRONTEND-2026-09-04
""")

    found = offered(space)
    assert "input/exports/FRONTEND-2026-09-01" in found
    assert found["input/exports/FRONTEND-2026-09-01"]["guard"] == "input"
    assert "input/exports/FRONTEND-2026-09-04" not in found  # cited by the manifest
    assert "input/exports/FRONTEND-2026-09-08" not in found  # newest for its artifact


def test_a_same_day_variant_is_the_same_artifact(space: Workspace) -> None:
    """One workspace exported four times per artifact: `-2026-09-10`, `_new`, `-2026-09-14`, `b`.

    Read as four artifacts rather than one, each is the newest of its own family and
    the guard below never fires - which is how eight packages accumulated.
    """
    assert clean.package_artifact("2003_A34936EA-2026-09-10_new") == "2003_A34936EA"
    assert clean.package_artifact("2003_A34936EA-2026-09-14b") == "2003_A34936EA"

    for name in ("FRONTEND-2026-09-10", "FRONTEND-2026-09-10_new",
                 "FRONTEND-2026-09-14", "FRONTEND-2026-09-14b"):
        write(space.root / "input/exports" / name / "forms" / "menu.txt")
        # Explicit times, not `touch()`: the newest export has to be newer than the rest by
        # more than the clock can blur (see test_with_nothing_cited_the_newest_session_is_kept).
        when = 1_700_000_600 if name == "FRONTEND-2026-09-14b" else 1_700_000_000
        os.utime(space.root / "input/exports" / name, (when, when))
    write(space.root / "manifest.yaml", MANIFEST + """- id: FRONTEND_EXPORT
  source_ref:
    type: local_path
    value: input/exports/FRONTEND-2026-09-14b
""")

    found = {path for path in offered(space) if path.startswith("input/exports")}
    assert found == {
        "input/exports/FRONTEND-2026-09-10",
        "input/exports/FRONTEND-2026-09-10_new",
        "input/exports/FRONTEND-2026-09-14",
    }


def test_nothing_is_offered_when_no_package_is_cited(space: Workspace) -> None:
    """Exported but not yet acquired - every package is still someone's next step."""
    for name in ("FRONTEND-2026-09-01", "FRONTEND-2026-09-08"):
        write(space.root / "input/exports" / name / "forms" / "menu.txt")
    assert not [path for path in offered(space) if path.startswith("input/exports")]


# --- supplied files ----------------------------------------------------------


def test_a_lock_file_beside_a_declared_database_is_offered(space: Workspace) -> None:
    write(space.root / "input/access/frontend.ldb")
    found = offered(space)
    assert "input/access/frontend.ldb" in found
    assert found["input/access/frontend.ldb"]["kind"] == "file"
    assert "input/access/frontend.mdb" not in found


def test_an_undeclared_database_is_left_alone_when_nothing_is_declared(tmp_path: Path) -> None:
    write(tmp_path / "manifest.yaml", "version: '2.2'\napp:\n  id: A99\n")
    write(tmp_path / "input/access/one.mdb")
    write(tmp_path / "input/access/two.mdb")
    assert not offered(Workspace(tmp_path))


def test_a_keep_a_copy_folder_is_offered(space: Workspace) -> None:
    """A real workspace held `precleanup/` and `pretabledelete/`, 135 MB no artifact names."""
    write(space.root / "input/access/pretabledelete/before.mdb")
    found = offered(space)
    assert found["input/access/pretabledelete"]["kind"] == "directory"
    assert found["input/access/pretabledelete"]["guard"] == "input"


# --- bundles -----------------------------------------------------------------


def bundle(root: Path, name: str) -> Path:
    write(root / ".ak/bundles" / name / "bundle.json", json.dumps({"bundle_id": name}))
    return root / ".ak/bundles" / name


def test_a_bundle_nothing_cites_goes_and_a_cited_one_stays(space: Workspace) -> None:
    """One register cited a superseded bundle 26 times; another, five of its seven never."""
    superseded = bundle(space.root, "2026-09-10-aaaaaaaa")
    cited = bundle(space.root, "2026-09-10-bbbbbbbb")
    newest = bundle(space.root, "2026-09-14-cccccccc")
    # Explicit times, not `touch()`. On Windows CI the three files arrived with equal mtimes
    # and `max()` kept the first of the tie, so the clock decided this test instead of the
    # rule (see test_with_nothing_cited_the_newest_session_is_kept, which fixed the same thing).
    for path, when in ((superseded, 1_700_000_000), (cited, 1_700_000_000), (newest, 1_700_000_600)):
        os.utime(path / "bundle.json", (when, when))
    write(space.root / "output/A99_Phase1.md",
          "| Supersedes | `.ak/bundles/2026-09-10-bbbbbbbb`, before the table removal |")

    found = offered(space)
    assert ".ak/bundles/2026-09-10-aaaaaaaa" in found
    assert ".ak/bundles/2026-09-10-bbbbbbbb" not in found  # cited, in a table cell
    assert ".ak/bundles/2026-09-14-cccccccc" not in found  # what every command reads
    assert superseded.is_dir() and cited.is_dir()


def test_a_lone_bundle_is_never_offered(space: Workspace) -> None:
    bundle(space.root, "2026-09-10-aaaaaaaa")
    assert not [path for path in offered(space) if path.startswith(".ak/bundles")]


# --- removal -----------------------------------------------------------------


def test_input_entries_need_their_own_flag(space: Workspace) -> None:
    write(space.root / "input/access/frontend.ldb")
    write(space.root / ".ak/snapshots/acquire-01/frontend.mdb")
    found = clean.survey(space)

    removed = clean.remove(space.root, found, include_input=False)
    assert removed == [".ak/snapshots"]
    assert (space.root / "input/access/frontend.ldb").is_file()

    assert clean.remove(space.root, clean.survey(space), include_input=True) == [
        "input/access/frontend.ldb",
    ]
    assert not (space.root / "input/access/frontend.ldb").exists()


def test_a_protected_path_is_refused(space: Workspace) -> None:
    entry = {"path": ".ak/staging", "guard": "kit"}
    with pytest.raises(PermissionError):
        clean.remove(space.root, [entry], include_input=False)
    assert (space.root / "input").is_dir()

    with pytest.raises(PermissionError):
        clean.remove(space.root, [{"path": "..", "guard": "kit"}], include_input=False)


# --- reading a citation ------------------------------------------------------


@pytest.mark.parametrize("text, expected", [
    (r'"C:\work\app\.ak\staging\FRONTEND\fresh-01\forms\menu.txt"',
     ".ak/staging/FRONTEND/fresh-01/forms/menu.txt"),
    ("see input/exports/FRONTEND-2026-09-04/forms/menu.txt, line 12",
     "input/exports/FRONTEND-2026-09-04/forms/menu.txt"),
    ("[the export](input/exports/FRONTEND-2026-09-04)",
     "input/exports/FRONTEND-2026-09-04"),
    ("input/access/業務支援（windows11専用）.mdb",
     "input/access/業務支援（windows11専用）.mdb"),
    ("input/access/受発注(食材)ac2003(appがx86).mdb",
     "input/access/受発注(食材)ac2003(appがx86).mdb"),
    ("| Supersedes | `.ak/bundles/2026-09-10-50cfe32e`, before the removal |",
     ".ak/bundles/2026-09-10-50cfe32e"),
    ("The text was read out of .ak/staging/FRONTEND/fresh-01.",
     ".ak/staging/FRONTEND/fresh-01"),
])
def test_a_citation_reduces_to_one_workspace_relative_key(text: str, expected: str) -> None:
    assert expected in clean.paths_in(text)


def test_a_longer_name_is_not_mistaken_for_a_root(space: Workspace) -> None:
    assert clean.paths_in("no-input/exports/FRONTEND-2026-09-01") == set()
