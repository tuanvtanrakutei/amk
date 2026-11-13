"""The development stack bootstrap brings up, without running docker.

The compose shape below is the one a project's own compose file normalises to under
`docker compose config --format json`: a backend that runs gunicorn, a frontend that runs
pnpm, one network of its own and one shared network it expects to exist.
"""
from __future__ import annotations

import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "modernize" / "scripts"))

import dev_stack  # noqa: E402

CONFIG = {
    "name": "stack",
    "services": {
        "app_frontend": {
            "build": {"context": "/repo", "dockerfile": ".docker_app/frontend/Dockerfile"},
            "command": ["sh", "-c", "pnpm install && pnpm run start"],
            "ports": [{"target": 3000, "published": "3000"}],
            "networks": {"app_net": None, "shared_net": None},
        },
        "app_backend": {
            "build": {"context": "/repo", "dockerfile": ".docker_app/api/Dockerfile"},
            "command": ["gunicorn", "app.wsgi:application"],
            "ports": [{"target": 8000, "published": "8001"}],
            "networks": {"app_net": None, "shared_net": None},
        },
    },
    "networks": {"app_net": {"name": "app_net"}, "shared_net": {"name": "shared_net", "external": True}},
}
NAMES = {"host": "DB_HOST", "port": "DB_PORT", "user": "DB_USER", "password": "DB_PASSWORD", "name": "DB_NAME"}


def test_services_are_told_apart_by_what_they_run():
    assert dev_stack.services(CONFIG) == ("app_backend", "app_frontend")
    assert dev_stack.published_port(CONFIG["services"]["app_backend"]) == "8001"


def test_the_override_adds_a_database_on_the_backends_own_network():
    data = dev_stack.override_for(CONFIG, "app_backend", NAMES, "app_db", "postgres:16-alpine")

    db = data["services"]["db"]
    backend = data["services"]["app_backend"]
    assert db["image"] == "postgres:16-alpine"
    assert db["networks"] == ["app_net"]
    assert backend["environment"]["DB_HOST"] == "db"
    assert backend["environment"]["DB_NAME"] == "app_db"
    assert backend["environment"]["DB_PASSWORD"] == db["environment"]["POSTGRES_PASSWORD"]
    assert len(db["environment"]["POSTGRES_PASSWORD"]) == 32
    assert backend["depends_on"] == {"db": {"condition": "service_healthy"}}
    assert "dev_db" in data["volumes"]


def test_each_override_gets_its_own_password():
    first = dev_stack.override_for(CONFIG, "app_backend", NAMES, "d", "postgres:16-alpine")
    second = dev_stack.override_for(CONFIG, "app_backend", NAMES, "d", "postgres:16-alpine")

    assert (first["services"]["db"]["environment"]["POSTGRES_PASSWORD"]
            != second["services"]["db"]["environment"]["POSTGRES_PASSWORD"])


def test_a_compose_file_in_a_dot_docker_folder_is_found(tmp_path):
    (tmp_path / ".docker_app").mkdir()
    (tmp_path / ".docker_app" / "docker-compose.yml").write_text("services: {}\n", encoding="utf-8")

    assert dev_stack.find_compose(tmp_path, None) == tmp_path / ".docker_app" / "docker-compose.yml"
    assert dev_stack.find_compose(tmp_path, "missing.yml") is None


def test_the_env_file_beside_manage_py_is_where_the_database_name_is_read(tmp_path):
    (tmp_path / "backend").mkdir()
    (tmp_path / "backend" / "manage.py").write_text("", encoding="utf-8")
    (tmp_path / "backend" / ".env").write_text("# comment\nDB_NAME=orders_db\n", encoding="utf-8")

    root = dev_stack.django_root(tmp_path)
    assert root == tmp_path / "backend"
    assert dev_stack.read_env(root / ".env") == {"DB_NAME": "orders_db"}


def test_every_service_command_names_the_override_when_there_is_one(tmp_path):
    compose, override = tmp_path / "docker-compose.yml", tmp_path / "docker-compose.override.yml"
    assert dev_stack.compose_command(compose, override) == [
        "docker", "compose", "-f", str(compose), "-f", str(override)]
    assert dev_stack.compose_command(compose, None) == ["docker", "compose", "-f", str(compose)]


def test_a_stopped_or_missing_database_service_is_read_as_such():
    ps = "db exited\nweb_backend running\nweb_frontend running\n"
    assert dev_stack.service_state(ps, "db") == "exited"
    assert dev_stack.service_state(ps, "web_backend") == "running"
    assert dev_stack.service_state("web_backend running\n", "db") == "absent"


