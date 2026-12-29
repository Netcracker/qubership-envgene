---
name: es-compare
description: Compare two rendered EnvGene effective sets and triage the differences. Use to prove a normalization or migration did not change deployed behaviour, by comparing the effective set rendered before and after the change.
---

# es-compare

Compares two `effective-set/` directories and writes a ranked Excel report. Running the tool is a plain CLI
step. The judgement is triaging the `mismatch` rows afterwards.

## When to use

After rendering the effective set before and after a change, for the same environment, once per environment.

## Inputs

- Two `effective-set/` directories, reference and candidate, and each environment id as `cluster/environment`.
- Optional: the Helm parameter catalog directory, built with `helm-param-catalog`. Supply it so a
  chart-unsupported deploy parameter ranks as `not_needed` rather than `mismatch`.
- Optional: a deploy-postfix rename map, supplied only when a postfix was renamed, and an exclusions file to
  persist reviewed verdicts across runs.

## Invoke

```sh
python3 compare_effective_sets.py <reference-es> <candidate-es> \
  --first-env <cluster>/<environment> --second-env <cluster>/<environment> \
  [--catalog-dir <catalog>] [--deployment-postfix-mapping-file <map.yaml>] [--exclusions-file <excl.yaml>]
```

See `README.md` for the full contract.

## Interpret the result

Read the counts, then the report. Each difference is ranked:

- `env_specific`, `not_needed`, `excluded` are accounted for. A result with only these is clean: the change
  did not alter deployed behaviour.
- `mismatch` is a real difference. Triage each one: an intended change, or a regression.

Run the triage only when `mismatch` rows exist. When there are many, isolate it in a subagent that reads the
report and returns the verdict, so the orchestrator context stays small. The catalog build and the compare run
themselves are plain steps, not subagents.

## Guardrails

- Never paste credential or secret values from the report into chat. Summarize them as counts.
- Never edit an input to silence a difference. Record an intended difference in the exclusions file instead.
