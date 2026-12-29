from unittest.mock import MagicMock, patch

import pytest
import requests

from envgene.common.errors import IntegrationError
from envgene.http.client import ApiClient, with_headers


def _response(status_code=200, payload=None):
    response = MagicMock(status_code=status_code)
    response.json.return_value = payload
    if status_code >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(f"{status_code}")
    return response


def test_with_headers_replaces_names_case_insensitively():
    headers = {"Authorization": "old", "Accept": "json"}

    result = with_headers(headers, authorization="new")

    assert result == {"Accept": "json", "authorization": "new"}
    assert headers == {"Authorization": "old", "Accept": "json"}


def test_get_json_returns_payload():
    with patch("envgene.http.client.requests.get", return_value=_response(payload={"a": 1})) as get:
        assert ApiClient().get_json("https://host/api", headers={"X": "1"}) == {"a": 1}

    assert get.call_args.kwargs["headers"] == {"X": "1"}
    assert get.call_args.kwargs["verify"] is False


def test_get_json_returns_empty_dict_on_404():
    with patch("envgene.http.client.requests.get", return_value=_response(status_code=404)):
        assert ApiClient().get_json("https://host/missing") == {}


def test_get_json_wraps_request_errors():
    with patch("envgene.http.client.requests.get", return_value=_response(status_code=500)):
        with pytest.raises(IntegrationError, match="https://host/api"):
            ApiClient().get_json("https://host/api")


def test_download_file_writes_chunks(tmp_path):
    response = _response()
    response.iter_content.return_value = [b"ab", b"", b"cd"]
    response.__enter__.return_value = response
    dest = tmp_path / "nested" / "file.bin"

    with patch("envgene.http.client.requests.get", return_value=response):
        assert ApiClient().download_file("https://host/file", str(dest)) == str(dest)

    assert dest.read_bytes() == b"abcd"
