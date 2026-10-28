<!-- card: s6 -->
# Final Acceptance

> **Template.** Copy to `{{DOCS_DIR}}/Final_Acceptance/README.md`.
>
> **These are Stage 6's own steps, and the parent runs them** (`MASTER_WORKFLOW.md` runs the pipeline). Final Acceptance is **Stage 6**. It runs only after Stage 5 returns `approved` or `approved with follow-ups`.

Stage 6 artifact. One file per screen: a generated page of the facts the decision rests on, and the user's decision.

## What Stage 6 Is, And Is Not

**It is** a decision gate. `screen_record.py` writes the page from the files: the Stage 5 verdict and its open findings, the test results and G4 counts, the latest UI sign-off, the defaults the screen proceeds on, and a recommendation computed from them. The user reads it and decides. No agent writes the page: everything on it is a fact a file already holds, and prose written around facts is where a stale number gets in.

**It is not** another technical review pass. Stage 5 already checked rule compliance, contract match, and test evidence. Repeating that here wastes the reviewer's attention and produces two verdicts that will eventually disagree.

**It is not merge.** Acceptance means the screen is ready to merge. Who merges, when, and under what branch policy stays outside this pipeline.

## Why A Separate Stage

Stage 5 answers "is this correct?" Stage 6 answers "do we take it?" Those are different questions with different owners, and collapsing them produces a reviewer who either rubber-stamps business risk or blocks a technically sound change over a business preference.

The separation also gives the business owner one artifact to read per screen instead of a code review they were never the audience for.

## When To Run

Only after all upstream artifacts exist and Stage 5 has approved:

| Artifact | Required state |
|---|---|
| `Screen_plans/{screen}.md` | Exists, both contracts present |
| `Coding_Records/{screen}.md` | Exists for the tracks under acceptance |
| `Test_Instruction/{screen}.md` | Exists, results recorded |
| `Code_Review/{screen}.md` | Exists, verdict `approved` or `approved with follow-ups` |

If any is missing, stale, or blocked, return to that stage first.

## Steps For Stage 6

The parent runs them, not a stage agent, because the decision is the user's.

```text
Run Stage 6 (Final Acceptance) for this screen:

- screen: {screen}

1. Confirm Code_Review/{screen}.md exists with verdict `approved` or `approved with follow-ups`.
   Stop if not.
   On a frontend track, confirm the accepted screenshot baselines are committed: the page reads each
   state's file out of the commit at HEAD and compares its sha256 with the one the accepted round of
   Test_Instruction/{screen_key}/ui-signoff.json recorded. Commit them first if they are not, then
   rerun `screen_record.py --write --only coding` (the commit changed the files the record lists).
2. Write the page:
   python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_record.py" --docs {{DOCS_DIR}} --screen "{screen}"
     --ak {{AK_RUN_DIR}} --only accept --write
   It creates Final_Acceptance/{screen}.md when absent and rewrites its acceptance block.
3. Route by the recommendation (Routing below). On `approve` or `approve with follow-ups`, show the
   user the recommendation with the rule that fired, the open findings, and every default with its
   if_wrong: they accept those defaults along with the screen. Ask once: accepted, rejected, or
   changed with what. Wait.
4. When they answer, write User Decision: their decision, who, the date they answered, and their
   words as the note. Then add the index row below.

Rules:
- Do not state the screen is ready to merge unless the decision is `accepted`.
- On `fix required` or `test rerun required`, do not ask for acceptance: name the exact route back.
  On `business decision required`, ask the decision the page names, not acceptance.
- Do not re-litigate Stage 5 findings. The page carries the verdict; the user decides on it.
- Leave User decision as pending until the user actually answers. Never fill it in on their behalf.
- Never edit the acceptance block. Rerun the script.
```

## File Naming

One file per screen: `{{DOCS_DIR}}/Final_Acceptance/{screen}.md`, matching the `screen` value in `Screens_Registry.md`.

## Required Structure

The page `screen_record.py` creates when the file is absent:

```markdown
# {screen} — Final Acceptance

<!-- ak:facts acceptance -->
...
<!-- /ak:facts -->

## User Decision

- **User decision**: pending
- **By**:
- **Date**:
- **User decision note**:
```

The field names are the ones the review queue reads: a page that names them differently drops out of the queue of items waiting on a person.

The acceptance block holds the Stage 5 verdict and its open findings by severity; each suite's pass or fail and the G4 counts; the latest UI sign-off round; the decision items that block and those the screen proceeds on by default, each with its `if_wrong`; and the recommendation with the rule that fired. Each rerun rewrites the block. The script writes `pending` once, when it creates the page, and never touches User Decision again.

## Routing

The recommendation is computed; the first rule that holds fires.

| Recommendation | When | Next step |
|---|---|---|
| `fix required` | An open blocker finding, a suite failed, or the committed baselines differ from the accepted ones | Return to Stage 3, then rerun 4, 5, 6; for the baselines, commit the accepted candidates (or open a new UI round) and rerun 6 |
| `test rerun required` | A track with work has no suite result | Return to Stage 4, then rerun 5, 6 |
| `business decision required` | A decision item blocks the screen, or the latest UI round is not `accepted` on a track with frontend work | Stop; ask the user |
| `approve with follow-ups` | Open should-fix, follow-up or nit findings, G4 MEDIUM or LOW findings, or defaults | Ask the user; on `accepted`, ready to merge, follow-ups recorded in `Known_Issues.md` |
| `approve` | None of the above | Ask the user; on `accepted`, ready to merge |

On `rejected` or `changed`, route as the user said. A rollback they ask for: list the exact files, commits, and tests, and ask before touching anything.

## Registry Interaction

Stage 6 does **not** write track status in `Screens_Registry.md`. `verified` is granted by the Stage 5 verdict gate, because it records technical verification.

Acceptance is a business decision that does not change how a later pipeline run should behave — an accepted screen and a merely-reviewed one are both in Refresh mode. Keeping acceptance out of the registry leaves that file focused on its one job: resolving run mode. Acceptance state lives here, indexed in the table below.

<!-- /card -->
<!-- card: none -->
## Current Final Acceptance Documents

| Screen | File | User decision | Date |
|---|---|---|---|
| | | | |

<!-- /card -->
<!-- card: s6 -->
## Writing Rules

1. Never edit the acceptance block. A fact retyped by hand is the one that goes stale; rerun the script.
2. Never fill in User Decision yourself. A pending decision recorded honestly is useful; an assumed acceptance is a fabrication that later reads as approval.
3. Write the user's own words as the note, so a `changed` says what was asked for.
4. For a rollback the user asks for, be specific enough that they can judge the risk without opening the code.
5. Record the date the decision was actually taken, not the date the file was last edited.

<!-- /card -->
<!-- card: none -->
## Related Documents

| Document | Relationship |
|---|---|
| `MASTER_WORKFLOW.md` | Runs this stage; defines the routes out of it |
| `Code_Review/{screen}.md` | Upstream: the verdict and open findings the page shows |
| `Test_Instruction/{screen}.md` | Upstream: the results and UI sign-off rounds the page shows |
| `modernize/scripts/screen_record.py` | Writes the page and computes the recommendation |
| `Screens_Registry.md` | Not written here; `verified` comes from Stage 5 |
| `Known_Issues.md` | Where a follow-up accepted at this stage is recorded |
<!-- /card -->
