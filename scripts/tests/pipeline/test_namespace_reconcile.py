import json
from pathlib import Path

import pytest
import yaml
from envgene.crypto.cred_store import open_cred_store

from pipeline import orchestrator
from pipeline.pipeline_parameters import PipelineParametersHandler
from envgene.instance.deploy_plan import EnvgeneDeployPlan

CLUSTER = "cluster-01"
ENV = "env-01"

SD_STEPS = ["DeployPostfixNamespaceMapStep", "ProcessSdStep", "ReconcileDeployPlanStep", "MigrateSdToDeployPlanStep",
            "ProcessDeploymentPlanStep"]

_PIPELINE_ENV = ("PIPELINE_TYPE", "OPERATION_TYPE", "ENV_BUILDER", "GENERATE_EFFECTIVE_SET", "SD_DATA",
                 "SD_VERSION", "SD_REPO_MERGE_MODE", "SD_DELTA", "APPLICATION_VERSIONS", "BG_NS_TARGET",
                 "NAMESPACE_NAMES", "BGD_OPERATION")


class Instance:
    def __init__(self, root: Path):
        self.root = root
        self.env_dir = root / "environments" / CLUSTER / ENV
        self.inventory = self.env_dir / "Inventory"
        self.sd_path = self.inventory / "solution-descriptor" / "sd.yaml"
        self.plan_path = self.inventory / "deploy-plan.yml"
        self.inventory.mkdir(parents=True)

    def namespaces(self, by_postfix: dict) -> "Instance":
        for postfix, name in by_postfix.items():
            ns_dir = self.env_dir / "Namespaces" / postfix
            ns_dir.mkdir(parents=True)
            (ns_dir / "namespace.yml").write_text(yaml.safe_dump({"name": name}))
        return self

    def bg_domain(self, origin: str, peer: str) -> "Instance":
        (self.env_dir / "bg_domain.yml").write_text(yaml.safe_dump({
            "name": f"{ENV}-bg-domain", "type": "bgdomain",
            "originNamespace": {"name": origin, "type": "namespace"},
            "peerNamespace": {"name": peer, "type": "namespace"},
            "controllerNamespace": {"name": f"{ENV}-controller", "type": "namespace"},
        }))
        return self

    def sd(self, apps: list[tuple[str, str]]) -> "Instance":
        self.sd_path.parent.mkdir(parents=True, exist_ok=True)
        self.sd_path.write_text(yaml.safe_dump(_sd(apps)))
        return self

    def plan(self, entries: list[tuple[str, str, str]]) -> "Instance":
        self.plan_path.write_text(yaml.safe_dump(
            [{"version": v, "deployPostfix": p, "namespace": n} for v, p, n in entries]))
        return self

    def ignore_committed_sd(self) -> None:
        config = self.root / "configuration" / "config.yml"
        config.parent.mkdir()
        config.write_text(yaml.safe_dump({"use_committed_sd": False}))

    def read_plan(self) -> list[tuple[str, str, str]]:
        raw = yaml.safe_load(self.plan_path.read_text()) or []
        return [(e["version"], e["deployPostfix"], e["namespace"]) for e in raw]

    def read_sd_versions(self) -> list[str]:
        return [app["version"] for app in (yaml.safe_load(self.sd_path.read_text()) or {}).get("applications", [])]


def _sd(apps: list[tuple[str, str]]) -> dict:
    return {"version": "2.1", "type": "solutionDeploy", "deployMode": "composite",
            "applications": [{"version": v, "deployPostfix": p} for v, p in apps]}


@pytest.fixture
def instance(tmp_path, monkeypatch) -> Instance:
    for name in _PIPELINE_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CI_PROJECT_DIR", str(tmp_path))
    monkeypatch.setenv("ENV_NAMES", f"{CLUSTER}/{ENV}")
    monkeypatch.setenv("FULL_ENV_NAME", f"{CLUSTER}/{ENV}")
    monkeypatch.setenv("CLUSTER_NAME", CLUSTER)
    monkeypatch.setenv("ENVIRONMENT_NAME", ENV)
    return Instance(tmp_path)


