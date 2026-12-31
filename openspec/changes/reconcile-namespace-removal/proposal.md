# Proposal

## Why

When a namespace is deleted or renamed in the Environment Template, the saved Deploy Plan and Solution
Descriptor keep a reference to a deployPostfix that is no longer rendered: in LEGACY (SD-driven) mode the
instance pipeline fails while building the Deploy Plan, and in GITLAB_DEPLOY (APPLICATION_VERSIONS-driven) the
saved Deploy Plan silently accumulates stale and duplicate entries. The LEGACY failure reaches production and
forces operators to hand-edit these objects; the GITLAB_DEPLOY record diverges from reality with no cleanup path.

## What Changes

**Deploy Plan preparation (GITLAB_DEPLOY).** The operation's Deploy Plan is generated from
`APPLICATION_VERSIONS` and then merged into the saved Deploy Plan. Before that merge, the saved Deploy Plan is
reconciled against the freshly rendered namespace topology: entries of a renamed namespace are updated to the
new namespace name, and entries of a removed namespace are dropped. Every entry whose deployPostfix resolves
to the renamed or removed namespace is reconciled, not a single one.

**Solution Descriptor processing (LEGACY).** Before the incoming Solution Descriptor is merged into it, the
committed Solution Descriptor is trimmed of applications whose deployPostfix is no longer rendered, so building
the Deploy Plan no longer fails. Only the committed remainder is trimmed; an application passed in the current
operation (in `SD_DATA` or `SD_VERSIONS`) that targets a namespace which is not rendered remains a
loud error.

**When it runs.** The reconciliation runs only on operations that re-render the namespaces — an environment
rebuild. It does not run on CLEAN or on blue-green operations.

**Guard.** A rendered namespace set that is empty while saved applications still reference namespaces stops
the run, rather than treating every namespace as removed.

**Out.** Blue-green namespaces are left untouched. Decommissioning the removed namespace's Effective Set is
out of scope — see Impact.

## Capabilities

### New Capabilities

- `namespace-topology-reconciliation`: the saved Deploy Plan and, in LEGACY mode, the Solution
  Descriptor are kept consistent with the rendered namespace topology — renamed namespaces are updated,
  removed namespaces are dropped from the saved state, and a reference the operator passes this run to a
  namespace that is not rendered is rejected loudly.

### Modified Capabilities

<!-- No existing spec owns this behavior. -->

## Impact

- **Objects.** The saved Deploy Plan is updated or trimmed; on deletion the committed Solution Descriptor is
  edited automatically (an application the operator restored the namespace for would have to be declared
  again).
- **Modes.** LEGACY: the build-from-Solution-Descriptor failure is fixed. GITLAB_DEPLOY: no failure today, but
  the saved Deploy Plan stops accumulating stale and duplicate entries, keeping it a correct record for the
  operations that read it later (warmup, CLEAN, the next deploy's merge base) and for external consumers.
- **Operator-facing.** A warning is emitted when a namespace is removed or renamed. The removed namespace's
  Effective Set is not decommissioned by this change, and CLEAN can no longer target a namespace a deploy
  already removed — decommissioning is a separate, still-open concern.
- **Docs.** A feature document describes the reconciliation and the temporary state in which a removed
  namespace is dropped from the plan but its Effective Set still deploys until it is decommissioned.
