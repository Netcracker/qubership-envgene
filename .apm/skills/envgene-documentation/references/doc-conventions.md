# Documentation conventions

Read this file before you create or update any document. It holds the conventions an EnvGene document keeps:
the style, the document mechanics, the entry formats, the links, the public and internal split, and the update
rules. Where a convention has a full reference in `writing-style` or `writing-docs`, this file names the rule
and points there, so the text has one home.

- [General style rules](#general-style-rules)
- [Table of contents in documents](#table-of-contents-in-documents)
- [Callouts](#callouts)
- [Parameter entries](#parameter-entries)
- [Document templates](#document-templates)
- [Cross-references and links](#cross-references-and-links)
- [Image references](#image-references)
- [The two repositories](#the-two-repositories)
- [Public and internal documentation](#public-and-internal-documentation)
- [Update rules](#update-rules)
- [Ownership of a document](#ownership-of-a-document)
- [Vocabulary you must reuse](#vocabulary-you-must-reuse)

## General style rules

The full rules are in `writing-style`. The ones an update breaks most often:

1. Sentence case for headings: the first word and proper nouns only.
2. Prose lines wrap at 120 characters. Tables, fenced code blocks, and URLs are exempt.
3. A hyphen-minus (`-`) as the dash. No em dash, no en dash, no semicolons in prose.
4. The Oxford comma in a list of three or more.
5. An empty line before and after every list.
6. Tables have aligned pipes, and the delimiter row has the `|---|` form.
7. YAML examples are block style, never inline flow maps.
8. A parameter, a file, or a key in prose is in backticks.
9. Every identifier is verified in the code, a schema, or a pipeline file before it is written.

## Table of contents in documents

A document with 10 or more headings has a table of contents after the title. It is a plain list of anchor
links without a heading of its own. `writing-docs` (`references/markdown.md`) carries the full rule.

A section added to a document that has a table of contents gets its entry in the same edit, and a renamed
heading gets its anchor fixed in the table and in every link to it.

## Callouts

Notes, warnings, and tips use the GitHub callout syntax, `> [!NOTE]`, `> [!WARNING]`, `> [!IMPORTANT]`, never a
bold `**Note**:` prefix. `writing-docs` (`references/markdown.md`) carries the full rule.

## Parameter entries

A parameter is documented in the form of the catalog it belongs to. Read the entries beside the one you add and
keep their labels and their order.

- A pipeline parameter catalog, such as `docs/instance-pipeline-parameters.md`, has one `### <PARAM_NAME>`
  per entry with `**Description**`, `**Allowed values**` when the set is fixed, `**Default Value**`,
  `**Mandatory**`, and `**Example**`. `writing-docs` (`references/parameter-catalog.md`) carries the template.
- An object or configuration file, such as `docs/envgene-configs.md`, uses the annotated YAML with
  `# Mandatory` and `# Optional. Default value - ...` comments. `writing-docs`
  (`references/object-model-reference.md`) carries the template.
- A macro uses the macro catalog form of `docs/template-macros.md`. `writing-docs`
  (`references/macro-catalog.md`) carries the template.

Fill an entry only with details found in the code, as the Extract documentation-relevant details section of
`analysis-guide.md` describes. A wrong entry is worse than a missing one.

A deprecated parameter is not deleted. It moves to the deprecated section of its catalog with a pointer to its
replacement. A removed parameter is removed in the same change that removes it in the code.

## Document templates

Every document type has its template in `writing-docs`. Do not invent a structure from memory.

| Document type              | Folder                    | Template in `writing-docs`             |
|----------------------------|---------------------------|----------------------------------------|
| Feature doc                | `docs/features/`          | `references/feature.md`                |
| How-to guide               | `docs/how-to/`            | `references/how-to.md`                 |
| Tutorial                   | `docs/tutorials/`         | `references/tutorial.md`               |
| Object or config reference | `docs/`                   | `references/object-model-reference.md` |
| Parameter catalog          | `docs/`                   | `references/parameter-catalog.md`      |
| Macro catalog              | `docs/template-macros.md` | `references/macro-catalog.md`          |
| Technical design           | `docs/technical-design/`  | `references/technical-design.md`       |
| Glossary entry             | `docs/glossary.md`        | `references/glossary.md`               |
| ADR                        | `docs/adr/`               | the `writing-adrs` skill               |

A new document uses a kebab-case file name that names its job.

## Cross-references and links

- An in-repository link uses a path from the repository root, for example
  `[Effective Set](/docs/features/effective-set-generation.md)`. Never a GitHub URL, never a relative `../` path.
- An external link keeps its full `https://` URL.
- Link text names the destination, never `here` or `this page`.
- A new document is linked from the index of its area (`docs/public/README.md` or `docs/internal/README.md`)
  and from the documents of the features it touches. A document that nothing links to is a finding.
- A deleted or moved document takes every link to it along: each one is removed or updated in the same change.

## Image references

Images live in `docs/images/`, and their editable sources live in `docs/data/`. Reference an image from the
repository root: `![Effective Set layers](/docs/images/<name>.png)`. A new image ships with its source.

## The two repositories

EnvGene lives in two repositories, and a document has exactly one home between them.

- Opensource: `github.com/Netcracker/qubership-envgene`, base branch `main`, code in `modules/`, `schemas/`,
  `scripts/`, `cucumber_tests/`, `build_*/`, `gsf_packages/`, `github_workflows/`, `devtools/`, `examples/`,
  GitHub Actions in `.github/`.
- Internal: the EnvGene mirror and build repository on the internal GitLab. This file names neither its host nor
  its group, because it ships in the public package. Read them with `git remote -v`. Base branch `master`, code
  in `python/`, `schemas/`, `scripts/`, `gitlab-ci/`, `gsf_packages/`, `build_envgene/`, `cloud_dd/`.

Tell them apart in one command:

```sh
git remote -v
test -d python && echo internal || echo opensource
```

The internal image is built on top of the upstream one, so the opensource code is not edited in the internal
repository. Consequences for a document:

- A document that describes opensource behaviour belongs upstream. Change it there, then take the new copy into
  the internal repository. Never edit the same text in both repositories in one run.
- A document that names an internal host, an internal pipeline, a non-production endpoint, or an internal
  release page lives in the internal repository under `docs/internal`.
- `docs/internal/` of the opensource repository is for the team, but it is public. It never holds an internal
  address. A GSF guide that names no internal system stays in the opensource `docs/how-to/`.
- The hand-off between the two repositories is a pull request or a merge with a diff. A document that exists on
  one side only is a finding, not a convention: report it.

The documentation areas of both shapes are below. In the Home column, "Any" means that the area is not specific
to one repository. The saved map `docs/internal/doc-map.md` of the repository you are in wins over this table.

| Path                       | Home       | Answers                                                     | Reader                |
|----------------------------|------------|-------------------------------------------------------------|-----------------------|
| `docs/public/README.md`    | Any        | The index of what a customer can read                       | Customer, support     |
| `docs/public/features/`    | Internal   | What a feature does and when it applies                     | Customer              |
| `docs/public/how-to/`      | Internal   | How to do one task end to end                               | Customer engineer     |
| `docs/public/use-cases/`   | Internal   | A scenario the product satisfies, with its steps            | Customer, analyst     |
| `docs/*.md`                | Opensource | The reference of objects, configs, parameters, and macros   | Customer engineer     |
| `docs/features/`           | Opensource | What a feature does and when it applies                     | Customer              |
| `docs/how-to/`             | Opensource | How to do one task end to end                               | Customer engineer     |
| `docs/use-cases/`          | Opensource | Existing scenarios. Update them, do not add new ones        | Customer, analyst     |
| `docs/tutorials/`          | Any        | A guided lesson on one flow                                 | New user              |
| `docs/samples/`            | Any        | Copyable repository samples                                 | Customer engineer     |
| `docs/examples/`           | Opensource | Example manifests and SBOM files                            | Developer             |
| `docs/internal/README.md`  | Any        | The internals index. Only the internal one lists addresses  | Release team          |
| `docs/internal/doc-map.md` | Any        | The saved documentation map of the repository               | The skill, maintainer |
| `docs/internal/how-to/`    | Internal   | Maintenance and migration guides that name internal systems | Delivery team         |
| `docs/internal/features/`  | Internal   | A feature that exists only in the internal build            | Release team          |
| `docs/dev/`                | Any        | Build and release internals of this repository              | Repository maintainer |
| `docs/technical-design/`   | Any        | How a pipeline or a module works, per step                  | Developer             |
| `docs/adr/`                | Any        | Why a design decision was taken                             | Developer, architect  |
| `docs/analysis/`           | Opensource | Investigations. A diff alone does not require an update     | Developer, analyst    |
| `docs/test-cases/`         | Any        | The behaviour a manual or an end-to-end run checks          | Developer, QA         |
| `docs/data/`               | Any        | The sources of the embedded images and the rules for them   | Documentation author  |
| `docs/images/`             | Opensource | The images the documents embed, with draw.io sources        | Documentation author  |
| `docs/glossary.md`         | Any        | The terms of the domain                                     | Everyone              |

The internal repository also ships `docs/envgene-documentation-pack/`: a copy of the upstream user documentation
and its schemas. Its home is the opensource repository, so a drift between the pack and upstream is a finding to
report, not something to fix by editing both copies.

## Public and internal documentation

1. A public document describes what a customer sees: a parameter they set, a file they write, a result they
   read. It never names an internal host, an internal job name, a helpdesk portal, or a value copied from a live
   system. A sample carries a placeholder such as `<cmdb-admin-token>`.
2. In the internal repository, a link inside `docs/public` stays inside `docs/public`. The public-docs check
   reads a link that leaves the folder as a finding, so a reference to anything outside it is named as text. In
   the opensource repository, all of `docs/` is public, and `docs/public/README.md` links across it. Keep those
   links.
3. A guide that names an internal release page, an internal Git group, an internal pipeline, or a non-production
   endpoint lives under `docs/internal` of the internal repository, and its address goes to the internal
   addresses section of `docs/internal/README.md` there. None of this goes into the opensource repository.
4. There is no `docs/README.md`. The documentation index was split into `docs/public/README.md` for the
   customer and `docs/internal/README.md` for the team, so a single hub is never recreated. The documentation
   map of the skill lives in `docs/internal/doc-map.md`.

## Update rules

These rules are the reason the skill can flag a stale document. A change that breaks one of them is a
documentation update you must propose.

1. An edit matches the document it lands in. Read the target first and keep its heading levels, its table
   layout, and its form of entries, links, and callouts.
2. A renamed or moved document keeps its folder when it belongs to this repository, and the indexes and
   `docs/internal/doc-map.md` follow a document that moves.
3. Every term comes from `docs/glossary.md` of this repository or from the upstream glossary. A new term is
   added once, in the glossary of the repository that owns it.
4. A parameter name that is not in a schema or in code is a defect of the document.
5. A removed parameter, flag, or step is removed or struck in the document in the same change that removes it
   in the code. Stale documentation is worse than no documentation. When the removal takes a whole feature, its
   feature doc is deleted or carries a deprecation callout.
6. `CHANGELOG.md` is written by semantic release from commit messages. Never edit it by hand.
7. A feature or configuration change ships its documentation in the same change. An OpenSpec change does this in
   its docs stage.
8. Do not add a status banner or a "last updated" stamp to a document.
9. Adding more than two parameter entries at once is a plan to confirm with the person, not an edit to apply
   without asking.
10. `docs/use-cases/` holds existing scenarios. Update them when the behaviour changes, and do not add new ones.
11. `docs/analysis/` holds investigations. A diff alone does not require an update there.

## Ownership of a document

| Document type                                     | Owner                                          |
|---------------------------------------------------|------------------------------------------------|
| Public feature, how-to, use-case of the product   | The opensource repository, the component owner |
| Public doc of an internal-only feature            | The release team of the internal repository    |
| Internal build, release, and maintenance guides   | The release team of the internal repository    |
| Build and GSF guides of the opensource repository | The opensource repository, the component owner |
| Technical design and ADR                          | The author of the change                       |
| Test cases and BDD scenario catalogs              | The author of the change, checked by QA        |
| Glossary term                                     | The repository that introduced the term        |
| A `docs/public-docs-allow.txt` exception          | A person, in the merge or pull request         |
| `docs/internal/doc-map.md`                        | The skill, confirmed by a person in the change |

## Vocabulary you must reuse

The names below are the ones the documentation uses. Do not replace them with a synonym.

| Term                     | What it is                                                         |
|--------------------------|--------------------------------------------------------------------|
| EnvGene                  | The product: Git-based generation and management of environments   |
| Effective Set (ES)       | The calculated parameter set of one environment                    |
| Solution Descriptor (SD) | The artifact that names the components and versions to deploy      |
| Deployment Descriptor    | The assembled application descriptor built from an SD              |
| Cloud Passport           | The directory with the cluster and credential input of an instance |
| Parameter set            | A named file of parameters merged into an environment              |
| Resource profile         | A named override layer of resource parameters                      |
| Instance repository      | The Git repository of one environment family                       |
| Template repository      | The Git repository of environment templates                        |
| GSF package              | A cookiecutter project package for one repository type             |
| Public documentation     | Everything under `docs/public`                                     |
| Internal documentation   | Everything under `docs/internal` plus the internals it indexes     |
