# The documentation map of an EnvGene repository

Read this file to know what each documentation area answers, which repository owns its text, and what an update
must keep true. Read it again before you write, so an edit lands in one home instead of in three.

- [The two repositories](#the-two-repositories)
- [Documentation areas](#documentation-areas)
- [Update rules of the areas](#update-rules-of-the-areas)
- [Ownership of a document](#ownership-of-a-document)
- [Vocabulary you must reuse](#vocabulary-you-must-reuse)

## The two repositories

EnvGene lives in two repositories, and a document has exactly one home between them.

- Opensource: `github.com/Netcracker/qubership-envgene`, base branch `main`, code in `modules/`, `schemas/`,
  `scripts/`, `cucumber_tests/`, `build_*/`, `gsf_packages/`, GitHub Actions in `.github/`.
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

## Documentation areas

Every repository keeps its index by hand. In the Home column, "Any" means that the area is not specific to one
repository. Read the index of the repository you are in before you trust this table. The internal repository
keeps its customer guides under `docs/public/`. The opensource repository keeps them directly under `docs/`.

| Path                      | Home       | Answers                                                     | Reader                |
|---------------------------|------------|-------------------------------------------------------------|-----------------------|
| `docs/public/README.md`   | Any        | The index of what a customer can read                       | Customer, support     |
| `docs/public/features/`   | Internal   | What a feature does and when it applies                     | Customer              |
| `docs/public/how-to/`     | Internal   | How to do one task end to end                               | Customer engineer     |
| `docs/public/use-cases/`  | Internal   | A scenario the product satisfies, with its steps            | Customer, analyst     |
| `docs/*.md`               | Opensource | The reference of objects, configs, parameters, and macros   | Customer engineer     |
| `docs/features/`          | Opensource | What a feature does and when it applies                     | Customer              |
| `docs/how-to/`            | Opensource | How to do one task end to end                               | Customer engineer     |
| `docs/use-cases/`         | Opensource | Existing scenarios. Update them, do not add new ones        | Customer, analyst     |
| `docs/tutorials/`         | Any        | A guided lesson on one flow                                 | New user              |
| `docs/samples/`           | Any        | Copyable repository samples                                 | Customer engineer     |
| `docs/examples/`          | Opensource | Example manifests and SBOM files                            | Developer             |
| `docs/internal/README.md` | Any        | The internals index. Only the internal one lists addresses  | Release team          |
| `docs/internal/how-to/`   | Internal   | Maintenance and migration guides that name internal systems | Delivery team         |
| `docs/internal/features/` | Internal   | A feature that exists only in the internal build            | Release team          |
| `docs/dev/`               | Any        | Build and release internals of this repository              | Repository maintainer |
| `docs/technical-design/`  | Any        | How a pipeline or a module works, per step                  | Developer             |
| `docs/adr/`               | Any        | Why a design decision was taken                             | Developer, architect  |
| `docs/analysis/`          | Opensource | Investigations. A diff alone does not require an update     | Developer, analyst    |
| `docs/test-cases/`        | Any        | The behavior a manual or an end-to-end run checks           | Developer, QA         |
| `docs/data/`              | Any        | The sources of the embedded images and the rules for them   | Documentation author  |
| `docs/images/`            | Opensource | The images the documents embed, with draw.io sources        | Documentation author  |
| `docs/glossary.md`        | Any        | The terms of the domain                                     | Everyone              |

The internal repository also ships `docs/envgene-documentation-pack/`: a copy of the upstream user documentation
and its schemas. Its home is the opensource repository, so a drift between the pack and upstream is a finding to
report, not something to fix by editing both copies.

## Update rules of the areas

These rules are the reason this skill can flag a stale document. A change that breaks one of them is a
documentation update you must propose.

1. A public document describes what a customer sees: a parameter they set, a file they write, a result they
   read. It never names an internal host, an internal job name, a helpdesk portal or a value copied from a live
   system. A sample carries a placeholder such as `<cmdb-admin-token>`.
2. In the internal repository, a link inside `docs/public` stays inside `docs/public`. The public-docs check
   reads a link that leaves the folder as a finding, so a reference to anything outside it is named as text. In
   the opensource repository, all of `docs/` is public, and `docs/public/README.md` links across it. Keep those
   links.
3. A guide that names an internal release page, an internal Git group, an internal pipeline, or a non-production
   endpoint lives under `docs/internal` of the internal repository, and its address goes to the internal
   addresses section of `docs/internal/README.md` there. None of this goes into the opensource repository.
4. A renamed or moved document keeps its folder when it belongs to this repository, and the indexes follow a
   document that moves.
5. Every term comes from `docs/glossary.md` of this repository or from the upstream glossary. A new term is
   added once, in the glossary of the repository that owns it.
6. Every identifier in a document is verified in the code, in a schema or in a pipeline file before it is
   written. A parameter name that is not in a schema or in code is a defect of the document.
7. A removed parameter, flag or step is removed or struck in the document in the same change that removes it in
   the code. Stale documentation is worse than no documentation.
8. `CHANGELOG.md` is written by semantic release from commit messages. Never edit it by hand.
9. A feature or configuration change ships its documentation in the same change. An OpenSpec change does this in
   its docs stage.

## Ownership of a document

| Document type                                     | Owner                                          |
|---------------------------------------------------|------------------------------------------------|
| Public feature, how-to, use-case of the product   | The opensource repository, the component owner |
| Public doc of an internal-only feature            | The release team of the internal repository    |
| Internal build, release, and maintenance guides   | The release team of the internal repository    |
| Build and GSF guides of the opensource repository | The opensource repository, the component owner |
| Technical design and ADR                          | The author of the change                       |
| Test cases and BDD scenario catalogues            | The author of the change, checked by QA        |
| Glossary term                                     | The repository that introduced the term        |
| A `docs/public-docs-allow.txt` exception          | A person, in the merge or pull request         |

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
