import pytest
from qubership_pipelines_common_library.v2.artifacts_finder.providers.artifactory import ArtifactoryProvider
from qubership_pipelines_common_library.v2.artifacts_finder.utils.maven_direct_resolver import MavenDirectResolver

from dpg.v1.utils.registry import ArtifactoryUtils
from dpg.v1.utils.registry.types import AuthUserPassword, MavenConfig, RegistryInfo, RegistryType
from dpg.v1.utils.data_provider.middleware import UnifiedAppDef

REGISTRY_URL = "https://artifactory.example.com/artifactory"
DD_URL = f"{REGISTRY_URL}/release-repo/org/qubership/app/1.2.3/app-1.2.3.json"


@pytest.mark.unit
def test_release_dd_resolved_by_direct_url_without_gavc_search(monkeypatch):
    def fail_gavc(*args, **kwargs):
        raise AssertionError("gavc search must not be called for exact release coordinates")

    monkeypatch.setattr(ArtifactoryProvider, "_gavc_search", fail_gavc)
    monkeypatch.setattr(MavenDirectResolver, "_exists", lambda self, url, reject_html=False: url == DD_URL)

    registry_info = RegistryInfo(
        url=REGISTRY_URL,
        type=RegistryType.ARTIFACTORY,
        maven_config=MavenConfig(targetRelease="release-repo", targetStaging="", targetSnapshot="snapshot-repo"),
        auth_config=AuthUserPassword(registry_url=REGISTRY_URL, username="user", password="pass"),
    )
    app_info = UnifiedAppDef(name="app", group_id="org.qubership", artifact_id="app",
                             solution_descriptor=False, registry="reg", metadata={})

    url, filename, info, registry_type = ArtifactoryUtils.search_artifacts_on_registry(
        app_name="app", app_version="1.2.3", app_info=app_info,
        artifact_extension="json", registry_info=registry_info,
    )

    assert url == DD_URL
    assert filename == "app-1.2.3.json"
    assert info == {"release_status": True}
    assert registry_type == "targetRelease"
