import pytest

from envgene.crypto.files import get_crypt
from envgene.yaml.config import get_envgene_config_yaml


@pytest.fixture(autouse=True)
def clear_crypt_caches():
    # get_crypt and get_envgene_config_yaml are lru_cached; tests swap the
    # crypt config per case, so both caches must be cleared around each test.
    get_crypt.cache_clear()
    get_envgene_config_yaml.cache_clear()
    yield
    get_crypt.cache_clear()
    get_envgene_config_yaml.cache_clear()
