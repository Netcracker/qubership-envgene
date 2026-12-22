import json
import os
import tempfile
from pathlib import Path

from envgene.instance import artifact_resolver
from envgene.instance.registry_models import FileExtension, Credentials, Registry, Application
from build_env.render_config_env import render_obj_by_context, Context
from envgene.instance.environment import getEnvDefinition, getAppDefinitionPath
from envgene.creds.macros import fetch_cred_value
from envgene.yaml.io import openYaml, get_or_create_nested_yaml_attribute
from envgene.common.env import getenv_with_error
from envgene.common.logging import logger
from envgene.files.ops import unpack_archive
from envgene.creds.macros import get_cred_config
from envgene.instance.environment import NamespaceRole
from envgene.yaml.io import get_nested_yaml_attribute_or_fail


def parse_artifact_appver(env_definition: dict, attribute_str: str) -> list[str]:
    try:
        get_nested_yaml_attribute_or_fail(env_definition, attribute_str)
        exists = True
    except ValueError:
        exists = False
    appver = str(get_or_create_nested_yaml_attribute(env_definition, attribute_str, ""))

    if exists and not appver:
        raise ValueError(f"{attribute_str} is empty or missing from env_definition: {env_definition}")
    logger.info(f"Artifact version in {attribute_str}: {appver}")
    return appver.split(":")



def get_registry_creds(registry: Registry, cred_config: dict) -> Credentials:
    cred_id = registry.credentials_id
    if cred_id:
        username = cred_config[cred_id]['data'].get('username')
        password = cred_config[cred_id]['data'].get('password')
        if username is None or password is None:
            raise ValueError(
                f"Registry {registry.name} credentials incomplete: username={username}, password={password}")
        return Credentials(username=username, password=password)
    return None


def parse_maven_coord_from_dd(dd_config: dict) -> tuple[str, str, str]:
    artifact_str = dd_config['configurations'][0]['artifacts'][0].get('id')
    return artifact_str.split(':')


def read_dd(local_path: str) -> dict:
    with open(local_path, encoding="utf-8") as file:
        return json.load(file)


def template_coordinates_from_dd(dd_config: dict, dd_url: str) -> tuple[str, str, str]:
    group_id, artifact_id, version = parse_maven_coord_from_dd(dd_config)
    logger.info(f"Parsed maven coordinates: group_id={group_id}, artifact_id={artifact_id}, version={version} from dd")
    if not all([group_id, artifact_id, version]):
        raise ValueError(f"Invalid maven coordinates from deployment descriptor {dd_url}")
    return group_id, artifact_id, version


def resolved_or_requested(version: str, resolved_version: str | None) -> str:
    return resolved_version if "-SNAPSHOT" in version and resolved_version else version


# logic resolving template by artifact definition
def resolve_artifact_new_logic(app_def: Application, app_version: str, template_unpack_dir: str,
                               env_creds: dict = None) -> str:
    with tempfile.TemporaryDirectory() as download_dir:
        try:
            dd = artifact_resolver.resolve_and_download(app_def, app_version, FileExtension.JSON.value, download_dir,
                                                        env_creds)
        except ValueError as e:
            logger.warning(f"Deployment descriptor of the environment template was not resolved: {e}")
            dd = None
        if dd:
            logger.info("Loading environment template artifact info from deployment descriptor...")
            dd_url = dd.source.source_url
            logger.info(f"Resolved deployment descriptor URL: {dd_url}")
            resolved_version = resolved_or_requested(app_version, dd.source.resolved_version)
            dd_config = read_dd(dd.local_target_path)
            group_id, artifact_id, version = template_coordinates_from_dd(dd_config, dd_url)
            repo_url = dd_config.get("configurations", [{}])[0].get("maven_repository")
            if not repo_url:
                repo_url = f"{app_def.registry.maven_config.repository_domain_name}{dd.source.repository.value}"
                logger.info(f"building repo url from the repo name : {repo_url}")
            template_url, _, template_zip_path = artifact_resolver.resolve_in_repository(
                repo_url, group_id, artifact_id, version, FileExtension.ZIP.value, download_dir,
                application=app_def, env_creds=env_creds)
        else:
            logger.info("Loading environment template artifact from zip directly...")
            try:
                zip_download = artifact_resolver.resolve_and_download(app_def, app_version, FileExtension.ZIP.value,
                                                                      download_dir, env_creds)
            except artifact_resolver.ArtifactNotFoundError as e:
                raise artifact_resolver.ArtifactNotFoundError(
                    f"Environment template was not found for {app_def.name}:{app_version}: {e}") from e
            template_url = zip_download.source.source_url
            template_zip_path = zip_download.local_target_path
            resolved_version = resolved_or_requested(app_version, zip_download.source.resolved_version)
        logger.info(f"Environment template url has been resolved: {template_url}")
        unpack_archive(template_zip_path, template_unpack_dir)
        return resolved_version


