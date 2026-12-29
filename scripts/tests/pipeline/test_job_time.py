import logging
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
import requests

from pipeline import job_time

SERVER_DATE = "Tue, 08 Dec 2026 13:51:00 GMT"
SERVER_TIME = datetime(2026, 12, 8, 13, 51, tzinfo=UTC)


@pytest.fixture(autouse=True)
def ci_env(monkeypatch):
    monkeypatch.setenv("CI_SERVER_URL", "https://gitlab.example.com")
    monkeypatch.delenv("CI_SERVER_TLS_CA_FILE", raising=False)


def _answer(monkeypatch, headers=None, error=None):
    calls = []

    def head(url, **kwargs):
        calls.append((url, kwargs))
        if error:
            raise error
        return SimpleNamespace(headers=headers or {})

    monkeypatch.setattr(job_time.requests, "head", head)
    return calls


@pytest.mark.unit
def test_date_header_is_the_server_time(monkeypatch):
    calls = _answer(monkeypatch, {"Date": SERVER_DATE})

    assert job_time.get_server_now() == SERVER_TIME
    assert calls == [("https://gitlab.example.com",
                      {"timeout": job_time.TIMEOUT_SEC, "allow_redirects": False, "verify": True})]


@pytest.mark.unit
def test_the_gitlab_ca_file_verifies_the_answer(monkeypatch):
    monkeypatch.setenv("CI_SERVER_TLS_CA_FILE", "/builds/ca.crt")
    calls = _answer(monkeypatch, {"Date": SERVER_DATE})

    job_time.get_server_now()

    assert calls[0][1]["verify"] == "/builds/ca.crt"


@pytest.mark.unit
def test_runner_clock_and_a_warning_when_the_answer_has_no_date_header(monkeypatch, caplog):
    _answer(monkeypatch, {})

    with caplog.at_level(logging.WARNING):
        assert job_time.get_server_now().tzinfo is UTC
    assert [record.levelno for record in caplog.records] == [logging.WARNING]


@pytest.mark.unit
def test_runner_clock_and_a_warning_when_gitlab_is_unreachable(monkeypatch, caplog):
    _answer(monkeypatch, error=requests.ConnectionError("connection refused"))

    with caplog.at_level(logging.WARNING):
        assert job_time.get_server_now().tzinfo is UTC
    assert [record.levelno for record in caplog.records] == [logging.WARNING]


@pytest.mark.unit
def test_runner_clock_and_a_warning_without_ci_server_url(monkeypatch, caplog):
    monkeypatch.delenv("CI_SERVER_URL")
    calls = _answer(monkeypatch, {"Date": SERVER_DATE})

    with caplog.at_level(logging.WARNING):
        assert job_time.get_server_now().tzinfo is UTC
    assert calls == []
    assert [record.levelno for record in caplog.records] == [logging.WARNING]
