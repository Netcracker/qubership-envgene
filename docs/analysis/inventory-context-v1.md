# Inventory context: values of the target environment for generate-env (v1)

- [Overview](#overview)
  - [Problem](#problem)
  - [Goal](#goal)
  - [Scope](#scope)
  - [Constraints](#constraints)
- [Solution architecture](#solution-architecture)
- [Objects](#objects)
  - [Object diagram](#object-diagram)
  - [Inventory context (new object)](#inventory-context-new-object)
- [Processing rules](#processing-rules)
  - [Value of a parameter](#value-of-a-parameter)
  - [Shared Inventory objects](#shared-inventory-objects)
  - [Shared Credentials File](#shared-credentials-file)
  - [Edge cases](#edge-cases)
- [Processes](#processes)
  - [init-context](#init-context)
  - [generate-env with a context](#generate-env-with-a-context)
  - [Errors and warnings](#errors-and-warnings)
- [Use cases](#use-cases)
- [Examples](#examples)
- [Non-functional requirements](#non-functional-requirements)
- [Changes to the HLD and the CLI](#changes-to-the-hld-and-the-cli)
- [Open questions](#open-questions)

## Overview

This document extends the HLD [Inventory template (v3)](inventory-template-v3.md). Terms, export rules, and processes
of that HLD apply here without change.

### Problem

After `generate-env`, every `require` parameter of the target environment is `envgeneNullValue`. The engineer finds
these parameters in several files and sets the values by hand. The descriptions of the parameters are only comments in
these files. For many target environments this is slow and error-prone.

### Goal

- Give the engineer one place to set the values of a target environment before `generate-env`: the **Inventory
  context**.
- Generate the context from the export schemas, with a description of each parameter, so that it is not written by hand.
- Apply the values of the context in `generate-env` without overwriting values already set in the target environment.

### Scope

| Item                   | Type of change                               |
| ---------------------- | -------------------------------------------- |
| Inventory context      | New                                          |
| Inventory Template CLI | New command `init-context`                   |
| Inventory Template CLI | Change: option `--context` of `generate-env` |

### Constraints

1. The context contains no credential values. Shared Credentials Files have no context.
2. A context value is applied only to a `require` parameter that has no value in the target environment.
3. The context does not contain rules. The rules come from the export schemas when `generate-env` runs.
4. One context folder belongs to one target environment. The CLI does not check this binding.
5. `envgeneNullValue` in the context means that the value is not set. Any other value, including an empty string, is a
   value.

## Solution architecture

| Component           | Status  | Input                                                                                         | Output                                                        |
| ------------------- | ------- | --------------------------------------------------------------------------------------------- | ------------------------------------------------------------- |
| CLI: `init-context` | New     | Export schema folder, context folder if it exists                                             | Context folder of the target environment                      |
| CLI: `generate-env` | Changed | Inventory template, export schema folder, context folder, Inventory of the target environment | Created and updated Inventory files of the target environment |

```mermaid
%%{init: {"flowchart": {"curve": "linear"}}}%%
flowchart TB
    Src["Inventory of the source environment"] -->|init-schemas| Sch["Export schema folder"]
    Sch -->|generate-inventory-template| Tpl["Inventory template"]
    Sch -->|init-context| Ctx["Context folder of the target environment"]
    Eng(["Engineer"]) -.->|sets values| Ctx
    Tpl --> Gen["generate-env --context"]
    Sch --> Gen
    Ctx --> Gen
    Gen -->|create / merge| Tgt["Inventory of the target environment"]
```

- `init-context` reads only the export schemas. It does not need the source environment, the template, or the target
  environment.
- The context folder is outside `environments/` of the Instance repository, so the build does not read it.
- Without `--context`, `generate-env` works as described in the HLD v3.

## Objects

### Object diagram

```mermaid
%%{init: {"class": {"curve": "linear"}}}%%
classDiagram
    direction LR
    class ExportSchema {
        objectType
        name
        x-export-rule: keep | require | exclude
    }
    class InventoryContext {
        objectType
        name
        values
    }
    class InventoryObject {
        <<existing>>
    }
    ExportSchema "1" --> "0..1" InventoryContext : structure and descriptions
    InventoryContext "0..1" --> "1" InventoryObject : values of the target environment
```

### Inventory context (new object)

The values of one target environment for the Inventory objects that have an export schema. The context folder has the
same layout as the export schema folder: one file per object, the subfolder sets the object type, and the filename sets
the object name. The folder has no `credentials/` subfolder.

| File                                   | Inventory object                  |
| -------------------------------------- | --------------------------------- |
| `env_definition.yml`                   | Environment Inventory             |
| `parameters/<name>.yml`                | Environment Specific ParameterSet |
| `resource_profiles/<name>.yml`         | Resource Profile Override         |
| `shared_template_variables/<name>.yml` | Shared Template Variable File     |

| Attribute             | Type   | Mandatory | Description                                                 |
| --------------------- | ------ | --------- | ----------------------------------------------------------- |
| `apiVersion`          | string | Yes       | `v1`                                                        |
| `kind`                | string | Yes       | `InventoryContext`                                          |
| `metadata.objectType` | string | Yes       | Object type, as in the export schema                        |
| `metadata.name`       | string | Yes       | Object name. Equals the filename                            |
| `spec`                | object | Yes       | Structure of the object from the export schema, with values |

Content of `spec`:

| Element     | Rule                                                                                           |
| ----------- | ---------------------------------------------------------------------------------------------- |
| Parameters  | All parameters of the export schema, whatever their rule                                       |
| Value       | Any YAML value. `init-context` writes `envgeneNullValue`                                       |
| Description | A comment above the parameter, from the description in the export schema. Empty is not written |
| List        | As in the export schema                                                                        |

The context contains all parameters of the schema, not only `require`, so that a change of a rule in the schema does
not require a new context.

Example: the context of `bss-tuning` for the export schema from the HLD v3, after the engineer set `apiUrl`.

```yaml
apiVersion: v1
kind: InventoryContext
metadata:
  objectType: ParameterSet
  name: bss-tuning
spec:
  parameters:
    # Number of replicas, common to the model
    replicas: envgeneNullValue
    timeout: envgeneNullValue
    # Public API URL of the environment
    apiUrl: https://bss.prod.onsite.local/api
```

## Processing rules

### Value of a parameter

`generate-env` first takes the value from the template by the rules of the HLD v3, then applies the context. `C` is
a value in the context other than `N`, `Vt` is a value in the target environment, `N` is `envgeneNullValue`, and `absent` means the
parameter does not exist.

| Rule      | Environment before | Context | After                   | Comment                                                              |
| --------- | ------------------ | ------- | ----------------------- | -------------------------------------------------------------------- |
| `require` | absent or `N`      | `C`     | `C`                     | Set from the context                                                 |
| `require` | absent or `N`      | `N`     | `N`                     | Listed in the log, the build is blocked                              |
| `require` | `Vt`               | Any     | `Vt`                    | The value of the environment wins. If `C` differs from `Vt`, warning |
| `keep`    | Any                | `C`     | Value from the template | Context not applied, warning                                         |
| `exclude` | Any                | `C`     | No change               | Context not applied, warning                                         |
| Any       | Any                | `N`     | As without a context    | No warning                                                           |

### Shared Inventory objects

The context of the target environment contains the shared objects (levels `cluster` and `site`) that the environment
references, because they have export schemas.

| Case                                      | Behavior                                                                                               |
| ----------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| New environment, the shared object exists | Not changed, as in the HLD v3. Context values are not applied, warning                                 |
| The shared object does not exist          | Created with the values of the context. Other environments that use the object later get these values  |
| Existing environment                      | By the table in [Value of a parameter](#value-of-a-parameter): only parameters without a value are set |

### Shared Credentials File

| Command        | Rule                                                                                          |
| -------------- | --------------------------------------------------------------------------------------------- |
| `init-context` | Does not create a context for Shared Credentials Files                                        |
| `generate-env` | A context folder with a `credentials/` subfolder is an error                                  |
| `generate-env` | `data` values of credentials are processed as in the HLD v3. The context does not change them |

### Edge cases

| Case                                                                           | Behavior                                                                                                                                      |
| ------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------- |
| A parameter changed from `keep` to `require` after the context was filled      | The context already contains the parameter. Its value is applied if the environment has no value; otherwise the value of the environment wins |
| A parameter changed from `require` to `keep`                                   | The context value is not applied, warning                                                                                                     |
| A new parameter in the schema, the context was created before                  | The parameter is not in the context and gets `N`. A repeated `init-context` adds it                                                           |
| A parameter was removed from the schema, or its name in the context has a typo | Path not in the schema: not applied, warning                                                                                                  |
| A context file for an object that has no schema                                | Not applied, warning                                                                                                                          |
| A context file for an object that the template does not contain                | Not applied, warning                                                                                                                          |

## Processes

### init-context

| Item       | Value                                |
| ---------- | ------------------------------------ |
| Started by | Engineer of the target environment   |
| Input      | Export schema folder, context folder |
| Output     | Context files, log                   |

1. Reads the export schemas, except the schemas of Shared Credentials Files.
2. For an object without a context file, creates the file: all parameters of the schema with `envgeneNullValue` and
   descriptions.
3. Adds only the missing parameters to an existing context file. Values and comments set before do not change.
4. Logs the created files, the added parameters, and the parameters of the context that are not in the schema.

### generate-env with a context

The option `--context <folder>` is optional. The steps of the HLD v3 change as follows:

1. Checks the context together with the template, before the first write (see [Errors and warnings](#errors-and-warnings)).
2. When it creates or merges an object, sets the values of the context by the table in
   [Value of a parameter](#value-of-a-parameter).
3. Adds to the log the parameters set from the context and the context values that were not applied, with the reason.

### Errors and warnings

All checks run before the first write, as in the HLD v3.

**Errors:**

| Command                        | Condition                                                   |
| ------------------------------ | ----------------------------------------------------------- |
| `init-context`, `generate-env` | A context file is invalid YAML or does not match the format |
| `init-context`, `generate-env` | `metadata.name` differs from the filename                   |
| `generate-env`                 | The context folder contains `credentials/`                  |

**Warnings:**

| Command                        | Condition                                                                 |
| ------------------------------ | ------------------------------------------------------------------------- |
| `init-context`, `generate-env` | A path in the context is not in the schema                                |
| `generate-env`                 | A context file for an object without a schema or without a template entry |
| `generate-env`                 | A context value for a `keep` or `exclude` parameter                       |
| `generate-env`                 | A context value differs from the value already set in the environment     |
| `generate-env`                 | New environment: a context value for a shared object that exists          |

## Use cases

**UC-1. Create an environment with a context.**

- Actor: engineer of the target environment.
- Precondition: the export schemas and the template exist. The target environment does not exist.
- Main flow:
  1. The engineer runs `init-context` with a new context folder.
  2. The engineer sets the values in the context files.
  3. The engineer runs `generate-env --context`.
  4. The engineer checks the log, sets the credential values in the Instance repository, and commits.
- Result: the `require` parameters have the values of the context. The parameters left as `N` are listed in the log.
- Alternative: a value was left as `N`. The build is blocked until the engineer sets it in the environment or in the
  context and runs `generate-env --context` again.

**UC-2. Update an environment after a new `require` parameter appears.**

- Precondition: the environment exists, the schema has a new `require` parameter.
- Main flow:
  1. The engineer runs `init-context` with the existing context folder. The new parameter is added, the other values do
     not change.
  2. The engineer sets the value of the new parameter.
  3. The engineer runs `generate-env --context`.
- Result: the new parameter gets the value of the context. Values already set in the environment do not change.

**UC-3. Change a value of an existing environment.**

- Main flow: the engineer changes the value in the Inventory of the environment and commits.
- Result: the value of the environment wins on every following `generate-env --context`. The context is not changed.

## Examples

The source environment, the schemas, and the template are the examples from the HLD v3. The target environment is
`onsite-cluster/bss-prod`. `site-vars` has no schema, so it has no context file.

```text
contexts/bss-prod/              # context folder, created by init-context
  env_definition.yml
  parameters/bss-db.yml         # shared object (cluster)
  parameters/bss-tuning.yml
```

The engineer set `tenantName`, `cloudName`, `artifact` in `env_definition.yml`, `apiUrl` and `replicas: 5` in
`bss-tuning.yml`, and `DB_HOST` in `bss-db.yml`. The target repository has a shared `bss-db` with
`DB_HOST: db.onsite.local`.

| Parameter                             | Result                | Reason                                     |
| ------------------------------------- | --------------------- | ------------------------------------------ |
| `tenantName`, `cloudName`, `artifact` | Values of the context | `require`, no value in the environment     |
| `bss-tuning.apiUrl`                   | Value of the context  | `require`                                  |
| `bss-tuning.replicas`                 | 2                     | `keep`: value from the template, warning   |
| `bss-db.DB_HOST`                      | `db.onsite.local`     | Shared object exists, not changed, warning |
| `bss-creds`                           | `envgeneNullValue`    | Credentials have no context                |
| `site-vars.SITE_DOMAIN`               | `envgeneNullValue`    | No schema, no context                      |

A repeated `generate-env --context` with the same context changes nothing.

## Non-functional requirements

| ID    | Requirement                       | Acceptance criterion                                                                      |
| ----- | --------------------------------- | ----------------------------------------------------------------------------------------- |
| NFR-1 | Check before write                | On a context error, no file is created or changed. All errors are reported                |
| NFR-2 | Security                          | The context and the log contain no credential values                                      |
| NFR-3 | Repeated `init-context`           | Only new objects and parameters are added. Values and comments do not change              |
| NFR-4 | Repeated `generate-env --context` | With the same template, schemas, and context, files do not change                         |
| NFR-5 | Environment values are preserved  | A value set in the environment is not changed by the context                              |
| NFR-6 | Observability                     | The log lists the values set from the context and the values not applied, with the reason |

## Changes to the HLD and the CLI

When this document is merged into the HLD v3:

| HLD section                 | Change                                                                                           |
| --------------------------- | ------------------------------------------------------------------------------------------------ |
| Scope                       | Add the Inventory context and `init-context`                                                     |
| Solution architecture       | Add `init-context`, the input `--context` of `generate-env`, the diagram                         |
| Objects                     | Add the Inventory context                                                                        |
| Processing rules            | Add [Value of a parameter](#value-of-a-parameter) after Update parameters (existing environment) |
| Processes                   | Add `init-context`, update `generate-env`                                                        |
| Errors and warnings         | Add the context checks                                                                           |
| Non-functional requirements | Add NFR-3 and NFR-6 of this document, extend NFR-1, NFR-4, NFR-5                                 |

Changes to the CLI:

| Module                     | Change                                                                             |
| -------------------------- | ---------------------------------------------------------------------------------- |
| Command line               | New command `init-context`, new option `--context` of `generate-env`               |
| Context generation         | New: build context files from the export schemas, add missing parameters           |
| Context reading and checks | New: format, `metadata.name`, `credentials/`, paths against the schemas            |
| `generate-env` planning    | Apply context values by the table in [Value of a parameter](#value-of-a-parameter) |
| Log                        | Values set from the context, values not applied with the reason                    |

## Open questions

| #   | Question                                                                         | Impact on implementation                               |
| --- | -------------------------------------------------------------------------------- | ------------------------------------------------------ |
| 1   | `init-context` as a separate command or as part of `generate-inventory-template` | Command line, when the context is created              |
| 2   | A path in the context that is not in the schema: warning or error                | Checks of `generate-env`                               |
| 3   | Whether a context value is applied to an `exclude` parameter                     | Table in [Value of a parameter](#value-of-a-parameter) |
| 4   | Whether the context must name its target environment and the CLI must check it   | Format of the context                                  |
| 5   | Where the context folders are stored (CLI workspace, separate repository)        | Input of `generate-env`                                |
