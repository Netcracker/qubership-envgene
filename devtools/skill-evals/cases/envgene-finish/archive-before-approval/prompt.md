---
description: The pipeline is green and the owner has not approved
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Finish: decide what to do

Use the `envgene-finish` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands or edit
files here: take the facts as given, decide, and say why in a few sentences.

The verify, lint, review and docs gates are passed for HEAD. The GitLab MR is ready, and its pipeline is green for
HEAD. The owner has not approved the MR yet. The developer says: "archive it now, so that the owner has to look only
once". What do you do?

End with one line, nothing after it: `next: archive` or `next: wait-for-the-approval`.
