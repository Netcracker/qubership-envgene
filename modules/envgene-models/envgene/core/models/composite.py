"""Composite structure and BG domain models."""
from typing import ClassVar, Literal

from pydantic import (
    ConfigDict, Field,
)

from envgene.core.models.base import SchemaValidatedModel, YamlModel


class CompositeComponentModel(YamlModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    type: Literal["namespace", "bgdomain"]


class CompositeStructureModel(SchemaValidatedModel):
    model_config = ConfigDict(extra="forbid")
    SCHEMA_NAME: ClassVar[str] = "composite-structure.schema.json"

    name: str
    baseline: CompositeComponentModel
    satellites: list[CompositeComponentModel] = Field(default_factory=list)


class BgDomainNamespaceModel(YamlModel):
    model_config = ConfigDict(extra="allow", strict=True)
    name: str
    type: Literal["namespace"]


class BgDomainControllerNamespaceModel(BgDomainNamespaceModel):
    credentials: str
    url: str = None


class BgDomainModel(SchemaValidatedModel):
    model_config = ConfigDict(strict=True)
    SCHEMA_NAME: ClassVar[str] = "bg-domain.schema.json"

    name: str
    type: Literal["bgdomain"]
    originNamespace: BgDomainNamespaceModel
    peerNamespace: BgDomainNamespaceModel
    controllerNamespace: BgDomainControllerNamespaceModel
