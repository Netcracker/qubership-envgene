import importlib
import subprocess
import sys

import pytest


@pytest.mark.parametrize("package", ["envgenehelper", "envgene_shared", "envgene_shared.utils",
                                     "envgene_shared.crypto"])
def test_every_exported_name_resolves(package):
    module = importlib.import_module(package)
    missing = [name for name in module.__all__ if not hasattr(module, name)]
    assert missing == []


def test_import_does_not_load_pydantic():
    code = "import sys, envgenehelper; assert 'pydantic' not in sys.modules, 'pydantic loaded'"
    subprocess.run([sys.executable, "-c", code], check=True)
