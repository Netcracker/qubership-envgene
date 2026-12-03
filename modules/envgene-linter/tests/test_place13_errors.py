import json
import tarfile
from pathlib import Path

import pytest
from click.testing import CliRunner

from envgene_linter.cli import main
from envgene_linter.engine import run_check
from envgene_linter.html_report import render_html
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
    assert any("cannot load sample-alpha:1.0.2" in note for note in result.skipped)
    assert not any("cannot load sample-alpha:2.0.0" in note for note in result.skipped)
    assert result.findings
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
    invoked = CliRunner(mix_stderr=False).invoke(main, ["check", str(repo.root)])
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
