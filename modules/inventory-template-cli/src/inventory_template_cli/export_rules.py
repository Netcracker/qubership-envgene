from collections.abc import Callable
from pathlib import Path
from typing import Any

from inventory_template_cli.models import (ENV_DEFINITION_OBJECT_NAME, ENVGENE_NULL_VALUE,
                                           ITEM_IDENTITY_KEYS, ExportRule, ItemStep, ParamPath,
                                           identity_key, is_keyed_list)

RULE_KEY = "x-export-rule"
ITEMS_KEY = "items"
DESCRIPTION_KEY = "description"
SOPS_KEY = "sops"
CREDENTIAL_TYPE_KEY = "type"
CREDENTIAL_DATA_KEY = "data"
SHIPPED_ENV_DEFINITION_SCHEMA = Path(__file__).resolve().parent / "export_schemas" / f"{ENV_DEFINITION_OBJECT_NAME}.yml"

RuleResolver = Callable[[ParamPath], ExportRule]


class _Omitted:
    pass


OMITTED = _Omitted()


class ExportSchema:

    def __init__(self, root: dict | None, source: str, is_missing: bool = False):
        self._root = root
        self.source = source
        self.is_missing = is_missing or root is None

    @classmethod
    def missing(cls) -> "ExportSchema":
        return cls(None, "<no schema>", is_missing=True)

    @classmethod
    def shipped_env_definition(cls) -> "ExportSchema":
        from inventory_template_cli.rules import load_schema_file
        return load_schema_file(SHIPPED_ENV_DEFINITION_SCHEMA)

    def description_for(self, path: ParamPath) -> str | None:
        node = self._root
        for key in path:
            node = _child(node, key)
        if isinstance(node, dict) and isinstance(node.get(DESCRIPTION_KEY), str) and node[DESCRIPTION_KEY].strip():
            return node[DESCRIPTION_KEY]
        return None

    def descriptions(self, content: dict) -> dict[ParamPath, str]:
        result: dict[ParamPath, str] = {}

        def walk(data: dict, path: ParamPath) -> None:
            for key, value in data.items():
                param_path = (*path, str(key))
                description = self.description_for(param_path)
                if description:
                    result[param_path] = description
                if isinstance(value, dict):
                    walk(value, param_path)
                elif is_keyed_list(value):
                    for item in value:
                        item_key = identity_key(item)
                        walk({k: v for k, v in item.items() if k != item_key},
                             (*param_path, ItemStep(item[item_key])))
        walk(content, ())
        return result

    def describes(self, path: ParamPath) -> bool:
        node = self._root
        if node is None:
            return False
        for key in path:
            child = _child(node, key)
            if child is None:
                return not (node.get("properties") or node.get(ITEMS_KEY))
            node = child
        return True

    def rule_for(self, path: ParamPath) -> ExportRule | None:
        node = self._root
        rule = _own_rule(node)
        for key in path:
            node = _child(node, key)
            rule = _own_rule(node) or rule
        return rule


def _own_rule(node: Any) -> ExportRule | None:
    if isinstance(node, dict) and RULE_KEY in node:
        return ExportRule(node[RULE_KEY])
    return None


def _child(node: Any, key: str) -> dict | None:
    if not isinstance(node, dict):
        return None
    if isinstance(key, ItemStep):
        return _item_schema(node, key.identity)
    properties = node.get("properties")
    return properties.get(key) if isinstance(properties, dict) else None


def _item_schema(node: dict, identity: str) -> dict | None:
    items = node.get(ITEMS_KEY)
    if not isinstance(items, list):
        return None
    for item in items:
        if item_identity(item) == identity:
            return item
    return None


def item_identity(item_schema: Any) -> str | None:
    properties = item_schema.get("properties") if isinstance(item_schema, dict) else None
    for key in ITEM_IDENTITY_KEYS:
        node = properties.get(key) if isinstance(properties, dict) else None
        if isinstance(node, dict) and isinstance(node.get("const"), str):
            return node["const"]
    return None


