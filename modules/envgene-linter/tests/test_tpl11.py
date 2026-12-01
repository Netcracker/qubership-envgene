from envgene_linter.engine import run_check
from envgene_linter.model import Action, Severity


def _findings(root):
    return [item for item in run_check(root).findings if item.rule == "TPL-11"]


def test_literal_names_hosts_and_ports_are_fix(repo):
    repo.env("cluster-01", "env-1", deploy={"cloud": ["service-deploy"]})
    definition = repo.root / "environments/cluster-01/env-1/Inventory/env_definition.yml"
    definition.write_text(
        definition.read_text(encoding="utf-8").replace(
            "  environmentName: env-1\n",
            "  environmentName: env-1\n  cloudName: cluster-01\n",
        ),
        encoding="utf-8",
    )
    repo.passport("passport", {"cloud": {
        "CLOUD_API_HOST": "api.cluster-01.example",
        "CLOUD_API_PORT": 6443,
        "CLOUD_PUBLIC_HOST": "public.cluster-01.example",
    }}, cluster="cluster-01")
    repo.env_paramset("cluster-01", "env-1", "service-deploy", {
        "DEPLOYMENT_ENV": "env-1",
        "CLOUD_NAME": "cluster-01",
        "API_HOST": "api.cluster-01.example",
        "API_URL": "https://api.cluster-01.example/health",
        "API_PORT": 6443,
        "NOTE": "leave this text",
    })

    result = _findings(repo.root)
    by_key = {item.key: item for item in result}

    assert set(by_key) == {"DEPLOYMENT_ENV", "CLOUD_NAME", "API_HOST", "API_URL", "API_PORT"}
    assert by_key["DEPLOYMENT_ENV"].line == 3
    assert by_key["DEPLOYMENT_ENV"].message == (
        "**DEPLOYMENT_ENV** repeats the environment name.\n\nValue: **env-1**"
    )
    assert by_key["DEPLOYMENT_ENV"].hint == "Replace it with {{ current_env.name }}."
    assert by_key["CLOUD_NAME"].hint == "Replace it with {{ current_env.cloud }}."
    assert by_key["API_URL"].hint == "Replace the host with {{ current_env.cloud_passport.cloud.CLOUD_PUBLIC_HOST }}."
    assert by_key["API_PORT"].message.endswith("Value: **6443**")
    assert all(item.severity is Severity.WARNING and item.action is Action.FIX for item in result)


def test_context_expressions_and_source_files_are_silent(repo):
    repo.env("cluster-01", "env-1", deploy={"cloud": ["service-deploy"]})
    repo.passport("passport", {"cloud": {
        "CLOUD_API_HOST": "api.cluster-01.example",
        "CLOUD_API_PORT": 6443,
    }}, cluster="cluster-01")
    repo.env_paramset("cluster-01", "env-1", "service-deploy", {
        "DEPLOYMENT_ENV": '"{{ current_env.name }}"',
        "API_HOST": '"{{ current_env.cluster.cloud_api_url }}"',
        "API_PORT": '"{{ current_env.cluster.cloud_api_port }}"',
        "NOTE": "leave this text",
    })

    assert _findings(repo.root) == []


def test_template_repository_without_environments_is_not_applicable(tmp_path):
    path = tmp_path / "templates" / "parameters.yml.j2"
    path.parent.mkdir()
    path.write_text("DEPLOYMENT_ENV: env-1\n", encoding="utf-8")

    result = run_check(tmp_path)
    assert _findings(tmp_path) == []
    assert "TPL-11" in result.not_applicable_rules
