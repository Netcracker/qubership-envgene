import os
from pathlib import Path

import pytest
import yaml
from envgene.instance.sd import SD_FILE_NAME
from envgene.core.enums import OperationType
from envgene.instance.effective_set import GenerationMode
from envgene.instance.environment import Environment
from envgene.crypto.cred_store import open_cred_store
from envgene.plugins.engine import PluginEngine
from envgene.common.logging import logger

from scripts.tests.base_test import BaseTest
from scripts.tests.sd.test_sd_helpers import do_prerequisites, assert_sd_contents, load_test_pipeline_sd_data

os.environ['ENVIRONMENT_NAME'] = "temporary"
os.environ['CLUSTER_NAME'] = "temporary"
os.environ['CI_PROJECT_DIR'] = "temporary"

from sd.process_sd import get_appdef_for_app, handle_sd
from pipeline.pipeline_parameters import PipelineParametersHandler

TEST_CASES_POSITIVE = [
    "TC-001-002",
    "TC-001-004",
    "TC-001-006",
    "TC-001-008",
    "TC-001-010",
    "TC-001-012",
    "TC-001-014",
    "TC-001-016",
]

test_suits_map = {
    "basic_not_first": ["TC-001-010", "TC-001-012"],
    "basic_first": ["TC-001-002", "TC-001-004"],
    "exclude": ["TC-001-014", "TC-001-016"],
    "replace": ["TC-001-008", "TC-001-006"]
}

FEATURE_TEST_DIR = "test_handle_sd"


def make_handler(output_dir, cluster, env_name, sd_source_type, sd_version, sd_data, sd_delta, sd_merge_mode,
                 operation_type=OperationType.DEPLOY):
    return PipelineParametersHandler(
        params={
            'SD_SOURCE_TYPE': sd_source_type,
            'SD_VERSION': sd_version,
            'SD_DATA': sd_data,
            'SD_DELTA': sd_delta,
            'SD_REPO_MERGE_MODE': sd_merge_mode,
            'OPERATION_TYPE': operation_type.value if operation_type else OperationType.DEPLOY.value,
            'NAMESPACE_NAMES': '',
        },
        sensitive_params=[],
        internal_params={
            'FULL_ENV_NAME': f"{cluster}/{env_name}",
            'CLUSTER_NAME': cluster,
            'ENVIRONMENT_NAME': env_name,
        },
        full_env_name=f"{cluster}/{env_name}",
        cluster_name=cluster,
        env_name=env_name,
        es_generation_mode=GenerationMode.FULL,
        work_dir=output_dir,
    )


class TestSdProcessArtifact(BaseTest):
    def setup_method(self):
        self.env_name = "env-01"
        self.cluster = "cluster-01"
        self.full_env_name = f"{self.cluster}/{self.env_name}"

        self.set_ci_project_dir(self.output_dir / FEATURE_TEST_DIR)
        self.test_data_dir = self.test_data_dir / FEATURE_TEST_DIR
        self.output_dir = self.output_dir / FEATURE_TEST_DIR

        os.environ["FULL_ENV_NAME"] = self.full_env_name
        os.environ["ENVIRONMENT_NAME"] = self.env_name
        os.environ["CLUSTER_NAME"] = self.cluster

    @pytest.mark.parametrize("test_case_name", TEST_CASES_POSITIVE)
    def test_sd_positive(self, test_case_name):
        with open_cred_store():
            env = Environment(self.output_dir, self.cluster, self.env_name)
            do_prerequisites(SD_FILE_NAME, self.test_data_dir, self.output_dir, test_case_name, env, test_suits_map)
            logger.info(f"Starting SD test:\n\tTest case: {test_case_name}")

            sd_data, sd_source_type, sd_version, sd_delta, sd_merge_mode = load_test_pipeline_sd_data(
                self.test_data_dir, test_case_name)

            handler = make_handler(self.output_dir, self.cluster, self.env_name,
                                   sd_source_type, sd_version, sd_data, sd_delta, sd_merge_mode)
            handle_sd(handler)

        assert_sd_contents(self.test_data_dir, env.env_path, test_case_name, test_suits_map)
        logger.info(f"=====SUCCESS - {test_case_name}======")


APP_DEF = {
    "name": "app-1",
    "registryName": "registry-1",
    "artifactId": "artifactId",
    "groupId": "groupId",
    "supportParallelDeploy": True,
    "deployParameters": {},
    "technicalConfigurationParameters": {},
}

