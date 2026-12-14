# Design

## Work map

| Requirement / scenario | File or function | Status | Evidence |
| --- | --- | --- | --- |
| Resolve an artifact to a download URL (release, snapshot, content-path then search) | `envgenehelper` artifact resolver (new) | new-in-repo | callers today: `scripts/sd/process_sd.py:212`, `scripts/effective_set/dd_downloading.py:29` call `artifact.check_artifact_async` |
| Ordered repository set, first match, failing repository skipped | resolver repository list (new) | new-in-repo | behavior to reproduce: `modules/artifact-searcher/artifact_searcher/artifact.py:308` `get_repos` |
| Download a known artifact by full URL | resolver download-by-URL (new) | new-in-repo | `scripts/effective_set/dd_downloading.py:95` `download_all_async` |
| Parsed content read from the downloaded file | resolver in-memory wrapper (new) | new-in-repo | `scripts/sd/process_sd.py:215` `artifact.download_json_content` |
| Report matched repository and resolved snapshot version | resolver result + consumers | new-in-repo + tracked | consumers read them: `scripts/effective_set/generate_sboms.py:30` (`resolved_version`), `modules/sbom_generator/sbom_generator/generate_bom.py:397` and `scripts/effective_set/dd_downloading.py:88` (`repository`) |
| Build the provider: self-hosted detection | resolver provider factory (new) | new-in-repo | today's heuristic `artifact.py:45` `convert_nexus_repo_url_to_index_view` + `registry_models.py:45` `is_nexus` |
| Build the provider: AWS/GCP from RegDef fields | resolver provider factory (new) | new-in-repo | `envgenehelper/registry_auth.py` today returns headers, not a provider |
| Self-hosted registry-kind detection in the library | `qubership-pipelines-common-library` | not-in-repo | owned by the library repo; tracked as a prerequisite (task 1.1) |
| AWS/GCP provider build from explicit coordinates | `qubership-pipelines-common-library` | not-in-repo | owned by the library repo; tracked as a prerequisite (task 1.2) |
| AWS/GCP repository fields in RegDef v2 | `envgenehelper/registry_models.py`, `schemas/regdef-v2.schema.json` | tracked | `registry_models.py:140` `AuthConfig`, `schemas/regdef-v2.schema.json` |
| Pipeline steps call the resolver | `scripts/sd/process_sd.py`, `scripts/effective_set/dd_downloading.py`, `scripts/build_env/env_template/process_env_template.py` | tracked | all import `artifact_searcher.artifact` today |
| Remove the module and its build wiring | `modules/artifact-searcher`, `build_envgene/build/Dockerfile`, `build_envgene/build/requirements.txt`, `.github/actions/run-tests/action.yml`, `cucumber_tests/framework/workspace.py` | tracked | each names `artifact_searcher` today |

The two `not-in-repo` rows belong to the `qubership-pipelines-common-library` sibling repository and are scoped there as
a release prerequisite (tasks 1.1 and 1.2), not as EnvGene code. The EnvGene side is coded against the library API those
releases expose.

## Approaches

- **A. One envgenehelper resolver over the common library, provider built from RegDef v2, self-hosted kind detected by
  the library (recommended).** EnvGene drops its own fan-out and auth-header download and calls the library
  `ArtifactFinder` for every registry. The RegDef `target_*` and group keys become the provider's ordered repository
  list. The two library additions (registry-kind detection, AWS/GCP provider from explicit coordinates) are taken as a
  pinned release, and the cloud coordinates come from new RegDef v2 fields. Trade-off: the change depends on a library
  release and on a RegDef v2 schema addition, so it is wider than a pure call-site swap.
- **B. Keep EnvGene's own cloud path, move only Nexus/Artifactory.** Rejected by the developer: leaves two resolution
  mechanisms and does not fully retire `artifact_searcher`.
- **C. Derive the AWS/GCP repository by parsing the registry domain.** Rejected by the developer: a silent wrong-repo
  risk on non-standard registry paths.
