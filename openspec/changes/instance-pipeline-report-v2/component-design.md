# Design

## Work map

| Behavior | Spec or task | File or function in this repository | Status | Evidence |
| --- | --- | --- | --- | --- |
| Report groups steps under per-job stages | `instance-pipeline-report`, task 1.1 | `scripts/pipeline/instance_pipeline_report.py` | new-in-repo | the v1 report is built in `MetricsCollectorActivity._event_data()` and `_completion_data()` with a flat `steps` list |
| Pipeline and stage timings | task 1.2 | `instance_pipeline_report.py` | new-in-repo | v1 carries only per-step `time` from `serialize_step_results()` |
| Parameter source, empty value, computed default | task 2.1 | `instance_pipeline_report.py`, `pipeline_parameters.py::build_params()`, `resolve_env_names.py` | new-in-repo | v1 `_event_data()` lists `ctx.params` without `source` |
| Values before normalization | task 2.2 | `metrics_collector_cli.py`, `orchestrator.py::dispatch()` | new-in-repo | `build_params()` normalizes, `from_env()` writes the normalized values back to `os.environ` |
| No parameters plugin | tasks 2.3, 2.4 | `pipeline_parameters.py::build_params()` | tracked | `build_params()` runs the `pipe_parameters` plugin, which also set `CMDB_IMPORT`, `CMDB_IMPORT_APP_DEFS` and `CMDB_IMPORT_REG_DEFS` |
| Status rollup without pipeline `SKIPPED` | task 3.1 | `instance_pipeline_report.py` | tracked | `MetricsCollectorActivity.send_stop()` rolls up and still returns `SKIPPED` |
| Report v2 identity and schema | tasks 4.1, 4.2 | `instance_pipeline_report.py`, `schemas/instance-pipeline-report.schema.json` | tracked | the schema exists at 9d7bb148, the code still emits `EnvGenePipelineReport` v1 |
| Sync stage with the deploy report | task 5.1 | `metrics_collector_cli.py` (`job-end` in sync) | new-in-repo | `Envgene.yml` uploads `deploy-report.json` from the project root, no code reads it |
| Sync stage `SKIPPED` or `NOT_STARTED` | task 5.2 | `metrics_collector_cli.py` (`job-end` in env-prepare) | new-in-repo | the scheduling rule is the internal GitLab template rule: `GITLAB_DEPLOY` with `DEPLOY`, or `BGD` with `BGD_OPERATION` `warmup` |
| Failed sync stage keeps the deploy report | task 5.3 | `metrics_collector_cli.py` | new-in-repo | as task 5.1 |
| Sync stage without the deploy report | task 5.4 | `metrics_collector_cli.py` | new-in-repo | as task 5.1 |
| Event lifecycle | task 6.1 | `metrics_collector_cli.py`, `orchestrator.py::run_single_env_pipeline()` | tracked | the orchestrator sends an extra `running` before the steps, the hooks send `start`, `running`, `stop` |
| No report for a multi-environment run, collector toggle | task 6.2 | `metrics_collector_cli.py`, `MetricsCollectorActivity.enabled` | tracked | `DOBP_METRICS_COLLECTOR_URL` gates every send, multi-environment state is merged in `_completion_data()` |
| Client commands for the CI template | task 6.3 | `metrics_collector_cli.py` | tracked | commands `trace-id`, `start`, `running`, `stop`. The template calls them from outside this repository |
| Portable client in the sync image | task 6.1 | `scripts/tests/pipeline/test_metrics_collector_portable.py` | tracked | the test copies the client files into `.metrics-collector-client/pipeline/` and runs both jobs |
| State survives the working-tree clean | task 6.1 | `git_helper.py::_metrics_collector_clean_excludes()` | tracked | excludes `.metrics-collector-client/` |
| Docs | task 7.1 | `docs/features/metrics-collector-events.md`, `docs/technical-design/metrics-collector-activity.md`, `docs/glossary.md` | tracked | the technical design describes v2 at 9d7bb148 |

