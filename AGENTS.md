# AI Agent Rules for qubership-envgene Repository

Component ID: envgene

This document contains guidelines and rules for AI coding assistants working with this repository.
Claude Code reads it through `.claude/CLAUDE.md`, which imports this file.

## Skills and agents installation

The skills and the agents of this repository are source under `.apm/skills/` and `.apm/agents/`. The
`apm.yml` at the repository root makes this repository an APM package, so another repository can install
them as a dependency instead of copying them.

The harness folders are generated and are not committed. Install once after a fresh clone, and again
after a change to `apm.yml`:

```bash
pip install apm-cli
apm install --target claude,cursor,opencode,agent-skills
```

The command deploys the skills to `.claude/skills/`, `.agents/skills/`, `.opencode/skills/` and the Cursor
rules, and the agents to `.claude/agents/`, `.cursor/agents/` and `.opencode/agents/`. Paths like `.claude/skills/writing-style/` in this document
mean those deployed copies. `.apm/skills/writing-style/` is the same file in the source tree.

Sixteen skills carry the `envgene-` prefix. They are the component flow of EnvGene, the overrides of the
flow slots, and the skills the flow calls: the three BDD skills are among them, because the flow writes,
implements and reviews the BDD scenarios of every change. The BDD skills are named by their role:
`envgene-bdd-scenarios` composes the scenarios, `envgene-bdd-implementation` implements them in the
harness, `envgene-bdd-review` reviews them. The other six are the generic authoring and review crafts,
and they keep their unsuffixed names on purpose: they are reusable in any component and are not slots of
this one.

## Repository overview

EnvGene is a Git-native tool that generates and versions cloud environment configurations from Jinja2 templates. It bridges a **Template Repository** (Jinja templates) and an **Instance Repository** (per-environment generated YAML + credentials) to produce an **Effective Set** consumed by ArgoCD/deployers.

### Module Map

The Instance pipeline has two jobs (`docs/envgene-pipelines.md`). `env-prepare` runs every step of EnvGene as one consolidated job (`scripts/pipeline/orchestrator.py::dispatch`), not as separate per-job Docker images/scripts. `sync` runs in the deployer image, only for a `GITLAB_DEPLOY` deploy, and applies the Effective Set that `env-prepare` produced. `dispatch()` runs `run_single_env_pipeline()` for one `ENV_NAMES` value, or fans out to parallel child processes via `multi_env_runner.fan_out()` when `ENV_NAMES` lists multiple environments. Most job logic lives under `scripts/`.

