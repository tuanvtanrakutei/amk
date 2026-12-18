# Roadmap

Audience: person

Where the kit goes from an agent plugin to an automated modernization app: first complete
enough for the projects that already use it, then packaged as an app, then ready for public
use, then extended. State as of 2026-11-11, release 2.34.1. This file is the plan; the
evidence for each item stays in `plugins/ak/BACKLOG.md` and `plugins/ak/modernize/BACKLOG.md`
under the ids cited here.

Nothing in this file is built until its stage is started. Three decisions at the end are
still open.

## Where the kit stands

- It ships 13 skills, 6 agents, about 80 scripts and 124 test files; CI runs on Windows, Linux
  and macOS; it installs on Claude Code and Codex.
- The whole route has run for real: five-phase investigation, bootstrap, then the per-screen
  pipeline (plan, code, test, review, owner review).
- It is still a plugin, not an app:
  - an agent runs scripts through a shell and parses markdown tables (A138);
  - a stage card weighs 85-176 KB (A141);
  - installation needs a manual `pip install`;
  - there is one source (Access) and one target (Django REST + React).
- Measured on one real screen run (A145). As of 2026-11-17, releases 2.36.0 to 2.38.0 shipped the fixes
  that run asked for (under Stage 1 and Stage 2 below); none of them has run in a second screen run yet,
  so A141 to A143 stay open.
- Still open: gate G4 is run by a project's own script (A86), the runtime capture does not
  follow a form's opening code (A93), and deployment and environments are deferred (A87).
- The backlog was split on 2026-11-11: of its 116 entries, 64 still named work to build and
  stay in `plugins/ak/BACKLOG.md`; 52 are closed and moved, whole, to
  `plugins/ak/BACKLOG-ARCHIVE.md`. The table under "Open backlog entries by stage" gives each
  open entry a stage.

## Stage 0 - Agree the measure

- Define "95% automated" as numbers a run records: questions put to a person per screen,
  minutes per screen, share of gates passed first time.
- Split the backlog into this roadmap, the entries still open, and an archive of closed ones.

Done when: a screen run prints the three numbers, and every backlog entry is either open with
a stage in this file or archived.

State, 2026-11-11:

- Built: `modernize/scripts/screen_metrics.py` records a run's events (a stage starting and
  ending, a gate's result, a question put to a person) and `report` prints the three numbers
  from them. The workflow manual tells the run's parent when to record each one (Run Measures).
- Done 2026-11-12: the first real run recorded its events and printed the three numbers
  (A145): 2 questions put to a person, 1313.7 minutes from the first event to the last, 4 of 5
  gates passed first time. Stage 0 is closed.
- Known weakness: the minutes include every pause. A usage limit stopped that run several
  times, one of them overnight, so its minutes say little about the work; a pause event is
  needed before minutes are compared between runs (A145, gap 23).
- Built 2026-11-16: `screen_metrics.py` can now record tokens and pauses (A147), and the report
  tells the minutes of work and the stage minutes counted once. No real run has used either yet.
- Known weakness: the parent records the events, so an event it forgets is not counted. A gate
  script recording its own result, and a hook counting the questions, would remove that; neither
  is built.
- Built: the investigation backlog is split, as above. `modernize/BACKLOG.md` (147 lines) was
  not split.

### Open backlog entries by stage

Each entry was read whole and placed by what it still asks the kit to build. An entry that only
waits for a measurement on a run, or leaves its remainder to a project or a person, is archived.

| Stage | Entries |
| :--- | :--- |
| 1 - the pipeline and the investigation output a project relies on (55) | A149, A148, A145, A143, A142, A139, A134, A132, A125, A124, A122, A119, A118, A117, A116, A115, A111, A110, A109, A108, A107, A106, A105, A101, A93, A92, A91, A90, A89, A87, A86, A85, A84, A83, A77, A66, A61, A60, A58, A57, A56, A51, A41, A40, A39, A36, A34, A24, A22, A19, A16, A15, A14, A13, A12 |
| 2 - machine seams, packaging, measurement (11) | A147, A146, A141, A140, A138, A123, A114, A103, A88, A75, A70 |
| 3 - public readiness (3) | A81, A76, A62 |

Stage 1 holds 55 entries, too many to be one piece of work. Their order is under "Order of the
Stage 1 entries" below.

## Stage 1 - Complete for the first projects

The first project that uses the kit runs every one of its screens through the pipeline.

- Measure A141-A143 on real screen runs and close them.
- Run a multi-screen batch unattended (A125).
- Move gate G4 into the kit, so no project script performs it (A86).
- Finish the runtime capture where a form's opening code changes what is shown (A93).
- Hand a build over to staging: show that it runs in the customer's image and what "ready for
  stage" means (A87).
- A project-level status view: which screen is at which stage, and what waits on a person.

Done when: a project finishes all its screens with the Stage 0 numbers recorded for each.

