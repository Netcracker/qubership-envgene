import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from envgene.instance import artifact_resolver
from envgene.instance.artifact_resolver import (
    ArtifactNotFoundError,
    artifact_source_from,
    build_provider,
    download_url,
    get_repos,
    get_repo_pointer,
    ordered_repository_values,
    read_json,
    read_json_application,
    resolve_and_download,
    resolve_in_repository,
)
from envgene.instance.registry_models import (Application, AuthConfig, MavenConfig, MavenConfigV2, Provider, Registry,
                                           RegistryV2, RepoType)


def _registry(auth_config=None, **maven_kwargs):
    maven_kwargs.setdefault("repository_domain_name", "https://registry.example.com")
    return RegistryV2(
        name="reg",
        auth_config=auth_config or {},
        maven_config=MavenConfigV2(auth_config="maven-auth", **maven_kwargs),
    )


def test_self_hosted_repos_keep_declared_order():
    registry = _registry(
        target_snapshot="snap",
        target_staging="stag",
        target_release="rel",
        snapshot_group="snapgroup",
        release_group="relgroup",
    )
    assert [repo.value for repo in get_repos(registry)] == ["snap", "stag", "rel", "snapgroup", "relgroup"]
    assert [repo.type for repo in get_repos(registry)] == [
        RepoType.TARGET_SNAPSHOT,
        RepoType.TARGET_STAGING,
        RepoType.TARGET_RELEASE,
        RepoType.SNAPSHOT_GROUP,
        RepoType.RELEASE_GROUP,
    ]


def test_cloud_provider_keeps_only_set_repos():
    registry = _registry(
        auth_config={"maven-auth": AuthConfig(provider=Provider.AWS, auth_method="secret", credentials_id="c",
                                              aws_region="r")},
        target_release="",
        snapshot_group="",
        release_group="relgroup",
    )
    assert [(repo.value, repo.type) for repo in get_repos(registry)] == [("relgroup", RepoType.RELEASE_GROUP)]


def test_cloud_provider_with_no_repo_falls_back_to_repository_name():
    registry = _registry(
        auth_config={"maven-auth": AuthConfig(provider=Provider.GCP, auth_method="service_account",
                                              credentials_id="c")}
    )
    assert [(repo.value, repo.type) for repo in get_repos(registry)] == [("", RepoType.REPOSITORY_NAME)]


def test_repo_pointer_maps_value_to_type():
    registry = _registry(target_release="rel", release_group="relgroup")
    assert get_repo_pointer("rel", registry) == RepoType.TARGET_RELEASE
    assert get_repo_pointer("relgroup", registry) == RepoType.RELEASE_GROUP
    assert get_repo_pointer("absent", registry) is None


def test_ordered_repository_values_drops_empty():
    registry = _registry(target_snapshot="snap", target_release="", release_group="relgroup")
    assert ordered_repository_values(registry) == ["snap", "relgroup"]


def _application(**maven_kwargs):
    return Application(name="app", artifact_id="artifact", group_id="com.example", registry=_registry(**maven_kwargs))


def test_artifact_source_maps_matched_repository_to_its_slot():
    app = _application(target_release="rel", release_group="relgroup")
    source = artifact_source_from(app, "rel", "https://registry.example.com/rel/com/example/artifact/1.2.3/artifact-1.2.3.jar", "1.2.3")
    assert source.repository.value == "rel"
    assert source.repository.type is RepoType.TARGET_RELEASE
    assert source.resolved_version == "1.2.3"
    assert source.application is app


def test_artifact_source_cloud_empty_key_maps_to_repository_name():
    app = Application(
        name="app",
        artifact_id="artifact",
        group_id="com.example",
        registry=_registry(
            auth_config={"maven-auth": AuthConfig(provider=Provider.AWS, auth_method="secret",
                                                  credentials_id="c", aws_region="r")}
        ),
    )
    source = artifact_source_from(app, "", "domain/repo/ns/pkg/1.0.0/asset", "1.0.0")
    assert source.repository.type is RepoType.REPOSITORY_NAME


def test_artifact_source_unmatched_key_falls_back_to_repository_name():
    app = _application(target_release="rel", release_group="relgroup")
    source = artifact_source_from(app, "aws-codeartifact-repo", "domain/repo/pkg/1.0.0/asset", "1.0.0")
    assert source.repository.value == "aws-codeartifact-repo"
    assert source.repository.type is RepoType.REPOSITORY_NAME


class _FakeDownloadProvider:
    def __init__(self, payload: str):
        self._payload = payload
        self.written_path = None

    def download_artifact(self, resource_url, local_path, **kwargs):
        self.written_path = local_path
        with open(local_path, "w", encoding="utf-8") as file:
            file.write(self._payload)


def test_read_json_downloads_then_parses_and_cleans_up():
    import os

    provider = _FakeDownloadProvider('{"sd": [1, 2, 3]}')
    assert read_json(provider, "https://registry.example/solution-descriptor.json") == {"sd": [1, 2, 3]}
    assert provider.written_path is not None
    assert not os.path.exists(provider.written_path)


def _fake_provider_classes(captured):
    def factory():
        def make(name):
            def construct(**kwargs):
                captured.update(kwargs)
                captured["provider"] = name
                return name.upper()
            return construct
        return {
            Provider.NEXUS: make("nexus"),
            Provider.ARTIFACTORY: make("artifactory"),
            Provider.AWS: make("aws"),
            Provider.GCP: make("gcp"),
            artifact_resolver.MAVEN_HTTP: make("maven_http"),
        }
    return factory


def test_build_provider_nexus_basic_auth_coordinates(monkeypatch):
    captured = {}
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes(captured))
    monkeypatch.setattr(artifact_resolver, "_resolve_basic_credentials", lambda ac, ec: ("user", "pass"))
    registry = _registry(
        auth_config={"maven-auth": AuthConfig(provider=Provider.NEXUS, auth_method="user_pass", credentials_id="c")},
        target_release="rel", snapshot_group="snapg",
    )

    provider = build_provider(registry, {})

    assert provider == "NEXUS"
    assert captured["provider"] == "nexus"
    assert captured["registry_url"] == "https://registry.example.com"
    assert captured["username"] == "user" and captured["password"] == "pass"
    assert captured["repositories"] == ["rel", "snapg"]


@pytest.mark.parametrize("kind", [Provider.NEXUS, Provider.ARTIFACTORY])
def test_build_provider_self_hosted_anonymous_needs_no_credentials(monkeypatch, kind):
    captured = {}
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes(captured))
    registry = _registry(
        auth_config={"maven-auth": AuthConfig(provider=kind, auth_method="anonymous")}, target_release="rel")

    build_provider(registry, {})

    assert captured["provider"] == kind.value
    assert captured["username"] is None and captured["password"] is None
    assert captured["repositories"] == ["rel"]


def test_build_provider_gcp_without_secret_names_the_field():
    registry = _registry(auth_config={"maven-auth": AuthConfig(
        provider=Provider.GCP, auth_method="service_account", credentials_id="c",
        gcp_reg_project="p", gcp_region="r")})

    with pytest.raises(ValueError, match="secret"):
        build_provider(registry, {"c": {"type": "secret", "data": {}}})


_CLOUD_CREDS = {"c": {"type": "usernamePassword", "data": {"username": "key-id", "password": "key-secret"}}}


