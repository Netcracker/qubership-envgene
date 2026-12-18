import json
import time
from pathlib import Path

import envgenehelper as helper
from envgenehelper.artifact_resolver import (ArtifactsNotFoundError, ArtifactTarget, UrlDownloadError, UrlTarget,
                                             download_urls, resolve_and_download_many)
from envgenehelper.registry_models import ArtifactDownload, ArtifactSource, FileExtension
from envgenehelper.business_helper import get_app_artifacts_dir, get_version
from envgenehelper.models import ArtifactCoordinateSource
from envgenehelper.file_helper import unpack_archive
from envgenehelper.logger import logger
from envgenehelper.plugin_engine import PluginEngine
from sbom_generator.generate_bom import CHART_DIR_NAME

from sd.process_sd import get_appdef_for_app

APP_DEF_GETTER_PLUGINS_DIR = '/module/scripts/plugins/handle_sd_plugins'
CHART_ARCHIVE_NAME = 'chart.tgz'
DD_FILE_NAME = 'dd.json'


def _dd_target(appver: str, app_artifacts_dir: str, plugins: PluginEngine, ctx=None) -> ArtifactTarget:
    app_name, version = get_version(appver)
    app_def = get_appdef_for_app(appver, plugins, ctx=ctx)
    return ArtifactTarget(application=app_def, version=version, target_dir=f'{app_artifacts_dir}/{app_name}/{version}')


def resolve_dd_artifacts(app_versions: list[str], ctx=None, providers: dict | None = None) -> list[ArtifactDownload]:
    env_creds = helper.get_cred_config()
    app_artifacts_dir = get_app_artifacts_dir()
    app_def_getter_plugins = PluginEngine(plugins_dir=APP_DEF_GETTER_PLUGINS_DIR)
    targets = [_dd_target(appver, app_artifacts_dir, app_def_getter_plugins, ctx=ctx) for appver in app_versions]

    logger.info(f"Start resolving DD URLs for {len(app_versions)} applications")
    start_time = time.perf_counter()
    try:
        dd_artifacts = resolve_and_download_many(targets, FileExtension.JSON.value, DD_FILE_NAME, env_creds=env_creds,
                                                 providers=providers)
    except ArtifactsNotFoundError as e:
        missing = ", ".join(app_versions[index] for index in e.failed_indices)
        raise ArtifactsNotFoundError(f"Deployment descriptor was not found for {missing}: {e}", e.failed_indices) from e
    logger.info(f"Resolved DD URLs for {len(app_versions)} applications: {time.perf_counter() - start_time:.6f} sec")
    return dd_artifacts


def resolve_chart_url(dd: dict, registry, helm_map_repositories: dict,
                      artifact_coordinate_source: ArtifactCoordinateSource, appver: str) -> str:
    charts = dd.get('charts') or []
    if not charts:
        raise ValueError(f"Deployment descriptor of {appver} has no charts entry, the app chart is required")
    chart = charts[0]
    if artifact_coordinate_source == ArtifactCoordinateSource.AUTO and chart.get('helm_registry'):
        return _chart_field(chart, 'full_chart_name', appver)

    group_repo = registry.helm_app_config.helm_group_repo_name if registry.helm_app_config else ""
    if not group_repo:
        raise ValueError(f"Registry {registry.name} of {appver} defines no helmAppConfig.helmGroupRepoName, "
                         f"the app chart URL cannot be built")
    base = ((helm_map_repositories.get(group_repo) or {}).get('url')
            or f"{registry.maven_config.repository_domain_name.rstrip('/')}/{group_repo}")
    chart_name = _chart_field(chart, 'helm_chart_name', appver)
    chart_version = _chart_field(chart, 'helm_chart_version', appver)
    return f"{base.rstrip('/')}/{chart_name}-{chart_version}.tgz"


def _chart_field(chart: dict, field: str, appver: str) -> str:
    value = chart.get(field)
    if not value:
        raise ValueError(f"Deployment descriptor of {appver} has no charts[0].{field}")
    return value


def resolve_chart_artifact(dd_artifact: ArtifactDownload, appver: str, helm_map_repositories: dict,
                           artifact_coordinate_source: ArtifactCoordinateSource) -> ArtifactDownload:
    dd_path = Path(dd_artifact.local_target_path)
    with dd_path.open('r', encoding='utf-8') as f:
        dd = json.load(f)
    dd_source = dd_artifact.source
    chart_url = resolve_chart_url(dd, dd_source.application.registry, helm_map_repositories,
                                  artifact_coordinate_source, appver)
    chart_source = ArtifactSource(source_url=chart_url, repository=dd_source.repository,
                                  application=dd_source.application, auth_headers=dd_source.auth_headers)
    return ArtifactDownload(source=chart_source, local_target_path=str(dd_path.parent / CHART_ARCHIVE_NAME))


def _download_charts(chart_artifacts: list[ArtifactDownload], env_creds: dict, providers: dict | None = None) -> None:
    targets = [UrlTarget(application=chart_artifact.source.application, url=chart_artifact.source.source_url,
                         target_path=chart_artifact.local_target_path) for chart_artifact in chart_artifacts]
    try:
        download_urls(targets, env_creds=env_creds, providers=providers)
    except UrlDownloadError as e:
        raise ValueError(f"App chart was not downloaded from {e.url}") from None


def extract_charts(chart_artifacts: list[ArtifactDownload]) -> None:
    for chart_artifact in chart_artifacts:
        chart_path = Path(chart_artifact.local_target_path)
        unpack_archive(str(chart_path), str(chart_path.parent / CHART_DIR_NAME))


def download_dd_and_chart_artifacts(
        app_versions: list[str], helm_map_repositories: dict, artifact_coordinate_source: ArtifactCoordinateSource,
        ctx=None, unresolved_app_versions: list[str] | None = None
) -> list[ArtifactDownload]:
    # DD resolution and chart downloads share one provider, and so one connection pool, per registry.
    providers: dict = {}
    dd_artifacts = resolve_dd_artifacts(app_versions, ctx=ctx, providers=providers)

    chart_app_versions = set(app_versions if unresolved_app_versions is None else unresolved_app_versions)
    chart_artifacts = [
        resolve_chart_artifact(dd_artifact, app_version, helm_map_repositories, artifact_coordinate_source)
        for app_version, dd_artifact in zip(app_versions, dd_artifacts)
        if app_version in chart_app_versions
    ]
    env_creds = helper.get_cred_config()
    start_time = time.perf_counter()
    _download_charts(chart_artifacts, env_creds, providers)
    downloaded_at = time.perf_counter()
    logger.info(f"Downloaded {len(chart_artifacts)} app charts: {downloaded_at - start_time:.6f} sec")
    extract_charts(chart_artifacts)
    logger.info(f"Unpacked {len(chart_artifacts)} app charts: {time.perf_counter() - downloaded_at:.6f} sec")
    logger.info(f"Downloaded and unpacked {len(chart_artifacts)} app charts: "
                f"{time.perf_counter() - start_time:.6f} sec")
    return dd_artifacts
