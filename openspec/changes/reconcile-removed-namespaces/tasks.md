# Tasks

The change starts from PR #2058 (commit `d7a35001`). Its Solution Descriptor trim is replaced by the
step `reconcile_deploy_plan`, which updates `deploy-plan.yml`, and in `LEGACY` also `sd.yaml`.

## 1. Revert the Solution Descriptor trim

- [x] 1.1 Remove the trim of PR #2058. Superseded by 3.3, which brings it back inside the reconcile step.

## 2. Reconcile the saved Deploy Plan

Tasks 2.1 and 2.2 were done for the previous requirements and are open again.

- [x] 2.1 `reconcile_deploy_plan` compares entries by `namespace`: drops the entries of a removed namespace through
  the plan filter of `dpg`, does the same for a renamed one, and in `LEGACY` adds the entries in the new
  namespace, unless the application is already there. Verified by unit tests in
  `modules/envgene-instance/tests/instance/test_deploy_plan.py`, one per scenario, red first.
- [x] 2.2 Remove the Blue-Green side logic and its tests. A Blue-Green entry stays unchanged. Verified by one unit
  test per scenario of the Blue-Green requirement, red first.
- [x] 2.3 `deploy_postfix_namespace_map` runs for `OPERATION_TYPE: DEPLOY` in both pipeline types and is the only
  step that computes the map. `migrate_sd_to_deploy_plan` and `process_sd` read it from the context. Verified by
  tests in `scripts/tests/` for the step condition and the map source, red first.
- [x] 2.4 A new step `reconcile_deploy_plan` (after `process_sd`, see 3.5) reconciles `deploy-plan.yml` with that map and
  writes it, not for `CLEAN`. Verified by tests in `scripts/tests/` for the step condition and the step result,
  red first.
- [x] 2.5 Update the pipeline tests of 2.4 to the new rename and Blue-Green rules. Verified by
  `scripts/tests/pipeline/test_namespace_reconcile.py`, red first.
- [x] 2.6 A `LEGACY` run that is not a deploy migrates `sd.yaml` with the map of the committed instance (review
  finding F-1). Verified by a test in `scripts/tests/pipeline/`, red first.
- [x] 2.7 The plan filter of `dpg` logs every entry it removes. Verified by a test in `modules/dpg`, red first.
- [x] 2.8 The merge of a `GITLAB_DEPLOY` deploy drops the saved entries whose `generationType` differs from the one of
  this run. Verified by tests in `modules/dpg` and `scripts/tests/pipeline/`, red first.

## 3. Solution Descriptor in `LEGACY`

- [x] 3.1 `adapt_sd_to_deploy_plan` skips by `removed_postfixes`. Superseded by 3.4.
- [x] 3.2 `MigrateSdToDeployPlanStep` passes `removed_postfixes` by the merge mode. Superseded by 3.4.
- [x] 3.3 `reconcile_deploy_plan` removes from the committed `sd.yaml` the applications of a removed namespace, in
  `LEGACY` only. Verified by unit tests in `modules/envgene-instance/tests/instance/` and by pipeline tests, one per
  scenario, red first.
- [x] 3.4 `removed_postfixes` goes. Superseded in part by 3.5.
- [x] 3.5 `adapt_sd_to_deploy_plan` skips an unrendered `deployPostfix` in every merge mode, and
  `reconcile_deploy_plan` runs after `process_sd`. Verified by tests in `scripts/tests/pipeline/`, one per scenario,
  red first.

## 4. CLEAN of an absent namespace

- [x] 4.1 Withdrawn: `CLEAN` fails on an absent name, as on `main`. The code and its tests are reverted.

## 5. BDD

- [x] 5.1 Cucumber scenarios for the namespace map of a removed and a renamed namespace, asserted in the runs of 5.2.
- [x] 5.2 Cucumber scenarios for a removed and a renamed namespace in `LEGACY` without an incoming SD, with an
  Effective Set assertion, and in `GITLAB_DEPLOY`, where a renamed entry is now dropped. The scenario of a renamed
  Blue-Green peer goes. Verified by the BDD suite.
- [x] 5.3 Withdrawn with 4.1.
- [x] 5.4 The `LEGACY` scenarios run the real Effective Set generator with the Deploy Plan and a real SBOM, and assert
  the deployment context. Verified by the BDD suite, red on the code of `main`.
- [x] 5.5 A `GITLAB_DEPLOY` scenario for an application whose `generationType` changed. Red without the replacement in
  the merge, green with it.

## 6. Review findings

- [x] 6.1 Close F-6, F-7, F-8, F-14, F-15, and M-3 to M-7 of `review.md` in the code that stays. Verified by the
  re-review.

- [x] 6.2 A `LEGACY` run without an incoming SD and with `use_committed_sd: false` skips `reconcile_deploy_plan`.
  Verified by tests in `scripts/tests/pipeline/test_namespace_reconcile.py`, red first.

## 7. Documentation

- [x] 7.1 Update the Instance pipeline flow, the step designs, and the SD processing feature doc with the
  reconciliation and the skip rules. Verified by the docs stage.
- [x] 7.2 State in `docs/technical-design/instance-pipeline/sub-flows/clean.md`, `docs/features/clean.md`, and under
  `NAMESPACE_NAMES` in `docs/instance-pipeline-parameters.md` the known limitation: `CLEAN` of a namespace that a deploy
  already removed fails, so `CLEAN` runs before the template changes. Verified by the docs stage.
- [x] 7.3 State in `docs/technical-design/instance-pipeline/steps/process-deployment-plan.md` that entries with an
  outdated `generationType` leave the plan only when their application is deployed.
