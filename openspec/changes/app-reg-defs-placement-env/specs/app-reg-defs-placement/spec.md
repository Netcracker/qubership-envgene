# Spec Delta

## Purpose

Defines where the instance pipeline publishes rendered Application and Registry Definitions for each value of
`app_reg_defs_placement`, which location each mode clears, and how a definition is resolved. The capability covers the
write side of `app_reg_def_process`, the placement validation rule, the single location the pipeline selects for its
own consumers, the mode-blind order an external consumer follows, and the repository-level collision that fails the
run under `root` and `dual` placement when two environments render the same definition name differently.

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
  `environments/<cluster>/<env>/AppDefs/` and `environments/<cluster>/<env>/RegDefs/`, and the definitions this run
  produced are removed by name from `appdefs/` and `regdefs/` at the repository root

#### Scenario: dual placement writes both locations

- **WHEN** `app_reg_defs_placement` is `dual` and `app_reg_def_process` runs
- **THEN** the effective definitions are written to `appdefs/` and `regdefs/` at the repository root and to
  `environments/<cluster>/<env>/AppDefs/` and `environments/<cluster>/<env>/RegDefs/`

#### Scenario: a repeated run is idempotent in every mode

- **WHEN** `app_reg_def_process` runs twice in a row for the same environment in the same placement mode
- **THEN** the definition directories and files after the second run are the same as after the first run

### Requirement: Placement value is validated against the allowed set

`app_reg_defs_placement` SHALL be declared in the configuration schema with the `root`, `env` and `dual` enum and a
`root` default. An unknown value is rejected when the pipeline reads `configuration/config.yml`, before any definition
directory is created or removed. The rejection SHALL name the rejected value and the allowed values.

#### Scenario: unknown value is rejected before any folder change

- **WHEN** `configuration/config.yml` sets `app_reg_defs_placement` to a value other than `root`, `env` or `dual` and
  the pipeline reads the configuration
- **THEN** the configuration validation fails, it names the rejected value and the allowed values, and
  `app_reg_def_process` does not create, overwrite or remove any definition directory

### Requirement: Each placement mode clears the location it does not own

The step SHALL leave definitions only in the locations its placement mode owns, so no unowned location holds a stale
copy. Under `root` placement the step SHALL remove `environments/<cluster>/<env>/AppDefs/` and
`environments/<cluster>/<env>/RegDefs/`. Under `env` placement the step SHALL remove the definitions it produced, by
filename, from `appdefs/` and `regdefs/` at the repository root.

#### Scenario: legacy per-environment directories are removed under root placement

- **WHEN** an instance repository holds `environments/<cluster>/<env>/AppDefs/` and `RegDefs/` from an earlier run and
  `app_reg_def_process` runs with `root` placement
- **THEN** both per-environment directories are absent after the run and `appdefs/` and `regdefs/` at the repository
  root hold the effective definitions

#### Scenario: env placement clears the root copies of its own definitions

- **WHEN** `appdefs/` and `regdefs/` at the repository root hold definitions from an earlier `root` or `dual` run and
  `app_reg_def_process` runs with `env` placement
- **THEN** the definitions the run produced are absent from the repository root directories, and the effective
  definitions are present in the per-environment directories only

#### Scenario: clearing the root pair leaves other environments untouched

- **WHEN** `app_reg_def_process` runs with `env` placement for one environment of a repository whose root directories
  also hold definitions no longer produced for any environment
- **THEN** only the filenames this run produced are removed from the repository root directories, and the root
  directories themselves are not removed

### Requirement: Rebuilt placement directories mirror the current run

Under `env` and `dual` placement the step SHALL rebuild both per-environment directories from the current run, so a
file no definition produces is not left behind.

#### Scenario: files no definition produces are removed from the rebuilt pair

- **WHEN** `environments/<cluster>/<env>/AppDefs/` holds a file that no current template or definition override
  produces and `app_reg_def_process` runs with `env` or `dual` placement
- **THEN** that file is absent after the run

### Requirement: Internal consumers read the one location the pipeline selects

A consumer that runs inside the instance pipeline SHALL read the definitions from the single location the placement
mode selects, as computed once by the pipeline and handed to the consumer. Such a consumer SHALL NOT read
`app_reg_defs_placement` and SHALL NOT search a second location, so the pipeline owns the mode and the consumer stays
unaware of it.

#### Scenario: the pipeline hands the selected location to its own consumers

- **WHEN** a pipeline consumer resolves an Application Definition or a Registry Definition for an environment under any
  placement mode
- **THEN** it reads the location the pipeline computed for that mode, and no consumer branches on
  `app_reg_defs_placement` itself

#### Scenario: env placement points the internal read at the per-environment location

- **WHEN** a definition is resolved by a pipeline consumer for an environment under `env` placement
- **THEN** the per-environment file is used, and a file of the same name in the repository root location is not read
  for that environment

#### Scenario: dual placement points the internal read at the per-environment location

- **WHEN** a definition is resolved by a pipeline consumer for an environment under `dual` placement, and another
  environment has since overwritten the shared repository root file of that name
- **THEN** the file in `environments/<cluster>/<env>/AppDefs/` or `RegDefs/` is used, so this environment's own
  rendering wins, and the repository root location is not read for that environment

#### Scenario: root placement points the internal read at the root location

- **WHEN** a definition is resolved by a pipeline consumer for an environment under `root` placement
- **THEN** the file in `appdefs/` or `regdefs/` at the repository root is used, and the per-environment directories are
  absent and not read

#### Scenario: a definition missing from the selected location fails the run

- **WHEN** a definition is resolved and the location the placement mode selects does not hold it
- **THEN** the pipeline job fails and the error message names the missing definition and the location that was searched

