# Plan: reconcile-removed-namespaces

**Goal:** the Instance pipeline follows a namespace removed or renamed in the Environment Template in
`deploy-plan.yml` only, without failing and without stale or duplicate entries.
**Approach:** approach A of `component-design.md`. `deploy_postfix_namespace_map` computes the map and
`removed_postfixes` once and keeps them in the context. The new step `reconcile_deploy_plan` calls the pure
function `reconcile_deploy_plan(plan, namespace_map, committed_bgd)` of `envgenehelper`.
`MigrateSdToDeployPlanStep` passes `removed_postfixes` to `adapt_sd_to_deploy_plan` by the merge mode. The code
and tests of PR #2058 are extended, the SD trim is reverted. One commit per task group.
**Change:** openspec/changes/reconcile-removed-namespaces/ (proposal, specs, component-design, tasks)
**Commands:**

- one envgenehelper test: `cd modules/envgene/envgenehelper && python -m pytest test_deploy_plan_adapter.py -k <name>`
- all envgenehelper tests: `cd modules/envgene/envgenehelper && python -m pytest`
- one scripts test: `PYTHONPATH=".:./scripts" python -m pytest scripts/tests/pipeline/<file> -k <name>`
- all scripts tests: `PYTHONPATH=".:./scripts" python -m pytest scripts/tests/`
- BDD: `cd cucumber_tests && ./run_bdd_tests.sh` (Windows: `.\run_bdd_tests.ps1`)
- lint: super-linter in Docker, as in AGENTS.md; without Docker the ledger row `lint: not run: no docker`

## Global constraints

- Only `deploy-plan.yml` is reconciled; the committed `sd.yaml` is not changed for a removed or renamed namespace.
- The reconciliation runs before `env_build`: it reads the committed `Namespaces/` and `bg_domain.yml`.
- One template render for the map per run; no step other than `deploy_postfix_namespace_map` calls
  `compute_namespace_map`.
- `deploy_postfix_namespace_map` runs for `GITLAB_DEPLOY` with `OPERATION_TYPE: DEPLOY` and for every `LEGACY`
  run, never for `OPERATION_TYPE: CLEAN`.
- Map source: the template when `ENV_BUILDER` is `true` or the run is `GITLAB_DEPLOY`, else the committed
  instance; with no namespace in it the run fails asking for `ENV_BUILDER: true`.
- `removed_postfixes` = the `deployPostfix` values of the committed instance, of the saved plan and of the
  committed `sd.yaml` before `process_sd`, that the new map lacks.
- Skip only what the template removed; any other unrendered `deployPostfix` raises `ReferenceError`.
- The Blue-Green side of a saved entry is never chosen by `BG_NS_TARGET`.
- An empty map with saved entries raises `ValueError`; `deploy-plan.yml` stays unchanged.
- Warnings name the application, the namespace and the `deployPostfix`; no credential value is logged.

## Contracts

- C-1: `EnvPrepareReport` has the step `reconcile_deploy_plan`; `deploy_postfix_namespace_map` is `SUCCESS` in
  `LEGACY`; covered in steps 2.3 and 2.4
- C-2: `deploy-plan.yml` keeps its layout, entries reconciled; covered in steps 2.1, 2.2 and 2.4
- C-3: `reconcile_deploy_plan(plan, namespace_map, committed_bgd) -> EnvgeneDeployPlan`; covered in 2.1 and 2.2
- C-4: `adapt_sd_to_deploy_plan(..., removed_postfixes=frozenset())`; covered in step 3.1
- C-5: committed `bg_domain.yml` read through `get_bgd_object` before `env_build`; covered in steps 2.2 and 2.4
- C-6: `namespace-map.yml` written once per run by `deploy_postfix_namespace_map`; covered in step 2.3
- C-7: `PipelineParametersHandler.removed_postfixes`; covered in step 3.1

## Review focus

- `OPERATION_TYPE: BGD` in `LEGACY` -> `deploy_postfix_namespace_map` and `reconcile_deploy_plan` skip, as for
  `GITLAB_DEPLOY` warmup; test in step 2.3.2
- A saved entry without `deployPostfix` -> kept as it is (PR test `test_keeps_entries_without_deploy_postfix`);
  test in step 2.1.1
- Two renamed entries of one application that land on the same namespace -> the first is kept, the second
  dropped with a warning; test in step 2.1.1
- `UNIQ_FOR_VERSION` and `UNIQ_FOR_RUN` entries under a renamed namespace -> every entry kept, as the PR tests
  show; test in step 2.1.1
