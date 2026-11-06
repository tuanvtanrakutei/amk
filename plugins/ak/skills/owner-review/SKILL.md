---
name: owner-review
description: "Prepare the owner's decisions between the investigation and the modernization, and whenever decisions pile up: refresh the decision queue, write an Architecture Decision Record (ADR) for every decision that shapes more than one screen, and put everything waiting on a person on one page of decision cards the owner can answer without opening another file. It decides nothing. This is the decisions between the investigation and the first screen, not the page one finished screen is accepted on (that is `owner_review.py`, run by `modernize-screen`). Trigger when the investigation's phases are done, before the first screen is planned, when the user asks what needs their decision, or asks for an ADR. Examples: \"/ak:owner-review\", \"what do I need to decide\", \"prepare the decisions for the owner\", \"write an ADR for the import strategy\"."
---

# Owner Review

The owner does not read the phase documents or the extracted files, and should not have to.
What the owner does is decide. This skill turns what the investigation and the pipeline left
undecided into one page of decisions, each with its options, the recommendation or the default
the pipeline proceeds on, what changes if it is wrong, and the evidence ids. The owner answers
there; an agent records the answer, quoting the owner.

It runs between the investigation (phases 1-5 done) and the first screen, and again whenever
the review queue holds high items. Drafting an ADR is judgement about consequences across
screens: run it on the strongest model.

**Before a run, once per kind of screen.** No owner question is asked while a screen is built: a
stage applies a stated default, records it in `decisions/register.json`, and goes on. That is safe
only where a wrong default is cheap. A decision whose wrong default would rerun Stages 3a to 5, such
as the write and validation rules of the first entry screen, is taken here, before the first screen
of its kind is planned: as an ADR, or as a register entry recorded `proposed`
(`adr.py record --docs <docs> --id ... --kind design --screens <keys or all> --question ... --answer <the recommendation> --state proposed`).
Bring the register's `proposed` entries to the owner with the ADRs.

**Not this skill: the owner review of one screen.** After Stage 5 the parent (`modernize-screen`)
writes the screen's owner review with `owner_review.py write`, a page the owner answers in place,
and reads the answers back with `owner_review.py read --by <owner>`, which records each default
answered (`adr.py answer`) and each erratum agreed or not. Do not ask a screen's defaults here one
by one. What this skill does list is the errata rows still `proposed` (`errata.py list --docs <docs>
--state proposed`): corrections a screen run made to the extraction, waiting for a person to agree.

## Steps

1. **Refresh the decision queue** from the registers: `$ak decisions --app-root <workspace>`
   (or the workspace `AK_RUN_DIR` names). Without a workspace, skip this; the queue the repo
   holds is what there is.
2. **Find the architecture decisions.** A decision belongs in an ADR when its answer shapes more
   than one screen or the system around them: the target schema or a key type, an import or
   export strategy, an integration with another system, data migration, security or permission
   model, where a cross-cutting rule lives, or keeping versus fixing a legacy behaviour everywhere.
   A question about one screen's field stays a queue item. Read the open items of the queue
   (`*_DecisionQueue.json`), the risks still waiting for a disposition, `ARCHITECTURE.md`, and
   the to-be's `needs a decision` rows. List the candidates with one line each and the ids they
   rest on before writing any ADR.
3. **Write each ADR as `proposed`.** From a queue item:
   `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/adr.py" new --docs <docs> --from-item <ID> --ak <AK_RUN_DIR>`;
   otherwise `adr.py new --docs <docs> --title "<title>" --screens ... --evidence ...`. Fill
   Context, Options (two or three real ones, each with its consequence) and Recommendation (one
   option, why, what changes if it is wrong) from the evidence ids, citing them. Never fill
   Decision, Decided by or Date. When the `engineering:architecture` skill is installed, use it to
   draft and challenge the options; the ADR file and its fields stay as the template has them.
4. **Index and check:** `adr.py index --docs <docs>` and `adr.py check --docs <docs>`.
5. **Write the page:** `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/review_queue.py" --repo .`.
   `docs/Review_Queue.md` now opens with the count line and the table, then one decision card per
   high item (proposed ADRs among them).
6. **Present it.** Give the owner the count line and the cards, highest risk first, as numbered
   questions they can answer in one message. When the owner prefers a page, offer it as one; the
   cards are already on `docs/Review_Queue.md`.
   When the owner wants a status note rather than the questions (a weekly digest for others),
   `product-management:stakeholder-update` can write it from the count line and the cards, if installed;
   a workflow an ADR changes reads better as a diagram (`archify`, or `diagrams:diagram`) than as prose.
7. **Record only what the owner said.** An ADR: `adr.py decide --docs <docs> --adr ADR-NNN --status accepted --by <name> --note "<the owner's words>"`.
   A queue item: the command its card's *How to record* names (`$ak decisions --decide ...`,
   `--assume ... --if-wrong ... --by ...`). A register entry: `adr.py answer --docs <docs> --id <id> --by <name> --accept`,
   or `--change "<the owner's answer>"`. Then rerun steps 4 and 5 so the page shows what is left.

## Rules

- Never decide, never pick an option for the owner, never write a Decision, Decided by or Date
  they did not give. A default the pipeline proceeds on is not a decision; it stays visible on
  the card until someone decides.
- An ADR cites evidence ids, and an option without a consequence is not an option.
- A decision is recorded once, where its card says. Do not copy it into a phase document, a
  screen's contract or `Known_Issues.md`; those cite the ADR, the register entry or the queue item by id.
- Report what is left: the count line after recording, and the high items still open.
