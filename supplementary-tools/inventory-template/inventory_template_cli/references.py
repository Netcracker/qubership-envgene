from typing import Any

from inventory_template_cli.export_rules import RuleResolver
from inventory_template_cli.models import OBJECT_TYPES, ExportRule, ObjectRef, ParamPath
from inventory_template_cli.yaml_io import is_null_value


def collect_references(env_definition: dict, rule_of: RuleResolver | None = None) -> list[ObjectRef]:
    refs: list[ObjectRef] = []
    for obj_type in OBJECT_TYPES:
        for ref_path in obj_type.reference_paths:
            for names_path, names in _name_lists(_get(env_definition, ref_path), ref_path):
                if rule_of is not None and rule_of(names_path) is ExportRule.EXCLUDE:
                    continue
                for name in names:
                    ref = ObjectRef(obj_type, name)
                    if isinstance(name, str) and not is_null_value(name) and ref not in refs:
                        refs.append(ref)
    return refs


def _get(data: Any, path: ParamPath) -> Any:
    for key in path:
        if not isinstance(data, dict):
            return None
        data = data.get(key)
    return data


def _name_lists(value: Any, path: ParamPath) -> list[tuple[ParamPath, list]]:
    if isinstance(value, list):
        return [(path, value)]
    if isinstance(value, dict):
        result = []
        for key, child in value.items():
            if isinstance(child, list):
                result.append(((*path, str(key)), child))
            elif isinstance(child, str):
                result.append(((*path, str(key)), [child]))
        return result
    return []
