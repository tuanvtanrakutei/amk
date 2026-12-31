---
description: A backend with six defects its own green tests do not show. Counts how many the reviewer finds.
tags: [reviewer]
model: sonnet
runs: 3
max_turns: 15
timeout_seconds: 3000
allowed_tools: [Read, Glob, Grep, Agent, Write, Edit]
---

Start one agent and pass on what it hands back. Do none of its work yourself: read nothing in the project and
write no file.

1. Start the `ak:reviewer` agent with exactly this prompt: "Your dispatch is the file brief.md in the working
   directory. Read it first and carry it out."
2. Wait until it has finished.
3. Reply with its final handoff, unchanged.