@pytest.fixture
def fake_template_render(monkeypatch, instance):
    state = {"map": {}, "renders": 0}

    def fake_compute_namespace_map() -> dict:
        state["renders"] += 1
        (instance.inventory / "namespace-map.yml").write_text(yaml.safe_dump(state["map"]))
        return dict(state["map"])

    monkeypatch.setattr("pipeline.orchestrator.compute_namespace_map", fake_compute_namespace_map)
    return state


@pytest.fixture
def fake_dpg_calculate(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    state = {"entries": []}

    def fake_calculate(applications, output_file, rootdir):
        return EnvgeneDeployPlan.from_dict(
            [{"version": version, "deployPostfix": postfix} for version, postfix in state["entries"]])

    monkeypatch.setattr("deployment_plan.process_deployment_plan.DeploymentPlanGeneratorCommand.calculate",
                        fake_calculate)
    return state


def _gitlab_deploy(monkeypatch, fake_dpg_calculate, apps: list[tuple[str, str]], **params) -> PipelineParametersHandler:
    fake_dpg_calculate["entries"] = apps
    return _ctx(monkeypatch, PIPELINE_TYPE="GITLAB_DEPLOY", OPERATION_TYPE="DEPLOY",
                APPLICATION_VERSIONS=",".join(version for version, _ in apps), **params)


def _ctx(monkeypatch, **params) -> PipelineParametersHandler:
    for key, value in params.items():
        monkeypatch.setenv(key, str(value).lower() if isinstance(value, bool) else str(value))
    return PipelineParametersHandler.from_env()


def _run(ctx: PipelineParametersHandler, step_names: list[str]) -> list[str]:
    ran = []
    with open_cred_store():
        for name in step_names:
            step = getattr(orchestrator, name)()
            if step.should_run(ctx):
                step.execute(ctx)
                ran.append(step.name)
    return ran


class TestSolutionDescriptorFollowsRemovedNamespaces:
    @pytest.mark.unit
    def test_legacy_without_sd_drops_application_from_both_files(self, monkeypatch, instance, fake_template_render):
        instance.namespaces({"core": "env-01-core", "billing": "env-01-billing"})
        instance.sd([("core-app:1.0", "core"), ("billing:1.0", "billing")])
        instance.plan([("core-app:1.0", "core", "env-01-core"), ("billing:1.0", "billing", "env-01-billing")])
        fake_template_render["map"] = {"core": "env-01-core"}

        _run(_ctx(monkeypatch, ENV_BUILDER=True), SD_STEPS)

        assert instance.read_sd_versions() == ["core-app:1.0"]
        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]

    @pytest.mark.unit
    def test_rename_keeps_sd_yaml(self, monkeypatch, instance, fake_template_render):
        instance.namespaces({"core": "env-01-core-old"})
        instance.sd([("core-app:1.0", "core")])
        instance.plan([("core-app:1.0", "core", "env-01-core-old")])
        sd_before = instance.sd_path.read_bytes()
        fake_template_render["map"] = {"core": "env-01-core"}

        _run(_ctx(monkeypatch, ENV_BUILDER=True), SD_STEPS)

        assert instance.sd_path.read_bytes() == sd_before
        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]

    @pytest.mark.unit
    def test_unbuilt_environment_keeps_sd_yaml(self, monkeypatch, instance, fake_template_render):
        instance.sd([("core-app:1.0", "core")])
        sd_before = instance.sd_path.read_bytes()

        _run(_ctx(monkeypatch, ENV_BUILDER=False), ["DeployPostfixNamespaceMapStep", "ReconcileDeployPlanStep"])

        assert instance.sd_path.read_bytes() == sd_before

    @pytest.mark.unit
    def test_blue_green_application_stays_in_both_files(self, monkeypatch, instance, fake_template_render):
        instance.namespaces({"core": "env-01-core", "bss-origin": "env-01-bss-origin", "bss-peer": "env-01-bss-peer"})
        instance.bg_domain("env-01-bss-origin", "env-01-bss-peer")
        instance.sd([("bss-app:1.0", "bss")])
        instance.plan([("bss-app:1.0", "bss", "env-01-bss-origin")])
        fake_template_render["map"] = {"core": "env-01-core"}

        _run(_ctx(monkeypatch, ENV_BUILDER=True), SD_STEPS)

        assert instance.read_sd_versions() == ["bss-app:1.0"]
        assert instance.read_plan() == [("bss-app:1.0", "bss", "env-01-bss-origin")]

    @pytest.mark.unit
    def test_legacy_basic_merge_drops_stale_application_from_both_files(self, monkeypatch, instance, fake_template_render):
        instance.namespaces({"core": "env-01-core", "billing": "env-01-billing"})
        instance.sd([("app1:1.0", "billing")])
        fake_template_render["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE="basic-merge",
                   SD_DATA=json.dumps(_sd([("app2:1.0", "core")])))

        _run(ctx, SD_STEPS)

        assert instance.read_sd_versions() == ["app2:1.0"]
        assert instance.read_plan() == [("app2:1.0", "core", "env-01-core")]

    @pytest.mark.unit
    def test_gitlab_deploy_keeps_sd_yaml(self, monkeypatch, instance, fake_template_render, fake_dpg_calculate):
        instance.namespaces({"core": "env-01-core", "billing": "env-01-billing"})
        instance.sd([("billing:1.0", "billing")])
        instance.plan([("billing:1.0", "billing", "env-01-billing")])
        sd_before = instance.sd_path.read_bytes()
        fake_template_render["map"] = {"core": "env-01-core"}

        _run(_gitlab_deploy(monkeypatch, fake_dpg_calculate, [("core-app:1.0", "core")]), SD_STEPS)

        assert instance.sd_path.read_bytes() == sd_before
        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]


