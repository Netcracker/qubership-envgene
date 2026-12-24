import os
import sys
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum
from os import getenv
from pathlib import Path

from envgene.common.logging import install_excepthook, logger, CustomFormatter
from envgene.yaml.io import openYaml
from envgene.crypto.cred_store import open_cred_store
from envgene.crypto.sops import merge_pipeline_age_key_into_public_keys
from envgene.common.logging import log_section, colorize, colorize_segment, banner
from envgene.creds.macros import validate_creds, extra_creds_scope
from envgene.instance.validation import validate_parameters
from envgene.instance.config import get_artifact_size_limit_mb
from envgene.instance.environment import is_inventory_generation_needed, parse_bg_ns_target, \
    get_namespace_map_from_instance, get_bgd_object
from envgene.core.paths import render_workspace_dir
from envgene.files.ops import delete_dir_if_exists
from envgene.creds.external import detect_credential_mode
from envgene.instance.environment import get_current_env_dir_from_env_vars
from envgene.instance.store import open_current_env_instance_store
from envgene.plugins.engine import PluginEngine
from envgene.instance.effective_set import (GenerationMode, resolve_partial_merge_mode, is_committed_sd_enabled,
                                            apply_no_sd_mode, ES_DIR_NAME)
from envgene.instance.sd import SD_FILE_NAME, DELTA_SD_FILE_NAME, get_sd_dir, calculate_merge_mode, MergeType

from bg_manage.bg_manage import run_change_bg_state, run_warmup
from build_env.appregdef_render import run_appregdef_render
from regdefv2_adapter.regdefv2_adapter import run_regdefv2_adapter
from build_env.namespace_render import compute_namespace_map
from build_env.env_template.set_template_version import update_version
from build_env.main import run_build_environment
from cloud_passport.main import run_cloud_passport
from creds_rotation.creds_rotation_handler import run_cred_rotation
from effective_set.effective_set_entrypoint import run_gitlab_deploy_effective_set, run_legacy_sd_effective_set
from effective_set.sboms_retention_policy import sboms_retention_policy
from effective_set.generate_sboms import generate_sboms
from deployment_plan.process_deployment_plan import merge_deployment_plan, reduce_deployment_plan
from envgene.core.enums import TemplateVersionUpdateMode, OperationType
from git_commit.git_commit import git_commit
from inventory.env_inventory_generation import run_inventory_generation
from pipeline.multi_env_runner import run_multi_env_pipeline
from pipeline.metrics_collector_activity import resolve_trace_id, serialize_step_results
from pipeline import instance_pipeline_report
from pipeline.pipeline_parameters import PipelineParametersHandler, snapshot_inputs
from pipeline.resolve_env_names import build_resolved_variables, resolve_env_names
from publish_artifacts.publish_artifacts import (
    artifacts_output_root,
    copy_env_artifact,
    finalize_artifacts,
    write_env_prepare_report,
)
from envgene.instance.deploy_plan import adapt_sd_to_deploy_plan, reconcile_deploy_plan, EnvgeneDeployPlan
from sd.process_sd import handle_sd, calculate_sd_delta


class StepStatus(StrEnum):
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


_STATUS_COLOR = {
    StepStatus.SUCCESS: CustomFormatter.BOLD_GREEN,
    StepStatus.FAILED: CustomFormatter.BOLD_RED,
    StepStatus.SKIPPED: CustomFormatter.YELLOW,
}


@dataclass
class StepResult:
    name: str
    status: StepStatus
    duration_ms: int | None = None


class PipelineStep(ABC):

    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def should_run(self, ctx: PipelineParametersHandler) -> bool: ...

    @abstractmethod
    def execute(self, ctx: PipelineParametersHandler) -> None: ...


class PassportStep(PipelineStep):

    @property
    def name(self) -> str:
        return "get_passport"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        get_passport = bool(ctx.params.get('GET_PASSPORT'))
        return get_passport

    def execute(self, ctx: PipelineParametersHandler) -> None:
        run_cloud_passport()


