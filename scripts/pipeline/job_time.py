"""The GitLab server time of the moment a job ends, so a report start and finish share one clock.

GitLab exposes no finish time inside a job: while `after_script` runs the job is not finished, so the
server has no `finished_at` to read. This module asks the GitLab server over HTTP instead, and falls back
to the runner clock when it cannot reach it. The client runs in the sync image next to the orchestrator,
so it imports the standard library only - `requests` is not guaranteed there.
"""
from __future__ import annotations

import json
import os
import ssl
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

TIMEOUT_SEC = 5
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
SERVER_DATE_HEADER = "server_date_header"
SERVER_API = "server_api"
RUNNER_CLOCK = "runner"


def _warn(message: str) -> None:
    print(f"[job_time] WARNING: {message}", file=sys.stderr)


def _parse_iso(value: str) -> datetime:
    # `fromisoformat` understands the 'Z' suffix only from Python 3.11, and the client runs on older ones.
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def _ssl_context() -> ssl.SSLContext:
    """The default trust store, or the runner's own GitLab certificate bundle when CI provides one."""
    ca_file = os.getenv("CI_SERVER_TLS_CA_FILE")
    return ssl.create_default_context(cafile=ca_file) if ca_file else ssl.create_default_context()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # A 3xx is answer enough: only its `Date` header is of interest.


def _from_date_header(server_url: str) -> datetime | None:
    """The clock of whatever answers at the GitLab URL, read from the `Date` header of a HEAD request."""
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=_ssl_context()))
    request = urllib.request.Request(server_url, method="HEAD")
    try:
        with opener.open(request, timeout=TIMEOUT_SEC) as response:
            header = response.headers.get("Date")
    except urllib.error.HTTPError as error:  # 3xx, 4xx and 5xx answers carry the header too.
        header = error.headers.get("Date")
    return parsedate_to_datetime(header).astimezone(timezone.utc) if header else None


def _from_job_api(api_url: str, job_token: str) -> datetime | None:
    """The GitLab application clock, rebuilt as `started_at + duration` of the running job."""
    request = urllib.request.Request(f"{api_url}/job", headers={"JOB-TOKEN": job_token})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SEC, context=_ssl_context()) as response:
        job = json.load(response)
    if job.get("started_at") is None or job.get("duration") is None:
        return None
    return _parse_iso(job["started_at"]) + timedelta(seconds=float(job["duration"]))


def get_server_now() -> tuple[datetime, str]:
    """The current GitLab server time and where it came from: `server_date_header`, `server_api`, `runner`."""
    server_url = os.getenv("CI_SERVER_URL", "").strip()
    api_url = os.getenv("CI_API_V4_URL", "").strip()
    job_token = os.getenv("CI_JOB_TOKEN", "").strip()
    if not server_url and not (api_url and job_token):
        # Outside a GitLab job there is no server to ask, so the local clock is the only one and warns nobody.
        return datetime.now(timezone.utc), RUNNER_CLOCK

    if server_url:
        try:
            moment = _from_date_header(server_url)
            if moment is not None:
                return moment, SERVER_DATE_HEADER
            _warn("the GitLab answer carries no Date header")
        except Exception as error:
            _warn(f"the Date header of {server_url} cannot be read: {error}")

    if api_url and job_token:
        try:
            moment = _from_job_api(api_url, job_token)
            if moment is not None:
                return moment, SERVER_API
            _warn("the /job answer carries no started_at or no duration")
        except Exception as error:
            _warn(f"the time of the /job answer cannot be read: {error}")

    _warn("the GitLab server time is unavailable: the runner clock is used and can disagree with the server")
    return datetime.now(timezone.utc), RUNNER_CLOCK


def main() -> int:
    """One JSON line on stdout, a warning per fallback, and exit code 0 whatever happens."""
    try:
        finished_at, source = get_server_now()
        result = {"job_finished_at": finished_at.strftime(TIMESTAMP_FORMAT), "job_duration_sec": None,
                  "time_source": source}
        started_raw = os.getenv("CI_JOB_STARTED_AT", "").strip()
        if started_raw:
            duration = (finished_at - _parse_iso(started_raw)).total_seconds()
            if duration < 0:
                _warn(f"the job duration is negative: {duration} s, the runner and the server clocks differ")
            result["job_duration_sec"] = duration
        else:
            _warn("CI_JOB_STARTED_AT is not set")
        print(json.dumps(result))
    except Exception as error:  # A metric never fails the job it reports on.
        _warn(f"unexpected error: {error}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
