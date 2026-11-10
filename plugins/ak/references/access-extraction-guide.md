# Access Extraction Layer

## Scope

The extraction layer accepts `.mdb`, `.accdb`, and `.adp` as first-class sources. It inventories local and linked tables, fields, indexes, relationships, QueryDefs/pass-through SQL, forms, reports, macros, VBA modules, startup properties, Access version/bitness, VBA references, broken references, conditional constants, and AutoExec presence when the runtime exposes them.

## Safety contract

- Never open the original database. `extract_access.py --execute` creates a byte-for-byte snapshot and verifies its SHA-256 before automation.
- Every extraction is isolated under `<DATABASE_ID>/<SESSION_ID>` and refuses to overwrite a non-empty session. The app-level component index selects the latest lexicographic session for each database unless a direct legacy index is present.
- Never store a literal database password in the manifest. Use `password_ref` and resolve it outside package artifacts. The extractor accepts only an environment-variable name through `--password-env`; the secret value is not placed on the command line.
- Redact passwords, user IDs, tokens, and keys from connection metadata and exported text.
- Treat linked-table and ADP server objects as boundaries. Use separately authorized SQL Server extraction for authoritative server schema/data.
- Access COM/DAO extraction is Windows-only and conditional. `.adp` may require a legacy Access runtime; a modern runtime is not assumed compatible.

## Commands

Preflight only, with no copy and no database open:

```powershell
python scripts/extract_access.py --database <PATH> --database-id <ID> --output-dir <APP>/extracted/access --dry-run
```

Authorized extraction from a disposable snapshot:

```powershell
python scripts/extract_access.py --database <PATH> --database-id <ID> --output-dir <APP>/extracted/access --execute [--session-id SESSION] [--password-env ACCESS_PASSWORD]
```

The PowerShell adapter is packaged but cannot be considered runtime-tested until executed on a compatible Access host. Preserve `BLOCKED` or `PARTIAL` status and warnings as evidence gaps.

## Runtime discovery

Before extraction, `scripts/access_runtime.py` inspects the host without opening any database. It reads the 32-bit and 64-bit registry views for `Access.Application`, ACE OLEDB, and DAO, resolves the registered Access executable and version, detects `RunAsAdmin` AppCompat flags, and selects a PowerShell host whose bitness matches the registered runtime — the most common cause of COM activation failures is a 64-bit host driving a 32-bit Access install.

```powershell
python scripts/access_runtime.py [--smoke-test] [--powershell <PATH>] [--allow-run-as-invoker] [--require-ready]
```

`extract_access.py` runs this discovery automatically, records it in the extraction `runtime` block, and drives the adapter with the matched host. An authorized `--execute` run is refused with `BLOCKED` status **before any snapshot is copied** when the runtime cannot be activated (for example a `RunAsAdmin` executable that requires elevation). If the registered executable carries a `RunAsAdmin` flag, run the command from an elevated (Administrator) terminal, or pass `--allow-run-as-invoker` to activate it without an elevation prompt. Use `--skip-runtime-check` only to restore the pre-2.3 behavior of calling the default `powershell` host directly.

## One command to the hand-over zip (Windows)

```powershell
python scripts/ak.py export-package --database <THE_MDB> --app-id <APP_ID> --authorize access_snapshot_extract
```

This runs the extraction above against a verified disposable copy (never the original), copies the
`forms/ reports/ macros/ vba/ queries/ schema/` files into a temporary folder, writes the producer
manifest with `--source-database` recorded, and packs `<APP_ID>-export.zip`. Nothing else is left
behind; the snapshot is removed. The extractor redacts connect strings and `--password-env` keeps the
password off the command line. It refuses without `--authorize access_snapshot_extract` and on a host
that is not Windows. The zip carries no `ui/controls.json` (the VBA exporter writes it; controls are
still read from the form definitions), and no business documents, screenshots, samples or interviews unless you pass `--extras <folder>` (its `documents/ screenshots/ samples/ report-samples/ interviews/ target-intent/` are added), or use
the manual route. If the Access host cannot start, it falls back to the DAO tier (schema and queries
only) and says so.

