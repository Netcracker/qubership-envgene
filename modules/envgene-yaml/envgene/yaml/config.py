"""EnvGene config: configuration/config.yml of the instance repository, read as raw YAML."""
from functools import lru_cache

from envgene.common.env import get_project_root
from envgene.common.logging import logger
from envgene.yaml.io import get_empty_yaml, openYaml
from envgene.yaml.schema import validate_yaml_by_scheme_or_fail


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
