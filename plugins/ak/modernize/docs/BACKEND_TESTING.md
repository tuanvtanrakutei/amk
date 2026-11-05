# Backend Testing Method (Stage 4a)

> **Layer 1 document.** The transferable method for testing a modernized screen's backend. Commands and paths resolve from `PROJECT_CONFIG.md`.
>
> File layout, naming, fixtures, markers, and coverage expectation are `CONVENTIONS.md` §4 — this document does not repeat them. It covers what to test, in what priority, and how to read the result honestly.

Stage 4a of `MASTER_WORKFLOW.md`. Runs before Stage 4b, which needs a working backend.

<!-- card: none -->
## Contents

- [Role](#role)
- [Source Of Truth, In Priority Order](#source-of-truth-in-priority-order)
- [The Three Tiers](#the-three-tiers)
  - [The Rule That Matters Most](#the-rule-that-matters-most)
- [Mocking Principle](#mocking-principle)
- [Pre-Check: Is The Environment The Problem?](#pre-check-is-the-environment-the-problem)
- [Format Portability](#format-portability)
- [Reading Results Honestly](#reading-results-honestly)
- [What Every Screen Must Cover](#what-every-screen-must-cover)
- [Recording Results](#recording-results)
- [Relationship To The Pipeline](#relationship-to-the-pipeline)
- [What This Document Is Not](#what-this-document-is-not)

<!-- /card -->
<!-- card: s4a -->
## Role

**You are a tester, not a fixer.** The screen was implemented by someone else, possibly by an earlier pipeline pass.

- Do not fix production code to make a test pass. Fix the test's setup or assertion; if the expectation itself was wrong, that is a correction to the screen's contract, recorded as a finding.
- Do not weaken an assertion to turn a test green.
- Where behavior deviates from the specification, write a finding with root cause, impact, and suggested fix — and stop there.

## Source Of Truth, In Priority Order

1. The screen's tests (`screens/{screen_key}/tests.md`) — the case list, if it exists
2. The screen's contract (`screens/{screen_key}/contract.md`) — the backend contract: endpoints, request/response shape, side effects
3. Legacy evidence — the exported VBA, query, or stored procedure, read with `{{SOURCE_ENCODING}}`
4. Current code — last resort. When used, say so explicitly: *expected behavior derived from the current implementation; no specification comparison performed.* That sentence is the difference between a test that verifies a requirement and one that merely freezes today's behavior.

<!-- /card -->
<!-- card: s4a s5 -->
## The Three Tiers

Classify every test, then push it as far toward UNIT as the logic under test allows.

| Tier | Covers | Method | Case id |
|---|---|---|---|
| **UNIT** | Pure logic: calculations, validation rules, serializer transforms, permission classification | Fully mocked, no database | `TC-{SCREEN}-UNIT-NN` |
| **API** | The endpoint contract: request/response shape, status codes, side effects, transactional integrity | `@pytest.mark.django_db`, real ORM against the test database | `TC-{SCREEN}-API-NN` |
| **PARITY** | Output fidelity: does the generated file or JSON match the legacy sample — column order, headers, formatting, encoding | Call the real service, then parse the produced artifact structurally | `TC-{SCREEN}-PARITY-NN` |

### The Rule That Matters Most

**A test is UNIT or API, never both, and the marker must say which.** A class marked `unit` whose method reaches the database is not a faster unit test — it is an API test wearing the wrong label, and pytest-django will block the connection and raise from deep inside Django rather than from your assertion. Read that error for what it is: a missing `@pytest.mark.django_db`, not a product defect. This happened repeatedly on this project; grouping the resulting failures by signature (see Reading Results Honestly, below) is what made the pattern visible instead of debugging each one as a separate mystery.

## Mocking Principle

**Mock a whole collaborator, or none of it.** A queryset chain — `.select_related().filter().values_list().order_by()` — is one collaborator. Stubbing one link and letting the next hand back a fresh auto-mock is the single most common backend test defect found on this project: the untouched link returns nothing, the test sees zero rows instead of an error, and the failure reads as a logic bug rather than a stale mock. It recurs every time the service under test gains a `.filter()` or reorders a call the mock did not anticipate.

| Target | Treatment |
|---|---|
| A queryset chain | Mock every link to return the same mock object, or don't mock the ORM at all and use `@pytest.mark.django_db` |
| An external system (NAS, SMB share, third-party API) | Always mock. Never let a UNIT or API test depend on network reachability |
| The permission check | Follow the project's `mock_permission_checks`-style fixture if one exists — but see the note below |
| The row your assertion targets | Never mock. If the object under test is a `MagicMock`, the assertion is checking the mock's behavior, not the code's |

**An autouse fixture that mocks the thing under test makes every test pass regardless of whether the real code works.** If the suite has an autouse fixture patching permission checks or a similar cross-cutting concern, a test that means to verify enforcement must explicitly opt out of it — otherwise the suite has no coverage of that concern at all, and nothing will ever fail to reveal that.

For PARITY tier, do **not** mock the artifact generation. The point of that tier is that the real code produced the real bytes.

**Compare the bytes with a script, not by eye.** Save the legacy output once, produce the new output from the same input, list both in a `cases.json` and run `screen_parity.py` on it. It compares every byte, masks only the spans you name (each with a reason), accepts last-digit rounding of decimal numbers only inside a declared tolerance, and records any difference that names the decision waiting for the owner (`proposedDifference`) or that the owner accepted (`approvedDifference`). A missing file, an empty output or a run that compared nothing is a failure, never a pass. Keep `PARITY.json` in the screen's evidence folder; the Stage 5 review reads it instead of judging parity from a screenshot or a sample.

**Add inputs nobody used.** A sample set that only matches on the cases its author chose says little. After the recorded cases match, write at least ten more inputs that were not in the sample set and run them through the legacy system and the new one: boundaries (smallest, largest, one past each limit), the empty input, an oversize one, malformed records, rows in a different order, and the encodings the operator's own tools produce. List each as a case with `"origin": "fresh"`, the `"input"` file it ran on and its `"kind"`, and run `screen_parity.py --min-fresh 10 --min-kinds 4`. A fresh case counts once, only when it was compared and no other case ran on the same input bytes; ten inputs of one kind do not meet the minimum of kinds. A fresh input whose output differs is a finding, not a case to drop.

**A difference is a decision for the owner, recorded, not asked.** Nobody is asked during the stage: on a measured run the owner was asked about parity differences three times at 4a, and later took the default of every question that had one. So for each difference the tester:

1. records a decision of kind `difference`: `adr.py record --docs <docs> --id D-{screen_key}-<n> --kind difference --screens {screen_key} --question "<case>: the new output differs from the legacy" --answer "<the cause, in one plain sentence>" --evidence <the parity case file>`. A cause the owner cannot read ("byte 412 differs") is not a cause. For a difference of order only, write "same rows, other order", and name the order each side uses;
2. writes the case's `proposedDifference` as that decision id (`"proposedDifference": "D-<key>-3"`), never `approvedDifference`, which only the owner's answer writes. `screen_parity.py` fails a case that differs with neither field, and G4 calls that NO PARITY, a HIGH finding that would stop the screen on a question only the owner can answer;
3. reruns parity, G4 and `screen_record.py --write --only test`.

Parity then says PARITY PENDING and G4 lists the difference at MEDIUM, the reviewer sees its reason, and the owner review shows it with its cause (`MASTER_WORKFLOW.md` §Owner Review). The decision is its record; no issue row is written for it. When the owner answers `ok`, `owner_review.py read` writes `approvedDifference` on every case that proposes the decision, and parity and G4 run again (the case is then LOW). If the owner answers `change:`, the case keeps its `proposedDifference` and the difference goes back as a fix with the rest of the owner's changes. A difference whose cause is a legacy fact the extraction does not hold (an order the extraction states otherwise, a grouping it never names) is also an erratum: `errata.py record` with the case file as its evidence (`MASTER_WORKFLOW.md` §Errata).

**Running the legacy system has an effect** (it opens the legacy runtime, may lock its files, and writes captures). It is granted once for the project in `PROJECT_CONFIG.md` §Standing Permissions. When that section does not grant it, ask once, record the answer there, and do not ask again per screen.

<!-- /card -->
<!-- card: s4a -->
## Pre-Check: Is The Environment The Problem?

Before writing a single test, or before trusting a batch of failures as defects, rule out the
environment itself:

- **Migrations.** Run `manage.py makemigrations --check --dry-run`; its output must be empty. A
  non-empty result means a model has no migration in this environment — tests touching that
  table will fail with `relation "..." does not exist`, which reads as a data-layer bug but is a
  missing migration. What it means depends on `{{MIGRATIONS_POLICY}}`:
  - `owned` (the default): the migration belongs in the change. An empty result **closes Stage
    3a**, and the reviewer runs the check again at Stage 5; a non-empty one is a defect of the
    coding stage — run `makemigrations`, commit the file with the model, and rerun.
    `dev_stack.py up` runs the same check after `migrate` and reports the missing migrations
    without generating them.
  - `per-environment`: migration files are git-ignored and generated on each environment, so the
    fix is running the generation step locally (`dev_stack.py up` does), not filing a defect.
    The schema change itself is measured with `dev_stack.py schema-diff`.
  - `external`: a non-empty result names a model this project should not have; stop and follow
    `{{MISSING_MODEL_ESCALATION}}`.
- **Multi-database declarations.** A test touching a non-default database alias (a `target_big`,
  a reporting replica) needs `@pytest.mark.django_db(databases=[...])` naming every alias it
  reaches, not just the bare marker. The error — `Database threaded connections to 'X' are not
  allowed in this test` — names the missing alias directly; read it rather than guessing.
- **The database is reachable at all.** A suite that was green minutes ago and is now failing
  everywhere, across files you did not touch, is very likely infrastructure — a stopped
  container, not a regression. Confirm on one untouched, previously-passing test before
  attributing anything to your change.

<!-- /card -->
<!-- card: s3a s4a s5 -->
## Format Portability

A test asserting an exact export format must pass on **every platform tests actually run on**,
not only the deployment container. `strftime("%-I")` — 12-hour clock without zero padding — is
a glibc extension: correct in the Linux container, `ValueError: Invalid format string` on a
Windows development machine. The defect was invisible for as long as no test pinned the output,
because the code path that mattered simply could not run locally.

- Pin the exact output string for any hand-built format, not just its general shape. A test
  asserting `len(row) == 29` catches nothing about the timestamp column's content.
- Cover the boundary values, not only a convenient one. For a 12-hour conversion: midnight and
  noon, where an off-by-one hides.
- If a platform-specific primitive is unavoidable, that is the finding, not something to work
  around silently in the test. Report it — the fix is almost always a portable replacement in
  the seven or eight lines around the primitive, not a test-side workaround.

<!-- /card -->
<!-- card: s4a s5 -->
## Reading Results Honestly

- **Establish the baseline before attributing a failure.** Stash your change, run the suite,
  restore it, and compare. A change that appears to break 13 tests may be revealing 1
  pre-existing failure and 12 you actually caused — or the reverse. Quoting a count without the
  baseline is a claim with no evidence behind it.
- **`ERROR` is not `FAILED`** — see `CONVENTIONS.md` §4.3. Resolve errors first; a suite with
  errors has parts that have never been exercised, not merely parts that are broken.
- **Group failures by error signature, not by file**, when there are more than a handful.
  `scripts/triage_suite.py` (skill: `triage-suite`) does this mechanically — it turned 49
  failures into 3 root causes on this project, two of which were fixed in a few lines once
  identified. A wall of red read file-by-file gets triaged one test at a time and looks far
  worse than it is.
- **A test that passes before and after a change proves nothing** as a regression test. If the
  point is to pin a fix, show the test failing against the unfixed code first.

## Which Rules The Tests Back

A coverage map that says a rule is proved by a test is a claim. `screen_rule_tests.py` reads the
screen's rules from the extraction and the runner's JUnit XML, and gives each rule one state.

| State | Meaning |
|---|---|
| **TESTED** | A test that names the rule ran and passed, and none that names it failed |
| **FAILING** | A test that names the rule failed or errored |
| **NOT RUN** | Only skipped tests, or a test in the source with no result, name the rule |
| **CLAIMED** | Only the coverage map names it |
| **UNTESTED** | Nothing names it |
| **WAIVED** | A person set it aside with a reason; still listed |

Only TESTED is a pass. A test names a rule in its own name or class name, or, in a Python test
file, in the function's docstring, decorator or a comment, or in the class's docstring or
decorator. Use separators (`test_br_ord_01_rounds_up`): `BR-ORD-01` never matches `BR-ORD-011`.
A run that executed no test, a log, and a count typed into a document show no test names and
back no rule.

## Prove The Tests Can Fail

A suite that is green proves the tests agree with the code. It does not prove they could
disagree. After the suite is green, run `scripts/screen_canary.py`: it copies the code to a
scratch folder, runs the suite untouched, breaks one line that matters (a rounding mode, a
threshold by one, a comparison) and runs the suite again. The real code is never written.

| Verdict | Meaning | Next |
|---|---|---|
| **CAUGHT** | Green before, at least one test failed after | The only pass |
| **SURVIVED** | Still green with the line broken: no test depends on it | Add the missing test, run the canary again |
| **INCONCLUSIVE** | The break stopped the tests from running (error, timeout, no result) | Choose a break that still builds |
| **NO BASELINE** | The untouched copy was not green | Fix the suite first; a failure after a break proves nothing |

Choose the line from the screen's rules, not from the code that is easiest to change. Break the line that applies a value, not the constant that holds it: a test that imports the constant builds its expectation from it, so changing the constant moves the test with it and the canary SURVIVES without showing a weak test. One canary
on one rule says nothing about the other rules: run one for each calculation or validation the
screen's contract marks as critical.

## What Every Screen Must Cover

Derive the case list from the contract's backend part — every endpoint and side effect
appears exactly once in the tier classification. Beyond that, these are always in scope:

- **Per endpoint**: the success path, and its primary validation-failure path.
- **Permission**: per `{{BACKEND_RULES_DOC}}` §12 — read-tier classification, and whether
  enforcement is actually exercised rather than bypassed by an autouse fixture (see Mocking
  Principle, above).
- **Calculations**: rounding boundaries and zero/negative-quantity edge cases, not just the
  typical case.
- **Transactional integrity**: a write touching more than one row or model rolls back
  completely on partial failure.
- **Output path**: for a report or export endpoint, PARITY-tier coverage of the generated
  artifact against the legacy sample.
- **Input path**: for an import or upload endpoint, cover the encodings the operator's own
  tools produce, a header row in a different column order, one case per row-level validation
  rule, and — where the import replaces data — a **forced** mid-write failure proving the
  rollback. Force it by patching the write to raise; a test that merely hopes for a partial
  failure passes while the transaction boundary is missing. Where an export of the same table
  exists, assert that the export re-imports unchanged: it is the cheapest guard against the
  two column lists drifting apart.

## Recording Results

The result files go into the screen's evidence folder (`screens/{screen_key}/evidence/`), and the
case list into the screen's tests (`screens/{screen_key}/tests.md`) §Backend, the same file the
frontend track uses for §Frontend. Every status line in the tests is generated by
`screen_record.py --write --only test`; write none by hand. One place per screen means the Stage 5
reviewer reads one place and the registry's `status_be` has a single evidence source.

Every finding carries: case id, expected, actual, root cause where known, impact, and suggested
fix. A finding without an expected-versus-actual pair is an opinion.

<!-- /card -->
<!-- card: s4a s5 orch -->
## Relationship To The Pipeline

- Runs as Stage 4a, beside Stage 4b once both coding stages have closed: 4b needs a running backend, not 4a's results. 4a's suites take the stack lock because they use the shared test database.
- Its results are one of the inputs the Stage 5 reviewer checks.
- It does not set `status_be` — only a Stage 5 approval does that.
- Findings that affect more than one screen, and defects left open, are returned as intended `Known_Issues.md` rows; the parent writes them.

<!-- /card -->
<!-- card: none -->
## What This Document Is Not

- Not file layout, naming, fixtures, or markers — `CONVENTIONS.md` §4.
- Not the "a test must call the code it verifies" rule — `CONVENTIONS.md` §4.3b.
- Not permission-audit method — `{{BACKEND_RULES_DOC}}` §12.
- Not legacy-evidence anchor format — `TRACEBACK_GATES.md` §Anchor Format.
- Not project-specific credentials, ports, or container names. Those belong in the project's
  own testing notes, never in this document or in a shared plugin.
<!-- /card -->
