"""Data model for registered game servers."""

import logging
import time
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class GameServer:
    """Represents a game server registered with the master server.

    Keyed by (ip, port) tuple for O(1) lookup in the server registry.
    Fields map to GameSpy-style protocol keys used in server list responses.
    """

    ip: str
    port: int
    hostname: str
    gametype: str = ""
    mapname: str = ""
    numplayers: int = 0
    maxplayers: int = 8
    hostport: int = 0
    password: bool = False
    gamemode: str = "open"
    comp_class: str = ""
    friends_only: int = 0
    fleet_size: int = 0
    vic_pts: int = 0
    host_version: str = ""
    host_code: str = ""
    gamever: str = ""
    ip_address: str = ""
    ip_port: int = 0
    last_heartbeat: float = field(default_factory=time.time)

    @property
    def key(self) -> tuple[str, int]:
        """Registry key for this server."""
        return (self.ip, self.port)

    def is_expired(self, timeout: float = 60.0) -> bool:
        """Check if this server has missed its heartbeat timeout."""
        return (time.time() - self.last_heartbeat) > timeout

    def touch(self) -> None:
        """Update the last heartbeat timestamp."""
        self.last_heartbeat = time.time()

    def to_dict(self) -> dict[str, str]:
        """Serialize to GameSpy-style key-value dict (all string values)."""
        return {
            "hostname": self.hostname,
            "gametype": self.gametype,
            "mapname": self.mapname,
            "numplayers": str(self.numplayers),
            "maxplayers": str(self.maxplayers),
            "hostport": str(self.hostport),
            "hostip": self.ip,
            "password": "1" if self.password else "0",
            "gamemode": self.gamemode,
            "CompClass": self.comp_class,
            "FriendsOnly": str(self.friends_only),
            "FleetSize": str(self.fleet_size),
            "VicPts": str(self.vic_pts),
            "HostVersion": self.host_version,
            "HostCode": self.host_code,
            "gamever": self.gamever,
            "ip_address": self.ip_address,
            "ip_port": str(self.ip_port),
        }


class ServerRegistry:
    """Thread-safe registry of active game servers.

    Servers are keyed by (ip, port) tuple for O(1) lookup.
    Supports registration, update, timeout-based expiry, and explicit removal.
    """

    def __init__(self, timeout: float = 60.0) -> None:
        self.servers: dict[tuple[str, int], GameServer] = {}
        self.timeout = timeout

    def register(self, server: GameServer) -> None:
        """Register or update a game server entry."""
        server.touch()
        self.servers[server.key] = server
        logger.info("Server registered: %s:%d (%s)", server.ip, server.port, server.hostname)

    def update(self, key: tuple[str, int], **fields: object) -> bool:
        """Update fields on an existing server. Returns False if not found."""
        server = self.servers.get(key)
        if server is None:
            return False
        for attr, value in fields.items():
            if hasattr(server, attr):
                setattr(server, attr, value)
        server.touch()
        return True

    def remove(self, key: tuple[str, int]) -> bool:
        """Explicitly deregister a server. Returns False if not found."""
        server = self.servers.pop(key, None)
        if server is not None:
            logger.info("Server removed: %s:%d", key[0], key[1])
            return True
        return False

    def purge_expired(self) -> list[tuple[str, int]]:
        """Remove all servers that have exceeded the heartbeat timeout.

        Returns list of removed server keys.
        """
        expired = [k for k, s in self.servers.items() if s.is_expired(self.timeout)]
        for key in expired:
            logger.info("Server expired: %s:%d", key[0], key[1])
            del self.servers[key]
        return expired

    def get(self, key: tuple[str, int]) -> GameServer | None:
        """Look up a server by (ip, port) key."""
        return self.servers.get(key)

    def get_active_servers(self) -> list[GameServer]:
        """Return all non-expired servers."""
        self.purge_expired()
        return list(self.servers.values())