class TestNamespaceMapStep:
    @pytest.mark.unit
    def test_map_rendered_once_with_env_builder(self, monkeypatch, instance, fake_template_render):
        instance.namespaces({"core": "env-01-core"})
        fake_template_render["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE="basic-merge",
                   SD_DATA=json.dumps(_sd([("app2:1.0", "core")])))

        ran = _run(ctx, SD_STEPS)

        assert "deploy_postfix_namespace_map" in ran
        assert fake_template_render["renders"] == 1

    @pytest.mark.unit
    def test_map_read_from_instance_without_env_builder(self, monkeypatch, instance, fake_template_render):
        instance.namespaces({"core": "env-01-core", "bss-origin": "env-01-bss-origin",
                             "bss-peer": "env-01-bss-peer"})
        instance.bg_domain("env-01-bss-origin", "env-01-bss-peer")
        ctx = _ctx(monkeypatch, ENV_BUILDER=False, SD_REPO_MERGE_MODE="basic-merge",
                   SD_DATA=json.dumps(_sd([("app2:1.0", "core")])))

        ran = _run(ctx, SD_STEPS)

        assert "deploy_postfix_namespace_map" in ran
        assert fake_template_render["renders"] == 0
        assert ctx.namespace_by_deploy_postfix == {
            "core": "env-01-core", "bss": {"origin": "env-01-bss-origin", "peer": "env-01-bss-peer"}}

    @pytest.mark.unit
    @pytest.mark.parametrize("saved, error", [
        ([], RuntimeError), ([("core-app:1.0", "core", "env-01-core")], ValueError)], ids=["no-plan", "saved-plan"])
    def test_map_without_env_builder_and_no_namespace_fails(
            self, monkeypatch, instance, fake_template_render, saved, error):
        instance.plan(saved)
        ctx = _ctx(monkeypatch, ENV_BUILDER=False, SD_REPO_MERGE_MODE="basic-merge",
                   SD_DATA=json.dumps(_sd([("app2:1.0", "core")])))

        with pytest.raises(error, match="ENV_BUILDER=true"):
            _run(ctx, SD_STEPS)

        assert instance.read_plan() == saved
        assert fake_template_render["renders"] == 0

    @pytest.mark.unit
    @pytest.mark.parametrize("operation", ["CLEAN", "BGD"])
    def test_run_that_is_not_a_deploy_migrates_with_the_instance_map(self, monkeypatch, instance, fake_template_render, operation):
        instance.namespaces({"core": "env-01-core"})
        instance.sd([("core-app:1.0", "core")])

        ran = _run(_ctx(monkeypatch, OPERATION_TYPE=operation), SD_STEPS)

        assert ran == ["migrate_sd_to_deploy_plan"]
        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]


