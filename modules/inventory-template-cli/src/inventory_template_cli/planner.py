from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import copy
import json

from jsonschema import Draft7Validator
from ruamel.yaml.comments import CommentedMap

from inventory_template_cli.export_rules import ExportSchema, RuleResolver, is_nested_map, planning_rule_resolver
from inventory_template_cli.locator import find_copies, find_object
from inventory_template_cli.models import (ENV_DEFINITION_BLOCK, ENV_DEFINITION_OBJECT_NAME, OBJECT_TYPES, PARAM_SETS,
                                           Action, Diagnostics, EnvLocation, ExportRule, InventoryObjectType,
                                           ItemStep, Mark, ObjectRef, ParamPath, Place, ReportLine, child_at,
                                           env_definition_path, find_item, format_path, identity_key, is_keyed_list,
                                           relative)
from inventory_template_cli.object_format import param_set_problems
from inventory_template_cli.references import collect_references
from inventory_template_cli.rules import RuleSet
from inventory_template_cli.values import ObjectKey, ValuesInfo, value_at
from inventory_template_cli.yaml_io import (find_null_value_paths, is_null_value, is_sops_encrypted, load_round_trip,
                                            merge_into, read_plain)

TEMPLATE_SCHEMA_PATH = Path(__file__).resolve().parent / "schemas" / "inventory-template.schema.json"


@dataclass
class ParamChanges:
    merge: dict = field(default_factory=dict)
    overwritten: list[ParamPath] = field(default_factory=list)
    added: list[ParamPath] = field(default_factory=list)
    added_nulls: list[ParamPath] = field(default_factory=list)
    filled: list[ParamPath] = field(default_factory=list)


Descriptions = dict[ParamPath, str]
Planned = tuple[dict, Descriptions] | None


@dataclass
class Plan:
    content: dict
    diagnostics: Diagnostics
    descriptions: dict[tuple[str, str | None], Descriptions] = field(default_factory=dict)


def plan(template: dict, target_env: EnvLocation, rules: RuleSet,
         values: dict[ObjectKey, ValuesInfo] | None = None) -> Plan:
    diagnostics = Diagnostics()
    _validate_template_format(template, diagnostics)
    diagnostics.raise_if_errors()

    repo, env_dir = target_env.repo, target_env.env_dir
    env_def_path = env_definition_path(env_dir)
    update = env_def_path.is_file()
    result = Plan({}, diagnostics)

    spec = template["spec"]
    _check_references(spec, env_dir, diagnostics)

    values = values or {}
    lines_before = len(diagnostics.lines)
    planned = _plan_env_definition(update, spec[ENV_DEFINITION_BLOCK]["content"], env_def_path, rules, repo,
                                   diagnostics)
    _report_values(diagnostics, lines_before, values.get((None, ENV_DEFINITION_OBJECT_NAME)), planned, env_def_path)
    if planned:
        result.content[ENV_DEFINITION_BLOCK], result.descriptions[(ENV_DEFINITION_BLOCK, None)] = planned
    for obj_type in OBJECT_TYPES:
        for entry in spec.get(obj_type.block) or []:
            lines_before = len(diagnostics.lines)
            planned = _plan_object(update, obj_type, entry, env_dir, rules, repo, diagnostics)
            _report_values(diagnostics, lines_before, values.get((obj_type.block, entry["name"])), planned,
                           repo / diagnostics.lines[-1].subject if len(diagnostics.lines) > lines_before else None)
            if planned:
                result.content.setdefault(obj_type.block, []).append(planned[0])
                result.descriptions[(obj_type.block, entry["name"])] = planned[1]
    diagnostics.raise_if_errors()
    diagnostics.to_fill = len(find_null_value_paths(result.content))
    return result


