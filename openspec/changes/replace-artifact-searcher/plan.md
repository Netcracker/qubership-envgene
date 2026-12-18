# Plan: replace-artifact-searcher

> **Superseded in review (2026-12-15).** Task 2 (`awsRepository`, `gcpRepository`), the AWS and GCP library cloud
> providers, the **BREAKING** note and the 2.1.1 pin are dropped. The design in force is the Decision and the
> contracts of `component-design.md`; this plan is kept as the record of implementation.

**Goal:** move EnvGene artifact resolution off `artifact_searcher` onto `qubership-pipelines-common-library`, keeping the
resolved URL, matched repository, resolved snapshot version and per-registry auth.
**Approach:** one envgenehelper resolver over the library `ArtifactFinder` (Approach A). The provider class is chosen from
the RegDef v2 `provider` field and built from the RegDef coordinates with the library credential builders; no library
detection or provider-builder addition is needed, so the provider build, download and read are EnvGene-side against the
pinned 2.1.1. The matched repository slot and resolved version are read from the library result fields (C-8), not parsed
from `resolved_url`; that needs a library pin move (tasks 1.4, 1.5).
**Change:** openspec/changes/replace-artifact-searcher/ (proposal, specs, tasks, component-design)
**Commands:** one test: `pip install -e "modules/envgene[dev]"; cd modules/envgene && python -m pytest envgenehelper/test_artifact_resolver.py`; all tests: `cd modules/envgene && python -m pytest`; lint: super-linter via CI (not run locally without Docker)

## Global constraints

- Uses the pinned `qubership-pipelines-common-library` 2.1.1; the resolver imports the library lazily so `envgenehelper`
  stays importable on dev envs that still have 2.0.14. Real provider construction is exercised in CI (which pins 2.1.1).
- The resolved version and the matched repository are read from the library result fields (C-8), not parsed from
  `resolved_url`. The library has had them since 2.1.2 (Nexus/Artifactory); the AWS/GCP/Azure fix is task 1.4 and the pin
  move off 2.1.1 is task 1.5. Until the pin carries them, the consumers that record them (Task 3.3, 5, 7) do not switch.
- The resolver keeps the `ArtifactSource` fields consumers read: `source_url`, `repository` with its `RepoType`, and
  `resolved_version`.
- Parsed in-memory content is served by downloading to a file and reading it back.
- No Maven classifier; the Nexus provider keeps its browse-view fallback inside direct resolution (no behavior loss).
- Breaking, lands with the resolver: an AWS or GCP RegDef v2 that omits its repository is rejected at resolve time.

## Contracts

- C-1: consumes library `ArtifactFinder`/`ArtifactRequest`/`MultiArtifactProvider`/`BulkDownloadReport` at 2.1.1. Covered
  in Task 3.1 (provider built and handed to the finder).
- C-2: resolver selects the concrete provider from the RegDef `provider` field and builds AWS/GCP credentials from the
  library credential builders. Covered in Task 3.1.
- C-3: resolver resolve-to-URL, download-by-URL, read-JSON. Covered in Task 3.1/3.4.
- C-4: result carries `source_url`, `repository` `Repo` (`RepoType` slot), `resolved_version`; the version and matched
  repository come from C-8. Covered in Task 3.3, gated on tasks 1.4, 1.5.
- C-5: ordered repository list from the RegDef `target_*`/group keys. Covered in Task 3.2.
- C-6: RegDef v2 model and `regdef-v2.schema.json` gain `awsRepository` and `gcpRepository`. Covered in Task 2.1-2.3.
- C-7: consumers keep reading the same fields. Covered when callers switch (Tasks 4-7).
- C-9: resolve in one repository given by its full URL. Covered in Task 6.
- C-10: `ArtifactNotFoundError` on `NOT_FOUND`, plain error on `FAILED`. Covered in Task 6.
- C-8: the library result fields for the resolved version and matched repository. The library has had them since 2.1.2 for
  Nexus/Artifactory; the AWS/GCP/Azure fix (task 1.4) and the pin move off 2.1.1 (task 1.5) carry them to EnvGene. They
  gate Task 3.3 and the callers that record those values (5, 7), not the provider build or download.

## Review focus

- An AWS/GCP RegDef that already exists in test data without the new field -> it must be completed, not silently pass;
  test in Task 2.3 step 1.
