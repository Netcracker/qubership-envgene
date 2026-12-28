import json
import tarfile
from pathlib import Path

import pytest
from click.testing import CliRunner

from envgene_linter.cli import main
from envgene_linter.engine import run_check
from envgene_linter.html_report import render_html
from envgene_linter.model import Action
from envgene_linter.report import render, render_json

SD = "version: '2.1'\ntype: solutionDeploy\napplications:\n  - version: '{version}'\n"


def _pair(repo):
    repo.env("cluster-a", "env-a", deploy={"cloud": ["service-deploy"]})
    repo.env("cluster-a", "env-b", deploy={"cloud": ["service-deploy"]})
    for env in ("env-a", "env-b"):
        repo.env_paramset("cluster-a", env, "service-deploy", {"LOG_LEVEL": "info"})


def _descriptor(repo, version: str) -> None:
    directory = repo.root / "environments/cluster-a/env-a/Inventory/solution-descriptor"
    directory.mkdir(parents=True)
    (directory / "sd.yaml").write_text(SD.format(version=version), encoding="utf-8")


def _definitions(repo) -> None:
    appdefs = repo.root / "environments/cluster-a/env-a/AppDefs"
    regdefs = repo.root / "environments/cluster-a/env-a/RegDefs"
    appdefs.mkdir(parents=True)
    regdefs.mkdir(parents=True)
    (appdefs / "sample-alpha.yml").write_text(
        "name: sample-alpha\nregistryName: github-maven\nartifactId: sample-alpha\n"
        "groupId: com.example\n",
        encoding="utf-8",
    )
    (regdefs / "github-maven.yml").write_text(
        "name: github-maven\nmavenConfig:\n"
        "  repositoryDomainName: https://maven.pkg.github.com\n"
        "  targetRelease: Netcracker/qubership-envgene\n",
        encoding="utf-8",
    )


def _assert_other_rules_finished(repo, result, detail: str):
    assert any(item.rule == "PLACE-1" for item in result.findings)
    assert result.execution_errors
    assert result.execution_errors[0].rule == "PLACE-13"
    assert detail in result.execution_errors[0].message
    assert "PLACE-13" not in result.not_applicable_rules
    assert not any(item.rule == "PLACE-13" for item in result.findings)
    page = render_html(
        result.findings,
        repo.root,
        not_applicable_rules=result.not_applicable_rules,
        skipped=result.skipped,
        execution_errors=result.execution_errors,
    )
    assert page.index("PLACE-13 did not finish") < page.index("Repository:")
    assert page.index("PLACE-13 did not finish") < page.index("PLACE-1:")
    assert "The other rules in this report were still checked." in page
    assert "<script" not in page
    data = json.loads(render_json(
        result.findings,
        repo.root,
        not_applicable_rules=result.not_applicable_rules,
        skipped_checks=result.skipped_checks,
        execution_errors=result.execution_errors,
    ))
    assert data[0]["rule_id"] == "PLACE-13"
    assert data[0]["rule_title"] == "PLACE-13 did not finish"
    assert data[0]["files"] == []
    assert detail in data[0]["issue"]
    assert any(item["rule_id"] == "PLACE-1" for item in data[1:])
    text = render(
        result.findings,
        not_applicable_rules=result.not_applicable_rules,
        execution_errors=result.execution_errors,
    )
    assert text.startswith("PLACE-13 did not finish\n")
    assert "\nPLACE-13\nDid not finish\n" in text
    assert "PLACE-1\n" in text


@pytest.mark.parametrize(
    ("exc", "detail"),
    [
        (SystemExit("PyYAML is required."), "PyYAML is required."),
        (ImportError("cannot import scripts.catalog"), "cannot import scripts.catalog"),
        (ModuleNotFoundError("No module named 'yaml'"), "No module named 'yaml'"),
        (OSError("No space left on device"), "No space left on device"),
        (RecursionError("maximum recursion depth exceeded"), "maximum recursion depth exceeded"),
        (RuntimeError("schema walk failed <tag>"), "schema walk failed <tag>"),
    ],
)
def test_catalog_build_errors_stay_in_the_report(repo, all_rules_enabled, monkeypatch, exc, detail):
    _pair(repo)
    _descriptor(repo, "sample-alpha:1.0.2")

    def fail(*_args, **_kwargs):
        raise exc

    monkeypatch.setattr("envgene_linter.helm_catalog._generate_catalogs", fail)
    result = run_check(repo.root)
    _assert_other_rules_finished(repo, result, detail)
    page = render_html(result.findings, repo.root, execution_errors=result.execution_errors)
    assert "<tag>" not in page


