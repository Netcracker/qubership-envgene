import pytest

from inventory_template.models import ENVGENE_NULL_VALUE as N, CommandFailed, EnvLocation, ExportRule
from inventory_template.planner import compare, missing_paths, plan
from inventory_template.rules import SchemaDirRules
from helpers import make_repo, write_yaml

CLUSTER, ENV = "c1", "e1"


def template(env_def=None, **blocks):
    return {
        "apiVersion": "v1", "kind": "InventoryTemplate",
        "metadata": {"name": "ref", "source": "ref-c/ref-e@abc", "generatedAt": "2026-11-27T09:00:00Z"},
        "spec": {"envDefinition": {"content": env_def or {"envTemplate": {"name": "t", "artifact": N}}}, **blocks},
    }


def schema(name, spec):
    return {"apiVersion": "v1", "kind": "InventoryExportSchema",
            "metadata": {"objectType": "ParameterSet", "name": name}, "spec": spec}


@pytest.fixture
def repo(tmp_path):
    root = make_repo(tmp_path / "repo")
    (root / "environments").mkdir()
    return root


@pytest.fixture
def schemas_dir(tmp_path):
    path = tmp_path / "schemas"
    path.mkdir()
    return path


def run_plan(tpl, repo, schemas_dir):
    return plan(tpl, EnvLocation(repo, CLUSTER, ENV), SchemaDirRules(schemas_dir))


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
    with pytest.raises(CommandFailed) as error:
        run_plan(broken, repo, schemas_dir)
    assert "at 'kind'" in str(error.value)
    assert "at 'spec.paramSets.0.place'" in str(error.value)


def test_references_must_be_resolvable(repo, schemas_dir):
    env_def = {"envTemplate": {"name": "t", "envSpecificParamsets": {"ns": ["in-template", "in-repo", "absent"]},
                               "sharedMasterCredentialFiles": ["absent-creds"]}}
    write_yaml(repo / "environments" / CLUSTER / "parameters" / "in-repo.yml", {"name": "in-repo", "parameters": {}})
    tpl = template(env_def, paramSets=[{"name": "in-template", "place": "env",
                                        "content": {"name": "in-template", "parameters": {}}}])
    with pytest.raises(CommandFailed) as error:
        run_plan(tpl, repo, schemas_dir)
    message = str(error.value)
    assert "paramSets/absent is referenced in the template but is not in the template or in the repository" in message
    assert "credentials/absent-creds is referenced in the template" in message
    assert "in-repo" not in message and "in-template" not in message


def test_object_only_on_another_level_is_an_error(repo, schemas_dir):
    existing_env(repo)
    write_yaml(repo / "environments" / "parameters" / "ps.yml", {"name": "ps", "parameters": {}})
    write_yaml(repo / "environments" / "credentials" / "creds.yml", {})
    tpl = template(paramSets=[{"name": "ps", "place": "cluster", "content": {"name": "ps", "parameters": {}}}],
                   credentials=[{"name": "creds", "place": "cluster", "content": {}}])
    with pytest.raises(CommandFailed) as error:
        run_plan(tpl, repo, schemas_dir)
    message = str(error.value)
    assert "paramSets/ps: the file exists on another level" in message and "(level site)" in message
    assert "credentials/creds: the file exists on another level" in message
    assert not (repo / "environments" / CLUSTER / "parameters").exists()


def test_new_environment_fails_when_env_level_file_already_exists(repo, schemas_dir):
    write_yaml(env_inventory(repo) / "parameters" / "ps.yml", {"name": "ps", "parameters": {}})
    tpl = template(paramSets=[{"name": "ps", "place": "env", "content": {"name": "ps", "parameters": {}}}])
    with pytest.raises(CommandFailed, match="the file already exists in the new environment"):
        run_plan(tpl, repo, schemas_dir)


def test_new_environment_does_not_change_existing_shared_object(repo, schemas_dir):
    write_yaml(repo / "environments" / CLUSTER / "parameters" / "ps.yml", {"name": "ps", "parameters": {"a": 1}})
    tpl = template(paramSets=[{"name": "ps", "place": "cluster",
                               "content": {"name": "ps", "parameters": {"a": 2, "b": N}}}])
    result = run_plan(tpl, repo, schemas_dir)
    assert "paramSets" not in result.content
    shared = next(line for line in result.diagnostics.lines if line.subject.endswith("parameters/ps.yml"))
    assert "not changed" in shared.info
    assert any("in the template but not in the file: parameters.b" in warning for warning in shared.warnings)


def test_update_credentials_compares_by_presence_and_overwrites_type(repo, schemas_dir):
    existing_env(repo)
    write_yaml(env_inventory(repo) / "credentials" / "creds.yml", {
        "db": {"type": "secret", "data": {"secret": "x"}},
        "local": {"type": "secret", "data": {"secret": "x"}}})
    tpl = template(credentials=[{"name": "creds", "place": "env", "content": {
        "db": {"type": "usernamePassword", "data": {"secret": N, "username": N}},
        "new": {"type": "secret", "data": {"secret": N}}}}])
    result = run_plan(tpl, repo, schemas_dir)
    assert result.content["credentials"] == [{"action": "merge", "place": "env", "name": "creds", "content": {
        "db": {"type": "usernamePassword", "data": {"username": N}},
        "new": {"type": "secret", "data": {"secret": N}}}}]


def test_update_keeps_extra_namespace_and_warns_about_orphans(repo, schemas_dir):
    existing_env(repo, {"envTemplate": {"name": "t", "envSpecificParamsets": {"bss": ["a", "old"],
                                                                           "extra": ["x"]}}})
    for name in ("a", "old", "x"):
        write_yaml(env_inventory(repo) / "parameters" / f"{name}.yml", {"name": name, "parameters": {}})
    tpl = template({"envTemplate": {"name": "t", "envSpecificParamsets": {"bss": ["a"]}}},
                   paramSets=[{"name": "a", "place": "env", "content": {"name": "a", "parameters": {}}}])
    write_yaml(schemas_dir / "parameters" / "a.yml", schema("a", {"_rule": "keep"}))
    result = run_plan(tpl, repo, schemas_dir)
    assert result.content == {"envDefinition": {"action": "merge", "content": {
        "envTemplate": {"envSpecificParamsets": {"bss": ["a"]}}}}}
    assert result.diagnostics.warnings == [
        "paramSets/old is no longer referenced in env_definition.yml; its file is not deleted"]


def test_require_on_a_list_breaks_the_parameter_set_format(repo, schemas_dir):
    """A ParameterSet `applications` list exported with `require` becomes envgeneNullValue."""
    tpl = template(paramSets=[{"name": "ps", "place": "env", "content": {"name": "ps", "applications": N}}])
    with pytest.raises(CommandFailed, match="does not match the ParameterSet format at 'applications'"):
        run_plan(tpl, repo, schemas_dir)
