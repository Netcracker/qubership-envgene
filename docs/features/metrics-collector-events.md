# Metrics Collector events

- [Metrics Collector events](#metrics-collector-events)
  - [Description](#description)
  - [Event model](#event-model)
  - [Correlation across pipelines](#correlation-across-pipelines)
  - [Multiple environments](#multiple-environments)
  - [Optional integration](#optional-integration)
  - [Related documentation](#related-documentation)

## Description

EnvGene reports Instance pipeline activity to Metrics Collector Service so a deployment can be tracked
across tools, not only inside one GitLab job. Pipeline status in GitLab shows each job on its own, but a
deployment usually spans a parent orchestrator, EnvGene, and other downstream jobs, so that per-job view
does not show when the deployment started, how it finished, and which runs belong together. Metrics
Collector Service is the shared record for that view, and EnvGene contributes the same kind of pipeline
activity events as other platform components.

EnvGene sends CloudEvents 1.0 HTTP events to Metrics Collector Service at `POST /api/v1/activity`, with
`kind: pipeline`. Every event carries the instance-pipeline report in `data`. The field-level mapping and
request examples are in [Metrics Collector activity](/docs/technical-design/metrics-collector-activity.md).

## Event model

A run sends three event types:

- `type: start` with `status: IN_PROGRESS` when the run begins.
- `type: running` when a deploy job follows env-prepare: once as the env-prepare job finishes, carrying
   the report with that job's stage filled, and again as the deploy job begins, marking its stage in
   progress. A run with no deploy job, or one whose env-prepare job fails or is cancelled, goes from `start` to `stop`.
- `type: stop` when the run finishes, with a terminal status such as `SUCCESS` or `FAILED`. It carries
   the whole report - every stage with its results - so the stop event stands on its own.

Every event carries an `EnvGeneInstancePipelineReport` in `data` - the instance-pipeline report of the
run, filled in so far. It groups the work into per-job stages, so a reader sees which job each result
belongs to: the env-prepare stage with its step results, and the `sync` (deploy) stage with the deploy outcome.
Each pipeline parameter in the report names its source, whether it arrived as an input or was filled from
a default. The report carries the start time, finish time, and duration at the pipeline and the stage
level, and names the user who started the pipeline. The tool version is carried on the event in
`technicalversion`.

Each event has its own ID. Events in one run share one trace ID, and each event carries the time it
was sent, so a collector can measure the interval from `start` to `stop`.

The events come from the CI template of the Instance pipeline. Each job calls the Metrics Collector client
as it starts and as it ends, and the client picks the event from the job and its outcome. The status of a
stage is the outcome of its whole job. A stage's finish time is the moment its job's last script runs, so
it is slightly earlier than the finish time GitLab shows.

If Metrics Collector Service is unavailable or rejects the event, EnvGene logs the failure and
continues the Instance pipeline run. EnvGene does not retry the request. Reporting never fails a job.

## Correlation across pipelines

A parent pipeline can connect EnvGene to the wider deployment by passing two variables:

- `METRICS_COLLECTOR_TRACE_ID` links this run to the parent deployment session.
- `METRICS_COLLECTOR_PARENT_ID` references the parent activity event.

When the parent does not pass a trace ID, EnvGene creates one for the run. Every event in that run
uses it.

## Multiple environments

The report covers a single-environment run. When `ENV_NAMES` lists more than one environment, the run is
a fan-out, and EnvGene produces no report and sends no events for it. This is the same boundary the
env-prepare report artifact holds.

## Optional integration

EnvGene sends events only when `DOBP_METRICS_COLLECTOR_URL` is set. When the variable is empty or absent,
EnvGene sends nothing and the Instance pipeline run continues. That is the expected state where
Metrics Collector Service is not deployed.

TLS certificate checks stay on unless `METRICS_COLLECTOR_SSL_VERIFY` is `false`.

## Related documentation

- [Metrics Collector activity](/docs/technical-design/metrics-collector-activity.md) - event fields,
   `data` structure, and request examples
- [Instance pipeline flow](/docs/technical-design/instance-pipeline/flow.md) - Instance pipeline
   steps reported with the finished job
- [EnvGene repository variables](/docs/envgene-repository-variables.md#DOBP_METRICS_COLLECTOR_URL) - CI/CD
   settings for this integration
- [Instance pipeline parameters](/docs/instance-pipeline-parameters.md#DOBP_METRICS_COLLECTOR_URL) - the
   same settings as pipeline inputs
