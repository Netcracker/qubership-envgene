import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from inventory_template_cli.export_rules import SHIPPED_ENV_DEFINITION_SCHEMA, ExportSchema, is_nested_map
from inventory_template_cli.models import (CREDENTIALS, ENV_DEFINITION_BLOCK, ENV_DEFINITION_OBJECT_NAME,
                                           ENVGENE_NULL_VALUE, OBJECT_TYPES, CliError, Diagnostics, EnvLocation,
                                           ExportRule, ItemStep, Mark, ParamPath, ReportLine, child_at, find_item,
                                           format_path, identity_key, is_keyed_list, relative)
from inventory_template_cli.rules import (BRANCH_RULE_KEY, DESCRIPTION_YAML_KEY, OBJECT_TYPE_NAMES,
                                          YAML_SUFFIXES, RuleSet, find_schema_file, object_dir)
from inventory_template_cli.yaml_io import add_descriptions, dump, is_null_value, load_round_trip, read_plain, write_text

VALUES_API_VERSION = "v1"
VALUES_KIND = "InventoryValues"
VALUES_DIR = "values"
SPEC_COLUMN = 2
SERVICE_KEYS = (BRANCH_RULE_KEY, DESCRIPTION_YAML_KEY)

ObjectKey = tuple[str | None, str]


def values_dir_of(workspace: Path, env: EnvLocation) -> Path:
    return Path(workspace) / VALUES_DIR / env.cluster / env.env


def init_values(schema_dir: Path, values_dir: Path) -> Diagnostics:
    diagnostics = Diagnostics()
    writes: list[tuple[Path, str]] = []
    for key, schema_path in _schema_files(schema_dir):
        block, name = key
        if block == CREDENTIALS.block:
            diagnostics.add(ReportLine(Mark.SKIPPED, f"{object_dir(block)}/{name}",
                                       "no Inventory values for credentials"))
            continue
        try:
            schema_spec = read_plain(schema_path).get("spec")
        except ValueError as e:
            diagnostics.error(str(e))
            continue
        if not isinstance(schema_spec, dict):
            diagnostics.error(f"export schema {schema_path} has no 'spec'")
            continue
        draft, descriptions = _draft(schema_spec, ())
        path = _values_path(values_dir, block, name)
        if not path.is_file():
            document = load_round_trip(dump({"apiVersion": VALUES_API_VERSION, "kind": VALUES_KIND,
                                             "metadata": {"objectType": OBJECT_TYPE_NAMES[block], "name": name},
                                             "spec": draft}))
            add_descriptions(document["spec"], descriptions, SPEC_COLUMN)
            writes.append((path, dump(document)))
            diagnostics.add(ReportLine(Mark.CREATED, relative(path, values_dir),
                                       _plural(len(_leaves(draft)), "parameter")))
            continue
        document = _read_values_document(path, diagnostics)
        if document is None:
            continue
        added = _add_missing(document["spec"], draft, ())
        unknown = [format_path(p) for p in _leaves(read_plain(path)["spec"]) if not _schema_has(schema_spec, p)]
        if added:
            add_descriptions(document["spec"], {p: t for p, t in descriptions.items() if p in added}, SPEC_COLUMN)
            writes.append((path, dump(document)))
            line = diagnostics.add(ReportLine(Mark.MERGED, relative(path, values_dir),
                                              _plural(len(added), "new parameter"),
                                              details=[("added", [format_path(p) for p in added])]))
        else:
            line = diagnostics.add(ReportLine(Mark.UNCHANGED, relative(path, values_dir), "no new parameters"))
        if unknown:
            line.warnings.append(f"not in the export schema, not applied: {', '.join(unknown)}")
    diagnostics.raise_if_errors()
    for path, text in writes:
        write_text(path, text)
    return diagnostics


def _schema_files(schema_dir: Path) -> list[tuple[ObjectKey, Path]]:
    env_def = find_schema_file(schema_dir, None, ENV_DEFINITION_OBJECT_NAME) or SHIPPED_ENV_DEFINITION_SCHEMA
    files: list[tuple[ObjectKey, Path]] = [((None, ENV_DEFINITION_OBJECT_NAME), env_def)]
    for obj_type in OBJECT_TYPES:
        folder = Path(schema_dir) / object_dir(obj_type.block)
        if folder.is_dir():
            files += [((obj_type.block, path.stem), path) for path in sorted(folder.iterdir())
                      if path.is_file() and path.suffix in YAML_SUFFIXES]
    return files


