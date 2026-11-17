# PROJECT_CONFIG

> **Fill every `{{...}}` before running the pipeline.** This file is the single source of all project-specific values. Generic pipeline documents reference these as placeholders and resolve them by reading this file at pre-flight.
>
> If a value genuinely does not apply, write `n/a` and one clause explaining why. Do not delete the row — a missing row and an intentionally-absent value look identical to an agent, and it will stop to ask.
>
> A row whose notes start with **Required** does not take `n/a`: a stage cannot run without it, and `validate-docs` reports it (`checklist-required-na`). Set the thing up instead.

Copy this file to your project's documentation root. Keep it under version control.

## 1. Project Identity

| Key | Value | Notes |
|---|---|---|
| `PROJECT_NAME` | `{{PROJECT_NAME}}` | Human-readable, e.g. "Legacy Replacement — Order Receiving" |
| `SUBSYSTEM_CODE` | `{{SUBSYSTEM_CODE}}` | Short code used in paths and identifiers, e.g. `A99` |
| `DOCS_DIR` | `{{DOCS_DIR}}` | Where per-screen artifacts live: `docs`, or `<project>_docs` only if the repository already has a `docs/` of its own. Keep it out of any Docker build context (`.dockerignore`) |
| `KIT_VERSION` | `{{KIT_VERSION}}` | The **lowest** `ak` plugin version this project runs on, not a pin: the pipeline manuals are read from the installed plugin, so a newer install is used as it is. Pre-flight stops on an older one. Raise it only when the project starts depending on something a release added, not on every release |
| `SCREEN_NAME_LANG` | `{{SCREEN_NAME_LANG}}` | Language of screen names used as filenames, e.g. `ja`, `en` |

## 2. Legacy Source

| Key | Value | Notes |
|---|---|---|
| `LEGACY_VARIANT` | `{{LEGACY_VARIANT}}` | One of: `adp`, `mdb`, `accdb`, `split-mdb`, `split-accdb`. Drives evidence taxonomy — see `LEGACY_EVIDENCE.md`. |
| `LEGACY_FE_FILE` | `{{LEGACY_FE_FILE}}` | Front-end file name, e.g. `ORDERS_FE.adp` |
| `LEGACY_DATA_FILE` | `{{LEGACY_DATA_FILE}}` | Data file for split designs; `n/a` for `adp` (data lives in SQL Server) |
| `LEGACY_DB_ENGINE` | `{{LEGACY_DB_ENGINE}}` | `sqlserver`, `jet`, or `ace` |
| `LEGACY_DB_SCRIPT` | `{{LEGACY_DB_SCRIPT}}` | Path to exported DDL, e.g. `{{DOCS_DIR}}/schema.sql`, or `n/a` |
| `SOURCE_ENCODING` | `{{SOURCE_ENCODING}}` | Codepage of exported VBA/text, e.g. `cp932` for Japanese, `cp1252` for Western European |

### Evidence Directories

| Key | Value | Contains |
|---|---|---|
| `EVIDENCE_CODE_DIR` | `{{EVIDENCE_CODE_DIR}}` | Exported forms, reports, VBA modules |
| `EVIDENCE_UI_DIR` | `{{EVIDENCE_UI_DIR}}` | Screenshots of the legacy UI |
| `EVIDENCE_OUTPUT_DIR` | `{{EVIDENCE_OUTPUT_DIR}}` | Legacy report output samples (PDF, Excel, text) |
| `EVIDENCE_INTERVIEW_DIR` | `{{EVIDENCE_INTERVIEW_DIR}}` | Recorded answers from named people, dated - the only class besides a document that can carry a claim about meaning, usage or intent. `n/a` if none have been recorded, which is the honest value on a project that has only exports |
| `EVIDENCE_DOCUMENT_DIR` | `{{EVIDENCE_DOCUMENT_DIR}}` | Business documents supplied for this application - operation manuals, data dictionaries, screen lists. `n/a` if none |
| `AK_RUN_DIR` | `{{AK_RUN_DIR}}` | **Required** (Stage 1 is computed from it; with `n/a` pre-flight stops until the extraction has run). Root of a five-phase analysis run (contains `run-state.json`, or is a workspace with `manifest.yaml` and `output/`, and `Evidence.json` / `TraceabilityMatrix.csv` if the enriched tier was produced), or the folder `sync_extraction.py` wrote inside this repository (`extraction/`, with `extraction.lock.json`) when the developers do not all have the workspace: a copy of only what this pipeline reads, with digests, never a copy of the workspace's whole `output/`; or `n/a` if Stage 0 was manual export per `LEGACY_EVIDENCE.md` §6 |

