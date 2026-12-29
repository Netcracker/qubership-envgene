# Proposal

## Why

When a namespace is removed or renamed in the Environment Template, the saved deploy state still points at a
`deployPostfix` the template no longer renders, or at the old namespace name. In `LEGACY` the Instance pipeline
fails with a reference error while it builds the Deploy Plan from the committed Solution Descriptor. Without an
incoming SD it fails later, in the Effective Set generation, on the namespace that the instance no longer has. In
`GITLAB_DEPLOY` nothing fails, but the saved Deploy Plan gains a second entry for a renamed namespace and never
loses the entry of a removed one. The only workaround today is to edit `sd.yaml` and `deploy-plan.yml` by hand.

## What Changes

Namespace map, both pipeline types:

- The step `deploy_postfix_namespace_map` is the one place that computes the namespace map of a run, and the
  later steps read it from there. It runs for `OPERATION_TYPE: DEPLOY` in `GITLAB_DEPLOY` and, new, in `LEGACY`.
  It renders the Environment Template when `ENV_BUILDER` is `true` or the run is `GITLAB_DEPLOY`. Otherwise it
  reads the committed Environment Instance, which the run does not rebuild. A run with an incoming SD and no
  namespace in the instance fails and asks for `ENV_BUILDER: true`, as it does today. In the `EnvPrepareReport` of
  a `LEGACY` run the step turns from `SKIPPED` to `SUCCESS`. The report schema does not change.

Deploy Plan, both pipeline types:

- A new step `reconcile_deploy_plan`, after `process_sd`, compares the namespaces of the saved `deploy-plan.yml` with
  that namespace map. It runs before the Deploy Plan is built or merged, whether or not an SD comes in this run. A
  `LEGACY` run that ignores the committed SD (`use_committed_sd: false`, no incoming SD) skips it.
- The entries of a removed namespace are dropped with a warning, by the same plan filter that `CLEAN` uses.
- A renamed namespace is a removal plus a creation. In `GITLAB_DEPLOY` its entries are dropped, and an entry in the
  new namespace appears when the application is deployed. In `LEGACY` the old entries are dropped too, and the
  entries in the new namespace are added at once, because a run without an incoming SD deploys the whole
  environment from the saved plan. The new entry is found by the unchanged `deployPostfix` and takes the application
  version of the dropped one. This deviates from case 8 of the updated design, which adds no new
  entry: the application would be missing from the plan until the next run with an SD.
- Known and accepted: another namespace that takes over the `deployPostfix` of a removed one is treated as a rename.
- Blue-Green entries are left as they are on `main`. Their reconciliation is out of scope.
- The plan filter of the deployment plan generator (DPG) logs every entry it removes.
- In a `GITLAB_DEPLOY` deploy, a saved entry whose application is deployed to the same namespace with another
  `generationType` is dropped with a warning, and the entry of this run takes its place. Before, the new type gave the
  entry another identity, so both entries stayed in `deploy-plan.yml`.
- Known and accepted: outdated entries that earlier runs left stay until their application is deployed to the same
  namespace again. The documentation of `process_deployment_plan` states this limitation.

Solution Descriptor, `LEGACY`:

- The same step removes from `sd.yaml` the applications whose `deployPostfix` is not rendered, with a warning, so
  `sd.yaml` and `deploy-plan.yml` do not diverge. The Deploy Plan is then built from `sd.yaml` without a failure.
- The rule is the same for the applications of the incoming SD, in every merge mode.
- Known and accepted: the pipeline cannot tell a mistyped `deployPostfix` from a namespace the template removed. Before
  this change such an application failed the run. Now the run succeeds without it, and only a warning in the log names
  it. With `replace` and an SD in which every `deployPostfix` is wrong, the Deploy Plan becomes empty.
- `GITLAB_DEPLOY` does not change `sd.yaml`, because it does not build the Deploy Plan from it.

The cost is that the pipeline edits `sd.yaml` itself. When a namespace is removed by mistake and comes back to the
template, its applications must be passed in an SD again.

This deviates from the updated design, which skips such an application in every run and keeps it in `sd.yaml`.

No parameter name or default, configuration key, schema, or Effective Set path changes. The change
applies to all three deployment architectures.

Out of scope:

- Blue-Green cases of a removed or renamed namespace.
- `CLEAN` of a namespace that a deploy already removed from the Environment Instance. It fails, as on `main`. The
  documentation of `CLEAN` states this limitation: run `CLEAN` before the namespace leaves the Environment Template.
- Removal of the Effective Set, the Argo CD Application, and the Kubernetes namespace that a removed or renamed
  namespace leaves behind. The old namespace keeps running.
- An application moved to another `deployPostfix` while the old one is still rendered. Its old entry stays: this is a
  change of the solution, not of a namespace.
- Changes in `argocd-dpg`, and a partial render of the Environment Instance.

## Capabilities

### New Capabilities

- `deploy-plan-namespace-reconciliation`: how the saved Deploy Plan and the Deploy Plan built from the
  Solution Descriptor follow a namespace that is removed or renamed in the Environment Template, including the SD
  merge modes.

### Modified Capabilities

<!-- No existing spec under openspec/specs/ covers the Deploy Plan. -->

## Impact

- Pipeline steps: `deploy_postfix_namespace_map` also runs for a `LEGACY` deploy and is the only step that computes the
  namespace map; a new step `reconcile_deploy_plan` after `process_sd`; `process_sd`, `migrate_sd_to_deploy_plan` and
  `process_deployment_plan` read the map and the reconciled plan.
- Module `dpg`: the plan filter logs the entries it removes. Its result does not change. The plan merge gets the option
  to replace the entries of a changed `generationType`, off by default.
- Report: the status of `deploy_postfix_namespace_map` in a `LEGACY` run, and the new step
  `reconcile_deploy_plan`, in the `EnvPrepareReport`.
- Objects: `deploy-plan.yml` and, in `LEGACY`, `sd.yaml` in the Instance Repository are changed. The committed
  `bg_domain.yml` is read, not changed.
- Docs: the Instance pipeline flow, the step designs of the namespace map, the reconciliation, and the Deploy Plan,
  the `CLEAN` sub-flow and feature doc, `NAMESPACE_NAMES` in the pipeline parameters, the SD processing feature doc.
- Behavior detail: the delta spec under [specs/](specs/deploy-plan-namespace-reconciliation/spec.md).
- Origin: PR #2058 and its review comments.
