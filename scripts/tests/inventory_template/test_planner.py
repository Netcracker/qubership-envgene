import pytest

from envgenehelper.errors import ValidationError
from inventory_template.models import ENVGENE_NULL_VALUE as N, Command, ExportRule
from inventory_template.planner import compare, missing_paths, plan
from tests.inventory_template.conftest import make_repo, write_json, write_yaml

CLUSTER, ENV = "c1", "e1"


def template(env_def=None, **blocks):
    return {
        "apiVersion": "v1", "kind": "InventoryTemplate",
        "metadata": {"name": "ref", "source": "ref-c/ref-e@abc", "generatedAt": "2026-11-27T09:00:00Z"},
        "spec": {"envDefinition": {"content": env_def or {"envTemplate": {"name": "t", "artifact": N}}}, **blocks},
    }


@pytest.fixture
def repo(tmp_path):
    return make_repo(tmp_path / "repo")


@pytest.fixture
def schemas_dir(tmp_path):
    return tmp_path / "schemas"


def env_inventory(repo):
    return repo / "environments" / CLUSTER / ENV / "Inventory"


def existing_env(repo, env_def=None):
    write_yaml(env_inventory(repo) / "env_definition.yml", env_def or {"envTemplate": {"name": "t"}})
    return repo


def test_compare_keep_require_and_target_only_parameters():
    rules = {("a",): ExportRule.KEEP, ("b",): ExportRule.KEEP, ("c",): ExportRule.KEEP,
             ("d",): ExportRule.REQUIRE, ("e",): ExportRule.REQUIRE, ("m", "x"): ExportRule.KEEP}
    changes = compare({"a": 1, "b": 2, "c": [1, 2], "d": N, "e": N, "m": {"x": 1}},
                      {"a": 1, "b": 3, "c": [1], "d": "set", "m": {"y": 5}, "only": True},
                      lambda path: rules[path])
    assert changes.merge == {"b": 2, "c": [1, 2], "e": N, "m": {"x": 1}}
    assert changes.overwritten == [("b",), ("c",)]
    assert changes.added_nulls == [("e",)]


def test_compare_keep_overwrites_null_in_target_and_require_keeps_null():
    changes = compare({"k": 1, "r": N}, {"k": N, "r": N}, lambda p: ExportRule.KEEP if p == ("k",) else
                      ExportRule.REQUIRE)
    assert changes.merge == {"k": 1}


def test_missing_paths():
    assert missing_paths({"a": {"b": 1, "c": 2}, "d": 1, "e": {}}, {"a": {"b": 0}, "e": {"x": 1}}) == [
        ("a", "c"), ("d",)]


def test_template_format_is_validated(repo, schemas_dir):
    broken = template()
    broken["kind"] = "Other"
    broken["spec"]["paramSets"] = [{"name": "ps", "place": "region", "content": {}}]
    with pytest.raises(ValidationError) as error:
        plan(Command.GENERATE, broken, repo, CLUSTER, ENV, schemas_dir)
    assert "at 'kind'" in str(error.value)
    assert "at 'spec.paramSets.0.place'" in str(error.value)


def test_generate_requires_absent_environment_and_update_requires_existing(repo, schemas_dir):
    with pytest.raises(ValidationError, match="environment c1/e1 not found"):
        plan(Command.UPDATE, template(), repo, CLUSTER, ENV, schemas_dir)
    existing_env(repo)
    with pytest.raises(ValidationError, match="environment c1/e1 already exists"):
        plan(Command.GENERATE, template(), repo, CLUSTER, ENV, schemas_dir)


def test_references_must_be_resolvable(repo, schemas_dir):
    env_def = {"envTemplate": {"name": "t", "envSpecificParamsets": {"ns": ["in-template", "in-repo", "from-et",
                                                                          "absent"]},
                               "sharedMasterCredentialFiles": ["absent-creds"]}}
    write_yaml(repo / "environments" / CLUSTER / "parameters" / "in-repo.yml", {"name": "in-repo"})
    tpl = template(env_def, paramSets=[{"name": "in-template", "place": "env", "content": {"name": "in-template"}}],
                   fromEnvironmentTemplate=["from-et"])
    with pytest.raises(ValidationError) as error:
        plan(Command.GENERATE, tpl, repo, CLUSTER, ENV, schemas_dir)
    message = str(error.value)
    assert "paramSets/absent is referenced in the template" in message
    assert "credentials/absent-creds is referenced in the template" in message
    assert "in-repo" not in message and "from-et" not in message


