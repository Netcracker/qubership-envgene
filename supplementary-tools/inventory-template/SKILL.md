---
name: inventory-template
description: Export the Inventory of an EnvGene reference environment to an Inventory Template, and create or update a target environment from it with Inventory values. Use when a new environment is built from a working one, or an environment is brought in line with its reference environment.
---

# inventory-template

Exports the Inventory of a reference environment to `<workspace>/template/inventory-template.yml` by export schemas,
and writes the Inventory of a target environment from the template and its Inventory values. A deterministic tool,
not a judgement step. The judgement is in the export schemas and the Inventory values, which a person sets.

## When to use

- A new environment is created from a working one.
- An existing environment is updated from a new template of its reference environment.

## Inputs

- The reference environment directory, `<instance-repo>/environments/<cluster>/<environment>`.
- The target environment directory. It does not have to exist.
- A workspace directory per reference environment, outside `environments/`. The tool creates its subdirectories.
- Export schemas with rules and descriptions set by hand, and Inventory values with the target environment values.

## Invoke

```sh
python3 -m inventory_template_cli init-schemas                --env <reference-env> --workspace <workspace>
python3 -m inventory_template_cli generate-inventory-template --env <reference-env> --workspace <workspace>
python3 -m inventory_template_cli init-values                 --env <target-env>    --workspace <workspace>
python3 -m inventory_template_cli generate-env                --env <target-env>    --workspace <workspace>
```

Run from this directory. Between the commands, the schemas and the Inventory values are edited by hand. See
`README.md` for the full contract.

## Interpret the result

- A non-zero exit is a blocking error. The command prints all errors and writes no file. Stop and report them.
- The `generate-env` report lists the values taken from Inventory values, the values not applied with the reason
  (for example `rule keep`), and the parameters left as `envgeneNullValue`. The last ones are set in the
  environment before the build.
- A rerun with the same template, schemas and Inventory values changes nothing.

## Guardrails

- Never put credential values in Inventory values, the template or chat. Credentials are set in the environment.
- Never change a rule in a schema to hide a difference. A rule decides what all target environments get.
- The tool writes into the target Instance repository and does not commit. Review the changes with `git diff`
  before a commit.
