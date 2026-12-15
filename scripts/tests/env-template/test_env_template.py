import base64
import json
import re
import shutil
from os import environ, getenv
from pathlib import Path

from scripts.tests.base_test import BaseTest

import pytest
import responses
from build_env.env_template.process_env_template import process_env_template
from envgenehelper.business_helper import NamespaceRole
from envgene_shared.crypto.cred_store import open_cred_store
from envgenehelper.test_helpers import TestHelpers

GROUP_ID = "org.qubership"
PROJECT_GROUP_ID = "org.qubership.project"

ARTIFACT_ID = "qubership_envgene_templates"
ARTIFACT_ZIP_ID = f"{ARTIFACT_ID}-zip"

VERSION = "master-SNAPSHOT"

SNAPSHOT_TIMESTAMP = "20251223.070533"
SNAPSHOT_BUILD = "16"
SNAPSHOT_VERSION = f"master-{SNAPSHOT_TIMESTAMP}-{SNAPSHOT_BUILD}"

ZIP_HASH = "103e65"
ZIP_BUILD_TIME = "20251219-035732"
ZIP_VERSION = f"{ZIP_HASH}_{ZIP_BUILD_TIME}"

GROUP_PATH = GROUP_ID.replace(".", "/")
PROJECT_GROUP_PATH = PROJECT_GROUP_ID.replace(".", "/")

SNAPSHOT_BASE = "https://artifactory.qubership.org/mvn.snapshot"
TMPL_SNAPSHOT_BASE = "https://artifactory.qubership.org/tmpl-mvn.snapshot"
STAGING_BASE = "https://artifactory.qubership.org/mvn.staging"

BASE_PATH = f"{GROUP_PATH}/{ARTIFACT_ID}/{VERSION}"
ARTIFACT_NAME = f"{ARTIFACT_ID}-{SNAPSHOT_VERSION}"

METADATA_URL = f"{SNAPSHOT_BASE}/{BASE_PATH}/maven-metadata.xml"
DD_URL = f"{SNAPSHOT_BASE}/{BASE_PATH}/{ARTIFACT_NAME}.json"
ZIP_URL = f"{SNAPSHOT_BASE}/{BASE_PATH}/{ARTIFACT_NAME}.zip"

STAGING_ZIP_URL = (
    f"{STAGING_BASE}/{PROJECT_GROUP_PATH}/"
    f"{ARTIFACT_ZIP_ID}/{ZIP_VERSION}/"
    f"{ARTIFACT_ZIP_ID}-{ZIP_VERSION}.zip"
)

SNAPSHOT_ZIP_URL = (
    f"{SNAPSHOT_BASE}/{PROJECT_GROUP_PATH}/"
    f"{ARTIFACT_ZIP_ID}/{ZIP_VERSION}/"
    f"{ARTIFACT_ZIP_ID}-{ZIP_VERSION}.zip"
)

TMPL_ZIP_URL = (
    f"{TMPL_SNAPSHOT_BASE}/{PROJECT_GROUP_PATH}/"
    f"{ARTIFACT_ZIP_ID}/{ZIP_VERSION}/"
    f"{ARTIFACT_ZIP_ID}-{ZIP_VERSION}.zip"
)


metadata_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<metadata modelVersion="1.1.0">
  <groupId>{GROUP_ID}</groupId>
  <artifactId>{ARTIFACT_ID}</artifactId>
  <version>{VERSION}</version>
  <versioning>
    <snapshot>
      <timestamp>{SNAPSHOT_TIMESTAMP}</timestamp>
      <buildNumber>{SNAPSHOT_BUILD}</buildNumber>
    </snapshot>
    <lastUpdated>20251228013827</lastUpdated>
    <snapshotVersions>
      <snapshotVersion>
        <extension>json</extension>
        <value>{SNAPSHOT_VERSION}</value>
        <updated>20251223070533</updated>
      </snapshotVersion>
      <snapshotVersion>
        <extension>zip</extension>
        <value>{SNAPSHOT_VERSION}</value>
        <updated>20251223070533</updated>
      </snapshotVersion>
    </snapshotVersions>
  </versioning>
