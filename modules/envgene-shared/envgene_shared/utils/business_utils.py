"""Facade for envgene.common.env; get_envgene_config_yaml still lives here."""
from functools import lru_cache
from os import getenv  # noqa: F401
from pathlib import Path  # noqa: F401

from envgene.common.env import get_project_root, get_schema_dir, getenv_with_error, to_bool  # noqa: F401
from envgene.common.logging import logger
from envgene_shared.utils.yaml_utils import openYaml, get_empty_yaml, validate_yaml_by_scheme_or_fail


@lru_cache(maxsize=1)
def get_envgene_config_yaml():
    envgene_config_path = get_project_root()/"configuration"/"config.yml"
    try:
        config = openYaml(envgene_config_path, safe_load=True)
    except FileNotFoundError:
        logger.warning(f'Failed to find config file in {envgene_config_path}')
        return get_empty_yaml()
    validate_yaml_by_scheme_or_fail(input_yaml_content=config, schema_name="config.schema.json")
    logger.debug(f"Config content: {config}")
    return config
