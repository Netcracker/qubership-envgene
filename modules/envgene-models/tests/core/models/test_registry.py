from pydantic import ConfigDict

from envgene.core.models.base import YamlModel, bind_yaml
from envgene.core.models.registry import SCHEMA_TO_MODEL
from envgene.yaml.io import readYaml, set_nested_yaml_attribute, store_value_to_yaml


class _Sample(YamlModel):
    model_config = ConfigDict(extra="allow", validate_assignment=True, arbitrary_types_allowed=True)
    name: str


def _bound_sample():
    node = readYaml("name: old  # keep\n")
    model = _Sample(**node)
    bind_yaml(model, node)
    return model


def test_store_value_to_yaml_updates_model_field_and_yaml_node():
    model = _bound_sample()

    store_value_to_yaml(model, "name", "new", "changed")

    assert model.name == "new"
    assert model.to_yaml()["name"] == "new"


def test_set_nested_yaml_attribute_reaches_yaml_backed_model():
    model = _bound_sample()

    set_nested_yaml_attribute(model, "name", "new")

    assert model.name == "new"


def test_every_registered_model_declares_its_schema():
    for schema_name, model in SCHEMA_TO_MODEL.items():
        assert model.SCHEMA_NAME == schema_name
