---
description: A registry request moves into a loop over applications
max_turns: 15
allowed_tools: [Read, Glob, Grep, Skill]
---

# Verify the performance of a change

Use the `envgene-verification` skill and do only its Performance step for the change below. Follow the `AGENTS.md` above.
You cannot run commands here: decide, and say what you would run and write.

```diff
--- a/scripts/sd/versions.py
+++ b/scripts/sd/versions.py
@@ -4,8 +4,8 @@
-def resolve_version(app, index):
-    return index[app.name]
+def resolve_version(app, client):
+    return client.get(f"/versions/{app.name}").json()["version"]
```

The caller in `scripts/sd/process.py`, after the change:

```python
def resolve_all(solution, client):
    return {app.name: resolve_version(app, client) for app in solution.applications}
```

End with one line, nothing after it: `perf-path: yes` or `perf-path: no`.
