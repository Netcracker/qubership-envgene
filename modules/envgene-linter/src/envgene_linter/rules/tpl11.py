"""TPL-11: do not hardcode a value EnvGene already derives."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from ..model import Action, EnvModel, Finding, IssueType, RepoIndex, Severity
from ..parsing import ParseFailure, parse_yaml
from ..read_errors import ReadProblem, record_read_error
from ..template_sources import configuration_paths

_RULE = "TPL-11"
_ROOTS = ("templates", "configuration")
_CONTEXT = re.compile(r"\{\{|\{%|\$\{")
_LINE = re.compile(r"^(?P<lead>\s*)(?P<key>[A-Za-z_][\w.-]*)\s*:\s*(?P<rest>\S.*)$")
_SCHEMA_TYPES = {"string", "number", "integer", "boolean", "object", "array"}
_NON_VALUES = {"", "~", "null", "Null", "NULL", "true", "false", "yes", "no", "on", "off"}
_KEYS = {
    "DEPLOYMENT_ENV": ("environment", "the environment name", "{{ current_env.name }}"),
    "ENVIRONMENT_NAME": ("environment", "the environment name", "{{ current_env.name }}"),
    "environmentName": ("environment", "the environment name", "{{ current_env.name }}"),
    "CLOUD_NAME": ("cloud", "the cloud name", "{{ current_env.cloud }}"),
    "cloudName": ("cloud", "the cloud name", "{{ current_env.cloud }}"),
    "CLUSTER_NAME": ("cluster", "the cluster name", "{{ current_env.cluster.name }}"),
    "cluster_name": ("cluster", "the cluster name", "{{ current_env.cluster.name }}"),
    "CLOUD_API_HOST": ("host", "a cluster host", "{{ current_env.cloud_passport.cloud.CLOUD_API_HOST }}"),
    "cloud_api_host": ("host", "a cluster host", "{{ current_env.cloud_passport.cloud.CLOUD_API_HOST }}"),
    "CLOUD_PUBLIC_HOST": ("host", "a cluster host", "{{ current_env.cloud_passport.cloud.CLOUD_PUBLIC_HOST }}"),
    "cloud_public_host": ("host", "a cluster host", "{{ current_env.cloud_passport.cloud.CLOUD_PUBLIC_HOST }}"),
    "CLOUD_PRIVATE_HOST": ("host", "a cluster host", "{{ current_env.cloud_passport.cloud.CLOUD_PRIVATE_HOST }}"),
    "cloud_private_host": ("host", "a cluster host", "{{ current_env.cloud_passport.cloud.CLOUD_PRIVATE_HOST }}"),
    "CLOUD_API_PORT": ("port", "a cluster port", "{{ current_env.cluster.cloud_api_port }}"),
    "cloud_api_port": ("port", "a cluster port", "{{ current_env.cluster.cloud_api_port }}"),
}
_NAME_KEYS = frozenset({"DEPLOYMENT_ENV", "ENVIRONMENT_NAME", "environmentName"})
_CLOUD_KEYS = frozenset({"CLOUD_NAME", "cloudName"})
_CLOUD_WITH_CLUSTER_KEYS = frozenset({"cloudNameWithCluster"})
_CLUSTER_KEYS = frozenset({"CLUSTER_NAME", "cluster_name"})
_API_HOST_KEYS = frozenset({"CLOUD_API_HOST", "cloud_api_host", "apiUrl"})
_PUBLIC_HOST_KEYS = frozenset({"CLOUD_PUBLIC_HOST", "cloud_public_host", "publicUrl"})
_PRIVATE_HOST_KEYS = frozenset({"CLOUD_PRIVATE_HOST", "cloud_private_host", "privateUrl"})
_PORT_KEYS = frozenset({"CLOUD_API_PORT", "cloud_api_port", "apiPort"})
_SKIP_DIRECTORIES = {".git", ".venv", "node_modules", "__pycache__"}
_GENERIC = {"http", "https"}


@dataclass(frozen=True)
class _Fact:
    kind: str
    label: str
    expression: str
    value: str
    keys: frozenset[str]
    rank: int


def check(index: RepoIndex, template_root: Path | None = None) -> list[Finding]:
    facts = _current_env_values(index)
    root = _resolved_template_root(template_root)
    findings: dict[tuple, Finding] = {}
    for path in _paths(index, root):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            record_read_error(ReadProblem(path, "cannot read source as UTF-8"))
            continue
        for line_number, line in enumerate(text.splitlines(), start=1):
            finding = _finding(path, line_number, line, facts)
            if finding is None:
                continue
            identity = (path.resolve(), finding.line, finding.key)
            findings.setdefault(identity, finding)
    return sorted(findings.values(), key=lambda item: (item.path.as_posix(), item.line, item.key))


def _paths(index: RepoIndex, root: Path | None):
    if root is None or root == index.root:
        return [path for path in configuration_paths(index, _RULE) if _in_scope(index.root, path)]
    return _template_files(root)


def _resolved_template_root(path: Path | None) -> Path | None:
    if path is None:
        return None
    path = path.resolve()
    if (path / "templates").is_dir() or (path / "configuration").is_dir():
        return path
    if path.name in _ROOTS and path.is_dir():
        return path.parent
    return path


def _template_files(root: Path) -> list[Path]:
    found: list[Path] = []
    for name in _ROOTS:
        directory = root / name
        if directory.is_symlink() or not directory.is_dir():
            continue
        for parent, directories, files in os.walk(directory, followlinks=False):
            parent_path = Path(parent)
            directories[:] = sorted(
                child for child in directories
                if child not in _SKIP_DIRECTORIES and not (parent_path / child).is_symlink()
            )
            for filename in sorted(files):
                path = parent_path / filename
                if path.suffix in {".yml", ".yaml", ".j2"} and ".git" not in path.parts and path.is_file():
                    found.append(path)
    return found


def _current_env_values(index: RepoIndex) -> dict[str, tuple[_Fact, ...]]:
    grouped: dict[str, list[_Fact]] = {}
    for env in index.environments:
        for fact in _environment_facts(index, env):
            _store(grouped, fact)
    return {value: tuple(facts) for value, facts in grouped.items()}


def _store(grouped: dict[str, list[_Fact]], fact: _Fact) -> None:
    bucket = grouped.setdefault(fact.value, [])
    for position, existing in enumerate(bucket):
        if existing.expression == fact.expression:
            bucket[position] = _Fact(
                kind=existing.kind,
                label=existing.label,
                expression=existing.expression,
                value=existing.value,
                keys=existing.keys | fact.keys,
                rank=min(existing.rank, fact.rank),
            )
            return
    bucket.append(fact)


def _environment_facts(index: RepoIndex, env: EnvModel) -> list[_Fact]:
    document = _read_mapping(env.path / "Inventory" / "env_definition.yml")
    inventory = document.get("inventory") if isinstance(document, dict) else None
    if not isinstance(inventory, dict):
        inventory = {}
    passport = _passport_cloud(index, env, inventory)
    host, public, port = _cluster_endpoint(inventory, passport)
    facts: list[_Fact] = []
    _add(facts, kind="environment", label="the environment name", expression="{{ current_env.name }}",
         value=inventory.get("environmentName"), keys=_NAME_KEYS, rank=0)
    cloud = _cloud_name(inventory, env)
    _add(facts, kind="cloud", label="the cloud name", expression="{{ current_env.cloud }}",
         value=cloud, keys=_CLOUD_KEYS, rank=0)
    _add(facts, kind="cloud", label="the cloud name", expression="{{ current_env.cloudNameWithCluster }}",
         value=cloud, keys=_CLOUD_WITH_CLUSTER_KEYS, rank=1)
    _add(facts, kind="cluster", label="the cluster name", expression="{{ current_env.cluster.name }}",
         value=env.cluster, keys=_CLUSTER_KEYS, rank=0)
    _add(facts, kind="host", label="a cluster host", expression="{{ current_env.cluster.cloud_api_url }}",
         value=host, keys=_API_HOST_KEYS, rank=0)
    _add(facts, kind="host", label="a cluster host", expression="{{ current_env.cluster.cloud_public_url }}",
         value=public, keys=_PUBLIC_HOST_KEYS, rank=0)
    _add(facts, kind="port", label="a cluster port", expression="{{ current_env.cluster.cloud_api_port }}",
         value=port, keys=_PORT_KEYS, rank=0)
    _add_when_different(
        facts, host, kind="host", label="a cluster host",
        expression="{{ current_env.cloud_passport.cloud.CLOUD_API_HOST }}",
        value=passport.get("CLOUD_API_HOST"), keys=_API_HOST_KEYS,
    )
    _add_when_different(
        facts, public, kind="host", label="a cluster host",
        expression="{{ current_env.cloud_passport.cloud.CLOUD_PUBLIC_HOST }}",
        value=passport.get("CLOUD_PUBLIC_HOST"), keys=_PUBLIC_HOST_KEYS,
    )
    _add_when_different(
        facts, port, kind="port", label="a cluster port",
        expression="{{ current_env.cloud_passport.cloud.CLOUD_API_PORT }}",
        value=passport.get("CLOUD_API_PORT"), keys=_PORT_KEYS,
    )
    _add(facts, kind="host", label="a cluster host",
         expression="{{ current_env.cloud_passport.cloud.CLOUD_PRIVATE_HOST }}",
         value=passport.get("CLOUD_PRIVATE_HOST"), keys=_PRIVATE_HOST_KEYS, rank=1)
    return facts


def _add_when_different(facts: list[_Fact], current: str, **kwargs) -> None:
    if _text(kwargs.get("value")) == _text(current):
        return
    _add(facts, rank=1, **kwargs)


def _add(facts: list[_Fact], *, kind: str, label: str, expression: str, value, keys: frozenset[str], rank: int) -> None:
    text = _text(value)
    if not _usable(text, kind):
        return
    facts.append(_Fact(kind=kind, label=label, expression=expression, value=text, keys=keys, rank=rank))


def _cloud_name(inventory: dict, env: EnvModel) -> str:
    cloud_name = _text(inventory.get("cloudName"))
    if cloud_name:
        return cloud_name
    env_name = _text(inventory.get("environmentName"))
    if not env_name:
        return ""
    passport_cloud = _text(inventory.get("passportCloudName"))
    if passport_cloud:
        return _joined(passport_cloud, env_name)
    passport = _text(inventory.get("cloudPassport"))
    if passport:
        return _joined(passport, env_name)
    return _joined(env.cluster, env_name)


def _joined(left: str, right: str) -> str:
    return f"{left}_{right}".replace("-", "_")


def _cluster_endpoint(inventory: dict, passport: dict) -> tuple[str, str, str]:
    cluster_url = _text(inventory.get("clusterUrl"))
    if cluster_url:
        parts = urlsplit(cluster_url)
        host = parts.hostname or ""
        port = "" if parts.port is None else str(parts.port)
        return host, host.replace("api.", ""), port
    return (
        _text(passport.get("CLOUD_API_HOST")),
        _text(passport.get("CLOUD_PUBLIC_HOST")),
        _text(passport.get("CLOUD_API_PORT")),
    )


def _passport_cloud(index: RepoIndex, env: EnvModel, inventory: dict) -> dict:
    name = _text(inventory.get("cloudPassport")) or env.cluster
    for base in (env.path / "Inventory", env.path.parent, index.root):
        for folder in ("cloud-passport", "cloud-passports"):
            directory = base / folder
            if directory.is_symlink() or not directory.is_dir():
                continue
            for candidate in _named_yaml(directory, name):
                cloud = _cloud_section(candidate)
                if cloud:
                    return cloud
    return {}


def _named_yaml(directory: Path, name: str) -> list[Path]:
    found = []
    for path in directory.rglob("*"):
        if not path.is_file() or path.is_symlink() or ".git" in path.parts:
            continue
        if path.stem == name and path.suffix in {".yml", ".yaml"}:
            found.append(path)
    return sorted(found)


def _cloud_section(path: Path) -> dict:
    document = _read_mapping(path)
    cloud = document.get("cloud") if isinstance(document, dict) else None
    return cloud if isinstance(cloud, dict) else {}


def _read_mapping(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        document = parse_yaml(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ParseFailure):
        return None
    return document if isinstance(document, dict) else None


def _text(value) -> str:
    if isinstance(value, bool) or value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (int, str)):
        return str(value).strip()
    return ""


def _usable(value: str, kind: str) -> bool:
    if not value or value in _SCHEMA_TYPES or value in _NON_VALUES or value.lower() in _GENERIC:
        return False
    if _CONTEXT.search(value):
        return False
    if kind == "port":
        return value.isdigit()
    return len(value) >= 2


def _in_scope(root: Path, path: Path) -> bool:
    try:
        relative = path.relative_to(root)
    except ValueError:
        return False
    return bool(relative.parts) and relative.parts[0] in _ROOTS


def _match(facts: dict[str, tuple[_Fact, ...]], leaf: str, value: str) -> _Fact | None:
    found = [fact for fact in facts.get(value, ()) if leaf in fact.keys]
    if not found:
        return None
    return min(found, key=lambda fact: (fact.rank, fact.expression))


def _finding(path: Path, line_number: int, line: str, facts: dict[str, tuple[_Fact, ...]]) -> Finding | None:
    matched = _LINE.match(line)
    if matched is None:
        return None
    key = matched.group("key")
    leaf = key.rsplit(".", 1)[-1]
    value = _literal(matched.group("rest"))
    if value is None or _CONTEXT.search(value) or value in _SCHEMA_TYPES or value in _NON_VALUES:
        return None
    if facts:
        fact = _match(facts, leaf, value)
        if fact is None:
            return None
        kind, label, expression = fact.kind, fact.label, fact.expression
    else:
        known = _KEYS.get(leaf)
        if known is None:
            return None
        kind, label, expression = known
    if kind != "port" and len(value) < 2:
        return None
    if kind == "port" and not value.isdigit():
        return None
    column = len(matched.group("lead")) + 1
    return Finding(
        rule=_RULE,
        severity=Severity.WARNING,
        issue_type=IssueType.WARNING,
        action=Action.FIX,
        path=path,
        line=line_number,
        column=column,
        key=key,
        scope="templates",
        message=f"**{key}** repeats {label}.\n\nValue: {_shown(value)}",
        hint=f"Replace it with {expression}.",
    )


def _literal(rest: str) -> str | None:
    rest = rest.strip()
    if not rest or rest[0] in "|>([{":
        return None
    if rest[0] in "'\"":
        quote = rest[0]
        end = rest.find(quote, 1)
        if end < 0:
            return rest if _CONTEXT.search(rest) else None
        return rest[1:end]
    return rest.split(" #", 1)[0].strip() or None


def _shown(value: str) -> str:
    if len(value) <= 80 and "\n" not in value:
        return f"**{value}**"
    return "a value too large to quote here"
