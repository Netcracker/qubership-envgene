import json
import tarfile
from pathlib import Path

import pytest

from envgene_linter.helmcat.generate_helm_parameter_catalog import (
    ApplicationRequest,
    ArtifactCoordinates,
    CatalogError,
    build_catalog,
    services_from_dd,
)


SCHEMA = {
    "type": "object",
    "properties": {
        "master": {
            "type": "object",
            "properties": {
                "data": {
                    "type": "object",
                    "properties": {"storageClass": {"type": "string"}},
                }
            },
        }
    },
}


def _coordinates() -> ArtifactCoordinates:
    return ArtifactCoordinates(
        application="seaweedfs",
        version="1.0.0",
        group_id="com.example",
        artifact_id="seaweedfs",
        registry_name="default",
        repository_domain="artifacts.example.test",
        repositories=("charts",),
    )


def _chart(path: Path) -> None:
    schema_path = path.parent / "values.schema.json"
    schema_path.write_text(json.dumps(SCHEMA), encoding="utf-8")
    with tarfile.open(path, "w:gz") as archive:
        archive.add(schema_path, arcname="seaweedfs/values.schema.json")


def _descriptor(path: Path, services: list[dict[str, str]]) -> None:
    path.write_text(json.dumps({"services": services}), encoding="utf-8")


def _catalog(tmp_path: Path, services: list[dict[str, str]]):
    chart = tmp_path / "seaweedfs.tgz"
    descriptor = tmp_path / "deployment-descriptor.json"
    _chart(chart)
    _descriptor(descriptor, services)
    return build_catalog(
        ApplicationRequest("seaweedfs", "1.0.0", ("seaweedfs",)),
        _coordinates(),
        descriptor,
        [chart],
    )


def test_services_from_dd_skips_container_images(tmp_path: Path) -> None:
    source = tmp_path / "deployment-descriptor.json"
    names = services_from_dd(
        {
            "services": [
                {"service_name": "seaweedfs", "image_type": "service"},
                {"service_name": "kubectl", "image_type": "image"},
                {"image_type": "image"},
                {"service_name": "legacy-service"},
            ]
        },
        source,
    )

    assert names == ["legacy-service", "seaweedfs"]


def test_services_from_dd_rejects_a_chart_entry_without_a_name(tmp_path: Path) -> None:
    source = tmp_path / "deployment-descriptor.json"
    with pytest.raises(CatalogError, match="Invalid service entry"):
        services_from_dd({"services": [{"image_type": "service"}]}, source)


def test_build_catalog_keeps_a_missing_chart_schema_and_ignores_images(tmp_path: Path) -> None:
    catalog = _catalog(
        tmp_path,
        [
            {"service_name": "seaweedfs", "image_type": "service"},
            {"service_name": "kubectl", "image_type": "image"},
            {"service_name": "warp", "image_type": "image"},
            {"service_name": "missing-chart", "image_type": "service"},
        ],
    )

    assert [item["serviceName"] for item in catalog["services"]] == ["seaweedfs"]
    assert "master.data.storageClass" in catalog["supportedParameters"]
    assert catalog["unresolvedServices"] == [
        {"serviceName": "missing-chart", "reason": "values.schema.json not found"}
    ]


def test_only_container_images_do_not_adopt_every_schema(tmp_path: Path) -> None:
    catalog = _catalog(
        tmp_path,
        [
            {"service_name": "kubectl", "image_type": "image"},
            {"service_name": "warp", "image_type": "image"},
        ],
    )

    assert catalog["services"] == []
    assert catalog["unresolvedServices"] == []
    assert catalog["supportedParameters"] == []


def test_empty_services_list_still_reads_every_schema(tmp_path: Path) -> None:
    catalog = _catalog(tmp_path, [])

    assert [item["serviceName"] for item in catalog["services"]] == ["seaweedfs"]
    assert catalog["unresolvedServices"] == []
    assert "master.data.storageClass" in catalog["supportedParameters"]


def test_dependency_schema_keys_use_the_parent_values_prefix(tmp_path: Path) -> None:
    root = tmp_path / "chart"
    (root / "sample").mkdir(parents=True)
    (root / "sample" / "charts" / "site-manager").mkdir(parents=True)
    (root / "sample" / "charts" / "renamed").mkdir(parents=True)
    (root / "sample" / "values.schema.json").write_text(
        json.dumps(
            {
                "type": "object",
                "properties": {
                    "database": {"type": "object", "properties": {"enabled": {"type": "boolean"}}},
                },
            }
        ),
        encoding="utf-8",
    )
    (root / "sample" / "charts" / "site-manager" / "values.schema.json").write_text(
        json.dumps(
            {
                "type": "object",
                "properties": {
                    "siteManager": {
                        "type": "object",
                        "properties": {
                            "clusterRoleBinding": {
                                "type": "object",
                                "properties": {"install": {"type": "boolean", "default": True}},
                            }
                        },
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    (root / "sample" / "charts" / "renamed" / "values.schema.json").write_text(
        json.dumps({"type": "object", "properties": {"flag": {"type": "boolean"}}}),
        encoding="utf-8",
    )
    (root / "sample" / "Chart.yaml").write_text(
        "apiVersion: v2\n"
        "name: sample\n"
        "version: 0.1.0\n"
        "dependencies:\n"
        "- name: site-manager\n"
        "  repository: file://charts/site-manager\n"
        "  version: 0.1.0\n"
        "- name: renamed\n"
        "  alias: worker\n"
        "  version: 0.1.0\n"
        "- name: missing\n"
        "  version: 0.1.0\n",
        encoding="utf-8",
    )
    chart = tmp_path / "sample.tgz"
    with tarfile.open(chart, "w:gz") as archive:
        for path in (root / "sample").rglob("*"):
            if path.is_file():
                archive.add(path, arcname=path.relative_to(root).as_posix())
    descriptor = tmp_path / "deployment-descriptor.json"
    _descriptor(descriptor, [{"service_name": "sample", "image_type": "service"}])
    catalog = build_catalog(
        ApplicationRequest("sample", "1.0.0", ("sample",)),
        _coordinates(),
        descriptor,
        [chart],
    )

    assert catalog["unresolvedServices"] == []
    assert "database.enabled" in catalog["supportedParameters"]
    assert "site-manager.siteManager.clusterRoleBinding.install" in catalog["supportedParameters"]
    assert "siteManager.clusterRoleBinding.install" not in catalog["supportedParameters"]
    assert "worker.flag" in catalog["supportedParameters"]
    assert "renamed.flag" not in catalog["supportedParameters"]
    assert "missing" not in {item["serviceName"] for item in catalog["services"]}
