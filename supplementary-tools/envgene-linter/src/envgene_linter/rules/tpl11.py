"""TPL-11: do not hardcode a value EnvGene already derives."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from ..model import Action, Category, EnvModel, Finding, IssueType, ParamsetFile, RepoIndex, Severity
from ..paramset_sources import resolve_reference
from ..passport import resolve_passport
from ..parsing import ParseFailure, parse_yaml
from ..read_errors import ReadProblem, record_read_error
from ..template_sources import configuration_paths
from ..yamlio import LoadedYaml, YamlReadError, load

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
_TENANT_KEYS = frozenset({"tenant", "tenantName", "TENANT", "TENANT_NAME"})
_CMDB_NAME_KEYS = frozenset({"cmdb_name", "CMDB_NAME", "CMDB-NAME", "deployer"})
_CMDB_URL_KEYS = frozenset({"cmdb_url", "CMDB_URL", "CMDB-URL"})
_DESCRIPTION_KEYS = frozenset({"description"})
_OWNERS_KEYS = frozenset({"owners"})
_TEMPLATE_KEYS = frozenset({"env_template", "TEMPLATE_NAME", "templateName"})
_PROTOCOL_KEYS = frozenset({"protocol", "CLOUD_PROTOCOL", "cloud_api_protocol"})
_SKIP_DIRECTORIES = {".git", ".venv", "node_modules", "__pycache__"}
_GENERIC = {"http", "https"}
_SCHEMES = {"http", "https"}
_CLOUD_FILES = frozenset({"cloud.yml", "cloud.yaml", "cloud.yml.j2", "cloud.yaml.j2"})
_TENANT_FILES = frozenset({"tenant.yml", "tenant.yaml", "tenant.yml.j2", "tenant.yaml.j2"})
_IDENTITY_KEYS = frozenset({
    "name",
    "parent",
    "baseline",
    "baseline-profile-name",
    "parent-profile-name",
    "override-profile-name",
    "artifactId",
    "groupId",
    "deployPostfix",
    "deploy_postfix",
})
_SERVICE_BLOCKS = {
    "maasConfig": frozenset({"maasUrl", "maasInternalAddress"}),
    "dbaasConfigs": frozenset({"apiUrl", "aggregatorUrl"}),
    "vaultConfig": frozenset({"url", "publicUrl"}),
    "consulConfig": frozenset({"internalUrl", "publicUrl"}),
}
_HEADER = re.compile(r"^(?P<lead>[ ]*)(?P<key>[A-Za-z_][\w.-]*)[ ]*:[ ]*(?:#.*)?$")
_CONTROL = ("#", "{%", "{{", "{#")
_DEPLOYER_DIRS = ("app-deployer", "cloud-deployer")
_DEPLOYER_FILES = ("deployer.yml", "deployer.yaml", "app-deployer.yml", "app-deployer.yaml")


@dataclass(frozen=True)
class _Fact:
    kind: str
    label: str
    expression: str
    value: str
    keys: frozenset[str]
    rank: int
    deploy_only: bool = False


def check(index: RepoIndex, template_root: Path | None = None) -> list[Finding]:
    root = _resolved_template_root(template_root)
    facts = _facts(index, root)
    findings: dict[tuple, Finding] = {}
    for path in _paths(index, root):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            record_read_error(ReadProblem(path, "cannot read source as UTF-8"))
            continue
        lines = text.splitlines()
        contexts = _line_contexts(lines)
        for line_number, line in enumerate(lines, start=1):
            deploy, service = contexts[line_number - 1]
            finding = _finding(path, line_number, line, facts, deploy, service)
            if finding is None:
                continue
            identity = (path.resolve(), finding.line, finding.key)
            findings.setdefault(identity, finding)
    for finding in _inventory_findings(index):
        identity = (finding.path.resolve(), finding.line, finding.key)
        findings.setdefault(identity, finding)
    return sorted(findings.values(), key=lambda item: (item.path.as_posix(), item.line, item.key))


def _plain_name(value) -> str:
    text = _text(value)
    if not text or _CONTEXT.search(text):
        return ""
    return text


_INSTANCE_MACROS = (
    ("CLOUD_PUBLIC_HOST", "the cluster public host", frozenset({"CLOUD_PUBLIC_HOST", "publicUrl"})),
    ("CLOUD_API_HOST", "the cluster API host", frozenset({"CLOUD_API_HOST"})),
    ("CLOUD_PRIVATE_HOST", "the cluster private host", frozenset({"CLOUD_PRIVATE_HOST"})),
    ("CLOUD_PROTOCOL", "the cluster protocol", frozenset({"CLOUD_PROTOCOL"})),
    ("API_DBAAS_ADDRESS", "the DBaaS API address", frozenset({"API_DBAAS_ADDRESS"})),
    ("DBAAS_AGGREGATOR_ADDRESS", "the DBaaS aggregator address", frozenset({"DBAAS_AGGREGATOR_ADDRESS"})),
    ("MAAS_INTERNAL_ADDRESS", "the MaaS internal address", frozenset({"MAAS_INTERNAL_ADDRESS"})),
    ("MAAS_EXTERNAL_ROUTE", "the MaaS external address", frozenset({"MAAS_EXTERNAL_ROUTE", "MAAS_SERVICE_ADDRESS"})),
    ("VAULT_ADDR", "the Vault address", frozenset({"VAULT_ADDR"})),
    ("PUBLIC_VAULT_URL", "the public Vault address", frozenset({"PUBLIC_VAULT_URL"})),
    ("CONSUL_URL", "the Consul address", frozenset({"CONSUL_URL"})),
    ("CONSUL_PUBLIC_URL", "the public Consul address", frozenset({"CONSUL_PUBLIC_URL"})),
)
_MACRO_SOURCE_KEYS = frozenset({
    "CLOUD_PUBLIC_HOST",
    "CLOUD_API_HOST",
    "CLOUD_PRIVATE_HOST",
    "CLOUD_PROTOCOL",
    "CLOUD_API_PORT",
    "API_DBAAS_ADDRESS",
    "DBAAS_AGGREGATOR_ADDRESS",
    "MAAS_INTERNAL_ADDRESS",
    "MAAS_EXTERNAL_ROUTE",
    "MAAS_SERVICE_ADDRESS",
    "VAULT_ADDR",
    "PUBLIC_VAULT_URL",
    "CONSUL_URL",
    "CONSUL_PUBLIC_URL",
    "publicUrl",
})
_MAAS_PUT_MACROS = frozenset({"MAAS_INTERNAL_ADDRESS", "MAAS_EXTERNAL_ROUTE"})

_PASSPORT_CONSUMED_SECTIONS = frozenset({"version", "maas", "vault", "dbaas", "consul"})


def _inventory_findings(index: RepoIndex) -> list[Finding]:
    """Check parameter sets that exist before generation."""
    found: list[Finding] = []
    consumers = _deploy_macro_consumers(index)
    name_consumers = _deploy_name_consumers(index)
    cache: dict[Path, LoadedYaml | None] = {}
    for env in index.environments:
        found.extend(_inventory_env_findings(index, env, consumers, name_consumers, cache))
    return found


def _inventory_env_findings(
    index: RepoIndex, env: EnvModel, consumers: dict[str, dict[Path, set[str]]],
    name_consumers: dict[Path, set[str]], cache: dict[Path, LoadedYaml | None],
) -> list[Finding]:
    found: list[Finding] = []
    deploy = _bound_paramsets(index, env, Category.DEPLOY, cache)
    cloud_values = _cloud_macro_values(index, env, deploy, cache)
    locked = _locked_macros(index, env)
    for target, paramset in deploy:
        loaded = _loaded_paramset(paramset, cache)
        if loaded is None or not isinstance(loaded.doc, dict):
            continue
        env_name = _shared_environment_name(env, paramset, name_consumers)
        values = _shared_macro_values(
            _target_macro_values(target, deploy, cloud_values, locked, cache), consumers, loaded.path,
        )
        parameters = loaded.doc.get("parameters")
        if isinstance(parameters, dict):
            if values:
                found.extend(_copied_macros(loaded, ("parameters",), parameters, values))
            found.extend(_copied_environment_name(loaded, ("parameters",), parameters, env_name))
        for position, _app_name, application in _loaded_applications(loaded):
            if values:
                found.extend(_copied_macros(
                    loaded, ("applications", position, "parameters"), application,
                    _application_macro_values(application, values, locked),
                ))
            found.extend(_copied_environment_name(
                loaded, ("applications", position, "parameters"), application, env_name,
            ))
    return found


def _deploy_macro_consumers(index: RepoIndex) -> dict[str, dict[Path, set[str]]]:
    """Macro values of every deploy binding that reads one source file."""
    consumers: dict[str, dict[Path, set[str]]] = {name: {} for name, _label, _skip in _INSTANCE_MACROS}
    cache: dict[Path, LoadedYaml | None] = {}
    for env in index.environments:
        deploy = _bound_paramsets(index, env, Category.DEPLOY, cache)
        cloud_values = _cloud_macro_values(index, env, deploy, cache)
        locked = _locked_macros(index, env)
        for target, paramset in deploy:
            values = _target_macro_values(target, deploy, cloud_values, locked, cache)
            for name, _label, _skip in _INSTANCE_MACROS:
                consumers[name].setdefault(paramset.path.resolve(), set()).add(values[name])
    return consumers


def _deploy_name_consumers(index: RepoIndex) -> dict[Path, set[str]]:
    """Environment names of every deploy binding that reads one source file."""
    consumers: dict[Path, set[str]] = {}
    cache: dict[Path, LoadedYaml | None] = {}
    for env in index.environments:
        name = _environment_name(env)
        for _target, paramset in _bound_paramsets(index, env, Category.DEPLOY, cache):
            consumers.setdefault(paramset.path.resolve(), set()).add(name)
    return consumers


def _shared_environment_name(
    env: EnvModel, paramset: ParamsetFile, consumers: dict[Path, set[str]],
) -> str:
    name = _environment_name(env)
    if not name or consumers.get(paramset.path.resolve(), set()) != {name}:
        return ""
    return name


def _environment_name(env: EnvModel) -> str:
    document = _read_mapping(env.path / "Inventory" / "env_definition.yml")
    inventory = document.get("inventory") if isinstance(document, dict) else None
    if isinstance(inventory, dict):
        name = _plain_name(inventory.get("environmentName"))
        if name:
            return name
    return env.name


def _loaded_paramset(paramset: ParamsetFile, cache: dict[Path, LoadedYaml | None]) -> LoadedYaml | None:
    if paramset.loaded is not None:
        return paramset.loaded
    if not paramset.is_jinja or paramset.unavailable or paramset.error:
        return None
    if paramset.path not in cache:
        try:
            cache[paramset.path] = load(paramset.path)
        except YamlReadError:
            cache[paramset.path] = None
    return cache[paramset.path]


def _loaded_applications(loaded: LoadedYaml) -> list[tuple[int, str, dict]]:
    if not isinstance(loaded.doc, dict):
        return []
    entries = loaded.doc.get("applications")
    if not isinstance(entries, list):
        return []
    found: list[tuple[int, str, dict]] = []
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            continue
        app_name = entry.get("appName") or entry.get("name")
        params = entry.get("parameters")
        if app_name and isinstance(params, dict):
            found.append((index, str(app_name), params))
    return found


def _copied_environment_name(
    loaded: LoadedYaml, key_path: tuple, mapping: dict, env_name: str,
) -> list[Finding]:
    if not env_name:
        return []
    findings: list[Finding] = []
    for key, raw in mapping.items():
        if _plain_name(raw) != env_name:
            continue
        line, column = loaded.position((*key_path, key))
        findings.append(Finding(
            rule=_RULE,
            severity=Severity.WARNING,
            issue_type=IssueType.WARNING,
            action=Action.FIX,
            path=loaded.path,
            line=line,
            column=column,
            key=key,
            scope="instance",
            message=f"**{key}** repeats the environment name.\n\nValue: {_shown(env_name)}",
            hint=_environment_name_hint(loaded.path),
        ))
    return findings


def _environment_name_hint(path: Path) -> str:
    if path.name.endswith(".yml.j2") or path.name.endswith(".yaml.j2"):
        return "Replace it with {{ current_env.name }}."
    suffix = ".yaml.j2" if path.suffix == ".yaml" else ".yml.j2"
    return f"Rename the file to {suffix} and replace it with {{{{ current_env.name }}}}."


def _shared_macro_values(
    values: dict[str, str], consumers: dict[str, dict[Path, set[str]]], path: Path,
) -> dict[str, str]:
    shared = dict(values)
    for name, _label, _skip in _INSTANCE_MACROS:
        if len(consumers.get(name, {}).get(path.resolve(), ())) != 1:
            shared[name] = ""
    return shared


def _application_macro_values(
    application: dict, values: dict[str, str], locked: frozenset[str],
) -> dict[str, str]:
    found = dict(values)
    for name, _label, _skip in _INSTANCE_MACROS:
        if name in locked:
            continue
        override = _plain_name(application.get(name))
        if override:
            found[name] = override
    return found


def _bound_paramsets(
    index: RepoIndex, env: EnvModel, category: Category, cache: dict[Path, LoadedYaml | None] | None = None,
) -> list[tuple[str, ParamsetFile]]:
    found: list[tuple[str, ParamsetFile]] = []
    for target, references in env.bound_targets(category).items():
        for reference in references:
            for entry in resolve_reference(index, env, reference, include_unavailable=True):
                if entry.file.unavailable:
                    continue
                if cache is not None:
                    _loaded_paramset(entry.file, cache)
                found.append((str(target), entry.file))
    return found


def _paramset_parameters(paramset: ParamsetFile, cache: dict[Path, LoadedYaml | None]) -> dict:
    loaded = _loaded_paramset(paramset, cache)
    if loaded is None or not isinstance(loaded.doc, dict):
        return {}
    value = loaded.doc.get("parameters")
    return value if isinstance(value, dict) else {}


def _cloud_macro_values(
    index: RepoIndex, env: EnvModel, deploy: list[tuple[str, ParamsetFile]],
    cache: dict[Path, LoadedYaml | None],
) -> dict[str, str]:
    values = _authored_macros(index, env)
    locked = _locked_macros(index, env)
    for name, _label, _skip in _INSTANCE_MACROS:
        if name in locked:
            continue
        free = _passport_parameter_value(index, env, name)
        if free:
            values[name] = free
    for target, paramset in deploy:
        if target != "cloud":
            continue
        parameters = _paramset_parameters(paramset, cache)
        for name, _label, _skip in _INSTANCE_MACROS:
            if name in locked:
                continue
            override = _plain_name(parameters.get(name))
            if override:
                values[name] = override
    return values


def _target_macro_values(
    target: str, deploy: list[tuple[str, ParamsetFile]], cloud_values: dict[str, str],
    locked: frozenset[str], cache: dict[Path, LoadedYaml | None],
) -> dict[str, str]:
    if target == "cloud":
        return dict(cloud_values)
    values = dict(cloud_values)
    for bound, paramset in deploy:
        if bound != target:
            continue
        parameters = _paramset_parameters(paramset, cache)
        for name, _label, _skip in _INSTANCE_MACROS:
            if name in locked:
                continue
            override = _plain_name(parameters.get(name))
            if override:
                values[name] = override
    return values


def _authored_macros(index: RepoIndex, env: EnvModel) -> dict[str, str]:
    """Cloud fields generation writes before a deploy key replaces the macro."""
    inventory, passport = _inventory_and_passport(index, env)
    api = _authored_cloud_field(inventory, passport, "CLOUD_API_HOST")
    public = _authored_public_host(inventory, passport)
    private = _plain_name(passport.get("CLOUD_PRIVATE_HOST")) or public
    protocol = _authored_protocol(inventory, passport)
    dbaas_api, dbaas_aggregator = _authored_dbaas(index, env)
    values = {
        "CLOUD_PUBLIC_HOST": public,
        "CLOUD_API_HOST": api,
        "CLOUD_PRIVATE_HOST": private,
        "CLOUD_PROTOCOL": protocol,
        "API_DBAAS_ADDRESS": dbaas_api,
        "DBAAS_AGGREGATOR_ADDRESS": dbaas_aggregator,
    }
    values.update(_authored_services(index, env))
    return values


def _authored_dbaas(index: RepoIndex, env: EnvModel) -> tuple[str, str]:
    """DBaaS addresses generation writes when the passport has a dbaas section."""
    document = _passport_document(index, env)
    if document is None:
        return "", ""
    dbaas = document.get("dbaas")
    if not isinstance(dbaas, dict):
        return "", ""
    return (
        _plain_name(dbaas.get("API_DBAAS_ADDRESS")),
        _plain_name(dbaas.get("DBAAS_AGGREGATOR_ADDRESS")),
    )


def _authored_services(index: RepoIndex, env: EnvModel) -> dict[str, str]:
    """Service addresses generation writes when the matching passport section enables them."""
    values = {
        "MAAS_INTERNAL_ADDRESS": "",
        "MAAS_EXTERNAL_ROUTE": "",
        "VAULT_ADDR": "",
        "PUBLIC_VAULT_URL": "",
        "CONSUL_URL": "",
        "CONSUL_PUBLIC_URL": "",
    }
    document = _passport_document(index, env)
    if document is None:
        return values
    maas = document.get("maas")
    if isinstance(maas, dict):
        values["MAAS_INTERNAL_ADDRESS"] = _plain_name(maas.get("MAAS_INTERNAL_ADDRESS"))
        values["MAAS_EXTERNAL_ROUTE"] = _plain_name(maas.get("MAAS_SERVICE_ADDRESS"))
    vault = document.get("vault")
    if isinstance(vault, dict):
        address = _plain_name(vault.get("VAULT_ADDR"))
        if address:
            values["VAULT_ADDR"] = address
            values["PUBLIC_VAULT_URL"] = address
    consul = document.get("consul")
    if isinstance(consul, dict) and consul.get("CONSUL_ENABLED") is True:
        values["CONSUL_URL"] = _plain_name(consul.get("CONSUL_URL"))
        values["CONSUL_PUBLIC_URL"] = _plain_name(consul.get("CONSUL_PUBLIC_URL"))
    return values


def _locked_macros(index: RepoIndex, env: EnvModel) -> frozenset[str]:
    """MaaS macros CloudMap writes over an existing deploy key."""
    document = _passport_document(index, env)
    if document is not None and isinstance(document.get("maas"), dict):
        return _MAAS_PUT_MACROS
    return frozenset()


def _authored_public_host(inventory: dict, passport: dict) -> str:
    """Host that generation writes to Cloud.publicUrl before a deploy key replaces it."""
    passport_host = _plain_name(passport.get("CLOUD_PUBLIC_HOST"))
    if passport_host:
        return passport_host
    if "clusterUrl" in inventory:
        url = _text(inventory.get("clusterUrl"))
        parts = _cluster_url_parts(url)
        if parts is None:
            return ""
        return (parts.hostname or "").replace("api.", "")
    return ""


def _authored_cloud_field(inventory: dict, passport: dict, passport_key: str) -> str:
    passport_value = _plain_name(passport.get(passport_key))
    if passport_value:
        return passport_value
    if "clusterUrl" not in inventory:
        return ""
    parts = _cluster_url_parts(_text(inventory.get("clusterUrl")))
    if parts is None:
        return ""
    return parts.hostname or ""


def _authored_protocol(inventory: dict, passport: dict) -> str:
    raw = _plain_name(passport.get("CLOUD_PROTOCOL"))
    if not raw and "clusterUrl" in inventory:
        url = _text(inventory.get("clusterUrl"))
        raw = (urlsplit(url).scheme or "") if url else ""
    text = raw.lower()
    return text if text in _SCHEMES else ""


def _passport_parameter_value(index: RepoIndex, env: EnvModel, key: str) -> str:
    document = _passport_document(index, env)
    if document is None:
        return ""
    found = ""
    for section, body in document.items():
        if section in _PASSPORT_CONSUMED_SECTIONS or section == "cloud" or not isinstance(body, dict):
            continue
        value = _plain_name(body.get(key))
        if value:
            found = value
    return found


def _passport_document(index: RepoIndex, env: EnvModel) -> dict | None:
    resolution = resolve_passport(index, env)
    passport = resolution.file
    if passport is None or passport.loaded is None or not isinstance(passport.loaded.doc, dict):
        return None
    return passport.loaded.doc


def _copied_macros(
    loaded: LoadedYaml, key_path: tuple, mapping: dict, values: dict[str, str],
) -> list[Finding]:
    findings: list[Finding] = []
    claimed: set[str] = set()
    for name, label, skip in _INSTANCE_MACROS:
        value = values.get(name, "")
        if not value:
            continue
        for key, raw in mapping.items():
            if key in claimed or key in skip or key in _MACRO_SOURCE_KEYS or _plain_name(raw) != value:
                continue
            claimed.add(key)
            line, column = loaded.position((*key_path, key))
            findings.append(Finding(
                rule=_RULE,
                severity=Severity.WARNING,
                issue_type=IssueType.WARNING,
                action=Action.FIX,
                path=loaded.path,
                line=line,
                column=column,
                key=key,
                scope="instance",
                message=f"**{key}** repeats {label}.\n\nValue: {_shown(value)}",
                hint=f"Replace it with ${{{name}}}, which contains {_shown(value)}.",
            ))
    nested = [
        (-len(value), index, name, label, value)
        for index, (name, label, _skip) in enumerate(_INSTANCE_MACROS)
        if (value := values.get(name, ""))
    ]
    nested.sort()
    for key, raw in mapping.items():
        if key in claimed or key in _MACRO_SOURCE_KEYS:
            continue
        text = _plain_name(raw)
        for _length, _index, name, label, value in nested:
            replaced = _replace_nested_macro(text, value, name)
            if not replaced:
                continue
            claimed.add(key)
            line, column = loaded.position((*key_path, key))
            findings.append(Finding(
                rule=_RULE,
                severity=Severity.WARNING,
                issue_type=IssueType.WARNING,
                action=Action.FIX,
                path=loaded.path,
                line=line,
                column=column,
                key=key,
                scope="instance",
                message=f"**{key}** contains {label}.\n\nValue: {_shown(text)}",
                hint=f"Replace it with {replaced}.",
            ))
            break
    return findings


def _replace_nested_macro(value: str, macro_value: str, name: str) -> str:
    """Replace a nested macro value in place. A whole-value copy stays with the caller."""
    if not value or not macro_value or value == macro_value:
        return ""
    if name == "CLOUD_PROTOCOL":
        pattern = re.compile(rf"(?<![A-Za-z0-9-]){re.escape(macro_value)}(?=://)")
    else:
        pattern = re.compile(rf"(?<![A-Za-z0-9-]){re.escape(macro_value)}(?![A-Za-z0-9.-])")
    replaced, count = pattern.subn(f"${{{name}}}", value)
    return replaced if count else ""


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


def _facts(index: RepoIndex, root: Path | None) -> dict[str, tuple[_Fact, ...]]:
    grouped: dict[str, list[_Fact]] = {}
    generated = False
    environments = _fact_environments(index, root)
    for env in environments:
        for fact in _environment_facts(index, env):
            _store(grouped, fact)
        cloud = _generated_cloud(env)
        if cloud is None:
            for fact in _calculator_from_inventory(index, env):
                _store(grouped, fact)
            continue
        generated = True
        for fact in _calculator_from_cloud(index, env, cloud):
            _store(grouped, fact)
    if environments and not generated:
        scan_root = root if root is not None else index.root
        for document in _cloud_template_documents(scan_root):
            for fact in _calculator_from_template(document):
                _store(grouped, fact)
    return {value: tuple(facts) for value, facts in grouped.items()}


def _fact_environments(index: RepoIndex, root: Path | None) -> list:
    environments = list(index.environments)
    if root is None or not environments:
        return environments
    matched = [
        env for env in environments
        if _folder_matches_artifact(root.name, _artifact_name(env))
    ]
    return matched or environments


def _artifact_name(env: EnvModel) -> str:
    document = _read_mapping(env.path / "Inventory" / "env_definition.yml")
    template = document.get("envTemplate") if isinstance(document, dict) else None
    if not isinstance(template, dict):
        return ""
    return _text(template.get("artifact")).split(":", 1)[0]


def _folder_matches_artifact(folder: str, artifact: str) -> bool:
    return bool(artifact) and (folder == artifact or folder.startswith(artifact + "-"))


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
                deploy_only=existing.deploy_only or fact.deploy_only,
            )
            return
    bucket.append(fact)


def _environment_facts(index: RepoIndex, env: EnvModel) -> list[_Fact]:
    document = _read_mapping(env.path / "Inventory" / "env_definition.yml")
    if not isinstance(document, dict):
        document = {}
    inventory = document.get("inventory")
    if not isinstance(inventory, dict):
        inventory = {}
    template = document.get("envTemplate")
    if not isinstance(template, dict):
        template = {}
    passport = _passport_cloud(index, env, inventory)
    host, public, port = _cluster_endpoint(inventory, passport)
    facts: list[_Fact] = []
    _add(facts, kind="environment", label="the environment name", expression="{{ current_env.name }}",
         value=inventory.get("environmentName"), keys=_NAME_KEYS, rank=0)
    _add(facts, kind="tenant", label="the tenant name", expression="{{ current_env.tenant }}",
         value=inventory.get("tenantName"), keys=_TENANT_KEYS, rank=0)
    cloud = _cloud_name(inventory, env)
    _add(facts, kind="cloud", label="the cloud name", expression="{{ current_env.cloud }}",
         value=cloud, keys=_CLOUD_KEYS, rank=0)
    _add(facts, kind="cloud", label="the cloud name", expression="{{ current_env.cloudNameWithCluster }}",
         value=cloud, keys=_CLOUD_WITH_CLUSTER_KEYS, rank=1)
    deployer = _text(inventory.get("deployer"))
    _add(facts, kind="cmdb", label="the CMDB name", expression="{{ current_env.cmdb_name }}",
         value=deployer, keys=_CMDB_NAME_KEYS, rank=0)
    _add(facts, kind="cmdb", label="the CMDB URL", expression="{{ current_env.cmdb_url }}",
         value=_cmdb_url(index, env, deployer), keys=_CMDB_URL_KEYS, rank=0)
    _add(facts, kind="description", label="the environment description", expression="{{ current_env.description }}",
         value=inventory.get("description"), keys=_DESCRIPTION_KEYS, rank=0)
    _add(facts, kind="owners", label="the environment owners", expression="{{ current_env.owners }}",
         value=inventory.get("owners"), keys=_OWNERS_KEYS, rank=0)
    _add(facts, kind="template", label="the template name", expression="{{ current_env.env_template }}",
         value=template.get("name"), keys=_TEMPLATE_KEYS, rank=0)
    _add_template_variables(facts, template.get("additionalTemplateVariables"))
    _add(facts, kind="cluster", label="the cluster name", expression="{{ current_env.cluster.name }}",
         value=env.cluster, keys=_CLUSTER_KEYS, rank=0)
    _add(facts, kind="protocol", label="the cluster protocol",
         expression="{{ current_env.cluster.cloud_api_protocol }}",
         value=_protocol(inventory, passport), keys=_PROTOCOL_KEYS, rank=0)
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


def _calculator_from_inventory(index: RepoIndex, env: EnvModel) -> list[_Fact]:
    inventory, passport = _inventory_and_passport(index, env)
    host, public, _port = _cluster_endpoint(inventory, passport)
    protocol = _scheme(_protocol(inventory, passport))
    if host and not protocol:
        protocol = "https"
    facts: list[_Fact] = []
    _add_calculator_names(facts, inventory, _cloud_name(inventory, env))
    _add_calculator_endpoint(facts, host, public, public, protocol)
    return facts


def _calculator_from_cloud(index: RepoIndex, env: EnvModel, cloud: dict) -> list[_Fact]:
    inventory, passport = _inventory_and_passport(index, env)
    derived_host, derived_public, _derived_port = _cluster_endpoint(inventory, passport)
    derived_protocol = _scheme(_protocol(inventory, passport))
    cloud_name = _cloud_name(inventory, env)
    host = _cloud_value(cloud, "apiUrl", derived_host, "")
    public = _cloud_value(cloud, "publicUrl", derived_public, "")
    private = _cloud_value(cloud, "privateUrl", "", "") or public
    protocol = _scheme(_cloud_value(cloud, "protocol", derived_protocol or "https", "https")) or "https"
    name = _cloud_value(cloud, "name", cloud_name, cloud_name)
    facts: list[_Fact] = []
    _add_calculator_names(facts, inventory, name)
    _add_calculator_endpoint(facts, host, public, private, protocol)
    _add_service_macros(facts, cloud)
    return facts


def _calculator_from_template(cloud: dict) -> list[_Fact]:
    facts: list[_Fact] = []
    _add_calculator_endpoint(
        facts,
        _scalar(cloud, "apiUrl"),
        _scalar(cloud, "publicUrl"),
        _scalar(cloud, "privateUrl") or _scalar(cloud, "publicUrl"),
        _scheme(_scalar(cloud, "protocol")),
    )
    _add_calc(facts, kind="cloud", label="the cloud name", expression="${CLOUDNAME}",
              value=_scalar(cloud, "name"), keys=frozenset({"CLOUDNAME"}))
    _add_service_macros(facts, cloud)
    return facts


def _add_calculator_names(facts: list[_Fact], inventory: dict, cloud_name: str) -> None:
    _add_calc(facts, kind="tenant", label="the tenant name", expression="${TENANTNAME}",
              value=inventory.get("tenantName"), keys=frozenset({"TENANTNAME"}))
    _add_calc(facts, kind="cloud", label="the cloud name", expression="${CLOUDNAME}",
              value=cloud_name, keys=frozenset({"CLOUDNAME"}))


def _add_calculator_endpoint(facts, host: str, public: str, private: str, protocol: str) -> None:
    _add_calc(facts, kind="host", label="a cluster host", expression="${CLOUD_API_HOST}",
              value=host, keys=frozenset({"CLOUD_API_HOST"}))
    _add_calc(facts, kind="host", label="a cluster host", expression="${CLOUD_PUBLIC_HOST}",
              value=public, keys=frozenset({"CLOUD_PUBLIC_HOST"}))
    _add_calc(facts, kind="host", label="a cluster host", expression="${CLOUD_PRIVATE_HOST}",
              value=private, keys=frozenset({"CLOUD_PRIVATE_HOST"}))
    _add_calc(facts, kind="scheme", label="the cluster protocol", expression="${CLOUD_PROTOCOL}",
              value=protocol, keys=frozenset({"CLOUD_PROTOCOL"}))


def _add_service_macros(facts: list[_Fact], cloud: dict) -> None:
    dbaas = _first_enabled(cloud.get("dbaasConfigs"), "enable")
    if dbaas is not None:
        _add_calc(facts, kind="service", label="the DBaaS API address", expression="${API_DBAAS_ADDRESS}",
                  value=_scalar(dbaas, "apiUrl"), keys=frozenset({"API_DBAAS_ADDRESS"}))
        _add_calc(facts, kind="service", label="the DBaaS aggregator address",
                  expression="${DBAAS_AGGREGATOR_ADDRESS}", value=_scalar(dbaas, "aggregatorUrl"),
                  keys=frozenset({"DBAAS_AGGREGATOR_ADDRESS"}))
    maas = cloud.get("maasConfig")
    if isinstance(maas, dict) and maas.get("enable") is True:
        _add_calc(facts, kind="service", label="the MaaS internal address", expression="${MAAS_INTERNAL_ADDRESS}",
                  value=_scalar(maas, "maasInternalAddress"), keys=frozenset({"MAAS_INTERNAL_ADDRESS"}))
        _add_calc(facts, kind="service", label="the MaaS external address", expression="${MAAS_EXTERNAL_ROUTE}",
                  value=_scalar(maas, "maasUrl"), keys=frozenset({"MAAS_EXTERNAL_ROUTE"}))
    vault = cloud.get("vaultConfig")
    if isinstance(vault, dict) and vault.get("enable") is True:
        address = _scalar(vault, "url")
        public = _scalar(vault, "publicUrl") or address
        _add_calc(facts, kind="service", label="the Vault address", expression="${VAULT_ADDR}",
                  value=address, keys=frozenset({"VAULT_ADDR"}))
        _add_calc(facts, kind="service", label="the public Vault address", expression="${PUBLIC_VAULT_URL}",
                  value=public, keys=frozenset({"PUBLIC_VAULT_URL"}))
    consul = cloud.get("consulConfig")
    if isinstance(consul, dict) and consul.get("enabled") is True:
        _add_calc(facts, kind="service", label="the Consul address", expression="${CONSUL_URL}",
                  value=_scalar(consul, "internalUrl"), keys=frozenset({"CONSUL_URL"}))
        _add_calc(facts, kind="service", label="the public Consul address", expression="${CONSUL_PUBLIC_URL}",
                  value=_scalar(consul, "publicUrl"), keys=frozenset({"CONSUL_PUBLIC_URL"}))


def _add_calc(facts: list[_Fact], **kwargs) -> None:
    _add(facts, rank=0, deploy_only=True, **kwargs)


def _first_enabled(items, field: str) -> dict | None:
    if not isinstance(items, list):
        return None
    for item in items:
        if isinstance(item, dict) and item.get(field) is True:
            return item
    return None


def _generated_cloud(env: EnvModel) -> dict | None:
    for name in ("cloud.yml", "cloud.yaml"):
        document = _read_mapping(env.path / name)
        if isinstance(document, dict):
            return document
    return None


def _cloud_template_documents(root: Path) -> list[dict]:
    documents = []
    for path in _template_files(root):
        if path.name not in _CLOUD_FILES:
            continue
        document = _read_mapping(path)
        if isinstance(document, dict):
            documents.append(document)
    return documents


def _inventory_and_passport(index: RepoIndex, env: EnvModel) -> tuple[dict, dict]:
    document = _read_mapping(env.path / "Inventory" / "env_definition.yml")
    inventory = document.get("inventory") if isinstance(document, dict) else None
    if not isinstance(inventory, dict):
        inventory = {}
    return inventory, _passport_cloud(index, env, inventory)


def _cloud_value(document: dict, key: str, fallback: str, default: str) -> str:
    if key not in document:
        return default
    raw = document.get(key)
    if raw is None or _text(raw) == "":
        return default
    return _scalar(document, key) or fallback


def _scalar(document: dict, key: str) -> str:
    if not isinstance(document, dict):
        return ""
    text = _text(document.get(key))
    if not text or _CONTEXT.search(text) or text in _SCHEMA_TYPES or text in _NON_VALUES:
        return ""
    return text


def _scheme(value: str) -> str:
    text = _text(value).lower()
    return text if text in _SCHEMES else ""


def _deploy_contexts(lines: list[str]) -> list[bool]:
    return [deploy for deploy, _service in _line_contexts(lines)]


def _line_contexts(lines: list[str]) -> list[tuple[bool, bool]]:
    stack: list[tuple[int, bool, str]] = []
    contexts: list[tuple[bool, bool]] = []
    for line in lines:
        stripped = line.lstrip(" ")
        if not stripped or stripped.startswith(_CONTROL):
            contexts.append(_context_flags(stack))
            continue
        indent = len(line) - len(stripped)
        while stack and indent <= stack[-1][0]:
            stack.pop()
        deploy, _service = _context_flags(stack)
        header = _HEADER.match(line)
        matched = _LINE.match(line)
        key = header.group("key") if header is not None else (matched.group("key") if matched else "")
        service = _service_source(stack, key)
        contexts.append((deploy, service or key == "deployerUrl"))
        if header is not None:
            stack.append((
                len(header.group("lead")),
                deploy or header.group("key") == "deployParameters",
                header.group("key"),
            ))
    return contexts


def _context_flags(stack: list[tuple[int, bool, str]]) -> tuple[bool, bool]:
    return any(flag for _, flag, _key in stack), False


def _service_source(stack: list[tuple[int, bool, str]], key: str) -> bool:
    leaf = key.rsplit(".", 1)[-1]
    return any(leaf in _SERVICE_BLOCKS.get(block, ()) for _indent, _deploy, block in stack)


def _add_template_variables(facts: list[_Fact], variables) -> None:
    if not isinstance(variables, dict):
        return
    for key, value in variables.items():
        name = _text(key)
        if not name or not re.fullmatch(r"[A-Za-z_][\w.-]*", name):
            continue
        _add(
            facts, kind="variable", label="an additional template variable",
            expression=f"{{{{ current_env.additionalTemplateVariables.{name} }}}}",
            value=value, keys=frozenset({name}), rank=2,
        )


def _protocol(inventory: dict, passport: dict) -> str:
    cluster_url = _text(inventory.get("clusterUrl"))
    if cluster_url:
        return (urlsplit(cluster_url).scheme or "").upper()
    return _text(passport.get("CLOUD_PROTOCOL")).upper()


def _cmdb_url(index: RepoIndex, env: EnvModel, deployer: str) -> str:
    if not deployer:
        return ""
    env_file = _first_deployer_file(env)
    if env_file is not None:
        url = _deployer_url(_read_mapping(env_file), deployer)
        if url:
            return url
    for name in ("deployer.yml", "deployer.yaml"):
        url = _deployer_url(_read_mapping(index.root / "configuration" / name), deployer)
        if url:
            return url
    return ""


def _first_deployer_file(env: EnvModel) -> Path | None:
    for base in (env.path.parent, env.path):
        for folder in _DEPLOYER_DIRS:
            directory = base / folder
            if directory.is_symlink() or not directory.is_dir():
                continue
            for name in _DEPLOYER_FILES:
                path = directory / name
                if path.is_file() and not path.is_symlink() and ".git" not in path.parts:
                    return path
    return None


def _deployer_url(document: dict | None, deployer: str) -> str:
    if not isinstance(document, dict):
        return ""
    entry = document.get(deployer)
    if not isinstance(entry, dict):
        return ""
    return _text(entry.get("deployerUrl"))


def _add_when_different(facts: list[_Fact], current: str, **kwargs) -> None:
    if _text(kwargs.get("value")) == _text(current):
        return
    _add(facts, rank=1, **kwargs)


def _add(
    facts: list[_Fact], *, kind: str, label: str, expression: str, value, keys: frozenset[str], rank: int,
    deploy_only: bool = False,
) -> None:
    text = _text(value)
    if not _usable(text, kind):
        return
    facts.append(_Fact(
        kind=kind, label=label, expression=expression, value=text, keys=keys, rank=rank, deploy_only=deploy_only,
    ))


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


def _cluster_url_parts(url: str):
    """Return the parsed cluster URL, or None when the port is not a number."""
    if not url:
        return None
    parts = urlsplit(url)
    try:
        parts.port
    except ValueError:
        return None
    return parts


def _cluster_endpoint(inventory: dict, passport: dict) -> tuple[str, str, str]:
    parts = _cluster_url_parts(_text(inventory.get("clusterUrl")))
    if parts is not None:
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
    if not value or value in _SCHEMA_TYPES or value in _NON_VALUES:
        return False
    if value.lower() in _GENERIC and kind not in {"protocol", "scheme"}:
        return False
    if _CONTEXT.search(value):
        return False
    if kind == "port":
        return value.isdigit()
    if kind == "protocol":
        return value in {"HTTP", "HTTPS"}
    if kind == "scheme":
        return value in _SCHEMES
    return len(value) >= 2


def _in_scope(root: Path, path: Path) -> bool:
    try:
        relative = path.relative_to(root)
    except ValueError:
        return False
    return bool(relative.parts) and relative.parts[0] in _ROOTS


def _match(facts: dict[str, tuple[_Fact, ...]], leaf: str, value: str, deploy: bool) -> _Fact | None:
    if deploy and leaf == "CLOUD_API_PORT":
        return None
    found = [
        fact for fact in facts.get(value, ())
        if leaf in fact.keys and (deploy or not fact.deploy_only)
    ]
    if not found:
        return None
    if deploy:
        preferred = [fact for fact in found if fact.deploy_only]
        if preferred:
            found = preferred
    return min(found, key=_fact_order)


def _fact_order(fact: _Fact) -> tuple:
    private = 1 if "PRIVATE" in fact.expression or "privateUrl" in fact.expression else 0
    return (fact.rank, private, fact.expression)


def _content_match(
    facts: dict[str, tuple[_Fact, ...]], path: Path, leaf: str, value: str, deploy: bool, service: bool,
) -> _Fact | None:
    """Match a template literal by value when the key is not a known slot."""
    if service or leaf == "deployerUrl":
        return None
    slotted = _match(facts, leaf, value, deploy)
    if slotted is not None or not facts:
        return slotted
    if deploy and leaf == "CLOUD_API_PORT":
        return None
    if leaf in _IDENTITY_KEYS and not _object_name_fact(path, leaf):
        return None
    found = [
        fact for fact in facts.get(value, ())
        if _content_fact_allowed(fact, path, leaf, deploy)
    ]
    if not found:
        return None
    if deploy:
        preferred = [fact for fact in found if fact.deploy_only]
        if preferred:
            found = preferred
    return min(found, key=_fact_order)


def _content_fact_allowed(fact: _Fact, path: Path, leaf: str, deploy: bool) -> bool:
    if fact.deploy_only and not deploy:
        return False
    if fact.kind in {"port", "variable"}:
        return False
    if fact.kind in {"scheme", "service"} and not deploy:
        return False
    wanted = _object_name_fact(path, leaf)
    return wanted is None or fact.kind == wanted


def _object_name_fact(path: Path, leaf: str) -> str | None:
    if leaf != "name":
        return None
    if path.name in _CLOUD_FILES:
        return "cloud"
    if path.name in _TENANT_FILES:
        return "tenant"
    return None


def _nested_content(
    facts: dict[str, tuple[_Fact, ...]], leaf: str, value: str, deploy: bool, service: bool,
) -> tuple[_Fact, str] | None:
    if service or leaf in _MACRO_SOURCE_KEYS or leaf in {"publicUrl", "deployerUrl"}:
        return None
    chosen: tuple[int, int, str, _Fact, str] | None = None
    for group in facts.values():
        for fact in group:
            if fact.kind not in {"host", "service"}:
                continue
            if fact.deploy_only and not deploy:
                continue
            if fact.kind == "service" and not deploy:
                continue
            token = fact.expression
            if deploy:
                replacement = _deploy_token(facts, fact)
                if replacement:
                    token = replacement
            replaced = _replace_nested_text(value, fact.value, token)
            if not replaced:
                continue
            rank = (len(fact.value), 0 if fact.deploy_only else 1, fact.expression)
            candidate = (-rank[0], rank[1], rank[2], fact, replaced)
            if chosen is None or candidate[:3] < chosen[:3]:
                chosen = candidate
    if chosen is None:
        return None
    return chosen[3], chosen[4]


def _deploy_token(facts: dict[str, tuple[_Fact, ...]], fact: _Fact) -> str:
    for group in facts.values():
        for item in group:
            if item.deploy_only and item.value == fact.value and item.kind == fact.kind:
                return item.expression
    return ""


def _replace_nested_text(value: str, fact_value: str, token: str) -> str:
    if not value or not fact_value or not token or value == fact_value:
        return ""
    pattern = re.compile(rf"(?<![A-Za-z0-9-]){re.escape(fact_value)}(?![A-Za-z0-9.-])")
    replaced, count = pattern.subn(token, value)
    return replaced if count else ""


def _finding(
    path: Path, line_number: int, line: str, facts: dict[str, tuple[_Fact, ...]], deploy: bool,
    service: bool = False,
) -> Finding | None:
    matched = _LINE.match(line)
    if matched is None:
        return None
    key = matched.group("key")
    leaf = key.rsplit(".", 1)[-1]
    value = _literal(matched.group("rest"))
    if value is None or _CONTEXT.search(value) or value in _SCHEMA_TYPES or value in _NON_VALUES:
        return None
    nested = None
    if facts:
        fact = _content_match(facts, path, leaf, value, deploy, service)
        if fact is None:
            nested = _nested_content(facts, leaf, value, deploy, service)
            if nested is None:
                return None
            fact, expression = nested
            kind, label = fact.kind, fact.label
        else:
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
    verb = "contains" if nested else "repeats"
    hint = f"Replace it with {expression}."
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
        message=f"**{key}** {verb} {label}.\n\nValue: {_shown(value)}",
        hint=hint,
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
