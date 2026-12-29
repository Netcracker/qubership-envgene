# Design

## Work map

| Behavior | Spec / task | File or function | Status | Evidence |
| --- | --- | --- | --- | --- |
| Map computed once, `DEPLOY` only | map requirements / 2.3 | `scripts/pipeline/orchestrator.py::DeployPostfixNamespaceMapStep` | tracked | done |
| Reconcile the saved plan by namespace | removed and renamed requirements / 2.1 | `modules/envgene-instance/envgene/instance/deploy_plan.py::reconcile_deploy_plan` | tracked | done |
| Blue-Green entries untouched | Blue-Green requirement / 2.2 | same function, `envgene.instance.environment.get_namespace_role` | tracked | done |
| Step after `process_sd` | reconcile requirement / 2.4, 2.5 | `orchestrator.py::ReconcileDeployPlanStep` | tracked | done |
| Migration outside a deploy | map requirement / 2.6 | `orchestrator.py::MigrateSdToDeployPlanStep` | tracked | done, F-1 |
| Filter logs removed entries | filter requirement / 2.7 | `modules/dpg/src/dpg/v1/cmd/cmd.py::DeploymentPlanGeneratorCommand.filter` | tracked | done |
| Remove the applications of a removed namespace from `sd.yaml` | `LEGACY` SD requirement / 3.3 | `modules/envgene-instance/envgene/instance/sd.py`, `ReconcileDeployPlanStep` | tracked | done |
| Skip an unrendered `deployPostfix` of an SD | incoming SD requirement / 3.5 | `deploy_plan.py::adapt_sd_to_deploy_plan` | tracked | done |

## Approaches

**A. Function in `envgene.instance`, thin steps in the orchestrator (recommended).**
`reconcile_deploy_plan` stays in `deploy_plan.py`. The step passes the committed BG Domain and says whether to
add the entries of a renamed namespace.

In `LEGACY` the same step also removes the applications of a removed namespace from `sd.yaml`. It runs after
`process_sd`, so it covers the committed applications and the ones the incoming SD brings. `adapt_sd_to_deploy_plan`
skips an unrendered `deployPostfix` with a warning in every merge mode, which `delta_sd.yaml` needs.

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
  incoming SD, the new entry comes from the dropped one, not from `sd.yaml`.
  It takes the application version of the dropped entry with the same `deployPostfix`.
  Case 8 of the updated design drops the old entry and adds no new one. miyamuraga keeps the deviation: otherwise the
  application is missing from the plan and the Effective Set until the next run with an SD.
- Blue-Green is out of scope. The side logic of the first version is removed.
- The plan filter logs each removed entry. The updated design assumed it already does.
- In `LEGACY` `sd.yaml` follows the plan: the applications of a removed namespace leave both files.
  **Deviation:** the updated design does not remove them from `sd.yaml`, it skips them in every run.

Revised again on December 25, 2026 by the next version of the updated design and miyamuraga (chat):

- An unrendered `deployPostfix` of an SD is skipped in every merge mode, not only in `basic-exclusion-merge`. A mistyped
  one is not told apart from a removed namespace.
- `CLEAN` stays as on `main`: it fails on a name that is absent from the Environment Instance. This is a known
  limitation, described in the documentation of `CLEAN`.

Added by the re-review: a `LEGACY` run without an incoming SD and with `use_committed_sd: false` does not reconcile. It
uses neither `sd.yaml` nor `deploy-plan.yml`, and `main` changes neither.

## Deploy cases

"Before" is the behavior on `main`, "After" is the behavior with this change. Every case here changes.

| Case | Mode | Before | After |
| --- | --- | --- | --- |
| Namespace removed from the template | `GITLAB_DEPLOY` | Its entries stay in `deploy-plan.yml` | Its entries are dropped |
| Namespace removed from the template | `LEGACY` without an SD | The Effective Set generation fails: its entries stay in `deploy-plan.yml` | Dropped from both files |
| Namespace removed from the template | `LEGACY` with an SD | The run fails if `sd.yaml` still has its applications | Dropped from both files, the run goes on |
| Namespace renamed, same `deployPostfix` | `GITLAB_DEPLOY` | The old entries stay next to the new ones | The old entries are dropped, the new ones appear when the application is deployed |
| Namespace renamed, same `deployPostfix` | `LEGACY` without an SD | The Effective Set generation fails: the entries keep the old name | The old entries are dropped, the same applications are added in the new namespace |
| `generationType` of a deployed application changed | `GITLAB_DEPLOY` | The entry of the old type stays next to the new one | The entry of the old type is dropped |
| An application of the SD has a `deployPostfix` that is not rendered, any merge mode | `LEGACY` with an SD | The run fails | Warns and skips the application |

## Contracts

- C-1 | provides | `EnvPrepareReport` steps | new step `reconcile_deploy_plan`; `deploy_postfix_namespace_map` is
  `SUCCESS` instead of `SKIPPED` in a `LEGACY` run. The schema does not change: a step name is a free string.
- C-2 | provides | `Inventory/deploy-plan.yml` | same layout and keys; entries reconciled as the specs say.
- C-3 | provides | `envgene.instance.deploy_plan.reconcile_deploy_plan(plan, namespace_map, committed_bgd,
  add_renamed)` | returns the reconciled plan, raises `ValueError` on an empty map with saved entries.
  `add_renamed` is `True` for `LEGACY`.
- C-4 | provides | `envgene.instance.deploy_plan.adapt_sd_to_deploy_plan(...)` | an unrendered `deployPostfix` is
  skipped with a warning instead of `ReferenceError`. An empty map with applications still raises `RuntimeError`.
- C-7 | provides | committed `sd.yaml` | in `LEGACY`, without the applications of a removed namespace. Same layout.
- C-5 | consumes | committed `bg_domain.yml` through `get_bgd_object` | read before `env_build` rewrites it.
- C-6 | provides | `Inventory/namespace-map.yml` | written by `deploy_postfix_namespace_map` when it renders the
  Environment Template.
- C-8 | provides | `dpg` plan filter | same result and output file. One log line per removed entry, at `INFO`.
- C-9 | provides | `DeploymentPlanCalculator.merge(source, dest, replace_changed_generation_type=False)` | with `True`,
  drops the entries of `source` whose application and `namespace` are in `dest` only with another `generationType`, one
  warning per entry. `merge_deployment_plan` passes `True`. The warmup merge and the `dpg` command keep the default.

## Constraints

- The reconciliation runs before `env_build`: it needs the committed `Namespaces/` and `bg_domain.yml`.
- One template render for the map per run; no other step calls `compute_namespace_map`.
- An empty namespace map never empties `sd.yaml`.
- A warning names what it is about: a dropped namespace, or a skipped application with its `deployPostfix`. No
  credential value is logged.
- `DeploymentPlanGeneratorCommand.filter` writes `deploy-plan.yaml` to the working directory by default. Every call
  passes `output_file`.
- An entry whose namespace name is still rendered, but under another `deployPostfix`, is kept: the match is by
  `namespace`.
- Another namespace that takes over the `deployPostfix` of a removed one is treated as a rename: the pipeline cannot
  tell the two apart.

## Out of Scope

- Entries with an outdated `generationType` of an application that the run does not deploy: they stay until its deploy.
- Blue-Green cases of a removed or renamed namespace.
- `CLEAN` of a namespace that a deploy already removed from the Environment Instance.
- An application moved to another `deployPostfix` while the old one is still rendered: its old entry stays.
- Partial Effective Set generation for `GITLAB_DEPLOY`.
- Building the `LEGACY` plan from the saved plan plus delta instead of `sd.yaml`.
