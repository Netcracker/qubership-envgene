# Spec Delta

## Purpose

Keep the saved Deploy Plan and, in LEGACY (SD-driven) mode, the committed Solution Descriptor consistent with the
namespace topology that the current run rendered from the Environment Template, so that removing or renaming a
namespace neither fails the pipeline nor leaves a stale record.

## ADDED Requirements

### Requirement: Reconcile the saved Deploy Plan to the rendered namespace topology

In GITLAB_DEPLOY (APPLICATION_VERSIONS-driven) mode, before the Deploy Plan generated for the operation from
`APPLICATION_VERSIONS` is merged into the saved Deploy Plan, the pipeline SHALL bring the saved Deploy Plan in
line with the rendered namespace topology, leaving no entry under a removed namespace and no duplicate under a
renamed one.

#### Scenario: Renamed namespace, application not deployed this run

- **WHEN** a namespace is renamed in the Environment Template, its deployPostfix stays, and the application is
  not listed in `APPLICATION_VERSIONS` for this run
- **THEN** the saved Deploy Plan entry for that application names the new namespace, and a warning reports the
  rename

#### Scenario: Renamed namespace, application deployed this run, UniqForApp

- **WHEN** a namespace is renamed in the Environment Template, the application is listed in
  `APPLICATION_VERSIONS` for this run, and `generationType` is UniqForApp
- **THEN** the saved Deploy Plan holds one entry for that application under the new namespace, with no
  duplicate under the old or the new namespace, and a warning reports the rename

#### Scenario: Renamed namespace, application deployed this run, UniqForVersion or UniqForRun

- **WHEN** a namespace is renamed in the Environment Template, the application is listed in
  `APPLICATION_VERSIONS` for this run, and `generationType` is UniqForVersion or UniqForRun
- **THEN** the saved Deploy Plan holds the application's entries under the new namespace, the entries carried
  over from the old namespace together with the entry generated this run, each `generationType` key once, with
  no duplicate under the old or the new namespace, and a warning reports the rename

#### Scenario: Removed namespace, application left over from previous operations

- **WHEN** a namespace is removed from the Environment Template and its application is not listed in
  `APPLICATION_VERSIONS` for this run
- **THEN** the saved Deploy Plan no longer holds an entry for that namespace, and a warning reports the removal

#### Scenario: Application kept under multiple entries

- **WHEN** a removed or renamed namespace has several saved Deploy Plan entries for one application, one per
  version or per run
- **THEN** every one of those entries is dropped or updated, leaving none under the old namespace

#### Scenario: Application reassigned to a different deployPostfix

- **WHEN** a deployPostfix is removed from the Environment Template while the application reappears under a
  different, still-rendered deployPostfix listed in `APPLICATION_VERSIONS` for this run
- **THEN** the saved Deploy Plan drops every entry under the removed deployPostfix and holds the application
  only under the new deployPostfix

### Requirement: Trim the committed Solution Descriptor in LEGACY mode

In LEGACY (SD-driven) mode, before the incoming Solution Descriptor is merged into it, the pipeline SHALL
remove from the committed Solution Descriptor every application whose deployPostfix is no longer rendered, so that building the
Deploy Plan from the Solution Descriptor completes. A rename that keeps the deployPostfix SHALL leave the
Solution Descriptor unchanged, because its deployPostfix still resolves to the new namespace name.

#### Scenario: Committed Solution Descriptor retains a removed namespace's application

- **WHEN** a namespace is removed from the Environment Template, the committed Solution Descriptor still lists
  its application, and the run merges an incoming Solution Descriptor that does not list it
- **THEN** that application is removed from the committed Solution Descriptor, a warning reports the removal,
  and the Deploy Plan is built without the build-from-Solution-Descriptor failure

#### Scenario: Rename keeps the deployPostfix

- **WHEN** a namespace is renamed in the Environment Template and its deployPostfix is unchanged
- **THEN** the committed Solution Descriptor is left unchanged and the built Deploy Plan names the new
  namespace

### Requirement: Reject a current-operation reference to an unrendered namespace

The pipeline SHALL fail the run with a clear error when an application the operator passes in the current
operation targets a namespace that the current run does not render, rather than silently dropping it.

#### Scenario: Operator passes an application for an unrendered namespace

- **WHEN** the operator passes an application whose deployPostfix is not rendered this run
- **THEN** the run fails with an error naming the unresolved deployPostfix, and the application is not silently
  removed

### Requirement: Reconcile only when the namespaces were re-rendered

The pipeline SHALL reconcile the saved state only on operations that re-render the namespaces from the
Environment Template — an environment rebuild or a GITLAB_DEPLOY deploy — and SHALL leave the saved state
untouched on operations that do not re-render, including CLEAN and blue-green operations.

#### Scenario: Operation that does not re-render the namespaces

- **WHEN** the operation does not re-render the namespaces from the Environment Template
- **THEN** the saved Deploy Plan and the Solution Descriptor are left unchanged by reconciliation

### Requirement: Stop on an empty rendered namespace set with saved references

The pipeline SHALL stop the run when the rendered namespace set is empty while the saved state still
references namespaces, rather than treating every referenced namespace as removed. When both the rendered set
and the saved state are empty, the run SHALL proceed.

#### Scenario: Empty rendered namespace set with saved references

- **WHEN** the rendered namespace set is empty and the saved Deploy Plan or Solution Descriptor still
  references namespaces
- **THEN** the run stops rather than dropping every referenced namespace

#### Scenario: Empty rendered namespace set and empty saved state

- **WHEN** the rendered namespace set is empty and the saved state references no namespaces
- **THEN** the run proceeds as a legitimately empty environment

### Requirement: Leave blue-green namespaces untouched

The pipeline SHALL not reconcile saved entries that belong to a blue-green namespace, whose deployPostfix
resolves to an origin and peer pair rather than a single namespace name.

#### Scenario: Blue-green namespace entry

- **WHEN** a saved Deploy Plan entry belongs to a blue-green namespace
- **THEN** reconciliation leaves that entry unchanged
