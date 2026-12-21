import json
import logging
import os

import pytest

from envgenehelper import logger
from pipeline.multi_env_runner import _run_child_subprocess, run_multi_env_pipeline


class TestMultiEnvChildSubprocess:
    @pytest.mark.unit
    def test_run_child_subprocess_sets_per_env_vars(self, monkeypatch, tmp_path):
        captured: dict = {}

        class FakeProc:
            def __init__(self):
                self.stdout = open(os.devnull, encoding="utf-8")

            def wait(self):
                self.stdout.close()
                return 0

        def fake_popen(cmd, **kwargs):
            captured["env"] = kwargs["env"]
            return FakeProc()

        monkeypatch.setattr("pipeline.multi_env_runner.subprocess.Popen", fake_popen)

        worktree = tmp_path / "worktree"
        artifacts_output_dir = tmp_path / "base_repo" / "artifacts"
        _run_child_subprocess("cluster-02/env-02", worktree, tmp_path / "logs", artifacts_output_dir)

        assert captured["env"]["ENV_NAMES"] == "cluster-02/env-02"
        assert captured["env"]["FULL_ENV_NAME"] == "cluster-02/env-02"
        assert captured["env"]["CLUSTER_NAME"] == "cluster-02"
        assert captured["env"]["ENVIRONMENT_NAME"] == "env-02"
        assert captured["env"]["CI_PROJECT_DIR"] == str(worktree)
        assert captured["env"]["METRICS_COLLECTOR_RESULTS_ROOT"] == str(tmp_path)
        assert captured["env"]["ARTIFACTS_OUTPUT_DIR"] == str(artifacts_output_dir)
        assert captured["env"]["ENVGENE_FAN_OUT_CHILD"] == "1"
        assert captured["env"]["ROOT_DEFINITION_COLLISION_REPORT_DIR"] == str(
            tmp_path / "tmp" / "root-definition-collisions")


class TestRootDefinitionCollisionWarning:
    @staticmethod
    def _run_with_reports(monkeypatch, tmp_path, reports: dict[str, list[str]]):
        monkeypatch.setattr("pipeline.multi_env_runner._create_worktree", lambda *args: None)
        monkeypatch.setattr("pipeline.multi_env_runner._sparse_checkout_worktree", lambda *args: None)
        monkeypatch.setattr("pipeline.multi_env_runner._remove_worktree", lambda *args: None)

        def fake_child(full_env_name, worktree_path, logs_dir, artifacts_output_dir):
            report_dir = tmp_path / "tmp" / "root-definition-collisions"
            report_dir.mkdir(parents=True, exist_ok=True)
            (report_dir / f"{full_env_name.replace('/', '_')}.json").write_text(
                json.dumps(reports.get(full_env_name, [])))
            return 0

        monkeypatch.setattr("pipeline.multi_env_runner._run_child_subprocess", fake_child)
        monkeypatch.setattr(logger, "propagate", True)
        return run_multi_env_pipeline(["cluster-01/env-01", "cluster-02/env-02"])

    @pytest.mark.unit
    def test_collision_reports_a_run_wide_warning_naming_the_definition(self, monkeypatch, tmp_path, caplog):
        with caplog.at_level(logging.WARNING, logger=logger.name):
            result = self._run_with_reports(
                monkeypatch, tmp_path,
                {"cluster-01/env-01": ["appdefs/common-app.yml"], "cluster-02/env-02": ["appdefs/common-app.yml"]},
            )

        assert result == 0
        warnings = [r.message for r in caplog.records if r.levelno == logging.WARNING]
        assert any("appdefs/common-app.yml" in message for message in warnings)

    @pytest.mark.unit
    def test_identical_renderings_emit_no_collision_warning(self, monkeypatch, tmp_path, caplog):
        with caplog.at_level(logging.WARNING, logger=logger.name):
            result = self._run_with_reports(monkeypatch, tmp_path, {})

        assert result == 0
        assert not any("common-app" in r.message for r in caplog.records)