### Order of the Stage 1 entries

Ordered 2026-11-11. Four waves, each done before the next is started; inside a wave the rows are
in order. The rule: first what stops or misleads a screen run today, then what lets a wrong
screen pass its gates, then the investigation output a screen plan is written from, and last
what only the next application's investigation needs.

How far to trust it: each entry was placed from the one-line summary of its remaining work made
when the backlog was split, not from a second reading, and no entry's size was estimated. A real
screen run outranks this table: an entry a run trips on moves to the top of Wave 1.

**Wave 1 - a screen run stops, waits or reports the wrong thing (14)**

| # | Entry | What is left | Why here |
| :--- | :--- | :--- | :--- |
| 1 | A143, A145 | Done: in A145 gaps 1 to 6, 8, 11, 12, 23 and 31 to 33 (a worktree backend with its own database copy, the brief's worktree commands, the report named in the scope, the parent card's arguments for G4 and the owner review); the worktree backend ran once for real. Left: the rest of A145, and a second screen run that shows the fixes work | The first measured run built the backend by hand, overrode every command, and failed G2 and G4 once each for these reasons |
| 2 | A148 | A later record cannot bring an object back into scope, a hand-written decision cannot become evidence, and the registry has no place for a dropped screen: built 2026-11-18, not run on a project | A customer changed scope after screens were built, and the kit could not say so |
| 3 | A149 | 23 gaps of the first run on 2.40.0: a work item of a partial screen, the capture scripts, a worktree with the docs outside it, an owner review held in chat, errata fixed by hand | The first measured run of the new kit still met them |
| 4 | A119 | The gates' lint and test commands do not check the stack first | A stopped database is reported as failing tests |
| 5 | A84, A85, A86 | Nothing enforces G4; a result's age is not checked; parity is read, not run; citations are read for Python only | A green G4 that nothing ran is the costliest wrong answer in the pipeline |
| 6 | A111 | A pipeline stop is not recorded as state; there is no run-state file | The status view of this stage, and Stage 2's run state, are built on it |
| 7 | A125 | The unattended batch runner was never run against the real command line | Finishing every screen of a project needs batches nobody watches |
| 8 | A142 | Ten gaps of the first run on 2.31.0 | Each made an agent guess or wait |
| 9 | A132 | About 26 gaps of the second list screen's run | The same; sort them first, since some may be closed by later work |
| 10 | A117 | A repeated flag replaces the one before it | Small, and it silently drops a suite's results |
| 11 | A122 | The Stop plan check has no test that finds a real G2 finding; `refresh` not run on a live stack | A gate with no failing test is not known to work |

**Wave 2 - a wrong screen can pass (9)**

| # | Entry | What is left | Why here |
| :--- | :--- | :--- | :--- |
| 1 | A115 | A report's printed output: no PDF on the oldest runtime, comparison by eye, no field mapping for parity | A screen that prints has no machine check of the print |
| 2 | A118 | G3 cannot see a state shown at the wrong moment | A defect five review iterations passed |
| 3 | A116 | No gate reads the release-gate row for a permission code | A screen can ship denying every caller |
| 4 | A93 | The runtime capture does not follow a form's opening code; reports are not captured | The picture a screen is built from can be the wrong one |
| 5 | A106 | The to-be ignores a decision that changes behaviour | The plan draws what was decided against |
| 6 | A92 | The to-be has no design-system renderer and is not editable | After A106, which fixes what it shows |
| 7 | A139 | The batched prose rewrite after an erratum is a manual step | A corrected fact stays wrong in prose |
| 8 | A134 | A resolved issue row citing a plugin script is reported as stale | A false finding teaches people to ignore the check |
| 9 | A87 | The chain to staging: one local command, parity on real data, the build-context check | Last in the wave: it needs screens that are otherwise finished |

**Wave 3 - the investigation output a screen plan is written from (13)**

| # | Entry | What is left | Why here |
| :--- | :--- | :--- | :--- |
| 1 | A105 | A recordset opened on a concatenated string is unattributed; dataflow across procedures | Writers and joins are undercounted, so a plan misses a table |
| 2 | A109 | Join direction and sample uniqueness are not read | The same catalogue, the next error |
| 3 | A90 | A form and a report sharing a name share one id | Two screens collapse into one row |
| 4 | A83 | A row source assigned in code is not resolved | A list's source is missing from the screen's facts |
| 5 | A91 | A report is not drawn; conditional formatting is not read | The wireframe of a printing screen is blank |
| 6 | A77 | No test compares the control-type table with the enumeration | Two codes were wrong once; the rest were checked by hand |
| 7 | A66 | An export row with no destination prints an empty cell | Small; needs the runtime behaviour confirmed first |
| 8 | A107 | Narratives print a proposed name, not the accepted one | A reader sees a name nobody agreed to |
| 9 | A110, A108 | A phase is not checked against the decisions and errata taken after it | A phase can contradict its own register |
| 10 | A101 | No command adds an observation or closes a question by a decision | Both are still typed into registers by hand |
| 11 | A124 | The connector step was never run; Phase 3 seed rows with no workflow id | Needed only where answers arrive through a connector |
| 12 | A89 | Links to declared databases unresolved; no backend role proposed | Mostly first-day work on a new application |

