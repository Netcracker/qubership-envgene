# Spec Delta

## Purpose

Defines how EnvGene resolves an application artifact to a download URL and fetches it during the pipeline, from the
Registry Definition and Application Definition of the target, across Nexus, Artifactory, AWS, and GCP registries,
through the common pipeline library rather than the removed `artifact_searcher` module. An Azure registry resolves
only with anonymous access and a repository set; Azure OAuth2 is not implemented.

## ADDED Requirements

### Requirement: Resolve an artifact to a download URL from the configured registry

When the pipeline needs an artifact for an `application:version`, EnvGene SHALL resolve it to a download URL using the
registry of the artifact's Application Definition, and SHALL resolve a `-SNAPSHOT` version to its latest published
build.

#### Scenario: An exact release version resolves to its download URL

- **WHEN** the pipeline resolves a deployment descriptor for a non-snapshot `application:version` whose artifact is
  present in the artifact's configured registry
- **THEN** resolution returns one download URL for that exact version and extension, and the pipeline downloads the
  descriptor from it

#### Scenario: A snapshot version resolves to its latest build

- **WHEN** the pipeline resolves an artifact whose version ends in `-SNAPSHOT` and the registry holds several timestamped
  builds of that snapshot
- **THEN** resolution returns the download URL of the latest build of that snapshot, not the literal `-SNAPSHOT` path

#### Scenario: A registry content path hit is preferred and the search API is the fallback

- **WHEN** the pipeline resolves from a Nexus or Artifactory registry an artifact whose coordinates match a configured
  repository content path, and separately an artifact whose coordinates are only discoverable through the registry
  search API
- **THEN** the first resolves from the content path directly and the second resolves through the search API, and both
  return a usable download URL

#### Scenario: A version with a wildcard resolves to the newest match on Nexus and Artifactory

- **WHEN** the pipeline resolves from a Nexus or Artifactory registry an artifact whose version contains `*`, such as
  `1.0.0-*` or `release-26.3-1.0.0-*`
- **THEN** resolution queries the registry search API and downloads the newest version that matches the whole pattern,
  so `1.0.0-*` does not match `release-26.3-1.0.0-20261216094059`

#### Scenario: A version with a wildcard fails on a public cloud registry

- **WHEN** the pipeline resolves from an AWS or GCP registry an artifact whose version contains `*`
- **THEN** resolution fails with an error naming the `application:version`, and no request reaches the registry

#### Scenario: A public cloud registry miss is not found without a search

- **WHEN** the pipeline resolves from an AWS or GCP registry an artifact that no content path holds
- **THEN** resolution fails as not found, naming the `application:version`, and no registry search API is called

### Requirement: Search several registries as one ordered set

When an artifact's registry resolves through more than one repository, EnvGene SHALL return the first repository that
has the artifact and SHALL let the remaining repositories resolve the request when one repository fails, so that a
single failing repository does not fail the request.

#### Scenario: The artifact is in a later repository of the ordered set

- **WHEN** the pipeline resolves an artifact against an ordered set of repositories where the first repository does not
  hold it and a later repository does
- **THEN** resolution returns the download URL from the first repository that holds the artifact

#### Scenario: One repository fails to answer and another resolves the artifact

- **WHEN** the pipeline resolves an artifact against an ordered set of repositories where one repository returns an
  error and another repository holds the artifact
- **THEN** resolution returns the download URL from the repository that holds the artifact and does not fail because of
  the repository that errored

#### Scenario: No repository holds the artifact

- **WHEN** the pipeline resolves an artifact that none of the configured repositories holds or can reach
- **THEN** resolution logs the reason for each repository at the default log level, reports the artifact as not found,
  and the pipeline fails that artifact with a message naming the `application:version`

### Requirement: Download a known artifact by its full URL

When a deployment descriptor already carries a full artifact URL, EnvGene SHALL download that URL directly without
re-resolving it through a search.

