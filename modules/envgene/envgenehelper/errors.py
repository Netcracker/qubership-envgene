"""Facade. Code moved to envgene.common.errors; do not use in new code."""
from envgene.common.errors import (  # noqa: F401
    EnvGeneError, EnvironmentError, IntegrationError, ReferenceError, RuntimeError, TypeError, ValidationError,
    ValueError,
)
