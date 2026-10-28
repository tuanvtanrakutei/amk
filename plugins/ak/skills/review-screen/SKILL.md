---
name: review-screen
description: "Review one screen against every upstream artifact and record a verdict (Stage 5). Reviews whatever upstream artifacts exist and says what's missing, rather than refusing outright. Trigger when the user explicitly wants a review or a verdict for one screen. Examples: \"/ak:review-screen OrderEntry\", \"review screen X against its artifacts\", \"give a verdict for screen Y\"."
---

# Review One Screen

Run **Stage 5** for the screen named in the request, following `Code_Review/README.md`.
`TRACEBACK_GATES.md` governs how a gate finding is classified and whether it may be upgraded
or downgraded here. Read the stage card `${CLAUDE_PLUGIN_ROOT}/modernize/cards/review.md`, every part
of it (part 1's header names them), which carries both and the `Code_Review` README template, rather
than the manuals in full; open a manual section only when the card does not settle a question. Read
the project's `Code_Review/README.md` only for its overrides and its index (a thin file), or where a
full copy differs from the card. When the runtime has the `ak:reviewer` agent (opus), dispatch it as a fresh agent
that did not write the code.

The pipeline manuals named here by bare filename (`MASTER_WORKFLOW.md`, `TRACEBACK_GATES.md`,
`LEGACY_EVIDENCE.md`, the coding and testing rule documents, `CONVENTIONS.md`) ship with this plugin in
`${CLAUDE_PLUGIN_ROOT}/modernize/docs/`. Read a manual from the project's docs directory only when the
project keeps its own copy there under the same name; otherwise read the plugin's. Their `{{...}}` keys
resolve from `PROJECT_CONFIG.md`.

## Read everything upstream first, in one batch

If no screen was named in the request, stop before reading anything and
offer the registry rows that have a `Test_Instruction/{screen}.md` and no
`Code_Review/{screen}.md`, by `priority`, as a numbered list, and wait for the choice — do not
guess a screen from recent conversation context.

Then read the Stage 1 scope report (`screen_scope.py`), `Screen_plans/{screen}.md`, `Coding_Records/{screen}.md`,
`Test_Instruction/{screen}.md`, the code files the coding record cites, every traceability row
for the screen, and the open `Known_Issues.md` rows for the screen and module. These reads are
independent — issue them together. If the screen has a `PARITY.json` from `screen_parity.py`, read it too:
its verdict was computed from the bytes, so do not re-judge parity by eye. A `differs-approved` case is a
difference a person accepted; check its reason names the owner and the date and that a `wont_fix`
`traceability` row records it; an approval the tester wrote is a finding. Where the screen produces a file or a response and no
`PARITY.json` exists, say so as a finding.

If the screen has a `*.rule-tests.json` from `screen_rule_tests.py`, read it too: a rule that is not
TESTED (FAILING, NOT RUN, CLAIMED or UNTESTED) is a finding, whatever the coverage map says, and
every waiver needs its reason checked against the screen plan.

If any of the first four is missing, say which and review only what exists. A review that
silently covers less than it appears to is the failure this stage exists to prevent.

The measured facts in the coding record and the test instruction are generated blocks. Check that
they are current before reading them:

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_record.py" --docs {{DOCS_DIR}} --screen "<screen>" --only coding --check
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_record.py" --docs {{DOCS_DIR}} --screen "<screen>" --only test --check
```

Exit `1` names each stale or missing block: a finding for the stage that writes it, which reruns
`--write`. Do not rerun it yourself, since the review writes only `Code_Review/`.

For the frontend track, read the latest UI sign-off round (`Test_Instruction/{screen_key}/ui-signoff.json`,
else the table in `Test_Instruction/{screen}.md` §4.6). Until
it is `accepted`, review the backend only and say the frontend waits on the user: the look is their
decision. Once it is, check that the committed screenshot baselines are the accepted ones, and do
not judge the look again.

Read the Stage 4 gate G4 findings in `Known_Issues.md` too (`screen_verify.py` computes them from the parity,
canary and rule-test results). Confirm or adjust each with a recorded reason; none of them is closed by the
coverage map alone.

## Optional pre-pass

When the Engineering plugin is installed, run `engineering:code-review` over the screen's diff, and the built-in
`security-review` when the screen adds an endpoint or a permission check, before the checklist. Fold what they find
into the findings table with a file and line, like any other finding; they shorten the reading pass, they do not
replace it, and they know nothing of legacy parity or the traceability rows, which stay this review's.

## Verdict

Write `Code_Review/{screen}.md` with findings and one verdict. Name each finding's severity with
the template's words only: blocker, should-fix, nit, follow-up. A blocker sends the screen back
to Stage 3a; a business-rule ambiguity sends it back to Stage 1 with the business owner, not
back to coding.

The file holds the current review only. Move the previous iteration's findings table and append
the changelog row to `Code_Review/{screen}.history.md`; read that file only to look up a finding's
earlier disposition by its number, since the next iteration would otherwise read every earlier one.

`status_be` / `status_fe` become `verified` **only** when this stage approves. `implemented`
means code exists; `verified` means this review passed. Conflating them is how a project comes
to believe it has verified work it has only written. The review writes only `Code_Review/{screen}.md`
and its history: the registry status, the issue rows and the `Code_Review/README.md` index row are
intended rows, written by the parent at update gate 3 (by you, when this skill runs alone, after the
review file is written).

## Checks that catch what a reading pass misses

- **A decorator being present proves nothing if the function it calls returns immediately.**
  Open the function.
- **A test being present proves nothing if a fixture patches out the thing under test.** An
  autouse fixture that mocks the check makes every test pass regardless.
- **A "latest row" query needs a total order.** Ordering on a timestamp alone ties, and the
  tie-break is arbitrary — a real defect found this way returned the wrong import batch.
- **A test that restates the query it verifies cannot fail when production is wrong.** Both
  sides carry the same fault.
- **A resolved issue row citing a file that no longer exists** is stale documentation; run the
  `validate-docs` skill rather than judging by eye.

Report findings ranked most severe first, with the failing scenario for each — concrete inputs
or state leading to the wrong output. A finding without one is a guess.

When this review approves the frontend and `FE_REFERENCE_SCREEN` in `PROJECT_CONFIG.md` is
still `n/a`, offer to name this screen there: it is the first reviewed example the next
screen's Stage 3b can follow. The user accepts or names another; the stage does not write it
unasked.

End with the next step and offer to run it: on `approved`, Stage 6 (`/ak:modernize-screen
<screen>` with `accept only`); on a blocker, `/ak:code-screen <screen>`; on a business-rule
ambiguity, the question for the business owner, which no skill answers.
