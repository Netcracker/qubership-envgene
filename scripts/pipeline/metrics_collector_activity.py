from __future__ import annotations

import json
import logging
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urljoin

import requests
from cloudevents.core.bindings.http import to_structured_event
from cloudevents.core.v1.event import CloudEvent
from configparser import ConfigParser

if TYPE_CHECKING:
    from pipeline.orchestrator import StepResult


ACTIVITY_PATH = "/api/v1/activity"
MAX_EVENT_BODY_BYTES = 1024 * 1024
REQUEST_TIMEOUT_SECONDS = 5
PIPELINE_DISPLAY_NAME = "EnvGene Instance Pipeline"
PIPELINE_DD_NAME = "envgene-instance-pipeline"
DEFAULT_EVENT_SOURCE = "urn:envgene:instance-pipeline"
REPORT_SCHEMA = "instance-pipeline-report.schema.json"
STAGE_SCHEMAS = ("env-prepare-report.schema.json",)
logger = logging.getLogger(__name__)


class MetricsCollectorActivity:
    """The CloudEvent transport to the Metrics Collector. The report itself is built in instance_pipeline_report."""

    def __init__(self, trace_id: str | None = None, parent_id: str | None = None):
        self.base_url = os.getenv("DOBP_METRICS_COLLECTOR_URL", "").strip()
        self.verify_ssl = self.to_bool(os.getenv("METRICS_COLLECTOR_SSL_VERIFY", True))
        self.trace_id = trace_id or (resolve_trace_id() if self.base_url else "")
        self.parent_id = parent_id if parent_id is not None else os.getenv("METRICS_COLLECTOR_PARENT_ID", "")

    @property
    def enabled(self) -> bool:
        return bool(self.base_url)

    @staticmethod
    def to_bool(value) -> bool:
        return ConfigParser.BOOLEAN_STATES.get(
            str(value).strip().lower(), True
        )

    def send(self, event_type: str, report: dict[str, Any]) -> bool:
        """POST one event that carries the report as `data`. The envelope status mirrors the report status."""
        if not self.enabled:
            return False
        validate_report(report)
        return self._post(event_type, str(report.get("status", "UNKNOWN")), report)

    def _post(self, event_type: str, status: str, data: dict[str, Any]) -> bool:
        try:
            body, headers = build_structured_event_body(
                event_type=event_type,
                status=status,
                trace_id=self.trace_id,
                parent_id=self.parent_id,
                data=data,
            )
            if len(body.encode("utf-8")) > MAX_EVENT_BODY_BYTES:
                logger.warning("Metrics Collector activity event exceeds 1 MiB and will not be sent.")
                return False

            logger.debug("Sending Metrics Collector activity event: %s", body)
            activity_url = urljoin(self.base_url.rstrip("/") + "/", ACTIVITY_PATH.lstrip("/"))
            response = requests.post(
                activity_url,
                data=body,
                headers={**{key: value for key, value in headers.items()
                            if key.lower() not in ("content-type", "accept")},
                         "Content-Type": "application/cloudevents+json", "Accept": "application/json"},
                timeout=REQUEST_TIMEOUT_SECONDS,
                verify=self.verify_ssl,
            )
            if not response.ok:
                if response.status_code == 404:
                    logger.warning(
                        "Metrics Collector activity endpoint not found (HTTP 404): %s. "
                        "Check DOBP_METRICS_COLLECTOR_URL: it must point to the collector base URL; "
                        "EnvGene appends /api/v1/activity. Also check the collector route configuration. "
                        "The activity event was not sent; pipeline execution will continue.",
                        activity_url,
                    )
                    return False
                logger.warning(
                    "Metrics Collector activity event was rejected: "
                    f"status_code={response.status_code}, response={response.text}"
                )
                return False
            return True
        except requests.RequestException as exc:
            logger.warning(f"Failed to send Metrics Collector activity event: {exc}")
        except Exception:
            logger.warning("Failed to prepare Metrics Collector activity event.", exc_info=True)
        return False


def completion_root() -> Path:
    project = Path(os.getenv("CI_PROJECT_DIR") or os.getcwd()).resolve()
    configured = Path(os.getenv("METRICS_COLLECTOR_RESULTS_ROOT") or project)
    return (project / configured).resolve()


def resolve_trace_id() -> str:
    trace_id = os.getenv("METRICS_COLLECTOR_TRACE_ID", "").strip()
    if trace_id:
        return trace_id
    trace_id = str(uuid.uuid4())
    os.environ["METRICS_COLLECTOR_TRACE_ID"] = trace_id
    return trace_id


