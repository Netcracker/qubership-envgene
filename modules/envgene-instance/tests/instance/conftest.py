import logging

import pytest

from envgene.common.logging import logger
from envgene.yaml.config import get_envgene_config_yaml
from envgene.crypto.files import get_crypt


@pytest.fixture(autouse=True)
def _isolate_ci_project_dir(tmp_path, monkeypatch):
    # prevents tests from depending on ambient CI_PROJECT_DIR left by other test modules
    monkeypatch.setenv('CI_PROJECT_DIR', str(tmp_path))
    get_envgene_config_yaml.cache_clear()
    get_crypt.cache_clear()
    yield
    get_envgene_config_yaml.cache_clear()
    get_crypt.cache_clear()


@pytest.fixture
def warning_count(caplog, monkeypatch):
    monkeypatch.setattr(logger, "propagate", True)
    caplog.set_level(logging.WARNING)
    return lambda: sum(record.levelno == logging.WARNING for record in caplog.records)
