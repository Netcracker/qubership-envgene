"""Facade. Code moved to envgene.crypto.fernet; do not use in new code."""
from envgene.crypto.fernet import (Fernet, FERNET_STR, _decrypt_values, decrypt_Fernet_data,  # noqa: F401
                                   is_encrypted_Fernet)
