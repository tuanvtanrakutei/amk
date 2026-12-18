<!-- card: s4a s4b -->
# Screen Tests

> **Template.** The method and the required structure of a screen's tests, `{{DOCS_DIR}}/screens/{screen_key}/tests.md`, and of its evidence folder, `{{DOCS_DIR}}/screens/{screen_key}/evidence/`. It is read from the plugin; a project does not copy it.
>
> **This is Stage 4's own prompt and structure.** The parent runs the pipeline (`MASTER_WORKFLOW.md`) and dispatches one track per agent: Stage 4a (backend) and Stage 4b (frontend) run side by side once both coding stages have closed and the stack serves the new code. Run this prompt for the track you were given.

Stage 4a and 4b artifact. The tests file says how the screen is tested: the coverage map, the parity cases and the manual Tier 3 rows, with the exact commands. What the tests proved is in the evidence folder (result files, the stamp, canaries, parity cases, the UI states), and every status line of the tests file is a block generated from it. A status typed by hand is wrong the first time a suite reruns.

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
| **1 — UI and interaction** | Controls exist and are reachable; interactions fire; loading, empty, and error states render; keyboard and focus behavior recorded as preserved actually works; each state's screenshot matches the committed baseline | `{{FE_E2E_TEST_CMD}}` against a running backend |
| **2 — Data and output** | Values shown match the API response; grid column order and totals match the contract; a generated file's contents match expectations, verified by **parsing** the file rather than eyeballing it | End-to-end test plus programmatic parsing of the downloaded artifact |
| **3 — Residual visual** | Print layout, page breaks, pixel-level report appearance: things that only a human comparing against a legacy sample can settle | Manual, with the exact steps and the legacy sample to compare against recorded here |

Tier 2 is where most teams give up and fall back to manual checking. Parsing an exported spreadsheet or delimited file is straightforward and turns a recurring manual chore into a permanent guarantee.

## Data Rules

1. Reference data access is **read-only**. Never mutate it.
2. Only the disposable test database is mutated.
3. The API client collection is a handoff artifact, not a pass/fail authority. Tests decide pass or fail.
4. Manual legacy comparison uses the **same parameter set** the automated parity test recorded, so the two are talking about the same case.
5. If reference data is unavailable, mark the parity check blocked with a reason and the exact rerun command. Do not report it as a pass, and do not report it as a functional failure.
6. A difference from the legacy result is a decision, and the owner takes it once, after Stage 5. Nobody is asked during the run. Record each difference (Parity Differences below) and go on.

Project-specific constraints live in `{{REFERENCE_DB_POLICY}}`. Capturing from the legacy runtime is an action with an effect: it is granted once in `PROJECT_CONFIG.md` §Standing Permissions, not asked per screen.

## Parity Differences

When a parity case differs from the legacy output:

1. Find the cause, and write it in one plain sentence a business reader follows. A difference only in row order is written "same rows, other order", with the order each side uses.
2. Record it as a decision of kind `difference`:
   `adr.py record --docs {{DOCS_DIR}} --id D-{screen_key}-<n> --kind difference --screens {screen_key} --question "<case>: the new output differs from the legacy" --answer "<the cause>" --evidence <the parity case file> --if-wrong "<what changes>" --cost "<the stages that rerun>"`
3. Write the case's `proposedDifference` in `cases.json` as the decision id, never `approvedDifference`. `screen_parity.py` fails a case that differs with neither field, and NO PARITY is HIGH at G4, which would stop a screen for a question only the owner can answer. With the field, parity says PARITY PENDING and G4 lists the case at MEDIUM so the reviewer sees it; `owner_review.py read` writes `approvedDifference` when the owner accepts the decision.
4. If the difference is a defect of the new code rather than a choice, it is not a decision: record it as a finding and route it back to coding.

If the owner answers the decision with a change, the case keeps its `proposedDifference` and the change goes back with the owner's batch.

A legacy fact the comparison measured that contradicts or extends the extraction (an order the extraction states differently, a grouping it does not mention) is also an erratum: `errata.py record` with the extraction id, what was believed, what was measured and the case file as evidence.

## Agent Prompt For One Screen's Tests

