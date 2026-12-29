"""PLACE-13: a deploy parameter stays where every reached application accepts it."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from ..connections import Connections
from ..diagnostics import skip_check
from ..helmcat.generate_helm_parameter_catalog import FAILED_APPLICATIONS
from ..effective import EnvEffective
from ..model import (
    Action,
    Category,
    EnvModel,
    Finding,
    IssueType,
    Location,
    RepoIndex,
    Scope,
    Severity,
)
from ..paramset_sources import source_files
from ..passport import TABLE
from ..solution_descriptor import SolutionDescriptorReadError, descriptor_paths, read_applications
from ..yaml_values import equal
from ..yamlio import YamlReadError, load

RULE = "PLACE-13"
_DOWNLOAD_MARKERS = (
    "Cannot download deployment artifacts",
    "No Helm charts downloaded",
)


@dataclass(frozen=True)
class AppCatalog:
    exact: frozenset[str]
    open_maps: frozenset[str]
    internal: frozenset[str]
    unresolved: tuple[str, ...]


@dataclass(frozen=True)
class DeployedApp:
    name: str
    version: str
    postfix: str | None
    source: Path


class _Catalogs:
    """Helm catalogs keyed by the application version deployed in an environment."""

    def __init__(self) -> None:
        self._by_version: dict[tuple[str, str], AppCatalog] = {}
        self._plain: dict[str, AppCatalog] = {}

    def add(self, name: str, version: str, catalog: AppCatalog) -> None:
        if version:
            self._by_version[(name, version)] = catalog
        else:
            self._plain[name] = catalog

    def matching(self, name: str, deployed: Sequence[DeployedApp]) -> list[AppCatalog | None]:
        versions = sorted({app.version for app in deployed if app.name == name and app.version})
        if versions:
            return [self._get(name, version) for version in versions]
        versioned = [catalog for (app_name, _), catalog in self._by_version.items() if app_name == name]
        if len(versioned) == 1:
            return versioned
        if versioned:
            return [None]
        return [self._plain.get(name)]

    def _get(self, name: str, version: str) -> AppCatalog | None:
        found = self._by_version.get((name, version))
        if found is not None:
            return found
        if any(key[0] == name for key in self._by_version):
            return None
        return self._plain.get(name)


@dataclass
class _SharedView:
    env_name: str
    scope: Scope
    leaf: object
    key: str
    level: str
    consumers: tuple[str, ...]
    affected: tuple[str, ...]
    deployed: tuple[DeployedApp, ...]


@dataclass(frozen=True)
class _GapApp:
    name: str
    version: str
    sources: tuple[Path, ...]
    services: tuple[str, ...]


@dataclass(frozen=True)
class _SchemaGap:
    env_name: str
    leaf: object
    apps: tuple[_GapApp, ...]


@dataclass(frozen=True)
class _ArtifactFailure:
    name: str
    version: str
    source: Path


@dataclass(frozen=True)
class _ChartFailure:
    name: str
    version: str
    source: Path
    reason: str


@dataclass(frozen=True)
class _Unaccepted:
    env: EnvModel
    leaf: object


@dataclass(frozen=True)
class _AbsentApp:
    env: EnvModel
    leaf: object
    names: tuple[str, ...]
    deployed: tuple[DeployedApp, ...]


def check(
    index: RepoIndex,
    full: dict[str, EnvEffective],
    connections: Connections,
    catalog_dir: Path | None,
) -> list[Finding]:
    if catalog_dir is None:
        return []
    catalogs = _load_catalogs(index, catalog_dir)
    failed, downloads, charts = _failed_applications(catalog_dir)
    failed_names = frozenset(name for name, _version in failed)
    download_keys = {(item.name, item.version) for item in downloads}
    chart_keys = {(item.name, item.version) for item in charts}
    sources: dict[tuple[str, str], list[Path]] = {}
    chart_sources: dict[tuple[str, str], list[Path]] = {}
    for item in downloads:
        _remember_source(sources, item.name, item.version, item.source)
    for item in charts:
        _remember_source(chart_sources, item.name, item.version, item.source)
    findings: list[Finding] = []
    shared: list[_SharedView] = []
    schema_gaps: list[_SchemaGap] = []
    unaccepted: list[_Unaccepted] = []
    absent: list[_AbsentApp] = []
    for env in index.environments:
        deployed_all = _deployed_apps(index, env)
        if deployed_all and (download_keys or chart_keys):
            for app in deployed_all:
                if (app.name, app.version) in download_keys:
                    _remember_source(sources, app.name, app.version, app.source)
                if (app.name, app.version) in chart_keys:
                    _remember_source(chart_sources, app.name, app.version, app.source)
        if env.full_name not in full:
            continue
        deployed = _without_failed(deployed_all, failed)
        local, views, gaps, rejected, missing = _environment_findings(
            index, env, full[env.full_name], connections, catalogs, deployed, deployed_all, failed_names
        )
        findings.extend(local)
        shared.extend(views)
        schema_gaps.extend(gaps)
        unaccepted.extend(rejected)
        absent.extend(missing)
    findings.extend(_combine_shared(shared, connections))
    grouped = _group_schema_gaps(schema_gaps)
    if grouped is not None:
        findings.append(grouped)
    download_card = _group_download_failures(downloads, sources)
    if download_card is not None:
        findings.append(download_card)
    chart_card = _group_chart_failures(charts, chart_sources)
    if chart_card is not None:
        findings.append(chart_card)
    findings.extend(_group_unaccepted(unaccepted))
    findings.extend(_group_absent(absent, catalogs))
    return sorted(findings, key=lambda item: (item.path.as_posix(), item.line, item.key, item.scope))


def _failed_applications(
    catalog_dir: Path,
) -> tuple[set[tuple[str, str]], tuple[_ArtifactFailure, ...], tuple[_ChartFailure, ...]]:
    path = catalog_dir / FAILED_APPLICATIONS
    if not path.is_file():
        return set(), (), ()
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return set(), (), ()
    failed: set[tuple[str, str]] = set()
    downloads: list[_ArtifactFailure] = []
    charts: list[_ChartFailure] = []
    for line in text.splitlines():
        name, version, source, reason = (line.split("\t", 3) + ["", "", "", ""])[:4]
        if not name or not version:
            continue
        failed.add((name, version))
        origin = Path(source) if source else path
        if _download_failure(reason):
            downloads.append(_ArtifactFailure(name, version, origin))
            continue
        charts.append(_ChartFailure(name, version, origin, _chart_reason(reason)))
    return failed, tuple(downloads), tuple(charts)


def _download_failure(reason: str) -> bool:
    return any(marker in reason for marker in _DOWNLOAD_MARKERS)


def _chart_reason(reason: str) -> str:
    text = " ".join(reason.split())
    return text or "the chart was not read"


_MULTIPLE_SCHEMA = re.compile(
    r"^(?P<kind>[A-Za-z_][\w]*): Multiple values\.schema\.json files found for dependency (?P<name>\S+)$"
)


def _approval(action: str) -> str:
    return (
        "User Approval Required\n"
        "\n"
        f"Proposed action: {action}\n"
        "\n"
        "Outcome: Awaiting approval. No file changed."
    )


def _record(action: str, outcome: str = "Recorded. No files changed.") -> str:
    return f"No Approval Required\n\nAction: {action}\n\nOutcome: {outcome}"


def _tick(value: str) -> str:
    if "`" in value:
        return value
    return f"`{value}`"


def _tick_join(values: Sequence[str]) -> str:
    return _join(_tick(value) for value in values)


def _plain_value(value: object) -> str | None:
    if isinstance(value, str) and len(value) <= 80 and "\n" not in value:
        return value
    if isinstance(value, (int, float, bool)) or value is None:
        return json.dumps(value)
    return None


def _versions_stay(paths: Sequence[Path]) -> str:
    if len(paths) == 1:
        return f"The version in the {paths[0].name} file stays unchanged."
    name = paths[0].name
    if all(path.name == name for path in paths):
        return f"The versions in the {len(paths)} {name} files stay unchanged."
    return f"The versions in the {len(paths)} files listed in this finding stay unchanged."


def _download_action(count: int, paths: Sequence[Path]) -> str:
    if count == 1:
        coordinates = "the artifact coordinate exactly as listed in this finding"
    else:
        coordinates = f"the {count} artifact coordinates exactly as listed in this finding"
    return (
        f"Report {coordinates} to the artifact repository owner as not downloadable. "
        f"{_versions_stay(paths)}"
    )


def _chart_detail(reason: str) -> str:
    match = _MULTIPLE_SCHEMA.match(reason)
    if match:
        return (
            f"`{match.group('kind')}`: multiple `values.schema.json` "
            f"in dependency `{match.group('name')}`"
        )
    if ": " in reason:
        kind, rest = reason.split(": ", 1)
        if kind.isidentifier():
            return f"`{kind}`: {rest}"
    return reason


def _chart_untouched(paths: Sequence[Path], plural: bool) -> str:
    if len(paths) == 1:
        descriptor = paths[0].name
    elif paths and all(path.name == paths[0].name for path in paths):
        descriptor = f"the {len(paths)} {paths[0].name} files"
    else:
        descriptor = "the solution descriptor files"
    chart = "The charts" if plural else "The chart"
    if descriptor.startswith("the "):
        return f"{chart}, {descriptor}, and the parameter files are not touched."
    return f"{chart}, {descriptor}, and parameter files are not touched."


def _chart_action(rows: Sequence[tuple[str, str, str]], paths: Sequence[Path]) -> str:
    if len(rows) == 1:
        name, version, reason = rows[0]
        return (
            f"Record `{name}:{version}` as not schema-validated ({_chart_detail(reason)}). "
            f"{_chart_untouched(paths, plural=False)}"
        )
    return (
        f"Record the {len(rows)} applications listed in this finding as not schema-validated. "
        f"{_chart_untouched(paths, plural=True)}"
    )


def _chart_outcome(count: int) -> str:
    subject = "this application" if count == 1 else "these applications"
    return (
        f"Recorded. Parameters for {subject} stay compared only through "
        "env-specific-param.yml, as stated in the finding."
    )


def _remember_source(sources: dict[tuple[str, str], list[Path]], name: str, version: str, path: Path) -> None:
    resolved = path.resolve()
    bucket = sources.setdefault((name, version), [])
    if any(item.resolve() == resolved for item in bucket):
        return
    bucket.append(path)


def _without_failed(
    deployed: list[DeployedApp] | None, failed: set[tuple[str, str]]
) -> list[DeployedApp] | None:
    if deployed is None or not failed:
        return deployed
    return [app for app in deployed if (app.name, app.version) not in failed]


def _with_loaded_chart(
    affected: list[str],
    deployed: list[DeployedApp],
    catalogs: _Catalogs,
    failed_names: frozenset[str],
) -> list[str]:
    deployed_names = {app.name for app in deployed}
    kept: list[str] = []
    for name in affected:
        version_still_deployed = name not in failed_names or name in deployed_names
        chart_loaded = any(item is not None for item in catalogs.matching(name, deployed))
        if version_still_deployed and chart_loaded:
            kept.append(name)
    return kept


def _env_specific_param_file(path: Path) -> bool:
    return path.name == "env-specific-param.yml"


def _group_download_failures(
    failures: tuple[_ArtifactFailure, ...], sources: dict[tuple[str, str], list[Path]]
) -> Finding | None:
    if not failures:
        return None
    apps = sorted({f"{item.name}:{item.version}" for item in failures})
    locations = _failure_locations(failures, sources)
    paths = [item.path for item in locations]
    envs = sorted({name for path in paths if (name := _env_from_path(path))})
    noun = "application" if len(apps) == 1 else "applications"
    hint = _approval(_download_action(len(apps), paths))
    bullets = "\n".join(f"- {app}" for app in apps)
    message = (
        f"Could not download deployment artifacts for the following {noun}:\n"
        "\n"
        f"{bullets}\n"
        "\n"
        f"{_uncompared_sentence(len(apps))}"
    )
    return Finding(
        rule=RULE,
        severity=Severity.WARNING,
        issue_type=IssueType.WARNING,
        action=Action.REVIEW,
        path=locations[0].path,
        line=locations[0].line,
        column=locations[0].column,
        key="artifact-download",
        scope=", ".join(envs),
        message=message,
        hint=hint,
        locations=locations,
    )


def _group_chart_failures(
    failures: tuple[_ChartFailure, ...], sources: dict[tuple[str, str], list[Path]]
) -> Finding | None:
    if not failures:
        return None
    rows = sorted({(item.name, item.version, item.reason) for item in failures})
    locations = _failure_locations(failures, sources)
    paths = [item.path for item in locations]
    envs = sorted({name for path in paths if (name := _env_from_path(path))})
    noun = "application" if len(rows) == 1 else "applications"
    chart = "chart" if len(rows) == 1 else "charts"
    bullets = "\n".join(f"- {name}:{version}: {reason}" for name, version, reason in rows)
    message = (
        f"Could not read the Helm {chart} for the following {noun}:\n"
        "\n"
        f"{bullets}\n"
        "\n"
        f"{_uncompared_sentence(len(rows))}"
    )
    hint = _record(_chart_action(rows, paths), _chart_outcome(len(rows)))
    return Finding(
        rule=RULE,
        severity=Severity.WARNING,
        issue_type=IssueType.WARNING,
        action=Action.REVIEW,
        path=locations[0].path,
        line=locations[0].line,
        column=locations[0].column,
        key="helm-chart",
        scope=", ".join(envs),
        message=message,
        hint=hint,
        locations=locations,
    )


def _uncompared_sentence(count: int) -> str:
    subject = "this application" if count == 1 else "these applications"
    return (
        f"Parameters of {subject} were not compared with a Helm schema, "
        "except in env-specific-param.yml."
    )


def _failure_locations(
    failures: tuple[_ArtifactFailure, ...] | tuple[_ChartFailure, ...],
    sources: dict[tuple[str, str], list[Path]],
) -> tuple[Location, ...]:
    keys = {(item.name, item.version) for item in failures}
    paths: list[Path] = []
    seen: set[Path] = set()
    for key in sorted(keys):
        for path in sources.get(key, ()):
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            paths.append(path)
    paths.sort(key=lambda item: item.as_posix())
    if not paths:
        paths = [failures[0].source]
    return tuple(Location(path, 1, 1) for path in paths)


def _env_from_path(path: Path) -> str | None:
    parts = path.parts
    if "environments" not in parts:
        return None
    index = parts.index("environments")
    if index + 2 >= len(parts):
        return None
    return f"{parts[index + 1]}/{parts[index + 2]}"


def _group_unaccepted(items: list[_Unaccepted]) -> list[Finding]:
    return _group_file_items(
        items,
        lambda item: item.leaf.provenance.file.path.resolve(),
        lambda item, unique: _delete_finding(item.env, item.leaf),
        _unaccepted_card,
    )


def _group_absent(items: list[_AbsentApp], catalogs: _Catalogs) -> list[Finding]:
    def alone(item: _AbsentApp, _unique: list[_AbsentApp]) -> Finding:
        return _unresolved_finding(item.env, item.leaf, list(item.names), catalogs, list(item.deployed))

    return _group_file_items(
        items,
        lambda item: (item.leaf.provenance.file.path.resolve(), item.names),
        alone,
        _absent_card,
    )


def _group_file_items(items, identity, alone, grouped) -> list[Finding]:
    groups: dict = {}
    for item in items:
        groups.setdefault(identity(item), []).append(item)
    findings = []
    for grouped_items in groups.values():
        unique = _unique_parameter_items(grouped_items)
        if len(unique) == 1:
            findings.append(alone(unique[0], unique))
            continue
        findings.append(grouped(unique))
    return findings


def _unique_parameter_items(items):
    seen: set[str] = set()
    unique = []
    ordered = sorted(items, key=lambda item: (*item.leaf.provenance.position, item.leaf.key, item.env.full_name))
    for item in ordered:
        if item.leaf.key in seen:
            continue
        seen.add(item.leaf.key)
        unique.append(item)
    return unique


def _unaccepted_card(items: list[_Unaccepted]) -> Finding:
    keys, locations, anchor = _parameter_card_parts(items)
    bullets = "\n".join(f"- {key}" for key in keys)
    return _file_card(
        items,
        anchor,
        locations,
        "unaccepted",
        f"No application accepts these {len(keys)} parameters:\n\n{bullets}",
        _approval(f"Remove the {len(keys)} keys listed in this finding from {anchor.path.name}."),
    )


def _absent_card(items: list[_AbsentApp]) -> Finding:
    keys, locations, anchor = _parameter_card_parts(items)
    names = items[0].names
    if len(names) == 1:
        target = f"{names[0]}, which is not in the Helm parameter catalog"
    else:
        target = f"{_join(names)}, which are not in the Helm parameter catalog"
    hint = _record(_absent_group_action(names, len(keys), anchor.path.name))
    bullets = "\n".join(f"- {key}" for key in keys)
    return _file_card(
        items,
        anchor,
        locations,
        "absent-catalog",
        f"These {len(keys)} parameters reach {target}:\n\n{bullets}",
        hint,
    )


def _parameter_card_parts(items) -> tuple[list[str], tuple[Location, ...], Location]:
    by_key = {}
    for item in items:
        by_key.setdefault(item.leaf.key, item)
    keys = sorted(by_key)
    locations = tuple(_location(by_key[key].leaf) for key in keys)
    anchor = min(locations, key=lambda loc: (loc.path.as_posix(), loc.line, loc.column))
    return keys, locations, anchor


def _file_card(items, anchor: Location, locations: tuple[Location, ...], key: str, message: str, hint: str) -> Finding:
    return Finding(
        rule=RULE,
        severity=Severity.WARNING,
        issue_type=IssueType.WARNING,
        action=Action.REVIEW,
        path=anchor.path,
        line=anchor.line,
        column=anchor.column,
        key=key,
        scope=", ".join(sorted({item.env.full_name for item in items})),
        message=message,
        hint=hint,
        locations=locations,
    )


def _load_catalogs(index: RepoIndex, catalog_dir: Path) -> _Catalogs:
    catalogs = _Catalogs()
    if not catalog_dir.is_dir():
        skip_check(index, RULE, catalog_dir, "Helm parameter catalog directory is missing")
        return catalogs
    for path in sorted(catalog_dir.glob("*.yaml")) + sorted(catalog_dir.glob("*.yml")):
        try:
            loaded = load(path)
        except (OSError, YamlReadError) as exc:
            skip_check(index, RULE, path, f"cannot read Helm parameter catalog: {exc}")
            continue
        document = loaded.doc
        if not isinstance(document, dict):
            continue
        application = document.get("application")
        if not isinstance(application, dict) or not application.get("name"):
            continue
        version = application.get("version")
        version_text = str(version).strip() if version is not None else ""
        catalogs.add(str(application["name"]), version_text, _app_catalog(document))
    return catalogs


def _app_catalog(document: dict) -> AppCatalog:
    exact: set[str] = set()
    open_maps: set[str] = set()
    internal: set[str] = set()
    services = document.get("services")
    if isinstance(services, list):
        for service in services:
            if not isinstance(service, dict):
                continue
            parameters = service.get("parameters")
            if not isinstance(parameters, list):
                continue
            for item in parameters:
                if not isinstance(item, dict) or not item.get("key"):
                    continue
                key = str(item["key"])
                if item.get("internal") is True or item.get("envSpecific") is True:
                    internal.add(key)
                    continue
                exact.add(key)
                opened = item.get("additionalProperties")
                if opened is True or isinstance(opened, dict):
                    open_maps.add(key)
    supported = document.get("supportedParameters")
    if isinstance(supported, list):
        exact.update(str(key) for key in supported if str(key) not in internal)
    return AppCatalog(
        exact=frozenset(exact),
        open_maps=frozenset(open_maps),
        internal=frozenset(internal),
        unresolved=_unresolved_services(document.get("unresolvedServices")),
    )


def _deployed_apps(index: RepoIndex, env: EnvModel) -> list[DeployedApp] | None:
    paths = descriptor_paths(env.path)
    if not paths:
        return None
    deployed: list[DeployedApp] = []
    for path in paths:
        try:
            loaded = load(path)
            applications = read_applications(loaded.doc, path)
        except (OSError, YamlReadError) as exc:
            skip_check(index, RULE, path, f"cannot read solution descriptor: {exc}")
            return None
        except SolutionDescriptorReadError as exc:
            skip_check(index, RULE, path, exc.reason)
            return None
        deployed.extend(
            DeployedApp(item.name, item.version, item.deploy_postfix, item.source) for item in applications
        )
    return deployed


def _environment_findings(
    index: RepoIndex,
    env: EnvModel,
    effective: EnvEffective,
    connections: Connections,
    catalogs: _Catalogs,
    deployed: list[DeployedApp] | None,
    deployed_all: list[DeployedApp] | None,
    failed_names: frozenset[str] = frozenset(),
) -> tuple[list[Finding], list[_SharedView], list[_SchemaGap], list[_Unaccepted], list[_AbsentApp]]:
    findings: list[Finding] = []
    shared: list[_SharedView] = []
    schema_gaps: list[_SchemaGap] = []
    unaccepted: list[_Unaccepted] = []
    absent: list[_AbsentApp] = []
    for scope, leaves in effective.scopes.items():
        if scope.category is not Category.DEPLOY:
            continue
        level = _level(scope)
        if level is None:
            continue
        for leaf in leaves.values():
            if not leaf.path or str(leaf.path[0]) in TABLE:
                continue
            affected = _affected(scope, deployed)
            if affected is None:
                continue
            result = _judge(
                index, env, effective, scope, level, leaf, affected, deployed or [], deployed_all,
                catalogs, connections, failed_names,
            )
            if isinstance(result, _SharedView):
                shared.append(result)
            elif isinstance(result, _SchemaGap):
                schema_gaps.append(result)
            elif isinstance(result, _Unaccepted):
                unaccepted.append(result)
            elif isinstance(result, _AbsentApp):
                absent.append(result)
            elif result is not None:
                findings.append(result)
    return findings, shared, schema_gaps, unaccepted, absent


def _level(scope: Scope) -> str | None:
    if scope.target == "cloud" and scope.application is None:
        return "cloud"
    if scope.target == "cloud":
        return "app@cloud"
    if scope.application is None:
        return "ns"
    return "app@ns"


def _rank(scope: Scope) -> int | None:
    level = _level(scope)
    return {"cloud": 0, "app@cloud": 1, "ns": 2, "app@ns": 3}.get(level or "")


def _affected(scope: Scope, deployed: list[DeployedApp] | None) -> list[str] | None:
    if scope.application:
        return [scope.application]
    if deployed is None:
        return None
    if scope.target == "cloud":
        return sorted({app.name for app in deployed})
    return sorted({app.name for app in deployed if app.postfix == scope.target})


def _judge(
    index: RepoIndex,
    env: EnvModel,
    effective: EnvEffective,
    scope: Scope,
    level: str,
    leaf,
    affected: list[str],
    deployed: list[DeployedApp],
    deployed_all: list[DeployedApp] | None,
    catalogs: _Catalogs,
    connections: Connections,
    failed_names: frozenset[str] = frozenset(),
) -> Finding | _SharedView | _SchemaGap | _Unaccepted | _AbsentApp | None:
    if _env_specific_param_file(leaf.provenance.file.path):
        restored = _affected(scope, deployed_all)
        if restored:
            affected = restored
    else:
        affected = _with_loaded_chart(affected, deployed, catalogs, failed_names)
    if not affected:
        return None
    key = leaf.key
    verdicts = [_name_verdict(catalogs, name, deployed, key) for name in affected]
    if any(item == "unresolved" for item in verdicts):
        names = [name for name, item in zip(affected, verdicts) if item == "unresolved"]
        gap = _schema_gap(env, leaf, names, catalogs, deployed or [])
        if gap is not None:
            return gap
        return _AbsentApp(env, leaf, tuple(sorted(names)), tuple(deployed or []))
    if any(item == "skip" for item in verdicts):
        return None
    consumers = [name for name, item in zip(affected, verdicts) if item == "yes"]
    if len(consumers) == len(affected):
        return None
    shared = _shared(connections, leaf.provenance.file.path)
    if not consumers:
        if shared:
            return _shared_view(env, scope, leaf, key, level, consumers, affected, deployed)
        return _Unaccepted(env, leaf)
    if shared:
        return _shared_view(env, scope, leaf, key, level, consumers, affected, deployed)
    conflicts = _priority_conflicts(effective, scope, leaf)
    if conflicts:
        return _priority_finding(env, scope, leaf, consumers, deployed, conflicts)
    copies = _partial_copies(effective, scope, leaf, deployed, catalogs, consumers)
    if any((_rank(other) or 0) < (_rank(scope) or 0) for other, _ in copies):
        return None
    if copies:
        return _repeat_finding(index, env, scope, leaf, consumers, deployed, copies)
    return _move_finding(index, env, leaf, consumers, deployed)


def _name_verdict(catalogs: _Catalogs, name: str, deployed: list[DeployedApp], key: str) -> str:
    verdicts = [_verdict(catalog, key) for catalog in catalogs.matching(name, deployed)]
    if any(item == "unresolved" for item in verdicts):
        return "unresolved"
    if any(item == "skip" for item in verdicts):
        return "skip"
    if verdicts and all(item == "yes" for item in verdicts):
        return "yes"
    return "no"


def _verdict(catalog: AppCatalog | None, key: str) -> str:
    if catalog is None or catalog.unresolved:
        return "unresolved"
    if key in catalog.internal or any(key == prefix or key.startswith(prefix + ".") for prefix in catalog.internal):
        return "skip"
    if key in catalog.exact:
        return "yes"
    if any(key == prefix or key.startswith(prefix + ".") for prefix in catalog.open_maps):
        return "yes"
    return "no"


def _sharing_environments(connections: Connections, path: Path) -> list[str]:
    uses = connections.parameter_uses.get(path.resolve(), ())
    return sorted({use.environment for use in uses if use.category is Category.DEPLOY})


def _shared(connections: Connections, path: Path) -> bool:
    return len(_sharing_environments(connections, path)) > 1


def _em(value: str) -> str:
    return f"**{value}**"


def _priority_conflicts(effective: EnvEffective, scope: Scope, leaf) -> list[tuple[Scope, object]]:
    current = _rank(scope)
    if current is None:
        return []
    found: list[tuple[Scope, object]] = []
    for other_scope, leaves in effective.scopes.items():
        other = _rank(other_scope)
        if other is None or not current < other < 3:
            continue
        nearer = leaves.get(leaf.path)
        if nearer is not None and equal(nearer.value, leaf.value) is not True:
            found.append((other_scope, nearer))
    return sorted(found, key=lambda item: (_rank(item[0]) or 0, item[0].target, item[0].application or ""))


def _partial_copies(effective: EnvEffective, scope: Scope, leaf, deployed, catalogs, consumers: list[str]):
    found = []
    accepted = set(consumers)
    for other_scope, leaves in effective.scopes.items():
        if other_scope == scope or other_scope.application in accepted:
            continue
        other = leaves.get(leaf.path)
        if other is None or equal(other.value, leaf.value) is not True:
            continue
        if _move_consumers(other_scope, deployed, catalogs, leaf.key) is None:
            continue
        found.append((other_scope, other))
    return found


def _move_consumers(scope: Scope, deployed, catalogs, key: str) -> list[str] | None:
    affected = _affected(scope, deployed)
    if not affected:
        return None
    verdicts = [_name_verdict(catalogs, name, deployed, key) for name in affected]
    if any(item in {"unresolved", "skip"} for item in verdicts):
        return None
    consumers = [name for name, item in zip(affected, verdicts) if item == "yes"]
    if not consumers or len(consumers) == len(affected):
        return None
    return consumers


def _place(scope: Scope) -> str:
    level = _level(scope)
    if level == "cloud":
        return "the whole cloud"
    if level == "ns":
        return f"the namespace {_em(scope.target)}"
    if level == "app@cloud":
        return f"the application {scope.application} at cloud level"
    return f"the application {scope.application} in the namespace {_em(scope.target)}"


def _shown(value: object) -> str:
    if isinstance(value, str) and len(value) <= 80 and "\n" not in value:
        return _em(value)
    if isinstance(value, (int, float, bool)) or value is None:
        return _em(json.dumps(value))
    return "a value too large to quote here"


def _unresolved_services(raw: object) -> tuple[str, ...]:
    if not isinstance(raw, list) or not raw:
        return ()
    names: list[str] = []
    for item in raw:
        if isinstance(item, dict) and item.get("serviceName"):
            names.append(str(item["serviceName"]))
        elif isinstance(item, str) and item:
            names.append(item)
    return tuple(names) or ("a service",)


def _unresolved_catalog(matches: list[AppCatalog | None]) -> AppCatalog | None:
    if any(item is None for item in matches):
        return None
    present = [item for item in matches if item is not None and item.unresolved]
    if len(present) == 1:
        return present[0]
    if len(present) > 1:
        services = tuple(dict.fromkeys(service for item in present for service in item.unresolved))
        return AppCatalog(frozenset(), frozenset(), frozenset(), services)
    return matches[0] if matches else None


def _schema_gap(env: EnvModel, leaf, names: list[str], catalogs: _Catalogs, deployed) -> _SchemaGap | None:
    apps: list[_GapApp] = []
    saw_schema = False
    for name in names:
        for app in _gap_apps(name, catalogs, deployed):
            if app.services:
                saw_schema = True
            apps.append(app)
    if not saw_schema:
        return None
    return _SchemaGap(env.full_name, leaf, tuple(apps))


def _gap_apps(name: str, catalogs: _Catalogs, deployed: Sequence[DeployedApp]) -> list[_GapApp]:
    versions = sorted({app.version for app in deployed if app.name == name and app.version})
    if not versions:
        versions = _fallback_versions(name, catalogs)
    if not versions:
        return [_GapApp(name, "", (), ())]
    found: list[_GapApp] = []
    for version in versions:
        catalog = catalogs._get(name, version) if version else catalogs._plain.get(name)
        if catalog is not None and not catalog.unresolved:
            continue
        services = tuple(catalog.unresolved) if catalog is not None else ()
        found.append(_GapApp(name, version, _sources_for(name, version, deployed), services))
    return found


def _fallback_versions(name: str, catalogs: _Catalogs) -> list[str]:
    versions = sorted(version for app_name, version in catalogs._by_version if app_name == name)
    if len(versions) == 1:
        return versions
    if versions:
        return []
    if name in catalogs._plain:
        return [""]
    return []


def _sources_for(name: str, version: str, deployed: Sequence[DeployedApp]) -> tuple[Path, ...]:
    found: list[Path] = []
    seen: set[Path] = set()
    for app in deployed:
        if app.name != name or (version and app.version != version) or app.source in seen:
            continue
        seen.add(app.source)
        found.append(app.source)
    return tuple(found)


def _group_schema_gaps(gaps: list[_SchemaGap]) -> Finding | None:
    if not gaps:
        return None
    merged: dict[tuple[str, str], tuple[list[Path], list[str]]] = {}
    for gap in gaps:
        for app in gap.apps:
            paths, services = merged.setdefault((app.name, app.version), ([], []))
            for source in app.sources:
                if source not in paths:
                    paths.append(source)
            for service in app.services:
                if service not in services:
                    services.append(service)
    rows = [
        (
            name,
            version,
            tuple(sorted(services)),
            tuple(sorted(paths, key=lambda item: item.as_posix())),
        )
        for (name, version), (paths, services) in sorted(merged.items())
    ]
    locations = _schema_gap_locations(gaps, rows)
    envs = sorted({gap.env_name for gap in gaps})
    return Finding(
        rule=RULE,
        severity=Severity.WARNING,
        issue_type=IssueType.WARNING,
        action=Action.REVIEW,
        path=locations[0].path,
        line=locations[0].line,
        column=locations[0].column,
        key="missing-schema",
        scope=", ".join(envs),
        message="\n".join(_schema_gap_sentence(name, version, services) for name, version, services, _paths in rows),
        hint=_schema_gap_hint(gaps, rows),
        locations=locations,
    )


def _schema_gap_locations(
    gaps: list[_SchemaGap],
    rows: list[tuple[str, str, tuple[str, ...], tuple[Path, ...]]],
) -> tuple[Location, ...]:
    sources: list[Path] = []
    seen: set[Path] = set()
    for _name, _version, _services, paths in rows:
        for path in paths:
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            sources.append(path)
    if sources:
        sources.sort(key=lambda item: item.as_posix())
        return tuple(Location(path, 1, 1) for path in sources)
    ordered = sorted(
        gaps,
        key=lambda gap: (
            gap.leaf.provenance.file.path.as_posix(),
            gap.leaf.provenance.position,
            gap.leaf.key,
        ),
    )
    locations: list[Location] = []
    seen_paths: set[Path] = set()
    for gap in ordered:
        loc = _location(gap.leaf)
        resolved = loc.path.resolve()
        if resolved in seen_paths:
            continue
        seen_paths.add(resolved)
        locations.append(loc)
    return tuple(locations)


def _app_label(name: str, version: str) -> str:
    return _em(f"{name}:{version}" if version else name)


def _schema_gap_sentence(name: str, version: str, services: tuple[str, ...]) -> str:
    label = _app_label(name, version)
    if not services:
        return (
            f"{label} is not in the Helm parameter catalog. "
            "The check will not produce results for this application."
        )
    listed = _join(_em(service) for service in services)
    verb = "has" if len(services) == 1 else "have"
    return (
        f"{label} was downloaded, but {listed} {verb} no values.schema.json. "
        "The check will not produce results for this application."
    )


def _schema_gap_hint(
    gaps: list[_SchemaGap],
    rows: list[tuple[str, str, tuple[str, ...], tuple[Path, ...]]],
) -> str:
    service_rows = [row for row in rows if row[2]]
    absent_rows = [row for row in rows if not row[2]]
    sentences: list[str] = []
    if service_rows:
        sentences.append(_schema_record_sentence(gaps, service_rows))
    if absent_rows:
        labels = [f"{name}:{version}" if version else name for name, version, _services, _paths in absent_rows]
        sentences.append(
            f"Record {_tick_join(labels)} as absent from the Helm parameter catalog. "
            "No catalog entry is created."
        )
    return _record(" ".join(sentences))


def _schema_record_sentence(
    gaps: list[_SchemaGap],
    rows: list[tuple[str, str, tuple[str, ...], tuple[Path, ...]]],
) -> str:
    keys = {(name, version) for name, version, services, _paths in rows if services}
    seen: set[tuple[Path, str]] = set()
    for gap in gaps:
        if not any((app.name, app.version) in keys and app.services for app in gap.apps):
            continue
        seen.add((gap.leaf.provenance.file.path.resolve(), gap.leaf.key))
    services = sorted({service for _name, _version, listed, _paths in rows for service in listed})
    apps = list(dict.fromkeys(name for name, _version, listed, _paths in rows if listed))
    target = "it" if len(services) == 1 else "them"
    marked = f"the parameter reaching {target}" if len(seen) == 1 else f"the {len(seen)} parameters reaching {target}"
    if len(apps) == 1:
        who = f"application {_em(apps[0])}"
    else:
        who = f"applications {_join(_em(name) for name in apps)}"
    return (
        f"Record {_tick_join(services)} as having no `values.schema.json`, and mark {marked} "
        f"({who}) as not assessable. No schema is created or inferred."
    )


def _absent_group_action(names: Sequence[str], count: int, filename: str) -> str:
    whose = "its" if len(names) == 1 else "their"
    noun = "parameter" if count == 1 else "parameters"
    return (
        f"Record {_tick_join(names)} as absent from the Helm parameter catalog "
        f"and mark {whose} {count} {noun} in {filename} as not schema-assessed. "
        "No catalog entry is created."
    )


def _absent_one_action(leaf, names: Sequence[str]) -> str:
    line, _column = leaf.provenance.position
    shown = _plain_value(leaf.value)
    key = _tick(leaf.key)
    if shown is None:
        target = f"{key} at line {line} of {leaf.provenance.file.path.name}"
    else:
        target = f"{key} (value {_tick(shown)}) at line {line} of {leaf.provenance.file.path.name}"
    return (
        f"Record {_tick_join(names)} as absent from the Helm parameter catalog "
        f"and mark {target} as not schema-assessed. No catalog entry is created."
    )


def _remove_one(leaf) -> str:
    line, _column = leaf.provenance.position
    shown = _plain_value(leaf.value)
    key = _tick(leaf.key)
    filename = leaf.provenance.file.path.name
    if shown is None:
        return f"Remove {key} at line {line} of {filename}."
    return f"Remove {key} (value {_tick(shown)}) at line {line} of {filename}."


def _unresolved_finding(env: EnvModel, leaf, names: list[str], catalogs: _Catalogs, deployed) -> Finding:
    marked = _em(leaf.key)
    facts = " ".join(
        _unresolved_sentence(name, _unresolved_catalog(catalogs.matching(name, deployed)), deployed)
        for name in names
    )
    issue = f"{marked} is set here. {facts}\n\nValue: {_shown(leaf.value)}"
    services = [
        service
        for name in names
        for catalog in catalogs.matching(name, deployed)
        if catalog is not None
        for service in catalog.unresolved
    ]
    if services:
        hint = _record(
            f"Record {_tick_join(sorted(set(services)))} as having no `values.schema.json`, "
            f"and mark {_tick(leaf.key)} as not assessable. No schema is created or inferred."
        )
    else:
        hint = _record(_absent_one_action(leaf, names))
    return _finding(env, leaf, Action.REVIEW, issue, hint)


def _unresolved_sentence(name: str, catalog: AppCatalog | None, deployed) -> str:
    app = _described_apps([name], [deployed])
    if catalog is None:
        return f"{app} is not in the Helm parameter catalog."
    services = catalog.unresolved or ("a service",)
    listed = _join(_em(service) for service in services)
    if len(services) == 1:
        return (
            f"The Helm chart for {app} includes {listed}, "
            "and that service has no values.schema.json."
        )
    return (
        f"The Helm chart for {app} includes {listed}, "
        "and those services have no values.schema.json."
    )


def _described_apps(names: Sequence[str], deployed_lists: Sequence[Sequence[DeployedApp]]) -> str:
    groups: dict[tuple[str, ...], list[str]] = {}
    order: list[tuple[str, ...]] = []
    for name in names:
        paths = tuple(_report_path(path) for path in _sd_paths(name, deployed_lists))
        if paths not in groups:
            groups[paths] = []
            order.append(paths)
        groups[paths].append(name)
    parts = []
    for paths in order:
        apps = _join(_em(name) for name in groups[paths])
        if not paths:
            parts.append(apps)
            continue
        noun = "the solution descriptor" if len(paths) == 1 else "the solution descriptors"
        parts.append(f"{apps}, described in {noun} {_join(_em(path) for path in paths)}")
    return _join(parts)


def _sd_paths(name: str, deployed_lists: Sequence[Sequence[DeployedApp]]) -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()
    for deployed in deployed_lists:
        for app in deployed:
            if app.name == name and app.source not in seen:
                seen.add(app.source)
                found.append(app.source)
    return found


def _report_path(path: Path) -> str:
    parts = path.parts
    if "environments" in parts:
        return "/".join(parts[parts.index("environments"):])
    return path.name


def _schema_sentence(marked: str, names: Sequence[str], deployed_lists: Sequence[Sequence[DeployedApp]]) -> str:
    return f"{marked} is in the schema of {_described_apps(names, deployed_lists)}."


def _delete_finding(env: EnvModel, leaf) -> Finding:
    marked = _em(leaf.key)
    issue = f"No application accepts {marked}.\n\nValue: {_shown(leaf.value)}"
    return _finding(env, leaf, Action.REVIEW, issue, _approval(_remove_one(leaf)))


def _move_finding(index, env, leaf, consumers: list[str], deployed) -> Finding:
    marked = _em(leaf.key)
    issue = (
        f"{_schema_sentence(marked, consumers, [deployed])}\n"
        "\n"
        f"Value: {_shown(leaf.value)}"
    )
    sources = {leaf.provenance.file.path.resolve()}
    return _finding(env, leaf, Action.FIX, issue, _move_hint(index, env, marked, consumers, deployed, sources))


def _move_hint(index, env, marked, consumers, deployed, sources) -> str:
    names = []
    for app in consumers:
        name = _destination_name(index, env, _namespace(deployed, app), app, sources)
        if name is None:
            target = _join(f"{_em(item)} in namespace {_em(_namespace(deployed, item))}" for item in consumers)
            return f"Add {marked} to a ParameterSet for {target}, and remove it from this file."
        names.append(name)
    return f"Add {marked} to {_join(_em(name) for name in names)}, and remove it from this file."


def _repeat_finding(index, env, scope, leaf, consumers, deployed, copies) -> Finding:
    marked = _em(leaf.key)
    places = sorted(
        [(scope, leaf), *copies],
        key=lambda item: (_rank(item[0]) or 0, item[1].provenance.file.path.as_posix()),
    )
    where = "both files" if len(places) == 2 else "these files"
    shown = _shown(leaf.value)
    value = f"The same value {shown} is set in {where}." if shown.startswith("**") else f"The same value is set in {where}."
    issue = f"{_schema_sentence(marked, consumers, [deployed])}\n\n{value}"
    sources = {item.provenance.file.path.resolve() for _, item in places}
    hint = _repeat_hint(index, env, marked, consumers, deployed, sources, where)
    return _finding(
        env,
        places[0][1],
        Action.FIX,
        issue,
        hint,
        locations=tuple(_location(item) for _, item in places),
    )


def _repeat_hint(index, env, marked, consumers, deployed, sources, where) -> str:
    destinations = []
    for app in consumers:
        namespace = _namespace(deployed, app)
        name = _destination_name(index, env, namespace, app, sources)
        if name is None:
            target = _join(f"{_em(app)} in namespace {_em(_namespace(deployed, item))}" for item in consumers)
            return f"Move {marked} onto a ParameterSet for {target}, and remove it from {where}."
        destinations.append(f"{_em(name)} for {_em(app)} in namespace {_em(namespace)}")
    return f"Add {marked} to {_join(destinations)}, and remove it from {where}."


def _destination_name(index, env, namespace: str, app: str, sources: set[Path]) -> str | None:
    if "," in namespace or namespace == "where that application is deployed":
        return None
    stems = env.bindings.get(Category.DEPLOY, {}).get(namespace, [])
    by_stem: dict[str, object] = {}
    for file in source_files(index, env):
        if file.stem in stems and file.loaded is not None:
            by_stem[file.stem] = file
    found = [
        by_stem[stem]
        for stem in stems
        if stem in by_stem
        and by_stem[stem].path.resolve() not in sources
        and any(name == app for _, name, _ in by_stem[stem].applications)
    ]
    if len(found) == 1:
        return found[0].path.name
    return None


def _priority_finding(env: EnvModel, scope: Scope, leaf, consumers: list[str], deployed, conflicts) -> Finding:
    marked = _em(leaf.key)
    places = [(scope, leaf), *conflicts]
    issue = (
        f"{_schema_sentence(marked, consumers, [deployed])}\n"
        "\n"
        f"It is also set in {_count_word(len(places))} places, with different values:\n"
        "\n"
        + "\n".join(_conflict_line(place, item) for place, item in places)
    )
    return _finding(
        env,
        leaf,
        Action.REVIEW,
        issue,
        _priority_hint(marked, consumers, deployed),
        locations=tuple(_location(item) for _, item in places),
    )


def _join(parts) -> str:
    items = list(parts)
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + ", and " + items[-1]


def _count_word(count: int) -> str:
    words = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}
    return words.get(count, str(count))


def _short_place(scope: Scope) -> str:
    level = _level(scope)
    if level == "cloud":
        return "Cloud"
    if level == "ns":
        return f"Namespace {_em(scope.target)}"
    if level == "app@cloud":
        return f"{_em(scope.application)} at cloud level"
    return f"{_em(scope.application)} in namespace {_em(scope.target)}"


def _conflict_line(scope: Scope, leaf) -> str:
    return f"- {_short_place(scope)}: {_em(leaf.provenance.file.path.name)} = {_shown(leaf.value)}"


def _location(leaf) -> Location:
    line, column = leaf.provenance.position
    return Location(leaf.provenance.file.path, line, column)


def _priority_hint(marked: str, consumers: list[str], deployed) -> str:
    target = _join(f"{_em(app)} in namespace {_em(_namespace(deployed, app))}" for app in consumers)
    return f"Move {marked} onto a ParameterSet for {target}, and choose which value to keep."


def _postfixes(deployed: Sequence[DeployedApp], app: str) -> list[str]:
    return sorted({item.postfix for item in deployed if item.name == app and item.postfix})


def _shared_view(
    env: EnvModel,
    scope: Scope,
    leaf,
    key: str,
    level: str,
    consumers: list[str],
    affected: list[str],
    deployed: list[DeployedApp],
) -> _SharedView:
    return _SharedView(
        env.full_name, scope, leaf, key, level, tuple(consumers), tuple(affected), tuple(deployed)
    )


def _combine_shared(views: list[_SharedView], connections: Connections) -> list[Finding]:
    groups: dict[tuple, list[_SharedView]] = {}
    for view in views:
        line, column = view.leaf.provenance.position
        group_key = (view.leaf.provenance.file.path.resolve(), line, column, view.key, view.level)
        groups.setdefault(group_key, []).append(view)
    return [_one_shared(grouped, connections) for grouped in groups.values()]


def _one_shared(views: list[_SharedView], connections: Connections) -> Finding:
    unique: list[_SharedView] = []
    seen: set[str] = set()
    for view in sorted(views, key=lambda item: item.env_name):
        if view.env_name in seen:
            continue
        seen.add(view.env_name)
        unique.append(view)
    first = unique[0]
    marked = _em(first.key)
    users = _sharing_environments(connections, first.leaf.provenance.file.path)
    envs = _join(_em(name) for name in users)
    shown = _shown(first.leaf.value)
    same = all(_story(view) == _story(first) for view in unique)
    if same:
        issue = _agreed_issue(marked, first.consumers, unique, envs, shown)
        hint = _agreed_hint(marked, first)
    else:
        issue = _split_issue(marked, unique, envs, shown)
        hint = f"Decide where {marked} should go in each environment before you change this file."
    return _finding(
        None, first.leaf, Action.REVIEW, issue, hint,
        scope=", ".join(view.env_name for view in unique),
    )


def _agreed_issue(marked: str, consumers: Sequence[str], views: list[_SharedView], envs: str, shown: str) -> str:
    if consumers:
        who = _schema_sentence(marked, consumers, [view.deployed for view in views])
    else:
        who = f"No application accepts {marked}."
    return f"{who} This file is used by {envs}.\n\nValue: {shown}"


def _agreed_hint(marked: str, view: _SharedView) -> str:
    if not view.consumers:
        return f"Remove {marked} from this file, or leave it if it should stay."
    target = _join(
        f"{_em(app)} in namespace {_em(_namespace(view.deployed, app))}" for app in view.consumers
    )
    return f"Add {marked} to a ParameterSet for {target} in each environment, and remove it from this file."


def _split_issue(marked: str, views: list[_SharedView], envs: str, shown: str) -> str:
    owners = _join(_env_owners(view) for view in views)
    return f"{marked} is in the schema of {owners}. This file is used by {envs}.\n\nValue: {shown}"


def _env_owners(view: _SharedView) -> str:
    who = "no application" if not view.consumers else _described_apps(view.consumers, [view.deployed])
    return f"{who} in {_em(view.env_name)}"


def _story(view: _SharedView) -> tuple:
    return (
        view.level,
        view.scope.target,
        view.consumers,
        view.affected,
        tuple(_namespace(view.deployed, app) for app in view.consumers),
    )


def _namespace(deployed: Sequence[DeployedApp], app: str) -> str:
    postfixes = _postfixes(deployed, app)
    return ", ".join(postfixes) if postfixes else "where that application is deployed"


def _finding(
    env: EnvModel | None,
    leaf,
    action: Action,
    message: str,
    hint: str,
    scope: str | None = None,
    locations: tuple[Location, ...] = (),
) -> Finding:
    line, column = leaf.provenance.position
    return Finding(
        rule=RULE,
        severity=Severity.WARNING,
        issue_type=IssueType.WARNING,
        action=action,
        path=leaf.provenance.file.path,
        line=line,
        column=column,
        key=leaf.key,
        scope=scope if scope is not None else env.full_name,
        message=message,
        hint=hint,
        locations=locations,
    )
