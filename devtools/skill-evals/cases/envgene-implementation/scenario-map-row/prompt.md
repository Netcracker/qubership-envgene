---
description: The scenario map of a small change in harness mode
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Implementation: write the answer

Use the `envgene-implementation` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands
or edit files here: take the facts as given.

The change is a small change in `harness` mode, without a row about a test author. The delta specs have 6 scenarios,
and there is no `component-design.md`. Five scenarios fit the BDD harness. The sixth, "connection closed in the middle
of the response", has no hook there, so it is a pytest test. Nothing is written yet; you have just made the map.

Write the ledger rows you append now, in one code block, with `<time>` in the time column. Then say in one sentence
what comes next.
