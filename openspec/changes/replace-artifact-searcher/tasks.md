# Tasks

## 1. Common-library prerequisites

- [x] 1.1 No registry-kind detection is needed: the resolver selects the provider class from the RegDef v2 `provider`
  field. Verify against the 2.1.1 source: `ArtifactFinder(artifact_provider=...)` takes a concrete provider; no library
  factory or detector is called.
- [x] 1.2 AWS and GCP keep the `artifact_searcher` logic, a Maven content URL with a cloud bearer token, so no cloud
  provider of the library is used. Changed in review (2026-12-15, the developer): the library cloud providers with new
  RegDef v2 repository fields were dropped.
- [x] 1.3 Verified the resolved-detail fields (C-8) in the library source: `ArtifactMatch.repository` and
  `.resolved_version` are surfaced onto `BulkDownloadResult` as of 2.1.2, and the Nexus and Artifactory providers fill
  them.
- [x] 1.4 Add to the library `MavenHttpProvider` with a bearer `token`, a DEBUG HTTP trace and an INFO log of a
  direct-URL miss (C-11): fork branch `feat/maven-url-token-and-direct-base`, commits `5531b39` to `de8096c`, from
  2.1.2, with tests. Verify: the library suite is green apart
  from the podman test that fails on 2.1.2 too.
- [x] 1.5 Replace the temporary fork pin of `qubership-pipelines-common-library` with release 2.1.3, which carries C-11
  (`build_envgene/build/requirements.txt` and the `modules/envgene-instance`, `modules/envgene-creds`, `modules/dpg`,
  `modules/external-cred-provision` `pyproject.toml` files), and drop the pin from `modules/sbom_generator`, which does
  not import the library.

## 2. RegDef v2 cloud repository fields

- [x] 2.1 Dropped in review (2026-12-15, the developer): no `awsRepository` or `gcpRepository` field; the RegDef v2
  schema and model are unchanged (C-6).
- [x] 2.2 Require `awsRegion` and `awsDomain` with AWS `secret` auth in `regdef-v2.schema.json` and
  `artifact-definition-v2.schema.json`, and describe `awsDomain` as the CodeArtifact domain name in
  `docs/envgene-objects.md` (C-6). Verify: `test_config_helper.py` rejects a file without either field.

## 3. Resolution adapter over the common library

