# EnvGene Linter

EnvGene Linter checks local **EnvGene instance and template repositories**.
Instance checks cover placement, naming, secret handling, reference integrity, and structured values.
Template-only repositories are checked by TPL-1, TPL-4, TPL-6, and TPL-11. The linter saves HTML and JSON reports and prints their absolute paths.
Use `--console` to also print findings in the terminal.

See the [changelog](/supplementary-tools/envgene-linter/CHANGELOG.md) for release changes and migration instructions.

Most instance rules check files selected by supported local references or known generator usage.
INT-4 also examines recognized unconnected authored entities for review.
TPL-1 checks Jinja in YAML under `templates/`, `environments/`, and `configuration/`, regardless of bindings.
It ignores YAML comments and allows `.j2` files regardless of their directory, including under `environments/`.
A `.j2` file with Jinja is not an incomplete check.
Jinja in a `.yml` or `.yaml` file remains a finding. The hint asks to rename that file to `.yml.j2` or `.yaml.j2`.
TPL-4 reviews missing presence protection. TPL-6 checks template statements and allows filters and raw blocks.
TPL-6 also reviews unsupported or unconfirmed legacy-expression compatibility after modeling EnvGene processing.
The linter does not generate environments, render Jinja templates, or automatically fix configuration files.
Most checks run locally. PLACE-13 downloads Helm charts when the instance has a solution descriptor,
unless you pass `--helm-parameter-catalog`.

## Contents

