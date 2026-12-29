# helm-param-catalog

A library that builds a per-application catalog of the Helm parameters each application's charts accept, from
one or more EnvGene Solution Descriptors or deploy plans. Self-contained.

Reusable wherever you need to know which parameters an application's charts accept: validating a value against
the schema, documenting the supported surface, or deciding where a parameter belongs. The parameters
normalization flow is one consumer that uses the catalog to decide whether a deployment parameter is accepted by
its application.

> [!WARNING]
> Alpha. The CLI and the output may change without notice, and it is not yet battle-tested. Verify the results
> before relying on it.

## Dependencies

`python3`, `PyYAML`, `urllib3`.

## Invoke

```sh
python3 generate_helm_parameter_catalog.py \
  <sd.yml-or-deploy-plan.yml> [<more> ...] \
  [--appdefs-dir <AppDefs>] [--regdefs-dir <RegDefs>] \
  [--output-dir <dir>] [--cache-dir <dir>] [--resource-profile <name>]
```

It resolves each application's AppDef and RegDef, downloads the Deployment Descriptor and each Helm chart from
the registry, reads every service's `values.schema.json`, and writes the catalog under `--output-dir` (default
`artifacts/helm-parameter-catalog/`), caching downloads under `--cache-dir` (default
`tmp/helm-parameter-catalog/`). `--resource-profile <name>` keeps only that resource profile in the extracted
output, and the default keeps all.

Authenticated registries use `ARTIFACTORY_USERNAME` (or `ARTIFACTORY_USER`) with `ARTIFACTORY_PASSWORD` or
`ARTIFACTORY_TOKEN`, a bare `ARTIFACTORY_TOKEN` bearer token, or a matching `~/.netrc` entry. A missing AppDef,
RegDef, Deployment Descriptor, or registry credential is a blocking error.

## Output

`<output-dir>/<application>.yaml` per application, plus an `index.yaml`. Alongside each application it also writes
`<application>/resource-profiles/<chart>/<profile>.yaml` and `<application>/default-values/<chart>/values.yaml`
extracted from the charts. Each catalog holds:

- `supportedParameters`: the sorted union of accepted keys across the application's services.
- `parameters[]`: each key with `definedByServices`.
- `services[]`: per service, its `parameters[]`. Each parameter carries its `key` and `type`, plus whatever the
  schema defines: `required`, `jsonPointer`, `description`, `title`, `default`, `additionalProperties`,
  `internal`, and `envSpecific`.
- `unresolvedServices`: services whose `values.schema.json` was not found. A partial unresolved set makes
  `supportedParameters` incomplete for that application.
- `services[]` entries with `image_type` `image` are container images. The catalog does not match them to a
  schema and does not list them in `unresolvedServices`.
- A direct Helm dependency in the parent `Chart.yaml` adds that chart's `values.schema.json`.
  Those keys are prefixed with the dependency name, or with its alias when the dependency has one.

## Constraints

- One version per application across the supplied descriptors. A single catalog file cannot represent two
  versions of the same application, so the generator stops on a version conflict.
- Build once and reuse the catalog across comparisons, lint runs, and other consumers.
- Helm values only. Not a source for runtime, e2e, credential, namespace, or cloud parameters, and not a
  statement of parameter ownership.

## Tests

```sh
python3 -m pytest tests/
```
