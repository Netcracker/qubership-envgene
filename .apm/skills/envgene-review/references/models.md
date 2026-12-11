# Review models

The review names tiers, not models. Each tier is a list in order of preference. When a model of the list cannot be
used, the next one of the same tier takes its place.

## Tiers

| tier | Claude Code (`model` of the Agent tool) | other harnesses |
|---|---|---|
| `strong` | `opus`, then `sonnet` | Claude Opus, then Claude Sonnet, as the harness names them |
| `weak` | `haiku` | Claude Haiku, then the internal models |

The Agent tool of Claude Code offers only Claude models. The internal models are reached through a harness whose
provider is set up for them (for example opencode with `provider/model`). Their names and ids stay in the harness
config, never in this repository; the ledger calls them `internal`.

## Roles

| role | tier | why |
|---|---|---|
| `envgene-review-planner` | `strong` | judges what a change means |
| `envgene-reviewer` | `weak` | reads the whole diff; many agents |
| `envgene-review-verifier`, critical and important | `strong` | throws out what the reviewers made up; must be stronger than them |
| `envgene-review-verifier`, minor | `weak` | a wrong minor costs little; take another model of the tier than the reviewers when there is one, so that the verifier does not share their blind spots |

## When a model cannot be used

The switch is driven by what happens, not by the name of the model. A model cannot be used when:

- the dispatch fails with a limit, a quota, an overload, or an unknown or unavailable model;
- the agent ran on another model than the one asked for. A harness may fall back on its own when a limit runs out
  (for example Opus to Sonnet) and say nothing. Every review agent names its model on the first line of its answer;
  compare it with the one asked for. A model of the same tier is a switch to record; a model of a lower tier is
  treated as that tier (an Opus verifier that answered from Haiku is a `weak` verifier).

Any other failure (a bad prompt, a tool error) is not a reason to switch. The names in the tier lists only set the
order in which the models are tried.

1. **Next model of the tier.** Dispatch the same agent again on the next model of its tier. Once per model; never
   retry the same model in a loop. All agents of the same role that are still to start take that model too.
2. **The weak tier is used up.** Reviewers and the minor verifier go up to the `strong` tier. The review costs more;
   nothing is lost.
3. **The strong tier is used up.** The review goes on with what is left, in degraded mode:
   - the planner is skipped: the axes are the minimum set of the script;
   - critical and important findings are verified on the `weak` tier, on another model than the reviewers when there
     is one;
   - every finding verified so is marked `verified-weak`, and the ledger row says `degraded: strong tier unavailable`;
   - the verdict cannot be `ready`, only `ready with fixes` or `not ready`; at Human check the person is told that the
     critical and important findings were not checked by a strong model. The person may accept, or ask to verify them
     again once the strong tier is back (Request steps 9 and 10 only).
4. **No tier is left.** Stop. Write the plan, the agents already done and their reports to the ledger as a
   `review: paused, no model available` row. Resume from the first agent not done, with the same plan, when a model
   is back; do not start over.

## Ledger

The review row names the model each role used, in order of use when one was replaced:
`models planner opus, reviewers haiku->internal, verifier opus->sonnet, minor verifier internal`.
