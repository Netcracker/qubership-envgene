"""Facade. Code moved to envgene.common.env, envgene.common.logging, envgene.core.models.registry, envgene.core.paths, envgene.crypto.cred_store, envgene.files.ops, envgene.instance.environment, envgene.yaml.io, envgene.yaml.schema; do not use in new code."""
import re  # noqa: F401
import warnings  # noqa: F401
from dataclasses import InitVar, dataclass, field  # noqa: F401
from enum import StrEnum, auto  # noqa: F401
from envgene.common.env import get_schema_dir, getenv_with_error  # noqa: F401
from envgene.common.logging import logger  # noqa: F401
from envgene.core.models.registry import store_value_to_yaml  # noqa: F401
from envgene.core.paths import (CREDENTIALS_DIR_NAME, CREDENTIALS_FILE_NAME, DEFAULT_PASSPORT_DIR_NAME,  # noqa: F401
                                DEFAULT_PASSPORT_NAME, ENV_DEFINITION_FILE_NAME, INVENTORY_DIR_NAME,
                                INV_GEN_CREDS_PATH, PUBREG_PARAMS_FILENAME, getEnvCredentialsPath,
                                getEnvDefinitionPath, get_env_instances_dir, get_sboms_dir, pubreg_transient_dir,
                                render_workspace_dir)
from envgene.crypto.cred_store import current_cred_store  # noqa: F401
from envgene.files.ops import (check_dir_exists, check_file_exists, extractNameFromDir, extractNameFromFile,  # noqa: F401
                               getParentDirName)
from envgene.instance.environment import (BUILD_ENV_TAG, CMDB_IMPORT_TAG, NamespaceFile, NamespaceRole,  # noqa: F401
                                          TEMPLATE_DIR_PATTERN, check_env_definition_is_valid_or_fail,
                                          check_environment_is_valid_or_fail, check_for_cyrillic, contains_cyrillic,
                                          extract_namespace_from_application_path,
                                          extract_namespace_from_namespace_path, fill_missing_environment_name,
                                          findPassportInDefaultDirByName, find_cloud_name_from_passport,
                                          find_cloud_passport_definition, find_env_instances_dir,
                                          find_passport_by_env_definition, getAppDefinitionPath, getEnvCredentials,
                                          getEnvDefinition, getTemplateArtifactName, getTemplateLatestSnapshotVersion,
                                          getTemplateVersionFromEnvDefinition, get_app_artifacts_dir, get_bgd_object,
                                          get_bgd_path, get_cluster_name_from_full_name,
                                          get_current_env_dir_from_env_vars, get_env_dir_by_env_cluster_name,
                                          get_environment_name_from_full_name, get_namespace_role, get_namespaces,
                                          get_namespaces_path, get_template_dirs, get_version, getenv_and_log,
                                          is_from_template_dir, is_inventory_generation_needed, parse_bg_ns_target,
                                          update_generated_versions)
from envgene.yaml.io import dump_as_yaml_format, findYamls, find_yaml_file, openYaml, safe_yaml, write_yaml_file, yaml  # noqa: F401
from envgene.yaml.schema import validate_yaml_by_scheme_or_fail  # noqa: F401
from os import getenv  # noqa: F401
from pathlib import Path  # noqa: F401
from ruyaml import CommentedMap  # noqa: F401
from ruyaml.scalarstring import DoubleQuotedScalarString  # noqa: F401
from typing import overload  # noqa: F401
