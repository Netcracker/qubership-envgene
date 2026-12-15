from collections.abc import Callable
from pathlib import Path
from typing import Any

from ruamel.yaml.scalarstring import DoubleQuotedScalarString

from inventory_template_cli.export_rules import (CREDENTIAL_DATA_KEY, CREDENTIAL_TYPE_KEY, SOPS_KEY, ExportSchema,
                                                 is_nested_map)
from inventory_template_cli.models import (ENV_DEFINITION_OBJECT_NAME, PARAM_SETS, CliError, Diagnostics,
                                           EnvLocation, ExportRule, ItemStep, Mark, ParamPath, ReportLine,
                                           find_item, format_path, identity_key, is_keyed_list, relative)
from inventory_template_cli.rules import (BRANCH_RULE_KEY, DESCRIPTION_YAML_KEY, README_NAME, OBJECT_TYPE_NAMES,
                                          SCHEMA_API_VERSION, SCHEMA_KIND, SchemaDirRules, find_schema_file, object_dir)
from inventory_template_cli.source import SourceObject, read_source_environment
from inventory_template_cli.yaml_io import dump, load_round_trip, write_text

DEFAULT_RULE = ExportRule.REQUIRE
PARAM_SET_STRUCTURAL_RULES = {"name": ExportRule.KEEP, "version": ExportRule.EXCLUDE}
README_TEMPLATE = Path(__file__).resolve().parent / "schema_readme.md"

YAML_HEADER = """\
# Draft of init-schemas, edit by hand. See README.md.
# keep: value copied. require: envgeneNullValue, set in each environment. exclude: not transferred.
# _rule: rule of a parameter or a whole map. _description: shown above the parameter in the new environment.
"""


def init_schemas(source_env: EnvLocation, schema_dir: Path) -> Diagnostics:
    diagnostics = Diagnostics()
    schema_dir = Path(schema_dir)
    rules = SchemaDirRules(schema_dir)
    source = read_source_environment(source_env, rules.env_definition(), diagnostics)
    diagnostics.raise_if_errors()

    writes: list[tuple[Path, str]] = []
    env_def_draft = _env_definition_draft(source.env_definition)
    _plan_file(writes, schema_dir, None, ENV_DEFINITION_OBJECT_NAME, "Environment Inventory", env_def_draft,
               diagnostics, source_env)
    for obj in source.objects:
        warnings: list[str] = []
        yaml_draft = _object_yaml_draft(obj, warnings)
        block = obj.ref.obj_type.block
        line = _plan_file(writes, schema_dir, block, obj.ref.name, f"{obj.place}", yaml_draft, diagnostics,
                          source_env)
        if line.mark is Mark.CREATED:
            line.warnings += warnings

    readme = schema_dir / README_NAME
    if not readme.exists():
        writes.append((readme, README_TEMPLATE.read_text(encoding="utf-8").replace("{env}", str(source_env))))
        diagnostics.add(ReportLine(Mark.CREATED, README_NAME, "how to edit the schemas"))

    for path, text in writes:
        write_text(path, text)
    return diagnostics


def _plan_file(writes: list[tuple[Path, str]], schema_dir: Path, block: str | None, name: str, info: str,
               yaml_draft: dict, diagnostics: Diagnostics, source_env: EnvLocation) -> ReportLine:
    existing = find_schema_file(schema_dir, block, name)
    folder = schema_dir if block is None else schema_dir / object_dir(block)
    if existing is None:
        path = folder / f"{name}.yml"
        document = {"apiVersion": SCHEMA_API_VERSION, "kind": SCHEMA_KIND,
                    "metadata": {"objectType": OBJECT_TYPE_NAMES[block], "name": name, "source": str(source_env)},
                    "spec": yaml_draft}
        text = YAML_HEADER + dump(document)
        writes.append((path, text))
        return diagnostics.add(ReportLine(Mark.CREATED, relative(path, schema_dir),
                                          f"{info}, {_plural(_count(yaml_draft), 'parameter')}"))
    subject = relative(existing, schema_dir)
    content = load_round_trip(existing.read_text(encoding="utf-8"))
    if content.get("kind") != SCHEMA_KIND or not isinstance(content.get("spec"), dict):
        raise CliError(f"export schema {existing} has an older format (no 'kind: {SCHEMA_KIND}' and 'spec'); "
                       f"remove it and run init-schemas again")
    added = _add_missing(content["spec"], yaml_draft, ())
    if not added:
        return diagnostics.add(ReportLine(Mark.UNCHANGED, subject, "already described"))
    writes.append((existing, dump(content)))
    return diagnostics.add(ReportLine(Mark.MERGED, subject, _plural(len(added), "new parameter"),
                                      details=[("added", [format_path(path) for path in added])]))


