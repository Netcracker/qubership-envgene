"""Facade. Code moved to envgene.core.models.*; do not use in new code."""
from enum import Enum  # noqa: F401
from typing import Annotated, Any, ClassVar, Literal, Optional, Union, get_args, get_origin  # noqa: F401
from pydantic import (BaseModel, ConfigDict, Field, PlainValidator, PrivateAttr, RootModel, TypeAdapter,  # noqa: F401
                      ValidationInfo, field_validator, model_validator)
from ruyaml import CommentedMap, CommentedSeq  # noqa: F401
from envgene.core.enums import (ArtifactCoordinateSource, BgdOperation, CaseInsensitiveEnum, CredentialMode,  # noqa: F401
                                DeltaDeployType, ExternalCredentialProvisioning, OperationType, PipelineType,
                                SaveArtifactsStrategy, TemplateVersionUpdateMode)
from envgene.core.models.appdef import AppDefMetadataModel, AppDefModel  # noqa: F401
from envgene.core.models.base import (_require_mapping, YamlMapping, _unwrap, _pair_types, _coerce, CheckedMap,  # noqa: F401
                                      CheckedList, _container_annotation, _guard_container, bind_yaml, _to_yaml_value,
                                      YamlBacked, YamlModel, SchemaValidatedModel)
from envgene.core.models.composite import (CompositeComponentModel, CompositeStructureModel, BgDomainNamespaceModel,  # noqa: F401
                                           BgDomainControllerNamespaceModel, BgDomainModel)
from envgene.core.models.config import SbomRetentionConfig  # noqa: F401
from envgene.core.models.credentials import (SecretStore, PropertyMapping, ExternalCredential,  # noqa: F401
                                             UsernamePasswordDataModel, SecretDataModel, VaultAppRoleDataModel,
                                             CredentialEntryModel, CredentialsMapModel)
from envgene.core.models.environment import (ProfileOverrideModel, ApplicationModel, NamespaceModel, MaasConfigModel,  # noqa: F401
                                             VaultConfigModel, DbaasConfigModel, ConsulConfigModel, CloudModel,
                                             GlobalE2EParametersModel, TenantModel)
from envgene.core.models.inventory import (InventoryConfigModel, InventoryModel, TemplateArtifactCoordinatesModel,  # noqa: F401
                                           TemplateArtifactModel, BgNsArtifactsModel, EnvTemplateModel,
                                           GeneratedVersionsModel, SecurityModel, EnvDefinitionModel,
                                           CloudTemplateModel, NamespaceTemplateModel, TemplateDescriptorModel)
from envgene.core.models.profiles import (ServiceParameterModel, ResourceProfileServiceModel,  # noqa: F401
                                          ResourceProfileApplicationModel, ResourceProfileModel,
                                          ParamsetApplicationModel, ParamsetModel)
from envgene.core.models.regdef import (RegDefV1Model, RegistryGcpOIDCModel, RegistryAuthModel, RegistryMavenModel,  # noqa: F401
                                        RegistryDockerModel, RegistryGoModel, RegistryRawModel, RegistryNpmModel,
                                        RegistryHelmModel, RegistryHelmAppModel, RegDefV2Model)
from envgene.core.models.registry import SCHEMA_TO_MODEL  # noqa: F401
