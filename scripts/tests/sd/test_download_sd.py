import re

import pytest
import responses
from envgene.instance.registry_models import Application, RegistryV2

import sd.process_sd as process_sd

REGISTRY = {
    "name": "reg",
    "version": "2.0",
    "authConfig": {"maven": {"provider": "nexus", "authMethod": "anonymous"}},
    "mavenConfig": {"authConfig": "maven", "repositoryDomainName": "https://nexus.example.com/repository",
                    "targetRelease": "rel", "targetSnapshot": "snap", "targetStaging": "stg"},
}


@pytest.fixture
def empty_registry():
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        for method in (responses.GET, responses.HEAD):
            mock.add(method, re.compile(".*/search/.*"), json={"results": [], "items": []})
            mock.add(method, re.compile(".*"), status=404)
        yield


def test_missing_sd_fails_naming_the_application_version(monkeypatch, empty_registry):
    app = Application(name="solution", artifact_id="solution", group_id="com.example",
                      registry=RegistryV2.model_validate(REGISTRY), solution_descriptor=True)
    monkeypatch.setattr(process_sd, "get_appdef_for_app", lambda appver, plugins, ctx: app)
    monkeypatch.setattr(process_sd.helper, "get_cred_config", lambda: {})

    with pytest.raises(ValueError, match="Solution descriptor was not found for solution:1.0"):
        process_sd.download_sd_by_appver("solution", "1.0", None, None)
