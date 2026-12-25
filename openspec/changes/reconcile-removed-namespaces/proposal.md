# Proposal

## Why

When a namespace is removed or renamed in the Environment Template, the saved deploy state still points at a
`deployPostfix` the template no longer renders, or at the old namespace name. In `LEGACY` the Instance pipeline
fails with a reference error while it builds the Deploy Plan from the committed Solution Descriptor. In
`GITLAB_DEPLOY` nothing fails, but the saved Deploy Plan gains a second entry for a renamed namespace and never
loses the entry of a removed one. The only workaround today is to edit `sd.yaml` and `deploy-plan.yml` by hand.
A later `CLEAN` of the removed namespace fails too, because the deploy already deleted its folder from the
Environment Instance.

## What Changes

Namespace map, both pipeline types:

- The step `deploy_postfix_namespace_map` is the one place that computes the namespace map of a run, and the
  later steps read it from there. It runs for `OPERATION_TYPE: DEPLOY` in `GITLAB_DEPLOY` and, new, in `LEGACY`.
  It renders the Environment Template when `ENV_BUILDER` is `true` or the run is `GITLAB_DEPLOY`. Otherwise it
  reads the committed Environment Instance, which the run does not rebuild. A run with an incoming SD and no
  namespace in the instance fails and asks for `ENV_BUILDER: true`, as it does today. In the `EnvPrepareReport` of
  a `LEGACY` run the step turns from `SKIPPED` to `SUCCESS`. The report schema does not change.

Deploy Plan, both pipeline types:

- A new step `reconcile_deploy_plan`, right after `deploy_postfix_namespace_map`, compares the namespaces of the
  saved `deploy-plan.yml` with that namespace map. It runs before the Solution Descriptor is processed, whether or
  not an SD comes in this run.
- The entries of a removed namespace are dropped with a warning, by the same plan filter that `CLEAN` uses.
- A renamed namespace is a removal plus a creation. In `GITLAB_DEPLOY` its entries are dropped, and an entry in the
  new namespace appears when the application is deployed. In `LEGACY` the old entries are dropped too, and the
  entries in the new namespace are added at once, because a run without an incoming SD deploys the whole
  environment from the saved plan. The new entry is found by the unchanged `deployPostfix` and takes the application
  version of the dropped one (\*).

  (\*) To confirm with the analyst: the version source for a `LEGACY` run without an incoming SD. The updated design
  rebuilds the plan from `sd.yaml` instead.
- Blue-Green entries are left as they are on `main`. Their reconciliation is out of scope.
- The plan filter of the deployment plan generator (DPG) logs every entry it removes.

`CLEAN`, `GITLAB_DEPLOY`:

- A name in `NAMESPACE_NAMES` that is absent from the Environment Instance logs a warning instead of failing the
  run. The other listed namespaces are cleaned.
- Known and accepted: the pipeline cannot tell a mistyped name from a namespace the template removed. Before this
  change `NAMESPACE_NAMES: env-core;env-typo` failed and changed nothing. Now it cleans `env-core` and warns about
  `env-typo`. The documentation of `CLEAN` states it.

Deploy Plan built from the Solution Descriptor, `LEGACY`:

- An application of the committed `sd.yaml` whose `deployPostfix` is no longer rendered is skipped with a
  warning instead of failing the run.
- With `basic-exclusion-merge`, an application of the incoming SD whose `deployPostfix` is no longer rendered
  is skipped with a warning when the `deployPostfix` exists in the committed Environment Instance, in the
  saved Deploy Plan or in the committed `sd.yaml` as it was before the run: the template removed the namespace,
  and there is nothing left to exclude the application from. A `deployPostfix` found in none of them is wrong
  input and fails the run. This separates a template change
  from a mistake in the incoming SD.
- With `basic-merge` and `replace`, an application of the incoming SD whose `deployPostfix` is not rendered
  still fails the run, so a mistyped `deployPostfix` is not dropped in silence.

The committed `sd.yaml` is not edited: its content is read only when the Deploy Plan is built from it, and the
skip above covers that read. The cost is that an application of a removed namespace stays in `sd.yaml` and
logs a warning on each run that builds the plan from it, until an SD with `replace` arrives or a person removes
it.

No parameter name or default, configuration key, schema, or Effective Set path changes. The Deploy Plan part applies
to all three deployment architectures. The `CLEAN` part applies to `GITLAB_DEPLOY` only.

Out of scope:

- Blue-Green cases of a removed or renamed namespace.
- Removal of the Effective Set, the Argo CD Application, and the Kubernetes namespace that a removed or renamed
  namespace leaves behind. The old namespace keeps running, and by the reading of the `argocd-dpg` code a later
  `CLEAN` does not remove it when `mapping.yaml` no longer lists it. A real run has not confirmed this.
- Changes in `argocd-dpg`, and a partial render of the Environment Instance.

## Capabilities

### New Capabilities

- `deploy-plan-namespace-reconciliation`: how the saved Deploy Plan and the Deploy Plan built from the
  Solution Descriptor follow a namespace that is removed or renamed in the Environment Template, including the SD
  merge modes, and how `CLEAN` treats a namespace that is absent from the Environment Instance.

### Modified Capabilities

<!-- No existing spec under openspec/specs/ covers the Deploy Plan. -->

## Impact

- Pipeline steps: `deploy_postfix_namespace_map` also runs for a `LEGACY` deploy and is the only step that computes the
  namespace map; a new step `reconcile_deploy_plan` after it; `process_sd`, `migrate_sd_to_deploy_plan` and
  `process_deployment_plan` read the map and the reconciled plan. `cleanup` warns where it failed.
- Module `dpg`: the plan filter logs the entries it removes. Its result does not change.
- Report: the status of `deploy_postfix_namespace_map` in a `LEGACY` run, and the new step
  `reconcile_deploy_plan`, in the `EnvPrepareReport`.
- Objects: `deploy-plan.yml` in the Instance Repository is changed; the committed `bg_domain.yml` and
  `sd.yaml` are read, not changed.
- Docs: the Instance pipeline flow, the step designs of the namespace map, the reconciliation, and the Deploy Plan,
  the `CLEAN` sub-flow and feature doc, `NAMESPACE_NAMES` in the pipeline parameters, the SD processing feature doc.
- Behavior detail: the delta spec under [specs/](specs/deploy-plan-namespace-reconciliation/spec.md).
- Origin: PR #2058 and its review comments.
