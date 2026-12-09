"""Metrics Collector commands for the Instance pipeline CI template.

`trace-id` prints the trace id to export to later jobs. `job-start --job <name>` runs in a job's before_script and
`job-end --job <name>` in its after_script, with <name> `env-prepare` or `sync`. The client picks the event.
Reporting never fails a job: every command exits 0.
"""

import argparse
import hashlib
import json
import logging
import os
from pathlib import Path

from pipeline import instance_pipeline_report as report_module
from pipeline.instance_pipeline_report import ENV_PREPARE, SYNC
from pipeline.metrics_collector_activity import MetricsCollectorActivity, resolve_trace_id

DEPLOY_REPORT_FILE_NAME = "deploy-report.json"
logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("trace-id", "job-start", "job-end"))
    parser.add_argument("--job", choices=(ENV_PREPARE, SYNC))
    args = parser.parse_args(argv)
    if args.command != "trace-id" and args.job is None:
        parser.error(f"{args.command} requires --job")
    logging.basicConfig(level=os.getenv("ENVGENE_LOG_LEVEL", "INFO").upper())
    if not os.getenv("DOBP_METRICS_COLLECTOR_URL", "").strip():
        return 0
    if args.command == "trace-id":
        print(resolve_trace_id())
        return 0
    try:
        _COMMANDS[(args.command, args.job)]()
    except Exception:
        logger.warning("Metrics Collector %s --job %s failed; the job continues.", args.command, args.job,
                       exc_info=True)
    return 0


def _env_prepare_start() -> None:
    # The env-prepare image carries the full pipeline; the sync image does not, so these imports stay here.
    from pipeline.pipeline_parameters import PipelineParametersHandler, snapshot_inputs
    from pipeline.resolve_env_names import resolve_env_names

    env_names = resolve_env_names()
    if len(env_names) > 1:
        logger.info("A multi-environment run sends no Metrics Collector report.")
        return
    inputs = snapshot_inputs()
    params = PipelineParametersHandler.build_params()
    params["ENV_NAMES"] = params.get("ENV_NAMES") or env_names[0]
    report = report_module.new_report(report_module.config_entries(inputs, params))
    report_module.start_stage(report, ENV_PREPARE)
    report_module.save_report(report)
    MetricsCollectorActivity().send("start", report)


def _env_prepare_end() -> None:
    report = report_module.load_report()
    if report is None:
        # A multi-environment run, or a job-start that did not run.
        logger.info("No Metrics Collector report to finish for env-prepare.")
        return
    status = report_module.stage_status_from_ci(os.getenv("CI_JOB_STATUS"))
    report_module.finish_stage(report, ENV_PREPARE, status)
    scheduled = report_module.sync_scheduled(report)
    if scheduled and status not in ("FAILED", "CANCELLED"):
        report_module.save_report(report)
        MetricsCollectorActivity().send("running", report)
        return
    report_module.add_stage(report, SYNC, "NOT_STARTED" if scheduled else "SKIPPED")
    _send_stop(report)


def _sync_start() -> None:
    report = _load_or_reduced_report()
    report_module.start_stage(report, SYNC)
    report_module.save_report(report)
    MetricsCollectorActivity().send("running", report)


def _sync_end() -> None:
    report = _load_or_reduced_report()
    if "id" not in report_module.stage(report, SYNC):
        report_module.start_stage(report, SYNC)
    status = report_module.stage_status_from_ci(os.getenv("CI_JOB_STATUS"))
    report_module.finish_stage(report, SYNC, status, data=_read_deploy_report())
    _send_stop(report)


def _load_or_reduced_report() -> dict:
    report = report_module.load_report()
    if report is not None:
        return report
    logger.warning("The report of env-prepare did not reach the sync job: a reduced report is sent.")
    report = report_module.new_report([])
    report_module.add_stage(report, ENV_PREPARE, "UNKNOWN")
    return report


def _read_deploy_report() -> dict | None:
    path = Path(os.getenv("CI_PROJECT_DIR") or os.getcwd()) / DEPLOY_REPORT_FILE_NAME
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        logger.warning("%s is not readable, the sync stage is sent without data: %s", DEPLOY_REPORT_FILE_NAME, error)
        return None
    if not isinstance(data, dict):
        logger.warning("%s is not a JSON object, the sync stage is sent without data.", DEPLOY_REPORT_FILE_NAME)
        return None
    return data


def _send_stop(report: dict) -> None:
    """Send stop once per job: a repeated after_script neither sends it again nor rewrites the report."""
    job_key = hashlib.sha256(os.getenv("CI_JOB_ID", "").encode()).hexdigest()[:32]
    receipt = report_module.report_path().parent / f"stop-{job_key}.sent"
    if receipt.exists():
        logger.info("The Metrics Collector stop event of this job was already sent.")
        return
    report_module.finish_report(report)
    report_module.save_report(report)
    if MetricsCollectorActivity().send("stop", report):
        receipt.touch()


_COMMANDS = {
    ("job-start", ENV_PREPARE): _env_prepare_start,
    ("job-end", ENV_PREPARE): _env_prepare_end,
    ("job-start", SYNC): _sync_start,
    ("job-end", SYNC): _sync_end,
}


if __name__ == "__main__":
    raise SystemExit(main())