- A self-hosted repository key that is empty -> skipped in the ordered list, like `get_repos` does today; test in Task 3.2.
- A snapshot metadata error inside one provider -> match the library behavior, not the old warning-and-continue; verify
  in Task 3.2 and note the difference.

## Task 2.1: Add the AWS `awsRepository` field to the model and schema

**Files:** modify `modules/envgene/envgenehelper/registry_models.py:140` (`AuthConfig`); modify
`schemas/regdef-v2.schema.json:49` (`AuthConfig` properties); test `modules/envgene/envgenehelper/test_registry_models.py`
**Interfaces:** `AuthConfig.aws_repository: Optional[str]` (alias `awsRepository`)
**Scenario:** specs/registry-definition-v2/spec.md, "An AWS RegDef v2 names its repository"

- [ ] 1. Write the failing test `test_aws_regdef_with_repository_parses`: an `AuthConfig` with `provider: aws`,
  `authMethod: secret`, `awsRegion`, `credentialsId`, `awsRepository` validates through `parse_registry` and exposes
  `aws_repository`; today the `awsRepository` key is dropped because the schema forbids unknown keys.
- [ ] 2. Run `cd modules/envgene && python -m pytest envgenehelper/test_registry_models.py -k aws_regdef_with_repository`;
  expect FAIL: `aws_repository` is None (schema drops the unknown key).
- [ ] 3. Minimal code: add optional `aws_repository` to `AuthConfig` and the `awsRepository` property to the schema
  `AuthConfig` properties.
- [ ] 4. Run the one test; expect PASS; run `cd modules/envgene && python -m pytest`; no new failures.
- [ ] 5. Tick `2.1`; commit `feat: add optional awsRepository to RegDef v2`.

## Task 2.2: Add the GCP `gcpRepository` field to the model and schema

**Files:** modify `modules/envgene/envgenehelper/registry_models.py` (`AuthConfig`); modify `schemas/regdef-v2.schema.json`;
test `modules/envgene/envgenehelper/test_registry_models.py`
**Interfaces:** `AuthConfig.gcp_repository: Optional[str]` (alias `gcpRepository`)
**Scenario:** specs/registry-definition-v2/spec.md, "A GCP RegDef v2 names its coordinates"

- [ ] 1. Write the failing test `test_gcp_regdef_with_repository_parses`: a `gcp` `AuthConfig` with `gcpRepository`
  validates and exposes `gcp_repository`; today the key is dropped.
- [ ] 2. Run the one test; expect FAIL: `gcp_repository` is None.
- [ ] 3. Minimal code: add optional `gcp_repository` to `AuthConfig` and the `gcpRepository` schema property.
- [ ] 4. Run the one test; expect PASS; run all tests; no new failures.
- [ ] 5. Tick `2.2`; commit `feat: add optional gcpRepository to RegDef v2`.

## Task 2.3: Reject an AWS or GCP RegDef v2 that omits its repository before a download

Lands with the resolver step (Task 3.1), not as a schema `required` clause: making the fields required now is a BREAKING
sweep across schema, `regdefv2_adapter`, docs and samples that would break before the resolver even builds cloud
providers, and the rejection belongs where the repository is consumed.

- [ ] 1. When the resolver builds the AWS/GCP provider, reject a RegDef whose repository field is empty with a message
  naming the missing field, before any download. Covered in Task 3.1.

## Task 3: Resolution adapter over the common library

**Files:** create `modules/envgene/envgenehelper/artifact_resolver.py`; test
`modules/envgene/envgenehelper/test_artifact_resolver.py`
**Interfaces:** `ordered_repositories(maven_config) -> list[str]`; `build_provider(registry, app, env_creds) ->
ArtifactProvider` (lazy library import); `artifact_source_from(application, repository_key, resolved_url,
resolved_version) -> ArtifactSource` (maps the key to its `RepoType` via `get_repo_pointer`)
**Scenarios:** specs/maven-artifact-resolution/spec.md, provider selection, ordered repositories, resolved snapshot
reporting, parsed in-memory read.

