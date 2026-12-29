import pytest

from envgene.yaml.config import get_envgene_config_yaml
from envgene.crypto.files import get_crypt


@pytest.fixture(autouse=True)
def _isolate_ci_project_dir(tmp_path, monkeypatch):
    # prevents tests from depending on ambient CI_PROJECT_DIR left by other test modules
    monkeypatch.setenv('CI_PROJECT_DIR', str(tmp_path))
    monkeypatch.delenv('ARTIFACT_DOWNLOAD_MAX_RETRIES', raising=False)
    for name in ('FACTOR', 'MAX', 'JITTER', 'SCALE'):
        monkeypatch.delenv(f'ARTIFACT_DOWNLOAD_RETRY_BACKOFF_{name}', raising=False)
    monkeypatch.delenv('ARTIFACT_DOWNLOAD_REQUEST_TIMEOUT', raising=False)
    monkeypatch.delenv('TCP_CONNECTION_LIMIT', raising=False)
    get_envgene_config_yaml.cache_clear()
    get_crypt.cache_clear()
    yield
    get_envgene_config_yaml.cache_clear()
    get_crypt.cache_clear()
