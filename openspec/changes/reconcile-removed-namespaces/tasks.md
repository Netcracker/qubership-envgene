# Tasks

The change starts from PR #2058 (commit `d7a35001`). Its Solution Descriptor trim is reverted: the fix lives in
the Deploy Plan only.

## 1. Revert the Solution Descriptor trim

- [ ] 1.1 Remove `trim_committed_solution_descriptor` from `sd_helper.py`, `__init__.py`, `process_sd.py` and
  `MigrateSdToDeployPlanStep`, with `test_sd_helper.py`. Verified by the envgenehelper and scripts suites
  staying green.

## 2. Reconcile the saved Deploy Plan

- [ ] 2.1 `reconcile_deploy_plan`: drop the entry of a removed `deployPostfix`, rename the entry of a renamed
  one, drop a renamed entry that duplicates an entry already in the new namespace. Verified by unit tests in
  `test_deploy_plan_adapter.py`, one per scenario of the first two requirements, red first.
- [ ] 2.2 `reconcile_deploy_plan`: keep a Blue-Green entry in the origin or peer namespace, give a renamed one
  the new name of its side from the committed BG Domain, drop one whose side is not found. Verified by unit
  tests for the three Blue-Green scenarios, red first.
- [ ] 2.3 A new pipeline step before `process_sd` that renders the namespace map, reconciles
  `deploy-plan.yml` and writes it, for `LEGACY` and `GITLAB_DEPLOY`, not for `CLEAN`; later steps reuse its
  namespace map; the call in `merge_deployment_plan` is removed. Verified by tests in `scripts/tests/` for the
  step condition and the step result, red first.

## 3. Build the Deploy Plan from the Solution Descriptor

- [ ] 3.1 `adapt_sd_to_deploy_plan` skips an application with an unrendered `deployPostfix` with a warning
  when asked to, and raises as today otherwise. Verified by unit tests for skip and raise, red first.
- [ ] 3.2 `MigrateSdToDeployPlanStep` asks to skip for the committed `sd.yaml` unless the incoming SD is the
  whole `sd.yaml` (`replace`, or the first SD), and for `delta_sd.yaml` only with `basic-exclusion-merge` and
  only for a `deployPostfix` that exists in the committed Environment Instance or in the saved
  `deploy-plan.yml`; any other unrendered `deployPostfix` fails the run.
  Verified by tests in `scripts/tests/` for each scenario of the last two requirements, red first.

## 4. BDD

- [ ] 4.1 Cucumber scenarios for the namespace map: a namespace removed from the Template Descriptor has no key
  in `namespace-map.yml`, a renamed one maps to the new name. Test data under `cucumber_tests/test_data/e2e/`
  with a committed Environment Instance that still has the old namespace. Verified by the two scenarios of the
  first requirement, run in the BDD suite; they pin the behaviour the reconciliation relies on, so they are
  expected green on the base code and are recorded as a regression guard.
- [ ] 4.2 Cucumber scenarios for a removed and a renamed namespace in `LEGACY` without an incoming SD and in
  `GITLAB_DEPLOY`, where the harness has the hooks; a scenario the harness cannot run is named in the ledger
  with the unit test that covers it.

## 5. Documentation

- [ ] 5.1 Update the Instance pipeline flow and the step designs of the Deploy Plan and the SD migration, and
  the SD processing feature doc, with the reconciliation and the skip rules. Verified by the docs stage:
  coverage table closed and `discrepancy-audit` without contradictions.
