import json

import pytest
from click.testing import CliRunner

from envgene_linter.cli import main
from envgene_linter.engine import run_check
from envgene_linter.html_report import REPORT_FILENAME
from envgene_linter.model import Action, Severity
from envgene_linter.report import JSON_REPORT_FILENAME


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


def test_nested_yaml_and_jinja_under_templates_are_checked(tmp_path):
    nested = tmp_path / "templates" / "parameters" / "extra"
    nested.mkdir(parents=True)
    (nested / "cloud.yml").write_text("CLOUD_NAME: dmz_refcube\n", encoding="utf-8")
    (nested / "cluster.yaml").write_text("CLUSTER_NAME: demo-cluster\n", encoding="utf-8")
    (nested / "port.yml.j2").write_text("CLOUD_API_PORT: 6443\n", encoding="utf-8")
    (nested / "README.md").write_text("ENVIRONMENT_NAME: env-1\n", encoding="utf-8")

    found = {item.path.name: item.key for item in _findings(tmp_path)}

    assert found == {
        "cloud.yml": "CLOUD_NAME",
        "cluster.yaml": "CLUSTER_NAME",
        "port.yml.j2": "CLOUD_API_PORT",
    }


def _environment(root, cluster, name, inventory):
    path = root / "environments" / cluster / name / "Inventory" / "env_definition.yml"
    path.parent.mkdir(parents=True)
    lines = ["inventory:"]
    lines.extend(f"  {key}: {value}" for key, value in inventory.items())
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _passport(root, cluster, name, cloud):
    path = root / "environments" / cluster / "cloud-passport" / f"{name}.yml"
    path.parent.mkdir(parents=True)
    lines = ["cloud:"]
    lines.extend(f"  {key}: {value}" for key, value in cloud.items())
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_instance_current_env_values_flag_only_matching_literals(tmp_path):
    _environment(tmp_path, "demo-cluster", "env-1", {
        "environmentName": "env-1",
        "cloudName": "cluster-01",
        "clusterUrl": "https://api.demo.example:6443",
        "cloudPassport": "demo-cluster",
    })
    _passport(tmp_path, "demo-cluster", "demo-cluster", {
        "CLOUD_API_HOST": "passport.demo.example",
        "CLOUD_PRIVATE_HOST": "private.demo.example",
        "CLOUD_API_PORT": "6443",
    })
    path = tmp_path / "templates" / "env_templates" / "cloud.yml.j2"
    path.parent.mkdir(parents=True)
    path.write_text(
        'apiPort: "6443"\n'
        "apiUrl: api.demo.example\n"
        "publicUrl: demo.example\n"
        "privateUrl: private.demo.example\n"
        "CLOUD_API_HOST: passport.demo.example\n"
        'CLOUD_API_PORT: "443"\n'
        "DEPLOYMENT_ENV: env-1\n"
        "CLOUD_NAME: cluster-01\n"
        "CLUSTER_NAME: demo-cluster\n"
        'NOTE: "6443"\n'
        'apiPort: "{{ current_env.cluster.cloud_api_port }}"\n'
        'protocol: "https"\n'
        'CLOUD_API_PORT: "${CLOUD_API_PORT}"\n',
        encoding="utf-8",
    )

    result = run_check(tmp_path, rules=("TPL-11",))
    by_key = {item.key: item for item in result.findings}

    assert set(by_key) == {
        "apiPort",
        "apiUrl",
        "publicUrl",
        "privateUrl",
        "CLOUD_API_HOST",
        "DEPLOYMENT_ENV",
        "CLOUD_NAME",
        "CLUSTER_NAME",
    }
    assert by_key["apiPort"].hint == "Replace it with {{ current_env.cluster.cloud_api_port }}."
    assert by_key["apiUrl"].hint == "Replace it with {{ current_env.cluster.cloud_api_url }}."
    assert by_key["publicUrl"].hint == "Replace it with {{ current_env.cluster.cloud_public_url }}."
    assert by_key["privateUrl"].hint == (
        "Replace it with {{ current_env.cloud_passport.cloud.CLOUD_PRIVATE_HOST }}."
    )
    assert by_key["CLOUD_API_HOST"].hint == (
        "Replace it with {{ current_env.cloud_passport.cloud.CLOUD_API_HOST }}."
    )
    assert by_key["apiPort"].line == 1
    assert all(item.path == path for item in result.findings)


def test_each_environment_keeps_its_own_port(tmp_path):
    _environment(tmp_path, "demo-cluster", "env-a", {
        "environmentName": "env-a",
        "clusterUrl": "https://api.demo.example:6443",
    })
    _environment(tmp_path, "demo-cluster", "env-b", {
        "environmentName": "env-b",
        "clusterUrl": "https://api.other.example:443",
    })
    older = tmp_path / "templates" / "older.yml"
    newer = tmp_path / "templates" / "newer.yml"
    older.parent.mkdir(parents=True)
    older.write_text('apiPort: "6443"\n', encoding="utf-8")
    newer.write_text('apiPort: "443"\nCLOUD_API_PORT: "9999"\n', encoding="utf-8")

    found = {(item.path.name, item.key, item.line) for item in run_check(tmp_path, rules=("TPL-11",)).findings}

    assert found == {("older.yml", "apiPort", 1), ("newer.yml", "apiPort", 1)}


def test_passport_fills_current_env_when_cluster_url_is_absent(tmp_path):
    _environment(tmp_path, "demo-cluster", "env-1", {
        "environmentName": "env-1",
        "cloudPassport": "demo-cluster",
    })
    _passport(tmp_path, "demo-cluster", "demo-cluster", {
        "CLOUD_API_HOST": "api.demo.example",
        "CLOUD_PUBLIC_HOST": "apps.demo.example",
        "CLOUD_API_PORT": "6443",
    })
    path = tmp_path / "templates" / "cloud.yml.j2"
    path.parent.mkdir()
    path.write_text(
        'apiPort: "6443"\n'
        "apiUrl: api.demo.example\n"
        "publicUrl: apps.demo.example\n"
        "CLOUD_NAME: demo_cluster_env_1\n"
        "CLOUD_NAME: other-cloud\n",
        encoding="utf-8",
    )

    by_key = {}
    for item in run_check(tmp_path, rules=("TPL-11",)).findings:
        by_key.setdefault(item.key, []).append(item)

    assert [item.line for item in by_key["apiPort"]] == [1]
    assert by_key["apiPort"][0].hint == "Replace it with {{ current_env.cluster.cloud_api_port }}."
    assert by_key["apiUrl"][0].hint == "Replace it with {{ current_env.cluster.cloud_api_url }}."
    assert by_key["publicUrl"][0].hint == "Replace it with {{ current_env.cluster.cloud_public_url }}."
    assert [item.line for item in by_key["CLOUD_NAME"]] == [4]
    assert by_key["CLOUD_NAME"][0].hint == "Replace it with {{ current_env.cloud }}."
    assert all(item.path == path for item in run_check(tmp_path, rules=("TPL-11",)).findings)


def test_template_repository_is_compared_with_the_instance(tmp_path):
    instance = tmp_path / "instance"
    template = tmp_path / "template"
    _environment(instance, "demo-cluster", "env-1", {
        "environmentName": "env-1",
        "clusterUrl": "https://api.demo.example:6443",
    })
    path = template / "templates" / "cloud.yml.j2"
    path.parent.mkdir(parents=True)
    path.write_text('apiPort: "6443"\nCLOUD_API_PORT: "443"\n', encoding="utf-8")

    own = run_check(instance, rules=("TPL-11",))
    compared = run_check(instance, template_repo=template, rules=("TPL-11",))

    assert own.findings == []
    assert [(item.path, item.key) for item in compared.findings] == [(path, "apiPort")]


def test_remaining_current_env_scalars_match_their_values(tmp_path):
    env = tmp_path / "environments" / "demo-cluster" / "env-1" / "Inventory"
    env.mkdir(parents=True)
    (env / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: env-1\n"
        "  tenantName: platform\n"
        "  deployer: cmdb\n"
        "  description: Demo environment\n"
        "  owners: platform-team\n"
        "  clusterUrl: https://api.demo.example:6443\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  additionalTemplateVariables:\n"
        "    GLOBAL_LEVEL_PARAM1: from-inventory\n",
        encoding="utf-8",
    )
    deployer = tmp_path / "environments" / "demo-cluster" / "env-1" / "app-deployer"
    deployer.mkdir(parents=True)
    (deployer / "deployer.yml").write_text(
        "cmdb:\n  deployerUrl: https://cmdb.example/app\n",
        encoding="utf-8",
    )
    (tmp_path / "configuration").mkdir()
    (tmp_path / "configuration" / "deployer.yml").write_text(
        "cmdb:\n  deployerUrl: https://cmdb.example/root\n",
        encoding="utf-8",
    )
    path = tmp_path / "templates" / "cloud.yml.j2"
    path.parent.mkdir()
    path.write_text(
        "tenantName: platform\n"
        "name: platform\n"
        "CMDB-NAME: cmdb\n"
        "CMDB-URL: https://cmdb.example/app\n"
        "CMDB-URL: https://cmdb.example/root\n"
        "description: Demo environment\n"
        "description: other text\n"
        "owners: platform-team\n"
        "NOTE: platform-team\n"
        "TEMPLATE_NAME: composite\n"
        "GLOBAL_LEVEL_PARAM1: from-inventory\n"
        "OTHER: from-inventory\n"
        "protocol: https\n"
        "CLOUD_PROTOCOL: HTTPS\n"
        'protocol: "{{ current_env.cluster.cloud_api_protocol }}"\n',
        encoding="utf-8",
    )

    found = {(item.key, item.line, item.hint) for item in run_check(tmp_path, rules=("TPL-11",)).findings}

    assert found == {
        ("tenantName", 1, "Replace it with {{ current_env.tenant }}."),
        ("CMDB-NAME", 3, "Replace it with {{ current_env.cmdb_name }}."),
        ("CMDB-URL", 4, "Replace it with {{ current_env.cmdb_url }}."),
        ("description", 6, "Replace it with {{ current_env.description }}."),
        ("owners", 8, "Replace it with {{ current_env.owners }}."),
        ("NOTE", 9, "Replace it with {{ current_env.owners }}."),
        ("TEMPLATE_NAME", 10, "Replace it with {{ current_env.env_template }}."),
        ("GLOBAL_LEVEL_PARAM1", 11, "Replace it with {{ current_env.additionalTemplateVariables.GLOBAL_LEVEL_PARAM1 }}."),
        ("CLOUD_PROTOCOL", 14, "Replace it with {{ current_env.cluster.cloud_api_protocol }}."),
    }
    assert all(item.path == path for item in run_check(tmp_path, rules=("TPL-11",)).findings)


def test_cmdb_url_uses_repository_deployer_when_the_environment_file_has_no_entry(tmp_path):
    _environment(tmp_path, "demo-cluster", "env-1", {
        "environmentName": "env-1",
        "deployer": "cmdb",
    })
    configuration = tmp_path / "configuration"
    configuration.mkdir()
    (configuration / "deployer.yml").write_text(
        "cmdb:\n  deployerUrl: https://cmdb.example/root\n",
        encoding="utf-8",
    )
    path = tmp_path / "templates" / "cloud.yml"
    path.parent.mkdir()
    path.write_text("CMDB-URL: https://cmdb.example/root\n", encoding="utf-8")

    findings = run_check(tmp_path, rules=("TPL-11",)).findings

    assert [(item.key, item.hint) for item in findings] == [
        ("CMDB-URL", "Replace it with {{ current_env.cmdb_url }}."),
    ]


