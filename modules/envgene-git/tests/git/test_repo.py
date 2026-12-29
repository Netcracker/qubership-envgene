import os
import shutil
from unittest.mock import MagicMock, patch

import pytest
from git import GitCommandError, Repo

from envgene.core.enums import PipelineType
from envgene.git.repo import GitContext, GitRepoManager


def make_context(**overrides):
    defaults = {
        "platform": "gitlab",
        "server_protocol": "https",
        "server_host": "gitlab.example.com",
        "project_path": "org/repo",
        "ref_name": "main",
        "user_email": "ci@example.com",
        "user_name": "ci-bot",
        "token": "secret-token",
        "commit_sha": "abc123",
    }
    return GitContext(**{**defaults, **overrides})


def make_manager(ctx=None, **kwargs):
    if ctx is None:
        ctx = make_context()
    with patch("envgene.git.repo.Repo"), \
            patch.object(GitContext, "from_env", return_value=ctx):
        manager = GitRepoManager(**{"sbom_cache_enabled": True, **kwargs})
    manager.repo.git.execute = MagicMock()
    return manager


def test_sbom_cache_flag_is_required():
    with pytest.raises(TypeError, match="sbom_cache_enabled"):
        GitRepoManager()


class TestGetExcludedPaths:
    def test_gitlab_deploy_keeps_topology_and_pipeline_stageable(self):
        manager = make_manager()
        with patch.dict(os.environ, {
            "PIPELINE_TYPE": PipelineType.GITLAB_DEPLOY.value,
            "FULL_ENV_NAME": "cluster/env",
        }, clear=False):
            assert manager._get_excluded_paths() == [
                "environments/cluster/env/Inventory/delta-deploy-plan.yml",
                "environments/cluster/env/Inventory/namespace-map.yml",
            ]

    def test_gitlab_deploy_identifies_contexts_for_dcl(self):
        manager = make_manager()
        with patch.dict(os.environ, {
            "PIPELINE_TYPE": PipelineType.GITLAB_DEPLOY.value,
            "FULL_ENV_NAME": "cluster/env",
        }, clear=False):
            assert manager._get_dcl_paths() == [
                "environments/cluster/env/effective-set/deployment",
                "environments/cluster/env/effective-set/cleanup",
                "environments/cluster/env/effective-set/runtime",
            ]

    def test_legacy_keeps_all_effective_set_contexts_stageable(self):
        manager = make_manager()
        with patch.dict(os.environ, {
            "PIPELINE_TYPE": "LEGACY",
            "FULL_ENV_NAME": "cluster/env",
        }, clear=False):
            assert manager._get_dcl_paths() == []

    def test_gitlab_deploy_removes_dcl_contexts_from_index(self):
        manager = make_manager()
        manager.repo.git.rm = MagicMock()
        with patch.dict(os.environ, {
            "PIPELINE_TYPE": PipelineType.GITLAB_DEPLOY.value,
            "FULL_ENV_NAME": "cluster/env",
        }, clear=False):
            manager.remove_dcl_paths_from_index()

        manager.repo.git.rm.assert_called_once_with(
            "--cached",
            "-r",
            "--ignore-unmatch",
            "--",
            "environments/cluster/env/effective-set/deployment",
            "environments/cluster/env/effective-set/cleanup",
            "environments/cluster/env/effective-set/runtime",
        )

    def test_returns_empty_when_full_env_name_missing(self):
        manager = make_manager()
        with patch.dict(os.environ, {"PIPELINE_TYPE": PipelineType.GITLAB_DEPLOY.value}, clear=False):
            os.environ.pop("FULL_ENV_NAME", None)
            assert manager._get_excluded_paths() == []

    def test_returns_deploy_plan_paths_only_for_non_deploy_pipeline(self):
        manager = make_manager()
        with patch.dict(os.environ, {
            "PIPELINE_TYPE": "ENV_BUILDER",
            "FULL_ENV_NAME": "cluster/env",
        }, clear=False):
            assert manager._get_excluded_paths() == [
                "environments/cluster/env/Inventory/delta-deploy-plan.yml",
                "environments/cluster/env/Inventory/namespace-map.yml",
            ]