def _leaf(rule: str, description: str = "") -> dict:
    return {BRANCH_RULE_KEY: rule, DESCRIPTION_YAML_KEY: DoubleQuotedScalarString(description)}


def _env_definition_draft(env_definition: dict) -> dict:
    shipped = ExportSchema.shipped_env_definition()

    def node(value: Any, path: ParamPath) -> Any:
        description = shipped.description_for(path)
        if is_nested_map(value):
            children = {str(key): node(child, (*path, str(key))) for key, child in value.items()}
            return {DESCRIPTION_YAML_KEY: description, **children} if description else children
        return _leaf((shipped.rule_for(path) or DEFAULT_RULE).value, description or "")
    return {str(key): node(value, (str(key),)) for key, value in env_definition.items()}


def _object_yaml_draft(obj: SourceObject, warnings: list[str]) -> dict:
    if obj.ref.obj_type.is_credentials:
        return _credentials_mirror(obj.content)
    is_param_set = obj.ref.obj_type is PARAM_SETS

    def rule_of(path: ParamPath) -> str:
        if is_param_set and len(path) == 1 and path[0] in PARAM_SET_STRUCTURAL_RULES:
            return PARAM_SET_STRUCTURAL_RULES[path[0]].value
        return DEFAULT_RULE.value
    return _mirror(obj.content, (), rule_of)


def _mirror(content: dict, path: ParamPath, rule_of: Callable[[ParamPath], str]) -> dict:
    def node(value: Any, param_path: ParamPath) -> Any:
        if is_nested_map(value):
            return _mirror(value, param_path, rule_of)
        if is_keyed_list(value):
            return [_mirror_item(item, param_path, rule_of) for item in value]
        return _leaf(rule_of(param_path))
    return {str(key): node(value, (*path, str(key))) for key, value in content.items()}


def _mirror_item(item: dict, path: ParamPath, rule_of: Callable[[ParamPath], str]) -> dict:
    key = identity_key(item)
    fields = {k: v for k, v in item.items() if k != key}
    return {key: item[key], **_mirror(fields, (*path, ItemStep(item[key])), rule_of)}


def _credentials_mirror(content: dict) -> dict:
    result = {}
    for cred_id, credential in content.items():
        if cred_id == SOPS_KEY or not isinstance(credential, dict):
            continue
        node = {}
        for key, value in credential.items():
            if key == CREDENTIAL_TYPE_KEY:
                continue
            if key == CREDENTIAL_DATA_KEY and isinstance(value, dict):
                node[key] = {str(field_name): _leaf(DEFAULT_RULE.value) for field_name in value}
            elif is_nested_map(value):
                node[str(key)] = _mirror(value, (str(cred_id), str(key)), lambda _: DEFAULT_RULE.value)
            else:
                node[str(key)] = _leaf(DEFAULT_RULE.value)
        result[str(cred_id)] = node
    return result


def _add_missing(existing: Any, draft: dict, path: ParamPath) -> list[ParamPath]:
    if not isinstance(existing, dict):
        return []
    added = []
    for key, value in draft.items():
        if key in (BRANCH_RULE_KEY, DESCRIPTION_YAML_KEY):
            continue
        if key not in existing:
            existing[key] = value
            added.append((*path, key))
        elif isinstance(value, dict) and not _is_leaf_spec(existing[key]):
            added += _add_missing(existing[key], value, (*path, key))
        elif isinstance(value, list) and isinstance(existing[key], list):
            added += _add_missing_items(existing[key], value, (*path, key))
    return added


def _add_missing_items(existing: list, draft: list, path: ParamPath) -> list[ParamPath]:
    added = []
    for item in draft:
        key = identity_key(item)
        item_path = (*path, ItemStep(item[key]))
        current = find_item(existing, item[key])
        if current is None:
            existing.append(item)
            added.append(item_path)
        else:
            added += _add_missing(current, {k: v for k, v in item.items() if k != key}, item_path)
    return added


def _is_leaf_spec(node: Any) -> bool:
    return isinstance(node, str) or (isinstance(node, dict) and set(node) <= {BRANCH_RULE_KEY, DESCRIPTION_YAML_KEY})


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _count(draft: Any) -> int:
    if isinstance(draft, list):
        return sum(_count({k: v for k, v in item.items() if k != identity_key(item)}) for item in draft)
    if isinstance(draft, dict):
        if _is_leaf_spec(draft):
            return 1
        return sum(_count(value) for key, value in draft.items() if key not in (BRANCH_RULE_KEY, DESCRIPTION_YAML_KEY))
    return 1
