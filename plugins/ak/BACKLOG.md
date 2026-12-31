# Investigation-Side Backlog

Improvement notes for the `ak` investigation pipeline - acquisition, extraction,
fact derivation, and the phase contracts. The modernize plugin keeps its own list in
`modernize/BACKLOG.md`.

Each entry records what was observed, on what evidence, and what is not yet known.
An entry is only closed by a change plus the run that proves it, not by reasoning
that it should now work.

This file holds the entries with work still to do. The stage each one belongs to is in
`docs/ROADMAP.md`; an entry that is closed moves, whole, to `BACKLOG-ARCHIVE.md`.

---

## Open


### A153 - the reviewer started every call with the description of every tool in the session

**Found 2026-12-31, in the logs of real screens on one machine with many connectors.** An agent that declares no `tools`
gets all of them. The first call of the five agents without the line started at 61,000 to 65,000 tokens (median), and
`gate-runner`, which declares four tools, at 9,300. The reviewer's stage card is about 70,000 tokens, so the start costs
nearly as much as the card, and every later call reads it again.

Changed: `reviewer` declares `Bash, Read, Grep, Glob, Write, Edit`. In 14 real reviews it used no connector. It called
two other tools: `EnterWorktree`, refused each time because the agent was already in the worktree, and `Monitor` once, to
wait for a suite, which a background shell command does too.

**Not yet known:** how much of the difference the line removes. `gate-runner` also has a shorter prompt and another
model. One review with the line, compared with an earlier one, settles it. The planner, the coders and the tester still
declare nothing; the frontend coder uses the browser tools, so its list must keep them.


### A152 - nothing measured whether a stage agent does its work well, so no prompt, model or effort could be cut with proof

**Found 2026-12-31**, after A151 pinned the efforts by judgement. The tests cover the scripts; a change to a card, an
agent or a model had no measure but the next live screen.

Built: `evals/`, three cases for `claude plugin eval` on one invented project. The reviewer is given a backend with
six defects that its own green tests, parity and G4 do not show, and the same backend without them; the planner is given
a legacy form whose registers miss three rules and state one wrongly. The workspace is made by the kit's own scripts at
run time. `tests/test_evals.py` keeps the fixture honest: with Django installed, the correct copy's suite fails on the
defective copy in exactly six cases.

**First run, 2026-12-31**, one run per case on Claude Code 2.1.358, planner and reviewer on Opus 5.6 at `high`: every grader
passed, for 4.51 USD in all (planner 1.75, reviewer 1.44 and 1.33) and 13 minutes. A person's reading of the three
documents agreed with every grader. The reviewer also reported two real errors in the copy meant to be correct (a 500 for
the last possible date and for a cursor that decodes but holds no date); both were reproduced and fixed in the fixture.
The changed fixture has not been run with a model again.

**Not yet known:** how far two runs of one agent differ, and whether `medium` or a shorter card scores the same. A full score
means that the suite can show a loss and not a gain: to compare two settings that both score full, it needs harder cases.
The coders, the testers and the frontend have no case. An agent under test has no shell, because a run cannot grant one on
native Windows.

Seen while building it: the first `screen_record.py --write --only coding` of a screen is stale at once. It lists the
changed files before it creates `coding.json`, and `--check` then counts that new file. A second write settles it.


### A151 - no agent declared its effort, and four places still described a retired phase or a placeholder

**Found 2026-12-30, by reading the package against the current model and Claude Code documentation.** The six
agents declared a model and no effort. Claude Code then runs an agent at the session's effort when it uses the
session's model, and at the model's own default otherwise, so the same screen could be planned and reviewed at
different efforts in two sessions.

Changed: every agent declares `effort`. `planner` and `reviewer` are `high`; the coders, the tester and
`gate-runner` are `medium`, which is what they got from a session on another model. A diff-only review is dispatched at `medium`. A
test holds the agents and the stage table of `modernize-screen` together. The merge policy said Phases 1-6, the
worker prompt named the retired presentation, the Claude entry of `runtime-adapters.json` held placeholders in
place of tool names, and the smoke-test prompt named one model as co-author.

**Not yet known:** whether `high` finds more than `medium` in a plan or a review, and what it costs. No screen
was run at either. The investigation roles in `orchestration/roles.json` still name no model and no effort.


### A150 - the runtime captures reported success on incomplete results, and a dialog held them for the whole timeout

**Found 2026-12-22, on the first run of both captures over one Access 2003 application**, and each reproduced on a
synthetic database before the change:

- `report-output` ended when two pictures 0.9 s apart were equal, so a page turn that did not register ended a
  long report at page 1 with exit 0. The 50-page limit was silent too.
- It opened the report, closed it, and then read its rows. A report whose close event empties its work table had no
  rows left, and its second opening stopped in the VBA editor's run-time error dialog.
- A dialog held the run for the whole timeout, then the retry held it again. `runtime-view` did not catch its own
  timeout: no record, and Access left open. `ak.py` did not accept `--timeout`.
- `runtime-view` could not leave one form out, so one form that opens a dialog cost every form its code. The record
  then read as "the code does not load", and `report-output --code auto` removed every report's code.
- A form that shares a report's name was read with the report's controls.
- The cut check measured the width only.
- Removed procedures whose section name is not ASCII were not listed. Removing the code of a report that has none
  could delete it from the copy.
- `report-output` and `export-output` stopped with a traceback when the manifest names a file outside `input/access/`,
  which is where `init --source` leaves it.
