"""Facade. Code moved to envgene.crypto.files; do not use in new code."""
from envgene.crypto.files import (os, Path, get_envgene_config_yaml, ENVGENE_AGE_PRIVATE_KEY_ID,  # noqa: F401
                                  PUBLIC_AGE_KEYS_ID, SOPS_ID, TARGET_DIRS, TARGET_PARENT_DIRS,
                                  TARGET_REGEX, VALID_EXTENSIONS, check_file_exists, get_crypt,
                                  get_crypt_backend, validate_crypto_requirements, handle_missing_file,
                                  is_empty_cred_file, is_empty_cred_text, is_effective_set_cred_file,
                                  is_external_reference_file, analyze_cred_file)