def test_deploy_parameters_use_calculator_macros(tmp_path):
    _environment(tmp_path, "demo-cluster", "env-1", {
        "environmentName": "env-1",
        "tenantName": "platform",
        "cloudName": "cluster-01",
        "clusterUrl": "https://api.demo.example:6443",
    })
    cloud = tmp_path / "environments" / "demo-cluster" / "env-1" / "cloud.yml"
    cloud.write_text(
        "name: cluster-01\n"
        "apiUrl: api.demo.example\n"
        "publicUrl: demo.example\n"
        "privateUrl: \"\"\n"
        "protocol: HTTPS\n"
        "apiPort: \"6443\"\n"
        "dbaasConfigs:\n"
        "  - enable: false\n"
        "    apiUrl: http://disabled.example\n"
        "  - enable: true\n"
        "    apiUrl: http://dbaas.internal:8080\n"
        "    aggregatorUrl: https://aggregator.example\n"
        "maasConfig:\n"
        "  enable: true\n"
        "  maasUrl: https://maas.example\n"
        "  maasInternalAddress: http://maas.internal:8080\n"
        "vaultConfig:\n"
        "  enable: true\n"
        "  url: http://vault.internal:8200\n"
        "consulConfig:\n"
        "  enabled: true\n"
        "  internalUrl: http://consul.internal:8500\n"
        "  publicUrl: https://consul.example\n",
        encoding="utf-8",
    )
    path = tmp_path / "templates" / "parameters" / "service.yml"
    path.parent.mkdir(parents=True)
    path.write_text(
        "deployParameters:\n"
        "  TENANTNAME: platform\n"
        "  CLOUDNAME: cluster-01\n"
        "  CLOUD_API_HOST: api.demo.example\n"
        "  CLOUD_PUBLIC_HOST: demo.example\n"
        "  CLOUD_PRIVATE_HOST: demo.example\n"
        "  CLOUD_PROTOCOL: https\n"
        "  CLOUD_API_PORT: \"6443\"\n"
        "  API_DBAAS_ADDRESS: http://dbaas.internal:8080\n"
        "  API_DBAAS_ADDRESS: http://disabled.example\n"
        "  DBAAS_AGGREGATOR_ADDRESS: https://aggregator.example\n"
        "  MAAS_INTERNAL_ADDRESS: http://maas.internal:8080\n"
        "  MAAS_EXTERNAL_ROUTE: https://maas.example\n"
        "  VAULT_ADDR: http://vault.internal:8200\n"
        "  PUBLIC_VAULT_URL: http://vault.internal:8200\n"
        "  CONSUL_URL: http://consul.internal:8500\n"
        "  CONSUL_PUBLIC_URL: https://consul.example\n"
        "  NOTE: api.demo.example\n"
        "e2eParameters:\n"
        "  CLOUD_API_HOST: api.demo.example\n"
        "  API_DBAAS_ADDRESS: http://dbaas.internal:8080\n"
        "technicalConfigurationParameters:\n"
        "  CLOUD_PROTOCOL: https\n"
        "  CLOUD_API_PORT: \"6443\"\n",
        encoding="utf-8",
    )

    found = {
        (item.line, item.key, item.hint) for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (2, "TENANTNAME", "Replace it with ${TENANTNAME}."),
        (3, "CLOUDNAME", "Replace it with ${CLOUDNAME}."),
        (4, "CLOUD_API_HOST", "Replace it with ${CLOUD_API_HOST}."),
        (5, "CLOUD_PUBLIC_HOST", "Replace it with ${CLOUD_PUBLIC_HOST}."),
        (6, "CLOUD_PRIVATE_HOST", "Replace it with ${CLOUD_PRIVATE_HOST}."),
        (7, "CLOUD_PROTOCOL", "Replace it with ${CLOUD_PROTOCOL}."),
        (9, "API_DBAAS_ADDRESS", "Replace it with ${API_DBAAS_ADDRESS}."),
        (11, "DBAAS_AGGREGATOR_ADDRESS", "Replace it with ${DBAAS_AGGREGATOR_ADDRESS}."),
        (12, "MAAS_INTERNAL_ADDRESS", "Replace it with ${MAAS_INTERNAL_ADDRESS}."),
        (13, "MAAS_EXTERNAL_ROUTE", "Replace it with ${MAAS_EXTERNAL_ROUTE}."),
        (14, "VAULT_ADDR", "Replace it with ${VAULT_ADDR}."),
        (15, "PUBLIC_VAULT_URL", "Replace it with ${PUBLIC_VAULT_URL}."),
        (16, "CONSUL_URL", "Replace it with ${CONSUL_URL}."),
        (17, "CONSUL_PUBLIC_URL", "Replace it with ${CONSUL_PUBLIC_URL}."),
        (18, "NOTE", "Replace it with ${CLOUD_API_HOST}."),
        (20, "CLOUD_API_HOST", "Replace it with {{ current_env.cluster.cloud_api_url }}."),
        (24, "CLOUD_API_PORT", "Replace it with {{ current_env.cluster.cloud_api_port }}."),
    }


def test_cloud_template_literals_feed_calculator_macros_until_cloud_is_generated(tmp_path):
    _environment(tmp_path, "demo-cluster", "env-1", {
        "environmentName": "env-1",
        "tenantName": "platform",
        "cloudName": "cluster-01",
        "clusterUrl": "https://api.demo.example:6443",
    })
    cloud = tmp_path / "templates" / "env_templates" / "cloud.yml.j2"
    cloud.parent.mkdir(parents=True)
    cloud.write_text(
        "name: \"{{ current_env.cloudNameWithCluster }}\"\n"
        "apiUrl: other.example\n"
        "apiPort: \"{{ current_env.cluster.cloud_api_port }}\"\n"
        "dbaasConfigs:\n"
        "  - enable: true\n"
        "    apiUrl: http://dbaas.internal:8080\n",
        encoding="utf-8",
    )
    path = tmp_path / "templates" / "parameters" / "service.yml"
    path.parent.mkdir(parents=True)
    path.write_text(
        "deployParameters:\n"
        "  CLOUD_API_HOST: other.example\n"
        "  CLOUD_API_HOST: api.demo.example\n"
        "  API_DBAAS_ADDRESS: http://dbaas.internal:8080\n"
        "apiUrl: other.example\n",
        encoding="utf-8",
    )

    found = {(item.line, item.key, item.hint) for item in run_check(tmp_path, rules=("TPL-11",)).findings}

    assert (cloud, "apiUrl") not in {(item.path, item.key) for item in run_check(tmp_path, rules=("TPL-11",)).findings}
    assert found == {
        (2, "CLOUD_API_HOST", "Replace it with ${CLOUD_API_HOST}."),
        (3, "CLOUD_API_HOST", "Replace it with ${CLOUD_API_HOST}."),
        (4, "API_DBAAS_ADDRESS", "Replace it with ${API_DBAAS_ADDRESS}."),
    }


def _instance(tmp_path, name="env01"):
    env = tmp_path / "environments" / "lab-cluster" / name
    inventory = env / "Inventory"
    inventory.mkdir(parents=True)
    (inventory / "env_definition.yml").write_text(
        f"inventory:\n  environmentName: {name}\nenvTemplate:\n  name: composite\n",
        encoding="utf-8",
    )
    return env


def test_generated_instance_name_copies_stay_silent_and_parameter_set_copies_are_findings(tmp_path):
    env = _instance(tmp_path)
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: env01\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - local\n",
        encoding="utf-8",
    )
    (env / "cloud.yml").write_text(
        "name: sample-cloud\n"
        "deployParameters:\n"
        "  environmentName: env01\n"
        "  DEPLOYMENT_ENV: env01\n"
        "  ENVIRONMENT_NAME: env01\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "local.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: local\n"
        "parameters:\n"
        "  environmentName: env01\n"
        "  DEPLOYMENT_ENV: env01\n"
        "  ENVIRONMENT_NAME: env01\n",
        encoding="utf-8",
    )
    application = env / "Namespaces" / "sample-ns" / "Applications" / "sample-app.yml"
    application.parent.mkdir(parents=True)
    application.write_text(
        "name: sample-app\n"
        "deployParameters:\n"
        "  ENVIRONMENT_NAME: env01\n"
        "  DEPLOYMENT_ENV: env01\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (parameters, "environmentName", "Rename the file to .yml.j2 and replace it with {{ current_env.name }}."),
        (parameters, "DEPLOYMENT_ENV", "Rename the file to .yml.j2 and replace it with {{ current_env.name }}."),
        (parameters, "ENVIRONMENT_NAME", "Rename the file to .yml.j2 and replace it with {{ current_env.name }}."),
    }


