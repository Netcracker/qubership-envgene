"""Deploy plan model of EnvGene and the SD to deploy plan adapter."""
from os import getenv
from pathlib import Path
from dpg.v1.cmd import DeploymentPlanGeneratorCommand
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
                            skip_unrendered: bool = False) -> EnvgeneDeployPlan:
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
        if namespace is None and skip_unrendered:
            logger.warning(f"deployPostfix '{deploy_postfix}' is not rendered by the Environment Template: the template "
                           f"removed it, or the name is mistyped - skipping '{app.get('version')}' of {file_name}")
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


def reconcile_deploy_plan(saved_plan: EnvgeneDeployPlan, namespace_map: dict, committed_bgd: dict,
                          add_renamed: bool) -> EnvgeneDeployPlan:
    if not saved_plan.entities:
        return saved_plan
    if not namespace_map:
        raise ValueError(
            "The rendered namespace set is empty while the saved Deploy Plan still references "
            "namespaces - refusing to treat every namespace as removed. Check the Environment "
            "Template rendering."
        )

    rendered_names = set()
    for rendered in namespace_map.values():
        rendered_names.update(rendered.values() if isinstance(rendered, dict) else [rendered])

    stale_entities = [
        entity for entity in saved_plan.entities
        if entity.namespace not in rendered_names
        and get_namespace_role(entity.namespace, committed_bgd) == NamespaceRole.COMMON
        and not isinstance(namespace_map.get(entity.deploy_postfix), dict)
    ]
    if not stale_entities:
        return saved_plan

    new_name_by_stale_namespace = {
        entity.namespace: namespace_map.get(entity.deploy_postfix) for entity in stale_entities}
    for stale_namespace, new_name in new_name_by_stale_namespace.items():
        reason = f"is renamed to '{new_name}'" if new_name else "is removed"
        logger.warning(f"Namespace '{stale_namespace}' {reason} in the Environment Template - dropping its entries "
                       f"from {DEPLOY_PLAN_FILE_NAME}")

    entities = DeploymentPlanGeneratorCommand.filter(
        deploy_plan=saved_plan,
        namespace_filter=";".join(f"!{namespace}" for namespace in new_name_by_stale_namespace),
        output_file=EnvgeneDeployPlan.path(),
    ).entities

    if add_renamed:
        for entity in stale_entities:
            new_name = namespace_map.get(entity.deploy_postfix)
            if new_name is None:
                continue
            renamed_entity = entity.model_copy(update={"namespace": new_name})
            if renamed_entity not in entities:
                entities.append(renamed_entity)

    return EnvgeneDeployPlan(entities=entities)
