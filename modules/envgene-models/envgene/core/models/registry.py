"""Schema name to model map."""

from pydantic import (
    BaseModel,
)

from envgene.core.models.appdef import AppDefModel
from envgene.core.models.composite import BgDomainModel, CompositeStructureModel
from envgene.core.models.credentials import CredentialsMapModel
from envgene.core.models.environment import ApplicationModel, CloudModel, NamespaceModel, TenantModel
from envgene.core.models.inventory import EnvDefinitionModel, TemplateDescriptorModel
from envgene.core.models.profiles import ParamsetModel, ResourceProfileModel
from envgene.core.models.regdef import RegDefV1Model, RegDefV2Model


SCHEMA_TO_MODEL: dict[str, type[BaseModel]] = {
    ApplicationModel.SCHEMA_NAME: ApplicationModel,
    NamespaceModel.SCHEMA_NAME: NamespaceModel,
    CloudModel.SCHEMA_NAME: CloudModel,
    TenantModel.SCHEMA_NAME: TenantModel,
    ResourceProfileModel.SCHEMA_NAME: ResourceProfileModel,
    CompositeStructureModel.SCHEMA_NAME: CompositeStructureModel,
    ParamsetModel.SCHEMA_NAME: ParamsetModel,
    AppDefModel.SCHEMA_NAME: AppDefModel,
    RegDefV1Model.SCHEMA_NAME: RegDefV1Model,
    RegDefV2Model.SCHEMA_NAME: RegDefV2Model,
    CredentialsMapModel.SCHEMA_NAME: CredentialsMapModel,
    EnvDefinitionModel.SCHEMA_NAME: EnvDefinitionModel,
    TemplateDescriptorModel.SCHEMA_NAME: TemplateDescriptorModel,
    BgDomainModel.SCHEMA_NAME: BgDomainModel,
}
