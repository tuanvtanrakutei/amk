---
name: bootstrap-project
description: "Set up a brand-new modernization project - copy the template documents into a target repo's docs directory, and seed Screens_Registry.md from a five-phase run's Phase 2 inventory when one exists. Trigger when the user wants to start a new Access-family modernization project, bootstrap a project, or set up the docs folder for a new subsystem before running the pipeline for the first time. Examples: \"/ak:bootstrap-project\", \"bootstrap a new project for A99\", \"set up the modernize docs for this repo\", \"seed the screens registry from the five-phase run\"."
---

# Bootstrap A New Modernization Project

Runs once, before Stage 1 ever runs for any screen. This is the one moment a wrong path
silently writes files into the wrong place, so every write here is defensive: refuse
rather than guess, and never overwrite an existing project's config.

The developer's part is a handful of replies: confirm the detected inputs, accept the
proposed configuration, accept the registry, accept the `CLAUDE.md` pointer. Everything
else — detecting, copying, substituting, checking — is this skill's. It runs the
`validate-docs` checker itself at the end (read-only) and does not run any pipeline stage.

## Step 0 — Defensive precondition

Before writing anything, check whether `{{DOCS_DIR}}/PROJECT_CONFIG.md` already exists at
the target path. If it does, **stop** and report it — this is very likely either a
repeat invocation or the wrong target path, and both call for the user's eyes, not a
silent overwrite. Do not proceed past this check on assumption.

## Step 1 — Detect the required inputs, then confirm them once

Detect each of the five values below before asking for any of them, and show them as one
table — value, and the file or search it came from — with one `ok` / `edit field=value`.
Ask only for a value nothing on disk answers. Where to look:

- `AK_RUN_DIR`: a folder holding `extraction.lock.json` (written by `sync_extraction.py`), a directory holding a `run-state.json`, or a five-phase workspace (`manifest.yaml`
  beside an `output/` holding `*_Phase2_ScreenAnalysis_*.md`) - under the repository, its parent,
  or a path the user named. A workspace built phase by phase never writes `run-state.json`; it is
  a run all the same, and Step 3 reads it. More than one found → list them and ask which; none →
  ask, as below.
- `SUBSYSTEM_CODE`, `PROJECT_NAME`, `LEGACY_VARIANT`: the five-phase workspace's `manifest.yaml`
  (its app id, name and source files) when `AK_RUN_DIR` was found; the legacy file's extension
  (`.adp`, `.mdb`, `.accdb`, a split pair) otherwise.
- The docs directory: as point 1 below.

1. **Target docs directory** — where `{{DOCS_DIR}}` will live in the target repo. Ask if
   not given, and offer `docs` at the repository root. Offer a prefixed name
   (`<project>_docs`) only when the repository already has a `docs/` of its own that is not
   this kit's: say that is the reason, so the prefix is not copied as a convention.
2. **`AK_RUN_DIR`** — the root of a five-phase `ak` run for this project, or the literal
   `n/a` if Stage 0 will be manual export per `LEGACY_EVIDENCE.md`. Ask if not detected. Do
   not guess `n/a` by default — an unanswered question is not the same as a real "no
   phase output exists yet."
3. **`PROJECT_NAME`, `SUBSYSTEM_CODE`, `LEGACY_VARIANT`** — ask if not detected. These three,
   plus the two above, are written into `PROJECT_CONFIG.md` in Step 2 and are the only ones
   the Step 4 CLAUDE.md pointer block needs; every other row is proposed in Step 2b and
   written only on the user's `ok`.

## Step 2 — Copy templates

Copy, unfilled, from `${CLAUDE_PLUGIN_ROOT}/modernize/templates/` into the target docs
directory:

| Template | Becomes |
|---|---|
| `PROJECT_CONFIG.md` | `{{DOCS_DIR}}/PROJECT_CONFIG.md` |
| `ARCHITECTURE.md` | `{{DOCS_DIR}}/ARCHITECTURE.md` |
| `Screens_Registry.md` | `{{DOCS_DIR}}/Screens_Registry.md` |
| `Known_Issues.md` | `{{DOCS_DIR}}/Known_Issues.md` |
| `Known_Issues_Archive.md` | `{{DOCS_DIR}}/Known_Issues_Archive.md` (starts empty by design) |
| `External_Dependencies.md` | `{{DOCS_DIR}}/External_Dependencies.md` (starts empty: asks of other teams) |
| `DOCS_README.md` | `{{DOCS_DIR}}/README.md` |
| `screens_README.md` | `{{DOCS_DIR}}/screens/README.md` |

