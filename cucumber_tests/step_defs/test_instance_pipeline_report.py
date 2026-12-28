import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from cucumber_tests.shared_steps.common_steps import *  # noqa: F401,F403
from cucumber_tests.shared_steps.unified_pipeline_steps import *  # noqa: F401,F403
from cucumber_tests.step_defs.bgd_sub_flows_steps import *  # noqa: F401,F403


scenarios("../features/instance-pipeline-report.feature")

CLIENT_MODULE = "pipeline.metrics_collector_cli"
DEPLOY_REPORT_FILE = "deploy-report.json"


@given("a Metrics Collector records the activity events")
def metrics_collector_records_events(workspace, request):
    events = []

    class Collector(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            status = getattr(workspace, "collector_response_status", 202)
            self.send_response(status)
            self.end_headers()
            if 200 <= status < 300:
                events.append(payload)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Collector)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    request.addfinalizer(server.shutdown)
    workspace.collector_events = events
    workspace.extra_env = getattr(workspace, "extra_env", {})
    workspace.extra_env.update({
        "DOBP_METRICS_COLLECTOR_URL": f"http://127.0.0.1:{server.server_port}",
        "NO_PROXY": "127.0.0.1",
        "no_proxy": "127.0.0.1",
        "CI_PIPELINE_ID": "987654",
        "CI_PROJECT_ID": "12345",
        "CI_JOB_ID": "5550001",
        "METRICS_COLLECTOR_TRACE_ID": "bdd-trace",
        "METRICS_COLLECTOR_RESULTS_ROOT": "",
        "CI_PIPELINE_CREATED_AT": "2026-12-03T07:30:00Z",
        "CI_JOB_STARTED_AT": "2026-12-03T07:30:00Z",
    })


@given("the Metrics Collector is not enabled")
def metrics_collector_is_not_enabled(workspace):
    workspace.extra_env["DOBP_METRICS_COLLECTOR_URL"] = ""


@given("the Metrics Collector rejects activity events")
def metrics_collector_rejects_events(workspace):
    workspace.collector_response_status = 500


@when("the env-prepare job runs with the Metrics Collector hooks")
def env_prepare_job_runs_with_hooks(workspace):
    """job-start, the orchestrator, then job-end, as the CI template runs them in one job."""
    hook_env = _metrics_hook_env(workspace)
    start = workspace.run_module(CLIENT_MODULE, extra_env=hook_env, args=["job-start", "--job", "env-prepare"])
    assert start.returncode == 0, start.stderr

    orchestrator = workspace.run_pipeline(extra_env=workspace.extra_env)

    job_status = "success" if orchestrator.returncode == 0 else "failed"
    end = workspace.run_module(CLIENT_MODULE, extra_env={**hook_env, "CI_JOB_STATUS": job_status},
                               args=["job-end", "--job", "env-prepare"])
    assert end.returncode == 0, end.stderr
    workspace.stdout, workspace.stderr, workspace.returncode = (
        orchestrator.stdout, orchestrator.stderr, orchestrator.returncode)


@when("the sync job succeeds with the Metrics Collector hooks")
def sync_job_succeeds_with_hooks(workspace):
    _run_sync_job_with_hooks(workspace, "success", _deploy_report_payload(workspace, "SUCCESS"))


@then(parsers.parse('the Metrics Collector receives the events "{event_types}"'))
def collector_receives_events(workspace, event_types):
    expected = [event_type.strip() for event_type in event_types.split(",")]
    assert [event["type"] for event in workspace.collector_events] == expected


@then("the Metrics Collector receives no events")
def collector_receives_no_events(workspace):
    assert workspace.collector_events == []


@then("the Metrics Collector receives no accepted events")
def collector_receives_no_accepted_events(workspace):
    assert workspace.collector_events == []


@then(parsers.parse('the last event has a sync stage with status "{status}"'))
def last_event_has_sync_stage(workspace, status):
    _assert_stage_status(workspace, "sync", status)


@then(parsers.parse('the last event has an env-prepare stage with status "{status}"'))
def last_event_has_env_prepare_stage(workspace, status):
    _assert_stage_status(workspace, "env-prepare", status)


@then(parsers.parse('the last event has pipeline status "{status}"'))
def last_event_has_pipeline_status(workspace, status):
    event = workspace.collector_events[-1]
    assert event["status"] == status, _event_failure_message(workspace, f"event status {status}")
    assert event["data"]["status"] == status, _event_failure_message(workspace, f"report status {status}")


