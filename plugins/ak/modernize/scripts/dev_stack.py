#!/usr/bin/env python3
"""Bring a modernization project's Docker stack up for development and checks.

Bootstrap used to stop at documents: the first project bootstrapped this way had a
compose file with a backend and a frontend and no database, its `.env` named a database
on a network the developer's machine could not reach, and its test suite - written for
the Linux container - failed on the Windows host before a test body ran. Nothing in the
pipeline could be checked until someone assembled a database by hand.

This script does the assembling, the same way on every project:

  plan    detect the compose file, the backend and frontend services, the networks
  up      create the external networks the compose file expects, write a gitignored
          `docker-compose.override.yml` beside it that adds a local PostgreSQL service
          and points the backend at it, build and start, make and apply migrations,
          and check the backend's health URL and the frontend's page
  status  the same checks against a running stack
  refresh restart the frontend, then the same checks: a frontend whose code is bind-mounted
          from a Windows host can go on serving the code it first compiled after files change
  down    stop the stack; the database volume is kept

Both `up` and `status` check the database itself, not only the backend's health URL: a
health path that does not touch the database answers while the database is down, and every
screen then fails with a 500. With a local database the state of its service is read too.
The override is a second compose file: a command that names only the project's compose file
(`docker compose -f <compose> start db`) does not see the database service. The compose
command to use is printed.

The frontend check also warms the page: it requests the entry page, the scripts and
stylesheets it names, and what those import, so the dev server compiles them now. The first browser test against a
server that has not compiled anything waits for the compile inside `page.goto` and times out
there, which reads as a failure of the screen under test. A script that answers 5xx is a
compile error, and fails the check.

The override is written only when git ignores its path, so a developer's database
password never reaches the repository, and never over a file someone already has.
The project's own compose file and scripts are not edited.

Only `docker` is required on the host. Exit status: 0 every check passed, 1 a check
failed (its output is printed), 2 could not run (no docker, no compose file, an
override that git would track).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

BACKEND_HINTS = ("manage.py", "wsgi", "asgi", "gunicorn", "uvicorn", "daphne", "runserver")
FRONTEND_HINTS = ("pnpm", "npm", "yarn", "vite", "next")
OVERRIDE_NAME = "docker-compose.override.yml"
DB_SERVICE = "db"
DB_VOLUME = "dev_db"
# Opening the default connection is the whole check: it fails the same way a request would.
DB_PING = "from django.db import connection; connection.ensure_connection(); print('connected')"


def run(cmd: list[str], cwd: Path, check: bool = False, timeout: int | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)
    if check and proc.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed: {(proc.stderr or proc.stdout).strip()[-800:]}")
    return proc


def find_compose(repo: Path, given: str | None) -> Path | None:
    if given:
        path = Path(given) if Path(given).is_absolute() else repo / given
        return path if path.is_file() else None
    names = ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml")
    found = [repo / n for n in names if (repo / n).is_file()]
    found += sorted(p for d in repo.iterdir() if d.is_dir() and d.name.startswith(".docker")
                    for p in d.iterdir() if p.name in names)
    return found[0] if found else None


def compose_config(repo: Path, files: list[Path]) -> dict:
    cmd = ["docker", "compose"] + [a for f in files for a in ("-f", str(f))] + ["config", "--format", "json"]
    return json.loads(run(cmd, repo, check=True).stdout)


def _text(service: dict) -> str:
    build = service.get("build") or {}
    parts = [str(build.get("dockerfile") or ""), str(build.get("context") or "")]
    for key in ("command", "entrypoint"):
        value = service.get(key) or []
        parts.append(" ".join(value) if isinstance(value, list) else str(value))
    return " ".join(parts).lower()


def services(config: dict) -> tuple[str | None, str | None]:
    """The backend and frontend service names, by what each one runs."""
    backend = frontend = None
    for name, service in (config.get("services") or {}).items():
        text = _text(service)
        if backend is None and ("backend" in text or any(h in text for h in BACKEND_HINTS)):
            backend = name
        elif frontend is None and ("frontend" in text or any(h in text for h in FRONTEND_HINTS)):
            frontend = name
    return backend, frontend


def published_port(service: dict) -> str | None:
    for port in service.get("ports") or []:
        if isinstance(port, dict) and port.get("published"):
            return str(port["published"])
    return None


def read_env(path: Path) -> dict[str, str]:
    out = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                out[key.strip()] = value.strip()
    return out


def django_root(repo: Path) -> Path | None:
    """The directory holding manage.py, where the backend's .env sits."""
    for depth in ("manage.py", "*/manage.py", "*/*/manage.py"):
        found = [p for p in repo.glob(depth) if "node_modules" not in p.parts and ".venv" not in p.parts]
        if found:
            return found[0].parent
    return None


