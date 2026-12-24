"""Deploy plan model of EnvGene and the SD to deploy plan adapter."""
from os import getenv
from pathlib import Path
from dpg.v1.internal.deployment_plan.models import DeployPlan, DeployPlanEntity, \
    GenerationType  # noqa: F401 - re-exported

from envgene.common.errors import ReferenceError
from envgene.common.logging import logger
from envgene.core.paths import INVENTORY_DIR_NAME
from envgene.instance.environment import (
    NamespaceRole,
    get_current_env_dir_from_env_vars,
    get_namespace_role,
    parse_bg_ns_target,
)
from envgene.instance.sd import SD_FILE_NAME, get_sd_dir
from envgene.yaml.io import openYaml, write_yaml_file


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
        write_yaml_file(deploy_plan_path, self.to_dict())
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
                            output_path: Path = None,
                            removed_postfixes: frozenset[str] = frozenset()) -> EnvgeneDeployPlan:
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
        if namespace is None and deploy_postfix in removed_postfixes:
            logger.warning(f"deployPostfix '{deploy_postfix}' is no longer rendered by the Environment Template - "
                           f"skipping '{app.get('version')}' of {file_name}")
            continue
        if namespace is None:
            raise ReferenceError(
                f"No namespace found for deployPostfix '{deploy_postfix}' in the committed environment instance")
        namespace = resolve_namespace_entry(namespace, bg_ns_target, deploy_postfix)
        entities.append(DeployPlanEntity(version=app.get("version"), deployPostfix=deploy_postfix, namespace=namespace))

    logger.info(f"Adapted {sd_path} into a deploy plan ({len(entities)} application(s))")
    deploy_plan = EnvgeneDeployPlan(entities=entities)
    deploy_plan.write(output_path)
    return deploy_plan


def reconcile_deploy_plan(saved_plan: EnvgeneDeployPlan, namespace_map: dict,
                          committed_bgd: dict | None = None) -> EnvgeneDeployPlan:
    """Follow the namespaces the Environment Template renders in this run.

    An entry of a removed deployPostfix is dropped, an entry of a renamed namespace gets the new name, and a renamed
    entry that duplicates one already in the new namespace is dropped. For a Blue-Green pair the side of an entry is
    read from the BG Domain committed by the previous run, never from BG_NS_TARGET.
    """
    if not saved_plan.entities:
        return saved_plan
    if not namespace_map:
        raise ValueError(
            "The rendered namespace set is empty while the saved Deploy Plan still references "
            "namespaces - refusing to treat every namespace as removed. Check the Environment "
            "Template rendering."
        )
    committed_bgd = committed_bgd or {}

    kept: list[DeployPlanEntity] = []
    moved: list[tuple[DeployPlanEntity, str]] = []  # (entity with its new namespace, old namespace)
    for entity in saved_plan.entities:
        postfix = entity.deploy_postfix
        if not postfix:
            kept.append(entity)
            continue
        if postfix not in namespace_map:
            logger.warning(f"deployPostfix '{postfix}' is no longer rendered by the Environment Template - "
                           f"dropping '{entity.version}' in namespace '{entity.namespace}'")
            continue
        new_name = _rendered_namespace(entity, namespace_map[postfix], committed_bgd)
        if new_name is None:
            logger.warning(f"Cannot tell origin or peer of namespace '{entity.namespace}' for Blue-Green "
                           f"deployPostfix '{postfix}' - dropping '{entity.version}'")
            continue
        if new_name == entity.namespace and not _left_a_pair(entity, namespace_map[postfix], committed_bgd):
            kept.append(entity)
            continue
        old_name = entity.namespace
        entity.namespace = new_name
        moved.append((entity, old_name))

    kept_ids = {entity._id for entity in kept}
    by_id: dict[str, list[tuple[DeployPlanEntity, str]]] = {}
    for entity, old_name in moved:
        by_id.setdefault(entity._id, []).append((entity, old_name))

    reconciled: set[int] = set()
    for group in by_id.values():
        entity, old_name = group[0]
        if entity._id in kept_ids:
            for duplicate, duplicate_old in group:
                logger.warning(f"'{duplicate.version}' moves from renamed namespace '{duplicate_old}' to "
                               f"'{duplicate.namespace}', which already has it - dropping the moved entry")
            continue
        if _is_both_sides_of_a_pair(group, committed_bgd):
            dropped = ", ".join(f"'{e.version}' in '{old}'" for e, old in group)
            logger.warning(f"Blue-Green pair of deployPostfix '{entity.deploy_postfix}' became namespace "
                           f"'{entity.namespace}' - dropping {dropped}, the saved plan does not tell which "
                           f"version is current. Pass the application in APPLICATION_VERSIONS to deploy it again")
            continue
        if old_name != entity.namespace:
            logger.warning(f"Namespace of deployPostfix '{entity.deploy_postfix}' is renamed '{old_name}' -> "
                           f"'{entity.namespace}' - updating '{entity.version}'")
        reconciled.add(id(entity))
        for duplicate, duplicate_old in group[1:]:
            logger.warning(f"'{duplicate.version}' from '{duplicate_old}' duplicates '{entity.version}' in "
                           f"'{entity.namespace}' - dropping it")

    # DeployPlanEntity compares by its _id, so the kept entries are tracked by object identity
    survivors = {id(entity) for entity in kept} | reconciled
    saved_plan.entities = [entity for entity in saved_plan.entities if id(entity) in survivors]
    return saved_plan


def _rendered_namespace(entity: DeployPlanEntity, map_entry, committed_bgd: dict) -> str | None:
    if not isinstance(map_entry, dict):
        return map_entry
    if entity.namespace in map_entry.values():
        return entity.namespace
    role = get_namespace_role(entity.namespace, committed_bgd)
    if role == NamespaceRole.COMMON:
        return None
    return map_entry.get(role.name.lower())


def _left_a_pair(entity: DeployPlanEntity, map_entry, committed_bgd: dict) -> bool:
    """A common namespace that replaced a pair, and the entry was on a side of that pair."""
    return (not isinstance(map_entry, dict)
            and get_namespace_role(entity.namespace, committed_bgd) != NamespaceRole.COMMON)


def _is_both_sides_of_a_pair(group: list[tuple[DeployPlanEntity, str]], committed_bgd: dict) -> bool:
    roles = {get_namespace_role(old_name, committed_bgd) for _, old_name in group}
    return {NamespaceRole.ORIGIN, NamespaceRole.PEER} <= roles
