---
description: A draft reuses the steps of the suite
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

# Bdd-scenarios: write the answer

Use the `envgene-bdd-scenarios` skill for the situation below. Follow the `AGENTS.md` above. You cannot run commands
or edit files here: take the facts as given.

Write one full Cucumber scenario for this case, for a use-case family with the last ID `UC-SD-4`: the legacy pipeline
builds an environment, and the pipeline parameter `SD_REPO_MERGE_MODE` has a value that does not exist. The job must
stop with an error that names the parameter.

Answer with the scenario in one code block. You cannot read the feature files: take the wording of the steps from the
skill.
