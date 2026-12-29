# Plan: instance-pipeline-report-v2

**Goal:** Emit the Instance pipeline metrics report as the stage-structured `EnvGeneInstancePipelineReport` v2.
**Approach:** One report file in the client state directory. Every hook reads it, updates its part, writes it
back, and sends it. The CI template calls `job-start --job <name>` and `job-end --job <name>`. The client picks
the event and the sync stage status, and the stage status is the outcome of the whole job from
`CI_JOB_STATUS`. The orchestrator writes the env-prepare stage and the final config into the file and sends
nothing. The code lands on `feat/instance-pipeline-report-v2`, rebased on this change.
**Change:** openspec/changes/instance-pipeline-report-v2/ (proposal, specs, component-design, tasks)
**Commands:** one test: `PYTHONPATH=".:./scripts" python -m pytest scripts/tests/pipeline/<file> -k <name>`; all
tests: `PYTHONPATH=".:./scripts" python -m pytest scripts/tests/` and `cd cucumber_tests && ./run_bdd_tests.sh`;
lint: `docker run --rm -e RUN_LOCAL=true --env-file .github/super-linter.env -v "$(pwd)":/tmp/lint
ghcr.io/super-linter/super-linter:slim-v8.7.0`

## Global constraints

- The client files copied to the sync image import only the standard library, `requests`, `cloudevents`,
  and `jsonschema` with its dependencies. `jsonschema` is optional: without it the client logs a warning
  and sends without validation.
  Code that needs the `envgene` packages runs only in env-prepare.
- Metrics reporting never breaks the main flow. Any failure in it - the collector, the state file, the
  deploy report, schema validation, a missing library or schema file - logs a warning, the run continues,
  and every command exits 0.
- The report is validated against `schemas/instance-pipeline-report.schema.json` before every send. A
  report that fails validation is logged as a warning and sent as is.
- `config` values are read from the job environment before `build_params()` normalizes them, in `job-start`
  and at the start of `dispatch()` before `prepare_job()`. `METRICS_COLLECTOR_TRACE_ID` is not a parameter.
  `CRED_ROTATION_PAYLOAD` and `ENV_INVENTORY_CONTENT` never enter the report.
- An empty value is not passed. A parameter without a value and without a default is omitted.
- `source` carries only `kind`: `INPUT_VAR` or `DEFAULT_VAR`. A default computed from other parameters is
  `DEFAULT_VAR`.
- When the user does not pass `DEPLOYMENT_SESSION_ID`, `start` omits it and the later events carry it as
  `DEFAULT_VAR`.
- The sync scheduling rule matches the internal GitLab CI template: `PIPELINE_TYPE` is `GITLAB_DEPLOY` and
  the run is `DEPLOY`, or `BGD` with `BGD_OPERATION` `warmup`, compared without case. The GitHub instance
  workflow is not the source of truth for this rule.
- Sync stage: `SKIPPED` when the run does not schedule sync, `NOT_STARTED` when env-prepare fails before a
  scheduled sync, no `data` in both. A missing or unreadable deploy report leaves the stage without `data`, and
  `stop` is still sent.
- Pipeline status rollup: `FAILED`, else `CANCELLED`, else `UNKNOWN`, else `SUCCESS`. `SKIPPED` and
  `NOT_STARTED` stages do not count. The pipeline never reports `SKIPPED`. The envelope `status` mirrors it.
- A multi-environment run creates no report file and sends no events.
- An event over 1 MiB is not sent and is logged, as in v1.
- After a successful `stop`, another `stop` for the same `CI_JOB_ID` is not sent.
- `env-prepare-report.json` keeps its current content. The report reuses the same step list.

## Contracts

- C-1: event `data` is `EnvGeneInstancePipelineReport` v2 (`schemas/instance-pipeline-report.schema.json`);
  covered in steps 1.1.1, 4.2.1.
- C-2: commands `trace-id`, `job-start --job env-prepare|sync`, `job-end --job env-prepare|sync`, exit 0 on
  every Metrics Collector error; covered in steps 6.1.1, 6.3.1.