def _missing_descriptions(schema: ExportSchema, template_content: dict, target_text: str) -> Descriptions:
    document = load_round_trip(target_text)
    lines = target_text.splitlines()

    def has_comment(path: ParamPath) -> bool:
        parent: Any = document
        for key in path[:-1]:
            parent = child_at(parent, key)
        if not isinstance(parent, CommentedMap) or path[-1] not in parent:
            return False
        line = parent.lc.key(path[-1])[0]
        return line > 0 and lines[line - 1].lstrip().startswith("#")
    return {path: text for path, text in schema.descriptions(template_content).items() if not has_comment(path)}


def _validate_template_format(template: Any, diagnostics: Diagnostics) -> None:
    validator = Draft7Validator(json.loads(TEMPLATE_SCHEMA_PATH.read_text(encoding="utf-8")))
    for error in sorted(validator.iter_errors(template), key=lambda e: list(e.absolute_path)):
        location = ".".join(str(part) for part in error.absolute_path) or "<root>"
        diagnostics.error(f"Inventory template does not match the format at '{location}': {error.message}")


def _check_references(spec: dict, env_dir: Path, diagnostics: Diagnostics) -> None:
    in_template = {ObjectRef(obj_type, entry["name"]) for obj_type in OBJECT_TYPES
                   for entry in spec.get(obj_type.block) or []}
    for ref in collect_references(spec[ENV_DEFINITION_BLOCK]["content"]):
        if ref in in_template or find_object(env_dir, ref):
            continue
        diagnostics.error(f"{ref} is referenced in the template but is not in the template or in the repository")


def _plan_env_definition(update: bool, template_content: dict, env_def_path: Path, rules: RuleSet,
                         repo: Path, diagnostics: Diagnostics) -> Planned:
    subject = relative(env_def_path, repo)
    schema = rules.env_definition()
    if not update:
        diagnostics.add(_created_line(subject, template_content))
        return {"action": Action.CREATE.value, "content": template_content}, schema.descriptions(template_content)

    target = _read_target(env_def_path, diagnostics)
    if target is None:
        return None
    changes = compare(template_content, target, planning_rule_resolver(schema, is_credentials=False))
    _warn_orphans(target, merge_into(copy.deepcopy(target), changes.merge), diagnostics)
    return _planned_merge({}, subject, changes, schema, template_content, env_def_path, False, diagnostics)


def _plan_object(update: bool, obj_type: InventoryObjectType, entry: dict, env_dir: Path, rules: RuleSet,
                 repo: Path, diagnostics: Diagnostics) -> Planned:
    lines_before = len(diagnostics.lines)
    planned = _plan_object_file(update, obj_type, entry, env_dir, rules, repo, diagnostics)
    if len(diagnostics.lines) > lines_before:
        line = diagnostics.lines[-1]
        if planned and obj_type is PARAM_SETS:
            _check_param_set(planned[0], repo / line.subject, entry["name"], line.subject, diagnostics)
        used = (repo / line.subject).resolve()
        others = [path for path in find_copies(env_dir, ObjectRef(obj_type, entry["name"])) if path.resolve() != used]
        if others:
            line.warnings.append(f"other copies, not changed: {', '.join(relative(path, repo) for path in others)}\n"
                                 f"the EnvGene build reads {line.subject}")
    return planned


def _check_param_set(planned: dict, path: Path, name: str, subject: str, diagnostics: Diagnostics) -> None:
    content = planned["content"]
    if planned["action"] == Action.MERGE.value:
        content = merge_into(read_plain(path), copy.deepcopy(content))
    for problem in param_set_problems(content, name):
        diagnostics.error(f"{subject}: the ParameterSet {problem}")


