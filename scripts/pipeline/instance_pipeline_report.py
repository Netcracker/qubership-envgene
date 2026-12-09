"""The EnvGeneInstancePipelineReport v2 that every Metrics Collector event carries in `data`.

The report lives in one state file that the jobs of a pipeline share. Each job hook loads it, updates its own
stage, saves it, and sends it. This module must import only the standard library, `pipeline.metrics_collector_activity`,
and `pipeline.parameter_names`, because the client runs in the sync image without envgenehelper.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from pipeline.job_time import get_server_now
from pipeline.metrics_collector_activity import completion_root
from pipeline.parameter_names import METRICS_TRACE_ID_PARAMETER, SENSITIVE_PARAMETERS

REPORT_KIND = "EnvGeneInstancePipelineReport"
REPORT_API_VERSION = "v2"
REPORT_FILE_NAME = "instance-pipeline-report.json"
ENV_PREPARE = "env-prepare"
SYNC = "sync"
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
# The trace id is the event's traceid, not a pipeline parameter.
EXCLUDED_PARAMETERS = SENSITIVE_PARAMETERS | {METRICS_TRACE_ID_PARAMETER}
logger = logging.getLogger(__name__)


def server_time() -> tuple[str, str]:
    """The GitLab server time and the source it came from, so a start and a finish are on one clock.

    The start of a stage is `CI_JOB_STARTED_AT`, which the GitLab server stamps. Reading the finish from the
    runner clock would put the two ends on different clocks and shift every duration by their difference.
    """
    moment, source = get_server_now()
    return moment.strftime(TIMESTAMP_FORMAT), source


def format_duration(seconds: int) -> str:
    hours, remainder = divmod(int(seconds), 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours}:{minutes:02}:{seconds:02}"


def _duration(started_at: str | None, finished_at: str) -> str | None:
    try:
        start = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
        finish = datetime.fromisoformat(finished_at.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        return None
    seconds = round((finish - start).total_seconds())
    if seconds < 0:
        # Both ends are GitLab server times, so a negative duration means the clocks of two GitLab machines
        # disagree. It is reported as no duration at all: a clamped 0:00:00 would read as a fast run.
        logger.warning("The finish time %s is before the start time %s: the duration is not reported.",
                       finished_at, started_at)
        return None
    return format_duration(seconds)


def _set_finish(target: dict[str, Any]) -> None:
    # GitLab exposes no finish time inside a job: this is the GitLab server time when job-end runs.
    finished_at, time_source = server_time()
    target["finishedAt"] = finished_at
    target["timeSource"] = time_source
    duration = _duration(target.get("startedAt"), finished_at)
    if duration is not None:
        target["time"] = duration


def report_path() -> Path:
    """The state file shared by the jobs of one pipeline, keyed as the v1 state directory."""
    if os.getenv("CI_PIPELINE_ID", "").strip():
        identity = ["pipeline", os.getenv("CI_PROJECT_ID", ""), os.environ["CI_PIPELINE_ID"]]
    else:
        identity = ["job", os.getenv("CI_JOB_ID", "").strip()]
    key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:32]
    return completion_root() / ".metrics-collector-client" / "state" / key / REPORT_FILE_NAME


def load_report() -> dict[str, Any] | None:
    path = report_path()
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_report(report: dict[str, Any]) -> None:
    path = report_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Write to a temporary file and rename it, so a reader never sees a half-written report.
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False) as tmp:
        json.dump(report, tmp)
    os.replace(tmp.name, path)


def new_report(config: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "kind": REPORT_KIND,
        "apiVersion": REPORT_API_VERSION,
        "url": os.getenv("CI_PIPELINE_URL", ""),
        "status": "IN_PROGRESS",
        "startedAt": os.getenv("CI_PIPELINE_CREATED_AT", ""),
        "user": os.getenv("GITLAB_USER_LOGIN", ""),
        "email": os.getenv("GITLAB_USER_EMAIL", ""),
        "config": config,
        "stages": [],
    }


def stage(report: dict[str, Any], name: str) -> dict[str, Any]:
    """The stage with this name, added at the end when the report does not have it yet."""
    for entry in report["stages"]:
        if entry["name"] == name:
            return entry
    entry = {"name": name}
    report["stages"].append(entry)
    return entry


def start_stage(report: dict[str, Any], name: str) -> None:
    entry = stage(report, name)
    entry.update({"id": os.getenv("CI_JOB_ID", ""), "url": os.getenv("CI_JOB_URL", ""), "status": "IN_PROGRESS"})
    if os.getenv("CI_JOB_STARTED_AT"):
        entry["startedAt"] = os.environ["CI_JOB_STARTED_AT"]


def finish_stage(report: dict[str, Any], name: str, status: str, data: dict[str, Any] | None = None) -> None:
    entry = stage(report, name)
    entry["status"] = status
    _set_finish(entry)
    if data is not None:
        entry["data"] = data


def add_stage(report: dict[str, Any], name: str, status: str) -> None:
    """A stage whose job never ran, such as a sync that is not scheduled."""
    stage(report, name)["status"] = status


def finish_report(report: dict[str, Any]) -> None:
    report["status"] = rollup(report["stages"])
    _set_finish(report)


# GitLab CI_JOB_STATUS values that end a job. In after_script any other value, or none, is not an outcome.
_CI_JOB_STATUSES = {"success": "SUCCESS", "failed": "FAILED", "canceled": "CANCELLED"}


def stage_status_from_ci(value: str | None) -> str:
    return _CI_JOB_STATUSES.get((value or "").strip().lower(), "UNKNOWN")


def rollup(stages: list[dict[str, Any]]) -> str:
    """FAILED, else CANCELLED, else UNKNOWN, else SUCCESS. Stages whose job did not run do not count."""
    statuses = {stage.get("status") for stage in stages} - {"SKIPPED", "NOT_STARTED"}
    for status in ("FAILED", "CANCELLED"):
        if status in statuses:
            return status
    return "SUCCESS" if statuses <= {"SUCCESS"} else "UNKNOWN"


def config_entries(inputs: dict[str, str], params: dict[str, Any]) -> list[dict[str, Any]]:
    """`inputs` are the non-empty values the user passed, before normalization; `params` are the resolved ones."""
    entries = []
    for name, value in params.items():
        if name in EXCLUDED_PARAMETERS:
            continue
        if name in inputs:
            entries.append({"name": name, "value": inputs[name], "source": {"kind": "INPUT_VAR"}})
        elif value not in (None, ""):
            entries.append({"name": name, "value": str(value), "source": {"kind": "DEFAULT_VAR"}})
    return entries


def set_stage_data(report: dict[str, Any], name: str, data: dict[str, Any]) -> None:
    stage(report, name)["data"] = data


def sync_scheduled(report: dict[str, Any]) -> bool:
    """The internal GitLab CI rule that schedules the sync job: DEPLOY, or BGD warmup."""
    config = {entry["name"]: str(entry["value"]).strip().upper() for entry in report.get("config", [])}
    operation_type = config.get("OPERATION_TYPE", "DEPLOY")
    return (
        config.get("PIPELINE_TYPE") == "GITLAB_DEPLOY"
        and (
            operation_type == "DEPLOY"
            or (operation_type == "BGD" and config.get("BGD_OPERATION") == "WARMUP")
        )
    )
