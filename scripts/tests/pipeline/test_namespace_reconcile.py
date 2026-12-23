import json
from pathlib import Path

import pytest
import yaml
from envgene_shared.crypto.cred_store import open_cred_store

from pipeline import orchestrator
from pipeline.pipeline_parameters import PipelineParametersHandler
from envgenehelper.deploy_plan_adapter import EnvgeneDeployPlan
from envgenehelper.errors import ReferenceError

CLUSTER = "cluster-01"
ENV = "env-01"

# The steps from the namespace map up to the Deploy Plan built from the SD, in the order of the pipeline.
# A step that does not exist yet is left out, so a test reads the behaviour of the code it runs on.
SD_STEPS = ["DeployPostfixNamespaceMapStep", "ReconcileDeployPlanStep", "ProcessSdStep", "MigrateSdToDeployPlanStep",
            "ProcessDeploymentPlanStep"]

_PIPELINE_ENV = ("PIPELINE_TYPE", "OPERATION_TYPE", "ENV_BUILDER", "GENERATE_EFFECTIVE_SET", "SD_DATA",
                 "SD_VERSION", "SD_REPO_MERGE_MODE", "SD_DELTA", "APPLICATION_VERSIONS", "BG_NS_TARGET",
                 "NAMESPACE_NAMES", "BGD_OPERATION")


class Instance:
    """An Instance repository in tmp_path with one environment."""

    def __init__(self, root: Path):
        self.root = root
        self.env_dir = root / "environments" / CLUSTER / ENV
        self.inventory = self.env_dir / "Inventory"
        self.sd_path = self.inventory / "solution-descriptor" / "sd.yaml"
        self.delta_sd_path = self.inventory / "solution-descriptor" / "delta_sd.yaml"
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

    def read_plan(self) -> list[tuple[str, str, str]]:
        raw = yaml.safe_load(self.plan_path.read_text()) or []
        return [(e["version"], e["deployPostfix"], e["namespace"]) for e in raw]

    def delta_sd(self, apps: list[tuple[str, str]]) -> "Instance":
        self.delta_sd_path.write_text(yaml.safe_dump(_sd(apps)))
        return self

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
def rendered_map(monkeypatch, instance):
    """Stub the template render: the map the Environment Template gives in this run. Counts the renders."""
    state = {"map": {}, "renders": 0}

    def fake_compute_namespace_map() -> dict:
        state["renders"] += 1
        (instance.inventory / "namespace-map.yml").write_text(yaml.safe_dump(state["map"]))
        return dict(state["map"])

    for module in ("pipeline.orchestrator", "sd.process_sd"):
        monkeypatch.setattr(f"{module}.compute_namespace_map", fake_compute_namespace_map, raising=False)
    return state


@pytest.fixture
def dpg_calculate(monkeypatch):
    """Stub the DPG calculation: the applications of APPLICATION_VERSIONS with their deployPostfix."""
    state = {"entries": []}

    def fake_calculate(applications, output_file, rootdir):
        return EnvgeneDeployPlan.from_dict(
            [{"version": version, "deployPostfix": postfix} for version, postfix in state["entries"]])

    monkeypatch.setattr("deployment_plan.process_deployment_plan.DeploymentPlanGeneratorCommand.calculate",
                        fake_calculate)
    return state


def _gitlab_deploy(monkeypatch, dpg_calculate, apps: list[tuple[str, str]], **params) -> PipelineParametersHandler:
    dpg_calculate["entries"] = apps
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
            step_cls = getattr(orchestrator, name, None)
            if step_cls is None:
                continue
            step = step_cls()
            if step.should_run(ctx):
                step.execute(ctx)
                ran.append(step.name)
    return ran


