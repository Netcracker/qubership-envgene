"""EnvGene config values: regdef schemas, artifact size limits, save artifacts strategy, SBOM retention."""
from os import getenv

from envgene.yaml.config import get_envgene_config_yaml
from envgene.core.constants import CI_JOB_ARTIFACT_MAX_SIZE_MB, SBOM_RETENTION_MAX_SIZE_MB
from envgene.core.enums import ArtifactCoordinateSource, SaveArtifactsStrategy
from envgene.yaml.io import openYaml
from envgene.yaml.schema import validate_yaml_by_scheme_or_fail


REGDEF_V2_VERSION = "2.0"
ARTIFACT_DOWNLOAD_MAX_RETRIES_ENV = "ARTIFACT_DOWNLOAD_MAX_RETRIES"
DEFAULT_ARTIFACT_DOWNLOAD_MAX_RETRIES = 3
ARTIFACT_DOWNLOAD_MAX_RETRIES_LIMIT = 5
# Upper bound of parallel registry calls of one bulk resolution or download, as documented for the SBOM generator.
# One worker holds one connection to a registry and the runner opens a connection serially, so the number is a
# connection budget and not a throughput knob: a 50-application instance run measured 4.11 s at 3 workers, 6.51 s
# at 10 and 8.76-9.73 s at the 100 this phase used before, and 1 worker is as slow as 3 because the files are small.
# A bigger environment on a faster network raises it.
ARTIFACT_DOWNLOAD_MAX_CONNECTIONS_ENV = "TCP_CONNECTION_LIMIT"
DEFAULT_ARTIFACT_DOWNLOAD_MAX_CONNECTIONS = 3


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


def get_artifact_download_max_retries() -> int:
    env_override = getenv(ARTIFACT_DOWNLOAD_MAX_RETRIES_ENV)
    if env_override:
        try:
            retries = int(env_override)
        except ValueError:
            retries = -1
        if not 0 <= retries <= ARTIFACT_DOWNLOAD_MAX_RETRIES_LIMIT:
            raise ValueError(f"{ARTIFACT_DOWNLOAD_MAX_RETRIES_ENV} must be an integer from 0 to "
                             f"{ARTIFACT_DOWNLOAD_MAX_RETRIES_LIMIT}, got '{env_override}'")
        return retries
    return get_envgene_config_yaml().get("artifact_download", {}).get("max_retries",
                                                                      DEFAULT_ARTIFACT_DOWNLOAD_MAX_RETRIES)


def get_artifact_download_max_connections() -> int:
    env_override = getenv(ARTIFACT_DOWNLOAD_MAX_CONNECTIONS_ENV)
    if env_override:
        try:
            connections = int(env_override)
        except ValueError:
            connections = 0
        if connections < 1:
            raise ValueError(f"{ARTIFACT_DOWNLOAD_MAX_CONNECTIONS_ENV} must be a positive integer, "
                             f"got '{env_override}'")
        return connections
    return get_envgene_config_yaml().get("artifact_download", {}).get("max_connections",
                                                                      DEFAULT_ARTIFACT_DOWNLOAD_MAX_CONNECTIONS)


def get_sbom_cache_enabled() -> bool:
    return get_envgene_config_yaml().get("sbom_cache", {}).get("enabled", True)


def get_sbom_retention_size_limit_mb() -> int:
    env_override = getenv("SBOM_RETENTION_SIZE_LIMIT_MB")
    if env_override:
        return int(env_override)
    return get_envgene_config_yaml().get("sbom_retention", {}).get("size_limit_mb", SBOM_RETENTION_MAX_SIZE_MB)
