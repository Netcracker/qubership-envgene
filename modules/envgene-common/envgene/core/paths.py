"""Paths of the instance repository built from strings, without reading the disk."""

import os
from pathlib import Path

PUBREG_PARAMS_FILENAME = "pubreg_params.yaml"

REPO_ROOT_PATHS = [
    "appdefs/",
    "regdefs/",
    "configuration/",
    "sboms/",
    "templates/",
    "ca_bundle/",
]


def get_env_artifact_paths(cluster_name: str, env_name: str) -> list[str]:
    env_artifact_paths = [
        f'environments/{cluster_name}/{env_name}'
    ]
    shared_entity_paths = get_shared_entity_paths(cluster_name)
    env_artifact_paths.extend(shared_entity_paths)

    return env_artifact_paths


def get_shared_entity_paths(cluster_name: str) -> list[str]:
    env_artifact_subdirs = [
        "configuration",
        "configurations",
        "resource_profiles",
        "rp_override",
        "Profiles",
        "parameters",
        "cloud-passport",
        "cloud-passports",
        "credentials",
        "Credentials",
        "shared-credentials",
    ]

    cluster_only_subdirs = [
        "app-deployer",
        "cloud-deployer",
    ]

    paths = [f"environments/{d}" for d in env_artifact_subdirs]

    paths.extend(
        f"environments/{cluster_name}/{d}"
        for d in env_artifact_subdirs + cluster_only_subdirs
    )

    return paths


def get_sparse_checkout_paths(full_env_name: str) -> list[str]:
    if "/" not in full_env_name:
        raise ValueError(
            f"Invalid environment name '{full_env_name}'. "
            f"Expected format: <cluster>/<env>"
        )

    cluster_name, env_name = full_env_name.split("/", 1)
    paths = list(REPO_ROOT_PATHS)
    paths.extend(get_env_artifact_paths(cluster_name, env_name))

    if os.getenv("CRED_ROTATION_PAYLOAD"):
        paths.append(f"environments/{cluster_name}/")

    return paths


def pubreg_transient_dir(work_dir) -> Path:
    return Path(work_dir) / "tmp" / "envgene-regdefv2-adapter"


INVENTORY_DIR_NAME = "Inventory"
ENV_DEFINITION_FILE_NAME = "env_definition.yml"
CREDENTIALS_DIR_NAME = "Credentials"
CREDENTIALS_FILE_NAME = "credentials.yml"
DEFAULT_PASSPORT_NAME = "passport"
DEFAULT_PASSPORT_DIR_NAME = "cloud-passport"
INV_GEN_CREDS_PATH = "Inventory/credentials/inventory_generation_creds.yml"


def get_env_instances_dir(environment_name, cluster_name, instances_dir):
    return f"{instances_dir}/{cluster_name}/{environment_name}"


def getEnvDefinitionPath(env_dir) -> str:
    return str(Path(env_dir) / INVENTORY_DIR_NAME / ENV_DEFINITION_FILE_NAME)


def getEnvCredentialsPath(env_dir):
    return f"{env_dir}/{CREDENTIALS_DIR_NAME}/{CREDENTIALS_FILE_NAME}"


def get_sboms_dir(work_dir) -> Path:
    return Path(work_dir) / "sboms"


def render_workspace_dir(work_dir) -> Path:
    return Path(work_dir) / "tmp" / "render-workspace"
