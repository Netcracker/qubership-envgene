import os
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline import bootstrap

SCRIPTS_DIR = Path(__file__).resolve().parents[2]


@pytest.fixture
def calls(monkeypatch) -> list[tuple]:
    recorded: list[tuple] = []
    monkeypatch.setattr(bootstrap, "configure_git_server_trust", lambda: recorded.append(("trust",)))
    monkeypatch.setattr(
        bootstrap, "run_sparse_checkout", lambda env_names: recorded.append(("sparse_checkout", list(env_names)))
    )
    monkeypatch.setattr(bootstrap, "install_certificates", lambda: recorded.append(("install_certificates",)))
    return recorded


@pytest.mark.unit
def test_trust_then_checkout_then_certificates(monkeypatch, calls):
    monkeypatch.setenv("CLUSTER_NAME", "cluster-01")
    monkeypatch.setenv("ENVIRONMENT_NAME", "env-01")
    monkeypatch.delenv("ENV_NAMES", raising=False)

    assert bootstrap.main() == 0
    assert calls == [("trust",), ("sparse_checkout", ["cluster-01/env-01"]), ("install_certificates",)]


@pytest.mark.unit
def test_multi_env_checks_out_all_envs_once(monkeypatch, calls):
    monkeypatch.setenv("ENV_NAMES", "cluster-01/env-01,cluster-02/env-02")

    assert bootstrap.main() == 0
    assert calls == [
        ("trust",),
        ("sparse_checkout", ["cluster-01/env-01", "cluster-02/env-02"]),
        ("install_certificates",),
    ]


@pytest.mark.unit
def test_local_test_mode_skips_checkout(monkeypatch, calls):
    monkeypatch.setenv("ENV_NAMES", "cluster-01/env-01")
    monkeypatch.setenv("IS_LOCAL_DEV_TEST_ENVGENE", "true")

    assert bootstrap.main() == 0
    assert calls == [("trust",), ("install_certificates",)]


@pytest.mark.unit
def test_invalid_env_names_still_install_certificates(monkeypatch, calls):
    monkeypatch.delenv("ENV_NAMES", raising=False)

    with pytest.raises(ValueError, match="Set ENV_NAMES or both CLUSTER_NAME and ENVIRONMENT_NAME"):
        bootstrap.main()
    assert calls == [("install_certificates",)]


@pytest.mark.unit
def test_failed_checkout_still_installs_certificates(monkeypatch, calls):
    monkeypatch.setenv("ENV_NAMES", "cluster-01/env-01")

    def failing_checkout(env_names):
        calls.append(("sparse_checkout", list(env_names)))
        raise RuntimeError("checkout failed")

    monkeypatch.setattr(bootstrap, "run_sparse_checkout", failing_checkout)

    with pytest.raises(RuntimeError, match="checkout failed"):
        bootstrap.main()
    assert calls == [("trust",), ("sparse_checkout", ["cluster-01/env-01"]), ("install_certificates",)]


@pytest.mark.unit
def test_import_does_not_load_heavy_packages():
    heavy = ["envgene.yaml", "envgene.crypto", "envgene.instance", "requests", "ruyaml", "jschon"]
    code = (
        "import sys, pipeline.bootstrap; "
        f"loaded = [m for m in {heavy!r} if m in sys.modules]; "
        "assert not loaded, loaded"
    )
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(SCRIPTS_DIR), os.environ.get("PYTHONPATH", "")])}
    subprocess.run([sys.executable, "-c", code], check=True, env=env, cwd=SCRIPTS_DIR)
