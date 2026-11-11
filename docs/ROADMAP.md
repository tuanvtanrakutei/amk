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
- Not yet measured on a real screen run: A141, A142, A143.
- Still open: gate G4 is run by a project's own script (A86), the runtime capture does not
  follow a form's opening code (A93), and deployment and environments are deferred (A87).
- The backlog cannot serve as a roadmap: 116 entries in more than 6,200 lines, nearly all
  under "Open" although many are done.

## Stage 0 - Agree the measure

- Define "95% automated" as numbers a run records: questions put to a person per screen,
  minutes per screen, share of gates passed first time.
- Split the backlog into this roadmap, the entries still open, and an archive of closed ones.

Done when: a screen run prints the three numbers, and every backlog entry is either open with
a stage in this file or archived.

## Stage 1 - Complete for the first projects

The first project that uses the kit runs every one of its screens through the pipeline.

- Measure A141-A144 on real screen runs and close them.
- Run a multi-screen batch unattended (A125).
- Move gate G4 into the kit, so no project script performs it (A86).
- Finish the runtime capture where a form's opening code changes what is shown (A93).
- Hand a build over to staging: show that it runs in the customer's image and what "ready for
  stage" means (A87).
- A project-level status view: which screen is at which stage, and what waits on a person.

Done when: a project finishes all its screens with the Stage 0 numbers recorded for each.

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
