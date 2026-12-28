---
name: envgene-verification
description: EnvGene override of the component-verification slot. Runs the test suites of this repository (per-module pytest, scripts pytest, Maven generator, cucumber BDD) on the untouched baseline and on the change, checks that the tests of the change are real (they fail on the old code, hold real checks, and the golden files they compare with are explained by a scenario), mutates the changed lines to check that the tests notice a wrong line, records exit codes, counts and surviving mutants in the ledger as verification rows for the current HEAD. Use when every task in tasks.md is ticked and green, before review.
---

# EnvGene verification (override of component-verification)

Replaces `component-verification` in this repository. The gate is the same: evidence before "done", real
commands with exit codes, compared with a baseline. What this slot adds are the exact commands of this repository.

## When it runs

After implement: every task in `tasks.md` is ticked and green. It runs again after any new commit, because the
`verify` rows are tied to HEAD. Review does not start without the `verify` rows for the current HEAD.

## Commands

Run every command of `AGENTS.md`, section Commands (Tests, BDD End-to-End Tests, Performance, Lint), as written
there.

- Run the BDD suite only when the change touches the pipeline, scripts or the step definitions, and only where
  Docker or the local Python environment for it is available. If it cannot run here, record `not run: <reason>`.
- A textlint error in `AGENTS.md` or in `docs/` fails the pipeline, so fix it in the same change (for example
  `ID`, not `id`, in a terminology list).

## Steps

1. **Baseline.** Use the `baseline:` rows that `envgene-implementation` wrote before the first change; do not take
   a new baseline. Only a command that has no baseline row (for example BDD or the Maven suite, when implement did
   not run it) is run once on the base branch in a separate worktree, with the row
   `| <time> | verify | <command> | <exit> | baseline: <counts> @ <base-sha> |`.
2. **Change.** Run the same commands on HEAD. One `verify` row per command (format: Gate rows of
   `envgene-orchestration/references/ledger.md`).
3. **Compare.** Every suite that passed on the baseline must pass on HEAD. A new failure is a finding, not a
   "known issue": send it to `component-debugging` before review.
4. **Diff coverage.** Run `envgene-test-coverage` (`.claude/skills/envgene-test-coverage/SKILL.md`) for
   `<base-sha>..HEAD` and write its `diff-coverage` rows. They are evidence for review and do not change the gate.
5. **Test validity.** Run the audit of [references/test-validity.md](references/test-validity.md): every changed
   test fails on the code before the change (or is a named regression guard), every test smell is sharpened or
   answered with its legitimate case, and every changed golden file is explained by a scenario of the delta specs.
6. **Mutations.** When the diff changes Python or Java product code, mutate the changed lines and run the tests of
   the affected module, as [references/mutation.md](references/mutation.md) says. Coverage says a changed line ran;
   a surviving mutant says no test notices when that line is wrong. Every survivor on a changed line is killed by a
   sharper test, or has an `equivalent` or `accepted` row.
7. **Performance.** Decide from the diff whether the change is on a performance-sensitive path (`AGENTS.md`,
   section Commands, Performance), whatever `proposal.md` says: a proposal that says it is not, while the diff is,
   is a finding for review. On such a path, run `python devtools/perf/compare.py --base <base-sha>` for each
   scenario that covers the diff, with the budget of `proposal.md` (`--budget`), and write its last line as the row
   `| <time> | verify | <command> | <exit> | perf <scenario>: ... |`. A path that no scenario covers gets one in
   this change, or the row `perf: not run: no scenario for <path>` and a decision row of the developer. Any other
   change: `| <time> | verify | - | - | perf: not on a performance-sensitive path @ <sha> |`. Over the budget is
   not a known issue: debug, then implement, or the developer accepts the slowdown in `proposal.md` (back to
   propose).
8. **Gate.** For HEAD, every command has a `verify` row with exit 0 or no new failure against its baseline row
   (or `not run: <reason>`); every changed test fails on base or has its regression guard row; every smell and every
   changed golden file has its row; every mutation row has no survivor without its killed, equivalent or
   accepted row; and the `perf` row is within the budget or says why the change is not on such a path.

## Rules

- Never edit a test to make it pass without knowing why it failed.
- The general rules of `envgene-orchestration` (section Rules) apply.
