# Spec Delta

## Purpose

This capability defines how the saved Deploy Plan and the Deploy Plan built from the Solution Descriptor follow
a namespace that is removed or renamed in the Environment Template, so the Instance pipeline neither fails nor
keeps stale or duplicate entries. It also defines how `CLEAN` treats a namespace the template already removed.

## ADDED Requirements

### Requirement: The namespace map is computed once per run by one step

The step `deploy_postfix_namespace_map` SHALL be the only step that computes the namespace map of a run, every
later step SHALL read the map it computed, and it SHALL run for `OPERATION_TYPE: DEPLOY` in both `GITLAB_DEPLOY`
and `LEGACY`, and SHALL NOT run for `OPERATION_TYPE: CLEAN` or `BGD`.

#### Scenario: LEGACY run with ENV_BUILDER

- **WHEN** a `LEGACY` run with `ENV_BUILDER: true` and an incoming SD starts
- **THEN** the step `deploy_postfix_namespace_map` has status `SUCCESS` in the `EnvPrepareReport`, and the
  Environment Template is rendered for the namespace map once in the run

#### Scenario: LEGACY run that is not a deploy migrates the committed SD

- **WHEN** a `LEGACY` run with `OPERATION_TYPE: BGD` finds `sd.yaml` and no `deploy-plan.yml`, and the committed
  Environment Instance has namespaces
- **THEN** the step `deploy_postfix_namespace_map` has status `SKIPPED`, and `deploy-plan.yml` is built from
  `sd.yaml` with the namespaces of the committed Environment Instance

#### Scenario: CLEAN run keeps the committed namespace map

- **WHEN** a `GITLAB_DEPLOY` run has `OPERATION_TYPE: CLEAN`
- **THEN** the step `deploy_postfix_namespace_map` has status `SKIPPED`

### Requirement: The namespace map source depends on ENV_BUILDER

The step `deploy_postfix_namespace_map` SHALL render the Environment Template when `ENV_BUILDER` is `true` or
the run is `GITLAB_DEPLOY`, because `env_build` rebuilds the instance from it in this run, and otherwise SHALL
read the committed Environment Instance, which this run does not rebuild.

#### Scenario: LEGACY run without ENV_BUILDER

- **WHEN** a `LEGACY` run with `ENV_BUILDER: false` and an incoming SD starts, and the committed Environment
  Instance has namespaces
- **THEN** the step `deploy_postfix_namespace_map` has status `SUCCESS`, and the namespace map holds the
  `deployPostfix` and the `name` of every namespace of the committed Environment Instance

#### Scenario: LEGACY run without ENV_BUILDER on an environment not built yet

- **WHEN** a `LEGACY` run with `ENV_BUILDER: false` and an incoming SD starts, and the committed Environment
  Instance has no namespace
- **THEN** the run fails with an error that asks to run with `ENV_BUILDER: true`, as it does today, and the
  Environment Template is not rendered

### Requirement: The namespace map follows the Environment Template of this run

The namespace map that the reconciliation and the Deploy Plan read SHALL be rendered from the Environment
Template of this run: a namespace removed from the `namespaces` list of the Template Descriptor SHALL have no
`deployPostfix` key in it, and a namespace whose template renders a new `name` SHALL map its `deployPostfix` to
the new name.

#### Scenario: Namespace removed from the Template Descriptor

- **WHEN** a run with `ENV_BUILDER: true` renders an Environment Template whose Template Descriptor no longer
  lists the namespace of `deployPostfix` `bss`, and the committed Environment Instance still has it
- **THEN** `namespace-map.yml` has no `bss` key, and still maps every other rendered `deployPostfix`

#### Scenario: Namespace renamed in its template

- **WHEN** a run with `ENV_BUILDER: true` renders an Environment Template whose namespace template for
  `deployPostfix` `core` now renders `name: test-env-core-new`, and the committed Environment Instance has
  `test-env-core`
- **THEN** `namespace-map.yml` maps `core` to `test-env-core-new`

### Requirement: The Deploy Plan is reconciled, the Solution Descriptor is not

When a namespace is removed or renamed in the Environment Template, the Instance pipeline SHALL reconcile only
`deploy-plan.yml`, SHALL NOT change the committed `sd.yaml` for it, and SHALL generate the Effective Set from the
reconciled `deploy-plan.yml`.

#### Scenario: LEGACY run without an incoming SD keeps sd.yaml

- **WHEN** a `LEGACY` run with `ENV_BUILDER: true` and no incoming SD starts, the committed `sd.yaml` has an
  application whose `deployPostfix` is no longer rendered, and `deploy-plan.yml` exists
