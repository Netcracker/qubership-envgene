# Inventory template: generate and update an environment from a template (v3)

- [Overview](#overview)
  - [Problem](#problem)
  - [Goal](#goal)
  - [Scope](#scope)
  - [Constraints](#constraints)
- [Solution architecture](#solution-architecture)
- [Objects](#objects)
  - [Object diagram](#object-diagram)
  - [Inventory export schema (new object)](#inventory-export-schema-new-object)
  - [Inventory template (new object)](#inventory-template-new-object)
- [Processing rules](#processing-rules)
  - [Export rule of a parameter](#export-rule-of-a-parameter)
  - [Find Inventory objects and select the schema](#find-inventory-objects-and-select-the-schema)
  - [Decide on an object (generate-env)](#decide-on-an-object-generate-env)
  - [Update parameters (existing environment)](#update-parameters-existing-environment)
  - [Shared Credentials File](#shared-credentials-file)
  - [Shared Inventory objects](#shared-inventory-objects)
  - [Edge cases](#edge-cases)
- [Processes](#processes)
  - [init-schemas](#init-schemas)
  - [generate-inventory-template](#generate-inventory-template)
  - [generate-env](#generate-env)
  - [Build check (change to env_build)](#build-check-change-to-env_build)
  - [Sequence diagrams](#sequence-diagrams)
  - [Errors and warnings](#errors-and-warnings)
- [Changes to existing components](#changes-to-existing-components)
- [Examples](#examples)
  - [generate-env: new environment](#generate-env-new-environment)
  - [generate-env: existing environment](#generate-env-existing-environment)
- [Non-functional requirements](#non-functional-requirements)
- [Open questions](#open-questions)

## Overview

### Problem

To create an environment modeled on an existing one, users copy its Environment Inventory by hand. EnvGene cannot:

- export the Environment Inventory together with the objects it references
- separate the parameters that all environments of a model share from the parameters of one environment
- keep a created environment in line with its source environment

### Goal

- Export an **Inventory template** from a source environment: Environment Inventory, Environment Specific ParameterSets,
  Shared Credentials Files, Shared Template Variable Files, and Resource Profile Overrides in one file.
- Create the Environment Inventory of a **new environment** from the template in an Instance repository.
- Update an **existing environment** from a new template and keep the parameters set in it.
- Block the build of an environment until its mandatory parameters are set.

**Export schemas** define what goes to the template. There is one export schema per Inventory object.

### Scope

| Item                                  | Type of change                                                              |
|---------------------------------------|-----------------------------------------------------------------------------|
| Inventory Template CLI (working name) | New: commands `init-schemas`, `generate-inventory-template`, `generate-env` |
| Inventory export schema               | New                                                                         |
| Inventory template                    | New                                                                         |
| `env_build`                           | Change: check for `envgeneNullValue` in `env_definition.yml`                |

### Constraints

1. One CLI run handles one environment.
2. The previous template is not stored: `generate-env` compares the new template with the current state of the target
   environment. As a result:
   - a parameter removed in the source environment is not removed in the target environment
   - a `keep` parameter changed by hand in the target environment is overwritten on the next `generate-env`
3. The commands do not delete files. A separate repository check deletes a file that is no longer referenced.
4. The lists of references to Inventory objects in the target environment match the source environment. Objects that
   exist only in the target environment are not supported.
5. Changes to shared Inventory objects (levels `cluster` and `site`) must be backward compatible for every environment
   that uses them.
6. The template does not use Jinja. Comments from the files of the source environment are not copied.

## Solution architecture

| Component                          | Status  | Input                                                                         | Output                                                        |
|------------------------------------|---------|-------------------------------------------------------------------------------|---------------------------------------------------------------|
| CLI: `init-schemas`                | New     | Inventory of the source environment, the export schema folder if it exists    | Export schema folder with drafts and `README.md`              |
| CLI: `generate-inventory-template` | New     | Inventory of the source environment, export schema folder                     | Inventory template                                            |
| CLI: `generate-env`                | New     | Inventory template, export schema folder, Inventory of the target environment | Created and updated Inventory files of the target environment |
| `env_build`                        | Changed | `env_definition.yml` of the target environment                                | Build success or error                                        |

- Inventory Template CLI is a new component in the EnvGene repository. The CLI writes the files of the target
  environment itself and does not commit.
- The CLI follows the EnvGene rules for finding Inventory objects and for the write paths. The CLI does not use
  `env_inventory_generation` or `ENV_INVENTORY_CONTENT`.
- Export schemas are the only source of transfer rules. `init-schemas` creates schema drafts. Rules and descriptions are
  added to the schemas by hand. `generate-inventory-template` and `generate-env` must use the same export schema folder.

```mermaid
%%{init: {"flowchart": {"curve": "step", "nodeSpacing": 30, "rankSpacing": 40}}}%%
flowchart LR
    SourceInventory@{ shape: docs, label: "Inventory of the<br/>source environment" }
    GenerateInventoryTemplate["CLI: generate-inventory-template"]
    InventoryTemplate@{ shape: doc, label: "Inventory template" }
    GenerateEnv["CLI: generate-env"]
    TargetInventory@{ shape: docs, label: "Inventory of the<br/>target environment" }
    EnvBuild["EnvGene: env_build"]
    InitSchemas["CLI: init-schemas"]
    ExportSchemas@{ shape: docs, label: "Export schema<br/>folder" }
    ManualSchemaEdit@{ shape: manual, label: "Manual schema update:<br/>rules and descriptions" }
    SourceInventory --> GenerateInventoryTemplate --> InventoryTemplate --> GenerateEnv -- "create / merge" --> TargetInventory --> EnvBuild
    SourceInventory --> InitSchemas --> ExportSchemas
    ManualSchemaEdit -.-> ExportSchemas
    ExportSchemas --> GenerateInventoryTemplate
    ExportSchemas --> GenerateEnv
    TargetInventory -. "current state" .-> GenerateEnv
```

## Objects

### Object diagram

Existing EnvGene objects are shown without attributes.

```mermaid
%%{init: {"class": {"curve": "step"}, "flowchart": {"curve": "step"}}}%%
classDiagram
    direction LR
    class ExportSchema {
        objectType
        name
        x-export-rule: keep | require | exclude
    }
    class InventoryTemplate {
        metadata.source
        envDefinition
        entries: name, place, content
    }
    class InventoryObject {
        <<existing>>
    }
    class InventoryChange {
        action: create | merge
        content
    }
    ExportSchema "0..1" --> "1" InventoryObject : export rules
    InventoryTemplate "1" --> "1..*" InventoryObject : contains exported
    InventoryTemplate ..> InventoryChange : generate-env produces
    InventoryChange "0..*" --> "1" InventoryObject : creates, updates
```

`InventoryObject` is the Environment Inventory or an object it references: Environment Specific ParameterSet, Shared
Credentials File, Resource Profile Override, or Shared Template Variable File. `InventoryChange` is the decision of
`generate-env` on one object of the target environment.

### Inventory export schema (new object)

Sets the export rule and the description of each parameter of an Inventory object. There is one schema per object.

**Export rules:**

| Rule      | Purpose                            | In the template                 | In a new environment    | In an existing environment                           |
|-----------|------------------------------------|---------------------------------|-------------------------|------------------------------------------------------|
| `keep`    | The value is common to the model   | Value of the source environment | Value from the template | Overwritten with the value from the template         |
| `require` | Each environment has its own value | `envgeneNullValue`              | `envgeneNullValue`      | Kept. If the parameter is absent, `envgeneNullValue` |
| `exclude` | Not transferred                    | Absent                          | Absent                  | Not changed                                          |

While `envgeneNullValue` stays in the environment, the build is blocked (see
[Build check](#build-check-change-to-env_build)).

**Parameter description.** The description is written as a comment above the parameter in the template and in the
environment files. An empty description is not written.

**Export schema folder.** The schemas of a source environment are in one folder, one file per object. The subfolders
have the same names as the folders of these objects in EnvGene. The subfolder sets the object type, and the filename
sets the object name.

| File                                   | Inventory object                  |
|----------------------------------------|-----------------------------------|
| `env_definition.yml`                   | Environment Inventory             |
| `parameters/<name>.yml`                | Environment Specific ParameterSet |
| `credentials/<name>.yml`               | Shared Credentials File           |
| `resource_profiles/<name>.yml`         | Resource Profile Override         |
| `shared_template_variables/<name>.yml` | Shared Template Variable File     |

The folder also contains `README.md`, an instruction for editing the schemas.

**Format.** A schema is YAML or JSON Schema draft-07. One object has one file.

| Element                 | YAML                                                                                          | JSON Schema        |
|-------------------------|-----------------------------------------------------------------------------------------------|--------------------|
| Rule of a parameter     | `_rule`                                                                                       | `x-export-rule`    |
| Description             | `_description`                                                                                | `description`      |
| Header                  | `apiVersion`, `kind: InventoryExportSchema`, `metadata` (`metadata.name` equals the filename) | `$schema`, `title` |
| Structure of the object | In `spec`, repeats the structure of the object                                                | In `properties`    |

A rule on a parent parameter applies to all nested parameters that have no rule of their own (see
[Export rule of a parameter](#export-rule-of-a-parameter)). JSON Schema validators ignore `x-export-rule`.

Example, used in [Examples](#examples):

```yaml
apiVersion: v1
kind: InventoryExportSchema
metadata:
  objectType: ParameterSet
  name: bss-tuning
  source: ref-cluster/ref-env
spec:
  _rule: require
  parameters:
    replicas:
      _rule: keep
      _description: Number of replicas, common to the model
    timeout: keep
    apiUrl:
      _rule: require
      _description: Public API URL of the environment
```

**Default Environment Inventory schema.** The CLI includes it, and the user can change it. Parameters that are not in
the table get `require`.

| Parameter                                                                                      | Rule      | Description                              |
|------------------------------------------------------------------------------------------------|-----------|------------------------------------------|
| `metadata`, `generatedVersions`, `security`                                                    | `exclude` | Not set by hand                          |
| `inventory.environmentName`                                                                    | `exclude` | Taken from the environment folder        |
| `inventory.tenantName`, `cloudName`, `cloudPassport`, `clusterUrl`                             | `require` | Specific to the environment              |
| `inventory.deployer`                                                                           | `exclude` | CMDB only. Not transferred, not an error |
| `inventory.noCmdbVersion`, `inventory.config`                                                  | `keep`    | Common to the model                      |
| `inventory.description`, `inventory.owners`                                                    | `exclude` | Describe the source environment          |
| `envTemplate.name`                                                                             | `keep`    | Environment Template name                |
| `envTemplate.artifact`, `templateArtifact.artifact.version`                                    | `require` | Environment Template version             |
| `envTemplate.templateArtifact` (except the version)                                            | `keep`    |                                          |
| `envTemplate.bgNsArtifacts`                                                                    | `require` | Blue-Green versions of the environment   |
| `envTemplate.additionalTemplateVariables`                                                      | `require` | Template variables without a contract    |
| `envTemplate.envSpecificParamsets`, `envSpecificE2EParamsets`, `envSpecificTechnicalParamsets` | `keep`    | ParameterSet names by namespace          |
| `envTemplate.sharedTemplateVariables`, `sharedMasterCredentialFiles`                           | `keep`    | Names of shared files                    |
| `envTemplate.envSpecificResourceProfiles`                                                      | `exclude` | Rule not confirmed (open question 7)     |

### Inventory template (new object)

The Inventory of the source environment after the export schemas are applied: the Environment Inventory and all
objects it references, in one file. It is the output of `generate-inventory-template` and the input of `generate-env`.
Do not confuse it with the Environment Template.

| Attribute                                                                                     | Type                         | Mandatory | Description                                                                   |
|-----------------------------------------------------------------------------------------------|------------------------------|-----------|-------------------------------------------------------------------------------|
| `apiVersion`                                                                                  | string                       | Yes       | `v1`                                                                          |
| `kind`                                                                                        | string                       | Yes       | `InventoryTemplate`                                                           |
| `metadata.name`                                                                               | string                       | Yes       | Template name                                                                 |
| `metadata.source`                                                                             | string                       | Yes       | `<cluster>/<env>@<commit>` of the source environment                          |
| `metadata.generatedAt`                                                                        | string (date-time)           | Yes       | Export time                                                                   |
| `spec.envDefinition.content`                                                                  | object                       | Yes       | Environment Inventory                                                         |
| `spec.paramSets`, `spec.credentials`, `spec.resourceProfiles`, `spec.sharedTemplateVariables` | list of entries              | No        | Inventory objects. The block sets the object type                             |
| Entry: `name`                                                                                 | string                       | Yes       | Object name                                                                   |
| Entry: `place`                                                                                | `env` \| `cluster` \| `site` | Yes       | Level of the object in the source environment                                 |
| Entry: `content`                                                                              | object                       | Yes       | Content of the object                                                         |
| `spec.fromEnvironmentTemplate`                                                                | string[]                     | No        | ParameterSets that the source environment takes from the Environment Template |

The template contains values but not rules. Credentials are transferred as structure only: Credential ID, `type`, and
the names of the `data` fields with the value `envgeneNullValue`.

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
        tenantName: envgeneNullValue
        cloudName: envgeneNullValue
        noCmdbVersion: v2
      envTemplate:
        name: bss-template
        artifact: envgeneNullValue
        envSpecificParamsets:
          bss:
            - bss-db
            - bss-tuning
        envSpecificE2EParamsets:
          bss:
            - bss-e2e
        sharedMasterCredentialFiles:
          - bss-creds
        sharedTemplateVariables:
          - site-vars
  paramSets:
    - name: bss-db
      place: cluster
      content:
        parameters:
          DB_HOST: envgeneNullValue
          DB_POOL: 50
    - name: bss-tuning
      place: env
      content:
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
            username: envgeneNullValue
            password: envgeneNullValue
  sharedTemplateVariables:
    - name: site-vars
      place: site
      content:
        SITE_DOMAIN: envgeneNullValue
  fromEnvironmentTemplate:
    - bss-e2e
```

## Processing rules

The Inventory Template CLI applies these rules. Terms:

- **Parameter**: a value in an Inventory object, addressed by its path from the file root, for example
  `parameters.replicas`.
- **Parent parameter**: the map that contains a parameter, for example `parameters` for `parameters.replicas`.
- **Template entry**: an element of the Inventory template with one object.

### Export rule of a parameter

| Condition                                     | Rule                                                              |
|-----------------------------------------------|-------------------------------------------------------------------|
| The parameter has a rule                      | The rule of the parameter                                         |
| The parameter has no rule                     | The rule of the nearest parent parameter, then of the schema root |
| No rule anywhere, or the object has no schema | `require`, with a warning                                         |

| Value type                    | Processing                                             |
|-------------------------------|--------------------------------------------------------|
| Map                           | Each child parameter on its own, with its own rule     |
| List                          | As a whole. List items are not compared                |
| Empty map, empty list, `null` | A regular value. YAML `null` is not `envgeneNullValue` |

`require` on a list replaces the whole list with one `envgeneNullValue` and can break the format of the object. Set
`require` on scalar parameters.

### Find Inventory objects and select the schema

An object is identified by its type and filename. The schema is selected by the same type and name, so an object name
must be unique within its type across the whole repository.

| Command                                       | Where the CLI looks for the object                                                                                                                        |
|-----------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------|
| `init-schemas`, `generate-inventory-template` | In the source environment on the levels `env`, `cluster`, `site`, as the build does. The first file found is used, and its level goes to `place`          |
| `generate-env`                                | In the target environment on the level `place`. A file of the same type and name only on another level is an error: the build would read a different file |

A ParameterSet that is not in the repository of the source environment is taken as a ParameterSet of the Environment
Template. Only its name goes to the template (`fromEnvironmentTemplate`), and `generate-env` does not create it. A
missing object of any other type is an error.

### Decide on an object (generate-env)

The environment is new if it has no `env_definition.yml`.

| Environment | File of the object in the target environment   | Action                                                                                                                                         |
|-------------|------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------|
| New         | Absent                                         | `create`                                                                                                                                       |
| New         | Present (shared object on `cluster` or `site`) | Not changed. A warning lists the template parameters missing in the file                                                                       |
| Existing    | Absent                                         | `create`                                                                                                                                       |
| Existing    | Present                                        | `merge` if there are changes (see [Update parameters](#update-parameters-existing-environment)) or missing descriptions. Otherwise not changed |
| Existing    | Present, no template entry                     | Not changed                                                                                                                                    |
| Any         | Only on another level                          | Error                                                                                                                                          |

- `create` creates the file from the template entry, with descriptions above all parameters.
- `merge` writes the added and changed parameters and keeps the rest. Maps are merged by key, lists are replaced as a
  whole. Descriptions are added above the parameters that have no comment. Existing comments do not change.
- The CLI never overwrites a whole file: that would erase the `require` values set in the environment.

### Update parameters (existing environment)

`V` is the value in the template, `Vt` is a different value in the target environment, `N` is `envgeneNullValue`, and
`absent` means the parameter does not exist.

| Rule      | Template | Environment before | After     | Comment                                    |
|-----------|----------|--------------------|-----------|--------------------------------------------|
| `keep`    | `V`      | absent             | `V`       | Added                                      |
| `keep`    | `V`      | `V`                | `V`       | No change                                  |
| `keep`    | `V`      | `Vt` or `N`        | `V`       | Overwritten                                |
| `require` | `N`      | absent             | `N`       | Added, the build is blocked                |
| `require` | `N`      | `Vt` or `N`        | No change | The value of the environment is kept       |
| `exclude` | absent   | Any                | No change |                                            |
| None      | absent   | `Vt`               | `Vt`      | Exists only in the environment and is kept |

### Shared Credentials File

Credentials hold secrets and can be encrypted, so extra rules apply to them.

| Command                       | What                                          | Rule                                                                                                                        |
|-------------------------------|-----------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------|
| All                           | Credential ID, `type`, names of `data` fields | Always transferred, regardless of the rules                                                                                 |
| `generate-inventory-template` | Values of `data` fields                       | Only `require` or `exclude`. `keep` is an error                                                                             |
| `generate-inventory-template` | File encrypted with SOPS                      | Read without the key: SOPS leaves the keys and `type` in plain text. The `sops:` block is not transferred                   |
| `generate-env`                | Values of `data` fields in the environment    | Compared by presence, without decryption                                                                                    |
| `generate-env`                | Writing the file                              | Plain text. `merge` into a file encrypted with SOPS is an error. If only descriptions are missing, the file does not change |

### Shared Inventory objects

An object on the level `cluster` or `site` can be used by several environments. In a new environment, `generate-env`
does not change it. In an existing environment, `generate-env` updates it by the same rules as an object on the level
`env`, and every environment that uses the object gets the change. For this reason, changes to shared objects must be
backward compatible (constraint 5).

### Edge cases

| Case                                                                        | Behavior                                                                                                                           |
|-----------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------|
| The schema changed between `generate-inventory-template` and `generate-env` | Not detected. If a parameter changed from `require` to `keep`, the value of the environment is overwritten with `envgeneNullValue` |
| A `keep` value in the source environment is `envgeneNullValue`              | Transferred as a regular value                                                                                                     |
| The target environment adds its own namespace to `envSpecificParamsets`     | Kept: the map is updated by child parameters                                                                                       |

## Processes

### init-schemas

| Item       | Value                                                                                                   |
|------------|---------------------------------------------------------------------------------------------------------|
| Started by | Not defined: open question 13                                                                           |
| Input      | Folder of the source environment, export schema folder, format of new files: `yaml` (default) or `json` |
| Output     | Schema drafts and `README.md` in the export schema folder, log                                          |

1. Collects the Inventory objects of the source environment (see
   [Find Inventory objects](#find-inventory-objects-and-select-the-schema)). Reference lists with the rule `exclude` are
   not read. A ParameterSet of the Environment Template gets no schema.
2. For an object without a schema, creates a draft: the structure of the object without values, with the rule `require`
   and an empty description at each parameter. Exceptions:
   - ParameterSet: `name` and `version` get `keep`
   - Shared Credentials File: only Credential ID and the names of the `data` fields, the values are not read
   - Environment Inventory: the rules and descriptions of the default schema
3. Adds only the missing parameters to an existing YAML schema. Rules, descriptions, and comments set before do not
   change. A JSON schema does not change on a repeated run.
4. Creates `README.md` if it does not exist.

### generate-inventory-template

| Item       | Value                                                                             |
|------------|-----------------------------------------------------------------------------------|
| Started by | Owner of the source environment                                                   |
| Input      | Folder of the source environment, export schema folder, path of the template file |
| Output     | Inventory template, log                                                           |

1. Collects the Inventory objects of the source environment (see
   [Find Inventory objects](#find-inventory-objects-and-select-the-schema)).
2. Applies the schema of each object (see [Export rule of a parameter](#export-rule-of-a-parameter) and
   [Shared Credentials File](#shared-credentials-file)) and writes the descriptions as comments.
3. Writes the template. The source repository does not change.

### generate-env

| Item                 | Value                                                                      |
|----------------------|----------------------------------------------------------------------------|
| Started by           | Engineer                                                                   |
| Input                | Inventory template, export schema folder, folder of the target environment |
| Output               | Created and changed Inventory files, log                                   |
| Condition for update | The template is exported from the source environment of this environment   |

1. Checks that the template matches the format, and that each referenced object is in the template, in the repository,
   or in `fromEnvironmentTemplate`.
2. Selects an action for each object (see [Decide on an object](#decide-on-an-object-generate-env)) and applies it.
3. Logs the created and changed files, the overwritten parameters, the parameters with `envgeneNullValue`, the skipped
   shared objects, and the objects left without a reference.

### Build check (change to env_build)

- **As-is:** `envgeneNullValue` in `env_definition.yml` is not checked. Only `generate_effective_set` checks parameters
  and credentials.
- **To-be:** `env_build` checks `env_definition.yml` and fails with the list of fields if it finds `envgeneNullValue`.
  The check in `generate_effective_set` does not change.

### Sequence diagrams

```mermaid
sequenceDiagram
    actor O as Owner of the source environment
    participant CLI as Inventory Template CLI
    participant SR as Source repository
    participant SC as Export schema folder
    O->>CLI: generate-inventory-template, source environment
    CLI->>SR: Environment Inventory and Inventory objects
    CLI->>SC: Schema for each object
    CLI->>CLI: Apply rules, run checks
    CLI-->>O: Template and log, or errors
```

```mermaid
sequenceDiagram
    actor E as Engineer
    participant CLI as Inventory Template CLI
    participant SC as Export schema folder
    participant DR as Target repository
    E->>CLI: generate-env, template, target environment
    CLI->>DR: Current Inventory objects
    CLI->>SC: Schema for each template object
    CLI->>CLI: Checks, decisions on objects and parameters
    alt Errors
        CLI-->>E: Errors, files not changed
    else No changes
        CLI-->>E: No changes
    else
        CLI->>DR: create and merge
        CLI-->>E: Log
    end
```

### Errors and warnings

All checks run before the first write. If there are errors, no file is written, and all errors are reported together.

**Errors:**

| Command                                       | Condition                                                                                |
|-----------------------------------------------|------------------------------------------------------------------------------------------|
| `init-schemas`, `generate-inventory-template` | The source environment does not exist                                                    |
| `init-schemas`, `generate-inventory-template` | A referenced object (except a ParameterSet) is not in the repository                     |
| `init-schemas`, `generate-inventory-template` | A file of the source environment is invalid YAML                                         |
| `init-schemas`, `generate-inventory-template` | An object has two schemas (`.yml` and `.json`), or a schema does not match the format    |
| `generate-inventory-template`                 | The rule `keep` is set for a `data` value of credentials                                 |
| `generate-env`                                | The template does not match the format                                                   |
| `generate-env`                                | A referenced object is not in the template, the repository, or `fromEnvironmentTemplate` |
| `generate-env`                                | The object exists in the target environment only on another level                        |
| `generate-env`                                | `merge` into a credentials file encrypted with SOPS                                      |
| `env_build`                                   | `env_definition.yml` contains `envgeneNullValue`                                         |

**Warnings:**

| Command                                       | Condition                                                                                                     |
|-----------------------------------------------|---------------------------------------------------------------------------------------------------------------|
| `init-schemas`                                | A ParameterSet contains the list `applications`: with `require` it breaks the format                          |
| `init-schemas`, `generate-inventory-template` | A referenced ParameterSet is not in the repository and is taken as a ParameterSet of the Environment Template |
| `generate-inventory-template`                 | An object has no schema, or a parameter is not described: `require` applied                                   |
| `generate-env`                                | New environment: the shared object already exists and is skipped                                              |
| `generate-env`                                | An object is left without a reference                                                                         |

## Changes to existing components

| Component              | Change                                                                       |
|------------------------|------------------------------------------------------------------------------|
| `env_build`            | Check for `envgeneNullValue` in `env_definition.yml`                         |
| Inventory Template CLI | New component: `init-schemas`, `generate-inventory-template`, `generate-env` |

Existing behavior that affects the solution:

- The directory of the Shared Template Variable File differs between components. The CLI, like
  `env_inventory_generation`, writes to `shared_template_variables/`. The build looks in `configuration/` and
  `configurations/`, and the documentation names `shared-template-variables/`. Without a fix, the build does not find
  the created file.
- EnvGene removes comments from credentials files when it rewrites them (`writeYamlToFile`). The descriptions in these
  files are lost.

Backward compatibility: `env_inventory_generation` and `ENV_INVENTORY_CONTENT` do not change. The check in `env_build`
is new behavior. Environments with `envgeneNullValue` in `env_definition.yml` that build today start to fail.

## Examples

The source environment is `ref-cluster/ref-env`. The target environment is `onsite-cluster/bss-prod` in another
repository. The template is the example from [Inventory template](#inventory-template-new-object), and the `bss-tuning`
schema is the example from [Inventory export schema](#inventory-export-schema-new-object). `bss-db` has the rule `keep`
only for `DB_POOL`, and `site-vars` has no schema.

### generate-env: new environment

The target repository has no `bss-prod` environment, but it has a shared `bss-db` (`cluster`) with
`DB_HOST: db.onsite.local` and `DB_POOL: 40`.

| Object               | Action      | Result                                                                          |
|----------------------|-------------|---------------------------------------------------------------------------------|
| `env_definition.yml` | `create`    | `tenantName`, `cloudName`, `artifact` are `envgeneNullValue`                    |
| `bss-tuning` (`env`) | `create`    | `replicas: 2`, `timeout: 30`, `apiUrl` is `envgeneNullValue`, with descriptions |
| `bss-creds` (`env`)  | `create`    | Structure of `db-admin`, values are `envgeneNullValue`, plain text              |
| `site-vars` (`site`) | `create`    | `SITE_DOMAIN` is `envgeneNullValue`                                             |
| `bss-db` (`cluster`) | Not changed | `DB_POOL: 40`. Warning: the shared object already exists and is skipped         |

The build fails (`tenantName`, `cloudName`, `artifact`) until the engineer replaces `envgeneNullValue` with real values.

### generate-env: existing environment

In the source environment: `replicas: 3`, new `cpuLimit: 2` (`keep`) and `apiToken` (`require`), `timeout` removed,
`DB_POOL: 60`, and `bss-cache` added to `envSpecificParamsets.bss`. In the target environment, the engineer added
`bss-tuning.localFlag: true`.

| Parameter                  | Before                 | After                                        | Reason                                  |
|----------------------------|------------------------|----------------------------------------------|-----------------------------------------|
| `tenantName`, `artifact`   | Set by the engineer    | No change                                    | `require`                               |
| `envSpecificParamsets.bss` | `bss-db`, `bss-tuning` | `bss-db`, `bss-tuning`, `bss-cache`          | `keep`, the list is replaced as a whole |
| `bss-tuning.replicas`      | 2                      | 3                                            | `keep`                                  |
| `bss-tuning.cpuLimit`      | Absent                 | 2                                            | `keep`, new parameter                   |
| `bss-tuning.apiToken`      | Absent                 | `envgeneNullValue`                           | `require`, new. The build is blocked    |
| `bss-tuning.timeout`       | 30                     | 30                                           | Removed in the source, not removed here |
| `bss-tuning.apiUrl`        | Set by the engineer    | No change                                    | `require`                               |
| `bss-tuning.localFlag`     | true                   | true                                         | Exists only in the target environment   |
| `bss-db.DB_POOL` (shared)  | 40                     | 60, for all environments of `onsite-cluster` | `keep`, shared object                   |
| `bss-cache`                | Absent                 | Created (`create`)                           | New object                              |
| `bss-creds`, `site-vars`   | Values set             | No change                                    | `require`                               |

A repeated `generate-env` with the same template changes nothing.

## Non-functional requirements

| ID    | Requirement                      | Acceptance criterion                                                                                                          |
|-------|----------------------------------|-------------------------------------------------------------------------------------------------------------------------------|
| NFR-1 | Check before write               | On a check error, no file is created or changed. All errors are reported                                                      |
| NFR-2 | Write failure                    | Written files are not rolled back and are listed in the log. A repeated `generate-env` brings the environment to the template |
| NFR-3 | Security                         | The template and the log contain no credential values. `generate-inventory-template` works without the decryption key         |
| NFR-4 | Repeated `generate-env`          | With the same template and schemas, files do not change                                                                       |
| NFR-5 | Environment values are preserved | After `generate-env`, `require` and `exclude` parameters, and parameters absent in the template, do not change                |
| NFR-6 | Comments are preserved           | `generate-env` does not change existing comments                                                                              |
| NFR-7 | Observability                    | The log of each command contains all warnings and the parameters with `envgeneNullValue`                                      |
| NFR-8 | Repeated `init-schemas`          | Only new objects and parameters are added. Rules, descriptions, and comments do not change                                    |

## Open questions

| #   | Question                                                                                                                                | Impact on implementation                                                |
|-----|-----------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|
| 1   | Where the CLI runs (Instance pipeline, GSF, other) and who starts it. Expected frequency: daily                                         | Commit of the result, locking, run parameters                           |
| 2   | Where the template is stored and how it reaches the target repository                                                                   | Input of `generate-env`                                                 |
| 3   | Where the export schemas are stored and how they reach the target repository                                                            | Availability of the schemas for `generate-env`                          |
| 4   | How to make sure that `generate-inventory-template` and `generate-env` use the same schema version                                      | Otherwise `generate-env` can overwrite values of the target environment |
| 5   | Is a unique object name within its type enough to select the schema                                                                     | Schema selection                                                        |
| 6   | Confirm the rule on an object as the rule for its nested parameters (alternative: a separate default-rule field)                        | Schema format                                                           |
| 7   | Whether to transfer Resource Profile Override (`envSpecificResourceProfiles`)                                                           | Environment Inventory schema                                            |
| 8   | Rules for `cloudPassport`, `clusterUrl`, `config`, `additionalTemplateVariables`                                                        | Environment Inventory schema                                            |
| 9   | Whether to remove a namespace in `envSpecificParamsets` that the source environment does not have                                       | Today it is kept                                                        |
| 10  | Change of `type` of an existing credential on `generate-env`                                                                            | `data` fields of the old and new type                                   |
| 11  | Shared objects: several target environments on one cluster from different sources, new `require` parameters in shared objects           | Alternating overwrites, blocked build of neighboring environments       |
| 12  | Protection against concurrent runs of commands for one environment                                                                      | Locking or state check                                                  |
| 13  | Lifecycle and owners of the schemas: who creates and updates them and writes the descriptions, one schema per environment or per object | Schema folder, repeated `init-schemas`                                  |
