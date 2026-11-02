<!-- card: s4a s4b -->
# Test Instructions

> **Template.** Copy to `{{DOCS_DIR}}/Test_Instruction/README.md`.
>
> **This is Stage 4's own prompt and structure.** The parent runs the pipeline (`MASTER_WORKFLOW.md`) and dispatches one track at a time: Stage 4a (backend) after Stage 3b's gate, then Stage 4b (frontend), because the end-to-end suite needs a working backend. Run this prompt for the track you were given.

Stage 4a and 4b artifact. One file per screen holding the test specification, the commands that were run, their results, and the legacy-parity evidence a reviewer needs.

## Guiding Principle

Push every assertion as far toward automation as it will go. Only genuinely visual judgment stays manual. A test plan full of "operator verifies visually" is a plan that will not be re-run, and a test that is not re-run does not protect anything.

## Test Roles — Backend

| Role | Data strategy | Purpose |
|---|---|---|
| **Regression** | Seeded or factory data | Fast unit and API tests. Proves a specific business rule in isolation. Safe to run on every change |
| **Parity** | A case copied from reference data | Proves the new implementation returns what the legacy system returned for the same inputs. Required whenever the handoff needs real parameters and expected totals |

Regression tests may be credited as coverage when they prove a named business rule. Parity tests are the only acceptable evidence for "matches legacy".

## Test Tiers — Frontend

Classify every frontend assertion into one tier and automate everything above tier 3.

| Tier | What it covers | How |
|---|---|---|
| **1 — UI and interaction** | Controls exist and are reachable; interactions fire; loading, empty, and error states render; keyboard and focus behavior recorded as preserved actually works; each state's screenshot matches the accepted baseline | `{{FE_E2E_TEST_CMD}}` against a running backend |
| **2 — Data and output** | Values shown match the API response; grid column order and totals match the plan; a generated file's contents match expectations, verified by **parsing** the file rather than eyeballing it | End-to-end test plus programmatic parsing of the downloaded artifact |
| **3 — Residual visual** | Print layout, page breaks, pixel-level report appearance — things that only a human comparing against a legacy sample can settle | Manual, with the exact steps and the legacy sample to compare against recorded here |

Tier 2 is where most teams give up and fall back to manual checking. Parsing an exported spreadsheet or delimited file is straightforward and turns a recurring manual chore into a permanent guarantee.

## Data Rules

1. Reference data access is **read-only**. Never mutate it.
2. Only the disposable test database is mutated.
3. The API client collection is a handoff artifact, not a pass/fail authority. Tests decide pass or fail.
4. Manual legacy comparison uses the **same parameter set** the automated parity test recorded, so the two are talking about the same case.
5. If reference data is unavailable, mark the parity check blocked with a reason and the exact rerun command. Do not report it as a pass, and do not report it as a functional failure.
6. A difference from the legacy result is never approved by the tester. Write the difference and a proposal (keep the legacy behavior, or accept the new one, and why) in §5, and leave `approvedDifference` out of `cases.json`. The parent asks the owner once, a numbered list of every difference of the screen, and records each approval with the owner's name and date; an accepted difference gets a `traceability` row in `Known_Issues.md` marked `wont_fix`, which the parent writes.

Project-specific constraints live in `{{REFERENCE_DB_POLICY}}`.

## Agent Prompt For One Screen's Tests

