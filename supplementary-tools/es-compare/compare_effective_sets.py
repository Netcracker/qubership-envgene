#!/usr/bin/env python3
"""Compare parameter and credential values from two EnvGene effective sets."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

try:
    import yaml
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
except ImportError as exc:  # pragma: no cover - environment-specific message
    raise SystemExit(
        "PyYAML and openpyxl are required. Run this script through python3."
    ) from exc


APPLICATION_CONTEXTS = {"deployment", "runtime"}
SKIP_CONTEXTS = {"cleanup"}
IGNORED_VALUE_KEY_LEAVES = frozenset({"DEPLOYMENT_SESSION_ID"})
TYPE_MATCH_COLOR = "C6EFCE"
YAML_SUFFIXES = {".yaml", ".yml"}
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parents[1] / "tmp"
DEFAULT_CATALOG_DIR = (
    Path(__file__).resolve().parents[1] / "artifacts" / "helm-parameter-catalog"
)
CONTEXT_SCOPES = {
    "deployment": "deployment",
    "pipeline": "pipeline",
    "runtime": "runtime",
    "topology": "topology",
}
EXCLUSION_SECTIONS = {
    "deployment": "deployParameters",
    "runtime": "runtimeParameters",
    "pipeline": "pipelineParameters",
    "topology": "topologyParameters",
}
PERSISTED_RANKS = frozenset({"excluded", "discuss"})


class CompareError(RuntimeError):
    """Expected input or YAML parsing failure."""


@dataclass(frozen=True)
class ComparisonTarget:
    root: Path
    env_id: str
    cluster: str
    environment: str
    namespaces: tuple[str, ...]


@dataclass(frozen=True)
class ApplicationRow:
    context: str
    namespace: str
    application: str
    first_present: bool
    second_present: bool


@dataclass(frozen=True)
class ParameterCatalogs:
    supported: dict[str, frozenset[str]]
    types: dict[str, dict[str, frozenset[str]]]


@dataclass(frozen=True)
class DifferenceRow:
    context: str
    namespace: str
    application: str
    file_path: str
    key_path: str
    first_value: Any
    second_value: Any
    difference_kind: str
    rank: str


@dataclass(frozen=True)
class Exclusion:
    scope: str
    namespaces: frozenset[str]
    name: str
    reason: str | None
    rank: str = "excluded"


def parse_env_id(value: str) -> tuple[str, str]:
    parts = value.strip("/").split("/")
    if len(parts) != 2 or not all(parts):
        raise argparse.ArgumentTypeError(
            f"Expected cluster/environment notation, received {value!r}"
        )
    return parts[0], parts[1]


def effective_set_path(value: str) -> Path:
    path = Path(value).expanduser().resolve()
    if not path.is_dir():
        raise argparse.ArgumentTypeError(f"Effective-set directory does not exist: {path}")
    return path


def discover_namespaces(root: Path) -> tuple[str, ...]:
    namespaces: set[str] = set()
    for context in APPLICATION_CONTEXTS:
        context_dir = root / context
        if context_dir.is_dir():
            namespaces.update(
                entry.name for entry in context_dir.iterdir() if entry.is_dir()
            )
    return tuple(sorted(namespaces))


def create_target(root: Path, env_id: str) -> ComparisonTarget:
    cluster, environment = parse_env_id(env_id)
    return ComparisonTarget(root, env_id, cluster, environment, discover_namespaces(root))


def validate_targets(first: ComparisonTarget, second: ComparisonTarget) -> None:
    for target in (first, second):
        if not any((target.root / name).is_dir() for name in APPLICATION_CONTEXTS):
            raise CompareError(
                f"{target.root} does not contain deployment/ or runtime/ effective-set data"
            )
    if len(first.namespaces) != len(second.namespaces):
        raise CompareError(
            "The effective sets expose different namespace counts; provide comparable "
            f"outputs (first: {first.namespaces}, second: {second.namespaces})."
        )


def load_deployment_postfix_mapping(path: Path | None) -> dict[str, str]:
    """Load optional old-to-new deployment postfix mappings from YAML."""
    if path is None or not path.is_file():
        return {}
    data = load_yaml(path)
    if not isinstance(data, dict) or set(data) != {"deploymentPostfixes"}:
        raise CompareError(
            f"{path} must contain only a deploymentPostfixes mapping"
        )
    postfixes = data["deploymentPostfixes"]
    if (
        not isinstance(postfixes, dict)
        or not all(
            isinstance(old, str)
            and old
            and isinstance(new, str)
            and new
            for old, new in postfixes.items()
        )
        or len(set(postfixes.values())) != len(postfixes)
    ):
        raise CompareError(
            f"{path} deploymentPostfixes must map unique non-empty old postfixes to new postfixes"
        )
    return postfixes


def namespace_replacement_pairs(
    first: ComparisonTarget,
    second: ComparisonTarget,
    deployment_postfixes: dict[str, str] | None = None,
) -> tuple[tuple[str, str], ...]:
    """Return second-to-first substitutions for namespace directory names."""
    deployment_postfixes = deployment_postfixes or {}
    unknown_old = set(deployment_postfixes) - set(first.namespaces)
    unknown_new = set(deployment_postfixes.values()) - set(second.namespaces)
    if unknown_old or unknown_new:
        details = []
        if unknown_old:
            details.append(f"first effective set: {', '.join(sorted(unknown_old))}")
        if unknown_new:
            details.append(f"second effective set: {', '.join(sorted(unknown_new))}")
        raise CompareError(
            "Deployment postfix mapping references unknown namespaces ("
            + "; ".join(details)
            + ")."
        )
    mapped_old = set(deployment_postfixes)
    mapped_new = set(deployment_postfixes.values())
    namespace_pairs = dict(
        zip(
            (name for name in second.namespaces if name not in mapped_new),
            (name for name in first.namespaces if name not in mapped_old),
        )
    )
    namespace_pairs.update(
        {new_postfix: old_postfix for old_postfix, new_postfix in deployment_postfixes.items()}
    )
    return tuple(namespace_pairs.items())


def replacement_pairs(
    first: ComparisonTarget,
    second: ComparisonTarget,
    deployment_postfixes: dict[str, str] | None = None,
) -> tuple[tuple[str, str], ...]:
    """Return non-postfix substitutions for filenames, keys, and values."""
    deployment_postfixes = deployment_postfixes or {}
    namespace_pairs = namespace_replacement_pairs(first, second, deployment_postfixes)
    configured_new_postfixes = set(deployment_postfixes.values())
    pairs = [
        (second.cluster, first.cluster),
        (second.environment, first.environment),
        *(pair for pair in namespace_pairs if pair[0] not in configured_new_postfixes),
    ]
    return tuple(sorted((pair for pair in pairs if pair[0] != pair[1]), key=lambda pair: len(pair[0]), reverse=True))


def normalize(value: str, pairs: tuple[tuple[str, str], ...]) -> str:
    result = value
    for second_value, first_value in pairs:
        result = result.replace(second_value, first_value)
    return result


def relevant_yaml_files(root: Path) -> Iterator[Path]:
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in YAML_SUFFIXES:
            continue
        relative = path.relative_to(root)
        if relative.parts and relative.parts[0] in SKIP_CONTEXTS:
            continue
        name = path.name.lower()
        if "parameter" in name or "credential" in name:
            yield path


def application_directories(root: Path) -> dict[tuple[str, str, str], Path]:
    results: dict[tuple[str, str, str], Path] = {}
    for context in APPLICATION_CONTEXTS:
        context_dir = root / context
        if not context_dir.is_dir():
            continue
        for namespace_dir in sorted(path for path in context_dir.iterdir() if path.is_dir()):
            for app_dir in sorted(path for path in namespace_dir.iterdir() if path.is_dir()):
                results[(context, namespace_dir.name, app_dir.name)] = app_dir
    return results


def load_yaml(path: Path) -> Any:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise CompareError(f"Cannot read YAML file {path}: {exc}") from exc


def load_exclusions(path: Path | None) -> list[Exclusion]:
    """Load exclusions in the instance repository's comparison-exclusions format."""
    if path is None or not path.is_file():
        return []
    data = load_yaml(path)
    if data is None:
        return []
    if not isinstance(data, dict):
        raise CompareError(f"Expected a YAML mapping in exclusions file {path}")

    exclusions = []
    unknown_sections = set(data) - set(EXCLUSION_SECTIONS.values())
    if unknown_sections:
        raise CompareError(
            f"Unsupported exclusions section(s) in {path}: {', '.join(sorted(unknown_sections))}"
        )
    for scope, section in EXCLUSION_SECTIONS.items():
        entries = data.get(section, [])
        if not isinstance(entries, list):
            raise CompareError(f"{path} {section} must be a list")
        for entry in entries:
            if not isinstance(entry, dict):
                raise CompareError(f"{path} {section} entries must be mappings")
            namespaces, name, reason = entry.get("namespaces"), entry.get("name"), entry.get("reason")
            rank = entry.get("rank", "excluded")
            if (
                not isinstance(namespaces, list)
                or not all(isinstance(namespace, str) for namespace in namespaces)
                or not isinstance(name, str)
                or not name
                or (reason is not None and not isinstance(reason, str))
                or rank not in PERSISTED_RANKS
                or set(entry) - {"namespaces", "name", "reason", "rank"}
            ):
                raise CompareError(
                    f"{path} {section} entries require namespaces, name, optional reason, "
                    f"and optional rank ({', '.join(sorted(PERSISTED_RANKS))})"
                )
            exclusions.append(Exclusion(scope, frozenset(namespaces), name, reason, rank))
    return exclusions


