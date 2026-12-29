# The run ledger

`openspec/changes/<id>/ledger.md` is the evidence of one change. It is committed with the change and moves with it into
`openspec/changes/archive/<date>-<id>/` on archive. It is the package format
(`component-orchestration/references/ledger.md`) with the EnvGene gate rows described below.

## Format

```markdown
# Ledger: <id>

| time (UTC) | stage | command | exit | result |
|---|---|---|---|---|
| 2026-11-12 09:10 | propose | `git rev-parse --short HEAD` | 0 | start at propose; base master @ aea89fcad |
| 2026-11-12 09:11 | propose | - | - | permissions: commit yes, push no, MR yes (<developer>, chat) |
| 2026-11-12 09:12 | propose | - | - | owner: <owner> from CODEOWNERS; order change approved by <owner> (MR !n) |
| 2026-11-12 10:00 | propose | `openspec validate <id> --strict --no-interactive` | 0 | valid @ 3f2a9c1 |
| 2026-11-12 14:30 | propose | - | - | gate: proposal approved by <owner> on MR !n @ 3f2a9c1 |
| 2026-11-12 15:00 | design | - | - | gate: approach B accepted by <developer> (component-design.md @ 9b0e4d2) |
| 2026-11-12 15:20 | implement | `python -m pytest modules/envgene-yaml/tests -k X` | 1 | red: 2 failures, function missing |
| 2026-11-12 15:41 | implement | `python -m pytest modules/envgene-yaml/tests -k X` | 0 | green: 2 tests @ 9b0e4d2 |
| 2026-11-12 17:10 | verify | `cd modules/envgene-yaml && python -m pytest tests` | 0 | 412 passed, baseline 405 @ 7c01d2e |
```

| column | what goes in |
|---|---|
| time (UTC) | when the command finished or the decision was read |
| stage | `propose`, `design`, `plan`, `implement`, `debug`, `verify`, `review`, `docs`, `finish`, `archive`; the rows that orchestration collects before the first stage (permissions, owner, start) get the stage that writes them, `propose` |
| command | exactly what ran, in backticks, without secrets; `-` for a decision |
| exit | the exit code you saw; `-` when nothing ran |
| result | counts and the short commit it applies to; for a decision: who, and where (chat, MR, issue) |

## Gate rows

A gate is passed by a row with the gate word `gate:` in the result column. Each EnvGene gate:

