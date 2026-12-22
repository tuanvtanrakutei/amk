# Changelog

## [2.43.0] - 2026-12-22

`runtime-view` and `report-output` could report success on an incomplete result, and a dialog of the application held a run for its whole timeout (#242, A150). Each defect was reproduced on a synthetic Access 2003 database before the fix, and the fixes were run live on it. PDF output (Access 2007 and later) and linked back ends were not tested.

### Added

- `runtime-view --strip-form NAME` removes the code of one form and still captures it. `--exclude-form NAME` leaves a form unopened. Both can be repeated.
- `report-output --open-form FORM` opens the form a report reads its criteria from, and `--form-value CONTROL=VALUE` fills a control on it. `--max-pages N` asks for fewer pages on purpose.
- `--set-variable NAME=VALUE` (both commands) gives a public variable of the application a value before each form or report opens, for code that reads what sign-in would have set. The record keeps the values, and a name the application does not declare stops the run.
- `ak.py` accepts `--timeout` for `runtime-view`, `report-output` and `export-output`.

### Changed

- **`report-output` exits 1 when pages are missing.** It used to exit 0. Each page turn is confirmed by the report's own page number, `pages_total` and `pages_captured` are recorded, and the silent 50-page limit is gone. Turning pages no longer needs Access to be the active window.
- A dialog ends the run after about ten seconds, and its words are the error. In `runtime-view` only the form that raised it fails and the others go on. No dialog button is pressed.
- `row_count` in `report-output.json` is null when the rows were never read.

### Fixed

- A report was opened, closed and then read, so one that empties its work table on closing had no rows left. It is now opened once and read before it closes.
- A form that shares a report's name was read with the report's controls.
- The cut check of `runtime-view` measured the width only. It now checks the height too, and a form longer than the screen is captured in parts.
- Removed procedures whose section name is not ASCII are listed, and removing the code of a report that has none no longer loses the report from the copy.
- `report-output` and `export-output` stopped with a traceback when the manifest names a front end outside `input/access/`, where `init --source` leaves it.
- The Phase 4 gate printed a runtime route that no command implements. It now names only what satisfies it.

## [2.42.0] - 2026-12-21

Seven defects that a fresh investigation of an Access-only database met (every table local, no linked table, no declared index) are fixed (#239). Each was reproduced on a synthetic fixture before the fix. Live extraction was tested on a synthetic two-table `.mdb`. Linked tables on the live route and ADP were not tested.

### Added

- `ak.py init --languages` now exists on the main CLI, where it was only on `init_app.py`, and it also reaches V2.2 manifests.
- `manifest migrate --write` writes the V2.2 manifest. In place, it keeps `manifest.v2.1.yaml`, and `--output` writes elsewhere. It refuses when no Access database is declared, because the topology would be a guess.
- The managed Access route counts rows. `extract_access.ps1` takes one `Count(*)` per local table and never reads rows. It does not count linked tables and records why. The adapter writes `row-counts.json` and reports `row_count_inventory`. Older extractions stay "not collected".

### Changed

- The Romaji alias is optional in the five phase templates, the output contract and the README template. No tool can generate a reliable reading of a kanji name.
- The investigate skill says that `assess`, `next`, `run` and `phase <n>` are agent verbs, not CLI commands, and lists what each one runs.

### Fixed

- `init`'s V2.1 manifest template wrote `outputs.refresh_policy` and `corpus_policy`, which the V2.1 schema rejected. The template no longer writes them, and the schema accepts them, so older manifests still validate. `acquire plan` and `acquire run` on a V2.1 manifest print what to run instead of a traceback.
- `phase requirements --waive` is recorded in `.ak/waivers.json` and applies to that phase on later calls. The report gains `waivers_accepted`.
- A database whose tables were listed with no linked table now supplies `boundary_inventory`, so the empty inventory is a finding. The same applies to `key_index_inventory` when the tables list no index. Phase 1 was blocked on both.
- Name matching follows Jet: case, width and kana width fold. Auto-numbered aliases `<table>_<n>` resolve to their table, and non-ASCII alias names are read. A name with no base table is still reported missing.

**Not changed:** `export-package` still copies only `tables.json` and `relations.json`, so a zip made from an extraction carries no row counts.

## [2.41.0] - 2026-12-18

Four results of the first measured run on 2.40.0 that were wrong or skipped a step without saying so now say it or are fixed (A149 items 1, 8, 14 and 19), and the manual says how a stage works in a project worktree when the host already put the session in one and the docs folder is outside it (A149 item 18). None has run in a real screen run yet, and the Access relink has not run against real links.

### Added

- The worktree section of the workflow manual (in the parent and coder cards), the `modernize-screen` skill and `stage_brief.py --worktree` say: when the session runs in a worktree its host made (Claude Code: `EnterWorktree`), enter the project worktree before dispatching a coder, and say so in each brief; when the docs folder is outside the worktree, a stage agent writes its documents with the kit's scripts or the shell, or writes a scratch copy the parent moves, and the gates run on the final path; run a `git` command in a shell call of its own (A149 item 18). The brief's JSON reports `docs` and `docs_outside`. Found when a host refused a coder's edits into the project worktree and a planner's write to an untracked docs folder.

- `$ak export-output` and `$ak report-output` take `--backend KEY=FILE`, repeatable, to name the supplied backend a link goes to (A149 item 14). KEY is a linked table's name or the file name its link has; FILE is a supplied file. A spec that names no supplied file exits 2 before Access starts.

### Changed

- The scope's `Outputs` line also lists the exports a form reaches through a procedure it calls by name in another module (A149 item 1). The reading is the one `$ak export-output --list` uses, now shared in `contracts/export_calls.py`. When it finds none, the line says what it searched, names the application's exporting procedures the form does not call, and says that a call it cannot follow (qualified by a module, with arguments, or through `Application.Run`) is not seen, instead of a bare "none".

### Fixed

- Supplied backends that read as one master (the same name but for trailing digits, such as `master.mdb` and `master2003.mdb`) no longer take a link silently: the capture stops with `ambiguous link` and asks for `--backend` (A149 item 14). The copy step logs each relink (`RELINK`) and each link it could not match (`NOLINK`) in `capture-log.txt`, and a supplied-data export that writes 0 rows is reported with a pointer to those lines.
- `screen_record.py --check` passed while a built track's suite result or G4 was "not measured" (A149 item 8). It now exits 1 and names the file it expected: `backend.junit.xml`, `frontend.junit.xml`, `g4.json`. The Stage 4 template and the frontend testing manual name these files. **Compatibility:** a screen whose built track has none of these results now fails `--check` where it passed; a check run between 4a and 4b fails on the missing frontend suite.
- A screen with files in the new layout and an old coding record wrote its coding facts into the old record, which is an archive (A149 item 19). It writes them to `evidence/coding.json` and leaves the old record untouched; `screen_paths.coding_target()` is the one answer for the path tool and `screen_record.py`.

## [2.40.0] - 2026-11-18

A review iteration that reviews only a diff now runs on Sonnet, while the first whole review stays on the reviewer's declared model (A147). A stage checks the stack with `dev_stack.py status --no-warm` before a lint or test command and reports a stopped stack as such, not as failing lint or tests (A119). Neither has run in a real screen run yet.

### Added

- `dev_stack.py status --no-warm` skips only the frontend warm-up and keeps every other check, with the same exit codes (A119). The warm-up can take minutes after a code change; the other checks (every service, the database connection, the backend health path, the frontend under its base path) are quick. Other actions refuse the flag.
- The workflow manual's "Stages, Artifacts And Closing Gates", which every stage card holds, tells a stage to run `status --no-warm` before `{{LINT_CMD}}`, `{{TEST_CMD}}`, `{{FE_LINT_CMD}}` or `{{FE_E2E_TEST_CMD}}`, and on a non-zero exit to report the stack as down with the lines `status` printed, not lint or tests as failed (A119). Neither has run on a real screen yet.

### Changed

- A review iteration that reviews only a diff (a fix round after Stage 5, the owner's change-of-look round) is dispatched with `model: sonnet`; the first, whole review stays on the reviewer's declared model (A147, cost item 5). The rule is in the manual's Loop Handling and in the `modernize-screen` and `review-screen` skills; `stage <stage> end --model sonnet` records which model reviewed. It has not run on a real screen yet.

## [2.39.0] - 2026-11-18

A scope change after screens were built can be recorded: a later record brings an object back with `in scope`, records are read in decision-date order, `$ak decisions --record` turns a hand-written record into evidence, and the registry has a Removed From Scope section (A148). A worktree's backend test database is dropped by `worktree down`, its `node_modules` volume is labelled, and the worktree wording in the manual is clearer (A145; the parent stage card budget is now 38%). `--record` has not yet written a real record.

### Added

- `$ak decisions --record <file>` turns a decision record a person wrote under `input/target-intent/` into evidence (A148). Each row of its `Item` / `Decision` table becomes one TARGET_INTENT item, who and when read from the record's `Decided by` and `Decided on` rows, and the open register item a row names is closed against it; a row for a closed item or a new code writes evidence and closes nothing. It refuses a record that names nobody or no date, an unknown decider, a row without a code, and a record already recorded; `--dry-run` writes nothing, and the record file is never changed. Found when a customer changed scope after screens were built and the decision arrived as a document.
- A record row can say `in scope`: it lifts an earlier `out of scope`, `deferred` or `read-only` of the same object (A148). The records are read in the order of their decision dates (the `Decided on` row, else the date in the file name; a second record of one day, `..._2026-10-02-2.md`, after the first), by one function the wireframes and the workspace inventory share, instead of in file-name order. `templates/target-intent.README.md` lists the words a row may start with.
- The `Screens_Registry.md` template has a `## Removed From Scope` section for a screen that was built or started and then dropped (A148): its row moves there from Active Screens and its folder and code stay. `validate_docs.py` reports a `screen_key` in both tables (HIGH, `registry-removed-and-active`) and a `status when dropped` outside the vocabulary (MEDIUM, `registry-status-unknown`).

### Fixed

- `plan_from_twin.py` read every table with `screen` and `screen_key` columns, so a screen in Removed From Scope or Future Scope could be picked as a twin (A148). It reads the Active Screens table only. `validate_docs.py` read the rows of any table after the Active header with the Active columns, so two rows of another table sharing a status raised a false duplicate-key finding; it checks the Active rows only (A148). Both were found when a customer changed scope after screens were built.

- `dev_stack.py worktree down` also drops the test database of the copy (`test_<copy name>`), which Django's test runner creates in the main stack's database container and `down` left behind (A145 gap 31). It drops that exact name in the same container and the same way as the copy, and says so on its own line (`removed database ...` or `absent`); never a pattern, never another database. A name PostgreSQL would cut at 63 characters is not dropped, because the cut name could be another database; `down` says so and exits 1. With `--db shared` no copy exists, and `down` says nothing about test databases. `--dry-run` prints the command.
- `dev_stack.py worktree up` creates the frontend's `node_modules` volume itself with the `ak.worktree=<slug>` label, before `docker run` would create it without one, so every volume of a worktree can be found by label (A145 gap 32). A volume that already exists is reused and reported as `present`.
- `adr.py`: `registry_screens` kept the Active Screens rows for the `screen` column but returned None for `screen_key` when a heading followed the table, because it reset its column at every heading. It now remembers the column it found, and starts a new table at the first line that is not a row, as `screen_record.find_tables` does.

### Changed

- The permission row of the `PROJECT_CONFIG.md` template for a worktree's containers and database copy states its limits as the limit granted, not as an example (A145 gap 33): containers `<project>-wt-*` and `<project>-wtbe-*`, volumes `<project>-wt-<slug>-*` and `<project>-wtbe-<slug>_*`, and databases ending `_wt_<slug>`, which also covers the copy's test database.
- The workflow manual's section "Another Branch Runs In A Worktree Of Its Own" and parallelism rule 4 are clearer. They name the commands and documents (`dev_stack.py status`, the `PROJECT_CONFIG.md` §14 row, §12 for `WORKTREE_BACKEND_ENV`) and the real arguments of `stage_brief.py --worktree`. They say plainly what a worktree lacks without the copied files, use `worktree e2e`, and give one criterion for `--backend`: use it when the branch changes backend code, which for a screen is when its `be_mode` is not `skip`. Every rule, command and the permission question are as before.
- The `parent` stage card's budget is 38% of its sources, from 37% (`test_stage_cards.py`). The card holds 37.1% after the manual's wording above; the other budgets are unchanged and the cards are regenerated.

## [2.38.0] - 2026-11-17

A screen can name its e2e spec and the paths it owns in two optional registry columns, so Stage 4b runs only the specs a change touches on a project whose screens share one module (A146). It was compared with a real project's own selector on 30 commits and never chose fewer specs; no Stage 4b round has used it yet.

### Added

- `screen_specs.py` reads two optional columns of the registry's Active Screens table, so a project whose screens share one module, or whose spec files are not named after the screen key, can still get a narrow selection (A146). `e2e_spec` is the screen's spec, one repository-relative path; it wins over `FE_E2E_SPEC` for that row, and selection is on when `FE_E2E_SPEC` is set or any row has one. `owns` is a comma-separated list of repository-relative paths the screen owns (`dir/` a folder, otherwise a file); it replaces the module folders as that row's ownership. A path that any row's `owns` covers belongs to the rows whose `owns` cover it and to no one else; the module default of a row without `owns` applies only to paths no `owns` covers. Two rows that own one path are both selected. A path under a module folder that nothing owns (every row of the module declares `owns` and none covers it) is shared code and selects the whole suite.
- For a backend `.py` file owned through `owns`, importers are matched by file, not by module: an importer matches when it imports the file's dotted module path or the tail of it (relative imports, `from pkg import name`, a multi-line name list, `import a.b.c`). An importer owned by another screen adds that screen, one in `FE_E2E_SELECTS_NONE` adds nothing, and any other importer selects the whole suite with the reason. Rows without `owns` keep the module-level check. A backend file that is not Python, owned through `owns`, has no importer check.
- The report says where each screen's spec and ownership came from: new JSON keys `ownSpecFrom` and `ownershipFrom` (and `specFrom`, `ownershipFrom` per selected screen, `via` per path), and a `Sources` line in the text. No existing key is renamed. The `Screens_Registry.md` template has the two columns, and the `FE_E2E_SPEC` row of `PROJECT_CONFIG.md` points to them. A registry with neither column behaves as before.

Proved by tests on invented repositories; not run on a real project yet.

## [2.37.0] - 2026-11-16

The screen run measure (`screen_metrics.py`) records tokens and pauses, and its report tells the minutes of work from the minutes of the run. The first real run showed three holes: a usage limit stopped stages and the pauses were counted as stage time (so "inside stages" was larger than the run), stages that run side by side were summed, and no tokens were recorded (A147, A145 gap 23).

### Added

- `screen_metrics.py stage <name> end --tokens N [--model M]` records one agent's total as the harness reported it when the agent ended (a resumed agent reports a running total, so its last report is the figure). A stage may end more than once in a run (a fix round, a second review iteration): each `end` with `--tokens` is one entry, and the report sums them per stage and counts the entries. `tokens N --who WHO [--model M] [--note T]` records tokens that belong to no stage (the parent's own, a gate-runner's, a fresh agent after a lost one). A stage that ended without a figure is listed as `not recorded` and nothing is estimated. A count that is not a whole number of at least 0 is exit 2, and so is `--tokens` on a `start`.
- `screen_metrics.py pause "REASON" (--from ISO | --since-last) [--to ISO]` records an interval in which nobody worked (a usage limit, a night away, a machine off). `--to` defaults to `--at` or the clock; `--since-last` starts at the last recorded event, so on resuming a stopped run the parent records the gap in one command. An interval that ends before it starts, or starts before the run's first event, is exit 2, and so is `--since-last` on a file with no event. Pauses may overlap; the report uses their union.
- `report` adds, after the three numbers: `minutes of work` (the run's minutes minus the pauses) and the pauses (count, minutes counted once, each with its reason, start and end); `inside stages counted once` (the union of the stage intervals minus the pauses) beside `summed over stages` (the old sum), and each stage's own minutes minus the pauses inside it; the tokens in total, per stage (with model and number of entries), outside stages by `--who`, and `not recorded: <stages>`. `--json` carries these under the new keys `pauses`, `work_minutes`, `stage_minutes` and `tokens`; no existing key is renamed or changed.
- A `run-events.jsonl` written before this has no pause and no token events: the report reads it as it did and says `no pause recorded` and `no tokens recorded`, with no minutes of work and no zero tokens, since "nothing paused" and "nobody said" look alike in the file.
- The parent's Run Measures table (workflow manual, parent card) says to pass `--tokens` and `--model` at `stage <name> end`, to record non-stage tokens with `tokens`, and to record `pause "<reason>" --since-last` first when a stopped run resumes. The section's wording was tightened to make room, with no rule or command dropped.

Proved by tests on invented events (two stage pairs side by side, an overnight pause, a fresh agent after a lost one); not tried on a live run. The parent types each token figure from the agent's usage report and has no source for its own tokens.

## [2.36.1] - 2026-11-13

`worktree up --backend` no longer makes docker create a stray volume, the worktree backend has volumes of its own, and `status` neither hangs nor fails a stack that works. All of it was found on the first run against a real stack, and the worktree backend has now run once for real.

### Fixed

All four were found on the first run against a real stack (A145).

- `dev_stack.py worktree up --backend` mounted a named volume by its compose key (`export_files:/path`), so docker would have created a new empty volume of that name and nothing would have removed it. A volume is now mounted by its resolved name from the top-level `volumes` of the compose config (its `name`, else `<project>_<key>`, an `external` one as it is): the frontend and the e2e runner share the main stack's volumes that way, except the frontend's `node_modules`, which stays the worktree's own. The worktree backend never writes into the main stack's data: each named volume of the backend service becomes `<project>-wtbe-<slug>_<key>`, made empty by `up` (one line says so), removed by `down`, which lists it. A key the config does not declare stops `up` before anything is created, naming the key. `--dry-run` prints every `docker volume create` and `docker volume rm`. `down` now says `absent` or `left` for a volume it could not remove, and exits 1 for one left.
- `status` could wait minutes without a word: the overall wait was also the timeout of every request of the warm-up, and piped output was block-buffered. Each request now times out after 15 s inside the overall deadline, output is line-buffered, and `status` waits 30 s for the backend and the frontend unless `--backend-timeout` or `--frontend-timeout` is given; `up` and `refresh` keep 180 s and 900 s.
- `up` and `status` asked the frontend for `/` where the project serves it under `FE_ROUTE_BASE`; they now check and warm `/<FE_ROUTE_BASE>/`, as the worktree path already did.
- `status` failed a stack that worked. A running container created from an earlier configuration or image is now a warning (`up would replace it`), no longer a failure that blamed an `up` that never ran. A fixed address outside its network's subnet still stops `up` before anything is created; in `plan` and `status` it is a warning, with the container's address from `docker inspect` when it already runs on that network. A service with no container, one stopped with an error, and a failed database, backend or frontend check still fail `status`.

## [2.36.0] - 2026-11-13

A worktree can have a backend and a database copy of its own, and the stage brief prints a worktree's commands, so no dispatch has to rewrite one. Stage 4b runs the end-to-end specs a change selects instead of the whole suite, and the scope names the reports and files a screen produces. The dev stack stops on a fixed address its network cannot hold, and `status` reads every service. A pull request runs fewer CI jobs.

### Added

- `modernize/scripts/stage_brief.py --worktree <slug>` prints a stage's commands for code in that worktree: a `LINT_CMD`, `TEST_CMD`, `FE_LINT_CMD` or `FE_UNIT_TEST_CMD` written as `docker compose ... exec|run <service> <command>` becomes `dev_stack.py worktree exec <slug> --service <service> -- <command>` (carrying `-e`, `-w`, `-u`), and `FE_E2E_TEST_CMD` becomes `dev_stack.py worktree e2e <slug> --`, which takes the spec paths `FE_E2E_SPEC_ARGS` adds. A command it cannot rewrite with certainty (not a compose `exec` or `run` line, a shell pipe, redirect, expansion or glob, an option `worktree exec` cannot carry) is printed as it is, with the reason and a warning that a docker line run as it is reaches the main stack's containers. The script still runs no command: it reads the main checkout from the `.git` files. The workflow manual opens a dispatch for code in a worktree with it, so no dispatch rewrites a command by hand (A145 gap 6). Tested with docker faked: the printed arguments are accepted by `worktree_main`; not run on a real project.
- `dev_stack.py worktree up <branch> --backend` gives a worktree a backend of its own: a container of the backend service's image with the worktree's code mounted, on a free port of `WORKTREE_PORTS`; a copy of the local development database, `<database>_wt_<slug>`, made with `pg_dump` and `pg_restore` in the main stack's database container (`--db shared` uses the main database and runs no migrations; `--fresh-db` copies again); the git-ignored migration files copied from the main checkout and `MIGRATIONS_POLICY`'s steps run in it; and the worktree frontend pointed at it. An environment value of the frontend (or the e2e runner) that names the backend service is rewritten; what the compose file cannot show comes from two optional rows, `WORKTREE_FRONTEND_ENV` and `WORKTREE_BACKEND_ENV` (`NAME=value` with placeholders such as `{backend_port}` and `{main}`). It stops before creating anything when the backend service mounts no code of the checkout, when the frontend cannot be pointed at it, or when the database is external and `--db shared` was not given. `worktree exec <slug> --backend` (or `--service <name>`, with `-e`, `-w`, `-u`) runs a command in it; `worktree down` drops the copy (unless `--keep-database`) and says what it removed and what it left. A new standing permission covers a worktree's containers and database copy. Without `--backend` nothing changes. Tested without docker: no worktree backend has been started by the script yet (A145 gaps 1, 2 and 5).
- `modernize/scripts/screen_specs.py` tells Stage 4b which e2e specs to run, from the paths the screen's branch changed: the screen's own spec always, the specs of the other screens of a module whose folders changed or whose code imports a changed file, and the whole suite when shared code, the runner or an unplaced path changed, with the reason. Three optional `PROJECT_CONFIG.md` rows drive it: `FE_E2E_SPEC` (where a screen's spec is; without it selection is off and the whole suite runs, as before), `FE_E2E_SPEC_ARGS` (`append`, `after --` or `n/a`) and `FE_E2E_SELECTS_NONE` (files that only register a screen). The workflow manual, the tests template, the test-screen skill and the tester agent run the selection in a round and the whole suite once at the code Stage 5 reviews, and again before merge only if code changed after it. Not tried on a real project.
- `modernize/scripts/screen_scope.py` prints an `Outputs` line: the reports a screen's form opens and the files it exports, read from the form's definition in the sealed bundle (`screen_behaviour.opens` / `built_opens` for `DoCmd.OpenReport`, `feed_samples.code_feeds` for `OutputTo`, `TransferText` and `TransferSpreadsheet`). A name built at run time is listed as written in the code. The line reads "not read", with the reason, when `--ak` holds no bundle or the bundle has no definition for the form, and then tells the parent to check the form's code by hand; it never reads "none" for a form it did not read. `--json` carries the same under `scope.outputs`. Only the form's own text is read: a report opened by a module the form calls is not followed. The workflow manual's rule "a report's legacy sample comes before Stage 2" now points at this line (A145 gap 8).

### Changed

- CI runs less on a pull request, and runs the tests on every core. A pull request that changes only documents no test or script reads (`docs/`, the root `README.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `THIRD_PARTY_NOTICES.md`, the backlog and audit-plan files) runs no tests; any other runs them on Linux; one that touches the Access automation, the workflow, the requirements files or `.gitattributes` runs them on Windows too. Every run still compiles the package (now with `modernize/scripts` and `hooks`), runs `validate_structure.py` and checks the stage cards on each operating system, and each job still reports, so a required check is satisfied. The jobs run on self-hosted runners (a Linux container and a Windows machine, set up as `.github/runners/README.md` describes), since a private repository pays for every minute on GitHub's runners; the README says to remove them before the repository goes public. A push to `main` and a run started by hand run the tests on Linux and Windows whatever changed (macOS only when started by hand with `macos` ticked), so a defect only Windows shows, in a change that touched none of those paths, is found on `main` and not on its pull request. The tests run as `pytest -n auto` (`pytest-xdist` is added to `requirements-dev.txt`): one local run on eight cores passed all 3801 tests in 6 minutes 24 seconds. `CONTRIBUTING.md` describes what CI runs.

### Fixed

- `modernize/scripts/stage_brief.py --worktree` read a `<name>` placeholder as a shell redirect, so it kept the backend test command as configured (with the warning that it reaches the main stack) when the config was written as `PROJECT_CONFIG.md`'s own template asks for `TEST_CMD`: `docker compose -f <compose> exec -T <backend service> ./scripts/test.sh <module_path>`. It was found by running the new brief on a real project's config: the lint and e2e commands were rewritten, the test command Stage 4a runs most was not. A whole `<name>` argument (a letter, then letters, digits, `_` or `-`) is now carried into the rewritten command as it is, unquoted, and the `# Worktree` section says to replace it with a value. A real redirect (`>`, `>>`, `2>&1`, `< file`) and a `<` or `>` inside an argument still keep the line unchanged. Tested with docker faked: the printed command with the placeholder replaced is accepted by `worktree_main`.
- `modernize/scripts/dev_stack.py up` stops, before it creates a network or a container, when a service has a fixed address (`ipv4_address`, `ipv6_address`) its network cannot hold: an external network that does not exist (the script used to create it without a subnet, and docker then refused the address with "no configured subnet contains IP address") or one whose subnets do not hold the address. The message names the service, the address, the network and the command to run; no subnet is guessed. `plan` and `status` print the same findings. `status` now also reads the state of every service: one `up` did not create, one stopped with an error, or one running a container of an earlier configuration fails the check, where it used to report a healthy stack after a failed `up` (A145 gap 4). Tested without docker.
- `dev_stack.py schema-diff` runs in a `docker run --rm` of the backend service's image instead of `docker compose run`, so a service with a fixed address no longer stops it, and it reads `PROJECT_CONFIG.md`, the compose file and the override from the main checkout, so `--repo <worktree>` (or a run inside a worktree) measures the worktree's branch. An image not built yet now stops it with "run `dev_stack.py up` first" (compose used to build it) (A145 gap 3). Tested without docker; `--local` on a real git worktree.
- `modernize/scripts/screen_verify.py` run with no result file (no `--parity`, `--rule-tests` or `--canary`) stops with exit 2 and names the files it reads. It used to report every result missing, at HIGH, which read as a verdict on the screen when the command was wrong. The workflow manual now gives G4's arguments, which differ from the other gates' (A145 gap 11).
- The workflow manual's owner review steps give `--repo <worktree>` for `owner_review.py write` when the screen's code is in a worktree. Without it the baselines are read from the repository found from `--docs`, and the page says "fix required" for every picture (A145 gap 12).

## [2.35.0] - 2026-11-11

`$ak export-output` keeps the files an exporting procedure writes, with their rows, and `$ak report-output` now prints reports whose code loads. On a host where VBA reports error 48 or a missing library, check that the Office 11 object library is not registered to another office suite.

### Added

- `$ak export-output` (`scripts/capture_export_output.py` / `.ps1`) keeps the files an exporting procedure writes, which `$ak report-output` does not cover. It reads the procedure's steps out of the acquired code (`DoCmd.DeleteObject acTable`, `OpenQuery`, `RunSQL`, `Execute` with a literal or constant statement, `TransferSpreadsheet` / `TransferText acExport`, `OutputTo` of a table or query, and calls to the application's own procedures, followed once), resolves paths through string constants declared in any module, and replays the steps in order on a disposable copy with warnings off. Each export goes to a file of its own under `input/report-samples/runtime/export-NNN/`, with `<case>-<seq>.rows.json` holding the rows of the exported table or query in the comparator's format. Where the code writes into an existing workbook and a file of that name is supplied under `input/` or with `--template` (`一覧表0.xls` also matches `一覧表.xls`), the copy is written into, so the export replaces its sheet and leaves the other sheets as production does. `--list` prints the exporting procedures without Access or an authorization, so it runs on macOS and Linux too. `--cases` and `--code` work as for `report-output`. Lines the replay leaves out (`MsgBox`, `Shell`, conditions, loops) are listed in `capture-log.txt` and the record. Tested live on Access 2003 with one procedure (a make-table query, then `TransferSpreadsheet` into a workbook with a pivot sheet); `TransferText`, `OutputTo`, `RunSQL`, `Execute` and `--cases` were not run live.
- `scripts/access_copy.ps1`: the copy preparation (start-up form, links, case rows) and the row reading, shared by `report-output` and `export-output`.
- `modernize/scripts/screen_metrics.py` records what happens in a screen's run and prints how automated the run was, as three numbers: the questions put to a person, the minutes from the first event to the last (and the part spent inside stages), and the gates that passed on their first run. The run's parent records one event per command (`stage <name> start|end`, `gate <name> pass|fail`, `question "<text>" --to <who>`, and `begin` for a new run of a screen that already has one) into `run-events.jsonl` in the screen's evidence folder, and `report` (`--json` for data) computes the numbers from the events alone. A measure with nothing recorded says `not measured` and is never guessed; a stage started and not ended is named and its time left out. The workflow manual's new section Run Measures, in the parent's card only, says when each event is recorded. No screen run has recorded its events yet: the numbers have been printed by the script's tests only. The parent records the events, so one it forgets is not counted.

### Fixed

- `$ak report-output` read an empty RecordSource from a report whose module loaded (PowerShell's late binding returns `''` there), so every such run failed with "cannot find the input table or query ''". The RecordSource and the group levels are now read through IDispatch. Tested live on Access 2003 with `--code keep`: the report printed two preview pages and its rows.
- `$ak report-output --code strip`: where `DeleteObject` is cancelled on a report with a module, the module is removed in design view (HasModule off) instead, as `runtime-view` does for forms. Not proven live: on the one file where `DeleteObject` was cancelled, the run then failed on opening the report.
- `$ak report-output` captured the last preview page twice when the caret blinked in the page-number box between two captures. The page comparison now leaves out the navigation bar as well as the title bar.
- `$ak export-output`: a `TransferSpreadsheet` with a sheet range writes into a workbook that already exists, and Access 2003 refuses the range on a new file. With no workbook supplied, the rows are now written to a new file without the range, and the record (`range_dropped`) and the log say so. Access is shown while the steps replay. `OutputTo` still fails through automation on the host it was tested on ("isn't available now"), whatever the format; the record names the failure.
- A VBA line ending in a label whose name ends in `_` (`Resume Exit_`) was read as continued on the next line, so a code feed or export on that next line was lost. A continuation is now ` _` only.

### Documentation

- The investigation backlog is split. `plugins/ak/BACKLOG.md` keeps the 64 entries that still name work to build; the 52 closed ones moved, whole, to `plugins/ak/BACKLOG-ARCHIVE.md`, with the list of closed entries the backlog already kept. No line of any entry was changed. `docs/ROADMAP.md` gives each open entry a stage and records the state of Stage 0.

## [2.34.1] - 2026-11-11

A live extraction keeps each form's whole definition, and `runtime-view` captures every form whole and removes code when VBA does not load. Re-extract workspaces made by the live route before this release.

### Fixed

- `ak runtime-view` captures every form whole. The Access window was set to 1280 x 900 pixels and forms opened at their saved size, so a list, datasheet or continuous form lost its right-hand columns, and a form that minimised itself on opening was captured as an empty window. The Access window is now maximised; a form opened minimised is restored; a form whose controls (or datasheet columns) reach past its window is maximised, or a pop-up widened; and a form still wider than the screen is captured again after the focus moves right, as `form-NNN-2.png` and on, each part's range written to `capture-log.txt` (`PART`). Each form's record carries `width` (visible, extent and covered, in twips), `parts`, `notes` and `cut`: what no part shows is logged `CUT`, printed, and makes the run exit 1, so a cut capture never passes silently. Where the bundle names no control (its form text can stop short), the open form's own controls are read. Run for real in Access 2003 (32-bit) against a synthetic `.mdb`: a 24-column continuous form and a 24-column datasheet came out in two parts each with every column shown, a pop-up whose saved window showed four of its ten columns was widened, and a form a macro minimises on opening was restored.
- `ak runtime-view` removes the forms' code when this host cannot run it. Whether a form had a module was read from the bundle's form text, which can stop before `CodeBehindForm`, so no form looked as if it had code: the VBA probe never ran, nothing was stripped, and every form with code was cancelled on opening. It is now read from the copy (`SaveAsText`), with the opening procedures and the event properties that call code. Stripping loads the cleaned text under a scratch name and swaps it in only once it loaded (a failure no longer deletes the form), also clears event properties that call a function, and falls back to setting `HasModule` off in design view; each form records the route (`strip_route`) or why neither worked (`strip_error`, and `STRIPFAIL` in the log). Forms are reached through IDispatch by name, since some Access installations cannot give PowerShell a Form object's type information (`TYPE_E_CANTLOADLIBRARY`). The record's `code_removed` is now `null` when no form with code was opened, rather than `false`, so `ak report-output --code auto` keeps a report's code only when a form's code was seen to run; a per-database `vba` entry says `loads`, `fails` (with the reason) or `untested`. Run for real in Access 2003 (32-bit) on a synthetic `.mdb` with a form whose code does not compile and a start-up form: VBA was detected as not loading, both forms were stripped through the text route and captured; the design-view route was run separately on a copy and opened both forms.
- `ak runtime-view` copies a front end the manifest names outside `input/access/` (where `init --source` puts it); it stopped with `StopIteration`. Each copy is now checked against its source's SHA-256 before anything opens it.
- A live extraction keeps each form's whole definition. `extract_access.ps1` scrubs every `SaveAsText` export for credentials, and its `UID` key matched inside the `GUID = Begin` block every form carries; the value then ran to the next `;`, which in a form export is the rest of the file or the first `;` in its code. Every form in `ui/forms/inventory.json` ended at `GUID=<REDACTED>` (sections, controls and `CodeBehindForm` gone) and `ui/controls.json` listed no control. A key now has to start a word, and its value stops at a `;`, a line end or a closing quote (an opening quote is kept, so a VBA string literal is still redacted). `tests/test_extract_redaction.py` runs the shipped function on a synthetic form with a multi-line `GUID = Begin` block. Run for real against a synthetic `.mdb` in Access 2003 (32-bit): the bundle's form text matches `SaveAsText` except for the redacted credentials, and its controls are listed. Bundles acquired earlier keep the truncated text until they are acquired again.

## [2.34.0] - 2026-11-10

An export is no weaker than a live extraction for declared relationships, startup options, VBA references and row counts; the catalogues and Phase 2 facts use them; scope decisions and interviews travel in the zip; and an exported split application reaches Phase 1 without renaming anything.

### Added

- `tools/ExportAccessObjects.bas` (exporter 2.34.0) now captures four things it left out, so an export is no weaker than a live extraction for them. `schema/relations.json` carries the declared relationships in the shape `extract_access.ps1` writes (an empty list when none are declared). `schema/project-context.json` carries the startup form, the show-database-window option, conditional-compilation arguments, whether an `AutoExec` macro exists, and the VBA references (name, GUID, version, full path, built-in and broken flags). `schema/row-counts.json` carries one `Count(*)` per table and never reads row data; linked tables are counted only when the exporter is run with `True` as its second argument, which defaults off, and are otherwise listed as not counted. Each item that fails is recorded under `skipped=` and never stops the run; the manifest also prints `relations=`, `vba_references=`, `row_counts=` and `linked_row_counts=`. Run for real against a synthetic database in Access 2003 (32-bit) through `LoadFromText` and `Application.Run`.
- The imported-sources adapter routes the three files into the bundle: `databases/declared-relationships.json` (one row per field pair, `from` the referencing column, `to` the referenced one), `databases/project-context.json` and `databases/row-counts.json`. `schema/relations.json` was written by both routes and read by neither, so the data catalogue and the Phase 1 entity diagram saw no declared relationship even when the database declared some. A counted table now reports the `row_count_inventory` capability, which the evidence classes read as `DATA_STATE`.
- The live extraction route loads declared relationships too. `extract_access.ps1` wrote `schema/relations.json` and the managed adapter never read it, so a live bundle always reported that no relationship was declared. The extraction result now carries the same list under `relations` (declared in `access-extraction.schema.json`, present only when the DAO tier read the whole `Relations` collection), and both adapters build the rows of `databases/declared-relationships.json` with one shared function (`adapters/declared_relationships.py`). Both routes now report the capability `declared_relationship_inventory` (evidence class `SCHEMA`) whenever the relationships were read, an empty list included, since "read, none declared" is an answer. Run for real against a synthetic two-table `.mdb` with one relationship in Access 2003 (32-bit): the managed bundle holds the relationship.
- The catalogues read the new bundle files. The data catalogue's table list has a `Rows at export` column: the table's `Count(*)` when the export ran, `**empty**` for zero, `_not counted_` for a table the exporter saw and did not count (a linked table, by default) and `_not collected_` where no count was taken for that database; the legend says a count is DATA_STATE, which corroborates usage and never establishes a meaning. The screen catalogue opens with `## Entry points` (each database's startup form, whether an `AutoExec` macro exists, the database-window option) and marks the startup form in the list of objects nothing references. The logic catalogue lists `## VBA references` with the broken ones counted and marked. A bundle made before this release says `_not collected_` rather than "none".
- The Phase 2 `screens` facts block (`$ak facts`) takes a declared startup form as the navigation map's entry point when it is a screen of the model, and lists what each database opens on its own. A bundle without a project context produces the block exactly as before.
- The managed route routes the extraction's `project_context` (startup options, AutoExec presence, VBA references) into `databases/project-context.json`, which it always had and dropped, so the catalogues show entry points and references for a live extraction too.
- `ak export-package` writes `schema/project-context.json` from the extraction receipt, so the zip carries startup options and (when the Access host tier ran) the references. It still takes no row counts, and says so.
- Every generated document says who reads it (`Audience: person`, `record` or `bridge`, as `references/technical-writing.md` defines them). Added to the meanings and glossary files and the standing-policy draft (bridge), the wireframes page, the boundary-map and end-to-end-trace templates, the UI sign-off sheet and a screen's Final Acceptance page (person, as a visible line under the title), the imported Q&A pages and answers (record, below the property block so the interview checker still reads the properties), the dispositions record, the suite triage and the validate-docs report (record). `tests/test_audience_lines.py` fails for any module that builds a Markdown heading or an HTML `<h1>` without the line, unless it is listed with the reason it writes no document a reader opens.
- A package carries scope decisions. `target-intent/` is a package container (kind `document`, role `decision`): `ak export-package --extras` includes it, and `init --source` lifts it into `input/target-intent/` under the same digest checks and refusals as `interviews/`, where it counts as TARGET_INTENT evidence. A hand-over to an owner who never had the workspace no longer reopens the decisions already taken. The import does not count a `decision` member as a business document (`document_inventory`), so a package holding only decisions does not satisfy DOCUMENT.

### Changed

- The `ExportAccessObjects` entry point takes an optional second argument, `CountLinkedRows` (default `False`). Existing calls with one argument behave as before and now also write the three files.

### Fixed

- An exported split application reaches Phase 1 without renaming anything. `init` named a package's artifact after its folder (`X-export/` became `X_EXPORT`), while the import records the package's tables under the manifest's logical-id prefix (`X`); the declared backend therefore never counted as read and Phase 1 stayed BLOCKED on `backend_authority_declared`. `init` now takes the artifact id from the prefix when the package's manifest uses exactly one plain prefix that no other artifact already has, and keeps the folder name otherwise. A workspace initialised earlier keeps its ids: rename the artifact in `manifest.yaml` to the prefix, or run `init` again.
- A package's `interviews/` no longer counts as DOCUMENT evidence. Its members were declared `document`/`documentation`, so the import reported `document_inventory` for a package holding only interview records, and DOCUMENT read as present with no business document anywhere. They are now declared role `interview`, and the import skips `interviews/` and `target-intent/` members when it decides `document_inventory`, by role and by folder, so a package built with 2.33 is read the same way. Interview records still count as INTERVIEW once `init` lifts them.

## [2.33.1] - 2026-11-06

A package carries interview records, and the PDF reader's minimum version now includes three security fixes.

### Added

- A verified export package can now carry interview records. `interviews/` is a package container (declared as `document`, role `documentation`: the manifest schema and adapter have no `interview` kind, and the evidence class comes from the folder it is lifted into, not from the kind), so `import-sources` accepts it without `--allow-unclassified`. `init --source` lifts it into `input/interviews/` under the same digest check and refusals as the other evidence folders, where it counts as INTERVIEW evidence, and `export-package --extras` adds it to the zip. Interview records can hold personal remarks, so a zip that carries them is as sensitive as the database. A package without `interviews/` is unchanged. Before this, an `interviews/` folder in a package was refused as unclassified.

### Security

- `requirements-documents.txt` raises `pypdf` to `>=6.21.4,<7`. 6.21.4 limits the page attributes copied while flattening, detects the end of file when reading a standard xref table trailer, and fixes loop detection when cloning a dictionary object: a malformed PDF could exhaust time or memory. The reader is optional; an installation that already has an older `pypdf` keeps it until upgraded.

### Changed

- `requirements-dev.txt` raises `pytest` to `>=9.2.0,<10` (development only).

## [2.33.0] - 2026-11-06

The owner works through skill commands and the agent runs the scripts. Five command-line steps an owner used to type or work around are now inferred or enforced, one command turns an Access database into the hand-over zip, the hand-over to the modernize repository after Phase 5 no longer needs a manual sync, and the owner review page states each fact once.

### Documentation

- `docs/OWNER_GUIDE.md` is rewritten around what the owner says: one table of steps with the Claude Code form (`/ak:investigate ...`, `/ak:<skill>`), the Codex form (`$ak ...`) and the plain sentence, a table of what each stop asks and how to answer it, a one-time setup box, and a section for the Windows colleague. Shell lines, the zip layout and the manifest details moved to a reference section at the end. The README quick start shows the same two forms and `/ak:owner-review` before the bootstrap.
- `agent-compatibility.md` says how each agent names a skill, counts thirteen skills, and notes that `owner-review` has no `agents/openai.yaml`. `$ak <word>` is matched from the `investigate` description, not a registered name.
- `access-extraction-guide.md`: the stale-links table is whole again (a row had slipped below a paragraph) and no longer quotes one application's counts; the package sections lead with the skill request. `input-preconditions.md`: the waiver command had a literal `\n` in it, the split-application roles are set by the agent, and `phase requirements` is described as naming the missing part. `modernize/README.md` stops telling the reader that `PROJECT_CONFIG.md` is authored by hand and points at `next`, not `run`.

### Changed

- The five phase templates carry a short pointer to the writing rules (18 lines each, was 37) instead of a full copy of them; the rules stay in `references/technical-writing.md`. The text the tests pin is unchanged.
- `investigate` skill: states the three spellings of one request, says to fill in what the user left out (workspace folder, English name, exporter id and version from `export-manifest.txt`, zip name) and ask only for the source database; asks the user once for `role:` of a split application and writes it itself; runs the four refresh commands when files are added; records the Phase 4 waiver only when the user says the files no longer exist; ends the investigation by naming `/ak:owner-review`. The description now matches the owner and Windows-colleague requests. The stale `sources/` path is `input/`.
- `modernize-screen` skill offers to run `bootstrap-project` when the project has no `PROJECT_CONFIG.md` instead of asking for a path, and its description says an application id belongs to `investigate`. `bootstrap-project` lists `/ak:bootstrap-project` among its examples.
- `ak.py init` no longer needs `--root` or `--name-en`. The workspace is `<current directory>/<APP_ID>` and the English name is the app id; the command prints the defaults it used. Every earlier invocation behaves as before.
- `ak.py import-sources` reads the producer and its version from the `exporter_version=` line of the export's `export-manifest.txt`, takes the logical-id prefix from the source folder's name, and a bare `--zip` writes `<prefix>-export.zip` beside the folder. A source with no such line fails naming `--producer-id` or `--producer-version`. Explicit flags win.
- `phase requirements --waive` records who answers for the waiver: `--by <name>`, default `git config user.name`, then the OS user. The report's `waived` entries gain a `by` field.
- `preflight` prints the two commands that create a workspace-local virtual environment when the interpreter refuses `pip install` (PEP 668, `EXTERNALLY-MANAGED`); it installs nothing.

### Fixed

- `owner-review` shipped without `agents/openai.yaml`. `validate_structure.py` now requires one for every skill.
- The owner review page printed its Facts section (section 5) a second time after the answer block, because `screen_record.py --only accept --write` added its own copy; it now skips a page that already has section 5. Section 5 no longer repeats the "Decisions you accept with the screen" table, and section 4 says it lists the `difference` rows of section 2.
- The UI sheet's footer asked the owner to reply `accepted`; it now points to the `FINAL` line of the owner review page (`accept` or `changes: <list>`).
- The decisions page cut 33 of 60 decision cells on a real project; the limits for the "About", "What the replacement does" and note cells are raised so a decision is readable without opening its evidence.
- The error for a missing or duplicated decision queue names the folder, not an absolute path.
- `validate_phase_conformance.py` prints how many apparatus checks failed next to PASS, so a stale errata page no longer passes silently.

### Added

- `ak export-package --database <mdb> --app-id <id> --authorize access_snapshot_extract` (Windows) turns a database into the verified hand-over `.zip` in one step. It runs the existing extraction against a hash-verified disposable copy, packs the standard layout with the producer manifest and `source_database` recorded, and removes everything but the zip. It refuses without the authorization and off Windows, and reports which Access tier ran and what the zip lacks (no `ui/controls.json`, documents, screenshots or samples). Verified for real against a synthetic `.mdb` on Access 2003 (DAO and host tier), then `init --source` and `acquire run` gave a VALID bundle. The `investigate` skill gains the `export-package` word.
- `modernize/scripts/handover.py`: the hand-over after Phase 5 without typing. It finds the modernize project beside the workspace (a `PROJECT_CONFIG.md` whose `SUBSYSTEM_CODE` is the app id, or `--repo` once, remembered in `.ak/modernize-project.json`), checks the `KIT_VERSION` floor, and runs `sync_extraction.py` into `AK_RUN_DIR`. Dry run unless `--apply`; never commits or edits the project's documents; refuses on two candidate projects, an older install, or a copied file a person edited; no project is a quiet no-op. The `investigate` skill's hand-over step calls it.
- `$ak changes` writes `{APP}_Changes.md`, the change digest: one row per phase-document claim that was added, changed or removed since a person last accepted the documents (`--accept` records the current state), with the item codes and evidence ids it rests on. People review that page instead of rereading 500 to 850 lines.
- `translation_parity` (conformance, WARN): a VI or JA phase document is compared with the EN one beside it for headings, table rows, ids and the `Audience:` line.
- The three catalogues and the references page declare `Audience: record`.
- Owner review: `write --legacy STATE=PNG` pairs a legacy screenshot with a state of the new screen, and section 3 shows them side by side in one table; the pairing is kept in the screen's assets folder, so `check` agrees. Unpaired screenshots keep their own list, labelled by file name.
- A catalogue with open cells says at the top how many still read `_needs DOCUMENT_` or `_needs INTERVIEW_`, and points to `$ak meanings`.
- Conformance warns (`filler_words`, `dash_joins`) on the words the writing guide's rule 8 bans and on a dash that joins two ideas (rule 12).
- An owner answers every line of the owner review page with `accept` or `change: <text>` (an erratum may be `reject`); `ok`, `agree`, `disagree` and `changes:` still read.

## [2.32.0] - 2026-11-06

An owner on macOS or Linux can work the whole pipeline except reading a live Access database.

### Fixed

- `phase requirements` names what a blocked Phase 4 is still missing. `trigger_effect_output_trace` needs sample inputs, sample outputs and a traceability-matrix row; the report listed every route that could produce it and printed the Access exporter's commands under the samples route, so an owner who already held every sample was sent to a machine with Access. It now keeps only the routes that close what is missing (`parts_missing` says which), prints where to copy files or how Phase 3 seeds the matrix, and ends with the command that checks again. Each supply item also carries its `capability`.
- The hooks started `python`, which a macOS or Linux machine often does not have, so the session summary and the Stop check silently never ran. They start `python3` when it works and `python` otherwise.
- `preflight.py` on a machine that is not Windows reports `runtime_status: NOT_APPLICABLE` and tells the owner to use an export from a Windows host, instead of asking for a smoke test that cannot pass there.
- `acquire plan` no longer says an export package cannot reach Phase 1. A package carrying `schema/tables.json`, which `ExportAccessObjects.bas` writes, now lists `access_schema_inventory`, `field_inventory` and `key_index_inventory` as content-dependent, so the `if_content_present` outlook shows what acquisition really yields (the adapter already routed those inventories out of the file). `acquisition-modes.md` said the opposite and is corrected. `guaranteed` is unchanged: none of them is promised from a manifest.

### Changed

- CI runs the suite on macOS as well as Windows and Linux. The README and CONTRIBUTING say which steps need Windows and give the macOS/Linux setup.

### Documentation

- New `docs/OWNER_GUIDE.md` for an owner on macOS or Linux without Access: the two ways in (a zip from `import-sources --zip`, or an `input/` folder with `init --adopt-existing`, and what each verifies), the exact zip layout, what an export lacks, install lines, which steps need Windows, and what was and was not verified on macOS or Linux. The README links it from the quick start and drops its two overlapping OS notes.
- README: `/ak:owner-review` in the skill table; `import-sources`, `init`, `acquire`, `report-output`, `register`, `qa-import` and `migrate-workspace` rows say what the code does today.
- The modernize README counts twelve skills and lists `owner-review`, the agents, the three hooks and the main scripts, which it had stopped at four.
- `first-access-mdb-investigation.md` uses the `input/` / `output/` / `.ak/` layout (it still described `sources/`, `extracted/`, `outputs/` and named a real application); `fact-derivation.md` gives the `.ak/extracted/` path.
- Phase 4 stays BLOCKED without a sample input file, a sample output file and a traceability row (`trigger_effect_output_trace`, A63); `input-preconditions.md`, `evidence-classes.yaml` (comment only), `recommended-optional-evidence.md` and the owner guide now say so and give the recorded waiver. Stale `sources/...` paths in those two files are `input/...`; `input.README.md` no longer promises an `_EvidenceRequest.md` nothing generates.
- `access-extraction-guide.md`, `input-preconditions.md` and `input.README.md` list every folder `import-sources` recognizes (`ui/`, `reports-out/`, `sql/`, `export-manifest.txt`), send `ui/controls.json` through the package instead of `screenshots/`, and drop an application's table counts and a backlog id from the extraction guide.

### Added

- A verified export package now delivers samples, screenshots, documents and outbound samples as evidence. `init --source` copies the package's `documents/`, `screenshots/`, `samples/` and `report-samples/` into the matching `input/` folders after checking each file against the manifest digest (a mismatch or undeclared file stops `init`), so a package-only owner can supply SAMPLE_DATA, OUTPUT_SAMPLE, SCREENSHOT and DOCUMENT evidence. `report-samples/` is accepted as a package container (declared as `sample`); `reports-out/` keeps meaning the exporter's own report-output capture. No contract changes: evidence is still read from `input/`.

- `init` marks each package `role: unknown` and the topology `split_file` when `input/` holds two or more packages, as it does for two `.mdb` files, and the manifest header says how to set the roles. An `import-source-manifest.yaml` at the root of `input/` itself now stops `init` with the fix (put the package in its own folder) instead of being skipped while its files were read as loose ones.
- One path from a Windows export to an owner on any operating system. `ak.py import-sources --zip <FILE>` writes the export and its `import-source-manifest.yaml` as a single deterministic zip, and `ak.py init --source <zip or folder>` unpacks a package that carries the manifest into its own folder under `input/` and declares it as one `format: directory` artifact, so the adapter verifies it (`HASH_MISMATCH`, `UNDECLARED_PACKAGE_MEMBER`). Before, `init` read the files of such a package one by one and skipped the manifest, so nothing verified them. A zip or folder without the manifest is read as loose files, as before. `access-extraction-guide.md`, `input-preconditions.md` and the README say how to make and receive the package and what it lacks compared with a live extraction (no declared relationships, no freshness check without the database).

## [2.31.2] - 2026-11-05

Backlog entry A144: **migrations are committed by default.** `MIGRATIONS_POLICY` gains `per-environment` for a project whose migration files are git-ignored and generated on each environment; `owned` is the default and means the migration is committed with the model change.

### Added

- `dev_stack.py schema-diff [--base REF] [--local]`: the schema operations `HEAD` makes against its merge base with `REF`, for a `per-environment` project. It generates the merge base's migrations in a temporary copy, copies them into a temporary copy of `HEAD`'s backend and prints `makemigrations --check --dry-run -v 3` there. Exit 0 no change, 3 the operations are printed, 2 could not run. It never writes into the project's backend folders.
- `MIGRATIONS_POLICY: per-environment` in `PROJECT_CONFIG.md` §3.

### Changed

- `dev_stack.py up` runs the migration steps of `MIGRATIONS_POLICY` (read from `PROJECT_CONFIG.md`, `--config` to name it): `owned` runs `migrate`, then `makemigrations --check`, and reports a model change with no committed migration (exit 1) without generating one; `per-environment` runs `makemigrations`, then `migrate`; `external` runs `migrate` only. It ran `makemigrations` on every project before. `plan` prints the steps.
- `BACKEND_CODING.md` §3 and the backend coder: under `owned`, run `makemigrations` after a model change, commit the file with the screen, and never edit an applied migration. `BACKEND_TESTING.md` §Pre-Check: an empty `makemigrations --check --dry-run` closes Stage 3a and is rerun at review.
- The code review templates and the reviewer check the migration against the models under `owned`, and record the `schema-diff` output under `per-environment`. `ARCHITECTURE.md`, `Coding_Records_README.md`, `DOCS_README.md`, the modernize README and the bootstrap and dev-stack skills describe the three values; bootstrap proposes `per-environment` only when `.gitignore` excludes migration files.

## [2.31.1] - 2026-11-05

Backlog entry A142: **the owner-review round after acceptance can be repeated.** The first screen run on 2.31.0 needed a second owner round, and the page, its check and its decisions each got in the way.

### Fixed

- `owner_review.py write --force` leaves FINAL blank on the new round and keeps the earlier answer under `rounds` in `owner-review.json`. The owner had edited the prefilled answer and kept its old text, which `read` refused.
- `owner_review.py check` passes on a finished screen. It leaves out the acceptance block `screen_record.py --only accept --write` puts into the page, and `write --legacy` now links the copy in `assets/`, as `check` does.
- `screen_record.py --only accept` reads a review finding as closed when its status cell starts with `closed` (or `resolved`, `fixed`, `done`), so a note after the word no longer keeps it open.
- The manuals, templates and tester agent say `proposedDifference` for a parity difference waiting for the owner, as the 2.31.0 scripts read it. They said `approvedDifference`.

### Added

- `adr.py cites --id D-...` lists every line of the screen folder that names a decision. `owner_review.py read` prints the list for each decision answered `change:`, so the change batch edits every section that restates it.
- `adr.py supersede` and `errata.py supersede`: state `superseded` with `superseded_by`. The owner page leaves a superseded entry out, and `errata.py apply` never applies one.
- `validate_docs.py` reports `config-section-missing`: a section of the template `PROJECT_CONFIG.md` that an upgraded project lacks, such as Standing Permissions.

### Changed

- The G4 command in the test skill passes `--fail-on HIGH`: only a HIGH blocks, and LOW findings alone no longer exit 1.
- The parent passes `--base` and `--ak` to every `screen_record.py --write --only coding` run.
- A screen that owns a report has its legacy output sample captured after Stage 1, before the planner, instead of after a G2 HIGH.

Backlog entry A143: **another branch runs in a worktree of its own, not in a branch switch of the shared checkout.** Two sessions that shared one checkout switched its branch under each other; a plain `git worktree add` then had no ignored `.env` files and a cold dev server.

### Added

- `dev_stack.py worktree up <branch> [--name SLUG] [--from REF]`, `exec <slug> -- <command>`, `e2e <slug> [-- args]` and `down <slug> [--keep-worktree] [--force]`. `up` adds the worktree under `.claude/worktrees/<slug>`, copies the files `WORKTREE_COPY_FILES` lists, and starts a frontend container of its own on a free port of `WORKTREE_PORTS` (default 3100-3299), with `node_modules` in a Docker volume and a shared pnpm store, then warms it with `warm_page`. The image, networks, environment, command and mounts come from the frontend service in `docker compose config`; `e2e` repeats the service `FE_E2E_TEST_CMD` names, pointed at the worktree's container. `--dry-run` prints the commands. The main checkout's branch is never switched.
- Optional `PROJECT_CONFIG.md` §12 keys `WORKTREE_COPY_FILES` and `WORKTREE_PORTS`.

### Changed

- `MASTER_WORKFLOW.md` (§Another Branch Runs In A Worktree Of Its Own, Multi-Screen Batch), the modernize-screen and dev-stack skills, the batch envelope's instructions and `roles.json`: work on another branch goes through `dev_stack.py worktree`, never a branch switch of the shared checkout.
- A fix round after Stage 4 reruns the screen's own suites and spec and the cases the fix touches; the whole end-to-end suite runs once, after the last fix round and before Stage 5 (`MASTER_WORKFLOW.md` Stage 4b, the test-screen skill, `FRONTEND_TESTING.md`).
- `CONTRIBUTING.md` and a new `CLAUDE.md` state the kit repository's test scope: a small change runs its own test files, `build_stage_cards.py --check` and `validate_structure.py`; the full suite is for a release or a change across many scripts, and CI runs it on every PR.

## [2.31.0] - 2026-11-04

Backlog entries A137 to A141: **the owner decides once per screen, each screen has one folder, and a screen run waits less.** Two measured runs on a live project drove it. On the first, the owner was asked six question sets mid-run and answered the UI sign-off without opening it. On the second, the owner took the default of every question that had one. A simple twin list screen took 77 minutes, 55 of them agent time spent strictly in sequence.

### Changed

- **One owner review per screen, after Stage 5 (A137).** No owner question during a stage. A question becomes a decision a stage records as a default, and the work goes on. Stage 6 and the mid-run UI sign-off are gone.
  - `owner_review.py write` writes one page per screen. It opens with the screen's Phase 4 workflows (their diagram, steps and rules), then the recommendation, the decisions, each state's picture beside the legacy one, the differences from the legacy, the facts, and the corrections to the extraction.
  - The owner answers in the page. `read` records each answer where it lives, and refuses a page that changed after it was written. `check` reports a stale page.
  - A parity difference waits as `proposedDifference`: the case is `differs-proposed`, the verdict `PARITY PENDING`, and G4 gives a MEDIUM that names the decision. `read` sets `approvedDifference` when the owner accepts.
  - `Review_Queue` lists the screens waiting for their owner review.
- **One folder per screen (A140).** A new screen lives in `screens/<screen_key>/`, its files named for what they do: `contract.md`, `tests.md`, `evidence/`, `code-review.md`, `owner-review.md`, `assets/`.
  - `screen_paths.py` resolves every artifact in either layout, and every script and hook uses it. A screen verified earlier keeps its stage-folder files.
  - The coding record is gone: its facts are `evidence/coding.json`. A deviation is a decision, and a deferred item is an issue.
  - `Bug_Reports`, `Final_Acceptance` and the plan refresh of 2.30.1 are gone. The contract holds no implementation status.
  - `template_sync.py` picks the README set by layout, and `validate_docs.py` accepts either layout.
- **One decision register (A138).** `decisions/register.json` sits beside the ADRs. It holds every decision of the modernization: defaults, accepted differences, deviations and design choices. `adr.py record` and `answer` write it, and `index` and `check` read it. An accepted parity difference no longer writes a `wont_fix` issue row.
- **Errata back to the extraction (A139).** A stage that measures a legacy fact contradicting the extraction runs `errata.py record`. The owner agrees in the owner review.
  - `errata.py apply` patches the extraction's registers by script, through their own writers with a backup (an added evidence item, a closed question), then rebuilds the generated blocks and runs conformance. No model reads the phase documents.
  - Pre-flight warns on accepted rows not yet applied.
- **A screen run waits less (A141).**
  - 4a and 4b run side by side, 4a's suites under the stack lock, and the legacy half of parity may start at G2.
  - 4b runs the screen's own spec twice and the whole suite once; the suite ran four times before.
  - The reviewer reads results the stamp calls current instead of rerunning the suites.
  - `stage_brief.py` opens every dispatch with the plugin's path (agents' shells lack `CLAUDE_PLUGIN_ROOT`), the registry row, every config value the stage's card uses, and the evidence tier.
  - `plan_from_twin.py` drafts a twin's contract from its verified twin, and G2 fails while the draft marker stays.
- `collect_batch.py` lists the decision and errata records a group returns. The steps after a group are Stage 5 and the owner review.

### Fixed

- `validate_docs` no longer reports a resolved issue row that cites a plugin script as a stale anchor.

### Not done

These are written in `BACKLOG.md`:
- a generated case list for `tests.md`;
- a script that moves an existing screen into the new layout;
- the registry, issue log and dependencies as JSON;
- cutting the stage cards, the largest token cost left: the review card is 60% of the manuals.

## [2.30.1] - 2026-11-02

Backlog entries A134, A135 and A136: **what checking a live project against 2.30.0 and the second screen run on it found.** The run kept the review cost of the run before it (one review iteration, a review file under 20 KB). Read against the code, part of its 46-gap log was real, and part was agents passing a flag a script does not take.

### Changed

- **Test evidence that knows when the code moved.** The tester runs `screen_record.py --stamp` right after the suites: it records the commit at HEAD and the content hash of every uncommitted file outside the docs folder and `.ak`. The results block then says whether the code under `BACKEND_ROOT` and `FRONTEND_ROOT` has changed since the run, and the screen's recommendation becomes `test rerun required`. A project with no stamp sees no change.
- **A plan that still reads as if nothing were built fails the check.** `screen_record.py --check` exits 1 while a mapping row of the screen plan is `planned` and the code is written. The manual makes refreshing the plan a step after 4a, 4b and every fix round.
- **A screen's API path is its English name.** Bootstrap read `url_segment` from `screen_key`, which for a Japanese object name is its Phase 2 row id (`screen-F003`), while `fe_route` used the English name from the screen catalogue. The seeder now reads the catalogue's `English (proposed)` column and uses it for both, in the `screen_key` case; a duplicate or missing name falls back and is flagged. `validate_docs` reports a row-id `url_segment` as LOW.
- `screen_canary.py --spec FILE` takes the break from a UTF-8 JSON file (Japanese text on a Windows command line is mangled), and a repeated `screen_verify.py --canary` keeps every file.
- Manual and template notes: resume a stage agent a usage limit stopped rather than start over, `dev_stack refresh` before the reviewer's e2e rerun, keep line endings, run `repo_hygiene.py` at pre-flight so `.ak/` is ignored, changelog rows under two concurrent coders, grep the config keys instead of skimming, create the test instruction from its template.

### Fixed

- **`validate_docs` reported the plugin's own manuals and the extraction's documents as dangling** (37 findings on a live project, one real). `--plugin-dir` now defaults to the plugin the script belongs to and accepts the plugin root or its `modernize` folder; without `--ak` or `AK_RUN_DIR` it reads the project's own `AK_RUN_DIR` row; `--source-dir` is documented as the repository root.
- `template_sync --thin` left `# {{PROJECT_NAME}} Documentation` as the docs README's title. A thin copy keeps the project's own title.
- `screen_record.py --write` and `--check` without `--base` replaced or mis-judged the files block; they now read the base the block was written with.
- Dependency bumps already on `main`: `pymupdf` 2.x and `pypdf` 6.21.1 or later.

### Proposed, not built

A133 (one folder per screen), A137 (one owner review per screen after Stage 5) and A138 (JSON for the three tables a script parses) are written in `BACKLOG.md`.

## [2.30.0] - 2026-10-29

One pull request (#160), one backlog entry (A132): **the gaps the first real screen run on 2.29.0 found.** A live project's second list screen went through every stage with per-stage agents in one review iteration and one UI sign-off round, where the previous screen took eleven review iterations; the run logged 53 gaps with what each cost. This release closes the costly groups.

### Changed

- **Stage cards fit one read.** Orchestration left the stage cards, each card now carries its stage's README template, and a card over 55,000 bytes is written in parts split at block boundaries (part 1 names them). Nothing is truncated and nothing is read twice; the card totals barely changed.
- **Look questions before frontend coding.** Screen plans carry them in section 4.7 Look (default, source, decided by), and the parent asks them once after G2. On the measured run this is what left the review with no look finding.
- **UI sign-off evidence that survives and is checked.** `screen_ui_sheet.py --record` writes `ui-signoff.json` with a sha256 per accepted state, the sheet goes to `.ak/ui-signoff/` (a test rerun used to wipe it), and `screen_record.py` checks the committed baselines against the accepted hashes. Playwright platform suffixes are stripped from state names.
- **One flag name.** `--docs`/`--docs-dir` and `--ak`/`--queue` are accepted everywhere; a relative extraction folder resolves from the repository root; `validate_docs --ak`; `screen_verify --fail-on`; `screen_rule_tests --tests` takes several paths; `screen_rule_ids` reads the register from `AK_RUN_DIR`.
- **A parity difference is the owner's to accept**, recorded with name and date, with a `wont_fix` traceability row (update gate 5).
- One writer per file (stage agents return index and registry rows; the parent writes them), one severity vocabulary, the shared 401 sign-in redirect kept by every screen, error-state recovery in the review checklist.

### Fixed

- A `$` followed by a digit in a skill body was replaced by the skill's arguments (`$0.15` rendered as the arguments followed by `.15`); a test now forbids it.
- The `SessionStart` and `Stop` hooks searched one level below every parent folder, so a `PROJECT_CONFIG.md` beside any parent made every session under that tree report another project. They now stop at the top of the git repository.

## [2.29.0] - 2026-10-28

One pull request (#158), two backlog entries. **A release can no longer ship with its versions disagreeing or its calibration never run, and the skills a user has installed are offered where they help.**

### Added

- **Release check** (A130). `plugins/ak/scripts/check_release.py` stops a release when the version differs in any of the eight places it is written, and when the three tests that calibrate the phase contract against the reference set do not run and pass. Those tests read customer documents, so they skip on every pull request; the release is where they must pass (`AK_REFERENCE_SET`, or `--skip-reference "<reason>"`, which is printed). `CONTRIBUTING.md` §Releases makes it the step before tagging. Found while preparing 2.28.0: a stray edit had turned the investigate skill's heading back to the previous version.
- **Optional skills at their steps** (A131). Each skill names the installed skill that helps at its step, never a dependency: `design:accessibility-review` before UI sign-off, `engineering:code-review` and `security-review` as a review pre-pass, `design:design-system` for `UI-DESIGN.md`, a stakeholder digest and diagrams for the owner, data profiling in Phase 1, synthesis of interview answers.

### Changed

- New pattern and design documents are created in `DOCS_DIR`, beside the documents that cite them, not at the repository root; an existing one stays where it is (A130).
- The JSON-escape test runs only for modules that escape JSON and asserts there is one; a pull request now shows exactly three skips, each saying how to run it (A130).

## [2.28.0] - 2026-10-28

One pull request (#156), ten backlog entries (A120-A129) from an independent review of the pipeline after the five phases. **Each stage reads only its part of the manuals, on the model that suits it; measured facts and the owner's decisions are generated, not retyped; a multi-screen batch is planned, checked and run by code.**

### Modernize

- **Stage cards and per-stage agents** (A120). The manuals carry stage markers and `build_stage_cards.py` generates one card per stage, so a stage agent reads 11-73% of the manuals instead of all of them. `agents/`: planner and reviewer on opus, backend-coder, frontend-coder and tester on sonnet, gate-runner on haiku; a stage that fails the same gate twice is re-dispatched once on opus.
- **Visual baseline and UI sign-off** (A121). Stage 4b screenshots every visible state in the e2e container; `screen_ui_sheet.py` builds a page of accepted against candidate pictures, and the user signs the look off once per round before Stage 5. UI rounds are not review iterations; the review file holds the current state and history moves to `{screen}.history.md`.
- **The stack before the run, and two hooks** (A122). `dev_stack.py` warms the frontend by walking its imports and gains `refresh`. A `SessionStart` hook prints a short project summary (nothing outside a modernization project); a `Stop` hook asks for one more turn when a changed registry, issue log or screen plan fails its script.
- **Measured facts generated into the records** (A123). `screen_record.py` writes statuses, test results, rule coverage, G4, canaries, parity and decisions between `ak:facts` markers and reports stale blocks; Stage 6 is a generated page with a computed recommendation plus the user's decision.
- **A multi-screen batch by code** (A125). `plan_batch.py` (partition, held screens with reasons, generated envelopes), `collect_batch.py` (handoffs and the working tree checked against `write_paths`, one report), `stack_lock.py`, and `run_batch.py` (each group as a headless `claude -p` session, judged from its JSON result). Groups stop after Stage 4b.

### Investigation and hand-over

- **`$ak register` and `$ak qa-import`** (A124): a phase's registers written from a findings file instead of a script per phase; a Q&A register read through a connector, comments as answers.
- **ADRs and decision cards** (A126): `adr.py`, a proposed ADR as a review-queue item, one card per high item; `/ak:owner-review` between the investigation and the first screen.
- **Extraction hand-over without a whole copy** (A127): `sync_extraction.py` copies only what modernize reads, with digests and phase verdicts in `extraction.lock.json`; `repo_hygiene.py` reports and changes nothing.
- **`$ak facts`** (A128): the parts of a phase document its registers hold, generated as marked blocks, including workflow diagrams, the screen map and an ER diagram from stated relationships.
- **Stage READMEs read from the plugin** (A129): `template_sync.py` makes current copies thin and lists drifted ones section by section; a backend pattern template.

### Not verified yet

`run_batch.py` against the real CLI beyond one measurement, the Notion connector step of `qa-import`, a screen through the new agents and sign-off, and an owner answering a decision card. Each entry's "Not done" says what remains.

## [2.27.0] - 2026-10-27

One pull request (#154). **`dev_stack.py` checks the database itself** (A119).

### Changed

- `dev_stack.py up` and `status` no longer report a healthy stack while its database is down. A backend health path that does not touch the database used to answer anyway, and every screen then failed with a 500.
  - They read the state of the local database service when the override is present.
  - They open the backend's database connection.
  - If either check fails, the script exits 1 and prints the command that starts the database.
- `dev_stack.py up` and `status` print the compose command with both files. A command that names only the project's compose file does not see the database service, because that service lives in the override. The `PROJECT_CONFIG` template's `DEV_DB` row says the same.

## [2.26.0] - 2026-10-26

Two pull requests: #151 and #152. **A legacy report can be printed on copies with the rows it printed** (A115), and **refreshing is a fourth data state** that a frontend must keep and a test must catch (A118).

### Added

- `$ak report-output` (`scripts/capture_report_output.py` / `.ps1`, A115):
  - Prints one report of the legacy application on disposable copies, as its preview button would.
  - For each case it keeps the rows the report's RecordSource returned. They are written as UTF-8 JSON that `screen_parity.py` compares byte for byte.
  - It also keeps the rendered output: a PDF where Access writes PDF, otherwise one capture of the preview per page. Access 2003 has no PDF output.
  - `--cases` replaces named tables' rows on a fresh copy, so one input runs on both systems as a fresh case.
  - `--code auto` removes the report's code-behind unless a runtime capture showed it loading. A run held by a VBA error dialog ends at `--timeout`, and its Access process is closed.
  - A failed case is retried once, and the retry is logged.

### Changed

- `BACKEND_CODING.md` §12.4, *Before The Permission Catalogue Exists* (A116).
  - A screen built before its function code exists runs on the authentication baseline.
  - The missing codes are one release-gate row, not a deny-all class per screen.
  - Old §12.4 and §12.5 are now §12.5 and §12.6.
- `FRONTEND_CODING.md` §10 now covers four data states: loading, empty, error and refreshing (A118).
  - A reload of data already on screen keeps the rows and marks them busy.
  - The TanStack Query form is named: `keepPreviousData`, loading = `isPending`, refreshing = `isFetching && !isPending`.
- `FRONTEND_TESTING.md` requires testing transitions, not only end states: hold back the reload's response, assert what is shown meanwhile, and prove the case fails against a flickering hook. `templates/Code_Review_README.md` §3.3 gains the matching checklist line.
- BACKLOG A117 records that `screen_rule_tests.py --junit` and `screen_verify.py --canary` keep only the last value when the flag is repeated; pass each list once.

## [2.25.0] - 2026-10-23

One pull request (#149). **The review queue tracks external dependencies and due dates**
(A114).

### Added

- `docs/External_Dependencies.md`, a new modernize doc that bootstrap now creates.
  - Each `EXT-nn` row gives the party, the ask, the source decision, the screens it blocks, its
    state (`to-send`, `sent`, `in-progress`, `done`), the date it was sent, a due date and an
    optional link.
  - The review queue lists every row not done as kind `external`. A row is high risk when it
    blocks an active screen and is still `to-send`, or when it is overdue.
- Due dates in the review queue:
  - `REVIEW_DUE_DAYS` in `PROJECT_CONFIG.md` sets a default deadline per kind. A default applies
    only when the source has a start date.
  - A source's own `Due`, or an erratum's `due` field, stands on its own.
  - `--as-of` fixes the reference day. The JSON carries `start` and `due` only, so the output
    stays deterministic.
- `validate-docs` checks external dependencies: unique ids, states from the template's
  vocabulary, and a `Sent on` date once a row is sent.

### Fixed

- `validate-docs` no longer reports a config key that a modernize script reads by name as a dead
  key.

## [2.24.0] - 2026-10-23

One pull request (#147). **A review queue: one page of what waits on a person** (A111).

### Added

- `/ak:review-queue` and `modernize/scripts/review_queue.py` write `docs/Review_Queue.md` (read by
  a person) and `docs/review_queue.json` (read by agents) in the modernize repo. Each item gives
  its kind, risk, screens, the question to answer, the evidence, and how to record the answer.
  Items are sorted by risk. The queue collects:
  - open decision-queue items and pending answers;
  - errata nobody has acknowledged;
  - open plan decisions;
  - empty Tier 3 sign-offs;
  - pending final acceptances;
  - open business issues;
  - blocked screen tracks.
- The errata contract has optional `acknowledged_by` / `acknowledged_on` fields. An erratum stays in
  the queue until someone acknowledges it.
- `/ak:screen-status` quotes the queue's count line.

## [2.23.0] - 2026-10-23

One pull request (#143). **Two output layers, a decisions page, and checks that keep phase
documents readable** (A110; first slice of A108).

### Added

- `{APP}_Decisions.md`, written by `$ak decisions`. It shows one row per decided item with the
  decision in force only, the evidence id behind it, and what it replaces. Superseded decisions
  are listed in a footnote. A decision-record row shows the record's own Decision and its
  meaning.
- Output layers. Phase documents, the errata page and the question list are read by a person;
  registers and catalogues are read by an agent; the decisions page is read by both. Each page
  declares its reader with an `Audience:` line.
- Phase templates:
  - the must-not list holds at most 7 items;
  - one `Decided for the replacement` table;
  - a `Decision` column in each risk table;
  - compact carried-forward tables;
  - Phase 5 opens with a developer hand-off;
  - Phase 2's per-screen section points to the catalogues for fields and controls;
  - writing order: prose first, then tables, then diagrams;
  - decisions are cited by item code;
  - evidence ids are links to anchored Evidence Register rows.
- Conformance warnings:
  - `audience_declared`, `must_not_list_size`, `citation_density` (one evidence id per 40
    words), `no_decision_history` and `evidence_links`;
  - `decisions_agree`: a risk row's decision must match the register, and a carried-forward
    row must not show an item open after the register closed it.

### Changed

- The errata page and the question list carry an `Audience: person` line. Re-run
  `$ak errata` to refresh an existing page.

## [2.22.2] - 2026-10-22

One pull request (#141). **The screen catalogue keeps a report's own id, counts every event
handler, and its register and key texts say what they mean** (A109).

### Fixed

- A report that shares a form's name kept the form's `F-` id, and its controls replaced the
  form's. Ids and controls are now keyed by kind and name.
- An event procedure on a control with a non-ASCII name was not counted, so a form whose only
  handler was such a button showed 0 event procedures.
- The screen catalogue's Q&A line printed a question's ID as if it were a count; it now says
  how many questions there are and which are not yet answered.
- The data catalogue asked for a key on the referencing side of a join; the referencing side
  is now recognised and only the referenced side is flagged.

## [2.22.1] - 2026-10-22

One pull request (#139). **The catalogues print the names accepted for screens, queries and
modules** (A107).

### Fixed

- `generate_catalogues.py` printed the accepted glossary names of tables and columns only.
  Every form, report, query and module kept the kit's proposal, although the glossary has a
  section for each. `bilingual.load_accepted_sections` now reads every section, and each
  catalogue row looks its name up in its own object's section. A form named like its table
  can therefore carry its own English name (A107).

### Noted

- BACKLOG A108: nothing checks that a phase's text agrees with the decisions taken after it.

## [2.22.0] - 2026-10-22

Two pull requests (#136, #137). **The catalogues count writers, joins and references
correctly, and the to-be screens follow deferred screens and read-only fields** (A105, A106).

### Added

- `to_be.scope_dispositions` reads a target-intent decision table cell that starts with
  `out of scope`, `deferred` / `future scope` or `read-only`, for a screen or one
  `<screen>.<control>` (A106).
- The to-be (`$ak wireframes`):
  - proposes a deferred screen as `deferred`, with no regions;
  - shows a field recorded `read-only` without editing it;
  - drops a control recorded out of scope or deferred.
- The registry seeder puts a deferred object in Future Scope (A106).

### Fixed

- A cell reading `out of scope; …` is out of scope. Before, only a cell equal to `out of scope`
  counted (A106).
- A button that does more than open a screen that is not built keeps its work, and its mapping
  says it no longer opens that screen. Before, the whole button was dropped (A106).
- The catalogues (A105):
  - count a `SELECT … INTO` query as a write to its target table;
  - attribute a DAO/ADO recordset `.AddNew` / `.Edit` / `.Delete` to the procedure that does it;
  - read `ON a.x = b.x AND a.y = b.y` as one composite join;
  - count a reference only for a whole object name, outside VBA comment lines.

## [2.21.2] - 2026-10-22

Two pull requests (#133, #134). **`validate-docs` accepts every documented registry status, and
the term dictionary covers common business words** (A103, A104).

### Fixed

- `validate_docs.py` checks registry statuses against the template's five values (`not_started`,
  `implemented`, `verified`, `partial`, `blocked`). Before, a `partial` or `blocked` row was a
  MEDIUM `registry-status-unknown` finding, and the Known_Issues statuses `in_progress` and
  `deferred` were accepted on a registry row (A103).
- `ja-en-terms.yaml` gains common business, goods-family, screen, query and control words
  (`納品`, `納期`, `希望`, `予定`, `種別`, `管理`, `用紙`, `サイズ`, `レポート`, `最小`, `照会`,
  `一覧`, `保守`, `抽出` and others). Before, catalogue names built from them came out
  `_partial_`, and some were wrong rather than unfinished: `納品希望日` became `goods_date` (A104).
- A term whose edge is a Latin letter or digit matches only a whole Latin word at that edge.
  Before, `PaperSize` rendered as `p` through the term `Ｐ` (A104).

## [2.21.1] - 2026-10-21

One pull request (#131). **Stage 1 finds a workspace's screens, and keeps the risks already
decided** (A102).

### Fixed

- `screen_scope.py`:
  - reads the registers from a workspace's `output/registers/`;
  - matches a matrix row by the screen's name or by the `F-` identifiers in its cell
    (`F-001 <name>`, `F-002, F-003`). Before, G1 reported every such screen as having no
    traceability row, a HIGH finding that stops Stage 1;
  - lists the decided risks placed on the screen, each with the decision read from the evidence
    item that resolved it. Before, a risk dropped out of the scope once it was decided.

## [2.21.0] - 2026-10-20

One pull request (#129). **Pre-flight sees a workspace's decision queue and links its questions
to the screen, and a decision can say what it leaves out** (A101).

### Fixed

- `screen_decisions.py` (pre-flight step 8):
  - finds the queue in a workspace's `output/registers/`;
  - takes the screen's `F-` identifier from the identifier register and from matrix cells such
    as `F-001 <name>` or `F-002, F-003`;
  - links an item through a table the screen's own workflow steps name in `data_target`, as a
    listed item that does not stop pre-flight.

  Before, pre-flight could not find the queue there, and pointed at it, it listed nothing for any
  screen.
- `$ak decisions --assume` edits the phase documents itself (the Questions row's Default and the
  Assumptions table), and names an edit it cannot place. It used to print the edits only.
- `validate_evidence_citations.py` fails on two evidence items under one id (`DUPLICATE`).

### Added

- `$ak decisions --decide --note ITEM=text`: what narrows a decision, written beside it in the
  record and its evidence statement, for example the part of a Mitigation not taken.

## [2.20.0] - 2026-10-19

Pull requests #125, #126 and #127. **What a project must configure is enforced, the To-be draws
the screen that gets built, and a project follows the latest kit** (A98, A99, A100).

### Added

- **Required configuration rows** (A99). The `PROJECT_CONFIG` template marks the rows a stage
  cannot run without: `AK_RUN_DIR`, `BACKEND_ROOT`, `API_PREFIX`, `LINT_CMD`, `TEST_CMD`,
  `FRONTEND_ROOT`, `FE_LINT_CMD`, `FE_E2E_TEST_CMD`. `validate-docs` reports one left `n/a`
  (`checklist-required-na`, HIGH).
- Bootstrap sets up an end-to-end runner that is installed with no config (A99):
  - a minimal config, with one accept;
  - a profile-gated service on the runner's own image when the frontend image cannot run its
    browsers;
  - one run with the no-tests flag.

  A compose `run` uses `--no-deps`, which keeps the development override in place.
- `review-screen` offers the first approved frontend as `FE_REFERENCE_SCREEN` (A99).
- The coding record names the installed kit version (A100).

### Changed

- **`KIT_VERSION` is the lowest version a project runs on, not a pin** (A100). Pre-flight goes
  on with an equal or newer install and no longer offers to raise the row. It stops on an older
  one, with the update command.
- **The To-be wireframe** (A98):
  - draws at a component library's default sizes: 14px text, 36px controls, a 20px title with
    24px under it;
  - puts one primary colour on the controls with no colour of their own: the open tab, the file
    picker, the current page;
  - draws the single action that consumes an upload on the picker's row.
- `UI_DESIGN_TEMPLATE.md` and `FRONTEND_CODING.md` (A98):
  - Colours that tell kinds of action apart carry a meaning; they are not decoration. A legacy
    colour the design document does not list is raised, not dropped silently.
  - A control with no colour of its own uses the primary.
  - Systems of one family keep one root font size.

## [2.19.0] - 2026-10-19

One pull request (#123). **A project's UI design document is a configuration row the frontend
stages read** (A97).

### Added

- **`UI_DESIGN_DOC`** in `PROJECT_CONFIG.md` §4. It names what a screen looks like:
  - theme tokens;
  - the legacy colours that carry a meaning, and their replacements;
  - tables and pagination;
  - which component replaces each legacy control.

  `plan-screen` applies it to the To-be layout; `code-screen` reads it for Stage 3b.
- **`templates/UI_DESIGN_TEMPLATE.md`**. Bootstrap Step 2b offers a draft built from the frontend's
  theme file, its component library configuration and the colours the To-be register carries.
- `validate-docs` reports a `FE_PATTERN_DOCS` or `UI_DESIGN_DOC` file that is not there
  (`checklist-doc-missing`).

### Changed

- `FRONTEND_CODING.md` §12 and §15: a legacy colour that signals a state is reproduced through
  the design document's token, never as a raw value; a colour the document does not list is
  decoration.

## [2.18.0] - 2026-10-19

Pull requests #117, #119, #120 and #121. **A bootstrapped project runs:** its Docker stack
comes up with a local database, the checks run inside it, and the pipeline manuals stay in
the plugin instead of being copied into every project. The repository is renamed
`tuanvtanrakutei/amk`.

### Added

- **`/ak:dev-stack`** and `modernize/scripts/dev_stack.py` (`plan`, `up`, `status`, `down`)
  (A95).
  - Reads the compose file through `docker compose config --format json`.
  - Creates the external networks the compose file expects.
  - Writes a gitignored `docker-compose.override.yml` with a local PostgreSQL and the backend
    pointed at it. Refuses an override git would track.
  - Builds, starts, makes and applies migrations, and checks the health path and the
    frontend page.
- `PROJECT_CONFIG.md` §12 Development Stack: `COMPOSE_FILE`, `BACKEND_SERVICE`,
  `FRONTEND_SERVICE`, `DEV_DB`, `HEALTH_PATH`. `LINT_CMD`, `TEST_CMD` and `FE_LINT_CMD` run in
  the containers (A95).
- `KIT_VERSION` in `PROJECT_CONFIG.md`. Pre-flight compares it with the installed plugin (A96).

### Changed

- **Bootstrap no longer copies the nine pipeline manuals** (A96). The screen skills read them
  from the plugin, and read a project copy of the same name first.
- `bootstrap-project`:
  - Step 4b brings the stack up; Step 5 runs the checks in it.
  - It warns against host dependencies in folders the stack mounts.
- `MASTER_WORKFLOW.md` pre-flight:
  - Step 5 accepts a workspace without `run-state.json`, gated by `$ak conformance`.
  - New step 9 checks that the stack is up.
- The repository is `tuanvtanrakutei/amk`. Install with
  `/plugin marketplace add tuanvtanrakutei/amk` then `/plugin install ak@access-modernization-kit`.
  The marketplace keeps its name, and an install made under the former repository name keeps
  updating.

### Fixed

- `$ak clean` keeps a path whose name has parentheses, and drops the `)` a Markdown link
  appends.
- The README's install command named `ak@amk`, a marketplace that does not exist.

## [2.17.0] - 2026-10-15

One pull request (#115). **Bootstrap seeds a project's screen registry from a workspace built
phase by phase, and does not finish while its checks fail.**

### Changed

- **Registry seeding reads a workspace without `run-state.json`** (A94). Before, the seeder
  stopped with exit 2 on such a workspace.
  - It reads the `F-` identifiers, the reference graph, subform controls, the Phase 2 entry
    points and the `out of scope` rows of `input/target-intent/`.
  - Forms reached from an entry point become Active Screens, with the reports they print and
    the subforms they embed. Forms nothing opens become Future Scope. Decided exclusions are
    listed, not written.
  - The gate is `$ak conformance` on the Phase 2 document.
  - A module is filled when one PROJECT_CONFIG scope names the screen or its `F-` id.
- **`scan_phase2_inventory.py --write-registry`** writes the accepted proposal into
  `Screens_Registry.md`, and refuses a registry someone has edited.
- **`validate-docs` checks the Validation Checklist items a file read can settle**
  (`checklist-*`): module app directories, evidence directories, `AK_RUN_DIR`, registry rows.
  It reads `A99 (Known_Issues.md #n)` as another subsystem's issue.
- **`bootstrap-project` Step 5** brings validate-docs and the checklist to clean. It fixes what
  bootstrap owns, sets up commands that cannot start, and names what only the user can clear.

### Fixed

- `PHASE_OUTPUT_GUIDE.md` names the catalogues `{APP_ID}_ScreenCatalogue.md` and
  `{APP_ID}_LogicCatalogue.md`. Validate-docs had reported their prefix-less spelling as
  dangling.

## [2.16.0] - 2026-10-12

One pull request (#113). **The runtime mockup is measured, not judged by eye.** The kit now runs
each form of a copy as an operator sees it, captures it, and reads its controls. The wireframes then
report how far the mockup agrees.

### Added

- **`$ak runtime-view`** opens every form of a disposable copy in the view it opens in, a datasheet
  as a datasheet. It needs `access_snapshot_extract` (A93).
  - It re-points links at the supplied backends instead of substituting a drive, and removes the
    start-up form.
  - It captures the Access window with every pop-up window drawn where it sits, and reads each
    control's runtime properties.
  - On a host that cannot load the application's VBA, `--code auto` removes the forms' code-behind on
    the copy and names the opening procedures that went with it.
  - It writes `input/screenshots/runtime/`, whose capture log carries each form's `F-` id, and
    `.ak/extracted/runtime-view.json`.
- **`$ak wireframes --check-runtime`** sets each drawn control against its runtime properties
  (`contracts/runtime_fidelity.py`). It reports agreement per property and per form, groups
  disagreements by cause, writes `registers/{APP}_RuntimeFidelity.json`, and exits 1 on any
  disagreement (A93).

## [2.15.0] - 2026-10-12

Two pull requests (#110, #111), from reviewing an application's wireframes before its Phase 4.
**A wireframe now looks like the screen an operator uses, and the screen that replaces it sits
beside it.** The legacy view draws each form as it runs, with its own rows, measured against the
application running in form view. The to-be proposes the replacement from the same model, and a
mapping row explains every difference.

### Added

- **`$ak mockup-data`** reads the rows each screen shows, and its whole record count, from a
  disposable copy. The wireframes then draw each form with the application's own data (A91).
- **A to-be view per screen** (`contracts/to_be.py`, A92). It proposes a menu, list, editable list,
  form or master-detail, with a mapping row for every legacy control: kept, changed, dropped, out of
  scope, or needs a decision, with the reason.
  - It keeps what operators know. Words, order, tabs, colours and column headings stay as they
    were, so the move needs little retraining.
  - It changes a control only for a recorded scope decision or a technical gap. An instruction
    naming a folder on the operator's PC becomes an upload, and list pages get a current web pager.
- **`output/registers/{APP}_ScreenModel.json` and `{APP}_ToBe.json`**, the contract the
  modernize side reads. `plan-screen` starts the frontend contract from the to-be (A92).

### Changed

- **The wireframe draws what an operator sees, not the design view** (A91).
  - SaveAsText omits `DefaultView` at Continuous, so list forms now repeat their rows.
  - Each control is drawn by its role, such as an editable field, a read-only value or a disabled
    button.
  - Default control sizes apply where a definition omits them.
- The wireframe page has two views, As-is and To-be (A92).
  - In As-is, clicking a control opens its definition.
  - A "Definition layout" toggle replaces the separate design view.
  - A list scrolls inside its saved window, and the navigator counts the whole record source.

### Fixed

- Measured against an application running in form view, three causes made the mockup differ from
  the screen. They are fixed (A92):
  - Controls now take the form's default style block.
  - `OldBorderStyle` is read as the border style.
  - Special effects are drawn as Access draws them.
- A backslash escaped by the export reads single in captions (A91).

## [2.14.0] - 2026-10-09

Two pull requests (#107, #108), found by taking a new application from one folder of mixed
files to Phase 3 the easy way. **What the kit knew, it now says.** Generated legends describe
this bundle, not an earlier application. A partial acquisition names its cause. And an
application acquired from its database alone now carries its screens' definitions, its controls
and its file interfaces.

### Added

- **`$ak design-view`** captures every form and report in design view, for an application
  nobody can start on the analyst's machine. It works on a temporary copy whose startup form
  is removed, so no event code runs. It needs `access_snapshot_extract` (A90).
- **The managed route carries definition text and controls.** Each form, report and macro
  definition goes into the bundle, and its controls into `ui/controls.json`. The screen catalogue
  then lists captions and controls, and the wireframes draw every form (A90).
- **`spreadsheet_interface_inventory` and `file_interface_inventory` have a producer.**
  Acquisition derives them from the `TransferSpreadsheet`, `TransferText` and `OutputTo` calls in
  the acquired code. Before, a spreadsheet or text backend left Phase 4 blocked with no way
  through but supplying files (A90).
- **Q&A pages exported one at a time are the register** when no CSV is supplied (A90).

### Changed

- **Generated legends are read from the bundle.** The data catalogue's example database id and
  its target-type sentence (which now counts this bundle's ODBC targets) no longer describe an
  earlier application. The logic and screen catalogues' examples are placeholders (A89).
- `acquire run` lists the failures behind a non-`VALID` bundle and counts the exclusions (A89).
- `init` classifies files under `input/documents/` and `input/shared-docs/` as documents,
  whatever their extension (A89).
- `preflight` counts `input/shared-docs/` for a V2.2 manifest, and prints a skill count plus the
  names its checks use instead of every installed skill (A89).
- `investigate` tells the agent to sort a handed-over folder into `input/` and show why (A90).

### Fixed

- A `RecordSource` wrapped onto continuation lines is read whole (A90).
- A form named like a table no longer collects the table's references (A90).
- The screen catalogue's `Phase 2` column reads `F-` ids from `output/registers/` (A90).

## [2.13.0] - 2026-10-08

Two pull requests (#102, #103), one question: **does it run in the image the customer
runs?** Gate G4 used to stop at a host virtual environment. It now runs the tests inside the
built image, and the browser tests against the front-end image served the way the customer
serves it. Before any image is built, the kit checks what the build would send.

### Added

- **`screen_context.py`** asks Docker what a build would send (a throwaway `FROM scratch`
  stage, exported and listed; nothing pulled, no image kept) and refuses `.git`, any `.env`
  and the patterns a project names, such as its documentation folder. It reads the context
  as the build does, including a Dockerfile's own `.dockerignore`, instead of re-implementing
  the ignore rules. Git ignoring a folder does not keep it out of an image (A87).
- **`screen_check.py` runs G4 in containers.** A `context` block is checked first;
  `preflight` may be several commands (build the images); `junit_file` reads a result a runner
  writes inside the mounted folder; `{root}` in a command is the suite's folder, and in a
  canary the scratch copy, so a container mounts the broken copy and never the real code.
- **Suites against a served image.** `up` starts a service once for every screen, `ready`
  waits for its url (a 5xx is not ready), `down` stops it whatever happened. Suites run one
  after another, then the rule check, canaries and G4 per screen, so a service and a
  self-started server never share a port. A canary on such a suite is refused (A87).

### Changed

- `screen_canary.py` fills `{root}` in its command with the scratch copy.
- `test-screen` says how to run the tests in the image, and against it as it is served.

## [2.12.0] - 2026-10-08

Fifty-four pull requests (#44–#100), and one direction: **a person decides, the machine
does the rest.** The investigation now ends in a list of decisions instead of a sixth
document to read; the modernize pipeline now ends Stage 4 with evidence a test run cannot
fake; and the skills ask a developer only what nothing on disk answers.

### Added

- **The decision queue (A75).** `$ak decisions` turns the identifier register into
  `{APP}_QuestionList.md` and `{APP}_DecisionQueue.json`: one agenda per party, blocking
  items first, what is already with the customer, what the bundle answered on its own.
  Risks become dispositions a decided policy settles by class (`input/decisions/policy.yaml`);
  `--decide` records the decider's answers as TARGET_INTENT evidence; `--assume` lets an
  open question proceed on a stated assumption (A80); `--place` puts a rule or risk on the
  screens it belongs to (A82). `$ak backfill-needs` gives older registers the block the
  queue reads. A question the kit already holds the answer to is flagged before it is asked (A58).
- **The modernize pipeline reads it.** Pre-flight reads the queue per screen and stops only
  on an unanswered item with no default; Stage 1 is computed from the extraction
  (`screen_scope.py`, gate G1) instead of written.
- **Stage 4 proves instead of claims (A84–A86).** `screen_parity.py` compares legacy and new
  output byte for byte and demands fresh inputs nobody picked; `screen_canary.py` breaks one
  line in a scratch copy to show a test can fail; `screen_rule_tests.py` says which rules a
  test that ran and passed actually names; `screen_rule_ids.py` mints rule ids where the
  register holds none; `screen_verify.py` is gate G4; `screen_check.py` runs it for every
  screen a project lists. The front end joins G4. A waiver names who accepted it and when.
- **`$ak errata`** renders the errata register as the page a reader opens first (A81).
- **`$ak wireframes`** draws every legacy form from its definition, one tab page at a time,
  with what each list offers (A79, A83).
- **`DATA_STATE`**, an evidence class for a measurement of the live data (A74).
- **`$ak next <APP_ID>`** runs the next unfinished step until a person is needed (A88).

### Changed

- **The agent interviews, the developer submits (A88).** `bootstrap-project` detects its
  inputs and proposes the rest of `PROJECT_CONFIG.md` from files it cites, one `ok`, then
  runs the Validation Checklist and `validate-docs` itself. The single-stage skills offer
  candidate screens, offer to run a missing upstream stage, and name the next skill;
  `screen-status` gives the command to paste.
- **The README** leads with one diagram of the whole chain, marking the only places a person
  is asked, and a four-step quick start.
- **Diagram-first writing rules** and a readability group in the phase gate (A76); every
  artefact says whether a person or an agent reads it (A60).
- **The plugin is project-neutral**: no application ids, counts or names in its code, tests
  or docs; real customer and Q&A names replaced with synthetic ones.
- **The documentation folder defaults to `docs/`.**
- `$ak clean` removes by what nothing cites, not by what looks old (A61).
- `scripts/bump_version.py` also bumps `CITATION.cff` and writes LF on Windows.

### Removed

- **Phase 6 and the PPTX (A78).** The synthesis restated phases 1–5; what it carried now
  lives where it is found — risks and unknowns in the register (`$ak decisions`),
  corrections in the errata, enumeration in the catalogues. A workspace published before
  keeps its Phase 6 document; nothing checks it.

### Fixed

- An inventory of names was taken for the definitions, and an error handler replaced 154
  findings (A36, A37); 188 table objects were reported as 188 tables (A39–A42).
- Feeds the code declares, and paths it declares as constants, are now read as such (A46, A65).
- Gates that could not fail, a glossary section that could not compose, separator and
  substring traps, and malformed identifiers the identifier check could not see (A48–A54).
- A screen published under a name no object carries (A56); the bilingual annotator naming
  things that are not names (A62); `$ak glossary` overwriting the sections a person wrote.
- The kit's own tool exported as the application's code (A51).
- Errata could not be written by the phase that found the error (A67).
- Three bootstrap gaps and two extraction gaps found by real runs (A69–A73).
- Control type 119 is a custom (ActiveX) control; the toggle button is 122.
- `modernize-screen` forbade `implemented` where the workflow means `verified` (A88).

## [2.11.0] - 2026-09-09

Seventy-one commits, and the shape of the release is worth stating before the detail:
**every defect below was found by running the kit on real applications, and not one was
found by reading it.** Ten came from a single session that acquired a second real
application for the first time (A26–A35). None had failed a test, because none could —
each was a case of something that does nothing looking exactly like something that
works.

### Added

- **Enumeration got a home, and the narratives stopped pretending to be one.** A14
  measured the gap: one application's Phase 1 named 20 of 118 tables and read as a complete
  inventory. `$ak catalogues` now generates `DataCatalogue`, `ScreenCatalogue` and
  `LogicCatalogue` from the sealed bundle — every table, column, index, form, report,
  query and module, at 100% — and Phase 1 §2 and Phase 2 §1 were cut back to the
  meaning they can actually establish, because an enumerating narrative was a second
  copy of a generated file and the copy was the one people read. `$ak glossary` proposes
  an English name for every production name and `$ak bilingual` prints it beside the
  original; `$ak references` lists every source the analysis read with the digest saying
  which copy; `$ak derive` reads relationships out of the SQL where the schema declares
  none.

- **A worklist, because nobody fills 1,176 cells from a blank page.** `$ak meanings`
  enumerates every table and column still needing a business meaning, blank, for a
  person to fill — and an entry that does not name its source (`evidence_class` plus
  `source`) is ignored rather than accepted, which is the same discipline the kit
  applies to itself. Three defects in it were found by running it on a real application rather than by
  review.

- **`$ak interviews`, for the one evidence class nothing here can produce (A35).**
  Five of six phases name `INTERVIEW` in what they lose without it (A19), and a project
  keeping a register of its questions holds the best evidence it has — while the kit
  could see only that `input/interviews/` was non-empty. It now reads a Notion Markdown
  & CSV export, matches the register against the pages on the `ID` both carry, and
  reports the disagreement. On the first real register that was: one question marked
  `Answered` whose page holds no answer, one still `In Progress`, and every row leaving
  the screen column empty so no answer could be tied to a screen. `input/interviews/`
  also gained the guide `init` writes there, because a bare directory cannot say that
  the schema requires a name and a date inside the file.

- **Import specifications, and the samples they describe, compared (A17, A21, A23).**
  Two tables declare a text link's columns, and reading them made `$ak samples`
  possible: it compares each supplied feed against the specification its own link
  names — field count, header names, and whether `StartRow` agrees with the file having
  a header. On one application's six feeds, five agreed and one did not: 29 fields
  against a declared 28. Three of the six carry a header whose names match the declared
  ones exactly and in order, which is independent proof the specification was read
  correctly. A field-count check alone would have missed a renamed column, which is why
  the header comparison is part of the check and not a refinement of it.

- `BACKEND_CODING.md` sections 8.4-8.5 and a matching `BACKEND_TESTING.md` coverage bullet: rules for
  **import and upload** endpoints. Section 8 previously covered output only, so the first upload endpoint
  in a project had to invent its own policy for extension and size limits, CSV decode order, header
  matching, operator-visible row numbers, and the transaction boundary of a replace-all. Section 8.5
  records why a structural failure and a per-row failure must not share a status code: the client has to
  choose between showing a message and showing a table, and an error body is the wrong place to learn
  which. Generalized from a real screen that imports a legacy CSV contract the same project exports.

### Changed

- **The evidence-class gate now runs where its answer is stored (A26).**
  `compute_readiness` takes the class contract optionally, and the call whose result is
  written into the bundle as `phase-readiness.json` — the file `$ak status`, the run
  gates and the modernize pre-flight all read — was not passing it. So the gate 2.9.0
  exists for answered when asked and never where the answer is kept. On a second application the same
  bundle went from six capability-only verdicts to six that name what each missing class
  costs; on `examples/minimal-app`, which ships no documents, Phase 5 moved from
  `LIMITED` to `BLOCKED`, which is what the skill and the audit plan already said it is.

- **A bundle's identity covers what fills it, not only what assembles it (A16, A28,
  A33).** Three passes, each finding the next. Fixing a defect in the assembler produced
  a bundle with different bytes and the same name; then fixing A26 did the same one
  module out; then adding a document did it again, because none of the 54 files an
  operator supplied reached the identity at all. The identity now covers a named set of
  sources — written out rather than globbed, with the membership rule beside it — plus a
  digest of the supplied evidence. And `_canonical_identity` refuses an undeclared term
  instead of silently dropping it, which is how A33's first attempt did nothing.

- **The bundle inventories the evidence a person supplied (A33).** It recorded four of
  54 files, two of them in the wrong class, while its own readiness reported five
  classes present — so the bundle and its readiness disagreed about the same evidence
  and the disagreement favoured the readiness. `supplied-evidence/inventory.json` is its
  own section rather than a fifth declared bucket, because those four are a contract the
  adapters write into and nothing produces this one but a person putting a file
  somewhere; collapsing them would lose the distinction `OPERATOR_DECLARATION` marks
  everywhere else.

- **A run that read none of a required database refuses to publish (A34).** One run
  lost the whole authoritative backend to an intermittent DAO failure and sealed a
  bundle carrying 188 tables and 730 fields where the complete one has 209 and 1,215 —
  reported `VALID`, with Phase 1 `READY`, and `backend_authority_declared` satisfied
  from the manifest about a file nothing had read. A Phase 1 against it would have
  described 60% of the schema as all of it. `PARTIAL` was the alternative and is what
  the run already said; a `PARTIAL` bundle is indistinguishable downstream from a
  complete one, so a louder status would have been ignored the same way. The cause is
  still open, and deliberately not what this fixes.

### Fixed

- **Three exclusions that destroyed the evidence of their own correctness (A22, A25,
  A15).** A table dropped for having exactly the shape of an Access import-error
  residue left no record of that shape, so 208 real exclusions on one application had to be trusted
  rather than reviewed; they now each name their three fields. An extractor's own notes
  — "the object-export tier was skipped because you asked for that" — were classified as
  objects that could not be read, so a clean run reported failures; warnings and notes
  are now two channels with the rule written down. And the export-completeness figure
  was measured and never read, so a reader tracing a screen over a truncated corpus got
  absence with no way to tell it from absence over a complete one.

- **The exporter's own fidelity, on a corpus whose object names are all Japanese.** It
  asked the host which characters are illegal, so two hosts produced different filenames
  from one database; a test decoded PowerShell output in the host locale and passed only
  where the locale happened to match; `JsonEscape` wrote real control characters instead
  of escapes; an escaped quote was read as the end of a record source; and a
  print-settings block opening `PrtMip = Begin` was counted as one `Begin` too few.
  Every one of these was found by comparing an export against the database it came from.

- **Every workspace initialized since 2.10.0 ignored none of what it created (A27).**
  The gitignore template named `sources/`, `runs/` and `outputs/`; 2.10.0 renamed them
  to `input/`, `.ak/runs/` and `output/`. Nothing failed, because a rule matching no
  path looks exactly like a rule with nothing to match — and on one application that left two
  production Access databases, 64 MB, untracked and not ignored inside an application
  repository a second developer pushes to.

- **Any file at all reported a whole evidence class present (A29).** A `Thumbs.db`
  Windows writes while somebody browses `input/screenshots/`, or a `.gitkeep` holding an
  empty directory in version control, moved a phase's readiness — the failure the class
  contract exists to prevent, arriving through the contract itself.

- **OCR reported success for images it read nothing from (A30, A31, A32).** Installing
  Tesseract did not make the kit find it, because the installer every Windows
  instruction points at does not amend `PATH`; a host with `eng` alone ran Japanese
  screenshots through an English model and returned confident nonsense with no warning;
  an RGBA image — which almost any Windows screenshot is — returned exit 0 and an empty
  string, recorded as `NORMALIZED` with a parser and a hash; and a cp932 diagnostic from
  Tesseract took down the whole `documents` run with an `AttributeError` rather than
  recording one unreadable image as a gap. Deliberately not fixed: making a
  low-resolution screenshot OCR *better*. Clearing its DPI tag turns an empty result
  into a plausible line of garbage recorded as evidence, and an honest `OCR_NO_TEXT` gap
  is worth more than that.

- **The command tables listed 14 of ~25 verbs (A35).** `meanings` and `catalogues` —
  the two this release's own backlog calls the most important — were invisible to an
  agent reading the skill it runs from. Both tables now carry every verb.

## [2.10.0] - 2026-08-28

### Changed

- **The workspace is organised by who owns it, not by which stage of the pipeline produced it.** An operator opening a workspace met seven top-level directories, four of which they never open — `acquired/`, `extracted/`, and a `graphify-out/` left over from an earlier release — with the six phase documents they actually came for two levels down inside `runs/<run-id>/outputs/`, behind a run id they had no way to guess. The previous release made that machinery coherent; it did not make it smaller, because it was organised for the pipeline rather than for the person. There are three things at the top now:

  ```
  manifest.yaml     the one file a person edits
  input/            everything a person supplies
  output/           everything a person reads
  .ak/              everything the kit owns, and never opens by hand
  ```

  Evidence is not hidden by this. Nothing is found by browsing — an evidence item cites a path, and a cited path resolves wherever it sits; what browsing produced before was noise. `input/` gains two containers that had no home: `interviews/`, for a recorded answer from a named person, which carries findings nothing else in the corpus can and previously had no shape because it had no place; and `report-samples/`, named for what it holds rather than the old `reports-out`, which existed only to dodge a collision with the `reports/` inside an export package and told a reader nothing.

  `output/` is one directory holding the newest run, because a run id in the path is a question a reader cannot answer. A later run replaces it; every run's working state and evidence register stay under `.ak/runs/<run-id>/`, so a superseded run is recoverable even though its rendered documents were not kept.

- `contracts/workspace.py` is the single place that knows a workspace written before 2.10.0 calls these `sources/`, `shared-docs/`, `decisions/`, `acquired/`, `extracted/` and `runs/<run-id>/outputs/`. Every accessor answers for both layouts, so upgrading the kit never strands a run in progress and nobody is told to move a file. A fallback repeated across fifteen call sites is a fallback that gets missed in one, which is why it is not repeated.

- The shipped example fixture `examples/minimal-app/` moves to the new layout, so a new user copying it gets the shape `init` actually creates rather than a workspace the tool no longer produces. Legacy coverage does not go with it: one test converts a copy back to `sources/` and runs the real CLI over it end to end, because the whole point of reading both layouts is that a workspace already under way keeps working.

### Fixed

- **A form and a report may share a name, and keying on the name alone silently dropped five objects — four of them print launchers, which corrupted a published finding.** Access permits a form and a report to carry the same name, and one application's frontend does it four times (three item check lists and a hand-over sheet). `derive_graph_facts.py` keyed its object map, its text corpus and its distilled fact filenames on `(database, name)`, so the second object of each pair replaced the first: 118 forms and reports became 113 distilled facts, and the four launcher forms' text was never scanned. Their `DoCmd.OpenReport` calls therefore went uncounted, and the Phase 2 figure "57 objects are referenced by nothing" — a headline finding, quoted into the QA report — was inflated by twenty. The real number is 37. Everything is now keyed by `(database, kind, name)`, the kind appears in the fact filename, and a reference to a shared name records an edge to **both** objects rather than guessing one, because the text genuinely does not say which is meant. Derived output went from 325 nodes / 756 edges to 325 / 974: the extra edges were always there and had never been read.
- **Normalizing the sources manufactured document evidence, defeating the gate this audit was opened to tighten.** `CLASS_LOCATIONS["DOCUMENT"]` listed the normalizer's output directory, which holds *every* source it read — VBA, SQL, the manifest — not only documents. So running `$ak documents` on a project with no documents at all made DOCUMENT read as present, and Phase 5 reported `LIMITED` instead of `BLOCKED`. Presence of document evidence is now decided only by what a person put in `input/documents` or `input/shared-docs`. The directory that invited the mistake is renamed `.ak/extracted/normalized/`, because it was never a document inventory. Found by running the whole chain — `init`, `acquire`, `derive`, `documents`, `phase requirements` — on a fresh workspace, which no unit test did.
- `preflight` decided a directory was a published bundle from its name alone, so an aborted acquisition that left `acquired/bundle-*/` behind reported extraction as already done. It now requires the `bundle.json` inside. Two tests were faking a bundle with a bare directory; the fixture was made real rather than the check weakened.

## [2.9.0] - 2026-08-28

Contract audit of Phase 0-6, opened because the six-phase output on a real
application was structurally complete and substantively thin next to the A01
reference set the kit was built from. `plugins/ak/AUDIT-PLAN.md` records the
findings and the remaining work; this release lands the cross-cutting half.

### Added

- `specifications/evidence-classes.yaml` — **the defect the whole audit turns on.** Every phase gate measured whether an inventory could be computed, and an inventory can only be computed from structural evidence, so a phase satisfied by schema alone could only make structural statements — and reported `READY` while doing it. A real run states the problem in its own words: of seven identically shaped tables, "purpose not established from schema alone". Correct, honest, and unavoidable, because schema was all the gate asked for. The file declares six claim kinds (STRUCTURE, BEHAVIOUR, FORMAT, MEANING, USAGE, INTENT) and nine evidence classes, and states for each class which claims it can carry, which it merely corroborates, and which it can never carry whatever the volume of it. Rule EC-01: a MEANING, USAGE or INTENT claim requires DOCUMENT, INTERVIEW or OPERATOR_DECLARATION; no amount of SCHEMA, CODE or UI_DEFINITION substitutes. Rule EC-03: a name is not a meaning — translating a Japanese object name is a translation, not evidence. Rule EC-05: absence of a reference is unreachability, not disuse. `phase_needs` states per phase what is required and, for each class that is missing, what the document loses by name, so an operator is told what to fetch rather than that something unspecified is absent.
- `specifications/identifier-scheme.yaml` — evidence IDs answer "where did this come from" and nothing answered "what is this finding called". The phase templates carried bare `Rule ID` and `Workflow ID` columns with no scheme behind them, so Phase 6's actual job — consolidation — had nothing to consolidate, and the modernization pipeline had no way to check requirement coverage. Registers the vocabularies the reference set uses: `BR-{DOMAIN}-nn`, `WF-nnn`, `F-nnn`, `OB-nn`, `RD/RA/RW/RS-nn`, `DISC-nn`, `UK-{DSLWP}nn`, `AS-nn`, `E-nn`, `Q-n`, `d0n`/`r0n`, with allocation rules, per-namespace evidence requirements, and the rule that a published identifier is a permanent address — never renumbered, reused or deleted. `F-` is explicitly an index rather than an identifier: for an application whose objects are named in Japanese it must always appear beside the object's real name, and downstream keys use the name, which closes the meaningless `screen_S001` key on the modernization side.
- `specifications/errata-contract.yaml` — a published claim had no correction channel. The kit had a QA report, which records findings but cannot mark a claim superseded, and the gap was hit for real this cycle: the statement that all eight objects embedding the barcode control were picking-list variants gating the entire printing path was wrong, had reached two published phases, and could only be fixed by editing prose. Corrections are now made in two places at once — corrected in the document and registered in `{APP_ID}_Errata.json`, rendered at the head of Phase 6 — and a claim is never silently edited or deleted, because removing the prose destroys the evidence that the analysis changed its mind. Each entry records a cause class, which is what stops the class recurring; `DESCRIBED_NOT_COUNTED` is named after the barcode error exactly: eight objects counted correctly, then characterised from the three that had been opened.
- `$ak derive` (`scripts/derive_graph_facts.py`, promoted) — the mandatory pre-phase step, run once against the sealed bundle. Deterministic: no managed runtime, no network, no model, and regenerable byte-for-byte, which is what allows a phase to cite a derived count. `references/fact-derivation.md` documents what it derives and, more importantly, what a derived edge is not: navigation context and a citable count, never evidence for a claim.
- `$ak documents` (`scripts/normalize_documents.py`) — the XLSX, XLS, DOCX, PPTX and text-layer PDF readers, plus CP932/Shift-JIS decoding, OCR fallback reporting, and per-file provenance headers carrying source path, SHA-256 and parser. This is Phase 5 infrastructure and always was; it happened to live inside the deleted Graphify corpus builder. Output moved to `extracted/documents/`, a fixed workspace path rather than a manifest key an operator could point outside the workspace.
- `plugins/ak/tests/test_contract_specifications.py` — 20 tests checking the new contracts resolve internally, because a specification's failure mode is silent: a misspelt claim kind or a class named in `phase_needs` but not in `evidence_classes` reads perfectly and binds to nothing. They immediately caught two real defects in their own subjects: `CODE` was left silent on MEANING while rule EC-01 required a document or an interview for it, and the reference set's `BR-M01`/`BR-D02` shorthand gave one namespace two shapes that no checker could enforce (now `MON` and `DOC`, dashed like every other domain).

- `$ak conformance` (`scripts/validate_phase_conformance.py`) — checks a published phase document carries what the phase contract promises. Two groups, and the split is the load-bearing part. **Content** — does it name its production terms, draw the relationships, give its findings addresses another phase can cite, and leave no template placeholder behind — is calibrated against the reference set, which passes all of it across all 18 documents. A content check the reference fails is a contract written wrong, not a document at fault, and the regression asserting that runs in the suite. **Apparatus** — a source-coverage block by evidence class, a resolvable evidence register, an identifier register, an errata register — is the machinery this kit adds, and the reference set fails it, which is exactly the gap the kit exists to close: excellent content with no way to verify a single citation mechanically. Run against a real application it fails and names the right gaps: no diagrams, no identifier vocabularies, no naming-convention statement in Phase 2.
- `contracts/evidence_classes.py` — observes which classes a workspace holds and from what, and answers per phase which required class blocks and which optional class merely costs something, by name. Additive: a caller that passes no `package_root` gets exactly the previous behaviour.

- `$ak clean --app-root <PATH>` (`scripts/clean_workspace.py`) — reports what a workspace no longer needs and removes it only when told to. Acquisition reclaims its own snapshots from now on, but a workspace acquired earlier keeps them; on a real workspace this reports 586.9 MB. Every entry states what would be lost, because a delete an operator cannot evaluate is one they will decline or regret. `sources/`, `acquired/staging/`, `acquired/bundles/`, `runs/`, `decisions/` and `shared-docs/` are refused outright, guarded by a check rather than by care, so a future entry cannot quietly eat the evidence.

### Changed

- **Part 0's output layout: three answers to one question, reduced to one rule.** Measured on a real workspace before this change: `sources/` held 587 MB of original databases and `acquired/staging/_snapshots/` held 615 MB of copies of the same two files — 1.2 GB to analyse about 3 MB of text. The canonical bundle sat in a directory named by its own 64-character SHA-256, so a path was 71 characters, unreadable and unsortable, and with two bundles present you could not tell which was current without opening both. Asked "where is the extracted text", a newcomer had three plausible answers and no rule to choose. Now evidence moves left to right with one home per step: `acquired/snapshots/<acquisition-id>/` is disposable and removed once extraction has written its receipt (`--keep-snapshots` retains it; a PARTIAL or BLOCKED run keeps it too, because that is the run somebody will investigate); `acquired/staging/<database-id>/<acquisition-id>/` is what extraction read out and is the evidence; `acquired/bundles/<date>-<digest>/` is what was sealed, named for a person while the full SHA-256 stays inside `bundle.json` where it is the content address it was always meant to be; `extracted/` is what was derived from a bundle. Snapshots also move out of `staging/`, which drops the leading underscore they wore to stay out of the database-id namespace — a workaround that had become structure, and one that made "delete after a clean run" look like deleting part of the evidence. Both bundle layouts are read, so upgrading the kit does not strand a run in progress.
- **Phase readiness now answers "can this phase say what it means", not only "can it count".** Against the same bundle that previously reported phase1/2/3 `READY`, it now reports phase1 `LIMITED` ("Per-table business meaning. §2 and §3 become an inventory"), phase2 `LIMITED` for want of screenshots and documents, phase3 `LIMITED` for want of samples, and phase5 `BLOCKED` for want of documents. Those degradations are the same gaps that run eventually raised as open questions Q11, Q13 and Q3 — the gate predicts them now instead of discovering them at the end. Phase 5 moves from `LIMITED` to `BLOCKED` without documents, because `LIMITED` read as optional and Phase 5 without a document has nothing to do.
- **The six phase templates were 25–38 line section skeletons; they are now 150–217 line contracts.** Each carries the required header, its required diagram, its identifier vocabulary, and the depth rules that separate a document from an inventory — Phase 1 must place every table in either a meaning-with-citation row or an explicit meaning-not-established list, with no third state; Phase 2 must state reachability as reachability and name the routes not examined; Phase 3 must say which evidence class settled each file format; Phase 4 must name the ordering dependencies whose violation produces a wrong answer rather than an error; Phase 5 gains the entire system-landscape half it omitted (organisation, operational flow, system inventory, network architecture, and the inbound/outbound interface catalogues) plus `DISC-` discrepancies; Phase 6 gains errata, the consolidated rule register, four risk registers, the roadmap, a cross-reference index and a glossary.
- Two tests asserting Phase 1 is `READY` from five structural capabilities were rewritten. They were protecting the defect this release exists to fix — the same shape as the earlier test that asserted Japanese object names should be destroyed by a filename sanitiser.

### Removed

- **Graphify, entirely — six blocking phase gates for a component that produced nothing on real data.** `waves.json` ran `gate_graph_phase1` through `gate_graph_phase6`, each blocking its phase, against a bundle that does not change between phases. Measured on a real application: the AST pass produced 79 nodes and **0 edges** from the exported query corpus, while deterministic derivation over the same sources produced **756** — and a defect closed earlier in this cycle (`94b4e5f`) had the gate reading `edges` while the writer wrote `links`, so the receipt reported `edges: 0` for every graph it ever built. Removed across 37 files: the six waves collapse to one `wave0_fact_derivation`; the `graph_builder` role becomes `fact_deriver`; `graphify_runtime.py`, `graphify_phase_gate.py` and `specifications/graphify-runtime.json` are deleted along with `.graphifyignore` and its template; the `graphify` verb becomes `derive`; the manifest block is gone from generated V2.2 manifests and no longer required by the V2.1 reader, which keeps the definition so an older manifest still validates and states that nothing reads it. What is genuinely lost is semantic query over the corpus — which nothing in Phases 1-6 as specified needs, and which produced none of the A01 reference set.

### Fixed

- **The lossy filename sanitiser, again, in newer code.** `extracted/ui-facts/` named each distilled screen with `re.sub(r"[^A-Za-z0-9_.-]+", "_", name)` — the exact substitution this project already had to remove from `extract_access.ps1`, and with the same result: a report named in Japanese became nothing and the file was a database id and a hash, in a kit whose entire target population is Japanese. The rule there is the rule here: keep the name, alter it only when the filesystem forces it, append a digest whenever it was altered so an alteration can never silently collide. Writing the test for it found a second defect in the replacement: the length guard sliced by characters against a limit measured in bytes, so 120 Japanese characters passed a 180-byte budget at 360 bytes — the same units mistake, on the same population, one function later. Truncation is now byte-wise and never splits a character.
- `contracts/evidence_classes.py` looked for `sources/reports` for OUTPUT_SAMPLE evidence, a path `init` has never created; the directory is `sources/reports-out`, because `reports/` inside an export package already means report definitions.
- `preflight` skipped its "install a spreadsheet reader" and "install a PDF reader" recommendations whenever Graphify was enabled, on the assumption that the runtime's `pdf`/`office` extras covered them. Nothing supplies them now, and Phase 5 requires DOCUMENT evidence, so both recommendations fire whenever XLSX or PDF inputs are declared.

## [2.8.0] - 2026-08-05

### Added

- `$ak citations --outputs <dir>` (`scripts/validate_evidence_citations.py`) — checks that every evidence id a phase document cites actually exists in the run's evidence register, reading every `*.md` in the outputs directory plus the traceability matrix's `evidence_ids` column. A phase document's authority rests on its citations: a reader who cannot follow `A99-P2-FLOW-020` back to a statement, a source file and a confidence cannot tell a measured figure from a remembered one, and the document reads identically either way. One real run produced 25 unresolvable citations across two phases — one phase's items numbered from the previous phase's item count while the document, written first, cited from 001; and a Phase 1 question citing the right task name at a sequence belonging to a different task. That second one survived a hand-rolled check whose pattern matched `[A-Z]+` for the task name and therefore never tested `TABLE_INVENTORY` or `DATA_TYPES` at all — a validator that silently skips an id format is worse than none, because it is believed. Uncited evidence items are reported but never fail: the register is allowed to hold more than the prose quotes. Five tests, one per real defect (`plugins/ak/tests/test_evidence_citations.py`).

- Merged the `access-modernize` pipeline into this package as a second, independently invokable pipeline (`plugins/ak/modernize/`). Six stages carry a project from six-phase output through a working Django REST + React implementation, one screen at a time, with coverage gates tracing every legacy artifact to implemented code. Running one pipeline never auto-triggers the other. All nine modernization skills live at `plugins/ak/skills/` — the same folder as the six-phase skill, not nested under `modernize/` — so every skill works on **both Claude Code and Codex CLI**, one install, no extra steps: Codex's manifest already points at that exact path (`"skills": "./skills/"`, enforced by `validate_structure.py`), confirmed against a real 2.7.3 install cached on the author's own machine (`~/.codex/plugins/cache/access-modernization-kit/ak/2.7.3/`), which showed the exact fault this fixes.
- `bootstrap-project` skill: one-time project setup that copies templates, seeds `Screens_Registry.md` from a six-phase run's Phase 2 inventory after a single accept over the whole table, and wires a pointer block into the target project's `CLAUDE.md`/`AGENTS.md` (created if missing, otherwise updated in place inside a marked block) so a fresh session has standing awareness of the pipeline before any skill's own trigger phrase fires.
- `validate-docs`, `triage-suite`, and `modernize-screen` skills; five single-stage skills (`plan-screen`, `code-screen`, `test-screen`, `review-screen`, `screen-status`); an orchestration policy set (`write_paths` allowlist) for multi-screen batches; a non-writing scope-sensor hook.
- `templates/FRONTEND_API_PATTERNS_TEMPLATE.md` and `FRONTEND_UI_PATTERNS_TEMPLATE.md` — fill-in-the-blank starting points for a project's own concrete frontend patterns, generalized from a real implementation.
- `docs/PHASE_OUTPUT_GUIDE.md` — a human-oriented quick reference for reading a six-phase run's output before or while bootstrapping a modernization project on it.

### Changed

- Upgraded `examples/minimal-app` from the legacy V2.1 manifest shape to a classified V2.2 acquisition fixture. Its existing VBA and SQL files are now explicit artifacts, with a minimal SQL catalog containing only facts already present in `demo_orders.sql`. Added regression coverage for the checked-in fixture's preflight, acquisition plan/run, bundle validation, inventories, and honest readiness result (Phases 1/2/3/4/6 `BLOCKED`, Phase 5 `LIMITED`). This fixes the acquisition seam without pretending the fixture is a completed six-phase investigation.
- `README.md` and every document under `plugins/ak/modernize/docs/` restructured for navigation: a nested Contents/TOC on all ten, an "At A Glance" diagram leading `modernize/README.md` ahead of the detailed stage diagram, and an explicit split between human-facing and agent-facing documents.
- `plugins/ak/modernize/docs/LEGACY_EVIDENCE.md` documents the exact handoff contract between the six-phase pipeline and the modernization pipeline — real output filenames (not the template's own), cross-artifact screen-identity matching and its limits, and why the pre-flight gate check reads three phases rather than being simplified to one.
- The five single-stage skills (`plan-screen`, `code-screen`, `test-screen`, `review-screen`, `screen-status`) shipped for most of 2.8.0 as `plugins/ak/commands/*.md`, a separate manifest field, Claude-Code-oriented. Converted to the same `skills/{name}/SKILL.md` shape as the other nine, each with its own `agents/openai.yaml`, after real testing against a Codex 2.8.0 install found the `commands` field unreliable — only 2 of the 5 files ever surfaced, with no file- or manifest-side cause found (`plugins/ak/modernize/BACKLOG.md` entry G10). The conversion also resolves the ugly auto-generated `Ak: Source Command <Name>` labels Codex fell back to for commands, since there is no longer a `commands` field or mechanism at all — every one of the ten skills now uses the one mechanism already proven reliable. `commands/` removed; `"commands"` dropped from both `.claude-plugin/plugin.json` and `.codex-plugin/plugin.json`. Not yet re-verified against a real Codex cache (`plugins/ak/modernize/BACKLOG.md` entry G11).
- `skills/ak/SKILL.md`'s own `$ak help` output listed its ten verbs with no indication of run order, and put the rarely-needed `install codex`/`install claude` rows near the top. Added a "Typical flow" line (`init` → `assess` → `acquire` → `phase`/`run` → `status` → `render`), reordered the table to match, and moved the two install rows to the end with a "skip if already installed via marketplace" note.
- Renamed the six-phase skill from `ak` to `investigate` (`plugins/ak/skills/ak/` → `plugins/ak/skills/investigate/`), so its Claude Code slash form reads `/ak:investigate` instead of `/ak:ak` — the old form was two copies of the same word and, unlike `/ak:bootstrap-project` etc., told a user nothing about what it does. The `$ak init`/`$ak assess`/... chat-trigger vocabulary, the plugin's own name (`ak`), and the Codex cache path are unchanged — only this one skill's registered name and folder moved. Updated every reference: `validate_structure.py` (3 hardcoded checks), `adapters/adapter-map.json`, `CONTRIBUTING.md`, `modernize/SMOKE_TEST_PROMPT.md`, `scripts/bump_version.py`, `references/agent-compatibility.md`, both READMEs. Also fixed a real bug the rename's own grep audit missed: `scripts/ak.py`'s `install_destination()`/`install_skill()` built the old skill path via `Path` joins rather than a matching literal string, so `$ak install claude <PROJECT_PATH>` would have installed against the wrong path — caught by `pytest`, not by grep (`plugins/ak/modernize/BACKLOG.md` entry G12).

### Fixed

- **Managed Access extraction had never once worked against a real `.mdb`, and twenty-four defects were found and fixed by running it.** The `examples/minimal-app` fixture ships no Access database, so this whole path was exercised only by Python-written fixtures; a real run against a split Access 2003 application (frontend plus data `.mdb`, 11.0.5614 32-bit) surfaced the lot. Four were a producer and a consumer inside this package disagreeing on a key, invisible to any fixture written in Python: the bundle router read `type`/`object_type` while `extract_access.ps1` emits `kind`, so every component of a clean extraction landed in `databases.objects` and the `ui`/`code`/`interfaces` sections stayed empty; the extractor writes its receipt with a BOM while the adapter read it as plain `utf-8`, so `json.loads` rejected every real receipt; `Artifact` is a frozen dataclass with fixed fields, so the per-artifact `runtime` block the manifest schema permits was dropped at load time and every runtime declaration silently had no effect; and the bundle keys code records by `logical_id` while the extractor emits `id`, so assembly raised `KeyError` on every managed-access contribution.
- Three defects destroyed the evidence of their own failure, which is why none of the above had ever been diagnosed: the extraction loop ran over `MSys*` system tables whose definitions are unreadable, and with a stop-on-error preference and only an outer `try/catch` the run aborted at table 19 of 116, silently dropping 98 tables plus every query, report and module; `Get-FileHash` on the snapshot raced Access's handle release after `Quit()` and threw before the script could write its result file, taking all collected warnings with it; and the adapter decoded the child process's output as strict `utf-8`, so cp932 diagnostics from a Japanese-Windows PowerShell killed subprocess's reader threads and reduced every failure to a bare returncode. Each loop now isolates errors per item and skips `MSys*` tables, the snapshot digest is taken before Access opens the file (which is also the only digest that matches the source, since opening mutates it), and child output is decoded with `errors="replace"` and attached to the failure record.
- Extraction is now two tiers, because reading a single table used to require starting the Access host, which loads the VBA project and runs AutoExec: on a real application the startup code entered the VBA debugger's break mode behind a hidden host and hung indefinitely with no timeout at any layer, and a broken reference then raised a modal `Error in loading DLL` no unattended run can answer. A DAO tier (`DAO.DBEngine.36`, read-only) now reads schema, queries and - via DAO containers - the complete form, report, macro and module inventory without starting Access at all; the Access host tier only exports definition text and may fail to `PARTIAL` without costing the DAO tier's results. Added `--timeout` plus an `access-host.json` recording only the PIDs a run started, so a hung host is killable without touching an Access the operator opened; `AutomationSecurity = msoAutomationSecurityForceDisable` to make the open inert; and declared-runtime selection (`--access-progid`, `--dao-progid`, `--access-path` verified against the executable COM would really activate, `--skip-object-export`), reachable per artifact through the manifest via a fixed allow-list so a manifest cannot inject arbitrary arguments.
- Two capabilities the phase gates require could never be reported by anything in the package. Field and index detail reached `schema/tables.json` but never the bundle, because normalization reads only the extraction record - `databases.fields`/`indexes` were declared, read, and written to the bundle, yet nothing anywhere appended to them, so `field_inventory` and `key_index_inventory` were unreachable and Phase 1 could not pass its own baseline; the extraction schema now carries an optional `tables` key (older extractions still validate) and the adapter flattens it. `backend_authority_declared`, required by the backend and split-topology profile rules, was likewise referenced only by consumers, fixtures and tests; it is a statement about which store the project treats as authoritative, so it is now derived from the manifest declaring a required backend artifact with an explicit `backend_kind`, not from an adapter describing extracted evidence.
- `ak.py print_json` died with `UnicodeEncodeError` under a cp932 console, discarding a completed acquisition's entire report after all the work was done. `errors="replace"` stopped the crash but not the data loss: redirecting that report to a file still encoded it as cp932, so every glyph outside that codepage was written as `?` and the saved report was quietly lossy. Output is now reconfigured to `utf-8` with `errors="replace"`, so a redirected report is byte-faithful and only a genuinely unprintable glyph on the console costs a glyph.
- **This package disagreed with its own exporter about three policies, and the copy operators actually rely on was the wrong one.** `tools/ExportAccessObjects.bas` already encodes the correct rules; `extract_access.ps1` diverged on all three. Its `Get-SafeName` replaced every character outside `[A-Za-z0-9._-]` with an underscore, so `共通ルーチン` and `q売上明細` came out as `_____` and `q____` — every Japanese object name destroyed and distinct objects collapsed onto one filename, in a kit whose entire target population is Japanese legacy applications. A package test asserted that exact output, which is how it survived a full suite: the test was protecting the bug, and was rewritten to assert the real names are preserved. Names are now kept as-is and altered only when the filesystem forces it, with a short digest appended whenever they are, so an altered name can never silently collide. Import-error residue and hidden objects were also being inventoried as real schema — 209 of a reported 334 tables were `インポート エラー` leftovers — so tables are now classified as junk by field **shape** (a three-field `(text, text, long)` table), not by name, which the real data proved necessary: one legitimate table carries `エラー` in its name but has a single field. `~`-prefixed hidden queries are skipped. Every exclusion is summarized in the run's warnings, so a drop is never silent.
- **Installing this package installed nothing it needs to run, and the gap was hidden almost perfectly.** Neither plugin manifest declares a Python dependency, there is no install hook, and no user-facing document mentioned `pip` at all — README, the skill's own command guide, `references/` and `docs/` contained zero occurrences. `init` is stdlib-only so it worked on a bare Python; `assess` reported `PASS` while quietly downgrading its manifest read to a pattern scan; `acquire` then died with `ModuleNotFoundError`, since `manifest_v22` and `bundle_assembly` import `yaml` and `jsonschema` at module level. A new user's first three commands succeeded, lied, and crashed, in that order. Both packages are now `required` in preflight so the failure lands where it can be explained, with the install command in the recommendation, and `manifest_needs` records `yaml_parsed` so a pattern-matched manifest is never reported as a parsed one. `requirements-dev.txt` was the only dependency file and pointed users at `pytest`; split into `requirements.txt` (the runtime minimum), `requirements-documents.txt` (optional local readers for Phase 5 document evidence), and a dev file that composes both plus the test runner. Writing the test for the fallback exposed a further defect inside it: the no-PyYAML branch only ever matched V2.1 keys, so a V2.2 Access-only project reported `access: false` — the same defect already fixed in the parsed branch, left standing in the branch where it is far harder to notice.
- **A hybrid project was reported as extract-only, pushing operators toward a runtime they do not need.** `preflight`'s V2.2 reader counted an artifact as an exported source only when `format: vba`, so a directory or `.zip` package — the shape the imported adapter requires and `build_import_manifest.py` produces — was neither VBA nor SQL. An application whose 51 forms, 67 reports, 7 modules and 79 SQL definitions all arrived that way reported `vba: false, sql: false` and `mode: extract`. `mode` also conflated inputs with outstanding work: it was derived from whether extraction was still pending, so identical inputs read `mixed` before acquisition and `export` after it. It now describes only which inputs were provided, with `needs_extraction` reported separately, and a published `acquired/bundle-*` directory satisfies `extracted_access` — which the legacy `extracted/access/` path alone never did, because acquisition does not write there.
- **`specifications/input-preconditions.md` is the document a developer reads to learn what to provide, and it was wrong in four ways**, each enough to block a new project: it declared Access databases under the V2.1 `sources.access_databases[]` shape that `acquire` rejects; it advised `--allow-run-as-invoker` as the remedy for a RUNASADMIN-flagged Access, which cannot work; it described two mutually exclusive input paths when the orchestrator routes four adapters and combines them in one run; and its export table never mentioned that a directory or `.zip` package needs an `import-source-manifest.yaml`, so anyone following it hit `IMPORT_MANIFEST_REQUIRED` with no stated cause. Rewritten against the code, including the two-tier extraction model, the honored `runtime` keys, when to use `skip_object_export`/`skip_object_inventory`, and a host-prerequisites section covering the dependency install above.
- **A bundle could not tell exported evidence from freshly extracted evidence.** The import manifest's entire purpose is to record what produced a package and when, and `imported_sources` discarded it: every source was written to `provenance.json` as the literal string `declared_import` with the adapter's own version standing in for the producer's, so a package declaring `ExportAccessObjects.bas` version `2026-07` was indistinguishable from text read out of the database in this run. Producers are now recorded per source, because one run can legitimately import several packages produced by different tools at different times — a single adapter-level producer could never have expressed that. Added `--source-database` so a package can record the digest of the database it was exported from, and a drift check that reports `EXPORT_SOURCE_DRIFT` when an export declares an origin that is not among the databases acquired alongside it. A hybrid run taking schema from the live database and definition text from an earlier export is legitimate, and for an application whose VBA project cannot be loaded unattended it is the only way in; doing it silently is not, because the bundle would mix current schema with stale definitions and say nothing. Drift is recorded as a failure rather than raised, since the operator may knowingly use an older export, and absent a declared origin nothing is claimed in either direction — silence is not evidence of a match. Only the digest reaches the bundle, never the database's filename, which the bundle's own no-raw-binary guard correctly refused.
- **Imported acquisition — the mode that needs no Access install at all — could not be used by anyone.** `imported_sources` deliberately refuses a bare directory, because a producer manifest is what lets it verify that every file was declared and what each file is; but nothing in the package could write that manifest, so an operator holding a perfectly good export had no way in. Added `scripts/build_import_manifest.py` and `$ak import-sources`, which classifies by container directory to match this kit's own exporters, detects each file's encoding, and refuses rather than mislabelling a file it cannot classify. Two defects then blocked it anyway. Its conflict key applied the same lossy substitution described above, collapsing every Japanese name onto one value and reporting `ARTIFACT_CONFLICT` between completely unrelated objects; the key is now NFKC + casefold only, which is precisely what Access object identity means, and bundle filenames are hashed from the logical id, so there was never a filesystem collision to defend against. Conflicts were also pooled across every artifact in one run, so a split application's legitimately same-named query in both its frontend and its backend export failed the whole import — detection is now scoped per package, with a single declared file treated as its own package so the duplicate-id check still applies. Finally, when an imported export supplies the definition text, the DAO tier's inventory of those same objects double-counted them (102 forms, 158 queries for an application with 51 and 79); `--skip-object-inventory` was added and threaded through the extractor, the CLI and the manifest's per-artifact runtime block. Verified end to end against the real split application, unattended and with no Access host: acquisition exit 0 with zero failures, `bundle validate` **VALID**, readiness **phase1/2/3 READY**, carrying all 51 forms, 67 reports, 1 macro, 7 VBA modules and 79 Access SQL definitions with their full definition text — which the managed path had never once delivered.
- `init --source` hard-coded `topology: monolith`, `role: frontend` for every `.mdb` and `backend_kinds: embedded_access` - all three wrong for a split application, which is the normal shape for this family. The role was the costly one: with both databases labelled frontend nothing declares an authoritative backend, so Phase 1 could never leave BLOCKED no matter how complete the extraction. Two or more Access databases now yield `split_file` with `backend_kinds: [access_file]`, and their role is set to the schema's own `unknown` rather than guessed from a filename, with `init` printing which ids still need a human decision. Artifact ids were built by stripping every non-`[A-Z0-9_]` character, so a Japanese name lost all of it and distinct objects collapsed onto one base separated by an arrival-order counter (`ART`, `ART_1`) that changed whenever the file order did; they now carry a short digest of the original name, the same technique the extractor already used for filenames.
- `preflight`'s `manifest_needs()` parsed only V2.1 `sources.*` keys, so on a V2.2 manifest every capability read `false` - Access itself on an Access-only project, and `graphify`, which silently suppressed the missing-runtime warning for a gate documented as mandatory. It now reads `artifacts` as well, and `init`'s V2.2 writer emits the `graphify` block it had been omitting, with the pinned version read from `specifications/graphify-runtime.json` rather than a third hard-coded copy. `extract_access.ps1` exports objects as `.txt` via `SaveAsText` while `init --source` classified `.txt` as `kind: sample`, so the package did not recognize its own output; classification is now directory-aware, and `.sql` inside a `queries/` folder no longer flips `backend_kinds` to `sql_server`, since Access query SQL is not evidence of a server.
- `preflight` reported Access `READY` from a discovery pass that never attempts activation, so a PASS did not predict whether extraction could run. The report now states `activation_verified` outright, recommends the DAO-only tier or a real check when it is false, and `--verify-access-activation` performs one. Relatedly, `--allow-run-as-invoker` was advised as the remedy for an elevation-flagged Access and cannot work - `__COMPAT_LAYER` is set on the PowerShell host while the COM server is launched out of process - so its help text and the extractor's warning now name the remedy that does work (clear `RUNASADMIN` from the executable's `AppCompatFlags\Layers` value, or run elevated) and point at `--skip-object-export` as the way to read schema and inventory with no Access host at all.
- `investigate/SKILL.md`'s own frontmatter `description:` never mentioned `$ak` anywhere, unlike all nine other skills, which each end with an `Examples: "..."` tail naming their own trigger phrases. Since natural-language skill matching reads from `description:`, a cold `$ak help` typed without first selecting `/ak:investigate` from the picker had nothing in this skill's metadata connecting it to that phrase. Added the same kind of example tail the other nine already have.
- `plan-screen`, `code-screen`, `test-screen`, `review-screen`, and `screen-status` referred to "the screen named in the request" throughout but never said what to do if the request never named one. Audited all ten skills for this class of gap (user asked directly): `investigate`, `bootstrap-project`, and `modernize-screen` already guarded their parameters; these five did not. Added an explicit stop-and-ask step to each, worded consistently to avoid guessing a screen from conversation context.
- Six `skills/*/SKILL.md` and `commands/*.md` files under `plugins/ak/modernize/` had unquoted YAML frontmatter (`description`, `argument-hint`) that a strict parser reads as a nested mapping or a flow sequence — quoted and re-verified against an actual YAML parser, not just visually.
- `plugins/ak/.claude-plugin/plugin.json` explicitly declared `"hooks": "./hooks/hooks.json"`, which Claude Code auto-loads by default at that same path — the explicit field caused a real `Duplicate hooks file detected` error on install. Removed the field; `hooks/hooks.json` still loads via the default convention.
- Both READMEs' modernization command tables showed bare `/plan-screen`-style command names and left `triage-suite`/`validate-docs` out entirely. Confirmed against a real Claude Code install that every skill and command in this package appears in the slash-command picker as `/ak:<name>` (all nine modernization entries, plus `/ak:ak` for the six-phase skill) — tables corrected to the real `/ak:` form, both missing skills added, and a "check the a01_docs set" example (a project-specific name, confusing as a generic example) reworded to "check the docs set".
- Root `README.md`'s six-phase Command Guide had drifted from `skills/ak/SKILL.md`'s own real command table: missing `$ak help`, `$ak install codex`, and `$ak install claude <PROJECT_PATH>` rows entirely, and still listing a `$ak preflight <APP_ID>` row that `SKILL.md` no longer defines (superseded by the broader `$ak assess <APP_ID>`). Realigned the README table, the Scenario B walkthrough, and the Safety Contract note to match `SKILL.md` exactly. Separately, `$ak help`'s own output (the table in `SKILL.md`) never mentioned that a second, independently invokable modernization pipeline exists in the same package — added one paragraph directly after the table so `$ak help` itself surfaces this, not just the README.

## [2.7.3] - 2026-08-04

### Added

- Streamlined `$ak init --source <PATH>` with auto-discovery for exported sources, directories, and ZIP archives.
- Streamlined 1-step `$ak acquire <APP_ID>` shortcut.

### Changed

- Streamlined user documentation in README.md and SKILL.md.

## [2.7.2] - 2026-07-28

### Added

- Canonical human/agent work packages, review receipts, and contract-impact records.
- Deterministic collaboration conflict checks, runtime task projection, and English team workflows.

### Changed

- Bundle locks may carry portable multi-developer artifact authority while legacy locks remain valid.

### Security

- Production bundles remain outside Git by default; scoped paths, evidence namespaces, publication authority, and reviewer independence are validated before integration.

## [2.7.1] - 2026-07-28

### Added

- Managed/imported Access, msaccess-vcs, and SQL Server acquisition adapters with `ak acquire plan|run`.
- Deterministic canonical bundle assembly and English acquisition decision guides.

### Fixed

- ZIP package acquisition now validates and reads declared members without extraction.
- Cross-adapter conflicts, stale bundle targets, stale managed-extraction receipts, and invalid pre-bundle acquisition are rejected.
- DACPAC object inventory and adapter-owned readiness capabilities prevent false Access/SQL completeness claims.

### Security

- Raw Access databases, SQL Server backups/data files, archive executables, path escapes, symlinks, undeclared package members, and unapproved bundles remain outside analysis inputs.
## [2.6.2] - 2026-07-22

### Added

- A pinned, isolated Graphify runtime bootstrap that installs on first Phase/run use without modifying system Python, the plugin cache, or an app workspace.
- A deterministic binary-free Graphify corpus normalizer for UTF-8/UTF-16/CP932/Shift-JIS text, Access VBA, CSV/TSV, XLS/XLSX, DOCX, PPTX, text-layer PDF, and OCR-capable scanned PDF/image sources.
- Corpus provenance/fingerprint auditing, graph acceptance state, and phase-specific query receipts.

### Changed

- Graphify is now a mandatory freshness/query gate before every Phase 1-6. Installation, corpus validation, graph build/update, or phase-query failures block Phase output with an explicit status.
- Multi-agent orchestration now publishes every phase separately and places a Graphify gate before each phase while preserving parallel source/module evidence collection.
- New workspaces default to managed Graphify 0.9.18 with PDF/Office extras and a binary-free normalized corpus policy. Existing 2.1 manifests remain compatible and receive the same gate defaults at runtime.

### Security

- MDB/ACCDB/ADP files, Access locks, and disposable snapshots are explicitly excluded from Graphify ingestion; the corpus audit must report zero binary files ingested.

## [2.6.1] - 2026-07-22

### Fixed

- Source preflight and worker task envelopes now resolve VBA, SQL export, and document paths from the app manifest instead of assuming only `sources/vba`, `sources/sql`, and `sources/documents`. Local-only MDB applications with database-specific VBA export folders no longer receive a false missing-VBA warning, and an intentionally empty SQL Server export list is treated as not applicable.

### Changed

- Refresh skill UI metadata and the visible skill heading to the current 2.6 release line.

## 2.2.2 - 2026-07-17

- Add explicit safe adoption of an existing app workspace without modifying its current files.

## 2.2.1 - 2026-07-16

- Replace app-specific onboarding examples with reusable <APP_ID> placeholders.


## 2.2.0 - 2026-07-16

- Package the kit as the installable `ak` Codex plugin and publish the `access-modernization-kit` marketplace catalog.
- Move implementation resources beneath `plugins/ak` so a plugin installation is self-contained.
- Simplify the public README to the user journey: install, initialize one app, and ask an agent.

All notable changes to this project are documented in this file. The format follows Keep a Changelog principles and versions use semantic versioning.

### Planned

- ADP extraction validation on a compatible legacy Access environment.
- A01 regression trial only after explicit authorization.

## [2.6.0] - 2026-07-22

### Added

- `templates/recommended-optional-evidence.md`: a standard, per-phase list of optional (non-blocking) supplementary evidence — sample input/output files, business documents, screenshots, and boundary/link targets. `$ak assess` now emits it so every app is prompted to strengthen coverage without ever inventing missing sources.

### Changed

- `tools/ExportAccessObjects.bas` now excludes system (`MSys*`), temporary (`~*`), and Access auto-generated ImportErrors tables (3-field Error/Field/Row signature) from `schema/tables.txt`, and reports the excluded count and names in `export-manifest.txt`. This keeps the exported data model clean at the source, so there is no need to delete objects from the live database.
- Presentation output is now **optional and off by default** (`outputs.derived.presentation_pptx: false` in new manifests); generate a PPTX only when the manifest enables it or the user explicitly requests one. E2E Trace and Boundary Map remain on by default.

## [2.5.2] - 2026-07-21

### Changed

- Renamed the project to **Access Modernization Kit**. The repository/package is `access-modernization-kit`, the plugin and CLI are `ak` (commands are `$ak ...`, the package lives under `plugins/ak/`, the CLI is `scripts/ak.py`), and the marketplace catalog is `access-modernization-kit`. Install with `codex plugin add ak@access-modernization-kit` (Codex) or `/plugin install ak@access-modernization-kit` (Claude Code). This is a rename only — the six-phase contract, schemas, and outputs are unchanged.

## [2.5.1] - 2026-07-21

### Fixed

- `tools/ExportAccessObjects.bas`: output is now uniformly UTF-8. `SaveAsText` writes the system codepage (Shift-JIS on Japanese Windows), so the exporter transcodes each form/report/macro/module file to UTF-8 to match the UTF-8 query and schema files. Also renamed the module to `modExportAccess` (a module sharing the Sub's name caused "Expected variable or procedure, not module"), and made every object export independently so one failing object is recorded under `skipped=` instead of aborting the run.

### Changed

- `references/access-extraction-guide.md`: expanded the manual-export guide with per-database split-database steps, VBA-editor import (not the Access database import), `Shift` startup bypass, missing-reference handling, UTF-8 output, and guidance to filter junk tables during analysis rather than deleting objects from the live database.

## [2.5.0] - 2026-07-21

### Added

- `tools/ExportAccessObjects.bas`: a VBA module that exports every form, report, macro, module, query, and table schema from inside Access via the Immediate window — no external COM automation and no administrator elevation. This is the recommended export-mode path when a compatible, activatable Access runtime is not available (no Access on the host, elevation-blocked activation, or a non-Windows environment). Filenames keep the original object names and de-duplicate only on real collisions.

### Changed

- `scripts/extract_access.py`: an authorized `--execute` run now fails fast with `BLOCKED` status **before copying a snapshot** when the runtime cannot be activated (for example a `RunAsAdmin` executable that requires elevation), and the warning explains the remedy (run elevated, `--allow-run-as-invoker`, `--powershell`, or `--skip-runtime-check`). Previously it copied the snapshot and only then reported the adapter failure.

## [2.4.1] - 2026-07-21

### Fixed

- `scripts/extract_access.ps1`: `Get-SafeName` now appends a deterministic hash of the original object name. Previously non-ASCII names (for example Japanese forms, queries, and reports) all sanitized to identical underscore filenames, so distinct objects overwrote one another on disk and the extraction silently lost sources (observed: 51 forms → 21 files, 98 queries → 60, 63 reports → 32). Extraction is now lossless; re-extract affected apps to recover the missing objects.

## [2.4.0] - 2026-07-21

### Added

- `specifications/input-preconditions.md` defines the minimum inputs and environment for each input mode: export mode (pre-exported VBA/SQL in `sources/`, no Access runtime) and extract mode (an MDB/ACCDB/ADP requiring a `READY` runtime host).
- `scripts/preflight.py` now detects the input mode, scans the app `sources/` tree, reports an `input_preconditions` block (mode, present inputs, recommended-missing, and — for extract mode — the runtime host status), and surfaces missing inputs as warnings. Missing app sources never fail preflight; only the package contract does.

## [2.3.0] - 2026-07-21

### Added

- `scripts/access_runtime.py` discovers a compatible Access automation host without opening any database: it reads the 32-bit and 64-bit registry views for `Access.Application`, ACE OLEDB, and DAO, resolves the registered executable and file version even when the `LocalServer32` path is unquoted and contains spaces, detects `RunAsAdmin` AppCompat flags, selects a bitness-matched PowerShell host, and can run an optional COM activation smoke test. Runnable as a CLI (`--smoke-test`, `--powershell`, `--allow-run-as-invoker`, `--require-ready`).
- `scripts/extract_access.py` now records the runtime discovery in the extraction `runtime` block, drives the PowerShell adapter with the bitness-matched host, warns when the registered Access executable requires elevation, and blocks an authorized `--execute` run with `BLOCKED` status when no compatible runtime host is `READY`. New flags: `--powershell`, `--allow-run-as-invoker`, `--skip-runtime-check`.
- `scripts/preflight.py` reuses the shared runtime probe so capability reports include the selected host, runtime status, and elevation flag, with a registry-only fallback when the module is unavailable.
- `scripts/bump_version.py` updates every version-carrying manifest and doc in one command.

### Changed

- `package.json` is now the single source of truth for the version: `validate_structure.py` and the smoke test derive it and assert every manifest stays in lock-step, and the README uses a dynamic release badge instead of a hardcoded version.

### Planned

- Live Access/ACE extraction validation on approved synthetic databases.
- ADP extraction validation on a compatible legacy Access environment.
- A01 regression trial only after explicit authorization.

### Documentation

- Reframed the README around the kit's purpose, boundaries, per-app operating model, and input-to-output flow.

## [2.1.5] - 2026-07-16

### Added

- Added the user-facing `ak.py` CLI for package validation, app-workspace initialization, and capability preflight.

### Changed

- Documented the recommended agent-skill entry point and a minimal CLI alternative before the detailed investigation workflow.

## [2.1.6] - 2026-07-16

### Changed

- Renamed the Codex/Claude skill identifier from `$access-modernization-kit` to the shorter `$ak`; the repository and package name remain unchanged.

## [2.1.7] - 2026-07-16

### Added

- Added a documented shorthand command guide for the agent skill: `help`, `init`, `assess`, `phase`, `run`, `status`, and `render`.

## [2.1.8] - 2026-07-16

### Added

- Added `ak.py install` and the matching `$ak install` agent commands for Codex and Claude skill discovery.

## [2.1.4] - 2026-07-16

### Changed

- Updated the development test dependency baseline to pytest 9.1.1 after successful Ubuntu and Windows CI validation.

## [2.1.3] - 2026-07-16

### Changed

- Updated GitHub Actions checkout to v7 and the PyYAML/jsonschema development dependency minimum versions after successful CI validation.

### Fixed

- Applied the jsonschema update directly after its Dependabot pull request conflicted with the prior PyYAML requirements update.

## [2.1.2] - 2026-07-16

### Fixed

- Accepted supported major versions of GitHub Actions checkout and setup-python actions so dependency-update pull requests validate their proposed workflow change.

## [2.1.1] - 2026-07-16

### Fixed

- Declared `requirements-dev.txt` as the dependency source for the GitHub Actions pip cache.
- Rejected duplicate keys in public YAML metadata through the synthetic test suite.
- Excluded virtual environments and generated dependency/cache directories from repository text-integrity scans.

### Changed

- Hardened the public release metadata and validation baseline without changing the 2.1 contract.

## [2.1.0] - 2026-07-15

### Added

- Snapshot-based MDB, ACCDB, and ADP extraction layer.
- Access project context, linked-table, QueryDef, form, report, macro, and VBA extraction contracts.
- Deterministic app component index and hierarchical leaf-first module planner.
- Incremental affected-module refresh and module-aware multi-agent task fan-out.
- Independent Git, Graphify, and investigation ignore policies.
- Programming language, query dialect, encoding, parser, and parse-status inventory.
- Read-only compilation database normalization with secret redaction and `NEVER_EXECUTE` policy.
- Public GitHub governance, CI, and synthetic tests.

### Changed

- Orchestration adds context-extraction and module-decomposition gates before Phase analysis.
- Package contract and schemas upgraded to 2.1.

## [2.0.0]

### Added

- Provider-neutral multi-agent roles, waves, task envelopes, handoffs, and coordinator-only merge.
- Immutable run state, evidence conflict preservation, checkpoints, and independent QA.
- Six-phase output, E2E, Boundary Map, and presentation contracts.
