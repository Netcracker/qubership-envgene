from __future__ import annotations

import shutil
import tarfile
import zipfile
from pathlib import Path

import pytest
import yaml

import generate_helm_parameter_catalog as catalog
import app_ver_helper
from helpers import artifactory_downloader


FIXTURES = Path(__file__).parent / "fixtures"
ENVIRONMENT = FIXTURES / "environment"
SD_PATH = ENVIRONMENT / "Inventory" / "solution-descriptor" / "sd.yml"


def create_helm_chart_tgz(path: Path) -> None:
    schema_member = "Sample-App/charts/sample-service/values.schema.json"
    with tarfile.open(path, "w:gz") as archive:
        archive.add(FIXTURES / "sample-values.schema.json", arcname=schema_member)


def test_parse_solution_descriptor_merges_matching_versions_and_postfixes() -> None:
    applications = catalog.parse_solution_descriptor(SD_PATH)

    assert applications == [
        catalog.ApplicationRequest(
            "Sample-App",
            "1.2.3",
            ("bss", "bss-canary"),
            (SD_PATH.resolve(),),
        )
    ]



def test_parse_solution_descriptor_rejects_version_filename_collision(
    tmp_path: Path,
) -> None:
    sd_path = tmp_path / "sd.yml"
    sd_path.write_text(
        """
version: 2.1
applications:
  - version: Sample-App:1.0
  - version: Sample-App:2.0
""".lstrip(),
        encoding="utf-8",
    )

    with pytest.raises(catalog.CatalogError, match="version-independent"):
        catalog.parse_solution_descriptor(sd_path)


def test_parse_solution_descriptors_merges_apps_across_files(tmp_path: Path) -> None:
    first = tmp_path / "sd-a.yml"
    second = tmp_path / "sd-b.yml"
    first.write_text(
        """
version: 2.1
applications:
  - version: Sample-App:1.2.3
    deployPostfix: bss
""".lstrip(),
        encoding="utf-8",
    )
    second.write_text(
        """
version: 2.2
applications:
  - version: Sample-App:1.2.3
    deployPostfix: oss
  - version: Other-App:4.5.6
    deployPostfix: bss
""".lstrip(),
        encoding="utf-8",
    )

    applications = catalog.parse_solution_descriptors([first, second])
    by_name = {application.name: application for application in applications}

    assert by_name["Sample-App"] == catalog.ApplicationRequest(
        "Sample-App",
        "1.2.3",
        ("bss", "oss"),
        (first.resolve(), second.resolve()),
    )
    assert by_name["Other-App"].version == "4.5.6"
    assert by_name["Other-App"].source_descriptors == (second.resolve(),)


def test_parse_deploy_plan_groups_apps_and_postfixes(tmp_path: Path) -> None:
    plan = tmp_path / "deploy-plan.yml"
    plan.write_text(
        """
- version: "Sample-App:1.2.3"
  deployPostfix: "bss"
  namespace: "env-01-bss"
  wave: 0
- version: "Sample-App:1.2.3"
  deployPostfix: "oss"
  namespace: "env-01-oss"
  wave: 0
- version: "Other-App:4.5.6"
  deployPostfix: "bss"
  namespace: "env-01-bss"
  wave: 1
""".lstrip(),
        encoding="utf-8",
    )

    applications = catalog.parse_solution_descriptors([plan])
    by_name = {application.name: application for application in applications}

    assert by_name["Sample-App"] == catalog.ApplicationRequest(
        "Sample-App", "1.2.3", ("bss", "oss"), (plan.resolve(),)
    )
    assert by_name["Other-App"].version == "4.5.6"


