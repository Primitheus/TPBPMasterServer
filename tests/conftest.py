"""Shared test fixtures for Treasure Planet master server tests."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.models.game_server import GameServer, ServerRegistry
from src.protocol.gamespy import GameSpyPacket, PacketType


# ---------------------------------------------------------------------------
# Sample packet fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def heartbeat_raw() -> bytes:
    """Raw heartbeat packet bytes as sent by a game host."""
    return (
        b"heartbeat\\6500\\gamename\\tpbp\\hostname\\TestServer"
        b"\\numplayers\\2\\maxplayers\\8\\mapname\\Map01"
        b"\\gametype\\Skirmish\\hostport\\6500\\end\\"
    )


@pytest.fixture
def heartbeat_packet() -> GameSpyPacket:
    """Pre-parsed heartbeat packet."""
    return GameSpyPacket(
        fields={
            "gamename": "tpbp",
            "hostname": "TestServer",
            "numplayers": "2",
            "maxplayers": "8",
            "mapname": "Map01",
            "gametype": "Skirmish",
            "hostport": "6500",
        },
        packet_type=PacketType.HEARTBEAT,
        raw_prefix="6500",
    )


@pytest.fixture
def validate_raw() -> bytes:
    """Raw validate response packet bytes."""
    return b"\\validate\\abc123\\end\\"


@pytest.fixture
def validate_packet() -> GameSpyPacket:
    """Pre-parsed validate packet."""
    return GameSpyPacket(
        fields={"validate": "abc123"},
        packet_type=PacketType.VALIDATE,
    )


@pytest.fixture
def secure_raw() -> bytes:
    """Raw secure challenge packet bytes."""
    return b"\\secure\\ABCDEF\\end\\"


@pytest.fixture
def secure_packet() -> GameSpyPacket:
    """Pre-parsed secure challenge packet."""
    return GameSpyPacket(
        fields={"secure": "ABCDEF"},
        packet_type=PacketType.SECURE,
    )


@pytest.fixture
def query_raw() -> bytes:
    """Raw server list query packet bytes."""
    return b"\\query\\tpbp\\end\\"


@pytest.fixture
def query_packet() -> GameSpyPacket:
    """Pre-parsed server list query packet."""
    return GameSpyPacket(
        fields={"query": "tpbp"},
        packet_type=PacketType.QUERY,
    )


# ---------------------------------------------------------------------------
# Game server fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_server() -> GameServer:
    """A single game server instance for unit tests."""
    return GameServer(
        ip="192.168.1.10",
        port=6500,
        hostname="TestServer",
        gametype="Skirmish",
        mapname="Map01",
        numplayers=2,
        maxplayers=8,
        hostport=6500,
    )


@pytest.fixture
def sample_server_b() -> GameServer:
    """A second game server instance for multi-server tests."""
    return GameServer(
        ip="192.168.1.20",
        port=6500,
        hostname="AnotherServer",
        gametype="Campaign",
        mapname="Map02",
        numplayers=4,
        maxplayers=6,
        hostport=6500,
    )


# ---------------------------------------------------------------------------
# Registry fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def empty_registry() -> ServerRegistry:
    """An empty server registry with default timeout."""
    return ServerRegistry(timeout=60.0)


@pytest.fixture
def populated_registry(sample_server: GameServer, sample_server_b: GameServer) -> ServerRegistry:
    """A server registry pre-populated with two game servers."""
    registry = ServerRegistry(timeout=60.0)
    registry.register(sample_server)
    registry.register(sample_server_b)
    return registry


# ---------------------------------------------------------------------------
# Mock transport fixture
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_transport() -> MagicMock:
    """Mock asyncio.Transport with common methods stubbed."""
    transport = MagicMock(spec=asyncio.Transport)
    transport.get_extra_info.return_value = ("127.0.0.1", 9999)
    transport.is_closing.return_value = False
    transport.write = MagicMock()
    transport.close = MagicMock()
    return transport
