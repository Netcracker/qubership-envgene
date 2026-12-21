import pytest

from pipeline.pipeline_parameters import JOB_ENV_EXPORTS, PipelineParametersHandler


@pytest.fixture(autouse=True)
def single_env(monkeypatch):
    monkeypatch.setenv("ENV_NAMES", "cluster-01/env-01")
    monkeypatch.setenv("PIPELINE_TYPE", "")
    for name in JOB_ENV_EXPORTS:
        monkeypatch.delenv(name, raising=False)


def _read_dotenv(ctx: PipelineParametersHandler) -> dict[str, str]:
    variables: dict[str, str] = {}
    for line in ctx.dotenv_path.read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition("=")
        variables[key] = value
    return variables


class TestJobEnvExports:
    @pytest.mark.unit
    def test_writes_job_env_exports_to_dotenv(self, monkeypatch):
        monkeypatch.setenv("REQUESTS_CA_BUNDLE", "/etc/ssl/certs/ca-certificates.crt")
        monkeypatch.setenv("LOCAL_APPDEFS_PATH", "/repo/environments/cluster-01/env-01/AppDefs")
        monkeypatch.setenv("LOCAL_REGDEFS_PATH", "/repo/environments/cluster-01/env-01/RegDefs")
        monkeypatch.setenv("LOCAL_PUBREG_FILE", "/repo/tmp/envgene-regdefv2-adapter/pubreg_params.yaml")

        ctx = PipelineParametersHandler.from_env()
        ctx.write_dotenv()

        dotenv = _read_dotenv(ctx)
        assert dotenv["REQUESTS_CA_BUNDLE"] == "/etc/ssl/certs/ca-certificates.crt"
        assert dotenv["LOCAL_APPDEFS_PATH"] == "/repo/environments/cluster-01/env-01/AppDefs"
        assert dotenv["LOCAL_REGDEFS_PATH"] == "/repo/environments/cluster-01/env-01/RegDefs"
        assert dotenv["LOCAL_PUBREG_FILE"] == "/repo/tmp/envgene-regdefv2-adapter/pubreg_params.yaml"

    @pytest.mark.unit
    def test_skips_unset_job_env_exports(self):
        ctx = PipelineParametersHandler.from_env()
        ctx.write_dotenv()

        assert not set(JOB_ENV_EXPORTS) & set(_read_dotenv(ctx))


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


class TestSdRepoMergeModeParameter:
    @pytest.fixture(autouse=True)
    def clear_sd_merge(self, monkeypatch):
        monkeypatch.delenv("SD_REPO_MERGE_MODE", raising=False)
        monkeypatch.delenv("SD_DELTA", raising=False)

    @pytest.mark.unit
    @pytest.mark.parametrize("merge_mode, sd_delta, expected", [
        (None, None, "basic-merge"),
        ("", None, "basic-merge"),
        (None, "true", "basic-merge"),
        (None, "false", "replace"),
        ("", "false", "replace"),
        (None, "FALSE", "replace"),
        ("basic-merge", "false", "basic-merge"),
        ("basic-exclusion-merge", None, "basic-exclusion-merge"),
    ])
    def test_merge_mode_default_follows_sd_delta(self, monkeypatch, merge_mode, sd_delta, expected):
        if merge_mode is not None:
            monkeypatch.setenv("SD_REPO_MERGE_MODE", merge_mode)
        if sd_delta is not None:
            monkeypatch.setenv("SD_DELTA", sd_delta)

        ctx = PipelineParametersHandler.from_env()

        assert ctx.params["SD_REPO_MERGE_MODE"] == expected


class TestEnvSelectionParameters:
    @pytest.mark.unit
    def test_passed_cluster_and_environment_names_are_params(self, monkeypatch):
        monkeypatch.setenv("CLUSTER_NAME", "cluster-01")
        monkeypatch.setenv("ENVIRONMENT_NAME", "env-01")

        ctx = PipelineParametersHandler.from_env()

        assert ctx.params["CLUSTER_NAME"] == "cluster-01"
        assert ctx.params["ENVIRONMENT_NAME"] == "env-01"

    @pytest.mark.unit
    def test_unset_cluster_and_environment_names_stay_unset(self, monkeypatch):
        monkeypatch.delenv("CLUSTER_NAME", raising=False)
        monkeypatch.delenv("ENVIRONMENT_NAME", raising=False)

        ctx = PipelineParametersHandler.from_env()

        assert ctx.params["CLUSTER_NAME"] is None
        assert ctx.params["ENVIRONMENT_NAME"] is None
        assert ctx.cluster_name == "cluster-01"
        assert ctx.env_name == "env-01"