def test_parse_mixed_sd_and_deploy_plan(tmp_path: Path) -> None:
    sd = tmp_path / "sd.yml"
    sd.write_text(
        """
version: 2.2
applications:
  - version: Sample-App:1.2.3
    deployPostfix: bss
""".lstrip(),
        encoding="utf-8",
    )
    plan = tmp_path / "deploy-plan.yml"
    plan.write_text(
        """
- version: "Sample-App:1.2.3"
  deployPostfix: "oss"
  namespace: "env-01-oss"
- version: "Other-App:4.5.6"
  deployPostfix: "core"
  namespace: "env-01-core"
""".lstrip(),
        encoding="utf-8",
    )

    applications = catalog.parse_solution_descriptors([sd, plan])
    by_name = {application.name: application for application in applications}

    assert by_name["Sample-App"].deploy_postfixes == ("bss", "oss")
    assert by_name["Sample-App"].source_descriptors == (sd.resolve(), plan.resolve())
    assert by_name["Other-App"].version == "4.5.6"


def test_parse_deploy_plan_rejects_version_conflict(tmp_path: Path) -> None:
    sd = tmp_path / "sd.yml"
    sd.write_text(
        """
version: 2.2
applications:
  - version: Sample-App:1.2.3
    deployPostfix: bss
""".lstrip(),
        encoding="utf-8",
    )
    plan = tmp_path / "deploy-plan.yml"
    plan.write_text(
        """
- version: "Sample-App:9.9.9"
  deployPostfix: "oss"
  namespace: "env-01-oss"
""".lstrip(),
        encoding="utf-8",
    )

    with pytest.raises(catalog.CatalogError, match="occurs with versions"):
        catalog.parse_solution_descriptors([sd, plan])


def test_parse_solution_descriptors_rejects_version_conflict_across_files(
    tmp_path: Path,
) -> None:
    first = tmp_path / "sd-a.yml"
    second = tmp_path / "sd-b.yml"
    first.write_text(
        "version: 2.1\napplications:\n  - version: Sample-App:1.0\n",
        encoding="utf-8",
    )
    second.write_text(
        "version: 2.1\napplications:\n  - version: Sample-App:2.0\n",
        encoding="utf-8",
    )

    with pytest.raises(catalog.CatalogError, match="version-independent"):
        catalog.parse_solution_descriptors([first, second])


def test_flatten_schema_resolves_refs_and_preserves_classification_metadata() -> None:
    schema = catalog.decode_json(
        (FIXTURES / "sample-values.schema.json").read_bytes(), "fixture"
    )

    parameters = catalog.flatten_schema(schema)
    by_key = {parameter["key"]: parameter for parameter in parameters}

    assert list(by_key) == [
        "BUSINESS_FLAG",
        "CPU_REQUEST",
        "nested.labels",
        "nested.name",
    ]
    assert by_key["BUSINESS_FLAG"] == {
        "key": "BUSINESS_FLAG",
        "jsonPointer": "#/properties/BUSINESS_FLAG",
        "required": True,
        "type": "boolean",
        "description": "Enables the sample behavior",
        "default": False,
    }
    assert by_key["CPU_REQUEST"]["internal"] is True
    assert by_key["CPU_REQUEST"]["envSpecific"] is True
    assert by_key["nested.name"]["type"] == "string"
    assert by_key["nested.name"]["required"] is True
    assert by_key["nested.labels"]["type"] == "object"
    assert by_key["nested.labels"]["additionalProperties"] == {"type": "string"}


