"""Configuration management with environment variable overrides and sensible defaults."""

import os
from dataclasses import dataclass, field


@dataclass
class Config:
    """Master server configuration.

    All settings can be overridden via environment variables prefixed with TPBP_.
    Example: TPBP_BIND_HOST=0.0.0.0 TPBP_BIND_PORT=10111
    """

    # Network
    bind_host: str = field(default_factory=lambda: os.environ.get("TPBP_BIND_HOST", "0.0.0.0"))
    bind_port: int = field(default_factory=lambda: int(os.environ.get("TPBP_BIND_PORT", "10111")))

    # Heartbeat / server registration
    heartbeat_interval: int = field(
        default_factory=lambda: int(os.environ.get("TPBP_HEARTBEAT_INTERVAL", "30"))
    )
    heartbeat_timeout: int = field(
        default_factory=lambda: int(os.environ.get("TPBP_HEARTBEAT_TIMEOUT", "60"))
    )
    stale_check_interval: int = field(
        default_factory=lambda: int(os.environ.get("TPBP_STALE_CHECK_INTERVAL", "15"))
    )

    # Logging
    log_level: str = field(default_factory=lambda: os.environ.get("TPBP_LOG_LEVEL", "INFO"))
    log_format: str = field(
        default_factory=lambda: os.environ.get(
            "TPBP_LOG_FORMAT",
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        )
    )

    # Limits
    max_servers: int = field(
        default_factory=lambda: int(os.environ.get("TPBP_MAX_SERVERS", "1000"))
    )
    max_packet_size: int = field(
        default_factory=lambda: int(os.environ.get("TPBP_MAX_PACKET_SIZE", "4096"))
    )
