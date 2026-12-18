import logging

import pytest

from dpg.v1.internal.deployment_plan.deployment_plan import DeploymentPlanCalculator

from .deploy_plan_adapter import EnvgeneDeployPlan, adapt_sd_to_deploy_plan, reconcile_deploy_plan
from .errors import ReferenceError
from envgene_shared.utils.yaml_utils import openYaml, writeYamlToFile


@pytest.fixture(autouse=True)
def env_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("CI_PROJECT_DIR", str(tmp_path))
    monkeypatch.setenv("FULL_ENV_NAME", "cluster-01/env-01")
    return tmp_path / "environments" / "cluster-01" / "env-01"


class TestAdaptSdToDeployPlan:
    @pytest.mark.unit
    def test_uses_namespace_map_when_available(self, env_dir):
        sd_path = env_dir / "Inventory" / "solution-descriptor" / "sd.yaml"
        writeYamlToFile(sd_path, {"applications": [{"version": "App:1.0", "deployPostfix": "bss"}]})

        deploy_plan = adapt_sd_to_deploy_plan({"bss": "dev-bss"})

        assert len(deploy_plan.entities) == 1
        entity = deploy_plan.entities[0]
        assert entity.version == "App:1.0"
        assert entity.deploy_postfix == "bss"
        assert entity.namespace == "dev-bss"

    @pytest.mark.unit
    def test_uses_selected_bgd_namespace_when_map_contains_both_sides(self, env_dir, monkeypatch):
        sd_path = env_dir / "Inventory" / "solution-descriptor" / "sd.yaml"
        writeYamlToFile(sd_path, {"applications": [{"version": "App:1.0", "deployPostfix": "bss"}]})
        monkeypatch.setenv("BG_NS_TARGET", "origin")

        deploy_plan = adapt_sd_to_deploy_plan(
            {"bss": {"origin": "dev-bss-origin", "peer": "dev-bss-peer"}}
        )

        assert deploy_plan.entities[0].namespace == "dev-bss-origin"

    @pytest.mark.unit
    def test_raises_when_deploy_postfix_not_in_namespace_map(self, env_dir):
        sd_path = env_dir / "Inventory" / "solution-descriptor" / "sd.yaml"
        writeYamlToFile(sd_path, {"applications": [{"version": "App:1.0", "deployPostfix": "bss"}]})

        with pytest.raises(ReferenceError, match="bss"):
            adapt_sd_to_deploy_plan({"other-postfix": "dev-other"})

    @pytest.mark.unit
    def test_writes_deploy_plan_to_disk(self, env_dir):
        sd_path = env_dir / "Inventory" / "solution-descriptor" / "sd.yaml"
        writeYamlToFile(sd_path, {"applications": [{"version": "App:1.0", "deployPostfix": "bss"}]})

        adapt_sd_to_deploy_plan({"bss": "dev-bss"})

        written = openYaml(EnvgeneDeployPlan.path())
        assert written == [{"version": "App:1.0", "deployPostfix": "bss", "namespace": "dev-bss",
                             "wave": 0, "generationType": "UniqForApp", "generationId": ""}]

    @pytest.mark.unit
    def test_empty_sd_produces_empty_deploy_plan(self, env_dir):
        deploy_plan = adapt_sd_to_deploy_plan({})

        assert deploy_plan.entities == []


class TestEnvgeneDeployPlanDpPath:
    @pytest.mark.unit
    def test_bare_construction_has_no_dp_path(self, env_dir):
        assert EnvgeneDeployPlan(entities=[]).dp_path is None

    @pytest.mark.unit
    def test_read_binds_dp_path_to_explicit_source(self, env_dir):
        dp_path = env_dir / "Inventory" / "delta-deploy-plan.yml"
        writeYamlToFile(dp_path, [])

        plan = EnvgeneDeployPlan.read(dp_path)

        assert plan.dp_path == dp_path

    @pytest.mark.unit
    def test_read_defaults_dp_path_to_full_path(self, env_dir):
        writeYamlToFile(EnvgeneDeployPlan.path(), [])

        plan = EnvgeneDeployPlan.read()

        assert plan.dp_path == EnvgeneDeployPlan.path()

    @pytest.mark.unit
    def test_write_binds_dp_path_to_explicit_target(self, env_dir):
        delta_path = EnvgeneDeployPlan.delta_path()
        plan = EnvgeneDeployPlan(entities=[])

        plan.write(delta_path)

        assert plan.dp_path == delta_path
        assert delta_path.is_file()

    @pytest.mark.unit
    def test_write_defaults_dp_path_to_full_path(self, env_dir):
        plan = EnvgeneDeployPlan(entities=[])

        plan.write()

        assert plan.dp_path == EnvgeneDeployPlan.path()
        assert EnvgeneDeployPlan.path().is_file()


