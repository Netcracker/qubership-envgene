# Tasks

## 1. Schema

- [ ] 1.1 Add an optional `envTemplateVersion` string property to `schemas/env-prepare-report.schema.json`,
  as a sibling of `kind`, not added to `required`, api version left at `v1`. Verify:
  `openspec validate env-prepare-report-template-version --strict` passes and a report with and without
  the field both validate against the schema.

## 2. Report content

- [ ] 2.1 Build the `EnvPrepareReport` object through one shared builder so the report is assembled once
  for both the published artifact and the env-prepare stage data of the instance-pipeline report. Verify:
  both outputs carry identical report content in a unit test.
- [ ] 2.2 Set `envTemplateVersion` only to the version this run generated, never a value an earlier run
  left in the inventory. The step that writes `generateEnvironmentLatestVersion` - today
  `update_generated_versions` run under the `appregdef_render` step - records the value it wrote on the
  pipeline context, and the report builder reads that in-memory value rather than re-reading the
  environment inventory. The field is then present when that step ran and wrote a version this run,
  omitted for a run that did not, such as a CLEAN run, even when the inventory holds an earlier value, and
  omitted without failing the report when no value is available. Verify: unit tests for generated,
  not-generated-with-a-stale-value, and no-value assert presence, omission, and no raised error.

## 3. Tests

- [ ] 3.1 Add unit tests asserting the published artifact and the env-prepare stage data each carry
  `envTemplateVersion` equal to the inventory value on a run that set it. Verify:
  `PYTHONPATH=".:./scripts" python -m pytest scripts/tests/pipeline/` is green.
- [ ] 3.2 Add unit tests asserting the field is omitted, never `""` or null, on a run that did not set the
  version and on a run whose inventory cannot be read. Verify: the same pytest run is green and the tests
  fail on the unmodified code.
- [ ] 3.3 Extend the `env-prepare-report` BDD feature so a scenario asserts the published report carries
  `envTemplateVersion` for a run that set the version and omits it otherwise. Verify: the cucumber suite
  for the env-prepare report is green.

## 4. Documentation

- [ ] 4.1 Record `envTemplateVersion` in `docs/technical-design/metrics-collector-activity.md`: add it to
  the `stage.data` section that documents the env-prepare report and show it in an env-prepare stage
  example. Verify: markdownlint is clean and `discrepancy-audit` finds the doc matches the schema.
