"""Models of environment objects: tenant, cloud, namespace, application."""
from typing import ClassVar, Optional, Union

from pydantic import (
    ConfigDict, Field,
)

from envgene.core.models.base import SchemaValidatedModel, YamlMapping, YamlModel


class ProfileOverrideModel(YamlModel):
    model_config = ConfigDict(extra="allow")
    name: Optional[str] = None
    baseline: str = None


class ApplicationModel(SchemaValidatedModel):
    SCHEMA_NAME: ClassVar[str] = "application.schema.json"

    name: str
    deployParameters: YamlMapping = Field(default_factory=dict)
    technicalConfigurationParameters: YamlMapping = Field(default_factory=dict)


class NamespaceModel(SchemaValidatedModel):
    SCHEMA_NAME: ClassVar[str] = "namespace.schema.json"

    name: str
    credentialsId: str = None
    isServerSideMerge: bool
    labels: list[str] = Field(default_factory=list)
    cleanInstallApprovalRequired: bool
    mergeDeployParametersAndE2EParameters: bool
    profile: Optional[ProfileOverrideModel] = None
    deployParameters: YamlMapping = Field(default_factory=dict)
    e2eParameters: YamlMapping = Field(default_factory=dict)
    technicalConfigurationParameters: YamlMapping = Field(default_factory=dict)
    deployParameterSets: list[str] = Field(default_factory=list)
    e2eParameterSets: list[str] = Field(default_factory=list)
    technicalConfigurationParameterSets: list[str] = Field(default_factory=list)
    version: Union[int, float] = None


class MaasConfigModel(YamlModel):
    model_config = ConfigDict(extra="allow")
    credentialsId: str = None
    maasUrl: str = None
    maasInternalAddress: str = None
    enable: bool = None


class VaultConfigModel(YamlModel):
    model_config = ConfigDict(extra="allow")
    credentialsId: str = None
    url: str = None
    enable: bool = None


class DbaasConfigModel(YamlModel):
    model_config = ConfigDict(extra="allow")
    credentialsId: str = None
    apiUrl: str = None
    aggregatorUrl: str = None
    enable: bool = None


class ConsulConfigModel(YamlModel):
    model_config = ConfigDict(extra="allow")
    tokenSecret: str = None
    publicUrl: str = None
    internalUrl: str = None
    enabled: bool = None


class CloudModel(SchemaValidatedModel):
    SCHEMA_NAME: ClassVar[str] = "cloud.schema.json"

    name: str
    apiUrl: str
    apiPort: Union[int, str]
    privateUrl: str = None
    publicUrl: str = None
    dashboardUrl: str
    labels: list[str]
    defaultCredentialsId: str
    protocol: str
    dbMode: str = None
    databases: list[YamlMapping] = Field(default_factory=list)
    mergeDeployParametersAndE2EParameters: bool = None
    profile: Optional[ProfileOverrideModel] = None
    deployParameters: YamlMapping
    e2eParameters: YamlMapping
    technicalConfigurationParameters: YamlMapping
    deployParameterSets: list[str] = Field(default_factory=list)
    e2eParameterSets: list[str] = Field(default_factory=list)
    technicalConfigurationParameterSets: list[str] = Field(default_factory=list)
    maasConfig: MaasConfigModel
    vaultConfig: VaultConfigModel
    dbaasConfigs: list[DbaasConfigModel] = Field(default_factory=list)
    consulConfig: ConsulConfigModel
    version: Union[int, float] = None


class GlobalE2EParametersModel(YamlModel):
    model_config = ConfigDict(extra="allow")
    pipelineDefaultRecipients: str = None
    recipientsStrategy: str = None
    mergeTenantsAndE2EParameters: bool = None
    environmentParameters: YamlMapping = Field(default_factory=dict)


class TenantModel(SchemaValidatedModel):
    SCHEMA_NAME: ClassVar[str] = "tenant.schema.json"

    name: str
    registryName: str
    description: str = None
    owners: str = None
    defaultBranch: str = None
    gitRepository: str = None
    credential: str = None
    labels: list[str] = Field(default_factory=list)
    deployParameters: YamlMapping = Field(default_factory=dict)
    globalE2EParameters: GlobalE2EParametersModel = None
