"""Schema name to model map, and the YAML helpers that need models."""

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
from envgene.common.logging import logger
from envgene.core.models.base import YamlBacked
from envgene.yaml.comments import deleteCommentByKey
from envgene.yaml.io import ensure_nested_attr_parents_exist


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


def set_nested_yaml_attribute(yaml_content, attribute_str, value, comment="", is_overwriting=True):
    if value is None:
        return
    yaml_content, attribute = ensure_nested_attr_parents_exist(yaml_content, attribute_str)
    if attribute not in yaml_content:
        store_value_to_yaml(yaml_content, attribute, value, comment)
        logger.debug(f'Attribute {attribute_str} is set to {value}')
    elif is_overwriting:
        old_value = yaml_content[attribute]
        store_value_to_yaml(yaml_content, attribute, value, comment)
        logger.debug(f'Attribute {attribute_str} is changed to {value}. Old value was {old_value}')
    else:
        logger.debug(f'Setting {attribute_str} is skipped. Attribute already exists and is_overwriting is set to False')


def store_value_to_yaml(yamlContent, key, value, comment=""):
    logger.debug(f"Updating key {key} with value {value} in yaml")
    if isinstance(yamlContent, YamlBacked):
        yamlContent.store_value(key, value, comment)
        return
    if key in yamlContent:
        deleteCommentByKey(yamlContent, key)
        del yamlContent[key]
    yamlContent[key] = value
    if comment:
        yamlContent.insert(1, key, value, comment)
    else:
        yamlContent.insert(1, key, value)


def merge_dict_key_with_comment(targetKey, targetYaml, sourceKey, sourceYaml, comment=""):
    if sourceKey in sourceYaml:
        deleteCommentByKey(targetYaml, targetKey)
        deleteCommentByKey(sourceYaml, sourceKey)
        store_value_to_yaml(targetYaml, targetKey, sourceYaml[sourceKey], comment)
