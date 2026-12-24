import copy
import json
import os
import shlex
import uuid
from os import getenv
from pathlib import Path
from typing import Optional, Self, Any

import yaml
from pydantic import BaseModel, Field

from envgene.common.env import to_bool
from envgene.common.logging import logger
from envgene.files.ops import writeToFile
from regdefv2_adapter.regdefv2_adapter import REGDEFS_DIRNAME
from envgene.instance.deploy_plan import EnvgeneDeployPlan
from envgene.instance.effective_set import GenerationMode, PartialMergeMode, resolve_es_generation_mode
from envgene.instance.sd import calculate_merge_mode
from envgene.core.enums import (PipelineType, TemplateVersionUpdateMode, OperationType, BgdOperation, DeltaDeployType,
                                ExternalCredentialProvisioning)
from pipeline.parameter_names import METRICS_TRACE_ID_PARAMETER, SENSITIVE_PARAMETERS

JOB_ENV_EXPORTS = (
    "REQUESTS_CA_BUNDLE", "GIT_SSL_CAINFO", "LOCAL_APPDEFS_PATH", "LOCAL_REGDEFS_PATH", "LOCAL_PUBREG_FILE")


class PipelineParametersHandler(BaseModel):
    model_config = {"arbitrary_types_allowed": True}

    params: dict
    internal_params: dict
    sensitive_params: list[str] = Field(default_factory=lambda: list(SENSITIVE_PARAMETERS))
    full_env_name: str
    cluster_name: str
    env_name: str
    es_generation_mode: GenerationMode = GenerationMode.PARTIAL
    partial_merge_mode: PartialMergeMode | None = None
    namespace_by_deploy_postfix: dict = Field(default_factory=dict)
    # deployPostfix values known before this run that the Environment Template no longer renders
    removed_postfixes: frozenset[str] = Field(default_factory=frozenset)
    deploy_plan: EnvgeneDeployPlan = Field(default_factory=lambda: EnvgeneDeployPlan.read())
    deploy_plan_delta: EnvgeneDeployPlan = Field(default_factory=lambda: EnvgeneDeployPlan(entities=[]))
    work_dir: Path = Field(default_factory=lambda: Path(getenv('CI_PROJECT_DIR')))
    dotenv_path: Path = Field(default_factory=lambda: Path(f"{getenv('CI_PROJECT_DIR')}/envgene-vars.env"))
    committed_regdefs_dir: Path = Field(
        default_factory=lambda: Path(getenv('CI_PROJECT_DIR')) / REGDEFS_DIRNAME.lower()
    )
    # for reg defs v2 calculated from cloud e2e params
    transient_regdefs_dir: Optional[Path] = None
    rendered_regdef_names: list[str] = Field(default_factory=list)
    helm_map_repositories: dict = Field(default_factory=dict)

    @staticmethod
    def exclude_sensitive_parameters(params: dict[str, Any], sensitive_params: list[str]) -> dict[str, Any]:
        sensitive = set(sensitive_params)
        return {key: value for key, value in params.items() if key not in sensitive and value not in (None, "")}


    @staticmethod
    def build_params() -> dict: 
        full_env_name = getenv("ENV_NAMES")

        params = {
            'ENV_NAMES': full_env_name,
            # User inputs that select one environment; ENV_NAMES is derived from them in prepare_job().
            'CLUSTER_NAME': getenv("CLUSTER_NAME"),
            'ENVIRONMENT_NAME': getenv("ENVIRONMENT_NAME"),
            'PIPELINE_TYPE': getenv("PIPELINE_TYPE") or PipelineType.LEGACY.value,
            'ENV_BUILDER': to_bool(getenv("ENV_BUILDER")),
            'GET_PASSPORT': to_bool(getenv("GET_PASSPORT")),
            'GENERATE_EFFECTIVE_SET': to_bool(getenv("GENERATE_EFFECTIVE_SET")),
            'CMDB_IMPORT': to_bool(getenv("CMDB_IMPORT")),
            'CMDB_IMPORT_APP_DEFS': to_bool(getenv("CMDB_IMPORT_APP_DEFS")),
            'CMDB_IMPORT_REG_DEFS': to_bool(getenv("CMDB_IMPORT_REG_DEFS")),
            'ENV_TEMPLATE_VERSION': getenv("ENV_TEMPLATE_VERSION", ""),
            'CI_COMMIT_REF_NAME': getenv("CI_COMMIT_REF_NAME", ""),
            "SD_VERSION": getenv("SD_VERSION"),
            "SD_DATA": getenv("SD_DATA"),
            "SD_DELTA": getenv("SD_DELTA"),
            # SD_DELTA is deprecated but still selects the merge mode when SD_REPO_MERGE_MODE is not passed.
            "SD_REPO_MERGE_MODE": getenv("SD_REPO_MERGE_MODE")
            or calculate_merge_mode(None, getenv("SD_DELTA")).value,
            "ENV_INVENTORY_INIT": to_bool(getenv("ENV_INVENTORY_INIT")),
            "ENV_SPECIFIC_PARAMS": getenv("ENV_SPECIFIC_PARAMS"),
            "ENV_TEMPLATE_NAME": getenv("ENV_TEMPLATE_NAME"),
            'CRED_ROTATION_FORCE': getenv("CRED_ROTATION_FORCE", "false"),
            'GITLAB_RUNNER_TAG_NAME': getenv("GITLAB_RUNNER_TAG_NAME", ""),
            'RUNNER_SCRIPT_TIMEOUT': getenv("RUNNER_SCRIPT_TIMEOUT", "10m"),
            'DEPLOYMENT_SESSION_ID': getenv("DEPLOYMENT_SESSION_ID", ""),
            'ENVGENE_LOG_LEVEL': getenv("ENVGENE_LOG_LEVEL", "INFO"),
            'CALCULATOR_CLI_JAVA_OPTIONS': getenv("CALCULATOR_CLI_JAVA_OPTIONS", ""),
            "EFFECTIVE_SET_CONFIG": getenv("EFFECTIVE_SET_CONFIG"),
            "ENV_INVENTORY_CONTENT": getenv("ENV_INVENTORY_CONTENT"),
            "CUSTOM_PARAMS": getenv("CUSTOM_PARAMS"),
            "DEPLOYMENT_TICKET_ID": getenv("DEPLOYMENT_TICKET_ID"),
            "ENV_TEMPLATE_VERSION_UPDATE_MODE": getenv(
                "ENV_TEMPLATE_VERSION_UPDATE_MODE", TemplateVersionUpdateMode.PERSISTENT.value),
            "OPERATION_TYPE": getenv("OPERATION_TYPE", OperationType.DEPLOY.value),
            "PROFILE": getenv("PROFILE", ""),
            "DELTA_DEPLOY": getenv("DELTA_DEPLOY", DeltaDeployType.NONE.value),
            "SSL_CERTIFICATES_BUNDLE": getenv("SSL_CERTIFICATES_BUNDLE"),
            "NAMESPACE_NAMES": getenv("NAMESPACE_NAMES", ""),
            "APPLICATION_VERSIONS": getenv("APPLICATION_VERSIONS"),
            "DEPLOY_POSTFIXES_FILTER": getenv("DEPLOY_POSTFIXES_FILTER", ""),
            "NAMESPACE_NAMES_FILTER": getenv("NAMESPACE_NAMES_FILTER", ""),
            "COMPONENT_NAMES_FILTER": getenv("COMPONENT_NAMES_FILTER", ""),
            "WAVE_NAMES_FILTER": getenv("WAVE_NAMES_FILTER", ""),
            "BG_NS_TARGET": getenv("BG_NS_TARGET"),
            "CRED_ROTATION_PAYLOAD": getenv("CRED_ROTATION_PAYLOAD"),
            "BGD_OPERATION": getenv("BGD_OPERATION"),
            "BG_STATE": getenv("BG_STATE"),
            "EXTERNAL_CREDENTIAL_PROVISIONING": getenv("EXTERNAL_CREDENTIAL_PROVISIONING", ExternalCredentialProvisioning.APPLY.value),
            "DOBP_METRICS_COLLECTOR_URL": getenv("DOBP_METRICS_COLLECTOR_URL", ""),
            "METRICS_COLLECTOR_PARENT_ID": getenv("METRICS_COLLECTOR_PARENT_ID", ""),
            "METRICS_COLLECTOR_TRACE_ID": getenv("METRICS_COLLECTOR_TRACE_ID", ""),
        }

        for k, v in params.items():
            try:
                parsed = yaml.safe_load(v)
            except (yaml.YAMLError, AttributeError):
                continue
            if isinstance(parsed, (dict, list)):
                params[k] = json.dumps(parsed, separators=(",", ":"), default=str)
        return params

    @classmethod
    def from_env(cls) -> Self:
        params = cls.build_params()
        if not params['DEPLOYMENT_SESSION_ID']:
            params['DEPLOYMENT_SESSION_ID'] = str(uuid.uuid4())
        full_env_name = params['ENV_NAMES']
        cluster_name, env_name = full_env_name.split("/", 1)

        for k, v in params.items():
            if v is not None:
                os.environ[k] = str(v)
        internal_params = {
            'FULL_ENV_NAME': full_env_name,
            'CLUSTER_NAME': cluster_name,
            'ENVIRONMENT_NAME': env_name,
        }
        internal_params.update({name: value for name in JOB_ENV_EXPORTS if (value := getenv(name))})
        for k, v in internal_params.items():
            os.environ[k] = v
        return cls(
            params=params,
            internal_params=internal_params,
            full_env_name=full_env_name,
            cluster_name=cluster_name,
            env_name=env_name,
            es_generation_mode=resolve_es_generation_mode(cluster_name, env_name),
        )

    def is_gitlab_deploy(self) -> bool:
        return self.params.get("PIPELINE_TYPE") == PipelineType.GITLAB_DEPLOY

    def is_bgd_warmup(self) -> bool:
        return (OperationType(self.params.get('OPERATION_TYPE')) == OperationType.BGD
                and BgdOperation(self.params.get('BGD_OPERATION')) == BgdOperation.WARMUP)

    def has_sd_input(self) -> bool:
        sd_version = self.params.get("SD_VERSION")
        sd_data = self.params.get("SD_DATA")
        if sd_version and sd_data:
            raise ValueError("SD_VERSION and SD_DATA cannot be provided at the same time")
        return bool(sd_version or sd_data)

    def is_clean(self) -> bool:
        return OperationType(self.params.get('OPERATION_TYPE')) == OperationType.CLEAN

    def is_deploy_or_clean(self) -> bool:
        return OperationType(self.params.get('OPERATION_TYPE')) in (OperationType.DEPLOY, OperationType.CLEAN)

    # temporary, for get_sboms only - drop once sbom generation moves into effective_set_entrypoint.py
    def resolve_source_dp(self) -> EnvgeneDeployPlan | None:
        if self.is_gitlab_deploy():
            return None if self.is_clean() else self.deploy_plan_delta
        if self.es_generation_mode == GenerationMode.FULL:
            return self.deploy_plan
        if self.partial_merge_mode == PartialMergeMode.FORWARD:
            return self.deploy_plan_delta
        return None

    def log_pipeline_params(self) -> None:
        params = {**self.internal_params, **copy.deepcopy(self.params)}
        if params.get("CRED_ROTATION_PAYLOAD"):
            params["CRED_ROTATION_PAYLOAD"] = "***"

        env_inventory_content = params.get("ENV_INVENTORY_CONTENT")
        if env_inventory_content:
            parsed = json.loads(env_inventory_content)
            self._hide_secrets(parsed)
            params["ENV_INVENTORY_CONTENT"] = json.dumps(parsed, separators=(",", ":"))

        params_str = "Input parameters are: " + "".join(f"\n{k.upper()}: {v}" for k, v in params.items())
        logger.info(params_str)

    def write_dotenv(self, exclude_keys: set[str] | None = None) -> None:
        excluded = exclude_keys or set()
        lines = []
        for key, value in {**self.params, **self.internal_params}.items():
            if value is None or key in self.sensitive_params or key in excluded:
                continue
            value = str(value)
            if "\n" in value:
                raise ValueError(f"Newlines are not allowed in dotenv values: {key}.")
            lines.append(f"{key}={shlex.quote(value)}")
        writeToFile(self.dotenv_path, "\n".join(lines))

    def _hide_secrets(self, data) -> None:
        if isinstance(data, dict):
            for k, v in data.items():
                if k.lower() in {"username", "password", "secret"}:
                    data[k] = "***"
                else:
                    self._hide_secrets(v)
        elif isinstance(data, list):
            for item in data:
                self._hide_secrets(item)


def snapshot_inputs() -> dict[str, str]:
    """The pipeline parameters the user passed, as passed: read before build_params() normalizes them.

    An empty value counts as not passed. METRICS_COLLECTOR_TRACE_ID is not a parameter: CI may export a generated one.
    """
    try:
        names = PipelineParametersHandler.build_params()
    except Exception:
        logger.warning("Failed to read the pipeline parameters for the Metrics Collector report.", exc_info=True)
        return {}
    return {name: value for name in names
            if name != METRICS_TRACE_ID_PARAMETER and (value := os.getenv(name))}