def _cloud_token(monkeypatch, provider, method, token):
    from envgene.instance import registry_auth

    monkeypatch.setitem(registry_auth._PROVIDER_HANDLERS, (provider, method),
                        lambda auth_cfg, cred_data: {"Authorization": f"Bearer {token}"})


def test_build_provider_cloud_resolves_target_repositories_with_bearer_token(monkeypatch):
    captured = {}
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes(captured))
    _cloud_token(monkeypatch, Provider.AWS, "secret", "aws-token")
    registry = _registry(
        repository_domain_name="https://dom-111.d.codeartifact.r.amazonaws.com/maven/",
        target_snapshot="snap", target_release="rel",
        auth_config={"maven-auth": AuthConfig(provider=Provider.AWS, auth_method="secret", credentials_id="c",
                                              aws_region="r", aws_domain="dom")})

    build_provider(registry, _CLOUD_CREDS)

    assert captured["provider"] == "maven_http"
    assert captured["registry_url"] == "https://dom-111.d.codeartifact.r.amazonaws.com/maven/"
    assert captured["token"] == "aws-token"
    assert captured["repositories"] == ["snap", "rel"]


def test_build_provider_cloud_without_target_repositories_resolves_under_the_registry_url(monkeypatch):
    captured = {}
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes(captured))
    _cloud_token(monkeypatch, Provider.GCP, "service_account", "gcp-token")
    registry = _registry(
        repository_domain_name="https://europe-west1-maven.pkg.dev/proj/maven-repo",
        auth_config={"maven-auth": AuthConfig(provider=Provider.GCP, auth_method="service_account",
                                              credentials_id="c")})

    build_provider(registry, _CLOUD_CREDS)

    assert captured["provider"] == "maven_http"
    assert captured["registry_url"] == "https://europe-west1-maven.pkg.dev/proj/maven-repo/"
    assert captured["token"] == "gcp-token"
    assert captured["repositories"] is None


def test_build_provider_anonymous_cloud_registry_sends_no_token(monkeypatch):
    captured = {}
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes(captured))
    registry = _registry(target_release="rel", auth_config={"maven-auth": AuthConfig(
        provider=Provider.GCP, auth_method="anonymous")})

    build_provider(registry, {})

    assert captured["provider"] == "maven_http"
    assert captured["token"] is None


def test_resolve_and_download_cloud_without_target_repositories_requests_no_repository_keys(monkeypatch):
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes({}))
    _cloud_token(monkeypatch, Provider.GCP, "service_account", "gcp-token")
    captured = _fake_library_models(monkeypatch, _downloaded())
    registry = _registry(auth_config={"maven-auth": AuthConfig(
        provider=Provider.GCP, auth_method="service_account", credentials_id="c")})
    app = Application(name="app", artifact_id="artifact", group_id="com.example", registry=registry)

    resolve_and_download(app, "1.0", "json", "/tmp", env_creds=_CLOUD_CREDS)

    assert captured["request"]["repositories"] is None


def test_find_first_url_without_repositories_requests_none():
    finder = _FakeFinder(["https://europe-west1-maven.pkg.dev/proj/maven-repo/a.json"])
    registry = _registry(auth_config={"maven-auth": AuthConfig(
        provider=Provider.GCP, auth_method="service_account", credentials_id="c")})
    app = Application(name="app", artifact_id="artifact", group_id="com.example", registry=registry)

    artifact_resolver._find_first_url(finder, app, "1.0", "json")

    assert finder.last_find_kwargs["repositories"] is None


def test_build_provider_azure_oauth2_without_tenant_names_the_field():
    registry = _registry(auth_config={"maven-auth": AuthConfig(
        provider=Provider.AZURE, auth_method="oauth2", credentials_id="c")})
    with pytest.raises(ValueError, match="azureTenantId"):
        build_provider(registry, _CLOUD_CREDS)


class _FakeFinder:
    def __init__(self, urls, payload=None):
        self.urls = urls
        self._payload = payload
        self.last_find_kwargs = None
        self.downloaded = []

    def find_artifact_urls(self, **kwargs):
        self.last_find_kwargs = kwargs
        return self.urls

    def download_artifact(self, resource_url, local_path, artifact=None):
        self.downloaded.append((resource_url, str(local_path)))
        if self._payload is not None:
            with open(local_path, "w", encoding="utf-8") as file:
                file.write(self._payload)


def _nexus_application(**maven_kwargs):
    registry = _registry(
        auth_config={"maven-auth": AuthConfig(provider=Provider.NEXUS, auth_method="user_pass", credentials_id="c")},
        **maven_kwargs)
    return Application(name="app", artifact_id="artifact", group_id="com.example", registry=registry)


def _stub_nexus_provider(monkeypatch):
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes",
                        lambda: {Provider.NEXUS: (lambda **kw: object())})
    monkeypatch.setattr(artifact_resolver, "_resolve_basic_credentials", lambda ac, ec: ("u", "p"))


def test_find_first_url_uses_ordered_repositories():
    finder = _FakeFinder(["https://reg/rel/com/example/artifact/1.2.3/artifact-1.2.3.json"])
    app = _nexus_application(target_release="rel")

    url = artifact_resolver._find_first_url(finder, app, "1.2.3", "json")

    assert url == "https://reg/rel/com/example/artifact/1.2.3/artifact-1.2.3.json"
    assert finder.last_find_kwargs["repositories"] == ["rel"]
    assert finder.last_find_kwargs["group_id"] == "com.example"
    assert finder.last_find_kwargs["latest"] is True
    assert finder.last_find_kwargs["first_match"] is True


def test_find_first_url_not_found_names_the_coordinates():
    app = _nexus_application(target_release="rel")

    with pytest.raises(ArtifactNotFoundError, match="com.example:artifact:9.9.9"):
        artifact_resolver._find_first_url(_FakeFinder([]), app, "9.9.9", "json")


def test_read_json_application_downloads_then_parses(monkeypatch):
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes",
                        lambda: {Provider.NEXUS: (lambda **kw: _FakeDownloadProvider('{"sd": [7]}'))})
    monkeypatch.setattr(artifact_resolver, "_resolve_basic_credentials", lambda ac, ec: ("u", "p"))
    monkeypatch.setattr(artifact_resolver, "_artifact_finder", lambda provider: _FakeFinder(["https://reg/sd.json"]))
    app = _nexus_application(target_release="rel")

    assert read_json_application(app, version="1.0.0", env_creds={}) == {"sd": [7]}


def test_resolve_and_download_maps_metadata_to_artifact_source(monkeypatch):
    _stub_nexus_provider(monkeypatch)
    monkeypatch.setattr(
        artifact_resolver, "_bulk_download_one",
        lambda provider, app, version, ext, download_dir, target_name:
        ("https://reg/rel/com/example/artifact/1.2.3/artifact-1.2.3.json", "rel", "1.2.3", "/tmp/dd.json"))
    app = _nexus_application(target_release="rel")

    download = resolve_and_download(app, version="1.2.3", extension="json", target_dir="/tmp", env_creds={})

    assert download.local_target_path == "/tmp/dd.json"
    assert download.source.source_url == "https://reg/rel/com/example/artifact/1.2.3/artifact-1.2.3.json"
    assert download.source.repository.value == "rel"
    assert download.source.repository.type is RepoType.TARGET_RELEASE
    assert download.source.resolved_version == "1.2.3"
    assert download.source.application is app


