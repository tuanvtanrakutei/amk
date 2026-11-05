# {{PROJECT_NAME}} Documentation

> **Template.** Copy to `{{DOCS_DIR}}/README.md` and fill every `{{...}}`. This is the entry
> point a person opens first; it does not replace `MASTER_WORKFLOW.md`, it routes to it.

This folder holds all design, planning, and review documentation for **{{PROJECT_NAME}}** —
{{SUBSYSTEM_CODE}} modernized from a legacy {{LEGACY_VARIANT}} Access application into
Django REST + React.

If you are new to this folder, read this README first. It points you to the right detailed
document for what you actually need. Do not start by opening `MASTER_WORKFLOW.md` cold — it is
the operational manual, not the introduction.

## 1. Quick Start — "I want to ..."

| I want to ... | Go to |
|---|---|
| Implement a screen end-to-end | The `modernize-screen` skill, or follow `MASTER_WORKFLOW.md` directly |
| Run just one stage | The `plan-screen`, `code-screen`, `test-screen`, or `review-screen` skill |
| Check where a screen stands without starting anything | The `screen-status` skill |
| See everything that waits on a person: decisions, errata, owner reviews | `Review_Queue.md`, written by the `review-queue` skill |
| Take the decisions a kind of screen needs before it is built | The `owner-review` skill |
| See which screens exist and their status | `Screens_Registry.md` |
| Check open bugs, tasks and cross-screen Q&A | `Known_Issues.md` |
| See every decision taken for the new system, and who took it | `decisions/register.json`, rendered in `decisions/README.md` |
| See what the screens measured that corrects the extraction | `errata.json` |
| Look up backend coding rules | `{{BACKEND_RULES_DOC}}` |
| Look up how to test a screen's backend | `BACKEND_TESTING.md` |
| Look up how to test a screen's frontend | `FRONTEND_TESTING.md` |
| Look up code style (naming, type hints, tests, logging) | `{{CONVENTIONS_DOC}}` |
| Look up DB table or field name | `{{TABLE_MAP_DOC}}` |
| Find legacy evidence (form, screenshot, report) | `{{EVIDENCE_CODE_DIR}}`, `{{EVIDENCE_UI_DIR}}`, `{{EVIDENCE_OUTPUT_DIR}}` |
| Find what somebody said a thing is for | `{{EVIDENCE_INTERVIEW_DIR}}`, `{{EVIDENCE_DOCUMENT_DIR}}` - the only two classes that can carry a claim about meaning, usage or intent |
| See what one screen has to cover, and what is still undecided about it | `screen_scope.py` and `screen_decisions.py`: computed from the extraction's registers, nothing to open |
| Understand the technical design for one screen | `screens/<screen_key>/contract.md` |
| Run or check tests for one screen | `screens/<screen_key>/tests.md`, and its `evidence/` folder |
| See the review verdict for one screen | `screens/<screen_key>/code-review.md` |
| Answer, or read, the owner's decision on one screen | `screens/<screen_key>/owner-review.md` |
| Report a bug | A row in `Known_Issues.md` |

If your question is not above, open `MASTER_WORKFLOW.md` — it is the catch-all reference.

## 2. The Pipeline At A Glance

Every screen passes through five stages with four Traceback Gates (G1, G2, G3, G4) between them,
then one owner review. Stage 1 is computed from the extraction and writes nothing; Stages 2–5
write the screen's contract, its tests and evidence, and its code review. Each gate verifies
coverage and routes issues to `Known_Issues.md`. After Stage 5 approves, the owner answers one
page per screen, and an accepted screen is ready to merge.

```mermaid
flowchart LR
    A["1. Scope<br/>(computed)"] --> G1{{"G1<br/>Evidence"}}
    G1 --> B["2. Contract<br/>(BE + FE)"]
    B --> G2{{"G2<br/>Rules"}}
    G2 --> C3a["3a. Backend coding"]
    G2 --> C3b["3b. Frontend coding"]
    C3a --> G3{{"G3<br/>API + UI"}}
    C3b --> G3
    G3 --> D4a["4a. Backend test"]
    G3 --> D4b["4b. Frontend test"]
    D4a --> G4{{"G4<br/>Verification"}}
    D4b --> G4
    G4 --> E["5. Review"]
    E -->|blocker| C3a
    E -->|approved| O["Owner review"]
    O -->|changes| C3b
    O -->|accept| F["Ready to merge"]
```

