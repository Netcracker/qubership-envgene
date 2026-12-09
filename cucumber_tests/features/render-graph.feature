Feature: Render graph - one build per object in a pipeline run
  As an EnvGene pipeline orchestrator
  I want every step of one run to take BG Domain, Composite Structure, Cloud and Namespace from one place
  So that an object is rendered once and the env instance stays the same as before

  # DRAFT for docs/dev/designs/render-graph-poc.md. Not bound to step definitions yet.
  # Fixtures in <angle brackets> do not exist yet. Steps marked NEW STEP NEEDED have no step definition.
  # Rule: a template that does not use current_env.solution_structure is rendered once per run.
  # A Namespace or Cloud whose template uses it is rendered in full after the deploy plan.

  # ── Output is unchanged ──────────────────────────────────────────────────────

  # why: UC-RG-1 GITLAB_DEPLOY DEPLOY, no template uses solution_structure - env instance is unchanged
  Scenario: UC-RG-1 - deploy reuses the Namespaces of the namespace map and writes the same env instance
    Given the workspace is initialized with test data from "e2e/uc_deploy"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0"
    And the environment AppDefs and RegDefs paths are resolved for the deploy
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the environment instance "test-cluster/test-env" matches the reference "<ref-uc-rg-1>"
    And the deploy plan contains an entry for namespace "test-env-core" with version "app1:1.0"

  # why: UC-RG-2 a Namespace template uses solution_structure - the value of the deploy plan reaches the file
  Scenario: UC-RG-2 - a Namespace that uses solution_structure gets the Namespace name of the deploy plan
    Given the workspace is initialized with test data from "<e2e/uc_rg_ns_solution_structure>"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0"
    And the environment AppDefs and RegDefs paths are resolved for the deploy
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the environment instance "test-cluster/test-env" matches the reference "<ref-uc-rg-2>"

  # why: UC-RG-3 the Cloud template uses solution_structure - the value of the deploy plan reaches cloud.yml
  Scenario: UC-RG-3 - a Cloud that uses solution_structure gets the Namespace name of the deploy plan
    Given the workspace is initialized with test data from "<e2e/uc_rg_cloud_solution_structure>"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0"
    And the environment AppDefs and RegDefs paths are resolved for the deploy
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the environment instance "test-cluster/test-env" matches the reference "<ref-uc-rg-3>"

  # why: UC-RG-4 LEGACY flow - the namespace map is built by migrate_sd_to_deploy_plan, not by deploy_postfix_namespace_map
  Scenario: UC-RG-4 - a legacy SD-driven run writes the same env instance
    Given the workspace is initialized with test data from "e2e/uc_deploy_legacy_sd"
    And the pipeline parameter "ENV_BUILDER" is set to "true"
    And the pipeline parameter "GENERATE_EFFECTIVE_SET" is set to "true"
    And the pipeline parameter "SD_DATA" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0"
    And the environment AppDefs and RegDefs paths are resolved for the deploy
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the pipeline step "deploy_postfix_namespace_map" has status "SKIPPED"
    And the environment instance "test-cluster/test-env" matches the reference "<ref-uc-rg-4>"

  # why: UC-RG-5 ENV_BUILDER alone - env_build is the only step that needs Cloud and Namespace
  Scenario: UC-RG-5 - an env build without a Solution Descriptor writes the same env instance
    Given the workspace is initialized with test data from "e2e/uc_deploy_legacy_sd"
    And the pipeline parameter "ENV_BUILDER" is set to "true"
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the environment instance "test-cluster/test-env" matches the reference "<ref-uc-rg-5>"

  # why: UC-RG-6 Blue-Green deploy - BG Domain is built once and both sides get their Namespace
  Scenario: UC-RG-6 - a Blue-Green deploy writes the same env instance
    Given the workspace is initialized with test data from "e2e/uc_bgd_deploy"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to "<the value of the existing Sub-flow 3 scenario>"
    And the environment AppDefs and RegDefs paths are resolved for the deploy
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the environment instance "<cluster>/<env>" matches the reference "<ref-uc-rg-6>"

  # ── Composite Structure ──────────────────────────────────────────────────────

  # why: UC-RG-7 Template Descriptor with composite_structure - the object is written
  Scenario: UC-RG-7 - a Template Descriptor with composite_structure gives a Composite Structure
    Given the workspace is initialized with test data from "<e2e/uc_rg_composite>"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0"
    And the environment AppDefs and RegDefs paths are resolved for the deploy
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the environment instance "test-cluster/test-env" matches the reference "<ref-uc-rg-7>"

  # why: UC-RG-8 Template Descriptor without composite_structure - no object, sibling of UC-RG-7
  Scenario: UC-RG-8 - a Template Descriptor without composite_structure gives no Composite Structure
    Given the workspace is initialized with test data from "e2e/uc_deploy"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0"
    And the environment AppDefs and RegDefs paths are resolved for the deploy
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the pipeline log contains "Composite Structure not found. composite_topology={}"
    And the environment instance file "composite_structure.yml" does not exist   # NEW STEP NEEDED

  # why: UC-RG-9 invalid Composite Structure - the run fails at the first step that needs the shared chain
  Scenario: UC-RG-9 - an invalid Composite Structure fails the run before env_build
    Given the workspace is initialized with test data from "<e2e/uc_rg_composite_invalid>"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0"
    And the environment AppDefs and RegDefs paths are resolved for the deploy
    When the unified pipeline orchestrator runs
    Then the orchestrator fails
    And the pipeline step "appregdef_render" has status "SUCCESS"
    And the pipeline step "<first step that requests a Namespace or Cloud>" has status "FAILED"

  # ── One build per object ─────────────────────────────────────────────────────
  # Stub group: the suite has no step that counts log lines.

  # why: UC-RG-10 no template uses solution_structure - each Namespace is rendered once per run
  Scenario: UC-RG-10 - a Namespace that does not use solution_structure is rendered once
    Given the workspace is initialized with test data from "e2e/uc_deploy"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0"
    And the environment AppDefs and RegDefs paths are resolved for the deploy
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the pipeline log contains "Generate Namespace yaml for core" exactly 1 time   # NEW STEP NEEDED

  # why: UC-RG-11 one Namespace uses solution_structure - it is postponed and still rendered once
  Scenario: UC-RG-11 - a Namespace that uses solution_structure is rendered in full once, after the deploy plan
    Given the workspace is initialized with test data from "<e2e/uc_rg_ns_solution_structure>"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0"
    And the environment AppDefs and RegDefs paths are resolved for the deploy
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the pipeline log contains "Generate Namespace yaml for <postfix that uses solution_structure>" exactly 1 time   # NEW STEP NEEDED
    And the pipeline log contains "Generate Namespace yaml for <postfix that does not use it>" exactly 1 time            # NEW STEP NEEDED
    And the deploy plan contains an entry for namespace "test-env-core" with version "app1:1.0"

  # why: UC-RG-13 name stands below the first use of solution_structure - the run still builds the namespace map
  Scenario: UC-RG-13 - a Namespace whose name stands below solution_structure is rendered twice with a warning
    Given the workspace is initialized with test data from "<e2e/uc_rg_ns_name_solution_structure>"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to a Solution Descriptor with deployPostfix "core" for "app1:1.0"
    And the environment AppDefs and RegDefs paths are resolved for the deploy
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the pipeline log contains "uses solution_structure before 'name', rendered twice"
    And the environment instance "test-cluster/test-env" matches the reference "<ref-uc-rg-13>"

  # why: UC-RG-12 BG Domain is never rebuilt
  Scenario: UC-RG-12 - BG Domain is rendered once in a Blue-Green deploy
    Given the workspace is initialized with test data from "e2e/uc_bgd_deploy"
    And the pipeline parameter "PIPELINE_TYPE" is set to "GITLAB_DEPLOY"
    And the pipeline parameter "OPERATION_TYPE" is set to "DEPLOY"
    And the pipeline parameter "APPLICATION_VERSIONS" is set to "<the value of the existing Sub-flow 3 scenario>"
    And the environment AppDefs and RegDefs paths are resolved for the deploy
    When the unified pipeline orchestrator runs
    Then the orchestrator completes successfully
    And the pipeline log contains "Generate bg domain yaml for" exactly 1 time   # NEW STEP NEEDED
