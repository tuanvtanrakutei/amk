---
name: modernize-screen
description: "Run the end-to-end legacy Access modernization pipeline for one screen or several in parallel — computed scope, screen plan, backend coding, frontend coding, tests, and review. Trigger when the user wants to implement, refresh, test, or review a screen of a legacy Access application being rebuilt as Django REST plus React. Examples: \"/ak:modernize-screen OrderInquiry\", \"continue screen X\", \"implement the next screen\", \"implement screen X\", \"refresh the pipeline for screen Y\", \"implement the frontend for screen Z\", \"review screen W\", \"implement X and Y in parallel\"."
---

# Modernize One Screen

You are running the modernization pipeline for one or more screens of a legacy Microsoft Access application. The authoritative orchestration document is `MASTER_WORKFLOW.md`.

The pipeline manuals named here by bare filename (`MASTER_WORKFLOW.md`, `TRACEBACK_GATES.md`,
`LEGACY_EVIDENCE.md`, the coding and testing rule documents, `CONVENTIONS.md`) ship with this plugin in
`${CLAUDE_PLUGIN_ROOT}/modernize/docs/`. Read a manual from the project's docs directory only when the
project keeps its own copy there under the same name; otherwise read the plugin's. Their `{{...}}` keys
resolve from `PROJECT_CONFIG.md`.

## Step 1 — Read The Project Configuration First

Before anything else, locate and read `PROJECT_CONFIG.md`. Every path, command, and convention you need is defined there, and none of it may be guessed.

If you cannot find it, ask the user where it is. If a value you need is still an unfilled `{{...}}` placeholder, stop and ask the user to complete that row — do not substitute a plausible default. A wrong path silently writes files into the wrong place, and a wrong command silently reports a passing test suite that never ran.

## Step 2 — Parse The Request

Identify three things:

1. **Screens.** One or many. Match them against `Screens_Registry.md` using the `screen` column verbatim.
2. **Intent.**
   - `implement` (default) — run the full pipeline. On a screen that already has artifacts this resumes: the run modes (Step 4) decide what each stage does, so "continue screen X" needs no other intent
   - `refresh` — Refresh mode; reconcile artifacts against current code
   - `review only` — Stage 5 alone, after verifying upstream gates passed
   - `test only` — Stage 4 alone, after verifying upstream gates passed
   - `accept only` — Stage 6 alone, requiring an approved Stage 5 verdict
3. **Track.** `both` (default), `backend only` (Stages 3a and 4a), or `frontend only` (Stages 3b and 4b, which require the backend artifacts to already exist).

If no screen was named ("implement the next screen"), read `Screens_Registry.md` and offer the first few rows by `priority` whose `status_be` or `status_fe` is not `verified`, as a numbered list, and wait for the choice. Choosing which screen is the user's decision; listing the candidates is yours.

If the request is otherwise ambiguous — a screen name that does not match, an unclear track — stop and ask before doing any work, offering the closest registry names when a name does not match.

## Step 3 — Read The Orchestrator

Read `${CLAUDE_PLUGIN_ROOT}/modernize/cards/parent.md` and every part it names (part 1's header lists them; a card larger than one read is split). It is generated from the manuals and holds what the parent needs: pre-flight, run modes, registration, and the orchestrator sections of `MASTER_WORKFLOW.md`. Open a `MASTER_WORKFLOW.md` section (named on the card's `Source:` lines) only when the card does not settle a question; `MASTER_WORKFLOW.md` stays the authority. Between them they define:

- The pipeline: Stage 0 handoff, Stages 1 through 6, where 3a/3b and 4a/4b split, and why Stage 5 review is separate from Stage 6 acceptance
- Run Modes, resolved separately as `doc_mode`, `be_mode`, and `fe_mode`
- Pre-Flight Check, including the concurrent-activity soft lock
- Agent-Assisted Registration for unregistered screens
- Parallelism Rules
- Update Gates for the registry and the issue log
- Traceback Gates G1, G2, G3, and G4 — summarized there, specified fully in `TRACEBACK_GATES.md`
- Loop Handling, Abort and Cleanup, and the scope boundaries

The legacy variant's evidence rules are in `LEGACY_EVIDENCE.md`, which the stage cards carry. What counts as complete evidence for a `.adp` differs from a split `.accdb`, and the G2 evidence sub-check measures against that difference.