class TestSolutionDescriptorIsNotReconciled:
    """Requirement: The Deploy Plan is reconciled, the Solution Descriptor is not."""

    @pytest.mark.unit
    def test_legacy_without_sd_keeps_sd_yaml(self, monkeypatch, instance, rendered_map):
        instance.namespaces({"core": "env-01-core", "billing": "env-01-billing"})
        instance.sd([("core-app:1.0", "core"), ("billing:1.0", "billing")])
        instance.plan([("core-app:1.0", "core", "env-01-core"), ("billing:1.0", "billing", "env-01-billing")])
        sd_before = instance.sd_path.read_bytes()
        rendered_map["map"] = {"core": "env-01-core"}

        _run(_ctx(monkeypatch, ENV_BUILDER=True), SD_STEPS)

        assert instance.sd_path.read_bytes() == sd_before

    @pytest.mark.unit
    def test_legacy_basic_merge_keeps_stale_application_in_sd_yaml(self, monkeypatch, instance, rendered_map):
        instance.namespaces({"core": "env-01-core", "billing": "env-01-billing"})
        instance.sd([("app1:1.0", "billing")])
        rendered_map["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE="basic-merge",
                   SD_DATA=json.dumps(_sd([("app2:1.0", "core")])))

        _run(ctx, SD_STEPS)

        assert sorted(instance.read_sd_versions()) == ["app1:1.0", "app2:1.0"]
        assert instance.read_plan() == [("app2:1.0", "core", "env-01-core")]

    @pytest.mark.unit
    def test_gitlab_deploy_keeps_sd_yaml(self, monkeypatch, instance, rendered_map, dpg_calculate):
        instance.namespaces({"core": "env-01-core", "billing": "env-01-billing"})
        instance.sd([("billing:1.0", "billing")])
        instance.plan([("billing:1.0", "billing", "env-01-billing")])
        sd_before = instance.sd_path.read_bytes()
        rendered_map["map"] = {"core": "env-01-core"}

        _run(_gitlab_deploy(monkeypatch, dpg_calculate, [("core-app:1.0", "core")]), SD_STEPS)

        assert instance.sd_path.read_bytes() == sd_before
        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]


class TestNamespaceMapStep:
    """Requirements: the namespace map is computed once per run by one step; its source depends on ENV_BUILDER."""

    @pytest.mark.unit
    def test_map_rendered_once_with_env_builder(self, monkeypatch, instance, rendered_map):
        instance.namespaces({"core": "env-01-core"})
        rendered_map["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE="basic-merge",
                   SD_DATA=json.dumps(_sd([("app2:1.0", "core")])))

        ran = _run(ctx, SD_STEPS)

        assert "deploy_postfix_namespace_map" in ran
        assert rendered_map["renders"] == 1

    @pytest.mark.unit
    def test_map_read_from_instance_without_env_builder(self, monkeypatch, instance, rendered_map):
        instance.namespaces({"core": "env-01-core", "bss-origin": "env-01-bss-origin",
                             "bss-peer": "env-01-bss-peer"})
        instance.bg_domain("env-01-bss-origin", "env-01-bss-peer")
        ctx = _ctx(monkeypatch, ENV_BUILDER=False, SD_REPO_MERGE_MODE="basic-merge",
                   SD_DATA=json.dumps(_sd([("app2:1.0", "core")])))

        ran = _run(ctx, SD_STEPS)

        assert "deploy_postfix_namespace_map" in ran
        assert rendered_map["renders"] == 0
        assert ctx.namespace_by_deploy_postfix == {
            "core": "env-01-core", "bss": {"origin": "env-01-bss-origin", "peer": "env-01-bss-peer"}}

    @pytest.mark.unit
    def test_map_without_env_builder_and_no_namespace_fails(self, monkeypatch, instance, rendered_map):
        ctx = _ctx(monkeypatch, ENV_BUILDER=False, SD_REPO_MERGE_MODE="basic-merge",
                   SD_DATA=json.dumps(_sd([("app2:1.0", "core")])))

        with pytest.raises(RuntimeError, match="ENV_BUILDER=true"):
            _run(ctx, SD_STEPS)

        assert rendered_map["renders"] == 0