def is_nested_map(value: Any) -> bool:
    return isinstance(value, dict) and bool(value)


def export_object(content: dict, schema: ExportSchema, defaulted: list[ParamPath]) -> dict:
    result = {}
    for key, value in content.items():
        exported = _export_value(value, (key,), schema, defaulted)
        if exported is not OMITTED:
            result[key] = exported
    return result


def _export_value(value: Any, path: ParamPath, schema: ExportSchema, defaulted: list[ParamPath]) -> Any:
    if is_nested_map(value):
        result = {}
        for key, child in value.items():
            exported = _export_value(child, (*path, str(key)), schema, defaulted)
            if exported is not OMITTED:
                result[key] = exported
        return result if result else OMITTED
    if is_keyed_list(value):
        return _export_items(value, path, schema, defaulted)
    rule = _rule_or_default(schema, path, defaulted)
    if isinstance(value, (dict, list)) and not value:
        return OMITTED if rule is ExportRule.EXCLUDE else value
    return _apply_rule(value, rule)


def _export_items(items: list, path: ParamPath, schema: ExportSchema, defaulted: list[ParamPath]) -> Any:
    result = []
    for item in items:
        key = identity_key(item)
        item_path = (*path, ItemStep(item[key]))
        exported = {}
        for field_name, field_value in item.items():
            if field_name == key:
                exported[field_name] = field_value
                continue
            field_exported = _export_value(field_value, (*item_path, str(field_name)), schema, defaulted)
            if field_exported is not OMITTED:
                exported[field_name] = field_exported
        if len(exported) > 1 or len(item) == 1:
            result.append(exported)
    return result if result else OMITTED


def _rule_or_default(schema: ExportSchema, path: ParamPath, defaulted: list[ParamPath]) -> ExportRule:
    rule = schema.rule_for(path)
    if rule is None:
        defaulted.append(path)
        return ExportRule.REQUIRE
    return rule


def _apply_rule(value: Any, rule: ExportRule) -> Any:
    if rule is ExportRule.KEEP:
        return value
    if rule is ExportRule.REQUIRE:
        return ENVGENE_NULL_VALUE
    return OMITTED


def export_credentials(content: dict, schema: ExportSchema, defaulted: list[ParamPath],
                       errors: list[str]) -> dict:
    result = {}
    for cred_id, credential in content.items():
        if cred_id == SOPS_KEY:
            continue
        if not isinstance(credential, dict):
            errors.append(f"credential '{cred_id}' is not a map")
            continue
        exported = {}
        for key, value in credential.items():
            path = (cred_id, key)
            if key == CREDENTIAL_TYPE_KEY:
                exported[key] = value
            elif key == CREDENTIAL_DATA_KEY and isinstance(value, dict):
                exported[key] = _export_credential_data(value, path, schema, defaulted, errors)
            else:
                other = _export_value(value, path, schema, defaulted)
                if other is not OMITTED:
                    exported[key] = other
        result[cred_id] = exported
    return result


def _export_credential_data(data: dict, path: ParamPath, schema: ExportSchema, defaulted: list[ParamPath],
                            errors: list[str]) -> dict:
    result = {}
    for field_name in data:
        field_path = (*path, str(field_name))
        rule = _rule_or_default(schema, field_path, defaulted)
        if rule is ExportRule.KEEP:
            errors.append(f"rule 'keep' is not allowed for credential value '{'.'.join(field_path)}'")
        elif rule is ExportRule.REQUIRE:
            result[field_name] = ENVGENE_NULL_VALUE
    return result


def planning_rule_resolver(schema: ExportSchema, is_credentials: bool) -> RuleResolver:
    def resolve(path: ParamPath) -> ExportRule:
        if is_credentials and len(path) == 2 and path[1] == CREDENTIAL_TYPE_KEY:
            return ExportRule.KEEP
        if is_credentials and len(path) == 3 and path[1] == CREDENTIAL_DATA_KEY:
            return ExportRule.REQUIRE
        return schema.rule_for(path) or ExportRule.REQUIRE
    return resolve
