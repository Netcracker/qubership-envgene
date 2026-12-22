import json
import logging
import os
from types import SimpleNamespace

import requests
import pytest
import uuid

from pipeline.metrics_collector_activity import (
    MAX_EVENT_BODY_BYTES,
    MetricsCollectorActivity,
    build_structured_event_body,
    resolve_technical_version,
    resolve_trace_id,
    serialize_step_results,
)


class _Response:
    ok = True
    status_code = 202
    text = '{"result":"accepted"}'


class _ErrorResponse:
    ok = False
    status_code = 400
    text = '{"error":"type must be start, stop, or start_and_stop"}'


def test_resolve_trace_id_uses_parent_value(monkeypatch):
    monkeypatch.setenv("METRICS_COLLECTOR_TRACE_ID", "parent-trace")

    assert resolve_trace_id() == "parent-trace"


def test_resolve_trace_id_generates_and_exports_value(monkeypatch):
    monkeypatch.delenv("METRICS_COLLECTOR_TRACE_ID", raising=False)
    trace_id = resolve_trace_id()
    parsed = uuid.UUID(trace_id)
    
    assert str(parsed) == trace_id
    assert parsed.version == 4
    assert trace_id == os.environ["METRICS_COLLECTOR_TRACE_ID"]


def test_build_structured_event_body_contains_cloudevent_fields(monkeypatch):
    monkeypatch.delenv("CI_JOB_IMAGE", raising=False)
    monkeypatch.setenv("CI_PROJECT_URL", "https://gitlab.example.com/platform/env-instance-repo")
    monkeypatch.setenv("CI_JOB_NAME", "instance_pipeline")
    monkeypatch.setenv("CI_JOB_ID", "5550001")
    monkeypatch.setenv("ENVGENE_VERSION", "1.2.3")
    monkeypatch.setenv("CI_PIPELINE_ID", "987654")
    monkeypatch.setenv("CI_PROJECT_ID", "12345")

    body, headers = build_structured_event_body(
        event_type="start",
        status="IN_PROGRESS",
        trace_id="trace-1",
        parent_id="parent-1",
        data={"kind": "EnvGeneInstancePipelineReport", "apiVersion": "v2"},
    )

    event = json.loads(body)
    content_type = headers.get("Content-Type") or headers.get("content-type")
    assert content_type.startswith("application/cloudevents+json")
    assert event["specversion"] == "1.0"
    assert event["source"] == "https://gitlab.example.com/platform/env-instance-repo"
    assert event["type"] == "start"
    assert event["kind"] == "pipeline"
    assert event["kindversion"] == "1.0"
    assert event["traceid"] == "trace-1"
    assert event["parentid"] == "parent-1"
    assert event["technicalname"] == "envgene-instance-pipeline:instance_pipeline"
    assert event["technicalversion"] == "1.2.3"
    assert event["datacontenttype"] == "application/json"
    assert event["subject"] == "5550001"
    assert event["jobid"] == "5550001"
    assert event["pipelineid"] == "987654"
    assert event["projectid"] == "12345"
    assert event["status"] == "IN_PROGRESS"
    assert event["data"] == {"kind": "EnvGeneInstancePipelineReport", "apiVersion": "v2"}


def test_build_structured_event_body_omits_empty_parent_id(monkeypatch):
    monkeypatch.delenv("CI_JOB_IMAGE", raising=False)
    monkeypatch.setenv("CI_JOB_ID", "job-1")
    monkeypatch.delenv("CI_JOB_NAME", raising=False)
    monkeypatch.delenv("ENVGENE_VERSION", raising=False)

    body, _ = build_structured_event_body(
        event_type="start", status="IN_PROGRESS", trace_id="trace-1", parent_id=" ", data={},
    )

    event = json.loads(body)
    assert "parentid" not in event
    assert event["technicalname"] == "envgene-instance-pipeline:"
    assert event["subject"] == "job-1"
    assert event["technicalversion"] == ""


def test_resolve_technical_version_reports_the_job_image_and_warns_on_the_mismatch(monkeypatch, caplog):
    monkeypatch.setenv(
        "CI_JOB_IMAGE", "artifactorycn.example:17008/product/envgene_build:feature_pdpldevops-27508")
    monkeypatch.setenv("ENVGENE_VERSION", "v3.38.0")

    with caplog.at_level(logging.WARNING):
        assert resolve_technical_version() == "feature_pdpldevops-27508"

    assert [record.levelno for record in caplog.records] == [logging.WARNING]
    assert "v3.38.0" in caplog.text and "feature_pdpldevops-27508" in caplog.text


