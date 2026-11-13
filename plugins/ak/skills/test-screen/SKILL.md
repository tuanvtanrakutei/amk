---
name: test-screen
description: "Write and run the tests for one screen - backend suite then frontend end-to-end (Stages 4a-4b) - and close the stage with the evidence and gate G4: which rules the tests back, whether they can fail, whether the output matches the legacy output. Refuses to start unless the track being tested has code and coding facts. Trigger when the user explicitly wants just the testing stage for a screen that is already coded, not the full pipeline. Examples: \"/ak:test-screen OrderEntry\", \"write and run tests for screen X\", \"test the backend for screen Y\"."
---

# Test One Screen

Run **Stages 4a and 4b** for the screen named in the request, then close the stage with the
evidence and **gate G4**. `MASTER_WORKFLOW.md` is the authority; `{{TEST_METHOD_DOC}}` and the
frontend testing document define how to choose test cases; `TRACEBACK_GATES.md` specifies G4. Read
the stage card `${CLAUDE_PLUGIN_ROOT}/modernize/cards/test-be.md` (4a) and `test-fe.md` (4b) instead of those manuals in full,
every part of each (part 1's header names them), and open a manual section only when the card does not
settle a question. A card carries the plugin's tests template (`screen_tests.md`); read the project's
`screens/README.md` only for its overrides. When the runtime has the
`ak:tester` agent (sonnet), dispatch it once per track.

The pipeline manuals named here by bare filename (`MASTER_WORKFLOW.md`, `TRACEBACK_GATES.md`,
`LEGACY_EVIDENCE.md`, the coding and testing rule documents, `CONVENTIONS.md`) ship with this plugin in
`${CLAUDE_PLUGIN_ROOT}/modernize/docs/`. Read a manual from the project's docs directory only when the
project keeps its own copy there under the same name; otherwise read the plugin's. Their `{{...}}` keys
resolve from `PROJECT_CONFIG.md`.

The stage writes two things of the screen. Below, `<tests>` is its tests (`{{DOCS_DIR}}/screens/{screen_key}/tests.md`:
the case list and the manual Tier 3 rows, every status line generated), and `<evidence>` is its evidence folder
(`{{DOCS_DIR}}/screens/{screen_key}/evidence/`: the result files, the stamp, the canaries, the parity cases and the UI
states). `screen_paths.py --docs <docs> --screen <screen> --key {screen_key} --kind tests` (or `evidence`) prints
where each is; a screen verified earlier may keep its files elsewhere. Create `<tests>` from the template, so its
block markers exist before `screen_record.py` writes into them.

Nothing is asked of the owner during this stage. A parity difference and the UI round are recorded, and the
owner answers them in the owner review after Stage 5.

## Refuse to start unless the code exists

0. If no screen was named in the request, stop before checking anything else and
   offer the registry rows whose track is `implemented` and that have no tests document yet,
   by `priority`, as a numbered list, and wait for the choice — do not guess a screen
   from recent conversation context.
1. Each track you intend to test must be `implemented` in the registry, with its coding facts in
   `<evidence>/coding.json` (`screen_record.py --only coding`). No coding facts means Stage 3 did not
   run, or did not close — stop, say so, and offer to run `code-screen` for this screen now.
2. Read `PROJECT_CONFIG.md` and respect `{{REFERENCE_DB_POLICY}}` for reference data. Never
   read production data to make a test pass.
3. Announce which suites you will run before running them.

## Order is not negotiable

**4a and 4b side by side, after both coding stages.** The end-to-end suite needs a running backend
that serves Stage 3a's code, not the backend suite's result.
- Run the two tracks at the same time, 4a's suites under the stack lock.
- A failure in either is reported as it is. Do not hide a red backend suite behind a green
  end-to-end summary.
- A code fix after either run turns the stamped results stale, and the affected suites rerun. A fix
  round reruns the screen's own suites and spec and the specs `screen_specs.py` selects, not every
  suite; the whole end-to-end suite runs once at the code the review reads
  (`MASTER_WORKFLOW.md` Stage 4b, Fix round). Say in the report which suites and specs each round ran.

- **Stage 4a** — write the backend cases of `<tests>`, then run `{{TEST_CMD}}` with the
  runner's JUnit option (`--junitxml=<evidence>/backend.junit.xml` for pytest) and keep the file.
  A test must name the rule it proves in its own name or docstring (`BR-ORD-01`), or the next
  stage cannot show it.
- **Stage 4b** — first the stack (`FRONTEND_TESTING.md` The Stack Before The Run): `/ak:dev-stack status`
  warms the frontend, and `/ak:dev-stack refresh` goes first when frontend code changed since the stack
  started. Write the frontend cases and the Tier 3 rows of `<tests>`, then run the own spec twice and, once, what
  `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_specs.py" --docs <docs> --screen "<screen>"` prints, its runner arguments after `{{FE_E2E_TEST_CMD}}` (the whole suite when it says so or exits 2), and `{{FE_UNIT_TEST_CMD}}`
  if defined, plus the output comparison against the legacy samples. Keep the runner's JUnit result
  here too (Playwright: `--reporter=junit` with `PLAYWRIGHT_JUNIT_OUTPUT_FILE=<evidence>/frontend.junit.xml`),
  and name the rule a test proves in its title (`BR-ORD-01: ...`), since a result file shows titles, not comments.
  4b ends with the visual run (`FRONTEND_TESTING.md` Visual Baseline): every visible state photographed
  inside the e2e container. Write candidates with `--update-snapshots` only when the screen has no
  committed baseline yet or the parent sent a batch of look changes from the owner review; otherwise a
  failed comparison is a finding, never a reason to regenerate. Then record the round:

  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_ui_sheet.py" --screen "<screen>" --key {screen_key} --shots <snapshot dir> --record <evidence>/ui-states.json [--ref as-is=<screenshot>] [--ref to-be=<wireframe.html#anchor>]
  ```

  `--record` appends the round (each state's sha256 and file, the snapshot folder) to `ui-states.json`.
  Nothing is asked: the owner sees each state's picture beside the legacy screen in the owner review
  after Stage 5, and judges the look against the §4.7 defaults there. Never add a decision to a round.
  The sheet the script also writes (under `.ak/`) is for your own check of the pictures, not a question.
  A run with every state unchanged needs no round.
  When the Design plugin is installed, run `design:accessibility-review` on the candidate screenshots,
  and list its findings in your report: contrast, focus order and labels are cheaper to fix in this round
  than after the owner review. The look itself stays the owner's decision.
- **Close Stage 4** with the evidence and gate G4 (the section after the next one). Stage 4 is
  not done, and `Backend: pass` is not written in the header, until G4 has run.

## Reading the result honestly

This is where a run most often lies to itself.

- **Establish the baseline first.** If the suite already had failures before your change, get
  that number before you touch anything, and report your result against it. A count alone
  proves nothing.
- **An ERROR is not a FAILED.** A failure says something is wrong; an error says the test
  body never ran. Resolve errors before reading failures, and never quote a pass count from a
  run that had errors without saying so.
- **A test that passes before and after your change proves nothing.** For a regression test,
  show it failing against the unfixed code.
- If the suite is red for reasons outside this screen, group the failures by **error
  signature rather than by file** — that turned 49 failures into three root causes here, two
  of them fixed in a few lines.

## Close Stage 4: the evidence, then gate G4

A green run is a claim. Gate G4 turns it into evidence by reading the result files below, and a
missing file is a finding, never a pass. Run the steps in order once the backend suite is green,
and after the last change to code or tests. Each step writes one file into
`<evidence>`; `screen_verify.py` reads all of them, and `screen_record.py`
(step 5) writes what they say into `<tests>`. Write each file with the script, never by
hand: a count or a `Canary:` line typed into a document is a claim.

### Run it all at once (`screen_check.py`)

When the project keeps a screen-check file (its suites, and per screen the tests, rules, waivers
with who accepted them and when, canaries, plan and coverage map), one command runs steps 1, 2 and
4 for every listed screen, in this order, and writes each result file into its results folder:

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_check.py" --config <project>/screen_check.json [--screen <key>]
```

The file's shape is in the script's own help. Prefer it to running the steps by hand: a step left
out is then said, not silent. `--skip-canary "<reason>"` leaves the canaries out of a quick pass,
and G4 lists that at LOW with the reason; never close Stage 4 on such a pass. A suite that cannot
run here (a missing program, an uninstalled package, a taken port) is an error of the screens
that need it, not a skip. Parity (step 3) is not run by it: give the screen's `parity` result file
in the config and G4 reads it. Step 5 runs after it too: `screen_record.py` reads the screen's evidence
folder by default, and `--results` names another. The steps
below are what it runs, and how to run one alone.

**In the image the customer runs.** When the project ships a container image, add a suite that runs
the tests inside it (`docker run ... -v "{root}:/app" <image> python -m pytest ...` with a
`junit_file`), so a canary mounts its broken copy and never the real code. Give the config a
`context` block so `screen_context.py` checks what the build would send before the image is built:
it refuses `.git`, any `.env` and the patterns you name (the documentation folder, whose `input/`
holds the customer's data). Git ignoring a folder does not keep it out of an image.

**Against the image as it is served.** A test that mounts the code proves the image's tools, not the
image. Add a suite with `up` (start the built image with no mount, the way the customer serves it,
its settings passed at run time rather than built in), `ready` (the url to wait for) and `down`
(stop it whatever happened), and point the end-to-end tests at it. It runs once for every screen and
after the self-started suite, so the two never share a port; it takes no canary.

### 1. Which rules do the tests back

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_rule_tests.py" --ak "$AK_RUN_DIR" --screen "<screen>" \
  --junit <evidence>/backend.junit.xml [<evidence>/frontend.junit.xml] \
  --tests <this screen's backend tests> [<its end-to-end spec>] \
  --coverage-map <tests> --out <evidence>/rule-tests.json
```

A rule is **TESTED** only when a test that names it ran and passed. **FAILING**, **NOT RUN**,
**CLAIMED** (only the coverage map says so) and **UNTESTED** are gaps: write the missing test, or
record the gap in `<tests>` (gaps and blockers). Point `--tests` and `--junit` at this screen's tests only; both take
several paths, so the backend tests and the end-to-end spec go in one run. When the
extraction's register holds no rule for the screen, use `--plan <the contract>` in place of `--ak` and
`--screen`: the rules are the ids its mapping rows carry (`BR-<PREFIX>-nn`, see the contract's §5).
The rules in scope are a superset of what the screen uses, so a rule that is not the screen's, or
cannot be asserted, may be set aside with `--waive "BR-X=reason;by=NAME;on=YYYY-MM-DD"`: a waiver is a person's decision,
never yours, so ask for it and record the reason, who accepted it and the date. Never invent the
name: without `by=` and `on=` G4 reports the waiver as MEDIUM. Pass `--coverage-map` with `--tests`
so a test name the map cites that no file defines is caught. Do not copy a rule's state into the coverage
map: the rules block (step 5) shows it from the result file.

### 2. Can the tests fail (the canary)

Break one line that matters in a scratch copy and see whether anything fails. Pick a line a rule
depends on: a rounding mode, a threshold moved by one, a comparison reversed. Break the line that
applies a value, not the constant that holds it: a test that imports the constant moves with it.
The break must still build, or the run errors before any test runs. Run one canary for each
calculation or validation the contract marks as critical.

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_canary.py" --root <code folder> \
  --file <file under root> --find "<exact text, once>" --replace "<broken text>" \
  --cmd "{{TEST_CMD}}" --out <evidence>/canary-1.json
```

It never writes the real code. **CAUGHT** is the only pass. **SURVIVED**: no test depends on that
line, so add the missing test and run the canary again. **INCONCLUSIVE**: the break stopped the
tests from running, so choose another break. **NO BASELINE**: the untouched copy was not green.

**A front-end canary** breaks a line of the page's source and runs the end-to-end suite: give `--root` the front-end folder,
`--link node_modules` (the copy skips that folder and the test command needs it) and the e2e command as `--cmd`. Run it with `CI=1`
in the environment: without it an end-to-end config reuses a dev server that is already running, which serves the real code and
never the broken copy. A break that stops the page from building fails every test; that is reported INCONCLUSIVE, not CAUGHT, so pick
a break that changes behaviour only (a `maxLength`, a `readOnly`, a comparison).

### 3. Does the output match (screens that produce a file or a response)

Save the legacy output once, produce the new output from the same input, list the pairs in a
`cases.json` and compare them. Matching the recorded samples proves the cases someone picked,
so after they match invent at least ten more inputs that are not in the sample set: boundaries,
the empty input, an oversize one, malformed records, rows in another order, the encodings the
operator's tools produce. Run each through the legacy system and the new one, list them as
`"origin": "fresh"` with the `"input"` file and a `"kind"`.

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_parity.py" <cases.json> \
  --min-fresh 10 --min-kinds 4 --out <evidence>/parity.json
```

Do not drop a fresh input because its output differs: that difference is the finding. Record each
difference as a decision, and go on:
`adr.py record --docs {{DOCS_DIR}} --id D-{screen_key}-<n> --kind difference --screens {screen_key} --question "<the case, and what differs>" --answer "<its cause, in one plain sentence>" --evidence <the parity case file>`
(`adr.py` is in `${CLAUDE_PLUGIN_ROOT}/modernize/scripts/`). For a difference of order only, the answer
says "same rows, other order". Then write the case's `proposedDifference` as the decision id, never
`approvedDifference`: `screen_parity.py` fails a case that differs with neither, and with it the verdict
is PARITY PENDING and G4 lists the case at MEDIUM. No issue row is filed for it. The owner answers it in
the owner review: `ok` makes `owner_review.py read` write the case's `approvedDifference` (LOW after
parity and G4 run again); a `change:` keeps the field and sends the fix back. While 4a and 4b run side by side, return the `adr.py record` commands in your handoff and
the parent runs them, because the register is one JSON file. If the legacy system cannot run here, say
so and do not count the case. A legacy fact a case proved that contradicts or extends the extraction is
an erratum: `errata.py record` with the case file as its evidence. A screen that produces no
output has no parity result, and G4 does not ask for one.

### 4. Gate G4

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_verify.py" --screen "<screen>" \
  --rule-tests <evidence>/rule-tests.json \
  --canary <evidence>/canary-1.json [<evidence>/canary-2.json ...] \
  [--parity <evidence>/parity.json] [--output-screen] --fail-on HIGH --json > <evidence>/g4.json
```

Add `--output-screen` when the screen produces a file or a response, so a missing parity result is
a finding. G4 reads the files and runs nothing, so run steps 1 to 3 after the last change. With
`--fail-on HIGH`, exit 1 means a HIGH finding, the only kind that blocks; without it, any finding,
LOW included, exits 1 and a passing G4 looks like a failing one. Read `g4.json` for the severities.

- **HIGH** blocks: stop and ask the user `examine` / `defer` / `cancel`, as for any gate.
- **MEDIUM and LOW** continue to Stage 5: file each as a `traceability` row in `Known_Issues.md`
  per `TRACEBACK_GATES.md`, so the reviewer confirms it. A LOW that lists a parity difference already
  recorded as a decision is the exception: the decision is its record.
- Write every waiver with its reason in `<tests>`, and the row number of
  each finding filed; the findings themselves are the g4 block (step 5).
- G4 reads the JUnit results and canaries you pass it, backend and frontend alike. A rule that only an end-to-end test proves is
  TESTED only when the frontend result file is passed to step 1; say in the report which files G4 read. When a test now proves a
  rule that was waived, G4 says to drop the waiver.

### 5. Write the facts into the tests document

Last, after G4 and after any later rerun:

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_record.py" --docs {{DOCS_DIR}} --screen "<screen>" \
  [--results <results folder>] --stamp
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_record.py" --docs {{DOCS_DIR}} --screen "<screen>" \
  [--results <results folder>] --only test --write
```

`--stamp` records the commit and the uncommitted files the suites just ran against. A fix made after it
turns the results block stale and the screen's recommendation into `test rerun required`.

It writes the results, rules, g4, canaries and parity blocks of `<tests>` from
the result files; a result that is absent is said in its block, never guessed. Never type a count, a
rule's state or a parity verdict into the prose: a typed number is not retyped when a rerun changes
it, and the review then reads the stale one. `--check` in place of `--write` says whether the blocks
are still current.

Report the real numbers, the baseline, every skipped case with its reason, and the G4 findings.
End with the next step and offer to run it: `/ak:review-screen <screen>` once G4 has no open HIGH.
The review does not wait for the look: the owner judges it after Stage 5.
