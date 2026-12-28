# Design

## Work map

<!-- One row per requirement or spec scenario the change owns:
     `behavior | spec/task | file or function in this repository | status | evidence`.
     Status is `tracked`, `new-in-repo` or `not-in-repo`. Verify `tracked` with `git ls-files` and
     evidence at the current commit. Any `not-in-repo` row is a scope finding and blocks the design. -->

## Approaches

<!-- 2-3 approaches with trade-offs and a recommendation; then each shape the brainstorm dropped, one line with the reason -->

## Decision

<!-- The chosen approach, who accepted it, and the ledger row of the design gate -->

## Contracts

<!-- One line per interface the change exposes or consumes, with an id: C-1 | provides | <what> | <shape>.
     Derived from proposal.md and the specs. Every id is covered by the plan. -->

## Order and Dependencies

<!-- What must be merged first, and what waits on this component. Required for an upstream design.md, which has no Decision -->

## Constraints

<!-- Constraints specific to this change, one line each. The envgene-code-review rules are not copied here -->

## Performance

<!-- On a performance-sensitive path (AGENTS.md, section Commands, Performance), three lines:
     - Base: how the code that the change replaces runs: what runs in parallel, its limits and the settings that
       set them, the slow work per item (requests, processes, file reads and renders), each
       with its file:line.
     - Decision: the same for the chosen approach, and any trade-off against the Base the developer accepted.
     - Check: the devtools/perf/ scenario that verify runs, or `new: <name>` when this change adds one, and the budget:
       the percent the head may be slower than the base, 10 by default. A higher one names
       the reason and the developer who accepted it.
     Not on one: the one line `Not on a performance-sensitive path.` -->

## Out of Scope

<!-- What is deliberately not done -->

## Open Questions

<!-- Only items that do not change the specs, the approach or the tasks. Omit if none. -->