### Requirement: External consumers read definitions by one mode-blind order

A consumer outside the instance pipeline cannot know `app_reg_defs_placement`, so it SHALL resolve a definition by one
fixed order that is the same in every mode: `environments/<cluster>/<env>/AppDefs/` and `RegDefs/` first, then
`appdefs/` and `regdefs/` at the repository root as the fallback. This order is sound only because each mode clears
the location it does not own, so neither location can hold a stale copy.

#### Scenario: the external order is the same in every placement mode

- **WHEN** an external consumer resolves a definition for an environment and the repository was produced under `root`,
  `env` or `dual` placement
- **THEN** it searches the per-environment location first and the repository root location second, without consulting
  `app_reg_defs_placement`

#### Scenario: the fallback reaches the root location under root placement

- **WHEN** an external consumer resolves a definition for an environment of a repository produced under `root`
  placement, where no per-environment directory exists
- **THEN** the per-environment lookup misses, the repository root file is used, and the resolved content is the
  effective definition of the current run

#### Scenario: the fallback cannot return a stale copy

- **WHEN** an external consumer resolves a definition for an environment of a repository produced under `env`
  placement, whose root directories previously held a copy of that definition
- **THEN** the per-environment file is used, and no root copy of that definition remains to be returned by the fallback

#### Scenario: an external lookup that misses both locations names both searched

- **WHEN** an external consumer resolves a definition that neither the per-environment location nor the repository root
  location holds
- **THEN** the job fails, and the error names the definition and both directories in the order they were searched

### Requirement: Local definition path variables carry the selected location

The `LOCAL_APPDEFS_PATH` and `LOCAL_REGDEFS_PATH` values a pipeline job exports for a consumer that reads definitions
from the file system SHALL carry the one location the placement mode selects: `appdefs/` and `regdefs/` at the
repository root under `root`, and `environments/<cluster>/<env>/AppDefs/` and `RegDefs/` under `env` and `dual`. These
variables are how the pipeline hands the selected location to a consumer that does not read the configuration.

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

The repository root `appdefs/` and `regdefs/` form a single location shared by every environment of the repository,
with no per-environment dimension. When two environments render different content for the same definition name,
`root` and `dual` placement write both renderings to one file, the writes collide, and the run fails. A repository
whose environments specialize a definition name SHALL use `env` placement.

#### Scenario: two environments rendering one name differently collide under root placement

- **WHEN** two environments of one repository render different content for the definition name `common-app` and
  `app_reg_def_process` runs for both with `root` placement
- **THEN** the run fails, the error names `common-app` and the repository-root location, and neither environment's
  rendering is written over the other

#### Scenario: the same pair of environments is served by env placement

- **WHEN** the same repository sets `app_reg_defs_placement: env` and `app_reg_def_process` runs for both environments
- **THEN** each environment's `AppDefs/common-app.yml` holds that environment's own rendering

#### Scenario: dual placement fails on the shared write like root

- **WHEN** the same repository sets `app_reg_defs_placement: dual` and `app_reg_def_process` runs for both environments
- **THEN** the write to the repository-level `appdefs/common-app.yml` collides and the run fails, the same as under
  `root` placement

### Requirement: Switching from root to env placement requires every environment to be rebuilt

Because `env` placement removes a definition from the repository root as each environment is rebuilt, a repository
switching from `root` to `env` SHALL rebuild every environment before an external consumer can resolve definitions for
all of them. An environment not yet rebuilt has no per-environment directory, and the root copy of a definition is
removed as soon as the first environment producing that name is rebuilt.

#### Scenario: an environment not yet rebuilt has no definitions during the switch

- **WHEN** a repository switches from `root` to `env` placement and `app_reg_def_process` has run for one environment
  but not for a second environment that shares a definition name
- **THEN** the external lookup for the second environment misses both locations, and the run that resolves it fails
  with the missing definition named rather than resolving a stale root copy

### Requirement: A multi-environment run fails on a shared root-pair collision

Under `root` and `dual` placement every environment of a multi-environment run writes the one repository root
`appdefs/` and `regdefs/` pair, so two environments that render a definition name differently write the same file. The
run SHALL fail on that collision, naming the definition and the repository-root location. The run SHALL NOT resolve the
collision by keeping one rendering over the other.

#### Scenario: a root collision fails a multi-environment run

- **WHEN** `ENV_NAMES` lists two environments that render different content for the definition name `common-app`, and
  the run executes under `root` placement
- **THEN** the run fails, and the error names `common-app` and the repository-root location as colliding

#### Scenario: a root collision is not resolved by a silent winner

- **WHEN** the two environments render `common-app` differently under `root` placement in one multi-environment run
- **THEN** the run fails rather than writing either rendering over the other, so no environment silently receives the
  other environment's rendering

#### Scenario: identical renderings do not collide

- **WHEN** two environments render `common-app` identically under `root` placement in one multi-environment run
- **THEN** the run completes without failure, and `appdefs/common-app.yml` holds that shared rendering

#### Scenario: dual placement fails on the root collision like root

- **WHEN** `ENV_NAMES` lists two environments that render `common-app` differently, and the run executes under `dual`
  placement
- **THEN** the run fails and the error names `common-app` as colliding at the repository root, the same as under `root`
  placement

#### Scenario: env placement has no shared file to collide on

- **WHEN** `ENV_NAMES` lists two environments that render `common-app` differently, and the run executes under `env`
  placement
- **THEN** the run completes without failure, each environment's `AppDefs/common-app.yml` holds that environment's own
  rendering, and no repository-root copy of `common-app` is written for either
