from pathlib import Path

import pytest

import envgene.common.env as envgene_env
from envgene.yaml.config import get_envgene_config_yaml
from envgene.crypto.files import get_crypt

envgene_env.get_schema_dir = lambda: Path(__file__).resolve().parents[2] / "schemas"


@pytest.fixture(autouse=True)
def _reset_envgenehelper_caches():
    get_envgene_config_yaml.cache_clear()
    get_crypt.cache_clear()
    yield
    get_envgene_config_yaml.cache_clear()
    get_crypt.cache_clear()