```text
Please execute the test workflow for this screen:

- screen: {screen}
- screen_key: {screen_key}
- track: backend | frontend

Output target: {{DOCS_DIR}}/screens/{screen_key}/tests.md, and the result files in
{{DOCS_DIR}}/screens/{screen_key}/evidence/

Resolve project values from PROJECT_CONFIG.md first.

Prerequisites:
1. The contract (screens/{screen_key}/contract.md) must exist, and the coding stage of your track must
   have closed its lint gate. A missing contract is an upstream gap: resolve it before testing.
2. For the frontend track: the backend must be running and serving Stage 3a's code. 4b does not wait
   for 4a's results; its list tests run against the backend contract.
3. Create the tests file from this template when it does not exist: it holds the marker pairs
   `screen_record.py --write` fills, and the script creates no block that has no pair.

Workflow — backend (4a):
1. Build a coverage map: every business rule in the contract's mapping section (its `BR-` id), mapped to the test that proves it.
   A rule with no test is a gap, and it belongs in section 6 rather than being quietly skipped.
   Each rule's state (TESTED, FAILING, NOT RUN, CLAIMED, UNTESTED or WAIVED) is the rules block,
   written from `screen_rule_tests.py`'s result: the map names the tests, the block says whether
   they ran and passed. A state typed into the map is a claim.
2. Check what regression coverage already exists before writing new tests.
3. Where real parameters are needed, probe reference data read-only, copy the minimal comparable case
   into the test database, and assert there.
4. Run {{TEST_CMD}} with the runner's JUnit option, writing `<evidence>/backend.junit.xml`, and keep the file.
   Record the exact command. Then close the stage with the evidence and gate G4 (`test-screen` skill):
   `screen_rule_tests.py`, `screen_canary.py` and, for a screen that produces output, `screen_parity.py`,
   then `screen_verify.py --json > <evidence>/g4.json`. screen_record.py reads only these names from the
   evidence folder: `backend.junit.xml`, `frontend.junit.xml`, `rule-tests.json`, `g4.json`, `parity.json`
   and `canary-*.json`; a result under another name is "not measured", and `--check` fails on it.
5. Record every parity difference as a decision (Parity Differences above). Never ask the owner.
6. Normalize the per-screen folder under {{API_COLLECTION_DIR}} to the registry screen_key, then
   refresh the examples from cases the tests approved.

Workflow — frontend (4b):
1. Classify every assertion from the contract's control inventory and interaction table into
   tier 1, 2, or 3.
2. Automate tiers 1 and 2. Run the screen's own spec twice (a case that passes once and fails once
   is flaky, and is fixed, not repeated), then once the specs `screen_specs.py` selects (the whole
   {{FE_E2E_TEST_CMD}} suite when it says so), for regressions in the other screens. Run
   {{FE_UNIT_TEST_CMD}} if defined. Write the screen's own run as `<evidence>/frontend.junit.xml` (Playwright:
   `--reporter=junit`, `PLAYWRIGHT_JUNIT_OUTPUT_FILE=<evidence>/frontend.junit.xml`); the record reads
   no other file name for the frontend suite. With both tracks done, G4 is `screen_verify.py --json >
   <evidence>/g4.json`.
3. For output screens, download the generated artifact and assert on its parsed contents: column
   order, headers, totals, signs, row count.
4. Leave in tier 3 only what genuinely requires human visual comparison, and record the legacy
   sample to compare against plus the exact steps.
5. Record every failure as a finding with expected versus actual. Do not weaken an assertion to make
   a test pass; fix the locator, not the expectation.
6. Screenshot every visible state inside the e2e container, then record the round:
   python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_ui_sheet.py" --screen "{screen}" --key {screen_key}
     --shots <snapshot folder> --record {{DOCS_DIR}}/screens/{screen_key}/evidence/ui-states.json
     [--ref as-is=<screenshot>] [--ref to-be=<wireframe.html#anchor>]
   The round records each state's sha256, the snapshot folder and the file names. Nobody is asked to
   sign it off: the owner sees the pictures beside the legacy screen in the owner review, after Stage 5.

Close — either track, after G4 and after any later rerun:
   python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_record.py" --docs {{DOCS_DIR}} --screen "{screen}"
     --stamp
   python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_record.py" --docs {{DOCS_DIR}} --screen "{screen}"
     --only test --write
   `--stamp` records the commit and the uncommitted files the suites just ran against, so a fix made later
   shows the results as stale instead of leaving them looking current. `--write` writes the results,
   rules, g4, canaries and parity blocks from the result files.

Rules:
- You are testing, not fixing. If the code deviates from the contract, record it as a finding with root
  cause and impact, and stop there.
- Never mutate reference data.
- Never treat the API client collection as the pass/fail authority.
- Never write an owner's approval. A parity difference is a `difference` decision in state `default`;
  the owner answers it in the owner review.
- A decision or an erratum goes to its register. While 4a and 4b run side by side, return your
  `adr.py record` and `errata.py record` commands in the handoff and the parent runs them: the
  register is one file, and two writers at once lose a row.
- If the environment blocks a test, record it as a blocker with the exact rerun command rather than
  reporting a failure.
```

## File Naming

One tests file per screen, `{{DOCS_DIR}}/screens/{screen_key}/tests.md`, and beside it the evidence folder, `{{DOCS_DIR}}/screens/{screen_key}/evidence/`: the JUnit results, `evidence-stamp.json`, the rule-tests, canary, parity and G4 results, the parity case files, `ui-states.json`, and `coding.json`, the coding facts `screen_record.py --write --only coding` writes.

## Required Structure