def test_public_host_literal_points_at_the_calculator_macro(tmp_path):
    env = _instance(tmp_path)
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: env01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - local\n",
        encoding="utf-8",
    )
    (env / "cloud.yml").write_text(
        "name: sample-cloud\n"
        "publicUrl: sample.test\n"
        "apiUrl: api.sample.test\n"
        "deployParameters:\n"
        "  public_cluster_host: sample.test\n"
        "  CLOUD_PUBLIC_HOST: sample.test\n",
        encoding="utf-8",
    )
    application = env / "Namespaces" / "sample-ns" / "Applications" / "sample-app.yml"
    application.parent.mkdir(parents=True)
    application.write_text(
        "deployParameters:\n"
        "  endpoint: sample.test\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "local.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: local\n"
        "parameters:\n"
        "  public_cluster_host: sample.test\n"
        "  CLOUD_PUBLIC_HOST: sample.test\n"
        "  noted: ${CLOUD_PUBLIC_HOST}\n"
        "  gateway: https://sample.test\n"
        "  other_host: apps.sample.test\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.line, item.key, item.scope, item.hint, item.message)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    message = "**public_cluster_host** repeats the cluster public host.\n\nValue: **sample.test**"
    assert found == {
        (
            parameters, 3, "public_cluster_host", "instance",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **sample.test**.",
            message,
        ),
        (
            parameters, 6, "gateway", "instance",
            "Replace it with https://${CLOUD_PUBLIC_HOST}.",
            "**gateway** contains the cluster public host.\n\nValue: **https://sample.test**",
        ),
        (
            parameters, 7, "other_host", "instance",
            "Replace it with apps.${CLOUD_PUBLIC_HOST}.",
            "**other_host** contains the cluster public host.\n\nValue: **apps.sample.test**",
        ),
    }


def test_generated_cloud_does_not_move_the_parameter_set_public_host(tmp_path):
    env = _instance(tmp_path, name="sample-env")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: sample-env\n"
        "  clusterUrl: https://api.sample.test:9443\n"
        "  cloudPassport: lab-passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - sample-cloud\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "lab-passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "cloud:\n"
        "  CLOUD_PUBLIC_HOST: apps.sample.test\n"
        "  CLOUD_API_HOST: api.sample.test\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "sample-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: sample-cloud\n"
        "parameters:\n"
        "  public_cluster_host: sample.test\n"
        "  passport_copy: apps.sample.test\n",
        encoding="utf-8",
    )
    namespace = env / "Namespaces" / "sample-ns" / "namespace.yml"
    namespace.parent.mkdir(parents=True)
    namespace.write_text(
        "deployParameters:\n"
        "  public_cluster_host: sample.test\n"
        "  passport_copy: apps.sample.test\n",
        encoding="utf-8",
    )

    expected = [
        (
            parameters, 4, "passport_copy",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **apps.sample.test**.",
        ),
    ]
    assert [
        (item.path, item.line, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ] == expected

    (env / "cloud.yml").write_text(
        "name: sample-cloud\n"
        "publicUrl: sample.test\n"
        "deployParameters:\n"
        "  public_cluster_host: sample.test\n"
        "  endpoint: apps.sample.test\n",
        encoding="utf-8",
    )
    assert [
        (item.path, item.line, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ] == expected


def test_parameter_set_copies_the_public_host_before_generation(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_host: sample.test\n"
        "  CLOUD_PUBLIC_HOST: sample.test\n"
        "  gateway: ${CLOUD_PUBLIC_HOST}\n"
        "  service: https://my-service.sample.test\n"
        "  neighbor: apps.other.test\n",
        encoding="utf-8",
    )

    found = [
        (item.path, item.line, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [
        (
            parameters,
            3,
            "copied_host",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **sample.test**.",
        ),
        (
            parameters,
            6,
            "service",
            "Replace it with https://my-service.${CLOUD_PUBLIC_HOST}.",
        ),
    ]


def test_passport_host_wins_over_cluster_url_in_a_parameter_set(tmp_path):
    env = _instance(tmp_path, name="ci01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: ci01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - ci01-cloud\n"
        "  envSpecificE2EParamsets:\n"
        "    cloud:\n"
        "    - ci01-e2e\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "version: '1.5'\n"
        "cloud:\n"
        "  CLOUD_PUBLIC_HOST: apps.sample.test\n"
        "  CLOUD_API_HOST: api.sample.test\n"
        "ingress:\n"
        "  PUBLIC_CLUSTER_HOST: apps.sample.test\n"
        "  SERVICE_URL: https://my-service.apps.sample.test\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "ci01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: ci01-cloud\n"
        "parameters:\n"
        "  copied_host: apps.sample.test\n"
        "  derived_host: sample.test\n"
        "applications:\n"
        "  - appName: sample-catalog\n"
        "    parameters:\n"
        "      APP_PUBLIC_HOST: apps.sample.test\n",
        encoding="utf-8",
    )
    e2e = env / "Inventory" / "parameters" / "ci01-e2e.yml"
    e2e.write_text(
        "name: ci01-e2e\n"
        "parameters:\n"
        "  E2E_PUBLIC_HOST: apps.sample.test\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.line, item.key)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (parameters, 3, "copied_host"),
        (parameters, 8, "APP_PUBLIC_HOST"),
    }


def test_cloud_passport_copy_stays_silent(tmp_path):
    env = _instance(tmp_path, name="ci01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: ci01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - ci01-cloud\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "cloud:\n"
        "  CLOUD_PUBLIC_HOST: apps.sample.test\n"
        "ingress:\n"
        "  environmentName: ci01\n"
        "  DEPLOYMENT_ENV: ci01\n"
        "  PUBLIC_CLUSTER_HOST: apps.sample.test\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "ci01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: ci01-cloud\n"
        "parameters:\n"
        "  copied_host: apps.sample.test\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.line, item.key)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (parameters, 3, "copied_host"),
    }


def test_namespace_parameter_set_uses_its_own_public_host_key(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n"
        "    edge:\n"
        "    - lab01-edge\n",
        encoding="utf-8",
    )
    cloud = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    cloud.parent.mkdir()
    cloud.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_host: sample.test\n",
        encoding="utf-8",
    )
    edge = env / "Inventory" / "parameters" / "lab01-edge.yml"
    edge.write_text(
        "name: lab01-edge\n"
        "parameters:\n"
        "  CLOUD_PUBLIC_HOST: edge.sample.test\n"
        "  copied_host: edge.sample.test\n"
        "  cluster_host: sample.test\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.line, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (
            cloud, 3, "copied_host",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **sample.test**.",
        ),
        (
            edge, 4, "copied_host",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **edge.sample.test**.",
        ),
        (
            edge, 5, "cluster_host",
            "Replace it with ${CLOUD_PRIVATE_HOST}, which contains **sample.test**.",
        ),
    }


def test_shared_parameter_set_keeps_a_host_valid_for_both_clusters(tmp_path):
    for cluster, name, url, public_host in (
        ("sample-alpha", "lab01", "https://api.alpha.sample.test:6443", "alpha.sample.test"),
        ("sample-beta", "ci01", "https://api.beta.sample.test:6443", "apps.beta.sample.test"),
    ):
        inventory = tmp_path / "environments" / cluster / name / "Inventory"
        inventory.mkdir(parents=True)
        (inventory / "env_definition.yml").write_text(
            "inventory:\n"
            f"  environmentName: {name}\n"
            f"  clusterUrl: {url}\n"
            "  cloudPassport: passport\n"
            "envTemplate:\n"
            "  name: composite\n"
            "  envSpecificParamsets:\n"
            "    cloud:\n"
            "    - sample-copied-host\n"
            f"    - {name}-cloud\n",
            encoding="utf-8",
        )
        passport = tmp_path / "environments" / cluster / "cloud-passport" / "passport.yml"
        passport.parent.mkdir(parents=True)
        passport.write_text(
            "cloud:\n"
            f"  CLOUD_PUBLIC_HOST: {public_host}\n",
            encoding="utf-8",
        )
        local = inventory / "parameters" / f"{name}-cloud.yml"
        local.parent.mkdir()
        local.write_text(
            f"name: {name}-cloud\n"
            "parameters:\n"
            f"  copied_host: {public_host}\n",
            encoding="utf-8",
        )
    shared = tmp_path / "environments" / "parameters" / "sample-copied-host.yml"
    shared.parent.mkdir(parents=True)
    shared.write_text(
        "name: sample-copied-host\n"
        "parameters:\n"
        "  SITE_PUBLIC_HOST: alpha.sample.test\n"
        "  SITE_SERVICE_URL: https://my-service.alpha.sample.test\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (
            tmp_path / "environments" / "sample-alpha" / "lab01" / "Inventory" / "parameters" / "lab01-cloud.yml",
            "copied_host",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **alpha.sample.test**.",
        ),
        (
            tmp_path / "environments" / "sample-beta" / "ci01" / "Inventory" / "parameters" / "ci01-cloud.yml",
            "copied_host",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **apps.beta.sample.test**.",
        ),
        (
            tmp_path / "environments" / "parameters" / "sample-copied-host.yml",
            "SITE_SERVICE_URL",
            "Replace it with ${CLOUD_PROTOCOL}://my-service.alpha.sample.test.",
        ),
    }


def test_shared_parameter_set_still_flags_one_public_host(tmp_path):
    for name in ("lab01", "lab02"):
        inventory = tmp_path / "environments" / "sample-alpha" / name / "Inventory"
        inventory.mkdir(parents=True)
        (inventory / "env_definition.yml").write_text(
            "inventory:\n"
            f"  environmentName: {name}\n"
            "  clusterUrl: https://api.alpha.sample.test:6443\n"
            "envTemplate:\n"
            "  name: composite\n"
            "  envSpecificParamsets:\n"
            "    cloud:\n"
            "    - sample-copied-host\n",
            encoding="utf-8",
        )
    shared = tmp_path / "environments" / "parameters" / "sample-copied-host.yml"
    shared.parent.mkdir(parents=True)
    shared.write_text(
        "name: sample-copied-host\n"
        "parameters:\n"
        "  SITE_PUBLIC_HOST: alpha.sample.test\n",
        encoding="utf-8",
    )

    found = [
        (item.path, item.line, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [
        (
            shared,
            3,
            "SITE_PUBLIC_HOST",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **alpha.sample.test**.",
        ),
    ]


def test_shared_passport_keeps_a_host_valid_for_both_clusters(tmp_path):
    for cluster, name, url in (
        ("sample-alpha", "lab01", "https://api.alpha.sample.test:6443"),
        ("sample-beta", "ci01", "https://api.beta.sample.test:6443"),
    ):
        inventory = tmp_path / "environments" / cluster / name / "Inventory"
        inventory.mkdir(parents=True)
        (inventory / "env_definition.yml").write_text(
            "inventory:\n"
            f"  environmentName: {name}\n"
            f"  clusterUrl: {url}\n"
            "  cloudPassport: shared\n"
            "envTemplate:\n"
            "  name: composite\n"
            "  envSpecificParamsets:\n"
            "    cloud:\n"
            f"    - {name}-cloud\n",
            encoding="utf-8",
        )
        local = inventory / "parameters" / f"{name}-cloud.yml"
        local.parent.mkdir()
        host = "alpha.sample.test" if cluster == "sample-alpha" else "beta.sample.test"
        local.write_text(
            f"name: {name}-cloud\n"
            "parameters:\n"
            f"  copied_host: {host}\n",
            encoding="utf-8",
        )
    passport = tmp_path / "environments" / "cloud-passport" / "shared.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "ingress:\n"
        "  PASSPORT_PUBLIC_HOST: alpha.sample.test\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.key)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (
            tmp_path / "environments" / "sample-alpha" / "lab01" / "Inventory" / "parameters" / "lab01-cloud.yml",
            "copied_host",
        ),
        (
            tmp_path / "environments" / "sample-beta" / "ci01" / "Inventory" / "parameters" / "ci01-cloud.yml",
            "copied_host",
        ),
    }


def test_shared_passport_copy_stays_silent_when_consumers_share_one_host(tmp_path):
    for name in ("lab01", "lab02"):
        inventory = tmp_path / "environments" / "sample-alpha" / name / "Inventory"
        inventory.mkdir(parents=True)
        (inventory / "env_definition.yml").write_text(
            "inventory:\n"
            f"  environmentName: {name}\n"
            "  clusterUrl: https://api.alpha.sample.test:6443\n",
            encoding="utf-8",
        )
    passport = tmp_path / "environments" / "sample-alpha" / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "ingress:\n"
        "  PASSPORT_PUBLIC_HOST: alpha.sample.test\n",
        encoding="utf-8",
    )

    assert run_check(tmp_path, rules=("TPL-11",)).findings == []


def _derived_environment(root):
    _environment(root, "demo-cluster", "env-1", {
        "environmentName": "env-1",
        "tenantName": "platform",
        "cloudName": "cluster-01",
        "clusterUrl": "https://api.demo.example:6443",
        "deployer": "cmdb",
    })
    deployer = root / "environments" / "demo-cluster" / "env-1" / "app-deployer"
    deployer.mkdir(parents=True)
    (deployer / "deployer.yml").write_text(
        "cmdb:\n  deployerUrl: https://cmdb.example/app\n",
        encoding="utf-8",
    )


