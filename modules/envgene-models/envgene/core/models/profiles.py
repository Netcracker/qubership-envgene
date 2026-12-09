"""Resource profile and paramset models."""
from typing import ClassVar, Union

from pydantic import (
    ConfigDict, Field, model_validator,
)

from envgene.core.models.base import SchemaValidatedModel, YamlMapping, YamlModel


class ServiceParameterModel(YamlModel):
    model_config = ConfigDict(extra="allow")
    name: str
    value: Union[str, int, bool]


class ResourceProfileServiceModel(YamlModel):
    model_config = ConfigDict(extra="allow")
    name: str
    parameters: list[ServiceParameterModel]


class ResourceProfileApplicationModel(YamlModel):
    model_config = ConfigDict(extra="allow")
    name: str
    version: Union[str, int, float] = None
    sd: str = None
    baseline: str = None
    services: list[ResourceProfileServiceModel]


class ResourceProfileModel(SchemaValidatedModel):
    SCHEMA_NAME: ClassVar[str] = "resource-profile.schema.json"

    name: str = None
    version: Union[str, int, float] = None
    baseline: str = None
    description: str = None
    applications: list[ResourceProfileApplicationModel] = Field(default_factory=list)


class ParamsetApplicationModel(YamlModel):
    model_config = ConfigDict(extra="allow", strict=True)
    appName: str = None
    parameters: YamlMapping = None


class ParamsetModel(SchemaValidatedModel):
    model_config = ConfigDict(strict=True)
    SCHEMA_NAME: ClassVar[str] = "paramset.schema.json"

    name: str
    version: Union[int, float] = None
    parameters: YamlMapping = None
    applications: list[ParamsetApplicationModel] = None

    @model_validator(mode="before")
    @classmethod
    def _require_parameters(cls, data):
        if isinstance(data, dict) and data.get("parameters") is None and data.get("applications") is None:
            raise ValueError("parameters or applications is required")
        return data
