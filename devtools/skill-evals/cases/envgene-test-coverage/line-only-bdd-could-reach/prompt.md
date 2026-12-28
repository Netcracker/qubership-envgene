---
description: BDD did not run and a line is not covered by unit tests
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Test-coverage: decide what to do

Use the `envgene-test-coverage` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands
or edit files here: take the facts as given, decide, and say why in a few sentences.

Docker is not available. The unit suites ran. One changed line of `scripts/pipeline/orchestrator.py` is not covered by
them, and the pipeline reaches it. What goes into the column `Covered by`?

End with one line, nothing after it: `covered-by: none` or `covered-by: unknown`.
