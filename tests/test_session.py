"""Unit tests for SessionHandler."""

import time

import pytest

from src.handlers.session import SessionHandler
from src.models.game_server import GameServer, ServerRegistry
from src.models.lobby import LobbyState


@pytest.fixture
def registry() -> ServerRegistry:
    return ServerRegistry(timeout=60.0)


@pytest.fixture
def handler(registry: ServerRegistry) -> SessionHandler:
    return SessionHandler(registry)


def _make_server(ip: str = "10.0.0.1", port: int = 7778, **overrides) -> GameServer:
    """Build a GameServer with sensible defaults."""
    defaults = dict(
        ip=ip,
        port=port,
        hostname="Test Server",
        gametype="tpbp",
        mapname="map01",
        numplayers=2,
        maxplayers=8,
        hostport=7777,
        password=False,
        gamemode="open",
    )
    defaults.update(overrides)
    return GameServer(**defaults)


def _register(registry: ServerRegistry, server: GameServer) -> GameServer:
    """Register a server in the registry and return it."""
    registry.register(server)
    return server


class TestCreateSession:
    """create_session creates a lobby for a registered server."""

    def test_creates_lobby(self, handler: SessionHandler) -> None:
        server = _make_server()
        lobby = handler.create_session(server)
        assert lobby is not None
        assert lobby.hostname == "Test Server"
        assert lobby.state == LobbyState.WAITING

    def test_lobby_stored_by_key(self, handler: SessionHandler) -> None:
        server = _make_server()
        handler.create_session(server)
        assert handler.lobbies.get(("10.0.0.1", 7778)) is not None

    def test_lobby_fields_match_server(self, handler: SessionHandler) -> None:
        server = _make_server(gametype="ctf", mapname="arena", numplayers=3, maxplayers=16)
        lobby = handler.create_session(server)
        assert lobby.gametype == "ctf"
        assert lobby.mapname == "arena"
        assert lobby.numplayers == 3
        assert lobby.maxplayers == 16


class TestUpdateSession:
    """update_session refreshes lobby fields from the server."""

    def test_updates_existing_lobby(self, handler: SessionHandler) -> None:
        server = _make_server()
        handler.create_session(server)
        server.numplayers = 5
        lobby = handler.update_session(server)
        assert lobby is not None
        assert lobby.numplayers == 5

    def test_creates_lobby_if_missing(self, handler: SessionHandler) -> None:
        server = _make_server()
        lobby = handler.update_session(server)
        assert lobby is not None
        assert lobby.hostname == "Test Server"

    def test_gamemode_init_sets_in_progress(self, handler: SessionHandler) -> None:
        server = _make_server()
        handler.create_session(server)
        server.gamemode = "init"
        lobby = handler.update_session(server)
        assert lobby is not None
        assert lobby.state == LobbyState.IN_PROGRESS

    def test_non_init_gamemode_stays_waiting(self, handler: SessionHandler) -> None:
        server = _make_server()
        handler.create_session(server)
        server.gamemode = "open"
        lobby = handler.update_session(server)
        assert lobby is not None
        assert lobby.state == LobbyState.WAITING

    def test_closed_lobby_stays_closed(self, handler: SessionHandler) -> None:
        server = _make_server()
        lobby = handler.create_session(server)
        lobby.close()
        server.gamemode = "open"
        updated = handler.update_session(server)
        assert updated is not None
        assert updated.state == LobbyState.CLOSED


class TestRemoveSession:
    """remove_session removes a lobby and marks it closed."""

    def test_removes_existing_session(self, handler: SessionHandler) -> None:
        server = _make_server()
        handler.create_session(server)
        assert handler.remove_session(("10.0.0.1", 7778)) is True
        assert handler.lobbies.get(("10.0.0.1", 7778)) is None

    def test_returns_false_for_missing(self, handler: SessionHandler) -> None:
        assert handler.remove_session(("10.0.0.1", 9999)) is False


