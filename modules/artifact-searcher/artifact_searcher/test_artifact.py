import asyncio
import os

import pytest
from aiohttp import web
from unittest.mock import patch, Mock

os.environ["DEFAULT_REQUEST_TIMEOUT"] = "0.2"  # for test cases to run quicker
from envgenehelper import registry_models as models
from artifact_searcher.artifact import check_artifact_async
from artifact_searcher.artifact import check_artifact
from artifact_searcher.artifact import resolve_snapshot_version_async
from artifact_searcher.artifact import _retry_with_nexus_url
from artifact_searcher.artifact import get_repos
from artifact_searcher.utils.models import Repo, RepoType
from envgenehelper.registry_models import FileExtension, Provider

TEST_REPO = "https://repo.example.com/repository/"
GROUP_ID = "com.example"
ARTIFACT_ID = "demo"
VERSION = "1.0.0"
TIMESTAMPED_VERSION = "1.0.0-20240702.123456-1"

class MockResponse:
    def __init__(self, status_code):
        self.status_code = status_code

def _create_registry_with_unique_maven_repos():
    mvn_cfg = models.MavenConfig(
        target_snapshot="snapshots",
        target_staging="staging",
        target_release="releases",
        snapshot_group="snapshot-group",
        release_group="release-group",
        repository_domain_name="https://repo.example.com",
    )
    return models.Registry(name="registry", maven_config=mvn_cfg)

def test_get_repos_for_v1_registry():
    registry = _create_registry_with_unique_maven_repos()

    repos = get_repos(registry)

    assert repos == [
        Repo(value="snapshots", type=RepoType.TARGET_SNAPSHOT),
        Repo(value="staging", type=RepoType.TARGET_STAGING),
        Repo(value="releases", type=RepoType.TARGET_RELEASE),
        Repo(value="snapshot-group", type=RepoType.SNAPSHOT_GROUP),
        Repo(value="release-group", type=RepoType.RELEASE_GROUP),
    ]


async def test_snapshot_metadata_without_requested_entry_is_not_success():
    class MockSession:
        def get(self, url):
            class MockResponse:
                status = 200

                async def text(self):
                    return content

                async def __aenter__(self):
                    return self

                async def __aexit__(self, *args):
                    pass

            return MockResponse()

    app = models.Application(
        name="app",
        artifact_id="app",
        group_id="com.example",
        registry=_create_registry_with_unique_maven_repos(),
        solution_descriptor=False,
    )

    content = """
    <metadata>
      <versioning>
        <snapshotVersions>
          <snapshotVersion>
            <classifier></classifier>
            <extension>pom</extension>
            <value>1.0.0-20240702.123456-1</value>
          </snapshotVersion>
        </snapshotVersions>
      </versioning>
    </metadata>
    """

    result = await resolve_snapshot_version_async(
        MockSession(),
        app,
        version="1.0.0-SNAPSHOT",
        repo_value="repo",
        task_id=0,
        stop_artifact_event=asyncio.Event(),
        stop_snapshot_event_for_others=asyncio.Event(),
        extension=FileExtension.JSON,
    )

    assert result is None


@pytest.mark.parametrize("provider", [Provider.AWS, Provider.GCP])
def test_get_repos_for_cloud_provider_uses_configured_targets(provider):
    registry = models.RegistryV2(
        name="registry",
        auth_config={"cloud": models.AuthConfig(provider=provider, auth_method="anonymous")},
        maven_config=models.MavenConfigV2(
            auth_config="cloud",
            repository_domain_name="https://repo.example.com",
            target_snapshot="snapshots",
            target_staging="",
            target_release="releases",
            snapshot_group="",
            release_group="release-group",
        ),
    )

    assert get_repos(registry) == [
        Repo(value="snapshots", type=RepoType.TARGET_SNAPSHOT),
        Repo(value="releases", type=RepoType.TARGET_RELEASE),
        Repo(value="release-group", type=RepoType.RELEASE_GROUP),
    ]


def test_get_repos_for_cloud_provider_without_targets_uses_empty_repository():
    registry = models.RegistryV2(
        name="registry",
        auth_config={"cloud": models.AuthConfig(provider=Provider.AWS, auth_method="anonymous")},
        maven_config=models.MavenConfigV2(
            auth_config="cloud",
            repository_domain_name="https://repo.example.com",
        ),
    )

    assert get_repos(registry) == [
        Repo(value="", type=RepoType.REPOSITORY_NAME),
    ]

