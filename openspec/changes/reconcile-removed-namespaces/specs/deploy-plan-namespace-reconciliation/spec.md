# Spec Delta

## Purpose

This capability defines how the saved Deploy Plan and the Deploy Plan built from the Solution Descriptor follow
a namespace that is removed or renamed in the Environment Template, so the Instance pipeline neither fails nor
keeps stale or duplicate entries.

## ADDED Requirements

### Requirement: The namespace map is computed once per run by one step

The step `deploy_postfix_namespace_map` SHALL be the only step that computes the namespace map of a run, every
later step SHALL read the map it computed, and it SHALL run for `GITLAB_DEPLOY` with `OPERATION_TYPE: DEPLOY`
and for every `LEGACY` run, and SHALL NOT run for `OPERATION_TYPE: CLEAN`.

#### Scenario: LEGACY run with ENV_BUILDER

- **WHEN** a `LEGACY` run with `ENV_BUILDER: true` and an incoming SD starts
- **THEN** the step `deploy_postfix_namespace_map` has status `SUCCESS` in the `EnvPrepareReport`, and the
  Environment Template is rendered for the namespace map once in the run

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

#### Scenario: GITLAB_DEPLOY run does not read sd.yaml

- **WHEN** a `GITLAB_DEPLOY` run with `OPERATION_TYPE: DEPLOY` starts after a namespace is removed, and the
  committed `sd.yaml` has an application of that namespace
- **THEN** the committed `sd.yaml` is the same as before the run, and the merged `deploy-plan.yml` has no entry
  of that namespace

### Requirement: The saved Deploy Plan is reconciled with the rendered namespaces on every run

In the step `reconcile_deploy_plan`, right after `deploy_postfix_namespace_map` and before the Solution
Descriptor is processed, the Instance pipeline SHALL reconcile the saved `deploy-plan.yml` with the namespace
map of this run, whether or not an SD comes in this run, for
both `LEGACY` and `GITLAB_DEPLOY`, and SHALL NOT reconcile it for `OPERATION_TYPE: CLEAN`.

#### Scenario: LEGACY run without an incoming SD after a namespace is removed

- **WHEN** a `LEGACY` run with `ENV_BUILDER: true` has no `SD_DATA` and no `SD_VERSION`, `deploy-plan.yml`
  exists, and one of its entries has a `deployPostfix` the Environment Template no longer renders
- **THEN** the run succeeds, `deploy-plan.yml` no longer has that entry, and the Effective Set is generated
  without it

#### Scenario: LEGACY run without an incoming SD after a namespace is renamed

- **WHEN** a `LEGACY` run with `ENV_BUILDER: true` has no incoming SD, and the Environment Template renders the
  `deployPostfix` of an entry of `deploy-plan.yml` under a new namespace name
- **THEN** that entry of `deploy-plan.yml` has the new namespace name and the Effective Set is generated for it

#### Scenario: GITLAB_DEPLOY run after a namespace is removed

- **WHEN** a `GITLAB_DEPLOY` run with `OPERATION_TYPE: DEPLOY` starts, and an entry of the saved
  `deploy-plan.yml` has a `deployPostfix` the Environment Template no longer renders
- **THEN** the merged `deploy-plan.yml` no longer has that entry

#### Scenario: GITLAB_DEPLOY run after a namespace is renamed

- **WHEN** a `GITLAB_DEPLOY` run with `OPERATION_TYPE: DEPLOY` starts, and the Environment Template renders the
  `deployPostfix` of a saved entry under a new namespace name
- **THEN** the merged `deploy-plan.yml` has one entry of that application, in the new namespace

#### Scenario: CLEAN run

- **WHEN** a run has `OPERATION_TYPE: CLEAN`
- **THEN** the step `reconcile_deploy_plan` has status `SKIPPED` and `deploy-plan.yml` is changed only by
  the cleanup of `NAMESPACE_NAMES`

#### Scenario: Rendered namespace set is empty

- **WHEN** the Environment Template renders no namespace and the saved `deploy-plan.yml` has entries
- **THEN** the run fails with an error that names the empty namespace set, and `deploy-plan.yml` is unchanged

### Requirement: A renamed entry does not duplicate an entry already in the new namespace