```markdown
# {screen} — Tests

## 1. Summary

<!-- ak:facts results -->
...per suite: tests, passed, failed, errors, skipped, the result's timestamp; the failed cases by name
<!-- /ak:facts -->

`screen_record.py` writes this block and those of §3.6; never edit inside one, rerun the script.

One paragraph on what was verified and what remains unverified. A parity check that could not
run is a section 6 row with its reason. No pass or fail is written here by hand: the blocks say it.

## 2. Source Documents

- The contract
- Legacy output samples used as comparison baselines, with anchors

## 3. Backend Tests

### 3.1 Coverage Map

Every business rule, mapped to the test that proves it. A rule with no test is recorded, not hidden.
Whether the test backs the rule is the rules block in §3.6.

| Rule (BR- id) | Test | Role |
|---|---|---|

### 3.2 Regression Tests

Test names, what each asserts, and the data strategy.

### 3.3 Parity Cases

| # | Parameter set | Source of expected values | Case file |
|---|---|---|---|

Record the exact parameters so the manual legacy comparison uses the same case. The verdict per case
is the parity block in §3.6.

### 3.4 Commands

```bash
{{TEST_CMD}}
```

The outcome is the results block in §1; do not paste counts here.

### 3.5 API Client Artifacts

Folder used under `{{API_COLLECTION_DIR}}`, whether it was renamed to match `screen_key`, and which
cases were exported.

### 3.6 Verification Evidence (G4)

Generated from the result files in the evidence folder, never by hand.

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

Waivers (a person's decision): rule, reason, and the decision id that records it.

## 4. Frontend Tests

### 4.1 Tier Classification

| # | Assertion | Source (contract §4.2 row / §4.3 row) | Tier | Automated? |
|---|---|---|---|---|

Every row in the contract's control inventory and interaction table appears here exactly once.

### 4.2 Tier 1 — UI And Interaction

Test names and what each asserts. Include the loading, empty, and error states, and any keyboard or
focus behavior the contract marked as preserved.

### 4.3 Tier 2 — Data And Output

| # | What is asserted | How the artifact is parsed | Legacy baseline |
|---|---|---|---|

### 4.4 Tier 3 — Residual Manual

| # | Case | Exact steps | Legacy sample to compare | Result | Verified by |
|---|---|---|---|---|---|

Keep this list short. An item here that could be parsed programmatically belongs in tier 2. These
rows are the only results written by hand, because a person produced them.

### 4.5 Commands

```bash
{{FE_E2E_TEST_CMD}} <own spec>   (twice)
{{FE_E2E_TEST_CMD}} <the specs screen_specs.py selects, or nothing: the whole suite>
```

### 4.6 UI States

The rounds are `evidence/ui-states.json`, which `screen_ui_sheet.py --record` writes: per round,
each state's sha256, the snapshot folder and the file names. A round holds no decision: the owner
accepts the look through the owner review's final answer. Name the latest round here; do not copy
its states.

## 5. Parity Differences

One line per difference: the case, and the decision id it was recorded under. The cause and the
owner's answer are in `decisions/register.json`; the errata id when the difference corrects the
extraction.

## 6. Gaps, Blockers, And Environment Notes

| # | Item | Type | Impact | Rerun command |
|---|---|---|---|---|

Types include: rule with no test, environment blocker, reference data unavailable, flaky test.
A defect or a task left to do is an issue: return it as an intended `Known_Issues.md` row and note
the row number here once the parent writes it.

## 7. Handoff To Review

- Which findings the reviewer must judge, ranked by impact
- Which assertions are unverified and why
- The decisions and errata this stage recorded, by id
- Whether the backend must be running to reproduce the frontend suite
```

## Writing Rules

1. Record the exact command, not a paraphrase. The reviewer reruns it.
2. A rule with no test is written down, never omitted. An invisible gap is worse than a known one.
3. Never weaken an assertion to turn a test green. Fix the selector or the setup; if the expectation was wrong, that is a contract correction. Regenerating a committed screenshot baseline with `--update-snapshots` to pass is the same thing.
4. Distinguish an environment blocker from a functional failure. Conflating them makes the test signal useless.
5. Keep tier 3 minimal and justify each entry.
6. A number or status a script measures lives in its block; prose cites the block and never restates it. An instruction once still said `NO PARITY`, an old pass count and an old number of browser cases after the reruns showed otherwise: each had been retyped from a result and not retyped when it changed, and `screen_record.py --check` can find a stale block but not a stale sentence.
7. Keep scratch scripts (a replay, a probe, a set check) outside the paths `{{LINT_CMD}}` reads. One left inside a linted folder became a review's only should-fix.

<!-- /card -->
<!-- card: none -->
## Related Documents

| Document | Relationship |
|---|---|
| `MASTER_WORKFLOW.md` | Runs Stages 4a and 4b and closes with gate G4 |
| `screens/{screen_key}/contract.md` | §4.2 and §4.3 are the source of the frontend tier classification; §7 lists what to prove |
| `screens/{screen_key}/code-review.md` | Downstream: reads this file and the evidence folder as parity and correctness evidence |
| `decisions/register.json` | Where each parity difference is recorded, and later answered |
| `LEGACY_EVIDENCE.md` | Where the legacy comparison baselines come from |
| `modernize/scripts/screen_record.py` | Writes the §1 and §3.6 blocks from the result files; Stage 5 runs its `--check` |
<!-- /card -->
