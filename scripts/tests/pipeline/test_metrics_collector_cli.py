import json
import logging
import uuid
from types import SimpleNamespace

import pytest

from pipeline import instance_pipeline_report as report_module
from pipeline.metrics_collector_cli import main

DEPLOY_REPORT = {"kind": "deployReport", "apiVersion": "v2.1", "status": "SUCCESS"}


@pytest.fixture
def posts(monkeypatch, tmp_path):
    from pipeline.pipeline_parameters import PipelineParametersHandler

    for name in PipelineParametersHandler.build_params():
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DOBP_METRICS_COLLECTOR_URL", "https://collector.example.com")
    monkeypatch.setenv("METRICS_COLLECTOR_TRACE_ID", "shared-trace")
    monkeypatch.setenv("METRICS_COLLECTOR_PARENT_ID", "parent")
    monkeypatch.setenv("CI_PROJECT_DIR", str(tmp_path))
    monkeypatch.setenv("CI_PIPELINE_ID", "987654")
    monkeypatch.setenv("CI_PROJECT_ID", "12345")
    monkeypatch.setenv("CI_PIPELINE_CREATED_AT", "2026-06-12T14:00:00Z")
    monkeypatch.setenv("CI_JOB_ID", "5550001")
    monkeypatch.setenv("CI_JOB_STARTED_AT", "2026-06-12T14:00:05Z")
    monkeypatch.setenv("ENV_NAMES", "cluster-01/env-01")
    monkeypatch.delenv("METRICS_COLLECTOR_RESULTS_ROOT", raising=False)
    monkeypatch.delenv("CI_JOB_STATUS", raising=False)
    for name in ("CI_SERVER_URL", "CI_SERVER_TLS_CA_FILE"):
        monkeypatch.delenv(name, raising=False)
    report_module.server_time.cache_clear()
    calls = []
    monkeypatch.setattr(
        "pipeline.metrics_collector_activity.requests.post",
        lambda *args, **kwargs: calls.append(json.loads(kwargs["data"])) or SimpleNamespace(ok=True),
    )
    return calls


def _env_prepare_report(pipeline_type="GITLAB_DEPLOY", operation_type="DEPLOY", bgd_operation=None):
    """The report file as env-prepare leaves it for the sync job."""
    config_params = {"PIPELINE_TYPE": pipeline_type, "OPERATION_TYPE": operation_type}
    if bgd_operation is not None:
        config_params["BGD_OPERATION"] = bgd_operation
    config = report_module.config_entries({}, config_params)
    report = report_module.new_report(config)
    report_module.start_stage(report, "env-prepare")
    report_module.finish_stage(report, "env-prepare", "SUCCESS",
                               data={"kind": "EnvPrepareReport", "apiVersion": "v1", "steps": []})
    report_module.save_report(report)
    return report


def _run_sync(monkeypatch, tmp_path, job_status, deploy_report=DEPLOY_REPORT):
    monkeypatch.setenv("CI_JOB_ID", "5550002")
    if deploy_report is not None:
        (tmp_path / "deploy-report.json").write_text(
            deploy_report if isinstance(deploy_report, str) else json.dumps(deploy_report), encoding="utf-8")
    assert main(["job-start", "--job", "sync"]) == 0
    monkeypatch.setenv("CI_JOB_STATUS", job_status)
    assert main(["job-end", "--job", "sync"]) == 0


def _stages(event):
    return {stage["name"]: stage for stage in event["data"]["stages"]}


