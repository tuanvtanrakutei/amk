<!-- card: orch -->
# Owner Review

> **Template.** The steps of a screen's owner review, `{{DOCS_DIR}}/screens/{screen_key}/owner-review.md`, with the owner's answer in `owner-review.json` beside it. The parent runs them; no stage agent does. It is read from the plugin; a project does not copy it.

The owner decides once per screen, after Stage 5, from one page. On a measured run the owner was asked six question sets while one screen was built, and answered the UI sign-off `accepted` without opening the sheet: a question asked in the middle of other work gets a fast answer, not a considered one. On a later screen the owner took the default of every question that had one. So every question met during the run became a default that a stage applied and recorded, and the owner answers them all here, starting from what the screen is for.

The owner review replaces Stage 6 (final acceptance), the UI sign-off and every mid-run ask (the look questions after G2, the parity differences after 4a). It is not a second technical review: Stage 5 already judged the code. It is not merge: an accepted screen is ready to merge, and who merges stays with the team.

## Required Structure

`owner_review.py write` generates the page; nobody writes it by hand. It shows what other sources hold and restates none of them:

| § | Section | Source |
|---|---|---|
| 0 | What the screen does | The Phase 4 workflow sections that name the screen's inventory id. When none does, the page says so, and the owner says what the screen is for |
| 1 | The recommendation, in one line | Computed by `screen_record.py` |
| 2 | The decisions of this screen, each with its default, if wrong, and cost to change | `decisions/register.json` |
| 3 | The look: each state's picture beside the legacy screen | The latest round of `evidence/ui-states.json`, and `assets/` |
| 4 | The differences from the legacy | The register's entries of kind `difference` |
| 5 | The facts: review, tests, G4, UI round | `screen_record.py` |
| 6 | What the screen corrected in the extraction | The screen's rows of `errata.json` |
| 7 | The owner's answers | An `ak:answers` block: one line per waiting decision (`accept`, or `change: <what instead>`), one per proposed erratum (`accept` or `reject`), and `FINAL`: `accept`, or `change: <the list>` |

`owner-review.json` holds only what is the owner's: the sha256 of the page as written, the final answer, who and when, and the ids answered.

## Steps

```text
Run the owner review for this screen, after Stage 5 returned `approved` or `approved with follow-ups`
and update gate 3 is written:

1. Write the page:
   owner_review.py write --docs {{DOCS_DIR}} --screen "{screen}" --ak {{AK_RUN_DIR}} [--legacy [<state>=]<legacy PNG> ...]
   `--legacy` copies the as-is screenshots into the screen's assets folder, because the extraction's
   input folder is outside the repository on most projects. `<state>=<PNG>` also pairs the picture with that
   state of the new screen, and section 3 then shows the two side by side; the pairing is kept in the assets folder.
2. Give the owner the page's path, and wait. Ask nothing else: every question is on the page.
3. When the owner has answered in section 7, read the answers back:
   owner_review.py read --docs {{DOCS_DIR}} --screen "{screen}" --by "<owner>"
   It records each decision's answer in the register (`adr.py answer`), each erratum's in errata.json,
   and FINAL in owner-review.json. It refuses a page that changed after it was written (the owner may
   have answered another page: write it again and ask again), and exits 1 while FINAL is blank.
4. Apply the accepted errata: errata.py apply --docs {{DOCS_DIR}} --ak {{AK_RUN_DIR}}
   A row with no patch stays `accepted` and is reported: a person changes that text.
5. Route by FINAL (Routing below).
```

`owner_review.py check --docs {{DOCS_DIR}} --screen "{screen}"` exits 1 when the page is missing, or when writing it again would change it: run it before step 2 when the screen's sources may have moved since the page was written.

## Routing

| FINAL | Next step |
|---|---|
| `accept` | Ready to merge. Every decision answered `accept` is `accepted`; follow-ups stay as issue rows |
| `change: <list>` about the look | One batch to 3b, then 4b (a new round in `evidence/ui-states.json`), then one Stage 5 iteration scoped to the diff, then `owner_review.py write --force` and the owner answers the new page. `write` refuses a page whose final answer was read back, which is why `--force` is needed |
| `change: <list>` about behavior | Back to the stage the change touches: 3a for a rule, Stage 2 when the contract changes. Then the affected downstream stages, a diff-only review, and the page again |
| A decision answered `change:` | The register holds the owner's answer; the stage it touches implements it, in the same batch as the FINAL changes. A parity difference answered `change:` keeps its `proposedDifference`; one answered `ok` gets its `approvedDifference` from `read` |

A recommendation of `fix required` or `test rerun required` on the page is routed back before the owner is asked: the owner decides on a screen that is technically ready, not on one that is not.

## Registry Interaction

The owner review does **not** write a track status in `Screens_Registry.md`. `verified` is granted at Stage 5, because it records technical verification; acceptance is a business decision that does not change how a later run behaves. It lives in `owner-review.json`.

## Writing Rules

1. Never answer for the owner, and never type in the answer block. A blank answer recorded honestly is useful; an assumed one is a fabrication that later reads as approval.
2. Never edit the page outside the answer block. Rerun `write`; a fact retyped by hand is the one that goes stale, and `read` refuses a page that differs from what was written.
3. Look changes go back as one batch, never one at a time: each round costs a 3b and 4b pass.
4. Decisions to take once per kind of screen, before a run (the write and validation rules of the first entry screen, say), go through the `owner-review` skill, not this page: a wrong default there would rerun 3a to 5 on every screen of that kind.

<!-- /card -->
