from enum import Enum
from typing import Optional

from envgenehelper.registry_models import Application, BaseSchema


class RepoType(str, Enum):
    TARGET_SNAPSHOT = "targetSnapshot"
    TARGET_STAGING = "targetStaging"
    TARGET_RELEASE = "targetRelease"
    SNAPSHOT_GROUP = "snapshotGroup"
    REPOSITORY_NAME = "repositoryName"
    RELEASE_GROUP = "releaseGroup"


class Repo(BaseSchema):
    value: str
    type: RepoType


class ArtifactSource(BaseSchema):
    source_url: str
    application: Application
    repository: Repo
    auth_headers: Optional[dict] = None
    resolved_version: Optional[str] = None


class ArtifactDownload(BaseSchema):
    source: ArtifactSource
    local_target_path: str
