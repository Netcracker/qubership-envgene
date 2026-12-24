import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from jsonschema import Draft7Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT7

from pipeline import instance_pipeline_report as report_module
from pipeline import job_time

SCHEMAS_DIR = Path(__file__).resolve().parents[3] / "schemas"


def _validator() -> Draft7Validator:
    schemas = {name: json.loads((SCHEMAS_DIR / name).read_text(encoding="utf-8"))
               for name in ("instance-pipeline-report.schema.json", "env-prepare-report.schema.json")}
    registry = Registry().with_resources(
        (name, Resource.from_contents(schema, default_specification=DRAFT7)) for name, schema in schemas.items()
    )
    return Draft7Validator(schemas["instance-pipeline-report.schema.json"], registry=registry)


RUNNER_VARIABLES = ("CI_RUNNER_DESCRIPTION", "CI_RUNNER_ID", "RUNNER_NAME")


@pytest.fixture(autouse=True)
def ci_env(monkeypatch, tmp_path):
    monkeypatch.setenv("CI_PROJECT_DIR", str(tmp_path))
    monkeypatch.delenv("METRICS_COLLECTOR_RESULTS_ROOT", raising=False)
    monkeypatch.setenv("CI_PROJECT_ID", "12345")
    monkeypatch.setenv("CI_PIPELINE_ID", "987654")
    monkeypatch.setenv("CI_PIPELINE_URL", "https://gitlab.example.com/group/repo/-/pipelines/987654")
    monkeypatch.setenv("CI_PIPELINE_CREATED_AT", "2026-06-12T14:00:00Z")
    monkeypatch.setenv("GITLAB_USER_LOGIN", "john.doe")
    monkeypatch.setenv("GITLAB_USER_EMAIL", "john.doe@example.com")
    monkeypatch.setenv("CI_JOB_ID", "5550001")
    monkeypatch.setenv("CI_JOB_URL", "https://gitlab.example.com/group/repo/-/jobs/5550001")
    monkeypatch.setenv("CI_JOB_STARTED_AT", "2026-06-12T14:00:05Z")
    # The CI the tests run in sets its own runner, which would add a RUNNER entry to every config.
    for name in ("CI_SERVER_URL", "CI_SERVER_TLS_CA_FILE", *RUNNER_VARIABLES):
        monkeypatch.delenv(name, raising=False)
    report_module.server_time.cache_clear()


@pytest.mark.unit
def test_new_report_is_v2_with_empty_stages():
    config = [{"name": "OPERATION_TYPE", "value": "DEPLOY", "source": {"kind": "INPUT_VAR"}}]

    report = report_module.new_report(config)

    assert report == {
        "kind": "EnvGeneInstancePipelineReport",
        "apiVersion": "v2",
        "url": "https://gitlab.example.com/group/repo/-/pipelines/987654",
        "status": "IN_PROGRESS",
        "startedAt": "2026-06-12T14:00:00Z",
        "user": "john.doe",
        "email": "john.doe@example.com",
        "config": config,
        "stages": [],
    }


@pytest.mark.unit
def test_save_and_load_round_trip(tmp_path):
    report = report_module.new_report([])

    report_module.save_report(report)

    path = report_module.report_path()
    assert path.name == "instance-pipeline-report.json"
    assert path.parent.parent == tmp_path / ".metrics-collector-client" / "state"
    assert report_module.load_report() == report
    assert [p.name for p in path.parent.iterdir()] == ["instance-pipeline-report.json"]


@pytest.mark.unit
def test_load_report_without_file_returns_none():
    assert report_module.load_report() is None


@pytest.mark.unit
def test_report_path_is_shared_by_the_jobs_of_one_pipeline(monkeypatch):
    first = report_module.report_path()
    monkeypatch.setenv("CI_JOB_ID", "5550002")

    assert report_module.report_path() == first


