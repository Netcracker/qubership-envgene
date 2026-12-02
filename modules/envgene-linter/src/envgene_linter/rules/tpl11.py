"""TPL-11: do not hardcode a value EnvGene already derives."""

from __future__ import annotations

import re
from pathlib import Path

from ..model import Action, Finding, IssueType, RepoIndex, Severity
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


def check(index: RepoIndex) -> list[Finding]:
    findings: dict[tuple, Finding] = {}
    for path in configuration_paths(index, _RULE):
        if not _in_scope(index.root, path):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            record_read_error(ReadProblem(path, "cannot read source as UTF-8"))
            continue
        for line_number, line in enumerate(text.splitlines(), start=1):
            finding = _finding(path, line_number, line)
            if finding is None:
                continue
            identity = (path.resolve(), finding.line, finding.key)
            findings.setdefault(identity, finding)
    return sorted(findings.values(), key=lambda item: (item.path.as_posix(), item.line, item.key))


def _in_scope(root: Path, path: Path) -> bool:
    try:
        relative = path.relative_to(root)
    except ValueError:
        return False
    return bool(relative.parts) and relative.parts[0] in _ROOTS


def _finding(path: Path, line_number: int, line: str) -> Finding | None:
    matched = _LINE.match(line)
    if matched is None:
        return None
    key = matched.group("key")
    fact = _KEYS.get(key.rsplit(".", 1)[-1])
    if fact is None:
        return None
    value = _literal(matched.group("rest"))
    if value is None or _CONTEXT.search(value) or value in _SCHEMA_TYPES or value in _NON_VALUES:
        return None
    kind, label, expression = fact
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
