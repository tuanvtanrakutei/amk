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
