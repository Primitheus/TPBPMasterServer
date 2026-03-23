"""Server list query handler for browsing clients."""

import logging

from src.models.game_server import GameServer, ServerRegistry
from src.protocol.constants import ENCODING

logger = logging.getLogger(__name__)

# Maps GameServer attributes to protocol response keys (from protocol.md §6.3)
_RESPONSE_FIELDS: list[tuple[str, str]] = [
    ("hostname", "hostname"),
    ("numplayers", "NumPlayers"),
    ("maxplayers", "MaxPlayers"),
    ("mapname", "Senario"),
    ("gamemode", "gamemode"),
    ("comp_class", "CompClass"),
    ("friends_only", "FriendsOnly"),
    ("fleet_size", "FleetSize"),
    ("vic_pts", "VicPts"),
    ("host_version", "HostVersion"),
    ("host_code", "HostCode"),
    ("hostport", "Port"),
    ("ip_address", "ip_address"),
    ("ip_port", "ip_port"),
]


class ServerListHandler:
    """Processes server list query packets from browsing clients.

    Query format (from protocol.md §6.1):
        \\query\\0\\gamename\\tpbp\\end\\

    Response format (§6.2):
        \\ip\\<addr>:<port>\\hostname\\<name>\\...\\end\\
        (one entry per server, all sent sequentially)
    """

    def __init__(self, registry: ServerRegistry) -> None:
        self.registry = registry

    def handle(self, data: dict[str, str]) -> bytes:
        """Process a server list query and return the formatted response.

        Args:
            data: Parsed key-value pairs from the query packet.

        Returns:
            Formatted response bytes containing all matching servers,
            or empty bytes if no servers match.
        """
        gamename = data.get("gamename", "")
        servers = self.registry.get_active_servers()

        # Filter by gamename if specified
        if gamename:
            servers = [s for s in servers if s.gametype == gamename]

        if not servers:
            return b""

        response = "".join(self._format_server(s) for s in servers)
        return response.encode(ENCODING)

    def _format_server(self, server: GameServer) -> str:
        """Format a single server entry as a protocol response string.

        Each entry includes an ip field with address:port and all standard
        fields, terminated by \\end\\.
        """
        parts: list[str] = []

        # Leading ip field: ip:port for connection routing
        parts.append(f"\\ip\\{server.ip}:{server.port}")

        # Standard response fields
        for attr, key in _RESPONSE_FIELDS:
            value = getattr(server, attr, "")
            parts.append(f"\\{key}\\{value}")

        parts.append("\\end\\")
        return "".join(parts)
