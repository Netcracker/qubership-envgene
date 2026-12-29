---
name: helm-param-catalog
description: Build a per-application Helm parameter catalog from EnvGene Solution Descriptors. Use when a migration or lint flow needs to know which deploy parameters each application's charts accept, before comparing effective sets or scoping a parameter to an application.
---

# helm-param-catalog

Builds `artifacts/helm-parameter-catalog/<application>.yaml`, the set of deploy parameters each application's
charts accept, from one or more Solution Descriptors. This is a deterministic tool, not a judgement step:
invoke it and read the result. Do not wrap it in a subagent.

## When to use

Once, before an effective-set comparison or any application-scope check. The catalog is
version-independent per application, so build it once and reuse it across every environment.

## Inputs

- One or more Solution Descriptor **or deploy-plan** paths (input type auto-detected by structure); `App:Ver`
  application versions.
- Registry credentials, through `ARTIFACTORY_USERNAME` with `ARTIFACTORY_PASSWORD` or `ARTIFACTORY_TOKEN`, or a
  `~/.netrc` entry.

## Invoke

```sh
python3 generate_helm_parameter_catalog.py <sd.yml-or-deploy-plan.yml> [<more> ...]
```

See `README.md` for the full contract and the non-standard-layout flags.

## Interpret the result

- Report per application: version, supported-parameter count, services with schemas, and services missing a
  schema.
- An application with any `unresolvedServices` has an incomplete `supportedParameters` set. A downstream "not
  accepted" verdict for that application is uncertain, not fact.
- A missing AppDef, RegDef, Deployment Descriptor, or registry credential is a blocking error. Stop and report
  it. Do not invent a catalog.

## Guardrails

- Never print or store credential values.
- Never commit a real customer's Solution Descriptor or its generated catalog as a fixture or sample.