@pytest.mark.parametrize(
    "index_path",
    [
        ("/repository/"),
        ("/service/rest/repository/browse/"),
    ],
)
async def test_resolve_snapshot_version(aiohttp_server, index_path, monkeypatch):
    async def maven_metadata_handler(request):
        return web.Response(
            text="""
            <metadata>
              <versioning>
                <snapshotVersions>
                  <snapshotVersion>
                    <classifier></classifier>
                    <extension>pom</extension>
                    <value>1.0.0-20240702.123456-3</value>
                  </snapshotVersion>
                  <snapshotVersion>
                    <classifier>graph</classifier>
                    <extension>json</extension>
                    <value>1.0.0-20240702.123456-2</value>
                  </snapshotVersion>
                  <snapshotVersion>
                    <classifier></classifier>
                    <extension>json</extension>
                    <value>1.0.0-20240702.123456-1</value>
                  </snapshotVersion>
                </snapshotVersions>
              </versioning>
            </metadata>
            """,
            content_type="application/xml",
        )

    app_web = web.Application()
    app_web.router.add_get(f"{index_path}repo/com/example/app/1.0.0-SNAPSHOT/maven-metadata.xml",
                           maven_metadata_handler)
    app_web.router.add_get(f"{index_path}repo/com/example/app/1.0.0-SNAPSHOT/app-1.0.0-20240702.123456-1.json",
                           maven_metadata_handler)
    server = await aiohttp_server(app_web)

    base_url = str(server.make_url("/repository/"))

    if index_path.startswith("/service/rest/"):
        status_url = str(server.make_url("/service/rest/v1/status"))

        def mock_get(url, *args, **kwargs):
            if url == status_url:
                return MockResponse(200)

        monkeypatch.setattr("envgenehelper.registry_models.requests.get", mock_get)

    mvn_cfg = models.MavenConfig(
        target_snapshot="repo",
        target_staging="repo",
        target_release="repo",
        repository_domain_name=base_url
    )
    dcr_cfg = models.DockerConfig(
        snapshot_uri="https://docker.example.com/snapshot",
        staging_uri="https://docker.example.com/staging",
        release_uri="https://docker.example.com/release",
        group_uri="https://docker.example.com/group",
        snapshot_repo_name="snapshot-repo",
        staging_repo_name="staging-repo",
        release_repo_name="release-repo",
        group_name="test-group"
    )
    reg = models.Registry(
        name="registry",
        maven_config=mvn_cfg,
        docker_config=dcr_cfg,
    )
    app = models.Application(
        name="app",
        artifact_id="app",
        group_id="com.example",
        registry=reg,
        solution_descriptor=False,
    )

    result = await check_artifact_async(app, models.FileExtension.JSON, "1.0.0-SNAPSHOT")
    assert result is not None
    assert result.resolved_version == TIMESTAMPED_VERSION
    full_url = result.source_url

    sample_url = f"{base_url.rstrip('/repository/')}{index_path}repo/com/example/app/1.0.0-SNAPSHOT/app-1.0.0-20240702.123456-1.json"
    assert full_url == sample_url, f"expected: {sample_url}, received: {full_url}"

@patch("artifact_searcher.artifact.requests.head")
@patch("artifact_searcher.artifact.create_artifact_name")
@patch("artifact_searcher.artifact.version_to_folder_name")
@patch("artifact_searcher.artifact.ThreadPoolExecutor")
@patch("artifact_searcher.artifact.MavenConfig.is_nexus")
def test_artifact_found(mock_nexus, mock_executor, mock_folder, mock_name, mock_head):

    mock_nexus.return_value = False
    mock_folder.return_value = VERSION
    mock_name.return_value = "demo-1.0.0.zip"

    response = Mock()
    response.status_code = 200
    mock_head.return_value = response

    result = check_artifact(
        TEST_REPO,
        GROUP_ID,
        ARTIFACT_ID,
        VERSION,
        FileExtension.ZIP
    )

    assert result == (
        "https://repo.example.com/repository/com/example/demo/1.0.0/demo-1.0.0.zip"
    )
    mock_executor.assert_not_called()


