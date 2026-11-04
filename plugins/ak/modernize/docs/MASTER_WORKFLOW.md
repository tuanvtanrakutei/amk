# Master Workflow — Modernize One Screen End-To-End

> **Layer 1 document.** Project-independent. Every project-specific value appears as `{{PLACEHOLDER}}` and is resolved by reading `PROJECT_CONFIG.md` at pre-flight. Never hard-code a project value into this file.

This document is the orchestrator for turning legacy Access evidence into a reviewed backend and frontend implementation of one screen.

When the user asks to implement a screen, the agent reads this file, resolves placeholders from `PROJECT_CONFIG.md`, and runs the stages below in order with coverage gates between them.

<!-- card: none -->
## Contents

- [The Pipeline](#the-pipeline)
  - [Stages, Artifacts And Closing Gates](#stages-artifacts-and-closing-gates)
  - [Stage 1 Is Computed, Not Written](#stage-1-is-computed-not-written)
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
    G2 --> LQ{"Look questions<br/>(user, frontend)"}
    S3a --> S3b["3b Frontend<br/>coding"]
    LQ --> S3b
    S3b --> G3{{"G3<br/>API + UI"}}
    G3 --> S4a["4a Backend<br/>test"]
    S4a --> S4b["4b Frontend<br/>test"]
    S4b --> G4{{"G4<br/>Verification"}}
    G4 --> UI{"UI sign-off<br/>(user, frontend)"}
    UI -->|changes| S3b
    UI -->|accepted| S5["Stage 5<br/>Review"]
    G4 -->|backend only| S5
    S5 -->|blocker| S3a
    S5 -->|approved| S6["Stage 6<br/>Final Acceptance"]
    S6 -->|fix required| S3a
    S6 -->|test rerun| S4a
    S6 -->|accepted| DONE["Ready to merge"]
```

<!-- /card -->
<!-- card: pre s1 s2 s3a s3b s4a s4b s5 s6 orch -->
### Stages, Artifacts And Closing Gates

| Stage | Owner folder | Output artifact | Closing gate |
|---|---|---|---|
| 0. Legacy analysis | evidence dirs | populated evidence, optional screen inventory | Evidence sufficiency rule (`LEGACY_EVIDENCE.md` §7) |
| 1. Scope (computed) | — | none: `screen_scope.py` and `screen_decisions.py` report what the screen has to cover and what is undecided; nothing is written | **G1 Evidence Coverage**, computed |
| 2. Screen plan | `Screen_plans/` | `Screen_plans/{screen}.md` (backend **and** frontend contract) | **G2 Rule Coverage** + both contracts defined, gap matrix populated |
| — Look questions (frontend track; the user decides) | `Screen_plans/` | the answers in `Screen_plans/{screen}.md` §4.7 Look | Every look question answered or its default accepted, before 3b |
| 3a. Backend coding | `Coding_Records/` + `{{BACKEND_ROOT}}` | code + `Coding_Records/{screen}.md` §Backend | `{{LINT_CMD}}` passes |
| 3b. Frontend coding | `Coding_Records/` + `{{FRONTEND_ROOT}}` | code + `Coding_Records/{screen}.md` §Frontend | `{{FE_LINT_CMD}}` passes |
| — | — | — | **G3 Implementation Coverage** (API + UI) |
| 4a. Backend test | `Test_Instruction/` | `Test_Instruction/{screen}.md` §Backend + test run | Backend tests green, or blocker recorded with rerun command |
| 4b. Frontend test | `Test_Instruction/` | `Test_Instruction/{screen}.md` §Frontend + E2E run | Frontend tests green, or blocker recorded with rerun command; state screenshots taken in the e2e container and the UI sign-off sheet built |
| — | — | — | **G4 Verification Evidence**, computed |
| — UI sign-off (frontend track; the user decides) | `Test_Instruction/` | the sheet from `screen_ui_sheet.py` (under `.ak/ui-signoff/`), the round in `Test_Instruction/{screen_key}/ui-signoff.json` | Latest round `accepted` by the user and its baselines committed; a list of changes goes back to 3b as one batch |
| 5. Review | `Code_Review/` | `Code_Review/{screen}.md` | Verdict `approved` or `approved with follow-ups`; traceability rows closed |
| 6. Final acceptance (generated; the user decides) | `Final_Acceptance/` | `Final_Acceptance/{screen}.md`: the page `screen_record.py` writes, and the user's decision | Recommendation `approve` or `approve with follow-ups`, and `User decision: accepted` |
| — (any stage) | `Bug_Reports/` | `Bug_Reports/{screen}.md` | No gate — filed the moment a single-screen defect is found; an open High-severity entry is a Stage 5 finding |

**Test runs before review** — a reviewer needs test evidence to judge legacy parity. Reviewing on red tests is not reviewing.

**Review is separate from acceptance.** Stage 5 answers "is this correct?"; Stage 6 answers "do we take it?" Those questions have different owners, and merging them produces a reviewer who either rubber-stamps business risk or blocks sound code over a business preference. Stage 6 is a decision gate, not a second technical pass: its page is generated from the files and no agent writes it — see `Final_Acceptance/README.md`.

**Measured facts are generated into the records.** A track status, a test count, a rule's state, a G4 finding, a canary, parity, the files changed and the defaults a screen proceeds on are measured by scripts; `screen_record.py` writes them into marked blocks of the coding record, the test instruction and the acceptance page, and `--check` reports a block that no longer matches its inputs. Prose cites a block and never restates it: a number retyped by hand is not retyped when it changes, and a review then spends an iteration on the stale copy.

**The look is asked before 3b and signed off before review.** After G2 the parent asks the user, once, the look questions the plan lists (§4.7 Look: columns and order, widths, alignment, formats, headings, the four data states, keyboard), with the to-be wireframe and the reference screen's screenshot beside them, and records the answers in the plan; 3b builds to them. On a measured run, look questions answered before 3b left the reviewer no look finding, where a default the user rejects only at sign-off costs a 3b and 4b round. UI sign-off is then a decision gate like Stage 6: the user accepts the built screen from pictures, checked against the answers already decided, so requests about the look are batched into UI rounds rather than review iterations, and the reviewer checks the code without re-judging the look. See `FRONTEND_TESTING.md` §UI Sign-Off.

**A parity difference is the owner's to accept.** A tester writes each difference from the legacy result with a proposal, never an approval. The parent asks the owner once, a numbered list of every difference of the screen, records each approval with the owner's name and date, and writes a `traceability` row in `Known_Issues.md` marked `wont_fix` for each accepted one.

**Coverage gates** catch drift between stages. Full specification in `TRACEBACK_GATES.md`.

<!-- /card -->
<!-- card: pre s1 orch -->
### Stage 1 Is Computed, Not Written

**Stage 1 is computed, not written.** It used to be a business-flow document an agent wrote per screen, and gate G1 measured that copy against the evidence. Everything it held already exists in the extraction: workflows are `TraceabilityMatrix.csv` rows, business rules are `BR-` entries in the identifier register, legacy defects are risks that each carry a Mitigation, and what is undecided is the decision queue. A second narrative could only drift from them. `screen_scope.py` computes the scope instead (a rule or risk belongs to a screen when it cites an evidence item one of the screen's traceability rows cites: exact, and a superset by design), and what the old "Legacy versus new system" section held is the screen's risks with their dispositions, decided by the decider rather than written by an agent. Nothing reads `Business_flows/`: a project that has files there keeps them as history, and a new project does not create the folder.

The scope report always carries a cross-cutting line: rules and risks linked to this screen only through evidence most screens cite, so the evidence cannot say whether they belong here (`Cross-cutting: 0` when there are none). The plan cites one only if it applies. If one plainly belongs to this screen (or to another), say so to the user, who places it with `$ak decisions --place <id>=<F-id> --by <name>`; never place it for them.

Stage 1 needs the extraction's registers. A project whose Stage 0 was manual export (`{{AK_RUN_DIR}}` is `n/a`) has none to compute from, so pre-flight stops and reports it; run the extraction first.

<!-- /card -->
<!-- card: pre s1 -->
## Stage 0 — Legacy Analysis (External To This Pipeline)

Stage 0 is not performed by **this pipeline** — Stages 1-6 below never run extraction, and running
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
| **Backfill** | Track status is `implemented` or `partial` — code exists but this pipeline has not verified it | **Document existing code only.** Do not write new code unless the user explicitly asks. |
| **Refresh** | Track status is `verified` and the user asked to refresh | Reconcile each artifact against current code; rewrite only what is stale |

Status drives the mode directly, which is why the registry distinguishes `implemented` (code exists, unverified) from `verified` (Stage 5 approved). See `Screens_Registry.md` §Status Vocabulary.

Three modes are resolved at pre-flight:

- `doc_mode` — governs Stage 2. Derived from whether `Screen_plans/{screen}.md` exists and is current.
- `be_mode` — governs Stages 3a and 4a. Derived from `status_be` in `Screens_Registry.md` plus presence of `Coding_Records/{screen}.md` §Backend.
- `fe_mode` — governs Stages 3b and 4b. Derived from `status_fe` plus presence of §Frontend.

Two real states worth naming. `be_mode: Backfill, fe_mode: Greenfield` — backend shipped earlier, frontend not started. `be_mode: Refresh, fe_mode: Backfill` — backend already verified by this pipeline while the frontend has code that has never been gated, which is the normal state when frontend work is brought into scope after the backend. The agent announces all three modes in one line before Stage 1.

<!-- /card -->
<!-- card: s3a s3b s5 -->
### Backfill Rules

- Stage 3a and 3b produce **documentation of existing code**, not new code. If the stage produces code changes without an explicit user request, reject them and re-run the stage as document-only.
- If a lint command fails on files **not touched in this change**, record it in `Known_Issues.md` as a tooling issue rather than blocking the stage. The Stage 5 reviewer decides merge impact.
- G3 in Backfill is usually a no-op for the affected track, because the code already exists. That is expected, not a sign the gate did nothing.

<!-- /card -->
<!-- card: pre -->
## Pre-Flight Check

Run once per screen, before Stage 1. These reads are independent — batch them into a single tool-call message.

1. **Read `PROJECT_CONFIG.md`** and resolve every placeholder used below. If any required value is an unfilled `{{...}}`, stop and ask the user to complete it.
   - **Check the installed plugin against `{{KIT_VERSION}}`, the lowest version this project runs on** (`version` in `${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json`). This manual and its siblings are read from the installed plugin, not from a copy in the project, so a plugin update changes them for every screen at once. Equal or newer → name the installed version in the pre-flight line and go on; do not offer to raise `KIT_VERSION`, which would turn every release into a project change. Older → **stop**: the project relies on something that install lacks; name both versions and the update command (`claude plugin update ak@access-modernization-kit`, then restart the agent). A screen whose plan already exists keeps that plan; Stage 1 of a new screen follows the installed manual. The coding record's `status` block names the installed version (`Coding_Records/README.md` §1), which is how a screen's kit is traced.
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
   - Exit `0` → **proceed**, and say in the pre-flight line how many items proceed on a default and how many block a workflow or a table this screen is a step of. Plan on those defaults and write each into the gap matrix as an `open` row that cites the item id (`Screen_plans_README.md` §6).
   - The report's last line counts the open items that name no screen at all, a risk's disposition among them. Those are not shown to any screen from here; do not read an empty list as "nothing is open".
   - No queue present → say so in the pre-flight line. A screen planned without it must not read the same as one planned with it, which is the rule step 5 already applies to the evidence tier.
9. **The stack is up.** Run `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/dev_stack.py" status --repo . --compose {{COMPOSE_FILE}} --health-path {{HEALTH_PATH}}`. Every closing gate below runs `{{LINT_CMD}}` and `{{TEST_CMD}}` in `{{BACKEND_SERVICE}}`, and Stage 4's browser checks need `{{FRONTEND_SERVICE}}` serving.
   - Exit `1` → run the same command with `up`; with `{{DEV_DB}}` = `local-container` that also starts the local database and applies the migrations. Proceed when it exits `0`.
   - Exit `2` → **stop**: docker is not reachable, or the override it would write is not ignored by git. Name the one thing the user has to do.
   - Run `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/repo_hygiene.py" --repo .`: a finding `ak-not-ignored` stops the screen. `.ak/` holds the sign-off sheets, the batch folders and the locks, and one `git add .` commits them.
   - `status` also requests the frontend's page and what it imports, so the dev server has compiled them before the first browser test; a module that does not compile is reported here, not as a timeout inside a test. When frontend code was edited on the host since the stack started, run the same command with `refresh`, which restarts the frontend and checks again: a dev server on a bind mount can go on serving the code it first compiled.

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
| Pre-flight | `PROJECT_CONFIG.md`; registry row; `Known_Issues.md` grep; evidence directory listings; table mapping; coding rule documents |
| 1 | `TraceabilityMatrix.csv`, `Evidence.json`, the identifier register, `DecisionQueue.json` (all from `{{AK_RUN_DIR}}`) |
| 2 | Prior screen plan, current backend sources, current frontend sources, table mapping, the Stage 1 scope report, the legacy form/report exports, screenshots and output samples it cites |
| 5 | All upstream artifacts plus the code files cited in the coding record |

Writes are never batched. Any call depending on a prior result runs sequentially.

<!-- /card -->
<!-- card: s2 s3a s3b s5 orch -->
### Rule 2 — Do not parallelize across stages within one screen

Stage 2 plans against the scope Stage 1 computed. Stage 3b codes against the contract Stage 2 froze. Stage 4a needs Stage 3a's code. Stage 4b needs Stage 3b's code and a running backend. Stage 5 needs test evidence. None of these pairs may overlap.

**Exception:** 3a and 3b may run concurrently **only** when the Stage 2 backend contract is explicitly marked frozen in the screen plan. The frontend then codes against the documented contract, not against a running server. If the backend implementation later deviates from the frozen contract, that deviation is a Stage 5 blocker, not a frontend defect.

**4a and 4b run concurrently** once both coding stages have closed and the stack serves the new code. 4b needs a running backend, not 4a's results. Run strictly in sequence, the two test stages took 27 of a 77-minute screen run. Two rules keep the overlap safe:
- 4a's suites take the stack lock (`stack_lock.py`), because they use the shared test database.
- A fix that 4a's findings cause changes code that 4b ran against. `--stamp` then marks 4b's results stale, and 4b's suites rerun after the fix.

**The legacy half of parity starts at G2.** The legacy cases are chosen from the plan and run through the legacy engine, so they need no new code. A tester dispatched for that half alone runs beside 3a and 3b and saves each legacy output. 4a then produces the new half and compares.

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
| **2 — Coding stage end** | After 3a and after 3b, once the coding record is written | Track status → `implemented`, or `partial` / `blocked` when applicable; promote cross-screen findings to `Known_Issues.md`; open a row per blocking question |
| **3 — Review verdict** | After the Stage 5 verdict | From the reviewer's intended rows (the reviewer writes neither file): on `approved`, set `status_be` and/or `status_fe` → `verified` for the tracks this change covered. Open rows for systemic follow-ups. Close issue rows this change resolved. Write the `Code_Review/README.md` index row. On `changes requested`: change nothing but the index row |
| **5 — Parity decision** | After 4a, once the owner answers | One `traceability` row per accepted parity difference, status `wont_fix`, naming the owner and the date |
| **4 — Abort** | Pipeline halts on a blocker | Track status → `blocked` when screen-level; open an issue row when the cause is cross-screen |

Gates G1 to G4 also write `traceability` rows — see `TRACEBACK_GATES.md`.

The coding record's `status` block reads the registry, so after a status write at gate 2, 3 or 4 the parent reruns `screen_record.py --write --only coding` for that screen; otherwise the block still shows the status before the write.

**Forbidden:** changing a status without a triggering event; closing an issue row without naming the resolving change or review; two agents writing either file concurrently (the parent queues those writes).

<!-- /card -->
<!-- card: s1 s2 s3a s3b s4a s4b s5 orch -->
## Traceback Gates

Four gates sit between stages. G1 to G3 check coverage; G4 checks that the verification is evidence:

- **G1** after Stage 1 — the screen has traceability rows, and every evidence item they cite is in `Evidence.json`. Computed by `screen_scope.py`.
- **G2** after Stage 2 — every business rule in the screen's scope has a mapping row in the screen plan; every open decision that names the screen is cited in its gap matrix. Computed by `screen_scope.py --plan`.
- **G3** after Stage 3b — **API coverage** (every planned endpoint has code) and **UI coverage** (every planned screen element, interaction, and validation has a component or handler).
- **G4** after Stage 4 — **verification evidence.** Computed by `screen_verify.py` from the results of `screen_parity.py` (new output matches the saved legacy output), `screen_canary.py` (the tests can fail) and `screen_rule_tests.py` (every rule in scope is named by a test that ran and passed). A missing result is a finding, never a pass.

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
has not passed.

Pre-flight (batched, in order):
1. Read PROJECT_CONFIG.md; resolve placeholders. Stop if a required value is unfilled.
2. Look up the screen in Screens_Registry.md; run Agent-Assisted Registration if absent.
3. Determine and announce doc_mode, be_mode, fe_mode.
4. Grep Known_Issues.md for the screen and module; report open rows, especially type: traceability.
5. Verify evidence sufficiency per LEGACY_EVIDENCE.md for the declared legacy variant.
6. Verify the table mapping covers this screen's tables and fields.
7. Re-read the backend, frontend, and conventions rule documents.

Stage 1 — Scope (computed, nothing is written):
- Run screen_scope.py for the screen (and screen_decisions.py, which pre-flight step 8 already ran).
  Read what it reports: the workflows and steps, the evidence they cite, the business rules in scope,
  the open risks with their dispositions, and the decisions that name the screen.
- Read the cross-cutting list too: rules and risks linked to this screen only through evidence
  most screens cite, so the evidence cannot say whether they belong here. The plan cites one only
  if it applies. If one plainly belongs to this screen (or to another), say so to the user, who
  places it with `$ak decisions --place <id>=<F-id> --by <name>`; never place it for them.
- Closing gate: G1 Evidence Coverage, which the script computes. A finding is classified by
  TRACEBACK_GATES.md and handled like any other gate finding.

Stage 2 — Screen plan:
- A twin of a verified screen (the same screen over another table) starts from its twin's plan:
  `plan_from_twin.py --docs <docs> --twin <verified screen> --screen <screen> --map OLD=NEW ...`
  drafts the plan with the registry identifiers and the mapped table and field names replaced. It lists
  every line still specific to the twin: its inventory id, and its decisions, which are cited only if
  they apply. The planner checks the draft against this screen's evidence, corrects it, and removes the
  `ak:twin-draft` marker. G2 fails while the marker stays. On a measured twin, writing the plan from
  evidence took 8 minutes of the strongest model for a plan that was mostly the twin's.
- Follow the agent prompt in Screen_plans/README.md. Read the legacy objects the scope report cites,
  for meaning and not only for structure: a legacy defect is a risk whose disposition is decided, not a
  requirement the plan inherits by transcription.
- Produce BOTH contracts: backend (endpoints, request/response, side effects) and frontend
  (route, screen elements, interactions, client validation, state, output rendering).
- Mark the backend contract frozen if 3a and 3b will run concurrently.
- Fill §4.7 Look with a default and a source per question, and name the stage of every deliverable.
- Closing gate: G2 Rule Coverage + gap matrix populated, with `screen_scope.py --plan Screen_plans/{screen}.md` reporting no finding.

Look questions (frontend track, after G2, before 3b; the parent):
- Ask the user once the look questions §4.7 lists, numbered, with the to-be wireframe and the
  reference screen's screenshot as references. Never answer them. Record each answer (or the
  default accepted) with the user's name and the date in §4.7; 3b builds to those answers.
- 3a need not wait for the answers.

Stage 3a — Backend coding:
- Implement under {{BACKEND_ROOT}} following {{BACKEND_RULES_DOC}} and {{CONVENTIONS_DOC}}.
- Write Coding_Records/{screen}.md section Backend.
- Keep each file's line endings. A text-mode rewrite on Windows turns an LF file into CRLF, and the
  formatter then fails every line; edit with the editor tool, or write with `newline="\n"`.
- Read the config keys you need by name (grep the row); a key you did not see while skimming is not
  missing until the grep says so.
- Closing gate: {{LINT_CMD}} passes. After update gate 2, `screen_record.py --write --only coding`
  writes the record's status, files and decisions blocks.

Stage 3b — Frontend coding:
- Implement under {{FRONTEND_ROOT}} following {{FRONTEND_RULES_DOC}} and {{CONVENTIONS_DOC}},
  and build to the look answers in the plan's §4.7.
- Write Coding_Records/{screen}.md section Frontend.
- Keep each file's line endings (see Stage 3a), and read the config keys you need by name.
- With 3a and 3b running at the same time, a coder labels its changelog row with its track and the
  parent numbers the rows when both have returned: two coders numbered theirs `v3`.
- Closing gate: {{FE_LINT_CMD}} passes, then G3 Implementation Coverage (API + UI). After update
  gate 2, `screen_record.py --write --only coding` again.

Stage 4a — Backend test:
- Follow the agent prompt in Test_Instruction/README.md, section Backend, and the method in `BACKEND_TESTING.md`.
- Run {{TEST_CMD}}. Respect {{REFERENCE_DB_POLICY}}.
- Normalize the per-screen artifact folder under {{API_COLLECTION_DIR}} to the registry screen_key
  before writing artifacts, if that directory is in use.
- Closing gate: tests green, or an explicit blocker with a recorded rerun command. After G4,
  `screen_record.py --stamp` (same `--docs`, `--screen`) records the commit and the uncommitted files the
  suites ran against, then `screen_record.py --write --only test` writes the results and evidence blocks
  from the result files. A fix made after the run turns the results block stale and the recommendation
  into `test rerun required`: rerun the suites, then `--stamp` again.
- Keep scratch scripts (a replay, a probe, a set check) outside the paths {{LINT_CMD}} reads, or lint
  them. One left inside a linted folder turned the next lint run red and became a review's only
  should-fix.
- Parity differences: the tester returns each with a proposal, never an approval. Ask the owner once
  (numbered, every difference of the screen); record each approval with the owner's name and date
  (the case's `approvedDifference` in cases.json, then rerun parity, G4 and `--only test`), and write
  a `wont_fix` `traceability` row per accepted difference (update gate 5).

Stage 4b — Frontend test:
- Requires Stage 3b closed and the backend running; it runs beside 4a (Rule 2).
- Run the screen's own spec twice: a case that passes once and fails once is flaky, and is fixed, not
  repeated. Then run the whole {{FE_E2E_TEST_CMD}} suite once, for regressions in the other screens.
  The whole suite run more often found nothing on measured runs and cost minutes each time. Also run
  {{FE_UNIT_TEST_CMD}} if defined.
- Compare rendered output against legacy output samples for report and export screens.
- Screenshot every visible state inside the e2e container (FRONTEND_TESTING.md Visual Baseline),
  then build the sheet and the round's record, and return the sheet's path:
  `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_ui_sheet.py" --screen "{screen}" --key {screen_key}
  --shots <snapshot folder> --record {{DOCS_DIR}}/Test_Instruction/{screen_key}/ui-signoff.json`
  (plus `--ref LABEL=PATH`; no `--out`: the sheet lands in `.ak/ui-signoff/`, outside the e2e output
  folder a test rerun wipes).
- Closing gate: tests green, or an explicit blocker with a recorded rerun command. After G4,
  `screen_record.py --stamp` and `screen_record.py --write --only test` again.

**The plan is refreshed after 4a and 4b, and after every fix round.** A decision made while testing (an
accepted parity difference, a print size or a look value the owner chose) and the code that now exists are
not in the plan until the parent updates it: §5 statuses (`planned` becomes `implemented`,
`accepted-difference` or `open-decision`), the §6 gap matrix, §8, and the test instruction's prose. Resume
the planner for it. `screen_record.py --check` exits 1 while a mapping row is still `planned` and the code
is written, so Stage 5 never starts on a plan that reads as if nothing were built.

UI sign-off (frontend track, after G4):
- Ask the user once: `accepted`, or a numbered list of changes naming the states. Never answer it.
  The built screen is checked against the look answers §4.7 already holds.
- When they answer, add `"decision"` (exactly `accepted`, or their numbered list), `"by"` and
  `"date"` to that round in ui-signoff.json.
- On `accepted`, commit the candidates as the baseline before Stage 6, then rerun
  `screen_record.py --write --only coding`: the commit changed the files the coding record lists.
- Changes go back to 3b in one batch, then 4b and a new sheet: a UI round, not a review iteration.

Stage 5 — Review:
- Follow the agent prompt in Code_Review/README.md. Cover backend and frontend.
- Frontend track: start only once the latest UI round is accepted. Check that the committed
  baselines are the accepted ones; do not judge the look again.
- Code_Review/{screen}.md holds the current review; earlier iterations go to {screen}.history.md.
- Run `screen_record.py --check` with `--only coding`, then `--only test`, before reading the facts
  from the blocks: a stale or missing block is a finding for the stage that writes it.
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
- Read Bug_Reports/{screen}.md if it exists. An open High-severity entry is itself a blocker;
  fold Medium/Low entries into the review findings rather than treating them as already handled.
- Findings use the review template's severities only: blocker, should-fix, nit, follow-up.
- The reviewer returns the registry, issue and README index rows as intended rows; the parent
  writes them at update gate 3.
- Closing gate: verdict approved or approved with follow-ups; no blocker findings.

Stage 6 — Final acceptance (generated; the user decides):
- Follow the steps in Final_Acceptance/README.md. The parent runs them; no agent writes the page.
- The accepted baselines are committed first: the page compares each state's committed file
  with the sha256 the accepted round recorded.
- `screen_record.py --write --only accept` (with `--ak`) writes Final_Acceptance/{screen}.md from
  the files: the Stage 5 verdict and open findings, the test results and G4 counts, the latest UI
  round, the decision items, and the recommendation with the rule that fired.
- Show the user the recommendation and every item that proceeds on a default, with its `if_wrong`:
  they accept those defaults along with the screen, and should see them named rather than find them
  in a gap matrix. Ask once and wait.
- Leave User decision as pending until the user actually answers. Never fill it in for them; then
  write their words in the page's User Decision.
- Closing gate: recommendation approve or approve with follow-ups, and User decision accepted.

Loop rule:
- A blocker returns to Stage 3a or 3b as appropriate, then re-runs the affected downstream stages.
- A traceability row upgraded to HIGH at review is treated as a blocker.
- A business-rule or design-level blocker stops the run; ask before editing the Stage 2 artifact.
- A Stage 6 `fix required` returns to Stage 3; `test rerun required` returns to Stage 4; a business
  decision stops the run and goes to the user.
- A request about the look after Stage 5 approval reopens UI sign-off (3b, 4b, a round), then one
  diff-only review iteration.

Reporting:
- After each stage, post one paragraph: what was produced, closing gate result with gate finding
  counts, next stage.
- At the end, post links to every artifact, the verdict, open follow-ups, and a count of
  traceability rows filed, resolved, deferred, and closed as will-not-fix.
```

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
| `scripts/collect_batch.py` | reads every handoff, checks each against its group's `write_paths` (and the working tree's real changes against all of them), and writes one report: blockers, the numbered HIGH findings, the UI sign-off sheets, the intended registry and issue rows |
| `scripts/run_batch.py` | runs each group as a headless `claude -p` session, for a batch nobody is watching, and judges each run from its JSON result |

The mechanism that matters is `write_paths`. A group agent's scope is **data the parent controls**, not a paragraph the agent has to remember, and a path outside it produces a BLOCKED report rather than a decision the agent makes for itself. It is also **checked after the fact**: an agent's report of what it wrote is not evidence, so `collect_batch.py --repo` compares the working tree with the union of every group's paths. Shared-file writes (`Screens_Registry.md`, `Known_Issues.md`) are returned to the parent as *intended* rows and are not true until the parent writes them.

A group runs Stages 1 to 4b and stops. Stage 5 goes to a fresh reviewer after the user's UI sign-off, and Stage 6 is the parent's, so neither is in a group's envelope: a group that coded a screen does not review it, and a frontend track waits on a person before review. The groups share one checkout and one docker stack, and the stack's test database is shared too, so the test commands of Stages 4a and 4b run through `stack_lock.py` and two suites never overlap; coding and planning stay parallel.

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

Step C — Collect:
- Run collect_batch.py. Subagents do NOT prompt the user on a HIGH gate finding: each stops that screen and
  reports it. The parent asks once with the report's numbered list, then dispatches the decisions back.
- UI sign-off is collected the same way: the parent gathers every screen's sheet and asks once,
  one numbered section per screen.
- Look questions: a group does not stop for them; it builds to the §4.7 defaults and lists the
  questions still `pending` in its handoff. Ask them before dispatching the groups when the plans
  exist, or with the sheets; an answer that differs from a default is a change for the UI round.
- The parent writes the intended registry and issue rows, once, after the report.

Step D — Review and accept:
1. A group failure does not stop the others. The report lists blockers first and says whether the green
   screens can proceed independently.
2. After sign-off, Stage 5 for each green screen goes to a fresh reviewer; Stage 6 is the parent's.
```

<!-- /card -->
<!-- card: s1 s2 s3a s3b s4a s4b s5 s6 orch -->
## Stage Inputs And Outputs

| Stage | Reads | Writes |
|---|---|---|
| 1 | `{{AK_RUN_DIR}}`: `TraceabilityMatrix.csv`, `Evidence.json`, the identifier register, `DecisionQueue.json` | nothing; the scope report is printed, and a G1 finding is filed as a `traceability` row |
| 2 | The Stage 1 scope report, current backend and frontend sources, `{{TABLE_MAP_DOC}}`, prior G1 traceability rows, the to-be wireframe and the reference screen | `Screen_plans/{screen}.md`, its §4.7 look questions with `decided by` pending |
| Look questions | The plan's §4.7, the to-be wireframe, the reference screen's screenshot | The answers in §4.7, with who and when (the parent, from the user only) |
| 3a | Stages 1–2, `{{BACKEND_RULES_DOC}}`, `{{CONVENTIONS_DOC}}`, `{{TABLE_MAP_DOC}}`, prior gate rows | Code under `{{BACKEND_ROOT}}`, `Coding_Records/{screen}.md` §Backend and its blocks |
| 3b | Stages 1–2, `{{FRONTEND_RULES_DOC}}`, `{{CONVENTIONS_DOC}}`, backend contract, prior gate rows | Code under `{{FRONTEND_ROOT}}`, `Coding_Records/{screen}.md` §Frontend and its blocks |
| 4a | Stages 1–3, reference data per `{{REFERENCE_DB_POLICY}}` | `Test_Instruction/{screen}.md` §Backend and its blocks, the result files in `Test_Instruction/{screen_key}/`, API collection artifacts, each parity difference with a proposal (never an approval) |
| 4b | Stages 1–3, running backend, legacy output samples, the accepted screenshot baselines in git | `Test_Instruction/{screen}.md` §Frontend and its blocks, E2E result files, visual comparison notes, candidate screenshots, the UI sign-off sheet under `.ak/ui-signoff/` and the round in `Test_Instruction/{screen_key}/ui-signoff.json` |
| UI sign-off | The sheet | The round's `decision`, `by` and `date` in `ui-signoff.json` (the parent, from the user only); on `accepted`, the candidates committed as the baseline, then `screen_record.py --write --only coding` |
| 5 | All upstream artifacts and whether their blocks are current (`screen_record.py --check`), code, test output, the latest UI sign-off round, all traceability rows for the screen | `Code_Review/{screen}.md` (current state), `Code_Review/{screen}.history.md` (append). The registry status, the issue rows and the `Code_Review/README.md` index row are returned as intended rows; the parent writes them at update gate 3 |
| 6 | What `screen_record.py` reads: the Stage 5 review, the test results, the latest UI sign-off round and its committed baselines, the registry, the decision queue | `Final_Acceptance/{screen}.md`: the generated block, then the user's decision once they answer, and its index row. **Not** the registry — `verified` is granted at Stage 5 |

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
| Backfill mode produced code without a request | Reject the changes; re-run the stage document-only; log a process issue |
| Lint fails on untouched files in Backfill | Log a tooling issue; do not block; reviewer decides |
| Stage 3a or 3b lint red on touched files | Fix in that stage; do not advance |
| Stage 4a tests red | Fix in 3a, re-run 4a |
| Stage 4b requires a backend that is not running | Stop 4b, report the blocker; a backend serving Stage 3a's code is a prerequisite |
| Stage 4b E2E flaky | Re-run once; if still failing, record as a blocker with the exact command rather than weakening the assertion |
| A visual comparison fails after UI sign-off | A finding with Playwright's diff image. Never `--update-snapshots` to make it pass; a wanted change of look needs a new sign-off round |
| The user asks for a UI change after Stage 5 approval | Reopen UI sign-off (3b, 4b, a round); then one diff-only review iteration |
| Reference data unavailable | Record the parity limitation with a rerun command and continue to Stage 5 with that status visible |
| `screen_record.py --check` reports a stale or missing block | Rerun `--write` for that file at the stage that writes it; never edit inside a block |
| Gate HIGH finding | Block; prompt `examine` / `defer` / `cancel` |
| Gate MEDIUM or LOW finding | Continue; file a `traceability` row; reviewer confirms at Stage 5 |
| `examine` makes no progress after three rounds | Escalate; only `defer` or `cancel` remain |
| Stage 5 blocker | Return to the appropriate coding stage; re-run affected downstream stages |
| Stage 5 finding is a business-rule ambiguity | Stop. File a `business` row in `Known_Issues.md`, get the owner's answer, then re-plan from Stage 2 and re-run downstream |

<!-- /card -->
<!-- card: s2 s3a s3b s4a s4b s5 s6 orch -->
## Idempotency

Every stage is idempotent. Re-running refreshes the artifact against current evidence and code; it does not duplicate work. A pre-existing artifact is never the source of truth — current code and current evidence are. Prior reviewer notes and open decisions are preserved on refresh.

This property is what makes recovery from an interrupted run cheap: re-invoke the pipeline for the same screen and it resumes by observing which artifacts already exist.

A stage agent that a usage or rate limit stopped is resumed, not replaced: send a message to the same agent (`SendMessage` to its id) and it continues from the work it saved. A new dispatch starts the stage over at the full cost of its context. Say in the run log that the limit interrupted the stage and that wall time spans the pause.

<!-- /card -->
<!-- card: s3a s3b s5 orch -->
## Loop Handling

A Stage 5 blocker sends the pipeline back to a coding stage. Iterations must stay traceable and must not double reviewer cost each pass.

- **Changelogs.** `Coding_Records/{screen}.md` carries an append-only changelog table near the top, and the review's lives in `Code_Review/{screen}.history.md`: iteration, date, trigger, files touched, lint and test results, blockers filed and resolved. Never delete a prior row.
- **The review file holds the current state.** `Code_Review/{screen}.md` holds the current review only: the findings still open and those the latest iteration closed. Every superseded findings table moves to `Code_Review/{screen}.history.md`, append-only. A file each iteration appends to and the next reads in full grows with every pass; the reviewer reads the history only to look up a finding's earlier disposition by its number.
- **Diff-only review.** From the second iteration on, the reviewer scopes the review to the files listed in the latest coding-record iteration. Checklist items already passing carry forward, marked as carried. A new blocker may only be filed if the latest changes introduced it or it was genuinely missed earlier — the reviewer states which.
- **Bounded.** Maximum three review iterations per run, counting Stage 5 iterations driven by review findings. If blockers remain, halt and escalate. An iteration that changes nothing is not a new iteration.
- **UI rounds are not review iterations.** A request about the look goes through UI sign-off: all of it in one batch to 3b, then 4b and a new sheet. Rounds are the user's loop and have no limit. Sent through review instead, each such request costs a full review iteration and spends the bound on taste.

<!-- /card -->
<!-- card: s2 s3a s3b s4a s4b s5 orch -->
## Abort And Cleanup

When a run aborts mid-stage, clean up before telling the user it stopped.

| Aborted in | Cleanup |
|---|---|
| Stage 2 | Delete a half-written artifact created in this run; restore from version control if it pre-existed. Write to the registry or issue log only if the cause is system-level |
| Stage 3a or 3b, Greenfield | List changed and untracked files under the target root. Delete files created in this run; restore files that were edited. Delete or restore the coding record. Report exactly what was reverted |
| Stage 3a or 3b, Backfill | Code changes should not exist. If they do, revert them and log a process issue recording the violation |
| Stage 3a or 3b, Refresh | Restore the coding record from version control |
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
<!-- card: s2 s3a s3b s4a s4b s5 s6 -->
## Scope Boundaries

**In scope:** per-screen backend implementation, per-screen frontend implementation, tests for both, the review gate, the acceptance gate, coverage traceability, and the documentation artifacts listed in the pipeline table.

**Out of scope:**

- Merge governance and post-merge verification. An accepted Stage 6 means *ready to merge*, not *merged*. Who merges, under what branch policy, and how post-merge verification happens stays with the team.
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
├── PROJECT_CONFIG.md         ← L3: all project-specific values (read first)
├── MASTER_WORKFLOW.md        ← L1: this file
├── TRACEBACK_GATES.md        ← L1: coverage gate specification
├── LEGACY_EVIDENCE.md        ← L2: Access variant evidence taxonomy
├── Screens_Registry.md       ← screen ↔ key ↔ module ↔ status_be ↔ status_fe
├── Known_Issues.md           ← cross-screen issue and decision log
├── Screen_plans/             ← Stage 2 artifacts
├── Coding_Records/           ← Stage 3a + 3b artifacts
├── Test_Instruction/         ← Stage 4a + 4b artifacts
├── Code_Review/              ← Stage 5 artifacts
├── Final_Acceptance/         ← Stage 6 artifacts
├── Bug_Reports/              ← single-screen defects, filed at any stage, no gate
└── (evidence directories and rule documents per PROJECT_CONFIG.md)
```
<!-- /card -->