## 3. Target Backend

Fixed stack: Django + Django REST Framework + PostgreSQL.

| Key | Value | Notes |
|---|---|---|
| `BACKEND_ROOT` | `{{BACKEND_ROOT}}` | **Required.** e.g. `backend/order_receiving` |
| `API_PREFIX` | `{{API_PREFIX}}` | **Required.** e.g. `/api/v1/a99/` — every endpoint mounts under this |
| `TABLE_MAP_DOC` | `{{TABLE_MAP_DOC}}` | Legacy-to-new table/field mapping document |
| `LINT_CMD` | `{{LINT_CMD}}` | **Required** (closes Stage 3a). Exact command, run where the backend runs, e.g. `docker compose -f <compose> exec -T <backend service> ./scripts/lint.sh` (section 12) |
| `TEST_CMD` | `{{TEST_CMD}}` | **Required** (closes Stage 4a). Exact command, e.g. `docker compose -f <compose> exec -T <backend service> ./scripts/test.sh <module_path>`. A suite written for the Linux container is run in it: on a Windows host pytest can fail before a test body runs |
| `MIGRATIONS_POLICY` | `{{MIGRATIONS_POLICY}}` | `owned` (the default: the coder generates migrations and commits them in the same change as the model), `per-environment` (migration files are git-ignored and generated on each environment; `dev_stack.py schema-diff` shows a change's schema operations) or `external` (models and migrations belong to another module — do not create) |

### Modules

One row per Django app that owns screens. The pipeline uses `module` for parallelism partitioning and code placement.

| module | url prefix (after `API_PREFIX`) | owns |
|---|---|---|
| `{{MODULE_1}}` | `{{MODULE_1_PREFIX}}` | `{{MODULE_1_SCOPE}}` |
| `{{MODULE_2}}` | `{{MODULE_2_PREFIX}}` | `{{MODULE_2_SCOPE}}` |

### Shared Backend Components

| Key | Value | Notes |
|---|---|---|
| `RESPONSE_CLASS` | `{{RESPONSE_CLASS}}` | Standard API response wrapper, e.g. `{{DJANGO_PROJECT}}.utils.response.ApiResponse` |
| `PAGINATION_CLASS` | `{{PAGINATION_CLASS}}` | Default list pagination, e.g. `{{DJANGO_PROJECT}}.utils.paginations.CursorPagination` |
| `MODEL_BASE_CLASS` | `{{MODEL_BASE_CLASS}}` | Base class master models inherit, or `n/a` |
| `PERMISSION_DECORATOR` | `{{PERMISSION_DECORATOR}}` | e.g. `{{DJANGO_PROJECT}}.permissions.require_permission`, or `n/a` |
| `PERMISSION_CODE_ENUM` | `{{PERMISSION_CODE_ENUM}}` | Where permission codes are defined, or `n/a` |

## 4. Target Frontend

| Key | Value | Notes |
|---|---|---|
| `FRONTEND_ROOT` | `{{FRONTEND_ROOT}}` | **Required.** e.g. `frontend/src` |
| `FE_ROUTE_BASE` | `{{FE_ROUTE_BASE}}` | e.g. `/a99` |
| `FE_PAGE_DIR` | `{{FE_PAGE_DIR}}` | Route-level components, e.g. `{{FRONTEND_ROOT}}/pages` |
| `FE_API_DIR` | `{{FE_API_DIR}}` | Typed API client modules |
| `FE_TYPES_DIR` | `{{FE_TYPES_DIR}}` | Shared TypeScript types |
| `FE_STATE_LIB` | `{{FE_STATE_LIB}}` | e.g. `Zustand` |
| `FE_QUERY_LIB` | `{{FE_QUERY_LIB}}` | e.g. `TanStack Query` |
| `FE_FORM_LIB` | `{{FE_FORM_LIB}}` | e.g. `react-hook-form + Zod` |
| `FE_STYLE_LIB` | `{{FE_STYLE_LIB}}` | e.g. `Tailwind CSS` |
| `PACKAGE_MANAGER` | `{{PACKAGE_MANAGER}}` | e.g. `pnpm`, `npm`, `yarn`. `FRONTEND_CODING.md` §15.2 tells the agent to run every frontend command through this one, so a project that leaves it unanswered gets whichever manager the agent happens to reach for — and a second lock file |
| `FE_LINT_CMD` | `{{FE_LINT_CMD}}` | **Required** (closes Stage 3b). Run where the frontend runs, e.g. `docker compose -f <compose> exec -T <frontend service> npm run lint` (section 12) |
| `FE_UNIT_TEST_CMD` | `{{FE_UNIT_TEST_CMD}}` | e.g. `npm run test`, or `n/a` |
| `FE_E2E_TEST_CMD` | `{{FE_E2E_TEST_CMD}}` | **Required** (closes Stage 4b). Run where the frontend runs, e.g. `docker compose -f <compose> exec -T <frontend service> pnpm run test:e2e`. With the runner installed but no config, bootstrap offers a minimal one |
| `FE_E2E_SPEC` | `n/a` | Optional. Where one screen's e2e spec is, relative to the repository root, with `{screen_key}` in it (or `{module}`, `{url_segment}`; `*` within a name, `**` across folders), e.g. `frontend/e2e/{screen_key}.spec.ts`. With it, Stage 4b runs the screen's own spec and the specs `screen_specs.py` selects from the changed paths, and the whole suite only when shared code changed; `n/a` runs the whole suite every round. A screen whose spec is not at this path selects the whole suite. Or give each screen's spec and owned paths in the registry columns `e2e_spec` and `owns` |
| `FE_E2E_SPEC_ARGS` | `append` | How spec paths reach the runner: `append` (after `FE_E2E_TEST_CMD`, as `pnpm run`, `yarn` and `npx playwright test` take them), `after --` (as `npm run` needs), or `n/a` (the command takes none; the whole suite runs). Paths are relative to the folder holding the spec folder's nearest `package.json` |
| `FE_E2E_SELECTS_NONE` | `n/a` | Optional. Files that only register a screen (a router, a constants index) and select no spec when they change; comma separated, relative to the repository root; a trailing `/` names a folder, `*` a pattern. Anything else no module owns selects the whole suite |
| `I18N_LIB` | `{{I18N_LIB}}` | e.g. `i18next`, or `n/a` if single-language |
| `FE_PATTERN_DOCS` | `{{FE_PATTERN_DOCS}}` | Project-owned documents holding **concrete** frontend patterns — component choices, hook names, file layout, message-constant organization. `FRONTEND_CODING.md` states principles and defers to these for specifics. Paths relative to the repository root; a new one goes in `DOCS_DIR`, starting from `templates/FRONTEND_UI_PATTERNS_TEMPLATE.md` and `templates/FRONTEND_API_PATTERNS_TEMPLATE.md`. Write `n/a` if none exist yet, and expect component choices to vary between screens until they do |
| `UI_DESIGN_DOC` | `{{UI_DESIGN_DOC}}` | The project's document of what a screen **looks like**: theme tokens, the legacy colours that carry a meaning and their replacement, tables and pagination, the legacy control to component map. Path relative to the repository root, e.g. `docs/UI-DESIGN.md` (a new one goes in `DOCS_DIR`; an existing one stays where it is); start from `templates/UI_DESIGN_TEMPLATE.md`. `plan-screen` and `code-screen` read it; without it every screen chooses its own look |
| `FE_REFERENCE_SCREEN` | `{{FE_REFERENCE_SCREEN}}` | A screen whose implementation is a good worked example of the project's form or table pattern, for a developer to copy from. `n/a` until one is nominated; the first screen Stage 5 approves offers itself |

## 5. Database

| Key | Value | Notes |
|---|---|---|
| `SCHEMA_OWNED` | `{{SCHEMA_OWNED}}` | Schema this subsystem writes to |
| `SCHEMAS_READONLY` | `{{SCHEMAS_READONLY}}` | Schemas readable but never written, or `n/a` |
| `USE_TZ` | `{{USE_TZ}}` | `true` or `false` — decides naive vs aware datetimes |
| `TIMEZONE` | `{{TIMEZONE}}` | e.g. `Asia/Tokyo` |
| `PK_STRATEGY` | `{{PK_STRATEGY}}` | e.g. auto-increment `id`, business codes as separate unique indexed fields |

## 6. Naming Conventions

| Key | Value | Notes |
|---|---|---|
| `CODE_FIELD_SUFFIX` | `{{CODE_FIELD_SUFFIX}}` | e.g. `_cd` for business codes |
| `BOOL_FIELD_SUFFIX` | `{{BOOL_FIELD_SUFFIX}}` | e.g. `_flg` |
| `TIME_FIELD_SUFFIX` | `{{TIME_FIELD_SUFFIX}}` | e.g. `_time` |
| `MAX_LINE_LENGTH` | `{{MAX_LINE_LENGTH}}` | e.g. `120` |
| `VERBOSE_NAME_LANG` | `{{VERBOSE_NAME_LANG}}` | Language for model `verbose_name` |
| `HELP_TEXT_LANG` | `{{HELP_TEXT_LANG}}` | Language for `help_text` |

## 7. File Interface Rules

| Key | Value | Notes |
|---|---|---|
| `FILE_ENCODING_OUT` | `{{FILE_ENCODING_OUT}}` | Encoding for generated files, e.g. `UTF-8` |
| `EXCEL_FORMAT` | `{{EXCEL_FORMAT}}` | Target Excel format, e.g. `.xlsx` only |
| `EXCEL_LIB` | `{{EXCEL_LIB}}` | e.g. `openpyxl` |
| `PDF_LIB` | `{{PDF_LIB}}` | Library already in dependencies, or `n/a` |
| `PRESERVED_FORMATS` | `{{PRESERVED_FORMATS}}` | Formats kept as-is from legacy, e.g. `.csv, .txt, .dat, .zip` |
| `FILE_SHARE_ACCESS` | `{{FILE_SHARE_ACCESS}}` | How the app reads network files, e.g. `SMB via smbprotocol`, or `n/a` |

## 8. QA Handoff Artifacts

| Key | Value | Notes |
|---|---|---|
| `API_COLLECTION_DIR` | `{{API_COLLECTION_DIR}}` | Where API-client examples live per screen, or `n/a` |
| `SCREEN_KEY_CASE` | `{{SCREEN_KEY_CASE}}` | Case convention for `screen_key`, e.g. `snake_case` |
| `REFERENCE_DB_POLICY` | `{{REFERENCE_DB_POLICY}}` | e.g. read-only probes only; mutate the test database exclusively |

## 9. Cross-Subsystem Rules

Fill only if this subsystem coexists with others sharing a database or model layer. Otherwise mark `n/a`.

| Key | Value | Notes |
|---|---|---|
| `MODEL_OWNERSHIP` | `{{MODEL_OWNERSHIP}}` | Which modules may define models; what this subsystem must import instead of define |
| `INTEGRATION_MODULE` | `{{INTEGRATION_MODULE}}` | Module holding read-only foreign references, or `n/a` |
| `MISSING_MODEL_ESCALATION` | `{{MISSING_MODEL_ESCALATION}}` | What to do when a needed model exists nowhere — who decides, how it is tracked |

## 10. Rule Document Names

The pipeline references these four documents by placeholder so a project may name them however it likes. The three rule documents default to the manuals the `ak` plugin ships in `modernize/docs/`; a file of the same name under `DOCS_DIR` is the project's own version and is read instead. `ARCHITECTURE_DOC` is always the project's, under `DOCS_DIR`.

| Key | Value | Default if you have no preference |
|---|---|---|
| `BACKEND_RULES_DOC` | `{{BACKEND_RULES_DOC}}` | `BACKEND_CODING.md` |
| `FRONTEND_RULES_DOC` | `{{FRONTEND_RULES_DOC}}` | `FRONTEND_CODING.md` |
| `CONVENTIONS_DOC` | `{{CONVENTIONS_DOC}}` | `CONVENTIONS.md` |
| `ARCHITECTURE_DOC` | `{{ARCHITECTURE_DOC}}` | `ARCHITECTURE.md` |

## 11. Document Map

Fixed names — these are not configurable, because the pipeline documents reference each other directly. A manual marked *plugin* ships with the installed `ak` plugin; a file of the same name under `DOCS_DIR` overrides it.

| Purpose | Path |
|---|---|
| Pipeline orchestrator | `MASTER_WORKFLOW.md` (plugin) |
| Coverage gate specification | `TRACEBACK_GATES.md` (plugin) |
| Legacy evidence taxonomy | `LEGACY_EVIDENCE.md` (plugin) |
| Screen registry | `{{DOCS_DIR}}/Screens_Registry.md` |
| Cross-screen issue log | `{{DOCS_DIR}}/Known_Issues.md` |
| Asks of other teams or systems | `{{DOCS_DIR}}/External_Dependencies.md` |
| Backend coding rules | `{{BACKEND_RULES_DOC}}` (plugin, unless the project keeps its own) |
| Frontend coding rules | `{{FRONTEND_RULES_DOC}}` (plugin, unless the project keeps its own) |
| Code style conventions | `{{CONVENTIONS_DOC}}` (plugin, unless the project keeps its own) |
| Architecture constraints | `{{DOCS_DIR}}/{{ARCHITECTURE_DOC}}` |
| Per-screen artifacts | `{{DOCS_DIR}}/screens/<screen_key>/` (`contract.md`, `tests.md`, `evidence/`, `code-review.md`, `owner-review.md`, `assets/`) |
| Decision register | `{{DOCS_DIR}}/decisions/register.json` |
| Corrections to the extraction | `{{DOCS_DIR}}/errata.json` |

## 12. Development Stack

The stack every stage builds against and every check runs in. `dev_stack.py` (bootstrap Step 4b, pre-flight step 9) reads these rows.

| Key | Value | Notes |
|---|---|---|
| `COMPOSE_FILE` | `{{COMPOSE_FILE}}` | Compose file, relative to the repository root, e.g. `.docker/docker-compose.yml` |
| `BACKEND_SERVICE` | `{{BACKEND_SERVICE}}` | Compose service running the backend; `LINT_CMD` and `TEST_CMD` execute in it |
| `FRONTEND_SERVICE` | `{{FRONTEND_SERVICE}}` | Compose service serving the frontend, or `n/a` |
| `DEV_DB` | `{{DEV_DB}}` | `local-container`: `dev_stack.py` writes a gitignored `docker-compose.override.yml` beside the compose file with a PostgreSQL service and points the backend at it. `external`: the backend's `.env` names a database the developer's machine can reach. With `local-container`, a command that starts or stops a service names both files (`-f <compose> -f <override>`); `dev_stack.py status` prints it and checks the database connection itself |
| `HEALTH_PATH` | `{{HEALTH_PATH}}` | Backend path that answers once it is up, e.g. `health/` |
| `WORKTREE_COPY_FILES` | `n/a` | Optional. Git-ignored files a worktree needs, comma separated, relative to the repository root, e.g. `frontend/.env, backend/.env`. `dev_stack.py worktree up` copies each one the worktree lacks from the main checkout: git checks out tracked files only, and a worktree without its `.env` loaded no rows. Paths outside the repository are refused |
| `WORKTREE_PORTS` | `3100-3299` | Optional. Host ports `dev_stack.py worktree up` picks from, the first free one per container, for that worktree's own frontend container (and its backend container with `--backend`). Keep it clear of the ports the compose file publishes |
| `WORKTREE_FRONTEND_ENV` | `n/a` | Optional. For `dev_stack.py worktree up --backend`: environment the worktree's frontend gets so it calls the worktree's backend, as `NAME=value`, separated by `;`, e.g. `VITE_API_URL=http://localhost:{backend_port}/api`. Needed when the frontend's API address is not an environment value of `FRONTEND_SERVICE` naming the backend service (those are rewritten without it). Placeholders: `{backend_port}`, `{backend_container}`, `{backend_target}`, `{frontend_port}`, `{frontend_container}`, `{frontend_target}`, `{main}` (the variable's value in the main stack) |
| `WORKTREE_BACKEND_ENV` | `n/a` | Optional. For `worktree up --backend`: environment the worktree's backend gets, in the same form, e.g. `CORS_ALLOWED_ORIGINS={main},http://localhost:{frontend_port}; ALLOWED_HOSTS={main},{backend_container}`. Without it the worktree backend allows only the origins and hosts the main one allows |

