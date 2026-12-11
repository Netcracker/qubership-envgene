Feature: Instance pipeline report
  As a Metrics Collector consumer
  I want one stage-structured report for each Instance pipeline run
  So that I can follow every job of the run in one report

  # These scenarios cover the cross-process CI path end to end. The per-branch CLI cases, field sources
  # and status matrices for the same seam live in the collector unit tests.
  Background:
    Given a Metrics Collector records the activity events

  Scenario: A run with env-prepare and sync
    Given the workspace is initialized with test data from "e2e/uc_deploy"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0"
    When the env-prepare job runs with the Metrics Collector hooks
    And the sync job succeeds with the Metrics Collector hooks
    Then the orchestrator completes successfully
    And the Metrics Collector receives the events "start, running, running, stop"
    And the last event carries the v2 instance report
    And the last event has pipeline status "SUCCESS"
    And the last event has start and finish times at the pipeline and stage levels
    And the last event has an env-prepare stage with status "SUCCESS"
    And the last event has a sync stage with status "SUCCESS"
    And the env-prepare stage of the last event carries the env_prepare report
    And the env-prepare stage of the last event carries step results
    And the sync stage of the last event carries the deploy report

  Scenario: Env-prepare fails before sync starts
    Given the workspace is initialized with test data from "e2e/uc_deploy"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "ENV_TEMPLATE_VERSION" is set to "broken-version"
    When the env-prepare job runs with the Metrics Collector hooks
    Then the orchestrator fails
    And the Metrics Collector receives the events "start, stop"
    And the last event has pipeline status "FAILED"
    And the last event has an env-prepare stage with status "FAILED"
    And the last event has a sync stage with status "NOT_STARTED"

  Scenario: A multi-environment run
    Given the pipeline uses multiple environment names
    And the test workspace is initialized as a Git repository
    When the env-prepare job runs with the Metrics Collector hooks
    Then the orchestrator completes successfully
    And the Metrics Collector receives no events
    And no instance-pipeline report is written

  Scenario: The collector is not enabled
    Given the Metrics Collector is not enabled
    When the env-prepare job runs with the Metrics Collector hooks
    Then the orchestrator completes successfully
    And the Metrics Collector receives no events
    And no instance-pipeline report is written

  Scenario: A rejected collector event does not fail the job
    Given the Metrics Collector rejects activity events
    When the env-prepare job runs with the Metrics Collector hooks
    Then the orchestrator completes successfully
    And the Metrics Collector receives no accepted events
    And the instance-pipeline report is written