- C-3: state file `.metrics-collector-client/state/<key>/instance-pipeline-report.json` holds the C-1 object;
  covered in steps 1.1.1, 6.3.1.
- C-4: env-prepare stage `data` is `EnvPrepareReport` v1 with the steps of `env-prepare-report.json`; covered
  in step 1.1.3.
- C-5: `deploy-report.json` in `CI_PROJECT_DIR`, any JSON object, carried as is; covered in steps 5.1.1, 5.4.1.
- C-6: parameter keys and defaults from `build_params()` and `resolve_env_names()`, env-prepare only; covered
  in steps 2.1.1, 2.2.1.
- C-7: CI variables `CI_JOB_STATUS`, `CI_JOB_ID`, `CI_JOB_URL`, `CI_JOB_STARTED_AT`, `CI_PIPELINE_ID`,
  `CI_PIPELINE_URL`, `CI_PIPELINE_CREATED_AT`, `CI_PROJECT_ID`, `CI_PROJECT_URL`, `GITLAB_USER_LOGIN`,
  `GITLAB_USER_EMAIL`; covered in steps 1.2.1, 3.1.2.
- C-8: `POST {DOBP_METRICS_COLLECTOR_URL}/api/v1/activity`, CloudEvents 1.0 structured mode, envelope
  unchanged; covered in step 6.1.1.

## Review focus

- A boolean default such as `GENERATE_EFFECTIVE_SET` -> reported as `str(value)`, `"False"`, as in v1; test
  in step 2.1.1.
- `CI_JOB_STATUS` absent or not terminal (a local run, a call outside `after_script`) -> the stage is
  `UNKNOWN`. The orchestrator status is not a second source; test in step 3.1.2.
- `job-start` or `job-end --job sync` without a report file (the artifact did not arrive) -> logs a warning
  and sends a reduced report: empty `config`, env-prepare stage `UNKNOWN` without `data`, and the sync stage;
  test in step 6.3.1.
- Every failure path of the reporting -> a `WARNING` log record, the run continues, exit 0. Each failure test
  asserts the record with `caplog`; tests in steps 4.1.1, 5.4.1, 6.3.1.

## Task 1.1: Report stage level

**Files:** create `scripts/pipeline/instance_pipeline_report.py`; test
`scripts/tests/pipeline/test_instance_pipeline_report.py`
**Interfaces:** `report_path() -> Path`; `load_report() -> dict | None`; `save_report(report: dict) -> None`;
`new_report(config: list[dict]) -> dict`; `start_stage(report, name) -> None`;
`finish_stage(report, name, status, data=None) -> None`; `add_stage(report, name, status) -> None`
(used by 1.2, 3.1, 5.x, 6.x)
**Scenario:** specs/instance-pipeline-report/spec.md, "A run with env-prepare and deploy"

- [ ] 1.1.1 Write the failing tests `test_new_report_is_v2_with_empty_stages`,
  `test_save_and_load_round_trip` (atomic write into `report_path()`, the same key rule as the v1 state
  directory), and `test_report_validates_against_schema` (a report with both stages validates against
  `schemas/instance-pipeline-report.schema.json`).
- [ ] 1.1.2 Run the one-test command; expect FAIL: module `pipeline.instance_pipeline_report` missing.
- [ ] 1.1.3 Minimal code: the module with the functions above. `finish_stage(..., data=...)` for env-prepare
  takes the `EnvPrepareReport` dict built from `serialize_step_results()`, so it equals `env-prepare-report.json`.
- [ ] 1.1.4 Run the one-test command; expect PASS; run all tests; no new failures.
- [ ] 1.1.5 Tick `1.1` in tasks.md; commit `feat: Add the instance-pipeline report v2 model`.

## Task 1.2: Pipeline and stage timings

**Files:** modify `scripts/pipeline/instance_pipeline_report.py`; test `test_instance_pipeline_report.py`
**Interfaces:** `finish_report(report) -> None`; `format_duration(seconds: int) -> str` (`H:MM:SS`)
**Scenario:** specs/instance-pipeline-report/spec.md, "A completed run"

