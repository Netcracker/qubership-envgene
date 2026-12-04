"""HLD examples: export of ref-cluster/ref-env, generate and update of onsite-cluster/bss-prod in another repo."""
import copy
import json

import pytest

from envgene_shared.utils.business_utils import get_envgene_config_yaml
from envgenehelper import validate_env_definition_has_no_null_values
from envgenehelper.errors import ValidationError
from inventory_template.__main__ import main
from inventory_template.exporter import export_template
from inventory_template.models import ENVGENE_NULL_VALUE as N, Command
from inventory_template.planner import plan
from tests.inventory_template.conftest import git_commit_all, make_repo, read_yaml_file, write_json, write_yaml

SOURCE_ENV_DEF = {
    "inventory": {"environmentName": "ref-env", "tenantName": "ref-tenant", "cloudName": "ref-cloud",
                  "noCmdbVersion": "v2", "description": "Reference environment"},
    "envTemplate": {
        "name": "bss-template",
        "artifact": "bss-template:1.0",
        "envSpecificParamsets": {"bss": ["bss-db", "bss-tuning"]},
        "envSpecificE2EParamsets": {"bss": ["bss-e2e"]},
        "sharedMasterCredentialFiles": ["bss-creds"],
        "sharedTemplateVariables": ["site-vars"],
    },
    "generatedVersions": {"generateEnvironmentLatestVersion": "bss-template:1.0"},
}

NAME_KEEP = {"name": {"type": "string", "x-export-rule": "keep"}}


@pytest.fixture
def schemas_dir(tmp_path):
    root = tmp_path / "export-schemas"
    write_json(root / "paramSets" / "bss-tuning.json", {
        "type": "object", "x-export-rule": "require",
        "properties": {**NAME_KEEP, "parameters": {"type": "object", "properties": {
            "replicas": {"x-export-rule": "keep"}, "timeout": {"x-export-rule": "keep"},
            "cpuLimit": {"x-export-rule": "keep"}, "apiUrl": {"x-export-rule": "require"},
            "apiToken": {"x-export-rule": "require"}}}},
    })
    write_json(root / "paramSets" / "bss-db.json", {
        "type": "object", "x-export-rule": "require",
        "properties": {**NAME_KEEP, "parameters": {"properties": {"DB_POOL": {"x-export-rule": "keep"}}}},
    })
    write_json(root / "paramSets" / "bss-cache.json", {"x-export-rule": "keep"})
    write_json(root / "credentials" / "bss-creds.json", {"properties": {"db-admin": {"properties": {
        "type": {"x-export-rule": "keep"}, "data": {"x-export-rule": "require"}}}}})
    return root


@pytest.fixture
def source(tmp_path):
    repo = make_repo(tmp_path / "source")
    env = repo / "environments" / "ref-cluster" / "ref-env"
    write_yaml(env / "Inventory" / "env_definition.yml", SOURCE_ENV_DEF)
    write_yaml(env / "Inventory" / "parameters" / "bss-tuning.yml",
               {"name": "bss-tuning", "parameters": {"replicas": 2, "timeout": 30, "apiUrl": "https://api.ref"}})
    write_yaml(env / "Inventory" / "credentials" / "bss-creds.yml",
               {"db-admin": {"type": "usernamePassword", "data": {"username": "admin", "password": "ref-pass"}}})
    write_yaml(repo / "environments" / "ref-cluster" / "parameters" / "bss-db.yml",
               {"name": "bss-db", "parameters": {"DB_HOST": "db.ref.local", "DB_POOL": 50}})
    write_yaml(repo / "environments" / "configuration" / "site-vars.yml", {"SITE_DOMAIN": "ref.example"})
    write_yaml(tmp_path / "env-template" / "parameters" / "bss-e2e.yml", {"name": "bss-e2e", "parameters": {}})
    git_commit_all(repo)
    return repo


@pytest.fixture
def target(tmp_path):
    repo = make_repo(tmp_path / "target")
    write_yaml(repo / "environments" / "onsite-cluster" / "parameters" / "bss-db.yml",
               {"name": "bss-db", "parameters": {"DB_HOST": "db.onsite.local", "DB_POOL": 40}})
    return repo


def export(source, schemas_dir, tmp_path):
    template, diagnostics = export_template(source, "ref-cluster", "ref-env", schemas_dir, tmp_path / "env-template")
    return template, diagnostics


def run_cli(monkeypatch, *args):
    get_envgene_config_yaml.cache_clear()
    monkeypatch.setenv("CI_PROJECT_DIR", "unset")  # restored after the test; the CLI sets its own value
    monkeypatch.setenv("ENV_NAMES", "unset")
    return main([str(arg) for arg in args])


