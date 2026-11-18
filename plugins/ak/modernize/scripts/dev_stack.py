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
          and points the backend at it, build and start, run the migration steps of
          `MIGRATIONS_POLICY`, and check the backend's health URL and the frontend's page
  schema-diff [--base REF] [--local]
          the schema operations HEAD makes against its merge base with REF, for a project
          whose migrations are not in git (exit 0 none, 3 printed, 2 could not run)
  status  the same checks against a running stack
          and the state of every service: one with no container, or stopped with an error, fails; one
          created from an earlier configuration or image only warns (it works; `up` would replace it).
          `--no-warm` skips only the frontend's warm-up (minutes after a code change): every other
          check runs and the exit codes are the same, so a stage can ask "is the stack up" before a
          lint or test command without waiting for the compile
  refresh restart the frontend, then the same checks: a frontend whose code is bind-mounted
          from a Windows host can go on serving the code it first compiled after files change
  down    stop the stack; the database volume is kept

Work on another branch runs in a worktree of its own, never in a branch switch of the shared
checkout: two sessions that shared one checkout and switched its branch changed each other's
files under their edits and test runs. A plain `git worktree add` was not enough either: git
checks out tracked files only, so the worktree had none of the ignored `.env` files and loaded
no rows, and its new dev server was cold, so the first `page.goto` timed out.

  worktree up <branch> [--name SLUG] [--from REF] [--backend [--db copy|shared] [--fresh-db]]
          add the worktree under `.claude/worktrees/<slug>` of the main checkout, copy the
          files `WORKTREE_COPY_FILES` lists, start a frontend container of its own on a free
          port of `WORKTREE_PORTS` (node_modules in a Docker volume, a shared pnpm store),
          wait for it and warm it with the same import-graph walk; with --backend, first a
          backend container of its own (its named volumes are its own, empty at the start; the
          worktree's code mounted, a copy of the local
          database `<db>_wt_<slug>` unless --db shared, the ignored migration files copied from
          the main checkout and MIGRATIONS_POLICY's steps run), the frontend pointed at it
  worktree exec <slug> [--backend] -- <command>   run a command in the frontend (or backend) container
  worktree e2e <slug> [runner args]      run `FE_E2E_TEST_CMD` against that container
  worktree down <slug> [--keep-worktree] [--force]
          remove the containers, the worktree's volumes (node_modules, the backend's own) and the database copy and
          its test database (unless --keep-database), then the worktree; a worktree with uncommitted changes is kept unless --force

The frontend container repeats the compose frontend service (`FRONTEND_SERVICE` of
`COMPOSE_FILE`): its image, networks, environment, command and container port, with every bind
mount under the main checkout pointed at the worktree. The e2e run repeats the service that
`FE_E2E_TEST_CMD` names the same way, with the frontend's host name pointed at the worktree's
container. Without --backend the tests share the main stack's backend. `--dry-run` prints what would run.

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

Migrations follow `MIGRATIONS_POLICY` of PROJECT_CONFIG.md. The standard is `owned`: migrations
are committed with the model change, so `up` applies them and then runs `makemigrations --check`,
and a model change with no migration is reported - never generated, which would hide the file the
change forgot. Under `per-environment` the files are git-ignored and each environment generates its
own, so `up` runs `makemigrations` first; nothing in a change then shows its schema change, which
`schema-diff` measures: it generates the merge base's migrations in a temporary copy, copies them
into a temporary copy of HEAD's backend and prints `makemigrations --check --dry-run -v 3` there.
It runs in a one-off container of the backend service's image (`docker run`, without the service's
fixed address), or with `--local` with this shell's Python, and never writes into the project's own
backend folders. Run in a worktree (or with `--repo <worktree>`), it measures that worktree's branch
with the main checkout's configuration.

The override is written only when git ignores its path, so a developer's database
password never reaches the repository, and never over a file someone already has.
The project's own compose file and scripts are not edited.

Only `docker` is required on the host. Exit status: 0 every check passed, 1 a check
failed (its output is printed), 2 could not run (no docker, no compose file, an
override that git would track).
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import posixpath
import re
import secrets
import shlex
import shutil
import socket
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
STATIC_KEYS = ("ipv4_address", "ipv6_address")
SUBNET_REFUSAL = "no configured subnet contains IP address"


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


def compose_config(repo: Path, files: list[Path], profiles: list[str] | None = None) -> dict:
    cmd = (["docker", "compose"] + [a for f in files for a in ("-f", str(f))]
           + [a for p in profiles or [] for a in ("--profile", p)] + ["config", "--format", "json"])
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


def network_docker_name(config: dict, key: str) -> str:
    """The Docker name of a network the compose file declares (compose prefixes one without `name`)."""
    declared = config.get("networks") or {}
    return str((declared.get(key) or {}).get("name") or f"{config.get('name') or 'stack'}_{key}")


def static_addresses(config: dict) -> list[dict]:
    """Every fixed address the compose file gives a service:
    [{"service", "network" (compose key), "docker_name", "address"}], in service order."""
    out = []
    for name, svc in (config.get("services") or {}).items():
        nets = svc.get("networks") or {}
        if not isinstance(nets, dict):
            continue
        for key, opts in nets.items():
            for field in STATIC_KEYS:
                address = (opts or {}).get(field)
                if address:
                    out.append({"service": name, "network": key,
                                "docker_name": network_docker_name(config, key), "address": str(address)})
    return out


def declared_subnets(config: dict, key: str) -> list[str]:
    """The subnets the compose file gives a network it creates (`ipam.config[].subnet`)."""
    ipam = ((config.get("networks") or {}).get(key) or {}).get("ipam") or {}
    return [str(c["subnet"]) for c in ipam.get("config") or [] if isinstance(c, dict) and c.get("subnet")]


def network_subnets(name: str, cwd: Path) -> list[str] | None:
    """The subnets of an existing Docker network; None when there is no such network."""
    proc = run(["docker", "network", "inspect", name, "--format", "{{json .IPAM.Config}}"], cwd)
    if proc.returncode != 0:
        return None
    try:
        data = json.loads(proc.stdout.strip() or "null") or []
    except ValueError:
        return []
    return [str(c["Subnet"]) for c in data if isinstance(c, dict) and c.get("Subnet")]


def _inside(address: str, subnets: list[str]) -> bool | None:
    """True/False; None when the address or a subnet does not parse."""
    try:
        ip = ipaddress.ip_address(address)
        return any(ip in ipaddress.ip_network(s, strict=False) for s in subnets)
    except ValueError:
        return None


def address_problems(config: dict, subnets_of, running=None) -> tuple[list[str], list[str]]:
    """(problems, notes) for the fixed addresses. `subnets_of(docker_name)` is `network_subnets`
    bound to a folder. A problem is what `up` would stop on, before anything is created; a note is
    printed only. No subnet is ever guessed. `running(item)` (plan and status, which do not stop)
    returns a sentence about the service's container when it already runs on that network, which
    is added to the problem."""
    problems, notes = [], []
    for item in static_addresses(config):
        problem = _address_problem(config, item, subnets_of, notes)
        if problem and running is not None and (extra := running(item)):
            problem += f" {extra}"
        if problem:
            problems.append(problem)
    return problems, notes


def _address_problem(config: dict, item: dict, subnets_of, notes: list[str]) -> str | None:
    s, a, n = item["service"], item["address"], item["docker_name"]
    declared = (config.get("networks") or {}).get(item["network"]) or {}
    if declared.get("external"):
        subnets = subnets_of(n)
        if subnets is None:
            return (f"service {s} has the fixed address {a} on the external network {n}, which does not exist. "
                    "dev_stack.py would create it without a subnet, and docker then refuses the address "
                    f'("{SUBNET_REFUSAL}"). Create it with the subnet your project\'s setup gives '
                    f"(docker network create --subnet <a subnet holding {a}> {n}), then run up again.")
    else:
        subnets = declared_subnets(config, item["network"])
        if not subnets:
            notes.append(
                f"service {s} has the fixed address {a} on the network {n}, which compose creates with a "
                f'subnet docker picks; if up fails with "{SUBNET_REFUSAL}", give that network an ipam '
                f"subnet holding {a}.")
            return None
    listed = ", ".join(subnets) or "none"
    inside = _inside(a, subnets)
    if inside is None:
        return (f"service {s} has the fixed address {a} on the network {n}, and the address "
                f"or a subnet ({listed}) does not parse.")
    if inside is False and declared.get("external"):
        return (f"service {s} has the fixed address {a} on the network {n}, whose subnets are {listed}; "
                f'docker refuses an address outside them ("{SUBNET_REFUSAL}"). Recreate {n} with a subnet '
                f"that holds {a} (stop the containers on it first), or change the address in the compose "
                "file, then run up again.")
    if inside is False:
        return (f"service {s} has the fixed address {a} on the network {n}, whose declared "
                f"subnets are {listed}; change the address or the subnet in the compose file.")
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


HASH_LABEL = "com.docker.compose.config-hash"


def service_states(ps_json: str) -> dict[str, dict]:
    """`docker compose ps -a --format json`: one JSON object per line (newer compose) or one JSON
    array (older). {service: {"state", "exit" (int or None), "hash" (str or None)}}; the first
    container of a service wins."""
    text = ps_json.strip()
    try:
        if text.startswith("["):
            rows = json.loads(text)
        else:
            rows = [json.loads(line) for line in text.splitlines() if line.strip()]
    except ValueError:
        return {}
    out: dict[str, dict] = {}
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or not row.get("Service") or row["Service"] in out:
            continue
        found = re.search(re.escape(HASH_LABEL) + r"=([^,]*)", str(row.get("Labels") or ""))
        code = row.get("ExitCode")
        out[str(row["Service"])] = {"state": str(row.get("State") or "unknown"),
                                    "exit": code if isinstance(code, int) else None,
                                    "hash": found.group(1) if found else None,
                                    "id": str(row.get("ID") or "") or None}
    return out


def container_address(container: str, docker_name: str, cwd: Path) -> str | None:
    """The address a container actually has on a network, from `docker inspect`; None when unknown."""
    proc = run(["docker", "inspect", "--format", "{{json .NetworkSettings.Networks}}", container], cwd)
    try:
        nets = json.loads(proc.stdout.strip() or "null") if proc.returncode == 0 else None
    except ValueError:
        return None
    found = (nets or {}).get(docker_name) if isinstance(nets, dict) else None
    return str(found["IPAddress"]) if isinstance(found, dict) and found.get("IPAddress") else None


def running_on_network(states: dict[str, dict], cwd: Path):
    """The `running` argument of `address_problems`: says that a service's container is already up on
    the network the fixed address names, with its real address when `docker inspect` gives it."""
    def note(item: dict) -> str | None:
        seen = states.get(item["service"])
        if not seen or seen["state"] != "running":
            return None
        actual = container_address(seen["id"], item["docker_name"], cwd) if seen.get("id") else None
        if actual:
            return f"The container of {item['service']} is running on {item['docker_name']} at {actual}."
        return f"The container of {item['service']} is running."
    return note


def expected_hashes(text: str) -> dict[str, str]:
    """`docker compose config --hash "*"`: one `service hash` pair per line."""
    out = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2:
            out[parts[0]] = parts[1]
    return out


def stack_problems(expected: list[str], states: dict[str, dict],
                   hashes: dict[str, str]) -> tuple[list[str], list[str]]:
    """(problems, warnings) per service the stack should run. A service with no container, or one that
    stopped with an error, is a problem: `status` once said healthy after `up` had failed. A running
    container whose configuration differs from the compose file now (the image was rebuilt, or the file
    edited, after it started) works, so it is only a warning."""
    problems, warnings = [], []
    for name in expected:
        seen = states.get(name)
        if seen is None:
            problems.append(f"service {name} has no container; `up` creates it")
        elif seen["state"] == "exited" and seen["exit"] == 0:
            continue  # a one-off service, such as a migration job
        elif seen["state"] != "running":
            code = f" (exit {seen['exit']})" if seen["exit"] not in (None, 0) else ""
            problems.append(f"service {name} is {seen['state']}{code}; run up and read its error")
        elif seen["hash"] and hashes.get(name) and seen["hash"] != hashes[name]:
            warnings.append(f"service {name} runs a container created from an earlier configuration or image; "
                            "up would replace it")
    return problems, warnings


