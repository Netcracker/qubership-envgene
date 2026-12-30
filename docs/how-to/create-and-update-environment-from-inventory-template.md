# How to Create and Update an Environment from an Inventory Template

- [How to Create and Update an Environment from an Inventory Template](#how-to-create-and-update-an-environment-from-an-inventory-template)
  - [Description](#description)
  - [Prerequisites](#prerequisites)
  - [Create the Inventory Template](#create-the-inventory-template)
    - [1. Clone the repositories](#1-clone-the-repositories)
    - [2. Generate the export schemas](#2-generate-the-export-schemas)
    - [3. Set the export rules](#3-set-the-export-rules)
    - [4. Generate the Inventory Template](#4-generate-the-inventory-template)
    - [5. Optional: prepare Inventory values](#5-optional-prepare-inventory-values)
    - [6. Commit the template folder](#6-commit-the-template-folder)
  - [Create the environment](#create-the-environment)
    - [7. Run the Instance pipeline](#7-run-the-instance-pipeline)
    - [8. Fill in the remaining values](#8-fill-in-the-remaining-values)
  - [Update the template and the environment](#update-the-template-and-the-environment)
  - [Results](#results)
  - [Related documentation](#related-documentation)

## Description

This guide shows how to create an Inventory Template from a reference environment and how to create or update an
environment from the template. You create the export schemas and the Inventory Template with the
[Inventory Template CLI](/supplementary-tools/inventory-template/README.md). The Instance pipeline creates the
environment from the template.

The example takes the reference environment `ref-cluster/ref-env`, creates the template `bss-business`, and creates
the environment `target-cluster/new-env`. The same files are in the
[Inventory Template CLI sample](/docs/samples/inventory-template/).

## Prerequisites

1. An Instance repository with the reference environment: a working
   [Environment Inventory](/docs/envgene-configs.md#env_definitionyml) that new environments must repeat.
2. The template repository of the solution.
3. Python 3.12 with `ruamel.yaml` and `jsonschema`. Run the CLI commands from `supplementary-tools/inventory-template/`.
4. A name for the template. Name it after what it delivers, for example `bss-business` or `oss-platform`: lowercase
   Latin letters, digits and single hyphens, without the name of the reference environment and without a version.
   Environments refer to the template by this name.

## Create the Inventory Template

### 1. Clone the repositories

Clone two repositories:

- the Instance repository of the reference environment, the environment you generate the template from;
- the template repository, where the templates are stored.

In the steps below `<instance-repo>` and `<template-repo>` are their local paths.

### 2. Generate the export schemas

Export schemas set the export rules: which parameters of the reference environment go to new environments with their
values, which ones each environment sets for itself, and which ones are not transferred. There is one schema per
Inventory object.

```sh
python3 -m inventory_template init-schemas \
  --env <instance-repo>/environments/ref-cluster/ref-env \
  --template-repo <template-repo> \
  --name bss-business
```

The command creates `<template-repo>/templates/inventory_templates/bss-business/schemas/`. Parameters get the rule
`require`: no value of the reference environment goes to a new environment until you allow it. The schema of
`env_definition.yml` and service fields, such as the name of a ParameterSet, come with their own rules.

### 3. Set the export rules

Skip this step if every parameter is set per environment.

Open the schemas and change the rule where the default does not fit: `keep` transfers the value of the reference
environment, `exclude` does not transfer the parameter. In `_description`, explain the parameters that the engineer of
a new environment sets: the description becomes a comment next to the parameter. See
[Rules](/supplementary-tools/inventory-template/README.md#rules) and `schemas/README.md`.

### 4. Generate the Inventory Template

The Inventory Template is the Inventory of the reference environment after the export rules: `keep` parameters with
their values, `require` parameters with `envgeneNullValue`, without `exclude` parameters.

```sh
python3 -m inventory_template generate-inventory-template \
  --env <instance-repo>/environments/ref-cluster/ref-env \
  --template-repo <template-repo> \
  --name bss-business
```

The command writes `bss-business/bss-business.yml`. If you change the rules, run it again: it rewrites the template
by the schemas.

### 5. Optional: prepare Inventory values

Inventory values are the values of one target environment, prepared in advance. Skip this step if the values are not
known yet: the engineer sets them in the environment after it is created.

```sh
python3 -m inventory_template init-values \
  --template-repo <template-repo> \
  --name bss-business \
  --target-env new-env
```

The command writes `bss-business/values/new-env.yml` with the `require` parameters of the template and their
descriptions. Replace `envgeneNullValue` with the values you know. Credential values are not set here.

### 6. Commit the template folder

Commit `templates/inventory_templates/bss-business/` to the template repository through a merge request. The Template
pipeline builds the Environment Template artifact with the template and the Inventory values in it; the export
schemas stay in the repository. Note the version of the artifact: you pass it to the Instance pipeline.

## Create the environment

### 7. Run the Instance pipeline

Run the Instance pipeline of the target Instance repository with:

| Parameter                                                                              | Value                                                          |
| -------------------------------------------------------------------------------------- | -------------------------------------------------------------- |
| [`ENV_NAMES`](/docs/instance-pipeline-parameters.md#env_names)                         | `target-cluster/new-env`                                       |
| [`ENV_TEMPLATE_VERSION`](/docs/instance-pipeline-parameters.md#env_template_version)   | The Environment Template artifact, for example `bss-template:25.2.0` |
| [`INVENTORY_TEMPLATE_NAME`](/docs/instance-pipeline-parameters.md#inventory_template_name) | `bss-business`                                             |

The pipeline creates the Environment Inventory and the objects it references from the template, and takes the values
from `values/new-env.yml` if the artifact has it. In `env_definition.yml` it sets `envTemplate.artifact` and records
the version in `generatedVersions.generateInventoryLatestVersion`.

### 8. Fill in the remaining values

Parameters without a value stay `envgeneNullValue`, with the description as a comment above them. Set them and the
credential values in the files of the environment, and commit. The environment build fails while
`env_definition.yml` contains `envgeneNullValue`.

## Update the template and the environment

When the reference environment changes:

1. Run `init-schemas` again. It adds new objects and parameters with `require` and keeps the rules set earlier.
2. Set the rules of the new parameters.
3. Run `generate-inventory-template` again. The report lists the new parameters and the rules of parameters and
   objects that are no longer in the reference environment: removed or renamed.
4. If Inventory values exist, run `init-values` again. It adds the new `require` parameters and keeps the values.
5. Commit the template folder.
6. Run the Instance pipeline for the environment with the new `ENV_TEMPLATE_VERSION` and the same
   `INVENTORY_TEMPLATE_NAME`.

In the updated environment `keep` parameters get the values of the template, the values set in the environment stay,
and new `require` parameters get `envgeneNullValue`: fill them in as in step 8. A parameter removed in the reference
environment is not removed from the environment. `envTemplate.artifact` does not change: the new version is recorded
in `generatedVersions.generateInventoryLatestVersion`.

## Results

- The template repository has `templates/inventory_templates/bss-business/` with the template, the export schemas and,
  optionally, Inventory values.
- The target Instance repository has `environments/target-cluster/new-env/Inventory/` and the objects it references,
  at the level they have in the reference environment.

## Related documentation

- [Inventory Template CLI](/supplementary-tools/inventory-template/README.md): commands, rules, Inventory values
- [Inventory Template CLI sample](/docs/samples/inventory-template/)
- [Inventory Template design](/docs/analysis/inventory-template.md)
- [Create Environment Inventory](/docs/how-to/create-environment-inventory.md): create an environment by hand or with
  `ENV_INVENTORY_CONTENT`
