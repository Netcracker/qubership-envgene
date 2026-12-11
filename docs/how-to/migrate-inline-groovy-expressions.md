# Migrate Groovy expressions to Jinja expressions

- [Description](#description)
- [Rules](#rules)
  - [Do](#do)
  - [Don't](#dont)
- [Prerequisites](#prerequisites)
- [Step 1: Find the Groovy expressions](#step-1-find-the-groovy-expressions)
- [Step 2: Choose the replacement](#step-2-choose-the-replacement)
  - [Case 1: The name of the Tenant, the Cloud, or a Cloud parameter](#case-1-the-name-of-the-tenant-the-cloud-or-a-cloud-parameter)
  - [Case 2: Text with a name inside it](#case-2-text-with-a-name-inside-it)
  - [Case 3: The namespace of another deployment](#case-3-the-namespace-of-another-deployment)
  - [Case 4: A value that changes from environment to environment](#case-4-a-value-that-changes-from-environment-to-environment)
  - [Case 5: A namespace name with underscores instead of hyphens](#case-5-a-namespace-name-with-underscores-instead-of-hyphens)
  - [Case 6: A value that needs a calculation](#case-6-a-value-that-needs-a-calculation)
  - [Filters and operators that change a name](#filters-and-operators-that-change-a-name)
- [Step 3: Apply the changes](#step-3-apply-the-changes)
- [Step 4: Check what the replacement resolves to](#step-4-check-what-the-replacement-resolves-to)
- [Step 5: Roll out to the other environments](#step-5-roll-out-to-the-other-environments)
- [Known behaviour of Jinja expressions](#known-behaviour-of-jinja-expressions)
- [Results](#results)
- [Roll back](#roll-back)
- [Related documentation](#related-documentation)

## Description

EnvGene supports two syntaxes in a parameter value.

A **Groovy expression** is a value inside `${ }` that holds more than a name, for example a method call or an operator.
The Effective Set generator resolves it with a Groovy engine when it builds the Effective Set.

A **Jinja expression** is a value inside `{{ }}`. EnvGene resolves it when it builds the Environment Instance, so the
resolved value is committed to the Instance repository. EnvGene documents Jinja expressions as a feature of a
template file, see [Jinja Macros and Context Variables](/docs/template-macros.md).

This guide covers how to replace a Groovy expression with a Jinja expression or with a plain value. A `${ }` that holds
only a name is not a Groovy expression: `${NAMESPACE}` and `${creds.get('id').password}` keep working, do not change
them.

> [!WARNING]
> Do not use a `${ }` expression that holds a method call or an operator. This syntax is deprecated. Use a Jinja `{{ }}`
> expression instead.

## Rules

### Do

- Prefer a macro or a plain value over a Jinja expression, as [TPL-15](/docs/configuration-standard.md#tpl-15---prefer-a-macro-over-a-jinja-expression-should)
  requires. A Jinja expression adds a template file to maintain.
- Rename the file that holds a Jinja expression to `<name>.yml.j2`. The Template repository and the Instance repository
  both support this name.
- Check what the expression resolves to in the Environment Instance, not only in the Effective Set. See
  [Step 4](#step-4-check-what-the-replacement-resolves-to).

### Don't

- Do not put a Jinja expression in a file without the `.j2` suffix. EnvGene does not resolve it, and the Effective Set
  generator later reports the unresolved text as an error.
- Do not write a Jinja expression in the Effective Set output. The Effective Set is generated output, so your change is
  lost on the next run.
- Do not replace a value that only needs a plain name with a Jinja expression. Write `CDC_NAMESPACE: ${NAMESPACE}`
  instead of `CDC_NAMESPACE: {{ current_env.name }}`.

## Prerequisites

Before you start, make sure that you have:

- Access to the Template repository and the Instance repository of the environment
- The name of the environment in the `<cluster>/<environment>` form
- The template version and the Solution Descriptor version of the last successful pipeline run of the environment. You
  reuse both in [Step 4](#step-4-check-what-the-replacement-resolves-to), and they are described in
  [How to Generate an Effective Set](/docs/how-to/generate-effective-set.md)
- The Effective Set of that run, committed in the Instance repository under
  `environments/<cluster>/<environment>/effective-set/`. It is the reference for the comparison in
  [Step 4](#step-4-check-what-the-replacement-resolves-to)

## Step 1: Find the Groovy expressions

Search the Template repository and the Instance repository.

```bash
grep -rn --include='*.yml' --include='*.yaml' --include='*.j2' -E '\$\{[^}]*[.?:]' . | grep -v '/\.git/'
```

Skip the `${...}` values in the `.releaserc.yml`, `.releaserc.yaml`, `semantic_release.yml`, and `semantic_release.yaml`
files. The semantic-release tool owns those files and reads those values itself, so EnvGene does not resolve them and
there is nothing to migrate.

Ignore a match whose value holds only a name, or only names joined with `+`, it is not a Groovy expression. Read
[Step 2](#step-2-choose-the-replacement) to learn how to tell the two forms apart.

## Step 2: Choose the replacement

For each found value, decide what you need the value for, then use one of the six cases below. Take the first case that
fits. The cases are ordered from the simplest change to the most involved. Cases 1 and 2 need no Jinja at all.

| If the Groovy expression...                                       | Use this case                                                           |
| ----------------------------------------------------------------- | ----------------------------------------------------------------------- |
| Reads a name, such as `${tenant.TENANTNAME}`                      | [Case 1](#case-1-the-name-of-the-tenant-the-cloud-or-a-cloud-parameter) |
| Joins text and names, such as `${'mig-' + NAMESPACE}`             | [Case 2](#case-2-text-with-a-name-inside-it)                            |
| Reads the namespace of another deployment                         | [Case 3](#case-3-the-namespace-of-another-deployment)                   |
| Has a default value, such as `${CUSTOM_TIMEOUT ?: 30}`            | [Case 4](#case-4-a-value-that-changes-from-environment-to-environment)  |
| Changes the name of a namespace, such as `replaceAll('-','_')`    | [Case 5](#case-5-a-namespace-name-with-underscores-instead-of-hyphens)  |
| Is none of the above, such as a closure                           | [Case 6](#case-6-a-value-that-needs-a-calculation)                      |

### Case 1: The name of the Tenant, the Cloud, or a Cloud parameter

When to use: the expression only reads a name.

The Effective Set generator provides these names as macros, so replace the expression with the macro. A macro is a name
inside `${ }`, such as `${TENANTNAME}`. The same name inside `{{ }}` gives an empty value, see
[Known behaviour of Jinja expressions](#known-behaviour-of-jinja-expressions).

```yaml
# Groovy
tenant_name: '${tenant.TENANTNAME}'
cloud_name: '${tenant.cloud.CLOUDNAME}'
public_host: '${tenant.cloud.CLOUD_PUBLIC_HOST}'

# Replacement
tenant_name: ${TENANTNAME}
cloud_name: ${CLOUDNAME}
public_host: ${CLOUD_PUBLIC_HOST}
```

Use `${CLOUD_PUBLIC_HOST}` for a Cloud parameter of the Cloud Passport, even in a parameter of an application or of a
Namespace. A Cloud parameter that belongs to a Namespace is not a macro. To read such a parameter in a Jinja
expression, use `current_env.additionalTemplateVariables.<NAME>`. To read a cloud parameter, use
`current_env.cloud_passport.cloud.<NAME>`.

### Case 2: Text with a name inside it

When to use: the expression joins text with names.

A macro works inside plain text, so write the text and the macros next to each other.

```yaml
# Groovy
topic: "${'mig-' + NAMESPACE}"
url: "${NAMESPACE + '.svc.cluster.local'}"
endpoint: "${'a-' + NAMESPACE + '-b'}"

# Replacement
topic: mig-${NAMESPACE}
url: ${NAMESPACE}.svc.cluster.local
endpoint: a-${NAMESPACE}-b
```

### Case 3: The namespace of another deployment

When to use: the parameter is for one application and holds the namespace of a deployment of another application.

Take an expression that reads the `NAMESPACE` parameter of another application, in the form
`${applications['<application>']['<deploy-postfix>'].NAMESPACE}`. Look the namespace up by its deploy postfix, as
[TPL-14](/docs/configuration-standard.md#tpl-14---resolve-a-namespace-by-deploy-postfix-do-not-rebuild-it-should)
requires. Do not rebuild it from the environment name. EnvGene fills `namespace_by_deploy_postfix` with the namespace of
every deploy postfix of the environment, from the same deployment plan as the one the Effective Set generator uses for
`${NAMESPACE}`, see [`namespace_by_deploy_postfix`](/docs/template-macros.md#namespace_by_deploy_postfix).

```yaml
# Groovy
kafka_namespace: "${applications['streaming-service']['core'].NAMESPACE}"

# Replacement
kafka_namespace: "{{ namespace_by_deploy_postfix['core'] }}"
```

For the namespace of a deployment of the same application, keep `${NAMESPACE}`.

The same value is also available through `current_env.solution_structure`, by the name of an application and the deploy
postfix of one of its deployments. This is the form [TPL-14](/docs/configuration-standard.md#tpl-14---resolve-a-namespace-by-deploy-postfix-do-not-rebuild-it-should)
names as the documented interim path, so use it when your repository already reads `solution_structure` elsewhere.

```yaml
cdc_namespace: "{{ current_env.solution_structure['<your-application>']['<your-deploy-postfix>'].namespace }}"
```

### Case 4: A value that changes from environment to environment

When to use: the expression has a default value, an `?:` fallback, or a condition that selects one of two values.

A default value is a layering rule, so build it from the layers instead of from a fallback expression. Put the default
in the ParameterSet of the Template repository. Put the value of one environment in a ParameterSet of the Instance
repository. The Effective Set generator takes the Instance repository value when it exists and the Template repository
value otherwise. EnvGene resolves the names in both files, so you need neither the fallback nor a Jinja expression.

```yaml
# Groovy, in one ParameterSet of the Template repository
timeout: '${CUSTOM_TIMEOUT ?: 30}'
replicas: '${APG_REPLICAS ?: 3}'

# Replacement, the default in the Template repository
timeout: 30
replicas: 3
```

```yaml
# Replacement, the value of one environment in the Instance repository
timeout: 60
```

Use a Jinja expression when the choice is not a saved value but a condition, such as the existence of a Composite
Structure.

```yaml
# Groovy
replicas: '${(BASELINE_ORIGIN != null) ? 3 : 1}'

# Replacement
replicas: "{{ 3 if current_env.composite_topology.baseline else 1 }}"
```

A condition on a parameter of another object, such as the `version` of an application, is not available when EnvGene
builds the Environment Instance. Define such a parameter yourself, as in
[Case 6](#case-6-a-value-that-needs-a-calculation).

### Case 5: A namespace name with underscores instead of hyphens

When to use: the expression changes the name of a namespace, most often with `replaceAll('-','_')`.

A Jinja expression resolves when EnvGene builds the Environment Instance. The value is committed to the Instance
repository and reaches the Effective Set generator as a plain value, so the generator does not need to resolve an
expression.

To choose between the two replacements below, answer one question: which deployment decides the value?

- **A deployment other than the one that owns the parameter.** The value must change when the namespace of that
  deployment changes. Use Option A.
- **The same deployment as the parameter.** The value is a name of your own namespace. Use Option A with your own deploy
  postfix, or Option B.
- **No deployment, the value is the same in every environment.** Write the name as a plain value.

Option A. In a ParameterSet of the Template repository, name the deploy postfix of the deployment that decides the
value. Replace `<deploy-postfix>` with that postfix.

```yaml
# Groovy
topic: '${NAMESPACE.replaceAll(''-'',''_'')}'

# Replacement, Option A
topic: "{{ namespace_by_deploy_postfix['<deploy-postfix>'] | replace('-', '_') }}"
```

Option B. The same value, read through `current_env.solution_structure`. Use it when your repository already reads
`solution_structure` elsewhere.

```yaml
topic: "{{ current_env.solution_structure['<your-application>']['<your-deploy-postfix>'].namespace | replace('-', '_') }}"
```

> [!WARNING]
> Do not build a namespace name from `current_env.name`. That value is the name of the Environment, not of a Namespace,
> and [TPL-14](/docs/configuration-standard.md#tpl-14---resolve-a-namespace-by-deploy-postfix-do-not-rebuild-it-should)
> forbids rebuilding a namespace name. No build-time value holds the name of the Namespace that is being rendered, so a
> value that must follow a namespace takes Option A or Option B.

```yaml
# Not OK, this is a rebuilt namespace name
{% set ns_name = current_env.name ~ '-opensearch' %}
cdc_namespace: "{{ ns_name }}"
```

Two limits of this case:

- For a Blue-Green deployment, `namespace_by_deploy_postfix` and `solution_structure` give a map of the two namespaces,
  one for each side. A filter cannot choose between them. Take the name of the side instead, as described in
  [Configure Blue-Green Deployment](/docs/how-to/blue-green-deployment-configure.md). For the shape of the map, see
  [`current_env.composite_topology`](/docs/template-macros.md#current_envcomposite_topology).
- `current_env.composite_topology.baseline` exists only when the environment has a Composite Structure. For a
  standalone environment, `current_env.composite_topology.baseline.originNamespace` gives an empty value, so add a
  fallback to your own namespace.

### Case 6: A value that needs a calculation

When to use: the expression fits none of the five cases above, or it needs a form that Jinja does not have.

These Groovy forms have no Jinja replacement:

- A closure, such as `${['a','b'].collect{it.toUpperCase()}.join(',')}`. The translation to the generator's template
  engine drops the body of the closure, so the expression fails there today.
- A regular expression inside `replaceAll`, such as `${NAMESPACE.replaceAll('[^aeiou]','X')}`. The generator does run
  it, but Jinja has no regular expression filter.
- A navigation from one object to another, such as `${tenant['<tenant-name>'].cloud.CLOUDNAME}`.

Replace such a value with a plain value that you define yourself:

1. Work out the value for one environment, by hand.
1. Define it in a ParameterSet of the Instance repository of that environment, as in
   [Environment Parameters](/docs/how-to/environment-specific-parameters.md).
1. If the value differs per environment, add one ParameterSet per environment, or one value per deployment postfix of
   the application.

If the value cannot be worked out by hand, keep the Groovy expression for now and note it as a known limit. Do not
write a longer Groovy expression to work around a missing Jinja filter.

### Filters and operators that change a name

These Jinja filters and operators give the same value as the Groovy forms that this guide covers.

| Groovy                  | Jinja                      |
| ----------------------- | -------------------------- |
| `replaceAll('X','Y')`   | `\| replace('X', 'Y')`     |
| `toUpperCase()`         | `\| upper`                 |
| `toLowerCase()`         | `\| lower`                 |
| `trim()`                | `\| trim`                  |
| `substring(0, 4)`       | `[0:4]`                    |
| `tokenize('-')[0]`      | `.split('-')[0]`           |
| `tokenize('-')[-1]`     | `.split('-') \| last`      |
| `startsWith('X')`       | `.startswith('X')`         |
| `contains('X')`         | `'X' in value`             |
| `length()`              | `\| length`                |
| `?:`                    | `or`                       |
| `cond ? a : b`          | `a if cond else b`         |

> [!NOTE]
> Three names differ. `toUpperCase` and `toLowerCase` become the lower case `upper` and `lower`, and `startsWith`
> becomes the lower case `startswith`. A filter name that does not exist fails the build, so do not copy a Groovy name
> into a Jinja expression.

A Jinja expression always gives text. The Groovy form of a boolean or a number gives a value of that type, so
`${NS.startsWith('open')}` gives `true` and `{{ ns.startswith('open') }}` gives the text `True`. This is not a problem
for a parameter that a chart reads as a string, but check a parameter that a chart reads as a boolean or a number.

## Step 3: Apply the changes

1. Apply the case you chose in [Step 2](#step-2-choose-the-replacement).
1. Rename the file to `<name>.yml.j2`, if you added a Jinja expression to a file without this suffix.
1. Run the Instance pipeline for one environment, with the template version and the Solution Descriptor version of the
   reference run, as described in
   [How to Generate an Effective Set](/docs/how-to/generate-effective-set.md).
1. Open `environments/<cluster>/<environment>/` in the Instance repository and look at the parameter that held a Groovy
   expression. A Jinja expression must be resolved to a value. If it is still there, see
   [Known behaviour of Jinja expressions](#known-behaviour-of-jinja-expressions).

## Step 4: Check what the replacement resolves to

The Effective Set of every successful run is committed to the Instance repository, so the last commit before your change
is the reference.

1. Save the reference Effective Set of the environment before you change anything.

   ```bash
   cp -r environments/<cluster>/<environment>/effective-set /tmp/effective-set-before
   ```

1. Run the Instance pipeline for the environment, as in [Step 3](#step-3-apply-the-changes). Use the same template
   version and the same Solution Descriptor version as the reference run, otherwise the comparison also shows the
   differences of the versions.
1. Compare the new Effective Set with the reference. For a parameter that was a Groovy expression, the two values must
   be the same string.

   ```bash
   diff -r /tmp/effective-set-before environments/<cluster>/<environment>/effective-set
   ```

1. Check the Environment Instance files of the same run, in
   `environments/<cluster>/<environment>/Namespaces/`. A parameter that holds a Jinja expression must hold a resolved
   value there. A value that resolves to an empty value is not an error, so this is where you find it.

## Step 5: Roll out to the other environments

1. Apply the same change to the other environments of the product version.
1. For a Blue-Green environment, check the value of each side, as described in
   [Configure Blue-Green Deployment](/docs/how-to/blue-green-deployment-configure.md).
1. Repeat [Step 4](#step-4-check-what-the-replacement-resolves-to) for every environment.

## Known behaviour of Jinja expressions

These behaviours are confirmed by building Environment Instances and Effective Sets with each expression form.

| Expression                                                                   | Result                                                                                                              |
| ---------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| `{{ NAMESPACE }}`                                                            | An empty value. A macro name works only inside `${ }`, not inside `{{ }}`.                                          |
| `{{ current_env.composite_topology.baseline.originNamespace }}`              | An empty value for an environment without a Composite Structure.                                                    |
| `{{ <a-key-that-does-not-exist> \| default('') \| replace('-', '_') }}`      | An empty value, no error.                                                                                           |
| `{{ current_env.name if current_env.composite_topology.baseline else 'x' }}` | `x` for an environment without a Composite Structure.                                                               |
| `{{ namespace_by_deploy_postfix['<postfix>'] }}`                             | An empty value for a postfix of the other Blue-Green site, which the map holds as a member of a map, not as a name. |

The Groovy forms fail in a different way, because the Effective Set generator first translates them to its own template
engine and then resolves them with unknown names treated as errors.

| Groovy form                                                           | Result at Effective Set generation                               |
| --------------------------------------------------------------------- | ---------------------------------------------------------------- |
| `${<name>}` where no object provides `<name>`                         | An error, the job fails.                                         |
| `${(A ?: B).replaceAll('-','_')}`, a value that starts with a bracket | An error, the generator does not translate it.                   |
| `${CUSTOM_TIMEOUT ?: 30}` when `CUSTOM_TIMEOUT` is not defined        | No error, the value is `30`.                                     |
| `${NAMESPACE[0]}` and `${NAMESPACE.reverse()}`                        | An error, the template engine has no such form for a text value. |
| `${CUSTOM_TIMEOUT}` on its own, where no ParameterSet defines it      | An error, the job fails.                                         |

> [!WARNING]
> A Jinja value that resolves to an empty value is not an error, and the build does not report it. The parameter reaches
> the Effective Set generator empty, and the deployment fails later or runs with a wrong name. Check the resolved value
> in the Instance repository, as described in [Step 3](#step-3-apply-the-changes).

## Results

You have replaced the Groovy expressions of the environment:

- The Template repository and the Instance repository hold no Groovy expression, except the `${ }` values that hold only
  a name.
- Every `{{ }}` expression is in a `.j2` file.
- The Effective Set of the environment holds the same values as the reference run.

## Roll back

1. Revert the commits in the Template repository and the Instance repository.
1. Run the Instance pipeline for the environment.
1. Compare the Effective Set with the reference of [Step 4](#step-4-check-what-the-replacement-resolves-to). The values
   must be the same as before the migration.

## Related documentation

- [Jinja Macros and Context Variables](/docs/template-macros.md)
- [Configuration Standard](/docs/configuration-standard.md), rules TPL-14 and TPL-15
- [Environment Parameters](/docs/how-to/environment-specific-parameters.md)
- [How to Generate an Effective Set](/docs/how-to/generate-effective-set.md)
- [Configure Blue-Green Deployment](/docs/how-to/blue-green-deployment-configure.md)
