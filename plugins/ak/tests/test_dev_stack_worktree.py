"""`dev_stack.py worktree`: another branch in a worktree of its own, without running docker.

The compose shape is what `docker compose config --format json` prints for a project whose
frontend bind-mounts its folder and whose end-to-end runner is a service of its own in a browser
image, behind a profile, reaching the frontend by its service name.
"""
from __future__ import annotations

import json
import shutil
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
| `BACKEND_SERVICE` | `web_backend` | |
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
        if cmd[:3] == ["docker", "volume", "rm"]:
            return subprocess.CompletedProcess(cmd, 0, "", "")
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
    assert parsed == {"files": [".docker/c.yml"], "profiles": ["e2e"], "sub": "run",
                      "options": ["--rm", "--no-deps", "-T", "-e", "X=1"], "service": "web_e2e",
                      "command": ["npx", "playwright", "test"]}
    with pytest.raises(dev_stack.WorktreeError):
        dev_stack.parse_compose_command("pnpm run test:e2e")


def test_a_compose_line_that_does_not_parse_names_the_row_it_came_from():
    with pytest.raises(dev_stack.WorktreeError, match="LINT_CMD does not start with"):
        dev_stack.parse_compose_command("pnpm run lint", "LINT_CMD")
    with pytest.raises(dev_stack.WorktreeError, match="TEST_CMD names no service"):
        dev_stack.parse_compose_command("docker compose exec -T", "TEST_CMD")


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


# --- the worktree's own backend (--backend) -----------------------------------------------------------

def compose_be(main: Path) -> dict:
    data = compose(main)
    data["services"]["web_backend"].update({
        "command": ["python", "manage.py", "runserver", "0.0.0.0:8000"],
        "working_dir": "/app",
        "environment": {"DB_NAME": "shop", "POSTGRES_PASSWORD": "pw", "CORS_ALLOWED_ORIGINS": "http://localhost:3000"},
        "volumes": [{"type": "bind", "source": str(main / "backend"), "target": "/app"}],
    })
    return data


OVERRIDE = {"services": {"db": {"environment": {"POSTGRES_USER": "postgres", "POSTGRES_PASSWORD": "pw",
                                                 "POSTGRES_DB": "shop"}},
                         "web_backend": {"environment": {"POSTGRES_HOST": "db", "DB_NAME": "shop"}}}}
IGNORED = ("backend/shop/migrations/0001_initial.py" + chr(0) + "backend/shop/migrations/__init__.py" + chr(0)
           + "backend/shop/views.py" + chr(0))


@pytest.fixture
def project_be(tmp_path, monkeypatch):
    """`project` with a bind-mounted Django backend, a local database override, ignored migration
    files and per-environment migrations. `state` steers the fake docker: `lenient` makes every
    docker command succeed (for runs that are not dry), `db_running` and `exists` describe the main
    stack's database, `fail` maps a command's text to (code, stderr)."""
    main = tmp_path / "repo"
    (main / "docs").mkdir(parents=True)
    config_md = CONFIG_MD + "| `MIGRATIONS_POLICY` | `per-environment` | |\n"
    (main / "docs" / "PROJECT_CONFIG.md").write_text(config_md, encoding="utf-8", newline="\n")
    (main / ".docker").mkdir()
    (main / ".docker" / "docker-compose.yml").write_text("services: {}\n", encoding="utf-8")
    (main / ".docker" / "docker-compose.override.yml").write_text(json.dumps(OVERRIDE), encoding="utf-8")
    (main / "frontend").mkdir()
    (main / "frontend" / "package.json").write_text("{}\n", encoding="utf-8")
    (main / "frontend" / ".env").write_text("VITE_X=1\n", encoding="utf-8")
    (main / "backend" / "shop" / "migrations").mkdir(parents=True)
    (main / "backend" / "manage.py").write_text("", encoding="utf-8")
    (main / "backend" / ".env").write_text("DB_NAME=x\n", encoding="utf-8")
    (main / "backend" / "shop" / "migrations" / "0001_initial.py").write_text("# generated\n", encoding="utf-8")
    (main / "backend" / "shop" / "migrations" / "__init__.py").write_text("", encoding="utf-8")
    calls: list[list[str]] = []
    state = {"lenient": False, "db_running": True, "exists": False, "fail": {}}

    def fake_run(cmd, cwd, check=False, timeout=None):
        calls.append(list(cmd))
        text = " ".join(cmd)
        done = lambda code=0, out="", err="": subprocess.CompletedProcess(cmd, code, out, err)  # noqa: E731
        for needle, (code, err) in state["fail"].items():
            if needle in text:
                return done(code, "", err)
        if cmd[:3] == ["git", "rev-parse", "--path-format=absolute"]:
            return done(0, str(main / ".git") + "\n")
        if cmd[:3] == ["docker", "volume", "rm"]:
            return done()
        if cmd[:3] == ["git", "-C", str(main)] and "ls-files" in cmd:
            return done(0, IGNORED)
        if cmd[:3] == ["git", "-C", str(main)] and "worktree" in cmd and "add" in cmd and state["lenient"]:
            Path(cmd[-1]).mkdir(parents=True, exist_ok=True)
            return done()
        if cmd[:2] == ["docker", "compose"] and cmd[-3:] == ["ps", "-q", "db"]:
            return done(0, "dbid\n" if state["db_running"] else "")
        if cmd[:2] == ["docker", "inspect"]:
            return done(0, "running\n") if cmd[-1] == "dbid" else done(1)
        if cmd[:3] == ["docker", "exec", "dbid"] and "psql" in cmd:
            return done(0, "1\n" if state["exists"] else "")
        if cmd[:3] == ["docker", "exec", "dbid"] and "dropdb" in cmd:
            state["exists"] = False
            return done()
        if cmd[0] == "docker" and cmd[1] not in ("inspect", "port") and state["lenient"]:
            return done()
        return done(1)

    monkeypatch.setattr(dev_stack, "run", fake_run)
    monkeypatch.setattr(dev_stack, "compose_config", lambda repo, files, profiles=None: compose_be(main))
    monkeypatch.setattr(dev_stack, "port_is_free", lambda port: port >= 3102)
    return main, calls, state


