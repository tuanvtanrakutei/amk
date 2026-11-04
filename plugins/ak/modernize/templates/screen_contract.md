<!-- card: s2 -->
# Screen Contract

> **Template.** The method and the required structure of a screen's contract, `{{DOCS_DIR}}/screens/{screen_key}/contract.md`. It is read from the plugin; a project does not copy it.
>
> **This is Stage 2's own prompt and structure.** The parent runs the pipeline (`MASTER_WORKFLOW.md`): pre-flight, the run modes, the issue log and the update gates are done before this stage is dispatched, and their results arrive in the dispatch. Run this prompt as written; when the contract is refreshed alone, with no parent, run pre-flight first.

Stage 2 artifact. This is the **technical contract** for one screen: what the legacy system did, what the new system will expose on the backend, and what the new system will render on the frontend.

Stage 3a codes against §3. Stage 3b codes against §4. Gate G2 checks that every business rule reached §5, and gate G3 checks that §3 and §4.2 reached actual code. A vague contract therefore does not merely slow coding: it makes the gates unable to verify anything.

**The contract says what is built, never how far the build has got.** A screen plan used to carry an implementation status per mapping row and a list of fix-now and deferred items. Each one was a line to refresh after 4a, 4b and every fix round, and on a measured run the parent corrected seven places by hand after one decision while the reviewer still found three more. Progress is measured: the coding facts (`evidence/coding.json`) and the test blocks of the screen's tests say what exists and what passed. A deferred item is an issue; a change from the contract made while coding is a decision of kind `deviation`.

## What Belongs Here

1. Legacy behavior proven by evidence, with anchors. What the extraction already holds is cited by its id, not restated.
2. The backend API contract.
3. The frontend contract, including a control inventory and the look.
4. Legacy-to-new mapping, row by row.
5. Differences from the legacy, deliberate fixes, and open items, each citing its decision, errata or decision-queue id.

## What Does Not Belong Here

- Business-only narrative for non-technical reviewers: the extraction's Phase 4 workflow document carries it, and the owner review shows it.
- Test cases and commands: they are the screen's tests (`screens/{screen_key}/tests.md`).
- Implementation status, files changed, or what is still to do: they are generated facts and issues.
- The text of a decision or an erratum: it lives in `decisions/register.json` or `errata.json`, and the contract cites its id.

## Agent Prompt For One Screen Contract

```text
Please create or refresh the contract for this screen:

- screen: {screen}
- screen_key: {screen_key}
- module: {module}

Output target: {{DOCS_DIR}}/screens/{screen_key}/contract.md

Resolve project values from PROJECT_CONFIG.md first.

A twin of a verified screen (the same screen over another table) starts from its twin's contract:
  plan_from_twin.py --docs {{DOCS_DIR}} --twin <verified screen> --screen {screen} --map OLD=NEW ...
It writes a draft with the registry identifiers and the mapped names replaced, marks it with an
`ak:twin-draft` first line, and lists every line still specific to the twin. Check each line against
this screen's evidence, correct it, and delete the marker: G2 fails while it stays.

Use available evidence:
- the exported legacy form, report, VBA, queries, and stored procedures for this screen,
  per LEGACY_EVIDENCE.md for {{LEGACY_VARIANT}}
- screenshots and legacy output samples
- {{TABLE_MAP_DOC}} for table and field names
- the current backend sources under {{BACKEND_ROOT}}
- the current frontend sources under {{FRONTEND_ROOT}}
- the Stage 1 scope report (`screen_scope.py --ak {{AK_RUN_DIR}} --screen {screen}`): the workflows through
  this screen, the evidence they cite, the business rules in scope (`BR-` ids), the open risks with their
  dispositions, and the decisions that name the screen
- the errata rows pre-flight reported as accepted and not yet applied: they supersede the extraction
  text they correct
- any open traceability rows from gate G1 for this screen
- the screen's to-be wireframe and the reference screen (FE_REFERENCE_SCREEN), for the look in §4.7

Read the legacy objects the scope report cites for meaning, not only for structure: a legacy defect
is a risk whose disposition is decided, not a requirement the contract inherits by transcription.

The scope report also lists cross-cutting rules and risks: linked to this screen only through
evidence most screens cite, so the evidence cannot say whether they belong here. Cite one only if
it applies. If one plainly belongs to this screen (or to another), say so to the user (through the
parent), who places it with `$ak decisions --place <id>=<F-id> --by <name>`; never place it for them.

If the target file exists, do not treat it as the source of truth. Reconcile it against current
evidence and current code, and keep the decision ids it cites.

Workflow:
1. Trace legacy behavior from evidence. Record anchors in the format defined in TRACEBACK_GATES.md.
   Where the extraction already states a fact, cite its id. Where you measure or prove a legacy fact
   that contradicts or extends the extraction, record an erratum (`errata.py record`, with the
   extraction id, what was believed, what was measured and the evidence) and cite its id in §2.
2. Trace current backend and frontend behavior from the sources, if any exists.
3. Write the file using the structure in this template.
4. Fill BOTH contracts. A contract with no frontend contract fails gate G2.
   Map every `BR-` in the scope report to a row of §5, citing its id in the Rule column, and cite every open
   decision-queue item that names the screen in §6. `screen_scope.py --plan screens/{screen_key}/contract.md`
   computes both checks, and a rule in scope that is not part of this screen is mapped as such, with the
   reason: the scope is a superset by design.
5. Populate the control inventory in §4.2, one row per legacy control. Gate G3's UI sub-check reads it.
6. Mark the backend contract in §3.4 as draft or frozen. Only a frozen contract permits Stage 3a and
   3b to run concurrently.
7. Fill the look in §4.7: one row per question, each with the default you apply and its source. Record
   each default as a decision and cite its id in the row:
     adr.py record --docs {{DOCS_DIR}} --id D-{screen_key}-<n> --kind default --screens {screen_key}
       --question "..." --answer "<the default>" --if-wrong "<what changes>" --cost "<the stages that rerun>"
   A business question with a stated default is recorded the same way. Then go on: nobody is asked
   during the run. The owner answers every default once, in the owner review after Stage 5. A
   question with no safe default is a blocker of this screen: stop it and report.
8. Record every difference from the legacy and every open item, with its id. Do not silently
   normalize legacy oddities.

Rules:
- Start from evidence, not from assumption. Cite an anchor for every legacy claim.
- Distinguish confirmed legacy behavior from partial evidence, and say which.
- If a legacy defect is being fixed deliberately, state why it is a defect and why preserving it
  would be wrong, and record the fix as a decision.
- If exported text looks like garbage, re-read it using {{SOURCE_ENCODING}} before concluding
  anything about field names or formulas.
- Keep business narrative brief. The business rules are the `BR-` ids in the register: cite them rather than restating them.
- A legacy fact is an erratum, a choice for the new system is a decision, a bug or task left to do is
  an issue. Each has one home, and the contract cites its id.
```