- **THEN** the committed `sd.yaml` is the same as before the run, `deploy-plan.yml` has no entry of that
  application, and the Effective Set has no folder for it

#### Scenario: LEGACY run with an incoming SD keeps the stale application in sd.yaml

- **WHEN** a `LEGACY` run with `SD_REPO_MERGE_MODE: basic-merge` brings `app2:1.0` for `deployPostfix` `core`,
  and the committed `sd.yaml` also has `app1:1.0` for `deployPostfix` `billing`, which is no longer rendered
- **THEN** `sd.yaml` lists `app1:1.0` and `app2:1.0`, `deploy-plan.yml` lists only `app2:1.0`, and the Effective
  Set is generated for `app2` only

#### Scenario: GITLAB_DEPLOY run keeps sd.yaml

- **WHEN** a `GITLAB_DEPLOY` run with `OPERATION_TYPE: DEPLOY` starts after a namespace is removed, and the
  committed `sd.yaml` has an application of that namespace
- **THEN** the committed `sd.yaml` is the same as before the run, and the merged `deploy-plan.yml` has no entry
  of that namespace

### Requirement: The saved Deploy Plan is reconciled with the rendered namespaces on every deploy run

In the step `reconcile_deploy_plan`, right after `deploy_postfix_namespace_map` and before the Solution
Descriptor is processed, the Instance pipeline SHALL compare the `namespace` of every saved entry of
`deploy-plan.yml` with the namespace names in the namespace map of this run, whether or not an SD comes in this
run, and SHALL do it for `OPERATION_TYPE: DEPLOY` only, in both `LEGACY` and `GITLAB_DEPLOY`.

#### Scenario: Every namespace is still rendered

- **WHEN** the namespace map of the run has the namespace of every saved entry
- **THEN** the entries of `deploy-plan.yml` stay as they are

#### Scenario: CLEAN run

- **WHEN** a run has `OPERATION_TYPE: CLEAN`
- **THEN** the step `reconcile_deploy_plan` has status `SKIPPED` and `deploy-plan.yml` is changed only by
  the cleanup of `NAMESPACE_NAMES`

#### Scenario: Rendered namespace set is empty

- **WHEN** the Environment Template renders no namespace and the saved `deploy-plan.yml` has entries
- **THEN** the run fails with an error that names the empty namespace set, and `deploy-plan.yml` is unchanged

### Requirement: The entries of a removed namespace are dropped

When neither the namespace nor the `deployPostfix` of a saved entry is rendered, the reconciliation SHALL drop
the entry in both `LEGACY` and `GITLAB_DEPLOY`, and SHALL log a warning that names the namespace and says that
the Environment Template no longer renders it.

#### Scenario: LEGACY run without an incoming SD after a namespace is removed

- **WHEN** a `LEGACY` run with `ENV_BUILDER: true` has no `SD_DATA` and no `SD_VERSION`, `deploy-plan.yml`
  exists, and one of its entries has a namespace and a `deployPostfix` the Environment Template no longer renders
- **THEN** the run succeeds, `deploy-plan.yml` no longer has that entry, and the Effective Set is generated
  without it

#### Scenario: GITLAB_DEPLOY run after a namespace is removed

- **WHEN** a `GITLAB_DEPLOY` run with `OPERATION_TYPE: DEPLOY` starts, and an entry of the saved
  `deploy-plan.yml` has a namespace and a `deployPostfix` the Environment Template no longer renders
- **THEN** the merged `deploy-plan.yml` no longer has that entry

### Requirement: A renamed namespace is a removed namespace and a new one

When the `deployPostfix` of a saved entry is rendered under a new namespace name, the reconciliation SHALL drop
the entry in the old namespace in both `GITLAB_DEPLOY` and `LEGACY`, and SHALL log a warning that names the old and
the new namespace. In `GITLAB_DEPLOY` the entry in the new namespace appears when the application is deployed.

#### Scenario: GITLAB_DEPLOY run after a rename, application not deployed

- **WHEN** a `GITLAB_DEPLOY` run with `OPERATION_TYPE: DEPLOY` starts, the Environment Template renders the
  `deployPostfix` of a saved entry under a new namespace name, and `APPLICATION_VERSIONS` does not list its
  application
- **THEN** the merged `deploy-plan.yml` has no entry of that application

#### Scenario: GITLAB_DEPLOY run after a rename, application deployed

