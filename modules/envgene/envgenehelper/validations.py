import os
from os import getenv

from envgene_shared.utils.logger import logger
from envgene_shared.utils.file_utils import check_file_exists
from envgene_shared.utils.yaml_utils import openYaml, validate_yaml_by_scheme_or_fail
from envgene_shared.utils.business_utils import get_schema_dir, to_bool
from envgene_shared.utils.collections_utils import split_multi_value_param
from envgenehelper import check_for_cyrillic, findAllYamlsInDir, check_dir_exists, \
    get_cluster_name_from_full_name, get_environment_name_from_full_name, check_environment_is_valid_or_fail
from .creds_helper import is_envgenenullvalue
from .errors import ValidationError

project_dir = os.getenv('CI_PROJECT_DIR') or os.getenv('GITHUB_WORKSPACE')
logger.info(f"Info about project_dir: {project_dir}")


def ensure_required_keys(context: dict, required: list[str]):
    missing = [var for var in required if var not in context]
    if missing:
        raise ValueError(
            f"Required variables: {', '.join(required)}. "
            f"Not found: {', '.join(missing)}"
        )


def ensure_valid_fields(context: dict, fields: list[str]):
    invalid = []
    for field in fields:
        value = context.get(field)
        if not value:
            invalid.append(f"{field}={value!r}")

    if invalid:
        raise ValueError(
            f"Invalid or empty fields found: {', '.join(invalid)}. "
            f"Required fields: {', '.join(fields)}"
        )


def validate_pipeline(params: dict):
    basic_checks(params['ENV_NAMES'])
    real_execution_checks(
        params["ENV_NAMES"],
        params["GET_PASSPORT"],
        params["ENV_BUILDER"],
        params["ENV_INVENTORY_INIT"],
        params["ENV_INVENTORY_CONTENT"]
    )


def basic_checks(env_names):
    if not env_names:
        logger.error('"ENV_NAMES" variable is not found or empty')
        raise ReferenceError("Execution is aborted as validation is not successful. See logs above.")



def real_execution_checks(env_names, get_passport, env_build, env_inventory_init, env_inventory_content):
    environment_names = split_multi_value_param(env_names)
    for env in environment_names:
        # now we are using only complex environment names that contain both cluster_name and environment_name
        if env.count('/') != 1:
            logger.fatal(
                f"Wrong env_name given: {env}. Env_name should contain both cloud name and environment name by pattern '<cluster_name>/<environment_name>'")
            exit(1)
        logger.info(f"Parsing environment name for: {env}")
        cluster_name = get_cluster_name_from_full_name(env)
        environment_name = get_environment_name_from_full_name(env)
        # checks
        check_environment(environment_name, cluster_name, get_passport, env_build, env_inventory_init,
                          env_inventory_content)
        check_passport_params(get_passport)


def check_environment(environment_name, cluster_name, get_passport, env_build, env_inventory_init,
                      env_inventory_content):
    if to_bool(env_inventory_init) or env_inventory_content:
        return
    schemas_dir = get_schema_dir()
    all_environments_dir = f"{project_dir}/environments"
    skip_env_definition_check = get_passport and not env_build
    check_environment_is_valid_or_fail(environment_name, cluster_name, all_environments_dir, skip_env_definition_check,
                                       not skip_env_definition_check, schemas_dir=schemas_dir)


def check_passport_params(get_passport):
    if get_passport:
        integration_path = f"{project_dir}/configuration/integration.yml"
        if check_file_exists(integration_path):
            validate_yaml_by_scheme_or_fail(
                integration_path,
                schema_name="integration.schema.json",
                schemas_dir=get_schema_dir(),
            )
        else:
            logger.error(f'File configuration/integration.yml not exists in {integration_path}')
            raise ReferenceError("Execution is aborted as validation is not successful. See logs above.")


def find_envgenenullvalue_paths(data: object, prefix: str = "") -> list[str]:
    """Dotted paths of every envgeneNullValue leaf in a nested structure, in document order.

    A list index is written as ``[i]`` with no leading dot, e.g. ``envTemplate.sharedTemplateVariables[1]``.
    """
    paths: list[str] = []
    if isinstance(data, dict):
        for key, value in data.items():
            child = f"{prefix}.{key}" if prefix else str(key)
            paths.extend(find_envgenenullvalue_paths(value, child))
    elif isinstance(data, list):
        for index, value in enumerate(data):
            paths.extend(find_envgenenullvalue_paths(value, f"{prefix}[{index}]"))
    elif is_envgenenullvalue(data):
        paths.append(prefix)
    return paths


def validate_env_definition_has_no_null_values(env_definition: dict, file_name: str) -> None:
    """Raise ValidationError if the Environment Inventory still holds envgeneNullValue; the build is blocked
    until every such value is set in the environment."""
    paths = find_envgenenullvalue_paths(env_definition)
    if paths:
        raise ValidationError(f"{file_name} contains envgeneNullValue; set a value for: {', '.join(paths)}")
