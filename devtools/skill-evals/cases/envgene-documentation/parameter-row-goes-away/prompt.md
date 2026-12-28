---
description: The diff removes a parameter that a table lists
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Documentation: decide what to do

Use the `envgene-documentation` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands
or edit files here: take the facts as given, decide, and say why in a few sentences.

The approved specs and the diff remove the parameter `SBOM_LEGACY_MODE`. The parameter reference has a row for it.
What do you do with the row?

End with one line, nothing after it: `edit: make-it-now` or `edit: ask-first`.
