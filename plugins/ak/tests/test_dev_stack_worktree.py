"""`dev_stack.py worktree`: another branch in a worktree of its own, without running docker.

The compose shape is what `docker compose config --format json` prints for a project whose
frontend bind-mounts its folder and whose end-to-end runner is a service of its own in a browser
image, behind a profile, reaching the frontend by its service name.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "modernize" / "scripts"))

import dev_stack  # noqa: E402


def compose(main: Path) -> dict:
    return {
        "name": "shop",
        "services": {
            "web_frontend": {
                "build": {"context": str(main), "dockerfile": ".docker/frontend/Dockerfile"},
                "container_name": "shop_frontend",
                "command": ["sh", "-c", "pnpm install --frozen-lockfile && pnpm run start"],
                "environment": {"VITE_API_URL": "http://web_backend:8000", "CHOKIDAR_USEPOLLING": "true"},
                "ports": [{"target": 3000, "published": "3000"}],
                "volumes": [{"type": "bind", "source": str(main / "frontend"), "target": "/app"}],
                "networks": {"shop_net": None, "shared_net": None},
            },
            "web_backend": {
                "build": {"context": str(main), "dockerfile": ".docker/api/Dockerfile"},
                "command": ["gunicorn", "app.wsgi:application"],
                "ports": [{"target": 8000, "published": "8001"}],
                "networks": {"shop_net": None},
            },
            "web_e2e": {
                "image": "browser-runner:1.0",
                "profiles": ["e2e"],
                "working_dir": "/app",
                "environment": {"E2E_BASE_URL": "http://shop_frontend:3000/shop/", "CI": "true"},
                "volumes": [{"type": "bind", "source": str(main / "frontend"), "target": "/app"}],
                "networks": {"shop_net": None},
            },
        },
        "networks": {"shop_net": {"name": "shop_network"}, "shared_net": {"name": "shared_net", "external": True}},
    }


CONFIG_MD = """# PROJECT_CONFIG

| Key | Value | Notes |
|---|---|---|
| `FE_ROUTE_BASE` | `/shop` | |
| `PACKAGE_MANAGER` | `pnpm` | |
| `FE_E2E_TEST_CMD` | `docker compose -f .docker/docker-compose.yml --profile e2e run --rm --no-deps -T web_e2e npx playwright test` | |
| `COMPOSE_FILE` | `.docker/docker-compose.yml` | |
| `FRONTEND_SERVICE` | `web_frontend` | |
| `WORKTREE_COPY_FILES` | `frontend/.env, backend/.env, frontend/.env.local` | |
| `WORKTREE_PORTS` | `3100-3299` | |
"""


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A main checkout with a config, a compose file and the ignored files, and a docker/git that
    answer every query with 'nothing there' and record what is asked."""
    main = tmp_path / "repo"
    (main / "docs").mkdir(parents=True)
    (main / "docs" / "PROJECT_CONFIG.md").write_text(CONFIG_MD, encoding="utf-8", newline="\n")
    (main / ".docker").mkdir()
    (main / ".docker" / "docker-compose.yml").write_text("services: {}\n", encoding="utf-8")
    (main / "frontend").mkdir()
    (main / "frontend" / "package.json").write_text("{}\n", encoding="utf-8")
    (main / "frontend" / ".env").write_text("VITE_X=1\n", encoding="utf-8")
    (main / "backend").mkdir()
    (main / "backend" / ".env").write_text("DB_NAME=x\n", encoding="utf-8")
    calls: list[list[str]] = []

    def fake_run(cmd, cwd, check=False, timeout=None):
        calls.append(list(cmd))
        if cmd[:3] == ["git", "rev-parse", "--path-format=absolute"]:
            return subprocess.CompletedProcess(cmd, 0, str(main / ".git") + "\n", "")
        return subprocess.CompletedProcess(cmd, 1, "", "")

    monkeypatch.setattr(dev_stack, "run", fake_run)
    monkeypatch.setattr(dev_stack, "compose_config", lambda repo, files, profiles=None: compose(main))
    monkeypatch.setattr(dev_stack, "port_is_free", lambda port: port >= 3102)
    return main, calls


# --- slug, port, copy list --------------------------------------------------------------------------

def test_the_slug_is_the_branchs_last_segment_made_safe_for_a_folder_and_a_container():
    assert dev_stack.worktree_slug("feature/F-12_Order Entry", None) == "f-12-order-entry"
    assert dev_stack.worktree_slug("fix/" + "x" * 60, None) == "x" * 40
    assert dev_stack.worktree_slug("///", None) == "worktree"
    assert dev_stack.worktree_slug("feature/a", "mine-2") == "mine-2"


@pytest.mark.parametrize("name", ["Upper", "-lead", "a/b", "", "x" * 41])
def test_a_name_that_is_not_a_safe_slug_is_refused(name):
    with pytest.raises(dev_stack.WorktreeError):
        dev_stack.worktree_slug("feature/a", name)