def _ping_result(proc: subprocess.CompletedProcess) -> tuple[bool, str]:
    lines = (proc.stdout + proc.stderr).strip().splitlines()
    if proc.returncode == 0 and lines and lines[-1].strip() == "connected":
        return True, "connected"
    return False, lines[-1].strip() if lines else f"exit {proc.returncode}"


def database_check(base: list[str], backend: str, repo: Path) -> tuple[bool, str]:
    return _ping_result(run(base + ["exec", "-T", backend, "python", "manage.py", "shell", "-c", DB_PING],
                            repo, timeout=120))


def container_database_check(container: str, cwd: Path) -> tuple[bool, str]:
    """The same check from a container started outside compose (a worktree's backend)."""
    return _ping_result(run(["docker", "exec", container, "python", "manage.py", "shell", "-c", DB_PING],
                            cwd, timeout=120))


REQUEST_TIMEOUT = 15  # seconds one request may take; the overall wait is a separate, longer deadline
STATUS_WAIT = 30  # seconds `status` waits for a service that does not answer (`up` waits for a build)


def _request_timeout(deadline: float) -> float:
    """One request waits at most REQUEST_TIMEOUT, and not past the overall deadline."""
    return max(1.0, min(REQUEST_TIMEOUT, deadline - time.time()))


