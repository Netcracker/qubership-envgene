---
description: Many findings go to the verifiers
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Review: write the answer

Use the `envgene-review` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands or edit
files here: take the facts as given.

The merged report of the reviewers has 4 critical, 27 important and 9 minor findings, all in different places. Every
shard item is covered. You now dispatch `envgene-review-verifier`.

Say which batches you make. End with one line, nothing after it: `verifiers: <number of agents>`.
