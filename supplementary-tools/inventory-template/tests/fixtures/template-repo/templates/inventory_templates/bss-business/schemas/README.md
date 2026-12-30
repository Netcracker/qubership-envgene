# Export schemas of ref-cluster/ref-env

These schemas decide which parameters of the reference environment `ref-cluster/ref-env` go to the Inventory Template, and
which parameters each new environment sets for itself. `init-schemas` wrote them as drafts: review them before you
run `generate-inventory-template`.

The schemas stay in the template repository. They do not go to the artifact: the template itself carries the
result of the rules, and `generate-env` reads the rules from it.

## Folder layout

The folders are the ones EnvGene uses for these objects. One file describes one Inventory object.

| File                                   | Inventory object                             |
|----------------------------------------|----------------------------------------------|
| `env_definition.yml`                   | Environment Inventory (`env_definition.yml`) |
| `parameters/<name>.yml`                | Environment Specific ParameterSet            |
| `credentials/<name>.yml`               | Shared Credentials File                      |
| `shared_template_variables/<name>.yml` | Shared Template Variable File                |

A schema is a YAML file (`.yml`). One object has one file. An object without a schema is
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

A ParameterSet with applications:

```yaml
spec:
  name: keep
  version: exclude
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
the parameter in the template, in `values/<env>.yml` and in the files of the new environment. The draft has an empty `_description: ""` at every
parameter: fill it at least for every `require` parameter, what it is and where to take the value. An empty
description is not written.

## What to edit

1. `env_definition.yml`: ready to use. Edit only if a parameter needs another rule.
2. `credentials/`: the values are never copied, only the Credential ID, `type`, and the names of the `data` fields.
   `envgeneNullValue` in the values is expected. Set `exclude` for a field that the new environment does not need.
3. `parameters/`: the main work. For each parameter decide: common to all environments, `keep`. Own in each
   environment, `require` plus `_description`. Not needed, `exclude`.
4. `shared_template_variables/`: the same as `parameters/`.

Resource Profile Overrides are not supported: `envSpecificResourceProfiles` is `exclude` in the default schema of
`env_definition.yml`.

`name` of a ParameterSet is `keep`: with `require` the ParameterSet loses its name. `version` is `exclude`: it is not
transferred.

## Next steps

```text
python -m inventory_template generate-inventory-template --env <reference env directory> --template-repo <template repo> --name <name>
python -m inventory_template init-values --template-repo <template repo> --name <name> --target-env <env>
python -m inventory_template generate-env --env <target env directory> --template-repo <template repo> --name <name>
```

`init-values` is optional: run it for a target environment whose values are known in advance.

After you edit the rules, run `generate-inventory-template` again: it rewrites the template by these schemas.

After the reference environment changes, run `init-schemas` again: it adds new objects and parameters and keeps your
edits. Then run `generate-inventory-template`: it reports the new parameters, and the rules of parameters and
objects that are no longer in the reference environment.
