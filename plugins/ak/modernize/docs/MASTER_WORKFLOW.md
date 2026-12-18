# Master Workflow — Modernize One Screen End-To-End

> **Layer 1 document.** Project-independent. Every project-specific value appears as `{{PLACEHOLDER}}` and is resolved by reading `PROJECT_CONFIG.md` at pre-flight. Never hard-code a project value into this file.

This document is the orchestrator for turning legacy Access evidence into a reviewed backend and frontend implementation of one screen.

When the user asks to implement a screen, the agent reads this file, resolves placeholders from `PROJECT_CONFIG.md`, and runs the stages below in order with coverage gates between them.

<!-- card: none -->
## Contents

- [The Pipeline](#the-pipeline)
  - [Stages, Artifacts And Closing Gates](#stages-artifacts-and-closing-gates)
  - [Stage 1 Is Computed, Not Written](#stage-1-is-computed-not-written)
  - [No Owner Question During A Stage](#no-owner-question-during-a-stage)
  - [Errata](#errata)
- [Stage 0 — Legacy Analysis (External To This Pipeline)](#stage-0-legacy-analysis-external-to-this-pipeline)
- [Run Modes](#run-modes)
  - [Backfill Rules](#backfill-rules)
- [Pre-Flight Check](#pre-flight-check)
  - [Concurrent Activity Soft-Lock](#concurrent-activity-soft-lock)
  - [Agent-Assisted Registration](#agent-assisted-registration)
- [Parallelism Rules](#parallelism-rules)
  - [Rule 1 — Batch independent reads within a stage](#rule-1-batch-independent-reads-within-a-stage)
  - [Rule 2 — Do not parallelize across stages within one screen](#rule-2-do-not-parallelize-across-stages-within-one-screen)
  - [Rule 3 — Parallelize across screens only when modules differ](#rule-3-parallelize-across-screens-only-when-modules-differ)
  - [Rule 4 — Sub-task parallelism inside stages 4 and 5](#rule-4-sub-task-parallelism-inside-stages-4-and-5)
- [Update Gates For Registry And Issue Log](#update-gates-for-registry-and-issue-log)
- [Traceback Gates](#traceback-gates)
- [Master Agent Prompt](#master-agent-prompt)
- [Owner Review](#owner-review)
- [How To Invoke](#how-to-invoke)
- [Multi-Screen Batch](#multi-screen-batch)
- [Stage Inputs And Outputs](#stage-inputs-and-outputs)
- [Failure Handling](#failure-handling)
- [Idempotency](#idempotency)
- [Loop Handling](#loop-handling)
- [Abort And Cleanup](#abort-and-cleanup)
- [Cross-Subsystem Model Coordination](#cross-subsystem-model-coordination)
- [Scope Boundaries](#scope-boundaries)
- [Folder Map](#folder-map)

<!-- /card -->
<!-- card: pre orch -->
## The Pipeline

```mermaid
flowchart LR
    S0["Stage 0<br/>Legacy Analysis<br/>(external)"] --> S1["Stage 1<br/>Scope<br/>(computed)"]
    S1 --> G1{{"G1<br/>Evidence"}}
    G1 --> S2["Stage 2<br/>Screen plan<br/>BE + FE contract"]
    S2 --> G2{{"G2<br/>Rules"}}
    G2 --> S3a["3a Backend<br/>coding"]
    G2 --> S3b["3b Frontend<br/>coding"]
    S3a --> G3{{"G3<br/>API + UI"}}
    S3b --> G3
    G3 --> S4a["4a Backend<br/>test"]
    G3 --> S4b["4b Frontend<br/>test"]
    S4a --> G4{{"G4<br/>Verification"}}
    S4b --> G4
    G4 --> S5["Stage 5<br/>Review"]
    S5 -->|blocker| S3a
    S5 -->|approved| OR{"Owner review<br/>(the owner decides)"}
    OR -->|changes to the look| S3b
    OR -->|other changes| S3a
    OR -->|accept| DONE["Ready to merge"]
```

3a beside 3b needs a frozen backend contract, and 4a beside 4b needs both coding stages closed (Rule 2). Decisions a stage takes on the way are recorded and go on (§No Owner Question During A Stage); the owner answers them all at once, after Stage 5.

<!-- /card -->
<!-- card: pre s1 s2 s3a s3b s4a s4b s5 orch -->
### Stages, Artifacts And Closing Gates

A screen's artifacts live in one folder, `{{DOCS_DIR}}/screens/{screen_key}/`, each file named for what it does (§Folder Map). Scripts find them through `screen_paths.py`, never by joining folder names.

| Stage | Output artifact | Closing gate |
|---|---|---|
| 0. Legacy analysis | populated evidence directories, optional screen inventory | Evidence sufficiency rule (`LEGACY_EVIDENCE.md` §7) |
| 1. Scope (computed) | none: `screen_scope.py` and `screen_decisions.py` report what the screen has to cover and what is undecided | **G1 Evidence Coverage**, computed |
| 2. Contract | the screen's contract (`screens/{screen_key}/contract.md`): backend **and** frontend contract, mapping, gap matrix, and the §4.7 look defaults, each a recorded decision | **G2 Rule Coverage** + both contracts defined, gap matrix populated |
| 3a. Backend coding | code under `{{BACKEND_ROOT}}`; a deviation from the contract recorded as a decision | `{{LINT_CMD}}` passes |
| 3b. Frontend coding | code under `{{FRONTEND_ROOT}}`, built to the §4.7 defaults; a deviation recorded as a decision | `{{FE_LINT_CMD}}` passes |
| — | the coding facts (`screens/{screen_key}/evidence/coding.json`), written by `screen_record.py --write --only coding` | **G3 Implementation Coverage** (API + UI) |
| 4a. Backend test | the screen's tests (`screens/{screen_key}/tests.md`) §3, the result files in its evidence folder, each parity difference recorded as a decision | Backend tests green, or blocker recorded with rerun command |
| 4b. Frontend test | the tests §4, E2E results, every visible state screenshotted in the e2e container and the round recorded in `evidence/ui-states.json` | Frontend tests green, or blocker recorded with rerun command |
| — | — | **G4 Verification Evidence**, computed |
| 5. Review | the screen's code review (`screens/{screen_key}/code-review.md`; earlier iterations in `code-review.history.md`) | Verdict `approved` or `approved with follow-ups`; traceability rows closed |
| Owner review (the parent; the owner decides) | the owner's page (`screens/{screen_key}/owner-review.md`), generated; the answer in `owner-review.json` | `FINAL: accept`; a list of changes goes back as one batch (§Owner Review) |

**Check the stack before a lint or test command.** Before a stage runs `{{LINT_CMD}}`, `{{TEST_CMD}}`, `{{FE_LINT_CMD}}` or `{{FE_E2E_TEST_CMD}}`, it runs `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/dev_stack.py" status --no-warm --repo . --compose {{COMPOSE_FILE}} --health-path {{HEALTH_PATH}}` (from a worktree, `--repo` is the main checkout: the worktree's database copy lives in that stack's database container); on a non-zero exit it stops, reports the stack as down with the lines `status` printed, and does not report lint or tests as failed.

A defect found at any stage is a `Known_Issues.md` row, returned to the parent as an intended row. There is no per-screen bug report: across four screens of a live project that folder was never used.

**Test runs before review** — a reviewer needs test evidence to judge legacy parity. Reviewing on red tests is not reviewing.

**Review is separate from acceptance.** Stage 5 answers "is this correct?"; the owner review answers "do we take it?" Those questions have different owners, and merging them produces a reviewer who either rubber-stamps business risk or blocks sound code over a business preference. The owner review is not a second technical pass: its page is generated from the files, and no agent writes it.

**Facts are generated, decisions are registered, and prose is written only where there is reasoning.** A track status, a test count, a rule's state, a G4 finding, a canary, parity and the files changed are measured by scripts: `screen_record.py` writes them into marked blocks of the tests and into the coding facts, and `--check` reports a block that no longer matches its inputs. A choice is an entry of the decision register (`decisions/register.json`), and a measured legacy fact the extraction lacks is an erratum (`errata.json`). Prose cites a block or an id and never restates it. On two measured runs the costliest gaps were stale prose: after one decision a parent corrected seven places by hand, and the reviewer still found three more.

**The contract holds no implementation status.** What is built is a fact of the code and the evidence, so nothing in the contract goes stale after 4a, 4b or a fix round, and no stage refreshes it. A project on an earlier release refreshed the plan after every test stage; that step is gone with the status it kept current.

**Coverage gates** catch drift between stages. Full specification in `TRACEBACK_GATES.md`.

<!-- /card -->
<!-- card: pre s1 s2 s3a s3b s4a s4b s5 orch -->
### No Owner Question During A Stage

On a measured run the owner was asked six question sets while one screen was built: the look questions, the parity differences (two more rounds to explain the first), a print size, the UI sign-off and the acceptance. The sign-off was answered `accepted` without the sheet being opened. On a later screen the owner took the default of every question that had one. A question asked in the middle of other work gets a fast answer, not a considered one, and the run waits for it. So the owner is involved twice, and never during a stage:

- **Before a run, once per kind of screen**, through the `owner-review` skill: the decisions whose wrong default would rerun 3a to 5, such as the write and validation rules of the first entry screen.
- **After Stage 5, once per screen**: the owner review (§Owner Review).

Every other question becomes a decision with a stated default. The stage applies the default, records it, and goes on:

| Met at | Recorded as | With |
|---|---|---|
| Stage 2: a look question (§4.7 of the contract) or a business question with a default | `adr.py record --kind default` | `--if-wrong` (what changes if the default is wrong) and `--cost` (the stages that rerun if it changes); the contract row cites the id |
| 3a or 3b: a deviation from the contract | `adr.py record --kind deviation` | the reason in one sentence; the contract is not edited to match the code |
| 4a or 4b: a difference from the legacy output | `adr.py record --kind difference` | its cause in one plain sentence (for an order difference: "same rows, other order"), and the parity case file as `--evidence` |
| Any stage: a choice for the new system that fits none of these | `adr.py record --kind design` | the screens it applies to |

The full command is `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/adr.py" record --docs {{DOCS_DIR}} --id D-{screen_key}-<n> --question "..." --answer "..." --kind <kind> --screens {screen_key}`, plus the options above. An id already in the register is refused. A screen key in the id keeps two screens from picking the same number.

- **Who writes the register.** `decisions/register.json` is one file. A stage agent running alone records its own decisions. While two stage agents of one screen run at once (3a beside 3b, 4a beside 4b), or in a batch group, each returns its `adr.py record` commands in its handoff and the parent runs them, as it writes the registry and issue rows. The same rule holds for `errata.py record`.
- **A deferred item or a defect is not a decision.** It is a `Known_Issues.md` row. A legacy fact is not a decision either: it is an erratum (§Errata).
- **A blocker with no safe default** stops that screen only. In a batch the other screens go on, as a group agent already does on a HIGH gate finding.
- **Permissions are granted once.** An action with an effect outside the repository (capturing from the legacy runtime, starting, restarting or stopping the development stack) is granted in `PROJECT_CONFIG.md` §Standing Permissions, not asked per screen. A stage that needs one reads its row: `yes`, go on; `no` or no row, stop that screen and ask once, then write the answer there.
- **A gate finding is not an owner question.** A HIGH gate finding still prompts `examine` / `defer` / `cancel` (`TRACEBACK_GATES.md`): it asks whoever runs the pipeline about the pipeline, not the owner about the business.

<!-- /card -->
<!-- card: pre s1 s2 s3a s3b s4a s4b s5 orch -->
### Errata

The extraction describes the legacy system as it was believed before any screen was built. A screen run measures it: the query a list really runs, the order rows really come in, what the legacy runtime prints. On a live project an extraction decision said two list screens sort by store code, then product code. The screen runs measured that the query has no ORDER BY and no product column, that the order is date, code, then name in Shift_JIS order, and that names differing only in case, width, kana or trailing spaces are grouped. That measurement lived only in the screens' plans, and the next planner read the extraction first.

- **Record.** A stage that measures or proves a legacy fact that contradicts or extends an extraction document, register or decision records it: `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/errata.py" record --docs {{DOCS_DIR}} --id ERR-{screen_key}-<n> --screen {screen_key} --extraction-id <the id it corrects> --believed "..." --measured "..." --evidence <the case file, the capture>`, plus `--patch '<json>'` when the correction is one the registers can take by script (an evidence item to add, a question to close). The row lands in `{{DOCS_DIR}}/errata.json` as `proposed`; an id already there is refused. The workspace may sit on a shared drive or another machine, so the project's own docs folder is where it is written.
- **Only the legacy.** A choice for the new system is a decision (§No Owner Question During A Stage), not an erratum.
- **Cite, do not restate.** The contract's legacy baseline (§2) cites extraction ids for what the extraction already holds, and writes out only what is new, each new fact with its errata id.
- **Read before planning.** Pre-flight lists the rows accepted and not yet applied, so a planner never plans from a superseded fact.
- **Answer and apply.** The owner agrees or disagrees with each row of the screen on the owner review page. After the answers are read back, the parent runs `errata.py apply --docs {{DOCS_DIR}} --ak {{AK_RUN_DIR}}`: an accepted row that carries a patch is applied to the extraction's registers by script, with no model, and the phase documents' generated blocks are rebuilt. A row with no patch, or a kind the registers cannot take, stays `accepted` and is reported as needing a person to change the text. Where the workspace cannot be written, the row stays `accepted` too, and pre-flight goes on warning about it.

<!-- /card -->
<!-- card: pre s1 orch -->
### Stage 1 Is Computed, Not Written

**Stage 1 is computed, not written.** It used to be a business-flow document an agent wrote per screen, and gate G1 measured that copy against the evidence. Everything it held already exists in the extraction: workflows are `TraceabilityMatrix.csv` rows, business rules are `BR-` entries in the identifier register, legacy defects are risks that each carry a Mitigation, and what is undecided is the decision queue. A second narrative could only drift from them. `screen_scope.py` computes the scope instead (a rule or risk belongs to a screen when it cites an evidence item one of the screen's traceability rows cites: exact, and a superset by design), and what the old "Legacy versus new system" section held is the screen's risks with their dispositions, decided by the decider rather than written by an agent. Nothing reads `Business_flows/`: a project that has files there keeps them as history, and a new project does not create the folder.

The scope report always carries a cross-cutting line: rules and risks linked to this screen only through evidence most screens cite, so the evidence cannot say whether they belong here (`Cross-cutting: 0` when there are none). The plan cites one only if it applies. If one plainly belongs to this screen (or to another), say so to the user, who places it with `$ak decisions --place <id>=<F-id> --by <name>`; never place it for them.

Stage 1 needs the extraction's registers. A project whose Stage 0 was manual export (`{{AK_RUN_DIR}}` is `n/a`) has none to compute from, so pre-flight stops and reports it; run the extraction first.

<!-- /card -->
<!-- card: pre s1 -->
## Stage 0 — Legacy Analysis (External To This Pipeline)

Stage 0 is not performed by **this pipeline** — Stages 1-5 below never run extraction, and running
them is always the user's own, separate decision from running Stage 0. It ships in the same
package as the five-phase investigation (`ak`), and the two are **independently invokable**:
running the five phases does not automatically continue into Stage 1, and this pipeline never
triggers Stage 0 on its own. Manual export, per `LEGACY_EVIDENCE.md`, remains equally valid — the
handoff contract below does not assume `ak` produced the evidence.

The pipeline consumes whatever Stage 0 produced, provided it satisfies the handoff contract in `LEGACY_EVIDENCE.md` §6: files present in the declared evidence directories, anchorable by line or page, matchable to a screen, encoding known. `LEGACY_EVIDENCE.md` §6.1 describes the enriched form this contract takes when `ak`'s five-phase output is the producer.

At pre-flight the agent verifies the contract is satisfied for the target screen. It does **not** attempt extraction itself, and does not check whether Stage 0 has been run recently or at all beyond what the contract requires — that determination belongs to whoever decided to start Stage 1. If evidence is missing, it stops and reports which objects are absent.

<!-- /card -->
<!-- card: pre s2 s3a s3b s4a s4b s5 -->
## Run Modes

A screen has **two independent implementation tracks** — backend and frontend — and they are frequently at different maturity. Mode is therefore resolved per track, not per screen.

| Mode | Trigger | What the coding stage does |
|---|---|---|
| **Greenfield** | Track status is `not_started` | Write new code |
| **Backfill** | Track status is `implemented` or `partial` — code exists but this pipeline has not verified it | **Write no code.** Record where the existing code departs from the contract, each as a decision of kind `deviation` or an issue row. Do not write new code unless the user explicitly asks. |
| **Refresh** | Track status is `verified` and the user asked to refresh | Reconcile each artifact against current code; rewrite only what is stale |

Status drives the mode directly, which is why the registry distinguishes `implemented` (code exists, unverified) from `verified` (Stage 5 approved). See `Screens_Registry.md` §Status Vocabulary.

Three modes are resolved at pre-flight:

- `doc_mode` — governs Stage 2. Derived from whether the screen's contract (`screens/{screen_key}/contract.md`) exists and is current.
- `be_mode` — governs Stages 3a and 4a. Derived from `status_be` in `Screens_Registry.md` plus whether backend code for the screen exists.
- `fe_mode` — governs Stages 3b and 4b. Derived from `status_fe` plus whether frontend code for the screen exists.

Two real states worth naming. `be_mode: Backfill, fe_mode: Greenfield` — backend shipped earlier, frontend not started. `be_mode: Refresh, fe_mode: Backfill` — backend already verified by this pipeline while the frontend has code that has never been gated, which is the normal state when frontend work is brought into scope after the backend. The agent announces all three modes in one line before Stage 1.

<!-- /card -->
<!-- card: s3a s3b s5 -->
### Backfill Rules

- Stage 3a and 3b check existing code against the contract and write no code: a departure is a decision of kind `deviation` (kept on purpose) or an issue row (to fix), and the parent writes the coding facts. If the stage produces code changes without an explicit user request, reject them and re-run the stage without them.
- If a lint command fails on files **not touched in this change**, record it in `Known_Issues.md` as a tooling issue rather than blocking the stage. The Stage 5 reviewer decides merge impact.
- G3 in Backfill is usually a no-op for the affected track, because the code already exists. That is expected, not a sign the gate did nothing.

<!-- /card -->
<!-- card: pre -->
## Pre-Flight Check

Run once per screen, before Stage 1. These reads are independent — batch them into a single tool-call message.

1. **Read `PROJECT_CONFIG.md`** and resolve every placeholder used below. If any required value is an unfilled `{{...}}`, stop and ask the user to complete it.
   - **Check the installed plugin against `{{KIT_VERSION}}`, the lowest version this project runs on** (`version` in `${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json`). This manual and its siblings are read from the installed plugin, not from a copy in the project, so a plugin update changes them for every screen at once. Equal or newer → name the installed version in the pre-flight line and go on; do not offer to raise `KIT_VERSION`, which would turn every release into a project change. Older → **stop**: the project relies on something that install lacks; name both versions and the update command (`claude plugin update ak@access-modernization-kit`, then restart the agent). A screen whose contract already exists keeps that contract; Stage 1 of a new screen follows the installed manual. The coding facts (`evidence/coding.json`, written by `screen_record.py --write --only coding`) name the installed version, which is how a screen's kit is traced.
2. **Look up the screen in `Screens_Registry.md`.** Resolve `screen_key`, `module`, url segment, `status_be`, `status_fe`.
   - Row exists under active screens → use as-is.
   - Row exists under future scope → promote it to active, statuses stay `not_started`.
   - Row absent → run **Agent-Assisted Registration** below.
3. **Determine `doc_mode`, `be_mode`, `fe_mode`** and announce them.
4. **Grep `Known_Issues.md`** for the screen name and module. List every row with status `open` or `in_progress`. Pay particular attention to `traceability` rows from prior gate runs — they affect coverage decisions in this run. If any row is a blocker, stop and ask.
5. **Verify evidence.** If `{{AK_RUN_DIR}}` is not `n/a`, read `{{AK_RUN_DIR}}/run-state.json` → `phase_gates` for this screen's module before judging anything by hand:
   - `phase2` is not `PUBLISHED` → stop. This pipeline reads its content, so a work-in-progress or rejected one is not something to plan a screen from.
   - `phase4` or `phase5` is `PENDING` or `REJECTED` → stop. A phase somebody started and has not finished is not a readiness signal.
   - `phase4` or `phase5` is `NOT_REQUESTED` → **proceed.** The project declared in `outputs.phases` that it does not produce that document, and this pipeline reads neither one's content (§6.4). Say so in the pre-flight line: a screen planned without phase 5 must not read the same as one planned with it.
   - `phase6`, in a run-state written before Phase 6 was retired → ignore it, whatever it says. No document is produced for it any more.
   - Otherwise `PUBLISHED` → proceed. If the enriched artifacts (`Evidence.json`, `TraceabilityMatrix.csv`, `<bundle_id>/phase-readiness.json`, `<bundle_id>/coverage.json`) are present, prefer them per `LEGACY_EVIDENCE.md` §6.1; if only `phase_gates` is present, that alone satisfies this step.
   - State in the pre-flight announcement which tier was used — `phase_gates` only, or enriched. A screen that silently used the weaker signal must not read the same as one that used the stronger.
   - `{{AK_RUN_DIR}}` holds `extraction.lock.json` → it is the copy `sync_extraction.py` made of what this pipeline reads, for a repository whose developers do not have the investigation workspace. Its `phases` verdicts are the gate, read as above (`PUBLISHED`, `REJECTED`, `NOT_REQUESTED`); say `lock` as the tier. When the workspace the lock names is reachable, run `sync_extraction.py --check` first: a copy that no longer matches the workspace stops pre-flight until it is synced, because planning from a stale register is planning from an answer that may have changed.
   - No `run-state.json`, and `{{AK_RUN_DIR}}` is a workspace built phase by phase (`manifest.yaml` beside `output/`) → that workspace's gate is `$ak conformance --outputs {{AK_RUN_DIR}}/output` (run as `python "${CLAUDE_PLUGIN_ROOT}/scripts/ak.py" conformance --outputs {{AK_RUN_DIR}}/output`): a phase document with a failed check is the `REJECTED` above, one that passes is `PUBLISHED`, and a phase with no document is `NOT_REQUESTED`. Say `conformance` as the tier in the pre-flight line.

   If `{{AK_RUN_DIR}}` is `n/a`, Stage 0 was manual export: verify per `LEGACY_EVIDENCE.md` for `{{LEGACY_VARIANT}}` — at minimum the sufficiency rule in §7. Stage 1 is computed from the extraction's `*_Identifiers.json` and `*_TraceabilityMatrix.csv`, which a manual export does not have: **stop** and say so. `screen_scope.py` exits `2` for the same reason when either file is absent from a directory that is not `n/a`.
6. **Verify the table mapping** at `{{TABLE_MAP_DOC}}` covers the tables and fields this screen needs. If not, stop and ask for it to be extended.
7. **Re-read the coding rule documents** — `{{BACKEND_RULES_DOC}}`, `{{FRONTEND_RULES_DOC}}`, `{{CONVENTIONS_DOC}}` — before any coding stage.
8. **Read what the extraction left undecided about this screen.** If `{{AK_RUN_DIR}}` is not `n/a` and holds a `*_DecisionQueue.json` (written by `$ak decisions`), run `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_decisions.py" --queue {{AK_RUN_DIR}} --screen "<the registry's screen value, verbatim>"`. The queue lists every open question, unknown and risk with what it blocks and what the pipeline proceeds on meanwhile; the script says which of them name this screen, directly (its `F-` identifier, taken from the queue and the identifier register), through a workflow in `TraceabilityMatrix.csv`, or through a table the screen's workflow steps name in their `data_target`, by exact name and never by a guess (`LEGACY_EVIDENCE.md` §6.3). It finds the queue in `{{AK_RUN_DIR}}`, one level below it, or in a workspace's `output/registers/`.
   - Exit `1` → **stop.** An item with no default names this very screen, so its plan cannot be finalised; report each item, who can answer it, and wait. This is the same stop as a blocker row in `Known_Issues.md` (step 4). Waiting is not the only way on: if the user decides to plan before the answer arrives, they record what to proceed on with `$ak decisions --assume <id> --that <assumption> --if-wrong <what changes> --by <name>`, and pre-flight is re-run. Never write that assumption for them: what to assume is a decision, and the `if_wrong` is what the eventual answer is checked against.
   - Exit `0` → **proceed**, and say in the pre-flight line how many items proceed on a default and how many block a workflow or a table this screen is a step of. Plan on those defaults and write each into the gap matrix as an `open` row that cites the item id (`screen_contract.md` §6).
   - The report's last line counts the open items that name no screen at all, a risk's disposition among them. Those are not shown to any screen from here; do not read an empty list as "nothing is open".
   - No queue present → say so in the pre-flight line. A screen planned without it must not read the same as one planned with it, which is the rule step 5 already applies to the evidence tier.
9. **The stack is up.** Run `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/dev_stack.py" status --repo . --compose {{COMPOSE_FILE}} --health-path {{HEALTH_PATH}}`. Every closing gate below runs `{{LINT_CMD}}` and `{{TEST_CMD}}` in `{{BACKEND_SERVICE}}`, and Stage 4's browser checks need `{{FRONTEND_SERVICE}}` serving.
   - Exit `1` → run the same command with `up`; with `{{DEV_DB}}` = `local-container` that also starts the local database and applies the migrations. Proceed when it exits `0`. Starting, restarting and stopping the stack is granted once in `PROJECT_CONFIG.md` §Standing Permissions; when that row is not `yes`, stop and ask once, and write the answer there (§No Owner Question During A Stage).
   - Exit `2` → **stop**: docker is not reachable, or the override it would write is not ignored by git. Name the one thing the user has to do.
   - Run `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/repo_hygiene.py" --repo .`: a finding `ak-not-ignored` stops the screen. `.ak/` holds the UI sheets, the batch folders and the locks, and one `git add .` commits them.
   - `status` also requests the frontend's page and what it imports, so the dev server has compiled them before the first browser test; a module that does not compile is reported here, not as a timeout inside a test. When frontend code was edited on the host since the stack started, run the same command with `refresh`, which restarts the frontend and checks again: a dev server on a bind mount can go on serving the code it first compiled.
10. **Read the errata not yet applied.** Run `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/errata.py" list --docs {{DOCS_DIR}} --state accepted`. A row the owner accepted and `errata.py apply` has not yet written into the extraction is a correction the extraction's documents do not show yet: warn in the pre-flight line with each row's id and the extraction id it corrects, and hand the rows to the planner, who reads them before the documents they correct (§Errata). No `errata.json` → say so; it is not a stop.

<!-- /card -->
<!-- card: s3a s3b orch -->
### Concurrent Activity Soft-Lock

Before the first write in Stage 3a or 3b, check whether a human or another agent is working on the same area. There is no true lock; this is a git-activity check.

```bash
git log --since="24 hours ago" --name-only -- {{BACKEND_ROOT}}
git status --short {{BACKEND_ROOT}}
```

| Signal | Action |
|---|---|
| No recent commits, working tree clean for the target path | Proceed |
| Uncommitted changes exist under the target path | Stop. Report the dirty paths. Ask whether to abort, stash, or include that work |
| Recent commits by another author | Warn with the commit list, note the latest SHA for cleanup, ask for confirmation |
| Another batch run is active on the same module | Stop. The parent agent should have queued this; coordinate manually |

Repeat the check with `{{FRONTEND_ROOT}}` before Stage 3b.

### Another Branch Runs In A Worktree Of Its Own

The checkout the run started in stays on its branch. Work on another branch (a fix on a merged
screen, a second screen's branch, a branch a brief names) runs in a worktree of its own, never in a
branch switch: two sessions that switched the shared checkout changed files under each other's
edits and test runs.

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/dev_stack.py" worktree up <branch> [--name <slug>] [--from <ref>] [--backend [--db copy|shared]]
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/dev_stack.py" worktree exec <slug> [--backend] -- <lint or test command>
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/dev_stack.py" worktree e2e <slug> [-- <runner args>]
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/dev_stack.py" worktree down <slug> [--keep-worktree]
```

`up` adds the worktree under `.claude/worktrees/<slug>`, copies the ignored files `WORKTREE_COPY_FILES` (`PROJECT_CONFIG.md` §12)
lists (git checks out tracked files only: without the copied files the worktree had no `.env` and the
screen loaded no rows), and starts a
frontend container of its own on a free port of `WORKTREE_PORTS`, warmed as `dev_stack.py status` warms
the main stack's frontend (a cold server timed out the first `page.goto`). Edit and commit inside the worktree's folder. When the
session runs in a worktree its host made (Claude Code: `EnterWorktree`), enter this one with its path before you dispatch a coder: the host
refuses edits outside the worktree a session is in, and a stage agent dispatched from it is pinned there too, so each brief for an agent that edits
says to do the same.
`e2e` runs `{{FE_E2E_TEST_CMD}}` against that container. Without `--backend` the worktree shares the
main stack's backend; use `--backend` when the branch changes backend code (for a screen: when its
`be_mode` is not `skip`): a backend container of its
own with the worktree's code mounted, a copy of the development database (`--db copy`, the default, dropped by `down`;
`--db shared` uses the main one, no migrations), the git-ignored migration files copied from the
main checkout and `{{MIGRATIONS_POLICY}}`'s steps run in it, and the frontend pointed at it (`WORKTREE_FRONTEND_ENV`,
`WORKTREE_BACKEND_ENV`, §12). After a model change run `up --backend` again. When the
`PROJECT_CONFIG.md` §14 row for a
worktree's containers and database copy is not `yes`, ask once ("May the pipeline
start and remove containers of its own for a worktree and, with `--backend`, copy the development database into a
new database `<database>_wt_<slug>` that `worktree down` drops? The main stack is never changed.") and write the
answer there. `down` refuses a worktree with uncommitted changes and says what it removed and left. A brief that sends an agent to
another branch names the `up` command and the worktree's folder, never `git checkout` or `git switch`, and opens with
`stage_brief.py --docs {{DOCS_DIR}} --screen "{screen}" --stage <card> --worktree <slug>`, so no dispatch
rewrites the stage's lint and test commands by hand. When the docs folder is outside the worktree the agent is in (an untracked docs
folder stays in the main checkout), a stage agent writes its documents with the kit's scripts or the shell, or writes a scratch copy the parent
moves, and G2 and the other gates run on the final path. Run a `git` command in a shell call of its own: a host refused one chained with other commands
(`&&`, `;`) and a long heredoc.

<!-- /card -->
<!-- card: pre -->
### Agent-Assisted Registration

When the requested screen is not in `Screens_Registry.md`, do not halt with a bare request for manual entry. Detect, propose, wait.

**Step 1 — Detect.** Derive each field from evidence:

| Field | Detection source |
|---|---|
| `screen` | The name the user typed; verify against an exported object name or a future-scope entry |
| `screen_key` | Convert the legacy object name to `{{SCREEN_KEY_CASE}}`, following existing sibling conventions |
| `module` | Grep `{{BACKEND_ROOT}}` for related endpoints or class names; otherwise infer from the screen's business domain and the module table in `PROJECT_CONFIG.md` §3 |
| url segment | Existing route if present; otherwise propose one derived from `screen_key` and mark it unrouted |
| `priority` | Next integer after the highest existing priority, unless a future-scope row already assigns one |
| `status_be` / `status_fe` | `implemented` if code referencing the screen already exists on that side; otherwise `not_started` |

Flag any field where detection was inconclusive as pending user choice.

**Step 2 — Propose.** Print the proposed row as plain text and wait. Offer exactly three replies: `ok` (write it and continue), `edit field=value ...` (apply, re-propose, wait again), `cancel` (abort with no writes).

**Step 3 — Apply.** On `ok`, insert the row sorted by priority, echo the one-line diff, and continue from pre-flight step 3.

This flow never writes a registry row without an explicit `ok`. Scope decisions stay with the user; detection is the agent's job.

<!-- /card -->
<!-- card: pre s1 s2 s3a s3b s4a s4b s5 orch -->
## Parallelism Rules

Stages are sequential because each consumes the previous artifact. Parallelism is allowed in specific, bounded places.

### Rule 1 — Batch independent reads within a stage

| Stage | Batchable reads |
|---|---|
| Pre-flight | `PROJECT_CONFIG.md`; registry row; `Known_Issues.md` grep; the errata not yet applied; evidence directory listings; table mapping; coding rule documents |
| 1 | `TraceabilityMatrix.csv`, `Evidence.json`, the identifier register, `DecisionQueue.json` (all from `{{AK_RUN_DIR}}`) |
| 2 | The contract of a prior or twin screen, the screen's decisions in `decisions/register.json`, current backend sources, current frontend sources, table mapping, the Stage 1 scope report, the legacy form/report exports, screenshots and output samples it cites |
| 5 | All upstream artifacts plus the code files the coding facts list (`evidence/coding.json`) |

Writes are never batched. Any call depending on a prior result runs sequentially.

<!-- /card -->
<!-- card: s2 s3a s3b s5 orch -->
### Rule 2 — Do not parallelize across stages within one screen

Stage 2 plans against the scope Stage 1 computed. Stage 3b codes against the contract Stage 2 froze. Stage 4a needs Stage 3a's code. Stage 4b needs Stage 3b's code and a running backend. Stage 5 needs test evidence. None of these pairs may overlap.

**Exception:** 3a and 3b may run concurrently **only** when the Stage 2 backend contract is explicitly marked frozen in the contract (§3.4). The frontend then codes against the documented contract, not against a running server. If the backend implementation later deviates from the frozen contract, that deviation is a Stage 5 blocker, not a frontend defect, even when it is recorded as a decision.

**4a and 4b run concurrently** once both coding stages have closed and the stack serves the new code. 4b needs a running backend, not 4a's results. Run strictly in sequence, the two test stages took 27 of a 77-minute screen run. Two rules keep the overlap safe:
- 4a's suites take the stack lock (`stack_lock.py`), because they use the shared test database.
- A fix that 4a's findings cause changes code that 4b ran against. `--stamp` then marks 4b's results stale, and 4b's suites rerun after the fix.

**The legacy half of parity starts at G2.** The legacy cases are chosen from the contract and run through the legacy engine, so they need no new code. A tester dispatched for that half alone runs beside 3a and 3b and saves each legacy output. 4a then produces the new half and compares.

**A report's legacy sample comes before Stage 2.** G2 rates a missing primary output sample HIGH (`TRACEBACK_GATES.md` §G2 evidence). On a screen that owns a print, the planner reached G2 without one, the gate stopped the run, and a legacy capture and a planner resume followed. So after Stage 1, for every report or export the `Outputs` line of the scope names (when it reads "not read", the form's definition was not available: check the form's code by hand for `OpenReport` and export calls; when it reads "none found", only the form's own code and the procedures it calls by name were searched, so a call it cannot follow is not seen: run `$ak export-output --list` and check the form's buttons before skipping the capture), the parent looks in `{{EVIDENCE_OUTPUT_DIR}}` for a sample. With none, and with legacy capture granted in `PROJECT_CONFIG.md` §Standing Permissions, the legacy tester captures it (the print preview saved as PDF or text, the export file) before the planner is dispatched, and the planner cites it. Without the grant, ask once, as for any permission.

<!-- /card -->
<!-- card: orch -->
### Rule 3 — Parallelize across screens only when modules differ

| Composition | Parallel? | Why |
|---|---|---|
| Different `module` values | Yes | Code lands in different directories; no shared file |
| Same `module`, different url prefix | No | Still shares tests, services, and module-level files |
| Same `module` and prefix | No | Shares routing and serializers |

Partition the requested set into module groups, run one background agent per group, and keep screens within a group sequential.

Frontend files are a second axis: if two screens share a frontend layout, route group, or store, treat them as same-module for partitioning even when their backend modules differ.

<!-- /card -->
<!-- card: s4a s4b s5 -->
### Rule 4 — Sub-task parallelism inside stages 4 and 5

Within Stage 4a, independent test suites may run concurrently. Within Stage 5, evidence reads for the checklist groups may be batched; findings and verdict are written sequentially afterwards.

<!-- /card -->
<!-- card: pre orch -->
## Update Gates For Registry And Issue Log

`Screens_Registry.md` and `Known_Issues.md` go stale within a few changes unless writes are tied to pipeline events. These are the only permitted write moments.

| Gate | When | Writes |
|---|---|---|
| **1 — Pre-flight** | Pipeline starts on a future-scope row | Promote row to active; statuses unchanged |
| **2 — Coding stage end** | After 3a and after 3b, once the stage's lint gate passed | Track status → `implemented`, or `partial` / `blocked` when applicable; write the coder's intended rows to `Known_Issues.md` (a defect, a deferred item, a cross-screen finding); open a row per blocking question |
| **3 — Review verdict** | After the Stage 5 verdict | From the reviewer's intended rows (the reviewer writes neither file): on `approved`, set `status_be` and/or `status_fe` → `verified` for the tracks this change covered. Open rows for systemic follow-ups. Close issue rows this change resolved. On `changes requested`: change nothing; the registry is the index of reviews, through each screen's status |
| **4 — Abort** | Pipeline halts on a blocker | Track status → `blocked` when screen-level; open an issue row when the cause is cross-screen |

Gates G1 to G4 also write `traceability` rows — see `TRACEBACK_GATES.md`.

The coding facts (`evidence/coding.json`) read the registry, so after a status write at gate 2, 3 or 4 the parent reruns `screen_record.py --write --only coding --base <the branch's base> --ak <AK_RUN_DIR>` for that screen; otherwise they still show the status before the write. Pass the same `--base` and `--ak` on every run: without `--base` the files block counts only uncommitted files, without `--ak` the decisions block reads no queue, and two runs that differ in either disagree for no change of the code.

An accepted difference from the legacy is not an issue row: it is a decision of kind `difference` in `decisions/register.json` (§No Owner Question During A Stage). Earlier releases filed a `wont_fix` `traceability` row per accepted difference at a fifth gate; the register replaced it, so the owner's answer lives in one place.

**Forbidden:** changing a status without a triggering event; closing an issue row without naming the resolving change or review; two agents writing either file concurrently (the parent queues those writes).

<!-- /card -->
<!-- card: s1 s2 s3a s3b s4a s4b s5 orch -->
## Traceback Gates

Four gates sit between stages. G1 to G3 check coverage; G4 checks that the verification is evidence:

- **G1** after Stage 1 — the screen has traceability rows, and every evidence item they cite is in `Evidence.json`. Computed by `screen_scope.py`.
- **G2** after Stage 2 — every business rule in the screen's scope has a mapping row in the contract; every open decision that names the screen is cited in its gap matrix. Computed by `screen_scope.py --plan`.
- **G3** after Stage 3b — **API coverage** (every planned endpoint has code) and **UI coverage** (every planned screen element, interaction, and validation has a component or handler).
- **G4** after Stage 4 — **verification evidence.** Computed by `screen_verify.py` from the results of `screen_parity.py` (new output matches the saved legacy output), `screen_canary.py` (the tests can fail) and `screen_rule_tests.py` (every rule in scope is named by a test that ran and passed). A missing result is a finding, never a pass. It takes the result files, not `--docs` or `--ak` as the other gates do: `screen_verify.py --screen "{screen}" --rule-tests <evidence>/rule-tests.json --canary <evidence>/canary-1.json [...] [--parity <evidence>/parity.json --output-screen] --fail-on HIGH --json`, where `<evidence>` is the screen's evidence folder; run with no result file it stops with exit 2.

Severity drives the action: **HIGH** blocks and prompts the user with `examine` / `defer` / `cancel`; **MEDIUM** and **LOW** file a `traceability` row in `Known_Issues.md` and continue, to be confirmed by the Stage 5 reviewer.

Full specification — classification examples per gate, anchor format, the `examine` sub-flow, mode-aware behavior, and upgrade rules — is in `TRACEBACK_GATES.md`.

<!-- /card -->
<!-- card: pre orch -->
## Master Agent Prompt

```text
Please run the modernization pipeline for this screen:

- screen: {screen}

Read and follow MASTER_WORKFLOW.md. Resolve all {{PLACEHOLDER}} values from PROJECT_CONFIG.md first.
Execute the stages in order with their closing gates. Do not start a stage whose predecessor's gate
has not passed. Open every stage agent's dispatch with the output of
`stage_brief.py --docs {{DOCS_DIR}} --screen {screen} --stage <card>` (add `--worktree <slug>` in a worktree).

Pre-flight (batched, in order):
1. Read PROJECT_CONFIG.md; resolve placeholders. Stop if a required value is unfilled.
2. Look up the screen in Screens_Registry.md; run Agent-Assisted Registration if absent.
3. Determine and announce doc_mode, be_mode, fe_mode.
4. Grep Known_Issues.md for the screen and module; report open rows, especially type: traceability.
5. Verify evidence sufficiency per LEGACY_EVIDENCE.md for the declared legacy variant.
6. Verify the table mapping covers this screen's tables and fields.
7. Re-read the backend, frontend, and conventions rule documents.
8. Read the decision queue for the screen (screen_decisions.py).
9. Check the stack, with the standing permission to start it.
10. List the errata accepted and not yet applied (errata.py list --state accepted); warn on each.

No owner question during a stage. A question with a default is recorded with `adr.py record` and
the work goes on; the owner answers them all on the owner review page after Stage 5. A question
with no safe default stops this screen only.

Stage 1 — Scope (computed, nothing is written):
- Run screen_scope.py for the screen (and screen_decisions.py, which pre-flight step 8 already ran).
  Read what it reports: the workflows and steps, the evidence they cite, the business rules in scope,
  the open risks with their dispositions, and the decisions that name the screen.
- Read the cross-cutting list too: rules and risks linked to this screen only through evidence
  most screens cite, so the evidence cannot say whether they belong here. The contract cites one only
  if it applies. If one plainly belongs to this screen (or to another), say so to the user, who
  places it with `$ak decisions --place <id>=<F-id> --by <name>`; never place it for them.
- Closing gate: G1 Evidence Coverage, which the script computes. A finding is classified by
  TRACEBACK_GATES.md and handled like any other gate finding.

Stage 2 — Contract:
- A twin of a verified screen (the same screen over another table) starts from its twin's contract:
  `plan_from_twin.py --docs <docs> --twin <verified screen> --screen <screen> --map OLD=NEW ...`
  drafts the contract with the registry identifiers and the mapped table and field names replaced. It
  lists every line still specific to the twin: its inventory id, and its decisions, which are cited
  only if they apply. The planner checks the draft against this screen's evidence, corrects it, and
  removes the `ak:twin-draft` marker. G2 fails while the marker stays. On a measured twin, writing the
  plan from evidence took 8 minutes of the strongest model for a plan that was mostly the twin's.
- Follow the agent prompt of the contract template (screen_contract.md, in the plan card). Read the
  legacy objects the scope report cites, for meaning and not only for structure: a legacy defect is a
  risk whose disposition is decided, not a requirement the contract inherits by transcription.
- Produce BOTH contracts: backend (endpoints, request/response, side effects) and frontend
  (route, screen elements, interactions, client validation, state, output rendering).
- Mark the backend contract frozen if 3a and 3b will run concurrently.
- Fill §4.7 Look with a default and a source per question, and record each default, and each
  business question that has one, as a decision of kind `default` with its if_wrong and its cost to
  change. The §4.7 row cites the decision id. 3b builds to the defaults; nobody is asked now.
- The legacy baseline (§2) cites extraction ids, and writes out only what is new, each new fact with
  its errata id (`ERR-{screen_key}-<n>`, given to `errata.py record --id`).
- Closing gate: G2 Rule Coverage + gap matrix populated, with `screen_scope.py --plan
  <the contract>` reporting no finding.

Stage 3a — Backend coding:
- Implement under {{BACKEND_ROOT}} following {{BACKEND_RULES_DOC}} and {{CONVENTIONS_DOC}}.
- Write no record. A deviation from the contract is a decision of kind `deviation`; a deferred item
  or a defect is an intended Known_Issues.md row in the handoff.
- Keep each file's line endings. A text-mode rewrite on Windows turns an LF file into CRLF, and the
  formatter then fails every line; edit with the editor tool, or write with `newline="\n"`.
- Read the config keys you need by name (grep the row); a key you did not see while skimming is not
  missing until the grep says so.
- Closing gate: {{LINT_CMD}} passes. After update gate 2, `screen_record.py --write --only coding`
  writes the coding facts (evidence/coding.json): status, files, decisions.

Stage 3b — Frontend coding:
- Implement under {{FRONTEND_ROOT}} following {{FRONTEND_RULES_DOC}} and {{CONVENTIONS_DOC}},
  and build to the look defaults in the contract's §4.7.
- Write no record (see Stage 3a). Keep each file's line endings, and read the config keys by name.
- Closing gate: {{FE_LINT_CMD}} passes, then G3 Implementation Coverage (API + UI). After update
  gate 2, `screen_record.py --write --only coding` again.

Stage 4a — Backend test:
- Follow the agent prompt of the tests template (screen_tests.md, in the test card), section
  Backend, and the method in `BACKEND_TESTING.md`. Create the tests file from that template.
- Run {{TEST_CMD}}. Respect {{REFERENCE_DB_POLICY}}. Capturing from the legacy runtime is granted in
  PROJECT_CONFIG.md §Standing Permissions.
- Normalize the per-screen artifact folder under {{API_COLLECTION_DIR}} to the registry screen_key
  before writing artifacts, if that directory is in use.
- Parity differences: record each as a decision of kind `difference`, its cause in one plain
  sentence ("same rows, other order" for an order difference), the case file as evidence. Write the
  case's `proposedDifference` as that decision id, never `approvedDifference`, which only the
  owner's answer writes: parity says PARITY PENDING and G4 lists it at MEDIUM instead of stopping on NO PARITY.
- A legacy fact measured that contradicts or extends the extraction: `errata.py record`.
- Closing gate: tests green, or an explicit blocker with a recorded rerun command. After G4,
  `screen_record.py --stamp` (same `--docs`, `--screen`) records the commit and the uncommitted files the
  suites ran against, then `screen_record.py --write --only test` writes the results and evidence blocks
  of the tests file from the result files. A fix made after the run turns the results block stale and
  the recommendation into `test rerun required`: rerun the suites the fix touched (Stage 4b, fix
  round), then `--stamp` again.
- Keep scratch scripts (a replay, a probe, a set check) outside the paths {{LINT_CMD}} reads, or lint
  them. One left inside a linted folder turned the next lint run red and became a review's only
  should-fix.

Stage 4b — Frontend test:
- Requires Stage 3b closed and the backend running; it runs beside 4a (Rule 2).
- Run the screen's own spec twice: a case that passes once and fails once is flaky, and is fixed, not
  repeated. Then run once, for regressions in the other screens, the specs
  `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_specs.py" --docs {{DOCS_DIR}} --screen "{screen}"`
  selects: the other screens the change touches, or the whole {{FE_E2E_TEST_CMD}} suite when shared code
  changed, a path is unplaced, selection is off, or the script exits 2. Also run {{FE_UNIT_TEST_CMD}} if
  defined.
- Compare rendered output against legacy output samples for report and export screens.
- Screenshot every visible state inside the e2e container (FRONTEND_TESTING.md Visual Baseline),
  then record the round:
  `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_ui_sheet.py" --screen "{screen}" --key {screen_key}
  --shots <snapshot folder> --record {{DOCS_DIR}}/screens/{screen_key}/evidence/ui-states.json`
  (plus `--ref LABEL=PATH`). Nobody is asked: the owner sees the pictures on the owner review page.
- Closing gate: tests green, or an explicit blocker with a recorded rerun command. After G4,
  `screen_record.py --stamp` and `screen_record.py --write --only test` again.
- **Fix round.** A fix after Stage 4 (a red case, a finding of 4a or of the review, an owner's change)
  reruns the screen's own backend suite and e2e spec, and the specs `screen_specs.py` selects, not every
  suite. The whole {{FE_E2E_TEST_CMD}} suite runs once at the code Stage 5 reviews: before dispatching
  Stage 5 the parent runs it unless a round since the last code change selected it. Name in the handoff
  which suites and specs each round ran, with the script's Selection line.

Stage 5 — Review:
- Follow the agent prompt of the code review template (screen_code_review.md, in the review card).
  Cover backend and frontend. Stage 5 reviews the code without the look settled: the owner judges
  the look afterwards, on the owner review page.
- The code review file holds the current review; earlier iterations go to code-review.history.md.
- Run `screen_record.py --check` before reading the facts from the blocks: a stale or missing block
  is a finding for the stage that writes it.
- **Reuse stamped evidence.** When `--check --only test` says the results are current, the stamp shows
  that no code under `BACKEND_ROOT` or `FRONTEND_ROOT` changed since the suites ran. In that case, read
  the results and do not rerun {{TEST_CMD}} or {{FE_E2E_TEST_CMD}}. Still run {{LINT_CMD}},
  {{FE_LINT_CMD}} and the scope check: they take seconds and read the code itself. Rerun a suite only
  when its results are stale, or when a finding of yours depends on a case the results do not show.
  On a measured run, the reviewer reran every suite, the end-to-end one twice, and found nothing the
  stamped results did not already say.
- Before rerunning the e2e suite after an idle period (a pause, a limit, a long review), run
  `dev_stack.py refresh`: the first cases fail on the dev server's cold compile, not on the code.
- Confirm every open traceability row for this screen; also run the independent coverage
  re-check so a gate omission is caught here.
- Read the screen's open Known_Issues.md rows: an open High-severity defect is itself a blocker;
  fold Medium/Low rows into the review findings rather than treating them as already handled.
- Check each `deviation` decision of the screen against the contract: recorded is not accepted.
- Findings use the review template's severities only: blocker, should-fix, nit, follow-up.
- The reviewer returns the registry and issue rows as intended rows; the parent writes them at
  update gate 3.
- Closing gate: verdict approved or approved with follow-ups; no blocker findings.

Owner review (after Stage 5; the parent, the owner decides): §Owner Review.

Loop rule:
- A blocker returns to Stage 3a or 3b as appropriate, then re-runs the affected downstream stages.
- A traceability row upgraded to HIGH at review is treated as a blocker.
- A business-rule or design-level blocker stops the screen; ask before editing the contract.
- A recommendation of `fix required` returns to Stage 3, `test rerun required` to Stage 4, before
  the owner review page is written.
- A change the owner asks for goes back as one batch (§Owner Review), then one diff-only review
  iteration.

Reporting:
- After each stage, post one paragraph: what was produced, closing gate result with gate finding
  counts, the decisions and errata recorded, next stage.
- At the end, post links to every artifact, the verdict, the owner review page, open follow-ups,
  and a count of traceability rows filed, resolved and deferred.
```

<!-- /card -->
<!-- card: orch -->
## Owner Review

The owner decides once per screen, after Stage 5, from one page generated from the files: what the screen does, the recommendation, the decisions of the screen, the look beside the legacy, the differences from the legacy, the facts, and what the screen corrected in the extraction. It replaces the final-acceptance stage, the UI sign-off and every question a stage used to ask the owner. The steps, the page's sections and the routing are in the owner review template (`screen_owner_review.md`, in this card); in short:

1. **Write the page** once Stage 5 returned `approved` or `approved with follow-ups` and update gate 3 is written: `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/owner_review.py" write --docs {{DOCS_DIR}} --screen "{screen}" --ak {{AK_RUN_DIR}}`, with `--legacy <PNG>` for the as-is screenshots it copies into the screen's assets folder, and with `--repo <worktree>` when the screen's code is in a worktree: `write` and `check` read the committed baselines from the repository found from `--docs` unless told, and a page written against the wrong one says "fix required" for every picture ("no committed baseline"). The page is the screen's owner review (`screens/{screen_key}/owner-review.md`). The latest UI round's candidates are committed with the screen's code first, so the pictures the page links are the ones the round's hashes describe.
2. **Give the owner the page's path, and wait.** Ask nothing else: every question is on the page, in its answer block. In a batch, give every page at once.
3. **Read the answers back:** `owner_review.py read --docs {{DOCS_DIR}} --screen "{screen}" --by "<owner>"`. It writes each decision's answer to the register, each erratum's to `errata.json`, and FINAL to `owner-review.json`. It refuses a page that changed after it was written, because the owner may have answered another page: write it again and give it again.
4. **Apply the errata:** `errata.py apply --docs {{DOCS_DIR}} --ak {{AK_RUN_DIR}}` (§Errata).
5. **Route by FINAL.** `accept`: the screen is ready to merge once the whole {{FE_E2E_TEST_CMD}} suite has passed at the accepted code; run it now if code changed after the run before Stage 5. `change: <list>` (the older `changes:` reads too): a change to the look goes to 3b and 4b as one batch, then one Stage 5 iteration over the diff only, then `owner_review.py write --force` (with the same `--repo`; `write` refuses a page whose final answer was read back) and the owner answers the new page. A change of behavior goes back to the stage it touches. A parity difference answered `change:` keeps its `proposedDifference` and is fixed in the same batch. For each decision answered `change:`, `read` prints every line of the screen folder that names it (`adr.py cites`); the batch edits all of them, since a contract restates a decision in several sections and a review iteration found the ones an edit of the first section missed. A decision a later one replaces is marked `adr.py supersede`, and an erratum a later one corrects `errata.py supersede`; the page then shows only what holds. The forced page leaves FINAL blank: the answer read back belongs to the earlier round, which `owner-review.json` keeps under `rounds`.

The owner review writes no track status: `verified` is granted at Stage 5, and acceptance lives in `owner-review.json`.

<!-- /card -->
<!-- card: pre orch -->
## How To Invoke

1. **Natural language** — "implement screen X".
2. **Single stage** — "refresh the review for screen X" runs only that stage after verifying upstream gates.
3. **Single track** — "implement the frontend for screen X" runs Stages 3b and 4b, requiring backend artifacts to exist.
4. **Multi-screen batch** — see below.

<!-- /card -->
<!-- card: orch -->
## Multi-Screen Batch

For more than one screen in a single command, partition by module before doing any stage work.

This section explains the intent. The orchestration is **encoded**, so it is applied the same way on every run rather than re-derived from the prose below:

| Asset | What it does |
|---|---|
| `scripts/plan_batch.py` | resolves the screens against the registry, holds the ones that cannot run (unregistered, blocked, an open blocker row, already verified), partitions the rest by module, and writes `batch.json` and one envelope per group |
| `orchestration/roles.json`, `orchestration/parallelism.json` | who may write what and who may prompt the user; the rules in "Parallelism Rules" as data |
| `templates/group-agent-prompt.md` | the group agent's standing instructions |
| `scripts/stack_lock.py` | one lock around the Stage 4 test commands, so two groups never run a suite in the shared backend container at once |
| `scripts/collect_batch.py` | reads every handoff, checks each against its group's `write_paths` (and the working tree's real changes against all of them), and writes one report: blockers, the numbered HIGH findings, the UI sheets, the intended registry and issue rows |
| `scripts/run_batch.py` | runs each group as a headless `claude -p` session, for a batch nobody is watching, and judges each run from its JSON result |

The mechanism that matters is `write_paths`. A group agent's scope is **data the parent controls**, not a paragraph the agent has to remember, and a path outside it produces a BLOCKED report rather than a decision the agent makes for itself. It is also **checked after the fact**: an agent's report of what it wrote is not evidence, so `collect_batch.py --repo` compares the working tree with the union of every group's paths. Shared-file writes (`Screens_Registry.md`, `Known_Issues.md`, `decisions/register.json`, `errata.json`) are returned to the parent as *intended* rows or record commands, and are not true until the parent writes them.

A group runs Stages 1 to 4b and stops. Stage 5 goes to a fresh reviewer, and the owner review is the parent's, so neither is in a group's envelope: a group that coded a screen does not review it. `plan_batch.py` and `parallelism.json` name the steps after a group `5` and `owner_review`. The groups share one checkout and one docker stack, and the stack's test database is shared too, so the test commands of Stages 4a and 4b run through `stack_lock.py` and two suites never overlap; coding and planning stay parallel. The shared checkout stays on its branch for the whole batch: no group and no parent step switches it, and work that needs another branch runs through `dev_stack.py worktree` (§Another Branch Runs In A Worktree Of Its Own).

If this document and `parallelism.json` ever disagree, this document wins and the JSON is the bug.

```text
Please run the multi-screen modernization pipeline for: [{screen_1}, {screen_2}, ...]

Step A — Plan:
1. Run plan_batch.py with the screens. A screen it holds is reported with its reason; an unregistered one
   goes through Agent-Assisted Registration first, and the batch is planned again.
2. Screens that share a frontend layout, route group or store are one group: the registry does not say
   which, so declare them with --same-group. Never guess.
3. Report the plan (groups, order, modes, held screens) to the user before starting any stage.

Step B — Execute:
1. One agent per group, or one headless session per group (run_batch.py); screens within a group run sequentially.
2. Never write to the same backend or frontend directory from two agents at once.
3. Never edit Screens_Registry.md or Known_Issues.md concurrently — queue those writes in the parent.
4. Never switch the shared checkout's branch. A screen on another branch runs in its own worktree:
   dev_stack.py worktree up <branch> (--backend when the screen's be_mode is not skip), its checks through
   worktree exec and worktree e2e, its briefs through stage_brief.py --worktree <slug>.

Step C — Collect:
- Run collect_batch.py. Subagents do NOT prompt the user on a HIGH gate finding: each stops that screen and
  reports it. The parent asks once with the report's numbered list, then dispatches the decisions back.
- A group asks the owner nothing. It records each default and difference as a decision and goes on;
  its handoff returns the `adr.py record` and `errata.py record` commands, and the parent runs them.
- The parent writes the intended registry and issue rows, once, after the report.

Step D — Review and owner review:
1. A group failure does not stop the others. The report lists blockers first and says whether the green
   screens can proceed independently.
2. Stage 5 for each green screen goes to a fresh reviewer. After each verdict, the parent writes the
   screen's owner review page, and gives the owner every page of the batch at once.
```

<!-- /card -->
<!-- card: s1 s2 s3a s3b s4a s4b s5 orch -->
## Stage Inputs And Outputs

Each per-screen artifact is named by its kind and lives in `screens/{screen_key}/` (§Folder Map).

| Stage | Reads | Writes |
|---|---|---|
| Pre-flight (the parent) | `PROJECT_CONFIG.md`, the registry row, `Known_Issues.md`, the decision queue, `errata.json` (rows accepted and not yet applied), the stack | the pre-flight line; a registry row through gate 1 |
| 1 | `{{AK_RUN_DIR}}`: `TraceabilityMatrix.csv`, `Evidence.json`, the identifier register, `DecisionQueue.json` | nothing; the scope report is printed, and a G1 finding is filed as a `traceability` row |
| 2 | The Stage 1 scope report, the errata not yet applied, current backend and frontend sources, `{{TABLE_MAP_DOC}}`, prior G1 traceability rows, the to-be wireframe and the reference screen, a twin's contract when there is one | the contract; a `default` decision per look or business question; an erratum per legacy fact the extraction lacks |
| 3a | The contract, `{{BACKEND_RULES_DOC}}`, `{{CONVENTIONS_DOC}}`, `{{TABLE_MAP_DOC}}`, the screen's decisions, prior gate rows | code under `{{BACKEND_ROOT}}`; a `deviation` decision per departure from the contract; intended issue rows. The parent then writes the coding facts (`evidence/coding.json`) |
| 3b | The contract (the backend contract and the §4.7 defaults), `{{FRONTEND_RULES_DOC}}`, `{{CONVENTIONS_DOC}}`, the screen's decisions, prior gate rows | code under `{{FRONTEND_ROOT}}`; as 3a |
| 4a | The contract, the code, reference data per `{{REFERENCE_DB_POLICY}}`, the legacy runtime as `PROJECT_CONFIG.md` §Standing Permissions grants | the tests (`tests.md`) §3 and its generated blocks, the result files, stamp and parity cases in the evidence folder, API collection artifacts; a `difference` decision per parity difference; an erratum per legacy fact measured |
| 4b | The contract, the code, a running backend, legacy output samples, the committed screenshot baselines | the tests §4 and its generated blocks, E2E result files, candidate screenshots, the round in `evidence/ui-states.json` |
| 5 | All upstream artifacts and whether their blocks are current (`screen_record.py --check`), the code, the stamped test results, the screen's decisions and open issue rows, all traceability rows for the screen | the code review (`code-review.md`, current state) and `code-review.history.md` (append). The registry status and the issue rows are returned as intended rows; the parent writes them at update gate 3 |
| Owner review (the parent) | What `owner_review.py` reads: the Phase 4 workflows, the recommendation, the decision register, the latest UI round and the legacy screenshots, the facts, `errata.json` | the owner's page (`owner-review.md`) and, from the owner's answers, `owner-review.json`, the register's answered entries and the errata states; then `errata.py apply`. **Not** the registry: `verified` is granted at Stage 5 |

<!-- /card -->
<!-- card: pre s1 s2 s3a s3b s4a s4b s5 orch -->
## Failure Handling

| Symptom | Action |
|---|---|
| Required `PROJECT_CONFIG.md` value unfilled | Stop. Ask the user to complete it |
| Screen absent from the registry | Run Agent-Assisted Registration |
| Track status `blocked` | Stop. Resolve the block before any stage runs |
| Open blocker in `Known_Issues.md` for the screen or module | Stop. Resolve or explicitly defer with the user |
| Evidence sufficiency rule not met | Stop. Report which objects are missing; this is a Stage 0 gap |
| Table or field missing from the mapping document | Stop. Ask for the mapping to be extended |
| Needed model exists nowhere | Stop. Follow `{{MISSING_MODEL_ESCALATION}}`; do not create it speculatively |
| Backfill mode produced code without a request | Reject the changes; re-run the stage without them; log a process issue |
| Lint fails on untouched files in Backfill | Log a tooling issue; do not block; reviewer decides |
| Stage 3a or 3b lint red on touched files | Fix in that stage; do not advance |
| Stage 4a tests red | Fix in 3a, re-run 4a |
| Stage 4b requires a backend that is not running | Stop 4b, report the blocker; a backend serving Stage 3a's code is a prerequisite |
| Stage 4b E2E flaky | Re-run once; if still failing, record as a blocker with the exact command rather than weakening the assertion |
| A visual comparison fails against a recorded round | A finding with Playwright's diff image. Never `--update-snapshots` to make it pass; a wanted change of look needs a new round (3b, 4b) |
| The owner asks for a change of look on the owner review | One batch to 3b, then 4b and a new round; one diff-only review iteration; `owner_review.py write --force` (§Owner Review) |
| A question with no safe default during a stage | Stop this screen only; report it in the handoff. Other screens of a batch go on |
| An action needs a permission `PROJECT_CONFIG.md` §Standing Permissions does not grant | Stop this screen; ask once; write the answer in that section |
| Reference data unavailable | Record the parity limitation with a rerun command and continue to Stage 5 with that status visible |
| `screen_record.py --check` reports a stale or missing block | Rerun `--write` for that file at the stage that writes it; never edit inside a block |
| Gate HIGH finding | Block; prompt `examine` / `defer` / `cancel` |
| Gate MEDIUM or LOW finding | Continue; file a `traceability` row; reviewer confirms at Stage 5 |
| `examine` makes no progress after three rounds | Escalate; only `defer` or `cancel` remain |
| Stage 5 blocker | Return to the appropriate coding stage; re-run affected downstream stages |
| Stage 5 finding is a business-rule ambiguity | With a safe default: record it as a decision of kind `default` and go on; the owner answers it on the owner review page. Without one: stop the screen, file a `business` row in `Known_Issues.md`, and re-plan from Stage 2 once it is answered |
| `owner_review.py read` refuses the page | The page changed after it was written. Write it again and give the owner the new page; never copy the old answers over by hand |

<!-- /card -->
<!-- card: s2 s3a s3b s4a s4b s5 orch -->
## Idempotency

Every stage is idempotent. Re-running refreshes the artifact against current evidence and code; it does not duplicate work. A pre-existing artifact is never the source of truth — current code and current evidence are. Prior reviewer notes and open decisions are preserved on refresh.

This property is what makes recovery from an interrupted run cheap: re-invoke the pipeline for the same screen and it resumes by observing which artifacts already exist.

A stage agent that a usage or rate limit stopped is resumed, not replaced: send a message to the same agent (`SendMessage` to its id) and it continues from the work it saved. A new dispatch starts the stage over at the full cost of its context. Say in the run log that the limit interrupted the stage and that wall time spans the pause.

<!-- /card -->
<!-- card: orch -->
## Run Measures

Questions put to a person, minutes and gates passed first time say how automated a screen's run was. The parent records each event with `scripts/screen_metrics.py --docs <docs folder> --screen-key {screen_key}`, which computes them. Nobody types a count or duration from memory.

| When | Record |
|---|---|
| A stage agent is dispatched, and returns | `stage <stage> start`, then `stage <stage> end --tokens <N> --model <model>` (N: its last usage figure) |
| A gate was run, every time | `gate G1 pass` or `fail` (also G2, G3 API, G3 UI, G4); `fail` stops the stage |
| Tokens outside a stage: the parent's, a gate-runner's, a fresh agent after a lost one | `tokens <N> --who <who> --model <model>` |
| A person is asked anything: a question, a HIGH finding to examine, defer or cancel, the owner review | `question "<what was asked>" --to owner` (or `--to lead`) |
| A stopped run resumes | `pause "<reason>" --since-last`, before anything else |
| A screen with a recorded run is rerun from Stage 1 | `begin`, before the first event |

A review iteration sent back to a coding stage stays in the same run, without `begin`. When the run ends, put the `report` output in the closing report as printed, `not measured` included.

<!-- /card -->
<!-- card: s3a s3b s5 orch -->
## Loop Handling

A Stage 5 blocker sends the pipeline back to a coding stage. Iterations must stay traceable and must not double reviewer cost each pass.

- **Changelogs.** The review's changelog lives in `code-review.history.md`: iteration, date, trigger, files touched, lint and test results, blockers filed and resolved. Never delete a prior row. The code changes need no changelog of their own: the commit message and the coding facts (`evidence/coding.json`, the files changed since the base) already hold them, and two coders running at once used to number their rows in one shared file.
- **The review file holds the current state.** The code review (`code-review.md`) holds the current review only: the findings still open and those the latest iteration closed. Every superseded findings table moves to `code-review.history.md`, append-only. A file each iteration appends to and the next reads in full grows with every pass; the reviewer reads the history only to look up a finding's earlier disposition by its number.
- **Diff-only review.** From the second iteration on, the reviewer scopes the review to the files changed since the previous review (`git diff` from the commit it reviewed, and the files list of the coding facts). Checklist items already passing carry forward, marked as carried. A new blocker may only be filed if the latest changes introduced it or it was genuinely missed earlier — the reviewer states which. The first, whole review stays on the reviewer's declared model; the parent dispatches every diff-only iteration (a fix round after Stage 5, the owner's change-of-look round) with `model: sonnet`, which overrides the declared one, and records it with `--model sonnet` at `stage <stage> end`.
- **Bounded.** Maximum three review iterations per run, counting Stage 5 iterations driven by review findings. If blockers remain, halt and escalate. An iteration that changes nothing is not a new iteration.
- **Owner changes are not review iterations.** A change the owner asks for on the owner review page goes back in one batch (a look change to 3b, then 4b and a new round), then one review iteration over the diff only. Those rounds are the owner's loop and have no limit. Sent through review one request at a time, each would cost a full review iteration and spend the bound on taste.

<!-- /card -->
<!-- card: s2 s3a s3b s4a s4b s5 orch -->
## Abort And Cleanup

When a run aborts mid-stage, clean up before telling the user it stopped.

| Aborted in | Cleanup |
|---|---|
| Stage 2 | Delete a half-written artifact created in this run; restore from version control if it pre-existed. Write to the registry or issue log only if the cause is system-level |
| Stage 3a or 3b, Greenfield | List changed and untracked files under the target root. Delete files created in this run; restore files that were edited. Report exactly what was reverted, and the decisions this run recorded |
| Stage 3a or 3b, Backfill | Code changes should not exist. If they do, revert them and log a process issue recording the violation |
| Stage 3a or 3b, Refresh | Restore the edited files from version control |
| Stage 4a or 4b | Restore or delete a half-written test artifact and any partially written API-collection or E2E output. Do not undo fixtures inside the disposable test database. Read-only reference probes need no cleanup |
| Stage 5 | Restore or delete the review artifact |

After cleanup, confirm the working tree matches its pre-run state, report what was reverted, deleted, and left in place, and apply the abort update gate. If a clean state cannot be reached, escalate with the exact commands the user needs to run.

<!-- /card -->
<!-- card: s2 s3a s3b -->
## Cross-Subsystem Model Coordination

Applies when `PROJECT_CONFIG.md` §9 declares that models are owned elsewhere (`MIGRATIONS_POLICY: external`).

Detection happens in Stage 2, while mapping legacy fields: a field named in the mapping document has no model anywhere; the legacy schema references a table the target schema lacks; or a serializer cannot be written because the source model has no such field.

On detection: stop the stage, set the track status to `blocked`, open a `Known_Issues.md` row naming the missing table or field and every screen that needs it, and ask the user which module owns it and when it will exist. Do not create the model in this subsystem, do not generate a migration, do not duplicate a model from another module for convenience, and do not paper over the gap with a nullable placeholder field.

<!-- /card -->
<!-- card: s2 s3a s3b s4a s4b s5 orch -->
## Scope Boundaries

**In scope:** per-screen backend implementation, per-screen frontend implementation, tests for both, the review gate, the owner review, coverage traceability, and the documentation artifacts listed in the pipeline table.

**Out of scope:**

- Merge governance and post-merge verification. A screen the owner accepted is *ready to merge*, not *merged*. Who merges, under what branch policy, and how post-merge verification happens stays with the team.
- Infrastructure, deployment, and CI configuration.
- Legacy database synchronization or reconciliation.
- Encoding conversion of legacy source files — handled at extraction per `LEGACY_EVIDENCE.md` §4.
- Cross-screen refactors, which are separate work outside the per-screen pipeline.
- Redesign of business behavior. This pipeline modernizes the implementation, not the business rules; a proposed behavior change is an open decision for the business owner, recorded rather than implemented.

<!-- /card -->
<!-- card: pre orch -->
## Folder Map

```
{{DOCS_DIR}}/
├── PROJECT_CONFIG.md         ← L3: all project-specific values and the standing permissions (read first)
├── Screens_Registry.md       ← screen ↔ key ↔ module ↔ status_be ↔ status_fe; the index of screens/
├── Known_Issues.md           ← bugs, deferred items, cross-screen issues, gate findings
├── External_Dependencies.md  ← asks of other teams or systems
├── Review_Queue.md           ← everything waiting on a person (review_queue.py)
├── decisions/
│   ├── register.json         ← every decision: defaults, differences, deviations (adr.py)
│   └── ADR-NNN-*.md          ← the long form of a decision that shapes more than one screen
├── errata.json               ← legacy facts a screen measured against the extraction (errata.py)
├── screens/
│   ├── README.md             ← what each file of a screen's folder is
│   └── {screen_key}/
│       ├── contract.md       ← what is built: scope, both contracts, mapping, gap matrix (Stage 2)
│       ├── tests.md          ← how it is tested: cases, Tier 3 rows, generated results (4a, 4b)
│       ├── evidence/         ← what the tests proved: results, stamp, canaries, parity cases,
│       │                       ui-states.json, coding.json (the coding facts)
│       ├── code-review.md    ← the Stage 5 verdict; code-review.history.md beside it
│       ├── owner-review.md   ← the owner's page, generated; owner-review.json holds the answer
│       └── assets/           ← the legacy screenshots the owner review shows
└── (evidence directories and rule documents per PROJECT_CONFIG.md)
```

`MASTER_WORKFLOW.md`, `TRACEBACK_GATES.md`, `LEGACY_EVIDENCE.md` and the other manuals are read from the installed plugin, not from the project.

**A screen verified before this layout keeps its stage-folder files** (`Screen_plans/`, `Coding_Records/`, `Test_Instruction/`, `Code_Review/`, `Final_Acceptance/`, `Bug_Reports/`) as a read-only archive. `screen_paths.py` reads both layouts: for each artifact it takes the new path when it exists, else the old one, and a screen is never split across the two. A large live project runs on many screens in the old layout, so both are read for one minor release. Nothing already accepted is reviewed again.

**A new screen always goes in `screens/{screen_key}/`**, even in a project whose every other screen is in the stage folders: the resolver puts it there, and a screen with files in both layouts would be read from neither consistently. Never create a stage folder, or a file in one, for a screen that has none there. Ask the resolver instead of building a path: `screen_paths.py --docs {{DOCS_DIR}} --screen <screen> --key {screen_key} --kind <kind>`, with the kinds `contract`, `tests`, `evidence`, `coding-facts` (`evidence/coding.json`), `code-review`, `code-review-history`, `owner-review`, `owner-answer` and `assets`.
<!-- /card -->
