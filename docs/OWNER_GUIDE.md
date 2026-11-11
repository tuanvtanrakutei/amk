# Owner guide: macOS or Linux, no Microsoft Access

You own a legacy Access application, you have no Access, and your machine runs macOS or Linux. You
can still run the investigation and the rebuild **if someone with Windows and Access exports the
application once** and sends you one `.zip`. You then talk to your agent; the agent runs the
commands, and you answer what it asks.

Names below are invented: `A99` is the application id, `Order Support` its name.

## What you say

Open your agent in the folder that should hold the workspace (for example `~/work`). Each step is
one line. The plain sentence works in any agent; the first column is the form that skill is
registered under.

| # | Step | Claude Code | Codex | Or just say |
| :-: | :--- | :--- | :--- | :--- |
| 1 | Create the workspace from the zip | `/ak:investigate init A99 --source ~/Downloads/A99-export.zip` | `$ak init A99 --source ~/Downloads/A99-export.zip` | "start a workspace for A99 from this zip" |
| 2 | Run until a person is needed | `/ak:investigate next A99` | `$ak next A99` | "continue A99" |
| 3 | Answer the one thing it asks, then repeat 2 | | | see the table below |
| 4 | Decide what the investigation left open | `/ak:owner-review` | the sentence in the last column | "what do I need to decide" |
| 5 | Set up the rebuild repository, once | `/ak:bootstrap-project` | the sentence in the last column | "bootstrap a new project for A99" |
| 6 | Build a screen, repeat per screen | `/ak:modernize-screen` | the sentence in the last column | "implement the next screen" |
| any | Where do we stand / what waits on me | `/ak:screen-status`, `/ak:review-queue` | the sentence in the last column | "where do we stand", "what is waiting on me" |

Step 2 is the whole investigation. It checks the host, plans and runs acquisition, derives the
relationships, reads your documents and runs the five phases in order, and stops at the first thing
only you can supply. It never touches a live Access database; here there is none.

Skills are always named `/ak:<skill>` in Claude Code. In Codex, `$ak` starts the investigation
skill (its default prompts use it) and the modernize skills trigger from the plain sentence. The
Codex forms come from the plugin's own default prompts; they have not been run against a live Codex here.

### What it asks, and what you answer

| It stops because | You say |
| :--- | :--- |
| A phase has no evidence of a class it needs | give the files ("the documents are in `~/Downloads/a99-docs`"); the agent sorts them into `input/` and says where each went |
| Phase 4 is BLOCKED: it needs a sample input file, a sample output file (PDF, Excel, CSV) and a traceability row naming a data target and an output | give the samples. If they no longer exist anywhere: "waive the Phase 4 trace, they are gone", which records the waiver with your reason |
| The decision agenda: questions for the customer and defaults it proceeds on | `ok` to accept every default, or `3=preserve` to override one |
| Two zips (a split application) and it asks which holds the forms and code | "A99-front is the frontend, A99-data is the backend"; the agent writes the roles into the manifest |
| A Python package is missing | `ok` |

Every stop ends in one line saying what to supply. Say `next A99` again after answering.

## You hold a folder, not a zip

If you already have exported text (VBA, SQL, documents), put it under `A99/input/` (`vba/`, `sql/`,
`documents/`, `screenshots/`, `samples/`, `report-samples/`, `interviews/`) and say
`/ak:investigate init A99 --adopt-existing` ("adopt the folder `A99` as a workspace"). The agent
writes `manifest.yaml` itself. This route has **no digest check and no stale-export detection**:
nothing notices a missing or edited file. To get that, keep the export and its
`import-source-manifest.yaml` together in a folder of its own under `input/`.

## One-time setup

| What | Do | Skill route |
| :--- | :--- | :--- |
| Install the plugin | Claude Code: `/plugin marketplace add tuanvtanrakutei/amk`, then `/plugin install ak@access-modernization-kit`. Codex: `codex plugin marketplace add tuanvtanrakutei/amk --sparse .agents/plugins --sparse plugins/ak`, then `codex plugin add ak@access-modernization-kit` | none (agent commands) |
| Python 3.10 or later | Check `python3 --version` | none |
| `PyYAML` and `jsonschema` | The first `next` finds them missing and offers to install: say `ok`. Where pip refuses (macOS and Debian mark the system Python as managed), run `python3 -m venv .venv && source .venv/bin/activate` once and start the agent from that shell | partly |

## For the Windows colleague

The export is the only part that needs Windows and Access. Send them this section.

1. **Install the plugin and the two Python packages** as above (the packaging step needs them).
2. **Export and pack in one step.** Say: "export A99 from `D:\data\A99.mdb`"
   (`/ak:investigate export-package --database D:\data\A99.mdb --app-id A99` in Claude Code,
   `$ak export-package ...` in Codex). The agent asks you to authorize `access_snapshot_extract`; the
   original database is never opened, a verified copy is. It writes `A99-export.zip`, says which Access
   tier ran and what the zip lacks. Put business documents, screenshots, sample files, interview
   records (`interviews/`) and scope decisions already taken (`target-intent/`) in a folder
   first and add it with `--extras <folder>`. The zip lacks `ui/controls.json` and row counts; startup
   options and references are there only when the Access host tier ran. If you need those, use the
   manual route in step 3.
