"""Application definition models."""
from typing import ClassVar, Optional

from pydantic import (
    ConfigDict,
)

from envgene.core.models.base import SchemaValidatedModel, YamlModel


class AppDefMetadataModel(YamlModel):
    model_config = ConfigDict(extra="allow")
    helmReleaseNameStrategy: str = None


class AppDefModel(SchemaValidatedModel):
    model_config = ConfigDict(extra="forbid")
    SCHEMA_NAME: ClassVar[str] = "appdef.schema.json"

    name: str
    registryName: str
    artifactId: str
    groupId: str
    supportParallelDeploy: bool
    solutionDescriptor: bool = None
    metadata: Optional[AppDefMetadataModel] = None
    deployParameters: dict[str, str]
    technicalConfigurationParameters: dict[str, str]
