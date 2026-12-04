# Export schemas of ref-cluster/ref-env

These schemas decide which parameters of the reference environment `ref-cluster/ref-env` go to the Inventory template, and
which parameters each new environment sets for itself. `init-schemas` wrote them as drafts: review them before you
run `generate-inventory-template`.

## Folder layout

The folders are the ones EnvGene uses for these objects. One file describes one Inventory object.

| File                                   | Inventory object                             |
|----------------------------------------|----------------------------------------------|
| `env_definition.yml`                   | Environment Inventory (`env_definition.yml`) |
| `parameters/<name>.yml`                | Environment Specific ParameterSet            |
| `credentials/<name>.yml`               | Shared Credentials File                      |
| `resource_profiles/<name>.yml`         | Resource Profile Override                    |
| `shared_template_variables/<name>.yml` | Shared Template Variable File                |

A schema can be YAML (`.yml`) or JSON Schema (`.json`). One object has one file. An object without a schema is
exported with the rule `require` for all its parameters.

## Rules

| Rule      | In the template                    | In the new environment      |
|-----------|------------------------------------|-----------------------------|
| `keep`    | Value of the reference environment | Same value                  |
| `require` | `envgeneNullValue`                 | The engineer sets the value |
| `exclude` | Not exported                       | Not created                 |

- `keep`: the value is the same in every environment created from the template.
- `require`: each environment has its own value. The build fails while the value is `envgeneNullValue`.
- `exclude`: the parameter does not take part in the transfer.

When you update an existing environment, `keep` overwrites its value, `require` and `exclude` keep it.

## How a rule applies

A YAML schema has a header and, in `spec`, repeats the structure of the object:

```yaml
apiVersion: v1
kind: InventoryExportSchema
metadata:
  objectType: ParameterSet
  name: bss-tuning               # equal to the file name
  source: cl1/ref-env            # reference environment of the draft
spec:
  _rule: require                 # rule of everything below that has no rule of its own
  name:
    _rule: keep
    _description: ""
  parameters:
    replicas:
      _rule: keep
      _description: Number of BSS replicas. Same for all environments of the model.
    apiUrl:
      _rule: require
      _description: Public URL of the BSS API. Format https://<host>/api
```

- A parameter takes its own rule. Without one, it takes the `_rule` of the nearest map above it, then the `_rule` at
  the top of `spec`. Without any, `require`. A parameter can also be written short: `timeout: keep`.
- To set one rule for a whole map, write `_rule` inside the map and remove its parameters, or keep only the ones
  that need another rule.
- A list of items, each with `appName` or `name` (for example `applications` of a ParameterSet), is a list in the
  schema too: one item per application, found by its `appName`, with rules on its parameters. `appName` is always
  copied. Write a rule instead of the list (`applications: keep`) to give all items one rule.
- Any other list (for example a parameter value `[a, b]`) is one value: its rule applies to the whole list.
- An empty map or list (`parameters: {}`) is copied as it is, unless its rule is `exclude`.
- In JSON Schema, the same is `x-export-rule` and `description` on a node; a list is `"type": "array"` with one
  item schema per application in `items`, the application found by `"appName": {"const": "<name>"}`.

A ParameterSet with applications:

```yaml
spec:
  name: keep
  version: keep
  parameters: {}                     # the object has an empty map: copied as {}
  applications:
    - appName: cloud-integration-platform
      parameters:
        LOG_LEVEL: keep
        DEFAULT_SECRET_ENABLED:
          _rule: require
          _description: Enable the default secret in this environment, true or false
```

After the rules, a ParameterSet is checked against the ParameterSet format of EnvGene, and its `name` must be equal
to the file name, as the EnvGene build requires.

## Descriptions

`_description` explains a parameter to the engineer who fills the new environment. It is written as a comment above
the parameter in the template and in the generated files. The draft has an empty `_description: ""` at every
parameter: fill it at least for every `require` parameter, what it is and where to take the value. An empty
description is not written.

## What to edit

1. `env_definition.yml`: ready to use. Edit only if a parameter needs another rule.
2. `credentials/`: the values are never copied, only the Credential ID, `type`, and the names of the `data` fields.
   `envgeneNullValue` in the values is expected. Set `exclude` for a field that the new environment does not need.
3. `parameters/`: the main work. For each parameter decide: common to all environments, `keep`. Own in each
   environment, `require` plus `_description`. Not needed, `exclude`.
4. `resource_profiles/`, `shared_template_variables/`: the same as `parameters/`.

`name` and `version` of a ParameterSet are `keep`: with `require` the ParameterSet loses its name.

## Next steps

```text
python -m inventory_template_cli generate-inventory-template --env <reference env folder> --schema <this folder> --template template.yml
python -m inventory_template_cli generate-env                --env <target env folder>    --schema <this folder> --template template.yml
```

Run `init-schemas` again after the reference environment changes: it adds new objects and parameters and keeps your
edits.
