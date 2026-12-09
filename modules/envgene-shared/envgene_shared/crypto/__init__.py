"""Facade. Re-exports names from envgene.* lazily (PEP 562); do not use in new code."""
import importlib
import sys
import types

# name -> module to take it from
_EXPORTS = {
    "as_completed": "concurrent.futures",
    "ThreadPoolExecutor": "concurrent.futures",
    "contextmanager": "contextlib",
    "get_project_root": "envgene.common.env",
    "get_schema_dir": "envgene.common.env",
    "logger": "envgene.common.logging",
    "split_multi_value_param": "envgene.common.params",
    "get_envgene_config_yaml": "envgene.core.config",
    "check_file_exists": "envgene.files.ops",
    "get_files_with_filter": "envgene.files.ops",
    "dumpYamlToStr": "envgene.yaml.io",
    "get_empty_yaml": "envgene.yaml.io",
    "make_quotes_for_strings": "envgene.yaml.io",
    "openYaml": "envgene.yaml.io",
    "readYaml": "envgene.yaml.io",
    "validate_yaml_by_scheme_or_fail": "envgene.yaml.schema",
    "CredStore": "envgene_shared.crypto.cred_store",
    "current_cred_store": "envgene_shared.crypto.cred_store",
    "is_cred_store_open": "envgene_shared.crypto.cred_store",
    "open_cred_store": "envgene_shared.crypto.cred_store",
    "CRYPT_FUNCTIONS": "envgene_shared.crypto.crypt",
    "decrypt_all_cred_files_for_env": "envgene_shared.crypto.crypt",
    "decrypt_bytes": "envgene_shared.crypto.crypt",
    "decrypt_file": "envgene_shared.crypto.crypt",
    "detect_crypt_backend_from_file": "envgene_shared.crypto.crypt",
    "encrypt_all_cred_files_for_env": "envgene_shared.crypto.crypt",
    "encrypt_bytes": "envgene_shared.crypto.crypt",
    "encrypt_file": "envgene_shared.crypto.crypt",
    "encryption_rule": "envgene_shared.crypto.crypt",
    "extract_encrypted_data": "envgene_shared.crypto.crypt",
    "EXTRACT_FUNCTIONS": "envgene_shared.crypto.crypt",
    "fail_on_Fernet": "envgene_shared.crypto.crypt",
    "get_all_necessary_cred_files": "envgene_shared.crypto.crypt",
    "get_configured_encryption_type": "envgene_shared.crypto.crypt",
    "is_encrypted": "envgene_shared.crypto.crypt",
    "IS_ENCRYPTED_FUNCTIONS": "envgene_shared.crypto.crypt",
    "is_encrypted_Fernet": "envgene_shared.crypto.fernet_handler",
    "crypt_SOPS": "envgene_shared.crypto.sops_handler",
    "decrypt_SOPS_bytes": "envgene_shared.crypto.sops_handler",
    "encrypt_SOPS_bytes": "envgene_shared.crypto.sops_handler",
    "expected_age_recipients_for": "envgene_shared.crypto.sops_handler",
    "extract_value_SOPS": "envgene_shared.crypto.sops_handler",
    "is_encrypted_SOPS": "envgene_shared.crypto.sops_handler",
    "is_encrypted_SOPS_text": "envgene_shared.crypto.sops_handler",
    "sops_age_recipients_missing": "envgene_shared.crypto.sops_handler",
    "ENCRYPTED_REGEX": "envgene_shared.utils.constants",
    "ENCRYPTED_REGEX_STR": "envgene_shared.utils.constants",
    "ENVGENE_AGE_PRIVATE_KEY_ID": "envgene_shared.utils.constants",
    "ENVGENE_AGE_PUBLIC_KEY_ID": "envgene_shared.utils.constants",
    "FERNET_STR": "envgene_shared.utils.constants",
    "PUBLIC_AGE_KEYS_ID": "envgene_shared.utils.constants",
    "SOPS_ID": "envgene_shared.utils.constants",
    "SOPS_MODES": "envgene_shared.utils.constants",
    "TARGET_DIRS": "envgene_shared.utils.constants",
    "TARGET_PARENT_DIRS": "envgene_shared.utils.constants",
    "TARGET_REGEX": "envgene_shared.utils.constants",
    "UNENCRYPTED_REGEX": "envgene_shared.utils.constants",
    "UNENCRYPTED_REGEX_STR": "envgene_shared.utils.constants",
    "VALID_EXTENSIONS": "envgene_shared.utils.constants",
    "analyze_cred_file": "envgene_shared.utils.crypt_utils",
    "get_crypt": "envgene_shared.utils.crypt_utils",
    "get_crypt_backend": "envgene_shared.utils.crypt_utils",
    "handle_missing_file": "envgene_shared.utils.crypt_utils",
    "is_effective_set_cred_file": "envgene_shared.utils.crypt_utils",
    "is_empty_cred_file": "envgene_shared.utils.crypt_utils",
    "is_empty_cred_text": "envgene_shared.utils.crypt_utils",
    "is_external_reference_file": "envgene_shared.utils.crypt_utils",
    "validate_crypto_requirements": "envgene_shared.utils.crypt_utils",
    "is_cred_file": "envgene_shared.utils.file_utils",
    "getenv": "os",
    "path": "os",
    "Path": "pathlib",
    "Callable": "typing",
    "Iterable": "typing",
}

# names that are modules themselves
_MODULE_EXPORTS = {
    "copy": "copy",
    "cred_store": "envgene_shared.crypto.cred_store",
    "crypt": "envgene_shared.crypto.crypt",
    "fernet_handler": "envgene_shared.crypto.fernet_handler",
    "os": "os",
    "re": "re",
    "sops_handler": "envgene_shared.crypto.sops_handler",
    "threading": "threading",
    "time": "time",
}

__all__ = sorted({*_EXPORTS, *_MODULE_EXPORTS})


def __getattr__(name):
    if name in _MODULE_EXPORTS:
        value = importlib.import_module(_MODULE_EXPORTS[name])
    elif name in _EXPORTS:
        value = getattr(importlib.import_module(_EXPORTS[name]), name)
    else:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    globals()[name] = value
    return value


def __dir__():
    return __all__


class _Facade(types.ModuleType):
    # Loading a submodule binds it as a package attribute. Some exported names equal a submodule name
    # (logger, current_env_instance_store): keep them resolving to the exported object, as before.
    def __setattr__(self, name, value):
        if name in _EXPORTS and isinstance(value, types.ModuleType):
            return
        super().__setattr__(name, value)


sys.modules[__name__].__class__ = _Facade
