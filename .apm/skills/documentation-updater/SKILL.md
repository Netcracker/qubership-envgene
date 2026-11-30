---
name: documentation-updater
description: >-
  Map the code changes of an EnvGene repository to the documents that describe them. Use in the docs stage of
  the component flow, where envgene-documentation starts this skill to get the coverage table of the change.
  Also use when a person asks to update, sync, or refresh documentation, says the docs are behind the code,
  asks what documentation a change needs, or wants the docs part of a branch before the merge. Do not use it
  before a commit on its own, or to author a new feature guide from scratch: that is writing-docs.
---

# documentation-updater

Bring the documentation of an EnvGene repository up to date with the code. The skill answers one question for
every changed file: which document now says something wrong, missing or stale, and what has to change there.

It serves both EnvGene repositories, the opensource one and the internal mirror. Detect which one you are in
before you plan an edit, because the base branch, the code folders and the delivery check differ. Read
`references/doc-map.md` for the two shapes.

Never start it before a commit, and never open a pull request or a merge request by yourself.

## Two ways to start

| Started by                                   | Range                            | Steps to run | Result             |
|----------------------------------------------|----------------------------------|--------------|--------------------|
| `envgene-documentation`, in every docs stage | The base and HEAD it gives you   | 1 and 2      | The coverage table |
| A person, outside an OpenSpec change         | The scopes of the analysis guide | 1 to 5       | Updated documents  |

In the docs stage, return the coverage table and stop. Do not edit a document and do not ask for a
confirmation. `envgene-documentation` writes the text, runs the reviews, and owns the gate. The table says
which documents to check. The approved proposal and specs say what the text states.

When a person asks for the docs of an open OpenSpec change, run the docs stage with `envgene-documentation`.

## What this skill owns and what it does not

The skill owns the mapping from a code change to the documents that must follow it. It does not own the voice,
the document structure, or the review of a finished document. Hand those to the skills of this repository:

| You are doing                                   | Skill to read                                |
|-------------------------------------------------|----------------------------------------------|
| Writing or editing any prose of this repository | `writing-style`                              |
| Authoring or reworking a document under `docs/` | `writing-docs`                               |
| Judging a document someone already wrote        | `reviewing-docs`                             |
| Shipping the docs of one OpenSpec change        | `envgene-documentation`                      |
| Auditing docs against code as a report only     | `discrepancy-audit`, on its explicit trigger |

`envgene-documentation` owns the docs stage of an OpenSpec change and uses this skill in its first step. Start
this skill directly for a branch outside a change that has docs debt, or for the question "what breaks in the
docs if I merge this". For that question, stop after step 2.

## What to read before you write

- `references/doc-map.md` - the documentation areas, which document answers which question, the update rules,
  and which repository owns the text. Read it in step 1 and again before you write.
- `references/analysis-guide.md` - the diff-to-document map and the coverage table. Read it in step 2.
- The target document itself. Always read the file before editing it.
- `writing-style` for the voice of any new prose, `writing-docs` when the change needs a new document.

## Workflow

1. Discover the documentation you own.
2. Classify the diff.
3. Plan, then confirm what is not obvious.
4. Write.
5. Verify.

### Step 1: Discover

Read the indexes of the repository you are in:

- `docs/public/README.md` - the index of the documents a customer reads. In the opensource repository it links
  to documents across `docs/`. In the internal repository its links stay inside `docs/public`.
- `docs/internal/README.md` - the internals index, and in the internal repository the list of internal
  addresses the public guides must not link to.
- `docs/glossary.md` - the terms. Reuse them and do not invent a synonym.

The indexes are the map. Do not rebuild the documentation tree into a new file: both repositories keep their
indexes by hand.

Read `references/doc-map.md` next. It names the areas, their owners, and where the same document exists in both
repositories.

### Step 2: Classify the diff

Collect the diff exactly as `references/analysis-guide.md` describes: the given range in the docs stage, the
branch scope for a feature branch, or the staged scope on the base branch. Classify every changed file with the
map in that reference, and build the coverage table. In the docs stage, return the table here and stop.

