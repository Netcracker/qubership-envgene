"""HLD examples (docs/analysis/inventory-template.md): export of ref-cluster/ref-env, then a new and an existing
onsite-cluster/bss-prod in another repo.

Creating a new environment with Inventory values is covered in test_inventory_template.py.
"""
import shutil
from pathlib import Path

import pytest
import yaml

from inventory_template.__main__ import main
from inventory_template.models import ENVGENE_NULL_VALUE as N
from helpers import git_commit_all, make_repo, read_yaml_file, write_yaml

SOURCE_ENV_DEF = {
    "inventory": {"environmentName": "ref-env", "tenantName": "ref-tenant", "cloudName": "ref-cloud",
                  "noCmdbVersion": "v2", "description": "Reference environment"},
    "envTemplate": {
        "name": "bss-template",
        "artifact": "bss-template:1.0",
        "envSpecificParamsets": {"bss": ["bss-db", "bss-tuning"]},
        "sharedMasterCredentialFiles": ["bss-creds"],
        "sharedTemplateVariables": ["site-vars"],
    },
    "generatedVersions": {"generateEnvironmentLatestVersion": "bss-template:1.0"},
}


def export_schema(object_type, name, spec):
    return {"apiVersion": "v1", "kind": "InventoryExportSchema",
            "metadata": {"objectType": object_type, "name": name}, "spec": spec}


NAME = "bss-business"


@pytest.fixture
def workspace(tmp_path):
    """Template repository with the export schemas of the template bss-business."""
    root = tmp_path / "template-repo"
    schemas = template_folder(root) / "schemas"
    write_yaml(schemas / "parameters" / "bss-tuning.yml", export_schema("ParameterSet", "bss-tuning", {
        "_rule": "require", "version": "exclude", "name": "keep",
        "parameters": {"replicas": "keep", "timeout": "keep", "cpuLimit": "keep",
                       "apiUrl": {"_rule": "require", "_description": "Public API URL of the environment"},
                       "apiToken": "require"}}))
    write_yaml(schemas / "parameters" / "bss-db.yml", export_schema("ParameterSet", "bss-db", {
        "_rule": "require", "version": "exclude", "name": "keep", "parameters": {"DB_POOL": "keep"}}))
    write_yaml(schemas / "parameters" / "bss-cache.yml", export_schema("ParameterSet", "bss-cache",
                                                                      {"_rule": "keep"}))
    write_yaml(schemas / "credentials" / "bss-creds.yml", export_schema("Shared Credentials File", "bss-creds", {
        "db-admin": {"data": {"username": "require", "password": "require"}}}))
    return root


@pytest.fixture
def source(tmp_path):
    repo = make_repo(tmp_path / "source")
    env = repo / "environments" / "ref-cluster" / "ref-env"
    write_yaml(env / "Inventory" / "env_definition.yml", SOURCE_ENV_DEF)
    write_yaml(env / "Inventory" / "parameters" / "bss-tuning.yml",
               {"version": 1, "name": "bss-tuning",
                "parameters": {"replicas": 2, "timeout": 30, "apiUrl": "https://api.ref"}})
    write_yaml(env / "Inventory" / "credentials" / "bss-creds.yml",
               {"db-admin": {"type": "usernamePassword", "data": {"username": "admin", "password": "ref-pass"}}})
    write_yaml(repo / "environments" / "ref-cluster" / "parameters" / "bss-db.yml",
               {"version": 1, "name": "bss-db", "parameters": {"DB_HOST": "db.ref.local", "DB_POOL": 50}})
    write_yaml(repo / "environments" / "configuration" / "site-vars.yml", {"SITE_DOMAIN": "ref.example"})
    git_commit_all(repo)
    return repo


@pytest.fixture
def target(tmp_path):
    repo = make_repo(tmp_path / "target")
    write_yaml(repo / "environments" / "onsite-cluster" / "parameters" / "bss-db.yml",
               {"name": "bss-db", "parameters": {"DB_HOST": "db.onsite.local", "DB_POOL": 40}})
    return repo


