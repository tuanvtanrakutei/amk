---
name: modernize-screen
description: "Run the end-to-end legacy Access modernization pipeline for one screen or several in parallel — computed scope, screen contract, backend coding, frontend coding, tests, review, and the owner review. Trigger when the user wants to implement, refresh, test, or review a screen of a legacy Access application being rebuilt as Django REST plus React. Examples: \"/ak:modernize-screen OrderInquiry\", \"continue screen X\", \"implement the next screen\", \"implement screen X\", \"refresh the pipeline for screen Y\", \"implement the frontend for screen Z\", \"review screen W\", \"implement X and Y in parallel\". A screen is named by its registry name; an application id such as A99 means the five-phase investigation, which is the investigate skill."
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

If the project has no `PROJECT_CONFIG.md` anywhere (it was never bootstrapped), do not ask for a path: say so and offer to run `bootstrap-project`, then continue with this request when it finishes. If one exists somewhere unexpected, ask where. If a value you need is still an unfilled `{{...}}` placeholder, stop and ask the user to complete that row — do not substitute a plausible default. A wrong path silently writes files into the wrong place, and a wrong command silently reports a passing test suite that never ran.

## Step 2 — Parse The Request

Identify three things:

1. **Screens.** One or many. Match them against `Screens_Registry.md` using the `screen` column verbatim.
2. **Intent.**
   - `implement` (default) — run the full pipeline. On a screen that already has artifacts this resumes: the run modes (Step 4) decide what each stage does, so "continue screen X" needs no other intent
   - `refresh` — Refresh mode; reconcile artifacts against current code
   - `review only` — Stage 5 alone, after verifying upstream gates passed
   - `test only` — Stage 4 alone, after verifying upstream gates passed
   - `owner review only` — the owner review alone, requiring an approved Stage 5 verdict
3. **Track.** `both` (default), `backend only` (Stages 3a and 4a), or `frontend only` (Stages 3b and 4b, which require the backend artifacts to already exist).

If no screen was named ("implement the next screen"), read `Screens_Registry.md` and offer the first few rows by `priority` whose `status_be` or `status_fe` is not `verified`, as a numbered list, and wait for the choice. Choosing which screen is the user's decision; listing the candidates is yours.

If the request is otherwise ambiguous — a screen name that does not match, an unclear track — stop and ask before doing any work, offering the closest registry names when a name does not match.

## Step 3 — Read The Orchestrator

Read `${CLAUDE_PLUGIN_ROOT}/modernize/cards/parent.md` and every part it names (part 1's header lists them; a card larger than one read is split). It is generated from the manuals and holds what the parent needs: pre-flight, run modes, registration, and the orchestrator sections of `MASTER_WORKFLOW.md`. Open a `MASTER_WORKFLOW.md` section (named on the card's `Source:` lines) only when the card does not settle a question; `MASTER_WORKFLOW.md` stays the authority. Between them they define:

- The pipeline: Stage 0 handoff, Stages 1 through 5, where 3a/3b and 4a/4b split, and the owner review after Stage 5, separate from the code review
- No owner question during a stage, errata, and the owner review
- Run Modes, resolved separately as `doc_mode`, `be_mode`, and `fe_mode`
- Pre-Flight Check, including the concurrent-activity soft lock
- Agent-Assisted Registration for unregistered screens
- Parallelism Rules
- Update Gates for the registry and the issue log
- Traceback Gates G1, G2, G3, and G4 — summarized there, specified fully in `TRACEBACK_GATES.md`
- Loop Handling, Abort and Cleanup, and the scope boundaries

The legacy variant's evidence rules are in `LEGACY_EVIDENCE.md`, which the stage cards carry. What counts as complete evidence for a `.adp` differs from a split `.accdb`, and the G2 evidence sub-check measures against that difference.

