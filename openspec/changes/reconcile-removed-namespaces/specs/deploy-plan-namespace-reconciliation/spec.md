# Spec Delta

## Purpose

This capability defines how the saved Deploy Plan and the Deploy Plan built from the Solution Descriptor follow
a namespace that is removed or renamed in the Environment Template, so the Instance pipeline neither fails nor
keeps stale or duplicate entries.

## ADDED Requirements

### Requirement: The namespace map is computed once per run by one step

The step `deploy_postfix_namespace_map` SHALL be the only step that renders the Environment Template for the namespace
map, and in a `DEPLOY` run the later steps SHALL take the namespaces of this run from its map. Only the Blue-Green pairs
to leave unchanged come from the committed Environment Instance. It SHALL run for `OPERATION_TYPE: DEPLOY` in both
`GITLAB_DEPLOY` and `LEGACY`, and SHALL NOT run for `OPERATION_TYPE: CLEAN` or `BGD`.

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

### Requirement: In LEGACY the committed Solution Descriptor follows the removed namespaces

In a `LEGACY` run with `OPERATION_TYPE: DEPLOY`, the step `reconcile_deploy_plan` SHALL remove from the committed
`sd.yaml` every application whose `deployPostfix` is not in the namespace map of this run, with a warning that
names the application and the `deployPostfix`, after the incoming SD is merged into it, unless the map is empty.
`sd.yaml` and `deploy-plan.yml` then list the same applications.

#### Scenario: LEGACY run without an incoming SD

- **WHEN** a `LEGACY` run with `ENV_BUILDER: true` and no incoming SD starts, `deploy-plan.yml` exists, and the
  namespace of `billing:1.0` is removed from the Environment Template
- **THEN** neither `sd.yaml` nor `deploy-plan.yml` has `billing:1.0`

#### Scenario: LEGACY run with an incoming SD

- **WHEN** a `LEGACY` run with `SD_REPO_MERGE_MODE: basic-merge` brings `app2:1.0` for `deployPostfix` `core`, and the
  committed `sd.yaml` has `app1:1.0` for `deployPostfix` `billing`, which is no longer rendered
- **THEN** the run succeeds, and both `sd.yaml` and `deploy-plan.yml` list only `app2:1.0`

#### Scenario: Migration of the committed SD

- **WHEN** a `LEGACY` run without an incoming SD finds `sd.yaml` and no `deploy-plan.yml`, and `sd.yaml` has an
  application whose `deployPostfix` is no longer rendered
- **THEN** the run succeeds, and neither `sd.yaml` nor the new `deploy-plan.yml` has that application

#### Scenario: Renamed namespace

- **WHEN** a namespace is renamed and its `deployPostfix` stays
- **THEN** `sd.yaml` is unchanged, because it holds the `deployPostfix` and not the namespace name

#### Scenario: Environment not built yet

- **WHEN** a `LEGACY` run with `ENV_BUILDER: false` has an empty namespace map, and `sd.yaml` has applications
- **THEN** `sd.yaml` is unchanged

### Requirement: GITLAB_DEPLOY does not change the Solution Descriptor

A `GITLAB_DEPLOY` run SHALL NOT change the committed `sd.yaml`, because it does not build the Deploy Plan from it.

#### Scenario: GITLAB_DEPLOY run after a namespace is removed keeps sd.yaml

- **WHEN** a `GITLAB_DEPLOY` run with `OPERATION_TYPE: DEPLOY` starts after a namespace is removed, and the
  committed `sd.yaml` has an application of that namespace
- **THEN** the committed `sd.yaml` is the same as before the run

### Requirement: A run that ignores the committed SD is not reconciled

A `LEGACY` run without an incoming SD and with `use_committed_sd: false` SHALL skip the step `reconcile_deploy_plan`,
because it uses neither `sd.yaml` nor `deploy-plan.yml`.

#### Scenario: LEGACY run that ignores the committed SD

- **WHEN** a `LEGACY` run has no incoming SD, `use_committed_sd` is `false`, and the namespace of an application of
  `sd.yaml` and `deploy-plan.yml` is removed from the Environment Template
- **THEN** the step `reconcile_deploy_plan` has status `SKIPPED`, and both files are the same as before the run

### Requirement: The saved Deploy Plan is reconciled with the rendered namespaces on every deploy run

In the step `reconcile_deploy_plan`, after `process_sd` and before the Deploy Plan is built or merged, the Instance
pipeline SHALL compare the `namespace` of every saved entry of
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

#### Scenario: Several entries of one application

- **WHEN** the saved `deploy-plan.yml` has several entries of one application, by version or by run, in a namespace
  that is removed or renamed
- **THEN** every one of these entries is dropped

#### Scenario: Application moved to another rendered deployPostfix

- **WHEN** an application is moved to another `deployPostfix`, and the namespace of its saved entry is still rendered
- **THEN** the reconciliation keeps the saved entry

### Requirement: A renamed namespace is a removed namespace and a new one

When the `deployPostfix` of a saved entry is rendered under a new namespace name, the reconciliation SHALL drop
the entry in the old namespace in both `GITLAB_DEPLOY` and `LEGACY`, and SHALL log a warning that names the old and
the new namespace. In `GITLAB_DEPLOY` the entry in the new namespace appears when the application is deployed.

#### Scenario: LEGACY run with an incoming SD after a rename

- **WHEN** a `LEGACY` run with `ENV_BUILDER: true` brings an SD, and the Environment Template renders the
  `deployPostfix` of the applications of `sd.yaml` under a new namespace name
- **THEN** `deploy-plan.yml` has these applications only in the new namespace, with the versions of the merged
  `sd.yaml`, whether or not the incoming SD lists them

