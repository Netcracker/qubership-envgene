from os import getenv
from pathlib import Path

from dpg.v1.internal.deployment_plan.models import DeployPlan, DeployPlanEntity, \
    GenerationType  # noqa: F401 - re-exported
from envgenehelper.business_helper import (
    INVENTORY_DIR_NAME,
    get_current_env_dir_from_env_vars,
    parse_bg_ns_target,
)
from envgenehelper.errors import ReferenceError
from envgene_shared.utils.logger import logger
from envgenehelper.sd_helper import get_sd_dir, SD_FILE_NAME
from envgene_shared.utils.yaml_utils import openYaml, writeYamlToFile

DEPLOY_PLAN_FILE_NAME = "deploy-plan.yml"
DELTA_DEPLOY_PLAN_FILE_NAME = "delta-deploy-plan.yml"


class EnvgeneDeployPlan(DeployPlan):
    dp_path: Path | None = None

    @staticmethod
    def path() -> Path:
        return get_current_env_dir_from_env_vars() / INVENTORY_DIR_NAME / DEPLOY_PLAN_FILE_NAME

    @staticmethod
    def delta_path() -> Path:
        return get_current_env_dir_from_env_vars() / INVENTORY_DIR_NAME / DELTA_DEPLOY_PLAN_FILE_NAME

    @classmethod
    def read(cls, deploy_plan_path: Path = None) -> "EnvgeneDeployPlan":
        deploy_plan_path = deploy_plan_path or cls.path()
        raw = openYaml(deploy_plan_path, safe_load=True, allow_default=True, default_yaml=list) or []
        plan = cls.from_dict(raw)
        plan.dp_path = deploy_plan_path
        return plan

    def write(self, deploy_plan_path: Path = None) -> None:
        deploy_plan_path = deploy_plan_path or self.path()
        writeYamlToFile(deploy_plan_path, self.to_dict())
        self.dp_path = deploy_plan_path


def resolve_namespace_entry(namespace_entry, bg_ns_target, deploy_postfix: str):
    if not isinstance(namespace_entry, dict):
        return namespace_entry
    if bg_ns_target is None:
        raise ValueError(
            f"BG_NS_TARGET must be set to 'ORIGIN' or 'PEER' "
            f"for deployPostfix '{deploy_postfix}'"
        )
    return namespace_entry[bg_ns_target.name.lower()]


def adapt_sd_to_deploy_plan(namespace_by_deploy_postfix: dict, file_name: str = SD_FILE_NAME,
                            output_path: Path = None) -> EnvgeneDeployPlan:
    sd_path = get_sd_dir().joinpath(file_name)
    sd_data = openYaml(sd_path, safe_load=True, allow_default=True, default_yaml=dict) or {}
    apps = sd_data.get("applications", [])
    bg_ns_target = parse_bg_ns_target(getenv("BG_NS_TARGET"))

    if apps and not namespace_by_deploy_postfix:
        raise RuntimeError(
            "No namespaces map found for this environment - it looks like it hasn't been built yet. "
            "Please set ENV_BUILDER=true and run pipeline"
        )

    entities = []
    for app in apps:
        deploy_postfix = app.get("deployPostfix")
        namespace = namespace_by_deploy_postfix.get(deploy_postfix)
        if namespace is None:
            raise ReferenceError(
                f"No namespace found for deployPostfix '{deploy_postfix}' in the committed environment instance")
        namespace = resolve_namespace_entry(namespace, bg_ns_target, deploy_postfix)
        entities.append(DeployPlanEntity(version=app.get("version"), deployPostfix=deploy_postfix, namespace=namespace))

    logger.info(f"Adapted {sd_path} into a deploy plan ({len(entities)} application(s))")
    deploy_plan = EnvgeneDeployPlan(entities=entities)
    deploy_plan.write(output_path)
    return deploy_plan


def _deployed_now(current_plan: "EnvgeneDeployPlan | None") -> set[tuple[str, str]]:
    """The (deployPostfix, application) pairs the plan generated for this run carries."""
    if not current_plan:
        return set()
    return {(entity.deploy_postfix, entity.version.split(":")[0])
            for entity in current_plan.entities}


def _warn_once(warned: set[str], key: str, message: str) -> None:
    """Log the warning for a namespace removal or rename once, not once per saved entry."""
    if key not in warned:
        warned.add(key)
        logger.warning(message)


def reconcile_deploy_plan(saved_plan: EnvgeneDeployPlan, namespace_map: dict,
                          current_plan: "EnvgeneDeployPlan | None" = None) -> EnvgeneDeployPlan:
    if not saved_plan.entities:
        return saved_plan
    if not namespace_map:
        raise ValueError(
            "The rendered namespace set is empty while the saved Deploy Plan still references "
            "namespaces - refusing to treat every namespace as removed. Check the Environment "
            "Template rendering."
        )

    deployed_now = _deployed_now(current_plan)
    warned: set[str] = set()
    kept: list[DeployPlanEntity] = []

    for entity in saved_plan.entities:
        postfix = entity.deploy_postfix
        new_name = namespace_map.get(postfix) if postfix else None

        if not postfix or isinstance(new_name, dict) or new_name == entity.namespace:
            kept.append(entity)
            continue

        if new_name is None:
            _warn_once(warned, postfix,
                       f"deployPostfix '{postfix}' is no longer rendered by the Environment "
                       f"Template - dropping the Deploy Plan entries of namespace "
                       f"'{entity.namespace}'")
            continue

        if (postfix, entity.version.split(":")[0]) in deployed_now:
            _warn_once(warned, postfix,
                       f"Namespace of deployPostfix '{postfix}' is renamed "
                       f"'{entity.namespace}' -> '{new_name}' - this run re-deploys the "
                       f"application, dropping the stale Deploy Plan entries")
            continue

        _warn_once(warned, postfix,
                   f"Namespace of deployPostfix '{postfix}' is renamed "
                   f"'{entity.namespace}' -> '{new_name}' - updating the saved Deploy Plan "
                   f"entries to the new namespace")
        entity.namespace = new_name
        kept.append(entity)

    saved_plan.entities = kept
    return saved_plan
