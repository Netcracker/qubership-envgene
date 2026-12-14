import json
import os
import shutil

import bg_manage.bg_manage as bg_manage
from envgene.core.paths import getEnvDefinitionPath
from envgene.instance.environment import NamespaceRole
from dpg.v1.internal.deployment_plan.models import DeployPlanEntity
from envgene.instance.deploy_plan import EnvgeneDeployPlan
from tests.test_helpers import TestHelpers
from envgene.yaml.io import openYaml
from scripts.tests.base_test import BaseTest
from envgene.yaml.io import write_yaml_file

FULL_ENV_NAME = "bgd-cluster/bgd-env"
FEATURE_TEST_DIR = "test_bg_manage"

BG_STATE_TEMPLATE = {
    "BGState": {
        "controllerNamespace": "bgd-env-app",
        "originNamespace": {
            "name": "bgd-env-origin-app",
            "state": "active",
            "version": "v5"
        },
        "peerNamespace": {
            "name": "bgd-env-peer-app",
            "state": "candidate",
            "version": "v6"
        },
        "updateTime": "2023-07-07T10:00:54Z"
    }
}


class TestBgManage(BaseTest):

    def setup_method(self):
        self.set_ci_project_dir(FEATURE_TEST_DIR)
        os.environ["FULL_ENV_NAME"] = FULL_ENV_NAME
        os.environ["BG_STATE"] = json.dumps(BG_STATE_TEMPLATE)
        self.test_data_path = self.test_data_dir / FEATURE_TEST_DIR
        self.env_path = self.test_data_path / "environments" / FULL_ENV_NAME
        self.origin_ns_path = self.env_path / "Namespaces" / "origin-app"
        self.peer_ns_path = self.env_path / "Namespaces" / "peer-app"

        shutil.rmtree(self.test_data_path / "environments", ignore_errors=True)
        shutil.copytree(self.test_data_path / "environments_sample", self.test_data_path / "environments")

        open(self.env_path / ".origin-active", 'w').close()
        open(self.env_path / ".peer-idle", 'w').close()

    def test_warmup_copies_active_to_candidate(self):
        extra_files, missing_files, mismatch, _ = TestHelpers.compare_dirs_content(
            self.origin_ns_path, self.peer_ns_path)
        assert extra_files and missing_files and mismatch, \
            "Namespaces don't have enough differences before the warm up operation test"

        ctx = type("Ctx", (), {})()
        ctx.deploy_plan = EnvgeneDeployPlan(entities=[
            DeployPlanEntity(version="some-app:1.0", deployPostfix="origin-app", namespace="bgd-env-origin-app"),
            DeployPlanEntity(version="stale-app:0.9", deployPostfix="peer-app", namespace="bgd-env-peer-app"),
        ])

        bg_manage.run_warmup(ctx)

        expected_diff = {
            "namespace.yml": '-name: "bgd-env-origin-app"\n'
                             '+name: "bgd-env-peer-app"\n'
        }
        TestHelpers.assert_dirs_content(self.origin_ns_path, self.peer_ns_path, True, True, expected_diff)

        dotfiles = {p.name for p in self.env_path.iterdir() if p.name.startswith('.') and p.is_file()}
        assert dotfiles == {".origin-active", ".peer-idle"}

        env_definition = openYaml(getEnvDefinitionPath(self.env_path))
        bg_ns_artifacts = env_definition["envTemplate"]["bgNsArtifacts"]
        assert bg_ns_artifacts["origin"] == "bgd:v1.1.0-origin"
        assert bg_ns_artifacts["peer"] == "bgd:v1.1.0-origin"

        assert [e.namespace for e in ctx.deploy_plan_delta.entities] == ["bgd-env-peer-app"]
        assert [e.deploy_postfix for e in ctx.deploy_plan_delta.entities] == ["origin-app"]
        assert ctx.deploy_plan_delta.dp_path == EnvgeneDeployPlan.delta_path()
        assert EnvgeneDeployPlan.delta_path().is_file()

        full_ids = {(e.version, e.namespace) for e in ctx.deploy_plan.entities}
        assert full_ids == {("some-app:1.0", "bgd-env-origin-app"), ("some-app:1.0", "bgd-env-peer-app")}, \
            "stale candidate entry must be replaced, not duplicated"
        assert ctx.deploy_plan.dp_path == EnvgeneDeployPlan.path()
        assert EnvgeneDeployPlan.path().is_file()

    def test_warmup_creates_candidate_bg_ns_artifact_when_absent(self):
        env_definition_path = getEnvDefinitionPath(self.env_path)
        env_definition = openYaml(env_definition_path)
        del env_definition["envTemplate"]["bgNsArtifacts"]["peer"]
        write_yaml_file(env_definition_path, env_definition)

        bg_manage.sync_bg_ns_artifacts(NamespaceRole.ORIGIN, NamespaceRole.PEER)

        bg_ns_artifacts = openYaml(env_definition_path)["envTemplate"]["bgNsArtifacts"]
        assert bg_ns_artifacts == {"origin": "bgd:v1.1.0-origin", "peer": "bgd:v1.1.0-origin"}

    def test_warmup_removes_candidate_bg_ns_artifact_when_active_absent(self):
        env_definition_path = getEnvDefinitionPath(self.env_path)
        env_definition = openYaml(env_definition_path)
        del env_definition["envTemplate"]["bgNsArtifacts"]["origin"]
        write_yaml_file(env_definition_path, env_definition)

        bg_manage.sync_bg_ns_artifacts(NamespaceRole.ORIGIN, NamespaceRole.PEER)

        bg_ns_artifacts = openYaml(env_definition_path)["envTemplate"]["bgNsArtifacts"]
        assert bg_ns_artifacts == {}

    def test_change_bg_state_writes_state_files(self):
        ctx = type("Ctx", (), {})()
        ctx.params = {"BG_STATE": os.environ["BG_STATE"]}

        bg_manage.run_change_bg_state(ctx)

        dotfiles = {p.name for p in self.env_path.iterdir() if p.name.startswith('.') and p.is_file()}
        assert dotfiles == {".origin-active", ".peer-candidate"}