@pytest.mark.unit
def test_report_validates_against_schema():
    report = report_module.new_report([])
    report_module.start_stage(report, "env-prepare")
    report_module.finish_stage(report, "env-prepare", "SUCCESS", data={
        "kind": "EnvPrepareReport",
        "apiVersion": "v1",
        "steps": [{"name": "env_build", "status": "SUCCESS", "time": "0:00:12"}],
    })
    report_module.start_stage(report, "sync")
    report_module.finish_stage(report, "sync", "FAILED", data={"kind": "deployReport", "apiVersion": "v2.1"})
    report_module.add_stage(report, "extra", "SKIPPED")

    errors = list(_validator().iter_errors(report))

    assert errors == []
    assert [(stage["name"], stage["status"]) for stage in report["stages"]] == [
        ("env-prepare", "SUCCESS"), ("sync", "FAILED"), ("extra", "SKIPPED"),
    ]
    assert report["stages"][0]["id"] == "5550001"
    assert report["stages"][0]["url"] == "https://gitlab.example.com/group/repo/-/jobs/5550001"
    assert "data" not in report["stages"][2]


@pytest.mark.unit
def test_a_runner_clock_hours_off_does_not_change_the_duration(monkeypatch):
    class RunnerClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(hours=3)

    monkeypatch.setattr(job_time, "datetime", RunnerClock)
    monkeypatch.setenv("CI_SERVER_URL", "https://gitlab.example.com")
    monkeypatch.setattr(job_time.requests, "head",
                        lambda url, **kwargs: SimpleNamespace(headers={"Date": "Fri, 12 Jun 2026 14:05:10 GMT"}))
    report = report_module.new_report([])
    report_module.start_stage(report, "env-prepare")

    report_module.finish_stage(report, "env-prepare", "SUCCESS")

    assert report["stages"][0]["finishedAt"] == "2026-06-12T14:05:10Z"
    assert report["stages"][0]["time"] == "0:05:05"


@pytest.mark.unit
def test_stage_timings_from_ci_job_started_at(monkeypatch):
    monkeypatch.setattr(report_module, "server_time", lambda: "2026-06-12T14:05:10Z")
    report = report_module.new_report([])
    report_module.start_stage(report, "env-prepare")

    report_module.finish_stage(report, "env-prepare", "SUCCESS")

    stage = report["stages"][0]
    assert stage["startedAt"] == "2026-06-12T14:00:05Z"
    assert stage["finishedAt"] == "2026-06-12T14:05:10Z"
    assert stage["time"] == "0:05:05"


@pytest.mark.unit
def test_report_timings_from_pipeline_created_at(monkeypatch):
    monkeypatch.setattr(report_module, "server_time", lambda: "2026-06-12T15:30:00Z")
    report = report_module.new_report([])

    report_module.finish_report(report)

    assert report["startedAt"] == "2026-06-12T14:00:00Z"
    assert report["finishedAt"] == "2026-06-12T15:30:00Z"
    assert report["time"] == "1:30:00"


@pytest.mark.unit
def test_the_stage_and_the_report_share_one_server_time(monkeypatch):
    calls = []
    moment = datetime(2026, 6, 12, 14, 5, 10, tzinfo=UTC)
    monkeypatch.setattr(report_module, "get_server_now", lambda: calls.append(1) or moment)
    report = report_module.new_report([])
    report_module.start_stage(report, "env-prepare")

    report_module.finish_stage(report, "env-prepare", "SUCCESS")
    report_module.finish_report(report)

    assert len(calls) == 1
    assert report["finishedAt"] == report["stages"][0]["finishedAt"] == "2026-06-12T14:05:10Z"


@pytest.mark.unit
def test_a_finish_before_the_start_reports_a_negative_duration(monkeypatch, caplog):
    monkeypatch.setattr(report_module, "server_time", lambda: "2026-06-12T13:59:00Z")
    report = report_module.new_report([])
    report_module.start_stage(report, "env-prepare")

    with caplog.at_level(logging.WARNING):
        report_module.finish_stage(report, "env-prepare", "SUCCESS")

    stage = report["stages"][0]
    assert stage["finishedAt"] == "2026-06-12T13:59:00Z"
    assert stage["time"] == "-0:01:05"
    assert [record.levelno for record in caplog.records] == [logging.WARNING]


