# TPL-11: no hardcoded derivable values

- [Input](#input)
- [Parameters](#parameters)
- [Output and limits](#output-and-limits)
- [Examples](#examples)

## Input

Use every authored `.yml`, `.yaml`, and `.j2` file under `templates/` and `configuration/`, at any depth.
This is [the shared configuration walk](/supplementary-tools/envgene-linter/docs/algorithms/tpl1.md#repository-and-file-selection),
limited to those two directories.
A name such as `parameters.yml.j2` is included because it ends in `.j2`.
Generated output stays outside that walk.
`environments/` is not scanned for template literals.
The check reads each environment and builds the `current_env` scalars that generation fills in
`scripts/build_env/templates/env_config.yml.j2`.
The instance macros do not need a template.
Run them with `-i`, or from the instance repository root:

```bash
envgene-linter check -i /path/to/instance-repository -r TPL-11
envgene-linter check -r TPL-11
```

The second command uses the current directory.
Both report a deploy copy of a cluster endpoint or service address macro.
Those macros are `${CLOUD_PUBLIC_HOST}`, `${CLOUD_API_HOST}`, `${CLOUD_PRIVATE_HOST}`,
`${CLOUD_PROTOCOL}`, `${API_DBAAS_ADDRESS}`, `${DBAAS_AGGREGATOR_ADDRESS}`,
`${MAAS_INTERNAL_ADDRESS}`, `${MAAS_EXTERNAL_ROUTE}`, `${VAULT_ADDR}`, `${PUBLIC_VAULT_URL}`,
`${CONSUL_URL}`, and `${CONSUL_PUBLIC_URL}`.
TPL-11 does not suggest `${CLOUD_API_PORT}`.
A copied cluster API port stays as written, because the same port is reused by other parameters.
Reports are written in the instance.

When the template is a separate repository, pass it as well:

```bash
envgene-linter check -i /path/to/instance-repository -t /path/to/template-repository -r TPL-11
```

`-i` is the instance. It supplies the `current_env` values.
`-t` is the template repository root, or its `templates/` directory.
A repository that already contains `environments/` and `templates/` needs only that one path.

On an instance repository, TPL-11 checks only the
[Environment Specific ParameterSet](/docs/envgene-objects.md#environment-specific-parameterset)
files named in `envTemplate.envSpecificParamsets`.
It reads `parameters` and `applications[].parameters` in those ParameterSets.
The [Cloud Passport](/docs/envgene-objects.md#cloud-passport) stays a source of macro values.
TPL-11 does not report a repeated value in the passport. Repeated values there are normal.
Generated `tenant.yml`, `cloud.yml`, `Namespaces/<folder>/namespace.yml`, and application YAML stay
outside this instance check.
A ParameterSet that no environment names stays silent.
The Cloud Passport credential file stays silent.
ParameterSets named in `envSpecificE2EParamsets` and `envSpecificTechnicalParamsets` stay silent.

A whole value in those ParameterSets that equals this environment's name points at
`{{ current_env.name }}`. The name comes from `inventory.environmentName`, or from the
environment folder when that field is absent. The match uses the value, not the key name.
A longer value that only contains the environment name stays silent.
A `.yml` or `.yaml` ParameterSet cannot render Jinja. The hint asks to rename the file to
`.yml.j2` or `.yaml.j2` and then replace the value with `{{ current_env.name }}`.
A ParameterSet that is already `.yml.j2` or `.yaml.j2` gets the Jinja hint alone.
A ParameterSet shared by environments with different names keeps the concrete literal.
`{{ current_env.name }}` stays the hint for a template.

Inside a deploy map, a whole literal equal to one of these calculator values points at that macro.
The hint names the value the macro contains for this cloud.
A longer deploy value that contains one of these macro values points at the same value with that
part replaced by the macro.
The longest matching value wins. A host match uses DNS boundaries, so a continued domain stays silent.
`${CLOUD_PROTOCOL}` matches only a URL scheme. A whole-value match wins first.
One copy is enough.
`${CLOUD_PUBLIC_HOST}` is `cloud.CLOUD_PUBLIC_HOST` when the passport has that key, because passport
processing writes it to Cloud `publicUrl`. Otherwise it is the `clusterUrl` hostname with `api.` removed
when `clusterUrl` is present, including an empty value.
`${CLOUD_API_HOST}` follows the same order with `cloud.CLOUD_API_HOST` and the `clusterUrl` hostname.
`${CLOUD_PROTOCOL}` follows `cloud.CLOUD_PROTOCOL`, then the `clusterUrl` scheme, in lower case.
`${CLOUD_PRIVATE_HOST}` is `cloud.CLOUD_PRIVATE_HOST`. An empty private host uses the public host.
`${API_DBAAS_ADDRESS}` is `dbaas.API_DBAAS_ADDRESS` when the passport has a `dbaas` section.
`${DBAAS_AGGREGATOR_ADDRESS}` is `dbaas.DBAAS_AGGREGATOR_ADDRESS` in that same section.
Passport processing enables DBaaS when that section is present.
Without the section, those macros stay empty. A copied address does not point at a DBaaS macro.
The `dbaas` keys themselves stay silent, because generation consumes that section into Cloud `dbaasConfigs`.
`${MAAS_INTERNAL_ADDRESS}` is `maas.MAAS_INTERNAL_ADDRESS` when the passport has a `maas` section.
`${MAAS_EXTERNAL_ROUTE}` is `maas.MAAS_SERVICE_ADDRESS` in that same section.
Passport processing enables MaaS when that section is present.
The calculator then writes those two macros over an existing deploy key of the same name.
`${VAULT_ADDR}` is `vault.VAULT_ADDR` when that passport value is set.
`${PUBLIC_VAULT_URL}` uses the same Vault address, because passport processing does not write a public Vault URL.
`${CONSUL_URL}` is `consul.CONSUL_URL` and `${CONSUL_PUBLIC_URL}` is `consul.CONSUL_PUBLIC_URL`
when `consul.CONSUL_ENABLED` is true.
Without the matching enable condition, those macros stay empty.
A copied address does not point at that service macro.
The `maas`, `vault`, and `consul` keys themselves stay silent, because generation consumes those sections.
A plain macro key in a cloud or namespace parameter set replaces that value for its scope,
except the two MaaS macros while MaaS is enabled.
`publicUrl` and the macro keys stay silent. `MAAS_SERVICE_ADDRESS` stays silent as the external MaaS source.
When one literal equals both the public host and the private host, the hint uses `${CLOUD_PUBLIC_HOST}`.
When one literal equals both DBaaS addresses, the hint uses `${API_DBAAS_ADDRESS}`.
When one literal equals both the Vault address and the public Vault URL, the hint uses `${VAULT_ADDR}`.
When one literal equals both Consul addresses, the hint uses `${CONSUL_URL}`.
When a namespace replaces `VAULT_ADDR`, `PUBLIC_VAULT_URL` still holds the Cloud Vault URL.
Pipeline and runtime parameter sets do not receive these macros, so those literals stay silent.
A parameter set read by clouds with different values for a macro keeps the concrete
literal. The macro would keep that literal on one cloud and change it on the other.

A template repository with no `environments/` directory still runs TPL-11.
TPL-1, TPL-4, TPL-6, and TPL-11 are the checks that run on that repository.

## Parameters

The check follows `current_env` for a value fixed at generation.
Inside `deployParameters`, it also follows the deploy-scope calculator macros below.
A pipeline or runtime parameter keeps the Jinja expression.
`${NAMESPACE}`, gateway URLs, baseline names, and credential macros stay out.

For each environment, read `Inventory/env_definition.yml` and the Cloud Passport.

- `current_env.name` comes from `inventory.environmentName`, or from the environment folder when that field is absent.
- `current_env.tenant` comes from `inventory.tenantName`.
- `current_env.cloud` and `current_env.cloudNameWithCluster` come from `inventory.cloudName`.
   Without that name, generation joins the passport or cluster name with the environment name and replaces `-` with `_`.
- `current_env.cmdb_name` comes from `inventory.deployer`.
- `current_env.cmdb_url` is the `deployerUrl` of that deployer.
   The environment deployer file is read first, then `configuration/deployer.yml`.
   The `deployerUrl` key in that file is the source, so it is not a slot.
- `current_env.description` and `current_env.owners` come from the inventory fields of the same name.
- `current_env.env_template` comes from `envTemplate.name`.
- Each scalar in `envTemplate.additionalTemplateVariables` keeps its own key.
- `current_env.cluster.name` is the cluster directory name.
- `current_env.cluster.cloud_api_protocol`, `cloud_api_url`, `cloud_api_port`, and `cloud_public_url` come from
   `inventory.clusterUrl`.
   The protocol is the URL scheme in upper case. The public host is the API host with `api.` removed.
   When the `clusterUrl` port is not a number, TPL-11 skips that URL and continues with the rest of the repository.
- When `clusterUrl` is absent, those four fields come from the passport.
   The keys are `CLOUD_PROTOCOL`, `CLOUD_API_HOST`, `CLOUD_API_PORT`, and `CLOUD_PUBLIC_HOST`.
- `current_env.cloud_passport.cloud.CLOUD_PRIVATE_HOST` comes from the passport.
   A passport host or port that differs from the cluster field keeps the passport path.

When an environment supplies the derived values, a template literal is eligible on any key.
The match uses the value, not the key name.
When the template folder name equals an `envTemplate.artifact` name, or starts with that name and a hyphen,
only those environments supply the compared values.
A host or name from an environment that uses another template stays silent.
When no artifact matches the folder, every environment in the instance supplies the values.
A longer value that only contains an environment, cloud, tenant, template, or cluster name stays silent.
The `name` of a ParameterSet, Application Definition, or Resource Profile stays silent.
The `parent` of a Template Descriptor and the `baseline` of a Resource Profile stay silent.
`deployPostfix` stays silent.
The `name` of a Cloud template points at `{{ current_env.cloud }}`.
The `name` of a Tenant template points at `{{ current_env.tenant }}`.
A Cloud template field that defines a service address stays silent.
A copied service address is a finding inside `deployParameters`.
A cluster host inside a longer template value is replaced in place.
The URL scheme inside a longer value stays silent.
A copied cluster API port stays silent unless the key is `apiPort`, `cloud_api_port`, or `CLOUD_API_PORT`.
A literal `CLOUD_API_PORT` inside `deployParameters` stays silent.
`samples/` stays outside the template walk.
Without an environment, TPL-11 still reports a literal only on a known slot key.
The literal must equal the value generation would produce.
A value that contains `{{`, `{%`, or `${` is already reading context and stays silent.
The schema words `string`, `number`, `integer`, `boolean`, `object`, and `array` stay silent.
`publicCloudName` and `clusterName` name different facts and stay silent.
`current_env.solution_structure` and `current_env.composite_topology` are maps.
Namespace names, application presence, and deploy-postfix lookups stay with TPL-12, TPL-13, and TPL-14.
Building a template URL from the passport host stays with TPL-7.
On an instance ParameterSet, a deploy value that already embeds a cluster or service macro value is
a TPL-11 finding.

Inside a `deployParameters` block, a calculator macro is compared on any key.
A literal `CLOUD_API_PORT` in that block stays silent.
`e2eParameters` and `technicalConfigurationParameters` keep the Jinja hint.
The Cloud field that supplies the macro is the source, so `apiUrl`, `publicUrl`, `privateUrl`, `protocol`, and
`apiPort` stay on the `current_env` path.

Cluster calculator values come from the generated `cloud.yml` when that file exists.
A missing protocol becomes `https`.
An empty private host uses the public host. The protocol is compared in lower case.
Without a generated `cloud.yml`, the cluster values follow `current_env`, and a literal in a `cloud.yml` template
is an extra source for the same macros.
Service addresses come from the first enabled DBaaS entry, and from MaaS, Vault, and Consul when that integration
is enabled. An empty public Vault URL uses the Vault URL.

| Parameter                    | Fact                      | Read it as                     |
|------------------------------|---------------------------|--------------------------------|
| `TENANTNAME`                 | Tenant name               | `${TENANTNAME}`                |
| `CLOUDNAME`                  | Cloud name                | `${CLOUDNAME}`                 |
| `CLOUD_API_HOST`             | Cluster API host          | `${CLOUD_API_HOST}`            |
| `CLOUD_PUBLIC_HOST`          | Cluster public host       | `${CLOUD_PUBLIC_HOST}`         |
| `CLOUD_PRIVATE_HOST`         | Cluster private host      | `${CLOUD_PRIVATE_HOST}`        |
| `CLOUD_PROTOCOL`             | Cluster protocol          | `${CLOUD_PROTOCOL}`            |
| `API_DBAAS_ADDRESS`          | DBaaS API address         | `${API_DBAAS_ADDRESS}`         |
| `DBAAS_AGGREGATOR_ADDRESS`   | DBaaS aggregator address  | `${DBAAS_AGGREGATOR_ADDRESS}`  |
| `MAAS_INTERNAL_ADDRESS`      | MaaS internal address     | `${MAAS_INTERNAL_ADDRESS}`     |
| `MAAS_EXTERNAL_ROUTE`        | MaaS external address     | `${MAAS_EXTERNAL_ROUTE}`       |
| `VAULT_ADDR`                 | Vault address             | `${VAULT_ADDR}`                |
| `PUBLIC_VAULT_URL`           | Public Vault address      | `${PUBLIC_VAULT_URL}`          |
| `CONSUL_URL`                 | Consul address            | `${CONSUL_URL}`                |
| `CONSUL_PUBLIC_URL`          | Public Consul address     | `${CONSUL_PUBLIC_URL}`         |

These slots are compared only when an environment provides the matching value.

| Parameter                                          | Fact                    | Read it as                                                  |
|----------------------------------------------------|-------------------------|-------------------------------------------------------------|
| `tenant`, `tenantName`, `TENANT`, `TENANT_NAME`    | Tenant name             | `{{ current_env.tenant }}`                                  |
| `cmdb_name`, `CMDB_NAME`, `CMDB-NAME`, `deployer`  | CMDB name               | `{{ current_env.cmdb_name }}`                               |
| `cmdb_url`, `CMDB_URL`, `CMDB-URL`                 | CMDB URL                | `{{ current_env.cmdb_url }}`                                |
| `description`                                      | Environment description | `{{ current_env.description }}`                             |
| `owners`                                           | Environment owners      | `{{ current_env.owners }}`                                  |
| `env_template`, `TEMPLATE_NAME`, `templateName`    | Template name           | `{{ current_env.env_template }}`                            |
| `protocol`, `CLOUD_PROTOCOL`, `cloud_api_protocol` | Cluster protocol        | `{{ current_env.cluster.cloud_api_protocol }}`              |
| `apiUrl`                                           | Cluster API host        | `{{ current_env.cluster.cloud_api_url }}`                   |
| `publicUrl`                                        | Cluster public host     | `{{ current_env.cluster.cloud_public_url }}`                |
| `privateUrl`                                       | Cluster private host    | `{{ current_env.cloud_passport.cloud.CLOUD_PRIVATE_HOST }}` |
| `apiPort`                                          | Cluster API port        | `{{ current_env.cluster.cloud_api_port }}`                  |
| `cloudNameWithCluster`                             | Cloud name              | `{{ current_env.cloudNameWithCluster }}`                    |

When no environment provides these values, a literal on a name in the next table is still reported.

| Parameter                                               | Fact                 | Read it as                                                  |
|---------------------------------------------------------|----------------------|-------------------------------------------------------------|
| `DEPLOYMENT_ENV`, `ENVIRONMENT_NAME`, `environmentName` | Environment name     | `{{ current_env.name }}`                                    |
| `CLOUD_NAME`, `cloudName`                               | Cloud name           | `{{ current_env.cloud }}`                                   |
| `CLUSTER_NAME`, `cluster_name`                          | Cluster name         | `{{ current_env.cluster.name }}`                            |
| `CLOUD_API_HOST`, `cloud_api_host`                      | Cluster API host     | `{{ current_env.cloud_passport.cloud.CLOUD_API_HOST }}`     |
| `CLOUD_PUBLIC_HOST`, `cloud_public_host`                | Cluster public host  | `{{ current_env.cloud_passport.cloud.CLOUD_PUBLIC_HOST }}`  |
| `CLOUD_PRIVATE_HOST`, `cloud_private_host`              | Cluster private host | `{{ current_env.cloud_passport.cloud.CLOUD_PRIVATE_HOST }}` |
| `CLOUD_API_PORT`, `cloud_api_port`                      | Cluster API port     | `{{ current_env.cluster.cloud_api_port }}`                  |

## Output and limits

Report Warning / Fix, one finding per file, line, and parameter.
JSON writes `action` as `Fix` for every TPL-11 finding.
The card has three lines.
The first names the parameter and the kind of fact.
The second quotes the value.
The third tells which context expression replaces it.
For a copied cluster endpoint or service address, the third line also names the value the macro contains.
For a macro value inside a longer string, the third line shows that string with the macro value
replaced in place.
The check does not render templates or rewrite files.
An unreadable file produces a skip for that file.
Other files remain eligible.

## Examples

```yaml
# Fix: the environment name is already known.
DEPLOYMENT_ENV: env-1
# Allowed: read the same name from the generation context.
DEPLOYMENT_ENV: "{{ current_env.name }}"
```

The finding for the first value reads:

```text
**DEPLOYMENT_ENV** repeats the environment name.

Value: **env-1**
Replace it with {{ current_env.name }}.
```

On an instance `.yml` ParameterSet, the same finding asks to rename the file first:

```text
**DEPLOYMENT_ENV** repeats the environment name.

Value: **env-1**
Rename the file to .yml.j2 and replace it with {{ current_env.name }}.
```

See [the implementation](/supplementary-tools/envgene-linter/src/envgene_linter/rules/tpl11.py) and
[the tests](/supplementary-tools/envgene-linter/tests/test_tpl11.py).
