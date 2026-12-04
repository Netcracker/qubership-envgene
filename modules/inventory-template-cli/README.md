# Inventory Template CLI

A command line tool that copies the Inventory of one EnvGene environment to new environments.

You take a working environment (the **reference environment**), and the tool:

1. Creates **schemas**: one file per Inventory object. In a schema you decide, for each parameter, what happens to it in
   new environments.
2. Creates a **template**: the Inventory of the reference environment, after the rules of the schemas are applied.
3. Creates **Inventory values** for a target environment: one file per object with every parameter and its
   description. You fill in the values of the target environment there.
4. Creates or updates the **target environment** from the template and its Inventory values.

The tool changes files in your local copy of the repository. It does not commit. You review the changes with
`git diff` and commit them yourself.

## Install

You need Python 3.12. Check it with `python --version`. Run the commands from the root of the repository.

Windows (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e modules/inventory-template-cli
python -m inventory_template_cli --help
```

Linux or macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e modules/inventory-template-cli
python -m inventory_template_cli --help
```

`--help` shows four commands: `init-schemas`, `generate-inventory-template`, `init-values`, and `generate-env`.

Each time you open a new terminal, activate `.venv` again. If PowerShell does not allow `Activate.ps1`, run
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first.

A sample with a reference environment, a workspace and a target environment is in
[docs/samples/inventory-template](../../docs/samples/inventory-template/README.md).

## Workspace

Every command takes `--workspace`: the working directory of one reference environment. The tool creates the
directories and files in it:

```text
<workspace>/
  schemas/                                 init-schemas
    README.md                              how to edit the schemas
    env_definition.yml                     Environment Inventory
    parameters/<name>.yml                  ParameterSets
    credentials/<name>.yml                 Shared Credentials Files
    shared_template_variables/<name>.yml   Shared Template Variable Files
  template/inventory-template.yml          generate-inventory-template
  values/<cluster>/<env>/                  init-values, one directory per target environment
    env_definition.yml
    parameters/<name>.yml
    shared_template_variables/<name>.yml
```

Use one workspace per reference environment. Keep the workspace outside the `environments/` directory of an
Instance repository.

## Commands

| Command                       | What it does                                                      | `--env`                 |
|-------------------------------|-------------------------------------------------------------------|-------------------------|
| `init-schemas`                | Creates the schemas from the reference environment                | Reference environment   |
| `generate-inventory-template` | Creates the template from the reference environment               | Reference environment   |
| `init-values`                 | Creates the Inventory values of a target environment              | Target environment      |
| `generate-env`                | Creates a new environment, or updates an existing one             | Target environment      |

| Option        | Value                                                                                 |
|---------------|---------------------------------------------------------------------------------------|
| `--env`       | Directory of the environment: `<repository>/environments/<cluster>/<environment>`     |
| `--workspace` | Working directory of the reference environment. Required                              |

## Quick start

Set the paths once. Replace them with your own.

```powershell
$REF = "C:\repos\instance-repo\environments\cluster-01\ref-env"     # reference environment
$NEW = "C:\repos\onsite-repo\environments\onsite\bss-prod"         # target environment
$WS  = "C:\work\ref-env"                                           # workspace
```

The target environment directory does not have to exist. The tool creates it.

```powershell
# 1. Create the schemas: $WS\schemas
python -m inventory_template_cli init-schemas --env $REF --workspace $WS

# 2. Edit the schemas: set keep / require / exclude and write descriptions (see below)

# 3. Create the template: $WS\template\inventory-template.yml
python -m inventory_template_cli generate-inventory-template --env $REF --workspace $WS

# 4. Create the Inventory values of the target environment: $WS\values\onsite\bss-prod
python -m inventory_template_cli init-values --env $NEW --workspace $WS

# 5. Fill in the values in $WS\values\onsite\bss-prod

# 6. Create or update the environment
python -m inventory_template_cli generate-env --env $NEW --workspace $WS

# 7. Set the credential values in the environment, review and commit
git -C C:\repos\onsite-repo diff
```

## Rules

Each parameter has a rule. The rule decides what goes to the template:

| Rule      | Purpose                              | In the template                    |
|-----------|--------------------------------------|------------------------------------|
| `keep`    | The value is the same for the model  | Value of the reference environment |
| `require` | Each environment has its own value   | `envgeneNullValue`                 |
| `exclude` | Not transferred                      | Not added                          |

How a rule is found for a parameter:

1. The `_rule` of the parameter.
2. Otherwise the `_rule` of the nearest parent.
3. Otherwise the `_rule` of the root of `spec`.
4. Otherwise `require`.

A parameter that is not in the schema takes the rule of its nearest parent that is. An object without a schema gets
`require` for all its parameters.

## Schema

```yaml
apiVersion: v1
kind: InventoryExportSchema
metadata:
  objectType: ParameterSet
  name: bss-tuning              # must be equal to the file name
  source: cluster-01/ref-env
spec:
  _rule: require                # rule of everything below that has no rule of its own
  name: keep
  version: keep
  parameters:
    replicas:
      _rule: keep
      _description: Number of replicas. Same for all environments.
    apiUrl:
      _rule: require
      _description: Public URL of the API in this environment. Format https://<host>/api
    timeout: keep               # short form, without a description
  applications:
    - appName: cloud-integration-platform
      parameters:
        LOG_LEVEL: keep
        DEFAULT_SECRET_ENABLED:
          _rule: require
          _description: Enable the default secret in this environment, true or false
```

- `_description` explains the parameter. It is written as a comment above the parameter in the template, in the
  Inventory values and in the environment files. An empty description is not written.
- A list of items with `appName` or `name`, such as `applications` of a ParameterSet, is processed item by item.
  `appName` is always copied. Any other list is one value.
- An empty map or list, such as `parameters: {}`, is copied as it is.

The tool has a default schema of `env_definition.yml`. `init-schemas` uses it for the schema of the reference
environment. Resource Profile Overrides are not supported: `envSpecificResourceProfiles` is `exclude` there.

## Inventory values

```yaml
apiVersion: v1
kind: InventoryValues
metadata:
  objectType: ParameterSet
  name: bss-tuning              # must be equal to the file name
spec:
  version: envgeneNullValue
  name: envgeneNullValue
  parameters:
    # Number of replicas. Same for all environments.
    replicas: envgeneNullValue
    # Public URL of the API in this environment. Format https://<host>/api
    apiUrl: https://bss.prod.example.com/api
```

- `init-values` writes every parameter of the schema with `envgeneNullValue`, whatever its rule. You fill in the
  values of `require` parameters. `envgeneNullValue` means "not set".
- Run `init-values` again after the schemas change: it adds the new parameters and keeps your values.
- There are no Inventory values for credentials. Set credential values in the environment.

`generate-env` uses the Inventory values of the target environment from the workspace, if they exist:

| Rule      | In the environment before       | Result                                                   |
|-----------|---------------------------------|----------------------------------------------------------|
| `require` | Not set or `envgeneNullValue`   | The value from Inventory values                          |
| `require` | Set                             | The value of the environment stays                       |
| `keep`    | Any                             | The value from the template; the value is not applied    |
| `exclude` | Any                             | Not changed; the value is not applied                    |

A value is not applied either if its path is not in the schema, or if the object has no schema or no template entry.
The tool lists every value that is not applied, with the reason.

## How generate-env works

For each object of the template, the tool checks the target environment:

- **No file**: creates it from the template, with the values from Inventory values.
- **The file exists**: updates it by the rules. `keep` values are overwritten. `require` and `exclude` values stay;
  a `require` value that is `envgeneNullValue` gets the value from Inventory values. New parameters are added.
  Applications are matched by `appName`. Parameters that exist only in the environment stay. Descriptions are added
  above the parameters that have no comment yet.
- **A shared object** (level `cluster` or `site`) already exists and the environment is new: the file does not
  change, and Inventory values are not applied to it.
- **Where the file is**: the tool looks for the file in the same directories and in the same order as the EnvGene
  build, and updates the file that the build reads. A new Shared Template Variable File is created in
  `configuration/`. Other copies of the object do not change.

Run the same command again with the same template and Inventory values, and nothing changes.

## Good to know

- Run `init-schemas` again after the reference environment changes. It adds new objects and parameters and keeps your
  edits.
- Credential values are never copied. The template has only the credential IDs, `type`, and the names of the `data`
  fields.
- An object that is referenced but is not in the repository is an error.
- A ParameterSet is checked against the ParameterSet format of EnvGene before it is written, and its `name` must be
  equal to the file name. A ParameterSet that the EnvGene build would reject is an error.
- If something is wrong, the tool shows all errors and does not write any file.
- The output has no colors when you write it to a file (`... > run.log`) or set `NO_COLOR=1`.
- Credentials are written as plain text. The tool cannot update a credentials file that is encrypted with SOPS.