The CI template that calls the client lives outside this repository. Task 6.3 covers its change.

## Approaches

**A. One report file, hooks per job (recommended).** The report lives in one state file. Every hook reads it,
updates its own part, writes it back, and sends it. The CI template calls `job-start` and `job-end` in both
jobs, and the client decides which event to send. The event and the file carry the same object, so the
report cannot drift between them. The module split separates the report from the transport.

**B. Pieces per stage, merged on send.** Each job writes its own piece (config, stage), and each hook merges
the pieces before it sends, as v1 does. Less rework of the current code, but the same data has two forms,
and the merge logic runs in every hook.

Dropped shapes:

- A sidecar container (`services:`) for the client: GitLab stops a service without a hook and gives it no
  job status, so the job still has to call it, and state still crosses jobs through artifacts. Architecture
  change, out of this change.
- Separate `metrics-start` and `metrics-stop` jobs with their own image: they do not see other job statuses
  without the GitLab API, and a cancelled pipeline never runs the last job.
- One zipapp file for the client: it bundles dependencies the sync image does not need.
- The orchestrator sends the env-prepare end event: it does not see the outcome of the whole job (es-pusher,
  CMDB import, a failed checkout).
- The template chooses `running` or `stop`: the sync scheduling rule would live in two places.
- The client tells the jobs apart by the job name or by the presence of the report file: the job name is
  defined in the template outside this repository, and the state directory survives the working-tree clean,
  so a retried env-prepare can find the file of its earlier attempt.

## Decision

Approach A, chosen by miyamuraga in chat. The choices that shape it:

- One report file `instance-pipeline-report.json` in the existing state directory
  `.metrics-collector-client/state/<key>/`.
- The CI template calls `job-start --job <name>` in `before_script` and `job-end --job <name>` in
  `after_script`, with `<name>` `env-prepare` or `sync`. The template only names the job. The client picks
  the event: `job-start` sends `start` in env-prepare and `running` in sync. `job-end` sends `running` when
  env-prepare finishes and sync is scheduled, otherwise `stop`.
- The stage status is the outcome of the whole job, from `CI_JOB_STATUS` in `after_script`. When it is
  absent or not terminal, the stage is `UNKNOWN`. The orchestrator status is not a second source.
- When the sync job finds no report file, it sends a reduced report: empty `config`, the env-prepare stage
  `UNKNOWN` without `data`, and the sync stage. The stage status enum of the schema includes `UNKNOWN`.
- The orchestrator no longer sends events. It writes the env-prepare stage `data` and the final `config`
  into the report file.
- New module `scripts/pipeline/instance_pipeline_report.py` for the report. `metrics_collector_activity.py`
  keeps only the CloudEvent transport. `metrics_collector_cli.py` keeps the commands. The duplicated
  parameter and rollup code of v1 goes away.

The design gate row is in `ledger.md`.

## Contracts

