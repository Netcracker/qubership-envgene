"""Environment of the instance repository: directories, env_definition.yml, passports, namespaces."""
import re
import warnings
from dataclasses import InitVar, dataclass, field
from enum import auto, StrEnum
from os import getenv
from pathlib import Path
from typing import overload
from ruyaml import CommentedMap
from ruyaml.scalarstring import DoubleQuotedScalarString
from os import path

from envgene.common.env import get_schema_dir, getenv_with_error
from envgene.common.logging import logger
from envgene.yaml.io import store_value_to_yaml
from envgene.core.paths import (DEFAULT_PASSPORT_DIR_NAME,
                                DEFAULT_PASSPORT_NAME, INV_GEN_CREDS_PATH, getEnvCredentialsPath,
                                getEnvDefinitionPath, get_env_instances_dir)
from envgene.creds.macros import mask_sensitive
from envgene.crypto.cred_store import current_cred_store
from envgene.files.ops import (check_dir_exists, check_file_exists, extractNameFromDir, extractNameFromFile,
                               getParentDirName)
from envgene.yaml.io import dump_as_yaml_format, findYamls, find_yaml_file, openYaml, write_yaml_file, yaml
from envgene.yaml.schema import validate_yaml_by_scheme_or_fail


BUILD_ENV_TAG = "BUILD_ENV"


CMDB_IMPORT_TAG = "CMDB_IMPORT"


TEMPLATE_DIR_PATTERN = re.compile(r'/from_(\w+_)?template/')


def find_env_instances_dir(env_name, instances_dir):
    logger.debug(f"Searching for directory {env_name} in {instances_dir}")
    dirPointer = Path(instances_dir)
    dirList = list(dirPointer.rglob(f"{env_name}/Inventory"))
    logger.debug(f"Search results: {dump_as_yaml_format(dirList)}")
    if len(dirList) > 1:
        logger.error(f"Duplicate directories for {env_name} found in {instances_dir}: \n\t" + ",\n\t".join(
            str(x) for x in dirList))
        raise ReferenceError(
            f"Duplicate directories for {env_name} found. Please specify env name with environment folder e.g. sdp-dev/{env_name}.")
    for dir in dirList:
        if dir.is_dir():
            return str(dir.parent)
    logger.error(f"Directory for {env_name} is not found in {instances_dir}")
    raise ReferenceError(f"Can't find directory for {env_name}")


@overload
def getenv_and_log(name: str) -> None | str: ...


@overload
def getenv_and_log(name: str, default: str) -> str: ...


def getenv_and_log(name, *args, **kwargs):
    var = getenv(name, *args, **kwargs)
    logger.info(f"{name}: {var}")
    return var


def get_current_env_dir_from_env_vars() -> Path:
    instances_dir = getenv_with_error('CI_PROJECT_DIR')
    env_name = getenv_with_error('FULL_ENV_NAME')
    env_dir_path = Path(f"{instances_dir}/environments/{env_name}")
    logger.debug(env_dir_path)
    return env_dir_path


def check_environment_is_valid_or_fail(environment_name, cluster_name, instances_dir, skip_env_definition_check=False,
                                       validate_env_definition_by_schema=False, schemas_dir=""):
    env_dir = get_env_instances_dir(environment_name, cluster_name, instances_dir)
    # check that environment directory exists
    if not check_dir_exists(env_dir):
        logger.error(
            f"Directory for environment '{cluster_name}/{environment_name}' does not exist in: {instances_dir}. We tried to find it in the following path: {env_dir}")
        raise ReferenceError(f"Validation of environment folder '{env_dir}' failed. See logs above.")
    # check that env_definition yaml exists
    env_definition_path = f"{env_dir}/Inventory/env_definition.yml"
    if skip_env_definition_check:
        logger.info("Validation of env_definition is skipped")
        logger.info(f"Environment {cluster_name}/{environment_name} validation is successful")
        return
    if not check_file_exists(env_definition_path):
        logger.error(
            f"Env_definition.yml is not found in path '{env_definition_path}' for environment {cluster_name}/{environment_name}. Please specify correct env_definition.yml in '{cluster_name}/{environment_name}/Inventory' folder")
        raise ReferenceError(f"Validation of environment folder '{env_dir}' failed. See logs above.")
    if validate_env_definition_by_schema:
        check_env_definition_is_valid_or_fail(env_definition_path, schemas_dir)
    logger.info(f"Environment {cluster_name}/{environment_name} validation is successful")


