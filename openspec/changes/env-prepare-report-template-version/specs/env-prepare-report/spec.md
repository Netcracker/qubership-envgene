# Spec Delta

## Purpose

The env-prepare report is the per-environment report the env-prepare job publishes as a job artifact and
nests into the instance-pipeline report sent to the Metrics Collector. This capability covers what that
report carries, including the environment-template version the run generated from.

## ADDED Requirements

### Requirement: The env-prepare report names the environment-template version

The env-prepare report SHALL carry the environment-template version this run generated the environment
from, as an optional top-level `envTemplateVersion` string, a sibling of `kind`, taken verbatim from the
environment inventory's `generatedVersions.generateEnvironmentLatestVersion`. The field SHALL be present
only when the run generated from a template version, omitted otherwise, and SHALL never be an empty string
or null.

#### Scenario: A run that generated the environment from a template version

- **WHEN** the env-prepare job finishes a run that generated the environment and set the inventory's
  `generateEnvironmentLatestVersion` to `template-project:feature-diis1125-20251125.045717-2`
- **THEN** the published env-prepare report artifact and the env-prepare stage data of the
  instance-pipeline report each carry `envTemplateVersion` equal to
  `template-project:feature-diis1125-20251125.045717-2`

#### Scenario: A run that did not generate from a template version leaves a stale value in the inventory

- **WHEN** the env-prepare job finishes a CLEAN run that did not generate the environment, and the
  inventory still holds a `generateEnvironmentLatestVersion` from an earlier run
- **THEN** the env-prepare report omits `envTemplateVersion` rather than reporting the earlier run's value

#### Scenario: The template version cannot be read

- **WHEN** the env-prepare job finishes a run that generated the environment but the inventory cannot be
  read for the version
- **THEN** the env-prepare report is still produced and omits `envTemplateVersion`
