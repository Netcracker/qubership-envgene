from pathlib import Path

import pytest
import yaml

from envgene_shared.crypto.cred_store import current_cred_store, open_cred_store
from envgene_shared.crypto.crypt import encrypt_file
from envgene_shared.crypto.sops_handler import is_encrypted_SOPS
from envgene_shared.tests.crypto.test_crypt import crypt_test_data
from envgene_shared.utils.business_utils import get_envgene_config_yaml
from envgene_shared.utils.file_utils import writeToFile
from envgenehelper import find_envgenenullvalue_paths, validate_env_definition_has_no_null_values
from envgenehelper.errors import ValidationError
from inventory.env_inventory_generation import apply_env_inventory_content

SOPS_DATA = crypt_test_data[0]
SCHEMAS_DIR = Path(__file__).resolve().parents[3] / "schemas"


def write(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def read(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@pytest.fixture
def env_dir(monkeypatch, tmp_path):
    get_envgene_config_yaml.cache_clear()
    monkeypatch.setenv("CI_PROJECT_DIR", str(tmp_path))
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    monkeypatch.delenv("ENV_NAMES", raising=False)
    monkeypatch.delenv("ENV_TEMPLATE_VERSION", raising=False)
    write(tmp_path / "configuration" / "config.yml", {"crypt": False})
    yield tmp_path / "environments" / "cluster" / "env"
    get_envgene_config_yaml.cache_clear()


ENV_DEF = {"inventory": {"tenantName": "t"}, "envTemplate": {"name": "tpl", "artifact": "tpl:1",
                                                             "envSpecificParamsets": {"ns": ["a"], "extra": ["b"]}}}


def apply(content, env_dir):
    with open_cred_store():
        apply_env_inventory_content(content, env_dir)


def test_create_writes_new_objects_by_entry_name(env_dir):
    apply({"envDefinition": {"action": "create", "content": ENV_DEF},
           "paramSets": [{"action": "create", "place": "cluster", "name": "ps",
                          "content": {"name": "envgeneNullValue", "parameters": {"A": 1}}}]}, env_dir)
    assert read(env_dir / "Inventory" / "env_definition.yml") == ENV_DEF
    assert read(env_dir.parent / "parameters" / "ps.yml")["parameters"] == {"A": 1}


def test_merge_updates_keys_replaces_lists_and_keeps_other_keys(env_dir, monkeypatch):
    write(env_dir / "Inventory" / "env_definition.yml", ENV_DEF)
    write(env_dir / "Inventory" / "parameters" / "ps.yml", {"name": "ps", "parameters": {"A": 1, "B": [1, 2]}})
    monkeypatch.setenv("ENV_TEMPLATE_VERSION", "tpl:2")
    apply({"envDefinition": {"action": "merge", "content": {"envTemplate": {"envSpecificParamsets": {"ns": ["c"]}}}},
           "paramSets": [{"action": "merge", "place": "env", "name": "ps",
                          "content": {"parameters": {"B": [3], "C": "envgeneNullValue"}}}]}, env_dir)
    env_def = read(env_dir / "Inventory" / "env_definition.yml")
    assert env_def["envTemplate"]["envSpecificParamsets"] == {"ns": ["c"], "extra": ["b"]}
    assert env_def["envTemplate"]["artifact"] == "tpl:2"
    assert env_def["inventory"] == {"tenantName": "t"}
    assert read(env_dir / "Inventory" / "parameters" / "ps.yml") == {
        "name": "ps", "parameters": {"A": 1, "B": [3], "C": "envgeneNullValue"}}


def test_targets_are_checked_before_any_write(env_dir):
    write(env_dir / "Inventory" / "env_definition.yml", ENV_DEF)
    content = {"envDefinition": {"action": "merge", "content": {"inventory": {"tenantName": "new"}}},
               "paramSets": [{"action": "create", "place": "env", "name": "fresh",
                              "content": {"name": "fresh", "parameters": {}}},
                             {"action": "merge", "place": "env", "name": "absent", "content": {}}],
               "credentials": [{"action": "create", "place": "env", "name": "creds", "content": {}}]}
    write(env_dir / "Inventory" / "credentials" / "creds.yml", {})
    with pytest.raises(ValidationError) as error:
        apply(content, env_dir)
    assert "action 'merge': file does not exist" in str(error.value)
    assert "action 'create': file already exists" in str(error.value)
    assert read(env_dir / "Inventory" / "env_definition.yml") == ENV_DEF
    assert not (env_dir / "Inventory" / "parameters" / "fresh.yml").exists()


def test_create_and_merge_require_content_and_name(env_dir):
    with pytest.raises(ValueError):
        apply({"paramSets": [{"action": "merge", "place": "env", "name": "ps"}]}, env_dir)
    with pytest.raises(ValueError):
        apply({"paramSets": [{"action": "create", "place": "env", "content": {"name": "ps"}}]}, env_dir)


def test_merge_into_encrypted_credentials(env_dir, monkeypatch):
    get_envgene_config_yaml.cache_clear()
    monkeypatch.setenv("ENVGENE_AGE_PRIVATE_KEY", SOPS_DATA["secret_key"])
    monkeypatch.setenv("PUBLIC_AGE_KEYS", SOPS_DATA["public_key"])
    root = env_dir.parent.parent.parent
    writeToFile(str(root / "configuration" / "config.yml"), f"crypt_backend: {SOPS_DATA['crypt_backend']}\n")
    path = write(env_dir / "Inventory" / "credentials" / "creds.yml",
                 {"db": {"type": "usernamePassword", "data": {"username": "u", "password": "p"}}})
    encrypt_file(path, load_result=False)

    apply({"credentials": [{"action": "merge", "place": "env", "name": "creds", "content": {
        "db": {"data": {"password": "envgeneNullValue"}},
        "new": {"type": "secret", "data": {"secret": "envgeneNullValue"}}}}]}, env_dir)

    assert is_encrypted_SOPS(path)
    with open_cred_store():
        creds = current_cred_store().load_decrypted(path)
    assert creds["db"]["data"] == {"username": "u", "password": "envgeneNullValue"}
    assert creds["new"] == {"type": "secret", "data": {"secret": "envgeneNullValue"}}


def test_find_envgenenullvalue_paths_and_build_check():
    env_def = {"inventory": {"tenantName": "envgeneNullValue", "cloudName": "c"},
               "envTemplate": {"artifact": "EnvgeneNullValue", "sharedTemplateVariables": ["a", "envgeneNullValue"]}}
    assert find_envgenenullvalue_paths(env_def) == [
        "inventory.tenantName", "envTemplate.artifact", "envTemplate.sharedTemplateVariables[1]"]
    with pytest.raises(ValidationError, match="env_definition.yml contains envgeneNullValue.*inventory.tenantName"):
        validate_env_definition_has_no_null_values(env_def, "env_definition.yml")
    validate_env_definition_has_no_null_values({"inventory": {"tenantName": "t"}}, "env_definition.yml")
