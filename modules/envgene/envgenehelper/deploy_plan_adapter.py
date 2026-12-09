"""Facade. Code moved to envgene.common.errors, envgene.common.logging, envgene.core.paths, envgene.instance.deploy_plan, envgene.instance.environment, envgene.instance.sd, envgene.yaml.io; do not use in new code."""
from dpg.v1.internal.deployment_plan.models import DeployPlan, DeployPlanEntity, GenerationType  # noqa: F401
from envgene.common.errors import ReferenceError  # noqa: F401
from envgene.common.logging import logger  # noqa: F401
from envgene.core.paths import INVENTORY_DIR_NAME  # noqa: F401
from envgene.instance.deploy_plan import (DELTA_DEPLOY_PLAN_FILE_NAME, DEPLOY_PLAN_FILE_NAME, EnvgeneDeployPlan,  # noqa: F401
                                          adapt_sd_to_deploy_plan, resolve_namespace_entry)
from envgene.instance.environment import get_current_env_dir_from_env_vars, parse_bg_ns_target  # noqa: F401
from envgene.instance.sd import SD_FILE_NAME, get_sd_dir  # noqa: F401
from envgene.yaml.io import openYaml, write_yaml_file  # noqa: F401
from os import getenv  # noqa: F401
from pathlib import Path  # noqa: F401