## Manual export from inside Access

When the runtime extractor cannot run — no Access on the host, activation blocked by elevation (`RunAsAdmin`), a split database whose startup code fails, or a non-Windows environment holding only a source dump — export from **inside** Access with `tools/ExportAccessObjects.bas`. This needs no external COM automation and no administrator elevation, because Access itself performs the export.

### Steps

1. **Open the database in Microsoft Access.** If the database has startup code (an `AutoExec` macro) that errors — common for a split front-end that relinks its back-end by a relative path — **hold `Shift` while opening** to bypass startup and avoid the error dialog.
2. **Open the Visual Basic editor with `Alt+F11`.** This is a *separate* window titled "Microsoft Visual Basic".
3. **Import the module in that editor:** menu **File → Import File…** (`Ctrl+M`) and choose `tools/ExportAccessObjects.bas`. Do **not** use the Access application's *File → Get External Data → Import* — that dialog only lists database files (`*.mdb`), not `*.bas`. (Alternative: **Insert → Module**, then paste the whole `.bas` file.)
4. **Run it from the Immediate window (`Ctrl+G`),** replacing the path with a per-database folder (it can be anywhere; `import-sources` below turns it into a verified package):

   ```text
   ExportAccessObjects "<WORKSPACE_ROOT>\<APP>\input\exports\<DATABASE_ID>-<YYYY-MM-DD>"
   ```

5. For a **split database, export each `.mdb` separately** (Access opens one database at a time): run the exporter once per file into its own folder, e.g. `<APP>_FRONTEND` and `<APP>_DATA`.

### Output

Under the folder you pass:

- `forms/ reports/ macros/ vba/` — one `.txt` per object via `SaveAsText`
- `queries/` — one `.sql` per query (`QueryDef.SQL`)
- `schema/tables.json` — every table with its linked/local flag, fields and indexes
- `ui/controls.json`, `schema/imex-specs.json` — the control inventory, and the import/export specifications when a link names one
- `schema/relations.json` — the relationships the database declares (an empty list when it declares none)
- `schema/project-context.json` — startup form, show-database-window option, conditional-compilation arguments, whether an `AutoExec` macro exists, and the VBA references (name, GUID, version, full path, built-in and broken flags)
- `schema/row-counts.json` — one `Count(*)` per table, never row data. Local tables only by default; a linked table can reach a server, so it is counted only when you run `ExportAccessObjects "<folder>", True`, and is otherwise listed as not counted
- `export-manifest.txt` — object counts and the list of any **skipped** objects

Every object is exported independently: a failing object is recorded under `skipped=` and the run continues. Filenames keep the original (Japanese) object names, stripping only characters illegal in Windows filenames, and add a numeric suffix only on a real collision — nothing is lost to overwrite. **All output is written as UTF-8**; `SaveAsText` produces the system codepage (Shift-JIS on Japanese Windows) and the exporter transcodes it so every file is one consistent encoding.

### Common issues

- **"Expected variable or procedure, not module"** when calling the Sub: an older copy named the module the same as the Sub. Re-import the current `.bas` (module is `modExportAccess`, Sub is `ExportAccessObjects`), or rename the module via the Properties window (`F4` → `(Name)`).
- **"missing or broken reference" / compile error** (for example `MSBCODE.OCX`): click **OK** on the warning and run again; if a compile error persists, open **Tools → References…**, untick the entry marked `MISSING:`, then run. Record the missing dependency as an investigation finding — it does not block exporting object definitions.
- **Mojibake in a terminal** does not mean the file is wrong: the files are UTF-8. Verify by opening in an editor set to UTF-8, or by decoding programmatically, not by a console that cannot render CJK.

