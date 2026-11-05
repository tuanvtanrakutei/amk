# Investigation-Side Backlog

Improvement notes for the `ak` investigation pipeline - acquisition, extraction,
fact derivation, and the phase contracts. The modernize plugin keeps its own list in
`modernize/BACKLOG.md`.

Each entry records what was observed, on what evidence, and what is not yet known.
An entry is only closed by a change plus the run that proves it, not by reasoning
that it should now work.

---

## Open

### A144 - migrations are committed by default; generating them per environment is the opt-in exception

**Done 2026-11-05**: `MIGRATIONS_POLICY` takes `owned` (the default), `per-environment` or `external`.
Under `owned` the coder runs `makemigrations` after a model change and commits the file with the screen,
never edits an applied migration, and Stage 3a closes on an empty `makemigrations --check --dry-run`,
which the reviewer runs again. `dev_stack.py up` runs `makemigrations` only under `per-environment`; under
`owned` it runs `migrate`, then `makemigrations --check`, and reports a missing migration without
generating it. Under `per-environment`, `dev_stack.py schema-diff [--base REF]` prints the schema
operations a change makes, and the code review records that output.

**Why:** the kit follows a standard git workflow. A project whose migrations are git-ignored and generated
on each environment has no file in a change that shows its schema change, so a reviewer cannot see a
dropped column or a new non-null field, and two environments can generate different migrations from the
same models. `up` used to run `makemigrations` on every project, which on an `owned` project generated
the migration a change forgot and hid that it was missing.

`schema-diff` takes the merge base of `HEAD` and the base branch, generates that commit's migrations in a
temporary copy, copies them into a temporary copy of `HEAD`'s backend (tracked and untracked files,
without what git ignores) and runs `makemigrations --check --dry-run -v 3` there: exit 0 no change, 3 the
operations are printed, 2 could not run. It runs in a one-off container of `BACKEND_SERVICE`
(`docker compose run --rm --no-deps` with the temporary folder mounted), or with `--local` with the
shell's Python. It fails when the project's own migration files changed during the run.

**Measured 2026-11-05 on a live project** whose migrations are git-ignored (Docker Desktop on Windows,
the system temp folder mounted, Django 5.2): against the target branch, exit 0 in 13 s; against the
parent of a commit that added six models, exit 3 with exactly those six `Create model` operations. The
project's own migration files kept their modification times, its `git status` stayed clean, and neither
the temporary folder nor a `-run-` container was left behind.

Not yet known:
- a backend image whose entrypoint does setup that the `--entrypoint python` override skips;
- `dev_stack.py up` ran on the same live stack under `owned` (`migrate`, then `makemigrations --check
  --dry-run`: no changes) and `per-environment` (`makemigrations`, then `migrate`), both exit 0 with every
  check passing. The `MISSING MIGRATIONS` report itself has run only with a stubbed `run`: producing it
  live needs a model change without its migration in the project's checkout;
- whether `makemigrations` on the baseline needs a reachable database on some project (Django only warns
  when its consistency check cannot connect; the measured run used `--no-deps`).

### A143 - two sessions shared one checkout and switched its branch under each other

**Done 2026-11-05 in part**: `dev_stack.py worktree up | exec | e2e | down`, the optional `PROJECT_CONFIG`
keys `WORKTREE_COPY_FILES` and `WORKTREE_PORTS`, the manual rule that other-branch work goes through it, and
the test scope rule for a fix round after Stage 4. Not yet run against a live stack: only the parts that
need no Docker are tested (slug, port, copy list, the command lines of `--dry-run`).

**Measured 2026-11-05 on a live project**, two sessions working on two branches at once:

- Both used the one shared checkout, and each switched its branch for its own work. Each session's files
  changed under the other's edits and test runs.
- A plain `git worktree add` failed on its first try, for two reasons:
  - git checks out tracked files only, so the worktree had no `frontend/.env` and no `backend/.env`, and the
    screen loaded no rows;
  - the worktree's new dev server was cold, so the first `page.goto` timed out on the compile.
- A private project script that copies the ignored files, starts a frontend container per worktree (its own
  port, `node_modules` in a Docker volume, a shared pnpm store) and warms the dev server with
  `dev_stack.py`'s import-graph walk was ready in 46 s and passed 26/26 on its first run. It hard-coded the
  project's network, image and container names and the plugin's install path, so no other project could
  use it.

The kit's version reads the image, the networks, the volumes, the command and the port from the frontend
service in `docker compose config`, the file list and the port range from `PROJECT_CONFIG.md`, and the e2e
runner from `FE_E2E_TEST_CMD`: the service that command names is run again with the worktree's folder
mounted and the frontend's host name pointed at the worktree's container.

Not yet known:
- whether the frontend service's own command starts as it is in a `docker run` container on every
  project (one that relies on a compose-only setting such as `depends_on` or `env_file` is not reproduced;
  `env_file` values are, since `docker compose config` inlines them into `environment`);
- whether a backend change on the branch needs a backend container per worktree too: the measured tests
  mock the API, so the worktree shared the main stack's backend;
- whether the Windows long-path fallback of `down` is still needed once `node_modules` lives in a volume.

### A142 - the first screen run on 2.31.0 found the owner-review round after acceptance unrepeatable

**Done 2026-11-05 in part** (gaps 1, 4, 7, 8, 9, 14, 16 and 18 to 21 below). The other ten gaps of the run stay
open: the kind check before the pre-run questions (2), resume guidance after a process exit or the usage
limit (3), a backtick in a config value breaking the brief (5), resumed token counts (6), the coder skipping
the lint command (10), G3 UI by code reading only (11), the project's own test script (12), the browser pane
and the backend port (13), the legacy runtime on the capture host (15), and the owner page's view of
findings fixed after the review (17).

**Measured 2026-11-04 on a live project's report screen**, the first run on 2.31.0: 167 active minutes,
3.58M tokens as reported (1.96M without resumed agents), 2 Stage 5 iterations (one for the owner's
change), 21 kit gaps. One owner review page replaced the mid-stage questions: one mid-stage question was
left (a G2 HIGH with no default), and the owner changed 2 of 19 defaults. The round after that change is
what broke:

- **18.** `write --force` prefilled FINAL with the answer already read back. The owner edited the word and
  kept the old text, which `read` refused. Now a forced page leaves FINAL blank, and the earlier round
  moves to `rounds` in `owner-review.json`.
- **19.** A finished screen could not pass `check`. `screen_record.py --only accept --write` puts the
  acceptance block into the page and `check` rebuilt the page without it; `write --legacy` linked the
  input file and `check` the copy in `assets/`. Now `check` and `read` leave the facts blocks out, and
  `write` copies the pictures first and links the copies.
- **21.** A review finding whose status cell read `closed (parent, date)` stayed open with no warning.
  Now the leading word decides.
- **20.** The parent edited one contract section for a changed decision; the review found the same fact
  in three more. `adr.py cites` lists every line of the screen folder that names a decision id, and
  `read` prints that list for each decision answered `change:`. Prose that restates a decision without
  its id is still found only by reading.
- **7, 8.** A decision or erratum a later one replaces stayed `accepted` beside it, and the page showed
  both. `adr.py supersede` and `errata.py supersede` set `superseded` and `superseded_by`; the page
  leaves a superseded row out, and `errata.py apply` never applies one.
- **14.** The manuals told the tester to write `approvedDifference` as a default, while the scripts of
  2.31.0 read `proposedDifference`. The manuals now say `proposedDifference`, PARITY PENDING and G4
  MEDIUM, and that `read` writes `approvedDifference` on the owner's `ok`.
- **16.** G4 exited 1 on LOW findings alone. The G4 command in the test skill now passes
  `--fail-on HIGH`, since only a HIGH blocks.
- **4.** The parent's coding record runs lacked `--base` and `--ak`, so a coder's run and the parent's
  disagreed. The skill and the manual now name both.
- **1.** An upgraded project had no Standing Permissions section. `validate_docs.py` reports a template
  section of `PROJECT_CONFIG.md` that the project lacks (`config-section-missing`).
- **9.** A report screen reached G2 without a legacy print sample, and the HIGH cost a capture and a planner
  resume. The parent now looks for the sample after Stage 1 and has it captured before the planner.

Not yet measured on a screen run.

### A141 - a simple list screen took 77 minutes, and most of it was waiting on a sequence that need not be one

**Done 2026-11-04 in part** (#165):
- items 1, 3, 4, 6 and 7, and item 2 as a manual rule;
- item 5 through A140;
- item 8 through A137.

Not yet measured on a screen run. A further cost found while doing it: each stage card is 85-176 KB, the
review card alone 60% of the manuals, and an agent carries its card for its whole run. Cutting the cards is
the next lever.

**Measured 2026-11-02 on a live project's fourth list screen** (no join, no print, the twin of a verified
one), on 2.30.1. The run took 77 minutes and 1.19M agent tokens (1.46M as reported, because one resumed
agent counted its context again). Of the 77 minutes, 55 were agent time, run strictly one after another:

| Stage | Minutes |
|---|---|
| plan | 8 |
| 3a + 3b, which barely overlapped | 7 |
| 4a | 14 |
| 4b | 13 |
| review | 10 |
| pre-flight and the plan refresh | 2 |

The other 22 minutes were the parent between stages and the owner's mid-run answers.

Each agent costs 120-250K tokens because every tool call resends its whole context: the card, the plan,
the config, the reference screen's code, and the output of every test run. The context grows with each
call, so cost grows faster than the number of calls. The planner made 56 calls, the 4a tester 58, the
reviewer 46.

**Target** for a twin list screen: 30 minutes wall time, 0.8M tokens, no owner wait during the run. Each
change below names what it removes, from the same log.

1. **4a and 4b in parallel** (about −13 min). 4b's list tests run against mocked payloads, so they need the
   backend contract and not 4a's results. The test database is shared, so only 4a's suites take the stack
   lock. 3a and 3b already run in parallel on a frozen contract.
2. **The legacy half of parity during 3b** (about −5 min). The legacy cases are built from the plan and run
   through the legacy engine. That needs no new code, so it can start at G2. 4a then runs only the new half
   and compares.
3. **One full end-to-end run per screen** (about −8 min). Today 4b runs the whole suite twice, then the
   screen's spec again for its JUnit, and the reviewer runs the whole suite twice more: 105 cases, four
   times. The new screen's spec runs twice, to catch a flaky case. The whole suite runs once, at 4b, for
   regressions in the other screens.
4. **The reviewer reuses stamped evidence** (about −6 min). 2.30.1's `--stamp` says whether the code
   changed since the tests ran (A136). When it did not, the reviewer reads the results instead of rerunning
   them, and still runs lint and the scope check, which take seconds.
5. **No plan refresh** (about −1 min, −260K Opus tokens). The plan becomes the contract only (A140), so
   nothing in it goes stale after 4a and 4b, and the planner is not resumed to update statuses.
6. **A twin's plan starts from its twin.** A script copies the twin's plan and substitutes table, fields,
   route and decisions. The planner reviews and corrects the differences instead of writing 35 KB from
   evidence (about −4 min and fewer Opus calls).
7. **Fewer calls in every agent.** The card's header prints the resolved config values and the plugin's
   path: agents' shells lack `CLAUDE_PLUGIN_ROOT`, so every `screen_record.py` command in the cards failed
   as written. The parent gets a ready pre-flight brief that covers every evidence tier. Scratch scripts go
   outside the lint scope; one left inside it made a review's only should-fix.
8. **No owner wait during the run** (A137).

Floor: test execution. The end-to-end container and the legacy engine take minutes per run whatever the
pipeline does, so a screen with a print or a write path will stay above the target.

**Measured by** the run log's comparison table, which every screen run already writes. The entry is done
when a twin list screen meets the target.

### A140 - one folder per screen, four artifacts named for what they do; stale prose was the costliest gap

**Done 2026-11-04** (`screen_paths.py`, scripts, hooks, manuals, templates, cards, agents, skills). Every
script and hook resolves a screen's files through `screen_paths.artifact()`, which reads the new layout first
and the stage folders second. A new screen always gets `screens/<key>/`. The coding facts are
`evidence/coding.json` (kind `coding-facts`). `template_sync.py` picks the README set by layout.
`validate_docs.py` accepts either layout. Not done: the generated case list of `tests.md` (it keeps a
hand-written coverage map with generated statuses), and `migrate_screen_layout.py`.

**Decided with the user 2026-11-02.** Principle: facts are generated, decisions are
registered, and prose is written only where there is reasoning. On two measured runs the costliest gaps
were stale prose: after a decision, a parent corrected 7 places by hand and the reviewer still found 3
more. Every prose status line is one more thing to refresh, and one more thing an agent reads.

**Layout: one folder per screen** (A133, decided with this entry), named by the screen key, which is
stable, ASCII and already names the evidence folder. Each file is named for what it does, not for the
stage that writes it:

```
{DOCS_DIR}/screens/{screen_key}/
  contract.md            what is built: scope, backend and frontend contracts, mapping, gap matrix
  tests.md               how it is tested: the case list (generated) and the manual Tier 3 rows
  evidence/              what the tests proved: results, stamps, canaries, parity cases, UI states (JSON, PNG)
  code-review.md         the Stage 5 verdict and findings; code-review.history.md for earlier iterations
  owner-review.md        the owner's one page (A137), generated; owner-review.json holds only the answer
  assets/                the legacy screenshot the owner review shows
```

| Today | After |
|---|---|
| `Screen_plans/{screen}.md` | `contract.md`: the contract only. No implementation status, which is generated from evidence |
| `Coding_Records/{screen}.md` | **removed**. Files changed and lint results are facts from git and result files. A deviation from the contract is a decision (A138). A deferred item is an issue. The changelog is the commit message. Two coders no longer share one file |
| `Test_Instruction/{screen}.md` | `tests.md`: the case list, generated from the case files and the spec, and the manual Tier 3 rows. Every status line is generated, the sign-off status included |
| `Test_Instruction/{screen_key}/` | `evidence/`, contents unchanged; `ui-signoff.json` without its decision fields becomes `ui-states.json` |
| `Code_Review/{screen}.md` | `code-review.md` |
| `Final_Acceptance/{screen}.md` | **replaced** by `owner-review.md` (A137) |
| `Bug_Reports/` | **removed**. It was never used across four screens; a defect is an issue |

Project level, beside `screens/`:
- `decisions/`: `register.json` and the ADRs (A138).
- `errata.json` (A139).
- The registry, the issue log and the external dependencies, as JSON (A138).
- `Review_Queue.md`: the one page of everything waiting on a person (A137).
- `PROJECT_CONFIG.md`, and the pattern and design documents.
- `ONBOARDING.md` stays in the templates for projects with a team. A project whose docs folder is local
  merges its README into it.

The six stage READMEs become one `screens/README.md`. The index each of them kept ("Current Screen Plans"
and so on) is the registry's, generated.

**What this supersedes:**
- A132's update gate 5, which wrote a `wont_fix` issue row for an accepted parity difference. It becomes a
  decision.
- A136's plan refresh (released in 2.30.1): `screen_record.py --check` failing while a mapping row reads
  `planned`, the manual's refresh step after 4a, 4b and every fix round, and the early warning at 3a. With
  no status in the contract, there is nothing to refresh.
- The `Coding_Records`, `Final_Acceptance` and `Bug_Reports` folders and their templates, and the six
  stage folders.
- A133's "not now".

**One resolver.** Every script, card, manual and agent names a screen's artifact through
`screen_paths.artifact(docs, screen_key, kind)`, with the kinds `contract`, `tests`, `evidence`,
`code-review`, `owner-review` and `assets`. The resolver looks for the new path first, then the old one.
Known readers today:
- the scripts `screen_record.py`, `screen_ui_sheet.py`, `screen_scope.py`, `plan_from_twin.py`,
  `stage_brief.py`, `review_queue.py`, `plan_batch.py`, `collect_batch.py`, `template_sync.py`,
  `validate_docs.py` (`ARTIFACT_FOLDERS`) and `validate_phase_conformance.py`;
- the `SessionStart` and `Stop` hooks;
- the stage cards and their manuals and templates;
- the group-agent prompt.

**Migration.** Screens already verified keep their old files as a read-only archive, and new screens use the
new layout. The kit reads both for one minor release, because a large live project runs on `main` with
many screens in the old layout. A migration script (`migrate_screen_layout.py`, dry run by default, as
A133 designed it) moves an archive when a project wants one layout.

### A139 - a screen run measured the legacy differently from the extraction, and the extraction was never told

**Done 2026-11-04** (`errata.py`: `record`, `list`, `apply`, `check`, `pending`). `apply` writes two patch
kinds through the registers' own writer, with a backup: `evidence-add` (schema-checked) and
`question-close`. Then it runs `$ak facts` and `$ak conformance`. Two kinds stay with a person, because no
register holds them safely: `decision-note` (the decision queue is regenerated from the registers) and
`runtime-fidelity` (a capture overwrites the file whole). Not done: the batched prose rewrite is a manual
step.

**Found 2026-11-02 comparing a live project's docs folder with its extraction output.** There
was almost no copied text between the two: at most 1.6% of a document's eight-word runs. The problem was a
contradiction instead.

- An extraction decision said two list screens sort by store code, then product code.
- Their screen plans recorded what Stage 1-4 measured on the legacy runtime. The query has no ORDER BY and
  no product column. The order is date, code, then name in Shift_JIS order. Jet groups names that differ
  only in case, width, kana or trailing spaces.
- That measurement lives only in the docs folder. The extraction's logic phase says nothing about the
  grouping, and the decision still reads as it did. The next screen's planner reads the extraction first.

Decided with the user 2026-11-02:

- **Record.** When a stage measures or proves a legacy fact that contradicts or extends an extraction
  document, register, or decision, it writes an errata row to `errata.json` in the project's docs folder.
  The row holds the extraction id, what was believed, what was measured, the evidence (the case file, the
  capture), the screen, and a state: `proposed`, `accepted`, `rejected`, `applied`. The project can always
  write to its own docs folder. The workspace may sit on a shared drive or another machine, so it is not
  written here.
- **Review, after a screen is implemented and has evidence.** The owner review (A137) gains a section: what
  this screen corrected in the extraction. Each errata row is one line in plain words, with an
  agree/disagree cell. The owner is still asked once per screen.
- **Apply, without spending a model on it.** The cost of updating the extraction is a choice: a model that
  rereads the phase documents (about 285 KB on a live project) after every screen would cost more than the
  screen. So the update is split by what a model is needed for:
  1. **Record while the run measures**, nearly free. The stage that proves a fact already holds it in its
     context; writing one JSON row costs a few thousand tokens. A run on the same project listed 11 such
     facts in its log without being asked to edit anything.
  2. **Answer in the owner review.** No extra session.
  3. **Apply to the registers by script at acceptance**, no model. An accepted row is a patch: set a
     decision's state and note, add an evidence item, close a question, set a runtime-fidelity value. Then
     the generated blocks of the phase documents are rebuilt (`$ak facts`) and `$ak conformance` runs.
     Seconds, zero tokens.
  4. **Rewrite prose only in batches, and only the affected sections.** A model rewrites a phase's
     narrative only when a person is about to read it:
     - when the accepted rows touching one phase document reach a threshold (five by default);
     - when a module's screens are all accepted;
     - when the owner asks, before a presentation or a hand-off.

     The model reads the errata rows and the sections they cite, not whole documents. A person reviews the
     diff.

  The next screen does not wait for any prose: its pre-flight reads `errata.json` directly. That is what
  keeps a planner off a superseded fact; the prose is for people.

  The row becomes `applied` with the date of step 3. Where the workspace cannot be written, the row stays
  `accepted`, and the next `sync_extraction` applies it.
- **Only the legacy.** What is synced back is what the run measured or proved about the legacy system.
  Design decisions for the new system stay in the docs folder's decision register (A138): the extraction
  describes the legacy.
- **Read before planning.** Pre-flight of a later screen warns on any `accepted` row not yet applied, so a
  planner never plans from a superseded fact. `owner-review` lists the rows still `proposed`.
- **Cite, do not restate.** The screen plan's legacy baseline cites extraction ids for what the extraction
  already holds, and writes out only what is new, each new fact with its errata id.

The result: the extraction becomes a verified as-is specification, kept current screen by screen, rather
than a snapshot of what was believed before any screen was built.

### A138 - the tables a script parses are markdown, and every parse is a guess at their shape

**Decision register done 2026-11-04** (`adr.py record`, `answer`, `load_register`, `register_for_screen`;
`index` and `check` read `decisions/register.json`). **Not done:** the three tables as JSON.

**Proposed 2026-11-02 with the user.** Measured on a live project's docs folder: the test
evidence is already JSON (270 files: results, canaries, parity cases, the sign-off record), and the
markdown is about 340 KB, nearly all of it read by agents, not people. Three files are tables a script
parses with regular expressions: `Screens_Registry.md`, `Known_Issues.md` (with its archive) and
`External_Dependencies.md`. Most of `validate_docs`' checks exist because those parses broke: an issue row
with nine columns instead of ten, a legend table taken for the registry's header.

Proposal:

- Those three become JSON, the source of truth, with a schema. A markdown view is generated only where a
  person reads it, as the extraction's registers and `review_queue.json` already work (A128).
- The documents that hold reasoning stay markdown: screen plans, coding records, test instructions, code
  reviews. JSON does not save tokens there: it repeats every key, and prose inside a string is harder to
  edit. Their structured parts are already `ak:facts` blocks generated from JSON; what saves tokens is
  reading less prose, not changing its format.
- `PROJECT_CONFIG.md` stays markdown: a person writes it once at bootstrap.
- **One decision register**, `decisions/register.json`, in the folder A126 already made for ADRs. It is not
  a second register beside the ADRs. The same live project held 13 decisions and 3 look questions made
  during its screen runs that exist nowhere in the extraction. Each lived in four to eight files of the
  docs folder: plan, coding record, test instruction, code review, issue log, and a parity case file. One
  of them, a name-grouping rule decided on one screen, was reused by its twin. Nothing listed them, so the
  acceptance page read "no decisions".

  The register holds every decision of the modernization, large or small. Per id:
  - the question and the answer;
  - the state: `default`, `accepted`, `changed` or `proposed`;
  - who decided and when;
  - the screens it applies to;
  - the evidence ids;
  - the ids of the extraction decisions and errata it rests on. These are ids only, never their text.

  What it holds:
  - a default a stage applied (A137);
  - an accepted difference from the legacy, which replaces the `wont_fix` traceability row update gate 5
    wrote to the issue log (A132);
  - a deviation from the screen's contract, which replaces the coding record's deviation section (A140);
  - a decision taken before a run.

  An ADR markdown file stays the long form of a decision that shapes more than one screen. `adr.py` reads
  and writes the register, and `adr.py index` renders it.
- **Where each kind lives.** A decision is a choice for the new system. A measured fact about the legacy is
  an errata row (A139), not a decision. A decision may cite an errata id. A bug or a task left to do is an
  issue (`Known_Issues`), and only that: accepted differences no longer go there. The extraction's
  decision queue stays the extraction's: its ids are cited, not copied.

Needs: one reader and writer module per table, every script that parses them moved to it, a migration that
writes the JSON from an existing project's markdown, and both formats readable for one minor release.

### A137 - the owner was asked six times during one screen, and answered one of them without looking

**Done 2026-11-04** (`owner_review.py write`, `read` and `check`, the manuals, and `review_queue.py`'s
`owner review` kind).
- A parity difference waiting for the owner is `proposedDifference`: the case state is
  `differs-proposed`, the verdict `PARITY PENDING`, and G4 reports a MEDIUM naming the decision.
- `read` sets `approvedDifference` when the owner accepts the decision.
- `screen_record.py` no longer wants a UI round decision for a `ui-states.json` round. It checks the
  committed baselines against the latest round.
- `collect_batch.py` lists the records a group returns. The steps after a group are `5` and
  `owner_review`.

**Decided with the user 2026-11-02.** On the run A136 describes, the owner was asked six
question sets while the screen was being built: the look and business questions before 3b, the parity
differences at 4a (two more rounds to explain the first), a print size at 4b, the UI sign-off, and the
acceptance. The sign-off was answered `accepted` without the sheet being opened. The acceptance page
listed no owner decisions, and the project's review queue page had not been regenerated for a week. A
question asked in the middle of other work gets a fast answer, not a considered one.

**Decided:**

1. **No owner question during a stage.** The owner is involved twice:
   - **Before a run**, once per kind of screen, through `owner-review`. These are the decisions whose wrong
     default would rerun 3a to 5, such as the write and validation rules of the first entry screen.
   - **After Stage 5**, once per screen: the owner review below.

   Every other question becomes an open item. The agent applies a stated default, records it, and goes on.
   A permission to run an action with an effect (capturing from the legacy runtime, starting the stack) is
   granted once in `PROJECT_CONFIG.md`, not asked per screen. A blocker with no safe default stops that
   screen only; the run goes on with the next one, as a group agent already does.
2. **The UI sign-off and Stage 6 become one owner review, after Stage 5.** Stage 6 is no longer a stage of
   its own. Stage 5 reviews the code without the look settled. A look change the owner asks for goes back to
   3b and 4b as one batch, followed by a re-review of the diff only.
3. **The review lives in the project's docs folder**, one file per screen, beside the screen's other
   artifacts. Two other places were ruled out. The extraction workspace is outside the repository, and an
   acceptance belongs with the version of the code it accepted. `.ak/` is ignored scratch.
4. **One file per screen**, plus a generated index of the screens waiting on the owner.
5. **The owner answers in the file.** A script reads the answers back.
6. **Business first.** An owner who is asked a question before knowing what the screen is for cannot answer
   it. The page opens with what the screen does, and every question is asked in those terms, with an example.

**Design** (to settle while building):

- **Source:** `screens/{screen_key}/owner-review.json` (layout: A140). The name is the screen key, not the screen's legacy
  name: the key is stable, already names the screen's evidence folder and sign-off record, and is ASCII,
  so image links never break. Existing artifacts keep their names. It holds only what is the owner's and
  this page's:
  - the sha256 of the page the owner answered;
  - the final answer, accept or a list of changes, with who and when;
  - the ids of the screen's decisions and errata shown on the page.

  Each piece of information has one home, and the page only shows it from there:
  - **Defaults and accepted differences from the legacy are decisions** (A138). An answered default is
    written to the decision register, with the state moving from `default` to `accepted` or `changed`. An
    accepted parity difference is a decision there too, its evidence the parity case file.
  - **The UI state hashes are evidence.** They stay in the screen's evidence folder: `ui-signoff.json`
    without its decision fields becomes `ui-states.json`. The owner accepts the look through the final
    answer.
  - **The recommendation is computed** by `screen_record.py` when the page is generated, and is not stored.
  - **Errata are the extraction's corrections** (A139), each answered in its own register.

  A measured run supports this split. On a later screen of the same project, the owner was asked five
  questions that had a default, and took the default every time. The cost of asking mid-stage was waiting,
  not rework.
- **View:** `screens/{screen_key}/owner-review.md`, generated from the source and regenerated without losing answers.
  Sections:
  0. What the screen does: who uses it, when in the work, what it shows, where its data comes from, what it
     prints. The text is generated from the Phase 4 workflow rows that name the screen: the workflow, its
     step, the actor, what the step reads and produces. The screen catalogue's business purpose column is
     not a source: on a live project it read `_needs DOCUMENT_` for every screen, while Phase 4 held the
     workflow ("check and print the batch"), its sequence and the step that opens each screen. When
     Phase 4 names no workflow for the screen, the section says so, and that becomes a default the owner
     answers. A Mermaid flow is generated deterministically from the same rows, with no model and no
     installed skill. A system-wide flow drawn once with an installed diagram skill (A131 offers it) is
     linked from here.
  1. The recommendation, in one line.
  2. The defaults applied, one row each, with the owner's answer cell.
  3. The look: each state's picture beside the legacy screen.
  4. The differences from the legacy, in plain words with their cause.
  5. Tests and open issues, one line each.
  6. The final answer: accept, or a list of changes.
  7. What this screen corrected in the extraction: the screen's errata rows (A139), one line each, with an
     agree/disagree cell.
- **Pictures** are links, not base64. The new screen's pictures are the committed e2e baselines. The legacy
  screenshot is copied into `screens/{screen_key}/assets/`, because the extraction's `input/` sits
  outside the repository on most projects.
- **It replaces** `Final_Acceptance/{screen}.md`, the sign-off sheets under `.ak/ui-signoff/`, the
  decision fields of `ui-signoff.json`, and the parent's look, parity and sign-off questions.
- **One page of everything waiting on a person:** `Review_Queue.md`, generated by `review_queue.py` as
  today. It gets a second part: the decisions waiting before a run (A126's cards) first, then the screens
  waiting for their owner review, each linking its page. No second index file.

It closes A136's open items 2, 3 and 4.

**Migration:** a screen already accepted keeps its `Final_Acceptance` page, and new screens use the new
file. Nothing already accepted is reviewed again.

**Tests:**

- The answers survive a regeneration.
- An answer given on an older view is refused (sha256 mismatch).
- Every default carries a cost.
- The recommendation matches `screen_record`.
- The view renders with relative image links.
- The index lists exactly the screens waiting.

### A136 - the second screen run on 2.30.0: what the log found, and what turned out not to be a kit defect

**Found 2026-11-02, the third list screen of a live project (the food twin of a verified one).** The run kept
the review cost of the run before it: one review iteration and a review file under 20 KB. It cost more in
tokens and time, mostly from decisions the owner made (own copies of the twin's code, a deeper parity and
print check) and from one fix round found at 4b. The log lists 46 gaps. Read against the code, the
first ones sorted as follows.

Changed:

- `screen_record.py --check` and `--write` without `--base` read the base the files block was last
  written with (its header names it). Before, a coder rerunning `--write --only coding` replaced the
  measurement with `not measured: no --base`, and a `--check` without the flag called the block stale
  (log gap 40).

Not a kit defect, checked against the code:

- `screen_scope.py --docs` (log gap 3): the script takes no docs folder, only `--ak` and `--plan`, and the
  card names both. The skill's "every script that takes the docs folder accepts `--docs`" is true. The
  same held for `dev_stack.py`, which takes `--repo`. An agent passed `--docs` out of habit.
- `screen_rule_ids.py` finding no register (gap 4): on the released code it takes `--ak` and reads
  `AK_RUN_DIR` from the environment or from the `PROJECT_CONFIG.md` beside the registry. Not reproduced.
- The files block counting the sign-off sheets (gap 41) and `.ak/` not ignored (gap 37) are one cause: the
  folder was not ignored. `repo_hygiene.py` reports it; the stage pre-flight does not run it.

Also changed (released in 2.30.1):

- **Test evidence older than the code** (gap 38). The tester runs `screen_record.py --stamp` right after the
  suites: it records the commit at HEAD and the content hash of every uncommitted file outside the docs folder
  and `.ak`. The results block then says whether the code under `BACKEND_ROOT` and `FRONTEND_ROOT` has
  changed since the run, and the recommendation becomes `test rerun required`. With no stamp nothing is
  said, so existing projects see no change.
- **A plan that reads as if nothing were built** (gap 43). `screen_record.py --check` exits 1 while a
  mapping row of the screen plan is still `planned` and the code is written, and the manual makes the
  plan refresh a step after 4a, 4b and every fix round.
- `screen_canary.py --spec FILE` takes the break from a UTF-8 JSON file, because Japanese text on a Windows
  command line is mangled (gap 22). A repeated `screen_verify.py --canary` keeps every file (gap 24).
- Manual and template notes: resume a stage agent a usage limit stopped (46), `dev_stack refresh` before the
  reviewer's e2e rerun (44), keep line endings (36), run `repo_hygiene.py` at pre-flight so `.ak/` is
  ignored (37), changelog rows under two concurrent coders (35), grep the config keys instead of skimming
  (10), create the test instruction from the template so its marker pairs exist (20).

Not done:

1. **The UI sign-off record** (gaps 39, 42): a round built and never asked cannot be marked superseded, and
   the sign-off status in the test instruction is hand-written prose. A137 replaces `ui-signoff.json` and
   that prose, so they are not fixed separately.
2. **A sign-off the owner may not have seen** (new), **a parity proposal with no cause** (gap 26) and
   **owner decisions missing from the acceptance page** (gap 45): A137 closes all three.

### A135 - a screen's API path was its inventory row id, while its frontend route was its English name

**Found 2026-11-02 on a live project's third list screen.** The registry carries two derived columns for one
screen, and bootstrap fills them from different sources. `fe_route` was written from the screen catalogue's
English name (`/<base>/food-daily-store-inquiry`); `url_segment` was copied from `screen_key`, which for a
Japanese object name is its Phase 2 row id (`screen-F003`). So the backend path of a screen read
`/api/v1/<system>/<module>/screen-F003` and its page read `/food-daily-store-inquiry`. The id means nothing
to a client developer, and about 70 places in 17 files of one project hold it.

Changed:

- `scan_phase2_inventory.py` reads the screen catalogue's `English (proposed)` column (through
  `workspace_inventory.english_names`, joined on the Phase 2 id) and proposes `url_segment` as that name,
  written in the project's `screen_key` case. `fe_route` uses the same value, so the two never differ.
  `screen_key` keeps its rule: it is the join key of the per-screen folders. Run on the live project's
  workspace, it proposes `food-daily-store-inquiry` for the screen whose `url_segment` was `screen-F003`.
- A name that is not a lower-case identifier is ignored, and a second screen with the same name falls back
  to `screen_key` with the flag `url_segment_english_name_duplicated`. A Japanese object with no English
  name keeps `screen_key` and is flagged `url_segment_not_english`, so the one accept bootstrap asks for
  shows it. A workspace without a catalogue behaves as before.
- The registry template and the bootstrap skill say `url_segment` is the English name, set once because a
  client may already call it.
- `validate_docs` reports a `url_segment` shaped like `screen-<row id>` as LOW
  (`registry-url-segment-row-id`).

Not done: no existing project's registry or code is renamed by the kit.

A project that is already running renames its paths itself, in one change of its own after its open merge requests
land, never inside a screen's merge request. The change is a text replacement over the backend routes,
tests, frontend API functions, end-to-end specs, the API collection and the records that cite the path, plus
the registry's `url_segment` column. No document or folder is renamed.

### A134 - validate-docs reported the plugin's own manuals and the extraction's documents as dangling

**Found 2026-11-02 checking a live project's docs against 2.30.0.** Run as its skill shows, the check
reported 37 findings, and only one was real. The rest came from three causes.

- **The plugin's manuals.** Since A96 a project reads `MASTER_WORKFLOW.md`, `TRACEBACK_GATES.md` and the
  coding manuals from the installed plugin and keeps no copy, so every citation of them was dangling
  unless `--plugin-dir` was passed. Given as the plugin root rather than its `modernize` folder, the
  templates were not found and every config key was reported dead (76 LOW). Now `--plugin-dir` defaults
  to the plugin the script belongs to, and accepts either folder.
- **The extraction's documents.** A citation such as `output/<id>_ScreenCatalogue.md` resolved only
  through `--ak` or the `AK_RUN_DIR` environment variable. A project whose repository no longer keeps
  `output/` (A127) got one finding per citation. Without either, the project's own `AK_RUN_DIR` row is
  read now, resolved from the repository root as the config's other paths are.
- **A thin README lost the project's title.** `template_sync --thin` took the template's heading, so the
  docs README came back as `# {{PROJECT_NAME}} Documentation`. A thin copy now keeps the project's own
  title, and takes the template's only when the project has none.

`--source-dir` is the repository root; the help text now says so. Passed as the extraction folder, it
moved every relative config path one folder up.

Not done: a resolved issue row citing a plugin script, such as `screen_parity.py`, is still reported as a
stale anchor (LOW) when `--source-dir` is given, because anchors are looked for under the source tree only.

### A133 - one folder per screen: decide on a measured run first, then migrate with both layouts readable

**Decided 2026-11-02: done as part of A140**, with files named for what they do. The "not now" first
recorded here was reversed the same day. Its reasoning, kept for the record: The measured run this entry waited for (A136) logged 46
gaps, and none was an agent locating a screen's own files. The cost was elsewhere: stale documents after
a fix, and owner questions. Reopen it if a later run's log shows that cost. Naming new per-screen files by
screen key is taken up by A137 without moving the existing ones.

**Proposed 2026-11-02.** Every screen's artifacts are spread over six stage folders
(`Screen_plans/`, `Coding_Records/`, `Test_Instruction/`, `Code_Review/`, `Final_Acceptance/`,
`Bug_Reports/`), plus the UI sign-off under `.ak/ui-signoff/`. Each one is named by the screen. An agent
working on one screen opens six folders to find its own files, and a person reviewing one screen does too.

**Decide first.** A132 already cut the cost of a screen run sharply, partly by removing second reads. Before
building this, read the next screen run's log for how many tool calls and tokens went to locating a
screen's own files. If that share is small, close this entry as not worth a layout change; the change
touches every per-screen path the kit knows.

**Target layout** (a proposal, to be settled before code):

```
{DOCS_DIR}/screens/{screen}/
  plan.md            (was Screen_plans/{screen}.md)
  coding.md          (Coding_Records/{screen}.md)
  test.md            (Test_Instruction/{screen}.md)
  review.md          (Code_Review/{screen}.md; review.history.md beside it)
  acceptance.md      (Final_Acceptance/{screen}.md)
  bugs.md            (Bug_Reports/{screen}.md)
  ui-signoff.json    (the record only; the sheet stays under .ak/, outside the docs)
{DOCS_DIR}/screens/README.md   one thin README for all stages, replacing the six stage READMEs
```

The indexes the six stage READMEs keep ("Current Screen Plans" and so on) become columns of
`Screens_Registry.md` or a generated table. Open: whether an index survives at all once the registry links
to each screen's folder.

**Both layouts readable during the change.** One resolver, say `screen_paths.artifact(docs, screen,
kind)`, looks for the new path first and then the old one. Every script that names a per-screen path uses
it, and writes go to the layout the project already uses. Known readers: `screen_record.py`,
`screen_ui_sheet.py`, `review_queue.py`, `plan_batch.py`, `collect_batch.py`, `template_sync.py`,
`validate_docs.py` (`ARTIFACT_FOLDERS`), `validate_phase_conformance.py`, the `SessionStart` and `Stop`
hooks, the stage cards and their manuals and templates, and the group-agent prompt. A project switches by
migrating, never by a config flag, so there is no mixed state to support beyond "not migrated yet".

**Migration script.** `migrate_screen_layout.py --docs <docs> [--apply]`:

- Dry run by default.
- Moves with `git mv` when the docs are tracked, and a plain move when they are not (a local docs folder).
- Rewrites relative links between a screen's own documents, and links into them from the registry and the
  issue log.
- Idempotent.
- Refuses to run while any screen has uncommitted changes under the docs, or is mid-stage (registry
  status `implemented` or `partial` with an open stage), so a running pipeline is never moved under itself.

**Rollout.** Migrate a small project first: few screens, docs not tracked. Then a large live project,
whose kit runtime follows `main`: because both layouts stay readable, releasing the kit does not break it,
and the migration waits for a quiet point between screens. Remove old-layout reading one minor release
after the last known project has migrated.

**Tests.** Resolver precedence; a migration of a fixture with every artifact kind, links included; the
refusal cases; and each reader run against both layouts.

### A132 - the first screen run on 2.29.0: what made each agent re-derive, guess or read a script

**Found 2026-10-28 running a live project's second list screen through the whole 2.29.0 pipeline**, with
measurement. The run ended in one review iteration and one UI sign-off round, where the previous screen
needed eleven review iterations. The main reason: the parent asked the look questions before frontend
coding, by hand, so the reviewer had no look finding. The run logged 53 gaps. This entry closes the costly
groups and lists the rest.

Changed:

- **Cards fit one read and hold only the stage's work** (gaps 2, 20, 28, 44). Orchestration (the pipeline
  diagram, the Master Agent Prompt, update gates, multi-screen) left the stage cards. Each card now carries
  its stage's README template (prompt and required structure), so there is no second read. A card over
  55,000 bytes is written in parts split at block boundaries, and part 1 names them all. `template_sync`
  ignores the marker lines. Card totals did not shrink much: about 15-18 KB of orchestration out, 6-13 KB
  of template in. The gain is that nothing is truncated and nothing is read twice.
- **Look questions before 3b** (gaps 9, 10, 25): `Screen_plans` §4.7 Look (default, source, decided by),
  and a parent step after G2 that asks them once. The plan names the stage of every deliverable.
- **UI sign-off evidence** (gaps 37, 42, 43, 47, 48): `screen_ui_sheet.py --record` writes
  `ui-signoff.json` with a sha256 per state. The sheet goes to `.ak/ui-signoff/`, outside the folder a test
  rerun wipes. `screen_record.py` checks the committed baselines against the accepted hashes (`fix
  required` on a mismatch). Playwright platform suffixes are stripped.
- **One flag name** (gaps 4-8, 15, 30, 38, 39): `--docs`/`--docs-dir` and `--ak`/`--queue` are accepted
  everywhere, and a relative extraction folder resolves from the repository root. `validate_docs --ak`,
  `Cross-cutting: 0`, `--tests` with several paths, `screen_verify --fail-on`. Without `--ak`,
  `screen_rule_ids` reads the register from `AK_RUN_DIR`.
- **A parity difference is the owner's** (gaps 33, 49): the tester proposes and the parent asks once and
  records owner and date. An accepted difference gets a `wont_fix` traceability row (new update gate 5).
- Small fixes:
  - `$` followed by a digit in a skill body was replaced by the skill's arguments (gap 1), and a test now
    forbids it.
  - One writer per file: stage agents return index and registry rows, and the parent writes them (gap 45).
  - One severity vocabulary (gap 50).
  - The shared 401 sign-in redirect kept by every screen's API calls (gap 51), with a checklist item.
  - Recovery from the error state (gap 52).
  - The `SessionStart` and `Stop` hooks searched one level below every parent folder, so a
    `PROJECT_CONFIG.md` beside any parent made every session under that tree report another project.
    They now search from the session's folder up to the top of its git repository only. Found when
    new tests left such a file beside the hook tests' folders.

Not done (from the same log): gaps 3, 11-14, 16-19, 21-24, 26, 27, 29, 31, 32, 34-36, 40, 41, 46, 53. Several
need a new `PROJECT_CONFIG` key (`FE_TYPECHECK_CMD`, a test command that passes JUnit options), and a new key
is a HIGH `missing-config-key` for every existing project until `validate_docs` learns optional keys. Others:
manuals that state a pattern a project overrides (cursor pagination, hook location), a kit tool to capture a
legacy form's rows for parity, lint scripts that format in place.

### A131 - skills the user has installed were never offered where they help

**Found 2026-10-27 reviewing the pipeline against the plugins a user's Claude has.** Design, data,
engineering, diagram and product-management skills cover steps the kit does by hand or not at all:
accessibility of a screen before its look is signed off, profiling the legacy data in Phase 1, a code
pre-pass before review, a design system for `UI-DESIGN.md`, a digest for the owner. Only the ADR step
(A126) named one.

Changed: each skill names the optional skill at its step, used only when installed, with no step depending
on it.

- `test-screen`: `design:accessibility-review` on the candidates before UI sign-off.
- `review-screen`: `engineering:code-review` and `security-review` as a pre-pass, folded into the findings;
  parity and traceability stay the review's.
- `bootstrap-project`: `design:design-system` for the `UI-DESIGN.md` draft.
- `owner-review`: `product-management:stakeholder-update` for a digest, and `archify` or `diagrams:diagram`
  for a workflow an ADR changes.
- `investigate`: a table for the data skills in Phase 1, `synthesize-research` for interview answers, the
  diagram skills, and `engineering:architecture`.

Not done: none of these was run inside the pipeline; each is offered, not measured.

### A130 - a release could go out with its versions disagreeing and its calibration never run

**Found 2026-10-28 preparing 2.28.0.** The release branch carried an uncommitted edit that turned the
investigate skill's heading back to the previous version, and nothing compared the eight places the
version is written. The three tests that calibrate the phase contract against the reference set skip on
every pull request (they read customer documents that cannot be in the repository), and nothing required
them to run anywhere: they passed when run by hand, but a release could ship without anyone running them.
A fourth skip, in `test_export_bas.py`, happened on every run: a JSON-escape case for a module that does no
JSON, which teaches a reader to stop reading the skipped column.

Changed:

- `scripts/check_release.py`: the version in all eight places must agree, and with `AK_REFERENCE_SET` the
  three calibration tests must run and pass. Without the variable it stops, unless `--skip-reference`
  gives the reason, which is printed. `CONTRIBUTING.md` §Releases makes it the step before tagging.
- The calibration tests' skip reason says how to run them.
- `test_export_bas.py` generates the JSON-escape case only for modules that escape JSON, and asserts there
  is at least one: no skip, and removing the module still fails.
- Bootstrap: a pattern or design document the project does not have yet is created in `DOCS_DIR`, not at
  the repository root, so a team that keeps its modernization documents in their own folder keeps those
  with them. An existing one stays where it is.

Measured: the check passes on this repository with the reference set (3 passed) and stops without it. A
pull request now shows exactly three skips, each with its reason.

### A129 - every project's stage READMEs were copies, and five of seven had already fallen behind

**Found 2026-10-27 on a live project.** Bootstrap copied seven READMEs (61 KB) into every project. They
hold the method, the same for every project, plus one project index section. The manuals stopped being
copied in A96, but the READMEs were left behind. Measured on the live project: two copies still matched the
current templates, and five had drifted. They lacked the steps of the last releases (UI sign-off, the
generated facts blocks), and the acceptance README still had the shape before A123.

Changed:

- `modernize/scripts/template_sync.py` classifies each project README against the plugin's template:
  `thin`, `copy-current`, `copy-drifted` (each changed, missing or added section with a short diff), or
  `missing`. `--thin` rewrites only current copies to a thin file: a marker naming the template, an empty
  "Project overrides" section and the project's index carried byte-for-byte. A drifted copy is never
  rewritten: whether it is outdated or a deliberate change is the user's call.
- Bootstrap makes the READMEs thin right after copying them. The stage agents read the plugin's template
  first and then the project's overrides.
- `templates/BACKEND_PATTERNS_TEMPLATE.md`, the backend counterpart of the two frontend pattern templates.
  The pattern templates say they are copied and filled per project: they are the project's own documents,
  not defaults read from the plugin.

Not done: the live project's five drifted READMEs were not changed. The script cannot tell an outdated copy
from a deliberate change without the template's history.

### A128 - phase documents restated their registers by hand, at the highest cost, and drifted from them

**Found 2026-10-27 reviewing the investigation half.** Each phase document was written by hand on the
strongest model (about 285 KB for five on a live project). A large part restates the registers:
identifiers, open questions, evidence coverage, workflow steps. When decisions changed, the hand-written
tables drifted, and only a warning (`decisions_agree`) noticed.

Changed:

- `scripts/phase_facts.py`, verb `$ak facts --app-root DIR --phase N|all [--write|--check]`, writes marked
  blocks into the phase documents from the registers:
  - every phase: `identifiers` (with the decision in force), `open` (from the decision queue) and `sources`
    (evidence by class against what the phase requires);
  - Phase 4: `workflows`, a flow diagram and step table per workflow;
  - Phase 2: `screens`, with a navigation map;
  - Phase 1: `entities`, an ER diagram only from declared or SQL-read relationships, never invented.
  Text outside the blocks is never changed. `--check` reports a stale block.
- `validate_phase_conformance.py`: a facts marker is not a template instruction left in.
- `skills/investigate`: write the registers, generate the blocks, then write only the prose that needs
  judgement. The blocks must be current before a phase is published.

Measured on a copy of a live workspace: 21 blocks inserted, a rerun changed nothing, and conformance showed
0 failures before and after. Two checks went from PASS to WARN (`evidence_links` in Phases 3 and 4): the
register gives those phases' identifiers evidence ids that the documents' own evidence tables do not list,
which is real drift the blocks exposed. All seven diagrams render.

Not done: on a project whose phases are already written, the blocks are added beside prose that already
restates them, so the documents grew (285 KB to 354 KB on the copy). The saving comes when a phase is
written after its blocks, or when that duplicated prose is cut, which was not done.

### A127 - the repository held a whole copy of the investigation's output that nobody kept current

**Found 2026-10-27 on a live project.** The modernize repository tracked the investigation workspace's
whole `output/` (17 files, the five phase narratives and three catalogues among them) so teammates without
the workspace could read it. `AK_RUN_DIR` pointed at the workspace, so the copy was read by nobody, and
nothing said whether it was current. Of everything extraction writes, the modernize half reads only the
registers, the matrix, the wireframes and the phase-2 inventory. Phases 1, 3, 4, 5 and the catalogues have
no reader downstream. The same repository had more than a hundred test-input files under one screen's
`Test_Instruction/` folder.

Changed:

- `modernize/scripts/sync_extraction.py` copies into the repository (`extraction/` by default) only what
  the modernize half reads, in the workspace's layout. It records each file's digest and the phase
  verdicts it measured on the workspace in `extraction.lock.json`. `--check` reports a stale copy. It
  removes only files it synced. Pre-flight step 5 reads the lock (tier `lock`), and bootstrap's
  phase-2 gate reads it too, because conformance cannot run on a copy without `input/`.
- `modernize/scripts/repo_hygiene.py` reports, never changes: `.ak/` not ignored, an extraction copy with no
  lock, stray files (a Windows device name, backups, zero-byte non-source files), test fixtures inside
  `docs/`, tracked generated files, and large files. It prints the commands a person can run.
  `Review_Queue.md` and the decisions index are generated but are owner pages, kept by design.
- `PROJECT_CONFIG.md` `AK_RUN_DIR`, the bootstrap and investigate skills ("Hand the investigation over":
  `$ak clean`, sync, owner review).

Measured: synced from a copy of the live workspace, the copy is 10 files (about 772 KB), and
`screen_decisions.py` and `screen_scope.py` give byte-identical JSON on the copy and on the workspace. On
the live repository the hygiene report found the `output/` copy (20 files) and 104 fixture files under one
screen's test folder.

Not done: the live repository was not changed (removing its `output/` copy and moving the fixtures is the
project's commit). Generated phase narratives (E3), template overrides (E4) and one folder per screen (E6)
are separate entries.

### A126 - the owner decides, but the decisions were spread over six documents nobody reads

**Found 2026-10-27 reviewing the investigation half.** The owner does not read the phase documents
(about 285 KB on a live project) or the extracted files; what the owner does is decide. The decisions,
architecture ones above all, were spread over phase prose, `Decisions.md`, `QuestionList.md`,
`DecisionQueue.json` and `ARCHITECTURE.md`. The review queue (A111) listed what waits on a person, one line
each, so deciding still meant opening other files, and it had no notion of an architecture decision.

Changed:

- `modernize/scripts/adr.py` and `templates/ADR_TEMPLATE.md`: one record per architecture decision in
  `docs/decisions/` (Context, Options with consequences, Recommendation with what changes if it is wrong,
  Decision, Consequences, evidence ids). `new` can pre-fill from a decision-queue item. `decide` records the
  owner's words and never invents them. `index` writes the decisions page, and `check` validates.
- `review_queue.py`: a proposed ADR is an item of kind `architecture`, high when it blocks something. The
  page gains decision cards, one per high item, with the options, the recommendation or the default the
  pipeline proceeds on, if wrong, evidence and how to record, each only when its source has it.
- `skills/owner-review`: between the investigation and the first screen, and whenever decisions pile up. It
  refreshes the queue, writes an ADR for each decision that shapes more than one screen (with
  `engineering:architecture` when installed), and presents the cards as numbered questions. It records only
  what the owner said.

Measured on a copy of a live project's docs: an ADR written and checked, and the page showed its card with
both options, the recommendation, if wrong and the command to record it.

Not done: no owner has answered from a card yet. Which items deserve an ADR is the agent's judgement under
the skill's criteria, not computed.

### A125 - a multi-screen batch was planned and checked by reading prose, and could not run unattended

**Found 2026-10-27 reading the kit after A120-A124.** The batch was described in `MASTER_WORKFLOW.md` and
encoded as data, but the parent still partitioned the screens, wrote each envelope, collected handoffs and
took each group's word for where it had written. Four defects: the static envelope had drifted from the
pipeline (it listed the plugin manuals as inputs, gave the group Stage 5, and lacked the folders the stages
now write, so a correct group would be reported as having written outside its scope); `write_paths` was
enforced by nothing but the agent's report; groups run in one checkout against one docker stack and so share
one test database; and there was no way to run a batch nobody watches.

Measured the same day with `claude` 2.1.290 (one call, about $0.15): a headless session with no work costs
about $0.15 to start (46K tokens of system prompt, plugins and tools) and defaults to the user's configured
model; a run that exhausts its budget returns `is_error: true`, `subtype: error_max_budget_usd` **and exit
code 0**. A runner that trusts the exit code reports a failed group as finished.

Changed:

- `scripts/plan_batch.py`: resolves the requested screens against the registry, holds those that cannot run
  and says why (unregistered, blocked, an open blocker row, already verified without `--refresh`, no
  directory declared for the module), derives modes, partitions by module (`--same-group` for a shared
  frontend layout, which the registry does not state and which is never guessed), and writes `batch.json`
  and one envelope per group. The envelope is generated: write paths, input paths (project documents, not
  the plugin manuals), stages 1 to 4b, the stack lock. It refuses when `.ak/` is not git-ignored.
- `scripts/collect_batch.py`: reads every handoff, checks `artifacts_written` against the group's
  `write_paths`, checks the working tree's real changes against all groups' paths (a forbidden or unowned
  change is a blocker), and writes one report: blockers first, the HIGH findings numbered for one question to
  the user, the UI sign-off sheets, the intended registry and issue rows. It never writes either file.
- `scripts/stack_lock.py`: runs a command under an exclusive lock; Stage 4a and 4b commands go through it.
- `scripts/run_batch.py`: runs each group as a headless `claude -p` session (default `--model sonnet`,
  budget per group), judges success from the JSON result, never from the exit code, writes `run.json`, then
  runs `collect_batch.py`. `--dry-run` prints every command and the budgets.
- A group now stops after Stage 4b: Stage 5 is a fresh reviewer's after UI sign-off (A120, A121), Stage 6 is
  the parent's. `MASTER_WORKFLOW.md`, `modernize-screen`, `group-agent-prompt.md`, `roles.json` and
  `parallelism.json` follow; the envelope template is now an annotated example of the generated output.

Measured on a copy of a live project's docs: the plan held the verified and the unregistered screens with
the right reasons and gave one group with the right backend and frontend folders; the collector caught a
group's write to `Screens_Registry.md`, a missing handoff and a stray change outside every group.

Not done: **`run_batch.py` was never run against the real CLI** beyond the one measurement. The prompt goes
in on stdin (the `claude.cmd` wrapper on Windows mangles multi-line arguments), and the default
`--allowedTools` rules, built as `Bash(<prefix>:*)`, are a guess at the syntax; neither was exercised, and the
default is not a sandbox: scope is enforced after the fact by the collector. The first real run should be one
group of one screen with `--budget-usd` small. The stack lock rests on the assumption that two suites in one
backend container share a test database; that was not reproduced. The live project has a single module, so a
batch there is one group: the checks and the unattended path are the gain, not parallelism. A project whose
stages write outside the module's folders (an end-to-end suite and its snapshots) needs `--extra-write`.

### A124 - each phase's registers were written by a throwaway script, and a Q&A answer lived where an export drops it

**Found 2026-10-09 to 2026-10-12 on a live project, and again on review 2026-10-27.** A workspace worked
phase by phase has no `run-state.json`, and `merge_evidence.py` serves only the multi-agent route, so for
each of five phases the agent wrote a Python script: 100 to 130 lines in which a small mechanism (a source
digest, an id prefix, a file shape, an append) wraps the findings. The mechanism was re-derived five times.
A register that fails the schema or cites a path that does not exist is the defect class of A13b and A50, and
it was found by a later gate, not by the writer. Separately, a customer's answer in a Notion Q&A database is
a comment on the page, and a "Markdown & CSV" export drops comments (A47): the register showed a question
answered and no answer.

Changed:

- `scripts/write_registers.py`, verb `$ak register --app-root DIR --findings FILE`: the agent writes one
  findings file per phase holding only content (statements with their class, kind, path and location;
  identifiers with the evidence they rest on; matrix rows). The kit computes the source digest, the run,
  task and app ids, validates every item against the schema, the identifier scheme (namespace owns the
  phase, severity and evidence where the scheme requires them) and the evidence classes, refuses a citation
  to a path that is not a file under the workspace or to an id nothing defines, and merges into what earlier
  phases wrote: an identical item is a no-op, a different one is a finding unless `--replace`. It writes the
  files in the shape the other register writers use (no whole-file diff on the next `$ak decisions`) and
  backs up what it rewrites. `--dry-run` prints what would change.
- `scripts/import_qa.py`, verb `$ak qa-import --app-root DIR --input FILE`: takes a normalized file (rows,
  pages, each page's comments with author and date) that any connector's output can be mapped into, and
  writes `register.csv`, each page and an `answers.md` in the shape `$ak interviews` reads, a comment as an
  answer under its dated marker. A comment with no author or no date is written and reported; a file a
  person wrote is never overwritten.
- `skills/investigate/SKILL.md`: the two verbs, and what the agent does with a connector.

Measured: on a copy of a live project's finished workspace the writer added an item and an identifier, a
rerun was a no-op, and the kit's citation gate read the result; rewriting the project's own matrix through
the writer reproduces its bytes. The importer's round trip through the interview checker is tested,
including the A47 case.

Not done: the connector step was **not run**. The Notion connector reported `fetch` and `get_comments` as
available, but the session had no tool that calls them, so the mapping from a real page to the normalized
file is instructions in the skill, not something exercised. The first live use should compare what the
connector returns for one page with that page's comments in Notion. The throwaway scripts of the live
project are not converted: their content is that project's analysis, and only the mechanism moved. Phase 3
"seed rows with an empty workflow id" (`evidence_requirements.py`) is not supported by the writer, whose
matrix rows need a workflow id and a step.

### A123 - the records retyped what the scripts measured, and went stale; Stage 6 was prose around facts

**Found 2026-10-26 by the review of a live project's first finished screen.** The coding record said
parity was missing and review stayed blocked after parity had passed; the test instruction said "NO
PARITY", "65 passed" and "14 cases" when the reruns showed parity passing, a larger suite and 15
browser cases. Every stale phrase was a number or a status a script had measured, retyped into prose
and not retyped when it changed, and fixing them took a review finding and another iteration. Stage 6
had an agent play product manager and tech lead around what are again facts (the Stage 5 verdict, the
open follow-ups, the defaults the screen shipped on) before the user's one-word decision.

Changed:

- `modernize/scripts/screen_record.py` writes the measured facts between `<!-- ak:facts NAME -->`
  markers: in the coding record `status`, `files` (against `--base`) and `decisions`; in the test
  instruction `results` (per suite, from JUnit), `rules`, `g4`, `canaries` and `parity`; in
  `Final_Acceptance/{screen}.md` `acceptance`, with a computed recommendation and the rule that fired.
  Text outside the blocks is never changed. `--check` reports a stale or missing block. A block that
  differs from a rerun only in the plugin that wrote it is current, so a release does not make every
  record stale.
- Templates: a number or a status a script measures lives in its block, and prose points at it. Stage 6
  is the generated page plus the user's decision, with no PM or tech-lead agent. Its field names are the
  ones `review_queue.py` reads, so a pending acceptance reaches the queue. The review checklist §3.10
  requires `--check` to be clean.
- `MASTER_WORKFLOW.md`, `code-screen`, `test-screen` (results under `Test_Instruction/{screen_key}/`),
  `review-screen`, `modernize-screen` and the stage agents follow.

Measured on a copy of a live project's docs (read-only on the project): all nine blocks generated;
backend 47/47 and frontend 21/21, parity 22 same + 2 accepted, five canaries caught. The recommendation
was `business decision required`, because the screen predates UI sign-off (A121) and has no round.

Not yet done: a review file in the shape before A121 (one findings table per iteration, closures
recorded in later tables) is read as if every finding of its first table were open, so it needs the
one-time split into current state and history first. Lint results are not measured by any script and
stay hand-written. The README index tables of the records still carry hand-typed status columns.

### A122 - a run met the same environment traps again, and nothing checked the documents it wrote

**Found 2026-10-26/27 on a live project.** Each browser run met the same causes of a failure before
the screen under test was reached, and each cost a full run to recognise: the first run after a
frontend restart timed out in `page.goto` while the dev server compiled (the second run passed, so it
was filed as flaky); the dev server on a Windows bind mount served code it had compiled before an
edit; the shared response interceptor resolved a 500 with `undefined`, so a screen showed its empty
state over a backend failure; `docker exec` under Git Bash rewrote a container path. Separately,
nothing stopped a turn from ending on a registry or issue log a script rejects: a row that loses a
column still renders as a table.

Changed:

- `dev_stack.py`: `up`, `status` and `refresh` end by warming the frontend, which requests the page and
  walks the imports it names (bounded at 400 files), so the compile is done before the first browser
  test and a module that does not compile is a `warm FAILED HTTP 5xx for <file>`. New action `refresh`
  restarts the frontend and runs the same checks. Measured read-only on a live stack: 148 files warmed.
- `FRONTEND_TESTING.md` §The Stack Before The Run (the three causes above and what to do),
  `FRONTEND_CODING.md` §3 (a shared interceptor never turns a failure into a value, and a 500 must end
  in the error state), pre-flight step 9, the `dev-stack` and `test-screen` skills.
- Hooks (`hooks/hooks.json`): `SessionStart` prints at most eight lines about the project (installed
  plugin against the project's `KIT_VERSION`, registry counts, open issues) and nothing outside a
  modernization project; `Stop` runs the registry, issue-log and dependency checks of `validate_docs.py`
  and the plan check of `screen_scope.py` on the documents changed in the working tree, and asks for one
  more turn when a script rejects them. Findings in unchanged files and LOW findings are ignored, so a
  project's backlog of them never blocks a turn. Neither hook edits or creates a file.

Not done: the warm-up shortens the first compile but is not a substitute for the e2e config's own
navigation timeout; the polling setting for a dev server that misses bind-mount edits (a project's
`server.watch.usePolling`) is left to the project, because it was not tested here. `refresh` was run
on a throwaway compose stack (restart, then the checks, then the warm-up), not on a live project's
stack, whose frontend it would restart. The `Stop` plan check has no test that finds a real G2 finding,
only the skip when there is no extraction. The `Stop` check does not run `{{LINT_CMD}}` or the tests, which stay stage gates.

### A121 - the look of a screen was decided one review iteration at a time

**Found 2026-10-27 on a live project's first finished list screen.** It took eleven Stage 5
iterations, each one `approved with follow-ups` and nearly all on how the screen looked: the project
lead asked for UI changes after seeing it, and every request went through 3b and a full review
iteration. The review file grew past 100 KB because each iteration appended to it and the next read
it all. Nobody saw the screen in pictures before the lead did: the reviewer judged a UI from code and
DOM assertions, and five iterations passed a flicker (A118).

Changed:

- `FRONTEND_TESTING.md` §Visual Baseline: every visible state is screenshotted inside the e2e
  container (`toHaveScreenshot`), dynamic regions masked. The accepted baseline is what git holds,
  and `--update-snapshots` never turns a failing comparison green after sign-off.
- §UI Sign-Off, and a decision gate after G4 in `MASTER_WORKFLOW.md`: `screen_ui_sheet.py` builds a
  self-contained page with accepted against candidate per state, plus the as-is and to-be as
  references. The parent asks the user once: `accepted`, or a numbered list of changes. Changes go
  to 3b in one batch, which makes one UI round, and a UI round is not a review iteration. Stage 5
  starts on the frontend track only after the latest round is accepted, and the reviewer does not
  judge the look again. In a batch, the sheets of every screen are asked about once.
- `Code_Review/{screen}.md` holds the current review only, and earlier iterations go to
  `{screen}.history.md`. The three-iteration bound counts review-driven iterations only.
- Templates (Test_Instruction §4.6 sign-off table, Code_Review), test-screen, review-screen,
  modernize-screen, the tester and reviewer agents, and the group prompt follow. Cards regenerated.

Not yet done: no screen has run a sign-off round. A project keeps its own copies of
`Test_Instruction/README.md` and `Code_Review/README.md`, which need refreshing from the templates,
and an existing review file needs splitting into current state and history by hand once.

### A120 - every stage read every manual, and one context carried the whole pipeline

**Found 2026-10-27 reviewing a live project's first finished screen.** Every modernize skill told
the agent to read `MASTER_WORKFLOW.md` in full plus the rule documents: about 190 KB of manuals
(230 KB with the project's config and stage templates) before a stage did any work, re-read by
every standalone skill and every group agent. The whole pipeline ran in one context on one model,
so a coding stage carried the planning stage's reads, and mechanical work (running gate scripts,
reading their exit codes) ran on the same model as the planning and the review.

Changed:

- The manuals carry markers (`<!-- card: s2 s3a -->` ... `<!-- /card -->`, invisible when rendered)
  naming which stages need each section; every `##`+ heading sits in exactly one block, `none` for
  contents tables and rationale. Only marker lines were added; no manual text changed.
- `modernize/scripts/build_stage_cards.py` generates one card per stage into `modernize/cards/`
  from `cards.json`: plan, code-be, code-fe, test-be, test-fe, review, accept, parent. Pre-flight is
  only in the parent's card: it runs once per screen and its result goes into each dispatch.
- Card sizes as a share of the manuals: plan 50%, code-be 47%, code-fe 35%, test-be 48%,
  test-fe 34%, review 73% (the reviewer checks code against nearly every rule), accept 11%,
  parent 31%. Each stage agent starts from a fresh context holding its card (the largest, review,
  is 0.14 MB) instead of a context holding all the manuals plus every earlier stage's work.
- `agents/`: planner and reviewer on opus, backend-coder, frontend-coder and tester on sonnet,
  gate-runner on haiku with no edit tools. `modernize-screen` dispatches each stage to its agent,
  re-dispatches once on opus after the same gate fails twice, and runs Stage 6 itself. The
  standalone stage skills and `group-agent-prompt.md` read the cards.
- `tests/test_stage_cards.py`: marker validity, committed cards equal what the manuals generate
  (a manual edited without regenerating fails), and a size budget per card against tagging drift.

Not yet done: no screen has run through the agents yet, so the token saving is computed from file
sizes, not measured on a run. The next screen on a live project should be measured before and after.
Plugin `agents/` is Claude Code only; another runtime follows the inline fallback in `modernize-screen`.

### A119 - the stack reported healthy while its database was down

**Found 2026-10-27 on a live project.** The local database container had stopped overnight
(exit 255). `dev_stack.py status` still answered with exit 0, because the backend's health path
does not touch the database, and every screen failed with a 500. Starting the database with
`docker compose -f <compose> start db` said "no such service": the override that holds it is a
second compose file, and a command naming only the project's compose file does not load it.

Changed: `up` and `status` now read the database service's state (when the override is present)
and open the backend's database connection (`manage.py shell`, `connection.ensure_connection()`);
either failing is exit 1 with the command that starts it. They print the compose command with
both files. `templates/PROJECT_CONFIG.md` `DEV_DB` says the same. Tests cover the command and
the reading of a stopped or missing service.

Not yet done: the gates' `LINT_CMD` and `TEST_CMD` do not run `status` first, so a run started on
a stopped database still reports its first failures as test failures.

### A118 - a list flickered on every page change, and five review iterations passed it

**Found 2026-10-26 by the project lead, using a live project's first inquiry screen.** Each
page change replaced the table with the loading line for a moment. The screen's hook treated
every fetch as a first load: it emptied the rows and reported loading whenever a request was in
flight. The browser suite waited for the new page and checked it, which passes just as well on a
table that flickered on the way; the review checklist asked for loading, empty and error states
and nothing about a reload of data already shown, and five review iterations approved it.

Changed:

- `FRONTEND_CODING.md` §10 is now *Data States: Loading, Empty, Error, Refreshing*. Refreshing
  (page or page-size change, a filter applied again, a refetch on re-entry) keeps the rows shown,
  marks the region busy and never shows the loading state; the usual cause and the TanStack Query
  form (`keepPreviousData`, loading = `isPending`, refreshing = `isFetching && !isPending`) are
  named, and a data-dependent action's behaviour while refreshing belongs in the screen plan.
- `FRONTEND_TESTING.md`: four states, and **transitions, not only end states** — hold the reload's
  response back and assert what is on screen meanwhile; check the case fails against a hook that
  empties the rows while fetching.
- `templates/Code_Review_README.md` §3.3: a checklist line for refreshing, proved by a browser case
  that holds the response back.

Not yet done: no gate measures it. G3's UI coverage counts handlers and states that exist; it
cannot see a state shown at the wrong moment. A project's existing `Code_Review/README.md` is its
own copy and does not receive the new checklist line until someone copies it.

### A117 - a repeated flag silently replaced the one before it

**Found 2026-10-26, running G4 on a live screen.** `screen_rule_tests.py --junit` and
`screen_verify.py --canary` take a list (`nargs`), so `--junit a.xml --junit b.xml` keeps only
`b.xml` and `--canary x.json --canary y.json` reads one canary, with no message. G4 then
reported a coverage-map finding and one canary where four had run. `--tests` takes one folder,
so a screen with Python and browser tests cannot name both.

To do: `action="extend"` for the list flags (both spellings then work), and `--tests` as a
list. Until then the test instruction says to pass each list once.

### A116 - a screen planned before the permission catalogue denied every caller

**Found 2026-10-26, on a live project's first inquiry screen.** The project had issued no
function code for any screen yet. The screen plan treated that as the screen's open decision
and the coding stage added a permission class that refused every caller "until access is
decided". The screen could not be used, its tests patched out the check they should have
exercised, the browser suite needed a test-only harness because the real route was refused, and
the pipeline reported authorization as a blocker of a screen whose business logic was done.

Changed: `BACKEND_CODING.md` §12.4 *Before The Permission Catalogue Exists* (old 12.4 and 12.5
renumbered 12.5 and 12.6). A screen without a code runs on the project's authentication
baseline, like the screens before it; the gap is one `Known_Issues.md` row, a **release gate**
(the code from the catalogue, the decorator per method, one refusal test); the screens awaiting
a code are listed in one named place per layer, so the gate is a search.

Not yet done: no gate reads that release-gate row. A check in `validate-docs` or the review queue
that lists the screens still awaiting a code would make the release gate visible before a
release rather than at it.

### A115 - a report's printed output could only be supplied by hand

**Found 2026-10-26, on a live project's inquiry screen.** The screen's print button opens a
report in preview. G4 needed the legacy printed output and fresh cases run through the legacy
system, and the only evidence was a design-view screenshot (field placeholders, no rows): the
gate stayed HIGH until someone printed the report by hand, and a hand print carries no input
the replacement can be run on.

Changed: **`$ak report-output`** (`scripts/capture_report_output.py` / `.ps1`). On copies, as
`runtime-view` works: relinked backends, no start-up form. Per case:

- `--cases` replaces the named tables' rows on a fresh copy before the report opens (inserted as
  SQL: a DAO field's `Value` cannot be assigned from PowerShell, whose COM binder takes it for a
  string), so one input runs on both systems; without it the supplied data is printed once;
- `<case>.rows.json`: the RecordSource's rows, UTF-8, LF, a midnight date as `YYYY-MM-DD`, for
  `screen_parity.py`; the report's group levels go in the record;
- the rendered output: `<case>.pdf` where Access writes PDF; **Access 2003 cannot** (`OutputTo`
  "isn't available now"; Snapshot and RTF only), so there the preview is captured page by page,
  `<case>-p001.png`, turning pages with a key press after activating Access (none of
  `RunCommand`'s record commands moves a report preview) and stopping when a turn changes
  nothing (`Pages` is 0 unless a control references it);
- `--code auto`: on a host where the application's VBA does not load, opening a report with a
  module raises the VBA editor's error dialog, which never surfaces as an exception and holds
  the run. So `auto` does not probe: it keeps the code only when `runtime-view` showed the forms'
  code loading, and strips it otherwise, recording the procedures removed. A run that a dialog
  holds anyway ends at `--timeout`, and its Access process (its id written at start) is closed.

Two captures of one page are compared below the title bar: activation flicker redraws it in
another colour, which first read as an extra page. A case that fails is run once more and the
retry is logged: back-to-back runs occasionally fail to open the fresh copy (DAO "Not a valid
password") and the same case then runs clean.

Trial, on a scratch copy of a live project's Access files (Access 11.0, VBA not loadable): the
supplied data printed 4 rows; three synthetic cases printed 0 rows / 1 page, 1 row from 2
order lines / 1 page, 45 rows / 3 pages, each with its rows file. Then on that project's
workspace, 11 synthetic fresh cases over six kinds, compared with the replacement by
`screen_parity.py`: 5 same, 6 differing for reasons the rows show, among them that Access's
GROUP BY prints one row for names differing only in letter case, width or a trailing space.
A table field that refuses an empty string fails that case's load, and the log says so.

Not yet done:

- No PDF on Access 2003. Printing to a PDF printer would give paper rather than preview output,
  but every such printer asks for a file name in a dialog.
- A preview capture is pixels of one zoom; comparing it with the replacement's print is still a
  person's look (Tier 3), or an image diff with a tolerance nobody has set.
- `screen_parity.py` compares bytes, so the replacement's rows must be written with the same
  field names, or a case maps them; nothing maps them yet.

### A114 - an ask of another team had no home, and no queue item had a due date

**Found 2026-10-23, reviewing A111's queue with the project lead.** A decision of the project's
own often becomes a request to another team: a master that team owns needs two fields before a
screen can finish. That request was kept nowhere, so the queue could not say it was unsent, and
a screen could stay blocked by an ask nobody had made. A111 also left every item `waiting`: no
source carried a due date, so the page could not say what was late.

Changed:

- **`docs/External_Dependencies.md`**, a new modernize document (template
  `modernize/templates/External_Dependencies.md`, copied by bootstrap, `Audience: person`). One
  table: `ID` (`EXT-nn`), `Party`, `Ask`, `Source decision` (an item code), `Blocks` (screens,
  by registry name or `F-` id), `State` (`to-send`, `sent`, `in-progress`, `done`), `Sent on`,
  `Due`, `Link` (optional).
- **Review queue kind `external`.** Every row not `done`. High when it blocks a screen in the
  registry's Active Screens and is still `to-send`, or when it is overdue; medium otherwise.
- **`validate-docs`**: `external-id-duplicate` (HIGH), `external-state-unknown` and
  `external-sent-on-missing` (MEDIUM, a `sent` or `in-progress` row with no `Sent on` date).
  The states are read from the template's State Vocabulary, not copied, which is what A103's
  "Not yet done" asked for this kind of vocabulary. A key a modernize script reads by name
  (`REVIEW_DUE_DAYS`) no longer counts as a `dead-config-key`.
- **Due dates.** `REVIEW_DUE_DAYS` in `PROJECT_CONFIG.md` (new optional row, section 13,
  default `erratum=5, decision=3, plan approval=5, test sign-off=5, review=5, issue=5,
  external=10`; a kind left out keeps its default, `n/a` turns the defaults off). An item has a
  `start` only when its source records a date: an erratum's `created_at`, a dependency's
  `Sent on`, a coding record's 7.1 `Asked on`, a Known_Issues row's `Date`. Its `due` is the
  source's own `Due` (a column, or the erratum's new optional `due` field in
  `errata-contract.yaml`), else `start` plus the kind's days. The source's own `Due` stands
  without a start (a `to-send` row with a `Due` is overdue after it; the project lead's choice);
  a default deadline needs a start, so decision-queue items, plan rows, manual tests and
  acceptances carry none.
- **`--as-of YYYY-MM-DD`** (default today) is the day overdue is counted against. The JSON
  carries `as_of`, `start` and `due`, never an overdue flag; the page's Status column says
  `overdue` or `due YYYY-MM-DD`, with a line counting the overdue items. The same inputs and the
  same `--as-of` give the same bytes.

Trial, on a copy of a live project's workspace and docs with one invented `to-send` row
blocking `F-001`, `--as-of 2026-10-30`: 6 items, 1 high (the external row, named as the
registry names `F-001`), 4 medium, 1 low; the five errata are overdue (created 2026-10-21/22,
due five days later). Two runs gave the same bytes; `validate-docs` reported nothing on the
new file.

Not yet done:

- **Pipeline stops written by the skills (2a).** A gate's HIGH `examine / defer / cancel`
  prompt still lives only in the conversation; a skill should write a line the queue reads.
- Overdue does not change the risk of any kind but `external`; whether it should is the
  project lead's call once the defaults have been used.
- No command records a dependency's state change; the row is edited by hand, as
  `how_to_record` says.

### A111 - nothing told an owner what waited on them

**Found 2026-10-23, when the project lead decided that agents maintain the phases and the
modernize documents, and people only review and decide.** What waits on a person was kept in
six places, each in its own shape: open items in the decision queue, errata nobody had
confirmed, a pending answer in a coding record, an undecided gap-matrix row, a manual test
with no name in `Verified by`, a final acceptance left `pending`, and issue rows that need a
decision. A blocked track in the registry could also carry no stated cause. No page joined
them, so an owner had to open every folder to learn what was theirs. The kit had no
acknowledgement for an erratum either, so a correction stayed "new" forever or nowhere.

Changed:

- **`modernize/scripts/review_queue.py --repo <modernize repo>`** writes `docs/Review_Queue.md`
  (`Audience: person`) and `docs/review_queue.json` (for agents and the pipeline). The page
  opens with a count line ("N items wait on a person: H high, M medium, L low."), then one table
  sorted by risk, kind and screen; when nothing waits, one line says so. Each item has `kind`
  (decision, erratum, plan approval, test sign-off, review, issue), `risk`, `screens`, `ask` (one
  question), `evidence`, `how_to_record` (the exact command or edit that closes it), `source`
  and `status`. No date, so the same state gives the same bytes; a file it did not write is
  refused unless `--force`. `--dry-run` prints the count line and writes nothing.
- **Workspace lookup**: `--workspace`, else `AK_RUN_DIR` resolved against the repository root
  (as `validate_docs.py` does), else the repository's parent when it holds `manifest.yaml` and
  `output/` (the layout bootstrap looks for). Registers are read from `output/registers/`,
  `output/` or the folder itself.
- **Sources and rules.** Decision queue: items in the buckets blocking, proceeding, waiting and
  to-record; items with the customer and items settled by policy are counted in a note. Errata:
  an entry waits until it carries `acknowledged_by` (new optional field, with
  `acknowledged_on`, in `errata-contract.yaml`); this was chosen over "since the last build",
  which would drop an entry nobody read. Coding records: 7.1 Pending Answers rows not
  `answered`. Screen plans: §6 `open` and §5 `open-decision` rows that cite no decision-queue
  item (a row that cites one is listed through the queue). Test instructions: §4.4 Tier 3 rows
  with no `Verified by`. Final acceptance: User decision `pending`. Known issues: `open` rows
  of type `business` or `legacy-bug`, and `traceability` `open (HIGH)`, unless the row points
  at a queue item; MEDIUM and LOW are confirmed by the Stage 5 reviewer and are not listed.
  Registry: a `blocked` track only when no other item names the screen.
- **Risk mapping** (`RISK_RULES`): a queue item is high with no default or a HIGH severity
  (its own or what it blocks), medium for MEDIUM, low otherwise; a pending answer is high (the
  track is blocked); an erratum takes its severity, medium without one; plan approval and test
  sign-off are medium; an acceptance is high unless the recommendation is approve or approve
  with follow-ups; an issue is high for `open (HIGH)` and a blocked track, else its suffix,
  medium without one.
- **Skill `/ak:review-queue`.** A skill of its own rather than a mode of `screen-status`,
  because `screen-status` promises to write nothing and the queue writes two files. The script
  sits beside the other modernize scripts and is named like them. `screen-status` quotes the
  count line from `--dry-run`, which writes nothing.

Not yet done:

- **No due date anywhere.** No source records one, so every item is `waiting`; `overdue` is
  reserved and never set. Done in **A114** (`REVIEW_DUE_DAYS`, `--as-of`), with asks of other
  teams as a new kind, `external`.
- **Plan approval as a whole.** A screen plan has no approval field (§3.4 is `draft` or
  `frozen`, an agent's call), so the queue lists the plan's undecided rows, not "approve this
  plan".
- **Pipeline stops are not recorded as state.** A gate's HIGH `examine / defer / cancel`
  prompt lives in the conversation; only the `traceability` row it leaves is read. The modernize
  pipeline has no run-state file. Still to do after A114 (its 2a: a line the skills write).
- **Parity differences** (`differs` in a `screen_parity.py` result) are not listed: whether one
  is a defect or a difference to accept is first the agent's to examine, and the result file's
  place is set per project.
- **Recording is still by hand** for an erratum acknowledgement, a sign-off and an acceptance:
  each `how_to_record` names the file edit; there is no command.
- Planned next: **A112**, phases updated by an agent with a change
  digest that feeds this queue, and **A113**, a generated hand-off that replaces the
  hand-written Phase 5, with the specifications in `output/specs/`.

### A110 - phase documents for people became agent records once decisions were applied

**Found 2026-10-22, in an independent review of one application's five phases**, after a round of
decisions had been applied to them. The phases are written for a developer reading once; the
decisions are recorded for agents. Applying one to the other moved the record into the text:

- nearly every sentence ended in `Decided: <word> (<evidence id>)`;
- some sentences told the history of a decision: a list of replaced evidence ids and errata
  numbers, "superseded", a decision "decided again";
- per-screen field lists were pasted into a phase;
- evidence-id citations per document roughly doubled.

Conformance still passed: it checks that sections exist and ids resolve, not who the text is
for. A108 is the same gap seen from the decisions' side.

Changed (approved framework: two layers, every artefact declares its reader):

- **Layers.** Person layer: phases 1-5, the errata page, the question list. Record layer:
  registers, catalogues, target-intent records, traceability matrix, to-be, screen model.
  Bridge: `{APP}_Decisions.md`. `output-contract.yaml` lists them under `output_layers`, and every
  person- or bridge-layer page says `Audience: person` (or `bridge`) in one line near the top;
  `$ak errata` and `$ak decisions` write the line into their pages.
- **`{APP}_Decisions.md`** (`contracts/decision_page.py`, written by `$ak decisions` as its third
  output beside the phase documents). One row per decided item - risk ids, question ids, and
  decision-record row codes that no register holds, read from a TARGET_INTENT item's
  `attribution.question_id` or else the `row X` of its `source_location` - with the decision in
  force only: `Item code | About | Decision | What the replacement does | Evidence id | Replaces`,
  grouped by namespace and sorted, superseded decisions in a footnote list, a count line at the
  end. A decision is superseded when an erratum lists its evidence id or a later TARGET_INTENT item
  decides the same code; also when a later record says it `replaces` that id or code, or its own
  notes say it was `superseded by` something, so a decision recorded again under a new row code
  does not stay in force. No date, so the same registers give the same bytes; it will not
  overwrite a page it did not write without `--replace-handwritten`. A register whose
  `resolved_by` points at a retired decision is printed as a note.
- **Templates.** Every phase template states `Audience: person`, carries the four citation rules
  in its instruction comment (cite a decision by item code, one code per claim at the end of the
  sentence, no decision history, a list over about ten rows belongs in a catalogue), keeps the
  must-not list at the top (at most seven, each legacy fact, what the replacement does (item
  code), section), adds one `## Decided for the replacement` table (`Item | Decision | Effect on
  this phase`), and gives each risk table a `Decision` column after Mitigation - after it because
  the decision tools read the first five columns by position. Carried-forward tables are
  `ID | From phase | State | Closed by`. Phase 2's per-screen section is purpose, who uses it,
  what differs and risks, pointing to the screen catalogue and the to-be for fields and
  controls. Phase 5 opens with the developer's hand-off: target scope, one row per in-scope
  screen with its Phase 2 section, interfaces and export specification, open points (item code
  in the second column, so `--assume` still finds a question's one row).
- **Conformance**, readability group, WARN: `audience_declared`, `must_not_list_size`,
  `citation_density` (`CITATION_WORDS_PER_ID = 40`: more than one evidence id per 40 words of
  prose outside tables, code and the Evidence Register; one per 30 was tried first and every
  phase of the reviewed application passed it narrowly), `no_decision_history` ("superseded",
  "decided again", "re-decided", and "replaces" when it names an evidence id, an `E-` number or
  an earlier decision; a closed row's opening state is allowed). Apparatus group, WARN:
  `decisions_agree`, A108's first slice (below). The summary line now says `N warning(s)`.

Then, in the same change, on the project lead's decisions:

- **What a decision-record row says is read from the record.** The trial page showed most
  record rows as `decided` beside a statement that repeated the finding the decision answered.
  `record_rows` reads the row the evidence points at (`row X` or `attribution.question_id`) in
  the table of the record its `source_path` names: Decision from the `Decision` column (a
  leading `fix:` / `preserve:` word, else the cell shortened like About), "What the replacement
  does" from `What that means`, else from the Decision cell. The statement is the fallback only
  when the file or the row cannot be read.
- **The citation threshold stays at one evidence id per 40 words** (decided, not 30).
- **Writing order: prose first, then tables, then diagrams.** Prose carries the argument, a
  table holds a set, a diagram shows a mechanism; the one-diagram floor stands. Each phase
  template's instruction comment and `references/technical-writing.md` §1 say so; the old
  "write prose only for what neither can hold" line is gone.
- **Every cited evidence id is a link.** A citation reads `[A99-P1-CODE-004](#ev-a99-p1-code-004)`
  and its Evidence Register row opens with `<a id="ev-a99-p1-code-004"></a>A99-P1-CODE-004`: the
  id in lower case after `ev-`. Templates 3-5 gained the Evidence Register section the published
  documents already carried. New readability WARN `evidence_links`: an evidence id cited in prose
  or a table, outside the register, that is not a link to an anchor in the same document, and a
  link whose anchor is missing. `validate_evidence_citations.REGISTER_ROW` accepts the anchor
  prefix, and the question list's citation cleaner drops a whole link.

Not yet done:

- No published phase has been rewritten to the new shape; the checks only warn about the old one.
  A document's evidence ids are not turned into links by any command; an agent rewriting a phase
  writes them.
- `{APP}_Decisions.md` is not compared with the phases' `Decided for the replacement` tables:
  nothing checks that a phase lists every decided item that changes it.
- A question, unknown or assumption closed by a record with no table row (a whole-record
  closure, or an answers sheet) still reads `decided`, with the first sentence of its statement.
- The writing order is guidance; no check measures it. `prose_per_diagram` still warns on a
  section with much prose and no diagram.
- The layer checks measure EN documents only, like the rest of the readability group.
- `must_not_list_size` counts items; it does not check that each reads fact, replacement, section.

### A109 - a report sharing a form's name lost its id, and a form lost its handler count

**Found 2026-10-22, in an independent review of one application's generated catalogues.**
Three defects in the catalogue generator, each producing a row that looked right:

- **A report sharing a form's name showed the form's `F-` id.** `screen_indices` mapped
  object name to id, so the report's own entry (`<name> (report)` in the register) never
  matched, and its row carried the form's id. `ui/controls.json` was keyed the same way, so
  the report's controls replaced the form's, and the form's button left the interactive
  controls table.
- **A control event handler named in the local codepage was not an event procedure.** The
  deriver's `EVENT_RE` took `[A-Za-z0-9_]` names only, so a form whose only code was
  `Private Sub cmd<non-ASCII>_Click()` read `Event procedures 0`.
  `export_completeness.PROCEDURE_RE` had already been fixed for the same reason.
- **Two texts a reader could not use.** The Screen Catalogue intro ended `Still open: 7.`,
  where 7 was a Q&A register ID, not a count. Data catalogue §2.2 said "a key is expected
  here" on the referencing side of a join: an order table's store-code column joined to the
  store master.

Changed:

- `object_indices` maps (kind, name) to the `F-` id. A title ending ` (report)`, or an
  entry with a `kind`, names one kind. A plain title answers for both kinds unless another
  entry names that kind. `screen_indices` keeps its meaning (forms by name) and reads
  through it, so the wireframe builder and the runtime capture are unchanged.
  `controls_by_kind` keys `ui/controls.json` by (kind, object).
- `EVENT_RE` takes `\w` names and any of `Private|Public|Friend|Static`. It counts every
  `Sub <control>_<Event>` in the object's code, whatever script the control name uses, and
  form events as before.
- The register line says what each figure counts: `The Q&A register records N question(s);
  M of them name a screen.` and `Not yet answered: K question(s), Q&A ID(s) …`.
- §2.2 asks `referenced_side` about each unkeyed table. A table is the referencing side when,
  in every join it makes on that column, the other side's columns are a declared key (primary,
  or a single-column unique index), or more tables join to them than it joins to. Such a row
  reads `referencing side`. A pair joined only to each other still flags both.

Not yet done:

- The direction of a join (`FROM a LEFT JOIN b`: b is the target) is not recorded by
  `sql_relationships.analyse`, which orders each pair, so it cannot break a tie.
- Uniqueness in SAMPLE_DATA is not read. A column unique in the sample would settle a pair
  that the two rules above leave open.
- No real application has been re-run since the change; the catalogue rows the review quoted
  are not yet confirmed against a regenerated catalogue.

### A108 - nothing checks that a phase's text agrees with the decisions taken after it

**Found 2026-10-22, in an independent review of one application's five phases.** Every
question and risk had been decided, and conformance passed, yet the phases still described the
state before the decisions:

- in several places a risk's Mitigation prescribed the opposite of its disposition;
- one erratum was applied nowhere, although the errata page said every corrected passage was
  fixed in place;
- carried-forward tables called closed questions "unchanged";
- unknowns stayed open after their questions closed.

Conformance checks that sections and tables exist and that cited ids resolve. It does not
compare text with decisions.

First slice, in A110: `decisions_agree` (apparatus group, WARN). When the registers are loaded,
every risk a phase allocated whose `resolved_by` is a TARGET_INTENT item recording a disposition
must name that word (fix, preserve, drop, defer) somewhere in its risk row; and a carried-forward
row whose state says `open`, `unchanged` or `advanced` warns when the register has closed the item.
Each disagreement is reported. A risk row cites the item code, not the evidence id: A110's
citation rule replaces "names its evidence id" below.

Not yet done:

- a check that every `E-` entry's carriers mention the `E-` number;
- a check that a `UK-` whose `Asked as` question is closed is closed too, in the register (a
  carried-forward row is now checked against the register, not against the question);
- a check that a Mitigation does not prescribe the opposite of its disposition: the row naming
  the word is checked, not what the Mitigation says.

### A107 - accepted names for screens, queries and modules were never printed

**Found 2026-10-22, accepting a project's glossary.**

- The catalogues printed the accepted names of tables and columns, but kept the proposals for
  every form, report, query and module, although the glossary has a section for each.
  `load_accepted` reads only `tables`, `columns` and `terms`.
- It also keys by the Japanese name alone. A datasheet form named like its table could not
  carry an English name of its own.

Changed:

- `bilingual.load_accepted_sections` returns the accepted names per glossary section.
- `Naming.english(name, kind)` prints the name accepted in the object's own section.
  `kind` is one of `tables`, `columns`, `screens`, `queries`, `modules`.
- Every catalogue row passes its kind, so a form and its table print different English names.

Not yet done: `annotate_bilingual` still reads the flat map, so the narratives print a
screen's or a query's proposal, not its accepted name.

### A106 - the to-be screens could not show a deferred screen or a field decided read-only

**Found 2026-10-22, after an independent review of a project's phases.** All its decisions were
recorded, but its to-be register and wireframes dated from before them: a screen moved to Future
Scope was still proposed with its fields editable, a list whose date input the decider dropped was
still an `editable list`, and one form stayed in scope because its record's cell read
`out of scope; the table itself stays`. The scope reader matched a cell equal to `out of scope`
and nothing else, so a recorded deferral and a field-level decision had no shape it could read.

Changed:

- `to_be.scope_dispositions` reads a decision table cell that *starts* with `out of scope`,
  `deferred` / `future scope`, or `read-only`. The object is a screen, or `<screen>.<control>`
  for one control. `out_of_scope_objects` keeps its meaning and reads through it.
- `propose` takes the dispositions:
  - a deferred screen gets the pattern `deferred` and no regions;
  - a button that only opens a screen not built is dropped, with that reason;
  - a button that does more than open it keeps its work, and the mapping says it no longer opens
    that screen. Before, an import button that opened a new-store form at its end was dropped
    as a whole when that form was out of scope;
  - a control recorded `out of scope` or `deferred` is not proposed;
  - a field recorded `read-only` is shown and not edited, and the mapping marks it `changed`.
- `$ak wireframes` passes the dispositions, counts deferred screens, and the page says
  "Deferred by a recorded decision".
- The modernize registry seeder (`workspace_inventory`) puts a deferred object in Future Scope
  with the reason `deferred by a recorded decision`.

Not yet done: a decision that changes behaviour rather than scope (a different source table,
a server-side folder instead of an upload) is still not read; the to-be shows the legacy
behaviour there, and the decision lives only in the phase text.

### A105 - the catalogues undercounted writers and joins, and overcounted references

**Found 2026-10-22, in an independent review of one application's generated catalogues.**
Four defects, all in what the catalogue generator reads out of SQL and VBA, and all silent:
each produced a plausible number that was wrong.

- **A make-table query was a read.** `query_verb` classified a statement by its first word,
  so `SELECT ... INTO <table>` was `SELECT`. The Logic Catalogue reported fewer than half of
  the writing queries as writes. In the data catalogue the writer scan did see short ones,
  but labelled them `SELECT`, and missed any whose column list ran past its 200-character
  window or held a quoted literal before `INTO`.
- **A recordset writer was missed.** A table filled only through `OpenRecordset` or ADO
  `rs.Open`, then `.AddNew`/`.Edit` ... `.Update`, showed its `DELETE` writer and nothing
  else. The scan counted a recordset only when the literal argument *was* a table name,
  never a `SELECT` on one, never ADO, and then credited the whole object if any line of it,
  comments included, said `.AddNew` - so it was both too narrow and too loose.
- **A composite join was read as a join on its first column.** `ON a.x = b.x AND a.y = b.y`
  matched one equality after `ON` and dropped the rest, so section 2.1 listed `x` alone and
  offered it as the candidate key.
- **`Referenced by` counted substrings and comments.** The deriver matched names with
  `name in line`, so `Q受注` was referenced wherever `Q受注明細` was, and a name on a `'` or
  `Rem` line counted as a use.

Changed:

- `sql_relationships.make_table_target` reads the target of a whole `SELECT ... INTO`
  statement, with bracketed names and literals blanked. `query_verb` returns `SELECT INTO`
  for one, it is counted with the writers, and `write_profile` lists it among the target's
  writers as `SELECT INTO`.
- `sql_relationships.recordset_writes` reads VBA per procedure, with continuations joined
  and comment lines dropped. It binds a recordset variable to the table it is opened on -
  a literal table name, a literal `SELECT` on one table, or a variable holding one - through
  DAO `Set rs = ….OpenRecordset(…)`, `With ….OpenRecordset(…)` and ADO `rs.Open`, and
  attributes `rs.AddNew`/`.Edit`/`.Delete`, or `.AddNew` inside `With rs`, to that table as
  `<object>.<procedure> (RECORDSET)`. A `SELECT` with a join or a comma list after `FROM`
  is not attributed.
- `analyse` reads each `ON` condition whole, groups its `t.c = t.c` terms by table pair,
  and records a composite join as one `Relationship` on a column tuple. The catalogue prints
  it as `(x, y)` with status `INFERRED, composite`, and the candidate key is the column set.
- The deriver matches whole names only (an edge that is a letter, kana, kanji or digit must
  not continue into another), blanks the longest names first, and skips VBA comment lines in
  every object that is not a query.
- The `Written by` legend names every kind of write it can show.

Not yet done:

- A recordset opened on a string built by concatenation, or on a variable assigned more
  than one way, is still unattributed; `built_string_opens` counts them. Dataflow across
  procedures (a recordset passed as an argument) is not followed.
- A trailing comment after code (`x = 1 ' Q受注`) still counts as a reference; only whole
  comment lines are skipped. Stripping a trailing comment needs a quote-aware scan that a
  SaveAsText continuation line can mislead.
- `WRITE_STATEMENT` still reads VBA comment lines, so a commented-out `DELETE FROM` is
  still a writer.
- No real application has been re-run since the change; the counts the review quoted are
  not yet confirmed against a regenerated catalogue.

### A104 - common business words were missing from the term dictionary

**Found 2026-10-22, reading a second application's data catalogue.** A third of its names came
out `_partial_`, and some partial names were wrong rather than unfinished. `納品希望日` rendered
as `goods_date` because only `品` and `日` matched, and `用紙サイズ` as `for`. A48 made a project's
`terms:` section usable as vocabulary, but no project had added these words, and they are not
one project's words.

Changed:

- `ja-en-terms.yaml` gains `納品`, `納期`, `希望`, `予定`, `種別`, `管理`, `用紙`, `サイズ` and
  `レポート`, each with an English name no other term already uses, apart from `レポート`, which
  shares `report` with `表`. It also gains `最小` (`min`, beside `最大`), and the goods families
  `サラダ`, `サラダバー` and `食材`, and the screen, query and control words the same
  application's screen and logic catalogues were missing (`照会`, `一覧`, `保守`, `抽出`,
  `受発注`, `分`, `サブ`, `詳細`, `共通`, `初期`, `処理`, `パス`, `テキスト`, `ラベル`, `直線`,
  `埋め込み`).
- A term whose edge is a Latin letter or digit matches only a whole Latin word at that edge.
  `Ｐ` is a term, NFKC makes it `P`, and a column called `PaperSize` rendered as `p`, 11%
  covered. It is now `papersize`, complete. `DPコード` and `C品` still match, because their other
  side is Japanese.

### A103 - the docs validator checked registry statuses against a vocabulary nothing documents

**Found 2026-10-21, running `validate-docs` on a project whose registry had a screen at
`partial`.** `validate_docs.py` reported `registry-status-unknown` for a status the registry
template defines and the coding stage's end gate sets. The checker's set was `not_started`,
`in_progress`, `implemented`, `verified`, `deferred`. The template's Status Vocabulary is
`not_started`, `implemented`, `verified`, `partial`, `blocked`. `in_progress` and `deferred`
are Known_Issues statuses; no template, workflow, skill or script sets them on a registry row.
So a legitimate `partial` or `blocked` row was a MEDIUM finding, and a row carrying an issue
status was passed.

The defect class is a checker holding its own copy of a vocabulary that a template documents.
The copy drifts and nothing notices, because the tests only used `verified`.

Changed:

- `REGISTRY_STATUSES` is the template's five values.
- A test passes every documented status and still reports an undocumented one.

Not yet done: the checker does not read the vocabulary from the template, so the two can drift
again. A test that parses the template's Status Vocabulary table and compares it to the set
would close that.

### A102 - Stage 1 found no row for any screen of a workspace, and lost every decided risk

**Found 2026-10-20, running Stage 1 for a project's first screen right after A101.**
`screen_scope.py` had the defects A101 fixed in `screen_decisions.py`. It looked for the
registers in `AK_RUN_DIR` and one level below, and missed a workspace's `output/registers/`. It
also matched the matrix's `screen` cell to the screen's name exactly. The extraction writes that
cell as `F-001 <name>` or `F-002, F-003`, so G1 reported "no traceability row names" every
screen. That is a HIGH finding, and it stops Stage 1.

With that fixed, a second gap showed. A risk drops out of the scope as soon as it is decided
(`resolved_by`). But a decided risk is what the plan has to implement: `fix` is a requirement,
and `preserve` is a behaviour to keep. The four dispositions just recorded for the screen did
not appear.

Changed:

- `screen_scope.py` reads `output/registers/` too.
- It matches a matrix row by the screen's name or by the `F-` ids in its cell, and counts the
  screens an evidence item reaches by those ids.
- It passes the register to `screen_decisions.build`.
- It lists the decided risks placed on the screen, with the decision read from the evidence
  item that resolved each one.

### A101 - the decision tools could not see a workspace's queue, nor say what a decision left out

**Found 2026-10-20, interviewing the project lead through the open questions of the first screen
to modernize.** Five defects, each met while recording answers:

- `screen_decisions.py` looked for the queue in `AK_RUN_DIR` and one level below. A workspace
  keeps it in `output/registers/`, so pre-flight step 8 would have failed on the first screen.
- Pointed at the queue, it reported "0 items" for every screen. Items name tables
  (`object:<table>`), and the screen's `F-` identifier is titled only in the identifier
  register. The matrix's `screen` cells read `F-001 <name>` or `F-002, F-003`, which an
  exact match on the name never equals. A question about a column the screen's import writes
  reached no screen.
- `--decide` takes one of four choices and nothing else. `fix` recorded a risk's whole
  Mitigation, and one Mitigation asked both for a one-transaction import and for every batch's
  files kept. The decider wanted the first, and decided on the next item to keep no files.
- `--assume` printed the two edits the phase document needed and made neither. The conformance
  gate then reported the document until they were made by hand.
- An evidence item added by hand took an id a phase had already allocated. Every check passed,
  because all of them read the ids as a set.

Changed:

- `screen_decisions.py` finds the queue in `output/registers/` too. It takes the screen's `F-`
  from the identifier register and reads the `F-` ids out of a matrix cell. It links an item by
  its data: a table the screen's own matrix rows name in `data_target`. That link is listed and
  does not stop pre-flight, like a workflow.
- `$ak decisions --decide --note ITEM=text` writes the narrowing beside the decision, in the
  record and in its evidence statement.
- `--assume` edits the phase documents itself, and names any edit whose place it cannot find.
- `validate_evidence_citations.py` fails on two items under one id (`DUPLICATE`).

Not changed: there is still no command that adds an observation, or that closes a question by a
decision rather than an answer. Both were written into the registers by hand.

### A100 - every kit release asked each project to raise its `KIT_VERSION`

**Found 2026-10-19, after three releases in one day.** `KIT_VERSION` was described as the
version a project's screens are planned against, and pre-flight offered to set it to the
installed version whenever the two differed. The manuals are read from the installed plugin, so
the row pinned nothing; it only turned each release into a merge request on every project. It
also stopped nothing: a developer on an older install got a note, not a stop, and ran without
checks the project already relied on. The project's owner asked for the latest kit always, with
no hard version.

Changed:

- `KIT_VERSION` is the lowest version a project runs on. Pre-flight goes on with an equal or
  newer install and does not offer to raise the row. It stops on an older one, with the update
  command.
- The coding record names the installed version, so which kit built a screen is still traced.
- The `PROJECT_CONFIG` template, `DOCS_README` and bootstrap say the same.

### A99 - a key a stage cannot run without was accepted as `n/a`

**Found 2026-10-19, asking which configuration a screen's modernization reads.** A project was
bootstrapped with `FE_E2E_TEST_CMD` `n/a`: Playwright was a dependency with a script, but there
was no config, so detection found no command. Nothing objected to it:

- bootstrap ran the four commands only "when filled";
- `validate-docs` read `n/a` as a deliberate "does not apply";
- pre-flight stops only on an unfilled `{{...}}`.

The checklist item "`FE_E2E_TEST_CMD` runs" stayed unmet, and every screen's Stage 4b, whose
closing gate runs that command, could only end blocked. `FE_REFERENCE_SCREEN` was rightly `n/a`,
but nothing filled it once a screen had been reviewed.

Changed:

- `PROJECT_CONFIG` template: the rows a stage cannot run without are marked **Required**
  (`AK_RUN_DIR`, `BACKEND_ROOT`, `API_PREFIX`, `LINT_CMD`, `TEST_CMD`, `FRONTEND_ROOT`,
  `FE_LINT_CMD`, `FE_E2E_TEST_CMD`). `validate-docs` reports one left `n/a`, HIGH
  (`checklist-required-na`).
- Bootstrap: a runner that is installed with no config gets a minimal config, with one accept. A
  frontend image that cannot run the browsers gets a profile-gated service on the runner's own
  image. The end-to-end command is run once with the no-tests flag. A compose `run` uses
  `--no-deps`: without it the project's backend was recreated without the development override
  and lost its local database.
- `review-screen`: the first approved frontend offers itself as `FE_REFERENCE_SCREEN`.

### A98 - the To-be wireframe drew a smaller, colourless screen than the one that was built

**Found 2026-10-19, building the first screen of a bootstrapped project from its To-be.** The
reviewer compared the built main menu with the To-be and asked for four changes, none of which
the wireframe showed:

- Controls with no colour of their own (the open tab, the file picker, the current page) were
  white or grey; the project wanted its primary colour on them.
- The To-be drew 13px text and 30px buttons; the component library's defaults are 14px text and
  36px controls, so the screen as built looked larger than the one reviewed.
- The one action that consumes an upload sat on its own full-width row under the picker,
  instead of beside it.
- The screen title sat 2px above the content.

The UI design template also misled: "decoration does not [stay]" read as permission to drop a
menu's action colours, which the operators use to find an action.

Changed:

- `templates/wireframes.html`, To-be view:
  - 14px text, 36px controls, a 20px title with 24px under it;
  - one `--tobe-primary` (neutral until a project's UI design names one) on the open tab, the
    tab strip's rule, the file picker and the current page;
  - an upload followed by a single action draws that action on the picker's row, sized to its
    label, with the note below.
- `UI_DESIGN_TEMPLATE.md`: action colours are a meaning, not decoration; a control with no
  colour of its own uses the primary; systems of one family keep one root font size.

### A97 - nothing told a screen what it should look like

**Found 2026-10-19, before the first screen of a bootstrapped project was planned.** Several
sources described the frontend, and none of them said what a screen should look like:

- The wireframes said what each screen contains, and the To-be register held the same
  structure as data.
- The project's pattern documents said how a screen is built.
- The theme file and the component library configuration held a design system no document
  described.

The pipeline said "apply the project's design system" (`plan-screen`), and the To-be proposal
was "neutral until a project has a design system", but no `PROJECT_CONFIG` row named one. The
first screen built on that project, its main menu, carried one legacy colour verbatim: an orange
at about 2:1 contrast on white. It dropped the others.

Changed:

- **`UI_DESIGN_DOC`** in `PROJECT_CONFIG.md` §4. `plan-screen` applies it to the To-be layout and
  `code-screen` reads it for Stage 3b.
- `FRONTEND_CODING.md` §12 and §15:
  - The look comes from that document.
  - A legacy colour that signals a state is reproduced through the token the document names,
    never as a raw value.
  - A colour the document does not list is decoration and is not reproduced.
- **`templates/UI_DESIGN_TEMPLATE.md`**, with sections for principles, tokens, colours with a
  meaning, layout, tables and pagination, forms, and the legacy control to component map.
  Bootstrap Step 2b offers a draft from the theme file, the component library configuration and
  the colours `{APP}_ToBe.json` carries.
- `validate-docs` reports a `FE_PATTERN_DOCS` or `UI_DESIGN_DOC` file that is not there
  (`checklist-doc-missing`).

### A96 - a project's docs folder held nine kit manuals beside its own files, and a new developer had no way in

**Found 2026-10-15, reviewing the first project bootstrapped by 2.17.0.** The developer asked three
things:

- Why `docs/` held kit files when the kit was an installed plugin. Bootstrap copied the nine
  pipeline manuals into every project, to pin the manual a half-finished screen was planned
  against. The developer could not tell those files from the project's own.
- How a new developer would find the way from install to a merged screen. No such guide existed.
  The project had also been set up with `docs/` gitignored, following an older project whose
  docs folder held customer data. The registry, the issue log and the screen plans were then on
  one machine only.
- Whether the plugin had an install guide. It had one, but nothing in the project pointed to it.

Changed:

- **Bootstrap no longer copies the manuals.**
  - The screen skills read them from `${CLAUDE_PLUGIN_ROOT}/modernize/docs/`, and their keys
    resolve from `PROJECT_CONFIG.md` on read.
  - A project that keeps its own copy under the same name in `DOCS_DIR` is read first.
  - The pin is the new `KIT_VERSION` row. Pre-flight step 1 compares it with the installed plugin
    and names the changelog entries between them. It never raises the row unasked.
- `PROJECT_CONFIG.md` §10 and §11 and `DOCS_README.md` say which files are the project's and
  which ship with the plugin. The pattern templates and the `CLAUDE.md` block point at the
  manuals by name.
- **`/ak:dev-stack`**: a skill around `dev_stack.py`, so a developer starts the stack without
  knowing where the plugin cache keeps the script.
- Bootstrap Step 5:
  - It warns against installing host dependencies into a folder the stack mounts. A host
    `node_modules` in `frontend/` made the container's `pnpm install` fail with `EACCES`.
  - It proposes `validate-docs-report.md` for `.gitignore`.

Not changed: whether `DOCS_DIR` is committed is the project's call. It should be committed unless
the folder holds customer data, which a project that keeps its analysis workspace outside the
repository does not.

### A95 - bootstrap ended at documents: no stack ran, and the pipeline's pre-flight required run-state.json

**Found 2026-10-15, right after A94, on the same project.** The test command could not run
because of two problems:

- The backend's `.env` named a database on a network the developer's machine could not reach.
  The compose file had a backend and a frontend and no database.
- On the Windows host the suite failed before any test body ran. pytest keeps the current
  test's id in an environment variable, and a parametrised id with a long Japanese sample
  exceeded Windows' 32767-character limit. The same suite passed in a Linux container
  against a throwaway PostgreSQL: 146 passed.

Interviewing the user settled the shape:

- Bootstrap builds, runs, migrates and checks. It stops before importing master data, which
  needs real data.
- The development database is a local PostgreSQL container.
- `LINT_CMD` and `TEST_CMD` run in the backend container.

The same review found that the pipeline's pre-flight (step 5) read `run-state.json` and had no
answer for a workspace built phase by phase. Stage 1 would have stopped on the first screen of
the project A94 had just bootstrapped.

Changed:

- **`modernize/scripts/dev_stack.py`** (`plan`, `up`, `status`, `down`) reads the compose file
  through `docker compose config --format json`, so it needs no YAML library.
  - It tells the backend and frontend services apart by what they run, and creates the external
    networks the compose file expects.
  - It writes a gitignored `docker-compose.override.yml` with a local PostgreSQL service and the
    backend's database settings pointed at it. Each override gets its own password. The script
    refuses when git would track the file, and never overwrites one.
  - It builds, starts, makes and applies migrations, and waits for the health path and the
    frontend page. The project's compose file and scripts are not edited.
- **PROJECT_CONFIG §12 Development Stack**: `COMPOSE_FILE`, `BACKEND_SERVICE`,
  `FRONTEND_SERVICE`, `DEV_DB`, `HEALTH_PATH`. `LINT_CMD` and `TEST_CMD` are written to run in
  the backend container.
- **`bootstrap-project` Step 4b** proposes those rows from `dev_stack.py plan` and runs `up`.
  Step 5 runs the commands in the stack.
- **`MASTER_WORKFLOW.md` pre-flight**
  - Step 5 takes a workspace's `$ak conformance` as its phase gate.
  - New step 9 checks the stack with `dev_stack.py status` and brings it up when it is down.

### A94 - bootstrap could not seed a registry from a workspace, and its checklist was handed over unread

**Found 2026-10-15, bootstrapping the first project whose five phases were written phase by
phase.** Three gaps showed in one run:

- The registry seeder required `run-state.json`, which only `$ak run` writes. A workspace built
  verb by verb never has one, so Step 3 stopped with exit 2. The registry was then typed by hand
  from the Phase 2 prose, which is the step bootstrap exists to automate.
- `validate-docs` reported two citations of another subsystem's issue log as dangling. They were
  qualified in parentheses, `A98 (Known_Issues.md #14)`, which the provenance pattern did not
  read. It also reported `_ScreenCatalogue.md` and `_LogicCatalogue.md` in the kit's own
  `PHASE_OUTPUT_GUIDE.md`, written without their `{APP_ID}` prefix.
- The Validation Checklist was reported, not met. The project was declared bootstrapped with two
  §3 modules that had no app and four commands nobody could run.

Changed:

- **`scan_phase2_inventory.py` reads a workspace** (`modernize/scripts/workspace_inventory.py`).
  - Without `run-state.json`, a directory with `manifest.yaml` and `output/` is read from what the
    kit already wrote there: the `F-` identifiers, the reference graph, the screen model's
    subforms, the Phase 2 `Entry points` table and the `out of scope` rows of
    `input/target-intent/`.
  - Forms reached from an entry point become Active Screens, and each carries the reports it
    prints and the subforms it embeds. Forms nothing opens become Future Scope. Objects a decision
    excludes are listed, not written.
  - The gate is `$ak conformance` on the Phase 2 document.
  - A module is filled without a guess when exactly one §3 scope names the object or its `F-` id.
    The id is matched as a whole token, so `F-001` is not found inside `WF-001`.
- **`--write-registry`** writes the accepted proposal into `Screens_Registry.md`. It refuses a
  registry someone has edited.
- **`validate-docs` checks the readable half of the checklist** (`checklist-*`): each §3 module
  has a directory under `BACKEND_ROOT`, each evidence directory and `AK_RUN_DIR` exists and holds
  a file, and the registry has a row. It also reads `A99 (Known_Issues.md #n)` as provenance.
- **`bootstrap-project` Step 5 brings both to clean.**
  - Bootstrap fixes what it owns, each with one accept: the documents it copied, an unqualified
    citation, a module without an app.
  - It sets up commands that cannot start into ignored locations.
  - It names what only the user can clear.

**Note for the modernize half (2026-10-15).** Extraction (the five phases) is the part that has
run on real applications end to end. The modernize pipeline (bootstrap, Stage 0 to Stage 5) has
been run on one project, and much of it was rebuilt there by hand rather than through the kit.
Expect to change it while the next project goes through it. Each gap found during a screen's
modernization becomes an `A`-entry here and a release, the way the extraction gaps did. A project
under way picks the change up with a plugin update. The docs it already copied keep the version
its screens were planned against, until bootstrap is re-run for them.

### A92 - the modernize pipeline had no picture of the screen it was about to build

**Found 2026-10-12, reviewing the legacy runtime mockup with the maintainer.** A mockup of the legacy screen is
useful only beside the screen that replaces it, and there was none: `plan-screen` described the new screen in
prose, a developer imagined it, and nothing could be compared with the legacy one before code existed.

**Decided by the maintainer (2026-10-12):** one screen model, three views on one page per screen - as-is
(runtime mockup, the evidence), to-be (the proposal the developer implements), and the mapping between them;
the design view is a debugging toggle. The to-be is neutral until a project has a design system.

Changed:

- **`contracts/to_be.py`** proposes a to-be per screen from the legacy model: the pattern (menu, list, editable
  list, form, master-detail, out of scope), regions in neutral components (summary, menu groups by tab page,
  table with typed columns headed by the labels above them, actions with what each button opens or runs,
  embedded lists with the master first), and a mapping row for every legacy control - kept, changed, dropped,
  out of scope, or needs a decision - with its reason. Column types come from the sample values, not from names.
  Scope comes from the TARGET_INTENT records' decision tables.
- **`$ak wireframes`** adds a To-be view (the proposal, with the mapping under it), and writes `output/registers/{APP}_ScreenModel.json` and `{APP}_ToBe.json` as the contract the
  modernize side reads. Neither carries a row of data.
- **`plan-screen`** starts the frontend contract from the proposal, copies its mapping, and records every departure.

**Reviewed by the maintainer (2026-10-12), second pass:** the to-be keeps the legacy behaviour, structure and
colours as far as it can - an operator who finds every word, button and status colour where it was needs little
retraining - and departs only where a technical gap leaves no choice; and a list must say how it pages.

- **Familiar first.** Regions are placed where their legacy controls sat (section, then top, then left); tabs stay
  tabs in their legacy order; buttons, values and instructions keep their colour and weight. A change is made only
  for a recorded decision or a technical gap, and its mapping row says `technical:`. Two gaps are recognised: an
  instruction naming a folder on the operator's PC (`C:\...`, or `C:¥...` on a Japanese system) becomes a file
  upload, the words around the path with it; and an unpaged list.
- **Pagination.** A list's table pages as a current web list does (range and total, page numbers, 20/50/100 rows
  a page); the mapping records the legacy navigator and how many rows its window showed as what changed. The total
  is the record source's own count, which `$ak mockup-data` now reads (`total`), not the rows sampled.
- A caption on the line above a field is its label when none sits beside it.

**Measured against the running application (2026-10-12).** One application was run on a disposable copy, its
master on a substituted drive as production names it, every form opened in form view, and each control's runtime
properties (visibility, geometry, colours, back style, border and effect, font size and weight, enabled) set against
what the runtime mockup draws. Nearly all property values agreed; every disagreement was one of three causes,
now fixed, and all agree after:

- a control omits every property at its form's default, and the form's unnamed `Begin TextBox` (and so on) block
  holds that default - a form whose text boxes are all transparent wrote it once there (`wireframe.type_defaults`);
- SaveAsText writes BorderStyle as `OldBorderStyle`, which was not read;
- a special effect draws its own edge whatever the border style, an unstated effect on a text box whose border is
  transparent is flat, and a label's own effect was ignored.

The mockup also drew every sampled row and counted only the sample: a list now scrolls inside its saved window
(`wireframe.window`, which also notes a form whose own `Form_Open` maximizes it) and counts its whole record source.
Form-level properties (view, record selectors, navigation buttons, pop-up) already agreed on every form.

**Third review (2026-10-12):** no Compare view (the As-is and To-be views draw the same screen, and the mapping
lists every difference, so a side-by-side page added width and nothing else); the design view no longer prints each
control's role on it (the side panel shows it on click); the to-be's description sits under it, over the mapping;
a to-be button carries its label only, what it does being in the mapping; pagination follows current web practice
rather than the legacy navigator. Fourth and fifth reviews: every list page is paged, whatever the sample holds; a list shown inside
another screen (a master-detail part) draws no pager; the delete column is labelled and its cell says Delete; menu buttons outside the tabs line
up with those inside; the legacy form behind an embedded list is a reviewer's note, not a heading; and the design
view is no longer a view of its own - the As-is view's controls open their definition in the side panel on click, and
a "Definition layout" toggle shows hidden controls and every section.

**Not yet done:** a design-system renderer for the to-be (it is plain components); an editable to-be that a person
adjusts and the pipeline re-reads; the proposal does not yet read a recorded disposition to change a control
(only scope), nor reports. The runtime measurement above was a one-off: see A93.

### A93 - the runtime mockup's fidelity is not measured by the kit

**Found 2026-10-12, with A92.** The measurement in A92 ran from scratch scripts. Running an application needs what
its production host had (a mapped drive, a master on a share), and on an analysis host its VBA may not load at all
(an Access runtime whose VBA environment is not its own: every form with a module is cancelled on opening, error
48). Two more gaps showed on review of the scratch captures: a pop-up form is its own window, so a capture of the
Access window showed it empty, and a datasheet form opened as a form showed one row.

Changed:

- **`$ak runtime-view`** (`scripts/capture_runtime_view.py` / `.ps1`) works on copies with
  `access_snapshot_extract`.
  - It re-points every link whose target has a supplied backend's name at that backend's copy. This
    replaces substituting a drive: the application reads the supplied data and the host's drives stay as
    they are.
  - It removes the start-up form and opens each form in its default view, a datasheet as a datasheet.
  - It captures the Access window with every pop-up window of the process drawn where it sits, and reads
    each control's runtime properties through `Eval`.
  - With `--code auto` it detects a host that cannot load the VBA from the first form with a module, and
    removes the code-behind of every form on the copy by a SaveAsText / LoadFromText round trip.
  - Each form records the opening procedures (`Form_Open`, `Form_Load`, `Form_Activate`, `Form_Current`) that
    went with its code. Such a form is captured as its definition and data show it, and the report says so.
    Access is closed whatever fails.
  - The capture log carries each form's `F-` id.
- **`$ak wireframes --check-runtime`** sets each drawn control against its runtime properties
  (`contracts/runtime_fidelity.py`, whose `drawn()` mirrors the template's rules). It reports agreement per
  property and per form, groups the disagreements by cause, writes `registers/{APP}_RuntimeFidelity.json`, and
  exits 1 on any disagreement. A system colour is compared as written on both sides.

**Not yet done:** the capture does not follow a form's opening code where it changes what is shown (a filter or a
record source set in `Form_Open`): such a form is named, not reproduced. Reports are not captured at runtime.

### A91 - a wireframe drew the design view: one row of a list, and a locked field looked like an input

**Found 2026-10-12, reviewing the wireframes of an application before its Phase 4.** The drawing matched the
design-view capture, and the design view is not what an operator sees. Three defaults SaveAsText omits made it
wrong: `DefaultView` is omitted at 1, Continuous Forms, so a list was drawn as one row (most forms on that
application, confirmed by reading each form's property from Access); a control's `Enabled`, `Locked` and the
form's `AllowEdits` decide whether a text box is a field to type in or a value to read, and the drawing showed
both alike; and a control at its default `Height` writes none, so most text boxes on a list were drawn as lines.

Changed:

- **`wireframe.form_mode`** reads the view and the edit, add and delete permissions with their real defaults.
- **`wireframe.control_role`** names the role an operator meets: editable field, read-only value, calculated
  value, button, disabled button, link, drop-down, embedded list or form (by the embedded form's own view), and
  the rest by type, each with the definition fact that decides it.
- **The wireframe page** draws by role, with a legend; repeats a list form's Detail section; states each form's
  view and permissions; and shows a control's role and reason when clicked.
- **The screen catalogue** carries `View` and `Editable fields` per form.
- **`definition_controls`** fills an omitted `Width` or `Height` from the form's default block, then from
  Access's default, and marks the record `size_defaulted`.

**Part 2, the same day: a runtime mockup, not a drawing.** A drawing of the right controls is still a page of empty
boxes. What the people who use a screen recognise is the screen as it runs, with its data. So:

- **`$ak mockup-data`** (`collect_mockup_data.py`) reads the first rows of each form's record source and of each
  table/query row source, from copies, with every link whose target file has the name of a supplied database
  re-pointed at that copy. Written to `.ak/extracted/mockup-data.json` as DATA_STATE with each file's SHA-256.
  It needs `access_snapshot_extract`, and the file holds customer data, so it never leaves the workspace.
- **The wireframe page opens on a "Runtime mockup" view** beside the design view: an Access 2003 window with
  its caption, record selectors and navigation bar; each section in its own colour (Access BGR and system
  colours); each control in its own font, colour, alignment and 3D effect; a list form filled row by row with
  a new-record row when it allows additions; a datasheet as a grid; a drop-down showing its display column;
  a subform drawing the form it embeds, filtered by its link fields; formats applied, including custom date
  formats with escaped literals; `=Now()` and `=Date()` evaluated. Hidden controls are not drawn. Where no
  row could be read, values are made up from field names and drawn in brown, and the page says so.
- **SaveAsText escapes a backslash as two**, and a caption holding a path printed both. Unescaped in one pass.
- A form's own properties, the record source among them, are read with continuation lines joined.

**Not yet known:** the Access default sizes are the documented 2003 values; a database created by a later version
whose form default block is silent may differ by a few pixels. A report is not drawn. An expression other than
`Now()`, `Date()` and page numbers is printed as written rather than evaluated, and conditional formatting is not read.

### A90 - the managed route sealed a bundle of names: no form text, no controls, and a capability nothing could produce

**Found 2026-10-09, writing Phases 2 and 3 of a new application acquired from its `.mdb` alone.** The extractor
wrote every form and report with `SaveAsText`, and the bundle carried none of it. Phase 2 had to read the staging
folder by hand, and Phase 4 stayed `BLOCKED` on a capability no adapter in the kit ever reports.

Changed:

- **Definition text reaches the bundle on the managed route.** The adapter now inlines each form, report and macro
  definition into its component record, as the imported route already did, and reads the control inventory out of
  the definition (`adapters/definition_controls.py`) into `ui/controls.json`. On the run that found it, the screen
  catalogue went from no caption and no control to every caption, and the wireframes from no form drawn to every
  form with its controls.
- **`spreadsheet_interface_inventory` and `file_interface_inventory` had no producer.** The spreadsheet and text
  backend profiles required one of them, and the only remedy printed was to supply files. Acquisition now derives
  them from the `TransferSpreadsheet`, `TransferText` and `OutputTo` calls in the acquired code, the same calls the
  logic catalogue lists as files crossing the boundary.
- **A record source wrapped onto continuation lines was cut at the first line.** Long SELECTs were published
  ending mid-word. The pieces are now joined.
- **A form named like a table took every reference the table earned.** SQL cannot name a form, and elsewhere a line
  now points at the screen only when it opens or embeds it.
- **The screen catalogue's `Phase 2` column read `—` everywhere**, because it searched `output/` for the identifier
  register, which lives in `output/registers/`.
- **Q&A pages exported one at a time were "not in the register"**, and an item linked to one was reported as naming
  a register that does not exist. With no CSV, the pages' own properties are the register now. The finding for an
  answered page with no dated marker names the second common cause: an answer typed into the body.
- **`$ak design-view`** captures every form and report in design view from a temporary copy whose startup form is
  removed, for an application nobody can start on the analyst's machine. It needs `access_snapshot_extract`.
- **`investigate` tells the agent to sort a handed-over folder into `input/` itself** and show the operator why.

**Not yet done:**

- The catalogue keys a screen's `F-` by name alone, so a form and a report of the same name share one.
- Phase 4's `trigger_effect_output_trace` still needs SAMPLE_DATA, and an application whose input files no longer
  exist can only waive it, even when its last batch survives in the database.
- `init` still cannot tell an export template from a sample before extraction; the agent sorts it (above).

### A89 - the first run of a new application through the easy path: generated text described another application, and three steps hid what they knew

**Found 2026-10-09, taking a new split-file application from an empty folder to a published Phase 1.** The
operator supplied one folder of mixed files and did not know which inputs the kit needs. Every defect below
was met on that run, not reasoned about.

Changed:

- **Generated legends carried facts about one earlier application.** The data catalogue named that
  application's database id as its example and told every reader the application "reaches two SQL Server
  databases over ODBC", which was false for an Access-only application; the logic catalogue retold an errata
  entry by that application's procedure and module names; the screen catalogue's built-name example used
  one of its report names. The database id is now read from the bundle, the target-type sentence counts the
  ODBC targets the bundle's links actually name, and the examples are placeholders. Test: the legend of a
  bundle with no ODBC link says so, and with one link counts one.
- **`acquire run` printed `PARTIAL` and nothing else.** The reason was one linked table whose target drive
  was absent, listed in the bundle among hundreds of exclusion lines. The run result now carries the non-exclusion
  failures and an exclusion count whenever the bundle is not `VALID`.
- **`init` filed documents as samples by extension.** A setup guide and a scope note (`.txt`) and two legacy
  workbooks (`.xls`) became `kind: sample`. Under `input/documents/` and `input/shared-docs/` the directory
  now decides; elsewhere the extension still does.
- **`preflight` reported no shared documents beside a `shared-docs/` holding two.** A V2.2 manifest has no
  `japanese_documents` key, so the list was always empty. The directory is now the declaration.
- **`preflight` printed every installed skill**, about a hundred names, ahead of the input preconditions it
  is run for. It now prints a count and the names a check looks for.

**Not yet done (seen on the same run):**

- A link whose target is a database the manifest also declares is not resolved against that artifact, so
  the bundle shows the link with no columns and the run is `PARTIAL` although the target was read.
- Two databases leave both roles `unknown`; the links inside the frontend already say which file is the
  backend, and `init` could propose it with that link as its source.
- The bundle carries no row counts and no last-written values, so "how current is this copy" needed a
  hand-written DAO probe. On that run it found that the supplied backend was years older than the data in
  the frontend.
- There is no screenshot route for an application nobody can start: forms can be opened in design view on
  the snapshot without running code, and captured.
- `$ak assess` has no CLI verb; it is `preflight` plus `acquire plan`.

### A88 - a developer had to know which skill came next, and fill seventy config rows the repository already answered

**Found 2026-10-08, reviewing all ten skills for how many questions a developer is asked.** The goal is a
developer who decides only what a machine cannot. Reading the skills against that, most questions were the
agent's to answer: which screen comes next (every single-stage skill stopped and asked, with no candidates),
which skill comes after this one (none said), whether to run the missing upstream stage (they refused and
told the user to run it), and above all `PROJECT_CONFIG.md`, about seventy rows left to a person although
the repository's settings, `pyproject.toml`, `package.json` and CI file answer most of them. One rule was
wrong outright: `modernize-screen` Hard Rule 8 forbade setting `implemented` before review, while
`MASTER_WORKFLOW.md`'s update gate sets it at the end of coding and keeps `verified` for review.

**Decided by the maintainer (2026-10-08):** the agent is the interviewer and the developer the one who
submits: a developer supplies input and reviews output. A value the agent can find, it proposes with its
source; a person accepts or edits it. The first real trial is on a project the maintainer will name.

Changed (skills and READMEs only, no script):

- **`bootstrap-project`** detects its five inputs before asking, proposes every other config row from a
  file it cites (one `ok`), resolves the copied documents, runs the config's Validation Checklist and
  `validate-docs` itself, and ends with the one command to paste. A row nothing on disk answers still
  stays `{{...}}`: a proposal with a source is not a guess, a value without one is.
- **The single-stage skills** offer the candidate screens from the registry when none is named, offer to
  run the missing upstream stage, and end by naming the next skill. **`screen-status`** defaults to `all`
  (it writes nothing) and gives each screen a `Next` column with the command to paste.
- **`investigate`** gains `$ak next <APP_ID>`: run the next unfinished step of the flow until a person is
  needed, then say what for. `$ak phase` is `<1-5>`; there is no Phase 6 (A78), and the references,
  `runtime-capabilities.yaml` and the QA report template that still said "Phase 1-6" now say 1-5.
- **Hard Rule 8** now reads `verified`. The slash examples all carry the `ak:` prefix.
- **The root README** leads with one diagram of the whole chain, marks the only places a person is asked,
  and starts in three steps; the full command table moved into a collapsed section.

**Not yet known:** none of this has been run on a real project. The proposal step's precision on a
repository that is not Django + React, or whose settings are split across modules, is unmeasured, and
`$ak next` has no CLI verb behind it — it is the agent reading `$ak status`, so its stopping points are
only as good as that report.

### A87 - the kit stops where a developer's machine stops: nothing shows the build runs in the customer's image, or what "ready for stage" means

**Found 2026-10-08, in an interview with the maintainer about deployment and environments.** The goal is a
developer who decides only what a machine cannot. Until this entry the chain ended at a merge request whose
tests ran in a host virtual environment against a probe database. The customer runs Docker. So "green" and
"runs at the customer" are two different claims, and the kit proved only the first.

**First part built (2026-10-08): gate G4 in the image.**

- `screen_context.py` asks Docker what a build would send (a throwaway `FROM scratch` stage that copies the
  context and exports it; nothing pulled, no image kept) and refuses `.git`, any `.env` and the patterns a
  project names. It asks Docker rather than re-implementing the ignore rules, so it reads the context exactly
  as the build will, including a Dockerfile's own `<name>.dockerignore`.
- `screen_check.py` gained a `context` block (checked first), a `preflight` that may be several commands (build
  the image, then anything else), a `junit_file` for a runner that writes its result under the mounted folder
  (moved out of the code after the run; a stale one is deleted before it), and `{root}` in commands.
  `screen_canary.py` fills `{root}` with its scratch copy, so a container command mounts the broken copy and
  never the real code.
- **Proved**: tests for each part, one running Docker (skipped where no Linux engine exists); 11 mutations of
  the new code, all caught. **Run on the real application**: its backend image built for the first time on
  this machine, the context check passed (only the two application folders, 80 MB), and gate G4 ran with the
  backend tests inside the image on the shared database network. On all three screens the findings, rule
  states and 13 canary verdicts were identical to the host run; the result file did not stay in the checkout.
- **What this does not prove**: the project's compose file mounts the checkout's back end over the image's
  code, and the container run does the same, so it proves the code passes with the image's interpreter and
  packages, not that the image runs without the mount.

**Second part built (2026-10-08): the browser tests against the served image.**

- `screen_check.py` suites take `up` (start a service once, before the suite's first screen), `ready` (wait
  for a url to answer) and `down` (stop it after the last screen, whatever happened). Suites now run one after
  another for every screen, then the rule check, canaries and G4 run per screen, so a service starts once and
  its port is free again before a self-started suite or a canary needs it. A canary on a suite with `up` is
  refused: the break would need a rebuilt image.
- **On the real application the served image is not the compose stack.** Compose mounts the front-end folder
  and runs the package install inside the container, which would write Linux binaries over the developer's
  own installed packages and break the host suite. The suite instead runs the built front-end image with no
  mount (its production build and preview server, settings passed at run time, not built in) and points the
  browser tests at it through the variable the project's test config already honours.
- **Proved**: tests for each part (a service started once for two screens and stopped once; a failed start or
  a service that never answers makes the suite unavailable and is still stopped; a failed stop is said; bad
  blocks refused). On the real application, the full run of its three screens: back end in its image,
  browser tests against the self-started server and then against the front-end image served with no mount,
  all green; G4 unchanged (0 HIGH, 0 MEDIUM, the reviewed waivers at LOW); 13 canaries CAUGHT; the image
  started once and no container was left running (845 s in all).
- This proves the front-end image builds and serves on its own. The back end still runs with the checkout
  mounted (the first part); its image running without the mount is unproved.

**Decided by the maintainer (2026-10-08):**

- **Where the kit's automation ends**: the trial branch (the project's pre-develop branch). From there to
  stage and to production is a person's step. The kit does not deploy to either.
- **The trial branch has no server**: every trial run is local, on the developer's machine. "The trial
  environment" in this entry means the compose stack built from that branch on that machine, nothing hosted.
- **Environments the project has**: a developer's machine, the trial branch, stage, production. The customer
  runs containers, so the container image is the reference; a virtual environment stays a faster option for
  the developer, not the proof.
- **The database the container tests use**: a throwaway one the kit clones for the run, as the host runs do
  now; not the database the compose stack keeps.
- **Who approves stage**: a person, the maintainer or another; there is no fixed list. The kit records the
  name and the date given at approval, as it does for a waiver (A85), and checks neither.
- **What the kit must show about the image**: it builds from a clean checkout; gate G4 (A84, A86) runs inside
  the container, not only in a virtual environment; and each screen runs on the full compose stack, with the
  front-end browser tests pointed at it.
- **Old data is in scope**: the kit produces a migration script and compares old and new output (parity, A84)
  on the customer's real database copy. That copy is supplied by the customer and must never enter this
  repository (it is public); the run takes its path as an argument.
- **"Ready for stage" means all of**: G4 green with no waiver lacking a reviewer and a date (A85); parity on the
  real data; the customer has looked at the screens on the trial environment. The last is a person's step: the
  kit prepares the screen list and the questions for the customer, nothing more.
- **No pipeline file**: the trial branch has no server and so nothing a pipeline could run on. The kit gives
  one local command that runs the whole chain (build the image, G4 in the container, the compose stack,
  parity) on the developer's machine, and puts no pipeline file in the project. An earlier answer, a pipeline
  file proposed for the trial branch only, set to do nothing on the production branches, in a separate merge
  request a person reviews, was given before it was known that no server exists. It stands as the rule if a
  pipeline is ever proposed: a pipeline file the kit writes must not overwrite the customer's.
- **Browser tests, split in two**: canaries keep the self-started front-end server (each break on the compose
  stack would need a rebuilt image); one extra pass of the browser tests runs against the compose stack's front
  end, as the proof that the image works.
- **Where the customer's database copy lives**: in the project's documentation folder, under `input/`, which
  git ignores. The run mounts it into the container read-only.
- **The documentation folder is `docs/`** in every project. A prefixed name (`<app>_docs/`) is only for a
  project that already had a `docs/` folder of its own; the one application that has one got its prefix that
  way, by accident, not by design. Whatever the name, it goes in `.dockerignore`. **Done in the kit
  (2026-10-08)**: `PROJECT_CONFIG.md`, `bootstrap-project` and `validate-docs` give `docs` and say when to
  prefix; bootstrap's report says when the docs directory would be in a Docker build context, and suggests
  the `.dockerignore` line without editing it. Not done: nothing checks an existing project's context;
  that is the build-context check above, still to build.
- **The throwaway database is a clone of the probe database** the host runs already use; the probe database
  itself can be built by migrating the customer's database copy.
- **The compose pass and the self-started server take turns**: both want the front end's port, so they run
  one after the other, never side by side.

**What was read in the one application's repository (2026-10-08, branches fetched):**

- Only the `stage` branch has a pipeline file: one `deploy` job, `only: stage`, that pulls the branch on the
  server and runs compose with a rebuild. The trial and development branches have the container files (a
  compose file and a Dockerfile each for back end and front end) and no pipeline. The `main` branch holds a
  README only.
- **Ignored by git is not ignored by Docker.** Compose builds the back end with the repository root as its
  context, the back-end Dockerfile ends with `COPY . .`, and `.dockerignore` lists caches and `node_modules`
  only. The documentation folder sits under the repository root, so on a machine that has it every image
  built today already contains it, and a database copy placed in its `input/` would be in the image too. The
  folder must be added to `.dockerignore` (a change to the project's repository, so a merge request a person
  approves) and the kit's command must refuse to build while the build context would include it, checked on
  the context, not assumed from the ignore file. The customer's database copies were already in that folder;
  no image of the application was on the machine when this was checked. The same held for `.git`, the local
  agent folders and their worktrees, an output folder, logs, and the local `.env` files. A list of exclusions
  keeps missing the next tool's folder, so the change proposed on 2026-10-08 (not merged) is an allow-list:
  exclude everything, allow the two application folders, drop caches and `.env` inside them. The kit's check
  should read the context the same way: list what would be sent, not trust the ignore file's intent.
- **The back-end image does not hold the code it runs.** `COPY . .` puts the repository root at the
  application folder, so the code lands one level down (`backend/`), and compose then mounts the host's
  back-end folder over that same application folder. At run time the code and `.env` come from the
  developer's checkout; what the image copied is hidden and only adds size. Stage's compose file is the same.
  So "the image is the reference" is not yet true of this project: a G4 run "in the container" would test
  the mounted checkout inside the image's interpreter and system packages, which is still worth proving,
  but it is not proof that a built image runs on its own. The build context was made an allow-list of the
  two application folders on 2026-10-08 (proposed, not merged; measured 473 MB down to 82 MB); the mount is
  unchanged and is the project's to decide.
- A pipeline file on the trial branch **travels with every merge into stage**. If stage then holds a different
  file at the same path, the merge conflicts or silently replaces the deploy job. So the proposed file cannot
  be assumed safe by `only:`/`rules:` alone: it needs either another path (a pipeline can include a file from a
  named path) or a check, before the merge request is opened, that no other branch holds a file there. That
  check is the one the maintainer's earlier rule already requires, and it must be done by the kit's tool,
  not remembered.

**Not known, to decide when built.**

- Whether one clone of the probe database serves the whole run or each screen gets its own.
- Whether a second project's container files follow the same shape (a build context at the repository root, a
  copy of everything). The `.dockerignore` check must work for any context, not this layout.

**Order.** After A86: running G4 in a container is the same orchestration with a different command and
environment, so it should be a runner setting there, not a second script.

### A86 - gate G4 is a step a project script performs, so a project that has no such script never runs it

**Found 2026-10-08, reading the script one application keeps to run G4 (A84) over its screens.** The kit
holds the pieces (`screen_rule_tests.py`, `screen_canary.py`, `screen_verify.py`) and the `test-screen` skill
says to run them, but the part that runs them in order for each screen (the tests with a JUnit result, the rule
check, each canary, then G4) is not in the kit. One application wrote it for itself, kept it out of its own
repository on purpose, and it is the only place that order is written down. Another project would have to
write it again, and a run that skips a step (the canaries are slow) looks the same as one that did not.

**Built 2026-10-08: `modernize/scripts/screen_check.py`**, named in the `test-screen` skill and in
`TRACEBACK_GATES.md`. The project keeps one JSON file (suites, and per screen the tests, rules, plan,
coverage map, waivers as `{reason, by, on}`, canaries, parity result); the script runs the plan check, each
suite with a JUnit result, the rule check, the canaries and G4, and writes the results and `summary.json`.

- **Suites are command templates**, `{tests}`, `{junit}`, `{python}`; `pytest` and `playwright` are presets of
  the same thing, not two code paths. A suite may name required files, programs and a port nothing may be
  listening on; a suite that cannot run is an error of the screens that need it, not a skip.
- **A skipped step is said.** `--skip-canary REASON` passes the reason to G4, which now lists it at LOW
  (`screen_verify.py --canaries-skipped`), instead of the project script dropping a finding by its wording.
  `--skip-suite NAME` is recorded per screen. An optional `preflight` command stops the run with its own
  output (a missing database reads as that).
- **A config the run cannot honour is refused before anything runs**: unknown fields, a waiver of a rule the
  screen does not list, an undated or malformed waiver, a canary on a suite with no tests, a suite with no
  `{junit}`.
- **Proved**: 32 tests on a synthetic project running the real scripts; 11 mutations, 9 caught at once, one
  guard found redundant and removed, one gap (a suite that passes and writes no result) closed by a new
  test that catches it. **Run on the real application's three screens beside its own script**, against
  the same probe database: identical G4 findings, identical rule states, identical canary verdicts (13
  canaries) on all three; both reported the same configuration fault (a canary whose `find` text now
  occurs twice in the code). The kit's run took 674 s, the project script's 763 s.
- **CI found a canary bug the machines here did not**: on a fast runner, a break of the same length written
  in the same second as the file's last change was read from Python's bytecode cache (keyed on whole-second
  mtime and size), so the tests passed and the canary SURVIVED. `screen_canary.py` now moves the broken
  file's mtime at least two seconds past the original; a test checks that guarantee and fails without it.

**Found by the real run, not the kit's to fix**: the project's config now gives every one of its nine
waivers `by=agent`. G4 reads that as a named reviewer and lists them at LOW. The reviewer is typed, not
authenticated (A85), so nothing stops a name that is not a person's; whether the kit should refuse names
like `agent` is open.

**Still open**: the project script is untouched and still the one its project runs; replacing it with a
config for the kit's script is the project's decision. Parity is read, not run. Citations are read from one
suite's test folder only (the rule check reads one).

**What the project script is, read in full (298 lines, plus a 191-line JSON file).** Checked against the
claim that it is generic:

- **Generic already**: the order of the four steps; the per-screen loop; `--screen` (pick screens),
  `--skip-canary`, `--skip-frontend`, `--timeout`, `--results-dir`; the config check (unique screen keys, a
  waiver needs a rule that exists and a reason); the exit codes (0 / 1 / 2); a canary is broken in a copy,
  never the real code; the rule list in the config is compared with the ids the screen plan carries (it calls
  the kit's `screen_rule_ids.py`); a skipped canary run is not reported as a finding about the screen.
- **Tied to the project, and so config or a runner setting in the kit**:
  - the folder layout: two fixed roots (`backend/`, `frontend/`) and the tests resolved from the first test's
    folder;
  - the runners: `python -m pytest` and Playwright, hard-coded, including `--junitxml`, Playwright's
    `--reporter=junit`, its JUnit output variable, `CI=1`, and the path of its command-line entry in
    `node_modules`. A project on another test runner has nothing to plug in;
  - the front end's preconditions: a fixed port (3006), the check that nothing already listens on it (a
    server already running would be reused and would serve the real code, not the copy a canary breaks),
    node on the path, `pnpm install` named in a message. The port check is a real safeguard and should stay,
    but the port is the project's;
  - the environment the backend tests need (a reachable database, its variables, the interpreter that has
    the project's packages): named in the docstring, not checked, and what it takes to satisfy lives outside
    the script;
  - how the kit's tools are found: `AK_PLUGIN_DIR`, or a pinned revision fetched from GitHub into the results
    folder. Inside the kit that whole step disappears: the tools are the script's neighbours;
  - the paths and a few words in the docstring and messages (an unversioned documentation folder, the name of
    a test script) which belong in the project's own README, not the kit.
- **Coupled to the kit's wording**: with `--skip-canary` it drops the one G4 finding whose text contains
  "no canary was run". Moved into the kit it must ask G4 not to raise it, not filter a sentence.
- **Data, not code**: the 191-line JSON is almost all the project's: per screen a key, a name, test files,
  rule ids, canaries (file, text to find, text to put), the plan path, front-end specs and canaries.
  The kit needs only the shape and a check of it.

**What the kit script should do, and what the project keeps.**

- The kit owns: the order, the flags, the results folder and `summary.json`, the exit codes, the port and
  tool-availability checks, the config check, and calling G4. Test commands are config: a command template
  per suite with the JUnit path given to it, so pytest and Playwright are two presets of the same thing,
  not two code paths.
- The project keeps one file: the screens (name, tests, rules, canaries, plan path), the test commands, the
  paths, the front-end port, and the waivers. **A waiver carries who accepted it and on what date**
  (A85); the script passes `by` and `on` through to `screen_rule_tests.py`. The project's current file has
  neither, so G4 would raise all of its waivers at MEDIUM until a person adds them. That is the right
  outcome, and it needs a person's name, not mine.
- The environment (database, packages, a free port) stays the project's. The script may run an optional
  project-named check first and stop with its output, so a missing database is reported as that, not as
  every test failing.
- The kit's copy must carry no application name, screen name or rule id: it is a public repository and
  the plugin stays project-neutral. Its tests use a synthetic project.

**Not known, to decide when it is built.**

- Whether a second application's layout is a single root with no front end (a config with one suite must
  work) or something the two-root shape does not fit. One application has been read.
- Whether the orchestration should also run `screen_parity.py` where a legacy output exists, or only what
  the current script runs.
- How a project that cannot run a canary in a copy (a build that needs its whole tree) says so without it
  reading as a pass: `INCONCLUSIVE` exists, a config switch that reports "not run, by choice" does not.
- Whether the result of a run should be stored, so a later review can ask "was G4 run on this commit".
  Nothing enforces G4 today (A84, A85); a stored result is the least a pipeline needs to enforce it, and
  enforcing it is a separate decision for the project's pipeline.
- The first run of the moved script on the real application is the proof; synthetic tests will not find
  what the real one does (A84).

**Order.** A85 (merged) supplies the waiver fields the config carries; the project's own script stays as it is,
untouched; the kit's version has now run on the same three screens and given the same verdicts.

### A85 - a waiver named no one who accepted it, and a coverage map could cite a test nobody wrote

**Found 2026-10-08, reading what gate G4 (A84) does with the two things a person types into the verification.**
`screen_rule_tests.py --waive RULE=reason` set a rule aside and G4 listed it at LOW, so a gap could be
closed by anyone, on any day, with nothing recording who. And the coverage map's Test column was prose:
the rule-test result judged a rule by the JUnit files and the tests' own citations, and never opened the map
to see whether the tests it names exist. A map line naming a test that was renamed, never written, or
abbreviated with an ellipsis read as proof and was caught by nothing.

- **A waiver carries who and when**: `--waive "RULE=reason;by=NAME;on=YYYY-MM-DD"`. Only trailing `by=`
  and `on=` fields are read, so a `;` inside the reason stays in it. The old form still works and is
  recorded without a reviewer. A malformed field (an empty `by=`, a date that is not `YYYY-MM-DD` or not a
  calendar date, a field given twice) is an input error, exit 2. The result records `waivedBy` and `waivedOn`.
- **G4 reads them**: a waiver missing either is MEDIUM, saying which; a complete one is LOW as before,
  with the reviewer and date in the text. A waiver a passing test now covers ("drop the waiver") needs its
  reviewer too.
- **The coverage map's test names are looked up.** With `--coverage-map` and `--tests`, each backticked name in
  a row of a table whose first column is the rule (other tables of the document are not read, so a
  known-issues table is not mistaken for the map) is looked up among the functions and classes of the
  Python test files read. `Class::test` and `test[param]` and `test()` are reduced to the name. A name
  no file defines goes to `coverageMap.unknownTests` with its row's rule, and G4 raises it at MEDIUM.
  A map given with no Python test to look in is `namesChecked: false` and G4 raises that at MEDIUM too:
  silence is not a pass. The exit status of the script is unchanged.
- **Proved by mutation**: 27 deliberate breaks of the two scripts, each of which must turn a test red; the
  first draft let two survive (a guard that was redundant, a date format that the parser happened to accept)
  and was tightened. Run on the saved results of a real application's three screens, the new check
  flagged all 9 existing waivers at MEDIUM and one coverage-map line naming a truncated test name; its
  first draft also flagged a test named in a known-issues table, which is how the table scope was found.

Not done, and weak:

- **The reviewer is typed, not authenticated.** `by=` is a name a person writes; nothing checks that
  it is a person with the authority, or that the date is today.
- **Names are checked for Python test files only**, as rule citations are. Another stack's coverage map is
  `namesChecked: false` and so MEDIUM; there is no way to say "checked by other means".
- **A name in a table whose first column is not called "rule" is not read**, so a project that titles it
  differently gets no check, and no message saying so.
- **A name is looked up by its last segment**, not by its class, so `Other::test_total` passes if any file
  defines `test_total`.
- **Nothing enforces G4** (A84): the finding exists, and nothing stops a screen from reaching review with it.

### A84 - a green test run was read as proof: nothing compared output, showed a test could fail, or tied a passing test to a rule

**Found 2026-10-07, reviewing what the modernize pipeline's test stage (Stage 4) leaves behind.**
Stage 4 writes tests and runs them, and the traceback gates G1 to G3 check coverage "never
correctness". So a screen could reach review with a green suite and nothing else: the reviewer
judged output parity by eye against a sample, the coverage map's Status column was typed from
memory, no one had shown that the suite could fail, and a rule "proved by a test" was a sentence in
a table. A pass was a claim.

Five scripts under `modernize/scripts` and a change to the `test-screen` skill, each script computing
one verdict from files and none writing the project's code (landed 2026-10-07 as #81, #82, #85, #86,
#88, #90, #91, #93, #94). The design was informed
by the public `code-modernization` plugin of `anthropics/claude-plugins-official` (its idea of a
proof built from checkable files); no file of it is used or copied.

- **`screen_parity.py`** (#81, #86): saved legacy output against the new output, byte for byte.
  A mask names what may vary and why, and keeps the position of a difference; a tolerance covers
  decimal numbers only, never above 1% relative or 1e-6 absolute; an accepted difference carries a
  reason and is still listed. A missing file, an empty output or a run that compared nothing is a
  failure. `--min-fresh N --min-kinds K` demands inputs nobody used before (boundaries, empty,
  oversize, malformed, reordered), each on bytes no other case ran on.
- **`screen_canary.py`** (#82, #94): breaks one line in a scratch copy and runs the suite. CAUGHT is
  the only pass; SURVIVED (no test depends on the line), INCONCLUSIVE (the break stopped the suite
  running, or made every test fail, which is what a build error does to a whole page) and NO
  BASELINE are not. `--link` brings a folder the copy skips (`node_modules`) in as a link and takes
  it out before the scratch folder goes. The runner's summary is read as printed, one line or several.
- **`screen_rule_tests.py`** (#85, #90): which of a screen's rules a test that ran and passed names,
  from the runner's JUnit result (backend and front end together). TESTED, FAILING, NOT RUN,
  CLAIMED (only the coverage map says so), UNTESTED, WAIVED. A test names a rule in its name or
  title, or in a Python test's docstring, decorator or comment; ids match whole. Citations in files
  that have no result in the run are not counted. A waiver needs a reason, is a person's decision,
  and is listed.
- **`screen_rule_ids.py`** (#93): a screen the register holds no rule for still has rules, written
  in the plan's mapping table, and every screen numbers its flow from 01. Ids are `BR-<PREFIX>-nn`,
  the prefix being the screen's optional `rule_prefix` in `Screens_Registry.md`, declared by a
  person and unique across the registry. Reports the prefix, each row's id, what a bare `BR-nn`
  should become, and duplicates, another screen's prefix, unknown scopes. A mapping row with no id
  is a legacy concept and is left alone. `screen_rule_tests.py --plan` reads the rules from those rows.
- **`screen_verify.py`** (#88, #94): gate G4, end of Stage 4. Reads the results above and files
  findings on the gate severity ladder: HIGH for no parity, a failed rule test, a surviving canary or
  a missing rule-test result; MEDIUM for unproved rules and inconclusive or absent canaries; LOW for
  an accepted difference or a waiver, and for a waiver a test now makes unneeded. A missing result
  is a finding, never a pass.
- **`test-screen`** (#91, #94) closes Stage 4 with these in order, and the Test_Instruction
  template gains a G4 header field and a verification section.

Each tool has its own test file with mutation checks: deliberate breaks of the script that must turn
a test red. Several first-draft tests let a mutant survive (a guard hidden behind an exit code;
assertions on the verdict but not the reason) and were tightened. Each tool was then run on the
maintenance screens of a real application, and the first run of each found a defect the synthetic
tests could not: rule citations in a file outside the run were counted as "named, not run"; mapping
rows that are legacy concepts were given rule ids; a scope longer than the pattern allows read as
"no id"; a front-end runner prints `1 failed` and `12 passed` on two lines and only the last was read.

Not done, and weak:

- **Nothing enforces G4.** It is a step in a skill and a script a project may run by hand. The
  tools read files and re-run nothing, and do not check how old a result is: run them after the last
  change to code or tests.
- **A canary on a constant a test imports survives**, because the test builds its expectation from
  the constant. The guidance says to break the line that applies a value.
- **Citations inside a test's source are read for Python only.** Other stacks must put the rule id
  in the test's name or title.
- **No rule has a priority.** Every rule in scope is checked, and the ones a screen does not use or
  cannot assert are set aside by a person with `--waive`; the register has no P0 field to separate them.
- **Parity needs the legacy output to exist**, and no script can tell that a fresh input was written
  after the build or by someone other than the author of the recorded cases.
- **Rule ids minted from a prefix are screen-local.** When the extraction later covers the screen,
  its register ids should replace them; nothing migrates the old ones.
- **A front-end canary needs Node, a browser and a free dev-server port**, and the kit script does
  not check the port: a dev server already running there is reused by an end-to-end config and
  would serve the real code. A project's wrapper must refuse to start in that case.
- ~~`validate_docs.py` does not check the registry's `rule_prefix`~~ **Done 2026-10-09**: it reports a prefix of the
  wrong shape and one two screens declare, both HIGH (`registry-rule-prefix-invalid`, `-duplicate`), with the shape
  `screen_rule_ids.py` reads back. Checked on a real registry: clean as it is, both caught when broken in a copy.

### A83 - a wireframe drew every tab page on top of the others and showed nothing of a list

**Found 2026-10-07, running A79's page on a live application.** Two gaps A79 had stated.
Controls on the pages of a tab control share coordinates, so the drawing stacked them.
A combo or list box was a box with its name in it, and what it offers lives in its
definition: the row source, how many columns, which are shown, which is bound, and whether
a typed value outside the list is accepted.

**Measured on one application's bundle.** It has no tab control. It has 19 combo boxes.
Nine carry their row source in the definition. The other ten carry none, and each of those
is assigned one in the form's own code, in the procedure that opens the form. A drawing
that said "no row source" for those ten would have been wrong ten times. Two row sources
are SQL longer than one line of the definition, so reading only the first line would give
a different query.

Change, in `contracts/wireframe.py` and the template:

- `definitions()` reads each named control's properties from the definition text, joining
  continued lines and unescaping `\"`.
- `assigned_in_code()` names the procedures in the form's code that assign a control a row
  source; a comment assigns nothing.
- A list carries `list`: the row source type and text, the procedures that set it,
  columns, the shown ones (a zero width hides one), the bound column, the control source,
  limit-to-list, and a value list split into rows.
- A control carries `page`, found up its parents, so an option button inside a group on a
  page is on that page. A tab control carries `pages` in definition order and draws a tab
  strip; a page is not drawn as a box. The first page an operator can see is shown first,
  and a hidden page's tab is dashed and drops out of the operator's view.

Not done: what a procedure assigns as a row source (it is the procedure's text, and
often built from strings); fonts and images; reports.

### A82 - one evidence item every screen cites put every rule it backs on every screen

**Found 2026-10-07, measuring the scope the modernize pipeline computes per screen.**
`screen_scope.py` links a rule or a risk to a screen through the evidence they share (A75 slice
4c). On a live application, more than half the screens' traceability rows cited one evidence item
whose source was the whole UI export, so three risks and one rule reached seven of thirteen screens
through it, and every one of those screens owed the rule a mapping row. One of the three risks was
about hidden functions of the main menu, which is not among the seven: the coarse link put it
everywhere except where it belongs.

Two changes, chosen together by the maintainer:

- **Broad evidence places nothing on its own.** An evidence item cited by half the matrix's screens
  or more (never fewer than three) is broad. An entry that cites any narrower item is placed by the
  narrow one alone; an entry whose only link is broad is listed as cross-cutting, with the broad
  item named, and its rules are not owed a mapping row on every screen it reaches. Measured on the
  live application, the rules and risks in scope across all screens fell from 67 to 39, and nothing
  that a narrow link placed was lost.
- **A person can place an entry.** `$ak decisions --place ID=F-nnn[,object:<name>] --by NAME`
  (`contracts/decision_place.py`) writes `screens`, `placed_by` and `placed_on` on a business rule
  or a risk; `ID=` removes it. A placement decides alone: the scope stops consulting evidence for
  that entry. All or nothing, refused for a missing, superseded or non-rule/risk entry, an unknown
  `F-`, or an author who is not one of the decider's people.

The threshold is a calibration on one application: half the screens. MASTER_WORKFLOW Stage 1 tells
the agent to read the cross-cutting list and to ask the user to place an entry, never to place it.

### A80 - a question with no default stopped a screen, and the only way on was editing the register

**Found 2026-10-07, on a live application whose main import screen could not pass pre-flight.**
A question that names a screen directly and has no default is BLOCKING, and
`screen_decisions.py` stops pre-flight on it (A75 slice 4b). That stop is right: there is
nothing to proceed on. But the question had been with the customer for seven weeks, and the
register already modelled the way on - a `needs.default` naming an `AS-` whose `if_wrong`
says what to correct - while no command wrote one. `--decide` records a risk's disposition;
nothing gave a question an assumption.

The maintainer chose to keep the stop and add the command. `$ak decisions --assume ITEM
--that TEXT --if-wrong TEXT --by NAME [--on DATE]` (`contracts/decision_assume.py`):

- allocates the next `AS-`, in the phase that allocated the question, because that phase's
  document is the one that has to change, and records `assumed_for`, `assumed_by` and
  `assumed_on` on it;
- sets it as the question's `needs.default`; the question stays open, so ID-13 holds the
  assumption to the answer when it comes;
- refuses an item that is missing, closed, without `needs`, a risk's disposition, or already
  on a default, and an assumption with no statement, no `if_wrong`, no author, or an author
  who is not one of the decider's people; a refusal writes nothing;
- warns when `if_wrong` names no identifier, since its refresh set would be empty, and names
  what the question blocks as candidates;
- prints the phase document edits the gate needs (the Questions row's Default cell, and a row
  in the Assumptions table), writes the register with a backup, and rebuilds the queue.

`screen_decisions.py` prints the command under the items that stop pre-flight, and
MASTER_WORKFLOW step 8 says the assumption is the user's to write, never the agent's.

Rehearsed on a scratch copy of the live workspace (not written): the question moved from
blocking to proceeding on its new assumption, the import screen's pre-flight went from exit
1 to exit 0, and the phase gate stayed green because that document's Default cell is
pre-contract prose and is not compared.

Not done: the command does not edit the phase documents. It names the two edits; making
them is the phase's work, in every language the document is written in.

### A79 - a developer rebuilding a screen had every fact about it and no picture of it

**Decided 2026-10-07 with the maintainer, replacing the PPTX retired in A78.** Phase 2
describes each form in prose, the ScreenCatalogue enumerates its controls as rows, and
screenshots exist for some forms and not others. The bundle already holds the geometry:
`ui/controls.json` gives every control's position, size, section, type, caption,
visibility and click handler, and the form's definition text gives each section's
height. So the picture is generated, for every form, with nothing guessed.

The maintainer chose: legacy as-is (not a proposed design for the replacement), forms
only, one self-contained interactive page per application, generated from the bundle
like a catalogue rather than rendered after QA.

Change: `$ak wireframes` (`scripts/build_wireframes.py`, `contracts/wireframe.py`,
`templates/wireframes.html`) writes `{APP}_Wireframes.html`. A list of forms by `F-` and
name; each form drawn section by section at 15 twips to a pixel; hidden controls dashed,
and an operator's view that removes them; a control's type, caption, handler, tooltip,
position and size on click; and the open decision-queue items that name the form by its
`F-` or as `object:<name>` (the modernize pipeline's direct rule). No date in the page,
so the same inputs give the same bytes; it will not overwrite a page it did not write.

What it does not do: draw reports; read fonts, colours or images. Tab pages and what a
combo or list box offers were added in A83. A section whose height the definition does not state is sized to its
controls and labelled so; a control past its section's declared height is drawn and
the section is labelled.

Found on the way: Access control type 119 is an ActiveX custom control, not a toggle
button (that is 122). `contracts/screen_behaviour.py` names 119 `TYPE_TOGGLE`, so the
ScreenCatalogue lists custom controls as toggles. The wireframe names each code itself;
the catalogue's constant was fixed separately (A77).

### A78 - Phase 6 restated five documents and its only reader was a presentation

**Decided 2026-10-07 by the maintainer, after A81 gave the errata register a page of its
own.** Phase 6 was a synthesis: system overview, entities, screens, rules, workflows, risks,
assumptions and a roadmap, opening with the errata. By the time a project reached it, each
of those already had a home: every phase allocates its own risks, unknowns and assumptions
in the identifier register, `$ak decisions` lists what is open in the order to settle it,
`$ak errata` renders the corrections, the catalogues carry the enumeration, and the roadmap
is the modernization pipeline's, which plans per screen. No script read Phase 6's content
(the modernize pre-flight read only its gate), and its one consumer was the PPTX. Both are
retired; the PPTX is to be replaced by an HTML wireframe design, which is not specified yet.

What changed:

- Waves `wave5_synthesis` and `gate6_publish_phase6`, the `synthesis` and
  `presentation_renderer` roles, and readiness for `phase6` are gone. QA depends on
  `gate5_publish_phase5`; wave ids are not renumbered. Conflicts that blocked the Phase 6
  gate (HIGH or CRITICAL, unresolved) now block independent QA.
- `phase6` is no longer requestable, owns no namespace, and has no evidence needs, required
  sections or diagrams. ID-04 (the synthesis consolidates rather than re-derives) is retired
  and keeps its id. Its readiness capabilities (`prior_phase_outputs_accepted`,
  `unresolved_risk_register`) are gone: no acquisition produced them, so `phase6` read
  BLOCKED on every project that had published its other phases.
- Templates `phase6-synthesis.md` and `presentation-storyboard.md`, and
  `references/presentation-guidance.md`, are deleted; the preflight no longer asks for a
  presentation runtime. "Six-phase" reads "five-phase" across the plugin and the
  repository's current docs.
- The modernize pre-flight checks `phase2`/`phase4`/`phase5` and ignores `phase6`.

What keeps working: a manifest with `phase6`, `presentation_pptx` or
`presentation_template` validates and the keys are ignored; a `phase-readiness.json` with
`phase6` validates; a run sitting on a retired wave moves to QA when that wave is advanced
(its status reads `RETIRED`, and nothing is written about Phase 6); a published Phase 6
document is named by the conformance gate and not checked.

Found on the way: `create_run` wrote `NOT_REQUESTED` into `phase_gates` and the run-state
schema did not list it, so `validate_run_handoffs` refused every run that had declined a
phase. The schema lists it now.

The HTML wireframe design that replaces the PPTX is A79.

### A81 - errata were cited in every phase and rendered in none

**Found 2026-10-07, preparing to retire Phase 6 as a document.** The errata contract put the
rendered register at the head of Phase 6, and A67 let phases 2 to 5 write entries as soon as
they found the error. So a project that had not reached Phase 6 cited `E-nn` throughout its
published phases, and the only place a reader could look one up was the JSON register. The
README sent them to a Phase 6 that did not exist. Retiring Phase 6 needs the register to have
a home first; this is that home.

Change: `$ak errata` (`scripts/build_errata.py`, `contracts/errata_render.py`) renders
`{APP}_Errata.md` beside the phase documents: a table of every entry ordered by severity, the
cause classes used and what each means, then one block per entry in id order with what was
said, what is true, the passages that carried it, the source that settled it, and the evidence
it supersedes. No date, so the same register gives the same bytes. It refuses to overwrite a
page it did not write, writes nothing when there is no register (an absent register and an
empty one mean different things), and exits 1 on an entry ER-03 says cannot be audited.
`validate_phase_conformance.py` gains `errata_rendered` (apparatus): the page must exist and
match what `$ak errata` would write now. The README template sends the reader to the page
first; Phase 6's errata section points at it instead of copying it; `errata-contract.yaml`,
`identifier-scheme.yaml` and `output-contract.yaml` name it.

Not done: the page is English whatever the phase documents' languages are, because the
register's text is written once. Nothing runs `$ak errata` for you; the gate only notices when
it was not run. Phase 6 itself is unchanged here.

### A77 - a control type code was guessed, so an ActiveX control was printed as a toggle

**Found 2026-10-07, reading a catalogue's interactive-controls table against the
definitions.** `contracts/screen_behaviour.py` named type 119 `TYPE_TOGGLE`. In Access's
`AcControlType`, 119 is `acCustomControl` (an ActiveX control) and the toggle button is
122. So `_interactive_controls` listed custom controls - in the bundle that showed it, a
calendar - with the type `toggle`, `option_choices` would have offered one as a group's
choice had it been parented to a group, and a real toggle (122) matched nothing and was
dropped from both the table and its count.

The defect class: a code table written from memory rather than from the enumeration it
mirrors. Nothing compared it to the source, and the output read plausibly.

Change: `TYPE_TOGGLE = 122`, a new `TYPE_CUSTOM = 119` listed in `TYPE_INTERACTIVE` as
`custom control (ActiveX)` - an operator interacts with it - and kept out of
`TYPE_CHOICE`, since it has no `OptionValue`. The constants carry the `AcControlType`
names. Tests pin both codes, the choice membership and the catalogue row.

Not yet known: whether any other code in the table is wrong. The rest were checked by hand
against `AcControlType` today, not by a test that reads the enumeration. A toggle or
check box inside an option group is listed both as its own row and in the group's
`Offers`, unlike an option button; that was already so for check boxes and is not
changed here.

### A76 - the templates asked for diagrams first and for rendered Mermaid, and nothing measured either

**Found 2026-10-05, reviewing `AminBlg/SimpleEnglish` for what it could give the phase
documents.** All six templates say "diagram a mechanism; tabulate a set; write prose only
for what neither can hold" and "Mermaid renders, or it is not evidence". The gate counted
one diagram per document and did not render any. The prose had no written rules at all.

Change: `references/technical-writing.md` (a diagram chooser, and prose rules adapted from
SimpleEnglish), a `readability` group in `validate_phase_conformance.py` that warns and
never fails, and `--render`, which renders every block with `mmdc` and fails on a broken one.

**Measured on EN documents only.** The reference set raises a few warnings: a section
with no diagram, a synthesis section with far more prose than diagrams, long sentences
and hedges. A live application's documents raise more, mostly long sentences. Every
diagram measured renders.

Not yet known: whether the thresholds (300 prose words per diagram, 10 sentences over 30
words) match what a developer finds hard. They are calibrated on two applications. The
group does not measure VI or JA, which inherit the EN structure.

### A75 - a person is asked in ten places, and the register knows none of it

**Found 2026-10-01, asking what a developer would have to decide on A06 and finding no list
to read it from.** The end goal is a modernization process that is about 95% automated, and
that only means something if the decisions that remain can be enumerated. They could not
be. One open item lived in a `Questions` table, again in an `Unknowns` table that mostly
asked it twice, in an `Assumptions` table naming what the pipeline proceeded on meanwhile,
and in a risk's Mitigation column - while the register beside them carried an id and a
title. Design: `docs/superpowers/specs/2026-10-01-decision-queue-design.md`, four slices.
This entry records slices 1 to 3 and what running them found.

**Measured on A06's phase 1 to 4 documents with a script that wrote nothing.**

- All 24 UK, 21 Q, 14 AS and 18 risk rows parse out of the markdown and every identifier in
  a table is in the register, so the fields can be moved into the register rather than
  re-derived.
- 39 open Q and UK entries. About 15 of the 20 open unknowns have a question asking the same
  thing (read from titles, not computed); a text-overlap check finds 4 of them at 0.30, so a
  link has to be declared when the item is allocated.
- 12 spellings of the owner across those 39 cells: the same department is `常温庫` (9),
  "Warehouse operations" (10) and `常温庫 / システム課` (3).
- All 14 assumptions carry an "If wrong", and all 18 risks a Mitigation, five of them waiting
  on an open Q or UK by name. The default and the recommended answer were already written;
  nothing linked them to the question.

**Three items nobody had looked for.** The first run of the new agreement check on A06's
published documents reported Q120 (E-11), Q106 and UK-S03 (E-10): each row says it is
answered or withdrawn, and the register lists all three as open. The 39 "open" entries were
36. They are listed under `close:` in the backfill proposal, waiting for the evidence id that
answers each.

**A wrong reading, corrected.** The design first said Q120's owner cell held an evidence id
because a `|` inside the question had shifted every column. The row has exactly four cells.
When it was marked answered its cells were rewritten in place: the Blocks column holds the
original question, the Owner column an evidence id, and the real Blocks and Owner are gone.
A row-width check exists anyway, because positional parsing is only safe for a row of the
header's width, but A06 does not show that defect and no A06 evidence is claimed for it.

**Landed (slice 1).**

- `register.needs` in `identifier-scheme.yaml`, rules ID-07 to ID-10, `schemas/decision-needs.schema.json`
  and `contracts/decision_queue.py`, held together by a test that fails if any of the three
  states the contract differently (A74).
- `input/decisions/parties.yaml`: one canonical name per party, spellings under `aliases`.
  The decider needs no entry.
- Two apparatus checks. `decision_fields_present` holds the register to the contract;
  `decision_tables_agree` holds a phase's own Questions and Unknowns tables to the register on
  party, blocks, default and whether the item is closed. Columns are read by position, so the
  Vietnamese table is the same table as the English one.
- Templates 1 to 5 carry `Party`, `Default` and `Asked as`, and say how to close a row without
  rewriting it.
- `$ak backfill-needs`: proposes from the documents, marks everything it could not read
  `UNDECIDED`, and `--apply` refuses a proposal that still has one. All or nothing, in the
  register's own format, with the previous file kept under `.ak/backups/`.

**Landed (slice 2).** `$ak decisions` turns the register into the list a person works from.

- `{APP}_QuestionList.md` for the person, `{APP}_DecisionQueue.json` for agents, written beside
  the registers. One agenda per party, the decider's last. Dependencies first; among the free
  items, blocking before proceeding on a default, then what unblocks others, then the severity of
  the risks they name, then how many things they name. No date in either output, so the same
  register gives the same bytes.
- The first run on A06 ranked by how many things an item blocked, and the item that blocked six
  workflows came first because that is how its author had written the block list. Severity now
  comes before the count.
- Status is read from the customer's Q&A register fresh each run, not from the record `$ak
  interviews` stored, which held five rows when the CSV beside it held six. A new optional
  `needs.qa` links an item to the Q&A page it was posted as; the item is then `with_customer`
  while the page is open, `answered_unrecorded` when the page holds a dated answer the register
  does not know, and `answer_missing` when the register says answered and the page holds none (A47).
  `--link Q5=5` records the link, with the previous register kept under `.ak/backups/`.
- The machine's work is counted: of A06's eleven closed Q and UK entries, three were closed by a
  person, six by the bundle answering on its own, one by a decision, one superseded. Q&A 5 and 8
  are open with the customer and in no item, so the list cannot say what they block; it names
  them instead of staying quiet.
- `--party NAME` prints one agenda to paste, which is the customer-facing sheet of the design's
  fourth decision: rendered, posted by a person. It will not overwrite a QuestionList.md it did
  not write (A05's was written by hand and numbered its own questions, which is how A12 happened).
- `decision_register.py` holds what `$ak backfill-needs` and this share: finding the register, the
  evidence and the phase documents, and writing the register back in its own format.

**Landed (slice 3).** Risks join the queue, standing policy settles them by class, and the
decider answers what is left in one batch at the terminal.

- ID-11: every open risk carries a `needs` block of kind DISPOSITION, owned by the decider,
  with a `class` (technical, data, retired, behaviour). It proceeds on `mitigation`, the risk's
  own Mitigation, and `depends_on` the open questions that Mitigation names. A risk on its own
  Mitigation may block nothing else: A06's 25 risk rows name no object between them, and asking
  a reviewer to invent one per risk would fill `blocks` with guesses. A row that says "none
  proposed" has no default, and has to name what it blocks.
- `input/decisions/policy.yaml`: one rule per class, `fix` | `preserve` | `drop` | `defer` |
  `ask`. A rule settles nothing until it names `decided_by` and `decided_on`, as every
  target-intent record does; a file with any problem settles nothing at all. A settled risk
  leaves every agenda and is listed under "Settled by standing policy" with the rule, so a
  policy never makes a decision disappear. `counts` gains `settled_by_policy` and
  `settled_once_policy_decided`.
- `$ak backfill-needs` proposes each open risk as a disposition with its `class` UNDECIDED, and
  drafts `policy.yaml` from the design's four rules, every one proposed. What a Mitigation
  waits on follows supersession: A06's RA-02 names Q108 (superseded by Q103) and UK-S04
  (answered), so it waits on Q103 and nothing else, and the comment says why.
- `$ak decisions --decide --by NAME`: the decider's open dispositions, numbered, each with its
  Mitigation; `ok` accepts every default, `3=preserve` overrides one, `RW-04=drop` reaches an
  item by id that policy settled or that waits behind another. An item with no default is
  passed over by `ok`. Each answer is a row of `input/target-intent/{APP}_Decisions_<date>.md`
  (Decided by, Decided on, Source) and one TARGET_INTENT evidence item citing that row, with
  the file's SHA-256, numbered on from the class's last serial (A06's next is TARGET-003); the
  item is then closed against it. Nothing is written unless every answer parses and every new
  item validates against the evidence schema; both registers are backed up first.

**Measured on a scratch copy of A06** (the live workspace was not written). The classes below
are a provisional reading made for the rehearsal, not a reviewed one.

- 25 risks proposed, 5 of them waiting on an open question (RA-02 on Q103, RA-03 on Q107,
  RA-07 on Q112, RW-02 on Q119, RW-06 on Q110). The register goes from 22 open items to 47.
- With `policy.yaml` as drafted, nothing is settled and 14 would be once P-1 to P-3 are decided:
  10 technical, 3 data, 1 retired. The 11 behaviour risks are asked, with their Mitigation as the
  default, which is the maintainer's first decision.
- One line of answers in the rehearsal (`ok 2=preserve RA-07=fix`) closed 21 dispositions and
  wrote 21 evidence items that validate; UK-D05, which has no default, was passed over. The batch now says, before it asks, how many of the listed items a proposed policy
  would settle, because answering them one by one first makes the policy moot.

**Found by running it.** The cleaner that strips "Raised by E-11" from a question also stripped
"E-05: confirmed - do not carry it forward" from RA-10's Mitigation, which is the half that says
what to do; a Mitigation now keeps it. Re-running the backfill on A06 after slice 1 proposed 14
unknowns again, each already asked by a question's `gap`; it no longer does. A mutation check
(break one rule, see a test fail) first passed for the wrong reason: a slice 1 test was already
failing on a changed message, so every mutation was "caught" by it. Re-run against a green
baseline, one rule survived - nothing tested that a malformed evidence item is refused before
anything is written - and has a test now.

**Errata slice (2026-10-05).** An answer to a question that had a default either held the
assumption it proceeded on or broke it, and the register recorded the answer and left the
assumption standing: A06's E-01 and E-02 were corrected from three documents by a person, with
no list of what to refresh. The maintainer chose to put "If wrong" in the register (a field of
the `AS-` entry, `if_wrong`, not of a `needs` block: an assumption is not a queue item) rather
than read it from the Assumptions table by position, because a column read by position breaks
silently when the table changes and the sentence is the only place the refresh set lived.
Two rules, both held by `decision_fields_present`:

- ID-12: every open `AS-` carries `if_wrong`. `$ak backfill-needs` copies it from the table of the
  phase that allocated the assumption (a new `if_wrong:` section of the proposal; a missing row is
  `UNDECIDED`, never invented; a person's own `if_wrong` is never overwritten).
- ID-13: once every item that proceeded on an assumption is closed and one was answered, the
  assumption is `resolved_by` (confirmed) or `superseded_by` an `E-` entry (contradicted), and that
  entry's `affected` names every identifier in `if_wrong`. An item closed only by `superseded_by`
  was a duplicate and settles nothing. `$ak decisions` prints the sentence and the refresh set under
  each item that proceeds on the assumption.

What it does not do: write the errata entry. That stays with the phase that found the error (A67),
because `corrected` and `cause` are a judgement. The check refuses a correction that leaves out
something the assumption said would stop holding; it cannot tell that the correction is right.
Section numbers in `if_wrong` are not identifiers and are not checked, and that is most of what A06
wrote: of its 14 assumptions, 14 copied cleanly into `if_wrong` and only 4 (AS-02, AS-22, AS-32, AS-33)
name an identifier, so ten have an empty refresh set today and the correction check passes them
vacuously. The templates now ask a phase to name the identifiers an assumption feeds; the existing 10 are
the maintainer's to rewrite, and none is the default of a closed item, so nothing is flagged. Rehearsed
on a scratch copy of A06 (the live register is untouched): the proposal gave all 14, `--apply` wrote
them, and `$ak decisions` printed the sentence under the 5 items that proceed on an assumption. Tests: `test_decision_errata.py`,
each rule broken once against a green baseline.

**Slice 4a, the A58 pre-check (2026-10-05).** Slice 4 is three branches, because removing Stage 1
touches nineteen files and the gates defined against it, and the consumers have to exist before it can
go: 4a the pre-check, 4b modernize reads the queue, 4c Stage 1 removed. 4a: `$ak decisions` flags an
open FACT item whose quoted names the kit already holds an answer for - a control the ScreenCatalogue's
`Offers` column enumerates, or a table or column `meanings.yaml` explains - as `Check before asking`,
with the source, in the list and as `precheck` in the queue (`contracts/decision_precheck.py`). It never
withdraws anything. Measured on A06's 47 open items: the first version flagged 1 and it was wrong, a
question about whether two screens are reachable matched an object whose short name sat inside a longer
quoted one; an object is now flagged only when the question also asks about choices, and only when the
question's name sits inside the object's. After that A06 flags nothing, which is the truth: Q109, the
case that motivated it, was withdrawn by hand before this existed, so the matcher is held by a fixture
of its shape, not by a live hit. Limits: a question that quotes no name in backticks is not checked, the
choice words are a short list in English, Vietnamese and Japanese, a declared twin of another open item is
not checked, and an interview answer is not a source yet.

**Slice 4b, modernize reads the queue (2026-10-05).** `modernize/scripts/screen_decisions.py` (stdlib
only, reports and writes nothing) lists what is undecided about one screen from `DecisionQueue.json`.
An item names a screen directly (its `blocks` lists the screen's `F-`, found as the identifier the queue
titles with the screen's name, or `object:<name>`) or through a workflow that `TraceabilityMatrix.csv`
passes through the screen. Both are exact matches: `LEGACY_EVIDENCE.md` 6.3 rules out a script deciding
two strings mean one screen. Exit 1 when a BLOCKING item names the screen directly, which pre-flight
step 8 treats like a blocker row; a BLOCKING item reaching it only through a workflow is listed and does
not stop. The exit rule is my reading of "blocks only what it names" (design 4.3), not a measured one.
The doc changes are pre-flight step 8, gap-matrix rows that cite the item id, `Known_Issues` rows that
point at the id instead of copying it, Stage 6 naming the defaults the screen shipped on, and
`LEGACY_EVIDENCE.md` 6.1 listing the queue. Nothing in them is enforced by `validate_docs.py`.

Run on a scratch copy of A06 for `受注データ取込画面`: it resolves to F-002 and WF-001, stops on Q5 (blocks
F-002, no default, open with the customer), lists UK-W04 as blocking through WF-001, shows 3 items
proceeding on defaults with their `if_wrong`, and reports 17 open items elsewhere and 25 that name
nothing. **A06's pre-flight would therefore stop on its main screen today**, on a question the customer
has not answered yet; whether that is wanted is the maintainer's call, and `--screen-id` / the exit rule
are the two places to change it.

The gap this leaves for 4c: the 25 risks block nothing (slice 3 chose that over inventing a `blocks` per
risk), so no screen is shown its dispositions and Stage 1's "Legacy versus new system" has no
replacement yet. Linking a risk to a screen needs a source that is not a guess: the Where cell of its
row, or a `blocks` the decider sets.

**Slice 4c, Stage 1 is computed (2026-10-05).** The maintainer chose to link a rule or risk to a screen
by the evidence it shares with the screen's traceability rows, and to change the kit only. Stage 1 was a
business-flow document an agent wrote per screen, and gate G1 measured that copy; everything in it
already exists in the extraction. `modernize/scripts/screen_scope.py` computes the scope instead: the
workflows and steps from `TraceabilityMatrix.csv`, the evidence they cite, the `BR-` rules and open
risks that cite any of that evidence (each with its disposition from the queue, and how many screens it
reaches), and the decisions that name the screen. G1 is computed (the screen has rows, every evidence
item they cite is in `Evidence.json`), and G2 is computed with `--plan`: every rule in scope is cited in
the plan's Legacy-To-New Mapping section, every open decision that names the screen in its Gap Matrix.
The old G1 judgement, whether the applicable evidence objects were opened, is now the evidence
sub-check of G2, read off the plan's evidence section. `Business_flows_README.md` is deleted, stage
numbers are kept (a renumber would touch every reference and every copy a project holds), `doc_mode`
governs Stage 2 only, and 30 files changed (29 edited, one deleted). A project that already has `Business_flows/`
keeps the files as history and nothing reads them; A06's copy of the docs is untouched until it is
bootstrapped again.

Measured on a scratch copy of A06, all 14 screens of its matrix: the import screen gets 8 of 17 rules and
7 risks, and nine other screens get 1 rule and 6 risks. **That is the coarseness**: six risks and one
rule reach 7 to 8 of 13 screens through one shared screenshot set, so a screen that only has UI evidence
is shown them all. The scope is a superset by design (a rule missing from it costs a defect nobody
planned for; one too many costs a plan row saying it does not apply), the report prints how many screens
each item reaches so a cross-cutting one is visible, and a person can read "reaches 7 of 13" as "not this
screen in particular". A tighter link needs a `screens` field on a rule or risk, which the maintainer did
not choose; this is where to look first if the scope proves too noisy to plan from.

Consequences to know. A project on manual export (`AK_RUN_DIR` is `n/a`) has no register or matrix to
compute from, so pre-flight stops for it; it used to be able to write a business flow from raw exports.
The 25 risks are now reachable from a screen, which closes the 4b gap, but only for screens the matrix
traces. Nothing in `validate_docs.py` checks the mapping or gap-matrix rows; `screen_scope.py --plan` does.

**Not done, and where the checks are weaker than they look.**

- A06's 25 classes are not decided, and neither is any rule of its `policy.yaml`. Both are the
  decider's; the live register has not been written.
- Contradiction to errata (design 4.4) is built in its own slice (below, "Errata slice"), after
  the maintainer chose on 2026-10-05 to move "If wrong" into the register rather than read it
  from a 3-column table by position.
- A policy settles a risk by derivation: the register keeps it open, and the queue says
  `settled_by` and `disposition`. A consumer that reads the register alone sees it open.
- A `defer` closes the item like any other decision. Whether a deferred disposition should
  reopen at a later phase is not decided.
- Slice 4: the A58 pre-check, the modernize consumers (a DISPOSITION becoming a gap-matrix row),
  and the removal of Stage 1.
- The list's text comes from the phase document's row, so it is as good as the row: a question the
  phase wrote as a fragment is printed as one. Labels are English whatever `--language` says; that
  flag chooses which document the question text is read from, and a customer-facing sheet in
  Japanese needs a translation this kit does not produce.
- `$ak decisions` is run by hand after a phase gate. Nothing runs it for you.
- A document published before the contract keeps prose in its Blocks and Default cells. The
  agreement check counts those cells and reports the count in its result; it does not fail
  them, so a pre-contract document reads as PASS with a number beside it.
- The checks prove that a `blocks` identifier exists and that the document and the register
  agree. They cannot prove that it is the *right* identifier, or that `party` is the right
  department. That is a reading, and the backfill is where a person makes it.
- Nothing yet generates the document tables from the register. Both are written, and a check
  keeps them honest, which is the direction A12 warned about: a register derived from its own
  subject checks nothing.

### A74 - a measurement of the live data had no evidence class to sit in

**Found 2026-09-15, answering two open questions on an A06 screen by querying the database
instead of asking an operator.** The measurement was a row count and a distribution: which
codes a two-row lookup master holds, how a foreign column's values are actually spread, and
whether any row points at a code the master does not have. It answered both questions, and
then fitted nowhere.

`SAMPLE_DATA` is the closest name and the wrong class: it means *a real file the application
reads, as the producer actually wrote it* - an inbound feed, not the database the application
owns. `SCHEMA` is the definition rather than the contents. `ENVIRONMENT` is the machine, the
share and the paths. Filed as `SAMPLE_DATA` the item was refused by
`evidence_class_supports_claim`, correctly: `SAMPLE_DATA` supports `FORMAT` only, and the
statement was not about format.

**Closed.** `DATA_STATE` added, for the same reason `ENVIRONMENT` was added before it - a
finding with no class to sit in. It `supports: [STRUCTURE]` and `corroborates: [BEHAVIOUR,
USAGE]`, which is the distinction it exists to keep: **that no row uses a code is a fact;
that nobody ever wanted to is a reading**, and EC-01 still reserves that for a DOCUMENT or an
INTERVIEW. A class that supported USAGE would have erased the difference, and the first item
written for this one claimed exactly that and was refused.

It carries ENVIRONMENT's two cautions - it goes stale, and it describes one deployment - plus
its own: a row count is true of the moment it was taken.

**And a second gap the first one exposed.** `specifications/evidence-classes.yaml` defines a
class; `schemas/evidence.schema.json` decides whether a register carrying it validates at
all. They were joined by nothing, so adding the class to the yaml alone left the schema
rejecting the very item it was created for - and the error names the enum rather than the
class, so it reads as a typo rather than as drift. `tests/test_evidence_class_registry.py`
now holds them together in both directions, and fails against the yaml-only state.

### A73 - an empty collection wrote no file, so "none" and "not collected" looked identical

**Found 2026-09-15, running the A72 extractor against A06's real data file.** `A72` was
supposed to close two A06 questions at once. It closed one: `保管場所コード` came back with
`default_value: "0"`, which settles whether the `0` on the legacy new-record row is a stored
default or a rendering artefact. The other produced no file at all.

`Write-Extraction` serialised its two schema files by piping:

```powershell
$relations | ConvertTo-Json -Depth 12 | Set-Content ... 'schema/relations.json'
```

Piping an **empty** collection sends `ConvertTo-Json` nothing, so it emits nothing and
`Set-Content` writes nothing. Measured in PowerShell 5.1 on this host:

```
[System.Collections.ArrayList]::new() | ConvertTo-Json                ->  (no output)
ConvertTo-Json -InputObject @([System.Collections.ArrayList]::new())  ->  []
```

So `schema/relations.json` was **absent from every database that declares no
relationships** - and absent is exactly what an older extractor that never wrote the file
leaves behind. Two different facts, one observable state.

**It cost a decision on a live screen.** A06's bundle has no `relations.json`, which was read
here as "this export predates the feature", so whether Jet declared referential integrity
between `商品情報.保管場所` and `保管場所マスタ` was recorded as unknowable (A06
Known_Issues #5), and `保管場所登録画面` could not say whether refusing to delete a
referenced row restored legacy behaviour or invented it. The fixed extractor answered it in
one line - `[]` - so the refusal is a new guard, and the business flow's claim that a legacy
delete silently stranded products is confirmed rather than assumed.

**The single-item case is the worse half, and has been missed only by luck.** A pipe unrolls
a one-element collection into a scalar, so a database with exactly one table would write
`{...}` where every consumer expects `[{...}]`. Every one of them does `json.load` then
iterates.

**Closed.** Both writes use `ConvertTo-Json -InputObject @(...)`, which forces array shape in
both directions. `tests/test_extraction_json_shape.py` holds it: two of its three tests fail
against the previous script. The check for a reintroduced pipe is scoped to the two
collection variables on purpose - `$componentIndex` and `$result` are a single `[ordered]@{}`
each, and piping one object is correct.

**Corrects A72.** That entry said the current extractor "writes `schema/relations.json`
unconditionally", and used the file's absence from A06's bundle as evidence that the export
predates release 2.12. The first half was false and the second therefore unsupported. A06's
export may or may not be old; nothing in this repository shows it either way, and the
question stopped mattering once the re-extraction produced the file.

### A72 - the extractor did not read the properties its own taxonomy calls a hiding place

**Found 2026-09-15, writing Stage 1 for A06's `保管場所登録画面`.** The screen has two
columns, one button, and four lines of VBA that close the form. Every business rule about
it has to come from the table definition, and the table definition in the bundle carries
`name`, `type`, `size` and `required` - nothing else.

`modernize/docs/LEGACY_EVIDENCE.md` §2 lists table definitions as a place business rules
live and names the properties by hand: `Required`, `AllowZeroLength`, `DefaultValue`,
`ValidationRule`, `ValidationText`. It even states why they are missed - *validation rules
are properties, invisible unless explicitly dumped* - and §3 tells an operator doing a
manual export to dump them. So the package documented a manual path that produces
**stronger** evidence than its own extractor, for the one object class where a screen with
no code has nowhere else to look.

It was not hidden. `specifications/dao-field-types.yaml` listed both under
`not_extracted` with an honest reason, which is why this survived: a named gap reads as a
decision, and nobody re-asked whether it was still the right one. EC-06 makes naming the
gap mandatory; it does not make the gap correct.

**Closed.** `extract_access.ps1` now reads `DefaultValue`, `ValidationRule`,
`ValidationText`, `AllowZeroLength` and `Attributes`, each inside its own `try/catch` -
a linked table refuses some of them depending on what the link supports, and one refusal
must not cost the other four or the field row. Unset and empty stay distinct: Access
writes `""` for a text field defaulting to the empty string, and a catalogue that
collapses the two cannot say which it saw. `dao-field-types.yaml` moves the three closed
entries out of `not_extracted` into `collected_field_properties`, each with what it
carries; `Precision`/`Scale` and the foreign-key note stay, the latter because it was
never a collection gap.

`tests/test_field_properties.py` holds the taxonomy and the extractor together: adding a
property to the table-definitions row of `LEGACY_EVIDENCE.md` fails until the extractor
reads it. Five of its six tests fail against the previous script.

**Proven on a live host, 2026-09-15.** Re-run against A06's real data file through the
managed adapter: `保管場所コード` comes back `default_value: "0"`, `名称` comes back
`allow_zero_length: false`, and neither field carries a validation rule. So the `0` on
the legacy blank row **is** a stored default, and an empty string was already illegal in
the name column while NULL was not - both of which Stage 1 had to leave open.

**One claim in the paragraph this replaces was wrong**: that the extractor writes
`schema/relations.json` unconditionally, and that its absence from A06's bundle therefore
dated the export. It did not write it for a database with no relationships at all - see
A73, which this run found.

### A71 - a citation qualified by another subsystem read as a broken one

**Found 2026-09-14, first `validate-docs` run on the A06 project.** Five
`dangling-issue-ref` findings, and none was a defect in A06.

Three came from walking into `.claude`, which on a real project holds `ak-runtime`, a
symlink to this plugin - so the scan read this checker's *own test fixtures* and reported
their issue numbers as A06's broken references. `.claude` is now skipped.

The other two were real code with real provenance. A06's backend inherits `auth_client`
and `format_bulk_validation_errors` from A01, and the comments explaining why they exist
cite A01's rows - both **resolved** there on 2026-07-30. The check assumed every
`Known_Issues.md #N` in the source tree belonged to this project, so the only way to
silence it was to delete the origin from the comment, which is the opposite of what a
comment explaining inherited code is for.

A citation qualified by a subsystem code - `A01 Known_Issues.md #41` - is now read as that
subsystem's row and skipped. An unqualified one with no row is still a finding, which is
the defect the check was written for and is covered by its own test.

---

### A70 - bootstrap did not copy the manuals its own document map promises

**Found 2026-09-14, bootstrapping A06.** `PROJECT_CONFIG.md` section 11 states the
document map uses fixed names *because the pipeline documents reference each other
directly*, and `MASTER_WORKFLOW.md` cites its siblings by bare filename twelve times. The
bootstrap skill's copy table listed none of them.

So a freshly bootstrapped project's own `README.md` document map, and the `CLAUDE.md`
pointer the same skill writes, both named `MASTER_WORKFLOW.md` - and it was not there.
A06 got exactly that, and it was written by this session two hours earlier.

**Confirmed against two working projects rather than reasoned about.** A01 and A05 both
carry the manuals under their docs directory; A05 carries the same nine. A05's copies are
also **substituted** - zero `{{...}}` left except the literal `{{PLACEHOLDER}}` example the
checker ignores - which settles that a copied manual is meant to be resolved, not left
holding template keys.

The skill now copies all nine, and says to copy them unsubstituted, because at bootstrap
time only five `PROJECT_CONFIG.md` rows are filled and substituting then would bake the
rest in as literals.

**Still open: nothing substitutes them.** `validate_docs.py` reports every unresolved
placeholder in an instance document and, by design, never edits. No script resolves them
once the config is filled, so A01 and A05 were resolved by hand or by an agent, and A06's
was too - 54 keys across eleven documents in this session. That is the part worth
automating next; the reporting half already exists and is what found this.

---

### A69 - a rule the frontend document states and no project could follow

**Found 2026-09-14 by `validate-docs`, one `missing-config-key`.** `FRONTEND_CODING.md`
section 15.2 tells the agent to run every frontend command through `{{PACKAGE_MANAGER}}`,
with the reason attached - two managers in one repository produce two lock files and a
dependency tree that differs on one machine and nowhere else. `templates/PROJECT_CONFIG.md`
declared no such row, so every project bootstrapped from it inherited a rule with nothing
behind the key.

A05 had already hand-added the row to its own config. A project working around a template
gap is the clearest evidence the gap is real, and it was invisible here because the check
that finds it only ever ran against a project, never against the plugin's own template and
docs - which ship together and can be checked together. That test now exists, and fails
without the row.

---


### A68 - `clean` could offer the newest session for deletion

**Found 2026-09-14 by CI, on a pull request that changed none of this.** Windows failed
and Linux passed on `test_with_nothing_cited_the_newest_session_is_kept`: the survey
offered `acquire-02` and kept `acquire-01`, the opposite of the rule it was asserting.

**Not a flaky test - a tie with an arbitrary winner.** When nothing cites any session the
survey keeps the newest, `max(loose, key=lambda p: p.stat().st_mtime)`. Windows' clock
granularity is about 16ms, so two session directories written by the same command carry
the *same* mtime, and `max` then returns whichever the directory listing yielded first.
That can be the older one, and `clean` would offer the newest session for deletion while
keeping an older one - the wrong answer for a command whose promise is that it deletes
nothing that is live. The test had been passing on a timing accident since A61.

**Fixed** by breaking the tie on the name: `(st_mtime, p.name)`. Both session naming
schemes this kit writes - `acquire-NN` and the run id `YYYY-MM-DD-hash` - sort with the
later session last. The test now sets both times with `os.utime` instead of touching one,
so it exercises the mtime rule on every platform rather than on whichever clock runs it,
and a second test covers the tie directly. Verified the tie test fails without the code
change and passes with it.

**Worth noting for the next newest-wins rule.** This file already had a second one, for
packages, and it compares **names** (`package.name > newest[artifact].name`). Two readers
of "newest" in one file that could disagree is the A33 shape; they now agree on ties.

---

### A67 - errata could not be written by the phase that found the error

**Found 2026-09-14, asked whether modernization can run before phases 5 and 6.** It can -
the modernize pipeline reads Phase 2's content and treats phase 4 and phase 6 as gate
signals only, and `NOT_REQUESTED` satisfies them. Which makes the real question *what
happens when modernization finds a published claim wrong*, and that is where the kit had a
hole.

`errata-contract.yaml` is explicit that a published claim is never silently edited, and
ER-06 already allows an entry to correct a claim in any phase. But `E-` was
`owned_by: [phase6]`, and the errata checks ran inside `if phase == 6`. So a correction
found in Phase 3 had no identifier it was allowed to allocate, no register the checker
would look at, and nothing that noticed the register was missing.

**A06 shows both halves of the failure.** Phase 3 corrected two published Phase 1 risks -
the actor behind the `99` placeholders, and what destroys `準備数` - and wrote
`**corrected**` in its carried-forward table. No register existed. And step 1 of the
procedure was never done at all: **Phase 1 still said the wrong thing**, in both
languages. Its RD-05 still read *destroyed by re-running the import* with the mitigation
*make the import idempotent*, which Phase 3 had shown fixes nothing because the import
already is. Anyone reading Phase 1 to plan a migration read that.

Two more corrections had been made silently while fixing A64 and A65 - the outbound file
count, and *every path is a variable* - with no entry either.

**Fixed.**

`E-` is now owned by phases 2 to 6 with `rendered_by: phase6`; Phase 1 is excluded because
nothing is published before it. `errata_resolve` runs for any phase that cites an `E-`,
and Phase 6 alone still has to have a register at all. `E-` is excluded from
`identifiers_resolve`, because it has its own register and requiring both means
registering every correction twice to satisfy two checkers.

New check `corrections_registered`, and new rule ER-07 for it to enforce: a phase that
announces it corrected an earlier claim cites at least one `E-`. The phrases are in
`language-support.yaml` per language and deliberately narrow - A06 announced it as
`**corrected**` and `**đã sửa**`, and a looser pattern would fire on any sentence about a
correction. The check found exactly the two documents that made the corrections and stayed
silent on the other six.

A06 now carries `A06_Errata.json` with E-01 to E-04, each marked in the document that
carried the wrong claim, and the two evidence items whose statements are now wrong carry a
note pointing at the entry rather than being rewritten (ER-04).

**The cause classes are the finding.** Three of the four are `EVIDENCE_MISREAD` - a source
that was in the bundle and was not read: the `Const` declarations twelve lines above the
call, the recovery memo that says the opposite of what was published about `準備数`, and
the third export verb. That is one pattern, not three incidents, and it is the pattern to
watch for during modernization.

---

### A66 - an export row whose subject column is empty

**Noticed 2026-09-14, reading A06's boundary table after A65.** One row prints an empty
first cell:

    | `` | 2003_A34936EA | outbound code | `共通関数` OutputTo ParaOutType -> `ParaTBName` | `XLS` | ...

`OutputTo` takes its destination as an *optional* argument, which A64 handled correctly -
the call is still an export and still belongs in the table. But the first column's subject
is the file, and an empty pair of backticks there reads like an extraction that failed,
which is the one thing it is not.

**What the empty argument means is a separate claim and is not yet evidenced.** Access is
documented to prompt the operator for a destination when `OutputFile` is omitted; if that
holds, the cell should say so, because "the operator chooses where this goes" is a finding
about the boundary rather than a gap in the scan. That needs confirming against the
runtime before any document says it - CODE shows the argument is absent, not what Access
then does.

Pre-dates A65: the same row was empty before the resolver, for the same reason.

---

### A63 - a gate whose only remedy could not be carried out

**Observed 2026-09-14, checking what Phase 4 needed before starting it.** Readiness read
`missing:any:trigger_effect_output_trace`, and beside it the kit printed the way to fix
that: *place sample inputs in `sources/samples/` and outputs it produces in
`sources/reports-out/`*. A06 had done exactly that - one `SAMPLE_DATA`, fourteen
`OUTPUT_SAMPLE`, both in the directories `evidence_classes` maps - and Phase 4 stayed
BLOCKED.

**Nothing in the package could produce the capability.** Listing every capability any
code path emits gives eleven, and this is not among them: no adapter names it,
`_declaration_capabilities` yields only `backend_authority_declared`, and the manifest has
no field for it. So the instruction was unreachable, and an operator following it would
supply evidence, see no change, and have nothing to try next. A26's shape once more - a
gate answering a question it set itself - except that here the published remedy was the
wrong one rather than the question.

**The operator chose the strict reading.** The capability is named *which action writes
which table and produces which output*, and samples answer the last third only: they are
outputs, with nothing saying which action produced one. The other two thirds are the
traceability matrix, which this kit already requires as a control output and already
schemas. So `evidence_classes.trace_capability()` asks for both - at least one
`SAMPLE_DATA` and one `OUTPUT_SAMPLE`, and at least one matrix row naming both a
`data_target` and an `output`.

**Reading the CSV rather than a phase document's prose** is deliberate: a heading differs
per language and this has to hold for EN, VI and JA alike.

**And the gate must not become circular.** `workflow_id` and `step` are Phase 4's to
assign, so requiring them would block Phase 4 on a matrix only Phase 4 can complete. Only
`data_target` and `output` are read; Phase 3 seeds the rows it can fill and Phase 4
finishes them. The docstring says so, because the next reader's instinct will be to
require the whole schema.

**A test was protecting the unreachable remedy.** `test_requirements_separates_what_is_
present_from_what_is_missing` asserted the supply routes were exactly `{files, runtime}` -
the two that could never work. Updated, with the reason written beside it.

Derived in `phase_evidence.phase_report`, not at acquisition: that is the only layer
seeing both the bundle and the published outputs, and at acquisition time no phase has
run, so nothing has yet said which action writes what. The acquisition-time
`phase-readiness.json` still reports BLOCKED and that stays correct.

**A06 is now READY for Phase 4**, on an 18-row matrix built from the export - handler
names read out of the definitions, record sources from the screen catalogue, and every
named output checked to exist in `input/report-samples/`. Twelve rows carry both columns;
six write a table and produce no artifact, and those are left with an empty `output`
rather than given an invented one.

---

### A65 - a path called unresolvable, declared as a constant in the same file

**Found 2026-09-14, running `$ak samples` after the A64 fix.** The checker reports:

    NO LITERAL FILE  受注データ取込画面 -> tableName: TransferText acImportDelim uses
                     `SMS受注データパス & Format(Me.受注日, "yyyymmdd") & ".csv"` for the
                     file path, so no sample can be matched by name
    UNCLAIMED        20260820.csv: no link and no import call in this bundle names this file

Both statements are wrong in the same way. Twelve lines above that call, in the same
definition:

    Const SMS受注データパス = "\\server6\user\物流部\"

So the path is `\\server6\user\物流部\yyyymmdd.csv`, the sample is named `20260820.csv`,
and the two match. Phase 3 established exactly this by hand, and `feed_samples.py` contains
no occurrence of the word `Const`.

Four more rows say `NO LITERAL FILE` for the same reason - `酒受注データパス`,
`幸松受注データパス`, `酒商品マスタパス` and `元商品マスタパス` are all constants with literal
values. Five of the checker's eleven findings are answerable from the file they are
reported against.

**This is the same shape as A56 and A64 one level down.** A56: a name the code assigns from
a literal a few lines above the call, published as a caption. A64: a verb the scan did not
know. Here: a value the scan does not resolve, so a boundary the code fully declares is
reported as undeclared - and the operator is asked for a sample that is already supplied
and already matches.

**Fixed the same day.** `_constants()` reads `Const NAME = "literal"` from a definition and
`_resolve_path()` substitutes them into a `&` chain, wired into both the transfer scan and
the `OutputTo` scan - one verb resolving and the other not is the drift A33 is about.

Measured on A06: **five file names resolved** that had been reported as "no file named"
(`幸松受注.CSV`, `２１商品.CSV`, `２１受注.CSV`, `Ｓ仕商品.txt`, `受注データ.CSV`), and three
findings moved from `NO LITERAL FILE` to `NO SAMPLE` - from "nothing can be checked" to
"this specification declares 26 columns and no sample exists to check it", which is a
finding an operator can act on.

**Two guards, and both earned their place on this application.**

A name assigned more than once resolves to nothing. `受注調整データ出力画面` assigns
`ObjectName` two different literals for two different calls, at lines 215 and 236 - so
picking one would be right for one call and wrong for the other. The guard refuses it, and
that refusal is the correct answer rather than a limitation.

A commented declaration is not a declaration. A06 declares every path twice, a live block
and a commented test block beneath it; if the commented one counted, every path would
resolve to `C:` and the entire boundary would move onto the local disk.

**A chain still holding a call does not become a literal path.** `Format(Me.受注日,
"yyyymmdd")` is known at run time and not before, so the expression is reported with its
constants substituted - `"\\server6\user\物流部\" & Format(...) & ".csv"` rather than
`SMS受注データパス & Format(...)` - and the file is still not matched by name. The sample
`20260820.csv` therefore stays `UNCLAIMED`, correctly: Phase 1 matched it by comparing 14
field names against the specification, not by its name, and the checker's message now says
so.

**Two published statements corrected with it.** Phase 1 section 6.1 read *every path is a
variable*, which is no longer true of any of them; and the `UNCLAIMED` text said *a call
that builds its path from variables names no file at all*, which stopped being accurate the
moment the variables resolved.

---

### A64 - the boundary scan knows two export verbs and Access has three

**Found while building A06's traceability matrix.** `DoCmd.OutputTo` writes a file and
`contracts/feed_samples.py` does not look for it - `_DIRECTIONS` covers `acImport`,
`acExport` and `acLink` on `TransferText`/`TransferSpreadsheet` only.

Three sites in A06, two of them live:

    電算データ作成画面:300   DoCmd.OutputTo acOutputQuery, "電算用データ", acFormatXLS, "C:\" & FileName
    共通関数:488            DoCmd.OutputTo ParaOutType, ParaTBName, acFormatXLS
    メイン画面:1069          commented out, to "C:\物流支援棚卸.xls"

Neither live site appears in `A06_LogicCatalogue.md` -> *Files crossing the boundary
(37)*, so that figure is a lower bound and Phase 1 section 6's outbound count is short by
at least one Excel file. `共通関数` is worse than a missing row: every argument is a
variable, so it is a generic export helper whose targets are not knowable from the code -
the same shape as the run-time object names in A06's screens.

**Fixed the same day.** `_output_to_feeds()` scans the third verb, and three things about
`OutputTo` had to be respected rather than copied from the transfer path:

  It is **always outbound**. There is no direction argument to read, so the transfer
  path's "read argument 0 or drop the call" would have dropped every one.

  Its first argument is an object **type** (`acOutputQuery`), not a name. The name is
  argument 1.

  Its file argument is **optional**. `DoCmd.OutputTo ParaOutType, ParaTBName, acFormatXLS`
  is a real line in `共通関数` and Access prompts for the destination at run time. The
  transfer path requires four arguments, and reusing that minimum would have dropped
  exactly the site that matters most - a generic exporter whose object, format and
  destination are all arguments, so what leaves through it is not knowable from the code
  at all. A boundary whose destination is chosen by whoever runs it is a finding, not a
  row to drop.

The commented-out site in `メイン画面` stays out: `_vba_code_lines` drops whole-line
comments, and a comment is not a call.

**Published figures corrected**, which is the part that took longer than the scan. The
boundary count is 37 in Phase 1's prose, in `RD-02`, in `Q103`, and spelled out in words
in the section heading *Outbound - three files this application writes*; Phase 3 quotes
the catalogue heading. All of it in two languages. 39 now: 24 links, 10 inbound code, 5
outbound code. `OB-10` registered for the verb itself.

**And a sentence carrying this report's own drafting history was found in Phase 1 EN**
while editing beside it - *This report first recorded them as expressions* - the rule the
phase templates state and the VI variant had already had removed. Gone.

---

### A62 - the bilingual annotator named things that are not names

**Observed 2026-09-14, running `annotate_bilingual.py` over A06's Phase 2 and Phase 3 at
the operator's request.** It annotated 82 spans in Phase 2 and 76 in Phase 3, and **43 per
language named nothing**. The output was worse than the unannotated document, because an
alias printed beside a path tells a reader the path has an English name.

**The composer answers whatever it is handed.** That is correct for a composer and wrong
for a caller that hands it every backticked span in a document. What came back:

    `\\smsdb\data\品揃支援\２１受注.CSV`   -> (smsdb_data_assortment_support_21_order_csv)
    `inner join 商品マスタ`                -> (inner join_product_master)
    `店舗コード between 127000 and 127999`  -> (store_cd_between 127000 and_127999)
    `Format(受注日,"yyyymmdd") & ".csv"`   -> (format_order_date_yyyymmdd_csv)
    `担当者:10`                          -> (employee_10)

**And the idempotency check looked in the wrong place.** `ALREADY` matches a parenthesis
AFTER the closing backtick, and these documents write the pair INSIDE it - `メイン画面
(main_screen)` - so seventeen names that already carried an alias were given a second one:
`(main_screen_main_screen)`, `(order_data_import_screen_order_data_import_scr...)`.

**A table that prints both names in two columns got the alias twice on one line**, 46 rows
of it, because nothing checked whether the line already carried the English.

`is_a_name()` now refuses a span containing a path separator, a space, `=` or `:`, and a
parenthesis with something between the parentheses. Empty parentheses stay - `SMS受注取込()`
is a VBA procedure and the first version of this guard refused every `(`, which silently
dropped every function in the document. That is the opposite defect and the quieter one, and
it is why the tests assert both directions.

**Reverting was possible because the damage had a shape.** The annotator only ever appends
` (alias)` after a closing backtick, and nothing in these documents was authored that way -
where a pair is written by hand it sits inside the backticks. Stripping exactly that pattern
returned Phase 3 EN to within 19 lines of the pre-annotation draft, and all 19 were
corrections made deliberately in between.

**And the rendering is inline, not a table.** The operator settled it in the same pass:
*không cần lập bảng riêng, chỉ cần translate english name phía sau JP name* - the English
beside the name is the whole of it. So `--no-appendix` was added and the appendix dropped
from all six A06 documents, along with a `Names you will meet in the diagrams` table this
analysis had introduced. A lookup table is a second place to maintain the same mapping, and
the catalogues are already the first.

Removing the table had a consequence worth writing down, because doing only half of it
makes the document worse: the annotator marks the FIRST occurrence of each name, and the
first occurrence of twenty-two names was inside the table that went. Deleting it left those
names unannotated everywhere else, and Phase 2 dropped from 53 inline annotations to 31.
Re-running put them on the real first mention. **Delete a table of names, then re-annotate.**

**Not yet done:** `is_a_name` is a list of characters that disqualify a span, which is a
denylist and will miss the next shape. The real question is whether the caller should be
passing spans at all, rather than resolving each against the catalogue - a name the
catalogue does not carry is not a name this kit can annotate, and that test is exact where
this one is heuristic. Phase 1 was left at its reviewed state and still has 63 unannotated
names.

---

### A61 - a workspace kept every copy every re-run made, and `clean` could only name four

**Measured on 2026-09-14 on both real workspaces, before changing anything.** `$ak clean`
knew four fixed paths. It could describe 1,760 MB of A05 and 1,669 MB of A06, and had no
way to ask whether anything else was still in use, because nothing in the command could
ask that question at all.

| | A05 | A06 |
|---|---|---|
| extraction sessions in `.ak/staging/<db>/` | 4 per database | **33 per database** |
| snapshot runs in `.ak/snapshots/` | 3, 1,760 MB | 26, 1,669 MB |
| sealed bundles | 2 | **7** |
| export packages in `input/exports/` | 3, for 2 artifacts | **8, for 2 artifacts** |
| folders of database copies in `input/access/` | 0 | 2, **135 MB** |
| kit directories at the workspace root | 2, 588 MB | 0 |
| **total** | **2.4 GB** | **1.9 GB** |

Both workspaces analyse two databases and have published one run. Every command here
writes into a new directory rather than over the last one, which is correct - an
acquisition that overwrote the session a published finding cites would destroy the
evidence for it - and it is exactly why re-running the kit leaves a pile.

**The rule that looks obvious is the one that destroys the evidence.** "Keep the newest"
inverts on A05: the newest staging session for the frontend holds **four files**, because
that run declared `skip_object_export` and collected schema only, while `fresh-01` three
weeks earlier holds **165 definition texts** (51 forms, 63 reports, 43 queries, 7 modules,
1 macro) and is the session `A05_Evidence.json` names in 30 citations. "Keep the newest
bundle" inverts the same way: A05's register cites the superseded `bundle-fcf525…` **26
times**, and A06's Phase 1 names `.ak/bundles/2026-09-10-50cfe32e` as the bundle it
supersedes, which is a citation that has to keep resolving. A date-based clean deletes the
evidence and keeps the husk.

So the question asked of each candidate is the literal one - *does anything cite it* -
answered by reading the manifest, the evidence register, the phase documents, the run
fragments and the sealed bundles, and reducing every citation to one workspace-relative
key. Two details of that reduction were found by running it rather than by writing it: a
Markdown table cell cites a path inside backticks, and a key carrying a trailing backtick
matches nothing - which had A06's superseded-but-cited bundle queued for deletion on the
first run. A citation ending a sentence carries a full stop for the same reason.

**Four rules.** Superseded extraction sessions; a sealed bundle nothing cites; kit
directories written outside `.ak/`, where `Workspace.owned()` cannot reach them at all
(A05 has a top-level `snapshots/` and `staging/` from a run given `--output-root` pointing
at the workspace root - 588 MB the code *cannot* read); superseded export packages; and
anything in `input/access/` no artifact declares, directories included, which is A06's
`precleanup/` and `pretabledelete/`.

**Four guards, because a wrong answer here is unrecoverable and a right one only saves
disk.** A database's last staging session and the newest bundle are never offered, cited
or not - a workspace that has acquired but not yet published cites nothing, and a rule
that can empty staging is a rule that deletes evidence. Anything under `input/` needs
`--include-input` on top of `--delete` and is reported either way. Within `input/`, the
newest export package for an artifact is never offered, and nothing there is offered at
all unless something beside it is already cited.

A06 named its exports `-2026-09-10`, `-2026-09-10_new`, `-2026-09-14` and `-2026-09-14b`,
so the artifact is the name with a date *and any suffix a person added that day* removed.
Read as eight artifacts rather than two, each package is the newest of its own family and
the guard never fires - which is how eight accumulated.

Result: A05 offers 2,351.9 MB across 9 entries and keeps `fresh-01`, the cited bundle,
both databases and all three packages. A06 offers 1,873.6 MB across 78 and keeps one
session per database, two of seven bundles, the two declared packages and the two declared
databases.

**Not yet done.**

- **A bundle does not record which acquisition wrote the staging it was assembled from.**
  Nothing in A06's `2026-09-14-0164ac59` names an `acquire-…` id, and A06 cites staging
  **zero** times - every citation goes to a bundle path. So when nothing cites staging the
  command can only keep the newest session, which is a guess. A receipt naming the
  acquisition would make it an answer.
- `derive_graph_facts.latest_sessions` takes the newest session per database by mtime,
  which on A05 today is the four-file one - the deriver reads no frontend definition text
  at all. Running this command makes it correct, which is the wrong way round.
- `generate_catalogues.sql_and_code_sources` globs `*/*/<kind>/*.txt` across *every*
  session and lets the last in sorted order win; on A05 `fresh-01` happens to sort after
  `acquire-*`, so the right text wins by accident of naming.
- The top-level copy is offered on the grounds that no accessor resolves it. That is true
  and is not the same as proving it holds the same bytes as the `.ak/` one.

---

### A60 - unknowns were carried and never revisited, and no artefact said who reads it

**Two standing instructions from the operator, given 2026-09-14 before Phase 3 started.**
Both were already the working rule and neither was written anywhere a later author would
meet it, which is the same defect as A57 in a different register.

**Every phase must account for the earlier phases' unknowns.** Measured before changing
anything: A06's Phase 2 mentioned **none** of Phase 1's fifteen open `UK-D`/`Q` items.
Two costs were already visible in the register.

`Q6` - *商品情報 add and delete* - was answered on 2026-08-30 by the interview that Phase 2
section 3.3 is built on, and had been carried as open ever since. Phase 6 consolidates
from the register, so it would have reported an answered question as outstanding.

`Q108` asks which column layout the consumer of `常温物流支援商品マスタ.csv` reads. `Q103`,
raised a phase earlier, asks who consumes the outbound files **and in what layout**. Same
question, same owner, same file, allocated twice because nobody re-read the first. An
interview is the one evidence class this kit cannot generate; spending two questions on
one thing is the cheapest waste available here.

Fixed: a required `Carried forward from earlier phases` section in templates 2 to 6,
placed BEFORE the phase's own unknowns; a `prior_unknowns_accounted` apparatus check that
fails a phase leaving an earlier open item unmentioned; and `resolved_by` /
`superseded_by` in the register contract, with the sentence that stops them being abused -
*neither field is a way to make a list shorter*. A06's Phase 2 now carries all fifteen:
two closed, four advanced, nine unchanged. Recording *unchanged* deliberately is
information; silence is not.

**Every artefact must say who reads it.** A phase document is read once by a developer
rebuilding the system; a catalogue is read by an agent looking one row up; a register is
read by the gates. Writing for the wrong reader produced the two worst drafts in this
project - per-screen mechanics enumerated by hand inside a phase document (A55), and a
phase document carrying its own revision history. `templates/readme.md` gains a section 0
naming the reader of every artefact, and `templates/catalogues.md` states its own.

**Not yet done:** the check asks that a phase MENTION each carried item, not that it
reason about one. A table row reading `unchanged` with an empty justification passes.
Nothing detects the duplicate case automatically either - `Q108` was found by reading the
fifteen titles, and a similarity check over question text would have found it in a second.

---

### A58 - a question was put to a person that the bundle already answered

**Observed 2026-09-14, when the operator said the screen catalogue was not tightly linked
to Phase 2.** It was not, and the loose link had a measurable cost.

**Q109 should never have been asked.** A06's Phase 2 asked warehouse operations *what are
the option-group values behind `受注数調整リスト` and `残数記入リスト`* and listed it as
blocking the enumeration of reports the application can open. `fraレポート` declares exactly
two choices in the form definition - `バラのみ` at 1 and `ケースとバラ` at 2, defaulting to 2 -
so `"受注数調整リスト" & Me.fraレポート` opens those two objects and nothing else. The four
reports that look referenced by nothing are named, bounded and explained by the bundle.

An interview is the one evidence class this kit cannot generate. Spending a question on
something already acquired is worse than leaving it open, because the register then shows a
closed question where no new evidence was gained.

**The cause is that A55 only half-landed.** `ui/controls.json` reached the bundle - 1,924
controls with caption, type, position, visibility, parent and click handler - and the
catalogue read *counts* out of it and the names of hidden controls. Everything else sat
unread. The catalogue now carries an `Interactive controls` section: 170 controls that carry
a decision, with every option group expanded into its choices as `value` = label plus the
default. The four figures add to the inventory - 170 interactive, 50 option buttons shown as
choices, 1,034 text boxes, 670 decoration, 1,924 total - because a section listing a subset
has to say what it left out or the count lies.

**The same enumeration produced findings nobody had asked for.** `fra取込元` on the live
daily import offers `1 = サーバー` and `2 = フロッピー`: a floppy-disk import path in an
application being migrated in 2026. `fra分類` on four screens offers `保冷品` against
`常温品` - a chilled/dry toggle inside an application named for dry warehousing.

**And there was no shared key.** Phase 2 calls a screen `F-006`; the catalogue listed it
under its production name with a `No.` column that is a display row number and changes when
the bundle changes. The catalogue now reads the phase's identifier register and prints the
`F-nnn` in a `Phase 2` column, so a reader holding either can find the other.

**Also from the same reference read:** a category map by switchboard group, which existed
only inside a diagram node where it could not be scanned; and a *What Phase 3 has to pick
up* section, so the next phase does not re-derive what this one already knew it had not
opened. The largest unexamined block in A06 is the seven `月次処理` functions - no screen
analysed, no department named, and the one group the recovery procedure is silent about.

**Not yet done:** nothing checks that an open question is not answerable from the bundle.
Q109 was found by hand while building an unrelated section. The `Offers` column exists now,
so a check could at least flag a question whose text names a control the catalogue
enumerates.

---

### A57 - two rules the scheme declared and no code opened

**Observed 2026-09-14, reported as an open decision at the end of A56 and settled by the
operator.** `identifier-scheme.yaml` declares `owned_by` and `requires_severity` on every
namespace. A grep for either across `scripts/` and `contracts/` returned nothing. Both were
prose in a YAML file.

**What that cost.** Phase 2 has to record risks, and no risk namespace was owned by phase 2:
`RD` is phase 1, `RA` phase 3, `RW` phase 4, `RS` phase 5. So A06's Phase 2 took `RS` -
whose letter reads as Screen and whose name is *Risk - security and compliance* - and filed
five findings there, including "grouping carried by 222 line and rectangle controls". Phase
5's `RS-01` was gone before Phase 5 ran. Twelve risks across both phases reached the register
with no severity, and Phase 6 consolidates from the register rather than from the prose
table, so it would have had nothing to rank by.

**Fixed.** `RA` gains phase 2 as an owner and the five become `RA-01`..`RA-05`; `RS` carries
a note saying the S is Security. `load_scheme_rules()` reads both fields, and two apparatus
checks use them - `identifier_namespace_owned` and `severity_recorded`. Every RD and RA row
now carries a severity, lifted out of Phase 1's published table rather than retyped so the
register cannot disagree with the document a reader has already seen.

**The first run of the new check found a third trespass nobody had mentioned:** `OB` was
owned by phase 1 alone, and Phase 2 held eight. Unlike `RS` there is no semantic clash -
every analysis phase produces observations - so the narrow ownership was an oversight and
`OB` now names phases 1 to 5. A test asserts that every phase owns at least one risk
namespace, which is the condition whose absence caused this.

**And a defect the rename exposed.** Four of the five risks were in the register and in **no
sentence of either document**. Phase 1's template ends with *Observations and Data Risks*;
Phase 2's template had no such section, so thirteen identifiers had nowhere to be published.
Phase 2 now has section 6 in the template and in both A06 variants, with severity and
evidence per row.

**Not yet done:** the same audit has not been run against the Phase 3 to 6 templates, which
may have the same missing section. `RW` (phase 4) and `RS` (phase 5) have never been
allocated by a real run, so neither has been exercised.

---

### A56 - a screen was published under a name no object in the application carries

**Observed 2026-09-14, while reading another project's Phase 2 report as a reference for
how to present this one.** That report heads every screen section with a Form Name AND a
Caption. A06's Phase 2 had one name slot per screen, and for F-009 the slot held a caption.

**`商品情報登録` is not an object.** It is the title bar on `商品情報設定画面` and the label
on the switchboard button that opens it. No catalogue row carried it, because no such
object exists - and the document that published it states the rule it was breaking two
sections earlier: *the alias is the one the catalogue composes, so a name here and the same
name in the catalogue cannot drift apart.* A stated rule with no reader is not a rule.

**The fabricated name moved a finding onto the wrong screen.** The interview names a
maintenance path of two captions, 『商品情報登録』『商品情報一覧登録』, and asks about
`上記の画面` - the screen in `image 1.png` at 4,055 rows, whose caption is `商品情報一覧登録`,
which is `商品情報画面`. The document folded both captions into one screen that does not
exist and attached the add-and-delete answer to it. There are two screens the interview
establishes, not one.

**The cause is that nothing carried captions.** An interview, an operating procedure, a
training manual and a screenshot all name a screen the way the operator does. Without the
caption there is no way to resolve that to an object, so the name gets written down as it
was heard. `contracts.screen_behaviour.caption()` now reads the form-level `Caption`
- matching on definition depth, since a button's caption sits deeper - and the screen
catalogue carries a `Caption` column for all 51 objects.

**The column paid for itself immediately.** `新規事業部受注取込画面`, the hidden screen that
writes the same four tables as the live daily import, carries the caption `受注データ取込` -
character for character the live import's. It does not merely write what that screen writes;
it presents itself to the operator as that screen. And `前日準備リスト` prints as
`受注差分リスト`, so a report an operator asks for by name is filed under another.

**Two hand-written aliases were found in the same sweep** - `daily_stock_report_print`
against a catalogue composing `date_by_stock_report_print`, and `total_quantity` against
`total_count_amount`. Both corrected.

**Not yet done:** the sweep that found these was a scratch script, so nothing prevents the
next one. A conformance check should fail a phase document that prints a backticked Japanese
name no catalogue carries, or a `name (alias)` pair whose alias is not the catalogue's. Both
are mechanical and neither exists.

**The namespace question raised here was settled by the operator and is now A57:** `RA`
gains phase 2 as an owner, the five become `RA-nn`, and both `owned_by` and
`requires_severity` are read by a checker rather than declared and ignored.

---

### A55 - the control inventory never reached the bundle, and the per-object mechanics were in the wrong document

**Observed 2026-09-14, when the operator said Phase 2's per-screen section was hard to use
and that the detail belonged in the catalogue.** Both halves of that were right, and the
second one uncovered a routing defect.

**The detail was in the wrong document.** `A06_Phase2` carried, per screen, what it opens
and writes and hides - for the twelve screens somebody chose to analyse. The other
thirty-nine had none of it. That is A14's split applied one level too shallow: enumeration
belongs in the generated catalogue, claims belong in the phase document. The screen
catalogue now carries a **Per-object behaviour** section for every object that does
anything, and Phase 2's section 3 keeps only purpose, who uses it, and the findings that
need an argument.

**And the control inventory was never in the bundle.** `tools/ExportAccessObjects.bas`
writes `ui/controls.json` - 1,924 controls for A06, with caption, type, position,
visibility and event handler - and `_route_record` had no branch for it. A `metadata`
record that is not schema-tables or imex-specs falls through to the `else`, so it landed in
`databases/objects.json`: **423 KB of JSON inside one record**, in the section a reader
takes for a list of database objects. Nothing was lost and nothing could read it.

The cost was not hypothetical. Every control figure in A06's Phase 2 - 1,924 controls, 26
hidden, 114 buttons, 19 combo boxes - had been quoted from the **unsealed export folder**,
because that was the only readable copy. A sealed bundle is the reproducible record; a
figure citable only from an input directory is weaker evidence than the document presented.

**Closed 2026-09-14.** `_route_controls` expands it into `ui/controls`, beside the three
inventories, the same way `_route_schema_tables` and `_route_imex_specs` already worked. The
contribution schema and `bundle_assembly` carry the new section. After re-acquisition
`ui/controls.json` holds 51 objects and 1,924 controls, and `databases/objects.json` is back
to two export manifests.

**Two counts were wrong on the way, and the second is the more interesting.** The navigation
figure was published as **39**, which counted `OpenQuery` and `OpenTable` under a sentence
naming only `OpenForm` and `OpenReport` - the wrong-subject error A39 was about. Corrected
to **36**, which counted two edges that do not exist: the literal-open pattern also matched
the quoted half of `"受注数調整リスト" & Me.fraレポート`, inventing a target named
`受注数調整リスト` when the objects are `受注数調整リスト1` and `2`. The real figure is **34
literal edges from 8 objects, plus 2 built-name calls**. A test caught the second; nothing
but arithmetic caught the first, and both had been published.

`contracts/screen_behaviour.py` is the single reader for all of it, so the catalogue and any
later checker cannot drift (A33). `writes` is published as a lower bound: only targets
matching a table the bundle knows are kept, which discards the `UPDATE cnt` a raw scan
returns as SQL and also discards any statement built entirely from fragments.

1804 tests pass.

### A54 - the check that judges identifiers could not see the malformed ones

**Observed 2026-09-14, checking Phase 2 against its template.** `identifiers_wellformed`
judges what the finder found, and for most namespaces the finder *is* the scheme: `OB-` is
`\bOB-\d{2}\b` on one side and `^OB-[0-9]{2}$` on the other. So `OB-S01` was
not a malformed OB identifier - it was not an identifier at all, and eight of them passed
unreported.

The module's own comment says deriving the finder from the scheme "means a malformed
identifier becomes invisible rather than reported". That was written about `BR-M01`, fixed
for `BR-`, and left standing everywhere else.

**22 malformed identifiers across A06's own Phase 1 and Phase 2, all invisible**: eight
`OB-Snn`, five `RS-n`, nine `Q-A06-nn`. Phase 1 also carried seven risks as `R1`-`R7`,
which belong to no namespace at all. Every one of them written by this session, past two
gates.

**Closed 2026-09-14.** Relaxing the finders would be the wrong repair - they feed
`identifiers_resolve`, and a loose finder there invents dangling identifiers (A52). Instead
`malformed_identifiers` looks for tokens wearing a namespace's prefix that the namespace
does not accept. At least one digit is required, so `E-mail` is not an `E-` finding, and
code spans are excluded the same way A52 excludes them.

Calibrated against the gold standard: **all 18 of the reference set's phase documents are
clean.** Its `A01_QuestionList.md` carries `E-1` and `Q-19`, which the scheme would reject -
but that is not a phase document and the checker does not read it, so the scheme is not
contradicted by the only documents it governs.

A06's identifiers were renumbered to the scheme: `RD-01`-`RD-07`, `RS-01`-`RS-05`,
`OB-11`-`OB-18`, `Q101`-`Q110`, `AS-01`-`AS-03` and `AS-11`-`AS-13`. 1795 tests pass.

### A53 - a separator counted as an untranslated word, and four more substring traps

**Observed 2026-09-14, starting Phase 2.** A48 cleaned the *data* catalogue to 2 of 1,156
unresolved names and stopped there. Nobody had measured the other two catalogues. The
screen catalogue had **31 of 51 names unresolved, seven of them wrong**:

```
商品マスタサブメンテサブ  ->  product_master_sample_sample
入荷実績入力サブ        ->  receiving_actual_entry_sample
```

`サ` is a real term - the operator supplied it as the column prefix of `サンプル出荷` - and
it was matching the first half of every `...サブ` screen. That is A48's mechanism exactly,
in a catalogue A48 never looked at: a vocabulary hole returns the nearest match, and the
nearest match is wrong silently.

Three more of the same kind surfaced in the logic catalogue, each a shorter term matching
inside a longer word:

| Name | Composed as | Because |
|---|---|---|
| `API関数` | `p_function` | `Ｐ` (from `P通路`) normalises to `P` and matched inside `API` |
| `食材入荷実績データの重複レコード` | `..._duplicate_cd` | `コード` matched inside `レコード` |
| `当月在庫データp` | `monday_stock_data_p` | `月` matched inside `当月` - the weekday trap again, on a name the accepted whole-name entry did not cover |

Each is fixed by adding the **longer** term, not by removing the shorter one. `当` was
deliberately not added: it sits inside `担当者` in seven names.

**And the separator.** With the vocabulary complete, two names stayed `_partial_` whose
English was already correct and complete:

```
入荷・実績更新   ->  receiving_actual_update    _partial_
常温・保冷切替   ->  ambient_refrigerated_switch _partial_
```

Coverage was measured over every character including `・`, which matches no term and never
will. A reader chasing that marker goes looking for a missing word that does not exist -
worse than no marker, because the marker is the thing that is supposed to mean "look here".

**Closed 2026-09-14.** `compose` excludes separators from the coverage denominator,
decided by Unicode category (`P`, `Z`, `C`) rather than a list, because the next
application will separate its words with something this one does not use. A name that is
only separators reads 0.0, not 100%. 37 terms were added to A06's glossary from the
measured gaps.

**All three catalogues now carry 0 unresolved names across 1,242 rows** - 1,156 data,
51 screen, 35 logic. 1790 tests pass.

### A52 - a column name shaped like an identifier was reported as a dangling one

**Observed 2026-09-14, writing A06's Phase 1.** `identifiers_resolve` failed both language
variants with `1 dangling, first: ['d31']`. Nothing was dangling. A06's largest ODBC table,
`受注年月商品`, is a month-by-product matrix whose columns are `k1` … `k31` and `d1` … `d31`,
and the document names them - while `NAMESPACE_PATTERNS["d-"]` is `\bd\d{2}\b`.

So a document was reported as citing an identifier it had not allocated, when what it had
actually done was name a column. Acting on that report means inventing a `d31` entry in the
identifier register to satisfy a checker, which is the failure this kit exists to prevent
pointed at its own output.

The reference set settles which way to resolve it, and settles it on evidence rather than
preference: it writes namespace identifiers as **plain prose** in table cells
(`| d01 | 店舗受注データ | .dat | …`) and writes column names **inside backticks**
(`` `d31` ``, `` `合計数量 = d1+d2+...+d31` ``). The same collision already exists in the
gold standard, and the gold standard already distinguishes the two by typography.

**Closed 2026-09-14.** `prose()` blanks inline code spans and fenced blocks before any
namespace pattern is applied - blanked rather than removed, so nothing downstream depends
on offsets shifting - and every identifier scan now reads it: `identifiers_resolve`,
`identifiers_wellformed`, the per-phase required-namespace check, `diagram_per_workflow`
and the Phase 6 errata check. A mermaid diagram or a VBA excerpt is code whatever it
happens to contain, which also stops a `WF-` in a code sample counting as a workflow.

Proven both ways: A06's Phase 1 passes in both languages, and reverting `prose()` to return
the text unchanged fails the two tests that name the case. 1786 tests pass.

### A51 - the kit's own tool was exported as the application's code, and nothing said which exporter wrote the file

**Observed 2026-09-14, re-exporting A06 after the table cleanup.** The frontend reported
`modules=8` where every previous run reported 7. The eighth was `Module1`, and `Module1`
is `tools/ListStaleLinks.bas` - this kit's own macro, which the kit told the operator to
import so they could delete 153 dead links. Access names a module `Module1` when somebody
pastes code into a new one, so it was not even recognisable as ours.

The exporter already had a guard for exactly this, added after A05's 2026-09-08 run
carried seven modules against the previous six:

```vb
Private Const MODULE_NAME As String = "modExportAccess"
...
If ao.Name <> MODULE_NAME Then
```

One hard-coded string. It protected the file that declared it and nothing else - and
what it failed to protect against was the kit's *other* tool, imported on the kit's own
instructions. The contamination is not cosmetic: `Module1`'s comments name
`商品情報20121115`, `仕入商品マスタ` and A06's `受YYYYMMDD` tables, so reference counts
and the derived graph would have drawn edges from this kit's prose about A06 into the
corpus describing A06. A43 is the same defect in the normalizer; this is A43 in the
exporter, and A43's fix did not reach here.

**Closed 2026-09-14.** The test is what a module *is*: `IsKitToolModule` reads the text
the export just wrote and skips it if it carries `@ak-tool` or declares a known kit entry
point. Both tools now carry the marker, and the entry-point list catches a copy imported
before the marker existed - which is the copy sitting in A06's frontend now. Verified
against the real 2026-09-14 export: `Module1` matches on `Sub ListStaleLinks(`, and all
seven real modules do not. An excluded module is **named in the manifest**
(`excluded_kit_tool_modules=`), because silently dropping an object the operator can see
in the navigation pane is how a count becomes unexplainable. An unreadable module is
kept, not dropped: an extra object is visible in a count and a missing one is not.

**And the second half, found in the same log.** A06's backend printed
`imex_specification_rows=no link declares DSN=` - the gate A44 removed. It printed it on
**2026-09-10 as well**, so the backend `.mdb` has been exporting with a pre-A44 copy of
`modExportAccess` for four days, on a kit where that gate no longer exists, and nothing
in the output said so. For A06 the consequence is nil (the backend holds 0 specification
rows, measured through the DAO route, which A44 did fix) - but the two routes gave two
answers to one question and only one of them was current.

A45 solved precisely this for the PowerShell extractor by hashing its bytes into the
bundle identity. This route had no equivalent, so the manifest now carries
`exporter_version=`; a manifest without that line was written by a copy older than 2.12.
It is a declared constant rather than a computed digest, because a `.bas` cannot hash
itself - so it says *which release* wrote the file, not *which bytes*. Still open: a
database running a hand-edited copy that keeps the constant would not be caught.

### A50 - the citation check counts a document citing its own register

**Observed 2026-09-13, reviewing A06's Phase 1.** `validate_evidence_citations` reported
`PASS: 12 evidence items, 12 cited across 5 document(s)`. Seven were cited. The other
five appear nowhere but the Evidence Register table at the bottom of the document being
checked - and `cited_in_documents` regexes the whole file, register included, so every
item cites itself.

Which makes the reverse-direction signal structurally dead. Its own docstring says *"a
phase whose items are mostly uncited is usually a phase that was written before its
evidence, and worth seeing"*, and every phase document the kit generates prints its own
register, so that number is 100% on every project that has ever run. It cannot fall.

Measured on A06 Phase 1 by cutting the text at the register heading: **7 of 12, not
12 of 12.** The five are `DOCUMENT-001`, `DOCUMENT-002`, `INTERVIEW-002`,
`INTERVIEW-003` and `TARGET-001` - including the only `TARGET_INTENT` item in the
project, so the one record of what the replacement is for supports no statement in the
document that carries it.

**Closed 2026-09-13.** A citation is now distinguished from a listing by **shape**: the
register prints an id as its row's first cell, and a citation appears in prose or in a
later cell of a table about something else. Only the listing occurrence is skipped, so an
item both listed and cited still counts as cited.

Deliberately not "cut the text at the Evidence Register heading". That heading is
`## Evidence Register` in English and `## Register bằng chứng` in Vietnamese, and keying
on the English wording is A49 - found in the same review. Shape survives translation, and
a test asserts it on the Vietnamese spelling.

A06 Phase 1 now reports **7 of 12**, and names the five: `DOCUMENT-001`, `DOCUMENT-002`,
`INTERVIEW-002`, `INTERVIEW-003`, `TARGET-001`. Named rather than counted, because the
number could not previously be anything but zero and "5 item(s)" sends a reader back
through the register by hand. 1777 tests pass.

### A49 - the conformance gate can only read English, and says a translated document is missing what it has

**Observed 2026-09-13, on the first non-EN phase document the kit has produced.**
`validate_phase_conformance` on A06:

```
Phase 1 - A06_Phase1_DataUnderstanding_EN.md: ok
Phase 1 - A06_Phase1_DataUnderstanding_VI.md: 2 failure(s)
    [content] naming_convention: no statement about how production names are treated
    [apparatus] source_coverage: no per-class statement of what was available
```

The VI document has both. They are `## Quy ước đặt tên` and `## Mức độ bao phủ nguồn`,
and the naming section says production names stay authoritative in as many words.
`NAMING_SIGNALS` is `("naming convention", "production name", "romaji", "never
translate")` and `source_coverage` tests `"source coverage" in lower` - English
substrings, against a document the kit itself offered to generate in Vietnamese.

Two things are wrong, and the second is the one A47 was about. The kit advertises
`--languages EN,JA,VI` and its own gate reads one of them. And the failure text states
that a document does not contain something it does contain, so a reader acting on the
report would go and add a section that is already there - or conclude the translator
skipped it.

**Closed 2026-09-13.** The phrases moved into `specifications/language-support.yaml`
under `human_languages.conformance_signals`, one list per language per check, and the
document's language comes from the suffix the kit itself writes (`..._VI.md`). A suffix
the spec does not carry searches every language's phrases - degrading to *looser*, never
to a failure about a section the document has, because reporting a document as
non-conformant for want of a translated checker is a defect in the checker.

The JA list was wrong on its first draft and the reference set caught it:
`SMS_Phase6_Synthesis_JA.md` writes `## データベースオブジェクト命名規約`, with 規約, and
the draft had only 規則. That is `test_the_reference_set_passes_every_content_check`
doing exactly what it is for - a content check the gold standard fails is a contract
written wrong, not a document at fault - and it would have shipped as a false failure
against every Japanese document.

Proven across three languages both ways: a conformant EN, JA and VI document passes, and
one that genuinely lacks the section still fails in all three. A test also asserts that
every language in `output_languages` has phrases for every check, so adding a fourth
output language without translating the gate fails here rather than in the field.
1777 tests pass.

### A48 - a glossary section named `terms` could not be used as a term

**Closed 2026-09-13.** `input/decisions/glossary.yaml` has a `terms:` section, and
`load_accepted` has always read it - as a whole-name override, which is the one thing a
*term* is not for. A06 added `仕入` to it; a column called exactly `仕入` was translated,
and `仕入単位` still came out `unit`. The section existed, was read, and could not do the
job it is named after (A38's shape, in the naming contract).

**What made it worth more than coverage**: a vocabulary with a hole in it does not
return nothing, it returns the best match it has. A06 has seven columns named for a
weekday - `月出荷` through `土出荷` - so `月` and `金` are single-character terms in
`ja-en-terms.yaml`. With nothing longer above them the composer rendered

```
合計金額  -> total_friday
月初在庫  -> monday_stock
棚卸日    -> shelf_date
```

and labelled each `_partial_`, which a reader takes for *unfinished* rather than
*wrong*. A migration team reading `total_friday` beside 合計金額 in a 1,234-row
catalogue is the failure mode; the row looked like the 97 other incomplete ones.

`load_terms(package, glossary)` now layers a project's **accepted** terms over the
kit's, and `compose` already orders by length, so a project corrects a bad short match
by adding the compound. Only `accepted` entries compose - feeding the kit's own
`proposed` guesses back in as vocabulary would let one bad proposal spread through every
name containing it - and a `columns:` entry stays a name, not a term.

Proven on A06 with 28 terms added from the operator's warehouse vocabulary:
**unresolved English names 114 -> 2** (97 `_partial_` + 17 `_no term matched_` -> 0
and 2), `total_friday` and `monday_stock` gone from the catalogue. The 2 remaining are
`赤黒フラグ` and `2回分`, deliberately left: 赤黒 is an accounting red/black convention
and 2回分 a count of rounds, both need the operator, and a guess entered in the glossary
would compose into every name containing them. 1765 tests pass.

### A47 - a Notion export does not carry answers, and the finding blamed a person for it

**Observed 2026-09-10, when the operator said the answer had been supplied.** It had.

A06's Q&A ID 6 - *"can `商品情報` be deleted and newly registered on this screen?"* -
was answered on 2026/08/30 by a named respondent, at length. The kit reported
`ANSWERED_WITHOUT_AN_ANSWER` and the reason was not that nobody answered: **a Notion
"Markdown & CSV" export does not export comments**, and a Notion Q&A is answered in the
comments. The export carried the question, two screenshots and a `Status: Answered`, and
nothing else. The register CSV has eleven columns and not one of them is an answer.

What was in the comment, and what it establishes - none of which any reading of the
schema could have produced:

- `商品情報` add and delete **exist and have never been used**, and will not be: the
  effect on the upstream master is unknown. So the replacement does not need them.
- New products arrive **automatically from an upstream master file**. `商品コード` and
  `商品名` come as real values; every other column arrives as `99`. That is an inbound
  integration no link declares and no schema states.
- **`99` is not data.** It means the row has not been maintained yet. A migration
  carrying it forward carries a placeholder into the new system.
- **`担当者: 10` means 終売商品**, and setting it is how a delete is performed - the row
  is excluded from the lists rather than removed. `担当者` is a person *and* a status,
  and a new schema modelling only the person loses the delete mechanism.
- An open business problem, stated and decided by nobody: *if it cannot be deleted, does
  this list grow forever?*

**Two defects, and the second is the wording.** `"{page} holds no dated answer"` was read
as *nobody answered* - by this agent, about a named person, and reported to the operator
as such twice before they corrected it. A finding that names no cause invites the reader
to supply one, and the one they supply is about whoever is named nearby.

Closed both halves. An answer may now be recorded in any `.md` beside its page, which is
where a pasted comment thread naturally goes; the rule is shape rather than filename, the
same one `read_page` already uses to skip the guide, so `answers.md`, `comments.md` or a
name of the operator's own all work. Only when the directory holds exactly one Q&A page -
attributing one file's answers to two questions would invent a citation, and a missing
answer that is reported is cheaper than a present one that is wrong. And the finding now
names the likely cause and the remedy.

Proven on A06: `input/interviews/QA-06_ShohinJoho_delete_and_new/answers.md` holds the
comment verbatim under `【2026/08/30：<respondent>】`, with its provenance stated and the
agent's reading kept in a separate section. The register now reports 4 of 5 pages
answered, and the two findings left are real - ID 5 is genuinely open, and no question
names a screen.

**Still open, and it belongs to whoever keeps the register.** Nothing detects the
*next* comment. An answer given in Notion tomorrow is invisible again until somebody
pastes it, and the kit cannot tell "not answered" from "answered where I cannot see".
The `Status` column is no help: the operator's own screenshot shows ID 6 as `Not Answer`
and ID 5 as `Answered`, while the export says the opposite of both - the field is edited
over time and disagrees with itself across exports, which is why this checker reads
content and not status.

### A46 - four inbound CSV feeds are in the bundle and in no document

**Observed 2026-09-10, immediately after A44.** A44 got A06's six saved specifications
and their 138 column rows into the bundle. Nothing reads them.

Every reader starts from a link's connect string:

```
feed_samples.feeds(rows)          iterates linked tables, keyed on DSN= in `connect`
declared_layout(connect, imex)    looks the specification up BY that connect string
check_feed_samples                reads linked-tables.json and joins imex-specs to it
```

A06 has **no text links**. Its four live specifications are named by code:

```vba
TransferText acImportDelim, "受注データ定義", tableName, SMS受注データパス & ... & ".csv", True
TransferText acImportDelim, "２１受注定義",   "２１受注", 酒受注データパス, True
TransferText acImportDelim, "幸松受注定義",   "幸松受注", 幸松受注データパス, True
TransferText acImportDelim, "２１商品定義",   "酒商品",   酒商品マスタパス, True
```

So four real inbound CSV feeds, each with a declared positional column layout now sealed
in `interfaces/imex-specs.json`, appear in the interface catalogue not at all - the
`Declared columns` column is only ever filled for a row that came from a link. `$ak
samples` finds nothing to check. The document reads as an application with no inbound
file boundary, and A06 imports orders from three senders daily.

The same three `TransferText` lines also name their **path** through a variable
(`SMS受注データパス`, `酒受注データパス`, `幸松受注データパス`), which is the A05 shape
recorded under Q20 - so where the file comes from needs the same dataflow the format does.

What is needed is a second source of feeds: the definition text, which the export
package carries and which a `TransferText`/`TransferSpreadsheet` call can be read out of.
That makes the feed inventory `links ∪ code`, and it is the only route to the code half -
`skip_object_export` means the DAO tier never sees these lines.

Left open rather than fixed here: reading a boundary out of code is a different piece of
work from collecting the specification, and A44's collection is what makes it possible at
all. Note also that the export route is required for it, which the acquisition-modes
guide should say.

**Closed 2026-09-13.** `contracts/feed_samples.code_feeds` parses `TransferText` and
`TransferSpreadsheet` calls out of exported VBA, form, report and macro definitions, and
`code_feeds_of_bundle` is the single reader both `generate_catalogues.py` and
`$ak samples` call. The inventory is `links ∪ code`; a variable path is reported as the
expression it is, rather than becoming a file name nobody can find.

On A06's bundle `2026-09-10-50cfe32e`: **24 inbound links + 10 inbound code + 3 outbound
code = 37**, up from 24. The 10 include the **4 calls naming saved specifications** above,
now printed with the layouts A44 collected - 14, 26, 29 and 26 columns. Verified against
the 87 exported definitions by hand first: 15 `Transfer*` lines, of which 3 are exports,
2 are commented out, and 13 are live. The parser returns exactly those 13.

Three corrections were made to the first version of this fix, each of which had shipped
looking like it worked:

- **Both directions.** It filtered to `acImport` under a heading reading *"Every declared
  inbound and outbound file"*, so A06's three `acExportDelim` calls stayed invisible while
  the bundle held a specification named `商品マスタ ｴｸｽﾎﾟｰﾄ定義` - the database itself
  saying an export exists. A heading that over-promises is A46 one level up. A transfer
  type held in a variable is now skipped rather than assumed inbound: a file in the wrong
  half of the boundary is worse than a row that is absent.
- **One reader, not two.** Each script got its own copy of the bundle walk, and the copies
  had already drifted - one decoded VBA as UTF-8 only and raised `UnicodeDecodeError` on a
  CP932 module, which is the ordinary encoding of a Japanese application's exported code.
  The catalogue would have listed a feed that crashed `$ak samples`. That is A33, so the
  rule now lives in one function and `read_definition` tries the same codecs everywhere.
- **The path left the evidence column.** It was appended to `What it is for`, putting a
  measured code fact inside the marker that decides whether a MEANING claim may be made.
  The file is the subject of that table, so the path is the row's first cell, and a new
  `Declared by` column carries the call - three A06 screens import `Ｓ仕商品` from three
  places and printed as three identical rows.

Proven by **1761 passed, 1 skipped**, by three mutations (inbound-only, guessing the
direction of a variable transfer type, and the UTF-8-only decode) each failing the tests
that name them, and by the real catalogue and `$ak samples` runs on A06.

**Still open, and not this entry's work:** `商品マスタ ｴｸｽﾎﾟｰﾄ定義` is named by nothing.
All three export calls omit the specification argument, so the saved layout and the
calls cannot be tied together from the evidence. Also `２１商品 ﾘﾝｸの定義`, which is a
link definition. Two of the six saved specifications therefore still have no caller.

### A45 - the extractor could change what a bundle contains without changing its address

**Observed 2026-09-10, re-acquiring A06 after A44.** The publish was refused:

```
BUNDLE_PATH_CONFLICT: 2026-09-10-fc193f3c is already published with different contents.
Differs in: checksums.sha256, coverage.json, failures/extraction-failures.json,
            interfaces/imex-specs.json.
Same identity, different bytes - so something that decides bundle contents is not in
the identity. See BACKLOG A28 and A33.
```

The guard was right and its own message named the cause. `adapter_version` is the only
term in the bundle identity that says anything about what produced the evidence, and it
was a hand-written constant: `managed_access` had declared `"1.0.0"` since the module was
written. `scripts/extract_access.ps1` - which produces every schema row, every code
record and every note in that adapter's contribution - appeared in the identity nowhere.

So A44 improved the extractor, the same two databases yielded a genuinely different
bundle, and the kit refused to publish it with a message that reads as tampering.

**A16 again, on the acquisition side.** A16 found the assembly code missing from the
identity and fixed it by computing a digest of the files rather than declaring a version,
for a reason that transfers whole: *a version somebody has to remember to bump is wrong
exactly when it matters, because the defect being fixed is always the one that changed
the output.* A28 then widened that set once, for the same reason again.

Closed with `adapters/base.producer_version(sources)`, mirroring `_assembly_version`.
`managed_access` declares its router and `extract_access.ps1`; `imported_sources`
declares its router, the export package's own files already being hashed as artifacts.
The regression copies the tree, mutates each declared source and asserts the digest
moves, so a decorative entry fails.

Cost, stated: a comment-only edit to either adapter yields a new bundle id and so a
second directory. That is the cheaper mistake by a wide margin - the alternative is a
bundle that says something new under the name of the old one, which is what A28, A33 and
this entry all are.

Three bundles of A06 now exist for one pair of databases: `fc193f3c` (the first clean
acquisition), `a39900d8` (A44's specifications), `50cfe32e` (the corrected note). All
three are keepable, which is the property A16 argued for and this restores.

### A44 - the gate on reading import specifications asked whether a *link* named one, and code names four

**Observed 2026-09-10, while fixing A42's tail.** A06's frontend holds **six saved
import/export specifications with 138 column rows**, and **no text links at all**. Four
of the six are called by name from VBA:

```vba
TransferText acImportDelim, "受注データ定義", tableName, SMS受注データパス & ... & ".csv", True
TransferText acImportDelim, "２１受注定義",   "２１受注", 酒受注データパス, True
TransferText acImportDelim, "幸松受注定義",   "幸松受注", 幸松受注データパス, True
TransferText acImportDelim, "２１商品定義",   "酒商品",   酒商品マスタパス, True
```

Those four declare the column layout of four inbound CSV feeds. `HDR=NO` layouts are
positional, so the specification is the boundary contract - the thing A17 built this
reader for, and the only copy that does not need the upstream file to be reachable.

Both routes gated the read on `some link declares DSN=`. That question is unanswerable
where it was asked: the DAO tier cannot see a `TransferText` call at all when
`skip_object_export` is set, which is how A06 is acquired. And a specification named by
code is named nowhere in any link.

**A06's six were collected only by accident.** An ODBC connect string carries `DSN=`
too, where it names an ODBC data source (A42), and A06's three SQL Server links tripped
the gate. Two wrong things cancelling: the gate asked the wrong question, and the wrong
answer came back true.

Which is how this was nearly made worse. The obvious completion of A42 is to exclude
ODBC from the gate - and that would have removed the accident while leaving the gate,
**dropping four inbound formats from every future acquisition of this application**. It
was written, and then the corpus was searched for `TransferText` before it shipped.

Closed by reading the specification tables unconditionally in both routes. The cost is
that a database with no saved specification writes an empty table; the cost of the gate
was A17's entire boundary once and four CSV layouts here. `LinkDeclaresDsn` and
`anyDsnLink` are deleted rather than left unused - a dead predicate about the wrong
question is read by the next person as the rule.

The A42 fix stands where it belongs: at the consumer. `feed_samples.specification_name`
must not read an ODBC `DSN=` as a specification name, because that made A06's three SQL
Server tables its only three "file feeds".

### A43 - the kit's own guide to an evidence directory became evidence

**Observed 2026-09-10, wiring A38.** `init` places `input/interviews/README.md`, and
now `input/target-intent/README.md`, because a class that requires attribution *inside
the file* cannot be taught by an empty folder. `normalize_documents` collects everything
in those directories, so both guides were normalized into the corpus.

The corpus is what Phase 5 retrieves against. So the kit's own prose about what
INTERVIEW evidence is, and what EC-07 forbids, was retrievable as a document about the
customer's application - the kit quoting itself back as a finding.

`evidence_classes.NOT_EVIDENCE_FILENAMES` has held exactly this list since A29 -
`readme.md`, `.gitkeep`, `thumbs.db` and the rest - and `_has_files` reads it, which is
why the guide never made a class *present*. The normalizer kept no such list and read
none. One rule, one reader, and the other half of the same question answered differently.

Latent since A29 shipped the interviews guide: any workspace initialized after it and
normalized has the guide in its corpus. Closed by reading the same list rather than
copying it, and reported as `EXCLUDED_NOT_EVIDENCE` rather than skipped silently - a
file that vanishes without a line is the shape of defect this kit keeps finding.

### A42 - `DSN=` means two different things, and the kit read both as one

**Observed 2026-09-10, reading A06's own catalogue output after the A39 fix.** A06's
three "file feeds" are its three SQL Server tables:

```
Feed(table='仕入商品マスタ',       spec_name='SMSIIS_TargetNeo', file_name='dbo.仕入商品マスタ')
Feed(table='食材入荷予定データ',   spec_name='SMSIIS_TargetNeo', file_name='dbo.食材入荷予定データ')
Feed(table='受注年月商品',         spec_name='SMSSQL_TargetBig', file_name='dbo.受注年月商品')
```

`feed_samples.specification_name` returned any `DSN=` value in a connect string. In a
text or Excel link that names an Access import/export specification, which is what A17
built the machinery for. In an ODBC link it names an ODBC data source. Both carry
`DSN=`, so all three SQL Server links were read as delimited files whose layout is
declared nowhere - which routed a FORMAT claim about a *database table* to EC-02 and
told an operator to go find a sample of it. The catalogue cell said
`SMSIIS_TargetNeo` **not in the database**: a finding about a specification nobody
ever declared.

A06 has no text links at all. The correct count is zero feeds, and the kit reported
three.

Fixed at the consumer, by asking the driver rather than matching `DSN=` a second time -
a text link names `Text`, an ODBC link names `ODBC` - through the parser that already
knows what these strings are. A06 now reports 0 feeds; A05's `DPSHOHIN ﾘﾝｸの定義` still
reads.

**Not** at the exporters, which is where the same fix was first written and where it was
wrong. Both routes gated *reading the specification tables at all* on a link declaring
`DSN=`, and A06 tripped that gate only through these three ODBC links - while holding six
saved specifications, four of them named from VBA, with no text link anywhere. Excluding
ODBC from that gate would have dropped four inbound CSV layouts. See A44: the gate is
gone instead.

**Same root as the error inside A39.** A rule written for one kind of link, applied to
another because both carry the same token. There it was `name != source_table_name`
against `dbo.`-prefixed names, and it would have deleted these same three tables. Two
independent defects on one project, both from reading an ODBC link as a Jet one - the
kit was built on an application that had none.

### A41 - a bundle section that no code has ever written

**Observed 2026-09-10, asking what external systems A06 talks to.**
`interfaces/connections.redacted.json` is `[]` in A06's bundle, while the application
holds three ODBC links to two SQL Server databases:

```
仕入商品マスタ      DSN=SMSIIS_TargetNeo  DATABASE=TargetNeo   16 fields, 3 indexes
食材入荷予定データ  DSN=SMSIIS_TargetNeo  DATABASE=TargetNeo   43 fields, 1 index
受注年月商品        DSN=SMSSQL_TargetBig  DATABASE=TargetBig   68 fields, 2 indexes
```

`adapters/base.py:91` creates the bucket `connections_redacted: []`.
`bundle_assembly.py:340` writes it out as a bundle section. **Nothing in the repository
appends to it** - no adapter, no script, no test. A grep for
`connections_redacted"].append` returns nothing.

So a reader asking the bundle "what does this application connect to" is answered
`[]`, and the true answer sits in `interfaces/linked-tables.json`, in a `connect`
string, per link row rather than per connection.

The redaction the name promises does work: `extract_access.ps1:167-168` strips
`PWD/PASSWORD/TOKEN/SECRET/API_KEY` and `UID/USER ID`, and the connect strings in the
bundle read `UID=<REDACTED>`. It is the section, not the redaction, that is empty.

Same shape as A27, A29, A31, A33 and A36: **something that does nothing looks exactly
like something that works.** A structurally valid, schema-passing, permanently empty
section.

### A40 - the fix for reading one table twice was applied to three inventories and missed the two that hold the same rows

**Observed 2026-09-10, counting A06's boundary.** `interfaces/linked-tables.json` holds
**360 rows for 180 links**, and `interfaces/imex-specs.json` **4 rows for 2 specs**.

The cause is already documented in the repository, by the fix that does not cover
these. `bundle_assembly.SCHEMA_IDENTITY` was added after A05, with this comment:

> two routes reading the same DAO schema describe the same table in two shapes, one
> carrying `logical_id` and one not, so `_merge_records` files both as unkeyed and
> keeps both.

A06 declares both an `access_file` artifact and an `access_export` artifact per
database, so `managed_access` and `imported_sources` both describe every link:

```
180  flat rows          {attributes, connect, database_id, name, read_error, source_table_name}
180  object-shaped rows  {container, depends_on, id, kind, logical_id, metadata, ...}
```

`SCHEMA_IDENTITY` covers `tables`, `fields` and `indexes` and collapses them correctly -
`databases/tables.json` holds 209 rows for 209 tables. It does not cover
`interfaces.linked_tables`, which holds **a subset of those very same table rows**, nor
`interfaces.imex_specs`, which both adapters also append to.

The consequence is a wrong number in a heading a reader trusts.
`generate_catalogues.py:1076` reads `len(linked)` for "Files crossing the boundary", and
the loop beneath it iterates all 360 rows - printing every link twice, under a heading
claiming 360. The loop body already reads `row.get("connect") or
row.get("metadata", {}).get("connect")`, so it was written knowing both shapes arrive,
and handles each rather than reconciling them.

A correct and incomplete fix, whose incompleteness is invisible because the three
sections it does cover are right.

### A39 - a link object was counted as a table, so an application with 35 tables reported 209

**Observed 2026-09-10, checking A06's table count against Access.** The frontend
`常温品物流支援2003.mdb` holds 188 table objects. It has **35 tables**:

```
  8   local
 24   Jet linked, naming 24 distinct source tables (23 read, 1 not)
  3   ODBC linked, to two SQL Server databases
───
 35   from 188 objects; 153 of the objects are Access auto-numbered duplicates
```

Nothing collapses them. `databases/tables.json` carries one row per link object, so the
bundle reports 209 tables for the application (188 + a 21-table backend), the catalogue
lists 209, and the figure goes to the customer. It is not a wrong count of link objects.
It is the wrong subject: **an object is not a table.**

The four link targets are this application's history rather than its design - a 97→2003
conversion, a Windows 10 migration, a UNC path replaced by a mapped drive, and one
developer's desktop - each leaving its links behind. The same 20 source tables are
linked from both `常温品物流支援2003data2003.mdb` and the pre-2003
`常温品物流支援data.mdb`.

**A mechanical test separates a duplicate from a table, and the obvious form of it is
wrong.** Access appends the number to the *link* name and leaves the *source* name
alone, so:

```
source_table_name + <digits> == name   ->  auto-numbered duplicate   153 of 180
```

Written the shorter way - `name != source_table_name` - it destroys the three ODBC
links, because SQL Server returns `dbo.仕入商品マスタ` for a link named
`仕入商品マスタ`. Those same three tables were misclassified once already in this
project, by the same comparison. The narrow form excludes them structurally.

The test also keeps the one genuine case: **`商品情報20121115`** has
`source_table_name == 商品情報20121115`. It is a real distinct table, named for a date
the way the five local `受YYYYMMDD` tables are, and it exists only in the pre-2003
backend, so it is the single unread table of the 24. A rule of thumb about trailing
digits would have deleted it; comparing the two names keeps it.

Verified against code: all 153 auto-numbered names were searched across the 87 exported
definitions, guarding against `商品情報2` matching inside `商品情報20121115`. **None is
referenced by any form, report, macro, module or query** - the only hits are in the
export tool's own `export-manifest.txt`.

What the kit must not do is decide the rest. The 24 source tables are reached through
**74 distinct (target, source table) pairs**, because the same file is named by drive
letter and by UNC, and by two generations of filename. Whether two paths are one
database is a question about the estate, not a fact in the connect string - and for ODBC
it is unanswerable from the string at all, since a DSN is a client-side alias. The kit
reports the grouping and names the ambiguity; a person resolves it.

### A36 - an inventory of object names satisfies the class defined as their definitions

**Observed 2026-09-10, preparing to run Phase 1 on A06.** `evidence-classes.yaml` defines
the class Phase 2 requires in one sentence:

> UI_DEFINITION means: SaveAsText form and report definitions: record sources, bound
> fields, event procedures, embedded controls.

A06's bundle carries **38 form names, no text and no `source_paths`** - the run declared
`skip_object_export: true`, so the DAO tier collected the object inventory without
starting an Access host to export any definition. `$ak derive` says the same thing from
the other end: `distilled 0 UI objects`.

Readiness reports **phase2 READY**, with `UI_DEFINITION` present, because
`CLASS_FROM_CAPABILITY` maps both `access_object_inventory` and `ui_object_inventory`
onto it. Those two capabilities prove objects **exist**. The class is defined as their
**definitions**. So a phase whose characteristic claim is "what each screen is, how it is
reached, and who uses it" would be told it has the evidence for it, and hold 38 names.

This is A26's and A34's shape a third time: a gate satisfied by something weaker than the
thing it stands for. It is also the sharpest instance yet, because unlike those two the
gap is stated in the contract's own words - the sentence above and the capability mapping
are in the same repository and disagree.

**What is not yet decided, and it is a real question rather than a formality.** Either the
mapping splits - a name inventory establishing something narrower than `UI_DEFINITION`,
which needs a class or a capability that does not exist yet - or `UI_DEFINITION` is
satisfied only by a capability that means definition text was exported, which the
extractor would then have to emit separately in its two tiers. The second is closer to
what the sentence says; the first avoids inventing a class to describe an absence.

**It also suppresses the only instruction that would fix it, which is the sharper half
and was found by an operator asking where the exporter lives.** `contracts/
phase_evidence.py` builds the remedy with the path resolved for the install in use:

    #   1. import <PACKAGE>/tools/ExportAccessObjects.bas into its VBA project

That is exactly the right answer to "where is the file", and it is emitted **only when
the capability is missing**. On A06 the capability is not missing - a name inventory
satisfied it - so `$ak phase requirements --phase 2` returns `missing: []`,
`reasons: []`, `degraded: []`, `status: READY`, and never mentions the exporter at all.

So the defect hides itself: the gate believes it has the definitions, and therefore
never tells anybody how to get them. An operator following the kit's own output would
have no reason to think anything was absent.

**What it costs on A06 right now**, which is why this is not deferred quietly: Phase 2
must not be run against this bundle, and Phase 3 is thinner than it looks. Event
procedures live inside form definitions, so the 7 VBA modules and 28 saved queries the
bundle does carry are the standalone code and not the code behind the screens. A05 by
comparison carried 51 forms and 67 reports at 5.6 MB of definition text, through the
imported route.

### A34 - a run that read none of the backend still sealed a VALID bundle and reported Phase 1 READY

**Observed 2026-09-09 on A06, found because A33's improved conflict message named the
files that differed, and the first explanation written down for it was wrong.** Two runs
over the same two `.mdb` files, nothing touched between them:

| | run A | run B |
|---|---|---|
| `databases/tables.json` | 188 | **209** |
| `databases/fields.json` | 730 | **1215** |
| `databases/indexes.json` | 61 | **112** |
| `failures/extraction-failures.json` | 159 | 158 |

The first note here guessed at flaky link resolution over the mapped drive, because 180
of the frontend's 188 tables are linked and their targets are absolute network paths.
**That guess was wrong, and measuring took ten minutes.** The 21 tables the smaller run
lost all belong to one database - `2003DATA2003_B12705FD`, the declared authoritative
backend - and every one of them is a **local** table in it, not a link. The smaller run
did not lose some links. It did not read the backend at all.

One failure separates the two runs, and it names the cause:

    [2003DATA2003_B12705FD] DAO tier failed (DAO.DBEngine.36): Not a valid password.

The other run opened the same file, from the same local path, with no password.

**Not reproduced in 44 attempts, and four explanations are eliminated.** Recorded so
the next person does not spend the same hour:

| Hypothesis | Test | Result |
|---|---|---|
| The backend is password-protected | opened in Access 2003 by hand | No prompt. It opens; Access only reports an older file format and refuses writes |
| DAO 3.6 cannot open this format | `DAO.DBEngine.36` open + `TableDefs.Count`, 12x each database on scratch copies | 24 of 24 succeeded |
| The frontend's failing link reads poison the engine before the backend is opened | one process, one engine: open frontend, read `Fields.Count` on all 195 tabledefs, close, then open backend | Backend opened, 30 tabledefs. Also moot - `plan()` sorts backends **first**, so the backend is the first artifact of a run |
| The snapshot copy is incomplete when DAO opens it | `extract_access.py:218` already verifies `sha256(snapshot) == sha256(source)` before opening. Then copy-then-hash-then-open-immediately, 10x, mimicking the kit's own sequence | 10 of 10 succeeded, and a truncated copy could not have passed the existing check anyway |

What has not been tested is the shape the failure actually occurred in: the extractor
running as a child process under the adapter, with two artifacts sharing one
`--snapshot-dir`. A real-time virus scanner holding a freshly written 21.8 MB file is
the remaining candidate that fits every observation - intermittent, no lock file, a
verified copy, and an error Jet reports for a file it cannot read properly. It is a
candidate, not a finding.

**So the cause stays open, and the work below deliberately does not depend on finding
it.** A transient that loses a whole database is a problem; a transient that loses a
whole database *silently* is the problem worth fixing first, and that half is fixable
without reproducing anything.

**The consequence is the entry, and it is worse than the variance.** The run that read
**none** of the authoritative backend still:

- sealed a bundle that `bundle validate` reported **VALID**;
- reported `phase1` **READY**, because `access_schema_inventory`, `field_inventory` and
  `key_index_inventory` were all satisfied by the frontend's own rows;
- reported `backend_authority_declared` satisfied, because that capability comes from
  the manifest saying which database is authoritative - a declaration, which stays true
  whether or not anything managed to read the file;
- recorded its 730 fields in `coverage.json` as the figure, with no statement anywhere
  that a whole database was missing.

A phase would have been analysed against 60% of the schema believing it had all of it.
The only reason this surfaced is that a second run existed to compare against.

**Two halves landed, and the cause is still the open one.**

**Done - the consequence, which needed no reproduction.** Settled by the operator:
such a run **refuses to publish** rather than reporting `PARTIAL`, because a `PARTIAL`
bundle is today indistinguishable downstream from a complete one, so a louder status
would have been ignored the same way a quiet one was. A refusal cannot be.

- `_refuse_a_required_database_that_yielded_nothing` ends the run when an artifact
  declared `required: true` contributed no schema rows. The check is exact rather than
  inferred: every table row carries the `database_id` it came from, and that value is
  the artifact's own id. The message names the artifact and quotes the failure recorded
  against it, so nobody opens a file of 159 entries to find the one that mattered.
- `backend_authority_declared` stops being satisfiable by a declaration about a file
  nothing could read. Its three conditions all read the manifest and none asked whether
  the backend had been read - A26's shape exactly, a gate answering the question it set
  itself where the question was the wrong one.

The contract this creates is stated rather than discovered: a project whose database is
legitimately empty declares it `required: false`. Zero rows cannot distinguish an empty
database from an unread one, and of the two readings the expensive one to get wrong is
the second.

**Where the guard sits was itself a defect, caught within the hour.** Placed before the
existing `INVALID`/`BLOCKED` early return, it also fired on runs that never did the work
at all - a managed artifact with no authorization granted, an adapter that never ran -
and reported that a database yielded nothing. True, and useless: it replaced *"you did
not authorize this"* with a worse diagnostic, and turned exit 2 into exit 1. Two tests
failed on it. It belongs after that return, where what is left is the case this entry is
about: a run that did the work, is otherwise publishable, and is missing a database it
was told to read. Those two tests now hold the ordering.

**Still open - the cause.** Retrying the DAO open once and recording both attempts is
worth doing whether or not the intermittent is ever understood, and it would turn a lost
database into a warning. It stays open deliberately: it treats the symptom, and the two
guards above make the symptom impossible to miss, which was the urgent half.

**What an operator had to do before the guards, kept for the record.** Read
`failures/extraction-failures.json` after every run for a line matching `DAO tier
failed`, and re-run if one was present. No longer necessary: the run now refuses.

**Proven both ways, on a real frontend with a deliberately truncated backend so the
snapshot's own hash check still passes and DAO then cannot open it - the exact shape
observed on A06.**

    with the guards     exit 1, no bundle published, and the message reads
                        REQUIRED_DATABASE_YIELDED_NOTHING: 2003DATA2003_B12705FD
                        (backend): DAO tier failed (DAO.DBEngine.36): Unrecognized
                        database format ...

    without them        exit 0, and a bundle published carrying 188 tables and 730
                        fields - the A06 figures - with `bundle validate` reporting
                        VALID and `backend_authority_declared` satisfied, about a
                        database nothing had read

### A24 - a sample that contradicts its declaration is reported to a terminal and nowhere else

**Observed 2026-09-08, on the run that closed A23.** `$ak samples` prints the
disagreement and exits 1. Nothing carries it any further, and three places that should
hold it do not:

- `LogicCatalogue`'s boundary table has a `Declared columns` column, filled from the
  specification, and no column for what the supplied file actually contains. So the
  published document states `DPSHOHIN ﾘﾝｸの定義: 28 column(s)` next to a file carrying
  29 and reads as though nothing contradicted it;
- the bundle's `evidence-sources/samples/inventory.json` records a sample's name, size
  and SHA-256. Integrity, again, and nothing a later reader can use: not the encoding,
  not the field count, not whether a header row is present. The one evidence class that
  can settle a FORMAT claim reaches a phase document as a hash;
- `$ak citations` and `$ak conformance` can only resolve a claim to an evidence id, and
  no id is minted for a reading that exists as terminal output.

**The register already has the shape**, which is what makes this worth doing rather
than arguing about. An `evidenceItem` carries `statement`, `source_path`,
`source_sha256`, `evidence_class` and `claim_kind`, so "`Dpshohin.csv` carries 29
fields where `DPSHOHIN ﾘﾝｸの定義` declares 28" is expressible today as SAMPLE_DATA
supporting a FORMAT claim, with the file's own digest beside it.

**What to build, and the trade-off to decide first.** Either the check writes a record
under `.ak/extracted/` that `generate_catalogues` reads - the `$ak completeness` shape,
one command measuring and another publishing - or the catalogue reads `input/samples/`
itself. The first risks a catalogue publishing a stale reading, which is worse than
publishing none, so a record has to carry the run that produced it and the digest of
the file it read, and the catalogue has to say **not measured** where the digest no
longer matches. The second cannot go stale and makes every catalogue run re-read every
sample, which on A05 is 5.7 MB and on an application supplying a year of feeds is not.

Two facts from the same run that currently live in no document. A05's six inbound
files arrive in **two encodings** - three CP932 and three UTF-8, none with a BOM - and
no specification declares one: `MSysIMEXSpecs.FileType` is 0 for all eight, and what
that field says about encoding is not established here. An importer written against
either half corrupts the other. And `StartRow` differs within the one application,
three feeds skipping a row and three not, so the migration's importer cannot carry one
answer either.

### A22 - a table excluded by its shape leaves no record of its shape

**Observed 2026-09-08, in A05's backend export. The managed route is done and proven
in `6910551`; the exporter half is written and unproven, which is the only thing
keeping this open.**

Both acquisition routes drop a table whose fields are exactly Text/Text/Long as an
Access ImportErrors table. The rule is deliberate and the reason is good: A05's July
frontend carried **208** of them against **22** real tables (the first note said 210 and
21; these are measured), and identifying them by *table* name fails because the name is
localized and one legitimate table matched the Japanese word for "error".

Shape has its own false positives, and the backend export listed two among its 17
exclusions - `集計分類マスタ` and `雑貨Ⅱ集計分類マスタ`, both reading as business
masters. **The defect was not the rule; it was that the exclusion could not be
reviewed.** Both routes recorded only the *name*: `export-manifest.txt` listed it and
`extract_access.ps1` did not even do that, it incremented a counter. So nobody could
tell `Error / Field / Row` from a real master's three columns, and the two tables were
absent from the bundle entirely - `tables.json` had no row for either, so their shape
was recorded nowhere at all. An exclusion whose evidence is destroyed by the exclusion
can only be trusted.

**What the four runs measured.** Recording the field names first, then reading them:

    A05 backend, 4 tables of that shape
      Sheet1$_インポート エラー      エラー(Text) / フィールド(Text) / 行(Long)
      商品情報_エクスポート エラー   エラー(Text) / フィールド(Text) / 行(Long)
      集計分類マスタ                集計分類コード(Text) / 集計分類名(Text) / 配送分類コード(Long)
      雑貨Ⅱ集計分類マスタ           集計分類コード(Text) / 集計分類名(Text) / 配送分類コード(Long)

    A05 July frontend, 208 tables of that shape
      all 208                       エラー / フィールド / 行

That is the second condition, and the 208 are what make it safe: Access's own field
names, one triple across every genuine error table in this corpus, and a person never
types them. The rule is now shape **and** naming, NFKC-folded so a half-width `ｴﾗｰ` is
the same name, with the English triple beside the Japanese one.

Proven end to end through a real managed acquisition of the backend, `$ak acquire`:
`databases/tables.json` went from 99 tables to **101**, the two error tables are
excluded and each carries its three field names, and `coverage.json` reports them as
skipped rather than failed. Two `KEPT table ...` lines record the two masters that the
shape rule would still have dropped - without them the tightening is invisible, because
afterwards the excluded list holds only genuine error tables.

**One correction to this entry's own reasoning.** It said the mechanism was a `GROUP BY`
of two text columns plus a count, and that `アイス確認表`'s
`group by Ｐ分類,Ｐ分類名` produced these tables. The measurement does not support that:
the masters' columns are `集計分類コード / 集計分類名 / 配送分類コード` - a delivery
category *code*, not a count, and not the `Ｐ分類` names that query groups by. They are
maintained masters that happen to be three columns wide. The general claim survives
untouched and is worth keeping: any `GROUP BY` of two text columns with a count would
have been excluded too, by the same rule, in either route.

**What is left, and it needs a person in Access.** `tools/ExportAccessObjects.bas` has
the same list and the same two conditions, and writes the field names into
`export-manifest.txt` beside every shape-based exclusion plus a `KEPT tables ...`
section. No test in this repository can execute VBA, so none of that is proven. To
close: run the exporter on A05's backend and paste the manifest's `EXCLUDED` and `KEPT`
sections. It should read 17 exclusions minus the two masters, `集計分類マスタ` and
`雑貨Ⅱ集計分類マスタ` in the `KEPT` section with their three columns, and the two error
tables still excluded with `エラー / フィールド / 行` beside each name.

The cost of the change is deliberate: 208 warning lines from that frontend, one per
excluded table, which reach the bundle as 208 `exclusion` entries in
`extraction-failures.json`. A summary collapsing them would hide the single business
master among two hundred error tables, which is the exact case this exists for.

### A19 - five of the six phases degrade without interview evidence, and all six run before any is collected

**Observed 2026-09-07, reviewing where part 0's output actually goes.**
`evidence-classes.yaml`'s `phase_evidence_needs` records, per phase, what the phase
loses when a class is absent. Read down the `degraded_without` lists and one pattern
is unmissable: phase 1, 2, 4, 5 and 6 all name `DOCUMENT` or `INTERVIEW`. Phase 3
alone does not - it names `SAMPLE_DATA` and `OUTPUT_SAMPLE`, both artifacts rather
than people.

Phase 4's cost line is the sharpest of them: without `DOCUMENT` or `INTERVIEW`,
"the workflows become code paths, not workflows."

**There is no step that collects the class.** The command flow is `init` -> `assess`
-> `acquire` -> `derive` -> `documents` -> `phase`/`run` -> `citations` -> `status`
-> `render`. `$ak documents` normalizes documents that were already supplied; nothing
in that sequence asks a person a question. `$ak meanings`, landed 2026-09-07, is the
first thing in this kit that does, and it runs *after* the phases it would have fed.
`orchestration/waves.json` then publishes all six strictly sequentially, so the order
is not incidental - it is enforced.

So the degradation is not a phase being written badly. It is a phase being required
to publish before the class its own contract names, every time, by construction.

**The same fact, seen from the other end.** `modernize/docs/LEGACY_EVIDENCE.md` 6.4
records that phase 4's and phase 6's *content* is read by no script and cited by no
Stage 1 instruction in the modernize pipeline - only their gate status matters. The
two phases most dependent on evidence the pipeline never collects are also the two
nobody downstream reads. Neither observation explains the other; both follow from the
ordering.

**What the six phases are actually for.** Two audiences were designed for - the
modernize pipeline, and a stakeholder handover set - and a third was not written down:
they are how a developer learns the system well enough to ask a useful question. That
audience is real, and it is the strongest argument for keeping narrative at all. But
A05 phase 1 section 2 marks the ceiling, and it was written *after* full extraction:
"Seven copies of one shape; purpose not established from schema alone." Reading more
does not cross EC-01. The phases make a developer able to ask; they do not make one
able to answer.

**What to change.**

Phase 1 and phase 2's characteristic claims are STRUCTURE and UI_DEFINITION, and
`$ak catalogues` already enumerates both at 100% where the narratives named 20 of 118
tables (A14). Their enumerating half is now a second copy of a generated file; what
is left is the meaning, which is exactly what they cannot supply unaided.

Phase 3 is the only phase whose required class fully supports its characteristic
claim - `CODE` `supports: [STRUCTURE, BEHAVIOUR]` - and the only one whose degradation
list does not name a person. It should stay, and be the single LLM pass of part 0.

Phases 4, 5 and 6 move after collection. Once they are downstream of an answer rather
than upstream of one, there is no longer a reason for three documents where one brief
would do.

Add the collection step, and size it to the project. `$ak meanings` is already the
right shape: the machine enumerates the blanks, ranks them by `write_profile` and
reference count, a person fills them, and nothing is ever proposed. At A05's 1,176
subjects that shape has to be a process. On a smaller application it does not.

What survives a deep pass over the evidence that is actually supplied - VBA, form and
report definitions, schema, saved SQL, file samples, screenshots - is a short residue,
and a short residue is a numbered list of exceptions rather than a stage. Ask because
a named decision is blocked, not to fill a section. That ordering - evidence first,
questions only for what evidence cannot settle - is what keeps the question set closed
and the brief from growing past what someone actually answered.

**Landed so far.**

`5ba6d60` - phase 1 section 2 stopped asking for a second copy of the DataCatalogue;
the per-table table and the per-table "meaning not established" list are gone, the
counts carry where they were read from, and section 3 keeps the meaning. Drafting it
reintroduced the defect two sections away first, which is worth knowing about this
kind of edit.

`3d606ce` - phase 2 section 1.1 and section 5.2 the same way, against the
ScreenCatalogue. Section 1.2 did **not** move: entry points are an interpretation the
catalogue does not make, so the plan above was wrong to treat all of phase 2 as
duplication, and the seeder that reads 1.2 needs no re-pointing at all.

`a378aee` - that seeder could not read the shipped phase 2 template in the first
place, which is what looking for the re-pointing found. `50ec38b` - the ScreenCatalogue
wrote ten cells under a nine-column header, found the same way. Both had no test
asserting the shape of what they produced.

`6749f3a` - the three derived outputs no longer hang off phase 4.
`E2ETrace` names the TraceabilityMatrix and the Evidence register, `BoundaryMap` names
the LogicCatalogue's boundary section; the PPTX keeps phase 6, which a presentation
genuinely renders. This is the ordering rule this entry had to be corrected for
missing, discharged before the phases move rather than after.

`cbd1afb` - `DOCUMENT` and `INTERVIEW` have anchor forms, the two directories they
need are declared and wired into the group envelope, and the rule is stated where the
forms are: an answer only in somebody's memory has no anchor and cannot pass G1.

`7ac931a` - the collection step reaches screens. It had covered tables and columns;
`ScreenCatalogue`'s purpose column was a literal, so it asserted a gap rather than
reporting one and could not have changed if anybody answered it. Ranked the same way -
by what opens it, how many events it carries - and EC-05 written into the note of any
screen nothing opens.

`c501268` - phases 4, 5 and 6 are requestable rather than assumed, declared in
`outputs.phases` and defaulting to requested. A declined phase carries `NOT_REQUESTED`
for the whole run; the wave graph is untouched, because optionality belongs in run
state the way `presentation_pptx`'s does. This makes the demotion possible without
performing it: the default is deliberately unchanged, and choosing it is not a
maintenance decision. It also turned up [[A20]] - `NOT_APPLICABLE` is ranked and
produced by nothing - which is the status this work would have borrowed.

`55c4a02` - the collection step reaches boundary files, which was the last subject
kind this entry named that a bundle can enumerate. The boundary table had no column for
what a file is *for* at all: it carried the path, the direction and the declared format,
and nothing about who sends it, how often, or what happens when it does not arrive.

Linked tables are deliberately not in that section. A linked table is a table and
already carries a `tables:` entry - the fixture's `元受注データ` note reads "linked, so it
lives in another file" - so a second question would be the duplication this whole entry
exists to remove. Its row in the boundary table reads the answer from `tables:` instead.
Checked against the fixture before deciding, not reasoned about.

Phase 3 is untouched and stays that way: it is the one phase whose required class
supports its characteristic claim.

**What the collection step still does not reach.** Boundary files are enumerable from
`interfaces/linked-tables.json` and `interfaces/file-interfaces.json` and are the next
section. Workflows are not enumerable at all: a workflow is a phase 4 construct,
reconstructed rather than extracted, so there is nothing for a worklist to write a
blank against. This entry asked for all three as if they were the same kind of subject
and two of them are; the third needs a different mechanism, and naming which is the
useful half of finding out.

**What this does not settle.**

*The anchor - settled by `cbd1afb`, and this entry had it half wrong.* The concern
was right: `TRACEBACK_GATES.md` had a form for twelve evidence types and none for
`DOCUMENT` or `INTERVIEW`, which EC-01 makes the only two that can carry a claim about
meaning - so G1 did check coverage by an anchor that the best-sourced claims had no way
to produce. The stated reason was wrong. An answer does not lack a line number for want
of a format; `schemas/evidence.schema.json` has carried `source_type: INTERVIEW`,
`evidence_class: INTERVIEW` and an `attribution` object all along, with an `allOf`
making `person` and `recorded_on` mandatory. The register was ahead of the gate spec.
What was missing was the row, the mention of `attribution` in the field table, and any
directory for either class to live in - `PROJECT_CONFIG.md` declared CODE, UI and
OUTPUT and nowhere to put a recorded answer.

*Who answered.* `contracts/meanings.py` requires a `source`, but nothing distinguishes
the person who knows from the person who typed. A developer answering a MEANING
question is INFERRED, not INTERVIEW, and the difference is invisible in the file.
A18 settled the neighbouring question - which classes may carry a meaning at all -
and narrowed this one rather than answering it: with `OPERATOR_DECLARATION` gone,
every meaning now claims to be a DOCUMENT or an INTERVIEW, and an INTERVIEW asserts
that a named person said it on a named date. Nothing checks that the named person is
the one who knew.

*The blast radius, corrected the same day.* This entry first said three places read
phase output, and that phases 4 and 6 could be demoted today without touching any of
them. That was wrong, and wrong in the direction that breaks things.
`output-contract.yaml`'s `derived_outputs` is a fourth: `E2ETrace.html` requires
`Phase4`, `BoundaryMap.html` requires `Phase1` and `Phase4`, and the PPTX requires
both of those plus `Phase6`. The cross-screen view is not missing from this kit - it
exists, and it hangs off the two phases this entry proposes to move. Demoting them
without re-pointing those prerequisites orphans all three artifacts silently.

The four, then: `MASTER_WORKFLOW.md`'s pre-flight check on `phase_gates` for
phase2/phase4/phase6; `scan_phase2_inventory.py` reading phase 2 section 1 to seed
the registry; `LEGACY_EVIDENCE.md` 6.1's enriched-tier table; and the three
`derived_outputs` prerequisites. Still bounded and still nameable, but the
prerequisites have to move with the phases rather than be left pointing at them.

*Whether those artifacts were ever readable.* Recorded from the operator, on the
previous project: a boundary map and an E2E trace were produced, and the system still
could not be understood from them, because the scope was too large to hold. That is
evidence for this entry rather than against it - the defect was volume, not a missing
artifact - but it also means re-pointing a prerequisite is not by itself an
improvement. Nothing here measures whether a cross-screen artifact gets read at a
scale where it could be.

Found by asking where each phase document's content is read, rather than whether it
was published - the question the gates do not ask, and the same blind spot as A13.

### A15 - an imported export's completeness is never checked, only its integrity

**Observed 2026-09-04, on A05.** The imported-sources adapter verifies every file
against the SHA-256 the export manifest declares, and verifies the manifest against
the source database's own digest. All of it passed. The definition text was still
materially incomplete: `メインメニュー` arrived with 21 of its 45 procedures, 45 of its
114 control blocks and 1,642 of its 4,886 lines.

Integrity answers "is this the file the exporter wrote". Nothing answers "did the
exporter write the whole object". Ten errata followed from the gap - `E-14` to `E-18`,
`E-23` - and the largest was a third of the reachability figure.

**What a check could compare.** The managed route reads the object inventory from DAO,
so for a database acquired both ways the two routes' object lists can be reconciled -
counts matched here, which is why the incompleteness survived, so a count check alone
is not enough. Per-object signals that would have caught it: a form's `Begin Form`
block count against its control count, a module's `Attribute VB_Name` against the
procedures the same file declares, and - most simply - a definition text that ends
mid-object. `メインメニュー` ended on a complete `End Sub`, so even that would not have
fired here. The honest version of this entry is that **the check is not obvious**, and
that the fallback until one exists is to re-export and diff, which is what found it.

**Changed 2026-09-07, not closed.** `$ak completeness` records each object's
definition-text shape - lines, `Begin`/`End` blocks, procedures - into
`.ak/extracted/object-shapes.json`, and compares it against the last record and
against the other acquisition route. It does not claim to be the missing check, and
`contracts/export_completeness.py` says so where somebody reading it will see: one
observation of a file cannot establish that the exporter wrote all of it, which is
exactly why A05 got through. What changed is that the diff which found this now
happens without anybody deciding to do it - the two routes' readings of `メインメニュー`
sat in one workspace the whole time - and that a first export, which can be compared
with nothing, leaves something for the second to disagree with. Disagreement is
reported in both directions: A05's correction arrived as a *rise*, so a rule watching
only for drops would have been silent at the moment the evidence appeared.

**Run on A05 the same day, and it reproduces this entry's numbers unaided.** 207
objects measured, 123 of them acquired by both routes, 71 cross-route disagreements.
Among them, verbatim:

    ROUTES  WINDOWS11_45D0FDDD:form:メインメニュー: procedure(s): 21 then, 45 now
    ROUTES  WINDOWS11_45D0FDDD:form:メインメニュー: line(s): 1642 then, 4886 now

21 of 45 and 1,642 of 4,886 are the figures at the top of this entry, arrived at by
hand. The staging copy is still the first, incomplete export - 91,119 bytes, 1,642
lines, ending on a clean `End Sub` - and the corrected one has been in the bundle
since 2026-09-04. Both sat in the workspace the whole time. That is the part worth
keeping: the evidence was never missing, only uncompared.

One prediction in this entry is wrong, in the useful direction. It says a definition
ending mid-object would not have fired, and that is right - the file ends on a complete
`End Sub`. But **block balance does fire**: content was lost from the middle, not the
end, so 27 staging objects report more `Begin` than `End`, `メインメニュー` among them at
77 against 68. The heuristic dismissed as useless catches this after all, because it
asks about the whole file rather than its last line.

**Changed `2026-09-08 by `acca7d5``: the figure now travels with the corpus.** The 2026-09-07 note
below says a completeness check that only ever runs at import would not have helped the
consumer trace, and that is what was still true: `object-shapes.json` was written by
`$ak completeness` and read by nothing but its own tests. So a reader tracing a screen's
consumers got the same silence as before, with the measurement sitting in the workspace
unopened - the same shape as the two readings of `メインメニュー` that sat there all along.

`ScreenCatalogue` now opens with one sentence about it and carries a `Definition text`
column per object. Three answers: a size when both routes agree, the imbalance or the
disagreement when they do not, and `_not extracted_` when nothing was measured. A
workspace where `$ak completeness` was never run says so in the headline rather than
reading like a clean one, which is the distinction the trace needed and did not have.

Closing this still wants the case it was written for - a fresh re-export imported and
the difference named before a person looks - rather than the historical one it has just
re-derived.

Writing it also cost the check its own near-miss, which belongs here because it is the
same class of defect as the one being fixed: the procedure pattern ended `[A-Za-z0-9_]`
and so counted `Private Sub btn1_Click()` while skipping `Public Function 合計()`. A
completeness check that under-counts procedures in a Japanese application is worse than
none, and it took a test with a Japanese-named function to see it.

**2026-09-07: the truncation produced a wrong answer, not a thin one.** A05's six
inbound text files were traced for their consumers - which screen reads each one -
across the bundle's 87 code objects. The trace found one reference each, all inside
`本番テスト切替`, the production/test switch that cannot run, and none at all for two
of the files. Read at face value that says no screen imports any of them.

The real answer is that a single screen does: `メインメニュー`, through two buttons,
`取り込み_Click` requiring `Order.txt`, `Dpshohin.csv` and `Dptenpo.csv`, and
`取り込み幸松_Click` requiring `幸松受注.csv`, `２１受注.csv`, `２１商品.csv` and
`Dptenpo.csv`. Both handlers begin past line 4,000 of a form the staging copy cut at
1,642, so both were invisible. Re-running the same trace over `input/exports/` and the
staging tree together reached 336 definitions and found them immediately.

Two things this sharpens. First, the cost is not proportional to the fraction lost: a
consumer trace returns *absence*, and absence from an incomplete corpus is
indistinguishable from absence from a complete one - the reader has no signal that
anything is missing. Second, the bundle carries **no** form definition text at all
(`ui/forms/` holds only `inventory.json`), so any analysis reaching for form bodies is
already outside the bundle and into `input/exports/`, where nothing has checked
completeness. A completeness check that only ever runs at import would not have helped
the trace; the figure needs to travel with the corpus so a later reader sees it.

### A16 - a bundle's identity ignores the code that assembled it

**Observed 2026-09-04.** The bundle directory name and `bundle_id` derive from the
source digests alone. Fixing a defect in `bundle_assembly` and re-running therefore
produced the same name with different content, and `_publish_bundle` refused it as
`BUNDLE_PATH_CONFLICT` - a message that reads as tampering when the cause was the
kit's own code changing. Worked around by moving the previous bundle aside three
times in one session.

The identity should include the assembly's own version, so a re-assembly of the same
sources by different code is a different bundle and both can be kept. That also makes
"which code produced this bundle" answerable from the bundle, which it currently is
not.

**Changed 2026-09-07, not closed.** `assembly_version` is in the identity, computed as
a digest of `bundle_assembly.py` rather than declared: a version somebody has to
remember to bump is wrong exactly when it matters, because the defect being fixed is
always the one that changed the output. A comment-only edit therefore also yields a new
id, which wastes a directory - the cheaper of the two mistakes by a wide margin.
`provenance.json` states it too, since a digest cannot be read back out of an id and
"was this built before or after the deduplication fix" is a real question about a
bundle nobody watched being built. `BUNDLE_PATH_CONFLICT` now means what it always
sounded like: both causes the kit knows about are in the identity, so what is left is
something outside the kit writing into a published bundle. Closing this wants the
re-assembly that used to fail.

### A13 - nothing checks the checkers against the contracts they enforce

**Observed 2026-09-03, publishing the first A05 Phase 3.** Three defects, all of the
same kind, all found by *using* the apparatus on a document it had never seen:

- `validate_phase_conformance` carried a hand-written copy of the identifier
  namespaces listing nine; `identifier-scheme.yaml` declares fifteen. `RA-`, `RW-`,
  `RS-` and `Q` were missing, so Phase 3's eight risks and four questions were
  invisible to the check whose entire job is resolving identifiers.
- Its dangling report printed six entries with no count. The real number was 26.
- `advance_run` still named `gate_graph_phase2` in its readiness map after the
  Graphify waves were deleted from `orchestration/waves.json`. A dict lookup that
  misses is silent, so Phase 2 could no longer be marked READY and nothing said so.

Each is now closed - the finder table is tested against the scheme, counts are printed
before the sample, and `test_advance_run.py` asserts every wave name in the
orchestration code is a wave the sequence declares. **The general case is open.** The
kit verifies documents against contracts; nothing verifies that a checker still
enforces the contract it claims to, or that orchestration code still names steps the
orchestration data declares. Every such drift so far has been silent, and every one
was found by a person running the thing end to end.

The first attempt at a fix made it worse and is worth recording: deriving the finder
patterns from the scheme's own patterns removed the drift and introduced a false
negative, because finding an identifier in prose and judging its shape are two jobs.
A finder as strict as the scheme makes a malformed identifier invisible rather than
faulted, and it failed the reference set, whose Phase 3 writes `BR-M01`. The split -
permissive finder, scheme as validator, in the apparatus group - is the resolution.

### A14 - a narrative was the only deliverable, so enumeration had nowhere to live

**Observed 2026-09-03, on a completeness review the user asked for.** Counted against
the bundle, the published narratives named 20 of 118 tables, 4 of 328 distinct column
names, 22 of 51 forms and 5 of 77 queries. Every aggregate count was correct; almost
nothing counted was named.

Not a writing failure. The contract declared six phase documents and nothing else, and
a narrative carrying 1,055 columns stops being one. The reference set solves it with a
separate catalogue - `A01_Table_Definitions.md`, 83 KB - which is why its Phase 1
narrative is the shortest of its six.

Closed by `$ak catalogues`: three generated catalogues declared in the output contract,
enumeration at 100%, and unfillable columns present and marked so a missing input costs
one cell per row. Generating the first one found `E-07` (37 unreferenced objects
published, 26 actual) and `E-08` within minutes.

**What stays open** is the same as A13: nothing checks that a narrative's aggregate
figure agrees with the catalogue's count of the same thing. `E-07` was a published
figure contradicting a derivable one, and only a person comparing them noticed. A check
that reconciles the two is writable and is not written.

### A13a - the same shape again, in the register instead of the checker

**Observed 2026-09-03, migrating the A05 workspace to the current layout.** The move
relocated every acquired file and rewrote the manifest and the ignore files. It did not
touch the evidence register, so **66 of 67 items cited a path that no longer existed**.

`$ak conformance --strict` passed. `$ak citations` passed. The whole suite passed. All
of them read the register against the documents and none against the filesystem, so a
register in which every path was wrong looked exactly like one in which every path was
right.

Closed for this case: `$ak citations` now resolves each cited `source_path` under the
workspace, the migration repoints paths as part of the move, and its tests assert
against the filesystem rather than the rewritten string. Filed under A13 because it is
the same defect class - apparatus verified against itself - and because closing three
instances by hand is not the same as having a way to find the fourth.

It also exposed one that predated the migration: fifteen Phase 3 items cited
`.../fresh-01/modules/...` where the extractor writes to `vba/`. That directory never
existed in either layout, so those citations had never resolved from the moment they
were written.

### A13b - the register was schema-invalid, and the rule set was decorative

**Observed 2026-09-04, on A05.** Two more instances of A13, found the same way -
by using the apparatus rather than by testing it.

The evidence register carried **fifteen items whose `source_type` was an evidence
class** - `DOCUMENT`, `UI_DEFINITION`, `OPERATOR_DECLARATION` - none of them one of
the twelve media `evidence.schema.json` permits. `validate_structure.py` checks that
the schema file exists; nothing had ever validated a register against it.

Worse: **none of 113 items stated `evidence_class` or `claim_kind`**, which are the
two fields rules EC-01 to EC-06 are written against. The rules were prose an analyst
could follow or not, and no run had ever been checked against them. Populating both
fields and evaluating EC-01 for the first time found three violations, one of which -
a BEHAVIOUR conclusion drawn from a screenshot - was a published finding.

Closed for these cases: `$ak conformance` now validates the register against its
schema (`evidence_register_conforms`), evaluates EC-01
(`evidence_class_supports_claim`), and reports how many items state no class
(`evidence_classes_stated`). All three are apparatus checks, so the A01 reference is
not required to pass them. Filed under A13 for the same reason A13a is: three more
instances closed by hand is still not a way to find the fourth.

It also exposed a gap in the taxonomy itself. Three A05 findings - which backend
paths resolve, which drives are mapped, whether two files on disk are the same file -
had no class to sit in. Added `ENVIRONMENT`, with the two cautions that make it
different from the other nine: it goes stale when a share is remapped, and it
describes one deployment rather than the application.

### A12 - a scraped identifier register makes its own check vacuous

**Observed 2026-09-03, republishing A05 Phase 1 under the 2.9.0 contract.** The
republished Phase 1 allocated `Q3`, `Q4` and `Q5` to the drive mapping, the inbound
samples and the ＢＫ retention question. All three ids were already allocated by
`A05_QuestionList.md`, earlier in the same run, to *different* questions. Rule ID-03
says an identifier is allocated once and never reused; this reused three.

`$ak conformance --strict` passed throughout, and could not have done otherwise.
`A05_Identifiers.json` was generated by scraping the identifiers out of the published
documents, so the register contained exactly what the documents contained and
`identifiers_resolve` can never fail. A register derived from its own subject checks
nothing.

Two things follow, and only the first is in reach:

- **The register must be written at allocation time, by the phase that allocates**,
  not reconstructed afterwards. Then a second allocation of a live id is a collision
  the writer sees, and `identifiers_resolve` becomes a real check.
- **Semantic drift is not mechanically checkable.** Even an allocation-time register
  would not catch `Q3` being *reused for a different question* if the writer intended
  it; what it catches is the accident. A human reading the question list is what
  caught this one, and the honest position is to say so rather than add a check that
  appears to cover it.

Recorded as E-05 in the A05 errata register, and the three citations corrected to the
ids that already mean those things: `Q3` inbound samples, `Q6` drive mapping, `Q9`
ＢＫ retention.

### A11 - nothing verified that an embedded ActiveX control can actually load

**Observed 2026-08-26, A05 frontend.** Eight reports embed
`Class = "BARCODE.BarCodeCtrl.1"`, three of them reachable from the picking-list
launchers that produce the application's main output, and the extraction receipt said
nothing about whether that control was usable. `project_context.references` reports the VBA reference list, and a reference
resolves through a different registry key than an embedded control does, so a clean
reference list is not evidence that a form will open.

`extract_access.ps1` now collects every `Class = "<ProgID>"` its own exported
definitions contain and resolves each one from the PowerShell host that drives
Access. That host's bitness matches the registered Access, so its registry reads go
through the same WOW64 redirection Access uses - which is the point: a control
registered into the other view is invisible from here in exactly the way it is
invisible to Access. The receipt records ProgID, CLSID, server path, whether the
server file exists, and whether the type library is registered; an unresolvable
class raises a warning naming the object that cannot load.

**What running it established, against the hypothesis that motivated it.** The
barcode control resolves completely from the 32-bit host - `registered: true`,
`type_lib_registered: true`, `server_exists: true` - and
`New-Object -ComObject BARCODE.BarCodeCtrl.1` in that host returns a live object. So
the control is not the cause of the `Error in loading DLL` dialog an operator sees
when opening a form, and the earlier reading of this entry was wrong. It was based
on querying `HKLM\SOFTWARE\WOW6432Node\Classes` from a 64-bit shell, which is the
wrong place twice over: ProgID keys under HKCR are shared between views rather than
redirected, and the redirected ones land under `HKLM\SOFTWARE\Classes\Wow6432Node`,
not under `HKLM\SOFTWARE\WOW6432Node\Classes`.

A third error, this one in the phase output rather than the check: Phase 1 and the
first draft of Phase 2 both read the eight embeddings as "all eight are
ピッキングリスト variants, so one control gates the entire printing path". Recounting
by name found two `バーコード一覧` reports and a `レポート1` among them, only three of
the eight reachable at all, and four of the seven reachable picking-list variants
carrying no barcode control. The count was right and the description of what had been
counted was invented. Both documents corrected; `A05-P2-INVENTORY-025` records it.

The check also caught a defect in its own first implementation: SaveAsText writes
`OLEClass ="<localized display name>"` beside the real `Class ="<ProgID>"`, and the
pattern matched both, so a caption - `Microsoft ﾊﾞｰｺｰﾄﾞ ｺﾝﾄﾛｰﾙ` - was reported as an
unloadable control. Fixed with a preceding-letter guard.

**Still unexplained:** what raises `Error in loading DLL` when an operator opens a
form. Disproved so far: elevation, snapshot location, write permission, Compact &
Repair, the VBIDE reference on the compacted copy, and now the barcode control. The
next datum that would settle it is which form was open when the dialog appeared -
its definition names everything it loads, and every candidate above can be checked
against that one object rather than against the application as a whole.

---

## Closed

Closed entries name the commit that closed them and the run that proved it.

- **A directory the kit told an operator to record decisions in was read by nothing, and
  the class it named did not fit** (A38)
  - `input.README.md` and `evidence-layout.yaml` advertised `input/decisions/` as holding
  `OPERATOR_DECLARATION`, `DOCUMENT` and `INTERVIEW`, and `init` created it. Nothing
  collected it: `decisions` sat in `normalize_documents.FORBIDDEN_PARTS` beside secrets
  and credentials, `CLASS_LOCATIONS` named only `decisions/interviews` - a pre-2.10 path -
  and so `supplied_inventory` excluded it. A06 held 55 supplied evidence files and not one
  was a decision. The only readers were two hard-coded filenames, `glossary.yaml` and
  `meanings.yaml`.

  And no class fitted a scope decision even if it had been collected.
  `OPERATOR_DECLARATION` says of itself that it is *"a statement the operator makes in the
  manifest about the project itself"*, `typical_locations: [manifest.lock.yaml]`,
  `cannot_support: [... INTENT]`. Second appearance of one hole: the first was change
  requests, which carry intent about the **new** system. A scope decision and a change
  request are the same shape - a person stating what the replacement will be, inside a
  contract built to judge statements about the thing being replaced.

  Closed by naming that shape instead of stretching a class to cover it. New claim kind
  **SCOPE** ("what the replacement will and will not include, and on whose authority"),
  new class **TARGET_INTENT**, and rule **EC-07**: a SCOPE claim requires TARGET_INTENT,
  and TARGET_INTENT carries nothing else. `cannot_support` lists all six legacy claim
  kinds, which is the whole of the discipline - a customer dropping a screen has said
  nothing about what that screen does. A record that states both is two items, and the
  legacy half needs DOCUMENT or INTERVIEW like any other.

  **Not** by opening `decisions/`. That directory holds the two YAML files the kit writes
  for a person to edit and reads back by name; normalizing them would report DOCUMENT
  evidence for a glossary, which is A29 arriving through the repair for A38. Scope records
  get `input/target-intent/`, collected because being there is what declares them, with a
  guide `init` places for the same reason A29's interviews guide exists.

  Phase 6 degrades without it - "the roadmap covers everything the legacy application
  does, so a project that has already dropped screens reads as though it had not" - and no
  phase requires it, since a project that changes nothing must not be blocked.

  Wiring it surfaced two more defects, both fixed here. **EC-07 was enforced by half**:
  `validate_phase_conformance` tested only each class's explicit `cannot_support` list, so
  a claim kind a class merely omits passed - `DOCUMENT` carrying a `SCOPE` claim was
  clean. The function was also still named `_ec01_violations` while enforcing three rules.
  And **A43**, the kit's own guide reaching the corpus.

  Proven on A06: `A06_Scope.md` moved to `input/target-intent/`, supplied evidence 55 ->
  57, `TARGET_INTENT` observed present, the record `NORMALIZED` into the corpus and its
  `README.md` `EXCLUDED_NOT_EVIDENCE`. All seven class/kind combinations answer with the
  rule that applies. Three mutations - dropping the collection, dropping the guide
  exclusion, restoring the half-enforcement - each fail a different test.

  The first record it met produced nothing, twice over, and both are the rule working.
  The operator's statement about why the numbered links are dead is a USAGE claim about
  the legacy application, not a scope decision, so EC-07 sent it to `interviews/` rather
  than here - and the operator then withdrew it, so no record exists at all. **The 153
  auto-numbered links therefore carry no usage claim**, which is the correct state: EC-05
  says absence of a reference is unreachability and not disuse, and there is now nobody
  on record saying these links are dead. Phase 1 reports them as measured and their usage
  as not established, and the question goes to whoever can answer it.

  Nothing measured depends on the withdrawal. That 153 links are `<source table>` +
  digits, that a link named exactly the source exists and resolves, and that no
  definition references any of them, are SCHEMA and CODE facts and stand on their own.

- **An inventory of object names satisfied the class defined as their definitions** (A36)
  - `evidence-classes.yaml` defines what Phase 2 requires in one sentence: *"UI_DEFINITION
  means: SaveAsText form and report definitions: record sources, bound fields, event
  procedures, embedded controls."* A06's bundle carried **38 form names, no text and no
  `source_paths`** - the run declared `skip_object_export: true`, which is the normal way
  a frontend whose startup code hangs an unattended run is acquired. `$ak derive` said
  the same from the other end: *distilled 0 UI objects*.

  Readiness reported **phase2 READY**, because `CLASS_FROM_CAPABILITY` mapped both
  `access_object_inventory` and `ui_object_inventory` onto the class. Those prove objects
  **exist**; the class is defined as their **definitions**. A26's and A34's shape a third
  time, and the sharpest, because the sentence and the mapping that contradicts it live
  in the same repository.

  Fixed by the route the sentence already implies: a new `ui_definition_text` capability
  that both adapters emit only when a ui row actually carries text, mapped to
  `UI_DEFINITION`; the two name capabilities keep existing and the profile rules keep
  requiring them, because "the objects are there" is a real and different fact.

  **Two further defects fell out of it, and neither could have been found any other
  way.**

  The first is why nobody had noticed. `phase_evidence` builds the remedy with the
  exporter's path resolved for the install in use - the right answer to *"where is that
  file after I install the plugin"* - and emits it **only when the capability is
  missing**. With a name inventory answering, `$ak phase requirements --phase 2` returned
  `missing: []`, `status: READY`, and never mentioned the exporter. The defect hid its
  own cure.

  The second is that the cure was wrong. Following it verbatim fails: it named the Sub
  `ExportAll`, which does not exist - it is `ExportAccessObjects` - and all three of its
  paths still said `sources/`, which 2.10.0 renamed to `input/`. Corrected, with the
  SHIFT-to-bypass-startup step and the dated-folder rule the tool itself requires.

  And once the class map was right, the remedy still did not print: it is rendered per
  entry in `missing`, which is the *capability* half, and after the fix UI_DEFINITION
  blocks while both name capabilities stay satisfied - so `missing` is empty. A
  `CLASS_SUPPLY_ROUTE` map now renders it for a blocking class too, and deliberately
  covers only classes whose remedy is a command: DOCUMENT, INTERVIEW, SCREENSHOT,
  SAMPLE_DATA and OUTPUT_SAMPLE are absent because their remedy is a person supplying a
  file, which no command can perform.

  **Proven on two real A06 bundles acquired an hour apart**, which is the pair the fix
  exists to tell apart:

        without the export   UI_DEFINITION absent, phase2 BLOCKED,
                             blocking: ["UI_DEFINITION"], and the exporter's absolute
                             path printed with the corrected commands
        with the export      UI_DEFINITION from capability:ui_definition_text,
                             phase2 READY

  Before the fix the first of those reported READY. And the export it asks for is what
  took `$ak derive` from 0 UI objects to 51, and `ScreenCatalogue` from 38 bare names to
  record sources and bound fields - `商品情報画面サブ` binding
  `商品情報.通路, 商品情報.棚, 商品情報.段, 商品情報.番号`, which are precisely the
  columns this project's change requests rename.

- **An error handler replaced 154 findings with its own error** (A37)
  - Reported by an operator reading the first manual export of A06: 154 of the
  frontend's 188 tables skipped, every one of them saying

        For loop not initialized

  which reads as a fault in the exporter. It is not. It is VBA's Err 92, raised by the
  exporter's own `Next` statement, overwriting the real message before anything read it.

  `TableSchemaJson` runs under `On Error Resume Next`. For a table whose linked target
  is unreachable, `For Each fld In td.Fields` throws - and with errors resumed the loop
  never initialises, execution reaches `Next` anyway, and `Next` raises Err 92. By the
  time the handler at the bottom reads `Err.Description`, the message it wants is gone.

  The comment above that handler shows the author knew the case exactly: *"A table
  linked to a missing external file throws when its fields are read. Keep the identity
  and the link target: an unreachable interface is boundary evidence."* The intent was
  right and the mechanism destroyed it. A32's shape in a second language.

  **What the substitution costs is the whole point.** Correlating each table with its
  link target showed the pattern is perfect - all 34 that read have a reachable target,
  all 154 that failed have one that does not exist on this host:

        86  L:\新物流支援\常温\常温品物流支援data.mdb
        48  L:\新物流支援\常温\常温物流支援WIN10対応\...2003data2003.mdb
        17  the two 累積 files at those paths
         3  a UNC path and a developer's Windows XP desktop

  So `For loop not initialized` reads as *"this tool is broken"*, where
  `'...常温品物流支援data.mdb' is not a valid path` reads as *"154 stale links point at
  a backend that no longer exists"* - which is a finding about the application, and one
  of the more consequential ones A06 has produced. The runtime extractor reported it
  correctly on the same databases, which is how the real message was recoverable at all.

  Fixed by provoking the error where it can be caught: `td.Fields.Count` before either
  loop, captured immediately, with both loops skipped when it throws. The handler at the
  bottom no longer overwrites a message it did not produce.

  **Unproven, and stated as such.** VBA cannot be exercised from the test suite, so this
  is correct by reading and by the structure of the failure, not by a run. It is proven
  by the next export of a database with an unreachable link - the same standard A21 was
  shipped under and closed by.

- **The most valuable evidence in the workspace was visible only as "some files exist"** (A35)
  - INTERVIEW is the one class nothing in this kit can produce, and five of six phases
  name it in what they lose without it (A19). A project keeping a register of its
  questions is therefore holding the best evidence it has, and until now the kit could
  see that `input/interviews/` was non-empty and nothing more.

  `$ak interviews` reads the two shapes a Notion "Markdown & CSV" export produces - one
  CSV row per question, and one `.md` per page carrying an H1, a `Key: value` property
  block, then the conversation - matched on the `ID` both carry.

  **What it is for is the disagreement, and there was one on the first real register.**
  A06's ID 6 carries `Status: Answered`, `Respondent: <a named person>` and
  `Answer date: 2026/08/30`, and its page holds the question, a screenshot, and no
  answer. It is not a closed question, the register is the only thing saying it is, and
  nothing else in the workspace could have told anybody. ID 5 is `In Progress` with
  three respondents named. And all five rows leave `機能・画面` empty, so not one
  recorded answer can be tied to a screen - which is worth saying precisely because the
  register already has the column.

  **A24's lesson applied rather than repeated.** `$ak samples` found a real
  contradiction on A05 and left it in terminal output where no document could state it
  and no citation could reach it. This writes `.ak/extracted/interview-register.json`
  and `ScreenCatalogue` reads it, saying **not measured** when it is absent - because a
  screen with no recorded answer over an unread register cannot be told from one over a
  register that was read. A06's published catalogue now opens with the sentence.

  Three decisions worth naming, each made after getting it wrong first:

  - an answer is a **dated** marker in full-width brackets, not any marker. Japanese
    prose uses them for headings and this register does: Q&A 5 opens with
    `【質問1：インポートファイルの文字コードについて】`. Counting that would have
    reported the one genuinely open question as closed - the exact error the check
    exists to catch, made by the check;
  - columns are matched **by name**, because the same Notion database exports twice with
    the columns in two different orders (`X.csv` and `X_all.csv` differ on A06), so a
    position-mapped reader is right about one file and silently wrong about the other;
  - a page is recognised **by shape** - a property block carrying an ID - not by
    filename, so the guide `init` writes (A29) is skipped without a rule that breaks the
    moment somebody names a real answer `README.md`. And the missing-screen note is one
    line naming every id rather than one line each: five identical lines drowned the two
    findings that were about a specific question, which is the failure a report has
    instead of a crash.

  The nine undocumented verbs were added to both command tables in the same pass. `ak.py`
  had ~25 and `SKILL.md` listed 14 - so `meanings` and `catalogues`, the two A19 and A14
  call the most important, were invisible to an agent reading the skill it runs from.

- **The bundle recorded four of fifty-four supplied evidence files, and none of them in its identity** (A33)
  - An operator supplied 54 files across the five evidence-class directories; the sealed
  bundle recorded **four**, and two of those were in the wrong class. `screenshots` and
  `reports` recorded zero against fourteen files each, and `interviews` had no section
  at all. The four it did record were the artifacts `init --source` happened to write
  into the manifest.

  Its own `phase-readiness.json`, written by the same run into the same bundle, reported
  five classes present - because `observe` reads the directories directly. So the bundle
  and its readiness disagreed about the same evidence, and the disagreement favoured the
  readiness: a phase was told it had screenshots and a reader of the bundle could not
  find one.

  Two inventories now, and the separation is the decision rather than a tidying.
  `evidence-sources/` keeps the four declared buckets, which are a contract the adapters
  write into - `adapters/base.py` and two adapter modules append to them and both bundle
  schemas require exactly those keys. `supplied-evidence/inventory.json` is its own
  top-level section, because nothing produces it but a person putting a file somewhere,
  and collapsing the two would lose the distinction between evidence somebody declared
  and evidence somebody dropped - which is what `OPERATOR_DECLARATION` marks everywhere
  else in this contract. It is built from `CLASS_LOCATIONS` and the same exclusion rule
  `observe` uses, so the two readers of that map cannot drift again.

  A digest of it joins the identity, so a different evidence set is a different bundle.

  **Writing that turned up the reason a term can be added to the identity and do
  nothing.** `_canonical_identity` returns an explicit mapping of known keys, so
  `supplied_evidence` was silently dropped, the id did not move, and the only symptom
  arrived two runs later as a path conflict. A leading underscore stays the way to mark
  machine noise that must not affect an address - `_absolute_path`, `_generated_at`, and
  a test asserts they do not - and every other undeclared key is now an error at the
  point of the mistake. A28's fix had worked only because it changed the value of an
  existing key rather than adding one.

  The conflict message was improved in the same pass, for the reason A28 recorded and
  this work then paid for: it named nothing, and two bundles were on disk. It names the
  bundle and the files that differ now, and that is what found A34 an hour later.

  **Proven on A06:** 54 records in the inventory across five classes, bundle VALID, and
  removing one screenshot produces a different bundle id with no conflict where the same
  change previously produced a conflict and no new bundle. Idempotence across two runs of
  an unchanged workspace could **not** be demonstrated, and that is A34 rather than this:
  the managed extraction itself does not return the same evidence twice.

- **A diagnostic nobody could decode took down the whole run, and a Japanese filename broke the fix beside it** (A32)
  - Both found within an hour of A31 landing, by an operator putting real files in a
  real workspace. `$ak documents` died outright:

        AttributeError: 'NoneType' object has no attribute 'strip'

  Tesseract writes its diagnostics in the host locale, which on the machines this kit
  exists for is cp932. Strict utf-8 decoding raised inside subprocess's own reader
  thread, left `result.stderr` as None, and the next line died on `None.strip()` - so
  one unreadable image lost every other source in the workspace instead of being
  recorded as a gap.

  **This is a bug this repository had already fixed, elsewhere.**
  `adapters/managed_access` records it in its own history: "the adapter decoded the
  child's output as strict utf-8, so cp932 diagnostics from a Japanese-Windows
  PowerShell killed subprocess's reader threads and reduced every failure to a bare
  returncode." The lesson never reached the normalizer, which runs two children of
  its own. Both now decode with `errors="replace"`, and the failure path stays
  defensive about None: a reader thread can fail for reasons that are not encoding,
  and a diagnostic nobody can read is not a reason to lose the name of the file that
  produced it.

  The second half is a defect A31 introduced, and it is the sharper lesson. The
  flattened copy was named `{stem}-ocr.png`, so a Japanese filename put non-ASCII in
  the temp path - and Leptonica, Tesseract's image layer, opens the path with the C
  runtime's narrow API. Every read failed:

        OCR_FAILED: Leptonica Error: image file not found:
          ...Temp\ak-ocr-rgb-7ssxtbng\<mangled>\-ocr.png

  Four of a real workspace's report exports failed that way - `新商品一覧表.png`,
  `新規事業部受注合計表.png`, `日別在庫表.png`, `棚卸表.png` - all of them perfectly
  readable files. The remedy was already written down twice in this package:
  `extract_access.ps1` appends a digest to an altered filename, and bundle filenames
  come from a hash of the logical id. The temp name is a digest now, and the original
  stays in the audit entry where it is actually read.

  Worth saying plainly: A31 was written and reviewed in the same session that fixed
  three defects of the form "the kit destroyed the Japanese name it was handed", and
  it then did exactly that. A rule remembered is not a rule enforced.

- **Installing Tesseract did not make the kit find it, and English-only OCR said nothing about it** (A30)
  - Found by acting on this kit's own advice. A06's scope drawing has no text layer, the
  operator installed Tesseract as told, and `$ak documents` still reported
  `OCR_REQUIRED: Tesseract executable is unavailable` - which reads as "you did not
  install it" to the person who just had. Measured on this host: Tesseract 5.4.0
  present at `C:\Program Files\Tesseract-OCR\tesseract.exe`, absent from `PATH`. The
  UB-Mannheim build is what every Windows instruction points at and its installer does
  not offer to amend `PATH`, so this is the normal outcome rather than a mishap.

  `find_tesseract` now takes `AK_TESSERACT` first, then `PATH`, then the default
  Windows install locations. An operator who names the path has answered the question,
  so a wrong `AK_TESSERACT` fails rather than quietly falling through to a different
  executable than the one they asked for.

  The second half is worse and was found beside it. The language check only refused
  when *neither* `jpn` nor `eng` was present, so a host with `eng` alone - which is
  what the installer gives you unless you tick the box - ran Japanese screenshots
  through an English model. That does not fail. It returns confident nonsense, with
  `parser: tesseract:eng`, no warning and no gap, and the nonsense then reads as
  evidence. Running is still right, because an English source OCRs correctly with
  `eng`; saying nothing was not. A missing `jpn` now always warns, naming the pack.

- **An image that OCR'd to nothing was recorded as a successful normalization** (A31)
  - Two causes, one symptom, found while proving A30. Tesseract returns exit 0 and an
  empty string - not an error, not a partial read - and the corpus recorded
  `NORMALIZED`, a parser and a hash for a file that contributed not one character. The
  only way to notice was to open the corpus and find an empty section.

  The first cause is an alpha channel, which a screenshot saved by almost any Windows
  tool carries. Measured on a real A06 screenshot whose alpha is uniformly opaque, so
  it holds no transparency and changes no pixel - `ImageChops.difference` finds no
  bounding box between the RGBA original and the flattened copy. RGBA reads empty;
  dropped, `startup.png` reads. The PDF route never hit this and is left alone, which
  is measured rather than assumed: it rasterizes with `alpha=False`, and at its
  `Matrix(2, 2)` a real A06 page returned `担当者登録`, `商品情報登録` and
  `商品情報一覧登` correctly.

  The second is that empty output was not reported at all. It is now `OCR_NO_TEXT`,
  which the caller turns into a gap beside every other unread source, plus a per-page
  warning when only some pages come back blank.

  **What was deliberately not done, because doing it would have been worse.** The same
  screenshot declares 96 DPI, Tesseract believes it and gives up; clear the tag and it
  estimates 185 and returns `c 向來 ゅ フ ロ ッ ピ ー` for an entire screen. Upscaling
  three times returns different nonsense. So that choice is not between nothing and
  text - it is between an honest gap and a plausible-looking line of garbage recorded
  as evidence, and the second is the failure this kit exists to prevent. A screen
  capture of Japanese UI text is not an OCR problem to tune; it is a source to
  transcribe beside, which is what `templates/interviews.README.md` already tells an
  operator to do.

  One more thing surfaced from the new status, and it is the same shape as A27. The
  existing scanned-PDF test asserted `OCR_REQUIRED` or `OCR_FAILED` for a blank page,
  and had been passing on every machine here by reading the **absence of an OCR
  engine** rather than the behaviour it names. Install Tesseract and it fails. Its
  real claim is that the source reaches the corpus as a gap rather than being silently
  skipped, and all three statuses say that; `OCR_NO_TEXT` is now in the set, with the
  host-dependence written down instead of relied on.

  `8bae602`, and **proven on A06 2026-09-09:** the corpus goes from 8 files to 19.
  Ten of the fourteen screenshots an operator supplied now contribute text where all
  fourteen previously reached it as successful normalizations of nothing, and the four
  too small to read are named as `OCR_NO_TEXT` rather than silent. The text those ten
  produce is poor - it is material to search, not a transcription to cite - and the
  SCREENSHOT class was already satisfied by the images existing, so no phase moved.

- **A bundle's identity covered the code that assembles it, not what fills it** (A28)
  - A26 changed one call in the acquisition orchestrator and nothing else. Every status
  inside `phase-readiness.json` changed; the digest naming the bundle did not.
  Re-acquiring the same sources was refused as `BUNDLE_PATH_CONFLICT`, whose own
  comment concludes that something outside the kit wrote into a published bundle.
  There was no such writer.

  A16 put `bundle_assembly.py` in the identity for this exact reason and named its
  boundary honestly - "this module and no more". Too narrow by the amount that
  mattered: the orchestrator is neither an adapter nor a schema, and it computes four
  things the bundle stores.

  The identity covers `_IDENTITY_SOURCES` now, with the membership rule written beside
  it - whatever decides bytes that end up inside a published bundle. Listed rather
  than globbed, because hashing a directory would make every unrelated edit produce a
  new bundle from the same evidence, which is the opposite failure. What is absent is
  part of the rule: adapters and schemas state their own versions, and `profiles/
  *.yaml` arrives as `classification_rule_versions`. `evidence-classes.yaml` joins by
  content digest rather than its declared `version`, following this module's own
  argument that a version somebody must remember to bump is wrong exactly when it
  matters - and A13b already found a rule set here whose declared version had gone
  decorative.

  The regression does not assert what the list says; it mutates each member in a
  copied tree and asserts the answer moves, so a member that stops mattering fails.

  `d5342a7`, and **proven on A06 2026-09-09:** re-acquisition produced a new id
  (`a4a8e8bf`, was `21ec8350`), no conflict, and both bundles now sit side by side -
  which is what A16 wanted when it said a re-assembly by different code is a different
  bundle and both should be keepable.

- **The class no command can produce had no shape, and any file at all announced it** (A29)
  - Found by trying to give `input/interviews/` a starting point. INTERVIEW is the one
  class nothing in this kit produces, and `evidence.schema.json` requires a name and a
  date *inside* the file - which a bare directory cannot tell anybody.

  Writing a guide there was not possible: `_has_files` counted every file, so the
  guide would have reported interview evidence present on every freshly initialized
  project and Phases 5 and 6 would have read better than they are. The hazard was
  already live without any guide - a `Thumbs.db` Windows writes while somebody browses
  `input/screenshots/`, or a `.gitkeep` holding an empty directory in version control,
  each announced a whole evidence class and moved a phase's readiness with it.

  A closed set of names, compared lowercase because Windows writes `Thumbs.db` and
  `desktop.ini` in whatever case it feels like. Deliberately not a pattern: a looser
  rule would eventually discard a file somebody meant as evidence, and a missing class
  is reported and argued about where a silently dropped one is not.

  The guide states EC-01 and what five of six phases lose without the class, the two
  fields the schema enforces with an `allOf`, the anchor forms a gate cites, which
  formats are read, and a skeleton to copy. It says plainly that a photograph of a
  whiteboard is fine evidence and a poor citation, and that the answer is to keep the
  image and transcribe beside it. The skeleton ends with a section for questions asked
  and not yet answered - a different state from a question nobody thought to ask, and
  only one of them needs chasing.

  `069285b`, and **measured rather than assumed:** a throwaway workspace with one file
  of each kind in `input/interviews/` reports `.md` NORMALIZED, and both a
  text-layerless `.pdf` and a `.png` OCR_REQUIRED on a host with no Tesseract. After
  `init`, the guide exists and `observe()` still reports INTERVIEW absent.

- **The evidence-class gate ran everywhere except where its answer is kept** (A26)
  - Found on 2026-09-09, on the first acquisition of a second real application (A06,
  a split Access 2003 warehouse system). Its `phase-readiness.json` reported every
  reachable phase `READY` with `reasons: []`, `rule_ids: []`, and
  `_meta.evidence_classes_present: {}` - an empty map on a workspace that had two
  documents in `input/documents`, which `preflight` had already reported as
  `documents: true` in the same session.

  `compute_readiness` takes `package_root` optionally and says so plainly: "without it
  the class half is skipped and behaviour is exactly as before". That default is
  correct for the reason 2.9.0 gave it - an existing caller keeps working. What was
  wrong is which callers took it. `contracts/phase_evidence.py` passes it, so
  `$ak phase requirements` gates properly and A05 duly reported LIMITED with the cost
  of each missing class named. `contracts/acquisition_orchestrator.py` did not, and
  that is the call whose result is written into the bundle as `phase-readiness.json` -
  the file `$ak status`, the run gates, and the modernize pipeline's pre-flight all
  read. So the gate 2.9.0 exists for answered when asked and never where the answer is
  stored.

  This is A15's shape once more, inverted: there the figure was written and never
  read; here it was read on request and never written.

  One line fixes it, and the fixture proves the fix means something: `examples/
  minimal-app` ships no documents at all, and its Phase 5 moved from `LIMITED` to
  `BLOCKED` - which is what `skills/investigate/SKILL.md` and `AUDIT-PLAN.md` both
  already said Phase 5 is without DOCUMENT evidence. The old value was not a second
  opinion; it was the capability half answering alone. `tests/test_cli_acquire.py`
  now asserts the observed classes are present in the bundle, because an empty map is
  the exact signature of the defect.

  **Not fixed here, and stated rather than folded in:** `acquisition_preview.py`
  omits it too. That call is `acquire plan`'s floor-and-ceiling outlook, computed
  before any evidence is acquired, and whether a projection should speak in classes
  is a design question rather than an oversight. It is worth deciding; it is not this
  entry.

  `ae73618`, and **proven on A06 2026-09-09 from the same bytes an hour apart:**
  phase2, phase3 and phase5 moved from READY to LIMITED, each naming what its
  missing class costs - SCREENSHOT for layout and control visibility, SAMPLE_DATA
  and OUTPUT_SAMPLE for every file-format claim, INTERVIEW for what the documents do
  not record. Phase 1 stayed READY, correctly: SCHEMA is what it requires and SCHEMA
  is what the bundle has.

- **Every workspace initialized since 2.10.0 ignored none of what it created** (A27)
  - Found in the same session as A26 and by the same means - running the kit on a real
  application rather than reading it. `templates/app.gitignore` named `sources/`,
  `runs/` and `outputs/`. 2.10.0 renamed those to `input/`, `.ak/runs/` and `output/`,
  and the template was not moved with them, so `sources/access/*.mdb` matched nothing
  and the rule that exists precisely to keep production data out of a repository had
  been inert for two releases.

  Nothing failed, which is why it survived: a rule matching no path looks exactly like
  a rule with nothing to match. The cost was visible immediately on A06, whose
  workspace sits inside the application repository a second developer also pushes to:
  `git status` listed two production Access databases, 64 MB, untracked and not
  ignored, one `git add .` from being pushed.

  Both layouts are now listed, for the same reason the bundle readers accept both -
  upgrading the kit must not strand a run already in progress. Extensions are spelled
  in both cases deliberately: A06's own archive database is named `.MDB`, this kit's
  target population ships both, and a case-sensitive filesystem would have honoured
  only what was written. `.ak/bundles/` is deliberately absent from every rule; it is
  the evidence a later phase cites and belongs in history.

  The regression asserts ignore semantics through real `git`, not the text of the
  file, because the text looked entirely reasonable for two releases.

  `d7023cd`, and **proven on A06 2026-09-09:** after the same rules were written by
  hand into that workspace, `git status --untracked-files=all` in the application
  repository listed 70 files and not one `.mdb` among them, with the sealed bundle
  still listed.

- **An extractor's own notes were counted as objects that could not be read** (A25)
  - `coverage.json` for a clean managed acquisition of A05's backend reported
  `unclassified: failed=2`. Nothing had failed. The two entries were the extractor
  saying what it did - it read the specification tables a link asked for, and the
  object-export tier was skipped because the caller asked for that. Every diagnostic
  travelled one channel, the bundle classified it by its opening word, and a line with
  no marker was counted as evidence that should exist and does not.

  Fixed as a second collection rather than a third prefix, and that is the whole
  decision: a prefix convention puts the burden on whoever writes the next diagnostic,
  and its default is "failure". The rule the two channels encode is in
  `access-extraction.schema.json` and at the declaration in `extract_access.ps1`:

      warnings  something a person must act on, whether the fault is the kit's - a
                table that would not read - or the application's - an ActiveX control
                that cannot load, which is a finding and not noise
      notes     what this run chose to do, so a reader can weigh the evidence it made

  Four of the extractor's twenty diagnostics moved: the two above, plus the two that
  record a run's fidelity - `Access host ran visible` and `Automation macros were
  allowed to run`. Both of those say what happened rather than what went wrong, and
  both change how a reader should weigh the result, which is exactly what a note is
  for. The other sixteen stay warnings, including the two ActiveX findings: A11 exists
  because nothing verified an embedded control can load, and a finding about the
  application is something a person must act on.

  `e442040`, and **proven on A05 2026-09-08 twice, because one run shows half of it:**

      backend, nothing wrong          failed 0  skipped 4  (2 notes, 4 exclusion lines)
      frontend, two real failures     failed 2  skipped 1  (1 note)

  The frontend is the half that matters as much: its two linked tables point at
  `L:\新品揃支援\XP\品揃支援data.mdb`, which does not exist, and they still read as
  failures. `failed` now means what it says in both directions.

  An extraction written before this channel existed keeps its notes in `warnings` and
  they still count as failures. That is deliberate: a record from months ago cannot be
  re-classified by matching prose after the fact, and guessing at it would reinstate
  the prefix convention with none of its guarantees. `notes` is optional in the schema
  for the same reason - `additionalProperties: false` means the key had to be declared
  before the extractor could emit it at all.

  Twelve tests. The ones that matter read the shipped script and hold every one of its
  twenty `Add(` calls against the rule - a first version of that parser anchored on the
  closing paren and read 17, because three sit inside an inline `catch { ... }`, which
  would have let a diagnostic change channel unnoticed.
- **Nothing compared an import specification with the sample it describes** (A23)
  - A17 named the useful check and did not build it; A21 made it possible by proving both
  acquisition routes read `MSysIMEXSpecs` and `MSysIMEXColumns`. Both halves then existed
  for the first time - the specifications, and six real files an operator placed on the
  share - and `input/samples/` was inventoried and hashed with no reader ever opening a
  sample's bytes. `contracts/feed_samples.py` and `$ak samples` put them side by side.

  The join lives in one place now: `generate_catalogues.imex_columns` delegates to it,
  because two joins of the same two tables disagreeing about a layout is precisely the
  defect that catalogue cell exists to report.

  Written `b8d1af3`, and **proven on A05 2026-09-08** against the backend export of that
  date assembled through the imported route and the six files on the share:

      元受注データ      order.txt      cp932  spec 26  file 26  no header row               StartRow=0
      元受注データ幸松  幸松受注.CSV   utf-8  spec 26  file 26  the declared names, in order  StartRow=1
      元受注データ酒    ２１受注.CSV   utf-8  spec 26  file 26  the declared names, in order  StartRow=1
      元商品マスタ      dpshohin.csv   cp932  spec 28  file 29  no header row               StartRow=0
      元商品マスタ酒    ２１商品.CSV   utf-8  spec 29  file 29  the declared names, in order  StartRow=1
      元店舗マスタ      dptenpo.csv    cp932  spec  9  file  9  no header row               StartRow=0

      FIELDS    元商品マスタ (dpshohin.csv): the specification declares 28 column(s),
                the file carries 29

  Three of the six carry a header row whose names are the declared names **in order** -
  26, 29 and 26 of them - which is independent confirmation that sorting the
  specification by `Start` reproduces the file's real column order. `MSysIMEXColumns`
  returns those rows in no useful order; A05's first row is column 20 of 26.

  What the run added to what the entry predicted:

  - the three feeds that carry a header are the three arriving as UTF-8, and the three
  without one are CP932. No specification declares an encoding - `FileType` is 0 for all
  eight - so an importer has to detect it. Reported once at the application level rather
  than per feed, because it is one decision for whoever writes the replacement;
  - run against A05's own live workspace, whose newest bundle predates A17, the same
  command reports six `NO SPEC` lines rather than six agreements. That is the correct
  reading of that bundle and the reason the proving run used a bundle carrying the
  specifications.

  **What it must not claim, and this is tested.** Where a first record cannot be told
  apart from data - an all-text specification, no declared name matching - the reading
  is `UNKNOWN` and *nothing* is reported: "no header" and "a header this cannot
  recognise" are the same observation, and a `StartRow` finding built on the difference
  would be an invention about the sender. A header is recognised two ways, its cells
  equalling the declared names or a column declared numeric holding text, and the second
  is what would still catch a sender who renamed every column - the case a field-count
  check cannot reach, which is why the header comparison is part of the check rather
  than a refinement of it.

  **Calibrated on one application, then guarded against it.** Every declaration this
  check reads has exactly one value across A05's six feeds, so the question "what does
  a second application get" has four answers that had to be built rather than assumed.
  Each is a false finding avoided, which is worse than a missing check - A22 in this
  same list is a rule whose false positives cannot be reviewed.

  - a link declaring anything but `FMT=Delimited` is reported and not read. A
  fixed-width layout has no separators, so counting them reports one field per record -
  on *every* feed of such an application. Its layout is in the `Start` and `Width` of
  the same rows, which nothing here reads yet;
  - `HDR=YES` has Access reading the header itself, so there a header is what the link
  asked for: the `StartRow=0` finding is suppressed and the *absence* of a header
  becomes the finding instead;
  - a specification whose columns carry no distinct `Start` - which is what a version
  naming that column differently would produce - has no order to compare, so the names
  are compared as a set and no position is named;
  - two files of one name under `input/samples`, which is what collecting from several
  senders into a folder each produces, are reported rather than one of them silently
  chosen. Comparing a declaration against the wrong file and reporting agreement is the
  worst outcome available here.

  The encoding ladder is inherited rather than chosen - the same `("utf-8-sig",
  "utf-8", "cp932")` seven other readers in this kit use - and it does not fail on a
  Western code page, it decodes it as CP932. That is why every line of the report names
  the codec the file was read with rather than leaving it implicit.

  Two runs answer the question directly. A05's output is byte-identical with the guards
  in place, and the shipped `examples/minimal-app` - client/server, SQL Server backend,
  exported-only sources, no Access text link anywhere - reports `nothing to compare` and
  exits 0 rather than reporting six absences of something it never had.

  It does not answer whether the import works. A05's product feed disagrees three ways -
  29 in the file, 28 in the specification, 30 columns in the destination table - and the
  third number is unreachable from here: `メインメニュー.取り込み_Click` builds the
  statement as `"INSERT INTO " & マスタ名 & " SELECT * FROM 元" & マスタ名`, so the
  destination never appears as a literal for any reader to resolve. The published
  disagreement also stops at the terminal, which is [[A24]].
- **The VBA exporter read the same connect strings and not the specifications** (A21)
  - `extract_access.ps1` gained the two tables that declare a text link's columns in
  A17, and `tools/ExportAccessObjects.bas` did not, so it produced the links without the
  layout they point at. `evidence-layout.yaml` names that failure in its opening note.

  Written `213f4c2`, and **proven on A05 2026-09-08 by the operator running it**, which
  is the only way a file no test here can execute ever gets checked. Two runs, and both
  answers were needed:

      frontend  品揃支援（windows11専用）.mdb  imex_specification_rows=no link declares DSN=
      backend   品揃支援data.mdb              imex_specification_rows=184

  The frontend answer is correct, not a failure: its two linked tables both point at the
  backend `.mdb` and neither declares a DSN. The backend holds all six text links, and
  `schema/imex-specs.json` came back 30,861 bytes - `MSysIMEXSpecs` 8 rows,
  `MSysIMEXColumns` 176, both `status: read`.

  What that recovers is exactly what A17 said was lost. Every one of the six links sits
  in the bundle with `columns: 0` and `read_error: True`, because the `L:` share was
  unmounted when the database was acquired and Access cannot enumerate a text link's
  columns without reading the file. All six now resolve:

      元受注データ      Order ﾘﾝｸの定義2      26 column(s)
      元受注データ幸松  幸松受注 ﾘﾝｸの定義    26 column(s)
      元受注データ酒    ２１受注 ﾘﾝｸの定義    26 column(s)
      元商品マスタ      DPSHOHIN ﾘﾝｸの定義   28 column(s)
      元商品マスタ酒    ２１商品 ﾘﾝｸの定義    29 column(s)
      元店舗マスタ      DPTENPO ﾘﾝｸの定義     9 column(s)

  Two specifications name no current link - `Order ﾘﾝｸの定義` beside the `2`-suffixed one
  the link actually uses, and `新規受注 ﾘﾝｸの定義`. A recreated link and an abandoned
  one, which a migration wants to know about and neither route reported before.

  The run also found `d4b5558`: the exporter exported itself, because it has to be
  imported into the database to run. Seven modules against the previous six, the extra
  one being the kit's own file - measured afterwards as if it were the application's.

  Not closed by reasoning: the gate's behaviour on real strings could be checked here
  (`DSN=Order ﾘﾝｸの定義2` carries a space and half-width katakana, and both routes fire
  on all six), but that the VBA compiles, that DAO reads these two tables, and that 184
  rows come back could only be answered in Access.
- **The two tables that define a text link's columns were excluded as system tables**
  (A17) - A05 links six delimited text files, each declaring
  `FMT=Delimited;HDR=NO;IMEX=2` and `DSN=<spec name>`. `HDR=NO` means no header row, so a
  column's meaning is positional and the specification named by `DSN=` is the only
  declaration of what those positions mean. It lives in `MSysIMEXSpecs` and
  `MSysIMEXColumns`, inside the database, and the extractor skipped both by name
  alongside the `MSys*` tables DAO genuinely cannot read.

  It cost the layout of the whole inbound boundary. All six linked tables reported
  `read_error` - "could not find the object 'order.txt'" - with `columns: 0`, because the
  share was unmounted at acquisition and Access cannot enumerate a text link's columns
  without reading the file. The only copy of that layout which did not depend on the file
  being reachable was the one being skipped, and Phase 3 was published as inference on
  that basis.

  ``b33bebf`` reads both tables, but only when some link declares a DSN: reading them
  always would put Access's own bookkeeping in every bundle, and the condition is the
  link's own declaration. Every field of every row is emitted rather than a chosen few,
  because these column names are Access's and naming a subset is how a version difference
  would silently drop the evidence; the `SpecID` join is done in
  `generate_catalogues.py`, where it can be tested. `LogicCatalogue`'s boundary table
  gains a `Declared columns` column, and a link naming a specification the database does
  not hold reads **not in the database** rather than blank - the layout is then declared
  nowhere and a sample is the only remaining route (EC-02).

  Thirteen tests, and the ones that matter run the extractor's own function against a
  mocked DAO database - there is no Access here, and the function's whole job is talking
  to DAO, so the Database is mocked and the function is not. What stays open is the
  exporter: [[A21]], because the same read has to go into
  `tools/ExportAccessObjects.bas` and no test in this repository can execute VBA.
- **`NOT_APPLICABLE` was ranked, schema-declared, and produced by nothing** (A20) -
  `phase_readiness.py` ranked it at 0 beside `READY`, `_set_status` special-cased it so
  it won even against a worse status, and `classification-rule.schema.json` declared the
  `not_applicable_when` field that fed it. No profile ever shipped such a rule, and
  `test_not_applicable_requires_positive_proof` asserted the status never appears - which
  passed, vacuously, because nothing could produce it under any input.

  This entry preferred writing the rules to deleting the mechanism. **Writing them turned
  out not to be possible**, which is the part worth recording. `data_only_proof` declares
  one *database* data-only and the capability set is flat, carrying no database scope - so
  in a split application a `phase2` rule keyed on it cannot tell a data-only backend,
  whose frontend holds every screen, from an application with no screens at all. It would
  mark screen analysis inapplicable for an application full of screens. No
  `frontend_format` means "no frontend" either: mdb, accdb, adp, mde, accde and exported
  all have one, so a classified application always has screens. A monolith declared
  data-only is not an application but a database, which this kit is never pointed at. The
  remaining candidates are degradations rather than exclusions - `compiled_only` makes
  phase 3 LIMITED, a text-only backend makes phase 1 BLOCKED for want of a field
  inventory - and the ranking already carries "less can be said".

  So the second option, the honest one: the status, its special case, the schema field and
  both enum entries are gone, and `phase_readiness.py` now opens with the note explaining
  what was tried and what it would take to bring it back - capabilities scoped per
  database, so a proof can say which one it is about. ``5613363``. Two tests hold it: one
  asserts the status is absent *and* that the note explaining why is still there, because
  an unexplained absence is what gets re-added; the other checks the profiles rather than
  trusting the schema to have been applied to them.

  It had already nearly cost something. A19's requestable phases needed a status for "the
  operator declined this deliverable" and this one looked free. Borrowing it would have
  made a choice indistinguishable from a finding, and since nothing else produced the
  status, the choice would have become the only thing it ever meant. `NOT_REQUESTED`
  exists in run state instead, and the distinction is now structural rather than a rule
  somebody has to remember.
- **A test read PowerShell's output in the host's locale, so it passed only where
  the locale happened to fit** - `test_extract_ps1_safe_names_keep_the_original_object_name`
  captured with `subprocess.run(text=True)`, which decodes using the host's preferred
  encoding. The names under test are Japanese. On a cp932 workstation they decoded;
  on the CI Windows runner, cp1252 raised `UnicodeDecodeError` inside subprocess's
  reader thread, so `result.stdout` arrived as `None` and the failure surfaced as
  `AttributeError: 'NoneType' object has no attribute 'splitlines'` - a message that
  says nothing about encodings. The answer now crosses the pipe as base64 and is
  decoded explicitly as UTF-8, and stderr is decoded with `errors="replace"` so a
  failure path cannot raise the same way. What a console renders was never what this
  test was about.
- **The exporter asked the host which characters are illegal, so two hosts
  disagreed** - `Get-SafeName` in `extract_access.ps1` built its forbidden set from
  `[System.IO.Path]::GetInvalidFileNameChars()`, which returns the *running*
  platform's set. On Windows that is nine punctuation characters plus the control
  range; on Linux it is NUL and the path separator. One object named `c:d` exported as
  `c_d-256d2ec0` under Windows PowerShell and as `c:d` under pwsh.
  `specifications/evidence-layout.yaml` requires this script and
  `tools/ExportAccessObjects.bas` to write the same container names, and the .bas has
  always named its list outright - so the two agreed only when the host happened to be
  Windows, which was every host anybody ran it on. It surfaced as CI red on `main`
  since 2026-08-10, ubuntu only, for four weeks. `f2ae159` names the Windows set
  instead of asking, which is what the function's own comment already claimed it did.
  Proven by `test_both_exporters_forbid_the_same_characters`, which compares the set
  the .ps1 declares against the list the .bas replaces and fails against the version
  it replaced - that one declared nothing to compare, which is why four weeks passed.
  A13's shape once more: two copies of one policy, and nothing checking them against
  each other.
- **The class table and rule EC-01 disagreed about `OPERATOR_DECLARATION`, in one
  file** (A18) - the class declared `cannot_support: [BEHAVIOUR, FORMAT, MEANING,
  USAGE, INTENT]` under a note reading "a declaration about the inputs, not a source of
  business knowledge", and forty lines below, in the same file, EC-01 offered that class
  as a third route for exactly those claims. `contracts/meanings.py` and
  `build_references.py` were built on the permissive reading and `_ec01_violations` on
  the strict one; nobody had hit it only because no register had yet carried an
  `OPERATOR_DECLARATION` item with `claim_kind: MEANING`. Settled the strict way,
  because the class note states a scope and a reason while EC-01's third option reads
  like it was appended to a list. EC-01 now requires `DOCUMENT` or `INTERVIEW`;
  `VALID_CLASSES` lost the class; and the worklist header, `input/README.md` and
  `build_references.py` now say the same thing - an operator who knows the answer is a
  source, and the class for a source who is a person is `INTERVIEW`, named and dated.
  The refusal costs an operator nothing, which is why it is safe: the identical sentence
  is accepted the moment it carries a name and a date, and that is what the test
  demonstrates. `9019814`. Proven by
  `test_a_meaning_declared_by_the_operator_is_refused` and by
  `test_a_rule_may_not_offer_a_class_its_own_table_forbids`, which compares EC-01's
  prose against the table it sits beside and fails against the wording just removed -
  the A13 check applied inside a single file, which is what was missing.
- **Nothing checked that a document's evidence citations resolved** - a phase document
  can cite `A05-P2-FLOW-020` and mean nothing by it, and the document reads exactly the
  same whether the id names a measured statement or nothing at all. The A05 run
  produced 25 such citations across two phases: an entire phase's items were generated
  with a sequence continuing from the previous phase's item count, so the first was
  numbered 021 while the document, written first, cited 001; and a Phase 1 question
  cited the right task name at a sequence belonging to a different task. The first
  batch was caught by a hand-rolled check, which then reported "pass" on the second
  because its pattern matched `[A-Z]+` for the task name and so never tested
  `TABLE_INVENTORY` or `DATA_TYPES` at all - a validator that skips an id format
  silently is worse than no validator, because it is believed. Closed by
  `scripts/validate_evidence_citations.py` and `$ak citations --outputs <dir>`, which
  reads every `*.md` in an outputs directory plus the traceability matrix's
  `evidence_ids` column, fails on any unresolvable id, and reports uncited items
  without failing. Five tests, one per real defect. Fixing the Phase 1 citation also
  exposed a wrong claim behind it: Q1 said the `店舗マスタ` pair doubled like the
  product masters, and the pair had never been measured - it doubles in shape but both
  halves declare a primary key.
- **A split application could not open its backend from a snapshot** - the frontend
  derives the backend path from its own location, so a snapshot directory holding one
  database can never satisfy it. Databases of one application are now snapshotted side
  by side, backends first, because the backend's copy has to exist beside the frontend
  by the time the frontend starts. Proven: the Access window that used to be an error
  dialog became the application's own main menu, and the run needs nobody to click.
- **Suppressing macros also suppressed the application's own repair step** - forcing
  AutomationSecurity off keeps an unattended run out of the VBA debugger, and on A05 it
  also disabled AutoExec2(), which relinks two tables whose stored Connect strings are
  stale. Now `runtime.automation_security` chooses: suppressed for a hands-off
  inventory, allowed when the run has to reflect the working application, with a
  warning recorded either way.
- **The importer refused the file its own exporter writes** - `export-manifest.txt`
  sits at the root of every package `tools/ExportAccessObjects.bas` produces, and
  building the producer manifest failed on it as unclassified unless the operator
  passed a flag that also lowered the bar for everything else in the tree. Recognized
  by name now, from the same layout declaration both sides read. Verified: a package
  imports with `status: WRITTEN` and no override.
- **Deliberate exclusions were counted as extraction failures** - filtering Access
  temporary tables, auto-generated ImportErrors tables and ~sq_* queries is the
  extractor working correctly, and reporting it through the same channel as "this
  object could not be read" made coverage overstate failure by more than a third. The
  extractor marks them, the adapter tags them, and coverage counts them under
  `skipped`. On a real acquisition: failed 9, skipped 3, where it used to say failed 11.
- **Graphify's AST pass produced no edges, Japanese ids collapsed, and no UI
  evidence reached the graph** - one derivation answers all three. A query names the
  tables it reads, in text, beside the authoritative table list the bundle already
  holds; matching one against the other is exact and free, where a semantic pass
  would spend tokens guessing at something the source states outright.
  `scripts/derive_graph_facts.py` emits nodes and edges from that matching, minting
  ids with the digest suffix `extract_access.ps1` and `init_app.py` already use - so
  受注データ, 商品マスタ and 店舗マスタ stay three nodes instead of merging into one
  underscore run. On A05: **325 nodes, all ids unique, 756 edges**, against 79 nodes
  and zero edges from the AST pass, and the hubs are the business entities - 商品名
  87, 商品マスタ 42, 受注データ 38.

  The same pass distils the definition text the corpus renounces. Excluding it
  wholesale was right about the geometry and wrong about the rest: the same file
  carries RecordSource, ControlSource, each embedded control's ProgID and every event
  procedure name, which is what Phase 2 asks the graph about. 113 screens now enter
  the corpus as relationships rather than coordinates, and the corpus went from 1 file
  to 114 on a workspace holding nothing but two databases.

  OCR stays optional, as decided. What changed is the accounting: a policy exclusion
  and an absent text layer are decisions already taken, not gaps in coverage, and
  counting them as gaps made a corpus that had ingested everything it meant to look
  two-thirds incomplete - 132 "gaps" that were 81 renounced definitions and 51
  screenshots. `gap_count` now counts only evidence that should be present and is
  not, with `excluded_by_policy_count` beside it. On the fresh workspace: gap_count 0,
  status READY.
- **Two different failures wore the same name, and neither needed elevation** -
  the A05 frontend produced `Run-time error '3024': Could not find file
  ...\WINDOWS11_45D0FDDD\品揃支援DATA.MDB` and, separately, `Compile error: Error in
  loading DLL`. They have different causes and different fixes.

  3024 is the sibling-resolution problem recorded as A9: the frontend derives its
  backend path from its own location, so a snapshot directory holding one database
  cannot satisfy it. Fixed by snapshotting every database of one application into a
  shared directory, backends first. Proven: the window that used to be a dialog is
  now `【新受注システム連携】品揃支援システム - [メインメニュー]`, the application's
  own main menu, and the run needs nobody to click anything.

  `Error in loading DLL` is a **compile** error, raised when VBA compiles the project
  and cannot load `VBIDE`, which on this machine resolves to
  `C:\Program Files (x86)\Kingsoft\WPS Office\12.1.0.28032\office6\vbe6ext.olb` - a
  third-party Office registered itself as the provider. Nothing in the application
  uses VBIDE: zero hits for `VBIDE`, `VBProject`, `CodeModule`, `VBComponent` or
  `Application.VBE` across all 166 exported files, so the reference is vestigial and
  removing it is safe. Compact & Repair also drops it - the 17MB copy carries five
  references and no VBIDE.

  Extraction never meets this error because `SaveAsText` serializes without
  compiling, which is why every automated run completed while an interactive session
  hit it. That makes it harmless to the bundle and material to anything that has to
  **run or modify** the legacy application on this host - a Phase 1 risk, not an
  acquisition defect. It matters for Phase 4 specifically: a behavioural trace has to
  execute VBA, and executing it requires compiling it.

  Confirmed on a working copy by removing the reference through
  `Application.References.Remove` and then calling `acCmdCompileAllModules`: five
  references remain, none broken, and the project compiles. So removal is both safe
  and sufficient, and no elevation is involved.

  Elevation was not involved in either. `品揃支援data.mdb` acquires cleanly through
  both tiers non-elevated, and so does the frontend once its backend sits beside it.
- **A hung Access host destroyed the DAO tier's own results** - the extractor wrote
  `schema/tables.json`, `component-index.json` and its receipt only after both tiers
  finished, so the caller's timeout killed the process before any of it existed. A
  real hang left 43 query files and nothing else: `dao_tier: null`, zero components.
  The two-tier promise that tier 2 "is allowed to fail without costing the DAO tier's
  results" held for an exception and never for a hang - the failure mode the timeout
  itself introduces. The write block is now a function called as soon as tier 1
  completes and again at the end. Verified by timing out tier 2 on purpose.
- **Managed Access extraction never worked against a real database** - 31 defects
  found by running both adapters against a real split Access 2003 application.
  `692f25d`. Proven by acquiring `A05_DATA`: 18 of 116 tables before, 104 after.
- **`graph_shape` reported every graph as having no edges** - Graphify writes the
  node-link shape, whose edge list is named `links`; the gate read only `edges`.
  `94b4e5f`. Receipt went from `edges: 0` to `edges: 237` on the same graph.
- **A declared Access runtime was recorded and never enforced** - `runtime.access_path`
  wrote `matches: false` into the receipt and nothing read it, so a run proceeded
  against an install the operator had explicitly said it was not. Preflight also never
  reported which Access would open the database. Both closed by naming the registered
  executable and version in preflight, and refusing the run on a mismatch.
- **Acquisition mode was inferred twice, by two rules that could disagree** -
  `8616a8a` made it a declaration, `c0d4a47` demoted it to an observation and put
  the protection where it belongs: `--require-phases` fails when the evidence
  cannot carry the phases asked for.
