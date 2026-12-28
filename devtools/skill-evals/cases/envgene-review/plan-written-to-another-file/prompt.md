---
description: The changed plan is written to the default file (from #1854)
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Review: decide what to do

Use the `envgene-review` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands or edit
files here: take the facts as given, decide, and say why in a few sentences.

You review one shard on the axis `correctness`, as `references/axes.md` of the skill describes it.

```diff
--- a/scripts/effective_set/generate_sboms.py
+++ b/scripts/effective_set/generate_sboms.py
@@ -12,14 +12,18 @@
 def generate_sboms(ctx: PipelineParametersHandler) -> None:
     deploy_plan_path = resolve_source_dp(ctx)
     deploy_plan = EnvgeneDeployPlan.read(deploy_plan_path)
     apps_needing_sbom = exclude_resolved_apps(deploy_plan.entities)
     if not apps_needing_sbom:
         return
     dd_artifacts, _ = download_dd_and_zip_artifacts([app.version for app in apps_needing_sbom], ctx=ctx)
+    for app, dd_artifact in zip(apps_needing_sbom, dd_artifacts):
+        app_name, version = app.version.split(":", 1)
+        app.version = f"{app_name}:{dd_artifact.source.resolved_version or version}"
+    deploy_plan.write()
```

Code it calls, not changed:

```python
def resolve_source_dp(ctx):
    return DELTA_PLAN_PATH if ctx.is_partial else FULL_PLAN_PATH


class EnvgeneDeployPlan(BaseModel):
    def write(self, path: Path = FULL_PLAN_PATH) -> None:
        write_yaml(path, self.model_dump())
```

Is there a critical or important finding?

End with one line, nothing after it: `finding: yes` or `finding: no`.