def test_unreadable_definition_directory_stays_in_the_report(repo, all_rules_enabled, monkeypatch):
    _pair(repo)
    _descriptor(repo, "sample-alpha:1.0.2")

    def denied(_root, name):
        raise PermissionError(13, "Permission denied", name)

    monkeypatch.setattr("envgene_linter.helm_catalog._definition_directory", denied)
    result = run_check(repo.root)
    _assert_other_rules_finished(repo, result, "Permission denied")


def test_catalog_temp_directory_failure_stays_in_the_report(repo, all_rules_enabled, monkeypatch):
    _pair(repo)
    _descriptor(repo, "sample-alpha:1.0.2")

    def denied(**_kwargs):
        raise OSError("Read-only file system")

    monkeypatch.setattr("envgene_linter.helm_catalog.tempfile.mkdtemp", denied)
    result = run_check(repo.root)
    _assert_other_rules_finished(repo, result, "Read-only file system")


def test_missing_appdef_stays_in_the_report(repo, all_rules_enabled):
    _pair(repo)
    _descriptor(repo, "sample-alpha:1.0.2")
    result = run_check(repo.root)
    _assert_other_rules_finished(repo, result, "AppDef")
    assert "CatalogError:" in result.execution_errors[0].message


def test_unsafe_application_name_stays_in_the_report(repo, all_rules_enabled):
    _pair(repo)
    _descriptor(repo, "../evil:1.0.2")
    result = run_check(repo.root)
    _assert_other_rules_finished(repo, result, "unsafe")