@pytest.mark.unit
@pytest.mark.parametrize(("seconds", "expected"), [(0, "0:00:00"), (59, "0:00:59"), (3725, "1:02:05"), (-65, "-0:01:05")])
def test_format_duration(seconds, expected):
    assert report_module.format_duration(seconds) == expected


def _config(inputs, params):
    return {entry["name"]: entry for entry in report_module.config_entries(inputs, params)}


@pytest.mark.unit
def test_passed_parameter_is_input_var():
    config = _config({"OPERATION_TYPE": "deploy"}, {"OPERATION_TYPE": "deploy"})

    assert config["OPERATION_TYPE"] == {"name": "OPERATION_TYPE", "value": "deploy", "source": {"kind": "INPUT_VAR"}}


@pytest.mark.unit
def test_default_parameter_is_default_var():
    config = _config({}, {"OPERATION_TYPE": "DEPLOY"})

    assert config["OPERATION_TYPE"] == {"name": "OPERATION_TYPE", "value": "DEPLOY", "source": {"kind": "DEFAULT_VAR"}}


@pytest.mark.unit
def test_empty_input_reports_default_or_omits():
    # snapshot_inputs() drops empty values, so an empty input never reaches config_entries as an input.
    config = _config({}, {"PIPELINE_TYPE": "LEGACY", "SD_VERSION": None, "PROFILE": ""})

    assert config["PIPELINE_TYPE"]["source"] == {"kind": "DEFAULT_VAR"}
    assert "SD_VERSION" not in config
    assert "PROFILE" not in config


@pytest.mark.unit
def test_computed_default_is_default_var():
    inputs = {"CLUSTER_NAME": "cluster-01", "ENVIRONMENT_NAME": "dev", "SD_DELTA": "false"}
    params = {"ENV_NAMES": "cluster-01/dev", "CLUSTER_NAME": "cluster-01", "ENVIRONMENT_NAME": "dev",
              "SD_DELTA": "false", "SD_REPO_MERGE_MODE": "replace"}

    config = _config(inputs, params)

    assert config["ENV_NAMES"] == {"name": "ENV_NAMES", "value": "cluster-01/dev", "source": {"kind": "DEFAULT_VAR"}}
    assert config["SD_REPO_MERGE_MODE"]["source"] == {"kind": "DEFAULT_VAR"}
    assert config["SD_DELTA"]["source"] == {"kind": "INPUT_VAR"}


@pytest.mark.unit
def test_sensitive_parameters_are_omitted():
    inputs = {"CRED_ROTATION_PAYLOAD": "secret", "ENV_INVENTORY_CONTENT": "secret", "METRICS_COLLECTOR_TRACE_ID": "t"}

    config = _config(inputs, dict(inputs))

    assert config == {}


@pytest.mark.unit
def test_boolean_default_is_python_str():
    config = _config({}, {"GENERATE_EFFECTIVE_SET": False})

    assert config["GENERATE_EFFECTIVE_SET"]["value"] == "False"


def _runner_entry(monkeypatch, **variables):
    for name, value in variables.items():
        monkeypatch.setenv(name, value)
    return _config({}, {}).get("RUNNER")


@pytest.mark.unit
def test_config_names_the_gitlab_runner_by_description(monkeypatch):
    entry = _runner_entry(monkeypatch, CI_RUNNER_DESCRIPTION="docker-linux", CI_RUNNER_ID="42",
                          RUNNER_NAME="github-runner")

    assert entry == {"name": "RUNNER", "value": "docker-linux", "source": {"kind": "DEFAULT_VAR"}}


@pytest.mark.unit
def test_config_names_the_gitlab_runner_by_id_without_a_description(monkeypatch):
    assert _runner_entry(monkeypatch, CI_RUNNER_DESCRIPTION="", CI_RUNNER_ID="42")["value"] == "42"


@pytest.mark.unit
def test_config_names_the_github_runner(monkeypatch):
    assert _runner_entry(monkeypatch, RUNNER_NAME="github-runner")["value"] == "github-runner"


