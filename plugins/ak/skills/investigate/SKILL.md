---
name: investigate
description: "Analyze Microsoft Access VBA applications and MDB/ACCDB/ADP projects connected to SQL Server through a mandatory five-phase, evidence-backed legacy-system investigation with Access extraction, deterministic module planning, and provider-neutral multi-agent orchestration. Use when an agent must package, initialize, analyze, review, or continue investigation of an Access-family satellite app and produce Phase documents, E2E traces, boundary maps, question lists, errata, or QA. Also use for an owner without Access who received an export zip, and for the Windows colleague who packages that export. Examples: \"$ak help\", \"/ak:investigate next A99\", \"$ak init A99 --source A99-export.zip\", \"$ak assess A99\", \"$ak run A99\", \"$ak next A99\", \"continue A99\", \"initialize a workspace for A99\", \"package the export of A99 as a zip\"."
---

# Access Modernization Kit V2.43.0

Use one shared investigation method while keeping every app's sources, graph, decisions, sessions, and outputs isolated.

Treat `scripts/`, `references/`, `specifications/`, `schemas/`, `templates/`, and `orchestration/` below as paths under this plugin's package root, two levels above this `SKILL.md` file.

## Interpret the user command guide

Treat these short forms as explicit user requests. They are agent commands, not shell commands: run the underlying `scripts/ak.py` steps yourself and report the result, and never answer with a shell line for the user to run.

One request, three spellings: `/ak:investigate <word> ...` (Claude Code; the arguments after the skill name are the command), `$ak <word> ...` (Codex), and plain language ("continue A99"). Read them the same way.

