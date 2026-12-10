# `metrics_collector_activity`

- [`metrics_collector_activity`](#metrics_collector_activity)
  - [Description](#description)
  - [Input parameters](#input-parameters)
  - [Client commands](#client-commands)
  - [Request body mapping](#request-body-mapping)
    - [Event fields](#event-fields)
    - [`data` fields](#data-fields)
    - [`data.config` item fields](#dataconfig-item-fields)
    - [`data.ciAttributes`](#dataciattributes)
    - [`data.stages` item fields](#datastages-item-fields)
    - [`stage.data`](#stagedata)
  - [Processing flow](#processing-flow)
  - [Result](#result)
  - [Error handling](#error-handling)
  - [Examples](#examples)
    - [Pipeline with one job `env-prepare`](#pipeline-with-one-job-env-prepare)
    - [Pipeline with jobs `env-prepare` and `sync`](#pipeline-with-jobs-env-prepare-and-sync)
  - [Related documentation](#related-documentation)

## Description

The `metrics_collector_activity` integration sends CloudEvents 1.0 HTTP events to Metrics Collector
Service at `POST /api/v1/activity` for an Instance pipeline run.

EnvGene reports pipeline activity for an Instance pipeline run:

1. `type: start` when the run begins.
2. `type: running` while a job is in progress and when that job finishes.
3. `type: stop` when the run finishes.

Each event carries the `EnvGeneInstancePipelineReport` in its `data`. The report is a three-level object -
the pipeline, its per-job stages, and each stage's own report - that grows across the run and is
self-contained in the `stop` event. The report structure is defined by the
[instance-pipeline report schema](/schemas/instance-pipeline-report.schema.json).

## Input parameters

| Parameter                      | Source | Required | Default   | Values / format   | Effect                                     |
| ------------------------------ | ------ | -------- | --------- | ----------------- | ------------------------------------------ |
| `DOBP_METRICS_COLLECTOR_URL`   | CI/CD  | No       | empty     | Base URL          | POST `{url}/api/v1/activity`, or skip      |
| `METRICS_COLLECTOR_TRACE_ID`   | CI/CD  | No       | generated | UUID v4           | Event field `traceid`                      |
| `METRICS_COLLECTOR_PARENT_ID`  | CI/CD  | No       | `""`      | Parent event `id` | Event field `parentid`                     |
| `METRICS_COLLECTOR_SSL_VERIFY` | CI/CD  | No       | `true`    | `true` or `false` | `false` skips TLS certificate verification |

## Client commands

The CI template of the Instance pipeline calls the Metrics Collector client in each job. The template only
names the job. The client reads the report file, updates the stage of that job, picks the event, and sends
it.

| Command                                                  | Where                       | Event                                               |
| -------------------------------------------------------- | --------------------------- | --------------------------------------------------- |
| `python -m pipeline.metrics_collector_cli trace-id`      | first job, exported         | none, prints the trace ID                           |
| `metrics_collector_cli job-start --job env-prepare`      | `env-prepare` before_script | `start`                                             |
| `metrics_collector_cli job-end --job env-prepare`        | `env-prepare` after_script  | `running` when `sync` is scheduled, else `stop`     |
| `metrics_collector_cli job-start --job sync`             | `sync` before_script        | `running`                                           |
| `metrics_collector_cli job-end --job sync`               | `sync` after_script         | `stop`                                              |

Every command exits 0, whatever happens to the report or the collector.

The report lives in `.metrics-collector-client/state/<key>/instance-pipeline-report.json` of the project
directory, one file for the jobs of one pipeline. The `env-prepare` job passes it to `sync` as a job
artifact. The orchestrator sends no event: it writes the final `config` and the env-prepare stage `data`
into this file, and `job-end` sends them.

The `sync` image does not carry EnvGene. The template copies the client into `.metrics-collector-client/`:
`pipeline/__init__.py`, `pipeline/metrics_collector_activity.py`, `pipeline/metrics_collector_cli.py`,
`pipeline/instance_pipeline_report.py`, `pipeline/parameter_names.py`,
`schemas/instance-pipeline-report.schema.json`, and `schemas/env-prepare-report.schema.json`. The client
needs `requests` and `cloudevents`, and validates with `jsonschema` when it is installed.

## Request body mapping

### Event fields

The envelope is validated by the collector. EnvGene only populates it. This table is the producer-side
mapping.

| Field              | Required | Source                                                  | Example                                                   |
| ------------------ | -------- | ------------------------------------------------------- | --------------------------------------------------------- |
| `specversion`      | Yes      | `"1.0"`                                                 | `"1.0"`                                                   |
| `id`               | Yes      | EnvGene (UUID v4)                                       | `"123e4567-e89b-12d3-a456-426614174000"`                  |
| `source`           | Yes      | `CI_PROJECT_URL`                                        | `"https://gitlab.example.com/platform/env-instance-repo"` |
| `type`             | Yes      | `"start"`, `"running"`, or `"stop"`                     | `"start"`                                                 |
| `subject`          | Yes      | `CI_JOB_ID` of the job that sends the event             | `"5550001"`                                               |
| `kind`             | Yes      | `"pipeline"`                                            | `"pipeline"`                                              |
| `kindversion`      | Yes      | `"1.0"`                                                 | `"1.0"`                                                   |
| `traceid`          | Yes      | `METRICS_COLLECTOR_TRACE_ID`, or generated              | `"4bf92f3577b34da6a3ce929d0e0e4736"`                      |
| `parentid`         | No       | `METRICS_COLLECTOR_PARENT_ID` when set. Omit when empty | `"d72800f6-29c7-42b5-a9ab-519f026bcad5"`                  |
| `technicalname`    | Yes      | `<DD name>:<CI_JOB_NAME>`                               | `"envgene-instance-pipeline:env-prepare"`                 |
| `technicalversion` | Yes      | `ENVGENE_VERSION`                                       | `"v3.9.1-cloud_dd-20261007.065010-1-RELEASE"`             |
| `displayname`      | No       | Constant `EnvGene Instance Pipeline`                    | `"EnvGene Instance Pipeline"`                             |
| `datacontenttype`  | Yes      | `"application/json"`                                    | `"application/json"`                                      |
| `jobid`            | Yes      | `CI_JOB_ID`                                             | `"5550001"`                                               |
| `pipelineid`       | Yes      | `CI_PIPELINE_ID`                                        | `"987654"`                                                |
| `projectid`        | Yes      | `CI_PROJECT_ID`                                         | `"12345"`                                                 |
| `status`           | No       | Mirrors the pipeline `data.status`                      | `"SUCCESS"`                                               |
| `time`             | Yes      | Current UTC time                                        | `"2026-06-12T14:00:00Z"`                                  |
| `data`             | Yes      | See [`data` fields](#data-fields)                       | *(object)*                                                |

The envelope `status` mirrors the pipeline `data.status`. Pipeline status values: `IN_PROGRESS`,
`SUCCESS`, `FAILED`, `CANCELLED`, `UNKNOWN`.

### `data` fields

`data` carries an `EnvGeneInstancePipelineReport`. Each event carries the report as it is known at the
time of the event. The pipeline level holds the run frame, the pipeline parameters, and the list of
stages.

| Field          | Required | `start`       | `running` (in progress) | `running` (finished) | `stop`        | Source                                       |
| -------------- | -------- | ------------- | ----------------------- | -------------------- | ------------- | -------------------------------------------- |
| `kind`         | Yes      | Yes           | Yes                     | Yes                  | Yes           | Constant `EnvGeneInstancePipelineReport`     |
| `apiVersion`   | Yes      | Yes           | Yes                     | Yes                  | Yes           | Constant `v2`                                |
| `url`          | Yes      | Yes           | Yes                     | Yes                  | Yes           | `CI_PIPELINE_URL`                            |
| `status`       | Yes      | Yes           | Yes                     | Yes                  | Yes           | Rollup of stage statuses                     |
| `startedAt`    | Yes      | Yes           | Yes                     | Yes                  | Yes           | `CI_PIPELINE_CREATED_AT`, RFC 3339 UTC       |
| `finishedAt`   | No       | No            | No                      | No                   | Yes           | GitLab server time, RFC 3339 UTC             |
| `time`         | No       | No            | No                      | No                   | Yes           | Pipeline duration in `H:MM:SS`               |
| `user`         | Yes      | Yes           | Yes                     | Yes                  | Yes           | `GITLAB_USER_LOGIN`                          |
| `email`        | Yes      | Yes           | Yes                     | Yes                  | Yes           | `GITLAB_USER_EMAIL`                          |
| `config`       | Yes      | Yes           | Yes                     | Yes                  | Yes           | See [`data.config`](#dataconfig-item-fields) |
| `ciAttributes` | No       | When declared | When declared           | When declared        | When declared | See [`data.ciAttributes`](#dataciattributes) |
| `stages`       | Yes      | Yes           | Yes                     | Yes                  | Yes           | See [`data.stages`](#datastages-item-fields) |

`status` is the rollup of the stage statuses. It is `IN_PROGRESS` while the run is ongoing. Otherwise it
is `FAILED` when any stage failed, else `CANCELLED` when any stage was cancelled, else `UNKNOWN` when any
stage is unknown, else `SUCCESS`. Skipped and not-started stages do not affect the rollup. The pipeline
never reports `SKIPPED`.

`startedAt` is when the pipeline was created, not when its first job started, so the pipeline `time`
includes the wait in the queue.

`url`, `user`, and `email` are always present. When the CI variable is not set, the value is an empty
string.

`finishedAt` is the `Date` header of the GitLab server. GitLab publishes no finish time while a job is still
running, so EnvGene asks the GitLab server for the time instead of reading its own clock. The start comes from
the same server, and a finish read from the runner clock would shift every duration by the difference between
the two machines.

`time` is negative, with a leading `-`, when `finishedAt` is earlier than `startedAt`, which means that the two
clocks that stamped the ends disagree. EnvGene reports the negative value rather than `0:00:00`, because a
clamped zero reads as a fast run.

### `data.config` item fields

| Field    | Required | Source                                          |
| -------- | -------- | ----------------------------------------------- |
| `name`   | Yes      | Pipeline parameter name                         |
| `value`  | Yes      | Pipeline parameter value, as a string           |
| `source` | Yes      | Where the value came from. See the fields below |

`source` names where the parameter value came from:

| Field  | Required | Source                                                                          |
| ------ | -------- | ------------------------------------------------------------------------------- |
| `kind` | Yes      | `INPUT_VAR` when the value arrived as a pipeline input, `DEFAULT_VAR` otherwise |
| `name` | No       | Reserved. EnvGene does not set it                                               |

`config` lists every non-empty pipeline parameter except `CRED_ROTATION_PAYLOAD`,
`ENV_INVENTORY_CONTENT`, and `METRICS_COLLECTOR_TRACE_ID`. The trace ID is the event `traceid`, not a
pipeline parameter. An empty value counts as not passed: the parameter is reported with its default as
`DEFAULT_VAR`, or omitted when it has no default.

`value` is the value before EnvGene normalizes it. An `INPUT_VAR` value is the string the user passed, for
example `True` for `ENV_BUILDER`, not `true`. A `DEFAULT_VAR` value is the default the pipeline filled. A
default that EnvGene computes from other parameters is also `DEFAULT_VAR`: `ENV_NAMES` built from
`CLUSTER_NAME` and `ENVIRONMENT_NAME`, and `SD_REPO_MERGE_MODE` derived from `SD_DELTA`. The parameters
the default came from are reported as their own entries.

When the user does not pass `DEPLOYMENT_SESSION_ID`, the pipeline generates it after the `start` event. The
`start` event omits it, and the events from `running` on carry it as `DEFAULT_VAR`.

### `data.ciAttributes`

`ciAttributes` holds the CI facts the pipeline template declares. The template author names a CI variable per
fact, and EnvGene reports each non-empty declaration as one key and value pair:

```yaml
variables:
  METRICS_ATTR_CI_RUNNER: "$CI_RUNNER"
  METRICS_ATTR_CI_RUNNER_DESCRIPTION: "$CI_RUNNER_DESCRIPTION"
  METRICS_ATTR_CI_DEFAULT_BRANCH: "$CI_DEFAULT_BRANCH"
```

```json
{
  "ciAttributes": {
    "CI_RUNNER": "shared-runners-2",
    "CI_RUNNER_DESCRIPTION": "docker-linux",
    "CI_DEFAULT_BRANCH": "master"
  }
}
```

| Rule | Behavior |
| ---- | -------- |
| Key | The declared name with the `METRICS_ATTR_` prefix stripped, up to 64 characters of letters, digits, and underscores |
| Value | The string the runner delivered, unchanged |
| Empty declaration | Omitted. A CI variable this GitLab version does not set arrives empty |
| Invalid key | Dropped with a warning naming the variable. The other keys stay |
| No declaration | The report carries no `ciAttributes` key at all |
| Capture point | The `env-prepare` job's `before_script`. Every event of the run carries the same keys |

The capture point is why a declaration must sit in the pipeline or job `variables:`. The client reads the
declarations in `before_script`, before the job script runs, so a variable a script exports is not in the
report. The `sync` job reports the keys env-prepare captured, because it reads them from the shared report file.

EnvGene forwards what the author declared, as declared. It adds no mask and keeps no blocklist, so a
declaration that names a secret variable sends that secret to the collector. Declare CI facts, not credentials.

EnvGene reads the declarations in sorted order, so the same declarations read the same way in every run.

### `data.stages` item fields

`stages` holds one entry per pipeline job, in run order. Each stage carries its frame and its own report.

| Field        | Required | Source                                                                             |
| ------------ | -------- | ---------------------------------------------------------------------------------- |
| `name`       | Yes      | Stage name - the job this stage reports, `env-prepare` or `sync`                   |
| `id`         | No       | `CI_JOB_ID` of the stage's job                                                     |
| `url`        | No       | `CI_JOB_URL` of the stage's job                                                    |
| `status`     | Yes      | `CI_JOB_STATUS`, mapped to the stage status enum                                   |
| `startedAt`  | No       | `CI_JOB_STARTED_AT`, RFC 3339 UTC                                                  |
| `finishedAt` | No       | GitLab server time, RFC 3339 UTC                                                   |
| `time`       | No       | Stage duration in `H:MM:SS`                                                        |
| `data`       | No       | The stage's own report. See [`stage.data`](#stagedata). Absent before the job runs |

Stage `status` values: `NOT_STARTED`, `IN_PROGRESS`, `SUCCESS`, `FAILED`, `CANCELLED`, `SKIPPED`,
`UNKNOWN`. A stage is `NOT_STARTED` before its job runs, `IN_PROGRESS` while it runs, `SKIPPED` when its job
is not scheduled, otherwise its terminal outcome. The terminal outcome comes from `CI_JOB_STATUS` in
`after_script`. When `CI_JOB_STATUS` is absent or not terminal, the stage is `UNKNOWN`.

The `sync` job is scheduled by the internal GitLab CI template when `PIPELINE_TYPE` is `GITLAB_DEPLOY` and the
run is `DEPLOY`, or `BGD` with `BGD_OPERATION` `warmup`. EnvGene evaluates the same condition in env-prepare to
decide whether the run ends there. When the run does not schedule `sync`, the sync stage is `SKIPPED`. When the
run schedules `sync` and env-prepare fails, so `sync` never starts, the sync stage is `NOT_STARTED`.

### `stage.data`

The env-prepare stage's `data` is an `EnvPrepareReport`, defined by the
[env-prepare report schema](/schemas/env-prepare-report.schema.json). Its `steps` list carries the
per-step results that the old flat `data.steps` used to carry at the top of `data`. In v2 those steps
live inside the env-prepare stage's `data`, not at the top of the report.

The sync stage's `data` is the deployer's deploy report. EnvGene reads that report and nests it under the
sync stage, carried through as the deployer owns it. EnvGene does not redefine its shape. When the `sync`
job does not run, the sync stage is present with a `SKIPPED` or `NOT_STARTED` status and no `data`. When the
`sync` job runs but the deploy report is missing or unreadable, the sync stage keeps its status and timings
and has no `data`, and EnvGene logs a warning.

The env-prepare `EnvPrepareReport` `steps` item fields:

| Field    | Required | Source                                                                            |
| -------- | -------- | --------------------------------------------------------------------------------- |
| `name`   | Yes      | Step name                                                                         |
| `status` | Yes      | `SUCCESS`, `FAILED`, or `SKIPPED`                                                 |
| `time`   | No       | Step duration in `H:MM:SS`, rounded to seconds. Omitted when the step was skipped |

## Processing flow

1. **Decide whether to run**

   1. The Instance pipeline reads CI/CD variable `DOBP_METRICS_COLLECTOR_URL`.

   2. The Instance pipeline skips Metrics Collector activity when `DOBP_METRICS_COLLECTOR_URL` is empty or
      absent.

   3. The Instance pipeline skips the report for a multi-environment run, when `ENV_NAMES` lists more than
      one environment. It produces no report and sends no events for a fan-out run.

2. **Resolve correlation identifiers**

   1. EnvGene generates event field `id` as a new UUID v4 before each POST.

   2. EnvGene sets `traceid` from environment variable `METRICS_COLLECTOR_TRACE_ID` when the parent
      pipeline passes it. Otherwise EnvGene generates a new UUID v4 for the run.

   3. EnvGene sets `parentid` from environment variable `METRICS_COLLECTOR_PARENT_ID` when the parent
      pipeline passes a non-empty value. Otherwise EnvGene omits `parentid`.

3. **Build the report**

   1. EnvGene sets `data.kind` to `EnvGeneInstancePipelineReport` and `data.apiVersion` to `v2`.

   2. EnvGene sets `data.url` from `CI_PIPELINE_URL` and `data.startedAt` to the run start time.

   3. EnvGene sets `data.user` from `GITLAB_USER_LOGIN` and `data.email` from `GITLAB_USER_EMAIL`.

   4. EnvGene sets `data.config` from non-empty pipeline parameters. Each entry carries its `source`:
      `INPUT_VAR` when the value arrived as a pipeline input, `DEFAULT_VAR` when it was filled from a
      default. EnvGene omits `CRED_ROTATION_PAYLOAD`, `ENV_INVENTORY_CONTENT`, and
      `METRICS_COLLECTOR_TRACE_ID`. Every event of the run, including `start`, carries the full `config`.
       EnvGene reads the values from the job environment before it normalizes them. See
       [`data.config` item fields](#dataconfig-item-fields).

   5. EnvGene sets `data.ciAttributes` from the non-empty `METRICS_ATTR_<name>` variables of the job
       environment, with the prefix stripped, and omits the key when the template declares none. See
       [`data.ciAttributes`](#dataciattributes).

   6. EnvGene sets `data.stages` to the stages known so far. Each stage carries its frame - `name`, `id`
       from `CI_JOB_ID`, `url` from `CI_JOB_URL`, `status` from `CI_JOB_STATUS`, `startedAt` from
       `CI_JOB_STARTED_AT`, `finishedAt`, and `time` - and its own report in `data`. The report grows as
       the run adds and completes stages.

   7. EnvGene sets `data.status` to the rollup of the stage statuses. It is `IN_PROGRESS` while the run is
       ongoing. The envelope `status` mirrors `data.status`.

   8. EnvGene sets the remaining event fields from [Event fields](#event-fields).

4. **Send `start` event**

   1. EnvGene sends `type: start` with `status: IN_PROGRESS` when the run begins, in the `env-prepare`
      job's `before_script`.

   2. EnvGene adds the env-prepare stage with `status: IN_PROGRESS` and no `data` yet.

   3. EnvGene sets event field `time` to the current UTC timestamp.

   4. EnvGene POSTs the event to `/api/v1/activity`.

5. **Send `running` event as `env-prepare` finishes**

   1. `job-end --job env-prepare` sends `type: running` in the `env-prepare` job's `after_script` when the
      `sync` job is scheduled and env-prepare did not fail or get cancelled. Otherwise it sends `stop`, see
      step 7.

   2. EnvGene sets the env-prepare stage `status` from the job outcome, for example `SUCCESS` or `FAILED`.
      EnvGene sets the stage `finishedAt` and `time`.

   3. EnvGene sets the env-prepare stage `data` to the `EnvPrepareReport`. The Instance pipeline records
      one result per registered step in fixed run order: `get_passport`, `credential_rotation`,
      `change_bg_state`, `warmup`, `env_inventory_generation`, `set_template_version`, `appregdef_render`,
      `regdefv2_adapter`, `deploy_postfix_namespace_map`, `process_sd`, `migrate_sd_to_deploy_plan`,
      `process_deployment_plan`, `env_build`, `generate_effective_set`, `git_commit`, `CMDB_import`,
      `argo_dpg_extension`. It then records `copy_env_artifact`. For each step, the Instance pipeline
      records `name`, `status` (`SUCCESS`, `FAILED`, or `SKIPPED`), and `time` when the step ran.

   4. EnvGene recomputes `data.status` from the stage rollup and mirrors it to the envelope `status`.

   5. EnvGene sets event field `time` to the current UTC timestamp and reuses the same `traceid` and
      `parentid` as the matching `start` event.

   6. EnvGene POSTs the event to `/api/v1/activity`.

6. **Send `running` heartbeat as `sync` begins**

   1. When the pipeline schedules the `sync` job after `env-prepare`, the `sync` job sends `type: running`
      with the pipeline `status: IN_PROGRESS` as it begins, from `job-start --job sync` in its
      `before_script`.

   2. EnvGene adds the sync stage with `status: IN_PROGRESS` and no `data` yet. The env-prepare stage
      stays in the report with its completed frame and `data`.

   3. EnvGene sets event field `time` to the current UTC timestamp and reuses the same `traceid` and
      `parentid` as the matching `start` event.

   4. EnvGene POSTs the event to `/api/v1/activity`.

7. **Send `stop` event**

   1. EnvGene sends `type: stop` from `job-end` in the last job's `after_script` when the run finishes.
      With a `sync` job, the last job is `sync`. With no `sync` job, the last job is `env-prepare` and the
      run goes `start` then `stop`, with no `running` event.

   2. EnvGene fills the stage `data` for the finished job. For the `sync` job, EnvGene reads the deploy
      report and nests it under the sync stage `data`. When the `sync` job is not scheduled, the sync
      stage is `SKIPPED`. When env-prepare fails and the scheduled `sync` job never starts, the sync stage
      is `NOT_STARTED`. Neither has `data`.

   3. EnvGene sets `data.finishedAt` and `data.time` to the run finish time and duration. EnvGene sets
      `data.status` to the terminal rollup of the stage statuses: `FAILED` when any stage failed, else
      `CANCELLED` when any was cancelled, else `UNKNOWN` when any is unknown, else `SUCCESS`. Skipped and
      not-started stages do not affect the rollup. The envelope `status` mirrors `data.status`. After a
      successful `stop`, another `stop` for the same `CI_JOB_ID` is not sent.

   4. EnvGene sets event field `time` to the current UTC timestamp and reuses the same `traceid` and
      `parentid` as the matching `start` event.

   5. EnvGene POSTs the event to `/api/v1/activity`.

## Result

1. Metrics Collector Service receives one `start` event when the run begins and
   `DOBP_METRICS_COLLECTOR_URL` is set. The `start` event carries the env-prepare stage in progress.

2. Metrics Collector Service receives a `running` event as `env-prepare` finishes, with the env-prepare
   stage filled - its `EnvPrepareReport` and job outcome - and a `running` heartbeat as `sync` begins,
   when the `sync` job is scheduled.

3. Metrics Collector Service receives one `stop` event from the last job when the run finishes. The `stop`
   event carries the whole report, with every stage frame, the env-prepare stage's `EnvPrepareReport`, and
   the sync stage's deploy report when the `sync` job ran.

## Error handling

**1a.** The Instance pipeline skips Metrics Collector activity when CI/CD variable
`DOBP_METRICS_COLLECTOR_URL` is empty or absent. The Instance pipeline run continues.

**7a.** EnvGene logs the failure and continues the Instance pipeline run when Metrics Collector
Service returns an error or is unavailable. EnvGene does not retry the POST.

**7b.** EnvGene logs the failure and continues the Instance pipeline run when the serialized event
body exceeds 1 MiB.

**Reporting never fails a job.** A failure in the reporting - the collector, the report file, the deploy
report, schema validation - is logged as a warning, and the job goes on. Every client command exits 0.

**Schema validation.** Before each POST, EnvGene validates the report against the
[instance-pipeline report schema](/schemas/instance-pipeline-report.schema.json). A report that does not
match is logged as a warning and sent as is. Without `jsonschema` or the schema files, EnvGene logs a warning
and sends the report without validation.

**Runner failure.** When a job is cancelled or its runner dies before its `after_script` runs, EnvGene
sends no `stop` event, so the run's last recorded state at the collector stays `IN_PROGRESS`.

**Missing env-prepare report in sync.** When the `sync` job finds no report from env-prepare, EnvGene still
sends the `sync` events with a reduced report: an empty `config`, the env-prepare stage with status
`UNKNOWN` and no `data`, and the sync stage. The pipeline status is `FAILED` or `CANCELLED` when the sync stage
is, otherwise `UNKNOWN`.

**Finish time of a running job.** GitLab exposes no finish time inside a job: while `after_script` runs, the
job is not finished and the server has no `finished_at`. EnvGene therefore reads the `Date` header of a
`HEAD` request to `CI_SERVER_URL` and writes it as `finishedAt`, so the start and the finish of a stage are
read from the same kind of clock. A stage and the pipeline level of one job share that time. The value still
comes slightly before the `finished_at` GitLab shows, because the artifact and cache upload after
`after_script` is not counted, and it is exact only to the second, the resolution of the header. When a proxy
answers in front of GitLab, the time is the proxy's. When GitLab is unreachable from the job, EnvGene uses the
runner clock and logs a warning. A later change can make the env-prepare stage exact: when `sync` starts,
env-prepare has finished, and `job-start` in `sync` can read its `finished_at` and `duration` from the GitLab
jobs API. The `sync` stage and a run without `sync` stay approximate, because no job runs after the last one.

## Examples

JSON examples shorten the env-prepare stage's `steps` and `data.config`. A real event lists every
registered step, then `copy_env_artifact`. Every event puts every non-empty pipeline parameter into
`config` except `CRED_ROTATION_PAYLOAD`, `ENV_INVENTORY_CONTENT`, and `METRICS_COLLECTOR_TRACE_ID`.
The examples below keep only `OPERATION_TYPE` and `GENERATE_EFFECTIVE_SET`.

### Pipeline with one job `env-prepare`

Sequence:

1. `type: start` (env-prepare in progress)
2. `type: stop` (env-prepare finished, sync stage `SKIPPED`)

`start` event:

```json
{
  "specversion": "1.0",
  "id": "123e4567-e89b-12d3-a456-426614174000",
  "source": "https://gitlab.example.com/platform/env-instance-repo",
  "type": "start",
  "kind": "pipeline",
  "kindversion": "1.0",
  "jobid": "5550001",
  "subject": "5550001",
  "pipelineid": "987654",
  "projectid": "12345",
  "status": "IN_PROGRESS",
  "traceid": "4bf92f3577b34da6a3ce929d0e0e4736",
  "technicalname": "envgene-instance-pipeline:env-prepare",
  "technicalversion": "v3.9.1-cloud_dd-20261007.065010-1-RELEASE",
  "displayname": "EnvGene Instance Pipeline",
  "datacontenttype": "application/json",
  "time": "2026-06-12T14:00:00Z",
  "data": {
    "kind": "EnvGeneInstancePipelineReport",
    "apiVersion": "v2",
    "url": "https://gitlab.example.com/platform/env-instance-repo/-/pipelines/987654",
    "status": "IN_PROGRESS",
    "startedAt": "2026-06-12T14:00:00Z",
    "user": "john.doe",
    "email": "john.doe@example.com",
    "config": [
      {
        "name": "OPERATION_TYPE",
        "value": "DEPLOY",
        "source": {
          "kind": "INPUT_VAR"
        }
      },
      {
        "name": "GENERATE_EFFECTIVE_SET",
        "value": "False",
        "source": {
          "kind": "DEFAULT_VAR"
        }
      }
    ],
    "stages": [
      {
        "name": "env-prepare",
        "id": "5550001",
        "url": "https://gitlab.example.com/platform/env-instance-repo/-/jobs/5550001",
        "status": "IN_PROGRESS",
        "startedAt": "2026-06-12T14:00:00Z"
      }
    ]
  }
}
```

`stop` event:

```json
{
  "specversion": "1.0",
  "id": "223e4567-e89b-12d3-a456-426614174001",
  "source": "https://gitlab.example.com/platform/env-instance-repo",
  "type": "stop",
  "kind": "pipeline",
  "kindversion": "1.0",
  "jobid": "5550001",
  "subject": "5550001",
  "pipelineid": "987654",
  "projectid": "12345",
  "status": "SUCCESS",
  "traceid": "4bf92f3577b34da6a3ce929d0e0e4736",
  "technicalname": "envgene-instance-pipeline:env-prepare",
  "technicalversion": "v3.9.1-cloud_dd-20261007.065010-1-RELEASE",
  "displayname": "EnvGene Instance Pipeline",
  "datacontenttype": "application/json",
  "time": "2026-06-12T14:30:00Z",
  "data": {
    "kind": "EnvGeneInstancePipelineReport",
    "apiVersion": "v2",
    "url": "https://gitlab.example.com/platform/env-instance-repo/-/pipelines/987654",
    "status": "SUCCESS",
    "startedAt": "2026-06-12T14:00:00Z",
    "finishedAt": "2026-06-12T14:30:00Z",
    "time": "0:30:00",
    "user": "john.doe",
    "email": "john.doe@example.com",
    "config": [
      {
        "name": "OPERATION_TYPE",
        "value": "DEPLOY",
        "source": {
          "kind": "INPUT_VAR"
        }
      },
      {
        "name": "GENERATE_EFFECTIVE_SET",
        "value": "False",
        "source": {
          "kind": "DEFAULT_VAR"
        }
      }
    ],
    "stages": [
      {
        "name": "env-prepare",
        "id": "5550001",
        "url": "https://gitlab.example.com/platform/env-instance-repo/-/jobs/5550001",
        "status": "SUCCESS",
        "startedAt": "2026-06-12T14:00:00Z",
        "finishedAt": "2026-06-12T14:25:00Z",
        "time": "0:25:00",
        "data": {
          "kind": "EnvPrepareReport",
          "apiVersion": "v1",
          "steps": [
            {
              "name": "get_passport",
              "status": "SKIPPED"
            },
            {
              "name": "env_build",
              "status": "SUCCESS",
              "time": "0:02:00"
            },
            {
              "name": "git_commit",
              "status": "SUCCESS",
              "time": "0:00:15"
            }
          ]
        }
      },
      {
        "name": "sync",
        "status": "SKIPPED"
      }
    ]
  }
}
```

### Pipeline with jobs `env-prepare` and `sync`

Sequence:

1. `type: start` (env-prepare in progress)
2. `type: running` (env-prepare finished, with its `EnvPrepareReport` and job outcome)
3. `type: running` (sync in progress heartbeat)
4. `type: stop` (sync finished, with the deploy report)

`start` event:

```json
{
  "specversion": "1.0",
  "id": "123e4567-e89b-12d3-a456-426614174000",
  "source": "https://gitlab.example.com/platform/env-instance-repo",
  "type": "start",
  "kind": "pipeline",
  "kindversion": "1.0",
  "jobid": "5550001",
  "subject": "5550001",
  "pipelineid": "987654",
  "projectid": "12345",
  "status": "IN_PROGRESS",
  "traceid": "4bf92f3577b34da6a3ce929d0e0e4736",
  "technicalname": "envgene-instance-pipeline:env-prepare",
  "technicalversion": "v3.9.1-cloud_dd-20261007.065010-1-RELEASE",
  "displayname": "EnvGene Instance Pipeline",
  "datacontenttype": "application/json",
  "time": "2026-06-12T14:00:00Z",
  "data": {
    "kind": "EnvGeneInstancePipelineReport",
    "apiVersion": "v2",
    "url": "https://gitlab.example.com/platform/env-instance-repo/-/pipelines/987654",
    "status": "IN_PROGRESS",
    "startedAt": "2026-06-12T14:00:00Z",
    "user": "john.doe",
    "email": "john.doe@example.com",
    "config": [
      {
        "name": "OPERATION_TYPE",
        "value": "DEPLOY",
        "source": {
          "kind": "INPUT_VAR"
        }
      },
      {
        "name": "GENERATE_EFFECTIVE_SET",
        "value": "False",
        "source": {
          "kind": "DEFAULT_VAR"
        }
      }
    ],
    "stages": [
      {
        "name": "env-prepare",
        "id": "5550001",
        "url": "https://gitlab.example.com/platform/env-instance-repo/-/jobs/5550001",
        "status": "IN_PROGRESS",
        "startedAt": "2026-06-12T14:00:00Z"
      }
    ]
  }
}
```

`running` event as `env-prepare` finishes:

```json
{
  "specversion": "1.0",
  "id": "123e4567-e89b-12d3-a456-426614174011",
  "source": "https://gitlab.example.com/platform/env-instance-repo",
  "type": "running",
  "kind": "pipeline",
  "kindversion": "1.0",
  "jobid": "5550001",
  "subject": "5550001",
  "pipelineid": "987654",
  "projectid": "12345",
  "status": "IN_PROGRESS",
  "traceid": "4bf92f3577b34da6a3ce929d0e0e4736",
  "technicalname": "envgene-instance-pipeline:env-prepare",
  "technicalversion": "v3.9.1-cloud_dd-20261007.065010-1-RELEASE",
  "displayname": "EnvGene Instance Pipeline",
  "datacontenttype": "application/json",
  "time": "2026-06-12T14:25:00Z",
  "data": {
    "kind": "EnvGeneInstancePipelineReport",
    "apiVersion": "v2",
    "url": "https://gitlab.example.com/platform/env-instance-repo/-/pipelines/987654",
    "status": "IN_PROGRESS",
    "startedAt": "2026-06-12T14:00:00Z",
    "user": "john.doe",
    "email": "john.doe@example.com",
    "config": [
      {
        "name": "OPERATION_TYPE",
        "value": "DEPLOY",
        "source": {
          "kind": "INPUT_VAR"
        }
      },
      {
        "name": "GENERATE_EFFECTIVE_SET",
        "value": "False",
        "source": {
          "kind": "DEFAULT_VAR"
        }
      }
    ],
    "stages": [
      {
        "name": "env-prepare",
        "id": "5550001",
        "url": "https://gitlab.example.com/platform/env-instance-repo/-/jobs/5550001",
        "status": "SUCCESS",
        "startedAt": "2026-06-12T14:00:00Z",
        "finishedAt": "2026-06-12T14:25:00Z",
        "time": "0:25:00",
        "data": {
          "kind": "EnvPrepareReport",
          "apiVersion": "v1",
          "steps": [
            {
              "name": "get_passport",
              "status": "SKIPPED"
            },
            {
              "name": "env_build",
              "status": "SUCCESS",
              "time": "0:02:00"
            },
            {
              "name": "git_commit",
              "status": "SUCCESS",
              "time": "0:00:15"
            }
          ]
        }
      }
    ]
  }
}
```

`running` heartbeat as `sync` begins:

```json
{
  "specversion": "1.0",
  "id": "123e4567-e89b-12d3-a456-426614174012",
  "source": "https://gitlab.example.com/platform/env-instance-repo",
  "type": "running",
  "kind": "pipeline",
  "kindversion": "1.0",
  "jobid": "5550002",
  "subject": "5550002",
  "pipelineid": "987654",
  "projectid": "12345",
  "status": "IN_PROGRESS",
  "traceid": "4bf92f3577b34da6a3ce929d0e0e4736",
  "technicalname": "envgene-instance-pipeline:sync",
  "technicalversion": "v3.9.1-cloud_dd-20261007.065010-1-RELEASE",
  "displayname": "EnvGene Instance Pipeline",
  "datacontenttype": "application/json",
  "time": "2026-06-12T14:30:00Z",
  "data": {
    "kind": "EnvGeneInstancePipelineReport",
    "apiVersion": "v2",
    "url": "https://gitlab.example.com/platform/env-instance-repo/-/pipelines/987654",
    "status": "IN_PROGRESS",
    "startedAt": "2026-06-12T14:00:00Z",
    "user": "john.doe",
    "email": "john.doe@example.com",
    "config": [
      {
        "name": "OPERATION_TYPE",
        "value": "DEPLOY",
        "source": {
          "kind": "INPUT_VAR"
        }
      },
      {
        "name": "GENERATE_EFFECTIVE_SET",
        "value": "False",
        "source": {
          "kind": "DEFAULT_VAR"
        }
      }
    ],
    "stages": [
      {
        "name": "env-prepare",
        "id": "5550001",
        "url": "https://gitlab.example.com/platform/env-instance-repo/-/jobs/5550001",
        "status": "SUCCESS",
        "startedAt": "2026-06-12T14:00:00Z",
        "finishedAt": "2026-06-12T14:25:00Z",
        "time": "0:25:00",
        "data": {
          "kind": "EnvPrepareReport",
          "apiVersion": "v1",
          "steps": [
            {
              "name": "get_passport",
              "status": "SKIPPED"
            },
            {
              "name": "env_build",
              "status": "SUCCESS",
              "time": "0:02:00"
            },
            {
              "name": "git_commit",
              "status": "SUCCESS",
              "time": "0:00:15"
            }
          ]
        }
      },
      {
        "name": "sync",
        "id": "5550002",
        "url": "https://gitlab.example.com/platform/env-instance-repo/-/jobs/5550002",
        "status": "IN_PROGRESS",
        "startedAt": "2026-06-12T14:30:00Z"
      }
    ]
  }
}
```

`stop` event:

```json
{
  "specversion": "1.0",
  "id": "223e4567-e89b-12d3-a456-426614174001",
  "source": "https://gitlab.example.com/platform/env-instance-repo",
  "type": "stop",
  "kind": "pipeline",
  "kindversion": "1.0",
  "jobid": "5550002",
  "subject": "5550002",
  "pipelineid": "987654",
  "projectid": "12345",
  "status": "SUCCESS",
  "traceid": "4bf92f3577b34da6a3ce929d0e0e4736",
  "technicalname": "envgene-instance-pipeline:sync",
  "technicalversion": "v3.9.1-cloud_dd-20261007.065010-1-RELEASE",
  "displayname": "EnvGene Instance Pipeline",
  "datacontenttype": "application/json",
  "time": "2026-06-12T14:35:00Z",
  "data": {
    "kind": "EnvGeneInstancePipelineReport",
    "apiVersion": "v2",
    "url": "https://gitlab.example.com/platform/env-instance-repo/-/pipelines/987654",
    "status": "SUCCESS",
    "startedAt": "2026-06-12T14:00:00Z",
    "finishedAt": "2026-06-12T14:35:00Z",
    "time": "0:35:00",
    "user": "john.doe",
    "email": "john.doe@example.com",
    "config": [
      {
        "name": "OPERATION_TYPE",
        "value": "DEPLOY",
        "source": {
          "kind": "INPUT_VAR"
        }
      },
      {
        "name": "GENERATE_EFFECTIVE_SET",
        "value": "False",
        "source": {
          "kind": "DEFAULT_VAR"
        }
      }
    ],
    "stages": [
      {
        "name": "env-prepare",
        "id": "5550001",
        "url": "https://gitlab.example.com/platform/env-instance-repo/-/jobs/5550001",
        "status": "SUCCESS",
        "startedAt": "2026-06-12T14:00:00Z",
        "finishedAt": "2026-06-12T14:25:00Z",
        "time": "0:25:00",
        "data": {
          "kind": "EnvPrepareReport",
          "apiVersion": "v1",
          "steps": [
            {
              "name": "get_passport",
              "status": "SKIPPED"
            },
            {
              "name": "env_build",
              "status": "SUCCESS",
              "time": "0:02:00"
            },
            {
              "name": "git_commit",
              "status": "SUCCESS",
              "time": "0:00:15"
            }
          ]
        }
      },
      {
        "name": "sync",
        "id": "5550002",
        "url": "https://gitlab.example.com/platform/env-instance-repo/-/jobs/5550002",
        "status": "SUCCESS",
        "startedAt": "2026-06-12T14:30:00Z",
        "finishedAt": "2026-06-12T14:35:00Z",
        "time": "0:05:00",
        "data": {
          "kind": "deployReport",
          "apiVersion": "v2.1",
          "status": []
        }
      }
    ]
  }
}
```

## Related documentation

- [Metrics Collector events](/docs/features/metrics-collector-events.md)
- [Instance-pipeline report schema](/schemas/instance-pipeline-report.schema.json)
- [EnvPrepareReport schema](/schemas/env-prepare-report.schema.json)
- [Instance pipeline flow](/docs/technical-design/instance-pipeline/flow.md)
- [EnvGene repository variables](/docs/envgene-repository-variables.md#DOBP_METRICS_COLLECTOR_URL)
- [Instance pipeline parameters](/docs/instance-pipeline-parameters.md#DOBP_METRICS_COLLECTOR_URL)
