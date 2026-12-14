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
  version resolves to its latest build, an exact hit on a repository's content path is preferred and the registry
  search API is the fallback, and a request that several registries can serve is answered by the first registry that
  has it without one failing registry breaking the search.
- A Solution Descriptor or Application Definition that the pipeline reads as parsed content is fetched to a local file
  and read from it, because the common library downloads to a file rather than to memory. The parsed content the
  pipeline receives is unchanged. Resolution also reports the repository key and the resolved snapshot version a request
  matched, because the SBOM generator and the deployment-descriptor chart download read them.
- RegDef v2 gains the cloud repository fields the common library provider needs: an AWS `awsRepository`, and the GCP
  project, region, and repository. **BREAKING** for existing RegDef v2 files that omit them; they must be completed so
  the AWS and GCP provider can be built from the RegDef.
- EnvGene depends on two additions in the common pipeline library: detect the self-hosted registry kind (Nexus or
  Artifactory) from the registry URL, and build the AWS and GCP provider from the RegDef fields. The cloud and
  self-hosted resolution here is gated on those library additions being released.
- The `artifact_searcher` module is removed from the source tree, the build image, the CI test action, and the BDD
  workspace once no caller resolves through it. **BREAKING** for any external consumer that imported
  `artifact_searcher` directly. Within EnvGene all callers are migrated in this change.

## Capabilities

### New Capabilities

- `maven-artifact-resolution`: how EnvGene resolves an application artifact to a download URL and fetches it from the
  configured registries, through the common pipeline library.
- `registry-definition-v2`: the Registry Definition v2 fields that let EnvGene build a download provider, including the
  AWS and GCP repository fields added by this change.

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
- Schema: `schemas/regdef-v2.schema.json` and the RegDef v2 model gain the AWS and GCP repository fields. Existing
  RegDef v2 files that resolve AWS or GCP artifacts must be completed with them.
- External: the swap depends on a coming `qubership-pipelines-common-library` release that detects the self-hosted
  registry kind and builds the AWS/GCP provider from the RegDef fields.
