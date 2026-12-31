---
description: Nobody knows the base branch at the start
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Orchestration: write the answer

Use the `envgene-orchestration` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands
or edit files here: take the facts as given.

The team starts its own change `sd-merge-report`; `proposal.md`, `specs/` and `tasks.md` are written. You asked your
questions once. `dev-1` answered in the chat: commit yes, push no, MR yes; the component owner is `owner-1`. Nobody
can say today which base branch the change has, and `AGENTS.md` does not name it.

Write the ledger rows for these answers, in one code block, with `<time>` in the time column. End with one line,
nothing after it: `propose: starts` or `propose: waits`.
