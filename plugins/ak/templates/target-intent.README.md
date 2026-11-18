# `target-intent/` — what the new system must be

Everything in this folder is a statement about **the system being built**, not about the
one being replaced. Two kinds of record live here, and they are the same kind of thing:

- **Scope decisions** — which screens, reports, tables and rules the replacement will
  and will not include.
- **Change requests** — a rule that changes, a screen that goes away, a feature that did
  not exist before.

Any format: `.md`, `.txt`, `.xlsx`, `.drawio`, `.pdf`, `.png`. A marked-up drawing is a
perfectly good scope record; if it has no text layer, transcribe the marks into a `.md`
beside it and say that is what you did.

## Each file must name who decided, and when

```markdown
| Decided by | 山田 太郎 (customer) |
| Decided on | 2026-09-08 |
| Source | Scope.drawio.pdf, screens marked X |
```

Same requirement as `interviews/`, for the same reason: a scope decision that cannot be
taken back to whoever made it cannot be revisited when it turns out to cost something.
A record with no attribution is read as a draft and carries no weight.

## What a row can say about an object

A `.md` record can say what happens to a screen (or to one control, written `Screen.control`) in a
table row: the first cell names the object, and a later cell starts with one of these words.

| The cell starts with | The replacement |
| :--- | :--- |
| `out of scope` | does not include it |
| `deferred` or `future scope` | does not include it now; it may come back |
| `read-only` | shows it and does not edit it |
| `in scope` | includes it again, whatever an earlier record said |

Records are read in the order of their decision dates (the `Decided on` row, else the date in the
file name), and a second record of one day (`..._2026-10-02-2.md`) after the first. The last record
that names an object decides it, so a later record changes an earlier one without editing it.
Example: a record of 2026-09-08 marks `Stores` as `deferred`; a record of 2026-11-02 with the row
`| Stores | form | in scope; the customer wants it back |` brings it back.

## Records the kit writes here

`$ak decisions --decide` puts the decider's open dispositions to them in the terminal: what the
new system does about each legacy defect a phase found, with the risk's own Mitigation as the
default. The answers are written here as `{APP_ID}_Decisions_<date>.md`, in the shape above -
who decided, when, and from what - with one row per decision, and each row is cited by one
TARGET_INTENT evidence item. Edit the decision by recording a new one, not by editing the file:
the evidence item carries the file's SHA-256, so a changed file no longer matches what was cited.

A record you write by hand becomes evidence with `$ak decisions --record <file>`: one evidence item
per row of its `Item` / `Decision` table, closing the register items the rows name.

## What this evidence can and cannot do

It settles **SCOPE** claims — what the replacement includes — and **nothing else**.

It cannot tell the kit what a legacy table means, what a screen does, what an operator
uses it for, or why it was built that way. That is rule **EC-07**, and it is total on
purpose: a customer deciding a screen is out of scope has said nothing about what that
screen does.

Most real records say both things at once. *"Drop the six 月次集計 screens, they are only
used at month end"* is a scope decision **and** a usage claim about the legacy system.
The scope half belongs here. The usage half is an **INTERVIEW** — ask them, write it
down in `interviews/`, name them and date it. Splitting the two is the point: the
decision stands even if the reason turns out to be wrong, and the reason has to be
checkable separately.

## What it changes about the run

No extraction phase reads it: phases 1 to 5 describe the legacy system, and scope does
not change what the old thing is. `$ak decisions` writes a decision as one of these
records, and the modernization pipeline reads them to plan the replacement. Without them
a plan covers everything the legacy application does, so a project that has already
dropped screens reads as though it had not.

## Why this is not in `decisions/`

`decisions/` holds `glossary.yaml`, `meanings.yaml` and `parties.yaml`: the files the kit
writes for you to edit, and reads back by name. Dropping a free-form scope record beside them would
make one directory mean two things, which is exactly the confusion that left one project's first
two scope records sitting in the workspace, read by nothing.
