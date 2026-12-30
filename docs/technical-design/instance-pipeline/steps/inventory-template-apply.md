# `inventory_template_apply`

- [`inventory_template_apply`](#inventory_template_apply)
  - [Description](#description)
  - [Input parameters](#input-parameters)
  - [Repository inputs](#repository-inputs)
  - [Processing flow](#processing-flow)
  - [Result](#result)
  - [Error handling](#error-handling)
  - [Example](#example)
  - [Related documentation](#related-documentation)

> [!NOTE]
> TO BE IMPLEMENTED. NOT IMPLEMENTED YET. This page is the design of the step.

## Description

The `inventory_template_apply` step creates or updates the
[Environment Inventory](/docs/envgene-configs.md#env_definitionyml) of the environment and the objects it references
from an [Inventory Template](/docs/glossary.md) in the Environment Template artifact. The step writes
`environments/<cluster-name>/<env-name>/Inventory/env_definition.yml` and records in it the artifact version that the
Inventory was generated from. For the concept, see
[Inventory Template](/docs/analysis/inventory-template.md).

- **Runs when**: pipeline parameter `INVENTORY_TEMPLATE_NAME` is set. Otherwise the Instance pipeline skips the step.
- **Used by**:
  - [`set_template_version`](/docs/technical-design/instance-pipeline/steps/set-template-version.md) keeps the
    `envTemplate.artifact` that this step leaves.
  - [`env_build`](/docs/technical-design/instance-pipeline/steps/env-build.md) builds the environment from the
    generated Inventory and fails while `env_definition.yml` contains `envgeneNullValue`.

## Input parameters

| Parameter                                                                            | Source   | Required                            | Default | Values / format             | Effect                                                                 |
| ------------------------------------------------------------------------------------ | -------- | ----------------------------------- | ------- | --------------------------- | ---------------------------------------------------------------------- |
| [`INVENTORY_TEMPLATE_NAME`](/docs/instance-pipeline-parameters.md#inventory_template_name) | Pipeline | No                                  | None    | Name of the Inventory Template, for example `bss-business` | The step runs only when set. Selects the template in the artifact |
| [`ENV_TEMPLATE_VERSION`](/docs/instance-pipeline-parameters.md#env_template_version) | Pipeline | Yes, with `INVENTORY_TEMPLATE_NAME` | None    | `<application>:<version>`   | Selects the Environment Template artifact to download; the version to record |
| [`ENV_NAMES`](/docs/instance-pipeline-parameters.md#env_names)                       | Pipeline | Yes, with `INVENTORY_TEMPLATE_NAME` | None    | `<cluster-name>/<env-name>` | Selects the environment directory and the Inventory values file        |

## Repository inputs

| File                                                                      | Object                                                                   | What the step uses                                                                                 |
| ------------------------------------------------------------------------- | ------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------- |
| `configuration/artifact_definitions/<application>.yml`                     | [Artifact Definition](/docs/envgene-objects.md#artifact-definition)      | Registry and coordinates of the application `<application>` from `ENV_TEMPLATE_VERSION`            |
| `templates/inventory_templates/<name>/<name>.yml` in the Environment Template artifact | Inventory Template                                          | The whole template                                                                                 |
| `templates/inventory_templates/<name>/values/<env-name>.yml` in the Environment Template artifact | Inventory values                                    | The values of the environment. Only when the file exists                                           |
| `environments/<cluster-name>/<env-name>/Inventory/env_definition.yml`      | [Environment Inventory](/docs/envgene-configs.md#env_definitionyml)      | The current content. Only when the file exists                                                     |
| Files of the objects the template lists, at the levels `env`, `cluster` and `site` | ParameterSet, Shared Credentials File, Shared Template Variable File | The current content. Only when the file exists                                                     |

## Processing flow

1. **Validate parameters**

   1. When `ENV_TEMPLATE_VERSION` is not set, the step fails (1a). Otherwise the step goes on.
   2. When `ENV_TEMPLATE_VERSION` is not in the form `<application>:<version>`, the step fails (1b). Otherwise the
      step goes on.

2. **Download the Environment Template artifact**

   1. The step reads Artifact Definition `configuration/artifact_definitions/<application>.yml`, where
      `<application>` is the part of `ENV_TEMPLATE_VERSION` before `:`.
   2. The step downloads and unpacks the Environment Template artifact `ENV_TEMPLATE_VERSION`. The step takes the
      artifact from the parameter, not from Environment Inventory `envTemplate.artifact`: a new environment has no
      `env_definition.yml`.

3. **Select the Inventory Template and the Inventory values**

   1. The step selects file `templates/inventory_templates/<name>/<name>.yml` from the artifact, where `<name>` is
      `INVENTORY_TEMPLATE_NAME`. When the file is absent, the step fails (3a).
   2. When the artifact has `templates/inventory_templates/<name>/values/<env-name>.yml`, the step selects it as the
      **Inventory values** of the environment. Otherwise the step generates the Inventory without Inventory values.

4. **Generate the Environment Inventory**

   1. The step runs [Inventory Template CLI](/supplementary-tools/inventory-template/README.md) command
      `generate-env` on `environments/<cluster-name>/<env-name>/` with the selected template and Inventory values.
   2. The step validates the template, the Inventory values and the target files before it writes. When a check
      fails, the step fails (4a).
   3. When `env_definition.yml` is absent, the step creates the Environment Inventory and the objects it references.
      Otherwise the step merges the template into the existing files. Creation and update are the same run.
   4. For each object in the template, the step writes the file at the level the template gives: `env` in
      `environments/<cluster-name>/<env-name>/Inventory/`, `cluster` in `environments/<cluster-name>/`, `site` in
      `environments/`.
   5. When an object file of the level `cluster` or `site` already exists and the environment is new, the step does
      not change it.
   6. The step writes the report of `generate-env` to the job log: created and changed files, values from Inventory
      values, values not applied with the reason, and parameters left as `envgeneNullValue`.

   How a parameter in an existing file is updated:

   | Rule of the parameter in the template | Value in the environment     | After the step                       |
   | ------------------------------------- | ---------------------------- | ------------------------------------ |
   | `keep`                                | Any                          | The value of the template            |
   | `require`                             | Absent or `envgeneNullValue` | The value from Inventory values, otherwise `envgeneNullValue` |
   | `require`                             | Set                          | The value of the environment         |
   | Not in the template                   | Any                          | The value of the environment         |

5. **Record the template version**

   1. The step reads Environment Inventory `envTemplate.artifact` after block 4, that is after the Inventory values
      are applied.
   2. When `envTemplate.artifact` is absent or `envgeneNullValue`, the step sets it to `ENV_TEMPLATE_VERSION`.
      Otherwise the step does not change it.
   3. The step sets `generatedVersions.generateInventoryLatestVersion` to `ENV_TEMPLATE_VERSION`.
   4. The step replaces file `environments/<cluster-name>/<env-name>/Inventory/env_definition.yml`.

   | `envTemplate.artifact` before block 5 | `envTemplate.artifact` after | `generatedVersions.generateInventoryLatestVersion` |
   | ------------------------------------- | ---------------------------- | -------------------------------------------------- |
   | Absent or `envgeneNullValue`          | `ENV_TEMPLATE_VERSION`       | `ENV_TEMPLATE_VERSION`                             |
   | Set                                   | Not changed                  | `ENV_TEMPLATE_VERSION`                             |

## Result

1. File `environments/<cluster-name>/<env-name>/Inventory/env_definition.yml` contains the Environment Inventory of
   the template, with `envTemplate.artifact` set and `generatedVersions.generateInventoryLatestVersion` equal to
   `ENV_TEMPLATE_VERSION`.
2. The ParameterSets, Shared Credentials Files and Shared Template Variable Files that the template lists exist at
   their levels. A new file is created; an existing file of the environment is merged.
3. Parameters without a value are `envgeneNullValue`, with the description of the parameter as a comment above them.

The files are committed by [`git_commit`](/docs/technical-design/instance-pipeline/flow.md#117-step-git_commit) only
when all later steps succeed. A repeated run with the same artifact and the same Inventory values changes no file.

## Error handling

The step writes to the repository only in blocks 4 and 5. A failure in blocks 1 to 3, or a failed check in block 4,
leaves the repository unchanged.

**1a.** The step fails when `INVENTORY_TEMPLATE_NAME` is set and `ENV_TEMPLATE_VERSION` is not set.

**1b.** The step fails when `ENV_TEMPLATE_VERSION` is not in the form `<application>:<version>`.

**2a.** The step fails when Artifact Definition `configuration/artifact_definitions/<application>.yml` is missing.

**2b.** The step fails when the artifact `ENV_TEMPLATE_VERSION` cannot be found or downloaded.

**3a.** The step fails when the artifact has no `templates/inventory_templates/<name>/<name>.yml`.

**4a.** The step fails when `generate-env` reports an error. The job log lists all errors together. The errors are:

- the template does not match the Inventory Template format;
- the Inventory values file does not match the format, or its `metadata.env` or `metadata.template` does not match the
  environment or the template;
- the Inventory values contain a `credentials` block;
- a referenced object is missing both in the template and in the repository;
- an object exists in the environment only at another level;
- a ParameterSet does not match the ParameterSet format;
- the step must merge into a credentials file encrypted with SOPS.

The step logs a warning and continues in these cases:

- a value in Inventory values is not applied: its parameter is not `require` in the template, or its path or object is
  not in the template;
- the environment has a namespace in `envSpecificParamsets` that the template does not have.

## Example

Input:

- Inventory Template [`bss-business.yml`](/docs/samples/inventory-template/template-repo/templates/inventory_templates/bss-business/bss-business.yml)
- Inventory values [`values/new-env.yml`](/docs/samples/inventory-template/template-repo/templates/inventory_templates/bss-business/values/new-env.yml)
- Parameters: `INVENTORY_TEMPLATE_NAME: bss-business`, `ENV_TEMPLATE_VERSION: bss-template:25.2.0`,
  `ENV_NAMES: target-cluster/new-env`. The environment does not exist.

Run:

1. The parameters are valid.
2. The step downloads artifact `bss-template:25.2.0`.
3. The step selects `bss-business/bss-business.yml` and `bss-business/values/new-env.yml`.
4. The step creates the Environment Inventory and four objects: `bss-db` at level `cluster`, `bss-tuning` and
   `bss-creds` at level `env`, `site-vars` at level `site`.
5. Inventory values set `envTemplate.artifact` to `bss-template:25.2.0`, so the step does not change it and sets
   `generatedVersions.generateInventoryLatestVersion` to `bss-template:25.2.0`.

Output: the files under
[`target/environments/`](/docs/samples/inventory-template/target/environments/target-cluster/new-env/Inventory/env_definition.yml).
The sample is produced by `generate-env`, so its `env_definition.yml` has no `generatedVersions`. From
[`env_definition.yml`](/docs/samples/inventory-template/target/environments/target-cluster/new-env/Inventory/env_definition.yml):

```yaml
envTemplate:
  # Name of the template in the Environment Template artifact
  name: "bss-template"
  # Template artifact in application:version notation
  artifact: "bss-template:25.2.0"
```

## Related documentation

- [Inventory Template design](/docs/analysis/inventory-template.md#instance-pipeline-apply-the-inventory-template)
- [How to create and update an environment from an Inventory Template](/docs/how-to/create-and-update-environment-from-inventory-template.md)
- [Inventory Template CLI](/supplementary-tools/inventory-template/README.md)
- [Flow: step `inventory_template_apply`](/docs/technical-design/instance-pipeline/flow.md#17-step-inventory_template_apply-to-be-implemented-not-implemented-yet)
- [`set_template_version`](/docs/technical-design/instance-pipeline/steps/set-template-version.md)
