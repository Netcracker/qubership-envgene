# Tasks

## 1. Report structure

- [x] 1.1 Give the instance-pipeline report a stage level - one stage per job with its frame (name, job id,
  URL, status, start and finish time, duration) and the env-prepare steps nested under the env-prepare
  stage. Verify: the `Report groups steps under per-job stages` scenario - a run with env-prepare and
  deploy emits a report with both stages and the step list under env-prepare.
- [x] 1.2 Add the pipeline-level and stage-level timings (start time, finish time, duration). Verify: the
  `Report carries pipeline and stage timings` scenario on a completed run.
- [x] 1.3 Read the finish time from the `Date` header of the GitLab server instead of the runner clock, and
  report a negative duration when the finish precedes the start. Verify: the four `Report carries
  pipeline and stage timings` scenarios - the completed run, the clocks behind the two ends, GitLab
  unreachable, and the finish before the start - and `pytest scripts/tests/pipeline/test_job_time.py`.

## 2. Parameter provenance

- [x] 2.1 Record each reported parameter's source - pipeline input or default - in the report. Verify: the
  `Each reported parameter carries its source` scenarios - the input-sourced, the default-sourced, the
  empty-valued, and the computed-default parameter.
- [x] 2.2 Read the parameter values from the job environment before normalization, in the `start` hook and
  before the orchestrator resolves the parameters. Verify: the `Each reported parameter carries the value
  before normalization` scenario.
- [x] 2.3 Remove the `pipe_parameters` plugin call from `build_params()`, so no plugin changes a parameter
  after EnvGene reads it. The plugin engine and the other plugins stay. Verify: `build_params()` returns
  the environment values when a `pipe_parameters` plugin would change them.
- [x] 2.4 Read `CMDB_IMPORT`, `CMDB_IMPORT_APP_DEFS` and `CMDB_IMPORT_REG_DEFS` in `build_params()`, each
  defaulting to `false`, so the CMDB import still gets them without the plugin that set them. Verify:
  `build_params()` returns `true` for each flag set to `true`, and `false` when it is unset.

## 3. Status model

- [x] 3.1 Compute the pipeline status as the stage rollup (failed over cancelled over unknown over success,
  with skipped and not-started non-blocking), mirror it on the event status, and drop the pipeline skipped
  value. Verify: the three `Pipeline status is the rollup of its stages` scenarios - a failed stage, a
  cancelled stage with none failed, and a skipped stage with the rest succeeding.

## 4. Report identity and version

- [x] 4.1 Name the report the instance-pipeline report at version two, carried as schemaless event data.
  Verify: the `Report identifies itself as the instance-pipeline report at version two` scenario - an
  emitted event names the report v2 and the collector accepts it.
- [x] 4.2 Add the `EnvGeneInstancePipelineReport` v2 schema (pipeline report and stage), referencing the
  existing `env-prepare-report.schema.json` for the env-prepare stage content and leaving `EnvPrepareReport`
  unchanged. Verify: the schema validates a sample v2 report and its referenced env-prepare report.

## 5. Sync (deploy) stage

- [x] 5.1 Read the deploy report the deploy job produces and nest it as the sync stage content, carried
  through opaquely. Verify: the `Sync stage carries the deploy report` scenario - a successful deploy
  yields a success sync stage carrying the deploy report.
- [x] 5.2 Present the sync stage as skipped when the run does not schedule the deploy job, and as
  not-started when env-prepare fails before a scheduled deploy job, with no deploy content. Env-prepare
  decides whether the deploy job is scheduled with the internal GitLab CI rule: `PIPELINE_TYPE` is
  `GITLAB_DEPLOY` and the run is `DEPLOY`, or `BGD` with `BGD_OPERATION` `warmup`. Verify: both
  `Sync stage is present when the deploy job does not run` scenarios.
- [x] 5.4 Send the stop event with a sync stage without deploy content when the deploy report is missing or
  unreadable. Verify: the `The deploy report is missing` scenario.
- [x] 5.3 Report a failed sync stage that still carries the deploy report when the deploy job fails, and
  roll the pipeline up to failed. Verify: the `Sync stage reports a deploy failure` scenario.

## 6. Lifecycle and the collector toggle (preserve existing behavior)

- [x] 6.1 Preserve the growing-payload lifecycle - start as env-prepare begins, running as env-prepare
  finishes, running as the deploy job begins, stop at the last job, and start then stop when no deploy
  runs. Verify: both `Report is emitted as a growing payload across the run` scenarios.
- [x] 6.2 Produce no report for a multi-environment run, and preserve the collector enable gate. Verify:
  the `A multi-environment run` and `The collector is not enabled` scenarios.
- [x] 6.3 Keep the event lifecycle in the Metrics Collector client commands of this repository. The GitLab
  CI template that calls them in `before_script` and `after_script` lives outside this repository and
  changes there. Verify: the client command tests cover the start, running, and stop commands for both
  jobs.

## 7. Docs

- [x] 7.1 Add a reference for the instance-pipeline report and its stage and step levels, and add the
  glossary terms that reference introduces and the docs actually use - the instance-pipeline report and its
  stage and step levels - pointing to the reference. Add a term only when a doc needs it. Verify: the
  reference and glossary entries exist, every glossary link resolves, and the doc gates pass (super-linter,
  textlint, link-checker, markdownlint).

## 8. Reported version

- [x] 8.1 Report the pinned `ENVGENE_VERSION`, except when the image the job runs in names another version:
  then report the image version with a warning naming both. Warn when the image carries no tag. Reading the
  image never fails the run and falls back to `ENVGENE_VERSION`. Verify: the six `The reported version names
  the image the run executed in` scenarios - the replaced image, the agreeing image, the unpinned version,
  the digest or untagged image, the run with no CI job image, and the unreadable image - in
  `pytest --noconftest scripts/tests/pipeline/test_metrics_collector_activity.py`.

## 9. Template-declared CI attributes

- [x] 9.1 Read every non-empty `METRICS_ATTR_<name>` variable at report creation, strip the prefix, and
  report the pairs as `data.ciAttributes`. Omit the key when nothing is declared, drop an invalid name with a
  warning naming the variable, and read the declarations in sorted order. Verify: the
  `The report carries the CI attributes the template declares` scenarios in
  `pytest scripts/tests/pipeline/test_instance_pipeline_report.py`.
- [x] 9.2 Add the optional `ciAttributes` object to `instance-pipeline-report.schema.json` with a key pattern
  of letters, digits, and underscores up to 64 characters and string values, so the additive key does not
  change `apiVersion`. Verify: `test_report_validates_against_schema` and `test_schema_examples_validate`.
- [x] 9.3 Document the declaration in the feature doc and the mapping in the activity reference, stating that
  EnvGene forwards what the author declares with no mask, so a declared secret is sent. Verify: the docs read
  in `docs/features/metrics-collector-events.md` and
  `docs/technical-design/metrics-collector-activity.md` and the doc gates pass.