- [Requirements](#requirements)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Choosing the repository to check](#choosing-the-repository-to-check)
- [Command reference](#command-reference)
- [Run selected rules](#run-selected-rules)
- [Reading findings](#reading-findings)
- [HTML reports](#html-reports)
- [JSON reports](#json-reports)
- [Implemented rules](#implemented-rules)
  - [PLACE-12 template-default candidates](#place-12-template-default-candidates)
  - [PLACE-10 directory mapping](#place-10-directory-mapping)
  - [SEC-1 detection limits](#sec-1-detection-limits)
  - [SEC-3 runtime parameters](#sec-3-runtime-parameters)
  - [SEC-4 Credential pair references](#sec-4-credential-pair-references)
  - [SEC-5 secret-protection review](#sec-5-secret-protection-review)
  - [INT-2 reference resolution](#int-2-reference-resolution)
  - [INT-4 candidates for review](#int-4-candidates-for-review)
  - [INT-3 definitions at multiple scopes](#int-3-definitions-at-multiple-scopes)
  - [NAME-8 default passport naming](#name-8-default-passport-naming)
- [Build-time rule switches](#build-time-rule-switches)
- [What is checked](#what-is-checked)
- [Exit codes and CI](#exit-codes-and-ci)
- [Troubleshooting](#troubleshooting)
- [Development and further documentation](#development-and-further-documentation)

## Requirements

- Python **3.12 or newer**, with `pip`.
- A local EnvGene repository containing `environments/`, `templates/`, or both.

## Installation

The Python command can be named `python` or `python3`, depending on your installation.
Check which command is available with `python --version` or `python3 --version`.
Use one of the following commands with Python 3.12 or newer to install or update the tool from PyPI:

```bash
python -m pip install --upgrade qubership-envgene-linter
```

Or, if your Python command is `python3`:

```bash
python3 -m pip install --upgrade qubership-envgene-linter
```

On Windows, you can also use `py -m pip` if the Python launcher is installed.
The package name is `qubership-envgene-linter`, and the installed command is `envgene-linter`.
You do not need a source checkout or a local build.

A virtual environment is optional for the linter. If pip reports `externally-managed-environment`,
install in a virtual environment as required by your Python installation.

## Quick start

Open a terminal in your repository root, the directory containing `environments/` or `templates/`, and run:

```bash
envgene-linter check
```

The command creates both reports and prints their absolute paths:

```text
HTML report saved here: /path/to/instance-repository/envgene-linter-report.html
JSON report saved here: /path/to/instance-repository/envgene-linter-report.json
```

When the check uses a Helm parameter catalog, the same directory also receives
`envgene-linter-helm-parameter-catalog/`.
Open the HTML file in a browser. Use the JSON file for automated processing or AI tools.
To also print findings in the terminal:

```bash
envgene-linter check --console
```

To check another repository, pass its path:

```bash
envgene-linter check /path/to/instance-repository
```

To run one rule, pass its key.
[Run selected rules](#run-selected-rules) covers several rules and rules that are off in the build.

```bash
envgene-linter check -r INT-2
```

To review ParameterSets with their local template sources, supply both paths:

```bash
envgene-linter check -i /path/to/instance-repository -t /path/to/template-repository
```

To compare `current_env` values with a separate template, pass both repository paths and select TPL-11:

```bash
envgene-linter check -i /path/to/instance-repository -t /path/to/template-repository -r TPL-11
```

To check instance macros without a template, pass only the instance, or run the command from that repository:

```bash
envgene-linter check -i /path/to/instance-repository -r TPL-11
envgene-linter check -r TPL-11
```

The second command uses the current directory.
It still reports a copied cluster endpoint or service address.
A whole ParameterSet value that equals this environment's name points at `{{ current_env.name }}`.
A `.yml` or `.yaml` ParameterSet must become `.yml.j2` or `.yaml.j2` before that Jinja macro can render.
A deploy value that contains a cluster or service macro value inside a longer string points at the
same value with that part replaced by the macro.
A copied cluster API port stays silent. TPL-11 does not suggest `${CLOUD_API_PORT}`.
The hint names the macro and the value it contains, for example
`Replace it with ${CLOUD_PUBLIC_HOST}, which contains **host**.`

Every successful check writes both reports and adds their filenames to the checked repository's `.gitignore`.
See [HTML reports](#html-reports) and [JSON reports](#json-reports) for details.

## Choosing the repository to check

The optional argument identifies the **repository root**, which contains `environments/`, `templates/`, or both.
A template-only repository does not need `environments/`. TPL-1, TPL-4, TPL-6, and TPL-11 run there.
Other checks are not yet supported in this mode and appear as `Not applicable` in HTML and console reports.
Use `-i PATH` or `--instance-repo PATH` instead of the positional argument for an explicit instance path.
Supplying both forms is an error, even if the paths are equal.
Without either form, the linter checks the current directory. It does not search parent directories.
Paths may be absolute or relative to your current working directory. Quote paths containing spaces.

The optional `-t PATH` or `--template-repo PATH` supplies local template context for PLACE-12
recommendations and for TPL-11 `current_env` comparisons.
It accepts the template repository root or its `templates/` directory.
Both reports remain in the checked repository. The template source does not receive a separate check or report.

A typical layout is:

```text
instance-repository/
└── environments/
    ├── parameters/
    │   └── shared-deploy.yml
    └── cluster-a/
        ├── cloud-passport/
        │   └── passport.yml
        ├── parameters/
        │   └── cluster-deploy.yml
        └── env-a/
            └── Inventory/
                ├── env_definition.yml
                └── parameters/
                    └── service-deploy.yml
```

In instance repositories, environments are discovered through `<cluster>/<environment>/Inventory/env_definition.yml`.
Directory names identify clusters and environments. Individual entity directories are optional when not used.

Merely placing a file in `parameters/` does not make it eligible for rule findings. For example, this fragment in `Inventory/env_definition.yml` connects a ParameterSet by filename stem:

```yaml
envTemplate:
  envSpecificParamsets:
    cloud:
      - service-deploy
```

Here `service-deploy` refers to a filename stem such as `service-deploy.yml`, `service-deploy.yaml`,
or `service-deploy.json`. ParameterSet discovery searches nested directories under each supported `parameters/`
directory. The resolver preserves those relative paths when applying repository, cluster, and environment
replacement and merge rules. The internal `name` field does not select a file.
Reference checks, content rules, and Effective Set merging use the same selected inputs.

## Command reference

```text
envgene-linter check [OPTIONS] [REPO]
```

| Argument or option              | Meaning                                                              |
|---------------------------------|----------------------------------------------------------------------|
| `REPO`                          | Optional checked repository root.                                    |
| `-i, --instance-repo PATH`      | Instance repository to check instead of `REPO`.                      |
| `-t, --template-repo PATH`      | Optional local template source for PLACE-12 and TPL-11.              |
| `-r, --rule RULE`               | Run only these rules. Repeat the option or separate IDs with commas. |
| `--helm-parameter-catalog PATH` | Optional directory of ready Helm parameter catalogs for PLACE-13.    |
| `--console`                     | Also print findings in the terminal. Both files are still generated. |
| `--help`                        | Show command help and exit.                                          |

Without `REPO` or `-i`, check the current directory. Supplying both is an error.

PLACE-13 runs when the instance has a solution descriptor. The linter then downloads the Helm charts named there and builds a catalog for that run.
GitHub Packages needs `GITHUB_TOKEN` or `GH_TOKEN` with `read:packages`. The token is not written into the report.
Pass `--helm-parameter-catalog` to skip the download and use catalogs you already have.
An instance with no solution descriptor marks PLACE-13 not applicable. If the check cannot finish, the report names the error first and the other rules still run.

```bash
envgene-linter --help
envgene-linter check --help
```

Without `-r`, all applicable enabled rules run. HTML and JSON output are automatic and require no format flag.
There are no CLI options for automatic fixes, strict mode, baselines, or custom report paths.

## Run selected rules

Pass `-r` or `--rule` to run only the rules you name.
Repeat the option or separate IDs with commas. A repeated ID runs once.
Use the rule key from the implemented-rules table, such as `PLACE-1`.
A key that is not in that table, including a lowercase ID, is rejected.
The command then exits with code 2 and does not write a report.

```bash
envgene-linter check -r PLACE-1
envgene-linter check -r PLACE-1,PLACE-2
envgene-linter check -r PLACE-1 -r PLACE-2
envgene-linter check -r NAME-1
envgene-linter check -i /path/to/instance-repository -t /path/to/template-repository -r TPL-11
```

TPL-11 reads `current_env` values from the instance and literals from the template.
`-i`, or the positional path, is the instance. `-t` is the template repository root, or its `templates/` directory.
The reports are written in the instance.
A repository that already contains `environments/` and `templates/` needs only that one path.
A template repository with no `environments/` still runs TPL-11.
Without instance values, it reports a literal on a known parameter name.
Omit `-t` to check only the instance.
From the instance repository root, `envgene-linter check -r TPL-11` is enough.
That run still reports a copied cluster endpoint or service address
in a ParameterSet named in `envSpecificParamsets`. A whole value that equals this environment's
name points at `{{ current_env.name }}`. A `.yml` or `.yaml` ParameterSet must become `.yml.j2`
or `.yaml.j2` before that Jinja macro can render. A macro value inside a longer deploy value is
replaced in place with that macro. A copied cluster API port stays silent.
The Cloud Passport stays outside that check.

`PLACE-1`, `NAME-1`, `NAME-3`, and `NAME-4` are off in the current build.
Naming one of them runs it for that command and does not change the build flags.
The report lists only the rules from that command.
Rules that did not run are omitted, including enabled rules you left out.

## Reading findings

With `--console`, the terminal report groups findings by the rules that ran.
An applicable rule without findings shows `No findings`. Reports omit rules that did not run.
For template-only repositories, `Not applicable` marks checks not yet supported in this mode.
It does not establish that the corresponding standard rules are irrelevant to template objects.

Each finding contains one or more `path:line:column` locations, followed by its severity, a description and a suggested action. Line and column numbers start at 1. File-level checks use `1:1`, which does not mean that the first YAML key is invalid.

The JSON report records `action` as `Fix` or `Review` for the whole rule.
`Review` is used for PLACE-6, PLACE-10, PLACE-13, SEC-3, VAL-4, and TPL-1.
The same Review value applies to PLACE-11, INT-5, VAL-1, VAL-3, VAL-5, VAL-6,
VAL-7, VAL-8, VAL-9, VAL-10, TPL-8, TPL-9, and TPL-16 when those rules emit findings.
Every other rule writes `Fix`.
A skipped check and a rule that did not finish stay `Review`.
The HTML report does not show that field.
Each open HTML rule card explains the rule under its name.
The card then says whether changing the findings affects Effective Set generation.
The tool does not perform the recommended change.
Several locations in one finding identify the files involved in the same condition.
Several rules may report independent issues on the same file.

When several parameters share the same files, scope, and action, they appear in one finding.
The issue names every parameter, and each file appears once.
A PLACE-2 finding still names every repeated key, and each key remains a separate removal.
A PLACE-1 move to a repository ParameterSet still waits while PLACE-12 also names that key.

Discovery and parsing skip notes always go to **stderr**, even without `--console`.
With `--console`, findings go to **stdout**. A skipped input may not have been checked fully.
Recoverable YAML, JSON, and Jinja read or parser failures retain independent checks and replace both reports.
Unavailable inputs remain unknown. Incomplete merge data cannot confirm PLACE-1 promotion or PLACE-2 removal.
`No findings` means that the rule found no reportable condition in its eligible inputs.
It does not mean that every file in the repository was validated.

## HTML reports

Every successful check writes a self-contained HTML report, including runs with no findings.
The header and browser tab title show the repository's root folder name, without its full local path.
Below the heading, the page says that the report lists findings from a check of an EnvGene
configuration repository and links to the EnvGene Configuration Standard
<https://github.com/Netcracker/qubership-envgene/blob/main/docs/configuration-standard.md>.
The page works offline and uses collapsible sections for rules with findings.
Each open section shows FILE, ISSUE, and FIX SUGGESTION as columns.
The collapsed heading shows how many findings the section holds.
An open card then explains the rule in a few sentences, under the rule name.
The card then states the Effective Set effect of changing those findings.
PLACE-6, PLACE-10, PLACE-13, SEC-3, VAL-4, and TPL-1 say that changing the values
affects Effective Set generation, and that you should study the findings and decide yourself.
Every other implemented rule says the findings do not affect the Effective Set
and that the suggested values can be changed automatically.
The page uses the full window width. Long paths, issues, and suggestions wrap inside their column.
On a narrow screen the same fields stack for reading.
The HTML report does not display the finding type.
A report with no findings displays `No findings` when no sources were skipped.
Skipped checks appear in a visible `Incomplete checks` section. A skip-only report says
`No findings in the checked sources`.

On each check:

1. The linter creates or overwrites `<REPO>/envgene-linter-report.html` and `<REPO>/envgene-linter-report.json`.
   When PLACE-13 uses a Helm parameter catalog, it also writes `<REPO>/envgene-linter-helm-parameter-catalog/`
   with `index.yaml` and one YAML file per application version.
   A later check that has no catalog removes that directory.
2. After writing the reports, it adds their filenames to `<REPO>/.gitignore` if needed.
   The catalog directory name is added when the catalog is written.
   Existing ignore entries are preserved.
3. It prints `HTML report saved here: <absolute-path>` and `JSON report saved here: <absolute-path>` to stderr.
   A saved catalog adds `Helm parameter catalog saved here: <absolute-path>`.

The `--console` flag adds a terminal report. Configuration files are not changed.
The `--html` flag was removed in `0.0.2`. Remove it from existing commands.

Reports from some rules can contain configuration values in finding messages. SEC-5 redacts secret values, Credential IDs, variable names, source expressions and remote-store paths from its findings, and INT-2 uses generic reference-kind keys and messages without IDs, expressions or secret values. These guarantees are specific to those rules. The tool does not upload reports; inspect their contents before sharing them or publishing them as CI artifacts.

## JSON reports

`envgene-linter-report.json` is a UTF-8 JSON array with one object per finding or structured skipped check.
It contains the same findings as HTML, in the same rule order, with all locations for each finding kept together.
Messages are plain text, without HTML escaping. The file uses two-space indentation and ends with a newline.

| Field | JSON type | Meaning |
| --- | --- | --- |
| `rule_id` | String | Rule identifier, such as `PLACE-1`. |
| `rule_title` | String | Rule title shown in the HTML heading, without the ID prefix. |
| `files` | Array of strings | All affected locations as `path:line:column`. Paths inside the checked repository are relative, with `/` separators. |
| `issue` | String | Description of the finding. |
| `action` | String | Rule action: `Fix` or `Review`. Skipped checks and unfinished rules stay `Review`. |
| `fix_suggestion` | String | Recommendation for resolving or reviewing the finding. |

The following example uses synthetic repository paths:

```json
[
  {
    "rule_id": "PLACE-1",
    "rule_title": "Same value belongs on a higher layer",
    "files": [
      "environments/cluster-a/env-a/Inventory/parameters/service-deploy.yml:3:3",
      "environments/cluster-a/env-b/Inventory/parameters/service-deploy.yml:3:3"
    ],
    "issue": "Key LOG_LEVEL has the same value in 2 environments of cluster cluster-a.",
    "action": "Fix",
    "fix_suggestion": "Move LOG_LEVEL to environments/cluster-a/parameters/ and remove the environment copies."
  }
]
```

When several parameters share one finding, `issue` and `fix_suggestion` name every parameter,
and `files` lists each file once.

Structured skipped checks use the same fields, with `action: "Review"` and an issue beginning `Check skipped:`.
Their locations identify the affected source, and their suggestions ask for a rerun after resolving the source problem.
No findings or structured skips produces `[]`, including when all rules are disabled.
Disabled and inapplicable rules have no entries. Other skip diagnostics remain in HTML and stderr,
so `[]` does not prove complete coverage.
JSON serialization uses existing finding messages and recommendations. It does not reread or embed complete source
files.

## Implemented rules

The table lists the 24 rules enabled by default. Each link opens the processing algorithm and its coverage limits.

| Rule                                                                         | Checks                                                                                                                 | Severity / JSON action                    |
|------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------|-------------------------------------------|
| [PLACE-2](/supplementary-tools/envgene-linter/docs/algorithms/place2.md)     | A repeated value can be removed while preserving all known local selected consumers                                    | Warning or Information / Fix              |
| [PLACE-3](/supplementary-tools/envgene-linter/docs/algorithms/place3.md)     | A selected Cloud Passport is outside the cluster layer                                                                 | Warning / Fix                             |
| [PLACE-4](/supplementary-tools/envgene-linter/docs/algorithms/place4.md)     | Cloud Passport contract keys occur in selected ParameterSets                                                           | Warning / Fix                             |
| [PLACE-6](/supplementary-tools/envgene-linter/docs/algorithms/place6.md)     | Connected pipeline and end-to-end ParameterSets bind to a target other than Cloud                                      | Warning / Review                          |
| [PLACE-7](/supplementary-tools/envgene-linter/docs/algorithms/place7.md)     | A connected ParameterSet reference is shared across deploy, end-to-end, or technical categories in an environment      | Warning / Fix                             |
| [PLACE-8](/supplementary-tools/envgene-linter/docs/algorithms/place8.md)     | Connected or used ParameterSets, resource profiles or credentials are empty                                            | Information / Fix                         |
| [PLACE-9](/supplementary-tools/envgene-linter/docs/algorithms/place9.md)     | Used passport ambiguity, multiple passports per cluster role, and passport/companion placement                         | Warning / Fix                             |
| [PLACE-10](/supplementary-tools/envgene-linter/docs/algorithms/place10.md)   | Connected entities are outside their type's standard directory                                                         | Warning / Review                          |
| [PLACE-12](/supplementary-tools/envgene-linter/docs/algorithms/place12.md)   | Equal selected values across environments using one template identity, as candidates for template defaults             | Information / Fix                         |
| [PLACE-13](/supplementary-tools/envgene-linter/docs/algorithms/place13.md)   | A deploy parameter stays where every reached application accepts it                                                    | Warning / Review                          |
| [SEC-1](/supplementary-tools/envgene-linter/docs/algorithms/sec1.md)         | Literal values in secret-named parameters of connected ParameterSets and supported Cloud/Namespace objects             | Warning / Fix                             |
| [SEC-3](/supplementary-tools/envgene-linter/docs/algorithms/sec3.md)         | Credential references in runtime parameters and ParameterSets selected through technical bindings                      | Warning / Review                          |
| [SEC-4](/supplementary-tools/envgene-linter/docs/algorithms/sec4.md)         | Named user/password pairs reference different Credential IDs                                                           | Information / Fix                         |
| [SEC-5](/supplementary-tools/envgene-linter/docs/algorithms/sec5.md)         | Protection of connected secret candidates, supported references, and selected Credential sources                       | Warning or Information / Fix              |
| [INT-2](/supplementary-tools/envgene-linter/docs/algorithms/int2.md)         | Every supported connected reference resolves to an object in its applicable context                                    | Warning or Information / Fix              |
| [INT-3](/supplementary-tools/envgene-linter/docs/algorithms/int3.md)         | A used reference name is defined at multiple environment, cluster, or repository scopes                                | Warning / Fix                             |
| [INT-4](/supplementary-tools/envgene-linter/docs/algorithms/int4.md)         | No reference to a recognized authored entity was found in available local sources                                      | Information / Fix                         |
| [NAME-2](/supplementary-tools/envgene-linter/docs/algorithms/name2.md)       | A selected entity's filename stem differs from its `name` field                                                        | Warning or Information / Fix              |
| [NAME-8](/supplementary-tools/envgene-linter/docs/algorithms/name8.md)       | A used default Cloud Passport or its selected companion has a noncanonical filename                                    | Warning / Fix                             |
| [VAL-4](/supplementary-tools/envgene-linter/docs/algorithms/val4.md)         | Connected ParameterSet values contain JSON collections or YAML block collections encoded as strings                    | Warning / Review                          |
| [TPL-1](/supplementary-tools/envgene-linter/docs/algorithms/tpl1.md)         | Jinja in active YAML outside supported descriptor fields, or ambiguous template syntax                                 | Warning or Information / Review           |
| [TPL-4](/supplementary-tools/envgene-linter/docs/algorithms/tpl4.md)         | Potentially optional Jinja references without recognized presence protection                                           | Information / Fix                         |
| [TPL-6](/supplementary-tools/envgene-linter/docs/algorithms/tpl6.md)         | Prohibited Jinja statements and loop sources, with filters and raw blocks allowed                                      | Warning or Information / Fix              |
| [TPL-11](/supplementary-tools/envgene-linter/docs/algorithms/tpl11.md)       | A literal repeats a derived value, including a copied cluster endpoint or service address                              | Warning / Fix                             |

Four rules are implemented but disabled by default:
[PLACE-1](/supplementary-tools/envgene-linter/docs/algorithms/place1.md),
[NAME-1](/supplementary-tools/envgene-linter/docs/algorithms/name1.md),
[NAME-3](/supplementary-tools/envgene-linter/docs/algorithms/name3.md), and
[NAME-4](/supplementary-tools/envgene-linter/docs/algorithms/name4.md).
PLACE-1 remains in the package. Its build flag keeps that rule id out of the check and the reports.
Rule IDs refer to the [configuration standard](/docs/configuration-standard.md).
See the [coverage matrix](/supplementary-tools/envgene-linter/docs/rule-applicability-matrix.md) for the remaining standard rules.

### PLACE-12 template-default candidates

PLACE-12 reviews equal selected ParameterSet values in at least two environments within one repository.
The environments may belong to one cluster or several clusters and must supply distinct authored source entries.
Environments must use the same literal `envTemplate.name` and artifact name before the first `:` in
`envTemplate.artifact`. Artifact versions do not split groups.
At least `N - floor(N/4)` bound consumers in the target/category scope must share the value. The recommendation
names every other consumer and leaves its instance value in place. Two or three consumers must all agree.
Application scopes stay separate. Whole-file relocation still requires every participant to agree.
JSON writes `action` as `Fix` for PLACE-12.
A shared value still does not prove that moving it preserves template consumers.
Selected-input uncertainty blocks candidates.

One finding groups common values from the same selected ParameterSet sources and parameter scope.
Recommendations preserve actual values, YAML types, nested paths, and application scope in both modes.
Without `-t`, a portable recipe shows ParameterSet YAML, a name substitution slot, the logical Cloud or Namespace
association, and the category-specific reference item to append last. It does not invent destination paths or list indices.
Finding groups and contributing source positions stay the same.

To include local template definitions and a concrete descriptor attachment:

```bash
envgene-linter check -i /path/to/instance-repository -t /path/to/template-repository
```

The long options are `--instance-repo` and `--template-repo`. The existing positional form remains supported.
The template option also accepts the `templates/` directory. It does not render Jinja or verify artifact equivalence.
The report compares relevant source definitions and proposes one readable ParameterSet filename for the group.
Each recommendation identifies both absolute repository roots.
Source paths under `environments/` belong to the instance root. Paths under `templates/` belong to the template root.
Resolved recipes show `Create file:` with the absolute ParameterSet destination and complete YAML.
Partial recipes show `Edit file:` with the descriptor path, selected entry line and column, and exact YAML path.
Namespace indices in YAML paths are zero-based. Append the new reference last in the identified override list.
For an eligible complete ParameterSet, the report proposes its original name and preserves Environment Inventory bindings.
Existing ParameterSets with the common original name or proposed common name receive a merge recommendation.
Missing keys are added, equal values are reused, and conflicting values stay in instance with a Review note.
Value types and list order remain significant. JSON destinations receive JSON fragments.
Other matches use a separate shared ParameterSet and descriptor fragment, with the new reference appended last.
Existing references keep their position without duplicates.
Supported dynamic reference names resolve from each environment's selected Cloud Passport and known identity fields.
Resolved names require unique readable local targets. Unavailable values or unsupported expressions retain Review.
Jinja in other fields can retain a recipe when bounded analysis establishes that the reference list is unconditional.
Blocked recommendations identify the unresolved expression or control-flow location and explain that no move is proposed.
Merge that fragment into its selected entry, retaining other fields and references.
Unresolved or inherited context receives an explanation.
Without the option, choose an unused name for `<shared-paramset-name>` and retain the existing references and fields.
The report explains how to connect the ParameterSet without naming uninspected destination files.
Resolved and portable recipes name each instance file once and list the YAML paths to remove.
Exact positions stay in the finding locations. Files that share a path set
use one list, and a map is named once when every child is removed. Conflicting entries and entries with uncertain
cleanup remain in instance.
Whole-file deletion is proposed only for eligible complete relocation.
Template-only references can retain INT-2 Review because the shared reference resolver remains instance-only.
See the [PLACE-12 algorithm](/supplementary-tools/envgene-linter/docs/algorithms/place12.md).


### PLACE-10 directory mapping

PLACE-10 checks connected ParameterSets, Resource Profile Overrides, Shared Template Variables, shared credentials,
and Cloud Passports against their required directories. A legacy path can work in the generator and still produce
an advisory placement finding. Shared Template Variable location mismatches receive Warning / Review with supported
lookup guidance. Other types retain Warning / Fix. Check the supported lookup scope before moving a file.
See the [PLACE-10 algorithm](/supplementary-tools/envgene-linter/docs/algorithms/place10.md) for the directory mapping.

### SEC-1 detection limits

SEC-1 uses secret-name suffixes such as `password`, `token`, and `api_key` in connected parameter bags.
It skips empty values and unevaluated expressions. This heuristic does not identify every secret or inspect Credential
documents. See the [SEC-1 algorithm](/supplementary-tools/envgene-linter/docs/algorithms/sec1.md) for matching and source selection.

### SEC-3 runtime parameters

SEC-3 reports supported Credential references in runtime parameter bags and ParameterSets selected through technical
bindings. It checks references regardless of the parameter name. Literal secret detection belongs to SEC-1.
See the [SEC-3 algorithm](/supplementary-tools/envgene-linter/docs/algorithms/sec3.md) for supported reference forms.

### SEC-4 Credential pair references

SEC-4 reviews recognized sibling user/password parameters that reference different Credential IDs.
The split can be intentional. Review the consumer contract before replacing either reference.
Matching IDs do not establish that the Credential exists or has the required shape.
See the [SEC-4 algorithm](/supplementary-tools/envgene-linter/docs/algorithms/sec4.md) for recognized parameter pairs.

### SEC-5 secret-protection review

SEC-5 reviews protection of selected secret candidates and Credential sources. It recognizes supported SOPS structures,
external Credentials, and the automatic CI token fallback. Unknown protection remains Information / Review.
A literal `data.username` in a `type: usernamePassword` Credential produces Warning / Fix.
Other literal candidates retain Review. Exact `envgeneNullValue` data values are ignored.
The check does not decrypt values, access secret stores, or establish repository-wide protection.
See the [SEC-5 algorithm](/supplementary-tools/envgene-linter/docs/algorithms/sec5.md) for source selection and accepted formats.

### INT-2 reference resolution

INT-2 checks supported Credential, ParameterSet, Resource Profile, and explicit Cloud Passport references
in their selected context.
Definitely missing or ambiguous targets produce Warning / Fix. Dynamic references and unavailable template context
produce Information / Review. Credential checks establish object existence, not property or secret validity.
Rendered profile checks inspect `profile.name` only. `baseline` and `override_name` are ignored.
Explicit `envSpecificResourceProfiles` bindings remain checked.
An unresolved literal `inventory.cloudPassport` receives Fix only after a complete local lookup.
Incomplete lookup and several passport candidates in one directory receive Review.
An absent or empty passport reference does not require an automatically associated passport.
See the [INT-2 algorithm](/supplementary-tools/envgene-linter/docs/algorithms/int2.md) for source precedence and resolution limits.

### INT-4 candidates for review

INT-4 checks authored ParameterSets, Shared Template Variable files, Resource Profile Overrides, and individual
Credential entries. It reports candidates with no observed reference as Information / Review and explains uncertainty.
System consumers and local generated objects can establish references. External templates and rendered references
are not fully analyzed, so a finding does not prove that removal is safe. No automatic deletion is performed.
See the [INT-4 algorithm](/supplementary-tools/envgene-linter/docs/algorithms/int4.md) for coverage and exclusions.

### INT-3 definitions at multiple scopes

INT-3 reports used shared Credential file, Shared Template Variable, and Resource Profile Override names
defined at multiple scopes. It includes definitions hidden by a used reference's lookup.
Unreferenced names, repeated Credential IDs in differently named files, and duplicates confined to one scope are excluded.

Same-named ParameterSet fragments across scopes are allowed and produce no INT-3 finding.
Findings for the other types show participating paths and suggest distinct names or a definition at one scope.
INT-3 messages omit Credential IDs and document values.
See the [INT-3 algorithm](/supplementary-tools/envgene-linter/docs/algorithms/int3.md) for lookup boundaries and examples.

### NAME-8 default passport naming

NAME-8 checks selected passport and companion names only when the consuming cluster context contains one ordinary
YAML passport. Multiple passports suppress these naming findings. Repository-level and unselected passports contribute
to the count. Credential files, the exact `passport-infra` role, and other clusters' passports do not.

## What is checked

Checks target authored configuration. Generated instance objects, effective sets, and known pipeline
outputs are excluded. Generated Credential catalogs remain available as reference context.
See the [authored configuration scope](/supplementary-tools/envgene-linter/docs/algorithms/source-scope.md) for the exact paths and source-directory exceptions.

Except for INT-4, TPL-1, TPL-4, TPL-6, and TPL-11, checks apply only to entities with supported evidence of use:

- YAML and JSON ParameterSets referenced through local deploy, end-to-end, or technical bindings,
  including files in nested `parameters/` directories.
- Cloud Passports selected explicitly or by supported automatic lookup.
- Resource profiles, shared credentials and Shared Template Variables selected through supported bindings.
- Known fixed-path inventory-generation credentials and used passport credential companions, for the applicable rules.
- Artifact Definitions selected through supported artifact selectors.
- Security sources used by SEC-5 and applicable INT-2 references include selected passport and deployer
   companions, system integration, root Credentials, and active registry Credential references.

Except for INT-4, TPL-1, TPL-4, TPL-6, and TPL-11, unreferenced names do not produce findings.
TPL-1 independently checks YAML under `templates/`, `environments/`, and `configuration/`.
It ignores YAML comments and allows `.j2` files regardless of their directory, including under `environments/`.
Jinja in a `.yml` or `.yaml` file remains a finding.
It allows generator-rendered descriptor fields and marks ambiguous Helm or application placeholders for Review.
See [TPL-1](/supplementary-tools/envgene-linter/docs/algorithms/tpl1.md) for the field exceptions and file scope.
TPL-4 and TPL-6 inspect `.j2` files under `templates/` and generator-rendered descriptor fields without bindings.
TPL-4 reviews source protection without proving that an input is absent. TPL-6 does not impose a nesting limit.
TPL-6 compatibility checks also inspect potential legacy expressions in configuration YAML.
TPL-11 checks `templates/` and `configuration/` for a literal derived value.
When the repository has environments, the literal must equal a `current_env` value from those environments.
The match uses the value on any key. When the template folder matches an `envTemplate.artifact` name,
only those environments supply the compared values. A ParameterSet name, an Application Definition name,
a Resource Profile baseline, a Template Descriptor `parent`, and `deployPostfix` stay silent.
Inside `deployParameters`, a matching calculator macro is reported on any key.
A literal `CLOUD_API_PORT` in that block stays silent.
Pass `--template-repo` to read the template from another repository.
On an instance repository, TPL-11 checks ParameterSets named in `envSpecificParamsets`
without that option. The Cloud Passport stays a source of macro values and is not a finding target.
A copied cluster endpoint or service address is a finding there.
A whole ParameterSet value that equals this environment's name points at `{{ current_env.name }}`.
A `.yml` or `.yaml` ParameterSet must become `.yml.j2` or `.yaml.j2` before that Jinja macro can render.
A deploy value that contains a cluster or service macro value inside a longer string points at the
same value with that part replaced by the macro.
A copied cluster API port stays silent. TPL-11 does not suggest `${CLOUD_API_PORT}`.
The hint names the macro and the value it contains, for example
`Replace it with ${CLOUD_PUBLIC_HOST}, which contains **host**.`
A parameter set shared by clouds with different values for a macro keeps the concrete literal.
A ParameterSet shared by environments with different names keeps the concrete environment name.
Use `-i`, or run the command from the instance repository root.
A value that already reads the generation context stays silent.
Root GSF/CI `description_template*.yml` or `.yaml` files are excluded.
Unknown rendering contexts within the checked configuration receive Review rather than assumed compatibility.
See [Ansible compatibility](/supplementary-tools/envgene-linter/docs/algorithms/ansible-compatibility.md) for rendering contracts.
Discovery can still encounter unused files and emit skip notes.
INT-3 includes definitions hidden by a used reference's lookup, without adding them to other rules' inputs.
INT-4 catalogs recognized unconnected authored entities separately to review their references.
PLACE-9 also diagnoses an ambiguous **used passport lookup** even when it cannot choose one file.

Current limitations:

- Jinja is not rendered. Dynamic or unavailable external/template references are not inferred as connections.
- An incomplete ParameterSet directory scan or file/directory staging collision suppresses connected selection
  for affected environments. INT-2 reports Review because the staged inputs cannot be established.
  Reserved `from_template`, `from_origin_template`, and `from_peer_template` paths also require template context
  and make the affected reference uncertain.
- INT-2 reports definitely missing or ambiguous supported references; dynamic or unavailable template context receives Review. Other unresolved references do not gain a general missing-file check.
- Most content checks skip unreadable or unsupported documents. TPL-1 also scans malformed YAML as text. Applicable path or naming checks can still report on a selected file without parsing its contents.
- Outside template source checks, Application and Registry Definitions are not checked merely because their directories exist. SEC-5 and INT-2 follow only their established active legacy registry and selected artifact-registry consumers.
- The linter implements the rules listed above, not complete schema validation or a full EnvGene generation run.

See [Connected entities](docs/algorithms/connections.md) and [Effective Set](docs/algorithms/effective-set.md) for selection, precedence and merge details.

## Build-time rule switches

Edit `RULE_ENABLED` in
[`src/envgene_linter/rule_config.py`](src/envgene_linter/rule_config.py) before
building the package. Every implemented rule has its own Python boolean:

```python
"NAME-2": True,
```

`True` runs the rule; `False` skips its check function. The rules in the table
above are enabled in the current source. Change any flag and rebuild in GitHub
Actions to distribute your chosen configuration. This is a package setting, not a YAML file in the checked
repository. `-r` selects rules for one command, including a rule whose flag is off, and does not change these flags.
Use `True`/`False`, not quoted strings or numbers, and keep all rule entries. Invalid entries produce exit code 2.

All report formats omit rules that did not run. A rule disabled in the build is omitted unless `-r` names it.
Without `-r`, if every rule is disabled, repository analysis is skipped.
Console and HTML say `No rules enabled`, and JSON contains `[]`.

Regression tests explicitly enable rules to preserve coverage regardless of the
release configuration. Separate tests verify switches, validation and reports.
The build includes `rule_config.py` automatically. Previously installed wheels
retain their original settings until replaced by a rebuilt package. When
publishing another build on PyPI, use a new distribution version.

## Exit codes and CI

| Exit code | Meaning                                                                                                                                  |
| --------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `0`       | The command completed, including runs with Warning or Information findings                                                               |
| `2`       | Invalid CLI arguments or rule flags, neither `environments/` nor `templates/` when checks are enabled, or failure to write either report |

Skip notes do not by themselves change the exit code. Failure to update `.gitignore` is reported on stderr after both reports are written and does not make the command fail. Unexpected runtime failures are outside these handled cases.
Reports are written sequentially. If JSON writing fails, HTML may already have been updated. The command exits with code 2 and prints no success notices.

**A successful exit is not a “no findings” gate.** Strict mode is not implemented. Use the reports for review; do not rely on the current exit code to reject configurations with findings.

To capture findings and diagnostics separately:

```bash
envgene-linter check /path/to/instance-repository --console > lint-findings.txt 2> lint-diagnostics.txt
```

The text files are written in the shell's current directory. HTML and JSON reports are written in the checked repository.
The report paths and diagnostics go to `lint-diagnostics.txt`. Output files are overwritten on subsequent runs.

## Troubleshooting

| Symptom                                                               | What to check                                                                                                                                                  |
| --------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `envgene-linter: command not found`                                   | Check that your Python scripts directory is on `PATH`. If you used a virtual environment, activate it.                                                         |
| Installation rejects the Python version                               | Create the virtual environment using Python 3.12 or newer.                                                                                                     |
| `not an EnvGene repository: no environments/ or templates/ directory` | Pass the repository root containing one of these directories.                                                                                                  |
| A file produces no finding                                            | Check the rule's documented scope and stderr for skip notes. Most instance rules require evidence of use. TPL-1 scans its supported directories independently. |
| An environment is missing from results                                | Check for `<cluster>/<environment>/Inventory/env_definition.yml` and inspect parsing diagnostics.                                                              |
| An existing report did not change                                     | Check the printed absolute paths and stderr for errors. Each successful check overwrites both reports.                                                         |
| `cannot write HTML report` or `cannot write JSON report`              | Check write permissions for the checked repository and its existing report files. The command exits with code 2.                                               |
| `cannot update .gitignore`                                            | Both reports were written, but the ignore file could not be updated. Check permissions or encoding and add the report entries manually if appropriate.         |
| A directory named `ok` still reports findings                         | Bundled fixtures are specific to one rule. A check without `-r` runs every enabled rule.                                                                       |

## Development and further documentation

To install the current checkout or build and run a wheel without publishing it, follow
[Build and run locally](/supplementary-tools/envgene-linter/docs/local-build.md).
For PyPI publication, see [Releasing EnvGene Linter](/supplementary-tools/envgene-linter/docs/releasing.md).

For development, clone the EnvGene repository and activate a virtual environment.
From the EnvGene repository root, install the linter with test dependencies:

```bash
cd supplementary-tools/envgene-linter
python -m pip install -e '.[dev]'
python -m pytest -q
```

Editable installation makes changes under `src/` available without reinstalling. Test fixtures live in `testdata/`; unit and integration tests live in `tests/`.

Runnable synthetic examples for every implemented rule are available in
[testdata/rules](testdata/rules/), with an `ok` and `not-ok` repository
for each rule. The regular pytest suite verifies these examples, including in
GitHub Actions. Expectations apply to the named rule; other rules may also report
findings.

- [Connected entities and rule eligibility](docs/algorithms/connections.md)
- [Rule coverage and repository support](/supplementary-tools/envgene-linter/docs/rule-applicability-matrix.md)
- [Effective Set and parameter merging](docs/algorithms/effective-set.md)
- [Reports and incomplete checks](/supplementary-tools/envgene-linter/docs/algorithms/reports.md)
- [Source read and parser failures](/supplementary-tools/envgene-linter/docs/algorithms/input-errors.md)
- [Development specification index](docs/superpowers/specs/README.md) — includes reading order and historical supersession notes

The linked rule algorithms describe current behavior. Dated specifications preserve design decisions and identify later changes; older report counts or selection requirements should be read with their supersession notes.
