# Inventory Template CLI

A CLI that exports the Inventory of an EnvGene reference environment to an Inventory Template and creates or
updates target environments from it. Self-contained, with no network and no EnvGene imports.

> [!WARNING]
> Alpha. The CLI and the output may change without notice, and it is not yet battle-tested. Verify the results
> before relying on it.

## Dependencies

`python3` 3.12, `ruamel.yaml`, `jsonschema`. No network, no external EnvGene imports.

## Invoke

Run from this directory:

```sh
python3 -m inventory_template init-schemas                --env <reference-env> --template-repo <template-repo> --name <name>
python3 -m inventory_template generate-inventory-template --env <reference-env> --template-repo <template-repo> --name <name>
python3 -m inventory_template init-values                 --template-repo <template-repo> --name <name> --target-env <env>
python3 -m inventory_template generate-env                --env <target-env> --template-repo <template-repo> --name <name>
python3 -m inventory_template generate-env                --env <target-env> --template <template-file>
```

- `--env`: the environment directory, `<instance-repo>/environments/<cluster>/<environment>`. The reference
  environment for `init-schemas` and `generate-inventory-template`, the target environment for `generate-env`. The
  target environment directory does not have to exist, `<instance-repo>/environments/` does.
- `--template-repo`: the root of the template repository. The tool works in the folder of the template,
  `<template-repo>/templates/inventory_templates/<name>/`, and creates it if it does not exist.
- `--name`: the name of the Inventory Template, for example `bss-business`: lowercase Latin letters, digits and
  single hyphens. It names the folder and the template file and is written to `metadata.name`. It does not contain
  the name of the reference environment or a version.
- `--target-env`: the name of the target environment, without the cluster. It names the file `values/<env>.yml`.
- `--template`: the template file, for example `templates/inventory_templates/<name>/<name>.yml` from the artifact. `generate-env` takes either
  `--template`, or `--template-repo` with `--name`.

The commands run in this order:

1. `init-schemas` creates the export schemas. Set the rules and descriptions in them by hand, where the defaults do
   not fit.
2. `generate-inventory-template` creates the Inventory Template by the schemas. Run it again after you edit the
   rules: it rewrites the template.
3. Optional: `init-values` creates the Inventory values of a target environment whose values are known in advance.
   Set the values in them by hand.
4. Commit the template folder to the template repository.
5. `generate-env` creates or updates the target environment. Set the credential values in the environment, review
   with `git diff`, and commit.

The tool writes the files and does not commit. A command exits non-zero on an error and then writes no file.

## Output

```text
<template-repo>/templates/inventory_templates/<name>/
  <name>.yml                              generate-inventory-template: the Inventory Template     goes to the artifact
  values/<env>.yml                        init-values: Inventory values of one target environment  goes to the artifact
  schemas/                                init-schemas: one export schema per Inventory object     stays in the repository
    README.md                             how to edit the schemas
    env_definition.yml
    parameters/<name>.yml
    credentials/<name>.yml
    shared_template_variables/<name>.yml
```

`generate-env` writes the Inventory objects of the target environment to the Instance repository, at the level the
template gives (`env`, `cluster` or `site`). It prints a report: created and changed files, values taken from
Inventory values, values not applied with the reason, and parameters left as `envgeneNullValue`.

`generate-env` does not read the export schemas. It takes the rule of a parameter from the template: a parameter
with `envgeneNullValue` is `require`, a parameter with a value is `keep`, an `exclude` parameter is not in the
template. The descriptions are the comments of the template.

## Rules

Each parameter in an export schema has a rule:

| Rule      | Purpose                              | In the template                    |
|-----------|--------------------------------------|------------------------------------|
| `keep`    | The value is the same for the model  | Value of the reference environment |
| `require` | Each environment has its own value   | `envgeneNullValue`                 |
| `exclude` | Not transferred                      | Absent                             |

The rule of a parameter is its own `_rule`, otherwise the `_rule` of the nearest parent, otherwise the `_rule` of
the root of `spec`, otherwise `require`. An object without a schema gets `require` for all its parameters.

```yaml
apiVersion: v1
kind: InventoryExportSchema
metadata:
  objectType: ParameterSet
  name: bss-tuning
  source: cluster-01/ref-env
spec:
  _rule: require
  name: keep
  version: exclude
  parameters:
    replicas:
      _rule: keep
      _description: Number of replicas. Same for all environments.
    apiUrl:
      _rule: require
      _description: Public URL of the API in this environment
    timeout: keep
```

