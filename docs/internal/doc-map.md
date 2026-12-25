# EnvGene: documentation map

The map of the documentation of this repository: which documents exist, how the `docs/` folders are laid out,
and which documents describe each code folder. The `envgene-documentation` skill reads this map before it
updates the docs, checks the map against the tree on every run, and updates only the entries that diverged.

The customer index is [docs/public/README.md](/docs/public/README.md), and the internal index is
[docs/internal/README.md](/docs/internal/README.md). This map does not replace them.

- [How the map is kept](#how-the-map-is-kept)
- [Project layout](#project-layout)
- [Code to documentation](#code-to-documentation)
- [Navigation](#navigation)

## How the map is kept

The map is current when all of these hold:

- Every path in [Code to documentation](#code-to-documentation) exists. A file under a folder entry is a path
  relative to that folder.
- Every code folder at the top of `scripts/`, `modules/`, and the repository root is listed in
  [Code to documentation](#code-to-documentation).
- Every file that `git ls-files 'docs/*.md'` lists is in [Navigation](#navigation), and every link in
  [Navigation](#navigation) resolves.

An entry that fails a check is rebuilt from the tree. A new code folder gets its documents by a search of
`docs/` for the identifiers of that folder: its module, script, and parameter names. A code folder with no
document is listed with `none found`, and that is a finding to report.

## Project layout

```text
docs/
├── *.md                     # reference: objects, configs, pipelines, parameters, macros, glossary
├── public/README.md         # customer index
├── internal/                # internal index and this map
├── features/                # what a feature does and when it applies
├── how-to/                  # one task end to end
├── tutorials/               # a guided lesson on one flow
├── use-cases/               # a scenario the product satisfies, with its steps
├── samples/                 # copyable repository samples
├── examples/                # sample objects that documents embed
├── images/                  # images that documents embed
├── data/                    # sources of the embedded images
├── technical-design/        # how the instance pipeline and its steps work
├── adr/                     # why a design decision was taken
├── analysis/                # investigations and specifications in progress
├── dev/                     # build and release internals, designs in progress
└── test-cases/              # behaviour a manual or an end-to-end run checks
```

## Code to documentation

Each entry names a code folder or file, then the documents that describe it. The first document is the
primary one. A shared helper is mapped by its callers first: find the feature that uses it.

Pipeline steps, `scripts/`:

- `scripts/bg_manage/` - `docs/features/blue-green-deployment.md`,
  `docs/technical-design/instance-pipeline/steps/warmup.md`,
  `docs/technical-design/instance-pipeline/steps/change-bg-state.md`,
  `docs/technical-design/instance-pipeline/sub-flows/bgd.md`, `docs/how-to/blue-green-deployment-configure.md`,
  `docs/how-to/blue-green-deployment-deploy-operations.md`, `docs/use-cases/blue-green-deployment.md`
- `scripts/build_env/` - `docs/technical-design/instance-pipeline/steps/env-build.md`,
  `docs/features/environment-instance-generation.md`
  - `appregdef_render.py` - `docs/technical-design/instance-pipeline/steps/appregdef-render.md`,
    `docs/features/app-reg-defs.md`
  - `create_credentials.py` - `docs/features/credential-processing.md`, `docs/how-to/configure-local-credentials.md`,
    `docs/credential-value-policy.md`, `docs/dev/designs/credential-processing-mode-detection.md`
  - `env_specific_overrides.py` - `docs/how-to/environment-specific-parameters.md`,
    `docs/features/template-override.md`
  - `env_template/set_template_version.py` -
    `docs/technical-design/instance-pipeline/steps/set-template-version.md`,
    `docs/how-to/update-template-version.md`
  - `namespace_render.py` - `docs/technical-design/instance-pipeline/steps/deploy-postfix-namespace-map.md`
  - `resource_profiles.py` - `docs/features/resource-profile.md`, `docs/features/resource-profile-cache.md`
- `scripts/build_template/` - none found. It holds the sample build files of a template artifact.
- `scripts/cloud_passport/` - `docs/features/cloud-passport-processing.md`,
  `docs/technical-design/instance-pipeline/steps/get-passport.md`, `docs/use-cases/cloud-passport.md`,
  `docs/use-cases/cloud-passport-discovery.md`, `docs/use-cases/cmdb-import.md`
- `scripts/creds_rotation/` - `docs/features/cred-rotation.md`,
  `docs/technical-design/instance-pipeline/steps/credential-rotation.md`, `docs/use-cases/credential-rotation.md`
- `scripts/deployment_plan/` - `docs/technical-design/instance-pipeline/steps/process-deployment-plan.md`
- `scripts/effective_set/` - `docs/features/effective-set-generation.md`,
  `docs/technical-design/instance-pipeline/steps/generate-effective-set.md`, `docs/features/calculator-cli.md`,
  `docs/features/clean.md`, `docs/technical-design/instance-pipeline/sub-flows/clean.md`
  - `dd_downloading.py` - `docs/features/artifact-resolution.md`
  - `generate_sboms.py` - `docs/features/sbom-generation.md`
  - `sboms_retention_policy.py` - `docs/features/sbom-retention.md`
- `scripts/git_commit/` - `docs/envgene-pipelines.md`
- `scripts/inventory/` - `docs/features/env-inventory-generation.md`, `docs/how-to/create-environment-inventory.md`
- `scripts/pipeline/` - `docs/envgene-pipelines.md`, `docs/instance-pipeline-parameters.md`,
  `docs/technical-design/instance-pipeline/flow.md`
  - `metrics_collector_activity.py`, `metrics_collector_cli.py` - `docs/features/metrics-collector-events.md`,
    `docs/technical-design/metrics-collector-activity.md`
  - `resolve_env_names.py` - `docs/features/auto-env-name-derivation.md`
- `scripts/publish_artifacts/` - `docs/features/troubleshooting-artifacts.md`, `docs/envgene-configs.md`,
  `docs/instance-pipeline-parameters.md`
- `scripts/regdefv2_adapter/` - `docs/technical-design/instance-pipeline/steps/regdefv2-adapter.md`
- `scripts/sd/` - `docs/features/sd-processing.md`, `docs/use-cases/sd-processing.md`
- `scripts/utils/`
  - `handle_certs.py` - `docs/features/system-certificate.md`,
    `docs/technical-design/instance-pipeline/steps/cert-apply.md`
  - `run_effective_set_cli.sh` - `docs/features/calculator-cli.md`
  - `sparse_checkout.py` - `docs/technical-design/instance-pipeline/steps/preprocess.md`
- `scripts/tests/` - no document needed

Python packages, `modules/`:

- `modules/artifact-searcher/` - `docs/features/artifact-resolution.md`,
  `docs/technical-design/instance-pipeline/steps/regdefv2-adapter.md`
- `modules/dpg/` - `docs/technical-design/instance-pipeline/steps/process-deployment-plan.md`,
  `docs/technical-design/instance-pipeline/steps/warmup.md`, `docs/features/effective-set-generation.md`
- `modules/envgene/` - the feature that uses the changed helper, then `docs/envgene-objects.md`,
  `docs/envgene-configs.md`
- `modules/envgene-shared/` - the feature that uses the changed helper
  - `envgene_shared/crypto/` - `docs/features/credential-encryption.md`, `docs/how-to/credential-encryption.md`,
    `docs/features/external-creds.md`, `docs/how-to/configure-secret-store.md`,
    `docs/how-to/configure-external-credentials.md`, `docs/dev/designs/cred-store.md`
- `modules/external-cred-provision/` - `docs/features/external-creds-provisioning-cli.md`,
  `docs/how-to/configure-external-credentials.md`, `docs/dev/external-cred-provision-pypi-publish-workflow.md`
- `modules/sbom_generator/` - `docs/features/sbom-generation.md`, `docs/features/sbom.md`

Repository root:

- `schemas/` - `docs/envgene-objects.md`, `docs/envgene-configs.md`, and every document that lists the fields of
  the changed object
- `build_effective_set_generator/` - `docs/features/calculator-cli.md`, `docs/features/effective-set-generation.md`,
  `docs/features/macro-resolution.md`, `docs/features/clean.md`, `docs/technical-design/instance-pipeline/sub-flows/clean.md`
- `build_envgene/` - `docs/dev/docker-build-workflow.md`, `docs/dev/artifact-naming.md`
- `cucumber_tests/` - `docs/test-cases/`
- `gsf_packages/` - `docs/how-to/envgene-maitanance.md`, `docs/use-cases/gsf-repository-maintenance.md`,
  `docs/use-cases/gsf-cicd-variable-provisioning.md`
- `github_workflows/` - `github_workflows/instance-repo-pipeline/.github/README.md`, `docs/envgene-pipelines.md`
- `.github/` - `docs/dev/docker-build-workflow.md`, `docs/dev/sync-github-workflow.md`,
  `docs/dev/sync-github-folder-workflow.md`
- `supplementary-tools/` - the `README.md` of each tool: `supplementary-tools/envgene-linter/README.md` with
  `supplementary-tools/envgene-linter/docs/`, `supplementary-tools/envgene-local/README.md`,
  `supplementary-tools/es-compare/README.md`, `supplementary-tools/helm-param-catalog/README.md`
- `examples/` - `examples/external-bdd/README.md`
- `devtools/` - `devtools/readme.md`
- `.apm/` - `docs/internal/README.md`
- `dependencies/`, `test_data/`, `openspec/`, `.claude/`, `.qubership/` - no document needed

## Navigation

Every documentation file of this repository, by folder, with its title.

### `docs/`

- [configuration-standard.md](/docs/configuration-standard.md) - EnvGene Configuration Standard
- [credential-value-policy.md](/docs/credential-value-policy.md) - Credential value policy
- [deployment-architecture.md](/docs/deployment-architecture.md) - Deployment architecture
- [discovery-pipeline-parameters.md](/docs/discovery-pipeline-parameters.md) - Discovery Pipeline Parameters
- [e2e-parameters.md](/docs/e2e-parameters.md) - EnvGene `e2eParameters`
- [envgene-configs.md](/docs/envgene-configs.md) - EnvGene Configuration
- [envgene-objects.md](/docs/envgene-objects.md) - EnvGene Objects
- [envgene-pipelines.md](/docs/envgene-pipelines.md) - EnvGene Pipelines
- [envgene-repository-variables.md](/docs/envgene-repository-variables.md) - EnvGene Repository Variables
- [glossary.md](/docs/glossary.md) - Glossary
- [instance-pipeline-parameters.md](/docs/instance-pipeline-parameters.md) - Instance Pipeline Parameters
- [template-macros.md](/docs/template-macros.md) - Template Macros
- [template-pipeline-parameters.md](/docs/template-pipeline-parameters.md) - Template Pipeline Parameters

### `docs/adr/`

- [0001-adapt-registry-auth-from-e2e-parameters.md](/docs/adr/0001-adapt-registry-auth-from-e2e-parameters.md) - ADR-0001: Adapt registry auth parameters into per-downloader auth for EnvGene
- [0002-save-work-directory-as-troubleshooting-artifact.md](/docs/adr/0002-save-work-directory-as-troubleshooting-artifact.md) - ADR-0002: Save the pipeline work directory as a troubleshooting artifact
- [0003-derive-sbom-component-identity-from-dd-only.md](/docs/adr/0003-derive-sbom-component-identity-from-dd-only.md) - ADR-0003: Derive Application SBOM component identity from the DD only
- [0004-gate-external-credential-provisioning.md](/docs/adr/0004-gate-external-credential-provisioning.md) - ADR-0004: Gate external credential provisioning with a pipeline parameter
- [0005-decompose-custom-params-deployment-overrides.md](/docs/adr/0005-decompose-custom-params-deployment-overrides.md) - ADR-0005: Decompose custom_params deployment overrides into global and per-service
- [0006-resource-profile-baseline-override-resolution.md](/docs/adr/0006-resource-profile-baseline-override-resolution.md) - ADR-0006: Resolve resource profile baseline and override by signal-gated side selection
- [0007-decompose-custom-params-into-per-service-structure.md](/docs/adr/0007-decompose-custom-params-into-per-service-structure.md) - ADR-0007: Decompose custom params into the per-service deployment structure
- [0008-clean-reused-node-working-tree-at-checkout-start.md](/docs/adr/0008-clean-reused-node-working-tree-at-checkout-start.md) - ADR-0008: Clean the reused node working tree at checkout start
- [0009-share-one-environment-template-across-local-and-external-instance-repositories.md](/docs/adr/0009-share-one-environment-template-across-local-and-external-instance-repositories.md) - ADR-0009: Share one Environment Template across local and external instance repositories
- [0010-download-app-chart-for-sbom-generation.md](/docs/adr/0010-download-app-chart-for-sbom-generation.md) - ADR-0010: Download the app chart for SBOM generation instead of the DD ZIP
- [0011-generate-cleanup-context-only-in-no-cmdb-v1.md](/docs/adr/0011-generate-cleanup-context-only-in-no-cmdb-v1.md) - ADR-0011: Generate the cleanup context only in No-CMDB v1
- [0012-select-artifact-coordinate-source.md](/docs/adr/0012-select-artifact-coordinate-source.md) - ADR-0012: Select the source of truth for application artifact coordinates
- [0013-select-resource-profile-baseline-per-application-at-deployment.md](/docs/adr/0013-select-resource-profile-baseline-per-application-at-deployment.md) - ADR-0013: Select the resource profile baseline per application at deployment
- [0014-source-application-sbom-from-dd-and-chart.md](/docs/adr/0014-source-application-sbom-from-dd-and-chart.md) - ADR-0014: Source the application SBOM from the DD and the application chart
- [0015-write-service-map-once-in-compact-deploy-descriptor.md](/docs/adr/0015-write-service-map-once-in-compact-deploy-descriptor.md) - ADR-0015: Write the service map once in a compact deploy descriptor

### `docs/analysis/`

- [amv2-to-dd-transformation.md](/docs/analysis/amv2-to-dd-transformation.md) - AMv2 to DD Transformation
- [application-manifest-build-cli.md](/docs/analysis/application-manifest-build-cli.md) - Application Manifest Build CLI
- [application-manifest-v2-specification.md](/docs/analysis/application-manifest-v2-specification.md) - Application Manifest v2 Specification
- [cleanup-app-parameters.md](/docs/analysis/cleanup-app-parameters.md) - Cleanup application parameters
- [dd-to-amv2-transformation.md](/docs/analysis/dd-to-amv2-transformation.md) - DD to AMv2 Transformation
- [documentation-gaps-analysis.md](/docs/analysis/documentation-gaps-analysis.md) - EnvGene Documentation Gaps Analysis (Diátaxis Framework)
- [environments-structure.md](/docs/analysis/environments-structure.md) - Environments Structure
- [regdef-v2-extensions.md](/docs/analysis/regdef-v2-extensions.md) - RegDef v2 extensions

### `docs/analysis/modern-toolset/`

- [flow.md](/docs/analysis/modern-toolset/flow.md) - Modern toolset flow

### `docs/data/`

- [README.md](/docs/data/README.md) - EnvGene: documentation sources

### `docs/dev/`

- [artifact-naming.md](/docs/dev/artifact-naming.md) - EnvGene Artifacts Naming Conventions
- [creating-cr.md](/docs/dev/creating-cr.md) - Creating a change request issue
- [docker-build-workflow.md](/docs/dev/docker-build-workflow.md) - On-Commit Build Workflow Documentation
- [external-cred-provision-pypi-publish-workflow.md](/docs/dev/external-cred-provision-pypi-publish-workflow.md) - External Credentials CLI PyPI publish workflow
- [global-pre-commit-hooks.md](/docs/dev/global-pre-commit-hooks.md) - Global pre-commit hooks
- [new_debug_approach.md](/docs/dev/new_debug_approach.md) - New approach for testing changes in instance repository
- [sync-github-folder-workflow.md](/docs/dev/sync-github-folder-workflow.md) - GitHub Folder Sync Workflow
- [sync-github-workflow.md](/docs/dev/sync-github-workflow.md) - Sync .github Folder Workflow
- [unify-logging.md](/docs/dev/unify-logging.md) - Unified Logging

### `docs/dev/designs/`

- [credential-processing-mode-detection.md](/docs/dev/designs/credential-processing-mode-detection.md) - Credential processing: mode detection and external credentials
- [cred-store.md](/docs/dev/designs/cred-store.md) - Cred store
- [current-env-instance-store.md](/docs/dev/designs/current-env-instance-store.md) - Current env instance store
- [schema-migration-and-validation.md](/docs/dev/designs/schema-migration-and-validation.md) - Schema migration and validation

### `docs/features/`

- [app-reg-defs.md](/docs/features/app-reg-defs.md) - Application and Registry Definition
- [artifact-resolution.md](/docs/features/artifact-resolution.md) - Artifact resolution
- [auto-env-name-derivation.md](/docs/features/auto-env-name-derivation.md) - Automatic Environment Name Derivation
- [blue-green-deployment.md](/docs/features/blue-green-deployment.md) - Blue-Green Deployment
- [calculator-cli.md](/docs/features/calculator-cli.md) - Calculator CLI
- [clean.md](/docs/features/clean.md) - Cleanup
- [cloud-passport-processing.md](/docs/features/cloud-passport-processing.md) - Cloud Passport processing
- [credential-encryption.md](/docs/features/credential-encryption.md) - Credential encryption
- [credential-processing.md](/docs/features/credential-processing.md) - Credential processing
- [cred-rotation.md](/docs/features/cred-rotation.md) - Credential Rotation
- [effective-set-generation.md](/docs/features/effective-set-generation.md) - Effective Set Generation
- [env-inventory-generation.md](/docs/features/env-inventory-generation.md) - Environment Inventory Generation
- [environment-instance-generation.md](/docs/features/environment-instance-generation.md) - Environment Instance Generation
- [external-creds.md](/docs/features/external-creds.md) - External Credentials Management
- [external-creds-provisioning-cli.md](/docs/features/external-creds-provisioning-cli.md) - External Credentials provisioning CLI
- [macro-resolution.md](/docs/features/macro-resolution.md) - Macro resolution and parameter interpolation
- [metrics-collector-events.md](/docs/features/metrics-collector-events.md) - Metrics Collector events
- [README.md](/docs/features/README.md) - Features Documentation
- [resource-profile.md](/docs/features/resource-profile.md) - Resource profiles
- [resource-profile-cache.md](/docs/features/resource-profile-cache.md) - Resource profile cache
- [sbom.md](/docs/features/sbom.md) - SBOM
- [sbom-generation.md](/docs/features/sbom-generation.md) - SBOM Generation
- [sbom-retention.md](/docs/features/sbom-retention.md) - SBOM Retention
- [sd-processing.md](/docs/features/sd-processing.md) - Solution Descriptor Processing
- [system-certificate.md](/docs/features/system-certificate.md) - System certificate configuration
- [template-composition.md](/docs/features/template-composition.md) - Template Composition
- [template-override.md](/docs/features/template-override.md) - Template Override
- [troubleshooting-artifacts.md](/docs/features/troubleshooting-artifacts.md) - Troubleshooting artifacts

### `docs/how-to/`

- [app-reg-defs-add-to-template.md](/docs/how-to/app-reg-defs-add-to-template.md) - Add Application or Registry Definitions to the template repository
- [app-reg-defs-add-without-template.md](/docs/how-to/app-reg-defs-add-without-template.md) - Add an Application or Registry Definition without a template
- [blue-green-deployment-configure.md](/docs/how-to/blue-green-deployment-configure.md) - Configure Blue-Green Deployment
- [blue-green-deployment-deploy-operations.md](/docs/how-to/blue-green-deployment-deploy-operations.md) - Blue-Green Deployment deploy operations
- [configure-cloud-artifact-registries.md](/docs/how-to/configure-cloud-artifact-registries.md) - Configuring cloud artifact registries for AWS and GCP
- [configure-external-credentials.md](/docs/how-to/configure-external-credentials.md) - Configure external Credentials
- [configure-local-credentials.md](/docs/how-to/configure-local-credentials.md) - Configure local Credentials
- [configure-ns-names-for-sites.md](/docs/how-to/configure-ns-names-for-sites.md) - How to Configure Different Namespace Names for Different Sites
- [configure-resource-profiles.md](/docs/how-to/configure-resource-profiles.md) - Configure resource profiles
- [configure-secret-store.md](/docs/how-to/configure-secret-store.md) - Configure a Secret Store
- [configure-system-certificates.md](/docs/how-to/configure-system-certificates.md) - Configure system certificates
- [create-cluster.md](/docs/how-to/create-cluster.md) - Cluster Creation Guide
- [create-environment-inventory.md](/docs/how-to/create-environment-inventory.md) - Create an Environment Inventory
- [create-simple-template.md](/docs/how-to/create-simple-template.md) - Simple Template Creation Guide
- [credential-encryption.md](/docs/how-to/credential-encryption.md) - Credential Encryption
- [defining-complex-parameters-using-yaml-objects.md](/docs/how-to/defining-complex-parameters-using-yaml-objects.md) - Defining and Managing Complex Parameters in EnvGene Using YAML Objects
- [docker-registry-configuration.md](/docs/how-to/docker-registry-configuration.md) - Using Docker Registries in EnvGene GitHub Workflow
- [dot-notated-parameter-migration.md](/docs/how-to/dot-notated-parameter-migration.md) - Migrating Dot-Notation Parameters to Nested Object Format
- [enable-compact-deploy-descriptor.md](/docs/how-to/enable-compact-deploy-descriptor.md) - Enable the compact `deploy-descriptor.yaml` layout
- [envgene-maitanance.md](/docs/how-to/envgene-maitanance.md) - Environment Instance Repository Installation Guide
- [environment-specific-parameters.md](/docs/how-to/environment-specific-parameters.md) - How to Override Template Parameters for Environment or Group of Environments
- [generate-effective-set.md](/docs/how-to/generate-effective-set.md) - How to Generate an Effective Set
- [how-to-configure-dcl-parameters-in-envgene.md](/docs/how-to/how-to-configure-dcl-parameters-in-envgene.md) - How to configure DCL parameters in EnvGene
- [migrate-instance-repository-to-external-credentials.md](/docs/how-to/migrate-instance-repository-to-external-credentials.md) - Migrate an instance repository to external Credentials
- [migrate-template-repository-to-external-credentials.md](/docs/how-to/migrate-template-repository-to-external-credentials.md) - Migrate a template repository to external Credentials
- [sbom-storage-migration.md](/docs/how-to/sbom-storage-migration.md) - Migrate SBOM Storage to Per-Application Layout
- [split-cloud-passport-for-business-and-infra.md](/docs/how-to/split-cloud-passport-for-business-and-infra.md) - Split a Cloud Passport for business and infra environments
- [update-template-version.md](/docs/how-to/update-template-version.md) - Template Version Update Guide

### `docs/internal/`

- [doc-map.md](/docs/internal/doc-map.md) - EnvGene: documentation map
- [README.md](/docs/internal/README.md) - EnvGene: internal documentation

### `docs/public/`

- [README.md](/docs/public/README.md) - EnvGene Documentation

### `docs/samples/`

- [README.md](/docs/samples/README.md) - EnvGene samples

### `docs/technical-design/`

- [metrics-collector-activity.md](/docs/technical-design/metrics-collector-activity.md) - `metrics_collector_activity`

### `docs/technical-design/instance-pipeline/`

- [flow.md](/docs/technical-design/instance-pipeline/flow.md) - Modern toolset flow
- [README.md](/docs/technical-design/instance-pipeline/README.md) - Instance pipeline

### `docs/technical-design/instance-pipeline/steps/`

- [appregdef-render.md](/docs/technical-design/instance-pipeline/steps/appregdef-render.md) - `appregdef_render`
- [cert-apply.md](/docs/technical-design/instance-pipeline/steps/cert-apply.md) - `cert_apply`
- [change-bg-state.md](/docs/technical-design/instance-pipeline/steps/change-bg-state.md) - `change_bg_state`
- [credential-rotation.md](/docs/technical-design/instance-pipeline/steps/credential-rotation.md) - `credential_rotation`
- [deploy-postfix-namespace-map.md](/docs/technical-design/instance-pipeline/steps/deploy-postfix-namespace-map.md) - `deploy_postfix_namespace_map`
- [env-build.md](/docs/technical-design/instance-pipeline/steps/env-build.md) - `env_build`
- [generate-effective-set.md](/docs/technical-design/instance-pipeline/steps/generate-effective-set.md) - `generate_effective_set`
- [get-passport.md](/docs/technical-design/instance-pipeline/steps/get-passport.md) - `get_passport`
- [preprocess.md](/docs/technical-design/instance-pipeline/steps/preprocess.md) - `preprocess`
- [process-deployment-plan.md](/docs/technical-design/instance-pipeline/steps/process-deployment-plan.md) - `process_deployment_plan`
- [regdefv2-adapter.md](/docs/technical-design/instance-pipeline/steps/regdefv2-adapter.md) - `regdefv2_adapter`
- [set-template-version.md](/docs/technical-design/instance-pipeline/steps/set-template-version.md) - `set_template_version`
- [warmup.md](/docs/technical-design/instance-pipeline/steps/warmup.md) - `warmup`

### `docs/technical-design/instance-pipeline/sub-flows/`

- [bgd.md](/docs/technical-design/instance-pipeline/sub-flows/bgd.md) - BGD sub-flows
- [clean.md](/docs/technical-design/instance-pipeline/sub-flows/clean.md) - CLEAN sub-flows
- [deploy.md](/docs/technical-design/instance-pipeline/sub-flows/deploy.md) - Deploy sub-flows
- [management-operations.md](/docs/technical-design/instance-pipeline/sub-flows/management-operations.md) - Management operations

### `docs/test-cases/`

- [auto-environment-name.md](/docs/test-cases/auto-environment-name.md) - Automatic Environment Name Derivation Test Cases
- [cluster-endpoint-topology-context.md](/docs/test-cases/cluster-endpoint-topology-context.md) - Cluster Endpoint Information in Topology Context Test Cases
- [credential-encryption-pre-hook.md](/docs/test-cases/credential-encryption-pre-hook.md) - Credential Files Encryption Using Git Commit Hook - Test Cases
- [cred-rotation.md](/docs/test-cases/cred-rotation.md) - Credential Rotation Test Cases
- [cred-store.md](/docs/test-cases/cred-store.md) - Cred store test cases
- [README.md](/docs/test-cases/README.md) - Testing Approach
- [sd-processing.md](/docs/test-cases/sd-processing.md) - SD Processing Test Cases
- [template-macros.md](/docs/test-cases/template-macros.md) - Template Macros Test Cases
- [template-override.md](/docs/test-cases/template-override.md) - Template Override Test Cases

### `docs/tutorials/`

- [effective-set.md](/docs/tutorials/effective-set.md) - Tutorial: Understanding the Effective Set
- [envgene-null-value.md](/docs/tutorials/envgene-null-value.md) - Working with envgeneNullValue
- [resource-profiles.md](/docs/tutorials/resource-profiles.md) - Tutorial: Managing Resource Profiles

### `docs/use-cases/`

- [app-reg-defs.md](/docs/use-cases/app-reg-defs.md) - Application & Registry Definitions use cases
- [artifact-downloading.md](/docs/use-cases/artifact-downloading.md) - Artifact Downloading Use Cases
- [auto-environment-name.md](/docs/use-cases/auto-environment-name.md) - Automatic Environment Name Derivation Use Cases
- [blue-green-deployment.md](/docs/use-cases/blue-green-deployment.md) - Blue-Green Deployment Use Cases
- [calculator-cli.md](/docs/use-cases/calculator-cli.md) - Calculator CLI Use Cases
- [cloud-passport.md](/docs/use-cases/cloud-passport.md) - Cloud Passport association: use cases
- [cloud-passport-discovery.md](/docs/use-cases/cloud-passport-discovery.md) - Cloud Passport discovery use cases
- [cmdb-import.md](/docs/use-cases/cmdb-import.md) - CMDB import use cases
- [credential-rotation.md](/docs/use-cases/credential-rotation.md) - Credential Rotation Use Cases
- [deployment-profile.md](/docs/use-cases/deployment-profile.md) - Deployment profile use cases
- [e2e-scenarios.md](/docs/use-cases/e2e-scenarios.md) - EnvGene end-to-end flows
- [envgene-null-value-validation.md](/docs/use-cases/envgene-null-value-validation.md) - envgeneNullValue validation use cases
- [environment-instance-generation.md](/docs/use-cases/environment-instance-generation.md) - Environment Instance Generation Use Cases
- [environment-inventory-generation.md](/docs/use-cases/environment-inventory-generation.md) - Environment Inventory Generation Use Cases
- [gsf-cicd-variable-provisioning.md](/docs/use-cases/gsf-cicd-variable-provisioning.md) - GSF CI/CD variable provisioning use cases
- [gsf-repository-maintenance.md](/docs/use-cases/gsf-repository-maintenance.md) - GSF Repository Maintenance Use Cases
- [README.md](/docs/use-cases/README.md) - Use Cases Documentation
- [registry-discovery.md](/docs/use-cases/registry-discovery.md) - Registry discovery use cases
- [resource-profiles.md](/docs/use-cases/resource-profiles.md) - Resource profile use cases
- [sbom-retention.md](/docs/use-cases/sbom-retention.md) - SBOM Retention Use Cases
- [sbom-storage-migration.md](/docs/use-cases/sbom-storage-migration.md) - SBOM Storage Migration Use Case
- [sd-processing.md](/docs/use-cases/sd-processing.md) - SD Processing Use Cases
- [system-certificate.md](/docs/use-cases/system-certificate.md) - System certificate use cases
- [template-inheritance.md](/docs/use-cases/template-inheritance.md) - Template Inheritance (Template Composition) Use Cases
- [template-version-update.md](/docs/use-cases/template-version-update.md) - Template Version Update Use Cases
