import pytest

from inventory_template.export_rules import ExportSchema, export_object
from inventory_template.models import ENVGENE_NULL_VALUE as N, ExportRule, identity_key, is_keyed_list
from inventory_template.planner import compare


def require(path):
    return ExportRule.REQUIRE


@pytest.mark.parametrize("item, expected", [
    ({"appName": "a"}, "appName"),
    ({"name": "a"}, "name"),
    ({"appName": "a", "name": "b"}, "appName"),   # appName is preferred over name
    ({"name": ""}, None),                          # an empty identity does not count
    ({"other": "a"}, None),
    ("scalar", None),
])
def test_identity_key(item, expected):
    assert identity_key(item) == expected


@pytest.mark.parametrize("value, keyed", [
    ([{"appName": "a"}, {"appName": "b"}], True),
    ([{"name": "a"}, {"name": "b"}], True),
    ([{"appName": "a"}, {"appName": "a"}], False),   # a duplicate identity is not keyed
    ([{"appName": "a"}, {"other": 1}], False),       # an element without an identity is not keyed
    ([{"appName": "a"}, "scalar"], False),
    ([], False),
    ([1, 2], False),
    ("not a list", False),
])
def test_is_keyed_list(value, keyed):
    assert is_keyed_list(value) is keyed


def test_export_keeps_item_identity_and_applies_rules_to_its_fields():
    content = {"applications": [{"appName": "cip", "parameters": {"HOST": "ref", "PORT": 5}}]}
    assert export_object(content, ExportSchema.missing(), []) == {
        "applications": [{"appName": "cip", "parameters": {"HOST": N, "PORT": N}}]}


def test_export_carries_empty_containers_instead_of_scalarising_them():
    assert export_object({"parameters": {"em": {}, "el": []}}, ExportSchema.missing(), []) == {
        "parameters": {"em": {}, "el": []}}


def test_export_duplicate_identity_falls_back_to_a_whole_list():
    """A duplicate appName makes the list non-keyed, so `require` exports it as one envgeneNullValue."""
    content = {"applications": [{"appName": "a", "parameters": {}}, {"appName": "a", "parameters": {}}]}
    assert export_object(content, ExportSchema.missing(), []) == {"applications": N}


def test_compare_adds_a_new_item_and_leaves_an_unchanged_one():
    changes = compare(
        {"applications": [{"appName": "a", "parameters": {"P": N}}, {"appName": "b", "parameters": {"Q": N}}]},
        {"applications": [{"appName": "a", "parameters": {"P": "set"}}]},
        require)
    assert changes.merge == {"applications": [{"appName": "b", "parameters": {"Q": N}}]}


def test_compare_fills_an_items_null_but_keeps_a_value_the_site_set():
    changes = compare(
        {"applications": [{"appName": "a", "parameters": {"P": "V"}}]},
        {"applications": [{"appName": "a", "parameters": {"P": N}}]},
        require)
    assert changes.merge == {"applications": [{"appName": "a", "parameters": {"P": "V"}}]}
    assert changes.filled == [("applications", "[a]", "parameters", "P")]


def test_compare_matches_items_by_identity_regardless_of_order():
    template = {"applications": [{"appName": "a", "parameters": {"P": "x"}},
                                 {"appName": "b", "parameters": {"Q": "y"}}]}
    target = {"applications": [{"appName": "b", "parameters": {"Q": "y"}},
                               {"appName": "a", "parameters": {"P": "x"}}]}
    assert compare(template, target, require).merge == {}