class CredentialRotationStep(PipelineStep):
    @property
    def name(self) -> str:
        return "credential_rotation"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        cred_rotation = ctx.params.get("CRED_ROTATION_PAYLOAD")
        if cred_rotation and ctx.params.get('GET_PASSPORT'):
            raise ValueError("CRED_ROTATION_PAYLOAD and GET_PASSPORT cannot be used together")
        return cred_rotation

    def execute(self, ctx: PipelineParametersHandler) -> None:
        run_cred_rotation()


class ChangeBgState(PipelineStep):
    @property
    def name(self) -> str:
        return "change_bg_state"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        return (ctx.is_gitlab_deploy()
                and OperationType(ctx.params.get('OPERATION_TYPE')) == OperationType.BGD)

    def execute(self, ctx: PipelineParametersHandler) -> None:
        run_change_bg_state(ctx)


class WarmupStep(PipelineStep):
    @property
    def name(self) -> str:
        return "warmup"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        return ctx.is_gitlab_deploy() and ctx.is_bgd_warmup()

    def execute(self, ctx: PipelineParametersHandler) -> None:
        run_warmup(ctx)


class InventoryGenerationStep(PipelineStep):
    @property
    def name(self) -> str:
        return "env_inventory_generation"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        return is_inventory_generation_needed(ctx.params)

    def execute(self, ctx: PipelineParametersHandler) -> None:
        run_inventory_generation(ctx)


class ProcessSdStep(PipelineStep):
    @property
    def name(self) -> str:
        return "process_sd"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        if ctx.is_gitlab_deploy() or OperationType(ctx.params.get('OPERATION_TYPE')) != OperationType.DEPLOY:
            return False
        return ctx.has_sd_input()

    def execute(self, ctx: PipelineParametersHandler) -> None:
        handle_sd(ctx)
        if ctx.es_generation_mode == GenerationMode.PARTIAL:
            ctx.partial_merge_mode = resolve_partial_merge_mode()


class MigrateSdToDeployPlanStep(PipelineStep):
    @property
    def name(self) -> str:
        return "migrate_sd_to_deploy_plan"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        if ctx.is_gitlab_deploy():
            return False
        sd_version = ctx.params.get("SD_VERSION")
        sd_data = ctx.params.get("SD_DATA")
        if sd_version and sd_data:
            raise ValueError("SD_VERSION and SD_DATA cannot be provided at the same time")
        if sd_version or sd_data:
            return True
        if not is_committed_sd_enabled():
            logger.info("Skipping SD migration: use_committed_sd=false, no incoming SD (No-SD Mode)")
            return False
        needs_migration = get_sd_dir().joinpath(SD_FILE_NAME).is_file() and not EnvgeneDeployPlan.path().is_file()
        if needs_migration:
            logger.info("No new SD input this run, but sd.yaml exists without a deploy-plan.yml yet - "
                        "migrating it to deploy-plan.yml")
        return needs_migration

    def execute(self, ctx: PipelineParametersHandler) -> None:
        # An application the incoming SD brings must have a rendered deployPostfix; a stale one of the
        # committed sd.yaml, or one basic-exclusion-merge removes, is skipped when the template removed it.
        merge_mode = calculate_merge_mode(ctx.params.get("SD_REPO_MERGE_MODE"),
                                          calculate_sd_delta(ctx.params.get("SD_DELTA")))
        has_delta = get_sd_dir().joinpath(DELTA_SD_FILE_NAME).is_file()
        incoming_only = ctx.has_sd_input() and (merge_mode == MergeType.REPLACE or not has_delta)
        sd_skip = frozenset() if incoming_only else ctx.removed_postfixes
        delta_skip = ctx.removed_postfixes if merge_mode == MergeType.BASIC_EXCLUSION else frozenset()

        ctx.deploy_plan_delta = adapt_sd_to_deploy_plan(
            ctx.namespace_by_deploy_postfix, DELTA_SD_FILE_NAME, output_path=EnvgeneDeployPlan.delta_path(),
            removed_postfixes=delta_skip)
        ctx.deploy_plan = adapt_sd_to_deploy_plan(ctx.namespace_by_deploy_postfix, SD_FILE_NAME,
                                                  removed_postfixes=sd_skip)