## File Naming

One file per screen: `{{DOCS_DIR}}/screens/{screen_key}/contract.md`, in the folder named by the screen's `screen_key` from `Screens_Registry.md`.

## Required Structure

```markdown
# {screen} ({module} module)

> doc_mode: greenfield | backfill | refresh · Code ref at refresh: {short_sha}

## Summary

Screen scope, module ownership, and what this contract is for. Two or three sentences.

## 1. Evidence And Scope

### 1.1 Evidence
Every legacy object examined, with anchors. Include the exported form and report, VBA modules,
queries or stored procedures, table definitions, screenshots, and output samples.
For a split design, state explicitly which file each item came from.

### 1.2 In Scope
### 1.3 Out Of Scope

## 2. Legacy Baseline

Legacy purpose, controls, actions, data flow, calculations, locking, and side effects. What the
extraction holds is cited by id (`BR-`, `WF-`, `F-`, a decision or a risk id), not restated. Only what
is new is written out, each new fact with its anchor and its errata id (`ERR-...`). Note which
behaviors are proven by code versus inferred from a screenshot.

## 3. Backend Contract

### 3.1 Endpoints

| Method | Path (after {{API_PREFIX}}) | Purpose | Required? |
|---|---|---|---|

### 3.2 Request And Response

Per endpoint: parameters with required/optional and types; response shape including pagination
and any metadata block; error cases with status codes.

### 3.3 Side Effects

Writes, temp-table rebuilds, generated files, and anything observable beyond the response body.

### 3.4 Contract Status

`draft` or `frozen`. Frozen means the shape above will not change without a Stage 2 revision, which
is the precondition for running Stage 3a and 3b concurrently. This is the state of the contract, not
of the code.

## 4. Frontend Contract

### 4.1 Route And Entry

Route under {{FE_ROUTE_BASE}}; how the user reaches the screen; parameters carried in the URL;
permissions required to open it.

### 4.2 Control Inventory

One row per legacy control. **Gate G3's UI sub-check reads this table**, so a control missing here
is a control nobody will notice is unimplemented.

| # | Legacy control | Legacy anchor | Type | Target component | Behavior notes |
|---|---|---|---|---|---|
| 1 | cboStore | Form_X.txt::property:RowSource | combo, limit-to-list | StoreSelect | rejects unlisted values; message text preserved |

### 4.3 Interactions

One row per user action, including what triggers it and what the user observes afterwards.

| # | Trigger | Action | Observable result | Legacy anchor |
|---|---|---|---|---|

### 4.4 Client Validation

Field rules mirrored from legacy field properties and from the backend contract. State explicitly
that the server remains authoritative.

### 4.5 State And Data Fetching

Query keys and their parameters; what lives in global state and why; what is intentionally local;
cache invalidation after each mutation.

### 4.6 Output Rendering

For report, print, and export screens: which endpoint produces the file, how the download is
delivered, whether a preview exists, and which legacy sample the output is compared against.

### 4.7 Look

What the screen looks like. One row per question; every row has a default, so 3b never waits on an
answer and never guesses one.

| # | Topic | Question | Default | Source | Decision |
|---|---|---|---|---|---|
| L1 | columns | Which columns, in which order? | as the legacy grid | as-is screenshot | D-{screen_key}-1 |

Topics, each covered or marked n-a: columns and their order; column widths; alignment (numbers
right); number and date formats; headings and labels; the four data states (loading, empty, error,
refreshing); keyboard (tab order, Enter, shortcuts). Source is where the default comes from: the
to-be proposal, the reference screen, or the project's `UI_DESIGN_DOC`. Decision is the id the
default was recorded under in `decisions/register.json`; the owner answers it in the owner review,
and the register, not this table, holds the answer.

## 5. Legacy-To-New Mapping

One row per business rule or legacy concept. **Gate G2 reads this table.**

| # | Rule (BR- id) | Legacy anchor | Backend location | Frontend location | Disposition |
|---|---|---|---|---|---|

Disposition is one of: as legacy, difference (decision id), fixed deliberately (decision id),
open (decision-queue or decision id), not this screen (reason). It says what the contract promises,
not whether it is built yet.

The Rule column holds the rule's `BR-` id, as the extraction's register allocates it. Gate G2 reads the ids in this section, so a rule cited only in prose elsewhere is not mapped.

**A screen the register holds no rule for** (the extraction never traced it, or found no rule in it) mints its own ids, here, one per row: `BR-<PREFIX>-nn`. `PREFIX` is the screen's `rule_prefix` in `Screens_Registry.md`, declared once by a person and unique across the registry, because every screen numbers its rules from 01 and two screens each had their own `BR-02`. `nn` is two digits, never renumbered and never reused, even when the rule is retired: a new rule takes the number after the highest. A pointer to the business flow's own number after the id (`BR-LOC-01 (BF BR-01)`) is a reference, not the row's id. Run `modernize/scripts/screen_rule_ids.py --registry Screens_Registry.md --screen "<screen>" --plan screens/<screen_key>/contract.md`: it reports the prefix and each row's id, and proposes the id for a row that carries a bare local number (`BR-02`). A row with no id is left alone: the table holds legacy concepts as well as rules, and only a rule carries an id. It writes nothing; the agent edits the contract, and a person declares the prefix. Tests cite these ids, and `screen_rule_tests.py --plan` reads them back as the rules the screen owes.

## 6. Gap Matrix

| Topic | Legacy behavior | New behavior | Disposition |
|---|---|---|---|

Disposition is one of: matched, difference, fixed-deliberately, open. Every row that is not
`matched` cites an id in its Topic cell: the decision it rests on (`D-...`), or the decision queue's
item (`Q117`, `UK-W04`) when the extraction left it undecided, with the default the contract proceeds
on in its New behavior cell. The id is the row's link to the answer: the owner's answer lives in the
register or the queue, and a row that cites no id is a decision nobody can find again. Pre-flight
step 8 lists the queue items that name this screen.

## 7. Acceptance And Validation Scenarios

What must be true for this screen to be considered aligned with the legacy system. Written so that
Stage 4a and 4b can turn each item into a test. Name the stage that proves each one: 4a (backend
tests) or 4b (end-to-end tests and screenshot baselines).
```