def test_template_literal_on_any_key_matches_the_current_env_value(tmp_path):
    _derived_environment(tmp_path)
    path = tmp_path / "templates" / "parameters" / "service.yml"
    path.parent.mkdir(parents=True)
    path.write_text(
        "NOTE: env-1\n"
        "SITE_HOST: demo.example\n"
        "CALLBACK: https://app.demo.example\n"
        "deployParameters:\n"
        "  NOTE: demo.example\n"
        "  SCHEME: https\n",
        encoding="utf-8",
    )

    found = {
        (item.key, item.line, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        ("NOTE", 1, "Replace it with {{ current_env.name }}."),
        ("SITE_HOST", 2, "Replace it with {{ current_env.cluster.cloud_public_url }}."),
        ("CALLBACK", 3, "Replace it with https://app.{{ current_env.cluster.cloud_public_url }}."),
        ("NOTE", 5, "Replace it with ${CLOUD_PUBLIC_HOST}."),
        ("SCHEME", 6, "Replace it with ${CLOUD_PROTOCOL}."),
    }


def test_template_corner_cases_stay_silent(tmp_path):
    _derived_environment(tmp_path)
    env = tmp_path / "environments" / "demo-cluster" / "env-1" / "Inventory" / "env_definition.yml"
    env.write_text(
        env.read_text(encoding="utf-8")
        + "envTemplate:\n"
        + "  name: composite\n"
        + "  additionalTemplateVariables:\n"
        + "    profileBaseline: dev\n",
        encoding="utf-8",
    )
    templates = tmp_path / "templates"
    (templates / "parameters").mkdir(parents=True)
    (templates / "parameters" / "service.yml").write_text(
        "name: env-1\n"
        "CLOUD_LABEL: env-1-core\n"
        "NOTE: \"6443\"\n"
        "FOREIGN_HOST: other.example\n"
        "GRAYLOG_PROTOCOL: https\n"
        "REGISTRY: https://registry.example\n"
        "deployPostfix: env-1\n",
        encoding="utf-8",
    )
    (templates / "appdefs").mkdir()
    (templates / "appdefs" / "platform.yml").write_text("name: env-1\n", encoding="utf-8")
    (templates / "env_templates").mkdir()
    (templates / "env_templates" / "child.yaml").write_text(
        "name: child\nparent: composite\n",
        encoding="utf-8",
    )
    (templates / "resource_profiles").mkdir()
    (templates / "resource_profiles" / "dev.yml").write_text(
        "name: dev-profile\nbaseline: dev\n",
        encoding="utf-8",
    )
    cloud = templates / "env_templates" / "cloud.yml.j2"
    cloud.write_text(
        "name: \"{{ current_env.cloud }}\"\n"
        "maasConfig:\n"
        "  enable: true\n"
        "  maasInternalAddress: http://maas.internal:8080\n"
        "dbaasConfigs:\n"
        "  - enable: true\n"
        "    apiUrl: http://dbaas.internal:8080\n",
        encoding="utf-8",
    )
    (tmp_path / "configuration").mkdir()
    (tmp_path / "configuration" / "deployer.yml").write_text(
        "cmdb:\n  deployerUrl: https://cmdb.example/app\n",
        encoding="utf-8",
    )
    (tmp_path / "samples").mkdir()
    (tmp_path / "samples" / "cloud.yml").write_text("NOTE: env-1\n", encoding="utf-8")

    assert run_check(tmp_path, rules=("TPL-11",)).findings == []


def test_cloud_and_tenant_template_names_match_current_env(tmp_path):
    _derived_environment(tmp_path)
    folder = tmp_path / "templates" / "env_templates" / "common"
    folder.mkdir(parents=True)
    cloud = folder / "cloud.yml.j2"
    tenant = folder / "tenant.yml.j2"
    cloud.write_text("name: cluster-01\n", encoding="utf-8")
    tenant.write_text("name: platform\n", encoding="utf-8")

    found = {
        (item.path.name, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        ("cloud.yml.j2", "name", "Replace it with {{ current_env.cloud }}."),
        ("tenant.yml.j2", "name", "Replace it with {{ current_env.tenant }}."),
    }


def test_copied_service_address_in_template_deploy_parameters_is_a_finding(tmp_path):
    _derived_environment(tmp_path)
    cloud = tmp_path / "templates" / "env_templates" / "cloud.yml.j2"
    cloud.parent.mkdir(parents=True)
    cloud.write_text(
        "maasConfig:\n"
        "  enable: true\n"
        "  maasInternalAddress: http://maas.internal:8080\n",
        encoding="utf-8",
    )
    path = tmp_path / "templates" / "parameters" / "service.yml"
    path.parent.mkdir(parents=True)
    path.write_text(
        "MAAS_COPY: http://maas.internal:8080\n"
        "deployParameters:\n"
        "  MAAS_COPY: http://maas.internal:8080\n",
        encoding="utf-8",
    )

    findings = run_check(tmp_path, rules=("TPL-11",)).findings

    assert [(item.path, item.key, item.line, item.hint) for item in findings] == [
        (path, "MAAS_COPY", 3, "Replace it with ${MAAS_INTERNAL_ADDRESS}."),
    ]


def test_template_ignores_facts_from_environments_that_use_another_template(tmp_path):
    instance = tmp_path / "instance"
    template = tmp_path / "sample-templates-master"
    for cluster, name, artifact, host in (
        ("sample-alpha", "lab01", "sample-templates:1.0.0", "https://api.alpha.sample.test:6443"),
        ("sample-beta", "design-time", "other-templates:1.0.0", "https://api.beta.sample.test:6443"),
    ):
        inventory = instance / "environments" / cluster / name / "Inventory" / "env_definition.yml"
        inventory.parent.mkdir(parents=True)
        inventory.write_text(
            "inventory:\n"
            f"  environmentName: {name}\n"
            f"  clusterUrl: {host}\n"
            "envTemplate:\n"
            f"  artifact: {artifact}\n",
            encoding="utf-8",
        )
    path = template / "templates" / "parameters" / "service.yml"
    path.parent.mkdir(parents=True)
    path.write_text(
        "NOTE: design-time\n"
        "SITE_HOST: beta.sample.test\n"
        "OWN_NOTE: lab01\n",
        encoding="utf-8",
    )

    findings = run_check(instance, template_repo=template, rules=("TPL-11",)).findings

    assert [(item.key, item.hint) for item in findings] == [
        ("OWN_NOTE", "Replace it with {{ current_env.name }}."),
    ]


def test_template_uses_every_environment_when_no_artifact_matches_the_folder(tmp_path):
    instance = tmp_path / "instance"
    template = tmp_path / "envgene-pre-template"
    inventory = instance / "environments" / "sample-alpha" / "lab01" / "Inventory" / "env_definition.yml"
    inventory.parent.mkdir(parents=True)
    inventory.write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.alpha.sample.test:6443\n"
        "envTemplate:\n"
        "  artifact: sample-templates:1.0.0\n",
        encoding="utf-8",
    )
    path = template / "templates" / "parameters" / "service.yml"
    path.parent.mkdir(parents=True)
    path.write_text("NOTE: lab01\n", encoding="utf-8")

    findings = run_check(instance, template_repo=template, rules=("TPL-11",)).findings

    assert [(item.key, item.hint) for item in findings] == [
        ("NOTE", "Replace it with {{ current_env.name }}."),
    ]


def test_deploy_postfix_equal_to_an_environment_name_stays_silent(tmp_path):
    _derived_environment(tmp_path)
    path = tmp_path / "templates" / "parameters" / "service.yml"
    path.parent.mkdir(parents=True)
    path.write_text(
        "deployPostfix: env-1\n"
        "NOTE: env-1\n",
        encoding="utf-8",
    )

    findings = run_check(tmp_path, rules=("TPL-11",)).findings

    assert [(item.key, item.hint) for item in findings] == [
        ("NOTE", "Replace it with {{ current_env.name }}."),
    ]


def test_template_without_environments_still_checks_known_slots_only(tmp_path):
    path = tmp_path / "templates" / "parameters.yml"
    path.parent.mkdir()
    path.write_text(
        "DEPLOYMENT_ENV: env-1\n"
        "NOTE: env-1\n",
        encoding="utf-8",
    )

    findings = run_check(tmp_path, rules=("TPL-11",)).findings

    assert [(item.key, item.hint) for item in findings] == [
        ("DEPLOYMENT_ENV", "Replace it with {{ current_env.name }}."),
    ]


def test_site_parameter_set_used_by_one_environment_is_still_flagged(tmp_path):
    inventory = tmp_path / "environments" / "sample-alpha" / "lab01" / "Inventory"
    inventory.mkdir(parents=True)
    (inventory / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.alpha.sample.test:6443\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - sample-copied-host\n",
        encoding="utf-8",
    )
    shared = tmp_path / "environments" / "parameters" / "sample-copied-host.yml"
    shared.parent.mkdir(parents=True)
    shared.write_text(
        "name: sample-copied-host\n"
        "parameters:\n"
        "  SITE_PUBLIC_HOST: alpha.sample.test\n",
        encoding="utf-8",
    )

    found = [
        (item.path, item.key)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [(shared, "SITE_PUBLIC_HOST")]


def test_parameter_set_environment_name_copy_asks_for_the_jinja_macro(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  environmentName: lab01\n"
        "  DEPLOYMENT_ENV: lab01\n"
        "  PUBLIC_HOSTNAME: lab01\n",
        encoding="utf-8",
    )

    found = {
        (item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        ("environmentName", "Rename the file to .yml.j2 and replace it with {{ current_env.name }}."),
        ("DEPLOYMENT_ENV", "Rename the file to .yml.j2 and replace it with {{ current_env.name }}."),
        ("PUBLIC_HOSTNAME", "Rename the file to .yml.j2 and replace it with {{ current_env.name }}."),
    }


def test_repeated_environment_name_stays_silent_in_each_parameter_set_category(tmp_path):
    env = _instance(tmp_path)
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: env01\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - local-deploy\n"
        "  envSpecificE2EParamsets:\n"
        "    cloud:\n"
        "    - local-e2e\n"
        "  envSpecificTechnicalParamsets:\n"
        "    cloud:\n"
        "    - local-technical\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters"
    parameters.mkdir()
    deploy = parameters / "local-deploy.yml"
    deploy.write_text(
        "name: local-deploy\n"
        "parameters:\n"
        "  environmentName: env01\n"
        "  DEPLOYMENT_ENV: env01\n",
        encoding="utf-8",
    )
    e2e = parameters / "local-e2e.yml"
    e2e.write_text(
        "name: local-e2e\n"
        "parameters:\n"
        "  ENVIRONMENT_NAME: env01\n"
        "  DEPLOYMENT_ENV: env01\n",
        encoding="utf-8",
    )
    technical = parameters / "local-technical.yml"
    technical.write_text(
        "name: local-technical\n"
        "parameters:\n"
        "  environmentName: env01\n"
        "  ENVIRONMENT_NAME: env01\n"
        "  DEPLOYMENT_ENV: env01\n",
        encoding="utf-8",
    )
    (env / "tenant.yml").write_text(
        "name: sample-tenant\n"
        "technicalConfigurationParameters:\n"
        "  environmentName: env01\n"
        "  DEPLOYMENT_ENV: env01\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.key)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (deploy, "environmentName"),
        (deploy, "DEPLOYMENT_ENV"),
    }


def test_environment_name_reference_and_a_single_copy_stay_silent(tmp_path):
    env = _instance(tmp_path)
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: env01\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - local\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "local.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: local\n"
        "parameters:\n"
        "  environmentName: env01\n"
        "  DEPLOYMENT_ENV: ${environmentName}\n"
        "  OTHER_ENV: other-name\n",
        encoding="utf-8",
    )
    (env / "tenant.yml").write_text(
        "name: sample-tenant\n"
        "deployParameters:\n"
        "  environmentName: env01\n"
        "  DEPLOYMENT_ENV: env01\n",
        encoding="utf-8",
    )

    findings = run_check(tmp_path, rules=("TPL-11",)).findings

    assert [(item.path, item.key, item.hint) for item in findings] == [
        (parameters, "environmentName", "Rename the file to .yml.j2 and replace it with {{ current_env.name }}."),
    ]


def test_generated_instance_objects_stay_outside_tpl11(tmp_path):
    env = _instance(tmp_path)
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: env01\n"
        "  clusterUrl: https://api.sample.test:6443\n",
        encoding="utf-8",
    )
    (env / "tenant.yml").write_text(
        "name: sample-tenant\n"
        "deployParameters:\n"
        "  environmentName: env01\n"
        "  DEPLOYMENT_ENV: env01\n",
        encoding="utf-8",
    )
    (env / "cloud.yml").write_text(
        "name: sample-cloud\n"
        "publicUrl: sample.test\n"
        "deployParameters:\n"
        "  public_cluster_host: sample.test\n",
        encoding="utf-8",
    )
    namespace = env / "Namespaces" / "sample-ns" / "namespace.yml"
    namespace.parent.mkdir(parents=True)
    namespace.write_text(
        "name: sample-ns\n"
        "deployParameters:\n"
        "  environmentName: env01\n"
        "  DEPLOYMENT_ENV: env01\n"
        "  public_cluster_host: sample.test\n",
        encoding="utf-8",
    )
    application = env / "Applications" / "sample-catalog.yml"
    application.parent.mkdir(parents=True)
    application.write_text(
        "name: sample-catalog\n"
        "deployParameters:\n"
        "  endpoint: sample.test\n",
        encoding="utf-8",
    )

    assert run_check(tmp_path, rules=("TPL-11",)).findings == []

def _instance_without_template(tmp_path):
    instance = tmp_path / "instance"
    env = _instance(instance)
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: env01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - local\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "local.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: local\n"
        "parameters:\n"
        "  environmentName: env01\n"
        "  DEPLOYMENT_ENV: env01\n"
        "  public_cluster_host: sample.test\n",
        encoding="utf-8",
    )
    namespace = env / "Namespaces" / "sample-ns" / "namespace.yml"
    namespace.parent.mkdir(parents=True)
    namespace.write_text(
        "name: sample-ns\n"
        "deployParameters:\n"
        "  environmentName: env01\n"
        "  DEPLOYMENT_ENV: env01\n"
        "  public_cluster_host: sample.test\n",
        encoding="utf-8",
    )
    return instance