def test_the_port_is_the_first_free_one_of_the_range():
    assert dev_stack.port_range(None) == (3100, 3299)
    assert dev_stack.port_range("4000 - 4010") == (4000, 4010)
    assert dev_stack.free_port(3100, 3299, is_free=lambda p: p not in (3100, 3101)) == 3102
    with pytest.raises(dev_stack.WorktreeError):
        dev_stack.free_port(3100, 3101, is_free=lambda p: False)


@pytest.mark.parametrize("value", ["3100", "80-90", "3299-3100", "a-b"])
def test_a_port_range_that_is_not_one_is_refused(value):
    with pytest.raises(dev_stack.WorktreeError):
        dev_stack.port_range(value)


def test_the_copy_list_is_repository_paths_and_only_those():
    assert dev_stack.copy_list("`frontend/.env`, backend\\.env, frontend/.env") == ["frontend/.env", "backend/.env"]
    assert dev_stack.copy_list(None) == []
    for bad in ("../secrets.env", "/etc/passwd", "C:/x.env", "a/../../b"):
        with pytest.raises(dev_stack.WorktreeError):
            dev_stack.copy_list(bad)


def test_a_file_is_copied_only_when_the_worktree_lacks_it_and_the_main_checkout_has_it(tmp_path):
    main, tree = tmp_path / "main", tmp_path / "tree"
    (main / "frontend").mkdir(parents=True)
    (main / "frontend" / ".env").write_text("A=1\n", encoding="utf-8")
    (main / "backend").mkdir()
    (main / "backend" / ".env").write_text("B=1\n", encoding="utf-8")
    (tree / "backend").mkdir(parents=True)
    (tree / "backend" / ".env").write_text("B=own\n", encoding="utf-8")

    plan = dev_stack.copy_plan(main, tree, ["frontend/.env", "backend/.env", "frontend/.env.local"])
    assert plan == [("frontend/.env", "copy"), ("backend/.env", "present"), ("frontend/.env.local", "missing")]


def test_a_config_value_left_unfilled_or_not_applicable_reads_as_absent():
    values = dev_stack.config_values("| `A` | `x` | |\n| `B` | `{{B}}` | |\n| `C` | n/a - none | |\n| `A` | `y` | |\n")
    assert values == {"A": "x"}


# --- the command lines -----------------------------------------------------------------------------

def test_the_frontend_container_repeats_the_service_with_the_worktree_mounted(tmp_path):
    main, tree = tmp_path / "repo", tmp_path / "repo" / ".claude" / "worktrees" / "f-12"
    (main / "frontend").mkdir(parents=True)
    (main / "frontend" / "package.json").write_text("{}", encoding="utf-8")

    run, connect = dev_stack.frontend_commands(compose(main), "web_frontend", main, tree, "f-12", 3105, "pnpm")

    assert run[:4] == ["docker", "run", "-d", "--name"] and run[4] == "shop-wt-f-12"
    joined = " ".join(run)
    assert f"{tree / 'frontend'}:/app" in run
    assert "shop-wt-f-12-node_modules:/app/node_modules" in run
    assert "shop-pnpm-store:/pnpm-store" in run and "npm_config_store_dir=/pnpm-store" in run
    assert run[run.index("--network") + 1] == "shop_network"
    assert run[run.index("-p") + 1] == "3105:3000"
    assert "VITE_API_URL=http://web_backend:8000" in run
    assert str(main / "frontend") + ":" not in joined
    assert run[-4:] == ["shop-web_frontend", "sh", "-c", "pnpm install --frozen-lockfile && pnpm run start"]
    assert connect == ["docker", "network", "connect", "shared_net", "shop-wt-f-12"]


def test_npm_projects_get_no_pnpm_store(tmp_path):
    main = tmp_path / "repo"
    (main / "frontend").mkdir(parents=True)
    (main / "frontend" / "package.json").write_text("{}", encoding="utf-8")
    run = dev_stack.frontend_commands(compose(main), "web_frontend", main, main / "wt", "s", 3100, "npm")[0]
    assert not any("pnpm-store" in a for a in run)


def test_the_e2e_command_is_read_from_the_compose_line():
    parsed = dev_stack.parse_compose_command(
        "docker compose -f .docker/c.yml --profile e2e run --rm --no-deps -T -e X=1 web_e2e npx playwright test")
    assert parsed == {"files": [".docker/c.yml"], "profiles": ["e2e"], "sub": "run", "service": "web_e2e",
                      "command": ["npx", "playwright", "test"]}
    with pytest.raises(dev_stack.WorktreeError):
        dev_stack.parse_compose_command("pnpm run test:e2e")


