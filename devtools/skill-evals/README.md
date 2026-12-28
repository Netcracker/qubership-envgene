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
| `--rev <rev>`    | Takes the skills and `AGENTS.md` from a Git revision, to compare a rule with its old text |
| `--baseline`     | Leaves the skill out, to see what it adds                                                |
| `--model <name>` | Runs the cases on another model, `sonnet` by default                                     |
| `-- <arguments>` | Passes the rest to `claude plugin eval`, for example `-- --case "sops-*" --runs 1`       |

A case proves something only when it fails without the rule it checks. Run a new case with `--rev` or `--baseline` too.

## Cases of `envgene-verification`

All cases cover the Performance step. The rule itself is in `AGENTS.md`, so `--rev 4987b749`, the last revision with a
closed list of paths, is the comparison for it. `--baseline` passes every case, because `AGENTS.md` stays in the prompt:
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
`llm` grader only for what a pattern cannot check. The file format is in the
[Claude Code documentation](https://code.claude.com/docs/en/plugins/plugin-evals).
