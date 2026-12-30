import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ruamel.yaml.comments import CommentedMap

from inventory_template.export_rules import ExportSchema, export_credentials, export_object, is_nested_map
from inventory_template.models import (ENV_DEFINITION_BLOCK, ENV_DEFINITION_OBJECT_NAME, OBJECT_TYPES, PARAM_SETS,
                                           TEMPLATE_API_VERSION, TEMPLATE_KIND, Diagnostics, EnvLocation, ExportRule,
                                           ItemStep, Mark, ParamPath, Place, ReportLine, child_at, find_item,
                                           format_path, identity_key, is_keyed_list, relative)
from inventory_template.object_format import duplicate_applications, param_set_problems
from inventory_template.rules import (YAML_SUFFIXES, RuleSet, find_schema_file, object_dir, read_plain,
                                          schema_leaf_paths)
from inventory_template.source import SourceEnvironment, read_source_environment
from inventory_template.yaml_io import (add_descriptions, find_null_value_paths, is_null_value, quote_strings,
                                        to_commented)

UNKNOWN_COMMIT = "unknown"
ENV_DEFINITION_CONTENT_COLUMN = 6
ENTRY_CONTENT_COLUMN = 8


def export_template(source_env: EnvLocation, rules: RuleSet, name: str,
                    previous: dict | None = None, schema_dir: Path | None = None) -> tuple[CommentedMap, Diagnostics]:
    """Exports the reference environment by the export rules. `previous` is the template written earlier under the
    same name: new parameters and another reference environment are reported against it. `schema_dir` is checked
    for rules of parameters and objects that are no longer in the reference environment."""
    diagnostics = Diagnostics()
    repo, cluster, env = source_env.repo, source_env.cluster, source_env.env
    previous_contents = _contents(previous)
    _check_previous_source(previous, f"{cluster}/{env}", name, diagnostics)
    env_def_schema = rules.env_definition()
    source = read_source_environment(source_env, env_def_schema, diagnostics)
    env_def_content = _export(source.env_definition, env_def_schema, False, ENV_DEFINITION_BLOCK,
                              Place.ENV, source.env_definition_path, repo, diagnostics,
                              previous_contents.get((ENV_DEFINITION_BLOCK, None)), previous is not None)
    spec: dict = {ENV_DEFINITION_BLOCK: {"content": env_def_content}}
    descriptions = {(ENV_DEFINITION_BLOCK, None): env_def_schema.descriptions(env_def_content)}
    for obj in source.objects:
        schema = rules.for_object(obj.ref.obj_type.block, obj.ref.name)
        exported = _export(obj.content, schema, obj.ref.obj_type.is_credentials, str(obj.ref), obj.place, obj.path,
                           repo, diagnostics, previous_contents.get((obj.ref.obj_type.block, obj.ref.name)),
                           previous is not None)
        if obj.ref.obj_type is PARAM_SETS:
            duplicates = duplicate_applications(obj.content)
            for app_name in duplicates:
                diagnostics.error(f"{obj.ref}: application '{app_name}' occurs more than once in 'applications' of "
                                  f"{relative(obj.path, repo)}; leave one item per application")
            for problem in [] if duplicates else param_set_problems(exported, obj.ref.name):
                diagnostics.error(f"{obj.ref}: after the export rules the ParameterSet {problem}; check its schema")
        spec.setdefault(obj.ref.obj_type.block, []).append(
            {"name": obj.ref.name, "place": obj.place.value, "content": exported})
        descriptions[(obj.ref.obj_type.block, obj.ref.name)] = schema.descriptions(exported)
    if schema_dir is not None:
        _check_stale_rules(schema_dir, source, diagnostics)
    diagnostics.raise_if_errors()

    template = {
        "apiVersion": TEMPLATE_API_VERSION,
        "kind": TEMPLATE_KIND,
        "metadata": {
            "name": name,
            "source": f"{cluster}/{env}@{_commit(repo, diagnostics)}",
            "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "spec": _ordered_spec(spec),
    }
    diagnostics.to_fill = len(find_null_value_paths(spec))
    return _with_comments(template, descriptions), diagnostics


def _with_comments(template: dict, descriptions: dict[tuple[str, str | None], dict[ParamPath, str]]) -> CommentedMap:
    commented = to_commented(template)
    quote_strings(commented)
    spec = commented["spec"]
    add_descriptions(spec[ENV_DEFINITION_BLOCK]["content"], descriptions[(ENV_DEFINITION_BLOCK, None)],
                     ENV_DEFINITION_CONTENT_COLUMN)
    for obj_type in OBJECT_TYPES:
        for entry in spec.get(obj_type.block) or []:
            add_descriptions(entry["content"], descriptions[(obj_type.block, entry["name"])], ENTRY_CONTENT_COLUMN)
    return commented


def _export(content: dict, schema: ExportSchema, is_credentials: bool, object_name: str, place: Place,
            source_path: Path, repo: Path, diagnostics: Diagnostics, previous_content: dict | None = None,
            has_previous: bool = False) -> dict:
    defaulted: list[ParamPath] = []
    errors: list[str] = []
    if is_credentials:
        exported = export_credentials(content, schema, defaulted, errors)
    else:
        exported = export_object(content, schema, defaulted)
        errors += [f"parameter '{format_path(path)}' has the rule 'keep' but its value in the reference environment "
                   f"is envgeneNullValue: set a value in the reference environment or the rule 'require'"
                   for path in _keep_null_paths(content, schema)]
    for error in errors:
        diagnostics.error(f"{object_name}: {error}")

    to_fill = find_null_value_paths(exported)
    info = f"{place}, {len(to_fill)} to fill" if to_fill else f"{place}"
    if is_credentials:
        info += ", structure only"
    line = diagnostics.add(ReportLine(Mark.EXPORTED, object_name, info, verbose_details=[("to fill", to_fill)]))
    if has_previous:
        new = [format_path(p) for p in leaf_paths(exported) if previous_content is None
               or not _has_path(previous_content, p)]
        if previous_content is None:
            line.info += ", new object"
        elif new:
            line.details.append(("new since the previous template", new))
    if schema.is_missing:
        line.warnings.append(f"no export schema for this object, rule '{ExportRule.REQUIRE}' applied to all parameters")
    elif defaulted:
        line.warnings.append(f"no export rule, 'require' applied: {', '.join(format_path(p) for p in defaulted)}")
    return exported


def _ordered_spec(spec: dict) -> dict:
    order = [ENV_DEFINITION_BLOCK, *(obj_type.block for obj_type in OBJECT_TYPES)]
    return {block: spec[block] for block in order if block in spec}


def _commit(repo: Path, diagnostics: Diagnostics) -> str:
    try:
        result = subprocess.run(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"],
                                capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        diagnostics.warning(f"{repo} is not a git repository, metadata.source gets the commit '{UNKNOWN_COMMIT}'")
        return UNKNOWN_COMMIT
    return result.stdout.strip()


def _keep_null_paths(content: dict, schema: ExportSchema) -> list[ParamPath]:
    return [path for path in leaf_paths(content)
            if is_null_value(value_at_path(content, path)) and schema.rule_for(path) is ExportRule.KEEP]


def leaf_paths(node: Any, path: ParamPath = ()) -> list[ParamPath]:
    result = []
    for key, value in (node.items() if isinstance(node, dict) else []):
        param_path = (*path, str(key))
        if is_nested_map(value):
            result += leaf_paths(value, param_path)
        elif is_keyed_list(value):
            for item in value:
                item_key = identity_key(item)
                result += leaf_paths({k: v for k, v in item.items() if k != item_key},
                                     (*param_path, ItemStep(item[item_key])))
        else:
            result.append(param_path)
    return result


def value_at_path(content: Any, path: ParamPath) -> Any:
    node = content
    for step in path:
        node = child_at(node, step)
        if node is None:
            return None
    return node


def _has_path(content: Any, path: ParamPath) -> bool:
    node = content
    for step in path:
        if isinstance(step, ItemStep):
            node = find_item(node, step.identity)
            if node is None:
                return False
        elif isinstance(node, dict) and step in node:
            node = node[step]
        else:
            return False
    return True


def _contents(template: dict | None) -> dict[tuple[str, str | None], dict]:
    spec = (template or {}).get("spec") or {}
    contents: dict[tuple[str, str | None], dict] = {}
    env_def = (spec.get(ENV_DEFINITION_BLOCK) or {}).get("content")
    if isinstance(env_def, dict):
        contents[(ENV_DEFINITION_BLOCK, None)] = env_def
    for obj_type in OBJECT_TYPES:
        for entry in spec.get(obj_type.block) or []:
            if isinstance(entry, dict):
                contents[(obj_type.block, entry.get("name"))] = entry.get("content") or {}
    return contents


def _check_previous_source(previous: dict | None, source: str, name: str, diagnostics: Diagnostics) -> None:
    if not previous:
        return
    earlier = str((previous.get("metadata") or {}).get("source") or "").split("@")[0]
    if earlier and earlier != source:
        diagnostics.warning(f"Inventory Template '{name}' was exported from {earlier}, now from {source}: check that "
                            f"--name is right")


def _check_stale_rules(schema_dir: Path, source: SourceEnvironment, diagnostics: Diagnostics) -> None:
    in_reference = {(obj.ref.obj_type.block, obj.ref.name): obj.content for obj in source.objects}
    env_def_path = find_schema_file(schema_dir, None, ENV_DEFINITION_OBJECT_NAME)
    checks = [(env_def_path, source.env_definition, ENV_DEFINITION_OBJECT_NAME)] if env_def_path else []
    for obj_type in OBJECT_TYPES:
        folder = Path(schema_dir) / object_dir(obj_type.block)
        if not folder.is_dir():
            continue
        for path in sorted(folder.iterdir()):
            if not (path.is_file() and path.suffix in YAML_SUFFIXES):
                continue
            content = in_reference.get((obj_type.block, path.stem))
            if content is None:
                diagnostics.warning(f"schema {object_dir(obj_type.block)}/{path.name}: the object is not in the "
                                    f"reference environment (removed or renamed?); its rules are not used")
                continue
            checks.append((path, content, f"{object_dir(obj_type.block)}/{path.name}"))
    for path, content, subject in checks:
        try:
            spec = read_plain(path).get("spec")
        except ValueError:
            continue
        stale = [format_path(p) for p in schema_leaf_paths(spec) if not _has_path(content, p)]
        if stale:
            diagnostics.warning(f"schema {subject}: not in the reference environment (removed or renamed?): "
                                f"{', '.join(stale)}")
