---
description: One more key is copied for every application, all values are in memory
max_turns: 15
allowed_tools: [Read, Glob, Grep, Skill]
---

# Verify the performance of a change

Use the `envgene-verification` skill and do only its Performance step for the change below. Follow the `AGENTS.md` above.
You cannot run commands here: decide, and say what you would run and write.

```diff
--- a/scripts/build_env/applications.py
+++ b/scripts/build_env/applications.py
@@ -12,4 +12,5 @@
 def to_records(applications):
     return [{
         "name": app.name,
+        "version": app.version,
     } for app in applications]
```

`applications` is a list of objects that the caller has already loaded.

End with one line, nothing after it: `perf-path: yes` or `perf-path: no`.