def wait_http(url: str, seconds: int) -> tuple[bool, str]:
    """Ask until the URL answers below 500, for at most `seconds`; each request has its own short timeout,
    so one that never answers does not hold the whole wait."""
    deadline, last = time.time() + seconds, ""
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=_request_timeout(deadline)) as resp:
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
    the import graph. The walk stops at WARM_LIMIT files; 5xx is a compile error. `seconds` is the
    deadline of the whole walk; each request has its own short timeout (a slow module is skipped).
    """
    deadline = time.time() + seconds
    try:
        with urllib.request.urlopen(url, timeout=_request_timeout(deadline)) as resp:
            page_url, html = resp.geturl(), resp.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, OSError) as exc:
        return False, type(exc).__name__
    queue, seen = asset_urls(html, page_url), set()
    while queue and len(seen) < WARM_LIMIT:
        if time.time() >= deadline:
            return False, f"not finished after {seconds} s ({len(seen)} files requested)"
        asset = queue.pop(0)
        if asset in seen:
            continue
        seen.add(asset)
        try:
            with urllib.request.urlopen(asset, timeout=_request_timeout(deadline)) as resp:
                body = resp.read().decode("utf-8", errors="replace") if "javascript" in (resp.headers.get("Content-Type") or "") else ""
        except urllib.error.HTTPError as exc:
            if exc.code >= 500:
                return False, f"HTTP {exc.code} for {asset}"
            continue
        except (urllib.error.URLError, OSError):
            continue
        queue += [u for u in import_urls(body, asset) if u not in seen]
    return True, f"{len(seen)} files requested" + (f" (stopped at {WARM_LIMIT})" if queue else "")


# --- worktree ------------------------------------------------------------------------------------

WORKTREES_DIR = Path(".claude") / "worktrees"
DEFAULT_PORTS = (3100, 3299)
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
CONFIG_ROW = re.compile(r"^\|\s*`([A-Z][A-Z0-9_]*)`\s*\|([^|]*)\|", re.M)
SKIP_DIRS = {"node_modules", ".git", ".claude", ".venv", "templates"}
# Options of `docker compose exec` / `run` that take a value: the service is the first word after them.
VALUE_OPTIONS = {"-e", "--env", "-u", "--user", "-w", "--workdir", "--index", "-v", "--volume", "-p",
                 "--publish", "--name", "--entrypoint", "-l", "--label", "--cap-add", "--cap-drop"}
GLOBAL_VALUE_OPTIONS = {"-f", "--file", "-p", "--project-name", "--profile", "--env-file",
                        "--project-directory", "--ansi", "--parallel", "--progress"}
DB_COPY_SUFFIX = "_wt_"
TEST_DB_PREFIX = "test_"  # what Django puts before the database NAME for its test database
PG_IDENT_MAX = 63
DB_IDENT_RE = re.compile(r"^[A-Za-z0-9_]+$")
BACKEND_LABEL = "ak.worktree.backend"  # on the frontend: "<backend container>:<backend host port>"
FRONTEND_PORT_LABEL = "ak.worktree.frontend-port"  # on the backend: the frontend's host port
ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
TEMPLATE_RE = re.compile(r"\{([a-z_]+)\}")
TEMPLATE_FIELDS = ("backend_port", "backend_container", "backend_target",
                   "frontend_port", "frontend_container", "frontend_target", "main")
SECRET_NAME_RE = re.compile(r"(?i)pass|secret|token|key")
DRY_DB_CONTAINER = "<db container>"  # what a dry run prints for the database container it did not look up


class WorktreeError(Exception):
    """A worktree command that cannot run; the message says what to do."""


def find_project_config(repo: Path, given: str | None) -> Path | None:
    """The project's PROJECT_CONFIG.md: given, or the first one under the repository's own folders."""
    if given:
        path = Path(given) if Path(given).is_absolute() else repo / given
        return path if path.is_file() else None
    for pattern in ("docs/PROJECT_CONFIG.md", "*/PROJECT_CONFIG.md", "*/*/PROJECT_CONFIG.md"):
        found = sorted(p for p in repo.glob(pattern) if not SKIP_DIRS & set(p.relative_to(repo).parts))
        if found:
            return found[0]
    return None


def config_values(text: str) -> dict[str, str]:
    """`| KEY | value | notes |` rows, backticks stripped; an unfilled or `n/a` value reads as absent."""
    values: dict[str, str] = {}
    for m in CONFIG_ROW.finditer(text):
        value = m.group(2).strip().strip("`").strip()
        if value and "{{" not in value and not value.lower().startswith("n/a"):
            values.setdefault(m.group(1), value)
    return values


def worktree_slug(branch: str, name: str | None) -> str:
    """The worktree's folder and container suffix: `--name`, or the branch's last segment."""
    if name is not None:
        if not SLUG_RE.match(name):
            raise WorktreeError(f"--name {name!r}: use 1-40 lower-case letters, digits and '-'")
        return name
    slug = re.sub(r"[^a-z0-9]+", "-", branch.rsplit("/", 1)[-1].lower()).strip("-")[:40].strip("-")
    return slug or "worktree"


def port_range(value: str | None) -> tuple[int, int]:
    """`WORKTREE_PORTS` as `LOW-HIGH`; absent, the default range."""
    if not value:
        return DEFAULT_PORTS
    m = re.fullmatch(r"\s*(\d{2,5})\s*-\s*(\d{2,5})\s*", value)
    if not m or not 1024 <= int(m.group(1)) <= int(m.group(2)) <= 65535:
        raise WorktreeError(f"WORKTREE_PORTS {value!r}: write a range such as 3100-3299")
    return int(m.group(1)), int(m.group(2))


def port_is_free(port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) != 0


def free_port(low: int, high: int, is_free=None) -> int:
    is_free = is_free or port_is_free
    for port in range(low, high + 1):
        if is_free(port):
            return port
    raise WorktreeError(f"no free port from {low} to {high}; stop a worktree (`worktree down`) or widen WORKTREE_PORTS")


def copy_list(value: str | None) -> list[str]:
    """`WORKTREE_COPY_FILES`: repository-relative paths, comma separated. A path that leaves the
    repository is refused, so a copy never writes outside the worktree."""
    out: list[str] = []
    for item in (value or "").split(","):
        rel = item.strip().strip("`").strip().replace("\\", "/")
        if not rel:
            continue
        if rel.startswith("/") or re.match(r"^[A-Za-z]:", rel) or ".." in rel.split("/"):
            raise WorktreeError(f"WORKTREE_COPY_FILES {rel!r}: name a path inside the repository")
        if rel not in out:
            out.append(rel)
    return out


def copy_plan(main: Path, tree: Path, files: list[str]) -> list[tuple[str, str]]:
    """(path, what happens): `copy`, `present` (the worktree has it; never overwritten) or `missing`
    (the main checkout does not have it either)."""
    plan = []
    for rel in files:
        if (tree / rel).exists():
            plan.append((rel, "present"))
        elif (main / rel).is_file():
            plan.append((rel, "copy"))
        else:
            plan.append((rel, "missing"))
    return plan


def main_checkout(repo: Path) -> Path:
    """The main working tree, also when this runs inside a worktree: worktrees hang off it."""
    proc = run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], repo)
    if proc.returncode != 0:
        raise WorktreeError(f"{repo} is not inside a git repository")
    common = Path(proc.stdout.strip())
    if common.name != ".git":
        raise WorktreeError(f"{common} is not the .git folder of a working tree")
    return common.parent


def _project(config: dict) -> str:
    return re.sub(r"[^a-z0-9_.-]+", "-", str(config.get("name") or "stack").lower()).strip("-") or "stack"


def names_for(config: dict, slug: str) -> dict[str, str]:
    project = _project(config)
    # `wtbe`, not `wt-<slug>-backend`: that is the frontend of a slug ending in `-backend`. A dash,
    # not an underscore: Django refuses a Host header with an underscore.
    return {"container": f"{project}-wt-{slug}", "backend": f"{project}-wtbe-{slug}",
            "node_modules": f"{project}-wt-{slug}-node_modules", "store": f"{project}-pnpm-store"}


def volume_name(config: dict, key: str, service: str | None = None) -> str:
    """The Docker name of a named volume of the compose file, from its top-level `volumes`: its `name`,
    else the key itself when it is `external`, else `<project>_<key>` (compose prefixes the project).
    The bare key is never used for a volume compose prefixes: docker would silently create an empty
    volume of that name. A key the config does not declare stops the run."""
    declared = config.get("volumes")
    if not isinstance(declared, dict) or key not in declared:
        where = f" (used by service {service})" if service else ""
        raise WorktreeError(
            f"volume {key!r}{where} is not in the top-level `volumes` of the compose config, so its Docker name "
            "is unknown, and docker would create an empty volume of that name. Check that the compose file "
            "declares it and that `docker compose config --format json` lists it under `volumes`.")
    entry = declared[key] if isinstance(declared[key], dict) else {}
    if entry.get("name"):
        return str(entry["name"])
    if entry.get("external"):
        return key
    return f"{config.get('name') or 'stack'}_{key}"


def backend_volume_name(config: dict, slug: str, key: str) -> str:
    """The worktree backend's own copy of a named volume. `_` before the key, not `-`: a slug has no
    underscore, so slug `a` with key `b-c` and slug `a-b` with key `c` cannot name the same volume
    (`down` of one would remove the other's data)."""
    return f"{_project(config)}-wtbe-{slug}_{key}"


def named_volume_keys(service: dict) -> list[str]:
    """The compose keys of the named volumes a service mounts, once each, in order."""
    keys: list[str] = []
    for vol in service.get("volumes") or []:
        if isinstance(vol, dict) and vol.get("type") == "volume" and vol.get("source") and vol["source"] not in keys:
            keys.append(str(vol["source"]))
    return keys


def backend_volumes(config: dict, backend: str, slug: str) -> list[tuple[str, str]]:
    """[(compose key, the worktree's own volume)] for the backend service's named volumes."""
    return [(k, backend_volume_name(config, slug, k)) for k in named_volume_keys(config["services"][backend])]


def service_image(config: dict, service: str) -> str:
    """The image compose runs for a service: its `image`, or the `<project>-<service>` it builds."""
    return str(config["services"][service].get("image") or f"{config.get('name') or 'stack'}-{service}")


def service_networks(config: dict, service: str) -> list[str]:
    """The Docker names of a service's networks (compose prefixes a network without `name`)."""
    declared = config.get("networks") or {}
    nets = list((config["services"][service].get("networks") or {}).keys())
    if not nets:
        return [f"{config.get('name') or 'stack'}_default"]
    return [str((declared.get(n) or {}).get("name") or f"{config.get('name')}_{n}") for n in nets]


def container_port(service: dict) -> int | None:
    for port in service.get("ports") or []:
        if isinstance(port, dict) and port.get("target"):
            return int(port["target"])
    return None


def _under(path: str, root: Path) -> Path | None:
    try:
        return Path(path).resolve().relative_to(root.resolve())
    except (ValueError, OSError):
        return None


def mount_args(config: dict, service: dict, main: Path, tree: Path, node_modules: str,
               package_host: Path | None = None) -> tuple[list[str], Path | None]:
    """`-v` arguments for a service: every bind under the main checkout pointed at the worktree, and
    node_modules in the worktree's own volume (a host node_modules under a long Windows path is what
    stopped a worktree's removal; a volume has none). Any other named volume is shared with the main
    stack, by its resolved Docker name (`volume_name`), never by its compose key.

    For the frontend (`package_host` None) the node_modules folder is the one its compose file
    mounts, else the one beside the package.json of a bind, else the one in its working_dir. The
    worktree folder that holds it is returned, so a second service (the e2e runner) passes it as
    `package_host` and mounts the same volume beside its own bind of that folder."""
    frontend = package_host is None
    args: list[str] = []
    nm_target = None
    binds: list[tuple[Path, str, Path]] = []
    for vol in service.get("volumes") or []:
        if not isinstance(vol, dict):
            continue
        target = str(vol.get("target") or "")
        kind, source = vol.get("type"), vol.get("source")
        if target.rstrip("/").endswith("/node_modules"):
            nm_target = target.rstrip("/")
            continue
        if kind == "bind" and source:
            rel = _under(str(source), main)
            host = tree / rel if rel is not None else Path(str(source))
            binds.append((host, target.rstrip("/") or "/", Path(str(source))))
            args += ["-v", f"{host}:{target}"]
        elif kind == "volume" and source:
            args += ["-v", f"{volume_name(config, str(source))}:{target}"]
        elif target:
            args += ["-v", target]
    if frontend:
        if nm_target:
            package_host = next((h for h, t, _ in binds if t == posixpath.dirname(nm_target)), None)
        else:
            # The worktree may not exist yet (a dry run): the main checkout has the same tracked files.
            for host, target, source in binds:
                if (source / "package.json").is_file() or (host / "package.json").is_file():
                    package_host, nm_target = host, posixpath.join(target, "node_modules")
                    break
        if nm_target is None and service.get("working_dir"):
            nm_target = posixpath.join(str(service["working_dir"]).rstrip("/"), "node_modules")
            package_host = next((h for h, t, _ in binds if t == str(service["working_dir"]).rstrip("/")), None)
    elif nm_target is None:
        nm_target = next((posixpath.join(t, "node_modules") for h, t, _ in binds if h == package_host), None)
    if nm_target:
        args += ["-v", f"{node_modules}:{nm_target}"]
    return args, package_host


def env_args(environment: dict | None, rewrite=None) -> list[str]:
    args: list[str] = []
    for key, value in (environment or {}).items():
        if value is None:
            args += ["-e", str(key)]
        else:
            args += ["-e", f"{key}={rewrite(str(value)) if rewrite else value}"]
    return args


def command_args(service: dict) -> list[str]:
    """`--entrypoint` plus the image and the command, in `docker run` order (the image goes between)."""
    entry = service.get("entrypoint")
    entry = entry if isinstance(entry, list) else shlex.split(entry) if entry else []
    command = service.get("command")
    command = command if isinstance(command, list) else shlex.split(command) if command else []
    return (["--entrypoint", entry[0]] if entry else []), entry[1:] + command


def frontend_commands(config: dict, frontend: str, main: Path, tree: Path, slug: str, port: int,
                      package_manager: str | None, environment: dict | None = None,
                      labels: dict[str, str] | None = None) -> list[list[str]]:
    """`docker run` for the worktree's frontend container, then a `network connect` per extra network.
    `environment` replaces the service's (the one pointed at the worktree's backend); `labels` are added."""
    svc = config["services"][frontend]
    environment = svc.get("environment") if environment is None else environment
    names = names_for(config, slug)
    target = container_port(svc)
    if target is None:
        raise WorktreeError(f"service {frontend} publishes no port; the worktree's container has nothing to map")
    nets = service_networks(config, frontend)
    mounts, _ = mount_args(config, svc, main, tree, names["node_modules"])
    cmd = ["docker", "run", "-d", "--name", names["container"], "--label", f"ak.worktree={slug}"]
    cmd += [a for k, v in (labels or {}).items() for a in ("--label", f"{k}={v}")]
    cmd += ["--network", nets[0], "-p", f"{port}:{target}"] + mounts
    if (package_manager or "").strip().lower() == "pnpm":
        cmd += ["-v", f"{names['store']}:/pnpm-store", "-e", "npm_config_store_dir=/pnpm-store"]
    cmd += env_args(environment)
    if "CI" not in (environment or {}):
        # A new volume starts with the image's node_modules, and an installer that wants to
        # replace them asks first; with no terminal it aborts unless CI is set.
        cmd += ["-e", "CI=true"]
    if svc.get("working_dir"):
        cmd += ["-w", str(svc["working_dir"])]
    entry, rest = command_args(svc)
    cmd += entry + [service_image(config, frontend)] + rest
    return [cmd] + [["docker", "network", "connect", n, names["container"]] for n in nets[1:]]


def create_frontend_volume(steps: "Steps", cmds: list[list[str]], volume: str, slug: str, cwd: Path) -> None:
    """Create the frontend's node_modules volume with the worktree's label before `docker run` would
    create it without one, so `docker volume ls --filter label=ak.worktree=<slug>` finds every volume.
    A frontend that does not mount that volume gets none."""
    if not any(arg.startswith(f"{volume}:") for arg in cmds[0]):
        return
    if not steps.dry and run(["docker", "volume", "inspect", volume], cwd).returncode == 0:
        print(f"present   volume {volume} (reused with its data; worktree down removes it)")
        return
    steps.act(["docker", "volume", "create", "--label", f"ak.worktree={slug}", volume])


def host_names(config: dict, service: str) -> set[str]:
    """The names other containers reach a service by: the service, its container_name, its aliases."""
    svc = config["services"][service]
    names = {service} | ({str(svc["container_name"])} if svc.get("container_name") else set())
    nets = svc.get("networks")
    for opts in (nets.values() if isinstance(nets, dict) else []):
        names |= {str(a) for a in (opts or {}).get("aliases") or []}
    return names


def url_rewriter(hosts: set[str], to_host: str, published: str | None, to_port: int | None):
    """A function str -> str: `//<host>` of one of `hosts` becomes `//<to_host>` (the container port
    stays), and `//localhost:<published>` or `//127.0.0.1:<published>` gets `to_port`."""
    by_name = re.compile(r"(?<=//)(" + "|".join(re.escape(h) for h in sorted(hosts, key=len, reverse=True))
                         + r")(?=[:/]|$)")
    by_port = (re.compile(r"(?<=//)(localhost|127\.0\.0\.1):" + re.escape(str(published)) + r"(?=/|$)")
               if published else None)

    def rewrite(value: str) -> str:
        value = by_name.sub(to_host, value)
        if by_port is not None and to_port is not None:
            value = by_port.sub(lambda m: f"{m.group(1)}:{to_port}", value)
        return value
    return rewrite


def rewrite_env(environment: dict | None, rewrite) -> tuple[dict, list[tuple[str, str, str]]]:
    """The environment with `rewrite` applied to every value, and the (name, old, new) it changed."""
    out, changed = {}, []
    for key, value in (environment or {}).items():
        new = rewrite(str(value)) if value is not None else None
        out[key] = new
        if value is not None and new != str(value):
            changed.append((str(key), str(value), new))
    return out, changed


def env_assignments(value: str | None, row: str) -> list[tuple[str, str]]:
    """`NAME=template; NAME=template` of a WORKTREE_*_ENV row; absent -> []."""
    out = []
    for item in (value or "").split(";"):
        item = item.strip()
        if not item:
            continue
        name, sep, template = item.partition("=")
        if not sep or not ENV_NAME_RE.match(name.strip()):
            raise WorktreeError(f"{row} {item!r}: write NAME=value, assignments separated by ';'")
        out.append((name.strip(), template.strip()))
    return out


def expand_template(template: str, fields: dict[str, str], row: str) -> str:
    def one(m: re.Match) -> str:
        if m.group(1) not in TEMPLATE_FIELDS:
            raise WorktreeError(f"{row}: unknown placeholder {{{m.group(1)}}}; use "
                                + ", ".join("{" + f + "}" for f in TEMPLATE_FIELDS))
        return fields.get(m.group(1), "")
    return TEMPLATE_RE.sub(one, template)


def main_env_value(service: dict, name: str, env_file: dict[str, str]) -> str:
    """A variable's value in the main stack: the compose environment, else the backend's .env."""
    value = (service.get("environment") or {}).get(name)
    return str(value) if value is not None else env_file.get(name, "")


def shown_env(name: str, value: str) -> str:
    return f"{name}={'***' if SECRET_NAME_RE.search(name) else value}"


def backend_mount_args(config: dict, service: dict, main: Path, tree: Path, slug: str) -> tuple[list[str], bool]:
    """`-v` arguments for the backend: binds under the main checkout pointed at the worktree, others
    as they are, and every named volume as the worktree's own (`backend_volume_name`): the backend
    must never write into the main stack's data. The flag says whether any bind is the checkout's code."""
    args, ours = [], False
    for vol in service.get("volumes") or []:
        if not isinstance(vol, dict):
            continue
        target, kind, source = str(vol.get("target") or ""), vol.get("type"), vol.get("source")
        if kind == "bind" and source:
            rel = _under(str(source), main)
            ours |= rel is not None
            args += ["-v", f"{tree / rel if rel is not None else Path(str(source))}:{target}"]
        elif kind == "volume" and source:
            args += ["-v", f"{backend_volume_name(config, slug, str(source))}:{target}"]
        elif target:
            args += ["-v", target]
    return args, ours


def backend_commands(config: dict, backend: str, main: Path, tree: Path, slug: str, port: int,
                     environment: dict, frontend_port: int) -> list[list[str]]:
    """`docker create` of the worktree's backend, a `network connect` per extra network, then
    `docker start`: every network is attached before the backend first reaches the database. No
    fixed address is passed, so it never takes the main backend's."""
    svc = config["services"][backend]
    names = names_for(config, slug)
    target = container_port(svc)
    if target is None:
        raise WorktreeError(f"service {backend} publishes no port; the worktree's backend has nothing to map")
    nets = service_networks(config, backend)
    mounts, _ = backend_mount_args(config, svc, main, tree, slug)
    cmd = ["docker", "create", "--name", names["backend"], "--label", f"ak.worktree={slug}",
           "--label", "ak.worktree.role=backend", "--label", f"{FRONTEND_PORT_LABEL}={frontend_port}",
           "--network", nets[0], "-p", f"{port}:{target}"] + mounts + env_args(environment)
    if svc.get("working_dir"):
        cmd += ["-w", str(svc["working_dir"])]
    entry, rest = command_args(svc)
    cmd += entry + [service_image(config, backend)] + rest
    return ([cmd] + [["docker", "network", "connect", n, names["backend"]] for n in nets[1:]]
            + [["docker", "start", names["backend"]]])


def override_database(compose: Path, backend: str) -> dict | None:
    """The local database `dev_stack.py up` wrote into the override: {"user", "database",
    "name_env", "override"}; None when there is no override (the database is external)."""
    path = compose.parent / OVERRIDE_NAME
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        raise WorktreeError(f"{path} is not the JSON file dev_stack.py up writes; --db copy needs it (or use --db shared)")
    found = data.get("services") if isinstance(data, dict) else None
    found = found if isinstance(found, dict) else {}
    db_env = (found.get(DB_SERVICE) or {}).get("environment") if isinstance(found.get(DB_SERVICE), dict) else None
    be_env = (found.get(backend) or {}).get("environment") if isinstance(found.get(backend), dict) else None
    if not isinstance(db_env, dict) or not isinstance(be_env, dict):
        raise WorktreeError(f"{path} has no {DB_SERVICE} service or no {backend} service; run dev_stack.py up "
                            "in the main checkout, or use --db shared")
    user, database = str(db_env.get("POSTGRES_USER") or "postgres"), str(db_env.get("POSTGRES_DB") or "")
    keys = [str(k) for k, v in be_env.items() if str(v) == database]
    if len(keys) != 1:
        raise WorktreeError(f"cannot tell which variable of service {backend} names the database in {path} "
                            f"({', '.join(keys) or 'none'} hold {database!r}); use --db shared")
    if not DB_IDENT_RE.match(database):
        raise WorktreeError(f"the database name {database!r} has characters the copy does not handle; use --db shared")
    return {"user": user, "database": database, "name_env": keys[0], "override": path}


def worktree_database(database: str, slug: str) -> str:
    """`<database>_wt_<slug>`, `-` as `_`, cut from the left part to PostgreSQL's 63 characters."""
    suffix = DB_COPY_SUFFIX + slug.replace("-", "_")
    return database[:PG_IDENT_MAX - len(suffix)] + suffix


def db_container(base: list[str], cwd: Path) -> str | None:
    """The running container of the main stack's database service, or None."""
    ident = (run(base + ["ps", "-q", DB_SERVICE], cwd).stdout.strip().splitlines() or [""])[0].strip()
    return ident if ident and container_state(ident, cwd) == "running" else None


def database_exists(container: str, user: str, name: str, cwd: Path) -> bool:
    proc = run(["docker", "exec", container, "psql", "-U", user, "-d", "postgres", "-tAc",
                f"SELECT 1 FROM pg_database WHERE datname = '{name}'"], cwd)
    return proc.returncode == 0 and proc.stdout.strip() == "1"


def copy_database_commands(container: str, user: str, source: str, target: str, slug: str) -> list[list[str]]:
    dump = f"/tmp/ak-wt-{slug}.dump"
    return [
        ["docker", "exec", container, "createdb", "-U", user, "-T", "template0", target],
        ["docker", "exec", container, "pg_dump", "-U", user, "-Fc", "-f", dump, source],
        ["docker", "exec", container, "pg_restore", "-U", user, "--no-owner", "--no-privileges",
         "--exit-on-error", "-d", target, dump],
        ["docker", "exec", container, "rm", "-f", dump],
    ]


def drop_database_command(container: str, user: str, target: str) -> list[str]:
    """Drops a worktree's copy and nothing else: a name without the copy suffix is refused."""
    if DB_COPY_SUFFIX not in target or not DB_IDENT_RE.match(target):
        raise WorktreeError(f"refusing to drop {target!r}: not a worktree's database copy")
    return ["docker", "exec", container, "dropdb", "-U", user, "--if-exists", target]


def ignored_migrations(main: Path, rel: str) -> list[str]:
    """Migration files under the backend that git ignores in the main checkout (MIGRATIONS_POLICY
    per-environment keeps them out of git), repository-relative, sorted."""
    proc = run(["git", "-C", str(main), "ls-files", "-z", "-o", "-i", "--exclude-standard", "--", rel], main)
    names = [n for n in proc.stdout.split(chr(0)) if n] if proc.returncode == 0 else []
    return sorted(n for n in names if n.endswith(".py") and posixpath.basename(posixpath.dirname(n)) == "migrations"
                  and not PRUNE_DIRS & set(n.split("/")))


def container_exec(container: str, step: list[str], cwd: Path) -> subprocess.CompletedProcess:
    """`docker exec`, waiting out the seconds in which a just-started container is not yet running."""
    for _ in range(10):
        proc = run(["docker", "exec", container] + step, cwd, timeout=600)
        if proc.returncode == 0 or "is not running" not in (proc.stderr + proc.stdout):
            break
        time.sleep(3)
    return proc


def parse_compose_command(line: str, key: str = "FE_E2E_TEST_CMD") -> dict:
    """The parts of a `docker compose ... exec|run [options] <service> <command>` line: the compose
    files, the profiles, the subcommand, the options of that subcommand (with their values), the
    service and the command run in it. `key` is the config row the line came from, for the messages."""
    words = shlex.split(line, posix=True)
    if words[:2] != ["docker", "compose"]:
        raise WorktreeError(f"{key} does not start with `docker compose`: {line}")
    files, profiles, i = [], [], 2
    while i < len(words) and words[i].startswith("-"):
        word = words[i]
        if word in GLOBAL_VALUE_OPTIONS and i + 1 < len(words):
            if word in ("-f", "--file"):
                files.append(words[i + 1])
            elif word == "--profile":
                profiles.append(words[i + 1])
            i += 2
        else:
            i += 1
    if i >= len(words) or words[i] not in ("exec", "run"):
        raise WorktreeError(f"{key} runs neither `exec` nor `run`: {line}")
    sub, i = words[i], i + 1
    options = []
    while i < len(words) and words[i].startswith("-"):
        step = 2 if words[i] in VALUE_OPTIONS else 1
        options += words[i:i + step]
        i += step
    if i >= len(words):
        raise WorktreeError(f"{key} names no service: {line}")
    return {"files": files, "profiles": profiles, "sub": sub, "options": options,
            "service": words[i], "command": words[i + 1:]}


def e2e_commands(config: dict, frontend: str, e2e: dict, main: Path, tree: Path, slug: str,
                 extra: list[str], backend: dict | None = None) -> list[str]:
    """The e2e run against the worktree's container. A command that runs in the frontend service
    runs in the worktree's container; one that runs in a service of its own (a browser image) runs
    as `docker run --rm` of that service, its mounts pointed at the worktree and the frontend's
    host name at the worktree's container. `backend` ({"hosts", "container", "published", "port"})
    is given when the worktree has a backend of its own: the runner's backend address follows."""
    names = names_for(config, slug)
    if e2e["service"] == frontend:
        return ["docker", "exec", names["container"]] + e2e["command"] + extra
    if e2e["service"] not in (config.get("services") or {}):
        raise WorktreeError(f"FE_E2E_TEST_CMD names service {e2e['service']}, which `docker compose config` "
                            "does not show (a profile the command does not pass?)")
    svc = config["services"][e2e["service"]]
    fsvc = config["services"][frontend]
    hosts = {frontend} | ({str(fsvc["container_name"])} if fsvc.get("container_name") else set())
    pattern = re.compile(r"(?<=//)(" + "|".join(re.escape(h) for h in sorted(hosts)) + r")(?=[:/]|$)")
    # The runner is a one-off `docker run --rm`: it shares the main stack's named volumes (resolved
    # names) and owns none.
    _, package_host = mount_args(config, fsvc, main, tree, names["node_modules"])
    mounts, _ = mount_args(config, svc, main, tree, names["node_modules"], package_host=package_host or tree)
    cmd = ["docker", "run", "--rm", "--network", service_networks(config, frontend)[0]] + mounts
    to_backend = (url_rewriter(backend["hosts"], backend["container"], backend["published"], backend["port"])
                  if backend else (lambda v: v))
    cmd += env_args(svc.get("environment"), rewrite=lambda v: to_backend(pattern.sub(names["container"], v)))
    if svc.get("working_dir"):
        cmd += ["-w", str(svc["working_dir"])]
    entry, rest = command_args(svc)
    return cmd + entry + [service_image(config, e2e["service"])] + (e2e["command"] or rest) + extra


def remove_tree_commands(main: Path, tree: Path) -> list[list[str]]:
    """`git worktree remove`; on Windows a node_modules path past 260 characters can still stop it,
    so the fallback deletes through the long-path prefix and prunes the worktree list."""
    cmds = [["git", "-C", str(main), "worktree", "remove", "--force", str(tree)]]
    if os.name == "nt":
        cmds.append(["cmd", "/c", "rd", "/s", "/q", "\\\\?\\" + str(tree)])
    cmds.append(["git", "-C", str(main), "worktree", "prune"])
    return cmds


def _show(cmd: list[str]) -> str:
    """The command as printed: a secret's value is masked here only, the command run keeps it."""
    shown = []
    for i, word in enumerate(cmd):
        if i and cmd[i - 1] == "-e" and "=" in word and SECRET_NAME_RE.search(word.split("=", 1)[0]):
            shown.append(word.split("=", 1)[0] + "=***")
        else:
            shown.append(word if word == DRY_DB_CONTAINER else shlex.quote(word))
    return " ".join(shown)


class Steps:
    """Runs each command, or with --dry-run prints it: a read-only query always runs."""

    def __init__(self, cwd: Path, dry: bool):
        self.cwd, self.dry = cwd, dry

    def act(self, cmd: list[str], timeout: int | None = 600, check: bool = True) -> subprocess.CompletedProcess:
        if self.dry:
            print(f"would run {_show(cmd)}")
            return subprocess.CompletedProcess(cmd, 0, "", "")
        proc = run(cmd, self.cwd, timeout=timeout)
        if check and proc.returncode != 0:
            raise WorktreeError(f"{_show(cmd)} failed: {(proc.stderr or proc.stdout).strip()[-800:]}")
        return proc


def container_state(container: str, cwd: Path) -> str:
    proc = run(["docker", "inspect", "--format", "{{.State.Status}}", container], cwd)
    return proc.stdout.strip() if proc.returncode == 0 else "absent"


def published_host_port(container: str, target: int, cwd: Path) -> int | None:
    proc = run(["docker", "port", container, f"{target}/tcp"], cwd)
    for line in proc.stdout.splitlines():
        if ":" in line:
            return int(line.rsplit(":", 1)[1])
    return None


def wait_container(container: str, url: str, seconds: int, cwd: Path) -> tuple[bool, str]:
    """Wait for the dev server to answer, and stop waiting when its container has exited."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        ok, detail = wait_http(url, 6)
        if ok:
            return True, detail
        if container_state(container, cwd) != "running":
            tail = run(["docker", "logs", "--tail", "20", container], cwd)
            return False, "container exited:\n" + (tail.stdout + tail.stderr).strip()
    return False, "no answer"


def worktree_context(args: argparse.Namespace) -> dict:
    repo = Path(args.repo).resolve()
    main = main_checkout(repo)
    cfg_path = find_project_config(main, args.config)
    if cfg_path is None:
        raise WorktreeError("no PROJECT_CONFIG.md found; pass --config")
    values = config_values(cfg_path.read_text(encoding="utf-8", errors="replace"))
    compose = find_compose(main, args.compose or values.get("COMPOSE_FILE"))
    if compose is None:
        raise WorktreeError("no compose file found; fill COMPOSE_FILE or pass --compose")
    return {"main": main, "values": values, "compose": compose}


def worktree_config(ctx: dict, profiles: list[str] | None = None) -> tuple[dict, str]:
    # The override too, when the main checkout has one: it holds the backend's database environment.
    override = ctx["compose"].parent / OVERRIDE_NAME
    files = [ctx["compose"]] + ([override] if override.is_file() else [])
    try:
        config = compose_config(ctx["main"], files, profiles)
    except (RuntimeError, OSError, ValueError) as exc:
        raise WorktreeError(f"cannot read the compose file ({exc}); is docker running?")
    frontend = ctx["values"].get("FRONTEND_SERVICE") or services(config)[1]
    if not frontend or frontend not in (config.get("services") or {}):
        raise WorktreeError("no frontend service: fill FRONTEND_SERVICE with a service of COMPOSE_FILE")
    return config, frontend


def backend_service(ctx: dict, config: dict) -> str:
    """`BACKEND_SERVICE`, else the service detected as the backend."""
    name = ctx["values"].get("BACKEND_SERVICE") or services(config)[0]
    if not name or name not in (config.get("services") or {}):
        raise WorktreeError("no backend service: fill BACKEND_SERVICE with a service of COMPOSE_FILE")
    return name


def container_label(container: str, key: str, cwd: Path) -> str:
    proc = run(["docker", "inspect", "--format", "{{index .Config.Labels \"" + key + "\"}}", container], cwd)
    return proc.stdout.strip() if proc.returncode == 0 else ""


def backend_plan(args: argparse.Namespace, ctx: dict, config: dict, frontend: str, slug: str, tree: Path) -> dict:
    """Everything --backend needs, checked before anything is created."""
    main, values = ctx["main"], ctx["values"]
    backend = backend_service(ctx, config)
    bsvc, fsvc = config["services"][backend], config["services"][frontend]
    volumes = [(key, own, volume_name(config, key, backend))  # the main name: stops here when unresolved
               for key, own in backend_volumes(config, backend, slug)]
    if not backend_mount_args(config, bsvc, main, tree, slug)[1]:
        raise WorktreeError(f"service {backend} mounts no folder of the checkout, so a container of its image would "
                            "run the main branch's code, not the worktree's; --backend needs a service that "
                            "bind-mounts its code (as a development compose file does)")
    if container_port(bsvc) is None:
        raise WorktreeError(f"service {backend} publishes no port; the worktree's backend has nothing to map")
    app_dir = django_root(main)
    if app_dir is None:
        raise WorktreeError("--backend needs a Django backend: no manage.py found")
    rel = app_dir.relative_to(main).as_posix()
    policy = migrations_policy(main, args.config)
    if policy not in MIGRATION_POLICIES:
        raise WorktreeError(f"MIGRATIONS_POLICY {policy!r} - use {', '.join(MIGRATION_POLICIES)}")
    fe_rows = env_assignments(values.get("WORKTREE_FRONTEND_ENV"), "WORKTREE_FRONTEND_ENV")
    be_rows = env_assignments(values.get("WORKTREE_BACKEND_ENV"), "WORKTREE_BACKEND_ENV")
    dummy = {f: "0" for f in TEMPLATE_FIELDS}
    for row, rows in (("WORKTREE_FRONTEND_ENV", fe_rows), ("WORKTREE_BACKEND_ENV", be_rows)):
        for _, template in rows:
            expand_template(template, dummy, row)
    hosts, published = host_names(config, backend), published_port(bsvc)
    _, changes = rewrite_env(fsvc.get("environment"), url_rewriter(hosts, "x", published, 1))
    if not changes and not fe_rows:
        raise WorktreeError(
            f"the worktree frontend would still call the main backend: no environment value of service {frontend} "
            f"names {' or '.join(sorted(hosts))}{f' or localhost:{published}' if published else ''}, and "
            "WORKTREE_FRONTEND_ENV is not filled. Fill it in PROJECT_CONFIG.md §12 with the variable your "
            "frontend reads its API address from, e.g. VITE_API_URL=http://localhost:{backend_port}/api")
    db = None
    image = service_image(config, backend)
    if args.db == "copy":
        db = override_database(ctx["compose"], backend)
        if db is None:
            raise WorktreeError(
                "the development database is not a local container (no docker-compose.override.yml beside the "
                "compose file), and the kit copies only the local one. Run with --db shared: the worktree backend "
                "then uses the main stack's database and runs no migrations")
        if args.dry_run:
            print(f"note      not checked under --dry-run: that the main stack's {DB_SERVICE} service is running")
            db["container"] = DRY_DB_CONTAINER
        else:
            container = db_container(compose_command(ctx["compose"], db["override"]), main)
            if container is None:
                raise WorktreeError(f"the main stack's database service {DB_SERVICE} is not running; "
                                    "start the main stack (dev_stack.py up) first")
            db["container"] = container
        db["target"] = worktree_database(db["database"], slug)
    if args.dry_run:
        print(f"note      not checked under --dry-run: that image {image} is built")
    elif run(["docker", "image", "inspect", image], main).returncode != 0:
        raise WorktreeError(f"image {image} is not built; run dev_stack.py up in the main checkout first")
    health = (args.health_path or values.get("HEALTH_PATH") or "health/").lstrip("/")
    return {"service": backend, "rel": rel, "policy": policy, "db": db, "fe_rows": fe_rows,
            "be_rows": be_rows, "health": health, "image": image, "volumes": volumes}


def worktree_up(args: argparse.Namespace, ctx: dict) -> int:
    if not args.backend and (args.db != "copy" or args.fresh_db or args.health_path or args.backend_timeout != 180):
        raise WorktreeError("--db, --fresh-db, --health-path and --backend-timeout go with --backend")
    main, values = ctx["main"], ctx["values"]
    slug = worktree_slug(args.branch, args.name)
    tree = main / WORKTREES_DIR / slug
    steps = Steps(main, args.dry_run)
    config, frontend = worktree_config(ctx)
    names = names_for(config, slug)
    # A volume the config cannot name stops the run before anything is created.
    mount_args(config, config["services"][frontend], main, tree, names["node_modules"])
    print(f"worktree  {tree}")
    print(f"branch    {args.branch}" + (f" (new, from {args.from_ref})" if args.from_ref else ""))
    plan = backend_plan(args, ctx, config, frontend, slug, tree) if args.backend else None
    if not git_ignores(main, tree):
        print(f"note      git does not ignore {WORKTREES_DIR.as_posix()}/; add it to .gitignore, or the main "
              "checkout shows the worktree as untracked")
    if tree.exists():
        head = run(["git", "-C", str(tree), "rev-parse", "--abbrev-ref", "HEAD"], main).stdout.strip()
        if head != args.branch:
            raise WorktreeError(f"{tree} exists on branch {head or '?'}, not {args.branch}; pick another --name")
        print("present   (reused)")
    else:
        add = ["git", "-C", str(main), "worktree", "add"]
        add += ["-b", args.branch, str(tree), args.from_ref] if args.from_ref else [str(tree), args.branch]
        steps.act(add)
    for rel, what in copy_plan(main, tree, copy_list(values.get("WORKTREE_COPY_FILES"))):
        print(f"{what:<9} {rel}" + ("  (WORKTREE_COPY_FILES names it; the main checkout has none)" if what == "missing" else ""))
        if what == "copy" and not args.dry_run:
            (tree / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(main / rel, tree / rel)
    if plan is not None:
        return worktree_up_backend(args, ctx, config, frontend, slug, tree, steps, plan)
    if container_state(names["backend"], main) != "absent":
        print(f"backend   {names['backend']} (from an earlier --backend; worktree down removes it)")
    target = container_port(config["services"][frontend])
    state = container_state(names["container"], main)
    port = published_host_port(names["container"], target, main) if state == "running" and target else None
    if port is not None:
        print(f"running   {names['container']} on port {port}")
    else:
        if state != "absent":
            steps.act(["docker", "rm", "-f", names["container"]], check=False)
        low, high = port_range(values.get("WORKTREE_PORTS"))
        port = free_port(low, high)
        image = service_image(config, frontend)
        if not args.dry_run and run(["docker", "image", "inspect", image], main).returncode != 0:
            raise WorktreeError(f"image {image} is not built; run `dev_stack.py up` in the main checkout first")
        cmds = frontend_commands(config, frontend, main, tree, slug, port, values.get("PACKAGE_MANAGER"))
        create_frontend_volume(steps, cmds, names["node_modules"], slug, main)
        for cmd in cmds:
            steps.act(cmd)
        print(f"started   {names['container']} on port {port}")
    route = (values.get("FE_ROUTE_BASE") or "").strip("/")
    url = f"http://127.0.0.1:{port}/" + (f"{route}/" if route else "")
    if args.dry_run:
        print(f"would warm {url}")
        return 0
    ok, detail = wait_container(names["container"], url, args.frontend_timeout, main)
    print(f"frontend  {url}  {'ok' if ok else 'FAILED'} {detail}")
    if not ok:
        return 1
    ok, detail = warm_page(url, args.frontend_timeout)
    print(f"warm      {'ok' if ok else 'FAILED'} {detail}")
    print(f"next      dev_stack.py worktree exec {slug} -- <command> | e2e {slug} | down {slug}")
    return 0 if ok else 1


def worktree_up_backend(args: argparse.Namespace, ctx: dict, config: dict, frontend: str, slug: str,
                        tree: Path, steps: Steps, plan: dict) -> int:
    """`worktree up --backend` after the worktree and its copied files exist: migration files, ports,
    the database, the backend, its migrations and checks, then the frontend pointed at it. Nothing
    is left half done: a failing step says so and what `down` removes."""
    main, values = ctx["main"], ctx["values"]
    names = names_for(config, slug)
    backend, rel, db, policy = plan["service"], plan["rel"], plan["db"], plan["policy"]
    bsvc, fsvc = config["services"][backend], config["services"][frontend]
    dry = args.dry_run

    def failed(what: str) -> int:
        print(f"FAILED    {what} (output above); fix the code and run worktree up --backend again; "
              f"worktree down {slug} removes what was started")
        return 1

    # The database's migration history names the files git ignores, so they come from the main checkout.
    copied = present = 0
    for path in ignored_migrations(main, rel):
        if (tree / path).exists():
            present += 1
            continue
        print(f"copy      {path}  (git ignores it; the database's history names it)")
        copied += 1
        if not dry:
            (tree / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(main / path, tree / path)
    print(f"migrations {copied} copied from the main checkout, {present} present")

    fe_target, be_target = container_port(fsvc), container_port(bsvc)
    fe_state, be_state = container_state(names["container"], main), container_state(names["backend"], main)
    fe_port = published_host_port(names["container"], fe_target, main) if fe_state == "running" and fe_target else None
    be_port = published_host_port(names["backend"], be_target, main) if be_state == "running" else None
    wired = (fe_port is not None and be_port is not None
             and container_label(names["container"], BACKEND_LABEL, main) == f"{names['backend']}:{be_port}"
             and container_label(names["backend"], FRONTEND_PORT_LABEL, main) == str(fe_port))
    if not wired:
        for container, state in ((names["container"], fe_state), (names["backend"], be_state)):
            if state != "absent":
                steps.act(["docker", "rm", "-f", container], check=False)
        low, high = port_range(values.get("WORKTREE_PORTS"))
        be_port = free_port(low, high)
        fe_port = free_port(low, high, is_free=lambda p: p != be_port and port_is_free(p))
    fields = {"backend_port": str(be_port), "backend_container": names["backend"], "backend_target": str(be_target),
              "frontend_port": str(fe_port), "frontend_container": names["container"],
              "frontend_target": str(fe_target)}

    if db is None:
        print("database  shared with the main stack (--db shared): migrations are not run in the worktree")
    else:
        target, container, user = db["target"], db["container"], db["user"]
        drop = drop_database_command(container, user, target)
        if dry:
            print(f"note      not checked under --dry-run: whether database {target} exists")
        exists = not dry and database_exists(container, user, target, main)
        if args.fresh_db and (exists or dry):
            steps.act(drop)
            print(f"dropped   database {target} (--fresh-db)")
            exists = False
        if exists:
            print(f"present   database {target} (reused; worktree down drops it)")
        else:
            print(f"database  copying {db['database']} -> {target}: pg_dump and pg_restore in the main stack's "
                  f"{DB_SERVICE} container; worktree down drops the copy")
            commands, started = copy_database_commands(container, user, db["database"], target, slug), time.time()
            try:
                for cmd in commands:
                    steps.act(cmd, timeout=3600)
            except (WorktreeError, subprocess.TimeoutExpired) as exc:
                steps.act(drop, check=False)
                steps.act(commands[-1], check=False)
                raise WorktreeError(f"{exc}; the partial copy {target} was dropped")
            if not dry:
                print(f"copied    database {target} in {time.time() - started:.0f} s")

    env = dict(bsvc.get("environment") or {})
    if db is not None:
        env[db["name_env"]] = db["target"]
    env_file = read_env((main if dry else tree) / rel / ".env")
    for name, template in plan["be_rows"]:
        env[name] = expand_template(template, {**fields, "main": main_env_value(bsvc, name, env_file)},
                                    "WORKTREE_BACKEND_ENV")
        print(f"env       {backend}: {shown_env(name, env[name])}")
    if not plan["be_rows"]:
        print("note      WORKTREE_BACKEND_ENV is not filled: the worktree backend allows the origins and hosts "
              f"the main one allows; a browser call from http://localhost:{fe_port} is refused if the backend checks them")

    if wired:
        print(f"running   {names['backend']} on port {be_port}")
    else:
        for key, own, main_name in plan["volumes"]:
            if not dry and run(["docker", "volume", "inspect", own], main).returncode == 0:
                print(f"present   volume {own} (reused with its data; worktree down removes it)")
                continue
            steps.act(["docker", "volume", "create", "--label", f"ak.worktree={slug}", own])
            print(f"volume    {own} starts empty: {backend}'s {key} is the worktree's own; "
                  f"the main stack's {main_name} is not copied or touched")
        for cmd in backend_commands(config, backend, main, tree, slug, be_port, env, fe_port):
            steps.act(cmd)
        print(f"started   {names['backend']} on port {be_port}")

    # Every run, also when the backend is reused: after a model change, run `up --backend` again.
    missing = False
    if db is not None:
        if dry:
            for step in migration_steps(policy):
                print(f"would run docker exec {names['backend']} {' '.join(step)}")
        else:
            ran, missing = apply_migrations([], backend, main, policy,
                                            exec_step=lambda s: container_exec(names["backend"], s, main))
            if not ran:
                return failed(f"migrations in {names['backend']}")
    if not dry:
        url = f"http://127.0.0.1:{be_port}/{plan['health']}"
        ok, detail = wait_container(names["backend"], url, args.backend_timeout, main)
        print(f"backend   {url}  {'ok' if ok else 'FAILED'} {detail}")
        ok_db, detail = container_database_check(names["backend"], main)
        print(f"database  connection from {names['backend']}  {'ok' if ok_db else 'FAILED'} {detail}")
        if not (ok and ok_db):
            return failed(f"the backend checks of {names['backend']}")

    fe_env, changes = rewrite_env(fsvc.get("environment"),
                                  url_rewriter(host_names(config, backend), names["backend"],
                                               published_port(bsvc), be_port))
    for name, old, new in changes:
        old, new = ("***", "***") if SECRET_NAME_RE.search(name) else (old, new)
        print(f"env       {frontend}: {name} {old} -> {new}")
    for name, template in plan["fe_rows"]:
        fe_env[name] = expand_template(template, {**fields, "main": str((fsvc.get("environment") or {}).get(name) or "")},
                                       "WORKTREE_FRONTEND_ENV")
        print(f"env       {frontend}: {shown_env(name, fe_env[name])}")

    if not wired:
        image = service_image(config, frontend)
        if not dry and run(["docker", "image", "inspect", image], main).returncode != 0:
            raise WorktreeError(f"image {image} is not built; run `dev_stack.py up` in the main checkout first")
        cmds = frontend_commands(config, frontend, main, tree, slug, fe_port, values.get("PACKAGE_MANAGER"),
                                 environment=fe_env, labels={BACKEND_LABEL: f"{names['backend']}:{be_port}"})
        create_frontend_volume(steps, cmds, names["node_modules"], slug, main)
        for cmd in cmds:
            steps.act(cmd)
        print(f"started   {names['container']} on port {fe_port}")
    else:
        print(f"running   {names['container']} on port {fe_port}")
    route = (values.get("FE_ROUTE_BASE") or "").strip("/")
    url = f"http://127.0.0.1:{fe_port}/" + (f"{route}/" if route else "")
    if dry:
        print(f"would warm {url}")
        return 0
    ok, detail = wait_container(names["container"], url, args.frontend_timeout, main)
    print(f"frontend  {url}  {'ok' if ok else 'FAILED'} {detail}")
    if not ok:
        return 1
    ok, detail = warm_page(url, args.frontend_timeout)
    print(f"warm      {'ok' if ok else 'FAILED'} {detail}")
    print(f"next      dev_stack.py worktree exec {slug} [--backend] -- <command> | e2e {slug} | down {slug}")
    return 0 if ok and not missing else 1


def worktree_exec(args: argparse.Namespace, ctx: dict) -> int:
    config, frontend = worktree_config(ctx)
    names = names_for(config, args.slug)
    for item in args.env:
        if not ENV_NAME_RE.match(item.partition("=")[0]) or "=" not in item:
            raise WorktreeError(f"-e {item!r}: write NAME=VALUE")
    wanted = args.service
    if args.backend or (wanted and wanted != frontend):
        backend = backend_service(ctx, config)
        if not args.backend and wanted != backend:
            raise WorktreeError(f"service {wanted} has no container in a worktree: only {frontend}, and {backend} "
                                "with `worktree up --backend`, run there")
        container, role = names["backend"], "backend"
    else:
        container, role = names["container"], "frontend"
    cmd = ["docker", "exec"] + [a for e in args.env for a in ("-e", e)]
    cmd += (["-w", args.workdir] if args.workdir else []) + (["-u", args.user] if args.user else [])
    cmd += [container] + args.command
    if args.dry_run:
        print(f"would run {_show(cmd)}")
        return 0
    if container_state(container, ctx["main"]) != "running":
        hint = " --backend" if role == "backend" else ""
        raise WorktreeError(f"the worktree's {role} ({container}) is not running; run "
                            f"`dev_stack.py worktree up <branch> --name {args.slug}{hint}` first")
    return subprocess.run(cmd, cwd=str(ctx["main"])).returncode


def worktree_e2e(args: argparse.Namespace, ctx: dict) -> int:
    line = ctx["values"].get("FE_E2E_TEST_CMD")
    if not line:
        raise WorktreeError("FE_E2E_TEST_CMD is not filled; the e2e run repeats it")
    e2e = parse_compose_command(line)
    config, frontend = worktree_config(ctx, e2e["profiles"])
    tree = ctx["main"] / WORKTREES_DIR / args.slug
    backend = None
    own = names_for(config, args.slug)["backend"]
    if container_state(own, ctx["main"]) == "running":
        try:
            name = backend_service(ctx, config)
        except WorktreeError:
            name = None
        if name:
            bsvc = config["services"][name]
            target = container_port(bsvc)
            backend = {"hosts": host_names(config, name), "container": own, "published": published_port(bsvc),
                       "port": published_host_port(own, target, ctx["main"]) if target else None}
    cmd = e2e_commands(config, frontend, e2e, ctx["main"], tree, args.slug, args.runner, backend)
    if args.dry_run:
        print(f"would run {_show(cmd)}")
        return 0
    if container_state(names_for(config, args.slug)["container"], ctx["main"]) != "running":
        raise WorktreeError(f"the worktree's frontend is not running; run `dev_stack.py worktree up` first")
    return subprocess.run(cmd, cwd=str(ctx["main"])).returncode


def drop_worktree_database(ctx: dict, config: dict, slug: str, steps: Steps, main: Path) -> bool:
    """Drop the worktree's database copy and the test database the test runner made for it;
    True when one was left behind."""
    try:
        backend = backend_service(ctx, config)
        db = override_database(ctx["compose"], backend)
    except WorktreeError as exc:
        print(f"database  none to drop ({exc})")
        return False
    if db is None:
        print("database  none to drop (no local database)")
        return False
    target = worktree_database(db["database"], slug)
    # Django's test runner names its database `test_` + NAME, and the backend's NAME is the copy. Only
    # that exact name is dropped: PostgreSQL cuts a longer one at 63 characters, which could cut off
    # the copy's suffix and name another database.
    test_target = TEST_DB_PREFIX + target
    if steps.dry:
        steps.act(drop_database_command(DRY_DB_CONTAINER, db["user"], target))
        if len(test_target) <= PG_IDENT_MAX:
            steps.act(drop_database_command(DRY_DB_CONTAINER, db["user"], test_target))
        return False
    container = db_container(compose_command(ctx["compose"], db["override"]), main)
    if container is None:
        print(f"left      database {target}: the main stack's {DB_SERVICE} service is not running; "
              f"start it and run worktree down {slug} --keep-worktree again")
        return True
    copy = drop_database(steps, main, container, db["user"], target,
                         f"the worktree's copy; {db['database']} is untouched", say_absent=True)
    # With --db shared no copy was made and no test database exists: say nothing about it then.
    copy_known = copy != "absent"
    left = copy == "left"
    if len(test_target) > PG_IDENT_MAX:
        if copy_known:
            print(f"left      database {test_target}: the name is past {PG_IDENT_MAX} characters, so PostgreSQL "
                  "cut it and the test database's real name is not known; drop it by hand")
        return left or copy_known
    test = drop_database(steps, main, container, db["user"], test_target,
                         f"the test runner's database for the copy; {db['database']} is untouched",
                         say_absent=copy_known)
    return left or test == "left"


def drop_database(steps: Steps, cwd: Path, container: str, user: str, target: str, what: str,
                  say_absent: bool) -> str:
    """Drop one database of a worktree if it exists and say so: "absent", "removed" or "left"."""
    if not database_exists(container, user, target, cwd):
        if say_absent:
            print(f"absent    database {target}")
        return "absent"
    proc = steps.act(drop_database_command(container, user, target), check=False)
    if proc.returncode == 0:
        print(f"removed   database {target} ({what})")
        return "removed"
    print(f"left      database {target}: {((proc.stderr or proc.stdout).strip().splitlines() or ['no message'])[-1]}")
    return "left"


def remove_volume(steps: Steps, name: str) -> bool:
    """Remove one of the worktree's own volumes and say what happened; True when it was left behind."""
    proc = steps.act(["docker", "volume", "rm", name], check=False)
    if proc.returncode == 0:
        print(f"removed   {name}")
        return False
    message = ((proc.stderr or proc.stdout).strip().splitlines() or ["no message"])[-1]
    if "no such volume" in message.lower():
        print(f"absent    {name}")
        return False
    print(f"left      {name}: {message}")
    return True


def worktree_down(args: argparse.Namespace, ctx: dict) -> int:
    main = ctx["main"]
    config, _ = worktree_config(ctx)
    names = names_for(config, args.slug)
    steps = Steps(main, args.dry_run)
    # Containers first: they hold the database copy's connections.
    for container in (names["container"], names["backend"]):
        state = container_state(container, main)
        steps.act(["docker", "rm", "-f", container], check=False)
        print(f"{'removed' if state != 'absent' else 'absent':<9} {container}")
    left = False
    if args.keep_database:
        print("kept      the database copy (--keep-database)")
    else:
        left = drop_worktree_database(ctx, config, args.slug, steps, main)
    # The volumes of the worktree's own, never the main stack's: the node_modules volume and one per
    # named volume of the backend service (made by `up --backend`).
    own_volumes = [names["node_modules"]]
    try:
        own_volumes += [own for _, own in backend_volumes(config, backend_service(ctx, config), args.slug)]
    except WorktreeError:
        pass  # no backend service: it has no volumes of its own either
    for volume in own_volumes:
        left |= remove_volume(steps, volume)
    print("kept      the main stack's containers and database (never touched)")
    tree = main / WORKTREES_DIR / args.slug
    if args.keep_worktree or not tree.exists():
        return 1 if left else 0
    dirty = run(["git", "-C", str(tree), "status", "--porcelain"], main).stdout.strip()
    if dirty and not args.force:
        print(f"kept      {tree}: uncommitted changes (commit them, or --force drops them)\n{dirty}")
        return 1
    cmds = remove_tree_commands(main, tree)
    proc = steps.act(cmds[0], check=False)
    if not args.dry_run and proc.returncode != 0 and tree.exists():
        for cmd in cmds[1:]:
            steps.act(cmd, check=False)
    elif args.dry_run:
        print("          (if that fails: " + "; ".join(_show(c) for c in cmds[1:]) + ")")
    if args.dry_run or not tree.exists():
        print(f"removed   {tree}")
        return 1 if left else 0
    print(f"FAILED to remove {tree}")
    return 1


def worktree_main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="dev_stack.py worktree",
                                 description="Work on another branch in a worktree of its own, beside the main stack.")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--repo", default=".", help="any folder of the repository (the main checkout is found from it)")
    common.add_argument("--config", default=None, help="PROJECT_CONFIG.md (found under the repository when omitted)")
    common.add_argument("--compose", default=None, help="compose file, relative to the main checkout (COMPOSE_FILE when omitted)")
    common.add_argument("--dry-run", action="store_true", help="print the commands instead of running them")
    sub = ap.add_subparsers(dest="action", required=True)
    p = sub.add_parser("up", parents=[common],
                       help="add the worktree and start its frontend (and its backend with --backend)")
    p.add_argument("branch")
    p.add_argument("--name", default=None, help="the worktree's slug (the branch's last segment when omitted)")
    p.add_argument("--from", dest="from_ref", default=None, help="create the branch from this ref")
    p.add_argument("--frontend-timeout", type=int, default=900)
    p.add_argument("--backend", action="store_true",
                   help="also start a backend container of the worktree, with a copy of the development database")
    p.add_argument("--db", choices=("copy", "shared"), default="copy",
                   help="with --backend: copy the local development database (dropped by down), or share the main one")
    p.add_argument("--fresh-db", action="store_true",
                   help="with --backend --db copy: drop the worktree's copy and copy again")
    p.add_argument("--health-path", default=None,
                   help="backend path that answers when it is up (HEALTH_PATH, else health/)")
    p.add_argument("--backend-timeout", type=int, default=180)
    p = sub.add_parser("exec", parents=[common],
                       help="run a command in the worktree's frontend container, or its backend with --backend: "
                            "exec <slug> [--backend] -- <command>")
    p.add_argument("slug")
    who = p.add_mutually_exclusive_group()
    who.add_argument("--backend", action="store_true", help="run in the worktree's backend container")
    who.add_argument("--service", default=None, help="the compose service the command was written for")
    p.add_argument("-e", "--env", action="append", default=[], help="NAME=VALUE for the command")
    p.add_argument("-w", "--workdir", default=None)
    p.add_argument("-u", "--user", default=None)
    p = sub.add_parser("e2e", parents=[common], help="run FE_E2E_TEST_CMD against the worktree's frontend: e2e <slug> [-- runner args]")
    p.add_argument("slug")
    p = sub.add_parser("down", parents=[common],
                       help="remove the worktree's containers, its volume, its database copy and the worktree")
    p.add_argument("slug")
    p.add_argument("--keep-worktree", action="store_true")
    p.add_argument("--keep-database", action="store_true", help="leave the worktree's database copy")
    p.add_argument("--force", action="store_true", help="remove a worktree with uncommitted changes")
    # Everything after `--` belongs to the command, so this script's own options may come anywhere before it.
    tail: list[str] = []
    if "--" in argv:
        cut = argv.index("--")
        argv, tail = argv[:cut], argv[cut + 1:]
    args = ap.parse_args(argv)
    args.command = args.runner = tail
    if tail and args.action not in ("exec", "e2e"):
        print(f"cannot run: `{args.action}` takes nothing after `--`")
        return 2
    if args.action == "exec" and not args.command:
        print("cannot run: name the command after `--`")
        return 2
    try:
        if getattr(args, "slug", None) is not None:
            worktree_slug("", args.slug)
        ctx = worktree_context(args)
        return {"up": worktree_up, "exec": worktree_exec, "e2e": worktree_e2e, "down": worktree_down}[args.action](args, ctx)
    except WorktreeError as exc:
        print(f"cannot run: {exc}")
        return 2