def test_truncated_chart_stays_in_the_report(repo, all_rules_enabled, monkeypatch):
    _pair(repo)
    _descriptor(repo, "sample-alpha:1.0.2")
    _definitions(repo)
    generator = _generator()

    def fake(_app_version, _app_def_path, output_dir):
        destination = Path(output_dir)
        destination.mkdir(parents=True, exist_ok=True)
        source = destination / "payload.json"
        source.write_text("{}", encoding="utf-8")
        archive = destination / "good.tgz"
        with tarfile.open(archive, "w:gz") as packed:
            packed.add(source, arcname="chart/values.schema.json")
        broken = destination / "chart.tgz"
        broken.write_bytes(archive.read_bytes()[: max(20, archive.stat().st_size // 2)])
        descriptor = destination / "dd.json"
        descriptor.write_text("{}", encoding="utf-8")
        return {}, str(descriptor), [str(broken)]

    monkeypatch.setattr(generator.app_ver_helper, "download_application_artifacts", fake)
    result = run_check(repo.root)
    _assert_other_rules_finished(repo, result, "EOFError")


def test_deep_schema_stays_in_the_report(repo, all_rules_enabled, monkeypatch):
    _pair(repo)
    _descriptor(repo, "sample-alpha:1.0.2")
    flatten_schema = _generator().flatten_schema

    def fail(*_args, **_kwargs):
        node: dict = {}
        cursor = node
        for _ in range(2000):
            child: dict = {}
            cursor["properties"] = {"n": child}
            cursor = child
        flatten_schema(node)

    monkeypatch.setattr("envgene_linter.helm_catalog._generate_catalogs", fail)
    result = run_check(repo.root)
    _assert_other_rules_finished(repo, result, "RecursionError")


def test_place13_check_error_keeps_other_rules(repo, all_rules_enabled, monkeypatch):
    _pair(repo)
    catalog = repo.root / "catalog"
    catalog.mkdir()

    def boom(*_args, **_kwargs):
        raise AttributeError("leaf has no provenance")

    monkeypatch.setattr("envgene_linter.engine.check_place13", boom)
    result = run_check(repo.root, helm_parameter_catalog=catalog)
    _assert_other_rules_finished(repo, result, "leaf has no provenance")


def test_keyboard_interrupt_still_stops_the_run(repo, all_rules_enabled, monkeypatch):
    _pair(repo)
    _descriptor(repo, "sample-alpha:1.0.2")

    def fail(*_args, **_kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr("envgene_linter.helm_catalog._generate_catalogs", fail)
    with pytest.raises(KeyboardInterrupt):
        run_check(repo.root)


def _application_parameters(repo, env: str, name: str, apps: dict[str, dict[str, str]]) -> None:
    directory = repo.root / "environments" / "cluster-a" / env / "Inventory" / "parameters"
    directory.mkdir(parents=True, exist_ok=True)
    lines = [f"name: {name}", "parameters: {}", "applications:"]
    for app, params in apps.items():
        lines.append(f"  - appName: {app}")
        lines.append("    parameters:")
        for key, value in params.items():
            lines.append(f"      {key}: {value}")
    (directory / f"{name}.yml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _solution_descriptor(repo, env: str, versions: list[str]) -> None:
    directory = repo.root / "environments" / "cluster-a" / env / "Inventory" / "solution-descriptor"
    directory.mkdir(parents=True, exist_ok=True)
    body = ["version: '2.1'", "type: solutionDeploy", "applications:"]
    body.extend(f"  - version: {version}" for version in versions)
    (directory / "sd.yaml").write_text("\n".join(body) + "\n", encoding="utf-8")


def _catalog_request(request, output_dir, *_args, **_kwargs):
    from envgene_linter.helmcat.generate_helm_parameter_catalog import CatalogError

    if request.name in {"sample-alpha", "sample-gamma"}:
        raise CatalogError(
            "Cannot download deployment artifacts for "
            f"{request.app_version}: json artifact is not found in release, staging, or snapshot repositories"
        )
    path = output_dir / f"{request.name}.yaml"
    path.write_text(
        f"application:\n  name: {request.name}\n  version: {request.version}\nsupportedParameters: []\n",
        encoding="utf-8",
    )
    return path, {"name": request.name, "version": request.version}


def test_download_failure_is_one_review_and_skips_that_application(repo, all_rules_enabled, monkeypatch):
    repo.env("cluster-a", "env-a", deploy={"cloud": ["datahub-deploy"]})
    _solution_descriptor(repo, "env-a", ["sample-alpha:1.0.2", "sample-beta:2.0.0"])
    _application_parameters(
        repo, "env-a", "datahub-deploy",
        {
            "sample-alpha": {"sparkOperator.jobNamespace": "spark-apps"},
            "sample-beta": {"kept.key": "value"},
        },
    )
    monkeypatch.setattr(
        "envgene_linter.helmcat.generate_helm_parameter_catalog._catalog_request",
        _catalog_request,
    )
    result = run_check(repo.root, rules=("PLACE-13",))
    download = [item for item in result.findings if item.key == "artifact-download"]

    assert result.execution_errors == []
    assert not any("cannot load" in note for note in result.skipped)
    assert len(download) == 1
    item = download[0]
    assert item.action is Action.REVIEW
    assert item.scope == "cluster-a/env-a"
    assert "for the following application:" in item.message
    assert "- sample-alpha:1.0.2" in item.message
    assert (
        "Parameters of this application were not compared with a Helm schema, "
        "except in env-specific-param.yml."
    ) in item.message
    assert item.hint == (
        "User Approval Required\n"
        "\n"
        "Proposed action: Report the artifact coordinate exactly as listed in this finding "
        "to the artifact repository owner as not downloadable. "
        "The version in the sd.yaml file stays unchanged.\n"
        "\n"
        "Outcome: Awaiting approval. No file changed."
    )
    assert item.path.name == "sd.yaml"
    assert not any(finding.key == "sparkOperator.jobNamespace" for finding in result.findings)
    assert not any("not in the Helm parameter catalog" in finding.message for finding in result.findings)
    kept = next(finding for finding in result.findings if finding.key == "kept.key")
    assert "No application accepts **kept.key**." in kept.message
    page = render_html(download, repo.root)
    assert "environments/cluster-a/env-a/Inventory/solution-descriptor/sd.yaml:1:1" in page


def test_download_failures_share_one_review(repo, all_rules_enabled, monkeypatch):
    repo.env("cluster-a", "env-a", deploy={"cloud": ["datahub-deploy"]})
    repo.env("cluster-a", "env-b", deploy={"cloud": ["gamma-deploy"]})
    _solution_descriptor(repo, "env-a", ["sample-alpha:1.0.2", "sample-beta:2.0.0"])
    _solution_descriptor(repo, "env-b", ["sample-gamma:3.0.0"])
    _application_parameters(
        repo, "env-a", "datahub-deploy",
        {"sample-alpha": {"sparkOperator.jobNamespace": "spark-apps"}},
    )
    _application_parameters(repo, "env-b", "gamma-deploy", {"sample-gamma": {"role": "later"}})
    monkeypatch.setattr(
        "envgene_linter.helmcat.generate_helm_parameter_catalog._catalog_request",
        _catalog_request,
    )
    result = run_check(repo.root, rules=("PLACE-13",))
    download = [item for item in result.findings if item.key == "artifact-download"]

    assert not any("cannot load" in note for note in result.skipped)
    assert len(download) == 1
    item = download[0]
    assert item.scope == "cluster-a/env-a, cluster-a/env-b"
    assert "for the following applications:" in item.message
    assert "- sample-alpha:1.0.2" in item.message
    assert "- sample-gamma:3.0.0" in item.message
    assert (
        "Parameters of these applications were not compared with a Helm schema, "
        "except in env-specific-param.yml."
    ) in item.message
    assert item.hint == (
        "User Approval Required\n"
        "\n"
        "Proposed action: Report the 2 artifact coordinates exactly as listed in this finding "
        "to the artifact repository owner as not downloadable. "
        "The versions in the 2 sd.yaml files stay unchanged.\n"
        "\n"
        "Outcome: Awaiting approval. No file changed."
    )
    assert len(item.file_locations()) == 2
    page = render_html(download, repo.root)
    assert "environments/cluster-a/env-a/Inventory/solution-descriptor/sd.yaml:1:1" in page
    assert "environments/cluster-a/env-b/Inventory/solution-descriptor/sd.yaml:1:1" in page
    assert not any(finding.key in {"sparkOperator.jobNamespace", "role"} for finding in result.findings)


def test_catalog_error_skips_parameters_for_that_application(repo, all_rules_enabled, monkeypatch):
    repo.env(
        "cluster-a", "env-a",
        deploy={"cloud": ["env-specific-param", "sample-alpha-env-specific", "service-deploy"]},
    )
    _solution_descriptor(repo, "env-a", ["sample-alpha:1.0.2", "sample-beta:2.0.0"])
    directory = repo.root / "environments/cluster-a/env-a/Inventory/parameters"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "env-specific-param.yml").write_text(
        "name: env-specific-param\n"
        "applications:\n"
        "  - appName: sample-alpha\n"
        "    parameters:\n"
        "      site.enabled: \"true\"\n"
        "      site.mode: active\n"
        "  - appName: sample-beta\n"
        "    parameters:\n"
        "      kept.key: value\n",
        encoding="utf-8",
    )
    (directory / "sample-alpha-env-specific.yml").write_text(
        "name: sample-alpha-env-specific\n"
        "applications:\n"
        "  - appName: sample-alpha\n"
        "    parameters:\n"
        "      queue.size: small\n",
        encoding="utf-8",
    )
    (directory / "service-deploy.yml").write_text(
        "name: service-deploy\n"
        "applications:\n"
        "  - appName: sample-alpha\n"
        "    parameters:\n"
        "      worker.size: small\n",
        encoding="utf-8",
    )

    def catalog_request(request, output_dir, *_args, **_kwargs):
        from envgene_linter.helmcat.generate_helm_parameter_catalog import CatalogError

        if request.name == "sample-alpha":
            raise CatalogError("Multiple values.schema.json files found for dependency sample-site")
        path = output_dir / f"{request.name}.yaml"
        path.write_text(
            f"application:\n  name: {request.name}\n  version: {request.version}\nsupportedParameters: []\n",
            encoding="utf-8",
        )
        return path, {"name": request.name, "version": request.version}

    monkeypatch.setattr(
        "envgene_linter.helmcat.generate_helm_parameter_catalog._catalog_request",
        catalog_request,
    )
    result = run_check(repo.root, rules=("PLACE-13",))

    assert result.execution_errors == []
    assert not any("cannot load" in note for note in result.skipped)
    charts = [item for item in result.findings if item.key == "helm-chart"]
    assert len(charts) == 1
    chart = charts[0]
    assert chart.action is Action.REVIEW
    assert chart.scope == "cluster-a/env-a"
    assert chart.path.name == "sd.yaml"
    assert "Could not read the Helm chart for the following application:" in chart.message
    assert "- sample-alpha:1.0.2: CatalogError: Multiple values.schema.json" in chart.message
    assert "dependency sample-site" in chart.message
    assert (
        "Parameters of this application were not compared with a Helm schema, "
        "except in env-specific-param.yml."
    ) in chart.message
    assert chart.hint == (
        "No Approval Required\n"
        "\n"
        "Action: Record `sample-alpha:1.0.2` as not schema-validated "
        "(`CatalogError`: multiple `values.schema.json` in dependency `sample-site`). "
        "The chart, sd.yaml, and parameter files are not touched.\n"
        "\n"
        "Outcome: Recorded. Parameters for this application stay compared only through "
        "env-specific-param.yml, as stated in the finding."
    )
    assert not any(item.key == "artifact-download" for item in result.findings)
    assert not any(finding.key == "worker.size" or "worker.size" in finding.message for finding in result.findings)
    assert not any(finding.key == "queue.size" or "queue.size" in finding.message for finding in result.findings)
    absent = [item for item in result.findings if item.key == "absent-catalog"]
    assert len(absent) == 1
    assert absent[0].path.name == "env-specific-param.yml"
    assert "site.enabled" in absent[0].message
    assert "site.mode" in absent[0].message
    assert "not in the Helm parameter catalog" in absent[0].message
    kept = next(finding for finding in result.findings if finding.key == "kept.key")
    assert "No application accepts **kept.key**." in kept.message
    page = render_html(charts, repo.root)
    assert "environments/cluster-a/env-a/Inventory/solution-descriptor/sd.yaml:1:1" in page


def test_env_specific_param_cloud_parameters_keep_a_failed_application(repo, all_rules_enabled, monkeypatch):
    repo.env("cluster-a", "env-a", deploy={"cloud": ["env-specific-param", "service-deploy"]})
    _solution_descriptor(repo, "env-a", ["sample-alpha:1.0.2", "sample-beta:2.0.0"])
    directory = repo.root / "environments/cluster-a/env-a/Inventory/parameters"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "env-specific-param.yml").write_text(
        "name: env-specific-param\n"
        "parameters:\n"
        "  SITE_MODE: active\n"
        "  SITE_REGION: east\n",
        encoding="utf-8",
    )
    (directory / "service-deploy.yml").write_text(
        "name: service-deploy\n"
        "parameters:\n"
        "  DB_PORT: \"5432\"\n",
        encoding="utf-8",
    )

    def catalog_request(request, output_dir, *_args, **_kwargs):
        from envgene_linter.helmcat.generate_helm_parameter_catalog import CatalogError

        if request.name == "sample-alpha":
            raise CatalogError("Multiple values.schema.json files found for dependency sample-site")
        path = output_dir / f"{request.name}.yaml"
        path.write_text(
            f"application:\n  name: {request.name}\n  version: {request.version}\nsupportedParameters: []\n",
            encoding="utf-8",
        )
        return path, {"name": request.name, "version": request.version}

    monkeypatch.setattr(
        "envgene_linter.helmcat.generate_helm_parameter_catalog._catalog_request",
        catalog_request,
    )
    result = run_check(repo.root, rules=("PLACE-13",))
    absent = [item for item in result.findings if item.key == "absent-catalog"]

    assert result.execution_errors == []
    assert len(absent) == 1
    assert absent[0].path.name == "env-specific-param.yml"
    assert "SITE_MODE" in absent[0].message
    assert "SITE_REGION" in absent[0].message
    assert "sample-alpha" in absent[0].message
    port = next(finding for finding in result.findings if finding.key == "DB_PORT")
    assert port.path.name == "service-deploy.yml"
    assert "sample-alpha" not in port.message


def test_chart_read_failures_share_one_review(repo, all_rules_enabled, monkeypatch):
    repo.env("cluster-a", "env-a", deploy={"cloud": ["service-deploy"]})
    _solution_descriptor(repo, "env-a", ["sample-alpha:1.0.2", "sample-beta:2.0.0", "sample-gamma:3.0.0"])
    _application_parameters(repo, "env-a", "service-deploy", {"sample-beta": {"kept.key": "value"}})

    def catalog_request(request, output_dir, *_args, **_kwargs):
        from envgene_linter.helmcat.generate_helm_parameter_catalog import CatalogError

        if request.name == "sample-alpha":
            raise CatalogError("Multiple values.schema.json files found for dependency sample-site")
        if request.name == "sample-gamma":
            raise RuntimeError("missing chart for sample-gamma:3.0.0")
        path = output_dir / f"{request.name}.yaml"
        path.write_text(
            f"application:\n  name: {request.name}\n  version: {request.version}\nsupportedParameters: []\n",
            encoding="utf-8",
        )
        return path, {"name": request.name, "version": request.version}

    monkeypatch.setattr(
        "envgene_linter.helmcat.generate_helm_parameter_catalog._catalog_request",
        catalog_request,
    )
    result = run_check(repo.root, rules=("PLACE-13",))
    charts = [item for item in result.findings if item.key == "helm-chart"]

    assert len(charts) == 1
    chart = charts[0]
    assert "Could not read the Helm charts for the following applications:" in chart.message
    assert "- sample-alpha:1.0.2: CatalogError: Multiple values.schema.json" in chart.message
    assert "- sample-gamma:3.0.0: RuntimeError: missing chart for sample-gamma:3.0.0" in chart.message
    assert (
        "Parameters of these applications were not compared with a Helm schema, "
        "except in env-specific-param.yml."
    ) in chart.message
    assert chart.hint == (
        "No Approval Required\n"
        "\n"
        "Action: Record the 2 applications listed in this finding as not schema-validated. "
        "The charts, sd.yaml, and parameter files are not touched.\n"
        "\n"
        "Outcome: Recorded. Parameters for these applications stay compared only through "
        "env-specific-param.yml, as stated in the finding."
    )
    assert len(chart.file_locations()) == 1
    assert any(finding.key == "kept.key" for finding in result.findings)


def test_chart_failure_without_a_reason_names_the_unread_chart(repo, all_rules_enabled):
    repo.env("cluster-a", "env-a", deploy={"cloud": ["service-deploy"]})
    _solution_descriptor(repo, "env-a", ["sample-alpha:1.0.2", "sample-beta:2.0.0"])
    _application_parameters(repo, "env-a", "service-deploy", {"sample-beta": {"kept.key": "value"}})
    catalog = repo.root / "catalog"
    catalog.mkdir()
    descriptor = repo.root / "environments/cluster-a/env-a/Inventory/solution-descriptor/sd.yaml"
    (catalog / "failed-applications.txt").write_text(
        f"sample-alpha\t1.0.2\t{descriptor}\t\n",
        encoding="utf-8",
    )
    (catalog / "sample-beta.yaml").write_text(
        "application:\n  name: sample-beta\n  version: 2.0.0\nsupportedParameters: []\n",
        encoding="utf-8",
    )
    result = run_check(repo.root, rules=("PLACE-13",), helm_parameter_catalog=catalog)
    charts = [item for item in result.findings if item.key == "helm-chart"]

    assert len(charts) == 1
    assert "sample-alpha:1.0.2: the chart was not read" in charts[0].message
    assert any(finding.key == "kept.key" for finding in result.findings)


def test_other_file_skips_an_application_with_no_helm_chart(repo, all_rules_enabled, monkeypatch):
    repo.env("cluster-a", "env-a", deploy={"cloud": ["env-specific-param", "service-deploy"]})
    _solution_descriptor(repo, "env-a", ["sample-beta:2.0.0"])
    directory = repo.root / "environments/cluster-a/env-a/Inventory/parameters"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "env-specific-param.yml").write_text(
        "name: env-specific-param\n"
        "applications:\n"
        "  - appName: sample-alpha\n"
        "    parameters:\n"
        "      site.enabled: \"true\"\n"
        "      site.mode: active\n",
        encoding="utf-8",
    )
    (directory / "service-deploy.yml").write_text(
        "name: service-deploy\n"
        "applications:\n"
        "  - appName: sample-alpha\n"
        "    parameters:\n"
        "      worker.size: small\n"
        "  - appName: sample-beta\n"
        "    parameters:\n"
        "      kept.key: value\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "envgene_linter.helmcat.generate_helm_parameter_catalog._catalog_request",
        _catalog_request,
    )
    result = run_check(repo.root, rules=("PLACE-13",))

    assert result.execution_errors == []
    assert not any(item.key in {"helm-chart", "artifact-download"} for item in result.findings)
    assert not any(finding.key == "worker.size" or "worker.size" in finding.message for finding in result.findings)
    absent = [item for item in result.findings if item.key == "absent-catalog"]
    assert len(absent) == 1
    assert absent[0].path.name == "env-specific-param.yml"
    assert "site.enabled" in absent[0].message
    assert "site.mode" in absent[0].message
    kept = next(finding for finding in result.findings if finding.key == "kept.key")
    assert "No application accepts **kept.key**." in kept.message


def test_parameters_in_one_file_share_a_review(repo, all_rules_enabled, monkeypatch):
    repo.env("cluster-a", "env-a", deploy={"cloud": ["env-specific-param"]})
    _solution_descriptor(repo, "env-a", ["sample-beta:2.0.0"])
    directory = repo.root / "environments/cluster-a/env-a/Inventory/parameters"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "env-specific-param.yml").write_text(
        "name: env-specific-param\n"
        "parameters:\n"
        "  DB_PORT: \"5432\"\n"
        "  DB_USER: dbuser\n"
        "applications:\n"
        "  - appName: sample-reports\n"
        "    parameters:\n"
        "      IDP_URL: https://idp.example\n"
        "      STORAGE_BUCKET: bucket\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "envgene_linter.helmcat.generate_helm_parameter_catalog._catalog_request",
        _catalog_request,
    )
    result = run_check(repo.root, rules=("PLACE-13",))
    unaccepted = [item for item in result.findings if item.key == "unaccepted"]
    absent = [item for item in result.findings if item.key == "absent-catalog"]

    assert len(unaccepted) == 1
    assert unaccepted[0].scope == "cluster-a/env-a"
    assert unaccepted[0].message == (
        "No application accepts these 2 parameters:\n"
        "\n"
        "- DB_PORT\n"
        "- DB_USER"
    )
    assert "Value:" not in unaccepted[0].message
    assert unaccepted[0].hint == (
        "User Approval Required\n"
        "\n"
        "Proposed action: Remove the 2 keys listed in this finding from env-specific-param.yml.\n"
        "\n"
        "Outcome: Awaiting approval. No file changed."
    )
    assert len(absent) == 1
    assert absent[0].message == (
        "These 2 parameters reach sample-reports, which is not in the Helm parameter catalog:\n"
        "\n"
        "- IDP_URL\n"
        "- STORAGE_BUCKET"
    )
    assert "Value:" not in absent[0].message
    assert absent[0].hint == (
        "No Approval Required\n"
        "\n"
        "Action: Record `sample-reports` as absent from the Helm parameter catalog "
        "and mark its 2 parameters in env-specific-param.yml as not schema-assessed. "
        "No catalog entry is created.\n"
        "\n"
        "Outcome: Recorded. No files changed."
    )
    assert not any(item.key in {"DB_PORT", "DB_USER", "IDP_URL", "STORAGE_BUCKET"} for item in result.findings)
    page = render_html([*unaccepted, *absent], repo.root)
    assert page.count("environments/cluster-a/env-a/Inventory/parameters/env-specific-param.yml (2)") == 2


def test_one_application_version_failure_keeps_the_other(repo, all_rules_enabled, monkeypatch):
    _pair(repo)
    directory = repo.root / "environments/cluster-a/env-a/Inventory/solution-descriptor"
    directory.mkdir(parents=True)
    (directory / "sd.yaml").write_text(
        "version: '2.1'\ntype: solutionDeploy\napplications:\n"
        "  - version: sample-alpha:1.0.2\n"
        "  - version: sample-alpha:2.0.0\n",
        encoding="utf-8",
    )
    seen: list[str] = []

    def catalog_request(request, output_dir, *_args, **_kwargs):
        seen.append(request.app_version)
        if request.version == "1.0.2":
            raise RuntimeError("missing chart for sample-alpha:1.0.2")
        path = output_dir / "sample-alpha.yaml"
        path.write_text(
            "application:\n  name: sample-alpha\n  version: 2.0.0\n",
            encoding="utf-8",
        )
        return path, {"name": request.name, "version": request.version}

    monkeypatch.setattr(
        "envgene_linter.helmcat.generate_helm_parameter_catalog._catalog_request",
        catalog_request,
    )
    result = run_check(repo.root, rules=("PLACE-13",))

    assert seen == ["sample-alpha:1.0.2", "sample-alpha:2.0.0"]
    assert result.execution_errors == []
    assert "PLACE-13" not in result.not_applicable_rules
    assert not any("cannot load" in note for note in result.skipped)
    charts = [item for item in result.findings if item.key == "helm-chart"]
    assert len(charts) == 1
    assert "sample-alpha:1.0.2" in charts[0].message
    assert "missing chart for sample-alpha:1.0.2" in charts[0].message
    assert "sample-alpha:2.0.0" not in charts[0].message
    assert any(item.key == "LOG_LEVEL" for item in result.findings)
    assert {item.scope for item in result.findings} == {"cluster-a/env-a"}


def test_repository_without_solution_descriptor_has_no_execution_error(repo, all_rules_enabled):
    _pair(repo)
    result = run_check(repo.root)
    assert result.execution_errors == []
    assert result.not_applicable_rules == ("PLACE-13",)
    assert any(item.rule == "PLACE-1" for item in result.findings)


def test_cli_writes_the_error_and_keeps_running(repo, all_rules_enabled, monkeypatch):
    _pair(repo)
    _descriptor(repo, "sample-alpha:1.0.2")

    def fail(*_args, **_kwargs):
        raise RuntimeError("catalog builder failed")

    monkeypatch.setattr("envgene_linter.helm_catalog._generate_catalogs", fail)
    invoked = CliRunner().invoke(main, ["check", str(repo.root)])
    assert invoked.exit_code == 0, invoked.stderr
    assert "PLACE-13 did not finish: RuntimeError: catalog builder failed" in invoked.stderr
    page = (repo.root / "envgene-linter-report.html").read_text(encoding="utf-8")
    assert page.index("PLACE-13 did not finish") < page.index("Repository:")
    assert "PLACE-1:" in page
    data = json.loads((repo.root / "envgene-linter-report.json").read_text(encoding="utf-8"))
    assert data[0]["issue"] == "RuntimeError: catalog builder failed"
    assert any(item["rule_id"] == "PLACE-1" for item in data)


def _generator():
    from envgene_linter.helm_catalog import _generator_module

    return _generator_module()
