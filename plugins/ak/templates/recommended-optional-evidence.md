# {{APP_ID}} — Recommended optional evidence

Status: **optional, with one exception: output samples and sample inputs gate Phase 4** (see their rows). The five-phase investigation runs from the
sources already provided. Each item below strengthens a specific phase; anything
not supplied is recorded as an `Assumption` / `Open Question` in the Question
List — never invented. Emit this list during the assess/report step and mirror
open items into `{{APP_ID}}_QuestionList.md`.

## Already available (do not re-supply)

- Form / report / macro / module definitions and query SQL (from export or extraction)
- Table schema (`schema/tables.json`; system/temp/ImportErrors tables already excluded)

## High priority

| Item | Place in | Strengthens | Status |
|---|---|---|---|
| Sample INPUT files the app imports (`.txt/.csv/.dat` fed to import/append routines) | `input/samples/` | Phase 3 inbound format; with output samples and a traceability row, Phase 4 is unblocked (otherwise BLOCKED unless waived) + Boundary (inbound file interfaces) | {{STATUS}} |
| Sample OUTPUT files (Excel/CSV exports; printed PDF reports) | `input/report-samples/` | Phase 3 degraded without them (definitions give layout only); Phase 4 BLOCKED without them unless a waiver is recorded + Boundary (outbound) | {{STATUS}} |
| Business documents (operational-function list, manual, business-flow / architecture PDF, XLSX) | `input/shared-docs/` or `input/documents/` | Phase 5 Document Integration | {{STATUS}} |

## Medium priority

| Item | Place in | Strengthens | Status |
|---|---|---|---|
| Screenshots of key screens | `input/screenshots/` | Phase 2 real UI evidence (complements export-derived wireframes) | {{STATUS}} |
| App-specific documents (screen list, business rules) | `input/documents/` | Phase 5 + business context | {{STATUS}} |

## Boundary open questions

- For every LINKED table and every external path referenced in query SQL (e.g. `IN '<path>'`), record the link/interface target (another database, a SQL Server, or a NAS/mount path). Each is a boundary/integration point for the Boundary Map.

## Supply notes

- Keep original formats (`.csv/.txt/.dat` as-is; `.xls → .xlsx` only if needed). Data files may be Shift-JIS / CP932 — leave as-is; encoding is handled at analysis time.
- Provide small representative samples (a few rows / one period), never full customer data. No credentials, DSNs, or sensitive records.
- A one-line note per file ("input/output of which function") speeds Phase 4 mapping.
