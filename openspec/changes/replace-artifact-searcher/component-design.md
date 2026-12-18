# Design

## Work map

| Requirement / scenario | File or function | Status | Evidence |
| --- | --- | --- | --- |
| Resolve an artifact to a download URL (release, snapshot, content-path then search) | `envgenehelper` artifact resolver (new) | new-in-repo | callers today: `scripts/sd/process_sd.py:212`, `scripts/effective_set/dd_downloading.py:29` call `artifact.check_artifact_async` |
| Ordered repository set, first match, failing repository skipped | resolver repository list (new) | new-in-repo | behavior to reproduce: `modules/artifact-searcher/artifact_searcher/artifact.py:308` `get_repos` |
| Download a known artifact by full URL | resolver download-by-URL (new) | new-in-repo | `scripts/effective_set/dd_downloading.py:95` `download_all_async` |
| Parsed content read from the downloaded file | resolver in-memory wrapper (new) | new-in-repo | `scripts/sd/process_sd.py:215` `artifact.download_json_content` |
| Report matched repository and resolved snapshot version | resolver result + consumers | new-in-repo + tracked | consumers read them: `scripts/effective_set/generate_sboms.py:30` (`resolved_version`), `modules/sbom_generator/sbom_generator/generate_bom.py:397` and `scripts/effective_set/dd_downloading.py:88` (`repository`) |
| Build the provider: select from RegDef v2 `provider` | resolver provider factory (new) | new-in-repo | `ArtifactFinder` takes a concrete provider; `providers/aws_code_artifact.py` and `providers/gcp_artifact_registry.py` take coordinates directly |
| Build the provider: AWS/GCP under the RegDef content URL with a bearer token | resolver provider factory (new) | new-in-repo | `envgenehelper/registry_auth.py` returns the same bearer header `artifact_searcher` sent |
| Pipeline steps call the resolver | `scripts/sd/process_sd.py`, `scripts/effective_set/dd_downloading.py`, `scripts/build_env/env_template/process_env_template.py` | tracked | all import `artifact_searcher.artifact` today |
| Remove the module and its build wiring | `modules/artifact-searcher`, `build_envgene/build/Dockerfile`, `build_envgene/build/requirements.txt`, `.github/actions/run-tests/action.yml`, `cucumber_tests/framework/workspace.py` | tracked | each names `artifact_searcher` today |

Provider construction for the self-hosted registries needs no library addition: `NexusProvider` and
`ArtifactoryProvider` take `registry_url`, `username`, `password` and `repositories`, and ordered-repository direct
resolution is built in. AWS and GCP keep the logic of `artifact_searcher`: it never used the library's cloud providers.
It took a cloud access token and resolved the Maven content URLs `repositoryDomainName` + target repository (or
`repositoryDomainName` alone) over HTTP with `Authorization: Bearer <token>`. The library Maven providers lacked two
things for that, a bearer token and a content base that is `registry_url` itself; both are added in the library fork
(C-11).

The matched repository and the resolved snapshot version (C-8) are on `BulkDownloadResult` from 2.1.2 for the Nexus and
Artifactory providers, which now serve every registry kind. They cannot be parsed back from `resolved_url` reliably: the
`registry_url` prefix varies, so the repository and version path segments are not unambiguously separable.

## Approaches

- **A. One envgenehelper resolver over the common library, provider selected from RegDef v2 (recommended).** EnvGene
  drops its own fan-out and auth-header download and calls the library `ArtifactFinder` for every registry. The RegDef
  `target_*` and group keys become the provider's ordered repository list. The provider class is chosen from the RegDef
  v2 `provider` field. AWS and GCP resolve as `artifact_searcher` did, under the RegDef content URL with the cloud
  bearer token (C-11). Trade-off: two small library additions (C-11), and the matched repository and resolved version
  come from the library result (C-8) instead of EnvGene parsing them from the URL.
- **A1. AWS and GCP through the library cloud providers, with new RegDef v2 `awsRepository` and `gcpRepository`
  fields.** First chosen, then dropped by the developer in review: it changed the cloud logic and made the fields
  required, a **BREAKING** change for existing RegDef v2 files.
- **B. Keep EnvGene's own cloud path, move only Nexus/Artifactory.** Rejected by the developer: leaves two resolution
  mechanisms and does not fully retire `artifact_searcher`.
- **C. Derive the AWS/GCP repository by parsing the registry domain.** Rejected by the developer: a silent wrong-repo
  risk on non-standard registry paths.
- **D. Request library detection of RegDef v1 vs v2.** Rejected: the library has no notion of a RegDef; v1/v2 detection
  is EnvGene's `parse_registry` and stays there. The Nexus-vs-Artifactory choice is EnvGene's too, read from the RegDef
  `provider` (for the few RegDef v1 self-hosted files without a provider field, EnvGene keeps its `is_nexus` check).