- `removed_postfixes` after an earlier `ENV_BUILDER: true` run removed the namespace from the instance and the
  plan -> still holds it through `sd.yaml`; test in step 3.1.1

## Task 1.1: revert the SD trim

**Files:** modify `modules/envgene/envgenehelper/sd_helper.py`, `modules/envgene/envgenehelper/__init__.py`,
`scripts/sd/process_sd.py`, `scripts/pipeline/orchestrator.py`; delete `modules/envgene/envgenehelper/test_sd_helper.py`;
test `scripts/tests/pipeline/test_namespace_reconcile.py` (new)
**Scenario:** "LEGACY run without an incoming SD keeps sd.yaml", "LEGACY run with an incoming SD keeps the stale
application in sd.yaml", "GITLAB_DEPLOY run does not read sd.yaml"

- [ ] 1. Write the failing tests `test_legacy_without_sd_keeps_sd_yaml`,
  `test_legacy_basic_merge_keeps_stale_application_in_sd_yaml`, `test_gitlab_deploy_keeps_sd_yaml`: run the
  steps from `deploy_postfix_namespace_map` to `migrate_sd_to_deploy_plan` on a `tmp_path` instance with a
  stubbed `compute_namespace_map`; `sd.yaml` bytes are the same after the run.
- [ ] 2. Run the one scripts test; expect FAIL: the PR trims `sd.yaml`.
- [ ] 3. Remove `trim_committed_solution_descriptor` and its calls and export; delete `test_sd_helper.py`.
- [ ] 4. Run the one scripts test (the first two may still fail on the missing skip of task 3.1; the
  GITLAB_DEPLOY one passes); run all envgenehelper and scripts tests; no new failures.
- [ ] 5. Tick 1.1; commit `fix: Revert the Solution Descriptor trim`.

## Task 2.1: reconcile the saved plan

**Files:** modify `modules/envgene/envgenehelper/deploy_plan_adapter.py::reconcile_deploy_plan`; test
`modules/envgene/envgenehelper/test_deploy_plan_adapter.py`
**Interfaces:** `reconcile_deploy_plan(saved_plan: EnvgeneDeployPlan, namespace_map: dict, committed_bgd: dict |
None = None) -> EnvgeneDeployPlan` (used by 2.2, 2.4)
**Scenario:** "Rendered namespace set is empty", "Environment already affected by the duplicate"

- [ ] 1. Keep the PR tests; add `test_renamed_entry_dropped_when_new_namespace_already_has_the_application`
  (`app:1.0` in `env-core-old`, `app:2.0` in `env-core`, map `core: env-core` -> one entry `app:2.0`) and
  `test_two_renamed_entries_of_one_application_keep_the_first`.
- [ ] 2. Run the one envgenehelper test; expect FAIL: both entries end in `env-core`.
- [ ] 3. Collect the `_id` of the entries already on their rendered namespace first; drop a renamed entry whose
  new `_id` is taken, with a warning.
- [ ] 4. Run the one test, then all envgenehelper tests; expect PASS.
- [ ] 5. Tick 2.1 (commit together with 2.2).

## Task 2.2: Blue-Green

**Files:** same as 2.1; uses `envgenehelper.business_helper.get_namespace_role`
**Scenario:** the eleven scenarios of the six Blue-Green requirements

- [ ] 1. Replace `test_keeps_blue_green_entries_untouched` with one test per scenario:
  `test_bgd_pair_unchanged_keeps_both_sides`, `test_bgd_peer_renamed_moves_entry_to_new_peer`,
  `test_bgd_origin_renamed_moves_entry_to_new_origin`, `test_bgd_both_sides_renamed`,
  `test_bgd_peer_duplicate_dropped`, `test_bgd_common_turned_into_pair_drops_entry`,
  `test_bgd_entry_older_than_bg_domain_dropped`, `test_bgd_pair_to_common_drops_application_on_both_sides`,
  `test_bgd_pair_to_common_moves_one_side_entry`, `test_bgd_removed_postfix_drops_both_sides`,
  `test_bgd_side_not_chosen_by_bg_ns_target` (`BG_NS_TARGET=PEER` set, origin entry stays on origin).
- [ ] 2. Run them; expect FAIL: the dict map value is skipped.
- [ ] 3. For a dict value: keep an entry on `origin` or `peer`; else take the role from `committed_bgd`, move to
  that side or drop with a warning. For a scalar value that replaced a pair: move one-side applications, drop an
  application that has entries on both sides, with a warning that asks to pass it in `APPLICATION_VERSIONS`.