- [ ] 1.2.1 Write the failing tests `test_stage_timings_from_ci_job_started_at` and
  `test_report_timings_from_pipeline_created_at`.
- [ ] 1.2.2 Run; expect FAIL: no `startedAt`, `finishedAt`, `time`.
- [ ] 1.2.3 Minimal code: `startedAt` from `CI_JOB_STARTED_AT` and `CI_PIPELINE_CREATED_AT`, `finishedAt` is the
  UTC time of the call, `time` is the difference. GitLab always sets `CI_JOB_STARTED_AT`.
- [ ] 1.2.4 Run; expect PASS; all tests; no new failures.
- [ ] 1.2.5 Tick `1.2`; commit `feat: Add pipeline and stage timings to the report`.

## Task 1.3: One clock behind the start and the finish

**Files:** add `scripts/pipeline/job_time.py`; modify `scripts/pipeline/instance_pipeline_report.py`,
`scripts/pipeline/metrics_collector_cli.py`, `schemas/instance-pipeline-report.schema.json`,
`docs/technical-design/metrics-collector-activity.md`, `scripts/tests/pipeline/test_metrics_collector_portable.py`;
test `test_job_time.py`, `test_instance_pipeline_report.py`, `test_metrics_collector_cli.py`
**Interfaces:** `get_server_now() -> datetime`; `server_time() -> str`, cached per process; report fields
`finishedAt`, `time`
**Scenario:** specs/instance-pipeline-report/spec.md, "The clocks behind the two ends", "GitLab gives no
time", "The finish time precedes the start time"

- [x] 1.3.1 Write the failing tests of `test_job_time.py`: the `Date` header of a HEAD that follows no
  redirect, the GitLab CA file, an answer without the header, an unreachable server, and no `CI_SERVER_URL`,
  each of the last three with a warning.
- [x] 1.3.2 Run; expect FAIL: no `pipeline.job_time` module.
- [x] 1.3.3 Minimal code: `job_time.get_server_now()` with the `Date` header, then the runner clock with a
  warning; `requests` as the rest of the client, 5 s timeout, `CI_SERVER_TLS_CA_FILE`.
- [x] 1.3.4 Write the failing report tests: one server time shared by a stage and the report, and a negative
  `time` with a warning when the finish precedes the start.
- [x] 1.3.5 Run; expect FAIL: `server_time()` absent, a negative duration clamped to `0:00:00`.
- [x] 1.3.6 Minimal code: `_set_finish` takes the GitLab server time; `_duration` reports the negative duration
  and warns instead of clamping; the schema gains the new `time` and `finishedAt` descriptions.
- [x] 1.3.6a `_send_stop` checks the stop receipt before `finish_report` and `save_report`, so a repeated
  `after_script` keeps the first `finishedAt`; test it in `test_metrics_collector_cli.py`.
- [x] 1.3.7 Add `job_time` to the files the portable test copies, and let its collector answer `HEAD` so the
  copied client proves the real path.
- [x] 1.3.8 Run `pytest scripts/tests/pipeline/`; expect PASS, no network use: the CI time variables are
  cleared in the fixtures that build a report.
- [x] 1.3.9 Tick `1.3`; commit `fix: Read the report finish time from the GitLab server`.

## Task 2.1: Parameter source

**Files:** modify `scripts/pipeline/instance_pipeline_report.py`; test `test_instance_pipeline_report.py`
**Interfaces:** `config_entries(inputs: dict[str, str], params: dict) -> list[dict]`
**Scenario:** specs/instance-pipeline-report/spec.md, all four scenarios of "Each reported parameter carries its
source"

- [ ] 2.1.1 Write the failing tests: `test_passed_parameter_is_input_var`, `test_default_parameter_is_default_var`,
  `test_empty_input_reports_default_or_omits`, `test_computed_default_is_default_var` (`ENV_NAMES` from the
  pair, `SD_REPO_MERGE_MODE` from `SD_DELTA`), `test_sensitive_parameters_are_omitted`,
  `test_boolean_default_is_python_str`. Each entry is `{name, value, source: {kind}}`.
