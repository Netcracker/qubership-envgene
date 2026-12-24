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


def test_remaining_current_env_scalars_match_only_their_slots(tmp_path):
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
        (8, "CLOUD_API_PORT", "Replace it with ${CLOUD_API_PORT}."),
        (9, "API_DBAAS_ADDRESS", "Replace it with ${API_DBAAS_ADDRESS}."),
        (11, "DBAAS_AGGREGATOR_ADDRESS", "Replace it with ${DBAAS_AGGREGATOR_ADDRESS}."),
        (12, "MAAS_INTERNAL_ADDRESS", "Replace it with ${MAAS_INTERNAL_ADDRESS}."),
        (13, "MAAS_EXTERNAL_ROUTE", "Replace it with ${MAAS_EXTERNAL_ROUTE}."),
        (14, "VAULT_ADDR", "Replace it with ${VAULT_ADDR}."),
        (15, "PUBLIC_VAULT_URL", "Replace it with ${PUBLIC_VAULT_URL}."),
        (16, "CONSUL_URL", "Replace it with ${CONSUL_URL}."),
        (17, "CONSUL_PUBLIC_URL", "Replace it with ${CONSUL_PUBLIC_URL}."),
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


def test_repeated_environment_name_points_at_the_parameter(tmp_path):
    env = _instance(tmp_path)
    cloud = env / "cloud.yml"
    cloud.write_text(
        "name: sample-cloud\n"
        "deployParameters:\n"
        "  environmentName: env01\n"
        "  DEPLOYMENT_ENV: env01\n"
        "  ENVIRONMENT_NAME: env01\n"
        "e2eParameters:\n"
        "  DEPLOYMENT_ENV: env01\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters"
    parameters.mkdir()
    (parameters / "local.yml").write_text(
        "deployParameters:\n  environmentName: env01\n  DEPLOYMENT_ENV: env01\n",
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
        (item.path, item.line, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (cloud, 4, "DEPLOYMENT_ENV", "Replace it with ${environmentName}."),
        (cloud, 5, "ENVIRONMENT_NAME", "Replace it with ${environmentName}."),
        (application, 4, "DEPLOYMENT_ENV", "Replace it with ${ENVIRONMENT_NAME}."),
    }


def test_public_host_literal_points_at_the_calculator_macro(tmp_path):
    env = _instance(tmp_path)
    cloud = env / "cloud.yml"
    cloud.write_text(
        "name: sample-cloud\n"
        "publicUrl: sample.test\n"
        "apiUrl: api.sample.test\n"
        "deployParameters:\n"
        "  public_cluster_host: sample.test\n"
        "  CLOUD_PUBLIC_HOST: sample.test\n"
        "  noted: ${CLOUD_PUBLIC_HOST}\n"
        "  gateway: https://sample.test\n"
        "  other_host: apps.sample.test\n"
        "e2eParameters:\n"
        "  public_cluster_host: sample.test\n"
        "technicalConfigurationParameters:\n"
        "  public_cluster_host: sample.test\n",
        encoding="utf-8",
    )
    application = env / "Namespaces" / "sample-ns" / "Applications" / "sample-app.yml"
    application.parent.mkdir(parents=True)
    application.write_text(
        "deployParameters:\n"
        "  endpoint: sample.test\n",
        encoding="utf-8",
    )
    parameters = env / "Inventory" / "parameters"
    parameters.mkdir()
    (parameters / "local.yml").write_text(
        "deployParameters:\n  public_cluster_host: sample.test\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.line, item.key, item.scope, item.hint, item.message)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    message = "**{key}** repeats the cluster public host.\n\nValue: **sample.test**"
    assert found == {
        (
            cloud, 5, "public_cluster_host", "instance",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **sample.test**.",
            message.format(key="public_cluster_host"),
        ),
        (
            application, 2, "endpoint", "instance",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **sample.test**.",
            message.format(key="endpoint"),
        ),
    }


def test_public_host_follows_the_cluster_until_cloud_sets_public_url(tmp_path):
    env = _instance(tmp_path, name="sample-env")
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: sample-env\n"
        "  clusterUrl: https://api.sample.test:9443\n"
        "  cloudPassport: lab-passport\n",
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
    namespace = env / "Namespaces" / "sample-ns" / "namespace.yml"
    namespace.parent.mkdir(parents=True)
    namespace.write_text(
        "deployParameters:\n"
        "  public_cluster_host: sample.test\n"
        "  passport_copy: apps.sample.test\n",
        encoding="utf-8",
    )

    derived = run_check(tmp_path, rules=("TPL-11",)).findings
    assert [(item.path, item.line, item.key, item.hint) for item in derived] == [
        (
            namespace, 2, "public_cluster_host",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **sample.test**.",
        ),
    ]

    (env / "cloud.yml").write_text(
        "name: sample-cloud\n"
        "deployParameters:\n"
        "  public_cluster_host: sample.test\n",
        encoding="utf-8",
    )
    assert run_check(tmp_path, rules=("TPL-11",)).findings == []

    (env / "cloud.yml").write_text(
        "name: sample-cloud\n"
        "publicUrl: apps.sample.test\n"
        "deployParameters:\n"
        "  public_cluster_host: sample.test\n"
        "  endpoint: apps.sample.test\n",
        encoding="utf-8",
    )
    cloud = env / "cloud.yml"
    overridden = run_check(tmp_path, rules=("TPL-11",)).findings
    assert [(item.path, item.line, item.key, item.hint) for item in overridden] == [
        (
            namespace, 3, "passport_copy",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **apps.sample.test**.",
        ),
        (
            cloud, 5, "endpoint",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **apps.sample.test**.",
        ),
    ]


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
        (passport, 6, "PUBLIC_CLUSTER_HOST"),
        (parameters, 3, "copied_host"),
        (parameters, 8, "APP_PUBLIC_HOST"),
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


def test_shared_passport_still_flags_one_public_host(tmp_path):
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

    found = [
        (item.path, item.line, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [
        (
            passport,
            2,
            "PASSPORT_PUBLIC_HOST",
            "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **alpha.sample.test**.",
        ),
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


def test_parameter_set_repeats_the_environment_name_before_generation(tmp_path):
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

    found = [
        (item.path, item.line, item.key, item.hint)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    ]

    assert found == [
        (parameters, 4, "DEPLOYMENT_ENV", "Replace it with ${environmentName}."),
    ]


def test_repeated_environment_name_covers_each_calculator_map(tmp_path):
    env = _instance(tmp_path)
    tenant = env / "tenant.yml"
    tenant.write_text(
        "name: sample-tenant\n"
        "technicalConfigurationParameters:\n"
        "  environmentName: env01\n"
        "  DEPLOYMENT_ENV: env01\n",
        encoding="utf-8",
    )
    namespace = env / "Namespaces" / "sample-ns" / "namespace.yaml"
    namespace.parent.mkdir(parents=True)
    namespace.write_text(
        "name: sample-ns\n"
        "e2eParameters:\n"
        "  ENVIRONMENT_NAME: env01\n"
        "  DEPLOYMENT_ENV: env01\n",
        encoding="utf-8",
    )
    application = env / "Applications" / "sample-catalog.yml"
    application.parent.mkdir(parents=True)
    application.write_text(
        "name: sample-catalog\n"
        "globalE2EParameters:\n"
        "  environmentParameters:\n"
        "    environmentName: env01\n"
        "    ENVIRONMENT_NAME: env01\n"
        "    DEPLOYMENT_ENV: env01\n",
        encoding="utf-8",
    )

    found = {
        (item.path, item.line, item.key, item.hint, item.scope)
        for item in run_check(tmp_path, rules=("TPL-11",)).findings
    }

    assert found == {
        (tenant, 4, "DEPLOYMENT_ENV", "Replace it with ${environmentName}.", "instance"),
        (namespace, 4, "DEPLOYMENT_ENV", "Replace it with ${ENVIRONMENT_NAME}.", "instance"),
        (application, 5, "ENVIRONMENT_NAME", "Replace it with ${environmentName}.", "instance"),
        (application, 6, "DEPLOYMENT_ENV", "Replace it with ${environmentName}.", "instance"),
    }


def test_environment_name_reference_and_a_single_copy_stay_silent(tmp_path):
    env = _instance(tmp_path)
    (env / "namespace-ignored").mkdir()
    (env / "tenant.yml").write_text(
        "name: sample-tenant\n"
        "deployParameters:\n"
        "  environmentName: env01\n"
        "  DEPLOYMENT_ENV: ${environmentName}\n"
        "technicalConfigurationParameters:\n"
        "  DEPLOYMENT_ENV: other-name\n",
        encoding="utf-8",
    )

    assert run_check(tmp_path, rules=("TPL-11",)).findings == []


def _instance_without_template(tmp_path):
    instance = tmp_path / "instance"
    env = _instance(instance)
    (env / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n"
        "  environmentName: env01\n"
        "  clusterUrl: https://api.sample.test:6443\n",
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
        (4, "DEPLOYMENT_ENV", "Replace it with ${environmentName}.", "instance"),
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
    assert {item["fix_suggestion"] for item in payload} == {
        "Replace it with ${environmentName}.",
        "Replace it with ${CLOUD_PUBLIC_HOST}, which contains **sample.test**.",
    }
