"""Logging configuration for the master server.

Uses stdlib logging with structured format. DEBUG level logs all packets
for protocol analysis.
"""

import logging
import sys

from src.config import Config


def setup_logging(config: Config | None = None) -> logging.Logger:
    """Configure and return the root logger for the master server.

    Args:
        config: Server configuration. Uses defaults if None.

    Returns:
        The configured root logger for the 'tpbp' namespace.
    """
    if config is None:
        config = Config()

    logger = logging.getLogger("tpbp")
    logger.setLevel(getattr(logging, config.log_level.upper(), logging.INFO))

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter(config.log_format))
        logger.addHandler(handler)

    return logger
