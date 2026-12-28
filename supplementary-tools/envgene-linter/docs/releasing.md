# Releasing EnvGene Linter

The package version lives in `pyproject.toml`. The PyPI development-status
classifier is Production/Stable. Use a new `X.Y.Z` version for every upload.

For installation and use without publication, follow
[Build and run locally](/supplementary-tools/envgene-linter/docs/local-build.md).

## Files to keep together

The project is already a standalone package. Copy these files if preparing a
separate release checkout:

- `src/envgene_linter/` - the complete Python package, including all rules
- `pyproject.toml` - metadata, runtime dependencies, and the CLI entry point
- `README.md` and `PYPI_README.md` - repository and package-index documentation
- `CHANGELOG.md` - changes by version and migration instructions
- `tests/` and `testdata/` - local synthetic tests, not distribution contents
- `scripts/check_dist.py` - distribution-content verification
- `docs/releasing.md` and `.gitignore` - release instructions and local ignores

Packaging follows `external-cred-provision`: `poetry-core` is the build backend,
`[project]` holds the metadata, and the console script is shorter than the PyPI
name. Do not copy its application code or dependencies. This project keeps its
`src/` layout and its own dependencies. `tests/`, `testdata/`, `docs/` and
`scripts/` are excluded from the source archive.

Do not copy real instance repositories, `.superpowers/`, `.venv/`, `.git/`,
local reports or session transcripts into a public release checkout.

## PyPI description

Poetry joins `PYPI_README.md` and `CHANGELOG.md`, in that order, into the package description.
Users read the installation instructions and full release history directly on PyPI.
Edit the instructions in `PYPI_README.md` and the history in `CHANGELOG.md`.
Do not copy the history into the instructions manually.
The description is those two files. It does not include Python source.

The wheel contains the `envgene_linter` package and the Cloud Passport schema.
The source archive adds the readme, changelog, and `pyproject.toml`.
Tests, documentation, scripts, and the rest of the EnvGene repository are excluded.

Both Markdown files are included in the source archive so a wheel rebuilt from it has the same description.
`scripts/check_dist.py` checks the complete description in the wheel and source archive metadata.
A new release is required to update the description on PyPI.

## Before publishing

1. The package metadata declares the Apache-2.0 license, the same license as the
   EnvGene repository and `qubership-external-cred-provision`.
2. Confirm ownership/availability of the `qubership-envgene-linter` project on PyPI.
3. Review and commit the intended changes on the branch selected for publication.
   A local build uses the working tree, including uncommitted files.
4. Update the [changelog](/supplementary-tools/envgene-linter/CHANGELOG.md) with the release changes and migration instructions.
   Finalize the version heading and remove any unreleased marker before building the release.
   PyPI preserves the description uploaded with that version.
5. Choose a new version. The GitHub Actions workflow sets it in the build
   and synchronizes `pyproject.toml` and `.github/release-drafter-config.yml` after publication.
   For a manual build, set the version before building.
   PyPI does not allow replacing an uploaded distribution with another file of the same name.

## Build and check locally

Run from `supplementary-tools/envgene-linter` with Python 3.12 or newer.
Read the version from the checkout. For a manual build, set `project.version` in
`pyproject.toml` first:

```bash
python3 -m venv .release-venv
source .release-venv/bin/activate
python -m pip install -e '.[dev,release]'
python -m pytest -q
python -m build
LINTER_VERSION=$(python -c 'import pathlib, tomllib; print(tomllib.loads(pathlib.Path("pyproject.toml").read_text())["project"]["version"])')
python -m twine check --strict "dist/qubership_envgene_linter-${LINTER_VERSION}.tar.gz" "dist/qubership_envgene_linter-${LINTER_VERSION}-py3-none-any.whl"
python scripts/check_dist.py
```

The default `python -m build` builds a source archive, then builds the wheel from
that archive. This verifies that the source archive includes the required code.
When build dependencies are already installed, `python -m build --no-isolation`
can perform the same builds without downloading build tools.

Test the wheel in another virtual environment, outside the source checkout.
Stay in `supplementary-tools/envgene-linter`, or return there, so `dist/` resolves:

```bash
LINTER_VERSION=$(python -c 'import pathlib, tomllib; print(tomllib.loads(pathlib.Path("pyproject.toml").read_text())["project"]["version"])')
python3 -m venv /tmp/envgene-linter-smoke
/tmp/envgene-linter-smoke/bin/python -m pip install "dist/qubership_envgene_linter-${LINTER_VERSION}-py3-none-any.whl"
/tmp/envgene-linter-smoke/bin/python -m pip check
/tmp/envgene-linter-smoke/bin/envgene-linter --help
/tmp/envgene-linter-smoke/bin/envgene-linter check --help
```

Use a disposable synthetic instance repository to check default HTML output and `--console` output.
Run `envgene-linter check` from its root, then repeat with an explicit path from another directory.
Both commands write a report and update `.gitignore` in the checked repository.
Confirm that the default output contains the absolute report path and no findings.

## Publish from GitHub Actions

Run **Publish to PyPI: qubership-envgene-linter** from the Actions tab. Enter the
release version as strict SemVer (`X.Y.Z`).

The workflow publishes when the run is on upstream `feature/envgene-linter-dev`
or `main` in `Netcracker/qubership-envgene`. Forks and other branches build and
test only. The repository secret `PYPI_API_TOKEN` supplies the PyPI token.

The workflow runs the test suite, builds the sdist and wheel, checks the
archive allowlist, smoke-tests `envgene-linter`, uploads both files to PyPI,
and commits the release version back to `pyproject.toml` and
`.github/release-drafter-config.yml` when either file differs.

If other commits land on that branch during publication, the sync rebases the version commit onto the current tip
and pushes again. The push is not forced.

Workflow file:
[envgene-linter-pypi-publish.yaml](/.github/workflows/envgene-linter-pypi-publish.yaml).

## Publish manually

Only run this after completing the checks and confirming the release contents:

```bash
LINTER_VERSION=$(python -c 'import pathlib, tomllib; print(tomllib.loads(pathlib.Path("pyproject.toml").read_text())["project"]["version"])')
python -m twine upload "dist/qubership_envgene_linter-${LINTER_VERSION}.tar.gz" "dist/qubership_envgene_linter-${LINTER_VERSION}-py3-none-any.whl"
```

Authenticate through Twine's supported interactive or trusted-publishing flow.
For API-token authentication, the username is `__token__` and the password is
the PyPI token. Never put a token in source files, command arguments or commits.
Upload the two explicit reviewed files, not a wildcard that could include old
builds. Prefer the GitHub Actions workflow above for a normal release.

After publication, verify installation in a fresh environment:

```bash
LINTER_VERSION=$(python -c 'import pathlib, tomllib; print(tomllib.loads(pathlib.Path("pyproject.toml").read_text())["project"]["version"])')
python -m pip install --no-cache-dir "qubership-envgene-linter==${LINTER_VERSION}"
envgene-linter --help
```

Official reference: [Packaging Python Projects](https://packaging.python.org/en/latest/tutorials/packaging-projects/)
