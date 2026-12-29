from build_env.env_template.process_env_template import process_env_template
from build_env.render_config_env import EnvGenerator, build_minimal_render_context
from envgene.instance.environment import (BUILD_ENV_TAG, NamespaceRole, get_current_env_dir_from_env_vars,
                                          update_generated_versions)
from pathlib import Path
from envgene.core.enums import AppRegDefsPlacement
from envgene.yaml.io import findAllYamlsInDir, openYaml
from envgene.common.env import getenv_with_error
from envgene.common.logging import logger
import shutil
from envgene.yaml.schema import validate_yaml_by_scheme_or_fail
from envgene.instance.config import get_app_reg_defs_placement, get_regdef_schema_name_for_content
from envgene.yaml.io import write_yaml_file


def _validate_definition(dir_name: str, content: dict) -> None:
    schema_name = "appdef.schema.json" if dir_name == "AppDefs" else get_regdef_schema_name_for_content(content)
    validate_yaml_by_scheme_or_fail(
        input_yaml_content=content,
        schema_name=schema_name,
    )


def _prepare_destinations(base_dir: str, env_dir: str, dir_name: str,
                          placement: AppRegDefsPlacement, rebuild: bool = False) -> list[Path]:
    root_dst = Path(base_dir) / dir_name.lower()
    env_dst = Path(env_dir) / dir_name

    if rebuild and env_dst.exists():
        shutil.rmtree(env_dst)
    if rebuild and placement is AppRegDefsPlacement.ENV and root_dst.exists():
        shutil.rmtree(root_dst)

    destinations: list[Path] = []
    if placement.writes_root:
        root_dst.mkdir(parents=True, exist_ok=True)
        destinations.append(root_dst)
    if placement.writes_env:
        env_dst.mkdir(parents=True, exist_ok=True)
        destinations.append(env_dst)

    return destinations


def write_app_reg_defs(base_dir: str, rendered_defs: dict, env_dir: str,
                       placement_mode: "str | AppRegDefsPlacement") -> None:
    placement = AppRegDefsPlacement.parse(placement_mode)
    logger.info(f"Writing app/reg defs with placement_mode='{placement.value}'")

    for dir_name in ("AppDefs", "RegDefs"):
        destinations = _prepare_destinations(base_dir, env_dir, dir_name, placement, rebuild=True)
        for name, definition in rendered_defs.get(dir_name, {}).items():
            _validate_definition(dir_name, definition)
            for destination in destinations:
                write_yaml_file(destination / f"{name}.yml", definition)


def override_app_reg_defs(base_dir: str, env_dir: str, placement_mode: "str | AppRegDefsPlacement") -> None:
    placement = AppRegDefsPlacement.parse(placement_mode)
    config_dir = Path(base_dir) / "configuration"
    logger.info(f"Applying user overrides from {config_dir} with placement_mode='{placement.value}'")

    for dir_name in ("AppDefs", "RegDefs"):
        src_dir = config_dir / dir_name.lower()
        yaml_files = findAllYamlsInDir(src_dir, recursively=False)
        if not yaml_files:
            logger.info(f"No user overrides found in {src_dir}, skipping")
            continue

        destinations = _prepare_destinations(base_dir, env_dir, dir_name, placement)
        for yaml_file in yaml_files:
            _validate_definition(dir_name, openYaml(yaml_file))
            for destination in destinations:
                path = destination / Path(yaml_file).name
                shutil.copy2(yaml_file, path)
                logger.debug(f"Override applied: {yaml_file} -> {path}")


def run_appregdef_render() -> list[str]:
    placement = get_app_reg_defs_placement()
    template_versions = process_env_template()
    cluster_name = getenv_with_error("CLUSTER_NAME")
    env_name = getenv_with_error("ENVIRONMENT_NAME")
    base_dir = getenv_with_error("CI_PROJECT_DIR")
    env_dir = str(get_current_env_dir_from_env_vars())

    render_context_vars = build_minimal_render_context(env_name, cluster_name, env_dir, base_dir)
    rendered_defs = EnvGenerator().render_app_reg_defs(env_name, render_context_vars)

    write_app_reg_defs(base_dir, rendered_defs, env_dir, placement)
    override_app_reg_defs(base_dir, env_dir, placement)
    update_generated_versions(env_dir, BUILD_ENV_TAG, template_versions[NamespaceRole.COMMON])
    return list(rendered_defs.get("RegDefs", {}))
