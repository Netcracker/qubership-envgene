import subprocess
from datetime import datetime, timezone
from pathlib import Path

from ruamel.yaml.comments import CommentedMap

from inventory_template_cli.export_rules import ExportSchema, export_credentials, export_object
from inventory_template_cli.models import (ENV_DEFINITION_BLOCK, OBJECT_TYPES, PARAM_SETS,
                                           TEMPLATE_API_VERSION, TEMPLATE_KIND, Diagnostics, EnvLocation, ExportRule,
                                           Mark, ParamPath, Place, ReportLine, format_path, relative)
from inventory_template_cli.object_format import duplicate_applications, param_set_problems
from inventory_template_cli.rules import RuleSet
from inventory_template_cli.source import read_source_environment
from inventory_template_cli.yaml_io import add_descriptions, find_null_value_paths, quote_strings, to_commented

UNKNOWN_COMMIT = "unknown"
ENV_DEFINITION_CONTENT_COLUMN = 6
ENTRY_CONTENT_COLUMN = 8


def export_template(source_env: EnvLocation, rules: RuleSet) -> tuple[CommentedMap, Diagnostics]:
    diagnostics = Diagnostics()
    repo, cluster, env = source_env.repo, source_env.cluster, source_env.env
    env_def_schema = rules.env_definition()
    source = read_source_environment(source_env, env_def_schema, diagnostics)
    env_def_content = _export(source.env_definition, env_def_schema, False, ENV_DEFINITION_BLOCK,
                              Place.ENV, source.env_definition_path, repo, diagnostics)
    spec: dict = {ENV_DEFINITION_BLOCK: {"content": env_def_content}}
    descriptions = {(ENV_DEFINITION_BLOCK, None): env_def_schema.descriptions(env_def_content)}
    for obj in source.objects:
        schema = rules.for_object(obj.ref.obj_type.block, obj.ref.name)
        exported = _export(obj.content, schema, obj.ref.obj_type.is_credentials, str(obj.ref), obj.place, obj.path,
                           repo, diagnostics)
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
    diagnostics.raise_if_errors()

    template = {
        "apiVersion": TEMPLATE_API_VERSION,
        "kind": TEMPLATE_KIND,
        "metadata": {
            "name": env,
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
            source_path: Path, repo: Path, diagnostics: Diagnostics) -> dict:
    defaulted: list[ParamPath] = []
    errors: list[str] = []
    if is_credentials:
        exported = export_credentials(content, schema, defaulted, errors)
    else:
        exported = export_object(content, schema, defaulted)
    for error in errors:
        diagnostics.error(f"{object_name}: {error}")

    to_fill = find_null_value_paths(exported)
    info = f"{place}, {len(to_fill)} to fill" if to_fill else f"{place}"
    if is_credentials:
        info += ", structure only"
    line = diagnostics.add(ReportLine(Mark.EXPORTED, object_name, info, verbose_details=[("to fill", to_fill)]))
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