- [ ] 4. Run them and all envgenehelper tests; expect PASS.
- [ ] 5. Tick 2.2; commit `fix: Reconcile renamed and Blue-Green entries of the saved Deploy Plan`.

The two deploy scenarios ("Deploy to one side leaves …", "Deploy to the renamed side after the rename") are
pipeline-level: tested in step 2.4.1 through `merge_deployment_plan`.

## Task 2.3: one step for the namespace map

**Files:** modify `scripts/pipeline/orchestrator.py` (`DeployPostfixNamespaceMapStep`,
`MigrateSdToDeployPlanStep.execute`), `scripts/sd/process_sd.py::handle_deploy_postfix_namespace_transformation`,
`cucumber_tests/features/deploy-sub-flows.feature`; test `scripts/tests/pipeline/test_step_gating.py`,
`scripts/tests/pipeline/test_namespace_reconcile.py`
**Scenario:** "LEGACY run with ENV_BUILDER", "CLEAN run keeps the committed namespace map", "LEGACY run without
ENV_BUILDER", "LEGACY run without ENV_BUILDER on an environment not built yet"

- [ ] 1. Change `test_deploy_postfix_namespace_map_runs_only_for_gitlab_deploy` into
  `test_deploy_postfix_namespace_map_gating` with `LEGACY`/`DEPLOY` -> True, `LEGACY`/`CLEAN` -> False,
  `LEGACY`/`BGD` -> False; add `test_map_rendered_once_with_env_builder` (counts `compute_namespace_map` calls
  over the steps up to `migrate_sd_to_deploy_plan`), `test_map_read_from_instance_without_env_builder`,
  `test_map_without_env_builder_and_no_namespace_fails`.
- [ ] 2. Run them; expect FAIL: the step is GITLAB_DEPLOY only, and migrate renders again.
- [ ] 3. Move the source choice into `DeployPostfixNamespaceMapStep.execute`; `MigrateSdToDeployPlanStep` and
  `handle_deploy_postfix_namespace_transformation` read `ctx.namespace_by_deploy_postfix` and no longer call
  `compute_namespace_map`; the empty-instance error is raised by the map step with today's text.
- [ ] 4. Run them and all scripts tests; expect PASS. Change the LEGACY BDD line of `deploy-sub-flows.feature`
  to `"deploy_postfix_namespace_map" has status "SUCCESS"` and update its comment.
- [ ] 5. Tick 2.3 (commit together with 2.4).

## Task 2.4: the step `reconcile_deploy_plan`

**Files:** modify `scripts/pipeline/orchestrator.py` (new `ReconcileDeployPlanStep` after
`DeployPostfixNamespaceMapStep`), `scripts/deployment_plan/process_deployment_plan.py::merge_deployment_plan`;
test `scripts/tests/pipeline/test_namespace_reconcile.py`, `scripts/tests/pipeline/test_step_gating.py`
**Scenario:** the six scenarios of "The saved Deploy Plan is reconciled …", "Deploy to one side leaves the saved
entry of the other side", "Deploy to the renamed side after the rename"

- [ ] 1. Write `test_reconcile_step_gating` (same matrix as the map step),
  `test_legacy_without_sd_drops_removed_entry`, `test_legacy_without_sd_renames_entry`,
  `test_gitlab_deploy_drops_removed_entry`, `test_gitlab_deploy_renamed_entry_once`,
  `test_clean_does_not_reconcile`, `test_empty_map_fails_and_keeps_plan`,
  `test_deploy_to_one_side_keeps_other_side`, `test_deploy_to_renamed_side_after_rename`; the last two run
  the reconcile step then `merge_deployment_plan` with a stubbed `DeploymentPlanGeneratorCommand.calculate`.
- [ ] 2. Run them; expect FAIL: the step does not exist; `merge_deployment_plan` reconciles without the BG Domain.
- [ ] 3. Add the step: `reconcile_deploy_plan(ctx.deploy_plan, ctx.namespace_by_deploy_postfix,
  get_bgd_object())`, then `ctx.deploy_plan.write()`; remove the call in `merge_deployment_plan`.
- [ ] 4. Run them and all scripts tests; expect PASS.
- [ ] 5. Tick 2.4; commit `feat: Compute the namespace map once and reconcile the saved Deploy Plan`.

## Task 3.1: skip only what the template removed