</metadata>
"""

dd_json = {
    "configurations": [{
        "artifacts": [{
            "id": f"{PROJECT_GROUP_ID}:{ARTIFACT_ZIP_ID}:{ZIP_VERSION}",
            "type": "zip",
            "classifier": ""
        }],
        "maven_repository": STAGING_BASE
    }]
}

dd_json_without_mvn_repo = {
    "configurations": [{
        "artifacts": [{
            "id": f"{PROJECT_GROUP_ID}:{ARTIFACT_ZIP_ID}:{ZIP_VERSION}",
            "type": "zip",
            "classifier": ""
        }]
    }]
}

def set_env(name: str):
    environ["ENVIRONMENT_NAME"] = name
    environ["FULL_ENV_NAME"] = f"{getenv("CLUSTER_NAME")}/{getenv("ENVIRONMENT_NAME")}"


REGISTRY = {}


def serve(request):
    url = request.url
    for pattern, (status, body) in REGISTRY.items():
        if isinstance(pattern, re.Pattern) and pattern.fullmatch(url):
            return status, {}, b"" if request.method == "HEAD" else body
    if "/api/search/gavc" in url:
        return 200, {}, '{"results": []}'
    status, body = REGISTRY.get(url, (404, b""))
    return status, {}, b"" if request.method == "HEAD" else body


@pytest.fixture(autouse=True)
def registry():
    REGISTRY.clear()
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        for method in (responses.GET, responses.HEAD):
            mock.add_callback(method, re.compile(".*"), callback=serve)
        yield mock


def mock_snapshot(base=SNAPSHOT_BASE, json_exists=True, zip_exists=True):
    REGISTRY[f"{base}/{BASE_PATH}/maven-metadata.xml"] = (200, metadata_xml.encode())
    if json_exists:
        mock_file(f"{base}/{BASE_PATH}/{ARTIFACT_NAME}.json", json_body=dd_json)
    if zip_exists:
        mock_zip(f"{base}/{BASE_PATH}/{ARTIFACT_NAME}.zip")


def mock_file(url, json_body=None, status=200):
    REGISTRY[url] = (status, json.dumps(json_body).encode())


def mock_zip(url):
    REGISTRY[url] = (200, TestHelpers.create_fake_zip({"template.txt": url}))


def mock_status(pattern, status):
    REGISTRY[re.compile(pattern)] = (status, b"")


def downloaded_urls(mock):
    return [call.request.url for call in mock.calls if call.request.method == "GET"]


def unpacked_template():
    return (Path(environ["CI_PROJECT_DIR"]) / "tmp" / "template.txt").read_text(encoding="utf-8")


class TestEnvTemplate:

    @pytest.fixture(scope="class", autouse=True)
    def init_env(self):
        environ["CI_PROJECT_DIR"] = str((BaseTest.test_data_dir / "test_template" / "projects").resolve())
        environ["CLUSTER_NAME"] = "cluster-01"
        environ["GITHUB_TOKEN"] = "token"
        environ["GITHUB_USER_NAME"] = "user"

        yield

        environ.pop("CI_PROJECT_DIR", None)
        environ.pop("CLUSTER_NAME", None)
        environ.pop("ENVIRONMENT_NAME", None)
        environ.pop("FULL_ENV_NAME", None)

    @pytest.fixture(autouse=True)
    def clean_unpack_dir(self):
        shutil.rmtree(Path(environ["CI_PROJECT_DIR"]) / "tmp", ignore_errors=True)

    def test_new_logic_with_dd(self, registry):
        set_env("env-01")
        mock_snapshot(zip_exists=False)
        mock_zip(STAGING_ZIP_URL)

        with open_cred_store():
            resolved = process_env_template()

        assert resolved == {NamespaceRole.COMMON: SNAPSHOT_VERSION}
        assert STAGING_ZIP_URL in downloaded_urls(registry)
        assert unpacked_template() == STAGING_ZIP_URL

    def test_new_logic_with_dd_without_mvn_repo(self, registry):
        set_env("env-01")
        REGISTRY[METADATA_URL] = (200, metadata_xml.encode())
        mock_file(DD_URL, json_body=dd_json_without_mvn_repo)
        mock_zip(SNAPSHOT_ZIP_URL)

        with open_cred_store():
            resolved = process_env_template()

        assert resolved == {NamespaceRole.COMMON: SNAPSHOT_VERSION}
        assert SNAPSHOT_ZIP_URL in downloaded_urls(registry)
        assert unpacked_template() == SNAPSHOT_ZIP_URL

    def test_new_logic_with_zip(self, registry):
        set_env("env-01")
        mock_snapshot(json_exists=False)

        with open_cred_store():
            resolved = process_env_template()

        assert resolved == {NamespaceRole.COMMON: SNAPSHOT_VERSION}
        assert ZIP_URL in downloaded_urls(registry)
        assert unpacked_template() == ZIP_URL

    def test_new_logic_registry_failing_dd_lookup_falls_back_to_zip(self, registry):
        set_env("env-01")
        REGISTRY[METADATA_URL] = (200, metadata_xml.encode())
        mock_zip(ZIP_URL)
        mock_status(r".*\.json$", 500)
        mock_status(r".*/api/search/gavc.*", 500)

        with open_cred_store():
            resolved = process_env_template()

        assert resolved == {NamespaceRole.COMMON: SNAPSHOT_VERSION}
        assert unpacked_template() == ZIP_URL

    def test_new_logic_template_found_nowhere_fails_naming_the_application_version(self, registry):
        set_env("env-01")
        REGISTRY[METADATA_URL] = (200, metadata_xml.encode())

        with open_cred_store(), pytest.raises(
                ValueError, match="deployment-configuration-env-templates:master-SNAPSHOT"):
            process_env_template()

    def test_old_logic_with_dd(self, registry):
        set_env("env-02")
        mock_snapshot(zip_exists=False)
        mock_zip(TMPL_ZIP_URL)

        with open_cred_store():
            resolved = process_env_template()

        assert resolved == {NamespaceRole.COMMON: SNAPSHOT_VERSION}
        assert TMPL_ZIP_URL in downloaded_urls(registry)
        assert unpacked_template() == TMPL_ZIP_URL

    def test_old_logic_with_zip(self, registry):
        set_env("env-02")
        mock_snapshot(base=TMPL_SNAPSHOT_BASE, json_exists=False)
        tmpl_zip_url = f"{TMPL_SNAPSHOT_BASE}/{BASE_PATH}/{ARTIFACT_NAME}.zip"

        with open_cred_store():
            resolved = process_env_template()

        assert resolved == {NamespaceRole.COMMON: SNAPSHOT_VERSION}
        assert tmpl_zip_url in downloaded_urls(registry)
        assert unpacked_template() == tmpl_zip_url

    def test_old_logic_registry_failing_dd_lookup_falls_back_to_zip(self, registry):
        set_env("env-02")
        mock_snapshot(base=TMPL_SNAPSHOT_BASE, json_exists=False)
        mock_status(r".*\.json$", 500)
        mock_status(r".*/api/search/gavc.*", 500)
        tmpl_zip_url = f"{TMPL_SNAPSHOT_BASE}/{BASE_PATH}/{ARTIFACT_NAME}.zip"

        with open_cred_store():
            resolved = process_env_template()

        assert resolved == {NamespaceRole.COMMON: SNAPSHOT_VERSION}
        assert unpacked_template() == tmpl_zip_url

    def test_old_logic_sends_the_registry_yml_credentials(self, registry):
        set_env("env-02")
        mock_snapshot(base=TMPL_SNAPSHOT_BASE, json_exists=False)

        with open_cred_store():
            process_env_template()

        expected = "Basic " + base64.b64encode(f"{environ['GITHUB_USER_NAME']}:{environ['GITHUB_TOKEN']}".encode()).decode()
        assert {call.request.headers.get("Authorization") for call in registry.calls} == {expected}

    def test_old_logic_without_a_password_goes_anonymous(self, registry, monkeypatch):
        monkeypatch.setenv("GITHUB_TOKEN", "")
        set_env("env-02")
        mock_snapshot(base=TMPL_SNAPSHOT_BASE, json_exists=False)

        with open_cred_store():
            process_env_template()

        assert {call.request.headers.get("Authorization") for call in registry.calls} == {None}

    def test_new_logic_dd_without_template_coordinates_fails_naming_the_dd(self, registry):
        set_env("env-01")
        REGISTRY[METADATA_URL] = (200, metadata_xml.encode())
        mock_file(DD_URL, json_body={"configurations": [{"artifacts": [{"id": "org.qubership::"}]}]})

        with open_cred_store(), pytest.raises(ValueError, match=re.escape(DD_URL)):
            process_env_template()