def exclusion_reason(
    exclusions: list[Exclusion], scope: str, namespace: str, key_path: str
) -> str | None:
    matches = [
        exclusion.reason
        for exclusion in exclusions
        if exclusion.scope == scope
        and exclusion.name == key_path
        and (namespace in exclusion.namespaces or (not namespace and not exclusion.namespaces))
    ]
    if len(set(matches)) > 1:
        raise CompareError(
            f"Conflicting exclusion reasons for {scope}/{namespace}/{key_path}"
        )
    return matches[0] if matches else None


def is_excluded(
    exclusions: list[Exclusion], scope: str, namespace: str, key_path: str
) -> bool:
    return any(
        exclusion.scope == scope
        and exclusion.name == key_path
        and (namespace in exclusion.namespaces or (not namespace and not exclusion.namespaces))
        for exclusion in exclusions
    )


def persisted_rank(
    exclusions: list[Exclusion], scope: str, namespace: str, key_path: str
) -> str | None:
    matches = [
        exclusion.rank
        for exclusion in exclusions
        if exclusion.scope == scope
        and exclusion.name == key_path
        and (namespace in exclusion.namespaces or (not namespace and not exclusion.namespaces))
    ]
    if len(set(matches)) > 1:
        raise CompareError(
            f"Conflicting persisted ranks for {scope}/{namespace}/{key_path}"
        )
    return matches[0] if matches else None