def git_ignores(repo: Path, path: Path) -> bool:
    return run(["git", "check-ignore", "-q", str(path)], repo).returncode == 0


def override_for(config: dict, backend: str, env_names: dict[str, str], db_name: str,
                 image: str) -> dict:
    networks = list((config["services"][backend].get("networks") or {}).keys())
    own = [n for n in networks if not (config.get("networks") or {}).get(n, {}).get("external")]
    password = secrets.token_hex(16)
    db = {
        "image": image,
        "environment": {"POSTGRES_USER": "postgres", "POSTGRES_PASSWORD": password, "POSTGRES_DB": db_name},
        "volumes": [f"{DB_VOLUME}:/var/lib/postgresql/data"],
        "healthcheck": {"test": ["CMD-SHELL", "pg_isready -U postgres"], "interval": "3s", "retries": 30},
    }
    if own:
        db["networks"] = own[:1]
    return {
        "services": {
            DB_SERVICE: db,
            backend: {
                "environment": {env_names["host"]: DB_SERVICE, env_names["port"]: "5432",
                                env_names["user"]: "postgres", env_names["password"]: password,
                                env_names["name"]: db_name},
                "depends_on": {DB_SERVICE: {"condition": "service_healthy"}},
            },
        },
        "volumes": {DB_VOLUME: {}},
    }


def compose_command(compose: Path, override: Path | None) -> list[str]:
    """The compose command every service command needs: the override is a second file, and a
    command without it does not know the database service."""
    files = [compose] + ([override] if override is not None else [])
    return ["docker", "compose"] + [a for f in files for a in ("-f", str(f))]


def service_state(ps_output: str, service: str) -> str:
    """A service's state from `docker compose ps -a --format "{{.Service}} {{.State}}"`."""
    for line in ps_output.splitlines():
        name, _, state = line.strip().partition(" ")
        if name == service:
            return state.strip() or "unknown"
    return "absent"


def database_check(base: list[str], backend: str, repo: Path) -> tuple[bool, str]:
    proc = run(base + ["exec", "-T", backend, "python", "manage.py", "shell", "-c", DB_PING], repo, timeout=120)
    lines = (proc.stdout + proc.stderr).strip().splitlines()
    if proc.returncode == 0 and lines and lines[-1].strip() == "connected":
        return True, "connected"
    return False, lines[-1].strip() if lines else f"exit {proc.returncode}"


def wait_http(url: str, seconds: int) -> tuple[bool, str]:
    deadline, last = time.time() + seconds, ""
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                if resp.status < 500:
                    return True, f"HTTP {resp.status}"
                last = f"HTTP {resp.status}"
        except urllib.error.HTTPError as exc:
            if exc.code < 500:
                return True, f"HTTP {exc.code}"
            last = f"HTTP {exc.code}"
        except (urllib.error.URLError, OSError) as exc:
            last = type(exc).__name__
        time.sleep(3)
    return False, last or "no answer"


class _Assets(HTMLParser):
    """The scripts and stylesheets an entry page names: what a browser would ask for next."""

    def __init__(self) -> None:
        super().__init__()
        self.urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        link = a.get("src") if tag == "script" else a.get("href") if tag == "link" else None
        if link and (tag == "script" or (a.get("rel") or "") in ("stylesheet", "modulepreload")):
            self.urls.append(link)