**Files:** modify `deploy_plan_adapter.py::adapt_sd_to_deploy_plan`, `scripts/pipeline/pipeline_parameters.py`
(field `removed_postfixes: frozenset[str]`), `DeployPostfixNamespaceMapStep.execute`; test
`test_deploy_plan_adapter.py`, `scripts/tests/pipeline/test_namespace_reconcile.py`
**Interfaces:** `adapt_sd_to_deploy_plan(namespace_by_deploy_postfix, file_name=SD_FILE_NAME, output_path=None,
removed_postfixes=frozenset())` (used by 3.2)

- [ ] 1. Write `test_skips_application_of_removed_postfix_with_warning`,
  `test_raises_for_unrendered_postfix_not_in_removed` (the PR test
  `test_raises_when_deploy_postfix_not_in_namespace_map` stays), `test_removed_postfixes_from_instance_and_plan`,
  `test_removed_postfixes_include_committed_sd_yaml`.
- [ ] 2. Run them; expect FAIL: no argument, no context field.
- [ ] 3. Add the argument and the skip; compute the set in the map step.
- [ ] 4. Run them and all tests of both modules; expect PASS.
- [ ] 5. Tick 3.1 (commit together with 3.2).

## Task 3.2: pass the set by the merge mode

**Files:** modify `MigrateSdToDeployPlanStep.execute`; test `scripts/tests/pipeline/test_namespace_reconcile.py`
**Scenario:** "LEGACY run with an incoming SD after a namespace is removed", "Migration of the committed SD after
a namespace is removed", "Later run with an incoming SD after the environment was rebuilt without the namespace", the six scenarios of "An incoming SD application …"

- [ ] 1. Write `test_basic_merge_skips_stale_sd_entry`, `test_migration_skips_stale_sd_entry`,
  `test_exclusion_of_removed_namespace_succeeds`, `test_exclusion_after_earlier_rebuild_succeeds`,
  `test_later_sd_run_after_rebuild_skips_stale_entry`, `test_exclusion_of_never_existing_postfix_fails`,
  `test_basic_merge_typo_fails`, `test_first_sd_typo_fails`, `test_replace_typo_fails`; each runs `process_sd`
  and `migrate_sd_to_deploy_plan` on a `tmp_path` instance.
- [ ] 2. Run them; expect FAIL on the skip cases: `ReferenceError`.
- [ ] 3. Pass `ctx.removed_postfixes` for `sd.yaml` unless `replace` or no `delta_sd.yaml` after an incoming SD;
  for `delta_sd.yaml` only with `basic-exclusion-merge`.
- [ ] 4. Run them and all scripts tests; the 1.1 tests now pass too.
- [ ] 5. Tick 3.2; commit `fix: Skip only the deployPostfix values the template removed`.

## Task 4.1: BDD for the namespace map

**Files:** `cucumber_tests/features/deploy-sub-flows.feature`, new test data under
`cucumber_tests/test_data/e2e/uc_deploy_ns_removed/` and `uc_deploy_ns_renamed/`, steps in
`cucumber_tests/step_defs/` where a phrase is missing
**Scenario:** "Namespace removed from the Template Descriptor", "Namespace renamed in its template"

- [ ] 1. Write the two scenarios with a committed instance that still has the old namespace; assert with
  `the namespace map contains ...` and a new step `the namespace map does not contain "<postfix>"`.
- [ ] 2. Run the BDD suite; expect PASS on the base code (regression guard), recorded in the ledger as such.
- [ ] 3. Tick 4.1 (commit with 4.2).

## Task 4.2: BDD for the reconciliation

**Scenario:** "LEGACY run without an incoming SD after a namespace is removed", "… is renamed", "GITLAB_DEPLOY run
after a namespace is removed", "… is renamed", "Peer renamed"

- [ ] 1. Write the five scenarios on the 4.1 test data plus a saved `deploy-plan.yml`; assert with `the deploy plan
  does not contain an entry for namespace ...` and `the deploy plan contains an entry for namespace ...`.
- [ ] 2. Run them on the PR code (`d7a35001`); expect FAIL for the LEGACY ones and the BG one.
- [ ] 3. Run them at HEAD; expect PASS. A scenario the harness cannot run is named in the ledger with its unit test.
- [ ] 4. Tick 4.1 and 4.2; commit `test: Add BDD scenarios for removed and renamed namespaces`.

## Task 5.1: documentation

Run by the docs stage (`envgene-documentation`): `flow.md`, `steps/deploy-postfix-namespace-map.md`, a new
`steps/reconcile-deploy-plan.md`, `steps/process-deployment-plan.md`, `features/sd-processing.md`. Commit
`docs: Describe the Deploy Plan reconciliation`.