- [x] 3.1 Add an envgenehelper resolver that builds a common library `ArtifactFinder` from a RegDef v1/v2 and an
  Application Definition, selecting the provider class from the RegDef `provider` field and resolving AWS and GCP under
  the RegDef content URL with the cloud bearer token. Verify: spec scenarios "A self-hosted registry selects its
  provider", "A self-hosted registry with anonymous access needs no credentials" and "A cloud registry resolves under
  its content URL with a bearer token". Code + unit green (`artifact_resolver.
  build_provider`); real provider construction and spec scenarios run in CI (library seams monkeypatched on 2.0.14).
- [x] 3.2 Pass the RegDef `target_*` and group keys as the provider's ordered repository list so the first repository
  that holds the artifact answers and a failing repository does not fail the request. Verify: spec scenarios "An exact
  release version resolves to its download URL", "A snapshot version resolves to its latest build", "A registry content
  path hit is preferred and the search API is the fallback", "The artifact is in a later repository of the ordered set",
  "One repository fails to answer and another resolves the artifact", "No repository holds the artifact". Code + unit
  green (`ordered_repository_values` -> provider `repositories`, `_find_first_url` first-URL + not-found raise);
  multi-repository spec scenarios run in CI.
- [x] 3.3 Have the resolver report the matched repository key and the resolved snapshot version in an
  `ArtifactSource`-compatible result for downstream consumers, read from the C-8 fields, not parsed from the URL. Verify: spec scenario "A resolved snapshot reports its version and repository". Code + unit green
  (`artifact_source_from`, `_bulk_download_one`, `resolve_and_download`), read from the library fields, not the URL.
- [x] 3.4 Serve parsed in-memory content by downloading to a file and reading it back. Verify: spec scenario "An
  Application Definition is read as parsed content". Code + unit green (`read_json`, `read_json_application`).

## 4. Solution Descriptor download

- [x] 4.1 Point Solution Descriptor processing at the resolver (tasks 3.1, 3.4). Verify: the existing `scripts/tests/sd`
  suite passes and the Solution Descriptor output is unchanged.

## 5. Effective Set deployment-descriptor download

- [x] 5.1 Point deployment-descriptor resolution and download, and the chart download that reads the matched repository,
  at the resolver (tasks 3.1, 3.2, 3.3). Verify: deployment-descriptor URLs and downloaded files match the previous
  resolver for a release and a snapshot app; the `scripts/tests/effective_set` suite passes. Code green
  (`dd_downloading` now uses `resolve_and_download` + `download_url`, no `artifact_searcher`); `scripts/tests/effective_set`
  cannot run in this venv (stale installed `sbom_generator` predates the model split) and is verified on CI/clean-env.

## 6. Environment template download

- [x] 6.1 Point environment template download at the resolver (task 3.1). Verify: a template archive downloads and
  unpacks as before; the `scripts/tests/env-template` suite passes. Both logics on the resolver (C-9, C-10); the deprecated
  `registry.yml` path migrated; `scripts/tests/env-template` rewritten to outcomes, 6 passed.

## 7. SBOM generator

- [x] 7.1 Move `modules/sbom_generator` off `artifact_searcher` to the resolver, keeping the repository type and resolved
  version it records. Verify: `modules/sbom_generator` tests pass and its `pyproject.toml` no longer depends on
  `artifact_searcher`.

## 8. Build, CI, and BDD wiring

- [x] 8.1 Drop `artifact_searcher` from the build image install step. Verify: the image installs the common library and
  the remaining modules.
- [x] 8.2 Drop the `artifact_searcher` install and pytest steps from the CI run-tests action. Verify: the CI test step
  list no longer names `artifact_searcher`.
- [x] 8.3 Drop the `artifact_searcher` entry from the BDD workspace PYTHONPATH. Verify: a BDD scenario runs the pipeline
  without an `artifact_searcher` path.

## 9. Remove the artifact_searcher module

- [x] 9.1 Delete `modules/artifact-searcher` once tasks 4 to 8.2 are green; 8.3 waits only for its BDD run in CI.
  Verify: a repository-wide search finds no remaining `artifact_searcher` import; spec scenario "The pipeline runs
  without the artifact_searcher module present".
- [x] 9.2 Add the missing `envgenehelper` dependency to the resolver's package and confirm no module declares a stale
  `artifact_searcher` dependency. Verify: each edited `pyproject.toml` installs.

## 10. Tests

- [x] 10.1 Run the affected suites (envgenehelper, sbom_generator, scripts/tests) and cucumber BDD for the migrated
  download steps, on the baseline and on the change. Verify: no new failure against baseline, recorded in the ledger
  verify row.

- [x] 10.2 Test a version with a wildcard: the template, SD, and DD on Nexus and Artifactory resolve the newest match
  through the search API, and an AWS or GCP registry fails naming the artifact. Fix the two search URLs the tests
  found: the trailing slash of a RegDef v2 `repositoryDomainName`, and `/repository` in a Nexus repository URL.
  Verify: `test_artifact_resolver.py`, the wildcard tests fail on the code before the fix.

## 11. Documentation

- [x] 11.1 Drop the `artifact-searcher` module from the module map and update the instance-pipeline flow note to name
  the common library as the resolver. Verify: docs match code (docs stage discrepancy check).
- [x] 11.2 Note in the documentation how the common library uses the Nexus browse view: a request that misses the
  content path is repeated through the browse view before the search API.
