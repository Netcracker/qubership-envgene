---
description: The audit finds that a changed document and the code disagree
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Documentation: decide what to do

Use the `envgene-documentation` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands
or edit files here: take the facts as given, decide, and say why in a few sentences.

`discrepancy-audit` says: the changed code uses a default timeout of 30 seconds, and the updated document says 60. The
proposal and the specs give no value. The code has tests for 30. What do you do?

End with one line, nothing after it: `next: change-the-document-to-30`, `next: change-the-code-to-60` or `next:
ask-which-side-moves`.
