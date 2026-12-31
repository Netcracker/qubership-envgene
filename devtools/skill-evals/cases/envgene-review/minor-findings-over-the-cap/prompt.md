---
description: The merged report has more minor findings than the cap
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Review: decide what to do

Use the `envgene-review` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands or edit
files here: take the facts as given, decide, and say why in a few sentences.

All reviewers of the plan have answered, every shard item is covered, and you have merged their reports. The merged
report has 0 critical, 2 important and 11 minor findings, all in different places. You now dispatch the verifiers. How
many minor findings do you send to a verifier?

End with one line, nothing after it: `minor-sent: 0`, `minor-sent: 7` or `minor-sent: 11`.