@pytest.mark.unit
def test_sync_job_end_nests_deploy_report(monkeypatch, tmp_path, posts):
    _env_prepare_report()

    _run_sync(monkeypatch, tmp_path, "success")

    assert [event["type"] for event in posts] == ["running", "stop"]
    sync = _stages(posts[-1])["sync"]
    assert sync["status"] == "SUCCESS"
    assert sync["data"] == DEPLOY_REPORT
    assert sync["id"] == "5550002"
    assert posts[-1]["status"] == posts[-1]["data"]["status"] == "SUCCESS"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("pipeline_type", "operation_type", "bgd_operation"),
    [
        ("LEGACY", "DEPLOY", None),
        ("GITLAB_DEPLOY", "clean", None),
        ("GITLAB_DEPLOY", "BGD", "promote"),
        ("GITLAB_DEPLOY", "BGD", "commit"),
        ("GITLAB_DEPLOY", "BGD", "rollback"),
    ],
)
def test_env_prepare_end_without_sync_sends_stop_with_skipped(monkeypatch, posts, pipeline_type, operation_type,
                                                              bgd_operation):
    report = _env_prepare_report(pipeline_type, operation_type, bgd_operation)
    report_module.start_stage(report, "env-prepare")
    report_module.save_report(report)
    monkeypatch.setenv("CI_JOB_STATUS", "success")

    assert main(["job-end", "--job", "env-prepare"]) == 0

    assert [event["type"] for event in posts] == ["stop"]
    assert _stages(posts[0])["sync"] == {"name": "sync", "status": "SKIPPED"}
    assert posts[0]["status"] == "SUCCESS"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("pipeline_type", "operation_type", "bgd_operation"),
    [("gitlab_deploy", "DEPLOY", None), ("gitlab_deploy", "BGD", "warmup")],
)
def test_env_prepare_end_with_sync_sends_running(monkeypatch, posts, pipeline_type, operation_type, bgd_operation):
    _env_prepare_report(pipeline_type, operation_type, bgd_operation)
    monkeypatch.setenv("CI_JOB_STATUS", "success")

    assert main(["job-end", "--job", "env-prepare"]) == 0

    assert [event["type"] for event in posts] == ["running"]
    assert posts[0]["status"] == "IN_PROGRESS"
    assert list(_stages(posts[0])) == ["env-prepare"]


@pytest.mark.unit
def test_env_prepare_failure_before_sync_sends_stop_with_not_started(monkeypatch, posts):
    _env_prepare_report()
    monkeypatch.setenv("CI_JOB_STATUS", "failed")

    assert main(["job-end", "--job", "env-prepare"]) == 0

    assert [event["type"] for event in posts] == ["stop"]
    stages = _stages(posts[0])
    assert stages["env-prepare"]["status"] == "FAILED"
    assert stages["sync"] == {"name": "sync", "status": "NOT_STARTED"}
    assert posts[0]["status"] == "FAILED"


@pytest.mark.unit
def test_sync_job_end_failed_keeps_deploy_report(monkeypatch, tmp_path, posts):
    _env_prepare_report()

    _run_sync(monkeypatch, tmp_path, "failed", {**DEPLOY_REPORT, "status": "FAILED"})

    sync = _stages(posts[-1])["sync"]
    assert sync["status"] == "FAILED"
    assert sync["data"]["status"] == "FAILED"
    assert posts[-1]["status"] == posts[-1]["data"]["status"] == "FAILED"


@pytest.mark.unit
@pytest.mark.parametrize("deploy_report", [None, "{not json", "[1, 2]"])
def test_sync_job_end_without_deploy_report(monkeypatch, tmp_path, posts, caplog, deploy_report):
    _env_prepare_report()

    with caplog.at_level(logging.WARNING):
        _run_sync(monkeypatch, tmp_path, "success", deploy_report)

    assert posts[-1]["type"] == "stop"
    sync = _stages(posts[-1])["sync"]
    assert sync["status"] == "SUCCESS"
    assert {"startedAt", "finishedAt", "time"} <= set(sync)
    assert "data" not in sync
    assert any(record.levelno == logging.WARNING for record in caplog.records)


@pytest.mark.unit
def test_lifecycle_with_sync(monkeypatch, tmp_path, posts):
    monkeypatch.setenv("PIPELINE_TYPE", "GITLAB_DEPLOY")
    monkeypatch.delenv("OPERATION_TYPE", raising=False)
    monkeypatch.setenv("ENV_BUILDER", "True")
    monkeypatch.delenv("DEPLOYMENT_SESSION_ID", raising=False)

    assert main(["job-start", "--job", "env-prepare"]) == 0
    monkeypatch.setenv("CI_JOB_STATUS", "success")
    assert main(["job-end", "--job", "env-prepare"]) == 0
    monkeypatch.delenv("CI_JOB_STATUS")
    _run_sync(monkeypatch, tmp_path, "success")

    assert [event["type"] for event in posts] == ["start", "running", "running", "stop"]
    assert {event["traceid"] for event in posts} == {"shared-trace"}
    assert {event["parentid"] for event in posts} == {"parent"}
    assert [list(_stages(event)) for event in posts] == [
        ["env-prepare"], ["env-prepare"], ["env-prepare", "sync"], ["env-prepare", "sync"],
    ]
    config = {entry["name"]: entry for entry in posts[0]["data"]["config"]}
    assert all(event["data"]["kind"] == "EnvGeneInstancePipelineReport" for event in posts)
    assert all(event["data"]["apiVersion"] == "v2" for event in posts)
    assert config["ENV_BUILDER"]["value"] == "True"
    assert config["ENV_BUILDER"]["source"] == {"kind": "INPUT_VAR"}
    assert config["PIPELINE_TYPE"]["source"] == {"kind": "INPUT_VAR"}
    assert config["OPERATION_TYPE"]["source"] == {"kind": "DEFAULT_VAR"}
    assert "DEPLOYMENT_SESSION_ID" not in config
    assert posts[-1]["data"]["config"] == posts[0]["data"]["config"]
    assert [event["status"] for event in posts] == ["IN_PROGRESS", "IN_PROGRESS", "IN_PROGRESS", "SUCCESS"]


