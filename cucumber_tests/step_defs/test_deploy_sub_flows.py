import pytest
from pytest_bdd import scenarios
from cucumber_tests.shared_steps.calculator_cli_steps import _PRODUCTION_CLI
from cucumber_tests.step_defs.deploy_sub_flows_steps import *  # noqa: F401,F403
from cucumber_tests.step_defs.bgd_sub_flows_steps import *  # noqa: F401,F403
from cucumber_tests.shared_steps.common_steps import *  # noqa: F401,F403
from cucumber_tests.shared_steps.unified_pipeline_steps import *  # noqa: F401,F403

scenarios('../features/deploy-sub-flows.feature')


@pytest.fixture(autouse=True)
def use_production_cli_for_legacy_flow(workspace, request):
    if "legacy" not in request.node.name:
        return

    if not hasattr(workspace, "extra_env"):
        workspace.extra_env = {}
    workspace.extra_env["EFFECTIVE_SET_CLI_PATH"] = _PRODUCTION_CLI
