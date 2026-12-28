"""Prepare the job before the orchestrator: Git server trust, sparse checkout, CA certificates.

Runs as a separate process in GitLab before_script and in the GitHub Actions step, so that
hooks running before the orchestrator (the Metrics Collector start hook) trust the
certificates. Must stay cheap to import: only envgene.common, envgene.core.enums,
envgene.core.paths, envgene.files and envgene.git (checked by tests/pipeline/test_bootstrap.py).

handle_certs writes GIT_SSL_CAINFO and REQUESTS_CA_BUNDLE to ~/.bashrc; source it afterwards.
"""

import sys
from os import getenv

from envgene.common.logging import install_excepthook, logger
from pipeline.resolve_env_names import resolve_env_names
from utils.handle_certs import configure_git_server_trust, install_certificates
from utils.sparse_checkout import run_sparse_checkout


def main() -> int:
    try:
        env_names = resolve_env_names()
        configure_git_server_trust()
        if getenv("IS_LOCAL_DEV_TEST_ENVGENE") == "true":
            logger.info("Local test mode: skipping sparse checkout")
        else:
            run_sparse_checkout(env_names)
    finally:
        # Install whatever certificates are available even if the steps above failed,
        # so the Metrics Collector start hook can still reach the collector.
        install_certificates()
    return 0


if __name__ == "__main__":
    install_excepthook()
    sys.exit(main())