def source_env(source):
    return source / "environments" / "ref-cluster" / "ref-env"


def target_env(target):
    return target / "environments" / "onsite-cluster" / "bss-prod"


def template_folder(template_repo):
    return template_repo / "templates" / "inventory_templates" / NAME


def export(source, workspace):
    return main(["generate-inventory-template", "--env", str(source_env(source)),
                 "--template-repo", str(workspace), "--name", NAME])


def generate_env(target, workspace):
    return main(["generate-env", "--env", str(target_env(target)), "--template-repo", str(workspace), "--name", NAME])


def template_file(workspace):
    return template_folder(workspace) / f"{NAME}.yml"


def read_tree(root: Path) -> dict[str, str]:
    return {path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
            for path in sorted(root.rglob("*")) if path.is_file()}


def test_export_applies_the_rules_and_does_not_transfer_reference_values(source, workspace):
    assert export(source, workspace) == 0

    text = template_file(workspace).read_text(encoding="utf-8")
    template = yaml.safe_load(text)
    assert template["metadata"]["name"] == NAME
    assert template["metadata"]["source"].startswith("ref-cluster/ref-env@")
    assert template["spec"] == {
        "envDefinition": {"content": {
            "inventory": {"noCmdbVersion": N},
            "envTemplate": {"name": N, "artifact": N,
                            "envSpecificParamsets": {"bss": ["bss-db", "bss-tuning"]},
                            "sharedMasterCredentialFiles": ["bss-creds"],
                            "sharedTemplateVariables": ["site-vars"]},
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
        "sharedTemplateVariables": [{"name": "site-vars", "place": "site", "content": {"SITE_DOMAIN": N}}],
    }
    assert "# Public API URL of the environment" in text
    for reference_value in ("ref-pass", "https://api.ref", "db.ref.local", "ref.example", "ref-tenant"):
        assert reference_value not in text


def test_export_reports_all_errors_and_writes_nothing(source, workspace, capsys):
    env_def = dict(SOURCE_ENV_DEF, envTemplate={**SOURCE_ENV_DEF["envTemplate"],
                                                "envSpecificParamsets": {"bss": ["bss-db", "bss-tuning", "absent"]}})
    write_yaml(source_env(source) / "Inventory" / "env_definition.yml", env_def)
    write_yaml(template_folder(workspace) / "schemas" / "credentials" / "bss-creds.yml", export_schema(
        "Shared Credentials File", "bss-creds", {"db-admin": {"data": {"username": "keep", "password": "require"}}}))

    assert export(source, workspace) != 0

    output = capsys.readouterr()
    report = output.out + output.err
    assert "absent" in report
    assert "rule 'keep' is not allowed for credential value 'db-admin.data.username'" in report
    assert not template_file(workspace).exists()


def set_values_by_hand(target):
    inventory = target_env(target) / "Inventory"
    env_def = read_yaml_file(inventory / "env_definition.yml")
    env_def["inventory"]["noCmdbVersion"] = "v2"
    env_def["envTemplate"].update({"name": "bss-template", "artifact": "bss-template:2.0"})
    write_yaml(inventory / "env_definition.yml", env_def)
    tuning = read_yaml_file(inventory / "parameters" / "bss-tuning.yml")
    tuning["parameters"].update({"apiUrl": "https://bss.prod/api", "localFlag": True})
    write_yaml(inventory / "parameters" / "bss-tuning.yml", tuning)
    write_yaml(inventory / "credentials" / "bss-creds.yml",
               {"db-admin": {"type": "usernamePassword", "data": {"username": "prod", "password": "prod-pass"}}})
    write_yaml(target / "environments" / "configuration" / "site-vars.yml", {"SITE_DOMAIN": "prod.example"})


def change_reference(source):
    env = source_env(source)
    env_def = read_yaml_file(env / "Inventory" / "env_definition.yml")
    env_def["envTemplate"]["envSpecificParamsets"]["bss"].append("bss-cache")
    write_yaml(env / "Inventory" / "env_definition.yml", env_def)
    write_yaml(env / "Inventory" / "parameters" / "bss-tuning.yml",
               {"version": 2, "name": "bss-tuning",
                "parameters": {"replicas": 3, "cpuLimit": 2, "apiUrl": "https://api.ref", "apiToken": "ref-token"}})
    write_yaml(env / "Inventory" / "parameters" / "bss-cache.yml", {"name": "bss-cache", "parameters": {"TTL": 60}})
    write_yaml(source / "environments" / "ref-cluster" / "parameters" / "bss-db.yml",
               {"version": 1, "name": "bss-db", "parameters": {"DB_HOST": "db.ref.local", "DB_POOL": 60}})
    git_commit_all(source)


def test_new_environment_does_not_change_existing_shared_object(source, workspace, target):
    assert export(source, workspace) == 0

    assert generate_env(target, workspace) == 0

    inventory = target_env(target) / "Inventory"
    assert read_yaml_file(inventory / "env_definition.yml")["envTemplate"]["name"] == N
    assert read_yaml_file(inventory / "parameters" / "bss-tuning.yml")["parameters"] == {
        "replicas": 2, "timeout": 30, "apiUrl": N}
    assert read_yaml_file(inventory / "credentials" / "bss-creds.yml") == {
        "db-admin": {"type": "usernamePassword", "data": {"username": N, "password": N}}}
    assert read_yaml_file(target / "environments" / "configuration" / "site-vars.yml") == {"SITE_DOMAIN": N}
    assert read_yaml_file(target / "environments" / "onsite-cluster" / "parameters" / "bss-db.yml") == {
        "name": "bss-db", "parameters": {"DB_HOST": "db.onsite.local", "DB_POOL": 40}}


def test_existing_environment_is_updated_from_a_new_template(source, workspace, target):
    assert export(source, workspace) == 0
    assert generate_env(target, workspace) == 0
    set_values_by_hand(target)
    change_reference(source)
    assert export(source, workspace) == 0

    assert generate_env(target, workspace) == 0

    inventory = target_env(target) / "Inventory"
    env_def = read_yaml_file(inventory / "env_definition.yml")
    assert env_def["envTemplate"]["name"] == "bss-template"
    assert env_def["envTemplate"]["artifact"] == "bss-template:2.0"
    assert env_def["envTemplate"]["envSpecificParamsets"] == {"bss": ["bss-db", "bss-tuning", "bss-cache"]}
    assert read_yaml_file(inventory / "parameters" / "bss-tuning.yml")["parameters"] == {
        "replicas": 3, "timeout": 30, "apiUrl": "https://bss.prod/api", "localFlag": True,
        "cpuLimit": 2, "apiToken": N}
    assert read_yaml_file(target / "environments" / "onsite-cluster" / "parameters" / "bss-db.yml")["parameters"] == {
        "DB_HOST": "db.onsite.local", "DB_POOL": 60}
    assert read_yaml_file(inventory / "parameters" / "bss-cache.yml") == {"name": "bss-cache",
                                                                         "parameters": {"TTL": 60}}
    assert read_yaml_file(inventory / "credentials" / "bss-creds.yml")["db-admin"]["data"] == {
        "username": "prod", "password": "prod-pass"}
    assert read_yaml_file(target / "environments" / "configuration" / "site-vars.yml") == {
        "SITE_DOMAIN": "prod.example"}

    files = read_tree(target)
    assert generate_env(target, workspace) == 0
    assert read_tree(target) == files


def test_merge_into_encrypted_credentials_file_is_an_error(source, workspace, target, capsys):
    assert export(source, workspace) == 0
    assert generate_env(target, workspace) == 0
    creds = target_env(target) / "Inventory" / "credentials" / "bss-creds.yml"
    creds.write_text("db-admin:\n  type: usernamePassword\n  data:\n    username: ENC[AES256_GCM,data:abc]\n"
                     "sops:\n  mac: ENC[x]\n", encoding="utf-8")
    encrypted = creds.read_text(encoding="utf-8")

    assert generate_env(target, workspace) != 0

    output = capsys.readouterr()
    assert "the file is encrypted with SOPS, decrypt it first" in output.out + output.err
    assert creds.read_text(encoding="utf-8") == encrypted


def test_environment_from_the_artifact_needs_no_export_schemas(source, workspace, target, tmp_path):
    assert export(source, workspace) == 0
    artifact = tmp_path / "artifact" / NAME
    artifact.mkdir(parents=True)
    (artifact / f"{NAME}.yml").write_text(template_file(workspace).read_text(encoding="utf-8"), encoding="utf-8")
    from_folder = tmp_path / "from-folder"
    shutil.copytree(target, from_folder)

    assert main(["generate-env", "--env", str(target_env(target)), "--template", str(artifact / f"{NAME}.yml")]) == 0
    assert generate_env(from_folder, workspace) == 0

    assert read_tree(target) == read_tree(from_folder)
    tuning = (target_env(target) / "Inventory" / "parameters" / "bss-tuning.yml").read_text(encoding="utf-8")
    assert "# Public API URL of the environment" in tuning


def test_regeneration_reports_new_parameters_and_stale_rules(source, workspace, capsys):
    assert export(source, workspace) == 0
    change_reference(source)
    capsys.readouterr()

    assert export(source, workspace) == 0

    report = capsys.readouterr().out
    assert "new since the previous template: parameters.cpuLimit, parameters.apiToken" in report
    assert "new object" in report
    assert "schema parameters/bss-tuning.yml: not in the reference environment (removed or renamed?): " \
           "parameters.timeout" in report


def test_regeneration_warns_about_a_schema_without_object_and_another_reference(source, workspace, tmp_path,
                                                                               capsys):
    assert export(source, workspace) == 0
    other = make_repo(tmp_path / "other")
    shutil.copytree(source_env(source), other / "environments" / "ref-cluster" / "other-env")
    shutil.copytree(source / "environments" / "ref-cluster" / "parameters", other / "environments" / "ref-cluster"
                    / "parameters")
    shutil.copytree(source / "environments" / "configuration", other / "environments" / "configuration")
    capsys.readouterr()

    assert main(["generate-inventory-template", "--env", str(other / "environments" / "ref-cluster" / "other-env"),
                 "--template-repo", str(workspace), "--name", NAME]) == 0

    report = capsys.readouterr().out
    assert f"Inventory Template '{NAME}' was exported from ref-cluster/ref-env, " \
           f"now from ref-cluster/other-env" in report
    assert "schema parameters/bss-cache.yml: the object is not in the reference environment" in report


def test_keep_parameter_with_null_value_in_the_reference_is_an_error(source, workspace, capsys):
    write_yaml(source_env(source) / "Inventory" / "parameters" / "bss-tuning.yml",
               {"version": 1, "name": "bss-tuning", "parameters": {"replicas": N, "apiUrl": "https://api.ref"}})

    assert export(source, workspace) != 0

    output = capsys.readouterr()
    assert "parameter 'parameters.replicas' has the rule 'keep' but its value in the reference environment is " \
           "envgeneNullValue" in output.out + output.err
    assert not template_file(workspace).exists()


@pytest.mark.parametrize("name", ["BSS", "bss_business", "bss--business", "-bss", "bss/business", ""])
def test_template_name_is_validated(source, workspace, name, capsys):
    assert main(["init-schemas", "--env", str(source_env(source)), "--template-repo", str(workspace),
                 f"--name={name}"]) != 0

    output = capsys.readouterr()
    assert "the Inventory Template name must contain lowercase Latin letters" in output.out + output.err


def test_generate_env_takes_either_a_template_file_or_a_template_folder(source, workspace, target, capsys):
    assert export(source, workspace) == 0

    assert main(["generate-env", "--env", str(target_env(target)), "--template", str(template_file(workspace)),
                 "--template-repo", str(workspace), "--name", NAME]) != 0
    assert main(["generate-env", "--env", str(target_env(target))]) != 0

    output = capsys.readouterr()
    assert "pass either --template or --template-repo with --name, not both" in output.out + output.err
    assert "pass --template <file>, or --template-repo with --name" in output.out + output.err
