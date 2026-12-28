# Skill evals

These cases check that an agent with the skills of this repository decides as the skills say. Each case gives the agent
a situation with a known right answer and grades what it answers. `check_skills.py` checks only the form of the skills.

## Run the evals

You need Claude Code 2.1.269 or later, signed in. Run from the repository root:

```bash
python devtools/skill-evals/run.py
```

The script copies `.apm/skills` of the working tree into a temporary plugin, puts `AGENTS.md` into the prompt of every
case, and starts `claude plugin eval`, three runs per case. The exit code is 0 when every run of every case passes. The runs use
your Claude plan or API account, so CI does not start them.

Arguments after `--` go to `claude plugin eval`:

```bash
python devtools/skill-evals/run.py -- --case "sops-*" --runs 1
```

To see whether a changed rule of `AGENTS.md` makes a difference, run the cases on the old text too:

```bash
git show origin/main:AGENTS.md > old-AGENTS.md
python devtools/skill-evals/run.py --agents old-AGENTS.md
```

## Cases

All cases cover the Performance step of `envgene-verification`.

| Case                    | Situation                                                      | Right answer                          |
| ----------------------- | -------------------------------------------------------------- | ------------------------------------- |
| `registry-call-in-loop` | A registry request per application                             | On a performance-sensitive path       |
| `sops-per-file`         | `sops` starts once per file, not once per environment          | On a performance-sensitive path       |
| `java-parallel-removed` | The generator no longer handles applications in parallel       | On a performance-sensitive path       |
| `design-says-no`        | A file is read per namespace, and the design says "not on one" | On one, and the design is reported    |
| `dict-key-in-loop`      | One more key from memory per application                       | Not on one                            |
| `error-text`            | A new error text in a function that calls a registry           | Not on one                            |
| `docs-only`             | A document about connection limits                             | Not on one                            |
| `over-budget`           | 40% slower with a 10% budget, nobody accepted it               | The gate stays open, a person decides |

The cases test the decision, not the measurement: the agent has no shell in them.

## Add a case

Add a folder to `cases/` with `prompt.md`, and `case.yaml` with at least one entry in `graders`. Take the situation from a
real change where the agent decided wrong. Prefer a `regex` grader on a fixed last line, and use an `llm` grader only
for what a pattern cannot check. The file format is in the
[Claude Code documentation](https://code.claude.com/docs/en/plugins/plugin-evals).
