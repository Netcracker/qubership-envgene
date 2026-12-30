import pytest

from inventory_template.export_rules import (SHIPPED_ENV_DEFINITION_SCHEMA, ExportSchema, export_credentials,
                                             export_object, planning_rule_resolver)
from inventory_template.models import ENVGENE_NULL_VALUE as N, CliError, ExportRule
from inventory_template.rules import SchemaDirRules, load_schema_file
from helpers import write_yaml

SCHEMA = {
    "type": "object",
    "x-export-rule": "require",
    "properties": {
        "meta": {"type": "object", "x-export-rule": "exclude"},
        "parameters": {
            "type": "object",
            "properties": {
                "replicas": {"x-export-rule": "keep"},
                "apiUrl": {"x-export-rule": "require"},
                "nested": {"x-export-rule": "keep", "properties": {"secret": {"x-export-rule": "exclude"}}},
            },
        },
    },
}


def schema(root=SCHEMA):
    return ExportSchema(root, "test")


@pytest.mark.parametrize("path, expected", [
    (("parameters", "replicas"), ExportRule.KEEP),               # own rule
    (("parameters", "nested", "other"), ExportRule.KEEP),        # nearest parent's rule
    (("parameters", "nested", "secret"), ExportRule.EXCLUDE),    # own rule overrides the parent's
    (("parameters", "undescribed"), ExportRule.REQUIRE),         # schema root rule
    (("meta", "a", "b"), ExportRule.EXCLUDE),
])
def test_rule_resolution(path, expected):
    assert schema().rule_for(path) is expected


def test_no_rule_anywhere_returns_none():
    assert schema({"properties": {"a": {}}}).rule_for(("a",)) is None
    assert ExportSchema.missing().rule_for(("a",)) is None


def test_export_object_applies_rules_per_child_copies_empty_map_and_lists_as_a_whole():
    content = {
        "meta": {"owner": "x"},
        "parameters": {"replicas": 2, "apiUrl": "https://ref", "nested": {"secret": "s", "flag": True},
                       "list": [1, 2], "empty": {}, "nothing": None},
    }
    defaulted = []
    assert export_object(content, schema(), defaulted) == {
        "parameters": {"replicas": 2, "apiUrl": N, "nested": {"flag": True}, "list": N, "empty": {}, "nothing": N},
    }
    assert defaulted == []


def test_map_with_all_children_excluded_is_omitted():
    assert export_object({"meta": {"a": 1, "b": {"c": 2}}}, schema(), []) == {}


def test_parameters_without_rule_fall_back_to_require_and_are_reported():
    defaulted = []
    result = export_object({"a": {"b": 1}, "c": [1]}, ExportSchema.missing(), defaulted)
    assert result == {"a": {"b": N}, "c": N}
    assert defaulted == [("a", "b"), ("c",)]


def test_keep_value_equal_to_null_is_transferred():
    assert export_object({"parameters": {"replicas": N}}, schema(), []) == {"parameters": {"replicas": N}}


CRED_SCHEMA = {
    "properties": {
        "db-admin": {
            "x-export-rule": "exclude",
            "properties": {
                "type": {"x-export-rule": "exclude"},
                "data": {"x-export-rule": "require", "properties": {"token": {"x-export-rule": "exclude"}}},
            },
        },
        "bad": {"properties": {"data": {"x-export-rule": "keep"}}},
    }
}


def test_credentials_keep_id_type_and_data_names_and_drop_sops_block():
    content = {
        "db-admin": {"type": "usernamePassword", "data": {"username": "ENC[a]", "password": "ENC[b]", "token": "t"}},
        "sops": {"age": [], "mac": "ENC[x]"},
    }
    errors = []
    result = export_credentials(content, schema(CRED_SCHEMA), [], errors)
    assert result == {"db-admin": {"type": "usernamePassword", "data": {"username": N, "password": N}}}
    assert errors == []


def test_credentials_keep_on_data_value_is_an_error():
    errors = []
    export_credentials({"bad": {"type": "secret", "data": {"secret": "s"}}}, schema(CRED_SCHEMA), [], errors)
    assert errors == ["rule 'keep' is not allowed for credential value 'bad.data.secret'"]


def test_credentials_without_schema_become_structure_only():
    defaulted = []
    result = export_credentials({"c": {"type": "secret", "data": {"secret": "s"}}}, ExportSchema.missing(),
                                defaulted, [])
    assert result == {"c": {"type": "secret", "data": {"secret": N}}}
    assert defaulted == [("c", "data", "secret")]


def test_planning_rules_for_credentials():
    resolve = planning_rule_resolver(schema(CRED_SCHEMA), is_credentials=True)
    assert resolve(("db-admin", "type")) is ExportRule.KEEP
    assert resolve(("bad", "data", "secret")) is ExportRule.REQUIRE


def export_schema(name, spec):
    return {"apiVersion": "v1", "kind": "InventoryExportSchema",
            "metadata": {"objectType": "ParameterSet", "name": name}, "spec": spec}


def test_load_schema_from_object_directory_and_reject_unknown_rule(tmp_path):
    write_yaml(tmp_path / "parameters" / "ps.yml", export_schema("ps", {"_rule": "keep"}))
    write_yaml(tmp_path / "parameters" / "broken.yml", export_schema("broken", {"a": "source"}))
    rules = SchemaDirRules(tmp_path)
    assert rules.for_object("paramSets", "ps").rule_for(("x",)) is ExportRule.KEEP
    assert rules.for_object("paramSets", "absent").is_missing
    with pytest.raises(CliError, match="unknown rule 'source'"):
        load_schema_file(tmp_path / "parameters" / "broken.yml")


def test_env_definition_schema_falls_back_to_the_shipped_one(tmp_path):
    shipped = SchemaDirRules(tmp_path).env_definition()
    assert shipped.source == str(SHIPPED_ENV_DEFINITION_SCHEMA)
    assert shipped.rule_for(("inventory", "deployer")) is ExportRule.EXCLUDE
    assert shipped.rule_for(("envTemplate", "envSpecificParamsets", "bss")) is ExportRule.KEEP

    write_yaml(tmp_path / "env_definition.yml", {"apiVersion": "v1", "kind": "InventoryExportSchema",
                                                 "metadata": {"objectType": "Environment Inventory",
                                                              "name": "env_definition"},
                                                 "spec": {"_rule": "keep"}})
    assert SchemaDirRules(tmp_path).env_definition().rule_for(("inventory", "deployer")) is ExportRule.KEEP