REG_DEF = {
    "name": "registry-1",
    "credentialsId": "credentials-1",
    "mavenConfig": {
        "repositoryDomainName": "https://maven.example.com/",
        "targetSnapshot": "snapshot",
        "targetStaging": "staging",
        "targetRelease": "release",
    },
    "dockerConfig": {},
}


def _write(path: Path, content: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(content))


def _ctx() -> PipelineParametersHandler:
    return PipelineParametersHandler.from_env()


def _plugins() -> PluginEngine:
    return PluginEngine(plugins_dir="/module/scripts/plugins/handle_sd_plugins")


class TestGetAppdefForApp:
    @pytest.fixture(autouse=True)
    def pipeline_env(self, monkeypatch, tmp_path):
        saved_environ = dict(os.environ)
        monkeypatch.setenv("CI_PROJECT_DIR", str(tmp_path))
        monkeypatch.setenv("ENV_NAMES", "cluster-01/env-01")
        monkeypatch.setenv("PIPELINE_TYPE", "")
        monkeypatch.setenv("JSON_SCHEMAS_DIR", str(Path(__file__).resolve().parents[3] / "schemas"))
        (tmp_path / "configuration").mkdir()
        (tmp_path / "configuration" / "config.yml").write_text("crypt: false\n")
        _write(tmp_path / "regdefs" / "registry-1.yml", REG_DEF)
        yield
        os.environ.clear()
        os.environ.update(saved_environ)

    @pytest.mark.unit
    def test_root_appdef_wins_over_env_appdef(self, tmp_path):
        _write(tmp_path / "appdefs" / "app-1.yml", {**APP_DEF, "artifactId": "root-artifact"})
        _write(tmp_path / "environments" / "cluster-01" / "env-01" / "AppDefs" / "app-1.yml",
               {**APP_DEF, "artifactId": "env-artifact"})

        app_def = get_appdef_for_app("app-1:1.0.0", _plugins(), _ctx())

        assert app_def.artifact_id == "root-artifact"

    @pytest.mark.unit
    def test_env_appdef_is_used_when_root_has_none(self, tmp_path):
        _write(tmp_path / "environments" / "cluster-01" / "env-01" / "AppDefs" / "app-1.yml",
               {**APP_DEF, "artifactId": "env-artifact"})

        app_def = get_appdef_for_app("app-1:1.0.0", _plugins(), _ctx())

        assert app_def.artifact_id == "env-artifact"

    @pytest.mark.unit
    def test_root_regdef_wins_over_env_regdef(self, tmp_path):
        _write(tmp_path / "appdefs" / "app-1.yml", APP_DEF)
        _write(tmp_path / "environments" / "cluster-01" / "env-01" / "RegDefs" / "registry-1.yml",
               {**REG_DEF, "mavenConfig": {**REG_DEF["mavenConfig"], "targetRelease": "env-release"}})

        app_def = get_appdef_for_app("app-1:1.0.0", _plugins(), _ctx())

        assert app_def.registry.maven_config.target_release == "release"

    @pytest.mark.unit
    def test_env_regdef_is_used_when_root_has_none(self, tmp_path):
        (tmp_path / "regdefs" / "registry-1.yml").unlink()
        _write(tmp_path / "appdefs" / "app-1.yml", APP_DEF)
        _write(tmp_path / "environments" / "cluster-01" / "env-01" / "RegDefs" / "registry-1.yml",
               {**REG_DEF, "mavenConfig": {**REG_DEF["mavenConfig"], "targetRelease": "env-release"}})

        app_def = get_appdef_for_app("app-1:1.0.0", _plugins(), _ctx())

        assert app_def.registry.maven_config.target_release == "env-release"

    @pytest.mark.unit
    def test_transient_regdef_is_used_before_root_and_env(self, tmp_path):
        transient_regdefs_dir = tmp_path / "tmp" / "envgene-regdefv2-adapter" / "RegDefs"
        _write(transient_regdefs_dir / "registry-1.yml",
               {**REG_DEF, "mavenConfig": {**REG_DEF["mavenConfig"], "targetRelease": "transient-release"}})
        _write(tmp_path / "appdefs" / "app-1.yml", APP_DEF)
        _write(tmp_path / "environments" / "cluster-01" / "env-01" / "RegDefs" / "registry-1.yml", REG_DEF)
        ctx = _ctx()
        ctx.transient_regdefs_dir = transient_regdefs_dir

        app_def = get_appdef_for_app("app-1:1.0.0", _plugins(), ctx)

        assert app_def.registry.maven_config.target_release == "transient-release"
