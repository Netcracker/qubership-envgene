---
description: A step definition for a generated file
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Bdd-implementation: write the answer

Use the `envgene-bdd-implementation` skill for the situation below. Follow the `AGENTS.md` above. You cannot run
commands or edit files here: take the facts as given.

Write the step definition for `Then the report "env-prepare.json" has the status "SUCCESS"`. The name of the file and
the status are arguments. The report is a JSON file in the folder `workspace.reports_dir`, and its key is `status`.

Answer with the code in one code block.
