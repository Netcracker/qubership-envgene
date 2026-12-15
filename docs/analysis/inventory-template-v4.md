# Inventory Template: Create and Update an Environment from a Template (v4)

- [Overview](#overview)
- [Solution Architecture](#solution-architecture)
- [Objects](#objects)
- [Components](#components)
  - [init-schemas: export schemas](#init-schemas-export-schemas)
  - [generate-inventory-template: Inventory Template](#generate-inventory-template-inventory-template)
  - [init-values: Inventory values](#init-values-inventory-values)
  - [generate-env: target environment](#generate-env-target-environment)
  - [env_build: build check](#env_build-build-check)
- [Errors](#errors)
- [Changes to Existing Components](#changes-to-existing-components)
- [Examples](#examples)
- [Non-Functional Requirements](#non-functional-requirements)
- [Open Questions](#open-questions)

## Overview

### Problem

To create an environment based on an existing one, users copy its Environment Inventory by hand. EnvGene cannot:

- export an Environment Inventory together with the objects it references
- separate parameters that are common to all environments of a model from parameters of one environment
- keep a created environment in line with its reference environment
- take the parameter values of a new environment in one place: the engineer finds them in several files and enters
  them by hand

### Goal

- Export an **Inventory Template** from a reference environment: the Environment Inventory, Environment Specific
  ParameterSets, Shared Credentials Files and Shared Template Variable Files in one file.
- Create **Inventory values**: a draft of target environment values with a description of each parameter.
- Create the Environment Inventory of a **new environment** in the Instance repository from the template, with values
  from Inventory values.
- Update an **existing environment** from a new template and keep the parameters set in it.
- Block the environment build until its required parameters are set.

**Export schemas** define what goes into the template and into Inventory values. Each Inventory object has one export
schema.

### Scope

| Item                                  | Change type                                                                                |
| ------------------------------------- | ------------------------------------------------------------------------------------------ |
| Inventory Template CLI (working name) | New: commands `init-schemas`, `generate-inventory-template`, `init-values`, `generate-env` |
| Inventory export schema               | New                                                                                        |
| Inventory Template                    | New                                                                                        |
| Inventory values                      | New                                                                                        |
| `env_build`                           | Change: check for `envgeneNullValue` in `env_definition.yml`                               |

### Constraints

1. One CLI run processes one environment.
2. The previous template is not stored: `generate-env` compares the new template with the current state of the target
   environment. As a result:
   - a parameter removed in the reference environment is not removed in the target environment
   - a `keep` parameter changed by hand in the target environment is overwritten by the next `generate-env`
3. The commands do not delete files. A file that is no longer referenced is deleted by a separate repository check.
4. The lists of Inventory object references in the target environment are the same as in the reference environment.
   Objects that exist only in the target environment are not supported.
5. Changes to shared Inventory objects (levels `cluster` and `site`) must be backward compatible for all environments
   that use them.
6. The template does not use Jinja. Comments from the reference environment files are not copied.
7. Inventory values do not contain credential values.
8. A value from Inventory values is applied only to a `require` parameter that has no value in the target environment.
9. One Inventory values directory belongs to one target environment. The CLI does not check this.
10. Resource Profile Overrides are not supported: in the default Environment Inventory schema
    `envSpecificResourceProfiles` is `exclude`, so these objects are neither exported nor created.

## Solution Architecture

| Component                          | Status  | Purpose                                                                               |
| ---------------------------------- | ------- | ------------------------------------------------------------------------------------- |
| CLI: `init-schemas`                | New     | Creates draft export schemas from the reference environment                           |
| CLI: `generate-inventory-template` | New     | Exports the reference environment Inventory to a template using the schemas           |
| CLI: `init-values`                 | New     | Creates a draft of Inventory values for the target environment                        |
| CLI: `generate-env`                | New     | Creates or updates the target environment from the template and Inventory values      |
| `env_build`                        | Changed | Does not build the environment while `env_definition.yml` contains `envgeneNullValue` |

- The Inventory Template CLI writes the target environment files itself and does not commit them.
- The CLI follows EnvGene rules for finding Inventory objects and for write paths. The CLI does not use
  `env_inventory_generation` or `ENV_INVENTORY_CONTENT`.
- Export schemas are the only source of transfer rules. `generate-inventory-template` and `generate-env` must use the
  same export schema directory.
- Inventory values are the only input for the values of `require` parameters of the target environment. The engineer
  sets the values; the CLI only applies them. Without Inventory values `generate-env` works the same way, and
  `require` parameters get `envgeneNullValue`.

Artifacts and their owners:

| Artifact                     | Created by                    | Set by hand                                | Read by                                                      | Location                                                                                                 |
| ---------------------------- | ----------------------------- | ------------------------------------------ | ------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------- |
| Export schema directory      | `init-schemas`                | Rules and parameter descriptions           | `generate-inventory-template`, `init-values`, `generate-env` | CLI workspace                                                                                            |
| Inventory Template           | `generate-inventory-template` | —                                          | `generate-env`                                               | CLI workspace                                                                                            |
| Inventory values directory   | `init-values`                 | Parameter values of the target environment | `generate-env`                                               | CLI workspace, one directory per target environment. Outside `environments/`, the build does not read it |
| Target environment Inventory | `generate-env`                | Values after the environment is created    | `env_build`                                                  | Instance repository                                                                                      |

Workflow:

1. `init-schemas` creates the export schemas. Rules and descriptions are set in the schemas by hand.
2. `generate-inventory-template` creates the Inventory Template.
3. `init-values` creates a draft of Inventory values. The engineer sets the target environment values in it.
4. `generate-env` creates or updates the target environment Inventory from the template and Inventory values. The
   engineer checks the result, sets credential values and commits. After that `env_build` builds the environment.

![Inventory Template CLI components](/docs/images/inventory-template-components-v6.png)

## Objects

![Inventory Template objects](/docs/images/inventory-template-objects-v2.png)

| #   | Object                        | Description                                                                                                                                                               | Created by                    |
| --- | ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------- |
| 1   | Export schema                 | Export rules and parameter descriptions of one Inventory object                                                                                                           | `init-schemas`                |
| 2   | Inventory Template            | Inventory of the reference environment after the export schemas are applied                                                                                               | `generate-inventory-template` |
| 3   | Inventory values              | Values of one object of the target environment                                                                                                                            | `init-values`                 |
| 4   | Environment Inventory objects | Existing EnvGene objects: Environment Inventory and the objects it references (Environment Specific ParameterSet, Shared Credentials File, Shared Template Variable File) | —                             |

## Components

### init-schemas: export schemas

#### Purpose

Creates draft export schemas from the reference environment, so that rules and descriptions do not have to be written
from scratch. Rules and descriptions in the drafts are set by hand.

#### Export schema (object)

Defines the export rule and the description of each parameter of an Inventory object. Each object has one schema.

**Export rules** define what goes into the Inventory Template:

| Rule      | Purpose                            | In the template                    |
| --------- | ---------------------------------- | ---------------------------------- |
| `keep`    | The value is common to the model   | Value of the reference environment |
| `require` | Each environment has its own value | `envgeneNullValue`                 |
| `exclude` | Not transferred                    | Absent                             |

How the rules work when the target environment is created and updated is described in the `generate-env` section.

**Export schema directory.** The schemas of a reference environment are stored in one directory, one file per object.
The directory structure follows the Inventory structure in EnvGene: the subdirectory defines the object type, the file
name defines the object name.

| File path                              | Inventory object                  |
| -------------------------------------- | --------------------------------- |
| `env_definition.yml`                   | Environment Inventory             |
| `parameters/<name>.yml`                | Environment Specific ParameterSet |
| `credentials/<name>.yml`               | Shared Credentials File           |
| `shared_template_variables/<name>.yml` | Shared Template Variable File     |

**Format.** A schema is a YAML file. One object per file.

| Attribute                       | Description                                                                                              |
| ------------------------------- | -------------------------------------------------------------------------------------------------------- |
| `apiVersion`                    | `v1`                                                                                                     |
| `kind`                          | `InventoryExportSchema`                                                                                  |
| `metadata.objectType`           | Object type: Environment Inventory, ParameterSet, Shared Credentials File, Shared Template Variable File |
| `metadata.name`                 | Object name. Matches the file name                                                                       |
| `metadata.source`               | Reference environment: `<cluster>/<env>`                                                                 |
| `spec`                          | Object structure: the same parameters as in the object, without values                                   |
| `spec.<parameter>._rule`        | Export rule: `keep`, `require` or `exclude`                                                              |
| `spec.<parameter>._description` | Parameter description                                                                                    |

**How the rule of a parameter is resolved.** `_rule` is set in `spec` on a parameter or on a parent element, that is,
the map that contains the parameters. The root of `spec` can also have `_rule`. The short form `<parameter>: <rule>`
means `_rule` without a description.

For each parameter of the object the CLI walks the path from the root of `spec` to the parameter and selects the rule
as follows:

1. `_rule` of the parameter itself.
2. If there is none, `_rule` of the nearest parent element.
3. If there is none, `_rule` of the root of `spec`.
4. If there is no `_rule` anywhere on the path, `require`.

A parameter that is not in the schema gets the rule of its nearest parent element that is in the schema. If an object
has no schema, all its parameters get `require`.

```yaml
spec:
  _rule: require       # default rule for the object
  version: keep
  parameters:
    _rule: keep        # applies to the parameters inside parameters
    apiUrl: require
```

| ParameterSet parameter                    | Rule      | Source                      |
| ----------------------------------------- | --------- | --------------------------- |
| `version`                                 | `keep`    | Own                         |
| `name` (not in the schema)                | `require` | Root of `spec`              |
| `parameters.replicas` (not in the schema) | `keep`    | Parent element `parameters` |
| `parameters.apiUrl`                       | `require` | Own                         |

**Parameter description.** `_description` is set on a parameter and is written as a comment above it in the template,
in Inventory values and in the target environment files. An empty description is not written.

Example:

```yaml
apiVersion: v1
kind: InventoryExportSchema
metadata:
  objectType: ParameterSet
  name: bss-tuning
  source: ref-cluster/ref-env
spec:
  _rule: require
  version: keep
  name: keep
  parameters:
    replicas:
      _rule: keep
      _description: Number of replicas, common to the model
    timeout: keep
    apiUrl:
      _rule: require
      _description: Public API URL of the environment
```

**Default Environment Inventory schema.** It is part of the CLI, and the user can change it. Parameters that are not in
the table get `require`.

| Parameter                                                                                                          | Rule      | Reason                                                          |
| ------------------------------------------------------------------------------------------------------------------ | --------- | --------------------------------------------------------------- |
| `metadata`, `generatedVersions`, `security`                                                                        | `exclude` | Not set by hand                                                 |
| `inventory.environmentName`                                                                                        | `exclude` | Taken from the environment directory name                       |
| `inventory.tenantName`, `cloudName`, `cloudPassport`                                                               | `exclude` | Specific to the environment, not transferred from the reference |
| `inventory.clusterUrl`, `inventory.noCmdbVersion`                                                                  | `require` | Specific to the environment                                     |
| `inventory.deployer`                                                                                               | `exclude` | CMDB only. Not transferred, not an error                        |
| `inventory.description`, `inventory.owners`                                                                        | `exclude` | Describe the reference environment                              |
| `inventory.config.updateCredIdsWithEnvName`, `updateRPOverrideNameWithEnvName`, `mergeEnvSpecificResourceProfiles` | `exclude` | Settings of the reference environment                           |
| `envTemplate.name`, `envTemplate.artifact`                                                                         | `require` | Name and version of the Environment Template                    |
| `envTemplate.templateArtifact.artifact.version`                                                                    | `require` | Rule not confirmed                                              |
| `envTemplate.templateArtifact` (except the version)                                                                | `keep`    | Rule not confirmed                                              |
| `envTemplate.bgNsArtifacts.origin`, `envTemplate.bgNsArtifacts.peer`                                               | `require` | Versions of the Blue-Green environment                          |
| `envTemplate.additionalTemplateVariables`                                                                          | `require` | Template variables without a contract                           |
| `envTemplate.envSpecificParamsets`, `envSpecificE2EParamsets`, `envSpecificTechnicalParamsets`                     | `keep`    | ParameterSet names by namespace                                 |
| `envTemplate.sharedTemplateVariables`, `sharedMasterCredentialFiles`                                               | `keep`    | Names of shared files                                           |
| `envTemplate.envSpecificResourceProfiles`                                                                          | `exclude` | Resource Profile Overrides are not supported                    |
| `envTemplate.generatedProfileDefaults`                                                                             | `exclude` | Written by `env_build`                                          |

#### Finding the reference environment objects

The CLI takes object references from `env_definition.yml` of the reference environment. Reference lists with the
`exclude` rule are not read. The CLI finds each object the same way as the EnvGene build:

- first at the `env` level, then `cluster`, then `site`. The first file found is used, and its level is written to the
  template (`place`);
- a Shared Template Variable File is searched in the `configuration/` and `configurations/` directories, then in the
  whole `Inventory` directory of the environment;
- if an object has several files, the one the build reads is used. The others are not changed.

An object is identified by its type and file name. The schema is selected by the same values, so the object name must
be unique among objects of the same type in the repository. If an object is missing in the repository, this is an
error.

#### How it works

1. Finds the Inventory objects of the reference environment.
2. For an object without a schema, creates a draft: the object structure without values, with the `require` rule and an
   empty description for each parameter. Exceptions:
   - ParameterSet: `name` and `version` get `keep`
   - Shared Credentials File: only Credential IDs and `data` field names; values are not read
   - Environment Inventory: rules and descriptions of the default schema

On a rerun, only missing parameters are added to an existing schema. Rules, descriptions and comments set earlier are
not changed.

### generate-inventory-template: Inventory Template

#### Purpose

Exports the reference environment Inventory to one file, the Inventory Template, using the export schemas.
`generate-env` creates and updates target environments from this template. The owner of the reference environment runs
the command.

#### Inventory Template (object)

The reference environment Inventory after the export schemas are applied: the Environment Inventory and all objects it
references, in one file.

| Attribute                                                            | Type                         | Required | Description                                             |
| -------------------------------------------------------------------- | ---------------------------- | -------- | ------------------------------------------------------- |
| `apiVersion`                                                         | string                       | Yes      | `v1`                                                    |
| `kind`                                                               | string                       | Yes      | `InventoryTemplate`                                     |
| `metadata.name`                                                      | string                       | Yes      | Template name                                           |
| `metadata.source`                                                    | string                       | Yes      | `<cluster>/<env>@<commit>` of the reference environment |
| `metadata.generatedAt`                                               | string (date-time)           | Yes      | Export time                                             |
| `spec.envDefinition.content`                                         | object                       | Yes      | Environment Inventory                                   |
| `spec.paramSets`, `spec.credentials`, `spec.sharedTemplateVariables` | list of entries              | No       | Inventory objects. The block defines the object type    |
| Entry: `name`                                                        | string                       | Yes      | Object name                                             |
| Entry: `place`                                                       | `env` \| `cluster` \| `site` | Yes      | Object level in the reference environment               |
| Entry: `content`                                                     | object                       | Yes      | Object content                                          |

The template contains values but not rules. Credentials are transferred as structure only: Credential ID, `type` and
`data` field names with the value `envgeneNullValue`.

Example:

```yaml
apiVersion: v1
kind: InventoryTemplate
metadata:
  name: ref-env
  source: ref-cluster/ref-env@a1b2c3d
  generatedAt: "2026-11-27T09:00:00Z"
spec:
  envDefinition:
    content:
      inventory:
        # Version of the No-CMDB deployment architecture: v1 or v2
        noCmdbVersion: envgeneNullValue
      envTemplate:
        # Name of the template in the Environment Template artifact
        name: envgeneNullValue
        # Template artifact in application:version notation
        artifact: envgeneNullValue
        # Environment specific deployment parameter sets by namespace
        envSpecificParamsets:
          bss:
            - bss-db
            - bss-tuning
        # Credentials files that override generated credentials
        sharedMasterCredentialFiles:
          - bss-creds
        # Files with parameters merged with additionalTemplateVariables
        sharedTemplateVariables:
          - site-vars
  paramSets:
    - name: bss-db
      place: cluster
      content:
        version: 1
        name: bss-db
        parameters:
          # Database host of the cluster
          DB_HOST: envgeneNullValue
          # Database connection pool size
          DB_POOL: 50
    - name: bss-tuning
      place: env
      content:
        version: 1
        name: bss-tuning
        parameters:
          # Number of replicas, common to the model
          replicas: 2
          timeout: 30
          # Public API URL of the environment
          apiUrl: envgeneNullValue
  credentials:
    - name: bss-creds
      place: env
      content:
        db-admin:
          type: usernamePassword
          data:
            # Database administrator login
            username: envgeneNullValue
            # Database administrator password
            password: envgeneNullValue
  sharedTemplateVariables:
    - name: site-vars
      place: site
      content:
        SITE_DOMAIN: envgeneNullValue
```

#### How it works

1. Finds the Inventory objects of the reference environment the same way as `init-schemas`.
2. Applies the schema of each object and writes descriptions as comments.
3. Writes the template. The reference environment repository is not changed.

How a parameter value goes into the template depends on its type:

| Value type                                                                                                       | Export                                                                                          |
| ---------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| Map                                                                                                              | Each child parameter separately, with its own rule                                              |
| List of maps where each element has a unique `appName` or `name` (for example, `applications` in a ParameterSet) | By element: an element is identified by `appName` or `name`, its parameters use their own rules |
| Other list                                                                                                       | As a whole, as one value                                                                        |
| Empty map, empty list, `null`                                                                                    | A regular value. YAML `null` is not `envgeneNullValue`                                          |

- `require` on a list replaces the whole list with one `envgeneNullValue` and can break the object format. Set
  `require` on scalar parameters.
- A `keep` value that equals `envgeneNullValue` in the reference environment is transferred as a regular value.
- For `data` field values in a Shared Credentials File only `require` and `exclude` are allowed. `keep` is an error.

### init-values: Inventory values

#### Purpose

Creates a draft of target environment values with a description of each parameter. The engineer sets the values in one
place instead of searching for parameters in the environment files after `generate-env`. The target environment
engineer runs the command.

#### Inventory values (object)

Values of one target environment for the Inventory objects that have an export schema, except Shared Credentials
Files.

The Inventory values directory has the same structure as the export schema directory: one file per object, the
subdirectory defines the object type, the file name defines the object name. There is no `credentials/` subdirectory.

| Attribute             | Type   | Required | Description                                          |
| --------------------- | ------ | -------- | ---------------------------------------------------- |
| `apiVersion`          | string | Yes      | `v1`                                                 |
| `kind`                | string | Yes      | `InventoryValues`                                    |
| `metadata.objectType` | string | Yes      | Object type, as in the export schema                 |
| `metadata.name`       | string | Yes      | Object name. Matches the file name                   |
| `spec`                | object | Yes      | Object structure from the export schema, with values |

Content of `spec`:

| Element     | Rule                                                                                                                                        |
| ----------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| Parameters  | All parameters of the export schema, whatever their rule                                                                                    |
| Value       | Any YAML value. On creation, `envgeneNullValue`. `envgeneNullValue` means "not set"; any other value, including an empty string, is a value |
| Description | A comment above the parameter, from the description in the export schema                                                                    |
| List        | As in the export schema                                                                                                                     |

Inventory values contain all parameters of the schema, not only `require` ones, and do not contain rules: if a rule
changes in the schema, new Inventory values are not needed. `generate-env` applies the rule.

Example. The Inventory values directory for the objects from the template example. `site-vars` has no schema, so it
has no Inventory values file:

```text
<Inventory values directory>/
  env_definition.yml
  parameters/bss-db.yml
  parameters/bss-tuning.yml
```

`parameters/bss-tuning.yml` after the engineer has set the values:

```yaml
apiVersion: v1
kind: InventoryValues
metadata:
  objectType: ParameterSet
  name: bss-tuning
spec:
  version: envgeneNullValue
  name: envgeneNullValue
  parameters:
    # Number of replicas, common to the model
    replicas: 5
    timeout: envgeneNullValue
    # Public API URL of the environment
    apiUrl: https://bss.prod.onsite.local/api
```

#### How it works

1. Reads the export schemas, except the schemas of Shared Credentials Files.
2. For an object without an Inventory values file, creates a file with all parameters of the schema, the value
   `envgeneNullValue` and descriptions.

On a rerun, only missing parameters are added to an existing Inventory values file. Values and comments set earlier
are not changed. This way a parameter that appeared in the schema after the Inventory values were created gets into
them.

### generate-env: target environment

#### Purpose

Creates the Inventory of a new environment or updates an existing environment from the template, with values from
Inventory values. Keeps the values set in the environment. The engineer runs the command. An environment can be updated
only with a template exported from its own reference environment.

#### How it works

1. Checks that the template and Inventory values match the format and that each referenced object exists in the
   template or in the repository.
2. Selects an action for each object and applies it.
3. Prints a report: created and changed files, parameters with the value `envgeneNullValue`, and values from Inventory
   values that were not applied.

A rerun with the same template, schemas and Inventory values changes nothing. The schemas must be the same as when the
template was exported: a schema change between `generate-inventory-template` and `generate-env` is not detected. For
example, if a parameter changed from `require` to `keep`, the environment value is overwritten with `envgeneNullValue`.

#### Object placement

`generate-env` creates an object at the level given in the template (`place`). A new Shared Template Variable File is
created in the `configuration/` directory of this level.

- If the object exists in the target environment only at another level, this is an error: the build would read the
  wrong file.
- If an object has several files, the one the build reads is updated. The others are not changed.

#### Action per object

An environment is new if it has no `env_definition.yml`.

| Environment | Object file in the target environment         | Action                                                                      |
| ----------- | --------------------------------------------- | --------------------------------------------------------------------------- |
| New         | None                                          | `create`                                                                    |
| New         | Exists (shared object at `cluster` or `site`) | Not changed                                                                 |
| Existing    | None                                          | `create`                                                                    |
| Existing    | Exists                                        | `merge` if there are changes or missing descriptions. Otherwise not changed |
| Existing    | Exists, no entry in the template              | Not changed                                                                 |
| Any         | Only at another level                         | Error                                                                       |

- `create` creates a file from the template entry, with descriptions above all parameters. `keep` parameters get the
  reference environment value, `require` parameters get the value from Inventory values or `envgeneNullValue`, and
  `exclude` parameters are absent.
- `merge` writes added and changed parameters and keeps the others. Maps are merged by key, lists with `appName` or
  `name` by element, other lists are replaced as a whole. Descriptions are added above parameters without a comment.
  Existing comments are not changed.
- `create` and `merge` apply values from Inventory values.
- The CLI never overwrites a whole file: this would erase `require` values set in the environment.
- An encrypted credentials file is not extended: `merge` into it is an error.

**Shared objects.** An object at the `cluster` or `site` level can be used by several environments.

- In a new environment an existing shared object is not changed, and values from Inventory values are not applied to
  it.
- If the shared object does not exist, it is created with values from Inventory values. Environments that use it later
  get these values.
- In an existing environment a shared object is updated by the same rules as an environment object. All environments
  that use it get the change.

#### Parameter update

`V` is the value in the template, `Vt` is a different value in the target environment, `N` is `envgeneNullValue`,
"none" means the parameter does not exist. The table shows the result without Inventory values.

| Rule      | Template | Environment before | After     | Comment                                    |
| --------- | -------- | ------------------ | --------- | ------------------------------------------ |
| `keep`    | `V`      | none               | `V`       | Added                                      |
| `keep`    | `V`      | `V`                | `V`       | No change                                  |
| `keep`    | `V`      | `Vt` or `N`        | `V`       | Overwritten                                |
| `require` | `N`      | none               | `N`       | Added, build blocked                       |
| `require` | `N`      | `Vt` or `N`        | No change | Environment value is kept                  |
| `exclude` | none     | Any                | No change |                                            |
| None      | none     | `Vt`               | `Vt`      | Exists only in the environment and is kept |

A map is updated by child parameters, so a namespace of the target environment in `envSpecificParamsets` is kept.

#### Values from Inventory values

`generate-env` resolves the parameter value by the table above, then applies Inventory values. The rule comes from the
export schema. `C` is a value in Inventory values other than `N`.

| Rule      | Value before Inventory values are applied | Inventory values | After     | Comment                    |
| --------- | ----------------------------------------- | ---------------- | --------- | -------------------------- |
| `require` | `N`                                       | `C`              | `C`       | Set from Inventory values  |
| `require` | `Vt`                                      | `C`              | `Vt`      | The environment value wins |
| `keep`    | Any                                       | `C`              | No change | Not applied                |
| `exclude` | Any                                       | `C`              | No change | Not applied                |
| Any       | Any                                       | `N`              | No change |                            |

A value from Inventory values is not applied if:

- the path from Inventory values is not in the export schema (the parameter was removed from the schema or its name
  has a typo)
- the object has no export schema or no entry in the template

Inventory values contain all parameters of the schema, so if a parameter changes its rule from `keep` to `require`
after they are filled in, its value is applied by this table. A `credentials/` subdirectory in the Inventory values
directory is an error.

Without Inventory values `generate-env` leaves `require` parameters without a value, as `envgeneNullValue`.

### env_build: build check

- **As-is:** `envgeneNullValue` in `env_definition.yml` is not checked. Parameters and credentials are checked only by
  `generate_effective_set`.
- **To-be:** `env_build` checks `env_definition.yml` and fails with a list of fields if it finds `envgeneNullValue`.
  The check in `generate_effective_set` does not change.

## Errors

All checks run before the first write. If there are errors, no file is written, and all errors are printed together.

| Command                                       | Condition                                                                                                                                     |
| --------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| `init-schemas`, `generate-inventory-template` | The reference environment does not exist                                                                                                      |
| `init-schemas`, `generate-inventory-template` | A referenced object is missing in the repository                                                                                              |
| `init-schemas`, `generate-inventory-template` | A reference environment file is invalid YAML                                                                                                  |
| `init-schemas`, `generate-inventory-template` | A schema does not match the format                                                                                                            |
| `generate-inventory-template`                 | The `keep` rule is set for a `data` value in credentials                                                                                      |
| `generate-inventory-template`                 | One `appName` occurs several times in `applications` of a ParameterSet                                                                        |
| `generate-inventory-template`, `generate-env` | A ParameterSet after the rules are applied does not match the EnvGene format (`paramset.schema.json`), or `name` does not match the file name |
| `init-values`, `generate-env`                 | An Inventory values file is invalid YAML, does not match the format, or `metadata.name` does not match the file name                          |
| `generate-env`                                | The template does not match the format                                                                                                        |
| `generate-env`                                | A referenced object is missing both in the template and in the repository                                                                     |
| `generate-env`                                | An object exists in the target environment only at another level                                                                              |
| `generate-env`                                | `merge` into an encrypted credentials file                                                                                                    |
| `generate-env`                                | The Inventory values directory contains a `credentials/` subdirectory                                                                         |
| `env_build`                                   | `env_definition.yml` contains `envgeneNullValue`                                                                                              |

## Changes to Existing Components

| Component              | Change                                                                                                                                                 |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `env_build`            | Check for `envgeneNullValue` in `env_definition.yml`. Environments with `envgeneNullValue` in `env_definition.yml` that build today will start to fail |
| Inventory Template CLI | New: `init-schemas`, `generate-inventory-template`, `init-values`, `generate-env`                                                                      |

Existing behavior that affects the solution:

- The Shared Template Variable File directory differs between EnvGene components: the build searches in
  `configuration/` and `configurations/`, `env_inventory_generation` writes to `shared_template_variables/`, and the
  documentation names `shared-template-variables/`. The CLI works the same way as the build.
- EnvGene removes comments from credentials files when it rewrites them (`writeYamlToFile`). Descriptions in these
  files are lost.

## Examples

The reference environment is `ref-cluster/ref-env`. The target environment is `onsite-cluster/bss-prod` in another
repository. The schema, template and Inventory values are the examples from the [Components](#components) section. In
`bss-db` only `DB_POOL` has the `keep` rule; `site-vars` has no schema.

### generate-env: new environment

The target repository has no `bss-prod` environment, but it has a shared `bss-db` (`cluster`) with
`DB_HOST: db.onsite.local` and `DB_POOL: 40`. In Inventory values the engineer set `noCmdbVersion`, `envTemplate.name`,
`artifact` and `DB_HOST: db.new.local`, and in `bss-tuning` the values from the Inventory values example.

| Object               | Action      | Result                                                                                                                                             |
| -------------------- | ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| `env_definition.yml` | `create`    | `noCmdbVersion`, `name`, `artifact` from Inventory values                                                                                          |
| `bss-tuning` (`env`) | `create`    | `replicas: 2` (`keep`, the value `5` from Inventory values is not applied), `timeout: 30`, `apiUrl` from Inventory values, with descriptions       |
| `bss-creds` (`env`)  | `create`    | Structure of `db-admin`, values `envgeneNullValue`, plain text                                                                                     |
| `site-vars` (`site`) | `create`    | `SITE_DOMAIN` is `envgeneNullValue`: no schema, no Inventory values                                                                                |
| `bss-db` (`cluster`) | Not changed | `DB_HOST: db.onsite.local`, `DB_POOL: 40`. The shared object already exists: it is not changed, and the value from Inventory values is not applied |

`env_definition.yml` does not contain `envgeneNullValue`, so `env_build` does not block the build. The engineer sets the
values of `bss-creds` and `SITE_DOMAIN` in the environment.

### generate-env: existing environment

In the reference environment: `replicas: 3`, new `cpuLimit: 2` (`keep`) and `apiToken` (`require`), `timeout` is
removed, `DB_POOL: 60`, and `bss-cache` is added to `envSpecificParamsets.bss`. In the target environment the engineer
added `bss-tuning.localFlag: true`. Inventory values are not passed.

| Parameter                  | Before                 | After                                        | Reason                                     |
| -------------------------- | ---------------------- | -------------------------------------------- | ------------------------------------------ |
| `name`, `artifact`         | Set by the engineer    | No change                                    | `require`                                  |
| `envSpecificParamsets.bss` | `bss-db`, `bss-tuning` | `bss-db`, `bss-tuning`, `bss-cache`          | `keep`, the list is replaced as a whole    |
| `bss-tuning.replicas`      | 2                      | 3                                            | `keep`                                     |
| `bss-tuning.cpuLimit`      | None                   | 2                                            | `keep`, new parameter                      |
| `bss-tuning.apiToken`      | None                   | `envgeneNullValue`                           | `require`, new. Build blocked              |
| `bss-tuning.timeout`       | 30                     | 30                                           | Removed in the reference, not removed here |
| `bss-tuning.apiUrl`        | Set by the engineer    | No change                                    | `require`                                  |
| `bss-tuning.localFlag`     | true                   | true                                         | Exists only in the target environment      |
| `bss-db.DB_POOL` (shared)  | 40                     | 60, for all environments of `onsite-cluster` | `keep`, shared object                      |
| `bss-cache`                | None                   | Created (`create`)                           | New object                                 |
| `bss-creds`, `site-vars`   | Values set             | No change                                    | `require`                                  |

To set `apiToken` through Inventory values, run `init-values` again with the `bss-prod` Inventory values directory: the
parameter is added to Inventory values, and the other Inventory values do not change. The engineer sets the value and
runs `generate-env` with Inventory values.

A second `generate-env` with the same template and Inventory values changes nothing.

## Non-Functional Requirements

| ID    | Requirement                 | Acceptance criterion                                                                                                                                                         |
| ----- | --------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| NFR-1 | Validation before write     | If a check fails, no file is created or changed. All errors are printed                                                                                                      |
| NFR-2 | Write failure               | Written files are not rolled back and are listed in the log. A second `generate-env` brings the environment in line with the template                                        |
| NFR-3 | Security                    | The template, Inventory values and the log do not contain credential values. `generate-inventory-template` works without a decryption key                                    |
| NFR-4 | Rerun of `generate-env`     | With the same template, schemas and Inventory values, files do not change                                                                                                    |
| NFR-5 | Environment values are kept | After `generate-env` these do not change: `require` parameters with a value other than `envgeneNullValue`, `exclude` parameters, and parameters that are not in the template |
| NFR-6 | Comments are kept           | `generate-env` does not change existing comments                                                                                                                             |
| NFR-7 | Observability               | The command report shows parameters with the value `envgeneNullValue` and values from Inventory values that were not applied                                                 |
| NFR-8 | Rerun of `init-schemas`     | Only new objects and parameters are added. Rules, descriptions and comments do not change                                                                                    |
| NFR-9 | Rerun of `init-values`      | Only new objects and parameters are added to Inventory values. Values and comments in Inventory values do not change                                                         |

## Open Questions

| #   | Question                                                                                                                                                                                                                                                                                           | Impact on implementation                                  |
| --- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------- |
| 1   | Where and how is the CLI run: by hand on the user's workstation or automatically. Expected run frequency: daily                                                                                                                                                                                    | How run parameters are passed, who commits the result     |
| 2   | Where are the export schemas, the Inventory Template and Inventory values stored, and how do they get to the target environment repository. Today the CLI writes them to the workspace that the user specifies                                                                                     | Where `generate-env` takes its input files from           |
| 3   | A schema is selected by object type and name. Can a reference environment have two objects of the same type with the same name at different levels (for example, a ParameterSet with the same name in the environment and in the cluster), and does each of them then need its own schema          | Schema file name, schema selection                        |
| 4   | Which export rule to set for `envTemplate.templateArtifact` in `env_definition`. The parameter is in the EnvGene JSON Schema, but not in the EnvGene documentation or in the agreed rule table                                                                                                     | Default `env_definition` export schema                    |
| 5   | `envSpecificParamsets` of the target environment has a namespace that the reference environment does not have. Remove it on `generate-env` or keep it. Today it is kept                                                                                                                            | Content of `env_definition.yml` of the target environment |
| 6   | The reference and target environments have a credential with the same name but a different `type` (for example, `usernamePassword` and `secret`). What does `generate-env` do: replace the type and the `data` fields, keep the credential as is, or fail with an error                            | `data` fields of the target environment credential        |
| 7   | A shared object (for example, a cluster ParameterSet) is used by several target environments created from different reference environments. What to do if the template requires a `require` parameter in it that the existing object does not have. Today an existing shared object is not changed | The target environment build can fail                     |
| 8   | Is protection needed against running commands for the same environment at the same time (for example, two users run `generate-env`), and which one: a lock, or a check that the environment has not changed since the run started                                                                  | The result of one run overwrites the result of the other  |
| 9   | Today `init-schemas` creates schemas for all objects of the reference environment. Should it create a schema for a single object if schemas have different owners (for example, the DCL owner maintains only their own schema). Who creates and updates schemas and writes parameter descriptions  | `init-schemas` parameters, rerun of `init-schemas`        |
| 10  | Inventory values contain a parameter that is not in the schema (for example, a typo in the name). Skip it with a warning (today) or fail with an error                                                                                                                                             | Checks in `init-values` and `generate-env`                |