**Fill in what the user left out; do not ask for it.** `init`: the workspace root is the current directory (`<cwd>/<APP_ID>`; ask only when the current directory is inside the kit's own repository), and the English name is the app id unless the user gave one. `import-sources`: `--producer-id ExportAccessObjects.bas`, `--producer-version` from the `exporter_version=` line of the export's `export-manifest.txt` (the kit's version when the line is absent), `--logical-id-prefix` the app id, `--zip` named `<APP_ID>-export.zip` beside the folder; ask only for `--source-database`, the one value no file holds. Never ask the user to type a path you can find with a directory listing.

**Typical flow for one app, in order:** `init` → `assess` → `acquire` → `derive` →
`documents` → `phase`/`run` → `citations`/`conformance` → `status` → `render`. Each later step depends on the one before it — `acquire` needs a
workspace from `init`; `phase`/`run` need an approved bundle from `acquire`; `render` needs
the QA gate already passed. `help` and `install ...` are one-time housekeeping, not
part of this per-app sequence — most users only ever need them once, if at all.

**`assess`, `next`, `run` and `phase <n>` have no `ak.py` subcommand of their own.** They are agent verbs: the agent composes them from the commands that exist. `scripts/ak.py --help` lists the real ones.

| Agent verb | What the agent runs |
|---|---|
| `assess <APP_ID>` | `preflight --app-root <ROOT>`, then `acquire plan <ROOT>`, then `phase requirements --app-root <ROOT> --phase N` for each of 1-5. A V2.1 manifest stops at `acquire plan`: `manifest migrate --manifest <ROOT>/manifest.yaml --write` writes the V2.2 one. |
| `phase <n> <APP_ID>` | `phase requirements --app-root <ROOT> --phase <n>`, then the phase document and its checks (`register`, `conformance`, `citations`, `facts --check`). |
| `next` / `run <APP_ID>` | The first unclosed step of the typical flow above, and the following ones; see their rows in the table. |

| User input | Required action |
|---|---|
| `$ak init <APP_ID> [--source <PATH>]` | Scaffold or adopt an app workspace in `<cwd>/<APP_ID>`; the English name defaults to the app id (`--root` and `--name-en` override, the command prints the defaults it used) - do not ask the person for them. If `--source` is provided (folder or .zip), automatically copy/extract sources and auto-generate `manifest.yaml`; a zip or folder carrying `import-source-manifest.yaml` is unpacked into its own folder under `input/` and verified (an owner on macOS or Linux receives exactly this). For non-empty workspaces without `--source`, require `--adopt-existing`. When the result marks two packages `role: unknown` (a split application), ask the user once which holds the forms and code and which the authoritative data, then write `role:` (and `backend_kind:` on the backend) into `manifest.yaml` yourself; never send the user to edit it. |
| `$ak assess <APP_ID>` | Resolve or propose the project classification, inspect authorized artifacts/staging, report bundle and phase readiness, gaps, required approvals, and recommended optional evidence without analyzing a phase. Also reports the two required Python packages (`PyYAML`, `jsonschema`) and fails when either is missing — installing this plugin does not install them. |
| `$ak acquire <APP_ID>` | Automatically plan and run acquisition to create a canonical bundle for analysis. For imported sources (exported VBA/SQL or zip packages), no Access runtime is required. For managed Access MDB files, requires host Access/ACE runtime and explicit `access_snapshot_extract` authorization. |
| `$ak next <APP_ID>` | The default when the user only names the app ("continue A99", "what now for A99"). Run `$ak status <APP_ID>`, find the first step of the typical flow above that has not closed, and run it (that includes the host check, `acquire plan` and `acquire run`); repeat until a step needs a person — an authorization (`access_snapshot_extract`), a missing source the `phase requirements` report lists, a QA checkpoint, or the decision agenda `$ak decisions` prints. Stop there, and say in one line what was run and the one thing the person has to decide or supply. When the person hands over files, sort them into `input/` yourself and run the refresh ("When files are added" below). When Phase 4 is BLOCKED because sample files are missing and the person says they no longer exist, record the waiver with `phase requirements --waive trigger_effect_output_trace --reason "<their words>"`; never waive on your own. When Phase 5 has passed conformance, run "Hand the investigation over" below and end with the next skill, `/ak:owner-review`. When `assess` reports `PyYAML` or `jsonschema` missing, offer to run `pip install -r <package root>/requirements.txt` and continue on `ok`. |
| `$ak phase <1-5> <APP_ID>` | Report what evidence the phase still needs and how to supply it. For V2.2 require an approved bundle, derived facts, and non-blocked phase readiness; for V2.1 warn that migration is pending, then run only the named phase. |
| `$ak run <APP_ID>` | Run technically permitted phases in order, stopping on `BLOCKED`; this never authorizes live Access, ADP, SQL Server, backup restore, or network access. |
| `$ak derive --app-root <PATH>` | Derive the relationships the sealed bundle states literally. Run once, after `acquire`, before Phase 1. |
| `$ak documents --app-root <PATH>` | Normalize XLSX/DOCX/PPTX/PDF and legacy-encoded text into citable UTF-8 with provenance. Required before Phase 5, which is BLOCKED without DOCUMENT evidence. |
| `$ak citations --outputs <DIR>` | Fail when a published document cites an evidence id that does not exist. |
| `$ak conformance --outputs <DIR>` | Check a published phase document carries what the phase contract promises: named terms, diagrams, identifier vocabularies, resolvable citations. It also warns, without failing, where a phase drifts into the record layer (`audience_declared`, `must_not_list_size`, `citation_density`, `no_decision_history`, `evidence_links`) or disagrees with a decision the registers hold (`decisions_agree`). |
| `$ak clean --app-root <PATH>` | Report what a workspace no longer needs - disposable snapshots, superseded extraction sessions and export packages, kit directories written outside `.ak/` - and remove it with `--delete`. A candidate is offered only when nothing cites it; entries under `input/` also need `--include-input`. Reports by default. |
| `$ak import-sources --source <DIR> ...` | Write the producer manifest an already-exported source tree needs before it can be imported. Without it an operator holding a perfectly good export has no way in. `--zip <FILE>` also packs the folder and the manifest into one file for an owner on another machine. This is the Windows colleague's step; when the user asks how to produce the export itself, give the steps of `references/access-extraction-guide.md` with the absolute path of `tools/ExportAccessObjects.bas` and the exact line to type, the folder filled in (that part runs inside Access and cannot be done by an agent). |
| `$ak export-package --database <MDB> --app-id <ID>` | Windows only. One command from a database to `<ID>-export.zip`: asks the user for `--authorize access_snapshot_extract` (never implied by `run` or `next`), then snapshots, extracts, packs. Prints the Access tier that ran and what the zip lacks; if it lacks forms, say so. Not for macOS or Linux. |
| `$ak catalogues --app-root <PATH>` | Generate the exhaustive per-entity catalogues from the bundle - every table, column, index, form, report, query. What a narrative cannot carry (A14). |
| `$ak glossary --app-root <PATH>` | Propose an English name for every production name, for a person to accept. Nobody starts either register from a blank page. |
| `$ak bilingual --app-root <PATH>` | Print the English name beside every production name in the narratives. |
| `$ak meanings --app-root <PATH>` | List every table and column still needing a business meaning, blank, for a person to fill. An entry must name its source or it is ignored. |
| `$ak decisions --app-root <PATH>` | Build `{APP}_QuestionList.md`, `{APP}_DecisionQueue.json` and `{APP}_Decisions.md` from the registers (A75, A110). The decisions page is one row per decided item with the decision in force, its evidence id and what it replaced, superseded decisions in a footnote; a phase cites a decision by its item code and points there. The question list is one agenda per party in the order to ask it, blocking items before ones that proceed on a default, what is already with the customer, and what the bundle answered on its own. `--party NAME` prints one agenda to paste; `--link Q5=5` records that an item was posted as a Q&A; `--decide --by NAME` puts the decider's open dispositions to them (`ok` accepts every default, `3=preserve` overrides one) and records each answer as TARGET_INTENT evidence; `--record input/target-intent/<file>.md` turns a record a person wrote (a customer's change of scope) into the same evidence, one item per row of its `Item`/`Decision` table, who and when read from its `Decided by` and `Decided on` rows, closing the open register items its rows name, writing nothing to the file and refusing one already recorded (A148); `--assume Q5 --that TEXT --if-wrong TEXT --by NAME` gives an open question with no default an assumption to proceed on (a new `AS-`, allocated in the question's phase), so what it blocks stops blocking while the question stays open (A80); `--place RA-03=F-001 --by NAME` places a business rule or risk on the screens it belongs to, which the modernize scope then follows instead of shared evidence, and `RA-03=` removes it (A82) - the command prints the phase document edits that keep the gate agreeing. Risks a decided rule in `input/decisions/policy.yaml` covers are settled without being asked, and listed as settled. An open question that quotes a control the ScreenCatalogue's `Offers` column enumerates, or a table or column `meanings.yaml` explains, is flagged "Check before asking" (A58): it stays on the list, and withdrawing it is a person's decision. Run it after each phase gate. |
| `$ak errata --app-root <PATH>` | Render `{APP}_Errata.json` as `{APP}_Errata.md`, the page the README sends a reader to first: every published claim a later reading corrected, what is true, and which sections carried it (A81). Generated, never edited by hand; the phase gate's `errata_rendered` check fails a page that has fallen behind its register. Run it whenever an `E-` entry is written. |
| `$ak changes --app-root <PATH> [--accept]` | Write `{APP}_Changes.md`, the page a person reads instead of rereading the phase documents: one row per claim added, changed or removed in the EN phase documents since the last accepted state, with the item codes and evidence ids it rests on. The first run has nothing to compare; `--accept` records the current documents as the accepted state, and a person runs it after reading the page. Generated, never edited by hand. |
| `$ak design-view --app-root <PATH> --authorize access_snapshot_extract` | When no operator screenshot exists, capture every form and report in design view into `input/screenshots/design-view/`, from a temporary copy whose startup form is removed, so no event code runs (A90). It is SCREENSHOT evidence of layout, tabs and disabled controls, never of data or use: say so wherever it is cited. |
| `$ak runtime-view --app-root <PATH> --authorize access_snapshot_extract` | Open every form of a disposable copy as an operator would - in the view it opens in, links re-pointed at the supplied backends, start-up form removed - and capture it into `input/screenshots/runtime/` with any pop-up form drawn where it sits, reading each control's runtime properties into `.ak/extracted/runtime-view.json` (A93). The Access window is maximised; a form opened minimised is restored, one wider than its window is maximised (a pop-up widened), and one wider or longer than the screen is captured in parts (`form-NNN-2.png`, ranges in `capture-log.txt`); what no part shows, across or down, is logged `CUT` and fails the run. `--strip-form <NAME>` removes the code of one form whose opening code starts an import, asks for a file or reaches a drive, and still captures it; `--exclude-form <NAME>` leaves it unopened; read the forms' opening procedures before running with `--code keep`. `--set-variable NAME=VALUE` gives a public variable a value before each form opens, for a form that reads what sign-in sets (also on `report-output`); record in the phase document that the value was set, not observed. A form held by a dialog fails alone, with the dialog's words, after about ten seconds. Where the host cannot load the application's VBA (read from the copy, not the bundle), the forms' code-behind is removed on the copy - by SaveAsText / LoadFromText, else in design view - and the result names the route, any form it could not strip and why, and the opening procedures that went with it: a capture of such a form shows its definition and data, not what that code changes. SCREENSHOT evidence of what an operator sees; `$ak wireframes --check-runtime` then reports how far the runtime mockup agrees with it, property by property, and fails on any disagreement. |
| `$ak report-output --app-root <PATH> --report <NAME> --authorize access_snapshot_extract [--cases <file.json>]` | Print one report of a disposable copy as its preview button would, and read the rows its RecordSource returned (A115). Each case runs on its own copy after the named tables' rows are replaced with the case's, so an input written for the replacement runs on the legacy system too (a fresh case for `screen_parity.py --min-fresh`); without `--cases` the supplied data is printed once. Output goes to `input/report-samples/runtime/<report-index>/`: `<case>.pdf` where this Access writes PDF, else one capture of the preview per page (Access 2003 has no PDF output; the pages are counted, and a run that captured fewer than the report has fails unless `--max-pages` asked for fewer), and `<case>.rows.json`, UTF-8 JSON compared byte for byte with the replacement's rows. `.ak/extracted/report-output.json` records hashes, row counts and the group levels that order the print. As with `runtime-view`, the report's code-behind is removed on the copy unless a runtime capture showed the code loads; the record names what went with it. For a report that reads `[Forms]![<FORM>]`, `--open-form <FORM>` opens that form first and `--form-value CONTROL=VALUE` fills a control; say in the phase document which values the capture used. A dialog of the application ends the run after about ten seconds and its words are the error. OUTPUT_SAMPLE evidence. |
| `$ak export-output --app-root <PATH> --procedure <NAME> --authorize access_snapshot_extract [--cases <file.json>] [--template <workbook>]` | Replay one procedure that writes a file (`TransferSpreadsheet` / `TransferText acExport`, `OutputTo` of a table or query) on a disposable copy, and keep the files with the rows each held. The steps are read out of the acquired code (`DeleteObject acTable`, `OpenQuery`, `RunSQL`, `Execute`, calls to the application's own procedures) and run in order; `MsgBox`, `Shell`, conditions and loops are not, and the log lists those lines. Where the code writes into an existing workbook (a pivot over the exported sheet) and a file of that name is under `input/` or given with `--template`, the copy is written into, as in production; otherwise Access creates a new file and the output says so. `--list` prints the exporting procedures without Access or an authorization. Output: `input/report-samples/runtime/<export-index>/` (`<case>-<seq>-<file>`, `<case>-<seq>.rows.json`, `capture-log.txt`) and `.ak/extracted/export-output.json`. `--cases` and `--code` as for `report-output` (`strip` removes the standard modules). OUTPUT_SAMPLE evidence. |
| `$ak mockup-data --app-root <PATH> --authorize access_snapshot_extract` | Read the first rows of each form's record source and of each table/query row source from copies of the declared databases (links re-pointed at the supplied backend copies), into `.ak/extracted/mockup-data.json` (DATA_STATE). `$ak wireframes` then draws each form as it runs: list forms filled row by row, drop-downs showing their display column, subforms filtered by their link fields, formats and colours applied (A91). The file holds customer data and stays in the workspace. |
| `$ak wireframes --app-root <PATH>` | Draw every form the acquisition bundle defines on one self-contained page, `{APP}_Wireframes.html`: each control at its position and size, sections at their declared heights, hidden controls dashed (an operator's view hides them), click a control for its type, caption and handler, and the open decisions that name the form (A79); a tab control draws one page at a time, and a combo or list box shows its row source, shown and bound columns, or the procedure in the form's code that assigns it (A83). Legacy as-is; generated, never edited by hand. Reports are not drawn. |
| `$ak backfill-needs --app-root <PATH>` | Give a workspace's open questions the `needs` block the decision queue reads (A75): who can answer, what waits on it, what the pipeline proceeds on meanwhile. It proposes from the phase documents and marks what it could not read `UNDECIDED`; `--apply` writes the reviewed proposal and refuses one that still has a `UNDECIDED`. Each open risk is proposed as a disposition for the decider, proceeding on its Mitigation, with its `class` left for you to set; the first run also drafts `input/decisions/policy.yaml`, every rule proposed and none in force. It copies each open assumption's "If wrong" sentence into the register as `if_wrong`, the refresh set an answer that contradicts the assumption has to correct (ID-12, ID-13). |
| `$ak interviews --app-root <PATH>` | Read the Q&A register and the pages it indexes, and report where they disagree: a question marked answered whose page holds no answer, one still open, one the register does not list. |
| `$ak register --app-root <PATH> --findings <FILE> [--dry-run] [--replace]` | Write one phase's findings into the evidence register, the identifier register and the traceability matrix, merging into what earlier phases wrote (A124). The findings file holds only content; the kit adds the source digests and ids, checks the schema, and refuses a citation to a missing path or an undefined evidence id. |
| `$ak qa-import --app-root <PATH> --input <FILE> [--dry-run]` | Write a Q&A register read through a connector (rows, pages, and each page's comments with author and date) into `input/interviews/qa-register/` in the shape `$ak interviews` reads. A comment is an answer; a file a person wrote is never overwritten (A124). |
| `$ak samples --app-root <PATH>` | Compare each supplied sample with the import specification its link names: field count, header names, and `StartRow`. |
| `$ak completeness --app-root <PATH>` | Record each object's definition-text shape and compare it with the last record and the other acquisition route. Integrity says the bytes arrived; this says whether all of them did. |
| `$ak references --app-root <PATH>` | List every source this analysis read, with the digest that says which copy. |
| `$ak status <APP_ID>` | Report app/run/phase/QA status without changing evidence or outputs. |
| `$ak render <APP_ID> [LANGUAGE]` | Render declared outputs only after the traceability and QA gates pass. |
| `$ak help` | Show this guide again; does not modify an app workspace. |
| `$ak install codex` | One-time, and only if you did **not** already use `codex plugin add` to install this package — explains that `$ak` is already installed as a Codex plugin, and does not create a manual skill link. Skip this if you installed from the marketplace. |
| `$ak install claude <PROJECT_PATH>` | One-time, and only for pinning this package into one specific project **without** going through `/plugin install` — runs `scripts/ak.py install --runtime claude --project <PROJECT_PATH>`, reports the discovery path and restart requirement. Skip this if you installed from the marketplace. |

This table covers five-phase investigation only — `$ak help` does not describe or run the
separate modernization pipeline this package also ships (`owner-review`, `bootstrap-project`,
`modernize-screen`, `plan-screen`, `code-screen`, `test-screen`, `review-screen`,
`screen-status`, `review-queue`, `dev-stack`, `validate-docs`, `triage-suite` skills). Invoke
those directly by name (`/ak:<skill>` in Claude Code) or natural-language request; see the
repository root README's skill table for the full list.

**When files are added.** After the person adds files under `input/` (or hands you some), run
`$ak documents`, `$ak catalogues`, `$ak references` and `$ak bilingual` with `--app-root <PATH>`
yourself; nobody should be told to run the four.

Accept the equivalent Vietnamese or plain-language request. If an app ID is omitted, ask for it before any app-specific action. Never interpret `run` as approval for live Access/ADP or SQL Server access; require that approval separately.

## Select the operating mode

1. Use **package mode** when asked to create, install, validate, or modify this kit. Do not analyze the reference set or another app unless the user separately authorizes a trial.
2. Use **app initialization mode** when asked to scaffold a new app workspace. For a non-empty existing project, require explicit --app-root and --adopt-existing; never overwrite files, then stop unless analysis is also requested.
3. Use **investigation mode** only when asked to run one or more phases for a named app.
4. Use **rendering mode** only after independent QA and traceability validation are complete.
5. Use **orchestration mode** when the user requests multi-agent execution. Parallelize evidence collection and affected leaf modules, but publish the five phases sequentially through coordinator-owned gates.

## Load the mandatory contracts

Before investigation work, read these files completely:

- `specifications/senior-system-analyst-instruction.md`
- `specifications/evidence-policy.yaml`
- `specifications/output-contract.yaml`
- `specifications/package.json`
- `specifications/runtime-capabilities.yaml`
- `specifications/language-support.yaml`
- The target app's `manifest.yaml`

Read only the phase template needed for the current phase. Before writing or revising a phase document, read `references/technical-writing.md`. Before any Phase/run request, read `references/fact-derivation.md`, `specifications/evidence-classes.yaml`, `specifications/identifier-scheme.yaml` and `specifications/errata-contract.yaml`. Read `references/agent-compatibility.md` only when installing or adapting the kit for another agent runtime.

For multi-agent work, also read `references/orchestration-guide.md`, `orchestration/roles.json`, `orchestration/waves.json`, and `orchestration/runtime-adapters.json`. When Access binaries, compilation databases, or module planning are present, also read `references/access-extraction-guide.md` and `references/module-and-build-context.md`.

## Preserve scope boundaries

- Treat legacy Access/VBA and SQL Server behavior as the investigation subject.
- Keep current replacement implementation outside analysis unless the manifest and user explicitly include comparison.
- Never copy the reference set's facts, counts, paths, table names, business rules, or decisions into another app.
- Reuse shared system-family infrastructure nodes such as NAS, shared databases, and system documents through references; do not duplicate them as app-local facts.
- Treat old Phase files as outputs to reconcile, never as the sole source of truth.

## Prepare source context safely

- When the operator hands over one folder of mixed files, read each file and sort it into `input/` yourself - `access/`, `documents/`, `shared-docs/`, `samples/` (files the application reads), `report-samples/` (files it writes, such as an export template), `interviews/` (Q&A pages) - and show the operator the sorting with the reason for each file. They should not have to know the layout.
- Confirm input preconditions in `specifications/input-preconditions.md`. Export mode (pre-exported VBA/SQL under `input/`, or a verified export package) needs no Access runtime; extract mode (an MDB/ACCDB/ADP) requires a `READY` host. Missing inputs are warnings recorded as assumptions, never a silent gap.
- Run `scripts/preflight.py` before extraction. It reports capabilities, detects the input mode, flags missing sources, and never installs dependencies.
- For every MDB/ACCDB/ADP, run `scripts/extract_access.py --dry-run` first. Execute COM/DAO extraction only when authorized and a compatible Access runtime exists.
- Never open the original Access binary. Executable extraction creates and hash-verifies a disposable snapshot.
- Never store literal passwords in manifests or artifacts. Use external secret references and redact connection metadata.
- Normalize declared `compile_commands.json` files with `scripts/parse_compilation_database.py`. Never execute `command` or `arguments` values.
- Build the deterministic app index with `scripts/build_component_index.py`, then run `scripts/build_module_plan.py`. Every component must be assigned exactly once and module cycles are forbidden.
- Process modules leaf-first. For incremental work, compare component indexes and re-run affected leaves plus their ancestors; keep prior evidence immutable.
- Before Phase 1, run `$ak derive` once against the sealed bundle. It is deterministic and needs no runtime; only a failed derivation blocks a phase, and the bundle does not change between phases so it is never re-run per phase.

## Separate source and Git policies

- `.investigationignore` alone controls the immutable source inventory.
- `.gitignore` controls tracking and keeps generated state, credentials, and raw Access databases local by default.
- Record ignored inventory entries and the matching rule. Do not silently omit files.

## Apply language and build-context rules

- Declare output languages at initialization with `--languages EN,JA,VI`; the manifest's
  `outputs.languages` controls phase variants, so there is no separate per-phase language flag.
- When EN and another language both exist, agents use the EN document as the canonical
  analysis reference. JA/VI variants are owner-readable translations and must not introduce
  facts, decisions, identifiers, or evidence that are absent from EN.
- In every language variant, render table names, column names, and domain-specific business
  terms as `日本語 (English)`; keep the Japanese production identifier authoritative.
- Record human language, programming/query language, dialect, encoding, parser, parser version, and parse status per source.
- Treat Access VBA, Access SQL, T-SQL, and ODBC pass-through SQL as distinct dialects.
- Use CP932/Shift-JIS-aware decoding where indicated; never silently replace undecodable Japanese text.
- Compilation databases are optional read-only context for compiled languages. Clang/libclang is conditional enrichment, not a requirement and not an Access/VBA parser.
- Access-specific build context includes Access version/bitness, VBA references and broken references, conditional constants, startup form, AutoExec, linked tables, and redacted ADP connection metadata.

## Run the five phases in order

1. **Phase 1 — Data Understanding:** inventory tables, columns, keys, relationships, entities, stored logic, and business-level data structure.
2. **Phase 2 — Screen & Form Analysis:** inventory every relevant form/report, purpose, actions, events, validations, navigation, and triggered logic.
3. **Phase 3 — Logic & Processing:** trace VBA actions to SQL, stored logic, file operations, calculations, filters, updates, error handling, and transaction boundaries.
4. **Phase 4 — Workflow Reconstruction:** build user-to-output flows and cover create, update, approval, and reporting; mark unsupported use cases as evidence-backed `Not identified` or `Not applicable`.
5. **Phase 5 — Document Integration:** translate Japanese XLSX/PDF rules, compare them with observed code and data behavior, and record mismatches without silently choosing a winner.

There is no Phase 6 (A78). What a synthesis used to restate is kept where it is found: risks, unknowns and assumptions in the identifier register (`$ak decisions` lists what is open), corrections in the errata register (`$ak errata`), the enumeration in the catalogues, and the roadmap in the modernization pipeline. A workspace published before keeps its Phase 6 document; the conformance gate does not check it.

Do not skip a phase because sources appear incomplete. Produce a scoped gap report and open questions instead.

## Orchestrate multi-agent execution

- For new multi-developer kit or application work, require a schema-valid work package and an approved `scope_acceptance` receipt before projecting run tasks.
- Run collaboration conflict detection before execution. Do not widen accepted role, module, path, evidence, dependency, or publication scope in a projected task.
- Require contract-impact records for contract-sensitive changes and bind implementation or publication review to the exact changed artifact set.
- Follow `docs/collaboration/contributor-workflow.md` and `docs/collaboration/application-team-workflow.md`; do not duplicate the five-phase pipeline in team instructions.
- Create an immutable run with `scripts/create_run.py`, then provider-neutral task envelopes with `scripts/create_tasks.py`.
- When a module plan exists, task generation fans SQL, VBA/UI, interface, and logic work out by affected leaf module. Parent and cross-module analysis consumes those handoffs.
- Map abstract spawn, message, wait, inspect, and interrupt operations to the active runtime. Do not hard-code a provider into evidence or outputs.
- Let specialists work in parallel only inside assigned write scopes. Workers must not merge canonical phase files.
- Require every worker handoff to match `schemas/handoff.schema.json`; validate with `scripts/validate_handoffs.py`.
- Merge evidence deterministically with `scripts/merge_evidence.py`. Conflicting duplicate IDs are errors, not automatic winner selection.
- Apply checkpoints in `orchestration/waves.json`. Phase publication stays sequential even when extraction and modules run in parallel.
- Advance a completed wave with `scripts/advance_run.py`; use `--approve-checkpoint` only after the review occurs.
- Require independent QA before E2E and Boundary Map rendering. QA follows Phase 5.
- Preserve unresolved conflicts under `orchestration/conflict-policy.json`.

## Maintain evidence while analyzing

- Create or update `evidence/evidence.json` using `schemas/evidence.schema.json`.
- Workers write role/module-scoped fragments inside the run; only the coordinator publishes merged evidence.
- Label every substantive statement `EXTRACTED`, `INFERRED`, or `AMBIGUOUS`.
- Attach source path and location whenever available.
- Separate verified facts, assumptions, unknowns, and stakeholder decisions.
- Preserve conflicts between code, database, documents, screenshots, and runtime files.
- Maintain this traceability chain:

```text
User action -> screen/form -> VBA event -> processing/query -> table/file -> output
```

### Write the registers with the kit, not with a script of your own

In a workspace worked phase by phase (no `run-state.json`), the three registers - `{APP}_Evidence.json`, `{APP}_Identifiers.json`, `{APP}_TraceabilityMatrix.csv` - are written by `$ak register`, not by a Python script written for the phase. The agent writes one findings file per phase holding only what it found (a statement, its class and kind, the path and location it cites, the identifiers and matrix rows that rest on it); the kit adds what a script computes (the source's digest, the run and task ids, the app id), checks every item against the schema, refuses a citation to a path that does not exist or to an evidence id nothing defines, and merges into what earlier phases wrote. A script written per phase re-derives that mechanism each time, and a register that fails the schema or cites a missing file is found by a later gate instead of by the writer. Run `$ak register --dry-run` first: it prints what it would change and writes nothing. An item that already exists with different content is a finding, never a silent overwrite; `--replace` says it is meant.

### Generate what the registers already say, write only what needs judgement

A phase document restates much of its registers: the identifiers it allocated, the questions still open, the evidence it rests on, and for Phase 4 every workflow's steps. Written by hand, that part costs the most tokens and drifts from the decisions the registers record. After `$ak register`, run `$ak facts --app-root <PATH> --phase <N>`: it writes those parts into the document as marked blocks (`<!-- ak:facts NAME -->`), with the Phase 4 flow diagrams, the Phase 2 screen map and the Phase 1 relationship diagram where the registers hold the source for them, and never touches text outside a block. Then write only what needs judgement: what the phase found and why it matters, the meaning a reader cannot get from a table, the conflicts and what was done about them. Never retype a block's numbers or ids into prose; cite the identifier instead. Before a phase is published, `$ak facts --app-root <PATH> --phase <N> --check` must be clean: a stale block is a document that disagrees with its registers.

Writing that prose is summarising and explaining from tables already generated, which a mid-sized model does well; keep the strongest model for the analysis that decides what the registers say.

### Read the Q&A register from a connector, when there is one

A customer's answers are interview evidence, and in a Notion Q&A database they are the page's *comments*: a "Markdown & CSV" export drops them (A47), so the register shows a question answered and no answer. When the session has a connector that can fetch a database's rows, a page's content and a page's comments, use it instead of an export: read the rows, then each page and its comments, and write the normalized file `$ak qa-import` takes (`rows`, and `pages` each with its `comments`, every comment with its author and date). `$ak qa-import` writes the page, the answers and the register where `$ak interviews` reads them, and never overwrites a file a person wrote. A comment with no author or no date is written and reported: an answer naming nobody cannot be recorded as interview evidence, and the person who can name them is the one to ask. The connector step depends on the tools a session has and was not run against a live workspace when it was written; without a connector the export route is unchanged, and an answer pasted into `answers.md` beside its page is still read.

## Use derived facts as supporting infrastructure

- Run `$ak derive` once against the sealed bundle, before Phase 1, and consult its output before broad source search.
- Derive only from extracted text and bundle metadata, never directly from MDB/ACCDB/ADP, snapshots, or binary documents.
- A derived edge is navigation context and a citable count, never evidence for a claim. It says two names appear in a stated relationship; it does not say what the relationship means. A statement resting on an edge cites the file and location the edge came from.
- Derivation matches what the sources state literally and does not parse VBA. That does not weaken line-backed extraction evidence.
- Derived facts do not replace the five-phase contract.
- CodeWiki is not a dependency. V2.1 independently implements component indexing, hierarchical decomposition, leaf-first ordering, session isolation, and affected-module refresh.

## Judge evidence by class, not by count

- `specifications/evidence-classes.yaml` states which claims each class of evidence can carry. A claim about **meaning, usage or intent** requires a DOCUMENT, an INTERVIEW or an operator's declaration; no volume of schema, code or definition text substitutes.
- A name is not a meaning. Translating a Japanese object name is a translation and carries no evidential weight about what the object is for.
- Absence of a reference is unreachability, not disuse. An object no code path opens may still be reached from a navigation pane, a custom menu, or a copy not analysed - say which routes were not examined, every time the figure is quoted.
- A format claim about a file the application reads needs a real sample of it. Code shows what a reader accepts, which is not what the producer writes.
- Where a link declares an import specification (`DSN=`), run `$ak samples --app-root <PATH>`: it reads each supplied file through the specification its link names and reports a field-count difference, a header whose names are not the declared ones, and a `StartRow` that disagrees with the file having a header. A disagreement is a question for the operations team - the declaration describes neither end by itself - so publish both numbers and whose reading each is, never one of them as the format.
- Where a class is missing, name what the document loses by it. `$ak phase requirements` reports this per phase; carry it into the document's Source Coverage block rather than leaving the reader to infer it.

## Give every finding an address

- `specifications/identifier-scheme.yaml` registers the vocabularies: `BR-`, `WF-`, `F-`, `OB-`, `RD/RA/RW/RS-`, `DISC-`, `UK-`, `AS-`, `E-`, `Q-`, `d0n`/`r0n`. Allocate in the phase that discovers the finding; cite evidence for every one.
- A published identifier is a permanent address: never renumbered, never reused, never deleted.

## Correct a published claim through the errata register

- `specifications/errata-contract.yaml`. Correct the document **and** register the entry; never silently edit a published claim, because removing the prose destroys the record that the analysis changed its mind.
- Record the cause class. `DESCRIBED_NOT_COUNTED` - a correct count described from the members you happened to open - has already cost this project two corrections.

## Skills from other plugins, where they help

None is required; use one only when it is installed, and keep its output as evidence the usual way (a path, a
location, a class).

| Step | Skill | Use |
|---|---|---|
| Phase 1, data understanding | `data:explore-data`, `data:validate-data`, `data:sql-queries` | profile the snapshot's tables (row counts, nulls, distinct values, keys that do not join) and write the probe queries; each result is a `DATA_STATE` item citing the query |
| Interview answers | `product-management:synthesize-research` | group many answers by theme before they become `INTERVIEW` items; every item still names its person and date |
| Phase 4 and the owner's page | `archify`, `diagrams:diagram` | draw a workflow or an integration for a reader; the phase's own diagrams stay the ones `$ak facts` generates from the matrix |
| Owner review | `engineering:architecture` | draft and challenge an ADR's options (`/ak:owner-review`) |

## Check the evidence a phase needs before starting it

- Before each Phase N, run `scripts/ak.py phase requirements --app-root <APP_ROOT> --phase N`.
  It exits 0 when the evidence reaches that phase and 2 when it does not.
- On exit 2, stop and show the operator the `missing` list verbatim, including the
  commands under each `supply` route. A capability name alone is not something anyone
  can act on; the command is the actionable part. Do not begin the phase, and do not
  substitute assumptions for evidence that was never supplied.
- Do not ask for evidence the report lists under `satisfied`. It names which adapter
  established each capability, so evidence acquired for an earlier phase is already
  accounted for and asking again wastes the operator's time.
- The two supply routes are complementary, not alternatives. Extraction from an Access
  database and an imported export package produce different evidence, and
  `specifications/evidence-layout.yaml` declares the one layout both write. Neither is
  a mode to choose: declare every source that exists and let the report say what is
  still missing.
- Proceeding without a capability requires `--waive <capability> --reason "<why>"`. The
  waiver is written to `.ak/waivers.json` and applies to that phase on every later call, until the file's row is removed; it is
  recorded in the report with who answers for it (`--by <name>`, default `git config user.name`) so the phase document can state what was not proven.
  `boundary_authority_resolved` is deliberately not waivable: an unresolved boundary
  makes every later finding provisional.
- Phase 4 (`trigger_effect_output_trace`) is BLOCKED without a sample input file, a sample output file and a traceability-matrix row naming a data target and an output; samples alone do not open it. The report lists only the routes that close what is missing (`parts_missing` says which), prints where to copy files, and ends with the command that checks again: show that, run the check yourself once the person says the files are in place, and offer the waiver only when they say the files no longer exist.

## Apply phase gates and generate outputs

Before completing each phase, verify required template sections, evidence status and locations, open questions, app isolation, and manifest language. Before HTML rendering, verify Phase 4 and traceability.

Use filenames in `specifications/output-contract.yaml`. Generate only declared language variants. There is no presentation output: the PPTX was retired with Phase 6 (A78), and a manifest's `presentation_pptx` or `presentation_template` is ignored.

Every output belongs to one of two layers, and says which (`output_layers` in the contract, A110):

- **Person layer** — phase documents 1 to 5, `{APP}_Errata.md`, `{APP}_QuestionList.md`. Each states `Audience: person` in one line near the top. In a phase, cite a decision by its item code (`RA-04`, `Q12`, a decision-record row such as `D-EXPORT-NAME`), one code per claim, at the end of the sentence; keep evidence ids for facts about the legacy system, each written as a link to its anchored Evidence Register row (`[A99-P1-CODE-004](#ev-a99-p1-code-004)`, row opening `<a id="ev-a99-p1-code-004"></a>`); tell no decision history (mark a corrected sentence once with its `(E-nn)`); and move any list longer than about ten rows to a catalogue. Write prose first, then tables, then diagrams: prose carries the argument, a table holds a set, a diagram shows a mechanism, and the one-diagram floor stands. Each phase opens with at most seven "What you must not get wrong" items and one `## Decided for the replacement` table; Phase 5 opens with the developer's hand-off.
- **Record layer** — the registers, the catalogues, the target-intent records, the traceability matrix, the to-be and the screen model. Read by agents.
- **Bridge** — `{APP}_Decisions.md`, generated by `$ak decisions`, read by both. Re-run `$ak decisions` after every decision so the page and the phases' `Decided` tables agree; the conformance gate's `decisions_agree` warns where a risk row or a carried-forward row has fallen behind.

## Hand the investigation over

When Phase 5 passes conformance, three steps close the investigation, in this order:

1. `$ak clean --app-root <PATH>`: report what the workspace no longer needs (disposable snapshots, superseded sessions) and remove it with `--delete` once the user agrees.
2. Hand the copy to the modernize repository: `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/handover.py" --workspace <PATH> --apply`. `$ak next` runs it itself when Phase 5 passes. It finds the project beside the workspace (or takes `--repo <REPO>` once and remembers it), copies only what the pipeline reads through `sync_extraction.py`, never commits, and does nothing when no project is configured. It refuses, with the one thing to fix, on two candidate projects, a `KIT_VERSION` floor above the install, or a copied file a person edited; without `--apply` it only prints what it would copy. Never copy the whole `output/` into the repository: nobody keeps a whole copy current, and the narratives in it are read by nobody downstream.
3. `/ak:owner-review`: the decisions the investigation left open, architecture ones as ADRs, on one page the owner answers. The owner reads that page, not the phase documents.

## Validate without running an app

Run structural validation after package changes:

```powershell
python scripts/validate_structure.py --package .
```

Synthetic sequence:

```powershell
python scripts/preflight.py --package . --runtime generic
python scripts/extract_access.py --database <ACCESS_FILE> --database-id <ID> --output-dir <TEST_APP_ROOT>/extracted/access --dry-run
python scripts/parse_compilation_database.py --input <compile_commands.json> --output <TEST_APP_ROOT>/extracted/build-context/compile_commands.normalized.json
python scripts/build_component_index.py --app-root <TEST_APP_ROOT>
python scripts/build_module_plan.py --component-index <component-index.json> --output-dir <TEST_APP_ROOT>/extracted/module-plan
python scripts/create_run.py --app-root <TEST_APP_ROOT> --runtime generic
python scripts/create_tasks.py --package . --run <RUN_DIRECTORY>
python scripts/validate_handoffs.py --run <RUN_DIRECTORY>
python scripts/merge_evidence.py --run <RUN_DIRECTORY> --dry-run
python scripts/advance_run.py --package . --run <RUN_DIRECTORY> --wave <WAVE_ID>
```

This sequence validates package behavior without analyzing the reference set or another real app.
