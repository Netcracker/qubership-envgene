# Tasks

## 1. Common-library additions (external dependency)

- [ ] 1.1 Request and take a `qubership-pipelines-common-library` release that detects the self-hosted registry kind
  (Nexus or Artifactory) from a registry URL. Verify: the library exposes a detection entry EnvGene can call; EnvGene
  pins the new version.
- [ ] 1.2 Request and take a library release that builds the AWS and GCP provider from explicit coordinates
  (AWS domain+repository, GCP project+region+repository). Verify: `ArtifactProviderFactory` accepts them and EnvGene
  pins the new version.

## 2. RegDef v2 cloud repository fields

- [ ] 2.1 Add the AWS `awsRepository` field to the RegDef v2 model and to `schemas/regdef-v2.schema.json`. Verify: an
  AWS RegDef v2 with the field validates; a spec scenario "An AWS RegDef v2 names its repository".
- [ ] 2.2 Add the GCP `gcpRepository` field (project and region already exist) to the model and the schema. Verify: a
  GCP RegDef v2 with the field validates; spec scenario "A GCP RegDef v2 names its coordinates".
- [ ] 2.3 Reject an AWS or GCP RegDef v2 that omits the repository before a download is attempted. Verify: spec
  scenarios "An AWS RegDef v2 omits the repository" and "A GCP RegDef v2 omits the repository".

## 3. Resolution adapter over the common library

- [ ] 3.1 Add an envgenehelper resolver that builds a common library `ArtifactFinder` from a RegDef v1/v2 and an
  Application Definition, selecting the self-hosted provider through the library detection and building the AWS/GCP
  provider from the RegDef fields. Verify: spec scenarios "A self-hosted registry selects its provider" and "A cloud
  registry builds its provider from the RegDef fields".
- [ ] 3.2 Pass the RegDef `target_*` and group keys as the provider's ordered repository list so the first repository
  that holds the artifact answers and a failing repository does not fail the request. Verify: spec scenarios "An exact
  release version resolves to its download URL", "A snapshot version resolves to its latest build", "A registry content
  path hit is preferred and the search API is the fallback", "The artifact is in a later repository of the ordered set",
  "One repository fails to answer and another resolves the artifact", "No repository holds the artifact".
- [ ] 3.3 Have the resolver report the matched repository key and the resolved snapshot version in an
  `ArtifactSource`-compatible result for downstream consumers. Verify: spec scenario "A resolved snapshot reports its
  version and repository".
- [ ] 3.4 Serve parsed in-memory content by downloading to a file and reading it back. Verify: spec scenario "An
  Application Definition is read as parsed content".

## 4. Solution Descriptor download

- [ ] 4.1 Point Solution Descriptor processing at the resolver (tasks 3.1, 3.4). Verify: the existing `scripts/tests/sd`
  suite passes and the Solution Descriptor output is unchanged.

## 5. Effective Set deployment-descriptor download

- [ ] 5.1 Point deployment-descriptor resolution and download, and the chart download that reads the matched repository,
  at the resolver (tasks 3.1, 3.2, 3.3). Verify: deployment-descriptor URLs and downloaded files match the previous
  resolver for a release and a snapshot app; the `scripts/tests/effective_set` suite passes.

## 6. Environment template download

- [ ] 6.1 Point environment template download at the resolver (task 3.1). Verify: a template archive downloads and
  unpacks as before; the `scripts/tests/env-template` suite passes.

## 7. SBOM generator

- [ ] 7.1 Move `modules/sbom_generator` off `artifact_searcher` to the resolver, keeping the repository type and resolved
  version it records. Verify: `modules/sbom_generator` tests pass and its `pyproject.toml` no longer depends on
  `artifact_searcher`.

## 8. Build, CI, and BDD wiring

- [ ] 8.1 Drop `artifact_searcher` from the build image install step. Verify: the image installs the common library and
  the remaining modules.
- [ ] 8.2 Drop the `artifact_searcher` install and pytest steps from the CI run-tests action. Verify: the CI test step
  list no longer names `artifact_searcher`.
- [ ] 8.3 Drop the `artifact_searcher` entry from the BDD workspace PYTHONPATH. Verify: a BDD scenario runs the pipeline
  without an `artifact_searcher` path.

## 9. Remove the artifact_searcher module

- [ ] 9.1 Delete `modules/artifact-searcher` once tasks 4 to 8 are green. Verify: a repository-wide search finds no
  remaining `artifact_searcher` import; spec scenario "The pipeline runs without the artifact_searcher module present".
- [ ] 9.2 Add the missing `envgenehelper` dependency to the resolver's package and confirm no module declares a stale
  `artifact_searcher` dependency. Verify: each edited `pyproject.toml` installs.

## 10. Tests

- [ ] 10.1 Run the affected suites (envgenehelper, sbom_generator, scripts/tests) and cucumber BDD for the migrated
  download steps, on the baseline and on the change. Verify: no new failure against baseline, recorded in the ledger
  verify row.

## 11. Documentation

- [ ] 11.1 Drop the `artifact-searcher` module from the module map and update the instance-pipeline flow note to name
  the common library as the resolver. Verify: docs match code (docs stage discrepancy check).
- [ ] 11.2 Note in the documentation that the legacy Nexus browse-view (index-view) fallback is not supported by the
  common library, so an artifact only reachable through that view is no longer resolved.