## Decision

Approach A, chosen by the developer in chat, amended in review (2026-12-15) to keep the `artifact_searcher` logic for
AWS and GCP. The Nexus or Artifactory class is selected from the RegDef v2 `provider` field; the legacy `is_nexus`
status probe stays for RegDef v1 files and for the `registry.yml` URL path, which carry no provider. AWS and GCP use the
library `MavenHttpProvider`, a client of their Maven endpoint by the Maven layout with no search API: `registry_url` is
`repositoryDomainName`, the repositories are the set target repositories, or `registry_url` itself when none is set, a
miss is not found, and the token comes from `envgenehelper/registry_auth.py`, the code `artifact_searcher` used. The
RegDef v2 model does not change. The schemas require `awsDomain` with AWS `secret` auth (C-6).
Parsed in-memory content is served by downloading to a file and reading it back. The matched repository and the
resolved snapshot version come from the library result (C-8), not from the URL.

### Environment template (Task 6)

Decided in implement, when the template download turned out to need a lookup the design had not settled (accepted by
the developer in chat):

- Both the deployment descriptor (`maven_repository`) and `configuration/registry.yml` name one repository by its full
  URL. The resolver resolves in that one repository by splitting the URL into a base and the repository name and building
  a provider with `repositories=[name]`; the library joins them back to the same content base (`.../repository/<name>`
  for Nexus, `<base>/<name>` for Artifactory). The provider class comes from the Application's RegDef; for an AWS or GCP
  RegDef the given URL itself is the content base, with the cloud bearer token, as `artifact_searcher` did. For
  `registry.yml`, which carries no provider, `MavenConfig.is_nexus` decides: the URL ends in `/repository/` and
  `<base>service/rest/v1/status` answers 200 selects Nexus, anything else, an unreachable status endpoint included,
  selects Artifactory.
- A deployment descriptor that is not resolved falls back to the template ZIP, as before: both `NOT_FOUND` and a
  registry that fails to answer (`FAILED`) are logged and lead to the ZIP lookup.
- The resolved snapshot version of the template comes from the library result (C-8), not from the URL.
- The deprecated `registry.yml` path is migrated to the resolver, not kept on `artifact_searcher`, so the module can be
  removed.

## Contracts

- C-1 | consumes | the pinned `qubership-pipelines-common-library` `ArtifactFinder`, `ArtifactRequest`,
  `NexusProvider`, `ArtifactoryProvider` and `BulkDownloadReport` APIs as released in 2.1.2, plus C-11.
- C-2 | provides | the resolver builds the concrete library provider from the RegDef: the Nexus or Artifactory class
  from the `provider` field, self-hosted credentials as basic user and password or none for `authMethod: anonymous`, and
  for AWS and GCP the Artifactory class over `repositoryDomainName` with the bearer token of
  `registry_auth.resolve_v2_auth_headers`, or no token for `authMethod: anonymous`. Azure takes the same path: with
  `authMethod: anonymous` it resolves without a token, and an Azure registry with no repository set is not found, as
  `artifact_searcher` did; Azure OAuth2 fails in `registry_auth` as before, on a missing `azureTenantId` or as not
  implemented.
- C-3 | provides | `envgenehelper` resolver: resolve an `Application`, version, and extension to a download URL;
  download it under an optional target file name (`target_name`); download by a known URL to a target path; and read a
  URL as parsed JSON by way of a temporary file.
- C-4 | provides | a resolution result that keeps the `ArtifactSource` fields the consumers read: `source_url`, the
  matched `repository` `Repo` (its `RepoType` slot and value), and `resolved_version`. `source_url` and `provider_name`
  come from `BulkDownloadResult`; the matched repository and resolved version come from C-8, not from parsing the URL. The
  matched repository key is mapped to its `RepoType` slot through `get_repo_pointer`.
- C-5 | provides | the ordered repository list built from the RegDef `target_snapshot`, `target_staging`,
  `target_release`, `snapshot_group`, `release_group` keys, empty keys skipped for every provider; a cloud registry with
  no key set resolves under `repositoryDomainName` itself, and its result names the repository `""`, as
  `artifact_searcher` did.
- C-6 | changes | the RegDef v2 model is unchanged. `regdef-v2.schema.json` and `artifact-definition-v2.schema.json`
  require `awsRegion` and `awsDomain` with `provider: aws` and `authMethod: secret`, because the CodeArtifact token
  request needs both; every documented and tested AWS configuration already sets them. **BREAKING** only for a file
  that already fails to get a token.
- C-7 | preserves | the consumers `scripts/effective_set/generate_sboms.py`, `modules/sbom_generator`, and
  `scripts/effective_set/dd_downloading.py` keep reading the same repository and resolved-version values.
