"""The GitLab server time of the moment a job ends, so a report start and finish share one clock.

GitLab exposes no finish time inside a job: while `after_script` runs the job is not finished, so the
server has no `finished_at` to read. This module reads the `Date` header of the GitLab server instead, and
falls back to the runner clock when it cannot reach it.
"""
from __future__ import annotations

import os
import ssl
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

TIMEOUT_SEC = 5
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def _warn(message: str) -> None:
    print(f"[job_time] WARNING: {message}", file=sys.stderr)


def _ssl_context() -> ssl.SSLContext:
    ca_file = os.getenv("CI_SERVER_TLS_CA_FILE")
    return ssl.create_default_context(cafile=ca_file) if ca_file else ssl.create_default_context()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _from_date_header(server_url: str) -> datetime | None:
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=_ssl_context()))
    request = urllib.request.Request(server_url, method="HEAD")
    try:
        with opener.open(request, timeout=TIMEOUT_SEC) as response:
            header = response.headers.get("Date")
    except urllib.error.HTTPError as error:  # A redirect or an error answer carries the header too.
        header = error.headers.get("Date")
    return parsedate_to_datetime(header).astimezone(UTC) if header else None


def get_server_now() -> datetime:
    """The `Date` header of `CI_SERVER_URL`, or the runner clock with a warning when GitLab gives none."""
    server_url = os.getenv("CI_SERVER_URL", "").strip()
    if not server_url:
        # Outside a GitLab job there is no server to ask.
        return datetime.now(UTC)
    try:
        moment = _from_date_header(server_url)
        if moment is not None:
            return moment
        _warn("the GitLab answer carries no Date header")
    except Exception as error:
        _warn(f"the Date header of {server_url} cannot be read: {error}")
    _warn("the runner clock is used and can disagree with the GitLab server")
    return datetime.now(UTC)
