import json
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import distribution
from pathlib import Path

from packaging.requirements import Requirement


def test_copied_client_runs_both_jobs_without_full_pipeline_package(monkeypatch, tmp_path):
    events = []
    # The CI the tests run in sets its own runner, which would add a RUNNER entry to the config.
    for name in ("CI_RUNNER_DESCRIPTION", "CI_RUNNER_ID", "RUNNER_NAME"):
        monkeypatch.delenv(name, raising=False)
    dependencies = tmp_path / "site-packages"
    dependencies.mkdir()
    pending = ["requests", "cloudevents", "jsonschema"]
    copied = set()
    while pending:
        package = distribution(pending.pop())
        name = package.metadata["Name"]
        if name in copied:
            continue
        copied.add(name)
        for value in package.requires or []:
            requirement = Requirement(value)
            if requirement.marker is None or requirement.marker.evaluate({"extra": ""}):
                pending.append(requirement.name)
        for file in package.files or []:
            # Console scripts live outside site-packages and are not needed by the client.
            if file.is_absolute() or ".." in file.parts or file.suffix == ".pyc":
                continue
            source = package.locate_file(file)
            if source.is_file():
                target = dependencies / file
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)

    class Collector(BaseHTTPRequestHandler):
        def do_HEAD(self):
            assert self.path == "/"
            self.send_response(200)
            self.end_headers()

        def do_POST(self):
            assert self.path == "/api/v1/activity"
            assert self.headers["Content-Type"] == "application/cloudevents+json"
            events.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(202)
            self.end_headers()

        def log_message(self, *args):
            pass

    job1 = tmp_path / "prepare"
    client = job1 / ".metrics-collector-client"
    (client / "pipeline").mkdir(parents=True)
    source = Path(__file__).resolve().parents[2] / "pipeline"
    for name in ("__init__", "metrics_collector_activity", "metrics_collector_cli", "instance_pipeline_report",
                 "job_time", "parameter_names"):
        shutil.copy2(source / f"{name}.py", client / "pipeline" / f"{name}.py")
    # The schemas travel with the client, so the sync job validates the report too.
    (client / "schemas").mkdir()
    for name in ("instance-pipeline-report.schema.json", "env-prepare-report.schema.json"):
        shutil.copy2(source.parents[1] / "schemas" / name, client / "schemas" / name)

    monkeypatch.delenv("METRICS_COLLECTOR_RESULTS_ROOT", raising=False)
    monkeypatch.delenv("METRICS_COLLECTOR_TRACE_ID", raising=False)
    monkeypatch.delenv("REQUESTS_CA_BUNDLE", raising=False)
    monkeypatch.delenv("CURL_CA_BUNDLE", raising=False)
    monkeypatch.delenv("ENV_NAMES", raising=False)  # set => hook tries to import the full pipeline
    monkeypatch.delenv("CI_JOB_IMAGE", raising=False)  # a CI job image would set the version instead
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("CI_PIPELINE_ID", "pipeline-1")
    monkeypatch.setenv("CI_PROJECT_ID", "project-1")
    monkeypatch.setenv("CI_PROJECT_DIR", str(job1))
    monkeypatch.setenv("CI_JOB_ID", "prepare")
    monkeypatch.setenv("CI_PIPELINE_CREATED_AT", "2026-06-12T14:00:00Z")
    monkeypatch.setenv("CI_JOB_STARTED_AT", "2026-06-12T14:00:05Z")
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(tmp_path / "no-schemas"))
    monkeypatch.setenv("ENVGENE_VERSION", "1.2.3")

    prefix = """
import importlib.util
import os, sys
from pathlib import Path
import logging
sys.path[:0] = [sys.argv[1], sys.argv[2]]
for name in ("envgene_shared", "envgenehelper"):
    assert importlib.util.find_spec(name) is None, f"{name} must be absent from the portable runtime"
from pipeline import instance_pipeline_report as report_module
from pipeline.metrics_collector_cli import main

class NoWarnings(logging.Handler):
    def emit(self, record):
        if record.levelno >= logging.WARNING:
            raise AssertionError(record.getMessage())
logging.getLogger().addHandler(NoWarnings())
"""

    def run_client(root, script):
        env = dict(os.environ)
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-c", prefix + script,
             str(root / ".metrics-collector-client"), str(dependencies)],
            cwd=root, env=env, capture_output=True, text=True, timeout=20,
        )
        assert result.returncode == 0, result.stderr

    with ThreadingHTTPServer(("127.0.0.1", 0), Collector) as server:
        monkeypatch.setenv("DOBP_METRICS_COLLECTOR_URL", f"http://127.0.0.1:{server.server_port}")
        monkeypatch.setenv("CI_SERVER_URL", f"http://127.0.0.1:{server.server_port}")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            run_client(job1, """
main(["trace-id"])
Path(".metrics-collector-trace-id").write_text(os.environ["METRICS_COLLECTOR_TRACE_ID"])
# job-start of env-prepare needs the full pipeline, which this runtime lacks: write what it would write.
config = report_module.config_entries({}, {"ENV_NAMES": "cluster/env", "PIPELINE_TYPE": "GITLAB_DEPLOY"})
report = report_module.new_report(config)
report_module.start_stage(report, "env-prepare")
report_module.set_stage_data(report, "env-prepare", {"kind": "EnvPrepareReport", "apiVersion": "v1", "steps": []})
report_module.save_report(report)
os.environ["CI_JOB_STATUS"] = "success"
main(["job-end", "--job", "env-prepare"])
assert list(Path(".metrics-collector-client/state").glob("*/instance-pipeline-report.json"))
""")
            job2 = tmp_path / "sync"
            shutil.copytree(client, job2 / ".metrics-collector-client")
            shutil.copy2(job1 / ".metrics-collector-trace-id", job2 / ".metrics-collector-trace-id")
            (job2 / "deploy-report.json").write_text(json.dumps({"kind": "deployReport"}), encoding="utf-8")
            monkeypatch.setenv("CI_PROJECT_DIR", str(job2))
            monkeypatch.setenv("CI_JOB_ID", "sync")
            run_client(job2, """
class RejectPipelineDependencies:
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "envgenehelper" or fullname == "pipeline.pipeline_parameters":
            raise AssertionError("Sync must use saved results without importing the full pipeline")
sys.meta_path.insert(0, RejectPipelineDependencies())
os.environ["METRICS_COLLECTOR_TRACE_ID"] = Path(".metrics-collector-trace-id").read_text()
main(["job-start", "--job", "sync"])
os.environ["CI_JOB_STATUS"] = "success"
main(["job-end", "--job", "sync"])
main(["job-end", "--job", "sync"])
""")
        finally:
            server.shutdown()
            thread.join(timeout=5)

    assert [event["type"] for event in events] == ["running", "running", "stop"]
    assert len({event["traceid"] for event in events}) == 1
    assert events[-1]["status"] == "SUCCESS"
    assert events[-1]["technicalversion"] == "1.2.3"
    stages = {stage["name"]: stage for stage in events[-1]["data"]["stages"]}
    assert stages["env-prepare"]["status"] == "SUCCESS"
    assert stages["sync"]["data"] == {"kind": "deployReport"}
    assert events[-1]["data"]["config"] == [
        {"name": "ENV_NAMES", "value": "cluster/env", "source": {"kind": "DEFAULT_VAR"}},
        {"name": "PIPELINE_TYPE", "value": "GITLAB_DEPLOY", "source": {"kind": "DEFAULT_VAR"}},
    ]
