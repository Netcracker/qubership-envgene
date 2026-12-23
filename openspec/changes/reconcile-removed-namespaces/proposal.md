# Proposal

## Why

When a namespace is removed or renamed in the Environment Template, the saved deploy state still points at a
`deployPostfix` the template no longer renders, or at the old namespace name. In `LEGACY` the Instance pipeline
fails with a reference error while it builds the Deploy Plan from the committed Solution Descriptor. In
`GITLAB_DEPLOY` nothing fails, but the saved Deploy Plan gains a second entry for a renamed namespace and never
loses the entry of a removed one. The only workaround today is to edit `sd.yaml` and `deploy-plan.yml` by hand.

## What Changes

Namespace map, both pipeline types:

- The step `deploy_postfix_namespace_map` is the one place that computes the namespace map of a run, and the
  later steps read it from there. It runs for `GITLAB_DEPLOY` with `OPERATION_TYPE: DEPLOY` and, new, for every
  `LEGACY` run. It renders the Environment Template when `ENV_BUILDER` is `true` or the run is `GITLAB_DEPLOY`;
  otherwise it reads the committed Environment Instance, which the run does not rebuild. With no namespace in
  the instance the run fails and asks for `ENV_BUILDER: true`, as it does today. `migrate_sd_to_deploy_plan` and `process_sd` no longer compute the
  map themselves. In the `EnvPrepareReport` of a `LEGACY` run the step turns from `SKIPPED` to `SUCCESS`; the
  report schema does not change.

Deploy Plan, both pipeline types:

- A new step `reconcile_deploy_plan`, right after `deploy_postfix_namespace_map`, reconciles the saved `deploy-plan.yml` with that namespace map, before the Solution Descriptor is processed, whether or not an SD comes in this run. An entry whose
  `deployPostfix` is no longer rendered is dropped with a warning. An entry whose namespace is renamed gets the
  new name with a warning. When an entry for the same application already exists in the new namespace, the
  renamed entry is dropped, so an environment already affected by the duplicate is cleaned up.
- For a Blue-Green `deployPostfix` the step keeps the origin or peer side of the entry: it finds the side by the
  old name in the BG Domain committed by the previous run, and takes the new name of that side. It never picks
  the side by `BG_NS_TARGET`, which names the side of this run's deploy. An entry whose side cannot be found,
  such as a common namespace turned into a pair, is dropped with a warning. When a pair turns into one common
  namespace, an application on one side moves to it, and an application on both sides is dropped with a
  warning to deploy it again: the saved plan does not tell which of its two versions is current. When the
  `deployPostfix` is removed, the entries of both sides are dropped.
- Neither step runs for `OPERATION_TYPE: CLEAN`, which does not render namespaces.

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

No parameter, configuration key, schema or Effective Set path changes. The change applies to the Deploy Plan
in all three deployment architectures in the same way.

## Capabilities

### New Capabilities

- `deploy-plan-namespace-reconciliation`: how the saved Deploy Plan and the Deploy Plan built from the
  Solution Descriptor follow a namespace that is removed or renamed in the Environment Template, including
  Blue-Green namespaces and the SD merge modes.

### Modified Capabilities

<!-- No existing spec under openspec/specs/ covers the Deploy Plan. -->

## Impact

- Pipeline steps: `deploy_postfix_namespace_map` also runs for `LEGACY` and is the only step that computes the
  namespace map; a new step `reconcile_deploy_plan` after it; `process_sd`, `migrate_sd_to_deploy_plan` and
  `process_deployment_plan` read the map and the reconciled plan.
- Report: the status of `deploy_postfix_namespace_map` in a `LEGACY` run, and the new step
  `reconcile_deploy_plan`, in the `EnvPrepareReport`.
- Objects: `deploy-plan.yml` in the Instance Repository is changed; the committed `bg_domain.yml` and
  `sd.yaml` are read, not changed.
- Docs: the Instance pipeline flow and the step designs of the Deploy Plan and the namespace map, the SD
  processing feature doc.
- Behavior detail: the delta spec under [specs/](specs/deploy-plan-namespace-reconciliation/spec.md).
- Origin: PR #2058 and its review comments.
