# ADR-0017: Reconcile the saved deploy state to the rendered namespace topology

Status: Proposed

## Context and problem statement

An operator removes or renames a namespace in the Environment Template and triggers a deploy. The saved
deploy state still carries the old namespace: in LEGACY (SD-driven) mode the instance pipeline fails
outright, because it builds the Deploy Plan from a committed Solution Descriptor that still names a
deployPostfix the template no longer renders; in the GITLAB_DEPLOY (APPLICATION_VERSIONS-driven) mode nothing
fails, but the saved Deploy Plan silently gains a second entry for the renamed namespace and never loses the
removed one, so the record drifts from reality with no path back. The LEGACY failure reaches production, and the
only workaround today is to hand-edit the Solution Descriptor and the Deploy Plan.

## Decision drivers

- The SD-driven pipeline fails hard on a stale deployPostfix, and the GITLAB_DEPLOY record accumulates
  duplicate entries that no operation cleans up.
- The Solution Descriptor's only consumer is the Deploy Plan it produces, so a Solution Descriptor that
  diverges from the Deploy Plan carries no value the Deploy Plan does not already carry.
- The operator's manual fix is to edit exactly these two objects.
- An automatic edit must not silently discard what the operator asked for in the current run.

## Considered options

- Option A — reconcile the saved deploy state to the rendered topology in both modes, editing the committed
  Solution Descriptor on removal.
- Option B — treat the Solution Descriptor as the operator's declaration and leave it untouched, letting the
  Deploy Plan be the deployable subset of it.
- Option C — fix only the SD-driven failure and leave the GITLAB_DEPLOY record to drift.

## Decision outcome

Chosen: Option A, because keeping the committed deploy state consistent with the rendered topology un-breaks
the SD-driven failure and stops the GITLAB_DEPLOY record from drifting, and a Solution Descriptor preserved as
a declaration carries nothing extra when it only feeds the Deploy Plan.

Reconciliation runs when the namespaces were re-rendered from the template, before the current run's incoming
data is merged into the saved state, so only the remainder from previous operations is reconciled:

- A renamed namespace, whose deployPostfix still resolves, has its stale Deploy Plan entries brought to the new
  namespace name — updated in place, or dropped when the current run already generates the entry under the new
  name; the Solution Descriptor is left unchanged because its deployPostfix still resolves.
- A removed namespace, whose deployPostfix no longer resolves, has its Deploy Plan entries dropped and its
  application removed from the committed Solution Descriptor.
- An application the operator passes in the current run into a namespace that is not rendered remains a loud
  error, rather than being silently dropped.
- When the rendered namespace set is empty while the saved state still references namespaces, the run stops
  instead of treating every namespace as removed.

## Pros and cons of the options

### Option A — reconcile both, edit the Solution Descriptor (chosen)

- Good, because it un-breaks the SD-driven failure and keeps the Deploy Plan a correct record in both modes —
  the record that warmup, CLEAN, the next deploy's merge base, and any external consumer read.
- Good, because it automates exactly the hand-edit operators perform today.
- Neutral, because removal and rename become two distinct actions — drop versus rename-in-place — told apart
  by whether the deployPostfix still resolves.
- Bad, because EnvGene now edits the operator's committed Solution Descriptor; if a removal was a mistake and
  the namespace is restored, the application must be declared again.
- Bad, because the removed namespace's Effective Set still deploys until it is decommissioned, and CLEAN can no
  longer target a namespace a deploy already removed, so decommissioning stays an unsolved concern.

### Option B — leave the Solution Descriptor as a declaration

- Good, because it preserves the operator's declaration, and a mistaken removal self-heals when the namespace
  returns.
- Bad, because it gives up consistency between the Deploy Plan and the Solution Descriptor and repeats the
  warning every run; since the Solution Descriptor only feeds the Deploy Plan, a declaration that cannot be
  realized while the namespace is gone carries no benefit to weigh against the lost consistency.

### Option C — SD-driven only

- Good, because it is the smaller change and stops the production failure.
- Bad, because it leaves the GITLAB_DEPLOY Deploy Plan accumulating duplicate entries with no cleanup path — an
  inconsistent record in one of the two modes.

## Consequences

- Positive: the SD-driven failure is fixed, and the saved Deploy Plan stays a correct record in both modes.
- Negative: EnvGene edits the committed Solution Descriptor on removal, so a removal mistaken and then reverted
  loses the application declaration, which the operator must restate.
- Negative: decommissioning the removed namespace's Effective Set is still unsolved — it keeps deploying until a
  separate mechanism removes it, and CLEAN cannot target a namespace a deploy already removed.

## More information

- Specs: [namespace-topology-reconciliation](/openspec/changes/reconcile-namespace-removal/specs/namespace-topology-reconciliation/spec.md)
- Proposal: [reconcile-namespace-removal](/openspec/changes/reconcile-namespace-removal/proposal.md)
