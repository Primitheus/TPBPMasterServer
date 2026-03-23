"""Session lifecycle management and connection orchestration.

Manages the lifecycle of game lobbies tracked alongside the server registry.
Provides connection info (external IP + port) for clients to establish
P2P sessions with game hosts.
"""

import logging

from src.models.game_server import GameServer, ServerRegistry
from src.models.lobby import Lobby, LobbyState

logger = logging.getLogger(__name__)


class SessionHandler:
    """Orchestrates session lifecycle and connection info for P2P joining.

    Maintains a parallel lobby registry that tracks richer session state
    (lobby phase, player list) alongside the lightweight ServerRegistry
    used for heartbeat/query responses.

    Lifecycle:
        1. Host sends first heartbeat -> create_session()
        2. Host sends subsequent heartbeats -> update_session()
        3. Host disconnects or times out -> remove_session()
        4. Client requests connection info -> get_connection_info()
    """

    def __init__(self, registry: ServerRegistry) -> None:
        self.registry = registry
        self.lobbies: dict[tuple[str, int], Lobby] = {}

    def create_session(self, server: GameServer) -> Lobby:
        """Create a lobby for a newly registered server.

        Args:
            server: The GameServer entry from the registry.

        Returns:
            The newly created Lobby instance.
        """
        lobby = Lobby(
            server_ip=server.ip,
            server_port=server.port,
            hostname=server.hostname,
            gametype=server.gametype,
            mapname=server.mapname,
            numplayers=server.numplayers,
            maxplayers=server.maxplayers,
            password_required=server.password,
            state=LobbyState.WAITING,
        )
        self.lobbies[server.key] = lobby
        logger.info("Session created: %s (%s)", server.hostname, server.key)
        return lobby

    def update_session(self, server: GameServer) -> Lobby | None:
        """Update a lobby to reflect current server state.

        If no lobby exists for this server, one is created automatically.

        Args:
            server: The updated GameServer entry.

        Returns:
            The updated Lobby, or None if creation also failed.
        """
        lobby = self.lobbies.get(server.key)
        if lobby is None:
            return self.create_session(server)

        lobby.update(
            hostname=server.hostname,
            gametype=server.gametype,
            mapname=server.mapname,
            numplayers=server.numplayers,
            maxplayers=server.maxplayers,
            password_required=server.password,
        )

        if server.gamemode == "init":
            lobby.state = LobbyState.IN_PROGRESS
        elif lobby.state != LobbyState.CLOSED:
            lobby.state = LobbyState.WAITING

        return lobby

    def remove_session(self, key: tuple[str, int]) -> bool:
        """Remove a session on host disconnect or heartbeat timeout.

        Args:
            key: (ip, port) tuple identifying the server.

        Returns:
            True if a session was removed, False if not found.
        """
        lobby = self.lobbies.pop(key, None)
        if lobby is not None:
            lobby.close()
            logger.info("Session removed: %s", key)
            return True
        return False

    def purge_expired(self) -> list[tuple[str, int]]:
        """Remove lobbies whose servers have expired from the registry.

        Returns:
            List of removed session keys.
        """
        active_keys = {s.key for s in self.registry.get_active_servers()}
        expired = [k for k in self.lobbies if k not in active_keys]
        for key in expired:
            self.remove_session(key)
        return expired

    def get_connection_info(self, key: tuple[str, int]) -> dict[str, str] | None:
        """Return the IP and port a client needs to join a game host.

        The master server provides the host's external IP (recorded from
        the TCP/UDP source address) and the game hosting port so clients
        can establish a direct P2P connection.

        Args:
            key: (ip, port) tuple identifying the server.

        Returns:
            Dict with 'ip' and 'port' for P2P connection, or None.
        """
        server = self.registry.get(key)
        if server is None:
            return None

        lobby = self.lobbies.get(key)
        if lobby is not None and lobby.state == LobbyState.CLOSED:
            return None

        return {
            "ip": server.ip,
            "port": str(server.hostport if server.hostport else server.port),
        }

    def get_session(self, key: tuple[str, int]) -> Lobby | None:
        """Look up a lobby by (ip, port) key."""
        return self.lobbies.get(key)

    def get_active_sessions(self) -> list[Lobby]:
        """Return all non-closed lobbies."""
        self.purge_expired()
        return [l for l in self.lobbies.values() if l.state != LobbyState.CLOSED]