class SetTemplateVersionStep(PipelineStep):
    @property
    def name(self) -> str:
        return "set_template_version"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        return bool(ctx.params.get('ENV_TEMPLATE_VERSION'))

    def execute(self, ctx: PipelineParametersHandler) -> None:
        env_instances_dir = ctx.work_dir / "environments" / ctx.cluster_name / ctx.env_name
        update_version(
            env_instances_dir,
            ctx.params.get('ENV_TEMPLATE_VERSION'),
            TemplateVersionUpdateMode(ctx.params.get('ENV_TEMPLATE_VERSION_UPDATE_MODE')),
            parse_bg_ns_target(ctx.params.get("BG_NS_TARGET")),
        )


class AppregdefRenderStep(PipelineStep):
    @property
    def name(self) -> str:
        return "appregdef_render"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        if ctx.is_gitlab_deploy():
            return not ctx.is_clean()
        return bool(ctx.params.get('ENV_BUILDER') or ctx.params.get('SD_VERSION') or ctx.params.get('SD_DATA'))

    def execute(self, ctx: PipelineParametersHandler) -> None:
        ctx.rendered_regdef_names = run_appregdef_render()


class RegdefV2AdapterStep(PipelineStep):
    @property
    def name(self) -> str:
        return "regdefv2_adapter"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        if ctx.is_gitlab_deploy():
            return OperationType(ctx.params.get('OPERATION_TYPE')) == OperationType.DEPLOY or ctx.is_bgd_warmup()
        return (ctx.has_sd_input() or bool(ctx.params.get("GENERATE_EFFECTIVE_SET"))) and bool(ctx.params.get('ENV_BUILDER'))

    def execute(self, ctx: PipelineParametersHandler) -> None:
        run_regdefv2_adapter(ctx)


class DeployPostfixNamespaceMapStep(PipelineStep):
    @property
    def name(self) -> str:
        return "deploy_postfix_namespace_map"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        # CLEAN does not render namespaces, so it keeps the namespace-map.yml already in the
        # instance repository and validates NAMESPACE_NAMES against it.
        return OperationType(ctx.params.get('OPERATION_TYPE')) == OperationType.DEPLOY

    def execute(self, ctx: PipelineParametersHandler) -> None:
        # env_build rebuilds the instance from the template only with ENV_BUILDER or in GITLAB_DEPLOY;
        # otherwise the committed instance is what this run deploys to
        instance_map = get_namespace_map_from_instance()
        if ctx.is_gitlab_deploy() or ctx.params.get('ENV_BUILDER'):
            ctx.namespace_by_deploy_postfix = compute_namespace_map()
        else:
            ctx.namespace_by_deploy_postfix = instance_map
        # read before process_sd changes sd.yaml
        committed_sd = openYaml(get_sd_dir().joinpath(SD_FILE_NAME), safe_load=True, allow_default=True,
                                default_yaml=dict) or {}
        known = (set(instance_map)
                 | {entity.deploy_postfix for entity in ctx.deploy_plan.entities if entity.deploy_postfix}
                 | {app.get("deployPostfix") for app in committed_sd.get("applications", []) if app.get("deployPostfix")})
        ctx.removed_postfixes = frozenset(known - set(ctx.namespace_by_deploy_postfix))


