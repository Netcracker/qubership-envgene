# Migrate GString expressions

- [Migrate GString expressions](#migrate-gstring-expressions)
  - [Description](#description)
  - [Principles](#principles)
  - [Prerequisites](#prerequisites)
  - [Step 1: Find the GString expressions](#step-1-find-the-gstring-expressions)
  - [Step 2: Choose the replacement](#step-2-choose-the-replacement)
    - [Case 1: The name of the Tenant, the Cloud, or a Cloud parameter](#case-1-the-name-of-the-tenant-the-cloud-or-a-cloud-parameter)
    - [Case 2: Text with a name inside it](#case-2-text-with-a-name-inside-it)
    - [Case 3: A value that changes from environment to environment](#case-3-a-value-that-changes-from-environment-to-environment)
    - [Case 4: A namespace name with underscores instead of hyphens](#case-4-a-namespace-name-with-underscores-instead-of-hyphens)
    - [Case 5: A name in lower case](#case-5-a-name-in-lower-case)
    - [Case 6: A string operation on a Cloud value](#case-6-a-string-operation-on-a-cloud-value)
    - [Case 7: A value that needs a calculation](#case-7-a-value-that-needs-a-calculation)
  - [Step 3: Build the baseline Effective Set](#step-3-build-the-baseline-effective-set)
  - [Step 4: Apply the changes and compare](#step-4-apply-the-changes-and-compare)
  - [Step 5: Merge the change](#step-5-merge-the-change)
  - [Reference](#reference)
    - [Known behaviour of the Jinja form](#known-behaviour-of-the-jinja-form)
    - [Groovy string operators and their Jinja equivalents](#groovy-string-operators-and-their-jinja-equivalents)
  - [Results](#results)
  - [Roll back](#roll-back)
  - [Related documentation](#related-documentation)

## Description

EnvGene has two kinds of macro in a parameter value, each resolved at a different step:

- a **[calculator macro](/docs/template-macros.md#calculator-command-line-tool-macros)** inside `${ }`, such as
  `${NAMESPACE}`, which the Effective Set generator resolves when it builds the Effective Set.
- a **[Jinja macro](/docs/template-macros.md#jinja-macros)** inside `{{ }}`, such as `{{ current_env.name }}`, which
  EnvGene resolves when it builds the Environment Instance and commits to the Instance repository.

A calculator macro and a Jinja macro both keep working, do not change them. A `${creds.get('id').password}` is a
Credential macro, also keep it.

A `${ }` can also hold more than a variable/macro name, a method call or an operator, such as
`${(BASELINE_ORIGIN ?: NAMESPACE).replaceAll('-','_')}`. That is a **GString expression**, and this syntax is
**deprecated**. This guide replaces a GString expression with a calculator macro, a Jinja macro or expression, or a
plain value.

## Principles

- Use a calculator or Jinja macro where it works, and reach for a Jinja expression only where it does not.
- A Jinja macro resolves only in a `.yml.j2` file.
- Edit only in the [Template repository](/docs/envgene-objects.md#template-repository-objects) and the
  [environment-specific ParameterSets](/docs/envgene-objects.md#environment-specific-parameterset). Do not edit the
  Effective Set or other generated output, which is rebuilt on the next run and your change is lost.

## Prerequisites

Before you start, make sure that you have:

- Maintainer access to the Template repository and to every Instance repository that uses the template. You edit
  GString expressions in every template of the Template repository and in the environment-specific ParameterSets of
  those Instance repositories.
- The Solution Descriptor of each environment, so the pipeline can generate that environment's Effective Set.

## Step 1: Find the GString expressions

Search the Template repository and the Instance repositories.

```bash
grep -rnE '\$\{[^}]*[.?:+]' . \
  --include='*.yml' --include='*.yaml' --include='*.j2' \
  --exclude='*releaserc*' --exclude='*semantic_release*' \
  --exclude='cloud.yml' --exclude='tenant.yml' \
  --exclude-dir='.git' --exclude-dir='.github' \
  --exclude-dir='Namespaces' --exclude-dir='Applications' --exclude-dir='effective-set' \
  | grep -v 'creds\.get('
```

The search skips generated `cloud.yml` and `tenant.yml`, which the pipeline rebuilds from templates, so an edit
there is lost. Their templates `cloud.yml.j2` and `tenant.yml.j2` are still searched.

Each match prints as `path:line:value`, so you can jump straight to it:

```text
templates/parameters/helm-deploy-v1-configuration.yml:22:  DCL_CONFIG_ID: "${tenant.TENANTNAME}-${tenant.cloud.CLOUDNAME}-creds"
```

A release or CI file can produce a non-GString hit, such as a semantic-release `${nextRelease.version}`. Skip it.

## Step 2: Choose the replacement

For each found value, decide what you need the value for, then use one of the seven cases below. Take the first case
that fits.

### Case 1: The name of the Tenant, the Cloud, or a Cloud parameter

When to use: the expression reads a name with no method or operator, such as `${tenant.TENANTNAME}`.

The Effective Set generator provides these names as calculator macros, so replace the expression with the calculator
macro.

```yaml
# GString
tenant_name: '${tenant.TENANTNAME}'
cloud_name: '${tenant.cloud.CLOUDNAME}'
public_host: '${tenant.cloud.CLOUD_PUBLIC_HOST}'

# Replacement
tenant_name: ${TENANTNAME}
cloud_name: ${CLOUDNAME}
public_host: ${CLOUD_PUBLIC_HOST}
```

### Case 2: Text with a name inside it

When to use: the expression joins a name with literal text, such as `${'mig-' + NAMESPACE}`.

A calculator macro works inside plain text, so write the text and the calculator macros next to each other.

```yaml
# GString
topic: "${'mig-' + NAMESPACE}"
url: "${NAMESPACE + '.svc.cluster.local'}"
endpoint: "${'a-' + NAMESPACE + '-b'}"

# Replacement
topic: mig-${NAMESPACE}
url: ${NAMESPACE}.svc.cluster.local
endpoint: a-${NAMESPACE}-b
```

### Case 3: A value that changes from environment to environment

When to use: the expression uses the `?:` operator to fall back to a fixed default value.

The default is a layering rule, so build it from the layers instead of from a
fallback expression. Put the default in a ParameterSet of the Template repository. Put the value of one environment in
a ParameterSet of the Instance repository. EnvGene merges the same-named ParameterSets when it builds the
Environment Instance, and the Instance repository value overrides the Template repository value, so you need neither
the fallback nor a Jinja expression.

```yaml
# GString, in one ParameterSet of the Template repository
env_api_variable: '${ENV_API_VARIABLE ?: ""}'
ref_pd_service_uri: '${REF_PD_SERVICE_URI ?: ""}'

# Replacement, the default in the Template repository
env_api_variable: ""
ref_pd_service_uri: ""
```

```yaml
# Replacement, the value of one environment in the Instance repository
ref_pd_service_uri: "https://pd.ci01.example"
```

### Case 4: A namespace name with underscores instead of hyphens

When to use: the expression changes the name of a namespace, most often with `replaceAll('-','_')`.

Use the deploy postfix of the namespace the value must hold:

- **A neighbor's namespace.** Use that namespace's deploy postfix.
- **Your own namespace.** Use your own deploy postfix.

In a ParameterSet of the Template repository, look the namespace up by deploy postfix and apply the filter. Replace
`<deploy-postfix>` with the postfix you chose. A postfix that matches no namespace resolves to an empty value with no
error, so confirm the result in [Step 4](#step-4-apply-the-changes-and-compare).

```yaml
# GString
topic: '${NAMESPACE.replaceAll(''-'',''_'')}'

# Replacement
topic: "{{ namespace_by_deploy_postfix['<deploy-postfix>'] | replace('-', '_') }}"
```

Chain filters and concatenate when the name needs several edits. The GString
`${NAMESPACE.replaceAll('-core', '').replaceAll('portal-', '') + '-portal'}` becomes a chain of `replace` filters
and a `~` concatenation:

```yaml
# Replacement
registry: "{{ namespace_by_deploy_postfix['<deploy-postfix>'] | replace('-core', '') | replace('portal-', '') ~ '-portal' }}"
```

> [!WARNING]
> Do not build a namespace name from `current_env.name`.

```yaml
# Not OK, this is a rebuilt namespace name
{% set ns_name = current_env.name ~ '-opensearch' %}
cdc_namespace: "{{ ns_name }}"
```

Two limits of this case:

- `${NAMESPACE}` resolves relative to the namespace that consumes the ParameterSet. When one ParameterSet is attached
  to several namespaces, the GString gave a different name in each, and a single `namespace_by_deploy_postfix` key
  cannot reproduce that. Split the ParameterSet per namespace, or resolve the value as in
  [Case 7](#case-7-a-value-that-needs-a-calculation).
- For a Blue-Green deployment, a BG deploy postfix maps to a two-side map with `origin` and `peer` keys, not a single
  name. A filter applied to the map does not pick a side, it turns the whole map into text, so index the side first:
  `namespace_by_deploy_postfix['<deploy-postfix>']['origin'] | replace('-', '_')`. For the shape of the map, see
  [`namespace_by_deploy_postfix`](/docs/template-macros.md#namespace_by_deploy_postfix) and
  [Configure Blue-Green Deployment](/docs/how-to/blue-green-deployment-configure.md).

### Case 5: A name in lower case

When to use: the expression lower-cases a name, with `toLowerCase()`.

Look the namespace up by its deploy postfix and apply the `lower` filter.

```yaml
# GString
registry_project: '${NAMESPACE.toLowerCase()}'

# Replacement
registry_project: "{{ namespace_by_deploy_postfix['<your-postfix>'] | lower }}"
```

### Case 6: A string operation on a Cloud value

When to use: the expression applies a filter to a Cloud host or the Cloud name, such as the `api.` prefix of
`${CLOUD_API_HOST}` or a suffix of `${CLOUDNAME}`.

A Cloud host lives under `current_env.cloud_passport.cloud`, and the Cloud name is `current_env.cloud`. Apply the
filter there, see [`current_env.cloud_passport`](/docs/template-macros.md#current_envcloud_passport) and
[`current_env.cloud`](/docs/template-macros.md#current_envcloud).

```yaml
# GString
public_host: "${CLOUD_API_HOST.replace('api.','')}"
registry_project: "${CLOUDNAME.replace('_cse_toolset','')}"

# Replacement
public_host: "{{ current_env.cloud_passport.cloud.CLOUD_API_HOST | replace('api.', '') }}"
registry_project: "{{ current_env.cloud | replace('_cse_toolset', '') }}"
```

> [!NOTE]
> The calculator macro reads the rendered Cloud object, not these variables directly. `${CLOUDNAME}` is the Cloud's
> `name` and `${CLOUD_API_HOST}` is its `apiUrl`. `current_env.cloud` and `current_env.cloud_passport.cloud` match
> them under the common template wiring, but a template that builds `name` from another value, or an environment that
> sets `inventory.clusterUrl`, resolves them differently. The Step 4 diff confirms the match.

### Case 7: A value that needs a calculation

When to use: the expression fits none of the cases above, or it needs a form that Jinja does not have.

These GString forms have no Jinja replacement:

- A value read from an object the Jinja context does not expose, such as
  `${this.tableData['x']['y'].split('/').join('_')}`. Jinja can split and join, but cannot reach `this.tableData`.
- A regular expression inside `replaceAll`, such as `${NAMESPACE.replaceAll('[^aeiou]','X')}`. The generator runs it,
  but Jinja has no regular expression filter.
- A fallback between two calculator macros, such as `${BASELINE_ORIGIN ?: NAMESPACE}`. Build-time Jinja cannot read a
  calculator macro, and a calculator macro has no fallback operator. `${BASELINE_ORIGIN}` is defined only for a
  satellite namespace and undefined elsewhere, so rebuilding the fallback from `current_env.composite_topology` is not
  faithful.
- A method call on a calculator parameter other than a namespace or Cloud value, such as
  `${ENV_API_VARIABLE.toLowerCase()}`. Build-time Jinja does not expose an arbitrary calculator parameter, so it
  cannot transform one. The earlier cases cover namespace, Cloud name, and Cloud host values specifically.

Resolve such a value in one of two ways:

- **Precompute it.** Work out the value by hand and write it as a plain value in a ParameterSet of the Instance
  repository. Use one ParameterSet per environment, or one value per deploy postfix, when it differs.
- **Compute it on the consumer side.** Pass the raw value in the Effective Set and let the consumer transform it: the
  Helm chart, whose templating has the regex and string functions the Effective Set generator lacks, or the
  application itself.

## Step 3: Build the baseline Effective Set

Capture a reference Effective Set from the unchanged templates, so [Step 4](#step-4-apply-the-changes-and-compare) can
prove the migration changes nothing.

1. Branch the Template repository and build its template artifact from the branch, see
   [Template Pipeline Parameters](/docs/template-pipeline-parameters.md).
2. For every environment that uses the template, run the Instance pipeline with `ENV_TEMPLATE_VERSION` set to that
   artifact, `ENV_TEMPLATE_VERSION_UPDATE_MODE: TEMPORARY` so the version is not written back, and the environment's
   Solution Descriptor. This generates the environment's Effective Set.
3. Copy each environment's Effective Set aside as its baseline, in a distinct directory per environment.

   ```bash
   cp -r environments/<cluster>/<environment>/effective-set /tmp/effective-set-before
   ```

> [!NOTE]
> This assumes the Effective Set generates without errors today. If the baseline already fails, for example on a
> GString expression that references a name no object provides, fix it in the main branch first, then branch again,
> so the baseline is green.

## Step 4: Apply the changes and compare

1. Apply the case you chose in [Step 2](#step-2-choose-the-replacement) to every GString expression, in the templates
   and in the environment-specific ParameterSets. Rename a file that gains a Jinja expression to `<name>.yml.j2`.
2. Rebuild the template artifact and regenerate the Effective Set of every environment, the same way as in
   [Step 3](#step-3-build-the-baseline-effective-set).
3. Diff each new Effective Set against its baseline. The migration is faithful only when every diff, across every
   environment, is empty.

   ```bash
   diff -r /tmp/effective-set-before environments/<cluster>/<environment>/effective-set
   ```

## Step 5: Merge the change

Merge only when every diff in [Step 4](#step-4-apply-the-changes-and-compare) is empty.

1. Merge the Template repository branch.
1. Do not merge an Instance repository's verification branch. Its pipeline commits regenerated Namespace objects and
   Effective Sets that must not be kept. Create a fresh branch from the main branch, apply only the
   environment-specific ParameterSet edits, and merge that. If you made no such edits, there is nothing to merge from
   the Instance repository.

## Reference

### Known behaviour of the Jinja form

A GString error is loud: the Effective Set generator fails the job. A Jinja mistake is silent: the form resolves to
an empty value and the build reports nothing. After you migrate, the diff in Step 4 is your only check.

| Jinja form                                                                   | Result                                                                                                              |
| ---------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| `{{ NAMESPACE }}`                                                            | An empty value. A calculator macro works only inside `${ }`, not inside `{{ }}`.                                    |
| `{{ current_env.composite_topology.baseline.originNamespace }}`              | An empty value for an environment without a Composite Structure.                                                    |
| `{{ <a-key-that-does-not-exist> \| default('') \| replace('-', '_') }}`      | An empty value, no error.                                                                                           |
| `{{ namespace_by_deploy_postfix['<postfix>'] }}`                             | For a Blue-Green deploy postfix, the two-side map `{origin, peer}` rendered as text, not a single namespace name.   |

A Jinja value is always text. A Groovy boolean or number gives a value of that type, so `${NS.startsWith('open')}`
gives `true` while `{{ ns.startswith('open') }}` gives the text `True`. This is fine for a parameter a chart reads as a
string, but check one it reads as a boolean or a number.

### Groovy string operators and their Jinja equivalents

A reference for the Jinja equivalents of Groovy string operators. The cases above use the common ones. This table adds
the rest.

| GString                 | Jinja                      |
| ----------------------- | -------------------------- |
| `replace('X','Y')`      | `\| replace('X', 'Y')`     |
| `replaceAll('X','Y')`   | `\| replace('X', 'Y')`     |
| `toUpperCase()`         | `\| upper`                 |
| `toLowerCase()`         | `\| lower`                 |
| `trim()`                | `\| trim`                  |
| `substring(0, 4)`       | `[0:4]`                    |
| `tokenize('-')[0]`      | `.split('-')[0]`           |
| `tokenize('-')[-1]`     | `.split('-') \| last`      |

> [!NOTE]
> Some equivalents hold only for simple inputs. Groovy `replaceAll` takes a regular expression and Jinja `replace`
> takes literal text, so they match only when the pattern has no regex metacharacter, see
> [Case 7](#case-7-a-value-that-needs-a-calculation). Groovy `tokenize` drops empty tokens while `split` keeps them,
> so `[0]` and `[-1]` differ when the text has a leading, trailing, or doubled separator. Groovy `substring` fails
> when the string is shorter than the end index, while the Jinja slice returns the short string.

## Results

You have replaced the GString expressions:

- The Template repository and the Instance repository hold no GString expression.
- Every Jinja macro or expression is in a `.j2` file.
- The Effective Set of every verified environment holds the same values as its reference run.

## Roll back

1. Revert the commits in the Template repository and the Instance repository.
1. Re-verify every affected environment as in [Step 4](#step-4-apply-the-changes-and-compare). Each Effective Set
   must match its reference from before the migration.

## Related documentation

- [Jinja Macros and Context Variables](/docs/template-macros.md)
- [Environment Parameters](/docs/how-to/environment-specific-parameters.md)
- [How to Generate an Effective Set](/docs/how-to/generate-effective-set.md)
- [Template Pipeline Parameters](/docs/template-pipeline-parameters.md)
- [Configure Blue-Green Deployment](/docs/how-to/blue-green-deployment-configure.md)
