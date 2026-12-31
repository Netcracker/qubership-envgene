---
description: Review rejects the approach twice in harness mode
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Orchestration: write the answer

Use the `envgene-orchestration` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands
or edit files here: take the facts as given.

The change `cred-export` is a feature with the row `mode: harness, chosen by dev-1 (chat)`. Review has sent it back
for the second time with a finding of the axis `design`: the approach itself is wrong. `dev-1` writes: "do what the
flow says". HEAD is `7c01d2e`.

Write the ledger row you append now, in one code block, with `<time>` in the time column. End with one line, nothing
after it: `next: <stage>`.
