# Ledger: reconcile-removed-namespaces

| time (UTC) | stage | command | exit | result |
| --- | --- | --- | --- | --- |
| 2026-12-23 11:03 | propose | `git rev-parse --short HEAD` | 0 | start at propose; branch fix/unused-namespace-reconcile from PR #2058 @ d7a35001; base main @ 438ec1dc |
| 2026-12-23 11:03 | propose | - | - | permissions: commit yes (local branch), push and PR only after a separate yes (miyamuraga, chat) |
| 2026-12-23 11:03 | propose | - | - | owner: chethana-shastry-p, GlimmerCape, miyamuraga, ormig from CODEOWNERS; approver of this change miyamuraga (chat) |
| 2026-12-23 11:03 | propose | - | - | class: bug fix; mode: guided (no row needed); design: skipped, no contract change - no parameter, key, schema or Effective Set path moves |
| 2026-12-23 11:03 | propose | - | - | decision: fix in the Deploy Plan only, the SD trim of PR #2058 is reverted; an unrendered deployPostfix fails only when it comes in the incoming SD (basic-merge, replace), stale entries are skipped with a warning (miyamuraga, chat) |
| 2026-12-23 11:05 | propose | `openspec validate reconcile-removed-namespaces --strict --no-interactive` | 0 | valid, uncommitted (on d7a35001): proposal.md, specs/, tasks.md |
| 2026-12-23 11:36 | propose | `openspec validate reconcile-removed-namespaces --strict --no-interactive` | 0 | valid, uncommitted (on e0dcfdf9): spec.md adds the namespace map requirement, tasks.md adds BDD task 4.1 (miyamuraga, chat) |
| 2026-12-23 11:45 | propose | - | - | decision: with basic-exclusion-merge an unrendered deployPostfix is skipped only when the committed Environment Instance or the saved deploy-plan.yml has it (template change), otherwise the run fails (wrong input) (miyamuraga, chat) |
| 2026-12-23 11:45 | propose | `openspec validate reconcile-removed-namespaces --strict --no-interactive` | 0 | valid, 19 scenarios, uncommitted (on c44bd1f6): proposal.md, spec.md, tasks.md |
| 2026-12-23 12:20 | propose | - | - | decision: deploy_postfix_namespace_map is the one step that computes the namespace map, for GITLAB_DEPLOY DEPLOY and every LEGACY run; reconcile_deploy_plan is a separate step right after it; Blue-Green cases described in full in the spec (miyamuraga, chat) |
| 2026-12-23 12:20 | propose | `openspec validate reconcile-removed-namespaces --strict --no-interactive` | 0 | valid, 31 scenarios, uncommitted (on f708d60e): proposal.md, spec.md, tasks.md |
| 2026-12-23 12:27 | propose | - | - | decision: a Blue-Green pair turned into a common namespace drops the entries of an application on both sides with a warning to redeploy; a one-side entry moves (miyamuraga, chat) |
| 2026-12-23 12:27 | propose | `openspec validate reconcile-removed-namespaces --strict --no-interactive` | 0 | valid, 33 scenarios, uncommitted (on 08bffd58): proposal.md, spec.md, tasks.md |
| 2026-12-23 12:33 | propose | - | - | gate: proposal approved by miyamuraga on branch fix/unused-namespace-reconcile (chat) @ efae2fb9 |
| 2026-12-23 12:34 | design | - | - | correction: class is small change, not bug fix - the change adds the step reconcile_deploy_plan and changes the LEGACY status of deploy_postfix_namespace_map in EnvPrepareReport (contract C-1); design runs |
| 2026-12-23 12:34 | design | `openspec validate reconcile-removed-namespaces --strict --no-interactive` | 0 | valid, uncommitted (on efae2fb9): component-design.md |
| 2026-12-23 13:10 | design | - | - | approach A chosen by miyamuraga (chat): logic in envgenehelper, removed_postfixes in the context passed to the adapter as an argument, PR #2058 code extended, one commit per task group |
| 2026-12-23 13:10 | design | `openspec validate reconcile-removed-namespaces --strict --no-interactive` | 0 | valid, uncommitted (on efae2fb9): component-design.md, tasks.md |
| 2026-12-23 13:10 | design | - | - | gate: approach A accepted by miyamuraga (component-design.md @ a624a5fb) |
| 2026-12-23 13:14 | propose | - | - | decision: LEGACY with ENV_BUILDER false reads the map from the committed instance; with no namespace in it the run fails asking for ENV_BUILDER true, as today; the render fallback of process_sd goes (miyamuraga, chat). Reopens the propose gate |
| 2026-12-23 13:14 | propose | `openspec validate reconcile-removed-namespaces --strict --no-interactive` | 0 | valid, uncommitted (on a624a5fb): proposal.md, spec.md |
| 2026-12-23 13:15 | propose | - | - | decision: the spec states as its own requirement that only deploy-plan.yml is reconciled and sd.yaml is not changed (miyamuraga, chat) |
| 2026-12-23 13:15 | propose | `openspec validate reconcile-removed-namespaces --strict --no-interactive` | 0 | valid, 14 requirements, 36 scenarios, uncommitted (on 41de57ed): spec.md, tasks.md |
| 2026-12-23 13:20 | propose | - | - | gate: proposal approved by miyamuraga on PR #2062 (chat) @ 7ba0b59e |
| 2026-12-23 13:23 | propose | - | - | finding: removed_postfixes from instance and plan only misses a namespace an earlier ENV_BUILDER run already removed while sd.yaml still lists it; the committed sd.yaml before process_sd joins the known set; 2 scenarios added. Reopens the propose gate |
| 2026-12-23 13:23 | propose | `openspec validate reconcile-removed-namespaces --strict --no-interactive` | 0 | valid, 14 requirements, 38 scenarios, uncommitted (on 7ba0b59e): proposal.md, spec.md, tasks.md, component-design.md, plan.md |
| 2026-12-23 13:24 | plan | - | - | gate: plan.md written, 9 steps for 9 tasks, contracts 7/7 covered @ bd8e714c |
| 2026-12-23 13:50 | propose | - | - | gate: proposal approved by miyamuraga on PR #2062 (chat) @ bd8e714c |
| 2026-12-23 13:50 | propose | - | - | permission: push the proposal commits (miyamuraga, chat) |
| 2026-12-23 14:11 | implement | - | - | test environment: Linux container envgene-test:local (python:3.12-slim + CI deps from .github/actions/run-tests/action.yml); scripts tests need fcntl, not on Windows |
| 2026-12-23 14:11 | implement | `pytest scripts/tests/pipeline/test_namespace_reconcile.py` | 1 | red: test_legacy_basic_merge_keeps_stale_application_in_sd_yaml - PR trim drops app1:1.0 from sd.yaml; test_legacy_without_sd_keeps_sd_yaml and test_gitlab_deploy_keeps_sd_yaml pass on the PR code, regression guards; uncommitted (on bd8e714c) |
| 2026-12-23 14:12 | implement | `pytest scripts/tests/pipeline/test_namespace_reconcile.py` | 1 | trim reverted: sd.yaml kept; test_legacy_basic_merge_keeps_stale_application_in_sd_yaml now fails on ReferenceError for billing, expected until task 3.2 |
| 2026-12-23 14:12 | implement | `cd modules/envgene/envgenehelper && pytest` | 1 | 271 passed, 13 failed (test_git_helper 12, test_current_env_instance_store 1, same as before the change); 6 fewer: test_sd_helper.py removed |
| 2026-12-23 14:13 | implement | `pytest test_deploy_plan_adapter.py` | 1 | red: 14 of 14 new tests fail (2 duplicate, 12 Blue-Green: no committed_bgd argument, dict map value skipped) @ f981a729 |
| 2026-12-23 14:13 | implement | `pytest test_deploy_plan_adapter.py` | 0 | green: 34 passed, uncommitted (on f981a729) |
| 2026-12-23 14:13 | implement | `cd modules/envgene/envgenehelper && pytest` | 1 | 284 passed, 13 failed (same 13 as before the change) |
| 2026-12-23 14:15 | implement | `cd modules/envgene/envgenehelper && pytest` | 1 | baseline: 277 passed, 13 failed (test_git_helper 12, test_current_env_instance_store 1) @ bd8e714c |
| 2026-12-23 14:15 | implement | `PYTHONPATH=.:./scripts pytest scripts/tests/` | 1 | baseline: 523 passed, 61 failed, 2 errors (test_credenial_processing 20, test_render_envs 12, test_cred_readers_through_store 9, test_process_sd_local 8, test_appregdef_render 7, test_process_credentials_through_store 3, env_inventory_generation 2, test_update_file_through_store 2 errors) @ bd8e714c |
| 2026-12-23 14:15 | implement | `pytest test_deploy_plan_adapter.py` | 0 | test_bgd_peer_duplicate_dropped aligned with the spec scenario (committed peer env-bss-peer): 34 passed |
| 2026-12-23 14:31 | implement | `pytest test_deploy_plan_adapter.py` | 1 | red: test_bgd_pair_to_common_named_as_old_side_drops_both - pair turned into a common namespace named as the old origin kept app:1.0 @ 2fc7bd9f |
| 2026-12-23 14:31 | implement | `cd modules/envgene/envgenehelper && pytest` | 1 | green: test_deploy_plan_adapter 35 passed; module 285 passed, 13 failed (same 13 as baseline) |
