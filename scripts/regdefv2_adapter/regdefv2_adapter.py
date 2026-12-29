import os

from artifact_searcher.auth_resolver import (
    AUTH_METHOD_ANONYMOUS, AUTH_METHOD_SECRET, AUTH_METHOD_SERVICE_ACCOUNT, CRED_FIELD_PASSWORD, CRED_FIELD_SECRET, CRED_FIELD_USERNAME,
)

from envgene.creds.macros import (CRED_VALUE_TYPE_PASSWORD, CRED_VALUE_TYPE_SECRET, CRED_VALUE_TYPE_USERNAME,
                                  expand_cred_macro_and_return_value, mask_sensitive, register_extra_creds)
from envgene.core.paths import PUBREG_PARAMS_FILENAME, getEnvCredentialsPath, pubreg_transient_dir, render_workspace_dir
from envgene.yaml.io import openYaml
from envgene.crypto.cred_store import current_cred_store
from envgene.instance.environment import get_current_env_dir_from_env_vars
from envgene.instance.config import REGDEFS_DIRNAME, appregdef_lookup_dirs
from envgene.files.ops import find_yaml_in_dirs
from envgene.creds.macros import CRED_FIELD_DATA
from envgene.common.logging import logger

from build_env.render_config_env import EnvGenerator, build_minimal_render_context
from envgene.yaml.io import write_yaml_file
from envgene.yaml.schema import validate_yaml_by_scheme_or_fail

MAVEN_PROVIDER = "MAVEN_PROVIDER"
PUBLIC_CLOUD_PROVIDERS = ("aws", "gcp")

TRANSIENT_CRED_ID = "transient-pub-reg-creds"
AUTH_CONFIG_KEY = "pub-reg-auth"

REGISTRY_AUTH_PARAM_PREFIXES = ("PUB_REG_", "NON_PUB_REG_")
HELM_MAP_REPOSITORIES = "HELM_MAP_REPOSITORIES"
REGISTRY_AUTH_PARAM_NAMES = (MAVEN_PROVIDER,)

V2_MAVEN_CONFIG_FIELDS = (
    "repositoryDomainName",
    "targetSnapshot",
    "targetStaging",
    "targetRelease",
    "snapshotGroup",
    "releaseGroup",
)

V2_SECTION_DOMAIN_PARAMS: dict[str, str | None] = {
    "helmConfig": HELM_MAP_REPOSITORIES,
    "helmAppConfig": HELM_MAP_REPOSITORIES,
    "goConfig": None,
    "npmConfig": None,
    "rawConfig": None,
}

_PUBREG_PROVIDER_AUTH_FIELDS: dict[str, dict[str, str]] = {
    "aws": {
        "PUB_REG_REGION": "awsRegion",
        "PUB_REG_DOMAIN": "awsDomain",
    },
    "gcp": {
        "PUB_REG_PROJECT": "gcpRegProject",
        "PUB_REG_SA_EMAIL": "gcpRegSAEmail",
    },
}


def _validate_helm_map_repositories(e2e_parameters: dict) -> dict:
    helm_map = e2e_parameters.get(HELM_MAP_REPOSITORIES) or {}
    is_valid = isinstance(helm_map, dict) and all(
        isinstance(entry, dict) and isinstance(entry.get("url"), str) for entry in helm_map.values())
    if not is_valid:
        raise ValueError(f"{HELM_MAP_REPOSITORIES} in Cloud e2eParameters must map a Helm group repository name "
                         f"to an object with a string url, got: {helm_map!r}")
    return helm_map


def _resolve_pubreg_params(e2e_parameters: dict, env_dir: str) -> dict:
    env_creds = current_cred_store().load_decrypted(getEnvCredentialsPath(env_dir), allow_default=True)
    params = {}
    for key, value in e2e_parameters.items():
        is_registry_auth_param = key.startswith(REGISTRY_AUTH_PARAM_PREFIXES) or key in REGISTRY_AUTH_PARAM_NAMES
        if not isinstance(value, str) or not is_registry_auth_param:
            continue
        resolved = expand_cred_macro_and_return_value(key, value, env_creds).strip()
        if resolved:
            params[key] = resolved
    return params


