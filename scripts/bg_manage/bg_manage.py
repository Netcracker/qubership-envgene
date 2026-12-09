import json
import shutil
from enum import auto, Enum
from glob import glob
from pathlib import Path

from dpg.v1.cmd import DeploymentPlanGeneratorCommand
from dpg.v1.internal.deployment_plan.deployment_plan import DeploymentPlanCalculator
from envgene_shared.utils.logger import logger
from envgene_shared.utils.yaml_utils import openYaml
from envgene_shared.utils.file_utils import writeToFile
from envgenehelper.business_helper import get_current_env_dir_from_env_vars, get_namespaces, \
    NamespaceRole, getEnvDefinitionPath
from envgenehelper.file_helper import deleteFileIfExists
from envgenehelper.deploy_plan_adapter import EnvgeneDeployPlan
from pipeline.pipeline_parameters import PipelineParametersHandler
from envgene.yaml.io import write_yaml_file


class State(Enum):
    ACTIVE = auto()
    IDLE = auto()
    CANDIDATE = auto()
    LEGACY = auto()
    FAILEDC = auto()
    FAILEDW = auto()
    NONE = auto()

    def __str__(self):
        return self.name.lower()


Pair = tuple[State, State]

S = State


def get_current_state() -> Pair:
    env_path = get_current_env_dir_from_env_vars()
    origin_state = S.NONE
    peer_state = S.NONE

    for file in Path(env_path).iterdir():
        if not file.is_file():
            continue
        name = file.name
        if not name.startswith(".") or "-" not in name:
            continue

        role, state = name[1:].split("-", 1)
        state_enum = getattr(State, state.upper(), None)
        if not state_enum:
            continue
        multiple_state_files_err_msg = f"Multiple state files found in {env_path}"

        if role == NamespaceRole.ORIGIN:
            if origin_state != S.NONE: raise ValueError(multiple_state_files_err_msg + " for 'origin'")
            origin_state = state_enum
        elif role == NamespaceRole.PEER:
            if peer_state != S.NONE: raise ValueError(multiple_state_files_err_msg + " for 'peer'")
            peer_state = state_enum

    if origin_state == S.NONE and peer_state == S.NONE:
        origin_state = S.ACTIVE
        peer_state = S.NONE

    return origin_state, peer_state


def run_warmup(ctx: PipelineParametersHandler):
    curr_state = get_current_state()
    active_role = NamespaceRole.ORIGIN if curr_state[0] == S.ACTIVE else NamespaceRole.PEER
    candidate_role = NamespaceRole.PEER if active_role == NamespaceRole.ORIGIN else NamespaceRole.ORIGIN

    namespaces = get_namespaces()
    active_ns = next((ns for ns in namespaces if ns.role == active_role))
    candidate_ns = next((ns for ns in namespaces if ns.role == candidate_role))
    logger.info(f'Active ns: {active_ns.name}, Candidate ns: {candidate_ns.name}')

    shutil.rmtree(candidate_ns.path, ignore_errors=True)
    shutil.copytree(active_ns.path, candidate_ns.path)

    candidate_ns_file_path = candidate_ns.definition_path
    candidate_ns_file = openYaml(candidate_ns_file_path)
    candidate_ns_file['name'] = candidate_ns.name
    write_yaml_file(candidate_ns_file_path, candidate_ns_file)

    logger.info('Copying was successful')

    sync_bg_ns_artifacts(active_ns.role, candidate_ns.role)
    create_dp_for_warmup(ctx, active_ns.name, candidate_ns.name)


def create_dp_for_warmup(ctx: PipelineParametersHandler, active_namespace: str, candidate_namespace: str):
    full_plan = ctx.deploy_plan
    active_entities = DeploymentPlanGeneratorCommand.filter(
        deploy_plan=full_plan, namespace_filter=active_namespace).entities
    if not active_entities:
        raise ValueError(
            f"Cannot create warmup delta: full deploy plan has no entries for active namespace '{active_namespace}'")

    candidate_entities = [
        entity.model_copy(update={"namespace": candidate_namespace})
        for entity in active_entities
    ]
    delta = EnvgeneDeployPlan(entities=candidate_entities)
    ctx.deploy_plan_delta = delta
    ctx.deploy_plan_delta.write(EnvgeneDeployPlan.delta_path())
    logger.info(f"Created warmup delta for candidate '{candidate_namespace}':\n{ctx.deploy_plan_delta}")

    reduced_full_plan = DeploymentPlanGeneratorCommand.filter(
        deploy_plan=full_plan, namespace_filter=f"!{candidate_namespace}")
    merged = DeploymentPlanCalculator.merge(
        source=EnvgeneDeployPlan(entities=reduced_full_plan.entities), dest=delta)
    ctx.deploy_plan = EnvgeneDeployPlan(entities=merged.entities)
    ctx.deploy_plan.write()


def sync_bg_ns_artifacts(active_role: NamespaceRole, candidate_role: NamespaceRole):
    env_definition_path = getEnvDefinitionPath(get_current_env_dir_from_env_vars())
    env_definition = openYaml(env_definition_path, allow_default=True)
    bg_ns_artifacts = env_definition.get('envTemplate', {}).get('bgNsArtifacts')

    if not bg_ns_artifacts:
        logger.info('envTemplate.bgNsArtifacts is not set, skipping sync')
        return

    if active_role in bg_ns_artifacts:
        logger.info(f'Syncing envTemplate.bgNsArtifacts: "{candidate_role}" := "{active_role}"')
        bg_ns_artifacts[candidate_role.value] = bg_ns_artifacts[active_role]
    else:
        logger.info(f'envTemplate.bgNsArtifacts.{active_role} is not set, removing "{candidate_role}"')
        bg_ns_artifacts.pop(candidate_role.value, None)
    write_yaml_file(env_definition_path, env_definition)


def run_change_bg_state(ctx) -> None:
    bg_state = json.loads(ctx.params.get("BG_STATE"))["BGState"]
    origin_state = bg_state["originNamespace"]["state"]
    peer_state = bg_state["peerNamespace"]["state"]

    env_path = get_current_env_dir_from_env_vars()
    logger.info("Updating state files")
    for role, state in ((NamespaceRole.ORIGIN, origin_state), (NamespaceRole.PEER, peer_state)):
        for old in glob(str(Path(env_path, f".{role}-*"))):
            deleteFileIfExists(old)
        writeToFile(Path(env_path, f".{role}-{state}"), "")
    logger.info(f"Successfully updated state files: origin={origin_state}, peer={peer_state}")