class TestReconcileDeployPlanStep:
    """Requirement: the saved Deploy Plan is reconciled with the rendered namespaces on every run."""

    @pytest.mark.unit
    def test_legacy_without_sd_drops_removed_entry(self, monkeypatch, instance, rendered_map):
        instance.plan([("billing:1.0", "billing", "env-01-billing"), ("core-app:1.0", "core", "env-01-core")])
        rendered_map["map"] = {"core": "env-01-core"}

        ran = _run(_ctx(monkeypatch, ENV_BUILDER=True), SD_STEPS)

        assert "reconcile_deploy_plan" in ran
        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]

    @pytest.mark.unit
    def test_legacy_without_sd_renames_entry(self, monkeypatch, instance, rendered_map):
        instance.plan([("core-app:1.0", "core", "env-01-core-old")])
        rendered_map["map"] = {"core": "env-01-core"}

        _run(_ctx(monkeypatch, ENV_BUILDER=True), SD_STEPS)

        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]

    @pytest.mark.unit
    def test_gitlab_deploy_drops_removed_entry(self, monkeypatch, instance, rendered_map, dpg_calculate):
        instance.plan([("billing:1.0", "billing", "env-01-billing"), ("core-app:3.0", "core", "env-01-core")])
        rendered_map["map"] = {"core": "env-01-core"}

        _run(_gitlab_deploy(monkeypatch, dpg_calculate, [("core-app:3.1", "core")]), SD_STEPS)

        assert instance.read_plan() == [("core-app:3.1", "core", "env-01-core")]

    @pytest.mark.unit
    def test_gitlab_deploy_renamed_entry_once(self, monkeypatch, instance, rendered_map, dpg_calculate):
        instance.plan([("app:1.0", "core", "env-01-core-old")])
        rendered_map["map"] = {"core": "env-01-core"}

        _run(_gitlab_deploy(monkeypatch, dpg_calculate, [("app:2.0", "core")]), SD_STEPS)

        assert instance.read_plan() == [("app:2.0", "core", "env-01-core")]

    @pytest.mark.unit
    def test_clean_does_not_reconcile(self, monkeypatch, instance, rendered_map):
        instance.plan([("billing:1.0", "billing", "env-01-billing")])
        plan_before = instance.plan_path.read_bytes()
        rendered_map["map"] = {"core": "env-01-core"}

        ran = _run(_ctx(monkeypatch, PIPELINE_TYPE="GITLAB_DEPLOY", OPERATION_TYPE="CLEAN"), SD_STEPS)

        assert "reconcile_deploy_plan" not in ran
        assert instance.plan_path.read_bytes() == plan_before

    @pytest.mark.unit
    def test_empty_map_fails_and_keeps_plan(self, monkeypatch, instance, rendered_map):
        instance.plan([("core-app:1.0", "core", "env-01-core")])
        plan_before = instance.plan_path.read_bytes()
        rendered_map["map"] = {}

        with pytest.raises(ValueError, match="empty"):
            _run(_ctx(monkeypatch, ENV_BUILDER=True), SD_STEPS)

        assert instance.plan_path.read_bytes() == plan_before

    @pytest.mark.unit
    def test_deploy_to_one_side_keeps_other_side(self, monkeypatch, instance, rendered_map, dpg_calculate):
        instance.bg_domain("env-01-bss-origin", "env-01-bss-peer")
        instance.plan([("app:1.0", "bss", "env-01-bss-origin")])
        rendered_map["map"] = {"bss": {"origin": "env-01-bss-origin", "peer": "env-01-bss-peer"}}

        _run(_gitlab_deploy(monkeypatch, dpg_calculate, [("app:1.1", "bss")], BG_NS_TARGET="PEER"), SD_STEPS)

        assert instance.read_plan() == [("app:1.0", "bss", "env-01-bss-origin"), ("app:1.1", "bss", "env-01-bss-peer")]

    @pytest.mark.unit
    def test_deploy_to_renamed_side_after_rename(self, monkeypatch, instance, rendered_map, dpg_calculate):
        instance.bg_domain("env-01-bss-origin", "env-01-bss-peer")
        instance.plan([("app:1.0", "bss", "env-01-bss-peer")])
        rendered_map["map"] = {"bss": {"origin": "env-01-bss-origin", "peer": "env-01-bss-peer-new"}}

        _run(_gitlab_deploy(monkeypatch, dpg_calculate, [("app:1.1", "bss")], BG_NS_TARGET="PEER"), SD_STEPS)

        assert instance.read_plan() == [("app:1.1", "bss", "env-01-bss-peer-new")]