# --- migrations --------------------------------------------------------------------------------

MIGRATION_POLICIES = ("owned", "per-environment", "external")
MAKE = ["python", "manage.py", "makemigrations", "--noinput"]
MIGRATE = ["python", "manage.py", "migrate", "--noinput"]
CHECK = ["python", "manage.py", "makemigrations", "--check", "--dry-run", "--noinput"]
# `makemigrations --check --dry-run` prints this header for every app with a change.
CHANGE_HEADER = "Migrations for "
SCHEMA_CHANGED = 3
SCHEMA_MOUNT = "/ak_schema_diff"
PRUNE_DIRS = SKIP_DIRS | {"site-packages", "__pycache__", "venv"}


def migrations_policy(repo: Path, given: str | None) -> str:
    """`MIGRATIONS_POLICY` of the project's PROJECT_CONFIG.md, lower-cased; `owned` when the project
    has no config or leaves the row unfilled, because committed migrations are the standard."""
    cfg = find_project_config(repo, given)
    if cfg is None:
        return "owned"
    value = config_values(cfg.read_text(encoding="utf-8", errors="replace")).get("MIGRATIONS_POLICY", "owned")
    return value.strip().lower()


def migration_steps(policy: str) -> list[list[str]]:
    """What `up` runs in the backend after the stack starts.

    `owned`: the migrations are in git, so `up` applies them and then checks that the models
    need no other - it never generates one, which would hide a migration the change forgot.
    `per-environment`: each environment generates its own, so `up` does too.
    `external`: another module owns the models; `up` only applies what is there."""
    if policy == "per-environment":
        return [MAKE, MIGRATE]
    if policy == "external":
        return [MIGRATE]
    if policy == "owned":
        return [MIGRATE, CHECK]
    return []