def apply_exclusions(
    differences: list[DifferenceRow], exclusions: list[Exclusion]
) -> list[DifferenceRow]:
    applied = []
    for row in differences:
        rank = persisted_rank(
            exclusions, scope_for_context(row.context), row.namespace, row.key_path
        )
        applied.append(replace(row, rank=rank) if rank is not None else row)
    return applied


def read_workbook_exclusions(path: Path) -> list[Exclusion]:
    """Read user-reviewed exclusions from a previously generated report."""
    if not path.is_file():
        return []
    try:
        workbook = load_workbook(path, read_only=True, data_only=False)
        if "Parameter difference summary" not in workbook.sheetnames:
            raise CompareError(f"{path} has no Parameter difference summary sheet")
        sheet = workbook["Parameter difference summary"]
        headers = {cell.value: index for index, cell in enumerate(next(sheet.iter_rows()))}
        required = {"Scope", "Namespace", "Key path", "Rank"}
        if missing := required - set(headers):
            raise CompareError(f"{path} is missing exclusion columns: {', '.join(sorted(missing))}")
        reason_column = headers.get("Reason")
        exclusions = []
        for row in sheet.iter_rows(min_row=2, values_only=True):
            if row[headers["Rank"]] not in PERSISTED_RANKS:
                continue
            scope, namespace, name = (
                row[headers["Scope"]],
                row[headers["Namespace"]],
                row[headers["Key path"]],
            )
            if namespace is None and scope in {"pipeline", "topology"}:
                namespace = ""
            if scope not in EXCLUSION_SECTIONS or not isinstance(namespace, str) or not isinstance(name, str) or not name:
                continue
            reason = row[reason_column] if reason_column is not None else None
            exclusions.append(
                Exclusion(
                    scope,
                    frozenset({namespace}),
                    name,
                    reason if isinstance(reason, str) else None,
                    row[headers["Rank"]],
                )
            )
        return exclusions
    except CompareError:
        raise
    except Exception as exc:
        raise CompareError(f"Cannot read exclusions from workbook {path}: {exc}") from exc


def merge_exclusions(
    existing: list[Exclusion], reviewed: list[Exclusion]
) -> list[Exclusion]:
    """Let reviewed workbook rows update existing scope/name/namespace entries."""
    values: dict[tuple[str, str, str], tuple[str, str | None]] = {}
    for exclusion in [*existing, *reviewed]:
        for namespace in exclusion.namespaces:
            values[(exclusion.scope, exclusion.name, namespace)] = (
                exclusion.rank,
                exclusion.reason,
            )
    grouped: dict[tuple[str, str, str, str | None], set[str]] = {}
    for (scope, name, namespace), (rank, reason) in values.items():
        grouped.setdefault((scope, name, rank, reason), set()).add(namespace)
    return [
        Exclusion(scope, frozenset(namespaces), name, reason, rank)
        for (scope, name, rank, reason), namespaces in sorted(grouped.items())
    ]