def test_resolve_and_download_propagates_missing_artifact(monkeypatch):
    _stub_nexus_provider(monkeypatch)

    def boom(provider, app, version, ext, download_dir, target_name):
        raise ValueError("not found")

    monkeypatch.setattr(artifact_resolver, "_bulk_download_one", boom)
    app = _nexus_application(target_release="rel")

    with pytest.raises(ValueError):
        resolve_and_download(app, version="9.9.9", extension="json", target_dir="/tmp", env_creds={})


def test_bulk_download_one_requests_ordered_repositories_and_reports_metadata(monkeypatch):
    import sys
    from types import ModuleType

    class _Status:
        DOWNLOADED = "downloaded"
        NOT_FOUND = "not_found"

    class _Result:
        status = "downloaded"
        succeeded = True
        resolved_url = "https://reg/rel/a-1.2.3.json"
        repository = "rel"
        resolved_version = "1.2.3-20240101.1"
        local_path = "/tmp/a.json"

    class _Report:
        results = [_Result()]

    captured = {}

    class _FakeArtifact:
        def __init__(self, **kwargs):
            captured["artifact"] = kwargs

    class _FakeRequest:
        def __init__(self, **kwargs):
            captured["request"] = kwargs

    class _FakeFinderSync:
        def download_artifacts_sync(self, requests, download_dir, failfast=False, **kwargs):
            captured["download_dir"] = download_dir
            captured["failfast"] = failfast
            captured["first_match"] = kwargs.get("first_match")
            return _Report()

    artifact_mod = ModuleType("artifact"); artifact_mod.Artifact = _FakeArtifact
    request_mod = ModuleType("artifact_request"); request_mod.ArtifactRequest = _FakeRequest
    report_mod = ModuleType("bulk_download_report"); report_mod.BulkDownloadStatus = _Status
    base = "qubership_pipelines_common_library.v2.artifacts_finder.model"
    monkeypatch.setitem(sys.modules, base + ".artifact", artifact_mod)
    monkeypatch.setitem(sys.modules, base + ".artifact_request", request_mod)
    monkeypatch.setitem(sys.modules, base + ".bulk_download_report", report_mod)
    monkeypatch.setattr(artifact_resolver, "_artifact_finder", lambda provider: _FakeFinderSync())

    app = _nexus_application(target_release="rel", snapshot_group="snapg")
    url, repository, resolved_version, local_path = artifact_resolver._bulk_download_one(
        object(), app, "1.2.3", "json", "/tmp")

    assert (url, repository, resolved_version, local_path) == (
        "https://reg/rel/a-1.2.3.json", "rel", "1.2.3-20240101.1", "/tmp/a.json")
    assert captured["artifact"] == {"group_id": "com.example", "artifact_id": "artifact",
                                    "version": "1.2.3", "extension": "json"}
    assert captured["request"]["repositories"] == ["rel", "snapg"]
    assert captured["download_dir"] == "/tmp"
    assert captured["first_match"] is True


def test_download_url_downloads_a_known_url_to_path(tmp_path, monkeypatch):
    _stub_nexus_provider(monkeypatch)
    finder = _FakeFinder([], payload="chart-bytes")
    monkeypatch.setattr(artifact_resolver, "_artifact_finder", lambda provider: finder)
    app = _nexus_application(target_release="rel")
    target = tmp_path / "chart.tgz"

    result = download_url(app, "https://reg/charts/app-1.0.0.tgz", str(target), env_creds={})

    assert result == str(target)
    assert finder.downloaded == [("https://reg/charts/app-1.0.0.tgz", str(target))]
    assert target.read_text(encoding="utf-8") == "chart-bytes"


def _fake_library_models(monkeypatch, result):
    import sys
    from types import ModuleType

    class _Status:
        DOWNLOADED = "downloaded"
        NOT_FOUND = "not_found"
        FAILED = "failed"

    class _Report:
        results = [result]

    captured = {}

    class _FakeArtifact:
        def __init__(self, **kwargs):
            captured["artifact"] = kwargs

    class _FakeRequest:
        def __init__(self, **kwargs):
            captured["request"] = kwargs

    class _FakeFinderSync:
        def download_artifacts_sync(self, requests, download_dir, **kwargs):
            captured["download_dir"] = download_dir
            return _Report()

    artifact_mod = ModuleType("artifact"); artifact_mod.Artifact = _FakeArtifact
    request_mod = ModuleType("artifact_request"); request_mod.ArtifactRequest = _FakeRequest
    report_mod = ModuleType("bulk_download_report"); report_mod.BulkDownloadStatus = _Status
    base = "qubership_pipelines_common_library.v2.artifacts_finder.model"
    monkeypatch.setitem(sys.modules, base + ".artifact", artifact_mod)
    monkeypatch.setitem(sys.modules, base + ".artifact_request", request_mod)
    monkeypatch.setitem(sys.modules, base + ".bulk_download_report", report_mod)
    monkeypatch.setattr(artifact_resolver, "_artifact_finder", lambda provider: _FakeFinderSync())
    return captured


class _Outcome:
    def __init__(self, status, resolved_url=None, repository=None, resolved_version=None, local_path=None):
        self.status = status
        self.resolved_url = resolved_url
        self.repository = repository
        self.resolved_version = resolved_version
        self.local_path = local_path
        self.error = "reason"


def test_resolve_and_download_saves_under_the_requested_file_name(monkeypatch):
    _stub_nexus_provider(monkeypatch)
    captured = _fake_library_models(monkeypatch, _downloaded())
    app = _nexus_application(target_release="rel")

    resolve_and_download(app, "1.0", "json", "/tmp", target_name="dd.json")

    assert captured["request"]["target_path"] == "dd.json"


def test_bulk_download_one_not_found_raises_artifact_not_found(monkeypatch):
    _fake_library_models(monkeypatch, _Outcome("not_found"))
    app = _nexus_application(target_release="rel")

    with pytest.raises(ArtifactNotFoundError) as error:
        artifact_resolver._bulk_download_one(object(), app, "1.2.3", "json", "/tmp")
    assert "com.example:artifact:1.2.3" in str(error.value)
    assert "reason" in str(error.value)


def test_bulk_download_one_failed_raises_plain_error(monkeypatch):
    _fake_library_models(monkeypatch, _Outcome("failed"))
    app = _nexus_application(target_release="rel")

    with pytest.raises(ValueError) as error:
        artifact_resolver._bulk_download_one(object(), app, "1.2.3", "json", "/tmp")
    assert not isinstance(error.value, ArtifactNotFoundError)
    assert "com.example:artifact:1.2.3" in str(error.value)
    assert "failed" in str(error.value)
    assert "reason" in str(error.value)


def _downloaded(url="https://reg/repository/stg/a.zip", version="1.0-20250101.1"):
    return _Outcome("downloaded", resolved_url=url, repository="stg", resolved_version=version, local_path="/tmp/a.zip")


