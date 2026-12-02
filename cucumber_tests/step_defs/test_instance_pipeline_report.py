import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from cucumber_tests.shared_steps.common_steps import *  # noqa: F401,F403
from cucumber_tests.shared_steps.unified_pipeline_steps import *  # noqa: F401,F403


scenarios("../features/instance-pipeline-report.feature")

CLIENT_MODULE = "pipeline.metrics_collector_cli"


@given("a Metrics Collector records the activity events")
def metrics_collector_records_events(workspace, request):
    events = []

    class Collector(BaseHTTPRequestHandler):
        def do_POST(self):
            events.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(202)
            self.end_headers()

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
        "CI_PIPELINE_ID": "987654",
        "CI_PROJECT_ID": "12345",
        "CI_JOB_ID": "5550001",
        "METRICS_COLLECTOR_TRACE_ID": "bdd-trace",
    })


@given("the Metrics Collector is not enabled")
def metrics_collector_is_not_enabled(workspace):
    workspace.extra_env["DOBP_METRICS_COLLECTOR_URL"] = ""


@when("the env-prepare job runs with the Metrics Collector hooks")
def env_prepare_job_runs_with_hooks(workspace):
    """job-start, the orchestrator, then job-end, as the CI template runs them in one job."""
    project_root = Path(__file__).resolve().parents[2]
    hook_env = {
        "ENV_NAMES": f"{workspace.cluster_name}/{workspace.env_name}",
        "CLUSTER_NAME": workspace.cluster_name,
        "ENVIRONMENT_NAME": workspace.env_name,
        "JSON_SCHEMAS_DIR": str(project_root / "schemas"),
        **workspace.extra_env,
    }
    start = workspace.run_module(CLIENT_MODULE, extra_env=hook_env, args=["job-start", "--job", "env-prepare"])
    assert start.returncode == 0, start.stderr

    orchestrator = workspace.run_pipeline(extra_env=workspace.extra_env)

    job_status = "success" if orchestrator.returncode == 0 else "failed"
    end = workspace.run_module(CLIENT_MODULE, extra_env={**hook_env, "CI_JOB_STATUS": job_status},
                               args=["job-end", "--job", "env-prepare"])
    assert end.returncode == 0, end.stderr
    # The scenario checks the orchestrator outcome, not the hooks.
    workspace.stdout, workspace.stderr, workspace.returncode = (
        orchestrator.stdout, orchestrator.stderr, orchestrator.returncode)


@then(parsers.parse('the Metrics Collector receives the events "{event_types}"'))
def collector_receives_events(workspace, event_types):
    expected = [event_type.strip() for event_type in event_types.split(",")]
    assert [event["type"] for event in workspace.collector_events] == expected


@then("the Metrics Collector receives no events")
def collector_receives_no_events(workspace):
    assert workspace.collector_events == []


@then(parsers.parse('the last event has a sync stage with status "{status}"'))
def last_event_has_sync_stage(workspace, status):
    stages = {stage["name"]: stage for stage in workspace.collector_events[-1]["data"]["stages"]}
    assert stages["sync"]["status"] == status


@then("the env-prepare stage of the last event carries the env_prepare report")
def env_prepare_stage_carries_report(workspace):
    report_path = workspace.base_dir / "artifacts" / "env-prepare-report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    stages = {stage["name"]: stage for stage in workspace.collector_events[-1]["data"]["stages"]}
    assert stages["env-prepare"]["data"] == report


@then("no instance-pipeline report is written")
def no_report_is_written(workspace):
    state = workspace.base_dir / ".metrics-collector-client" / "state"
    assert not list(state.rglob("instance-pipeline-report.json"))