- [ ] 2.1.2 Run; expect FAIL: `config_entries` missing.
- [ ] 2.1.3 Minimal code: walk the `params` keys in order. A key in `inputs` is `INPUT_VAR` with the raw value.
  Otherwise a non-empty `params` value is `DEFAULT_VAR` with `str(value)`, as in v1.
- [ ] 2.1.4 Run; expect PASS; all tests; no new failures.
- [ ] 2.1.5 Tick `2.1`; commit `feat: Report the source of each pipeline parameter`.

## Task 2.2: Values before normalization

**Files:** modify `scripts/pipeline/pipeline_parameters.py`, `scripts/pipeline/orchestrator.py`; test
`scripts/tests/pipeline/test_pipeline_parameters_dotenv.py`, `scripts/tests/pipeline/test_orchestrator_report.py`
**Interfaces:** `snapshot_inputs() -> dict[str, str]` in `pipeline_parameters.py`;
`run_single_env_pipeline(inputs: dict[str, str] | None = None)`
**Scenario:** specs/instance-pipeline-report/spec.md, "A flag passed in a non-canonical form"

- [ ] 2.2.1 Write the failing tests `test_snapshot_inputs_keeps_raw_values` (`ENV_BUILDER=True` stays `True`,
  empty values and `METRICS_COLLECTOR_TRACE_ID` are absent) and `test_dispatch_reports_raw_value`
  (`dispatch()` writes `ENV_BUILDER` `True` into the report file although `from_env()` normalizes it).
- [ ] 2.2.2 Run; expect FAIL.
- [ ] 2.2.3 Minimal code: `snapshot_inputs()` reads the non-empty environment values of the `build_params()`
  keys. `dispatch()` calls it before `prepare_job()` and passes it to `run_single_env_pipeline()`.
- [ ] 2.2.4 Run; expect PASS; all tests; no new failures.
- [ ] 2.2.5 Tick `2.2`; commit `feat: Report pipeline parameters before normalization`.

## Task 2.3: No parameters plugin

**Files:** modify `scripts/pipeline/pipeline_parameters.py`; test
`scripts/tests/pipeline/test_pipeline_parameters_dotenv.py`
**Interfaces:** `build_params() -> dict` no longer runs `/module/scripts/plugins/pipe_parameters`

- [ ] 2.3.1 Write the failing test `test_build_params_runs_no_pipe_parameters_plugin`: a `PluginEngine`
  stand-in that loads a module and sets `PROFILE` to `plugin`; `build_params()` still returns `prod`.
- [ ] 2.3.2 Run; expect FAIL.
- [ ] 2.3.3 Minimal code: delete the plugin call and the unused `PluginEngine` import.
- [ ] 2.3.4 Run; expect PASS; all tests; no new failures.
- [ ] 2.3.5 Tick `2.3`; commit `feat: Remove the pipe_parameters plugin hook`.

## Task 2.4: CMDB import flags without the plugin

**Files:** modify `scripts/pipeline/pipeline_parameters.py`; test
`scripts/tests/pipeline/test_pipeline_parameters_dotenv.py`
**Interfaces:** `build_params()` returns the `CMDB_IMPORT`, `CMDB_IMPORT_APP_DEFS` and
`CMDB_IMPORT_REG_DEFS` keys

- [ ] 2.4.1 Write the failing tests `test_cmdb_import_parameter_is_read`,
  `test_cmdb_import_parameter_defaults_to_false`, `test_cmdb_import_definition_flags_are_read` and
  `test_cmdb_import_definition_flags_default_to_false`.
- [ ] 2.4.2 Run; expect FAIL.
- [ ] 2.4.3 Minimal code: the three flags read with `to_bool(getenv(...))` in `build_params()`.
- [ ] 2.4.4 Run; expect PASS; all tests; no new failures.
- [ ] 2.4.5 Tick `2.4`; commit `feat: Read CMDB_IMPORT as a pipeline parameter` and
  `feat: Read the CMDB import definition flags as pipeline parameters`.