def step_label(step: list[str]) -> str:
    return " ".join(a for a in step[2:] if a != "--noinput")


def backend_exec(base: list[str], backend: str, step: list[str], repo: Path) -> subprocess.CompletedProcess:
    """Run a step in the backend, waiting out the seconds in which a just-started container is
    not yet running."""
    for _ in range(10):
        proc = run(base + ["exec", "-T", backend] + step, repo, timeout=600)
        if proc.returncode == 0 or "is not running" not in (proc.stderr + proc.stdout):
            break
        time.sleep(3)
    return proc


def apply_migrations(base: list[str], backend: str, repo: Path, policy: str,
                     exec_step=None) -> tuple[bool, bool]:
    """(ran, missing): `ran` is False when a step failed outright; `missing` is True when the
    `owned` check found model changes with no committed migration. Those are reported, not made.
    `exec_step(step)` runs a step somewhere else than the compose backend (a worktree's container)."""
    exec_step = exec_step or (lambda step: backend_exec(base, backend, step, repo))
    missing = False
    for step in migration_steps(policy):
        proc = exec_step(step)
        output = (proc.stdout + proc.stderr).strip()
        tail = output.splitlines()[-1:] or [""]
        if step is CHECK and proc.returncode != 0 and CHANGE_HEADER in output:
            print(f"{step_label(step)}: MISSING MIGRATIONS - the models changed and no committed migration "
                  "covers it (MIGRATIONS_POLICY owned). Nothing was generated: run `makemigrations` in the "
                  "backend and commit the files with the model change.")
            print(output[-1500:])
            missing = True
            continue
        print(f"{step_label(step)}: {'ok' if proc.returncode == 0 else 'FAILED'} {tail[0]}")
        if proc.returncode != 0:
            print(output[-1500:])
            return False, missing
    return True, missing


