# Tasks

## 1. Report structure

- [ ] 1.1 Give the instance-pipeline report a stage level - one stage per job with its frame (name, job id,
  URL, status, start and finish time, duration) and the env-prepare steps nested under the env-prepare
  stage. Verify: the `Report groups steps under per-job stages` scenario - a run with env-prepare and
  deploy emits a report with both stages and the step list under env-prepare.
- [ ] 1.2 Add the pipeline-level and stage-level timings (start time, finish time, duration). Verify: the
  `Report carries pipeline and stage timings` scenario on a completed run.

## 2. Parameter provenance

- [ ] 2.1 Record each reported parameter's source - pipeline input or default - in the report. Verify: both
  `Each reported parameter carries its source` scenarios, the input-sourced and the default-sourced
  parameter.

## 3. Status model

- [ ] 3.1 Compute the pipeline status as the stage rollup (failed over cancelled over unknown over success,
  with skipped and not-started non-blocking), mirror it on the event status, and drop the pipeline skipped
  value. Verify: the three `Pipeline status is the rollup of its stages` scenarios - a failed stage, a
  cancelled stage with none failed, and a skipped stage with the rest succeeding.

## 4. Report identity and version

- [ ] 4.1 Name the report the instance-pipeline report at version two, carried as schemaless event data.
  Verify: the `Report identifies itself as the instance-pipeline report at version two` scenario - an
  emitted event names the report v2 and the collector accepts it.
- [ ] 4.2 Add the `EnvGeneInstancePipelineReport` v2 schema (pipeline report and stage), referencing the
  existing `env-prepare-report.schema.json` for the env-prepare stage content and leaving `EnvPrepareReport`
  unchanged. Verify: the schema validates a sample v2 report and its referenced env-prepare report.

## 5. Sync (deploy) stage

- [ ] 5.1 Read the deploy report the deploy job produces and nest it as the sync stage content, carried
  through opaquely. Verify: the `Sync stage carries the deploy report` scenario - a successful deploy
  yields a success sync stage carrying the deploy report.
- [ ] 5.2 Present the sync stage as skipped or not-started with no deploy content when the deploy job does
  not run. Verify: the `Sync stage is present when the deploy job does not run` scenario.
- [ ] 5.3 Report a failed sync stage that still carries the deploy report when the deploy job fails, and
  roll the pipeline up to failed. Verify: the `Sync stage reports a deploy failure` scenario.

## 6. Lifecycle and multi-environment (preserve existing behavior)

- [ ] 6.1 Preserve the growing-payload lifecycle - start as env-prepare begins, running as env-prepare
  finishes, running as the deploy job begins, stop at the last job, and start then stop when no deploy
  runs. Verify: both `Report is emitted as a growing payload across the run` scenarios.
- [ ] 6.2 Preserve the single aggregated report for a multi-environment run and the collector enable gate.
  Verify: the `A multi-environment run emits one aggregated report` and `Reporting is gated by the
  collector toggle` scenarios.

## 7. Docs

- [ ] 7.1 Add a reference for the instance-pipeline report and its stage and step levels, and add the
  glossary terms that reference introduces and the docs actually use - the instance-pipeline report and its
  stage and step levels - pointing to the reference. Add a term only when a doc needs it. Verify: the
  reference and glossary entries exist, every glossary link resolves, and the doc gates pass (super-linter,
  textlint, link-checker, markdownlint).
