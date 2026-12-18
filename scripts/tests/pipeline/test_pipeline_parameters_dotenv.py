import os
import shlex
from pathlib import Path

import pytest

from pipeline.pipeline_parameters import JOB_ENV_EXPORTS, PipelineParametersHandler


@pytest.fixture(autouse=True)
def single_env(monkeypatch):
    monkeypatch.setenv("ENV_NAMES", "cluster-01/env-01")
    monkeypatch.setenv("PIPELINE_TYPE", "")
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(Path(__file__).resolve().parents[3] / "schemas"))
    for name in JOB_ENV_EXPORTS:
        monkeypatch.delenv(name, raising=False)


def _read_dotenv(ctx: PipelineParametersHandler) -> dict[str, str]:
    variables: dict[str, str] = {}
    for line in ctx.dotenv_path.read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition("=")
        variables[key] = shlex.split(value)[0] if value else value
    return variables


class TestJobEnvExports:
    @pytest.mark.unit
    def test_writes_job_env_exports_to_dotenv(self, monkeypatch, tmp_path):
        monkeypatch.setenv("REQUESTS_CA_BUNDLE", "/etc/ssl/certs/ca-certificates.crt")
        monkeypatch.setenv("LOCAL_PUBREG_FILE", "/repo/tmp/envgene-regdefv2-adapter/pubreg_params.yaml")

        ctx = PipelineParametersHandler.from_env()
        ctx.write_dotenv()

        dotenv = _read_dotenv(ctx)
        assert dotenv["REQUESTS_CA_BUNDLE"] == "/etc/ssl/certs/ca-certificates.crt"
        assert dotenv["LOCAL_APPDEFS_PATH"] == str(tmp_path / "appdefs")
        assert dotenv["LOCAL_REGDEFS_PATH"] == str(tmp_path / "regdefs")
        assert dotenv["LOCAL_PUBREG_FILE"] == "/repo/tmp/envgene-regdefv2-adapter/pubreg_params.yaml"

    @pytest.mark.unit
    def test_skips_unset_job_env_exports(self, tmp_path):
        ctx = PipelineParametersHandler.from_env()
        ctx.write_dotenv()

        dotenv = _read_dotenv(ctx)
        assert not {"REQUESTS_CA_BUNDLE", "GIT_SSL_CAINFO", "LOCAL_PUBREG_FILE"} & set(dotenv)
        assert dotenv["LOCAL_APPDEFS_PATH"] == str(tmp_path / "appdefs")
        assert dotenv["LOCAL_REGDEFS_PATH"] == str(tmp_path / "regdefs")


class TestLocalDefinitionPaths:
    @staticmethod
    def _write_config(project_dir, placement):
        (project_dir / "configuration").mkdir(parents=True, exist_ok=True)
        (project_dir / "configuration" / "config.yml").write_text(
            f"crypt: false\napp_reg_defs_placement: {placement}\n")

    @pytest.mark.unit
    def test_root_placement_exports_root_paths(self, monkeypatch, tmp_path):
        monkeypatch.setenv("CI_PROJECT_DIR", str(tmp_path))
        self._write_config(tmp_path, "root")

        PipelineParametersHandler.from_env()

        assert os.environ["LOCAL_APPDEFS_PATH"] == str(tmp_path / "appdefs")
        assert os.environ["LOCAL_REGDEFS_PATH"] == str(tmp_path / "regdefs")

    @pytest.mark.unit
    def test_absent_placement_exports_root_paths(self, monkeypatch, tmp_path):
        monkeypatch.setenv("CI_PROJECT_DIR", str(tmp_path))
        (tmp_path / "configuration").mkdir()
        (tmp_path / "configuration" / "config.yml").write_text("crypt: false\n")

        PipelineParametersHandler.from_env()

        assert os.environ["LOCAL_APPDEFS_PATH"] == str(tmp_path / "appdefs")
        assert os.environ["LOCAL_REGDEFS_PATH"] == str(tmp_path / "regdefs")

    @pytest.mark.unit
    @pytest.mark.parametrize("placement", ["env", "dual"])
    def test_env_and_dual_placement_export_env_paths(self, monkeypatch, tmp_path, placement):
        monkeypatch.setenv("CI_PROJECT_DIR", str(tmp_path))
        self._write_config(tmp_path, placement)
        env_dir = tmp_path / "environments" / "cluster-01" / "env-01"

        PipelineParametersHandler.from_env()

        assert os.environ["LOCAL_APPDEFS_PATH"] == str(env_dir / "AppDefs")
        assert os.environ["LOCAL_REGDEFS_PATH"] == str(env_dir / "RegDefs")


class TestProfileParameter:
    @pytest.mark.unit
    def test_profile_parameter_is_read(self, monkeypatch):
        monkeypatch.setenv("PROFILE", "prod")

        ctx = PipelineParametersHandler.from_env()
        ctx.write_dotenv()

        assert ctx.params["PROFILE"] == "prod"
        assert _read_dotenv(ctx)["PROFILE"] == "prod"

    @pytest.mark.unit
    def test_profile_parameter_defaults_to_empty(self, monkeypatch):
        monkeypatch.delenv("PROFILE", raising=False)

        ctx = PipelineParametersHandler.from_env()

        assert ctx.params["PROFILE"] == ""
