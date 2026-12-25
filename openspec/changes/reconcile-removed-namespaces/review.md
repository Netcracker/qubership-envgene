# Review of reconcile-removed-namespaces

Range 26506a6a..92cc3f9e. 19 envgene-reviewer agents (haiku), axes correctness, spec, tests, docs, rules, compat and
design, security in the rest group, N=500. Verified by envgene-review-verifier: opus for critical and important, haiku
for minor. The code was merged with main in 1917cb81 after the review; the line numbers are those of 92cc3f9e.

## Important, confirmed

| ID | Finding | Proposed fix |
| --- | --- | --- |
| F-1 | LEGACY run with `OPERATION_TYPE` `CLEAN` or `BGD`, a committed `sd.yaml` and no `deploy-plan.yml`: `MigrateSdToDeployPlanStep` runs with an empty map, because `deploy_postfix_namespace_map` runs for `DEPLOY` only, and `adapt_sd_to_deploy_plan` raises "No namespaces map found". At base the migrate step built the map itself. Downgraded from critical: a narrow case | Migrate reads the map from the committed instance when the map is empty and the run is not `DEPLOY`; a test for the case |
| F-5 | `spec.md` and `proposal.md` say the map and reconcile steps run for every `LEGACY` run except `CLEAN`; the code and `test_step_gating.py` run them for `OPERATION_TYPE: DEPLOY` only | Say `OPERATION_TYPE: DEPLOY` in the spec and the proposal; reopens the propose gate |
| F-6 | New comments and docstrings, against section 5 of `envgene-code-review`: `business_helper.py:418-419`; `deploy_plan_adapter.py:94-99, 111, 160, 178`; `orchestrator.py:202-203, 275-276, 282, 302`; `pipeline_parameters.py:41`; `test_deploy_plan_adapter.py:167, 171, 194, 214, 256, 275`; `test_namespace_reconcile.py:16-17, 27` and the fixture and class docstrings | Delete them |
| F-7 | Assertions on log text: `deploy-sub-flows.feature:104`; substring checks in `test_deploy_plan_adapter.py:122, 273-279, 296, 375, 402, 411, 431-432, 477`. The spec asks that warnings name the entries | Drop the BDD phrase; unit tests check that a warning fired and how many |
| F-11 | The BDD scenarios and the pipeline tests assert no Effective Set, while the THEN lines of `spec.md:79, 86, 107, 113` name it | `GENERATE_EFFECTIVE_SET` in the two LEGACY scenarios and an Effective Set assertion |
| F-16 | Change artifacts behind the code and the ledger: `tasks.md` 1.1 unticked; `tasks.md` 4.1 and `plan.md:197` name test data that does not exist; `plan.md:29-30` and 2.3.3 against the ledger row on the adapter error; `proposal.md:19` not scoped to an incoming SD; `tasks.md:17` cites the map requirements; `component-design.md` work map stale | Bring the artifacts in line |
| F-17 | `ledger.md`: the CI row has no run ID, exit or counts; lint has no result row | Record the CI run of `1917cb81` |

## Minor, confirmed

- F-2: LEGACY without `ENV_BUILDER`, an instance with no namespaces and a saved plan: `ValueError` "rendered namespace set is empty" instead of the `ENV_BUILDER` error of `spec.md:41-46`.
- F-3: same instance with `useDeployPostfixAsNamespace`: `process_sd` exits with "No replacement found", no `ENV_BUILDER` hint; the outcome is the same as at base, the message is not; no test covers the flag.
- F-4: first SD in `basic-exclusion-merge` with a template-removed `deployPostfix` raises, `spec.md:305-308` says skip; base raised too.
- F-8: `ReconcileDeployPlanStep.should_run` only calls `DeployPostfixNamespaceMapStep().should_run`.
- F-9: `test_bgd_peer_duplicate_dropped` and the scenario at `spec.md:212-214` take the "cannot tell origin or peer" branch, not a Blue-Green duplicate.
- F-14: `_run` in `test_namespace_reconcile.py:134-137` skips a missing step.
- F-15: the GITLAB_DEPLOY tests leave `deploy-plan.yaml` in the working directory: `dpg_calculate` does not stub `filter`.
- M-1: C-6 says `namespace-map.yml` is written on every run; without `ENV_BUILDER` it is not.
- M-2: the skip warning of `adapt_sd_to_deploy_plan` does not name a namespace, against the warnings constraint.
- M-3: `test_reconcile_step_gating` repeats the table of `test_deploy_postfix_namespace_map_gating`.
- M-4: fixture names `rendered_map`, `dpg_calculate`, `warnings_log` do not say what they return.
- M-5: `ReconcileDeployPlanStep` writes `deploy-plan.yml` even when nothing changed.
- M-6: `MigrateSdToDeployPlanStep` calls `calculate_merge_mode` without SD input; an invalid `SD_REPO_MERGE_MODE` now raises on a migration-only run.
- M-7: `Instance.delta_sd` in `test_namespace_reconcile.py:68-70` has no caller.

## Rejected by the verifier

- F-10: the C-5 order is covered by the BDD scenario "Blue-Green peer renamed keeps the saved entry on peer".
- F-12: the step statuses are asserted in `deploy-sub-flows.feature:55, 99`, `clean-sub-flows.feature:19, 83` and `test_clean_does_not_reconcile`.
- F-13: the removed and renamed map entries are asserted in the LEGACY BDD scenarios.

## Minor over the cap, not verified

- `test_namespace_reconcile.py` `rendered_map` patches `sd.process_sd`, which no longer imports `compute_namespace_map`.
- `deploy-sub-flows.feature:85-89` new Gherkin comment block.
- `deploy_plan_adapter.py` names `_left_a_pair` and `group`; `reconcile_deploy_plan` bookkeeping could be shorter.
- The "Cannot tell origin or peer" warning also fires for a common entry that a pair replaced.
- LEGACY with `ENV_BUILDER` now renders and writes `namespace-map.yml` on a run without SD.
- Spec "GITLAB_DEPLOY run does not read sd.yaml": the map step reads it.
- A `basic-merge` run fails after `process_sd` wrote `sd.yaml`.
- `spec.md:13` "the only step that computes the namespace map" while `env_build` renders namespaces too.
- Line width in `tasks.md` and `component-design.md`; contract IDs out of order.
- `proposal.md` Docs list lacks `steps/reconcile-deploy-plan.md`.
- The CLEAN map scenario covers GITLAB_DEPLOY only.
- Warnings not asserted at pipeline level; no BDD for the empty map.
- The production CLI fixture in `test_deploy_sub_flows.py` keys on lowercase `legacy`.
- Adapter tests depend on `DeploymentPlanCalculator.merge` of dpg.
- Step text "has 1 entries".

## Next

The developer chooses which findings to fix, then implement, verify and a re-review of the fixes.
