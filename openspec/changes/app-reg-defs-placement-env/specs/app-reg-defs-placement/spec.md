# Spec Delta

## Purpose

Defines where the instance pipeline publishes rendered Application and Registry Definitions for each value of
`app_reg_defs_placement`, which location each mode clears, and how a definition is resolved. The capability covers the
write side of `app_reg_def_process`, the placement validation rule, the one mode-blind order every consumer follows,
and the repository-level collision that fails the run under `root` and `dual` placement when two environments render
the same definition name differently.

## ADDED Requirements

### Requirement: Placement mode selects the definition output locations

The `app_reg_defs_placement` attribute of `configuration/config.yml` SHALL select where `app_reg_def_process` writes
the rendered definitions and the definition overrides. Allowed values SHALL be `root`, `env`, and `dual`, and the
default, used when the attribute is absent, SHALL be `root`.

#### Scenario: attribute is absent and the default applies

- **WHEN** `configuration/config.yml` does not set `app_reg_defs_placement` and `app_reg_def_process` runs
- **THEN** the effective definitions are written to `appdefs/` and `regdefs/` at the repository root, and the
  per-environment `environments/<cluster>/<env>/AppDefs/` and `RegDefs/` directories are not created

#### Scenario: root placement

- **WHEN** `app_reg_defs_placement` is `root` and `app_reg_def_process` runs
- **THEN** the effective definitions, including the definition overrides from `configuration/appdefs/` and
  `configuration/regdefs/`, are written to `appdefs/` and `regdefs/` at the repository root, and no per-environment
  definition directory is written

#### Scenario: env placement

- **WHEN** `app_reg_defs_placement` is `env` and `app_reg_def_process` runs
- **THEN** the effective definitions, including the definition overrides, are written to
  `environments/<cluster>/<env>/AppDefs/` and `environments/<cluster>/<env>/RegDefs/`, and `appdefs/` and `regdefs/`
  at the repository root are absent after the run

#### Scenario: dual placement writes both locations

- **WHEN** `app_reg_defs_placement` is `dual` and `app_reg_def_process` runs
- **THEN** the effective definitions are written to `appdefs/` and `regdefs/` at the repository root and to
  `environments/<cluster>/<env>/AppDefs/` and `environments/<cluster>/<env>/RegDefs/`

#### Scenario: a repeated run is idempotent in every mode

- **WHEN** `app_reg_def_process` runs twice in a row for the same environment in the same placement mode
- **THEN** the definition directories and files after the second run are the same as after the first run

### Requirement: Placement value is validated against the allowed set

`app_reg_defs_placement` SHALL be declared in the configuration schema with the allowed values `root`, `env` and `dual`
and a `root` default. The value SHALL be matched case-insensitively. An unknown value is rejected when the pipeline
reads `configuration/config.yml`, before any definition directory is created or removed. The rejection SHALL name the
rejected value and the allowed values.

#### Scenario: unknown value is rejected before any folder change

- **WHEN** `configuration/config.yml` sets `app_reg_defs_placement` to a value other than `root`, `env` or `dual` in any
  letter case and the pipeline reads the configuration
- **THEN** the configuration validation fails, it names the rejected value and the allowed values, and
  `app_reg_def_process` does not create, overwrite or remove any definition directory

#### Scenario: value is matched case-insensitively

- **WHEN** `configuration/config.yml` sets `app_reg_defs_placement` to `ENV` or `Env`
- **THEN** the configuration is accepted, and the run behaves the same as with `env`

### Requirement: Each placement mode clears the location it does not own

The step SHALL leave definitions only in the locations its placement mode owns, so no unowned location holds a stale
copy. Under `root` placement the step SHALL remove `environments/<cluster>/<env>/AppDefs/` and
`environments/<cluster>/<env>/RegDefs/`. Under `env` placement the step SHALL remove the `appdefs/` and `regdefs/`
directories at the repository root entirely, including files this run did not produce.

#### Scenario: legacy per-environment directories are removed under root placement

- **WHEN** an instance repository holds `environments/<cluster>/<env>/AppDefs/` and `RegDefs/` from an earlier run and
  `app_reg_def_process` runs with `root` placement
- **THEN** both per-environment directories are absent after the run and `appdefs/` and `regdefs/` at the repository
  root hold the effective definitions

#### Scenario: env placement removes the root directories entirely