class TestPipelineTypeParameter:
    @pytest.mark.unit
    def test_empty_pipeline_type_defaults_to_legacy(self):
        ctx = PipelineParametersHandler.from_env()

        assert ctx.params["PIPELINE_TYPE"] == "LEGACY"
        assert not ctx.is_gitlab_deploy()

    @pytest.mark.unit
    def test_unset_pipeline_type_defaults_to_legacy(self, monkeypatch):
        monkeypatch.delenv("PIPELINE_TYPE", raising=False)

        ctx = PipelineParametersHandler.from_env()

        assert ctx.params["PIPELINE_TYPE"] == "LEGACY"

    @pytest.mark.unit
    def test_passed_pipeline_type_is_kept(self, monkeypatch):
        monkeypatch.setenv("PIPELINE_TYPE", "GITLAB_DEPLOY")

        ctx = PipelineParametersHandler.from_env()

        assert ctx.params["PIPELINE_TYPE"] == "GITLAB_DEPLOY"
        assert ctx.is_gitlab_deploy()


class TestSnapshotInputs:
    @pytest.mark.unit
    def test_snapshot_inputs_keeps_raw_values(self, monkeypatch):
        from pipeline.pipeline_parameters import snapshot_inputs

        monkeypatch.setenv("ENV_BUILDER", "True")
        monkeypatch.setenv("SD_VERSION", "")
        monkeypatch.setenv("METRICS_COLLECTOR_TRACE_ID", "generated-in-ci")
        monkeypatch.setenv("NOT_A_PIPELINE_PARAMETER", "value")

        inputs = snapshot_inputs()

        assert inputs["ENV_BUILDER"] == "True"
        assert inputs["ENV_NAMES"] == "cluster-01/env-01"
        assert "SD_VERSION" not in inputs
        assert "PIPELINE_TYPE" not in inputs
        assert "METRICS_COLLECTOR_TRACE_ID" not in inputs
        assert "NOT_A_PIPELINE_PARAMETER" not in inputs


class TestNoParametersPlugin:
    @pytest.mark.unit
    def test_build_params_runs_no_pipe_parameters_plugin(self, monkeypatch):
        class Plugin:
            modules = ["main"]

            def __init__(self, plugins_dir):
                pass

            def run(self, pipeline_params):
                pipeline_params["PROFILE"] = "plugin"

        monkeypatch.setattr("pipeline.pipeline_parameters.PluginEngine", Plugin, raising=False)
        monkeypatch.setattr("envgenehelper.plugin_engine.PluginEngine", Plugin)
        monkeypatch.setattr("envgenehelper.plugin_engine.engine_core.PluginEngine", Plugin)
        monkeypatch.setenv("PROFILE", "prod")

        assert PipelineParametersHandler.build_params()["PROFILE"] == "prod"


class TestCmdbImportParameter:
    @pytest.mark.unit
    def test_cmdb_import_parameter_is_read(self, monkeypatch):
        monkeypatch.setenv("CMDB_IMPORT", "true")

        assert PipelineParametersHandler.build_params()["CMDB_IMPORT"] is True

    @pytest.mark.unit
    def test_cmdb_import_parameter_defaults_to_false(self, monkeypatch):
        monkeypatch.delenv("CMDB_IMPORT", raising=False)

        assert PipelineParametersHandler.build_params()["CMDB_IMPORT"] is False

    @pytest.mark.unit
    @pytest.mark.parametrize("name", ["CMDB_IMPORT_APP_DEFS", "CMDB_IMPORT_REG_DEFS"])
    def test_cmdb_import_definition_flags_are_read(self, monkeypatch, name):
        monkeypatch.setenv(name, "true")

        assert PipelineParametersHandler.build_params()[name] is True

    @pytest.mark.unit
    @pytest.mark.parametrize("name", ["CMDB_IMPORT_APP_DEFS", "CMDB_IMPORT_REG_DEFS"])
    def test_cmdb_import_definition_flags_default_to_false(self, monkeypatch, name):
        monkeypatch.delenv(name, raising=False)

        assert PipelineParametersHandler.build_params()[name] is False
