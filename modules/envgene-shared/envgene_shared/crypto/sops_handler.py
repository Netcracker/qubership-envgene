"""Facade. Code moved to envgene.crypto.sops; do not use in new code."""
from envgene.crypto.sops import (base64, os, shlex, subprocess, tempfile, Path, sys, getenv_with_error,  # noqa: F401
                                 get_crypt, openYaml, readYaml, get_or_create_nested_yaml_attribute,
                                 logger, SOPS_MODES, ENVGENE_AGE_PRIVATE_KEY, PUBLIC_AGE_KEYS,
                                 REPOSITORY_AGE_KEYS, PIPELINE_AGE_KEY_SCOPES,
                                 DCL2ARGO_AGE_PUBLIC_KEY_PARAM, _normalize_age_keys,
                                 _collect_sops_age_recipients, _sops_age_recipients, _read_file_bytes,
                                 _write_sops_update_keys_config, _get_public_age_keys,
                                 repository_age_keys, _pipeline_age_keys_for,
                                 expected_age_recipients_for, _missing_age_recipients,
                                 sops_age_recipients_missing, _add_sops_age_recipients,
                                 _sops_subprocess_env, _run_SOPS, _create_replace_content_sh,
                                 _sops_edit, _return_sops_result, crypt_SOPS, decrypt_SOPS_bytes,
                                 encrypt_SOPS_bytes, merge_pipeline_age_key_into_public_keys,
                                 extract_value_SOPS, is_encrypted_SOPS, is_encrypted_SOPS_text)