| Directory | Purpose |
| ----------- | --------- |
| `scripts/` | The steps of the `env-prepare` job: `pipeline/` (orchestrator + params), `build_env/`, `cloud_passport/`, `creds_rotation/`, `effective_set/`, `bg_manage/`, `inventory/`, `sd/`, `build_template/`, `utils/`, `tests/`, `git_commit/` (`git_commit.py`); also `report.py` |
| `modules/envgene-*/` | The `envgene` package, split into distributions — see [Python module layout](#python-module-layout) |
| `modules/dpg/` | `deploy-plan-generator` pip package, package `dpg`, console script `dpg` — computes the deployment plan; used by `scripts/deployment_plan/` and `scripts/bg_manage/`; `src`-layout |
| `modules/sbom_generator/` | `sbom_generator` pip package — generates the application SBOMs from the DD and the application chart; used by `scripts/effective_set/` |
| `modules/external-cred-provision/` | `external-cred-provision` pip package — provisions external credentials into secret stores; `src`-layout, console script `external-cred-provision` |
| `supplementary-tools/envgene-linter/` | `qubership-envgene-linter` package, kept apart from the pipeline modules |
| `build_effective_set_generator/` | Java/Maven multi-module project (Quarkus CLI) — the Effective Set generator engine, invoked from `scripts/effective_set/` via `scripts/utils/run_effective_set_cli.sh` |
| `build_envgene/` | Docker image build context (`build_envgene/build/Dockerfile`) — no longer holds Python scripts, see `scripts/` above |
| `schemas/` | JSON schemas for all EnvGene objects (validated at runtime) |
| `docs/` | Comprehensive documentation — start with `docs/envgene-objects.md` and `docs/envgene-configs.md` |

### Python module layout

The `envgene` package is split into distributions under `modules/`, one per set of external dependencies:

| Distribution | Import packages | Holds |
| --- | --- | --- |
| `envgene-common` | `envgene.common`, `envgene.core.enums`, `envgene.core.paths`, `envgene.core.constants`, `envgene.files`, `envgene.plugins` | logging, environment variables, errors, paths, file operations; no external dependencies |
| `envgene-git` | `envgene.git` | local Git repository operations |
| `envgene-api` | `envgene.http`, `envgene.gitlab` | HTTP and GitLab API clients |
| `envgene-yaml` | `envgene.yaml` | YAML reading and writing, JSON schema validation, EnvGene config |
| `envgene-models` | `envgene.core.models` | pydantic models of EnvGene objects |
| `envgene-crypto` | `envgene.crypto` | credential file encryption (SOPS, Fernet), cred store, crypto CLI |
| `envgene-creds` | `envgene.creds` | credential macros and external credentials |
| `envgene-instance` | `envgene.instance` | environments of the Instance repository, SD, deploy plan, deployer |

`envgene` and `envgene.core` are namespace packages (PEP 420): their directories have no `__init__.py`. Every other
package directory has an `__init__.py` with a docstring only. Import layers are checked by `lint-imports` with the
root `.importlinter`. Code imports from `envgene.*` by the full module name.

All local distributions are installed with one `pip install` command, because the internal dependencies
(`envgene-common`) have no version and must resolve to the local directories, not to a package index. Editable
installs use `--config-settings editable_mode=compat`, so the namespace package resolves across distributions.

`modules/envgene-instance` (`envgene.instance`) holds the instance-repository objects and the Maven artifact
resolution: `artifact_resolver.py`, `registry_auth.py` and `registry_models.py` resolve and download artifacts
through `qubership-pipelines-common-library`.

Every directory under `modules/` is an ordinary pip package (`pyproject.toml` + `[build-system]`), installed editable
in dev/CI and plain in the Docker image. Only `modules/external-cred-provision` is published
(`.github/workflows/external-cred-provision-pypi-publish.yaml`). For the others the `[project] version` is a
formality setuptools requires, not a tracked release version. `scripts/` is not a package: it is resolved through
`PYTHONPATH` (see `scripts/AGENTS.md`).

### Core Concepts

- **Template Repository** → Jinja2 templates for Tenant/Cloud/Namespace/Application objects, ParameterSets, ResourceProfiles, Registry/Application Definitions.
- **Instance Repository** → `environments/<cluster>/<env>/` tree: `Inventory/env_definition.yml`, `Namespaces/`, `Credentials/credentials.yml`, `Inventory/solution-descriptor/sd.yaml`.
- **Effective Set** → `effective-set/{topology,pipeline,deployment,runtime,cleanup}/` — final YAML for deployers.
- **Solution Descriptor (SD)** - list of `application:version` + `deployPostfix` entries driving ES generation. Merge modes: `basic-merge`, `basic-exclusion-merge`, `replace`.

### Instance pipeline CI precedence

Instance pipeline CI behavior is defined by the current GitLab delivery template. The public GitHub
instance workflow may lag behind and is not the source of truth for runtime scheduling rules. If a GitHub
workflow condition and the GitLab template condition differ, follow the GitLab template and record the
divergence. `sync_scheduled()` follows the GitLab `sync` rule, not the GitHub workflow rule. See
[ADR-0014](/docs/adr/0014-prefer-gitlab-instance-pipeline-conditions-over-github.md).

### Key Environment Variables (runtime)

- `CI_PROJECT_DIR` — root of the instance repository
- `FULL_ENV_NAME` — `<cluster>/<env-name>`; `CLUSTER_NAME` and `ENVIRONMENT_NAME` are its split parts
- `ENVGENE_AGE_PRIVATE_KEY` / `PUBLIC_AGE_KEYS` — SOPS/AGE keys
- `SD_DATA` / `SD_VERSION` / `SD_REPO_MERGE_MODE` — Solution Descriptor inputs
- `EFFECTIVE_SET_CONFIG` — JSON config for the ES generator
- `ENV_NAMES` — multi-value `<cluster>/<env>` list for batch operations
- `ENVGENE_LOG_LEVEL` — logging verbosity

### Credentials

All credential files (matching `*credentials*.yml`, `*creds*.yml` in `Credentials/` or `configuration/`) are encrypted at rest. SOPS is the only encryption backend (`crypt_backend: SOPS` in `configuration/config.yml`). Fernet is used only to decrypt cloud discovery creds with the discovery project's `SECRET_KEY`. The `type` field is never encrypted.

### Glossary and module context

When a word has several meanings, check its senses in the glossary: @docs/glossary.md

Each module keeps its own `AGENTS.md` with the rules for that module. It loads when you work in the module: `scripts/`,
`scripts/creds_rotation/`, `modules/envgene-common/`, `modules/envgene-git/`, `modules/envgene-yaml/`,
`modules/envgene-api/`, `schemas/`, `build_envgene/`, `build_effective_set_generator/`.

## Architecture: boundaries and invariants

What EnvGene exchanges with the systems around it, and the rules a change never breaks on its own. Every agent reads
this section before code. The contracts between EnvGene's own modules live in the `AGENTS.md` of each module. A
change that moves a boundary or an invariant updates this section in the same change and names the ADR that decided
it; without that ADR the move is a review finding, not a design choice.

### External boundaries

| Neighbour | EnvGene takes | EnvGene gives | What EnvGene guarantees | Source |
| --- | --- | --- | --- | --- |
| Caller of the Instance pipeline (a parent orchestrator, a person) | pipeline parameters: `PIPELINE_TYPE`, `OPERATION_TYPE`, `APPLICATION_VERSIONS`, `SD_*`, `BG_STATE`, `CRED_ROTATION_PAYLOAD`, `ENV_NAMES` and the rest | job status, the `EnvPrepareReport` artifact | parameters as documented; the report valid against `schemas/env-prepare-report.schema.json` | `docs/instance-pipeline-parameters.md`, `docs/envgene-pipelines.md` |
| Instance repository | the environment inventory, credentials, Cloud Passport, deploy plan, SD | the built environment instance, the Effective Set (No-CMDB v1; topology and pipeline contexts in No-CMDB v2), a commit only when a step changed something | every object it reads is validated by its schema; credential files stay encrypted at rest | `docs/envgene-objects.md`, `docs/envgene-configs.md`, `docs/envgene-pipelines.md` |
| Template repository, through the Environment Template artifact | the template, resolved by its Artifact Definition | - | the template version comes from `env_definition.yml`; `ENV_TEMPLATE_VERSION` updates it | `docs/features/artifact-resolution.md`, `docs/envgene-objects.md` |
| Artifact registries: Nexus, Artifactory, AWS, GCP (Azure planned) | DD, application chart, SD, template, through Registry and Application Definitions v1 and v2 | - | the first repository that returns the DD wins, and resolution fails when none does; coordinates per `artifact_coordinate_source`, the same on the deploy side | `docs/features/artifact-resolution.md`, `docs/features/app-reg-defs.md`, ADR-0001, ADR-0012 |
| Cloud Passport Discovery (discovery repository pipeline) | the Cloud Passport and its credentials, from the downstream pipeline's artifacts | a triggered discovery pipeline (`GET_PASSPORT: true`) | discovery credentials are Fernet-decrypted with the discovery project's key; the passport is merged into the Cloud object | `docs/features/cloud-passport-processing.md`, `docs/discovery-pipeline-parameters.md` |
| External credential stores: Vault, GCP, AWS | - | credentials created or verified by `external-cred-provision` from the external credentials context of the Effective Set | the store type comes from the VALS reference; `--dry-run` writes nothing | `docs/features/external-creds.md`, `docs/features/external-creds-provisioning-cli.md` |
| Deploy target (DCL) repository, through `argocd-dpg` | `DCL_*` parameters, from the Cloud Passport `devops:` section | the deployment, runtime and cleanup contexts of the Effective Set, Argo CD AppSet and App CRs, `ARGO_DPG_CONTEXT.env` | `ARGO_DPG_CONTEXT.env` is encrypted with the AGE public key; those contexts are not committed to the Instance repository | `docs/technical-design/instance-pipeline/flow.md` (1.17, 1.18), `docs/e2e-parameters.md`, `docs/how-to/how-to-configure-dcl-parameters-in-envgene.md` |
| Deployer, `sync` job (No-CMDB v2) | - | the Effective Set of `env-prepare` | runs only for a `GITLAB_DEPLOY` deploy, never for `CLEAN` | `docs/envgene-pipelines.md` |
| Deployment tooling reading the Effective Set (No-CMDB v1) | - | `effective-set/{topology,pipeline,deployment,runtime,cleanup}/` with `mapping.yaml`, versions 1.0 and 2.0 | the layout of a version as documented | `docs/features/calculator-cli.md`, `schemas/effectiveset*.schema.json` |
| CMDB (CMDB architecture) | - | an import of the environment, `cmdb_import`, an extension point outside core EnvGene | runs only with `CMDB_IMPORT: true` and never in `GITLAB_DEPLOY` | `docs/envgene-pipelines.md`, `docs/deployment-architecture.md` |
| Credential rotation orchestrator | `CRED_ROTATION_PAYLOAD` | the rotated credential values in the Instance repository | only existing Namespace and Application credentials, one environment, SOPS, local Instance repositories; EnvGene does not start Effective Set generation or passport rediscovery after it | `docs/features/cred-rotation.md` |
| Metrics Collector Service | `METRICS_COLLECTOR_TRACE_ID`, `METRICS_COLLECTOR_PARENT_ID` | CloudEvents to `POST /api/v1/activity` when `DOBP_METRICS_COLLECTOR_URL` is set | one `start` and one `stop` per run, one trace ID | `docs/features/metrics-collector-events.md` |
| Certificate sources | `SSL_CERTIFICATES_BUNDLE`, `/ca_bundle`, `configuration/certs/` | - | installed into the trust store before the other steps | `docs/features/system-certificate.md` |

### Invariants

A diff that breaks one of these is a **critical** finding in review, whatever the specs say. The fix is an ADR and a
change of this list, not an exception in the code.

- **I-1 Effective Set layout.** The paths, file names and keys of an existing Effective Set version do not change. A
  different output is a new version, selected through `EFFECTIVE_SET_CONFIG`.
- **I-2 Schema first.** Every object EnvGene reads from a repository is validated by its schema in `schemas/`. A new
  object or key lands with its schema change in the same change. A key removed, renamed or made required is marked
  **BREAKING** in `proposal.md`.
- **I-3 No silent break.** A documented pipeline parameter, repository variable, end-to-end parameter, CLI argument or
  environment variable keeps its name, default and meaning, unless `proposal.md` marks the change **BREAKING**.
- **I-4 All three architectures.** A change to what EnvGene delivers or where works for CMDB, No-CMDB v1 and
  No-CMDB v2, or `proposal.md` names the architectures it is limited to.
- **I-5 Credentials.** SOPS is the only encryption backend of credential files, the `type` field is never encrypted,
  what leaves for the deploy job is encrypted with the AGE public key, and no credential value reaches a log, a
  report, a test fixture or the Effective Set outside its credential files.
- **I-6 Optional integrations do not stop the run.** When Metrics Collector Service is unset, unavailable or rejects
  an event, the run logs it and goes on, without a retry. When no certificate source holds a certificate, the run
  goes on.

## Change flow

### Entry rule

No code change without an open OpenSpec change. The behaviour of EnvGene is specified in
`openspec/changes/<id>/` while a change is open, and in `openspec/specs/` once it is archived. A pull
request that changes behaviour names the change folder it implements, and its code starts only after
that change passed the propose and design gates.

The stage order and its gates are defined in the `envgene-orchestration` skill. Two rules apply to every agent:

- Implement does not start without the propose and design gate rows in `ledger.md` (a skip row closes the design
  stage too: `design: skipped, no contract change` or `design: skipped, harness mode`).
- The component design (`openspec/changes/<id>/component-design.md`) is the one design artifact the component writes. An upstream `design.md` is read-only input. The component design defines every contract ID it lists, and the plan covers each of them.

## Changing agent instructions

Before you change a skill, an agent or an `AGENTS.md`, load the `agent-instruction-authoring` skill. A changed rule is
then reviewed by a fresh agent that does not know why it changed. In the change flow the `instructions` axis of
`envgene-review` does it. Outside the flow, dispatch one agent with that axis of
`.claude/skills/envgene-review/references/axes.md` and the diff. A fix of spelling, wrapping or a path needs no review.

A change to a skill that has cases in `devtools/skill-evals/cases/`, or to the Performance rule (cases of
`envgene-verification`), also runs them: `python devtools/skill-evals/run.py <skill> --save` (see
`devtools/skill-evals/README.md`). A case that fails is fixed in the rule, or in the case when the case is wrong.

## Code review

Before any code review in this repository, load the `envgene-code-review` skill
(`.claude/skills/envgene-code-review/SKILL.md`). It holds the team review procedure and code rules.
Apply them in addition to any other review skill or command.

## Commands

### Writing documentation and text

Two skills cover text in this repository. The `writing-style` skill at `.claude/skills/writing-style/` is
the house voice for the prose of ANY text - documentation, readme files, and the bodies of issues, change
requests, pull requests, ADRs, proposals, and specs. Read it before you write or edit any such prose. Its
`SKILL.md` routes to prose style, Markdown and YAML formatting, and accuracy and vocabulary.

The `writing-docs` skill at `.claude/skills/writing-docs/` is the document-authoring layer that builds on
`writing-style`. Read it in addition when you author a document deliverable - a how-to, tutorial, feature
doc, technical-design doc, reference doc, or readme. Its `SKILL.md` routes to a per-type reference for each
document type plus the cross-type rules for document structure, mechanics, content integrity, and examples.

### Tests

Each Python module has its own pytest suite, run from its own directory after one editable install of all of them.
CI does the same in `.github/actions/run-tests/action.yml`, and the two change together:

```bash
pip install --config-settings editable_mode=compat \
  -e "modules/envgene-common[dev]" -e "modules/envgene-git[dev]" -e "modules/envgene-yaml[dev]" \
  -e "modules/envgene-api[dev]" -e "modules/envgene-models[dev]" -e "modules/envgene-crypto[dev]" \
  -e "modules/envgene-creds[dev]" -e "modules/envgene-instance[dev]" \
  -e "modules/external-cred-provision" -e "modules/dpg" -e "modules/sbom_generator[dev]"
for m in common git yaml api models crypto creds instance; do
  (cd "modules/envgene-$m" && python -m pytest tests)
done
(cd modules/external-cred-provision && python -m pytest)
(cd modules/sbom_generator && python -m pytest)
```

The single-job pipeline scripts under `scripts/` are tested from the repository root the same way:

```bash
PYTHONPATH=".:./scripts" python -m pytest scripts/tests/
```

The Effective Set generator is a Maven project; from `build_effective_set_generator/`:

```bash
./mvnw test
```

### BDD End-to-End Tests

Cucumber BDD tests are located in the `cucumber_tests/` directory. These tests run the full pipeline orchestrated via Docker or a local Python environment.

```bash
cd cucumber_tests
./run_bdd_tests.sh
```

Or on Windows:

```powershell
cd cucumber_tests
.\run_bdd_tests.ps1
```

### Performance

A change is on a **performance-sensitive path** when its diff changes how much slow work a pipeline step does, how often
it does it, or how much of it runs in parallel. Slow work is a call to an external system, a started process, the
reading, parsing, validation, rendering or writing of files, and any computation whose cost grows faster than the number
of its items. Decide from the code: follow the changed function to its callers, and see whether it runs once per
environment or for every namespace, application or file.

Examples, not a full list:

- A call to a registry or a credential store is added, repeated or moved into a loop
- `sops` starts once per file instead of once per run, or a YAML file is parsed again for every namespace
- A thread pool, a worker limit or a connection limit changes
- A library, a client or a resolver behind slow work is replaced, or its version changes

A change is not on such a path when it touches only documentation, tests or messages, handles values already in memory
once per item, or adds slow work on one local file that runs once per environment.

Such a change is measured on the base and on the head with a scenario of `devtools/perf/` (see
`devtools/perf/README.md`). The `artifact-resolution` scenario covers artifact resolution and download:

```bash
python devtools/perf/compare.py --base origin/main
```

The last line of the output is the `perf` row of the ledger. A path without a scenario gets one in the same change, or
a `perf: not run: <reason>` row under the `perf` gate of `envgene-orchestration/references/ledger.md`. A change of only
a library version counts as a path without a scenario: `compare.py` runs both sides with the same installed packages.

### OpenSpec validation

```bash
openspec validate <change-id> --strict --no-interactive
```

### Lint

CI runs super-linter (`.github/workflows/super-linter.yaml`, settings in `.github/super-linter.env`). The same checks
locally, with Docker available (the image tag matches the action version in the workflow):

```bash
docker run --rm -e RUN_LOCAL=true --env-file .github/super-linter.env -v "$(pwd)":/tmp/lint \
  ghcr.io/super-linter/super-linter:slim-v8.7.0
```

Not run in every environment: without Docker, record `lint: not run: no docker` in the ledger.

The skills, the agents and the `AGENTS.md` files are checked separately, because super-linter excludes `.apm/`. A path
that an instruction names on purpose without having it goes into `.github/skill-paths-allow.txt` with its reason:

```bash
python .github/scripts/check_skills.py
```

The import layers of the `envgene` package are checked separately, from the repository root, after the local
distributions are installed:

```bash
lint-imports
```

---

## Code Style

### YAML

- Use 2-space indentation
- Quote string values consistently
- Add comments for complex logic
- Use meaningful key names

## Commits and pull requests

### Commit messages

Use Conventional Commits format: `<type>: <description>`. Types in use here: `feat`, `fix`,
`docs`, `chore`, `refactor`, `test`, `ci`, `perf`, `style`. The repository convention is no
scope prefix.

Subject line:

- Imperative mood (`Add X`, not `Added X` or `Adds X`).
- Under 72 characters.
- No trailing period.

Body (when needed):

- Empty line before body.
- Explain WHY the change is needed and trade-offs, not WHAT (the diff already shows what).
- Wrap at 72 characters.
- Reference issues in a footer (`Closes #123`, `Refs #456`).

### Secret scanning

A pre-commit hook runs a secret scanner (CyberFerret) on every commit. Never bypass it. Do not add a
skip token to the commit message (`@cf_skip`, `@cf_ignore`, `@ignore_cf`, `@skip_cf`), do not pass
`git commit --no-verify`, and do not sidestep the hook by committing through the GitHub API or web
editor. If the hook blocks a commit, resolve the finding or make the scan runnable, for example by
setting the scanner's dictionary password. A blocked commit is a signal to investigate, not to skip.

### Commit type for docs-only changes

If a commit touches only documentation files (`*.md`, `AGENTS.md`, `.claude/CLAUDE.md`, files under `docs/`), use
`docs:` as the commit type. The post-merge build workflow skips Docker image rebuilds for commit types
other than `feat:`, `fix:`, and `BREAKING CHANGE`. A doc-only change marked `feat:` or `fix:` triggers
unnecessary image builds.

Tests and linters run on every PR regardless of commit type.

### Pull request description for docs-only changes

Documentation PRs omit the "Test plan" section by default. The doc-quality gates (super-linter
with markdownlint, link-checker) cover correctness. Include a Test plan section only when
explicitly requested or when the change has runtime implications beyond text.

### Commit granularity

**One logical change per commit.** A commit should be a single coherent unit that a reviewer
can read in one pass.

Split into separate commits when:

- A rule, convention, or schema is added (AGENTS.md, lint config) along with content that
  follows it - put the rule change in its own commit so the rule can be reviewed separately
  from its application.
- Mechanical changes (mass rename, formatting sweep) are mixed with semantic changes - put
  the mechanical change in its own commit so the semantic diff is readable.
- A pre-existing issue is fixed in passing - put the fix in its own commit so it can be
  backported or reverted independently.

Keep in the same commit:

- Test with the code or doc it covers.
- Migration script with the schema change that requires it.
- Anchor renames with the heading change that triggered them.

### Pull request scope

**One focused goal per PR.**

- PR description states the problem, the decision, and trade-offs.
- Refactor PRs go separately from feature PRs. Rule additions go separately from
  rule-application PRs.
- Do not include unrelated cleanup. File a follow-up issue instead.

### Change requests

A change request (CR) is the implementation-phase issue. It hands a settled design to a
developer for implementation, not for design discussion or investigation. CRs follow a
six-section structure. For the body template, the convention, and good and bad examples, see
[docs/dev/creating-cr.md](/docs/dev/creating-cr.md).
