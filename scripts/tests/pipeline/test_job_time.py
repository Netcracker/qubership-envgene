import json
from datetime import datetime, timezone
from email.message import Message

import pytest

from pipeline import job_time


class _Answer:
    """A canned HTTP answer: headers for the `Date` path, a JSON body for the `/job` path."""

    def __init__(self, date=None, body=None):
        self.headers = Message()
        if date:
            self.headers["Date"] = date
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return json.dumps(self._body).encode("utf-8")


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
    monkeypatch.setenv("CI_API_V4_URL", "https://gitlab.example.com/api/v4")
    monkeypatch.setenv("CI_JOB_TOKEN", "glcbt-token")
    monkeypatch.setenv("CI_JOB_STARTED_AT", "2026-12-08T13:50:00Z")
    monkeypatch.delenv("CI_SERVER_TLS_CA_FILE", raising=False)


@pytest.mark.unit
def test_date_header_of_an_answered_head_is_the_server_time(monkeypatch):
    opener = _Opener(answer=_Answer(date="Tue, 08 Dec 2026 13:51:00 GMT"))
    monkeypatch.setattr(job_time.urllib.request, "build_opener", lambda *handlers: opener)

    moment, source = job_time.get_server_now()

    assert (source, moment) == ("server_date_header", datetime(2026, 12, 8, 13, 51, tzinfo=timezone.utc))
    request, timeout = opener.calls[0]
    assert request.get_method() == "HEAD"
    assert timeout == job_time.TIMEOUT_SEC


@pytest.mark.unit
@pytest.mark.parametrize("code", [302, 404])
def test_date_header_of_a_redirected_or_rejected_answer_is_still_the_server_time(monkeypatch, code):
    opener = _Opener(error=_http_error(code, "Tue, 08 Dec 2026 13:51:00 GMT"))
    monkeypatch.setattr(job_time.urllib.request, "build_opener", lambda *handlers: opener)

    moment, source = job_time.get_server_now()

    assert (source, moment) == ("server_date_header", datetime(2026, 12, 8, 13, 51, tzinfo=timezone.utc))


@pytest.mark.unit
def test_redirects_are_not_followed():
    handler = job_time._NoRedirect()

    assert handler.redirect_request(None, None, 302, "Found", None, "https://other.example") is None


@pytest.mark.unit
def test_job_api_started_at_plus_duration_is_the_server_time(monkeypatch):
    monkeypatch.setattr(job_time, "_from_date_header", lambda server_url: None)
    calls = []

    def fake_urlopen(request, timeout=None, context=None):
        calls.append((request, timeout))
        return _Answer(body={"started_at": "2026-12-08T13:50:00Z", "duration": 60.5})

    monkeypatch.setattr(job_time.urllib.request, "urlopen", fake_urlopen)

    moment, source = job_time.get_server_now()

    assert (source, moment) == ("server_api", datetime(2026, 12, 8, 13, 51, 0, 500000, timezone.utc))
    request, timeout = calls[0]
    assert request.full_url == "https://gitlab.example.com/api/v4/job"
    assert request.get_header("Job-token") == "glcbt-token"  # urllib capitalizes the header name
    assert timeout == job_time.TIMEOUT_SEC


@pytest.mark.unit
@pytest.mark.parametrize("job", [{"started_at": None, "duration": 60.0},
                                 {"started_at": "2026-12-08T13:50:00Z", "duration": None}])
def test_runner_clock_and_a_warning_when_the_server_gives_no_time(monkeypatch, capfd, job):
    monkeypatch.setattr(job_time, "_from_date_header", lambda server_url: None)
    monkeypatch.setattr(job_time.urllib.request, "urlopen",
                        lambda request, timeout=None, context=None: _Answer(body=job))

    moment, source = job_time.get_server_now()

    assert source == "runner"
    assert moment.tzinfo is timezone.utc
    assert "[job_time] WARNING: the /job answer carries no started_at or no duration" in capfd.readouterr().err


@pytest.mark.unit
def test_runner_clock_when_gitlab_is_unreachable(monkeypatch, capfd):
    def refuse(*args, **kwargs):
        raise OSError("connection refused")

    monkeypatch.setattr(job_time, "_from_date_header", refuse)
    monkeypatch.setattr(job_time, "_from_job_api", refuse)

    _, source = job_time.get_server_now()

    assert source == "runner"
    assert "the runner clock is used" in capfd.readouterr().err


@pytest.mark.unit
def test_a_machine_outside_a_gitlab_job_uses_the_runner_clock_without_a_warning(monkeypatch, capfd):
    monkeypatch.delenv("CI_SERVER_URL")
    monkeypatch.delenv("CI_API_V4_URL")
    monkeypatch.delenv("CI_JOB_TOKEN")

    _, source = job_time.get_server_now()

    assert source == "runner"
    assert capfd.readouterr().err == ""


@pytest.mark.unit
def test_iso_timestamp_with_z_suffix_is_parsed():
    assert job_time._parse_iso("2026-12-08T13:51:00Z") == datetime(2026, 12, 8, 13, 51, tzinfo=timezone.utc)


@pytest.mark.unit
def test_main_reports_a_negative_duration_with_a_warning(monkeypatch, capfd):
    monkeypatch.setattr(job_time, "_from_date_header",
                        lambda server_url: datetime(2026, 12, 8, 13, 49, tzinfo=timezone.utc))

    assert job_time.main() == 0

    captured = capfd.readouterr()
    result = json.loads(captured.out)
    assert result["job_finished_at"] == "2026-12-08T13:49:00Z"
    assert result["job_duration_sec"] == -60.0
    assert result["time_source"] == "server_date_header"
    assert "the job duration is negative" in captured.err


@pytest.mark.unit
def test_main_without_ci_job_started_at_reports_no_duration(monkeypatch, capfd):
    monkeypatch.delenv("CI_JOB_STARTED_AT")
    monkeypatch.setattr(job_time, "_from_date_header",
                        lambda server_url: datetime(2026, 12, 8, 13, 51, tzinfo=timezone.utc))

    assert job_time.main() == 0

    result = json.loads(capfd.readouterr().out)
    assert result["job_duration_sec"] is None
    assert result["time_source"] == "server_date_header"