A screen's documents live in one folder named by its key, `{{DOCS_DIR}}/screens/{screen_key}/`: the
contract, the tests, the evidence folder, the code review, the owner review and its assets. The stage
that first writes each file creates the folder; bootstrap creates only `screens/` and its README. The
method of each file is the plugin's template (`screen_contract.md`, `screen_tests.md`,
`screen_code_review.md`, `screen_owner_review.md`), cut into the stage cards and read from the plugin, so
a release reaches every project. `screens/README.md` holds only what is the project's own.

The project level gains two more homes, created by the scripts that write them, never by hand:
`{{DOCS_DIR}}/decisions/` (the ADRs, and `register.json`, every decision of the modernization, written
by `adr.py record`) and `{{DOCS_DIR}}/errata.json` (what a screen run measured about the legacy that
corrects the extraction, written by `errata.py record`).

**A project already in the stage-folder layout** keeps its stage READMEs, and these are the copies
`template_sync.py` compares with the plugin's (a new project does not get them):

| Template | Becomes |
|---|---|
| `Screen_plans_README.md` | `{{DOCS_DIR}}/Screen_plans/README.md` |
| `Coding_Records_README.md` | `{{DOCS_DIR}}/Coding_Records/README.md` |
| `Test_Instruction_README.md` | `{{DOCS_DIR}}/Test_Instruction/README.md` |
| `Code_Review_README.md` | `{{DOCS_DIR}}/Code_Review/README.md` |
| `Final_Acceptance_README.md` | `{{DOCS_DIR}}/Final_Acceptance/README.md` |
| `Bug_Reports_README.md` | `{{DOCS_DIR}}/Bug_Reports/README.md` |

`DOCS_README.md` is the method, the same for every project, plus the project's own sections. Right
after copying it, make it thin: `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/template_sync.py" --docs {{DOCS_DIR}} --thin`.
A thin README keeps the project's own sections and an empty "Project overrides" section and points at
the plugin's template, so a later release reaches the project instead of leaving a copy behind. On a new
project the script also lists the stage READMEs above as `missing`: that is expected, since the new
layout has none. On an existing project, run it without `--thin` first: a copy that differs from the
template is listed section by section, and whether a difference is an outdated copy or a deliberate
change is the user's call.

**Do not copy the pipeline manuals** (`MASTER_WORKFLOW.md`, `TRACEBACK_GATES.md`,
`LEGACY_EVIDENCE.md`, `BACKEND_CODING.md`, `BACKEND_TESTING.md`, `FRONTEND_CODING.md`,
`FRONTEND_TESTING.md`, `CONVENTIONS.md`, `PHASE_OUTPUT_GUIDE.md`). They ship with the plugin in
`${CLAUDE_PLUGIN_ROOT}/modernize/docs/` and every skill reads them there; their `{{...}}` keys
resolve from `PROJECT_CONFIG.md` when they are read. Earlier versions copied all nine into each
project so that an upgrade could not change the manual a half-finished screen was planned
against. A developer opening the project then saw nine kit files beside the project's own and
could not tell which were the project's to edit. The `KIT_VERSION` row is a floor, not a pin:
write the installed plugin's version (`${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json`) into
it, and pre-flight stops a screen on an older install. A newer one is used as it is; the row is
raised only when the project starts relying on something a later release added, so a release
does not become a change to every project.

A project that has to change a manual keeps its own copy in `{{DOCS_DIR}}` under the same name;
the skills read a project copy before the plugin's. A project bootstrapped before this change
holds copies it never edited: compare each with the plugin's, and with the user's ok delete
the ones that are unchanged.

Create `screens/` if it does not exist; no stage folders. Write the five values
from Step 1 (`DOCS_DIR`, `AK_RUN_DIR`, `PROJECT_NAME`, `SUBSYSTEM_CODE`, `LEGACY_VARIANT`),
and `KIT_VERSION`, directly into their own rows of `PROJECT_CONFIG.md`. The rest are proposed in Step 2b, never
written silently: this is the file whose whole job is to never contain a guess.

