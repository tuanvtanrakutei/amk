# Investigation-Side Backlog - Archive

Audience: record

Entries of `BACKLOG.md` that are closed, kept whole as they were written. The first part holds
the entries moved here on 2026-11-11, when the backlog was split: each one says the work was
done and names no work the kit still has to build. Where an entry lists something as not done,
it is something the entry gives to a project or a person, or a result not yet measured on a
run. The second part is the list of closed entries the backlog already kept.

---

## Closed entries, in full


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