Key design choices:

- **Test runs before Review.** A reviewer needs test evidence to judge legacy parity. Reviewing on red tests is not reviewing.
- **No owner question during a stage.** A stage applies a stated default, records it as a decision, and goes on. The owner is asked twice: once per kind of screen before a run (the `owner-review` skill), and once per screen after Stage 5 (the owner review). Actions with an effect, such as capturing from the legacy runtime or starting the stack, are granted once in `PROJECT_CONFIG.md` §14.
- **Facts are generated, decisions are registered, prose is written only where there is reasoning.** A status typed by hand is the line that goes stale.
- **Stages overlap only where `MASTER_WORKFLOW.md` "Parallelism Rules" allows**: 3a beside 3b on a frozen contract, 4a beside 4b, and different-module screens in a batch.
- **Traceback Gates G1/G2/G3/G4** catch coverage and verification gaps between stages. HIGH findings block and ask; MEDIUM/LOW file to `Known_Issues.md` and continue; the Stage 5 reviewer confirms.
- **The pipeline is idempotent.** Running it again on the same screen refreshes the artifacts against current code and evidence. Recorded decisions are kept.

## 3. Run Modes

A screen has **two independent tracks**, each with its own mode:

| Mode | Governs | Trigger |
|---|---|---|
| `doc_mode` | Stage 2 | Whether the screen's contract exists and is current |
| `be_mode` | Stages 3a, 4a | `status_be` in `Screens_Registry.md` |
| `fe_mode` | Stages 3b, 4b | `status_fe` in `Screens_Registry.md` |

Each resolves independently to **Greenfield** (write new), **Backfill** (document existing code
only, no new code without an explicit request), or **Refresh** (reconcile against current
code/evidence). A screen with a shipped backend and an unstarted frontend is `be_mode: Refresh,
fe_mode: Greenfield` — a normal state, not an error.

## 4. Doc Map

### Top-level (cross-cutting)

Two kinds of file. **This folder holds the project's own state**: its configuration, its
registry, its issue log, its decisions and every per-screen artifact - the files a team shares
and edits. **The pipeline manuals ship with the `ak` plugin** (`modernize/docs/` in the plugin),
at the installed version - `KIT_VERSION` is the lowest one this project accepts - and are not
copied here; the skills read them from the plugin. A manual this project has to change is kept
here under the same name, and is read instead.

| File | Where | Audience | Role |
|---|---|---|---|
| `README.md` (this file) | here | Everyone | Entry point and quick start |
| `PROJECT_CONFIG.md` | here | Everyone | Every project-specific value the pipeline resolves, and the standing permissions |
| `MASTER_WORKFLOW.md` | plugin | Agent / tech lead | Operational manual — stages, modes, parallelism, the owner review, cleanup |
| `TRACEBACK_GATES.md` | plugin | Agent / reviewer | Full gate spec — severity ladder, classification, anchor format |
| `LEGACY_EVIDENCE.md` | plugin | Agent | Evidence taxonomy for `{{LEGACY_VARIANT}}`, Stage 0 handoff contract |
| `BACKEND_CODING.md`, `BACKEND_TESTING.md`, `FRONTEND_CODING.md`, `FRONTEND_TESTING.md`, `CONVENTIONS.md`, `PHASE_OUTPUT_GUIDE.md` | plugin | Agent | Coding and testing rules, conventions, where the extraction's outputs are |
| `ARCHITECTURE.md` | here | Everyone | Fixed architecture and scope boundary — non-negotiable |
| `Screens_Registry.md` | here | Everyone | Screen ↔ key ↔ module ↔ priority ↔ status; the index of `screens/` |
| `Known_Issues.md` | here | Everyone | Bugs, tasks left to do, cross-screen issues, gate findings |
| `Known_Issues_Archive.md` | here | Everyone | Closed rows aged out of the active log |
| `External_Dependencies.md` | here | Everyone | Asks of other teams or systems, and what each blocks |
| `decisions/` | here | Everyone | `register.json`: every decision of the modernization, with its state and who answered; the ADRs beside it |
| `errata.json` | here | Agent / owner | Legacy facts the screens measured that contradict or extend the extraction |
| `Review_Queue.md` | here | Everyone | Everything waiting on a person, generated |
| `{{TABLE_MAP_DOC}}` | here | Developer | DB schema, table and field names |