If these documents disagree with anything you believe about this project, the documents win. Each stage's own rules live in its card (`plan`, `code-be`, `code-fe`, `test-be`, `test-fe`, `review`) under `${CLAUDE_PLUGIN_ROOT}/modernize/cards/`; the plan, test and review cards carry the plugin's template of the artifact their stage writes (agent prompt, required structure, writing rules), and the coding cards carry none, because coders write no document. The stage agents read those, every part, not the parent. The owner review's method is in your own card, `parent`. A stage agent reads the project's `screens/README.md` only for its overrides.

## Step 4 — Pre-Flight, Batched

Issue these reads in one message rather than one at a time:

1. `PROJECT_CONFIG.md` — resolve every placeholder
2. `Screens_Registry.md` — locate each requested screen's row
3. `Known_Issues.md` — grep for each screen name and module, paying attention to `type: traceability` rows
4. The evidence directories declared in the config, filtered for each screen
5. The table mapping document
6. The project's own rule documents, if the config names any beyond the plugin manuals; the stage cards carry the plugin's
7. `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_decisions.py" --queue <AK_RUN_DIR> --screen "<screen>"` for each screen, when a `*_DecisionQueue.json` exists (every script that takes the extraction folder accepts `--ak` and `--queue` alike, and every one that takes the docs folder `--docs` and `--docs-dir`; a relative folder resolves from the repository root). Exit `1` means an unanswered item with no default names the screen: stop and report it, as for a blocker row. Exit `0`: announce how many items proceed on a default, and plan on those defaults (`MASTER_WORKFLOW.md` Pre-Flight Check, step 8)
8. `errata.py list --docs <docs> --state accepted` (in `${CLAUDE_PLUGIN_ROOT}/modernize/scripts/`): an erratum the owner accepted and nobody has applied yet means the extraction still states a fact a screen run proved wrong. Warn in the pre-flight line, name each such row, and pass them to the planner, who reads them before the extraction documents they correct (`MASTER_WORKFLOW.md` §Errata)
9. `PROJECT_CONFIG.md` §Standing Permissions: capturing from the legacy runtime and starting, restarting or stopping the dev stack are granted there once for the project. Use the grant; when the section has no `yes` for an action a stage needs, ask the user once and record the answer there, rather than asking again for every screen

Then, for each screen, resolve and announce the three run modes in one line, for example:

> *Screen OrderInquiry — doc_mode: Backfill, be_mode: Backfill, fe_mode: Greenfield. Backend shipped; documentation and the whole frontend are missing.*

If a screen is absent from the registry, run **Agent-Assisted Registration**: detect the row from evidence and existing code, present it as plain text, and wait for `ok`, `edit field=value`, or `cancel`. Write the row only on `ok`. Never halt with a bare request for the user to edit the file by hand — detection is your job, and the scope decision is theirs.

## Step 5 — Route

### Single screen

Run the master prompt from `MASTER_WORKFLOW.md` §"Master Agent Prompt", stages in order, honoring each stage's closing gate. Each stage runs as a subagent with the model that suits it, reading only its card, so no agent carries every manual:

| Stage | Agent | Model | Effort | Card |
|---|---|---|---|---|
| 1-2 scope and contract | `ak:planner` | opus | high | `plan` |
| 3a backend | `ak:backend-coder` | sonnet | medium | `code-be` |
| 3b frontend | `ak:frontend-coder` | sonnet | medium | `code-fe` |
| 4a / 4b tests (one dispatch per track) | `ak:tester` | sonnet | medium | `test-be` / `test-fe` |
| 5 review | `ak:reviewer` | opus; sonnet for a diff-only iteration | high; medium for a diff-only iteration | `review` |
| owner review, after 5 | you, not an agent | | | `parent` |

