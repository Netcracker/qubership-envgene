import pytest

from envgenehelper import find_envgenenullvalue_paths, validate_env_definition_has_no_null_values
from envgenehelper.errors import ValidationError


def test_find_envgenenullvalue_paths_and_build_check():
    env_def = {"inventory": {"tenantName": "envgeneNullValue", "cloudName": "c"},
               "envTemplate": {"artifact": "EnvgeneNullValue", "sharedTemplateVariables": ["a", "envgeneNullValue"]}}
    assert find_envgenenullvalue_paths(env_def) == [
        "inventory.tenantName", "envTemplate.artifact", "envTemplate.sharedTemplateVariables[1]"]
    with pytest.raises(ValidationError, match="env_definition.yml contains envgeneNullValue.*inventory.tenantName"):
        validate_env_definition_has_no_null_values(env_def, "env_definition.yml")
    validate_env_definition_has_no_null_values({"inventory": {"tenantName": "t"}}, "env_definition.yml")


def test_env_build_stops_while_env_definition_has_envgenenullvalue(tmp_path):
    from build_env.main import load_env_inputs
    env_dir = tmp_path / "environments" / "cluster" / "env"
    (env_dir / "Inventory").mkdir(parents=True)
    (env_dir / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n  clusterUrl: envgeneNullValue\nenvTemplate:\n  name: t\n  artifact: t:1\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="env_definition.yml contains envgeneNullValue.*inventory.clusterUrl"):
        load_env_inputs("env", str(env_dir), str(tmp_path / "environments"))