- The Phase 4 gate printed a runtime route that no command implements.

Changed: the report is opened once, its rows are read before it closes, and each page turn is confirmed by the
report's own page number (`pages_total`, `pages_captured`; fewer is a failure). The page-down key is posted to the
report's window, so Access need not be the active window. `scripts/access_watch.py` ends a run that a dialog holds and
keeps the dialog's words. New options: `--open-form`, `--form-value`, `--max-pages`, `--strip-form`, `--exclude-form`,
`--timeout`, and `--set-variable`: entry forms that read the signed-in user on opening stop with a run-time error
when the start-up form, which sets it, was removed.

**Not yet done:**

- PDF output (Access 2007 and later) is unchanged in kind but now runs while the preview is open, and was not run:
  only Access 2003 was at hand.
- The gate has no "not applicable" answer for an application with no input file in scope; a waiver is the only way.
- A report's print and preview events can differ; only the preview is captured.


### A149 - the first run on 2.40.0 measured the new kit, and found where the pipeline still breaks on a project's own setup

**Measured 2026-11-25 to 2026-11-27 on a live project**, kit 2.40.0: one export button of a main menu, an
item the project had deferred on a screen it marks `partial`, taken from the scope to the owner review with
its code in a `dev_stack.py` worktree. The run ended when the owner accepted the item, after a second
review round by the owner. It is the first run that used the measure of A147 and the diff-only review on
the middle model of A147 cost item 5. Nothing below is built.

```
questions put to a person: 2
minutes: 2481.6 on the clock, from the first event to the last
  minutes of work: 613.4
  pauses: 2, 1868.3 counted once
    usage limit: 1499.2
    session restart, owner away: 369.0
  inside stages, counted once: 96.4 (stages side by side count once, pauses left out)
gates passed first time: 5 of 5
tokens: about 2.51M in all, per stage as below
```

| Stage | Agent (model) | Tokens |
| :--- | :--- | :--- |
| pre-flight | gate-runner | not recorded |
| legacy capture | | about 153k |
| 1 and 2 | planner (opus) | about 359k |
| 3b | | about 156k |
| 3a | | about 222k |
| 4b | | about 218k |
| 4a | | about 363k |
| 5, first, whole review | reviewer (opus) | about 282k |
| 5, iteration 2, diff only | reviewer (sonnet) | about 129k |
| 3a, owner change | (sonnet) | about 171k |
| 5, on the owner change | reviewer (sonnet) | about 242k |
| 5, on its fix | reviewer (sonnet) | about 170k |
| outside stages | gate-runner (haiku) | about 41k |
| total | | about 2.51M |

Not in these figures: the parent's own tokens, which this host does not show (A147 lists it), and a first 3a
attempt of about 175k that a host guard on worktrees refused before it wrote any code.

The 613.4 minutes of work include about 9 hours in which the owner reviewed the page in chat. They are the
owner's time as much as the agents', so they are not agent time. The 77.9 minutes this entry first
reported were the run up to the first owner page, before that round.

What the measure shows that the earlier run (A145) could not: the pauses are subtracted from the clock, each
stage is counted once, and the tokens are known per stage. The diff-only review on the middle model took
about 129k tokens, about 61% of the 211k of the earlier run's diff-only review on the larger model, and
about 44% of that run's first, whole review. That is one comparison on one diff of another screen, not yet a
rule. The reviews of the owner round also ran on the middle model. The run is smaller than the earlier report
screen (one button, one workbook, no printed report), so the totals do not compare one to one.

The run found 35 defects. Twenty-three of them are the kit's: 17 places where a script, card or template is
wrong or missing something, 3 that show because of the project's documentation setup, and 3 from the owner
review and the errata. They are below, in the order of the places they were met.

*Pipeline scripts*

1. The scope's `Outputs` line says `none` for a form whose button calls a procedure that exports a file. It
   reads the form's own text only, and "none" reads as a statement about the screen. A parent that trusts it
   skips the legacy capture.
2. No run mode builds one deferred item of a `partial` screen: `partial` resolves to Backfill, "write no
   code". The parent announced Greenfield for the item on the user's word.
3. The scope and the contract check are per screen. A work item that is one workflow of a screen must still
   map every other workflow's rules, and the check has no way to scope to one workflow.
4. The rule set of G4 is the whole screen's. The rules of the other work items stay untested and come back
   as MEDIUM; naming them in the coverage map as "none" turns them into claimed.
5. A deviation recorded with `adr.py` gets the state of a default that waits for an answer, and the owner
   page lists it with no cost and no "if wrong". A change already made reads as a question.
6. The owner page links its pictures by a relative path into the worktree's folder. When the worktree is
   removed or merged, the links break.
7. The evidence check counts any changed file outside the backend and the frontend folders as code. A commit
   of documents only makes the record say "the code changed after they ran".
8. The record reads a frontend suite only from a file named `*.junit.xml`, and its G4 block only from
   `g4.json`. No card names either file, and `--check` exits 0 on "not measured". Both were found at Stage 5.

*Dev stack, worktrees and run measures*

9. `dev_stack.py worktree` has no `status`. When the main database container had stopped, `worktree up
   --backend` refused, and the person had to find and start the container by hand.
10. A canary or a test run against a worktree's backend has no command. The worktree's backend is a
    `docker run`, not a compose service, so the canary's command was built by hand from `docker inspect`; and
    a test script that takes only a module cannot be given the runner's JUnit option except through the
    environment.
