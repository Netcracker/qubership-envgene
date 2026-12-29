# Application and Registry Definition

- [Application and Registry Definition](#application-and-registry-definition)
  - [Overview](#overview)
  - [Definition sources](#definition-sources)
    - [Templates](#templates)
    - [Definition overrides](#definition-overrides)
    - [External Job (deprecated)](#external-job-deprecated)
  - [Processing](#processing)
  - [Output layout](#output-layout)
    - [Placement modes](#placement-modes)
    - [Per-environment specialization](#per-environment-specialization)
    - [Undetected divergence](#undetected-divergence)
  - [Consumers](#consumers)
    - [EnvGene](#envgene)
    - [External systems](#external-systems)
    - [Import into external CMDB systems](#import-into-external-cmdb-systems)
  - [Template transformation](#template-transformation)
  - [See also](#see-also)

## Overview

Using Application and Registry Definition, EnvGene resolves an `application:version` pointer into the parameters
needed to download the artifact:

1. [Application Definition](/docs/envgene-objects.md#application-definition) (AppDef) - describes an application
   artifact and references a Registry Definition.
2. [Registry Definition](/docs/envgene-objects.md#registry-definition) (RegDef) - describes a registry and its access
   parameters.

An AppDef, and a RegDef for its registry, must exist for every Solution Descriptor (SD) used in the repository and
for every application the SDs reference.

Effective definitions live in the root-level folders of the instance repository:

```text
/appdefs/<name>.yml
/regdefs/<name>.yml
```

Depending on the [placement mode](#placement-modes), EnvGene also maintains the per-environment folders
`/environments/<cluster>/<env>/AppDefs/` and `/environments/<cluster>/<env>/RegDefs/`. Those folders are the
specialization layer: they hold the definitions rendered for that environment, which is where environments that render
different content for the same definition name keep their separate versions. The default `root` mode does not maintain
them, see [Per-environment specialization](#per-environment-specialization).

EnvGene assembles effective definitions from two sources:

- **Templates** - Jinja or plain YAML files in the template repository, rendered with the current environment context.
- **Definition overrides** - plain YAML files in the instance repository that replace template-rendered definitions or
  add new ones.

A deprecated [External Job](#external-job-deprecated) path can supply definitions instead of these sources.

## Definition sources

### Templates

Templates are stored in the template repository:

```text
/templates/
 ├── appdefs/                        # Application Definition templates
 │   ├── app1.yml.j2
 │   └── app2.yml.j2
 └── regdefs/                        # Registry Definition templates
     ├── registry1.yml.j2
     └── registry2.yml.j2
```

EnvGene processes files matching `*.yaml.j2`, `*.yml.j2`, `*.j2`, `*.yaml`, or `*.yml`. A template is either a Jinja
template or a plain YAML definition without parameterization. All EnvGene
[Jinja macros](/docs/template-macros.md#jinja-macros) are available during rendering. Each definition is a separate
file.

Templates are rendered during the [`app_reg_def_process`](/docs/envgene-pipelines.md#instance-pipeline) pipeline stage.
In GitLab pipelines the stage runs as the `app_reg_def_render.<cluster>/<env>` job. In GitHub Actions it runs as the
`APP_REG_DEF_PROCESS` step.

A template-rendered definition is written as `<name>.yml`, where `<name>` is the value of the `name` field of the
rendered YAML, not the template filename. Template-rendered definitions are schema-validated after rendering, and
the stage fails on a violation.

### Definition overrides

Definition overrides are stored in the instance repository:

```text
/configuration/
 ├── appdefs/
 └── regdefs/
```

EnvGene processes files with the `.yml` or `.yaml` extension. Nested directories are not scanned. Definition
overrides are plain YAML and are used as-is. They are never rendered as Jinja: they apply after template rendering
completes, so no Jinja context is available.

Each definition override is copied over the output of template rendering:

- A file with the same filename as a template-rendered definition fully replaces it. There is no field-level merge:
  fields omitted from the definition override are lost.
- A file with no counterpart is added as a new effective definition.

Because template-rendered definitions are named by their `name` field, a definition override that replaces one must
match that name, not the template filename.

Definition overrides apply repository-wide: the same files are applied on every environment build. They are not
schema-validated, because validation runs on the render output before definition overrides are applied.

The [`appdefs.overrides` and `regdefs.overrides`](#template-transformation) macros apply during template rendering. A
definition override applies later and replaces the whole definition, including any values the macros produced.

### External Job (deprecated)

> [!WARNING]
> The External Job mechanism is **deprecated** and is planned to be removed in a future EnvGene release. Migrate to
> template-based Application and Registry Definitions as soon as reasonably possible.

An External Job is an extension point: a job, not implemented by EnvGene, produces AppDef and RegDef YAML files in its
job artifact. The following Instance pipeline parameters configure it:

- `APP_REG_DEFS_JOB` - specifies the job that produces the
  artifact
- `APP_DEFS_PATH` - specifies the path within the artifact where
  Application Definitions are located
- `REG_DEFS_PATH` - specifies the path within the artifact where
  Registry Definitions are located

The pipeline copies the files from the artifact into the per-environment folders before Solution Descriptor processing
and Effective Set generation. GitLab pipelines additionally copy them into the root-level folders.

The External Job path is not handled by the `app_reg_def_process` stage. It should not be combined with the template
and definition override flow in the same repository.

## Processing

For each environment, the `app_reg_def_process` stage:

1. Renders templates and validates the result (see [Templates](#templates)). Definitions are rendered with the current
   environment context, so two environments can produce different content for the same definition name.
2. Merges the render output into the root-level folders in `root` and `dual` mode. Files with the same name are
   overwritten. Other files are kept.
3. Deletes the per-environment folders. In `env` and `dual` mode, recreates them as an exact copy of the render
   output.
4. In `env` mode, removes the root-level `appdefs/` and `regdefs/` folders entirely, including files the current run did
   not produce.
5. Copies definition overrides into the folders the mode writes: the root-level folders in `root` and `dual`, the
   per-environment folders in `env` and `dual`.

## Output layout

The root-level folders are one repository-level location with no environment dimension. In `root` and `dual` mode they
hold the effective definitions and are committed to the instance repository. Because the stage merges into them and
keeps files it does not write (see [Processing](#processing)), a definition whose template was removed persists at the
root level until deleted manually.

The per-environment folders are the specialization layer: they hold the definitions rendered for that environment,
which is where two environments that render different content for one definition name keep their separate versions.

In `env` and `dual` mode the per-environment folders always mirror the current render output plus definition overrides,
so deletions are propagated there. In `env` mode the root-level folders do not exist after a run.

### Placement modes

The `app_reg_defs_placement` attribute in [`config.yml`](/docs/envgene-configs.md#configyml) selects the placement
mode. It is set at the repository level and applies to all environments. The value is matched exactly, so use
lowercase. Any other value fails configuration validation.

- **`root` (default)** - root-level folders only. No per-environment folders are maintained, and pre-existing ones are
  removed on each run.
- **`env`** - per-environment folders only, so each environment publishes its own specialization as its complete
  definition set. The root-level folders are removed entirely on each run.
- **`dual`** - root-level folders plus per-environment folders. Use it where consumers read both layouts while every
  environment renders identical content for each definition name. Set it explicitly, because an absent attribute
  resolves to `root` and removes the per-environment folders. Consumers read the root-level copy first, so the limits of
  the shared root-level folders are the same as under `root`.

A repository whose consumers still read the per-environment folders, or that wants the root-level folders to stay
published, sets the attribute explicitly:

```yaml
app_reg_defs_placement: dual
```

Under any other mode those folders stay unwritten or are removed, and a consumer that reads definitions there stops
finding them.

### Per-environment specialization

Definitions are rendered with the environment context, and a multi-site repository holds a separate Registry Definition
set per site (see [Registry Definition V2 extensions](/docs/analysis/regdef-v2-extensions.md)). Two environments of one
repository can therefore render different content for the same definition name. The per-environment folders keep both
versions, one per environment, which is why `env` mode exists: it publishes that specialization as the environment's
complete definition set.

The root-level folders have no environment dimension, so they cannot keep both versions. Under `root` and `dual` mode
two environments that render `common-app` differently write the same `appdefs/common-app.yml`. When git reports a
conflict on that file, the run fails and names `common-app` and the repository-root location. Not every difference
raises a conflict, see [Undetected divergence](#undetected-divergence).

| Repository | Correct mode |
| --- | --- |
| Every environment renders identical content for each definition name | `root`, or `dual` where consumers read both layouts |
| Environments specialize one or more definition names | `env` |

The default `root` is therefore correct for a repository that does not specialize. A repository that specializes a name
across environments must set `env` explicitly, because the shared root-level folders cannot hold more than one version.

### Undetected divergence

Under `root` and `dual` mode EnvGene detects a divergent rendering only when git reports a conflict on the shared file.
It does not compare the renderings of the environments. This is a known limitation: in the cases below the run succeeds,
and the root-level file is wrong for at least one environment.

| Case | Content of the root-level file after the run |
| --- | --- |
| The committed file equals the rendering of one environment, and another environment of the run renders it differently | The rendering of the other environment |
| Two environments of the run change non-adjacent lines of the committed file | A combination of both changes, which can match neither rendering |
| The environments run in separate pipelines | The rendering of the pipeline that finished last |

The first case also covers a new pipeline started after a failed one. The failed run has already committed the rendering
of the first environment, so the next run sees a change from the second environment only and overwrites the file.

Example of the second case. The committed `appdefs/common-app.yml` has `registryName: reg-1` and `artifactId: app-1`,
with other attributes between them:

1. A pipeline runs with `ENV_NAMES: cluster-01/env-a,cluster-01/env-b` and `ENV_BUILDER: true`.
2. `env-a` now renders `registryName: reg-2` and keeps `artifactId: app-1`. It commits first.
3. `env-b` keeps `registryName: reg-1` and now renders `artifactId: app-2`. Git applies its commit without a conflict,
   because the changed lines are not adjacent.
4. The pipeline succeeds, and the file holds `registryName: reg-2` with `artifactId: app-2`, which neither environment
   rendered.
5. A later pipeline that does not render definitions reads this file for both environments and can look for the artifact
   in the wrong registry.

To avoid these cases, set `app_reg_defs_placement: env` as soon as environments render any definition name differently,
and rebuild every environment in one run. When a run fails on a root-level collision, do not start it again without that
change.

## Consumers

### EnvGene

EnvGene resolves `application:version` references through the definitions in two operations:

- SD download.
- [Effective Set generation](/docs/features/effective-set-generation.md), which resolves every application referenced
  by the SDs it processes.

For how EnvGene searches the registries and resolves the version to download an artifact, see
[Artifact Resolution](/docs/features/artifact-resolution.md).

Both operations resolve a definition by one order that is the same in every placement mode: the root-level folders
first, then the per-environment folders as the fallback. In `env` mode the root-level folders do not exist, so the
fallback reads the definitions rendered for that environment. When neither location holds the definition, the run fails
and names both locations.

The pipeline exports `LOCAL_APPDEFS_PATH` and `LOCAL_REGDEFS_PATH`, which point to the root-level folders in `root`
mode and to the per-environment folders in `env` and `dual` mode. The deployment plan generator searches the root-level
folders first and the exported location second.

Under [`artifact_coordinate_source: regdef`](/docs/envgene-configs.md#configyml) the RegDef is the authoritative source
of the deployed chart and image coordinates instead of the DD embedded ones. See
[Handling DD After Delivery](/docs/features/sbom-generation.md#handling-dd-after-delivery).

> [!NOTE]
> The Environment Template artifact is also downloaded by `application:version`, but its resolution uses an
> [Artifact Definition](/docs/envgene-objects.md#artifact-definition) stored at
> `/configuration/artifact_definitions/`, not an AppDef. AppDefs are delivered by the Environment Template artifact
> itself, so they cannot drive its own download. An Artifact Definition is authored manually for each such artifact
> used in the repository.

### External systems

External systems read the definitions from the instance repository, via Git API or repository checkout. Such a consumer
cannot know the placement mode, so it follows the same order as EnvGene in every mode: the root-level folders first,
then the per-environment folders as the fallback.

Switching a repository from `root` to `env` needs every environment rebuilt in one run. The first rebuilt environment
removes the root-level folders entirely, and an environment that is not yet rebuilt has no per-environment folders, so a
consumer finds no definitions for it until its rebuild.

### Import into external CMDB systems

CMDB import is an extension point. EnvGene does not implement the integration itself. The configuration contract:

- [`CMDB_IMPORT`](/docs/instance-pipeline-parameters.md#cmdb_import) - an Instance pipeline parameter that triggers
  the import operation
- `inventory.deployer` - an attribute in the [Environment Inventory](/docs/envgene-configs.md#env_definitionyml) that
  points to the CMDB instance configuration
- [`deployer.yml`](/docs/envgene-configs.md#deployeryml) - a configuration file that describes the parameters of the
  CMDB instance

## Template transformation

Site-to-site delivery transfers solution artifacts from one registry to another. The artifact group, name, and version
stay the same, while the registry URL and registry access parameters change. Instead of recreating the definitions for
each site, parameterize the templates with macros available exclusively when rendering definitions:

- [`appdefs.overrides`](/docs/template-macros.md#appdefsoverrides)
- [`regdefs.overrides`](/docs/template-macros.md#regdefsoverrides)

The values for these macros come from [`appregdef_config.yaml`](/docs/envgene-configs.md#appregdef_configyaml).

For example:

- [`appregdef_config.yaml` example](/test_data/test_app_reg_defs/TC-001-003/environments/configuration/appregdef_config.yaml)
- [Application Definition template](/test_data/test_templates/appdefs/application-1.yaml.j2)
- [Registry Definition template](/test_data/test_templates/regdefs/registry-1.yaml.j2)

## See also

- [ADR-0017](/docs/adr/0017-resolve-definitions-from-the-placement-mode.md) - why each mode removes the folders it
  does not own, and why every consumer reads the root-level folders first.
- [Add Application or Registry Definitions to the template repository](/docs/how-to/app-reg-defs-add-to-template.md) -
  how-to for authoring definition templates.
- [Add an Application or Registry Definition without a template](/docs/how-to/app-reg-defs-add-without-template.md) -
  how-to for adding a definition override in the instance repository.
- [Application and Registry Definitions use cases](/docs/use-cases/app-reg-defs.md) - rendering, override, and
  placement-mode scenarios.
- [Artifact downloading use cases](/docs/use-cases/artifact-downloading.md) - supported registries and authentication
  for SD and Environment Template downloads.
- [Configure cloud artifact registries](/docs/how-to/configure-cloud-artifact-registries.md) - step-by-step setup for
  AWS CodeArtifact and GCP Artifact Registry using RegDef/ArtDef v2.0.
