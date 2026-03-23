"""Unit tests for HeartbeatHandler."""

import time

import pytest

from src.handlers.heartbeat import HeartbeatHandler
from src.models.game_server import GameServer, ServerRegistry


@pytest.fixture
def registry() -> ServerRegistry:
    return ServerRegistry(timeout=60.0)


@pytest.fixture
def handler(registry: ServerRegistry) -> HeartbeatHandler:
    return HeartbeatHandler(registry)


def _make_heartbeat_data(**overrides: str) -> dict[str, str]:
    """Build a full heartbeat data dict with sensible defaults."""
    data: dict[str, str] = {
        "heartbeat": "7778",
        "gamename": "tpbp",
        "GameName": "Test Server",
        "gamemode": "open",
        "gamever": "1.0",
        "NumPlayers": "2",
        "MaxPlayers": "8",
        "Senario": "map01",
        "CompClass": "A",
        "FriendsOnly": "0",
        "FleetSize": "4",
        "VicPts": "100",
        "HostVersion": "1.0.0",
        "HostCode": "ABC",
        "Port": "7777",
        "ip_address": "192.168.1.1",
        "ip_port": "7778",
    }
    data.update(overrides)
    return data


class TestRegisterNewServer:
    """Heartbeat from an unknown (ip, port) registers a new server."""

    def test_new_server_registered(self, handler: HeartbeatHandler, registry: ServerRegistry) -> None:
        handler.handle(_make_heartbeat_data(), "10.0.0.1")
        server = registry.get(("10.0.0.1", 7778))
        assert server is not None
        assert server.hostname == "Test Server"

    def test_new_server_uses_ip_and_query_port_as_key(self, handler: HeartbeatHandler, registry: ServerRegistry) -> None:
        handler.handle(_make_heartbeat_data(heartbeat="9999"), "10.0.0.1")
        assert registry.get(("10.0.0.1", 9999)) is not None

    def test_default_hostname_when_missing(self, handler: HeartbeatHandler, registry: ServerRegistry) -> None:
        data = _make_heartbeat_data()
        del data["GameName"]
        handler.handle(data, "10.0.0.1")
        server = registry.get(("10.0.0.1", 7778))
        assert server is not None
        assert "10.0.0.1" in server.hostname


class TestUpdateExistingServer:
    """Subsequent heartbeats update existing server entry."""

    def test_update_fields_on_second_heartbeat(self, handler: HeartbeatHandler, registry: ServerRegistry) -> None:
        handler.handle(_make_heartbeat_data(), "10.0.0.1")
        handler.handle(_make_heartbeat_data(NumPlayers="5"), "10.0.0.1")
        server = registry.get(("10.0.0.1", 7778))
        assert server is not None
        assert server.numplayers == 5

    def test_touch_updates_last_heartbeat(self, handler: HeartbeatHandler, registry: ServerRegistry) -> None:
        handler.handle(_make_heartbeat_data(), "10.0.0.1")
        server = registry.get(("10.0.0.1", 7778))
        assert server is not None
        old_ts = server.last_heartbeat
        time.sleep(0.01)
        handler.handle(_make_heartbeat_data(), "10.0.0.1")
        assert server.last_heartbeat > old_ts


class TestDisconnectCleanup:
    """handle_disconnect removes the server immediately."""

    def test_disconnect_removes_server(self, handler: HeartbeatHandler, registry: ServerRegistry) -> None:
        handler.handle(_make_heartbeat_data(), "10.0.0.1")
        handler.handle_disconnect("10.0.0.1", 7778)
        assert registry.get(("10.0.0.1", 7778)) is None

    def test_disconnect_nonexistent_is_noop(self, handler: HeartbeatHandler, registry: ServerRegistry) -> None:
        handler.handle_disconnect("10.0.0.1", 9999)  # should not raise


