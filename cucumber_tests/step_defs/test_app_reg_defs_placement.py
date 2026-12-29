from pytest_bdd import scenarios
from cucumber_tests.shared_steps.app_reg_defs_placement_steps import *  # noqa: F401,F403
from cucumber_tests.shared_steps.common_steps import *  # noqa: F401,F403
from cucumber_tests.shared_steps.inventory_gen_steps import *  # noqa: F401,F403
from cucumber_tests.shared_steps.unified_pipeline_steps import *  # noqa: F401,F403

scenarios('../features/app-reg-defs-placement.feature')
