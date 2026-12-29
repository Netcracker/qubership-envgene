"""Credential, secret store and external credential models."""
from typing import Any, ClassVar, Literal, Optional, Union

from pydantic import (
    BaseModel, ConfigDict, Field, PrivateAttr, RootModel, ValidationInfo,
    field_validator, model_validator,
)
from ruyaml import CommentedMap

from envgene.yaml.schema import validate_yaml_by_scheme_or_fail
from envgene.core.models.base import YamlBacked, YamlModel, _coerce, _guard_container


class SecretStore(BaseModel):
    type: Literal["vault", "openbao", "gcp", "aws", "azure"]
    projectId: Optional[str] = None
    mountPath: Optional[str] = None
    vaultName: Optional[str] = None
    region: Optional[str] = None


class PropertyMapping(YamlModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: Literal["username", "password"]


class ExternalCredential(BaseModel):
    type: Literal["external"]
    secretStore: Optional[str] = None
    remoteRefPath: str
    create: bool = False
    properties: list[PropertyMapping] = Field(default_factory=list)

    @field_validator("secretStore")
    @classmethod
    def default_secret_store(cls, v: Optional[str]) -> str:
        if v is None:
            return "default_store"

        cleaned = v.strip()
        return cleaned if cleaned else "default_store"


class UsernamePasswordDataModel(YamlModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    username: str
    password: str
    secret: str = None


class SecretDataModel(YamlModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    secret: str


class VaultAppRoleDataModel(YamlModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    roleId: str
    secretId: str
    path: str
    namespace: str


class CredentialEntryModel(YamlModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    type: Literal["usernamePassword", "secret", "vaultAppRole", "external"]
    data: Union[UsernamePasswordDataModel, SecretDataModel, VaultAppRoleDataModel] = None
    secretStore: str = "default_store"
    remoteRefPath: str = None
    create: bool = None
    properties: list[PropertyMapping] = None

    @model_validator(mode="before")
    @classmethod
    def _check_credential_data(cls, data, info: ValidationInfo):
        if not isinstance(data, dict):
            return data
        credential_type = data.get("type")
        if credential_type == "external":
            if data.get("data") is not None or ("data" in data and info.field_name in (None, "data")):
                raise ValueError("External credentials must not contain data")
        else:
            model = {"usernamePassword": UsernamePasswordDataModel, "secret": SecretDataModel,
                     "vaultAppRole": VaultAppRoleDataModel}.get(credential_type)
            if model is not None:
                value = data.get("data")
                if isinstance(value, YamlBacked):
                    value = value.model_dump(exclude_unset=True)
                data = dict(data, data=model.model_validate(value))
        return data


class CredentialsMapModel(YamlBacked, RootModel[dict[str, CredentialEntryModel]]):
    model_config = ConfigDict(arbitrary_types_allowed=True, strict=True)
    SCHEMA_NAME: ClassVar[str] = "credential.schema.json"
    _yaml: Optional[CommentedMap] = PrivateAttr(default=None)

    @model_validator(mode="before")
    @classmethod
    def _validate_by_json_schema(cls, data: Any) -> Any:
        if isinstance(data, dict):
            validate_yaml_by_scheme_or_fail(input_yaml_content=data, schema_name=cls.SCHEMA_NAME)
        return data

    def __setattr__(self, name, value):
        if name == "root":
            value = _coerce(dict[str, CredentialEntryModel], value)
        super().__setattr__(name, value)

    def model_post_init(self, context):
        guarded = _guard_container(self.root, dict[str, CredentialEntryModel])
        if guarded is not self.root:
            object.__setattr__(self, "root", guarded)

    def _child(self, key):
        return self.root[key]

    def keys(self) -> list:
        return list(self.root)

    def store_value(self, key, value, comment="") -> None:
        self.root[key] = value
        self._store_node_value(key, value, comment)
