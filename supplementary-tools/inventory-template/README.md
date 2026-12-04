# inventory-template

A library that exports the Inventory of an EnvGene reference environment to an Inventory Template and creates or
updates target environments from it. Self-contained, with no network and no EnvGene imports.

> [!WARNING]
> Alpha. The CLI and the output may change without notice, and it is not yet battle-tested. Verify the results
> before relying on it.

## Dependencies

`python3` 3.12, `ruamel.yaml`, `jsonschema`. No network, no external EnvGene imports.

## Invoke

Run from this directory:

```sh
python3 -m inventory_template_cli init-schemas                --env <reference-env> --workspace <workspace>
python3 -m inventory_template_cli generate-inventory-template --env <reference-env> --workspace <workspace>
python3 -m inventory_template_cli init-values                 --env <target-env>    --workspace <workspace>
python3 -m inventory_template_cli generate-env                --env <target-env>    --workspace <workspace>
```

- `--env`: the environment directory, `<instance-repo>/environments/<cluster>/<environment>`. The reference
  environment for `init-schemas` and `generate-inventory-template`, the target environment for `init-values` and
  `generate-env`. The target environment directory does not have to exist.
- `--workspace`: the working directory of one reference environment. Required. The tool creates the directories in
  it. Keep it outside the `environments/` directory of an Instance repository.

The commands run in this order:

1. `init-schemas` creates the export schemas. Set the rules and descriptions in them by hand.
2. `generate-inventory-template` creates the Inventory Template.
3. `init-values` creates the Inventory values of a target environment. Set the values in them by hand.
4. `generate-env` creates or updates the target environment. Set the credential values in the environment, review
   with `git diff`, and commit.

The tool writes the target environment files and does not commit. A command exits non-zero on an error and then
writes no file.

## Output

```text
<workspace>/
  schemas/                                 init-schemas: one export schema per Inventory object
    README.md                              how to edit the schemas
    env_definition.yml
    parameters/<name>.yml
    credentials/<name>.yml
    shared_template_variables/<name>.yml
  template/inventory-template.yml          generate-inventory-template
  values/<cluster>/<env>/                  init-values: Inventory values of one target environment
    env_definition.yml
    parameters/<name>.yml
    shared_template_variables/<name>.yml
```

`generate-env` writes the Inventory objects of the target environment to the Instance repository, at the level the
template gives (`env`, `cluster` or `site`). It prints a report: created and changed files, values taken from
Inventory values, values not applied with the reason, and parameters left as `envgeneNullValue`.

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
  version: keep
  parameters:
    replicas:
      _rule: keep
      _description: Number of replicas. Same for all environments.
    apiUrl:
      _rule: require
      _description: Public URL of the API in this environment
    timeout: keep
```

`_description` is written as a comment above the parameter in the template, in Inventory values and in the
environment files. A list of items with `appName` or `name` is processed item by item. Any other list is one value.

The tool has a default schema of `env_definition.yml`. Resource Profile Overrides are not supported:
`envSpecificResourceProfiles` is `exclude` there.

## Inventory values

`init-values` writes every parameter of the schema with `envgeneNullValue` and its description. `envgeneNullValue`
means "not set". There are no Inventory values for credentials. A rerun adds new parameters and keeps the values
set by hand.

`generate-env` applies a value from Inventory values by the rule of the parameter:

| Rule      | In the environment before       | Result                                    |
|-----------|---------------------------------|-------------------------------------------|
| `require` | Absent or `envgeneNullValue`    | The value from Inventory values           |
| `require` | Set                             | The value of the environment stays        |
| `keep`    | Any                             | The template value. Not applied           |
| `exclude` | Any                             | Not changed. Not applied                  |

A value is not applied either when its path is not in the schema, or when the object has no schema or no template
entry.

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

- Create a new environment from a working one: export the template, fill in Inventory values, run `generate-env`.
- Keep an environment in line with its reference environment: export a new template and run `generate-env` on the
  existing environment. Values set in the environment stay.

A full sample is in [docs/samples/inventory-template](../../docs/samples/inventory-template/README.md). The design
is in [docs/analysis/inventory-template-v4.md](../../docs/analysis/inventory-template-v4.md).

## Tests

```sh
python3 -m pytest tests/
```

The tests run the real commands on the fixtures in `tests/fixtures`: a reference environment, export schemas and
Inventory values. They check the created environment against the expected files, a rerun, and the error on
credentials in Inventory values.