Dispatch them in stage order, with the overlaps `MASTER_WORKFLOW.md` Rule 2 allows: 3a beside 3b on a frozen contract, 4a beside 4b, and the legacy half of parity from G2. A screen that owns a report or an export needs a legacy output sample at G2, where its absence is HIGH: before the planner, look in `EVIDENCE_OUTPUT_DIR` for a sample of each report the Stage 1 scope names, and when there is none and §Standing Permissions grants legacy capture, dispatch the legacy tester to capture it first (`MASTER_WORKFLOW.md` §Rule 2). Open every dispatch with the output of `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/stage_brief.py" --docs <docs> --screen <screen> --stage <card>`. It holds the plugin's absolute path, the screen's registry row, every config value the stage's card uses, and the evidence tier with its gate command. Stage agents' shells do not set `CLAUDE_PLUGIN_ROOT`, so every card command failed as written until an agent was handed the path; agents also skimmed the config instead of reading their keys. Pass also the pre-flight result (the screen's registry row, the three run modes, the screen's open `Known_Issues.md` rows, the decision-queue summary, the evidence tier), `AK_RUN_DIR`, and the previous stage's handoff. Pre-flight runs once per screen, here in the parent; stage agents do not repeat it and stop and report if the handoff lacks something they need. Run gate scripts and pre-flight commands through `ak:gate-runner`, which reports exit codes and findings and decides nothing. The parent applies the registry and issue-log update gates from the agents' intended rows, runs the `adr.py record` and `errata.py record` commands that agents running side by side returned instead of running them (the register and the errata are one JSON file each), and runs the owner review itself after Stage 5, because the answer is the owner's. Stage 5 goes to a fresh agent, never the one that coded. In every dispatch and every relay of findings, use the review template's severities only, `blocker`, `should-fix`, `nit`, `follow-up`; a second vocabulary (major, minor, note) makes the reviewer's findings and the owner's page disagree. The reviewer returns the registry and issue rows as intended rows, and you write them at update gate 3: one writer per file.

**No owner question during a stage** (`MASTER_WORKFLOW.md` §No Owner Question During A Stage). On one measured screen the owner was asked six question sets while it was built, and answered the UI sign-off without opening the sheet: a question asked in the middle of other work gets a fast answer, not a considered one. So the agents apply a stated default, record it in `decisions/register.json`, and go on: the planner records each look and business question as a `default` with its `if_wrong` and cost to change, the testers each parity difference as a `difference` with its cause, the coders each deviation from the contract as a `deviation`, and 4b records the UI round in the evidence folder (`evidence/ui-states.json`) without asking. A blocker with no safe default stops that screen only. Decisions whose wrong default would rerun 3a to 5, such as the write and validation rules of the first entry screen, are taken before the run, once per kind of screen, through the `owner-review` skill.

Gates:

