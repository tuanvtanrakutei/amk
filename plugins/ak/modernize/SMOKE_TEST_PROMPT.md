# Smoke Test Prompt — Five-Phase Investigation → Modernize Bootstrap

Paste this whole file as your first message in a fresh session. It is self-contained —
no prior conversation context needed.

## Goal

`plugins/ak/modernize/BACKLOG.md` entry D2 (and the G-series follow-ups after it) have never
been exercised against a **real** five-phase run — only against hand-built fixtures in a
scratchpad. This is the one remaining gap. Close it: run the five-phase investigation for
real on a tiny synthetic app, then bootstrap a modernize project from its real output, and
report exactly what broke, if anything.

Repo root: `<repository root>`. Do all work inside a scratch directory
outside this repo — your session's own scratchpad/temp directory, or any throwaway folder
outside the repo tree — so nothing gets committed by accident. Only commit fixes to files
under `<repository root>` itself if you find and fix a real bug — not
the smoke-test scratch data.

Keep it light: the existing fixture below has exactly two tiny source files. Do not invent
a larger one. Do not run this at production rigor (exhaustive VBA cross-checking, full
multi-agent parallelism) — the point is to prove the two pipelines connect correctly, not
to produce a publishable Phase document.

## Step 1 — Use the existing light fixture, don't create new sample data

`plugins/ak/examples/minimal-app/` already exists for exactly this purpose:

- `manifest.yaml` — `app.id: "DEMO"`, multi-agent enabled, 8 human checkpoints declared.
- `sources/vba/DemoOrderForm.bas` — one tiny synthetic form.
- `sources/sql/demo_orders.sql` — one tiny synthetic table.

Copy this directory into your scratch workspace as `DEMO/`. Edit **your copy** of
`manifest.yaml` only, not the one in the repo:

- Set `multi_agent.human_checkpoints: []` and `multi_agent.max_parallel: 1` — a real smoke
  run should not stop and wait for input at 8 points.
- Run `$ak derive` once after acquisition, before the first phase; do not fake around it.
  It is deterministic and needs no runtime, so a failure there is a real finding about the
  bundle, not a blocker to route around.

## Step 2 — Run the deterministic setup steps for real

These are real CLI commands (`plugins/ak/scripts/ak.py`), not `$ak ...` chat-trigger
phrases. The CLI has its own flag-based contract — run the exact commands below, not the
shorter `$ak` examples from the command guide:

The copied fixture is already an initialized workspace: it contains both `manifest.yaml`
and `.investigationignore`. **Do not run `ak.py init` against it** — even
`--adopt-existing` correctly refuses to overwrite kit-owned files and reports "use preflight
instead." Start with `preflight`:

```bash
python <repository root>/plugins/ak/scripts/ak.py preflight \
  --app-root <scratch>/DEMO \
  --runtime generic

python <repository root>/plugins/ak/scripts/ak.py acquire plan \
  --manifest <scratch>/DEMO/manifest.yaml

python <repository root>/plugins/ak/scripts/ak.py acquire run \
  --manifest <scratch>/DEMO/manifest.yaml \
  --output-root <scratch>/DEMO/acquired

python <repository root>/plugins/ak/scripts/ak.py bundle validate \
  --bundle-dir <bundle-dir-from-acquire>
```

`preflight` is the direct CLI capability check; `$ak assess DEMO` is the broader agent-level
readiness request and is not a CLI subcommand. Before running, consult
`python .../ak.py <subcommand> --help` and stop if the installed CLI's contract differs — do
not guess flags. If the fixture ever stops shipping `manifest.yaml`, only then initialize it
with the full flag-based `ak.py init` contract shown by `ak.py init --help`; do not add a
second initialization path here while the fixture remains pre-initialized.

The V2.2 fixture must route `DEMO_VBA_FORM` to `imported_sources` and
`DEMO_SQL_SCHEMA`/`DEMO_SQL_CATALOG` to `sql_server`. Acquisition and bundle validation must
pass, but `phase-readiness.json` is expected to remain honest: Phases 1, 2, 3, 4, and 6 are
`BLOCKED`; Phase 5 is `LIMITED`. If any blocked phase becomes `READY`, investigate which new
capability caused it — do not accept a greener result without matching evidence.

**Stop here for the current fixture.** It proves the acquisition seam, not the five-phase
publication seam. Current deterministic scripts do not execute agent analysis or validate the
canonical Phase documents, so they cannot produce a valid `AK_RUN_DIR` from this fixture by
themselves. Record the readiness statuses, skip Steps 3–4, and continue to Step 5. Never add
capability declarations or `PUBLISHED` states solely to force the smoke forward.

## Step 3 — Run the five phases for real, yourself, as the `investigate` skill

