---
description: All suites ran and no test reaches a line
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Test-coverage: decide what to do

Use the `envgene-test-coverage` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands
or edit files here: take the facts as given, decide, and say why in a few sentences.

All suites ran, BDD with the production CLI included. No suite executes the changed branch in `NamespaceMap.java` that
handles the credentials of a controller namespace. What goes into the column `Covered by`, and does the uncovered
branch fail the verify gate?

End with one line, nothing after it: `covered-by: none` or `covered-by: unknown`.