`_description` is written as a comment above the parameter in the template. From the template it goes to the
Inventory values and to the environment files. A list of items with `appName` or `name` is processed item by item. Any other list is one value.

The tool has a default schema of `env_definition.yml`. Resource Profile Overrides are not supported:
`envSpecificResourceProfiles` is `exclude` there.

A `keep` parameter whose value in the reference environment is `envgeneNullValue` is an error:
`generate-env` would read it as `require`.

## Regenerate after the reference environment changes

1. `init-schemas` again: it adds new objects and parameters with the rule `require` and keeps the rules and
   descriptions set earlier.
2. Set the rules of the new parameters.
3. `generate-inventory-template` again. Against the previous template it reports:
   - new parameters and new objects;
   - schema rules of parameters and objects that are no longer in the reference environment (removed or renamed):
     a renamed object gets a new schema with `require`, the rules of the old schema are not carried over;
   - a reference environment other than the one the template was exported from.
4. If Inventory values exist, `init-values` again: it adds the new `require` parameters and keeps the values set
   by hand.

## Inventory values

One file per target environment: `values/<env>.yml` next to the template. Environment names are unique within a
template. `generate-env` finds the file by the name of the target environment.

```yaml
apiVersion: v1
kind: InventoryValues
metadata:
  template: bss-business
  env: new-env
spec:
  envDefinition:
    inventory:
      # URL of the Cluster as specified in kubeconfig
      clusterUrl: https://api.target-cluster.example.com:6443
  paramSets:
    bss-tuning:
      parameters:
        # Public API URL of the environment
        apiUrl: https://bss.new-env.target.example.com/api
  sharedTemplateVariables:
    site-vars:
      SITE_DOMAIN: target.example.com
```

`init-values` writes the `require` parameters of the template with `envgeneNullValue` and their descriptions.
`envgeneNullValue` means "not set". There are no Inventory values for credentials. A rerun adds new `require`
parameters and keeps the values set by hand, and warns about values of parameters that are not `require` in the
template.

`generate-env` applies a value from Inventory values by the rule of the parameter in the template:

| Rule      | In the environment before       | Result                                    |
|-----------|---------------------------------|-------------------------------------------|
| `require` | Absent or `envgeneNullValue`    | The value from Inventory values           |
| `require` | Set                             | The value of the environment stays        |
| `keep`    | Any                             | The template value. Not applied           |

A value is not applied either when its path or its object is not in the template.

## How generate-env updates an environment

- No file: the object is created from the template, with values from Inventory values.
- The file exists: `keep` values are overwritten, `require` and `exclude` values stay, new parameters are added,
  parameters that exist only in the environment stay. Descriptions are added above parameters without a comment.
- A shared object (`cluster` or `site`) that already exists does not change in a new environment, and Inventory
  values are not applied to it.
- The tool finds an object file in the same directories and order as the EnvGene build and updates the file the
  build reads. A new Shared Template Variable File is created in `configuration/`.

## Constraints

- One environment per run.
- Credential values are never exported. The template has only the Credential ID, `type` and the `data` field names.
- Credentials are written as plain text. A credentials file encrypted with SOPS cannot be updated.
- A ParameterSet is checked against the EnvGene ParameterSet format before it is written.
- The previous template is not stored: a parameter removed in the reference environment is not removed in the target
  environment.

## Use cases

- Create a new environment from a working one: export the template, optionally fill in Inventory values, run
  `generate-env`.
- Keep an environment in line with its reference environment: export a new template and run `generate-env` on the
  existing environment. Values set in the environment stay.

A full sample is in [docs/samples/inventory-template](../../docs/samples/inventory-template/README.md). The design
is in [docs/analysis/inventory-template.md](../../docs/analysis/inventory-template.md).

## Tests

```sh
python3 -m pytest tests/
```

The tests run the real commands on the fixtures in `tests/fixtures`: a reference environment and a template
repository with export schemas and Inventory values, the same as in the sample. They check the created environment
against the expected files, the environment from the template file alone, a rerun, an update from a new template,
the reports of a regeneration, and the errors.
