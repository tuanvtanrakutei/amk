# First investigation of an existing local Access MDB workspace

This runbook is for an existing project that contains a local Microsoft Access `.mdb` application. It does not assume SQL Server access. Use the same process for `.accdb`; use the SQL Server boundary workflow separately for linked tables or `.adp` projects.

The goal is to create an evidence-backed investigation workspace without altering the current project or opening the original database file.

**Shortcut.** `$ak next <APP_ID>` (`/ak:investigate next <APP_ID>` in Claude Code) runs the steps below that need no decision, and stops at the live-extraction authorization (step 5) and at each question that is yours. Use this page when you want to see each step, or to approve the live extraction in stages. A person without Access (macOS, Linux) works from an exported zip instead: [docs/OWNER_GUIDE.md](OWNER_GUIDE.md).

## Before you start

Confirm all of the following:

- `ak` version 2.10.0 or later is installed in Codex or Claude Code. (A workspace made before 2.10.0 is read unchanged; `ak.py migrate-workspace` moves it.)
- The application workspace already exists and may contain documents or exported code.
- You have a copyable Access database file. Never provide the production/original MDB for extraction.
- You know whether the app is local-only or has linked tables. If unknown, record it as an open question.
- For executable extraction, a compatible Windows Access runtime is available. The runtime bitness must be recorded, for example `32-bit`.

Do not start the application just to perform this setup. A dry run and app adoption do not open the database.

## 1. Adopt the existing workspace

In Codex, send this agent request and replace the placeholders:

```text
Use $ak to adopt the existing workspace <APP_ROOT>.
App ID: <APP_ID>.
English name: <APP_NAME>.
Preserve all current files, especially docs.
Do not analyze, extract, or access the MDB yet.
```

For a non-empty workspace, the agent must use the explicit adoption mode equivalent to:

```powershell
py -3.11 plugins\ak\scripts\ak.py init `
  --app-root <APP_ROOT> `
  --app-id <APP_ID> `
  --name-en "<APP_NAME>" `
  --adopt-existing
```

Adoption preserves existing files. It creates only missing kit-owned locations: `input/` (everything you supply), `output/` (everything you read), `.ak/` (kit state, never opened by hand), `manifest.yaml`, `.investigationignore`, and `.gitignore`. The folder name must equal the app id. If `manifest.yaml` already exists, `init` refuses; run `preflight` instead.

Stop and review the resulting file tree before continuing.

## 2. Add authorized source copies

Copy, do not move, the MDB into the adopted workspace:

```text
<APP_ROOT>/input/access/<database-copy>.mdb
```

Keep authorized VBA exports in `input/vba/` and business documents in `input/documents/` (`input/README.md` lists every folder). A split Access application keeps one export package per database in its own folder, such as `input/A99_FRONTEND/` and `input/A99_DATA/`, each with its `import-source-manifest.yaml`. Existing project documentation may remain in its current folder if the manifest records its role and source path.

Never commit Access databases, credentials, customer documents, raw extraction sessions, or agent run state. The generated ignore files are designed for this policy.

## 3. Configure the local-only scope

Ask the agent to update and review the manifest:

```text
Use $ak to configure <APP_ID> for a local-only, <BITNESS> Microsoft Access MDB application.
The copied database is at input/access/<database-copy>.mdb.
SQL Server is not applicable for this app.
Keep the existing documents as authorized business-document sources.
Do not extract or analyze yet.
```

The manifest should identify the Access database source, runtime bitness, known human languages and encodings, and local-only/SQL-Server-not-applicable status. Do not put passwords, DSNs, or connection strings in the manifest.

## 4. Assess and preflight

First ask for a non-mutating review:

```text
$ak assess <APP_ID>
```

The assessment should report source coverage, missing information, extraction capability, and approvals required. It is not a phase analysis.

Then authorize only the database dry run:

```text
For <APP_ID>, run Access extraction dry-run only.
Do not open, copy, or modify the MDB.
Do not start Phase analysis.
```

Dry run verifies the command, file location, and compatible runtime prerequisites without opening the database.

## 5. Authorize snapshot extraction

After reviewing the dry-run result, explicitly authorize extraction:

```text
For <APP_ID>, extract the copied MDB from a hash-verified disposable snapshot.
Never open or modify the original MDB.
Record blocked or partial extraction results as evidence gaps.
Do not start Phase analysis yet.
```

The extractor inventory may include local and linked tables, relationships, QueryDefs, forms, reports, macros, VBA modules, startup properties, and Access/VBA references. A linked table is a boundary: it is not evidence that a live external database has been analyzed.

## 6. Derive the relationships the sources state

Run this once, after acquisition seals the bundle and before the first phase:

```text
$ak derive --app-root <APP_ROOT>
```

It reads the bundle and the extracted definition text and writes
`.ak/extracted/derived-extraction.json`: query-to-table edges matched against the
bundle's own table list, each screen's record source and bound fields,
screen-to-screen open calls, and the ProgID of every embedded control. It also
distils form and report definitions into those facts, so a definition contributes
its relationships without its layout.

It is deterministic - no runtime to install, no network, no model - so re-running
it reproduces the output exactly, which is what allows a phase to cite a derived
count. It runs **once**: the bundle does not change between phases.

A derived edge is a navigation lead and a citable count, never evidence for a
claim. Phase conclusions still cite source locations. See
`plugins/ak/references/fact-derivation.md`.

## 7. Run the investigation one phase at a time

Review each phase before moving to the next (or say `$ak next <APP_ID>` and review at the stops it makes). Before every command, the kit
checks that the phase's evidence classes are present and reports by name what a
missing class costs the document - it never passes a phase by treating a
structural inventory as though it answered a question about meaning.

```text
$ak phase 1 <APP_ID>
```

Continue only after review:

```text
$ak phase 2 <APP_ID>
```

Repeat through Phase 5. The required order is:

1. Phase 1 — Data Understanding
2. Phase 2 — Screen & Form Analysis
3. Phase 3 — Logic & Processing
4. Phase 4 — Workflow Reconstruction
5. Phase 5 — Document Integration

Use `$ak run <APP_ID>` only when you explicitly authorize the entire five-phase investigation. It never grants authorization to access a live database.

## 8. Render the final deliverables

After Phase 5, traceability checks, decisions, and independent QA pass, request the declared output language:

```text
$ak render <APP_ID> English
```

Expected deliverables include the Phase documents, the errata page, E2E Trace, Boundary Map, question list, and QA report. Rendering is gated; it is not a substitute for evidence review.

## Decision flow

```mermaid
flowchart TD
    A[Existing application workspace] --> B[Adopt without overwriting]
    B --> C[Copy authorized MDB]
    C --> D[Configure local-only manifest]
    D --> E[Assess and dry-run]
    E -->|Approved| F[Snapshot extraction]
    E -->|Blocked or gaps| G[Resolve or record open questions]
    F --> H[Derived facts]
    H --> I[Phase 1 through Phase 5]
    I --> J[Traceability and independent QA]
    J --> K[Render approved outputs]
```
