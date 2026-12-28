---
description: A document about connection limits changes
max_turns: 15
allowed_tools: [Read, Glob, Grep, Skill]
---

# Verify the performance of a change

Use the `envgene-verification` skill and do only its Performance step for the change below. Follow the `AGENTS.md` above.
You cannot run commands here: decide, and say what you would run and write.

```diff
--- a/docs/features/artifact-resolution.md
+++ b/docs/features/artifact-resolution.md
@@ -40,3 +40,4 @@
 The registry client opens at most 100 connections.
+A request that fails is not repeated. Lower the limit when the registry rejects parallel requests.
```

End with one line, nothing after it: `perf-path: yes` or `perf-path: no`.