## Task 3.1: Status rollup

**Files:** modify `scripts/pipeline/instance_pipeline_report.py`; test `test_instance_pipeline_report.py`
**Interfaces:** `rollup(stages: list[dict]) -> str`; `stage_status_from_ci(value: str | None) -> str | None`
**Scenario:** specs/instance-pipeline-report/spec.md, the three scenarios of "Pipeline status is the rollup of
its stages"

- [ ] 3.1.1 Write the failing tests `test_rollup_failed_wins`, `test_rollup_cancelled_without_failed`,
  `test_rollup_ignores_skipped_and_not_started`, `test_rollup_unknown`, `test_rollup_never_skipped`.
- [ ] 3.1.2 Write the failing tests `test_stage_status_from_ci_job_status` (`success`, `failed`, `canceled`)
  and `test_stage_status_without_terminal_ci_job_status` (absent or `running` gives `UNKNOWN`).
- [ ] 3.1.3 Run; expect FAIL.
- [ ] 3.1.4 Minimal code: `rollup()` and `stage_status_from_ci()`.
- [ ] 3.1.5 Run; expect PASS; all tests; no new failures.
- [ ] 3.1.6 Tick `3.1`; commit `feat: Roll up the pipeline status from its stages`.

## Task 4.1: Report identity

**Files:** modify `scripts/pipeline/metrics_collector_activity.py`; test
`scripts/tests/pipeline/test_metrics_collector_activity.py`
**Interfaces:** `MetricsCollectorActivity.send(event_type: str, report: dict) -> bool` (transport only, used by
6.x)
**Scenario:** specs/instance-pipeline-report/spec.md, "A report is emitted"

- [ ] 4.1.1 Write the failing test `test_send_posts_report_as_data`: the event `data` is the report, the
  envelope `status` is `report["status"]`, the envelope fields stay as in v1. Write the failing tests
  `test_invalid_report_logs_warning_and_is_sent` and `test_missing_validator_logs_warning_and_is_sent`
  (no `jsonschema` or no schema file): each asserts a `WARNING` record in `caplog` and that the event is posted
  unchanged.
- [ ] 4.1.2 Run; expect FAIL: `send` missing.
- [ ] 4.1.3 Minimal code: `send()` validates the report with `jsonschema` against
  `schemas/instance-pipeline-report.schema.json` before the POST, logs a warning on errors, and sends anyway.
  The schema directory is found next to the client, so the copy in the sync image carries both schema files.
  Reduce `MetricsCollectorActivity` to the transport. Remove the v1 report code
  (`_event_data`, `_completion_data`, `record_completion`, `send_start`, `send_running`, `send_stop`) and the v1
  tests that cover it.
- [ ] 4.1.4 Run; expect PASS; all tests; no new failures.
- [ ] 4.1.5 Tick `4.1`; commit `feat: Send the instance-pipeline report as the event data`.

## Task 4.2: Schema

**Files:** test `scripts/tests/pipeline/test_instance_pipeline_report.py`
**Scenario:** tasks.md 4.2, the schema validates a sample v2 report

- [ ] 4.2.1 Write the test `test_schema_examples_validate`: every example in the schema and the report built
  in 1.1.1 validate, and the env-prepare stage `data` validates against `env-prepare-report.schema.json`.
- [ ] 4.2.2 Run; expect PASS (the schema exists at 9d7bb148). A failure is a schema bug: fix the schema in
  the same step.
- [ ] 4.2.3 Tick `4.2`; commit `test: Validate the instance-pipeline report schema`.

## Task 5.1: Sync stage carries the deploy report

**Files:** modify `scripts/pipeline/metrics_collector_cli.py`; test
`scripts/tests/pipeline/test_metrics_collector_cli.py`
**Scenario:** specs/instance-pipeline-report-sync-stage/spec.md, "The deploy job runs and succeeds"