def check_env_definition_is_valid_or_fail(env_definition_path, schemas_dir):
    if not schemas_dir:
        schemas_dir = get_schema_dir()
    try:
        validate_yaml_by_scheme_or_fail(
            env_definition_path,
            schema_name="env-definition.schema.json",
            schemas_dir=schemas_dir,
        )
    except ValueError:
        raise ValueError(f"Validation of env_definition in '{env_definition_path} failed. See logs above'") from None


def getTemplateArtifactName(env_definition_yaml):
    if "artifact" in env_definition_yaml["envTemplate"]:
        artifact = env_definition_yaml["envTemplate"]["artifact"]
        return artifact.split(":")[0]
    else:
        gav = env_definition_yaml["envTemplate"]["templateArtifact"]["artifact"]
        return gav["artifact_id"]


def getEnvDefinition(env_dir=None):
    env_dir = env_dir or get_current_env_dir_from_env_vars()
    env_definition_path = getEnvDefinitionPath(env_dir)
    if not check_file_exists(env_definition_path):
        raise ReferenceError(f"Environment definition for env {env_dir} is not found in {env_definition_path}")
    env_definition_yaml = openYaml(env_definition_path)
    if 'inventory' not in env_definition_yaml:
        logger.warning(f"'inventory' section is not found in env_definition.yml for env {env_dir}. Adding empty 'inventory' section to avoid errors in plugins.")
        env_definition_yaml['inventory'] = {}
    return env_definition_yaml


def fill_missing_environment_name(env_definition: dict, fallback_name: str) -> dict:
    inventory = env_definition.setdefault("inventory", {})
    if inventory.get("environmentName") or not fallback_name:
        return env_definition

    logger.info(f"inventory.environmentName is not set, deriving it from '{fallback_name}'")
    inventory["environmentName"] = fallback_name
    return env_definition


def getEnvCredentials(env_dir):
    envCredentialsPath = getEnvCredentialsPath(env_dir)
    if not check_file_exists(envCredentialsPath):
        logger.error(f"Credentials for env {env_dir} are not found in {envCredentialsPath}")
        raise ReferenceError(f"Credentials for env {env_dir} are not found. See logs above.")
    credYaml = current_cred_store().load_decrypted(envCredentialsPath)
    return credYaml


def getAppDefinitionPath(base_path, template_name):
    path_without_extension = f"{base_path}/configuration/artifact_definitions/{template_name}"
    yaml_path = f"{path_without_extension}.yaml"
    yml_path = f"{path_without_extension}.yml"
    if check_file_exists(yml_path):
        return yml_path
    else:
        return yaml_path


def getTemplateVersionFromEnvDefinition(env_definition_yaml):
    return env_definition_yaml["generatedVersions"]["generateEnvironmentLatestVersion"]


def getTemplateLatestSnapshotVersion(env_definition_yaml):
    return env_definition_yaml["env_template_latest_snapshot_version"]


def update_generated_versions(env_dir, stage_tag, template_version=""):
    comment = "This value is automatically generated during job run."
    env_definition_yaml = getEnvDefinition(env_dir)
    if "generatedVersions" not in env_definition_yaml:
        versionsYaml = yaml.load("{}")
        env_definition_yaml["generatedVersions"] = versionsYaml
    else:
        versionsYaml = env_definition_yaml["generatedVersions"]
    if "envTemplate" in env_definition_yaml and "artifact" in env_definition_yaml["envTemplate"]:
        artifact = env_definition_yaml["envTemplate"]["artifact"]
        artifact_id = artifact.split(":")[0]
    else:
        artifact_id = None
    if stage_tag == BUILD_ENV_TAG:
        version = DoubleQuotedScalarString(template_version)
        if isinstance(version, str) and not isinstance(version, DoubleQuotedScalarString):
            version = DoubleQuotedScalarString(version)
        if artifact_id and artifact_id.strip():
            version = DoubleQuotedScalarString(f"{artifact_id}:{version}")
        store_value_to_yaml(versionsYaml, "generateEnvironmentLatestVersion", version, comment)
    elif stage_tag == CMDB_IMPORT_TAG and "generateEnvironmentLatestVersion" in versionsYaml:
        version = versionsYaml["generateEnvironmentLatestVersion"]
        store_value_to_yaml(versionsYaml, "cmdbImportLatestVersion", version, comment)
    else:
        version = "UNDEFINED"
    env_definition_path = getEnvDefinitionPath(env_dir)
    write_yaml_file(env_definition_path, env_definition_yaml)
    logger.info(f"Generated version {version} updated for stage tag {stage_tag} in environment {env_definition_path}")