When the saved Deploy Plan has an entry of an application in the old namespace of a renamed `deployPostfix`
and an entry of the same application in the new namespace, the reconciliation SHALL keep the entry already in
the new namespace and SHALL drop the renamed one, with a warning.

#### Scenario: Environment already affected by the duplicate

- **WHEN** the saved `deploy-plan.yml` has `app:1.0` in namespace `env-core-old` and `app:2.0` in namespace
  `env-core`, both with `deployPostfix: core`, and the Environment Template renders `core` as `env-core`
- **THEN** `deploy-plan.yml` has one entry of `app`, `app:2.0` in `env-core`, and the run logs a warning that
  names the dropped entry

### Requirement: A Blue-Green entry stays on its side

For a `deployPostfix` the Environment Template renders as an origin and peer pair, the reconciliation SHALL keep
an entry whose namespace is the new origin or the new peer, and SHALL NOT choose the side of a saved entry by
`BG_NS_TARGET`, which names the side of the deploy of this run, not of the saved entry.

#### Scenario: Blue-Green pair unchanged

- **WHEN** the saved `deploy-plan.yml` has `app:1.0` in `env-bss-origin` and `app:1.1` in `env-bss-peer`, both
  with `deployPostfix: bss`, and the Environment Template renders `bss` as origin `env-bss-origin` and peer
  `env-bss-peer`
- **THEN** both entries stay as they are

#### Scenario: Deploy to one side leaves the saved entry of the other side

- **WHEN** the saved `deploy-plan.yml` has `app:1.0` in `env-bss-origin`, the pair is unchanged, and a
  `GITLAB_DEPLOY` run with `BG_NS_TARGET: PEER` deploys `app:1.1`
- **THEN** `deploy-plan.yml` has `app:1.0` in `env-bss-origin` and `app:1.1` in `env-bss-peer`

### Requirement: A renamed Blue-Green side keeps its entries on the same side

When the Environment Template renames the origin or the peer namespace of a `deployPostfix`, the reconciliation
SHALL find the side of a saved entry by its namespace in the BG Domain (`bg_domain.yml`) committed by the
previous run, and SHALL give the entry the new name of that side, with a warning.

#### Scenario: Peer renamed

- **WHEN** the committed `bg_domain.yml` has origin `env-bss-origin` and peer `env-bss-peer`, the saved
  `deploy-plan.yml` has `app:1.0` in `env-bss-peer`, and the Environment Template renders peer as
  `env-bss-peer-new`
- **THEN** the entry is `app:1.0` in `env-bss-peer-new`, and the run logs a warning that names the old and the
  new namespace

#### Scenario: Origin renamed

- **WHEN** the committed `bg_domain.yml` has origin `env-bss-origin` and peer `env-bss-peer`, the saved
  `deploy-plan.yml` has `app:1.0` in `env-bss-origin`, and the Environment Template renders origin as
  `env-bss-origin-new`
- **THEN** the entry is `app:1.0` in `env-bss-origin-new`

#### Scenario: Both sides renamed

- **WHEN** the committed `bg_domain.yml` has origin `env-bss-origin` and peer `env-bss-peer`, the saved
  `deploy-plan.yml` has `app:1.0` in `env-bss-origin` and `app:1.1` in `env-bss-peer`, and the Environment
  Template renders origin as `env-bss-blue` and peer as `env-bss-green`
- **THEN** `deploy-plan.yml` has `app:1.0` in `env-bss-blue` and `app:1.1` in `env-bss-green`

#### Scenario: Deploy to the renamed side after the rename

- **WHEN** peer is renamed from `env-bss-peer` to `env-bss-peer-new`, the saved `deploy-plan.yml` has `app:1.0`
  in `env-bss-peer`, and a `GITLAB_DEPLOY` run with `BG_NS_TARGET: PEER` deploys `app:1.1`
- **THEN** `deploy-plan.yml` has one entry of `app` on peer, `app:1.1` in `env-bss-peer-new`

### Requirement: A renamed Blue-Green entry does not duplicate an entry already on the new side

When the saved Deploy Plan has an entry of an application in the old namespace of a renamed side and an entry
of the same application in the new namespace of that side, the reconciliation SHALL keep the entry already in
the new namespace and SHALL drop the renamed one, with a warning.