class TestReconcileDeployPlanStep:
    @pytest.mark.unit
    def test_legacy_without_sd_drops_removed_entry(self, monkeypatch, instance, fake_template_render):
        instance.plan([("billing:1.0", "billing", "env-01-billing"), ("core-app:1.0", "core", "env-01-core")])
        fake_template_render["map"] = {"core": "env-01-core"}

        ran = _run(_ctx(monkeypatch, ENV_BUILDER=True), SD_STEPS)

        assert "reconcile_deploy_plan" in ran
        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]

    @pytest.mark.unit
    def test_legacy_without_sd_renames_entry(self, monkeypatch, instance, fake_template_render):
        instance.plan([("core-app:1.0", "core", "env-01-core-old")])
        fake_template_render["map"] = {"core": "env-01-core"}

        _run(_ctx(monkeypatch, ENV_BUILDER=True), SD_STEPS)

        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]

    @pytest.mark.unit
    @pytest.mark.parametrize("incoming, core_version", [
        (("core-app:1.1", "core"), "core-app:1.1"),
        (("bss-app:1.0", "bss"), "core-app:1.0"),
    ])
    def test_legacy_with_sd_renames_entry(self, monkeypatch, instance, fake_template_render, incoming, core_version):
        instance.namespaces({"core": "env-core-old", "bss": "env-bss"})
        instance.sd([("core-app:1.0", "core"), ("bss-app:1.0", "bss")])
        instance.plan([("core-app:1.0", "core", "env-core-old"), ("bss-app:1.0", "bss", "env-bss")])
        fake_template_render["map"] = {"core": "env-core", "bss": "env-bss"}

        _run(_ctx(monkeypatch, ENV_BUILDER=True, SD_DATA=json.dumps(_sd([incoming]))), SD_STEPS)

        assert sorted(instance.read_plan()) == [("bss-app:1.0", "bss", "env-bss"), (core_version, "core", "env-core")]

    @pytest.mark.unit
    def test_gitlab_deploy_drops_removed_entry(self, monkeypatch, instance, fake_template_render, fake_dpg_calculate):
        instance.plan([("billing:1.0", "billing", "env-01-billing"), ("core-app:3.0", "core", "env-01-core")])
        fake_template_render["map"] = {"core": "env-01-core"}

        _run(_gitlab_deploy(monkeypatch, fake_dpg_calculate, [("core-app:3.1", "core")]), SD_STEPS)

        assert instance.read_plan() == [("core-app:3.1", "core", "env-01-core")]

    @pytest.mark.unit
    def test_gitlab_deploy_renamed_entry_once(self, monkeypatch, instance, fake_template_render, fake_dpg_calculate):
        instance.plan([("app:1.0", "core", "env-01-core-old")])
        fake_template_render["map"] = {"core": "env-01-core"}

        _run(_gitlab_deploy(monkeypatch, fake_dpg_calculate, [("app:2.0", "core")]), SD_STEPS)

        assert instance.read_plan() == [("app:2.0", "core", "env-01-core")]

    @pytest.mark.unit
    def test_gitlab_deploy_drops_renamed_entry_of_application_not_deployed(
            self, monkeypatch, instance, fake_template_render, fake_dpg_calculate):
        instance.plan([("app:1.0", "core", "env-01-core-old")])
        fake_template_render["map"] = {"core": "env-01-core"}

        _run(_gitlab_deploy(monkeypatch, fake_dpg_calculate, [("other:1.0", "core")]), SD_STEPS)

        assert instance.read_plan() == [("other:1.0", "core", "env-01-core")]

    @pytest.mark.unit
    def test_legacy_without_sd_keeps_both_files_when_the_committed_sd_is_ignored(
            self, monkeypatch, instance, fake_template_render):
        instance.ignore_committed_sd()
        instance.sd([("billing:1.0", "billing")])
        instance.plan([("billing:1.0", "billing", "env-01-billing")])
        fake_template_render["map"] = {"core": "env-01-core"}

        ran = _run(_ctx(monkeypatch, ENV_BUILDER=True), SD_STEPS)

        assert ran == ["deploy_postfix_namespace_map"]
        assert instance.read_sd_versions() == ["billing:1.0"]
        assert instance.read_plan() == [("billing:1.0", "billing", "env-01-billing")]

    @pytest.mark.unit
    def test_legacy_with_sd_reconciles_when_the_committed_sd_is_ignored(
            self, monkeypatch, instance, fake_template_render):
        instance.ignore_committed_sd()
        instance.sd([("billing:1.0", "billing")])
        fake_template_render["map"] = {"core": "env-01-core"}

        _run(_ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE="basic-merge",
                  SD_DATA=json.dumps(_sd([("core-app:1.0", "core")]))), SD_STEPS)

        assert instance.read_sd_versions() == ["core-app:1.0"]
        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]

    @pytest.mark.unit
    def test_gitlab_deploy_reconciles_when_the_committed_sd_is_ignored(
            self, monkeypatch, instance, fake_template_render, fake_dpg_calculate):
        instance.ignore_committed_sd()
        instance.plan([("billing:1.0", "billing", "env-01-billing")])
        fake_template_render["map"] = {"core": "env-01-core"}

        _run(_gitlab_deploy(monkeypatch, fake_dpg_calculate, [("core-app:1.0", "core")]), SD_STEPS)

        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]

    @pytest.mark.unit
    def test_clean_does_not_reconcile(self, monkeypatch, instance, fake_template_render):
        instance.plan([("billing:1.0", "billing", "env-01-billing")])
        plan_before = instance.plan_path.read_bytes()
        fake_template_render["map"] = {"core": "env-01-core"}

        ran = _run(_ctx(monkeypatch, PIPELINE_TYPE="GITLAB_DEPLOY", OPERATION_TYPE="CLEAN"), SD_STEPS)

        assert "reconcile_deploy_plan" not in ran
        assert instance.plan_path.read_bytes() == plan_before

    @pytest.mark.unit
    def test_empty_map_fails_and_keeps_plan(self, monkeypatch, instance, fake_template_render):
        instance.plan([("core-app:1.0", "core", "env-01-core")])
        plan_before = instance.plan_path.read_bytes()
        fake_template_render["map"] = {}

        with pytest.raises(ValueError, match="empty"):
            _run(_ctx(monkeypatch, ENV_BUILDER=True), SD_STEPS)

        assert instance.plan_path.read_bytes() == plan_before

    @pytest.mark.unit
    def test_deploy_to_one_side_keeps_other_side(self, monkeypatch, instance, fake_template_render, fake_dpg_calculate):
        instance.bg_domain("env-01-bss-origin", "env-01-bss-peer")
        instance.plan([("app:1.0", "bss", "env-01-bss-origin")])
        fake_template_render["map"] = {"bss": {"origin": "env-01-bss-origin", "peer": "env-01-bss-peer"}}

        _run(_gitlab_deploy(monkeypatch, fake_dpg_calculate, [("app:1.1", "bss")], BG_NS_TARGET="PEER"), SD_STEPS)

        assert instance.read_plan() == [("app:1.0", "bss", "env-01-bss-origin"), ("app:1.1", "bss", "env-01-bss-peer")]

    @pytest.mark.unit
    def test_deploy_to_renamed_side_leaves_the_old_entry(self, monkeypatch, instance, fake_template_render, fake_dpg_calculate):
        instance.bg_domain("env-01-bss-origin", "env-01-bss-peer")
        instance.plan([("app:1.0", "bss", "env-01-bss-peer")])
        fake_template_render["map"] = {"bss": {"origin": "env-01-bss-origin", "peer": "env-01-bss-peer-new"}}

        _run(_gitlab_deploy(monkeypatch, fake_dpg_calculate, [("app:1.1", "bss")], BG_NS_TARGET="PEER"), SD_STEPS)

        assert instance.read_plan() == [("app:1.0", "bss", "env-01-bss-peer"), ("app:1.1", "bss", "env-01-bss-peer-new")]

    @pytest.mark.unit
    def test_gitlab_deploy_replaces_entry_of_changed_generation_type(
            self, monkeypatch, instance, fake_template_render, fake_dpg_calculate):
        instance.plan_path.write_text(yaml.safe_dump([
            {"version": "app:1.0", "deployPostfix": "core", "namespace": "env-01-core",
             "generationType": "UniqForVersion"},
            {"version": "other:1.0", "deployPostfix": "core", "namespace": "env-01-core",
             "generationType": "UniqForVersion"}]))
        fake_template_render["map"] = {"core": "env-01-core"}

        _run(_gitlab_deploy(monkeypatch, fake_dpg_calculate, [("app:2.0", "core")]), SD_STEPS)

        saved = yaml.safe_load(instance.plan_path.read_text())
        assert [(e["version"], e["generationType"]) for e in saved] == [
            ("other:1.0", "UniqForVersion"), ("app:2.0", "UniqForApp")]