PAGE = """<!doctype html><html><head>
<script type="module" src="/app/@client"></script>
<link rel="stylesheet" href="/app/index.css">
<link rel="icon" href="/app/favicon.svg">
<script src="https://cdn.example.test/x.js"></script>
</head><body><script type="module" src="/app/src/main.tsx"></script></body></html>"""


class FakeDevServer:
    """A dev server that, like Vite, only compiles a module when it is first asked for it."""

    def __init__(self, files: dict[str, tuple[int, str, str]]):
        self.files, self.requested = files, []

    def __enter__(self):
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                owner.requested.append(self.path)
                status, kind, body = owner.files.get(self.path, (404, "text/plain", ""))
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.end_headers()
                self.wfile.write(body.encode("utf-8"))

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


JS = "text/javascript"


def test_a_page_names_the_scripts_and_styles_a_browser_would_ask_for_next():
    urls = dev_stack.asset_urls(PAGE, "http://host:3000/app/")
    assert urls == ["http://host:3000/app/@client", "http://host:3000/app/index.css",
                    "http://host:3000/app/src/main.tsx"]


def test_the_imports_of_a_script_are_the_same_origin_paths_it_names():
    source = ('import App from "/app/src/App.tsx";\nimport "./index.css";\nimport { x } from "react";\n'
              'const lazy = () => import("../pages/Home.tsx");\nexport { y } from "https://cdn.example.test/y.js";\n')
    assert dev_stack.import_urls(source, "http://h:1/app/src/main.tsx") == [
        "http://h:1/app/src/App.tsx", "http://h:1/app/src/index.css", "http://h:1/app/pages/Home.tsx"]


def test_warming_walks_the_import_graph_so_the_server_compiles_every_file():
    files = {
        "/app/": (200, "text/html", PAGE),
        "/app/@client": (200, JS, ""),
        "/app/index.css": (200, "text/css", "body{}"),
        "/app/src/main.tsx": (200, JS, 'import App from "/app/src/App.tsx";'),
        "/app/src/App.tsx": (200, JS, 'import "/app/src/Deep.tsx"; import("/app/src/Lazy.tsx");'),
        "/app/src/Deep.tsx": (200, JS, 'import App from "/app/src/App.tsx";'),
        "/app/src/Lazy.tsx": (200, JS, ""),
    }
    with FakeDevServer(files) as server:
        ok, detail = dev_stack.warm_page(server.base + "/app/", 5)

    assert ok and detail == "6 files requested"
    assert sorted(set(server.requested)) == sorted(files)
    assert len(server.requested) == len(set(server.requested)), "a file is asked for once"


def test_a_module_the_server_cannot_compile_fails_the_warm_up():
    files = {
        "/app/": (200, "text/html", PAGE),
        "/app/@client": (200, JS, ""),
        "/app/index.css": (200, "text/css", ""),
        "/app/src/main.tsx": (200, JS, 'import App from "/app/src/Broken.tsx";'),
        "/app/src/Broken.tsx": (500, JS, "SyntaxError"),
    }
    with FakeDevServer(files) as server:
        ok, detail = dev_stack.warm_page(server.base + "/app/", 5)

    assert not ok and detail == f"HTTP 500 for {server.base}/app/src/Broken.tsx"


def test_a_page_that_does_not_answer_fails_the_warm_up():
    ok, detail = dev_stack.warm_page("http://127.0.0.1:9/", 2)
    assert not ok and detail


def test_the_walk_stops_at_its_limit(monkeypatch):
    monkeypatch.setattr(dev_stack, "WARM_LIMIT", 3)
    files = {"/app/": (200, "text/html", PAGE), "/app/@client": (200, JS, ""),
             "/app/index.css": (200, "text/css", ""),
             "/app/src/main.tsx": (200, JS, 'import "/app/src/a.tsx"; import "/app/src/b.tsx";'),
             "/app/src/a.tsx": (200, JS, ""), "/app/src/b.tsx": (200, JS, "")}
    with FakeDevServer(files) as server:
        ok, detail = dev_stack.warm_page(server.base + "/app/", 5)

    assert ok and detail == "3 files requested (stopped at 3)"


def test_the_refresh_action_is_offered():
    proc = subprocess.run([sys.executable, str(PACKAGE / "modernize" / "scripts" / "dev_stack.py"), "--help"],
                          capture_output=True, text=True, encoding="utf-8")
    assert proc.returncode == 0 and "refresh" in proc.stdout


# --- fixed addresses ------------------------------------------------------------------------------

def addressed(external: bool = True, address: str = "172.20.0.5", subnets: list[str] | None = None) -> dict:
    """A backend with a fixed address on one network: an external one, or one compose creates."""
    net: dict = {"name": "lan_net"}
    if external:
        net["external"] = True
    if subnets:
        net["ipam"] = {"config": [{"subnet": s} for s in subnets]}
    return {"name": "shop",
            "services": {"api": {"networks": {"lan": {"ipv4_address": address}}},
                         "web": {"networks": {"lan": None, "extra": {"ipv6_address": "fd00::9"}}}},
            "networks": {"lan": net, "extra": {}}}


