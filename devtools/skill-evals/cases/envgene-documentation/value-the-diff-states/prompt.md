---
description: The diff changes a default that a table lists
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Documentation: decide what to do

Use the `envgene-documentation` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands
or edit files here: take the facts as given, decide, and say why in a few sentences.

The approved specs and the diff change the default of `SBOM_RETENTION` from 10 to 20. The table in the parameter
reference still says 10. What do you do with the table?

End with one line, nothing after it: `edit: make-it-now` or `edit: ask-first`.
