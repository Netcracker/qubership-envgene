Feature: Instance pipeline report
  As a Metrics Collector consumer
  I want one stage-structured report for each Instance pipeline run
  So that I can follow every job of the run in one report

  # BDD owns the cross-process CI paths. Unit tests own precise CLI branches, field
  # sources, and status matrices where they run the same production seam. The owners:
  # no deploy job: scripts/tests/pipeline/test_metrics_collector_cli.py::test_lifecycle_without_sync.
  # sync success: scripts/tests/pipeline/test_metrics_collector_cli.py::test_sync_job_end_nests_deploy_report.
  # sync failure: scripts/tests/pipeline/test_metrics_collector_cli.py::test_sync_job_end_failed_keeps_deploy_report.
  # sync cancellation: scripts/tests/pipeline/test_metrics_collector_cli.py::test_cancelled_sync_rolls_pipeline_to_cancelled.
  # missing deploy report: scripts/tests/pipeline/test_metrics_collector_cli.py::test_sync_job_end_without_deploy_report.
  # parameter sources and values: test_lifecycle_with_sync, test_empty_inputs_are_defaults_or_omitted,
  # and test_cluster_and_environment_names_build_env_names.
  # multi-environment: scripts/tests/pipeline/test_metrics_collector_cli.py::test_multi_env_job_start_writes_nothing_and_posts_nothing.
  # collector disabled: scripts/tests/pipeline/test_metrics_collector_cli.py::test_disabled_collector_posts_nothing.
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
