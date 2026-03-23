"""Data model for game lobby state tracking."""

import time
from dataclasses import dataclass, field
from enum import Enum


class LobbyState(Enum):
    """Lifecycle states for a game lobby."""

    WAITING = "waiting"
    IN_PROGRESS = "in_progress"
    CLOSED = "closed"


@dataclass
class Lobby:
    """Tracks the state of a game lobby/session.

    A lobby is created when a host registers with the master server
    and removed when the host disconnects or the heartbeat times out.
    """

    server_ip: str
    server_port: int
    hostname: str
    gametype: str = ""
    mapname: str = ""
    numplayers: int = 0
    maxplayers: int = 8
    state: LobbyState = LobbyState.WAITING
    password_required: bool = False
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    players: list[str] = field(default_factory=list)

    @property
    def key(self) -> tuple[str, int]:
        """Registry key matching the associated GameServer."""
        return (self.server_ip, self.server_port)

    @property
    def is_full(self) -> bool:
        """Check if the lobby has reached max capacity."""
        return self.numplayers >= self.maxplayers

    def update(self, **kwargs) -> None:
        """Update lobby fields and refresh the updated_at timestamp."""
        for attr, value in kwargs.items():
            if hasattr(self, attr):
                setattr(self, attr, value)
        self.updated_at = time.time()

    def close(self) -> None:
        """Mark the lobby as closed."""
        self.state = LobbyState.CLOSED
        self.updated_at = time.time()
