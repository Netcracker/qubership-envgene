# Proposal

## Why

EnvGene resolves and downloads Maven artifacts (Solution Descriptors, Application Definitions, deployment
descriptors, environment templates, SBOM inputs) through its own `artifact_searcher` library, while the shared
`qubership-pipelines-common-library` now ships an equivalent `ArtifactFinder` that the rest of the pipelines use.
Running two resolvers means EnvGene carries its own multi-repository fan-out, snapshot resolution, and per-cloud auth
that the common library already maintains, and the two drift. The common library 2.1.1 gained ordered multi-provider
search, parallel bulk download, direct URL resolution with a search fallback, and retries, so the last gaps that
blocked the swap are closed and the resolver can be unified.

## What Changes

- Artifact resolution and download for the Solution Descriptor, the Effective Set deployment descriptors, the
  environment template, and the SBOM inputs move from the `artifact_searcher` resolver to the common library
  `ArtifactFinder`. The resolved coordinates, the download URL, and the per-registry authentication are produced by the
  common library. The pipeline steps that consume them keep the same inputs and the same outputs.
- Resolution keeps its current observable behaviour: an exact release version resolves directly, a `-SNAPSHOT`
  version resolves to its latest build, an exact hit on a repository's content path is preferred and the search API
  of a Nexus or Artifactory registry is the fallback, and a request that several registries can serve is answered by
  the first registry that has it without one failing registry breaking the search.
- A Solution Descriptor or Application Definition that the pipeline reads as parsed content is fetched to a local file
  and read from it, because the common library downloads to a file rather than to memory. The parsed content the
  pipeline receives is unchanged. Resolution also reports the repository key and the resolved snapshot version a request
  matched, because the SBOM generator and the deployment-descriptor chart download read them.
- The self-hosted provider kind comes from the RegDef v2 `provider` field, and for a RegDef v1 from the existing
  `MavenConfig.is_nexus` status probe of the registry URL. AWS and GCP resolve as before, through their Maven
  endpoint: under the RegDef `repositoryDomainName` and its target repositories, with the cloud access token sent as a
  bearer token and no search API, so a miss there is not found.
- The RegDef v2 and Artifact Definition v2 schemas require `awsRegion` and `awsDomain` with `provider: aws` and
  `authMethod: secret`: the CodeArtifact token request needs both, and a file without them passed the schema and
  failed at the token request. **BREAKING** only for such a file, which never resolved an artifact. The documented
  and tested AWS configurations already set both, and the RegDef v2 adapter already requires `PUB_REG_DOMAIN`.
- The `artifact_searcher` module is removed from the source tree, the build image, the CI test action, and the BDD
  workspace once no caller resolves through it. **BREAKING** for any external consumer that imported
  `artifact_searcher` directly. Within EnvGene all callers are migrated in this change.

## Capabilities

### New Capabilities

- `maven-artifact-resolution`: how EnvGene resolves an application artifact to a download URL and fetches it from the
  configured registries, through the common pipeline library.

### Modified Capabilities

<!-- No capability under openspec/specs/ governs artifact resolution today, so there is no modified capability. -->

## Impact

- Pipeline steps: Solution Descriptor processing, Effective Set deployment-descriptor download, environment template
  download, and SBOM generation.
- Objects: Registry Definitions (v1 and v2), Application Definitions, deployment descriptors, Solution Descriptors, and
  environment templates that are downloaded during the pipeline.
- Build and CI: the build image install step, the CI run-tests action, and the BDD workspace PYTHONPATH stop installing
  and importing `artifact_searcher`.
- Docs: the module map and the instance-pipeline flow note drop the `artifact-searcher` module and name the common
  library as the resolver.
- External: the matched repository and resolved version ship on the result in 2.1.2. One library addition is needed
  so AWS and GCP keep their logic: `MavenHttpProvider`, a Maven repository over HTTP read by the Maven layout with a
  bearer token and no search API. It is authored in the library fork and waits for a library release before merge.