| Id | Direction | What | Shape |
| --- | --- | --- | --- |
| C-1 | provides | Event `data` | `EnvGeneInstancePipelineReport` v2, `schemas/instance-pipeline-report.schema.json` |
| C-2 | provides | Client commands | `python -m pipeline.metrics_collector_cli trace-id`, `job-start --job env-prepare\|sync`, `job-end --job env-prepare\|sync`, exit 0 on every Metrics Collector error |
| C-3 | provides | Report state file | `.metrics-collector-client/state/<key>/instance-pipeline-report.json`, the C-1 object. The CI template passes it from env-prepare to sync as an artifact |
| C-4 | consumes | Env-prepare stage content | `EnvPrepareReport` v1, `schemas/env-prepare-report.schema.json`, the same steps as `env-prepare-report.json` |
| C-5 | consumes | Deploy report | `deploy-report.json` in `CI_PROJECT_DIR`, any JSON object, carried as is |
| C-6 | consumes | Pipeline parameters | `build_params()` keys and defaults, `resolve_env_names()`, read in env-prepare only |
| C-7 | consumes | CI variables | `CI_JOB_STATUS`, `CI_JOB_ID`, `CI_JOB_URL`, `CI_JOB_STARTED_AT`, `CI_PIPELINE_ID`, `CI_PIPELINE_URL`, `CI_PIPELINE_CREATED_AT`, `CI_PROJECT_ID`, `CI_PROJECT_URL`, `GITLAB_USER_LOGIN`, `GITLAB_USER_EMAIL` |
| C-8 | provides | Metrics Collector request | `POST {DOBP_METRICS_COLLECTOR_URL}/api/v1/activity`, CloudEvents 1.0 structured mode, unchanged envelope |
| C-9 | consumes | GitLab server time, `pipeline.job_time.get_server_now()`, cached per process by `instance_pipeline_report.server_time()` | `HEAD {CI_SERVER_URL}` read for its `Date` header; 5 s timeout, `CI_SERVER_TLS_CA_FILE` honoured, never raises, falls back to the runner clock with a warning |

## Order and Dependencies

- The parameter fixes on `feat/instance-pipeline-report-v2` (`PIPELINE_TYPE`, `SD_REPO_MERGE_MODE`,
  `CLUSTER_NAME` and `ENVIRONMENT_NAME`) land with this change, before the report code.
- The `EnvPrepareReport` code is in `main` (#1981). Its env-prepare-report-artifact ADR and change are in
  PR #1968.
- The CI template change (task 6.3) ships together with the image that carries this code: the template
  calls `job-start` and `job-end`, which the old image does not have.

## Constraints

- The client files copied to the sync image import only the standard library, `requests`, `cloudevents`,
  and `jsonschema` with its dependencies. `jsonschema` is optional: without it the client logs a warning
  and sends without validation.
  Code that needs the `envgene` packages runs only in env-prepare.
- Metrics reporting never breaks the main flow. Any failure in it - the collector, the state file, the
  deploy report, schema validation, a missing library or schema file - logs a warning, the run continues,
  and every command exits 0.
- The report is validated against `schemas/instance-pipeline-report.schema.json` before every send. A
  report that fails validation is logged as a warning and sent as is.
- `config` values are read from the job environment before `build_params()` normalizes them, in
  `job-start` and at the start of `dispatch()` before `prepare_job()`. `METRICS_COLLECTOR_TRACE_ID` is not a
  parameter. `CRED_ROTATION_PAYLOAD` and `ENV_INVENTORY_CONTENT` never enter the report.
- No plugin changes a parameter after EnvGene reads it: `build_params()` does not run the
  `pipe_parameters` plugin. `CMDB_IMPORT`, `CMDB_IMPORT_APP_DEFS` and `CMDB_IMPORT_REG_DEFS` are read as
  pipeline parameters. The plugin engine and the other
  plugins stay.
- An empty value is not passed. A parameter without a value and without a default is omitted.
- The sync scheduling rule matches the internal GitLab CI template: `PIPELINE_TYPE` is `GITLAB_DEPLOY` and
  the run is `DEPLOY`, or `BGD` with `BGD_OPERATION` `warmup`, compared without case. The GitHub instance
  workflow is not the source of truth for this rule.
- A multi-environment run creates no report file and sends no events.
- An event over 1 MiB is not sent and is logged, as in v1.
- `env-prepare-report.json` keeps its current content. The report reuses the same step list.

## Out of Scope

- The CI template change itself (task 6.3 names it, it is made in its own repository).
- Metrics hooks in the GitHub workflow of this repository: it has none today.
- Shrinking or compressing an event over 1 MiB.
- A separate container or job for the client.
- The official `finished_at` the GitLab UI shows. `finishedAt` is the GitLab server time read while
  `after_script` runs (C-9), so it is a second early at best and excludes the artifact and cache upload. A
  later change can read the env-prepare `finished_at` from the GitLab jobs API in `job-start` of sync.
