# Template Macros

- [Template Macros](#template-macros)
  - [Macro resolution scope](#macro-resolution-scope)
  - [Jinja Macros](#jinja-macros)
    - [`templates_dir`](#templates_dir)
    - [`current_env.name`](#current_envname)
    - [`current_env.tenant`](#current_envtenant)
    - [`current_env.cloud`](#current_envcloud)
    - [`current_env.cloudNameWithCluster`](#current_envcloudnamewithcluster)
    - [`current_env.cmdb_name`](#current_envcmdb_name)
    - [`current_env.cmdb_url`](#current_envcmdb_url)
    - [`current_env.description`](#current_envdescription)
    - [`current_env.owners`](#current_envowners)
    - [`current_env.env_template`](#current_envenv_template)
    - [`current_env.additionalTemplateVariables`](#current_envadditionaltemplatevariables)
    - [`current_env.cloud_passport`](#current_envcloud_passport)
    - [`current_env.solution_structure`](#current_envsolution_structure)
    - [`current_env.composite_topology`](#current_envcomposite_topology)
    - [`current_env.cluster.name`](#current_envclustername)
    - [`current_env.cluster.cloud_api_protocol`](#current_envclustercloud_api_protocol)
    - [`current_env.cluster.cloud_api_url`](#current_envclustercloud_api_url)
    - [`current_env.cluster.cloud_api_port`](#current_envclustercloud_api_port)
    - [`current_env.cluster.cloud_public_url`](#current_envclustercloud_public_url)
    - [`namespace_by_deploy_postfix`](#namespace_by_deploy_postfix)
    - [`appdefs.overrides`](#appdefsoverrides)
    - [`regdefs.overrides`](#regdefsoverrides)
  - [Calculator command-line tool macros](#calculator-command-line-tool-macros)
    - [`APPLICATION_NAME`](#application_name)
    - [`NAMESPACE`](#namespace)
    - [`CLOUDNAME`](#cloudname)
    - [`TENANTNAME`](#tenantname)
    - [`CLOUD_API_HOST`](#cloud_api_host)
    - [`CLOUD_PRIVATE_HOST`](#cloud_private_host)
    - [`CLOUD_PUBLIC_HOST`](#cloud_public_host)
    - [`CLOUD_PROTOCOL`](#cloud_protocol)
    - [`CLOUD_API_PORT`](#cloud_api_port)
    - [`PRIVATE_GATEWAY_URL`](#private_gateway_url)
    - [`PUBLIC_GATEWAY_URL`](#public_gateway_url)
    - [`API_DBAAS_ADDRESS`](#api_dbaas_address)
    - [`DBAAS_AGGREGATOR_ADDRESS`](#dbaas_aggregator_address)
    - [`DBAAS_AGGREGATOR_USERNAME`](#dbaas_aggregator_username)
    - [`DBAAS_AGGREGATOR_PASSWORD`](#dbaas_aggregator_password)
    - [`DBAAS_ENABLED`](#dbaas_enabled)
    - [`MAAS_INTERNAL_ADDRESS`](#maas_internal_address)
    - [`MAAS_EXTERNAL_ROUTE`](#maas_external_route)
    - [`MAAS_CREDENTIALS_USERNAME`](#maas_credentials_username)
    - [`MAAS_CREDENTIALS_PASSWORD`](#maas_credentials_password)
    - [`MAAS_ENABLED`](#maas_enabled)
    - [`VAULT_ADDR`](#vault_addr)
    - [`PUBLIC_VAULT_URL`](#public_vault_url)
    - [`VAULT_TOKEN`](#vault_token)
    - [`VAULT_ENABLED`](#vault_enabled)
    - [`CONSUL_URL`](#consul_url)
    - [`CONSUL_PUBLIC_URL`](#consul_public_url)
    - [`CONSUL_ADMIN_TOKEN`](#consul_admin_token)
    - [`CONSUL_ENABLED`](#consul_enabled)
    - [`ORIGIN_NAMESPACE`](#origin_namespace)
    - [`PEER_NAMESPACE`](#peer_namespace)
    - [`CONTROLLER_NAMESPACE`](#controller_namespace)
    - [`BG_CONTROLLER_URL`](#bg_controller_url)
    - [`BG_CONTROLLER_LOGIN`](#bg_controller_login)
    - [`BG_CONTROLLER_PASSWORD`](#bg_controller_password)
    - [`BASELINE_ORIGIN`](#baseline_origin)
    - [`BASELINE_PEER`](#baseline_peer)
    - [`BASELINE_CONTROLLER`](#baseline_controller)
    - [`PUBLIC_IDENTITY_PROVIDER_URL`](#public_identity_provider_url)
    - [`PRIVATE_IDENTITY_PROVIDER_URL`](#private_identity_provider_url)
  - [Credential Macro and Credential Reference](#credential-macro-and-credential-reference)
    - [Local credentials via `creds.get`](#local-credentials-via-credsget)
    - [External Credentials via Credential Reference](#external-credentials-via-credential-reference)
  - [Deprecated Macros](#deprecated-macros)
    - [Deprecated Jinja Macros](#deprecated-jinja-macros)
      - [`environment.environmentName`](#environmentenvironmentname)
      - [`tenant`](#tenant)
      - [`cloud`](#cloud)
      - [`deployer`](#deployer)
    - [Deprecated Credential Macros](#deprecated-credential-macros)
      - [`${envgen.creds.get('<cred-id>').username|password|secret}`](#envgencredsgetcred-idusernamepasswordsecret)
      - [`${cmdb.creds.get('<cred-id>').username|password|secret}`](#cmdbcredsgetcred-idusernamepasswordsecret)
    - [Deprecated Calculator CLI macros](#deprecated-calculator-cli-macros)
      - [`BASELINE_PROJ`](#baseline_proj)

This documentation lists the macros that can be used in environment templates and environment-specific
parameter sets. There are two kinds:

- Jinja macros (`{{ ... }}`), resolved when the Environment Instance is generated
- calculator macros (`${...}`), resolved later when the Effective Set is calculated.

The two resolve under different rules, described in [Macro resolution scope](#macro-resolution-scope).

## Macro resolution scope

A calculator `${...}` macro resolves at Effective Set time against a binding set by the parameter's level
(the object it sits on: tenant, cloud, namespace, or application) and its context (deploy, pipeline, or
runtime). A parameter can reference a macro from its own level or a level above it, never from a level
below, and only from its own context.

A Jinja `{{ ... }}` macro is different: it resolves once at generation with the full `current_env`, so it has
no level or context split.

The same rules cover the variables you define. Set a parameter, then reference it from another with `${...}`,
as long as both share a level and a context.

Each predefined calculator macro below notes its level. All of them are provided in the deploy context, so
they resolve in a deploy (`deployParameters`) parameter but not in a pipeline (`e2eParameters`) or runtime
(`technicalConfigurationParameters`) parameter.

## Jinja Macros

These Jinja macros are rendered at the stage of [Environment Instance](/docs/envgene-objects.md#environment-instance-objects) generation and are present in it as rendered values.

The usage rules for these macros are limited by the Jinja engine.

### `templates_dir`

---
**Description:** Absolute path to the templates directory. Automatically generated as either:

- `${CI_PROJECT_DIR}/templates/` (for GitLab)
- `${GITHUB_WORKSPACE}/templates/` (for GitHub)

using the respective platform's CI variables. This macro is used in [Template Descriptor](/docs/envgene-objects.md#template-descriptor) to include solution component templates, such as [Tenant](/docs/envgene-objects.md#tenant-template), [Cloud](/docs/envgene-objects.md#cloud-template) and [Namespace](/docs/envgene-objects.md#namespace-template) templates

**Type:** string

**Default Value:**

- `${CI_PROJECT_DIR}/templates/` (for GitLab)
- `${GITHUB_WORKSPACE}/templates/` (for GitHub)

**Basic usage:**

```yaml
tenant: "{{ templates_dir }}/env_templates/composite/tenant.yml.j2"
```

**Usage in sample:** [Sample](/docs/samples/template-repository/templates/env_templates/simple.yaml)

### `current_env.name`

---
**Description:** The name of the Environment being generated. Primarily sourced from `inventory.environmentName` in the [Environment Inventory](/docs/envgene-configs.md#env_definitionyml). Falls back to `<environmentName>` folder name in the path `/environments/<clusterName>/<environmentName>/` of the Environment for which the generation is being executed.

**Type:** string

**Default Value:** `<environmentName>` from the Environment path structure

**Basic usage:**

```yaml
name: "{{current_env.name }}-oss"
```

**Usage in sample:** [Sample](/docs/samples/template-repository/templates/env_templates/composite/oss.yml.j2)

### `current_env.tenant`

---
**Description:** Name of Tenant for environment. The value is obtained from `inventory.tenantName` in the [Environment Inventory](/docs/envgene-configs.md#env_definitionyml).

**Type:** string

**Default Value:** `""`

**Basic usage:**

```yaml
name: "{{ current_env.tenant }}"
```

**Usage in sample:** [Sample](/docs/samples/template-repository/templates/env_templates/simple/tenant.yml.j2)

### `current_env.cloud`

---
**Description:** Name of the Environment's Cloud. Primarily sourced from `inventory.cloudName` in [Environment Inventory](/docs/envgene-configs.md#env_definitionyml). Falls back to [`current_env.name`](#current_envname) with hyphens converted to underscores (`-` → `_`).

**Type:** string

**Default Value:** `current_env.name.replace("-","_")`

**Basic usage:**

```yaml
name: "{{ current_env.cloud }}"
```

**Usage in sample:** [Sample](/docs/samples/template-repository/templates/env_templates/simple/cloud.yml.j2)

### `current_env.cloudNameWithCluster`

---
**Description:** Name of the Environment's Cloud incorporating cluster and environment names. Used to generate environment-specific Cloud names. Generated using these rules:

1. Uses `inventory.cloudName` value from [Environment Inventory](/docs/envgene-configs.md#env_definitionyml) if defined
2. When `inventory.cloudPassport` in [Environment Inventory](/docs/envgene-configs.md#env_definitionyml) if defined:
   `(<inventory.cloudPassport> + '_' + <current_env.name>).replace("-", "_")`
3. Otherwise combines:
   `(<clusterName> + '_' + <current_env.name>).replace("-", "_")`

Notes:

- `current_env.name` refers to the [macro](#current_envname)
- `clusterName` is folder name in the path `/environments/<clusterName>/<environmentName>/` of the Environment for which the generation is being executed.

**Type:** string

**Default Value:** `(<clusterName> + '_' + <current_env.name>).replace("-", "_")`

**Basic usage:**

```yaml
name: "{{ current_env.cloudNameWithCluster }}"
```

**Usage in sample:** [Sample](/docs/samples/template-repository/templates/env_templates/simple/cloud.yml.j2)

### `current_env.cmdb_name`

---
**Description:** Name of external CMDB system where the Environment Instance can be imported. Used by EnvGene extensions (not part of EnvGene Core) that implement integration with various CMDB systems. Value is obtained from `inventory.deployer` in the [Environment Inventory](/docs/envgene-configs.md#env_definitionyml).

**Type:** string

**Default Value:** None

**Basic usage:**

```yaml
CMDB-NAME: "{{ current_env.cmdb_name }}"
```

**Usage in sample:** TBD

### `current_env.cmdb_url`

---
**Description:** Name of external CMDB system where the Environment Instance can be imported. Used by EnvGene extensions (not part of EnvGene Core) that implement integration with various CMDB systems. Value is **calculated** from `inventory.deployer` in the [Environment Inventory](/docs/envgene-configs.md#env_definitionyml).

**Type:** string

**Default Value:** None

**Basic usage:**

```yaml
CMDB-URL: "{{ current_env.current_env.cmdb_url }}"
```

**Usage in sample:** TBD

### `current_env.description`

---
**Description:** Description of Environment. Value is obtained from `inventory.description` in the [Environment Inventory](/docs/envgene-configs.md#env_definitionyml).

**Type:** string

**Default Value:** `""`

**Basic usage:**

```yaml
description: "{{ current_env.description }}"
```

**Usage in sample:** [Sample](/docs/samples/template-repository/templates/env_templates/simple/tenant.yml.j2)

### `current_env.owners`

---
**Description:** Owners of Environment. Value is obtained from `inventory.owners` in the [Environment Inventory](/docs/envgene-configs.md#env_definitionyml).

**Type:** string

**Default Value:** `""`

**Basic usage:**

```yaml
owners: "{{ current_env.owners }}"
```

**Usage in sample:** [Sample](/docs/samples/template-repository/templates/env_templates/simple/tenant.yml.j2)

### `current_env.env_template`

---
**Description:** Name Template in Template artifact used for generation. Value is obtained from `envTemplate.name` in the [Environment Inventory](/docs/envgene-configs.md#env_definitionyml).

**Type:** string

**Default Value:** None

**Basic usage:**

```yaml
TEMPLATE_NAME: "{{ current_env.env_template }}"
```

**Usage in sample:** TBD

### `current_env.additionalTemplateVariables`

---
**Description:** Hashable to pass additional parameters for template rendering. Values is obtained from `envTemplate.additionalTemplateVariables` in the [Environment Inventory](/docs/envgene-configs.md#env_definitionyml).

**Type:** HashMap

**Default Value:** `{}`

**Basic usage:**

```yaml
deployParameters:
  INSTANCES_LEVEL_VAR_GLOBAL: "{{ current_env.additionalTemplateVariables.GLOBAL_LEVEL_PARAM1 }}"
  INSTANCES_LEVEL_VAR_CLOUD: "{{ current_env.additionalTemplateVariables.CLOUD_LEVEL_PARAM1 }}"
```

**Usage in sample:** [Sample](/docs/samples/template-repository/templates/env_templates/composite/bss.yml.j2)

### `current_env.cloud_passport`

---
**Description:** Hashable with values from [Cloud Passport](/docs/envgene-objects.md#cloud-passport) defined in `inventory.cloudPassport` in the [Environment Inventory](/docs/envgene-configs.md#env_definitionyml).

**Type:** HashMap

**Default Value:** `{}`

**Basic usage:**

```yaml
{% if current_env.cloud_passport.cloud.CLOUD_PUBLIC_HOST is defined %}
  e2eParameters:
    CLOUD_PUBLIC_HOST_E2E: "{{ current_env.cloud_passport.cloud.CLOUD_PUBLIC_HOST}}"
{% else %}
  e2eParameters: {}
{% endif %}
```

**Usage in sample:** TBD

### `current_env.solution_structure`

---
**Description:** A hashable with values describing the structure of the solution - its composition by applications and the mapping of these applications to namespaces. The variable has the following structure:

```yaml
<application-name-A>:
  <deploy-postfix-A>:
    version: <application-version-A>
    namespace: <namespace-A>
<application-name-B>:
  <deploy-postfix-B>:
    version: <application-version-B>
    namespace: <namespace-B>
  <deploy-postfix-C>:
    version: <application-version-C>
    namespace: <namespace-C>
```

The variable is obtained by transforming the file defined in the path `/environments/<CLUSTER-NAME>/<ENV-NAME>/Inventory/solution-descriptor/sd.yaml`.

The value of the `namespace` attribute in this variable is obtained from the `name` attribute of the **already rendered** `Namespace` object. The definition of the object is located at `/environments/<CLUSTER-NAME>/<ENV-NAME>/Inventory/solution-descriptor/sd.yaml`. If the corresponding `Namespace` object is not found, the `namespace` value is set to `Null`.

The value of the `<application-name>`, `<deploy-postfix>` and `version` in this variable is obtained from the SD.

**Type:** HashMap

**Default Value:** `{}`

**Basic usage:**

```yaml
  deployParameters:
{% if 'billing-app' in current_env.solution_structure %}
    param: value-1
{% else %}
    param: value-2
{% endif %}
```

```yaml
  deployParameters:
    oss_ns: "{{ current_env.solution_structure['oss-app]['oss'].namespace }}"
```

**Usage in sample:**

- [Sample template](/docs/samples/template-repository/templates/env_templates/composite/bss.yml.j2)

### `current_env.composite_topology`

---
**Description:** A hashable describing the resolved composite topology of the environment - its baseline plus
satellites, with each member carrying its rendered namespace names. The variable has the following
structure:

```yaml
# Mandatory
baseline:
  # Mandatory
  originNamespace: <baseline-origin-ns>
  # Optional
  # Present only when the baseline member is a Blue-Green domain
  peerNamespace: <baseline-peer-ns>
  # Optional
  # Present only when the baseline member is a Blue-Green domain
  controllerNamespace: <baseline-controller-ns>
# Optional
satellites:
  - # Mandatory
    originNamespace: <satellite-origin-ns>
    # Optional
    # Present only when the satellite member is a Blue-Green domain
    peerNamespace: <satellite-peer-ns>
    # Optional
    # Present only when the satellite member is a Blue-Green domain
    controllerNamespace: <satellite-controller-ns>
```

A member has one of two kinds. A namespace member carries `originNamespace`. A Blue-Green member carries
`originNamespace`, `peerNamespace` and `controllerNamespace`. The member kind is implied by the presence of
`peerNamespace` and `controllerNamespace`. `satellites` may be absent or empty when the composite has only a baseline.

The variable is derived from the [Composite Structure](/docs/envgene-objects.md#composite-structure) object alone, which
embeds any inline Blue-Green domain as a `bgdomain` member. Each member resolves its namespace template to the rendered
namespace name. The value is `{}` for environments without a Composite Structure, including a non-composite Blue-Green
environment that uses a standalone [BG Domain](/docs/envgene-objects.md#bg-domain) object.

For a composite with a Blue-Green satellite the value resolves as follows.

```yaml
baseline:
  originNamespace: env-1-core
satellites:
  - originNamespace: env-1-bss-orgn
    peerNamespace: env-1-bss-peer
    controllerNamespace: env-1-bss-ctrl
```

**Type:** HashMap

**Default Value:** `{}`

**Basic usage:**

```yaml
  deployParameters:
    baseline_ns: "{{ current_env.composite_topology.baseline.originNamespace }}"
```

**Usage in sample:** TBD

### `current_env.cluster.name`

---
**Description:** Name of the cluster that the Environment belongs to. The value is the `<clusterName>` folder
name in the path `/environments/<clusterName>/<environmentName>/`.

The value does not change with the [Environment Inventory](/docs/envgene-configs.md#env_definitionyml) or a linked
[Cloud Passport](/docs/envgene-objects.md#cloud-passport).

**Type:** String

**Default Value:** `<clusterName>` from the Environment path structure

**Basic usage:**

```yaml
argocd-cred:
  type: external
  secretStore: default_store
  remoteRefPath: "{{ current_env.cluster.name }}"
```

For the Environment at `/environments/test-cluster-01/test-env-01/`, the rendered value is
`remoteRefPath: test-cluster-01`.

### `current_env.cluster.cloud_api_protocol`

---
**Description:** HTTP/HTTPS protocol for cluster connection URL

Value is parsed from `inventory.clusterUrl` in the [Environment Inventory](/docs/envgene-configs.md#env_definitionyml). If a [Cloud Passport](/docs/envgene-objects.md#cloud-passport) is used for environment generation and `clusterUrl` is not set, the value is taken from the Cloud Passport `CLOUD_PROTOCOL`

**Type:** String

**Default Value:** `""`

**Basic usage:**

```yaml
protocol: "{{current_env.cluster.cloud_api_protocol}}"
```

**Usage in sample:** [Sample](/docs/samples/template-repository/templates/env_templates/simple/cloud.yml.j2)

### `current_env.cluster.cloud_api_url`

---
**Description:** API URL of a cluster

Value is parsed from `inventory.clusterUrl` in the [Environment Inventory](/docs/envgene-configs.md#env_definitionyml). If a [Cloud Passport](/docs/envgene-objects.md#cloud-passport) is used for environment generation and `clusterUrl` is not set, the value is taken from the Cloud Passport `CLOUD_API_HOST`

**Type:** String

**Default Value:** `""`

**Basic usage:**

```yaml
apiUrl: "{{current_env.cluster.cloud_api_url}}"
```

**Usage in sample:** [Sample](/docs/samples/template-repository/templates/env_templates/simple/cloud.yml.j2)

### `current_env.cluster.cloud_api_port`

---
**Description:** Port of a cluster API server

Value is parsed from `inventory.clusterUrl` in the [Environment Inventory](/docs/envgene-configs.md#env_definitionyml). If a [Cloud Passport](/docs/envgene-objects.md#cloud-passport) is used for environment generation and `clusterUrl` is not set, the value is taken from the Cloud Passport `CLOUD_API_PORT`

**Type:** String

**Default Value:** `""`

**Basic usage:**

```yaml
apiPort: "{{current_env.cluster.cloud_api_port}}"
```

**Usage in sample:** [Sample](/docs/samples/template-repository/templates/env_templates/simple/cloud.yml.j2)

### `current_env.cluster.cloud_public_url`

---
**Description:** Public URL of a cluster.

Value is parsed from `env_definition.inventory.clusterUrl` in the [Environment Inventory](/docs/envgene-configs.md#env_definitionyml). If a [Cloud Passport](/docs/envgene-objects.md#cloud-passport) is used for environment generation and `clusterUrl` is not set, the value is taken from the Cloud Passport `CLOUD_PUBLIC_HOST`

**Type:** String

**Default Value:** `""`

**Basic usage:**

```yaml
publicUrl: "{{current_env.cluster.cloud_public_url}}"
```

**Usage in sample:** [Sample](/docs/samples/template-repository/templates/env_templates/simple/cloud.yml.j2)

### `namespace_by_deploy_postfix`

---
**Description:** Namespace names of the Environment, keyed by deploy postfix. EnvGene fills the value while it renders the [Namespace](/docs/envgene-objects.md#namespace) objects of the Environment Instance, before it renders [ParameterSets](/docs/envgene-objects.md#template-parameterset). The value has the following structure:

```yaml
<deploy-postfix-A>: <namespace-name-A>
<deploy-postfix-B>: <namespace-name-B>
```

The key is `deploy_postfix` of the namespace entry in the [Environment Template](/docs/envgene-objects.md#environment-template-objects). When the entry sets no `deploy_postfix`, the key is the name of the Namespace template file.

For a deploy postfix of a [BG Domain](/docs/envgene-objects.md#bg-domain), the value is a map of the two sides instead of a single name:

```yaml
<bg-deploy-postfix>:
  origin: <origin-namespace-name>
  peer: <peer-namespace-name>
```

Use this variable to resolve the namespace of another deployment from a ParameterSet, where the `NAMESPACE` macro is not available. This is the lookup by deploy postfix that [TPL-14](/docs/configuration-standard.md#tpl-14---resolve-a-namespace-by-deploy-postfix-do-not-rebuild-it-should) requires. A key that does not exist gives an empty value with the `default` filter, and an error when a filter is applied to it directly. A migration guide with the worked examples is [Migrate Groovy expressions to Jinja expressions](/docs/how-to/migrate-inline-groovy-expressions.md#case-3-the-namespace-of-another-deployment).

**Type:** HashMap

**Default Value:** `{}`

**Basic usage:**

```yaml
  deployParameters:
    topic_suffix: "{{ namespace_by_deploy_postfix['bss'] | replace('-', '_') }}"
```

**Usage in sample:** TBD

### `appdefs.overrides`

---
**Description:** Includes parameters for [Application Definition](/docs/envgene-objects.md#application-definition) template rendering defined in the [`appregdef_config.yaml`](/docs/envgene-configs.md#appregdef_configyaml).

Used to customize Application Definitions during the solution delivery.

**This macro is available only for rendering Application Definitions.**

**Type:** HashMap

**Basic usage:**

```yaml
registryName: "{{ appdefs.overrides.registryName }}"
```

**Usage in sample:** [Sample](/test_data/test_templates/appdefs/application-1.yaml.j2)

### `regdefs.overrides`

These macros are specifically used in AppDef and RegDef templates for rendering environment-specific configurations.

---
**Description:** Includes parameters for [Registry Definition](/docs/envgene-objects.md#registry-definition) template rendering defined in the [`appregdef_config.yaml`](/docs/envgene-configs.md#appregdef_configyaml).

Used to customize Registry Definitions during the solution delivery.

**This macro is available only for rendering Registry Definitions.**

**Type:** HashMap

**Basic usage:**

```yaml
mavenConfig:
  repositoryDomainName: "{{ regdefs.overrides.maven.RepositoryDomainName }}"
```

**Usage in sample:** [Sample](/test_data/test_templates/regdefs/registry-1.yaml.j2)

## Calculator command-line tool macros

These macros are rendered at the stage of calculating the [Effective Set](/docs/features/calculator-cli.md#version-20-effective-set-structure) and are present in it as rendered values.

### `APPLICATION_NAME`

---
**Description:** Application name.

Value is get from `name` of the [Application](/docs/envgene-objects.md#application) object

Application-level macro, can not be used on [Tenant](/docs/envgene-objects.md#tenant), [Cloud](/docs/envgene-objects.md#cloud) and [Namespace](/docs/envgene-objects.md#namespace) objects

**Type:** String

**Default Value:** `None`

**Basic usage:**

`app_name: "${APPLICATION_NAME}"`

**Usage in sample:** TBD

### `NAMESPACE`

---
**Description:** Namespace name.

Value is get from `name` of the [Namespace](/docs/envgene-objects.md#namespace) object

Namespace-level macro, can not be used on [Tenant](/docs/envgene-objects.md#tenant) or [Cloud](/docs/envgene-objects.md#cloud) objects

**Type:** String

**Default Value:** `None`

**Basic usage:**

`ns: "${NAMESPACE}"`

**Usage in sample:** TBD

### `CLOUDNAME`

---
**Description:** Cloud name.

Value is get from `name` of the [Cloud](/docs/envgene-objects.md#cloud)

**Type:** String

**Default Value:** `None`

**Basic usage:**

`cloud: "${CLOUDNAME}"`

**Usage in sample:** TBD

### `TENANTNAME`

---
**Description:** Tenant name.

Value is get from `name` of the [Tenant](/docs/envgene-objects.md#tenant) object

**Type:** String

**Default Value:** `None`

**Basic usage:**

`tenant: "${TENANTNAME}"`

**Usage in sample:** TBD

### `CLOUD_API_HOST`

---
**Description:** URL of the cluster API.

Value is get from `apiUrl` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `None`

**Basic usage:**

`cluster_api: "${CLOUD_API_HOST}"`

**Usage in sample:** TBD

### `CLOUD_PRIVATE_HOST`

---
**Description:** Internal host of the cluster. For example - `qubership.org`

Value is get from `privateUrl` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `None`

**Basic usage:**

`public_cluster_host: "${CLOUD_PRIVATE_HOST}"`

**Usage in sample:** TBD

### `CLOUD_PUBLIC_HOST`

---
**Description:** External URL of the cluster API. For example - `qubership.org`

Value is get from `publicUrl` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `None`

**Basic usage:**

`public_cluster_host: "${CLOUD_PUBLIC_HOST}"`

**Usage in sample:** TBD

### `CLOUD_PROTOCOL`

---
**Description:** Protocol/Schema (http or https) of the cluster API.

Value is get from `protocol` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `None`

**Basic usage:**

`schema: "${CLOUD_PROTOCOL}"`

**Usage in sample:** TBD

### `CLOUD_API_PORT`

---
**Description:** Port of the cluster API.

Value is get from `dbaasConfigs[0].apiPort` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `None`

**Basic usage:**

`port: "${CLOUD_API_PORT}"`

**Usage in sample:** TBD

### `PRIVATE_GATEWAY_URL`

---
**Description:** Defines URL of private gateway in the namespace. This value is calculated using `${ORIGIN_NAMESPACE}` to have the same value for Origin, Peer and Controller namespaces in case when namespace belongs to BG domain.

The value is calculated as `${CLOUD_PROTOCOL}://${PRIVATE_GATEWAY_ROUTE_HOST}` if `${PRIVATE_GATEWAY_ROUTE_HOST}` is set, otherwise as `${CLOUD_PROTOCOL}://private-gateway-${ORIGIN_NAMESPACE}.${CLOUD_PUBLIC_HOST}`.

Namespace-level macro, can not be used on [Tenant](/docs/envgene-objects.md#tenant) or [Cloud](/docs/envgene-objects.md#cloud) objects

**Type:** String

**Default Value:** `None`

**Basic usage:**

`private_gw: "${PRIVATE_GATEWAY_URL}"`

**Usage in sample:** TBD

### `PUBLIC_GATEWAY_URL`

---
**Description:** Defines URL of public gateway in the namespace. This value is calculated using `${ORIGIN_NAMESPACE}` to have the same value for Origin, Peer and Controller namespaces in case when namespace belongs to BG domain.

The value is calculated as `${CLOUD_PROTOCOL}://${PUBLIC_GATEWAY_ROUTE_HOST}` if `${PUBLIC_GATEWAY_ROUTE_HOST}` is set, otherwise as `${CLOUD_PROTOCOL}://public-gateway-${ORIGIN_NAMESPACE}.${CLOUD_PUBLIC_HOST}`.

Namespace-level macro, can not be used on [Tenant](/docs/envgene-objects.md#tenant) or [Cloud](/docs/envgene-objects.md#cloud) objects

**Type:** String

**Default Value:** `None`

**Basic usage:**

`public_gw: "${PUBLIC_GATEWAY_URL}"`

**Usage in sample:** TBD

### `API_DBAAS_ADDRESS`

---
**Description:** Internal URL of the DBaaS.

Value is get from `dbaasConfigs[0].apiUrl` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `""`

**Basic usage:**

`private_dbaas_address: "${API_DBAAS_ADDRESS}"`

**Usage in sample:** TBD

### `DBAAS_AGGREGATOR_ADDRESS`

---
**Description:** External URL of the DBaaS.

Value is get from `dbaasConfigs[0].aggregatorUrl` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `""`

**Basic usage:**

`public_dbaas_address: "${DBAAS_AGGREGATOR_ADDRESS}"`

**Usage in sample:** TBD

### `DBAAS_AGGREGATOR_USERNAME`

---
**Description:** Username for access to the DBaaS.

Value is get from `dbaasConfigs[0].credentialsId.username` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `None`

**Basic usage:**

`dbaas_username: "${DBAAS_AGGREGATOR_USERNAME}"`

**Usage in sample:** TBD

### `DBAAS_AGGREGATOR_PASSWORD`

---
**Description:** Password for access to the DBaaS.

Value is get from `dbaasConfigs[0].credentialsId.password` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `None`

**Basic usage:**

`dbaas_password: "${DBAAS_AGGREGATOR_PASSWORD}"`

**Usage in sample:** TBD

### `DBAAS_ENABLED`

---
**Description:** Determines whether DBaaS is used

Value is get from `dbaasConfigs[0].enable` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** Boolean

**Default Value:** `None`

**Basic usage:**

`dbaas_is_used: "${DBAAS_ENABLED}"`

**Usage in sample:** TBD

### `MAAS_INTERNAL_ADDRESS`

---
**Description:** Internal URL of the MaaS.

Value is get from `maasConfig.maasInternalAddress` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `None`

**Basic usage:**

`private_maas_address: "${MAAS_INTERNAL_ADDRESS}"`

**Usage in sample:** TBD

### `MAAS_EXTERNAL_ROUTE`

---
**Description:** External URL of the MaaS.

Value is get from `maasConfig.maasUrl` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `None`

**Basic usage:**

`public_maas_address: "${MAAS_EXTERNAL_ROUTE}"`

**Usage in sample:** TBD

### `MAAS_CREDENTIALS_USERNAME`

---
**Description:** Username for access to the MaaS.

Value is get from `maasConfig.credentialsId.username` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `None`

**Basic usage:**

`maas_username: "${MAAS_CREDENTIALS_USERNAME}"`

**Usage in sample:** TBD

### `MAAS_CREDENTIALS_PASSWORD`

---
**Description:** Password for access to the MaaS.

Value is get from `maasConfig.credentialsId.password` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `None`

**Basic usage:**

`maas_password: "${MAAS_CREDENTIALS_PASSWORD}"`

**Usage in sample:** TBD

### `MAAS_ENABLED`

---
**Description:** Determines whether MaaS is used

Value is get from `maasConfig.enable` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** Boolean

**Default Value:** `None`

**Basic usage:**

`maas_is_used: "${MAAS_ENABLED}"`

**Usage in sample:** TBD

### `VAULT_ADDR`

---
**Description:** Internal URL of the Vault.

Value is get from `vaultConfig.url` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `None`

**Basic usage:**

`private_vault_address: "${VAULT_ADDR}"`

**Usage in sample:** TBD

### `PUBLIC_VAULT_URL`

---
**Description:** External URL of the Vault.

Value is get from `vaultConfig.url` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `None`

**Basic usage:**

`public_vault_address: "${PUBLIC_VAULT_URL}"`

**Usage in sample:** TBD

### `VAULT_TOKEN`

---
**Description:** Token for access to the Vault.

Value is get from `vaultConfig.credentialsId.secret` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `""`

**Basic usage:**

`vault_token: "${VAULT_TOKEN}"`

**Usage in sample:** TBD

### `VAULT_ENABLED`

---
**Description:** Determines whether Vault is used

Value is get from `vaultConfig.enable` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** Boolean

**Default Value:** `None`

**Basic usage:**

`vault_is_used: "${PUBLIC_VAULT_URL}"`

**Usage in sample:** TBD

### `CONSUL_URL`

---
**Description:** Internal URL of the Consul.

Value is get from `consulConfig.internalUrl` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `None`

**Basic usage:**

`private_consul_address: "${CONSUL_URL}"`

**Usage in sample:** TBD

### `CONSUL_PUBLIC_URL`

---
**Description:** External URL of the Consul.

Value is get from `consulConfig.publicUrl` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `None`

**Basic usage:**

`public_consul_address: "${CONSUL_PUBLIC_URL}"`

**Usage in sample:** TBD

### `CONSUL_ADMIN_TOKEN`

---
**Description:** Token for access to the Consul.

Value is get from `consulConfig.tokenSecret` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** String

**Default Value:** `""`

**Basic usage:**

`consul_token: "${CONSUL_ADMIN_TOKEN}"`

**Usage in sample:** TBD

### `CONSUL_ENABLED`

---
**Description:** Determines whether Consul is used

Value is get from `vaultConfig.enable` of the Environment's [Cloud](/docs/envgene-objects.md#cloud) object

**Type:** Boolean

**Default Value:** `None`

**Basic usage:**

`consul_is_used: "${CONSUL_ENABLED}"`

**Usage in sample:** TBD

### `ORIGIN_NAMESPACE`

---
**Description:** Name of origin namespace of the BG Domain.

If the current namespace is part of the [BG Domain](/docs/envgene-objects.md#bg-domain), the value is `originNamespace.name` from that BG Domain.

Otherwise, value is the same as for `${NAMESPACE}`.

**Type:** String

**Default Value:** `${NAMESPACE}`

**Basic usage:**

`origin_ns: "${ORIGIN_NAMESPACE}"`

**Usage in sample:** TBD

### `PEER_NAMESPACE`

---
**Description:** Name of peer namespace of the BG Domain.

If current namespace is part of [BG Domain](/docs/envgene-objects.md#bg-domain), value is `peerNamespace.name` from that BG Domain.

Otherwise, the value is undefined.

**Type:** String

**Default Value:** None

**Basic usage:**

`peer_ns: "${PEER_NAMESPACE}"`

**Usage in sample:** TBD

### `CONTROLLER_NAMESPACE`

---
**Description:** Name of controller namespace of the BG Domain.

If current namespace is part of [BG Domain](/docs/envgene-objects.md#bg-domain), value is `controllerNamespace.name` from that BG Domain.

Otherwise, the value is undefined.

**Type:** String

**Default Value:** None

**Basic usage:**

`controller_ns: "${CONTROLLER_NAMESPACE}"`

**Usage in sample:** TBD

### `BG_CONTROLLER_URL`

---
**Description:** URL of BG controller ingress.

If current namespace is part of [BG Domain](/docs/envgene-objects.md#bg-domain), value is `controllerNamespace.url` from that BG Domain.

Otherwise, the value is undefined.

**Type:** String

**Default Value:** None

**Basic usage:**

`bg_controller: "${BG_CONTROLLER_URL}"`

**Usage in sample:** TBD

### `BG_CONTROLLER_LOGIN`

---
**Description:** Username of the BG controller

If the current namespace is part of a [BG Domain](/docs/envgene-objects.md#bg-domain), the value is the `data.username` from the Credential defined in `controllerNamespace.credentials` from that BG Domain.

Otherwise, the value is undefined.

**Type:** String

**Default Value:** `bgoperator`

**Basic usage:**

`bg_login: "${BG_CONTROLLER_LOGIN}"`

**Usage in sample:** TBD

### `BG_CONTROLLER_PASSWORD`

---
**Description:** Password of the BG controller

If the current namespace is part of a [BG Domain](/docs/envgene-objects.md#bg-domain), the value is the `data.password` from the Credential defined in `controllerNamespace.credentials` from that BG Domain.

Otherwise, the value is undefined.

**Type:** String

**Default Value:** None

**Basic usage:**

`bg_password: "${BG_CONTROLLER_PASSWORD}"`

**Usage in sample:** TBD

### `BASELINE_ORIGIN`

---
**Description:** Determines the name of the BG origin namespace of the baseline. It is intended for use by satellite namespaces.

If the current namespace is part of a [Composite Structure](/docs/envgene-objects.md#composite-structure), and the baseline of this Composite Structure is of type BG domain, then the value is the origin namespace of that [BG Domain](/docs/envgene-objects.md#bg-domain).

If the current namespace is a satellite of a [Composite Structure](/docs/envgene-objects.md#composite-structure) whose baseline is of type namespace, then the value is the baseline namespace of that Composite Structure.

Otherwise, the value is undefined.

**Type:** String

**Default Value:** None

**Basic usage:**

`baseline_origin: "${BASELINE_ORIGIN}"`

**Usage in sample:** TBD

### `BASELINE_PEER`

---
**Description:** Determines the name of the BG peer namespace of the baseline. It is intended for use by satellite namespaces.

If the current namespace is part of a [Composite Structure](/docs/envgene-objects.md#composite-structure), and the baseline of this Composite Structure is of type BG domain, then the value is the peer namespace of that [BG Domain](/docs/envgene-objects.md#bg-domain).

Otherwise, the value is undefined.

**Type:** String

**Default Value:** None

**Basic usage:**

`baseline_peer: "${BASELINE_PEER}"`

**Usage in sample:** TBD

### `BASELINE_CONTROLLER`

---
**Description:** Determines the name of the BG controller namespace of the baseline. It is intended for use by satellite namespaces.

If the current namespace is part of a [Composite Structure](/docs/envgene-objects.md#composite-structure), and the baseline of this Composite Structure is of type BG domain, then the value is the controller namespace of that [BG Domain](/docs/envgene-objects.md#bg-domain).

Otherwise, the value is undefined.

**Type:** String

**Default Value:** None

**Basic usage:**

`baseline_controller: "${BASELINE_CONTROLLER}"`

**Usage in sample:** TBD

### `PUBLIC_IDENTITY_PROVIDER_URL`

---
**Description:** Defines URL of public gateway where IDP is published. In case of composite deployment this URL should point to gateway in baseline even if current namespace is a satellite.

Calculation rules:

- `PUBLIC_IDENTITY_PROVIDER_URL` from `BASELINE_ORIGIN` namespace if `BASELINE_ORIGIN` is defined
- `${PUBLIC_GATEWAY_URL}` in other cases

**Type:** String

**Default Value:** Calculated based on baseline configuration

**Basic usage:**

`public_idp: "${PUBLIC_IDENTITY_PROVIDER_URL}"`

**Usage in sample:** TBD

### `PRIVATE_IDENTITY_PROVIDER_URL`

---
**Description:** Defines URL of private gateway where IDP is published. In case of composite deployment this URL should point to gateway in baseline even if current namespace is a satellite.

Calculation rules:

- `PRIVATE_IDENTITY_PROVIDER_URL` from `BASELINE_ORIGIN` namespace if `BASELINE_ORIGIN` is defined
- `${PRIVATE_GATEWAY_URL}` in other cases

**Type:** String

**Default Value:** Calculated based on baseline configuration

**Basic usage:**

`private_idp: "${PRIVATE_IDENTITY_PROVIDER_URL}"`

**Usage in sample:** TBD

## Credential Macro and Credential Reference

Sensitive parameters are defined in one of two ways:

- **Local credentials** - reference [Credential](/docs/envgene-objects.md#credential) objects with `type: usernamePassword` or `type: secret` through the credential macro `${creds.get(...)}`.

- **External credentials** - reference [Credential](/docs/envgene-objects.md#credential) objects with `type: external` through a [Credential Reference](/docs/features/external-creds.md#credential-reference) (`credRef`).

For the feature overview, see [External Credentials Management](/docs/features/external-creds.md).

### Local credentials via `creds.get`

This macro marks parameters as sensitive and refers to Local [Credential](/docs/envgene-objects.md#credential) objects (`type: usernamePassword` or `secret`). It triggers processing that differs from regular parameters.

```text
${creds.get('<cred-id>').username|password|secret}
```

Where `username`, `password`, and `secret` are **credential fields** that define the type of sensitive data being referenced.

For each `<cred-id>` during Environment Instance generation a [Credential](/docs/envgene-objects.md#credential) object is created in the [Environment Credential File](/docs/envgene-objects.md#environment-credentials-file)

Type assignment:

- `usernamePassword` for `username` and `password` attributes
- `secret` for `secret` attribute

**Basic usage:**

```yaml
kafka_username: ${creds.get('kafka-cred').username}
kafka_password: ${creds.get('kafka-cred').password}
k8s_token: ${creds.get('k8s-cred').secret}
```

**Usage in sample:** [Sample](/docs/samples/template-repository/templates/parameters/prjct-cloud-deploy.yml)

### External Credentials via Credential Reference

The Credential Reference points a parameter to an External [Credential](/docs/envgene-objects.md#credential) by `credId` (`type: external`). Optional `property` selects `username` or `password` when the remote secret is modeled with multiple fields. Omit `property` when the Credential has no `properties` list (single-value secret).

This reference is used **only** for `external` Credentials type.

The same Credential Reference is valid in the environment template and in the instance repository after rendering.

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

> [!NOTE]
> Unlike `${creds.get(...)}`, Environment Instance generation does not create `type: external` Credential objects automatically from Credential References alone. Each external Credential must be defined by a [Credential Template](/docs/features/external-creds.md#credential-template) in the Template repository. The path to that file is `external_credential_template` on the [Template Descriptor](/docs/envgene-objects.md#template-descriptor).

## Deprecated Macros

### Deprecated Jinja Macros

#### `environment.environmentName`

**Description:** Name of environment

**Replacement**: [`current_env.name`](#current_envname)

#### `tenant`

**Description:** Name of tenant for environment

**Replacement**: [`current_env.tenant`](#current_envtenant)

#### `cloud`

**Description:** Name of cloud for environment

**Replacement**: [`current_env.cloud`](#current_envcloud)

#### `deployer`

**Description:** Name of deployer used for environment

**Replacement**: [`current_env.cmdb_name`](#current_envcmdb_name)

### Deprecated Credential Macros

#### `${envgen.creds.get('<cred-id>').username|password|secret}`

**Replacement**: [`${creds.get('<cred-id>').username|password|secret}`](#credential-macro-and-credential-reference)

#### `${cmdb.creds.get('<cred-id>').username|password|secret}`

**Replacement**: [`${creds.get('<cred-id>').username|password|secret}`](#credential-macro-and-credential-reference)

### Deprecated Calculator CLI macros

#### `BASELINE_PROJ`

---
**Description:** Defines baseline namespace if current namespace is a satellite.

Calculation rules:

- If baseline is a Bluegreen Domain: `BASELINE_PROJ = BASELINE_CONTROLLER`
- Otherwise (if baseline is a standalone namespace): `BASELINE_PROJ = BASELINE_ORIGIN`

**Replacement**: [`BASELINE_ORIGIN`](#baseline_origin)