def write_exclusions(path: Path, exclusions: list[Exclusion]) -> None:
    data: dict[str, list[dict[str, Any]]] = {}
    for scope, section in EXCLUSION_SECTIONS.items():
        entries = [
            exclusion
            for exclusion in exclusions
            if exclusion.scope == scope
        ]
        if entries:
            data[section] = [
                {
                    "namespaces": sorted(exclusion.namespaces),
                    "name": exclusion.name,
                    **({"reason": exclusion.reason} if exclusion.reason is not None else {}),
                    **({"rank": exclusion.rank} if exclusion.rank != "excluded" else {}),
                }
                for exclusion in entries
            ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


def catalog_parameter_types(catalog: dict[str, Any]) -> dict[str, frozenset[str]]:
    """Collect declared JSON Schema types per parameter across an application's services."""
    declared: dict[str, set[str]] = {}
    services = catalog.get("services")
    if not isinstance(services, list):
        return {}
    for service in services:
        if not isinstance(service, dict):
            continue
        for parameter in service.get("parameters") or []:
            if not isinstance(parameter, dict):
                continue
            key, value_type = parameter.get("key"), parameter.get("type")
            if not isinstance(key, str) or value_type is None:
                continue
            names = value_type if isinstance(value_type, list) else [value_type]
            declared.setdefault(key, set()).update(
                name for name in names if isinstance(name, str)
            )
    return {key: frozenset(names) for key, names in declared.items() if names}


def load_catalogs(catalog_dir: Path) -> ParameterCatalogs:
    supported: dict[str, frozenset[str]] = {}
    types: dict[str, dict[str, frozenset[str]]] = {}
    if not catalog_dir.is_dir():
        return ParameterCatalogs(supported, types)
    for path in sorted(catalog_dir.glob("*.yaml")):
        if path.name == "index.yaml":
            continue
        data = load_yaml(path)
        if not isinstance(data, dict):
            raise CompareError(f"Expected a YAML mapping in Helm catalog {path}")
        application = data.get("application")
        parameters = data.get("supportedParameters")
        if not isinstance(application, dict) or not isinstance(application.get("name"), str):
            raise CompareError(f"Helm catalog {path} has no application.name")
        if not isinstance(parameters, list) or not all(
            isinstance(parameter, str) for parameter in parameters
        ):
            raise CompareError(f"Helm catalog {path} has invalid supportedParameters")
        name = application["name"]
        supported[name] = frozenset(parameters)
        types[name] = catalog_parameter_types(data)
    return ParameterCatalogs(supported, types)


def load_supported_parameters(catalog_dir: Path) -> dict[str, frozenset[str]]:
    return load_catalogs(catalog_dir).supported


def json_schema_types(value: Any) -> frozenset[str]:
    if isinstance(value, bool):
        return frozenset({"boolean"})
    if isinstance(value, str):
        return frozenset({"string"})
    if isinstance(value, int):
        return frozenset({"integer", "number"})
    if isinstance(value, float):
        return frozenset({"number"})
    if value is None:
        return frozenset({"null"})
    if isinstance(value, dict):
        return frozenset({"object"})
    if isinstance(value, list):
        return frozenset({"array"})
    return frozenset()


def matches_schema_type(value: Any, declared: frozenset[str]) -> bool:
    return bool(json_schema_types(value) & declared)


def is_ignored_value_key(key_path: str) -> bool:
    return key_path.rsplit(".", 1)[-1] in IGNORED_VALUE_KEY_LEAVES


def flatten_yaml(
    value: Any,
    path: str = "",
    root_values: dict[Any, Any] | None = None,
) -> dict[str, Any]:
    at_root = not path and root_values is None
    if isinstance(value, dict):
        if at_root:
            root_values = {key: child for key, child in value.items() if not isinstance(child, dict)}
        if not value:
            return {path: {}}
        result: dict[str, Any] = {}
        for key in sorted(value, key=lambda item: str(item)):
            child_value = value[key]
            if (
                not at_root
                and root_values is not None
                and key in root_values
                and child_value == root_values[key]
            ):
                continue
            child = f"{path}.{key}" if path else str(key)
            result.update(flatten_yaml(child_value, child, root_values))
        return result
    if isinstance(value, list):
        if not value:
            return {path: []}
        result = {}
        for index, item in enumerate(value):
            child = f"{path}[{index}]"
            result.update(flatten_yaml(item, child, root_values))
        return result
    return {path: value}


def is_env_specific(first_value: Any, second_value: Any, pairs: tuple[tuple[str, str], ...]) -> bool:
    if not pairs:
        return False
    first_rendered = json.dumps(first_value, sort_keys=True, default=str)
    second_rendered = json.dumps(second_value, sort_keys=True, default=str)
    return first_rendered == normalize(second_rendered, pairs)


def display_value(value: Any) -> str:
    if value is None:
        return "<missing>"
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def scope_for_context(context: str) -> str:
    return CONTEXT_SCOPES.get(context, context)


def file_identity(
    path: Path,
    root: Path,
    pairs: tuple[tuple[str, str], ...],
    namespace_pairs: tuple[tuple[str, str], ...] | None = None,
) -> tuple[str, str, str, str]:
    namespace_pairs = namespace_pairs if namespace_pairs is not None else pairs
    parts = path.relative_to(root).parts
    context = parts[0]
    if context in APPLICATION_CONTEXTS and len(parts) >= 4:
        namespace = normalize(parts[1], namespace_pairs)
        application = parts[2]
        return context, namespace, application, normalize("/".join(parts[3:]), pairs)
    return context, "", "", normalize("/".join(parts[1:]), pairs)


def is_deployment_parameter(context: str, file_path: str) -> bool:
    return (
        context == "deployment"
        and "credential" not in file_path.lower()
        and "parameter" in file_path.lower()
    )


def is_per_service_parameter_file(file_path: str) -> bool:
    return "per-service-parameters" in file_path.lower()


def rank_difference(
    context: str,
    application: str,
    file_path: str,
    key_path: str,
    first_value: Any,
    second_value: Any,
    pairs: tuple[tuple[str, str], ...],
    supported_parameters: dict[str, frozenset[str]],
) -> str:
    if is_env_specific(first_value, second_value, pairs):
        return "env_specific"
    if (
        is_deployment_parameter(context, file_path)
        and not is_per_service_parameter_file(file_path)
        and application in supported_parameters
        and key_path not in supported_parameters[application]
    ):
        return "not_needed"
    return "mismatch"


def difference_group(row: DifferenceRow) -> tuple[str, str, str, str, str, str]:
    return (
        scope_for_context(row.context),
        row.namespace,
        row.key_path,
        display_value(row.first_value),
        display_value(row.second_value),
        row.difference_kind,
    )


def type_verdict(
    row: DifferenceRow,
    parameter_types: dict[str, dict[str, frozenset[str]]],
) -> tuple[bool, bool] | None:
    """Report which sides satisfy the Helm schema type, or None when the schema is silent."""
    if row.difference_kind != "type_mismatch":
        return None
    if not is_deployment_parameter(row.context, row.file_path):
        return None
    declared = parameter_types.get(row.application, {}).get(row.key_path)
    if not declared:
        return None
    return (
        matches_schema_type(row.first_value, declared),
        matches_schema_type(row.second_value, declared),
    )


def summarize_type_verdicts(
    differences: list[DifferenceRow],
    parameter_types: dict[str, dict[str, frozenset[str]]],
) -> dict[tuple[str, str, str, str, str, str, str], tuple[bool, bool]]:
    """Keep a grouped verdict only when every row in the group agrees."""
    grouped: dict[tuple[str, str, str, str, str, str, str], set[tuple[bool, bool] | None]] = {}
    for row in differences:
        identity = (*difference_group(row), row.rank)
        grouped.setdefault(identity, set()).add(type_verdict(row, parameter_types))
    verdicts = {}
    for identity, values in grouped.items():
        if len(values) != 1:
            continue
        verdict = next(iter(values))
        if verdict is not None:
            verdicts[identity] = verdict
    return verdicts


def index_files(
    root: Path,
    pairs: tuple[tuple[str, str], ...],
    namespace_pairs: tuple[tuple[str, str], ...] | None = None,
) -> dict[tuple[str, str, str, str], Path]:
    index: dict[tuple[str, str, str, str], Path] = {}
    for path in relevant_yaml_files(root):
        identity = file_identity(path, root, pairs, namespace_pairs)
        if identity in index:
            raise CompareError(f"Multiple files normalize to {identity}: {index[identity]}, {path}")
        index[identity] = path
    return index


def compare_applications(
    first: ComparisonTarget,
    second: ComparisonTarget,
    pairs: tuple[tuple[str, str], ...],
    target_postfixes: dict[str, str] | None = None,
    namespace_pairs: tuple[tuple[str, str], ...] | None = None,
) -> list[ApplicationRow]:
    target_postfixes = target_postfixes or {}
    namespace_pairs = namespace_pairs if namespace_pairs is not None else pairs
    first_apps = application_directories(first.root)
    second_apps = application_directories(second.root)
    normalized_first = {
        (context, namespace, application): (context, namespace, application)
        for context, namespace, application in first_apps
    }
    normalized_second = {
        (context, normalize(namespace, namespace_pairs), application): (context, namespace, application)
        for context, namespace, application in second_apps
    }
    rows = []
    for context, namespace, application in sorted(set(normalized_first) | set(normalized_second)):
        rows.append(
            ApplicationRow(
                context,
                target_postfixes.get(namespace, namespace),
                application,
                (context, namespace, application) in normalized_first,
                (context, namespace, application) in normalized_second,
            )
        )
    return rows


def is_parameter_file(file_path: str) -> bool:
    name = file_path.lower()
    return "parameter" in name and "credential" not in name


def is_credentials_file(file_path: str) -> bool:
    return "credential" in file_path.lower()


def merge_relocated_values(rows: list[DifferenceRow]) -> list[DifferenceRow]:
    """Ignore equal relocations and represent unequal ones as a single difference."""
    grouped: dict[tuple[str, str, str, str], list[DifferenceRow]] = {}
    for row in rows:
        if row.difference_kind not in {"missing_key", "extra_key"} or not row.key_path:
            continue
        grouped.setdefault(
            (row.context, row.namespace, row.application, row.key_path), []
        ).append(row)

    replacements: dict[int, DifferenceRow] = {}
    removed: set[int] = set()
    for candidates in grouped.values():
        parameter_missing = [
            row for row in candidates
            if row.difference_kind == "missing_key" and is_parameter_file(row.file_path)
        ]
        credentials_extra = [
            row for row in candidates
            if row.difference_kind == "extra_key" and is_credentials_file(row.file_path)
        ]
        credentials_missing = [
            row for row in candidates
            if row.difference_kind == "missing_key" and is_credentials_file(row.file_path)
        ]
        parameter_extra = [
            row for row in candidates
            if row.difference_kind == "extra_key" and is_parameter_file(row.file_path)
        ]
        pairs = (
            (parameter_missing, credentials_extra),
            (credentials_missing, parameter_extra),
        )
        for missing_rows, extra_rows in pairs:
            if len(missing_rows) != 1 or len(extra_rows) != 1:
                continue
            missing, extra = missing_rows[0], extra_rows[0]
            missing_index, extra_index = rows.index(missing), rows.index(extra)
            parameter_file = (
                missing.file_path
                if is_parameter_file(missing.file_path)
                else extra.file_path
            )
            credentials_file = (
                missing.file_path
                if is_credentials_file(missing.file_path)
                else extra.file_path
            )
            first_value = (
                missing.first_value
                if missing.difference_kind == "missing_key"
                else extra.first_value
            )
            second_value = (
                extra.second_value
                if extra.difference_kind == "extra_key"
                else missing.second_value
            )
            if first_value == second_value and type(first_value) is type(second_value):
                removed.update({missing_index, extra_index})
                continue
            replacements[missing_index] = DifferenceRow(
                missing.context,
                missing.namespace,
                missing.application,
                f"{parameter_file} -> {credentials_file}",
                missing.key_path,
                first_value,
                second_value,
                "type_mismatch" if type(first_value) is not type(second_value) else "value_mismatch",
                "mismatch",
            )
            removed.add(extra_index)

    return [
        replacements.get(index, row)
        for index, row in enumerate(rows)
        if index not in removed
    ]


def compare_files(
    first: ComparisonTarget,
    second: ComparisonTarget,
    pairs: tuple[tuple[str, str], ...],
    supported_parameters: dict[str, frozenset[str]] | None = None,
    target_postfixes: dict[str, str] | None = None,
    namespace_pairs: tuple[tuple[str, str], ...] | None = None,
) -> list[DifferenceRow]:
    supported_parameters = supported_parameters or {}
    target_postfixes = target_postfixes or {}
    namespace_pairs = namespace_pairs if namespace_pairs is not None else pairs
    first_files = index_files(first.root, ())
    second_files = index_files(second.root, pairs, namespace_pairs)
    rows: list[DifferenceRow] = []
    for identity in sorted(set(first_files) | set(second_files)):
        first_path, second_path = first_files.get(identity), second_files.get(identity)
        context, namespace, application, file_path = identity
        report_namespace = target_postfixes.get(namespace, namespace)
        if first_path is None or second_path is None:
            rows.append(
                DifferenceRow(
                    context, report_namespace, application, file_path, "",
                    load_yaml(first_path) if first_path else None,
                    load_yaml(second_path) if second_path else None,
                    "missing_file",
                    "mismatch",
                )
            )
            continue
        first_values = flatten_yaml(load_yaml(first_path))
        second_values = {
            normalize(key, pairs): value
            for key, value in flatten_yaml(load_yaml(second_path)).items()
        }
        for key in sorted(set(first_values) | set(second_values)):
            first_value, second_value = first_values.get(key), second_values.get(key)
            if first_value == second_value:
                continue
            if (
                is_ignored_value_key(key)
                and key in first_values
                and key in second_values
            ):
                continue
            if key not in first_values:
                kind = "extra_key"
            elif key not in second_values:
                kind = "missing_key"
            elif type(first_value) is not type(second_value):
                kind = "type_mismatch"
            else:
                kind = "value_mismatch"
            rank = rank_difference(
                context,
                application,
                file_path,
                key,
                first_value,
                second_value,
                pairs,
                supported_parameters,
            )
            rows.append(
                DifferenceRow(
                    context,
                    report_namespace,
                    application,
                    file_path,
                    key,
                    first_value,
                    second_value,
                    kind,
                    rank,
                )
            )
    return merge_relocated_values(rows)


def summarize_differences(
    differences: list[DifferenceRow],
) -> list[tuple[str, str, str, str, str, str, str, int, str]]:
    grouped: dict[tuple[str, str, str, str, str, str, str], list[str]] = {}
    for row in differences:
        identity = (*difference_group(row), row.rank)
        location = "/".join(
            value
            for value in (row.context, row.namespace, row.application, row.file_path)
            if value
        )
        grouped.setdefault(identity, []).append(location)
    return [
        (*identity, len(locations), "\n".join(sorted(locations)))
        for identity, locations in sorted(
            grouped.items(), key=lambda item: (item[0][2], item[0])
        )
    ]


def highlight_type_match(
    worksheet: Any, verdict: tuple[bool, bool] | None, first_column: int
) -> None:
    if verdict is None:
        return
    fill = PatternFill("solid", fgColor=TYPE_MATCH_COLOR)
    for offset, matches in enumerate(verdict):
        if matches:
            worksheet.cell(worksheet.max_row, first_column + offset).fill = fill


def saved_column_widths(path: Path) -> dict[str, dict[str, float]]:
    """Reuse reviewer-adjusted widths when replacing an existing report."""
    if not path.is_file():
        return {}
    try:
        workbook = load_workbook(path, read_only=False, data_only=False)
    except Exception:
        return {}
    try:
        return {
            worksheet.title: {
                letter: dimension.width
                for letter, dimension in worksheet.column_dimensions.items()
                if dimension.width is not None
            }
            for worksheet in workbook.worksheets
        }
    finally:
        workbook.close()


def style_worksheet(
    worksheet: Any, preserved_widths: dict[str, float] | None = None
) -> None:
    header_fill = PatternFill("solid", fgColor="1F4E78")
    for cell in worksheet[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")
    worksheet.freeze_panes = None
    worksheet.auto_filter.ref = worksheet.dimensions
    preserved_widths = preserved_widths or {}
    for column in worksheet.columns:
        letter = get_column_letter(column[0].column)
        width = preserved_widths.get(letter)
        if width is None:
            width = min(max(len(str(cell.value or "")) for cell in column) + 2, 80)
        worksheet.column_dimensions[letter].width = width
        for cell in column:
            cell.alignment = Alignment(vertical="top", wrap_text=False)


def sort_worksheet_by_key_path(worksheet: Any) -> None:
    """Record the workbook's default ascending sort for Key path sheets."""
    headers = {cell.value: cell.column for cell in worksheet[1]}
    key_path_column = headers.get("Key path")
    if key_path_column is None or worksheet.max_row < 2:
        return
    letter = get_column_letter(key_path_column)
    worksheet.auto_filter.add_sort_condition(
        f"{letter}2:{letter}{worksheet.max_row}", descending=False
    )


def write_report(
    output: Path,
    first: ComparisonTarget,
    second: ComparisonTarget,
    applications: list[ApplicationRow],
    differences: list[DifferenceRow],
    parameter_types: dict[str, dict[str, frozenset[str]]] | None = None,
    exclusions: list[Exclusion] | None = None,
) -> Path:
    parameter_types = parameter_types or {}
    exclusions = exclusions or []
    output.parent.mkdir(parents=True, exist_ok=True)
    previous_widths = saved_column_widths(output)
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Summary"
    summary.append(["Comparison", "Value"])
    summary.append(["First effective set", str(first.root)])
    summary.append(["First environment", first.env_id])
    summary.append(["Second effective set", str(second.root)])
    summary.append(["Second environment", second.env_id])
    summary.append(["Applications compared", sum(row.first_present and row.second_present for row in applications)])
    summary.append(["Applications missing", sum(row.first_present != row.second_present for row in applications)])
    summary.append(["env_specific differences", sum(row.rank == "env_specific" for row in differences)])
    summary.append(["not_needed differences", sum(row.rank == "not_needed" for row in differences)])
    summary.append(["excluded differences", sum(row.rank == "excluded" for row in differences)])
    summary.append(["mismatch differences", sum(row.rank == "mismatch" for row in differences)])

    inventory = workbook.create_sheet("Applications")
    inventory.append(["Context", "Namespace", "Application", "First present", "Second present", "Status"])
    for row in applications:
        inventory.append(
            [row.context, row.namespace, row.application, row.first_present, row.second_present,
             "present_in_both" if row.first_present and row.second_present else "missing"]
        )

    difference_summary = workbook.create_sheet("Parameter difference summary")
    difference_summary.append(
        [
            "Scope",
            "Namespace",
            "Key path",
            "First value",
            "Second value",
            "Difference kind",
            "Rank",
            "Reason",
            "Occurrences",
            "Affected locations",
        ]
    )
    summary_verdicts = summarize_type_verdicts(differences, parameter_types)
    for row in summarize_differences(differences):
        reason = exclusion_reason(exclusions, row[0], row[1], row[2])
        difference_summary.append((*row[:7], reason, *row[7:]))
        highlight_type_match(
            difference_summary, summary_verdicts.get(row[:7]), first_column=4
        )

    differences_sheet = workbook.create_sheet("Parameter differences")
    differences_sheet.append(
        [
            "Scope",
            "Context",
            "Namespace",
            "Application",
            "File",
            "Key path",
            "First value",
            "Second value",
            "Difference kind",
            "Rank",
        ]
    )
    for row in sorted(
        differences,
        key=lambda item: (
            item.key_path,
            item.context,
            item.namespace,
            item.application,
            item.file_path,
        ),
    ):
        differences_sheet.append(
            [
                scope_for_context(row.context),
                row.context,
                row.namespace,
                row.application,
                row.file_path,
                row.key_path,
                display_value(row.first_value),
                display_value(row.second_value),
                row.difference_kind,
                row.rank,
            ]
        )
        highlight_type_match(
            differences_sheet, type_verdict(row, parameter_types), first_column=7
        )

    for worksheet in workbook.worksheets:
        style_worksheet(worksheet, previous_widths.get(worksheet.title))
        sort_worksheet_by_key_path(worksheet)
    workbook.save(output)
    return output


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Compare two EnvGene effective sets and create an Excel difference report."
    )
    parser.add_argument("first_effective_set", type=effective_set_path)
    parser.add_argument("second_effective_set", type=effective_set_path)
    parser.add_argument("--first-env", required=True, help="First environment as cluster/environment.")
    parser.add_argument("--second-env", required=True, help="Second environment as cluster/environment.")
    parser.add_argument(
        "--catalog-dir",
        type=Path,
        default=DEFAULT_CATALOG_DIR,
        help="Helm parameter catalog directory (default: artifacts/helm-parameter-catalog).",
    )
    parser.add_argument("--output", type=Path, help="Output .xlsx path (default: tmp/effective-set-comparison.xlsx).")
    parser.add_argument(
        "--exclusions-file",
        type=Path,
        help="YAML file used to persist and apply reviewed comparison exclusions.",
    )
    parser.add_argument(
        "--deployment-postfix-mapping-file",
        type=Path,
        help="Optional YAML mapping old deployment postfixes to their new names.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        first = create_target(args.first_effective_set, args.first_env)
        second = create_target(args.second_effective_set, args.second_env)
        validate_targets(first, second)
        postfix_mapping_path = (
            args.deployment_postfix_mapping_file.expanduser().resolve()
            if args.deployment_postfix_mapping_file
            else None
        )
        deployment_postfixes = load_deployment_postfix_mapping(postfix_mapping_path)
        pairs = replacement_pairs(first, second, deployment_postfixes)
        namespace_pairs = namespace_replacement_pairs(
            first, second, deployment_postfixes
        )
        applications = compare_applications(
            first, second, pairs, deployment_postfixes, namespace_pairs
        )
        catalogs = load_catalogs(args.catalog_dir)
        differences = compare_files(
            first,
            second,
            pairs,
            catalogs.supported,
            deployment_postfixes,
            namespace_pairs,
        )
        output = (args.output or DEFAULT_OUTPUT_DIR / "effective-set-comparison.xlsx").expanduser().resolve()
        exclusions_path = args.exclusions_file.expanduser().resolve() if args.exclusions_file else None
        exclusions = load_exclusions(exclusions_path)
        if exclusions_path is not None:
            exclusions = merge_exclusions(exclusions, read_workbook_exclusions(output))
            write_exclusions(exclusions_path, exclusions)
        differences = apply_exclusions(differences, exclusions)
        write_report(output, first, second, applications, differences, catalogs.types, exclusions)
    except CompareError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(f"Report: {output}")
    print(f"Applications: {len(applications)}; differences: {len(differences)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