def extract_namespace_from_application_path(app_yaml_path):
    file_path_posix = Path(app_yaml_path).as_posix()
    pattern = r'^.+/Namespaces/(.+)/Applications/.+$'
    return re.sub(pattern, r'\1', file_path_posix)


def extract_namespace_from_namespace_path(namespace_yaml_path):
    file_path_posix = Path(namespace_yaml_path).as_posix()
    pattern = r'^.+/Namespaces/(.+)/.+$'
    return re.sub(pattern, r'\1', file_path_posix)


def contains_cyrillic(text):
    return bool(re.search(r'[а-яА-Я]', text))


def check_for_cyrillic(data, filename, path=''):
    error_found = False
    if isinstance(data, dict):
        for key, value in data.items():
            if contains_cyrillic(key):
                logger.error(f"Cyrillic character found in key '{key}' in file '{filename}'")
                error_found = True
            if isinstance(value, (dict, list)):
                if check_for_cyrillic(value, filename, path=f"{path}/{key}"):
                    error_found = True
            elif isinstance(value, str) and contains_cyrillic(value):
                logger.error(f"Cyrillic character found in value '{value}' in file '{filename}' at path '{path}/{key}'")
                error_found = True
    elif isinstance(data, list):
        for index, item in enumerate(data):
            if isinstance(item, (dict, list)):
                if check_for_cyrillic(item, filename, path=f"{path}[{index}]"):
                    error_found = True
            elif isinstance(item, str) and contains_cyrillic(item):
                logger.error(
                    f"Cyrillic character found in list item '{item}' in file '{filename}' at path '{path}[{index}]'")
                error_found = True
    return error_found


def get_cluster_name_from_full_name(env):
    return env.split('/')[0].strip()


def get_environment_name_from_full_name(env):
    return env.split('/')[1].strip()


def find_cloud_passport_definition(env_instances_dir, instances_dir, env_definition):
    # trying to get explicit passport name from env_definition
    cloud_passport_file_name = ""
    if ("cloudPassport" in env_definition["inventory"]):
        cloud_passport_file_name = env_definition["inventory"]["cloudPassport"]
    if (cloud_passport_file_name):
        return str(find_passport_by_env_definition(cloud_passport_file_name, env_instances_dir, instances_dir))
    else:
        cloudDir = getParentDirName(env_instances_dir + "/")
        logger.info(
            f"Explicit name of cloud passport is not defined. Trying to find by directory in cloud dir {cloudDir}.")
        # trying to search passport by cloud name (cloud dir name)
        cloudDirName = extractNameFromDir(cloudDir)
        passportFilePath = findPassportInDefaultDirByName(cloudDir, cloudDirName)
        if passportFilePath:
            return passportFilePath
        # trying to find passport by default passport name
        return findPassportInDefaultDirByName(cloudDir, DEFAULT_PASSPORT_NAME)


def find_passport_by_env_definition(cloud_passport_name, env_dir, instances_dir) -> Path:
    levels = [
        Path(env_dir) / "Inventory",
        Path(env_dir).parent,
        Path(instances_dir),
    ]

    passport_dir_names = ["cloud-passport", "cloud-passports"]

    shared_passport_paths = [level / name for level in levels for name in passport_dir_names]

    for p in shared_passport_paths:
        found_path = find_yaml_file(p, cloud_passport_name, recursively=True)
        if found_path:
            logger.info(f"Cloud passport with key '{cloud_passport_name}' found in '{found_path}'")
            return found_path

    raise FileNotFoundError(f"Cloud passport with key '{cloud_passport_name}' not found.")


def findPassportInDefaultDirByName(env_instances_dir, passport_name):
    logger.debug(
        f"Searching for yaml with pattern '{DEFAULT_PASSPORT_DIR_NAME}/{passport_name}.y' in {env_instances_dir}")
    passportFiles = findYamls(env_instances_dir, f"{DEFAULT_PASSPORT_DIR_NAME}/{passport_name}.y",
                              notPattern="redentials/")
    if len(passportFiles) == 1:
        yamlPath = passportFiles[0]
        logger.info(f"Cloud passport file for {env_instances_dir} with name {passport_name} found in: {yamlPath}")
        return yamlPath
    elif len(passportFiles) > 1:
        logger.error(
            f"More than one passport files found for env {env_instances_dir} with name {passport_name}:\n{dump_as_yaml_format(passportFiles)}")
        raise ReferenceError(
            f"More than one passport files found for env {env_instances_dir} with name {passport_name}. See logs above.")
    else:
        logger.info(f"Cloud passport for env {env_instances_dir} with name {passport_name} is not found. ")
        return ""


