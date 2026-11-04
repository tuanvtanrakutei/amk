---
name: plan-screen
description: "Run Stages 1 and 2 only for one screen - the computed scope and the screen's contract - without touching code. Trigger when the user explicitly wants just the planning and documentation stages for a screen, not full implementation - modernize-screen already covers straight through implementation, so use this only when the user asks to plan a screen, or to stop after documents. Examples: \"/ak:plan-screen OrderEntry\", \"just plan out screen X, don't code it yet\", \"write the contract for screen Y\"."
---

# Plan One Screen

Run **Stages 1 and 2 only** for the screen named in the request. Produce the screen's contract
(`screens/{screen_key}/contract.md`) and its decisions; write no code. The contract says what is built and
holds no implementation status, so nothing in it goes stale once the code exists.

Do not restate the method here. `MASTER_WORKFLOW.md` is the
authority for what each stage does and what closes it; read the stage card
`${CLAUDE_PLUGIN_ROOT}/modernize/cards/plan.md` rather than the manual in full, every part of it (part
1's header names them), and open a manual section only when the card does not settle a question. The
card carries the plugin's contract template (`screen_contract.md`); read the project's `screens/README.md`
only for its overrides. When the
runtime has the `ak:planner` agent
(opus), dispatch it for Stages 1 and 2 and relay its handoff.

The pipeline manuals named here by bare filename (`MASTER_WORKFLOW.md`, `TRACEBACK_GATES.md`,
`LEGACY_EVIDENCE.md`, the coding and testing rule documents, `CONVENTIONS.md`) ship with this plugin in
`${CLAUDE_PLUGIN_ROOT}/modernize/docs/`. Read a manual from the project's docs directory only when the
project keeps its own copy there under the same name; otherwise read the plugin's. Their `{{...}}` keys
resolve from `PROJECT_CONFIG.md`.

## Before starting

0. If no screen was named in the request, stop before reading anything else and
   offer the registry rows that have no contract yet, by `priority`, as a
   numbered list, and wait for the choice — do not guess a screen from recent conversation
   context.
1. Read `PROJECT_CONFIG.md`. An unfilled `{{...}}` stops the run — ask, do not substitute a
   plausible default.
2. Resolve the screen in `Screens_Registry.md`. If absent, run Agent-Assisted Registration:
   detect the row from evidence and existing code, show it as plain text, and wait for `ok`,
   `edit field=value`, or `cancel`.
3. Grep `Known_Issues.md` for the screen and its module. Report open rows, especially
   `type: traceability` — a known gap changes what Stage 2 must cover.
4. Run `errata.py list --docs <docs> --state accepted` (in `${CLAUDE_PLUGIN_ROOT}/modernize/scripts/`)
   and warn on each row not yet applied: the extraction still states a fact a screen run proved wrong,
   and the plan reads the erratum before the document it corrects.
5. Resolve and announce `doc_mode` for this screen in one line before writing anything.

## Then

- Stage 1 is computed and writes nothing: run `modernize/scripts/screen_scope.py --ak <AK_RUN_DIR> --screen "<screen>"` and read the report. Closing gate: **G1 Evidence Coverage**, which the script computes.
- A twin of a verified screen starts from its twin's contract: `plan_from_twin.py --docs <docs> --twin <verified screen>
  --screen <screen> --map OLD=NEW ...` drafts it, and the planner checks every line the script reports as
  still the twin's, then removes the `ak:twin-draft` marker. G2 fails while the marker stays.
- Stage 2 per the contract template in the card, producing **both** contracts — backend and frontend.
  Closing gate: **G2 Rule Coverage** plus a populated gap matrix, with `screen_scope.py --plan <the contract>` reporting no finding.
- The legacy baseline (§2) cites extraction ids for what the extraction already holds and writes out only
  what is new. A legacy fact this stage measured that contradicts or extends the extraction is an erratum:
  `errata.py record` with its evidence, and the baseline cites the erratum id beside the fact.
  When the register holds no rule for the screen, the mapping rows carry ids minted as `BR-<PREFIX>-nn`: run
  `modernize/scripts/screen_rule_ids.py --registry Screens_Registry.md --screen "<screen>" --plan <the contract>`
  and apply what it proposes. Ask the user to declare the screen's `rule_prefix` in the registry if it is missing; never pick it yourself.

- The frontend contract starts from the to-be proposal, not from prose (A92). When the
  investigation's `output/registers/{APP}_ToBe.json` holds the screen, take its pattern,
  regions, columns and actions as the starting layout, apply the project's `UI_DESIGN_DOC` (its tokens,
  its colours with a meaning, its control-to-component map),
  and copy its mapping into the contract: every legacy control kept, changed or dropped, with the
  reason. A row the proposal marks `needs a decision` gets a default and becomes a decision of kind
  `default`, like a look question below. Where the contract departs from the proposal, say so and why. Point the
  reviewer at `{APP}_Wireframes.html`: its As-is runtime and To-be views draw the same screen, and the
  mapping under the to-be lists every difference.

- The contract's §4.7 Look lists the look questions (columns and order, widths, alignment, number and
  date formats, headings, the four data states, keyboard), each with a default and its source (the to-be
  proposal, the reference screen, `UI_DESIGN_DOC`). Nobody is asked now. Each look question, and each
  business question that has a safe default, is recorded as a decision and the row cites its id:
  `adr.py record --docs <docs> --id D-{screen_key}-<n> --kind default --screens {screen_key} --question ...
  --answer <the default> --if-wrong <what changes if it is wrong> --cost <the stages that rerun>`.
  Stage 3b builds to the defaults, and the owner answers them all in the owner review after Stage 5. On
  one measured screen the owner was asked five such questions mid-run and took every default; the cost
  of asking was waiting, not rework. A question with no safe default stops this screen and goes to the user.
  Every deliverable in §8 names its stage (3a, 3b, 4a, 4b).
- The scope report's cross-cutting line lists rules and risks the evidence cannot place. If one
  plainly belongs to this screen or another, say so to the user, who places it with
  `$ak decisions --place <id>=<F-id> --by <name>`; never place it for them.

Mark the backend contract frozen only if the user says 3a and 3b will run concurrently.

## Entering here is the risk this skill carries

This skill starts mid-pipeline by design, so nothing upstream has been verified for you.
If Stage 1's scope cannot be computed or its evidence is missing, stop at G1 and report what is absent rather than
writing a contract on top of a gap — a contract built over missing evidence is worse than none,
because it looks finished.

Report what you wrote, both gate verdicts, the decision and errata ids recorded, and any HIGH finding with its options. Do not
update `Screens_Registry.md` status to anything beyond what documents alone justify.

End with the next step and offer to run it: `/ak:code-screen <screen>` once G2 closed, or
the HIGH finding that has to be decided first.
