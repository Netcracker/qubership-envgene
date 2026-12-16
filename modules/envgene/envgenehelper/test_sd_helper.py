import logging

import pytest

from envgene_shared.utils.yaml_utils import openYaml, writeYamlToFile

from .sd_helper import trim_committed_solution_descriptor


def write_sd(tmp_path, applications):
    sd_path = tmp_path / "sd.yaml"
    writeYamlToFile(sd_path, {"applications": applications})
    return sd_path


def read_applications(sd_path):
    sd_data = openYaml(sd_path, safe_load=True, allow_default=True, default_yaml=dict) or {}
    return sd_data.get("applications")


class TestSDHelper:
    @pytest.mark.unit
    def test_removes_applications_with_unrendered_deploy_postfix(self, tmp_path):
        sd_path = write_sd(tmp_path, [
            {"version": "app-a:1.0", "deployPostfix": "kept-ns"},
            {"version": "app-b:2.0", "deployPostfix": "gone-ns"},
        ])

        trim_committed_solution_descriptor(sd_path, {"kept-ns": "billing"})

        assert read_applications(sd_path) == [{"version": "app-a:1.0", "deployPostfix": "kept-ns"}]

    @pytest.mark.unit
    def test_leaves_descriptor_untouched_when_nothing_is_stale(self, tmp_path):
        sd_path = write_sd(tmp_path, [{"version": "app-a:1.0", "deployPostfix": "kept-ns"}])
        before = sd_path.read_text(encoding="utf-8")

        trim_committed_solution_descriptor(sd_path, {"kept-ns": "billing"})

        assert sd_path.read_text(encoding="utf-8") == before

    @pytest.mark.unit
    def test_rename_keeping_the_deploy_postfix_leaves_descriptor_unchanged(self, tmp_path):
        sd_path = write_sd(tmp_path, [{"version": "app-a:1.0", "deployPostfix": "kept-ns"}])

        trim_committed_solution_descriptor(sd_path, {"kept-ns": "new-billing-name"})

        assert read_applications(sd_path) == [{"version": "app-a:1.0", "deployPostfix": "kept-ns"}]

    @pytest.mark.unit
    def test_empty_namespace_map_with_applications_raises(self, tmp_path):
        sd_path = write_sd(tmp_path, [{"version": "app-a:1.0", "deployPostfix": "kept-ns"}])

        with pytest.raises(ValueError, match="empty"):
            trim_committed_solution_descriptor(sd_path, {})

    @pytest.mark.unit
    def test_empty_namespace_map_with_no_applications_proceeds(self, tmp_path):
        sd_path = write_sd(tmp_path, [])

        trim_committed_solution_descriptor(sd_path, {})

        assert read_applications(sd_path) == []

    @pytest.mark.unit
    def test_warns_per_removed_application(self, tmp_path, caplog, monkeypatch):
        from envgene_shared.utils.logger import logger
        monkeypatch.setattr(logger, "propagate", True)
        sd_path = write_sd(tmp_path, [
            {"version": "app-b:1.0", "deployPostfix": "gone-ns"},
            {"version": "app-c:2.0", "deployPostfix": "also-gone-ns"},
        ])

        with caplog.at_level(logging.WARNING):
            trim_committed_solution_descriptor(sd_path, {"other-ns": "billing"})

        warnings = [record.getMessage() for record in caplog.records
                    if record.levelno >= logging.WARNING]
        assert sum("app-b:1.0" in message for message in warnings) == 1
        assert sum("app-c:2.0" in message for message in warnings) == 1