3. **Manual route, only when step 2 cannot run.** Export from inside Access: ask the agent "how do I
   export A99 from Access". It prints the steps with the real path of `ExportAccessObjects.bas` and the
   exact line to type; they are in
   [access-extraction-guide.md](../plugins/ak/references/access-extraction-guide.md). In short: open the
   database holding Shift, `Alt+F11`, import the `.bas`, run `ExportAccessObjects "<folder>"` in the
   Immediate window (Access does this export itself, so no skill can). Add business documents,
   screenshots and sample files to the folder, then say: "package the export in
   `D:\exports\A99-2026-11-06` as `A99-export.zip`, the database is `D:\data\A99.mdb`"
   (`/ak:investigate import-sources ...`, `$ak import-sources ...`). The agent fills in the exporter name
   and its version from `export-manifest.txt`. Keep the database path: it is the only way to notice
   later that the export went stale.
4. **Send the zip.** It holds the application's object text, and any interview records you added
   (which can hold personal remarks): treat it as the database itself, never commit it or put it in
   a shared repository. A split application is one zip per `.mdb`.

## What was checked

On Linux in a container: `init` from a zip, `preflight`, `acquire plan` and `acquire run`. The
Docker dev stack (`/ak:dev-stack`), the Playwright baselines and the modernize stages were **not**
run on macOS or Linux; they are written to run there, but nobody has shown it.

## Reference

### What runs where

| Step | Windows + Access | macOS / Linux |
| :--- | :---: | :---: |
| Run `ExportAccessObjects.bas` inside Access | yes | no |
| Live extraction (`extract_access.ps1`, `acquire` on a `.mdb` / `.accdb`) and the `capture_*` scripts (`design-view`, `runtime-view`, `report-output`, `export-output`, `mockup-data`) | yes | no |
| `import-sources`, `init`, `preflight`, `acquire plan` / `run` on exported inputs | yes | yes |
| `derive`, `documents`, `phase`, `run`, `decisions`, `render`, the modernize skills | yes | yes |

### The zip

Folders at the zip root, nothing nested under another folder:

```text
import-source-manifest.yaml        required: every file, its SHA-256 and its class
forms/  reports/  macros/          one .txt per object (SaveAsText)
vba/  (or modules/)                standalone modules
queries/  sql/                     one .sql per saved query
schema/tables.json                 tables, fields, indexes, linked tables
schema/relations.json              optional: declared relationships
schema/project-context.json        optional: startup form, AutoExec, VBA references
schema/row-counts.json             optional: row count per table (no row data)
ui/controls.json                   control inventory (visible, attached label)
export-manifest.txt                counts, exporter version, skipped objects
documents/  screenshots/           optional: business documents, screen captures
samples/  report-samples/          optional: sample input files, sample output files
interviews/                        optional: recorded answers from a named person, with the date
target-intent/                     optional: scope decisions already taken, who decided and when
```

`init` checks each file against the manifest (an undeclared file, a hash mismatch or a destination
already holding different content stops it before anything is copied), unpacks the package into
`input/A99-export/`, and copies `documents/`, `screenshots/`, `samples/`, `report-samples/`, `interviews/` and
`target-intent/` into
the matching `input/` folders, where they count as evidence. Add your own files there, never inside
the package folder: `acquire` fails on purpose on a package that gained a file (`HASH_MISMATCH`,
`UNDECLARED_PACKAGE_MEMBER`). A package unzipped by hand is not lifted: use `init --source`. A file
in a folder `import-sources` does not recognize stops it; move it, or accept it with
`--allow-unclassified`.

### What an export lacks compared with a live extraction

- **Relationships, startup options, references, row counts:** `ExportAccessObjects.bas` 2.34 and
  later writes them (`schema/relations.json`, `project-context.json`, `row-counts.json`). A copy
  older than that does not, so check `exporter_version=` in `export-manifest.txt`; keys are then
  inferred from names and queries, labelled as assumptions. Linked tables are counted only when the
  exporter is run with `True` as its second argument.
- **A freshness check:** with no `.mdb` to compare, the export is as old as the sender says. Read
  `export-manifest.txt` and ask for a new export after any change.
- **Skipped objects:** each one listed under `skipped=` is missing evidence.
- **Live behavior:** no row data and no runtime state, and no `capture_*` evidence.

In exchange the export carries what a live DAO extraction does not: form and report definitions,
module source and `ui/controls.json`. The table is in
[access-extraction-guide.md](../plugins/ak/references/access-extraction-guide.md#what-an-export-package-does-not-carry-compared-with-a-live-extraction).

### The Phase 4 waiver, as the script takes it

`python3 <kit>/plugins/ak/scripts/ak.py phase requirements --app-root ~/work/A99 --phase 4 --waive trigger_effect_output_trace --reason "..."`.
It is honest only when the sample files no longer exist. `boundary_authority_resolved` cannot be waived.

### If your agent cannot run skills

Each step is a script: `ak.py init --app-id A99 --source A99-export.zip`,
`ak.py preflight --app-root ~/work/A99`, `ak.py acquire plan ~/work/A99`, `ak.py acquire run ~/work/A99`,
all as `python3 <kit>/plugins/ak/scripts/ak.py ...`. `ak.py <command> --help` lists the flags.
