import logging

import pytest

from dpg.v1.internal.deployment_plan.deployment_plan import DeploymentPlanCalculator

from envgene.instance.deploy_plan import EnvgeneDeployPlan, adapt_sd_to_deploy_plan, reconcile_deploy_plan
from envgene.common.errors import ReferenceError
from envgene.yaml.io import openYaml
from envgene.yaml.io import write_yaml_file


@pytest.fixture(autouse=True)
def env_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("CI_PROJECT_DIR", str(tmp_path))
    monkeypatch.setenv("FULL_ENV_NAME", "cluster-01/env-01")
    return tmp_path / "environments" / "cluster-01" / "env-01"


class TestAdaptSdToDeployPlan:
    @pytest.mark.unit
    def test_uses_namespace_map_when_available(self, env_dir):
        sd_path = env_dir / "Inventory" / "solution-descriptor" / "sd.yaml"
        write_yaml_file(sd_path, {"applications": [{"version": "App:1.0", "deployPostfix": "bss"}]})

        deploy_plan = adapt_sd_to_deploy_plan({"bss": "dev-bss"})

        assert len(deploy_plan.entities) == 1
        entity = deploy_plan.entities[0]
        assert entity.version == "App:1.0"
        assert entity.deploy_postfix == "bss"
        assert entity.namespace == "dev-bss"

    @pytest.mark.unit
    def test_uses_selected_bgd_namespace_when_map_contains_both_sides(self, env_dir, monkeypatch):
        sd_path = env_dir / "Inventory" / "solution-descriptor" / "sd.yaml"
        write_yaml_file(sd_path, {"applications": [{"version": "App:1.0", "deployPostfix": "bss"}]})
        monkeypatch.setenv("BG_NS_TARGET", "origin")

        deploy_plan = adapt_sd_to_deploy_plan(
            {"bss": {"origin": "dev-bss-origin", "peer": "dev-bss-peer"}}
        )

        assert deploy_plan.entities[0].namespace == "dev-bss-origin"

    @pytest.mark.unit
    def test_raises_when_deploy_postfix_not_in_namespace_map(self, env_dir):
        sd_path = env_dir / "Inventory" / "solution-descriptor" / "sd.yaml"
        write_yaml_file(sd_path, {"applications": [{"version": "App:1.0", "deployPostfix": "bss"}]})

        with pytest.raises(ReferenceError, match="bss"):
            adapt_sd_to_deploy_plan({"other-postfix": "dev-other"})

    @pytest.mark.unit
    def test_writes_deploy_plan_to_disk(self, env_dir):
        sd_path = env_dir / "Inventory" / "solution-descriptor" / "sd.yaml"
        write_yaml_file(sd_path, {"applications": [{"version": "App:1.0", "deployPostfix": "bss"}]})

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
        write_yaml_file(dp_path, [])

        plan = EnvgeneDeployPlan.read(dp_path)

        assert plan.dp_path == dp_path

    @pytest.mark.unit
    def test_read_defaults_dp_path_to_full_path(self, env_dir):
        write_yaml_file(EnvgeneDeployPlan.path(), [])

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


class TestAdaptSkipsRemovedPostfixes:
    @pytest.mark.unit
    def test_skips_application_of_removed_postfix_with_warning(self, env_dir, warnings_log):
        write_yaml_file(env_dir / "Inventory" / "solution-descriptor" / "sd.yaml", {"applications": [
            {"version": "billing:1.0", "deployPostfix": "billing"}, {"version": "core-app:1.0", "deployPostfix": "core"}]})

        plan = adapt_sd_to_deploy_plan({"core": "env-core"}, removed_postfixes=frozenset({"billing"}))

        assert _entries(plan) == [("core-app:1.0", "core", "env-core")]
        assert any("billing:1.0" in m and "billing" in m for m in _warnings(warnings_log))

    @pytest.mark.unit
    def test_raises_for_unrendered_postfix_not_in_removed(self, env_dir):
        write_yaml_file(env_dir / "Inventory" / "solution-descriptor" / "sd.yaml", {"applications": [
            {"version": "app:1.0", "deployPostfix": "cor"}]})

        with pytest.raises(ReferenceError, match="'cor'"):
            adapt_sd_to_deploy_plan({"core": "env-core"}, removed_postfixes=frozenset({"billing"}))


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
        from envgene.common.logging import logger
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

    @pytest.mark.unit
    def test_renamed_entry_dropped_when_new_namespace_already_has_the_application(self):
        saved = _plan(("app:1.0", "core", "env-core-old"), ("app:2.0", "core", "env-core"))

        reconciled = reconcile_deploy_plan(saved, {"core": "env-core"})

        assert _entries(reconciled) == [("app:2.0", "core", "env-core")]

    @pytest.mark.unit
    def test_two_renamed_entries_of_one_application_keep_the_first(self, warnings_log):
        saved = _plan(("app:1.0", "core", "env-core-v1"), ("app:1.1", "core", "env-core-v2"))

        reconciled = reconcile_deploy_plan(saved, {"core": "env-core"})

        assert _entries(reconciled) == [("app:1.0", "core", "env-core")]
        assert any("app:1.1" in m and "env-core-v2" in m for m in _warnings(warnings_log))

    @pytest.mark.unit
    def test_entry_without_postfix_does_not_stop_the_reconciliation(self):
        saved = EnvgeneDeployPlan.from_dict([
            {"version": "app-f:1.0", "namespace": "billing"},
            {"version": "app:1.0", "deployPostfix": "core", "namespace": "env-core-old"},
        ])

        reconciled = reconcile_deploy_plan(saved, {"core": "env-core"})

        assert [(e.version, e.namespace) for e in reconciled.entities] == [
            ("app-f:1.0", "billing"), ("app:1.0", "env-core")]

    @pytest.mark.unit
    def test_duplicate_does_not_stop_the_next_rename(self):
        saved = _plan(("app:1.0", "core", "env-core-old"), ("app:2.0", "core", "env-core"),
                      ("other:1.0", "core", "env-core-old"))

        reconciled = reconcile_deploy_plan(saved, {"core": "env-core"})

        assert _entries(reconciled) == [("app:2.0", "core", "env-core"), ("other:1.0", "core", "env-core")]