def _require_pubreg_param(params: dict, param_name: str, maven_provider: str, auth_method: str) -> None:
    if not params.get(param_name):
        raise ValueError(f"{param_name} is required in Cloud e2eParameters "
                         f"for MAVEN_PROVIDER={maven_provider} and PUB_REG_METHOD={auth_method}")


def _validate_required_pubreg_params(params: dict, maven_provider: str, auth_method: str) -> None:
    if not auth_method:
        raise ValueError("PUB_REG_METHOD is required in Cloud e2eParameters for public cloud MAVEN_PROVIDER")

    if auth_method == AUTH_METHOD_ANONYMOUS:
        return

    if maven_provider == "aws" and auth_method == AUTH_METHOD_SECRET:
        _require_pubreg_param(params, "PUB_REG_KEY", maven_provider, auth_method)
        _require_pubreg_param(params, "PUB_REG_SECRET", maven_provider, auth_method)
        _require_pubreg_param(params, "PUB_REG_REGION", maven_provider, auth_method)
        _require_pubreg_param(params, "PUB_REG_DOMAIN", maven_provider, auth_method)
        _require_pubreg_param(params, "PUB_REG_REPOSITORY", maven_provider, auth_method)
        return

    if maven_provider == "gcp" and auth_method == AUTH_METHOD_SERVICE_ACCOUNT:
        _require_pubreg_param(params, "PUB_REG_SECRET", maven_provider, auth_method)


def _build_auth_config(params: dict, cred_id: str, maven_provider: str) -> dict:
    auth_method = params.get("PUB_REG_METHOD", "")
    auth_config = {
        "provider": maven_provider,
        "authMethod": auth_method,
    }
    if auth_method != AUTH_METHOD_ANONYMOUS:
        auth_config["authType"] = "longLived" if auth_method == AUTH_METHOD_SECRET else "shortLived"
        auth_config["credentialsId"] = cred_id
    for param_key, auth_key in _PUBREG_PROVIDER_AUTH_FIELDS.get(maven_provider, {}).items():
        value = params.get(param_key, "").strip()
        if value:
            auth_config[auth_key] = value
    return auth_config


def _resolve_section_domain(section: str, helm_map_repositories: dict, v1_data: dict) -> str | None:
    param_name = V2_SECTION_DOMAIN_PARAMS[section]
    if param_name is None:
        return v1_data.get("mavenConfig", {}).get("repositoryDomainName", "")
    group_repo = v1_data.get("helmAppConfig", {}).get("helmGroupRepoName", "")
    url = (helm_map_repositories.get(group_repo) or {}).get("url")
    if url:
        return url
    logger.warning(f"{param_name} has no url for {group_repo!r} in Cloud e2eParameters — "
                   f"{section}.repositoryDomainName not set in RegDef v2")
    return None


def _convert_v2_from_v1(v1_data: dict, auth_config: dict, helm_map_repositories: dict) -> dict:
    v1_maven = v1_data.get("mavenConfig", {})
    v2_maven = {key: v1_maven[key] for key in V2_MAVEN_CONFIG_FIELDS if key in v1_maven}
    v2_maven["authConfig"] = AUTH_CONFIG_KEY
    v2_data = {
        "version": "2.0",
        "name": v1_data["name"],
        "authConfig": {AUTH_CONFIG_KEY: auth_config},
        "mavenConfig": v2_maven,
    }
    if "dockerConfig" in v1_data:
        v2_data["dockerConfig"] = {**v1_data["dockerConfig"], "authConfig": AUTH_CONFIG_KEY}
    for section in V2_SECTION_DOMAIN_PARAMS:
        if section not in v1_data:
            continue
        v2_data[section] = {**v1_data[section], "authConfig": AUTH_CONFIG_KEY}
        domain = _resolve_section_domain(section, helm_map_repositories, v1_data)
        if domain is not None:
            v2_data[section]["repositoryDomainName"] = domain
    return v2_data




