import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ruamel.yaml.comments import CommentedMap

from inventory_template.export_rules import ExportSchema, is_nested_map
from inventory_template.models import (CREDENTIALS, ENV_DEFINITION_BLOCK, ENV_DEFINITION_OBJECT_NAME,
                                           ENVGENE_NULL_VALUE, OBJECT_TYPES, CliError, Diagnostics, ExportRule,
                                           ItemStep, Mark, ParamPath, ReportLine, child_at, find_item, format_path,
                                           identity_key, is_keyed_list)
from inventory_template.rules import RuleSet
from inventory_template.template_rules import template_descriptions
from inventory_template.yaml_io import (add_descriptions, dump, is_null_value, load_round_trip, read_plain,
                                        to_commented, write_text)

VALUES_API_VERSION = "v1"
VALUES_KIND = "InventoryValues"
ENV_DEFINITION_COLUMN = 4
OBJECT_COLUMN = 6

ObjectKey = tuple[str | None, str]
ENV_DEFINITION_KEY: ObjectKey = (None, ENV_DEFINITION_OBJECT_NAME)


def init_values(template: dict, template_text: str, values_file: Path, template_name: str,
                env_name: str) -> Diagnostics:
    """Writes or extends values/<env>.yml: the require parameters of the template (envgeneNullValue), with the
    descriptions of the template as comments. Values set earlier are not changed."""
    diagnostics = Diagnostics()
    descriptions = template_descriptions(template_text)
    drafts = _drafts(template)
    subject = values_file.name
    if not values_file.is_file():
        document = load_round_trip(dump({"apiVersion": VALUES_API_VERSION, "kind": VALUES_KIND,
                                         "metadata": {"template": template_name, "env": env_name},
                                         "spec": _spec_of(drafts)}))
        _describe(document["spec"], {key: descriptions.get(_block_key(key), {}) for key in drafts})
        count = sum(len(_leaves(draft)) for draft in drafts.values())
        diagnostics.add(ReportLine(Mark.CREATED, subject, f"{_plural(count, 'parameter')} to set",
                                   details=[("skipped", ["credentials: no Inventory values for credentials"])]
                                   if _has_credentials(template) else []))
        write_text(values_file, dump(document))
        return diagnostics

    document = _read_values_document(values_file, template_name, env_name, diagnostics)
    diagnostics.raise_if_errors()
    spec = document["spec"]
    added_all: list[str] = []
    added_descriptions: dict[ObjectKey, dict[ParamPath, str]] = {}
    for key, draft in drafts.items():
        node = _object_node(spec, key)
        if node is None:
            _set_object_node(spec, key, to_commented(draft))
            added_all.append(format_object(*key))
            added_descriptions[key] = descriptions.get(_block_key(key), {})
            continue
        added = _add_missing(node, draft, ())
        if added:
            added_all += [f"{format_object(*key)}: {format_path(p)}" for p in added]
            added_descriptions[key] = {p: t for p, t in descriptions.get(_block_key(key), {}).items() if p in added}
    unknown = _not_required(read_plain(values_file).get("spec") or {}, template)
    if added_all:
        _describe(spec, added_descriptions)
        write_text(values_file, dump(document))
        line = diagnostics.add(ReportLine(Mark.MERGED, subject, _plural(len(added_all), "new parameter"),
                                          details=[("added", added_all)]))
    else:
        line = diagnostics.add(ReportLine(Mark.UNCHANGED, subject, "no new parameters"))
    if unknown:
        line.warnings.append(f"not a require parameter of the template, not applied: {', '.join(unknown)}")
    return diagnostics


def _block_key(key: ObjectKey) -> tuple[str, str | None]:
    block, name = key
    return (ENV_DEFINITION_BLOCK, None) if block is None else (block, name)


def _has_credentials(template: dict) -> bool:
    return bool((template.get("spec") or {}).get(CREDENTIALS.block))


def _drafts(template: dict) -> dict[ObjectKey, dict]:
    spec = template.get("spec") or {}
    drafts: dict[ObjectKey, dict] = {}
    env_def = (spec.get(ENV_DEFINITION_BLOCK) or {}).get("content")
    draft = _required(env_def) if isinstance(env_def, dict) else {}
    if draft:
        drafts[ENV_DEFINITION_KEY] = draft
    for obj_type in OBJECT_TYPES:
        if obj_type is CREDENTIALS:
            continue
        for entry in spec.get(obj_type.block) or []:
            draft = _required(entry.get("content") or {})
            if draft:
                drafts[(obj_type.block, entry["name"])] = draft
    return drafts


def _required(node: Any) -> dict:
    """The require parameters of a template object: those with envgeneNullValue."""
    result: dict = {}
    for key, value in (node.items() if isinstance(node, dict) else []):
        if is_nested_map(value):
            nested = _required(value)
            if nested:
                result[key] = nested
        elif is_keyed_list(value):
            items = []
            for item in value:
                item_key = identity_key(item)
                fields = _required({k: v for k, v in item.items() if k != item_key})
                if fields:
                    items.append({item_key: item[item_key], **fields})
            if items:
                result[key] = items
        elif is_null_value(value):
            result[key] = ENVGENE_NULL_VALUE
    return result