def test_resolve_in_repository_nexus_url_targets_that_repository(monkeypatch):
    captured_provider = {}
    probed = []
    monkeypatch.setattr(MavenConfig, "is_nexus", staticmethod(lambda url: probed.append(url) or True))
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes(captured_provider))
    captured = _fake_library_models(monkeypatch, _downloaded())

    result = resolve_in_repository("https://nexus.example.com/repository/stg/", "org.x", "tmpl", "1.0-SNAPSHOT", "zip",
                                   "/tmp", credentials=("u", "p"))

    assert captured_provider == {"provider": "nexus", "registry_url": "https://nexus.example.com",
                                 "username": "u", "password": "p", "repositories": ["stg"],
                                 "params": {"max_retries": 3, "timeout": 30}}
    assert captured["request"]["repositories"] == ["stg"]
    assert captured["artifact"] == {"group_id": "org.x", "artifact_id": "tmpl", "version": "1.0-SNAPSHOT",
                                    "extension": "zip"}
    assert result == ("https://reg/repository/stg/a.zip", "1.0-20250101.1", "/tmp/a.zip")
    assert probed == ["https://nexus.example.com/repository/"]


def test_resolve_in_repository_repository_url_that_is_not_nexus_uses_artifactory(monkeypatch):
    captured_provider = {}
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes(captured_provider))
    monkeypatch.setattr(MavenConfig, "is_nexus", staticmethod(lambda url: False))
    _fake_library_models(monkeypatch, _downloaded())

    resolve_in_repository("https://artifactory.example.com/repository/stg", "org.x", "tmpl", "1.0", "zip", "/tmp")

    assert captured_provider["provider"] == "artifactory"
    assert captured_provider["registry_url"] == "https://artifactory.example.com/repository"


def test_resolve_in_repository_other_url_uses_artifactory(monkeypatch):
    captured_provider = {}
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes(captured_provider))
    _fake_library_models(monkeypatch, _downloaded())

    resolve_in_repository("https://artifactory.example.com/mvn.staging", "org.x", "tmpl", "1.0", "zip", "/tmp")

    assert captured_provider == {"provider": "artifactory", "registry_url": "https://artifactory.example.com",
                                 "username": None, "password": None, "repositories": ["mvn.staging"],
                                 "params": {"max_retries": 3, "timeout": 30}}


def test_resolve_in_repository_takes_provider_and_credentials_from_application(monkeypatch):
    captured_provider = {}
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes(captured_provider))
    monkeypatch.setattr(artifact_resolver, "_resolve_basic_credentials", lambda ac, ec: ("app-user", "app-pass"))
    _fake_library_models(monkeypatch, _downloaded())
    app = _nexus_application(target_release="rel")

    resolve_in_repository("https://artifactory.example.com/mvn.staging", "org.x", "tmpl", "1.0", "zip", "/tmp",
                          application=app, env_creds={})

    assert captured_provider["provider"] == "nexus"
    assert captured_provider["registry_url"] == "https://artifactory.example.com"
    assert (captured_provider["username"], captured_provider["password"]) == ("app-user", "app-pass")
    assert captured_provider["repositories"] == ["mvn.staging"]


def test_resolve_in_repository_cloud_registry_resolves_under_the_given_url(monkeypatch):
    captured_provider = {}
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes(captured_provider))
    _cloud_token(monkeypatch, Provider.AWS, "secret", "aws-token")
    captured = _fake_library_models(monkeypatch, _downloaded())
    registry = _registry(target_release="rel", auth_config={"maven-auth": AuthConfig(
        provider=Provider.AWS, auth_method="secret", credentials_id="c", aws_region="us-east-1", aws_domain="dom")})
    app = Application(name="app", artifact_id="artifact", group_id="com.example", registry=registry)

    resolve_in_repository("https://dom-111.d.codeartifact.us-east-1.amazonaws.com/maven/templates/", "org.x", "tmpl",
                          "1.0", "zip", "/tmp", application=app, env_creds=_CLOUD_CREDS)

    assert captured_provider["provider"] == "maven_http"
    assert captured_provider["registry_url"] == "https://dom-111.d.codeartifact.us-east-1.amazonaws.com/maven/templates/"
    assert captured_provider["token"] == "aws-token"
    assert captured["request"]["repositories"] is None


def _v1_registry(credentials_id="cred", domain="https://artifactory.example.com"):
    return Registry(name="reg", credentials_id=credentials_id, maven_config=MavenConfig(
        repository_domain_name=domain, target_snapshot="snap", target_staging="stg", target_release="rel"))


_V1_CREDS = {"cred": {"type": "usernamePassword", "data": {"username": "v1-user", "password": "v1-pass"}}}


def test_build_provider_v1_non_nexus_domain_is_artifactory_with_its_credentials(monkeypatch):
    captured = {}
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes(captured))
    monkeypatch.setattr(MavenConfig, "is_nexus", staticmethod(lambda domain: False))

    build_provider(_v1_registry(), _V1_CREDS)

    assert captured == {"provider": "artifactory", "registry_url": "https://artifactory.example.com",
                        "username": "v1-user", "password": "v1-pass", "repositories": ["snap", "stg", "rel"],
                        "params": {"max_retries": 3, "timeout": 30}}


def test_build_provider_v1_nexus_domain_is_nexus(monkeypatch):
    captured = {}
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes(captured))
    probed = []
    monkeypatch.setattr(MavenConfig, "is_nexus", staticmethod(lambda domain: probed.append(domain) or True))

    build_provider(_v1_registry(domain="https://nexus.example.com/repository"), _V1_CREDS)

    assert probed == ["https://nexus.example.com/repository/"]
    assert captured["provider"] == "nexus"
    assert captured["registry_url"] == "https://nexus.example.com/repository"


def test_build_provider_v1_without_credentials_is_anonymous(monkeypatch):
    captured = {}
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes(captured))
    monkeypatch.setattr(MavenConfig, "is_nexus", staticmethod(lambda domain: False))

    build_provider(_v1_registry(credentials_id=""), {})

    assert (captured["username"], captured["password"]) == (None, None)


def test_resolve_in_repository_v1_application_uses_url_form_and_its_credentials(monkeypatch):
    captured_provider = {}
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes(captured_provider))
    _fake_library_models(monkeypatch, _downloaded())
    app = Application(name="app", artifact_id="artifact", group_id="com.example", registry=_v1_registry())

    resolve_in_repository("https://artifactory.example.com/mvn.staging", "org.x", "tmpl", "1.0", "zip", "/tmp",
                          application=app, env_creds=_V1_CREDS)

    assert captured_provider == {"provider": "artifactory", "registry_url": "https://artifactory.example.com",
                                 "username": "v1-user", "password": "v1-pass", "repositories": ["mvn.staging"],
                                 "params": {"max_retries": 3, "timeout": 30}}


def test_download_url_registry_error_is_a_value_error_naming_the_url(tmp_path, monkeypatch):
    from qubership_pipelines_common_library.v2.artifacts_finder.model.artifact_provider import ArtifactProviderError

    class _FailingFinder:
        def download_artifact(self, url, target_path):
            raise ArtifactProviderError(f"GET {url} -> HTTP 404 Not Found", status_code=404)

    _stub_nexus_provider(monkeypatch)
    monkeypatch.setattr(artifact_resolver, "_artifact_finder", lambda provider: _FailingFinder())
    app = _nexus_application(target_release="rel")

    with pytest.raises(ValueError, match="https://reg/charts/app-1.0.0.tgz"):
        download_url(app, "https://reg/charts/app-1.0.0.tgz", str(tmp_path / "chart.tgz"), env_creds={})


_PARTIAL_CREDS = {"c": {"type": "usernamePassword", "data": {"username": "only-user"}}}


