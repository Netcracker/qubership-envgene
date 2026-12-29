"""EnvGene config values: regdef schemas, artifact size limits, save artifacts strategy, SBOM retention."""
from os import getenv
from pathlib import Path

from envgene.yaml.config import get_envgene_config_yaml
from envgene.core.constants import CI_JOB_ARTIFACT_MAX_SIZE_MB, SBOM_RETENTION_MAX_SIZE_MB
from envgene.core.enums import AppRegDefsPlacement, ArtifactCoordinateSource, SaveArtifactsStrategy
from envgene.yaml.io import openYaml
from envgene.yaml.schema import validate_yaml_by_scheme_or_fail


REGDEF_V2_VERSION = "2.0"
APPDEFS_DIRNAME = "AppDefs"
REGDEFS_DIRNAME = "RegDefs"


def get_regdef_schema_name_for_content(content: dict) -> str:
    if content.get("version") == REGDEF_V2_VERSION or "authConfig" in content:
        return "regdef-v2.schema.json"
    return "regdef.schema.json"


def validate_regdef_or_fail(yaml_file_path: str):
    """Validate a registry definition YAML file (V1 or V2) by path"""
    content = openYaml(yaml_file_path)
    validate_yaml_by_scheme_or_fail(yaml_file_path=yaml_file_path,
                                    schema_name=get_regdef_schema_name_for_content(content))


def get_artifact_size_limit_mb() -> int:
    env_override = getenv("ARTIFACT_SIZE_LIMIT_MB")
    if env_override:
        return int(env_override)
    return get_envgene_config_yaml().get("save_artifacts", {}).get("size_limit_mb", CI_JOB_ARTIFACT_MAX_SIZE_MB)


def get_save_artifacts_strategy() -> SaveArtifactsStrategy:
    env_override = getenv("SAVE_ARTIFACTS_STRATEGY")
    if env_override:
        return SaveArtifactsStrategy(env_override)
    value = get_envgene_config_yaml().get("save_artifacts", {}).get("strategy", "ALWAYS")
    return SaveArtifactsStrategy(value)


def get_artifact_coordinate_source() -> ArtifactCoordinateSource:
    return ArtifactCoordinateSource(get_envgene_config_yaml().get("artifact_coordinate_source", "auto"))


def get_app_reg_defs_placement() -> AppRegDefsPlacement:
    return AppRegDefsPlacement.parse(get_envgene_config_yaml().get("app_reg_defs_placement", "root"))


def _get_env_dir(base_dir: str | Path, full_env_name: str | Path) -> Path:
    return Path(base_dir) / "environments" / full_env_name


def definition_write_dirs(base_dir: str | Path, full_env_name: str | Path,
                          placement: AppRegDefsPlacement | None = None) -> dict[str, list[Path]]:
    placement = placement or get_app_reg_defs_placement()
    dirs: dict[str, list[Path]] = {APPDEFS_DIRNAME: [], REGDEFS_DIRNAME: []}
    if placement.writes_root:
        dirs[APPDEFS_DIRNAME].append(Path(base_dir) / "appdefs")
        dirs[REGDEFS_DIRNAME].append(Path(base_dir) / "regdefs")
    if placement.writes_env:
        env_dir = _get_env_dir(base_dir, full_env_name)
        dirs[APPDEFS_DIRNAME].append(env_dir / APPDEFS_DIRNAME)
        dirs[REGDEFS_DIRNAME].append(env_dir / REGDEFS_DIRNAME)
    return dirs


def definition_dirs(base_dir: str | Path, full_env_name: str | Path,
                    placement: AppRegDefsPlacement | None = None) -> dict[str, Path]:
    placement = placement or get_app_reg_defs_placement()
    if placement is AppRegDefsPlacement.ROOT:
        return {
            APPDEFS_DIRNAME: Path(base_dir) / "appdefs",
            REGDEFS_DIRNAME: Path(base_dir) / "regdefs",
        }
    env_dir = _get_env_dir(base_dir, full_env_name)
    return {
        APPDEFS_DIRNAME: env_dir / APPDEFS_DIRNAME,
        REGDEFS_DIRNAME: env_dir / REGDEFS_DIRNAME,
    }


def appregdef_lookup_dirs(base_dir: str | Path, full_env_name: str | Path) -> dict[str, list[Path]]:
    env_dir = _get_env_dir(base_dir, full_env_name)
    base_path = Path(base_dir)
    return {
        APPDEFS_DIRNAME: [base_path / "appdefs", env_dir / APPDEFS_DIRNAME],
        REGDEFS_DIRNAME: [base_path / "regdefs", env_dir / REGDEFS_DIRNAME],
    }


def get_sbom_cache_enabled() -> bool:
    return get_envgene_config_yaml().get("sbom_cache", {}).get("enabled", True)


def get_sbom_retention_size_limit_mb() -> int:
    env_override = getenv("SBOM_RETENTION_SIZE_LIMIT_MB")
    if env_override:
        return int(env_override)
    return get_envgene_config_yaml().get("sbom_retention", {}).get("size_limit_mb", SBOM_RETENTION_MAX_SIZE_MB)