- **WHEN** a `GITLAB_DEPLOY` run with `OPERATION_TYPE: DEPLOY` starts, the Environment Template renders the
  `deployPostfix` of a saved entry under a new namespace name, and `APPLICATION_VERSIONS` lists its application
- **THEN** the merged `deploy-plan.yml` has the entry of this run in the new namespace, and no entry in the old one

### Requirement: A LEGACY run adds the entries of the new namespace at once

A `LEGACY` run without an incoming SD deploys the whole environment, so for a renamed namespace the reconciliation
SHALL add an entry in the new namespace with the application version of the dropped one, unless the saved plan
already has the application in the new namespace.

#### Scenario: LEGACY run without an incoming SD after a namespace is renamed

- **WHEN** a `LEGACY` run with `ENV_BUILDER: true` has no incoming SD, and the Environment Template renders the
  `deployPostfix` of an entry of `deploy-plan.yml` under a new namespace name
- **THEN** `deploy-plan.yml` has no entry in the old namespace and has the entry of the same application version in
  the new one, `sd.yaml` is not read for it, and the Effective Set is generated for the new namespace

#### Scenario: LEGACY environment that already has both entries

- **WHEN** the saved `deploy-plan.yml` has `app:1.0` in namespace `env-core-old` and `app:2.0` in namespace
  `env-core`, both with `deployPostfix: core`, and a `LEGACY` run without an incoming SD renders `core` as
  `env-core`
- **THEN** `deploy-plan.yml` has one entry of `app`, `app:2.0` in `env-core`, and the run logs a warning that
  names the dropped entry

### Requirement: Blue-Green entries are not reconciled

The reconciliation SHALL leave a saved entry unchanged when its namespace is the origin or the peer of the
committed BG Domain (`bg_domain.yml`), or when the Environment Template renders its `deployPostfix` as an origin
and peer pair.

#### Scenario: Peer renamed

- **WHEN** the committed `bg_domain.yml` has peer `env-bss-peer`, the saved `deploy-plan.yml` has `app:1.0` in
  `env-bss-peer`, and the Environment Template renders peer as `env-bss-peer-new`
- **THEN** the entry stays `app:1.0` in `env-bss-peer`

#### Scenario: Blue-Green namespace removed from the Template Descriptor

- **WHEN** the saved `deploy-plan.yml` has entries in the origin and the peer of the committed `bg_domain.yml`,
  and the Template Descriptor no longer lists their `deployPostfix`
- **THEN** both entries stay as they are

### Requirement: The plan filter logs every entry it removes

The plan filter of the deployment plan generator (DPG) SHALL log every entry it removes, with the application
version, the namespace, and the `deployPostfix`.

#### Scenario: Entries excluded by namespace

- **WHEN** the filter runs with the namespace filter `!env-core` on a plan with two entries in `env-core` and one
  in `env-bss`
- **THEN** the log names the two entries of `env-core` and does not report the entry of `env-bss` as removed

### Requirement: CLEAN accepts a namespace that is absent from the Environment Instance

For `OPERATION_TYPE: CLEAN`, a name in `NAMESPACE_NAMES` that matches no namespace of the committed Environment
Instance SHALL NOT fail the run. The pipeline SHALL log a warning that names it, SHALL clean the other listed
namespaces, and SHALL remove the entries of the absent namespace from `deploy-plan.yml` when there are any.
A mistyped name gets the same warning, because the pipeline cannot tell it from a namespace that the Environment
Template removed. This is known and accepted behavior.

#### Scenario: CLEAN of a namespace the template removed

- **WHEN** a deploy run already removed the namespace `env-bss` from the Environment Instance and from
  `deploy-plan.yml`, and a `CLEAN` run has `NAMESPACE_NAMES: env-bss`
- **THEN** the run succeeds, the step `cleanup` has status `SUCCESS`, `deploy-plan.yml` is unchanged, and the run
  logs a warning that names `env-bss`

#### Scenario: CLEAN of a known and a mistyped namespace

- **WHEN** a `CLEAN` run has `NAMESPACE_NAMES: env-core;env-typo`, the Environment Instance has `env-core`, and it
  has no `env-typo`
- **THEN** the run succeeds, `deploy-plan.yml` has no entry of `env-core`, and the run logs a warning that names
  `env-typo`

#### Scenario: CLEAN of an environment without namespaces

- **WHEN** a `CLEAN` run has `NAMESPACE_NAMES: env-core`, the Environment Instance has no namespace, and the saved
  `deploy-plan.yml` has an entry in `env-core`
