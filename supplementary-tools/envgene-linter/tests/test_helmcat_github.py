from pathlib import Path

import pytest

from envgene_linter.helmcat.app_ver_helper import download_from_artifactory
from envgene_linter.helmcat.helpers.artifactory_downloader import (
    _credentials,
    download_artifact_from_artifactory,
)


def test_github_token_is_used_for_github_packages(monkeypatch):
    monkeypatch.delenv("GITHUB_ACTOR", raising=False)
    monkeypatch.delenv("GITHUB_USERNAME", raising=False)
    monkeypatch.setenv("GITHUB_TOKEN", "example-github-token")
    monkeypatch.setenv("ARTIFACTORY_TOKEN", "example-registry-token")

    assert _credentials("https://maven.pkg.github.com/Netcracker/qubership-envgene", None, None) == (
        None,
        "example-github-token",
    )


def test_github_actor_is_the_username_for_github_packages(monkeypatch):
    monkeypatch.setenv("GITHUB_ACTOR", "example-actor")
    monkeypatch.delenv("GITHUB_USERNAME", raising=False)
    monkeypatch.setenv("GITHUB_TOKEN", "example-github-token")

    assert _credentials("https://maven.pkg.github.com/Netcracker/qubership-envgene", None, None) == (
        "example-actor",
        "example-github-token",
    )


def test_github_token_is_not_used_for_another_registry(monkeypatch):
    monkeypatch.setattr(
        "envgene_linter.helmcat.helpers.artifactory_downloader.netrc.netrc",
        lambda: (_ for _ in ()).throw(FileNotFoundError()),
    )
    monkeypatch.delenv("GITHUB_ACTOR", raising=False)
    monkeypatch.delenv("GITHUB_USERNAME", raising=False)
    monkeypatch.setenv("GITHUB_TOKEN", "example-github-token")
    monkeypatch.delenv("ARTIFACTORY_USERNAME", raising=False)
    monkeypatch.delenv("ARTIFACTORY_USER", raising=False)
    monkeypatch.delenv("ARTIFACTORY_PASSWORD", raising=False)
    monkeypatch.delenv("ARTIFACTORY_TOKEN", raising=False)

    assert _credentials("https://artifactory.example/maven", None, None) == (None, None)


def test_github_package_url_keeps_the_repository_in_the_domain(monkeypatch):
    captured = {}

    def fake_download(url, destination, missing_ok=False, username=None, password=None):
        captured["url"] = url
        captured["destination"] = Path(destination)
        return str(destination)

    monkeypatch.setattr(
        "envgene_linter.helmcat.helpers.artifactory_downloader.download_url", fake_download
    )

    path = download_artifact_from_artifactory(
        "https://maven.pkg.github.com/Netcracker/qubership-envgene",
        "",
        "com.example",
        "sample-alpha-chart",
        "1.0.2",
        "tgz",
        output_dir="/tmp/charts",
    )

    assert path == "/tmp/charts/sample-alpha-chart-1.0.2.tgz"
    assert captured["url"] == (
        "https://maven.pkg.github.com/Netcracker/qubership-envgene/"
        "com/example/sample-alpha-chart/1.0.2/sample-alpha-chart-1.0.2.tgz"
    )


def test_appdef_without_target_repositories_uses_the_github_domain(tmp_path, monkeypatch):
    appdef = tmp_path / "sample-alpha.yml"
    appdef.write_text(
        "\n".join(
            [
                "name: sample-alpha",
                "groupId: com.example",
                "artifactId: sample-alpha",
                "registry:",
                "  mavenConfig:",
                "    repositoryDomainName: https://maven.pkg.github.com/Netcracker/qubership-envgene",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    captured = {}

    def fake_download(*args, **kwargs):
        captured["args"] = args
        return str(tmp_path / "sample-alpha-1.0.2.json")

    monkeypatch.setattr(
        "envgene_linter.helmcat.app_ver_helper.download_artifact_from_artifactory", fake_download
    )

    path = download_from_artifactory(str(appdef), "1.0.2", str(tmp_path))

    assert path.endswith("sample-alpha-1.0.2.json")
    assert captured["args"][0] == "https://maven.pkg.github.com/Netcracker/qubership-envgene"
    assert captured["args"][1] == ""
    assert captured["args"][2:6] == ("com.example", "sample-alpha", "1.0.2", "json")


def test_named_target_repository_still_prefixes_the_url(monkeypatch):
    captured = {}

    def fake_download(url, destination, missing_ok=False, username=None, password=None):
        captured["url"] = url
        return str(destination)

    monkeypatch.setattr(
        "envgene_linter.helmcat.helpers.artifactory_downloader.download_url", fake_download
    )

    download_artifact_from_artifactory(
        "https://maven.pkg.github.com",
        "Netcracker/qubership-envgene",
        "com.example",
        "sample-alpha",
        "1.0.2",
        "json",
        output_dir="/tmp/charts",
    )

    assert captured["url"] == (
        "https://maven.pkg.github.com/Netcracker/qubership-envgene/"
        "com/example/sample-alpha/1.0.2/sample-alpha-1.0.2.json"
    )
