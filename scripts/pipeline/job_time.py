"""GitLab has no finish time while `after_script` runs, so the finish is read from the GitLab `Date` header.

The start (`CI_JOB_STARTED_AT`) is stamped by GitLab too, so both ends share one clock.
"""
from __future__ import annotations

import logging
import os
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import requests

TIMEOUT_SEC = 5
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
logger = logging.getLogger(__name__)


def _from_date_header(server_url: str) -> datetime | None:
    # A 302 to the sign-in page carries `Date` too, so redirects are not followed and the status is not checked.
    response = requests.head(server_url, timeout=TIMEOUT_SEC, allow_redirects=False,
                             verify=os.getenv("CI_SERVER_TLS_CA_FILE") or True)
    header = response.headers.get("Date")
    if not header:
        return None
    moment = parsedate_to_datetime(header)
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)


def get_server_now() -> datetime:
    server_url = os.getenv("CI_SERVER_URL", "").strip()
    try:
        moment = _from_date_header(server_url) if server_url else None
        if moment is not None:
            return moment
        logger.warning("No Date header from GitLab at %r: the runner clock is used.", server_url)
    except Exception as error:
        logger.warning("The Date header of %s cannot be read, the runner clock is used: %s", server_url, error)
    return datetime.now(UTC)