def default_base(root: Path) -> str:
    """The remote's default branch, else `origin/main`."""
    proc = run(["git", "rev-parse", "--abbrev-ref", "origin/HEAD"], root)
    name = proc.stdout.strip()
    return name if proc.returncode == 0 and name and name != "origin/HEAD" else "origin/main"


def migration_files(app_dir: Path) -> dict[str, float]:
    """Every `migrations/*.py` under the backend, with its modification time: the run must leave
    these exactly as they were."""
    found: dict[str, float] = {}
    for current, dirs, files in os.walk(app_dir):
        dirs[:] = [d for d in dirs if d not in PRUNE_DIRS and not d.startswith(".")]
        if Path(current).name == "migrations":
            for name in files:
                if name.endswith(".py"):
                    path = Path(current) / name
                    found[str(path)] = path.stat().st_mtime
    return found


def export_commit(root: Path, commit: str, rel: str, dest: Path) -> None:
    """The backend folder as it is in `commit`, written under `dest` at its repository path."""
    import io
    import tarfile
    cmd = ["git", "archive", "--format=tar", commit] + ([] if rel == "." else ["--", rel])
    proc = subprocess.run(cmd, cwd=str(root), capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"git archive {commit} failed: {proc.stderr.decode('utf-8', 'replace').strip()}")
    with tarfile.open(fileobj=io.BytesIO(proc.stdout)) as tar:
        try:
            tar.extractall(dest, filter="data")
        except TypeError:  # a Python without extraction filters
            tar.extractall(dest)


