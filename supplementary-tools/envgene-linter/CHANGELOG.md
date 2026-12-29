# EnvGene Linter changelog

- [1.2.10](#1210)
- [1.2.9](#129)
- [1.2.8](#128)
- [1.2.7](#127)
- [1.2.6](#126)
- [1.2.5](#125)
- [1.2.4](#124)
- [1.2.3](#123)
- [1.2.2](#122)
- [1.2.1](#121)
- [1.2.0](#120)
- [1.1.0](#110)
- [1.0.1](#101)
- [1.0.0](#100)
- [0.0.9](#009)
- [0.0.8](#008)
- [0.0.7](#007)
- [0.0.6](#006)
- [0.0.5](#005)
- [0.0.4](#004)
- [0.0.3](#003)
- [0.0.2](#002)
- [0.0.1](#001)

## 1.2.10

- On an instance repository, TPL-11 checks ParameterSets named in
  `envSpecificParamsets`.
  The Cloud Passport stays a source of macro values and is not a finding target.
  Generated Tenant, Cloud, Namespace, and Application objects stay outside
  that instance check.
  ParameterSets named in `envSpecificE2EParamsets` and
  `envSpecificTechnicalParamsets` stay silent.
  A whole ParameterSet value that equals this environment's name points at
  `{{ current_env.name }}`. A `.yml` or `.yaml` file must become `.yml.j2` or
  `.yaml.j2` before that Jinja macro can render.
- On an instance repository, TPL-11 also points a copied cluster API host,
  private host, or protocol at `${CLOUD_API_HOST}`,
  `${CLOUD_PRIVATE_HOST}`, or `${CLOUD_PROTOCOL}`.
  The hint names the value that macro contains.
- TPL-11 does not suggest `${CLOUD_API_PORT}`.
  A copied cluster API port stays as written, because the same port is
  reused by other parameters.
- TPL-11 skips a `clusterUrl` whose port is not a number and continues
  with the rest of the repository.
- On an instance repository, TPL-11 also replaces a cluster or service
  macro value inside a longer deploy value with that macro.
  The hint shows the rewritten value. The longest matching value wins.
- On an instance repository, TPL-11 also points a copied DBaaS API or
  aggregator address at `${API_DBAAS_ADDRESS}` or
  `${DBAAS_AGGREGATOR_ADDRESS}` when the Cloud Passport has a `dbaas`
  section. The hint names the value that macro contains.
- On an instance repository, TPL-11 also points a copied MaaS, Vault, or
  Consul address at `${MAAS_INTERNAL_ADDRESS}`, `${MAAS_EXTERNAL_ROUTE}`,
  `${VAULT_ADDR}`, `${PUBLIC_VAULT_URL}`, `${CONSUL_URL}`, or
  `${CONSUL_PUBLIC_URL}` when that integration is enabled. The hint names
  the value that macro contains.
- TPL-1 allows Jinja in a `.j2` file, including a `.j2` file in an instance
  repository. A `.j2` ParameterSet, Cloud Passport, or named entity is not
  reported as an incomplete check. Jinja in a `.yml` or `.yaml` file remains a
  finding. The hint asks to rename that file to `.yml.j2` or `.yaml.j2`.
- The HTML report shows FILE, ISSUE, and FIX SUGGESTION as columns.
  The page uses the window width. On a narrow screen the same fields stack.
  The HTML report does not show ACTION.
  Each open rule card says whether changing those findings affects Effective Set generation.
  An open rule card also explains the rule in a few sentences, under the rule name.
  Below the heading, the page says that the report lists findings from a check of an
  EnvGene configuration repository and links to the EnvGene Configuration Standard.
- JSON writes `action` as `Review` for PLACE-6, PLACE-10, PLACE-13, SEC-3, VAL-4, and TPL-1.
  The same Review action applies to PLACE-11, INT-5, VAL-1, VAL-3, VAL-5, VAL-6, VAL-7, VAL-8,
  VAL-9, VAL-10, TPL-8, TPL-9, and TPL-16 when those rules later emit findings.
  Every other rule writes `Fix`.
  A skipped check and a rule that did not finish stay `Review`.
- On a template, TPL-11 compares a derived literal on any key under `templates/`
  and `configuration/`. The match uses the value, not the key name.
  When the template folder matches an `envTemplate.artifact` name, only those
  environments supply the compared values.
  A ParameterSet name, an Application Definition name, a Resource Profile
  baseline, a Template Descriptor `parent`, and `deployPostfix` stay silent.
  A Cloud template `name` and a Tenant template `name` are findings when they
  repeat the cloud name or the tenant name.
  A cluster host inside a longer template value is replaced in place.

## 1.2.9

- The TPL-11 public-host hint names the host `${CLOUD_PUBLIC_HOST}` contains
  for this cloud.
  A copied `deployParameters` literal uses
  `Replace it with ${CLOUD_PUBLIC_HOST}, which contains **host**.`
- TPL-11 reads parameter sets and Cloud Passport sections that exist before
  generation, not only `tenant.yml`, `cloud.yml`, and namespace files.
- TPL-11 leaves a public-host literal silent when one parameter set or Cloud
  Passport is read by clouds whose `${CLOUD_PUBLIC_HOST}` values differ.
- Discovery skips a Cloud Passport path that resolves outside the repository
  or into `.git`. An internal alias stays indexed.
- A `.gitignore` that is not valid UTF-8 stays unchanged. The check still
  writes both reports, prints `cannot update .gitignore`, and exits 0.

## 1.2.8

- Run the TPL-11 instance macros without a template repository.
  Pass `-i`, or run the command from the instance repository root.
  The checks still report a repeated environment name and a `deployParameters`
  copy of the cluster public host.
  The public-host hint is `${CLOUD_PUBLIC_HOST}`.
  Pass `-t` when the template is a separate repository.
- PLACE-13 review suggestions say whether a change waits for approval
  or only records a fact.
  The HTML card shows that as a chip, an action, and an outcome.
  The issue text is unchanged.
- PLACE-12 keeps its recipe.
  The HTML report adds the same chip and outcome around that recipe.
  JSON keeps the recipe text.
- No configuration migration is required. The command does not modify configuration files.

## 1.2.7

- Report a downloaded Helm chart that is missing `values.schema.json` as one Review.
  The card names each application version and the services without a schema.
  It does not list the parameters.
  The files on the card are the solution descriptors that name those applications.
  One application version stays one sentence, including when several environments deploy it.
  The suggestion asks to add `values.schema.json` for that application's Helm chart, one line per application version.
- In an instance object the Effective Set reads, point a repeated environment name at the
  parameter that already holds it.
  The hint is `${environmentName}`, `${ENVIRONMENT_NAME}`, or `${DEPLOYMENT_ENV}`, in that order.
  The maps are `deployParameters`, `e2eParameters`, `technicalConfigurationParameters`, and
  `globalE2EParameters.environmentParameters`.
  `inventory.environmentName` is not a calculator parameter, so a single copy stays silent.
- In `deployParameters` on an instance object the Effective Set reads, point a literal cluster
  public host at `${CLOUD_PUBLIC_HOST}`.
  One copy is enough. `publicUrl` is the source and stays silent.
  The key `CLOUD_PUBLIC_HOST` stays silent, because that entry replaces the macro.
- No configuration migration is required. The command does not modify configuration files.

## 1.2.6

- Leave an application out of parameter comparison when its Helm chart did not load.
  A download failure stays one Review.
  A chart that was downloaded but could not be read is also one Review.
  The card names the application version, the error, and the solution descriptors.
  Only `env-specific-param.yml` is still compared, including its cloud parameters.
  The Review names that exception.
  Other parameter files are not compared when that application has no Helm chart.
- No configuration migration is required. The command does not modify configuration files.

## 1.2.5

- Accept a parent parameter that sets a value on a direct Helm dependency.
  The catalog reads that dependency's `values.schema.json` from the parent `Chart.yaml`.
  It prefixes those keys with the dependency name, or with its alias when the dependency has one.
- Report deployment artifacts that could not be downloaded as one Review.
  The card names each application version and the solution descriptors that name it.
  Parameters for those applications are not compared with a Helm schema.
- Group parameters in one file that no application accepts into one Review.
  Group parameters in one file that reach an application absent from the catalog into one Review.
  A file with one such parameter keeps a Review for that parameter.
  The grouped card lists the parameter names and does not repeat their values.
- No configuration migration is required. The command does not modify configuration files.

## 1.2.4

- Skip Deployment Descriptor entries whose `image_type` is `image` when building the Helm parameter catalog.
  Those entries are container images and have no `values.schema.json`.
  A missing schema on a Helm service is still unresolved.
- Report parameters blocked by a missing `values.schema.json` as one Review.
  The card names each application, the services without a schema, and the parameters that reach it.
  It does not repeat each parameter value.
- No configuration migration is required. The command does not modify configuration files.

## 1.2.3

- Save the Helm parameter catalog YAML next to the HTML and JSON reports.
  The directory is `envgene-linter-helm-parameter-catalog`. It holds `index.yaml` and one file per application version.
  A later check with no catalog removes that directory. Its name is added to `.gitignore`.
- No configuration migration is required. The command does not modify configuration files.

## 1.2.2

- Keep checking the other application versions when one artifact cannot be loaded.
  A missing chart does not stop the catalogs that were built.
- TPL-11 also compares tenant, CMDB name and URL, description, owners, template name, protocol,
  and additional template variables.
- Inside `deployParameters`, a literal on a calculator macro's own key is reported as that macro.
  Pipeline and runtime parameters keep the Jinja expression.
- No configuration migration is required. The command does not modify configuration files.

## 1.2.1

- Read `applications[].version` and `deployPostfix` from a solution descriptor and a delta solution descriptor.
  The files are `.yaml` and `.yml`. The schema version is not used.
- Keep the application version named in each environment.
  Different versions of one application are separate Helm catalogs.
- TPL-11 reads `current_env` from each environment and reports a template literal that repeats one of those values.
  Generation in `env_config.yml.j2` decides the value.
  When the instance and the template are separate repositories, pass both paths:
  `envgene-linter check -i /path/to/instance-repository -t /path/to/template-repository -r TPL-11`
  Calculator macros stay out of this check.
- No configuration migration is required. The command does not modify configuration files.

## 1.2.0

- Add TPL-11, enabled by default. A literal stays out of a template parameter EnvGene already derives:
  the environment, cloud, and cluster names, and a cluster host or port.
  Read that value from the generation context instead.
- TPL-11 runs on a template repository, including one that has no `environments/` directory.
- No configuration migration is required. The command does not modify configuration files.

## 1.1.0

- Add PLACE-13, enabled by default. A deploy parameter stays where every reached application accepts it.
  The check reads solution descriptors and a Helm parameter catalog.
- When a solution descriptor is present and `--helm-parameter-catalog` is omitted, the linter downloads the named Helm charts and builds the catalog for that run.
  GitHub Packages uses `GITHUB_TOKEN` or `GH_TOKEN` with `read:packages`. The token is not written into the report.
  Pass `--helm-parameter-catalog` to use catalogs you already have.
- An instance with no solution descriptor marks PLACE-13 not applicable. An environment without a descriptor is left out, and the other environments are still checked.
- If PLACE-13 cannot finish, the report starts with that error and the other rules still run.
- Run checks and list reports in this order: PLACE-4, PLACE-13, PLACE-12, PLACE-6, PLACE-8, PLACE-10,
  then the remaining rules in their previous order.
- No configuration migration is required. The command does not modify configuration files.

## 1.0.1

- Turn PLACE-1 off by default. The rule stays in the package.
  A check without `-r` omits its findings and its report section.
  `envgene-linter check -r PLACE-1` still runs it for that command.
- Show Fix and Review counts on each collapsed HTML rule heading.
  Finding cards stay inside the section.
- Run checks and list reports in this order: PLACE-4, PLACE-12, PLACE-6, PLACE-8, PLACE-10,
  then the remaining rules in their previous order.
- No configuration migration is required. The command does not modify configuration files.

## 1.0.0

- Add `-r` / `--rule` to run one or more rules. Repeat the option or separate IDs with commas.
  A named rule runs even when its build flag is off. Without `-r`, every enabled rule still runs.
  The report lists only the rules from that command.
- Group findings that share the same files, scope, and action. The finding names every parameter,
  and each file appears once. A PLACE-2 finding still treats each named key as its own removal.
- Keep a PLACE-1 move to a repository ParameterSet as Review while PLACE-12 also names that key.
  Decide whether the value belongs in the template before the repository move.
- Read PLACE-4 contract keys from the Cloud Passport schema shipped with the package.
- No configuration migration is required. The command does not modify configuration files.

## 0.0.9

- Add PLACE-12, enabled by default, to review repeated ParameterSet values in environments using the same
  literal template name and artifact name before the first colon, within one cluster or across clusters.
  Compare different versions of one artifact together and retain complete references in source evidence.
  Require distinct authored source entries. A value is shared when at least `N - floor(N/4)` participants
  agree. Name the other environments and leave their instance values in place. Two or three environments
  still require full agreement.
  Keep candidates as Review, exclude uncertain or unsuitable values, and show contributing source locations.
  Group compatible values into one YAML recommendation per selected ParameterSet source combination and scope.
  Show the environment count in findings without the cluster count.
  Add `--template-repo` and `-t` for local source comparisons, readable proposed filenames, and scoped
  descriptor attachments. Add `-i` / `--instance-repo` for an explicit checked instance path.
  Retain positional commands and reject simultaneous positional and explicit instance paths.
  Identify both repository roots in PLACE-12 recommendations when local template context is supplied.
  Explain the target descriptor entry, ParameterSet list, and append order in both reports.
  Show absolute template files to create or edit, descriptor entry positions, and exact YAML paths for changes.
  Keep anchored or inherited descriptor entries as Review when their local edit position cannot be established.
  Propose complete ParameterSet relocation with its original name and existing bindings only when every
  participant agrees and the entire file is eligible.
  Preserve actual values, YAML types, indentation, and every source position in HTML and JSON reports.
  Show portable recipes without `-t`, including actual ParameterSet YAML, logical attachment targets,
  and append-only reference instructions without guessed destination paths.
  Merge into uniquely named existing template ParameterSets, reuse equal values, and retain conflicts in instance.
  Preserve reference order without duplicates and omit the generic recommendation footer.
  Name each instance file once and list the YAML paths to remove. Files that share a path set use one list.
  Resolve supported ParameterSet reference expressions from each environment's local data.
  Continue recipes for unconditional lists followed by unrelated Jinja, and explain blocked proposals with
  source locations.
  Keep PLACE-12 comparisons for environments whose inputs were read when another selected file or environment
  definition cannot be parsed. A comparable group stays silent when one of its own environments has an
  unavailable input. PLACE-1 promotion remains withheld for incomplete merge inputs.
  No configuration migration is required. PLACE-12 does not modify files.

## 0.0.8

- Exclude generated instance objects and pipeline outputs from configuration findings and incomplete-check entries.
   Retain generated Credential catalogs and Cloud Credential references as context for authored inputs.

## 0.0.7

- Check explicit `inventory.cloudPassport` references in INT-2. Report definitely missing local targets as Fix
  and dynamic, unreadable, unsafe, or uncertain lookups as Review. Allow optional passport absence.
- Check only selected Cloud Passport paths in PLACE-3. Ignore unused aliases while retaining findings for
  selected misplaced paths that share a physical file.
- Continue independent checks after recoverable YAML, JSON, and Jinja read or parser failures and write fresh reports.
  Export affected checks as located Review entries in JSON. Keep incomplete merge inputs from confirming
  PLACE-1 promotion or PLACE-2 removal.
- Check connected nested YAML and JSON ParameterSets consistently across reference resolution, content rules,
  and Effective Set merging. Preserve relative-path replacement and generator application order.
  Keep unavailable replacements and incomplete scans from restoring shadowed inputs.
- Include nested YAML and JSON ParameterSets in INT-4's authored candidate and reference analysis.
- Preserve YAML value types in PLACE-1 and PLACE-2 comparisons, including nested collections.
  Treat booleans, integers, floating-point numbers, and numeric strings as distinct values.
- Confirm PLACE-2 removals against every known local selected consumer before reporting Fix.
  Keep necessary overrides silent and report incomplete or unsupported merge contexts as Review.
  Distinguish global, application, nested, and literal dotted source entries.
- Stop reporting `.j2` files based on their directory in TPL-1. Ignore YAML comments while retaining checks
  for Jinja in active values, including quoted strings and block scalars.
- Report literal `data.username` values in `usernamePassword` Credentials as Warning / Fix in SEC-5.
  Ignore exact `envgeneNullValue` placeholders. Unknown expressions and Fernet values remain Review.
- Limit rendered profile reference checks in INT-2 to `profile.name`. Ignore `baseline` and `override_name`.
- Allow same-named ParameterSet fragments across scopes without INT-3 findings.
- Report Shared Template Variable location mismatches as Review in PLACE-10, with generator lookup guidance.
- Suppress NAME-8 passport and companion naming findings when a cluster context contains multiple ordinary passports.
- Clarify SEC-4 Review guidance for intentionally separate user/password Credential IDs.
- Recognize protected EnvGene environment lookups in TPL-4 for YAML templates and guaranteed context fields
  in ordinary environment template descriptor scalars.
- Resolve selected Artifact Definition registry Credentials against the root catalog, including active V2
  authentication configurations. Keep anonymous and inactive configurations out of reference evidence.
- Show skipped checks in HTML and export skipped Jinja checks as located Review entries in JSON,
  so incomplete template checks cannot appear as clean reports.
- Allow all syntactically valid `raw` blocks in TPL-6, regardless of whether they contain Helm syntax.
- Allow all built-in and custom filters in TPL-6, including filter chains and filter blocks.
- Review unsupported or unconfirmed Ansible compatibility after modeling the applicable EnvGene renderer.
  Check legacy lookup forms, filter availability and arguments, and changes to literal raw or string content.
  Include potential legacy expressions in configuration YAML. Exclude root GSF/CI description templates.

## 0.0.6

- Add TPL-4, enabled by default, to review potentially optional Jinja references without recognized presence protection,
  such as `default` or an appropriate `is defined` check. Report candidates as Review without claiming that rendering fails.
- Add TPL-6, enabled by default, to report prohibited Jinja constructs as Fix and uncertain template logic as Review.
  Allow recognizable Helm passthrough in `raw` blocks and review other raw blocks.
  Both new rules check `.j2` files under `templates/` and supported descriptor fields in instance and template repositories.
- Generate `envgene-linter-report.json` alongside HTML on every check, with one object per finding and all related file locations.
  Include `rule_id`, `rule_title`, `files`, `issue`, `action`, and `fix_suggestion`. Write `[]` when there are no findings.
  Add the JSON report filename to `.gitignore` automatically.
- Print separate `HTML report saved here:` and `JSON report saved here:` messages with absolute report paths.

## 0.0.5

- Hide disabled rules in HTML and console reports. If every rule is disabled, show `No rules enabled`.
- Support template repositories containing `templates/` without requiring `environments/`.
  TPL-1 runs on these repositories. Other checks are not yet supported for template-only repositories.
- Add TPL-1, enabled by default, to check YAML and `.j2` placement under `templates/`, `environments/`, and `configuration/`.
  Allow generator-rendered descriptor fields and EnvGene macros. Report misplaced templates and EnvGene Jinja as Fix,
  and ambiguous Helm or application placeholders as Review. No automatic conversion or renaming is performed.
- Add VAL-4, enabled by default, to review JSON collections and YAML block collections encoded as strings
  in connected ParameterSets, including application parameters and nested values.
  Findings recommend native YAML after checking the consumer contract. No automatic conversion is performed.

## 0.0.4

- Add INT-3 to report used reference names defined at multiple environment, cluster, or repository scopes.
  Checks cover ParameterSets, shared Credential files, Resource Profile Overrides, and Shared Template Variables.
- Add INT-4 to flag authored entities for which no references were found in available local sources.
  Findings recommend Review and explain uncertainty, including external templates and rendered references.
  The rule does not establish that removal is safe or delete entities automatically.
- Add NAME-8 to check that selected default Cloud Passports use the filename stem `passport`
  and their selected companion Credential files use `passport-creds`.
  The `passport-infra` file and its companion are excluded.
- Enable INT-3, INT-4, and NAME-8 by default.
- Remove the Type row and its colored chips from HTML findings.
  Cards retain File, Issue, Action, and Fix suggestion. Console severity remains unchanged.
- Show the repository's root folder name below the HTML report heading and in the browser tab title.
  Escape special characters and show the name even when there are no findings.

## 0.0.3

No functional changes from `0.0.2`.

## 0.0.2

- Allow `envgene-linter check` without a repository argument to check the current directory.
  Explicit repository paths remain supported.
- Create or update `envgene-linter-report.html` by default and print its absolute path.
- Add `--console` to also print findings in the terminal. Errors and parsing diagnostics remain visible by default.
- Remove `--html`. HTML reports are generated automatically, including when `--console` is used.

To migrate from `0.0.1`, remove `--html` from existing commands.
Add `--console` to commands that need findings on stdout, including shell redirection and CI log collection.
Each successful check now writes the report and adds it to the checked repository's `.gitignore` if needed.
The report location must be writable. Findings still return exit code `0`, and operational errors return `2`.

## 0.0.1

- Initial PyPI release of `qubership-envgene-linter`.
- Check local instance repositories for placement, naming, secret handling, and reference integrity.
- Print findings in the terminal, with optional HTML output through `--html`.
- Support rule switches configured when the package is built.