## Step 2b — Propose the rest of `PROJECT_CONFIG.md` from the repository

Most rows are already answered by the target repository. Read it and propose a value for
every row it answers, citing the file and line each came from:

| Rows | Where the answer usually is |
|---|---|
| `BACKEND_ROOT`, `API_PREFIX`, `USE_TZ`, `TIMEZONE`, `MODEL_BASE_CLASS`, `RESPONSE_CLASS`, `PAGINATION_CLASS`, `PERMISSION_DECORATOR` | `manage.py`, the root `urls.py`, the Django settings module, `REST_FRAMEWORK` in settings, the common base classes the existing apps import |
| `LINT_CMD`, `TEST_CMD`, `MAX_LINE_LENGTH` | `pyproject.toml` / `setup.cfg` / `tox.ini` (ruff, flake8, black, pytest), a `scripts/` folder, a `Makefile`, the CI file |
| `FRONTEND_ROOT`, `PACKAGE_MANAGER`, `FE_LINT_CMD`, `FE_UNIT_TEST_CMD`, `FE_E2E_TEST_CMD`, `FE_*_LIB`, `I18N_LIB` | `package.json` scripts and dependencies, the lock file present, `playwright.config.*`, `vite.config.*` |
| `SOURCE_ENCODING`, `EVIDENCE_*_DIR` | the five-phase workspace's `manifest.yaml` and `input/` folders |
| Modules table (§3) | the Django apps under `BACKEND_ROOT` |
| `FE_PATTERN_DOCS`, `UI_DESIGN_DOC` | Pattern and design documents already in the repository (`*PATTERNS*.md`, `UI-DESIGN.md`, `DESIGN.md`), used where they are. One the project does not have yet is created in `{{DOCS_DIR}}`, beside the documents that cite it, not at the repository root: they are the project's modernization documents, and a team that keeps that folder apart keeps them with it. No design document → offer a draft of `{{DOCS_DIR}}/UI-DESIGN.md` from `templates/UI_DESIGN_TEMPLATE.md`, filled from the frontend's theme file (its tokens), its component library configuration (`components.json` or equivalent) and the colours `{APP}_ToBe.json` carries from the legacy screens; one accept, and the draft is the project's to edit; when the Design plugin is installed, `design:design-system` can propose the tokens and the component map for that draft |
| `MIGRATIONS_POLICY` (§3) | `owned` — the standard: migrations are committed with the model change — when migration files are tracked or none exist yet; `per-environment` when `.gitignore` excludes `migrations/*.py` (each environment generates them, and `dev_stack.py up` runs `makemigrations` only then); `external` only when the owner says another module owns the models. Name the evidence (the ignore line, or a tracked migration) |
| `COMPOSE_FILE`, `BACKEND_SERVICE`, `FRONTEND_SERVICE`, `HEALTH_PATH` (§12) | `dev_stack.py plan` (below), and the root `urls.py` for the health path; `LINT_CMD` and `TEST_CMD` are then the backend's own scripts run in `BACKEND_SERVICE` (`docker compose -f <compose> exec -T <service> ./scripts/test.sh`) |

Show the proposal as one table — row, proposed value, source — then, separately, the rows
nothing on disk answers (policy rows such as `REFERENCE_DB_POLICY`,
`MISSING_MODEL_ESCALATION`, `SCHEMA_OWNED` usually are), each with the template's own example
as the suggested answer. Wait for one reply:

- `ok` — write every proposed value; the unanswered rows keep their `{{...}}`.
- `edit ROW=value ...` — change those, show the table again.
- `cancel` — write nothing from this step; the user fills the file by hand.

Never write a row the repository did not answer and the user did not give: an unfilled
`{{...}}` makes a later stage stop and ask, a wrong value makes it write to the wrong place.

**Standing permissions.** Ask once, in the same reply, for `PROJECT_CONFIG.md` §Standing
Permissions: whether an agent may capture from the legacy runtime, and start, restart and stop the
dev stack. A grant there holds for every screen. On a measured run the owner was asked such
permissions screen by screen, in the middle of a stage; a permission asked once at bootstrap
removes that wait. Write only what the user answered.