- C-8 | consumes (external) | `BulkDownloadResult.repository` and `.resolved_version` of
  `qubership-pipelines-common-library` 2.1.2: the key of the repository, from the provider's ordered `repositories`,
  where the artifact matched, and the concrete build a `-SNAPSHOT` resolved to. The Nexus and Artifactory providers fill
  them, and they serve every registry kind here.
- C-9 | provides | resolve and download an artifact in one repository given by its full URL (`resolve_in_repository`),
  with the provider class from the Application's RegDef, or from `MavenConfig.is_nexus` when there is no RegDef; returns
  the resolved URL, the resolved version (C-8) and the local path. No `ArtifactSource`: the `registry.yml` path has no
  `Application`.
- C-10 | provides | a distinct `ArtifactNotFoundError` (a `ValueError`) raised when the library reports `NOT_FOUND` or
  a search returns no URL, so a caller can tell a missing artifact from a registry error; `FAILED` stays a plain error.
  The template deployment descriptor lookup catches both and falls back to the ZIP.
- C-11 | consumes (external) | additions to the library, on the fork branch `feat/maven-url-token-and-direct-base`
  (commits `5531b39` to `8b9803c`, from 2.1.2): `MavenHttpProvider`, a Maven repository over HTTP resolved by the Maven
  layout alone - repositories under `registry_url`, or `registry_url` itself when none is given, no search API, so a
  miss is an empty result, basic auth or a `token` sent as `Authorization: Bearer <token>` through the session auth, so
  `.netrc` does not replace it; the Artifactory and Nexus search URL built from the server root, so a trailing slash or
  a Nexus `/repository` no longer breaks it; and a DEBUG trace of every provider HTTP request and response on the logger
  `qubership_pipelines_common_library.http`, secret headers masked and URL user info and queries dropped, as
  `artifact_searcher` traced; and a miss at a direct URL logged with its HTTP status, at INFO for 404 and 410 and at
  WARNING for any other status, as `artifact_searcher` logged each repository; and `first_match`, which stops the direct
  resolution at the first repository that holds the artifact, off by default and set by EnvGene on its own calls, so the
  resolution of a provider that is not asked for it does not change; and `provider` on `ArtifactRequest`, which routes a
  request of a bulk run to its own provider, so one bulk call serves several registries, each through the provider and
  the connection pool of its registry. `envgene_shared` routes that logger to the `envgene`
  handlers and level.

## Order and dependencies

The resolver, its callers and the consumers run on a temporary pin to the library fork commit `8b9803c`, which is
2.1.2 plus C-11. The pin is marked TEMP in the four declarations (`build_envgene/build/requirements.txt` and the
`modules/envgene`, `modules/dpg` and `modules/external-cred-provision` `pyproject.toml` files), it never reaches
`main`, and task 1.5 replaces it with a library release that carries C-11 before merge. `modules/artifact-searcher` is
deleted last, once no caller imports it.

## Constraints

- Use the pinned `qubership-pipelines-common-library` (the temporary fork pin, then the C-11 release); the resolver
  imports the library lazily so `envgenehelper` stays importable where an older version (2.0.14 in some dev envs) lacks
  the 2.1.2 symbols.
- Keep the `ArtifactSource` result shape. The consumers change only where review asked: the deployment descriptor is
  saved as `dd.json`, the not-found errors name the `application:version`, and a snapshot without a resolved version
  keeps its requested version with a warning.
- The library reads `maven-metadata.xml` for a snapshot; on a metadata error in one repository it logs a warning, tries
  the literal `-SNAPSHOT` path and goes on with the other repositories, as `artifact_searcher` did
  (`MavenDirectResolver._resolve_snapshot_value`).
- No Maven classifier support; the common library model has none and EnvGene passes none today.
- The Nexus provider keeps a browse-view URL fallback inside direct resolution, so the legacy index-view lookup is not
  lost; no behavior loss to document.
- Add the `envgenehelper` dependency the resolver needs and drop the stale `artifact_searcher` dependency from the
  packages that carried it.
- Do not parse the resolved version or the matched repository out of `resolved_url`; take them from C-8.
- An AWS or GCP lookup that misses every content URL goes on to the Artifactory search API, which a cloud registry does
  not have, so it ends as a registry error rather than not found; accepted by the developer, the template falls back to
  the ZIP either way.
- Surgical: no reformat of the touched files; no comments in new code or tests.

## Out of scope

- Maven classifier support.
- Resolving across several registries with different base URLs in one request; one `Application` carries one `Registry`,
  so `MultiArtifactProvider` is used only if a single registry needs it.
- Non-Maven artifact kinds (docker, go, npm, raw, helm), which do not go through this resolver.

## Open questions

- The library release that carries C-11, to replace the fork pin (task 1.5).