11. Two coders share one worktree, and no card says who commits or who edits the shared documents (the index,
    the changelog, the module document). The parent had to rule on it.
12. The stage end takes `--tokens`, "its last usage figure", but an agent that returns in the background
    carries no figure; it arrives later in a notification. The card does not say to record it then, with
    `tokens N --who <agent>`.

*Capture*

13. On Windows, with the output read through a pipe, Japanese text from the export capture prints as
    mojibake unless `PYTHONIOENCODING=utf-8` is set. `ak.py` starts the child without it and the capture
    scripts do not reconfigure their output.
14. A table link is re-pointed at a supplied backend by file name alone. With two supplied files of one
    master, the run took the wrong one and the supplied-data export gave 0 rows with no warning. No option
    names a backend for a link.
15. The export capture has no retry on the transient Jet "Not a valid password" error, where the report
    capture retries once. An identical second run passed.
16. Files of an earlier export run stay in the output folder, and are in neither the log nor the record.
17. A case value `""` is written as an empty string and fails on a field that refuses zero-length strings.
    Nothing says to leave the field out for a null.

*Project documentation setup (class B: the kit should handle it, or say how to set it up)*

18. The docs folder is untracked and sits in the main checkout, outside the session's worktree, and the host
    refuses an agent's editor write there. The kit's scripts write it through the shell without trouble. The
    worktree section of the parent card is silent; it should say that an agent writes its documents with the
    kit's scripts or the shell, or the parent copies them, and that G2 runs on the final path.
19. A screen in the mixed layout (an old coding record, a new contract) is split by `screen_record.py`: the
    path tool says the coding facts go to `evidence/coding.json`, but the record tool finds the old file and
    writes its blocks there, into an archive that should be read-only. When a screen has any file in the new
    layout, the coding facts should go to the evidence folder and the old record stay untouched.
20. `screen_record.py` takes the repository that holds `--docs`, which is the main checkout when the docs are
    outside the worktree, so the files-changed block shows no change. The cards' command lines do not pass
    `--repo`. The brief for a worktree should print it, or the script should find the worktree.

*Owner review and errata*

21. An owner who asks to review the page in chat and to dictate the answers has no path in the kit. It says
    never to type in the answer block and never to put the page's questions in chat. About 10 chat rounds
    followed, and `screen_metrics.py` counted 2 questions. The run wrote only the owner's own words into the
    block and read them back with `owner_review.py read`. The kit needs a way to record a review held in
    chat: each round as a question, and the owner's words as the answer.
22. A legacy workbook whose output is made by its own macro: the kit has no step that runs the workbook's
    macro on a capture and saves the result, so the macro's output was never captured. The owner supplied
    screenshots and a refreshed file, and the measured row order became an erratum.
23. An accepted erratum with no patch stays `accepted` and is reported as "needs a person". No command marks
    it applied after a person edits the extraction. 16 errata of two earlier screens are still in that
    state. The run marked its own rows applied with a one-off script.

Seven more defects are the project's own code or configuration (a lint script that formats instead of
checking, an unset variable, a sparse checkout that hides tracked documents, a lint command that skips the
end-to-end folder, a stale registry paragraph, a host address the browser tests cannot reach, and an export
library that writes the column-outline level before it measures it, so the outline shows no buttons). The
unset variable and the export library were fixed in the project. Five are the environment or the host app
(the usage limit, a guard on worktrees, a refused shell call, the missing token figure, a session that
restarts with its working directory back in the old worktree). Those were left to the project and the
environment.

Suggested order of work, by the item numbers above:

