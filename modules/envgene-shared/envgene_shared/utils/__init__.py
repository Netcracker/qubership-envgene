"""Facade. Re-exports names from envgene.* lazily (PEP 562); do not use in new code."""
import importlib
import sys
import types

# name -> module to take it from
_EXPORTS = {
    "compare_dicts": "envgene.common.collections",
    "DictPath": "envgene.common.collections",
    "get_project_root": "envgene.common.env",
    "get_schema_dir": "envgene.common.env",
    "getenv_with_error": "envgene.common.env",
    "to_bool": "envgene.common.env",
    "logger": "envgene.common.logging",
    "split_multi_value_param": "envgene.common.params",
    "get_envgene_config_yaml": "envgene.core.config",
    "openJson": "envgene.files.json",
    "check_file_exists": "envgene.files.ops",
    "get_files_with_filter": "envgene.files.ops",
    "getRelPath": "envgene.files.ops",
    "writeToFile": "envgene.files.ops",
    "remove_empty_list_comments": "envgene.yaml.comments",
    "create_yaml_processor": "envgene.yaml.io",
    "dumpYamlToStr": "envgene.yaml.io",
    "ensure_nested_attr_exists": "envgene.yaml.io",
    "ensure_nested_attr_parents_exist": "envgene.yaml.io",
    "get_empty_yaml": "envgene.yaml.io",
    "get_or_create_nested_yaml_attribute": "envgene.yaml.io",
    "make_quotes_for_strings": "envgene.yaml.io",
    "openYaml": "envgene.yaml.io",
    "readYaml": "envgene.yaml.io",
    "safe_yaml": "envgene.yaml.io",
    "yaml": "envgene.yaml.io",
    "convert_ordereddict_to_dict": "envgene.yaml.schema",
    "get_schema": "envgene.yaml.schema",
    "get_schema_validator": "envgene.yaml.schema",
    "load_schema": "envgene.yaml.schema",
    "log_jsonschema_validation_error": "envgene.yaml.schema",
    "validate_yaml_by_scheme_or_fail": "envgene.yaml.schema",
    "validate_yaml_data_by_schema": "envgene.yaml.schema",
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
    "lru_cache": "functools",
    "StringIO": "io",
    "RefResolver": "jsonschema",
    "getenv": "os",
    "Path": "pathlib",
    "CommentedMap": "ruyaml",
    "CommentedSeq": "ruyaml",
    "DoubleQuotedScalarString": "ruyaml.scalarstring",
    "LiteralScalarString": "ruyaml.scalarstring",
    "Callable": "typing",
    "OrderedDict": "typing",
}

# names that are modules themselves
_MODULE_EXPORTS = {
    "business_utils": "envgene_shared.utils.business_utils",
    "collections_utils": "envgene_shared.utils.collections_utils",
    "constants": "envgene_shared.utils.constants",
    "crypt_utils": "envgene_shared.utils.crypt_utils",
    "file_utils": "envgene_shared.utils.file_utils",
    "jschon": "jschon",
    "jschon_tools": "jschon_tools",
    "json": "json",
    "jsonschema": "jsonschema",
    "os": "os",
    "pathlib": "pathlib",
    "re": "re",
    "ruamel": "ruamel",
    "ruyaml": "ruyaml",
    "threading": "threading",
    "yaml_utils": "envgene_shared.utils.yaml_utils",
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