The result is export-mode input. Run `scripts/preflight.py` afterward to confirm the detected mode and coverage. Do **not** delete "junk" tables (for example Access's auto-generated `*_ImportErrors` / `*インポート エラー` tables) from the live database to clean the model — filter them during analysis instead; deleting objects in place risks removing real objects.

## One package for everyone else: export once on Windows, import anywhere

Only the export needs Windows and Microsoft Access. Everything after it runs on macOS and Linux, so the export is made once and handed over as a single `.zip`.

**On the Windows machine** (the one that can open the database), after `ExportAccessObjects` has written its folder, ask the agent: "package the export in `<EXPORT_FOLDER>` as `<APP_ID>-export.zip`, the database is `<THE_MDB>`" (`/ak:investigate import-sources ...` in Claude Code, `$ak import-sources ...` in Codex). It fills in everything but the database path from the export itself (the exporter's version is the `exporter_version=` line of `export-manifest.txt`) and runs:

```bash
python scripts/ak.py import-sources --source <EXPORT_FOLDER_NAMED_APP_ID> \
  --source-database <THE_MDB> --zip
```

The producer and its version come from the `export-manifest.txt` the exporter wrote, the logical-id prefix from the folder's name, and a bare `--zip` writes `<prefix>-export.zip` beside the folder; each has a flag (`--producer-id`, `--producer-version`, `--logical-id-prefix`, `--zip <FILE>`) that wins. This classifies every file by its folder, records each file's SHA-256, writes `import-source-manifest.yaml` and packs the files and that manifest into one zip. Pass `--source-database` here, while the database is at hand: the digest it records is what lets a later run notice an export gone stale. Add `--dry-run` first to see the plan without writing anything. A file in a folder the kit does not recognize stops the command (recognized: `forms reports macros vba modules queries schema ui documents screenshots samples reports-out sql`, plus `export-manifest.txt` at the root); move it, or accept it as unclassified metadata with `--allow-unclassified`. A split application is one export and one zip per `.mdb`, each with its own `--logical-id-prefix`.

Send the zip. It holds the application's object text, and any interview records you added, which can hold personal remarks, so it is as sensitive as the database itself: never commit it or put it in a shared repository.

### If you receive the package (any operating system)

Say `init <APP_ID> --source <APP_ID>-export.zip`, then `next <APP_ID>` (`/ak:investigate ...` or `$ak ...`; `docs/OWNER_GUIDE.md` in the repository has the whole path). The agent runs what follows:

```bash
pip install "PyYAML>=6.0.3,<7" "jsonschema>=4.26.0,<5"
python scripts/ak.py init --app-id <APP_ID> --source <APP_ID>-export.zip
python scripts/ak.py preflight --app-root <WORKSPACE_PARENT>/<APP_ID>
```

`init` unpacks the zip into its own folder under `input/` and declares it in `manifest.yaml` as one imported package. Acquisition then verifies every member against the manifest before anything is read: a missing, extra or altered file fails the artifact (`UNDECLARED_PACKAGE_MEMBER`, `HASH_MISMATCH`) instead of being imported as complete. A zip without `import-source-manifest.yaml` is unpacked as loose files and checked by nothing; ask the sender for a package made with the command above. Preflight reports `NOT_APPLICABLE` for the live Access checks on a machine without Access, which is expected.

A split application arrives as two packages. `init` then marks both `role: unknown` and reports the topology as `split_file`; the agent asks which package holds the forms and code and which the authoritative data, then sets `role: frontend` and `role: backend` (with `backend_kind`) in `manifest.yaml`. Phase 1 stays blocked until one is declared.

If you unpack a package by hand, put it in a folder of its own under `input/`. A manifest at the root of `input/` itself stops `init` with the fix, because the folders you add beside the package would not be declared by it.

A package that carries `documents/`, `screenshots/`, `samples/`, `report-samples/` (outbound samples), `interviews/` (recorded answers) or `target-intent/` (scope decisions already taken) delivers them as evidence: `init` copies each into the matching `input/` folder after checking its digest against the manifest, and refuses the package if one differs. Put such files in the export folder before running the manifest command. A package unpacked by hand is not lifted, so add those files under `input/` yourself. Add the rest of the evidence beside the package (hand the files to the agent and it sorts them): documents under `input/documents/`, screen captures under `input/screenshots/`, and so on (`input/README.md` lists them). Adding files inside the unpacked package folder makes acquisition fail on purpose; keep your own files outside it.

### What an export package does not carry, compared with a live extraction

An export is the application as it was when the Windows machine ran it. With `schema/tables.json` it does supply the table, field, index and linked-table inventories, and the object definition text and module source that a live extraction at the DAO tier does not. It does not carry:

- **Anything the package omits by choice.** Since exporter 2.34 the export carries the declared relationships (`schema/relations.json`), the startup options and VBA references (`schema/project-context.json`) and local row counts (`schema/row-counts.json`). A copy of the exporter older than that (see `exporter_version=` in `export-manifest.txt`) writes none of them: foreign keys are then inferred from names and queries and must be labelled as assumptions. Linked tables are not counted unless the exporter was run with its second argument `True`.
- **A freshness check.** Drift detection (`EXPORT_SOURCE_DRIFT`) compares the digest recorded in the manifest with a database acquired in the same run. An owner holding only the package has no database to compare with, so the package's age is whatever the sender says; read `export-manifest.txt` and ask for a re-export after any change to the application.
- **Anything the exporter skipped.** An object that failed to export is listed under `skipped=` in `export-manifest.txt`; treat each as missing evidence.
- **Live behavior.** No row data and no runtime state; the only data fact is the per-table count above. `ak export-package` (the live route) takes no row counts at all, and its references are present only when the Access host tier ran.

`scripts/ak.py acquire plan` states which phases the declared package can reach before anything is acquired.

## Reading the links, without deleting them

That last rule is the kit's position and it has not changed: **nothing needs to be
deleted for the analysis to be right.** A frontend can carry several times as many
table objects as it has tables, because Access auto-numbers a link each time it relinks.
The catalogue reconciles the two itself: it names the auto-numbered duplicates, keeps the
ODBC links, keeps a source table that genuinely ends in digits, and reports both bounds
where two paths name one table.
Cleaning the database changes none of those figures.

`tools/ListStaleLinks.bas` exists for the other case: an operator who has decided, for
their own maintenance reasons, to remove links their application no longer resolves.
That decision belongs to whoever owns the application. What the tool does is stop it
being made by hand, one object at a time, in a list of hundreds.

Run it inside the frontend from the Immediate window:

```
ListStaleLinks
```

It writes `stale-links-<timestamp>.txt` beside the database and **changes nothing**.
Each link is classified:

| Class | Meaning |
|---|---|
| `AUTO_NUMBERED_DUPLICATE` | safe to remove; every condition below held |
| `UNREACHABLE_DISTINCT` | a real table this database can no longer reach — reported, never deleted |
| `HELD_BACK` | matched the name rule and failed a safety condition |
| `LIVE` | resolves now |

**Delete the module when you are done.** Left in a frontend under Access's default name
(`Module1`), it was once exported as one of the application's own modules, so the count was
one too high and this kit's comments landed in the corpus that describes the application. The
exporter now recognises its own tools by content and excludes them, naming what it excluded in
the manifest, so leaving it behind no longer corrupts a count. It is still this kit's code
sitting in someone's production database, and removing it is the tidier default.

A link is offered for deletion only when all four hold:

1. its name is `<source table name>` followed by digits — the rule Access itself
   follows when a name is taken;
2. a link named exactly `<source table name>` also exists;
3. **that base link resolves right now**;
4. no saved query names it.

Condition 3 is the one that matters. Deleting `商品マスタ3` while `商品マスタ` itself is
broken removes the last route to the table.

Two things the tool deliberately will not do. It will not treat an unequal source name
as a duplicate — SQL Server answers `dbo.商品マスタ` for a link named `商品マスタ`, and that
comparison would have removed real tables. And it will not judge by the suffix: `商品情報20121115` is a real table named for a date, and
it is reported as `UNREACHABLE_DISTINCT`, never as a duplicate.

Forms, reports and modules are **not** searched — a macro cannot read their definitions
without exporting them. Run `ExportAccessObjects` first and search the export package.

To delete, set `DELETE_CONFIRMED = True` in the module, save, and run
`DeleteStaleLinks`. **Back the file up first** — Access has no undo for a deleted
object.
