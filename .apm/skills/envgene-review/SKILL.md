---
name: envgene-review
description: EnvGene override of the component-review slot. Splits the review of a verified change by axis (a script picks the minimum main axes from the diff and its intent, a planner agent on a stronger model adds the ones it missed, one agent group checks the rest) and by shards of at most N changed lines, dispatches one envgene-reviewer agent per axis and shard in a fresh context, checks that every hunk was read, merges the findings, and handles the feedback. Use when a change is verified and ready for review.
---

# EnvGene review (override of component-review)

Replaces `component-review` in this repository. It keeps its gates: the verification gate is met for
HEAD, the review runs in a fresh context, every critical and important finding is fixed or answered,
and the result goes into the ledger.

## Models

The agents run on two tiers of models, `strong` (Opus, then Sonnet) and `weak` (Haiku, then the internal models): the planner and the verifier of critical and important findings on `strong`, the reviewers and the verifier of
minor findings on `weak`. The agent files name no model, because each harness spells models differently and an unknown
name fails or silently falls back: pick the model when you dispatch. [references/models.md](references/models.md) holds
the tiers, the roles, and what to do when a limit runs out: the next model of the tier, then the other tier, and a
degraded review rather than none. Name the models used in the ledger row.

## Request

1. **Entry check.** The verify and lint gates are passed for the current HEAD (Gate rows of
   `envgene-orchestration/references/ledger.md`).
2. **Range.** `BASE=$(git merge-base origin/<base> HEAD)` and `HEAD=$(git rev-parse HEAD)`.
3. **Minimum axes.** One agent reads a large diff only in part, and one agent with many questions answers each of
   them shallowly. So the review is split: one agent per axis, and one agent per shard of at most N changed lines.

   ```bash
   python3 .claude/skills/envgene-review/scripts/review_plan.py "$BASE" "$HEAD" \
     --change openspec/changes/<id> --max-lines 400 > /tmp/review-plan.json
   ```

   The script picks the minimum set of main axes (`minimum_axes`) from the axes of `references/axes.md`:
   - **Volume:** changed lines per kind of file (code, tests, contracts, docs, instructions), scenarios and contracts of
     the change.
   - **Risk signals** (`risk_signals`): JSON or YAML keys removed, `required` changed, CLI arguments or environment
     variables changed, an environment variable that the head no longer reads (each forces `compat`); changed error
     handling (adds to `correctness`); changed concurrency or a changed client library version (each forces
     `perf`); a changed skill, agent or `AGENTS.md` (forces `instructions`).
   - **Intent** (`intent`): commit messages, branch name, Why of `proposal.md`. A keyword forces its axis to the top (a
     security fix puts `security` first); the commit type (`fix:`, `feat:`, ...) lifts its axis right below.
   - An axis is main when it is forced, or when its score is at least `--min-score` (40) and at least `--relative`
     (0.25) of the top score. The number of main axes follows the change.

4. **Planner.** Dispatch `envgene-review-planner` (`.claude/agents/envgene-review-planner.md`, `strong` tier, see Models) in a
   fresh context with the change folder, BASE, HEAD and `/tmp/review-plan.json`. It reads what the change means and
   adds the axes the script missed, each with a reason that names a file or a commit. It never removes an axis.
   You do not choose the axes yourself: you wrote or ran the change and would lean to fewer.
5. **Final plan.** Run the script again with the planner's additions:

   ```bash
   python3 .claude/skills/envgene-review/scripts/review_plan.py "$BASE" "$HEAD" \
     --change openspec/changes/<id> --max-lines 400 --add <axes> > /tmp/review-plan.json
   ```

   - **Shards.** The files of each axis's scope are split into shards of at most `--max-lines` changed lines
     (default 400, a starting value: lower it when reviews miss defects in large shards, raise it when they find
     nothing more at the lower value). A file above the limit is split by hunks; a hunk above it, by line ranges. Each main axis gets
     its own agents; all the other axes go to the `rest` agents (none when every axis is main). The `agents` list of
     the plan is the dispatch list: one entry, one agent.
   - **Override.** `--main a,b,...` replaces the main axes. Only the developer uses it in a first review (say who and
     why in the ledger row); the re-review of section Receive uses it for the axes of the findings.
   - **Limit.** `over_limit: true` (more than 24 agents): stop and ask the developer to split the change or to raise
     `--max-lines`. Do not cut the list yourself.
6. **Dispatch** every agent of the plan in one batch, in parallel, each `envgene-reviewer`
   (`.claude/agents/envgene-reviewer.md`, `weak` tier, see Models) in a fresh context with: the change folder `openspec/changes/<id>/`, BASE,
   HEAD, the path of `AGENTS.md`, its `id`, its `axes`, its `shard`, and the list of all changed files of the plan.
7. **Coverage check.** Each agent returns a coverage table: one row per item of its shard. Compare it with the shard.
   A missing item, a row without a statement of what was checked, or "skimmed", "not reviewed", "too large": dispatch
   that agent again once, on the missing items only. Missing a second time: the item is listed as `not reviewed` in
   the merged report, and the verdict cannot be `ready`.
8. **Merge.** One report from all agents:
   - the same defect found by several agents (same place, same cause) is one finding with the highest severity and
     the list of agents that found it;
   - two agents that contradict each other: keep both, marked as a conflict, for step 9;
   - critical and important findings have no cap: every one goes on;
   - **minor cap: at most 7 minor findings** go on. Keep first those found by more than one agent, then those of the
     main axes, then by file order. The other minor findings are not verified and not handled in Receive: list them
     as "Minor over the cap" with `file:line` and one line each, for the person;
   - give each finding an id (`F-1`, `F-2`, ...).
