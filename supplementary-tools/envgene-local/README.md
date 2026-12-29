# envgene-local

A library that runs EnvGene locally, in the published master image.

Reusable wherever you need an effective set computed outside a CI pipeline: debugging a source change,
inspecting the generated set, or feeding another tool. The parameters normalization flow is one consumer that
renders the set before and after a change to compare them.

> [!WARNING]
> Alpha. The CLI and the output may change without notice, and it is not yet battle-tested. It needs access to
> the artifact registry and has not completed an end-to-end run yet. Verify the results before relying on it.

## Dependencies

`python3`, `docker`. The effective-set calculation runs inside the image, so no local Java or Python EnvGene
install is needed.

## Invoke

```sh
python3 envgene_local.py [<instance-repo>] \
  --env ENV_NAMES=<cluster>/<environment> \
  [--env KEY=VAL ...] [--env-file <dotenv>] \
  [--image ghcr.io/netcracker/qubership-envgene:<tag>] [--no-pull] [--platform <os/arch>]
```

- `<instance-repo>`: path to the instance repository. Optional, defaults to the current directory.
- `--env KEY=VAL`: one EnvGene variable, repeatable. `ENV_NAMES=<cluster>/<environment>` is required, here or
  in the env file, and selects the environment. One environment per run: multiple environments are not
  supported, and the tool errors on a missing or multi-valued ENV_NAMES.
- `--env-file <dotenv>`: a file of `KEY=VAL` lines holding the same EnvGene variables. `--env` overrides it.
- `--no-pull`: skip `docker pull` and use the image already present locally.
- `--platform <os/arch>`: force the docker platform, for example `linux/amd64` on an ARM host.

EnvGene is parameterized by environment variables, the same as in CI, so any pipeline variable (`SD_DATA`,
`CUSTOM_PARAMS`, `OPERATION_TYPE`, `EFFECTIVE_SET_CONFIG`, and the rest) goes through `--env` or `--env-file`.
The tool pulls the image (unless `--no-pull`), runs the single-job orchestrator in it, and writes
`<instance-repo>/environments/<cluster>/<environment>/effective-set/` plus the rebuilt environment objects.

When a variable is set in more than one place, the later source wins. Precedence, low to high: the tool's
defaults, the host-forwarded secrets, `--env-file`, then `--env`. So `--env KEY=VAL` overrides the same key in
`--env-file`. `CI_PROJECT_DIR` is fixed to the mount and cannot be overridden.

## How it renders

It rebuilds the environment from its current source and then calculates the effective set, so the result
reflects the source as it stands. A change to the source has to be rebuilt before the set is recalculated.

The run does not push anywhere and does not change your branch. It is not read-only, though: it writes the
rebuilt objects and `effective-set/` into the working tree, stages them, and makes a local commit it does not
push. Run it on a throwaway or dedicated copy. For a `crypt: true` repository it reads
`ENVGENE_AGE_PRIVATE_KEY` and `PUBLIC_AGE_KEYS` from the host environment.

## Image tag

`ghcr.io/netcracker/qubership-envgene` is a public GitHub Container Registry image, pullable without
authentication. The default `:latest` tracks the current master. Use a release tag to pin a specific version.

## Requirements and verification status

The render needs access to the artifact registry. Env build downloads the environment-template artifact, and
the calculator needs the application SBOMs and charts. Run this where the artifact registry is reachable, not
on an isolated host.

Verified so far: the docker command construction (unit tests) and, on real instance repositories, that the
orchestrator triggers the ENV_BUILDER flow and skips the gated steps (passport, warmup, inventory,
template-version). Not yet verified end to end: env build completing and the calculator producing a correct
`effective-set/`. Those steps fetch the template artifact and SBOMs from the registry, so the end-to-end render
is only testable where the registry is reachable.

## Tests

```sh
python3 -m pytest tests/
```

The tests cover the docker command construction, the env-var flow, and the pull and error paths with a mocked
`subprocess`. They do not run docker. The end-to-end render needs docker, the public image, and a real
instance repository.