def test_build_provider_self_hosted_without_password_is_rejected(monkeypatch):
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes({}))
    registry = _registry(auth_config={"maven-auth": AuthConfig(
        provider=Provider.NEXUS, auth_method="user_pass", credentials_id="c")})

    with pytest.raises(ValueError, match="username and password"):
        build_provider(registry, _PARTIAL_CREDS)


def test_build_provider_unknown_auth_config_key_names_the_available_keys():
    registry = _registry(auth_config={"other-auth": AuthConfig(
        provider=Provider.NEXUS, auth_method="user_pass", credentials_id="c")})

    with pytest.raises(ValueError, match="maven-auth.*other-auth"):
        build_provider(registry, {})


@pytest.mark.parametrize("provider, method, repository", [
    (Provider.AWS, "assume_role", {"aws_role_arn": "arn:aws:iam::1:role/r", "aws_domain": "dom"}),
    (Provider.GCP, "federation", {"gcp_oidc": {"URL": "https://oidc.example.com"}}),
])
def test_build_provider_cloud_auth_method_not_supported_yet(monkeypatch, provider, method, repository):
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes({}))
    registry = _registry(auth_config={"maven-auth": AuthConfig(
        provider=provider, auth_method=method, credentials_id="c", **repository)})

    with pytest.raises(NotImplementedError, match=method):
        build_provider(registry, _CLOUD_CREDS)


def test_build_provider_aws_secret_without_password_is_rejected(monkeypatch):
    monkeypatch.setattr(artifact_resolver, "_artifact_provider_classes", _fake_provider_classes({}))
    registry = _registry(auth_config={"maven-auth": AuthConfig(
        provider=Provider.AWS, auth_method="secret", credentials_id="c", aws_domain="dom")})

    with pytest.raises(ValueError, match="AWS secret auth"):
        build_provider(registry, _PARTIAL_CREDS)


_CLOUD_DOMAIN = "https://dom-111.d.codeartifact.r.amazonaws.com/maven/"
_CLOUD_PATH = "com/example/artifact/1.0/artifact-1.0.json"


def _cloud_application(provider=Provider.AWS, auth_method="secret", **maven_kwargs):
    auth = AuthConfig(provider=provider, auth_method=auth_method, credentials_id="c", aws_region="r",
                      azure_tenant_id="t")
    return Application(name="app", artifact_id="artifact", group_id="com.example",
                       registry=_registry(repository_domain_name=_CLOUD_DOMAIN, auth_config={"maven-auth": auth},
                                          **maven_kwargs))


def test_resolve_and_download_cloud_without_repositories_through_the_library(monkeypatch, tmp_path):
    import responses

    _cloud_token(monkeypatch, Provider.AWS, "secret", "aws-token")
    url = f"{_CLOUD_DOMAIN}{_CLOUD_PATH}"
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        mock.add(responses.HEAD, url, status=200)
        mock.add(responses.GET, url, body=b'{"name": "dd"}', status=200)

        download = resolve_and_download(_cloud_application(), "1.0", "json", str(tmp_path), _CLOUD_CREDS)

        assert mock.calls[0].request.headers["Authorization"] == "Bearer aws-token"
    assert download.source.source_url == url
    assert download.source.repository.value == ""
    assert download.source.repository.type is RepoType.REPOSITORY_NAME


def test_resolve_and_download_cloud_target_repository_through_the_library(monkeypatch, tmp_path):
    import responses

    _cloud_token(monkeypatch, Provider.GCP, "service_account", "gcp-token")
    url = f"{_CLOUD_DOMAIN}rel/{_CLOUD_PATH}"
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        mock.add(responses.HEAD, url, status=200)
        mock.add(responses.GET, url, body=b'{"name": "dd"}', status=200)

        download = resolve_and_download(_cloud_application(Provider.GCP, "service_account", target_release="rel"),
                                        "1.0", "json", str(tmp_path), _CLOUD_CREDS)

        assert mock.calls[0].request.headers["Authorization"] == "Bearer gcp-token"
    assert download.source.source_url == url
    assert download.source.repository.type is RepoType.TARGET_RELEASE


@pytest.mark.parametrize("target_release", ["", "rel"], ids=["registry-url", "target-repository"])
def test_resolve_and_download_cloud_miss_is_not_found_without_a_search_request(monkeypatch, tmp_path, target_release):
    import responses

    _cloud_token(monkeypatch, Provider.AWS, "secret", "aws-token")
    url = f"{_CLOUD_DOMAIN}{target_release + '/' if target_release else ''}{_CLOUD_PATH}"
    with responses.RequestsMock() as mock:
        mock.add(responses.HEAD, url, status=404)

        with pytest.raises(ArtifactNotFoundError, match="com.example:artifact:1.0"):
            resolve_and_download(_cloud_application(target_release=target_release), "1.0", "json", str(tmp_path),
                                 _CLOUD_CREDS)

        assert [call.request.method for call in mock.calls] == ["HEAD"]


def test_resolve_in_repository_cloud_through_the_library(monkeypatch, tmp_path):
    import responses

    _cloud_token(monkeypatch, Provider.AWS, "secret", "aws-token")
    url = f"{_CLOUD_DOMAIN}{_CLOUD_PATH}"
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        mock.add(responses.HEAD, url, status=200)
        mock.add(responses.GET, url, body=b'{"name": "dd"}', status=200)

        resolved_url, _, _ = resolve_in_repository(_CLOUD_DOMAIN, "com.example", "artifact", "1.0", "json",
                                                   str(tmp_path), application=_cloud_application(),
                                                   env_creds=_CLOUD_CREDS)

        assert mock.calls[0].request.headers["Authorization"] == "Bearer aws-token"
    assert resolved_url == url


def test_resolve_and_download_anonymous_azure_registry_resolves_without_a_token(tmp_path):
    import responses

    url = f"{_CLOUD_DOMAIN}rel/{_CLOUD_PATH}"
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        mock.add(responses.HEAD, url, status=200)
        mock.add(responses.GET, url, body=b'{"name": "dd"}', status=200)

        download = resolve_and_download(_cloud_application(Provider.AZURE, "anonymous", target_release="rel"),
                                        "1.0", "json", str(tmp_path), {})

        assert "Authorization" not in mock.calls[0].request.headers
    assert download.source.source_url == url
    assert download.source.repository.value == "rel"
    assert download.source.repository.type is RepoType.TARGET_RELEASE


def test_resolve_and_download_azure_registry_without_repositories_is_not_found(tmp_path):
    with pytest.raises(ArtifactNotFoundError):
        resolve_and_download(_cloud_application(Provider.AZURE, "anonymous"), "1.0", "json", str(tmp_path), {})


def test_artifact_source_without_a_repository_key_names_no_repository():
    app = _cloud_application()

    source = artifact_source_from(app, None, f"{_CLOUD_DOMAIN}{_CLOUD_PATH}")

    assert source.repository.value == ""
    assert source.repository.type is RepoType.REPOSITORY_NAME


def test_resolve_in_repository_anonymous_azure_registry_resolves_without_a_token(tmp_path):
    import responses

    url = f"{_CLOUD_DOMAIN}{_CLOUD_PATH}"
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        mock.add(responses.HEAD, url, status=200)
        mock.add(responses.GET, url, body=b'{"name": "dd"}', status=200)

        resolved_url, _, _ = resolve_in_repository(_CLOUD_DOMAIN, "com.example", "artifact", "1.0", "json",
                                                   str(tmp_path), application=_cloud_application(
                                                       Provider.AZURE, "anonymous"), env_creds={})

    assert resolved_url == url


