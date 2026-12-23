# Spec Delta

## Purpose

This capability defines how the saved Deploy Plan and the Deploy Plan built from the Solution Descriptor follow
a namespace that is removed or renamed in the Environment Template, so the Instance pipeline neither fails nor
keeps stale or duplicate entries.

## ADDED Requirements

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

### Requirement: The saved Deploy Plan is reconciled with the rendered namespaces on every run

Before the Solution Descriptor is processed, the Instance pipeline SHALL reconcile the saved `deploy-plan.yml`
with the namespaces the Environment Template renders in this run, whether or not an SD comes in this run, for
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
- **THEN** the saved `deploy-plan.yml` is not reconciled and the namespaces are not rendered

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

### Requirement: A Blue-Green entry keeps its side when its namespace is renamed

For a `deployPostfix` the Environment Template renders as an origin and peer pair, the reconciliation SHALL
keep an entry whose namespace is one of the pair, and SHALL give a renamed entry the new name of the same
side, found by the old name in the BG Domain (`bg_domain.yml`) committed by the previous run.

#### Scenario: Blue-Green entry unchanged

- **WHEN** the saved `deploy-plan.yml` has an entry in namespace `env-bss-peer` with `deployPostfix: bss`, and
  the Environment Template renders `bss` as origin `env-bss-origin` and peer `env-bss-peer`
- **THEN** the entry stays in `env-bss-peer`

#### Scenario: Blue-Green peer renamed

- **WHEN** the committed `bg_domain.yml` has origin `env-bss-origin` and peer `env-bss-peer`,
  the saved `deploy-plan.yml` has an entry in `env-bss-peer`, and the Environment Template now renders peer as
  `env-bss-peer-new`
- **THEN** the entry is in `env-bss-peer-new`, and the next deploy to peer does not add a second entry

#### Scenario: Blue-Green side cannot be found

- **WHEN** the namespace of a saved Blue-Green entry is neither the new origin nor the new peer, and the
  committed `bg_domain.yml` names it neither as origin nor as peer
- **THEN** the entry is dropped and the run logs a warning that names the entry and its namespace

### Requirement: The Deploy Plan built from the committed SD skips a removed namespace

When the Deploy Plan is built from the committed `sd.yaml`, an application whose `deployPostfix` the
Environment Template no longer renders SHALL be skipped with a warning, and `sd.yaml` SHALL NOT be changed.

#### Scenario: LEGACY run with an incoming SD after a namespace is removed

- **WHEN** a `LEGACY` run with an incoming SD and `basic-merge` builds the Deploy Plan, and the committed
  `sd.yaml` has an application whose `deployPostfix` is no longer rendered
- **THEN** the run succeeds, `deploy-plan.yml` has no entry of that application, `sd.yaml` still lists it, and
  the run logs a warning that names the application and its `deployPostfix`

#### Scenario: Migration of the committed SD after a namespace is removed

- **WHEN** a `LEGACY` run without an incoming SD finds `sd.yaml` and no `deploy-plan.yml`, and `sd.yaml` has an
  application whose `deployPostfix` is no longer rendered
- **THEN** the run succeeds and `deploy-plan.yml` is written without that application

### Requirement: An incoming SD application with an unrendered deployPostfix fails unless the template removed it

An application of the incoming SD whose `deployPostfix` the Environment Template does not render SHALL fail
the run with `basic-merge` and `replace`. With `basic-exclusion-merge` it SHALL be skipped with a warning when
the `deployPostfix` exists in the committed Environment Instance or in the saved `deploy-plan.yml`, and SHALL
fail the run when it exists in neither.

#### Scenario: Exclusion of an application of a removed namespace

- **WHEN** a `LEGACY` run with `SD_REPO_MERGE_MODE: basic-exclusion-merge` excludes an application whose
  `deployPostfix` is no longer rendered, and the committed Environment Instance still has the namespace of that
  `deployPostfix`
- **THEN** the run succeeds, the application is excluded from `sd.yaml`, the delta Deploy Plan has no entry of
  it, and the run logs a warning that names it

#### Scenario: Exclusion with a deployPostfix that never existed

- **WHEN** a `LEGACY` run with `SD_REPO_MERGE_MODE: basic-exclusion-merge` excludes an application whose
  `deployPostfix` is neither rendered, nor in the committed Environment Instance, nor in the saved
  `deploy-plan.yml`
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
