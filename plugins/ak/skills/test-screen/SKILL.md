---
name: test-screen
description: "Write and run the tests for one screen - backend suite then frontend end-to-end (Stages 4a-4b) - and close the stage with the evidence and gate G4: which rules the tests back, whether they can fail, whether the output matches the legacy output. Refuses to start unless a coding record already exists for the track being tested. Trigger when the user explicitly wants just the testing stage for a screen that is already coded, not the full pipeline. Examples: \"/ak:test-screen OrderEntry\", \"write and run tests for screen X\", \"test the backend for screen Y\"."
---

# Test One Screen

Run **Stages 4a and 4b** for the screen named in the request, then close the stage with the
evidence and **gate G4**. `MASTER_WORKFLOW.md` is the authority; `{{TEST_METHOD_DOC}}` and the
frontend testing document define how to choose test cases; `TRACEBACK_GATES.md` specifies G4. Read
the stage card `${CLAUDE_PLUGIN_ROOT}/modernize/cards/test-be.md` (4a) and `test-fe.md` (4b) instead of those manuals in full,
every part of each (part 1's header names them), and open a manual section only when the card does not
settle a question. A card carries the `Test_Instruction` README template; read the project's
`Test_Instruction/README.md` only for its overrides and its index (a thin file), or where a full copy
differs from the card. When the runtime has the
`ak:tester` agent (sonnet), dispatch it once per track.

The pipeline manuals named here by bare filename (`MASTER_WORKFLOW.md`, `TRACEBACK_GATES.md`,
`LEGACY_EVIDENCE.md`, the coding and testing rule documents, `CONVENTIONS.md`) ship with this plugin in
`${CLAUDE_PLUGIN_ROOT}/modernize/docs/`. Read a manual from the project's docs directory only when the
project keeps its own copy there under the same name; otherwise read the plugin's. Their `{{...}}` keys
resolve from `PROJECT_CONFIG.md`.

## Refuse to start unless the code exists

0. If no screen was named in the request, stop before checking anything else and
   offer the registry rows whose coding record exists and whose `Test_Instruction/{screen}.md`
   does not, by `priority`, as a numbered list, and wait for the choice — do not guess a screen
   from recent conversation context.
1. `Coding_Records/{screen}.md` must exist with the section for each track you intend to
   test. No coding record means Stage 3 did not run — stop, say so, and offer to run
   `code-screen` for this screen now.
2. Read `PROJECT_CONFIG.md` and respect `{{REFERENCE_DB_POLICY}}` for reference data. Never
   read production data to make a test pass.
3. Announce which suites you will run before running them.

## Order is not negotiable

**4a and 4b side by side, after both coding stages.** The end-to-end suite needs a running backend
that serves Stage 3a's code, not the backend suite's result.
- Run the two tracks at the same time, 4a's suites under the stack lock.
- A failure in either is reported as it is. Do not hide a red backend suite behind a green
  end-to-end summary.
- A code fix after either run turns the stamped results stale, and the affected suites rerun.

- **Stage 4a** — write `Test_Instruction/{screen}.md` §Backend, then run `{{TEST_CMD}}` with the
  runner's JUnit option (`--junitxml=Test_Instruction/{screen_key}/backend.junit.xml` for pytest) and keep the file.
  A test must name the rule it proves in its own name or docstring (`BR-ORD-01`), or the next
  stage cannot show it.
- **Stage 4b** — first the stack (`FRONTEND_TESTING.md` The Stack Before The Run): `/ak:dev-stack status`
  warms the frontend, and `/ak:dev-stack refresh` goes first when frontend code changed since the stack
  started. Write §Frontend, then run `{{FE_E2E_TEST_CMD}}` (and `{{FE_UNIT_TEST_CMD}}`
  if defined), plus the output comparison against the legacy samples. Keep the runner's JUnit result
  here too (Playwright: `--reporter=junit` with `PLAYWRIGHT_JUNIT_OUTPUT_FILE=Test_Instruction/{screen_key}/frontend.junit.xml`),
  and name the rule a test proves in its title (`BR-ORD-01: ...`), since a result file shows titles, not comments.
  4b ends with the visual run (`FRONTEND_TESTING.md` Visual Baseline): every visible state photographed
  inside the e2e container. Write candidates with `--update-snapshots` only when the screen has no
  accepted baseline yet or the parent sent a UI round; otherwise a failed comparison is a finding, never
  a reason to regenerate. Then build the sheet:

  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_ui_sheet.py" --screen "<screen>" --key {screen_key} --shots <snapshot dir> --record {{DOCS_DIR}}/Test_Instruction/{screen_key}/ui-signoff.json [--ref as-is=<screenshot>] [--ref to-be=<wireframe.html#anchor>]
  ```

  With no `--out` the sheet lands in `<repo>/.ak/ui-signoff/{screen_key}-round-N.html`, outside the e2e
  output folder a test rerun wipes, and `--record` appends the round (each state's sha256, the snapshot
  folder) to `ui-signoff.json`. Return the sheet's path. The parent (you, when this skill runs alone)
  asks the user once: `accepted`, or a numbered list of changes naming the states, judged against the
  look answers in the plan's §4.7. Never answer it. When the user answers, the parent adds `"decision"`
  (exactly `accepted`, or the list), `"by"` and `"date"` to that round; on `accepted` it commits the
  candidates as the baseline before Stage 6 and then reruns `screen_record.py --write --only coding`,
  since the commit changed the files the coding record lists. A sheet with every state unchanged needs
  no round.
  When the Design plugin is installed, run `design:accessibility-review` on the candidate screenshots before
  the question goes out, and put its findings beside the sheet: contrast, focus order and labels are
  cheaper to fix in the same round than after sign-off. The look itself stays the user's decision.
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
`Test_Instruction/{screen_key}/`; `screen_verify.py` reads all of them, and `screen_record.py`
(step 5) writes what they say into the test instruction. Write each file with the script, never by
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
in the config and G4 reads it. Step 5 runs after it too: `screen_record.py` reads its results folder
when the screen has no `Test_Instruction/{screen_key}/`, and `--results` names another. The steps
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
  --junit Test_Instruction/{screen_key}/backend.junit.xml [Test_Instruction/{screen_key}/frontend.junit.xml] \
  --tests <this screen's backend tests> [<its end-to-end spec>] \
  --coverage-map Test_Instruction/{screen}.md --out Test_Instruction/{screen_key}/rule-tests.json
```

A rule is **TESTED** only when a test that names it ran and passed. **FAILING**, **NOT RUN**,
**CLAIMED** (only the coverage map says so) and **UNTESTED** are gaps: write the missing test, or
record the gap in section 6. Point `--tests` and `--junit` at this screen's tests only; both take
several paths, so the backend tests and the end-to-end spec go in one run. When the
extraction's register holds no rule for the screen, use `--plan Screen_plans/{screen}.md` in place of `--ak` and
`--screen`: the rules are the ids its mapping rows carry (`BR-<PREFIX>-nn`, see `Screen_plans/README.md` §5).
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
calculation or validation the screen plan marks as critical.

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_canary.py" --root <code folder> \
  --file <file under root> --find "<exact text, once>" --replace "<broken text>" \
  --cmd "{{TEST_CMD}}" --out Test_Instruction/{screen_key}/canary-1.json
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
  --min-fresh 10 --min-kinds 4 --out Test_Instruction/{screen_key}/parity.json
```

Do not drop a fresh input because its output differs: that difference is the finding. Never write
`approvedDifference` yourself: write the difference and a proposal in the test instruction §5 and
return them. The parent asks the owner once, numbered, every difference of the screen, writes each
approval into its case with the owner's name and date, and files a `traceability` row marked
`wont_fix` per accepted difference; then rerun this step, G4 and step 5. If the
legacy system cannot run here, say so and do not count the case. A screen that produces no
output has no parity result, and G4 does not ask for one.

### 4. Gate G4

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_verify.py" --screen "<screen>" \
  --rule-tests Test_Instruction/{screen_key}/rule-tests.json \
  --canary Test_Instruction/{screen_key}/canary-1.json [Test_Instruction/{screen_key}/canary-2.json ...] \
  [--parity Test_Instruction/{screen_key}/parity.json] [--output-screen] --json > Test_Instruction/{screen_key}/g4.json
```

Add `--output-screen` when the screen produces a file or a response, so a missing parity result is
a finding. G4 reads the files and runs nothing, so run steps 1 to 3 after the last change. Exit 1
means findings exist, of any severity, LOW included; read `g4.json` for the severities.
`--fail-on HIGH` (or `MEDIUM`) exits 1 only at that severity or above; the default is `LOW`.

- **HIGH** blocks: stop and ask the user `examine` / `defer` / `cancel`, as for any gate.
- **MEDIUM and LOW** continue to Stage 5: file each as a `traceability` row in `Known_Issues.md`
  per `TRACEBACK_GATES.md`, so the reviewer confirms it.
- Write every waiver with its reason in `Test_Instruction/{screen}.md` §3.6, and the row number of
  each finding filed; the findings themselves are the g4 block (step 5).
- G4 reads the JUnit results and canaries you pass it, backend and frontend alike. A rule that only an end-to-end test proves is
  TESTED only when the frontend result file is passed to step 1; say in the report which files G4 read. When a test now proves a
  rule that was waived, G4 says to drop the waiver.

### 5. Write the facts into the test instruction

Last, after G4 and after any later rerun:

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_record.py" --docs {{DOCS_DIR}} --screen "<screen>" \
  [--results <results folder>] --stamp
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_record.py" --docs {{DOCS_DIR}} --screen "<screen>" \
  [--results <results folder>] --only test --write
```

`--stamp` records the commit and the uncommitted files the suites just ran against. A fix made after it
turns the results block stale and the screen's recommendation into `test rerun required`.

It writes the results, rules, g4, canaries and parity blocks of `Test_Instruction/{screen}.md` from
the result files; a result that is absent is said in its block, never guessed. Never type a count, a
rule's state or a parity verdict into the prose: a typed number is not retyped when a rerun changes
it, and the review then reads the stale one. `--check` in place of `--write` says whether the blocks
are still current.

Report the real numbers, the baseline, every skipped case with its reason, and the G4 findings.
End with the next step and offer to run it: `/ak:review-screen <screen>` once G4 has no open HIGH
and, for a frontend track, the latest UI round is `accepted`.
