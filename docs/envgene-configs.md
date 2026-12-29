# EnvGene Configuration

- [EnvGene Configuration](#envgene-configuration)
  - [`env_definition.yml`](#env_definitionyml)
    - [File resolution for shared entities](#file-resolution-for-shared-entities)
      - [Shared template variables](#shared-template-variables)
      - [Parameter sets](#parameter-sets)
      - [Resource profiles](#resource-profiles)
      - [Cloud Passport](#cloud-passport)
      - [Shared credentials](#shared-credentials)
      - [Deployer configuration](#deployer-configuration)
  - [`config.yml`](#configyml)
  - [`integration.yml`](#integrationyml)
  - [`deployer.yml`](#deployeryml)
  - [`appregdef_config.yaml`](#appregdef_configyaml)
  - [Deprecated](#deprecated)
    - [`registry.yml`](#registryyml)

## `env_definition.yml`

Environment Inventory. The inventory file of a specific Environment. Contains the "recipe" for creating an Environment. Includes:

- Reference to the Environment Template artifact
- References to environment-specific parameters:
  - Cloud passport
  - Environment-specific parameter sets
  - Environment-specific resource profiles
  - Shared credentials
- Parameters for Environment Template rendering
- Configuration parameters

Mandatory for every Environment. Created and updated manually.

Located in the Instance repository at: `/environments/<cluster-name>/<env-name>/Inventory/env_definition.yml`
Pass the `<cluster-name>/<env-name>` to the [`ENV_NAMES`](/docs/instance-pipeline-parameters.md#env_names) input parameter when executing Environment operations

[`env_definition.yml` JSON Schema](/schemas/env-definition.schema.json)

```yaml
# Optional
# Free-form metadata map. Structure is not specified.
# NOT set manually by users and NOT processed by EnvGene.
# Used exclusively by Colly, which saves and reads these values for its own use cases.
metadata: hashmap
# Mandatory
inventory:
  # Optional
  # Name of the Environment, e.g. dev01
  # If not specified, it will be automatically derived from the parent folder name in the path:
  # /environments/<clusterName>/<environmentName>/Inventory/
  # This attribute's value is available for template rendering via the `current_env.name` variable
  environmentName: string
  # Optional
  # Name of the Tenant for the Environment
  # This attribute's value is available for template rendering via the `current_env.tenant` variable
  tenantName: string
  # Optional
  # Name of the Cloud for the Environment
  # This attribute's value is available for template rendering via the `current_env.cloud` variable
  cloudName: string
  # Optional
  # URL of the Cluster as specified in kubeconfig
  # Used for forming macros such as current_env.cluster.cloud_api_url
  clusterUrl: string
  # Optional
  # Reference to Cloud Passport
  # Recommended location: `/environments/<cluster-name>/cloud-passport/`
  # For the full search-path priority see "File resolution for shared entities -> Cloud Passport"
  cloudPassport: string
  # Optional
  # Reference to external CMDB system where the Environment Instance can be imported
  # Used by EnvGene extensions (not part of EnvGene Core) that implement integration with various
  # CMDB systems
  # Should be listed in configuration/deployer.yml
  deployer: string
  # Optional. Default value - `v1`
  # Version of the No-CMDB deployment architecture: `v1` or `v2`
  # Set manually by users. NOT processed by EnvGene Core
  # Read by DevOps toolset components to determine how the Environment is delivered and deployed
  # When set, takes precedence over `deployer`
  # See Deployment architecture: /docs/deployment-architecture.md
  noCmdbVersion: string
  # Optional
  # Environment description
  # This attribute's value is available for template rendering via the `current_env.description`
  # variable
  description: string
  # Optional
  # Environment owners
  # This attribute's value is available for template rendering via the `current_env.owners` variable
  owners: string
  # Optional
  config:
    # Optional. Default value - `false`
    # If `true`, during CMDB import credentials IDs will be updated using pattern:
    # <tenant-name>-<cloud-name>-<env-name>-<cred-id>
    updateCredIdsWithEnvName: boolean
    # Optional. Default value - `false`
    # If `true`, during CMDB import resource profile override names will be updated using pattern:
    # <tenant-name>-<cloud-name>-<env-name>-<RPO-name>
    updateRPOverrideNameWithEnvName: boolean
    # Optional. Default value - `true`
    # If `true`, environment-specific Resource Profile Overrides defined in
    # envTemplate.envSpecificResourceProfiles
    # are merged with Resource Profile Overrides from the Environment Template
    # If `false`, they completely replace the Environment Template's Resource Profile Overrides
    mergeEnvSpecificResourceProfiles: boolean
envTemplate:
  # Mandatory
  # Name of the template
  # Name should correspond to the name of template in the Environment Template artifact
  name: string
  # Mandatory
  # Template artifact in application:version notation
  # Renders all Environment Instance objects. For the origin and peer Namespaces of a BG Domain it
  # is
  # the fallback, used when bgNsArtifacts or that side is not specified
  artifact: string
  # Optional
  # Per-side template artifact overrides for the origin and peer Namespaces of a BG Domain
  # bgNsArtifacts and artifact are NOT mutually exclusive:
  # - When specified, bgNsArtifacts renders the origin and peer Namespaces and artifact renders
  # everything else
  # - When a side is not specified, that Namespace renders from artifact
  # The role of a Namespace (origin, peer, or controller) is determined through the BG Domain object
  bgNsArtifacts:
    # Optional
    # Template artifact in application:version notation for the origin namespace
    # When not specified, the origin Namespace renders from artifact
    origin: string
    # Optional
    # Template artifact in application:version notation for the peer namespace
    # When not specified, the peer Namespace renders from artifact
    peer: string
  # Optional
  # Additional variables that will be available during template rendering
  additionalTemplateVariables: hashmap
  # Optional
  # Array of filenames containing parameters that will be merged with `additionalTemplateVariables`
  # File must contain key-value hashmap
  # File must NOT located in a `parameters` directory
  sharedTemplateVariables: array
  # Optional
  # Set of environment-specific deployment parameters
  # Keys are `cloud` or the namespace folder name under `Namespaces/` in the Environment Instance.
  # Any other key fails Environment Instance generation.
  # See [Namespace folder name
  # generation](/docs/features/environment-instance-generation.md#namespace-folder-name-generation)
  # for how that folder name is derived from `deploy_postfix`, the template filename, and Blue-Green
  # role suffixes.
  # Values are the names of parameter set files without extension located in the `parameters`
  # directory
  envSpecificParamsets: hashmap
  # Optional
  # Environment specific pipeline (e2e) parameters set
  # Keys are `cloud` or the namespace folder name under `Namespaces/` in the Environment Instance.
  # Any other key fails Environment Instance generation.
  # See [Namespace folder name
  # generation](/docs/features/environment-instance-generation.md#namespace-folder-name-generation)
  # for how that folder name is derived from `deploy_postfix`, the template filename, and Blue-Green
  # role suffixes.
  # Values are the names of parameter set files without extension located in the `parameters`
  # directory
  envSpecificE2EParamsets: hashmap
  # Optional
  # Environment specific runtime (technical) parameters set
  # Keys are `cloud` or the namespace folder name under `Namespaces/` in the Environment Instance.
  # Any other key fails Environment Instance generation.
  # See [Namespace folder name
  # generation](/docs/features/environment-instance-generation.md#namespace-folder-name-generation)
  # for how that folder name is derived from `deploy_postfix`, the template filename, and Blue-Green
  # role suffixes.
  # Values are the names of parameter set files without extension located in the `parameters`
  # directory
  envSpecificTechnicalParamsets: hashmap
  # Optional
  # Environment specific resource profile overrides
  # Keys are `cloud` or the namespace folder name under `Namespaces/` in the Environment Instance.
  # Any other key fails Environment Instance generation.
  # See [Namespace folder name
  # generation](/docs/features/environment-instance-generation.md#namespace-folder-name-generation)
  # for how that folder name is derived from `deploy_postfix`, the template filename, and Blue-Green
  # role suffixes.
  # Values are the names of resource profile files without extension located in the
  # `resource_profiles` directory.
  # A value is one name. A list matches no file, and the schema rejects it.
  envSpecificResourceProfiles: hashmap
  # Written by the env_build step of a run that sets PROFILE, not by the author of this file.
  # Keys are namespace folder names, values are the names of the overrides the run generated,
  # one per deploy postfix and named <deploy-postfix>-profile-override.
  # Such an override is the last layer of its Namespace: it wins over the override of the Namespace
  # and over
  # the template override, wherever those two keys sit in this file.
  generatedProfileDefaults: hashmap
  # Optional
  # Array of filenames in a 'credentials' folder that will override generated and defined for
  # instance credentials
  # File must contain a set of credential objects
  sharedMasterCredentialFiles: array
  # Following parameters are automatically generated during job and display that application:version
  # artifact
  # of template was used for last Environment generation
  generatedVersions: hashmap
# Optional
# Security-related parameters of the Environment.
# NOT set manually by users and NOT processed by EnvGene.
# Used exclusively by Colly, which saves and reads these values for its own use cases.
security:
  # Optional
  # List of access groups directly assigned to the Environment
  accessGroups:
    - string
  # Optional
  # List of effective access groups (assigned plus inherited/derived)
  effectiveAccessGroups:
    - string
```

Basic example with minimal set of fields:

```yaml
inventory:
  # environmentName will be derived from folder name if not specified
  tenantName: "Applications"
envTemplate:
  name: "simple"
  artifact: "project-env-template:master_20231024-080204"
```

Full example:

```yaml
inventory:
  environmentName: "env-1"
  tenantName: "Applications"
  cloudName: "cluster-1"
  description: "Full sample"
  owners: "Qubership team"
  config:
    updateRPOverrideNameWithEnvName: false
    updateCredIdsWithEnvName: true
envTemplate:
  name: "composite-prod"
  artifact: "project-env-template:master_20231024-080204"
  additionalTemplateVariables:
    ci:
      CI_PARAM_1: ci-param-val-1
      CI_PARAM_2: ci-param-val-2
    e2eParameters:
      E2E_PARAM_1: e2e-param-val-1
      E2E_PARAM_2: e2e-param-val-2
  sharedTemplateVariables:
    - prod-template-variables
    - sample-cloud-template-variables
  envSpecificParamsets:
    bss:
      - "env-specific-bss"
      - "prod-shared"
  envSpecificTechnicalParamsets:
    bss:
      - "env-specific-tech"
  envSpecificE2EParamsets:
    cloud:
      - "cloud-level-params"
  sharedMasterCredentialFiles:
    - prod-integration-creds
```

### File resolution for shared entities

When `env_definition.yml` references a shared entity by name - a credentials file, parameter set,
template variable file, Cloud Passport, resource profile, or deployer configuration - EnvGene
searches the instance repository for the corresponding file in a priority-ordered set of
locations. The first match is used.

For new instance repositories, place files in a path marked **Recommended** for the entity type.
The full list of paths is preserved for troubleshooting and migration: paths marked **Deprecated**
exist for backwards compatibility with legacy layouts and may be removed in future releases.

#### Shared template variables

Referenced via `envTemplate.sharedTemplateVariables`. See
[Shared Template Variable Files](/docs/envgene-objects.md#shared-template-variable-files) for the
file format.

| Priority | Path                                                                | Status      |
|----------|---------------------------------------------------------------------|-------------|
| 1        | `/environments/<cluster-name>/<env-name>/Inventory/configuration/`  | Recommended |
| 3        | `/environments/<cluster-name>/configuration/`                       | Recommended |
| 5        | `/environments/configuration/`                                      | Recommended |
| 2        | `/environments/<cluster-name>/<env-name>/Inventory/configurations/` | Deprecated  |
| 4        | `/environments/<cluster-name>/configurations/`                      | Deprecated  |
| 6        | `/environments/configurations/`                                     | Deprecated  |
| 7        | `/environments/<cluster-name>/<env-name>/Inventory/`                | Deprecated  |

#### Parameter sets

Referenced via `envTemplate.envSpecificParamsets`, `envTemplate.envSpecificE2EParamsets`, and
`envTemplate.envSpecificTechnicalParamsets`. See
[Environment Specific ParameterSet](/docs/envgene-objects.md#environment-specific-parameterset)
for the file format.

| Priority | Path                                                            | Status      |
|----------|-----------------------------------------------------------------|-------------|
| 1        | `/environments/<cluster-name>/<env-name>/Inventory/parameters/` | Recommended |
| 2        | `/environments/<cluster-name>/parameters/`                      | Recommended |
| 3        | `/environments/parameters/`                                     | Recommended |

#### Resource profiles

Referenced via `envTemplate.envSpecificResourceProfiles`. See
[Environment Specific Resource Profile Override](/docs/envgene-objects.md#environment-specific-resource-profile-override)
for the file format.

| Priority | Path                                                                   | Status      |
|----------|------------------------------------------------------------------------|-------------|
| 1        | `/environments/<cluster-name>/<env-name>/Inventory/resource_profiles/` | Recommended |
| 5        | `/environments/<cluster-name>/resource_profiles/`                      | Recommended |
| 9        | `/environments/resource_profiles/`                                     | Recommended |
| 2        | `/environments/<cluster-name>/<env-name>/Inventory/rp_override/`       | Deprecated  |
| 3        | `/environments/<cluster-name>/<env-name>/Inventory/Profiles/`          | Deprecated  |
| 4        | `/environments/<cluster-name>/<env-name>/Inventory/parameters/`        | Deprecated  |
| 6        | `/environments/<cluster-name>/rp_override/`                            | Deprecated  |
| 7        | `/environments/<cluster-name>/Profiles/`                               | Deprecated  |
| 8        | `/environments/<cluster-name>/parameters/`                             | Deprecated  |
| 10       | `/environments/rp_override/`                                           | Deprecated  |
| 11       | `/environments/Profiles/`                                              | Deprecated  |
| 12       | `/environments/parameters/`                                            | Deprecated  |

#### Cloud Passport

Referenced via `inventory.cloudPassport`. See
[Cloud Passport processing](/docs/features/cloud-passport-processing.md) for the full resolution
behavior, including auto-association which applies only at the cluster level.

| Priority | Path                                                                 | Status      |
|----------|----------------------------------------------------------------------|-------------|
| 3        | `/environments/<cluster-name>/cloud-passport/`                       | Recommended |
| 1        | `/environments/<cluster-name>/<env-name>/Inventory/cloud-passport/`  | Deprecated  |
| 2        | `/environments/<cluster-name>/<env-name>/Inventory/cloud-passports/` | Deprecated  |
| 4        | `/environments/<cluster-name>/cloud-passports/`                      | Deprecated  |
| 5        | `/environments/cloud-passport/`                                      | Deprecated  |
| 6        | `/environments/cloud-passports/`                                     | Deprecated  |

#### Shared credentials

Referenced via `envTemplate.sharedMasterCredentialFiles`. See
[Shared Credentials File](/docs/envgene-objects.md#shared-credentials-file) for the file format.

| Priority | Path                                                                    | Status      |
|----------|-------------------------------------------------------------------------|-------------|
| 1        | `/environments/<cluster-name>/<env-name>/Inventory/credentials/`        | Recommended |
| 4        | `/environments/<cluster-name>/credentials/`                             | Recommended |
| 7        | `/environments/credentials/`                                            | Recommended |
| 2        | `/environments/<cluster-name>/<env-name>/Inventory/Credentials/`        | Deprecated  |
| 3        | `/environments/<cluster-name>/<env-name>/Inventory/shared-credentials/` | Deprecated  |
| 5        | `/environments/<cluster-name>/Credentials/`                             | Deprecated  |
| 6        | `/environments/<cluster-name>/shared-credentials/`                      | Deprecated  |
| 8        | `/environments/Credentials/`                                            | Deprecated  |
| 9        | `/environments/shared-credentials/`                                     | Deprecated  |

#### Deployer configuration

Loaded when `inventory.deployer` is set. See [`deployer.yml`](#deployeryml) for the file format.

EnvGene first searches for a cluster-level or environment-level deployer file (priorities 1-8).
If the deployer key is not found in that file, it falls back to the global configuration file
(priority 9).

| Priority | Path                                                                      | Status      |
|----------|---------------------------------------------------------------------------|-------------|
| 1        | `/environments/<cluster-name>/app-deployer/deployer.yml`                  | Recommended |
| 5        | `/environments/<cluster-name>/<env-name>/app-deployer/deployer.yml`       | Recommended |
| 9        | `/configuration/deployer.yml`                                             | Recommended |
| 2        | `/environments/<cluster-name>/app-deployer/app-deployer.yml`              | Deprecated  |
| 3        | `/environments/<cluster-name>/cloud-deployer/deployer.yml`                | Deprecated  |
| 4        | `/environments/<cluster-name>/cloud-deployer/app-deployer.yml`            | Deprecated  |
| 6        | `/environments/<cluster-name>/<env-name>/app-deployer/app-deployer.yml`   | Deprecated  |
| 7        | `/environments/<cluster-name>/<env-name>/cloud-deployer/deployer.yml`     | Deprecated  |
| 8        | `/environments/<cluster-name>/<env-name>/cloud-deployer/app-deployer.yml` | Deprecated  |

## `config.yml`

The primary system configuration file
Located at `/configuration/config.yml`

[`config.yml` JSON Schema](/schemas/config.schema.json)

```yaml
# Optional. Default value - `true`
# Parameter defines the encryption mode
crypt: boolean
# Optional. Default value - `SOPS`
# Defines the encryption technology
# Requires setting the encryption keys `ENVGENE_AGE_PRIVATE_KEY` and `PUBLIC_AGE_KEYS`
crypt_backend: enum [`SOPS`]
# Optional. Default value - `auto`
# Defines the auto-discovery mode for Artifact Definition of env template artifact
# Used by EnvGene extensions (not part of EnvGene Core) that implement integration with various CMDB
# systems
# `false` - Only repository-located Artifact Definitions are used for application:version resolution
# `true` - Artifact Definition is discovered from a CMDB system (discovery procedure is not part of
# EnvGene Core). Discovery result is saved in repository
# `auto` - Artifact Definitions are first searched in repository, if not found - discovered from
# CMDB. Discovery result is saved in repository
artifact_definitions_discovery_mode: enum [`auto`, `true`, `false`]
# Optional. Default value - `auto`
# Selects the source of truth for an application artifact coordinates (its Helm chart URL and its
# container image URL)
# Used by both SBOM generation and the deploy side
# `auto` - Use the Deployment Descriptor embedded chart/image coordinates when present. Reconstruct
# them from the Registry Definition only when the Deployment Descriptor was obfuscated at delivery
# `regdef` - Always reconstruct the chart/image coordinates from the Registry Definition, ignoring
# the Deployment Descriptor embedded coordinates even when present
# See /docs/features/sbom-generation.md#handling-dd-after-delivery for the canonical behavioral
# description
artifact_coordinate_source: enum [`auto`, `regdef`]
# Optional
# Artifact download configuration
artifact_download:
  # Optional. Default value - `3`. Allowed values - from `0` to `5`
  # How many times a registry request is repeated after a transient error
  # `0` - retries are disabled
  # Overridden per run by the `ARTIFACT_DOWNLOAD_MAX_RETRIES` CI/CD variable
  # See /docs/features/artifact-resolution.md#retries for the behavioral description
  max_retries: integer
  # Optional. Default value - `0.5`. Allowed values - from `0` to `30`
  # Base of the delay, in seconds: the delay before retry N is `factor * 2^(N-1)`, the first retry is immediate
  # Overridden per run by the `ARTIFACT_DOWNLOAD_RETRY_BACKOFF_FACTOR` CI/CD variable
  # See /docs/features/artifact-resolution.md#retries for the behavioral description
  retry_backoff_factor: number
  # Optional. Default value - `8`. Allowed values - from `0` to `300`
  # Longest delay between retries, in seconds. `0` - the delays are disabled
  # Overridden per run by the `ARTIFACT_DOWNLOAD_RETRY_BACKOFF_MAX` CI/CD variable
  # See /docs/features/artifact-resolution.md#retries for the behavioral description
  retry_backoff_max: number
  # Optional. Default value - `0.5`. Allowed values - from `0` to `30`
  # Upper bound of the random time added to each delay, in seconds
  # Overridden per run by the `ARTIFACT_DOWNLOAD_RETRY_BACKOFF_JITTER` CI/CD variable
  # See /docs/features/artifact-resolution.md#retries for the behavioral description
  retry_backoff_jitter: number
  # Optional. Default value - `1`. Allowed values - from `0` to `10`
  # Multiplier of `retry_backoff_factor`, `retry_backoff_max` and `retry_backoff_jitter`. `0` - the delays are disabled
  # Overridden per run by the `ARTIFACT_DOWNLOAD_RETRY_BACKOFF_SCALE` CI/CD variable
  # See /docs/features/artifact-resolution.md#retries for the behavioral description
  retry_backoff_scale: number
  # Optional. Default value - `30`. Allowed values - from `1` to `300`
  # Seconds to wait for a registry to accept a connection or to send the next data
  # Overridden per run by the `ARTIFACT_DOWNLOAD_REQUEST_TIMEOUT` CI/CD variable
  # See /docs/features/artifact-resolution.md#retries for the behavioral description
  request_timeout: integer
  # Optional. Default value - `3`. Minimum value - `1`
  # How many Deployment Descriptors or application charts are downloaded at once
  # Overridden per run by the `TCP_CONNECTION_LIMIT` CI/CD variable
  # See /docs/features/artifact-resolution.md#parallel-downloads for the behavioral description
  max_connections: integer
# Optional. Default value - `dual`
# Controls where rendered Application and Registry Definitions are written
# `dual` - written to both `/appdefs/`, `/regdefs/` AND per-environment compatibility folders
# `/environments/<cluster>/<env>/AppDefs|RegDefs/`
# `root` - written only to `/appdefs/`, `/regdefs/`. Any pre-existing per-environment files are
# removed on each run
# See /docs/features/app-reg-defs.md#placement-modes for details
app_reg_defs_placement: enum [`dual`, `root`]
# Optional
# SBOM cache configuration
# Governs whether SBOM generation stores its output as the `/sboms/` cache in the Instance
# Repository
# See /docs/features/sbom.md#sbom-storage-and-retention for the behavioral description
sbom_cache:
  # Optional. Default value - `true`
  # `true` - SBOM generation reuses and persists the cache: an application's SBOM is regenerated
  # only when its cached file is absent, and `/sboms/` is committed to the Instance Repository
  # `false` - SBOM generation does not cache: every application in the deploy plan is regenerated on
  # each run, the regenerated SBOMs feed Effective Set generation, and the entire `/sboms/`
  # directory is removed from the Instance Repository. SBOM retention then has no effect
  enabled: boolean
# Optional
# SBOM retention configuration
# Runs during Effective Set generation when enabled
# Applies per-application SBOM retention to subdirectories of `/sboms/` when `keep_versions_per_app`
# is set
# A total size limit step keeps only the single most recent file per application subdirectory
# if the total size of `/sboms/` still exceeds 50 MB after per-application SBOM retention
sbom_retention:
  # Optional. Default value - `false`
  # Enable/disable SBOM retention cleanup
  enabled: boolean
  # Optional. No default value
  # Number of latest versions to keep per application. Used only when `enabled` is true
  # Per-application SBOM retention runs only when this is set to a positive integer.
  # If the field is omitted or set to `0`, this step is skipped and only the total size
  # limit step runs (keeping the most recent file per application subdirectory when /sboms/
  # exceeds 50 MB)
  keep_versions_per_app: integer
# Optional
# Resource profile cache configuration
# See [Resource profile cache](/docs/features/resource-profile-cache.md)
cache:
  # Optional. Default value - `true`
  # Set to `false` when `/.shared/` is not listed in the instance pipeline `cache:` paths,
  # otherwise the cache files end up in the repository
  # The string values `"true"`, `"True"`, `"TRUE"`, `"false"`, `"False"`, and `"FALSE"` are also
  # accepted
  enabled: boolean
# Optional
# Troubleshooting artifact configuration
# See [Troubleshooting artifacts](/docs/features/troubleshooting-artifacts.md)
save_artifacts:
  # Optional. Default value - `ALWAYS`
  # Controls whether the work directory is saved. Per-environment logs are always saved
  # `ALWAYS` - save the work directory on every run
  # `NEVER` - save only the logs, unless overridden per-run by the `SAVE_ARTIFACTS_STRATEGY` CI/CD
  # variable
  strategy: enum [`ALWAYS`, `NEVER`]
  # Optional. Default value - 800
  # Maximum uncompressed size, in MB, of the work directory. Above it the work directory is dropped,
  # only the per-environment logs are kept, and a `NOT-PUBLISHED.txt` is published. The job does not
  # fail
  # on size. Per-environment logs are always saved
  size_limit_mb: integer
# Optional. Default value - `partial`
# Defines the Effective Set generation strategy used by `generate_effective_set`
# `partial` - Partial Generation is enabled. Selected automatically when applicable, otherwise Full
# Generation is used
# `full` - Partial Generation is disabled, only Full Generation is used
# See [Partial Generation](/docs/features/effective-set-generation.md#partial-generation)
# and [Full Generation](/docs/features/effective-set-generation.md#full-generation)
# for generation mode behavior
effective_set_generation_strategy: enum [`full`, `partial`]
# Optional. Default value - `true`
# Controls whether the committed Full SD is used when a pipeline run provides no incoming SD
# `true` - the committed Full SD is used, so Full Generation or Partial Generation runs
# `false` - the committed Full SD is ignored when no SD is passed, so No-SD Mode runs and only
# `topology` and `pipeline` contexts are produced
# Set to `false` to avoid failures when the committed Full SD references application versions that
# can no
# longer be downloaded from the registry
# See [No-SD Mode](/docs/features/effective-set-generation.md#no-sd-mode)
use_committed_sd: boolean
```

## `integration.yml`

System Configuration File for External Integrations

[`integration.yml` JSON Schema](/schemas/integration.schema.json)

```yaml
# Optional
# Configuration for Cloud Passport discovery integration
cp_discovery:
  # Optional
  # Parameters for GitLab-based discovery repository
  gitlab:
    # Mandatory
    # Full project path of the discovery repository
    project: string
    # Mandatory
    # Branch name of the discovery repository
    branch: master
    # Mandatory
    # Authentication token for the discovery repository
    # Set via creds.get macro for local Credentials, or $type: credRef for external
    token: string
# Authentication token for EnvGene to access the instance repository
# Required for EnvGene to commit changes to the instance repository
# Set via creds.get macro for local Credentials, or $type: credRef for external
self_token: string
```

## `deployer.yml`

Contains configuration for integration with external CMDB systems. This integration enables:

- Object creation in external CMDB
- Discovery of information needed to resolve `application:version` artifact identifiers into download-ready information including:
  - Registry URL and access parameters
  - GAV coordinates (Group/Artifact/Version) of artifacts

Used by EnvGene extensions (not part of EnvGene Core) that implement integration with various CMDB systems.

Located at:

- `/configuration/deployer.yml`
- `/environments/<cluster-name>/<env-name>/app-deployer/deployer.yml`

*For the deployer file search-path priority, see
[Deployer configuration](#deployer-configuration) under `env_definition.yml`.*

[`deployer.yml` JSON Schema](/schemas/deployer.schema.json)

```yaml
# Unique name. Must be unique within a single repository
# Single file may contain multiple definitions
<name>:
  # Mandatory
  # Username for authentication with external CMDB
  # Set via creds.get macro for local Credentials, or $type: credRef for external
  username: string
  # Mandatory
  # Token for authentication with external CMDB
  # Set via creds.get macro for local Credentials, or $type: credRef for external
  token: string
  # Mandatory
  # URL of external CMDB
  deployerUrl: string
```

## `appregdef_config.yaml`

This file is used to set parameters context for [Application Definition](/docs/envgene-objects.md#application-definition) and [Registry Definition](/docs/envgene-objects.md#registry-definition) templates rendering **only**.

The parameters specified in this configuration file are used with macros:

- [`appdefs.overrides`](/docs/template-macros.md#appdefsoverrides)
- [`regdefs.overrides`](/docs/template-macros.md#regdefsoverrides)

For more info, see [Application and Registry Definition](/docs/features/app-reg-defs.md).

Location:

- `/environments/configuration/appregdef_config.yaml` - global, applies to all clusters and environments in the
  Instance repository
- `/environments/<cluster>/configuration/appregdef_config.yaml` - cluster-wide, applies to all environments in
  one cluster

EnvGene reads both files when present and merges them. The cluster-wide file takes precedence over the global
file on conflicting keys. Per-environment configuration is not supported: all environments in a cluster share one
registry, so the cluster is the finest scope.

[`appregdef_config.yaml` JSON Schema](/schemas/appregdef-config.schema.json)

```yaml
# Optional
# Defines parameters for rendering Application Definition templates
appdefs:
  # Mandatory
  overrides:
    <key-1>: <value-1>
    <key-2>: <value-2>
# Optional
# Defines parameters for rendering Registry Definition templates
regdefs:
  # Mandatory
  overrides:
    <key-1>: <value-1>
    <key-2>: <value-2>
```

**Example**:

```yaml
appdefs:
  overrides:
    registryName: sandbox
regdefs:
  overrides:
    hostName: "registry.qubership.org"
```

## Deprecated

### `registry.yml`

This config file contains the definition of one or more Maven registries used for downloading Environment Template artifacts.

Replacement: [Artifact Definitions](/docs/envgene-objects.md#artifact-definition)

Location: `/configuration/registry.yml`

[`registry.yml` JSON Schema](/schemas/registry.schema.json)

```yaml
<registry-name>:
  # Username for authenticating to the registry.
  # For a local Credential use the envgen.creds.get() macro, for an external Credential use the
  # $type: credRef form. For anonymous registries, use an empty string: ""
  username: string | credRef
  # Password for authenticating to the registry.
  # For a local Credential use the envgen.creds.get() macro, for an external Credential use the
  # $type: credRef form. For anonymous registries, use an empty string: ""
  password: string | credRef
  releaseRepository: string
  snapshotRepository: string
  stagingRepository: string
  proxyRepository: string
  releaseTemplateRepository: string
  snapshotTemplateRepository: string
  stagingTemplateRepository: string
```

Example:

```yaml
artifactory:
  username: envgen.creds.get('artifactory-cred').username
  password: envgen.creds.get('artifactory-cred').password
  releaseRepository: "https://artifactory.qubership.org/mvn.release"
  snapshotRepository: "https://artifactory.qubership.org/mvn.staging"
  stagingRepository: "https://artifactory.qubership.org/mvn.staging"
  proxyRepository: "https://artifactory.qubership.org/mvn.proxy"
  releaseTemplateRepository: "https://artifactory.qubership.org/mvn.template-release"
  snapshotTemplateRepository: "https://artifactory.qubership.org/mvn.template-snapshot"
  stagingTemplateRepository: "https://artifactory.qubership.org/mvn.template-staging"
```