1. The items that gave a wrong result or a silent skip: 1, 14, 19 and 8.
2. The parent card, on entering a kit worktree from a session that is itself in a host worktree, and on
   writing to the docs folder: item 18, and the host's guard on worktrees, which has no number. The card
   says to edit inside the worktree's folder but not that the session must enter it first. The refused
   shell call (also the host's, no number) belongs with it: kit commands that wrap a VCS command need
   splitting.
3. A work-item scope for the scope script, G2, the rule tests and G4: items 3 and 4.
4. The worktree helpers: items 9, 20 and 10, and the reach of the e2e container to a worktree backend (the
   host address of the project paragraph above, which has no number).
5. A review held in chat and an erratum applied by hand: items 21 and 23.

Not yet known:
- whether the 613.4 minutes and the 2.51M are what this kit costs, or what a screen of this size costs: the
  minutes of work mix agent time with the owner's review time, so a measure of agent minutes alone is
  missing; a second run on a screen of the earlier report's size is the comparison that tells;
- whether the diff-only review on the middle model holds: it is two runs, one diff each, and neither shows a
  finding the larger model would have made and the smaller missed;
- how many of the 23 gaps a second screen on another project meets: the three of class B come from a setup
  where the documents are untracked and the code is in a worktree, and a project with tracked documents may
  never meet them.

### A148 - a customer changed scope after screens were built, and the records, the evidence and the registry had no way to say so

**Measured 2026-11-18 on a live project**: four screens that were built and verified were dropped by the
customer, and two screens that had been deferred were brought back. Three things in the kit could not say it:

1. **A later record could not bring an object back into scope.** `scope_dispositions` knew `out of scope`,
   `deferred`, `future scope` and `read-only`, and no word for "in scope again". The records were also read
   in file-name order, which is wrong for dates in general and for the kit's own same-day batches
   (`..._2026-10-02-2.md` sorts before `..._2026-10-02.md`). The words were documented nowhere for people.
2. **A hand-written decision record could not become evidence.** Only `$ak decisions --decide` wrote
   TARGET_INTENT evidence, so a customer's document in `input/target-intent/` was read by the scope and
   cited by nothing.
3. **The screen registry had no section for a screen built and then dropped.** The Active table kept the
   row, or the row was deleted and its history with it. Two readers also took any third table for screens:
   `plan_from_twin.py` could pick a removed screen as a twin, and `validate_docs.py` raised a false duplicate
   key for rows of another table.

What the project did meanwhile: it reworded old rows to "superseded on <date>", appended the evidence with a
throwaway script, and added a registry section by hand.

**Done 2026-11-18** (all three, in one change; proved by tests on invented records and registries, not run on a
real project):

- `in scope` is a disposition word that lifts an earlier one. `contracts/to_be.py` `target_intent_records`
  reads the records by decision date (the `Decided on` row, else the date in the file name, an undated one
  oldest), then the `-N` batch, then name; the wireframes and the workspace inventory both use it.
  `templates/target-intent.README.md` lists the words.
- `$ak decisions --record <file>` turns a record under `input/target-intent/` into one TARGET_INTENT item per
  row and closes the open register items the rows name. It refuses a record without `Decided by` or `Decided on`,
  an unknown decider, a row without a code, and a record already recorded, and `--dry-run` writes nothing.
- The registry template has a `## Removed From Scope` section. `plan_from_twin.py` reads only the Active
  table, `validate_docs.py` checks Active rows for statuses and duplicates, and reports a key in both Active and
  Removed (HIGH) or an unknown `status when dropped` (MEDIUM).

What is not built: moving a registry row to Removed From Scope is by hand (no command); nothing lists the
screens a record drops that are still Active; a record's `in scope` row does not reopen evidence or decisions
that an earlier record closed.

### A147 - a screen with one report cost 2.7M agent tokens, and a change of one colour cost a full coding, test and review round

**Measured 2026-11-11 to 2026-11-13 on a live project**, the screen of A145, kit 2.35.0. Nothing below is
built, except the measure (next paragraph). The parent orchestrated in its own context; each stage ran as a kit agent on the model its
definition declares. The figures are the totals each agent reported when it ended (a resumed agent reports
a running total, so its last report counts). The parent's own tokens were not recorded, and the owner
review rounds ran in another session and are not counted.

**Done 2026-11-13 in part** (the measure; cost items 1 to 7 below are not touched):
`modernize/scripts/screen_metrics.py` records tokens and pauses, and its report tells them apart from the
three numbers. `stage <name> end --tokens N [--model M]` records one agent's total; the same stage may end
more than once and the report sums the entries per stage and counts them; `tokens N --who WHO [--model M]
[--note T]` records tokens that belong to no stage; a stage that ended without a figure is listed as `not
recorded`, never estimated. `pause "REASON" (--from T | --since-last) [--to T]` records an interval nobody
worked in; overlapping pauses count once. The report adds the minutes of work (the run minus the pauses), the
stages' minutes counted once (their union minus the pauses) beside the old sum over stages, each stage's own
minutes minus the pauses inside it, and the tokens in total, per stage and outside stages. A file written
before this reads as it did, with `no pause recorded` and `no tokens recorded` and no zeros. The parent card's
Run Measures table says to pass `--tokens` and `--model` at `stage <name> end`, to record the parent's own and
any non-stage agent's tokens, and to record `pause --since-last` first when a stopped run resumes. Proved by
tests on invented events, among them a run with two stage pairs side by side, an overnight pause and a fresh
agent after a lost one. Not tried on a live run. The parent still types each token figure from the agent's
usage report, and has no source for its own tokens. Released in 2.37.0; cost items 1 to 7 are still open.

**Done 2026-11-18 in part** (cost item 5): the first, whole review of a screen stays on the reviewer's declared
model, and every later iteration that reviews only a diff (a fix round after Stage 5, the owner's
change-of-look round) is dispatched with `model: sonnet`, which overrides the declared one. The rule is a
sentence in the workflow manual's Loop Handling (Diff-only review) and in the `modernize-screen` and
`review-screen` skills; `stage <stage> end --model sonnet` records which model reviewed. No new field. It has
not run on a real screen yet, so whether a diff-only review on the middle model finds what the larger one
would is still the one measurement above; items 1 to 4, 6 and 7 are still open.

| Stage | Agent (model) | Tokens | Note |
| :--- | :--- | :--- | :--- |
| pre-flight | gate-runner (haiku) | about 20k | |
| 1 and 2, then the examine round | planner (opus) | about 367k | 331k for the first pass |
| legacy half of parity | tester (sonnet) | about 393k | 50 cases on copies of the legacy files, 36 minutes |
| 3a | backend-coder (sonnet) | about 203k | started again from nothing after a usage limit |
| 3b, then the review fix round | frontend-coder (sonnet) | about 292k | 260k for 3b |
| 4a | tester (sonnet) | about 419k | |
| 4b | tester (sonnet) | about 350k | |
| 4b fix round, fresh agent | tester (sonnet) | about 149k | the first agent could not be resumed (A145 gap 24) |
| G4 and the record | gate-runner (haiku) | about 16k | |
| 5, iteration 1 | reviewer (opus) | about 294k | |
| 5, iteration 2, diff only | reviewer (opus) | about 211k | |
| total | | about 2.7M | an earlier list screen with no report: 1.19M |

Where it went:

1. The scope named no report, so the legacy sample was captured after Stage 2: a planner examine round and
   a second G2 run (A145 gap 8).
2. Each round of the frontend test stage ran the whole e2e suite (A146).
3. Each dispatch read its card, its brief and the screen's contract again. The contract was 50 kB. A fresh
   agent after a lost one paid this a second time.
4. The worktree had no backend, and every brief overrode four commands (A145 gaps 1 to 6).
5. Both review iterations ran on the largest model. In the owner rounds a diff-only review on the middle
   model took about 3.5 minutes and found what the larger model's review found (one comparison, one diff).
6. An owner's change is routed through whole stages. Removing one cell background took a frontend coding
   stage of 9 tool calls, then a frontend test round of 13 to 22 minutes with the whole suite, then a
   review. A second change, to a shared component, rewrote 28 screenshot baselines across five screens.
7. The first owner review page had 27 answer lines (19 decisions and 8 errata; one was answered `change`).
   The owner needed a summary and a helper that answers a group at once before answering them.

What the measure still lacks:

- The parent's own tokens have no source yet: the figure is typed, with `tokens N --who parent`, from
  whatever the harness shows, and a run that never records it leaves the total without its largest part.
- A pause is recorded by the parent after the stop. A run that was never resumed through the parent, or a
  parent that forgot `pause --since-last`, still counts the stop as work.

Not yet known:
- how much of the 2.7M is the report (the earlier screen had none) and how much is the gaps above;
- whether the middle model's diff-only review holds on more than one diff;
- what a narrow route for a change of look would be allowed to skip without weakening G4;
- the smallest part of the contract each stage needs.

### A146 - a screen's code was checked by the same tests several times, and three minutes of each check was setup

**Measured 2026-11-13 on a live project**, the screen of A145. Nothing below is built, except item 1 of
"What the kit could take" (next paragraph).

**Done 2026-11-13 in part** (item 1): `modernize/scripts/screen_specs.py` selects the e2e specs of Stage 4b
from the changed paths, and the workflow manual, the tests template, the test-screen skill and the tester
agent use it. It needs the config row `FE_E2E_SPEC` (a screen's spec path), and reads two optional rows,
`FE_E2E_SPEC_ARGS` and `FE_E2E_SELECTS_NONE`. A module's folders come from `PROJECT_CONFIG.md`, as
`plan_batch.py` reads them. Proved by tests on a synthetic repository, not by a run on a project: how often
the selection is wider or narrower than the project's own map is not measured. Items 2 and 3 are not built.

**Done 2026-11-16** (item 1, per-screen declaration): the first real project showed the module default and
the single `FE_E2E_SPEC` pattern are not enough. Every screen sat in one module, so any change selected every
screen; spec files were not named after the screen key; each screen owned its own folders and files in a
layout no registry value named; and one backend app held per-screen files that a shared URL file imported.
The registry's Active Screens table now takes two optional columns, `e2e_spec` and `owns`, and
`screen_specs.py` reads them: a screen's own spec and owned paths, a backend file matched to its importers by
file instead of by module, the whole suite whenever a path or an importer is not placed. Proved by tests on
invented repositories; it has not run on a real project yet, so how close the declared ownership is to what
a change really touches is not measured. Released in 2.38.0; items 2 and 3 are still not built.

The project has its own runner for a change before it leaves a machine: a clean clone of the committed
HEAD, the CI images, a throwaway database, and four jobs (schema, backend tests, lint, e2e). A small file
maps each e2e spec to the folders its screen owns; a change to shared frontend code or to the runner
selects every spec, and the files that only register a screen select none. Through that runner:

| e2e run | Tests | Total | Tests only | Setup |
| :--- | :--- | :--- | :--- | :--- |
| the whole suite | 223 | 495 s | 5.4 min | about 2.9 min |
| the screen's own spec | 71 | 307 s | 2.1 min | about 3 min |
| another screen's spec | 23 | 214 s | 44 s | about 2.8 min |

The jobs are the checks the kit's stages already run on the development stack (`LINT_CMD`, `TEST_CMD`,
`schema-diff`, `FE_LINT_CMD`, `FE_E2E_TEST_CMD`). So one screen's code met the whole e2e suite in each
round of the frontend test stage, again in the merge request's pipeline, and again before a push. The two
differ in purpose: the kit verifies a screen while it is built and writes evidence for the gates; the
runner checks any change, shared code and other people's work included, and writes none.

What the kit could take:

1. Spec selection by changed paths in the frontend test stage: the screen's own spec plus the specs the
   change selects, in place of "the whole suite once". The registry holds each screen's `module` and
   `fe_route`, not its frontend folder: the folders of a module come from `FE_PAGE_DIR/<module>/`,
   `FE_API_DIR/<module>/` and `BACKEND_ROOT/<module>/`, shared by every screen of the module, so the map
   is derived from the registry and `PROJECT_CONFIG.md` instead of a file kept by hand. Shared code
   selects the whole suite.
2. Evidence reuse: when a screen's evidence stamp is at the commit being pushed or merged and its results
   are green, a pre-push or merge check skips that job.
3. A clean-clone runner generated from `PROJECT_CONFIG.md` keys (images, the database service, the lint,
   test and e2e commands), with a setup cache. Setup is about three minutes of every run whatever the
   number of tests, so this is the largest single cut.

Stays with the project: the CI provider's files, runner registration and who runs where, and the team's
merge request rules.

Not yet known:
- how often a change inside one screen's folders breaks another screen's spec; the workflow manual says the
  whole suite "found nothing on measured runs", and no count is recorded;
- what the three minutes of setup are made of, so what a cache would save;
- whether a stamp at the same commit is enough for reuse when the results came from the development stack
  and not from a clean clone;
- the project's runner lints the frontend only; whether a generated runner should refuse to be written
  without a backend lint job.

### A145 - the first screen run with its code in a worktree: the parent built the backend by hand, and every stage overrode the kit's commands

**Measured 2026-11-12 on a live project**, kit 2.35.0, one screen (a list with one editable date and one
printed report) taken from scope to the owner review with its code in a `dev_stack.py worktree`. It is the
first run that recorded its measures:

```
questions put to a person: 2
minutes: 1313.7 from the first event to the last; 2480.8 inside stages
gates passed first time: 4 of 5 (G1 pass, G2 fail (then pass after 2 runs), G3 API pass, G3 UI pass, G4 pass (then pass after 2 runs))
```

**Done 2026-11-13 in part** (gaps 8, 11 and 12 below): the scope prints an `Outputs` line from the form's
definition in the bundle, `screen_verify.py` stops when it is given no result file and the parent card gives
its arguments, and the owner review steps give `--repo`. Gap 8 was run once on the workspace of this run and
named the screen's report; it reads the form's own text only, so a report opened by a module the form calls
is still not named. Gaps 11 and 12 are proved by tests and by reading, not by a run.

**Done 2026-11-13 in part** (gaps 3 and 4 below): `dev_stack.py up` stops before it creates a network or
a container when a service has a fixed address its network cannot hold, and names the service, the address,
the network and the command to run (it never picks a subnet); `status` reads the state of every service,
so a service `up` did not create, or left on an earlier configuration, fails the check; `schema-diff` runs
`docker run` of the backend image and reads its configuration from the main checkout, so `--repo
<worktree>` measures the worktree's branch. Proved by tests with docker faked, and `--local` on a real git
worktree. No run was made against real docker: that a missing subnet is what docker refused in the live run
comes from reading the code, and the `docker run` of `schema-diff` and the `ps` and `config --hash` output
formats it reads were not tried on a live stack.

**Done 2026-11-13 in part** (gaps 1, 2 and 5 below): `dev_stack.py worktree up <branch> --backend` starts a
backend container of the worktree with its code mounted, copies the local development database into
`<database>_wt_<slug>` (`--db shared` uses the main one and runs no migrations; `--fresh-db` copies again),
copies the git-ignored migration files from the main checkout without overwriting, runs `MIGRATIONS_POLICY`'s
steps in the container, and points the worktree frontend at it (the compose environment values that name the
backend are rewritten; `WORKTREE_FRONTEND_ENV` and `WORKTREE_BACKEND_ENV` cover the rest, and `up` stops when
nothing points the frontend at it). `worktree exec <slug> --backend` (or `--service <name>`) reaches it, the
e2e runner follows it, and `worktree down` drops only the copy `up` made, saying what it removed and left.
One new standing permission row covers a worktree's containers and database copy; the parent card asks once,
the script does not read it. Proved by tests with docker faked. No run was made against real docker or a
real database: the `docker create` and `pg_dump`/`pg_restore` commands, the health and database checks, and
the Host and origin checks of a real backend are not tried. The first live run should be a screen with backend
changes, started with `up --backend --dry-run`.

**Done 2026-11-13 in part** (gap 23 below, with A147): `screen_metrics.py pause` records an interval nobody
worked in, and the report subtracts the pauses from the run's minutes and from the stages'. Proved by tests on
invented events, not by a live run.

**Done 2026-11-13 in part** (gap 6 below): `stage_brief.py --docs <docs> --screen <screen> --stage <card>
--worktree <slug>` prints `LINT_CMD`, `TEST_CMD`, `FE_LINT_CMD` and `FE_UNIT_TEST_CMD` written as `docker compose
... exec|run <service> <command>` as `dev_stack.py worktree exec <slug> --service <service> -- <command>`
(carrying `-e`, `-w` and `-u`), and `FE_E2E_TEST_CMD` as `worktree e2e <slug> --`, which takes the spec paths
`FE_E2E_SPEC_ARGS` adds, `append` or `after --`. A command it cannot rewrite with certainty (not a compose
`exec` or `run` line, a shell pipe, redirect, expansion or glob, an option `worktree exec` has no equivalent for)
is printed as it is, with the reason and a warning that a docker line run as it is reaches the main stack's
containers. The script runs no command: it finds the main checkout by reading the `.git` files. Proved by
tests with docker faked: the printed arguments are fed to `worktree_main` in a dry run and name the worktree's
container. No run was made on a real project. A service the line names that is neither the frontend nor the
backend service is rewritten and then refused by `worktree exec` when it runs, because the script does not read
the compose file. `plan_batch.py` and the group envelope still copy the five commands as configured. Running the
brief on a real project's config found that `TEST_CMD`, written as the config template asks (`... ./scripts/test.sh
<module_path>`), was kept as configured because a whole `<name>` argument was read as a redirect; it is now a
placeholder, printed unquoted for the agent to fill in, and a real redirect still keeps the line.

**Run 2026-11-13 against a real stack.** The first run on the project's own compose file was
`worktree up --backend --dry-run` and `status`; `up --backend` itself ran later the same day, with the fixes
below (see "Real run of the fixed code"). The dry run printed
`-v <key>:<target>` for a named volume of the backend service: the compose key, not the volume's Docker name
(`<project>_<key>` unless the file gives a `name`), so docker would have made a new empty volume that nothing
removes. `status` waited 900 s for a frontend, with that value also the timeout of every request of the warm-up,
and printed nothing meanwhile (block-buffered); it asked for `/` where the frontend is served under
`FE_ROUTE_BASE`; and it failed a stack that had run for hours, on two fixed addresses outside the shared
network's subnet (the containers ran on that network with other addresses) and on a "container of an earlier
configuration" that only meant the image had been rebuilt, blaming an `up` nobody had run. Fixed in the next
release: named volumes are mounted by their resolved name (the frontend and the e2e runner share them) or, for the
worktree backend, are its own empty volumes made by `up` and removed by `down`; a key the config cannot resolve
stops the run; each request has a 15 s timeout, output is line-buffered and `status` waits 30 s unless a flag
says otherwise; `status` and `up` use `FE_ROUTE_BASE`; a changed configuration and an address `up` would refuse
are warnings in `plan` and `status`, and only a missing container or one stopped with an error fails them. Proved
with docker faked only.

**Real run of the fixed code, 2026-11-13, one real project.** `worktree up --backend` ran for real for the first
time. It exited 0 in 117 s. The database copy took 4 s for a development database of about 9 MB. Four git-ignored
migration files were copied and are byte-identical to the main checkout's. `makemigrations` generated the
branch's one new migration in the worktree only, and `migrate` applied it to the copy. The backend answered its
health path, and Django reported the copy's name as its database. The frontend answered under its base path with
its API address pointing at the worktree backend. The backend's own volume was mounted empty, and the main
stack's volume was mounted in neither container. `worktree exec` worked in its three forms (`--backend`, the
frontend default, `--service <backend service>`). `status` on the main stack exited 0 in 6 s before the worktree
ran and in 17 s while it ran, with the stale-configuration and fixed-address conditions printed as warnings.
`worktree down` exited 0 in 21 s. It removed the two containers, the database copy, both volumes and the worktree
folder. Afterwards the project's git state, the containers (same ids and states), the shared network's members,
the volume list, the database list and sizes, and the main database's table count and migration history were the
same as before the run. Not run: the backend test command in the worktree, the e2e suite, `--db shared`,
`--fresh-db`, `down --force`, and two worktrees at once. The run showed three gaps, numbered 31 to 33 below; none
was fixed that day.

**Done 2026-11-17 (gaps 31 to 33):** `worktree down` also drops `test_<copy name>`, the database the test runner
makes for the copy, in the same container and the same way as the copy, and says `removed database ...` or
`absent` on its own line. It drops that exact name only, never a pattern; a name past PostgreSQL's 63
characters is not dropped (the cut name could be another database) and `down` exits 1; with `--db shared` it says
nothing about test databases. `worktree up` creates the frontend's `node_modules` volume with
`docker volume create --label ak.worktree=<slug>` before `docker run`, or reports it `present`. The template's
permission row states its limits as the limit granted, and names the test database among the databases it covers.
Proved by tests with docker faked; no run was made against real docker or a real database, so that a test
runner's database is named `test_` plus the copy's name on a real project is read from the gap, not measured again.
The worktree section's wording of the workflow manual was made clearer the same day (2026-11-17): the commands and
files it names, one rule for when to use `--backend`.

The other gaps are not fixed. Each gap made an agent or the parent guess, re-derive something, or wait.

Worktree and stack (the backend half of A143):

1. `worktree up` starts a frontend container only. The parent started a backend container from the backend
   image by hand, with the worktree's `backend/` mounted on its own port, gave it a copy of the development
   database, pointed the worktree frontend's API address at it, and added the worktree frontend's origins to
   the backend's allowed origins.
2. `WORKTREE_COPY_FILES` copies `.env` files, and nothing copies migration files a project keeps out of git
   (`MIGRATIONS_POLICY` per-environment). A worktree backend without them cannot migrate.
3. `schema-diff` cannot target a worktree's container. The backend coder and the reviewer each rebuilt its
   steps by hand.
4. `up` and `schema-diff` fail on a service that has a static address on an external network ("no configured
   subnet contains IP address"), and `status` then reports the stack healthy (see A119).
5. `worktree exec` reaches the frontend container only, so backend lint and tests in a worktree have no kit
   command.
6. `stage_brief.py` prints the main stack's `LINT_CMD`, `TEST_CMD`, `FE_LINT_CMD` and `FE_E2E_TEST_CMD` for
   code that is in a worktree. Every dispatch overrode them by hand.
7. `worktree e2e` printed nothing for about 15 minutes while the test runner's image (1.5 GB) was pulled.

Cards and scripts:

8. `screen_scope.py` prints no line of the outputs a screen produces. The scope never named the screen's
   report, so the step "look for a sample of every report the scope names" did not fire; the planner found
   the report in the form's code, and G2 failed HIGH.
9. The backend test card does not say to remove the startup form through DAO and relink the linked tables
   before Access opens a copy. The copy's opening code relinked a table from a drive that was not there: a
   modal error dialog, then a VBA break, reached the person's desktop.
10. The kit has no reader for the rows a report prints. An earlier screen inferred the print order from
    images, and the inference is wrong past the first page; this run's tester exported the report as RTF.
11. The parent card does not give `screen_verify.py`'s arguments. It takes the result files (`--parity`,
    `--rule-tests`, `--canary`, `--output-screen`), not `--docs`. A gate-runner given the arguments the other
    gates take ran G4 on no input and reported a false HIGH.
12. `owner_review.py write` and `check` read baselines from the repository found from `--docs` unless
    `--repo` is given, and the parent card's command shows no `--repo`. With the code in a worktree the page
    said "fix required" ("no committed baseline", 17 times) until it was written again with the worktree.
13. `adr.py` cannot amend a recorded entry's wording: a corrected cause sentence took a new id and a
    `supersede`, twice in the run. `supersede --by` asks for the person who decided, which a stage agent
    does not have.
14. `errata.py record` has no field that says whether a correction was measured or inferred.
15. The backend coding card says "lint in check mode"; the project's lint script formats the whole backend.
    Nothing checks that `LINT_CMD` only checks.
16. For code with its own container, no documented command runs the canaries. The tester built `docker run`
    lines from the container's image, network and environment.
17. The scripts that replay new cases against the legacy and the new code exist only in an earlier screen's
    evidence folder. The kit has no template for them.
18. `screen_parity.py` compares bytes, so a legacy file written with CRLF differed from the same rows
    written with LF.
19. A script given `--docs <relative folder>` works only from the checkout root. A gate-runner whose shell
    started in the worktree failed, and one `--write` ran against the wrong folder.
20. The frontend test card gives no JUnit file name and no copy step, and the test runner empties its
    results folder on each run. A first run that writes missing snapshots still exits non-zero.
21. The card says to read a screens manual the project does not have, and the project's design document
    was stale against the look already merged.
22. The plain-language hook blocked writes of the review template's own word "should-fix", and of the
    kit's own registry and issue-log text.

Run measures (the measure itself, Stage 0):

23. A usage limit stopped four stages, one of them twice. `screen_metrics.py` counts the pauses, a night
    among them, as stage time, so "inside stages" is larger than the run. It has no pause event.
    **Done 2026-11-13** (A147): `pause` records the gap, and the report gives the minutes of work and the
    stages' minutes counted once, with the old sum beside them.
24. After a session restart one stage's agent could not be resumed ("No transcript found"); a fresh agent
    repeated its context. The parent card has no resume step for this (see A142 gap 3).

Owner review, and the round after the owner asked for a change of look (added 2026-11-12):

25. `owner_review.py read` takes `--docs`, `--screen`, `--by` and `--date` only; `write` also takes `--ak`
    and `--repo`. A brief that passed `read` the arguments of `write` stopped with exit 2.
26. After `read`, every parity difference answered `accept` prints "run parity and G4 again". The routing
    table for a change of look names the frontend coding stage, the frontend test stage and a diff-only
    review, and no stage that runs `screen_parity.py` and `screen_verify.py` again.
27. `errata.py apply` found no patch for any of the 16 accepted rows of two screens. An accepted erratum
    stays `accepted` for a person, and the kit gives that person no command or checklist for the
    investigation text it corrects.
28. A cell's background changed from one pale colour to another, and the test runner's default screenshot
    tolerance passed the old baselines, so "update the changed snapshots" would have rewritten nothing. The
    tester deleted every baseline and wrote them again. The card has no step for a change of look below
    the tolerance.
29. `screen_record.py --stamp` stamps the shared checkout's HEAD unless `--repo <worktree>` is passed
    (the same default as gap 12).
30. The worktree's frontend container served the old stylesheet after the coding commit, until the tester
    restarted it. No step says to restart the worktree frontend after a code change.

Worktree backend, first real run (added 2026-11-13):

31. A backend test run in the worktree makes the test runner create a test database for the copy
    (`test_<copy name>`) in the main stack's database container, and `worktree down` does not drop it. An
    earlier screen run left one behind.
32. The frontend's `node_modules` volume carries no `ak.worktree` label, because `docker run` creates it, so the
    worktree's volumes cannot all be found by label.
33. The permission row of the `PROJECT_CONFIG.md` template starts its limits with "e.g.", which reads as an
    example and not as the limit granted.

Not yet known: how many of the 2480.8 minutes were work, and whether gaps 1 to 6 are one change (a worktree
that carries the whole stack, with `stage_brief.py` printing that stack's commands) or several.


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
  mock the API, so the worktree shared the main stack's backend (A145 built it, `worktree up --backend`, not
  yet run against real docker);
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

**Done 2026-11-18 in part:** `dev_stack.py status --no-warm` skips only the frontend warm-up (it can take
minutes after a code change) and keeps every other check and the exit codes, so it is quick enough to run
before each command. The workflow manual's "Stages, Artifacts And Closing Gates", which every stage card
holds, tells a stage to run it before `LINT_CMD`, `TEST_CMD`, `FE_LINT_CMD` or `FE_E2E_TEST_CMD` and, on a
non-zero exit, to report the stack as down with the lines `status` printed and not to report lint or tests as
failed. From a worktree the same check runs against the main stack, whose database container holds the
worktree's database copy; `worktree exec` already refuses a stopped worktree container. Tests cover the flag.
It has not run on a real screen yet: whether stage agents run the check as written, and whether the sentence
is read before the command, is not seen.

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