def test_build_provider_azure_oauth2_is_not_implemented():
    with pytest.raises(NotImplementedError, match="Azure OAuth2"):
        build_provider(_cloud_application(Provider.AZURE, "oauth2").registry, _CLOUD_CREDS)


_WILDCARD_VERSIONS = ("1.0.0-20261216094059", "1.0.0-20261217101500", "release-26.3-1.0.0-20261218000000")
_ARTIFACTORY = "https://artifactory.example.com/artifactory"
_NEXUS = "https://nexus.example.com"


def _wildcard_application(provider: Provider, url: str) -> Application:
    registry = _registry(repository_domain_name=url, target_release="rel",
                         auth_config={"maven-auth": AuthConfig(provider=provider, auth_method="anonymous")})
    return Application(name="env-templates", artifact_id="env-templates", group_id="com.example", registry=registry)


def _artifact_path(version: str, extension: str) -> str:
    return f"com/example/env-templates/{version}/env-templates-{version}.{extension}"


def _mock_wildcard_search(mock, provider: Provider, extension: str):
    import responses

    if provider is Provider.ARTIFACTORY:
        results = [{"uri": f"{_ARTIFACTORY}/api/storage/rel/{_artifact_path(version, extension)}"}
                   for version in _WILDCARD_VERSIONS]
        mock.add(responses.GET, f"{_ARTIFACTORY}/api/search/gavc", json={"results": results})
        return lambda version: f"{_ARTIFACTORY}/rel/{_artifact_path(version, extension)}"
    items = [{"downloadUrl": f"{_NEXUS}/repository/rel/{_artifact_path(version, extension)}", "repository": "rel",
              "maven2": {"version": version}} for version in _WILDCARD_VERSIONS]
    mock.add(responses.GET, f"{_NEXUS}/service/rest/v1/search/assets", json={"items": items, "continuationToken": None})
    return lambda version: f"{_NEXUS}/repository/rel/{_artifact_path(version, extension)}"


@pytest.mark.parametrize("provider, url", [(Provider.ARTIFACTORY, _ARTIFACTORY), (Provider.NEXUS, _NEXUS)],
                         ids=["artifactory", "nexus"])
@pytest.mark.parametrize("pattern, expected", [
    ("1.0.0-*", "1.0.0-20261217101500"),
    ("release-26.3-1.0.0-*", "release-26.3-1.0.0-20261218000000"),
], ids=["semver-timestamp", "tag-semver-timestamp"])
def test_resolve_and_download_wildcard_version_downloads_the_newest_match(tmp_path, provider, url, pattern, expected):
    import responses

    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        download_url = _mock_wildcard_search(mock, provider, "json")
        mock.add(responses.GET, download_url(expected), body=b'{"name": "dd"}')

        download = resolve_and_download(_wildcard_application(provider, url), pattern, "json", str(tmp_path))

        assert download.source.source_url == download_url(expected)
        assert [call.request.url for call in mock.calls][-1] == download_url(expected)
    assert json.loads(Path(download.local_target_path).read_text()) == {"name": "dd"}


@pytest.mark.parametrize("provider, url", [(Provider.ARTIFACTORY, _ARTIFACTORY), (Provider.NEXUS, _NEXUS)],
                         ids=["artifactory", "nexus"])
def test_read_json_application_wildcard_version_reads_the_newest_match(provider, url):
    import responses

    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        download_url = _mock_wildcard_search(mock, provider, "json")
        mock.add(responses.GET, download_url("1.0.0-20261217101500"), body=b'{"applications": []}')

        content = read_json_application(_wildcard_application(provider, url), "1.0.0-*")

    assert content == {"applications": []}


def test_resolve_in_repository_wildcard_version_downloads_the_newest_match(tmp_path):
    import responses

    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        mock.add(responses.GET, f"{_NEXUS}/service/rest/v1/status", status=200)
        download_url = _mock_wildcard_search(mock, Provider.NEXUS, "zip")
        mock.add(responses.GET, download_url("1.0.0-20261217101500"), body=b"zip")

        url, _, local_path = resolve_in_repository(f"{_NEXUS}/repository/rel", "com.example", "env-templates",
                                                   "1.0.0-*", "zip", str(tmp_path))

    assert url == download_url("1.0.0-20261217101500")
    assert Path(local_path).read_bytes() == b"zip"


@pytest.mark.parametrize("target_release", ["", "rel"], ids=["registry-url", "target-repository"])
def test_resolve_and_download_cloud_wildcard_version_fails_naming_the_artifact(monkeypatch, tmp_path, target_release):
    import responses

    _cloud_token(monkeypatch, Provider.AWS, "secret", "aws-token")
    with responses.RequestsMock() as mock:
        with pytest.raises(ValueError, match="com.example:artifact:1.0.0-\\*") as error:
            resolve_and_download(_cloud_application(target_release=target_release), "1.0.0-*", "json", str(tmp_path),
                                 _CLOUD_CREDS)

        assert [call.request.url for call in mock.calls] == []
    assert "version without wildcards" in str(error.value)


_BULK_NEXUS = "https://nexus.example.com"


def _bulk_nexus_application(name, registry_name="reg", **maven_kwargs):
    maven_kwargs.setdefault("target_snapshot", "snap")
    maven_kwargs.setdefault("target_release", "rel")
    maven_kwargs.setdefault("release_group", "relgroup")
    registry = RegistryV2(
        name=registry_name,
        auth_config={"maven-auth": AuthConfig(provider=Provider.NEXUS, auth_method="anonymous")},
        maven_config=MavenConfigV2(auth_config="maven-auth", repository_domain_name=_BULK_NEXUS, **maven_kwargs),
    )
    return Application(name=name, artifact_id=name, group_id="com.example", registry=registry)


def _nexus_dd_url(repository, name, version):
    return f"{_BULK_NEXUS}/repository/{repository}/com/example/{name}/{version}/{name}-{version}.json"


def _serve_nexus(mock, present: dict[str, str]):
    """Serve a Nexus where `present` maps an artifact URL to its body; any other content URL is a miss."""
    import re
    import responses

    def serve(request):
        if "/service/rest/v1/search/assets" in request.url:
            return 200, {}, '{"items": []}'
        body = present.get(request.url)
        if body is None:
            return 404, {}, ""
        return 200, {}, "" if request.method == "HEAD" else body

    for method in (responses.HEAD, responses.GET):
        mock.add_callback(method, re.compile(".*"), callback=serve)


def test_resolve_and_download_many_keeps_target_order_and_maps_repositories(tmp_path):
    import responses

    one, two = _bulk_nexus_application("one"), _bulk_nexus_application("two")
    present = {_nexus_dd_url("rel", "one", "1.0"): '{"name": "one"}',
               _nexus_dd_url("relgroup", "two", "2.0"): '{"name": "two"}'}
    targets = [artifact_resolver.ArtifactTarget(one, "1.0", str(tmp_path / "one")),
               artifact_resolver.ArtifactTarget(two, "2.0", str(tmp_path / "two"))]
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        _serve_nexus(mock, present)

        downloads = artifact_resolver.resolve_and_download_many(targets, "json", "dd.json", env_creds={})

    assert [download.source.source_url for download in downloads] == list(present)
    assert [download.source.repository.type for download in downloads] == [RepoType.TARGET_RELEASE,
                                                                            RepoType.RELEASE_GROUP]
    assert [download.source.application for download in downloads] == [one, two]
    assert json.loads(Path(downloads[0].local_target_path).read_text()) == {"name": "one"}
    assert downloads[1].local_target_path == str(tmp_path / "two" / "dd.json")


