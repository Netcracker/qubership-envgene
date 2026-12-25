import logging

import pytest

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


class TestAdaptUnrenderedPostfix:
    @pytest.mark.unit
    def test_skips_unrendered_postfix_with_warning_when_asked(self, env_dir, captured_warnings):
        write_yaml_file(env_dir / "Inventory" / "solution-descriptor" / "sd.yaml", {"applications": [
            {"version": "billing:1.0", "deployPostfix": "billing"}, {"version": "core-app:1.0", "deployPostfix": "core"}]})

        plan = adapt_sd_to_deploy_plan({"core": "env-core"}, skip_unrendered=True)

        assert _entries(plan) == [("core-app:1.0", "core", "env-core")]
        assert _warning_count(captured_warnings) == 1


def _plan(*entries, **fields):
    return EnvgeneDeployPlan.from_dict(
        [{"version": version, "deployPostfix": postfix, "namespace": namespace, **fields}
         for version, postfix, namespace in entries])


def _entries(plan):
    return [(e.version, e.deploy_postfix, e.namespace) for e in plan.entities]


def _warning_count(caplog):
    return sum(record.levelno == logging.WARNING for record in caplog.records)


@pytest.fixture
def captured_warnings(caplog, monkeypatch):
    from envgene.common.logging import logger
    monkeypatch.setattr(logger, "propagate", True)
    caplog.set_level(logging.WARNING)
    return caplog


@pytest.fixture
def inventory(env_dir):
    (env_dir / "Inventory").mkdir(parents=True)


@pytest.mark.usefixtures("inventory")
class TestReconcileDeployPlan:
    @pytest.mark.unit
    @pytest.mark.parametrize("add_renamed", [True, False])
    def test_rendered_namespaces_keep_their_entries(self, add_renamed, captured_warnings):
        saved = _plan(("app:1.0", "core", "env-core"), ("app:2.0", "oss", "env-oss"))

        reconciled = reconcile_deploy_plan(saved, {"core": "env-core", "oss": "env-oss"}, {}, add_renamed)

        assert _entries(reconciled) == [("app:1.0", "core", "env-core"), ("app:2.0", "oss", "env-oss")]
        assert _warning_count(captured_warnings) == 0

    @pytest.mark.unit
    @pytest.mark.parametrize("add_renamed", [True, False])
    def test_removed_namespace_loses_every_entry(self, add_renamed, captured_warnings):
        saved = _plan(("app-a:1.0", "gone", "env-gone"), ("app-b:1.0", "gone", "env-gone"),
                      ("app-a:1.0", "core", "env-core"))

        reconciled = reconcile_deploy_plan(saved, {"core": "env-core"}, {}, add_renamed)

        assert _entries(reconciled) == [("app-a:1.0", "core", "env-core")]
        assert _warning_count(captured_warnings) == 1

    @pytest.mark.unit
    def test_renamed_namespace_loses_its_entries(self, captured_warnings):
        saved = _plan(("app:1.0", "core", "env-core-old"))

        reconciled = reconcile_deploy_plan(saved, {"core": "env-core"}, {}, add_renamed=False)

        assert _entries(reconciled) == []
        assert _warning_count(captured_warnings) == 1

    @pytest.mark.unit
    def test_renamed_namespace_gets_the_same_versions_when_asked(self, captured_warnings):
        saved = _plan(("app-a:1.0", "core", "env-core-old"), ("app-b:2.0", "core", "env-core-old"))

        reconciled = reconcile_deploy_plan(saved, {"core": "env-core"}, {}, add_renamed=True)

        assert _entries(reconciled) == [("app-a:1.0", "core", "env-core"), ("app-b:2.0", "core", "env-core")]
        assert _warning_count(captured_warnings) == 1

    @pytest.mark.unit
    def test_application_already_in_the_new_namespace_is_not_added_again(self):
        saved = _plan(("app:1.0", "core", "env-core-old"), ("app:2.0", "core", "env-core"),
                      ("other:1.0", "core", "env-core-old"))

        reconciled = reconcile_deploy_plan(saved, {"core": "env-core"}, {}, add_renamed=True)

        assert _entries(reconciled) == [("app:2.0", "core", "env-core"), ("other:1.0", "core", "env-core")]

    @pytest.mark.unit
    def test_two_old_namespaces_of_one_application_add_the_first(self):
        saved = _plan(("app:1.0", "core", "env-core-v1"), ("app:1.1", "core", "env-core-v2"))

        reconciled = reconcile_deploy_plan(saved, {"core": "env-core"}, {}, add_renamed=True)

        assert _entries(reconciled) == [("app:1.0", "core", "env-core")]

    @pytest.mark.unit
    def test_every_version_is_added_when_unique_for_version(self):
        saved = _plan(("app:1.0", "core", "env-core-old"), ("app:2.0", "core", "env-core-old"),
                      generationType="UniqForVersion")

        reconciled = reconcile_deploy_plan(saved, {"core": "env-core"}, {}, add_renamed=True)

        assert _entries(reconciled) == [("app:1.0", "core", "env-core"), ("app:2.0", "core", "env-core")]

    @pytest.mark.unit
    def test_entry_without_deploy_postfix_follows_its_namespace(self):
        saved = _plan(("app-a:1.0", "", "env-core"), ("app-b:1.0", "", "env-gone"), ("app-c:1.0", "core", "env-old"))

        reconciled = reconcile_deploy_plan(saved, {"core": "env-core"}, {}, add_renamed=True)

        assert _entries(reconciled) == [("app-a:1.0", "", "env-core"), ("app-c:1.0", "core", "env-core")]

    @pytest.mark.unit
    def test_namespace_under_another_postfix_keeps_its_entries(self):
        saved = _plan(("app:1.0", "core", "env-core"))

        reconciled = reconcile_deploy_plan(saved, {"main": "env-core"}, {}, add_renamed=True)

        assert _entries(reconciled) == [("app:1.0", "core", "env-core")]

    @pytest.mark.unit
    def test_empty_namespace_map_with_saved_entries_raises(self):
        with pytest.raises(ValueError, match="empty"):
            reconcile_deploy_plan(_plan(("app:1.0", "core", "env-core")), {}, {}, add_renamed=True)

    @pytest.mark.unit
    def test_empty_namespace_map_with_no_saved_entries_proceeds(self):
        assert reconcile_deploy_plan(EnvgeneDeployPlan(entities=[]), {}, {}, add_renamed=True).entities == []