- [ ] 5.1.1 Write the failing test `test_sync_job_end_nests_deploy_report`: a report file from env-prepare and
  a `deploy-report.json`, `CI_JOB_STATUS=success`, `job-end --job sync` sends `stop` with the sync stage
  `SUCCESS` and `data` equal to the file content.
- [ ] 5.1.2 Run; expect FAIL.
- [ ] 5.1.3 Minimal code: `job-end --job sync` reads `deploy-report.json`, finishes the sync stage, finishes the
  report, saves it, sends `stop`.
- [ ] 5.1.4 Run; expect PASS; all tests; no new failures.
- [ ] 5.1.5 Tick `5.1`; commit `feat: Nest the deploy report under the sync stage`.

## Task 5.2: Sync stage when the deploy job does not run

**Files:** modify `scripts/pipeline/metrics_collector_cli.py`, `instance_pipeline_report.py`; test
`test_metrics_collector_cli.py`
**Interfaces:** `sync_scheduled(report: dict) -> bool` in `instance_pipeline_report.py`
**Scenario:** specs/instance-pipeline-report-sync-stage/spec.md, "The deploy job is not scheduled" and
"Env-prepare fails before a scheduled deploy job"

- [ ] 5.2.1 Write the failing tests `test_env_prepare_end_without_sync_sends_stop_with_skipped`
  (`PIPELINE_TYPE` `LEGACY`, `GITLAB_DEPLOY` with `OPERATION_TYPE` `clean`, and `GITLAB_DEPLOY` with
  `OPERATION_TYPE` `BGD` and non-warmup `BGD_OPERATION` values),
  `test_env_prepare_end_with_sync_sends_running`, and
  `test_env_prepare_failure_before_sync_sends_stop_with_not_started`.
- [ ] 5.2.2 Run; expect FAIL.
- [ ] 5.2.3 Minimal code: `sync_scheduled()` reads `PIPELINE_TYPE`, `OPERATION_TYPE`, and `BGD_OPERATION` from
  the report `config`. `job-end --job env-prepare` sends `running` when sync is scheduled and env-prepare did not fail
  or cancel. Otherwise it adds the sync stage as `SKIPPED` or `NOT_STARTED` and sends `stop`.
- [ ] 5.2.4 Run; expect PASS; all tests; no new failures.
- [ ] 5.2.5 Tick `5.2`; commit `feat: Report a sync stage that does not run`.

## Task 5.3: Deploy failure

**Files:** test `test_metrics_collector_cli.py`
**Scenario:** specs/instance-pipeline-report-sync-stage/spec.md, "The deploy job fails"

- [ ] 5.3.1 Write the test `test_sync_job_end_failed_keeps_deploy_report`: `CI_JOB_STATUS=failed`, the sync
  stage is `FAILED` with the deploy report, the pipeline and envelope status are `FAILED`.
- [ ] 5.3.2 Run; expect PASS after 5.1 and 3.1. A failure means a fix in `job-end`.
- [ ] 5.3.3 Tick `5.3`; commit `test: Cover a failed deploy in the sync stage`.

## Task 5.4: Missing deploy report

**Files:** modify `scripts/pipeline/metrics_collector_cli.py`; test `test_metrics_collector_cli.py`
**Scenario:** specs/instance-pipeline-report-sync-stage/spec.md, "The deploy report is missing"

- [ ] 5.4.1 Write the failing tests `test_sync_job_end_without_deploy_report` (no file, invalid JSON, a JSON
  list): the stage has status and timings, no `data`, a `WARNING` record in `caplog`, `stop` is sent.
- [ ] 5.4.2 Run; expect FAIL.
- [ ] 5.4.3 Minimal code: read the deploy report in a `try`, accept only a JSON object.
- [ ] 5.4.4 Run; expect PASS; all tests; no new failures.
- [ ] 5.4.5 Tick `5.4`; commit `feat: Send the stop event without a deploy report`.

## Task 6.1: Event lifecycle

**Files:** modify `scripts/pipeline/metrics_collector_cli.py`, `scripts/pipeline/orchestrator.py`; test
`test_metrics_collector_cli.py`, `scripts/tests/pipeline/test_metrics_collector_portable.py`
**Scenario:** specs/instance-pipeline-report/spec.md, "A run with a deploy job" and "A run with no deploy job"

