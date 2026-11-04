# Known Issues, Decisions, And Cross-Screen Q&A

> **Template.** Copy to `{{DOCS_DIR}}/Known_Issues.md`.

The project's issue log: every bug and every task left to do, whether it belongs to one screen or spans several. A screen keeps no bug file or deferred-items list of its own, so an issue has one home and one number. Decisions and legacy facts are not issues: a choice for the new system is a decision (`decisions/register.json`), and a measured fact about the legacy that corrects the extraction is an erratum (`errata.json`).

## What Goes Where

| Issue | Home |
|---|---|
| Defect found in one screen, at any stage | **here**, `Affects` naming the screen |
| Item deferred while coding a screen | **here**, with the trigger that reopens it |
| Business rule unclear for one screen | The extraction's decision queue when it raised it (a question, or a risk's disposition); a default the stage applied is a decision in `decisions/register.json`; a question with no safe default is a `business` row here. The contract's gap matrix cites the id |
| A difference from the legacy, accepted or proposed | `decisions/register.json`, kind `difference` — not here |
| A deviation from the screen's contract | `decisions/register.json`, kind `deviation` — not here |
| A legacy fact that contradicts the extraction | `errata.json` — not here |
| Review finding on one screen | The screen's code review (`screens/{screen_key}/code-review.md`) findings; a follow-up the review defers comes here |
| **Legacy defect pattern repeating across screens** | **here** |
| **Tooling or infrastructure issue affecting several modules** | **here** |
| **Decision that changes a system-wide rule** | **here** |
| **External blocker** — file share down, reference database unavailable | **here** |
| **Coverage gap raised by a gate** | **here**, as `traceability` |

If the same open item is being copied into two per-screen files, promote it here and link both files to the row.

## Issue Types

| Type | Meaning |
|---|---|
| `legacy-bug` | Defect in the legacy behavior. Decision needed: preserve or fix. When the extraction already raised it as a risk (`RD-`, `RA-`, `RW-`), the row is a pointer to that id and the decision queue's item for it, not a second copy of the text |
| `tech-stack` | Framework, database, library, tooling, build, or test-infrastructure issue |
| `business` | Business-rule ambiguity or a decision needed at system level. When the extraction already raised it as a question or unknown (`Q`, `UK-`), the row points at that id rather than restating it |
| `data` | Reference data quality, encoding, missing seed, or a gap in the table mapping |
| `environment` | Reference database unreachable, file share down, CI broken, secrets missing |
| `process` | Workflow, documentation, or policy issue affecting how screens get built |
| `traceability` | Coverage or verification gap surfaced by gate G1, G2, G3, or G4. Carries a severity suffix — see below |

## Status Lifecycle

```text
open  →  in_progress  →  resolved
                      →  deferred
                      →  wont_fix
```

- `open` — identified, not yet investigated
- `in_progress` — owned, work underway
- `resolved` — closed with a recorded outcome
- `deferred` — out of current scope; will reopen on a stated trigger
- `wont_fix` — deliberate decision not to act, with the reason recorded

### Severity Suffix For `traceability` Rows

Rows of type `traceability` carry severity in the status cell: `open (HIGH)`, `open (MEDIUM)`, or `open (LOW)`. The gate that found it assigns the severity per `TRACEBACK_GATES.md`; the Stage 5 reviewer may change it with a recorded reason.

A HIGH row should be resolved before the pipeline run that produced it finishes, because HIGH blocks and prompts the user immediately. MEDIUM and LOW are confirmed at Stage 5.

## Active Log

Newest first. Never delete a row — the audit trail is the point of the file.

| # | Date | Type | Title | Affects | Status | Owner | Decision / Next step |
|---|---|---|---|---|---|---|---|
| 1 | YYYY-MM-DD | | | | open | — | |

`Date` is the date the event actually happened — when the gate fired, when the defect was found, when the decision was taken. It is **not** the date someone last edited the file. A row recording a May finding keeps its May date forever, even when updated in July.

When closing a row, set the status and add `Closed: YYYY-MM-DD` with the change or review that resolved it in `Decision / Next step`.

## Row Format

Fill every column. Write `—` for one that genuinely does not apply.

For a row needing more than one line of explanation, add a subsection below keyed to the row number:

```markdown
### Issue #N — Title
- **Reported by**:
- **Reproduce**:
- **Evidence**: file and line, screenshot path, or command output
- **Discussion**:
- **Decision**: (when resolved)
- **Closed**: YYYY-MM-DD
```

Use subsections sparingly — when the table row would otherwise become unreadable.

## When Rows Are Written

Tied to pipeline events, not to whim.

| Trigger | What happens here |
|---|---|
| Gate G1, G2, G3, or G4 finds a gap | New `traceability` row with a severity suffix |
| Coding stage end | New rows for blocking questions, deferred items and defects found while coding |
| Test stage end | New rows for defects the tests found that are not fixed in this run |
| Review verdict | New rows for systemic follow-ups; closure of rows this change resolved |
| Pipeline abort from a cross-screen cause | New `environment`, `data`, or `tech-stack` row |
| User assigns an owner | Status `open` → `in_progress`, owner filled |
| User defers or declines | Status → `deferred` or `wont_fix`, with a reason |

Forbidden: adding a row for a decision or an erratum (each has its own register); closing a row without naming what resolved it; two agents writing this file at once — stage agents return intended rows and the parent agent writes them.

## How Agents Use This File

At pre-flight the agent greps this file for the target screen and its module, lists every `open` or `in_progress` row, and reports them before Stage 1. Rows of type `traceability` get particular attention because they change what the current run's gates should look for.

This is what stops the same legacy defect being rediscovered and re-argued on every screen that touches it.

## Archive Policy

The log grows. When it passes roughly 150 rows or becomes slow to search:

1. Move rows that are `resolved` or `wont_fix` with a close date older than 90 days into `Known_Issues_Archive.md`.
2. **Keep the original row numbers.** Cross-references in old changes, reviews and code comments must still resolve.
3. Never archive `open`, `in_progress`, or `deferred` rows regardless of age. A deferred row is tracking work that has not happened, so it belongs in the active log until it does.
4. Archive in its own change, not bundled with screen work, and note the row range moved.

## Related Documents

| Document | Relationship |
|---|---|
| `MASTER_WORKFLOW.md` | Reads this log at pre-flight; defines the gates that write to it |
| `TRACEBACK_GATES.md` | Severity semantics for `traceability` rows |
| `Screens_Registry.md` | Source of the screen and module identifiers used in rows |
| `decisions/register.json`, `errata.json` | Where decisions and legacy facts go instead of here |
| `screens/{screen_key}/code-review.md` | Reads the screen's open rows; returns the rows to open or close at update gate 3 |