def _values_path(values_dir: Path, block: str | None, name: str) -> Path:
    folder = Path(values_dir) if block is None else Path(values_dir) / object_dir(block)
    return folder / f"{name}.yml"


def _is_leaf(node: Any) -> bool:
    return isinstance(node, str) or (isinstance(node, dict) and set(node) <= set(SERVICE_KEYS))


def _draft(schema_node: dict, path: ParamPath) -> tuple[dict, dict[ParamPath, str]]:
    result: dict = {}
    descriptions: dict[ParamPath, str] = {}
    for key, child in schema_node.items():
        if key in SERVICE_KEYS:
            continue
        param_path = (*path, str(key))
        description = child.get(DESCRIPTION_YAML_KEY) if isinstance(child, dict) else None
        if isinstance(description, str) and description.strip():
            descriptions[param_path] = description
        if _is_leaf(child):
            result[str(key)] = ENVGENE_NULL_VALUE
        elif isinstance(child, list):
            items = []
            for item in child:
                item_key = identity_key(item)
                fields, item_descriptions = _draft({k: v for k, v in item.items() if k != item_key},
                                                   (*param_path, ItemStep(item[item_key])))
                items.append({item_key: item[item_key], **fields})
                descriptions.update(item_descriptions)
            result[str(key)] = items
        else:
            nested, nested_descriptions = _draft(child, param_path)
            result[str(key)] = nested
            descriptions.update(nested_descriptions)
    return result, descriptions


def _add_missing(existing: Any, draft: dict, path: ParamPath) -> list[ParamPath]:
    if not isinstance(existing, dict):
        return []
    added = []
    for key, value in draft.items():
        param_path = (*path, key)
        if key not in existing:
            existing[key] = value
            added.append(param_path)
        elif isinstance(value, dict) and isinstance(existing[key], dict):
            added += _add_missing(existing[key], value, param_path)
        elif is_keyed_list(value) and isinstance(existing[key], list):
            for item in value:
                item_key = identity_key(item)
                item_path = (*param_path, ItemStep(item[item_key]))
                current = find_item(existing[key], item[item_key])
                if current is None:
                    existing[key].append(item)
                    added.append(item_path)
                else:
                    added += _add_missing(current, {k: v for k, v in item.items() if k != item_key}, item_path)
    return added


def _leaves(node: Any, path: ParamPath = ()) -> list[ParamPath]:
    result = []
    for key, value in (node.items() if isinstance(node, dict) else []):
        param_path = (*path, str(key))
        if is_nested_map(value):
            result += _leaves(value, param_path)
        elif is_keyed_list(value):
            for item in value:
                item_key = identity_key(item)
                result += _leaves({k: v for k, v in item.items() if k != item_key},
                                  (*param_path, ItemStep(item[item_key])))
        else:
            result.append(param_path)
    return result


def _schema_has(schema_node: Any, path: ParamPath) -> bool:
    node = schema_node
    for step in path:
        if _is_leaf(node):
            return True
        if isinstance(step, ItemStep):
            node = find_item(node, step.identity) if isinstance(node, list) else None
        else:
            node = node.get(step) if isinstance(node, dict) else None
        if node is None:
            return False
    return True


def _read_values_document(path: Path, diagnostics: Diagnostics) -> Any:
    try:
        document = load_round_trip(path.read_text(encoding="utf-8"))
    except Exception as e:
        diagnostics.error(f"{path} is not valid YAML: {e}")
        return None
    problems = _format_problems(document, path)
    if problems:
        diagnostics.error(f"Inventory values {path} are invalid:\n" + "\n".join(f"- {p}" for p in problems))
        return None
    return document


def _format_problems(document: Any, path: Path) -> list[str]:
    if not isinstance(document, dict) or document.get("kind") != VALUES_KIND \
            or document.get("apiVersion") != VALUES_API_VERSION:
        return [f"expected 'apiVersion: {VALUES_API_VERSION}' and 'kind: {VALUES_KIND}'"]
    problems = []
    name = (document.get("metadata") or {}).get("name")
    if name != path.stem:
        problems.append(f"metadata.name '{name}' differs from the file name '{path.stem}'")
    if not isinstance(document.get("spec"), dict):
        problems.append("'spec' must be a map of the parameters of the object")
    return problems


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


@dataclass
class ValuesInfo:
    applied: dict[ParamPath, Any] = field(default_factory=dict)
    not_applied: list[tuple[ParamPath, str]] = field(default_factory=list)


