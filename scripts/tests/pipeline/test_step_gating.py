import os
from unittest.mock import patch

os.environ.setdefault("CI_PROJECT_DIR", "/tmp")
os.environ.setdefault("ENV_NAMES", "cluster-01/env-01")
os.environ.setdefault("CLUSTER_NAME", "cluster-01")
os.environ.setdefault("ENVIRONMENT_NAME", "env-01")

import pytest
import subprocess
from unittest.mock import Mock

from envgenehelper.models import PipelineType

from pipeline.orchestrator import (
    ArgoDpgExtensionStep,
    AppregdefRenderStep,
    CleanupStep,
    DeployPostfixNamespaceMapStep,
    EnvBuildStep,
    GenerateEffectiveSetStep,
    ProcessDeploymentPlanStep,
    ProcessSdStep,
    RegdefV2AdapterStep,
)
from pipeline.pipeline_parameters import PipelineParametersHandler
from pipeline import orchestrator

GITLAB_DEPLOY = PipelineType.GITLAB_DEPLOY.value


@pytest.fixture(autouse=True)
def pipeline_env(monkeypatch, tmp_path):
    monkeypatch.setenv("CI_PROJECT_DIR", str(tmp_path))
    monkeypatch.setenv("ENV_NAMES", "cluster-01/env-01")
    monkeypatch.setenv("ENV_BUILDER", "false")
    monkeypatch.setenv("GENERATE_EFFECTIVE_SET", "false")
    monkeypatch.setenv("PIPELINE_TYPE", "")
    monkeypatch.setenv("APPLICATION_VERSIONS", "")


def _ctx(**overrides) -> PipelineParametersHandler:
    for key, value in overrides.items():
        os.environ[key] = str(value).lower() if isinstance(value, bool) else str(value)
    return PipelineParametersHandler.from_env()