def would_run(out: str) -> list[str]:
    return [line[len("would run "):] for line in out.splitlines() if line.startswith("would run ")]


def test_the_backend_container_name_cannot_be_any_frontends(tmp_path):
    names = dev_stack.names_for(compose(tmp_path), "x")
    assert names["backend"] == "shop-wtbe-x" and names["container"] == "shop-wt-x"
    assert dev_stack.names_for(compose(tmp_path), "x-backend")["container"] != names["backend"]
    assert not dev_stack.names_for(compose(tmp_path), "be-x")["container"].startswith("shop-wtbe-")


def test_the_backend_container_repeats_the_service_with_the_worktree_mounted_and_no_fixed_address(tmp_path):
    main, tree = tmp_path / "repo", tmp_path / "repo" / ".claude" / "worktrees" / "f-12"
    data = compose_be(main)
    data["services"]["web_backend"]["networks"]["shared_net"] = None
    env = {"DB_NAME": "shop_wt_f_12", "POSTGRES_PASSWORD": "pw"}

    create, connect, start = dev_stack.backend_commands(data, "web_backend", main, tree, "f-12", 3102, env, 3103)

    assert create[:5] == ["docker", "create", "--name", "shop-wtbe-f-12", "--label"]
    assert "ak.worktree=f-12" in create and "ak.worktree.frontend-port=3103" in create
    assert create[create.index("-p") + 1] == "3102:8000"
    assert f"{tree / 'backend'}:/app" in create and str(main / "backend") + ":" not in " ".join(create)
    assert create[create.index("-w") + 1] == "/app"
    assert "DB_NAME=shop_wt_f_12" in create
    assert create[-5:] == ["shop-web_backend", "python", "manage.py", "runserver", "0.0.0.0:8000"]
    assert not any(a.startswith("--ip") for a in create)
    assert connect == ["docker", "network", "connect", "shared_net", "shop-wtbe-f-12"]
    assert start == ["docker", "start", "shop-wtbe-f-12"]


def test_a_backend_service_that_mounts_no_folder_of_the_checkout_gets_no_worktree_backend(project, capsys):
    main, _ = project
    assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--dry-run", "--backend"]) == 2
    out = capsys.readouterr().out
    assert "mounts no folder of the checkout" in out and not would_run(out)


def test_the_frontends_api_address_is_pointed_at_the_worktree_backend(tmp_path):
    hosts = dev_stack.host_names(compose(tmp_path), "web_backend")
    rewrite = dev_stack.url_rewriter(hosts, "shop-wtbe-f-12", "8001", 3102)
    assert rewrite("http://web_backend:8000") == "http://shop-wtbe-f-12:8000"
    assert rewrite("http://localhost:8001/api") == "http://localhost:3102/api"
    assert rewrite("http://127.0.0.1:8001") == "http://127.0.0.1:3102"
    assert rewrite("http://web_backend_x:8000") == "http://web_backend_x:8000"
    assert rewrite("http://localhost:80010") == "http://localhost:80010"


def test_a_container_name_and_an_alias_are_names_of_the_backend(tmp_path):
    data = compose(tmp_path)
    data["services"]["web_backend"]["container_name"] = "shop_api"
    data["services"]["web_backend"]["networks"] = {"shop_net": {"aliases": ["api.internal"]}}
    assert dev_stack.host_names(data, "web_backend") == {"web_backend", "shop_api", "api.internal"}


def test_env_rows_expand_their_placeholders_and_refuse_unknown_ones():
    fields = {"main": "http://localhost:3000", "frontend_port": "3103"}
    assert dev_stack.expand_template("{main},http://localhost:{frontend_port}", fields, "ROW") \
        == "http://localhost:3000,http://localhost:3103"
    with pytest.raises(dev_stack.WorktreeError) as exc:
        dev_stack.expand_template("{nope}", fields, "ROW")
    assert "{nope}" in str(exc.value) and "{backend_port}" in str(exc.value)


def test_an_env_row_that_is_not_name_equals_value_is_refused():
    with pytest.raises(dev_stack.WorktreeError):
        dev_stack.env_assignments("A=1; =2", "ROW")
    assert dev_stack.env_assignments("A=x,y; B=z", "ROW") == [("A", "x,y"), ("B", "z")]
    assert dev_stack.env_assignments(None, "ROW") == []


def test_the_main_value_of_a_variable_comes_from_compose_then_the_env_file():
    service = {"environment": {"A": "from-compose"}}
    assert dev_stack.main_env_value(service, "A", {"A": "from-file"}) == "from-compose"
    assert dev_stack.main_env_value(service, "B", {"B": "from-file"}) == "from-file"
    assert dev_stack.main_env_value(service, "C", {}) == ""


def test_the_database_copy_is_named_for_the_worktree_and_fits_postgres():
    assert dev_stack.worktree_database("shop", "f-12") == "shop_wt_f_12"
    name = dev_stack.worktree_database("d" * 60, "f-12")
    assert len(name) == 63 and name.endswith("_wt_f_12") and name.startswith("ddd")