- G1 after Stage 1, G2 after Stage 2, G3 after Stage 3b, G4 after Stage 4 (the `test-screen` skill runs it)
- On a HIGH gate finding, prompt the user with `examine` / `defer` / `cancel` and wait
- On MEDIUM or LOW, file a `traceability` row and continue
- Apply the registry and issue-log update gates 1 to 4 at the moments defined, and nowhere else. After each status write, rerun `screen_record.py --write --only coding --base <the branch's base, e.g. origin/main> --ak <AK_RUN_DIR>` for the screen, with the same `--base` and `--ak` every time (without them the files block counts only uncommitted files and the decisions block reads no queue, and a coder's run and yours disagree): the coding facts in the evidence folder (`evidence/coding.json`) read the registry
- A defect found at any stage is an intended `Known_Issues.md` row, written by you; no stage writes a report file of its own

**The owner review, after Stage 5** (`MASTER_WORKFLOW.md` §Owner Review). It is yours and generated; no agent writes it and no role is played. Start it once the verdict is `approved` or `approved with follow-ups`:

1. Run `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/owner_review.py" write --docs <docs> --screen "<screen>" --ak <AK_RUN_DIR>` (plus `--legacy <png>` for the legacy screenshot it copies into the screen's assets). It writes the screen's owner review (`screens/{screen_key}/owner-review.md`): what the screen does, the recommendation `screen_record.py` computes, the screen's decisions, the look beside the legacy one, the differences from the legacy, the facts, and what the screen corrected in the extraction. On `fix required` or `test rerun required`, route back before you give the page to anyone.
2. Give the owner the page's path, and say that the answers go in its answer block: `accept` or `change: <what instead>` per decision and per erratum (an erratum may also be `reject`), and `FINAL: accept` or `FINAL: change: <the list>`. The older `ok`, `agree`, `disagree` and `changes:` still read. Do not ask the questions in chat, and never answer one yourself.
3. When the owner says they have answered, run `owner_review.py read --docs <docs> --screen "<screen>" --by "<owner>"`. It refuses a page that changed after it was written (the owner may have answered another page): write it again and give the new page. A missing FINAL is exit `1`: the owner has not finished.
4. Run `errata.py apply --docs <docs> --ak <AK_RUN_DIR>`: the errata the owner agreed with that carry a patch go into the extraction's registers by script, with no model. A row with no patch stays `accepted` and is reported as needing a person.
5. `FINAL: accept` means ready to merge. `FINAL: changes`: look changes go to `ak:frontend-coder` as one batch, then 4b, then one review iteration of that diff only; a business change goes back to the stage it touches. Then `owner_review.py write --force` (the earlier FINAL was read back, so `write` refuses without it), and the owner answers the new page. A parity difference answered `change:` keeps the case's `proposedDifference`, and the fix joins the batch. For every decision answered `change:`, `read` prints each line of the screen folder that names it (`adr.py cites`): the batch edits all of them, not the first section found. A decision that a later one replaces is marked with `adr.py supersede`, and an erratum a later one corrects with `errata.py supersede`, so the page shows only what holds.

**Review iterations.** Dispatch the first, whole review of a screen as declared (opus). Dispatch every later iteration that reviews only a diff (a fix round after Stage 5, the owner's change-of-look round) with `model: sonnet`, and `effort: medium` where the Agent tool takes an effort: the Agent tool's `model` overrides the agent's declared model, as in the escalation below. On one measured screen a diff-only review on sonnet took about 3.5 minutes and found what the opus review had found; the opus one cost about 211k tokens. Pass `--model sonnet` at `screen_metrics.py stage <stage> end`, so the report shows which model reviewed.

**Escalation.** A stage agent that fails the same gate twice is re-dispatched once with `model: opus` and the failure output before you stop and report. A stronger model is the cheap second try; a third failure is a finding for the user, not another retry.

**Without these agents.** A runtime that has no agent dispatch (or does not load these definitions) runs the same way inline: for each stage, read that stage's card yourself, every part, and carry the stage out in the current context. The card, not the full manuals, is still the instruction set.

### Multiple screens

Do not improvise the orchestration: it is code. `${CLAUDE_PLUGIN_ROOT}` is the plugin root, and `<batch>` is the folder the plan names (`.ak/batches/<id>/`, which git must ignore).

1. **Plan.** Run `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/plan_batch.py" --repo . --docs <docs dir> --screens "<screen>,<screen>"`. It resolves each screen against the registry, holds the ones that cannot run and says why (unregistered, blocked, an open blocker row, already verified: pass `--refresh` to refresh one), partitions the rest by `module`, and writes `batch.json` and one envelope per group. Screens that share a frontend layout, route group or store belong in one group, and the registry does not say which: ask the user, or read the code, and pass `--same-group "<screen>,<screen>"`; never guess. A held screen that is only unregistered goes through Agent-Assisted Registration, then plan again. A group's write scope is the module's backend and frontend folders from `PROJECT_CONFIG.md`; a project whose stages also write elsewhere (an end-to-end suite and its snapshot folder, shared constants) names those with `--extra-write` or an optional `GROUP_EXTRA_WRITE_PATHS` row, `{module}` and `{screen_key}` filled in, or a correct group is reported as having written outside its scope. Report the plan to the user before any stage runs.
2. **Execute.** A group runs Stages 1 to 4b, one screen after another, and stops: Stage 5 is a fresh reviewer's, and the owner review after it is yours. A group agent returns its `adr.py record` and `errata.py record` commands in its handoff; you run them. Either dispatch each group as an agent with `templates/group-agent-prompt.md` plus its envelope, or, for a batch nobody watches, run `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/run_batch.py" --batch <batch>`, which runs each group as a headless session (`--dry-run` first: it prints every command and the budgets). A headless session costs about 0.15 USD before it does any work and `--model sonnet` is its default; judge a run from `run.json`, never from an exit code. Group agents read the stage cards, as above, not the full manuals, and the test commands of 4a and 4b run through `stack_lock.py` so two groups never share the stack's test database at once.
3. **Collect.** Run `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/collect_batch.py" --batch <batch> --repo . --write`. It reads every handoff, checks each against its group's `write_paths` and the working tree against all of them, and writes `report.md`: blockers first, then the numbered HIGH findings, and the intended registry and issue rows.
4. **Decide once.** Prompt the user **once** with the report's numbered HIGH findings, then dispatch the decisions back. Nothing else is asked during the batch: the look, the parity differences and the defaults are each screen's decisions in the register, answered in its owner review. Subagents never prompt the user.
5. **Write the shared files yourself.** Write the intended registry and issue rows from the report at the update gates; an intended row is a request, not a record. Never let two agents write the registry or the issue log at the same time.
6. **Review, then the owner review.** Send each green screen's Stage 5 to a fresh `ak:reviewer`, then write each approved screen's owner review as for a single screen, and give the owner every page in one message.

`MASTER_WORKFLOW.md` §"Multi-Screen Batch" remains the explanation of why. On a conflict, that document wins and the JSON is the bug.

## Step 6 — Report

After each stage, post one paragraph: what was produced, the closing gate result with finding counts per sub-check, and the next stage.

At the end, post: a link to every artifact, the verdict, the owner review page's path (and the FINAL once read), the registry status changes applied, open follow-ups, the decisions and errata recorded, and a count of traceability rows filed, resolved and deferred.

On an abort, follow the cleanup policy for the stage you were in, then report exactly which files were reverted, which were deleted, and which were left in place — plus any command the user must run themselves.

## Hard Rules

1. **Read `PROJECT_CONFIG.md` before anything else.** Never guess a path, command, or convention.
2. **Never skip pre-flight**, however urgent the request sounds.
3. **In Backfill mode, do not write code.** Document what exists. If the user wants new behavior, they will say so explicitly.
4. **Never parallelize stages within one screen,** with three exceptions (`MASTER_WORKFLOW.md` Rule 2):
   - 3a with 3b, when the contract marks the backend contract frozen;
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
13. **Never ask the owner during a stage.** A question with a safe default is a recorded decision; the owner answers it in the owner review, and nobody but the owner answers that page.
14. **Never switch the shared checkout's branch.** Work on another branch, yours or a brief's, runs in a worktree of its own: `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/dev_stack.py" worktree up <branch>` (with `--backend` when the screen's backend code is on the branch), then `worktree exec` (`--backend` for backend commands), `worktree e2e` and `worktree down` (`MASTER_WORKFLOW.md` §Another Branch Runs In A Worktree Of Its Own). A brief you write for another branch names that command and the worktree's folder, and opens with `stage_brief.py ... --worktree <slug>`, whose commands reach the worktree's containers. In a session its host put in a worktree (Claude Code: `EnterWorktree`), enter the project worktree with its path before dispatching a coder, and say so in each brief; run a `git` command in a shell call of its own.
15. **A fix round reruns what it touched.** After Stage 4, a fix reruns the screen's own suites and spec and the specs `screen_specs.py` selects; the whole end-to-end suite runs once at the code Stage 5 reviews, and again before merge only if code changed after it (`MASTER_WORKFLOW.md` Stage 4b, Fix round).
