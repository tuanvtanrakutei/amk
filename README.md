# Access Modernization Kit (AMK)

[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/tuanvtanrakutei/amk?color=green&label=release)](https://github.com/tuanvtanrakutei/amk/releases/latest)

An agent plugin that takes a legacy **Microsoft Access / VBA / SQL Server** application to a
working **Django REST + React** implementation. The agent does the reading, extracting,
planning, coding, testing and checking; a person only makes the decisions a machine cannot.

**Machine detects, human decides, agent executes.** Every step below either runs on its own or
stops with one short question — never with a blank page.

---

## How it works

```mermaid
flowchart LR
    SRC[("Legacy app<br/>.mdb / .accdb / .adp<br/>or exported .bas .sql .zip")]

    subgraph INV["1 · Investigate"]
        direction TB
        I0["$ak next APP"] --> I1["init → assess → acquire"] --> I2["derive → documents"]
        I2 --> I3["Phases 1–5<br/>data · screens · logic · workflow · documents"]
        I3 --> I4["QA → catalogues · wireframes<br/>decision queue · errata"]
    end

    subgraph BOOT["2 · Bootstrap (once)"]
        B1["/ak:bootstrap-project<br/>docs · config · screen registry"]
    end

    subgraph SCR["3 · Modernize (per screen)"]
        direction TB
        S1["Plan<br/>G1 · G2"] --> S2["Code<br/>backend → frontend · G3"]
        S2 --> S3["Test<br/>rules · canary · parity · G4"]
        S3 --> S4["Review → Accept"]
    end

    SRC --> INV --> BOOT --> SCR --> DONE(["Ready to merge"])

    H1{{"Authorize extraction<br/>Answer the decision agenda"}}:::human -.-> INV
    H2{{"ok the detected config<br/>and registry"}}:::human -.-> BOOT
    H3{{"HIGH gate findings<br/>waivers · verdict"}}:::human -.-> SCR

    classDef human fill:#fff4d6,stroke:#d9a400,color:#333
```

Yellow boxes are the only places a person is asked anything. Everything else is the agent.

---

## Quick start

**1. Install the plugin** — pick your agent:

| Agent | Run |
| :--- | :--- |
| Claude Code | `/plugin marketplace add tuanvtanrakutei/amk` then `/plugin install ak@access-modernization-kit` |
| Codex CLI | `codex plugin marketplace add tuanvtanrakutei/amk --sparse .agents/plugins --sparse plugins/ak` then `codex plugin add ak@access-modernization-kit` |

The repository is `tuanvtanrakutei/amk`; the marketplace it publishes is still named
`access-modernization-kit`, and the name after `@` is the marketplace's. A machine that added the
marketplace under the repository's former name, `tuanvtanrakutei/access-modernization-kit`, keeps
updating through GitHub's redirect.

**2. Install the two Python packages** (the plugin install does not do this):

```bash
pip install "PyYAML>=6.0.3,<7" "jsonschema>=4.26.0,<5"
```

Skipped it? Not a problem: the first `next` notices they are missing and offers to install them.

**3. Point it at your app and let it run.** You type to the agent; it runs the commands.

| | Claude Code | Codex | Plain language, either |
| :--- | :--- | :--- | :--- |
| Create the workspace | `/ak:investigate init MYAPP --source D:/path/to/exports-or-zip` | `$ak init MYAPP --source D:/path/to/exports-or-zip` | "start a workspace for MYAPP from this zip" |
| Run until you are needed | `/ak:investigate next MYAPP` | `$ak next MYAPP` | "continue MYAPP" |

`next` keeps running the next step until something needs you, then tells you in one line what it
needs. Say it again after answering. The rest of this page writes the investigation commands as
`$ak <word>`; in Claude Code that is `/ak:investigate <word>`. The modernize skills below are
`/ak:<skill>` in Claude Code and trigger from the plain sentence in Codex (the Codex `$ak` form is the
one the plugin's own default prompts use; it has not been run against a live Codex here).

> Have a live `.mdb` / `.accdb` instead of exports? Use `$ak init MYAPP` without `--source`;
> `$ak next` will ask for the `access_snapshot_extract` authorization before it touches it.
> It never opens the original file, only a hash-verified disposable copy (Windows with
> Microsoft Access or the ACE engine).

> **On macOS or Linux, or without Access?** Only reading a live Access database needs Windows
> (`extract_access.ps1`, the `capture_*` scripts, and `ExportAccessObjects.bas` run inside
> Access). Everything else runs on Windows, macOS and Linux with Python 3.10 or later. Ask whoever
> has Access to export once and send you a zip, then say `init MYAPP --source MYAPP-export.zip`
> and `next MYAPP` as above; or point `init --adopt-existing` at an `input/` folder you prepared.
> The zip is verified against its manifest; the folder is not. The whole path, what to say at each
> stop, the instructions for the Windows colleague, what an export lacks and what was and was not
> verified on macOS or Linux: **[docs/OWNER_GUIDE.md](docs/OWNER_GUIDE.md)**.

**4. When the investigation is published, modernize:**

```text
/ak:owner-review               once — the decisions the investigation left open, on one page
/ak:bootstrap-project          once — detects your repo's settings, asks you to ok them
/ak:modernize-screen           once per screen — offers the next screen by priority
```

`/ak:modernize-screen` offers to run the bootstrap itself when the project has none.

---

## What you decide (the 5%)

| When | The agent asks | You answer |
| :--- | :--- | :--- |
| Extracting from a live database | May I extract from a snapshot copy? | `ok` |
| A phase needs evidence nobody supplied | The exact file or command that would supply it | supply it, or waive with a reason |
| After each phase gate | The decision agenda (`$ak decisions`) — one list per person to ask | `ok` to accept defaults, or override one |
| Bootstrap | Detected config values, each with the file it came from; the seeded screen registry | `ok` / `edit ROW=value` |
| A HIGH gate finding on a screen | The finding and its options | `examine` / `defer` / `cancel` |
| A rule that cannot be tested | Waive it? (your name and date are recorded) | reason + name |
| Review verdict | Approve, or send back | — |

Everything not in this table — extraction, catalogues, plans, code, tests, canaries, parity
checks, docs validation, status — runs without a question.

---

## Day-to-day: one screen

```mermaid
flowchart LR
    ST["/ak:screen-status<br/>(read-only)"] -->|Next column| P
    P["/ak:plan-screen"] --> C["/ak:code-screen"] --> T["/ak:test-screen"] --> R["/ak:review-screen"]
    R -->|approved| A["accept<br/>(Stage 6)"]
    R -->|blocker| C
    M["/ak:modernize-screen"] -. runs all of these in order .-> A
```

Use **`/ak:modernize-screen`** for the whole thing. Use a single-stage skill to enter in the
middle. Each one ends by naming the next skill and offering to run it, and refuses — with an
offer to run the missing step — when its input is not there yet.

| Skill | Or just say | Does |
| :--- | :--- | :--- |
| `/ak:screen-status` | "where do we stand" | Every screen, its status, and the **next command to paste**. Writes nothing. |
| `/ak:review-queue` | "what is waiting on me" | One page of what waits on a person, highest risk first, each row with the command that records the answer. Decides nothing. |
| `/ak:owner-review` | "what do I need to decide" | Refreshes the decision queue, writes an ADR for every decision that shapes more than one screen, and puts everything waiting on a person on one page of cards. Decides nothing. |
| `/ak:dev-stack` | "start the dev stack", "is the backend up" | Backend, frontend and a local database up, migrated and checked; `status` and `down` too |
| `/ak:modernize-screen` | "implement screen X", "continue screen X", "implement the next screen" | The full pipeline for one screen, or several in parallel |
| `/ak:plan-screen` | "just plan screen X" | Stages 1–2: scope and screen plan, no code |
| `/ak:code-screen` | "code screen X from its plan" | Stages 3a–3b: backend, then frontend |
| `/ak:test-screen` | "test screen X" | Stages 4a–4b and gate G4: rule tests, canaries, output parity |
| `/ak:review-screen` | "review screen X" | Stage 5: one verdict, every finding with its failing scenario |
| `/ak:bootstrap-project` | "bootstrap a new project for MYAPP" | One-time setup of the project's docs, config and registry |
| `/ak:validate-docs` | "check the docs" | Finds unfilled config, dangling references, broken issue rows. Fixes nothing. |
| `/ak:triage-suite` | "why are 48 tests failing" | Groups failures by cause, against a baseline |

Details: [`plugins/ak/modernize/README.md`](plugins/ak/modernize/README.md).

---

<details>
<summary><b>Investigation commands — full reference</b></summary>

You rarely need these by name: `$ak next <APP_ID>` picks the right one. They are agent
commands, typed into the chat (`$ak <word>` in Codex, `/ak:investigate <word>` in Claude Code),
and plain language works the same ("initialize a workspace for MYAPP"). The agent fills in what
you leave out (workspace folder, app name, exporter version) rather than asking.

Order for one app: `init` → `assess` → `acquire` → `derive` → `documents` → `phase`/`run` →
`citations`/`conformance` → `status` → `render`.

| Command | Action |
| :--- | :--- |
| `$ak next <APP_ID>` | Run the next unfinished step, and keep going until a person is needed. |
| `$ak init <APP_ID> [--source <PATH>]` | Scaffold the app workspace. With `--source` (folder or .zip), discover the artifacts into `manifest.yaml`; a package that carries `import-source-manifest.yaml` is unpacked into its own folder and verified. `--adopt-existing` scans an `input/` you already filled. |
| `$ak assess <APP_ID>` | Readiness, gaps, required approvals and host checks, before any phase. (`preflight --app-root <PATH>` is the script behind the host checks.) |
| `$ak acquire <APP_ID>` | Plan and assemble the canonical bundle. `acquire plan` says which phases the declared evidence reaches; `acquire run` assembles it. |
| `$ak derive --app-root <PATH>` | Derive the relationships the bundle states literally. Once, before Phase 1. |
| `$ak documents --app-root <PATH>` | Normalize XLSX/DOCX/PPTX/PDF into citable UTF-8. Required before Phase 5. |
| `$ak phase <1-5> <APP_ID>` | Run one phase. |
| `$ak run <APP_ID>` | Run every permitted phase in order. |
| `$ak status <APP_ID>` | Investigation status and QA reports. |
| `$ak decisions --app-root <PATH>` | The question list and decision queue: one agenda per person, blocking items first. |
| `$ak errata --app-root <PATH>` | Render every correction to a published claim. |
| `$ak catalogues --app-root <PATH>` | Every table, column, form, report and query, generated from the bundle. |
| `$ak wireframes --app-root <PATH>` | Draw every legacy form on one HTML page. |
| `$ak mockup-data --app-root <PATH> --authorize access_snapshot_extract` | Read each form's first rows from copies, so the wireframes draw a runtime mockup with real data. |
| `$ak design-view --app-root <PATH> --authorize access_snapshot_extract` | Capture every form and report in design view when nobody can screenshot the running app. |
| `$ak runtime-view --app-root <PATH> --authorize access_snapshot_extract` | Run every form of a copy as an operator sees it, capture it, and read its controls; `$ak wireframes --check-runtime` then m[...] |
| `$ak glossary` / `$ak bilingual` | Propose an English name for every production name; print it beside the original. |
| `$ak meanings --app-root <PATH>` | Tables and columns still needing a business meaning. |
| `$ak interviews --app-root <PATH>` | Where the Q&A register and its pages disagree. |
| `$ak samples --app-root <PATH>` | Supplied samples against their import specification. |
| `$ak report-output --app-root <PATH> --report <NAME> --authorize access_snapshot_extract` | Print one report of a copy as its preview shows it, with the rows it printed (Windows with Access). |
| `$ak export-output --app-root <PATH> --procedure <NAME> --authorize access_snapshot_extract` | Replay one procedure that exports to Excel or text on a copy, and keep the files with their rows (Windows with Access; `--list` runs anywhere). |
| `$ak register` / `$ak qa-import` | Write a phase's findings into the evidence registers; write a Q&A register read through a connector. |
| `$ak completeness --app-root <PATH>` | Whether every object's definition text arrived. |
| `$ak references --app-root <PATH>` | Every source read, with its digest. |
| `$ak citations` / `$ak conformance` | Fail on a citation to a missing evidence id; check a document carries what its phase contract promises. |
| `$ak backfill-needs --app-root <PATH>` | Give open questions the block the decision queue reads. |
| `$ak import-sources --source <DIR> [--source-database <MDB>] [--zip [<FILE>]]` | Write the manifest (every file, its SHA-256 and class) an already-exported source tree needs; The producer and its version are read from the export's `export-manifest.txt` (otherwise pass `--producer-id` and `--producer-version`), the logical-id prefix defaults to the folder's name (`--logical-id-prefix`), and `--zip` also packs the folder and manifest into one file for another machine (`<prefix>-export.zip` beside the folder when no file is named). |
| `ak.py migrate-workspace --workspace <PATH> [--apply]` | Script only. Move a workspace laid out before 2.10.0 into `input/`, `output/` and `.ak/`; without `--apply` it prints the plan. |
| `$ak clean --app-root <PATH>` | Report what a workspace no longer needs; remove it with `--delete`. |
| `$ak render <APP_ID> [LANG]` | Final deliverables (EN, JA or VI), after QA passes. |
| `$ak help` | This guide. |
| `$ak install claude <PROJECT_PATH>` | Pin the package into one project without the marketplace. Not needed after `/plugin install`. |

Optional document readers for Phase 5, only when your agent has none of its own:
`pip install -r plugins/ak/requirements-documents.txt`.

</details>

<details>
<summary><b>Safety contract</b></summary>

- **Exported sources** (.bas, .cls, .sql, .csv, .zip) need no Microsoft Access.
- **Live extraction** needs Microsoft Access or the ACE engine on Windows; `$ak assess` checks bitness and approvals.
- **The original `.mdb` / `.accdb` is never opened or modified.** Extraction runs only against a byte-for-byte verified disposable snapshot, and only after you authorize it.
- `run` and `next` never authorize live Access, ADP, SQL Server, backup restore or network access.
- Validation skills report and stop; nothing is fixed, formatted or deleted without your `ok`.

</details>

## More

- On macOS or Linux, without Access: [docs/OWNER_GUIDE.md](docs/OWNER_GUIDE.md)
- First investigation, step by step: [docs/first-access-mdb-investigation.md](docs/first-access-mdb-investigation.md)
- The modernization pipeline in detail: [plugins/ak/modernize/README.md](plugins/ak/modernize/README.md)
- [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [CHANGELOG.md](CHANGELOG.md)

Licensed under [Apache License 2.0](LICENSE). Copyright 2026 Vo Ta Tuan.
