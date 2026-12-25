# Design

## Work map

| Behavior | Spec / task | File or function | Status | Evidence |
| --- | --- | --- | --- | --- |
| Map computed once, `DEPLOY` only | map requirements / 2.3 | `scripts/pipeline/orchestrator.py::DeployPostfixNamespaceMapStep` | tracked | done |
| Reconcile the saved plan by namespace | removed and renamed requirements / 2.1 | `modules/envgene-instance/envgene/instance/deploy_plan.py::reconcile_deploy_plan` | tracked | compares by `deployPostfix` and moves entries today |
| Blue-Green entries untouched | Blue-Green requirement / 2.2 | same function, `envgene.instance.environment.get_namespace_role` | tracked | side logic to remove |
| Step before `process_sd` | reconcile requirement / 2.4, 2.5 | `orchestrator.py::ReconcileDeployPlanStep` | tracked | done, passes no pipeline type yet |
| Migration outside a deploy | map requirement / 2.6 | `orchestrator.py::MigrateSdToDeployPlanStep` | tracked | empty map raises today, F-1 |
| Filter logs removed entries | filter requirement / 2.7 | `modules/dpg/src/dpg/v1/cmd/cmd.py::DeploymentPlanGeneratorCommand.filter` | tracked | logs the input plan and the counts only |
| Remove the applications of a removed namespace from `sd.yaml` | `LEGACY` SD requirement / 3.3 | `modules/envgene-instance/envgene/instance/sd.py`, `ReconcileDeployPlanStep` | tracked | PR #2058 had it at `d7a35001` |
| Skip an unrendered `deployPostfix` of an exclusion | incoming SD requirement / 3.4 | `deploy_plan.py::adapt_sd_to_deploy_plan`, `MigrateSdToDeployPlanStep` | tracked | skips by `removed_postfixes` today |
| CLEAN warns for an absent namespace | CLEAN requirement / 4.1 | `scripts/deployment_plan/process_deployment_plan.py::reduce_deployment_plan` | tracked | raises `ValueError` today |

## Approaches

**A. Function in `envgene.instance`, thin steps in the orchestrator (recommended).**
`reconcile_deploy_plan` stays in `deploy_plan.py`. The step passes the committed BG Domain and says whether to
add the entries of a renamed namespace.

In `LEGACY` the same step also removes the applications of a removed namespace from the committed `sd.yaml`, before
`process_sd` merges the incoming SD into it. Every `deployPostfix` left in `sd.yaml` is rendered, so an unrendered one
can only come from the incoming SD. `adapt_sd_to_deploy_plan` raises on it, and skips it with a warning when the caller
passes `skip_unrendered=True`, which `MigrateSdToDeployPlanStep` does for `delta_sd.yaml` with `basic-exclusion-merge`.

**B. Reconciliation as a method of `dpg` `DeploymentPlanCalculator`.** One place for every plan operation, next to
`merge`. Rejected: `dpg` is a generic plan library; the BG Domain and the namespace map are EnvGene objects, and
`dpg` would have to depend on `envgenehelper`.

**C. Reconcile inside `DeployPostfixNamespaceMapStep`, no new step.** One step fewer. Rejected by the developer: the
report and the log should show the reconciliation as its own step.

Dropped in the discussion:

- Keep `sd.yaml` unchanged and skip its stale applications through a set of removed `deployPostfix` values (first
  version): `sd.yaml` and the plan diverge, and the warning repeats in every run that builds the plan.
- Rebuild the plan from `sd.yaml` after a rename in a `LEGACY` run without an incoming SD (updated design of
  December 25, 2026): adding the new entry from the dropped one gives the same
  plan without a second source.

## Decision

Approach A, chosen by miyamuraga (chat): logic in `envgene.instance`, one commit per task group.

Revised on December 25, 2026 by the updated design, "solution A", and miyamuraga (chat):

- An entry is matched by its `namespace`, and the entries to drop go through the exclude mode of the plan filter
  that `CLEAN` uses.
