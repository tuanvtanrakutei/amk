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

import pytest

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


def test_apply_migrations_runs_each_step_through_a_given_exec(monkeypatch):
    # A worktree's backend is a container compose does not know: its steps go through its own exec.
    monkeypatch.setattr(dev_stack, "run", lambda *a, **k: pytest.fail("compose exec was used"))
    seen: list[list[str]] = []

    def exec_step(step):
        seen.append(step)
        return subprocess.CompletedProcess(step, 0, "ok", "")

    assert dev_stack.apply_migrations([], "api", Path("."), "per-environment", exec_step=exec_step) == (True, False)
    assert [s[2] for s in seen] == ["makemigrations", "migrate"]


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


SHOP = {
    "name": "shop",
    "services": {
        "api": {
            "command": ["gunicorn", "x.wsgi"],
            "environment": {"DB_HOST": "db", "DB_PASSWORD": "secret"},
            "networks": {"app_net": {"ipv4_address": "172.20.0.5"}},
            "volumes": [{"type": "bind", "source": "/main/backend", "target": "/app"},
                        {"type": "volume", "source": "media", "target": "/media"}],
        },
        "web": {"command": ["pnpm", "dev"]},
    },
    "networks": {"app_net": {"name": "app_network"}},
}


def docker_world(main: Path, calls: list[list[str]], image_built: bool = True):
    """A fake `run` for the docker path: docker answers, git names `main` as the main checkout."""
    def fake_run(cmd, cwd, check=False, timeout=None):
        calls.append(cmd)
        if cmd[:3] == ["git", "rev-parse", "--path-format=absolute"]:
            return subprocess.CompletedProcess(cmd, 0, f"{main / '.git'}\n", "")
        if cmd[:3] == ["docker", "image", "inspect"]:
            return subprocess.CompletedProcess(cmd, 0 if image_built else 1, "", "")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    return fake_run


def test_the_container_run_is_a_docker_run_of_the_backend_image_with_no_fixed_address(tmp_path, monkeypatch):
    calls: list[list[str]] = []
    write(tmp_path / "docker-compose.yml", "services: {}\n")
    monkeypatch.setattr(dev_stack, "run", docker_world(tmp_path, calls))
    monkeypatch.setattr(dev_stack, "compose_config", lambda repo, files, profiles=None: SHOP)
    args = dev_stack.argparse.Namespace(local=False, config=None, compose=None)
    tmp = tmp_path / "tmpcopy"
    runner = dev_stack.schema_diff_runner(args, tmp_path, tmp)
    runner(tmp / "head" / "backend", ["makemigrations", "--check"])
    cmd = calls[-1]
    assert cmd[:3] == ["docker", "run", "--rm"]
    assert "compose" not in cmd and "--ip" not in cmd and "172.20.0.5" not in " ".join(cmd)
    assert cmd[cmd.index("--network") + 1] == "app_network"
    assert f"{tmp}:{dev_stack.SCHEMA_MOUNT}" in cmd
    assert cmd[cmd.index("-w") + 1] == f"{dev_stack.SCHEMA_MOUNT}/head/backend"
    assert "media:/media" in cmd and "/main/backend:/app" not in cmd
    assert "DB_HOST=db" in cmd and "DB_PASSWORD=secret" in cmd
    at = cmd.index("--entrypoint")
    assert cmd[at:at + 5] == ["--entrypoint", "python", "shop-api", "manage.py", "makemigrations"]


def test_a_backend_image_not_built_cannot_run_schema_diff(tmp_path, monkeypatch):
    calls: list[list[str]] = []
    write(tmp_path / "docker-compose.yml", "services: {}\n")
    monkeypatch.setattr(dev_stack, "run", docker_world(tmp_path, calls, image_built=False))
    monkeypatch.setattr(dev_stack, "compose_config", lambda repo, files, profiles=None: SHOP)
    args = dev_stack.argparse.Namespace(local=False, config=None, compose=None)
    with pytest.raises(dev_stack.WorktreeError, match=r"shop-api is not built; run `dev_stack.py up`"):
        dev_stack.schema_diff_runner(args, tmp_path, tmp_path / "tmpcopy")


def test_schema_diff_reads_config_and_compose_from_the_main_checkout(tmp_path, monkeypatch):
    main, tree = tmp_path / "main", tmp_path / "wt"
    write(main / "docker-compose.yml", "services: {}\n")
    write(main / "docker-compose.override.yml", "{}\n")
    tree.mkdir()
    seen: list[list[Path]] = []

    def fake_config(repo, files, profiles=None):
        seen.append([repo] + list(files))
        return SHOP
    monkeypatch.setattr(dev_stack, "run", docker_world(main, []))
    monkeypatch.setattr(dev_stack, "compose_config", fake_config)
    args = dev_stack.argparse.Namespace(local=False, config=None, compose=None)
    dev_stack.schema_diff_runner(args, tree, tmp_path / "tmpcopy")
    assert seen == [[main, main / "docker-compose.yml", main / "docker-compose.override.yml"]]


def test_schema_diff_on_a_worktree_measures_the_worktrees_branch(tmp_path, capsys):
    repo = project(tmp_path)
    tree = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", "-b", "feature", str(tree), "base")
    write(tree / "backend" / "shop" / "models.txt", "code\nname\nprice\n")
    before = migrations_on_disk(repo)
    assert dev_stack.main(["schema-diff", "--repo", str(tree), "--base", "base", "--local"]) == 3
    out = capsys.readouterr().out
    assert "Add field price" in out
    assert "(a worktree; its branch is measured)" in out
    assert migrations_on_disk(repo) == before
    capsys.readouterr()
    assert dev_stack.main(["schema-diff", "--repo", str(repo), "--base", "base", "--local"]) == 0
    assert "a worktree" not in capsys.readouterr().out


def test_schema_diff_takes_the_backend_env_of_the_main_checkout_when_the_worktree_has_none(tmp_path, capsys):
    repo = project(tmp_path)
    write(repo / "backend" / ".env", "DB_NAME=x\n")
    tree = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", "-b", "feature", str(tree), "base")
    assert dev_stack.main(["schema-diff", "--repo", str(tree), "--base", "base", "--local"]) == 0
    assert "env       backend/.env from the main checkout" in capsys.readouterr().out
    assert dev_stack.main(["schema-diff", "--repo", str(repo), "--base", "base", "--local"]) == 0
    assert "from the main checkout" not in capsys.readouterr().out
