# `regdefv2_adapter`

- [`regdefv2_adapter`](#regdefv2_adapter)
  - [Description](#description)
  - [Overview](#overview)
  - [Input parameters](#input-parameters)
  - [Processing flow](#processing-flow)
  - [Parameter mapping](#parameter-mapping)
  - [Parameter file](#parameter-file)
  - [Result](#result)
  - [Error handling](#error-handling)
  - [Limitations](#limitations)
  - [Related documentation](#related-documentation)

## Description

The `regdefv2_adapter` step gives EnvGene's artifact downloaders registry authentication for public cloud
and non-public registries. The **registry auth parameters** are the flat `PUB_REG_*`, `NON_PUB_REG_*`, and
`MAVEN_PROVIDER` values the DevOps toolset already uses for registry access.
Requiring operators to also author a RegDef v2 `authConfig` for EnvGene would make them enter the same auth
twice, so this step synthesizes that auth from those parameters instead. Its outputs are transient and are
not committed. It is a transitional step, removed once operators author RegDef v2 directly and the registry
auth parameters are retired.

EnvGene has two artifact download paths with different auth models, so the step feeds each in the form its
library consumes:

- The artifact resolver path (`envgene.instance.artifact_resolver`: Solution Descriptor in `process_sd`, application in
  `get_sboms`) already consumes a RegDef v2 `authConfig`.
- The dpg path (`generate_deployment_plan`) reads registry auth parameters.

The decision behind this step is recorded in
[ADR-0001](/docs/adr/0001-adapt-registry-auth-from-e2e-parameters.md). The step is defined in the Instance
pipeline flow as [`1.11 regdefv2_adapter`](/docs/technical-design/instance-pipeline/flow.md).

## Overview

```mermaid
flowchart TD
    e2e["PUB_REG_* / NON_PUB_REG_*"]
    regv1["RegDefs v1"]
    creds["decrypted credentials"]

    adapter[["regdefv2_adapter"]]

    e2e --> adapter
    regv1 --> adapter
    creds --> adapter

    file["pubreg_params.yaml"]
    regv2["RegDef v2"]
    cred2["created credential"]

    adapter --> file
    adapter --> regv2
    adapter --> cred2

    dpg[["run_generate_deployment_plan"]]
    as[["artifact resolver<br/>process_sd, get_sboms"]]

    file --> dpg
    regv2 --> as
    cred2 --> as
```

## Input parameters

| Parameter                | Source                | Required    | Default | Values / format                       | Effect                                                   |
|--------------------------|-----------------------|-------------|---------|---------------------------------------|----------------------------------------------------------|
| registry auth parameters | Cloud `e2eParameters` | Conditional | None    | see [Parameter file](#parameter-file) | Provider-specific auth values the step resolves and maps |
| `credentials.yml`        | Instance repository   | Conditional | None    | decrypted at pipeline start           | Source of the registry secret                            |

`credentials.yml` is `environments/<cluster-name>/<env-name>/Credentials/credentials.yml`. It is required only when a
registry auth parameter holds a credential macro, for example `${creds.get('<id>').password}`.

The step sets `LOCAL_PUBREG_FILE` itself to the transient path where it writes the parameter file for dpg
(see [Result](#result)). It does not read a preset value.

## Processing flow

1. **Decide whether to run**

   - `PIPELINE_TYPE: GITLAB_DEPLOY` and (`OPERATION_TYPE: DEPLOY` or `OPERATION_TYPE: CLEAN` or
     (`OPERATION_TYPE: BGD` and `BGD_OPERATION: warmup`)), or
   - `PIPELINE_TYPE: LEGACY` and (`SD_VERSION` or `SD_DATA` or `GENERATE_EFFECTIVE_SET: true`) and
     `ENV_BUILDER: true`

2. **Resolve the registry auth parameters**

   The step renders the Cloud object, processes the Cloud paramsets into parameters, reads the whole
   `e2eParameters` section, and expands credential macros in any parameter value against the credentials
   decrypted at pipeline start. This render is not consumed by later pipeline steps and is not written to the
   repository.

3. **Write the parameter file for dpg**

   When `MAVEN_PROVIDER` is not set, the step stops here. It writes no parameter file and synthesizes no RegDef v2,
   even when `NON_PUB_REG_*` parameters are set. Otherwise the step writes all the resolved registry auth parameters
   to the path in `LOCAL_PUBREG_FILE` environment variable. The file is a flat YAML map, one key per parameter with a
   string value (see [Parameter file](#parameter-file)). The file is transient and kept out of the commit.

4. **Synthesize RegDef v2 for the artifact resolver**

   When `MAVEN_PROVIDER` is `aws` or `gcp`, the step synthesizes a RegDef v2 for each Maven registry whose
   rendered RegDef is still v1. It builds the v2 from the existing v1 RegDef, copying the v1 `mavenConfig`
   coordinates unchanged and adding an `authConfig` built from the parameters
   (see [Parameter mapping](#parameter-mapping)), with `version: "2.0"`. Each registry section present in the
   v1 RegDef (`mavenConfig`, `dockerConfig`, `helmConfig`, and the rest) references that `authConfig` by name,
   and the step fills the `helmConfig` and `helmAppConfig` `repositoryDomainName` with the `url` of the
   `HELM_MAP_REPOSITORIES` entry keyed by the RegDef `helmAppConfig.helmGroupRepoName`.
   The Maven coordinates are not present in the registry auth parameters, so they come only from the committed
   v1 RegDef. The `authConfig` references a credential by `credentialsId`, so the step also creates that
   credential from the resolved key and secret. The RegDef v2 is written to a transient directory the artifact
   downloaders read for the run, and the credential is held in memory and merged into the decrypted
   credentials, neither into the committed instance repository. When `MAVEN_PROVIDER` is `nexus` or
   `artifactory`, the registry keeps its RegDef v1, which already carries its basic auth, so the step
   synthesizes no v2. For `azure`, the dpg path authenticates from the parameter file, but RegDef v2 synthesis
   is planned and not implemented yet.

   A RegDef that already carries `version: "2.0"` or an `authConfig` (a v2 RegDef) is left as is. The step
   does not transform it and does not apply the registry auth parameters to it, even when they are set and the
   v2 `authConfig` is incomplete. A v2 RegDef comes from the template or from `configuration/regdefs/`, and its own
   `authConfig` takes priority. The step logs a warning for it (see [Error handling](#error-handling)).

   The auth is global. EnvGene downloads only Maven artifacts and `MAVEN_PROVIDER` is a single value, so one
   auth applies to every Maven registry the solution uses, while coordinates come from each RegDef. This
   assumes a single Maven registry type per instance.

## Parameter mapping

For a public cloud registry the step builds the RegDef v2 `authConfig` from the `MAVEN_PROVIDER` and
`PUB_REG_*` parameters. The step synthesizes these fields:

| `authConfig` field | source                                                                                    |
|--------------------|-------------------------------------------------------------------------------------------|
| `provider`         | `MAVEN_PROVIDER`                                                                          |
| `authMethod`       | `PUB_REG_METHOD`                                                                          |
| `authType`         | derived from `PUB_REG_METHOD` (`secret` = `longLived`, others = `shortLived`)             |
| `credentialsId`    | name of the credential the step creates from `PUB_REG_KEY` / `PUB_REG_SECRET` (see below) |
| `awsRegion`        | `PUB_REG_REGION` (`aws`)                                                                  |
| `awsDomain`        | `PUB_REG_DOMAIN` (`aws`)                                                                  |
| `gcpRegProject`    | `PUB_REG_PROJECT` (`gcp`)                                                                 |
| `gcpRegSAEmail`    | `PUB_REG_SA_EMAIL` (`gcp`)                                                                |

The following `authConfig` fields are part of the target mapping but are not synthesized yet. They belong to
the auth methods the artifact resolver does not implement (`aws` `assume_role`, `gcp` `federation`,
`azure` `oauth2`):

| `authConfig` field     | source                       |
|------------------------|------------------------------|
| `awsRoleARN`           | `PUB_REG_ROLE_ARN`           |
| `awsRoleSessionPrefix` | `PUB_REG_ROLE_SESSION_PREFIX`|
| `gcpOIDC.URL`          | `PUB_REG_OIDC_URL`           |
| `gcpRegPoolId`         | `PUB_REG_POOL_ID`            |
| `gcpRegProviderId`     | `PUB_REG_PROVIDER_ID`        |
| `azureTenantId`        | `PUB_REG_TENANT_ID`          |
| `azureACRResource`     | `PUB_REG_ACR_RESOURCE`       |
| `azureACRName`         | `PUB_REG_ACR_NAME`           |

The step creates the credential named by `credentialsId` from the resolved values. It writes the `data`
fields and sets no `type`. The resolver reads the `data` fields by method:

| provider and method          | `data` fields                                                   |
|------------------------------|-----------------------------------------------------------------|
| `aws` with `secret`          | `username` from `PUB_REG_KEY`, `password` from `PUB_REG_SECRET` |
| `gcp` with `service_account` | `secret` from `PUB_REG_SECRET`                                  |

The other public cloud methods (`aws` `assume_role`, `gcp` `federation`, `azure` `oauth2`) are planned. The
artifact resolver does not implement them yet. This credential is held in memory for the run and is
not written into the committed credential store.

## Parameter file

`pubreg_params.yaml` is a flat YAML map, one key per parameter with a string value:

```yaml
MAVEN_PROVIDER: aws
PUB_REG_METHOD: secret
PUB_REG_KEY: <access-key>
PUB_REG_SECRET: <secret-key>
PUB_REG_REGION: eu-west-1
PUB_REG_DOMAIN: codeartifact-domain
PUB_REG_REPOSITORY: codeartifact-repository
```

The complete parameter list:

| Parameter                     | Scope      | Purpose                                                                                      |
|-------------------------------|------------|----------------------------------------------------------------------------------------------|
| `MAVEN_PROVIDER`              | common     | Registry type: `nexus`, `artifactory`, `aws`, `azure`, `gcp`                                 |
| `PUB_REG_METHOD`              | common     | Auth method: secret, assume_role, federation, service_account, oauth2, basic_auth, anonymous |
| `PUB_REG_KEY`                 | common     | Access key or client ID                                                                      |
| `PUB_REG_SECRET`              | common     | Secret key, client secret, or service account JSON                                           |
| `PUB_REG_REGION`              | aws        | Region                                                                                       |
| `PUB_REG_DOMAIN`              | aws        | CodeArtifact domain                                                                          |
| `PUB_REG_REPOSITORY`          | aws        | Repository                                                                                   |
| `PUB_REG_ROLE_ARN`            | aws        | Role ARN, assume_role only                                                                   |
| `PUB_REG_ROLE_SESSION_PREFIX` | aws        | Session name prefix, assume_role only                                                        |
| `PUB_REG_PROJECT`             | gcp        | Project number                                                                               |
| `PUB_REG_PROVIDER_ID`         | gcp        | Workload identity provider ID, federation only                                               |
| `PUB_REG_POOL_ID`             | gcp        | Workload identity pool ID, federation only                                                   |
| `PUB_REG_SA_EMAIL`            | gcp        | Service account email                                                                        |
| `PUB_REG_OIDC_URL`            | gcp        | External OIDC server URL, federation only                                                    |
| `PUB_REG_OIDC_METHOD`         | gcp        | External OIDC auth method, federation only                                                   |
| `PUB_REG_OIDC_CUSTOM_PARAM`   | gcp        | Extra OIDC request params, federation only                                                   |
| `PUB_REG_OIDC_PROVIDER`       | gcp        | OIDC provider, dpg reader only                                                               |
| `PUB_REG_OIDC_CLIENT_ID`      | gcp        | OIDC client ID, dpg reader only                                                              |
| `PUB_REG_OIDC_CLIENT_SECRET`  | gcp        | OIDC client secret, dpg reader only                                                          |
| `PUB_REG_TENANT_ID`           | Azure      | AD tenant ID                                                                                 |
| `PUB_REG_ACR_RESOURCE`        | Azure      | ACR target resource                                                                          |
| `PUB_REG_ACR_NAME`            | Azure      | ACR name                                                                                     |
| `PUB_REG_AA_RESOURCE`         | Azure      | Azure Artifacts resource                                                                     |
| `NON_PUB_REG_METHOD`          | non-public | none or basic_auth                                                                           |
| `NON_PUB_REG_KEY`             | non-public | User, basic_auth only                                                                        |
| `NON_PUB_REG_SECRET`          | non-public | Password, basic_auth only                                                                    |

## Result

1. The dpg path authenticates to public cloud and non-public registries using the resolved registry auth
   parameters.

2. The artifact resolver path authenticates to public cloud registries using the synthesized RegDef v2, and
   to non-public registries using the existing RegDef v1.

3. The parameter file and the RegDef v2 are transient files outside the committed instance repository, and
   the credential is held in memory. dpg reads the parameter file, and the artifact downloaders read the
   RegDef v2 and the credential, for the run only. Nothing the adapter produces is committed, so the committed
   RegDefs stay at v1 for consumers that do not read v2, and the committed credential store is untouched.

4. The env template download (`process_env_template`) is unaffected. It authenticates through its Artifact
   Definition. `generate_argocd_repo` performs no download and reads the local deployment descriptor cache.

## Error handling

1. The step fails when `MAVEN_PROVIDER` is `aws` or `gcp` and `PUB_REG_METHOD` is not set:
   `PUB_REG_METHOD is required in Cloud e2eParameters for public cloud MAVEN_PROVIDER`.

2. The step fails when a parameter that the selected provider and method require is missing. The error names the
   missing parameter: `<parameter> is required in Cloud e2eParameters for MAVEN_PROVIDER=<provider> and
   PUB_REG_METHOD=<method>`.

3. The step fails when `HELM_MAP_REPOSITORIES` is set and is not a map of objects with a string `url`. The check runs
   before the `MAVEN_PROVIDER` check, so it applies to every provider.

4. The step fails when `MAVEN_PROVIDER` is `aws` or `gcp` and the `regdefs/` directory does not exist:
   `<path> does not exist; cannot synthesize RegDef v2`.

5. The step fails when a resolved registry auth parameter references a credential that is not present in the
   decrypted credentials: `Credential for env <id> is not found in environment credentials.`

6. The step fails when a synthesized RegDef v2 does not validate against the RegDef v2 schema. This happens with
   `PUB_REG_METHOD` values other than `secret` and `anonymous` for `aws`, or `service_account` and `anonymous` for
   `gcp`. It also happens when a RegDef has `helmConfig` or `helmAppConfig` and `HELM_MAP_REPOSITORIES` has no `url`
   for its `helmAppConfig.helmGroupRepoName`. The step first logs a warning that `repositoryDomainName` is not set,
   then fails with `'repositoryDomainName' is a required property`.

The step logs a warning and continues in this case:

- A RegDef already carries `version: "2.0"` or an `authConfig` (a v2 RegDef). The warning names the registry and
  states that it is already v2, so its auth is used as is and the registry auth parameters are not applied to it.

## Limitations

1. **Legacy runs without `ENV_BUILDER` do not get synthesized auth.** In a `LEGACY` pipeline the step runs only
   when `ENV_BUILDER: true`, but `process_sd` and `get_sboms` run on their own gates (`OPERATION_TYPE: DEPLOY`
   with a Solution Descriptor, or `GENERATE_EFFECTIVE_SET: true`), which do not require `ENV_BUILDER`. A legacy
   run with `ENV_BUILDER: false` that downloads from a public cloud registry therefore has no synthesized
   RegDef v2 auth, and the download fails. Run the legacy flow with `ENV_BUILDER: true`, or author a committed
   RegDef v2, when the registry is public cloud. Such a run does not apply `HELM_MAP_REPOSITORIES` either, so the
   SBOM generation downloads the app chart from the RegDef Maven host.

## Related documentation

- [ADR-0001](/docs/adr/0001-adapt-registry-auth-from-e2e-parameters.md)
- [`process_deployment_plan`](/docs/technical-design/instance-pipeline/steps/process-deployment-plan.md)
