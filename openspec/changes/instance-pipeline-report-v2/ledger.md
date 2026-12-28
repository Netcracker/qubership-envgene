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
| 2026-12-02 19:58 | implement | `pytest scripts/tests/pipeline/test_metrics_collector_cli.py` | 1 | red: commands job-start and job-end missing, 13 failed (tasks 5.1, 5.2, 5.3, 5.4, 6.1) |
| 2026-12-02 19:58 | implement | `pytest scripts/tests/pipeline/` | 1 | green: 1 failed, 139 passed in 7.23s - the one failure is the baseline test_single_env_adds_local_paths (tasks 5.1, 5.2, 5.3, 5.4, 6.1) @ 58d4e8a9 + one commit |
| 2026-12-02 19:58 | implement | - | - | tasks 5.1, 5.2, 5.3, 5.4 and 6.1 land in one commit: they are one rewrite of metrics_collector_cli.py, and the v1 commands and report code go together |
| 2026-12-02 21:06 | implement | `pytest scripts/tests/pipeline/test_metrics_collector_cli.py` | 1 | red: test_commands_exit_zero_on_collector_error[job-start env-prepare, unreadable-state] expected a warning where job-start writes a new report; the test was wrong and now checks the new report (task 6.3) |
| 2026-12-02 21:06 | implement | `pytest scripts/tests/pipeline/` | 1 | green: 1 failed, 159 passed in 9.66s - the one failure is the baseline test_single_env_adds_local_paths (tasks 6.2, 6.3) @ d21b7e55 + one commit |
| 2026-12-02 21:06 | implement | `cd cucumber_tests && ./run_bdd_tests.sh` | - | not run: no Docker here; the owner runs the BDD suite in CI (miyamuraga, chat). 3 new scenarios collect |
| 2026-12-02 21:06 | implement | - | - | tasks 6.2 and 6.3: the multi-environment, toggle and failure behaviour came with 6.1, so their tests passed on first run except the one above; bdd-test-review is pending for the new feature |
| 2026-12-02 21:06 | implement | - | - | task 6.3.3: the CI template change is in the PR description; the template owner applies it in the template repository |
| 2026-12-02 21:06 | implement | `npx markdownlint-cli2 --config .github/linters/.markdown-lint.yml <changed .md>` | 0 | docs: 0 issues in the changed Markdown files (task 7.1) @ 827e0e4e + one commit |
| 2026-12-02 21:06 | implement | - | - | task 7.1: no new glossary term; Instance Pipeline Report is already listed |
| 2026-12-03 04:12 | implement | E2E BDD Tests in CI @ 6b85d5d4 | 1 | 211 passed, 1 failed, 13 skipped: "A multi-environment run" - StepDefinitionNotFoundError, a step imported by name from another step module is not registered; the shared steps moved to unified_pipeline_steps.py |
| 2026-12-03 07:09 | coordination | - | - | internal `env-generator` updated: hooks send v2 `job-start` / `job-end`, copy `instance_pipeline_report.py` and report schemas, GSF sync rule and report artifacts updated, `apm_modules` ported to the v2 code and schema from @ 87d0622d |
| 2026-12-03 07:32 | implement | `python -m py_compile cucumber_tests\step_defs\test_instance_pipeline_report.py` | 0 | BDD step module parses @ 87d0622d + uncommitted |
| 2026-12-03 07:32 | implement | `PYTHONPATH=".;./scripts;./modules/envgene;./modules/envgene-shared;./modules/dpg/src" python -m pytest --noconftest scripts/tests/pipeline/test_instance_pipeline_report.py scripts/tests/pipeline/test_metrics_collector_cli.py` | 0 | 63 passed with the local modules path @ 87d0622d + uncommitted |
| 2026-12-03 07:32 | implement | - | - | BDD coverage expanded to two-job and rainy-day paths; skills updated; `run_bdd_tests.ps1` not run locally because `pytest_bdd` is missing |
| 2026-12-03 08:15 | implement | - | - | BDD skills now require OpenSpec scenario mapping and measure unit-test sufficiency by production seam, public inputs, observable THEN assertions, relevant boundaries, and revert failure |
| 2026-12-03 08:23 | implement | `PYTHONPATH=".;./scripts;./modules/envgene;./modules/envgene-shared;./modules/dpg/src" python -m pytest --noconftest scripts/tests/pipeline/test_instance_pipeline_report.py scripts/tests/pipeline/test_metrics_collector_cli.py` | 0 | 65 passed after moving precise checks to CLI unit tests |
| 2026-12-03 08:23 | implement | - | - | BDD reduced to cross-process paths; skills now require one primary owner per delta scenario and no redundant layer duplication |
| 2026-12-03 09:23 | review | - | - | review not ready by envgene-reviewer @ 033e3959 + working tree, 1 critical, 6 important, 8 minor |
| 2026-12-03 09:29 | review | - | - | fixed critical BDD step import, important docs/portability/log-text findings, and selected minor findings @ 485e93d5 |
| 2026-12-03 09:29 | verify | `PYTHONPATH=".;./scripts;./modules/envgene;./modules/envgene-shared;./modules/dpg/src" python -m pytest --noconftest scripts/tests/pipeline/test_instance_pipeline_report.py scripts/tests/pipeline/test_metrics_collector_cli.py scripts/tests/pipeline/test_metrics_collector_portable.py` | 0 | 66 passed @ 485e93d5 |
| 2026-12-03 09:29 | verify | - | - | full `scripts/tests/` and BDD not run locally: Windows `fcntl`, missing `pytest_bdd`, no Docker |
| 2026-12-03 09:29 | verify | - | - | lint: not run: no docker |
| 2026-12-03 10:59 | implement | - | - | decision: GitHub instance flow is not the source of truth for sync scheduling; v2 `sync_scheduled()` aligns with internal GitLab template behavior (miyamuraga, chat) |
| 2026-12-03 10:59 | verify | `PYTHONPATH=".;./scripts;./modules/envgene;./modules/envgene-shared;./modules/dpg/src" python -m pytest --noconftest scripts/tests/pipeline/test_instance_pipeline_report.py scripts/tests/pipeline/test_metrics_collector_cli.py -q --no-header` | 0 | 77 passed after narrowing sync_scheduled |
| 2026-12-03 10:59 | verify | - | - | full `scripts/tests/` and BDD not run locally: Windows `fcntl`, missing `pytest_bdd`, no Docker |
| 2026-12-03 10:59 | verify | - | - | lint: not run: no docker |
| 2026-12-03 11:04 | docs | - | - | ADR-0013 records GitLab instance pipeline precedence over GitHub instance workflow; AGENTS and pipeline docs updated |
| 2026-12-03 11:16 | docs | `npx markdownlint-cli2 --config .github/linters/.markdown-lint.yml AGENTS.md docs/envgene-pipelines.md docs/adr/0013-prefer-gitlab-instance-pipeline-conditions-over-github.md` | 0 | 0 issues @ e1d1d36e |
| 2026-12-03 11:16 | verify | `PYTHONPATH=".;./scripts;./modules/envgene;./modules/envgene-shared;./modules/dpg/src" python -m pytest --noconftest scripts/tests/pipeline/test_instance_pipeline_report.py scripts/tests/pipeline/test_metrics_collector_cli.py scripts/tests/pipeline/test_metrics_collector_portable.py -q --no-header` | 0 | 78 passed @ e1d1d36e |
| 2026-12-03 11:50 | review | - | - | review ready with fixes by envgene-reviewer @ 3d30cd99, 0 critical, 1 important, 6 minor |
| 2026-12-03 11:50 | review | - | - | correction: GitLab precedence ADR renumbered to ADR-0014 because ADR-0013 is reserved for env-prepare-report-artifact; AGENTS and doc references updated |
| 2026-12-03 12:12 | review | - | - | correction: review-fix commits were rewritten to 8df4636b dbb42a0a 9fda4e62 after review; backup tag backup/re-review-minors-20261203 |
| 2026-12-03 12:12 | review | - | - | fixed ADR number collision, warning-text assertions, non-warmup BG cases, and env-prepare ADR dependency naming @ 8df4636b dbb42a0a 9fda4e62 |
| 2026-12-03 12:12 | verify | `PYTHONPATH=".;./scripts;./modules/envgene;./modules/envgene-shared;./modules/dpg/src" python -m pytest --noconftest scripts/tests/pipeline/test_instance_pipeline_report.py scripts/tests/pipeline/test_metrics_collector_cli.py scripts/tests/pipeline/test_metrics_collector_portable.py scripts/tests/pipeline/test_metrics_collector_activity.py -q --no-header` | 0 | 102 passed after review fixes @ 9fda4e62 |
| 2026-12-03 12:12 | verify | `npx markdownlint-cli2 --config .github/linters/.markdown-lint.yml AGENTS.md docs/envgene-pipelines.md docs/adr/0014-prefer-gitlab-instance-pipeline-conditions-over-github.md openspec/changes/instance-pipeline-report-v2/proposal.md openspec/changes/instance-pipeline-report-v2/component-design.md openspec/changes/instance-pipeline-report-v2/plan.md openspec/changes/instance-pipeline-report-v2/tasks.md openspec/changes/instance-pipeline-report-v2/ledger.md` | 0 | 0 issues @ 9fda4e62 |
| 2026-12-03 12:25 | review | - | - | review ready by envgene-reviewer @ 1c422a8c, 0 critical, 0 important, 0 minor |
| 2026-12-03 12:25 | review | - | - | gate: review confirmed by miyamuraga @ 9fda4e62; envgene-reviewer ready, 0 critical, 0 important, 0 minor |
| 2026-12-04 10:00 | implement | - | - | decision: the `pipe_parameters` plugin is removed from `build_params()`; the parameters it set move to open source later as ordinary pipeline parameters; this settles the docs-stage contradiction on plugin-changed values (miyamuraga, chat) |
| 2026-12-04 10:30 | verify | `CI_PROJECT_DIR=$PWD PYTHONPATH=".;./scripts;./modules/envgene;./modules/envgene-shared;./modules/dpg/src;./modules/artifact-searcher" python -m pytest --noconftest scripts/tests/pipeline/test_pipeline_parameters_dotenv.py scripts/tests/pipeline/test_instance_pipeline_report.py scripts/tests/pipeline/test_metrics_collector_cli.py scripts/tests/pipeline/test_metrics_collector_portable.py scripts/tests/pipeline/test_metrics_collector_activity.py -q --no-header` | 0 | 121 passed @ c38803e5 |
| 2026-12-04 10:30 | verify | `CI_PROJECT_DIR=$PWD PYTHONPATH=".;./scripts;./modules/envgene;./modules/envgene-shared;./modules/dpg/src;./modules/artifact-searcher" python -m pytest --noconftest --continue-on-collection-errors scripts/tests/pipeline -q --no-header` | 1 | 2 failed, 136 passed, 3 errors @ c38803e5; baseline 7a06ca04 has the same 2 failures and 3 collection errors (`sbom_generator` not importable), no new failures |
| 2026-12-04 11:00 | review | - | - | review ready with fixes by envgene-reviewer @ 8da1e92f, 0 critical, 3 important, 2 minor |
| 2026-12-04 11:00 | review | - | - | I-1 CMDB_import step unreachable without the plugin: read `CMDB_IMPORT` in `build_params()` chosen by miyamuraga |
| 2026-12-04 11:10 | verify | `CI_PROJECT_DIR=$PWD PYTHONPATH=".;./scripts;./modules/envgene;./modules/envgene-shared;./modules/dpg/src;./modules/artifact-searcher" python -m pytest --noconftest --continue-on-collection-errors scripts/tests/pipeline -q --no-header` | 1 | 2 failed, 138 passed, 3 errors @ 109725f9; same 2 failures and 3 collection errors as baseline 7a06ca04, no new failures |
| 2026-12-04 11:40 | verify | - | - | commits after 109725f9 up to 239f251a change only Markdown; the verify row @ 109725f9 holds |
| 2026-12-04 11:40 | verify | - | - | lint: not run: no docker |
| 2026-12-04 11:40 | review | - | - | review ready by envgene-reviewer @ 239f251a, 0 critical, 0 important, 2 minor (verify row SHA, CMDB_IMPORT now in every report config as DEFAULT_VAR `False`: noted for the PR) |
| 2026-12-04 12:10 | review | - | - | gate: review confirmed by miyamuraga @ 5ff781cd; envgene-reviewer ready, 0 critical, 0 important, 2 minor |
| 2026-12-04 12:10 | docs | - | - | coverage: 12 rows (3 to write, 6 already updated, 0 not here, 3 no doc needed), range a3976a62..5ff781cd |
| 2026-12-04 12:10 | docs | - | - | 4 files updated; reviewing-docs: pass; discrepancy-audit: 1 contradiction (plugin-changed values, settled by the plugin removal: code moved), 1 unverifiable (the report hand-off in the CI template outside this repository) @ 5ff781cd |
| 2026-12-04 12:10 | docs | `npx markdownlint-cli2 --config .github/linters/.markdown-lint.yml AGENTS.md docs/adr/0014-prefer-gitlab-instance-pipeline-conditions-over-github.md docs/envgene-pipelines.md docs/features/metrics-collector-events.md docs/glossary.md docs/technical-design/metrics-collector-activity.md github_workflows/instance-repo-pipeline/.github/README.md schemas/AGENTS.md` | 0 | 0 issues @ 5ff781cd |
| 2026-12-04 12:10 | docs | - | - | lint: not run: no docker |
| 2026-12-04 12:10 | docs | - | - | gate: docs check passes @ 5ff781cd |
| 2026-12-04 13:00 | implement | - | - | decision: of the internal plugin's parameters, `CMDB_IMPORT_APP_DEFS` and `CMDB_IMPORT_REG_DEFS` move to `build_params()` like `CMDB_IMPORT`; `DELTA_DEPLOY` keeps its default `NONE`; the `GITLAB_RUNNER_TAG_NAME` default `NETCRACKER` does not move (miyamuraga, chat) |
| 2026-12-04 13:00 | verify | `CI_PROJECT_DIR=$PWD PYTHONPATH=".;./scripts;./modules/envgene;./modules/envgene-shared;./modules/dpg/src;./modules/artifact-searcher" python -m pytest --noconftest --continue-on-collection-errors scripts/tests/pipeline -q --no-header` | 1 | 2 failed, 142 passed, 3 errors @ 612f26eb; same 2 failures and 3 collection errors as baseline 7a06ca04, no new failures |
| 2026-12-04 13:00 | verify | - | - | lint: not run: no docker |
| 2026-12-04 13:20 | review | - | - | review ready by envgene-reviewer @ 21dad93a, 0 critical, 0 important, 3 minor; plan 2.4 names and proposal wrap fixed, later commits change only OpenSpec Markdown so the verify row @ 612f26eb holds |
| 2026-12-04 13:40 | docs | - | - | note: outside this change, `docs/instance-pipeline-parameters.md:279` says `CMDB_IMPORT` is processed at `GITLAB_DEPLOY` too, while `orchestrator.py:343` and `Envgene.yml:195` act on it only outside `GITLAB_DEPLOY`; the condition stays, the doc line is a separate fix (miyamuraga, chat) |
| 2026-12-04 13:40 | review | - | - | gate: review confirmed by miyamuraga @ c227f22c; envgene-reviewer ready, 0 critical, 0 important, 3 minor |
| 2026-12-04 13:40 | docs | - | - | coverage: 13 rows (3 to write, 6 already updated, 0 not here, 4 no doc needed), range a3976a62..c227f22c |
| 2026-12-04 13:40 | docs | - | - | 4 files updated; reviewing-docs: pass; discrepancy-audit: 1 contradiction (plugin-changed values, settled by the plugin removal: code moved), 1 unverifiable (the report hand-off in the CI template outside this repository) @ c227f22c |
| 2026-12-04 13:40 | docs | - | - | lint: not run: no docker |
| 2026-12-04 13:40 | docs | - | - | gate: docs check passes @ c227f22c |
| 2026-12-08 13:50 | implement | - | - | decision (Kris, chat, the job finish time design doc): the finish time comes from the GitLab server - the `Date` header of `CI_SERVER_URL`, then `GET /job` with the `JOB-TOKEN` header, then the runner clock; the report names which one it used |
| 2026-12-08 13:55 | implement | `pytest scripts/tests/pipeline/test_job_time.py -q` | 1 | red: no `pipeline.job_time` module (task 1.3) |
| 2026-12-08 14:05 | implement | `pytest scripts/tests/pipeline/test_job_time.py -q` | 0 | 12 passed, all eight design cases (task 1.3) |
| 2026-12-08 14:10 | implement | `pytest scripts/tests/pipeline/test_instance_pipeline_report.py -q` | 1 | red: `server_time()` absent, `timeSource` absent, a negative duration clamped to `0:00:00` (task 1.3) |
| 2026-12-08 14:20 | implement | `pytest scripts/tests/pipeline/test_job_time.py scripts/tests/pipeline/test_instance_pipeline_report.py scripts/tests/pipeline/test_metrics_collector_portable.py -q` | 0 | 54 passed; the portable run copies `job_time` and its collector answers `HEAD`, so the copied client takes the real path |
| 2026-12-08 14:25 | implement | `ruff check` on the two modules and four test files | 0 | all checks passed |
| 2026-12-08 14:30 | verify | - | - | measured against two reachable GitLab servers: `time_source = server_date_header` on both, one second resolution, no CA file needed |
| 2026-12-08 14:30 | verify | - | - | the whole `scripts/tests/pipeline` suite not run here: `pipeline.orchestrator` does not import on this workstation, its installed modules are from another branch; CI runs it |
| 2026-12-08 14:35 | docs | - | - | `docs/technical-design/metrics-collector-activity.md`: `timeSource` in both field tables, the finish-time limitation rewritten for the server clock, seven JSON examples gain the field |
| 2026-12-08 14:40 | verify | `openspec validate instance-pipeline-report-v2 --strict --no-interactive` | - | not run: no openspec on this workstation, CI and the owner run it |
| 2026-12-08 14:40 | docs | - | - | lint: not run: no docker |
| 2026-12-09 13:20 | implement | - | - | decision (Kris, review of PR #2035): the `Date` header is the only source, the runner clock with a warning when it fails; no `timeSource`; one server time per job, shared by the stage and the report; a repeated `after_script` checks the stop receipt before it rewrites the report |
| 2026-12-09 13:30 | verify | `pytest scripts/tests/pipeline/ -q` (python:3.12 container) | 0 | 223 passed @ 4dbdb32d |
| 2026-12-09 13:30 | docs | `markdownlint` 0.50.1 on the changed Markdown | 0 | the MD060 table alignment that failed `run-lint` is fixed @ 4dbdb32d; CI `run-lint` green @ 4dbdb32d |
| 2026-12-09 14:10 | review | envgene-reviewer @ 4dbdb32d | - | ready with fixes: 0 critical, 3 important (comments in new code, tests asserting log text, verify rows without sha), 8 minor; all fixed in f463ee0d |
| 2026-12-09 14:20 | verify | `pytest scripts/tests/pipeline/ -q` (python:3.12 container) | 0 | 223 passed @ f463ee0d |
| 2026-12-09 14:20 | verify | `ruff check` (0.11.0) on the changed modules and tests | 0 | all checks passed @ f463ee0d |
| 2026-12-09 14:20 | verify | `openspec validate instance-pipeline-report-v2 --strict --no-interactive` | 0 | valid @ f463ee0d |
| 2026-12-09 14:20 | docs | `markdownlint` 0.50.1 on the changed Markdown | 0 | clean @ f463ee0d |
| 2026-12-09 15:00 | implement | - | - | decision (Kris, chat): `job_time` uses `requests` like the rest of the client; no `CI_SERVER_URL` warns like any other fallback; the pipeline `startedAt` row names `CI_PIPELINE_CREATED_AT` |
| 2026-12-09 15:05 | verify | `pytest scripts/tests/pipeline/ -q` (python:3.12 container), `ruff check` (0.11.0), `openspec validate --strict`, `markdownlint` 0.50.1 | 0 | 221 passed, ruff clean, valid, markdownlint clean @ 5351e1b3 |
| 2026-12-09 15:30 | verify | `pytest scripts/tests/pipeline/ -q` (python:3.12 container), `ruff check` (0.11.0) | 0 | 222 passed with the runner-clock-off test of "The clocks behind the two ends", ruff clean @ 55166e87 |
| 2026-12-09 16:00 | implement | - | - | decision (Kris, chat): a finish before the start keeps a negative `time` with a leading `-` and a warning, so the clock skew stays visible; the schema pattern allows the sign |
| 2026-12-09 16:05 | verify | `pytest scripts/tests/pipeline/ -q` (python:3.12 container), `ruff check` (0.11.0), `openspec validate --strict`, `markdownlint` 0.50.1 | 0 | 223 passed, ruff clean, valid, markdownlint clean @ 08165482 |
| 2026-12-10 10:12 | implement | - | - | decision (Kris, chat): the reported version comes from the image the job runs in, the tag of `CI_JOB_IMAGE`, not from `envgen_image` - a pipeline or project variable outranks every `.gitlab-ci.yml` variable (docs.gitlab.com/ci/variables/#cicd-variable-precedence), so a replaced image leaves `ENVGENE_VERSION` behind (task 8.1) |
| 2026-12-10 10:12 | implement | `PYTHONPATH=".;./scripts" pytest --noconftest scripts/tests/pipeline/test_metrics_collector_activity.py -q` | 1 | red: `technicalversion` is `v3.38.0` where `CI_JOB_IMAGE` names `feature_pdpldevops-27508`, 2 failed, 25 passed (task 8.1) |
| 2026-12-10 10:12 | verify | `PYTHONPATH=".;./scripts" pytest --noconftest scripts/tests/pipeline/test_metrics_collector_activity.py scripts/tests/pipeline/test_metrics_collector_portable.py -q` | 0 | 28 passed; the version tests clear `CI_JOB_IMAGE` so a CI job image cannot set the expected value @ 6e85a301e + task 8.1 |
| 2026-12-10 10:12 | verify | `ruff check` on the module and the two test files | 0 | all checks passed |
| 2026-12-10 10:12 | verify | - | - | the rest of `scripts/tests/pipeline` not usable on this workstation: `envgenehelper` resolves to the installed copy of another clone, so `PipelineType.LEGACY` and `get_sbom_cache_enabled` are missing; CI runs it |
| 2026-12-10 10:12 | verify | `openspec validate instance-pipeline-report-v2 --strict` | - | not run: no openspec on this workstation, CI and the owner run it |
| 2026-12-10 10:12 | verify | - | - | lint: not run: no docker |
| 2026-12-10 10:40 | implement | - | - | decision (Kris, chat): `ENVGENE_VERSION` stays the reported version; only when the image the job runs in names another version does the report take the image version, with a warning naming both, and reading the image never fails the run - the fallback is `ENVGENE_VERSION` (task 8.1) |
| 2026-12-10 10:40 | implement | `PYTHONPATH=".;./scripts" pytest --noconftest scripts/tests/pipeline/test_metrics_collector_activity.py -q` | 1 | red: no warning on the mismatch, no warning on an unset version, an unreadable image raises instead of falling back |
| 2026-12-10 10:40 | verify | `PYTHONPATH=".;./scripts" pytest --noconftest scripts/tests/pipeline/test_metrics_collector_activity.py scripts/tests/pipeline/test_metrics_collector_portable.py -q` | 0 | 31 passed: the five `The reported version names the image the run executed in` scenarios, the version tests clear `CI_JOB_IMAGE`, the portable run keeps `caplog` silence @ 861f1bb11 + task 8.1 |
| 2026-12-10 10:40 | verify | `ruff check` on the module and the two test files | 0 | all checks passed |
| 2026-12-10 10:45 | implement | - | - | correction of the red row above: 3 failed, 27 passed - the reported values already matched, the failures were the two missing warnings and the raise that escaped instead of falling back |
| 2026-12-10 11:05 | implement | - | - | decision (Kris, chat): an image that carries no tag also gets a warning, so a run whose version cannot be verified from the image stays visible (task 8.1) |
| 2026-12-10 11:05 | implement | `PYTHONPATH=".;./scripts" pytest --noconftest scripts/tests/pipeline/test_metrics_collector_activity.py -q` | 1 | red: no warning for the untagged and the digest image, 2 failed, 28 passed |
| 2026-12-10 11:05 | verify | `PYTHONPATH=".;./scripts" pytest --noconftest scripts/tests/pipeline/test_metrics_collector_activity.py scripts/tests/pipeline/test_metrics_collector_portable.py -q` | 0 | 31 passed: six `The reported version names the image the run executed in` scenarios; a run with no CI job image still logs nothing |
| 2026-12-10 11:05 | verify | `ruff check` on the module and the test file | 0 | all checks passed |
