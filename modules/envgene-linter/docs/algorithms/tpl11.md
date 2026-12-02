# TPL-11: no hardcoded derivable values

- [Input](#input)
- [Parameters](#parameters)
- [Output and limits](#output-and-limits)
- [Examples](#examples)

## Input

Use the authored YAML and Jinja files selected by
[the shared configuration walk](/modules/envgene-linter/docs/algorithms/tpl1.md#repository-and-file-selection),
limited to `templates/` and `configuration/`.
Generated output stays outside the walk.
The check does not read `environments/`.
A template repository with no `environments/` directory still runs TPL-11.
TPL-1, TPL-4, TPL-6, and TPL-11 are the checks that run on that repository.

## Parameters

A parameter is eligible when its key, or the last segment of a dotted key, names a value EnvGene derives.
The value must be a whole literal.
A value that contains `{{`, `{%`, or `${` is already reading context and stays silent.
The schema words `string`, `number`, `integer`, `boolean`, `object`, and `array` stay silent.
`publicCloudName` and `clusterName` name different facts and stay silent.
Namespace names, application presence, and deploy-postfix lookups stay with TPL-12, TPL-13, and TPL-14.
Building a URL from the passport host stays with TPL-7.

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
