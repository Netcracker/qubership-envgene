# Tasks

## 1. Deploy Plan reconciliation

- [ ] 1.1 In GITLAB_DEPLOY mode, reconcile the saved Deploy Plan against the namespace topology rendered this
  run before the Deploy Plan generated for the operation from `APPLICATION_VERSIONS` is merged into it: drop
  entries whose deployPostfix is no longer rendered; for an entry whose deployPostfix now resolves to a new
  namespace name, drop it when the application is in the generated Deploy Plan (which carries the new namespace)
  and otherwise update the entry's namespace, across every matching entry (including per-version and per-run
  entries). Verify: scenarios "Renamed namespace, application not deployed this run", "Renamed namespace,
  application deployed this run", "Removed namespace, application left over from previous operations",
  "Application kept under multiple entries", and "Application reassigned to a different deployPostfix" pass.

## 2. Solution Descriptor trim (LEGACY mode)

- [ ] 2.1 Trim the committed Solution Descriptor of applications whose deployPostfix is no longer rendered,
  before the incoming Solution Descriptor is merged, and leave a rename that keeps the deployPostfix untouched.
  Verify: scenarios "Committed Solution Descriptor retains a removed namespace's application" and "Rename keeps
  the deployPostfix" pass.
- [ ] 2.2 Preserve the loud error for an application the operator passes this run into an unrendered namespace
  (the trim touches only the committed remainder before the merge). Verify: scenario "Operator passes an
  application for an unrendered namespace" fails the run with the unresolved-deployPostfix error.

## 3. Trigger, authoritative map, and guards

- [ ] 3.1 Run reconciliation only on operations that re-render the namespaces (environment rebuild or
  GITLAB_DEPLOY deploy); leave the saved state untouched on CLEAN and blue-green operations. Verify: scenario
  "Operation that does not re-render the namespaces" passes.
- [ ] 3.2 Make the freshly template-rendered namespace map authoritative and available where the reconciliation
  runs (not the committed Environment Instance folders), and stop the run on an empty rendered set while saved
  references exist while proceeding on an empty set with empty saved state, coexisting with the existing
  map-missing guard. Verify: scenarios "Empty rendered namespace set with saved references" and "Empty rendered
  namespace set and empty saved state" pass.
- [ ] 3.3 Leave blue-green namespace entries untouched, recognizing a deployPostfix that resolves to an origin
  and peer pair. Verify: scenario "Blue-green namespace entry" passes.

## 4. Tests

- [ ] 4.1 Add tests covering every scenario in the delta spec, in both modes where the scenario applies. Verify:
  the new tests pass in the module test suites.

## 5. Documentation

- [ ] 5.1 Document the reconciliation and the temporary state it leaves — a removed namespace is dropped from
  the Deploy Plan and Solution Descriptor but its Effective Set still deploys until the namespace is
  decommissioned, and CLEAN can no longer target a namespace a deploy already removed. Verify: the feature
  document matches the delta spec and passes the documentation quality gates.