class TestResolveRemoteUrl:
    def test_gitlab(self):
        ctx = make_context(platform="gitlab", server_protocol="https",
                           server_host="gitlab.example.com", project_path="org/repo",
                           user_name="ci-bot", token="tok")
        manager = make_manager(ctx)
        assert manager._resolve_remote_url() == "https://ci-bot:tok@gitlab.example.com/org/repo.git"

    def test_github(self):
        ctx = make_context(platform="github", server_protocol="https",
                           server_host="github.com", project_path="org/repo",
                           token="gh-tok")
        manager = make_manager(ctx)
        assert manager._resolve_remote_url() == "https://gh-tok@github.com/org/repo.git"


class TestStageChanges:
    @pytest.mark.parametrize("enabled", [True, False])
    @pytest.mark.parametrize("cached", [True, False])
    @pytest.mark.parametrize("regenerated", [True, False])
    def test_sbom_cache_committed_state_and_working_files(self, tmp_path, monkeypatch, enabled, cached, regenerated):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("FULL_ENV_NAME", "cluster/env")
        (tmp_path / "configuration").mkdir()
        (tmp_path / "configuration" / "config.yml").write_text("crypt: false\n")
        sboms = tmp_path / "sboms"
        if cached:
            (sboms / "app").mkdir(parents=True)
            (sboms / "app" / "app-1.0.sbom.json").write_text("old")
            (sboms / "legacy.sbom.json").write_text("old")

        repo = Repo.init(tmp_path)
        with repo.config_writer() as config_writer:
            config_writer.set_value("user", "name", "Test")
            config_writer.set_value("user", "email", "test@example.com")
        repo.git.add("--all")
        repo.index.commit("Initial state")

        if not enabled and sboms.exists():
            shutil.rmtree(sboms)
        if regenerated:
            (sboms / "app").mkdir(parents=True, exist_ok=True)
            (sboms / "app" / "app-1.0.sbom.json").write_text("fresh")

        manager = make_manager(sbom_cache_enabled=enabled)
        manager.repo = repo
        manager.stage_changes(["configuration", "sboms"])
        sha = manager.create_detached_commit("Generated environment")
        committed_paths = {item.path for item in repo.commit(sha).tree.traverse()}
        assert ("sboms" in committed_paths) is (enabled and (cached or regenerated))

        snapshot = manager.snapshot_excluded_paths()
        repo.git.checkout("--force", "--detach", sha)
        manager.restore_excluded_paths(snapshot)
        if regenerated:
            assert (sboms / "app" / "app-1.0.sbom.json").read_text() == "fresh"
        elif not enabled:
            assert not sboms.exists()

    def test_filters_nonexistent_paths(self, tmp_path):
        existing = tmp_path / "environments" / "cluster" / "env"
        existing.mkdir(parents=True)

        manager = make_manager()
        manager.repo.git.add = MagicMock()
        manager.repo.git.ls_files = MagicMock(return_value="")
        manager.repo.git.diff = MagicMock(side_effect=["", (1, "", "")])

        manager.stage_changes([str(existing), "/nonexistent/path"])

        added_paths = manager.repo.git.add.call_args[0]
        assert str(existing) in added_paths
        assert "/nonexistent/path" not in added_paths

    def test_includes_deleted_tracked_paths(self, tmp_path):
        deleted = tmp_path / "environments" / "cluster" / "env" / "deleted.yml"

        manager = make_manager()
        manager.repo.git.add = MagicMock()
        manager.repo.git.ls_files = MagicMock(return_value=str(deleted))
        manager.repo.git.diff = MagicMock(side_effect=["", (1, "", "")])

        manager.stage_changes([str(deleted)])

        added_paths = manager.repo.git.add.call_args[0]
        assert str(deleted) in added_paths

    def test_raises_on_unexpected_exit_code(self):
        manager = make_manager()
        manager.repo.git.add = MagicMock()
        manager.repo.git.diff = MagicMock(side_effect=["", (2, "", "")])

        with pytest.raises(RuntimeError):
            manager.stage_changes([])

