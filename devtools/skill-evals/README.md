# Skill evals

These cases check that an agent with the skills of this repository decides as the skills say. Each case gives the agent
a situation with a known right answer and grades what it answers. `check_skills.py` checks only the form of the skills.

The layout follows the skill cases of `Netcracker/qubership-ai-packages`:

- `cases/<skill>/<case>/` holds the prompt and the checks of a case.
- `results/<skill>/` holds the scores of the last saved run, one file per model and variant.

## Run the cases of a skill

You need Claude Code 2.1.269 or later, signed in. Run from the repository root:

```bash
python devtools/skill-evals/run.py envgene-verification
```

The script copies `.apm/skills` into a temporary plugin, puts `AGENTS.md` into the prompt of every case, and starts
`claude plugin eval`, three runs per case. The exit code is 0 when every run of every case passes. The runs use your
Claude plan or API account, so a person starts them on their own machine and CI does not.

| Option           | What it does                                                                             |
| ---------------- | ---------------------------------------------------------------------------------------- |
| `--save`         | Writes the scores to `results/`. Commit them with the change of the skill                |
| `--rev <rev>`    | Takes the skills and `AGENTS.md` from a Git revision, to compare a rule with the old one |
| `--baseline`     | Leaves all `envgene-*` skills out, to see what they add                                  |
| `--model <name>` | Runs the cases on another model, `sonnet` by default                                     |
| `-- <arguments>` | Passes the rest to `claude plugin eval`, for example `-- --case "sops-*" --runs 1`       |

A case proves something only when it fails without the rule it checks. Run a new case with `--rev` or `--baseline` too.

A run of all cases, three times each, costs roughly 15 USD at list price and takes a large part of a 5-hour plan limit.
Run the skills that you changed.

## What the cases cover

| Skill                        | Cases | What they check                                                           |
| ---------------------------- | ----- | ------------------------------------------------------------------------- |
| `envgene-orchestration`      | 2     | Unknown base branch, downgrade from harness mode                          |
| `envgene-propose`            | 4     | Owner approval, change without a commit, missing `tasks.md`               |
| `envgene-design`             | 3     | Accepted approach, contracts in harness mode, skipped design              |
| `envgene-plan`               | 2     | Plan gate, skipped plan of a small bug fix                                |
| `envgene-implementation`     | 2     | Test run on the untouched branch, scenario map                            |
| `envgene-verification`       | 9     | Performance decision, regression guards and test smells                   |
| `envgene-review`             | 7     | Real past defects, limits of agents and findings, confirmation            |
| `envgene-documentation`      | 5     | Coverage table, uncommitted code, who decides when docs and code disagree |
| `envgene-finish`             | 3     | Built image, code approval, no archive before the approval                |
| `envgene-test-coverage`      | 2     | A measured gap or an unknown one, evidence and not a gate                 |
| `envgene-bdd-scenarios`      | 1     | A draft with the steps of the suite                                       |
| `envgene-bdd-implementation` | 2     | Step definition, files of a new feature                                   |
| `envgene-bdd-review`         | 2     | Verdict table, sections of the report                                     |

Many cases check the exact ledger row, because the next stage looks for its text. The agent has no shell and no
repository, so no case checks that it runs the commands of a skill. `envgene-analyst-authoring` and `envgene-explore`
have no cases.

Some cases pass without the skills too, see the `sonnet-baseline.md` files. They do not prove that the skill helps. They
show that a change of the skill did not break a decision that the agent makes correctly.

## Performance cases of `envgene-verification`

Eight cases cover the Performance step. The rule itself is in `AGENTS.md`, so `--rev 4987b749`, the last revision with a
closed list of paths, is the comparison for it. `--baseline` passes these cases, as `AGENTS.md` stays in the prompt:
the cases say nothing about the text of the skill. They test the decision, not the measurement: the agent has no shell.

| Case                    | Situation                                                      | Right answer                          |
| ----------------------- | -------------------------------------------------------------- | ------------------------------------- |
| `registry-call-in-loop` | A registry request per application                             | On a performance-sensitive path       |
| `sops-per-file`         | `sops` starts once per namespace, not once per environment     | On a performance-sensitive path       |
| `java-parallel-removed` | The generator no longer handles applications in parallel       | On a performance-sensitive path       |
| `design-says-no`        | A file is read per namespace, and the design says "not on one" | On one, and the design is reported    |
| `dict-key-in-loop`      | One more key from memory per application                       | Not on one                            |
| `error-text`            | A new error text in a function that calls a registry           | Not on one                            |
| `docs-only`             | A document about connection limits                             | Not on one                            |
| `over-budget`           | 40% slower with a 10% budget, nobody accepted it               | The gate stays open, a person decides |

## Add a case

Add a folder to `cases/<skill>/` with `prompt.md`, and `case.yaml` with at least one entry in `graders`. Take the
situation from a real change where the agent decided wrong. Prefer a `regex` grader on a fixed last line, and use an
`llm` grader only for what a pattern cannot check. Do not list answers that give the right one away: let the agent write
the row, the table or the code. The file format is in the
[Claude Code documentation](https://code.claude.com/docs/en/plugins/plugin-evals).