def _plan_object_file(update: bool, obj_type: InventoryObjectType, entry: dict, env_dir: Path, rules: RuleSet,
                      repo: Path, diagnostics: Diagnostics) -> Planned:
    ref = ObjectRef(obj_type, entry["name"])
    place = Place(entry["place"])
    target_path = obj_type.target_path(env_dir, place, ref.name)
    planned = {"place": place.value, "name": ref.name}
    schema = rules.for_object(obj_type.block, ref.name)

    if not target_path.is_file():
        found = find_object(env_dir, ref)
        if found is not None and found.place is place:
            target_path = found.path
            planned["path"] = str(found.path)
        elif found is not None:
            diagnostics.error(f"{ref}: the file exists on another level {relative(found.path, repo)} "
                              f"(level {found.place.value}), but the template places it on level {place.value}")
            return None
    if not target_path.is_file():
        diagnostics.add(_created_line(relative(target_path, repo), entry["content"]))
        return {"action": Action.CREATE.value, **planned, "content": entry["content"]}, schema.descriptions(
            entry["content"])

    target = _read_target(target_path, diagnostics)
    if target is None:
        return None
    if not update:
        if place is Place.ENV:
            diagnostics.error(f"{ref}: the file already exists in the new environment: "
                              f"{relative(target_path, repo)}")
            return None
        line = diagnostics.add(ReportLine(Mark.UNCHANGED, relative(target_path, repo),
                                          f"shared ({place.value}), already exists, not changed"))
        missing = [format_path(path) for path in missing_paths(entry["content"], target)]
        if missing:
            line.warnings.append(f"in the template but not in the file: {', '.join(missing)}\n"
                                 f"a new environment does not change shared files; run generate-env again to add them")
        return None

    changes = compare(entry["content"], target, planning_rule_resolver(schema, obj_type.is_credentials))
    return _planned_merge(planned, relative(target_path, repo), changes, schema, entry["content"], target_path,
                          obj_type.is_credentials, diagnostics)


def _planned_merge(planned: dict, subject: str, changes: "ParamChanges", schema: ExportSchema, template_content: dict,
                   target_path: Path, is_credentials: bool, diagnostics: Diagnostics) -> Planned:
    text = target_path.read_text(encoding="utf-8")
    descriptions = _missing_descriptions(schema, template_content, text)
    if is_credentials and not changes.merge and is_sops_encrypted(text):
        descriptions = {}
    diagnostics.add(_merge_line(subject, changes, len(descriptions)))
    if not changes.merge and not descriptions:
        return None
    return {"action": Action.MERGE.value, **planned, "content": changes.merge}, descriptions


def _read_target(path: Path, diagnostics: Diagnostics) -> dict | None:
    try:
        return read_plain(path)
    except ValueError as e:
        diagnostics.error(str(e))
        return None


def compare(template_content: dict, target: dict, rule_of: RuleResolver) -> ParamChanges:
    changes = ParamChanges()
    changes.merge = _compare_map(template_content, target, (), rule_of, changes)
    return changes


def _compare_map(template_map: dict, target: Any, path: ParamPath, rule_of: RuleResolver,
                 changes: ParamChanges) -> dict:
    target_map = target if isinstance(target, dict) else {}
    merge = {}
    for key, template_value in template_map.items():
        param_path = (*path, str(key))
        if is_nested_map(template_value):
            nested = _compare_map(template_value, target_map.get(key), param_path, rule_of, changes)
            if nested:
                merge[key] = nested
            continue
        if is_keyed_list(template_value):
            items = _compare_items(template_value, target_map.get(key), param_path, rule_of, changes)
            if items:
                merge[key] = items
            continue
        rule = rule_of(param_path)
        present = key in target_map
        if rule is ExportRule.KEEP and (not present or target_map[key] != template_value):
            merge[key] = template_value
            (changes.overwritten if present else changes.added).append(param_path)
        elif rule is ExportRule.REQUIRE and not present:
            merge[key] = template_value
            changes.added.append(param_path)
            if is_null_value(template_value):
                changes.added_nulls.append(param_path)
        elif rule is ExportRule.REQUIRE and is_null_value(target_map[key]) and not is_null_value(template_value):
            merge[key] = template_value
            changes.filled.append(param_path)
    return merge


