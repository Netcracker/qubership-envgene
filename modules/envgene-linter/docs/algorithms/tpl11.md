# TPL-11: no hardcoded derivable values

- [Input](#input)
- [Parameters](#parameters)
- [Output and limits](#output-and-limits)
- [Examples](#examples)

## Input

Use every authored `.yml`, `.yaml`, and `.j2` file under `templates/` and `configuration/`, at any depth.
This is [the shared configuration walk](/modules/envgene-linter/docs/algorithms/tpl1.md#repository-and-file-selection),
limited to those two directories.
A name such as `parameters.yml.j2` is included because it ends in `.j2`.
Generated output stays outside the walk.
`environments/` is not scanned for literals.
The check reads each environment and builds the `current_env` scalars that generation fills in
`scripts/build_env/templates/env_config.yml.j2`.
When the instance and the template are separate repositories, pass both paths:

```bash
envgene-linter check -i /path/to/instance-repository -t /path/to/template-repository -r TPL-11
```

`-i` is the instance. It supplies the `current_env` values.
`-t` is the template repository root, or its `templates/` directory.
The reports are written in the instance.
A repository that already contains `environments/` and `templates/` needs only that one path.
A template repository with no `environments/` directory still runs TPL-11.
TPL-1, TPL-4, TPL-6, and TPL-11 are the checks that run on that repository.

## Parameters

The check follows `current_env` only.
Calculator macros such as `${NAMESPACE}` and `${CLOUD_API_HOST}` stay with their own rules.

For each environment, read `Inventory/env_definition.yml` and the Cloud Passport.

- `current_env.name` comes from `inventory.environmentName`.
- `current_env.cloud` and `current_env.cloudNameWithCluster` come from `inventory.cloudName`.
   Without that name, generation joins the passport or cluster name with the environment name and replaces `-` with `_`.
- `current_env.cluster.name` is the cluster directory name.
- `current_env.cluster.cloud_api_url`, `cloud_api_port`, and `cloud_public_url` come from `inventory.clusterUrl`.
   The public host is the API host with `api.` removed.
- When `clusterUrl` is absent, those three fields come from the passport.
   The keys are `CLOUD_API_HOST`, `CLOUD_API_PORT`, and `CLOUD_PUBLIC_HOST`.
- `current_env.cloud_passport.cloud.CLOUD_PRIVATE_HOST` comes from the passport.
   A passport host or port that differs from the cluster field keeps the passport path.

A parameter is eligible when its key, or the last segment of a dotted key, is a slot for that derived value.
The literal must equal the value generation would produce.
A value that contains `{{`, `{%`, or `${` is already reading context and stays silent.
The schema words `string`, `number`, `integer`, `boolean`, `object`, and `array` stay silent.
`publicCloudName` and `clusterName` name different facts and stay silent.
Namespace names, application presence, and deploy-postfix lookups stay with TPL-12, TPL-13, and TPL-14.
Building a URL from the passport host stays with TPL-7.

These slots are compared only when an environment provides the matching value.

| Parameter              | Fact                 | Read it as                                                  |
|------------------------|----------------------|-------------------------------------------------------------|
| `apiUrl`               | Cluster API host     | `{{ current_env.cluster.cloud_api_url }}`                   |
| `publicUrl`            | Cluster public host  | `{{ current_env.cluster.cloud_public_url }}`                |
| `privateUrl`           | Cluster private host | `{{ current_env.cloud_passport.cloud.CLOUD_PRIVATE_HOST }}` |
| `apiPort`              | Cluster API port     | `{{ current_env.cluster.cloud_api_port }}`                  |
| `cloudNameWithCluster` | Cloud name           | `{{ current_env.cloudNameWithCluster }}`                    |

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

See [the implementation](/modules/envgene-linter/src/envgene_linter/rules/tpl11.py) and
[the tests](/modules/envgene-linter/tests/test_tpl11.py).
