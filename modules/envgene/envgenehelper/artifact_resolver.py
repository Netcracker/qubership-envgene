import json
import os
import tempfile
from typing import Any, Optional

from envgenehelper.registry_models import (Application, ArtifactDownload, ArtifactSource, AuthConfig, MavenConfig,
                                           Provider, Registry, RegistryV2, Repo, RepoType)


class ArtifactNotFoundError(ValueError):
    pass


_URL_PROVIDERS = (Provider.AWS, Provider.GCP, Provider.AZURE)
# Key of the library provider for a plain Maven repository over HTTP: the Maven endpoints of the cloud registries.
MAVEN_HTTP = "maven_http"


def _is_cloud_provider(registry) -> bool:
    auth_config = getattr(registry, "auth_config", None)
    if not auth_config:
        return False
    return any(getattr(ac, "provider", None) in (Provider.AWS, Provider.GCP) for ac in auth_config.values())


def get_repos(registry) -> list[Repo]:
    maven = registry.maven_config
    repos = [
        Repo(value=maven.target_snapshot, type=RepoType.TARGET_SNAPSHOT),
        Repo(value=maven.target_staging, type=RepoType.TARGET_STAGING),
        Repo(value=maven.target_release, type=RepoType.TARGET_RELEASE),
        Repo(value=maven.snapshot_group, type=RepoType.SNAPSHOT_GROUP),
        Repo(value=maven.release_group, type=RepoType.RELEASE_GROUP),
    ]
    if _is_cloud_provider(registry):
        return [repo for repo in repos if repo.value] or [Repo(value="", type=RepoType.REPOSITORY_NAME)]
    return repos


def get_repo_pointer(repo_value: str, registry) -> Optional[RepoType]:
    return next((repo.type for repo in get_repos(registry) if repo.value == repo_value), None)


def ordered_repository_values(registry) -> list[str]:
    return [repo.value for repo in get_repos(registry) if repo.value]


def _request_repositories(registry) -> Optional[list[str]]:
    return ordered_repository_values(registry) or None


def artifact_source_from(application: Application, repository_key: Optional[str], resolved_url: str,
                         resolved_version: Optional[str] = None) -> ArtifactSource:
    repository_key = repository_key or ""
    repository = Repo(value=repository_key, type=get_repo_pointer(repository_key, application.registry)
                      or RepoType.REPOSITORY_NAME)
    return ArtifactSource(
        source_url=resolved_url,
        application=application,
        repository=repository,
        resolved_version=resolved_version,
    )


def read_json(provider, resource_url: str) -> Any:
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    try:
        provider.download_artifact(resource_url=resource_url, local_path=path)
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def _auth_config_for(registry) -> AuthConfig:
    key = registry.maven_config.auth_config
    auth_configs = registry.auth_config
    if key not in auth_configs:
        raise ValueError(f"AuthConfig '{key}' not found in registry '{registry.name}'. Available: {list(auth_configs)}")
    return auth_configs[key]


def _artifact_provider_classes() -> dict:
    from qubership_pipelines_common_library.v2.artifacts_finder.providers.artifactory import ArtifactoryProvider
    from qubership_pipelines_common_library.v2.artifacts_finder.providers.maven_http import MavenHttpProvider
    from qubership_pipelines_common_library.v2.artifacts_finder.providers.nexus import NexusProvider

    return {
        Provider.NEXUS: NexusProvider,
        Provider.ARTIFACTORY: ArtifactoryProvider,
        MAVEN_HTTP: MavenHttpProvider,
    }


def _resolve_basic_credentials(auth_cfg: AuthConfig, env_creds: Optional[dict]) -> tuple[Optional[str], Optional[str]]:
    from envgenehelper.creds_helper import get_cred_data

    if auth_cfg.auth_method == "anonymous":
        return None, None
    cred_data = get_cred_data(auth_cfg.credentials_id, env_creds or {})
    username, password = cred_data.get("username"), cred_data.get("password")
    if not username or not password:
        raise ValueError("Self-hosted basic auth requires both username and password in credentials")
    return username, password


