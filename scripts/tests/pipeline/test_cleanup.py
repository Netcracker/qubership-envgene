import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from deployment_plan.process_deployment_plan import reduce_deployment_plan
from dpg.v1.internal.deployment_plan.models import DeployPlanEntity
from envgene.common.logging import logger
from envgene.instance.deploy_plan import EnvgeneDeployPlan
from envgene.yaml.io import openYaml, write_yaml_file


ENVIRONMENT_NAMESPACES = {
    "core": "env-core", "bss-origin": "env-origin", "bss-peer": "env-peer", "controller": "env-controller",
}


def _env_dir() -> Path:
    return Path("environments") / "cluster-01" / "env-01"


def _write_namespace(folder: str, name: str) -> None:
    write_yaml_file(_env_dir() / "Namespaces" / folder / "namespace.yml", {"name": name})


@pytest.fixture
def cleanup_context(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CLUSTER_NAME", "cluster-01")
    monkeypatch.setenv("ENVIRONMENT_NAME", "env-01")
    monkeypatch.setenv("FULL_ENV_NAME", "cluster-01/env-01")
    (tmp_path / _env_dir() / "Inventory").mkdir(parents=True)
    for folder, name in ENVIRONMENT_NAMESPACES.items():
        _write_namespace(folder, name)
    plan = EnvgeneDeployPlan(entities=[
        DeployPlanEntity(version="app:1.0", namespace=namespace, deployPostfix=postfix)
        for namespace, postfix in (("env-core", "core"), ("env-origin", "bss"), ("env-peer", "bss"))
    ])
    plan.write()
    return SimpleNamespace(params={}, deploy_plan=plan)


@pytest.mark.parametrize("names, remaining", [
    (None, []),
    ("", []),
    ("env-core", ["env-origin", "env-peer"]),
    ("env-origin;env-peer", ["env-core"]),
    (r"env-origin\nenv-peer", ["env-core"]),
])
def test_reduce_plan_preserves_only_unselected_namespaces(cleanup_context, names, remaining):
    cleanup_context.params["NAMESPACE_NAMES"] = names

    reduce_deployment_plan(cleanup_context)

    assert [entry["namespace"] for entry in openYaml(EnvgeneDeployPlan.path())] == remaining
    assert [entry.namespace for entry in cleanup_context.deploy_plan.entities] == remaining
    assert not EnvgeneDeployPlan.delta_path().exists()
    assert not Path("deploy-plan.yaml").exists()


def test_unknown_namespace_fails_before_any_plan_is_changed(cleanup_context):
    cleanup_context.params["NAMESPACE_NAMES"] = "env-core;does-not-exist"
    initial_plan = EnvgeneDeployPlan.path().read_bytes()
    initial_entities = cleanup_context.deploy_plan.to_dict()

    with pytest.raises(ValueError, match="does-not-exist.*environment instance"):
        reduce_deployment_plan(cleanup_context)

    assert EnvgeneDeployPlan.path().read_bytes() == initial_plan
    assert cleanup_context.deploy_plan.to_dict() == initial_entities


def test_namespace_without_plan_entry_warns_and_preserves_plan(cleanup_context, monkeypatch):
    cleanup_context.params["NAMESPACE_NAMES"] = "env-controller"
    initial_entities = cleanup_context.deploy_plan.to_dict()
    warnings = []
    monkeypatch.setattr(logger, "warning", warnings.append)

    reduce_deployment_plan(cleanup_context)

    assert warnings == ["Namespace 'env-controller' is absent from deploy-plan.yml"]
    assert openYaml(EnvgeneDeployPlan.path()) == initial_entities


@pytest.mark.parametrize("map_content", [None, "", "core: env-core\n"])
def test_validation_ignores_the_namespace_map(cleanup_context, map_content):
    # An image before #2012 never committed namespace-map.yml, and a stale one may lack a namespace.
    if map_content is not None:
        (_env_dir() / "Inventory" / "namespace-map.yml").write_text(map_content)
    cleanup_context.params["NAMESPACE_NAMES"] = "env-origin"

    reduce_deployment_plan(cleanup_context)

    assert [entry["namespace"] for entry in openYaml(EnvgeneDeployPlan.path())] == ["env-core", "env-peer"]


def test_namespace_removed_from_template_but_deployed_can_be_cleaned(cleanup_context):
    # The environment instance of the last deploy, not the current template, says what is deployed.
    _write_namespace("legacy", "env-legacy")
    cleanup_context.deploy_plan = EnvgeneDeployPlan(entities=[
        DeployPlanEntity(version="app:1.0", namespace="env-legacy", deployPostfix="legacy"),
        *cleanup_context.deploy_plan.entities,
    ])
    cleanup_context.params["NAMESPACE_NAMES"] = "env-legacy"

    reduce_deployment_plan(cleanup_context)

    assert [entry["namespace"] for entry in openYaml(EnvgeneDeployPlan.path())] == ["env-core", "env-origin", "env-peer"]


def test_environment_without_namespaces_rejects_the_requested_namespace(cleanup_context):
    # CLEAN is run after a deploy, so an environment without rendered namespaces has nothing to clean.
    shutil.rmtree(_env_dir() / "Namespaces")
    cleanup_context.params["NAMESPACE_NAMES"] = "env-core"
    initial_plan = EnvgeneDeployPlan.path().read_bytes()

    with pytest.raises(ValueError, match="env-core.*environment instance"):
        reduce_deployment_plan(cleanup_context)

    assert EnvgeneDeployPlan.path().read_bytes() == initial_plan


def test_validation_does_not_create_a_namespace_map(cleanup_context):
    cleanup_context.params["NAMESPACE_NAMES"] = "env-core"

    reduce_deployment_plan(cleanup_context)

    assert not (_env_dir() / "Inventory" / "namespace-map.yml").exists()
