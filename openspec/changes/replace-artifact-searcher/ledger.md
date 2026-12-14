# Ledger: replace-artifact-searcher

| time (UTC) | stage | command | exit | result |
| --- | --- | --- | --- | --- |
| 2026-12-14 | propose | - | - | base branch feat/replace-artifact-searcher @ 4cea6a51f (Stage 1 already in code: RegDef models + auth in envgenehelper, common library pinned 2.1.1) |
| 2026-12-14 | propose | - | - | scope: Stage 2 only (developer decision, chat). Stage 1 treated as done, not re-specified |
| 2026-12-14 | propose | - | - | gap list re-verified against pinned qubership-pipelines-common-library 2.1.1: ordered multi-provider, bulk download, direct URL resolution with search fallback, download-by-URL, retries, snapshot metadata close gaps 1/4/5/6/7/10/11 of the prior impl-report; classifier and native in-memory download remain open |
| 2026-12-14 | propose | - | - | decisions (developer, chat): classifier out of scope; in-memory content served by download-to-file then read; AWS/GCP repository source deferred to component-design.md |
| 2026-12-14 | propose | - | - | capability: maven-artifact-resolution (new; openspec/specs/ empty, no modified capability) |
| 2026-12-14 | propose | - | - | no ADR: the swap is a bounded module replacement, rationale in proposal.md; the resolver gap analysis lives in docs/dev/designs/replace-artifact-searcher-impl-report.md |
| 2026-12-14 | propose | `openspec validate replace-artifact-searcher --strict --no-interactive` | not run | openspec CLI not installed in this environment; validation must run in CI or with the CLI before the gate |
| 2026-12-14 | propose | - | - | gate pending: proposal.md, specs/maven-artifact-resolution/spec.md, tasks.md written (uncommitted @ 4cea6a51f); awaiting propose gate approval |
| 2026-12-14 | design | - | - | work map written; library-side detection + AWS/GCP provider build are not-in-repo, scoped as the library release prerequisite (tasks 1.1, 1.2) |
| 2026-12-14 | design | - | - | decisions (krma0821, chat): approach A; AWS/GCP coordinates from new RegDef v2 fields; Nexus/Artifactory detection requested in the library; legacy Nexus browse-view fallback dropped and documented |
| 2026-12-14 | design | - | - | SCOPE CHANGE: design widens scope (regdef-v2.schema.json + a qubership-pipelines-common-library release), so the change returns to the propose gate; proposal.md, specs/registry-definition-v2, maven-artifact-resolution, and tasks.md updated to match |
| 2026-12-14 | design | `openspec validate replace-artifact-searcher --strict --no-interactive` | not run | openspec CLI not installed here (npm `openspec` is a 0.0.0 stub); validate in CI before the gate |
| 2026-12-14 | design | - | - | component-design.md written; design gate NOT closed: pending propose re-approval of the widened scope and the library release for C-2 |
| 2026-12-14 | propose | - | - | re-check after scope change: entry check ok (.openspec.yaml envgene-component; proposal.md + specs/maven-artifact-resolution + specs/registry-definition-v2 + tasks.md present); own change, no hand-off review; capabilities new, kebab-case, openspec/specs/ empty so no near-duplicate; every task group names its tests or docs and how to verify |
| 2026-12-14 | propose | - | - | propose MR not opened: push/MR not authorized by the developer in this session; reviewer would be @miyamuraga (CODEOWNERS /openspec/changes/); change committed @ 208e07384 |
| 2026-12-14 | propose | - | - | gate: pending owner approval (@miyamuraga) + openspec validate in CI; not taken here |
