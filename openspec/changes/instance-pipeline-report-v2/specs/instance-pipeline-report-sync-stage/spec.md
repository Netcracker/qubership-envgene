# Spec Delta

## Purpose

This capability defines the sync stage within the instance-pipeline report - how the deploy job's outcome
and the deploy report it produces appear as a stage, including when the deploy job does not run.

## ADDED Requirements

### Requirement: Sync stage carries the deploy report

When the deploy job runs, the sync stage SHALL carry the deploy report the deploy job produces, nested as
the stage content and carried through as the deployer owns it, without EnvGene redefining its shape.

#### Scenario: The deploy job runs and succeeds

- **WHEN** the deploy job runs and produces its deploy report
- **THEN** the report's sync stage has a success status and carries the deploy report as its content

### Requirement: Sync stage is present when the deploy job does not run

When the deploy job is not scheduled, the sync stage SHALL still be present in the report with a skipped or
not-started status and no deploy content.

#### Scenario: The deploy job is not scheduled

- **WHEN** the run has no deploy job scheduled
- **THEN** the report carries a sync stage with a skipped or not-started status and no deploy content

### Requirement: Sync stage reports a deploy failure

When the deploy job fails, the sync stage SHALL report a failed status and still carry the deploy report the
deploy job produced, and the pipeline status rolls up to failed.

#### Scenario: The deploy job fails

- **WHEN** the deploy job runs and fails
- **THEN** the report's sync stage has a failed status and carries the deploy report, and the pipeline
  status is failed