def test_the_copy_is_dump_and_restore_and_a_drop_takes_only_a_copy():
    cmds = dev_stack.copy_database_commands("dbid", "postgres", "shop", "shop_wt_f_12", "f-12")
    assert [c[3] for c in cmds] == ["createdb", "pg_dump", "pg_restore", "rm"]
    assert cmds[0][-3:] == ["-T", "template0", "shop_wt_f_12"]
    assert cmds[1][6:] == ["-Fc", "-f", "/tmp/ak-wt-f-12.dump", "shop"]
    assert "--exit-on-error" in cmds[2] and cmds[2][-2:] == ["shop_wt_f_12", "/tmp/ak-wt-f-12.dump"]
    assert dev_stack.drop_database_command("dbid", "postgres", "shop_wt_f_12")[3:] == [
        "dropdb", "-U", "postgres", "--if-exists", "shop_wt_f_12"]
    # The test database of a copy is a copy's name with `test_` before it.
    assert dev_stack.drop_database_command("dbid", "postgres", "test_shop_wt_f_12")[-1] == "test_shop_wt_f_12"
    for not_a_copy in ("shop", "shop_wt_x; drop", "wt", "test_shop"):
        with pytest.raises(dev_stack.WorktreeError):
            dev_stack.drop_database_command("dbid", "postgres", not_a_copy)


def test_the_override_names_the_database_and_its_variable(project_be):
    main, _, _ = project_be
    compose_file = main / ".docker" / "docker-compose.yml"
    override = compose_file.parent / "docker-compose.override.yml"
    found = dev_stack.override_database(compose_file, "web_backend")
    assert (found["name_env"], found["database"], found["user"]) == ("DB_NAME", "shop", "postgres")

    override.write_text(json.dumps({"services": {"db": {"environment": {"POSTGRES_DB": "shop"}},
                                                 "web_backend": {"environment": {"A": "shop", "B": "shop"}}}}),
                        encoding="utf-8")
    with pytest.raises(dev_stack.WorktreeError) as exc:
        dev_stack.override_database(compose_file, "web_backend")
    assert "--db shared" in str(exc.value) and "A, B" in str(exc.value)

    override.write_text("services:\n  db: {}\n", encoding="utf-8")
    with pytest.raises(dev_stack.WorktreeError) as exc:
        dev_stack.override_database(compose_file, "web_backend")
    assert "--db shared" in str(exc.value)

    override.unlink()
    assert dev_stack.override_database(compose_file, "web_backend") is None


def test_ignored_migrations_are_the_migration_files_git_ignores(project_be):
    main, _, _ = project_be
    assert dev_stack.ignored_migrations(main, "backend") == [
        "backend/shop/migrations/0001_initial.py", "backend/shop/migrations/__init__.py"]


def test_up_backend_dry_run_prints_every_command_in_order(project_be, capsys):
    main, calls, _ = project_be
    assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--dry-run", "--backend"]) == 0
    out = capsys.readouterr().out
    run_lines = would_run(out)

    assert "copy      backend/shop/migrations/0001_initial.py" in out
    assert "copy      backend/shop/migrations/__init__.py" in out and "views.py" not in out
    assert "migrations 2 copied from the main checkout, 0 present" in out
    database = [line for line in run_lines if "<db container>" in line and "dropdb" not in line]
    assert [line.split("<db container> ")[1].split()[0] for line in database] == ["createdb", "pg_dump", "pg_restore", "rm"]
    assert any("-T template0 shop_wt_f_12" in line for line in database)
    assert any(line.endswith("/tmp/ak-wt-f-12.dump") and "rm -f" in line for line in database)
    assert "dbid" not in out
    create = next(i for i, line in enumerate(run_lines) if line.startswith("docker create --name shop-wtbe-f-12"))
    assert "DB_NAME=shop_wt_f_12" in run_lines[create] and "POSTGRES_PASSWORD=***" in run_lines[create]
    assert "=pw" not in out
    assert run_lines[create + 1] == "docker start shop-wtbe-f-12"
    make = next(i for i, line in enumerate(out.splitlines()) if "docker exec shop-wtbe-f-12 python manage.py makemigrations" in line)
    migrate = next(i for i, line in enumerate(out.splitlines()) if "docker exec shop-wtbe-f-12 python manage.py migrate" in line)
    assert make < migrate
    run_frontend = next(i for i, line in enumerate(run_lines) if line.startswith("docker run -d --name shop-wt-f-12"))
    assert run_frontend > create + 1
    assert "-e VITE_API_URL=http://shop-wtbe-f-12:8000" in run_lines[run_frontend]
    assert "--label ak.worktree.backend=shop-wtbe-f-12:3102" in run_lines[run_frontend]
    assert "3103:3000" in run_lines[run_frontend] and "3102:8000" in run_lines[create]
    commands = [" ".join(c) for c in calls] + run_lines
    assert not any(c.startswith("docker compose") and any(w in c.split() for w in ("up", "down", "restart", "stop"))
                   for c in commands)
    assert not any("dropdb" in c for c in commands)


def test_up_backend_with_an_external_database_stops_before_anything_is_created(project_be, capsys):
    main, _, _ = project_be
    (main / ".docker" / "docker-compose.override.yml").unlink()
    assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--dry-run", "--backend"]) == 2
    out = capsys.readouterr().out
    assert "--db shared" in out and not would_run(out) and "copy      " not in out


def test_up_backend_with_a_shared_database_copies_and_migrates_nothing(project_be, capsys):
    main, _, _ = project_be
    assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--dry-run",
                           "--backend", "--db", "shared"]) == 0
    out = capsys.readouterr().out
    assert "createdb" not in out and "docker exec" not in out and "dropdb" not in out
    assert "database  shared with the main stack" in out
    assert "migrations 2 copied from the main checkout" in out  # the files match that database too
    assert "-e DB_NAME=shop " in out and "shop_wt_" not in out  # the main database, by name
    assert "docker create --name shop-wtbe-f-12" in out