def test_instance_without_a_template_reports_calculator_macros(tmp_path):
    instance = _instance_without_template(tmp_path)

    result = run_check(instance, rules=("TPL-11",))

    assert not (instance / "templates").exists()
    assert "TPL-11" not in result.not_applicable_rules
    assert [(item.line, item.key, item.hint, item.scope) for item in result.findings] == [
        (3, "environmentName", "Rename the file to .yml.j2 and replace it with {{ current_env.name }}.", "instance"),
        (4, "DEPLOYMENT_ENV", "Rename the file to .yml.j2 and replace it with {{ current_env.name }}.", "instance"),
        (5, "public_cluster_host", "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **sample.test**.", "instance"),
    ]


@pytest.mark.parametrize("mode", ["flag", "cwd"])
def test_instance_only_cli_reports_calculator_macros(tmp_path, monkeypatch, mode):
    instance = _instance_without_template(tmp_path)
    if mode == "flag":
        monkeypatch.chdir(tmp_path)
        args = ["check", "-i", str(instance), "-r", "TPL-11"]
    else:
        monkeypatch.chdir(instance)
        args = ["check", "-r", "TPL-11"]

    result = CliRunner().invoke(main, args)

    assert result.exit_code == 0, result.output
    assert (instance / REPORT_FILENAME).is_file()
    assert not (tmp_path / REPORT_FILENAME).exists()
    payload = json.loads((instance / JSON_REPORT_FILENAME).read_text(encoding="utf-8"))
    assert {(item["files"][0].rsplit(":", 2)[0], item["fix_suggestion"]) for item in payload} == {
        (
            "environments/lab-cluster/env01/Inventory/parameters/local.yml",
            "Rename the file to .yml.j2 and replace it with {{ current_env.name }}.",
        ),
        (
            "environments/lab-cluster/env01/Inventory/parameters/local.yml",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **sample.test**.",
        ),
    }


def test_parameter_set_copies_the_cluster_endpoint_macros(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n"
        "  envSpecificE2EParamsets:\n"
        "    cloud:\n"
        "    - lab01-e2e\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "cloud:\n"
        "  CLOUD_API_HOST: api.sample.test\n"
        "  CLOUD_PUBLIC_HOST: sample.test\n"
        "  CLOUD_PRIVATE_HOST: private.sample.test\n"
        "  CLOUD_PROTOCOL: https\n"
        "  CLOUD_API_PORT: \"6443\"\n"
        "ingress:\n"
        "  COPIED_API_HOST: api.sample.test\n"
        "  COPIED_PRIVATE_HOST: private.sample.test\n"
        "  COPIED_PROTOCOL: https\n"
        "  COPIED_API_PORT: \"6443\"\n"
        "  UPPER_PROTOCOL: HTTPS\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_api: api.sample.test\n"
        "  copied_private: private.sample.test\n"
        "  copied_protocol: https\n"
        "  copied_port: \"6443\"\n"
        "  CLOUD_API_HOST: api.sample.test\n"
        "  CLOUD_PRIVATE_HOST: private.sample.test\n"
        "  CLOUD_PROTOCOL: https\n"
        "  CLOUD_API_PORT: \"6443\"\n"
        "  noted: ${CLOUD_API_HOST}\n"
        "  gateway: https://api.sample.test\n"
        "  other_api: api.other.test\n"
        "  upper_protocol: HTTPS\n",
        encoding="utf-8",
    )
    e2e = env / "Inventory" / "parameters" / "lab01-e2e.yml"
    e2e.write_text(
        "name: lab01-e2e\n"
        "parameters:\n"
        "  E2E_API_HOST: api.sample.test\n"
        "  E2E_API_PORT: \"6443\"\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.line, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (
            parameters, 3, "copied_api",
            "Replace it with ${CLOUD_API_HOST}, which contains **api.sample.test**.",
        ),
        (
            parameters, 4, "copied_private",
            "Replace it with ${CLOUD_PRIVATE_HOST}, which contains **private.sample.test**.",
        ),
        (
            parameters, 5, "copied_protocol",
            "Replace it with ${CLOUD_PROTOCOL}, which contains **https**.",
        ),
        (
            parameters, 12, "gateway",
            "Replace it with https://${CLOUD_API_HOST}.",
        ),
    }


