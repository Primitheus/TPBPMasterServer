"""Entry point for the Treasure Planet: Battle at Procyon master server.

Loads configuration, sets up logging, registers signal handlers for
graceful shutdown, and runs the asyncio event loop.
"""

from __future__ import annotations

import asyncio
import logging
import signal
import sys

from src.config import Config
from src.server import MasterServer
from src.utils.logging_config import setup_logging

logger = logging.getLogger("tpbp.main")


async def main() -> None:
    """Start the master server with signal handling and graceful shutdown."""
    config = Config()
    setup_logging(config)

    logger.info(
        "Starting TPBP Master Server on %s:%d",
        config.bind_host,
        config.bind_port,
    )

    server = MasterServer(config)
    shutdown_event = asyncio.Event()

    loop = asyncio.get_running_loop()

    def _signal_handler() -> None:
        logger.info("Shutdown signal received")
        shutdown_event.set()

    # Register signal handlers (Unix only; on Windows use alternative)
    if sys.platform != "win32":
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, _signal_handler)
    else:
        # On Windows, SIGINT is handled by default KeyboardInterrupt
        signal.signal(signal.SIGTERM, lambda s, f: _signal_handler())

    try:
        await server.start()
        await shutdown_event.wait()
    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt received")
    finally:
        logger.info("Shutting down gracefully...")
        await server.stop()
        logger.info("Shutdown complete")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