- **WHEN** `appdefs/` and `regdefs/` at the repository root hold definitions from an earlier `root` or `dual` run,
  including definitions this run does not produce, and `app_reg_def_process` runs with `env` placement
- **THEN** both repository root directories are absent after the run, and the effective definitions are present in the
  per-environment directories only

### Requirement: Rebuilt placement directories mirror the current run

Under `env` and `dual` placement the step SHALL rebuild both per-environment directories from the current run, so a
file no definition produces is not left behind.

#### Scenario: files no definition produces are removed from the rebuilt pair

- **WHEN** `environments/<cluster>/<env>/AppDefs/` holds a file that no current template or definition override
  produces and `app_reg_def_process` runs with `env` or `dual` placement
- **THEN** that file is absent after the run

### Requirement: Every consumer resolves definitions by one root-first order

A consumer, inside or outside the instance pipeline, SHALL resolve a definition by one fixed order that is the same in
every placement mode: `appdefs/` and `regdefs/` at the repository root first, then
`environments/<cluster>/<env>/AppDefs/` and `RegDefs/` as the fallback. A consumer SHALL NOT consult
`app_reg_defs_placement` to choose the order.

#### Scenario: the order is the same in every placement mode

- **WHEN** a consumer resolves an Application Definition or a Registry Definition for an environment and the repository
  was produced under `root`, `env` or `dual` placement
- **THEN** it searches the repository root location first and the per-environment location second, without consulting
  `app_reg_defs_placement`

#### Scenario: root placement resolves from the root location

- **WHEN** a definition is resolved for an environment under `root` placement
- **THEN** the file in `appdefs/` or `regdefs/` at the repository root is used

#### Scenario: env placement resolves through the fallback

- **WHEN** a definition is resolved for an environment under `env` placement, whose run removed the repository root
  directories
- **THEN** the root lookup misses, and the file in `environments/<cluster>/<env>/AppDefs/` or `RegDefs/` is used

#### Scenario: dual placement resolves from the root location

- **WHEN** a definition is resolved for an environment under `dual` placement, and every environment of the repository
  renders that name identically
- **THEN** the repository root file is used, and its content equals the per-environment copy

#### Scenario: a lookup that misses both locations names both searched

- **WHEN** a consumer resolves a definition that neither location holds
- **THEN** the job fails, and the error names the definition and both directories in the order they were searched

### Requirement: Local definition path variables carry the selected location

The `LOCAL_APPDEFS_PATH` and `LOCAL_REGDEFS_PATH` values a pipeline job exports for a consumer that reads definitions
from the file system SHALL carry the one location the placement mode selects: `appdefs/` and `regdefs/` at the
repository root under `root`, and `environments/<cluster>/<env>/AppDefs/` and `RegDefs/` under `env` and `dual`. The
deployment plan generator SHALL search the repository root location before the exported one, so the exported value is
its fallback.

#### Scenario: env and dual placement export the per-environment paths

- **WHEN** a pipeline job exports `LOCAL_APPDEFS_PATH` and `LOCAL_REGDEFS_PATH` for an environment under `env` or
  `dual` placement
- **THEN** both values point into `environments/<cluster>/<env>/`, and a consumer reading them finds the definitions
  rendered for that environment

#### Scenario: root placement exports the root paths

- **WHEN** a pipeline job exports `LOCAL_APPDEFS_PATH` and `LOCAL_REGDEFS_PATH` for an environment under `root`
  placement
- **THEN** both values point at `appdefs/` and `regdefs/` at the repository root

### Requirement: Dual placement publishes both locations

`dual` SHALL stay an accepted value for a repository whose consumers read both layouts: the per-environment directories
and the repository-root pair. Such a repository SHALL pin the value explicitly, because the absent attribute resolves
to `root` and removes the per-environment directories. `dual` is not the mode for cross-environment specialization: its
write to the shared root pair collides as `root` does, so a repository that specializes a name across environments
SHALL use `env` placement.

#### Scenario: pinning dual keeps both locations across the default change

- **WHEN** an instance repository sets `app_reg_defs_placement: dual` and `app_reg_def_process` runs after the default
  becomes `root`
- **THEN** both the repository root directories and the per-environment directories hold the effective definitions, and
  a consumer reading either layout resolves the current definitions

### Requirement: Root placement assumes one rendering per definition name

The repository root `appdefs/` and `regdefs/` form a single location shared by every environment of the repository, with
no per-environment dimension, so a root file holds one rendering of a definition name. A repository whose environments
render different content for the same definition name SHALL use `env` placement.