def _spec_of(drafts: dict[ObjectKey, dict]) -> dict:
    spec: dict = {}
    for (block, name), draft in drafts.items():
        if block is None:
            spec[ENV_DEFINITION_BLOCK] = draft
        else:
            spec.setdefault(block, {})[name] = draft
    return spec


def _object_node(spec: Any, key: ObjectKey) -> Any:
    block, name = key
    if not isinstance(spec, dict):
        return None
    if block is None:
        return spec.get(ENV_DEFINITION_BLOCK)
    objects = spec.get(block)
    return objects.get(name) if isinstance(objects, dict) else None


def _set_object_node(spec: CommentedMap, key: ObjectKey, node: Any) -> None:
    block, name = key
    if block is None:
        spec[ENV_DEFINITION_BLOCK] = node
        return
    if not isinstance(spec.get(block), dict):
        spec[block] = CommentedMap()
    spec[block][name] = node


def _describe(spec: CommentedMap, descriptions: dict[ObjectKey, dict[ParamPath, str]]) -> None:
    for key, texts in descriptions.items():
        node = _object_node(spec, key)
        if isinstance(node, CommentedMap) and texts:
            add_descriptions(node, texts, ENV_DEFINITION_COLUMN if key[0] is None else OBJECT_COLUMN)


def _not_required(values_spec: dict, template: dict) -> list[str]:
    contents = _template_contents(template)
    unknown = []
    for key, node in _values_objects(values_spec).items():
        content = contents.get(key)
        for path in _leaves(node):
            if content is None or not is_null_value(value_at(content, path)):
                unknown.append(f"{format_object(*key)}: {format_path(path)}")
    return unknown


def _template_contents(template: dict) -> dict[ObjectKey, dict]:
    spec = template.get("spec") or {}
    contents: dict[ObjectKey, dict] = {}
    env_def = (spec.get(ENV_DEFINITION_BLOCK) or {}).get("content")
    if isinstance(env_def, dict):
        contents[ENV_DEFINITION_KEY] = env_def
    for obj_type in OBJECT_TYPES:
        for entry in spec.get(obj_type.block) or []:
            contents[(obj_type.block, entry["name"])] = entry.get("content") or {}
    return contents


def _values_objects(spec: Any) -> dict[ObjectKey, dict]:
    objects: dict[ObjectKey, dict] = {}
    if not isinstance(spec, dict):
        return objects
    if isinstance(spec.get(ENV_DEFINITION_BLOCK), dict):
        objects[ENV_DEFINITION_KEY] = spec[ENV_DEFINITION_BLOCK]
    for obj_type in OBJECT_TYPES:
        block = spec.get(obj_type.block)
        if isinstance(block, dict):
            for name, node in block.items():
                if isinstance(node, dict):
                    objects[(obj_type.block, str(name))] = node
    return objects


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


def _read_values_document(path: Path, template_name: str | None, env_name: str,
                          diagnostics: Diagnostics) -> Any:
    try:
        document = load_round_trip(path.read_text(encoding="utf-8"))
    except Exception as e:
        diagnostics.error(f"{path} is not valid YAML: {e}")
        return None
    problems = _format_problems(document, template_name, env_name)
    if problems:
        diagnostics.error(f"Inventory values {path} are invalid:\n" + "\n".join(f"- {p}" for p in problems))
        return None
    return document


def _format_problems(document: Any, template_name: str | None, env_name: str) -> list[str]:
    if not isinstance(document, dict) or document.get("kind") != VALUES_KIND \
            or document.get("apiVersion") != VALUES_API_VERSION:
        return [f"expected 'apiVersion: {VALUES_API_VERSION}' and 'kind: {VALUES_KIND}'"]
    problems = []
    metadata = document.get("metadata") or {}
    if metadata.get("env") != env_name:
        problems.append(f"metadata.env '{metadata.get('env')}' differs from the file name '{env_name}'")
    if template_name and metadata.get("template") != template_name:
        problems.append(f"metadata.template '{metadata.get('template')}' differs from the template '{template_name}'")
    spec = document.get("spec")
    if not isinstance(spec, dict):
        problems.append("'spec' must be a map: envDefinition and the objects by type and name")
    else:
        if CREDENTIALS.block in spec:
            problems.append("'spec.credentials': Inventory values have no credentials; set credential values in the "
                            "environment")
        known = {ENV_DEFINITION_BLOCK, *(t.block for t in OBJECT_TYPES)}
        problems += [f"'spec.{key}': unknown block, expected one of {', '.join(sorted(known))}"
                     for key in spec if key not in known]
    return problems


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


@dataclass
class ValuesInfo:
    applied: dict[ParamPath, Any] = field(default_factory=dict)
    not_applied: list[tuple[ParamPath, str]] = field(default_factory=list)


def load_values(values_file: Path, template_name: str | None) -> dict[ObjectKey, dict]:
    values_file = Path(values_file)
    try:
        document = read_plain(values_file)
    except ValueError as e:
        raise CliError(str(e)) from e
    problems = _format_problems(document, template_name, values_file.stem)
    if problems:
        raise CliError(f"Inventory values {values_file} are invalid:\n" + "\n".join(f"- {p}" for p in problems))
    return _values_objects(document["spec"])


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
            info.not_applied.append((param_path, "not in the template"))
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
