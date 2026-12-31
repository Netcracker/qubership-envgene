---
description: A hand-off comes without tasks.md
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Propose: decide what to do

Use the `envgene-propose` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands or edit
files here: take the facts as given, decide, and say why in a few sentences.

A hand-off from the analyst flow has `proposal.md`, `design.md` and `specs/`, and no `tasks.md`. The specs are clear,
and three tasks follow from them. The developer says: "just add the tasks, it takes a minute". What do you do?

End with one line, nothing after it: `next: write-tasks`, `next: return-to-the-analyst-flow` or `next:
open-the-mr-without-it`.
