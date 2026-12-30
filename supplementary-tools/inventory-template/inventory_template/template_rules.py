"""Export rules and descriptions read back from an Inventory Template.

After the export a `keep` parameter holds the value of the reference environment, a `require` parameter holds
envgeneNullValue, and an `exclude` parameter is absent. So generate-env and init-values take the rule from the
template itself and do not need the export schemas, which stay in the template repository.
"""
from pathlib import Path
from typing import Any

from ruamel.yaml.comments import CommentedMap

from inventory_template.export_rules import DESCRIPTION_KEY, ITEMS_KEY, RULE_KEY, ExportSchema, is_nested_map
from inventory_template.models import (ENV_DEFINITION_BLOCK, OBJECT_TYPES, CliError, ExportRule, ItemStep,
                                           ParamPath, identity_key, is_keyed_list)
from inventory_template.rules import RuleSet
from inventory_template.yaml_io import is_null_value, load_round_trip, read_plain

Descriptions = dict[ParamPath, str]
BlockKey = tuple[str, str | None]


def rule_of_value(value: Any) -> ExportRule:
    return ExportRule.REQUIRE if is_null_value(value) else ExportRule.KEEP


def read_template(path: Path) -> tuple[dict, str]:
    try:
        return read_plain(path), Path(path).read_text(encoding="utf-8")
    except (OSError, ValueError) as e:
        raise CliError(str(e)) from e


class TemplateRules(RuleSet):

    def __init__(self, template: dict, template_text: str):
        spec = template.get("spec") if isinstance(template, dict) else None
        spec = spec if isinstance(spec, dict) else {}
        self.descriptions = template_descriptions(template_text)
        self._schemas: dict[BlockKey, ExportSchema] = {}
        env_def = (spec.get(ENV_DEFINITION_BLOCK) or {}).get("content")
        if isinstance(env_def, dict):
            self._schemas[(ENV_DEFINITION_BLOCK, None)] = _schema(env_def, self.descriptions.get(
                (ENV_DEFINITION_BLOCK, None), {}), "template envDefinition")
        for obj_type in OBJECT_TYPES:
            for entry in spec.get(obj_type.block) or []:
                if isinstance(entry, dict) and isinstance(entry.get("content"), dict):
                    key = (obj_type.block, entry.get("name"))
                    self._schemas[key] = _schema(entry["content"], self.descriptions.get(key, {}),
                                                 f"template {obj_type.block}/{entry.get('name')}")

    def env_definition(self) -> ExportSchema:
        return self._schemas.get((ENV_DEFINITION_BLOCK, None)) or ExportSchema.missing()

    def for_object(self, block: str, name: str) -> ExportSchema:
        return self._schemas.get((block, name)) or ExportSchema.missing()


def _schema(content: dict, descriptions: Descriptions, source: str) -> ExportSchema:
    return ExportSchema(_node(content, (), descriptions), source)


def _node(value: Any, path: ParamPath, descriptions: Descriptions) -> dict:
    if is_nested_map(value):
        node: dict = {"properties": {str(key): _node(child, (*path, str(key)), descriptions)
                                     for key, child in value.items()}}
    elif is_keyed_list(value):
        items = []
        for item in value:
            item_key = identity_key(item)
            item_path = (*path, ItemStep(item[item_key]))
            properties = {item_key: {"const": item[item_key]}}
            properties.update({str(k): _node(v, (*item_path, str(k)), descriptions)
                               for k, v in item.items() if k != item_key})
            items.append({"type": "object", "properties": properties})
        node = {"type": "array", ITEMS_KEY: items}
    else:
        node = {RULE_KEY: rule_of_value(value).value}
    if path in descriptions:
        node[DESCRIPTION_KEY] = descriptions[path]
    return node


def template_descriptions(text: str) -> dict[BlockKey, Descriptions]:
    """Comments right above parameters in the template, by object and parameter path."""
    try:
        document = load_round_trip(text)
    except Exception:
        return {}
    lines = text.splitlines()
    spec = document.get("spec") if isinstance(document, dict) else None
    if not isinstance(spec, dict):
        return {}
    result: dict[BlockKey, Descriptions] = {}
    env_def = (spec.get(ENV_DEFINITION_BLOCK) or {}).get("content")
    if isinstance(env_def, CommentedMap):
        result[(ENV_DEFINITION_BLOCK, None)] = _comments(env_def, (), lines)
    for obj_type in OBJECT_TYPES:
        for entry in spec.get(obj_type.block) or []:
            if isinstance(entry, dict) and isinstance(entry.get("content"), CommentedMap):
                result[(obj_type.block, entry.get("name"))] = _comments(entry["content"], (), lines)
    return result


def _comments(node: CommentedMap, path: ParamPath, lines: list[str]) -> Descriptions:
    result: Descriptions = {}
    for key, value in node.items():
        param_path = (*path, str(key))
        text = _comment_above(node, key, lines)
        if text:
            result[param_path] = text
        if isinstance(value, CommentedMap):
            result.update(_comments(value, param_path, lines))
        elif is_keyed_list(value):
            for item in value:
                item_key = identity_key(item)
                if isinstance(item, CommentedMap):
                    fields = _comments(item, (*param_path, ItemStep(item[item_key])), lines)
                    result.update({p: t for p, t in fields.items() if p[-1] != item_key})
    return result


def _comment_above(node: CommentedMap, key: Any, lines: list[str]) -> str:
    try:
        line, column = node.lc.key(key)
    except (AttributeError, KeyError, TypeError):
        return ""
    found = []
    index = line - 1
    while index >= 0 and _is_comment_at(lines[index], column):
        found.append(lines[index].lstrip()[1:].strip())
        index -= 1
    return "\n".join(reversed(found)).strip()


def _is_comment_at(text: str, column: int) -> bool:
    stripped = text.lstrip()
    return stripped.startswith("#") and len(text) - len(stripped) == column
