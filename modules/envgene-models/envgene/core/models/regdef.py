"""Registry definition models, v1 and v2."""
from typing import ClassVar, Literal

from pydantic import (
    ConfigDict, model_validator,
)

from envgene.core.models.base import SchemaValidatedModel, YamlModel


class RegDefV1Model(SchemaValidatedModel):
    model_config = ConfigDict(extra="forbid")
    SCHEMA_NAME: ClassVar[str] = "regdef.schema.json"

    name: str
    credentialsId: str
    mavenConfig: dict[str, str]
    dockerConfig: dict[str, str]
    goConfig: dict[str, str] = None
    rawConfig: dict[str, str] = None
    npmConfig: dict[str, str] = None
    helmConfig: dict[str, str] = None
    helmAppConfig: dict[str, str] = None


class RegistryGcpOIDCModel(YamlModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    URL: str
    customParams: list[dict[str, str]] = None


class RegistryAuthModel(YamlModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    provider: Literal["aws", "azure", "gcp", "nexus", "artifactory"]
    authMethod: Literal["secret", "assume_role", "federation", "service_account", "oauth2", "user_pass", "anonymous"]
    credentialsId: str = None
    authType: Literal["shortLived", "longLived"] = None
    awsRegion: str = None
    awsDomain: str = None
    awsRoleARN: str = None
    awsRoleSessionPrefix: str = None
    gcpOIDC: RegistryGcpOIDCModel = None
    gcpRegProject: str = None
    gcpRegPoolId: str = None
    gcpRegProviderId: str = None
    gcpRegSAEmail: str = None
    gcpRegion: str = None
    azureTenantId: str = None
    azureACRResource: str = None
    azureACRName: str = None
    azureArtifactsResource: str = None

    @model_validator(mode="before")
    @classmethod
    def _check_auth_requirements(cls, data):
        if not isinstance(data, dict):
            return data
        provider, method = data.get("provider"), data.get("authMethod")
        methods = {
            "aws": ("secret", "assume_role", "anonymous"),
            "azure": ("oauth2", "anonymous"),
            "gcp": ("federation", "service_account", "anonymous"),
            "nexus": ("user_pass", "anonymous"),
            "artifactory": ("user_pass", "anonymous"),
        }
        if provider in methods and method not in methods[provider]:
            raise ValueError(f"Unsupported authMethod {method!r} for {provider}")
        required = [] if method == "anonymous" else ["credentialsId"]
        conditional = {("aws", "secret"): "awsRegion", ("aws", "assume_role"): "awsRoleARN",
                       ("gcp", "federation"): "gcpOIDC"}
        if (provider, method) in conditional:
            required.append(conditional[provider, method])
        for name in required:
            if data.get(name) is None:
                raise ValueError(f"{name} is required for {provider}/{method}")
        return data


class RegistryMavenModel(YamlModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    authConfig: str
    repositoryDomainName: str
    targetSnapshot: str = None
    targetStaging: str = None
    targetRelease: str = None
    snapshotGroup: str = None
    releaseGroup: str = None


class RegistryDockerModel(YamlModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    authConfig: str
    groupName: str
    groupUri: str
    releaseRepoName: str
    releaseUri: str
    snapshotRepoName: str
    snapshotUri: str
    stagingRepoName: str
    stagingUri: str


class RegistryGoModel(YamlModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    authConfig: str
    repositoryDomainName: str
    goTargetSnapshot: str
    goTargetRelease: str
    goProxyRepository: str


class RegistryRawModel(YamlModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    authConfig: str
    repositoryDomainName: str
    rawTargetSnapshot: str
    rawTargetRelease: str
    rawTargetStaging: str
    rawTargetProxy: str


class RegistryNpmModel(YamlModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    authConfig: str
    repositoryDomainName: str
    npmTargetSnapshot: str
    npmTargetRelease: str


class RegistryHelmModel(YamlModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    authConfig: str
    repositoryDomainName: str
    helmTargetStaging: str
    helmTargetRelease: str


class RegistryHelmAppModel(YamlModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    authConfig: str
    repositoryDomainName: str
    helmStagingRepoName: str
    helmReleaseRepoName: str
    helmGroupRepoName: str
    helmDevRepoName: str


class RegDefV2Model(SchemaValidatedModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    SCHEMA_NAME: ClassVar[str] = "regdef-v2.schema.json"

    version: Literal["2.0"]
    name: str
    authConfig: dict[str, RegistryAuthModel] = None
    mavenConfig: RegistryMavenModel
    dockerConfig: RegistryDockerModel = None
    goConfig: RegistryGoModel = None
    rawConfig: RegistryRawModel = None
    npmConfig: RegistryNpmModel = None
    helmConfig: RegistryHelmModel = None
    helmAppConfig: RegistryHelmAppModel = None