#### Scenario: two environments rendering one name differently collide under root placement

- **WHEN** two environments of one multi-environment run render different content for the definition name `common-app`
  with `root` placement, and the repository root does not hold `common-app` yet
- **THEN** the run fails, the error names `common-app` and the repository-root location, and the rendering committed
  first is not overwritten

#### Scenario: the same pair of environments is served by env placement

- **WHEN** the same repository sets `app_reg_defs_placement: env` and `app_reg_def_process` runs for both environments
- **THEN** each environment's `AppDefs/common-app.yml` holds that environment's own rendering

#### Scenario: dual placement fails on the shared write like root

- **WHEN** the same multi-environment run executes with `app_reg_defs_placement: dual`, and the repository root does not
  hold `common-app` yet
- **THEN** the write to the repository-level `appdefs/common-app.yml` collides and the run fails, the same as under
  `root` placement

### Requirement: Switching from root to env placement requires every environment to be rebuilt

Because `env` placement removes the repository root directories entirely, a repository switching from `root` to `env`
SHALL rebuild every environment before a consumer can resolve definitions for all of them. An environment not yet
rebuilt has no per-environment directory, and the root directories are removed as soon as the first environment is
rebuilt.

#### Scenario: an environment not yet rebuilt has no definitions during the switch

- **WHEN** a repository switches from `root` to `env` placement and `app_reg_def_process` has run for one environment
  but not for a second environment
- **THEN** the lookup for the second environment misses both locations, and the run that resolves it fails with the
  missing definition named, whether or not the two environments share that definition name

### Requirement: A multi-environment run fails on a shared root-pair collision

Under `root` and `dual` placement the environments of a multi-environment run write one repository root pair. The run
SHALL fail when replaying one environment's commit onto the branch raises a git conflict on a root definition file,
naming the definition and the repository-root location. The run SHALL NOT resolve such a conflict by keeping one
rendering over the other.

#### Scenario: a root collision fails a multi-environment run

- **WHEN** `ENV_NAMES` lists two environments that render different content for the definition name `common-app`, the
  run executes under `root` placement, and either the root file does not exist yet or both renderings change the same
  line of it
- **THEN** the run fails, and the error names `common-app` and the repository-root location as colliding

#### Scenario: a root collision is not resolved by a silent winner

- **WHEN** replaying the second environment's commit raises a git conflict on `appdefs/common-app.yml`
- **THEN** the run aborts the replay and fails, and the root file on the branch keeps the rendering committed first

#### Scenario: identical renderings do not collide

- **WHEN** two environments render `common-app` identically under `root` placement in one multi-environment run
- **THEN** the run completes without failure, and `appdefs/common-app.yml` holds that shared rendering

#### Scenario: dual placement fails on the root collision like root

- **WHEN** `ENV_NAMES` lists two environments that render `common-app` differently, the root file does not exist yet,
  and the run executes under `dual` placement
- **THEN** the run fails and the error names `common-app` as colliding at the repository root, the same as under `root`
  placement

#### Scenario: env placement has no shared file to collide on

- **WHEN** `ENV_NAMES` lists two environments that render `common-app` differently, and the run executes under `env`
  placement
- **THEN** the run completes without failure, each environment's `AppDefs/common-app.yml` holds that environment's own
  rendering, and no repository-root copy of `common-app` is written for either

### Requirement: Divergent root renderings without a git conflict are not detected

The pipeline SHALL rely on git conflicts alone to detect divergent root renderings and SHALL NOT compare the renderings
of the environments. Under `root` and `dual` placement a difference that git merges without a conflict does not fail the
run. The documentation SHALL state this known limitation.

#### Scenario: only one environment changes the committed root file

- **WHEN** the committed `appdefs/common-app.yml` equals the rendering of the first environment, and a multi-environment
  run renders it differently for the second environment under `root` or `dual` placement
- **THEN** the run completes, and the root file holds the rendering of the second environment

#### Scenario: environments change different lines of the committed root file

- **WHEN** two environments of one run change non-adjacent lines of the committed `appdefs/common-app.yml` under `root`
  or `dual` placement
- **THEN** the run completes, and the root file combines both changes, so it can match the rendering of neither
  environment

#### Scenario: environments run in separate pipelines

- **WHEN** two environments that render `common-app` differently run in separate pipelines one after the other, under
  `root` or `dual` placement
- **THEN** both pipelines complete, and the root file holds the rendering of the later one