def serialize_step_results(results: list[StepResult]) -> list[dict[str, str | int]]:
    serialized = []
    for result in results:
        item = {
            "name": result.name,
            "status": str(result.status),
        }
        if result.status != "SKIPPED" and result.duration_ms is not None:
            total_seconds = (result.duration_ms + 500) // 1000
            hours, remainder = divmod(total_seconds, 3600)
            minutes, seconds = divmod(remainder, 60)
            item["time"] = f"{hours}:{minutes:02}:{seconds:02}"
        serialized.append(item)
    return serialized


def build_structured_event_body(
        event_type: str,
        status: str,
        trace_id: str,
        parent_id: str,
        data: dict[str, Any],
) -> tuple[str, dict[str, str]]:
    job_id = os.getenv("CI_JOB_ID", "")
    attributes = {
        "id": str(uuid.uuid4()),
        "source": os.getenv("CI_PROJECT_URL", "").strip() or DEFAULT_EVENT_SOURCE,
        "type": event_type,
        "time": datetime.now(UTC).replace(microsecond=0),
        "kind": "pipeline",
        "kindversion": "1.0",
        "traceid": trace_id,
        "subject": job_id,
        "technicalname": f"{PIPELINE_DD_NAME}:{os.getenv('CI_JOB_NAME', '')}",
        "technicalversion": resolve_technical_version(),
        "displayname": PIPELINE_DISPLAY_NAME,
        "datacontenttype": "application/json",
        "jobid": job_id,
        "pipelineid": os.getenv("CI_PIPELINE_ID", ""),
        "projectid": os.getenv("CI_PROJECT_ID", ""),
        "status": status,
    }
    if parent_id.strip():
        attributes["parentid"] = parent_id.strip()

    message = to_structured_event(CloudEvent(attributes=attributes, data=data))
    body = message.body
    if isinstance(body, bytes):
        body = body.decode("utf-8")
    return body, message.headers


def resolve_technical_version() -> str:
    """The version of the release: `ENVGENE_VERSION` names it, the image the job runs in wins over it.

    An image replaced by a pipeline or project variable outranks the version the instance project pins, so
    the job image decides and the mismatch goes to the log. The report must never break the run, so any
    failure here falls back to `ENVGENE_VERSION`.
    """
    pinned = os.getenv("ENVGENE_VERSION", "").strip()
    reference = os.getenv("CI_JOB_IMAGE", "").strip()
    try:
        running = _image_tag(reference)
    except Exception as error:
        logger.warning("Cannot read the version of the job image, reporting %s: %s", pinned or "nothing", error)
        return pinned
    if not running:
        if reference:
            logger.warning("The job image %s carries no tag, reporting ENVGENE_VERSION %s.",
                           reference, pinned or "unset")
        return pinned
    if running == pinned:
        return pinned
    logger.warning(
        "ENVGENE_VERSION is %s but the job runs in %s, reporting the version of the image the job runs in.",
        pinned or "unset", reference,
    )
    return running


def _image_tag(reference: str) -> str:
    """The tag of an image reference, or an empty string when it carries none."""
    name = reference.strip().partition("@")[0]
    _, separator, tag = name.rpartition(":")
    return "" if not separator or "/" in tag else tag


def _schema_dir() -> Path | None:
    """The schemas next to the client: copied beside it in the sync image, in the repository, or in the image."""
    here = Path(__file__).resolve()
    candidates = [here.parents[1] / "schemas", here.parents[2] / "schemas",
                  Path(os.getenv("JSON_SCHEMAS_DIR") or "/schemas")]
    return next((directory for directory in candidates if (directory / REPORT_SCHEMA).is_file()), None)


def validate_report(report: dict[str, Any]) -> None:
    """Log a warning when the report does not match its schema. Reporting never fails the job, so it is sent anyway."""
    try:
        from jsonschema import Draft7Validator
        from referencing import Registry, Resource
        from referencing.jsonschema import DRAFT7
    except ImportError:
        logger.warning("jsonschema is not available: the Metrics Collector report is sent without validation.")
        return
    directory = _schema_dir()
    if directory is None:
        logger.warning("%s is not found: the Metrics Collector report is sent without validation.", REPORT_SCHEMA)
        return
    try:
        schemas = {name: json.loads((directory / name).read_text(encoding="utf-8"))
                   for name in (REPORT_SCHEMA, *STAGE_SCHEMAS) if (directory / name).is_file()}
        registry = Registry().with_resources(
            (name, Resource.from_contents(schema, default_specification=DRAFT7)) for name, schema in schemas.items())
        errors = list(Draft7Validator(schemas[REPORT_SCHEMA], registry=registry).iter_errors(report))
    except Exception:
        logger.warning("Failed to validate the Metrics Collector report: it is sent without validation.",
                       exc_info=True)
        return
    if errors:
        details = "; ".join(f"{'/'.join(map(str, error.absolute_path)) or '<report>'}: {error.message}"
                            for error in errors[:10])
        logger.warning("The Metrics Collector report does not match %s, it is sent as is: %s", REPORT_SCHEMA, details)