def _cloud_provider(registry: RegistryV2, registry_url: str, repositories: list[str], env_creds: Optional[dict]):
    from envgenehelper import registry_auth

    headers = registry_auth.resolve_v2_auth_headers(registry, env_creds or {})
    token = headers["Authorization"].removeprefix("Bearer ") if headers else None
    # The cloud registries are read through their Maven endpoint, by the Maven layout: no search API, as
    # artifact_searcher did. Without repositories, registry_url itself is the one repository.
    return _artifact_provider_classes()[MAVEN_HTTP](
        registry_url=registry_url,
        token=token,
        repositories=repositories or None,
    )


def _v1_credentials(registry: Registry, env_creds: Optional[dict]) -> tuple[Optional[str], Optional[str]]:
    from envgenehelper.creds_helper import get_cred_data

    if not registry.credentials_id:
        return None, None
    cred_data = get_cred_data(registry.credentials_id, env_creds or {})
    return cred_data.get("username"), cred_data.get("password")


def _build_v1_provider(registry: Registry, env_creds: Optional[dict]):
    domain = registry.maven_config.repository_domain_name.rstrip("/")
    provider_kind = Provider.NEXUS if MavenConfig.is_nexus(f"{domain}/") else Provider.ARTIFACTORY
    username, password = _v1_credentials(registry, env_creds)
    return _artifact_provider_classes()[provider_kind](
        registry_url=domain,
        username=username,
        password=password,
        repositories=ordered_repository_values(registry),
    )


def build_provider(registry, env_creds: Optional[dict] = None):
    if isinstance(registry, Registry):
        return _build_v1_provider(registry, env_creds)
    auth_cfg = _auth_config_for(registry)
    if auth_cfg.provider in (Provider.NEXUS, Provider.ARTIFACTORY):
        username, password = _resolve_basic_credentials(auth_cfg, env_creds)
        # The search API path is appended to registry_url, so the trailing slash MavenConfigV2 adds is dropped.
        return _artifact_provider_classes()[auth_cfg.provider](
            registry_url=registry.maven_config.repository_domain_name.rstrip("/"),
            username=username,
            password=password,
            repositories=ordered_repository_values(registry),
        )

    if auth_cfg.provider in _URL_PROVIDERS:
        repositories = ordered_repository_values(registry)
        provider = _cloud_provider(registry, registry.maven_config.repository_domain_name, repositories, env_creds)
        if auth_cfg.provider is Provider.AZURE and not repositories:
            raise ArtifactNotFoundError(f"Registry '{registry.name}' has no repository configured")
        return provider

    raise ValueError(f"Unsupported provider '{auth_cfg.provider.value}'")


def _artifact_finder(provider):
    from qubership_pipelines_common_library.v2.artifacts_finder.artifact_finder import ArtifactFinder

    return ArtifactFinder(artifact_provider=provider)


def _find_first_url(finder, application: Application, version: str, extension: str) -> str:
    urls = finder.find_artifact_urls(
        group_id=application.group_id,
        artifact_id=application.artifact_id,
        version=version,
        extension=extension,
        latest=True,
        repositories=_request_repositories(application.registry),
    )
    if not urls:
        raise ArtifactNotFoundError(
            f"No artifact found for {application.group_id}:{application.artifact_id}:{version}")
    return urls[0]


def download_url(application: Application, url: str, target_path: str, env_creds: Optional[dict] = None) -> str:
    from qubership_pipelines_common_library.v2.artifacts_finder.model.artifact_provider import ArtifactProviderError

    provider = build_provider(application.registry, env_creds)
    try:
        _artifact_finder(provider).download_artifact(url, target_path)
    except ArtifactProviderError as error:
        raise ValueError(f"Download of {url} failed: {error}") from error
    return target_path