BSS_PAIR = {"bss": {"origin": "env-bss-origin", "peer": "env-bss-peer"}}
COMMITTED_BGD = {"originNamespace": {"name": "env-bss-origin"}, "peerNamespace": {"name": "env-bss-peer"}}


def _plan(*entries):
    return EnvgeneDeployPlan.from_dict(
        [{"version": version, "deployPostfix": postfix, "namespace": namespace}
         for version, postfix, namespace in entries])


def _entries(plan):
    return [(e.version, e.deploy_postfix, e.namespace) for e in plan.entities]


def _warnings(caplog):
    return [record.getMessage() for record in caplog.records if record.levelno >= logging.WARNING]


@pytest.fixture
def warnings_log(caplog, monkeypatch):
    from envgene.common.logging import logger
    monkeypatch.setattr(logger, "propagate", True)
    caplog.set_level(logging.WARNING)
    return caplog


class TestReconcileBlueGreen:
    @pytest.mark.unit
    def test_bgd_pair_unchanged_keeps_both_sides(self):
        saved = _plan(("app:1.0", "bss", "env-bss-origin"), ("app:1.1", "bss", "env-bss-peer"))

        reconciled = reconcile_deploy_plan(saved, BSS_PAIR, COMMITTED_BGD)

        assert _entries(reconciled) == [("app:1.0", "bss", "env-bss-origin"), ("app:1.1", "bss", "env-bss-peer")]

    @pytest.mark.unit
    def test_bgd_side_not_chosen_by_bg_ns_target(self, monkeypatch):
        monkeypatch.setenv("BG_NS_TARGET", "PEER")
        saved = _plan(("app:1.0", "bss", "env-bss-origin-old"))
        committed_bgd = {"originNamespace": {"name": "env-bss-origin-old"},
                         "peerNamespace": {"name": "env-bss-peer"}}

        reconciled = reconcile_deploy_plan(
            saved, {"bss": {"origin": "env-bss-origin", "peer": "env-bss-peer"}}, committed_bgd)

        assert _entries(reconciled) == [("app:1.0", "bss", "env-bss-origin")]

    @pytest.mark.unit
    def test_bgd_peer_renamed_moves_entry_to_new_peer(self, warnings_log):
        saved = _plan(("app:1.0", "bss", "env-bss-peer"))

        reconciled = reconcile_deploy_plan(
            saved, {"bss": {"origin": "env-bss-origin", "peer": "env-bss-peer-new"}}, COMMITTED_BGD)

        assert _entries(reconciled) == [("app:1.0", "bss", "env-bss-peer-new")]
        assert any("env-bss-peer" in m and "env-bss-peer-new" in m for m in _warnings(warnings_log))

    @pytest.mark.unit
    def test_bgd_origin_renamed_moves_entry_to_new_origin(self):
        saved = _plan(("app:1.0", "bss", "env-bss-origin"))

        reconciled = reconcile_deploy_plan(
            saved, {"bss": {"origin": "env-bss-origin-new", "peer": "env-bss-peer"}}, COMMITTED_BGD)

        assert _entries(reconciled) == [("app:1.0", "bss", "env-bss-origin-new")]

    @pytest.mark.unit
    def test_bgd_both_sides_renamed(self):
        saved = _plan(("app:1.0", "bss", "env-bss-origin"), ("app:1.1", "bss", "env-bss-peer"))

        reconciled = reconcile_deploy_plan(
            saved, {"bss": {"origin": "env-bss-blue", "peer": "env-bss-green"}}, COMMITTED_BGD)

        assert _entries(reconciled) == [("app:1.0", "bss", "env-bss-blue"), ("app:1.1", "bss", "env-bss-green")]

    @pytest.mark.unit
    def test_bgd_peer_duplicate_dropped(self, warnings_log):
        saved = _plan(("app:1.0", "bss", "env-bss-peer-old"), ("app:1.0", "bss", "env-bss-peer"))

        reconciled = reconcile_deploy_plan(saved, BSS_PAIR, COMMITTED_BGD)

        assert _entries(reconciled) == [("app:1.0", "bss", "env-bss-peer")]
        assert any("env-bss-peer-old" in m for m in _warnings(warnings_log))

    @pytest.mark.unit
    def test_bgd_common_turned_into_pair_drops_entry(self, warnings_log):
        saved = _plan(("app:1.0", "bss", "env-bss"))

        reconciled = reconcile_deploy_plan(saved, BSS_PAIR, None)

        assert _entries(reconciled) == []
        assert any("app:1.0" in m and "env-bss" in m and "bss" in m for m in _warnings(warnings_log))

    @pytest.mark.unit
    def test_bgd_entry_older_than_bg_domain_dropped(self, warnings_log):
        saved = _plan(("app:1.0", "bss", "env-bss-peer-v1"))
        committed_bgd = {"originNamespace": {"name": "env-bss-origin"},
                         "peerNamespace": {"name": "env-bss-peer-v2"}}

        reconciled = reconcile_deploy_plan(saved, BSS_PAIR, committed_bgd)

        assert _entries(reconciled) == []
        assert any("env-bss-peer-v1" in m for m in _warnings(warnings_log))

    @pytest.mark.unit
    def test_bgd_pair_to_common_drops_application_on_both_sides(self, warnings_log):
        saved = _plan(("app:1.0", "bss", "env-bss-origin"), ("app:1.1", "bss", "env-bss-peer"))

        reconciled = reconcile_deploy_plan(saved, {"bss": "env-bss"}, COMMITTED_BGD)

        assert _entries(reconciled) == []
        messages = _warnings(warnings_log)
        assert any("app:1.0" in m and "app:1.1" in m and "APPLICATION_VERSIONS" in m for m in messages)

    @pytest.mark.unit
    def test_bgd_pair_to_common_redeployed_in_the_same_run(self):
        saved = _plan(("app:1.0", "bss", "env-bss-origin"), ("app:1.1", "bss", "env-bss-peer"))
        current = _plan(("app:1.2", "bss", "env-bss"))

        reconciled = reconcile_deploy_plan(saved, {"bss": "env-bss"}, COMMITTED_BGD)
        merged = DeploymentPlanCalculator.merge(source=reconciled, dest=current)

        assert _entries(merged) == [("app:1.2", "bss", "env-bss")]

    @pytest.mark.unit
    def test_bgd_pair_to_common_conflict_does_not_stop_the_next_application(self):
        saved = _plan(("app:1.0", "bss", "env-bss-origin"), ("app:1.1", "bss", "env-bss-peer"),
                      ("other:1.0", "bss", "env-bss-origin"))

        reconciled = reconcile_deploy_plan(saved, {"bss": "env-bss"}, COMMITTED_BGD)

        assert _entries(reconciled) == [("other:1.0", "bss", "env-bss")]

    @pytest.mark.unit
    def test_bgd_pair_to_common_moves_one_side_entry(self):
        saved = _plan(("app:1.0", "bss", "env-bss-origin"))

        reconciled = reconcile_deploy_plan(saved, {"bss": "env-bss"}, COMMITTED_BGD)

        assert _entries(reconciled) == [("app:1.0", "bss", "env-bss")]

    @pytest.mark.unit
    def test_bgd_pair_to_common_named_as_old_side_drops_both(self):
        saved = _plan(("app:1.0", "bss", "env-bss-origin"), ("app:1.1", "bss", "env-bss-peer"))

        reconciled = reconcile_deploy_plan(saved, {"bss": "env-bss-origin"}, COMMITTED_BGD)

        assert _entries(reconciled) == []

    @pytest.mark.unit
    def test_bgd_removed_postfix_drops_both_sides(self, warnings_log):
        saved = _plan(("app:1.0", "bss", "env-bss-origin"), ("app:1.1", "bss", "env-bss-peer"),
                      ("core-app:1.0", "core", "env-core"))

        reconciled = reconcile_deploy_plan(saved, {"core": "env-core"}, COMMITTED_BGD)

        assert _entries(reconciled) == [("core-app:1.0", "core", "env-core")]
        assert sum("bss" in m for m in _warnings(warnings_log)) == 2
