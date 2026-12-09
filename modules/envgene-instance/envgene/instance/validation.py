"""Validation of environment names, files, and parameters."""
import os

from envgene.common.env import get_schema_dir, getenv_with_error, to_bool
from envgene.common.errors import ValidationError
from envgene.common.logging import logger
from envgene.common.params import split_multi_value_param
from envgene.core.paths import get_env_instances_dir
from envgene.creds.macros import is_envgenenullvalue
from envgene.files.ops import check_file_exists
from envgene.instance.environment import (check_environment_is_valid_or_fail, get_cluster_name_from_full_name, get_environment_name_from_full_name)
from envgene.yaml.io import findAllYamlsInDir, openYaml
from envgene.yaml.schema import validate_yaml_by_scheme_or_fail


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


def validate_parameters(env_dir: str = ""):
    if not env_dir:
        environment_name = getenv_with_error('ENVIRONMENT_NAME')
        cluster_name = getenv_with_error('CLUSTER_NAME')
        instances_dir = f"{getenv_with_error('CI_PROJECT_DIR')}/environments"

        env_dir = get_env_instances_dir(environment_name, cluster_name, instances_dir)

    logger.info("Starting validation of parameters")

    param_errors = []

    def validate_yaml(entity_name, yaml_data):
        for param_type in ["deployParameters", "e2eParameters", "technicalConfigurationParameters"]:
            params = yaml_data.get(param_type, {})

            if not isinstance(params, dict):
                continue

            for key, value in params.items():
                if is_envgenenullvalue(value):
                    param_errors.append(
                        f"{entity_name}.{param_type}.{key} - is not set"
                    )

    tenant_file = f"{env_dir}/tenant.yml"
    tenant_yaml = openYaml(tenant_file, safe_load=True)
    tenant_name = tenant_yaml.get("name", "tenant")
    validate_yaml(tenant_name, tenant_yaml)

    cloud_file = f"{env_dir}/cloud.yml"
    cloud_yaml = openYaml(cloud_file, safe_load=True)
    cloud_name = cloud_yaml.get("name", "cloud")
    validate_yaml(cloud_name, cloud_yaml)

    namespaces = findAllYamlsInDir(f"{env_dir}/Namespaces")
    for ns_path in namespaces:
        ns_yaml = openYaml(ns_path, safe_load=True)
        namespace_name = ns_yaml.get("name", "namespace")
        validate_yaml(f"namespace.{namespace_name}", ns_yaml)

    if len(param_errors) > 0:
        error_message = "Error while validating parameters:\n"
        for err in param_errors:
            error_message += f"\t{err}\n"

        raise ValidationError(error_message)

    logger.info("Validation of parameters is completed")