def test_up_backend_stops_when_the_frontend_cannot_be_pointed_at_it(project_be, monkeypatch, capsys):
    main, _, _ = project_be
    data = compose_be(main)
    data["services"]["web_frontend"]["environment"] = {"CHOKIDAR_USEPOLLING": "true"}
    monkeypatch.setattr(dev_stack, "compose_config", lambda repo, files, profiles=None: data)
    assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--dry-run", "--backend"]) == 2
    out = capsys.readouterr().out
    assert "WORKTREE_FRONTEND_ENV" in out and not would_run(out)


def test_up_backend_takes_the_frontend_address_from_the_config_row(project_be, monkeypatch, capsys):
    main, _, _ = project_be
    data = compose_be(main)
    data["services"]["web_frontend"]["environment"] = {"CHOKIDAR_USEPOLLING": "true"}
    monkeypatch.setattr(dev_stack, "compose_config", lambda repo, files, profiles=None: data)
    cfg = main / "docs" / "PROJECT_CONFIG.md"
    cfg.write_text(cfg.read_text(encoding="utf-8")
                   + "| `WORKTREE_FRONTEND_ENV` | `VITE_API_URL=http://localhost:{backend_port}/api` | |\n"
                   + "| `WORKTREE_BACKEND_ENV` | `CORS_ALLOWED_ORIGINS={main},http://localhost:{frontend_port}` | |\n",
                   encoding="utf-8", newline="\n")
    assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--dry-run", "--backend"]) == 0
    out = capsys.readouterr().out
    assert "-e VITE_API_URL=http://localhost:3102/api" in out
    assert "-e CORS_ALLOWED_ORIGINS=http://localhost:3000,http://localhost:3103" in out
    assert "note      WORKTREE_BACKEND_ENV is not filled" not in out


def test_an_unknown_placeholder_in_an_env_row_stops_before_anything_is_created(project_be, capsys):
    main, _, _ = project_be
    cfg = main / "docs" / "PROJECT_CONFIG.md"
    cfg.write_text(cfg.read_text(encoding="utf-8") + "| `WORKTREE_BACKEND_ENV` | `A={nope}` | |\n",
                   encoding="utf-8", newline="\n")
    assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--dry-run", "--backend"]) == 2
    out = capsys.readouterr().out
    assert "{nope}" in out and not would_run(out)


def test_backend_options_without_backend_are_refused(project, capsys):
    main, _ = project
    for extra in (["--db", "shared"], ["--fresh-db"], ["--health-path", "ping/"], ["--backend-timeout", "5"]):
        assert dev_stack.main(["worktree", "up", "feature/x", "--repo", str(main), "--dry-run"] + extra) == 2
    out = capsys.readouterr().out
    assert out.count("go with --backend") == 4 and not would_run(out)


def test_up_without_backend_runs_no_backend_and_no_database_command(project_be, capsys):
    main, _, _ = project_be
    assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "wtbe" not in out and "createdb" not in out and "pg_dump" not in out
    assert "ak.worktree.backend" not in out and "VITE_API_URL=http://web_backend:8000" in out


def test_a_backend_left_by_an_earlier_run_is_reported_not_removed(project_be, monkeypatch, capsys):
    main, _, _ = project_be
    real = dev_stack.container_state
    monkeypatch.setattr(dev_stack, "container_state",
                        lambda c, cwd: "running" if c == "shop-wtbe-f-12" else real(c, cwd))
    assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "backend   shop-wtbe-f-12 (from an earlier --backend; worktree down removes it)" in out
    assert not any("shop-wtbe-f-12" in line for line in would_run(out))


def test_a_database_copy_that_fails_is_dropped_and_up_stops(project_be, capsys):
    main, calls, state = project_be
    state["lenient"] = True
    state["fail"] = {"pg_restore": (1, "restore boom")}
    assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--backend"]) == 2
    out = capsys.readouterr().out
    assert "restore boom" in out and "the partial copy shop_wt_f_12 was dropped" in out
    joined = [" ".join(c) for c in calls]
    assert any("dropdb -U postgres --if-exists shop_wt_f_12" in c for c in joined)
    assert any(c.endswith("rm -f /tmp/ak-wt-f-12.dump") for c in joined)
    assert not any(c.startswith("docker create") or c.startswith("docker run") for c in joined)


def test_failed_migrations_stop_before_the_frontend_is_started(project_be, capsys):
    main, calls, state = project_be
    state["lenient"] = True
    state["fail"] = {"manage.py migrate": (1, "migrate boom")}
    assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--backend"]) == 1
    out = capsys.readouterr().out
    joined = [" ".join(c) for c in calls]
    assert "FAILED    migrations in shop-wtbe-f-12" in out and "worktree down f-12 removes what was started" in out
    assert any(c.startswith("docker create --name shop-wtbe-f-12") for c in joined)
    assert not any(c.startswith("docker run") for c in joined)
    tree = main / ".claude" / "worktrees" / "f-12"
    assert (tree / "backend" / "shop" / "migrations" / "0001_initial.py").is_file()