class TestRemovedPostfixes:
    """The deployPostfix values the template removed: known before this run and not rendered now."""

    @pytest.mark.unit
    def test_removed_postfixes_from_instance_and_plan(self, monkeypatch, instance, rendered_map):
        instance.namespaces({"core": "env-01-core", "billing": "env-01-billing"})
        instance.plan([("old-app:1.0", "legacy", "env-01-legacy")])
        rendered_map["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True)

        _run(ctx, ["DeployPostfixNamespaceMapStep"])

        assert ctx.removed_postfixes == frozenset({"billing", "legacy"})

    @pytest.mark.unit
    def test_removed_postfixes_include_committed_sd_yaml(self, monkeypatch, instance, rendered_map):
        instance.namespaces({"core": "env-01-core"})
        instance.sd([("billing:1.0", "billing"), ("core-app:1.0", "core")])
        rendered_map["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True)

        _run(ctx, ["DeployPostfixNamespaceMapStep"])

        assert ctx.removed_postfixes == frozenset({"billing"})


class TestSdBuildSkipsRemovedNamespace:
    """Requirements: the plan built from the committed SD skips a removed namespace; an incoming SD
    application with an unrendered deployPostfix fails unless the template removed it."""

    @pytest.mark.unit
    def test_basic_merge_skips_stale_sd_entry(self, monkeypatch, instance, rendered_map):
        instance.namespaces({"core": "env-01-core", "billing": "env-01-billing"})
        instance.sd([("billing:1.0", "billing")])
        rendered_map["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE="basic-merge",
                   SD_DATA=json.dumps(_sd([("core-app:1.0", "core")])))

        _run(ctx, SD_STEPS)

        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]
        assert sorted(instance.read_sd_versions()) == ["billing:1.0", "core-app:1.0"]

    @pytest.mark.unit
    def test_migration_skips_stale_sd_entry(self, monkeypatch, instance, rendered_map):
        instance.namespaces({"core": "env-01-core", "billing": "env-01-billing"})
        instance.sd([("billing:1.0", "billing"), ("core-app:1.0", "core")])
        rendered_map["map"] = {"core": "env-01-core"}

        ran = _run(_ctx(monkeypatch, ENV_BUILDER=True), SD_STEPS)

        assert "migrate_sd_to_deploy_plan" in ran
        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]

    @pytest.mark.unit
    def test_later_sd_run_after_rebuild_skips_stale_entry(self, monkeypatch, instance, rendered_map):
        instance.namespaces({"core": "env-01-core"})
        instance.sd([("billing:1.0", "billing")])
        instance.plan([("core-app:1.0", "core", "env-01-core")])
        ctx = _ctx(monkeypatch, ENV_BUILDER=False, SD_REPO_MERGE_MODE="basic-merge",
                   SD_DATA=json.dumps(_sd([("core-app:1.1", "core")])))

        _run(ctx, SD_STEPS)

        assert instance.read_plan() == [("core-app:1.1", "core", "env-01-core")]

    @pytest.mark.unit
    def test_exclusion_of_removed_namespace_succeeds(self, monkeypatch, instance, rendered_map):
        instance.namespaces({"core": "env-01-core", "billing": "env-01-billing"})
        instance.sd([("billing:1.0", "billing"), ("core-app:1.0", "core")])
        rendered_map["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE="basic-exclusion-merge",
                   SD_DATA=json.dumps(_sd([("billing:1.0", "billing")])))

        _run(ctx, SD_STEPS)

        assert instance.read_sd_versions() == ["core-app:1.0"]
        assert instance.read_plan() == [("core-app:1.0", "core", "env-01-core")]
        assert ctx.deploy_plan_delta.entities == []

    @pytest.mark.unit
    def test_exclusion_after_earlier_rebuild_succeeds(self, monkeypatch, instance, rendered_map):
        instance.namespaces({"core": "env-01-core"})
        instance.sd([("billing:1.0", "billing"), ("core-app:1.0", "core")])
        instance.plan([("core-app:1.0", "core", "env-01-core")])
        rendered_map["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE="basic-exclusion-merge",
                   SD_DATA=json.dumps(_sd([("billing:1.0", "billing")])))

        _run(ctx, SD_STEPS)

        assert instance.read_sd_versions() == ["core-app:1.0"]

    @pytest.mark.unit
    def test_exclusion_of_never_existing_postfix_fails(self, monkeypatch, instance, rendered_map):
        instance.namespaces({"core": "env-01-core"})
        instance.sd([("core-app:1.0", "core")])
        rendered_map["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE="basic-exclusion-merge",
                   SD_DATA=json.dumps(_sd([("billing:1.0", "biling")])))

        with pytest.raises(ReferenceError, match="'biling'"):
            _run(ctx, SD_STEPS)

    @pytest.mark.unit
    def test_basic_merge_typo_fails(self, monkeypatch, instance, rendered_map):
        instance.namespaces({"core": "env-01-core", "billing": "env-01-billing"})
        instance.sd([("core-app:1.0", "core")])
        rendered_map["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE="basic-merge",
                   SD_DATA=json.dumps(_sd([("billing:2.0", "billing")])))

        with pytest.raises(ReferenceError, match="'billing'"):
            _run(ctx, SD_STEPS)

    @pytest.mark.unit
    def test_first_sd_typo_fails(self, monkeypatch, instance, rendered_map):
        instance.namespaces({"core": "env-01-core", "billing": "env-01-billing"})
        rendered_map["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE="basic-merge",
                   SD_DATA=json.dumps(_sd([("billing:1.0", "billing")])))

        with pytest.raises(ReferenceError, match="'billing'"):
            _run(ctx, SD_STEPS)

    @pytest.mark.unit
    def test_replace_typo_fails(self, monkeypatch, instance, rendered_map):
        instance.namespaces({"core": "env-01-core", "billing": "env-01-billing"})
        instance.sd([("core-app:1.0", "core")])
        rendered_map["map"] = {"core": "env-01-core"}
        ctx = _ctx(monkeypatch, ENV_BUILDER=True, SD_REPO_MERGE_MODE="replace",
                   SD_DATA=json.dumps(_sd([("billing:1.0", "billing")])))

        with pytest.raises(ReferenceError, match="'billing'"):
            _run(ctx, SD_STEPS)
