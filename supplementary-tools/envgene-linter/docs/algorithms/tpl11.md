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
Both report a repeated environment name and a `deployParameters` copy of the cluster public host.
`${CLOUD_PUBLIC_HOST}` is that public-host macro.
Reports are written in the instance.

When the template is a separate repository, pass it as well:

```bash
envgene-linter check -i /path/to/instance-repository -t /path/to/template-repository -r TPL-11
```

`-i` is the instance. It supplies the `current_env` values.
`-t` is the template repository root, or its `templates/` directory.
A repository that already contains `environments/` and `templates/` needs only that one path.

The Effective Set calculator expands `${...}` from parameter maps on the instance objects it reads:
`tenant.yml`, `cloud.yml`, `Namespaces/<folder>/namespace.yml`, and application YAML under `Applications/`.
Those files appear only after generation. Before that, the same maps are the parameter sets named in
`envTemplate.envSpecificParamsets`, `envSpecificE2EParamsets`, and `envSpecificTechnicalParamsets`,
plus Cloud Passport sections that generation copies into `deployParameters`.
The check reads whichever of these files the repository already has.

Inside one of those maps, a repeated environment name points at the parameter that already holds it.
The source is `environmentName` when that key is present, otherwise `ENVIRONMENT_NAME`, otherwise `DEPLOYMENT_ENV`.
`inventory.environmentName` is not a calculator parameter, so a single copy of the name stays silent.
`{{ current_env.name }}` stays the hint for a template.

Inside a deploy map, a literal equal to this cloud's public host points at `${CLOUD_PUBLIC_HOST}`.
The hint names the host that macro contains for this cloud.
One copy is enough. The host is `cloud.CLOUD_PUBLIC_HOST` when the passport has that key, because passport
processing writes it to Cloud `publicUrl`. Otherwise it is the `clusterUrl` hostname with `api.` removed
when `clusterUrl` is present, including an empty value.
A plain `CLOUD_PUBLIC_HOST` key in a cloud or namespace parameter set replaces that host for its scope.
`publicUrl` and the key `CLOUD_PUBLIC_HOST` stay silent.
Pipeline and runtime parameter sets do not receive the macro, so a host literal there stays silent.
A parameter set or Cloud Passport read by clouds with different public hosts keeps a concrete host
literal. `${CLOUD_PUBLIC_HOST}` would keep that literal on one cloud and change it on the other.

A template repository with no `environments/` directory still runs TPL-11.
TPL-1, TPL-4, TPL-6, and TPL-11 are the checks that run on that repository.

## Parameters

The check follows `current_env` for a value fixed at generation.
Inside `deployParameters`, it also follows the deploy-scope calculator macros below.
A pipeline or runtime parameter keeps the Jinja expression.
`${NAMESPACE}`, gateway URLs, baseline names, and credential macros stay out.

For each environment, read `Inventory/env_definition.yml` and the Cloud Passport.

- `current_env.name` comes from `inventory.environmentName`.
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
- When `clusterUrl` is absent, those four fields come from the passport.
   The keys are `CLOUD_PROTOCOL`, `CLOUD_API_HOST`, `CLOUD_API_PORT`, and `CLOUD_PUBLIC_HOST`.
- `current_env.cloud_passport.cloud.CLOUD_PRIVATE_HOST` comes from the passport.
   A passport host or port that differs from the cluster field keeps the passport path.

A parameter is eligible when its key, or the last segment of a dotted key, is a slot for that derived value.
The literal must equal the value generation would produce.
A value that contains `{{`, `{%`, or `${` is already reading context and stays silent.
The schema words `string`, `number`, `integer`, `boolean`, `object`, and `array` stay silent.
`publicCloudName` and `clusterName` name different facts and stay silent.
`current_env.solution_structure` and `current_env.composite_topology` are maps.
Namespace names, application presence, and deploy-postfix lookups stay with TPL-12, TPL-13, and TPL-14.
Building a URL from the passport host stays with TPL-7.

Inside a `deployParameters` block, a calculator macro is compared only on its own key.
`e2eParameters` and `technicalConfigurationParameters` keep the Jinja hint.
The Cloud field that supplies the macro is the source, so `apiUrl`, `publicUrl`, `privateUrl`, `protocol`, and
`apiPort` stay on the `current_env` path.

Cluster calculator values come from the generated `cloud.yml` when that file exists.
A missing protocol becomes `https`, and a missing API port becomes `8443`.
An empty private host uses the public host. The protocol is compared in lower case.
`CLOUD_API_PORT` is `apiPort` on the Cloud, which is the cluster API port.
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
| `CLOUD_API_PORT`             | Cluster API port          | `${CLOUD_API_PORT}`            |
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
The card has three lines.
The first names the parameter and the kind of fact.
The second quotes the value.
The third tells which context expression replaces it.
For a copied public host, the third line also names the host the macro contains.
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

See [the implementation](/supplementary-tools/envgene-linter/src/envgene_linter/rules/tpl11.py) and
[the tests](/supplementary-tools/envgene-linter/tests/test_tpl11.py).
