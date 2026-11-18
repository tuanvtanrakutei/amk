---
name: dev-stack
description: "Bring a modernization project's Docker stack up, check it, or stop it - backend, frontend and a local development database, with migrations applied. Trigger when the user wants to start, run, check or stop the project locally, or a check needs the stack. Examples: \"/ak:dev-stack up\", \"/ak:dev-stack status\", \"start the dev stack\", \"is the backend up\", \"stop the containers\"."
---

# Dev Stack

Run `dev_stack.py` against the repository the user is in. It reads the rows of
`PROJECT_CONFIG.md` §12 (`COMPOSE_FILE`, `HEALTH_PATH`) when the project has them, and detects
the compose file otherwise.

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/dev_stack.py" <action> --repo . [--compose <COMPOSE_FILE>] [--health-path <HEALTH_PATH>]
```

| Request | Action |
|---|---|
| start, run, bring up, "is it working" on a stack that is down | `up` |
| check, status, "is the backend up" | `status` |
| the frontend serves old code, or frontend code was edited since the stack started | `refresh` (restarts the frontend, then checks again) |
| stop, shut down | `down` (the database volume is kept) |
| "what would it do" | `plan` |
| "what does this change do to the schema", reviewing a change under `MIGRATIONS_POLICY: per-environment` | `schema-diff --base <target branch>` |
| work on, test or check another branch | `worktree up <branch> [--backend]`, then `worktree exec <slug> [--backend] -- <command>`, `worktree e2e <slug>`, `worktree down <slug>` |

Another branch never gets a branch switch of the shared checkout: other sessions work in it.
`worktree up` adds `.claude/worktrees/<slug>`, copies the ignored files `WORKTREE_COPY_FILES` lists,
and starts that worktree's own warmed frontend on a free port of `WORKTREE_PORTS`; it needs the main
stack's images built (`up` first). Without `--backend` it shares the main stack's backend. With `--backend`
it also starts a backend container with the worktree's code, gives it a copy of the local database and its own empty volumes (both removed by
`worktree down`; `--db shared` to use the main database), copies the git-ignored migration files from the main
checkout, runs `MIGRATIONS_POLICY`'s steps there, and points the frontend at it. It stops, before creating
anything, when the frontend cannot be pointed at it: fill `WORKTREE_FRONTEND_ENV`. Ask before the first
`--backend` on a project whose §Standing Permissions has no `yes` for a worktree's containers and database
copy. Add `--dry-run` to see the commands first.

`up` creates the external networks the compose file expects and, on a project whose `DEV_DB` is
`local-container` (or that has no `PROJECT_CONFIG.md` yet), writes a gitignored
`docker-compose.override.yml` with a local PostgreSQL. It then builds, starts and applies
migrations as `MIGRATIONS_POLICY` says: `owned` (the default) runs `migrate`, then
`makemigrations --check`, and reports a model change that has no committed migration without
generating one (`missing migrations`, exit 1: the coder commits the migration); `per-environment`
runs `makemigrations`, then `migrate`; `external` runs `migrate` only. It waits for the backend's
health path and the frontend's page. A frontend that
installs and builds on start takes minutes the first time: run `up` in the background and report
when it ends.

`up` stops before it creates anything when a service has a fixed address its network cannot hold
(`cannot run: service ... has the fixed address ...`): report the command the message gives; the
kit never picks a subnet. `status` fails when a service has no container or has stopped with an
error; a running container made from an earlier configuration or image, or a fixed address `up`
would refuse, is only a warning. `status` waits 30 s for a service, `up` much longer.

`up`, `status` and `refresh` end by warming the frontend: they request its page and what the page
imports, so the dev server compiles them now and the first browser test does not time out inside
`page.goto`. A `warm FAILED HTTP 5xx for <file>` is a compile error in that file: report it.
`status --no-warm` skips only that warm-up (it can take minutes after a code change) and keeps every
other check and the exit codes; a stage runs it before a lint or test command.

`schema-diff` shows what a change does to the schema when migrations are not in git: it
generates the migrations of the merge base of `HEAD` and `--base` in a temporary copy, copies
them into a temporary copy of `HEAD`'s backend, and prints `makemigrations --check --dry-run -v 3`
there. Exit `0`: no schema change; exit `3`: the operations are printed - put them in the code
review. It runs in a one-off container of `BACKEND_SERVICE`'s image (`docker run --rm`, without the
service's fixed address, so it runs beside the started stack), or with `--local` with the Python of
the shell it runs in. Run it in a worktree, or with `--repo <worktree>`, to measure that branch. It
never writes into the project's own backend folders.

On Windows in Git Bash, prefix a `docker exec` or `docker compose exec` command that carries a
container path (or `/dev/null`) with `MSYS_NO_PATHCONV=1`; the shell otherwise rewrites the path
before docker sees it.

Report what the script printed: each service's URL and whether it answered. On exit `2`, name the
one thing the user has to do (start Docker Desktop, add the override to `.gitignore`). On exit `1`,
show the failing output; a failure in the project's own code is reported, not fixed here.

Never pass `-v` to `down` and never delete the database volume unless the user asks for that by
name: it holds the migrated schema and anything the developer entered.