def test_parameter_set_copy_of_the_cluster_api_port_stays_silent(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "cloud:\n"
        "  CLOUD_API_HOST: api.sample.test\n"
        "  CLOUD_API_PORT: \"6443\"\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_api: api.sample.test\n"
        "  APP_PORT: \"6443\"\n"
        "  copied_port: \"6443\"\n"
        "  CLOUD_API_PORT: \"6443\"\n",
        encoding="utf-8",
    )

    found = [
        (item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [
        (
            "copied_api",
            "Replace it with ${CLOUD_API_HOST}, which contains **api.sample.test**.",
        ),
    ]


def test_copied_public_host_wins_when_the_private_host_matches(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_host: sample.test\n",
        encoding="utf-8",
    )

    found = [
        (item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [
        (
            "copied_host",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **sample.test**.",
        ),
    ]


def test_namespace_parameter_set_uses_its_own_api_host_key(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n"
        "    edge:\n"
        "    - lab01-edge\n",
        encoding="utf-8",
    )
    cloud = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    cloud.parent.mkdir()
    cloud.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_api: api.sample.test\n",
        encoding="utf-8",
    )
    edge = env / "Inventory" / "parameters" / "lab01-edge.yml"
    edge.write_text(
        "name: lab01-edge\n"
        "parameters:\n"
        "  CLOUD_API_HOST: api.edge.sample.test\n"
        "  copied_api: api.edge.sample.test\n"
        "  cluster_api: api.sample.test\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.line, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (
            cloud, 3, "copied_api",
            "Replace it with ${CLOUD_API_HOST}, which contains **api.sample.test**.",
        ),
        (
            edge, 4, "copied_api",
            "Replace it with ${CLOUD_API_HOST}, which contains **api.edge.sample.test**.",
        ),
        (
            edge, 5, "cluster_api",
            "Replace it with api.${CLOUD_PUBLIC_HOST}.",
        ),
    }


def test_shared_parameter_set_keeps_an_api_host_valid_for_both_clusters(tmp_path):
    for cluster, name, url in (
        ("sample-alpha", "lab01", "https://api.alpha.sample.test:6443"),
        ("sample-beta", "ci01", "https://api.beta.sample.test:6443"),
    ):
        inventory = tmp_path / "environments" / cluster / name / "Inventory"
        inventory.mkdir(parents=True)
        (inventory / "env_definition.yml").write_text(
            "inventory:\n"
            f"  environmentName: {name}\n"
            f"  clusterUrl: {url}\n"
            "envTemplate:\n"
            "  name: composite\n"
            "  envSpecificParamsets:\n"
            "    cloud:\n"
            "    - sample-copied-api\n"
            f"    - {name}-cloud\n",
            encoding="utf-8",
        )
        local = inventory / "parameters" / f"{name}-cloud.yml"
        local.parent.mkdir()
        host = "api.alpha.sample.test" if cluster == "sample-alpha" else "api.beta.sample.test"
        local.write_text(
            f"name: {name}-cloud\n"
            "parameters:\n"
            f"  copied_api: {host}\n",
            encoding="utf-8",
        )
    shared = tmp_path / "environments" / "parameters" / "sample-copied-api.yml"
    shared.parent.mkdir(parents=True)
    shared.write_text(
        "name: sample-copied-api\n"
        "parameters:\n"
        "  SITE_API_HOST: api.alpha.sample.test\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.key)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (
            tmp_path / "environments" / "sample-alpha" / "lab01" / "Inventory" / "parameters" / "lab01-cloud.yml",
            "copied_api",
        ),
        (
            tmp_path / "environments" / "sample-beta" / "ci01" / "Inventory" / "parameters" / "ci01-cloud.yml",
            "copied_api",
        ),
    }


def test_same_api_host_key_stays_silent_when_the_value_differs(tmp_path):
    for name, copied in (("lab01", "api.sample.test"), ("lab02", "api.other.test")):
        inventory = tmp_path / "environments" / "lab-cluster" / name / "Inventory"
        inventory.mkdir(parents=True)
        (inventory / "env_definition.yml").write_text(
            "inventory:\n"
            f"  environmentName: {name}\n"
            "  clusterUrl: https://api.sample.test:6443\n"
            "envTemplate:\n"
            "  name: composite\n"
            "  envSpecificParamsets:\n"
            "    cloud:\n"
            f"    - {name}-cloud\n",
            encoding="utf-8",
        )
        parameters = inventory / "parameters" / f"{name}-cloud.yml"
        parameters.parent.mkdir()
        parameters.write_text(
            f"name: {name}-cloud\n"
            "parameters:\n"
            f"  ODB_API_HOST: {copied}\n",
            encoding="utf-8",
        )

    found = [
        (item.path.name, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [
        (
            "lab01-cloud.yml",
            "ODB_API_HOST",
            "Replace it with ${CLOUD_API_HOST}, which contains **api.sample.test**.",
        ),
    ]


def test_parameter_set_copies_the_dbaas_address_macros(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n"
        "  envSpecificE2EParamsets:\n"
        "    cloud:\n"
        "    - lab01-e2e\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "cloud:\n"
        "  CLOUD_API_HOST: api.sample.test\n"
        "  CLOUD_PUBLIC_HOST: sample.test\n"
        "dbaas:\n"
        "  API_DBAAS_ADDRESS: http://dbaas.sample.test:8080\n"
        "  DBAAS_AGGREGATOR_ADDRESS: https://dbaas-aggregator.sample.test\n"
        "ingress:\n"
        "  COPIED_DBAAS_API: http://dbaas.sample.test:8080\n"
        "  COPIED_DBAAS_AGGREGATOR: https://dbaas-aggregator.sample.test\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_dbaas_api: http://dbaas.sample.test:8080\n"
        "  copied_dbaas_aggregator: https://dbaas-aggregator.sample.test\n"
        "  API_DBAAS_ADDRESS: http://dbaas.sample.test:8080\n"
        "  DBAAS_AGGREGATOR_ADDRESS: https://dbaas-aggregator.sample.test\n"
        "  noted: ${API_DBAAS_ADDRESS}\n"
        "  gateway: http://dbaas.sample.test:8080/health\n"
        "  other_dbaas: http://dbaas.other.test:8080\n",
        encoding="utf-8",
    )
    e2e = env / "Inventory" / "parameters" / "lab01-e2e.yml"
    e2e.write_text(
        "name: lab01-e2e\n"
        "parameters:\n"
        "  E2E_DBAAS_API: http://dbaas.sample.test:8080\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.line, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (
            parameters, 3, "copied_dbaas_api",
            "Replace it with ${API_DBAAS_ADDRESS}, which contains **http://dbaas.sample.test:8080**.",
        ),
        (
            parameters, 4, "copied_dbaas_aggregator",
            "Replace it with ${DBAAS_AGGREGATOR_ADDRESS}, which contains **https://dbaas-aggregator.sample.test**.",
        ),
        (
            parameters, 8, "gateway",
            "Replace it with ${API_DBAAS_ADDRESS}/health.",
        ),
    }


def test_missing_dbaas_section_keeps_a_copied_address_silent(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "cloud:\n"
        "  CLOUD_PUBLIC_HOST: sample.test\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_dbaas_api: http://dbaas.sample.test:8080\n",
        encoding="utf-8",
    )

    found = [
        (item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [
        (
            "copied_dbaas_api",
            "Replace it with http://dbaas.${CLOUD_PUBLIC_HOST}:8080.",
        ),
    ]


def test_namespace_parameter_set_uses_its_own_dbaas_address_key(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n"
        "    edge:\n"
        "    - lab01-edge\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "dbaas:\n"
        "  API_DBAAS_ADDRESS: http://dbaas.sample.test:8080\n",
        encoding="utf-8",
    )
    cloud = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    cloud.parent.mkdir()
    cloud.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_dbaas_api: http://dbaas.sample.test:8080\n",
        encoding="utf-8",
    )
    edge = env / "Inventory" / "parameters" / "lab01-edge.yml"
    edge.write_text(
        "name: lab01-edge\n"
        "parameters:\n"
        "  API_DBAAS_ADDRESS: http://dbaas.edge.sample.test:8080\n"
        "  copied_dbaas_api: http://dbaas.edge.sample.test:8080\n"
        "  cluster_dbaas: http://dbaas.sample.test:8080\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.line, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (
            cloud, 3, "copied_dbaas_api",
            "Replace it with ${API_DBAAS_ADDRESS}, which contains **http://dbaas.sample.test:8080**.",
        ),
        (
            edge, 4, "copied_dbaas_api",
            "Replace it with ${API_DBAAS_ADDRESS}, which contains **http://dbaas.edge.sample.test:8080**.",
        ),
        (
            edge, 5, "cluster_dbaas",
            "Replace it with http://dbaas.${CLOUD_PUBLIC_HOST}:8080.",
        ),
    }


def test_shared_parameter_set_keeps_a_dbaas_address_valid_for_both_clusters(tmp_path):
    for cluster, name, address in (
        ("sample-alpha", "lab01", "http://dbaas.alpha.sample.test:8080"),
        ("sample-beta", "ci01", "http://dbaas.beta.sample.test:8080"),
    ):
        inventory = tmp_path / "environments" / cluster / name / "Inventory"
        inventory.mkdir(parents=True)
        (inventory / "env_definition.yml").write_text(
            "inventory:\n"
            f"  environmentName: {name}\n"
            "  cloudPassport: passport\n"
            "envTemplate:\n"
            "  name: composite\n"
            "  envSpecificParamsets:\n"
            "    cloud:\n"
            "    - sample-copied-dbaas\n"
            f"    - {name}-cloud\n",
            encoding="utf-8",
        )
        passport = inventory.parent.parent / "cloud-passport" / "passport.yml"
        passport.parent.mkdir(parents=True)
        passport.write_text(
            "dbaas:\n"
            f"  API_DBAAS_ADDRESS: {address}\n",
            encoding="utf-8",
        )
        local = inventory / "parameters" / f"{name}-cloud.yml"
        local.parent.mkdir()
        local.write_text(
            f"name: {name}-cloud\n"
            "parameters:\n"
            f"  copied_dbaas_api: {address}\n",
            encoding="utf-8",
        )
    shared = tmp_path / "environments" / "parameters" / "sample-copied-dbaas.yml"
    shared.parent.mkdir(parents=True)
    shared.write_text(
        "name: sample-copied-dbaas\n"
        "parameters:\n"
        "  SITE_DBAAS_API: http://dbaas.alpha.sample.test:8080\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.key)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (
            tmp_path / "environments" / "sample-alpha" / "lab01" / "Inventory" / "parameters" / "lab01-cloud.yml",
            "copied_dbaas_api",
        ),
        (
            tmp_path / "environments" / "sample-beta" / "ci01" / "Inventory" / "parameters" / "ci01-cloud.yml",
            "copied_dbaas_api",
        ),
    }


def test_same_dbaas_address_key_stays_silent_when_the_value_differs(tmp_path):
    for name, copied in (
        ("lab01", "http://dbaas.sample.test:8080"),
        ("lab02", "http://dbaas.other.test:8080"),
    ):
        inventory = tmp_path / "environments" / "lab-cluster" / name / "Inventory"
        inventory.mkdir(parents=True)
        (inventory / "env_definition.yml").write_text(
            "inventory:\n"
            f"  environmentName: {name}\n"
            "  cloudPassport: passport\n"
            "envTemplate:\n"
            "  name: composite\n"
            "  envSpecificParamsets:\n"
            "    cloud:\n"
            f"    - {name}-cloud\n",
            encoding="utf-8",
        )
        parameters = inventory / "parameters" / f"{name}-cloud.yml"
        parameters.parent.mkdir()
        parameters.write_text(
            f"name: {name}-cloud\n"
            "parameters:\n"
            f"  ODB_DBAAS_API: {copied}\n",
            encoding="utf-8",
        )
    passport = tmp_path / "environments" / "lab-cluster" / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "dbaas:\n"
        "  API_DBAAS_ADDRESS: http://dbaas.sample.test:8080\n",
        encoding="utf-8",
    )

    found = [
        (item.path.name, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [
        (
            "lab01-cloud.yml",
            "ODB_DBAAS_API",
            "Replace it with ${API_DBAAS_ADDRESS}, which contains **http://dbaas.sample.test:8080**.",
        ),
    ]


def test_copied_dbaas_api_wins_when_the_aggregator_address_matches(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "dbaas:\n"
        "  API_DBAAS_ADDRESS: http://dbaas.sample.test:8080\n"
        "  DBAAS_AGGREGATOR_ADDRESS: http://dbaas.sample.test:8080\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_dbaas: http://dbaas.sample.test:8080\n",
        encoding="utf-8",
    )

    found = [
        (item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [
        (
            "copied_dbaas",
            "Replace it with ${API_DBAAS_ADDRESS}, which contains **http://dbaas.sample.test:8080**.",
        ),
    ]


def test_missing_passport_does_not_flag_a_dbaas_address(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_dbaas_api: http://dbaas.sample.test:8080\n",
        encoding="utf-8",
    )

    result = run_check(tmp_path, rules=("TPL-11",))

    assert result.execution_errors == []
    assert [
        (item.key, item.hint)
        for item in result.findings
    ] == [
        (
            "copied_dbaas_api",
            "Replace it with http://dbaas.${CLOUD_PUBLIC_HOST}:8080.",
        ),
    ]


def test_parameter_set_copies_the_service_address_macros(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n"
        "  envSpecificE2EParamsets:\n"
        "    cloud:\n"
        "    - lab01-e2e\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "cloud:\n"
        "  CLOUD_API_HOST: api.sample.test\n"
        "  CLOUD_PUBLIC_HOST: sample.test\n"
        "maas:\n"
        "  MAAS_SERVICE_ADDRESS: https://maas.sample.test\n"
        "  MAAS_INTERNAL_ADDRESS: http://maas.internal.sample.test:8080\n"
        "vault:\n"
        "  VAULT_ADDR: http://vault.sample.test:8200\n"
        "consul:\n"
        "  CONSUL_ENABLED: true\n"
        "  CONSUL_URL: http://consul.sample.test:8500\n"
        "  CONSUL_PUBLIC_URL: https://consul.sample.test\n"
        "ingress:\n"
        "  COPIED_MAAS_INTERNAL: http://maas.internal.sample.test:8080\n"
        "  COPIED_MAAS_EXTERNAL: https://maas.sample.test\n"
        "  COPIED_VAULT: http://vault.sample.test:8200\n"
        "  COPIED_CONSUL: http://consul.sample.test:8500\n"
        "  COPIED_CONSUL_PUBLIC: https://consul.sample.test\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_maas_internal: http://maas.internal.sample.test:8080\n"
        "  copied_maas_external: https://maas.sample.test\n"
        "  copied_vault: http://vault.sample.test:8200\n"
        "  copied_consul: http://consul.sample.test:8500\n"
        "  copied_consul_public: https://consul.sample.test\n"
        "  MAAS_INTERNAL_ADDRESS: http://maas.internal.sample.test:8080\n"
        "  MAAS_EXTERNAL_ROUTE: https://maas.sample.test\n"
        "  MAAS_SERVICE_ADDRESS: https://maas.sample.test\n"
        "  VAULT_ADDR: http://vault.sample.test:8200\n"
        "  PUBLIC_VAULT_URL: http://vault.sample.test:8200\n"
        "  CONSUL_URL: http://consul.sample.test:8500\n"
        "  CONSUL_PUBLIC_URL: https://consul.sample.test\n"
        "  noted: ${VAULT_ADDR}\n"
        "  gateway: http://vault.sample.test:8200/health\n"
        "  other_vault: http://vault.other.test:8200\n",
        encoding="utf-8",
    )
    e2e = env / "Inventory" / "parameters" / "lab01-e2e.yml"
    e2e.write_text(
        "name: lab01-e2e\n"
        "parameters:\n"
        "  E2E_VAULT: http://vault.sample.test:8200\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.line, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (
            parameters, 3, "copied_maas_internal",
            "Replace it with ${MAAS_INTERNAL_ADDRESS}, which contains **http://maas.internal.sample.test:8080**.",
        ),
        (
            parameters, 4, "copied_maas_external",
            "Replace it with ${MAAS_EXTERNAL_ROUTE}, which contains **https://maas.sample.test**.",
        ),
        (
            parameters, 5, "copied_vault",
            "Replace it with ${VAULT_ADDR}, which contains **http://vault.sample.test:8200**.",
        ),
        (
            parameters, 6, "copied_consul",
            "Replace it with ${CONSUL_URL}, which contains **http://consul.sample.test:8500**.",
        ),
        (
            parameters, 7, "copied_consul_public",
            "Replace it with ${CONSUL_PUBLIC_URL}, which contains **https://consul.sample.test**.",
        ),
        (
            parameters, 16, "gateway",
            "Replace it with ${VAULT_ADDR}/health.",
        ),
    }


def test_disabled_service_keeps_a_copied_address_silent(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "cloud:\n"
        "  CLOUD_PUBLIC_HOST: sample.test\n"
        "vault:\n"
        "  VAULT_ADDR: \"\"\n"
        "consul:\n"
        "  CONSUL_ENABLED: false\n"
        "  CONSUL_URL: http://consul.sample.test:8500\n"
        "  CONSUL_PUBLIC_URL: https://consul.sample.test\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_maas_internal: http://maas.internal.sample.test:8080\n"
        "  copied_vault: http://vault.sample.test:8200\n"
        "  copied_consul: http://consul.sample.test:8500\n",
        encoding="utf-8",
    )

    found = {
        (item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (
            "copied_maas_internal",
            "Replace it with http://maas.internal.${CLOUD_PUBLIC_HOST}:8080.",
        ),
        (
            "copied_vault",
            "Replace it with http://vault.${CLOUD_PUBLIC_HOST}:8200.",
        ),
        (
            "copied_consul",
            "Replace it with http://consul.${CLOUD_PUBLIC_HOST}:8500.",
        ),
    }


def test_namespace_parameter_set_uses_its_own_vault_address_key(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n"
        "    edge:\n"
        "    - lab01-edge\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "vault:\n"
        "  VAULT_ADDR: http://vault.sample.test:8200\n",
        encoding="utf-8",
    )
    cloud = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    cloud.parent.mkdir()
    cloud.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_vault: http://vault.sample.test:8200\n",
        encoding="utf-8",
    )
    edge = env / "Inventory" / "parameters" / "lab01-edge.yml"
    edge.write_text(
        "name: lab01-edge\n"
        "parameters:\n"
        "  VAULT_ADDR: http://vault.edge.sample.test:8200\n"
        "  copied_vault: http://vault.edge.sample.test:8200\n"
        "  cluster_vault: http://vault.sample.test:8200\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.line, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (
            cloud, 3, "copied_vault",
            "Replace it with ${VAULT_ADDR}, which contains **http://vault.sample.test:8200**.",
        ),
        (
            edge, 4, "copied_vault",
            "Replace it with ${VAULT_ADDR}, which contains **http://vault.edge.sample.test:8200**.",
        ),
        (
            edge, 5, "cluster_vault",
            "Replace it with ${PUBLIC_VAULT_URL}, which contains **http://vault.sample.test:8200**.",
        ),
    }


def test_enabled_maas_keeps_the_passport_address_when_a_parameter_set_redefines_it(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n"
        "    edge:\n"
        "    - lab01-edge\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "maas:\n"
        "  MAAS_INTERNAL_ADDRESS: http://maas.internal.sample.test:8080\n"
        "  MAAS_SERVICE_ADDRESS: https://maas.sample.test\n",
        encoding="utf-8",
    )
    cloud = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    cloud.parent.mkdir()
    cloud.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_maas_internal: http://maas.internal.sample.test:8080\n",
        encoding="utf-8",
    )
    edge = env / "Inventory" / "parameters" / "lab01-edge.yml"
    edge.write_text(
        "name: lab01-edge\n"
        "parameters:\n"
        "  MAAS_INTERNAL_ADDRESS: http://maas.edge.sample.test:8080\n"
        "  copied_maas_internal: http://maas.edge.sample.test:8080\n"
        "  cluster_maas: http://maas.internal.sample.test:8080\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.line, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (
            cloud, 3, "copied_maas_internal",
            "Replace it with ${MAAS_INTERNAL_ADDRESS}, which contains **http://maas.internal.sample.test:8080**.",
        ),
        (
            edge, 5, "cluster_maas",
            "Replace it with ${MAAS_INTERNAL_ADDRESS}, which contains **http://maas.internal.sample.test:8080**.",
        ),
    }


