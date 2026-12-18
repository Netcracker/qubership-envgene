import logging

from envgene_shared.utils.logger import logger


def test_library_http_trace_goes_to_the_envgene_handlers_at_the_envgene_level():
    trace_logger = logging.getLogger("qubership_pipelines_common_library.http")

    assert trace_logger.level == logger.level
    assert trace_logger.propagate is False
    assert trace_logger.handlers == logger.handlers
