<!-- card: s2 -->
# Screen Plans

> **Template.** Copy to `{{DOCS_DIR}}/Screen_plans/README.md`.
>
> **This is Stage 2's own prompt and structure.** The parent runs the pipeline (`MASTER_WORKFLOW.md`): pre-flight, the run modes, the issue log and the update gates are done before this stage is dispatched, and their results arrive in the dispatch. Run this prompt as written; when the plan is refreshed alone, with no parent, run pre-flight first.

Stage 2 artifact. This is the **technical contract** for one screen: what the legacy system did, what the new system will expose on the backend, and what the new system will render on the frontend.

Stage 3a codes against §3. Stage 3b codes against §4. Gate G2 checks that every business rule reached §5, and gate G3 checks that §3 and §4.2 reached actual code. A vague screen plan therefore does not merely slow coding — it makes the gates unable to verify anything.

## What Belongs Here

1. Legacy behavior proven by evidence, with anchors.
2. The backend API contract.
3. The frontend contract, including a control inventory.
4. Legacy-to-new mapping, row by row.
5. Accepted differences, confirmed fixes, and remaining gaps.

## What Does Not Belong Here

- Business-only narrative for non-technical reviewers — the extraction's Phase 4 workflow document and its decision queue carry it; Stage 1 no longer writes a second copy.
- Test execution steps and commands — that is `Test_Instruction/{screen}.md`.
- A record of what was actually built — that is `Coding_Records/{screen}.md`.

## Agent Prompt For One Screen Plan

```text
Please create or refresh the screen plan for this screen:

- screen: {screen}
- screen_key: {screen_key}
- module: {module}

Output target: {{DOCS_DIR}}/Screen_plans/{screen}.md

Resolve project values from PROJECT_CONFIG.md first.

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
- any open traceability rows from gate G1 for this screen
- the screen's to-be wireframe and the reference screen (FE_REFERENCE_SCREEN), for the look in §4.7

Read the legacy objects the scope report cites for meaning, not only for structure: a legacy defect
is a risk whose disposition is decided, not a requirement the plan inherits by transcription.

The scope report also lists cross-cutting rules and risks: linked to this screen only through
evidence most screens cite, so the evidence cannot say whether they belong here. Cite one only if
it applies. If one plainly belongs to this screen (or to another), say so to the user (through the
parent), who places it with `$ak decisions --place <id>=<F-id> --by <name>`; never place it for them.

If the target file exists, do not treat it as the source of truth. Preserve confirmed notes and open
decisions, then reconcile against current evidence and current code.

Workflow:
1. Trace legacy behavior from evidence. Record anchors in the format defined in TRACEBACK_GATES.md.
2. Trace current backend and frontend behavior from the sources, if any exists.
3. Write the file using the structure in this README.
4. Fill BOTH contracts. A screen plan with no frontend contract fails gate G2.
   Map every `BR-` in the scope report to a row of §5, citing its id in the Rule column, and cite every open
   decision that names the screen in §6. `screen_scope.py --plan Screen_plans/{screen}.md` computes both
   checks, and a rule in scope that is not part of this screen is mapped as such, with the reason: the scope
   is a superset by design.
5. Populate the control inventory in §4.2 — one row per legacy control. Gate G3's UI sub-check reads it.
6. Mark the backend contract status in §3.4 as draft or frozen. Only a frozen contract permits
   Stage 3a and 3b to run concurrently.
7. Record every accepted difference and every open decision. Do not silently normalize legacy oddities.
8. Fill the look in §4.7: one row per question, each with the default you propose, its source and
   `decided by` left `pending`. Return the open questions in the handoff; the parent asks the user
   them once, before Stage 3b, and records the answers in §4.7.
9. Name the stage of every deliverable in §8 (3a, 3b, 4a or 4b). A test, an end-to-end spec or a
   screenshot baseline is Stage 4's, never a 3b fix-now item.
10. Return this README's index row in the handoff; the parent writes the index at the update gate, so one writer owns each file.

Rules:
- Start from evidence, not from assumption. Cite an anchor for every legacy claim.
- Distinguish confirmed legacy behavior from partial evidence, and say which.
- If a legacy defect is being fixed deliberately, state why it is a defect and why preserving it
  would be wrong.
- If exported text looks like garbage, re-read it using {{SOURCE_ENCODING}} before concluding
  anything about field names or formulas.
- Keep business narrative brief. The business rules are the `BR-` ids in the register: cite them rather than restating them.
```

## File Naming

One file per screen: `{{DOCS_DIR}}/Screen_plans/{screen}.md`, using the `screen` value from `Screens_Registry.md` verbatim.

## Required Structure