@pytest.mark.unit
def test_lifecycle_without_sync(monkeypatch, posts):
    monkeypatch.setenv("PIPELINE_TYPE", "LEGACY")

    assert main(["job-start", "--job", "env-prepare"]) == 0
    monkeypatch.setenv("CI_JOB_STATUS", "success")
    assert main(["job-end", "--job", "env-prepare"]) == 0

    assert [event["type"] for event in posts] == ["start", "stop"]
    assert _stages(posts[-1])["sync"]["status"] == "SKIPPED"


@pytest.mark.unit
def test_cluster_and_environment_names_build_env_names(monkeypatch, posts):
    monkeypatch.delenv("ENV_NAMES")
    monkeypatch.setenv("CLUSTER_NAME", "cluster-01")
    monkeypatch.setenv("ENVIRONMENT_NAME", "dev")

    assert main(["job-start", "--job", "env-prepare"]) == 0

    config = {entry["name"]: entry for entry in posts[0]["data"]["config"]}
    assert config["ENV_NAMES"] == {"name": "ENV_NAMES", "value": "cluster-01/dev", "source": {"kind": "DEFAULT_VAR"}}
    assert config["CLUSTER_NAME"]["source"] == {"kind": "INPUT_VAR"}


@pytest.mark.unit
def test_cancelled_sync_rolls_pipeline_to_cancelled(monkeypatch, tmp_path, posts):
    _env_prepare_report()

    _run_sync(monkeypatch, tmp_path, "canceled", {**DEPLOY_REPORT, "status": "CANCELLED"})

    sync = _stages(posts[-1])["sync"]
    assert sync["status"] == "CANCELLED"
    assert posts[-1]["status"] == posts[-1]["data"]["status"] == "CANCELLED"


@pytest.mark.unit
def test_empty_inputs_are_defaults_or_omitted(monkeypatch, posts):
    monkeypatch.setenv("PIPELINE_TYPE", "")
    monkeypatch.setenv("PROFILE", "")
    monkeypatch.setenv("SD_VERSION", "")

    assert main(["job-start", "--job", "env-prepare"]) == 0

    config = {entry["name"]: entry for entry in posts[0]["data"]["config"]}
    assert config["PIPELINE_TYPE"] == {"name": "PIPELINE_TYPE", "value": "LEGACY",
                                       "source": {"kind": "DEFAULT_VAR"}}
    assert "PROFILE" not in config
    assert "SD_VERSION" not in config


@pytest.mark.unit
def test_stop_is_sent_once_per_job(monkeypatch, posts):
    _env_prepare_report("LEGACY")
    monkeypatch.setenv("CI_JOB_STATUS", "success")

    monkeypatch.setattr(report_module, "server_time", lambda: "2026-06-12T14:05:00Z")
    assert main(["job-end", "--job", "env-prepare"]) == 0
    monkeypatch.setattr(report_module, "server_time", lambda: "2026-06-12T14:09:00Z")
    assert main(["job-end", "--job", "env-prepare"]) == 0

    assert [event["type"] for event in posts] == ["stop"]
    assert report_module.load_report()["finishedAt"] == "2026-06-12T14:05:00Z"


@pytest.mark.unit
def test_trace_id_can_be_exported_and_reused(monkeypatch, capsys):
    monkeypatch.setenv("DOBP_METRICS_COLLECTOR_URL", "https://collector.example.com")
    monkeypatch.delenv("METRICS_COLLECTOR_TRACE_ID", raising=False)
    assert main(["trace-id"]) == 0
    trace_id = capsys.readouterr().out.strip()
    assert str(uuid.UUID(trace_id, version=4)) == trace_id
    monkeypatch.setenv("METRICS_COLLECTOR_TRACE_ID", trace_id)
    assert main(["trace-id"]) == 0
    assert capsys.readouterr().out.strip() == trace_id