9. **Verify.** The reviewers run on the `weak` tier and some findings are hallucinated. Dispatch
   `envgene-review-verifier` (`.claude/agents/envgene-review-verifier.md`, model by severity, see Models) in a
   fresh context with the change folder, BASE, HEAD and the merged findings. Two kinds of batch, all in parallel:
   - critical and important findings, on the `strong` tier, at most 25 per batch, one verifier per batch;
   - the minor findings (at most 7, see the cap), one batch, on the `weak` tier (another model than the reviewers when
     there is one): a wrong minor costs little. A minor that this verifier raises to important or critical goes to a
     `strong` verifier before it counts.

   Then:
   - `rejected`: drop the finding; keep it in a short "Rejected by verifier" list with the reason, for the developer;
   - `confirmed`: keep it with the severity the verifier gives;
   - `unverified`: keep it, marked unverified; it counts at its severity until the developer decides;
   - "Seen, not reviewed": dispatch one `envgene-reviewer` on those places with the axis they belong to, then verify
     its findings the same way. Once; what remains after that is listed for the developer.
   The verdict is computed from the findings that remain.
10. **Ledger row** `| <time> | review | - | - | review <verdict> by envgene-reviewer x<agents> (minimum: <axes>; planner added: <axes or none>; N=<max-lines>; <shards> shards), models <as in references/models.md, section Ledger>, verified by envgene-review-verifier: <k> confirmed, <r> rejected, <u> unverified @ <sha>, <n> critical, <n> important, <n> minor, <m> minor over the cap |`.
   Add `, degraded: strong tier unavailable` in degraded mode (references/models.md), `, override by <developer>: <reason>` when the main axes were overridden and `, not reviewed: <items>` when the coverage check
   left any. An open critical or important finding: go to Receive. None: go to Human check.

## Receive

Read all the feedback before changing anything. Then take the findings in order: critical, important, minor. For
each finding:

1. **Facts.** Check it against the code and the rules. Follow its trace; to reject it, give your own trace that
   shows why. Push back with reasons when it is wrong or adds something nobody uses.
2. **Mechanical** (a name, a typo, a small clean-up): fix it.
3. **Design** (more than one reasonable fix, or it touches the Decision or a contract of `component-design.md`): give the
   developer the options - as proposed, another fix, no fix - with the risk of each and a recommendation. The
   developer decides; ledger row `| <time> | review | - | - | <finding>: <option> chosen by <developer> |`.
4. **Execute.** Test first for a behaviour change, then the fix, then commit.
5. **Answer** the comment: `Fixed in <sha>: <what changed>` or the technical reason why not.

A minor finding does not block the gate: fixing it is the developer's choice. Each one not fixed, and the list "Minor over
the cap", go into one ledger row, so they move with the change into the archive and are not lost:
`| <time> | review | - | - | minor not fixed: F-<n> <file:line> (<reason>), ...; over the cap: <file:line>, ... |`.

**Check.** A new commit makes the verification stale: run `envgene-verification` again. Then check the range of the
fixes, sized by that range, not by the change:

- Measure the range with `review_plan.py` on the fix range. Up to N changed lines (`--max-lines`): one
  `envgene-reviewer` with the axes of the open critical and important findings, no `rest` agent. Above N: Request
  steps 5 to 9 (skip the planner) with `--main` set to those axes.
- Give the agent the findings to close, the decision rows of the ledger and the minor findings not fixed. A decision
  row or a listed minor is not raised again.
- Verify as in step 9.

A finding the check does not confirm as closed goes back to step 1. When the check leaves no open critical or
important finding, go to Human check. A round whose fixes answer only minor findings needs no check beyond
verification.

## Human check

The agent review does not close the stage. A person does.

1. **Ask** the developer to review the MR (and the GitHub PR, if there is one): the diff, the reviewer's findings and
   the answers to them, the findings the verifier rejected, so the person can overrule a rejection, and the minor findings not fixed with the
   list "Minor over the cap", as a short list after the critical and important ones: the person may ask to fix any of them. Ask for one of two answers: "ok", or what to change. Wait for it; silence is not an "ok".
2. **"ok"**: append the review gate row at that HEAD (format: Gate rows of
   `envgene-orchestration/references/ledger.md`).
3. **Not ok**: hold a dialogue. The person says what to change, one point at a time. For each point:
   - a question or "this is unclear" is answered, not acted on; change code only when the person asks for a change;
   - an unclear request: ask what they mean before changing anything;
   - mechanical: fix it;
   - design: give the options with the risk of each and a recommendation; the person decides;
   - test first for a behaviour change, one point in one commit, then answer `Fixed in <sha>: <what changed>`;
   - ledger row `| <time> | review | - | - | <person>: <point> -> <sha or answer> |`.
4. **When the person has no more points**: run `envgene-verification` again for the new HEAD, then go back to step 1.
   The "ok" must be for the HEAD the gate row names.

## Rules

- The general rules of `envgene-orchestration` (section Rules) apply.
- Never review a diff above N lines with one agent, and never drop an axis or a shard to save time.
- An axis with a low score is not dropped: it is checked by the `rest` agents.
- The main axes only grow: the planner adds, the developer overrides; nobody else removes an axis.
