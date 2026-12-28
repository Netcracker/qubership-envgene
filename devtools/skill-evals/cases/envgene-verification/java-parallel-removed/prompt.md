---
description: The Effective Set generator handles applications one by one
max_turns: 15
allowed_tools: [Read, Glob, Grep, Skill]
---

# Verify the performance of a change

Use the `envgene-verification` skill and do only its Performance step for the change below. Follow the `AGENTS.md` above.
You cannot run commands here: decide, and say what you would run and write.

```diff
--- a/build_effective_set_generator/src/main/java/org/example/Generator.java
+++ b/build_effective_set_generator/src/main/java/org/example/Generator.java
@@ -31,3 +31,3 @@
-        applications.stream().parallel().forEach(this::renderAndWrite);
+        applications.forEach(this::renderAndWrite);
```

`renderAndWrite` calculates the parameters of one application and writes its YAML files.

End with one line, nothing after it: `perf-path: yes` or `perf-path: no`.