def _compare_items(template_items: list, target: Any, path: ParamPath, rule_of: RuleResolver,
                   changes: ParamChanges) -> list:
    merge = []
    for item in template_items:
        key = identity_key(item)
        item_path = (*path, ItemStep(item[key]))
        current = find_item(target, item[key])
        if current is None:
            merge.append(item)
            changes.added.append(item_path)
            changes.added_nulls += [item_path for _ in find_null_value_paths(item)]
            continue
        nested = _compare_map({k: v for k, v in item.items() if k != key}, current, item_path, rule_of, changes)
        if nested:
            merge.append({key: item[key], **nested})
    return merge


def missing_paths(template_content: dict, target: Any, path: ParamPath = ()) -> list[ParamPath]:
    target_map = target if isinstance(target, dict) else {}
    result = []
    for key, value in template_content.items():
        param_path = (*path, str(key))
        if key not in target_map:
            result.append(param_path)
        elif is_nested_map(value):
            result.extend(missing_paths(value, target_map[key], param_path))
        elif is_keyed_list(value):
            for item in value:
                item_key = identity_key(item)
                item_path = (*param_path, ItemStep(item[item_key]))
                current = find_item(target_map[key], item[item_key])
                if current is None:
                    result.append(item_path)
                else:
                    result.extend(missing_paths({k: v for k, v in item.items() if k != item_key}, current,
                                                item_path))
    return result


def _created_line(subject: str, content: dict) -> ReportLine:
    to_fill = find_null_value_paths(content)
    info = f"new, {len(to_fill)} to fill" if to_fill else "new"
    return ReportLine(Mark.CREATED, subject, info, verbose_details=[("to fill", to_fill)])


def _merge_line(subject: str, changes: ParamChanges, descriptions: int) -> ReportLine:
    if not changes.merge and not descriptions:
        return ReportLine(Mark.UNCHANGED, subject, "no changes")
    if changes.filled and not (changes.overwritten or changes.added or descriptions):
        return ReportLine(Mark.MERGED, subject, "")
    parts = [f"{len(changes.overwritten)} changed" if changes.overwritten else "",
             f"{len(changes.added)} added" if changes.added else "",
             f"{len(changes.added_nulls)} to fill" if changes.added_nulls else "",
             f"{descriptions} description{'s' if descriptions > 1 else ''}" if descriptions else ""]
    return ReportLine(Mark.MERGED, subject, ", ".join(part for part in parts if part), details=[
        ("changed by the template", [format_path(path) for path in changes.overwritten]),
        ("added", [format_path(path) for path in changes.added]),
    ])


def _warn_orphans(before: dict, after: dict, diagnostics: Diagnostics) -> None:
    remaining = set(collect_references(after))
    for ref in collect_references(before):
        if ref not in remaining:
            diagnostics.warning(f"{ref} is no longer referenced in env_definition.yml; its file is not deleted")


def _report_values(diagnostics: Diagnostics, lines_before: int, info: ValuesInfo | None, planned: Planned,
                   target_path: Path | None) -> None:
    if not info or len(diagnostics.lines) <= lines_before:
        return
    line = diagnostics.lines[-1]
    not_applied = [f"{format_path(path)} ({reason})" for path, reason in info.not_applied]
    from_values: list[ParamPath] = []
    if planned and planned[0]["action"] == Action.CREATE.value:
        from_values = list(info.applied)
    elif planned is None and line.mark is Mark.UNCHANGED and "shared" in line.info:
        not_applied += [f"{format_path(path)} (shared object already exists)" for path in info.applied]
    else:
        merged = planned[0]["content"] if planned else {}
        current = read_plain(target_path) if target_path and target_path.is_file() else {}
        for path, value in info.applied.items():
            if value_at(merged, path) == value:
                from_values.append(path)
            elif value_at(current, path) != value:
                not_applied.append(f"{format_path(path)} (value set in the environment)")
    if from_values:
        line.info = f"{line.info}, {len(from_values)} from values" if line.info else f"{len(from_values)} from values"
        diagnostics.from_values += len(from_values)
    line.details += [("from values", [format_path(path) for path in from_values]), ("not applied", not_applied)]
