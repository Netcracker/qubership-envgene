import json
from pathlib import Path

import pytest
import yaml
from envgene_shared.crypto.cred_store import open_cred_store

from pipeline import orchestrator
from pipeline.pipeline_parameters import PipelineParametersHandler

CLUSTER = "cluster-01"
ENV = "env-01"

# The steps from the namespace map up to the Deploy Plan built from the SD, in the order of the pipeline.
# A step that does not exist yet is left out, so a test reads the behaviour of the code it runs on.
SD_STEPS = ["DeployPostfixNamespaceMapStep", "ReconcileDeployPlanStep", "ProcessSdStep", "MigrateSdToDeployPlanStep"]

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
    def test_gitlab_deploy_keeps_sd_yaml(self, monkeypatch, instance, rendered_map):
        instance.namespaces({"core": "env-01-core", "billing": "env-01-billing"})
        instance.sd([("billing:1.0", "billing")])
        instance.plan([("billing:1.0", "billing", "env-01-billing")])
        sd_before = instance.sd_path.read_bytes()
        rendered_map["map"] = {"core": "env-01-core"}

        _run(_ctx(monkeypatch, PIPELINE_TYPE="GITLAB_DEPLOY", OPERATION_TYPE="DEPLOY"), SD_STEPS)

        assert instance.sd_path.read_bytes() == sd_before
