# Ledger: instance-pipeline-report-v2

| time (UTC) | stage | command | exit | result |
| --- | --- | --- | --- | --- |
| 2026-12-02 15:59 | propose | `git rev-parse --short HEAD` | 0 | start at propose (hand-off PR #2003); base main @ a3976a62; change @ 6651d316 |
| 2026-12-02 15:59 | propose | - | - | class: feature (miyamuraga, chat) |
| 2026-12-02 15:59 | propose | - | - | permissions: commit yes, push yes to `instance-pipeline-report-v2` and `feat/instance-pipeline-report-v2` incl. force-push after rebase, PR yes (miyamuraga, chat) |
| 2026-12-02 15:59 | propose | - | - | owner: miyamuraga from CODEOWNERS (`*`: chethana-shastry-p, GlimmerCape, miyamuraga, ormig); proposal approver: miyamuraga (chat) |
| 2026-12-02 15:59 | propose | - | - | entry check: proposal.md, specs/, tasks.md present; `.openspec.yaml` schema envgene-component; no upstream design.md |
| 2026-12-02 16:03 | propose | `openspec validate instance-pipeline-report-v2 --strict --no-interactive` | 0 | valid @ 6651d316 |
| 2026-12-02 16:12 | propose | - | - | hand-off review: task 6.2 contradicts the single-environment spec; fixed in d9d65f48 (owner chose in-place fixes, chat) |
| 2026-12-02 16:12 | propose | - | - | hand-off review: event lifecycle hooks are called from the GitLab CI template outside this repository; task 6.3 added |
| 2026-12-02 16:12 | propose | - | - | hand-off review: proposal names ADR-0013 and the env-prepare-report-artifact change, which are only on branch docs/env-prepare-report-artifact; the EnvPrepareReport code is in main (#1981) |
| 2026-12-02 16:12 | propose | - | - | decision: config values before normalization, empty value = not passed, computed defaults are DEFAULT_VAR, source.name optional and unset, DEPLOYMENT_SESSION_ID absent from start when generated, sync SKIPPED when not scheduled and NOT_STARTED when env-prepare fails, sync without data when the deploy report is missing, plugin-changed values not reported (miyamuraga, chat) |
| 2026-12-02 16:15 | propose | - | - | gate: proposal approved by miyamuraga on PR #2003 @ 9d7bb148 |
| 2026-12-02 17:34 | design | - | - | approach A chosen by miyamuraga, chat |
| 2026-12-02 17:34 | design | `openspec validate instance-pipeline-report-v2 --strict --no-interactive` | 0 | valid @ ed8434e7 |
| 2026-12-02 17:34 | design | - | - | gate: approach A accepted by miyamuraga (component-design.md @ ed8434e7) |
