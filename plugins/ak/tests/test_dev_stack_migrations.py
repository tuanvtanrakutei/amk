"""Migrations follow MIGRATIONS_POLICY: `up` runs the policy's steps, and `schema-diff` measures a
change's schema operations without writing into the project's backend.

`schema-diff` runs here with `--local` against a stand-in `manage.py`: it keeps one field name per
line in `models.txt` and "generates" a migration listing the fields no earlier migration lists,
which is the part of Django's behaviour the command relies on (`makemigrations` writes files,
`--check --dry-run` prints `Migrations for ...` and exits 1). The docker path is not run here.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "modernize" / "scripts"))

import dev_stack  # noqa: E402

FAKE_MANAGE = '''import sys
from pathlib import Path

here = Path(__file__).resolve().parent
args = sys.argv[1:]
app = here / "shop"
fields = set((app / "models.txt").read_text().split())
mig = app / "migrations"
done = set()
for f in sorted(mig.glob("0*.py")):
    done |= set(f.read_text().split())
new = sorted(fields - done)
if "--check" in args:
    if new:
        print("Migrations for 'shop':")
        for name in new:
            print("  - Add field " + name)
        sys.exit(1)
    print("No changes detected")
    sys.exit(0)
if new:
    count = len(list(mig.glob("0*.py"))) + 1
    (mig / ("%04d_auto.py" % count)).write_text("\\n".join(new))
'''


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           "-c", "core.autocrlf=false", *args],
                          cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def project(tmp_path: Path) -> Path:
    """A repository whose migrations are git-ignored (per-environment), with a base commit tagged."""
    repo = tmp_path / "repo"
    write(repo / ".gitignore", "backend/shop/migrations/0*.py\n")
    write(repo / "backend" / "manage.py", FAKE_MANAGE)
    write(repo / "backend" / "shop" / "models.txt", "code\nname\n")
    write(repo / "backend" / "shop" / "migrations" / "__init__.py", "")
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    git(repo, "tag", "base")
    return repo


def migrations_on_disk(repo: Path) -> list[str]:
    return sorted(p.name for p in (repo / "backend" / "shop" / "migrations").glob("*.py"))


# --- the policy's steps in `up` ------------------------------------------------------------------

def test_owned_applies_the_committed_migrations_then_checks_and_never_generates():
    steps = dev_stack.migration_steps("owned")
    assert steps == [dev_stack.MIGRATE, dev_stack.CHECK]
    assert all("--check" in s for s in steps if "makemigrations" in s)


def test_per_environment_generates_then_applies():
    assert dev_stack.migration_steps("per-environment") == [dev_stack.MAKE, dev_stack.MIGRATE]


def test_external_only_applies():
    assert dev_stack.migration_steps("external") == [dev_stack.MIGRATE]


def test_an_unknown_policy_has_no_steps():
    assert dev_stack.migration_steps("sometimes") == []


def test_the_policy_is_read_from_project_config_and_defaults_to_owned(tmp_path):
    assert dev_stack.migrations_policy(tmp_path, None) == "owned"
    cfg = tmp_path / "docs" / "PROJECT_CONFIG.md"
    write(cfg, "| Key | Value | Notes |\n|---|---|---|\n| `MIGRATIONS_POLICY` | `{{MIGRATIONS_POLICY}}` | x |\n")
    assert dev_stack.migrations_policy(tmp_path, None) == "owned"
    write(cfg, "| Key | Value | Notes |\n|---|---|---|\n| `MIGRATIONS_POLICY` | `Per-Environment` | x |\n")
    assert dev_stack.migrations_policy(tmp_path, None) == "per-environment"


def fake_exec(outcomes: dict[str, tuple[int, str]], calls: list[list[str]]):
    def fake_run(cmd, cwd, check=False, timeout=None):
        calls.append(cmd)
        key = " ".join(cmd[cmd.index("manage.py") + 1:])
        code, out = outcomes.get(key, (0, "ok"))
        return subprocess.CompletedProcess(cmd, code, out, "")
    return fake_run


def test_owned_reports_a_model_change_without_a_migration(monkeypatch, capsys):
    calls: list[list[str]] = []
    outcomes = {"makemigrations --check --dry-run --noinput": (1, "Migrations for 'shop':\n  - Add field price")}
    monkeypatch.setattr(dev_stack, "run", fake_exec(outcomes, calls))
    ran, missing = dev_stack.apply_migrations(["docker", "compose"], "api", Path("."), "owned")
    assert (ran, missing) == (True, True)
    out = capsys.readouterr().out
    assert "MISSING MIGRATIONS" in out and "Add field price" in out and "commit" in out
    run_steps = [c[c.index("manage.py") + 1:] for c in calls]
    assert run_steps == [["migrate", "--noinput"], ["makemigrations", "--check", "--dry-run", "--noinput"]]
    assert not any(s[0] == "makemigrations" and "--check" not in s for s in run_steps)


def test_owned_with_every_migration_committed_is_clean(monkeypatch, capsys):
    calls: list[list[str]] = []
    monkeypatch.setattr(dev_stack, "run", fake_exec({"makemigrations --check --dry-run --noinput": (0, "No changes detected")}, calls))
    assert dev_stack.apply_migrations(["docker", "compose"], "api", Path("."), "owned") == (True, False)
    assert "makemigrations --check --dry-run: ok" in capsys.readouterr().out


def test_a_failed_migrate_stops_up(monkeypatch, capsys):
    calls: list[list[str]] = []
    monkeypatch.setattr(dev_stack, "run", fake_exec({"migrate --noinput": (1, "django.db.utils.OperationalError: boom")}, calls))
    assert dev_stack.apply_migrations(["docker", "compose"], "api", Path("."), "owned") == (False, False)
    assert len(calls) == 1
    assert "migrate: FAILED" in capsys.readouterr().out


def test_per_environment_runs_makemigrations_before_migrate(monkeypatch):
    calls: list[list[str]] = []
    monkeypatch.setattr(dev_stack, "run", fake_exec({}, calls))
    assert dev_stack.apply_migrations(["docker", "compose"], "api", Path("."), "per-environment") == (True, False)
    assert [c[c.index("manage.py") + 1] for c in calls] == ["makemigrations", "migrate"]


# --- schema-diff ---------------------------------------------------------------------------------

def test_no_schema_change_exits_0(tmp_path, capsys):
    repo = project(tmp_path)
    git(repo, "checkout", "-q", "-b", "feature")
    write(repo / "backend" / "shop" / "views.txt", "a view\n")
    assert dev_stack.main(["schema-diff", "--repo", str(repo), "--base", "base", "--local"]) == 0
    assert "no schema change" in capsys.readouterr().out


def test_a_new_field_exits_3_with_only_that_operation(tmp_path, capsys):
    repo = project(tmp_path)
    git(repo, "checkout", "-q", "-b", "feature")
    write(repo / "backend" / "shop" / "models.txt", "code\nname\nprice\n")
    assert dev_stack.main(["schema-diff", "--repo", str(repo), "--base", "base", "--local"]) == 3
    out = capsys.readouterr().out
    assert "Add field price" in out
    assert "Add field code" not in out and "Add field name" not in out


def test_the_baseline_is_the_merge_base_not_the_base_branch_tip(tmp_path, capsys):
    repo = project(tmp_path)
    git(repo, "checkout", "-q", "-b", "feature")
    write(repo / "backend" / "shop" / "models.txt", "code\nname\nprice\n")
    git(repo, "commit", "-q", "-am", "price")
    git(repo, "checkout", "-q", "-b", "target", "base")
    write(repo / "backend" / "shop" / "models.txt", "code\nname\nstock\n")
    git(repo, "commit", "-q", "-am", "stock")
    git(repo, "checkout", "-q", "feature")
    assert dev_stack.main(["schema-diff", "--repo", str(repo), "--base", "target", "--local"]) == 3
    out = capsys.readouterr().out
    assert "Add field price" in out and "stock" not in out


def test_the_projects_own_migrations_are_never_written_or_read(tmp_path, capsys):
    repo = project(tmp_path)
    # A developer's locally generated (ignored) migration already lists every field.
    write(repo / "backend" / "shop" / "migrations" / "0001_local.py", "code\nname\nprice\n")
    git(repo, "checkout", "-q", "-b", "feature")
    write(repo / "backend" / "shop" / "models.txt", "code\nname\nprice\n")
    before = migrations_on_disk(repo)
    assert dev_stack.main(["schema-diff", "--repo", str(repo), "--base", "base", "--local"]) == 3
    assert "Add field price" in capsys.readouterr().out
    assert migrations_on_disk(repo) == before == ["0001_local.py", "__init__.py"]


def test_no_merge_base_cannot_run(tmp_path, capsys):
    repo = project(tmp_path)
    assert dev_stack.main(["schema-diff", "--repo", str(repo), "--base", "no-such-ref", "--local"]) == 2
    assert "cannot run" in capsys.readouterr().out


def test_a_baseline_that_cannot_generate_cannot_run(tmp_path, capsys):
    repo = project(tmp_path)
    write(repo / "backend" / "manage.py", "import sys\nprint('ImportError: no settings')\nsys.exit(1)\n")
    git(repo, "commit", "-q", "-am", "broken")
    git(repo, "tag", "-f", "base")
    assert dev_stack.main(["schema-diff", "--repo", str(repo), "--base", "base", "--local"]) == 2
    assert "baseline's makemigrations failed" in capsys.readouterr().out


def test_the_container_run_mounts_the_temporary_copy_and_names_the_backend_service(tmp_path, monkeypatch):
    calls: list[list[str]] = []

    def fake_run(cmd, cwd, check=False, timeout=None):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")
    write(tmp_path / "docker-compose.yml", "services: {}\n")
    monkeypatch.setattr(dev_stack, "run", fake_run)
    monkeypatch.setattr(dev_stack, "compose_config", lambda repo, files, profiles=None: {
        "services": {"api": {"command": ["gunicorn", "x.wsgi"]}, "web": {"command": ["pnpm", "dev"]}}})
    args = dev_stack.argparse.Namespace(local=False, config=None, compose=None)
    tmp = tmp_path / "tmpcopy"
    runner = dev_stack.schema_diff_runner(args, tmp_path, tmp)
    runner(tmp / "head" / "backend", ["makemigrations", "--check"])
    cmd = calls[-1]
    assert cmd[:2] == ["docker", "compose"]
    assert cmd[cmd.index("run"):cmd.index("run") + 4] == ["run", "--rm", "--no-deps", "-T"]
    assert f"{tmp}:{dev_stack.SCHEMA_MOUNT}" in cmd
    assert cmd[cmd.index("-w") + 1] == f"{dev_stack.SCHEMA_MOUNT}/head/backend"
    assert cmd[cmd.index("--entrypoint") + 1:cmd.index("--entrypoint") + 5] == ["python", "api", "manage.py", "makemigrations"]
