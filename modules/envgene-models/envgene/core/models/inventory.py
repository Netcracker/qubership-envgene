"""Environment inventory, env_definition.yml and template descriptor models."""
from typing import Any, ClassVar, Literal, Optional, Union

from pydantic import (
    ConfigDict, model_validator,
)

from envgene.core.models.base import SchemaValidatedModel, YamlMapping, YamlModel


class InventoryConfigModel(YamlModel):
    model_config = ConfigDict(extra="allow", strict=True)
    updateCredIdsWithEnvName: bool = None
    updateRPOverrideNameWithEnvName: bool = None


class InventoryModel(YamlModel):
    model_config = ConfigDict(extra="allow", strict=True)
    environmentName: str = None
    tenantName: str = None
    cloudName: str = None
    deployer: str = None
    noCmdbVersion: Literal["v1", "v2"] = None
    cloudPassport: str = None
    clusterUrl: str = None
    description: str = None
    owners: str = None
    config: InventoryConfigModel = None


class TemplateArtifactCoordinatesModel(YamlModel):
    model_config = ConfigDict(extra="allow", strict=True)
    group_id: str
    artifact_id: str
    version: str


class TemplateArtifactModel(YamlModel):
    model_config = ConfigDict(extra="allow", strict=True)
    registry: str
    repository: str
    templateRepository: str = None
    artifact: TemplateArtifactCoordinatesModel


class BgNsArtifactsModel(YamlModel):
    model_config = ConfigDict(extra="allow", strict=True)
    origin: str
    peer: str


class EnvTemplateModel(YamlModel):
    model_config = ConfigDict(extra="allow", strict=True)
    name: str
    artifact: str = None
    templateArtifact: TemplateArtifactModel = None
    additionalTemplateVariables: YamlMapping = None
    sharedTemplateVariables: list[str] = None
    envSpecificParamsets: dict[str, list[str]] = None
    envSpecificTechnicalParamsets: dict[str, list[str]] = None
    envSpecificE2EParamsets: dict[str, list[str]] = None
    envSpecificResourceProfiles: dict[str, str] = None
    generatedProfileDefaults: dict[str, str] = None
    bgNsArtifacts: BgNsArtifactsModel = None
    sharedMasterCredentialFiles: list[str] = None

    @model_validator(mode="before")
    @classmethod
    def _require_artifact(cls, data):
        if isinstance(data, dict) and data.get("artifact") is None and data.get("templateArtifact") is None:
            raise ValueError("artifact or templateArtifact is required")
        return data


class GeneratedVersionsModel(YamlModel):
    model_config = ConfigDict(extra="allow", strict=True)
    generateEnvironmentLatestVersion: str = None


class SecurityModel(YamlModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    accessGroups: list[str] = None
    effectiveAccessGroups: list[str] = None


class EnvDefinitionModel(SchemaValidatedModel):
    model_config = ConfigDict(strict=True)
    SCHEMA_NAME: ClassVar[str] = "env-definition.schema.json"

    inventory: InventoryModel = None
    envTemplate: EnvTemplateModel
    generatedVersions: GeneratedVersionsModel = None
    metadata: YamlMapping = None
    security: Optional[SecurityModel] = None


class CloudTemplateModel(YamlModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    template_path: str
    template_override: YamlMapping = None


class NamespaceTemplateModel(YamlModel):
    model_config = ConfigDict(extra="allow", strict=True)
    template_path: str
    name: str = None
    deploy_postfix: str = None
    template_override: YamlMapping = None


class TemplateDescriptorModel(SchemaValidatedModel):
    model_config = ConfigDict(strict=True)
    SCHEMA_NAME: ClassVar[str] = "template-descriptor.schema.json"

    tenant: str
    cloud: Union[str, CloudTemplateModel]
    namespaces: list[NamespaceTemplateModel]
    composite_structure: str = None
    external_credential_template: str = None
    description: str = None
    labels: YamlMapping = None
    parametersets: list[Any] = None