def test_generate_catalog_is_deterministic_and_records_missing_schemas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_tgz = tmp_path / "Sample-App-1.2.3.tgz"
    create_helm_chart_tgz(source_tgz)
    source_json = FIXTURES / "deployment-descriptor.json"

    def fake_download(
        app_version: str, app_def_path: str, output_dir: str
    ) -> tuple[dict[str, object], str, list[str]]:
        assert app_version == "Sample-App:1.2.3"
        assert Path(app_def_path).name == "resolved-appdef.yml"
        destination = Path(output_dir)
        destination.mkdir(parents=True, exist_ok=True)
        dd_path = destination / "deployment-descriptor.json"
        chart_path = destination / source_tgz.name
        shutil.copyfile(source_json, dd_path)
        shutil.copyfile(source_tgz, chart_path)
        return (
            catalog.decode_json(dd_path.read_bytes(), str(dd_path)),
            str(dd_path),
            [str(chart_path)],
        )

    monkeypatch.setattr(
        catalog.app_ver_helper, "download_application_artifacts", fake_download
    )
    monkeypatch.setattr(catalog, "download_resource_profiles", lambda *args: ([], []))
    output_dir = tmp_path / "output"
    cache_dir = tmp_path / "cache"

    first_paths = catalog.generate_catalogs(SD_PATH, output_dir, cache_dir)
    first_content = first_paths[0].read_bytes()
    first_index = first_paths[1].read_bytes()
    second_paths = catalog.generate_catalogs(SD_PATH, output_dir, cache_dir)

    assert first_paths == [
        output_dir / "Sample-App.yaml",
        output_dir / "index.yaml",
    ]
    assert second_paths[0].read_bytes() == first_content
    assert second_paths[1].read_bytes() == first_index
    assert not any("1.2.3" in part for part in first_paths[0].parts)

    generated = yaml.safe_load(first_content)
    assert generated["application"] == {
        "name": "Sample-App",
        "version": "1.2.3",
        "appVersion": "Sample-App:1.2.3",
        "deployPostfixes": ["bss", "bss-canary"],
    }
    assert generated["supportedParameters"] == [
        "BUSINESS_FLAG",
        "CPU_REQUEST",
        "nested.labels",
        "nested.name",
    ]
    assert generated["unresolvedServices"] == [
        {
            "serviceName": "missing-service",
            "reason": "values.schema.json not found",
        }
    ]
    assert [item["serviceName"] for item in generated["services"]] == ["sample-service"]
    assert "helper-image" not in {
        item["serviceName"] for item in generated["services"] + generated["unresolvedServices"]
    }
    assert generated["source"]["artifact"]["charts"][0]["fullChartName"] == (
        "https://artifacts.example.test/nc.helm.charts/Sample-App-1.2.3.tgz"
    )

    generated_index = yaml.safe_load(first_index)
    assert generated["source"]["solutionDescriptors"] == [
        {
            "path": str(SD_PATH.resolve()),
            "sha256": catalog.descriptor_sources([SD_PATH])[0]["sha256"],
        }
    ]
    assert generated_index["source"]["solutionDescriptors"] == generated[
        "source"
    ]["solutionDescriptors"]
    assert generated_index["applications"] == [
        {
            "name": "Sample-App",
            "version": "1.2.3",
            "appVersion": "Sample-App:1.2.3",
            "deployPostfixes": ["bss", "bss-canary"],
            "catalog": "Sample-App.yaml",
            "supportedParameterCount": 4,
            "unresolvedServiceCount": 1,
        }
    ]


def test_download_resource_profiles_copies_service_profile_outside_catalog_yaml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive_path = tmp_path / "deployment.zip"
    profile_path = (
        "deployment-artifacts/sample-service/helm-templates/sample-service/"
        "resource-profiles/dev.yaml"
    )
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr(profile_path, "resources:\n  limits:\n    cpu: 1\n")
        archive.writestr(
            profile_path.replace("dev.yaml", "prod.yaml"),
            "resources:\n  limits:\n    cpu: 2\n",
        )
        archive.writestr(
            "Sample-App/charts/sample-service/values.yaml",
            "replicaCount: 1\n",
        )
    monkeypatch.setattr(
        catalog.app_ver_helper, "download_zip_template", lambda *args: str(archive_path)
    )

    written, missing = catalog.download_resource_profiles(
        catalog.ApplicationRequest("Sample-App", "1.2.3", ("bss",)),
        [archive_path],
        tmp_path / "output",
        None,
    )

    destination = (
        tmp_path
        / "output"
        / "Sample-App"
        / "resource-profiles"
        / "sample-service"
        / "dev.yaml"
    )
    assert written == [
        destination,
        destination.with_name("prod.yaml"),
    ]
    assert destination.read_text(encoding="utf-8") == "resources:\n  limits:\n    cpu: 1\n"
    assert destination.with_name("prod.yaml").read_text(encoding="utf-8") == (
        "resources:\n  limits:\n    cpu: 2\n"
    )
    assert missing == []
    default_values = catalog.download_chart_default_values(
        catalog.ApplicationRequest("Sample-App", "1.2.3", ("bss",)),
        [archive_path],
        tmp_path / "output",
    )
    assert default_values == [
        tmp_path / "output" / "Sample-App" / "default-values" / "sample-service" / "values.yaml"
    ]
    assert default_values[0].read_text(encoding="utf-8") == "replicaCount: 1\n"


