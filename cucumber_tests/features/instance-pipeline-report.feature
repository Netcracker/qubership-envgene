Feature: Instance pipeline report
  As a Metrics Collector consumer
  I want one stage-structured report for each Instance pipeline run
  So that I can follow every job of the run in one report

  Background:
    Given a Metrics Collector records the activity events

  Scenario: A run with no deploy job
    Given the pipeline parameter "PIPELINE_TYPE" is set to "LEGACY"
    When the env-prepare job runs with the Metrics Collector hooks
    Then the orchestrator completes successfully
    And the Metrics Collector receives the events "start, stop"
    And the last event has a sync stage with status "SKIPPED"
    And the env-prepare stage of the last event carries the env_prepare report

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