def asset_urls(html: str, page_url: str) -> list[str]:
    """Same-origin absolute URLs of the page's scripts and stylesheets, in page order."""
    parser = _Assets()
    parser.feed(html)
    origin = urlsplit(page_url)[:2]
    seen: list[str] = []
    for link in parser.urls:
        url = urljoin(page_url, link)
        if urlsplit(url)[:2] == origin and url not in seen:
            seen.append(url)
    return seen


IMPORT_RE = re.compile(r"""\b(?:from|import)\s*\(?\s*["']([^"']+)["']""")
WARM_LIMIT = 400


def import_urls(source: str, module_url: str) -> list[str]:
    """Same-origin URLs a script imports, which a dev server compiles when it is asked for them."""
    origin = urlsplit(module_url)[:2]
    found = []
    for spec in IMPORT_RE.findall(source):
        if spec.startswith(("/", "./", "../")):
            url = urljoin(module_url, spec)
            if urlsplit(url)[:2] == origin:
                found.append(url)
    return found


def warm_page(url: str, seconds: int) -> tuple[bool, str]:
    """Request the page, what it names and what those import, so the dev server compiles them now.

    A dev server compiles a module when it is first asked for it, and a browser asks for the
    imports of a module only after it has read the module, so one request per file is a walk of
    the import graph. The walk stops at WARM_LIMIT files; 5xx is a compile error.
    """
    try:
        with urllib.request.urlopen(url, timeout=seconds) as resp:
            page_url, html = resp.geturl(), resp.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, OSError) as exc:
        return False, type(exc).__name__
    queue, seen = asset_urls(html, page_url), set()
    while queue and len(seen) < WARM_LIMIT:
        asset = queue.pop(0)
        if asset in seen:
            continue
        seen.add(asset)
        try:
            with urllib.request.urlopen(asset, timeout=seconds) as resp:
                body = resp.read().decode("utf-8", errors="replace") if "javascript" in (resp.headers.get("Content-Type") or "") else ""
        except urllib.error.HTTPError as exc:
            if exc.code >= 500:
                return False, f"HTTP {exc.code} for {asset}"
            continue
        except (urllib.error.URLError, OSError):
            continue
        queue += [u for u in import_urls(body, asset) if u not in seen]
    return True, f"{len(seen)} files requested" + (f" (stopped at {WARM_LIMIT})" if queue else "")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("action", choices=["plan", "up", "status", "refresh", "down"])
    ap.add_argument("--repo", default=".", help="repository root")
    ap.add_argument("--compose", default=None, help="compose file, relative to --repo (detected when omitted)")
    ap.add_argument("--db-image", default="postgres:16-alpine")
    ap.add_argument("--db-env", default="POSTGRES_HOST,POSTGRES_PORT,POSTGRES_USER,POSTGRES_PASSWORD,POSTGRES_DB",
                    help="the backend's environment names for host, port, user, password and database")
    ap.add_argument("--health-path", default="health/", help="backend path that answers when it is up")
    ap.add_argument("--backend-timeout", type=int, default=180)
    ap.add_argument("--frontend-timeout", type=int, default=900,
                    help="a frontend that installs and builds on start takes minutes")
    args = ap.parse_args(argv)

    repo = Path(args.repo).resolve()
    if run(["docker", "info", "--format", "{{.ServerVersion}}"], repo).returncode != 0:
        print("cannot run: docker is not reachable - start Docker Desktop (or the docker daemon) first")
        return 2
    compose = find_compose(repo, args.compose)
    if compose is None:
        print("cannot run: no compose file found; pass --compose")
        return 2
    override = compose.parent / OVERRIDE_NAME
    config = compose_config(repo, [compose])
    backend, frontend = services(config)
    if backend is None:
        print(f"cannot run: no backend service recognised in {compose}")
        return 2
    externals = [n for n, v in (config.get("networks") or {}).items() if v.get("external")]
    base = compose_command(compose, override if override.is_file() else None)

    print(f"compose   {compose.relative_to(repo)}")
    print(f"backend   {backend} (port {published_port(config['services'][backend]) or '-'})")
    print(f"frontend  {frontend or '-'}" + (f" (port {published_port(config['services'][frontend]) or '-'})" if frontend else ""))
    print(f"networks  external: {', '.join(externals) or '-'}")
    print(f"override  {override.relative_to(repo)} ({'present' if override.is_file() else 'to be written'})")
    if args.action == "plan":
        return 0
    if args.action == "down":
        proc = run(base + ["down"], repo)
        print((proc.stdout + proc.stderr).strip()[-600:])
        return 0 if proc.returncode == 0 else 1

    if args.action == "refresh":
        if not frontend:
            print("cannot run: no frontend service recognised")
            return 2
        proc = run(base + ["restart", frontend], repo, timeout=600)
        if proc.returncode != 0:
            print((proc.stderr or proc.stdout).strip()[-800:])
            return 1
        print(f"restarted {frontend}")

    if args.action == "up":
        for network in externals:
            if run(["docker", "network", "inspect", network], repo).returncode != 0:
                run(["docker", "network", "create", network], repo, check=True)
                print(f"created network {network}")
        if not override.is_file():
            if not git_ignores(repo, override):
                print(f"cannot run: git would track {override.relative_to(repo)}; add it to .gitignore first "
                      "- it holds the local database password")
                return 2
            names = dict(zip(("host", "port", "user", "password", "name"), args.db_env.split(",")))
            app_dir = django_root(repo)
            env = {**read_env(app_dir / ".env.example"), **read_env(app_dir / ".env")} if app_dir else {}
            db_name = env.get(names["name"]) or f"{backend}_db"
            data = override_for(config, backend, names, db_name, args.db_image)
            # JSON is YAML, so the override needs no YAML library to write.
            override.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            print(f"wrote {override.relative_to(repo)} (local {args.db_image}, database {db_name})")
            base = compose_command(compose, override)
        proc = run(base + ["up", "-d", "--build"], repo, timeout=3600)
        if proc.returncode != 0:
            print((proc.stderr or proc.stdout).strip()[-1500:])
            return 1
        for step in (["python", "manage.py", "makemigrations"], ["python", "manage.py", "migrate", "--noinput"]):
            for attempt in range(10):
                proc = run(base + ["exec", "-T", backend] + step, repo, timeout=600)
                if proc.returncode == 0 or "is not running" not in (proc.stderr + proc.stdout):
                    break
                time.sleep(3)
            tail = (proc.stdout + proc.stderr).strip().splitlines()[-1:] or [""]
            print(f"{' '.join(step[1:3])}: {'ok' if proc.returncode == 0 else 'FAILED'} {tail[0]}")
            if proc.returncode != 0:
                print((proc.stdout + proc.stderr).strip()[-1500:])
                return 1

    failed = False
    if override.is_file():
        shown = ' '.join(compose_command(compose.relative_to(repo), override.relative_to(repo)))
        print(f"use       {shown} <command>  (the override holds the database service)")
        state = service_state(run(base + ["ps", "-a", "--format", "{{.Service}} {{.State}}"], repo).stdout, DB_SERVICE)
        print(f"database  service {DB_SERVICE} {state}")
        if state != "running":
            print(f"          start it with `dev_stack.py up` (or `{shown} up -d {DB_SERVICE}`)")
            failed = True
    if not failed:
        ok, detail = database_check(base, backend, repo)
        print(f"database  connection from {backend}  {'ok' if ok else 'FAILED'} {detail}")
        failed |= not ok
    port = published_port(config["services"][backend])
    if port:
        ok, detail = wait_http(f"http://127.0.0.1:{port}/{args.health_path.lstrip('/')}", args.backend_timeout)
        print(f"backend   http://127.0.0.1:{port}/{args.health_path.lstrip('/')}  {'ok' if ok else 'FAILED'} {detail}")
        failed |= not ok
    if frontend:
        fport = published_port(config["services"][frontend])
        if fport:
            ok, detail = wait_http(f"http://127.0.0.1:{fport}/", args.frontend_timeout)
            print(f"frontend  http://127.0.0.1:{fport}/  {'ok' if ok else 'FAILED'} {detail}")
            failed |= not ok
            if ok:
                ok, detail = warm_page(f"http://127.0.0.1:{fport}/", args.frontend_timeout)
                print(f"warm      {'ok' if ok else 'FAILED'} {detail}")
                failed |= not ok
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