def test_generate_catalogs_accepts_multiple_solution_descriptors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    extra_sd = tmp_path / "extra-sd.yml"
    extra_sd.write_text(
        """
version: 2.2
type: solutionDeploy
applications:
  - version: "Sample-App:1.2.3"
    deployPostfix: "oss"
""".lstrip(),
        encoding="utf-8",
    )
    source_tgz = tmp_path / "Sample-App-1.2.3.tgz"
    create_helm_chart_tgz(source_tgz)
    source_json = FIXTURES / "deployment-descriptor.json"

    def fake_download(
        app_version: str, app_def_path: str, output_dir: str
    ) -> tuple[dict[str, object], str, list[str]]:
        destination = Path(output_dir)
        destination.mkdir(parents=True, exist_ok=True)
        dd_path = destination / "deployment-descriptor.json"
        chart_path = destination / source_tgz.name
        shutil.copyfile(source_json, dd_path)
        shutil.copyfile(source_tgz, chart_path)
        return (
            catalog.decode_json(dd_path.read_bytes(), str(dd_path)),
            str(dd_path),
            [str(chart_path)],
        )

    monkeypatch.setattr(
        catalog.app_ver_helper, "download_application_artifacts", fake_download
    )
    monkeypatch.setattr(catalog, "download_resource_profiles", lambda *args: ([], []))
    output_dir = tmp_path / "output"
    written = catalog.generate_catalogs(
        [SD_PATH, extra_sd], output_dir, tmp_path / "cache"
    )
    generated = yaml.safe_load(written[0].read_text(encoding="utf-8"))
    index = yaml.safe_load(written[1].read_text(encoding="utf-8"))

    assert generated["application"]["deployPostfixes"] == ["bss", "bss-canary", "oss"]
    assert [item["path"] for item in index["source"]["solutionDescriptors"]] == [
        str(SD_PATH.resolve()),
        str(extra_sd.resolve()),
    ]


def test_app_ver_helper_falls_back_to_staging(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    coordinates = catalog.ArtifactCoordinates(
        application="Sample-App",
        version="1.2.3",
        group_id="com.example",
        artifact_id="deployment-artifacts",
        registry_name="sample",
        repository_domain="https://artifacts.example.test",
        repositories=("releases", "staging"),
    )
    resolved_appdef = catalog.write_resolved_appdef(
        coordinates, tmp_path / "resolved-appdef.yml"
    )
    requested: list[tuple[str, bool]] = []

    def fake_download(*args: object, **kwargs: object) -> str | None:
        repository = str(args[1])
        requested.append((repository, bool(kwargs["is_snapshot"])))
        if repository == "releases":
            return None
        path = tmp_path / "deployment-artifacts-1.2.3.json"
        path.write_text("{}", encoding="utf-8")
        return str(path)

    monkeypatch.setattr(
        app_ver_helper, "download_artifact_from_artifactory", fake_download
    )

    downloaded = app_ver_helper.download_dd_from_artifactory(
        str(resolved_appdef), "1.2.3", str(tmp_path)
    )

    assert Path(downloaded).read_text(encoding="utf-8") == "{}"
    assert requested == [("releases", False), ("staging", True)]


def test_app_ver_helper_downloads_helm_chart_from_full_chart_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dd = catalog.decode_json(
        (FIXTURES / "deployment-descriptor.json").read_bytes(), "fixture"
    )
    captured: dict[str, object] = {}

    def fake_download(url: str, destination: object, **kwargs: object) -> str:
        captured["url"] = url
        path = Path(str(destination))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"tgz")
        return str(path)

    monkeypatch.setattr(app_ver_helper, "download_url", fake_download)

    paths = app_ver_helper.download_helm_charts_from_dd(dd, str(tmp_path))

    assert [Path(path).name for path in paths] == ["Sample-App-1.2.3.tgz"]
    assert captured["url"] == (
        "https://artifacts.example.test/nc.helm.charts/Sample-App-1.2.3.tgz"
    )


