# Application & Registry Definitions use cases

- [Application \& Registry Definitions use cases](#application--registry-definitions-use-cases)
  - [Overview](#overview)
  - [Use case groups](#use-case-groups)
  - [Template rendering](#template-rendering)
    - [UC-ARD-TR-1: Basic AppDef/RegDef template rendering](#uc-ard-tr-1-basic-appdefregdef-template-rendering)
    - [UC-ARD-TR-2: Basic AppDef/RegDef template delete](#uc-ard-tr-2-basic-appdefregdef-template-delete)
    - [UC-ARD-TR-3: Shared template repository, off-site instance rendering](#uc-ard-tr-3-shared-template-repository-off-site-instance-rendering)
    - [UC-ARD-TR-4: Shared template repository, on-site instance rendering](#uc-ard-tr-4-shared-template-repository-on-site-instance-rendering)
  - [Definition overrides](#definition-overrides)
    - [UC-ARD-DO-1: Replace template-rendered definition with definition override](#uc-ard-do-1-replace-template-rendered-definition-with-definition-override)
    - [UC-ARD-DO-2: Delete definition override](#uc-ard-do-2-delete-definition-override)
    - [UC-ARD-DO-3: Add new definition via definition override with no matching template](#uc-ard-do-3-add-new-definition-via-definition-override-with-no-matching-template)
  - [Placement modes](#placement-modes)
    - [UC-ARD-PM-1: Root mode behavior (auto-migration from legacy layout)](#uc-ard-pm-1-root-mode-behavior-auto-migration-from-legacy-layout)
    - [UC-ARD-PM-2: Dual mode behavior (upgrade with no cleanup)](#uc-ard-pm-2-dual-mode-behavior-upgrade-with-no-cleanup)
    - [UC-ARD-PM-3: Env mode behavior (per-environment only)](#uc-ard-pm-3-env-mode-behavior-per-environment-only)
  - [CMDB integration](#cmdb-integration)
    - [UC-ARD-CI-1: Export definitions to CMDB](#uc-ard-ci-1-export-definitions-to-cmdb)

## Overview

This document defines use cases for Application Definitions (AppDef) and Registry Definitions (RegDef) in EnvGene.

The use cases cover:

1. Template rendering
2. Centralized definition generation
3. Definition override processing (replace and add)
4. Placement mode behavior (root, env, and dual, includes auto-migration from legacy layout)
5. CMDB integration
6. Definition lifecycle handling

> [!NOTE]
> Use cases below describe behavior of effective definitions written to `/appdefs/`, `/regdefs/`, the default `root`
> placement mode. The `env` mode writes them to `/environments/<cluster>/<env>/AppDefs|RegDefs/` instead, and `dual`
> writes them to both locations. See the [Placement modes](#placement-modes) group for mode-specific upgrade
> scenarios.

## Use case groups

This document is organized into the following functional groups:

| Group                     | Description                                                        |
|---------------------------|--------------------------------------------------------------------|
| Template Rendering (TR)   | Generation of AppDef and RegDef objects from templates             |
| Definition Overrides (DO) | Replace or add definitions using definition overrides              |
| Placement Modes (PM)      | Behavior of `app_reg_def_process` in root, env, and dual modes     |
| CMDB Integration (CI)     | Export and synchronization of definitions to CMDB systems          |

## Template rendering

This group covers rendering and generation of Application Definitions and Registry Definitions from templates.

### UC-ARD-TR-1: Basic AppDef/RegDef template rendering

**Pre-requisites:**

1. Template files exist in the template repository at:
   - `/templates/appdefs/app1.yml.j2`
   - `/templates/regdefs/registry1.yml.j2`

**Trigger:**

Instance pipeline (GitLab or GitHub) is started with parameters:

```yaml
ENV_NAMES: <env_name>
ENV_BUILDER: true
```

**Steps:**

1. The `app_reg_def_process` step runs in the pipeline:
   1. Renders templates from:
      - `/templates/appdefs/*`
      - `/templates/regdefs/*`
   2. Writes template-rendered definitions into:
      - `/appdefs/*`
      - `/regdefs/*`

**Results:**

1. Application Definitions are generated in:
   - `/appdefs/app1.yml`
2. Registry Definitions are generated in:
   - `/regdefs/registry1.yml`

**Notes:**

- AppDef and RegDef templates can use the `appdefs.overrides` / `regdefs.overrides` Jinja macros to inject values
  from `/environments/configuration/appregdef_config.yaml` during rendering. UC-ARD-TR-3 and UC-ARD-TR-4 cover the
  override-driven redirection scenario.
- Standard Jinja substitution makes environment variables and the current environment context available inside
  templates.
- If a template contains invalid Jinja syntax, or a rendered definition is missing required fields, the
  `app_reg_def_process` step fails with an explanatory error and the build halts.

### UC-ARD-TR-2: Basic AppDef/RegDef template delete

**Pre-requisites:**

1. Template-rendered definitions already exist in the instance repository at:
   - `/appdefs/*`
   - `/regdefs/*`

2. User removes template files from the template repository at:
   - `/templates/appdefs/*`
   - `/templates/regdefs/*`

**Trigger:**

Instance pipeline (GitLab or GitHub) is started with parameters:

```yaml
ENV_NAMES: <env_name>
ENV_BUILDER: true
```

**Steps:**

1. The `app_reg_def_process` step runs in the pipeline:
   1. Renders templates from:
      - `/templates/appdefs/*`
      - `/templates/regdefs/*`
   2. Skips deletion of previously template-rendered definitions

**Results:**

1. No deletion is performed in:
   - `/appdefs/*`
   - `/regdefs/*`
2. Existing template-rendered definitions remain unchanged even when corresponding template files are deleted
3. Deletion of `/appdefs/*` and `/regdefs/*` objects is currently not supported

### UC-ARD-TR-3: Shared template repository, off-site instance rendering

**Description:**

A single template repository renders AppDef and RegDef definitions for an off-site instance repository. No registry
overrides are applied. Templates render with their default (source) registry references.

**Pre-requisites:**

1. Shared template repository:
   - AppDef templates in `/templates/appdefs/*` use the `appdefs.overrides.<key>` macro with defaults, for example:

     ```yaml
     registryName: "{{ appdefs.overrides.registryName | default('off-site-registry-X') }}"
     ```

   - RegDef templates for off-site registries exist in `/templates/regdefs/*`

2. Off-site instance repository:
   - `/environments/configuration/appregdef_config.yaml` does not define `appdefs.overrides.registryName`
     (or the file is absent)

**Trigger:** Instance pipeline (GitLab or GitHub) is started in the off-site repository with `ENV_NAMES`, `ENV_BUILDER: true`.

**Steps:**

1. The `app_reg_def_process` step runs:
   1. Loads `/environments/configuration/appregdef_config.yaml` if present
   2. Renders AppDef templates: `registryName` resolves to the template default
   3. Renders RegDef templates
   4. Writes template-rendered definitions to `/appdefs/*`, `/regdefs/*`

**Results:**

1. AppDefs in `/appdefs/*` reference off-site registries via template defaults
2. RegDefs for off-site registries are generated in `/regdefs/*`

### UC-ARD-TR-4: Shared template repository, on-site instance rendering

**Description:**

The same template repository as UC-ARD-TR-3, used in an on-site instance repository where all AppDefs are redirected to
a single on-site registry via `appregdef_config.yaml` overrides.

**Pre-requisites:**

1. Shared template repository (same as UC-ARD-TR-3): AppDef templates use the `appdefs.overrides.registryName` macro
   with off-site-registry defaults. RegDef templates include the on-site registry definition.

2. On-site instance repository:
   - `/environments/configuration/appregdef_config.yaml`:

     ```yaml
     appdefs:
       overrides:
         registryName: on-site-registry
     ```

**Trigger:** Instance pipeline (GitLab or GitHub) is started in the on-site repository with `ENV_NAMES`, `ENV_BUILDER: true`.

**Steps:**

1. The `app_reg_def_process` step runs:
   1. Loads `/environments/configuration/appregdef_config.yaml` and exposes `appdefs.overrides` to the Jinja context
   2. Renders AppDef templates: `registryName` resolves to `on-site-registry` (override beats default)
   3. Renders RegDef templates
   4. Writes template-rendered definitions to `/appdefs/*`, `/regdefs/*`

**Results:**

1. All AppDefs in `/appdefs/*` reference `on-site-registry`
2. The on-site RegDef is generated in `/regdefs/*` and referenced by all AppDefs
3. RegDefs for off-site registries are still generated and remain in `/regdefs/*` (unused after redirection)

## Definition overrides

This group covers customizing template-rendered definitions via definition overrides placed in `/configuration/appdefs/`,
`/configuration/regdefs/`. A definition override can either replace an existing template-rendered definition or add a new
definition that has no template counterpart.

### UC-ARD-DO-1: Replace template-rendered definition with definition override

**Pre-requisites:**

1. Template-rendered definitions exist in the instance repository at:
   - `/appdefs/*`
   - `/regdefs/*`

2. Definition overrides with filenames matching existing template-rendered definitions exist in the instance repository
   at:
   - `/configuration/appdefs/*`
   - `/configuration/regdefs/*`

**Trigger:**

Instance pipeline (GitLab or GitHub) is started with parameters:

```yaml
ENV_NAMES: <env_name>
ENV_BUILDER: true
```

**Steps:**

1. The `app_reg_def_process` step runs in the pipeline:
   1. Renders templates from:
      - `/templates/appdefs/*`
      - `/templates/regdefs/*`
   2. Writes template-rendered definitions into:
      - `/appdefs/*`
      - `/regdefs/*`
   3. Discovers definition overrides in:
      - `/configuration/appdefs/*`
      - `/configuration/regdefs/*`
   4. Replaces template-rendered definitions with definition overrides (filename-matched)

**Results:**

1. Definition overrides from:
   - `/configuration/appdefs/*`
   - `/configuration/regdefs/*`
   replace template-rendered definitions in:
   - `/appdefs/*`
   - `/regdefs/*`
2. Definition overrides take precedence during downstream processing
3. Final effective definitions contain definition override content

### UC-ARD-DO-2: Delete definition override

**Pre-requisites:**

1. Template-rendered definitions exist in the instance repository at:
   - `/appdefs/*`
   - `/regdefs/*`

2. Definition overrides previously existed in the instance repository at:
   - `/configuration/appdefs/*`
   - `/configuration/regdefs/*`

3. User deletes the files from the instance repository at:
   - `/configuration/appdefs/*`
   - `/configuration/regdefs/*`

**Trigger:**

Instance pipeline (GitLab or GitHub) is started with parameters:

```yaml
ENV_NAMES: <env_name>
ENV_BUILDER: true
```

**Steps:**

1. The `app_reg_def_process` step runs in the pipeline:
   1. Renders templates from:
      - `/templates/appdefs/*`
      - `/templates/regdefs/*`
   2. Writes template-rendered definitions into:
      - `/appdefs/*`
      - `/regdefs/*`
   3. Detects deleted definition overrides
   4. Skips definition override processing for deleted files
   5. Retains template-rendered definitions as effective definitions

**Results:**

1. No deletion is performed in:
   - `/appdefs/*`
   - `/regdefs/*`
2. Existing template-rendered definitions remain active when definition overrides are deleted
3. Effective definitions revert back to template-rendered definitions for entries where the definition override was
   replacing a template-rendered one
4. Deleting a definition override only removes its replacement behavior and does not delete template-rendered definitions

### UC-ARD-DO-3: Add new definition via definition override with no matching template

**Description:**

A definition override is placed in `/configuration/appdefs/*` or `/configuration/regdefs/*` and has no corresponding
template-rendered definition at the same filename. The definition override becomes a new effective definition alongside
template-rendered ones.

**Pre-requisites:**

1. Template-rendered definitions exist in the instance repository at `/appdefs/*`, `/regdefs/*`.
2. A definition override is placed in the instance repository at `/configuration/appdefs/new-app.yml` (or
   `/configuration/regdefs/new-registry.yml`) where the filename does not match any rendered template output.

**Trigger:** Instance pipeline (GitLab or GitHub) is started with `ENV_NAMES`, `ENV_BUILDER: true`.

**Steps:**

1. The `app_reg_def_process` step runs:
   1. Renders templates from `/templates/appdefs/*`, `/templates/regdefs/*`
   2. Writes template-rendered definitions into `/appdefs/*`, `/regdefs/*`
   3. Discovers definition overrides in `/configuration/appdefs/*`, `/configuration/regdefs/*`
   4. For each definition override, looks up the matching template-rendered definition by filename
   5. For files with no matching template, adds them as new effective definitions at `/appdefs/<filename>` (or
      `/regdefs/<filename>`)

**Results:**

1. Definition override `/configuration/appdefs/new-app.yml` becomes a new effective definition at `/appdefs/new-app.yml`
2. Existing template-rendered definitions remain unchanged

## Placement modes

This group covers behavior of the `app_reg_def_process` step in each placement mode (`root`, `env`, and `dual`).
UC-ARD-PM-1 and UC-ARD-PM-2 use the upgrade-from-legacy-layout scenario as the canonical illustration. The same
Steps apply in steady state when no legacy files exist (`root` cleanup finds nothing to remove, `env` recreates the
per-environment folders from the current render output, and `dual` writes both locations without legacy coexistence).
UC-ARD-PM-4 covers the specialization case, where two environments render different content for one definition name.

### UC-ARD-PM-1: Root mode behavior (auto-migration from legacy layout)

**Description:**

On an upgraded instance repository configured for `root` placement mode, the `app_reg_def_process` step removes legacy
per-environment AppDef/RegDef files and writes effective definitions only at the root level.

**Pre-requisites:**

1. Legacy per-environment files exist in the instance repository at:
   - `/environments/<cluster>/<env>/AppDefs/*`
   - `/environments/<cluster>/<env>/RegDefs/*`

2. Instance repository is upgraded to the EnvGene version that uses the centralized layout (`/appdefs/*`, `/regdefs/*`).

3. Instance repository is configured for `root` placement mode:

   ```yaml
   app_reg_defs_placement: root
   ```

4. Template repository contains AppDef and RegDef templates in `/templates/appdefs/*`, `/templates/regdefs/*`.

**Trigger:** Instance pipeline (GitLab or GitHub) is started with `ENV_NAMES`, `ENV_BUILDER: true`.

**Steps:**

1. The `app_reg_def_process` step runs:
   1. Renders AppDef and RegDef templates with current environment context
   2. Applies definition overrides from `/configuration/appdefs/*`, `/configuration/regdefs/*` (if present)
   3. Writes final effective definitions into `/appdefs/*`, `/regdefs/*`
   4. Removes any files in:
      - `/environments/<cluster>/<env>/AppDefs/*`
      - `/environments/<cluster>/<env>/RegDefs/*`

**Results:**

1. Legacy per-environment AppDef and RegDef files are removed from the repository
2. Centralized definitions exist in `/appdefs/*`, `/regdefs/*`
3. Subsequent pipeline runs find no remaining legacy files to remove (idempotent cleanup)
4. No manual migration steps are required

### UC-ARD-PM-2: Dual mode behavior (upgrade with no cleanup)

**Description:**

On an upgraded instance repository configured for `dual` placement mode, the step writes root-level definitions and
per-environment compatibility copies. The per-environment folders are rebuilt on each run, so they hold exactly the
definitions of that run. Root-level definitions that no template produces are not removed.

**Pre-requisites:**

1. Legacy per-environment files exist in the instance repository at:
   - `/environments/<cluster>/<env>/AppDefs/*`
   - `/environments/<cluster>/<env>/RegDefs/*`

2. Instance repository is upgraded to the EnvGene version that uses the centralized layout (`/appdefs/*`, `/regdefs/*`).

3. Instance repository is configured for `dual` placement mode:

   ```yaml
   app_reg_defs_placement: dual
   ```

4. Template repository contains AppDef and RegDef templates in `/templates/appdefs/*`, `/templates/regdefs/*`.

**Trigger:** Instance pipeline (GitLab or GitHub) is started with `ENV_NAMES`, `ENV_BUILDER: true`.

**Steps:**

1. The `app_reg_def_process` step runs:
   1. Renders AppDef and RegDef templates with current environment context
   2. Applies definition overrides from `/configuration/appdefs/*`, `/configuration/regdefs/*` (if present)
   3. Writes effective definitions to `/appdefs/*`, `/regdefs/*`
   4. Removes `/environments/<cluster>/<env>/AppDefs/` and `/environments/<cluster>/<env>/RegDefs/` and writes the
      effective definitions to `/environments/<cluster>/<env>/AppDefs/*`,
      `/environments/<cluster>/<env>/RegDefs/*`
   5. Leaves `/appdefs/*` and `/regdefs/*` files that no current definition produces untouched, since `dual` publishes
      to the root-level folders and owns their content

**Results:**

1. Files in `/appdefs/*`, `/regdefs/*` contain current effective definitions
2. Per-environment folders hold exactly the effective definitions of the current run
3. Legacy per-environment files with names matching current definitions are replaced with fresh content
4. Legacy per-environment files with names not matching anything (orphans) are removed when the folders are rebuilt

### UC-ARD-PM-3: Env mode behavior (per-environment specialization only)

**Description:**

An instance repository configured for `env` placement mode receives effective definitions in the per-environment
folders only, so each environment publishes its own specialization as its complete definition set. The step does not
write the root-level folders, and it removes the definitions of the current run from them so a consumer that falls back
to the root-level folders cannot read an outdated copy.

**Pre-requisites:**

1. Instance repository is configured for `env` placement mode:

   ```yaml
   app_reg_defs_placement: env
   ```

2. Template repository contains AppDef and RegDef templates in `/templates/appdefs/*`, `/templates/regdefs/*`.

3. Definition overrides optionally exist in `/configuration/appdefs/*`, `/configuration/regdefs/*`.

**Trigger:** Instance pipeline (GitLab or GitHub) is started with `ENV_NAMES`, `ENV_BUILDER: true`.

**Steps:**

1. The `app_reg_def_process` step runs:
   1. Renders AppDef and RegDef templates with current environment context
   2. Applies definition overrides from `/configuration/appdefs/*`, `/configuration/regdefs/*` (if present)
   3. Removes `/environments/<cluster>/<env>/AppDefs/` and `/environments/<cluster>/<env>/RegDefs/` and writes the
      effective definitions to `/environments/<cluster>/<env>/AppDefs/*`,
      `/environments/<cluster>/<env>/RegDefs/*`
   4. Does not create or update `/appdefs/*`, `/regdefs/*`, and deletes from those folders the definition files this
      run wrote, by filename, without removing the folders themselves

**Results:**

1. Per-environment folders hold the effective definitions of the current run plus definition overrides
2. The definitions of the current run are absent from `/appdefs/*` and `/regdefs/*`
3. Definition resolution reads the per-environment folders, see
   [Placement modes](/docs/features/app-reg-defs.md#placement-modes)
4. A repeated run produces the same folders and files

### UC-ARD-PM-4: Specialized definition shared by two environments

**Description:**

Two environments of one repository render different content for the same definition name, the multi-site case where each
site holds its own Registry Definition set. The per-environment folders keep both versions. The root-level folders
cannot, because they have no environment dimension.

**Pre-requisites:**

1. Instance repository has two environments `cluster-01/site-a` and `cluster-01/site-b`.
2. The template repository renders `internal-registry.yml` with a different registry host per environment.

**Trigger:** Instance pipeline (GitLab or GitHub) is started with `ENV_NAMES` for both environments.

**Steps and results per mode:**

1. `app_reg_defs_placement: env` or `dual`:
   1. Each environment's `RegDefs/internal-registry.yml` holds that environment's own rendering
   2. Definition resolution for an environment reads its own rendering, see
      [Per-environment specialization](/docs/features/app-reg-defs.md#per-environment-specialization)
2. `app_reg_defs_placement: root`, the default:
   1. `/regdefs/internal-registry.yml` holds the content of whichever environment ran last
   2. The other environment's rendering is not retained anywhere in the repository
   3. Both environments resolve the same, single rendering

**Migration note:**

A repository in this situation must set `env` or `dual` explicitly before the default changes to `root`. See
[Placement modes](/docs/features/app-reg-defs.md#placement-modes).

## CMDB integration

This group covers integration and synchronization of Application Definitions and Registry Definitions with external CMDB
systems.

### UC-ARD-CI-1: Export definitions to CMDB

**Pre-requisites:**

1. `deployer.yml` is configured
2. `inventory.deployer` is defined
3. Template-rendered definitions exist in the instance repository at:
   - `/appdefs/*`
   - `/regdefs/*`

**Trigger:**

Instance pipeline (GitLab or GitHub) is started.

**Steps:**

1. During pipeline execution, the `app_reg_def_process` step renders
template-rendered AppDefs and RegDefs from templates.
If matching definition overrides exist in:
   - `/configuration/appdefs/*`
   - `/configuration/regdefs/*`
the definition overrides fully replace the corresponding template-rendered
definitions in:
   - `/appdefs/*`
   - `/regdefs/*`

2. The `cmdb_import` step runs in the pipeline:
   2.1. Reads Application Definitions from:
      - `/appdefs/*`
   2.2. Reads Registry Definitions from:
      - `/regdefs/*`
   2.3. Transforms definitions into CMDB-compatible payloads
   2.4. Pushes definitions to the configured CMDB endpoint

**Results:**

1. Application Definitions are available in CMDB
2. Registry Definitions are available in CMDB
3. CMDB contains synchronized metadata for effective definitions

As a result, CMDB always receives the effective runtime definitions
used by downstream deployment processes.
