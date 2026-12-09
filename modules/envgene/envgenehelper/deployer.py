"""Facade. Code moved to envgene.common.env, envgene.common.logging, envgene.core.config, envgene.creds.external, envgene.creds.macros, envgene.crypto.cred_store, envgene.files.ops, envgene.instance.deployer, envgene.instance.environment, envgene.yaml.io; do not use in new code."""
from envgene.common.env import getenv_with_error  # noqa: F401
from envgene.common.logging import logger  # noqa: F401
from envgene.core.config import get_envgene_config_yaml  # noqa: F401
from envgene.creds.external import is_external_credential_reference, resolve_external_credential_reference  # noqa: F401
from envgene.creds.macros import check_is_envgen_cred, get_cred_id_and_property_from_cred_macros, read_cred_file  # noqa: F401
from envgene.crypto.cred_store import current_cred_store  # noqa: F401
from envgene.files.ops import check_file_exists, getDirName  # noqa: F401
from envgene.instance.deployer import (find_env_deployer_definition, get_cred_file_path, get_deployer,  # noqa: F401
                                       get_deployer_config, get_value_and_attributes_from_cred,
                                       get_value_with_path_and_attribute, resolve_attribute_value)
from envgene.instance.environment import find_env_instances_dir, getEnvDefinition  # noqa: F401
from envgene.yaml.io import find_yaml_file, get_or_create_nested_yaml_attribute, openYaml  # noqa: F401
from pathlib import Path  # noqa: F401