@then("the last event carries the v2 instance report")
def last_event_carries_v2_report(workspace):
    report = workspace.collector_events[-1]["data"]
    assert report["kind"] == "EnvGeneInstancePipelineReport", _event_failure_message(workspace, "report kind")
    assert report["apiVersion"] == "v2", _event_failure_message(workspace, "report apiVersion")


@then("the last event has start and finish times at the pipeline and stage levels")
def last_event_has_pipeline_and_stage_times(workspace):
    report = workspace.collector_events[-1]["data"]
    for field in ("startedAt", "finishedAt", "time"):
        assert field in report, _event_failure_message(workspace, f"pipeline {field}")
    for stage in report["stages"]:
        for field in ("startedAt", "finishedAt", "time"):
            assert field in stage, _event_failure_message(workspace, f"{stage['name']} stage {field}")


@then("the env-prepare stage of the last event carries the env_prepare report")
def env_prepare_stage_carries_report(workspace):
    report_path = workspace.base_dir / "artifacts" / "env-prepare-report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    stages = _stages(workspace.collector_events[-1])
    assert stages["env-prepare"].get("data") == report, _event_failure_message(workspace, "env_prepare report")


@then("the env-prepare stage of the last event carries step results")
def env_prepare_stage_carries_steps(workspace):
    steps = _stages(workspace.collector_events[-1])["env-prepare"].get("data", {}).get("steps")
    assert steps, _event_failure_message(workspace, "env-prepare step results")
    assert all({"name" in step and "status" in step for step in steps}), _event_failure_message(
        workspace, "env-prepare step names and statuses")


@then("the sync stage of the last event carries the deploy report")
def sync_stage_carries_deploy_report(workspace):
    deploy_report = json.loads((workspace.base_dir / DEPLOY_REPORT_FILE).read_text(encoding="utf-8"))
    stages = _stages(workspace.collector_events[-1])
    assert stages["sync"].get("data") == deploy_report, _event_failure_message(workspace, "deploy report")


@then("no instance-pipeline report is written")
def no_report_is_written(workspace):
    assert not _report_files(workspace), _output_failure_message(workspace, "no instance-pipeline report")


@then("the instance-pipeline report is written")
def report_is_written(workspace):
    assert _report_files(workspace), _output_failure_message(workspace, "instance-pipeline report")


def _metrics_hook_env(workspace, **overrides):
    project_root = Path(__file__).resolve().parents[2]
    env = {
        "ENV_NAMES": f"{workspace.cluster_name}/{workspace.env_name}",
        "CLUSTER_NAME": workspace.cluster_name,
        "ENVIRONMENT_NAME": workspace.env_name,
        "JSON_SCHEMAS_DIR": str(project_root / "schemas"),
    }
    env.update(getattr(workspace, "extra_env", {}))
    env.update(overrides)
    return env


def _run_sync_job_with_hooks(workspace, job_status, deploy_report):
    (workspace.base_dir / DEPLOY_REPORT_FILE).write_text(json.dumps(deploy_report), encoding="utf-8")
    hook_env = _metrics_hook_env(workspace, CI_JOB_ID="5550002")
    start = workspace.run_module(CLIENT_MODULE, extra_env=hook_env, args=["job-start", "--job", "sync"])
    assert start.returncode == 0, start.stderr
    end = workspace.run_module(CLIENT_MODULE, extra_env={**hook_env, "CI_JOB_STATUS": job_status},
                               args=["job-end", "--job", "sync"])
    assert end.returncode == 0, end.stderr


def _deploy_report_payload(workspace, status):
    return {
        "kind": "deployReport",
        "apiVersion": "v1",
        "status": status,
        "environment": f"{workspace.cluster_name}/{workspace.env_name}",
        "applications": [{"name": "app1", "version": "1.0", "deployPostfix": "core", "status": status}],
    }


def _stages(event):
    return {stage["name"]: stage for stage in event["data"]["stages"]}


def _assert_stage_status(workspace, stage_name, status):
    stages = _stages(workspace.collector_events[-1])
    assert stages.get(stage_name, {}).get("status") == status, _event_failure_message(workspace, f"{stage_name} status")


def _report_files(workspace):
    state = workspace.base_dir / ".metrics-collector-client" / "state"
    return list(state.rglob("instance-pipeline-report.json"))


def _event_failure_message(workspace, expected):
    actual = json.dumps(workspace.collector_events[-1] if workspace.collector_events else None, indent=2)
    return f"Expected {expected}.\nLast event: {actual}"


def _output_failure_message(workspace, expected):
    return f"Expected {expected}.\nSTDOUT: {workspace.stdout}\nSTDERR: {workspace.stderr}"