@patch("artifact_searcher.artifact.requests.head")
@patch("artifact_searcher.artifact.create_artifact_name")
@patch("artifact_searcher.artifact.version_to_folder_name")
@patch("artifact_searcher.artifact.MavenConfig.is_nexus")
def test_artifact_not_found(mock_nexus, mock_folder, mock_name, mock_head):

    mock_nexus.return_value = False
    mock_folder.return_value = VERSION
    mock_name.return_value = "demo-1.0.0.zip"

    response = Mock()
    response.status_code = 404
    mock_head.return_value = response

    result = check_artifact(
        TEST_REPO,
        GROUP_ID,
        ARTIFACT_ID,
        VERSION,
        FileExtension.ZIP
    )

    assert result is None


@patch("artifact_searcher.artifact.requests.head")
@patch("artifact_searcher.artifact.MavenConfig.is_nexus")
def test_timestamped_artifact_found_in_exact_version_folder(mock_nexus, mock_head):
    mock_nexus.return_value = False

    not_found = Mock()
    not_found.status_code = 404
    found = Mock()
    found.status_code = 200
    exact_url = (
        "https://repo.example.com/repository/com/example/demo/"
        "1.0.0-20240702.123456-1/demo-1.0.0-20240702.123456-1.json"
    )

    def mock_head_by_url(url, **_):
        if url == exact_url:
            return found
        return not_found

    mock_head.side_effect = mock_head_by_url

    result = check_artifact(
        TEST_REPO,
        GROUP_ID,
        ARTIFACT_ID,
        TIMESTAMPED_VERSION,
        FileExtension.JSON,
    )

    assert result == exact_url


@patch("artifact_searcher.artifact.requests.head")
@patch("artifact_searcher.artifact.MavenConfig.is_nexus")
def test_timestamped_artifact_not_found_when_all_folders_miss(mock_nexus, mock_head):
    mock_nexus.return_value = False

    response = Mock()
    response.status_code = 404
    mock_head.side_effect = [response, response]

    result = check_artifact(
        TEST_REPO,
        GROUP_ID,
        ARTIFACT_ID,
        TIMESTAMPED_VERSION,
        FileExtension.JSON,
    )

    assert result is None


async def test_retry_with_nexus_url_restores_domain_after_failed_retry(aiohttp_server):

    async def not_found_handler(request):
        return web.Response(status=404)

    app_web = web.Application()
    app_web.router.add_get("/{path_info:.*}", not_found_handler)
    server = await aiohttp_server(app_web)

    base_url = str(server.make_url("/repository/"))

    mvn_cfg = models.MavenConfig(
        target_snapshot="repo",
        target_staging="repo",
        target_release="repo",
        repository_domain_name=base_url,
    )
    dcr_cfg = models.DockerConfig(
        snapshot_uri="https://docker.example.com/snapshot",
        staging_uri="https://docker.example.com/staging",
        release_uri="https://docker.example.com/release",
        group_uri="https://docker.example.com/group",
        snapshot_repo_name="snapshot-repo",
        staging_repo_name="staging-repo",
        release_repo_name="release-repo",
        group_name="test-group",
    )
    reg = models.Registry(name="registry", maven_config=mvn_cfg, docker_config=dcr_cfg)
    app = models.Application(
        name="app", artifact_id="app", group_id="com.example",
        registry=reg, solution_descriptor=False,
    )

    result = await _retry_with_nexus_url(app, "1.0.0-SNAPSHOT", models.FileExtension.ZIP, None)

    assert result is None
    assert app.registry.maven_config.repository_domain_name == base_url, (
        f"domain was mutated to {app.registry.maven_config.repository_domain_name!r} after retry; "
        f"expected original {base_url!r}"
    )


@patch("artifact_searcher.artifact.MavenConfig.is_nexus")
@patch("artifact_searcher.artifact.convert_nexus_repo_url_to_index_view")
def test_nexus_repo_conversion(mock_convert, mock_detect):

    mock_detect.return_value = True
    mock_convert.return_value = "https://nexus.example.com/service/rest/repository/browse/"

    check_artifact(
        TEST_REPO,
        GROUP_ID,
        ARTIFACT_ID,
        VERSION,
        FileExtension.ZIP
    )

    mock_convert.assert_called_once()