def test_helm_chart_url_falls_back_to_registry_coordinates() -> None:
    url = app_ver_helper.helm_chart_download_url(
        {
            "helm_registry": "https://artifacts.example.test/nc.helm.charts",
            "helm_chart_name": "Sample-App",
            "helm_chart_version": "1.2.3",
        }
    )
    assert url == (
        "https://artifacts.example.test/nc.helm.charts/Sample-App-1.2.3.tgz"
    )


def test_artifactory_downloader_reports_authentication_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for key in (
        "ARTIFACTORY_USERNAME",
        "ARTIFACTORY_USER",
        "ARTIFACTORY_PASSWORD",
        "ARTIFACTORY_TOKEN",
    ):
        monkeypatch.delenv(key, raising=False)

    class UnauthorizedResponse:
        status = 401

        def release_conn(self) -> None:
            pass

    class UnauthorizedPool:
        def request(self, *args: object, **kwargs: object) -> UnauthorizedResponse:
            return UnauthorizedResponse()

    monkeypatch.setattr(
        artifactory_downloader.urllib3,
        "PoolManager",
        lambda *args, **kwargs: UnauthorizedPool(),
    )
    monkeypatch.setattr(
        artifactory_downloader, "_credentials", lambda *args: (None, None)
    )

    with pytest.raises(
        artifactory_downloader.ArtifactAuthenticationError,
        match="ARTIFACTORY_USERNAME",
    ):
        artifactory_downloader.download_artifact_from_artifactory(
            "https://artifacts.example.test",
            "releases",
            "com.example",
            "sample",
            "1.0",
            "json",
            output_dir=str(tmp_path),
        )


def test_main_generates_catalogs_through_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    source_tgz = tmp_path / "Sample-App-1.2.3.tgz"
    create_helm_chart_tgz(source_tgz)
    source_json = FIXTURES / "deployment-descriptor.json"

    def fake_download(app_version, app_def_path, output_dir):
        destination = Path(output_dir)
        destination.mkdir(parents=True, exist_ok=True)
        dd_path = destination / "deployment-descriptor.json"
        chart_path = destination / source_tgz.name
        shutil.copyfile(source_json, dd_path)
        shutil.copyfile(source_tgz, chart_path)
        return (
            catalog.decode_json(dd_path.read_bytes(), str(dd_path)),
            str(dd_path),
            [str(chart_path)],
        )

    monkeypatch.setattr(catalog.app_ver_helper, "download_application_artifacts", fake_download)
    monkeypatch.setattr(catalog, "download_resource_profiles", lambda *args: ([], []))
    output_dir = tmp_path / "out"
    cache_dir = tmp_path / "cache"

    rc = catalog.main([str(SD_PATH), "--output-dir", str(output_dir), "--cache-dir", str(cache_dir)])

    assert rc == 0
    assert "Generated catalogs:" in capsys.readouterr().out
    assert (output_dir / "Sample-App.yaml").is_file()
