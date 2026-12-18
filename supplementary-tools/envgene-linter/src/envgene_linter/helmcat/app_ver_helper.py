from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from .helpers.artifactory_downloader import (
    download_artifact_from_artifactory,
    download_url,
    is_github_maven,
)
from .helpers.file_helper import (
    check_file_exists,
    getAbsPath,
    openFileAsString,
    unzip_file,
    writeToFile,
)
from .helpers.json_helper import openJson
from .helpers.logger import logger
from .helpers.yaml_helper import openYaml


def download_from_artifactory(
    app_def_path: str, version: str, output_dir: str, packaging: str = "json"
) -> str:
    """Download a DD artifact using an AppDef with resolved registry data."""
    app_def = openYaml(app_def_path)
    maven = app_def["registry"]["mavenConfig"]
    artifactory_url = maven["repositoryDomainName"]
    group_id = app_def["groupId"]
    artifact_id = app_def["artifactId"]
    repositories = (
        ("targetRelease", False),
        ("targetStaging", True),
        ("targetSnapshot", True),
    )
    attempted = False
    for repository_key, is_snapshot in repositories:
        repository = maven.get(repository_key)
        if not repository:
            continue
        attempted = True
        path = download_artifact_from_artifactory(
            artifactory_url,
            repository,
            group_id,
            artifact_id,
            version,
            packaging,
            is_snapshot=is_snapshot,
            output_dir=output_dir,
        )
        if path:
            logger.info("Downloaded artifact to %s", path)
            return path
        logger.info("Artifact is not found in %s", repository)
    if not attempted and is_github_maven(artifactory_url):
        path = download_artifact_from_artifactory(
            artifactory_url,
            "",
            group_id,
            artifact_id,
            version,
            packaging,
            output_dir=output_dir,
        )
        if path:
            logger.info("Downloaded artifact to %s", path)
            return path
    where = (
        "GitHub Packages"
        if is_github_maven(artifactory_url)
        else "release, staging, or snapshot repositories"
    )
    raise ReferenceError(
        f"{packaging} artifact for {artifact_id}:{version} is not found in {where}"
    )


def download_dd_from_artifactory(
    app_def_path: str, version: str, output_dir: str
) -> str:
    return download_from_artifactory(app_def_path, version, output_dir, "json")


def download_zip_template(dd_json: dict[str, Any], output_dir: str) -> str:
    """Download the deployment ZIP referenced by the DD JSON."""
    try:
        configuration = dd_json["configurations"][0]
        artifact = configuration["artifacts"][0]
        group_id, artifact_id, version = artifact["id"].split(":", 2)
        filename = artifact["name"]
        repository_url = configuration["maven_repository"]
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ReferenceError(
            "Deployment Descriptor has no valid configurations[0].artifacts[0]"
        ) from exc
    path = download_artifact_from_artifactory(
        repository_url,
        "",
        group_id,
        artifact_id,
        version,
        "zip",
        input_file_name=filename,
        output_dir=output_dir,
    )
    if not path:
        raise ReferenceError(f"Deployment ZIP {filename!r} is not found")
    return path


def helm_chart_download_url(chart: Mapping[str, Any]) -> str:
    """Resolve the direct Helm chart URL from a DD charts[] entry."""
    full_chart_name = chart.get("full_chart_name")
    if full_chart_name:
        return str(full_chart_name)
    registry = str(chart.get("helm_registry") or "").rstrip("/")
    name = chart.get("helm_chart_name")
    version = chart.get("helm_chart_version")
    if registry and name and version:
        return f"{registry}/{name}-{version}.tgz"
    raise ReferenceError(
        "Deployment Descriptor chart entry has neither full_chart_name "
        "nor helm_registry/helm_chart_name/helm_chart_version"
    )


def download_helm_charts_from_dd(
    dd_json: dict[str, Any], output_dir: str
) -> list[str]:
    """Download Helm chart archives listed in DD charts[]."""
    charts = dd_json.get("charts")
    if not isinstance(charts, list) or not charts:
        raise ReferenceError("Deployment Descriptor has no charts[] entries")
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    paths: list[str] = []
    for index, chart in enumerate(charts):
        if not isinstance(chart, Mapping):
            raise ReferenceError(f"Invalid charts[{index}] entry")
        url = helm_chart_download_url(chart)
        filename = url.rsplit("/", 1)[-1] or f"chart-{index}.tgz"
        destination = Path(output_dir) / filename
        path = download_url(url, destination)
        if not path:
            raise ReferenceError(f"Helm chart is not found at {url}")
        paths.append(path)
        logger.info("Downloaded Helm chart to %s", path)
    return paths


def get_app_def_path(app_name: str, config_path: str) -> str:
    app_defs_path = getAbsPath(f"{config_path}/artifact_definitions")
    for suffix in (".yaml", ".yml"):
        candidate = f"{app_defs_path}/{app_name}{suffix}"
        if check_file_exists(candidate):
            logger.info("AppDef found for %s in %s", app_name, candidate)
            return candidate
    raise ReferenceError(f"AppDef not found for {app_name} in {app_defs_path}")


def split_app_version(app_version: str) -> tuple[str, str]:
    if ":" not in app_version:
        raise ValueError(f"Expected App:Ver, got {app_version!r}")
    app_name, version = app_version.split(":", 1)
    return app_name.strip(), version.strip()


def download_dd_json_by_app_version(
    app_version: str, output_dir: str, config_path: str
) -> dict[str, Any]:
    app_name, version = split_app_version(app_version)
    app_def_path = get_app_def_path(app_name, config_path)
    dd_json_path = download_dd_from_artifactory(app_def_path, version, output_dir)
    return openJson(getAbsPath(dd_json_path))


def download_zip_by_app_version(
    app_version: str, output_dir: str, config_path: str
) -> str:
    app_name, version = split_app_version(app_version)
    app_def_path = get_app_def_path(app_name, config_path)
    dd_json_path = download_dd_from_artifactory(app_def_path, version, output_dir)
    dd_json = openJson(getAbsPath(dd_json_path))
    zip_path = download_zip_template(dd_json, output_dir)
    unzip_path = f"{output_dir}/{app_name}"
    return unzip_file(zip_path, unzip_path)


def download_application_artifacts(
    app_version: str, app_def_path: str, output_dir: str
) -> tuple[dict[str, Any], str, list[str]]:
    """Download the DD JSON and Helm charts referenced by charts[]."""
    _, version = split_app_version(app_version)
    dd_path = download_dd_from_artifactory(app_def_path, version, output_dir)
    dd_json = openJson(getAbsPath(dd_path))
    chart_paths = download_helm_charts_from_dd(dd_json, output_dir)
    return dd_json, dd_path, chart_paths


def get_parent_artifact_version(parent_template_key: str, output_dir: str) -> str:
    return openFileAsString(
        f"{output_dir}/{parent_template_key}/artifact-version.txt"
    )


def store_parent_artifact_version(
    parent_template_key: str, app_version: str, output_dir: str
) -> None:
    path = Path(output_dir) / parent_template_key / "artifact-version.txt"
    writeToFile(str(path), app_version)