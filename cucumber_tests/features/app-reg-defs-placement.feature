Feature: Application and Registry Definition placement - app-reg-defs.md
  As an EnvGene operator
  I want app_reg_defs_placement in configuration/config.yml to select where appregdef_render
  publishes the Application and Registry Definitions
  So that a repository keeps the definitions in the layout its consumers expect

  # Every scenario runs the appregdef_render step through the orchestrator with
  # ENV_BUILDER=true. The env template artifact is served by the mock Nexus server.
  # The rendered definitions of test-artifact:v1 are:
  #   AppDefs: app1.yml, app3.yml, crm.yml
  #   RegDefs: default-registry.yml, off-site-registry-X.yml

  Background:
    Given the pipeline parameter "ENV_BUILDER" is set to "true"
    And the config parameter "crypt" is set to false

  # ── Placement mode selects the definition output locations ───────────────────

  Scenario: ARD-PM-1: attribute is absent and the default root placement applies
    Given the workspace is initialized with test data from "e2e/uc_ard_1_clean"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the pipeline step "appregdef_render" has status "SUCCESS"
    And the root "appdefs" folder contains exactly the files "app1.yml,app3.yml,crm.yml"
    And the root "regdefs" folder contains exactly the files "default-registry.yml,off-site-registry-X.yml"
    And the environment "test-cluster/test-env" "AppDefs" folder does not exist
    And the environment "test-cluster/test-env" "RegDefs" folder does not exist

  Scenario: ARD-PM-2: root placement writes only the repository root
    Given the workspace is initialized with test data from "e2e/uc_ard_1_clean"
    And the config parameter "app_reg_defs_placement" is set to root
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the root "appdefs" folder contains exactly the files "app1.yml,app3.yml,crm.yml"
    And the root "regdefs" folder contains exactly the files "default-registry.yml,off-site-registry-X.yml"
    And the environment "test-cluster/test-env" "AppDefs" folder does not exist
    And the environment "test-cluster/test-env" "RegDefs" folder does not exist

  Scenario: ARD-PM-3: env placement writes only the per-environment folders
    Given the workspace is initialized with test data from "e2e/uc_ard_1_clean"
    And the config parameter "app_reg_defs_placement" is set to env
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the environment "test-cluster/test-env" "AppDefs" folder contains exactly the files "app1.yml,app3.yml,crm.yml"
    And the environment "test-cluster/test-env" "RegDefs" folder contains exactly the files "default-registry.yml,off-site-registry-X.yml"
    And the root "appdefs" folder does not exist
    And the root "regdefs" folder does not exist

  Scenario: ARD-PM-4: dual placement writes both locations
    Given the workspace is initialized with test data from "e2e/uc_ard_1_clean"
    And the config parameter "app_reg_defs_placement" is set to dual
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the root "appdefs" folder contains exactly the files "app1.yml,app3.yml,crm.yml"
    And the root "regdefs" folder contains exactly the files "default-registry.yml,off-site-registry-X.yml"
    And the environment "test-cluster/test-env" "AppDefs" folder contains exactly the files "app1.yml,app3.yml,crm.yml"
    And the environment "test-cluster/test-env" "RegDefs" folder contains exactly the files "default-registry.yml,off-site-registry-X.yml"

  # ── Placement value is validated against the allowed set ─────────────────────

  Scenario: ARD-PM-5: unknown value is rejected before any folder change
    Given the workspace is initialized with test data from "e2e/uc_ard_2_preexisting"
    And the definition folders are recorded as a baseline
    And the config parameter "app_reg_defs_placement" is set to invalid
    When the unified pipeline orchestrator runs
    Then the pipeline fails
    And the pipeline log contains "'invalid' does not match '(?i)^(root|env|dual)$'"
    And the definition folders are unchanged from the baseline

  Scenario: ARD-PM-6: value is matched case-insensitively
    Given the workspace is initialized with test data from "e2e/uc_ard_2_preexisting"
    And the config parameter "app_reg_defs_placement" is set to ENV
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the root "appdefs" folder does not exist
    And the root "regdefs" folder does not exist
    And the environment "test-cluster/test-env" "AppDefs" folder contains exactly the files "app1.yml,app3.yml,crm.yml"
    And the environment "test-cluster/test-env" "RegDefs" folder contains exactly the files "default-registry.yml,off-site-registry-X.yml"

  # ── Each placement mode clears the location it does not own ──────────────────

  Scenario: ARD-PM-7: legacy per-environment folders are removed under root placement
    Given the workspace is initialized with test data from "e2e/uc_ard_2_preexisting"
    And the config parameter "app_reg_defs_placement" is set to root
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the environment "test-cluster/test-env" "AppDefs" folder does not exist
    And the environment "test-cluster/test-env" "RegDefs" folder does not exist
    And the root "appdefs" folder contains exactly the files "app1.yml,app3.yml,crm.yml,other-env-app.yml"
    And the root "regdefs" folder contains exactly the files "default-registry.yml,off-site-registry-X.yml,other-env-registry.yml"

  Scenario: ARD-PM-8: env placement removes the root folders entirely
    Given the workspace is initialized with test data from "e2e/uc_ard_2_preexisting"
    And the config parameter "app_reg_defs_placement" is set to env
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the root "appdefs" folder does not exist
    And the root "regdefs" folder does not exist
    And the environment "test-cluster/test-env" "AppDefs" folder contains exactly the files "app1.yml,app3.yml,crm.yml"
    And the environment "test-cluster/test-env" "RegDefs" folder contains exactly the files "default-registry.yml,off-site-registry-X.yml"

  Scenario: ARD-PM-9: dual placement keeps root files of other environments and rebuilds the environment folders
    Given the workspace is initialized with test data from "e2e/uc_ard_2_preexisting"
    And the config parameter "app_reg_defs_placement" is set to dual
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the root "appdefs" folder contains exactly the files "app1.yml,app3.yml,crm.yml,other-env-app.yml"
    And the root "regdefs" folder contains exactly the files "default-registry.yml,off-site-registry-X.yml,other-env-registry.yml"
    And the environment "test-cluster/test-env" "AppDefs" folder contains exactly the files "app1.yml,app3.yml,crm.yml"
    And the environment "test-cluster/test-env" "RegDefs" folder contains exactly the files "default-registry.yml,off-site-registry-X.yml"

  # ── Rebuilt placement folders mirror the current run ─────────────────────────

  Scenario: ARD-PM-10: env placement rebuilds the environment folders and drops files no definition produces
    Given the workspace is initialized with test data from "e2e/uc_ard_2_preexisting"
    And the config parameter "app_reg_defs_placement" is set to env
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the environment "test-cluster/test-env" "AppDefs" folder contains exactly the files "app1.yml,app3.yml,crm.yml"
    And the environment "test-cluster/test-env" "RegDefs" folder contains exactly the files "default-registry.yml,off-site-registry-X.yml"

  # ── A repeated run is idempotent in every mode ───────────────────────────────

  Scenario Outline: ARD-PM-11: a repeated run is idempotent in placement mode <placement>
    Given the workspace is initialized with test data from "e2e/uc_ard_1_clean"
    And the config parameter "app_reg_defs_placement" is set to <placement>
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the definition folders are recorded as a baseline
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the definition folders are unchanged from the baseline

    Examples:
      | placement |
      | root      |
      | env       |
      | dual      |

  # ── Local definition path variables carry the selected location ──────────────

  Scenario: ARD-PM-12: root placement exports the root paths
    Given the workspace is initialized with test data from "e2e/uc_ard_1_clean"
    And the config parameter "app_reg_defs_placement" is set to root
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the exported variable "LOCAL_APPDEFS_PATH" points to "appdefs"
    And the exported variable "LOCAL_REGDEFS_PATH" points to "regdefs"

  Scenario Outline: ARD-PM-13: <placement> placement exports the environment paths
    Given the workspace is initialized with test data from "e2e/uc_ard_1_clean"
    And the config parameter "app_reg_defs_placement" is set to <placement>
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the exported variable "LOCAL_APPDEFS_PATH" points to "environments/test-cluster/test-env/AppDefs"
    And the exported variable "LOCAL_REGDEFS_PATH" points to "environments/test-cluster/test-env/RegDefs"

    Examples:
      | placement |
      | env       |
      | dual      |

  # ── Two environments rendering one definition name differently ───────────────

  Scenario: ARD-PM-14: env placement keeps each environment's own rendering
    Given the workspace is initialized with test data from "e2e/uc_ard_3_two_envs"
    And the config parameter "app_reg_defs_placement" is set to env
    And environment is "test-cluster/env-a"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the workspace file "environments/test-cluster/env-a/AppDefs/variant.yml" contains "environmentName: env-a"
    When environment is "test-cluster/env-b"
    And the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the workspace file "environments/test-cluster/env-b/AppDefs/variant.yml" contains "environmentName: env-b"
    And the workspace file "environments/test-cluster/env-a/AppDefs/variant.yml" contains "environmentName: env-a"

  Scenario: ARD-PM-15: root placement rewrites the shared root file with each run's rendering
    Given the workspace is initialized with test data from "e2e/uc_ard_3_two_envs"
    And the config parameter "app_reg_defs_placement" is set to root
    And environment is "test-cluster/env-a"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the workspace file "appdefs/variant.yml" contains "environmentName: env-a"
    When environment is "test-cluster/env-b"
    And the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the workspace file "appdefs/variant.yml" contains "environmentName: env-b"
    And the environment "test-cluster/env-a" "AppDefs" folder does not exist
    And the environment "test-cluster/env-b" "AppDefs" folder does not exist

  Scenario: ARD-PM-16: dual placement keeps each environment's own rendering and rewrites the root file
    Given the workspace is initialized with test data from "e2e/uc_ard_3_two_envs"
    And the config parameter "app_reg_defs_placement" is set to dual
    And environment is "test-cluster/env-a"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    When environment is "test-cluster/env-b"
    And the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the workspace file "appdefs/variant.yml" contains "environmentName: env-b"
    And the workspace file "environments/test-cluster/env-a/AppDefs/variant.yml" contains "environmentName: env-a"
    And the workspace file "environments/test-cluster/env-b/AppDefs/variant.yml" contains "environmentName: env-b"

  # ── Switching from root to env placement requires every environment rebuilt ───

  Scenario: ARD-PM-17: switching from root to env removes the root definitions before the other environment is rebuilt
    Given the workspace is initialized with test data from "e2e/uc_ard_3_two_envs"
    And the config parameter "app_reg_defs_placement" is set to root
    And environment is "test-cluster/env-a"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the workspace file "appdefs/variant.yml" contains "environmentName: env-a"
    When the config parameter "app_reg_defs_placement" is changed to "env"
    And the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the root "appdefs" folder does not exist
    And the root "regdefs" folder does not exist
    And the workspace file "environments/test-cluster/env-a/AppDefs/variant.yml" contains "environmentName: env-a"
    And the environment "test-cluster/env-b" "AppDefs" folder does not exist
    When environment is "test-cluster/env-b"
    And the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the workspace file "environments/test-cluster/env-b/AppDefs/variant.yml" contains "environmentName: env-b"

  # ── Definition overrides follow the placement mode ───────────────────────────

  Scenario: ARD-PM-18: root placement applies definition overrides to the repository root
    Given the workspace is initialized with test data from "e2e/uc_ard_4_override"
    And the config parameter "app_reg_defs_placement" is set to root
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the workspace file "appdefs/app1.yml" contains "artifactId: overridden-artifact"
    And the workspace file "regdefs/default-registry.yml" contains "targetRelease: override-release"
    And the environment "test-cluster/test-env" "AppDefs" folder does not exist
    And the environment "test-cluster/test-env" "RegDefs" folder does not exist

  Scenario: ARD-PM-19: env placement applies definition overrides to the per-environment folders
    Given the workspace is initialized with test data from "e2e/uc_ard_4_override"
    And the config parameter "app_reg_defs_placement" is set to env
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the workspace file "environments/test-cluster/test-env/AppDefs/app1.yml" contains "artifactId: overridden-artifact"
    And the workspace file "environments/test-cluster/test-env/RegDefs/default-registry.yml" contains "targetRelease: override-release"
    And the root "appdefs" folder does not exist
    And the root "regdefs" folder does not exist

  Scenario: ARD-PM-20: dual placement applies definition overrides to both locations
    Given the workspace is initialized with test data from "e2e/uc_ard_4_override"
    And the config parameter "app_reg_defs_placement" is set to dual
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the workspace file "appdefs/app1.yml" contains "artifactId: overridden-artifact"
    And the workspace file "regdefs/default-registry.yml" contains "targetRelease: override-release"
    And the workspace file "environments/test-cluster/test-env/AppDefs/app1.yml" contains "artifactId: overridden-artifact"
    And the workspace file "environments/test-cluster/test-env/RegDefs/default-registry.yml" contains "targetRelease: override-release"

  Scenario: ARD-PM-21: a definition override with no rendered counterpart is added as a new definition
    Given the workspace is initialized with test data from "e2e/uc_ard_5_new_override"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the root "appdefs" folder contains exactly the files "app1.yml,app3.yml,crm.yml,extra-app.yml"
    And the root "regdefs" folder contains exactly the files "default-registry.yml,off-site-registry-X.yml,extra-registry.yml"
    And the workspace file "appdefs/extra-app.yml" contains "artifactId: extra-artifact"
    And the workspace file "regdefs/extra-registry.yml" contains "name: extra-registry"
