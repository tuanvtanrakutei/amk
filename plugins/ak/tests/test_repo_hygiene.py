"""repo_hygiene.py reports what a project repository tracks that it should not, and never changes it.

Every repository here is invented, in a tmp dir.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE / "modernize" / "scripts" / "repo_hygiene.py"


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                       capture_output=True, text=True, check=True)
    return r.stdout


def make(tmp_path: Path, files: dict[str, str | bytes], ignore: str | None = ".ak/\n") -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    if ignore is not None:
        files = {".gitignore": ignore, **files}
    for rel, body in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body if isinstance(body, bytes) else body.encode())
    git(repo, "add", "-A", "-f")
    git(repo, "commit", "-qm", "init")
    return repo


def run(repo: Path, *extra: str):
    r = subprocess.run([sys.executable, str(SCRIPT), "--repo", str(repo), *extra], capture_output=True, text=True)
    return r


def kinds(repo: Path, *extra: str) -> dict[str, list[dict]]:
    r = run(repo, "--json", *extra)
    out: dict[str, list[dict]] = {}
    for f in json.loads(r.stdout)["findings"]:
        out.setdefault(f["kind"], []).append(f)
    return out


def test_clean_repo_exit_zero(tmp_path):
    repo = make(tmp_path, {"README.md": "x\n"})
    r = run(repo)
    assert r.returncode == 0 and "no finding" in r.stdout


def test_ak_not_ignored_is_high(tmp_path):
    repo = make(tmp_path, {"README.md": "x\n"}, ignore=None)
    (repo / ".ak").mkdir()
    (repo / ".ak" / "state.json").write_text("{}\n")
    k = kinds(repo)
    assert k["ak-not-ignored"][0]["severity"] == "HIGH"
    r = run(repo)
    assert r.returncode == 1 and ".gitignore" in r.stdout


def test_ak_ignored_is_clean(tmp_path):
    repo = make(tmp_path, {"README.md": "x\n"})
    (repo / ".ak").mkdir()
    assert "ak-not-ignored" not in kinds(repo)


def test_extraction_copy_flagged_and_lock_folder_exempt(tmp_path):
    repo = make(tmp_path, {
        "copy/output/A9_Phase2_ScreenAnalysis_x.md": "a\n",
        "copy/output/A9_DataCatalogue.md": "a\n",
        "copy/output/registers/A9_Evidence.json": "{}\n",
        "extraction/output/A9_Phase2_ScreenAnalysis_x.md": "a\n",
        "extraction/extraction.lock.json": "{}\n",
        "docs/Notes.md": "n\n",
    })
    k = kinds(repo)["extraction-copy"]
    paths = {f["path"] for f in k}
    assert "copy/output" in paths and "copy/output/registers" in paths
    assert not any(p.startswith("extraction") for p in paths)
    assert k[0]["severity"] == "MEDIUM" and "sync_extraction.py" in k[0]["why"]


def test_stray_files(tmp_path):
    repo = make(tmp_path, {"a.bak": "x\n", "b.orig": "x\n", "c.rej": "x\n",
                           "d~": "x\n", "Thumbs.db": "x\n", ".DS_Store": "x\n", "empty.txt": "", "ok.txt": "ok\n"})
    # Windows cannot create a file named nul on disk: put such entries straight into the index, on
    # every platform, so the commit below adds them everywhere (written to disk on Linux first, they
    # were already committed and the commit had nothing to add).
    blob = subprocess.run(["git", "-C", str(repo), "hash-object", "-w", "--stdin"], input="x" + chr(10),
                          capture_output=True, text=True).stdout.strip()
    for name in ("nul", "sub/NUL"):
        git(repo, "-c", "core.protectNTFS=false", "update-index", "--add", "--cacheinfo", f"100644,{blob},{name}")
    git(repo, "commit", "-qm", "dev")
    paths = {f["path"] for f in kinds(repo)["stray-file"]}
    assert paths == {"nul", "sub/NUL", "a.bak", "b.orig", "c.rej", "d~", "Thumbs.db", ".DS_Store", "empty.txt"}


def test_fixture_in_docs_count_and_inputs(tmp_path):
    files = {f"docs/Test_Instruction/scr/case{i}.txt": "x\n" for i in range(21)}
    files["docs/Test_Instruction/other/inputs/a.json"] = "{}\n"
    files["docs/Test_Instruction/third/cases_1.json"] = "{}\n"
    files["docs/Test_Instruction/small/one.txt"] = "x\n"
    repo = make(tmp_path, files)
    paths = {f["path"] for f in kinds(repo)["fixture-in-docs"]}
    assert paths == {"docs/Test_Instruction/scr", "docs/Test_Instruction/other", "docs/Test_Instruction/third"}
    assert run(repo).returncode == 0  # LOW only


def test_screen_record_results_not_flagged(tmp_path):
    files = {}
    for i in range(30):
        files[f"docs/Test_Instruction/scr/k{i}.backend.junit.xml"] = "<x/>\n"
    for n in ("g4.json", "rule-tests.json", "parity.json", "canary-api-1.json", "k.g4.json", "k.canary-ui-2.json",
              "k.rule-tests.json", "backend.junit.xml"):
        files[f"docs/Test_Instruction/scr/{n}"] = "{}\n"
    repo = make(tmp_path, files)
    assert "fixture-in-docs" not in kinds(repo)


def test_docs_option_restricts(tmp_path):
    files = {f"other/Test_Instruction/scr/c{i}.txt": "x\n" for i in range(25)}
    repo = make(tmp_path, files)
    assert "fixture-in-docs" in kinds(repo)
    assert "fixture-in-docs" not in kinds(repo, "--docs", "docs")


def test_generated_tracked_and_owner_pages_info(tmp_path):
    repo = make(tmp_path, {".ak/state.json": "{}\n", "x/__pycache__/m.pyc": "x\n", "run/batch/report.json": "{}\n",
                           "report.json": "{}\n", "docs/Review_Queue.md": "q\n", "docs/review_queue.json": "{}\n",
                           "docs/decisions/README.md": "r\n"})
    g = kinds(repo)["generated-tracked"][0]
    assert set(g["files"]) == {".ak/state.json", "x/__pycache__/m.pyc", "run/batch/report.json"}
    out = json.loads(run(repo, "--json").stdout)
    assert set(out["generated_kept"]) == {"docs/Review_Queue.md", "docs/review_queue.json", "docs/decisions/README.md"}
    assert "generated, kept: an owner page" in run(repo).stdout
    assert all("Review_Queue" not in f["path"] for fs in kinds(repo).values() for f in fs)


def test_large_file(tmp_path):
    big = b"x" * (5 * 1024 * 1024 + 1)
    repo = make(tmp_path, {"data/big.bin": big, "src/big.bin": big})
    paths = {f["path"] for f in kinds(repo)["large-file"]}
    assert paths == {"data/big.bin"}


def test_not_a_git_repo_exit_two(tmp_path):
    (tmp_path / "plain").mkdir()
    r = run(tmp_path / "plain")
    assert r.returncode == 2


def test_exit_codes_by_severity(tmp_path):
    repo = make(tmp_path, {"a.bak": "x\n"})
    assert run(repo).returncode == 1


def test_never_modifies_repo_and_lf_output(tmp_path):
    repo = make(tmp_path, {"nul": "x\n", "a.orig": "x\n", "copy/A9_Phase1_x.md": "a\n"}, ignore=None)
    (repo / ".ak").mkdir()
    before = (git(repo, "status", "--porcelain"), sorted(p.name for p in repo.rglob("*") if ".git" not in p.parts))
    r = run(repo)
    after = (git(repo, "status", "--porcelain"), sorted(p.name for p in repo.rglob("*") if ".git" not in p.parts))
    assert before == after
    assert "\r" not in r.stdout and "git rm --cached" in r.stdout
    assert "\r" not in SCRIPT.read_text() or False
    assert b"\r\n" not in SCRIPT.read_bytes()


def test_fixture_in_docs_reads_the_evidence_folder_of_the_new_layout(tmp_path):
    files = {f"docs/screens/scr/evidence/case{i}.txt": "x\n" for i in range(21)}
    files["docs/screens/other/evidence/inputs/a.json"] = "{}\n"
    files["docs/screens/small/evidence/one.txt"] = "x\n"
    files["docs/screens/scr/contract.md"] = "# plan\n"
    files["docs/screens/third/assets/cases_1.json"] = "{}\n"   # not the evidence folder
    for i in range(30):
        files[f"docs/screens/res/evidence/k{i}.backend.junit.xml"] = "<x/>\n"
    repo = make(tmp_path, files)
    paths = {f["path"] for f in kinds(repo)["fixture-in-docs"]}
    assert paths == {"docs/screens/scr/evidence", "docs/screens/other/evidence"}
    assert "fixture-in-docs" not in kinds(repo, "--docs", "elsewhere")