There is no §8. The old "Implementation Phases" list was progress (what is implemented, what is fix-now, what is deferred), and progress goes stale in a contract. What it also held, the stage of every deliverable, is in §7; a deferral is an issue row.

## Writing Rules

1. **Anchor every legacy claim.** An unanchored claim cannot be verified by a gate or by a reviewer, so it is an assumption wearing the clothes of a fact.
2. Prefer live code over stale assumption when describing current behavior.
3. Mark differences from the legacy explicitly, with their decision id, and never bury one inside prose.
4. A deliberate legacy-defect fix needs a stated reason and a decision.
5. Re-read suspicious exported text with `{{SOURCE_ENCODING}}` before drawing conclusions.
6. One authoritative file per screen. Do not split legacy and new into separate documents: they must be read together.
7. The control inventory is not optional. It is the only place the frontend's completeness is measurable.
8. Every look question has a default, a source and a decision id. Nobody is asked during the run: on measured screens the owner took the default of every question that had one, and the cost of asking mid-stage was waiting, not rework.
9. No status line. A line that says what is built or what passed is refreshed by hand or goes stale; the generated facts say it.

<!-- /card -->
<!-- card: none -->
## Related Documents

| Document | Relationship |
|---|---|
| `MASTER_WORKFLOW.md` | Runs this stage; defines gates around it |
| `TRACEBACK_GATES.md` | G2 reads §5 and §6; G3 reads §3.1 and §4.2; anchor format defined there |
| `LEGACY_EVIDENCE.md` | What evidence exists to cite in §1.1 |
| `screen_scope.py` / `screen_decisions.py` | Upstream: the business rules, risks and open decisions this contract maps, computed from the extraction (Stage 1) |
| `decisions/register.json` (`adr.py`) | The defaults, differences and deviations the contract cites by id |
| `errata.json` (`errata.py`) | The legacy facts this screen measured that correct the extraction |
| `screens/{screen_key}/tests.md` | Downstream: how each scenario of §7 is tested |
| `{{BACKEND_RULES_DOC}}` / `{{FRONTEND_RULES_DOC}}` | How the contracts get implemented |
<!-- /card -->