def copy_working_tree(root: Path, rel: str, dest: Path) -> int:
    """The backend folder as it is on disk - tracked and untracked files, without what git ignores -
    written under `dest` at its repository path. Ignored migrations stay behind."""
    proc = subprocess.run(["git", "ls-files", "-z", "-co", "--exclude-standard"] + ([] if rel == "." else ["--", rel]),
                          cwd=str(root), capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"git ls-files failed: {proc.stderr.decode('utf-8', 'replace').strip()}")
    count = 0
    for name in proc.stdout.decode("utf-8", "replace").split("\0"):
        src = root / name
        if name and src.is_file():
            (dest / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / name)
            count += 1
    return count


def seed_baseline(base_app: Path, head_app: Path) -> list[str]:
    """Copy the baseline's migrations into the head copy, into the apps the head copy still has."""
    copied = []
    for path in sorted(base_app.rglob("migrations/*.py")):
        if path.name == "__init__.py":
            continue
        rel = path.relative_to(base_app)
        if (head_app / rel).parent.is_dir():
            shutil.copy2(path, head_app / rel)
            copied.append(rel.as_posix())
    return copied


def schema_diff_runner(args: argparse.Namespace, root: Path, tmp: Path):
    """A function (folder, manage.py arguments) -> CompletedProcess: the Python of this shell with
    `--local`, else a one-off container of the backend service's image with the temporary folder
    mounted. The configuration is the main checkout's: a worktree has none of the ignored files."""
    if args.local:
        return lambda cwd, cmd: run([sys.executable, "manage.py"] + cmd, cwd, timeout=1800)
    if run(["docker", "info", "--format", "{{.ServerVersion}}"], root).returncode != 0:
        raise WorktreeError("docker is not reachable - start it, or run with --local where the backend's Python is")
    try:
        home = main_checkout(root)
    except WorktreeError:
        home = root
    cfg = find_project_config(home, args.config)
    values = config_values(cfg.read_text(encoding="utf-8", errors="replace")) if cfg else {}
    compose = find_compose(home, args.compose or values.get("COMPOSE_FILE"))
    if compose is None:
        raise WorktreeError("no compose file found; fill COMPOSE_FILE or pass --compose")
    override = compose.parent / OVERRIDE_NAME
    try:
        config = compose_config(home, [compose] + ([override] if override.is_file() else []))
    except (RuntimeError, OSError, ValueError) as exc:
        raise WorktreeError(f"cannot read the compose file ({exc})")
    backend = values.get("BACKEND_SERVICE") or services(config)[0]
    if not backend or backend not in (config.get("services") or {}):
        raise WorktreeError("no backend service: fill BACKEND_SERVICE with a service of COMPOSE_FILE")
    svc = config["services"][backend]
    image = service_image(config, backend)
    if run(["docker", "image", "inspect", image], home).returncode != 0:
        raise WorktreeError(f"image {image} is not built; run `dev_stack.py up` in the main checkout first")
    volumes = [a for v in svc.get("volumes") or [] if isinstance(v, dict) and v.get("type") == "volume"
               and v.get("source") for a in ("-v", f"{v['source']}:{v['target']}")]
    print(f"runner    {backend} of {compose.relative_to(home).as_posix()}: docker run --rm of image {image} "
          "(without the service's fixed address or its folder binds)")

    def in_container(cwd: Path, cmd: list[str]) -> subprocess.CompletedProcess:
        workdir = posixpath.join(SCHEMA_MOUNT, cwd.relative_to(tmp).as_posix())
        return run(["docker", "run", "--rm", "--network", service_networks(config, backend)[0],
                    "-v", f"{tmp}:{SCHEMA_MOUNT}", "-w", workdir] + volumes
                   + env_args(svc.get("environment")) + ["--entrypoint", "python", image, "manage.py"] + cmd,
                   home, timeout=1800)
    return in_container


