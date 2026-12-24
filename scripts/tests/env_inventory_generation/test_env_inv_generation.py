from os import environ
from pathlib import Path

import yaml
from inventory.env_inventory_generation import generate_env_new_approach, handle_objects, Place, resolve_path, INVENTORY, Action
from envgene.crypto.cred_store import open_cred_store
from envgene.yaml.io import readYaml
from envgene.instance.environment import get_cluster_name_from_full_name, get_environment_name_from_full_name
from envgene.files.ops import is_dir_empty
from envgene.core.models.profiles import ResourceProfileModel
from tests.test_helpers import TestHelpers
from build_env.jinja.jinja import create_jinja_env
from scripts.tests.base_test import BaseTest
from envgene.yaml.io import write_yaml_file

FEATURE_TEST_DIR = "test_inventory_generation"


class TestEnvInvGen(BaseTest):
    full_env_name = "cluster-01/env-01"
    env_dir = ""
    site_dir = ""
    cluster_dir = ""
    config_dir = ""
    action: Action = None

    def setup_method(self):
        self.set_ci_project_dir(FEATURE_TEST_DIR, "output")
        self.expected_dir = self.test_data_dir / FEATURE_TEST_DIR / "expected"
        TestHelpers.clean_test_dir(self.ci_project_dir)

        self.env_name = get_environment_name_from_full_name(self.full_env_name)
        self.cluster = get_cluster_name_from_full_name(self.full_env_name)

        environ["ENVIRONMENT_NAME"] = self.env_name
        environ["CLUSTER_NAME"] = self.cluster
        environ["FULL_ENV_NAME"] = self.full_env_name

        site = Path(self.ci_project_dir) / "environments"
        self.site_dir = site
        self.cluster_dir = self.site_dir / self.cluster
        self.env_dir = site / self.full_env_name

        self.config_dir = self.ci_project_dir / "configuration" / "config.yml"
        write_yaml_file(self.config_dir, yaml.safe_load("crypt: false\n"))

    def set_inv_content(self):
        places = [p.value for p in Place]
        template = create_jinja_env(self.test_data_dir / FEATURE_TEST_DIR / "input").get_template("content.yml.j2")
        content = template.render(places=places, action=self.action.value, env=self.env_name, cluster=self.cluster)
        environ["ENV_INVENTORY_CONTENT"] = content

    def test_resolve_path(self):
        env_dir = Path("/repo/environments/cluster-01/env-01")
        cases = [
            (Place.ENV, "parameters", INVENTORY, "ps1",
             "/repo/environments/cluster-01/env-01/Inventory/parameters/ps1.yml"),
            (Place.CLUSTER, "parameters", INVENTORY, "ps1", "/repo/environments/cluster-01/parameters/ps1.yml"),
            (Place.SITE, "parameters", INVENTORY, "ps1", "/repo/environments/parameters/ps1.yml"),
            (Place.ENV, "credentials", INVENTORY, "cred1",
             "/repo/environments/cluster-01/env-01/Inventory/credentials/cred1.yml"),
            (Place.CLUSTER, "credentials", INVENTORY, "cred1", "/repo/environments/cluster-01/credentials/cred1.yml"),
            (Place.SITE, "credentials", INVENTORY, "cred1", "/repo/environments/credentials/cred1.yml"),
            (Place.ENV, "resource_profiles", INVENTORY, "rp1",
             "/repo/environments/cluster-01/env-01/Inventory/resource_profiles/rp1.yml"),
            (Place.CLUSTER, "resource_profiles", INVENTORY, "rp1",
             "/repo/environments/cluster-01/resource_profiles/rp1.yml"),
            (Place.SITE, "resource_profiles", INVENTORY, "rp1", "/repo/environments/resource_profiles/rp1.yml"),
            (Place.ENV, "shared_template_variables", "", "stv1",
             "/repo/environments/cluster-01/env-01/shared_template_variables/stv1.yml"),
            (Place.CLUSTER, "shared_template_variables", "", "stv1",
             "/repo/environments/cluster-01/shared_template_variables/stv1.yml"),
            (Place.SITE, "shared_template_variables", "", "stv1",
             "/repo/environments/shared_template_variables/stv1.yml"),
        ]
        for place, subdir, inventory, name, expected in cases:
            result_path = resolve_path(env_dir, place, subdir, name, inventory)
            assert result_path == Path(expected)

    def test_gen_env_create_delete(self):
        self.action = Action.CREATE_OR_REPLACE
        self.set_inv_content()

        with open_cred_store():
            generate_env_new_approach()

        TestHelpers.assert_dirs_content(self.ci_project_dir, self.expected_dir, check_for_extra_files=True,
                                        check_for_missing_files=True)

        self.action = Action.DELETE
        self.set_inv_content()

        with open_cred_store():
            generate_env_new_approach()

        assert is_dir_empty(self.site_dir / "parameters")
        assert is_dir_empty(self.site_dir / "credentials")
        assert is_dir_empty(self.site_dir / "resource_profiles")
        assert is_dir_empty(self.site_dir / "shared_template_variables")

        assert self.cluster_dir.exists()
        assert is_dir_empty(self.cluster_dir / "parameters")
        assert is_dir_empty(self.cluster_dir / "credentials")
        assert is_dir_empty(self.cluster_dir / "resource_profiles")
        assert is_dir_empty(self.cluster_dir / "shared_template_variables")

        assert not self.env_dir.exists()

    def test_env_template_version(self):
        self.action = Action.CREATE_OR_REPLACE
        self.set_inv_content()
        updated_version = "template:v0.0.0"
        environ["ENV_TEMPLATE_VERSION"] = updated_version

        with open_cred_store():
            generate_env_new_approach()

        inventory_path = Path(
            self.ci_project_dir) / "environments" / self.full_env_name / INVENTORY / "env_definition.yml"
        inventory = readYaml(inventory_path, safe_load=True)
        assert inventory["envTemplate"]["artifact"] == updated_version

    def test_application_baseline_is_stored_in_override(self):
        content = {
            "name": "core-app-baseline",
            "baseline": "prod",
            "applications": [
                {"name": "Core", "baseline": "prod", "services": []},
                {
                    "name": "Billing",
                    "baseline": "prod-nonha",
                    "services": [{"name": "billing-api", "parameters": [{"name": "REPLICAS", "value": "3"}]}],
                },
            ],
        }
        objects = [{"place": Place.ENV.value, "action": Action.CREATE_OR_REPLACE.value, "content": content}]

        handle_objects(self.env_dir, objects, "resource_profiles", INVENTORY)

        written = readYaml(Path(self.env_dir) / INVENTORY / "resource_profiles" / "core-app-baseline.yml",
                           safe_load=True)
        assert written == content

        profile = ResourceProfileModel.model_validate(written)
        assert [app.baseline for app in profile.applications] == ["prod", "prod-nonha"]