def test_exec_reaches_the_backend_by_flag_or_by_its_service_name(project, capsys):
    main, _ = project
    base = ["worktree", "exec", "f-12", "--repo", str(main), "--dry-run"]
    assert dev_stack.main(base + ["--backend", "--", "python", "manage.py", "test"]) == 0
    assert dev_stack.main(base + ["--service", "web_backend", "--", "python", "manage.py", "test"]) == 0
    assert dev_stack.main(base + ["--service", "web_frontend", "--", "pnpm", "run", "lint"]) == 0
    assert dev_stack.main(base + ["--", "pnpm", "run", "lint"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "would run docker exec shop-wtbe-f-12 python manage.py test",
        "would run docker exec shop-wtbe-f-12 python manage.py test",
        "would run docker exec shop-wt-f-12 pnpm run lint",
        "would run docker exec shop-wt-f-12 pnpm run lint"]


def test_exec_passes_env_workdir_and_user_to_docker_exec(project, capsys):
    main, _ = project
    assert dev_stack.main(["worktree", "exec", "f-12", "--repo", str(main), "--dry-run", "--backend",
                           "-e", "A=1", "-e", "TOKEN=s3", "-w", "/app", "-u", "1000", "--", "ls"]) == 0
    assert capsys.readouterr().out.strip() == "would run docker exec -e A=1 -e TOKEN=*** -w /app -u 1000 shop-wtbe-f-12 ls"


def test_exec_names_the_services_a_worktree_has_when_given_another(project, capsys):
    main, _ = project
    assert dev_stack.main(["worktree", "exec", "f-12", "--repo", str(main), "--dry-run",
                           "--service", "web_e2e", "--", "ls"]) == 2
    out = capsys.readouterr().out
    assert "web_frontend" in out and "web_backend" in out and "worktree up --backend" in out


def test_exec_refuses_an_env_that_is_not_name_equals_value(project, capsys):
    main, _ = project
    assert dev_stack.main(["worktree", "exec", "f-12", "--repo", str(main), "--dry-run", "-e", "NOVALUE", "--", "ls"]) == 2
    assert "write NAME=VALUE" in capsys.readouterr().out


def test_exec_in_a_backend_that_is_not_running_says_how_to_start_it(project, capsys):
    main, _ = project
    assert dev_stack.main(["worktree", "exec", "f-12", "--repo", str(main), "--backend", "--", "ls"]) == 2
    assert "worktree up <branch> --name f-12 --backend" in capsys.readouterr().out


def test_e2e_points_the_runner_at_the_worktree_backend_when_it_has_one(tmp_path):
    main = tmp_path / "repo"
    (main / "frontend").mkdir(parents=True)
    (main / "frontend" / "package.json").write_text("{}", encoding="utf-8")
    data = compose_be(main)
    data["services"]["web_e2e"]["environment"]["API_URL"] = "http://web_backend:8000/api"
    e2e = dev_stack.parse_compose_command("docker compose --profile e2e run --rm web_e2e npx playwright test")
    own = {"hosts": {"web_backend"}, "container": "shop-wtbe-f-12", "published": "8001", "port": 3102}

    with_backend = dev_stack.e2e_commands(data, "web_frontend", e2e, main, main / "wt", "f-12", [], own)
    without = dev_stack.e2e_commands(data, "web_frontend", e2e, main, main / "wt", "f-12", [])

    assert "API_URL=http://shop-wtbe-f-12:8000/api" in with_backend
    assert "E2E_BASE_URL=http://shop-wt-f-12:3000/shop/" in with_backend
    assert "API_URL=http://web_backend:8000/api" in without


def test_the_e2e_command_finds_a_running_worktree_backend(project, monkeypatch, capsys):
    main, _ = project
    data = compose_be(main)
    data["services"]["web_e2e"]["environment"]["API_URL"] = "http://localhost:8001/api"
    monkeypatch.setattr(dev_stack, "compose_config", lambda repo, files, profiles=None: data)
    monkeypatch.setattr(dev_stack, "container_state", lambda c, cwd: "running" if c == "shop-wtbe-f-12" else "absent")
    monkeypatch.setattr(dev_stack, "published_host_port", lambda c, target, cwd: 3102)
    assert dev_stack.main(["worktree", "e2e", "f-12", "--repo", str(main), "--dry-run"]) == 0
    assert "API_URL=http://localhost:3102/api" in capsys.readouterr().out


def test_down_removes_both_containers_and_drops_only_the_worktrees_copy(project_be, capsys):
    main, _, _ = project_be
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--dry-run", "--keep-worktree"]) == 0
    out = capsys.readouterr().out
    run_lines = would_run(out)
    assert "docker rm -f shop-wt-f-12" in run_lines and "docker rm -f shop-wtbe-f-12" in run_lines
    assert "docker exec <db container> dropdb -U postgres --if-exists shop_wt_f_12" in run_lines
    assert not any(line.endswith(" shop") for line in run_lines)
    assert "kept      the main stack's containers and database (never touched)" in out


def test_down_keep_database_leaves_the_copy_and_says_so(project_be, capsys):
    main, _, _ = project_be
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--dry-run", "--keep-worktree",
                           "--keep-database"]) == 0
    out = capsys.readouterr().out
    assert "dropdb" not in out and "kept      the database copy (--keep-database)" in out


def test_down_says_what_it_removed_and_drops_the_copy_it_made(project_be, capsys):
    main, calls, state = project_be
    state["lenient"], state["exists"] = True, True
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--keep-worktree"]) == 0
    out = capsys.readouterr().out
    assert "removed   database shop_wt_f_12 (the worktree's copy; shop is untouched)" in out
    assert "absent    shop-wt-f-12" in out and "absent    shop-wtbe-f-12" in out
    drops = [c for c in calls if "dropdb" in c]
    assert drops == [["docker", "exec", "dbid", "dropdb", "-U", "postgres", "--if-exists", "shop_wt_f_12"]]


def test_down_reports_a_copy_that_is_already_gone(project_be, capsys):
    main, calls, state = project_be
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--keep-worktree"]) == 0
    assert "absent    database shop_wt_f_12" in capsys.readouterr().out
    assert not any("dropdb" in c for c in calls)


