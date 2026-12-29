Feature: Deploy sub-flows - deploy.md
  As an EnvGene pipeline orchestrator
  I want to run the correct subset of pipeline steps for each deploy architecture
  So that No-CMDB v2 computes the deploy plan from APPLICATION_VERSIONS end to end and
  No-CMDB v1 builds the env instance and effective set from a Solution Descriptor

  # ── No-CMDB v2 - Deploy ──────────────────────────────────────────────────────
  # PIPELINE_TYPE: GITLAB_DEPLOY, OPERATION_TYPE: DEPLOY. Build the env instance, compute the
  # deploy plan from APPLICATION_VERSIONS, generate the effective set, commit. A deploy scoped
  # to a Blue-Green side (BG_NS_TARGET) is covered separately in bgd-sub-flows.feature
  # (Sub-flow 3 / Sub-flow 3 SD path), since that scenario's assertions center on
  # namespace-map.yml resolution rather than the plain deploy step chain.

  Scenario: No-CMDB v2 - deploy computes the deploy plan from APPLICATION_VERSIONS and commits the effective set
    Given the workspace is initialized with test data from "e2e/uc_deploy"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the pipeline step "appregdef_render" has status "SUCCESS"
    And the pipeline step "deploy_postfix_namespace_map" has status "SUCCESS"
    And the pipeline step "process_deployment_plan" has status "SUCCESS"
    And the pipeline step "env_build" has status "SUCCESS"
    And the pipeline step "generate_effective_set" has status "SUCCESS"
    And the pipeline step "git_commit" has status "SUCCESS"
    And the pipeline step "warmup" has status "SKIPPED"
    And the pipeline step "change_bg_state" has status "SKIPPED"
    And the pipeline step "process_sd" has status "SKIPPED"
    And the deploy plan contains an entry for namespace "test-env-core" with version "app1:1.0"

  # ── No-CMDB v1 ───────────────────────────────────────────────────────────────
  # PIPELINE_TYPE defaults to LEGACY. ENV_BUILDER + GENERATE_EFFECTIVE_SET select an
  # a-la-carte run: process_sd merges the Solution Descriptor, env_build renders the env
  # instance, generate_effective_set produces the ES, git_commit commits both.

  Scenario: No-CMDB v1 - a legacy SD-driven run builds the env instance and commits the effective set
    Given the workspace is initialized with test data from "e2e/uc_deploy_legacy_sd"
    And the pipeline parameter "ENV_BUILDER" is set to "true"
    And the pipeline parameter "GENERATE_EFFECTIVE_SET" is set to "true"
    And the pipeline parameter "SD_DATA" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the pipeline step "appregdef_render" has status "SUCCESS"
    And the pipeline step "process_sd" has status "SUCCESS"
    And the pipeline step "env_build" has status "SUCCESS"
    And the pipeline step "generate_effective_set" has status "SUCCESS"
    And the pipeline step "git_commit" has status "SUCCESS"
    And the effective set folder "cleanup/core" contains file "parameters.yaml"
    And the effective set cleanup mapping contains namespace "test-env-core"
    And the effective set folder "cleanup/bss" contains file "parameters.yaml"
    And the effective set cleanup mapping contains namespace "test-env-bss"
    And the pipeline step "deploy_postfix_namespace_map" has status "SUCCESS"
    And the pipeline step "process_deployment_plan" has status "SKIPPED"
    And the pipeline step "warmup" has status "SKIPPED"
    And the pipeline step "change_bg_state" has status "SKIPPED"

  Scenario: No-CMDB v2 - deploys an application from a snapshot DD
    Given the workspace is initialized with test data from "e2e/uc_deploy"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0.0-SNAPSHOT"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the pipeline step "process_deployment_plan" has status "SUCCESS"
    And the pipeline step "generate_effective_set" has status "SUCCESS"
    And the deploy plan contains an entry for namespace "test-env-core" with version "app1:1.0.0-20261027.123456-1"
    And the delta deploy plan contains an entry for namespace "test-env-core" with version "app1:1.0.0-20261027.123456-1"
    And the SBOM directory "app1" contains the file "app1-1.0.0-20261027.123456-1.sbom.json"

  Scenario: No-CMDB v1 - processes an application from a snapshot DD
    Given the workspace is initialized with test data from "e2e/uc_deploy_legacy_sd"
    And the pipeline parameter "ENV_BUILDER" is set to "true"
    And the pipeline parameter "GENERATE_EFFECTIVE_SET" is set to "true"
    And the pipeline parameter "SD_DATA" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0.0-SNAPSHOT"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the pipeline step "process_sd" has status "SUCCESS"
    And the pipeline step "generate_effective_set" has status "SUCCESS"
    And the deploy plan contains an entry for namespace "test-env-core" with version "app1:1.0.0-20261027.123456-1"
    And the SBOM directory "app1" contains the file "app1-1.0.0-20261027.123456-1.sbom.json"

  # ── Removed and renamed namespaces ───────────────────────────────────────────

  Scenario: LEGACY run without an incoming SD after a namespace is removed
    Given the workspace is initialized with test data from "e2e/uc_deploy_legacy_sd"
    And the committed environment instance has namespace "test-env-legacy" for deployPostfix "legacy"
    And the committed Solution Descriptor has "app1:1.0" for deployPostfix "core"
    And the committed Solution Descriptor has "legacy-app:1.0" for deployPostfix "legacy"
    And the saved deploy plan has "app1:1.0" for deployPostfix "core" in namespace "test-env-core"
    And the saved deploy plan has "legacy-app:1.0" for deployPostfix "legacy" in namespace "test-env-legacy"
    And the pipeline parameter "ENV_BUILDER" is set to "true"
    And the pipeline parameter "GENERATE_EFFECTIVE_SET" is set to "true"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the pipeline step "deploy_postfix_namespace_map" has status "SUCCESS"
    And the pipeline step "reconcile_deploy_plan" has status "SUCCESS"
    And the pipeline step "generate_effective_set" has status "SUCCESS"
    And the namespace map does not contain "legacy"
    And the deploy plan has no entry for namespace "test-env-legacy"
    And the deploy plan contains an entry for namespace "test-env-core" with version "app1:1.0"
    And the committed Solution Descriptor lists only "app1:1.0"
    And the effective set cleanup mapping contains namespace "test-env-core"
    And the effective set folder "deployment/core/app1/values" contains file "deployment-parameters.yaml"

  Scenario: LEGACY run without an incoming SD after a namespace is renamed
    Given the workspace is initialized with test data from "e2e/uc_deploy_legacy_sd"
    And the committed environment instance has namespace "test-env-core-old" for deployPostfix "core"
    And the committed Solution Descriptor has "app1:1.0" for deployPostfix "core"
    And the saved deploy plan has "app1:1.0" for deployPostfix "core" in namespace "test-env-core-old"
    And the pipeline parameter "ENV_BUILDER" is set to "true"
    And the pipeline parameter "GENERATE_EFFECTIVE_SET" is set to "true"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the pipeline step "generate_effective_set" has status "SUCCESS"
    And the namespace map contains "core" as "test-env-core"
    And the deploy plan has no entry for namespace "test-env-core-old"
    And the deploy plan contains an entry for namespace "test-env-core" with version "app1:1.0"
    And the committed Solution Descriptor lists only "app1:1.0"
    And the effective set cleanup mapping contains namespace "test-env-core"
    And the effective set folder "deployment/core/app1/values" contains file "deployment-parameters.yaml"

  Scenario: LEGACY run with an incoming SD that names a deployPostfix the template does not render
    Given the workspace is initialized with test data from "e2e/uc_deploy_legacy_sd"
    And the committed environment instance has namespace "test-env-core" for deployPostfix "core"
    And the committed Solution Descriptor has "app1:1.0" for deployPostfix "core"
    And the pipeline parameter "ENV_BUILDER" is set to "true"
    And the pipeline parameter "GENERATE_EFFECTIVE_SET" is set to "true"
    And the pipeline parameter "SD_DATA" is set to a Solution Descriptor with deployPostfix "legacy" for "legacy-app:1.0"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the pipeline step "process_sd" has status "SUCCESS"
    And the pipeline step "reconcile_deploy_plan" has status "SUCCESS"
    And the committed Solution Descriptor lists only "app1:1.0"
    And the deploy plan contains an entry for namespace "test-env-core" with version "app1:1.0"

  Scenario: GITLAB_DEPLOY run after a namespace is removed
    Given the workspace is initialized with test data from "e2e/uc_deploy"
    And the committed environment instance has namespace "test-env-legacy" for deployPostfix "legacy"
    And the saved deploy plan has "legacy-app:1.0" for deployPostfix "legacy" in namespace "test-env-legacy"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the pipeline step "reconcile_deploy_plan" has status "SUCCESS"
    And the namespace map does not contain "legacy"
    And the deploy plan has no entry for namespace "test-env-legacy"
    And the deploy plan contains an entry for namespace "test-env-core" with version "app1:1.0"

  Scenario: GITLAB_DEPLOY run after a namespace is renamed
    Given the workspace is initialized with test data from "e2e/uc_deploy"
    And the committed environment instance has namespace "test-env-core-old" for deployPostfix "core"
    And the saved deploy plan has "app1:0.9" for deployPostfix "core" in namespace "test-env-core-old"
    And the saved deploy plan has "other-app:1.0" for deployPostfix "core" in namespace "test-env-core-old"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the namespace map contains "core" as "test-env-core"
    And the deploy plan has exactly 1 entry for deployPostfix "core"
    And the deploy plan contains an entry for namespace "test-env-core" with version "app1:1.0"

  # ── Changed generationType ───────────────────────────────────────────────────

  Scenario: GITLAB_DEPLOY run after the generationType of an application changes
    Given the workspace is initialized with test data from "e2e/uc_deploy"
    And the saved deploy plan has "app1:0.9" for deployPostfix "core" in namespace "test-env-core"
    And the saved deploy plan entry of "app1:0.9" has generationType "UniqForVersion"
    And the saved deploy plan has "other-app:1.0" for deployPostfix "core" in namespace "test-env-core"
    And the saved deploy plan entry of "other-app:1.0" has generationType "UniqForVersion"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the pipeline step "process_deployment_plan" has status "SUCCESS"
    And the deploy plan lists only "app1:1.0" with generationType "UniqForApp" for application "app1"
    And the deploy plan lists only "other-app:1.0" with generationType "UniqForVersion" for application "other-app"