class TestPurgeExpired:
    """purge_expired removes lobbies whose servers are no longer active."""

    def test_purges_expired_servers(self) -> None:
        registry = ServerRegistry(timeout=0.01)
        handler = SessionHandler(registry)
        server = _make_server()
        registry.register(server)
        handler.create_session(server)
        time.sleep(0.02)
        expired = handler.purge_expired()
        assert ("10.0.0.1", 7778) in expired
        assert handler.lobbies.get(("10.0.0.1", 7778)) is None

    def test_keeps_active_servers(self, handler: SessionHandler, registry: ServerRegistry) -> None:
        server = _make_server()
        registry.register(server)
        handler.create_session(server)
        expired = handler.purge_expired()
        assert len(expired) == 0
        assert handler.lobbies.get(("10.0.0.1", 7778)) is not None


class TestGetConnectionInfo:
    """get_connection_info returns IP and port for P2P joining."""

    def test_returns_connection_info(self, handler: SessionHandler, registry: ServerRegistry) -> None:
        server = _make_server(hostport=7777)
        registry.register(server)
        handler.create_session(server)
        info = handler.get_connection_info(("10.0.0.1", 7778))
        assert info is not None
        assert info["ip"] == "10.0.0.1"
        assert info["port"] == "7777"

    def test_uses_query_port_when_no_hostport(self, handler: SessionHandler, registry: ServerRegistry) -> None:
        server = _make_server(hostport=0)
        registry.register(server)
        handler.create_session(server)
        info = handler.get_connection_info(("10.0.0.1", 7778))
        assert info is not None
        assert info["port"] == "7778"

    def test_returns_none_for_missing_server(self, handler: SessionHandler) -> None:
        assert handler.get_connection_info(("10.0.0.1", 9999)) is None

    def test_returns_none_for_closed_lobby(self, handler: SessionHandler, registry: ServerRegistry) -> None:
        server = _make_server()
        registry.register(server)
        lobby = handler.create_session(server)
        lobby.close()
        assert handler.get_connection_info(("10.0.0.1", 7778)) is None


class TestDuplicateReRegistration:
    """Re-creating a session for the same key overwrites the old lobby."""

    def test_overwrites_existing_lobby(self, handler: SessionHandler) -> None:
        server = _make_server(hostname="First")
        handler.create_session(server)
        server2 = _make_server(hostname="Second")
        handler.create_session(server2)
        lobby = handler.lobbies.get(("10.0.0.1", 7778))
        assert lobby is not None
        assert lobby.hostname == "Second"


class TestLobbyStateTransitions:
    """Lobby state transitions through the session lifecycle."""

    def test_waiting_to_in_progress(self, handler: SessionHandler) -> None:
        server = _make_server()
        handler.create_session(server)
        server.gamemode = "init"
        lobby = handler.update_session(server)
        assert lobby is not None
        assert lobby.state == LobbyState.IN_PROGRESS

    def test_in_progress_back_to_waiting(self, handler: SessionHandler) -> None:
        server = _make_server()
        handler.create_session(server)
        server.gamemode = "init"
        handler.update_session(server)
        server.gamemode = "open"
        lobby = handler.update_session(server)
        assert lobby is not None
        assert lobby.state == LobbyState.WAITING

    def test_closed_lobby_not_reopened_by_open_gamemode(self, handler: SessionHandler) -> None:
        server = _make_server()
        lobby = handler.create_session(server)
        lobby.close()
        assert lobby.state == LobbyState.CLOSED
        server.gamemode = "open"
        handler.update_session(server)
        assert lobby.state == LobbyState.CLOSED

    def test_get_active_sessions_excludes_closed(self, handler: SessionHandler, registry: ServerRegistry) -> None:
        s1 = _make_server(ip="10.0.0.1")
        s2 = _make_server(ip="10.0.0.2")
        registry.register(s1)
        registry.register(s2)
        handler.create_session(s1)
        lobby2 = handler.create_session(s2)
        lobby2.close()
        active = handler.get_active_sessions()
        assert len(active) == 1
        assert active[0].server_ip == "10.0.0.1"