def run_regdefv2_adapter(ctx) -> None:
    env_dir = str(get_current_env_dir_from_env_vars())
    render_context_vars = build_minimal_render_context(ctx.env_name, ctx.cluster_name, env_dir, str(ctx.work_dir))
    e2e_parameters = EnvGenerator().render_cloud_e2e_parameters(
        ctx.env_name, render_context_vars, env_dir, render_workspace_dir(ctx.work_dir) / "parameters"
    )
    ctx.helm_map_repositories = _validate_helm_map_repositories(e2e_parameters)
    params = _resolve_pubreg_params(e2e_parameters, env_dir)

    maven_provider = params.get(MAVEN_PROVIDER, "").strip().lower()

    if not maven_provider:
        logger.info("MAVEN_PROVIDER not set in Cloud e2eParameters — skipping registry auth setup")
        return

    run_transient_dir = pubreg_transient_dir(ctx.work_dir)
    run_transient_dir.mkdir(parents=True, exist_ok=True)
    transient_pubreg_params_file = run_transient_dir / PUBREG_PARAMS_FILENAME
    regdef_v2_tmp_dir = run_transient_dir / REGDEFS_DIRNAME

    write_yaml_file(transient_pubreg_params_file, params)
    os.environ["LOCAL_PUBREG_FILE"] = str(transient_pubreg_params_file)
    logger.info(f"Registry auth parameters written to {transient_pubreg_params_file}")
    logger.debug(f"pubreg_params content: {mask_sensitive(params, keys_to_mask=(CRED_VALUE_TYPE_SECRET, CRED_VALUE_TYPE_PASSWORD, CRED_VALUE_TYPE_USERNAME, 'key'))}")

    if maven_provider not in PUBLIC_CLOUD_PROVIDERS:
        return

    logger.info(f"MAVEN_PROVIDER={maven_provider!r} — synthesizing transient RegDef v2 from committed v1")

    auth_method = params.get("PUB_REG_METHOD", "")
    access_key = params.get("PUB_REG_KEY")
    secret_key = params.get("PUB_REG_SECRET")
    _validate_required_pubreg_params(params, maven_provider, auth_method)

    source_regdefs_dirs = appregdef_lookup_dirs(ctx.work_dir, ctx.full_env_name)[REGDEFS_DIRNAME]
    regdef_v2_tmp_dir.mkdir(parents=True, exist_ok=True)
    for regdef_name in ctx.rendered_regdef_names:
        regdef_file = find_yaml_in_dirs(regdef_name, source_regdefs_dirs)
        v1_data = openYaml(regdef_file)

        if v1_data.get("version") == "2.0" or "authConfig" in v1_data:
            write_yaml_file(regdef_v2_tmp_dir / regdef_file.name, v1_data)
            logger.warning(f"{regdef_file.name}  already v2 — copied as-is. "
                           f"Deriving registry auth from registry v2 auth parameters is not  primary flow")
            continue

        file_auth_config = _build_auth_config(params, TRANSIENT_CRED_ID, maven_provider)

        v2_data = _convert_v2_from_v1(v1_data, file_auth_config, ctx.helm_map_repositories)
        validate_yaml_by_scheme_or_fail(input_yaml_content=v2_data, schema_name="regdef-v2.schema.json")
        write_yaml_file(regdef_v2_tmp_dir / regdef_file.name, v2_data)
        logger.info(f"Synthesized v2 for {regdef_file.name}")

    if auth_method != AUTH_METHOD_ANONYMOUS:
        if auth_method == AUTH_METHOD_SERVICE_ACCOUNT:
            cred_data = {CRED_FIELD_SECRET: secret_key}
        else:
            cred_data = {CRED_FIELD_USERNAME: access_key, CRED_FIELD_PASSWORD: secret_key}
        creds = {TRANSIENT_CRED_ID: {CRED_FIELD_DATA: cred_data}}
        register_extra_creds(creds)
        logger.info(f"Registered transient credential {TRANSIENT_CRED_ID!r}")
        logger.debug(f"transient creds content: {mask_sensitive(creds)}")
    ctx.transient_regdefs_dir = regdef_v2_tmp_dir
    logger.info(f"Transient public registry auth directory: {run_transient_dir}")
