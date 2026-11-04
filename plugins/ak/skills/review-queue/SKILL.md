---
name: review-queue
description: "Write the project's review queue - one page of everything that waits on a person: open decisions, unacknowledged errata, plan rows nobody decided, unsigned manual tests, issue rows that need a decision, asks of other teams not yet delivered, with due dates. Writes docs/Review_Queue.md and docs/review_queue.json and nothing else. Trigger when the user or an owner asks what needs them, what is waiting on a person, what to decide today, or wants the queue refreshed. Examples: \"/ak:review-queue\", \"what is waiting on me\", \"what needs a decision today\", \"refresh the review queue\"."
---

# Review Queue

Agents maintain the phases and the modernize documents; people review and decide. This skill
writes the one page that says what a person has to do. It decides nothing and answers nothing.

## Run it

From the modernize repository:

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/review_queue.py" --repo .
```

It finds the docs folder (`docs`, or the one folder holding `PROJECT_CONFIG.md`; `--docs-dir`
overrides) and the investigation workspace (`--workspace`, else `AK_RUN_DIR`, else the repo's
parent folder when it holds `manifest.yaml` and `output/`). It writes:

- `docs/Review_Queue.md`, `Audience: person`: a count line, then one table sorted by risk, kind
  and screen. When nothing waits, one line says so.
- `docs/review_queue.json`, for agents and the pipeline: the same items with every field
  (`id`, `kind`, `risk`, `screens`, `ask`, `evidence`, `how_to_record`, `source`, `status`,
  `start`, `due`), and the `as_of` day.

`--as-of YYYY-MM-DD` (default today) is the day overdue is counted against; the same state and
the same `--as-of` give the same bytes. A file it did not write is refused (exit 1); pass
`--force` only when the user says to replace it. `--dry-run` prints the count line and writes
nothing. Exit 2 means it could not run.

## What it reads

| Kind | Source | Waits while |
|---|---|---|
| decision | `{APP}_DecisionQueue.json` (`$ak decisions`) | an item is blocking, proceeding on a default, waiting behind another, or answered by the customer and not recorded |
| erratum | `{APP}_Errata.json` | an entry has no `acknowledged_by` |
| plan approval | the screen's contract (`screens/{screen_key}/contract.md`) §5 `open-decision`, §6 `open` | the row cites no decision-queue item |
| test sign-off | the screen's tests (`screens/{screen_key}/tests.md`) Tier 3 rows | `Verified by` is empty |
| review | a screen verified before the one-folder layout: its acceptance page | User decision is `pending` |
| issue | `Known_Issues.md` Active Log | `open` and `business` or `legacy-bug`, or `traceability` `open (HIGH)`, and not a pointer to a queue item |
| issue | `Screens_Registry.md` | a track is `blocked` and nothing above names the screen |
| external | `External_Dependencies.md` | a row's State is not `done`: an ask of another team or system |

Items already with the customer and items settled by standing policy are counted in a note,
not listed: the owner cannot act on them.

## Risk

From the source's own severity or blocking flag:

- decision from the queue: high with no default or a HIGH severity, medium for MEDIUM, low otherwise;
- erratum: its severity, medium when it has none;
- plan approval and test sign-off: medium;
- review: high unless the recommendation is approve or approve with follow-ups;
- issue: high for `open (HIGH)` and for a blocked track, else the row's suffix, medium without one;
- external: high when it blocks a screen in the registry and is still `to-send`, or when it is
  overdue; medium otherwise.

## Due dates

An item has a `start` only when its source records a date: an erratum's `created_at`, a
dependency's `Sent on`, a pending answer's `Asked on`, an issue row's `Date`. Its `due` is the
source's own `Due` (a column, or an erratum's `due` field), else `start` plus the kind's days
in `REVIEW_DUE_DAYS` (`docs/PROJECT_CONFIG.md`, e.g. `erratum=5, decision=3, external=10`; a
kind left out takes the default, `n/a` turns the defaults off). A source's own `Due` stands on
its own: a `to-send` row with a `Due` is overdue after it, with no start date. A default
deadline needs a start; with neither, there is no due. The JSON
carries only the two dates; the page's Status column says `overdue` or `due YYYY-MM-DD`,
counted as of `--as-of`.

The script reads each screen's files through `screen_paths.py`, so a screen verified before the
one-folder layout is read where its files are; such a screen may still show a pending answer in its
old coding record.

What it does not list yet: a screen waiting for its owner review after Stage 5. That page is
answered in place, and the screen waits while `owner-review.json` beside it holds no `final`;
`owner_review.py check --docs <docs> --screen <screen>` says whether the page exists and is current,
and `/ak:screen-status` shows the wait. Neither are the decisions a stage recorded as `default` in
`decisions/register.json`: the owner answers them on the screen's owner review, not here.

## Report

Print the count line and the high rows. Each row's *How to record* is the exact command or file
edit that closes it; offer to run the command once the person has given the answer. Never
record an answer, acknowledge an erratum, sign a test or accept a screen on a person's behalf.
