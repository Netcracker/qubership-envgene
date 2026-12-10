from unittest.mock import MagicMock, patch

import pytest
import requests

from envgene.common.errors import IntegrationError
from envgene.gitlab.client import GitLabClient


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("CI_API_V4_URL", "https://gitlab.example/api/v4/")
    return GitLabClient("token")


def test_project_path_is_url_encoded(client):
    with patch.object(client.http, "get_json", return_value=[]) as get_json:
        client.get_pipeline_jobs("group/project", 7)

    url = get_json.call_args.args[0]
    assert url == "https://gitlab.example/api/v4/projects/group%2Fproject/pipelines/7/jobs"
    assert get_json.call_args.kwargs["headers"] == {"PRIVATE-TOKEN": "token"}


def test_trigger_pipeline_sends_variables(client):
    response = MagicMock()
    response.json.return_value = {"id": 1}
    with patch("envgene.gitlab.client.requests.post", return_value=response) as post:
        assert client.trigger_pipeline("group/project", "main", {"A": "1"}) == {"id": 1}

    assert post.call_args.kwargs["json"] == {"ref": "main", "variables": [{"key": "A", "value": "1"}]}


def test_trigger_pipeline_wraps_request_errors(client):
    with patch("envgene.gitlab.client.requests.post", side_effect=requests.ConnectionError("down")):
        with pytest.raises(IntegrationError, match="group/project@main"):
            client.trigger_pipeline("group/project", "main", {})
