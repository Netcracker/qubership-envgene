"""Facade. Code moved to envgene.crypto.cred_store; do not use in new code."""
from envgene.crypto.cred_store import (copy, os, threading, ThreadPoolExecutor, contextmanager, Path,  # noqa: F401
                                       Iterable, decrypt_bytes, encrypt_bytes, encryption_rule,
                                       get_all_necessary_cred_files, expected_age_recipients_for,
                                       is_encrypted_SOPS_text, sops_age_recipients_missing,
                                       get_schema_dir, get_crypt, is_effective_set_cred_file,
                                       is_empty_cred_text, dumpYamlToStr, get_empty_yaml,
                                       make_quotes_for_strings, readYaml,
                                       validate_yaml_by_scheme_or_fail, remove_all_comments,
                                       sort_yaml_by_schema_file, CredStore, _open_store,
                                       open_cred_store, is_cred_store_open, current_cred_store)