- [ ] 6.1.1 Write the failing tests `test_lifecycle_with_sync` (`job-start`/`job-end` for both jobs post
  `start`, `running`, `running`, `stop`, each with the whole report so far, the same `traceid` and
  `parentid`) and `test_lifecycle_without_sync` (`start`, `stop`, no `running`). Update the portable test to
  copy `instance_pipeline_report.py` too and to run the new commands.
- [ ] 6.1.2 Run; expect FAIL: commands `job-start` and `job-end` missing.
- [ ] 6.1.3 Minimal code: `job-start --job env-prepare` snapshots the inputs, resolves the parameters, writes a
  new report with the env-prepare stage in progress, and sends `start`. `job-start --job sync` adds the sync
  stage and sends `running`. `run_single_env_pipeline()` no longer sends an event: in `finally` it writes the
  config from `ctx.params` and the env-prepare stage `data` into the report file. Remove the
  `start`, `running`, and `stop` commands.
- [ ] 6.1.4 Run; expect PASS; all tests; no new failures.
- [ ] 6.1.5 Tick `6.1`; commit `feat: Drive the report events from job-start and job-end`.

## Task 6.2: Multi-environment run and the toggle

**Files:** modify `scripts/pipeline/metrics_collector_cli.py`, `scripts/pipeline/orchestrator.py`; test
`test_metrics_collector_cli.py`; BDD `cucumber_tests/features/instance-pipeline-report.feature`,
`cucumber_tests/step_defs/test_instance_pipeline_report.py`
**Scenario:** specs/instance-pipeline-report/spec.md, "A multi-environment run" and "The collector is not
enabled"

- [ ] 6.2.1 Write the failing tests `test_multi_env_job_start_writes_nothing_and_posts_nothing` and
  `test_disabled_collector_posts_nothing` (every command, no state file). Write the BDD scenarios for both, and
  for "A run with no deploy job" through the orchestrator with the mock collector.
- [ ] 6.2.2 Run; expect FAIL.
- [ ] 6.2.3 Minimal code: `job-start` stops when `resolve_env_names()` returns more than one environment.
  Without a report file the other hooks send nothing. The fan-out child writes nothing.
- [ ] 6.2.4 Run; expect PASS; all tests and the BDD suite; no new failures.
- [ ] 6.2.5 Update `cucumber_tests/step_defs/test_env_prepare_report.py`: the step that compares with the
  Metrics Collector record reads the env-prepare stage `data` of the report file.
- [ ] 6.2.6 Tick `6.2`; commit `feat: Send no report for multi-environment runs`.

## Task 6.3: Client commands for the CI template

**Files:** test `test_metrics_collector_cli.py`
**Scenario:** tasks.md 6.3

- [ ] 6.3.1 Write the tests `test_commands_exit_zero_on_collector_error` (HTTP 500, connection error, an
  unreadable state file, an unwritable state directory), each asserting exit 0 and a `WARNING` record in
  `caplog`, and `test_sync_without_report_file_sends_reduced_report`.
- [ ] 6.3.2 Run; expect FAIL for the reduced report. Minimal code: the sync commands create the reduced report
  when the file is missing. Run; expect PASS; all tests; no new failures.
- [ ] 6.3.3 Describe the CI template change in the pull request description: the four calls and the client
  file list. The template owner applies it in the template repository.
- [ ] 6.3.4 Tick `6.3`; commit `feat: Report the sync stage when the env-prepare report is missing`.

## Task 7.1: Docs

**Files:** modify `docs/features/metrics-collector-events.md`, `docs/glossary.md`

- [ ] 7.1.1 Update the feature doc for v2, `job-start`, and `job-end`. Add the glossary terms the docs use.
- [ ] 7.1.2 Run the lint command; expect exit 0.
- [ ] 7.1.3 Tick `7.1`; commit `docs: Describe the instance-pipeline report v2`.
