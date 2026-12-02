# Ledger: instance-pipeline-report-v2

| time (UTC) | stage | command | exit | result |
| --- | --- | --- | --- | --- |
| 2026-12-02 15:59 | propose | `git rev-parse --short HEAD` | 0 | start at propose (hand-off PR #2003); base main @ a3976a62; change @ 6651d316 |
| 2026-12-02 15:59 | propose | - | - | class: feature (miyamuraga, chat) |
| 2026-12-02 15:59 | propose | - | - | permissions: commit yes, push yes to `instance-pipeline-report-v2` and `feat/instance-pipeline-report-v2` incl. force-push after rebase, PR yes (miyamuraga, chat) |
| 2026-12-02 15:59 | propose | - | - | owner: miyamuraga from CODEOWNERS (`*`: chethana-shastry-p, GlimmerCape, miyamuraga, ormig); proposal approver: miyamuraga (chat) |
| 2026-12-02 15:59 | propose | - | - | entry check: proposal.md, specs/, tasks.md present; `.openspec.yaml` schema envgene-component; no upstream design.md |
| 2026-12-02 16:03 | propose | `openspec validate instance-pipeline-report-v2 --strict --no-interactive` | 0 | valid @ 6651d316 |
| 2026-12-02 16:12 | propose | - | - | hand-off review: task 6.2 contradicts the single-environment spec; fixed in d9d65f48 (owner chose in-place fixes, chat) |
| 2026-12-02 16:12 | propose | - | - | hand-off review: event lifecycle hooks are called from the GitLab CI template outside this repository; task 6.3 added |
| 2026-12-02 16:12 | propose | - | - | hand-off review: proposal names ADR-0013 and the env-prepare-report-artifact change, which are only on branch docs/env-prepare-report-artifact; the EnvPrepareReport code is in main (#1981) |
| 2026-12-02 16:12 | propose | - | - | decision: config values before normalization, empty value = not passed, computed defaults are DEFAULT_VAR, source.name optional and unset, DEPLOYMENT_SESSION_ID absent from start when generated, sync SKIPPED when not scheduled and NOT_STARTED when env-prepare fails, sync without data when the deploy report is missing, plugin-changed values not reported (miyamuraga, chat) |
| 2026-12-02 16:15 | propose | - | - | gate: proposal approved by miyamuraga on PR #2003 @ 9d7bb148 |
| 2026-12-02 17:34 | design | - | - | approach A chosen by miyamuraga, chat |
| 2026-12-02 17:34 | design | `openspec validate instance-pipeline-report-v2 --strict --no-interactive` | 0 | valid @ ed8434e7 |
| 2026-12-02 17:34 | design | - | - | gate: approach A accepted by miyamuraga (component-design.md @ ed8434e7) |
| 2026-12-02 18:53 | plan | - | - | gate: plan.md written, 15 tasks, contracts 8/8 covered @ 5147bce3 |
| 2026-12-02 18:57 | implement | `PYTHONPATH=".;./scripts" python -m pytest scripts/tests/` | 1 | baseline: 508 passed, 50 failed (Windows environment), 3 skipped @ 3095588b |
| 2026-12-02 19:07 | implement | - | - | decision: validate with jsonschema (the schemas are draft-07, jschon supports only 2019-09 and 2020-12); optional in sync (miyamuraga, chat) |
| 2026-12-02 19:08 | implement | `pytest scripts/tests/pipeline/test_instance_pipeline_report.py` | 2 | red: module pipeline.instance_pipeline_report missing (task 1.1) |
| 2026-12-02 19:08 | implement | `pytest scripts/tests/pipeline/` | 1 | green: 137 passed, 1 failed as in baseline (task 1.1) @ 86a8f50c + uncommitted |
| 2026-12-02 19:15 | implement | `pytest scripts/tests/pipeline/` | 1 | red: no now(), format_duration(), finish_report() (task 1.2) |
| 2026-12-02 19:15 | implement | `pytest scripts/tests/pipeline/` | 1 | green: 1 failed, 142 passed in 11.24s - the one failure is the baseline test_single_env_adds_local_paths (task 1.2) @ 4348db72 + task 1.2 |
| 2026-12-02 19:21 | implement | `pytest scripts/tests/pipeline/` | 1 | red: config_entries() missing (task 2.1) |
| 2026-12-02 19:21 | implement | `pytest scripts/tests/pipeline/` | 1 | green: 1 failed, 148 passed in 13.29s - the one failure is the baseline test_single_env_adds_local_paths (task 2.1) @ d15db8b9 + task 2.1 |
| 2026-12-02 19:30 | implement | `pytest scripts/tests/pipeline/` | 1 | red: snapshot_inputs() missing, dispatch() wrote no report (task 2.2) |
| 2026-12-02 19:30 | implement | `pytest scripts/tests/pipeline/` | 1 | green: 1 failed, 150 passed in 7.43s - the one failure is the baseline test_single_env_adds_local_paths (task 2.2) @ a32487cc + task 2.2 |
| 2026-12-02 19:30 | implement | `pytest scripts/tests/pipeline/` | 1 | red: rollup() and stage_status_from_ci() missing (task 3.1) |
| 2026-12-02 19:30 | implement | `pytest scripts/tests/pipeline/` | 1 | green: 1 failed, 162 passed in 7.55s - the one failure is the baseline test_single_env_adds_local_paths (task 3.1) @ dc7abacf + task 3.1 |
| 2026-12-02 19:31 | implement | - | - | task 4.1: the v1 report code stays until task 6.1, because the v1 commands use it; 6.1 removes both |
| 2026-12-02 19:32 | implement | `pytest scripts/tests/pipeline/` | 1 | red: MetricsCollectorActivity.send() missing (task 4.1) |
| 2026-12-02 19:32 | implement | `pytest scripts/tests/pipeline/` | 1 | green: 1 failed, 166 passed in 7.39s - the one failure is the baseline test_single_env_adds_local_paths (task 4.1) @ 3a92be95 + task 4.1 |
| 2026-12-02 19:33 | implement | `pytest scripts/tests/pipeline/` | 1 | green: 1 failed, 167 passed in 7.08s - the one failure is the baseline test_single_env_adds_local_paths (task 4.2) @ 8aff0c56 + task 4.2 |
