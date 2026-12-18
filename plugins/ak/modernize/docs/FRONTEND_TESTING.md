# Frontend Testing Method (Stage 4b)

> **Layer 1 document.** The transferable method for testing a modernized screen's frontend. Commands and paths resolve from `PROJECT_CONFIG.md`.
>
> Per-project specifics — component selectors, service ports, container names, credentials — belong in the project's own testing notes, **never in this document or in a shared plugin.**

Stage 4b of `MASTER_WORKFLOW.md`. Runs beside Stage 4a once both coding stages have closed: it needs a working backend, not 4a's results.

<!-- card: none -->
## Contents

- [Role](#role)
- [Source Of Truth, In Priority Order](#source-of-truth-in-priority-order)
- [The Three Tiers](#the-three-tiers)
  - [The Rule That Matters Most](#the-rule-that-matters-most)
- [The Stack Before The Run](#the-stack-before-the-run)
- [Backend Dependency Pre-Check](#backend-dependency-pre-check)
- [Mocking Principle](#mocking-principle)
- [What Every Screen Must Cover](#what-every-screen-must-cover)
- [Visual Baseline](#visual-baseline)
- [Recording Results](#recording-results)
- [UI States](#ui-states)
- [Relationship To The Pipeline](#relationship-to-the-pipeline)
- [Project-Specific Notes Live Elsewhere](#project-specific-notes-live-elsewhere)

<!-- /card -->
<!-- card: s4b -->
## Role

**You are a tester, not a fixer.** The screen was implemented by someone else, possibly by an earlier pipeline pass.

- Do not fix production code, backend or frontend.
- Do not weaken an assertion to turn a test green. Fix the locator or the setup; if the expectation itself was wrong, that is a screen-plan correction, recorded as a finding.
- Where behavior deviates from the specification, write a finding with root cause, impact, and suggested fix — and stop there.

<!-- /card -->
<!-- card: s4b s5 -->
## Source Of Truth, In Priority Order

1. The screen's tests (`screens/{screen_key}/tests.md`) — the case list, if it exists
2. The screen's contract (`screens/{screen_key}/contract.md`) — the frontend contract: control inventory, interactions, validation
3. Legacy evidence — the exported form, report, and VBA, read with `{{SOURCE_ENCODING}}`
4. Current code — last resort. When used, say so explicitly: *expected behavior derived from the current implementation; no specification comparison performed.* That sentence is the difference between a test that verifies a requirement and one that merely freezes today's behavior.

<!-- /card -->
<!-- card: s4b s5 -->
## The Three Tiers

Classify every assertion, then push it as far up the automation ladder as it will go.

| Tier | Covers | Method | Case id |
|---|---|---|---|
| **UI** | Anything the DOM can observe: rendering, field labels, validation messages, button states, toggles, dialogs, loading and empty states, focus and keyboard behavior, presence of a preview frame | End-to-end browser test via `{{FE_E2E_TEST_CMD}}` | `TC-{SCREEN}-UI-NN` |
| **AUTO** | The **content** behind a report or export: call the real running backend and assert the JSON, then download the real artifact and **parse** it. Column names and order, cell types, blank columns, row sort order, grouping, filter-driven exclusions, totals | End-to-end test plus programmatic parsing of the downloaded file | `TC-{SCREEN}-AUTO-NN` |
| **MAN** | Only what needs human eyes on rendered output: glyph rendering, subtitle and date format strings, header and footer text placement, physical print layout | Manual, with exact steps and the legacy sample to compare | `TC-{SCREEN}-MAN-NN` |

### The Rule That Matters Most

**Do not default report and export cases to manual.** The data feeding a PDF or spreadsheet is fully testable against the live backend. Reserve manual checks for pixels.

This is where most teams quietly lose their test suite. Marking a column-order check as "operator verifies visually" feels reasonable once; after twenty screens it is a hundred manual steps nobody will ever run again, and the column order regresses unnoticed. Parsing a spreadsheet takes a few lines and holds forever.

If a tier-3 case could be answered by parsing a file or asserting a JSON field, it is a tier-2 case that has been misfiled.

<!-- /card -->
<!-- card: s4b -->
## The Stack Before The Run

A browser test that fails before it reaches the screen under test reads as a failure of that screen. Three causes of that were found on a live project, and each costs a full run to recognise:

- **A server that has compiled nothing.** A dev server compiles a module when it is first asked for it, so the first browser test after a start waits for the whole compile inside `page.goto` and times out there. The same run passes on the second attempt, which is how it came to be accepted as "flaky". Run `/ak:dev-stack status` first: it requests the page and what the page imports, so the compile happens before the suite starts, and a module that fails to compile is reported there instead of as a timeout. A suite that still needs a second run has a setup problem to fix, not to repeat: give the e2e config a navigation timeout longer than a cold compile, or a global setup that opens the base URL once.
- **A server serving old code.** On a host whose files reach the container through a bind mount (Docker Desktop on Windows), the dev server may not see an edit and goes on serving what it first compiled. After frontend code changed since the stack started, run `/ak:dev-stack refresh` before the suite; a test that still fails against code that was just fixed is checked against a refreshed server before the code is blamed again.
- **Container paths through a host shell.** Git Bash on Windows rewrites an argument that looks like a path before `docker exec` receives it, so a container path or `/dev/null` becomes a Windows path (once creating a stray file in the project). Prefix such a command with `MSYS_NO_PATHCONV=1`.

<!-- /card -->
<!-- card: s4b -->
## Backend Dependency Pre-Check

Before writing any AUTO test, read the service for calls that reach external systems on every request — a network file share, an SMB mount, a third-party API, a refresh of a cached master table.

If one exists, AUTO tests cannot run against the live backend while that dependency is unavailable. Mark the affected cases pending, file a finding describing the dependency, and say plainly that frontend verification is blocked — rather than reporting a pass for the cases that happened to avoid the dependency.

<!-- /card -->
<!-- card: s4b s5 -->
## Mocking Principle

Mock only as much as is needed to keep the page from crashing, and no more. Over-mocking produces a test that passes against a fiction.

| Target | Treatment |
|---|---|
| Master-data lookups that only populate dropdowns | Mock empty so the form renders |
| The screen's main data endpoint | Empty for the no-data path; one minimal row for the has-data path |
| Export endpoint | Mock a tiny binary only when the assertion is that the call fired |
| Fonts and other assets the renderer needs | **Never mock.** Mocking them breaks the very rendering being tested |
| A popup or new window | Assert its URL, then close it immediately. Do not wait for its content to finish rendering |

For AUTO tier, do **not** mock the backend. The point of that tier is that the real service produced the real content.

<!-- /card -->
<!-- card: s4b s5 -->
## What Every Screen Must Cover

Derive the case list from the contract's control inventory and interaction table — every row appears exactly once in the tier classification. Beyond that, these are always in scope:

- **Render**: title, section headings, field labels, default values on open, required-field marking, action buttons present and correctly enabled or disabled.
- **Validation**: each required field empty produces the specified message, per action button.
- **Four states**: loading, empty result, error and refreshing — each visually distinct. An empty state rendered as a blank region is the single most common frontend defect this pipeline catches.
- **Transitions, not only end states**: hold back the response of a page change (and of every other reload of data on screen) and assert what is shown while it is pending — the previous rows, the busy marker, no loading line. A test that waits for the new page and checks it passes just as well on a table that flickered on the way. Check the case fails against a hook that empties the rows while fetching.
- **Legacy parity behaviors** the contract marked preserved: keyboard navigation, focus order, locked versus disabled fields, message wording.
- **Output path**: for a report or export screen, the request fires with the right parameters, and the returned artifact's content matches the legacy baseline.
- **State screenshots**: a picture of every visible state, compared with the accepted one (Visual Baseline below).

<!-- /card -->
<!-- card: s3b s4b s5 -->
## Visual Baseline

An assertion on the DOM passes on a screen that looks wrong, and a screen judged only from code and DOM assertions is first seen in pictures by the person who has to accept it. So the end-to-end spec also photographs the screen and compares the pictures with the accepted ones.

- **What is captured.** `toHaveScreenshot` of the screen in each visible state: first load with data, empty result, error, refreshing (the response held back, as in the transition case above), and each dialog or panel the plan's interaction table opens. One file per state, `<screen_key>-<state>.png`.
- **Only inside the end-to-end container**, the image `{{FE_E2E_TEST_CMD}}` runs in. Fonts and rendering differ per host, so a baseline made on one host fails on every other.
- **Stable input.** Mask the regions that change by themselves (today's date, a timestamp, a clock), and take the data from the fixtures the UI tier already uses.
- **Candidates and baseline.** `{{FE_E2E_TEST_CMD}}` with Playwright's `--update-snapshots` writes candidates into the working tree. The accepted baseline is what git holds: a candidate is committed with the screen's code once its round is recorded, and becomes the accepted baseline when the owner accepts the screen (§UI States).
- **Never to turn a test green.** Once a round is recorded, do not run `--update-snapshots` to make a failing visual test pass; that is the visual form of weakening an assertion. A visual change needs a new round, which the owner sees on the owner review.
- **Cases and findings.** Visual cases are UI-tier cases (`TC-{SCREEN}-UI-NN`). A failed comparison is a finding, with the diff image Playwright writes as its actual.
- **For the coder.** Each state must settle and hold still: no animation still running once it is shown, and a region that changes by itself is an element of its own, so the test can mask it without masking its neighbours.

<!-- /card -->
<!-- card: s4b s5 -->
## Recording Results

The result files go into the screen's evidence folder (`screens/{screen_key}/evidence/`), and the case list into the screen's tests (`screens/{screen_key}/tests.md`) §Frontend, the same file the backend track uses. Every status line in the tests is generated by `screen_record.py --write --only test`; write none by hand. Keeping one place per screen means the Stage 5 reviewer reads one place and the registry's `status_fe` has a single evidence source.

If the team also wants a spreadsheet view for QA, generate it **from** the result files rather than maintaining it separately. Two hand-maintained records of the same test run will disagree within a week, and nobody will know which one is right.

**The result file is evidence too.** Keep the runner's JUnit result (Playwright: `--reporter=junit` with `PLAYWRIGHT_JUNIT_OUTPUT_FILE=<evidence>/frontend.junit.xml`) in the screen's evidence folder under exactly that name (`screen_record.py` reads no other name for the frontend suite), and name the rule a test proves in its title (`BR-ORD-01: ...`): gate G4 reads titles from the result, not comments from the source, to show which rules an end-to-end test that ran and passed backs. A stubbed spec needs the app's own gates stubbed as well (a permission lookup, say), or every test lands on the gate's page and fails on its first locator.

Every finding carries: case id, expected, actual, root cause where known, impact, and suggested fix. A finding without an expected-versus-actual pair is an opinion.

**A difference from the legacy screen or its output is a decision for the owner, recorded, not asked.** Record it with `adr.py record --kind difference`, its cause in one plain sentence as the answer, and go on; the owner answers it on the owner review (`BACKEND_TESTING.md`, parity, for the parity case and its `proposedDifference`). A legacy fact you measured that the extraction contradicts or lacks is also an erratum (`MASTER_WORKFLOW.md` §Errata).

<!-- /card -->
<!-- card: s4b s5 orch -->
## UI States

How a screen looks is a decision for a person, the owner's, so no agent approves it, and nobody is asked during a stage. On a measured run the owner answered a mid-run sign-off `accepted` without opening the sheet: a question asked in the middle of other work gets a fast answer, not a considered one. So 4b records every state of the built screen, and the owner judges the look once, after Stage 5, on the owner review page, beside the legacy screen (`MASTER_WORKFLOW.md` §Owner Review).

1. Once the suite has run and written its candidates, the tester records the round:

   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_ui_sheet.py" --screen "<screen>" --key <screen_key> \
     --shots <snapshot folder> --record <the screen's evidence folder>/ui-states.json \
     [--ref as-is=<screenshot>] [--ref to-be=<wireframe.html#anchor>]
   ```

   The record, `ui-states.json` in the screen's evidence folder (`screens/{screen_key}/evidence/`), is a list of rounds; each holds the sha256 of every candidate, the file of each state and the snapshot folder. It holds no decision: the owner's answer goes into the owner review. The script also writes a sheet under `<repo>/.ak/ui-signoff/`, the committed picture beside the candidate per state; it is a working view for the coder and the reviewer, never in the documentation (it embeds every picture and the local paths of its references), and nobody is asked to answer it. The tester returns the states that are new or changed, and goes on.
2. The parent commits the candidates of the latest round with the screen's code before the owner review is written. The owner review shows the pictures from the round's snapshot folder, so the page, the round's hashes and the commit are the same pictures; the owner's `FINAL: accept` makes them the accepted baseline.
3. A look change the owner asks for goes back to Stage 3b in one batch with every other look change of the answer, then 4b runs again and records a new round, and one diff-only review iteration follows. That is one **UI round**. Rounds are the owner's loop; they are not Stage 5 iterations.

When every state is unchanged against the committed baseline, no round is recorded. The tester never decides the look; neither does the parent. A screen in Backfill mode gets one round on its current look. Every look question that came up while building is a decision of kind `default` the planner or the coder recorded, and the owner answers it on the same page.

<!-- /card -->
<!-- card: s4b s5 orch -->
## Relationship To The Pipeline

- Runs as Stage 4b, beside Stage 4a once both coding stages have closed (`MASTER_WORKFLOW.md` Rule 2): the screen's own spec twice, then once the specs `screen_specs.py` selects (the whole suite when shared code changed, a path is unplaced or selection is off). A fix round does the same; the whole suite runs once at the code Stage 5 reviews, and again before merge only if code changed after it (`MASTER_WORKFLOW.md` Stage 4b, Fix round).
- A run that finds no test of the own spec is a blocker, not a pass: the command did not take the paths (`FE_E2E_SPEC_ARGS`).
- Ends, for a frontend track, with a recorded UI round (§UI States). Stage 5 does not wait for the owner: the reviewer checks that the committed baselines match the latest round's hashes and does not judge the look.
- Its results are one of the inputs the Stage 5 reviewer checks, alongside the backend test results.
- It does not set `status_fe` — only a Stage 5 approval does that.
- Findings that affect more than one screen, and defects left open, are returned as intended `Known_Issues.md` rows; the parent writes them.

<!-- /card -->
<!-- card: s4b -->
## Project-Specific Notes Live Elsewhere

This document deliberately contains no ports, container names, credentials, or component selectors. Those change per project and, in the case of credentials, must never travel inside a shared plugin.

Keep them in the project's own testing notes and reference them from `PROJECT_CONFIG.md`. A selector cheat-sheet for custom components is genuinely valuable — it is simply project-scoped knowledge, not method.
<!-- /card -->