def find_cloud_name_from_passport(source_env_dir, all_instances_dir, env_definition):
    # checking if inventory is related to cloud passport
    cloudPassportFileName = ""
    # if passport name is defined in env_definition than using it
    if ("cloudPassport" in env_definition["inventory"]):
        cloudPassportFileName = env_definition["inventory"]["cloudPassport"]
        logger.info(f"Got cloud name from env_definition passport {cloudPassportFileName}")
    cloudPassportFile = find_cloud_passport_definition(source_env_dir, all_instances_dir, env_definition)
    if cloudPassportFile:
        if f"{DEFAULT_PASSPORT_DIR_NAME}/{DEFAULT_PASSPORT_NAME}.y" in cloudPassportFile:
            cloudName = extractNameFromDir(getParentDirName(cloudPassportFile))
            logger.info(f"Got cloud name {cloudName} from environment directory {source_env_dir}")
            return cloudName
        else:
            cloudPassportFileName = extractNameFromFile(cloudPassportFile)
            logger.info(f"Cloud name '{cloudPassportFileName}' got from cloud passport file: {cloudPassportFile}")
            return cloudPassportFileName
    else:
        return ""


class NamespaceRole(StrEnum):
    COMMON = auto()
    ORIGIN = auto()
    PEER = auto()


def parse_bg_ns_target(raw: str | None) -> NamespaceRole | None:
    if raw is None or str(raw).strip() == "":
        return None
    normalized = str(raw).strip().lower()
    if normalized == "origin":
        return NamespaceRole.ORIGIN
    if normalized == "peer":
        return NamespaceRole.PEER
    raise ValueError("BG_NS_TARGET must be 'origin' or 'peer', got '%s'" % raw)


def get_namespace_role(ns_name: str, bgd_object: dict | None = None) -> NamespaceRole:
    if bgd_object is None:
        bgd_object = get_bgd_object()
    roles = {
        bgd_object.get('originNamespace', {}).get('name'): NamespaceRole.ORIGIN,
        bgd_object.get('peerNamespace', {}).get('name'): NamespaceRole.PEER,
    }
    return roles.get(ns_name, NamespaceRole.COMMON)


@dataclass
class NamespaceFile:
    path: Path
    name: str
    postfix: str = field(init=False)
    definition_path: Path = field(init=False)
    role: NamespaceRole = field(init=False)
    bgd: InitVar[dict | None] = None

    def __post_init__(self, bgd: dict | None):
        self.definition_path = self.path.joinpath('namespace.yml')
        self.postfix = self.path.name
        self.role = get_namespace_role(self.name, bgd)


def get_namespaces_path(env_dir: Path | None = None) -> Path:
    env_dir = env_dir or get_current_env_dir_from_env_vars()
    namespaces_path = env_dir.joinpath('Namespaces')
    logger.debug(namespaces_path)
    return namespaces_path


def get_bgd_path(env_dir: Path | None = None) -> Path:
    env_dir = env_dir or get_current_env_dir_from_env_vars()
    bgd_path = env_dir.joinpath('bg_domain.yml')
    logger.debug(bgd_path)
    return bgd_path


def get_bgd_object(env_dir: Path | None = None) -> CommentedMap:
    bgd_path = get_bgd_path(env_dir)
    bgd_object = openYaml(bgd_path, allow_default=True)
    logger.debug(bgd_object)
    return bgd_object


def get_namespaces(env_dir: Path | None = None) -> list[NamespaceFile]:
    namespaces_path = get_namespaces_path(env_dir)
    if not check_dir_exists(str(namespaces_path)):
        return []
    namespace_paths = [p for p in namespaces_path.iterdir() if p.is_dir()]
    bgd = get_bgd_object(env_dir)
    namespaces = [NamespaceFile(path=p, name=openYaml(p / 'namespace.yml', safe_load=True)['name'], bgd=bgd) for p in namespace_paths]
    logger.debug(namespaces)
    return namespaces