### Per-screen folders (`screens/<screen_key>/`)

One folder per screen, named by its key; `screens/README.md` describes it.

| File | Written at | Audience | Role |
|---|---|---|---|
| `contract.md` | Stage 2 | Developer / reviewer | Legacy baseline, backend + frontend contract, mapping, gap matrix |
| `tests.md` | Stages 4a/4b | QA / developer | Coverage, parity cases, manual rows; every status generated |
| `evidence/` | Stages 3–4 (scripts) | Agent / reviewer | Results, stamps, canaries, parity cases, UI states, coding facts |
| `code-review.md` | Stage 5 | Reviewer / tech lead | Verdict and findings; earlier iterations in `code-review.history.md` |
| `owner-review.md` | After Stage 5 | Owner | The owner's one page, generated; answered in place |
| `assets/` | After Stage 5 | Owner | The legacy screenshots the owner review shows |

### Cross-cutting rule documents

| Document | Role |
|---|---|
| `{{BACKEND_RULES_DOC}}` | Backend coding rules — read at Stage 3a |
| `{{FRONTEND_RULES_DOC}}` | Frontend coding rules — read at Stage 3b |
| `BACKEND_TESTING.md` | Backend test method — read at Stage 4a |
| `FRONTEND_TESTING.md` | Frontend test method — read at Stage 4b |
| `{{CONVENTIONS_DOC}}` | Language-level style |
| `{{EVIDENCE_CODE_DIR}}` / `{{EVIDENCE_UI_DIR}}` / `{{EVIDENCE_OUTPUT_DIR}}` | Raw legacy evidence |
| `{{EVIDENCE_INTERVIEW_DIR}}` / `{{EVIDENCE_DOCUMENT_DIR}}` | Recorded answers and supplied business documents |
| `{{API_COLLECTION_DIR}}` | QA handoff artifacts, or `n/a` |

## 5. Common Commands

### Single screen, end-to-end

Invoke the `modernize-screen` skill, or describe the goal directly — "implement screen
{screen}", "refresh the pipeline for {screen}". The agent reads `MASTER_WORKFLOW.md`, runs
Pre-Flight, resolves all three modes, executes the stages each mode calls for, and ends with the
owner review page.

### Single stage

Each row is a skill — invoke it by name, by its `/ak:<name>` slash form in Claude Code, or
by describing the request in plain language.