`ak.py` has no `run`/`phase` subcommand on purpose — analyzing legacy VBA/SQL and writing
Phase documents is agent work, not a deterministic script. Read `plugins/ak/skills/investigate/SKILL.md`
and `plugins/ak/specifications/senior-system-analyst-instruction.md`, then produce, for real,
for app `DEMO`:

- Phase 1–5 documents, named per `plugins/ak/specifications/output-contract.yaml`:
  `DEMO_Phase1_DataUnderstanding_EN.md` … `DEMO_Phase5_DocumentIntegration_EN.md`. **Phase 2 §1
  "Screen, Form, and Report Inventory" must have at least one real row** derived from
  `DemoOrderForm.bas` — this is the one table `scan_phase2_inventory.py` actually parses.
- `DEMO_Evidence.json`, `DEMO_TraceabilityMatrix.csv`, `DEMO_QuestionList.md`, `DEMO_QA_Report.md`.
- `run-state.json` with `phase_gates.phase2`, `.phase4`, `.phase5` all reaching `"PUBLISHED"`.

It is fine for this to be a thin, honest pass over two tiny files — do not pad it. It is
not fine to fabricate the phase_gates state without actually producing the content those
gates certify.

Note the exact directory this output lands in — that is your `AK_RUN_DIR` for Step 4.

## Step 4 — Bootstrap a modernize project from that real output

In a **separate** scratch directory (e.g. `<scratch>/modernize-target/`), invoke the
`bootstrap-project` skill (`plugins/ak/skills/bootstrap-project/SKILL.md`) with:

- `DOCS_DIR` = e.g. `<scratch>/modernize-target/docs`
- `AK_RUN_DIR` = the directory from Step 3
- `PROJECT_NAME` = `Synthetic Order Demo`, `SUBSYSTEM_CODE` = `DEMO`, `LEGACY_VARIANT` = `split-mdb` or whatever matches the fixture's actual shape (check `manifest.yaml` / the source files — do not guess this either)

Verify concretely, don't just trust the skill's own "done" claim:

1. **File discovery** — `scan_phase2_inventory.py` must find `DEMO_Phase2_ScreenAnalysis_EN.md`
   by substring match, not fail with "no phase2*.md document found."
2. **Registry seeding** — `Screens_Registry.md` gets a real row for the screen found in
   Phase 2. Check `screen_key` derivation (PascalCase-split if the object name is ASCII;
   `screen_<row ID>` fallback if not), `module`/`module_prefix` (`UNASSIGNED` if
   `PROJECT_CONFIG.md`'s Modules table is still empty at seed time — expected on a fresh
   bootstrap, not a bug), `url_segment`/`fe_route` derived from `screen_key`.
3. **The one accept gate** — confirm the skill actually stops and shows the proposed table
   before writing, rather than writing silently.
4. **`CLAUDE.md`/`AGENTS.md` wiring** — run this part twice to exercise both paths:
   - First run, no existing `CLAUDE.md`: confirm it gets **created** containing only the
     `<!-- modernize-plugin:start/end -->` block.
   - Add unrelated hand-written content to that `CLAUDE.md`, then re-run bootstrap (or
     just re-invoke this step): confirm the unrelated content is untouched and only the
     text between the markers changes — not appended a second time, not duplicated.
5. Run the `validate-docs` skill against `<scratch>/modernize-target/docs`. It will
   report real findings (this is a fresh, mostly-unfilled project) — read them, confirm
   they are the *expected* kind (unfilled `PROJECT_CONFIG.md` placeholders, not a crash or
   a nonsensical finding), not that the count is zero.

## Step 5 — Report and, only if something is actually broken, fix it

Write a plain summary: what ran, what the real Phase 2 inventory row looked like, what
`Screens_Registry.md` ended up containing, which of the 5 checks above passed as-is.

If you find a real bug in `plugins/ak/modernize/scripts/scan_phase2_inventory.py`, the
`bootstrap-project` SKILL.md, or elsewhere under `<repository root>`:
fix it there (not in the scratch copy), then before committing:

```bash
python plugins/ak/scripts/validate_structure.py --package plugins/ak --repository-root .
python -m pytest -q
```

Both must pass. Commit with a message in this repo's established style (`type(scope):
summary`, body explaining what broke and why, `Co-Authored-By: Claude Sonnet 5
<noreply@anthropic.com>`), push to `main`, and update `plugins/ak/modernize/BACKLOG.md`'s
D2 entry to mark the smoke test done — name the specific bug found and fixed, or state
plainly that all 5 checks passed clean on the first real run.

If nothing is broken: do not force a fix to justify the exercise. Update BACKLOG.md saying
so, and stop there — no commit needed for a clean run with no code changes.

## Do not

- Do not invent bigger sample data than the existing `examples/minimal-app` fixture.
- Do not fake `phase_gates` to `PUBLISHED` without actually producing the phase content.
- Do not commit anything from the scratch directories.
- Do not skip re-running the two verification commands in Step 5 before pushing, even for
  a one-line fix.
