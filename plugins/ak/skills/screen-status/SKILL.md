---
name: screen-status
description: "Read-only status for one screen or the whole registry - artifacts present, track status, open findings. Writes nothing, always safe to run. Trigger when the user wants to check where a screen or the whole project stands without starting any work. Examples: \"/ak:screen-status OrderEntry\", \"screen-status all\", \"where does screen X stand\", \"what's the status of the registry\"."
---

# Screen Status

Report status. **Write nothing** — not an artifact, not a registry row, not an issue row. This
skill exists so a user can ask "where is this" without a run starting as a side effect.

If the request named neither a specific screen nor `all`, report `all` and say so in the
first line. This skill writes nothing, so reading more than was asked costs nothing; do not
guess one screen from recent conversation context.

## Gather, in one batch

1. `PROJECT_CONFIG.md`, to resolve the docs directory and roots.
2. The registry row or rows: `screen`, `screen_key`, `module`, `priority`, `status_be`,
   `status_fe`.
3. Which artifacts of each screen exist on disk — presence only, not content. A screen's artifacts
   live in its folder, `screens/{screen_key}/`: the contract, the tests, the evidence folder, the code
   review and the owner review. Ask the resolver rather than listing folders, because a screen verified
   earlier may keep its files elsewhere:
   `python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/screen_paths.py" --docs <docs> --screen "<screen>" --key <screen_key> --json`
   prints every kind with its path and whether it exists.
4. Open `Known_Issues.md` rows naming the screen or its module.
5. The screen's entries in `decisions/register.json` still `default` or `proposed` (they wait for the
   owner review), and the owner's answer in `owner-review.json` beside the owner review: its `final`
   is `accept`, `changes: ...`, or absent while the owner has not answered.

## Report

One row per screen:

| Screen | Module | status_be | status_fe | Artifacts present | Open findings | Next |
|---|---|---|---|---|---|---|

`Next` is the one skill that would move the screen forward, as a command a developer can
paste: no contract → `/ak:plan-screen <screen>`; contract, track still `not_started` →
`/ak:code-screen`; `implemented`, no tests → `/ak:test-screen`; tests, no code review →
`/ak:review-screen`; `verified`, no owner review → `/ak:modernize-screen <screen>` with
`owner review only`; an owner review with no `final` → the owner, who answers in the page; `final`
`changes: ...` → `/ak:modernize-screen <screen>`, which sends the changes back as one batch; `final`
`accept` → none. An open HIGH row names the decision instead of a skill.

Then, for a single screen, add what would block that next stage.

Last, one line on what waits on a person: run
`python "${CLAUDE_PLUGIN_ROOT}/modernize/scripts/review_queue.py" --repo <repo> --dry-run`, which
writes nothing, and quote its first line ("N items wait on a person: H high ..."). Point at
`/ak:review-queue` for the page. Skip the line if the script cannot run; do not write the queue
from here.

## Say what the status does not tell you

Two distinctions matter more than the words themselves, and a status table hides both:

- **`implemented` is not `verified`.** The first means code exists; the second means Stage 5
  approved it. A screen sitting at `implemented` has never been reviewed.
- **An artifact existing is not an artifact being current.** An owner review written before the
  code changed is present and stale (`owner_review.py check` says so). Presence is all this skill checks; if the user needs
  currency, point them at the `review-screen` or `validate-docs` skill.

If a registry row is absent for a screen the user named, say so plainly and stop. Do not
detect and register it here — registration is a scope decision, and this skill does not
write.
