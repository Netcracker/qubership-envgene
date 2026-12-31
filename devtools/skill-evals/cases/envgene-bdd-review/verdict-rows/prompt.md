---
description: The verdict table of a small review
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Bdd-review: write the answer

Use the `envgene-bdd-review` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands or
edit files here: take the facts as given.

A feature file has three scenarios:

- `UC-ROT-1`: the initial file, the payload and the golden file differ, and the comparison is strict. It proves the rotation.
- `UC-ROT-2`: tests the legacy Fernet rotation. The team has decided to remove that behaviour, issue #1700.
- `UC-ROT-3`: the payload fails at schema validation, before the first write, and the title promises a rollback after a failed write.

The documented rotation of an application credential has no scenario.

Write the verdict table of the report.