class TestCherryPickAndPush:
    def test_skips_commit_on_empty_cherry_pick_after_conflict_resolution(self):
        manager = make_manager()
        manager._fetch = MagicMock()
        manager.repo.git.cherry_pick = MagicMock(
            side_effect=[GitCommandError("cherry-pick", 1, "conflict"), None]
        )
        manager.repo.git.status = MagicMock(return_value="")
        manager._has_staged_changes = MagicMock(return_value=False)

        manager._cherry_pick_and_push("deadbeef")

        manager.repo.git.cherry_pick.assert_called_with("--skip", with_exceptions=False)
        manager.repo.git.push.assert_not_called()

    def test_aborts_on_cherry_pick_with_unresolved_conflicts(self):
        manager = make_manager()
        manager._fetch = MagicMock()
        manager.repo.git.cherry_pick = MagicMock(
            side_effect=[GitCommandError("cherry-pick", 1, "conflict"), None]
        )
        manager.repo.git.status = MagicMock(return_value="UU some/file.yml")

        with pytest.raises(RuntimeError):
            manager._cherry_pick_and_push("deadbeef")

        manager.repo.git.cherry_pick.assert_called_with("--abort", with_exceptions=False)

    def test_aborts_on_cherry_pick_os_error(self):
        manager = make_manager()
        manager._fetch = MagicMock()
        manager.repo.git.cherry_pick = MagicMock(side_effect=[OSError("disk full"), None])

        with pytest.raises(RuntimeError):
            manager._cherry_pick_and_push("deadbeef")

        manager.repo.git.cherry_pick.assert_called_with("--abort", with_exceptions=False)

    def test_raises_without_abort_on_push_error(self):
        manager = make_manager()
        manager._fetch = MagicMock()
        manager.repo.git.cherry_pick = MagicMock()
        manager.repo.git.push = MagicMock(side_effect=GitCommandError("push", 1, "rejected"))

        with pytest.raises(RuntimeError):
            manager._cherry_pick_and_push("deadbeef")

        manager.repo.git.cherry_pick.assert_called_once()


class TestSparseCheckoutCleanKeepsMetricsState:
    @staticmethod
    def _run_clean(tmp_path, monkeypatch, results_root):
        from git import Repo
        if results_root is None:
            monkeypatch.delenv("METRICS_COLLECTOR_RESULTS_ROOT", raising=False)
        else:
            monkeypatch.setenv("METRICS_COLLECTOR_RESULTS_ROOT", results_root)
        repo = Repo.init(tmp_path)
        manager = make_manager()
        manager.repo = repo
        state_dirs = {tmp_path} | ({tmp_path / results_root} if results_root else set())
        for directory in state_dirs:
            (directory / ".metrics-collector-client" / "state").mkdir(parents=True)
            (directory / ".metrics-collector-client" / "state" / "a.json").write_text("{}")
            (directory / ".metrics-collector-trace-id").write_text("trace")
        (tmp_path / "stray.txt").write_text("x")
        repo.git.clean("-ffd", *manager._metrics_collector_clean_excludes())
        return state_dirs

    def test_default_root_state_survives_clean(self, tmp_path, monkeypatch):
        (state_root,) = self._run_clean(tmp_path, monkeypatch, None)
        assert (state_root / ".metrics-collector-client" / "state" / "a.json").exists()
        assert (state_root / ".metrics-collector-trace-id").exists()
        assert not (tmp_path / "stray.txt").exists()

    def test_configured_tmp_root_state_survives_clean(self, tmp_path, monkeypatch):
        for state_root in self._run_clean(tmp_path, monkeypatch, "tmp"):
            assert (state_root / ".metrics-collector-client" / "state" / "a.json").exists()
            assert (state_root / ".metrics-collector-trace-id").exists()
        assert not (tmp_path / "stray.txt").exists()

    def test_root_outside_repo_is_not_excluded(self, tmp_path, monkeypatch):
        monkeypatch.setenv("METRICS_COLLECTOR_RESULTS_ROOT", str(tmp_path.parent / "elsewhere"))
        from git import Repo
        manager = make_manager()
        manager.repo = Repo.init(tmp_path)
        excludes = manager._metrics_collector_clean_excludes()
        assert excludes == ["-e", "/.metrics-collector-trace-id", "-e", "/.metrics-collector-client/"]