def test_namespace_public_vault_url_overrides_the_vault_address(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n"
        "    edge:\n"
        "    - lab01-edge\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "vault:\n"
        "  VAULT_ADDR: http://vault.sample.test:8200\n",
        encoding="utf-8",
    )
    cloud = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    cloud.parent.mkdir()
    cloud.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_public_vault: http://vault.sample.test:8200\n",
        encoding="utf-8",
    )
    edge = env / "Inventory" / "parameters" / "lab01-edge.yml"
    edge.write_text(
        "name: lab01-edge\n"
        "parameters:\n"
        "  PUBLIC_VAULT_URL: https://vault.edge.sample.test\n"
        "  copied_public_vault: https://vault.edge.sample.test\n"
        "  cluster_vault: http://vault.sample.test:8200\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.line, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (
            cloud, 3, "copied_public_vault",
            "Replace it with ${VAULT_ADDR}, which contains **http://vault.sample.test:8200**.",
        ),
        (
            edge, 4, "copied_public_vault",
            "Replace it with ${PUBLIC_VAULT_URL}, which contains **https://vault.edge.sample.test**.",
        ),
        (
            edge, 5, "cluster_vault",
            "Replace it with ${VAULT_ADDR}, which contains **http://vault.sample.test:8200**.",
        ),
    }


def test_shared_parameter_set_keeps_a_service_address_valid_for_both_clusters(tmp_path):
    for cluster, name, address in (
        ("sample-alpha", "lab01", "http://vault.alpha.sample.test:8200"),
        ("sample-beta", "ci01", "http://vault.beta.sample.test:8200"),
    ):
        inventory = tmp_path / "environments" / cluster / name / "Inventory"
        inventory.mkdir(parents=True)
        (inventory / "env_definition.yml").write_text(
            "inventory:\n"
            f"  environmentName: {name}\n"
            "  cloudPassport: passport\n"
            "envTemplate:\n"
            "  name: composite\n"
            "  envSpecificParamsets:\n"
            "    cloud:\n"
            "    - sample-copied-vault\n"
            f"    - {name}-cloud\n",
            encoding="utf-8",
        )
        passport = inventory.parent.parent / "cloud-passport" / "passport.yml"
        passport.parent.mkdir(parents=True)
        passport.write_text(
            "vault:\n"
            f"  VAULT_ADDR: {address}\n",
            encoding="utf-8",
        )
        local = inventory / "parameters" / f"{name}-cloud.yml"
        local.parent.mkdir()
        local.write_text(
            f"name: {name}-cloud\n"
            "parameters:\n"
            f"  copied_vault: {address}\n",
            encoding="utf-8",
        )
    shared = tmp_path / "environments" / "parameters" / "sample-copied-vault.yml"
    shared.parent.mkdir(parents=True)
    shared.write_text(
        "name: sample-copied-vault\n"
        "parameters:\n"
        "  SITE_VAULT: http://vault.alpha.sample.test:8200\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.key)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (
            tmp_path / "environments" / "sample-alpha" / "lab01" / "Inventory" / "parameters" / "lab01-cloud.yml",
            "copied_vault",
        ),
        (
            tmp_path / "environments" / "sample-beta" / "ci01" / "Inventory" / "parameters" / "ci01-cloud.yml",
            "copied_vault",
        ),
    }


