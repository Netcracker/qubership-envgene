# Proposal

## Why

When a namespace is removed or renamed in the Environment Template, the saved deploy state still points at a
`deployPostfix` the template no longer renders, or at the old namespace name. In `LEGACY` the Instance pipeline
fails with a reference error while it builds the Deploy Plan from the committed Solution Descriptor. In
`GITLAB_DEPLOY` nothing fails, but the saved Deploy Plan gains a second entry for a renamed namespace and never
loses the entry of a removed one. The only workaround today is to edit `sd.yaml` and `deploy-plan.yml` by hand.

## What Changes

Deploy Plan, both pipeline types:

- A new step reconciles the saved `deploy-plan.yml` with the namespaces the Environment Template renders in
  this run, before the Solution Descriptor is processed, whether or not an SD comes in this run. An entry whose
  `deployPostfix` is no longer rendered is dropped with a warning. An entry whose namespace is renamed gets the
  new name with a warning. When an entry for the same application already exists in the new namespace, the
  renamed entry is dropped, so an environment already affected by the duplicate is cleaned up.
- For a Blue-Green `deployPostfix` the step keeps the origin or peer side of the entry: it finds the side by the
  old name in the BG Domain committed by the previous run, and takes the new name of that side. An entry whose
  side cannot be found is dropped with a warning.
- The step does not run for `OPERATION_TYPE: CLEAN`, which does not render namespaces.

Deploy Plan built from the Solution Descriptor, `LEGACY`:

- An application of the committed `sd.yaml` whose `deployPostfix` is no longer rendered is skipped with a
  warning instead of failing the run.
- With `basic-exclusion-merge`, an application of the incoming SD whose `deployPostfix` is no longer rendered
  is skipped with a warning when the `deployPostfix` exists in the committed Environment Instance or in the
  saved Deploy Plan: the template removed the namespace, and there is nothing left to exclude the application
  from. A `deployPostfix` found in neither is wrong input and fails the run. This separates a template change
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

- Pipeline steps: a new reconciliation step before `process_sd`; `migrate_sd_to_deploy_plan` and
  `process_deployment_plan` read the reconciled plan.
- Objects: `deploy-plan.yml` in the Instance Repository is changed; the committed `bg_domain.yml` and
  `sd.yaml` are read, not changed.
- Docs: the Instance pipeline flow and the step designs of the Deploy Plan and the namespace map, the SD
  processing feature doc.
- Behavior detail: the delta spec under [specs/](specs/deploy-plan-namespace-reconciliation/spec.md).
- Origin: PR #2058 and its review comments.
