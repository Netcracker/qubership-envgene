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


def test_unknown_namespace_warns_and_the_listed_one_is_cleaned(cleanup_context, monkeypatch):
    cleanup_context.params["NAMESPACE_NAMES"] = "env-core;does-not-exist"
    warnings = []
    monkeypatch.setattr(logger, "warning", warnings.append)

    reduce_deployment_plan(cleanup_context)

    assert [entry["namespace"] for entry in openYaml(EnvgeneDeployPlan.path())] == ["env-origin", "env-peer"]
    assert len(warnings) == 1


def test_clean_of_namespace_removed_by_a_deploy_keeps_the_plan(cleanup_context, monkeypatch):
    cleanup_context.params["NAMESPACE_NAMES"] = "env-removed"
    initial_entities = cleanup_context.deploy_plan.to_dict()
    warnings = []
    monkeypatch.setattr(logger, "warning", warnings.append)

    reduce_deployment_plan(cleanup_context)

    assert openYaml(EnvgeneDeployPlan.path()) == initial_entities
    assert len(warnings) == 1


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


def test_environment_without_namespaces_cleans_the_plan_and_warns(cleanup_context, monkeypatch):
    shutil.rmtree(_env_dir() / "Namespaces")
    cleanup_context.params["NAMESPACE_NAMES"] = "env-core"
    warnings = []
    monkeypatch.setattr(logger, "warning", warnings.append)

    reduce_deployment_plan(cleanup_context)

    assert [entry["namespace"] for entry in openYaml(EnvgeneDeployPlan.path())] == ["env-origin", "env-peer"]
    assert len(warnings) == 1


def test_validation_does_not_create_a_namespace_map(cleanup_context):
    cleanup_context.params["NAMESPACE_NAMES"] = "env-core"

    reduce_deployment_plan(cleanup_context)

    assert not (_env_dir() / "Inventory" / "namespace-map.yml").exists()