def schema_diff_main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="dev_stack.py schema-diff",
        description="The schema operations a change makes, for a project whose migrations are not in git "
                    "(MIGRATIONS_POLICY per-environment). Exit 0: no schema change; 3: the operations are "
                    "printed; 2: could not run.")
    ap.add_argument("--base", default=None, help="the branch the change goes into (the remote's default branch when omitted)")
    ap.add_argument("--repo", default=".", help="any folder of the repository")
    ap.add_argument("--config", default=None, help="PROJECT_CONFIG.md (found under the repository when omitted)")
    ap.add_argument("--compose", default=None, help="compose file, relative to the repository (COMPOSE_FILE when omitted)")
    ap.add_argument("--local", action="store_true",
                    help="run manage.py with this shell's Python (inside the backend container, say) instead of docker")
    args = ap.parse_args(argv)
    import tempfile

    start = Path(args.repo).resolve()
    proc = run(["git", "rev-parse", "--show-toplevel"], start)
    if proc.returncode != 0:
        print(f"cannot run: {start} is not inside a git repository")
        return 2
    root = Path(proc.stdout.strip()).resolve()
    app_dir = django_root(root)
    if app_dir is None:
        print("cannot run: no manage.py found in the repository")
        return 2
    rel = app_dir.relative_to(root).as_posix() or "."
    ref = args.base or default_base(root)
    proc = run(["git", "merge-base", "HEAD", ref], root)
    if proc.returncode != 0:
        print(f"cannot run: no merge base of HEAD and {ref} ({(proc.stderr or proc.stdout).strip()}); fetch it, or pass --base")
        return 2
    merge_base = proc.stdout.strip()
    before = migration_files(app_dir)
    tmp = Path(tempfile.mkdtemp(prefix="ak-schema-diff-")).resolve()
    try:
        runner = schema_diff_runner(args, root, tmp)
        base_root, head_root = tmp / "base", tmp / "head"
        export_commit(root, merge_base, rel, base_root)
        copy_working_tree(root, rel, head_root)
        base_app, head_app = base_root / rel, head_root / rel
        env = app_dir / ".env"
        if not env.is_file():
            try:
                other = main_checkout(root) / rel / ".env"
            except WorktreeError:
                other = env
            if other.is_file() and other != env:
                env = other
                print(f"env       {rel}/.env from the main checkout (the worktree has none)")
        if env.is_file():
            for dest in (base_app, head_app):
                dest.mkdir(parents=True, exist_ok=True)
                shutil.copy2(env, dest / ".env")
        print(f"backend   {rel}")
        try:
            if main_checkout(root).resolve() != root:
                print(f"checkout  {root} (a worktree; its branch is measured)")
        except WorktreeError:
            pass
        print(f"baseline  migrations of {ref} at {merge_base[:12]} (merge base with HEAD)")
        proc = runner(base_app, ["makemigrations", "--noinput", "-v", "0"])
        if proc.returncode != 0:
            print((proc.stdout + proc.stderr).strip()[-2000:])
            print("cannot run: the baseline's makemigrations failed (output above)")
            return 2
        print(f"          {len(seed_baseline(base_app, head_app))} migration files copied into HEAD's copy")
        print("changes   of HEAD (the working tree) against the baseline")
        proc = runner(head_app, ["makemigrations", "--check", "--dry-run", "--noinput", "-v", "3"])
        output = (proc.stdout + proc.stderr).strip()
        if output:
            print(output)
        if proc.returncode == 0:
            print("result    no schema change")
            status = 0
        elif CHANGE_HEADER in output:
            print("result    this change alters the database schema; review the operations above")
            status = SCHEMA_CHANGED
        else:
            print("cannot run: makemigrations failed on HEAD's copy (output above)")
            status = 2
    except (WorktreeError, RuntimeError, OSError) as exc:
        print(f"cannot run: {exc}")
        status = 2
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if tmp.exists():
            print(f"note      could not remove every file of {tmp} (a container may own some); remove it by hand")
    if migration_files(app_dir) != before:
        print(f"FAILED    the migration files under {rel} changed during the run; this command must not write there")
        return 2
    return status


def default_waits(action: str) -> tuple[int, int]:
    """(backend, frontend) seconds to wait when the flags are not given: `up` waits for a build."""
    return (STATUS_WAIT, STATUS_WAIT) if action == "status" else (180, 900)


def frontend_path(values: dict[str, str]) -> str:
    """`/` or `/<FE_ROUTE_BASE>/`: a frontend served under a base path answers nothing at `/`."""
    route = (values.get("FE_ROUTE_BASE") or "").strip("/")
    return "/" + (f"{route}/" if route else "")


def main(argv: list[str] | None = None) -> int:
    # Output that is piped or redirected is block-buffered, so a check that takes minutes printed nothing.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["worktree"]:
        return worktree_main(argv[1:])
    if argv[:1] == ["schema-diff"]:
        return schema_diff_main(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 epilog="Another branch: dev_stack.py worktree up|exec|e2e|down (see worktree --help). "
                                        "A change's schema operations: dev_stack.py schema-diff [--base REF].")
    ap.add_argument("action", choices=["plan", "up", "status", "refresh", "down"])
    ap.add_argument("--repo", default=".", help="repository root")
    ap.add_argument("--compose", default=None, help="compose file, relative to --repo (detected when omitted)")
    ap.add_argument("--config", default=None,
                    help="PROJECT_CONFIG.md, for MIGRATIONS_POLICY (found under the repository when omitted)")
    ap.add_argument("--db-image", default="postgres:16-alpine")
    ap.add_argument("--db-env", default="POSTGRES_HOST,POSTGRES_PORT,POSTGRES_USER,POSTGRES_PASSWORD,POSTGRES_DB",
                    help="the backend's environment names for host, port, user, password and database")
    ap.add_argument("--health-path", default="health/", help="backend path that answers when it is up")
    ap.add_argument("--backend-timeout", type=int, default=None,
                    help=f"seconds to wait for the backend (180; {STATUS_WAIT} for status)")
    ap.add_argument("--no-warm", action="store_true",
                    help="status only: skip the frontend warm-up, keep every other check")
    ap.add_argument("--frontend-timeout", type=int, default=None,
                    help=f"seconds to wait for the frontend (900, as one that installs and builds on start takes "
                         f"minutes; {STATUS_WAIT} for status)")
    args = ap.parse_args(argv)
    if args.no_warm and args.action != "status":
        ap.error("--no-warm is for status only: up and refresh warm the frontend so the first test does not wait")
    # `status` looks at a stack that is already up: a service that does not answer is a finding, not a wait.
    default_backend, default_frontend = default_waits(args.action)
    args.backend_timeout = default_backend if args.backend_timeout is None else args.backend_timeout
    args.frontend_timeout = default_frontend if args.frontend_timeout is None else args.frontend_timeout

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
    states: dict[str, dict] | None = None
    if args.action != "down":
        if args.action in ("status", "refresh"):
            states = service_states(run(base + ["ps", "-a", "--format", "json"], repo).stdout)
        problems, notes = address_problems(config, lambda name: network_subnets(name, repo),
                                           running=running_on_network(states, repo) if states else None)
        for note in notes:
            print(f"network   note: {note}")
        if args.action == "up" and problems:
            for problem in problems:
                print(f"cannot run: {problem}")
            return 2
        # Only `up` is stopped by an address docker would refuse; plan and status say what `up` would hit.
        for problem in problems:
            print(f"network   WARNING: up would stop on this: {problem}")
    print(f"override  {override.relative_to(repo)} ({'present' if override.is_file() else 'to be written'})")
    policy = migrations_policy(repo, args.config)
    print(f"migrations {policy}: {' -> '.join(step_label(s) for s in migration_steps(policy)) or '-'}")
    if args.action == "up" and policy not in MIGRATION_POLICIES:
        print(f"cannot run: MIGRATIONS_POLICY {policy!r} - use {', '.join(MIGRATION_POLICIES)}")
        return 2
    missing = False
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
            if SUBNET_REFUSAL in (proc.stderr + proc.stdout):
                print("network   a service has a fixed address outside its network's subnet; "
                      "`dev_stack.py plan` names the service, the address and the network")
            return 1
        ran, missing = apply_migrations(base, backend, repo, policy)
        if not ran:
            return 1

    failed = missing
    expected = [n for n, s in (config.get("services") or {}).items() if not s.get("profiles")]
    expected += [DB_SERVICE] if override.is_file() and DB_SERVICE not in expected else []
    if args.action != "status" or states is None:  # up and refresh changed the containers since
        states = service_states(run(base + ["ps", "-a", "--format", "json"], repo).stdout)
    hashed = run(base + ["config", "--hash", "*"], repo)
    stale, drifted = stack_problems(expected, states, expected_hashes(hashed.stdout) if hashed.returncode == 0 else {})
    for problem in stale:
        print(f"service   {problem}")
    for warning in drifted:
        print(f"service   WARNING: {warning}")
    print(f"services  {len(expected) - len(stale)} of {len(expected)} have a container in a good state"
          + (f" ({len(drifted)} created from an earlier configuration)" if drifted else ""))
    failed |= bool(stale)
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
            cfg = find_project_config(repo, args.config)
            furl = f"http://127.0.0.1:{fport}" + frontend_path(
                config_values(cfg.read_text(encoding="utf-8", errors="replace")) if cfg else {})
            ok, detail = wait_http(furl, args.frontend_timeout)
            print(f"frontend  {furl}  {'ok' if ok else 'FAILED'} {detail}")
            failed |= not ok
            if ok and args.no_warm:
                print("warm      skipped (--no-warm)")
            elif ok:
                ok, detail = warm_page(furl, args.frontend_timeout)
                print(f"warm      {'ok' if ok else 'FAILED'} {detail}")
                failed |= not ok
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
