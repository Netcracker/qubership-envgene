# Ledger: sbom-cache-toggle

| time (UTC) | stage | command | exit | result |
|---|---|---|---|---|
| 2026-12-08 15:33 | propose | `git rev-parse --short HEAD` | 0 | start of the adoption run; base main @ 8391240b8; consolidated @ 1e9d33915 |
| 2026-12-08 15:33 | propose | - | - | permissions: commit yes, push yes, PR yes (popoveugene, chat) |
| 2026-12-08 15:33 | propose | - | - | owner: `/openspec/changes/` @miyamuraga; code @chethana-shastry-p @GlimmerCape @miyamuraga @ormig; `/docs/` @popoveugene (CODEOWNERS) |
| 2026-12-08 15:33 | propose | - | - | decision: adoption of out-of-flow work (Variant B). Spec, ADR-0013 and glossary authored in PR #1954 (popoveugene); implementation authored out of flow in PR #1987 (Alex-tolch). Code quality is not re-reviewed; only conformance to the proposal, delta spec and ADR-0013 is validated. design.md and plan.md are not reconstructed; tasks.md records the delivered implementation |
| 2026-12-08 15:33 | propose | - | - | decision: consolidate onto `feature/sbom_cache_toggle` (PR #1987) by merging PR #1954; close PR #1954 as superseded; one PR carries spec, code, docs and the archive commit (popoveugene, chat) |
| 2026-12-08 15:33 | propose | `git merge --no-ff pr-1954` | 0 | merged spec, ADR-0013, glossary into the implementation branch; glossary.md resolved toward main (its restructured glossary already covers SBOM and Deployment Descriptor; the #1954 glossary additions are superseded) @ 1e9d33915 |
| 2026-12-08 15:36 | review | envgene-reviewer (conformance scope) | - | CONFORMS @ 1e9d33915; 0 critical, 0 important, 0 minor. All 4 spec requirements and every scenario SATISFIED against proposal, spec and ADR-0013; toggle instance-global (Option A); multi-env safe via per-worktree /sboms/. Not the review gate: awaiting person's ok |
