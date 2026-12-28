# EnvGene Linter

- [Install](#install)
- [Run a check](#run-a-check)
- [Run selected rules](#run-selected-rules)
- [Open the report](#open-the-report)
- [Troubleshooting](#troubleshooting)

EnvGene Linter checks EnvGene instance and template repositories and saves findings in HTML and JSON reports.
Template-only repositories are checked by TPL-1, TPL-4, TPL-6, and TPL-11. Other implemented checks require instance inputs.
The command does not modify configuration files.

## Install

You need Python 3.12 or newer with pip.
The Python command can be named `python` or `python3`, depending on your installation.
Check which command is available with `python --version` or `python3 --version`.
Use one of the following commands with Python 3.12 or newer to install or update the tool:

```bash
python -m pip install --upgrade qubership-envgene-linter
```

Or, if your Python command is `python3`:

```bash
python3 -m pip install --upgrade qubership-envgene-linter
```

On Windows, you can also use `py -m pip` if the Python launcher is installed.
You do not need to download the source repository or build the package.

## Run a check

Open a terminal in your repository root: the directory containing `environments/`, `templates/`, or both.
Run:

```bash
envgene-linter check
```

To check a repository without changing directories, pass its path or `-i`:

```bash
envgene-linter check /path/to/instance-repository
envgene-linter check -i /path/to/instance-repository
```

Use either the positional path or `-i`, not both. Without either, the command checks the current directory.
Add `--console` to also print findings in the terminal. Both report files are still written.

To compare PLACE-12 candidates with local template sources, pass `-t` as well.
The path can be the template repository root or its `templates/` directory.

```bash
envgene-linter check -i /path/to/instance-repository -t /path/to/template-repository
```

To run TPL-11 against a separate template, pass the instance, the template, and the rule:

```bash
envgene-linter check -i /path/to/instance-repository -t /path/to/template-repository -r TPL-11
```

The instance supplies `current_env`. The template is where the literals are read. Reports stay in the instance.
On the template, TPL-11 compares each literal with that value on any key.
When the template folder matches an `envTemplate.artifact` name, only those environments supply the compared values.

Instance macros run without a template. On an instance repository they check ParameterSets
named in `envSpecificParamsets`, including a copied cluster endpoint or service address.
A whole ParameterSet value that equals this environment's name points at `{{ current_env.name }}`.
A `.yml` or `.yaml` ParameterSet must become `.yml.j2` or `.yaml.j2` before that Jinja macro can render.
A macro value inside a longer deploy value is replaced in place with that macro.
A copied cluster API port stays silent. TPL-11 does not suggest `${CLOUD_API_PORT}`.
The Cloud Passport stays a source of those values and is not a finding target.
From the instance repository, or with only `-i`:

```bash
envgene-linter check -i /path/to/instance-repository -r TPL-11
envgene-linter check -r TPL-11
```

The long options are `--instance-repo` and `--template-repo`.
Template context does not render Jinja, download artifacts, or run a separate template check.

PLACE-13 downloads Helm charts when the instance has a solution descriptor, unless you pass `--helm-parameter-catalog` with catalogs you already have.
GitHub Packages needs `GITHUB_TOKEN` or `GH_TOKEN` with `read:packages`. The token is not written into the report.
If PLACE-13 cannot finish, the report names the error first and the other rules still run.

## Run selected rules

Without `-r`, every enabled rule runs.
Pass `-r` or `--rule` to run only the rules you name.
Repeat the option or separate IDs with commas. A repeated ID runs once.
Use the rule key, such as `INT-2` or `PLACE-1`.
A key that is not a rule ID is rejected, and the command exits with code 2 before it writes a report.

```bash
envgene-linter check -r INT-2
envgene-linter check -r PLACE-1,PLACE-2
envgene-linter check -r PLACE-1 -r PLACE-2
envgene-linter check -i /path/to/instance-repository -t /path/to/template-repository -r TPL-11
```

For TPL-11, `-i` is the instance and `-t` is the template.
Omit `-t` to check the instance macros only.
One repository that contains both `environments/` and `templates/` needs only its own path.

A named rule runs even when its build flag is off.
`PLACE-1`, `NAME-1`, `NAME-3`, and `NAME-4` are off in this build.
Naming one of them runs it for that command and does not change the build flags.
The report lists only the rules from that command.

## Open the report

When the check finishes, the terminal shows both report locations, for example:

```text
HTML report saved here: /path/to/instance-repository/envgene-linter-report.html
JSON report saved here: /path/to/instance-repository/envgene-linter-report.json
```

When the check uses a Helm parameter catalog, the same directory also receives
`envgene-linter-helm-parameter-catalog/`.

Open the HTML file in your browser. Below the heading, the page says that the report lists
findings from a check of an EnvGene configuration repository and links to the
EnvGene Configuration Standard
<https://github.com/Netcracker/qubership-envgene/blob/main/docs/configuration-standard.md>.
Each finding shows FILE, ISSUE, and FIX SUGGESTION as columns.
The page uses the window width. On a narrow screen the same fields stack.
An open rule card explains the rule under its name, then says whether changing those findings
affects Effective Set generation.
PLACE-6, PLACE-10, PLACE-13, SEC-3, VAL-4, and TPL-1 ask you to study the findings and decide yourself.
Every other implemented rule says the suggested values can be changed automatically.
When several parameters share the same files, they appear in one finding.
The issue names every parameter, and each file appears once.
Use the JSON file for automated processing. It is an array of findings with `rule_id`, `rule_title`, `files`, `issue`, `action`, and `fix_suggestion`.
JSON `action` is `Review` for those same rules and `Fix` for every other rule.
A skipped check and a rule that did not finish stay `Review`.
An empty result is `[]`.

Every successful check replaces both reports. Their filenames are added to the repository's `.gitignore`.
A saved Helm parameter catalog is written beside them, and its directory name is added to `.gitignore`.
A later check with no catalog removes that directory.
Exit code `0` means the check completed, including runs with findings.
Exit code `2` means the command or its arguments could not be completed.

## Troubleshooting

- If pip reports `externally-managed-environment`, install in a Python virtual environment.
  A virtual environment is optional for the linter, but some systems require one for pip installations.
- If the terminal cannot find `envgene-linter`, check that your Python scripts directory is on `PATH`.
  If you installed in a virtual environment, activate that environment first.
- If neither `environments/` nor `templates/` is found, run the command from the repository root.
- For template-only repositories, HTML and console output mark unsupported checks as `Not applicable`. JSON omits them.
  TPL-1, TPL-4, TPL-6, and TPL-11 still run unless you pass `-r` or their build flags are off.

Findings are for review. The command does not edit the repository.
