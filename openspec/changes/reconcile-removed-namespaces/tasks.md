# Tasks

The change starts from PR #2058 (commit `d7a35001`). Its Solution Descriptor trim is reverted: the fix lives in
the Deploy Plan only.

## 1. Revert the Solution Descriptor trim

- [ ] 1.1 Remove `trim_committed_solution_descriptor` from `sd_helper.py`, `__init__.py`, `process_sd.py` and
  `MigrateSdToDeployPlanStep`, with `test_sd_helper.py`. Verified by tests in `scripts/tests/` for the three
  scenarios of the requirement that the Deploy Plan is reconciled and the Solution Descriptor is not: `sd.yaml`
  unchanged, red first on the PR code.

## 2. Reconcile the saved Deploy Plan

- [x] 2.1 `reconcile_deploy_plan`: drop the entry of a removed `deployPostfix`, rename the entry of a renamed
  one, drop a renamed entry that duplicates an entry already in the new namespace. Verified by unit tests in
  `test_deploy_plan_adapter.py`, one per scenario of the first two requirements, red first.
- [x] 2.2 `reconcile_deploy_plan` for Blue-Green: keep an entry on its side, never pick the side by
  `BG_NS_TARGET`; give a renamed side's entry the new name of that side from the committed BG Domain; drop a
  renamed entry that duplicates one already on the new side; drop an entry whose side is not found; when a pair
  turns into a common namespace, move a one-side entry and drop the entries of an application on both sides;
  drop both sides when the `deployPostfix` is removed. Verified by unit tests, one per scenario of the six Blue-Green requirements, red first; the PR test
  `test_keeps_blue_green_entries_untouched` is replaced.
- [x] 2.3 `deploy_postfix_namespace_map` runs for `GITLAB_DEPLOY` with `DEPLOY` and for every `LEGACY` run,
  renders or reads the committed instance as the spec says, and is the only place that computes the map;
  `migrate_sd_to_deploy_plan` and `process_sd` read it from the context. Verified by tests in `scripts/tests/`
  for the step condition and the map source, red first; the BDD scenario that pins `SKIPPED` for `LEGACY` in
  `deploy-sub-flows.feature` is updated to `SUCCESS`.
- [x] 2.4 A new step `reconcile_deploy_plan` right after it reconciles `deploy-plan.yml` with that map and
  writes it, not for `CLEAN`; the call in `merge_deployment_plan` is removed. Verified by tests in
  `scripts/tests/` for the step condition and the step result, red first.

## 3. Build the Deploy Plan from the Solution Descriptor

- [x] 3.1 `deploy_postfix_namespace_map` puts `removed_postfixes` into the context; `adapt_sd_to_deploy_plan`
  skips an application whose `deployPostfix` is in its `removed_postfixes` argument with a warning, and raises as
  today otherwise. Verified by unit tests for skip and raise, red first.
- [x] 3.2 `MigrateSdToDeployPlanStep` asks to skip for the committed `sd.yaml` unless the incoming SD is the
  whole `sd.yaml` (`replace`, or the first SD), and for `delta_sd.yaml` only with `basic-exclusion-merge` and
  only for a `deployPostfix` that exists in the committed Environment Instance, in the saved
  `deploy-plan.yml` or in the committed `sd.yaml` before `process_sd`; any other unrendered `deployPostfix` fails the run.
  Verified by tests in `scripts/tests/` for each scenario of the last two requirements, red first.

## 4. BDD

- [x] 4.1 Cucumber scenarios for the namespace map: a namespace removed from the Template Descriptor has no key
  in `namespace-map.yml`, a renamed one maps to the new name. Test data under `cucumber_tests/test_data/e2e/`
  with a committed Environment Instance that still has the old namespace. Verified by the two scenarios of the
  first requirement, run in the BDD suite; they pin the behaviour the reconciliation relies on, so they are
  expected green on the base code and are recorded as a regression guard.
- [x] 4.2 Cucumber scenarios for a removed and a renamed namespace in `LEGACY` without an incoming SD and in
  `GITLAB_DEPLOY`, where the harness has the hooks; a scenario the harness cannot run is named in the ledger
  with the unit test that covers it.

## 5. Documentation

- [ ] 5.1 Update the Instance pipeline flow and the step designs of the Deploy Plan and the SD migration, and
  the SD processing feature doc, with the reconciliation and the skip rules. Verified by the docs stage:
  coverage table closed and `discrepancy-audit` without contradictions.