Say the outcome out loud. When no changed file touches a document, report "no documentation change is needed"
and name the diff scope you read. A silent skip is a failure of this skill, because the person cannot tell
whether you read the diff at all.

### Step 3: Plan and confirm

Apply these without asking:

- Add or correct a row, a parameter, a version or a value that the diff states.
- Fix a cross-reference or a table of contents entry after a heading change.
- Fix a name that the diff renamed.

Ask first, with a short list of files that will change and what changes in each:

- Any new document, or a document to delete or move.
- Any removed section, parameter row or feature statement.
- Any change that rewrites more than a few lines of an existing document.
- Any change you believe belongs to the other EnvGene repository instead of here.

One question, one list. Do not ask per file.

### Step 4: Write

- Read `references/doc-map.md` and pick the one home of each edit before you write it.
- Apply the public and internal rule to every file you touch. The whole opensource repository is public,
  including its `docs/internal/`, so an internal address never goes into any of its files. In the internal
  repository, a document that names an internal host, a non-production endpoint, or a helpdesk portal goes
  under `docs/internal`, and its address goes to the internal addresses section of `docs/internal/README.md`.
- Reuse the terms of `docs/glossary.md` and of the existing documents. Verify every identifier you state - file
  name, parameter, job name - in the code, in a schema or in a pipeline file.
- Keep a document of this repository in its folder, and keep the indexes pointing at it.
- Do not edit `CHANGELOG.md`. Semantic release writes it from commit messages.
- Do not write a `docs/README.md` index, a status banner or a "last updated" stamp. The repository has its
  indexes already.

### Step 5: Verify

- Read back every file you edited.
- For every link you added or moved, confirm the target exists.
- After a created, renamed or deleted document, confirm the indexes match the tree.
- Run the check of the repository you are in:
  - **Opensource.** Review the edited documents with `reviewing-docs`, then run the lint command of `AGENTS.md`,
    section Commands, and report its exit code. Without Docker, report `lint: not run: no docker`. This
    repository does not ship `docs_check.py`, so do not look for it here.
  - **Internal.** When the script exists, run the public-docs check and report its exit code:

    ```sh
    python3 .agents/skills/component-documentation/scripts/docs_check.py docs/public --baseline origin/master
    ```

    On Windows, use the `docs_check.cmd` launcher beside the script. The script comes from the
    `component-documentation` package skill. When it is absent, run the skill installation of that repository
    once. If it is still absent, report `docs_check: not run: component-documentation is not installed`. A
    check that did not run is not a pass. Fix a new finding in the document. Do not add it to
    `docs/public-docs-allow.txt`: a person approves each line of that file in the request.
- Run `git diff -- docs/` and show the person what changed.

## Editing rules of both repositories

- One branch per change. The docs of a change land in the branch of that change.
- A branch of the opensource repository is named `<type>/<kebab-slug>` and carries no ticket id.
- A change taken from one repository into the other is a merge or a cherry-pick that carries the new copy of
  the document, never the same text edited twice.
- Internal addresses, sample values taken from a live system, and real tokens never enter a public document,
  and never enter a file of the opensource repository at all.
- The house voice: hyphen-minus instead of em dash, no semicolons in prose, sentence-case headings,
  120-character lines, aligned tables. `writing-style` carries the full set.

## Limits

- `SKILL.md` stays under 500 lines and about 5,000 tokens. Details go to `references/`.
- The skill lives in `.apm/skills/documentation-updater/` of this repository, the one authored copy. APM deploys
  it to `.agents/skills/`, `.claude/skills/`, `.cursor/skills/` and `.opencode/skills/`, and none of those is
  committed.
- The internal repository consumes this file through its pin of the `envgene-ai-skills` package, so an edit here
  reaches it on the next pin update. Never fork this text into the internal repository.
- A file of this skill ships in the public repository. It names no internal host, no internal Git group and no
  ticket id.