def read_json_application(application: Application, version: str, extension: str = "json",
                          env_creds: Optional[dict] = None) -> Any:
    provider = build_provider(application.registry, env_creds)
    url = _find_first_url(_artifact_finder(provider), application, version, extension)
    return read_json(provider, url)


def _download_one(provider, group_id: str, artifact_id: str, version: str, extension: str,
                  repositories: Optional[list[str]], download_dir: str, target_name: Optional[str] = None):
    from qubership_pipelines_common_library.v2.artifacts_finder.model.artifact import Artifact
    from qubership_pipelines_common_library.v2.artifacts_finder.model.artifact_request import ArtifactRequest
    from qubership_pipelines_common_library.v2.artifacts_finder.model.bulk_download_report import BulkDownloadStatus

    artifact = Artifact(group_id=group_id, artifact_id=artifact_id, version=version, extension=extension)
    request = ArtifactRequest(artifact=artifact, repositories=repositories, target_path=target_name)
    report = _artifact_finder(provider).download_artifacts_sync([request], download_dir=download_dir)
    result = report.results[0]
    coordinates = f"{group_id}:{artifact_id}:{version}"
    if result.status == BulkDownloadStatus.NOT_FOUND:
        raise ArtifactNotFoundError(f"Artifact {coordinates} not found: {getattr(result, 'error', None)}")
    if result.status != BulkDownloadStatus.DOWNLOADED or not result.resolved_url:
        raise ValueError(
            f"Artifact {coordinates} not downloaded (status {getattr(result, 'status', None)}): "
            f"{getattr(result, 'error', None)}")
    return result.resolved_url, result.repository, result.resolved_version, result.local_path


def _bulk_download_one(provider, application: Application, version: str, extension: str, download_dir: str,
                       target_name: Optional[str] = None):
    return _download_one(provider, application.group_id, application.artifact_id, version, extension,
                         _request_repositories(application.registry), download_dir, target_name)


def resolve_and_download(application: Application, version: str, extension: str, target_dir: str,
                         env_creds: Optional[dict] = None, target_name: Optional[str] = None) -> ArtifactDownload:
    provider = build_provider(application.registry, env_creds)
    url, repository_key, resolved_version, local_path = _bulk_download_one(
        provider, application, version, extension, target_dir, target_name)
    source = artifact_source_from(application, repository_key, url, resolved_version)
    return ArtifactDownload(source=source, local_target_path=str(local_path))


def _repository_provider(repository_url: str, application: Optional[Application], credentials: Optional[tuple],
                         env_creds: Optional[dict]):
    if application is not None and isinstance(application.registry, Registry):
        credentials = _v1_credentials(application.registry, env_creds)
        application = None
    if application is not None:
        auth_cfg = _auth_config_for(application.registry)
        if auth_cfg.provider in _URL_PROVIDERS:
            return _cloud_provider(application.registry, repository_url, [], env_creds), None
        provider_kind = auth_cfg.provider
        credentials = _resolve_basic_credentials(auth_cfg, env_creds)
    base, name = repository_url.rstrip("/").rsplit("/", 1)
    if application is None:
        provider_kind = Provider.NEXUS if MavenConfig.is_nexus(f"{base}/") else Provider.ARTIFACTORY
    if provider_kind is Provider.NEXUS:
        # The Nexus search API sits at the server root, not under /repository; the content path is the same either way.
        base = base.removesuffix("/repository")
    username, password = credentials or (None, None)
    provider = _artifact_provider_classes()[provider_kind](
        registry_url=base, username=username, password=password, repositories=[name])
    return provider, [name]


def resolve_in_repository(repository_url: str, group_id: str, artifact_id: str, version: str, extension: str,
                          target_dir: str, application: Optional[Application] = None,
                          credentials: Optional[tuple] = None, env_creds: Optional[dict] = None):
    provider, repositories = _repository_provider(repository_url, application, credentials, env_creds)
    url, _, resolved_version, local_path = _download_one(
        provider, group_id, artifact_id, version, extension, repositories, target_dir)
    return url, resolved_version, str(local_path)