## 13. Review Queue

Optional: the value below is a working default. `review_queue.py` reads it.

| Key | Value | Notes |
|---|---|---|
| `REVIEW_DUE_DAYS` | `erratum=5, decision=3, plan approval=5, test sign-off=5, review=5, issue=5, external=10` | Days a person has, per review-queue kind, counted from the date the source records (an erratum's `created_at`, a dependency's `Sent on`, a pending answer's `Asked on`, an issue row's `Date`). A `Due` date in the source overrides it, and stands even without a start date. Without either, an item gets no due date. A kind left out takes the default shown here; `n/a` turns the defaults off, leaving only explicit `Due` dates |

## 14. Standing Permissions

Actions with an effect outside the repository, granted once for the project instead of asked per screen. A question asked in the middle of a stage gets a fast answer, not a considered one, and the run waits for it; a permission is a decision about the project, not about a screen. A stage that needs one reads its row: `yes` → go on; `no`, or the row absent → stop that screen and ask once, then write the answer here.

| Action | Granted | By | Date | Limits |
|---|---|---|---|---|
| Capture from the legacy runtime (run the legacy application or its engine to save screenshots and outputs for parity) | {{fill: yes or no}} | {{fill: name}} | {{fill: YYYY-MM-DD}} | e.g. read-only queries; the reference copy only, never the live file |
| Start, restart and stop the development stack (`dev_stack.py up`, `refresh`, `down`) | {{fill: yes or no}} | {{fill: name}} | {{fill: YYYY-MM-DD}} | e.g. only the containers of `COMPOSE_FILE` |
| Start and remove a worktree's own containers (`dev_stack.py worktree up`, `worktree down`), and with `--backend` copy the development database into a new database and drop that copy, and create and remove the backend's own empty volumes | {{fill: yes or no}} | {{fill: name}} | {{fill: YYYY-MM-DD}} | Only containers named `<project>-wt-*` and `<project>-wtbe-*`, volumes named `<project>-wt-<slug>-*` and `<project>-wtbe-<slug>_*`, and databases ending `_wt_<slug>`, which includes the copy's test database (`test_<database>_wt_<slug>`) |

## Validation Checklist

Before the first pipeline run, confirm:

- [ ] No `{{...}}` placeholder remains unfilled (or is explicitly `n/a` with a reason).
- [ ] `LEGACY_VARIANT` matches the actual files you have.
- [ ] `dev_stack.py up` brings the stack up: images build, migrations apply, `HEALTH_PATH` and the frontend answer.
- [ ] `LINT_CMD` and `TEST_CMD` run successfully in `BACKEND_SERVICE`.
- [ ] `FE_E2E_TEST_CMD` runs (even if it reports "no tests found").
- [ ] Every module listed in §3 exists as a directory under `BACKEND_ROOT`.
- [ ] Evidence directories in §2 exist and contain at least one file.
- [ ] `Screens_Registry.md` has at least one screen row.
- [ ] §14 says, for each standing permission, `yes` or `no`, with who granted it.
