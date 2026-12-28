# Build and run EnvGene Linter locally

- [Requirements](#requirements)
- [Install directly from source](#install-directly-from-source)
- [Build distribution files](#build-distribution-files)
- [Install the wheel](#install-the-wheel)
- [Run a check](#run-a-check)
- [Publish to PyPI](#publish-to-pypi)

You can build and use the current checkout without publishing it to PyPI.
Local installation uses your working files, including uncommitted changes.

## Requirements

- Python 3.12 or newer with pip.
- A checkout of the EnvGene repository.
- A local EnvGene repository containing `environments/`, `templates/`, or both.

The commands below use Bash. Use `python3` instead of `python` if that is your Python command.
If pip reports `externally-managed-environment`, use a virtual environment.
Keep the same Python environment active when you install and run the linter.

From the EnvGene repository root, enter the module:

```bash
cd supplementary-tools/envgene-linter
```

## Install directly from source

For local use without keeping distribution files, run from the module directory:

```bash
python -m pip install --upgrade .
```

Pip builds and installs the local source and its dependencies. It does not upload anything to PyPI.
Repeat this command after changing the source, then follow [Run a check](#run-a-check).

For development, use an editable installation so source changes take effect without reinstalling:

```bash
python -m pip install -e '.[dev]'
python -m pytest -q
```

## Build distribution files

To create files you can install later or share, run from the module directory:

```bash
python -m pip install build twine
python -m build
```

The build creates two files in `dist/`:

- `qubership_envgene_linter-<version>-py3-none-any.whl`: the installable wheel.
- `qubership_envgene_linter-<version>.tar.gz`: the source distribution.

The version comes from `project.version` in `pyproject.toml`. You do not need to change it for local use.
The build includes the instructions and changelog in the package description.
Build tools and runtime dependencies may be downloaded from your configured package index.

If the build backend is already installed, `python -m build --no-isolation` builds without creating
a separate build environment. The backend requirement is declared in `[build-system]` in `pyproject.toml`.

Read the version from the checkout and verify its two archives:

```bash
LINTER_VERSION=$(python -c 'import pathlib, tomllib; print(tomllib.loads(pathlib.Path("pyproject.toml").read_text())["project"]["version"])')
python -m twine check --strict "dist/qubership_envgene_linter-${LINTER_VERSION}.tar.gz" "dist/qubership_envgene_linter-${LINTER_VERSION}-py3-none-any.whl"
python scripts/check_dist.py
```

These checks validate package metadata, archive contents, and the embedded PyPI description.
They do not publish the package.

## Install the wheel

From the module directory, using `LINTER_VERSION` from the previous step:

```bash
python -m pip install --force-reinstall "dist/qubership_envgene_linter-${LINTER_VERSION}-py3-none-any.whl"
python -m pip check
```

`--force-reinstall` replaces an installed package even if your local build has the same version number.
For another machine, copy the wheel and install it with `python -m pip install /path/to/package.whl`.
That machine also needs Python 3.12 or newer and access to the runtime dependencies.

## Run a check

From any directory, pass the repository root:

```bash
envgene-linter check /path/to/instance-repository
```

For an explicit instance path, use `-i` instead of the positional argument:

```bash
envgene-linter check -i /path/to/instance-repository
```

To include local template sources in PLACE-12 recommendations, supply both paths:

```bash
envgene-linter check -i /path/to/instance-repository -t /path/to/template-repository
```

To run TPL-11 against a separate template, pass both paths and the rule:

```bash
envgene-linter check -i /path/to/instance-repository -t /path/to/template-repository -r TPL-11
```

`-i` is the instance and supplies `current_env`. `-t` is the template. Reports stay in the instance.

Instance macros run without a template. Pass only `-i`, or run the command from the instance repository:

```bash
envgene-linter check -i /path/to/instance-repository -r TPL-11
envgene-linter check -r TPL-11
```

The long options are `--instance-repo` and `--template-repo`.
To run one or more rules, pass `-r` / `--rule`. Repeat the option or separate IDs with commas.
A named rule runs even when its build flag is off. Without `-r`, every enabled rule runs.

```bash
envgene-linter check /path/to/instance-repository -r PLACE-1
envgene-linter check /path/to/instance-repository -r PLACE-1,PLACE-2
envgene-linter check /path/to/instance-repository -r PLACE-1 -r PLACE-2
```

The template option accepts a repository root or its `templates/` directory.
Without `-t`, PLACE-12 gives portable ParameterSet YAML and logical attachment instructions.
With `-t`, resolved recommendations identify exact template files and edits.
Template context does not trigger a separate template check or report.

Or run from the checked repository root:

```bash
envgene-linter check
```

Both report locations appear in the terminal:

```text
HTML report saved here: /path/to/instance-repository/envgene-linter-report.html
JSON report saved here: /path/to/instance-repository/envgene-linter-report.json
```

When the check uses a Helm parameter catalog, the terminal also prints:

```text
Helm parameter catalog saved here: /path/to/instance-repository/envgene-linter-helm-parameter-catalog
```

Open the HTML report in your browser. Use the JSON report for automated processing or AI tools.
Add `--console` if you also want findings in the terminal.
Each successful check replaces both reports in the checked repository and adds their filenames to its `.gitignore`.
When PLACE-13 uses a Helm parameter catalog, that check also writes
`envgene-linter-helm-parameter-catalog` next to the reports.
The catalog notice appears only for that run. A later check with no catalog removes the directory.
Recommendations do not change configuration files.
For template-only checks and the complete option reference, see
[Choosing the repository to check](/supplementary-tools/envgene-linter/README.md#choosing-the-repository-to-check).

## Publish to PyPI

Local builds and PyPI releases use the same package configuration.
Publication is a separate action and requires a new release version.
Follow [Releasing EnvGene Linter](/supplementary-tools/envgene-linter/docs/releasing.md) to publish through GitHub Actions
or upload reviewed distribution files manually.