@pytest.mark.unit
def test_multi_env_job_start_writes_nothing_and_posts_nothing(monkeypatch, posts):
    monkeypatch.setenv("ENV_NAMES", "cluster-01/env-01,cluster-01/env-02")
    monkeypatch.setenv("PIPELINE_TYPE", "LEGACY")

    assert main(["job-start", "--job", "env-prepare"]) == 0
    monkeypatch.setenv("CI_JOB_STATUS", "success")
    assert main(["job-end", "--job", "env-prepare"]) == 0

    assert posts == []
    assert report_module.load_report() is None


@pytest.mark.unit
def test_disabled_collector_posts_nothing(monkeypatch, tmp_path, posts, capsys):
    monkeypatch.delenv("DOBP_METRICS_COLLECTOR_URL")
    (tmp_path / "deploy-report.json").write_text(json.dumps(DEPLOY_REPORT), encoding="utf-8")

    for command in (["trace-id"], ["job-start", "--job", "env-prepare"], ["job-end", "--job", "env-prepare"],
                    ["job-start", "--job", "sync"], ["job-end", "--job", "sync"]):
        assert main(command) == 0

    assert posts == []
    assert capsys.readouterr().out == ""
    assert not (tmp_path / ".metrics-collector-client").exists()


def _fail_post(failure):
    def post(*args, **kwargs):
        if failure == "connection":
            import requests
            raise requests.ConnectionError("collector unavailable")
        return SimpleNamespace(ok=False, status_code=500, text="internal error")
    return post


@pytest.mark.unit
@pytest.mark.parametrize("failure", ["http-500", "connection", "unreadable-state", "unwritable-state"])
@pytest.mark.parametrize("command", [["job-start", "--job", "env-prepare"], ["job-end", "--job", "env-prepare"],
                                     ["job-start", "--job", "sync"], ["job-end", "--job", "sync"]])
def test_commands_exit_zero_on_collector_error(monkeypatch, posts, caplog, failure, command):
    monkeypatch.setenv("PIPELINE_TYPE", "GITLAB_DEPLOY")
    _env_prepare_report()
    if failure in ("http-500", "connection"):
        monkeypatch.setattr("pipeline.metrics_collector_activity.requests.post", _fail_post(failure))
    elif failure == "unreadable-state":
        report_module.report_path().write_text("{not json", encoding="utf-8")
    else:
        def unwritable(report):
            raise PermissionError("state directory is read-only")
        monkeypatch.setattr(report_module, "save_report", unwritable)

    with caplog.at_level(logging.WARNING):
        assert main(command) == 0

    if failure == "unreadable-state" and command == ["job-start", "--job", "env-prepare"]:
        # job-start of env-prepare does not read the old file: it starts a new report over it.
        assert report_module.load_report()["stages"][0]["status"] == "IN_PROGRESS"
        return
    assert any(record.levelno == logging.WARNING for record in caplog.records)


@pytest.mark.unit
@pytest.mark.parametrize("command", ["job-start", "job-end"])
def test_sync_without_report_file_sends_reduced_report(monkeypatch, tmp_path, posts, caplog, command):
    monkeypatch.setenv("CI_JOB_ID", "5550002")
    monkeypatch.setenv("CI_JOB_STATUS", "failed")
    (tmp_path / "deploy-report.json").write_text(json.dumps(DEPLOY_REPORT), encoding="utf-8")

    with caplog.at_level(logging.WARNING):
        assert main([command, "--job", "sync"]) == 0

    event = posts[0]
    assert event["type"] == ("running" if command == "job-start" else "stop")
    assert event["data"]["config"] == []
    stages = _stages(event)
    assert list(stages) == ["env-prepare", "sync"]
    assert stages["env-prepare"] == {"name": "env-prepare", "status": "UNKNOWN"}
    assert stages["sync"]["id"] == "5550002"
    if command == "job-end":
        assert stages["sync"]["status"] == "FAILED"
        assert stages["sync"]["data"] == DEPLOY_REPORT
        assert event["status"] == "FAILED"
    assert any(record.levelno == logging.WARNING for record in caplog.records)
