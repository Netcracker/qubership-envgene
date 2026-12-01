# TPL-11: no hardcoded derivable values

- [Input](#input)
- [Derived facts](#derived-facts)
- [Output and limits](#output-and-limits)
- [Examples](#examples)

## Input

Use the authored YAML and Jinja files selected by
[the shared configuration walk](/modules/envgene-linter/docs/algorithms/tpl1.md#repository-and-file-selection).
Generated output stays outside the walk.
Leave out `env_definition.yml` and files under `cloud-passport/` and `cloud-passports/`.
Those files are the source of the derived facts.
A template-only repository has no instance facts, so the report marks TPL-11 not applicable.

## Derived facts

Read each environment and the Cloud Passport selected for it.

| Fact | Source | Read it as |
| --- | --- | --- |
| Environment name | `inventory.environmentName`, otherwise the environment directory name | `{{ current_env.name }}` |
| Cloud name | `inventory.cloudName`, otherwise the environment name with `-` replaced by `_` | `{{ current_env.cloud }}` |
| Cluster name | The cluster directory name | `{{ current_env.cluster.name }}` |
| Cloud name with cluster | `inventory.cloudName` when set. Otherwise `cloudPassport` or the cluster name, plus the environment name, with `-` replaced by `_` | `{{ current_env.cloudNameWithCluster }}` |
| Cluster host | `inventory.clusterUrl` hostname, and `CLOUD_API_HOST`, `CLOUD_PUBLIC_HOST`, `CLOUD_PRIVATE_HOST` | `{{ current_env.cloud_passport.cloud.CLOUD_PUBLIC_HOST }}` |
| Cluster port | `inventory.clusterUrl` port, and `CLOUD_API_PORT` | `{{ current_env.cluster.cloud_api_port }}` |

A name or port matches the whole scalar.
A host matches the whole scalar or the same host inside a larger literal, such as a URL.
A scalar that contains `{{`, `{%`, or `${` is already reading context and stays silent.
Namespace names, application presence, and deploy-postfix lookups stay with TPL-12, TPL-13, and TPL-14.
Building a URL from the passport host stays with TPL-7.

## Output and limits

Report Warning / Fix, one finding per file, line, and fact.
The card has three lines. The first names the parameter and the kind of fact.
The second quotes the value. The third tells which context expression replaces it.
The check does not render templates, rewrite files, or compare values that are shorter than two characters.
An unreadable configuration file produces a skip for that file. Other files remain eligible.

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
