"""Facade. Code moved to envgene.common.collections, envgene.common.env, envgene.common.errors, envgene.common.logging, envgene.core.enums, envgene.core.models.base, envgene.core.models.registry, envgene.core.paths, envgene.creds.external, envgene.creds.macros, envgene.crypto.cred_store, envgene.crypto.crypt, envgene.instance.store, envgene.yaml.io; do not use in new code."""
import os  # noqa: F401
import re  # noqa: F401
from contextlib import contextmanager  # noqa: F401
from contextvars import ContextVar  # noqa: F401
from envgene.common.collections import dict_merge  # noqa: F401
from envgene.common.env import getenv_with_error  # noqa: F401
from envgene.common.errors import ValidationError  # noqa: F401
from envgene.common.logging import logger  # noqa: F401
from envgene.core.enums import CredentialMode  # noqa: F401
from envgene.core.models.base import YamlBacked  # noqa: F401
from envgene.core.models.registry import store_value_to_yaml  # noqa: F401
from envgene.core.paths import getEnvCredentialsPath, get_env_instances_dir  # noqa: F401
from envgene.creds.external import (is_external_credential_reference, resolve_external_credential_data,  # noqa: F401
                                    resolve_external_credential_reference)
from envgene.creds.macros import (CONCEALED_SECRET_MASK, CRED_FIELD_DATA, CRED_KEY_RE, CRED_MACRO_PATTERN,  # noqa: F401
                                  CRED_MACRO_PROPERTY_TYPES, CRED_TYPE_SECRET, CRED_TYPE_USERPASS, CRED_TYPE_VAULT,
                                  CRED_VALUE_RE, CRED_VALUE_TYPE_PASSWORD, CRED_VALUE_TYPE_SECRET,
                                  CRED_VALUE_TYPE_USERNAME, EXTERNAL_CREDENTIAL_TYPE, _extra_creds,
                                  _get_cred_from_string, _get_cred_id_from_cred_macros, _process_cred_in_string,
                                  _remove_first_cred_from_input, check_cred_value, check_is_cred, check_is_envgen_cred,
                                  create_cred_definition, expand_cred_macro_and_return_value, extra_creds_scope,
                                  fetch_cred_value, get_cred_config, get_cred_data,
                                  get_cred_id_and_property_from_cred_macros, get_cred_id_from_cred_macros,
                                  get_cred_list_from_param, get_value_from_cred, is_envgenenullvalue, list_cred_files,
                                  mask_sensitive, read_cred_file, register_extra_creds, validate_cred_types,
                                  validate_creds)
from envgene.crypto.cred_store import current_cred_store, is_cred_store_open  # noqa: F401
from envgene.crypto.crypt import decrypt_file  # noqa: F401
from envgene.instance.store import copy_creds_to_env_creds_file, current_env_instance_store  # noqa: F401
from envgene.yaml.io import findAllYamlsInDir, yaml  # noqa: F401
from pathlib import Path  # noqa: F401
