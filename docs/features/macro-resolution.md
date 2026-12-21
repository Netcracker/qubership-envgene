# Macro resolution and parameter interpolation

- [Description](#description)
- [Two syntaxes, two moments](#two-syntaxes-two-moments)
- [Where a reference looks](#where-a-reference-looks)
- [References across levels](#references-across-levels)
- [References across contexts](#references-across-contexts)
- [Predefined macros by context](#predefined-macros-by-context)
- [When a reference does not resolve](#when-a-reference-does-not-resolve)
- [Related documentation](#related-documentation)

## Description

A parameter value can reuse another parameter instead of repeating it. EnvGene has two syntaxes for that: a Jinja
expression `{{ ... }}` and a calculator macro reference `${ ... }`. They resolve at different moments and against
different data, so a name that works in one does not work in the other.

This document tells a template author what a `${ ... }` reference can reach, what it cannot, and what happens when it
fails. Parameter precedence and merging across levels is a separate subject, see
[Parameters Priority](/docs/features/calculator-cli.md#version-20-parameters-priority).

## Two syntaxes, two moments

| Property | `{{ ... }}` Jinja expression               | `${ ... }` calculator macro reference           |
|----------|--------------------------------------------|-------------------------------------------------|
| Resolved | when the Environment Instance is generated | when the Effective Set is calculated            |
| Reads    | the rendering context, `current_env`       | the parameters of the object's level and above  |
| Lives in | a `.j2` file only                          | any parameter value, plain YAML included        |
| Result   | a literal written into the instance        | the reference stays in the instance as text     |

Use a Jinja expression for a value that must be fixed before deployment and comes from the inventory or the Cloud
Passport. Use a calculator reference for a value that exists only after the whole Environment is assembled, such as a
Namespace name or another parameter. The choice rule is
[TPL-15](/docs/configuration-standard.md#tpl-15---prefer-a-macro-over-a-jinja-expression-should).
Jinja belongs only in a `.j2` file, per [TPL-1](/docs/configuration-standard.md#tpl-1---jinja-lives-only-in-j2-templates-must).

The two do not see each other. A Jinja expression cannot read a parameter set elsewhere in the same file, and a
`${ ... }` reference cannot read `current_env`.

## Where a reference looks

Given `KEY2: ${KEY}`, EnvGene looks for `KEY` in the parameters of the **same context** as `KEY2`, on the **same
level or a level above**. Three words decide the result:

- Context: `deployParameters`, `e2eParameters`, or `technicalConfigurationParameters`. Each is resolved separately.
- Level: Tenant, Cloud, Namespace, Application, from the top down.
- Source: the ParameterSets an object references count as part of that object.

```yaml
# namespace.yml
deployParameters:
  service_port: 8080
  health_check_port: ${service_port}   # same object, resolves
```

A reference to a key of the same object always resolves. The next two sections cover the two directions that leave it.

## References across levels

A reference reaches **up**: a Namespace parameter can name a Cloud or Tenant key, and a Cloud parameter can name a
Tenant key.

```yaml
# tenant.yml deployParameters
site_code: "eu01"

# cloud.yml deployParameters
storage_class: "fast-${site_code}"
```

A reference to a lower level is wrong. A Cloud parameter that names a Namespace key stops the Effective Set run, and the
log names the parameter. The same direction from the Tenant is not rejected today, so one author's Tenant-to-Cloud
reference may seem to work. Do not rely on it. The rule for every level is the same: a reference never names a level
below its own.

| Reference from | to Tenant | to Cloud     | to Namespace | to Application |
|----------------|-----------|--------------|--------------|----------------|
| Tenant         | yes       | not allowed  | not allowed  | not allowed    |
| Cloud          | yes       | yes          | fails        | fails          |
| Namespace      | yes       | yes          | yes          | not allowed    |
| Application    | yes       | yes          | yes          | yes            |

"Fails" stops the run. "Not allowed" is outside the contract and the run is not guaranteed to stop. When two levels
need one value, set it on the higher level and reference it from below.

## References across contexts

A reference reads only its own context. The same key in two contexts is two independent values.

```yaml
deployParameters:
  registry_url: "https://registry.internal.example.com"
e2eParameters:
  registry_url: "https://registry.example.com"
```

| Reference from                     | to `deployParameters` | to `e2eParameters` | to `technicalConfigurationParameters` |
|------------------------------------|-----------------------|--------------------|---------------------------------------|
| `deployParameters`                 | yes                   | fails              | fails                                 |
| `e2eParameters`                    | not allowed           | yes                | not allowed                           |
| `technicalConfigurationParameters` | not allowed           | fails              | yes                                   |

The "not allowed" cells are outside the contract in the same sense as above: a run may complete, and the value is
then unrelated to what the author meant. A value that several contexts need is set in each of them.
[TPL-16](/docs/configuration-standard.md#tpl-16---no-deploy-scope-macro-in-a-pipeline-or-runtime-parameter-must)
applies this to deploy-scope macros, and
[TPL-7](/docs/configuration-standard.md#tpl-7---build-urls-from-the-cloud-passport-host-must) gives the
generation-time form for a host.

## Predefined macros by context

Predefined calculator macros such as `NAMESPACE`, `CLOUDNAME`, and `APPLICATION_NAME` are deploy-scope parameters.
They are available to `deployParameters` only. A pipeline or runtime parameter that needs the same fact builds it at
generation with a Jinja expression.

| Context                            | Predefined macros | Level limit                                       |
|------------------------------------|-------------------|---------------------------------------------------|
| `deployParameters`                 | available         | each macro lists its own level in the catalogue   |
| `e2eParameters`                    | not available     | -                                                 |
| `technicalConfigurationParameters` | not available     | -                                                 |

The catalogue, with the level each macro is limited to, is in
[Template Macros](/docs/template-macros.md#calculator-command-line-tool-macros). A Namespace-level macro on a Cloud or
Tenant object follows the same level rule as any other reference.

## When a reference does not resolve

A `${ ... }` that names no parameter in reach is an error, not an empty value. The Effective Set step stops, writes
nothing for the run, and names the parameter:

```text
Could not process expression for parameter <name> with value: <value>
```

This is the opposite of a Jinja expression on a missing key, which renders empty. Guard a Jinja reference that can be
absent with `| default(...)`, per
[TPL-4](/docs/configuration-standard.md#tpl-4---a-reference-never-fails-on-a-missing-value-should).

`envgeneNullValue` is not an unresolved reference. It marks a value the operator must fill in. See
[Working with envgeneNullValue](/docs/tutorials/envgene-null-value.md).

## Related documentation

- [Template Macros](/docs/template-macros.md) - the catalogue of Jinja and calculator macros.
- [Calculator CLI](/docs/features/calculator-cli.md#effective-set-v20) - the Effective Set contexts.
- [Parameters Priority](/docs/features/calculator-cli.md#version-20-parameters-priority) - which level wins for a key
  set on several.
- [`e2eParameters`](/docs/e2e-parameters.md) - the pipeline parameters EnvGene reads.