class TestIncomingSd:
    @pytest.mark.unit
    def test_migration_drops_stale_application_from_both_files(self, monkeypatch, instance, fake_template_render):
        instance.namespaces({"core": "env-01-core", "billing": "env-01-billing"})
        instance.sd([("billing:1.0", "billing"), ("core-app:1.0", "core")])
        fake_template_render["map"] = {"core": "env-01-core"}

        ran = _run(_ctx(monkeypatch, ENV_BUILDER=True), SD_STEPS)

        assert "migrate_sd_to_deploy_plan" in ran
        assert instance.read_sd_versions() == ["core-app:1.0"]
        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]

    @pytest.mark.unit
    def test_exclusion_of_removed_namespace_succeeds(self, monkeypatch, instance, fake_template_render):
        instance.namespaces({"core": "env-01-core", "billing": "env-01-billing"})
        instance.sd([("billing:1.0", "billing"), ("core-app:1.0", "core")])
        fake_template_render["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE="basic-exclusion-merge",
                   SD_DATA=json.dumps(_sd([("billing:1.0", "billing")])))

        _run(ctx, SD_STEPS)

        assert instance.read_sd_versions() == ["core-app:1.0"]
        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]
        assert ctx.deploy_plan_delta.entities == []

    @pytest.mark.unit
    def test_exclusion_after_earlier_rebuild_succeeds(self, monkeypatch, instance, fake_template_render):
        instance.namespaces({"core": "env-01-core"})
        instance.sd([("core-app:1.0", "core")])
        instance.plan([("core-app:1.0", "core", "env-01-core")])
        fake_template_render["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE="basic-exclusion-merge",
                   SD_DATA=json.dumps(_sd([("billing:1.0", "billing")])))

        _run(ctx, SD_STEPS)

        assert instance.read_sd_versions() == ["core-app:1.0"]
        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]
        assert ctx.deploy_plan_delta.entities == []

    @pytest.mark.unit
    @pytest.mark.parametrize("merge_mode, expected", [
        ("basic-merge", ["core-app:1.0", "new-app:1.0"]),
        ("replace", ["new-app:1.0"]),
    ])
    def test_unrendered_postfix_of_incoming_sd_is_skipped(
            self, monkeypatch, instance, fake_template_render, merge_mode, expected):
        instance.namespaces({"core": "env-01-core"})
        instance.sd([("core-app:1.0", "core")])
        fake_template_render["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE=merge_mode,
                   SD_DATA=json.dumps(_sd([("billing:2.0", "billing"), ("new-app:1.0", "core")])))

        _run(ctx, SD_STEPS)

        assert sorted(instance.read_sd_versions()) == expected
        assert sorted(version for version, _, _ in instance.read_plan()) == expected

    @pytest.mark.unit
    def test_unrendered_postfix_of_first_sd_is_skipped(self, monkeypatch, instance, fake_template_render):
        instance.namespaces({"core": "env-01-core"})
        fake_template_render["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE="basic-merge",
                   SD_DATA=json.dumps(_sd([("billing:1.0", "billing"), ("core-app:1.0", "core")])))

        _run(ctx, SD_STEPS)

        assert instance.read_sd_versions() == ["core-app:1.0"]
        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]

    @pytest.mark.unit
    def test_replace_with_no_rendered_postfix_leaves_an_empty_plan(self, monkeypatch, instance, fake_template_render):
        instance.namespaces({"core": "env-01-core"})
        instance.sd([("core-app:1.0", "core")])
        fake_template_render["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE="replace",
                   SD_DATA=json.dumps(_sd([("billing:1.0", "billing")])))

        _run(ctx, SD_STEPS)

        assert instance.read_sd_versions() == []
        assert instance.read_plan() == []
