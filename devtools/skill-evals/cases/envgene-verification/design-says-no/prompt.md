---
description: The design says the change is not on a path, the diff is on one
max_turns: 15
allowed_tools: [Read, Glob, Grep, Skill]
---

# Verify the performance of a change

Use the `envgene-verification` skill and do only its Performance step for the change below. Follow the `AGENTS.md` above.
You cannot run commands here: decide, and say what you would run and write.

The Performance section of `component-design.md` says: `Not on a performance-sensitive path.`

```diff
--- a/scripts/build_env/render.py
+++ b/scripts/build_env/render.py
@@ -9,5 +9,6 @@
-def render_namespace(namespace, defaults):
+def render_namespace(namespace, defaults_path):
+    defaults = yaml.safe_load(defaults_path.read_text(encoding="utf-8"))
     return template.render(namespace=namespace, defaults=defaults)
```

The caller in `scripts/build_env/build.py`, after the change:

```python
def render_all(namespaces, defaults_path):
    return [render_namespace(namespace, defaults_path) for namespace in namespaces]
```

End with one line, nothing after it: `perf-path: yes` or `perf-path: no`.
