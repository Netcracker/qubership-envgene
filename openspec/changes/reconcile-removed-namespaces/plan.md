# Plan: reconcile-removed-namespaces

**Goal:** `deploy-plan.yml` follows a namespace removed or renamed in the Environment Template.
**Approach:** approach A of `component-design.md`, revised on December 25, 2026. `reconcile_deploy_plan` matches the
saved entries by `namespace`, drops the stale ones through the exclude mode of the `dpg` plan filter, and in `LEGACY`
adds the entries of a renamed namespace and removes the applications of a removed one from `sd.yaml`. The Blue-Green
side logic and `removed_postfixes` go. Tasks 1.1, 2.3, 2.4, 3.1, 3.2, and 5.1 were done by the first version of this
plan (commit `4eb73c2f`).
**Change:** openspec/changes/reconcile-removed-namespaces/ (proposal, specs, component-design, tasks)
**Commands:**

- unit tests of a module: `cd modules/<module> && python -m pytest tests -k <name>`
- scripts tests: `PYTHONPATH=".:./scripts" python -m pytest scripts/tests/ -k <name>`
- BDD: `cd cucumber_tests && ./run_bdd_tests.sh`
- lint: super-linter as in AGENTS.md, and `lint-imports`

## Global constraints

- In `LEGACY` the applications of a removed namespace leave both `deploy-plan.yml` and `sd.yaml`. `GITLAB_DEPLOY` does
  not change `sd.yaml`. An empty map changes neither file.
- An entry is stale when its `namespace` is not among the names of the namespace map.
- A Blue-Green entry stays unchanged: its namespace is a side of the committed BG Domain, or its `deployPostfix` is
  rendered as a pair.
- An empty map with saved entries raises `ValueError`, and `deploy-plan.yml` stays unchanged.
- Every call of `DeploymentPlanGeneratorCommand.filter` passes `output_file`.
- New code has no comments and no docstrings. Tests do not check the text of a log message, except the one test of
  the filter log, whose requirement is the content of the log.

The status of a task is in `tasks.md`. The boxes of the steps below are not updated.

## Contracts

- C-1: `EnvPrepareReport` steps, done; covered in step 2.5
- C-2: `deploy-plan.yml` keeps its layout; covered in steps 2.1 and 2.5
- C-3: `reconcile_deploy_plan(plan, namespace_map, committed_bgd, add_renamed)`; covered in steps 2.1 and 2.2
- C-4: `adapt_sd_to_deploy_plan(...)` skips an unrendered `deployPostfix`; covered in step 3.5
- C-5: committed `bg_domain.yml` read before `env_build`; covered in step 2.2
- C-6: `namespace-map.yml`, done; its tests stay green in step 2.6
- C-7: committed `sd.yaml` without the applications of a removed namespace; covered in step 3.3
- C-8: `dpg` filter logs one line per removed entry; covered in step 2.7
- C-9: `dpg` merge replaces the entries of a changed `generationType`; covered in step 2.8

## Review focus

- Entries of `UniqForVersion` and `UniqForRun` in a renamed namespace -> each gets its own new entry; test in 2.1
- An entry without `deployPostfix` in a removed namespace -> dropped, as nothing links it to a new one; test in 2.1
- Two old namespaces of one application that become one -> one entry, the first; test in 2.1
- Every saved entry is stale -> an empty plan is written, the run goes on; test in 2.1
- `replace` with an SD in which no `deployPostfix` is rendered -> an empty plan, the run goes on; test in 3.5

## Task 2.7: the filter logs every removed entry

**Files:** modify `modules/dpg/src/dpg/v1/cmd/cmd.py`; test `modules/dpg/tests/test_filter.py`
**Scenario:** "Entries excluded by namespace"

- [ ] 1. Write `test_filter_logs_every_removed_entry`; run it; expect FAIL: only counts are logged.
- [ ] 2. Log each entity that does not pass, at `INFO`; run all `dpg` tests; expect PASS.

## Task 2.8: a changed `generationType` replaces the saved entry

**Files:** modify `modules/dpg/src/dpg/v1/internal/deployment_plan/deployment_plan.py`,
`modules/dpg/src/dpg/v1/internal/deployment_plan/models.py`, `scripts/deployment_plan/process_deployment_plan.py`; test
`modules/dpg/tests/test_merge.py`, `scripts/tests/pipeline/test_namespace_reconcile.py`
**Scenario:** the scenarios of the changed `generationType` requirement

- [x] 1. Write `TestMergeReplacesChangedGenerationType` and
  `test_gitlab_deploy_replaces_entry_of_changed_generation_type`; run them; expect FAIL: no such argument, two entries.
- [x] 2. Add the option to the merge and pass it on deploy; run the tests of both modules; no new failure against the
  baseline.

## Tasks 2.1 and 2.2: reconcile by namespace, leave Blue-Green alone

