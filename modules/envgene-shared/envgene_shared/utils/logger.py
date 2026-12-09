"""Facade. Code moved to envgene.common.logging; do not use in new code."""
from envgene.common.logging import (  # noqa: F401
    BANNER_WIDTH, CustomFormatter, banner, colorize, colorize_segment, log_level, log_level_str, log_section, logger,
)