EXPECTED_TEMPLATE_SPEC = {
    "envDefinition": {"content": {
        "inventory": {"tenantName": N, "cloudName": N, "noCmdbVersion": "v2"},
        "envTemplate": {
            "name": "bss-template",
            "artifact": N,
            "envSpecificParamsets": {"bss": ["bss-db", "bss-tuning"]},
            "envSpecificE2EParamsets": {"bss": ["bss-e2e"]},
            "sharedMasterCredentialFiles": ["bss-creds"],
            "sharedTemplateVariables": ["site-vars"],
        },
    }},
    "paramSets": [
        {"name": "bss-db", "place": "cluster",
         "content": {"name": "bss-db", "parameters": {"DB_HOST": N, "DB_POOL": 50}}},
        {"name": "bss-tuning", "place": "env",
         "content": {"name": "bss-tuning", "parameters": {"replicas": 2, "timeout": 30, "apiUrl": N}}},
    ],
    "credentials": [
        {"name": "bss-creds", "place": "env",
         "content": {"db-admin": {"type": "usernamePassword", "data": {"username": N, "password": N}}}},
    ],
    "sharedTemplateVariables": [
        {"name": "site-vars", "place": "site", "content": {"SITE_DOMAIN": N}},
    ],
    "fromEnvironmentTemplate": ["bss-e2e"],
}


def test_export(source, schemas_dir, tmp_path):
    template, diagnostics = export(source, schemas_dir, tmp_path)

    assert template["apiVersion"] == "v1"
    assert template["kind"] == "InventoryTemplate"
    assert template["metadata"]["name"] == "ref-env"
    assert template["metadata"]["source"].startswith("ref-cluster/ref-env@")
    assert template["spec"] == EXPECTED_TEMPLATE_SPEC
    assert diagnostics.warnings == [
        "sharedTemplateVariables/site-vars: export schema not found, rule 'require' applied to all parameters"]


def test_export_fails_with_all_errors_and_writes_nothing(source, schemas_dir, tmp_path, monkeypatch):
    env_def = copy.deepcopy(SOURCE_ENV_DEF)
    env_def["inventory"]["deployer"] = "cmdb"
    env_def["envTemplate"]["envSpecificParamsets"]["bss"].append("absent-ps")
    write_yaml(source / "environments" / "ref-cluster" / "ref-env" / "Inventory" / "env_definition.yml", env_def)
    write_json(schemas_dir / "credentials" / "bss-creds.json",
               {"properties": {"db-admin": {"properties": {"data": {"x-export-rule": "keep"}}}}})

    with pytest.raises(ValidationError) as error:
        export(source, schemas_dir, tmp_path)
    message = str(error.value)
    assert "inventory.deployer is set" in message
    assert "paramSets/absent-ps is referenced in env_definition.yml but not found" in message
    assert "rule 'keep' is not allowed for credential value 'db-admin.data.username'" in message

    output = tmp_path / "template.yml"
    assert run_cli(monkeypatch, "export", "--repo", source, "--env", "ref-cluster/ref-env",
                   "--schemas-dir", schemas_dir, "--output", output) == 1
    assert not output.exists()


def test_paramset_only_in_environment_template_is_an_error_without_template_dir(source, schemas_dir):
    with pytest.raises(ValidationError, match="paramSets/bss-e2e is referenced"):
        export_template(source, "ref-cluster", "ref-env", schemas_dir)


EXPECTED_GENERATE = {
    "envDefinition": {"action": "create", "content": EXPECTED_TEMPLATE_SPEC["envDefinition"]["content"]},
    "paramSets": [{"action": "create", "place": "env", "name": "bss-tuning",
                   "content": {"name": "bss-tuning", "parameters": {"replicas": 2, "timeout": 30, "apiUrl": N}}}],
    "credentials": [{"action": "create", "place": "env", "name": "bss-creds",
                     "content": {"db-admin": {"type": "usernamePassword",
                                              "data": {"username": N, "password": N}}}}],
    "sharedTemplateVariables": [{"action": "create", "place": "site", "name": "site-vars",
                                 "content": {"SITE_DOMAIN": N}}],
}

EXPECTED_UPDATE = {
    "envDefinition": {"action": "merge", "content": {
        "envTemplate": {"envSpecificParamsets": {"bss": ["bss-db", "bss-tuning", "bss-cache"]}}}},
    "paramSets": [
        {"action": "merge", "place": "cluster", "name": "bss-db", "content": {"parameters": {"DB_POOL": 60}}},
        {"action": "merge", "place": "env", "name": "bss-tuning",
         "content": {"parameters": {"replicas": 3, "cpuLimit": 2, "apiToken": N}}},
        {"action": "create", "place": "env", "name": "bss-cache",
         "content": {"name": "bss-cache", "parameters": {"CACHE_TTL": 300}}},
    ],
}