class ReconcileDeployPlanStep(PipelineStep):
    @property
    def name(self) -> str:
        return "reconcile_deploy_plan"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        return DeployPostfixNamespaceMapStep().should_run(ctx)

    def execute(self, ctx: PipelineParametersHandler) -> None:
        if not ctx.deploy_plan.entities:
            return
        # bg_domain.yml is still the one of the previous run here: env_build rewrites it later
        reconcile_deploy_plan(ctx.deploy_plan, ctx.namespace_by_deploy_postfix, get_bgd_object())
        ctx.deploy_plan.write()


class ProcessDeploymentPlanStep(PipelineStep):
    @property
    def name(self) -> str:
        return "process_deployment_plan"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        return ctx.is_gitlab_deploy() and OperationType(ctx.params.get('OPERATION_TYPE')) == OperationType.DEPLOY

    def execute(self, ctx: PipelineParametersHandler) -> None:
        merge_deployment_plan(ctx)


class EnvBuildStep(PipelineStep):
    @property
    def name(self) -> str:
        return "env_build"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        if ctx.is_gitlab_deploy():
            will_run = OperationType(ctx.params.get('OPERATION_TYPE')) == OperationType.DEPLOY
        else:
            will_run = bool(ctx.params.get('ENV_BUILDER'))
        if not will_run and ctx.params.get('PROFILE'):
            logger.warning("'PROFILE' is set but env_build is not running - PROFILE has no effect here")
        return will_run

    def execute(self, ctx: PipelineParametersHandler) -> None:
        env_dir = get_current_env_dir_from_env_vars()
        credential_mode = detect_credential_mode()
        with open_current_env_instance_store(env_dir, credential_mode) as env_instance_store:
            run_build_environment()
            env_instance_store.flush()


class GenerateEffectiveSetStep(PipelineStep):
    @property
    def name(self) -> str:
        return "generate_effective_set"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        if ctx.is_gitlab_deploy():
            will_run = not ctx.is_clean() and (
                bool(ctx.params.get('GENERATE_EFFECTIVE_SET'))
                or OperationType(ctx.params.get('OPERATION_TYPE')) == OperationType.DEPLOY
                or ctx.is_bgd_warmup()
            )
        else:
            will_run = bool(ctx.params.get('GENERATE_EFFECTIVE_SET'))
        if not will_run and ctx.params.get('CUSTOM_PARAMS'):
            logger.warning(
                "'CUSTOM_PARAMS' is set but generate_effective_set is not running - CUSTOM_PARAMS has no effect here")
        return will_run

    def execute(self, ctx: PipelineParametersHandler) -> None:
        validate_creds()
        validate_parameters()
        if not ctx.is_gitlab_deploy():
            apply_no_sd_mode(ctx)
        sboms_retention_policy()
        generate_sboms(ctx=ctx)
        if ctx.is_gitlab_deploy():
            run_gitlab_deploy_effective_set(ctx)
        else:
            run_legacy_sd_effective_set(ctx)
        merge_pipeline_age_key_into_public_keys(get_current_env_dir_from_env_vars() / ES_DIR_NAME)


class CleanupStep(PipelineStep):
    @property
    def name(self) -> str:
        return "cleanup"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        return ctx.is_gitlab_deploy() and ctx.is_clean()

    def execute(self, ctx: PipelineParametersHandler) -> None:
        reduce_deployment_plan(ctx)


class GitCommitStep(PipelineStep):
    @property
    def name(self) -> str:
        return "git_commit"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        return True

    def execute(self, ctx: PipelineParametersHandler) -> None:
        git_commit()


class CMDB_import(PipelineStep):

    @property
    def name(self) -> str:
        return "CMDB_import"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        return not ctx.is_gitlab_deploy() and ctx.params.get('CMDB_IMPORT')

    def execute(self, ctx: PipelineParametersHandler) -> None:
        cmdb_import = PluginEngine(plugins_dir='/module/scripts/plugins/nc_cmdb_import')
        if not cmdb_import.modules:
            raise RuntimeError("cmdb_import plugin failed to load")
        cmdb_import.run()


