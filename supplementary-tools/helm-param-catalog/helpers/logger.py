import logging
import os


logger = logging.getLogger("envgene")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s [%(levelname)-8s] %(message)s [%(filename)s:%(lineno)d]"
        )
    )
    logger.addHandler(handler)

logger.setLevel(
    logging.DEBUG if os.getenv("NG_CI_DEBUG", "").lower() == "true" else logging.INFO
)