def test_generate_then_update(source, target, schemas_dir, tmp_path, monkeypatch):
    template_path = tmp_path / "template.yml"
    content_path = tmp_path / "content.json"
    target_env = target / "environments" / "onsite-cluster" / "bss-prod" / "Inventory"
    common = ["--repo", target, "--env", "onsite-cluster/bss-prod", "--schemas-dir", schemas_dir,
              "--template", template_path, "--output", content_path]

    # export through the CLI
    assert run_cli(monkeypatch, "export", "--repo", source, "--env", "ref-cluster/ref-env",
                   "--schemas-dir", schemas_dir, "--env-template-dir", tmp_path / "env-template",
                   "--output", template_path) == 0
    assert read_yaml_file(template_path)["spec"] == EXPECTED_TEMPLATE_SPEC

    # generate: shared bss-db already exists on the cluster level and is skipped
    result = plan(Command.GENERATE, read_yaml_file(template_path), target, "onsite-cluster", "bss-prod", schemas_dir)
    assert result.content == EXPECTED_GENERATE
    assert result.diagnostics.warnings == [
        "paramSets/bss-db: shared object already exists at level cluster and is skipped: "
        f"{target / 'environments' / 'onsite-cluster' / 'parameters' / 'bss-db.yml'}. "
        "Template parameters missing in the file: none"]

    assert run_cli(monkeypatch, "generate", *common) == 0
    assert json.loads(content_path.read_text()) == EXPECTED_GENERATE
    env_def = read_yaml_file(target_env / "env_definition.yml")
    assert env_def == EXPECTED_TEMPLATE_SPEC["envDefinition"]["content"]
    assert read_yaml_file(target_env / "parameters" / "bss-tuning.yml")["parameters"]["apiUrl"] == N
    assert read_yaml_file(target / "environments" / "shared_template_variables" / "site-vars.yml") == {
        "SITE_DOMAIN": N}
    assert read_yaml_file(target / "environments" / "onsite-cluster" / "parameters" / "bss-db.yml")[
        "parameters"]["DB_POOL"] == 40

    # the build is blocked until envgeneNullValue is replaced in env_definition.yml
    with pytest.raises(ValidationError, match="inventory.tenantName, inventory.cloudName, envTemplate.artifact"):
        validate_env_definition_has_no_null_values(env_def, "env_definition.yml")

    # repeated generate fails and changes nothing
    assert run_cli(monkeypatch, "generate", *common) == 1

    # the engineer sets the environment specific values
    env_def["inventory"].update(tenantName="onsite-tenant", cloudName="onsite-cloud")
    env_def["envTemplate"]["artifact"] = "bss-template:1.1"
    write_yaml(target_env / "env_definition.yml", env_def)
    validate_env_definition_has_no_null_values(env_def, "env_definition.yml")
    write_yaml(target_env / "parameters" / "bss-tuning.yml", {"name": "bss-tuning", "parameters": {
        "replicas": 2, "timeout": 30, "apiUrl": "https://api.onsite", "localFlag": True}})
    write_yaml(target_env / "credentials" / "bss-creds.yml",
               {"db-admin": {"type": "usernamePassword", "data": {"username": "u", "password": "p"}}})
    write_yaml(target / "environments" / "shared_template_variables" / "site-vars.yml",
               {"SITE_DOMAIN": "onsite.example"})

    # changes in the source environment
    source_env = source / "environments" / "ref-cluster" / "ref-env" / "Inventory"
    write_yaml(source_env / "parameters" / "bss-tuning.yml", {"name": "bss-tuning", "parameters": {
        "replicas": 3, "cpuLimit": 2, "apiUrl": "https://api.ref", "apiToken": "ref-token"}})
    write_yaml(source / "environments" / "ref-cluster" / "parameters" / "bss-db.yml",
               {"name": "bss-db", "parameters": {"DB_HOST": "db.ref.local", "DB_POOL": 60}})
    write_yaml(source_env / "parameters" / "bss-cache.yml", {"name": "bss-cache", "parameters": {"CACHE_TTL": 300}})
    source_def = copy.deepcopy(SOURCE_ENV_DEF)
    source_def["envTemplate"]["envSpecificParamsets"]["bss"].append("bss-cache")
    write_yaml(source_env / "env_definition.yml", source_def)
    git_commit_all(source)
    assert run_cli(monkeypatch, "export", "--repo", source, "--env", "ref-cluster/ref-env",
                   "--schemas-dir", schemas_dir, "--env-template-dir", tmp_path / "env-template",
                   "--output", template_path) == 0

    assert run_cli(monkeypatch, "update", *common) == 0
    assert json.loads(content_path.read_text()) == EXPECTED_UPDATE

    tuning = read_yaml_file(target_env / "parameters" / "bss-tuning.yml")["parameters"]
    assert tuning == {"replicas": 3, "timeout": 30, "apiUrl": "https://api.onsite", "localFlag": True,
                      "cpuLimit": 2, "apiToken": N}
    assert read_yaml_file(target / "environments" / "onsite-cluster" / "parameters" / "bss-db.yml")[
        "parameters"] == {"DB_HOST": "db.onsite.local", "DB_POOL": 60}
    assert read_yaml_file(target_env / "parameters" / "bss-cache.yml")["parameters"] == {"CACHE_TTL": 300}
    env_def = read_yaml_file(target_env / "env_definition.yml")
    assert env_def["inventory"]["tenantName"] == "onsite-tenant"
    assert env_def["envTemplate"]["artifact"] == "bss-template:1.1"
    assert read_yaml_file(target_env / "credentials" / "bss-creds.yml")["db-admin"]["data"] == {
        "username": "u", "password": "p"}

    # repeated update with the same template: no changes
    result = plan(Command.UPDATE, read_yaml_file(template_path), target, "onsite-cluster", "bss-prod", schemas_dir)
    assert result.content == {}