**Wave 4 - only the next application's investigation needs it (19)**

| # | Entry | What is left | Why here |
| :--- | :--- | :--- | :--- |
| 1 | A22, A16 | Nothing to build: a person runs the exporter, or a re-assembly, and the entry closes | Cheapest to close; do them at the next acquisition |
| 2 | A61 | The bundle records no acquisition id; sessions are picked by modified time | The wrong session can be read without a sign |
| 3 | A15, A51 | No check that an export is complete; a hand-edited exporter is not detected | An incomplete input looks whole |
| 4 | A39, A40 | Duplicate links and specifications are counted twice | Every count built on them is wrong |
| 5 | A36 | A name inventory satisfies the UI definition, so Phase 2 reads ready | Still undecided: needs a decision before any build |
| 6 | A41 | The redacted connections file is always empty | External systems are found by hand |
| 7 | A24 | A sample that disagrees with a declaration reaches no catalogue | Needs a design decision first |
| 8 | A34 | The DAO open is not retried; the cause is unknown | Intermittent; the guards already refuse a bad result |
| 9 | A19 | Workflows need another collection route; phases 4 to 6 are not moved after collection | Large, and the least defined |
| 10 | A12, A13, A14 | The identifier register is scraped, not written at allocation; nothing checks the checkers; a narrative's total is not compared with the catalogue | The apparatus verifies itself |
| 11 | A56, A57, A58, A60 | Conformance checks missing for names, risk sections, answerable questions, carried items | Phase hygiene; none blocks a screen |

## Stage 2 - From plugin to app

- One MCP server and one command line over the same workflows, each tool with an input and an
  output schema, so an agent no longer guesses the shape of a markdown table (A138).
- `ak setup` and `ak doctor`: one command installs, one checks Python, the Access runtime,
  PowerShell and Docker. No manual `pip install`.
- A summary first and a lookup on demand in place of the large stage cards (A141).
- Run state at project level, and headless runs from CI or an agent SDK.
- A small web page for the owner: the decision queue, screen review, and the changes to each
  phase.
- Each run records its measurements without being asked.

Started: A146 item 1, spec selection for Stage 4b, with a per-screen declaration in 2.38.0, and the
measure of A147 (tokens and pauses, 2.37.0) are done. Neither has run on a real project yet. The other
items of A146 (2 and 3) and A147's cost items 1 to 7 are open.

Done when: a new project goes from install to its first accepted screen with no script typed
by a person.

## Stage 3 - Ready for public use

- A synthetic sample application that runs end to end, from a database to accepted code, and
  a documentation site (English, Vietnamese, Japanese).
- A CI lane that runs the live extraction against a synthetic database on a Windows runner;
  today it is run by hand.
- A security review: redaction, and no customer name, id or count anywhere in the repository.
- Eval suites for the skills.
- Verify the single-stage skills again on Codex (modernize backlog G10, G11).
- Issue templates, a responsible-use note, release automation.

Done when: a stranger installs the kit, runs the sample to the end, and CI proves the
extraction on every release.

## Stage 4 - Extend

- Target profiles other than Django REST + React, and sources other than Access.

Started only when a real user asks for one.

## Ideas taken from another project

The stage 2 and stage 3 items borrow their shape from `morluto/rea`, an agent plugin for
reverse engineering. It is an acknowledgement of ideas only: nothing of it is a dependency
and none of its source is included.

| Its idea | Here |
| :--- | :--- |
| One MCP server and one CLI over the same workflows, with schemas | Stage 2, typed tools |
| `setup`, `doctor`, `update` as single commands | Stage 2, `ak setup` and `ak doctor` |
| Evidence that states its limits, coverage and unknowns; a summary first, pages after | Stage 2, summary in place of stage cards |
| CI lanes that run against real targets | Stage 3, live extraction lane |
| One folder per feature (spec, plan, tasks, verification), a roadmap, decision records | Stage 0, backlog split |
| A website, worked showcases, a README in several languages | Stage 3, sample application and site |
| Fidelity comparison and an obligation ledger | Parity and rule coverage exist; Stage 1 reports them per project |

## Open decisions

| # | Decision | Proposed |
| :--- | :--- | :--- |
| 1 | What "app" means | Keep the plugin as the core; add the MCP server, the command line and a small owner page. A standalone app would rebuild the agent orchestration the hosts already provide. |
| 2 | Scope of the first public release | Access to Django REST + React only; other targets wait for Stage 4. |
| 3 | When to go public | After the first project finishes, so its measurements are the showcase. |