```text
Please execute the test workflow for this screen:

- screen: {screen}
- screen_key: {screen_key}
- track: backend | frontend | both

Output target: {{DOCS_DIR}}/Test_Instruction/{screen}.md

Resolve project values from PROJECT_CONFIG.md first.

Prerequisites:
1. Screen_plans/{screen}.md and Coding_Records/{screen}.md must exist.
   If any is missing, that is an upstream gap — resolve it before testing.
2. For the frontend track: Stage 4a must be green and the backend must be running.

Workflow — backend (4a):
1. Build a coverage map: every business rule in the screen plan's mapping section (its `BR-` id), mapped to the test that proves it.
   A rule with no test is a gap, and it belongs in section 6 rather than being quietly skipped.
   Each rule's state (TESTED, FAILING, NOT RUN, CLAIMED, UNTESTED or WAIVED) is the rules block,
   written from `screen_rule_tests.py`'s result: the map names the tests, the block says whether
   they ran and passed. A state typed into the map is a claim.
2. Check what regression coverage already exists before writing new tests.
3. Where real parameters are needed, probe reference data read-only, copy the minimal comparable case
   into the test database, and assert there.
4. Run {{TEST_CMD}} with the runner's JUnit option and keep the file. Record the exact command.
   Then close the stage with the evidence and gate G4 (`test-screen` skill): `screen_rule_tests.py`,
   `screen_canary.py` and, for a screen that produces output, `screen_parity.py`, then `screen_verify.py`.
   Each result file goes into Test_Instruction/{screen_key}/, where screen_record.py reads it.
5. Normalize the per-screen folder under {{API_COLLECTION_DIR}} to the registry screen_key, then
   refresh the examples from cases the tests approved.

Workflow — frontend (4b):
1. Classify every assertion from the screen plan's control inventory and interaction table into
   tier 1, 2, or 3.
2. Automate tiers 1 and 2. Run {{FE_E2E_TEST_CMD}} and {{FE_UNIT_TEST_CMD}} if defined.
3. For output screens, download the generated artifact and assert on its parsed contents — column
   order, headers, totals, signs, row count.
4. Leave in tier 3 only what genuinely requires human visual comparison, and record the legacy
   sample to compare against plus the exact steps.
5. Record every failure as a finding with expected versus actual. Do not weaken an assertion to make
   a test pass; fix the locator, not the expectation.
6. Screenshot every visible state inside the e2e container, then build the UI sign-off sheet and
   the round's record:
   python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_ui_sheet.py" --screen "{screen}" --key {screen_key}
     --shots <snapshot folder> --record {{DOCS_DIR}}/Test_Instruction/{screen_key}/ui-signoff.json
     [--ref as-is=<screenshot>] [--ref to-be=<wireframe.html#anchor>]
   With no --out, the sheet lands in <repo>/.ak/ui-signoff/{screen_key}-round-N.html, outside the
   e2e output folder a test rerun wipes. Return the sheet's path and the states new or changed.
   The round has no decision until the user answers; never accept the look yourself.

Close — either track, after G4 and after any later rerun:
   python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_record.py" --docs {{DOCS_DIR}} --screen "{screen}"
     --stamp
   python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_record.py" --docs {{DOCS_DIR}} --screen "{screen}"
     --only test --write
   `--stamp` records the commit and the uncommitted files the suites just ran against, so a fix made later
   shows the results as stale instead of leaving them looking current. `--write` writes the results,
   rules, g4, canaries and parity blocks from the result files. Create the test instruction from this
   template: it holds the marker pairs `--write` fills, and the script creates no block that has no pair.

Rules:
- You are testing, not fixing. If the code deviates from the plan, record it as a finding with root
  cause and impact, and stop there.
- Never mutate reference data.
- Never treat the API client collection as the pass/fail authority.
- Never write an approval of a parity difference: write the difference and a proposal. The owner
  approves, through the parent.
- If the environment blocks a test, record it as a blocker with the exact rerun command rather than
  reporting a failure.
```

## File Naming

One file per screen: `{{DOCS_DIR}}/Test_Instruction/{screen}.md`.

## Required Structure