def get_namespace_map_from_instance(env_dir: Path | None = None) -> dict:
    """The namespace map of the committed Environment Instance, in the shape the template render gives:
    deployPostfix -> name, or deployPostfix -> {origin, peer} for a Blue-Green pair."""
    namespace_map: dict = {}
    for ns in get_namespaces(env_dir):
        if ns.role in (NamespaceRole.ORIGIN, NamespaceRole.PEER):
            side = ns.role.name.lower()
            postfix = ns.postfix.removesuffix(f"-{side}")
            namespace_map.setdefault(postfix, {})[side] = ns.name
        else:
            namespace_map[ns.postfix] = ns.name
    return namespace_map


def get_template_dirs(base_dir: str | None = None) -> dict[NamespaceRole, str]:
    base_dir = base_dir if base_dir else getenv_with_error('CI_PROJECT_DIR')
    result = {}
    result[NamespaceRole.COMMON] = f"{base_dir}/tmp/templates"
    origin_template_path = f"{base_dir}/tmp/origin/templates"
    if check_dir_exists(origin_template_path):
        result[NamespaceRole.ORIGIN] = origin_template_path
    peer_template_path = f"{base_dir}/tmp/peer/templates"
    if check_dir_exists(peer_template_path):
        result[NamespaceRole.PEER] = peer_template_path
    return result


def is_from_template_dir(file_path: str) -> bool:
    return bool(TEMPLATE_DIR_PATTERN.search(file_path))


def get_app_artifacts_dir() -> Path:
    project_dir = getenv_with_error('CI_PROJECT_DIR')
    return Path(project_dir) / "tmp" / "app-artifacts"


def get_env_dir_by_env_cluster_name(cluster_name, environment_name) -> Path:
    instances_dir = getenv_with_error('CI_PROJECT_DIR')
    env_dir_path = Path(f"{instances_dir}/environments/{cluster_name}/{environment_name}")
    return env_dir_path


def is_inventory_generation_needed(inventory_params):
    env_inventory_init = inventory_params.get('ENV_INVENTORY_INIT')
    env_specific_parameters = inventory_params.get('ENV_SPECIFIC_PARAMS')
    env_template_name = inventory_params.get('ENV_TEMPLATE_NAME')
    env_inventory_content = inventory_params.get('ENV_INVENTORY_CONTENT')

    if env_inventory_content and (env_inventory_init or env_specific_parameters or env_template_name):
        warnings.warn(
            "ENV_INVENTORY_INIT, ENV_SPECIFIC_PARAMS, and ENV_TEMPLATE_NAME are deprecated",
            DeprecationWarning
        )
        raise ValueError(
            "ENV_INVENTORY_CONTENT cannot be used together with "
            "ENV_INVENTORY_INIT, ENV_SPECIFIC_PARAMS, or ENV_TEMPLATE_NAME"
        )

    return env_inventory_content or env_inventory_init or bool(env_specific_parameters) or bool(env_template_name)


def get_version(entry: str) -> tuple[str, str]:
    error = f"Invalid appver format: '{entry}'. Expected 'name:version'"
    if ":" not in entry:
        raise ValueError(error)

    app, version = entry.split(":", 1)
    app, version = app.strip(), version.strip()

    if not app or not version:
        raise ValueError(error)
    return app, version


@dataclass
class Environment:
    base_dir: str
    cluster: str
    name: str
    env_path: str = field(init=False)
    inventory: dict = field(init=False)
    inventory_path: str = field(init=False)
    creds: dict = field(init=False)
    creds_path: str = field(init=False)

    def __post_init__(self):
        self.env_path = path.join(self.base_dir, "environments", self.cluster, self.name)
        logger.info(f"env_path: {self.env_path}")

        self.inventory_path = getEnvDefinitionPath(self.env_path)
        logger.info(f"inventory_path: {self.inventory_path}")

        self.creds_path = getEnvCredentialsPath(self.env_path)
        logger.info(f"creds_path: {self.creds_path}")

        self.inv_gen_creds_path = path.join(self.env_path, INV_GEN_CREDS_PATH)
        logger.info(f"inv_gen_creds_path: {self.inv_gen_creds_path}")

        self.inventory = openYaml(self.inventory_path, allow_default=True)
        logger.info(f"inventory: {self.inventory}")

        self.creds = current_cred_store().load_decrypted(self.creds_path, allow_default=True)
        logger.info(f"creds: {mask_sensitive(self.creds)}")

        self.inv_gen_creds = current_cred_store().load_decrypted(self.inv_gen_creds_path, allow_default=True)
        logger.info(f"inv_gen_creds: {mask_sensitive(self.inv_gen_creds)}")