def test_down_leaves_the_copy_and_exits_1_when_the_database_service_is_not_running(project_be, capsys):
    main, calls, state = project_be
    state["db_running"] = False
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--keep-worktree"]) == 1
    out = capsys.readouterr().out
    assert "left      database shop_wt_f_12" in out and "worktree down f-12 --keep-worktree again" in out
    assert not any("dropdb" in c for c in calls)


def test_down_without_a_local_database_has_no_copy_to_drop(project, capsys):
    main, calls = project
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--keep-worktree"]) == 0
    assert "database  none to drop" in capsys.readouterr().out
    assert not any("dropdb" in " ".join(c) for c in calls)


def test_dry_run_masks_secret_values():
    shown = dev_stack._show(["docker", "run", "-e", "DB_PASSWORD=x", "-e", "A=b", "-e", "API_TOKEN=t", "img", "DB_PASSWORD=y"])
    assert shown == "docker run -e DB_PASSWORD=*** -e A=b -e API_TOKEN=*** img DB_PASSWORD=y"


# --- named volumes (found on the first run against a real stack) -----------------------------------------

def compose_vol(main: Path) -> dict:
    """`compose_be` plus named volumes: the backend's `export_files` (no explicit name), and for the frontend
    and the runner a shared `cache` (no name), `dataset` (explicit name) and `ext` (external)."""
    data = compose_be(main)

    def named(key: str, target: str) -> dict:
        return {"type": "volume", "source": key, "target": target}
    data["services"]["web_backend"]["volumes"].append(named("export_files", "/home/app/web/exports"))
    data["services"]["web_frontend"]["volumes"] += [named("cache", "/cache"), named("dataset", "/data"),
                                                    named("ext", "/ext")]
    data["services"]["web_e2e"]["volumes"].append(named("cache", "/cache"))
    data["volumes"] = {"export_files": {}, "cache": {}, "dataset": {"name": "team-dataset"},
                       "ext": {"name": "ext-vol", "external": True}}
    return data


OWN = "shop-wtbe-f-12_export_files"


def with_volumes(monkeypatch, main: Path, data: dict | None = None) -> None:
    monkeypatch.setattr(dev_stack, "compose_config", lambda repo, files, profiles=None: data or compose_vol(main))


def test_a_volume_is_named_as_compose_names_it_never_by_its_key():
    data = {"name": "shop", "volumes": {"plain": {}, "none": None, "named": {"name": "team-data"},
                                        "ext": {"external": True}, "ext_named": {"name": "x", "external": True}}}

    assert dev_stack.volume_name(data, "plain") == "shop_plain"
    assert dev_stack.volume_name(data, "none") == "shop_none"
    assert dev_stack.volume_name(data, "named") == "team-data"
    assert dev_stack.volume_name(data, "ext") == "ext"
    assert dev_stack.volume_name(data, "ext_named") == "x"


def test_a_volume_key_the_config_does_not_declare_stops_with_the_key_and_what_to_check():
    for data in ({"name": "shop", "volumes": {}}, {"name": "shop"}):
        with pytest.raises(dev_stack.WorktreeError) as exc:
            dev_stack.volume_name(data, "orphan", "web_backend")
        text = str(exc.value)
        assert "'orphan'" in text and "web_backend" in text and "top-level `volumes`" in text
        assert "docker compose config" in text


def test_the_frontend_shares_other_named_volumes_by_resolved_name_and_owns_node_modules(tmp_path):
    main = tmp_path / "repo"
    (main / "frontend").mkdir(parents=True)
    (main / "frontend" / "package.json").write_text("{}", encoding="utf-8")

    run = dev_stack.frontend_commands(compose_vol(main), "web_frontend", main, main / "wt", "f-12", 3105, "pnpm")[0]

    assert "shop_cache:/cache" in run and "team-dataset:/data" in run and "ext-vol:/ext" in run
    assert not any(a in run for a in ("cache:/cache", "dataset:/data", "ext:/ext"))  # no bare key
    assert "shop-wt-f-12-node_modules:/app/node_modules" in run


def test_a_frontend_volume_the_config_cannot_name_stops_before_docker_makes_one(tmp_path):
    main = tmp_path / "repo"
    (main / "frontend").mkdir(parents=True)
    (main / "frontend" / "package.json").write_text("{}", encoding="utf-8")
    data = compose_vol(main)
    del data["volumes"]["cache"]

    with pytest.raises(dev_stack.WorktreeError, match="'cache'"):
        dev_stack.frontend_commands(data, "web_frontend", main, main / "wt", "f-12", 3105, "pnpm")


def test_the_e2e_runner_shares_a_named_volume_by_resolved_name(tmp_path):
    main = tmp_path / "repo"
    (main / "frontend").mkdir(parents=True)
    (main / "frontend" / "package.json").write_text("{}", encoding="utf-8")
    e2e = dev_stack.parse_compose_command("docker compose --profile e2e run --rm web_e2e npx playwright test")

    cmd = dev_stack.e2e_commands(compose_vol(main), "web_frontend", e2e, main, main / "wt", "f-12", [])

    assert "shop_cache:/cache" in cmd and "cache:/cache" not in cmd
    broken = compose_vol(main)
    del broken["volumes"]["cache"]
    with pytest.raises(dev_stack.WorktreeError, match="'cache'"):
        dev_stack.e2e_commands(broken, "web_frontend", e2e, main, main / "wt", "f-12", [])


