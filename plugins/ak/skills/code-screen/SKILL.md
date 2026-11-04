---
name: code-screen
description: "Implement one screen from its existing, already-frozen contract - backend then frontend (Stages 3a-3b). Refuses to start unless Stages 1-2 already produced the screen's contract with both contracts and a populated gap matrix. Trigger when the user explicitly wants just the coding stage for a screen that already has a contract, not the full pipeline - modernize-screen already runs planning first automatically. Examples: \"/ak:code-screen OrderEntry\", \"code screen X from its existing contract\", \"implement just the backend for screen Y\"."
---

# Code One Screen

Run **Stages 3a and 3b** for the screen named in the request, against the screen's contract
(`screens/{screen_key}/contract.md`), already frozen. `MASTER_WORKFLOW.md` is the authority on both stages; read the stage
cards `${CLAUDE_PLUGIN_ROOT}/modernize/cards/code-be.md` (3a) and `code-fe.md` (3b) rather than the
manuals in full, every part of each (part 1's header names them), and open a manual section only when
a card does not settle a question. Coders write no document of their own, so the coding cards carry
no artifact template; read the project's `screens/README.md` only for its overrides. When the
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
   offer the registry rows whose contract exists and whose track status is still
   `not_started`, by `priority`, as a numbered list, and wait for the choice — do not guess a
   screen from recent conversation context.
1. The screen's contract must exist (`screen_paths.py --docs <docs> --screen <screen> --key <screen_key> --kind contract`
   prints where) and contain **both** contracts — backend and
   frontend. If it is missing, or has only one contract, stop and offer to run `plan-screen`
   for this screen now: on `ok`, run it, and continue here once it closes G2. Do not infer a
   contract from the legacy evidence here; that is Stage 2's job and skipping it is how a
   screen ends up implemented against nobody's agreement.
2. Its gap matrix must be populated. An empty gap matrix means Stage 2 never closed G2.
3. Read `PROJECT_CONFIG.md`, then the card for each track you run, and for
   Stage 3b `FE_PATTERN_DOCS` and `UI_DESIGN_DOC`.
   Before Stage 3b, every row of the contract's §4.7 Look must have a default and cite its decision
   (kind `default` in `decisions/register.json`). 3b builds to the defaults; nobody is asked now. The
   owner answers them in the owner review after Stage 5, and a change comes back as one batch.
4. Resolve and announce `be_mode` and `fe_mode` before editing anything.

## Then

- **Stage 3a** under `{{BACKEND_ROOT}}`, following the backend rules and conventions
  documents. Closing gate: `{{LINT_CMD}}` passes.
- **Stage 3b** under `{{FRONTEND_ROOT}}`, following the frontend rules. Closing gate: `{{FE_LINT_CMD}}` passes, then **G3
  Implementation Coverage**.

Neither track writes a record: the files changed and the lint result are facts git and the result
files hold. Close each track, once its registry status is written, with the generated coding facts:

```bash
python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_record.py" --docs {{DOCS_DIR}} --screen "<screen>" \
  --base <the commit this screen's work started from> --ak "$AK_RUN_DIR" --only coding --write
```

It writes the status, files and decisions into the evidence folder (`evidence/coding.json`). Never
restate one of those facts in prose: a retyped status is not retyped when it changes.

Run 3a and 3b concurrently **only** if the contract marks the backend contract frozen.
Otherwise 3b waits: the frontend needs the contract to be real, not provisional.

A backend-only or frontend-only request restricts to one track. Say which you ran.

## Lint discipline

Run the lint command in **check mode over the files you changed**. Never a formatter, never
a `--fix` flag, and never over a whole change list — in this project a formatter run across
an entire diff reformatted seven files belonging to other people's work in progress and that
reached a shared branch.

Report the files you touched, both gate verdicts, and anything you could not implement with
the reason. A deviation from the frozen contract is a decision, not an edit to the contract:
`adr.py record --docs <docs> --id D-{screen_key}-<n> --kind deviation --screens {screen_key} --question ... --answer ...`
(in `${CLAUDE_PLUGIN_ROOT}/modernize/scripts/`), and the reviewer judges it against the contract. While
3a and 3b run at the same time, each coder returns that command and the parent runs it: the register is
one JSON file. A deferred item is a `Known_Issues.md` row, and a legacy fact the code proved that
contradicts or extends the extraction is an erratum (`errata.py record`, with its evidence).

End with the next step and offer to run it: `/ak:test-screen <screen>` once both lint gates
and G3 passed.
