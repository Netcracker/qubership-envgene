"""Environment variables and the base paths taken from them."""

from os import getenv
from pathlib import Path

from envgene.common.logging import logger


def getenv_with_error(var_name, *, no_log=False):
    var = getenv(var_name)
    if not var:
        raise ValueError(f'Required value was not given and is not set in environment as {var_name}')
    if not no_log:
        logger.debug(f"{var_name}: {var}")
    return var


def to_bool(value, default: bool = False) -> bool:
    normalized = str(value).strip().lower()
    if normalized == "true":
        return True
    if normalized == "false":
        return False
    return default


def get_schema_dir() -> Path:
    return Path(getenv("JSON_SCHEMAS_DIR", "/schemas"))


def get_project_root() -> Path:
    project_dir = getenv("CI_PROJECT_DIR")
    if project_dir:
        return Path(project_dir)
    return Path.cwd()
