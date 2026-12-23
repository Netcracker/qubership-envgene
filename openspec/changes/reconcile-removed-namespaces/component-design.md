# Design

## Work map

| Behavior | Spec / task | File or function | Status | Evidence |
| --- | --- | --- | --- | --- |
| Map computed once, LEGACY and GITLAB_DEPLOY, not CLEAN | map requirements / 2.3 | `scripts/pipeline/orchestrator.py::DeployPostfixNamespaceMapStep` | tracked | `should_run` limits it to `GITLAB_DEPLOY` + `DEPLOY` today |
| Map source by `ENV_BUILDER` | map source requirement / 2.3 | `scripts/build_env/namespace_render.py::compute_namespace_map`, `envgenehelper.business_helper.get_namespaces` | tracked | `MigrateSdToDeployPlanStep.execute` picks one of the two today |
| `process_sd` reads the map from the context | map requirements / 2.3 | `scripts/sd/process_sd.py::handle_deploy_postfix_namespace_transformation` | tracked | calls `compute_namespace_map()` when the map is empty |
| Map follows the template (BDD) | map follows template requirement / 4.1 | `cucumber_tests/features/deploy-sub-flows.feature`, `cucumber_tests/test_data/e2e/` | tracked | steps `the namespace map contains ...` exist in `bgd_sub_flows_steps.py` |
| Reconcile the saved plan: drop, rename, duplicate, empty map | reconcile requirements / 2.1 | `modules/envgene/envgenehelper/deploy_plan_adapter.py::reconcile_deploy_plan` | tracked | added by PR #2058 at `d7a35001` |
| Blue-Green: side, rename, duplicate, side not found, pair to common, removed | six Blue-Green requirements / 2.2 | same function, `envgenehelper.business_helper.get_namespace_role`, `get_bgd_object` | tracked | the PR skips a dict map value |
| New step before `process_sd`, not for CLEAN | reconcile requirement / 2.4 | `scripts/pipeline/orchestrator.py`, new `ReconcileDeployPlanStep` | new-in-repo | - |
| Remove the call in `merge_deployment_plan` | reconcile requirement / 2.4 | `scripts/deployment_plan/process_deployment_plan.py::merge_deployment_plan` | tracked | PR calls `reconcile_deploy_plan` there |
| Skip an unrendered `deployPostfix` of the committed SD | committed SD requirement / 3.1, 3.2 | `deploy_plan_adapter.py::adapt_sd_to_deploy_plan`, `MigrateSdToDeployPlanStep.execute` | tracked | raises `ReferenceError` today |
| Incoming SD: fail, or skip a template-removed postfix in exclusion | incoming SD requirement / 3.2 | same | tracked | `extract_sds_from_content` writes `delta_sd.yaml` only when `sd.yaml` exists |
| Revert the SD trim | proposal / 1.1 | `sd_helper.py`, `__init__.py`, `process_sd.py`, `orchestrator.py`, `test_sd_helper.py` | tracked | added by PR #2058 |

## Approaches

**A. Pure function in `envgenehelper`, thin steps in the orchestrator (recommended).**
`reconcile_deploy_plan(plan, namespace_map, committed_bgd)` stays in `deploy_plan_adapter.py` and reads no file:
the step passes the committed BG Domain it read. `deploy_postfix_namespace_map` also puts into the context the
set `removed_postfixes`: the `deployPostfix` values of the committed Environment Instance, of the saved plan
and of the committed `sd.yaml` (read before `process_sd` merges into it) that the new map lacks. `sd.yaml` is in
the set because an earlier run may already have removed the namespace from the instance and the plan; a typo
cannot be in it, because an incoming SD is checked strictly when it arrives. `adapt_sd_to_deploy_plan` gets one keyword argument, `removed_postfixes`, default empty,
so today's callers keep raising: a `deployPostfix` in the set is skipped with a warning, any other unrendered one
raises `ReferenceError`. `MigrateSdToDeployPlanStep` passes `ctx.removed_postfixes` for `sd.yaml` unless the
incoming SD is the whole `sd.yaml`, and for `delta_sd.yaml` only with `basic-exclusion-merge`; otherwise it passes
nothing. One rule for the whole change: skip only what the template removed. Cost: the merge-mode rule sits in
the orchestrator, next to the other step conditions. Gain: every rule of the specs is unit-testable without a pipeline, and `dpg` does not learn Blue-Green.

