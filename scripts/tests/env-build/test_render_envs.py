from os import environ

import pytest

from build_env.main import render_environment
from envgene.crypto.cred_store import open_cred_store
from envgene.files.ops import delete_dir_if_exists, get_all_files_in_dir
from envgene.yaml.io import dump_as_yaml_format
from envgene.common.logging import logger
from envgene.instance.store import open_current_env_instance_store
import os
from envgene.core.paths import render_workspace_dir
import shutil
from envgene.instance.environment import NamespaceRole
from tests.test_helpers import TestHelpers
from envgene.creds.external import detect_credential_mode

from scripts.tests.base_test import BaseTest

test_data = [
    # (cluster_name, environment_name, template)
    ("cluster-01", "env-01", "composite-prod", {}),
    ("cluster-01", "env-02", "composite-dev", {}),
    ("cluster-01", "env-03", "composite-dev", {}),
    ("cluster-01", "env-04", "simple", {}),
    ("cluster01", "env01", "test-01", {}),
    ("cluster01", "env03", "test-template-1", {}),
    ("cluster01", "env04", "test-template-2", {}),
    ("bgd-cluster", "bgd-env", "bgd", {}),
    ("bgd-cluster", "bgd-ns-artifacts-env", "bgd-ns-artifacts", {NamespaceRole.PEER: "test_data/test_templates_peer", NamespaceRole.ORIGIN: "test_data/test_templates_origin"}),
    ("cluster03", "rpo-replacement-mode", "simple", {}),
    ("cluster-01", "env-extcred", "extcred-template", {}),
    ("cluster-01", "env-cloud-override", "cloud-override", {}),
]


class TestEnvBuild(BaseTest):
    @pytest.fixture(scope="class", autouse=True)
    def setup_environments_dir(self):
        environments_dir = self.test_data_dir / "environments"
        shutil.rmtree(environments_dir, ignore_errors=True)
        shutil.copytree(self.test_data_dir / "test_environments", environments_dir)
        yield
        shutil.rmtree(environments_dir, ignore_errors=True)

    @pytest.fixture(autouse=True)
    def change_test_dir(self, monkeypatch):
        monkeypatch.chdir(self.base_dir)

    @pytest.mark.parametrize("cluster_name, env_name, version, extra_templates", test_data)
    def test_render_envs(self, cluster_name, env_name, version, extra_templates):
        g_templates_dirs = {
            NamespaceRole.COMMON: str((self.test_data_dir / "test_templates").resolve())
        }
        g_templates_dirs.update(extra_templates)

        g_inventory_dir = str((self.test_data_dir / "environments").resolve())

        os.environ['CI_COMMIT_REF_NAME'] = "branch_name"
        environ['FULL_ENV_NAME'] = cluster_name + '/' + env_name
        environ['CLUSTER_NAME'] = cluster_name
        environ['ENVIRONMENT_NAME'] = env_name
        environ['CI_PROJECT_DIR'] = str(self.test_data_dir)

        if version in ("bgd", "bgd-ns-artifacts"):
            os.environ["BG_NS_TARGET"] = "origin"
        else:
            os.environ.pop("BG_NS_TARGET", None)

        source_dir = str((self.test_data_dir / "test_environments" / cluster_name / env_name).resolve())
        generated_dir = f"{g_inventory_dir}/{cluster_name}/{env_name}"

        secret_stores_file = (self.test_data_dir / "environments" / "configuration" / "secret-stores.yml")
        source_secret_stores_file = (self.test_data_dir / "configuration" / "secret-stores.yml")
        if env_name == "env-extcred":
            secret_stores_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_secret_stores_file, secret_stores_file)
        else:
            secret_stores_file.unlink(missing_ok=True)

        delete_dir_if_exists(render_workspace_dir(self.test_data_dir))
        with open_cred_store(), open_current_env_instance_store(generated_dir, detect_credential_mode(g_inventory_dir)) as env_instance_store:
            render_environment(env_name, cluster_name, g_templates_dirs, g_inventory_dir, self.test_data_dir)
            env_instance_store.flush()
        files_to_compare = get_all_files_in_dir(source_dir)
        logger.info(dump_as_yaml_format(files_to_compare))
        TestHelpers.assert_dirs_content(source_dir, generated_dir, True, False)

