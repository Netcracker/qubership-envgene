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

When the deploy job does not run, the sync stage SHALL still be present in the report with no deploy
content. Its status SHALL be skipped when the run does not schedule the deploy job, and not-started when the
run schedules it but it never starts because env-prepare failed.

#### Scenario: The deploy job is not scheduled

- **WHEN** the run has no deploy job scheduled
- **THEN** the report carries a sync stage with a skipped status and no deploy content

#### Scenario: Env-prepare fails before a scheduled deploy job

- **WHEN** the run schedules the deploy job and env-prepare fails, so the deploy job never starts
- **THEN** the report carries a sync stage with a not-started status and no deploy content, and the
  pipeline status is failed

### Requirement: Sync stage without a deploy report

When the deploy job runs but its deploy report is missing or unreadable, the sync stage SHALL keep its status
and timings, carry no deploy content, and the stop event SHALL still be sent.

#### Scenario: The deploy report is missing

- **WHEN** the deploy job finishes and no deploy report exists
- **THEN** the report's sync stage carries its status and timings with no deploy content, and the stop
  event is sent

### Requirement: Sync stage reports a deploy failure

When the deploy job fails, the sync stage SHALL report a failed status and still carry the deploy report the
deploy job produced, and the pipeline status rolls up to failed.

#### Scenario: The deploy job fails

- **WHEN** the deploy job runs and fails
- **THEN** the report's sync stage has a failed status and carries the deploy report, and the pipeline
  status is failed