If these documents disagree with anything you believe about this project, the documents win. Each stage's own rules live in its card (`plan`, `code-be`, `code-fe`, `test-be`, `test-fe`, `review`, `accept`) under `${CLAUDE_PLUGIN_ROOT}/modernize/cards/`, each with its stage's README template (agent prompt, required structure, writing rules); the stage agents read those, every part, not the parent. A stage agent reads the project's stage README only for its overrides and index.

## Step 4 — Pre-Flight, Batched

Issue these reads in one message rather than one at a time:

1. `PROJECT_CONFIG.md` — resolve every placeholder
2. `Screens_Registry.md` — locate each requested screen's row
3. `Known_Issues.md` — grep for each screen name and module, paying attention to `type: traceability` rows
4. The evidence directories declared in the config, filtered for each screen
5. The table mapping document
6. The project's own rule documents, if the config names any beyond the plugin manuals; the stage cards carry the plugin's
7. `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_decisions.py" --queue <AK_RUN_DIR> --screen "<screen>"` for each screen, when a `*_DecisionQueue.json` exists (every script that takes the extraction folder accepts `--ak` and `--queue` alike, and every one that takes the docs folder `--docs` and `--docs-dir`; a relative folder resolves from the repository root). Exit `1` means an unanswered item with no default names the screen: stop and report it, as for a blocker row. Exit `0`: announce how many items proceed on a default, and plan on those defaults (`MASTER_WORKFLOW.md` Pre-Flight Check, step 8)

Then, for each screen, resolve and announce the three run modes in one line, for example:

> *Screen OrderInquiry — doc_mode: Backfill, be_mode: Backfill, fe_mode: Greenfield. Backend shipped; documentation and the whole frontend are missing.*

If a screen is absent from the registry, run **Agent-Assisted Registration**: detect the row from evidence and existing code, present it as plain text, and wait for `ok`, `edit field=value`, or `cancel`. Write the row only on `ok`. Never halt with a bare request for the user to edit the file by hand — detection is your job, and the scope decision is theirs.

## Step 5 — Route

### Single screen

Run the master prompt from `MASTER_WORKFLOW.md` §"Master Agent Prompt", stages in order, honoring each stage's closing gate. Each stage runs as a subagent with the model that suits it, reading only its card, so no agent carries every manual:

| Stage | Agent | Model | Card |
|---|---|---|---|
| 1-2 scope and screen plan | `ak:planner` | opus | `plan` |
| 3a backend | `ak:backend-coder` | sonnet | `code-be` |
| 3b frontend | `ak:frontend-coder` | sonnet | `code-fe` |
| 4a / 4b tests (one dispatch per track) | `ak:tester` | sonnet | `test-be` / `test-fe` |
| 5 review | `ak:reviewer` | opus | `review` |
| 6 acceptance | you, not an agent | | `accept` |

Dispatch them in stage order, with the overlaps `MASTER_WORKFLOW.md` Rule 2 allows: 3a beside 3b on a frozen contract, 4a beside 4b, and the legacy half of parity from G2. Open every dispatch with the output of `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/stage_brief.py" --docs <docs> --screen <screen> --stage <card>`. It holds the plugin's absolute path, the screen's registry row, every config value the stage's card uses, and the evidence tier with its gate command. Stage agents' shells do not set `CLAUDE_PLUGIN_ROOT`, so every card command failed as written until an agent was handed the path; agents also skimmed the config instead of reading their keys. Pass also the pre-flight result (the screen's registry row, the three run modes, the screen's open `Known_Issues.md` rows, the decision-queue summary, the evidence tier), `AK_RUN_DIR`, and the previous stage's handoff. Pre-flight runs once per screen, here in the parent; stage agents do not repeat it and stop and report if the handoff lacks something they need. Run gate scripts and pre-flight commands through `ak:gate-runner`, which reports exit codes and findings and decides nothing. The parent applies the registry and issue-log update gates from the agents' intended rows, prompts the user, and runs Stage 6 itself because acceptance is the user's decision. Stage 5 goes to a fresh agent, never the one that coded. In every dispatch and every relay of findings, use the review template's severities only, `blocker`, `should-fix`, `nit`, `follow-up`; a second vocabulary (major, minor, note) makes the reviewer's findings and the acceptance page disagree. The reviewer returns the registry, issue and `Code_Review/README.md` index rows as intended rows, and you write them at update gate 3: one writer per file.