- A rename is a removal plus a creation, as in the updated design. **Deviation:** in a `LEGACY` run without an
  incoming SD, the new entry comes from the dropped one, not from `sd.yaml` (\*).
- Blue-Green is out of scope. The side logic of the first version is removed.
- The plan filter logs each removed entry. The updated design assumed it already does.
- `CLEAN` warns for an absent namespace. A mistyped name is not told apart from a removed namespace.
- In `LEGACY` `sd.yaml` follows the plan: the applications of a removed namespace leave both files.
  **Deviation:** the updated design leaves `sd.yaml` unchanged.

(\*) To confirm with the analyst: the application version of the new entry is taken from the dropped entry with the same
`deployPostfix`.

## Deploy cases

"Before" is the behavior on `main`, "After" is the behavior with this change. Every case here changes.

| Case | Mode | 🔴 Before | 🟢 After |
| --- | --- | --- | --- |
| Namespace removed from the template | `GITLAB_DEPLOY` | Its entries stay in `deploy-plan.yml` | Its entries are dropped |
| Namespace removed from the template | `LEGACY` without an SD | Its entries stay in `deploy-plan.yml`, its applications stay in `sd.yaml` | Dropped from both files |
| Namespace removed from the template | `LEGACY` with an SD | The run fails if `sd.yaml` still has its applications | Dropped from both files, the run goes on |
| Namespace renamed, same `deployPostfix` | `GITLAB_DEPLOY` | The old entries stay next to the new ones | The old entries are dropped, the new ones appear when the application is deployed |
| Namespace renamed, same `deployPostfix` | `LEGACY` without an SD | The entries keep the old name | The old entries are dropped, the same applications are added in the new namespace |
| `basic-exclusion-merge` with a `deployPostfix` that is not rendered | `LEGACY` with an SD | The run fails | Warns and skips the application |

## CLEAN cases

`GITLAB_DEPLOY` only. `ns1` and `ns2` are deployed. The steps, the run status, and the state of `ns2` describe run 2,
the `CLEAN`. 🟡 marks a case that behaves differently from `main`: 🔴 is the behavior before, 🟢 the behavior after.

| Case | Run 1, before | Run 2 | Step 1. EnvGene (`reduce_deployment_plan`) | Step 2. `argocd-dpg cleanup structure` (1) | Run 2 status | `ns2` in the cluster after run 2 (1) |
| --- | --- | --- | --- | --- | --- | --- |
| **A** | Deploy of `ns2` or of everything | CLEAN `ns2` | The `ns2` folder exists: goes on, removes the `ns2` entries from the Deploy Plan | Finds `ns2` in `mapping.yaml`, cleans its folder in the Effective Set | Green | Removed |
| **B** | Deploy of **`ns1` only**, `ns2` is in the template | CLEAN `ns2` | Same as A | `ns2` is not in `mapping.yaml`: **cleans nothing** | Does not fail (2) | **Keeps running** |
| 🟡 **C** | `ns2` **removed from the template**, then deploy of `ns1` | CLEAN `ns2` | 🔴 **Before:** fails, no `ns2` folder<br>🟢 **After:** warns, goes on | 🔴 **Before:** does not start<br>🟢 **After:** `ns2` is not in `mapping.yaml`, **cleans nothing** | 🔴 **Before:** red<br>🟢 **After:** does not fail (2) | **Keeps running** |
| 🟡 **D1** | `ns2` **renamed**, then deploy to the new namespace | CLEAN of the **old** name | 🔴 **Before:** fails, no folder with the old name<br>🟢 **After:** warns, goes on | 🔴 **Before:** does not start<br>🟢 **After:** the old name is not in `mapping.yaml`, **cleans nothing** | 🔴 **Before:** red<br>🟢 **After:** does not fail (2) | **The old one keeps running**, the new one too |
| **D2** | `ns2` **renamed**, then deploy to the new namespace | CLEAN of the **new** name | The folder with the new name exists: goes on, removes its entries from the Deploy Plan | Finds the new name in `mapping.yaml`, cleans its folder in the Effective Set | Green | The new one is removed, **the old one keeps running** |
| 🟡 **E** | Any deploy | CLEAN with a **mistyped** name | 🔴 **Before:** fails, no such folder<br>🟢 **After:** warns, the Deploy Plan does not change | 🔴 **Before:** does not start<br>🟢 **After:** the name is not in `mapping.yaml`, cleans nothing | 🔴 **Before:** red<br>🟢 **After:** does not fail (2) | Keeps running, it was not the target |
| **F** | CLEAN `ns2`, as in case A | CLEAN `ns2` **again** | The folder exists, the Deploy Plan has no entries: warns, goes on | Finds `ns2`, its folder is already empty | Does not fail (2) | Already removed |
| 🟡 **G** | Any deploy | CLEAN of `ns1` and an **absent** name together | 🔴 **Before:** fails, `ns1` is not cleaned either<br>🟢 **After:** warns about the absent name, removes the `ns1` entries from the Deploy Plan | 🔴 **Before:** does not start<br>🟢 **After:** cleans the folder of `ns1` | 🔴 **Before:** red<br>🟢 **After:** does not fail (2) | Not affected, `ns1` is removed |