@pytest.mark.unit
def test_config_has_no_runner_when_the_ci_names_none(monkeypatch):
    assert _runner_entry(monkeypatch) is None


def _stages(*statuses):
    return [{"name": f"stage-{index}", "status": status} for index, status in enumerate(statuses)]


@pytest.mark.unit
def test_rollup_failed_wins():
    assert report_module.rollup(_stages("SUCCESS", "CANCELLED", "UNKNOWN", "FAILED")) == "FAILED"


@pytest.mark.unit
def test_rollup_cancelled_without_failed():
    assert report_module.rollup(_stages("SUCCESS", "UNKNOWN", "CANCELLED")) == "CANCELLED"


@pytest.mark.unit
def test_rollup_ignores_skipped_and_not_started():
    assert report_module.rollup(_stages("SUCCESS", "SKIPPED")) == "SUCCESS"
    assert report_module.rollup(_stages("SUCCESS", "NOT_STARTED")) == "SUCCESS"


@pytest.mark.unit
def test_rollup_unknown():
    assert report_module.rollup(_stages("SUCCESS", "UNKNOWN")) == "UNKNOWN"
    assert report_module.rollup(_stages("SUCCESS", "IN_PROGRESS")) == "UNKNOWN"


@pytest.mark.unit
def test_rollup_never_skipped():
    assert report_module.rollup(_stages("SKIPPED")) == "SUCCESS"


@pytest.mark.unit
@pytest.mark.parametrize(("value", "expected"), [("success", "SUCCESS"), ("failed", "FAILED"),
                                                 ("canceled", "CANCELLED")])
def test_stage_status_from_ci_job_status(value, expected):
    assert report_module.stage_status_from_ci(value) == expected


@pytest.mark.unit
@pytest.mark.parametrize("value", [None, "", "running"])
def test_stage_status_without_terminal_ci_job_status(value):
    assert report_module.stage_status_from_ci(value) == "UNKNOWN"


@pytest.mark.unit
def test_finish_report_sets_rollup(monkeypatch):
    report = report_module.new_report([])
    report["stages"] = _stages("SUCCESS", "FAILED")

    report_module.finish_report(report)

    assert report["status"] == "FAILED"


@pytest.mark.unit
@pytest.mark.parametrize(("pipeline_type", "operation_type", "bgd_operation", "expected"), [
    ("GITLAB_DEPLOY", "DEPLOY", None, True),
    ("gitlab_deploy", "deploy", None, True),
    ("GITLAB_DEPLOY", "BGD", "warmup", True),
    ("GITLAB_DEPLOY", "BGD", "init-domain", False),
    ("GITLAB_DEPLOY", "BGD", "switch", False),
    ("LEGACY", "DEPLOY", None, False),
    ("GITLAB_DEPLOY", "CLEAN", None, False),
    ("GITLAB_DEPLOY", "BGD", "promote", False),
    ("GITLAB_DEPLOY", "BGD", "commit", False),
    ("GITLAB_DEPLOY", "BGD", "rollback", False),
])
def test_sync_scheduled_matches_internal_gitlab_deploy_rule(pipeline_type, operation_type, bgd_operation, expected):
    params = {"PIPELINE_TYPE": pipeline_type, "OPERATION_TYPE": operation_type}
    if bgd_operation is not None:
        params["BGD_OPERATION"] = bgd_operation
    report = report_module.new_report(report_module.config_entries(params, params))

    assert report_module.sync_scheduled(report) is expected


@pytest.mark.unit
def test_schema_examples_validate():
    schema = json.loads((SCHEMAS_DIR / "instance-pipeline-report.schema.json").read_text(encoding="utf-8"))
    stage_schema = json.loads((SCHEMAS_DIR / "env-prepare-report.schema.json").read_text(encoding="utf-8"))
    assert schema["examples"]

    for example in schema["examples"]:
        assert list(_validator().iter_errors(example)) == []
        for stage in example["stages"]:
            if stage["name"] == "env-prepare" and "data" in stage:
                assert list(Draft7Validator(stage_schema).iter_errors(stage["data"])) == []
