"""Heartbeat handler for game server registration and keepalive."""

import logging

from src.models.game_server import GameServer, ServerRegistry

logger = logging.getLogger(__name__)

# Fields from heartbeat packets mapped to GameServer attributes.
# All fields from protocol spec §5.2 (heartbeat/query_port handled separately).
_FIELD_MAP: dict[str, str] = {
    "gamename": "gametype",
    "GameName": "hostname",
    "gamemode": "gamemode",
    "gamever": "gamever",
    "NumPlayers": "numplayers",
    "MaxPlayers": "maxplayers",
    "Senario": "mapname",  # Intentionally misspelled to match game binary
    "CompClass": "comp_class",
    "FriendsOnly": "friends_only",
    "FleetSize": "fleet_size",
    "VicPts": "vic_pts",
    "HostVersion": "host_version",
    "HostCode": "host_code",
    "Port": "hostport",
    "ip_address": "ip_address",
    "ip_port": "ip_port",
}

# Fields that should be parsed as integers
_INT_FIELDS: set[str] = {
    "numplayers", "maxplayers", "hostport", "friends_only",
    "fleet_size", "vic_pts", "ip_port",
}


class HeartbeatHandler:
    """Processes heartbeat packets from game hosts.

    Heartbeat format (from protocol.md):
        heartbeat\\<query_port>\\gamename\\<id>\\GameName\\<name>\\...\\end\\

    The handler registers new servers, updates existing entries on
    subsequent heartbeats, and supports explicit deregistration on
    TCP disconnect.
    """

    def __init__(self, registry: ServerRegistry) -> None:
        self.registry = registry

    def handle(self, data: dict[str, str], client_ip: str) -> None:
        """Process a heartbeat packet.

        Args:
            data: Parsed key-value pairs from the heartbeat packet.
                  The 'heartbeat' key contains the query port value.
            client_ip: IP address of the sending client.
        """
        query_port_str = data.get("heartbeat", "")
        try:
            query_port = int(query_port_str)
        except (ValueError, TypeError):
            logger.warning("Invalid heartbeat port from %s: %r", client_ip, query_port_str)
            return

        key = (client_ip, query_port)
        existing = self.registry.get(key)

        if existing is not None:
            # Update existing server entry
            updates = self._extract_fields(data)
            self.registry.update(key, **updates)
        else:
            # Register new server
            server = self._build_server(data, client_ip, query_port)
            self.registry.register(server)

    def handle_disconnect(self, client_ip: str, port: int) -> None:
        """Handle TCP disconnect — immediately remove the server.

        Args:
            client_ip: IP address of the disconnected client.
            port: Query port of the disconnected server.
        """
        self.registry.remove((client_ip, port))

    def _build_server(self, data: dict[str, str], ip: str, port: int) -> GameServer:
        """Create a GameServer from heartbeat data."""
        fields = self._extract_fields(data)
        hostname = fields.pop("hostname", f"Server {ip}:{port}")
        return GameServer(
            ip=ip,
            port=port,
            hostname=hostname,
            **fields,
        )

    def _extract_fields(self, data: dict[str, str]) -> dict[str, object]:
        """Extract and convert heartbeat fields to GameServer attribute names."""
        result: dict[str, object] = {}
        for packet_key, attr_name in _FIELD_MAP.items():
            if packet_key in data:
                value: object = data[packet_key]
                if attr_name in _INT_FIELDS:
                    try:
                        value = int(data[packet_key])
                    except (ValueError, TypeError):
                        continue
                result[attr_name] = value
        return result