```markdown
# {screen} — Test Instruction

> Last refreshed: YYYY-MM-DD · Backend: pass | fail | blocked · Frontend: pass | fail | blocked

## 1. Summary

<!-- ak:facts results -->
...per suite: tests, passed, failed, errors, skipped, the result's timestamp; the failed cases by name
<!-- /ak:facts -->

`screen_record.py` writes this block and those of §3.6; never edit inside one, rerun the script.

- **Manual cases remaining**: count

One paragraph on what was verified and what remains unverified. A parity check that could not
run is a section 6 row with its reason.

## 2. Source Documents

- Screen plan, coding record
- Legacy output samples used as comparison baselines, with anchors

## 3. Backend Tests

### 3.1 Coverage Map

Every business rule, mapped to the test that proves it. A rule with no test is recorded, not hidden.
Whether the test backs the rule is the rules block in §3.6.

| Rule (BR- id) | Test | Role |
|---|---|---|

### 3.2 Regression Tests

Test names, what each asserts, and the data strategy.

### 3.3 Parity Tests

| # | Parameter set | Source of expected values | Result |
|---|---|---|---|

Record the exact parameters so the manual legacy comparison uses the same case.

### 3.4 Commands And Results

```bash
{{TEST_CMD}}
```

The outcome is the results block in §1; do not paste counts here.

### 3.5 API Client Artifacts

Folder used under `{{API_COLLECTION_DIR}}`, whether it was renamed to match `screen_key`, and which
cases were exported.

### 3.6 Verification Evidence (G4)

Generated from the result files in `Test_Instruction/{screen_key}/`, never by hand. `Backend: pass`
in the header needs G4 to have run with no HIGH finding.

<!-- ak:facts rules -->
...the rule-tests verdict, counts by state, one row per rule with its state and passed tests
<!-- /ak:facts -->

<!-- ak:facts g4 -->
...G4 findings by severity, and the files G4 read
<!-- /ak:facts -->

<!-- ak:facts canaries -->
...one row per canary: rule, file, the break, whether the suite failed as it should
<!-- /ak:facts -->

<!-- ak:facts parity -->
...cases compared, same, differ, accepted (screens with output)
<!-- /ak:facts -->

G4 findings: each filed as a `traceability` row in `Known_Issues.md`; name the row numbers here.

Waivers (a person's decision): rule, reason, who accepted it.

## 4. Frontend Tests

### 4.1 Tier Classification

| # | Assertion | Source (SP §4.2 row / §4.3 row) | Tier | Automated? |
|---|---|---|---|---|

Every row in the screen plan's control inventory and interaction table appears here exactly once.

### 4.2 Tier 1 — UI And Interaction

Test names and what each asserts. Include the loading, empty, and error states, and any keyboard or
focus behavior the screen plan marked as preserved.

### 4.3 Tier 2 — Data And Output

| # | What is asserted | How the artifact is parsed | Legacy baseline | Result |
|---|---|---|---|---|

### 4.4 Tier 3 — Residual Manual

| # | Case | Exact steps | Legacy sample to compare | Result | Verified by |
|---|---|---|---|---|---|

Keep this list short. An item here that could be parsed programmatically belongs in tier 2.

### 4.5 Commands And Results

```bash
{{FE_E2E_TEST_CMD}}
```

### 4.6 UI Sign-Off

The record of the rounds is `Test_Instruction/{screen_key}/ui-signoff.json`, a JSON list with one
entry per round, which `screen_ui_sheet.py --record` writes: the round, each state's sha256, the
snapshot folder and the sheet's path. After the user answers, the **parent** adds `"decision"`
(exactly `accepted`, or the user's numbered list of changes naming the states), `"by"` and
`"date"` to that round; the tester never does, and the look of a screen is the user's call. The
sheet itself is not kept in the docs: it embeds every picture and the local paths of its
references, so it is written to `<repo>/.ak/ui-signoff/`, outside the e2e output folder that a test
rerun wipes, and the round's pictures are in git once they are accepted.

On `accepted`, the parent commits the candidates as the baseline **before** Stage 6:
`screen_record.py --only accept` reads each state's file out of the commit at HEAD and compares its
sha256 with the accepted one, and a difference makes the recommendation `fix required`. That commit
changes the files the coding record lists, so the parent then reruns
`screen_record.py --write --only coding`.

This section names the rounds for a reader; the json is what `screen_record.py` reads. A project
without the json keeps the table as its record (fallback), with `Decision` and `By` filled by the
parent from the user's answer:

| Round | Date | States new / changed | Accepted in commit | Decision | By |
|---|---|---|---|---|---|

Stage 5 does not start on the frontend track until the latest round is `accepted`.

## 5. Legacy Parity Comparison

The same parameter set run against the legacy application, and what differed.

| # | Parameter set | Legacy result | New result | Verdict |
|---|---|---|---|---|

Verdict is one of: match, difference proposed (the tester's proposal, waiting on the owner),
accepted difference (the owner's name and date, the screen plan reference and the `wont_fix`
`traceability` row), or defect. Only the parent turns a proposal into an accepted difference.

## 6. Gaps, Blockers, And Environment Notes

| # | Item | Type | Impact | Rerun command |
|---|---|---|---|---|

Types include: rule with no test, environment blocker, reference data unavailable, flaky test.
Anything affecting more than one screen is promoted to `Known_Issues.md`; note the row number.

## 7. Handoff To Review

- Which findings the reviewer must judge, ranked by impact
- Which assertions are unverified and why
- Whether the backend must be running to reproduce the frontend suite
```

## Writing Rules

1. Record the exact command, not a paraphrase. The reviewer reruns it.
2. A rule with no test is written down, never omitted. An invisible gap is worse than a known one.
3. Never weaken an assertion to turn a test green. Fix the selector or the setup; if the expectation was wrong, that is a screen-plan correction. After UI sign-off, regenerating a screenshot baseline with `--update-snapshots` is the same thing.
4. Distinguish an environment blocker from a functional failure. Conflating them makes the test signal useless.
5. Keep tier 3 minimal and justify each entry.
6. A number or status a script measures lives in its block; prose cites the block and never restates it. An instruction once still said `NO PARITY`, an old pass count and an old number of browser cases after the reruns showed otherwise: each had been retyped from a result and not retyped when it changed, and `screen_record.py --check` can find a stale block but not a stale sentence.
7. Return this README's index row in the handoff; the parent writes the index at the update gate, so one writer owns each file.

<!-- /card -->
<!-- card: none -->
## Current Test Instructions

| Screen | Test instruction | Backend result | Frontend result | Parity | G4 | Code review |
|---|---|---|---|---|---|---|
| | | | | | | |

<!-- /card -->
<!-- card: none -->
## Related Documents

| Document | Relationship |
|---|---|
| `MASTER_WORKFLOW.md` | Runs Stages 4a and 4b and closes with gate G4 |
| `Screen_plans/{screen}.md` | §4.2 and §4.3 are the source of the frontend tier classification |
| `Coding_Records/{screen}.md` | Says what was built, including deferrals that explain missing coverage |
| `Code_Review/{screen}.md` | Downstream: reads this file as parity and correctness evidence |
| `LEGACY_EVIDENCE.md` | Where the legacy comparison baselines come from |
| `modernize/scripts/screen_record.py` | Writes the §1 and §3.6 blocks from the result files; Stage 5 runs its `--check` |
<!-- /card -->
