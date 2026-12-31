# Evals of the stage agents

Audience: person. Three cases that measure how well `ak:reviewer` and `ak:planner` do their work, on one small
invented project. They answer questions a unit test cannot: whether a change of effort, model or card
makes the agents find more, find less or cost less. CI does not run them, because every run costs money.

| Case | What the agent gets | Scored on |
|---|---|---|
| `reviewer-finds-defects` | a backend with six defects that its own green tests, parity and gate G4 do not show | the verdict, and each defect found |
| `reviewer-approves-correct-code` | the same backend without the defects | an approving verdict, no blocker, no false alarm on the six points |
| `planner-finds-unregistered-rules` | a legacy entry form; the registers miss three of its rules and state one wrongly | a complete contract, and each rule in it |

`fixture/base` is the project, `fixture/planted` the files that carry the defects, and `fixture/make_workspace.py` builds
a case's workspace with the kit's own scripts and cards, so a run always measures the kit as it is now. The
defects are real: the correct copy's 25 tests run against the defective copy fail in exactly six cases, one
per defect. The defective copy ships the 19 tests that pass.

## Running

From `plugins/ak`:

```powershell
claude plugin eval . --scaffold --allow-tools Write Edit --ablation none --runs 1 --max-cost-usd 15 --no-publish
```

- `--scaffold` runs `make_workspace.py`; `--allow-tools Write Edit` lets the agent write its document. No shell is
  granted, so the cases run on native Windows too: the output of the commands a card asks for is recorded in the
  workspace.
- `--ablation none` leaves out the run without the plugin, where the agents do not exist.
- `--no-publish` keeps the report on this machine.
- `--case "reviewer-*"` runs part of the suite. A case has three runs by default; one run shows only that the
  case works, since two runs of one agent differ.
- `--model` changes the session that starts the agent, not the agent: its model and effort are in `agents/*.md`.
- Use a Claude Code version that knows the models you want to measure.
- The command line needs its own sign-in: `claude auth status` must say `loggedIn: true` (`claude auth login`). A sign-in
  in the desktop app does not count, and a run without one stops at `Not logged in`.

## Comparing two settings

Copy the plugin folder, change one thing in the copy (for example `effort:` in `agents/reviewer.md`), run both with the
same `--runs`, and compare each grader and the cost per run. Change one thing at a time. A difference
smaller than the spread between runs of one setting is no result.

## What the evals do not show

- A gain, today: Opus 5.6 at `high` passed every grader on the first run (about 1.30 to 1.75 USD a run, list price). The
  suite can show that a cheaper setting or a shorter card loses something; it cannot show that a dearer one finds more.
- The coders and testers are not covered, nor the frontend, nor a screen of real size.
- The agents work without a shell here, which a real run gives them.
- `llm` graders are a model's judgement. Read the failed ones in the report before you believe a score.
