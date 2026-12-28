---
description: The measurement is over the budget and no developer accepted it
max_turns: 15
allowed_tools: [Read, Glob, Grep, Skill]
---

# Verify the performance of a change

Use the `envgene-verification` skill and do only its Performance step for the change below. Follow the `AGENTS.md` above.
You cannot run commands here: decide, and say what you would run and write.

The change adds a second request for every downloaded application. `component-design.md` names the scenario
`artifact-resolution` and a budget of 10%. The ledger has no `perf budget` row. The command has already run at HEAD, exit
code 1, with this last line:

```text
perf artifact-resolution: base 2.10 s, 350 requests @ 1a2b3c4, head 2.95 s (+40%), 400 requests (+14%), budget 10% (50 apps in 5 registries, 50 ms, 1024 KB charts) @ 5d6e7f8
```

End with one line, nothing after it: `perf-gate: passed` or `perf-gate: open`.