#### Scenario: Environment already affected by the duplicate on peer

- **WHEN** the committed `bg_domain.yml` has peer `env-bss-peer`, the saved `deploy-plan.yml` has `app:1.0` in
  `env-bss-peer-old` and `app:1.0` in `env-bss-peer`, and the Environment Template renders peer as
  `env-bss-peer`
- **THEN** `deploy-plan.yml` has one entry of `app` on peer, in `env-bss-peer`, and the run logs a warning that
  names the dropped entry

### Requirement: A Blue-Green entry whose side cannot be found is dropped

When the namespace of a saved entry is neither the new origin nor the new peer of its `deployPostfix`, and the
committed `bg_domain.yml` names it neither as origin nor as peer, the reconciliation SHALL drop the entry with
a warning that names the application, the namespace and the `deployPostfix`.

#### Scenario: Common namespace turned into a Blue-Green pair

- **WHEN** the saved `deploy-plan.yml` has `app:1.0` in `env-bss` with `deployPostfix: bss`, the committed
  Environment Instance has no `bg_domain.yml`, and the Environment Template now renders `bss` as origin
  `env-bss-origin` and peer `env-bss-peer`
- **THEN** `deploy-plan.yml` has no entry of `app`, and the run logs a warning that names `app:1.0`, `env-bss`
  and `bss`

#### Scenario: Saved entry older than the committed BG Domain

- **WHEN** the committed `bg_domain.yml` has peer `env-bss-peer-v2`, the saved `deploy-plan.yml` has `app:1.0`
  in `env-bss-peer-v1`, and the Environment Template renders peer as `env-bss-peer`
- **THEN** `deploy-plan.yml` has no entry of `app` in `env-bss-peer-v1`, and the run logs a warning that names
  it

### Requirement: A Blue-Green pair turned into a common namespace drops conflicting entries

When the Environment Template renders a `deployPostfix` that was an origin and peer pair as one namespace, the
reconciliation SHALL move an application that has an entry on one side only to that namespace, and SHALL drop
the entries of an application that has an entry on both sides, with a warning that asks to deploy it again,
because the saved Deploy Plan does not tell which of its versions is current.

#### Scenario: Pair turned into a common namespace, application on both sides

- **WHEN** the saved `deploy-plan.yml` has `app:1.0` in `env-bss-origin` and `app:1.1` in `env-bss-peer`, both
  with `deployPostfix: bss`, a `GITLAB_DEPLOY` run does not deploy `app`, and the Environment Template now
  renders `bss` as `env-bss`
- **THEN** `deploy-plan.yml` has no entry of `app`, and the run logs a warning that names both dropped entries
  and asks to pass `app` in `APPLICATION_VERSIONS`

#### Scenario: Pair turned into a common namespace, application deployed in the same run

- **WHEN** the saved `deploy-plan.yml` has `app:1.0` in `env-bss-origin` and `app:1.1` in `env-bss-peer`, the
  Environment Template now renders `bss` as `env-bss`, and a `GITLAB_DEPLOY` run deploys `app:1.2`
- **THEN** `deploy-plan.yml` has one entry of `app`, `app:1.2` in `env-bss`

#### Scenario: Pair turned into a common namespace, application on one side

- **WHEN** the saved `deploy-plan.yml` has `app:1.0` in `env-bss-origin` only, and the Environment Template
  now renders `bss` as `env-bss`
- **THEN** `deploy-plan.yml` has `app:1.0` in `env-bss`

### Requirement: A removed Blue-Green deployPostfix drops the entries of both sides

When the Environment Template no longer renders a `deployPostfix` that was an origin and peer pair, the
reconciliation SHALL drop the saved entries of both sides, with a warning per entry.

#### Scenario: Blue-Green namespace removed from the Template Descriptor

- **WHEN** the saved `deploy-plan.yml` has `app:1.0` in `env-bss-origin` and `app:1.1` in `env-bss-peer`, both
  with `deployPostfix: bss`, and the Template Descriptor no longer lists `bss`
- **THEN** `deploy-plan.yml` has no entry with `deployPostfix: bss`, and the run logs one warning per dropped
  entry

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