- **D. Request library detection of RegDef v1 vs v2.** Rejected: the library has no notion of a RegDef; v1/v2 detection
  is EnvGene's `parse_registry` and stays there. Only the Nexus-vs-Artifactory choice moves to the library.

## Decision

Approach A, chosen by krma0821 in chat. Self-hosted provider kind is detected by a library helper rather than EnvGene's
`is_nexus` heuristic. AWS and GCP provider coordinates come from RegDef v2 fields added in this change (AWS repository,
GCP repository; GCP project and region already exist). Parsed in-memory content is served by downloading to a file and
reading it back. The legacy Nexus browse-view fallback is dropped and only documented.

This decision widens the scope beyond the first proposal (RegDef v2 schema addition and a library release dependency),
so the change returns to the propose gate with the proposal, specs, and tasks updated.

## Contracts

- C-1 | consumes | the pinned `qubership-pipelines-common-library` `ArtifactFinder`, `ArtifactRequest`,
  `MultiArtifactProvider`, and `BulkDownloadReport` APIs as released in 2.1.1.
- C-2 | consumes (external, blocking) | a later library release that detects the self-hosted registry kind from a
  registry URL and builds the AWS/GCP provider from explicit coordinates. EnvGene resolution that needs them cannot merge
  before that release; the resolver codes to this interface.
- C-3 | provides | `envgenehelper` resolver: resolve an `Application`, version, and extension to a download URL;
  download by a known URL to a target path; and read a URL as parsed JSON by way of a temporary file.
- C-4 | provides | a resolution result that keeps the `ArtifactSource` fields the consumers read: `source_url`, the
  matched `repository` with its `RepoType`, and `resolved_version`.
- C-5 | provides | the ordered repository list built from the RegDef `target_snapshot`, `target_staging`,
  `target_release`, `snapshot_group`, `release_group` keys, empty-key skipped for cloud providers.
- C-6 | modifies | the RegDef v2 model and `regdef-v2.schema.json`: `AuthConfig` gains `awsRepository` and
  `gcpRepository`; an AWS or GCP RegDef v2 that omits its repository is rejected before any download.
- C-7 | preserves | the consumers `scripts/effective_set/generate_sboms.py`, `modules/sbom_generator`, and
  `scripts/effective_set/dd_downloading.py` keep reading the same repository and resolved-version values.

## Order and dependencies

The library additions (C-2) merge first and are pinned. The RegDef v2 schema and model change (C-6) lands before the
resolver builds cloud providers (C-3). Callers switch only after the resolver is green. `modules/artifact-searcher` is
deleted last, once no caller imports it.

## Constraints

- Pin a common library version that carries C-2 before the cloud and self-hosted-detection paths are enabled.
- Keep the `ArtifactSource` result shape so the SBOM generator and the chart download need no change of their own.
- The library reads `maven-metadata.xml` for a snapshot and, on a metadata error inside one self-hosted provider, fails
  that provider rather than warning and continuing; match this and confirm no regression in implement.
- No Maven classifier support; the common library model has none and EnvGene passes none today.
- The legacy Nexus browse-view (index-view) fallback is not supported by the library; document the behavior loss.
- Add the `envgenehelper` dependency the resolver needs and drop the stale `artifact_searcher` dependency from the
  packages that carried it.
- Surgical: no reformat of the touched files; no comments in new code or tests.

## Out of scope

- Maven classifier support.
- Resolving across several registries with different base URLs in one request; one `Application` carries one `Registry`,
  so `MultiArtifactProvider` is used only if a single registry needs it.
- Non-Maven artifact kinds (docker, go, npm, raw, helm), which do not go through this resolver.
- A migration tool for existing AWS and GCP RegDef v2 files that lack the new fields.

## Open questions

- The exact common library version that carries C-2, to pin. Resolved when the library releases it; it does not change
  the specs.
- Whether the snapshot metadata error difference needs an EnvGene-side retry to match today's warning-and-continue.
  Checked in implement against the real registries; a needed change there stays in the resolver, not the specs.