- **THEN** the run succeeds, the entry is removed, and the run logs a warning that names `env-core`

### Requirement: The Deploy Plan built from the committed SD skips a removed namespace

When the Deploy Plan is built from the committed `sd.yaml`, an application whose `deployPostfix` the
Environment Template no longer renders SHALL be skipped with a warning, and `sd.yaml` SHALL NOT be changed.

#### Scenario: LEGACY run with an incoming SD after a namespace is removed

- **WHEN** a `LEGACY` run with an incoming SD and `basic-merge` builds the Deploy Plan, and the committed
  `sd.yaml` has an application whose `deployPostfix` is no longer rendered
- **THEN** the run succeeds, `deploy-plan.yml` has no entry of that application, `sd.yaml` still lists it, and
  the run logs a warning that names the application and its `deployPostfix`

#### Scenario: Later run with an incoming SD after the environment was rebuilt without the namespace

- **WHEN** an earlier run with `ENV_BUILDER: true` removed the namespace of `deployPostfix` `billing` from the
  Environment Instance and from `deploy-plan.yml`, the committed `sd.yaml` still lists `billing:1.0`, and a
  `LEGACY` run with `ENV_BUILDER: false` and `basic-merge` brings an SD for another application
- **THEN** the run succeeds, `deploy-plan.yml` has no entry of `billing`, and the run logs a warning that names it

#### Scenario: Migration of the committed SD after a namespace is removed

- **WHEN** a `LEGACY` run without an incoming SD finds `sd.yaml` and no `deploy-plan.yml`, and `sd.yaml` has an
  application whose `deployPostfix` is no longer rendered
- **THEN** the run succeeds and `deploy-plan.yml` is written without that application

### Requirement: An incoming SD application with an unrendered deployPostfix fails unless the template removed it

An application of the incoming SD whose `deployPostfix` the Environment Template does not render SHALL fail
the run with `basic-merge` and `replace`. With `basic-exclusion-merge` it SHALL be skipped with a warning when
the `deployPostfix` exists in the committed Environment Instance, in the saved `deploy-plan.yml` or in the
committed `sd.yaml` as it was before this run, and SHALL fail the run when it exists in none of them.

#### Scenario: Exclusion of an application of a removed namespace

- **WHEN** a `LEGACY` run with `SD_REPO_MERGE_MODE: basic-exclusion-merge` excludes an application whose
  `deployPostfix` is no longer rendered, and the committed Environment Instance still has the namespace of that
  `deployPostfix`
- **THEN** the run succeeds, the application is excluded from `sd.yaml`, the delta Deploy Plan has no entry of
  it, and the run logs a warning that names it

#### Scenario: Exclusion after an earlier run already rebuilt the environment without the namespace

- **WHEN** an earlier run with `ENV_BUILDER: true` removed the namespace of `deployPostfix` `billing` from the
  Environment Instance and from `deploy-plan.yml`, the committed `sd.yaml` still lists `billing:1.0` for
  `billing`, and a `LEGACY` run with `SD_REPO_MERGE_MODE: basic-exclusion-merge` excludes `billing:1.0`
- **THEN** the run succeeds, `billing:1.0` is excluded from `sd.yaml`, and the run logs a warning that names it

#### Scenario: Exclusion with a deployPostfix that never existed

- **WHEN** a `LEGACY` run with `SD_REPO_MERGE_MODE: basic-exclusion-merge` excludes an application whose
  `deployPostfix` is neither rendered, nor in the committed Environment Instance, nor in the saved
  `deploy-plan.yml`, nor in the committed `sd.yaml`
- **THEN** the run fails with an error that names that `deployPostfix`

#### Scenario: Mistyped deployPostfix with basic-merge

- **WHEN** a `LEGACY` run with `SD_REPO_MERGE_MODE: basic-merge` brings an application with a `deployPostfix`
  the Environment Template does not render
- **THEN** the run fails with an error that names that `deployPostfix`

#### Scenario: Mistyped deployPostfix in the first SD of an environment

- **WHEN** a `LEGACY` run with `SD_REPO_MERGE_MODE: basic-merge` brings the first SD of an environment that has
  no `sd.yaml` yet, and an application of it has a `deployPostfix` the Environment Template does not render
- **THEN** the run fails with an error that names that `deployPostfix`

#### Scenario: Mistyped deployPostfix with replace

- **WHEN** a `LEGACY` run with `SD_REPO_MERGE_MODE: replace` brings an application with a `deployPostfix` the
  Environment Template does not render
- **THEN** the run fails with an error that names that `deployPostfix`