def test_the_worktree_backend_mounts_its_own_volume_never_the_main_stacks(tmp_path):
    main, tree = tmp_path / "repo", tmp_path / "repo" / ".claude" / "worktrees" / "f-12"
    data = compose_vol(main)

    create = dev_stack.backend_commands(data, "web_backend", main, tree, "f-12", 3102, {"DB_NAME": "x"}, 3103)[0]

    assert f"{OWN}:/home/app/web/exports" in create
    assert not any(a.split(":")[0] in ("export_files", "shop_export_files") for a in create if ":/" in a)
    assert dev_stack.backend_volumes(data, "web_backend", "f-12") == [("export_files", OWN)]


def test_backend_volumes_of_two_worktrees_cannot_share_a_name():
    # slug `a` with key `b-c`, and slug `a-b` with key `c`: a dash between them would name both the same.
    cfg = {"name": "shop"}
    assert dev_stack.backend_volume_name(cfg, "a", "b-c") != dev_stack.backend_volume_name(cfg, "a-b", "c")


def test_up_backend_dry_run_creates_the_backends_own_volume_before_the_container_and_says_it_is_empty(
        project_be, monkeypatch, capsys):
    main, _, _ = project_be
    with_volumes(monkeypatch, main)
    assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--dry-run", "--backend"]) == 0
    out = capsys.readouterr().out
    run_lines = would_run(out)

    create_volume = f"docker volume create --label ak.worktree=f-12 {OWN}"
    assert create_volume in run_lines
    create = next(i for i, line in enumerate(run_lines) if line.startswith("docker create --name shop-wtbe-f-12"))
    assert run_lines.index(create_volume) < create
    assert f"-v {OWN}:/home/app/web/exports" in run_lines[create]
    assert (f"volume    {OWN} starts empty: web_backend's export_files is the worktree's own; "
            "the main stack's shop_export_files is not copied or touched") in out
    assert out.count("starts empty") == 1  # one line per volume of the backend
    assert not any(" shop_export_files" in line or " export_files:" in line for line in run_lines)
    frontend = next(line for line in run_lines if line.startswith("docker run -d --name shop-wt-f-12"))
    assert "-v shop_cache:/cache" in frontend and "-v team-dataset:/data" in frontend and "-v ext-vol:/ext" in frontend


def test_up_stops_on_a_volume_key_the_config_does_not_declare(project_be, monkeypatch, capsys):
    main, _, _ = project_be
    for key, extra in (("export_files", ["--backend"]), ("cache", [])):  # the backend's, then the frontend's
        data = compose_vol(main)
        del data["volumes"][key]
        with_volumes(monkeypatch, main, data)

        assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--dry-run"] + extra) == 2

        out = capsys.readouterr().out
        assert f"cannot run: volume '{key}'" in out and not would_run(out)


def test_down_dry_run_removes_exactly_the_worktrees_volumes(project_be, monkeypatch, capsys):
    main, _, _ = project_be
    with_volumes(monkeypatch, main)
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--dry-run", "--keep-worktree"]) == 0
    out = capsys.readouterr().out

    removed = [line for line in would_run(out) if line.startswith("docker volume rm")]
    assert removed == ["docker volume rm shop-wt-f-12-node_modules", f"docker volume rm {OWN}"]
    assert "removed   shop-wt-f-12-node_modules" in out and f"removed   {OWN}" in out
    assert "shop_export_files" not in out and "team-dataset" not in out and "shop_cache" not in out


def test_down_removes_the_backends_volume_and_reports_one_that_is_gone_or_stuck(project_be, monkeypatch, capsys):
    main, calls, state = project_be
    with_volumes(monkeypatch, main)
    state["lenient"] = True
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--keep-worktree"]) == 0
    assert f"removed   {OWN}" in capsys.readouterr().out
    assert [c[3] for c in calls if c[:3] == ["docker", "volume", "rm"]] == ["shop-wt-f-12-node_modules", OWN]

    state["fail"] = {f"volume rm {OWN}": (1, "Error response from daemon: get x: no such volume")}
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--keep-worktree"]) == 0
    assert f"absent    {OWN}" in capsys.readouterr().out

    state["fail"] = {f"volume rm {OWN}": (1, "Error response from daemon: remove x: volume is in use")}
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--keep-worktree"]) == 1
    assert f"left      {OWN}: Error response from daemon: remove x: volume is in use" in capsys.readouterr().out


# --- the copy's test database, and the frontend's labelled volume (A145 gaps 31 and 32) ---------------------

TEST_COPY = "test_shop_wt_f_12"


def fake_databases(monkeypatch, calls: list, present: set[str]) -> None:
    """The main stack's database holds exactly `present`; a `dropdb` in `calls` removes a name."""
    def exists(container, user, name, cwd):
        return name in present and name not in dropped(calls)
    monkeypatch.setattr(dev_stack, "database_exists", exists)


def dropped(calls: list) -> list[str]:
    return [c[-1] for c in calls if c[:2] == ["docker", "exec"] and "dropdb" in c]


def test_down_dry_run_prints_the_drop_of_the_copy_and_of_its_test_database(project_be, capsys):
    main, _, _ = project_be
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--dry-run", "--keep-worktree"]) == 0
    run_lines = would_run(capsys.readouterr().out)
    drops = [line for line in run_lines if "dropdb" in line]
    assert drops == [f"docker exec <db container> dropdb -U postgres --if-exists {name}"
                     for name in ("shop_wt_f_12", TEST_COPY)]


def test_down_drops_the_test_database_with_the_copy_and_only_that_name(project_be, monkeypatch, capsys):
    main, calls, state = project_be
    state["lenient"] = True
    # Other databases that a pattern would catch: the main one, its test database, another worktree's pair.
    fake_databases(monkeypatch, calls, {"shop", "test_shop", "shop_wt_f_12", TEST_COPY, "shop_wt_g_1", "test_shop_wt_g_1"})
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--keep-worktree"]) == 0
    out = capsys.readouterr().out
    assert "removed   database shop_wt_f_12 (the worktree's copy; shop is untouched)" in out
    assert f"removed   database {TEST_COPY} (the test runner's database for the copy; shop is untouched)" in out
    assert dropped(calls) == ["shop_wt_f_12", TEST_COPY]