def test_resolve_and_download_many_builds_one_provider_per_registry(monkeypatch, tmp_path):
    import responses

    built = []
    real_build_provider = artifact_resolver.build_provider
    monkeypatch.setattr(artifact_resolver, "build_provider",
                        lambda registry, env_creds=None: built.append(registry.name) or real_build_provider(registry, env_creds))
    apps = [_bulk_nexus_application("one"), _bulk_nexus_application("two"), _bulk_nexus_application("three", registry_name="other")]
    present = {_nexus_dd_url("rel", app.name, "1.0"): "{}" for app in apps}
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        _serve_nexus(mock, present)

        artifact_resolver.resolve_and_download_many(
            [artifact_resolver.ArtifactTarget(app, "1.0", str(tmp_path / app.name)) for app in apps], "json",
            "dd.json", env_creds={})

    assert built == ["reg", "other"]


def test_resolve_and_download_many_requests_a_shared_target_once(tmp_path):
    import responses

    app = _bulk_nexus_application("one")
    url = _nexus_dd_url("rel", "one", "1.0")
    targets = [artifact_resolver.ArtifactTarget(app, "1.0", str(tmp_path))] * 2
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        _serve_nexus(mock, {url: "{}"})

        downloads = artifact_resolver.resolve_and_download_many(targets, "json", "dd.json", env_creds={})

        assert sum(call.request.method == "GET" and call.request.url == url for call in mock.calls) == 1
    assert [download.source.source_url for download in downloads] == [url, url]


def test_resolve_and_download_many_names_every_missing_artifact(tmp_path):
    import responses

    apps = [_bulk_nexus_application("one"), _bulk_nexus_application("two"), _bulk_nexus_application("three")]
    present = {_nexus_dd_url("rel", "two", "1.0"): "{}"}
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        _serve_nexus(mock, present)

        with pytest.raises(ArtifactNotFoundError) as error:
            artifact_resolver.resolve_and_download_many(
                [artifact_resolver.ArtifactTarget(app, "1.0", str(tmp_path / app.name)) for app in apps], "json",
                "dd.json", env_creds={})

    assert error.value.failed_indices == [0, 2]
    assert "2 of 3 artifacts were not downloaded" in str(error.value)
    assert "one:1.0 (com.example:one:1.0)" in str(error.value)
    assert "three:1.0 (com.example:three:1.0)" in str(error.value)
    assert "two:1.0" not in str(error.value)


def test_resolve_and_download_many_failed_download_is_a_plain_error(tmp_path):
    import responses

    app = _bulk_nexus_application("one")
    url = _nexus_dd_url("rel", "one", "1.0")
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        mock.add(responses.HEAD, url, status=200)
        mock.add(responses.GET, url, status=500)
        _serve_nexus(mock, {})

        with pytest.raises(ValueError) as error:
            artifact_resolver.resolve_and_download_many(
                [artifact_resolver.ArtifactTarget(app, "1.0", str(tmp_path))], "json", "dd.json", env_creds={})

    assert not isinstance(error.value, ArtifactNotFoundError)
    assert error.value.failed_indices == [0]
    assert "one:1.0" in str(error.value)


def test_resolve_and_download_many_passes_the_limit_to_the_library(monkeypatch, tmp_path):
    seen = {}

    class _Finder:
        def download_artifacts_sync(self, requests, download_dir, max_workers, first_match=False):
            seen["max_workers"] = max_workers
            seen["first_match"] = first_match
            raise RuntimeError("stop")

    monkeypatch.setattr(artifact_resolver, "_artifact_finder", lambda provider: _Finder())
    apps = [_bulk_nexus_application(f"app{i}") for i in range(3)]
    with pytest.raises(RuntimeError):
        artifact_resolver.resolve_and_download_many(
            [artifact_resolver.ArtifactTarget(app, "1.0", str(tmp_path / app.name)) for app in apps], "json",
            "dd.json", env_creds={}, max_workers=50)

    assert seen["max_workers"] == 3
    assert seen["first_match"] is True


def test_resolve_and_download_many_without_targets_calls_no_registry():
    assert artifact_resolver.resolve_and_download_many([], "json", "dd.json") == []


def test_download_urls_downloads_every_url_with_one_provider_per_registry(monkeypatch, tmp_path):
    import responses

    built = []
    real_build_provider = artifact_resolver.build_provider
    monkeypatch.setattr(artifact_resolver, "build_provider",
                        lambda registry, env_creds=None: built.append(registry.name) or real_build_provider(registry, env_creds))
    apps = [_bulk_nexus_application("one"), _bulk_nexus_application("two"), _bulk_nexus_application("three", registry_name="other")]
    urls = {f"{_BULK_NEXUS}/repository/helm/{app.name}-1.0.0.tgz": app for app in apps}
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        _serve_nexus(mock, {url: app.name for url, app in urls.items()})

        artifact_resolver.download_urls(
            [artifact_resolver.UrlTarget(app, url, str(tmp_path / app.name / "chart.tgz")) for url, app in urls.items()],
            env_creds={})

    assert built == ["reg", "other"]
    assert [(tmp_path / app.name / "chart.tgz").read_text() for app in apps] == ["one", "two", "three"]


def test_download_urls_failure_names_the_url(tmp_path):
    import responses

    app = _bulk_nexus_application("one")
    good, bad = f"{_BULK_NEXUS}/repository/helm/good.tgz", f"{_BULK_NEXUS}/repository/helm/bad.tgz"
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        _serve_nexus(mock, {good: "ok"})

        with pytest.raises(artifact_resolver.UrlDownloadError) as error:
            artifact_resolver.download_urls([artifact_resolver.UrlTarget(app, good, str(tmp_path / "good.tgz")),
                                             artifact_resolver.UrlTarget(app, bad, str(tmp_path / "bad.tgz"))],
                                            env_creds={})

    assert error.value.url == bad
    assert isinstance(error.value, ValueError)


def test_download_urls_without_targets_builds_no_provider(monkeypatch):
    monkeypatch.setattr(artifact_resolver, "build_provider", lambda *args, **kwargs: pytest.fail("built a provider"))
    artifact_resolver.download_urls([])


def test_resolve_and_download_many_sends_every_registry_in_one_call(monkeypatch, tmp_path):
    from types import SimpleNamespace

    calls = []

    class _Finder:
        def download_artifacts_sync(self, requests, download_dir, max_workers, first_match=False):
            calls.append(requests)
            return SimpleNamespace(results=[SimpleNamespace(status="downloaded", resolved_url=f"https://x/{i}.json",
                                                            repository="rel", resolved_version="1.0",
                                                            local_path=request.target_path)
                                            for i, request in enumerate(requests)])

    monkeypatch.setattr(artifact_resolver, "_artifact_finder", lambda provider: _Finder())
    monkeypatch.setattr(artifact_resolver, "build_provider", lambda registry, env_creds=None: f"provider-{registry.name}")
    apps = [_bulk_nexus_application("one", registry_name="first"),
            _bulk_nexus_application("two", registry_name="second"),
            _bulk_nexus_application("three", registry_name="first")]

    downloads = artifact_resolver.resolve_and_download_many(
        [artifact_resolver.ArtifactTarget(app, "1.0", str(tmp_path / app.name)) for app in apps], "json", "dd.json",
        env_creds={})

    assert len(calls) == 1
    assert [request.provider for request in calls[0]] == ["provider-first", "provider-second", "provider-first"]
    assert [download.source.application.name for download in downloads] == ["one", "two", "three"]