Gates:

- G1 after Stage 1, G2 after Stage 2, G3 after Stage 3b, G4 after Stage 4 (the `test-screen` skill runs it)
- On a HIGH gate finding, prompt the user with `examine` / `defer` / `cancel` and wait
- On MEDIUM or LOW, file a `traceability` row and continue
- Look questions after G2 and before 3b, on a frontend track: the planner returns the questions of the plan's §4.7 Look (columns and order, widths, alignment, number and date formats, headings, the four data states, keyboard), each with a default and its source. Ask the user once, numbered, with the to-be wireframe and the reference screen's screenshot as references, and wait; never answer them. Record each answer, or the default accepted, with the user's name and the date in §4.7, then dispatch 3b. 3a need not wait. On a measured run, look questions answered here left the reviewer no look finding; a default the user rejects only at UI sign-off costs a 3b and 4b round
- Parity differences after 4a: the tester returns each with a proposal, never an approval. Ask the owner once, numbered, every difference of the screen; record each approval with the owner's name and date in its case's `approvedDifference`, have parity, G4 and `screen_record.py --only test` rerun, and write a `traceability` row marked `wont_fix` per accepted difference
- UI sign-off after Stage 4 on a frontend track: the tester returns the sheet's path (under `.ak/ui-signoff/`) and has written the round into `Test_Instruction/{screen_key}/ui-signoff.json`; ask the user once (`accepted`, or a numbered list of changes naming the states) and wait. The built screen is judged against the look answers already in §4.7. When they answer, add `"decision"` (exactly `accepted`, or their list), `"by"` and `"date"` to that round in the json. Changes go to `ak:frontend-coder` in one batch, then 4b again: a UI round, not a review iteration. On `accepted`, commit the candidates as the baseline before Stage 6, then rerun `screen_record.py --write --only coding` (the commit changed the files the record lists). Never answer it yourself, and do not start Stage 5 on the frontend before `accepted`
- Apply the registry and issue-log update gates at the moments defined, and nowhere else. After each status write, rerun `screen_record.py --write --only coding` for the screen: the coding record's status block reads the registry

**Stage 6** is yours and generated. On a frontend track the accepted baselines must be committed first: the page compares each state's committed file with the sha256 the accepted round recorded, and a difference is `fix required`. Run `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_record.py" --docs {{DOCS_DIR}} --screen "<screen>" --ak <AK_RUN_DIR> --only accept --write`, which writes `Final_Acceptance/{screen}.md` from the files; no agent writes it and no role is played. On `fix required` or `test rerun required`, route back without asking. Otherwise show the user the recommendation with the rule that fired, the open findings, and every default with its `if_wrong` (they accept those along with the screen), ask once, and wait. Write their decision, name, date and words in the page's User Decision only after they answer.

**Escalation.** A stage agent that fails the same gate twice is re-dispatched once with `model: opus` and the failure output before you stop and report. A stronger model is the cheap second try; a third failure is a finding for the user, not another retry.

**Without these agents.** A runtime that has no agent dispatch (or does not load these definitions) runs the same way inline: for each stage, read that stage's card yourself, every part, and carry the stage out in the current context. The card, not the full manuals, is still the instruction set.

### Multiple screens

Do not improvise the orchestration: it is code. `${CLAUDE_PLUGIN_ROOT}` is the plugin root, and `<batch>` is the folder the plan names (`.ak/batches/<id>/`, which git must ignore).

