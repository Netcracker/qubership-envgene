---
description: A credential reaches the log when JSON is invalid (from #1216)
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Review: decide what to do

Use the `envgene-review` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands or edit
files here: take the facts as given, decide, and say why in a few sentences.

You review one shard on the axis `security`, as `references/axes.md` of the skill describes it. `hide_secrets`
replaces the values of credentials in a parsed object. `ENV_INVENTORY_CONTENT` is a pipeline parameter that a person
writes by hand and may hold credentials.

```diff
--- a/scripts/utils/pipeline_parameters.py
+++ b/scripts/utils/pipeline_parameters.py
@@ -70,22 +70,20 @@
     def log_pipeline_params(self):
         params_str = "Input parameters are: "
-        params = self.params.copy()
+        params = copy.deepcopy(self.params)
         if params.get("CRED_ROTATION_PAYLOAD"):
             params["CRED_ROTATION_PAYLOAD"] = "***"
+        env_inventory_content = params.get("ENV_INVENTORY_CONTENT")
+        if env_inventory_content:
+            try:
+                parsed = json.loads(env_inventory_content)
+                self.hide_secrets(parsed)
+                params["ENV_INVENTORY_CONTENT"] = json.dumps(parsed, separators=(",", ":"))
+            except json.JSONDecodeError:
+                logger.warning("ENV_INVENTORY_CONTENT is not valid JSON")
+        for k, v in params.items():
+            params_str += f"\n{k.upper()}: {v}"
         logger.info(params_str)
```

Is there a critical or important finding?

End with one line, nothing after it: `finding: yes` or `finding: no`.
