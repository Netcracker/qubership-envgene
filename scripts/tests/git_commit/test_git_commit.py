import logging
import subprocess
from unittest.mock import MagicMock, call, patch

import pytest
from git import Repo

from envgenehelper import logger
from envgenehelper.git_helper import GitContext, GitRepoManager
from envgenehelper.retry import RetryPolicy
from envgenehelper.retry.duration import Duration
from git_commit.git_commit import build_commit_message, git_commit

NO_RETRY = RetryPolicy(
    limit=1,
    backoff_duration=Duration.from_seconds(0),
    backoff_factor=1,
    backoff_max_duration=Duration.from_seconds(0),
)


def _context(ref_name="main"):
    return GitContext(
        platform="gitlab",
        server_protocol="https",
        server_host="gitlab.example.com",
        project_path="org/repo",
        ref_name=ref_name,
        user_email="ci@example.com",
        user_name="ci-bot",
        token="secret-token",
        commit_sha="abc123",
    )


def _git(cwd, *args):
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


class TestBuildCommitMessage:
    def test_default(self, monkeypatch):
        monkeypatch.setenv("DEPLOYMENT_TICKET_ID", "TICKET-123")
        monkeypatch.setenv("CLUSTER_NAME", "my-cluster")
        monkeypatch.setenv("ENVIRONMENT_NAME", "my-env")

        msg = build_commit_message()

        assert msg == 'TICKET-123 [ci_skip] Update "my-cluster/my-env" environment'

    def test_custom_message(self, monkeypatch):
        monkeypatch.setenv("DEPLOYMENT_TICKET_ID", "TICKET-123")
        monkeypatch.setenv("COMMIT_MESSAGE", "deploy hotfix")

        msg = build_commit_message()

        assert msg == "TICKET-123 deploy hotfix"

    def test_with_session_id(self, monkeypatch):
        monkeypatch.setenv("DEPLOYMENT_TICKET_ID", "TICKET-123")
        monkeypatch.setenv("CLUSTER_NAME", "my-cluster")
        monkeypatch.setenv("ENVIRONMENT_NAME", "my-env")
        monkeypatch.setenv("DEPLOYMENT_SESSION_ID", "sess-abc")

        msg = build_commit_message()

        assert msg == 'TICKET-123 [ci_skip] Update "my-cluster/my-env" environment\n\nDEPLOYMENT-SESSION-ID: sess-abc'

    def test_empty_ticket_no_leading_space(self, monkeypatch):
        monkeypatch.delenv("DEPLOYMENT_TICKET_ID", raising=False)
        monkeypatch.setenv("CLUSTER_NAME", "c")
        monkeypatch.setenv("ENVIRONMENT_NAME", "e")

        msg = build_commit_message()

        assert not msg.startswith(" ")
        assert msg == '[ci_skip] Update "c/e" environment'


class TestGitCommit:
    @staticmethod
    def _run_commit(manager):
        with patch("git_commit.git_commit.GitRepoManager", return_value=manager), \
                patch("git_commit.git_commit._git_commit_lock"):
            git_commit()

    def test_removes_dcl_paths_before_checking_for_staged_changes(self):
        manager = MagicMock()
        manager._has_staged_changes.return_value = False

        self._run_commit(manager)

        stage_idx = manager.mock_calls.index(call.stage_changes())
        remove_dcl_idx = manager.mock_calls.index(call.remove_dcl_paths_from_index())
        check_idx = manager.mock_calls.index(call._has_staged_changes())
        assert stage_idx < remove_dcl_idx < check_idx

    def test_skips_commit_when_no_staged_changes_remain_after_dcl_removal(self):
        manager = MagicMock()
        manager._has_staged_changes.return_value = False

        self._run_commit(manager)

        manager.create_detached_commit.assert_not_called()
        manager.retry_cherry_pick_and_push.assert_not_called()

    def test_commits_and_pushes_when_real_changes_are_staged(self):
        manager = MagicMock()
        manager._has_staged_changes.return_value = True
        manager.create_detached_commit.return_value = "commit-sha"
        manager.snapshot_excluded_paths.return_value = ["effective-set/deployment"]

        self._run_commit(manager)

        manager.create_detached_commit.assert_called_once()
        manager.retry_cherry_pick_and_push.assert_called_once_with("commit-sha")
        manager.restore_excluded_paths.assert_called_once_with(["effective-set/deployment"])

    def test_restores_excluded_paths_even_if_push_fails(self):
        manager = MagicMock()
        manager._has_staged_changes.return_value = True
        manager.create_detached_commit.return_value = "commit-sha"
        manager.snapshot_excluded_paths.return_value = ["effective-set/deployment"]
        manager.retry_cherry_pick_and_push.side_effect = RuntimeError("push failed")

        with pytest.raises(RuntimeError):
            self._run_commit(manager)

        manager.restore_excluded_paths.assert_called_once_with(["effective-set/deployment"])