**Files:** modify `modules/envgene-instance/envgene/instance/deploy_plan.py`; test
`modules/envgene-instance/tests/instance/test_deploy_plan.py`
**Scenario:** the scenarios of the removed, renamed, `LEGACY` new entry, and Blue-Green requirements

- [ ] 1. Rewrite `TestReconcileDeployPlan` for both values of `add_renamed`, and `TestReconcileBlueGreen` to entries
  that stay unchanged; run them; expect FAIL: no `add_renamed` argument.
- [ ] 2. Rewrite `reconcile_deploy_plan`; delete `_rendered_namespace`, `_left_a_pair`, `_is_both_sides_of_a_pair`.
- [ ] 3. Run all `envgene-instance` tests; expect PASS.

## Tasks 2.5 and 2.6: pipeline steps

**Files:** modify `scripts/pipeline/orchestrator.py`; test `scripts/tests/pipeline/test_namespace_reconcile.py`
**Scenario:** the `LEGACY` and `GITLAB_DEPLOY` scenarios of the same requirements, "LEGACY run that is not a deploy
migrates the committed SD"

- [ ] 1. Write `test_gitlab_deploy_drops_renamed_entry_of_application_not_deployed`,
  `test_deploy_to_renamed_side_leaves_the_old_entry`,
  `test_run_that_is_not_a_deploy_migrates_with_the_instance_map`; run them; expect FAIL: the entry moves to the new name, and the migration raises "No namespaces map found".
- [ ] 2. Pass `add_renamed` by the pipeline type; read the instance map in `MigrateSdToDeployPlanStep` when the
  operation is not `DEPLOY`.
- [ ] 3. Run all scripts tests; no new failure against the baseline.

## Tasks 3.3 and 3.4: `sd.yaml` follows the plan

**Files:** modify `modules/envgene-instance/envgene/instance/sd.py`,
`modules/envgene-instance/envgene/instance/deploy_plan.py`,
`scripts/pipeline/orchestrator.py`, `scripts/pipeline/pipeline_parameters.py`; test
`modules/envgene-instance/tests/instance/`, `scripts/tests/pipeline/test_namespace_reconcile.py`
**Scenario:** the scenarios of the two `sd.yaml` requirements and of the incoming SD requirement

- [ ] 1. Turn the tests that expect `sd.yaml` unchanged in `LEGACY`; replace `TestRemovedPostfixes` and
  `test_exclusion_of_never_existing_postfix_fails` with `test_exclusion_after_earlier_rebuild_succeeds`; add
  `test_unbuilt_environment_keeps_sd_yaml` and `test_blue_green_application_stays_in_both_files`; run them; expect FAIL.
- [ ] 2. Remove the applications in `ReconcileDeployPlanStep` for `LEGACY`; delete `removed_postfixes`; add
  `skip_unrendered`.
- [ ] 3. Run the tests of both modules; no new failure against the baseline.

## Task 3.5: one rule for an unrendered `deployPostfix`

**Files:** modify `modules/envgene-instance/envgene/instance/deploy_plan.py`, `scripts/pipeline/orchestrator.py`; test
`modules/envgene-instance/tests/instance/test_deploy_plan.py`, `scripts/tests/pipeline/test_namespace_reconcile.py`,
`cucumber_tests/features/deploy-sub-flows.feature`
**Scenario:** the scenarios of the incoming SD requirement

- [ ] 1. Turn the three tests that expect a failure to a skip; run them; expect FAIL: `ReferenceError`.
- [ ] 2. Skip in the adapter in every merge mode, drop `skip_unrendered`, move the step after `process_sd`.
- [ ] 3. Run the tests of both modules and the BDD suite; no new failure against the baseline.

## Task 5.2: BDD

**Files:** `cucumber_tests/features/deploy-sub-flows.feature`,
`cucumber_tests/step_defs/deploy_sub_flows_steps.py`

- [ ] 1. Update the scenarios; run the changed ones; expect PASS. The unit tests of the same scenarios are red first.
- [ ] 2. Remove the scenario of the renamed Blue-Green peer and the step only it uses.

## Task 5.4: the real generator in the `LEGACY` scenarios

**Files:** modify `cucumber_tests/step_defs/test_deploy_sub_flows.py`, `cucumber_tests/features/deploy-sub-flows.feature`;
add content to `app1-1.0.sbom.json` of `uc_deploy_legacy_sd`

- [x] 1. Drop the wrapper that hides `--deploy-plan-path`; run the scenarios on `main`; expect FAIL in the generator.
- [x] 2. Run them on the branch; expect PASS.

## Task 6.1: review findings

- [ ] 1. Close the findings named in `tasks.md` in the code that stays; run the tests of the touched modules.

## Tasks 7.1 and 7.2: documentation

Run by the docs stage (`envgene-documentation`).