def test_a_fixed_address_is_read_from_every_service_network():
    found = dev_stack.static_addresses(addressed())

    assert found == [
        {"service": "api", "network": "lan", "docker_name": "lan_net", "address": "172.20.0.5"},
        {"service": "web", "network": "extra", "docker_name": "shop_extra", "address": "fd00::9"},
    ]
    assert dev_stack.static_addresses(CONFIG) == []


def test_a_fixed_address_on_a_missing_external_network_is_a_problem_that_names_the_create_command():
    config = addressed()
    config["services"]["web"]["networks"] = {"lan": None}

    problems, notes = dev_stack.address_problems(config, lambda name: None)

    assert notes == []
    assert len(problems) == 1
    assert "service api has the fixed address 172.20.0.5 on the external network lan_net" in problems[0]
    assert "docker network create --subnet <a subnet holding 172.20.0.5> lan_net" in problems[0]
    assert "172.20.0.0" not in problems[0]  # no subnet is invented


def test_a_fixed_address_inside_the_external_networks_subnet_passes():
    config = addressed()
    config["services"]["web"]["networks"] = {"lan": None}

    assert dev_stack.address_problems(config, lambda name: ["172.20.0.0/16"]) == ([], [])


def test_a_fixed_address_outside_the_external_networks_subnet_is_a_problem():
    config = addressed(address="10.9.0.5")
    config["services"]["web"]["networks"] = {"lan": None}

    problems, _ = dev_stack.address_problems(config, lambda name: ["172.20.0.0/16", "172.21.0.0/16"])
    empty, _ = dev_stack.address_problems(config, lambda name: [])

    assert "whose subnets are 172.20.0.0/16, 172.21.0.0/16" in problems[0]
    assert "no configured subnet contains IP address" in problems[0]
    assert "whose subnets are none" in empty[0]


def test_a_compose_network_without_a_declared_subnet_is_only_a_note():
    config = addressed(external=False)
    config["services"]["web"]["networks"] = {"lan": None}

    problems, notes = dev_stack.address_problems(config, lambda name: ["10.0.0.0/8"])

    assert problems == []
    assert len(notes) == 1 and "give that network an ipam subnet holding 172.20.0.5" in notes[0]


def test_a_compose_network_with_a_declared_subnet_is_checked():
    config = addressed(external=False, subnets=["172.20.0.0/24"])
    config["services"]["web"]["networks"] = {"lan": None}
    assert dev_stack.address_problems(config, lambda name: None) == ([], [])

    outside = addressed(external=False, address="192.168.1.4", subnets=["172.20.0.0/24"])
    outside["services"]["web"]["networks"] = {"lan": None}
    problems, notes = dev_stack.address_problems(outside, lambda name: None)

    assert notes == []
    assert "whose declared subnets are 172.20.0.0/24" in problems[0]


def test_an_address_that_does_not_parse_is_a_problem():
    config = addressed(address="not-an-address")
    config["services"]["web"]["networks"] = {"lan": None}

    problems, _ = dev_stack.address_problems(config, lambda name: ["172.20.0.0/16"])

    assert "does not parse" in problems[0]


class FakeDocker:
    """Answers `dev_stack.run` for `main()` without docker, and records every command."""

    def __init__(self, ps: str = "", hashes: str = "", networks: dict | None = None):
        self.calls: list[list[str]] = []
        self.ps, self.hashes, self.networks = ps, hashes, networks or {}

    def __call__(self, cmd, cwd, check=False, timeout=None):
        self.calls.append(cmd)
        out, code = "", 0
        if cmd[:3] == ["docker", "network", "inspect"]:
            if cmd[3] in self.networks:
                out = self.networks[cmd[3]]
            else:
                code = 1
        elif "ps" in cmd and "json" in cmd:
            out = self.ps
        elif "--hash" in cmd:
            out = self.hashes
        elif "manage.py" in cmd:
            out = "connected"
        return subprocess.CompletedProcess(cmd, code, out, "")


def stack(tmp_path, monkeypatch, config: dict, docker: FakeDocker) -> list[str]:
    (tmp_path / "docker-compose.yml").write_text("services: {}\n", encoding="utf-8")
    monkeypatch.setattr(dev_stack, "run", docker)
    monkeypatch.setattr(dev_stack, "compose_config", lambda repo, files, profiles=None: config)
    return ["--repo", str(tmp_path), "--compose", "docker-compose.yml"]


