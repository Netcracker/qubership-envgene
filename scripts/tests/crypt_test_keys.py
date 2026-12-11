"""SOPS test keys of modules/envgene-crypto/tests/crypto/test_crypt.py, loaded from that file to keep one copy."""
import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "modules" / "envgene-crypto" / "tests" / "crypto" / "test_crypt.py"
_spec = importlib.util.spec_from_file_location("envgene_crypto_test_crypt", _PATH)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)

crypt_test_data = _module.crypt_test_data