def render_creds() -> dict:
    cred_config = get_cred_config()
    context = Context()
    context.env_vars.update(dict(os.environ))
    rendered = render_obj_by_context(cred_config, context)
    if rendered:
        logger.info("Credentials rendered successfully")
    return rendered


# logic resolving template by exact coordinates and repo, deprecated
def resolve_artifact_old_logic(env_definition: dict, template_unpack_dir: str, cred_config: dict, registry_dict: dict) -> str:
    template_artifact = env_definition['envTemplate']['templateArtifact']
    artifact_info = template_artifact['artifact']

    group_id = artifact_info['group_id']
    artifact_id = artifact_info['artifact_id']
    dd_version = artifact_info['version']
    dd_repo_type = template_artifact.get('repository')
    repo_type = template_artifact['templateRepository']
    registry_name = template_artifact['registry']

    registry = registry_dict[registry_name]
    repo_url = registry.get(repo_type)
    dd_repo_url = registry.get(dd_repo_type)

    repository_username = fetch_cred_value(registry.get("username"), cred_config)
    repository_password = fetch_cred_value(registry.get("password"), cred_config)
    credentials = (repository_username, repository_password) if repository_username and repository_password else None

    with tempfile.TemporaryDirectory() as download_dir:
        try:
            dd_url, dd_resolved_version, dd_path = artifact_resolver.resolve_in_repository(
                dd_repo_url, group_id, artifact_id, dd_version, FileExtension.JSON.value, download_dir,
                credentials=credentials)
        except ValueError as e:
            logger.warning(f"Deployment descriptor of the environment template was not resolved: {e}")
            dd_url = None
        if dd_url:
            logger.info(f"Deployment descriptor url for environment template has been resolved: {dd_url}")
            resolved_version = resolved_or_requested(dd_version, dd_resolved_version)
            group_id, artifact_id, version = template_coordinates_from_dd(read_dd(dd_path), dd_url)
            template_url, _, template_zip_path = artifact_resolver.resolve_in_repository(
                repo_url, group_id, artifact_id, version, FileExtension.ZIP.value, download_dir,
                credentials=credentials)
        else:
            logger.info("Loading environment template artifact from zip directly...")
            template_url, zip_resolved_version, template_zip_path = artifact_resolver.resolve_in_repository(
                repo_url, group_id, artifact_id, dd_version, FileExtension.ZIP.value, download_dir,
                credentials=credentials)
            resolved_version = resolved_or_requested(dd_version, zip_resolved_version)
        logger.info(f"Environment template url has been resolved: {template_url}")
        unpack_archive(template_zip_path, template_unpack_dir)
        return resolved_version


def process_env_template() -> dict:
    env_definition = getEnvDefinition()

    appvers = {
        NamespaceRole.COMMON: parse_artifact_appver(env_definition, 'envTemplate.artifact'),
        NamespaceRole.ORIGIN: parse_artifact_appver(env_definition, 'envTemplate.bgNsArtifacts.origin'),
        NamespaceRole.PEER: parse_artifact_appver(env_definition, 'envTemplate.bgNsArtifacts.peer'),
    }

    resolved = {}
    project_dir = getenv_with_error('CI_PROJECT_DIR')
    cred_config = render_creds()

    for template_type, appver in appvers.items():
        if template_type == NamespaceRole.COMMON:
            template_unpack_dir = f'{project_dir}/tmp'
        else:
            template_unpack_dir = f'{project_dir}/tmp/{template_type}'

        if not (len(appver) >= 2 and bool(appver[0]) and bool(appver[1])):
            if template_type != NamespaceRole.COMMON:
                continue
            registry_dict = openYaml(Path(f"{project_dir}/configuration/registry.yml"))

            logger.info('Using template resolving old logic')
            resolved[template_type] = resolve_artifact_old_logic(env_definition, template_unpack_dir, cred_config, registry_dict)
            continue

        app_name, app_version = appver[0], appver[1]
        artifact_path = getAppDefinitionPath(project_dir, app_name)
        if not artifact_path:
            raise FileNotFoundError(f"No artifact definition file found for {app_name}")
        app_def = Application.model_validate(openYaml(artifact_path))

        logger.info(f'Use template resolving new logic for {appver}')
        resolved[template_type] = resolve_artifact_new_logic(app_def, app_version, template_unpack_dir, cred_config)

    return resolved