def test_resolve_technical_version_keeps_the_pinned_version_when_the_job_image_agrees(monkeypatch, caplog):
    monkeypatch.setenv("CI_JOB_IMAGE", "registry.example:17107/product/envgene:v3.38.0")
    monkeypatch.setenv("ENVGENE_VERSION", "v3.38.0")

    with caplog.at_level(logging.WARNING):
        assert resolve_technical_version() == "v3.38.0"

    assert caplog.records == []


def test_resolve_technical_version_reports_the_job_image_when_no_version_is_pinned(monkeypatch, caplog):
    monkeypatch.delenv("ENVGENE_VERSION", raising=False)
    monkeypatch.setenv("CI_JOB_IMAGE", "registry.example:17107/product/envgene:v3.38.0")

    with caplog.at_level(logging.WARNING):
        assert resolve_technical_version() == "v3.38.0"

    assert [record.levelno for record in caplog.records] == [logging.WARNING]


def test_resolve_technical_version_falls_back_to_the_pinned_version_when_the_image_fails_to_parse(
        monkeypatch, caplog):
    def unparseable(reference):
        raise RuntimeError("unexpected image reference")

    monkeypatch.setattr("pipeline.metrics_collector_activity._image_tag", unparseable)
    monkeypatch.setenv("CI_JOB_IMAGE", "registry.example:17107/product/envgene:v3.38.0")
    monkeypatch.setenv("ENVGENE_VERSION", "v3.38.0")

    with caplog.at_level(logging.WARNING):
        assert resolve_technical_version() == "v3.38.0"

    assert [record.levelno for record in caplog.records] == [logging.WARNING]


@pytest.mark.parametrize("job_image, warns", [
    ("", False),
    ("registry.example:5000/product/envgene", True),
    ("registry.example/product/envgene@sha256:" + "0" * 64, True),
])
def test_resolve_technical_version_falls_back_when_the_job_image_has_no_tag(monkeypatch, caplog, job_image, warns):
    monkeypatch.setenv("CI_JOB_IMAGE", job_image)
    monkeypatch.setenv("ENVGENE_VERSION", "v3.38.0")

    with caplog.at_level(logging.WARNING):
        assert resolve_technical_version() == "v3.38.0"

    expected = [logging.WARNING] if warns else []
    assert [record.levelno for record in caplog.records] == expected


def test_build_structured_event_body_reports_the_version_of_the_job_image(monkeypatch):
    monkeypatch.setenv("CI_JOB_IMAGE", "registry.example:17008/product/envgene_build:feature_branch-build")
    monkeypatch.setenv("ENVGENE_VERSION", "v3.38.0")
    monkeypatch.setenv("CI_JOB_ID", "job-1")

    body, _ = build_structured_event_body(
        event_type="start", status="IN_PROGRESS", trace_id="trace-1", parent_id="", data={},
    )

    assert json.loads(body)["technicalversion"] == "feature_branch-build"


def test_serialize_step_results_formats_rounded_durations():
    results = [
        SimpleNamespace(name="round_down", status="SUCCESS", duration_ms=499),
        SimpleNamespace(name="round_up", status="SUCCESS", duration_ms=500),
        SimpleNamespace(name="hour", status="SUCCESS", duration_ms=3_661_500),
        SimpleNamespace(name="skipped", status="SKIPPED", duration_ms=1000),
    ]

    assert serialize_step_results(results) == [
        {"name": "round_down", "status": "SUCCESS", "time": "0:00:00"},
        {"name": "round_up", "status": "SUCCESS", "time": "0:00:01"},
        {"name": "hour", "status": "SUCCESS", "time": "1:01:02"},
        {"name": "skipped", "status": "SKIPPED"},
    ]


def test_send_skips_when_url_is_absent(monkeypatch):
    calls = []
    monkeypatch.delenv("DOBP_METRICS_COLLECTOR_URL", raising=False)
    monkeypatch.setattr("pipeline.metrics_collector_activity.requests.post", lambda **kwargs: calls.append(kwargs))

    MetricsCollectorActivity().send("start", _v2_report())

    assert calls == []