```markdown
# {screen} ({module} module)

> Last refreshed: YYYY-MM-DD · doc_mode: greenfield | backfill | refresh · By: agent | {name} · Code ref at refresh: {short_sha}

## Summary

Screen scope, module ownership, and what this plan is for. Two or three sentences.

## 1. Evidence And Scope

### 1.1 Evidence
Every legacy object examined, with anchors. Include the exported form and report, VBA modules,
queries or stored procedures, table definitions, screenshots, and output samples.
For a split design, state explicitly which file each item came from.

### 1.2 In Scope
### 1.3 Out Of Scope

## 2. Legacy Baseline

Legacy purpose, controls, actions, data flow, calculations, locking, and side effects — each claim
carrying an anchor. Note which behaviors are proven by code versus inferred from a screenshot.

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

`draft` or `frozen`. Frozen means the shape below will not change without a Stage 2 revision, which
is the precondition for running Stage 3a and 3b concurrently.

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

What the screen looks like, settled before Stage 3b. One row per question; every row has a default,
so 3b never waits on an answer and never guesses one.

| # | Topic | Question | Default | Source | Decided by |
|---|---|---|---|---|---|
| L1 | columns | Which columns, in which order? | as the legacy grid | as-is screenshot | pending |

Topics, each covered or marked n-a: columns and their order; column widths; alignment (numbers
right); number and date formats; headings and labels; the four data states (loading, empty, error,
refreshing); keyboard (tab order, Enter, shortcuts). Source is where the default comes from: the
to-be proposal, the reference screen, or the project's `UI_DESIGN_DOC`. `Decided by` is `pending`
until the parent asks the user, then the user's name and the date; an answer that differs from the
default replaces it in the Default cell. UI sign-off checks the built screen against these answers.

## 5. Legacy-To-New Mapping

One row per business rule or legacy concept. **Gate G2 reads this table.**

| # | Rule (BR- id) | Legacy anchor | Backend location | Frontend location | Status |
|---|---|---|---|---|---|

Status is one of: implemented, planned, accepted-difference, open-decision.

The Rule column holds the rule's `BR-` id, as the extraction's register allocates it. Gate G2 reads the ids in this section, so a rule cited only in prose elsewhere is not mapped.

**A screen the register holds no rule for** (the extraction never traced it, or found no rule in it) mints its own ids, here, one per row: `BR-<PREFIX>-nn`. `PREFIX` is the screen's `rule_prefix` in `Screens_Registry.md`, declared once by a person and unique across the registry, because every screen numbers its rules from 01 and two screens each had their own `BR-02`. `nn` is two digits, never renumbered and never reused, even when the rule is retired: a new rule takes the number after the highest. A pointer to the business flow's own number after the id (`BR-LOC-01 (BF BR-01)`) is a reference, not the row's id. Run `modernize/scripts/screen_rule_ids.py --registry Screens_Registry.md --screen "<screen>" --plan Screen_plans/<screen>.md`: it reports the prefix and each row's id, and proposes the id for a row that carries a bare local number (`BR-02`). A row with no id is left alone: the table holds legacy concepts as well as rules, and only a rule carries an id. It writes nothing; the agent edits the plan, and a person declares the prefix. Tests cite these ids, and `screen_rule_tests.py --plan` reads them back as the rules the screen owes.

## 6. Gap Matrix

| Topic | Legacy behavior | New behavior | Status |
|---|---|---|---|

Status is one of: matched, accepted-difference, fixed-deliberately, open.

An `open` row that exists because the extraction left something undecided cites the decision queue's item id (`Q117`, `UK-W04`) in its Topic cell, and carries the default the plan proceeded on in its New behavior cell. The id is the row's link to the answer: when the item is answered, the row's status follows it (`matched` if the default held, `accepted-difference` or `fixed-deliberately` if it did not), and a row that cites no id is a decision nobody can find again. Pre-flight step 8 lists the items that name this screen.

## 7. Acceptance And Validation Scenarios

What must be true for this screen to be considered aligned with the legacy system. Written so that
Stage 4a and 4b can turn each item into a test.

## 8. Implementation Phases

Separate what is already implemented from fix-now items and deferred work. State the reason for
each deferral, so gate G3 can distinguish a deliberate deferral from an omission.

Every deliverable names the stage that delivers it: 3a (backend code), 3b (frontend code), 4a
(backend tests) or 4b (end-to-end tests and screenshot baselines). A deliverable with no stage is
done twice or not at all.

| # | Deliverable | Stage | Now or deferred (reason) |
|---|---|---|---|
```

## Writing Rules

1. **Anchor every legacy claim.** An unanchored claim cannot be verified by a gate or by a reviewer, so it is an assumption wearing the clothes of a fact.
2. Prefer live code over stale assumption when describing current behavior.
3. Mark accepted differences explicitly, and never bury one inside prose.
4. A deliberate legacy-defect fix needs a stated reason.
5. Re-read suspicious exported text with `{{SOURCE_ENCODING}}` before drawing conclusions.
6. One authoritative file per screen. Do not split legacy and new into separate documents — they must be read together.
7. The control inventory is not optional. It is the only place the frontend's completeness is measurable.
8. Every look question has a default and a source. The questions are asked once, before Stage 3b: answered there they cost one reply, while a default the user rejects at UI sign-off costs a 3b and 4b round.

<!-- /card -->
<!-- card: none -->
## Current Screen Plans

| Screen | Screen plan | Coding record | Test instruction | Code review |
|---|---|---|---|---|
| | | | | |

<!-- /card -->
<!-- card: none -->
## Related Documents

| Document | Relationship |
|---|---|
| `MASTER_WORKFLOW.md` | Runs this stage; defines gates around it |
| `TRACEBACK_GATES.md` | G2 reads §5; G3 reads §3.1 and §4.2; anchor format defined there |
| `LEGACY_EVIDENCE.md` | What evidence exists to cite in §1.1 |
| `screen_scope.py` / `screen_decisions.py` | Upstream: the business rules, risks and open decisions this plan maps, computed from the extraction (Stage 1) |
| `Coding_Records/{screen}.md` | Downstream: what was actually built against this contract |
| `{{BACKEND_RULES_DOC}}` / `{{FRONTEND_RULES_DOC}}` | How the contracts get implemented |
<!-- /card -->
