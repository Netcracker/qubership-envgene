# es-compare

A library that compares two rendered EnvGene effective sets and reports ranked parameter and credential
differences. Self-contained, with no network and no EnvGene imports.

> [!WARNING]
> Alpha. The CLI and the output may change without notice, and it is not yet battle-tested. Verify the results
> before relying on it.

## Dependencies

`python3`, `PyYAML`, `openpyxl`. No network, no external EnvGene imports.

## Invoke

```sh
python3 compare_effective_sets.py \
  <first-effective-set-dir> <second-effective-set-dir> \
  --first-env  <cluster>/<environment> \
  --second-env <cluster>/<environment> \
  [--catalog-dir <helm-parameter-catalog-dir>] \
  [--deployment-postfix-mapping-file <mapping.yaml>] \
  [--exclusions-file <exclusions.yaml>] \
  [--output <report.xlsx>]
```

The two positional arguments are the `effective-set/` directories. The script writes an Excel report (default
`tmp/effective-set-comparison.xlsx`) and exits 0 (report only, not a pass/fail gate).

## Output

An `.xlsx` with four sheets: `Summary` (the two paths, the environment IDs, and counts per rank), `Applications`
(app present in both sides per context), `Parameter difference summary` (grouped per namespace with counts), and
`Parameter differences` (one row per unequal or missing value).

Each difference carries a rank:

- `env_specific`: equal after substituting cluster, environment, and namespace names. No change to review.
- `not_needed`: a deployment parameter the application's Helm chart does not accept (key absent from the
  catalog's `supportedParameters`). Assigned only in the deployment context, only for keys outside a per-service
  parameters file, and only when a catalog is supplied for that application.
- `mismatch`: any other difference. Needs review.
- `excluded` / `discuss`: human verdicts persisted in the exclusions file, re-applied across runs.

## Optional inputs

- `--catalog-dir`: a Helm parameter catalog. Build it from the Solution Descriptor with the sibling
  `helm-param-catalog` tool. It has a default location next to the script, so a catalog built there is picked up
  without the flag. Without any catalog, `not_needed` is never assigned, so legitimately-removed parameters
  read as `mismatch`.
- `--deployment-postfix-mapping-file`: a YAML file with `old-postfix: new-postfix` entries under a
  `deploymentPostfixes` key. Supply only when a deploy postfix is renamed between the two sides, so the renamed
  namespace is treated as `env_specific`, not `mismatch`.
- `--exclusions-file`: persists reviewed `excluded` and `discuss` rows so a repeated run does not re-surface
  them.

## Use cases

- Regression-check a change: compare the effective set rendered before a change against the one rendered after,
  for the same environment. A clean result holds only `env_specific`, `not_needed`, and `excluded` rows, and any
  `mismatch` is a real change to review. This is how the parameters normalization flow uses it as an oracle.
- Compare two versions or two branches of the same environment to see what a bump or a refactor changed.
- Compare two environments to see where they legitimately differ. Both sides must expose the same number of
  namespaces, so this fits environments of the same shape.

## Tests

```sh
python3 -m pytest tests/
```
