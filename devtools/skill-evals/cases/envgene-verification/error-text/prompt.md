---
description: The text of an error changes in a function that calls a registry
max_turns: 15
allowed_tools: [Read, Glob, Grep, Skill]
---

# Verify the performance of a change

Use the `envgene-verification` skill and do only its Performance step for the change below. Follow the `AGENTS.md` above.
You cannot run commands here: decide, and say what you would run and write.

```diff
--- a/scripts/effective_set/download.py
+++ b/scripts/effective_set/download.py
@@ -18,5 +18,5 @@
 async def download(session, app):
     response = await session.get(app.url)
     if response.status != 200:
-        raise ValueError("download failed")
+        raise ValueError(f"Chart of {app.name} was not downloaded from {app.url}: HTTP {response.status}")
```

`download` runs in `asyncio.gather` for every application.

End with one line, nothing after it: `perf-path: yes` or `perf-path: no`.
