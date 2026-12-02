# Inventory template and environment generation (v3)

> [!NOTE]
> Design draft (HLD), version 3. Names marked "working name" are not final.

## Purpose and scope

Goal: create an Inventory template from a source environment, and create or update a destination environment from that
template. The source and the destination can be in different Instance repositories (for example, SaaS and onsite) or in
the same one.

The **Inventory Template CLI** (working name) has three operations on one template model:

- **export** creates a template from a source environment (UC-1).
- **generate** creates a new destination environment from a template (UC-2).
- **update** updates an existing destination environment from a new template (UC-3).

Which values are copied, and how, is set by **transfer schemas**: JSON Schemas with transfer rules, one per Inventory
file. The `env_build` step blocks the build while required values are not set (UC-4).

Limits:

- Only No-CMDB environments (v1 and v2) are supported.
- One run handles one environment.
- The template has no Jinja parameters. Comments from source files are not copied.
- update compares the template with the current state of the destination (2-way). There is no merge base.
- A key removed from the source is not removed from the destination. Such a key is treated as site-specific and can only
  be removed by hand.
- The file reference lists in `env_definition.yml` of the destination are the same as in the source. Destination-specific
  references are not supported.
- No operation deletes files. Files that lose their reference stay in the repository (see [Dependencies](#dependencies)).
- update applies the same rules to shared files (`cluster` and `site` levels) as to `env` files. Changes to shared files
  must be backward compatible for all environments that use them (see [Shared files](#shared-files)).

Out of scope:

- Where the CLI runs: Instance pipeline, GSF, or another process.
- How the template and the schemas are delivered to the destination.
- Tooling that creates transfer schemas.
- Removal of files without a reference.

## Overview

```mermaid
flowchart TD
    S[(Source environment)] --> E[export, UC-1]
    SC[(Transfer schemas)] --> E
    E --> T[/Template/]
    T --> G[generate, UC-2 or update, UC-3]
    SC --> G
    D[(Destination environment)] --> G
    G --> C{Checks passed?}
    C -->|no| X[Error, no files changed]
    C -->|yes| P[Plan in the ENV_INVENTORY_CONTENT format]
    P --> W[ENV_INVENTORY_CONTENT logic writes the files]
    W --> R[Engineer sets the require values]
    R --> B([env_build, UC-4])
```

| Part                        | Location                                   | Status   | What it does                                                                                                         |
|-----------------------------|--------------------------------------------|----------|----------------------------------------------------------------------------------------------------------------------|
| export                      | Inventory Template CLI                     | new      | Reads the source environment and the schemas, applies the transfer rules, outputs the template                       |
| generate / update: planner  | Inventory Template CLI                     | new      | Checks the template and the destination, decides `create`, `merge`, or skip per file, builds a plan                   |
| generate / update: executor | `env_inventory_generation` logic           | extended | Executes the plan in the `ENV_INVENTORY_CONTENT` format                                                              |
| Transfer schemas            | Input of all operations                    | new      | Define the transfer rule and the description of each key                                                            |
| Build check                 | `env_build`                                | extended | Stops the build if `env_definition.yml` contains `envgeneNullValue`                                                  |

The planner does not write files. The executor makes no decisions. The existing `ENV_INVENTORY_CONTENT` contract stays
the only way to write Inventory files.

The CLI code is in the EnvGene repository. The CLI reuses the shared helpers of `modules/envgene/envgenehelper`, for
example the lookup of a file on the `env`, `cluster`, and `site` levels, and does not duplicate them. The same code runs
in the EnvGene image and as a standalone Python package.

```mermaid
sequenceDiagram
    actor U as Engineer
    participant CLI as Inventory Template CLI
    participant SC as Transfer schemas
    participant R as Destination repository
    participant W as ENV_INVENTORY_CONTENT logic
    U->>CLI: update, template, destination env
    CLI->>SC: schema per template entry
    CLI->>R: current destination files
    CLI->>CLI: checks, rule per key, plan
    CLI->>W: plan with create and merge
    W->>R: write files
    CLI-->>U: log with warnings and envgeneNullValue keys
```

## Inputs and outputs

| Input                                                         | export      | generate        | update               |
|---------------------------------------------------------------|-------------|-----------------|----------------------|
| `<cluster>/<env>`                                             | Source      | New destination | Existing destination |
| Source `env_definition.yml` and the files it references       | yes         | -               | -                    |
| Transfer schemas                                              | yes         | yes             | yes                  |
| Template                                                      | - (output)  | yes             | yes                  |
| Destination repository                                        | -           | yes             | yes                  |

| Operation       | Output                                                                                                      |
|-----------------|-------------------------------------------------------------------------------------------------------------|
| export          | Template file. The source repository does not change.                                                       |
| generate        | New files of the destination environment                                                                    |
| update          | Changed and new files of the destination environment                                                        |
| All operations  | Log: warnings, keys without a schema, keys with `envgeneNullValue`, skipped files, files without a reference |

The CLI command and option names are not defined yet.

## Transfer schemas

### Format

A transfer schema is the JSON Schema of one Inventory file with these extension fields:

| Field                                 | Value                                                                       |
|---------------------------------------|-----------------------------------------------------------------------------|
| `x-transfer`                          | `keep`, `require`, or `exclude`. The transfer rule of the attribute.        |
| `x-default-transfer` (working name)   | The rule for nested attributes that have no `x-transfer`                    |
| `description`                         | Description of the parameter                                                |

The `x-` prefix marks a vendor extension. JSON Schema validators ignore such fields, so a transfer schema stays a valid
JSON Schema. The attribute names are working names.

Rule resolution for a key:

1. The `x-transfer` of the key.
2. Otherwise, the default rule of the nearest enclosing object.
3. Otherwise, `require`. A warning lists the keys that the schema does not describe.

A file without a schema is handled as if all its keys had no rule: every value is `require`, and a warning is logged.

A `keep` rule on a map or a list replaces the whole value.

### Transfer rules

| Rule      | Owner of the value | In the template          | generate                     | update                                         |
|-----------|--------------------|--------------------------|------------------------------|------------------------------------------------|
| `keep`    | Source             | Value of the source      | Value of the template        | Value of the template overwrites the destination |
| `require` | Destination        | `envgeneNullValue`       | `envgeneNullValue`           | Value of the destination is kept                |
| `exclude` | Nobody             | No key                   | No key                       | Destination key is not changed                 |

A `require` value blocks the build until the engineer sets it (UC-4).

### Schema selection

- There is one schema per Inventory file of the template.
- The schemas are grouped by object type: `env_definition`, paramsets, credentials, shared template variables, resource
  profiles. The type comes from the template block of the entry (`envDefinition`, `paramSets`, `credentials`,
  `sharedTemplateVariables`, `resourceProfiles`).
- Inside a type, the schema name equals the file name, as in the `env_definition` reference.
- Because of this, file names must be unique within an object type in the repository, across all levels.
- The same schemas are used by export, generate, and update. They must be available where the template is applied.

### Schema ownership

- The schema of `env_definition` is provided by the EnvGene team and is shipped with the CLI. A user can change it.
- The schemas of other files are written by the team responsible for the content of the file.
- Schemas are not written by hand. They are created by a schema creation tool (see [Dependencies](#dependencies)).

### env_definition schema

Objects follow `schemas/env-definition.schema.json`.

| Object                                                                                                                            | Rule                     | Reason                                                                     |
|-----------------------------------------------------------------------------------------------------------------------------------|--------------------------|----------------------------------------------------------------------------|
| `inventory.environmentName`                                                                                                       | `exclude`                | The name comes from the environment folder                                 |
| `inventory.tenantName`                                                                                                            | `require`                | Each environment has its own tenant                                        |
| `inventory.cloudName`, `inventory.cloudPassport`                                                                                  | `require`                | The destination can be on another cluster                                  |
| `inventory.clusterUrl`                                                                                                            | `require`                | Each cluster has its own URL                                               |
| `inventory.deployer`                                                                                                              | -                        | If set, export fails (E1)                                                  |
| `inventory.noCmdbVersion`                                                                                                         | `keep`                   | If not set, v1 is used. A v2 source switches the destination to v2.        |
| `inventory.description`, `inventory.owners`                                                                                       | `exclude`                | They describe the source                                                   |
| `inventory.config`                                                                                                                | `keep`                   | The flags are the same for all environments of the model                  |
| `envTemplate.name`                                                                                                                | `keep`                   | One Environment Template                                                   |
| `envTemplate.artifact`, `envTemplate.templateArtifact.artifact.version`                                                           | `require`                | The version is set per environment                                         |
| `envTemplate.templateArtifact`: `registry`, `repository`, `templateRepository`, `artifact.group_id`, `artifact.artifact_id`       | `keep`                   | The artifact coordinates are the same                                      |
| `envTemplate.bgNsArtifacts.origin`, `envTemplate.bgNsArtifacts.peer`                                                              | `require`                | Blue-Green versions are set per environment                                |
| `envTemplate.additionalTemplateVariables`                                                                                         | `require` for each value | The variables have no contract                                             |
| `envSpecificParamsets`, `envSpecificTechnicalParamsets`, `envSpecificE2EParamsets`, `sharedTemplateVariables`, `sharedMasterCredentialFiles` | `keep`  | Lists of file names. The destination gets the source list as a whole.      |
| `envSpecificResourceProfiles`                                                                                                     | open question            | See [Open questions](#open-questions)                                      |
| `metadata`, `security`                                                                                                            | `exclude`                | Not set by hand, per the schema                                            |
| `generatedVersions` (root level)                                                                                                  | `exclude`                | Written by EnvGene                                                         |

Excerpt of the schema:

```json
{
  "title": "env_definition transfer schema",
  "x-default-transfer": "require",
  "type": "object",
  "properties": {
    "metadata": { "x-transfer": "exclude" },
    "generatedVersions": { "x-transfer": "exclude" },
    "inventory": {
      "type": "object",
      "properties": {
        "environmentName": { "x-transfer": "exclude", "description": "Derived from the environment folder" },
        "tenantName":      { "x-transfer": "require", "description": "Tenant of the environment" },
        "noCmdbVersion":   { "x-transfer": "keep",    "description": "No-CMDB architecture version" }
      }
    },
    "envTemplate": {
      "type": "object",
      "properties": {
        "name":                 { "x-transfer": "keep" },
        "artifact":             { "x-transfer": "require", "description": "Environment Template version" },
        "envSpecificParamsets": { "x-transfer": "keep", "description": "Paramset references by namespace" }
      }
    }
  }
}
```

### Paramset schema example

```json
{
  "title": "bss-db paramset transfer schema",
  "x-default-transfer": "require",
  "type": "object",
  "properties": {
    "parameters": {
      "type": "object",
      "properties": {
        "DB_HOST": { "x-transfer": "require", "description": "Database host, per environment" },
        "DB_POOL": { "x-transfer": "keep",    "description": "Connection pool size, common to the model" }
      }
    }
  }
}
```

### Credentials

- `id`, `type`, and field names are always copied. Values follow the rules.
- Allowed rules for credential values: `require` and `exclude`. A `keep` rule on a credential value is an error (E4).
- Without a schema, credential values are `require` by default.

## Template

The template is a `kind: InventoryTemplate` document. The `spec` blocks are the same as in `ENV_INVENTORY_CONTENT`
(`envDefinition`, `paramSets`, `credentials`, `resourceProfiles`, and `sharedTemplateVariables`), but without `action`.
The planner selects the action. The template contains values after the transfer rules. It contains no rules and no
descriptions: both stay in the schemas.

```yaml
apiVersion: v1
kind: InventoryTemplate
metadata:
  name: ref-env
  source: ref-cluster/ref-env@<commit>
  generatedAt: "2026-11-25T10:00:00Z"
spec:
  envDefinition:
    content:
      inventory:
        tenantName: envgeneNullValue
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
  fromEnvironmentTemplate:
    - bss-e2e
```

| Field                     | Value                                                                  |
|---------------------------|------------------------------------------------------------------------|
| `apiVersion`              | Version of the template format, `v1`                                   |
| `metadata.name`           | Name of the template                                                   |
| `metadata.source`         | Source environment and commit                                          |
| `metadata.generatedAt`    | Creation time                                                          |
| Block                     | Object type of the entries. Used to select the schema folder.          |
| Entry `name`              | File name, as in the `env_definition` reference. Used as schema name.  |
| Entry `place`             | File level in the source: `env`, `cluster`, or `site`                  |
| Entry `content`           | File content after the transfer rules                                  |
| `fromEnvironmentTemplate` | Names of paramsets that the source takes from the Environment Template |

## Export operation

### UC-1. Create a template

```text
Actor:          owner of the source environment
Trigger:        export command of the CLI
Preconditions:
  - environments/<cluster>/<env>/Inventory/env_definition.yml of the source exists.
  - The source is a No-CMDB environment (inventory.deployer is not set).
  - The transfer schemas are available.
Main flow:
  1. Reads env_definition.yml and collects the file names from the envTemplate lists
     whose rule is not exclude. Removes duplicates.
  2. Finds each file:
     - In the repository (env, then cluster, then site): the file is copied to the template.
       The level where the file was found is written to place.
     - In the Environment Template of the source (paramsets only): only the reference
       is copied. The name is added to fromEnvironmentTemplate.
  3. Selects the schema of each file (see Schema selection) and the rule of each key
     (see Format).
  4. Writes the values to the template according to the rule. For credentials, the id,
     the type, and the field names are always written.
  5. Saves the template.
Exceptions (no template is created):
  E1. inventory.deployer is set.
  E2. A referenced file is not in the repository and not in the Environment Template.
      The message lists all missing files.
  E3. A YAML file of the source is not valid.
  E4. A credential value has the keep rule. The message lists the credential ID and the field.
Warnings (the template is created):
  W1. A file has no schema, or a key is not described by its schema. The key gets require.
Result:
  A template. The source repository does not change.
```

## Generate operation

### UC-2. Create an environment from a template

```text
Actor:          engineer who creates the destination environment
Trigger:        generate command of the CLI
Preconditions:
  - The global configuration of the destination repository exists.
  - The transfer schemas are available.
Main flow:
  1. Takes the template.
  2. The planner runs these checks before any file changes:
     - The template matches the template schema.
     - The environment <cluster>/<env> does not exist.
     - Each file referenced in env_definition is in the template, in the repository,
       or in fromEnvironmentTemplate.
     - No file with the same name exists only on another level.
  3. The planner decides for each entry:
     - The file does not exist on the place level: create it.
     - The file exists (a shared cluster or site file): skip it with a warning. The warning
       lists the keys and credential IDs from the template that the existing file does not have.
  4. Builds the plan: ENV_INVENTORY_CONTENT with the create action for each file to create.
     Skipped files are not in the plan.
  5. The ENV_INVENTORY_CONTENT logic writes the files of the plan.
  6. The log lists the envgeneNullValue keys and the skipped files.
Exceptions (steps 1-2, no files change):
  E1. The template does not match the template schema.
  E2. The environment already exists.
  E3. A referenced file is not in the template, the repository, or fromEnvironmentTemplate.
  E4. A file with the same name exists only on another level.
Result:
  A new environment. Existing repository files are not changed.
```

A file is created on its `place` level, as in the source. The paths follow the "Paths by place" table in
`docs/features/env-inventory-generation.md`.

### Examples

| #   | Case                                   | Source                                   | Destination before generate            | Planner decision                    | `ENV_INVENTORY_CONTENT` action           | Result                                                                  |
|-----|----------------------------------------|------------------------------------------|----------------------------------------|-------------------------------------|------------------------------------------|-------------------------------------------------------------------------|
| 1   | `keep` value                           | `replicas: 2`                            | No environment                         | Create with the template value      | `paramSets[]: create`                    | `replicas: 2`                                                           |
| 2   | `require` value                        | `tenantName: tenant-ref`                 | No environment                         | Create                              | `envDefinition: create`                  | `tenantName: envgeneNullValue`. The build fails until it is set (UC-4). |
| 3   | `exclude` key                          | `environmentName: ref-env`               | No environment                         | Key not in the template             | `envDefinition: create`                  | No key. The name comes from the folder.                                 |
| 4   | Key not described by the schema        | `debugMode: true`                        | No environment                         | Create, warning W1 at export        | `paramSets[]: create`                    | `debugMode: envgeneNullValue`                                           |
| 5   | Credentials                            | `dbPassword: <secret>`                   | No environment                         | Create without secrets              | `credentials[]: create`                  | `dbPassword: envgeneNullValue`. `id`, `type`, and fields as in the source. |
| 6   | Environment-level paramset             | `bss-tuning`, place `env`                | No environment                         | Create                              | `paramSets[]: create`, `place: env`      | Created in the environment folder                                       |
| 7   | Cluster-level paramset, no file        | `bss-db`, place `cluster`                | No file                                | Create on the same level            | `paramSets[]: create`, `place: cluster`  | Created in the cluster folder                                           |
| 8   | Cluster-level paramset, file exists    | `bss-db`, place `cluster`, `DB_POOL: 50` | `bss-db`, `DB_POOL: 10`                | Skip, warn                          | Not in the plan                          | No change, `DB_POOL: 10`                                                |
| 9   | Same file name only on another level   | `bss-db`, place `cluster`                | `bss-db` in `environments/parameters/` | Error E4                            | No plan                                  | No files changed                                                        |
| 10  | List of references                     | `bss: [bss-db, bss-tuning]`              | No environment                         | Copy the list                       | `envDefinition: create`                  | `bss: [bss-db, bss-tuning]`                                             |
| 11  | Paramset from the Environment Template | `bss-e2e` in `fromEnvironmentTemplate`   | -                                      | Reference only                      | Not in the plan                          | Reference in `env_definition`. `env_build` resolves it.                 |
| 12  | Environment exists                     | -                                        | `env_definition.yml` exists            | Error E2                            | No plan                                  | No files changed                                                        |

## Update operation

### UC-3. Update an environment from a template

```text
Actor:          owner of the destination environment
Trigger:        update command of the CLI
Preconditions:
  - The destination environment <cluster>/<env> exists.
  - The template was created from the source of this environment (UC-1).
  - The transfer schemas are available.
Main flow:
  1. Takes the template.
  2. The planner runs these checks before any file changes:
     - The template matches the template schema.
     - The environment <cluster>/<env> exists.
     - Each file referenced in env_definition is in the template, in the repository,
       or in fromEnvironmentTemplate.
     - No file with the same name exists only on another level.
  3. The planner compares each template entry with the current destination file (2-way):
     - The file does not exist on the place level: create it, as in UC-2.
     - The file exists on any level, including shared cluster and site files: merge it.
       Each key follows the "Key behavior" table.
     - Files of the destination that are not in the template are not changed.
  4. env_definition reference lists are replaced by the lists of the template. A file whose
     name is removed from a list stays in the repository without a reference. A warning
     lists such files.
  5. Builds the plan: ENV_INVENTORY_CONTENT with create for new files and merge for changed
     files. A merge entry holds only the keys to write. Keys that do not change are not
     in the plan.
  6. The ENV_INVENTORY_CONTENT logic writes the files of the plan.
  7. The log lists the added and overwritten keys, the new envgeneNullValue keys, and the
     files without a reference.
Exceptions (steps 1-2, no files change):
  E1. The template does not match the template schema.
  E2. The environment does not exist. Use generate.
  E3. A referenced file is not in the template, the repository, or fromEnvironmentTemplate.
  E4. A file with the same name exists only on another level.
Result:
  The destination files are updated. If no key differs from the template, the plan is
  empty and no file changes.
```

### Key behavior

`V` is the value of the template, `Vd` is another value on the destination, `null` is `envgeneNullValue`, `-` is no
key.

| #   | Rule                      | Template | Destination before | Destination after | Note                                 |
|-----|---------------------------|----------|--------------------|-------------------|--------------------------------------|
| 1   | `keep`                    | `V`      | `-`                | `V`               | Added                                |
| 2   | `keep`                    | `V`      | `V`                | `V`               | No change                            |
| 3   | `keep`                    | `V`      | `Vd`               | `V`               | Overwritten                          |
| 4   | `keep`                    | `V`      | `null`             | `V`               | Overwritten                          |
| 5   | `require`                 | `null`   | `-`                | `null`            | Added, blocks the build (UC-4)       |
| 6   | `require`                 | `null`   | `Vd`               | `Vd`              | Destination value kept               |
| 7   | `require`                 | `null`   | `null`             | `null`            | No change                            |
| 8   | `exclude`                 | `-`      | any                | no change         |                                      |
| 9   | Key not in the template   | `-`      | `Vd`               | `Vd`              | Treated as site-specific, not removed |
| 10  | Key not in the template   | `-`      | `-`                | `-`               |                                      |

Because there is no merge base, update cannot tell a key removed from the source from a key added on the destination,
or a change in the source from a change on the destination. As a result:

- A `keep` value changed on the destination is overwritten by the next update.
- A key removed from the source stays on the destination until someone removes it by hand.

### Files and references

| Object                           | Template           | Destination        | Result                                          |
|----------------------------------|--------------------|--------------------|-------------------------------------------------|
| File                             | exists             | does not exist     | Create                                          |
| File                             | exists             | exists             | Merge key by key                                |
| File name in an `env_definition` list | removed       | in the list        | Removed from the list. The file stays, warning. |
| File                             | not referenced     | exists             | Not changed                                     |

### Shared files

A paramset or a credentials file on the `cluster` or `site` level can be used by several environments. update applies
the normal key rules to such a file. A change made for one environment therefore reaches all environments that use the
file.

This is safe only if changes to shared files are backward compatible:

- A new parameter must not break environments that run an older solution version.
- A parameter that an older solution version needs must not be removed.

The same requirement already applies to shared files without this feature. Example: five environments use the solution
version 1 and the same shared paramset. Version 2 needs a change in the paramset, and only one environment is upgraded.
The other four environments must keep working with the changed paramset.

### Example

The destination was created from a template. The engineer set the `require` values. Then the source changed, and a new
template was created. Paramset `bss-tuning` is on the `env` level. Paramset `bss-db` is on the `cluster` level.

| #   | Key                                | Rule      | New template                      | Destination before update         | Destination after update                                       |
|-----|------------------------------------|-----------|-----------------------------------|-----------------------------------|----------------------------------------------------------------|
| 1   | `envTemplate.artifact`             | `require` | `envgeneNullValue`                | `bss-template:1.4.0`              | `bss-template:1.4.0`                                           |
| 2   | `inventory.description`            | `exclude` | -                                 | `Stage BSS`                       | `Stage BSS`                                                    |
| 3   | `bss-tuning.replicas`              | `keep`    | `3`                               | `2`                               | `3`                                                            |
| 4   | `bss-tuning.timeout`               | `keep`    | `30`                              | `60` (set on the destination)     | `30`                                                           |
| 5   | `bss-tuning.apiToken`              | `require` | `envgeneNullValue`                | -                                 | `envgeneNullValue`. The build is blocked (UC-4).               |
| 6   | `bss-tuning.debugMode`             | -         | - (removed from the source)       | `true`                            | `true`                                                         |
| 7   | `bss-db.DB_POOL` (`cluster` level) | `keep`    | `60`                              | `50`                              | `60`. All environments that use `bss-db` get the new value.    |
| 8   | `envSpecificParamsets.bss`         | `keep`    | `[bss-db, bss-tuning, bss-cache]` | `[bss-db, bss-tuning, bss-old]`   | `[bss-db, bss-tuning, bss-cache]`. `bss-cache` is created. `bss-old` stays without a reference, warning. |

The plan holds `merge` for rows 3, 4, 5, 7, and 8, and `create` for `bss-cache`. Rows 1, 2, and 6 are not in the plan.

## Changes to env_inventory_generation

Today, `ENV_INVENTORY_CONTENT` supports only `create_or_replace` and `delete`
(`scripts/inventory/env_inventory_generation.py`, `Action` enum).

- New `create` action in all `ENV_INVENTORY_CONTENT` blocks (`envDefinition`, `paramSets`, `credentials`,
  `resourceProfiles`, and `sharedTemplateVariables`). It creates the file. If a file already exists at the target path,
  the validation fails and no file changes. `content` is mandatory, as for `create_or_replace`.
- New `merge` action in the same blocks. It writes the keys from `content` to an existing file. Other keys of the file
  do not change. A map or list value in `content` replaces the whole value in the file. If the file does not exist, the
  validation fails. The action is needed because `create_or_replace` overwrites the whole file and would erase the
  `require` values set on the destination.
- The step accepts the plan from the planner as an internal input. The size limit of a pipeline parameter does not apply
  to the plan.
- `sharedTemplateVariables` files are written to `configurations/`, as the documentation says. The code currently writes
  them to `shared_template_variables/`, which is not in the search paths.

Existing calls with `ENV_INVENTORY_CONTENT` work without changes.

## Build check

### UC-4. Block the build of an environment with unset values

```text
Actor:          env_build and generate_effective_set steps
Trigger:        environment build (ENV_BUILDER=true, GENERATE_EFFECTIVE_SET=true)
Current behavior:
  generate_effective_set and cmdb_import fail if envgeneNullValue remains in parameters
  or credentials. env_definition fields are not checked: the environment is built with
  the tenant "envgeneNullValue".
New behavior:
  1. env_build checks env_definition.yml for envgeneNullValue.
  2. If values are found, the step fails and lists the fields.
  3. The parameter and credential check in generate_effective_set does not change.
```

## Non-functional requirements

| ID    | Attribute              | Condition                                      | Acceptance criterion                                                                         |
|-------|------------------------|------------------------------------------------|----------------------------------------------------------------------------------------------|
| NFR-1 | Repeated run           | generate for an existing environment           | No files changed (E2)                                                                        |
| NFR-2 | Atomicity              | Any check of UC-1, UC-2, or UC-3 fails         | No file changed, no template created                                                         |
| NFR-3 | Security               | export, update                                 | No credential values in the template or the log. No SOPS key needed for export.              |
| NFR-4 | Backward compatibility | Existing `ENV_INVENTORY_CONTENT` calls         | `env_inventory_generation` regression tests pass without changes                             |
| NFR-5 | Idempotent update      | Repeated update with the same template         | Empty plan, no files changed                                                                 |
| NFR-6 | Destination data       | update                                         | `require` values, `exclude` keys, and keys that are not in the template are not changed      |

## Dependencies

- **Removal of files without a reference.** update and generate never delete files. Files without a reference are
  found and removed by a separate repository-wide check, with confirmation by a person. An EnvGene checks CLI that
  includes such a check exists in an alpha version.
- **Schema creation tool.** A skill or a CLI that reads a source environment, creates the transfer schemas with
  `require` as the default, and lets a person change the rules. It also needs a description of the schema rules
  (`x-transfer`, default rule resolution).

## Open questions

1. **Integration.** Where does the CLI run: in the Instance pipeline (with a pipeline parameter such as
   `ENV_INVENTORY_TEMPLATE`), in GSF, or in another process? Who starts it? The expected frequency is daily.
2. **Template location.** Is the template stored with the EnvGene repository or delivered as a separate artifact?
3. **Schema location.** Where are the transfer schemas stored, and how are they linked to the template and delivered to
   the destination?
4. **Schema selection.** Is the file name (unique within an object type in the repository) enough to select a schema,
   or is another link between template entries and schemas needed?
5. **Default rule.** Is the default for nested attributes set with a separate field (`x-default-transfer`) or with the
   `x-transfer` of the parent object?
6. **Values and descriptions on the destination.** How does the engineer get the descriptions of the `require` values
   and provide the values? Options: a context file that the CLI creates on the first run and reads on the next run (also
   usable in an automated pipeline), or `envgeneNullValue` in the repository that the engineer edits.
7. **Warning on overwrite.** Is a warning needed when a `keep` value overwrites another destination value (key behavior,
   row 3)?
8. **`envSpecificResourceProfiles`.** Are Resource Profile Overrides copied (`keep`) or not (`exclude`)?
9. **`env_definition` schema rules.** Confirm the rules for `inventory.cloudPassport` (`require` or `keep`),
   `inventory.clusterUrl` (`require` or `exclude` with the value from a Cloud Passport macro), `inventory.config`
   (`keep` or `exclude`), and `envTemplate.additionalTemplateVariables` (`require` for each value, or `keep` by default
   with a site marker variable).
10. **Object versions.** When are versions of template objects introduced?
11. **CLI interface.** Command names, options, and the location of the output files.