class TestReconcileDeployPlan:
    @pytest.mark.unit
    def test_drops_entries_of_removed_namespace(self):
        saved = EnvgeneDeployPlan.from_dict([
            {"version": "app-a:1.0", "deployPostfix": "kept-ns", "namespace": "billing"},
            {"version": "app-b:2.0", "deployPostfix": "gone-ns", "namespace": "old-name"},
        ])

        reconciled = reconcile_deploy_plan(saved, {"kept-ns": "billing"})

        assert [(e.version, e.namespace) for e in reconciled.entities] == [("app-a:1.0", "billing")]

    @pytest.mark.unit
    def test_moves_entries_to_new_name_when_namespace_renamed_and_app_not_redeployed(self):
        saved = EnvgeneDeployPlan.from_dict([
            {"version": "app-c:1.0", "deployPostfix": "renamed-ns", "namespace": "old-name"},
        ])

        reconciled = reconcile_deploy_plan(saved, {"renamed-ns": "new-name"})

        assert [(e.version, e.namespace) for e in reconciled.entities] == [("app-c:1.0", "new-name")]

    @pytest.mark.unit
    def test_moves_renamed_entries_when_run_redeploys_the_application(self):
        saved = EnvgeneDeployPlan.from_dict([
            {"version": "app-c:1.0", "deployPostfix": "renamed-ns", "namespace": "old-name"},
            {"version": "app-e:1.0", "deployPostfix": "renamed-ns", "namespace": "old-name"},
        ])
        current = EnvgeneDeployPlan.from_dict([
            {"version": "app-e:2.0", "deployPostfix": "renamed-ns", "namespace": "new-name"},
        ])

        reconciled = reconcile_deploy_plan(saved, {"renamed-ns": "new-name"})

        # a rename moves the saved entries even when the run re-deploys the application
        assert [(e.version, e.namespace) for e in reconciled.entities] == [
            ("app-c:1.0", "new-name"), ("app-e:1.0", "new-name")]

        # under UniqForApp the merge collapses the moved entry and this run's entry into one
        merged = DeploymentPlanCalculator.merge(source=reconciled, dest=current)
        app_e = [e for e in merged.entities if e.version.startswith("app-e")]
        assert len(app_e) == 1
        assert app_e[0].version == "app-e:2.0"
        assert app_e[0].namespace == "new-name"

    @pytest.mark.unit
    def test_uniq_for_version_keeps_carried_over_versions_under_the_new_namespace(self):
        saved = EnvgeneDeployPlan.from_dict([
            {"version": "app-c:1.0", "deployPostfix": "renamed-ns", "namespace": "old-name",
             "generationType": "UniqForVersion"},
            {"version": "app-c:2.0", "deployPostfix": "renamed-ns", "namespace": "old-name",
             "generationType": "UniqForVersion"},
        ])
        current = EnvgeneDeployPlan.from_dict([
            {"version": "app-c:3.0", "deployPostfix": "renamed-ns", "namespace": "new-name",
             "generationType": "UniqForVersion"},
        ])

        reconciled = reconcile_deploy_plan(saved, {"renamed-ns": "new-name"})
        merged = DeploymentPlanCalculator.merge(source=reconciled, dest=current)

        # carried-over versions plus this run's version, each once, all under the new namespace
        assert [(e.version, e.namespace) for e in merged.entities] == [
            ("app-c:1.0", "new-name"), ("app-c:2.0", "new-name"), ("app-c:3.0", "new-name")]

    @pytest.mark.unit
    def test_uniq_for_run_keeps_every_run_entry_under_the_new_namespace(self):
        saved = EnvgeneDeployPlan.from_dict([
            {"version": "app-c:1.0", "deployPostfix": "renamed-ns", "namespace": "old-name",
             "generationType": "UniqForRun",
             "generationId": "019492ea-4c1f-7d17-8a3b-9c2e5f0d4b6a"},
        ])
        current = EnvgeneDeployPlan.from_dict([
            {"version": "app-c:2.0", "deployPostfix": "renamed-ns", "namespace": "new-name",
             "generationType": "UniqForRun",
             "generationId": "019492ea-9b2c-7e58-9f41-2d6a8c0e3b5f"},
        ])

        reconciled = reconcile_deploy_plan(saved, {"renamed-ns": "new-name"})
        merged = DeploymentPlanCalculator.merge(source=reconciled, dest=current)

        # each run keeps its own entry under the new namespace, nothing under the old one
        assert [(str(e.generation_id), e.version, e.namespace) for e in merged.entities] == [
            ("019492ea-4c1f-7d17-8a3b-9c2e5f0d4b6a", "app-c:1.0", "new-name"),
            ("019492ea-9b2c-7e58-9f41-2d6a8c0e3b5f", "app-c:2.0", "new-name")]

    @pytest.mark.unit
    def test_keeps_blue_green_entries_untouched(self):
        saved = EnvgeneDeployPlan.from_dict([
            {"version": "app-d:1.0", "deployPostfix": "bg-ns", "namespace": "bg-origin"},
        ])

        reconciled = reconcile_deploy_plan(saved, {"bg-ns": {"origin": "bg-origin", "peer": "bg-peer"}})

        assert [(e.version, e.namespace) for e in reconciled.entities] == [("app-d:1.0", "bg-origin")]

    @pytest.mark.unit
    def test_keeps_entries_without_deploy_postfix(self):
        saved = EnvgeneDeployPlan.from_dict([
            {"version": "app-f:1.0", "namespace": "billing"},
        ])

        reconciled = reconcile_deploy_plan(saved, {"other-ns": "billing"})

        assert [(e.version, e.namespace) for e in reconciled.entities] == [("app-f:1.0", "billing")]

    @pytest.mark.unit
    def test_empty_namespace_map_with_saved_entries_raises(self):
        saved = EnvgeneDeployPlan.from_dict([
            {"version": "app-a:1.0", "deployPostfix": "kept-ns", "namespace": "billing"},
        ])

        with pytest.raises(ValueError, match="empty"):
            reconcile_deploy_plan(saved, {})

    @pytest.mark.unit
    def test_empty_namespace_map_with_no_saved_entries_proceeds(self):
        reconciled = reconcile_deploy_plan(EnvgeneDeployPlan(entities=[]), {})

        assert reconciled.entities == []

    @pytest.mark.unit
    def test_drops_removed_postfix_entries_when_application_is_reassigned_to_a_rendered_postfix(self):
        saved = EnvgeneDeployPlan.from_dict([
            {"version": "app-g:1.0", "deployPostfix": "old-postfix", "namespace": "old-name"},
        ])
        current = EnvgeneDeployPlan.from_dict([
            {"version": "app-g:2.0", "deployPostfix": "new-postfix", "namespace": "new-name"},
        ])

        reconciled = reconcile_deploy_plan(saved, {"new-postfix": "new-name"})
        merged = DeploymentPlanCalculator.merge(source=reconciled, dest=current)

        # the stale entry under the removed deployPostfix is gone, the run's entry stands alone
        assert [(e.version, e.deploy_postfix, e.namespace) for e in merged.entities] == [
            ("app-g:2.0", "new-postfix", "new-name")]

    @pytest.mark.unit
    def test_warns_per_removed_or_renamed_entry(self, caplog, monkeypatch):
        from envgene_shared.utils.logger import logger
        monkeypatch.setattr(logger, "propagate", True)
        saved = EnvgeneDeployPlan.from_dict([
            {"version": "app-b:1.0", "deployPostfix": "gone-ns", "namespace": "old-name"},
            {"version": "app-b:2.0", "deployPostfix": "gone-ns", "namespace": "old-name"},
            {"version": "app-c:1.0", "deployPostfix": "renamed-ns", "namespace": "old-name"},
        ])

        with caplog.at_level(logging.WARNING):
            reconcile_deploy_plan(saved, {"renamed-ns": "new-name"})

        warnings = [record.getMessage() for record in caplog.records
                    if record.levelno >= logging.WARNING]
        # one warning per dropped entry, naming the application and its namespace
        gone_warnings = [message for message in warnings if "gone-ns" in message]
        assert len(gone_warnings) == 2
        assert all("app-b" in message and "old-name" in message for message in gone_warnings)
        assert sum("renamed-ns" in message for message in warnings) == 1