#### Scenario: GITLAB_DEPLOY run after a rename, application not deployed

- **WHEN** a `GITLAB_DEPLOY` run with `OPERATION_TYPE: DEPLOY` starts, the Environment Template renders the
  `deployPostfix` of a saved entry under a new namespace name, and `APPLICATION_VERSIONS` does not list its
  application
- **THEN** the merged `deploy-plan.yml` has no entry of that application

#### Scenario: GITLAB_DEPLOY run after a rename, application deployed

- **WHEN** a `GITLAB_DEPLOY` run with `OPERATION_TYPE: DEPLOY` starts, the Environment Template renders the
  `deployPostfix` of a saved entry under a new namespace name, and `APPLICATION_VERSIONS` lists its application
- **THEN** the merged `deploy-plan.yml` has the entry of this run in the new namespace, and no entry in the old one

### Requirement: A reused deployPostfix is treated as a rename

Another namespace that takes over the `deployPostfix` of a removed one SHALL be treated as a rename, because the
pipeline cannot tell the two apart. This is known and accepted behavior.

#### Scenario: Another namespace takes over the deployPostfix

- **WHEN** the namespace of a saved entry is removed, and the Environment Template renders another namespace under the
  same `deployPostfix`
- **THEN** the entry in the old namespace is dropped, and the warning names both namespaces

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
  names the old and the new namespace

### Requirement: Blue-Green entries are not reconciled

The reconciliation SHALL leave a saved entry unchanged when its namespace is the origin or the peer of the
committed BG Domain (`bg_domain.yml`), or when the Environment Template renders its `deployPostfix` as an origin
and peer pair. It SHALL leave an application of `sd.yaml` unchanged when the committed Environment Instance has its
`deployPostfix` as an origin and peer pair.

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

### Requirement: A changed generationType replaces the saved entries on deploy

A `GITLAB_DEPLOY` deploy SHALL drop a saved entry when the delta Deploy Plan has the same application and `namespace`
only with another `generationType`, and SHALL log a warning that names the dropped entry. All other saved entries SHALL
stay.

#### Scenario: The Application Definition no longer sets the generation type

- **WHEN** the saved `deploy-plan.yml` has `app:1.0` in `env-core` with `UniqForVersion`, and a run deploys `app:2.0`
  there, whose Application Definition no longer has `netcracker.com/argo-app-generation-type`
- **THEN** `deploy-plan.yml` has one entry of `app` in `env-core`, `app:2.0` with `UniqForApp`, and the run logs a
  warning that names the dropped `app:1.0`

#### Scenario: Entries of both types left by an earlier run

- **WHEN** the saved `deploy-plan.yml` has `app` in `env-core` with `UniqForVersion` and with `UniqForApp`, and a run
  deploys `app` there with `UniqForApp`
- **THEN** only the entry with `UniqForApp` stays

#### Scenario: Several runs with UniqForRun

- **WHEN** the saved `deploy-plan.yml` has an entry of `app` with `UniqForRun`, and a run deploys `app` again with
  `UniqForRun` in the same namespace
- **THEN** both entries stay, each with its own `generationId`

#### Scenario: Application not deployed in this run

- **WHEN** the saved `deploy-plan.yml` has `other:1.0` with `UniqForVersion`, and a run deploys only `app`
- **THEN** the entry of `other` stays as it is

### Requirement: An unrendered deployPostfix in the incoming SD is skipped

An application of the incoming SD whose `deployPostfix` is not in the namespace map SHALL be skipped with a warning
in every merge mode, and SHALL be neither in `sd.yaml` nor in the Deploy Plan after the run. A mistyped
`deployPostfix` gets the same warning, because the pipeline cannot tell it from a namespace that the Environment
Template removed. This is known and accepted behavior.

#### Scenario: Exclusion of an application of a removed namespace

- **WHEN** a `LEGACY` run with `SD_REPO_MERGE_MODE: basic-exclusion-merge` excludes `billing:1.0`, and the namespace
  of `billing` is no longer rendered
- **THEN** the run succeeds, neither `sd.yaml` nor the Deploy Plan has `billing:1.0`, the delta Deploy Plan has no
  entry of it, and the run logs a warning that names it

#### Scenario: Exclusion after an earlier run already removed the application

- **WHEN** an earlier run removed `billing:1.0` from the Environment Instance, `deploy-plan.yml`, and `sd.yaml`, and a
  run with `SD_REPO_MERGE_MODE: basic-exclusion-merge` excludes `billing:1.0`
- **THEN** the run succeeds and logs a warning that names it

#### Scenario: Unrendered deployPostfix with basic-merge

- **WHEN** a `LEGACY` run with `SD_REPO_MERGE_MODE: basic-merge` brings an application with a `deployPostfix`
  the Environment Template does not render, and the committed `sd.yaml` has `app1:1.0` for a rendered one
- **THEN** the run succeeds, both `sd.yaml` and `deploy-plan.yml` list only `app1:1.0`, and the run logs a warning
  that names the skipped application

#### Scenario: Unrendered deployPostfix in the first SD of an environment

- **WHEN** a `LEGACY` run brings the first SD of an environment that has no `sd.yaml` yet, and one of its two
  applications has a `deployPostfix` the Environment Template does not render
- **THEN** the run succeeds, and both `sd.yaml` and `deploy-plan.yml` list only the other application

#### Scenario: No rendered deployPostfix with replace

- **WHEN** a `LEGACY` run with `SD_REPO_MERGE_MODE: replace` brings an SD in which no `deployPostfix` is rendered
- **THEN** the run succeeds, `sd.yaml` and `deploy-plan.yml` have no application, and the run logs a warning that
  names every skipped one