def test_send_logs_request_body_before_post(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG, logger="pipeline.metrics_collector_activity")
    monkeypatch.setenv("DOBP_METRICS_COLLECTOR_URL", "https://collector.example.com")
    monkeypatch.setenv("CI_JOB_ID", "job-1")
    monkeypatch.setattr(
        "pipeline.metrics_collector_activity.requests.post",
        lambda *args, **kwargs: _Response(),
    )

    MetricsCollectorActivity(trace_id="trace-1").send("start", _v2_report())

    assert "Sending Metrics Collector activity event:" in caplog.text
    assert '"type": "start"' in caplog.text
    assert all(record.levelno == logging.DEBUG for record in caplog.records
               if record.name == "pipeline.metrics_collector_activity")


def test_send_logs_and_continues_on_transport_error(monkeypatch):
    monkeypatch.setenv("DOBP_METRICS_COLLECTOR_URL", "https://collector.example.com")
    monkeypatch.setenv("CI_JOB_ID", "job-1")

    def raise_error(*args, **kwargs):
        raise requests.ConnectionError("collector unavailable")

    monkeypatch.setattr("pipeline.metrics_collector_activity.requests.post", raise_error)

    MetricsCollectorActivity(trace_id="trace-1").send("start", _v2_report())


def test_send_logs_api_error_response(monkeypatch, caplog):
    monkeypatch.setenv("DOBP_METRICS_COLLECTOR_URL", "https://collector.example.com")
    monkeypatch.setenv("CI_JOB_ID", "job-1")
    monkeypatch.setattr("pipeline.metrics_collector_activity.requests.post", lambda *args, **kwargs: _ErrorResponse())

    MetricsCollectorActivity(trace_id="trace-1").send("start", _v2_report())

    assert "status_code=400" in caplog.text
    assert "type must be start, stop, or start_and_stop" in caplog.text


@pytest.mark.parametrize("base_path", ["", "/base", "/base/"])
def test_send_logs_actionable_message_for_missing_endpoint(monkeypatch, caplog, base_path):
    monkeypatch.setenv("DOBP_METRICS_COLLECTOR_URL", "https://collector.example.com" + base_path)
    monkeypatch.setenv("CI_JOB_ID", "job-1")
    response = SimpleNamespace(
        ok=False,
        status_code=404,
        text="<html><head><title>404 Not Found</title></head><body>nginx</body></html>",
    )
    monkeypatch.setattr("pipeline.metrics_collector_activity.requests.post", lambda *args, **kwargs: response)

    MetricsCollectorActivity(trace_id="trace-1").send("start", _v2_report())

    assert "endpoint not found (HTTP 404)" in caplog.text
    assert "https://collector.example.com" + base_path.rstrip("/") + "/api/v1/activity" in caplog.text
    assert "Check DOBP_METRICS_COLLECTOR_URL" in caplog.text
    assert "collector base URL" in caplog.text
    assert "pipeline execution will continue" in caplog.text
    assert "<html>" not in caplog.text


def test_send_skips_event_larger_than_one_mib(monkeypatch):
    calls = []
    monkeypatch.setenv("DOBP_METRICS_COLLECTOR_URL", "https://collector.example.com")
    monkeypatch.setenv("CI_JOB_ID", "job-1")
    monkeypatch.setattr("pipeline.metrics_collector_activity.MAX_EVENT_BODY_BYTES", 1)
    monkeypatch.setattr(
        "pipeline.metrics_collector_activity.requests.post",
        lambda *args, **kwargs: calls.append(kwargs),
    )

    MetricsCollectorActivity(trace_id="trace-1").send("start", _v2_report())

    assert MAX_EVENT_BODY_BYTES == 1024 * 1024
    assert calls == []


def _v2_report(**fields):
    return {
        "kind": "EnvGeneInstancePipelineReport", "apiVersion": "v2", "url": "", "status": "IN_PROGRESS",
        "startedAt": "2026-06-12T14:00:00Z", "user": "john.doe", "email": "john.doe@example.com",
        "config": [], "stages": [{"name": "env-prepare", "status": "IN_PROGRESS"}], **fields,
    }


