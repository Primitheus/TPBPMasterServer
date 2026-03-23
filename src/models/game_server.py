"""Data model for registered game servers."""

import time
from dataclasses import dataclass, field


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
        }
