from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from inventory_template.export_rules import DESCRIPTION_KEY, ITEMS_KEY, RULE_KEY, ExportSchema
from inventory_template.models import (ENV_DEFINITION_OBJECT_NAME, OBJECT_TYPES_BY_BLOCK, CliError, ExportRule,
                                           ItemStep, identity_key)
from inventory_template.yaml_io import read_plain

BRANCH_RULE_KEY = "_rule"
DESCRIPTION_YAML_KEY = "_description"
SERVICE_KEYS = (BRANCH_RULE_KEY, DESCRIPTION_YAML_KEY)
RULE_VALUES = tuple(rule.value for rule in ExportRule)
YAML_SUFFIXES = (".yml", ".yaml")
README_NAME = "README.md"
SCHEMA_API_VERSION = "v1"
SCHEMA_KIND = "InventoryExportSchema"
OBJECT_TYPE_NAMES = {None: "Environment Inventory", "paramSets": "ParameterSet",
                     "credentials": "Shared Credentials File", "resourceProfiles": "Resource Profile Override",
                     "sharedTemplateVariables": "Shared Template Variable File"}


class RuleSet(ABC):

    @abstractmethod
    def env_definition(self) -> ExportSchema:
        pass

    @abstractmethod
    def for_object(self, block: str, name: str) -> ExportSchema:
        pass


def object_dir(block: str) -> str:
    obj_type = OBJECT_TYPES_BY_BLOCK[block]
    return obj_type.schema_dir or obj_type.target_dir


def find_schema_file(schema_dir: Path, block: str | None, name: str) -> Path | None:
    folder = Path(schema_dir) if block is None else Path(schema_dir) / object_dir(block)
    found = [folder / f"{name}{suffix}" for suffix in YAML_SUFFIXES if (folder / f"{name}{suffix}").is_file()]
    if len(found) > 1:
        raise CliError(f"export schema of '{name}' is given twice: {', '.join(str(p) for p in found)}; keep one file")
    return found[0] if found else None


def load_schema_file(path: Path) -> ExportSchema:
    try:
        content = read_plain(path)
    except ValueError as e:
        raise CliError(str(e)) from e
    problems = _validate_document(content, path)
    if problems:
        raise CliError(f"export schema {path} is invalid:\n" + "\n".join(f"- {problem}" for problem in problems))
    return ExportSchema(mirror_to_schema(content["spec"]), str(path))


def _validate_document(content: dict, path: Path) -> list[str]:
    if content.get("kind") != SCHEMA_KIND or content.get("apiVersion") != SCHEMA_API_VERSION:
        return [f"expected 'apiVersion: {SCHEMA_API_VERSION}' and 'kind: {SCHEMA_KIND}'; "
                f"a schema of an older format, recreate it with init-schemas"]
    problems = []
    name = (content.get("metadata") or {}).get("name")
    if name != path.stem:
        problems.append(f"metadata.name '{name}' differs from the file name '{path.stem}'")
    if not isinstance(content.get("spec"), dict):
        problems.append("'spec' must be a map of the parameters of the object")
    else:
        problems += validate_node(content["spec"], "spec")
    return problems


class SchemaDirRules(RuleSet):

    def __init__(self, schema_dir: Path):
        self.schema_dir = Path(schema_dir)

    def env_definition(self) -> ExportSchema:
        path = find_schema_file(self.schema_dir, None, ENV_DEFINITION_OBJECT_NAME)
        return load_schema_file(path) if path else ExportSchema.shipped_env_definition()

    def for_object(self, block: str, name: str) -> ExportSchema:
        path = find_schema_file(self.schema_dir, block, name)
        return load_schema_file(path) if path else ExportSchema.missing()


def load_rules(schema_dir: Path) -> RuleSet:
    schema_dir = Path(schema_dir)
    if not schema_dir.is_dir():
        raise CliError(f"schema directory {schema_dir} does not exist; create it with init-schemas")
    return SchemaDirRules(schema_dir)


def mirror_to_schema(node: Any) -> dict:
    if isinstance(node, str):
        return {RULE_KEY: node}
    if isinstance(node, list):
        return {"type": "array", ITEMS_KEY: [_item_to_schema(item) for item in node]}
    result: dict = {}
    if BRANCH_RULE_KEY in node:
        result[RULE_KEY] = node[BRANCH_RULE_KEY]
    if DESCRIPTION_YAML_KEY in node:
        result[DESCRIPTION_KEY] = node[DESCRIPTION_YAML_KEY]
    children = {str(key): mirror_to_schema(value) for key, value in node.items() if key not in SERVICE_KEYS}
    if children:
        result["properties"] = children
    return result


def _item_to_schema(item: dict) -> dict:
    key = identity_key(item)
    node = mirror_to_schema({k: v for k, v in item.items() if k != key})
    node["properties"] = {key: {"const": item[key]}, **node.get("properties", {})}
    return {"type": "object", **node}


def validate_node(node: Any, path: str) -> list[str]:
    if isinstance(node, str):
        if node in RULE_VALUES:
            return []
        return [f"'{path}': unknown rule '{node}', expected one of {', '.join(RULE_VALUES)}"]
    if isinstance(node, list):
        return _validate_items(node, path)
    if not isinstance(node, dict):
        return [f"'{path}': expected a rule ({', '.join(RULE_VALUES)}), a map of parameters or a list of items"]
    problems = []
    for key, value in node.items():
        if key == BRANCH_RULE_KEY:
            if value not in RULE_VALUES:
                problems.append(f"'{path}.{key}': unknown rule '{value}', expected one of {', '.join(RULE_VALUES)}")
        elif key == DESCRIPTION_YAML_KEY:
            if not isinstance(value, str):
                problems.append(f"'{path}.{key}': a description must be text")
        else:
            problems += validate_node(value, f"{path}.{key}")
    return problems


def _validate_items(items: list, path: str) -> list[str]:
    problems = []
    seen = set()
    for index, item in enumerate(items):
        key = identity_key(item)
        if key is None:
            problems.append(f"'{path}[{index}]': an item must be a map with 'appName' or 'name'")
            continue
        if item[key] in seen:
            problems.append(f"'{path}[{item[key]}]': the item is described twice")
        seen.add(item[key])
        problems += validate_node({k: v for k, v in item.items() if k != key}, f"{path}[{item[key]}]")
    return problems


def schema_leaf_paths(node: Any, path: tuple = ()) -> list[tuple]:
    """Parameter paths that an export schema file describes, in the file format (rule strings, `_rule`)."""
    if isinstance(node, str) or (isinstance(node, dict) and set(node) <= set(SERVICE_KEYS)):
        return [path] if path else []
    result = []
    if isinstance(node, list):
        for item in node:
            key = identity_key(item)
            if key:
                result += schema_leaf_paths({k: v for k, v in item.items() if k != key},
                                            (*path, ItemStep(item[key])))
        return result
    if isinstance(node, dict):
        for key, value in node.items():
            if key not in SERVICE_KEYS:
                result += schema_leaf_paths(value, (*path, str(key)))
    return result