**B. Reconciliation as a method of `dpg` `DeploymentPlanCalculator`.** One place for every plan operation, next to
`merge`. Rejected: `dpg` is a generic plan library; the BG Domain and the namespace map are EnvGene objects, and
`dpg` would have to depend on `envgenehelper`.

**C. Reconcile inside `DeployPostfixNamespaceMapStep`, no new step.** One step fewer. Rejected by the developer: the
report and the log should show the reconciliation as its own step.

Dropped in the discussion:

- Trim `sd.yaml` (PR #2058): spreads the fix over the SD; the plan is the only reader of the content.
- Find the Blue-Green side in the old `namespace-map.yml`: the file is not committed (`git_helper.py:131`).
- Pick the Blue-Green side by `BG_NS_TARGET`: it names this run's deploy side, not the saved entry's.
- Keep origin, the active side or the last deployed side when a pair becomes one namespace: the saved plan does
  not tell which version is current; both entries are dropped.

## Decision

Approach A, chosen by miyamuraga (chat): logic in `envgenehelper`; `removed_postfixes` computed once by
`deploy_postfix_namespace_map`, kept in the context and passed to the adapter as an argument (the library does
not see the pipeline context); the reconcile code and tests of PR #2058 are extended, not rewritten; one commit per
task group.

Dropped variants of the skip rule: a predicate argument (harder to read), `None` values in the namespace map
(changes the `namespace-map.yml` format, C-6), the whole context as an argument (`envgenehelper` would depend on
`scripts/`).

## Contracts

- C-1 | provides | `EnvPrepareReport` steps | new step `reconcile_deploy_plan`; `deploy_postfix_namespace_map` is
  `SUCCESS` instead of `SKIPPED` in a `LEGACY` run. The schema does not change: a step name is a free string.
- C-2 | provides | `Inventory/deploy-plan.yml` | same layout and keys; entries reconciled as the specs say.
- C-3 | provides | `envgenehelper.deploy_plan_adapter.reconcile_deploy_plan(plan, namespace_map, committed_bgd)` |
  returns the reconciled plan, raises `ValueError` on an empty map with saved entries.
- C-4 | provides | `envgenehelper.deploy_plan_adapter.adapt_sd_to_deploy_plan(..., removed_postfixes=frozenset())` |
  keyword argument; a `deployPostfix` in it is skipped with a warning, the default keeps today's `ReferenceError`.
- C-7 | provides | `PipelineParametersHandler.removed_postfixes` | set of `deployPostfix` values removed by the
  template, filled by `deploy_postfix_namespace_map` from the instance, the saved plan and the committed `sd.yaml`.
- C-5 | consumes | committed `bg_domain.yml` through `get_bgd_object` | read before `env_build` rewrites it.
- C-6 | provides | `Inventory/namespace-map.yml` | written once per run, by `deploy_postfix_namespace_map`.

## Constraints

- The reconciliation runs before `env_build`: it needs the committed `Namespaces/` and `bg_domain.yml`.
- One template render for the map per run; no other step calls `compute_namespace_map`.
- `trim_committed_solution_descriptor` never reached `main`; removing it breaks no caller.
- Warnings name the application, the namespace and the `deployPostfix`; no credential value is logged.

## Out of Scope

- Partial Effective Set generation for `GITLAB_DEPLOY`.
- Building the `LEGACY` plan from the saved plan plus delta instead of `sd.yaml`.