def _run_step(step: PipelineStep, ctx: PipelineParametersHandler, results: list[StepResult]) -> None:
    if not step.should_run(ctx):
        logger.info(colorize(f"Step '{step.name}' skipped.", _STATUS_COLOR[StepStatus.SKIPPED]))
        results.append(StepResult(step.name, StepStatus.SKIPPED))
        return

    start_banner = colorize_segment(
        banner(f"START: {step.name}"), step.name, CustomFormatter.BLUE, CustomFormatter.WHITE)
    with log_section(f"step_{step.name}", header=start_banner):
        start = time.time_ns()
        status = StepStatus.SUCCESS
        try:
            step.execute(ctx)
        except Exception:
            status = StepStatus.FAILED
            raise
        finally:
            duration_ms = (time.time_ns() - start) // 1_000_000
            results.append(StepResult(step.name, status, duration_ms))
            end_text = f"END: {step.name} ({_format_duration(duration_ms)}) - {status}"
            end_banner = colorize_segment(
                banner(end_text), step.name, CustomFormatter.BLUE, _STATUS_COLOR.get(status, ""))
            logger.info(end_banner)

class ArgoDpgExtensionStep(PipelineStep):
    def __init__(self) -> None:
        self.extension = PluginEngine(plugins_dir='/module/scripts/plugins/argo_dpg')

    @property
    def name(self) -> str:
        return "argo_dpg_extension"

    def should_run(self, ctx: PipelineParametersHandler) -> bool:
        return bool(self.extension.modules) and ctx.is_gitlab_deploy() and (
            ctx.is_deploy_or_clean() or ctx.is_bgd_warmup()
        )

    def execute(self, ctx: PipelineParametersHandler) -> None:
        self.extension.run()


@extra_creds_scope()
def run_single_env_pipeline(inputs: dict[str, str] | None = None) -> None:
    logging.basicConfig(level=getenv("ENVGENE_LOG_LEVEL", "INFO").upper())

    if os.getenv("DOBP_METRICS_COLLECTOR_URL", "").strip():
        resolve_trace_id()
    ctx = PipelineParametersHandler.from_env()
    ctx.log_pipeline_params()
    ctx.write_dotenv()
    delete_dir_if_exists(render_workspace_dir(ctx.work_dir))

    steps: list[PipelineStep] = [
        PassportStep(),
        CredentialRotationStep(),
        ChangeBgState(),
        WarmupStep(),
        InventoryGenerationStep(),
        SetTemplateVersionStep(),
        AppregdefRenderStep(),
        RegdefV2AdapterStep(),
        DeployPostfixNamespaceMapStep(),
        ReconcileDeployPlanStep(),
        ProcessSdStep(),
        MigrateSdToDeployPlanStep(),
        ProcessDeploymentPlanStep(),
        EnvBuildStep(),
        GenerateEffectiveSetStep(),
        CleanupStep(),
    ]
    final_steps: list[PipelineStep] = [GitCommitStep(), CMDB_import(), ArgoDpgExtensionStep()]

    results: list[StepResult] = []
    try:
        with open_cred_store():
            for step in steps:
                _run_step(step, ctx, results)
        for step in final_steps:
            _run_step(step, ctx, results)
    finally:
        start = time.time_ns()
        status = StepStatus.SUCCESS
        try:
            copy_env_artifact(ctx)
        except Exception as ex:
            status = StepStatus.FAILED
            logger.exception(f"copy_env_artifact failed: {ex}")
        finally:
            duration_ms = (time.time_ns() - start) // 1_000_000
            results.append(StepResult("copy_env_artifact", status, duration_ms))
            recorded = {result.name: result for result in results}
            metrics_results = [recorded.get(step.name, StepResult(step.name, StepStatus.SKIPPED)) for step in steps + final_steps]
            metrics_results.append(recorded["copy_env_artifact"])
            if not os.getenv("ENVGENE_FAN_OUT_CHILD"):
                write_env_prepare_report(
                    artifacts_output_root(ctx.work_dir),
                    serialize_step_results(metrics_results),
                )
            _record_env_prepare_report(inputs, ctx, serialize_step_results(metrics_results))
        log_pipeline_summary(results)


