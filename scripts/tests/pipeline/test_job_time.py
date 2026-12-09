import logging
from datetime import UTC, datetime
from email.message import Message

import pytest

from pipeline import job_time

SERVER_DATE = "Tue, 08 Dec 2026 13:51:00 GMT"
SERVER_TIME = datetime(2026, 12, 8, 13, 51, tzinfo=UTC)


class _Answer:
    def __init__(self, date=None):
        self.headers = Message()
        if date:
            self.headers["Date"] = date

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Opener:
    def __init__(self, answer=None, error=None):
        self.answer = answer
        self.error = error
        self.calls = []

    def open(self, request, timeout=None):
        self.calls.append((request, timeout))
        if self.error:
            raise self.error
        return self.answer


def _http_error(code, date):
    headers = Message()
    headers["Date"] = date
    return job_time.urllib.error.HTTPError("https://gitlab.example.com", code, "Found", headers, None)


@pytest.fixture(autouse=True)
def ci_env(monkeypatch):
    monkeypatch.setenv("CI_SERVER_URL", "https://gitlab.example.com")
    monkeypatch.delenv("CI_SERVER_TLS_CA_FILE", raising=False)


@pytest.mark.unit
def test_date_header_of_an_answered_head_is_the_server_time(monkeypatch):
    opener = _Opener(answer=_Answer(date=SERVER_DATE))
    monkeypatch.setattr(job_time.urllib.request, "build_opener", lambda *handlers: opener)

    assert job_time.get_server_now() == SERVER_TIME
    request, timeout = opener.calls[0]
    assert request.get_method() == "HEAD"
    assert timeout == job_time.TIMEOUT_SEC


@pytest.mark.unit
@pytest.mark.parametrize("code", [302, 404])
def test_date_header_of_a_redirected_or_rejected_answer_is_still_the_server_time(monkeypatch, code):
    opener = _Opener(error=_http_error(code, SERVER_DATE))
    monkeypatch.setattr(job_time.urllib.request, "build_opener", lambda *handlers: opener)

    assert job_time.get_server_now() == SERVER_TIME


@pytest.mark.unit
def test_redirects_are_not_followed():
    handler = job_time._NoRedirect()

    assert handler.redirect_request(None, None, 302, "Found", None, "https://other.example") is None


@pytest.mark.unit
def test_runner_clock_and_a_warning_when_the_answer_has_no_date_header(monkeypatch, caplog):
    opener = _Opener(answer=_Answer())
    monkeypatch.setattr(job_time.urllib.request, "build_opener", lambda *handlers: opener)

    with caplog.at_level(logging.WARNING):
        assert job_time.get_server_now().tzinfo is UTC
    assert [record.levelno for record in caplog.records] == [logging.WARNING]


@pytest.mark.unit
def test_runner_clock_and_a_warning_when_gitlab_is_unreachable(monkeypatch, caplog):
    opener = _Opener(error=OSError("connection refused"))
    monkeypatch.setattr(job_time.urllib.request, "build_opener", lambda *handlers: opener)

    with caplog.at_level(logging.WARNING):
        assert job_time.get_server_now().tzinfo is UTC
    assert [record.levelno for record in caplog.records] == [logging.WARNING]


@pytest.mark.unit
def test_a_machine_outside_a_gitlab_job_uses_the_runner_clock_without_a_warning(monkeypatch, caplog):
    monkeypatch.delenv("CI_SERVER_URL")

    with caplog.at_level(logging.WARNING):
        assert job_time.get_server_now().tzinfo is UTC
    assert caplog.records == []
