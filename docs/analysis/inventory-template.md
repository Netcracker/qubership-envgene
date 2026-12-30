# Inventory Template: Create and Update an Environment from a Template

- [Overview](#overview)
- [Solution Architecture](#solution-architecture)
- [Objects](#objects)
- [Components](#components)
  - [init-schemas: export schemas](#init-schemas-export-schemas)
  - [generate-inventory-template: Inventory Template](#generate-inventory-template-inventory-template)
  - [init-values: Inventory values](#init-values-inventory-values)
  - [generate-env: target environment](#generate-env-target-environment)
  - [env_build: build check](#env_build-build-check)
  - [Instance pipeline: apply the Inventory Template](#instance-pipeline-apply-the-inventory-template)
- [Errors](#errors)
- [Changes to Existing Components](#changes-to-existing-components)
- [Examples](#examples)
- [Non-Functional Requirements](#non-functional-requirements)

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
| Inventory Template CLI                | New: commands `init-schemas`, `generate-inventory-template`, `init-values`, `generate-env` |
| Inventory export schema               | New                                                                                        |
| Inventory Template                    | New                                                                                        |
| Inventory values                      | New                                                                                        |
| `env_build`                           | Change: check for `envgeneNullValue` in `env_definition.yml`                               |
| Instance pipeline                     | Change: parameter `INVENTORY_TEMPLATE_NAME`, step `inventory_template_apply`                |
| `env_definition.yml`                  | Change: key `generatedVersions.generateInventoryLatestVersion`                             |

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
9. Inventory values are one file per target environment, named by the environment name without the cluster:
   environment names are unique within one Inventory Template.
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
- Export schemas are the only source of transfer rules. `generate-inventory-template` applies them, and the template
  carries the result: `envgeneNullValue` for `require`, the value for `keep`, nothing for `exclude`. `init-values` and
  `generate-env` take the rule from the template, so the export schemas stay in the template repository and are not
  delivered.
- Inventory values are the only input for the values of `require` parameters of the target environment. The engineer
  sets the values; the CLI only applies them. Without Inventory values `generate-env` works the same way, and
  `require` parameters get `envgeneNullValue`.

The files of one Inventory Template are in one folder of the template repository,
`templates/inventory_templates/<name>/`. The CLI creates the folder; the engineer commits it.

```text
<template-repo>/templates/inventory_templates/<name>/
  <name>.yml              Inventory Template                                   goes to the artifact
  values/<env>.yml        Inventory values of one target environment, optional goes to the artifact
  schemas/                export schemas                                       stays in the template repository
```

Artifacts and their owners:

| Artifact                     | Created by                    | Set by hand                                | Read by                                     | Location                                                  |
| ---------------------------- | ----------------------------- | ------------------------------------------ | ------------------------------------------- | --------------------------------------------------------- |
| Export schema directory      | `init-schemas`                | Rules and parameter descriptions           | `generate-inventory-template`               | `<name>/schemas/` in the template repository              |
| Inventory Template           | `generate-inventory-template` | —                                          | `init-values`, `generate-env`               | `<name>/<name>.yml` in the template repository            |
| Inventory values             | `init-values`                 | Parameter values of the target environment | `generate-env`                              | `<name>/values/<env>.yml` in the template repository      |
| Target environment Inventory | `generate-env`                | Values after the environment is created    | `env_build`                                 | Instance repository                                       |

The name of the Inventory Template (`--name`) names the folder and the template file and is written to
`metadata.name`. It is set by the engineer who owns the template: lowercase Latin letters, digits and single hyphens,
for example `bss-business`. It does not contain the name of the reference environment or a version: the reference
environment is in `metadata.source`, the version is the version of the artifact. An environment refers to the
template by this name.

Workflow:

1. `init-schemas` creates the export schemas. Rules and descriptions are set in the schemas by hand where the defaults
   do not fit.
2. `generate-inventory-template` creates the Inventory Template. After the rules are edited, the command is run again
   and rewrites the template.
3. Optional: `init-values` creates a draft of Inventory values for a target environment whose values are known in
   advance. The engineer sets the values in it.
4. The engineer commits the template folder to the template repository.
5. `generate-env` creates or updates the target environment Inventory from the template and Inventory values. The
   engineer checks the result, sets credential values and commits. After that `env_build` builds the environment.

![Inventory Template CLI components](/docs/images/inventory-template-components-v6.png)

## Objects

![Inventory Template objects](/docs/images/inventory-template-objects-v2.png)

| #   | Object                        | Description                                                                                                                                                               | Created by                    |
| --- | ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------- |
| 1   | Export schema                 | Export rules and parameter descriptions of one Inventory object                                                                                                           | `init-schemas`                |
| 2   | Inventory Template            | Inventory of the reference environment after the export schemas are applied                                                                                               | `generate-inventory-template` |
| 3   | Inventory values              | Values of the `require` parameters of one target environment                                                                                                              | `init-values`                 |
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

**Export schema directory.** The schemas of an Inventory Template are stored in `<name>/schemas/` in the template
repository, one file per object.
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
  version: exclude
  parameters:
    _rule: keep        # applies to the parameters inside parameters
    apiUrl: require
```

| ParameterSet parameter                    | Rule      | Source                      |
| ----------------------------------------- | --------- | --------------------------- |
| `version`                                 | `exclude` | Own                         |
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
  version: exclude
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
   - ParameterSet: `name` gets `keep`, `version` gets `exclude`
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
| `metadata.name`                                                      | string                       | Yes      | Name of the Inventory Template, `--name`                |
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
  name: bss-business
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
        name: bss-db
        parameters:
          # Database host of the cluster
          DB_HOST: envgeneNullValue
          # Database connection pool size
          DB_POOL: 50
    - name: bss-tuning
      place: env
      content:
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
3. Writes the template to `<name>/<name>.yml`. The reference environment repository is not changed.

When the template already exists, the command compares the new template with it and reports, as warnings or report
details:

- parameters and objects that are new since the previous template;
- export schema rules of parameters and objects that are no longer in the reference environment. An object renamed in
  the reference environment gets a new schema with `require`, and the rules of the old schema are not carried over;
- a reference environment other than the one in `metadata.source` of the previous template.

How a parameter value goes into the template depends on its type:

| Value type                                                                                                       | Export                                                                                          |
| ---------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| Map                                                                                                              | Each child parameter separately, with its own rule                                              |
| List of maps where each element has a unique `appName` or `name` (for example, `applications` in a ParameterSet) | By element: an element is identified by `appName` or `name`, its parameters use their own rules |
| Other list                                                                                                       | As a whole, as one value                                                                        |
| Empty map, empty list, `null`                                                                                    | A regular value. YAML `null` is not `envgeneNullValue`                                          |

- `require` on a list replaces the whole list with one `envgeneNullValue` and can break the object format. Set
  `require` on scalar parameters.
- A `keep` parameter whose value in the reference environment is `envgeneNullValue` is an error: in the template it
  would look like `require`.
- For `data` field values in a Shared Credentials File only `require` and `exclude` are allowed. `keep` is an error.

### init-values: Inventory values

#### Purpose

Creates a draft of target environment values with a description of each parameter. The engineer sets the values in one
place instead of searching for parameters in the environment files after `generate-env`. The target environment
engineer runs the command.

#### Inventory values (object)

Values of one target environment for the `require` parameters of the template, except Shared Credentials Files. One
file per target environment, `<name>/values/<env>.yml`, named by the environment name. `generate-env` finds the file
by the name of the target environment.

| Attribute           | Type   | Required | Description                                                                         |
| ------------------- | ------ | -------- | ----------------------------------------------------------------------------------- |
| `apiVersion`        | string | Yes      | `v1`                                                                                |
| `kind`              | string | Yes      | `InventoryValues`                                                                   |
| `metadata.template` | string | Yes      | Name of the Inventory Template                                                      |
| `metadata.env`      | string | Yes      | Name of the target environment. Matches the file name                               |
| `spec`              | object | Yes      | `envDefinition`, and the objects by template block and name: `paramSets`, `sharedTemplateVariables` |

Content of `spec`:

| Element     | Rule                                                                                                                                        |
| ----------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| Parameters  | The `require` parameters of the template: those with `envgeneNullValue`                                                                     |
| Value       | Any YAML value. On creation, `envgeneNullValue`. `envgeneNullValue` means "not set"; any other value, including an empty string, is a value |
| Description | A comment above the parameter, from the comment in the template                                                                             |
| List        | A list of items with `appName` or `name`: the items with `require` parameters                                                               |

There is no `credentials` block.

Example, after the engineer has set the values:

```yaml
apiVersion: v1
kind: InventoryValues
metadata:
  template: bss-business
  env: bss-prod
spec:
  envDefinition:
    inventory:
      # Version of the No-CMDB deployment architecture: v1 or v2
      noCmdbVersion: v2
    envTemplate:
      # Name of the template in the Environment Template artifact
      name: bss-template
      # Template artifact in application:version notation
      artifact: bss-template:25.2.0
  paramSets:
    bss-db:
      parameters:
        # Database host of the cluster
        DB_HOST: db.new.local
    bss-tuning:
      parameters:
        # Public API URL of the environment
        apiUrl: https://bss.prod.onsite.local/api
  sharedTemplateVariables:
    site-vars:
      SITE_DOMAIN: envgeneNullValue
```

#### How it works

1. Reads the template, not the export schemas.
2. If there is no Inventory values file for the environment, creates it with the `require` parameters of the template,
   the value `envgeneNullValue` and the descriptions.

On a rerun, only missing parameters and objects are added to an existing Inventory values file. Values and comments
set earlier are not changed. This way a `require` parameter that appeared in a new template gets into them. A value
of a parameter that is not `require` in the template is reported as not applied.

### generate-env: target environment

#### Purpose

Creates the Inventory of a new environment or updates an existing environment from the template, with values from
Inventory values. Keeps the values set in the environment. The engineer runs the command, or the Instance pipeline. An
environment can be updated only with a template exported from its own reference environment.

Input: the template file (`--template`, for example from the artifact), or the template folder in the template
repository (`--template-repo` and `--name`). Inventory values are taken from `values/<env>.yml` next to the template,
if the file exists.

`generate-env` does not read the export schemas. The rule of a parameter is taken from the template:

| In the template            | Rule      |
| -------------------------- | --------- |
| `envgeneNullValue`         | `require` |
| Any other value            | `keep`    |
| The parameter is absent    | `exclude` |

The descriptions are the comments above the parameters in the template.

#### How it works

1. Checks that the template and Inventory values match the format and that each referenced object exists in the
   template or in the repository.
2. Selects an action for each object and applies it.
3. Prints a report: created and changed files, parameters with the value `envgeneNullValue`, and values from Inventory
   values that were not applied.

A rerun with the same template and Inventory values changes nothing.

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
template. `C` is a value in Inventory values other than `N`.

| Rule      | Value before Inventory values are applied | Inventory values | After     | Comment                    |
| --------- | ----------------------------------------- | ---------------- | --------- | -------------------------- |
| `require` | `N`                                       | `C`              | `C`       | Set from Inventory values  |
| `require` | `Vt`                                      | `C`              | `Vt`      | The environment value wins |
| `keep`    | Any                                       | `C`              | No change | Not applied                |
| Any       | Any                                       | `N`              | No change |                            |

A value from Inventory values is not applied if the path or the object from Inventory values is not in the template
(the parameter was removed or excluded, or its name has a typo). A `credentials` block in Inventory values is an error.

Without Inventory values `generate-env` leaves `require` parameters without a value, as `envgeneNullValue`.

### env_build: build check

- **As-is:** `envgeneNullValue` in `env_definition.yml` is not checked. Parameters and credentials are checked only by
  `generate_effective_set`.
- **To-be:** `env_build` checks `env_definition.yml` and fails with a list of fields if it finds `envgeneNullValue`.
  The check in `generate_effective_set` does not change.

### Instance pipeline: apply the Inventory Template

The Inventory Templates are delivered in the Environment Template artifact, in `templates/inventory_templates/<name>/`. There is
no separate artifact and no separate version: the version of the Inventory Template is `ENV_TEMPLATE_VERSION`.

Pipeline parameters of a run that applies an Inventory Template:

| Parameter                 | Value                                                     | Example                    |
| ------------------------- | --------------------------------------------------------- | -------------------------- |
| `INVENTORY_TEMPLATE_NAME` | Name of the Inventory Template in the artifact. New       | `bss-business`             |
| `ENV_TEMPLATE_VERSION`    | Environment Template artifact that holds the template     | `bss-template:25.2.0`      |
| `ENV_NAMES`               | Environments to create or update; one or several          | `target-cluster/new-env`   |

`INVENTORY_TEMPLATE_NAME` turns the step on and selects the template in the artifact. Creation and update are not
distinguished: the step generates the Inventory whether the environment exists or not.

Step `inventory_template_apply`:

| Aspect             | Behavior                                                                                                        |
| ------------------ | --------------------------------------------------------------------------------------------------------------- |
| Runs when          | `INVENTORY_TEMPLATE_NAME` is set                                                                                |
| Order              | Next to `env_inventory_generation`, before `set_template_version`. The triggers of other steps do not change   |
| Input              | The Environment Template artifact `ENV_TEMPLATE_VERSION`, downloaded by the parameter: a new environment has no `env_definition.yml` to take the artifact from. From it, `templates/inventory_templates/<name>/<name>.yml` and `values/<env>.yml`, if present |
| Output             | The Inventory of each environment of `ENV_NAMES`, and in its `env_definition.yml`: `envTemplate.artifact` and `generatedVersions.generateInventoryLatestVersion` |
| Several environments in `ENV_NAMES` | One template for all; the Inventory values of each environment by its name                      |
| Rerun              | No changes                                                                                                      |

Template version in `env_definition.yml`:

| `envTemplate.artifact` before the run | After the run                       | `generatedVersions.generateInventoryLatestVersion` |
| ------------------------------------- | ----------------------------------- | -------------------------------------------------- |
| Absent or `envgeneNullValue`          | `ENV_TEMPLATE_VERSION`              | `ENV_TEMPLATE_VERSION`                             |
| Set                                   | Not changed                         | `ENV_TEMPLATE_VERSION`                             |

`envTemplate.artifact` is the version the Environment is rendered from. A new Inventory Template version does not
change it: otherwise `envTemplate.artifact` would show the version of the Inventory while the Environment is rendered
from the previous one. `set_template_version` does not overwrite a set `envTemplate.artifact` in a run with
`INVENTORY_TEMPLATE_NAME`. `generatedVersions.generateInventoryLatestVersion` follows
`generatedVersions.generateEnvironmentLatestVersion` of `ENV_TEMPLATE_VERSION_UPDATE_MODE: TEMPORARY`.

Example. A new environment, run with `bss-template:25.2.0`:

```yaml
envTemplate:
  name: bss-template
  artifact: bss-template:25.2.0
generatedVersions:
  generateInventoryLatestVersion: bss-template:25.2.0
```

The same environment, run with `bss-template:25.3.0`:

```yaml
envTemplate:
  name: bss-template
  artifact: bss-template:25.2.0
generatedVersions:
  generateInventoryLatestVersion: bss-template:25.3.0
```

Errors of the step:

- `INVENTORY_TEMPLATE_NAME` without `ENV_TEMPLATE_VERSION` or without `ENV_NAMES`.
- The artifact has no `templates/inventory_templates/<name>/<name>.yml`.

If the template has a `require` parameter without a value, `env_build` stops the run, and `git_commit` does not run:
the generated Inventory is not committed.

## Errors

All checks run before the first write. If there are errors, no file is written, and all errors are printed together.

| Command                                       | Condition                                                                                                                                     |
| --------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| Commands with `--name`                        | `--name` is not lowercase Latin letters, digits and single hyphens                                                                            |
| `generate-inventory-template`, `init-values`  | The export schema directory or the template does not exist in the template folder                                                             |
| `init-schemas`, `generate-inventory-template` | The reference environment does not exist                                                                                                      |
| `init-schemas`, `generate-inventory-template` | A referenced object is missing in the repository                                                                                              |
| `init-schemas`, `generate-inventory-template` | A reference environment file is invalid YAML                                                                                                  |
| `init-schemas`, `generate-inventory-template` | A schema does not match the format                                                                                                            |
| `generate-inventory-template`                 | The `keep` rule is set for a `data` value in credentials                                                                                      |
| `generate-inventory-template`                 | A `keep` parameter has the value `envgeneNullValue` in the reference environment                                                              |
| `generate-inventory-template`                 | One `appName` occurs several times in `applications` of a ParameterSet                                                                        |
| `generate-inventory-template`, `generate-env` | A ParameterSet after the rules are applied does not match the EnvGene format (`paramset.schema.json`), or `name` does not match the file name |
| `init-values`, `generate-env`                 | An Inventory values file is invalid YAML, does not match the format, `metadata.env` does not match the file name, or `metadata.template` does not match the template name |
| `generate-env`                                | The template does not match the format                                                                                                        |
| `generate-env`                                | A referenced object is missing both in the template and in the repository                                                                     |
| `generate-env`                                | An object exists in the target environment only at another level                                                                              |
| `generate-env`                                | `merge` into an encrypted credentials file                                                                                                    |
| `generate-env`                                | Inventory values contain a `credentials` block                                                                                                |
| `generate-env`                                | Both `--template` and `--template-repo` with `--name` are given, or neither                                                                   |
| `env_build`                                   | `env_definition.yml` contains `envgeneNullValue`                                                                                              |

## Changes to Existing Components

| Component              | Change                                                                                                                                                 |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `env_build`            | Check for `envgeneNullValue` in `env_definition.yml`. Environments with `envgeneNullValue` in `env_definition.yml` that build today will start to fail |
| Inventory Template CLI | New: `init-schemas`, `generate-inventory-template`, `init-values`, `generate-env`                                                                      |
| Instance pipeline      | Parameter `INVENTORY_TEMPLATE_NAME`; step `inventory_template_apply` with the CLI in the EnvGene image; `set_template_version` keeps a set `envTemplate.artifact` in a run with `INVENTORY_TEMPLATE_NAME` |
| `env_definition.yml`   | Key `generatedVersions.generateInventoryLatestVersion` in `schemas/env-definition.schema.json`                                                            |
| Template pipeline      | The Environment Template artifact includes `templates/inventory_templates/`: the templates and Inventory values, without export schemas                    |

Existing behavior that affects the solution:

- The Shared Template Variable File directory differs between EnvGene components: the build searches in
  `configuration/` and `configurations/`, `env_inventory_generation` writes to `shared_template_variables/`, and the
  documentation names `shared-template-variables/`. The CLI works the same way as the build.
- EnvGene removes comments from credentials files when it rewrites them (`writeYamlToFile`). Descriptions in these
  files are lost.

## Examples

The reference environment is `ref-cluster/ref-env`. The target environment is `onsite-cluster/bss-prod` in another
repository. The schema, template and Inventory values are the examples from the [Components](#components) section. In
`bss-db` only `DB_POOL` has the `keep` rule; `site-vars` has no schema, so `SITE_DOMAIN` is `require`.

### generate-env: new environment

The target repository has no `bss-prod` environment, but it has a shared `bss-db` (`cluster`) with
`DB_HOST: db.onsite.local` and `DB_POOL: 40`. In Inventory values the engineer set `noCmdbVersion`, `envTemplate.name`,
`artifact` and `DB_HOST: db.new.local`, and in `bss-tuning` the values from the Inventory values example.

| Object               | Action      | Result                                                                                                                                             |
| -------------------- | ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| `env_definition.yml` | `create`    | `noCmdbVersion`, `name`, `artifact` from Inventory values                                                                                          |
| `bss-tuning` (`env`) | `create`    | `replicas: 2` and `timeout: 30` (`keep`), `apiUrl` from Inventory values, with descriptions                                                       |
| `bss-creds` (`env`)  | `create`    | Structure of `db-admin`, values `envgeneNullValue`, plain text                                                                                     |
| `site-vars` (`site`) | `create`    | `SITE_DOMAIN` is `envgeneNullValue`: not set in Inventory values                                                                                   |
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

To set `apiToken` through Inventory values, run `init-values` again for `bss-prod`: the parameter is added to
`values/bss-prod.yml`, and the other Inventory values do not change. The engineer sets the value and
runs `generate-env` with Inventory values.

A second `generate-env` with the same template and Inventory values changes nothing.

## Non-Functional Requirements

| ID    | Requirement                 | Acceptance criterion                                                                                                                                                         |
| ----- | --------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| NFR-1 | Validation before write     | If a check fails, no file is created or changed. All errors are printed                                                                                                      |
| NFR-2 | Write failure               | Written files are not rolled back and are listed in the log. A second `generate-env` brings the environment in line with the template                                        |
| NFR-3 | Security                    | The template, Inventory values and the log do not contain credential values. `generate-inventory-template` works without a decryption key                                    |
| NFR-4 | Rerun of `generate-env`     | With the same template and Inventory values, files do not change                                                                                                             |
| NFR-5 | Environment values are kept | After `generate-env` these do not change: `require` parameters with a value other than `envgeneNullValue`, `exclude` parameters, and parameters that are not in the template |
| NFR-6 | Comments are kept           | `generate-env` does not change existing comments                                                                                                                             |
| NFR-7 | Observability               | The command report shows parameters with the value `envgeneNullValue` and values from Inventory values that were not applied                                                 |
| NFR-8 | Rerun of `init-schemas`     | Only new objects and parameters are added. Rules, descriptions and comments do not change                                                                                    |
| NFR-9 | Rerun of `init-values`      | Only new objects and parameters are added to Inventory values. Values and comments in Inventory values do not change                                                         |
| NFR-10 | Regeneration               | `generate-inventory-template` over an existing template reports new parameters and objects, schema rules that are no longer used, and another reference environment         |
