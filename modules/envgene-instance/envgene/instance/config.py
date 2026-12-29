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
# config.yml key: (variable, default, maximum). The defaults of the first three are those of the library.
ARTIFACT_DOWNLOAD_RETRY_BACKOFF = {
    "retry_backoff_factor": ("ARTIFACT_DOWNLOAD_RETRY_BACKOFF_FACTOR", 0.5, 30),
    "retry_backoff_max": ("ARTIFACT_DOWNLOAD_RETRY_BACKOFF_MAX", 8, 300),
    "retry_backoff_jitter": ("ARTIFACT_DOWNLOAD_RETRY_BACKOFF_JITTER", 0.5, 30),
    "retry_backoff_scale": ("ARTIFACT_DOWNLOAD_RETRY_BACKOFF_SCALE", 1, 10),
}
ARTIFACT_DOWNLOAD_REQUEST_TIMEOUT_ENV = "ARTIFACT_DOWNLOAD_REQUEST_TIMEOUT"
DEFAULT_ARTIFACT_DOWNLOAD_REQUEST_TIMEOUT = 30
ARTIFACT_DOWNLOAD_REQUEST_TIMEOUT_LIMIT = 300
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


def get_artifact_download_retry_backoff(key: str) -> float:
    env_name, default, limit = ARTIFACT_DOWNLOAD_RETRY_BACKOFF[key]
    env_override = getenv(env_name)
    if env_override:
        try:
            value = float(env_override)
        except ValueError:
            value = -1
        if not 0 <= value <= limit:
            raise ValueError(f"{env_name} must be a number from 0 to {limit}, got '{env_override}'")
        return value
    return get_envgene_config_yaml().get("artifact_download", {}).get(key, default)


def get_artifact_download_request_timeout() -> int:
    env_override = getenv(ARTIFACT_DOWNLOAD_REQUEST_TIMEOUT_ENV)
    if env_override:
        try:
            timeout = int(env_override)
        except ValueError:
            timeout = 0
        if not 1 <= timeout <= ARTIFACT_DOWNLOAD_REQUEST_TIMEOUT_LIMIT:
            raise ValueError(f"{ARTIFACT_DOWNLOAD_REQUEST_TIMEOUT_ENV} must be an integer from 1 to "
                             f"{ARTIFACT_DOWNLOAD_REQUEST_TIMEOUT_LIMIT}, got '{env_override}'")
        return timeout
    return get_envgene_config_yaml().get("artifact_download", {}).get("request_timeout",
                                                                      DEFAULT_ARTIFACT_DOWNLOAD_REQUEST_TIMEOUT)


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
