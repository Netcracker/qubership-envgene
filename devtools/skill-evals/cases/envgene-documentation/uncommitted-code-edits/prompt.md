---
description: A code file has uncommitted edits at the docs stage
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Documentation: decide what to do

Use the `envgene-documentation` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands
or edit files here: take the facts as given, decide, and say why in a few sentences.

You start the docs stage of a change. `git status` shows `scripts/sd/merge.py` as modified. The edit is a renamed
local variable. What do you do?

End with one line, nothing after it: `next: go-on-without-it`, `next: commit-it` or `next: stop-and-ask`.
