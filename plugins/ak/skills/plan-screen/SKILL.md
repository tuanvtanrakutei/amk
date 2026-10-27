---
name: plan-screen
description: "Run Stages 1 and 2 only for one screen - the computed scope and the screen plan - without touching code. Trigger when the user explicitly wants just the planning and documentation stages for a screen, not full implementation - modernize-screen already covers straight through implementation, so use this only when the user asks to plan a screen, or to stop after documents. Examples: \"/ak:plan-screen OrderEntry\", \"just plan out screen X, don't code it yet\", \"write the screen plan for Y\"."
---

# Plan One Screen

Run **Stages 1 and 2 only** for the screen named in the request. Produce documents; write
no code.

Do not restate the method here. `MASTER_WORKFLOW.md` is the
authority for what each stage does and what closes it; read the stage card
`${CLAUDE_PLUGIN_ROOT}/modernize/cards/plan.md` rather than the manual in full, and open a manual
section only when the card does not settle a question. When the runtime has the `ak:planner` agent
(opus), dispatch it for Stages 1 and 2 and relay its handoff.

The pipeline manuals named here by bare filename (`MASTER_WORKFLOW.md`, `TRACEBACK_GATES.md`,
`LEGACY_EVIDENCE.md`, the coding and testing rule documents, `CONVENTIONS.md`) ship with this plugin in
`${CLAUDE_PLUGIN_ROOT}/modernize/docs/`. Read a manual from the project's docs directory only when the
project keeps its own copy there under the same name; otherwise read the plugin's. Their `{{...}}` keys
resolve from `PROJECT_CONFIG.md`.

## Before starting

0. If no screen was named in the request, stop before reading anything else and
   offer the registry rows that have no `Screen_plans/{screen}.md` yet, by `priority`, as a
   numbered list, and wait for the choice — do not guess a screen from recent conversation
   context.
1. Read `PROJECT_CONFIG.md`. An unfilled `{{...}}` stops the run — ask, do not substitute a
   plausible default.
2. Resolve the screen in `Screens_Registry.md`. If absent, run Agent-Assisted Registration:
   detect the row from evidence and existing code, show it as plain text, and wait for `ok`,
   `edit field=value`, or `cancel`.
3. Grep `Known_Issues.md` for the screen and its module. Report open rows, especially
   `type: traceability` — a known gap changes what Stage 2 must cover.
4. Resolve and announce `doc_mode` for this screen in one line before writing anything.

## Then

- Stage 1 is computed and writes nothing: run `modernize/scripts/screen_scope.py --ak <AK_RUN_DIR> --screen "<screen>"` and read the report. Closing gate: **G1 Evidence Coverage**, which the script computes.
- Stage 2 per `Screen_plans/README.md`, producing **both** contracts — backend and frontend.
  Closing gate: **G2 Rule Coverage** plus a populated gap matrix, with `screen_scope.py --plan Screen_plans/<screen>.md` reporting no finding.
  When the register holds no rule for the screen, the mapping rows carry ids minted as `BR-<PREFIX>-nn`: run
  `modernize/scripts/screen_rule_ids.py --registry Screens_Registry.md --screen "<screen>" --plan Screen_plans/<screen>.md`
  and apply what it proposes. Ask the user to declare the screen's `rule_prefix` in the registry if it is missing; never pick it yourself.

- The frontend contract starts from the to-be proposal, not from prose (A92). When the
  investigation's `output/registers/{APP}_ToBe.json` holds the screen, take its pattern,
  regions, columns and actions as the starting layout, apply the project's `UI_DESIGN_DOC` (its tokens,
  its colours with a meaning, its control-to-component map),
  and copy its mapping into the plan: every legacy control kept, changed or dropped, with the
  reason. A row the proposal marks `needs a decision` is a question for the decider, not a
  choice to make here. Where the plan departs from the proposal, say so and why. Point the
  reviewer at `{APP}_Wireframes.html`: its As-is runtime and To-be views draw the same screen, and the
  mapping under the to-be lists every difference.

Mark the backend contract frozen only if the user says 3a and 3b will run concurrently.

## Entering here is the risk this skill carries

This skill starts mid-pipeline by design, so nothing upstream has been verified for you.
If Stage 1's scope cannot be computed or its evidence is missing, stop at G1 and report what is absent rather than
writing a plan on top of a gap — a screen plan built over missing evidence is worse than no
plan, because it looks finished.

Report what you wrote, both gate verdicts, and any HIGH finding with its options. Do not
update `Screens_Registry.md` status to anything beyond what documents alone justify.

End with the next step and offer to run it: `/ak:code-screen <screen>` once G2 closed, or
the HIGH finding that has to be decided first.
