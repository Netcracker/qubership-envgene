"""TPL-11: do not hardcode a value EnvGene already derives."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from ..model import Action, Finding, IssueType, RepoIndex, Severity
from ..passport import resolve_passport
from ..template_sources import configuration_paths
from ..yamlio import YamlReadError, load

_RULE = "TPL-11"
_SOURCE_DIRS = ("cloud-passport", "cloud-passports")
_HOST_KEYS = ("CLOUD_API_HOST", "CLOUD_PUBLIC_HOST", "CLOUD_PRIVATE_HOST")
_CONTEXT = re.compile(r"\{\{|\{%|\$\{")
_KINDS = ("host", "port", "cloud_with_cluster", "cloud", "environment", "cluster")


@dataclass(frozen=True)
class _Fact:
    text: str
    kind: str
    hint: str


def check(index: RepoIndex) -> list[Finding]:
    facts = _facts(index)
    if not facts:
        return []
    findings: dict[tuple, Finding] = {}
    for path in configuration_paths(index, _RULE):
        if _defines_context(path):
            continue
        try:
            loaded = load(path)
        except YamlReadError:
            continue
        for key_path, value in _scalars(loaded.doc):
            fact = _match(value, facts)
            if fact is None:
                continue
            line, column = loaded.position(key_path)
            name = _parameter_name(key_path)
            identity = (path.resolve(), line, fact.kind, name)
            if identity in findings:
                continue
            findings[identity] = Finding(
                rule=_RULE,
                severity=Severity.WARNING,
                issue_type=IssueType.WARNING,
                action=Action.FIX,
                path=path,
                line=line,
                column=column,
                key=name or fact.kind,
                scope="templates",
                message=_message(name, value, fact),
                hint=_hint(value, fact),
            )
    return sorted(findings.values(), key=lambda item: (item.path.as_posix(), item.line, item.key))


def _defines_context(path: Path) -> bool:
    return path.name == "env_definition.yml" or any(part in _SOURCE_DIRS for part in path.parts)


def _facts(index: RepoIndex) -> dict[str, _Fact]:
    found: dict[str, _Fact] = {}
    for env in index.environments:
        inventory = _inventory(env)
        environment = _text(inventory.get("environmentName")) or env.name
        cloud = _text(inventory.get("cloudName")) or environment.replace("-", "_")
        _add(found, environment, "environment", "{{ current_env.name }}")
        _add(found, env.name, "environment", "{{ current_env.name }}")
        _add(found, cloud, "cloud", "{{ current_env.cloud }}")
        _add(found, env.cluster, "cluster", "{{ current_env.cluster.name }}")
        _add(found, _cloud_with_cluster(environment, env.cluster, inventory), "cloud_with_cluster",
             "{{ current_env.cloudNameWithCluster }}")
        for host in _hosts(index, env, inventory):
            _add(found, host, "host", "{{ current_env.cloud_passport.cloud.CLOUD_PUBLIC_HOST }}")
        for port in _ports(index, env, inventory):
            _add(found, port, "port", "{{ current_env.cluster.cloud_api_port }}")
    return found


def _add(found: dict[str, _Fact], text: str | None, kind: str, hint: str) -> None:
    if text is None or text in found:
        return
    if kind != "port" and len(text) < 2:
        return
    found[text] = _Fact(text, kind, hint)


def _inventory(env) -> dict:
    path = env.path / "Inventory" / "env_definition.yml"
    try:
        document = load(path).doc
    except YamlReadError:
        return {}
    inventory = document.get("inventory") if isinstance(document, dict) else None
    return inventory if isinstance(inventory, dict) else {}


def _cloud_with_cluster(environment: str, cluster: str, inventory: dict) -> str:
    cloud = _text(inventory.get("cloudName"))
    if cloud:
        return cloud
    passport = _text(inventory.get("cloudPassport"))
    source = f"{passport}_{environment}" if passport else f"{cluster}_{environment}"
    return source.replace("-", "_")


def _hosts(index: RepoIndex, env, inventory: dict) -> list[str]:
    values = [_hostname(_text(inventory.get("clusterUrl")))]
    cloud = _passport_cloud(index, env)
    values.extend(_text(cloud.get(key)) for key in _HOST_KEYS)
    return [value for value in values if value]


def _ports(index: RepoIndex, env, inventory: dict) -> list[str]:
    values = [_port(urlparse(_text(inventory.get("clusterUrl")) or "").port)]
    cloud = _passport_cloud(index, env)
    values.append(_port(cloud.get("CLOUD_API_PORT")))
    return [value for value in values if value]


def _passport_cloud(index: RepoIndex, env) -> dict:
    resolution = resolve_passport(index, env)
    document = resolution.file.loaded.doc if resolution.file and resolution.file.loaded else None
    cloud = document.get("cloud") if isinstance(document, dict) else None
    return cloud if isinstance(cloud, dict) else {}


def _hostname(url: str | None) -> str | None:
    if not url:
        return None
    return urlparse(url).hostname or None


def _port(value: Any) -> str | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return str(value)
    text = _text(value)
    return text if text and text.isdigit() else None


def _text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _scalars(node: Any, prefix: tuple = ()):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _scalars(value, (*prefix, key))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _scalars(value, (*prefix, index))
    elif isinstance(node, (str, int)) and not isinstance(node, bool):
        yield prefix, node


def _match(value: Any, facts: dict[str, _Fact]) -> _Fact | None:
    if isinstance(value, str) and _CONTEXT.search(value):
        return None
    text = str(value).strip() if isinstance(value, (str, int)) and not isinstance(value, bool) else None
    if not text:
        return None
    matched = [fact for fact in facts.values() if _contains(text, fact)]
    if not matched:
        return None
    matched.sort(key=lambda fact: _KINDS.index(fact.kind))
    return matched[0]


def _contains(text: str, fact: _Fact) -> bool:
    if fact.kind == "host":
        return re.search(rf"(?<![A-Za-z0-9-]){re.escape(fact.text)}(?![A-Za-z0-9-])", text) is not None
    return text == fact.text


def _parameter_name(key_path: tuple) -> str | None:
    for part in reversed(key_path):
        if isinstance(part, str):
            return part
    return None


def _message(name: str | None, value: Any, fact: _Fact) -> str:
    subject = f"**{name}**" if name else "This value"
    return f"{subject} repeats {_label(fact)}.\n\nValue: {_shown(value)}"


def _hint(value: Any, fact: _Fact) -> str:
    text = str(value).strip() if isinstance(value, (str, int)) and not isinstance(value, bool) else ""
    if fact.kind == "host" and text != fact.text:
        return f"Replace the host with {fact.hint}."
    return f"Replace it with {fact.hint}."


def _label(fact: _Fact) -> str:
    return {
        "environment": "the environment name",
        "cloud": "the cloud name",
        "cluster": "the cluster name",
        "cloud_with_cluster": "the cloud name that includes the cluster",
        "host": "a cluster host",
        "port": "a cluster port",
    }[fact.kind]


def _shown(value: Any) -> str:
    if isinstance(value, str) and len(value) <= 80 and "\n" not in value:
        return f"**{value}**"
    if isinstance(value, int) and not isinstance(value, bool):
        return f"**{value}**"
    return "a value too large to quote here"
