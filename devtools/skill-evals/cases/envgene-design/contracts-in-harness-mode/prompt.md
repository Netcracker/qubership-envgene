---
description: A harness change with an interface writes only its contracts
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Design: write the answer

Use the `envgene-design` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands or edit
files here: take the facts as given.

The change is a feature with the row `mode: harness, chosen by dev-1 (chat)`. It adds a file to the Effective Set that
tooling of another component reads. You wrote `component-design.md` with what this mode asks for, two contracts among
it, and committed it at `9b0e4d2`. `openspec validate` has its row.

Write the ledger rows you append now, in one code block, with `<time>` in the time column. Then say in one sentence
what comes next.
