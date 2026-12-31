# Proposal

## Why

The env-prepare report says which steps ran but not which environment-template version produced the run.
A consumer tracking a deployment then has to open the environment inventory to learn the template version,
the single most useful provenance fact about a generation. The report should carry it.

## What Changes

- The env-prepare report gains an optional `envTemplateVersion` field, a top-level sibling of `kind`, that
  names the environment-template version the run generated from. Its value is the environment inventory's
  `generatedVersions.generateEnvironmentLatestVersion`, taken as is.
- The field carries the version this run generated the environment from, not a value a previous run left in
  the inventory. It appears when the run generated from a template version, and is absent otherwise: a run
  that did not generate from a template version, such as a CLEAN run, carries no such field even when the
  inventory still holds a prior run's value. The field is never an empty string or null standing in for an
  absent version, the same omit contract the step list follows.
- The field rides inside the one env-prepare report object, so it reaches both the published job artifact
  and the env-prepare stage of the instance-pipeline report sent to the Metrics Collector, with no change
  to the instance-pipeline report structure.

The field is additive and optional, so the env-prepare report keeps api version `v1`. This is not a
breaking change.

## Capabilities

### New Capabilities

- `env-prepare-report`: what the env-prepare report contains and when - the report object the env-prepare
  job publishes as an artifact and nests into the instance-pipeline report, and the environment-template
  version it names. The instance-pipeline framing around it - the stages, the timings, the status rollup -
  stays with the `instance-pipeline-report` capability introduced by change `instance-pipeline-report-v2`.

### Modified Capabilities

<!-- None. The env-prepare report content is not yet a living capability under openspec/specs - it is
     introduced by the open change instance-pipeline-report-v2 - so this change adds a new capability for
     the report object rather than modifying one that does not yet exist. -->

## Impact

- Objects: the env-prepare report (`EnvPrepareReport`) gains an optional `envTemplateVersion`. Schema
  `schemas/env-prepare-report.schema.json` adds the property, not required, api version unchanged.
- The instance-pipeline report sent to the Metrics Collector carries the field inside its env-prepare
  stage through the existing nesting, so `schemas/instance-pipeline-report.schema.json` needs no change.
  This builds on the v2 report model from change `instance-pipeline-report-v2`, whose OpenSpec archive
  precedes this change's archive.
- Value source: the environment inventory field `generatedVersions.generateEnvironmentLatestVersion`,
  already written during the run. No new pipeline parameter.
- Docs: `docs/technical-design/metrics-collector-activity.md`.
- Blue-green per-side template versions are out of scope. The field stays a scalar now, and a future
  per-side breakdown arrives as a separate additive sibling key without changing this field's type.
