# Tasks

The change starts from PR #2058 (commit `d7a35001`). Its Solution Descriptor trim is reverted: the fix lives in
the Deploy Plan only.

## 1. Revert the Solution Descriptor trim

- [x] 1.1 Remove `trim_committed_solution_descriptor` from `sd_helper.py`, `__init__.py`, `process_sd.py` and
  `MigrateSdToDeployPlanStep`, with `test_sd_helper.py`. Verified by tests in `scripts/tests/` for the three
  scenarios of the requirement that the Deploy Plan is reconciled and the Solution Descriptor is not: `sd.yaml`
  unchanged, red first on the PR code.

## 2. Reconcile the saved Deploy Plan

Tasks 2.1 and 2.2 were done for the previous requirements and are open again.

- [ ] 2.1 `reconcile_deploy_plan` compares entries by `namespace`: drops the entries of a removed namespace through
  the plan filter of `dpg`, drops the entries of a renamed one in `GITLAB_DEPLOY`, renames them in `LEGACY`, and drops
  a renamed entry whose application is already in the new namespace. Verified by unit tests in
  `modules/envgene-instance/tests/instance/test_deploy_plan.py`, one per scenario, red first.
- [ ] 2.2 Remove the Blue-Green side logic and its tests. A Blue-Green entry stays unchanged. Verified by one unit
  test per scenario of the Blue-Green requirement, red first.
- [x] 2.3 `deploy_postfix_namespace_map` runs for `OPERATION_TYPE: DEPLOY` in both pipeline types and is the only
  step that computes the map. `migrate_sd_to_deploy_plan` and `process_sd` read it from the context. Verified by
  tests in `scripts/tests/` for the step condition and the map source, red first.
- [x] 2.4 A new step `reconcile_deploy_plan` right after it reconciles `deploy-plan.yml` with that map and
  writes it, not for `CLEAN`. Verified by tests in `scripts/tests/` for the step condition and the step result,
  red first.
- [ ] 2.5 Update the pipeline tests of 2.4 to the new rename and Blue-Green rules. Verified by
  `scripts/tests/pipeline/test_namespace_reconcile.py`, red first.
- [ ] 2.6 A `LEGACY` run that is not a deploy migrates `sd.yaml` with the map of the committed instance (review
  finding F-1). Verified by a test in `scripts/tests/pipeline/`, red first.
- [ ] 2.7 The plan filter of `dpg` logs every entry it removes. Verified by a test in `modules/dpg`, red first.

## 3. Build the Deploy Plan from the Solution Descriptor

- [x] 3.1 `deploy_postfix_namespace_map` puts `removed_postfixes` into the context; `adapt_sd_to_deploy_plan`
  skips an application whose `deployPostfix` is in its `removed_postfixes` argument with a warning, and raises as
  today otherwise. Verified by unit tests for skip and raise, red first.
- [x] 3.2 `MigrateSdToDeployPlanStep` asks to skip for the committed `sd.yaml` unless the incoming SD is the
  whole `sd.yaml` (`replace`, or the first SD), and for `delta_sd.yaml` only with `basic-exclusion-merge` and
  only for a `deployPostfix` that exists in the committed Environment Instance, in the saved
  `deploy-plan.yml` or in the committed `sd.yaml` before `process_sd`; any other unrendered `deployPostfix` fails the run.
  Verified by tests in `scripts/tests/` for each scenario of the last two requirements, red first.

## 4. CLEAN of an absent namespace

- [ ] 4.1 `reduce_deployment_plan` logs a warning for a name absent from the Environment Instance and goes on.
  Verified by unit tests in `scripts/tests/pipeline/test_cleanup.py`, one per scenario, red first. The two tests that
  expect a failure change to the new behavior.

## 5. BDD

- [x] 5.1 Cucumber scenarios for the namespace map of a removed and a renamed namespace, asserted in the runs of 5.2.
- [ ] 5.2 Cucumber scenarios for a removed and a renamed namespace in `LEGACY` without an incoming SD, with an
  Effective Set assertion, and in `GITLAB_DEPLOY`, where a renamed entry is now dropped. The scenario of a renamed
  Blue-Green peer goes. Verified by the BDD suite.
- [ ] 5.3 In `clean-sub-flows.feature`, the scenarios of an unknown namespace and of an environment without
  namespaces expect success with a warning. Verified by the BDD suite.

## 6. Review findings

- [ ] 6.1 Close F-6, F-7, F-8, F-14, F-15, and M-3 to M-7 of `review.md` in the code that stays. Verified by the
  re-review.

## 7. Documentation

- [ ] 7.1 Update the Instance pipeline flow, the step designs, and the SD processing feature doc with the
  reconciliation and the skip rules. Verified by the docs stage.
- [ ] 7.2 State in `docs/technical-design/instance-pipeline/sub-flows/clean.md`, `docs/features/clean.md`, and under
  `NAMESPACE_NAMES` in `docs/instance-pipeline-parameters.md` that an absent name only logs a warning, that the
  other namespaces are cleaned, and that a mistyped name is not told apart from a removed namespace. Remove the
  failure from `flow.md`. Verified by the docs stage.
