# External Credentials Management

- [External Credentials Management](#external-credentials-management)
  - [Description](#description)
  - [Problem Statement](#problem-statement)
  - [Assumption](#assumption)
  - [Proposed Approach](#proposed-approach)
    - [Overview](#overview)
    - [Objects](#objects)
      - [Credential Reference](#credential-reference)
      - [Built-in credential references](#built-in-credential-references)
      - [Credential Template](#credential-template)
      - [Credential](#credential)
      - [Secret Store](#secret-store)
      - [Parameter with VALS reference](#parameter-with-vals-reference)
      - [Parameter with ESO reference](#parameter-with-eso-reference)
      - [External Credential Context](#external-credential-context)
      - [Pipeline context](#pipeline-context)
      - [Topology context](#topology-context)
      - [EnvGene System Credentials](#envgene-system-credentials)
        - [Authentication to the Secret Store](#authentication-to-the-secret-store)
      - [`eso_support` attribute](#eso_support-attribute)
      - [`SECRET_FLOW` attribute](#secret_flow-attribute)
    - [Environment Instance generation](#environment-instance-generation)
    - [Effective Set generation](#effective-set-generation)
      - [Deciding between VALS and ESO references](#deciding-between-vals-and-eso-references)
      - [Normalization to `normalizedSecretName`](#normalization-to-normalizedsecretname)
        - [Vault](#vault)
        - [OpenBao](#openbao)
        - [Azure Key Vault](#azure-key-vault)
        - [AWS Secrets Manager](#aws-secrets-manager)
        - [GCP Secret Manager](#gcp-secret-manager)
      - [VALS reference generation](#vals-reference-generation)
      - [ESO reference generation](#eso-reference-generation)
      - [External Credential Context `credentials` entry generation](#external-credential-context-credentials-entry-generation)
      - [Pipeline context generation](#pipeline-context-generation)
      - [Topology context generation](#topology-context-generation)
    - [Credential provisioning](#credential-provisioning)
      - [Invocation scenarios](#invocation-scenarios)
      - [Strategy derivation](#strategy-derivation)
      - [Store identifier and CI/CD variables](#store-identifier-and-cicd-variables)
      - [Phases and failure handling](#phases-and-failure-handling)
    - [KV Store Structure](#kv-store-structure)
    - [Credential in BG Deployment Cases](#credential-in-bg-deployment-cases)
    - [Use Cases](#use-cases)
      - [User facing](#user-facing)
      - [System](#system)
    - [Validation](#validation)
      - [During Environment Instance generation](#during-environment-instance-generation)
      - [During Effective Set generation](#during-effective-set-generation)
      - [During credential provisioning](#during-credential-provisioning)
      - [During system credentials read](#during-system-credentials-read)
      - [During CMDB import](#during-cmdb-import)
      - [During Credential Rotation](#during-credential-rotation)
    - [To Do](#to-do)
  - [Open questions](#open-questions)

## Description

This document specifies external credentials for EnvGene: object schemas, Effective Set outputs, the
generation algorithms, and credential provisioning into external secret stores via the
[External Credentials provisioning CLI](/docs/features/external-creds-provisioning-cli.md).

A minimal end-to-end sample (template, instance repository, and Effective Set deployment
`values/credentials.yaml` for VALS vs ESO) lives under
[/docs/samples/external-credentials/](/docs/samples/external-credentials/).

## Problem Statement

In the current implementation, EnvGene only supports Credentials that are stored inside files within the repository itself. Integration with external secret stores is not available. Because of this:

1. EnvGene cannot be used in projects where policy prohibits storing secrets in Git, even in encrypted form.
2. There is no possibility for centralized Credential rotation through external tools.

It is necessary to extend EnvGene to support management of Credentials that reside in external secret stores.

## Assumption

1. When migrating to an external secret store, it is necessary to update the EnvGene Environment template
2. Within a given Secret Store, the remote secret is addressed by `normalizedSecretName`, derived from `remoteRefPath`, `credId`, and store type (see [Normalization to normalizedSecretName](#normalization-to-normalizedsecretname))
3. Credential uniqueness within EnvGene repository is determined by `credId`
4. The entire Instance repository uses **either** local Credentials (`usernamePassword`, `secret`) **or**
   external Credentials (`type: external`), not a mix. The mode is determined by the presence of
   `/configuration/secret-stores.yml`; see
   [Mode detection](/docs/features/credential-processing.md#mode-detection).
5. CMDB import is not supported for Environment Instances that contain external Credentials. CMDB integration currently expects resolved credential values or local Credentials only.
6. System credentials of the EnvGene template repository are local-only. External Credentials are not
   supported for template-repository system credentials.
7. External Secret Store entries for system credentials are pre-created somehow. EnvGene reads them
   but does not create them.

## Proposed Approach

### Overview

![external-cred](/docs/images/external-cred.png)

The set of EnvGene objects and how they are used differ depending on which approach to managing external secrets is used in a given application: VALS or ESO.

The choice between VALS and ESO at Effective Set generation time is driven by two attributes:

- [`SECRET_FLOW`](#secret_flow-attribute) - environment-side attribute discovered from the Cloud Passport. It selects the secret delivery flow: `helm-values` (VALS) or `external-values` (ESO). The user may override it at the Cloud level.
- [`eso_support`](#eso_support-attribute) - application-side capability marker carried in the Application SBOM. It declares whether the application can be deployed via ESO.

`SECRET_FLOW` decides the shape; `eso_support` is a capability gate used to validate that decision. See [Deciding between VALS and ESO references](#deciding-between-vals-and-eso-references) for the full decision logic.

> [!IMPORTANT]
> The deployment context content therefore differs from one application to another. VALS vs ESO is chosen per application through the effective `SECRET_FLOW` (environment side) constrained by `eso_support` (application side), not on the [Credential](#credential) or any other EnvGene object.

In the EnvGene template, the user:

1. Defines sensitive parameters via [Credential Reference](#credential-reference) in Cloud, Namespace templates or ParamSet
2. Optionally creates a [Credential Template](#credential-template) referenced by the Credential Reference for
   external Credentials (such templates are only used for external Credentials). When absent, EnvGene
   autogenerates an external Credential for each referenced `credId` not declared by any Credential Template
   along the template chain.

In the instance repository:

1. The same sensitive parameters with the [Credential Reference](#credential-reference) value, which end up on rendered Cloud, Namespace or Application
2. [Credential](#credential) rendered from the [Credential Template](#credential-template) or autogenerated
3. [Secret Store](#secret-store) object

Items 1 and 2 are generated during environment instance generation, 3 is created manually by the user.

An EnvGene template is mode-agnostic. The same template serves both local and external Instance repositories.
The Instance repository selects its mode by the presence of `/configuration/secret-stores.yml`:

- **Present** - the Instance repository is in **external mode**. The Credential Template is rendered,
  autogeneration fills gaps, and local `${creds.get('<credId>').<field>}` macros in parameters are rewritten to
  [Credential References](#credential-reference) during environment instance generation.
- **Absent** - the Instance repository is in **local mode**. The Credential Template is ignored even when
  `external_credential_template` is declared in the Template Descriptor, and parameters keep local macros.

See [Credential sources](/docs/features/credential-processing.md#credential-sources) for layer applicability
by mode.

When generating the Effective Set, the deployment context contains sensitive parameters whose values are [Parameter with VALS reference](#parameter-with-vals-reference) values when the effective `SECRET_FLOW` for the application is `helm-values`, or [Parameter with ESO reference](#parameter-with-eso-reference) values when the effective `SECRET_FLOW` is `external-values`. See [Deciding between VALS and ESO references](#deciding-between-vals-and-eso-references).

The deployment, pipeline, and topology contexts each emit one `credentials.yaml` for their sensitive parameters.
That file holds local secrets or external references, never both. An Environment Instance is single-category (see
[Assumption](#assumption)), so every `credentials.yaml` is homogeneous: all literal secrets for a local-category
Environment Instance, or all references for an external-category one. A `credentials.yaml` of local secrets is
encrypted whole. A `credentials.yaml` of references stays plain text, because references are not secret material.
A file that holds both is a single-category violation and fails generation.

The pipeline context emits sensitive `e2eParameters` whose values resolve to external Credentials as VALS references into [Pipeline context](#pipeline-context).

In the [External Credential Context](#external-credential-context), one `credentials` entry is emitted for each
[Credential](#credential) with `type: external`. The `create` flag controls the emitted strategy, not whether
the entry appears.

EnvGene invokes the
[External Credentials provisioning CLI](/docs/features/external-creds-provisioning-cli.md) against this context
inside the job that generates the Effective Set. The CLI materializes each Credential in its target Secret
Store according to the per-entry strategy. See [Credential provisioning](#credential-provisioning).

### Objects

#### Credential Reference

The Credential Reference (`$type: credRef`) points a parameter in an EnvGene object at an external [Credential](#credential) by `credId`. Optional `property` selects `username` or `password` when the remote secret is modeled with multiple fields. Omit `property` when the Credential has no `properties` list (single-value secret).

This reference is used **only** for `external` Credentials type.

Credential References (`$type: credRef`) are honored in `deployParameters` (deployment context) and
`e2eParameters` (pipeline context). Occurrences in `technicalConfigurationParameters` are rejected. See
[Runtime Parameter Context](/docs/features/calculator-cli.md#version-20-runtime-parameter-context).

For backward compatibility, `creds.get()` is still fully supported for working with local Credentials.

The same macro is valid in the environment template and in the instance repository after rendering.

<!-- Or add support for $type: credRef for local Credentials as well? -->

```yaml
# Internal Credential reference
<parameter-key>: "${creds.get('<cred-id>').secret|username|password}"
```

```yaml
# External Credential Reference
<parameter-key>:
  # Mandatory
  # Macro type
  $type: credRef
  # Mandatory
  # Pointer to EnvGene Credential
  credId: string
  # Optional: key inside the remote secret
  property: enum [ username, password ]

# Example
global.secrets.streamingPlatform.username:
  $type: credRef
  credId: cdc-streaming-cred
  property: username

global.secrets.streamingPlatform.password:
  $type: credRef
  credId: cdc-streaming-cred
  property: password

# Single-value (Credential has no `properties`)
CONSUL_ADMIN_TOKEN:
  $type: credRef
  credId: postgres-password
```

#### Built-in credential references

Built-in credential references are `credId` string pointers in predefined schema fields of
[Cloud](/docs/envgene-objects.md#cloud), [Namespace](/docs/envgene-objects.md#namespace),
[Tenant](/docs/envgene-objects.md#tenant), [BG Domain](/docs/envgene-objects.md#bg-domain),
[Registry Definition](/docs/envgene-objects.md#registry-definition), and
[Artifact Definition](/docs/envgene-objects.md#artifact-definition) objects, as opposed to free-form
[Credential References](#credential-reference) in parameter values.

Each holds a `credId` string. Resolution to a [Credential](#credential) entry happens against the merged
credentials file produced according to
[Credential processing](/docs/features/credential-processing.md#merging-behavior).

The Cloud, Namespace, Tenant, and BG Domain references and the contexts each feeds at Effective Set generation:

| Built-in credential reference              | deploy context                                                                                                                               | topology context                                                         |
|--------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------|
| `Cloud.defaultCredentialsId`               | -                                                                                                                                            | `k8s_tokens.<namespace>` (fallback when Namespace lacks `credentialsId`) |
| `Cloud.maasConfig.credentialsId`           | `MAAS_CREDENTIALS_USERNAME`, `MAAS_CREDENTIALS_PASSWORD`                                                                                     | -                                                                        |
| `Cloud.dbaasConfigs[].credentialsId`       | `DBAAS_AGGREGATOR_USERNAME`, `DBAAS_AGGREGATOR_PASSWORD`, `DBAAS_CLUSTER_DBA_CREDENTIALS_USERNAME`, `DBAAS_CLUSTER_DBA_CREDENTIALS_PASSWORD` | -                                                                        |
| `Cloud.vaultConfig.credentialsId`          | `VAULT_TOKEN`                                                                                                                                | -                                                                        |
| `Cloud.consulConfig.tokenSecret`           | `CONSUL_ADMIN_TOKEN`                                                                                                                         | -                                                                        |
| `Namespace.credentialsId`                  | -                                                                                                                                            | `k8s_tokens.<namespace>`                                                 |
| `Tenant.credential`                        | -                                                                                                                                            | -                                                                        |
| `BGDomain.controllerNamespace.credentials` | `BG_CONTROLLER_LOGIN`, `BG_CONTROLLER_PASSWORD`                                                                                              | `bg_domain.controllerNamespace.{username,password}`                      |

[Registry Definition](/docs/envgene-objects.md#registry-definition) and
[Artifact Definition](/docs/envgene-objects.md#artifact-definition) hold `credId` pointers that EnvGene
consumes at artifact resolution (downloading definitions and artifacts), not in Effective Set contexts:

- `<reg-def>.credentialsId`
- `<reg-def>.authConfig.<auth-name>.credentialsId`
- `<artifact-def>.registry.credentialsId`
- `<artifact-def>.registry.authConfig.<auth-name>.credentialsId`

#### Credential Template

A Credential Template is part of the EnvGene template, a Jinja template used for rendering external [Credentials](#credential). The following applies:

1. The Credential Template is **optional**. When present, its rendered output is a map of `<cred-id>` entries,
   one entry per external [Credential](#credential). When absent, EnvGene autogenerates an external Credential
   for every `credId` referenced by a [Credential Reference](#credential-reference) or
   [Built-in credential reference](#built-in-credential-references) that is not declared by any Credential
   Template along the template chain. The autogenerated entry has `type: external`, `secretStore: default_store`,
   and `remoteRefPath: {{ current_env.cloud }}/{{ current_env.name }}`.
2. Each rendered entry must conform to the [Credential](#credential) object for `type: external`.
3. It is created manually.
4. It is only used for external Credentials.
5. The Credential Template is **rendered only in external mode** (`/configuration/secret-stores.yml` present
   in the Instance repository). In local mode, the file is ignored and EnvGene logs an INFO message naming the
   Credential Template path.
6. The path to the Credential Template file is set in the
   [Template Descriptor](/docs/envgene-objects.md#template-descriptor) as `external_credential_template`.
   See [Credential Template](/docs/envgene-objects.md#credential-template) in EnvGene Objects.
7. A single Credential Template file per EnvGene template is supported. Support for collecting Credential
   Templates across a template chain (parent + nested) is planned.

```yaml
# Example
cdc-streaming-cred:
  type: external
  create: true
  remoteRefPath: {{ current_env.cluster.name }}/{{ current_env.name }}/{{ current_env.name }}-data-management/cdc
  properties:
    - name: username
    - name: password

consul-creds:
  type: external
  remoteRefPath: {{ current_env.cluster.name }}
```

#### Credential

A [Credential](/docs/envgene-objects.md#credential) of `type: external`:

1. Describes:
   1. Which external secret store it is located in
   2. Its location in the external secret stores
   3. The creation flag - whether the credential should be idempotently created or not
2. Is generated by EnvGene during Environment Instance generation based on the [Credential Template](#credential-template) (only Jinja rendering without additional processing)
3. Is stored in the Instance repository in the [Credential file](/docs/envgene-objects.md#credential-file) as part of the Environment Instance
4. When generated, the Credential ID does not get a uniqueness prefix - [`inventory.config.updateCredIdsWithEnvName`](/docs/envgene-configs.md#env_definitionyml) is not applied
5. The `properties` attribute describes the structure of the remote secret:

   - Absence of `properties` means the secret has a simple single value structure.
   - When `properties` is present, each item `name` may only be `username` or `password`.
6. If the [Credential Template](#credential-template) does not include the `remoteRefPath` attribute, a default value is used for rendering as:

    ```yaml
    {{ current_env.cluster.name }}/{{ current_env.name }}
    ```
<!-- 7. **As a possible option** - if `remoteRefPath` is not specified by the user in the Credential Template and the value generated by EnvGene can be represented not as a string, but as an object.

    ```yaml
    remoteRefPath:
      cluster: {{ current_env.cluster.name }}
      env: {{ current_env.name }}
      namespace: {{ current_env.name }}-data-management
    ``` -->

```yaml
<cred-id>:
  # Mandatory
  type: enum [ usernamePassword, secret, external ]
  # Optional
  # Only for `type: external`
  # Default: default_store
  secretStore: string
  # Required when type is `external` (a default may be applied at render time if omitted in the template)
  remoteRefPath: string
  # Optional
  # Only for `type: external`
  # Default: false
  create: boolean
  # Required when type is `external` and has multiple fields
  # Omit when single-value
  properties:
    - name: enum [ username, password ]
  # Required when type is `usernamePassword` or `secret`
  data:
    username: string
    password: string
    secret: string

# Example
cdc-streaming-cred:
  type: external
  create: true
  remoteRefPath: ocp-05/env-1/env-1-data-management/cdc

consul-creds:
  type: external
  remoteRefPath: ocp-05
```

#### Secret Store

The secret store is configured manually by the user in the instance repository. It is located at `/configuration/secret-stores.yml`.

The presence of this file is the signal that puts the Instance repository into **external mode**. When the
file is absent, the Instance repository is in **local mode**, external credential processing is disabled, and
the file does not need to exist. See the mode behavior under [Overview](#overview).

It may contain several secret store objects:

```yaml
<secret-store-name>:
  type: enum [ vault, openbao, azure, aws, gcp ]
  # Required when type is vault or openbao
  mountPath: string
  # Required when type is azure
  vaultName: string
  # Required when type is aws
  region: string
  # Required when type is gcp
  projectId: string
```

`openbao` and `vault` share the same configuration shape and normalization rules. They differ only in
the emitted VALS reference scheme (`ref+openbao://` and `ref+vault://` respectively). Pick the type
that matches the actual backend, so emitted references and logs identify the store honestly.

The map key `<secret-store-name>` is the **store identifier**. It must match the regular expression
`[A-Za-z_][A-Za-z0-9_]*`, so it is usable as a CI/CD variable prefix at provisioning time (see
[Store identifier and CI/CD variables](#store-identifier-and-cicd-variables)). Dashes and other characters
outside that set are rejected by the schema.

The identifier `default_store` is a conventional well-known identifier. The calculator omits the
`?secret_store_id=` query parameter from emitted VALS URIs when a [Credential](#credential) references
`secretStore: default_store`. See [VALS reference generation](#vals-reference-generation) for the URI
construction rule.

> [!WARNING]
> A detailed description of the Secret Store, its location, and the principles of interacting with it will be added later.

#### Parameter with VALS reference

A **parameter with VALS reference** is the deployment-side representation of a sensitive parameter after
Effective Set calculation when the effective [`SECRET_FLOW`](#secret_flow-attribute) for the application is
`helm-values`. Parameters that were defined with a [Credential Reference](#credential-reference) (`credRef`)
and resolve to an [external Credential](#credential) are emitted as plain YAML string values - `ref+...` URIs.

Those references are resolved at deploy time to secret material by the Effective Set consumer. A consumer that
supports the VALS URI scheme (for example, `vals` or `argocd-vault-plugin`) resolves them to plain text values.

VALS references are also emitted in the [Pipeline context](#pipeline-context) and
[Topology context](#topology-context). Those sections describe the corresponding file paths and shapes.

Parameters that resolve to VALS references are written to the deployment `credentials.yaml`. For an
external-category Environment Instance this file holds the references and stays plain text. See
[Effective Set generation](#effective-set-generation).

```text
└── environments
    └── <cluster-name-01>
        └── <environment-name-01>
            └── effective-set
                └── deployment
                    └── <namespace-folder>
                        └── <application-name>
                            └── values
                                └── credentials.yaml
```

The Effective Set calculator builds VALS reference from:

1. [Credential Reference](#credential-reference)
2. [Credential](#credential)
3. [Secret Store](#secret-store) metadata for the Credential's `secretStore`

```yaml
# The <vals-uri> form is store-specific.
<parameter-key>: <vals-uri>
```

A structured parameter keeps its nested map or list shape, with a VALS URI at each sensitive leaf.

```yaml
# Example
global.secrets.streamingPlatform.username: ref+gcpsecrets://468649328578/ocp-05--env-1--env-1-data-management--cdc--cdc-streaming-cred#/username

global.secrets.streamingPlatform.password: ref+gcpsecrets://468649328578/ocp-05--env-1--env-1-data-management--cdc--cdc-streaming-cred#/password

CONSUL_ADMIN_TOKEN: ref+gcpsecrets://468649328578/ocp-05--postgres-password
```

#### Parameter with ESO reference

A **parameter with ESO reference** is the deployment-side representation of a sensitive parameter after
Effective Set calculation when the effective [`SECRET_FLOW`](#secret_flow-attribute) for the application is
`external-values`. Parameters that were defined with a [Credential Reference](#credential-reference)
(`credRef`) and resolve to an [external Credential](#credential).

Those references are resolved at deploy time to secret material by the Effective Set consumer. The Helm chart
consumes them (one value per parameter path) to render `ExternalSecret` CRs.

Parameters that resolve to ESO references are written to the deployment `credentials.yaml`. For an
external-category Environment Instance this file holds the references and stays plain text. See
[Effective Set generation](#effective-set-generation).

```text
└── environments
    └── <cluster-name-01>
        └── <environment-name-01>
            └── effective-set
                └── deployment
                    └── <namespace-folder>
                        └── <application-name>
                            └── values
                                └── credentials.yaml
```

The Effective Set calculator builds each ESO reference value from:

1. [Credential Reference](#credential-reference)
2. [Credential](#credential)
3. [Secret Store](#secret-store) metadata for the Credential's `secretStore`

```yaml
<parameter-key>:
  # Mandatory
  # id of the Secret Store in EnvGene
  secretStoreId: <secret-store-id>
  # Mandatory
  # Remote secret name after normalization
  normalizedSecretName: <secret-name>
  # Optional
  # Which fields to fetch (one list item per field)
  secretKeys:
    - # Mandatory
      # Backend key name: username, password
      remoteKeyName: enum [ username, password ]
```

```yaml
# Example (multi-field credential: one parameter per property)
global.secrets.streamingPlatform.username:
  secretStoreId: default_store
  normalizedSecretName: ocp-05/env-1/env-1-data-management/cdc/cdc-streaming-cred
  secretKeys:
    - remoteKeyName: username

global.secrets.streamingPlatform.password:
  secretStoreId: default_store
  normalizedSecretName: ocp-05/env-1/env-1-data-management/cdc/cdc-streaming-cred
  secretKeys:
    - remoteKeyName: password

CONSUL_ADMIN_TOKEN:
  secretStoreId: default_store
  normalizedSecretName: ocp-05/postgres-password
```

#### External Credential Context

**External Credential Context** is a separate Effective Set context consisting of a single YAML file that the
Effective Set calculator emits for every [Credential](#credential) with `type: external`. The context is
consumed by the [External Credentials provisioning CLI](/docs/features/external-creds-provisioning-cli.md).
The context shape is a `credentials` map. Secret Store definitions and authentication are out of band - the
CLI reads them from the job environment.

The file is emitted when the Instance repository is in external mode (`/configuration/secret-stores.yml`
present). In local mode the file is not produced.

This context is located at:

```text
└── environments
    └── <cluster-name-01>
        └── <environment-name-01>
            └── effective-set
                └── external-credential
                    └── external-credentials.yaml
```

```yaml
# One entry per Credential with type: external
credentials:
  <cred-id>:
    # Mandatory
    # VALS reference string that addresses the secret. The string is a path only
    # (no `#` fragment - the CLI computes per-field paths from the Credential
    # shape). Carries the `?secret_store_id=<id>` query parameter when the
    # Credential's secretStore is not `default_store`.
    vals: string
    # Mandatory
    # Derived from Credential.create at generation time:
    #   - absent or false -> `fail_if_absent`
    #   - true            -> `create_if_absent`
    # `overwrite` is reserved for a future rotation flow and is not emitted by
    # the calculator.
    strategy: enum [fail_if_absent, create_if_absent, overwrite]
    # Emitted only when `strategy` is `create_if_absent`.
    # Omitted for `fail_if_absent` because the CLI does not write.
    #
    # Calculator-emitted Context carries the reserved marker `_generateValue`.
    # Two shapes are accepted by the CLI:
    #
    #   - Scalar `_generateValue` for a single-value credential in a store that
    #     addresses the secret directly (gcp, aws, azure).
    #
    #   - Map of named field markers for multi-field credentials, or for a
    #     single-value credential in a store that requires a named field
    #     (vault, where the secret path must carry a field segment - the
    #     calculator emits a single `value` field for that case).
    #
    # External consumers writing the same context format may substitute concrete
    # plaintext for any marker - the CLI accepts either.
    data: string | map
```

Examples:

```yaml
credentials:
  # Vault multi-field credential, default store, Credential.create: true.
  cdc-streaming-cred:
    vals: "ref+vault://kv/ocp-05/env-1/env-1-data-management/cdc/cdc-streaming-cred"
    strategy: create_if_absent
    data:
      username: _generateValue
      password: _generateValue

  # Vault single-value credential, default store, Credential.create: true.
  monitoring-token:
    vals: "ref+vault://kv/ocp-05/monitoring-token"
    strategy: create_if_absent
    data:
      value: _generateValue

  # Vault single-value credential, default store, Credential.create: false.
  consul-creds:
    vals: "ref+vault://kv/ocp-05/consul-creds"
    strategy: fail_if_absent

  # GCP single-value credential, default store, Credential.create: true.
  postgres-password:
    vals: "ref+gcpsecrets://468649328578/ocp-05--postgres-password"
    strategy: create_if_absent
    data: _generateValue

  # GCP multi-field credential, default store, Credential.create: true.
  smtp-relay-cred:
    vals: "ref+gcpsecrets://468649328578/ocp-05--smtp-relay-cred"
    strategy: create_if_absent
    data:
      username: _generateValue
      password: _generateValue

  # AWS single-value credential, named store `prod_store`, Credential.create: false.
  third-party-api-token:
    vals: "ref+awssecrets://ocp-05/third-party-api-token?region=eu-west-1&secret_store_id=prod_store"
    strategy: fail_if_absent
```

#### Pipeline context

Sensitive `e2eParameters` resolving to an [external Credential](#credential) are written as VALS references
to two file shapes in the
[Pipeline Parameter Context](/docs/features/calculator-cli.md#version-20-pipeline-parameter-context):

- `effective-set/pipeline/credentials.yaml` - the global file, containing every `e2eParameter`
  resolving to an external Credential.
- `effective-set/pipeline/<consumer-name>-credentials.yaml` - one file per consumer declared under
  `contexts.pipeline.consumers[]` in the Effective Set config. Contains the subset of `e2eParameters` that
  match the consumer's schema.

For an external-category Environment Instance these files hold the references and stay plain text. See
[Effective Set generation](#effective-set-generation).

Both shapes mirror the structure of the corresponding `e2eParameters`, with a VALS URI in place of each
sensitive value. A scalar parameter is a single `key: <vals-uri>` entry. A structured parameter keeps its
nested map or list shape, with a VALS URI at each sensitive leaf:

```yaml
<parameter-key>: <vals-uri>
<structured-parameter-key>:
  <nested-key>: <vals-uri>
```

Top-level entries are ordered alphabetically by parameter key.

The file locations are:

```text
└── environments
    └── <cluster-name>
        └── <env-name>
            └── effective-set
                └── pipeline
                    ├── credentials.yaml
                    └── <consumer-name>-credentials.yaml
```

The global file holds the references when at least one `e2eParameter` references an external Credential.
Each per-consumer file is produced when at least one parameter from the
consumer's JSON schema is routed to it under
[Consumer Specific Context of Pipeline Context](/docs/features/calculator-cli.md#consumer-specific-context-of-pipeline-context).

#### Topology context

Sensitive fields whose source [Built-in credential reference](#built-in-credential-references) resolves to
an [external Credential](#credential) are written as VALS references to
`effective-set/topology/credentials.yaml` - a file in the
[Topology Context](/docs/features/calculator-cli.md#version-20-topology-context). For an external-category
Environment Instance this file holds the references and stays plain text. See
[Effective Set generation](#effective-set-generation).

The file keeps the same shape whether it holds plain values or references, with a VALS URI at each sensitive
leaf for the external case:

```yaml
k8s_tokens:
  <namespace>: <vals-uri>
bg_domain:
  controllerNamespace:
    username: <vals-uri>
    password: <vals-uri>
```

The [Built-in credential references](#built-in-credential-references) that feed into the Topology
context are:

| Built-in credential reference              | Topology field                                                           |
|--------------------------------------------|--------------------------------------------------------------------------|
| `Namespace.credentialsId`                  | `k8s_tokens.<namespace>`                                                 |
| `Cloud.defaultCredentialsId`               | `k8s_tokens.<namespace>` (fallback when Namespace lacks `credentialsId`) |
| `BGDomain.controllerNamespace.credentials` | `bg_domain.controllerNamespace.{username,password}`                      |

The file location is:

```text
└── environments
    └── <cluster-name>
        └── <env-name>
            └── effective-set
                └── topology
                    └── credentials.yaml
```

#### EnvGene System Credentials

System credentials are credentials EnvGene jobs consume for their own operation (registry access, Git
commit and others):

| Parameter                                                                                                      | CI/CD variable                  |
|----------------------------------------------------------------------------------------------------------------|---------------------------------|
| [`self_token`](/docs/envgene-configs.md#integrationyml)                                                        | `GITHUB_TOKEN` / `GITLAB_TOKEN` |
| [`cp_discovery.gitlab.token`](/docs/envgene-configs.md#integrationyml)                                         | none                            |
| [`<registry>.{username,password}`](/docs/envgene-configs.md#registryyml)                                       | none                            |
| [`<deployer>.{username,token}`](/docs/envgene-configs.md#deployeryml)                                          | none                            |

The Credential entries live in `/configuration/credentials/credentials.yml`, except for
`<deployer>.{username,token}` whose Credential entries may also live in `deployer-creds.yml` within the
same directory as the referencing `deployer.yml`.

For parameters that have a CI/CD variable, EnvGene resolves the value by source priority:

1. From the configuration file, if the parameter is set there.
2. From the listed CI/CD variable, otherwise.

The integration, registry, and deployer parameters use the [Credential Reference](#credential-reference)
form for external Credentials, or the `envgen.creds.get('<id>').<field>` macro for local Credentials.

The Artifact Definition and Registry Definition `credentialsId` fields use the
[Built-in credential reference](#built-in-credential-references) form (bare `credId` string) regardless
of the referenced Credential's `type`.

System credentials may be local, external, or supplied directly through a CI/CD variable, mixed freely across
parameters. The single-category rule that applies to Environment Instance Credentials does not apply to system
credentials. For the two parameters that have a CI/CD variable, the environment-variable value is treated as
local-equivalent: the value is supplied directly, without a Credential object.

Example for `self_token` referencing an external Credential:

```yaml
# /configuration/integration.yml
self_token:
  $type: credRef
  credId: self-token-cred
```

```yaml
# /configuration/credentials/credentials.yml
self-token-cred:
  type: external
  remoteRefPath: /vcs/envgene-bot
```

Example for an Artifact Definition and a Registry Definition referencing the same external Credential. The
v1.0 form is shown. The v2.0 form uses `authConfig.<auth-name>.credentialsId` in the same way.

```yaml
# /configuration/artifact_definitions/env-template.yaml
registry:
  credentialsId: artifactory-cred
```

```yaml
# /regdefs/sandbox.yml
credentialsId: artifactory-cred
```

```yaml
# /configuration/credentials/credentials.yml
artifactory-cred:
  type: external
  remoteRefPath: /artifactory/qubership
  properties:
    - name: username
    - name: password
```

##### Authentication to the Secret Store

To read system credentials, EnvGene authenticates to the Secret Store. Each Credential entry selects its
store through the `secretStore` field on the [Credential](#credential) (default: `default_store`).
Authentication parameters for that store come from two sources:

- the [Secret Store](#secret-store) object in `/configuration/secret-stores.yml` for non-sensitive values.
- CI/CD variables for sensitive values.

Vault and OpenBao auth:

| Parameter        | Source              | Description                                 |
|------------------|---------------------|---------------------------------------------|
| `type`           | Secret Store object | `vault` or `openbao`                        |
| `VAULT_ADDR`     | CI/CD variable      | Server URL                                  |
| `VAULT_TOKEN`    | CI/CD variable      | Token-based authentication                  |

GCP auth:

| Parameter                                | Source              | Description                                 |
|------------------------------------------|---------------------|---------------------------------------------|
| `type`                                   | Secret Store object | `gcp`                                       |
| `GOOGLE_APPLICATION_CREDENTIALS`         | CI/CD variable      | Path to the service account key file        |
| `GOOGLE_APPLICATION_CREDENTIALS_CONTENT` | CI/CD variable      | Service account key JSON (takes precedence) |

AWS auth:

| Parameter               | Source              | Description                          |
|-------------------------|---------------------|--------------------------------------|
| `type`                  | Secret Store object | `aws`                                |
| `AWS_ACCESS_KEY_ID`     | CI/CD variable      | IAM access key ID                    |
| `AWS_SECRET_ACCESS_KEY` | CI/CD variable      | IAM secret access key                |
| `AWS_DEFAULT_REGION`    | CI/CD variable      | AWS region (for example `us-east-1`) |

Azure auth:

| Parameter             | Source              | Description                     |
|-----------------------|---------------------|---------------------------------|
| `type`                | Secret Store object | `azure`                         |
| `AZURE_TENANT_ID`     | CI/CD variable      | Azure AD tenant ID              |
| `AZURE_CLIENT_ID`     | CI/CD variable      | Service principal client ID     |
| `AZURE_CLIENT_SECRET` | CI/CD variable      | Service principal client secret |

For multi-store setups, each variable can be prefixed with `<store-id>_` so multiple stores of the same type
can coexist. See
[Store identifier and CI/CD variables](#store-identifier-and-cicd-variables).

#### `eso_support` attribute

`eso_support` is an application-side capability marker carried in the Application SBOM. It declares whether the application can be deployed via External Secrets Operator (ESO).

| Attribute   | Value                                                               |
|-------------|---------------------------------------------------------------------|
| Type        | boolean                                                             |
| Scope       | Application                                                         |
| Source      | Application SBOM                                                    |
| Required    | No                                                                  |
| Default     | `false`                                                             |
| Overridable | No - sourced from the Application SBOM and not overridden elsewhere |

See [Deciding between VALS and ESO references](#deciding-between-vals-and-eso-references) for how `eso_support` interacts with `SECRET_FLOW`.

#### `SECRET_FLOW` attribute

`SECRET_FLOW` is an environment-side attribute that selects the secret delivery flow used at deploy time for a given application.

| Attribute       | Value                                                    |
|-----------------|----------------------------------------------------------|
| Type            | enum `[ helm-values, external-values ]`                  |
| Scope           | Cloud, Namespace, Application                            |
| Discovered from | Cloud Passport                                           |
| Override levels | Cloud, Namespace, Application (in increasing precedence) |
| Required        | No                                                       |
| Default         | `helm-values` when the attribute is not set at any level |

Values:

- `helm-values` - sensitive parameters are emitted as **VALS references**
- `external-values` - sensitive parameters are emitted as **ESO references**

> [!NOTE]
> The effective `SECRET_FLOW` is computed per application. Different applications in the same environment may end up with different effective values, so a single Effective Set can mix VALS-shaped and ESO-shaped external parameters across applications.

### Environment Instance generation

The Credential sources, auto-generation of missing entries, precedence ladder, mode-dependent merging, and
local-macro rewrite are generic to all Credentials, not external-specific. See
[Credential processing](/docs/features/credential-processing.md) for the canonical treatment.

In external mode:

- Both Parent and Nested [Credential Templates](#credential-template) are rendered as the lowest sources in
  the precedence ladder.
- Entries missing from the template chain are filled by
  [Credential auto-generation](/docs/features/credential-processing.md#credential-auto-generation) with
  `type: external` and the default `remoteRefPath`.
- Local `${creds.get('<credId>').<field>}` macros are rewritten to
  [Credential References](#credential-reference) during Environment Instance generation.
- The Environment Credentials File is regenerated on every run.

### Effective Set generation

#### Deciding between VALS and ESO references

The Effective Set calculator decides between VALS and ESO reference shapes per application using the effective [`SECRET_FLOW`](#secret_flow-attribute) and the application's [`eso_support`](#eso_support-attribute):

| Effective `SECRET_FLOW` | `eso_support`     | Emitted reference shape                          |
|-------------------------|-------------------|--------------------------------------------------|
| `helm-values`           | `false` (default) | [VALS reference](#parameter-with-vals-reference) |
| `helm-values`           | `true`            | [VALS reference](#parameter-with-vals-reference) |
| not set (default)       | not set (default) | [VALS reference](#parameter-with-vals-reference) |
| `external-values`       | `true`            | [ESO reference](#parameter-with-eso-reference)   |
| `external-values`       | `false` (default) | Effective Set generation fails                   |

#### Normalization to `normalizedSecretName`

**Input:**

1. Rendered `remoteRefPath` and `credId` from the [Credential](#credential)
2. `type` from the [Secret Store](#secret-store) referenced by that Credential. It selects which normalization rules apply. Other Secret Store fields are not inputs to `normalizedSecretName`.

**Output:**

1. `normalizedSecretName` used in [VALS reference](#parameter-with-vals-reference), in [ESO reference](#parameter-with-eso-reference), and in [External Credential Context](#external-credential-context).

The algorithm is vendor-specific. Effective Set calculator applies the rules for the target store.

##### Vault

**Constraints:** Long paths are allowed. Allowed characters are `a-zA-Z0-9-/_`. Hierarchical `/` is native.

**Algorithm:**

1. Validate characters
2. `<normalizedSecretName> = <remoteRefPath>/<credId>` (no segment truncation)

##### OpenBao

OpenBao is API-compatible with Vault and uses the same normalization rules. Constraints, allowed
characters, and the algorithm above apply verbatim.

##### Azure Key Vault

**Constraints:**

1. Max name length is 127 characters
2. Allowed `a-zA-Z0-9-` (no `/`)
3. Flat names
4. `credId` length at most 32 characters

**Algorithm:**

1. Validate characters
2. Split `remoteRefPath` by `/` (up to four segments)
3. Replace `/` with `--` between segments
4. Truncate long segments per segment cap (20 characters after truncation: 14 chars + `-` + first 5 hex chars of SHA-256 of segment)
5. `<normalizedSecretName> = <normalized-remoteRefPath>--<credId>`
6. Validate total length

##### AWS Secrets Manager

**Constraints:**

1. Max name length is 512 characters
2. Allowed `a-zA-Z0-9-/_+=.@!`
3. Hierarchical `/`
4. `credId` length at most 32 characters

**Algorithm:**

1. Validate characters
2. Keep `/` between segments
3. Truncate segments longer than 119 characters (113 + `-` + SHA-256[0:5])
4. `<normalizedSecretName> = <normalized-remoteRefPath>/<credId>`
5. Validate total length

##### GCP Secret Manager

**Constraints:**

1. Max name length is 255 characters
2. Allowed `a-zA-Z0-9_-` (no `/`)
3. Flat names
4. `credId` length at most 32 characters

**Algorithm:**

1. Validate characters
2. Split by `/` and join segments with `--`
3. Truncate segments longer than 53 characters (47 + `-` + SHA-256[0:5])
4. `<normalizedSecretName> = <normalized-path>--<credId>`
5. Validate total length

#### VALS reference generation

This algorithm constructs a **vals URI** (`ref+...`) for a sensitive parameter resolving to an external
[Credential](#credential). It is invoked by the Effective Set calculator while building:

- **Deployment context** - for each parameter in `deployParameters` whose value is a
  [Credential Reference](#credential-reference) pointing at an external Credential, when the
  application's effective [`SECRET_FLOW`](#secret_flow-attribute) is `helm-values` (see
  [Deciding between VALS and ESO references](#deciding-between-vals-and-eso-references)).
- **Pipeline context** - for each sensitive `e2eParameter` of the Cloud Environment Instance whose
  value is a Credential Reference pointing at an external Credential. The `SECRET_FLOW`
  applicability check does not apply to this context.
- **Topology context** - for each Topology field whose source
  [Built-in credential reference](#built-in-credential-references) resolves to an external Credential. The
  `SECRET_FLOW` applicability check does not apply.

Each input parameter becomes one YAML string value, a vals URI. The placement of the URI within the
Effective Set output is determined by the invoking context.

**Inputs (per target parameter):**

1. The parameter key.
2. The resolved [Credential Reference](#credential-reference).
3. The rendered [Credential](#credential) for that `credId`.
4. The [Secret Store](#secret-store) entry referenced by the Credential's `secretStore`.

> [!NOTE]
> Step 1 (normalization) and step 3 (base URI plus multi-store query) below are reused by
> [External Credential Context `credentials` entry generation](#external-credential-context-credentials-entry-generation),
> which builds VALS references for a different output and without a Credential Reference (no fragment suffix).

**Algorithm:**

1. Compute `normalizedSecretName` using [Normalization to `normalizedSecretName`](#normalization-to-normalizedsecretname). If normalization fails, fail the Effective Set generation.

2. Determine the **URI fragment** (or absence of fragment) from the Credential shape and the [Credential Reference](#credential-reference):

   - **The reference has `property`** (multi-field credentials):
     - Validate that `property` equals one of the `name` values in `Credential.properties`. If it does not, fail the Effective Set generation.
     - Build the fragment from that **reference** value: `#/<property>` (for example `#/username`, `#/password`). Do not invent the fragment from `Credential.properties` alone without the Credential Reference.
   - **The reference has no `property`** (single-value credentials):
     - Validate that referenced Credential has **no** `properties`. If it has, fail the Effective Set generation.
     - Choose the fragment from the [Secret Store](#secret-store) `type` (the reference does not supply `property`):
       - **`vault`, `openbao`**: use `#/value` as the logical key for the single JSON field vals should read.
       - **`azure`, `aws`, `gcp`**: the secret is treated as plain text. **Omit** the `#/...` fragment entirely.

3. Build the **vals URI** by concatenating, in order, a **base URI** (scheme, host path, and store-specific
   segments), a **multi-store query** for the target [Secret Store](#secret-store), and the **fragment
   suffix** from step 2:

   - **Base URI** depends on the [Secret Store](#secret-store) `type` (use `normalizedSecretName` from step 1 and fields from the Secret Store):
     - **`vault`:** `ref+vault://<mountPath>/data/<normalizedSecretName>` (`mountPath` = KV mount, for example `secret`). The `/data/` infix is the KV v2 read path segment.
     - **`openbao`:** `ref+openbao://<mountPath>/data/<normalizedSecretName>`. Same composition as `vault`, with the `ref+openbao://` scheme.
     - **`azure`:** `ref+azurekeyvault://<vaultName>/<normalizedSecretName>` (`vaultName` from the Secret Store).
     - **`aws`:** `ref+awssecrets://<normalizedSecretName>?region=<region>` (`region` from the Secret Store as a query parameter).
     - **`gcp`:** `ref+gcpsecrets://<projectId>/<normalizedSecretName>` (`projectId` from the Secret Store).

   - **Multi-store query:** append `?secret_store_id=<Credential.secretStore>` when `Credential.secretStore` is
     not `default_store`. Otherwise, the multi-store query is empty. For `aws`, the base URI already carries
     `?region=<region>`, so use `&secret_store_id=<id>` instead. The provisioning CLI uses this query to look up
     the right per-store CI/CD variable prefix (see
     [Store identifier and CI/CD variables](#store-identifier-and-cicd-variables)). VALS Argo recognizes the
     same query parameter at deploy time for multi-store routing.

   - **Fragment suffix:** whatever step 2 produced as the string starting with `#` (for example `#/username` or `#/value`). If step 2 said to **omit** the fragment (single-value plain text on Azure, AWS, or GCP), the suffix is empty - the final URI has no `#/...` part.

   - **Final URI:** `base URI` + `multi-store query` + `fragment suffix`.

4. Produce `<parameter-key>: "<vals-uri>"` (string scalar). The exact key is the same path as in the
   source parameter (for example `global.secrets.streamingPlatform.username`). Placement in the
   Effective Set output is the responsibility of the invoking context.

#### ESO reference generation

This applies while the Effective Set calculator builds the **deployment context** for a given application:

1. The effective [`SECRET_FLOW`](#secret_flow-attribute) for the application must be `external-values`, and the application must declare [`eso_support: true`](#eso_support-attribute) in its SBOM (see [Deciding between VALS and ESO references](#deciding-between-vals-and-eso-references)).
2. Only parameters whose values are [Credential References](#credential-reference) pointing at an [external Credential](#credential) are transformed.

The emitted shape per parameter is the object described under [Parameter with ESO reference](#parameter-with-eso-reference).

**Inputs (per target parameter in the deployment context):**

1. The parameter key.
2. The resolved [Credential Reference](#credential-reference).
3. The rendered [Credential](#credential) for that `credId`.
4. The [Secret Store](#secret-store) entry referenced by the Credential's `secretStore`.

**Algorithm:**

1. Compute `normalizedSecretName` using [Normalization to `normalizedSecretName`](#normalization-to-normalizedsecretname). If normalization fails, fail the Effective Set generation.

2. Set `secretStoreId` to `Credential.secretStore`.

3. Set `secretKeys` according to the Credential shape and the [Credential Reference](#credential-reference):

   - **The reference has `property`** (multi-field credentials):
     - Validate that `property` equals one of the `name` values in `Credential.properties`. If it does not, fail the Effective Set generation.
     - Set `secretKeys` to a one-element list using that **reference** value: `- remoteKeyName: <property>`.

   - **The reference has no `property`** (single-value credentials):
     - Validate that referenced Credential has **no** `properties`. If it has, fail the Effective Set generation.
     - Do **not** set a `secretKeys` block.

4. Emit the deployment value at the same path as the source parameter. For multi-field credentials include `secretKeys`; for single-value credentials emit only `secretStoreId` and `normalizedSecretName`.

   ```yaml
   # Multi-field
   <parameter-key>:
     secretStoreId: <from step 2>
     normalizedSecretName: <from step 1>
     secretKeys: <from step 3>

   # Single-value
   <parameter-key>:
     secretStoreId: <from step 2>
     normalizedSecretName: <from step 1>
   ```

#### External Credential Context `credentials` entry generation

This applies while the Effective Set calculator builds the
**[External Credential Context](#external-credential-context)**. The emitted shape per `credId` is the YAML
schema shown under [External Credential Context](#external-credential-context).

**Inputs (for each external Credential):**

1. The rendered [Credential](#credential).
2. The [Secret Store](#secret-store) entry referenced by the Credential's `secretStore`.

**Algorithm:**

1. Select every [Credential](#credential) that is `type: external`. If there are none, the External
   Credential Context is not produced.

2. For each selected Credential, build the entry as follows.

   **`vals`** is built by reusing [VALS reference generation](#vals-reference-generation) sub-steps:

   1. Apply step 1 to compute `normalizedSecretName`.
   2. Apply the **Base URI** and **Multi-store query** sub-components of step 3, joined in order. The
      **Fragment suffix** sub-component is **empty** for the Context - it addresses the secret as a whole, and the
      CLI computes per-field paths from the Credential shape and from `data`.

   **`strategy`** is derived from `Credential.create`:

   | `Credential.create`   | Emitted `strategy` |
   |-----------------------|--------------------|
   | absent or `false`     | `fail_if_absent`   |
   | `true`                | `create_if_absent` |

   The `overwrite` strategy is reserved for a future rotation flow and is not emitted by the calculator in this
   release. The CLI accepts it for forward compatibility (see [Credential provisioning](#credential-provisioning)).

   **`data`** is emitted only when `strategy` is `create_if_absent`. For `fail_if_absent`, omit the `data`
   field entirely - the CLI does not write, so `data` has no use. When emitted, the value is the reserved
   marker `_generateValue`, packaged according to the Credential and Secret Store shape:

   - **Multi-field Credential** (`Credential.properties` is present): emit a map with one entry per property
     `name`, each value set to `_generateValue`.
   - **Single-value Credential** in a store that addresses the secret directly (`gcp`, `aws`, `azure`): emit the
     scalar marker `_generateValue`.
   - **Single-value Credential** in `vault` or `openbao` (the KV path must carry a field segment): emit a map
     with a single `value` field set to `_generateValue`. The `value` field name matches the convention used
     by [VALS reference generation](#vals-reference-generation) for single-value secrets in these stores.

3. Write the `credentials` map from step 2 to `external-credentials.yaml` at the path defined in
   [External Credential Context](#external-credential-context).

#### Pipeline context generation

For each sensitive `e2eParameter` whose value is a [Credential Reference](#credential-reference)
resolving to an external Credential, the Effective Set calculator constructs a VALS URI (see
[VALS reference generation](#vals-reference-generation)) and places it at the parameter key in:

1. The global file `effective-set/pipeline/credentials.yaml`.
2. Each per-consumer file `effective-set/pipeline/<consumer-name>-credentials.yaml` where the
   parameter key matches the consumer's schema.

Output ordering is deterministic. The global file holds the references when at least one `e2eParameter`
resolves to an external Credential. Each per-consumer file is produced when at
least one parameter from the consumer's JSON schema is routed to it under
[Consumer Specific Context of Pipeline Context](/docs/features/calculator-cli.md#consumer-specific-context-of-pipeline-context).

#### Topology context generation

For each Topology field whose source [Built-in credential reference](#built-in-credential-references)
resolves to an external Credential, the Effective Set calculator constructs a VALS URI (see
[VALS reference generation](#vals-reference-generation)) and places it at the field path defined in
[Topology context](#topology-context).

The file holds the references at `effective-set/topology/credentials.yaml` when at least one Topology field
resolves to an external Credential.

### Credential provisioning

Provisioning is the act of materializing each external [Credential](#credential) in its target
[Secret Store](#secret-store). The Effective Set calculator does not perform writes - it emits the
[External Credential Context](#external-credential-context) describing what to provision. A dedicated CLI reads
that context and applies the strategy attached to each entry.

The CLI is specified in [External Credentials provisioning CLI](/docs/features/external-creds-provisioning-cli.md).
This section describes how EnvGene generates the context and invokes the CLI.

#### Invocation scenarios

EnvGene invokes the CLI in apply mode inside the
[`generate_effective_set`](/docs/envgene-pipelines.md) job, once per Environment Instance, after the calculator
writes the External Credential Context. External consumers can produce the same context format (hand-authored or
generated by a non-EnvGene system) and run the CLI directly.

EnvGene skips the invocation in two cases:

- The Environment Instance contains no external Credentials.
- [`EXTERNAL_CREDENTIAL_PROVISIONING`](/docs/instance-pipeline-parameters.md#external_credential_provisioning) is
  `skip`.

The calculator still writes the External Credential Context in both cases. Only the CLI call is skipped, so no
Credential is created, no created Credential is validated, and no Secret Store is read. Set
`EXTERNAL_CREDENTIAL_PROVISIONING` to `skip` to obtain the context without touching the store. This is the mode used
during migration to external Credentials, when the target Secret Store is not yet populated and a later step
provisions the Credentials once their values are available.

#### Strategy derivation

Per-entry strategies and their semantics are defined by the calculator in
[External Credential Context `credentials` entry generation](#external-credential-context-credentials-entry-generation)
and executed by the
[CLI strategy enum](/docs/features/external-creds-provisioning-cli.md#strategy-enum).

#### Store identifier and CI/CD variables

The operator sets per-store authentication variables on the EnvGene Instance repository before running the
pipeline:
[`VAULT_TOKEN`](/docs/envgene-repository-variables.md#vault_token),
[`GOOGLE_APPLICATION_CREDENTIALS`](/docs/envgene-repository-variables.md#google_application_credentials) or
[`GOOGLE_APPLICATION_CREDENTIALS_CONTENT`](/docs/envgene-repository-variables.md#google_application_credentials_content),
[`AWS_ACCESS_KEY_ID`](/docs/envgene-repository-variables.md#aws_access_key_id),
[`AWS_SECRET_ACCESS_KEY`](/docs/envgene-repository-variables.md#aws_secret_access_key). For Credentials
referencing a non-default store, the CLI reads the prefixed variants (`<id>_VAULT_TOKEN`, and so on) - see
[Secret Store](#secret-store) and
[CLI environment variables](/docs/features/external-creds-provisioning-cli.md#environment-variables).

#### Phases and failure handling

A pre-flight or dry-run failure short-circuits the CLI before any write and fails the job. Per-credential
failures during processing do not stop the run - the CLI continues and exits non-zero at the end. EnvGene
propagates the CLI exit code as the job result. See
[CLI behaviour](/docs/features/external-creds-provisioning-cli.md#behaviour) for phase details.

### KV Store Structure

The location of a Credential within the KV Store structure is determined at the moment the Credential is created, that is, during the deployment of the system/application that the Credential describes.

```text
├── services
└── <cluster-name>
    └── <environment-name>
          └── <namespace>
              └── <application>
```

Example:

```text
├── services
|   └── artfactoryqs-admin
└── ocp-05
    └── platform-01
          └── platform-01-dbaas
              └── dbaas
```

### Credential in BG Deployment Cases

> [!WARNING]
> A description of handling external Credentials in BG Deployment Cases will be added later.

### Use Cases

#### User facing

1. Adding a sensitive parameter
2. Deleting a sensitive parameter
3. Modifying the value of a sensitive parameter (out of scope for EnvGene)
4. Migration from local to VALS/ESO
5. Migration from VALS to ESO
6. Secret store adding

#### System

1. Environment Instance: External Credential Template rendering
   1. `remoteRefPath` is set
   2. `remoteRefPath` default value is used
2. Environment Instance: Credential file generation
   1. Local only
   2. External only
3. Environment Instance: Cloud Passport processing
   1. Local only
   2. External only (including `SECRET_FLOW` discovery from the Cloud Passport)
4. Environment Instance: Env-specific paramSet processing
   1. Local only
   2. External only
5. Effective Set: Deployment Context generation

   > [!NOTE]
   > Subcase **4** below applies to a **multi-application** deployment context within a single Effective Set.
   > Each application is local-only or external-only, and for external applications the effective [`SECRET_FLOW`](#secret_flow-attribute)
   > may differ across applications, so the combined output of one Effective Set can mix VALS-shaped and ESO-shaped external parameters across applications.

   1. Local only
   2. External VALS only (vault, Azure, aws, gcp) * (multiple, single property)
   3. External ESO only (vault, Azure, aws, gcp) * (multiple, single property)
   4. External VALS + ESO across applications (vault, Azure, aws, gcp) * (multiple, single property)
6. Effective Set: External Credential Context generation (vault, Azure, aws, gcp) * (multiple, single property)
7. Effective Set: Secret Store configuration
   1. Single
   2. Multiple
8. Effective Set: `SECRET_FLOW` resolution
   1. Discovered from Cloud Passport only
   2. Override at Cloud level

### Validation

> [!NOTE]
> Schema validation of all EnvGene objects and configuration files referenced in this document is assumed (per
> their JSON schemas under `/schemas/`). The rules below are semantic checks applied on top of schema validation.
>
> Violations of any rule below fail the corresponding generation stage, unless the rule is explicitly marked as
> a warning.
>
> When a rule fails, EnvGene emits a human-readable error identifying the offending object(s), the violated rule,
> and enough context to act on it. This is implied for every rule below and is not repeated per rule.

#### During Environment Instance generation

1. **Reference resolution.** Every [Credential Reference](#credential-reference) in `deployParameters` or
   `e2eParameters`, and every [Built-in credential reference](#built-in-credential-references), resolves to a
   [Credential](#credential) entry in the [Environment Credentials File](/docs/envgene-objects.md#credential-file).

2. **Single category per Instance repository.** Every [Credential](#credential) in the Instance repository is
   of the mode's category: all local when `/configuration/secret-stores.yml` is absent, all external when the
   file is present. The categories are not mixed within the Instance repository. Different Instance
   repositories built from the same template may differ.

3. **Orphan check.** Every rendered external [Credential](#credential) is referenced by at least one
   [Credential Reference](#credential-reference) or
   [Built-in credential reference](#built-in-credential-references). Violation surfaces a warning and does not
   fail Environment Instance generation.

4. **No external credentials in runtime context.** No [Credential Reference](#credential-reference)
   (`$type: credRef`) appears in `technicalConfigurationParameters`. The runtime context does not support
   sensitive parameters via external Credentials.

5. **External-mode credential restrictions.** `vaultAppRole` is not externalizable; a sensitive parameter
   value referencing an external Credential must be a whole-value reference; and the deprecated key-form
   macros `#creds` / `#credscl` / `#credsns` are not supported. Each fails Environment Instance generation.
   For the formal rules and cases see
   [External-mode credential restrictions](/docs/features/credential-processing.md#external-mode-credential-restrictions).

#### During Effective Set generation

1. **Secret store binding.** Every `Credential.secretStore` matches an entry in
   `/configuration/secret-stores.yml`.

2. **Normalization.** Normalization to `normalizedSecretName` succeeds for every used [Credential](#credential)
   under the character-set, per-segment, and total-length constraints of the target [Secret Store](#secret-store)
   type.

3. **SECRET_FLOW domain.** The effective [`SECRET_FLOW`](#secret_flow-attribute) of every application is a value
   from `[ helm-values, external-values ]`.

4. **ESO capability gate.** Every application with effective `SECRET_FLOW = external-values` has
   [`eso_support`](#eso_support-attribute) set to `true`.

5. **Credential Reference property shape.** Every [Credential Reference](#credential-reference) with
   `property: <p>` resolves to a [Credential](#credential) whose `properties` list contains an entry with
   `name: <p>`. Every Credential Reference without `property` resolves to a Credential without `properties`
   (single-value).

6. **Built-in credential reference property shape.** When a Built-in credential reference resolves to an
   external Credential, the Credential's `properties` describe the same fields the reference reads.
   A reference that reads one value matches a Credential without `properties`. A reference that reads
   multiple named fields matches a Credential whose `properties` lists every required name. Per-reference
   fields are documented in the [Built-in credential references](#built-in-credential-references) section.

7. **No sensitive values in runtime context.** No value resolved through a credential macro (`creds.get`) or a
   Credential Reference (`$type: credRef`) is in `technicalConfigurationParameters`, including the `runtime`
   section of [Custom Params](/docs/instance-pipeline-parameters.md#custom_params). The check applies in local
   mode and in external mode. The error names the namespace, the parameter keys, and, for
   `technicalConfigurationParameters`, the application, never the values.

#### During credential provisioning

These checks are performed by the
[External Credentials provisioning CLI](/docs/features/external-creds-provisioning-cli.md), not by the Effective
Set calculator. Failures surface in the [`generate_effective_set`](/docs/envgene-pipelines.md) job log and fail
the job. See [CLI behaviour](/docs/features/external-creds-provisioning-cli.md#behaviour) for exact phase
semantics.

1. **CI/CD variables present.** For every distinct Secret Store referenced by `vals` fields in the External
   Credential Context, the corresponding environment variables (see
   [Store identifier and CI/CD variables](#store-identifier-and-cicd-variables)) are present in the job
   environment.

2. **Store authentication.** Every referenced Secret Store accepts authentication with its environment
   variables.

3. **Per-strategy prerequisite.** Every `credentials` entry satisfies the prerequisite check defined for its
   `strategy`: existence for `fail_if_absent`, write authorization for `create_if_absent` and `overwrite`.

A per-credential prerequisite failure does not stop the run. The CLI continues with the remaining entries and
exits non-zero at the end.

#### During system credentials read

These rules fire whenever EnvGene reads a [system Credential](#envgene-system-credentials), in any operation
that consumes system credentials (Environment Instance generation, artifact downloads, CMDB integration,
Git operations, and others).

1. **System Credential creation flag.** No system Credential declares `create: true`. System credentials
   are pre-created by the user in the external Secret Store, so they are not included in the
   [External Credential Context](#external-credential-context) creation entries.

#### During CMDB import

1. **No external credentials.** The Environment Instance being imported contains no [Credentials](#credential)
   with `type: external`.

#### During Credential Rotation

1. **Local Instance repository only.** Credential rotation is supported only in local mode
   (`/configuration/secret-stores.yml` absent). When a rotation request runs against an Instance repository in
   external mode, the step fails at entry with a single error directing the operator to the
   [Secret Store](#secret-store) rotation mechanism. No per-credential processing happens.

2. **No external credentials.** In local mode, every target [Credential](#credential) has
   `type: usernamePassword` or `type: secret`. External Credentials are not rotatable by EnvGene. Rotation must
   be performed at the [Secret Store](#secret-store) directly.

### To Do

1. Support Blue-Green deployment cases
2. Support template composition

## Open questions

1. Notation unification. Today the `envgen.creds.get('<id>').<field>` macro is used for local Credentials
   and `$type: credRef` is used for external Credentials. Whether to converge on a single notation, and if
   so, in which direction.