def test_object_only_on_another_level_is_an_error(repo, schemas_dir):
    existing_env(repo)
    write_yaml(repo / "environments" / "parameters" / "ps.yml", {"name": "ps"})
    write_yaml(repo / "environments" / CLUSTER / "Credentials" / "creds.yml", {})
    tpl = template(paramSets=[{"name": "ps", "place": "cluster", "content": {"name": "ps"}}],
                   credentials=[{"name": "creds", "place": "cluster", "content": {}}])
    with pytest.raises(ValidationError) as error:
        plan(Command.UPDATE, tpl, repo, CLUSTER, ENV, schemas_dir)
    message = str(error.value)
    assert "paramSets/ps: the file exists in another location" in message and "(level site)" in message
    assert "credentials/creds: the file exists in another location" in message
    assert not (repo / "environments" / CLUSTER / "parameters").exists()


def test_generate_fails_when_env_level_file_already_exists(repo, schemas_dir):
    write_yaml(env_inventory(repo) / "parameters" / "ps.yml", {"name": "ps"})
    tpl = template(paramSets=[{"name": "ps", "place": "env", "content": {"name": "ps"}}])
    with pytest.raises(ValidationError, match="the file already exists in the new environment"):
        plan(Command.GENERATE, tpl, repo, CLUSTER, ENV, schemas_dir)


def test_generate_skips_shared_object_and_lists_missing_parameters(repo, schemas_dir):
    write_yaml(repo / "environments" / CLUSTER / "parameters" / "ps.yml", {"name": "ps", "parameters": {"a": 1}})
    tpl = template(paramSets=[{"name": "ps", "place": "cluster",
                               "content": {"name": "ps", "parameters": {"a": 2, "b": N}}}])
    result = plan(Command.GENERATE, tpl, repo, CLUSTER, ENV, schemas_dir)
    assert "paramSets" not in result.content
    assert result.diagnostics.warnings[0].endswith("Template parameters missing in the file: parameters.b")


def test_update_credentials_compares_by_presence_and_overwrites_type(repo, schemas_dir):
    existing_env(repo)
    write_yaml(env_inventory(repo) / "credentials" / "creds.yml", {
        "db": {"type": "secret", "data": {"secret": "ENC[AES256_GCM,data:abc]"}},
        "local": {"type": "secret", "data": {"secret": "x"}},
        "sops": {"mac": "ENC[x]"}})
    tpl = template(credentials=[{"name": "creds", "place": "env", "content": {
        "db": {"type": "usernamePassword", "data": {"secret": N, "username": N}},
        "new": {"type": "secret", "data": {"secret": N}}}}])
    result = plan(Command.UPDATE, tpl, repo, CLUSTER, ENV, schemas_dir)
    assert result.content["credentials"] == [{"action": "merge", "place": "env", "name": "creds", "content": {
        "db": {"type": "usernamePassword", "data": {"username": N}},
        "new": {"type": "secret", "data": {"secret": N}}}}]


def test_update_keeps_extra_namespace_and_warns_about_orphans(repo, schemas_dir):
    existing_env(repo, {"envTemplate": {"name": "t", "envSpecificParamsets": {"bss": ["a", "old"],
                                                                           "extra": ["x"]}}})
    for name in ("a", "old", "x"):
        write_yaml(env_inventory(repo) / "parameters" / f"{name}.yml", {"name": name})
    tpl = template({"envTemplate": {"name": "t", "envSpecificParamsets": {"bss": ["a"]}}},
                   paramSets=[{"name": "a", "place": "env", "content": {"name": "a"}}])
    write_json(schemas_dir / "paramSets" / "a.json", {"x-export-rule": "keep"})
    result = plan(Command.UPDATE, tpl, repo, CLUSTER, ENV, schemas_dir)
    assert result.content == {"envDefinition": {"action": "merge", "content": {
        "envTemplate": {"envSpecificParamsets": {"bss": ["a"]}}}}}
    assert result.diagnostics.warnings == [
        "paramSets/old is no longer referenced in env_definition.yml; the file is not deleted"]


def test_require_on_a_list_breaks_the_object_schema(repo, schemas_dir):
    """A ParameterSet `applications` list exported with `require` becomes envgeneNullValue."""
    tpl = template(paramSets=[{"name": "ps", "place": "env", "content": {"name": "ps", "applications": N}}])
    with pytest.raises(ValidationError, match="does not match env-inventory-content.schema.json"):
        plan(Command.GENERATE, tpl, repo, CLUSTER, ENV, schemas_dir)
