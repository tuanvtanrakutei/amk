# Owner guide: macOS or Linux, no Microsoft Access

You own a legacy Access application, you have no Access, and your machine runs macOS or Linux.
You can still run the whole investigation and the rebuild, **if someone with Windows and Access
exports the application once**. This page says how the export gets to you and what you do with it.

Names below are invented: `A99` is the application id, `Order Support` its name.

## What runs where

| Step | Windows + Access | macOS / Linux |
| :--- | :---: | :---: |
| Run `ExportAccessObjects.bas` inside Access | yes | no |
| Live extraction: `extract_access.ps1`, `acquire` on a `.mdb` / `.accdb` | yes | no |
| The `capture_*` PowerShell scripts (`$ak design-view`, `runtime-view`, `report-output`, `mockup-data`) | yes | no |
| `import-sources` (package the export), `init`, `preflight`, `acquire plan` / `run` on exported inputs | yes | **yes** |
| `derive`, `documents`, `phase`, `run`, `decisions`, `render`, the modernize skills | yes | yes |

**What was checked.** The owner flow was verified on Linux in a container: `init` from a zip,
`preflight`, `acquire plan` and `acquire run`. The Docker dev stack (`/ak:dev-stack`), the
Playwright baselines and the modernize stages were **not** verified on macOS or Linux. They are
written to run there, but nobody has shown it.

## Install

| Agent | Run |
| :--- | :--- |
| Claude Code | `/plugin marketplace add tuanvtanrakutei/amk` then `/plugin install ak@access-modernization-kit` |
| Codex CLI | `codex plugin marketplace add tuanvtanrakutei/amk --sparse .agents/plugins --sparse plugins/ak` then `codex plugin add ak@access-modernization-kit` |

The plugin install does not install Python packages. Python 3.10 or later is needed:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install "PyYAML>=6.0.3,<7" "jsonschema>=4.26.0,<5"
```

Every command below is `python3 <kit>/plugins/ak/scripts/ak.py ...`; write it as `python3` where
other pages say `python`. Through the agent you can say `$ak init A99 --source A99-export.zip` and
`$ak next A99` instead and skip the paths. The hooks also start `python3` when it works.

## Route A: a zip made on Windows (verified, recommended)

**On Windows with Access installed, one command** (the original `.mdb` is never opened: a verified
copy is):

```bash
python plugins/ak/scripts/ak.py export-package --database <THE_MDB> --app-id A99   --authorize access_snapshot_extract
```

It writes `A99-export.zip` in the current folder and prints which Access tier ran and what the zip
lacks. Without Access, or to add `ui/controls.json`, use the manual route below.

**On Windows, manual route**, after `ExportAccessObjects "<folder>"` has run inside Access (steps:
[access-extraction-guide.md](../plugins/ak/references/access-extraction-guide.md)):

```bash
python plugins/ak/scripts/ak.py import-sources --source <EXPORT_FOLDER> \
  --producer-id ExportAccessObjects.bas --producer-version <DATE_OR_VERSION_OF_THE_BAS> \
  --logical-id-prefix A99 --source-database <THE_MDB> --zip A99-export.zip
```

This writes `import-source-manifest.yaml`, which lists every file with its SHA-256 and its class,
and packs the folder and the manifest into one zip. Pass `--source-database` while the `.mdb` is at
hand: it is the only way to notice later that the export went stale. A split application is one zip
per `.mdb`. The zip holds the application's object text: never commit it or share it widely.

**Zip layout** (folders at the zip root, nothing nested under another folder):

```text
import-source-manifest.yaml        required
forms/  reports/  macros/          one .txt per object (SaveAsText)
vba/  (or modules/)                standalone modules
queries/                           one .sql per saved query
schema/tables.json                 tables, fields, indexes, linked tables
schema/relations.json              optional: declared relationships
ui/controls.json                   control inventory (visible, attached label)
export-manifest.txt                counts and skipped objects
documents/  screenshots/           optional: business documents, screen captures
samples/  report-samples/          optional: sample input files, sample output files (PDF, Excel, CSV)
```

The Windows colleague can put documents, screenshots and sample files in the zip. `init` checks each
against the manifest (an undeclared file, a hash mismatch, or a destination already holding different
content stops it before anything is copied) and copies them into `input/documents/`, `input/screenshots/`,
`input/samples/` and `input/report-samples/`, where they count as evidence. You can add your own files
there too. A package you unzip by hand into `input/` is not lifted: use `init --source`.

A file in any other folder stops `import-sources`; move it, or accept it with `--allow-unclassified`.

**On your machine:**

```bash
python3 plugins/ak/scripts/ak.py init --root ~/work --app-id A99 --name-en "Order Support" --source A99-export.zip
python3 plugins/ak/scripts/ak.py preflight --app-root ~/work/A99
python3 plugins/ak/scripts/ak.py acquire plan ~/work/A99
python3 plugins/ak/scripts/ak.py acquire run ~/work/A99
```

`init` unpacks the zip into `~/work/A99/input/A99-export/` and declares it as one package. `acquire`
checks every file against the manifest: an edited file fails with `HASH_MISMATCH`, an extra one with
`UNDECLARED_PACKAGE_MEMBER`, a missing one is reported. Put your own files in
`input/documents/`, `input/screenshots/` and so on, never inside the package folder. `preflight` reports the live Access
checks as `NOT_APPLICABLE` on this machine; that is expected.
`acquire plan` says which phases the evidence reaches before anything runs. Then `$ak next A99`.

## Route B: a `input/` folder you prepared yourself

If you already hold exported text (VBA, SQL, documents) and no zip:

```text
~/work/A99/input/vba/*.bas|.cls|.txt   input/sql/*.sql   input/documents/   input/screenshots/   input/samples/
```

```bash
python3 plugins/ak/scripts/ak.py init --app-root ~/work/A99 --app-id A99 --name-en "Order Support" --adopt-existing
```

The folder name must equal the app id. `init` scans `input/` and writes `manifest.yaml` itself.
Know what this route does not give you: **no digest check and no stale-export detection**. Nothing
notices a missing or edited file. To get that protection, put the export and its
`import-source-manifest.yaml` in a folder of its own under `input/` (a manifest at the root of
`input/` is refused). If `manifest.yaml` already exists, `init` refuses: run `preflight` instead,
and edit the manifest by hand to add files.

**Phase 4 needs samples.** Without at least one sample input file and one sample output file (PDF,
Excel, CSV) in `input/samples/` and `input/report-samples/`, plus a traceability-matrix row naming a data target and an output (samples alone do not open it), Phase 4
is BLOCKED and `$ak run` stops there: workflows cannot be traced from code alone. Supply the samples, or
ask the person who decides to record a waiver (`ak.py phase requirements --phase 4 --waive
trigger_effect_output_trace --reason "..."`), which is honest only when the files no longer exist.

## What an export lacks compared with a live extraction

- **Declared relationships:** `ExportAccessObjects.bas` writes no `schema/relations.json`. Foreign
  keys are inferred from names and queries, labelled as assumptions.
- **A freshness check:** with no `.mdb` to compare, the export is as old as the sender says it is.
  Read `export-manifest.txt` and ask for a new export after any change.
- **Skipped objects:** each one listed under `skipped=` is missing evidence.
- **Live behavior:** no row data, record counts or runtime state, and no `capture_*` evidence.

The table is in [access-extraction-guide.md](../plugins/ak/references/access-extraction-guide.md#what-an-export-package-does-not-carry-compared-with-a-live-extraction).
In exchange the export carries what a live DAO extraction does not: form and report definitions,
module source, and `ui/controls.json`.
