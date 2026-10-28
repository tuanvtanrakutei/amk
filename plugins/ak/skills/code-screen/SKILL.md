---
name: code-screen
description: "Implement one screen from its existing, already-frozen screen plan - backend then frontend (Stages 3a-3b). Refuses to start unless Stages 1-2 already produced a two-contract screen plan with a populated gap matrix. Trigger when the user explicitly wants just the coding stage for a screen that already has a plan, not the full pipeline - modernize-screen already runs planning first automatically. Examples: \"/ak:code-screen OrderEntry\", \"code screen X from its existing plan\", \"implement just the backend for screen Y\"."
---

# Code One Screen

Run **Stages 3a and 3b** for the screen named in the request, against the contract its
screen plan already froze. `MASTER_WORKFLOW.md` is the authority on both stages; read the stage
cards `${CLAUDE_PLUGIN_ROOT}/modernize/cards/code-be.md` (3a) and `code-fe.md` (3b) rather than the
manuals in full, every part of each (part 1's header names them), and open a manual section only when
a card does not settle a question. A card carries its stage's README template; read the project's
`Coding_Records/README.md` only for its overrides and its index (a thin file), or where a full copy
differs from the card. When the
runtime has them, dispatch `ak:backend-coder` for 3a and `ak:frontend-coder` for 3b (both sonnet).

The pipeline manuals named here by bare filename (`MASTER_WORKFLOW.md`, `TRACEBACK_GATES.md`,
`LEGACY_EVIDENCE.md`, the coding and testing rule documents, `CONVENTIONS.md`) ship with this plugin in
`${CLAUDE_PLUGIN_ROOT}/modernize/docs/`. Read a manual from the project's docs directory only when the
project keeps its own copy there under the same name; otherwise read the plugin's. Their `{{...}}` keys
resolve from `PROJECT_CONFIG.md`.

## Refuse to start unless the upstream artifact exists

This is the whole point of the check. Entering at coding means Stages 1 and 2 were not run
for you.

0. If no screen was named in the request, stop before checking anything else and
   offer the registry rows whose screen plan exists and whose track status is still
   `not_started`, by `priority`, as a numbered list, and wait for the choice — do not guess a
   screen from recent conversation context.
1. `Screen_plans/{screen}.md` must exist and contain **both** contracts — backend and
   frontend. If it is missing, or has only one contract, stop and offer to run `plan-screen`
   for this screen now: on `ok`, run it, and continue here once it closes G2. Do not infer a
   contract from the legacy evidence here; that is Stage 2's job and skipping it is how a
   screen ends up implemented against nobody's agreement.
2. Its gap matrix must be populated. An empty gap matrix means Stage 2 never closed G2.
3. Read `PROJECT_CONFIG.md`, then the card for each track you run, and for
   Stage 3b `FE_PATTERN_DOCS` and `UI_DESIGN_DOC`.
   Before Stage 3b, the plan's §4.7 Look must have its questions decided. Any row whose `decided by`
   is still `pending`: ask the user them once, numbered, with the to-be wireframe and the reference
   screen's screenshot, record the answers there, then code to them.
4. Resolve and announce `be_mode` and `fe_mode` before editing anything.

## Then

- **Stage 3a** under `{{BACKEND_ROOT}}`, following the backend rules and conventions
  documents. Write `Coding_Records/{screen}.md` §Backend. Closing gate: `{{LINT_CMD}}`
  passes.
- **Stage 3b** under `{{FRONTEND_ROOT}}`, following the frontend rules. Write
  `Coding_Records/{screen}.md` §Frontend. Closing gate: `{{FE_LINT_CMD}}` passes, then **G3
  Implementation Coverage**.

Close each track, once its registry status is written, with the record's generated blocks:

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_record.py" --docs {{DOCS_DIR}} --screen "<screen>" \
  --base <the commit this screen's work started from> --ak "$AK_RUN_DIR" --only coding --write
```

It writes the status, files and decisions blocks of §1 (`Coding_Records/README.md`). Never restate
one of those facts in prose: a retyped status is not retyped when it changes.

Run 3a and 3b concurrently **only** if the screen plan marks the backend contract frozen.
Otherwise 3b waits: the frontend needs the contract to be real, not provisional.

A backend-only or frontend-only request restricts to one track. Say which you ran.

## Lint discipline

Run the lint command in **check mode over the files you changed**. Never a formatter, never
a `--fix` flag, and never over a whole change list — in this project a formatter run across
an entire diff reformatted seven files belonging to other people's work in progress and that
reached a shared branch.

Report the files you touched, both gate verdicts, and anything you could not implement with
the reason. A deviation from the frozen contract is a Stage 5 blocker — record it, do not
quietly adjust the contract to match the code.

End with the next step and offer to run it: `/ak:test-screen <screen>` once both lint gates
and G3 passed.