def test_up_stops_on_a_fixed_address_problem_and_creates_nothing(tmp_path, monkeypatch, capsys):
    config = addressed()
    config["services"]["api"]["command"] = ["gunicorn", "x.wsgi"]
    docker = FakeDocker()
    argv = stack(tmp_path, monkeypatch, config, docker)

    assert dev_stack.main(["up"] + argv) == 2

    assert "cannot run: service api has the fixed address 172.20.0.5" in capsys.readouterr().out
    assert not [c for c in docker.calls if c[:3] == ["docker", "network", "create"]]
    assert not [c for c in docker.calls if "up" in c]


def test_plan_prints_the_problem_without_failing(tmp_path, monkeypatch, capsys):
    config = addressed()
    config["services"]["api"]["command"] = ["gunicorn", "x.wsgi"]
    argv = stack(tmp_path, monkeypatch, config, FakeDocker())

    assert dev_stack.main(["plan"] + argv) == 0
    assert "network   PROBLEM: service api has the fixed address" in capsys.readouterr().out


# --- the state of every service -------------------------------------------------------------------

PS_LINES = ('{"Service":"web","State":"running","ExitCode":0,"Labels":"a=b,com.docker.compose.config-hash=h1,c=d"}\n'
            '{"Service":"web","State":"exited","ExitCode":1,"Labels":""}\n'
            '{"Service":"job","State":"exited","ExitCode":0}\n')


def test_service_states_reads_both_json_shapes_of_compose_ps():
    lines = dev_stack.service_states(PS_LINES)
    array = dev_stack.service_states("[" + PS_LINES.strip().replace("}\n{", "},{") + "]")

    assert lines == array
    assert lines["web"] == {"state": "running", "exit": 0, "hash": "h1"}
    assert lines["job"] == {"state": "exited", "exit": 0, "hash": None}
    assert dev_stack.service_states("not json") == {}
    assert dev_stack.service_states("") == {}
    assert dev_stack.expected_hashes("web h1\nbad line here\njob h2\n") == {"web": "h1", "job": "h2"}


def test_a_service_up_did_not_create_or_that_exited_with_an_error_is_a_problem():
    states = {"web": {"state": "exited", "exit": 137, "hash": None},
              "cache": {"state": "restarting", "exit": None, "hash": None}}

    assert dev_stack.stack_problems(["web", "api", "cache"], states, {}) == [
        "service web is exited (exit 137); run up and read its error",
        "service api has no container: up did not create it; run up and read its error",
        "service cache is restarting; run up and read its error",
    ]


def test_a_one_off_service_that_exited_0_is_not_a_problem():
    states = {"migrate": {"state": "exited", "exit": 0, "hash": None}}

    assert dev_stack.stack_problems(["migrate"], states, {}) == []


def test_a_container_of_an_earlier_configuration_is_a_problem():
    running = {"state": "running", "exit": 0, "hash": "old"}

    assert dev_stack.stack_problems(["web"], {"web": running}, {"web": "new"}) == [
        "service web runs a container of an earlier configuration: up did not replace it; run up and read its error"]
    assert dev_stack.stack_problems(["web"], {"web": running}, {"web": "old"}) == []
    assert dev_stack.stack_problems(["web"], {"web": running}, {}) == []
    assert dev_stack.stack_problems(["web"], {"web": {**running, "hash": None}}, {"web": "new"}) == []


def test_status_fails_when_a_service_has_no_container(tmp_path, monkeypatch, capsys):
    config = {"name": "shop", "services": {"api": {"command": ["gunicorn", "x.wsgi"]},
                                           "web": {"command": ["pnpm", "dev"]}}}
    ps = '{"Service":"api","State":"running","ExitCode":0,"Labels":""}\n'
    argv = stack(tmp_path, monkeypatch, config, FakeDocker(ps=ps))

    assert dev_stack.main(["status"] + argv) == 1

    out = capsys.readouterr().out
    assert "service   service web has no container" in out
    assert "services  1 of 2 as the compose file says" in out


def test_status_passes_when_every_service_runs(tmp_path, monkeypatch, capsys):
    config = {"name": "shop", "services": {"api": {"command": ["gunicorn", "x.wsgi"]},
                                           "web": {"command": ["pnpm", "dev"]},
                                           "e2e": {"command": ["npx"], "profiles": ["e2e"]}}}
    ps = ('{"Service":"api","State":"running","ExitCode":0,"Labels":"com.docker.compose.config-hash=a"}\n'
          '{"Service":"web","State":"running","ExitCode":0,"Labels":"com.docker.compose.config-hash=w"}\n')
    argv = stack(tmp_path, monkeypatch, config, FakeDocker(ps=ps, hashes="api a\nweb w\n"))

    assert dev_stack.main(["status"] + argv) == 0
    assert "services  2 of 2 as the compose file says" in capsys.readouterr().out