def test_same_service_address_key_stays_silent_when_the_value_differs(tmp_path):
    for name, copied in (
        ("lab01", "http://consul.sample.test:8500"),
        ("lab02", "http://consul.other.test:8500"),
    ):
        inventory = tmp_path / "environments" / "lab-cluster" / name / "Inventory"
        inventory.mkdir(parents=True)
        (inventory / "env_definition.yml").write_text(
            "inventory:\n"
            f"  environmentName: {name}\n"
            "  cloudPassport: passport\n"
            "envTemplate:\n"
            "  name: composite\n"
            "  envSpecificParamsets:\n"
            "    cloud:\n"
            f"    - {name}-cloud\n",
            encoding="utf-8",
        )
        parameters = inventory / "parameters" / f"{name}-cloud.yml"
        parameters.parent.mkdir()
        parameters.write_text(
            f"name: {name}-cloud\n"
            "parameters:\n"
            f"  ODB_CONSUL_URL: {copied}\n",
            encoding="utf-8",
        )
    passport = tmp_path / "environments" / "lab-cluster" / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "consul:\n"
        "  CONSUL_ENABLED: true\n"
        "  CONSUL_URL: http://consul.sample.test:8500\n",
        encoding="utf-8",
    )

    found = [
        (item.path.name, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [
        (
            "lab01-cloud.yml",
            "ODB_CONSUL_URL",
            "Replace it with ${CONSUL_URL}, which contains **http://consul.sample.test:8500**.",
        ),
    ]


def test_copied_vault_address_wins_when_the_public_url_matches(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "vault:\n"
        "  VAULT_ADDR: http://vault.sample.test:8200\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_vault: http://vault.sample.test:8200\n",
        encoding="utf-8",
    )

    found = [
        (item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [
        (
            "copied_vault",
            "Replace it with ${VAULT_ADDR}, which contains **http://vault.sample.test:8200**.",
        ),
    ]


def test_missing_passport_does_not_flag_a_service_address(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_vault: http://vault.sample.test:8200\n",
        encoding="utf-8",
    )

    result = run_check(tmp_path, rules=("TPL-11",))

    assert result.execution_errors == []
    assert [
        (item.key, item.hint)
        for item in result.findings
    ] == [
        (
            "copied_vault",
            "Replace it with http://vault.${CLOUD_PUBLIC_HOST}:8200.",
        ),
    ]


def test_placeholder_cluster_port_does_not_stop_the_check(tmp_path):
    broken = _instance(tmp_path, name="example")
    (broken / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: example\n"
        "  clusterUrl: \"https://<cluster_fqdn>:<port>\"\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - example-cloud\n",
        encoding="utf-8",
    )
    broken_parameters = broken / "Inventory" / "parameters" / "example-cloud.yml"
    broken_parameters.parent.mkdir()
    broken_parameters.write_text(
        "name: example-cloud\n"
        "parameters:\n"
        "  copied_host: sample.test\n",
        encoding="utf-8",
    )
    valid = _instance(tmp_path, name="lab01")
    (valid / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n",
        encoding="utf-8",
    )
    parameters = valid / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  copied_host: sample.test\n",
        encoding="utf-8",
    )

    result = run_check(tmp_path, rules=("TPL-11",))

    assert result.execution_errors == []
    assert [
        (item.path, item.key, item.hint)
        for item in result.findings
    ] == [
        (
            parameters,
            "copied_host",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **sample.test**.",
        ),
    ]


def test_public_host_inside_a_url_suggests_the_macro_in_place(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.sample.test:6443\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "cloud:\n"
        "  CLOUD_PUBLIC_HOST: apps.sample.test\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  CLOUD_PUBLIC_HOST: apps.sample.test\n"
        "  DCL_CONFIG_ARGOCD_URL: \"https://argocd-server.apps.sample.test\"\n"
        "  neighbor_url: \"https://argocd-server.apps.other.test\"\n"
        "  noted: \"https://argocd-server.${CLOUD_PUBLIC_HOST}\"\n"
        "  sibling: \"https://dbaas.sample.test\"\n"
        "  continued: \"https://argocd-server.apps.sample.test.example\"\n",
        encoding="utf-8",
    )

    found = [
        (item.key, item.hint, item.message)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [
        (
            "DCL_CONFIG_ARGOCD_URL",
            "Replace it with https://argocd-server.${CLOUD_PUBLIC_HOST}.",
            "**DCL_CONFIG_ARGOCD_URL** contains the cluster public host.\n\n"
            "Value: **https://argocd-server.apps.sample.test**",
        ),
        (
            "neighbor_url",
            "Replace it with ${CLOUD_PROTOCOL}://argocd-server.apps.other.test.",
            "**neighbor_url** contains the cluster protocol.\n\n"
            "Value: **https://argocd-server.apps.other.test**",
        ),
        (
            "sibling",
            "Replace it with ${CLOUD_PROTOCOL}://dbaas.sample.test.",
            "**sibling** contains the cluster protocol.\n\n"
            "Value: **https://dbaas.sample.test**",
        ),
        (
            "continued",
            "Replace it with ${CLOUD_PROTOCOL}://argocd-server.apps.sample.test.example.",
            "**continued** contains the cluster protocol.\n\n"
            "Value: **https://argocd-server.apps.sample.test.example**",
        ),
    ]


def test_api_host_inside_a_url_suggests_the_macro_in_place(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.apps.sample.test:6443\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "cloud:\n"
        "  CLOUD_API_HOST: api.apps.sample.test\n"
        "  CLOUD_PUBLIC_HOST: apps.sample.test\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  api_url: \"https://api.apps.sample.test/ready\"\n"
        "  neighbor_api: \"https://api.apps.other.test/ready\"\n",
        encoding="utf-8",
    )

    found = [
        (item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [
        ("api_url", "Replace it with https://${CLOUD_API_HOST}/ready."),
        ("neighbor_api", "Replace it with ${CLOUD_PROTOCOL}://api.apps.other.test/ready."),
    ]


def test_private_host_inside_a_url_suggests_the_macro_in_place(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.apps.sample.test:6443\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "cloud:\n"
        "  CLOUD_PUBLIC_HOST: apps.sample.test\n"
        "  CLOUD_PRIVATE_HOST: private.apps.sample.test\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  private_url: \"https://private.apps.sample.test/ready\"\n",
        encoding="utf-8",
    )

    found = [
        (item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [
        ("private_url", "Replace it with https://${CLOUD_PRIVATE_HOST}/ready."),
    ]


def test_protocol_inside_a_url_suggests_the_macro_in_place(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.apps.sample.test:6443\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "cloud:\n"
        "  CLOUD_PUBLIC_HOST: apps.sample.test\n"
        "  CLOUD_PROTOCOL: https\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  status_url: \"https://status.other.test/health\"\n"
        "  plain_http: \"http://status.other.test/health\"\n"
        "  upper_protocol: \"HTTPS://status.other.test/health\"\n",
        encoding="utf-8",
    )

    found = [
        (item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [
        ("status_url", "Replace it with ${CLOUD_PROTOCOL}://status.other.test/health."),
    ]


def test_service_address_inside_a_longer_url_suggests_the_macro_in_place(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "  clusterUrl: https://api.apps.sample.test:6443\n"
        "  cloudPassport: passport\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        "    - lab01-cloud\n",
        encoding="utf-8",
    )
    passport = env.parent / "cloud-passport" / "passport.yml"
    passport.parent.mkdir(parents=True)
    passport.write_text(
        "cloud:\n"
        "  CLOUD_PUBLIC_HOST: apps.sample.test\n"
        "dbaas:\n"
        "  API_DBAAS_ADDRESS: http://dbaas.apps.sample.test:8080\n"
        "  DBAAS_AGGREGATOR_ADDRESS: https://dbaas-aggregator.apps.sample.test\n"
        "maas:\n"
        "  MAAS_INTERNAL_ADDRESS: http://maas.internal.apps.sample.test:8080\n"
        "  MAAS_SERVICE_ADDRESS: https://maas.apps.sample.test\n"
        "vault:\n"
        "  VAULT_ADDR: http://vault.apps.sample.test:8200\n"
        "consul:\n"
        "  CONSUL_ENABLED: true\n"
        "  CONSUL_URL: http://consul.apps.sample.test:8500\n"
        "  CONSUL_PUBLIC_URL: https://consul.apps.sample.test\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  dbaas_health: \"http://dbaas.apps.sample.test:8080/health\"\n"
        "  aggregator_health: \"https://dbaas-aggregator.apps.sample.test/health\"\n"
        "  maas_health: \"http://maas.internal.apps.sample.test:8080/health\"\n"
        "  maas_public: \"https://maas.apps.sample.test/health\"\n"
        "  vault_health: \"http://vault.apps.sample.test:8200/health\"\n"
        "  public_vault: \"http://vault.apps.sample.test:8200/ui\"\n"
        "  consul_health: \"http://consul.apps.sample.test:8500/health\"\n"
        "  consul_public: \"https://consul.apps.sample.test/ui\"\n"
        "  neighbor_vault: \"http://vault.apps.other.test:8200/health\"\n",
        encoding="utf-8",
    )

    found = {
        (item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        ("dbaas_health", "Replace it with ${API_DBAAS_ADDRESS}/health."),
        ("aggregator_health", "Replace it with ${DBAAS_AGGREGATOR_ADDRESS}/health."),
        ("maas_health", "Replace it with ${MAAS_INTERNAL_ADDRESS}/health."),
        ("maas_public", "Replace it with ${MAAS_EXTERNAL_ROUTE}/health."),
        ("vault_health", "Replace it with ${VAULT_ADDR}/health."),
        ("public_vault", "Replace it with ${VAULT_ADDR}/ui."),
        ("consul_health", "Replace it with ${CONSUL_URL}/health."),
        ("consul_public", "Replace it with ${CONSUL_PUBLIC_URL}/ui."),
    }


def _bind_deploy(env, paramset_name):
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        f"  environmentName: {env.name}\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificParamsets:\n"
        "    cloud:\n"
        f"    - {paramset_name}\n",
        encoding="utf-8",
    )


def test_instance_yaml_environment_name_asks_to_rename_the_file_to_j2(tmp_path):
    env = _instance(tmp_path, name="lab01")
    _bind_deploy(env, "lab01-cloud")
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  DEPLOYMENT_ENV: lab01\n"
        "  SITE_LABEL: lab01\n"
        "  DERIVED_NAME: lab01-core\n"
        "  OTHER_ENV: lab02\n",
        encoding="utf-8",
    )

    found = {
        (item.key, item.hint, item.scope)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (
            "DEPLOYMENT_ENV",
            "Rename the file to .yml.j2 and replace it with {{ current_env.name }}.",
            "instance",
        ),
        (
            "SITE_LABEL",
            "Rename the file to .yml.j2 and replace it with {{ current_env.name }}.",
            "instance",
        ),
    }


def test_instance_yaml_environment_name_keeps_the_yaml_suffix_in_the_hint(tmp_path):
    env = _instance(tmp_path, name="lab01")
    _bind_deploy(env, "lab01-cloud")
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yaml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  ENVIRONMENT_NAME: lab01\n",
        encoding="utf-8",
    )

    findings = run_check(tmp_path, rules=("TPL-11",)).findings

    assert [(item.key, item.hint) for item in findings] == [
        (
            "ENVIRONMENT_NAME",
            "Rename the file to .yaml.j2 and replace it with {{ current_env.name }}.",
        ),
    ]


def test_instance_j2_environment_name_hints_the_jinja_macro(tmp_path):
    env = _instance(tmp_path, name="lab01")
    _bind_deploy(env, "lab01-cloud")
    parameters = env / "Inventory" / "parameters" / "lab01-cloud.yml.j2"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-cloud\n"
        "parameters:\n"
        "  DEPLOYMENT_ENV: lab01\n"
        '  READY_NAME: "{{ current_env.name }}"\n',
        encoding="utf-8",
    )

    findings = run_check(tmp_path, rules=("TPL-11",)).findings

    assert [(item.path.name, item.key, item.hint) for item in findings] == [
        ("lab01-cloud.yml.j2", "DEPLOYMENT_ENV", "Replace it with {{ current_env.name }}."),
    ]


def test_shared_parameter_set_keeps_an_environment_name_valid_for_both_envs(tmp_path):
    alpha = tmp_path / "environments" / "sample-alpha" / "lab01"
    beta = tmp_path / "environments" / "sample-beta" / "ci01"
    for env, name in ((alpha, "lab01"), (beta, "ci01")):
        inventory = env / "Inventory"
        inventory.mkdir(parents=True)
        (inventory / "env_definition.yml").write_text(
            "inventory:\n"
            f"  environmentName: {name}\n"
            "envTemplate:\n"
            "  name: composite\n"
            "  envSpecificParamsets:\n"
            "    cloud:\n"
            "    - shared-name\n",
            encoding="utf-8",
        )
    shared = tmp_path / "environments" / "parameters" / "shared-name.yml"
    shared.parent.mkdir(parents=True)
    shared.write_text(
        "name: shared-name\n"
        "parameters:\n"
        "  DEPLOYMENT_ENV: lab01\n",
        encoding="utf-8",
    )

    assert run_check(tmp_path, rules=("TPL-11",)).findings == []


def test_e2e_parameter_set_environment_name_stays_silent(tmp_path):
    env = _instance(tmp_path, name="lab01")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: lab01\n"
        "envTemplate:\n"
        "  name: composite\n"
        "  envSpecificE2EParamsets:\n"
        "    cloud:\n"
        "    - lab01-e2e\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters" / "lab01-e2e.yml"
    parameters.parent.mkdir()
    parameters.write_text(
        "name: lab01-e2e\n"
        "parameters:\n"
        "  DEPLOYMENT_ENV: lab01\n",
        encoding="utf-8",
    )

    assert run_check(tmp_path, rules=("TPL-11",)).findings == []
