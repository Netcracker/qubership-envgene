import pytest

import envgene.crypto.sops as sops_handler
from envgene.crypto.sops import _sops_subprocess_env

ENVGENE_KEY = "AGE-SECRET-KEY-1ENVGENEREPOSITORY0000000000000000000000000000000000000"
RUNNER_KEY = "AGE-SECRET-KEY-1UNRELATEDRUNNER000000000000000000000000000000000000000"
EXPLICIT_KEY = "AGE-SECRET-KEY-1EXPLICITCALLER000000000000000000000000000000000000000"


@pytest.fixture(autouse=True)
def isolate_age_key_state(monkeypatch):
    monkeypatch.setattr(sops_handler, "ENVGENE_AGE_PRIVATE_KEY", None)
    monkeypatch.delenv("SOPS_AGE_KEY", raising=False)
    monkeypatch.delenv("ENVGENE_AGE_PRIVATE_KEY", raising=False)


class TestSopsSubprocessEnvKeyPrecedence:
    @pytest.mark.unit
    def test_envgene_age_private_key_wins_over_inherited_sops_age_key(self, monkeypatch):
        monkeypatch.setenv("SOPS_AGE_KEY", RUNNER_KEY)
        monkeypatch.setenv("ENVGENE_AGE_PRIVATE_KEY", ENVGENE_KEY)

        env = _sops_subprocess_env(None)

        assert env["SOPS_AGE_KEY"] == ENVGENE_KEY

    @pytest.mark.unit
    def test_explicit_secret_key_wins_over_both_env_keys(self, monkeypatch):
        monkeypatch.setenv("SOPS_AGE_KEY", RUNNER_KEY)
        monkeypatch.setenv("ENVGENE_AGE_PRIVATE_KEY", ENVGENE_KEY)

        env = _sops_subprocess_env(EXPLICIT_KEY)

        assert env["SOPS_AGE_KEY"] == EXPLICIT_KEY

    @pytest.mark.unit
    def test_inherited_sops_age_key_is_kept_when_envgene_key_absent(self, monkeypatch):
        monkeypatch.setenv("SOPS_AGE_KEY", RUNNER_KEY)

        env = _sops_subprocess_env(None)

        assert env["SOPS_AGE_KEY"] == RUNNER_KEY

    @pytest.mark.unit
    def test_does_not_cache_the_key_into_the_module_global(self, monkeypatch):
        monkeypatch.setenv("SOPS_AGE_KEY", RUNNER_KEY)
        monkeypatch.setenv("ENVGENE_AGE_PRIVATE_KEY", ENVGENE_KEY)

        _sops_subprocess_env(None)

        assert sops_handler.ENVGENE_AGE_PRIVATE_KEY is None
