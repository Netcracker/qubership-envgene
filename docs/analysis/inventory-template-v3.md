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
  - [Changes to ENV_INVENTORY_CONTENT](#changes-to-env_inventory_content)
- [Processing rules](#processing-rules)
  - [Resolve the export rule of a parameter](#resolve-the-export-rule-of-a-parameter)
  - [Find Inventory objects and select the export schema](#find-inventory-objects-and-select-the-export-schema)
  - [Decide on an Inventory object (generate, update)](#decide-on-an-inventory-object-generate-update)
  - [Update parameters (update)](#update-parameters-update)
  - [Rules specific to Shared Credentials File](#rules-specific-to-shared-credentials-file)
  - [Shared Inventory objects](#shared-inventory-objects)
  - [Edge cases](#edge-cases)
- [Processes](#processes)
  - [export](#export)
  - [generate](#generate)
  - [update](#update)
  - [Build check (change to env_build)](#build-check-change-to-env_build)
  - [Sequence diagrams](#sequence-diagrams)
  - [Errors and warnings](#errors-and-warnings)
- [Changes to existing components](#changes-to-existing-components)
- [Examples](#examples)
  - [generate example](#generate-example)
  - [update example](#update-example)
- [Non-functional requirements](#non-functional-requirements)
- [Open questions](#open-questions)

## Overview

### Problem

To create an environment modeled on an existing one, users copy its Environment Inventory by hand. EnvGene cannot:

- export the Environment Inventory of an environment together with the objects it references
- separate the parameters that all environments of a model share from the parameters that each environment sets
  for itself
- keep a created environment in line with its source environment

### Goal

- **Export an Inventory template** from a source environment. The template holds the Environment Inventory,
  Environment Specific ParameterSets, Shared Credentials Files, Shared Template Variable Files, and Resource Profile
  Overrides in one file.
- **Generate the Environment Inventory of a new environment** from the template in an Instance repository: the
  `env_definition.yml` file and the Inventory objects it references.
- **Update the Environment Inventory of a target environment** from a new template and keep the parameters that the
  target environment set.
- **Block the build** of an environment until its mandatory parameters are set.

**Export schemas** define which parameters the template carries. There is one export schema per Inventory object.

### Scope

| Item                                                | Type of change                                               |
|-----------------------------------------------------|--------------------------------------------------------------|
| Inventory Template CLI (working name)               | New: commands `export`, `generate`, `update`                 |
| Inventory export schema                             | New                                                          |
| Inventory template                                  | New                                                          |
| `ENV_INVENTORY_CONTENT`, `env_inventory_generation` | Change: actions `create` and `merge`                         |
| `env_build`                                         | Change: check for `envgeneNullValue` in `env_definition.yml` |

### Constraints

1. Only No-CMDB environments (v1 and v2) are supported.
2. One CLI run handles one environment.
3. `update` compares the new template with the current state of the target environment. The previous template is not
   stored. As a result:
   - a parameter removed in the source environment is not removed in the target environment
   - a `keep` parameter changed by hand in the target environment is overwritten with the template value on the next
     `update`
4. No command deletes files. A file that is no longer referenced stays in the repository. A separate repository check
   removes it.
5. The lists of references to Inventory objects in the target environment match the lists in the source environment.
   Inventory objects that exist only in the target environment are not supported.
6. Changes to shared Inventory objects (levels `cluster` and `site`) must be backward compatible for every environment
   that uses them.
7. The template does not use Jinja. Comments from the files of the source environment are not copied.

## Solution architecture

- **Inventory Template CLI** is a new component in the EnvGene repository. It exports the template, compares the
  template with the target environment, and **generates `ENV_INVENTORY_CONTENT`**, a set of Inventory changes. The CLI
  does not write the files of the target environment.
- **`env_inventory_generation`** is an existing EnvGene step. It **applies `ENV_INVENTORY_CONTENT`**: it creates and
  updates files and encrypts credentials. It makes no decisions. `ENV_INVENTORY_CONTENT` stays the only way to write
  Inventory.
- **`env_build`** is an existing EnvGene step. It also blocks the build if `envgeneNullValue` is left in
  `env_definition.yml`.
- The CLI reuses the existing EnvGene logic that finds Inventory objects by level and does not duplicate it.

| Component                  | Status  | Input                                                                                 | Output                                    |
|----------------------------|---------|---------------------------------------------------------------------------------------|-------------------------------------------|
| CLI: `export`              | New     | Environment Inventory and Inventory objects of the source environment, export schemas | Inventory template                        |
| CLI: `generate`, `update`  | New     | Inventory template, export schemas, Inventory of the target environment               | `ENV_INVENTORY_CONTENT`                   |
| `env_inventory_generation` | Changed | `ENV_INVENTORY_CONTENT` with actions `create` and `merge`                             | Inventory files of the target environment |
| `env_build`                | Changed | `env_definition.yml`                                                                  | Build success or error                    |

**Configuration objects.** The components in the table above do the processing. They do not decide on their own which
parameters move from the source environment to the target environment. A configuration object defines that:

- The **Inventory export schema** is the key configuration object of the solution. For each parameter of an Inventory
  object, it sets the export rule (`keep`, `require`, `exclude`) and a description. There is one schema per Inventory
  object.
- `export` uses the export schemas to decide what to write to the template. `generate` and `update` use the same
  schemas to decide which parameters of the target environment to overwrite and which to keep. For this reason, all
  commands must use the same schemas.
- The Inventory template and `ENV_INVENTORY_CONTENT` are data that the components exchange. The CLI commands create
  and read them. They contain no rules.

```mermaid
%%{init: {"flowchart": {"curve": "step", "nodeSpacing": 30, "rankSpacing": 40}}}%%
flowchart LR
    SINV[("Inventory of the<br/>source environment")]
    EXP["CLI: export"]
    TPL[/"Inventory template"/]
    GEN["CLI: generate / update"]
    EIC[/"ENV_INVENTORY_CONTENT"/]
    EIG["env_inventory_generation"]
    DINV[("Inventory of the<br/>target environment")]
    BLD["env_build"]
    SCH[("Export schemas")]
    SINV --> EXP --> TPL --> GEN --> EIC --> EIG --> DINV --> BLD
    SCH --> EXP
    SCH --> GEN
    DINV -. "current state" .-> GEN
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
    class ENV_INVENTORY_CONTENT {
        <<existing>>
        action: + create, merge
    }
    ExportSchema "0..1" --> "1" InventoryObject : export rules
    InventoryTemplate "1" --> "1..*" InventoryObject : contains exported
    InventoryTemplate ..> ENV_INVENTORY_CONTENT : generate, update produce
    ENV_INVENTORY_CONTENT "0..*" --> "1" InventoryObject : creates, updates
```

`InventoryObject` is the Environment Inventory or an object it references: Environment Specific ParameterSet, Shared
Credentials File, Resource Profile Override, or Shared Template Variable File.

### Inventory export schema (new object)

**Purpose:**

- Sets the rules for exporting an Inventory object to the template: which parameters keep their value, which are
  replaced with `envgeneNullValue`, and which are not exported.
- `update` uses the same rules to decide which parameters of the target environment to overwrite and which to keep.
- Holds the descriptions of the parameters.
- One schema covers one Inventory object. The format is JSON Schema with the extra keyword `x-export-rule`.

**Export rules:**

| Rule      | In the template                 | In the target environment on `generate` | In the target environment on `update`                           |
|-----------|---------------------------------|-----------------------------------------|-----------------------------------------------------------------|
| `keep`    | Value of the source environment | Value from the template                 | Value from the template, the current value is overwritten       |
| `require` | `envgeneNullValue`              | `envgeneNullValue`                      | The current value is kept. If there is none, `envgeneNullValue` |
| `exclude` | Parameter is absent             | Parameter is absent                     | The current value does not change                               |

- `keep`: the value is the same in every environment created from the template. The source value is copied as is.
- `require`: each environment sets its own value in the target environment. While the value is `envgeneNullValue`,
  the build is blocked.
- `exclude`: the parameter does not take part in the transfer.

**Attributes:**

| Attribute       | Type                             | Mandatory | Default   | Description                                                                                                                                             |
|-----------------|----------------------------------|-----------|-----------|---------------------------------------------------------------------------------------------------------------------------------------------------------|
| Object type     | string                           | Yes       | None      | Template block: `envDefinition`, `paramSets`, `credentials`, `resourceProfiles`, `sharedTemplateVariables`. Set by the directory that holds the schema. |
| Name            | string                           | Yes       | None      | Filename of the schema, equal to the name of the Inventory object. The Environment Inventory has one schema.                                            |
| `x-export-rule` | `keep` \| `require` \| `exclude` | No        | `require` | Export rule of the parameter. On an object, it is the rule for all nested parameters that have no rule of their own.                                    |
| `description`   | string                           | No        | None      | Description of the parameter                                                                                                                            |

Apart from `x-export-rule`, the schema is a standard JSON Schema draft-07 document: `$schema`, `title`, `type`,
`properties`, and `additionalProperties`. Standard JSON Schema validators ignore `x-export-rule`, so any JSON Schema
tool can read the schema.

**How the CLI uses the schema:**

| Command              | What the CLI does with the schema                                                                                                        |
|----------------------|------------------------------------------------------------------------------------------------------------------------------------------|
| `export`             | For each Inventory object, takes the schema with the same type and name and uses `x-export-rule` to decide what to write to the template |
| `generate`, `update` | Uses the same schema to decide which parameters of the target environment to overwrite and which to keep                                 |

**Rules:**

- An object without a schema, and a parameter that the schema does not describe, are exported with the rule
  `require`. The CLI writes a warning.
- The CLI includes the default Environment Inventory schema shown below. The user can change it.
- `export`, `generate`, and `update` must use the same schemas.

**Environment Inventory schema** (complete):

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "env_definition export schema",
  "type": "object",
  "x-export-rule": "require",
  "properties": {
    "metadata": { "type": "object", "x-export-rule": "exclude", "description": "Not set by hand" },
    "inventory": {
      "type": "object",
      "properties": {
        "environmentName": { "type": "string", "x-export-rule": "exclude", "description": "Taken from the environment folder" },
        "tenantName":      { "type": "string", "x-export-rule": "require", "description": "Tenant of the environment" },
        "cloudName":       { "type": "string", "x-export-rule": "require", "description": "Cloud of the environment" },
        "cloudPassport":   { "type": "string", "x-export-rule": "require", "description": "Cloud Passport of the environment" },
        "clusterUrl":      { "type": "string", "x-export-rule": "require", "description": "URL of the cluster" },
        "deployer":        { "type": "string", "x-export-rule": "exclude", "description": "CMDB only. If set, export fails" },
        "noCmdbVersion":   { "type": "string", "x-export-rule": "keep",    "description": "No-CMDB version" },
        "description":     { "type": "string", "x-export-rule": "exclude", "description": "Describes the source environment" },
        "owners":          { "type": "string", "x-export-rule": "exclude", "description": "Owners of the source environment" },
        "config":          { "type": "object", "x-export-rule": "keep",    "description": "Flags common to the model" }
      }
    },
    "envTemplate": {
      "type": "object",
      "properties": {
        "name":     { "type": "string", "x-export-rule": "keep",    "description": "Environment Template name" },
        "artifact": { "type": "string", "x-export-rule": "require", "description": "Environment Template version" },
        "templateArtifact": {
          "type": "object",
          "x-export-rule": "keep",
          "properties": {
            "artifact": {
              "type": "object",
              "properties": {
                "version": { "type": "string", "x-export-rule": "require", "description": "Environment Template version" }
              }
            }
          }
        },
        "bgNsArtifacts": {
          "type": "object",
          "x-export-rule": "require",
          "description": "Blue-Green versions of the environment"
        },
        "additionalTemplateVariables": {
          "type": "object",
          "x-export-rule": "require",
          "description": "Template variables without a contract"
        },
        "envSpecificParamsets":          { "type": "object", "x-export-rule": "keep", "description": "ParameterSet names by namespace" },
        "envSpecificE2EParamsets":       { "type": "object", "x-export-rule": "keep", "description": "E2E ParameterSet names by namespace" },
        "envSpecificTechnicalParamsets": { "type": "object", "x-export-rule": "keep", "description": "Technical ParameterSet names by namespace" },
        "envSpecificResourceProfiles":   { "type": "object", "x-export-rule": "exclude", "description": "Resource Profile Override names. Rule not confirmed" },
        "sharedTemplateVariables":       { "type": "array",  "x-export-rule": "keep", "description": "Shared Template Variable File names" },
        "sharedMasterCredentialFiles":   { "type": "array",  "x-export-rule": "keep", "description": "Shared Credentials File names" }
      }
    },
    "generatedVersions": { "type": "object", "x-export-rule": "exclude", "description": "Written by EnvGene" },
    "security":          { "type": "object", "x-export-rule": "exclude", "description": "Not set by hand" }
  }
}
```

**Environment Specific ParameterSet schema** (complete, example `bss-tuning`):

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "bss-tuning export schema",
  "type": "object",
  "x-export-rule": "require",
  "properties": {
    "parameters": {
      "type": "object",
      "properties": {
        "replicas": { "type": "integer", "x-export-rule": "keep",    "description": "Number of replicas, common to the model" },
        "timeout":  { "type": "integer", "x-export-rule": "keep",    "description": "Request timeout, seconds" },
        "apiUrl":   { "type": "string",  "x-export-rule": "require", "description": "Public API URL of the environment" }
      },
      "additionalProperties": true
    },
    "applications": { "type": "object", "x-export-rule": "require" }
  }
}
```

**Shared Credentials File schema** (complete, example `bss-creds`):

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "bss-creds export schema",
  "type": "object",
  "properties": {
    "db-admin": {
      "type": "object",
      "description": "Database administrator account",
      "properties": {
        "type": { "type": "string", "x-export-rule": "keep" },
        "data": {
          "type": "object",
          "x-export-rule": "require",
          "properties": {
            "username": { "type": "string", "description": "Login of the database administrator" },
            "password": { "type": "string", "description": "Password of the database administrator" }
          }
        }
      }
    }
  }
}
```

### Inventory template (new object)

**Purpose:**

- Holds the Inventory of the source environment after the export schemas are applied.
- Is one file: the Environment Inventory and all Inventory objects it references.
- Is the output of `export` and the input of `generate` and `update`.
- Differs from the Environment Template: the Inventory template contains only the Inventory of an environment.

**Attributes:**

| Attribute                                                                                     | Type                         | Mandatory | Description                                                                                |
|-----------------------------------------------------------------------------------------------|------------------------------|-----------|--------------------------------------------------------------------------------------------|
| `apiVersion`                                                                                  | string                       | Yes       | `v1`                                                                                       |
| `kind`                                                                                        | string                       | Yes       | `InventoryTemplate`                                                                        |
| `metadata.name`                                                                               | string                       | Yes       | Template name                                                                              |
| `metadata.source`                                                                             | string                       | Yes       | `<cluster>/<env>@<commit>` of the source environment                                       |
| `metadata.generatedAt`                                                                        | string (date-time)           | Yes       | Export time                                                                                |
| `spec.envDefinition.content`                                                                  | object                       | Yes       | Environment Inventory after the schema is applied                                          |
| `spec.paramSets`, `spec.credentials`, `spec.resourceProfiles`, `spec.sharedTemplateVariables` | list of entries              | No        | Inventory objects. The block sets the object type, as in `ENV_INVENTORY_CONTENT`.          |
| Entry: `name`                                                                                 | string                       | Yes       | Name of the Inventory object                                                               |
| Entry: `place`                                                                                | `env` \| `cluster` \| `site` | Yes       | Level of the object in the source environment                                              |
| Entry: `content`                                                                              | object                       | Yes       | Content of the object after the schema is applied                                          |
| `spec.fromEnvironmentTemplate`                                                                | string[]                     | No        | Names of the ParameterSets that the source environment takes from the Environment Template |

**Rules:**

- The export schemas define the export rules and the parameter descriptions. The template holds only the result of
  applying them, the parameter values, and does not repeat the rules.
- Credential values are set and stored in the target environment. The template carries only the structure of the
  credentials: Credential ID, `type`, and the names of the `data` fields with the value `envgeneNullValue`.
- `export` creates the template. `generate` and `update` only read it.

**Example:**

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
          replicas: 2
          timeout: 30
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

### Changes to ENV_INVENTORY_CONTENT

Two actions are added to every block (`envDefinition`, `paramSets`, `credentials`, `resourceProfiles`,
`sharedTemplateVariables`):

| Action   | Behavior                                                                                                                                                                                                                                        |
|----------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `create` | Creates the object. If the file already exists, the check fails and no file changes. `content` is mandatory.                                                                                                                                    |
| `merge`  | Updates an existing object: writes the parameters from `content` and keeps the other parameters of the file. Nested maps are merged by key, lists are replaced as a whole. If the file does not exist, the check fails. `content` is mandatory. |

- `merge` is needed because `create_or_replace` overwrites the whole file and would erase the `require` parameters set
  in the target environment.
- The CLI produces only `create` and `merge`. The existing actions `create_or_replace` and `delete` do not change.
- The CLI passes `ENV_INVENTORY_CONTENT` to the `env_inventory_generation` step as an internal input. The size limit
  of a pipeline parameter does not apply to it.
- An empty `ENV_INVENTORY_CONTENT` means "no changes".

## Processing rules

The **Inventory Template CLI** applies all the rules in this section. Terms:

- **Inventory object**: the Environment Inventory (`env_definition.yml`) or a file it references: Environment
  Specific ParameterSet, Shared Credentials File, Resource Profile Override, or Shared Template Variable File.
- **Parameter**: a value in the content of an Inventory object, addressed by its path from the file root, for example
  `parameters.replicas`.
- **Parent parameter**: the map that contains a parameter. **Child parameter**: a parameter inside that map. For
  example, `parameters` is the parent parameter of `parameters.replicas`.
- **Template entry**: an element of the Inventory template that holds one Inventory object.

### Resolve the export rule of a parameter

All commands (`export`, `generate`, `update`) apply this rule. The CLI resolves the rule of each parameter of an
Inventory object from the export schema of that object:

| Condition                                                                        | Rule                                                                                    |
|----------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------|
| The schema sets `x-export-rule` on the parameter                                 | The rule of the parameter                                                               |
| The parameter has no rule                                                        | The rule of the nearest parent parameter that has one, then the rule of the schema root |
| Neither the parameter, nor its parent parameters, nor the schema root has a rule | `require`. `export` writes a warning                                                    |
| The Inventory object has no export schema                                        | `require` for all parameters. `export` writes a warning                                 |

Processing by value type:

| Value type                         | CLI behavior                                                    |
|------------------------------------|-----------------------------------------------------------------|
| Map                                | Each child parameter is processed on its own, with its own rule |
| List (including a list of objects) | Processed as a whole. List items are not compared one by one    |
| Empty map, empty list, YAML `null` | A regular value. YAML `null` is not `envgeneNullValue`          |

The rule `require` on a list parameter replaces the whole list with `envgeneNullValue` in the template. This can break
the JSON Schema of the Inventory object. For this reason, set `require` on scalar parameters.

Example. In the Environment Inventory schema, `envTemplate.envSpecificParamsets` has the rule `keep`. It is a map of
namespace to a list of names, so each child list parameter is copied as a whole.
`envTemplate.additionalTemplateVariables` has the rule `require`: each variable is a separate child parameter, and
`update` keeps the variables of the target environment.

### Find Inventory objects and select the export schema

An Inventory object is identified by its type (the template block: `paramSets`, `credentials`, and so on) and its
filename.

| Command              | Where the CLI looks for the Inventory object                                                                                                                                                                                                                           |
|----------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `export`             | In the source environment, on the levels `env`, then `cluster`, then `site`, as the environment build does. The first file found is used, and its level is written to `place` of the template entry.                                                                   |
| `generate`, `update` | In the target environment, on the level `place` from the template entry. If the file is not on that level but a file of the same type and name exists on another level, the command fails. Otherwise the build would read a different file than the one the CLI wrote. |

- The CLI selects the export schema by the type and name of the Inventory object. For this reason, the name of an
  Inventory object must be unique within its type across the whole repository.
- If `export` finds an Environment Specific ParameterSet only in the Environment Template of the source environment,
  the template holds only its name (`fromEnvironmentTemplate`). `generate` and `update` do not include such a
  ParameterSet in `ENV_INVENTORY_CONTENT`.

### Decide on an Inventory object (generate, update)

For each template entry, the CLI checks the Inventory object in the target environment on the level `place` and
creates an `ENV_INVENTORY_CONTENT` entry:

| Command              | Inventory object in the target environment           | CLI decision                                                                                                                                                                      |
|----------------------|------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `generate`           | Absent                                               | `create` with the content of the template entry                                                                                                                                   |
| `generate`           | Present (shared object of level `cluster` or `site`) | The object does not change. A warning lists the parameters of the template entry that are missing in the file                                                                     |
| `update`             | Absent                                               | `create` with the content of the template entry                                                                                                                                   |
| `update`             | Present                                              | Parameters are compared by the rules in [Update parameters](#update-parameters-update). If there are changes, `merge`. If not, the object is not added to `ENV_INVENTORY_CONTENT` |
| `update`             | Present, but the template has no entry for it        | The object does not change                                                                                                                                                        |
| `generate`, `update` | Present only on another level                        | Error                                                                                                                                                                             |

### Update parameters (update)

For an Inventory object that exists both in the template and in the target environment, the CLI compares each
parameter of the template entry with the same parameter in the file of the target environment. The rule of the
parameter is resolved as described in [Resolve the export rule of a parameter](#resolve-the-export-rule-of-a-parameter).

Notation: `V` is the value in the template entry, `Vt` is a different value in the target environment, `N` is
`envgeneNullValue`, and `absent` means the parameter does not exist.

| Rule      | Template entry | Target environment before | After     | In `merge` | Comment                                                         |
|-----------|----------------|---------------------------|-----------|------------|-----------------------------------------------------------------|
| `keep`    | `V`            | absent                    | `V`       | Yes        | Added                                                           |
| `keep`    | `V`            | `V`                       | `V`       | No         | No change                                                       |
| `keep`    | `V`            | `Vt` or `N`               | `V`       | Yes        | Overwritten                                                     |
| `require` | `N`            | absent                    | `N`       | Yes        | Added, the build is blocked                                     |
| `require` | `N`            | `Vt` or `N`               | No change | No         | The value of the target environment is kept                     |
| `exclude` | absent         | Any                       | No change | No         |                                                                 |
| None      | absent         | `Vt`                      | `Vt`      | No         | The parameter exists only in the target environment and is kept |

The `merge` entry contains only the added and changed parameters.

### Rules specific to Shared Credentials File

The Shared Credentials File has its own rules because it holds secrets and is stored encrypted. These two properties
need rules that other Inventory object types do not have. Environment Specific ParameterSet, Resource Profile
Override, and Shared Template Variable File follow only the general rules of this section. Their specifics concern the
lookup (`fromEnvironmentTemplate`) and the target directory, not the export rules.

| Command                        | What is processed                                     | Rule                                                                                                                            |
|--------------------------------|-------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------|
| `export`, `generate`, `update` | Credential ID, `type`, names of the `data` fields     | Always transferred, regardless of `x-export-rule`                                                                               |
| `export`                       | Values of the `data` fields                           | Only `require` and `exclude` are allowed. The rule `keep` fails `export`                                                        |
| `export`                       | Encrypted file in the source environment              | Read without the decryption key: SOPS leaves the keys and `type` in plain text. The `sops:` block is not copied to the template |
| `update`                       | Values of the `data` fields in the target environment | Compared by presence, without decryption                                                                                        |
| `update`                       | `merge` entry for an encrypted file                   | `env_inventory_generation` needs the decryption key in the target environment to apply it                                       |

### Shared Inventory objects

An Inventory object of level `cluster` or `site` can be used by several environments.

- `generate`: the CLI does not change an existing shared object.
- `update`: the CLI applies to a shared object the same rules as to an object of level `env`. The change reaches every
  environment that uses this object.
- This is correct only if changes to shared objects are backward compatible: a new parameter does not break
  environments on an older solution version, and a parameter that an older version needs is not removed.

### Edge cases

| Case                                                                                                                           | CLI behavior                                                                                                                                  |
|--------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------|
| The export schema changed between `export` and `update`                                                                        | Not detected. If a parameter was `require` and became `keep`, `update` overwrites the value of the target environment with `envgeneNullValue` |
| The value of a `keep` parameter in the source environment is `envgeneNullValue`                                                | A regular value, copied                                                                                                                       |
| A namespace that the source environment does not have is added to `envTemplate.envSpecificParamsets` in the target environment | Kept: the map is updated by child parameters                                                                                                  |

## Processes

### export

| Item       | Value                                                          |
|------------|----------------------------------------------------------------|
| Started by | Owner of the source environment                                |
| Input      | `<cluster>/<env>` of the source environment, export schemas    |
| Output     | Inventory template, log with warnings                          |
| Result     | The template is created. The source repository does not change |

1. If `inventory.deployer` is set in the Environment Inventory, the command fails.
2. The CLI collects the object names from the Environment Inventory lists whose rule is not `exclude`. Duplicates are
   removed.
3. The CLI looks up each object. If an object exists only in the Environment Template, its name goes to
   `fromEnvironmentTemplate`. If an object is not found anywhere, the command fails.
4. The CLI applies the export schema of each object to that object.
5. If there are errors, the CLI prints all of them and does not write the template. Otherwise, it writes the template.

### generate

| Item         | Value                                                              |
|--------------|--------------------------------------------------------------------|
| Started by   | Engineer who creates the environment                               |
| Input        | Template, export schemas, `<cluster>/<env>` of the new environment |
| Output       | Files of the Environment Inventory and Inventory objects, log      |
| Precondition | The environment does not exist yet                                 |
| Result       | The objects are created. Existing files do not change              |

1. Before writing, the CLI checks that:
   - the template matches the format
   - the environment does not exist yet
   - each referenced object is in the template, in the repository, or in `fromEnvironmentTemplate`
   - no object with the same name exists only on another level
2. The CLI decides on each object: `create`, or skip a shared object.
3. The CLI passes `ENV_INVENTORY_CONTENT` with `create` entries to `env_inventory_generation`.
4. The log lists the parameters with the value `envgeneNullValue` and the skipped shared objects.

If writing stops after some of the files, a repeated `generate` fails with the error "the environment already
exists". Run `update` to complete the environment: it creates the missing objects.

### update

| Item         | Value                                                                                                                          |
|--------------|--------------------------------------------------------------------------------------------------------------------------------|
| Started by   | Owner of the target environment                                                                                                |
| Input        | New template, export schemas, `<cluster>/<env>` of the target environment                                                      |
| Output       | Changed and new files, log                                                                                                     |
| Precondition | The environment exists. The template is exported from the source environment of this environment                               |
| Result       | `keep` parameters match the template. `require` and `exclude` parameters, and parameters absent in the template, do not change |

1. Before writing, the CLI checks that:
   - the template matches the format
   - the environment exists
   - each referenced object is in the template, in the repository, or in `fromEnvironmentTemplate`
   - no object with the same name exists only on another level
2. The CLI decides on each object and parameter by the rules in [Processing rules](#processing-rules).
3. If there are no changes, `ENV_INVENTORY_CONTENT` is empty and no file changes.
4. Otherwise, the CLI passes `ENV_INVENTORY_CONTENT` with `create` and `merge` entries to `env_inventory_generation`.
5. The log lists the overwritten parameters, the new `envgeneNullValue` values, and the objects left without a
   reference.

### Build check (change to env_build)

- **As-is:** `envgeneNullValue` in `env_definition.yml` is not checked. An environment builds, for example, with the
  tenant `envgeneNullValue`. Only `generate_effective_set` checks parameters and credentials.
- **To-be:** `env_build` checks `env_definition.yml` for `envgeneNullValue`. If it finds one, it fails with the list
  of fields. The check in `generate_effective_set` does not change.

### Sequence diagrams

```mermaid
sequenceDiagram
    actor O as Owner of the source environment
    participant CLI as Inventory Template CLI
    participant SR as Source repository
    participant SC as Export schemas
    O->>CLI: export, source environment
    CLI->>SR: Environment Inventory and Inventory objects
    CLI->>SC: Schema for each object
    CLI->>CLI: Apply rules, run checks
    CLI-->>O: Template and log, or errors
```

```mermaid
sequenceDiagram
    actor E as Engineer
    participant CLI as Inventory Template CLI
    participant SC as Export schemas
    participant DR as Target repository
    participant EIG as env_inventory_generation
    E->>CLI: generate or update, template, target environment
    CLI->>DR: Current Inventory objects
    CLI->>SC: Schema for each template object
    CLI->>CLI: Checks, decisions on objects and parameters
    alt Errors
        CLI-->>E: Errors, files not changed
    else No changes
        CLI-->>E: No changes
    else
        CLI->>EIG: ENV_INVENTORY_CONTENT
        EIG->>DR: Write and encrypt
        CLI-->>E: Log
    end
```

### Errors and warnings

`export`, `generate`, and `update` run their checks before the first write. If there are errors, no file is written,
and the message lists all errors found.

**Errors:**

| Command                        | Condition                                                                               |
|--------------------------------|-----------------------------------------------------------------------------------------|
| `export`                       | `inventory.deployer` is set                                                             |
| `export`, `generate`, `update` | A referenced object is not in the repository, the Environment Template, or the template |
| `export`                       | A file of the source environment is invalid YAML                                        |
| `export`                       | The rule `keep` is set for a `data` value of credentials                                |
| `generate`, `update`           | The template does not match the format                                                  |
| `generate`                     | The environment already exists                                                          |
| `update`                       | The environment does not exist                                                          |
| `generate`, `update`           | The object exists in the target environment only on another level                       |
| Build (`env_build`)            | `env_definition.yml` contains `envgeneNullValue`                                        |

**Warnings:**

| Command    | Condition                                                                     |
|------------|-------------------------------------------------------------------------------|
| `export`   | The object has no schema or the parameter is not described: `require` applied |
| `generate` | The shared object already exists and is skipped                               |
| `update`   | The object is left without a reference                                        |

## Changes to existing components

| Component                  | Change                                                                                 |
|----------------------------|----------------------------------------------------------------------------------------|
| `env_inventory_generation` | Actions `create` and `merge`, update of `schemas/env-inventory-content.schema.json`    |
| `env_inventory_generation` | Accepts `ENV_INVENTORY_CONTENT` from the CLI as an internal input                      |
| `env_inventory_generation` | Writes the Shared Template Variable File to the directory where the build looks for it |
| `env_build`                | Check for `envgeneNullValue` in `env_definition.yml`                                   |
| Inventory Template CLI     | New component: `export`, `generate`, `update`                                          |

Existing behavior that affects the solution:

- `env_inventory_generation` writes files one by one and does not roll back changes. If a write fails, some files can
  stay changed.
- The directory of the Shared Template Variable File differs between components. The write code uses
  `shared_template_variables/`, the build looks in `configuration/` and `configurations/`, and the documentation names
  `shared-template-variables/`. Without a fix, the build does not find the created file.

Backward compatibility:

- The existing actions `create_or_replace` and `delete` and their calls do not change.
- The check in `env_build` is new behavior. Environments that build today with `envgeneNullValue` in
  `env_definition.yml` start to fail.

## Examples

The source environment is `ref-cluster/ref-env`. The target environment is `onsite-cluster/bss-prod` in another
repository. The schemas are from [Inventory export schema](#inventory-export-schema-new-object). `bss-db` has the rule
`keep` only for `DB_POOL`, and `site-vars` has no schema.

### generate example

The template is the example from [Inventory template](#inventory-template-new-object). The target repository has no
`bss-prod` environment, but it has a shared `bss-db` on level `cluster` with `DB_HOST: db.onsite.local` and
`DB_POOL: 40`.

`ENV_INVENTORY_CONTENT`:

```yaml
envDefinition:
  action: create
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
  - action: create
    place: env
    name: bss-tuning
    content:
      parameters:
        replicas: 2
        timeout: 30
        apiUrl: envgeneNullValue
credentials:
  - action: create
    place: env
    name: bss-creds
    content:
      db-admin:
        type: usernamePassword
        data:
          username: envgeneNullValue
          password: envgeneNullValue
sharedTemplateVariables:
  - action: create
    place: site
    name: site-vars
    content:
      SITE_DOMAIN: envgeneNullValue
```

Result:

- `env_definition.yml`, `bss-tuning`, `bss-creds` (encrypted), and `site-vars` are created.
- `bss-db` does not change (`DB_POOL: 40`). The warning "the shared object already exists and is skipped" is written.
- The build fails (`tenantName`, `cloudName`, `artifact`) until the engineer sets the values.
- The engineer sets `tenantName`, `cloudName`, `artifact`, `apiUrl`, `SITE_DOMAIN`, and the values of `db-admin`.

### update example

Changes in the source environment: `replicas: 3`, a new `cpuLimit: 2` (`keep`), a new `apiToken` (`require`),
`timeout` removed, `DB_POOL: 60`, and `bss-cache` added to `envSpecificParamsets.bss`. In the target environment, the
engineer added `bss-tuning.localFlag: true`.

`ENV_INVENTORY_CONTENT`:

```yaml
envDefinition:
  action: merge
  content:
    envTemplate:
      envSpecificParamsets:
        bss:
          - bss-db
          - bss-tuning
          - bss-cache
paramSets:
  - action: merge
    place: env
    name: bss-tuning
    content:
      parameters:
        replicas: 3
        cpuLimit: 2
        apiToken: envgeneNullValue
  - action: merge
    place: cluster
    name: bss-db
    content:
      parameters:
        DB_POOL: 60
  - action: create
    place: env
    name: bss-cache
    content:
      parameters:
        CACHE_TTL: 300
```

Result:

| Parameter                  | Before                 | After                                        | Reason                                         |
|----------------------------|------------------------|----------------------------------------------|------------------------------------------------|
| `tenantName`, `artifact`   | Set by the engineer    | No change                                    | `require`                                      |
| `envSpecificParamsets.bss` | `bss-db`, `bss-tuning` | `bss-db`, `bss-tuning`, `bss-cache`          | `keep`, the list is replaced as a whole        |
| `bss-tuning.replicas`      | 2                      | 3                                            | `keep`                                         |
| `bss-tuning.cpuLimit`      | Absent                 | 2                                            | `keep`, new parameter                          |
| `bss-tuning.apiToken`      | Absent                 | `envgeneNullValue`                           | `require`, new parameter. The build is blocked |
| `bss-tuning.timeout`       | 30                     | 30                                           | Removed in the source, not removed here        |
| `bss-tuning.apiUrl`        | Set by the engineer    | No change                                    | `require`                                      |
| `bss-tuning.localFlag`     | true                   | true                                         | Exists only in the target environment          |
| `bss-db.DB_POOL` (shared)  | 40                     | 60, for all environments of `onsite-cluster` | `keep`, shared object                          |
| `bss-cache`                | Absent                 | Created                                      | New object                                     |
| `bss-creds`, `site-vars`   | Values set             | No change                                    | `require`, not in `ENV_INVENTORY_CONTENT`      |

A repeated `update` with the same template produces an empty `ENV_INVENTORY_CONTENT`, and no file changes.

## Non-functional requirements

| ID    | Requirement                                 | Acceptance criterion                                                                                                                                  |
|-------|---------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------|
| NFR-1 | Check before write                          | On any check error, no file is created or changed. The message lists all errors                                                                       |
| NFR-2 | Write failure                               | Written files are not rolled back. The log lists the written files. A repeated `update` with the same template brings the environment to the template |
| NFR-3 | Security                                    | The template, `ENV_INVENTORY_CONTENT`, and the log contain no credential values. `export` works without the decryption key                            |
| NFR-4 | Repeated `update`                           | A repeated `update` with the same template and schemas produces an empty `ENV_INVENTORY_CONTENT`                                                      |
| NFR-5 | Target environment parameters are preserved | After `update`, `require` and `exclude` parameters, and parameters absent in the template, do not change                                              |
| NFR-6 | Repeated `generate`                         | `generate` for an existing environment fails with "the environment already exists" and changes nothing                                                |
| NFR-7 | Backward compatibility                      | The regression tests of `env_inventory_generation` for `create_or_replace` and `delete` pass without changes                                          |
| NFR-8 | Observability                               | The log of each command contains all warnings and the parameters with the value `envgeneNullValue`                                                    |

## Open questions

| #   | Question                                                                                                                      | Impact on implementation                                          |
|-----|-------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------|
| 1   | Where the CLI runs (Instance pipeline, GSF, other) and who starts it. Expected frequency: daily                               | Commit of the result, locking, run parameters                     |
| 2   | Where the template is stored and how it reaches the target repository                                                         | Input of `generate` and `update`                                  |
| 3   | Where the export schemas are stored and how they reach the target repository                                                  | Availability of the schemas on `generate` and `update`            |
| 4   | How to make sure that `export` and `update` use the same version of the schemas                                               | Otherwise `update` can overwrite values of the target environment |
| 5   | Is a unique object name within its type enough to select the schema                                                           | Schema selection                                                  |
| 6   | Confirm the rule on an object as the rule for its nested parameters (alternative: a separate default-rule field)              | Schema format                                                     |
| 7   | Whether to transfer Resource Profile Override (`envSpecificResourceProfiles`)                                                 | Environment Inventory schema                                      |
| 8   | Rules for `cloudPassport`, `clusterUrl`, `config`, `additionalTemplateVariables`                                              | Environment Inventory schema                                      |
| 9   | Whether to remove a namespace in `envSpecificParamsets` that the source environment does not have                             | Today it is kept                                                  |
| 10  | Change of `type` of an existing credential on `update`                                                                        | `data` fields of the old and new type                             |
| 11  | Shared objects: several target environments on one cluster from different sources, new `require` parameters in shared objects | Alternating overwrites, blocked build of neighboring environments |
| 12  | Protection against concurrent runs of commands for one environment                                                            | Locking or state check                                            |
