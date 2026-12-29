# Artifact resolution

- [Artifact resolution](#artifact-resolution)
  - [Version forms](#version-forms)
  - [Processing](#processing)
    - [Retries](#retries)
    - [Parallel downloads](#parallel-downloads)
    - [Traditional registries](#traditional-registries)
    - [Public cloud registries](#public-cloud-registries)

EnvGene resolves and downloads Maven artifacts in two flows:

1. Download an environment template.
2. Download an application artifact.

Both begin the same way. Each resolves and downloads a Deployment Descriptor (DD), then fetches the payload.
This document covers the shared DD-resolution logic.

The DD is a JSON artifact addressed by the artifact coordinates (`groupId:artifactId:version`). The
coordinates and registry endpoint and credentials come from objects that differ by flow:

1. [Artifact Definition](/docs/features/app-reg-defs.md) for the environment template
2. [Application Definition](/docs/features/app-reg-defs.md) and [Registry Definition](/docs/features/app-reg-defs.md)
   for the application artifact

## Version forms

The `version` in the coordinates takes one of four forms:

- **Non-unique snapshot version.** Ends with `-SNAPSHOT`. It denotes the latest snapshot build, not a specific
  one. For example: `1.0.0-SNAPSHOT`.

- **Unique snapshot version.** A build published under its timestamped name `<base>-<timestamp>-<buildNumber>`,
  matching `^(.*)-\d{8}\.\d{6}-\d+$`. It names one exact build. For example: `1.0.0-20260720.122600-1`.

- **Version with a wildcard.** Contains `*`, which matches any characters. It denotes the newest version that
  matches the whole pattern. For example: `1.0.0-*` matches `1.0.0-20261216094059` but not
  `release-26.3-1.0.0-20261216094059`, and `release-26.3-1.0.0-*` matches the latter. Only Nexus and Artifactory
  registries resolve it.

- **Release version.** Any version that is none of the above. It names one exact released artifact. For
  example: `1.0.0`.

These forms classify the version string, not the artifact behind it. The unique snapshot form is ambiguous:
the same string can name a snapshot build or a promoted release that kept the timestamped name. Resolution
therefore treats it as both.

## Processing

EnvGene resolves artifacts through `qubership-pipelines-common-library`. It searches the selected repositories
as one ordered set, and the first repository that holds the DD wins. A repository that answers with an error is
skipped, and the next repository answers the request. Each repository that does not hold the DD is logged with its
HTTP status. If no repository holds the DD, resolution fails and names the `application:version`.

In each repository EnvGene first requests the content path of the artifact directly. When no content path holds it,
EnvGene queries the search API of a traditional registry. A public cloud registry is read through its Maven endpoint,
which has no search API, so there the artifact is not found.

The registry provider selects the repository model, traditional or public cloud. Registry Definition v2
declares the provider. Registry Definition v1 has no provider and uses the traditional model, unless Cloud
`e2eParameters` set `MAVEN_PROVIDER` to `aws` or `gcp`. Then EnvGene uses that provider's model for the pipeline run.
The model sets which repositories are searched.

### Retries

EnvGene repeats a registry request that fails with a transient error: a connection error, a timeout, or HTTP 408,
500, 502, 503, or 504. HTTP 429 is repeated only when the response has a `Retry-After` header. Any other response is
final, so a repository that does not hold the artifact (HTTP 404) adds no delay. A connection that breaks while the
file body is being transferred is not retried.

`artifact_download.max_retries` in [`config.yml`](/docs/envgene-configs.md#configyml) sets the number of retries for
one request. The default is 3, and 0 disables retries. The
[`ARTIFACT_DOWNLOAD_MAX_RETRIES`](/docs/instance-pipeline-parameters.md#artifact_download_max_retries) CI/CD variable
overrides it for one run.

The first retry is immediate. The delay before each next retry is
`retry_backoff_scale * min(retry_backoff_max, retry_backoff_factor * 2^(N-1) + random(0, retry_backoff_jitter))`
seconds, where `N` is the number of the retry. Each parameter is set in `artifact_download` and has a CI/CD variable that overrides it for one
run:

| Parameter | Default | CI/CD variable |
| --- | --- | --- |
| `retry_backoff_factor` | 0.5 | [`ARTIFACT_DOWNLOAD_RETRY_BACKOFF_FACTOR`](/docs/instance-pipeline-parameters.md#artifact_download_retry_backoff_factor) |
| `retry_backoff_max` | 8 | [`ARTIFACT_DOWNLOAD_RETRY_BACKOFF_MAX`](/docs/instance-pipeline-parameters.md#artifact_download_retry_backoff_max) |
| `retry_backoff_jitter` | 0.5 | [`ARTIFACT_DOWNLOAD_RETRY_BACKOFF_JITTER`](/docs/instance-pipeline-parameters.md#artifact_download_retry_backoff_jitter) |
| `retry_backoff_scale` | 1 | [`ARTIFACT_DOWNLOAD_RETRY_BACKOFF_SCALE`](/docs/instance-pipeline-parameters.md#artifact_download_retry_backoff_scale) |

With the defaults, the delays are about 1, 2, 4, and 8 seconds: a request that keeps failing with an error response
takes about 3 seconds longer with 3 retries and about 16 seconds longer with 5. A `Retry-After` header in the response
replaces the delay.

`artifact_download.request_timeout` sets how long one attempt waits for a connection or for the next data, in seconds.
The default is 30. The
[`ARTIFACT_DOWNLOAD_REQUEST_TIMEOUT`](/docs/instance-pipeline-parameters.md#artifact_download_request_timeout) CI/CD
variable overrides it for one run.

When the retries are exhausted during the search, the repository is skipped as described above. When they are
exhausted during the download of a found artifact, the download fails.

### Parallel downloads

EnvGene downloads the DDs and the charts of applications in parallel. `artifact_download.max_connections` in
[`config.yml`](/docs/envgene-configs.md#configyml) sets how many of them are downloaded at once, across all
registries. The default is 3. The
[`TCP_CONNECTION_LIMIT`](/docs/instance-pipeline-parameters.md#tcp_connection_limit) CI/CD variable overrides it for
one run. The files are small, so a higher value can make the run slower: each connection takes time to open.

Solution Descriptors and environment templates are downloaded one at a time, and this setting does not affect them.

### Traditional registries

Nexus and Artifactory. `repositoryDomainName` is a base URL, and `mavenConfig` names the candidate
repositories: `targetSnapshot`, `targetStaging`, `targetRelease`, `snapshotGroup`, and `releaseGroup`. Every
version form is searched across all of them. The version form sets the folder to request:

- **Non-unique snapshot version.** The folder is `<version>` (ending in `-SNAPSHOT`). EnvGene reads that
  folder's `maven-metadata.xml` to resolve `-SNAPSHOT` to the latest build and requests it.
- **Unique snapshot version.** EnvGene tries both folders, each requested directly: `<base>-SNAPSHOT` (the
  `-<timestamp>-<buildNumber>` suffix replaced with `-SNAPSHOT`) and `<version>`.
- **Release version.** The folder is `<version>`, requested directly.

For a Nexus registry, a request that misses the content path is repeated through the Nexus browse view
(`/service/rest/repository/browse/`) before the search API is used.

A version with a wildcard has no content path. EnvGene resolves it through the search API alone: Artifactory
`/api/search/gavc` or Nexus `/service/rest/v1/search/assets`. The registry narrows the versions by the pattern, then
every version is matched against the whole pattern, and the newest match is downloaded. Nexus narrows the versions only
by a trailing `*` with at least three characters before it. Otherwise it returns every version of the artifact and the
match is slower. The search covers every repository of the registry, not only those `mavenConfig` names, so the newest
match can come from another repository.

### Public cloud registries

AWS, GCP, and Azure. When `mavenConfig` names target or group repositories, EnvGene requests the content path
under `repositoryDomainName/<repository>` for each of them in order. When it names none, `repositoryDomainName`
addresses one repository that holds every artifact, with no snapshot, staging, release, or group separation. An
Azure registry resolves only with `authMethod: anonymous`, without a token, and only when `mavenConfig` names at
least one repository. Azure OAuth2 is not implemented and fails artifact resolution. The version form sets the
folder to request:

- **Non-unique snapshot version.** The folder is `<version>` (ending in `-SNAPSHOT`). EnvGene reads that
  folder's `maven-metadata.xml` to resolve `-SNAPSHOT` to the latest build and requests it.
- **Unique snapshot version.** EnvGene tries both folders, each requested directly: `<base>-SNAPSHOT` (the
  `-<timestamp>-<buildNumber>` suffix replaced with `-SNAPSHOT`) and `<version>`.
- **Release version.** The folder is `<version>`, requested directly.

A version with a wildcard is not supported: the Maven endpoint has no search API, and the request fails with an
error that names the artifact.

For step-by-step instructions on configuring AWS CodeArtifact and GCP Artifact Registry, see
[Configure cloud artifact registries](/docs/how-to/configure-cloud-artifact-registries.md).
