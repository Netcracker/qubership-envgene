---
name: envgene-local
description: Run EnvGene locally in the published master image. Today it renders an effective set so a normalization or migration can be compared before and after, and it is meant to grow toward a full local EnvGene run. Use to produce the two effective sets the es-compare oracle consumes.
---

# envgene-local

Runs EnvGene locally in the published image. Today it renders
`environments/<cluster>/<environment>/effective-set/`, and it is meant to grow toward a full local run of
EnvGene. A deterministic step, not a judgement step. Do not wrap it in a subagent.

## When to use

Once per environment per side of a comparison: render the set before a normalization, and again after, so the
oracle can diff them.

## Inputs

- The instance repository path. Optional, defaults to the current directory.
- EnvGene variables through `--env KEY=VAL` or an `--env-file` dotenv, the same as CI.
  `ENV_NAMES=<cluster>/<environment>` is required and selects the environment. One environment per run:
  multiple environments are not supported.
- Registry access: env build downloads the environment-template artifact and the calculator needs the
  application SBOMs and charts, so run this where the artifact registry is reachable (VPN and credentials).
- An image tag for the current master, from `ghcr.io/netcracker/qubership-envgene` (public, no login).
- For a `crypt: true` repository, `ENVGENE_AGE_PRIVATE_KEY` and `PUBLIC_AGE_KEYS`, forwarded from the host
  environment when set.

## Invoke

```sh
python3 envgene_local.py [<instance-repo>] --env ENV_NAMES=<cluster>/<environment> [--env KEY=VAL ...] \
  [--env-file <dotenv>] [--image <ref>] [--no-pull] [--platform <os/arch>]
```

See `README.md` for the full contract. The render re-builds the environment from its current source and then
calculates the set, because normalization changes the authored ParameterSets.

## Interpret the result

- Success prints `Effective set: <path>`. A missing output directory, a non-zero docker exit, or a missing
  environment directory is a hard error. Stop and report it.
- Use the same image tag for both sides of a comparison, so the diff reflects the source change, not an
  EnvGene version change.

## Guardrails

- Never print credential values from the rendered set.
- Every run writes into the mounted repository (rebuilt objects, effective set, and a local commit), so run it
  on a throwaway or dedicated working copy, not on a repository whose state you care about.