class TestStepGating:
    @pytest.mark.unit
    def test_argo_dpg_extension_skips_when_plugin_is_unavailable(self, monkeypatch):
        plugin_paths: list[str] = []

        class Plugin:
            def __init__(self, **kwargs):
                plugin_paths.append(kwargs["plugins_dir"])
                self.modules = []

            def run(self):
                pass

        monkeypatch.setattr("pipeline.orchestrator.PluginEngine", Plugin)

        ctx = _ctx(PIPELINE_TYPE=GITLAB_DEPLOY, OPERATION_TYPE="DEPLOY")

        assert not ArgoDpgExtensionStep().should_run(ctx)
        assert plugin_paths[-1] == "/module/scripts/plugins/argo_dpg"

    @pytest.mark.unit
    @pytest.mark.parametrize("operation, bgd_operation, expected", [
        ("DEPLOY", "", True),
        ("CLEAN", "", True),
        ("BGD", "warmup", True),
        ("BGD", "promote", False),
    ])
    def test_argo_dpg_extension_gates_supported_operations(
        self, monkeypatch, operation, bgd_operation, expected
    ):
        class Plugin:
            modules = [object()]

            def __init__(self, **kwargs):
                pass

            def run(self):
                pass

        monkeypatch.setattr("pipeline.orchestrator.PluginEngine", Plugin)
        ctx = _ctx(
            PIPELINE_TYPE=GITLAB_DEPLOY,
            OPERATION_TYPE=operation,
            BGD_OPERATION=bgd_operation,
        )

        assert ArgoDpgExtensionStep().should_run(ctx) == expected

    @pytest.mark.unit
    def test_argo_dpg_extension_invokes_plugin(self, monkeypatch):
        calls: list[str] = []

        class Plugin:
            modules = [object()]

            def __init__(self, **kwargs):
                pass

            def run(self):
                calls.append("run")

        monkeypatch.setattr("pipeline.orchestrator.PluginEngine", Plugin)
        step = ArgoDpgExtensionStep()

        step.execute(None)

        assert calls == ["run"]

    @pytest.mark.unit
    def test_gitlab_deploy_runs_appregdef_render_and_deploy_plan(self):
        ctx = _ctx(PIPELINE_TYPE=GITLAB_DEPLOY)

        assert AppregdefRenderStep().should_run(ctx)
        assert DeployPostfixNamespaceMapStep().should_run(ctx)
        assert ProcessDeploymentPlanStep().should_run(ctx)
        assert EnvBuildStep().should_run(ctx)
        assert not ProcessSdStep().should_run(ctx)

    @pytest.mark.unit
    def test_env_builder_legacy_flow(self):
        ctx = _ctx(ENV_BUILDER="true", SD_VERSION="Cloud-Core:1.0")

        assert AppregdefRenderStep().should_run(ctx)
        assert DeployPostfixNamespaceMapStep().should_run(ctx)
        assert ProcessSdStep().should_run(ctx)
        assert EnvBuildStep().should_run(ctx)
        assert not ProcessDeploymentPlanStep().should_run(ctx)

    @pytest.mark.unit
    def test_legacy_sd_version_runs_appregdef_render_without_env_builder(self):
        ctx = _ctx(ENV_BUILDER="false", SD_VERSION="Cloud-Core:1.0")

        assert AppregdefRenderStep().should_run(ctx)

    @pytest.mark.unit
    @pytest.mark.parametrize("env_builder, sd_version, generate_effective_set, expected", [
        ("true", "Cloud-Core:1.0", "true", True),
        ("false", "Cloud-Core:1.0", "true", False),
        ("true", "", "true", True),
        ("true", "Cloud-Core:1.0", "false", True),
        ("true", "", "false", False),
    ])
    def test_legacy_regdefv2_adapter_requires_env_builder_and_sd_or_effective_set(self, env_builder, sd_version,
                                                                                  generate_effective_set, expected):
        ctx = _ctx(ENV_BUILDER=env_builder, SD_VERSION=sd_version,
                   GENERATE_EFFECTIVE_SET=generate_effective_set)

        assert RegdefV2AdapterStep().should_run(ctx) == expected

    @pytest.mark.unit
    @pytest.mark.parametrize("operation, bgd_operation, expected", [
        ("DEPLOY", "", True),
        ("CLEAN", "", False),
        ("BGD", "warmup", True),
        ("BGD", "promote", False),
    ])
    def test_gitlab_deploy_regdefv2_adapter_gating(self, operation, bgd_operation, expected):
        ctx = _ctx(PIPELINE_TYPE=GITLAB_DEPLOY, OPERATION_TYPE=operation, BGD_OPERATION=bgd_operation)

        assert RegdefV2AdapterStep().should_run(ctx) == expected

    @pytest.mark.unit
    def test_process_sd_skipped_for_gitlab_deploy_even_with_application_versions(self):
        ctx = _ctx(PIPELINE_TYPE=GITLAB_DEPLOY, APPLICATION_VERSIONS="Cloud-Core:1.0")

        assert not ProcessSdStep().should_run(ctx)

    @pytest.mark.unit
    @pytest.mark.parametrize("force_steps", [False, True])
    def test_clean_skips_rendering_build_and_calculator_even_when_forced(self, force_steps):
        ctx = _ctx(PIPELINE_TYPE=GITLAB_DEPLOY, OPERATION_TYPE="CLEAN",
                   ENV_BUILDER=force_steps, GENERATE_EFFECTIVE_SET=force_steps)

        for step in (AppregdefRenderStep(), RegdefV2AdapterStep(), DeployPostfixNamespaceMapStep(),
                     ProcessDeploymentPlanStep(), EnvBuildStep(), GenerateEffectiveSetStep()):
            assert not step.should_run(ctx), step.name
        assert CleanupStep().should_run(ctx)

    @pytest.mark.unit
    @pytest.mark.parametrize("pipeline_type, operation, bgd_operation, expected", [
        (GITLAB_DEPLOY, "DEPLOY", "", True),
        (GITLAB_DEPLOY, "CLEAN", "", False),
        (GITLAB_DEPLOY, "BGD", "warmup", False),
        ("LEGACY", "DEPLOY", "", True),
        ("LEGACY", "CLEAN", "", False),
        ("LEGACY", "BGD", "warmup", False),
    ])
    def test_deploy_postfix_namespace_map_gating(self, pipeline_type, operation, bgd_operation, expected):
        ctx = _ctx(PIPELINE_TYPE=pipeline_type, OPERATION_TYPE=operation, BGD_OPERATION=bgd_operation)

        assert DeployPostfixNamespaceMapStep().should_run(ctx) == expected

    @pytest.mark.unit
    @pytest.mark.parametrize("pipeline_type, operation, bgd_operation, expected", [
        (GITLAB_DEPLOY, "DEPLOY", "", True),
        (GITLAB_DEPLOY, "CLEAN", "", False),
        (GITLAB_DEPLOY, "BGD", "warmup", False),
        ("LEGACY", "DEPLOY", "", True),
        ("LEGACY", "CLEAN", "", False),
        ("LEGACY", "BGD", "warmup", False),
    ])
    def test_reconcile_step_gating(self, pipeline_type, operation, bgd_operation, expected):
        ctx = _ctx(PIPELINE_TYPE=pipeline_type, OPERATION_TYPE=operation, BGD_OPERATION=bgd_operation)

        assert orchestrator.ReconcileDeployPlanStep().should_run(ctx) == expected

    @pytest.mark.parametrize("pipeline_type, operation", [
        ("LEGACY", "CLEAN"), ("GITLAB_DEPLOY", "DEPLOY"), ("GITLAB_DEPLOY", "BGD"),
    ])
    def test_cleanup_only_runs_for_gitlab_clean(self, pipeline_type, operation):
        assert not CleanupStep().should_run(_ctx(PIPELINE_TYPE=pipeline_type, OPERATION_TYPE=operation))

    def test_cleanup_step_only_reduces_plan(self, monkeypatch):
        reduce_plan = Mock()
        monkeypatch.setattr(orchestrator, "reduce_deployment_plan", reduce_plan)
        monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: pytest.fail(
            "ES cleanup must run outside the orchestrator after git_commit"))
        ctx = _ctx(PIPELINE_TYPE=GITLAB_DEPLOY, OPERATION_TYPE="CLEAN")

        CleanupStep().execute(ctx)

        reduce_plan.assert_called_once_with(ctx)

    @pytest.mark.unit
    @pytest.mark.parametrize("env_builder", ["false", "true"])
    def test_env_build_skipped_for_bgd(self, env_builder):
        ctx = _ctx(PIPELINE_TYPE=GITLAB_DEPLOY, OPERATION_TYPE="BGD", BGD_OPERATION="warmup",
                   ENV_BUILDER=env_builder)

        assert AppregdefRenderStep().should_run(ctx)
        assert not EnvBuildStep().should_run(ctx)

    @pytest.mark.unit
    def test_generate_effective_set_runs_for_deploy_and_warmup(self):
        for operation, bgd_operation in (("DEPLOY", ""), ("BGD", "warmup")):
            ctx = _ctx(PIPELINE_TYPE=GITLAB_DEPLOY, OPERATION_TYPE=operation, BGD_OPERATION=bgd_operation)

            assert GenerateEffectiveSetStep().should_run(ctx)

    @pytest.mark.unit
    def test_generate_effective_set_skipped_for_other_bgd_operations(self):
        for bgd_operation in ("promote", "commit", "rollback", "init-domain"):
            ctx = _ctx(PIPELINE_TYPE=GITLAB_DEPLOY, OPERATION_TYPE="BGD", BGD_OPERATION=bgd_operation)

            assert not GenerateEffectiveSetStep().should_run(ctx)

    @pytest.mark.unit
    def test_env_build_warns_about_profile_when_the_environment_is_not_built(self):
        ctx = _ctx(PIPELINE_TYPE=GITLAB_DEPLOY, OPERATION_TYPE="BGD", BGD_OPERATION="promote", PROFILE="prod")

        with patch("pipeline.orchestrator.logger") as logger:
            assert not EnvBuildStep().should_run(ctx)

        logger.warning.assert_called_once()

    @pytest.mark.unit
    def test_env_build_stays_silent_about_profile_when_it_builds(self):
        ctx = _ctx(PIPELINE_TYPE=GITLAB_DEPLOY, OPERATION_TYPE="DEPLOY", PROFILE="prod")

        with patch("pipeline.orchestrator.logger") as logger:
            assert EnvBuildStep().should_run(ctx)

        logger.warning.assert_not_called()

    @pytest.mark.unit
    def test_env_build_stays_silent_about_profile_when_it_is_not_set(self):
        ctx = _ctx(PIPELINE_TYPE=GITLAB_DEPLOY, OPERATION_TYPE="BGD", BGD_OPERATION="promote", PROFILE="")

        with patch("pipeline.orchestrator.logger") as logger:
            assert not EnvBuildStep().should_run(ctx)

        logger.warning.assert_not_called()

