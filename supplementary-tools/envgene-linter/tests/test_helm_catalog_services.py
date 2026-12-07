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
