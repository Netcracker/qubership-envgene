# From a diff to a documentation update

Read this file in step 2 of the skill. It says how to collect the diff, which document a changed file points at,
and what to report when the answer is "nothing".

- [Collect the diff](#collect-the-diff)
- [Which repository the edit belongs to](#which-repository-the-edit-belongs-to)
- [Diff-to-document map](#diff-to-document-map)
- [Changes with no document](#changes-with-no-document)
- [Coverage table](#coverage-table)

## Collect the diff

In the docs stage, `envgene-documentation` gives you the range. Read only that range, and skip the rest of this
section except the rule for a large diff:

```sh
git diff --name-status <base-sha>..<head-sha>
git diff <base-sha>..<head-sha>
```

Otherwise, use the base branch that the person or the open request names. When nobody names one, read the
default branch of the remote, because the two repositories differ:

```sh
git ls-remote --symref origin HEAD
git fetch origin
```

The first line of the output names the branch: `ref: refs/heads/main` means that `BASE` is `origin/main`. The
internal repository uses `origin/master`.

On a feature or a fix branch, take the union of three scopes:

```sh
git diff BASE...HEAD      # everything the branch introduced
git diff --cached         # what is staged for the next commit
git status --short        # untracked files, including a new document
```

The union catches an undocumented change made earlier in the branch, not only the staged part. On the base
branch, analyze only the staged scope.

When the diff is over about 500 lines, work file by file instead of line by line, and read a changed source file
only when you need the exact parameter name, default or error text that a document must state.

## Which repository the edit belongs to

Answer this before you classify, so a document is not edited twice:

- **You are in the opensource repository.** Every tracked file belongs here, so the document edit belongs here
  too. This includes `build_envgene/`, `gsf_packages/`, and `docs/internal/`. A folder with the same name in the
  internal repository does not change that. If the internal documents also need an edit, report it and name no
  internal address.
- **You are in the internal repository.** Decide by what the change does, because several folder names exist in
  both repositories:
  - It changes only the internal build, pipeline, or packaging, for example `gitlab-ci/`, `cloud_dd/`, or
    `e2e-pipelines/`: the document edit belongs here.
  - It takes over or describes opensource behavior: the document edit goes upstream.
  - It is in a folder whose name exists in both repositories, for example `build_envgene/`, `gsf_packages/`,
    `scripts/`, `schemas/`, or `docs/internal/`: compare the file with its upstream copy. A file that came from
    upstream is documented upstream. An internal-only file or an internal difference is documented here.
  - It changes the internal overlay of an opensource behavior, for example an internal pipeline that calls an
    opensource step: describe the behavior upstream, and the pipeline with its addresses here.
- The same source text exists in both repositories. Change it upstream and take the new copy into the internal
  repository. Report it as a divergence rather than editing both files in one run.

## Diff-to-document map

Read each path as a prefix of the repository you are in. The home of the answer is where the edit lands.

Product code, opensource `modules/**` and `build_effective_set_generator/**`:

- `artifact-searcher`: `docs/features/artifact-resolution.md`.
- `sbom_generator`: `docs/features/sbom-generation.md` and `docs/features/sbom.md`.
- `external-cred-provision`: `docs/features/external-creds-provisioning-cli.md`.
- `envgene`, `envgene-shared`: the feature that uses the helper. Search for its callers to find it.
- `dpg`, `envgene-linter`: search `docs/` for the command, its options, and its messages.
- `build_effective_set_generator`: `docs/features/calculator-cli.md` and
  `docs/features/effective-set-generation.md`.
- A new module, CLI, or command: a feature doc is missing, and often a how-to too. Report both.

Product code, internal `python/**`:

- `appver_resolver`, application and registry definitions: `docs/features/app-reg-defs.md` upstream.
- Any other module: the feature doc of the module, and its how-to if it takes user input.

Pipeline steps, `scripts/**`:

- `build_env/**`: the step document under `docs/technical-design/instance-pipeline/steps/`.
- `effective_set/**`: `docs/features/effective-set-generation.md` and the Effective Set schema tables.
- `creds_rotation/**` and credential code: `docs/features/cred-rotation.md`, `docs/how-to/credential-encryption.md`.
- `cloud_passport/**`: `docs/features/cloud-passport-processing.md`.
- `sd/**` and deployment-plan code: `docs/features/sd-processing.md`.
- `pipeline/**`: the flow and its parameters, under `docs/technical-design/instance-pipeline/`,
  `docs/envgene-pipelines.md`, and `docs/instance-pipeline-parameters.md`.
- Any other folder: the step document under `docs/technical-design/instance-pipeline/steps/`, and the feature
  that uses the step.

Objects and examples, both repositories:

- `schemas/*.schema.json`: every field list, table, and example that describes that object. Start with
  `docs/envgene-objects.md` and `docs/envgene-configs.md`.
- `docs/samples/**`: the document that embeds the sample.
- A parameter, a flag, a default or an enum: every document that names it, not only the first one you find.

Tests:

- `cucumber_tests/**` upstream and `scripts/tests/**`, `python/**/tests/` internal: `docs/test-cases/` describes
  the behaviour a scenario claims.

Build and pipeline plumbing:

- `.github/**` upstream: the job names, triggers and artifacts a guide names, in `docs/dev/`.
- `.gitlab-ci.yml`, `gitlab-ci/**`, `ci/**` internal: the same, in the internal `docs/internal/` and `docs/dev/`.
- `build_envgene/**`: the build guides in `docs/dev/`, such as `docs/dev/docker-build-workflow.md` upstream. For
  an internal build difference, use the internals index of the internal repository.
- `cloud_dd/`, `cloud_dd_build/` internal: the delivery document and the build notes the internals index lists.
- `gsf_packages/**`: `docs/how-to/envgene-maitanance.md` upstream. For an internal package difference, use the
  GSF maintenance guides under `docs/internal/` of the internal repository.

Names and moves:

- A rename, a move or a deletion: the two index files and every document that links to the moved file.
- A new or changed term: `docs/glossary.md` of the repository that owns the term.
- An upstream document taken into the internal repository: the copy under `docs/envgene-documentation-pack/`.

## Changes with no document

Classify these as documentation-neutral and say so in one line, with the scope you read:

- A test-only change, a test data refresh, a coverage bump.
- An internal refactor that keeps every public name, parameter and message.
- A dependency or a tooling bump that changes no behaviour the customer sees.
- A pipeline speed-up, a lint fix, a formatting commit.
- An `openspec/` artifact, a ledger row, a commit message.

Two exceptions force a document anyway:

- A changed customer-visible name, parameter, default, error text or file layout.
- A new or changed credential handling, because credential rules are documented in their own documents.

## Coverage table

Produce this table before any edit, for the person or for the docs stage. It is the evidence that you read the
whole diff. Put the range you read above it. Every changed file belongs to a row. A row groups the files that
share a document and a verdict, and it gives one line of reason. Use `-` as the document for `no doc needed`.
The example shows rows from both repositories.

```text
scripts/build_env/**           docs/technical-design/instance-pipeline/steps/env-build.md   update: new input
schemas/paramset.schema.json   the paramset tables under docs/how-to/                      update: one row
python/appver_resolver/**      docs/features/app-reg-defs.md                               not here: upstream
```

Verdicts: `update`, `create`, `remove or strike`, `already updated`, `not here` with the repository that owns it,
`no doc needed`. Use `already updated` only after you read the document and its text matches the change. Put a
changed document in the row of the code it describes. With no such code, give it its own row.
