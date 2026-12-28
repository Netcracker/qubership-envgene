# PLACE-13

- [PLACE-13](#place-13)
  - [Description](#description)
  - [Input parameters](#input-parameters)
  - [Processing flow](#processing-flow)
  - [Result](#result)
  - [Error handling](#error-handling)
  - [Related documentation](#related-documentation)

## Description

PLACE-13 reports a deploy parameter that is not accepted by every application the value reaches.
It reads effective deploy parameters, solution descriptors, and a Helm parameter catalog.
It does not edit files. Cloud Passport contract keys stay with PLACE-4.

The rule is enabled by default. It runs after PLACE-4 and before PLACE-12.
Reports list it in that same place.

## Input parameters

| Parameter | Source | Required | Default | Values / format | Effect |
| --- | --- | --- | --- | --- | --- |
| `index` | Discovery → `check` | Yes | None | `RepoIndex` | Supplies environments and solution descriptors |
| `full` | Effective parameters | Yes | None | Effective sets | Supplies deploy parameter leaves |
| `connections` | Caller → `check` | Yes | None | `Connections` | Shows which environments share a parameter file |
| `--helm-parameter-catalog` | CLI | No | Built from solution descriptors | Directory of `<application>.yaml` catalogs | Skips chart download and uses the supplied catalogs |

## Processing flow

1. **Choose the catalog**

   1. Use `--helm-parameter-catalog` when it is set.
   2. Otherwise, when at least one `Inventory/solution-descriptor/*.{yaml,yml}` exists,
      download the Helm charts named by those descriptors and build the catalog.
      The catalog YAML is saved beside the HTML and JSON reports, in `envgene-linter-helm-parameter-catalog`.
      `sd.yaml`, `sd.yml`, `delta_sd.yaml`, and `delta_sd.yml` are read, along with any other `.yaml` or `.yml` file in that directory.
      Each application is `applications[].version` in `App:Ver` form and its `deployPostfix`.
      The schema version is not used.
      A `services[]` entry with `image_type` set to `image` is a container image.
      The catalog does not look for its `values.schema.json` and does not list it as unresolved.
      An entry with `image_type` `service`, and an entry with no `image_type`, are still matched to a schema.
      A direct dependency in the parent `Chart.yaml` adds that chart's `values.schema.json`.
      The catalog prefixes those keys with the dependency name, or with its alias when the dependency has one.
      A parent value `child.site.install` is accepted when the dependency is named `child` and the subchart
      schema accepts `site.install`.
      An environment is checked against the application version named in its own descriptor.
      Another environment may deploy a different version of the same application, and that version has its own catalog.
      GitHub Packages uses `GITHUB_TOKEN` or `GH_TOKEN` with `read:packages`. The token is not written into the report.
   3. When no descriptor exists and no catalog was passed, mark PLACE-13 not applicable.

2. **Leave an environment out when it has no descriptor**

   Other environments that have a descriptor are still checked.

3. **Judge each deploy parameter**

   Compare the key with the catalogs of the applications that value reaches.
   A key marked `internal` or `envSpecific` is silent.
   A key every reached application accepts is silent.
   Credential macros are compared as text.
   Parameters blocked because a reached application has a service with no `values.schema.json` join one Review
   for the whole repository. The card names each application version and the services without a schema.
   It does not list the parameters.
   The files on the card are the solution descriptors that name those applications.
   One application version stays one sentence, including when several environments deploy it.
   The suggestion records each service that has no `values.schema.json`.
   It does not ask for a schema to be created.
   Parameters in one file that no application accepts are one Review for that file.
   The suggestion proposes removing the listed keys and waits for approval.
   It does not change the file.
   `env-specific-param.yml` groups parameters that reach an application absent from the catalog into one Review.
   The suggestion records that absence and does not create a catalog entry.
   A file with one such parameter keeps a Review for that parameter.
   The grouped card lists the parameter names and does not repeat their values.
   `env-specific-param.yml` is compared even when the application has no Helm chart.
   Cloud parameters in that file still reach an application whose chart did not load.
   Any other parameter file leaves that application out of comparison.
   A download failure is one Review for the repository.
   The card lists each application version and the solution descriptors that name it.
   It does not list the parameters that would have reached those applications.
   A Helm chart that was downloaded but could not be read is also one Review.
   That card names each application version, the error, and the solution descriptors.

## Result

Findings are Warning. The rule records Fix when the suggestion names a destination,
and Review when the reader must choose or confirm.
JSON writes `action` as `Review` for every PLACE-13 finding.

The report keeps PLACE-13 after PLACE-4 and before PLACE-12.
HTML and JSON use the same order.

## Error handling

A failure while loading one `App:Ver` artifact leaves the other versions cataloged.
Every environment is checked against the versions that loaded.
When the failure is a download of the deployment artifact, those applications become one Review.
The card names each application version and the solution descriptors that name it.
Parameters of those applications are not compared with a Helm schema, except in `env-specific-param.yml`.
The suggestion asks to report those coordinates as not downloadable and waits for approval.
It does not change the solution descriptors.
A Helm chart that downloaded but could not be read becomes one Review for that version.
The card names the application version, the error, and the solution descriptors.
The suggestion records that application as not schema-validated.
It does not change the chart, the solution descriptor, or the parameter files.
`env-specific-param.yml` is still compared.
Any other parameter file is not compared when that application has no loaded Helm chart.
A loaded chart that is missing `values.schema.json` stays one Review for the repository.
The card names each application version and the services without a schema.
It does not list the parameters.
The files on the card are the solution descriptors that name those applications.
The suggestion records each service that has no `values.schema.json`.
It does not ask for a schema to be created.
A failure before any catalog is built, such as a temporary directory that cannot be created, fails PLACE-13 for the repository.
The same happens when every artifact fails to load. The other rules still run.

When `--helm-parameter-catalog` is set, an unreadable solution descriptor, a missing applications list, or a version that is not `App:Ver` skips that environment.
The other environments are still checked.

## Related documentation

- [Reports](/supplementary-tools/envgene-linter/docs/algorithms/reports.md)
- [Changelog](/supplementary-tools/envgene-linter/CHANGELOG.md)
