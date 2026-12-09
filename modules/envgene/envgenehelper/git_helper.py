"""Facade. Code moved to envgene.git.repo and envgene.gitlab.client; do not use in new code."""
from envgene.git.repo import ConflictError, GitContext, GitRepoManager  # noqa: F401
from envgene.gitlab.client import GitLabClient  # noqa: F401
