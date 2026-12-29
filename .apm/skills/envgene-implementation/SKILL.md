---
name: envgene-implementation
description: EnvGene override of the component-implementation slot. Implements an approved OpenSpec change step by step, test first, and adds the BDD steps of this repository - the Gherkin scenarios come from the delta specs, and the BDD tests are reviewed with envgene-bdd-review before the change goes to verification. Use when plan.md and tasks.md of an approved change are ready and code must be written.
---

# EnvGene implementation (override of component-implementation)

Replaces `component-implementation` in this repository. It keeps its gates and evidence rules: entry only
with an approved change, a reuse check before new code, a red run before every green run, both in the ledger.

## Entry check

- The propose, design and plan stages are closed (Gate rows of `envgene-orchestration/references/ledger.md`). On a bug
  fix the two rows may be the skip rows: `design: skipped, no contract change` and `plan: skipped, <n> tasks`.
- `tasks.md` exists in `openspec/changes/<id>/`, and so do `component-design.md` and `plan.md` unless their stage is on
  a skip row. With no `plan.md` the input is `tasks.md` and the failing test of the fix; with no `component-design.md`
  the constraints come from the specs.
- The edit belongs to an open task in `tasks.md`.
- In `harness` mode (a `mode: harness` row, see Executor mode in `envgene-orchestration`) the design and plan rows are
  `design: skipped, harness mode` (or the contracts-only design gate) and `plan: skipped, harness mode`. Steps 1h-3h
  below replace the input that `plan.md` gives in `guided` mode.

## Inputs

Implement reads `plan.md` and `component-design.md` (Decision and Constraints), where those files exist. The BDD scenarios
come from the delta specs under `specs/`, which the analysis phase already rendered
with the envgene-bdd-scenarios craft.

## Steps

1. **Worktree.** Work in a worktree on the change branch, never on the base branch. Read the Decision and the
   Constraints of `component-design.md` and the Global constraints of `plan.md` before the first step, where those
   files exist.
2. **Baseline.** Run the test commands from `AGENTS.md` (section Commands) on the untouched branch. One row per
   command: stage `implement`, the command, its exit, result `baseline: <counts> @ <sha>`. A failing baseline is reported to the developer, not fixed silently.
3. **BDD scenarios (BDD only).** Put the scenarios of the delta specs that this task covers into the feature file
   before the step definitions. Do not invent scenarios: a case the specs do not cover is a gap, and it goes back
   to the analysis side through `envgene-design` (step 7). For the layout of `cucumber_tests/`, the feature-file, test-data and step-definition conventions, read the
   `envgene-bdd-implementation` skill (`.claude/skills/envgene-bdd-implementation/SKILL.md`).

### Harness mode: before the first task

Only in `harness` mode. They run after step 2 (baseline) and before step 3.

1h. **Read the constitution.** `AGENTS.md` (the section Architecture: boundaries and invariants first: an approach
    that breaks an invariant `I-n` is not an option), section 5 of `envgene-code-review`, the ADRs that `proposal.md` names, and
    `component-design.md` when the contracts-only design was written.
2h. **Scenario map.** One test per scenario of the delta specs, and one per contract id of `component-design.md` when
    there is one. The test type:
    - **BDD by default**: the scenario goes into a feature file under `cucumber_tests/` (step 3 and
      `envgene-bdd-implementation`);
    - **pytest** in the module's tests when the BDD harness has no hook for the scenario's input or its outcome. The
      reason is named in the map; "faster to write" is not a reason.

    Row: `| <time> | implement | - | - | scenario map: <n> scenarios, <k> contracts -> <b> BDD, <p> pytest (<scenario>: pytest, <reason>; ...) |`.
    A scenario with no test in the map is not implemented.
3h. **Red before code.** Write every test of the map, run them, and see each fail for the expected reason before the
    first line of product code. A test that passes before the change is a regression guard and is named as one. Row:
    the command, exit 1, `red: <n> of <m> scenario tests fail as expected`.

    **Separate test author.** For a Feature, and for a Small change whose ledger has `test author: separate`, steps 2h
    and 3h are not done here. Dispatch the `envgene-test-author` agent (`.claude/agents/envgene-test-author.md`) in a
    fresh context with `change`, `base` and `agents`, before any product code exists. Then:
    - its Questions go back to the analysis side as in step 7; no code starts while one is open;
    - commit its tests with the developer's yes and write the rows: the scenario map row of 2h with
      `by envgene-test-author`, the red row of 3h, and `| <time> | implement | - | - | tests locked @ <sha> |`;
    - the implementer does not edit a locked test. When a locked test looks wrong, stop and ask the developer: a
      wrong test is re-dispatched to `envgene-test-author` with that finding, a spec that reads two ways goes back to
      the analysis side. The answer is a decision row. Unit tests of the implementer's own helpers are its own and
      are not locked.

    A Bug fix and a Small change without that row keep one author: the implementer does 2h and 3h itself.
4h. **Approach.** Pick the approach that meets the specs within the constitution, after the reuse check of step 4.
    Record it in one row: `| <time> | implement | - | - | approach: <one line>, reuses <what> |`. A fork that the
    specs, the ADRs and the constitution do not settle - two shapes that differ in a contract, a module boundary, a
    configuration key or a migration - is a stop: ask the developer that one question and record the answer as a
    decision row. A case the specs do not cover goes back as in step 7.

4. **For every task, red, green, refactor:**
   - **Reuse check** before any new function, module or helper: search the code first, and write in the step
     what is reused and why nothing existing fits.
   - **Red:** write the one test the step names. Run it. It must fail for the expected reason. Row: the command, exit 1,
     result `red: <what failed>`.
   - **Green:** minimal code. Run the module's tests. Row: the command, exit 0, result `green: <n> tests @ <sha>`.
   - **Refactor** while green. Run the tests again.
   - Tick `- [x] n.m` in `tasks.md` when every step of the task is green.
   - Commit the step with the ledger row, once the developer's yes for commits is recorded.
5. **BDD review (BDD only).** When a task adds or changes BDD scenarios or their test data, run the
   `envgene-bdd-review` skill (`.claude/skills/envgene-bdd-review/`) on them. Fix the findings or answer them in the
   ledger before the task is ticked.
6. **A failure you do not understand** goes to `component-debugging`. Do not stack fixes.
7. **A gap the design never settled, or a case the specs do not cover**: stop, and go back to `envgene-design` with that one question.
8. **Done** when every task in `tasks.md` is ticked and green, and the BDD review has no open findings. In `harness`
   mode also: every test of the scenario map is green, and with a separate test author
   `git diff --quiet <locked-sha> HEAD -- <locked test files>` exits 0 or every difference has its decision row.
   Hand over to verification.

## Rules

- The general rules of `envgene-orchestration` (section Rules) apply.
- Do not edit a test to make it pass without knowing why it failed.
