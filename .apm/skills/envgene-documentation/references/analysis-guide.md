# Change analysis guide

Read this file in step 2 of the skill. It says how to gather the diff, how to classify each changed file, which
details to extract, and which documents the change maps to.

- [Gather the diff](#gather-the-diff)
- [Classify changed files](#classify-changed-files)
- [Extract documentation-relevant details](#extract-documentation-relevant-details)
- [Map to doc files](#map-to-doc-files)
- [Changes with no document](#changes-with-no-document)
- [Coverage table](#coverage-table)
- [Examples](#examples)

## Gather the diff

In the docs stage, step 2 of the skill gives you the range. Read only that range, and skip the rest of this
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
branch, analyse only the staged scope.

When the diff is over about 500 lines, work file by file instead of line by line. Read a changed source file
only when you need the exact parameter name, default, or error text that a document must state.

## Classify changed files

First decide which repository the edit belongs to, so a document is not edited twice:

- **You are in the opensource repository.** Every tracked file belongs here, so the document edit belongs here
  too. This includes `build_envgene/`, `gsf_packages/`, and `docs/internal/`. A folder with the same name in the
  internal repository does not change that. If the internal documents also need an edit, report it and name no
  internal address.
- **You are in the internal repository.** Decide by what the change does, because several folder names exist in
  both repositories:

  - It changes only the internal build, pipeline, or packaging, for example `gitlab-ci/`, `cloud_dd/`, or
    `e2e-pipelines/`: the document edit belongs here.
  - It takes over or describes opensource behaviour: the document edit goes upstream.
  - It is in a folder whose name exists in both repositories, for example `build_envgene/`, `gsf_packages/`,
    `scripts/`, `schemas/`, or `docs/internal/`: compare the file with its upstream copy. A file that came from
    upstream is documented upstream. An internal-only file or an internal difference is documented here.
  - It changes the internal overlay of an opensource behaviour, for example an internal pipeline that calls an
    opensource step: describe the behaviour upstream, and the pipeline with its addresses here.

- The same source text exists in both repositories. Change it upstream and take the new copy into the internal
  repository. Report it as a divergence rather than editing both files in one run.

Then put each changed file into a category:

- **Pipeline parameter** - a new, changed, or removed input of a pipeline, in `scripts/pipeline/` or a
  pipeline file.
- **Object or schema field** - a change in `schemas/*.schema.json` or in the code that reads an object.
- **Macro** - a new or changed template macro.
- **New feature** - a new module, CLI, command, pipeline step, or a new capability of an existing one.
- **Existing feature change** - a changed behaviour, default, error text, or file layout of a feature.
- **Credential handling** - a new or changed way credentials are read, generated, encrypted, or rotated.
- **Removed or deprecated** - a parameter, field, flag, step, or feature that is removed or deprecated.
- **Build and delivery** - `.github/`, `build_envgene/`, `build_effective_set_generator/` packaging, image
  names, and release workflows.
- **Tests** - `cucumber_tests/` and the behaviour a scenario claims.
- **Documentation file** - a document added, renamed, moved, or deleted under `docs/`.
- **No document** - see [Changes with no document](#changes-with-no-document).

If a folder matches no category, read its `README` or its entry point to find what it does, then classify it.

## Extract documentation-relevant details

For each **new parameter or field**, find:

- Its full name, as the code or the schema spells it
- Its type, and its allowed values when the set is fixed
- Whether it is mandatory, and the condition when it is mandatory only sometimes
- Its default
- What it sets, from the code that reads it

When the code does not show one of them, ask the person. Do not guess.

For a **removed or renamed parameter or field**, find every document that names it, not only the first one. A
deprecated one keeps its entry in the deprecated section of its catalog. A removed one loses its entry.

For a **new feature**, find its name and purpose, its prerequisites, its parameters, how the user starts it,
and its limitations. These are the sections of the feature template in `writing-docs`.

For an **existing feature change**, find the statement in the feature doc, the how-to, and the use case that
the change makes wrong.

## Map to doc files

Map each changed file to its documents with the Code to documentation section of `docs/internal/doc-map.md`.
When the changed folder is not in the map, or the map names no document, search `docs/` for the identifiers of
the change: the parameter, key, module, and script names, and for a CLI its command, options, and messages. For
a shared helper in `modules/envgene/` or `modules/envgene-shared/`, search for its callers first and map the
feature that uses it. Report what you found, and update the map entry in the same run.

In the internal repository, the map lists its own folders. Until an entry exists, use these hints:

- `python/appver_resolver/`, application and registry definitions: `docs/features/app-reg-defs.md` upstream.
- Any other module under `python/`: the feature doc of the module, and its how-to if it takes user input.
- `python/**/tests/`: `docs/test-cases/`, the behaviour a scenario claims.
- `.gitlab-ci.yml`, `gitlab-ci/`, `ci/`: the job names, triggers, and artifacts in `docs/internal/` and
  `docs/dev/`.
- `cloud_dd/`, `cloud_dd_build/`: the delivery document and the build notes that the internals index lists.
- An internal difference in `build_envgene/` or `gsf_packages/`: the build notes and the GSF maintenance guides
  under `docs/internal/`.

Then walk the decision list:

- A new pipeline parameter: add its entry in the parameter catalog of that pipeline.
- A removed or renamed parameter: remove or update the entry, clean up every link and mention, and add a
  deprecation callout when a whole feature goes away.
- A new object field or a changed schema: update every field list, table, and example that describes the
  object.
- A new macro: add its entry in `docs/template-macros.md`.
- A changed sample under `docs/samples/`: update the document that embeds or links the sample.
- A new feature: create a feature doc, and a how-to when the feature takes user input. Link both from
  `docs/public/README.md` and add them to `docs/internal/doc-map.md`.
- A changed feature: update its feature doc, then its how-to, use case, and tutorial where they state the
  changed behaviour.
- A changed pipeline step: update its document under `docs/technical-design/instance-pipeline/`.
- Changed credential handling: update the credential documents the map lists, even for a small change.
- A changed build or delivery job: update the job names, triggers, and artifacts in `docs/dev/`.
- A changed BDD scenario: update the test case under `docs/test-cases/` that describes the behaviour.
- A new, renamed, moved, or deleted document: update its index and every link to it, and its entry in
  `docs/internal/doc-map.md`.
- A new or changed term: update `docs/glossary.md` of the repository that owns the term.
- An upstream document taken into the internal repository: the copy under `docs/envgene-documentation-pack/`.
- None of the above: report "no documentation change is needed" and the scope you read.

## Changes with no document

Classify these as documentation-neutral and say so in one line, with the scope you read:

- A test-only change, a test data refresh, a coverage bump.
- An internal refactor that keeps every public name, parameter, and message.
- A dependency or a tooling bump that changes no behaviour the customer sees.
- A pipeline speed-up, a lint fix, a formatting commit.
- An `openspec/` artifact, a ledger row, a commit message.

When you detect a refactor, say that it is a refactor and that no document changes. Do not skip it silently.

Two exceptions force a document anyway:

- A changed customer-visible name, parameter, default, error text, or file layout.
- A new or changed credential handling, because credential rules are documented in their own documents.

## Coverage table

Produce this table before any edit. It is the evidence that you read the whole diff. Put the range you read
above it. Every changed file belongs to a row. A row groups the files that share a document and a verdict, and it
gives one line of reason. Use `-` as the document for `no doc needed`. The example shows rows from both
repositories.

```text
scripts/build_env/**           docs/technical-design/instance-pipeline/steps/env-build.md   update: new input
schemas/paramset.schema.json   the paramset tables under docs/how-to/                      update: one row
python/appver_resolver/**      docs/features/app-reg-defs.md                               not here: upstream
```

Verdicts: `update`, `create`, `remove or strike`, `already updated`, `not here` with the repository that owns it,
and `no doc needed`. Use `already updated` only after you read the document and its text matches the change. Put
a changed document in the row of the code it describes. With no such code, give it its own row.

## Examples

### Example 1: a new pipeline parameter

The diff adds an input to `scripts/pipeline/pipeline_parameters.py`.

1. Find its name, type, default, mandatory flag, and what it sets in the code that reads it.
2. Open `docs/instance-pipeline-parameters.md` and add a `### <PARAM_NAME>` entry with the labels of the
   entries beside it.
3. Update the feature doc that the parameter configures, if it names its inputs.

### Example 2: a new feature

The diff adds a module under `modules/` with a CLI.

1. Create a feature doc under `docs/features/` with the feature template of `writing-docs`.
2. Create a how-to under `docs/how-to/` when the CLI takes user input.
3. Link both from `docs/public/README.md`, and add the module and its documents to `docs/internal/doc-map.md`.

### Example 3: a removed object field

The diff removes a property from a schema under `schemas/`.

1. Search `docs/` for the property name.
2. Remove it from every field list, table, and example that names it.
3. When the field was deprecated before, remove its deprecated entry too.

### Example 4: a renamed document

The diff renames a file under `docs/how-to/`.

1. Update its entry in `docs/public/README.md` and in `docs/internal/doc-map.md`.
2. Search `docs/` for the old path and update every link to it.