def test_download_urls_reuses_providers_of_resolve_and_download_many(monkeypatch, tmp_path):
    import responses

    built = []
    real_build_provider = artifact_resolver.build_provider
    monkeypatch.setattr(artifact_resolver, "build_provider",
                        lambda registry, env_creds=None: built.append(registry.name) or real_build_provider(registry, env_creds))
    app = _bulk_nexus_application("one")
    chart_url = f"{_BULK_NEXUS}/repository/helm/one-1.0.tgz"
    providers = {}
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        _serve_nexus(mock, {_nexus_dd_url("rel", "one", "1.0"): "{}", chart_url: "chart"})

        artifact_resolver.resolve_and_download_many([artifact_resolver.ArtifactTarget(app, "1.0", str(tmp_path))],
                                                    "json", "dd.json", env_creds={}, providers=providers)
        artifact_resolver.download_urls([artifact_resolver.UrlTarget(app, chart_url, str(tmp_path / "chart.tgz"))],
                                        env_creds={}, providers=providers)

    assert built == ["reg"]
    assert (tmp_path / "chart.tgz").read_text() == "chart"


@pytest.mark.parametrize("env_limit,expected", [(None, 3), ("4", 4), ("30", 12)])
def test_download_urls_download_with_few_connections(monkeypatch, tmp_path, env_limit, expected):
    sized = []

    class _Provider:
        def configure_connection_pool(self, workers):
            sized.append(workers)

    class _Finder:
        def download_artifact(self, url, target_path):
            Path(target_path).write_text(url)

    if env_limit:
        monkeypatch.setenv("TCP_CONNECTION_LIMIT", env_limit)
    monkeypatch.setattr(artifact_resolver, "build_provider", lambda registry, env_creds=None: _Provider())
    monkeypatch.setattr(artifact_resolver, "_artifact_finder", lambda provider: _Finder())
    app = _bulk_nexus_application("one")
    targets = [artifact_resolver.UrlTarget(app, f"https://registry.example/{index}.tgz",
                                           str(tmp_path / f"{index}.tgz")) for index in range(12)]

    artifact_resolver.download_urls(targets, env_creds={})

    assert sized == [expected]
    assert len(list(tmp_path.glob("*.tgz"))) == 12


def test_providers_of_several_registries_are_built_at_the_same_time(monkeypatch):
    import threading

    barrier = threading.Barrier(2, timeout=5)

    def build(registry, env_creds=None):
        barrier.wait()  # breaks when the second registry is only built after the first one
        return f"provider-{registry.name}"

    monkeypatch.setattr(artifact_resolver, "build_provider", build)
    providers = {}
    registries = [_bulk_nexus_application("one", registry_name="first").registry,
                  _bulk_nexus_application("two", registry_name="second").registry]

    artifact_resolver._build_providers(registries + registries[:1], {}, providers)

    assert sorted(providers.values()) == ["provider-first", "provider-second"]


def _registry_with_flaky_release_repository():
    """Serve a registry whose `rel` repository answers 503 to the first HEAD and the first GET of the artifact."""
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _answer(self):
            first = (self.command, self.path) not in seen
            seen.append((self.command, self.path))
            if "/rel/" not in self.path:
                status, body = 404, b""
            else:
                status, body = (503, b"") if first else (200, b'{"dd": 1}')
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command == "GET":
                self.wfile.write(body)

        do_GET = do_HEAD = _answer

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen


@pytest.fixture
def flaky_registry():
    server, seen = _registry_with_flaky_release_repository()
    yield f"http://127.0.0.1:{server.server_port}", seen
    server.shutdown()
    server.server_close()


def _flaky_application(kind, url):
    if kind == "v1":
        registry = Registry(name="reg", credentials_id="", maven_config=MavenConfig(
            repository_domain_name=url, target_snapshot="snap", target_staging="", target_release="rel",
            snapshot_group="", release_group=""))
    else:
        registry = _registry(
            repository_domain_name=url, target_snapshot="snap", target_release="rel",
            auth_config={"maven-auth": AuthConfig(provider=kind, auth_method="anonymous")})
    return Application(name="app", artifact_id="artifact", group_id="com.example", registry=registry)


_RETRYING_REGISTRIES = ["v1", Provider.NEXUS, Provider.ARTIFACTORY, Provider.GCP]


@pytest.mark.parametrize("kind", _RETRYING_REGISTRIES)
def test_transient_registry_error_is_retried_by_default(flaky_registry, tmp_path, kind):
    url, seen = flaky_registry

    download = resolve_and_download(_flaky_application(kind, url), "1.0", "json", str(tmp_path / "out"))

    assert json.loads(Path(download.local_target_path).read_text()) == {"dd": 1}
    misses = [request for request in seen if "/snap/" in request[1]]
    assert len(misses) == len(set(misses))


@pytest.mark.parametrize("kind", _RETRYING_REGISTRIES)
def test_zero_max_retries_disables_retries(flaky_registry, tmp_path, monkeypatch, kind):
    monkeypatch.setattr(artifact_resolver, "get_artifact_download_max_retries", lambda: 0)
    url, _ = flaky_registry

    with pytest.raises(ValueError):
        resolve_and_download(_flaky_application(kind, url), "1.0", "json", str(tmp_path / "out"))


@pytest.mark.parametrize("kind", _RETRYING_REGISTRIES)
@pytest.mark.parametrize("backoff, expected", [
    ({}, [0, 1.5, 2.5, 4.5, 8]),
    ({"FACTOR": "3"}, [0, 6.5, 8, 8, 8]),
    ({"FACTOR": "3", "MAX": "20", "JITTER": "0"}, [0, 6, 12, 20, 20]),
    ({"JITTER": "2"}, [0, 3, 4, 6, 8]),
    ({"MAX": "0"}, [0] * 5),
    ({"SCALE": "2"}, [0, 3, 5, 9, 16]),
    ({"SCALE": "0"}, [0] * 5),
    ({"FACTOR": "3", "MAX": "20", "JITTER": "0", "SCALE": "0.5"}, [0, 3, 6, 10, 10]),
])
def test_retry_backoff_and_timeout_reach_the_provider(monkeypatch, kind, backoff, expected):
    for name, value in backoff.items():
        monkeypatch.setenv(f"ARTIFACT_DOWNLOAD_RETRY_BACKOFF_{name}", value)
    monkeypatch.setenv("ARTIFACT_DOWNLOAD_REQUEST_TIMEOUT", "60")
    monkeypatch.setenv("ARTIFACT_DOWNLOAD_MAX_RETRIES", "5")
    monkeypatch.setattr("random.random", lambda: 1)

    provider = build_provider(_flaky_application(kind, "http://127.0.0.1:1").registry)
    retry = provider.get_session().get_adapter("http://127.0.0.1:1").max_retries
    response = SimpleNamespace(status=503, get_redirect_location=lambda: None)
    delays = []
    for _ in range(5):
        retry = retry.increment(method="GET", url="/", response=response)
        delays.append(retry.get_backoff_time())

    assert delays == expected
    assert provider.timeout == 60
