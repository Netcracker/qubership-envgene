from envgene_linter.engine import run_check
from envgene_linter.model import Action, Severity


def _findings(root):
    return [item for item in run_check(root).findings if item.rule == "TPL-11"]


def test_literal_parameters_in_a_template_are_fix(tmp_path):
    path = tmp_path / "templates" / "parameters" / "service.yml"
    path.parent.mkdir(parents=True)
    path.write_text(
        "DEPLOYMENT_ENV: env-1\n"
        "CLOUD_NAME: cluster-01\n"
        "CLUSTER_NAME: demo-cluster\n"
        "CLOUD_PUBLIC_HOST: public.demo.example\n"
        'CLOUD_API_PORT: "6443"\n'
        'dpt_package.CLOUD_NAME: "dmz_refcube"\n'
        'NOTE: "restart after the change"\n',
        encoding="utf-8",
    )

    result = _findings(tmp_path)
    by_key = {item.key: item for item in result}

    assert set(by_key) == {
        "DEPLOYMENT_ENV",
        "CLOUD_NAME",
        "CLUSTER_NAME",
        "CLOUD_PUBLIC_HOST",
        "CLOUD_API_PORT",
        "dpt_package.CLOUD_NAME",
    }
    assert by_key["DEPLOYMENT_ENV"].line == 1
    assert by_key["DEPLOYMENT_ENV"].message == (
        "**DEPLOYMENT_ENV** repeats the environment name.\n\nValue: **env-1**"
    )
    assert by_key["DEPLOYMENT_ENV"].hint == "Replace it with {{ current_env.name }}."
    assert by_key["CLOUD_NAME"].hint == "Replace it with {{ current_env.cloud }}."
    assert by_key["CLUSTER_NAME"].hint == "Replace it with {{ current_env.cluster.name }}."
    assert by_key["CLOUD_PUBLIC_HOST"].hint == (
        "Replace it with {{ current_env.cloud_passport.cloud.CLOUD_PUBLIC_HOST }}."
    )
    assert by_key["CLOUD_API_PORT"].message.endswith("Value: **6443**")
    assert by_key["CLOUD_API_PORT"].hint == "Replace it with {{ current_env.cluster.cloud_api_port }}."
    assert by_key["dpt_package.CLOUD_NAME"].hint == "Replace it with {{ current_env.cloud }}."
    assert all(item.severity is Severity.WARNING and item.action is Action.FIX for item in result)
    assert all(item.path == path for item in result)


def test_context_expressions_schema_types_and_other_keys_are_silent(tmp_path):
    templates = tmp_path / "templates"
    templates.mkdir()
    (templates / "service.yml.j2").write_text(
        'DEPLOYMENT_ENV: "{{ current_env.name }}"\n'
        'CLOUD_NAME: "{{ current_env.cloud }}"\n'
        'CLUSTER_NAME: "{{ current_env.cluster.name }}"\n'
        'CLOUD_PUBLIC_HOST: "{% if ready %}apps.{% endif %}{{ current_env.cluster.cloud_public_url }}"\n'
        'CLOUD_API_PORT: "{{ current_env.cluster.cloud_api_port }}"\n'
        'ENVIRONMENT_NAME: "ndt-${NAMESPACE}"\n'
        'CLOUD_API_HOST: "string"\n'
        'publicCloudName: "azure"\n'
        'clusterName: "opensearch"\n'
        'NOTE: "restart after the change"\n',
        encoding="utf-8",
    )
    environment = tmp_path / "environments" / "parameters"
    environment.mkdir(parents=True)
    (environment / "service.yml").write_text("DEPLOYMENT_ENV: env-1\n", encoding="utf-8")

    result = run_check(tmp_path)
    assert _findings(tmp_path) == []
    assert "TPL-11" not in result.not_applicable_rules


def test_template_repository_without_environments_runs_tpl11(tmp_path):
    path = tmp_path / "templates" / "parameters.yml.j2"
    path.parent.mkdir()
    path.write_text(
        'CLOUD_API_PORT: "6443"\n'
        'CLOUD_PUBLIC_HOST: "{% if env_type == "ocp" %}apps.{% endif %}{{ current_env.cluster.cloud_public_url }}"\n',
        encoding="utf-8",
    )

    result = run_check(tmp_path)
    findings = _findings(tmp_path)
    assert [item.key for item in findings] == ["CLOUD_API_PORT"]
    assert findings[0].path == path
    assert "TPL-11" not in result.not_applicable_rules
