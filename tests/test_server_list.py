"""Unit tests for ServerListHandler."""

import pytest

from src.handlers.server_list import ServerListHandler, _RESPONSE_FIELDS
from src.models.game_server import GameServer, ServerRegistry


@pytest.fixture
def registry() -> ServerRegistry:
    return ServerRegistry(timeout=60.0)


@pytest.fixture
def handler(registry: ServerRegistry) -> ServerListHandler:
    return ServerListHandler(registry)


def _make_server(**overrides: object) -> GameServer:
    """Build a GameServer with sensible defaults."""
    defaults: dict[str, object] = {
        "ip": "192.168.1.1",
        "port": 7778,
        "hostname": "Test Server",
        "gametype": "tpbp",
        "mapname": "map01",
        "numplayers": 2,
        "maxplayers": 8,
        "hostport": 7777,
        "gamemode": "open",
        "comp_class": "A",
        "friends_only": 0,
        "fleet_size": 4,
        "vic_pts": 100,
        "host_version": "1.0.0",
        "host_code": "ABC",
        "ip_address": "192.168.1.1",
        "ip_port": 7778,
    }
    defaults.update(overrides)
    return GameServer(**defaults)


class TestServerListHandler:
    """Tests for ServerListHandler.handle()."""

    def test_return_type_is_bytes(self, handler: ServerListHandler, registry: ServerRegistry) -> None:
        result = handler.handle({"gamename": "tpbp"})
        assert isinstance(result, bytes)

        registry.register(_make_server())
        result = handler.handle({"gamename": "tpbp"})
        assert isinstance(result, bytes)

    def test_empty_list_returns_empty_bytes(self, handler: ServerListHandler) -> None:
        result = handler.handle({"gamename": "tpbp"})
        assert result == b""

    def test_single_server_query_response_format(
        self, handler: ServerListHandler, registry: ServerRegistry
    ) -> None:
        registry.register(_make_server())
        result = handler.handle({"gamename": "tpbp"})
        text = result.decode("ascii")

        # Must start with \ip\ and end with \end\
        assert text.startswith("\\ip\\")
        assert text.endswith("\\end\\")

        # ip field should contain ip:port
        assert "\\ip\\192.168.1.1:7778" in text

    def test_gamename_filtering(
        self, handler: ServerListHandler, registry: ServerRegistry
    ) -> None:
        registry.register(_make_server(hostname="TPBP Server", gametype="tpbp"))
        registry.register(
            _make_server(ip="10.0.0.1", hostname="Other Server", gametype="othergame")
        )

        result = handler.handle({"gamename": "tpbp"})
        text = result.decode("ascii")

        assert "TPBP Server" in text
        assert "Other Server" not in text

    def test_gamename_filtering_no_match(
        self, handler: ServerListHandler, registry: ServerRegistry
    ) -> None:
        registry.register(_make_server(gametype="tpbp"))
        result = handler.handle({"gamename": "nonexistent"})
        assert result == b""

    def test_multiple_servers(
        self, handler: ServerListHandler, registry: ServerRegistry
    ) -> None:
        registry.register(_make_server(ip="10.0.0.1", hostname="Server A"))
        registry.register(_make_server(ip="10.0.0.2", hostname="Server B"))
        registry.register(_make_server(ip="10.0.0.3", hostname="Server C"))

        result = handler.handle({"gamename": "tpbp"})
        text = result.decode("ascii")

        assert "Server A" in text
        assert "Server B" in text
        assert "Server C" in text

        # Each server should have its own \end\
        assert text.count("\\end\\") == 3

    def test_all_response_fields_present(
        self, handler: ServerListHandler, registry: ServerRegistry
    ) -> None:
        registry.register(_make_server())
        result = handler.handle({"gamename": "tpbp"})
        text = result.decode("ascii")

        # Every protocol key from _RESPONSE_FIELDS must appear
        for _attr, key in _RESPONSE_FIELDS:
            assert f"\\{key}\\" in text, f"Missing response field: {key}"

    def test_no_gamename_returns_all(
        self, handler: ServerListHandler, registry: ServerRegistry
    ) -> None:
        registry.register(_make_server(ip="10.0.0.1", gametype="tpbp"))
        registry.register(_make_server(ip="10.0.0.2", gametype="other"))

        result = handler.handle({})
        text = result.decode("ascii")

        assert text.count("\\end\\") == 2
