"""Artifactory GAV downloader adapted from envgene-templates."""

from __future__ import annotations

import netrc
import os
import re
from pathlib import Path
from urllib.parse import urlparse

import urllib3

from .logger import logger


class ArtifactDownloadError(RuntimeError):
    pass


class ArtifactAuthenticationError(ArtifactDownloadError):
    pass


GITHUB_MAVEN_HOST = "maven.pkg.github.com"


def is_github_maven(url: str) -> bool:
    return urlparse(url).hostname == GITHUB_MAVEN_HOST


def extract_prefix(version_string: str) -> str | None:
    version = version_string.removesuffix("-RELEASE")
    match = re.search(r"\d{8}\.\d{6}-\d+$", version)
    if match:
        return version[: match.start()]
    match = re.search(r"\d{8}\.\d{6}$", version)
    return version[: match.start()] if match else None


def snapshot_version_folder(version_string: str) -> str:
    if version_string.endswith("SNAPSHOT"):
        return version_string
    prefix = extract_prefix(version_string)
    return f"{prefix}SNAPSHOT" if prefix is not None else f"{version_string}-SNAPSHOT"


def _credentials(
    artifactory_url: str,
    username: str | None,
    password: str | None,
) -> tuple[str | None, str | None]:
    if is_github_maven(artifactory_url):
        token = password or os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
        if token:
            user = username or os.getenv("GITHUB_ACTOR") or os.getenv("GITHUB_USERNAME")
            return user, token
    username = username or os.getenv("ARTIFACTORY_USERNAME") or os.getenv(
        "ARTIFACTORY_USER"
    )
    password = password or os.getenv("ARTIFACTORY_PASSWORD")
    token = os.getenv("ARTIFACTORY_TOKEN")
    if username and (password or token):
        return username, password or token
    if token:
        return None, token
    host = urlparse(artifactory_url).hostname
    if host:
        try:
            authenticators = netrc.netrc().authenticators(host)
        except (FileNotFoundError, netrc.NetrcParseError, OSError):
            authenticators = None
        if authenticators:
            login, _, secret = authenticators
            return login, secret
    return None, None


def download_artifact_from_artifactory(
    artifactory_url: str,
    repo: str,
    group_id: str,
    artifact_id: str,
    version: str,
    packaging: str,
    classifier: str | None = None,
    username: str | None = None,
    password: str | None = None,
    output_dir: str = ".",
    is_snapshot: bool = False,
    input_file_name: str = "",
) -> str | None:
    group_path = group_id.replace(".", "/").replace(":", "/")
    filename = f"{artifact_id}-{version}"
    if classifier:
        filename += f"-{classifier}"
    filename += f".{packaging}"
    if input_file_name:
        filename = input_file_name

    version_folder = snapshot_version_folder(version) if is_snapshot else version
    artifact_path = f"{group_path}/{artifact_id}/{version_folder}/{filename}"
    base_url = artifactory_url.rstrip("/")
    url = (
        f"{base_url}/{repo.strip('/')}/{artifact_path}"
        if repo
        else f"{base_url}/{artifact_path}"
    )
    destination = Path(output_dir) / filename
    return download_url(
        url,
        destination,
        missing_ok=True,
        username=username,
        password=password,
    )


def download_url(
    url: str,
    destination: str | Path,
    missing_ok: bool = False,
    username: str | None = None,
    password: str | None = None,
) -> str | None:
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    username, secret = _credentials(url, username, password)
    headers = None
    if username and secret:
        headers = urllib3.make_headers(basic_auth=f"{username}:{secret}")
    elif secret:
        headers = {"Authorization": f"Bearer {secret}"}

    logger.info("Downloading artifact from: %s", url)
    http = urllib3.PoolManager(
        retries=urllib3.Retry(3, backoff_factor=0.1),
        timeout=urllib3.Timeout(connect=5.0, read=60.0),
    )
    response = None
    try:
        response = http.request(
            "GET", url, headers=headers, preload_content=False
        )
        if response.status in {401, 403}:
            if is_github_maven(url):
                hint = "Set GITHUB_TOKEN or GH_TOKEN with read:packages."
            else:
                hint = (
                    "Set ARTIFACTORY_USERNAME with ARTIFACTORY_PASSWORD or "
                    "ARTIFACTORY_TOKEN, or configure ~/.netrc."
                )
            raise ArtifactAuthenticationError(
                f"Registry authentication failed for {urlparse(url).netloc}. {hint}"
            )
        if response.status == 404:
            if missing_ok:
                return None
            raise ArtifactDownloadError(f"Failed to download {url}: HTTP 404")
        if response.status != 200:
            raise ArtifactDownloadError(
                f"Failed to download {url}: HTTP {response.status}"
            )
        with destination.open("wb") as output:
            for chunk in response.stream(8192):
                output.write(chunk)
        return str(destination)
    except urllib3.exceptions.HTTPError as exc:
        raise ArtifactDownloadError(
            f"Failed to download {url}: {exc}"
        ) from exc
    finally:
        if response is not None:
            response.release_conn()