- [ ] 3.2 Write `test_ordered_repositories_from_regdef` (pure, runs on any library version): the target_snapshot,
  target_staging, target_release, snapshot_group, release_group keys in that order, empty keys skipped. Run
  `python -m pytest envgenehelper/test_artifact_resolver.py -k ordered_repositories`; FAIL then minimal code then PASS.
- [ ] 3.3 Write `test_artifact_source_maps_repository_and_version` (pure, no library): given the C-8 result fields,
  `artifact_source_from` sets `repository.value` to the matched key, `repository.type` to the `RepoType` slot that key
  matches in `get_repos`, keeps `source_url` and `resolved_version`, and the SD/anonymous key maps through
   `get_repo_pointer`. FAIL then PASS. The wiring that reads these fields off a real `BulkDownloadResult` waits on C-8
   (tasks 1.4, 1.5).
- [ ] 3.1 Write `test_build_provider_selects_class_and_coordinates` with the library provider classes monkeypatched, so
  it runs on 2.0.14: a `nexus` RegDef yields the Nexus provider built with `registry_url` and the ordered
  `repositories`; an `aws` RegDef yields the AWS provider built with `domain=awsDomain` and `repository=awsRepository`,
  and rejects the RegDef with a named-field error when `awsRepository` is absent (the C-6 omission check lands here); a
  `gcp` RegDef similarly. Real provider construction against 2.1.1 is verified in CI.
- [ ] 3.4 Write `test_read_json_downloads_then_reads` with `provider.download_artifact` faked to write a file: the
  resolver downloads to a temp path and returns the parsed object; run the file then PASS.
- [ ] Run the whole `envgenehelper/test_artifact_resolver.py`, then the module suite; commit
  `feat: add envgenehelper artifact resolver over the common library`.

## Tasks 4-11 (ordered after the resolver; 5 and 7 also wait on C-8)

- Task 4, 6: point the Solution Descriptor and environment-template callers at the resolver (download and read only, no
  resolved-version / repository-type needed) and confirm those suites are unchanged; not gated by C-8.
- Task 5, 7: point the deployment-descriptor and SBOM callers at the resolver, keeping the repository type and resolved
  version they record; these read the C-8 fields, so they switch only after the pin carries them (tasks 1.4, 1.5).
- Task 8, 9: drop `artifact_searcher` from the build image, CI and BDD PYTHONPATH, add the `envgenehelper` dependency to
  the resolver's package, and delete `modules/artifact-searcher` once no caller imports it.
- Task 10, 11: run every affected suite on baseline and change, and update the module map, the flow note, and the
  glossary; run the docs-stage discrepancy check.

## Task 6: Environment template download through the resolver

Files: `modules/envgene/envgenehelper/artifact_resolver.py`, `modules/envgene/envgenehelper/test_artifact_resolver.py`,
`scripts/build_env/env_template/process_env_template.py`, `scripts/tests/env-template/test_env_template.py`.

1. Failing tests in `test_artifact_resolver.py`:
   - `_bulk_download_one` raises `ArtifactNotFoundError` on `NOT_FOUND` and a plain `ValueError` on `FAILED` (C-10);
   - `resolve_in_repository` with a Nexus URL `.../repository/<name>` builds `NexusProvider(registry_url=".../repository",
     repositories=["<name>"])`, an Artifactory URL builds `ArtifactoryProvider(<base>, repositories=["<name>"])`, an AWS
     or GCP RegDef ignores the URL and uses its own provider, and the result carries `resolved_version` (C-9).
   Run: `cd modules/envgene && python -m pytest envgenehelper/test_artifact_resolver.py` -> red.
2. Implement `ArtifactNotFoundError` and `resolve_in_repository`. Same command -> green.
3. Rewrite `scripts/tests/env-template/test_env_template.py` to the outcome, mocking HTTP with `responses` (the library
   uses `requests`): the five existing cases (new logic with a DD with and without `maven_repository`, new logic ZIP only,
   `registry.yml` with a DD and ZIP only) assert the returned resolved version, the ZIP URL downloaded and the unpacked
   template; plus a DD lookup that fails (`FAILED`) fails the step. Run:
   `PYTHONPATH=".:./scripts" python -m pytest scripts/tests/env-template` -> red against the old code.
4. Point `process_env_template.py` at the resolver (both logics), drop `artifact_searcher` and `asyncio` from it. Same
   command -> green; `scripts/tests` has no new failure against the baseline.