def test_the_e2e_runner_targets_the_worktrees_container(tmp_path):
    main = tmp_path / "repo"
    (main / "frontend").mkdir(parents=True)
    (main / "frontend" / "package.json").write_text("{}", encoding="utf-8")
    tree = main / ".claude" / "worktrees" / "f-12"
    e2e = dev_stack.parse_compose_command("docker compose --profile e2e run --rm web_e2e npx playwright test")

    cmd = dev_stack.e2e_commands(compose(main), "web_frontend", e2e, main, tree, "f-12", ["e2e/one.spec.ts"])

    assert cmd[:3] == ["docker", "run", "--rm"]
    assert "E2E_BASE_URL=http://shop-wt-f-12:3000/shop/" in cmd
    assert f"{tree / 'frontend'}:/app" in cmd and "shop-wt-f-12-node_modules:/app/node_modules" in cmd
    assert cmd[-5:] == ["browser-runner:1.0", "npx", "playwright", "test", "e2e/one.spec.ts"]


def test_an_e2e_command_run_in_the_frontend_service_runs_in_the_worktrees_container(tmp_path):
    e2e = dev_stack.parse_compose_command("docker compose -f c.yml exec -T web_frontend pnpm run test:e2e")
    cmd = dev_stack.e2e_commands(compose(tmp_path), "web_frontend", e2e, tmp_path, tmp_path / "wt", "s", ["--grep", "x"])
    assert cmd == ["docker", "exec", "shop-wt-s", "pnpm", "run", "test:e2e", "--grep", "x"]


def test_removal_falls_back_to_the_long_path_prefix_on_windows(tmp_path, monkeypatch):
    monkeypatch.setattr(dev_stack.os, "name", "nt")
    cmds = dev_stack.remove_tree_commands(tmp_path, tmp_path / "wt")
    assert cmds[0][3:5] == ["worktree", "remove"] and cmds[1][:4] == ["cmd", "/c", "rd", "/s"]
    assert cmds[1][-1].startswith("\\\\?\\") and cmds[-1][-1] == "prune"


# --- the CLI under --dry-run ------------------------------------------------------------------------

def test_up_dry_run_adds_a_worktree_and_never_switches_the_main_checkout(project, capsys):
    main, calls = project
    assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--dry-run"]) == 0
    out = capsys.readouterr().out

    tree = main / ".claude" / "worktrees" / "f-12"
    assert f"would run git -C {dev_stack.shlex.quote(str(main))} worktree add {dev_stack.shlex.quote(str(tree))} feature/F-12" in out
    assert "copy      frontend/.env" in out and "copy      backend/.env" in out
    assert "missing   frontend/.env.local" in out
    assert "would run docker run -d --name shop-wt-f-12" in out and "3102:3000" in out
    assert "would warm http://127.0.0.1:3102/shop/" in out
    assert not tree.exists()
    commands = calls + [line.split()[2:] for line in out.splitlines() if line.startswith("would run ")]
    assert not any(c[:1] == ["git"] and {"checkout", "switch"} & set(c) for c in commands)


def test_up_dry_run_can_create_the_branch_from_a_ref(project, capsys):
    main, _ = project
    dev_stack.main(["worktree", "up", "feature/new", "--from", "origin/main", "--repo", str(main), "--dry-run"])
    assert "worktree add -b feature/new" in capsys.readouterr().out


def test_e2e_and_exec_and_down_dry_runs(project, capsys):
    main, _ = project
    assert dev_stack.main(["worktree", "e2e", "f-12", "--repo", str(main), "--dry-run", "--", "--grep", "BR-1"]) == 0
    assert dev_stack.main(["worktree", "exec", "f-12", "--repo", str(main), "--dry-run", "--", "pnpm", "run", "lint"]) == 0
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--dry-run", "--keep-worktree"]) == 0
    out = capsys.readouterr().out
    assert "E2E_BASE_URL=http://shop-wt-f-12:3000/shop/" in out and out.count("--grep BR-1") == 1
    assert "would run docker exec shop-wt-f-12 pnpm run lint" in out
    assert "would run docker rm -f shop-wt-f-12" in out
    assert "would run docker volume rm shop-wt-f-12-node_modules" in out


def test_a_second_dashdash_reaches_the_runner(project, capsys):
    main, _ = project
    assert dev_stack.main(["worktree", "e2e", "f-12", "--repo", str(main), "--dry-run", "--", "--", "e2e/a.spec.ts"]) == 0
    out = capsys.readouterr().out
    assert out.strip().endswith("playwright test -- e2e/a.spec.ts"), out


def test_a_worktree_command_that_cannot_run_says_why(project, capsys):
    main, _ = project
    assert dev_stack.main(["worktree", "exec", "Bad/Slug", "--repo", str(main), "--", "ls"]) == 2
    assert dev_stack.main(["worktree", "exec", "ok", "--repo", str(main)]) == 2
    out = capsys.readouterr().out
    assert out.count("cannot run:") == 2


def test_the_worktree_action_is_offered():
    proc = subprocess.run([sys.executable, str(PACKAGE / "modernize" / "scripts" / "dev_stack.py"), "worktree", "--help"],
                          capture_output=True, text=True, encoding="utf-8")
    assert proc.returncode == 0 and all(a in proc.stdout for a in ("up", "exec", "e2e", "down"))
