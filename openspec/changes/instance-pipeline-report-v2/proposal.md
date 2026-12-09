# Proposal

## Why

The EnvGene instance pipeline already reports each run to the Metrics Collector, but the report is a flat
list of steps. It has no per-job structure, no record of where each parameter came from, no pipeline- or
stage-level timings, and no view of the deploy stage. A reader cannot tell which job a step belonged to,
how a value was set, how long a stage ran, or how the deployment went. These are the gaps a reviewer
raised against the comparable Atlas pipeline report.

## What Changes

Instance pipeline report:

- The report gains a **stage** level between the pipeline and its steps. Each pipeline job becomes one
  stage with its own frame - name, the job id and URL, status, start and finish time, and duration - and
  its own content. The env-prepare stage carries the env-prepare step list - the `EnvPrepareReport` that the
  env-prepare-report-artifact change defines (`Publish the env_prepare step report as a standalone job
  artifact`, PR #1968). The sync stage carries the deploy result.
  **BREAKING** - the report's top level changes from a flat step list to a stage list.
- Each reported parameter gains its **source** - whether it arrived as a pipeline input or was filled from
  a default - so a reader sees how every value was set.
- The report gains **pipeline-level and stage-level timings**: start time, finish time, and duration at
  both levels, alongside the per-step durations it already carries. Both ends are read from the GitLab server
  clock, and the report names the source of the finish time: a start from GitLab and a finish from the runner
  clock made every duration wrong by the difference between the two machines, negative on a runner whose
  clock lags.
- The pipeline **status** becomes the rollup of its stages - failed if any stage failed, otherwise
  cancelled if any was cancelled, otherwise unknown if any is unknown, otherwise success. Skipped and
  not-started stages do not affect it. The event status mirrors the pipeline status. The pipeline-level
  skipped value is removed as unreachable.
- The report is **versioned v2** and renamed to the instance-pipeline report. Its payload travels as
  schemaless data, so the collector still accepts events unchanged. Only consumers that read the report's
  fields adapt. **BREAKING**

Sync (deploy) stage:

- The sync stage's content is the **deploy report** the deploy job already produces. EnvGene reads that
  report and nests it under the sync stage as the stage content, carried through as the deployer owns it.
  When the deploy job does not run, the sync stage is present as not-started or skipped with no deploy
  content.

Unchanged, stated so the boundary is clear:

- The **event lifecycle** does not change - start at the first job, a running event as env-prepare
  finishes, a running heartbeat as the deploy job starts, and stop at the last job, each carrying the
  whole growing report. With no deploy, the run goes start then stop.
- The **transport, the trace and parent correlation, and the enable toggle** do not change.

A multi-environment run is out of scope. The report is produced for a single-environment run only, and a
multi-environment fan-out run produces no report, the same boundary the env-prepare report artifact holds.

## Capabilities

### New Capabilities

- `instance-pipeline-report`: the structured report the instance pipeline emits to the Metrics Collector -
  its pipeline, stage, and step levels, parameter source provenance, timings, and the status model and
  rollup.
- `instance-pipeline-report-sync-stage`: the sync stage within that report - how the deploy job's outcome
  and the deployer's deploy report appear as a stage, including when the deploy job does not run.

### Modified Capabilities

None. No specs exist under `openspec/specs/` yet, so no existing requirement changes.

## Impact

- **Report consumers**: dashboards and queries that read the metrics report move from the v1 flat-step
  shape to the v2 stage shape. Event ingestion is unaffected because the payload is schemaless.
- **Objects**: a new instance-pipeline report object (v2) with stage and step sub-objects and a
  per-parameter source. The deployer's deploy report is referenced, not defined here.
- **Depends on the env-prepare-report-artifact change** (`Publish the env_prepare step report as a standalone job
  artifact`, PR #1968): that change defines the
  `EnvPrepareReport` object and its schema, which this change reuses as the env-prepare stage content
  without redefining. It must land first - this change builds the pipeline report on top of it.
- **Pipeline steps**: env-prepare, which produces its stage and the growing report, and the sync (deploy)
  job, which contributes its stage from the deploy report.
- **Breaking for image builders**: `build_params()` no longer runs a `pipe_parameters` plugin. A parameter
  such a plugin set must be passed as a pipeline parameter. `CMDB_IMPORT`, `CMDB_IMPORT_APP_DEFS` and
  `CMDB_IMPORT_REG_DEFS` are now read as pipeline parameters.
- **Docs**: a new reference for the instance-pipeline report and its stage and step levels, plus glossary
  entries for the report and its levels.