def _capture_posts(monkeypatch):
    monkeypatch.setenv("DOBP_METRICS_COLLECTOR_URL", "https://collector.example.com")
    monkeypatch.setenv("METRICS_COLLECTOR_TRACE_ID", "shared-trace")
    monkeypatch.setenv("CI_JOB_ID", "job-123")
    posts = []
    monkeypatch.setattr(
        "pipeline.metrics_collector_activity.requests.post",
        lambda *args, **kwargs: posts.append(json.loads(kwargs["data"])) or _Response(),
    )
    return posts


def test_send_posts_report_as_data(monkeypatch, caplog):
    posts = _capture_posts(monkeypatch)
    report = _v2_report(status="SUCCESS")

    with caplog.at_level(logging.WARNING):
        assert MetricsCollectorActivity().send("stop", report) is True

    assert posts[0]["data"] == report
    assert posts[0]["type"] == "stop"
    assert posts[0]["status"] == "SUCCESS"
    assert posts[0]["traceid"] == "shared-trace"
    assert posts[0]["kindversion"] == "1.0"
    assert posts[0]["jobid"] == posts[0]["subject"] == "job-123"
    assert caplog.records == []


def test_invalid_report_logs_warning_and_is_sent(monkeypatch, caplog):
    posts = _capture_posts(monkeypatch)
    report = _v2_report(status="SKIPPED")

    with caplog.at_level(logging.WARNING):
        assert MetricsCollectorActivity().send("stop", report) is True

    assert posts[0]["data"] == report
    assert [record.levelno for record in caplog.records] == [logging.WARNING]


@pytest.mark.parametrize("missing", ["library", "schema"])
def test_missing_validator_logs_warning_and_is_sent(monkeypatch, caplog, missing):
    import sys
    posts = _capture_posts(monkeypatch)
    if missing == "library":
        monkeypatch.setitem(sys.modules, "jsonschema", None)
    else:
        monkeypatch.setattr("pipeline.metrics_collector_activity._schema_dir", lambda: None)
    report = _v2_report()

    with caplog.at_level(logging.WARNING):
        assert MetricsCollectorActivity().send("start", report) is True

    assert posts[0]["data"] == report
    assert [record.levelno for record in caplog.records] == [logging.WARNING]


@pytest.mark.parametrize(
    ("ssl_verify", "expected_verify"),
    [(None, True), ("true", True), ("false", False), (" FALSE ", False), ("invalid", True)],
)
def test_send_sets_envelope_fields(monkeypatch, ssl_verify, expected_verify):
    calls = []
    if ssl_verify is None:
        monkeypatch.delenv("METRICS_COLLECTOR_SSL_VERIFY", raising=False)
    else:
        monkeypatch.setenv("METRICS_COLLECTOR_SSL_VERIFY", ssl_verify)
    monkeypatch.setenv("DOBP_METRICS_COLLECTOR_URL", "https://collector.example.com/base")
    monkeypatch.delenv("CI_JOB_IMAGE", raising=False)
    monkeypatch.setenv("ENVGENE_VERSION", "2.3.4")
    monkeypatch.setenv("CI_JOB_NAME", "env-prepare")
    monkeypatch.setenv("CI_JOB_ID", "5550001")
    monkeypatch.setenv("METRICS_COLLECTOR_PARENT_ID", "parent-1")
    monkeypatch.setattr(
        "pipeline.metrics_collector_activity.requests.post",
        lambda *args, **kwargs: calls.append({"args": args, **kwargs}) or _Response(),
    )

    activity = MetricsCollectorActivity(trace_id="trace-1")
    activity.send("start", _v2_report())
    activity.send("stop", _v2_report(status="SUCCESS"))

    assert all(call["verify"] is expected_verify for call in calls)
    assert calls[0]["args"][0] == "https://collector.example.com/base/api/v1/activity"
    assert calls[0]["headers"]["Content-Type"] == "application/cloudevents+json"
    assert calls[0]["headers"]["Accept"] == "application/json"
    events = [json.loads(call["data"]) for call in calls]
    assert [(event["type"], event["status"]) for event in events] == [("start", "IN_PROGRESS"), ("stop", "SUCCESS")]
    assert events[0]["technicalname"] == "envgene-instance-pipeline:env-prepare"
    assert events[0]["technicalversion"] == "2.3.4"
    assert events[0]["datacontenttype"] == "application/json"
    assert events[0]["subject"] == "5550001"
    assert len({event["id"] for event in events}) == 2
    assert {event["traceid"] for event in events} == {"trace-1"}
    assert {event["parentid"] for event in events} == {"parent-1"}
