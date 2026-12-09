# Ledger: sbom-cache-toggle

| time (UTC) | stage | command | exit | result |
| --- | --- | --- | --- | --- |
| 2026-12-08 15:33 | propose | `git rev-parse --short HEAD` | 0 | start of the adoption run; base main @ 8391240b8; consolidated @ 1e9d33915 |
| 2026-12-08 15:33 | propose | - | - | permissions: commit yes, push yes, PR yes (popoveugene, chat) |
| 2026-12-08 15:33 | propose | - | - | owner: `/openspec/changes/` @miyamuraga; code @chethana-shastry-p @GlimmerCape @miyamuraga @ormig; `/docs/` @popoveugene (CODEOWNERS) |
| 2026-12-08 15:33 | propose | - | - | decision: adoption of out-of-flow work (Variant B). Spec, ADR-0016 and glossary authored in PR #1954 (popoveugene); implementation authored out of flow in PR #1987 (Alex-tolch). Code quality is not re-reviewed; only conformance to the proposal, delta spec and ADR-0016 is validated. design.md and plan.md are not reconstructed; tasks.md records the delivered implementation |
| 2026-12-08 15:33 | propose | - | - | decision: consolidate onto `feature/sbom_cache_toggle` (PR #1987) by merging PR #1954; close PR #1954 as superseded; one PR carries spec, code, docs and the archive commit (popoveugene, chat) |
| 2026-12-08 15:33 | propose | `git merge --no-ff pr-1954` | 0 | merged spec, ADR-0016, glossary into the implementation branch; glossary.md resolved toward main (its restructured glossary already covers SBOM and Deployment Descriptor; the #1954 glossary additions are superseded) @ 1e9d33915 |
| 2026-12-08 15:36 | review | envgene-reviewer (conformance scope) | - | CONFORMS @ 1e9d33915; 0 critical, 0 important, 0 minor. All 4 spec requirements and every scenario SATISFIED against proposal, spec and ADR-0016; toggle instance-global (Option A); multi-env safe via per-worktree /sboms/. Not the review gate: awaiting the person's confirmation |
| 2026-12-08 15:44 | verify | `cd modules/envgene/envgenehelper && pytest` | 0 | 271 passed, 0 failed @ e7dfa63d2; includes the change tests test_config_helper.py and test_git_helper.py |
| 2026-12-08 15:44 | verify | `pytest scripts/tests/effective_set/test_generate_sboms.py scripts/tests/effective_set/test_sboms_retention_policy.py` (PYTHONPATH=.:scripts, FULL_ENV_NAME=sdp-dev/env-1) | 0 | 17 passed @ e7dfa63d2 (the change tests) |
| 2026-12-08 15:44 | verify | `pytest scripts/tests/` (full) | 1 | 433 passed, 33 failed, 2 errors @ e7dfa63d2. baseline: every failure is a credential-store/SOPS test (creds_rotation, cloud_passport, env-build `*_through_store`, env_inventory_generation) and fails because the SOPS binary is absent in this environment, not from the change; the change touches no credential or crypto path. No new failure attributable to the change |
| 2026-12-08 15:44 | verify | `cd modules/envgene-shared/envgene_shared && pytest` | 1 | 97 passed, 35 failed @ e7dfa63d2; failures are test_crypt.py (SOPS binary absent), environmental, outside the change |
| 2026-12-08 16:20 | docs | - | - | decision: conformance review confirmed by popoveugene (chat); docs reviewed and approved by popoveugene (chat, docs owner) |
| 2026-12-08 16:20 | docs | `openspec validate sbom-cache-toggle --strict --no-interactive` | 0 | valid |
| 2026-12-08 16:20 | docs | - | - | 4 files updated (envgene-configs.md sbom_cache block, sbom.md "Disabling the SBOM cache", sbom-retention.md no-op note, glossary.md SBOM Cache term); discrepancy-audit: 0 contradictions (10 claims MATCH against code and schema) |
| 2026-12-08 16:20 | review | - | - | gate: review confirmed by popoveugene (chat); envgene-reviewer ready, 0 critical, 0 important, 0 minor |
| 2026-12-08 16:25 | verify | super-linter slim-v8.7.0 (RUN_LOCAL, FILTER_REGEX_INCLUDE on the 4 changed docs) | 0 | lint: markdownlint, textlint, codespell, gitleaks, merge-markers all pass @ a75290e5e; the Checkov/Prisma guidelines call failed on no network, not a lint finding; lychee not run locally (CI runs the full set on the PR) |
| 2026-12-08 16:25 | docs | - | - | gate: docs check passes @ a75290e5e; reviewing-docs no open findings (reviewed by popoveugene, docs owner), discrepancy-audit 0 contradictions, lint exit 0 |
| 2026-12-08 16:25 | finish | `git push origin sbom-cache-toggle-consolidated:feature/sbom_cache_toggle` | 0 | fast-forward 8469eade1..a75290e5e, no force; PR #1987 now carries the spec, ADR-0016, glossary, code, docs and flow artifacts |
| 2026-12-08 16:31 | archive | `openspec archive sbom-cache-toggle -y` | 0 | change moved to openspec/changes/archive/2026-12-08-sbom-cache-toggle/; spec applied to openspec/specs/sbom-generation-caching/spec.md (+4 requirements) |
| 2026-12-08 16:31 | archive | `openspec validate --all --strict --no-interactive` | 0 | 2 passed, 0 failed on the archive working tree over a75290e5e |
| 2026-12-08 16:31 | archive | - | - | gate: archived as the last commit of PR #1987; openspec validate --all --strict exit 0; the merge is a person's and gets posted to the PR |
