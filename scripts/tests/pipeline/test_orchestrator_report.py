import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from pipeline import instance_pipeline_report as report_module
from pipeline import orchestrator


@pytest.fixture
def collector(monkeypatch):
    monkeypatch.setenv("DOBP_METRICS_COLLECTOR_URL", "https://collector.example.com")
    monkeypatch.setenv("METRICS_COLLECTOR_TRACE_ID", "shared-trace")
    monkeypatch.setenv("CI_PIPELINE_ID", "987654")
    monkeypatch.setenv("CI_PROJECT_ID", "12345")
    monkeypatch.setenv("CI_JOB_ID", "5550001")
    monkeypatch.delenv("ENVGENE_FAN_OUT_CHILD", raising=False)
    monkeypatch.delenv("METRICS_COLLECTOR_RESULTS_ROOT", raising=False)
    posts = []
    monkeypatch.setattr(
        "pipeline.metrics_collector_activity.requests.post",
        lambda *args, **kwargs: posts.append(json.loads(kwargs["data"])) or SimpleNamespace(ok=True),
    )
    return posts


@pytest.fixture
def no_steps(monkeypatch):
    """Every step is skipped, so run_single_env_pipeline() only records its results."""
    ctx = Mock(params={"ENV_NAMES": "cluster-01/env-01", "ENV_BUILDER": True, "PIPELINE_TYPE": "LEGACY"},
               sensitive_params=[], work_dir=".")
    monkeypatch.setattr(orchestrator.PipelineParametersHandler, "from_env", lambda: ctx)
    for cls in orchestrator.PipelineStep.__subclasses__():
        monkeypatch.setattr(cls, "should_run", lambda self, ctx: False)
    monkeypatch.setattr(orchestrator, "copy_env_artifact", lambda ctx: None)
    monkeypatch.setattr(orchestrator, "finalize_artifacts", lambda *args, **kwargs: None)
    return ctx


@pytest.mark.unit
def test_dispatch_reports_raw_value(monkeypatch, collector, no_steps):
    monkeypatch.setenv("ENV_NAMES", "cluster-01/env-01")
    monkeypatch.setenv("ENV_BUILDER", "True")

    assert orchestrator.dispatch() == 0

    config = {entry["name"]: entry for entry in report_module.load_report()["config"]}
    assert config["ENV_BUILDER"] == {"name": "ENV_BUILDER", "value": "True", "source": {"kind": "INPUT_VAR"}}
    assert config["PIPELINE_TYPE"] == {"name": "PIPELINE_TYPE", "value": "LEGACY", "source": {"kind": "DEFAULT_VAR"}}


@pytest.mark.unit
def test_orchestrator_sends_no_events_and_records_env_prepare(monkeypatch, collector, no_steps):
    monkeypatch.setenv("ENV_NAMES", "cluster-01/env-01")

    assert orchestrator.dispatch() == 0

    assert collector == []
    stage = report_module.load_report()["stages"][0]
    assert stage["name"] == "env-prepare"
    assert stage["data"]["kind"] == "EnvPrepareReport"
    assert stage["data"]["steps"][-1] == {"name": "copy_env_artifact", "status": "SUCCESS", "time": "0:00:00"}


@pytest.mark.unit
def test_fan_out_child_writes_no_report(monkeypatch, collector, no_steps):
    monkeypatch.setenv("ENV_NAMES", "cluster-01/env-01")
    monkeypatch.setenv("ENVGENE_FAN_OUT_CHILD", "1")

    assert orchestrator.dispatch() == 0

    assert report_module.load_report() is None
    assert collector == []