| Skill | Stages | Refuses without |
|---|---|---|
| `plan-screen` | 1–2 | (nothing upstream to check beyond evidence) |
| `code-screen` | 3a–3b | a two-contract screen contract with a populated gap matrix |
| `test-screen` | 4a–4b | the code of the track being tested, its lint gate closed |
| `review-screen` | 5 | (reviews whatever upstream artifacts exist, and says what's missing) |
| `owner-review` | before a run | nothing; it lists the decisions waiting on the owner |
| `screen-status` | none — read-only | nothing; always safe to run |
| `review-queue` | none — writes `Review_Queue.md` and `review_queue.json` only | a file it did not write in their place |

### Multiple screens in parallel

Describe the batch directly — "implement {screen1} and {screen2} in parallel". The agent
partitions by module (`orchestration/parallelism.json`), dispatches one group agent per module
group with an envelope from `templates/group-task-envelope.json`, and aggregates the per-screen
handoffs. See `MASTER_WORKFLOW.md` §"Multi-Screen Batch".

### Adding a new screen

You do not need to edit `Screens_Registry.md` by hand. When you ask the agent to work on a
screen that is not in the registry, it runs **Agent-Assisted Registration**: detects
`screen_key`, `module`, priority, and status from evidence and existing code, proposes a row,
and waits for `ok`, `edit field=value`, or `cancel`. Full flow in `MASTER_WORKFLOW.md`
§"Agent-Assisted Registration".

Edit the registry by hand only when adding a screen **proactively to future scope** during
release planning — a human scope decision, not a per-invocation task.

## 6. Who Answers Which Question

The owner is asked twice: before a run, once per kind of screen, for the decisions whose wrong
default would rerun coding to review on every screen of that kind; and after Stage 5, once per
screen, on its owner review page. Every other question is a default a stage records and the owner
answers on that page.

| Question type | Owner | Where it gets recorded |
|---|---|---|
| "What should this kind of screen do for the business?" (before a run) | PM / owner | `decisions/`, through the `owner-review` skill |
| "Is the legacy behavior intentional or a bug?" | PM (the decider) | The risk's disposition in the extraction's decision queue (`$ak decisions --decide`); the contract's gap matrix cites it |
| "Which default did this screen apply, and is it right?" | Owner | `decisions/register.json`, answered in the screen's owner review |
| "Is this difference from the legacy acceptable?" | Owner | A `difference` decision, answered in the owner review |
| "Did the screen measure the legacy right?" | Owner | `errata.json`, answered in the owner review |
| "Which model owns this table?" | Tech lead (cross-subsystem) | `Known_Issues.md` (type `data`) |
| "Should this be ORM or raw SQL?" | Tech lead | A `design` decision in `decisions/register.json` |
| "Is this change technically sound?" | Reviewer | `screens/<screen_key>/code-review.md` verdict |
| "Is this screen ready to merge?" | Owner | The final answer of `screens/<screen_key>/owner-review.md` |
| "Why does the test suite fail?" | Developer + tech lead | `screens/<screen_key>/tests.md`; a defect is a `Known_Issues.md` row |
| "What does this artifact mean?" | Anyone | This README, then `MASTER_WORKFLOW.md` |

## 7. Current Status

For live status, open `Screens_Registry.md`. Refresh the snapshot below by hand when it goes
stale — nothing keeps it in sync automatically.

- **Active screens:** {{fill: count}}
- **Future scope:** {{fill: count, or "none"}}
- **Modules touched:** {{fill: list}}
- **Known backlog:** {{fill: what's outstanding across most screens, or "none"}}

For known cross-screen issues, open `Known_Issues.md`.

## 8. Rules That Cannot Be Skipped

1. **Always read `MASTER_WORKFLOW.md` before starting end-to-end work.** The template files and the single-stage commands are stage-only.
2. **Always look up the screen in `Screens_Registry.md` first.** If absent, run Agent-Assisted Registration rather than guessing.
3. **Migrations follow `{{MIGRATIONS_POLICY}}`.** `owned`: a model change and its migration are committed together, and an applied migration is never edited. `per-environment`: migration files are never committed; the review records `dev_stack.py schema-diff`. `external`: never create a model or migration here — import from the owning module; if a needed field exists nowhere, stop and follow `{{MISSING_MODEL_ESCALATION}}`.
4. **Never mutate a reference or read-only database.** Read-only probes only, per `{{REFERENCE_DB_POLICY}}`.
5. **Never write code in Backfill mode without an explicit request.** Backfill produces documentation only.
6. **Never close a `Known_Issues.md` row without naming what resolved it.**
7. **Test before Review, and Review before the owner review.** Stage 4 must gate green (or `legacy_parity_blocked` with a reason) before Stage 5; the owner is asked only once Stage 5 approves.
8. **Never set `status_be` or `status_fe` to `verified` outside the Stage 5 verdict.** `implemented` means code exists; `verified` means review approved it. Conflating them makes the pipeline pick Refresh mode and skip the checks that would have found the gap.
9. **Update `Screens_Registry.md` and `Known_Issues.md` only at the Update Gates** defined in `MASTER_WORKFLOW.md` — never mid-stage, never by two writers at once.
10. **Never answer for the owner.** A default is recorded as a default; only the owner's own answer moves it to `accepted` or `changed`.

For the full rule set, see `MASTER_WORKFLOW.md` and `{{BACKEND_RULES_DOC}}`.