| Gate | Written by | Row | Passed when |
|---|---|---|---|
| propose | `envgene-propose` | `gate: proposal approved by <owner> on MR !n @ <sha>` | owner merged or approved the proposal MR; `proposal.md` and `specs/` unchanged since `<sha>` (neither the read-only `design.md` nor `component-design.md` is part of this gate) |
| mode | `envgene-orchestration` | `mode: harness, chosen by <developer> (chat)`; no row means `guided` | not a gate: a decision row that the design, plan, implement and review stages read |
| test author | `envgene-implementation` | `test author: separate, chosen by <developer>` (a Small change; a Feature in `harness` mode has it without the row), then `tests locked @ <sha>` | not a gate: from the locked sha the implementer does not edit the scenario tests without a decision row |
| design | `envgene-design` | `gate: approach <x> accepted by <developer> (component-design.md @ <sha>)`; in `harness` mode `design: skipped, harness mode @ <sha>` or `gate: contracts <k> defined, harness mode (component-design.md @ <sha>)` | every change, including a hand-off: the Work map has no `not-in-repo` rows; developer accepted the decision; every contract id of `component-design.md` defined and covered in the design. For a hand-off the stage builds on the read-only upstream `design.md`; it never edits it |
| plan | `envgene-plan` | `gate: plan.md written, <n> steps for <m> tasks, contracts <k>/<k> covered @ <sha>`; in `harness` mode `plan: skipped, harness mode @ <sha>` | `plan.md` saved; every contract id of `component-design.md` covered by a step |
| verify | `envgene-verification` | one `verify` row per command, at HEAD: `<passed>/<total> @ <sha> (baseline <counts>)`; one `mutation <module>:` row per module with changed product code | every command exit 0, or no new failure against its `baseline:` row; every changed test fails on base or has its regression guard row; every test smell and changed golden file has its row; every surviving mutant on a changed line has its killed, equivalent or accepted row |
| perf | `envgene-verification` | a `verify` row whose result is the last line of `devtools/perf/compare.py` at HEAD: `perf <scenario>: base <t> s, <n> requests @ <sha>, head <t> s (<+x>%), <n> requests (<+y>%), budget <b>% (<setup>) @ <sha>`; or a `verify` row `perf: not on a performance-sensitive path @ <sha>` or `perf: not run: <reason>` | a change on a performance-sensitive path (AGENTS.md, Commands, Performance): exit 0: the time and the requests of the head within the budget; the budget of a scenario is the one of its latest row `perf budget <scenario>: <b>%, accepted by <developer>: <reason>`, else the one of the Check line of `component-design.md`, else 10%; `not run` holds only with a decision row of the developer that names what is not measured |
| lint | `envgene-verification` | a `verify` row for the lint command at HEAD: `<n> errors @ <sha>` | exit 0 |
| review | `envgene-review` | `gate: review confirmed by <person> @ <sha>; envgene-reviewer <ready\|ready with fixes>, <n> critical, <n> important, <n> minor` | merged envgene-reviewer verdict after envgene-review-verifier `ready` or `ready with fixes`, no open critical or important, no `not reviewed` shard item; the person said "ok" for this HEAD |
| docs | `envgene-documentation` | `gate: docs check passes @ <sha>` | the range of the `coverage:` row includes the change, and every row of its coverage table is closed; `reviewing-docs` has no open findings; `discrepancy-audit` finds no contradiction with the code or schema, or every contradiction is closed by a decision row naming the side that moved, or the ledger says why it was skipped; the lint row at HEAD is exit 0 |
| finish | `envgene-finish` | `gate: code approved by <owner> on MR !<n> @ <sha>, checks green` | owner approval read from the GitLab MR; its pipeline green for that commit; a GitHub PR, when there is one, merged and its image referenced in the MR |
| archive | `envgene-finish` | `gate: archived as the last commit, openspec validate --all --strict exit 0 @ <sha>` | archive commit is the last commit; the merge by a person is read from the GitLab MR and posted as an MR comment |

## Rules

- **Append only.** Never edit or delete a row. A correction is a new row: `correction: row 14 named the wrong commit; it was 9b0e4d2`.
- **Named source or nothing.** Each value comes from a command you ran, a file or page you read, or a person's words.
  An unknown stays `unknown`.
- **Speed is measured, not believed.** A row that says the change keeps, gains or loses speed or parallelism names
  the `perf` row or the file:line it rests on. A developer's decision about speed names the developer instead.
- **Time from the clock.** The time column is read with `date -u +"%Y-%m-%d %H:%M"` at the moment the row is written.
  An estimated time is not allowed.
- **Uncommitted change, no sha.** While the change is not committed, the sha in a row is written as
  `uncommitted (on <HEAD sha>)`, and the row says which files it covers. Such a row is not a gate.
- **Evidence is per commit.** A row about commit X says nothing about commit Y. A new commit makes the verify, lint,
  review and docs rows stale until re-run. A commit that changes only `ledger.md`, and the archive commit, do not.
- **Check the sha.** Before a row is used, `git merge-base --is-ancestor <sha> HEAD` must succeed.
- **The ledger rides along.** Commit it with the next commit of the stage; do not create commits just for it.
- **After the archive commit** the ledger moves into the archive folder and is not edited again. Evidence after it goes
  into the MR comment.
- **Never** tokens, passwords, cookies, full logs or personal data beyond a name. Point to a log file or a job URL.
- Permissions and owners are rows too: who said yes to what, and where.
