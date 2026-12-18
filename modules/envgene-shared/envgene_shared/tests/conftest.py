import pytest

from envgene_shared.utils.business_utils import get_envgene_config_yaml
from envgene_shared.utils.crypt_utils import get_crypt


@pytest.fixture(autouse=True)
def clear_crypt_caches():
    # get_crypt and get_envgene_config_yaml are lru_cached; tests swap the
    # crypt config per case, so both caches must be cleared around each test.
    get_crypt.cache_clear()
    get_envgene_config_yaml.cache_clear()
    yield
    get_crypt.cache_clear()
    get_envgene_config_yaml.cache_clear()