def load_values(values_dir: Path) -> dict[ObjectKey, dict]:
    values_dir = Path(values_dir)
    diagnostics = Diagnostics()
    if (values_dir / object_dir(CREDENTIALS.block)).exists():
        diagnostics.error(f"{values_dir / object_dir(CREDENTIALS.block)}: Inventory values have no credentials; "
                          f"set credential values in the environment")
    found: list[tuple[ObjectKey, Path]] = []
    env_def = find_schema_file(values_dir, None, ENV_DEFINITION_OBJECT_NAME)
    if env_def:
        found.append(((None, ENV_DEFINITION_OBJECT_NAME), env_def))
    for obj_type in OBJECT_TYPES:
        folder = values_dir / object_dir(obj_type.block)
        if obj_type is not CREDENTIALS and folder.is_dir():
            found += [((obj_type.block, path.stem), path) for path in sorted(folder.iterdir())
                      if path.is_file() and path.suffix in YAML_SUFFIXES]
    values: dict[ObjectKey, dict] = {}
    for key, path in found:
        try:
            document = read_plain(path)
        except ValueError as e:
            diagnostics.error(str(e))
            continue
        problems = _format_problems(document, path)
        if problems:
            diagnostics.error(f"Inventory values {path} are invalid:\n" + "\n".join(f"- {p}" for p in problems))
            continue
        values[key] = document["spec"]
    if diagnostics.errors:
        raise CliError("\n".join(diagnostics.errors))
    return values


def apply_values(template: dict, values: dict[ObjectKey, dict], rules: RuleSet,
                 diagnostics: Diagnostics) -> tuple[dict, dict[ObjectKey, ValuesInfo]]:
    template = copy.deepcopy(template)
    spec = template["spec"]
    infos: dict[ObjectKey, ValuesInfo] = {}
    for (block, name), values_spec in values.items():
        object_name = format_object(block, name)
        if block is None:
            content, schema = spec[ENV_DEFINITION_BLOCK]["content"], rules.env_definition()
        else:
            entry = next((e for e in spec.get(block) or [] if e["name"] == name), None)
            if entry is None:
                diagnostics.warning(f"Inventory values of {object_name} are not applied: the object is not in the "
                                    f"template")
                continue
            content, schema = entry["content"], rules.for_object(block, name)
        if schema.is_missing:
            diagnostics.warning(f"Inventory values of {object_name} are not applied: the object has no export schema")
            continue
        info = ValuesInfo()
        _apply(values_spec, content, (), schema, info)
        infos[(block, name)] = info
    return template, infos


def format_object(block: str | None, name: str) -> str:
    return ENV_DEFINITION_OBJECT_NAME if block is None else f"{block}/{name}"


def _apply(values_node: dict, template_node: Any, path: ParamPath, schema: ExportSchema, info: ValuesInfo) -> None:
    template_map = template_node if isinstance(template_node, dict) else None
    for key, value in values_node.items():
        param_path = (*path, str(key))
        current = template_map.get(key) if template_map is not None else None
        if is_keyed_list(value):
            for item in value:
                item_key = identity_key(item)
                _apply({k: v for k, v in item.items() if k != item_key}, find_item(current, item[item_key]),
                       (*param_path, ItemStep(item[item_key])), schema, info)
            continue
        if is_nested_map(value) and not (is_null_value(current) and _has_value(value)):
            _apply(value, current if is_nested_map(current) else None, param_path, schema, info)
            continue
        if is_null_value(value) or (is_nested_map(value) and not _has_value(value)):
            continue
        if not schema.describes(param_path):
            info.not_applied.append((param_path, "not in the export schema"))
            continue
        rule = schema.rule_for(param_path) or ExportRule.REQUIRE
        if rule is not ExportRule.REQUIRE:
            info.not_applied.append((param_path, f"rule {rule}"))
        elif template_map is None or key not in template_map:
            info.not_applied.append((param_path, "not in the template"))
        elif is_null_value(current):
            template_map[key] = value
            info.applied[param_path] = value


def _has_value(node: Any) -> bool:
    if isinstance(node, dict):
        return any(_has_value(child) for child in node.values())
    if isinstance(node, list):
        return any(_has_value(item) for item in node)
    return not is_null_value(node)


def value_at(content: Any, path: ParamPath) -> Any:
    node = content
    for step in path:
        node = child_at(node, step)
        if node is None:
            return None
    return node