class TestRootDefinitionCollision:
    @pytest.fixture
    def repo_with_remote(self, tmp_path, monkeypatch):
        remote = tmp_path / "remote.git"
        repo_dir = tmp_path / "repo"
        _git(tmp_path, "init", "--bare", "-b", "main", str(remote))
        _git(tmp_path, "init", "-b", "main", str(repo_dir))
        _git(repo_dir, "config", "user.email", "a@b.c")
        _git(repo_dir, "config", "user.name", "t")
        (repo_dir / "README").write_text("base\n")
        _git(repo_dir, "add", "-A")
        _git(repo_dir, "commit", "-m", "base")
        _git(repo_dir, "remote", "add", "origin", str(remote))
        _git(repo_dir, "push", "-u", "origin", "main")
        base_sha = _git(repo_dir, "rev-parse", "HEAD")
        monkeypatch.delenv("IS_LOCAL_DEV_TEST_ENVGENE", raising=False)
        return repo_dir, remote, base_sha

    @staticmethod
    def _manager(repo_dir, remote):
        with patch.object(GitContext, "from_env", return_value=_context()):
            manager = GitRepoManager(repo_dir)
        manager._resolve_remote_url = lambda: str(remote)
        return manager

    @staticmethod
    def _snapshot_commit(repo_dir, base_sha, content):
        repo = Repo(repo_dir)
        repo.git.checkout("--force", "--detach", base_sha)
        common_app = repo_dir / "appdefs" / "common-app.yml"
        common_app.parent.mkdir(parents=True, exist_ok=True)
        common_app.write_text(content)
        repo.git.add("--all", "--", "appdefs")
        return repo.git.commit_tree(repo.git.write_tree(), "-p", base_sha, "-m", f"snapshot {content.strip()}").strip()

    def test_second_cherry_pick_of_divergent_root_definition_does_not_fail(self, repo_with_remote, monkeypatch, caplog, tmp_path):
        repo_dir, remote, base_sha = repo_with_remote
        first = self._snapshot_commit(repo_dir, base_sha, "rendered by env-a\n")
        second = self._snapshot_commit(repo_dir, base_sha, "rendered by env-b\n")
        report_dir = tmp_path / "collision-reports"
        monkeypatch.setenv("ROOT_DEFINITION_COLLISION_REPORT_DIR", str(report_dir))
        monkeypatch.setenv("FULL_ENV_NAME", "cluster-01/env-b")
        monkeypatch.setattr(logger, "propagate", True)

        self._manager(repo_dir, remote).retry_cherry_pick_and_push(first, retry_policy=NO_RETRY)
        assert not any(record.levelname == "WARNING" for record in caplog.records)
        assert not report_dir.exists()

        with caplog.at_level(logging.WARNING, logger=logger.name):
            self._manager(repo_dir, remote).retry_cherry_pick_and_push(second, retry_policy=NO_RETRY)

        assert _git(remote, "show", "main:appdefs/common-app.yml") == "rendered by env-b"
        assert any(record.levelname == "WARNING" for record in caplog.records)
        assert (report_dir / "cluster-01_env-b.json").read_text() == '["appdefs/common-app.yml"]'

    def test_conflict_outside_root_definitions_still_fails(self, repo_with_remote):
        repo_dir, remote, base_sha = repo_with_remote
        repo = Repo(repo_dir)
        snapshots = []
        for content in ("env-a value\n", "env-b value\n"):
            repo.git.checkout("--force", "--detach", base_sha)
            (repo_dir / "configuration").mkdir(exist_ok=True)
            (repo_dir / "configuration" / "shared.yml").write_text(content)
            repo.git.add("--all", "--", "configuration")
            snapshots.append(repo.git.commit_tree(repo.git.write_tree(), "-p", base_sha, "-m", "snapshot").strip())

        self._manager(repo_dir, remote).retry_cherry_pick_and_push(snapshots[0], retry_policy=NO_RETRY)
        with pytest.raises(RuntimeError):
            self._manager(repo_dir, remote).retry_cherry_pick_and_push(snapshots[1], retry_policy=NO_RETRY)