**Then resolve the copied documents.** For every row now filled, replace its `{{KEY}}` in
the documents this skill copied (not in `PROJECT_CONFIG.md`, and not in the plugin's own
templates). A key still unfilled stays as `{{KEY}}`, and Step 5's `validate-docs` run lists
it.

## Step 3 — Seed `Screens_Registry.md`

This step is the reason this skill exists rather than being five manual copy commands.
Phase 2's content is trustworthy on its own — this step only runs once its gate reads
`PUBLISHED`, meaning `ak`'s own five-phase process already QA'd it — so `screen`, `type`,
`business_purpose`, `entry_path` and `evidence_ids` are taken as given, not re-confirmed.
`screen_key`, `url_segment` and `fe_route` are mechanical derivations with no real
ambiguity once computed (`url_segment` and `fe_route` carry the screen's English name
from the screen catalogue; a row flagged `url_segment_not_english` has none, so say
so in the table the user accepts) (see the script's own docstring for exactly how). The **one**
thing left to a human is `module`: which new-system Django app a legacy screen belongs to
is an architecture decision Phase 2 cannot know, and a wrong one costs real rework once
code lands there. So this step produces one accept, covering the whole table, not one
question per row or per field.

**Before running this step**, make sure `PROJECT_CONFIG.md` section 3's Modules table is
filled — the module guess has nothing to score against otherwise, and every row falls
back to the literal `UNASSIGNED` placeholder. This is not a blocking requirement; a
bootstrap run started before the modules are decided still produces a complete, valid
registry, just one where every `module` cell reads `UNASSIGNED` until this step is
re-run.

**If `AK_RUN_DIR` is `n/a`:** skip this step entirely. Leave `Screens_Registry.md`'s
Active Screens table exactly as the template ships it — one placeholder example row plus
the empty row beneath it. Say so plainly in the final report: registry seeding did not
run, rows must be added by hand or via Agent-Assisted Registration per screen.

**Otherwise, detect:**

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/scan_phase2_inventory.py" \
  --ak-run-dir <AK_RUN_DIR> --screen-key-case {{SCREEN_KEY_CASE}} \
  --project-config <target>/{{DOCS_DIR}}/PROJECT_CONFIG.md \
  --out <target>/{{DOCS_DIR}}/bootstrap-registry-proposal.json
```

Branch on exit status:

| Exit | Meaning | Action |
|---|---|---|
| `0` | Proposal written, every row fully filled | Continue to Propose below |
| `1` | Phase 2 gate is not `PUBLISHED` yet (a run), or the Phase 2 document does not pass `$ak conformance` (a workspace) | Stop this step, do not seed. Report which gate value or failed check blocked it. This is expected mid-run, not a bug — proceed with the rest of bootstrap, seed later by re-running this step alone |
| `2` | Could not parse (neither `run-state.json` nor a workspace, missing or malformed Phase 2 document, no `F-` identifiers in the register) | Stop this step, show the stderr message, ask the user whether to fall back to manual seeding for this run rather than treating it as a hard failure of the whole skill |

**A workspace is read from its registers, not from the Phase 2 prose.** Without
`run-state.json` the script reads what the kit already wrote: the `F-` identifiers and their
production names, the reference graph (`.ak/extracted/derived-extraction.json`: which form opens
which form or report), the screen model's subform controls, the Phase 2 `Entry points` table and
the `out of scope` rows of `input/target-intent/`. It sorts every object into three lists:

| List in the JSON | What goes there | Where it is written |
|---|---|---|
| `rows` | Forms reached from an entry point; each carries the reports it `prints` and the subforms it `embeds` | Active Screens |
| `future_scope` | Forms nothing in the legacy application opens, and reports no form opens | Future Scope |
| `excluded` | Objects a recorded decision puts out of scope | nowhere - named in the Step 5 report |

The gate is `$ak conformance` on the Phase 2 document: no failed check reads `CONFORMS`, the
workspace's equivalent of `PUBLISHED`. A module is filled without a guess when exactly one §3
row's scope names the screen's object or its `F-` id; otherwise the word-overlap guess applies.

**Propose — one table, one accept.** Read the JSON at `--out` and print every row (and, from
a workspace, the `future_scope` rows and the `excluded` objects with their `reason` under it):
`priority`, `screen`, `screen_key`, `type`, `module`, `module_prefix`, `fe_route`. `type`
is shown for context only — Phase 2 lists forms and reports alike, and whether a given
legacy Report becomes its own screen in the new system is the one judgment call folded
into this same accept, not a separate question. Call out plainly, once, at the top of the
table rather than per row:

- how many rows have `module: UNASSIGNED` and therefore need a manual edit after writing;
- how many rows used the non-ASCII `screen_key` fallback (`screen_N`) and may be worth a
  more readable rename later, at no risk since nothing reads that name until Stage 1 runs
  for that screen.

Wait. Offer exactly two replies:

- `ok` — write the whole table as shown, `UNASSIGNED` cells and all. A row that needs a
  real module is now visible and grep-able in `Screens_Registry.md` itself, which is
  strictly easier to act on than a row that was never written at all.
- `cancel` — write nothing from this step; `Screens_Registry.md` keeps its template
  skeleton, same as the `n/a` path. Offer this when the user would rather fill
  `PROJECT_CONFIG.md` section 3 first and re-run than accept `UNASSIGNED` placeholders.

There is no per-row edit step here. If one row's guess is wrong, editing the Markdown
table directly afterward is exactly as fast as a chat-based edit round trip, and does not
add a third reply the human must learn.

**Apply.** On `ok`, run the same command again with
`--write-registry <target>/{{DOCS_DIR}}/Screens_Registry.md`. It writes the Active Screens and
Future Scope tables in `priority` order, `status_be` and `status_fe` both `not_started` (this is a
new project — no code exists yet, unlike Agent-Assisted Registration's on-demand case which must
check for pre-existing code), and refuses with exit `2` when either table already holds a row
that is not the template's placeholder: a registry someone has edited is not bootstrap's to
replace. Writing by script rather than by hand is the point - a hand-typed registry is where a
row went missing on the first project that seeded one. Delete
`bootstrap-registry-proposal.json` once applied — it is a working file, not a project artifact,
and leaving it invites confusion with `Screens_Registry.md` itself as the source of truth.

## Step 4 — Wire `CLAUDE.md` / `AGENTS.md`

Neither file is auto-loaded from `{{DOCS_DIR}}` — only a root `CLAUDE.md` (and, on a project
that also targets Codex, `AGENTS.md`) is loaded automatically at the start of a session. Without
a pointer there, a freshly bootstrapped project has **no** standing awareness of its own scope
boundary or where its pipeline docs live, until a skill's own trigger phrase happens to match
what the user types. This step closes that gap with the smallest write that does — a pointer,
not a copy of content that already lives elsewhere.

**Locate the target.** Both files, if they exist, sit next to the directory that contains
`{{DOCS_DIR}}` — not necessarily the repository root; a project's actual source checkout can
sit one level below its documentation/workspace root, and this skill has no way to know which
without being told. Ask if it is not obvious from context.

**Detect.** For each of `CLAUDE.md` and `AGENTS.md` at that location:

| State | Action |
|---|---|
| File does not exist | Will be **created**, containing only the block below |
| File exists, no `<!-- modernize-plugin:start -->` marker | Block will be **appended** to the end, every existing byte preserved |
| File exists, marker found | Only the text between `<!-- modernize-plugin:start -->` and `<!-- modernize-plugin:end -->` will be **replaced**; everything outside those markers is untouched |

**Propose — one preview, one accept, covering both files.** Print the exact block that will
be written, resolved from Step 1's five values:

```markdown
<!-- modernize-plugin:start -->
## {{PROJECT_NAME}} ({{SUBSYSTEM_CODE}}) — Modernization Pipeline

This subsystem is being modernized from a legacy {{LEGACY_VARIANT}} Access application via the
`ak` modernize pipeline. Entry point for all design/planning docs: `{{DOCS_DIR}}/README.md` —
read it before `MASTER_WORKFLOW.md`, the operational manual, which ships with the `ak` plugin
(`/ak:modernize-screen` reads it).

The fixed scope and architecture boundary for this subsystem are in
`{{DOCS_DIR}}/ARCHITECTURE.md` — non-negotiable, read before any cross-subsystem-adjacent
change.

When asked to implement, refresh, test, or review a screen: look it up in
`{{DOCS_DIR}}/Screens_Registry.md` first, then follow `MASTER_WORKFLOW.md`'s
Pre-Flight Check. Do not skip pre-flight even for a small change.
<!-- modernize-plugin:end -->
```

State plainly, per file, which of the three actions above will happen. This is the one accept
in this skill with the highest stakes of anything it writes — `CLAUDE.md`/`AGENTS.md` color
every future session in the repo, not just this one project, so a wrong pointer is far more
expensive to leave unnoticed than a wrong `Screens_Registry.md` row.

Wait. Offer exactly two replies, same shape as Step 3:

- `ok` — write to both files as previewed (create, append, or update-in-place, per file, as
  detected above).
- `cancel` — write nothing from this step. Note in Step 5's report that the project has no
  automatic pointer yet, and that Agent-Assisted Registration and the skills' own trigger
  phrases remain the only discovery paths until this step is re-run.

**If only one of the two files exists** (commonly `CLAUDE.md` without `AGENTS.md`, or vice
versa), still only touch the one(s) that exist or are being created — do not invent a
Codex-specific file for a project that has never used one, and do not skip `AGENTS.md` if it
already exists just because this step's primary audience is Claude Code. A project's own
`AGENTS.md`, if present, may already declare its own sync rule with `CLAUDE.md` (as this
project's real instance does — "whenever CLAUDE.md is changed, update this AGENTS.md file in
the same turn"); writing the identical block to both honors that rule rather than requiring
the user to notice and repeat it.

## Step 4b — Bring the stack up

A project whose documents are in place and whose code has never run has not been set up.
The first project bootstrapped without this step had no database it could reach, and its
test suite, written for the Linux container, failed on the Windows host before a test body
ran; nothing could be checked until a database was assembled by hand.

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/dev_stack.py" plan --repo <target>
```

It names the compose file, the backend and frontend services, their ports and the external
networks. Propose `COMPOSE_FILE`, `BACKEND_SERVICE`, `FRONTEND_SERVICE` and `HEALTH_PATH` from it
(Step 2b's table), and `DEV_DB`: `local-container` unless the user says the developer's machine
reaches the database named in the backend's `.env`. One accept, then:

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/dev_stack.py" up --repo <target> --compose {{COMPOSE_FILE}} --health-path {{HEALTH_PATH}}
```

With `local-container` it writes `docker-compose.override.yml` beside the compose file: a
PostgreSQL service with its own volume, and the backend's database settings pointed at it. It
refuses (exit `2`) when git would track that file - it holds the local password - so propose the
`.gitignore` line first if it is missing. It then creates the external networks, builds and
starts, makes and applies migrations, and waits for `HEALTH_PATH` and the frontend's page.

| Exit | Action |
|---|---|
| `0` | The stack is up; Step 5 runs the commands in it |
| `1` | A build, migration or check failed: show the output. A failure in the project's own code is reported, not fixed by bootstrap |
| `2` | Docker is not reachable, or the override is not ignored: name the one thing the user does, and re-run |

The project's compose file and scripts are not edited. `dev_stack.py down` stops the stack and
keeps the database volume.

## Step 5 — Report

State plainly, in one place:

- Which files were copied and where.
- Whether registry seeding ran, and if so, how many rows were written to Active Screens and
  to Future Scope, which objects were excluded and by which decision, how many read
  `module: UNASSIGNED`, and how many used the non-ASCII `screen_key` fallback (name them
  — do not just give a count).
- Whether `CLAUDE.md`/`AGENTS.md` were created, appended to, updated, or left untouched
  (`cancel`), per file.
- The `validate-docs` result and the `PROJECT_CONFIG.md` Validation Checklist, **brought to
  clean, not handed over**. A project whose first report listed two dangling issue
  references, two modules with no app and four commands nobody had run was "bootstrapped"
  and could not start Stage 1. Bootstrap is finished when both are clean, or when every item
  left is one only the user can clear:
  - Run `validate_docs.py` as the `validate-docs` skill does (it reads only; it also checks
    the readable checklist items: each §3 module has a directory, each evidence directory
    exists and holds a file, the registry has a row). Then fix what bootstrap owns, each kind
    with one accept: a key or reference in a document it copied; a code comment citing another
    subsystem's issue without naming it - qualify it (`A98 Known_Issues.md #14`), the shape
    the checker reads as provenance rather than a missing row; a §3 module with no directory -
    create the Django app (`__init__.py`, `apps.py`, an empty `urls.py`, `migrations/__init__.py`),
    add it to `INSTALLED_APPS` and mount it under `API_PREFIX` at its §3 prefix, which is the
    shape every later stage writes into.
  - A row the template marks **Required** is never left `n/a` (`checklist-required-na`): a
    project was bootstrapped with `FE_E2E_TEST_CMD` `n/a` because Playwright was installed with
    no config, and every screen's Stage 4b would have ended blocked. When the runner is a
    dependency but its config is missing, offer, with one accept, a minimal config: the test
    directory, the frontend's URL from the stack (Step 4b), and a JUnit reporter; then fill the
    command as it runs in the frontend service. A runner that is not installed is the user's
    decision: name it as the blocker, do not add a dependency. When the frontend image cannot
    run the runner's browsers (Playwright's do not run on Alpine), propose a compose service on
    the runner's official image at the installed version, behind a profile, on the stack's
    network; its command uses `run --rm --no-deps`, because a `run` without it recreates the
    running services from the named compose file alone and drops the development override
    Step 4b wrote (the backend lost its local database that way).
  - Run `LINT_CMD`, `TEST_CMD`, `FE_LINT_CMD` and `FE_E2E_TEST_CMD` once each, in the stack
    Step 4b brought up. With no test written yet, run the end-to-end command with its runner's
    no-tests flag (Playwright: `--pass-with-no-tests`); "no tests found" proves the runner and
    its config load. A command that cannot start because its container is
    down is Step 4b's to fix. Do not install dependencies on the host into a folder a compose
    service mounts: a host `node_modules` in a mounted `frontend/` made the container's
    `pnpm install` fail with `EACCES`, and a host virtual environment is ignored by the
    container anyway. What only the user can do (start Docker Desktop, provide a password) is
    named as the blocker. A command that runs and fails on the project's own code is reported with its
    output, not fixed by bootstrap.
  - Run `validate_docs.py` again. Report every item as passed, fixed, or blocked with what
    unblocks it, and the report's path. The report is a run's output, not a project document:
    propose `validate-docs-report.md` for `.gitignore`.
- The one next action, as a line to paste: the rows still unfilled if any, otherwise
  `/ak:modernize-screen <first screen by priority>`.
- Whether the docs directory would be sent to a Docker build. If the repository has a
  Dockerfile or a compose file whose build context contains the docs directory, and its
  `.dockerignore` does not leave the directory out, say so: git ignoring the directory does
  not keep it out of an image, and its `input/` holds the customer's data. Suggest the
  `.dockerignore` line; do not edit the file, it belongs to the project.

## Do not

- Do not write a `PROJECT_CONFIG.md` row from a guess. A value comes from a file on disk
  that you cite, or from the user; anything else stays `{{...}}`.
- Do not overwrite an existing `PROJECT_CONFIG.md`. Step 0 exists precisely so this
  never becomes an agent judgment call under time pressure.
- Do not silently pick a module for an `UNASSIGNED` row. Writing the sentinel is
  automation; guessing quietly and calling it certain is not — the whole reason `module`
  is the one field routed through an accept is that a wrong one is expensive once code
  lands there.
- Do not run any pipeline stage as part of bootstrap. Bootstrap ends at a
  registry ready for Stage 1, not at Stage 1 itself.
- Do not treat `scan_phase2_inventory.py` exit status 1 as an error. It is the expected
  outcome for an `n/a` project or a run still mid-flight.
- Do not write to `CLAUDE.md`/`AGENTS.md` outside the `<!-- modernize-plugin:start -->` /
  `<!-- modernize-plugin:end -->` markers. Everything outside them may be hand-written
  project content (dev commands, environment variables, architecture notes) that has
  nothing to do with this plugin — the marker pair exists precisely so this skill never has
  to read, understand, or risk the rest of the file to make its one edit.
- Do not restate `ARCHITECTURE.md`'s actual rules or `{{DOCS_DIR}}/README.md`'s doc map
  inside the `CLAUDE.md` block. Point at them instead. A second copy of either is a second
  place to go stale the moment the original is edited.
