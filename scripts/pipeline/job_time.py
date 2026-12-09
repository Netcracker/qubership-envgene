"""GitLab has no finish time while `after_script` runs, so the finish is read from the GitLab `Date` header.

The start (`CI_JOB_STARTED_AT`) is stamped by GitLab too, so both ends share one clock.
"""
from __future__ import annotations

import logging
import os
import ssl
import urllib.error
import urllib.request
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

TIMEOUT_SEC = 5
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
logger = logging.getLogger(__name__)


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
    except urllib.error.HTTPError as error:  # A 302 to the sign-in page carries `Date` too.
        header = error.headers.get("Date")
    if not header:
        return None
    moment = parsedate_to_datetime(header)
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)


def get_server_now() -> datetime:
    server_url = os.getenv("CI_SERVER_URL", "").strip()
    if not server_url:
        return datetime.now(UTC)
    try:
        moment = _from_date_header(server_url)
        if moment is not None:
            return moment
        logger.warning("The GitLab answer carries no Date header: the runner clock is used.")
    except Exception as error:
        logger.warning("The Date header of %s cannot be read, the runner clock is used: %s", server_url, error)
    return datetime.now(UTC)