"Fails" is the error `Namespace '...' is absent from the environment instance`. Step 2 does not start after it.

1. From reading the `argocd-dpg` code, not confirmed by a real run: it finds the folder of a namespace through
   `mapping.yaml` in the Effective Set repository, and a deploy replaces that file with its own delta.
2. From reading the `argocd-dpg` code, not confirmed by a real run: it logs a warning when there is nothing to clean.

## Contracts

- C-1 | provides | `EnvPrepareReport` steps | new step `reconcile_deploy_plan`; `deploy_postfix_namespace_map` is
  `SUCCESS` instead of `SKIPPED` in a `LEGACY` run. The schema does not change: a step name is a free string.
- C-2 | provides | `Inventory/deploy-plan.yml` | same layout and keys; entries reconciled as the specs say.
- C-3 | provides | `envgene.instance.deploy_plan.reconcile_deploy_plan(plan, namespace_map, committed_bgd,
  add_renamed)` | returns the reconciled plan, raises `ValueError` on an empty map with saved entries.
  `add_renamed` is `True` for `LEGACY`.
- C-4 | provides | `envgene.instance.deploy_plan.adapt_sd_to_deploy_plan(..., skip_unrendered=False)` | keyword
  argument. With `True` an unrendered `deployPostfix` is skipped with a warning, the default raises `ReferenceError`.
- C-7 | provides | committed `sd.yaml` | in `LEGACY`, without the applications of a removed namespace. Same layout.
- C-5 | consumes | committed `bg_domain.yml` through `get_bgd_object` | read before `env_build` rewrites it.
- C-6 | provides | `Inventory/namespace-map.yml` | written by `deploy_postfix_namespace_map` when it renders the
  Environment Template.
- C-8 | provides | `dpg` plan filter | same result and output file. One log line per removed entry, at `INFO`.
- C-9 | provides | `NAMESPACE_NAMES` of `CLEAN` | a name absent from the Environment Instance is a warning, not a
  failure.

## Constraints

- The reconciliation runs before `env_build`: it needs the committed `Namespaces/` and `bg_domain.yml`.
- One template render for the map per run; no other step calls `compute_namespace_map`.
- An empty namespace map never empties `sd.yaml`.
- Warnings name the application, the namespace and the `deployPostfix`; no credential value is logged.
- `DeploymentPlanGeneratorCommand.filter` writes `deploy-plan.yaml` to the working directory by default. Every call
  passes `output_file`.
- An entry whose namespace name is still rendered, but under another `deployPostfix`, is kept: the match is by
  `namespace`.

## Out of Scope

- Blue-Green cases of a removed or renamed namespace.
- Partial Effective Set generation for `GITLAB_DEPLOY`.
- Building the `LEGACY` plan from the saved plan plus delta instead of `sd.yaml`.