COMMITTED_BGD = {"originNamespace": {"name": "env-bss-origin"}, "peerNamespace": {"name": "env-bss-peer"}}


@pytest.mark.usefixtures("inventory")
class TestReconcileLeavesBlueGreen:
    @pytest.mark.unit
    @pytest.mark.parametrize("add_renamed", [True, False])
    @pytest.mark.parametrize("rendered", [
        {"bss": {"origin": "env-bss-origin", "peer": "env-bss-peer"}},
        {"bss": {"origin": "env-bss-origin", "peer": "env-bss-peer-new"}},
        {"bss": "env-bss"},
        {"core": "env-core"},
    ], ids=["unchanged", "peer-renamed", "pair-to-common", "removed"])
    def test_committed_pair_keeps_its_entries(self, rendered, add_renamed):
        saved = _plan(("app:1.0", "bss", "env-bss-origin"), ("app:1.1", "bss", "env-bss-peer"))

        reconciled = reconcile_deploy_plan(saved, rendered, COMMITTED_BGD, add_renamed)

        assert _entries(reconciled) == [("app:1.0", "bss", "env-bss-origin"), ("app:1.1", "bss", "env-bss-peer")]

    @pytest.mark.unit
    @pytest.mark.parametrize("add_renamed", [True, False])
    def test_common_namespace_turned_into_a_pair_keeps_its_entry(self, add_renamed):
        saved = _plan(("app:1.0", "bss", "env-bss"))

        reconciled = reconcile_deploy_plan(
            saved, {"bss": {"origin": "env-bss-origin", "peer": "env-bss-peer"}}, {}, add_renamed)

        assert _entries(reconciled) == [("app:1.0", "bss", "env-bss")]