1. **Plan.** Run `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/plan_batch.py" --repo . --docs <docs dir> --screens "<screen>,<screen>"`. It resolves each screen against the registry, holds the ones that cannot run and says why (unregistered, blocked, an open blocker row, already verified: pass `--refresh` to refresh one), partitions the rest by `module`, and writes `batch.json` and one envelope per group. Screens that share a frontend layout, route group or store belong in one group, and the registry does not say which: ask the user, or read the code, and pass `--same-group "<screen>,<screen>"`; never guess. A held screen that is only unregistered goes through Agent-Assisted Registration, then plan again. A group's write scope is the module's backend and frontend folders from `PROJECT_CONFIG.md`; a project whose stages also write elsewhere (an end-to-end suite and its snapshot folder, shared constants) names those with `--extra-write` or an optional `GROUP_EXTRA_WRITE_PATHS` row, `{module}` and `{screen_key}` filled in, or a correct group is reported as having written outside its scope. Report the plan to the user before any stage runs.
2. **Execute.** A group runs Stages 1 to 4b, one screen after another, and stops: Stage 5 is a fresh reviewer's, after the user's UI sign-off, and Stage 6 is yours. Either dispatch each group as an agent with `templates/group-agent-prompt.md` plus its envelope, or, for a batch nobody watches, run `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/run_batch.py" --batch <batch>`, which runs each group as a headless session (`--dry-run` first: it prints every command and the budgets). A headless session costs about 0.15 USD before it does any work and `--model sonnet` is its default; judge a run from `run.json`, never from an exit code. Group agents read the stage cards, as above, not the full manuals, and the test commands of 4a and 4b run through `stack_lock.py` so two groups never share the stack's test database at once.
3. **Collect.** Run `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/collect_batch.py" --batch <batch> --repo . --write`. It reads every handoff, checks each against its group's `write_paths` and the working tree against all of them, and writes `report.md`: blockers first, then the numbered HIGH findings, the UI sign-off sheets, and the intended registry and issue rows.
4. **Decide once.** Prompt the user **once** with the report's numbered HIGH findings, and once with the UI sign-off sheets (one numbered section per screen), then dispatch the decisions back. A group does not stop for look questions: it builds to the plan's §4.7 defaults and lists the questions still pending in its handoff; ask them with the sheets, and an answer that differs from a default is a change for that screen's UI round. Subagents never prompt the user.
5. **Write the shared files yourself.** Write the intended registry and issue rows from the report at the update gates; an intended row is a request, not a record. Never let two agents write the registry or the issue log at the same time.
6. **Review and accept.** After sign-off, send each green screen's Stage 5 to a fresh `ak:reviewer`, then Stage 6 as for a single screen.

`MASTER_WORKFLOW.md` §"Multi-Screen Batch" remains the explanation of why. On a conflict, that document wins and the JSON is the bug.

## Step 6 — Report

After each stage, post one paragraph: what was produced, the closing gate result with finding counts per sub-check, and the next stage.

At the end, post: a link to every artifact, the verdict, the registry status changes applied, open follow-ups, and a count of traceability rows filed, resolved, deferred, and marked will-not-fix.

On an abort, follow the cleanup policy for the stage you were in, then report exactly which files were reverted, which were deleted, and which were left in place — plus any command the user must run themselves.

## Hard Rules

1. **Read `PROJECT_CONFIG.md` before anything else.** Never guess a path, command, or convention.
2. **Never skip pre-flight**, however urgent the request sounds.
3. **In Backfill mode, do not write code.** Document what exists. If the user wants new behavior, they will say so explicitly.
4. **Never parallelize stages within one screen,** with three exceptions (`MASTER_WORKFLOW.md` Rule 2):
   - 3a with 3b, when the screen plan marks the backend contract frozen;
   - 4a with 4b, once both coding stages have closed, with 4a's suites under the stack lock;
   - the legacy half of parity, from G2.
5. **Never parallelize screens sharing a module**, or sharing frontend layout or state.
6. **Never write the registry or the issue log outside the defined update gates.**
7. **Never close an issue row** without naming the change or review that resolved it.
8. **Never set a track status to `verified`** before Stage 5 approves it. `implemented` is set at the end of a coding stage and means only that code exists (`MASTER_WORKFLOW.md` §Update Gates For Registry And Issue Log).
9. **Stop rather than invent a model or a migration** when the target schema lacks something. Follow the project's escalation rule and record it.
10. **Stop rather than proceed without evidence.** Implementing a screen with no legacy evidence is redesign, which is outside this pipeline.
11. **Do not weaken a test to make it pass**, and do not report an environment blocker as a functional failure.
12. **Report failures plainly.** A red lint or test result stated honestly is useful; one hidden behind an optimistic status makes every later approval worthless.