#### Scenario: A deployment descriptor carries a ready download URL

- **WHEN** the pipeline downloads an application artifact whose descriptor carries a complete download URL
- **THEN** EnvGene downloads that URL to the target location and does not run a registry search for it

### Requirement: Provide parsed content read from the downloaded file

When the pipeline consumes a Solution Descriptor or an Application Definition as parsed content, EnvGene SHALL fetch it
to a local file and read the parsed content back, so the parsed object the pipeline receives is the same as with the
previous resolver.

#### Scenario: An Application Definition is read as parsed content

- **WHEN** the pipeline resolves an Application Definition that it parses in memory
- **THEN** EnvGene downloads the definition to a local file, reads it back, and hands the pipeline the parsed
  definition, and the Solution Descriptor processing output is unchanged

### Requirement: EnvGene resolves artifacts only through the common library

After the migration, EnvGene SHALL resolve and download artifacts through the common pipeline library and SHALL NOT
depend on the `artifact_searcher` module in its source, build image, CI test action, or BDD workspace.

#### Scenario: The pipeline runs without the artifact_searcher module present

- **WHEN** the pipeline or the BDD workspace builds and runs in an image and CI that no longer install
  `artifact_searcher`
- **THEN** Solution Descriptor processing, deployment-descriptor download, environment template download, and SBOM
  generation resolve and download their artifacts successfully, and no step imports `artifact_searcher`

### Requirement: Report the matched repository and the resolved snapshot version

When a resolution succeeds, EnvGene SHALL report which configured repository served the artifact and, for a snapshot,
the concrete resolved version, because the SBOM generator records the resolved version and the deployment-descriptor
chart download and SBOM record the repository.

#### Scenario: A resolved snapshot reports its version and repository

- **WHEN** the pipeline resolves a `-SNAPSHOT` artifact to a concrete build
- **THEN** the resolution result carries the concrete resolved version and the repository key that served it, and the
  SBOM generator records that resolved version in place of the `-SNAPSHOT` version

### Requirement: Build the download provider for the artifact's registry

EnvGene SHALL build the common library provider for the artifact's registry: the Nexus or Artifactory provider from
the RegDef v2 `provider` field, or for a RegDef v1 from the `MavenConfig.is_nexus` status probe; for an AWS, GCP or
anonymous Azure registry it SHALL resolve the Maven content URLs under `repositoryDomainName` and its target
repositories, with the cloud access token as a bearer token, as the `artifact_searcher` module did.

#### Scenario: A self-hosted registry selects its provider

- **WHEN** the pipeline resolves an artifact whose RegDef names a Nexus registry, and separately one whose RegDef names
  an Artifactory registry
- **THEN** EnvGene builds the Nexus provider for the first and the Artifactory provider for the second, as the RegDef
  names them

#### Scenario: A self-hosted registry with anonymous access needs no credentials

- **WHEN** the pipeline resolves an artifact whose RegDef v2 names a Nexus or Artifactory provider with
  `authMethod: anonymous`
- **THEN** EnvGene builds the provider without credentials and resolves the artifact through it

#### Scenario: A cloud registry resolves under its content URL with a bearer token

- **WHEN** the pipeline resolves an artifact whose RegDef v2 names an AWS or a GCP provider, and separately one whose
  RegDef v2 sets no target repositories
- **THEN** EnvGene obtains the cloud access token, sends it as a bearer token, and resolves the artifact under
  `repositoryDomainName` and each set target repository in order, or under `repositoryDomainName` itself when no target
  repository is set

#### Scenario: An anonymous Azure registry resolves without a token

- **WHEN** the pipeline resolves an artifact whose RegDef v2 names an Azure provider with `authMethod: anonymous` and a
  target repository, separately one with no repository set, and separately one with `authMethod: oauth2`
- **THEN** EnvGene resolves the first under `repositoryDomainName` and that repository without a token, reports the
  second as not found, and fails the third, because Azure OAuth2 is not implemented