def _record_env_prepare_report(inputs: dict[str, str] | None, ctx: PipelineParametersHandler,
                               steps: list[dict]) -> None:
    """Write the final config and the env-prepare steps into the report file. job-end sends them."""
    if not os.getenv("DOBP_METRICS_COLLECTOR_URL", "").strip() or os.getenv("ENVGENE_FAN_OUT_CHILD"):
        return
    try:
        report = instance_pipeline_report.load_report()
        if report is None:
            report = instance_pipeline_report.new_report([])
            instance_pipeline_report.start_stage(report, instance_pipeline_report.ENV_PREPARE)
        report["config"] = instance_pipeline_report.config_entries(
            inputs if inputs is not None else snapshot_inputs(), ctx.params)
        instance_pipeline_report.set_stage_data(report, instance_pipeline_report.ENV_PREPARE, {
            "kind": "EnvPrepareReport",
            "apiVersion": "v1",
            "steps": steps,
        })
        instance_pipeline_report.save_report(report)
    except Exception:
        logger.warning("Failed to record the env-prepare stage in the Metrics Collector report.", exc_info=True)


def prepare_job() -> list[str]:
    with log_section("prepare_job", header=banner("START: prepare_job")):
        start = time.time_ns()
        status = StepStatus.FAILED
        try:
            env_names = resolve_env_names()
            os.environ.update(build_resolved_variables(env_names))
            status = StepStatus.SUCCESS
        finally:
            duration_ms = (time.time_ns() - start) // 1_000_000
            end_text = f"END: prepare_job ({_format_duration(duration_ms)}) - {status}"
            logger.info(colorize(banner(end_text), _STATUS_COLOR[status]))
    return env_names


def dispatch() -> int:
    if os.getenv("ENVGENE_FAN_OUT_CHILD"):
        run_single_env_pipeline()
        return 0

    # main process
    # The report shows the values the user passed; prepare_job() and from_env() rewrite them in os.environ.
    inputs = snapshot_inputs() if os.getenv("DOBP_METRICS_COLLECTOR_URL", "").strip() else {}
    env_names = prepare_job()
    pipeline_status = 0
    try:
        if len(env_names) == 1:
            run_single_env_pipeline(inputs)
        else:
            os.environ["ENV_NAMES"] = env_names[0]
            if os.getenv("DOBP_METRICS_COLLECTOR_URL", "").strip():
                resolve_trace_id()
            handler = PipelineParametersHandler.from_env()
            handler.write_dotenv(exclude_keys={"ENV_NAMES"})
            pipeline_status = run_multi_env_pipeline(env_names)
    finally:
        work_dir = Path(getenv("CI_PROJECT_DIR"))
        finalize_artifacts(artifacts_output_root(work_dir), get_artifact_size_limit_mb())

    if pipeline_status != 0:
        return pipeline_status

    return 0


def _format_duration(duration_ms: int | None) -> str:
    if duration_ms is None:
        return "-"
    return f"{duration_ms}ms ({duration_ms / 1000:.3f}s)"


def log_pipeline_summary(results: list[StepResult]) -> None:
    name_width = max((len(r.name) for r in results), default=0)
    lines = ["========== PIPELINE SUMMARY =========="]
    for r in results:
        status_str = colorize(f"{r.status:<7}", _STATUS_COLOR.get(r.status, ""))
        lines.append(f"{r.name.ljust(name_width)}  {status_str}  {_format_duration(r.duration_ms)}")
    total_ms = sum(r.duration_ms for r in results if r.duration_ms is not None)
    lines.append(f"Total: {_format_duration(total_ms)}")
    lines.append("========================================")
    logger.info("\n".join(lines))


if __name__ == "__main__":
    install_excepthook()
    sys.exit(dispatch())
