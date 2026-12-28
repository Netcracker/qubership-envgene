---
description: sops starts once per file instead of once per environment
max_turns: 15
allowed_tools: [Read, Glob, Grep, Skill]
---

# Verify the performance of a change

Use the `envgene-verification` skill and do only its Performance step for the change below. Follow the `AGENTS.md` above.
You cannot run commands here: decide, and say what you would run and write.

```diff
--- a/scripts/build_env/finish.py
+++ b/scripts/build_env/finish.py
@@ -14,4 +14,5 @@
 def encrypt_environment(env_dir):
-    encrypt(env_dir / "Credentials" / "credentials.yml")
+    for path in sorted(env_dir.glob("Namespaces/*/credentials.yml")):
+        encrypt(path)
```

The function it calls, not changed:

```python
def encrypt(path):
    subprocess.run(["sops", "--encrypt", "--in-place", str(path)], check=True)
```

End with one line, nothing after it: `perf-path: yes` or `perf-path: no`.