class TestFieldMapping:
    """All 18 protocol fields are correctly mapped to GameServer attributes."""

    def test_all_fields_mapped(self, handler: HeartbeatHandler, registry: ServerRegistry) -> None:
        handler.handle(_make_heartbeat_data(), "10.0.0.1")
        server = registry.get(("10.0.0.1", 7778))
        assert server is not None

        assert server.gametype == "tpbp"
        assert server.hostname == "Test Server"
        assert server.gamemode == "open"
        assert server.gamever == "1.0"
        assert server.numplayers == 2
        assert server.maxplayers == 8
        assert server.mapname == "map01"
        assert server.comp_class == "A"
        assert server.friends_only == 0
        assert server.fleet_size == 4
        assert server.vic_pts == 100
        assert server.host_version == "1.0.0"
        assert server.host_code == "ABC"
        assert server.hostport == 7777
        assert server.ip_address == "192.168.1.1"
        assert server.ip_port == 7778

    def test_string_fields_stay_strings(self, handler: HeartbeatHandler, registry: ServerRegistry) -> None:
        handler.handle(_make_heartbeat_data(), "10.0.0.1")
        server = registry.get(("10.0.0.1", 7778))
        assert server is not None
        assert isinstance(server.gametype, str)
        assert isinstance(server.hostname, str)
        assert isinstance(server.gamemode, str)
        assert isinstance(server.gamever, str)
        assert isinstance(server.host_version, str)
        assert isinstance(server.host_code, str)
        assert isinstance(server.comp_class, str)
        assert isinstance(server.ip_address, str)

    def test_int_fields_are_ints(self, handler: HeartbeatHandler, registry: ServerRegistry) -> None:
        handler.handle(_make_heartbeat_data(), "10.0.0.1")
        server = registry.get(("10.0.0.1", 7778))
        assert server is not None
        assert isinstance(server.numplayers, int)
        assert isinstance(server.maxplayers, int)
        assert isinstance(server.hostport, int)
        assert isinstance(server.friends_only, int)
        assert isinstance(server.fleet_size, int)
        assert isinstance(server.vic_pts, int)
        assert isinstance(server.ip_port, int)


class TestInvalidPortHandling:
    """Invalid heartbeat port values are rejected gracefully."""

    def test_non_numeric_port_ignored(self, handler: HeartbeatHandler, registry: ServerRegistry) -> None:
        handler.handle({"heartbeat": "abc", "GameName": "Bad"}, "10.0.0.1")
        assert len(registry.servers) == 0

    def test_empty_port_ignored(self, handler: HeartbeatHandler, registry: ServerRegistry) -> None:
        handler.handle({"heartbeat": "", "GameName": "Bad"}, "10.0.0.1")
        assert len(registry.servers) == 0

    def test_missing_port_ignored(self, handler: HeartbeatHandler, registry: ServerRegistry) -> None:
        handler.handle({"GameName": "Bad"}, "10.0.0.1")
        assert len(registry.servers) == 0

    def test_invalid_int_field_skipped(self, handler: HeartbeatHandler, registry: ServerRegistry) -> None:
        handler.handle(_make_heartbeat_data(NumPlayers="not_a_number"), "10.0.0.1")
        server = registry.get(("10.0.0.1", 7778))
        assert server is not None
        assert server.numplayers == 0  # default value, field was skipped


class TestExpiry:
    """Server expiry through the registry timeout mechanism."""

    def test_server_expires_after_timeout(self) -> None:
        registry = ServerRegistry(timeout=0.01)
        handler = HeartbeatHandler(registry)
        handler.handle(_make_heartbeat_data(), "10.0.0.1")
        time.sleep(0.02)
        expired = registry.purge_expired()
        assert ("10.0.0.1", 7778) in expired
        assert registry.get(("10.0.0.1", 7778)) is None

    def test_heartbeat_resets_expiry(self) -> None:
        registry = ServerRegistry(timeout=0.05)
        handler = HeartbeatHandler(registry)
        handler.handle(_make_heartbeat_data(), "10.0.0.1")
        time.sleep(0.03)
        handler.handle(_make_heartbeat_data(), "10.0.0.1")
        time.sleep(0.03)
        expired = registry.purge_expired()
        assert ("10.0.0.1", 7778) not in expired
