"""Facade. Code moved to envgene.common.env, envgene.common.errors, envgene.common.logging, envgene.core.enums, envgene.core.models.credentials, envgene.creds.external, envgene.yaml.io; do not use in new code."""
import json  # noqa: F401
import subprocess  # noqa: F401
import yaml  # noqa: F401
from envgene.common.env import getenv_with_error  # noqa: F401
from envgene.common.errors import ValidationError  # noqa: F401
from envgene.common.logging import logger  # noqa: F401
from envgene.core.enums import CredentialMode  # noqa: F401
from envgene.core.models.credentials import ExternalCredential, SecretStore  # noqa: F401
from envgene.creds.external import (CONFIGURATION_DIR, SECRET_STORE_FILE, _build_vals_reference,  # noqa: F401
                                    _fetch_secret_from_store, _get_property_value, _get_secret_store_payload_cached,
                                    _parse_secret_payload, detect_credential_mode, extract_external_cred,
                                    find_external_credential_by_id, find_secret_store_by_id, has_external_creds,
                                    is_external_credential_reference, load_all_secret_stores,
                                    resolve_external_credential_data, resolve_external_credential_reference)
from envgene.yaml.io import openYaml  # noqa: F401
from functools import lru_cache  # noqa: F401
from pathlib import Path  # noqa: F401
from qubership_pipelines_common_library.v2.secret_manager.providers.multi_store_provider import MultiStoreProvider  # noqa: F401
from qubership_pipelines_common_library.v2.secret_manager.secret_manager import SecretManager  # noqa: F401
from typing import Any, Optional  # noqa: F401
from unittest import result  # noqa: F401