def test_down_drops_a_test_database_left_after_the_copy_is_gone(project_be, monkeypatch, capsys):
    main, calls, state = project_be
    state["lenient"] = True
    fake_databases(monkeypatch, calls, {TEST_COPY})
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--keep-worktree"]) == 0
    out = capsys.readouterr().out
    assert "absent    database shop_wt_f_12" in out and f"removed   database {TEST_COPY}" in out
    assert dropped(calls) == [TEST_COPY]


def test_down_says_absent_for_a_test_database_that_a_copy_run_never_made(project_be, monkeypatch, capsys):
    main, calls, state = project_be
    state["lenient"] = True
    fake_databases(monkeypatch, calls, {"shop_wt_f_12"})
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--keep-worktree"]) == 0
    out = capsys.readouterr().out
    assert f"absent    database {TEST_COPY}" in out and dropped(calls) == ["shop_wt_f_12"]


def test_down_after_a_shared_database_run_says_nothing_about_test_databases(project_be, monkeypatch, capsys):
    # --db shared made no copy, so neither database exists: the output holds the copy's old "absent" line only.
    main, calls, state = project_be
    state["lenient"] = True
    fake_databases(monkeypatch, calls, {"shop", "test_shop"})
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--keep-worktree"]) == 0
    out = capsys.readouterr().out
    assert "absent    database shop_wt_f_12" in out and "test_" not in out
    assert dropped(calls) == []


def test_down_leaves_a_test_database_it_cannot_drop_and_exits_1(project_be, monkeypatch, capsys):
    main, calls, state = project_be
    state["lenient"] = True
    state["fail"] = {f"dropdb -U postgres --if-exists {TEST_COPY}": (1, "dropdb: database is being accessed")}
    fake_databases(monkeypatch, calls, {"shop_wt_f_12", TEST_COPY})
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--keep-worktree"]) == 1
    out = capsys.readouterr().out
    assert "removed   database shop_wt_f_12" in out
    assert f"left      database {TEST_COPY}: dropdb: database is being accessed" in out


def test_down_never_drops_a_test_database_whose_name_postgres_would_cut(project_be, monkeypatch, capsys):
    # `test_` + a 63-character copy is 68 characters; PostgreSQL keeps the first 63, which are another name.
    main, calls, state = project_be
    state["lenient"] = True
    long_name = "d" * 60
    copy = dev_stack.worktree_database(long_name, "f-12")
    monkeypatch.setattr(dev_stack, "override_database", lambda compose, backend: {
        "user": "postgres", "database": long_name, "name_env": "DB_NAME", "override": main / "x.yml"})
    fake_databases(monkeypatch, calls, {copy})
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--keep-worktree"]) == 1
    out = capsys.readouterr().out
    assert f"removed   database {copy}" in out and "drop it by hand" in out
    assert dropped(calls) == [copy]


def test_down_keep_database_leaves_the_test_database_too(project_be, capsys):
    main, _, _ = project_be
    assert dev_stack.main(["worktree", "down", "f-12", "--repo", str(main), "--dry-run", "--keep-worktree",
                           "--keep-database"]) == 0
    assert "test_" not in capsys.readouterr().out


NM = "shop-wt-f-12-node_modules"


def test_up_dry_run_creates_the_frontends_node_modules_volume_with_the_label_before_docker_run(project, capsys):
    main, _ = project
    assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--dry-run"]) == 0
    run_lines = would_run(capsys.readouterr().out)
    create = f"docker volume create --label ak.worktree=f-12 {NM}"
    start = next(i for i, line in enumerate(run_lines) if line.startswith("docker run -d --name shop-wt-f-12"))
    assert run_lines.index(create) < start and f"-v {NM}:/app/node_modules" in run_lines[start]


def test_up_with_a_backend_creates_the_same_labelled_volume_before_the_frontend(project_be, capsys):
    main, _, _ = project_be
    assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--dry-run", "--backend"]) == 0
    run_lines = would_run(capsys.readouterr().out)
    create = f"docker volume create --label ak.worktree=f-12 {NM}"
    start = next(i for i, line in enumerate(run_lines) if line.startswith("docker run -d --name shop-wt-f-12"))
    assert run_lines.index(create) < start


def run_up(main: Path, monkeypatch, capsys) -> str:
    monkeypatch.setattr(dev_stack, "wait_container", lambda *a, **k: (True, "ok"))
    monkeypatch.setattr(dev_stack, "warm_page", lambda *a, **k: (True, "ok"))
    assert dev_stack.main(["worktree", "up", "feature/F-12", "--repo", str(main), "--name", "f-12"]) == 0
    return capsys.readouterr().out


def test_up_creates_a_missing_node_modules_volume_and_reuses_one_that_exists(project_be, monkeypatch, capsys):
    main, calls, state = project_be
    state["lenient"] = True
    state["fail"] = {f"volume inspect {NM}": (1, "no such volume")}
    out = run_up(main, monkeypatch, capsys)
    assert ["docker", "volume", "create", "--label", "ak.worktree=f-12", NM] in calls
    assert f"present   volume {NM}" not in out

    calls.clear()
    state["fail"] = {}
    shutil.rmtree(main / ".claude" / "worktrees" / "f-12")  # the fake git made the folder; start from none again
    out = run_up(main, monkeypatch, capsys)
    assert f"present   volume {NM} (reused with its data; worktree down removes it)" in out
    assert not any(c[:3] == ["docker", "volume", "create"] for c in calls)
