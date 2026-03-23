"""Integration tests simulating full TCP flows through the master server protocol.

Tests cover end-to-end scenarios including handshake, host registration,
server list queries, disconnect cleanup, multiple hosts, malformed packets,
unauthenticated messages, and stale server expiry.
"""

from __future__ import annotations

import asyncio
import time
from unittest.mock import MagicMock

import pytest

from src.config import Config
from src.handlers.heartbeat import HeartbeatHandler
from src.handlers.server_list import ServerListHandler
from src.handlers.session import SessionHandler
from src.models.game_server import ServerRegistry
from src.protocol.constants import CHALLENGE_KEY
from src.server import ConnectionState, MasterServerProtocol


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_transport(ip: str = "127.0.0.1", port: int = 9999) -> MagicMock:
    """Create a mock asyncio.Transport with the given peername."""
    transport = MagicMock(spec=asyncio.Transport)
    transport.get_extra_info.return_value = (ip, port)
    transport.is_closing.return_value = False
    return transport


def _make_protocol(
    registry: ServerRegistry | None = None,
    config: Config | None = None,
) -> MasterServerProtocol:
    """Build a fully wired MasterServerProtocol with real handlers."""
    if registry is None:
        registry = ServerRegistry(timeout=60.0)
    if config is None:
        config = Config()
    heartbeat_handler = HeartbeatHandler(registry)
    server_list_handler = ServerListHandler(registry)
    session_handler = SessionHandler(registry)
    return MasterServerProtocol(
        registry=registry,
        heartbeat_handler=heartbeat_handler,
        server_list_handler=server_list_handler,
        session_handler=session_handler,
        config=config,
    )


def _connect(protocol: MasterServerProtocol, ip: str = "127.0.0.1", port: int = 9999) -> MagicMock:
    """Simulate a TCP connection and return the mock transport."""
    transport = _make_transport(ip, port)
    protocol.connection_made(transport)
    return transport


def _authenticate(protocol: MasterServerProtocol) -> None:
    """Send a validate packet to complete the handshake."""
    protocol.data_received(b"\\validate\\response123\\end\\")


def _heartbeat(
    protocol: MasterServerProtocol,
    query_port: int = 6500,
    hostname: str = "TestServer",
    **overrides: str,
) -> None:
    """Send a heartbeat packet with sensible defaults."""
    fields = {
        "gamename": "tpbp",
        "GameName": hostname,
        "gamemode": "open",
        "NumPlayers": "2",
        "MaxPlayers": "8",
        "Senario": "Procyon",
        "Port": str(query_port),
        "ip_address": "192.168.1.10",
        "ip_port": str(query_port),
    }
    fields.update(overrides)
    body = "\\".join(f"{k}\\{v}" for k, v in fields.items())
    raw = f"heartbeat\\{query_port}\\{body}\\end\\".encode("ascii")
    protocol.data_received(raw)


def _query(protocol: MasterServerProtocol, gamename: str = "tpbp") -> None:
    """Send a server list query packet."""
    protocol.data_received(f"\\query\\0\\gamename\\{gamename}\\end\\".encode("ascii"))


def _written_bytes(transport: MagicMock) -> bytes:
    """Concatenate all bytes passed to transport.write()."""
    return b"".join(call.args[0] for call in transport.write.call_args_list)


# ---------------------------------------------------------------------------
# Test: Connect + Handshake
# ---------------------------------------------------------------------------


class TestConnectHandshake:
    """Full connect → secure challenge → validate → authenticated flow."""

    def test_challenge_sent_on_connect(self) -> None:
        protocol = _make_protocol()
        transport = _connect(protocol)

        written = _written_bytes(transport)
        assert b"\\secure\\" in written
        assert CHALLENGE_KEY.encode("ascii") in written

    def test_state_awaiting_validate_after_connect(self) -> None:
        protocol = _make_protocol()
        _connect(protocol)

        assert protocol.ctx.state == ConnectionState.AWAITING_VALIDATE

    def test_state_authenticated_after_validate(self) -> None:
        protocol = _make_protocol()
        _connect(protocol)
        _authenticate(protocol)

        assert protocol.ctx.state == ConnectionState.AUTHENTICATED

    def test_any_validate_value_accepted(self) -> None:
        protocol = _make_protocol()
        _connect(protocol)
        protocol.data_received(b"\\validate\\anything\\end\\")

        assert protocol.ctx.state == ConnectionState.AUTHENTICATED


# ---------------------------------------------------------------------------
# Test: Host Registration + Query
# ---------------------------------------------------------------------------


class TestHostRegistrationAndQuery:
    """Register a host via heartbeat, then query the server list."""

    def test_heartbeat_registers_server(self) -> None:
        registry = ServerRegistry(timeout=60.0)
        protocol = _make_protocol(registry=registry)
        _connect(protocol, ip="10.0.0.1")
        _authenticate(protocol)
        _heartbeat(protocol, query_port=6500, hostname="MyGame")

        servers = registry.get_active_servers()
        assert len(servers) == 1
        assert servers[0].hostname == "MyGame"

    def test_query_returns_registered_server(self) -> None:
        registry = ServerRegistry(timeout=60.0)

        # Host registers
        host = _make_protocol(registry=registry)
        _connect(host, ip="10.0.0.1", port=5000)
        _authenticate(host)
        _heartbeat(host, query_port=6500, hostname="HostGame")

        # Browser queries
        browser = _make_protocol(registry=registry)
        browser_transport = _connect(browser, ip="10.0.0.2", port=5001)
        _authenticate(browser)
        _query(browser)

        written = _written_bytes(browser_transport)
        assert b"HostGame" in written
        assert b"\\ip\\" in written

    def test_heartbeat_update_preserves_server(self) -> None:
        registry = ServerRegistry(timeout=60.0)
        protocol = _make_protocol(registry=registry)
        _connect(protocol, ip="10.0.0.1")
        _authenticate(protocol)
        _heartbeat(protocol, query_port=6500, hostname="First")
        _heartbeat(protocol, query_port=6500, hostname="Updated")

        servers = registry.get_active_servers()
        assert len(servers) == 1
        assert servers[0].hostname == "Updated"

    def test_query_with_no_servers_returns_nothing(self) -> None:
        registry = ServerRegistry(timeout=60.0)
        browser = _make_protocol(registry=registry)
        browser_transport = _connect(browser, ip="10.0.0.2")
        _authenticate(browser)
        _query(browser)

        # Only the challenge packet should have been written
        assert browser_transport.write.call_count == 1


# ---------------------------------------------------------------------------
# Test: Disconnect Cleanup
# ---------------------------------------------------------------------------


class TestDisconnectCleanup:
    """Server deregistration on TCP disconnect."""

    def test_disconnect_removes_server(self) -> None:
        registry = ServerRegistry(timeout=60.0)
        protocol = _make_protocol(registry=registry)
        _connect(protocol, ip="10.0.0.1")
        _authenticate(protocol)
        _heartbeat(protocol, query_port=6500)

        assert len(registry.get_active_servers()) == 1

        protocol.connection_lost(None)

        assert len(registry.get_active_servers()) == 0

    def test_disconnect_without_heartbeat_is_safe(self) -> None:
        protocol = _make_protocol()
        _connect(protocol)
        _authenticate(protocol)
        # No heartbeat sent — disconnect should not raise
        protocol.connection_lost(None)

        assert protocol.ctx.state == ConnectionState.CLOSED

    def test_state_closed_after_disconnect(self) -> None:
        protocol = _make_protocol()
        _connect(protocol)
        protocol.connection_lost(None)

        assert protocol.ctx.state == ConnectionState.CLOSED


# ---------------------------------------------------------------------------
# Test: Multiple Hosts
# ---------------------------------------------------------------------------


class TestMultipleHosts:
    """Multiple simultaneous game hosts."""

    def test_two_hosts_both_visible(self) -> None:
        registry = ServerRegistry(timeout=60.0)

        host_a = _make_protocol(registry=registry)
        _connect(host_a, ip="10.0.0.1", port=5000)
        _authenticate(host_a)
        _heartbeat(host_a, query_port=6500, hostname="Alpha")

        host_b = _make_protocol(registry=registry)
        _connect(host_b, ip="10.0.0.2", port=5001)
        _authenticate(host_b)
        _heartbeat(host_b, query_port=6500, hostname="Beta")

        servers = registry.get_active_servers()
        assert len(servers) == 2
        names = {s.hostname for s in servers}
        assert names == {"Alpha", "Beta"}

    def test_disconnect_one_host_leaves_other(self) -> None:
        registry = ServerRegistry(timeout=60.0)

        host_a = _make_protocol(registry=registry)
        _connect(host_a, ip="10.0.0.1", port=5000)
        _authenticate(host_a)
        _heartbeat(host_a, query_port=6500, hostname="Alpha")

        host_b = _make_protocol(registry=registry)
        _connect(host_b, ip="10.0.0.2", port=5001)
        _authenticate(host_b)
        _heartbeat(host_b, query_port=6500, hostname="Beta")

        host_a.connection_lost(None)

        servers = registry.get_active_servers()
        assert len(servers) == 1
        assert servers[0].hostname == "Beta"

    def test_query_returns_all_hosts(self) -> None:
        registry = ServerRegistry(timeout=60.0)

        for i in range(3):
            host = _make_protocol(registry=registry)
            _connect(host, ip=f"10.0.0.{i + 1}", port=5000 + i)
            _authenticate(host)
            _heartbeat(host, query_port=6500, hostname=f"Host{i}")

        browser = _make_protocol(registry=registry)
        bt = _connect(browser, ip="10.0.0.100")
        _authenticate(browser)
        _query(browser)

        written = _written_bytes(bt)
        for i in range(3):
            assert f"Host{i}".encode("ascii") in written


# ---------------------------------------------------------------------------
# Test: Malformed Packets
# ---------------------------------------------------------------------------


class TestMalformedPackets:
    """Handling of invalid or malformed packet data."""

    def test_garbage_data_does_not_crash(self) -> None:
        protocol = _make_protocol()
        _connect(protocol)
        _authenticate(protocol)
        protocol.data_received(b"\x00\xff\xfe garbage data")
        # Should not raise — protocol continues operating

    def test_multiple_packets_in_single_chunk(self) -> None:
        """Two packets concatenated in a single TCP segment."""
        registry = ServerRegistry(timeout=60.0)
        protocol = _make_protocol(registry=registry)
        _connect(protocol, ip="10.0.0.1")
        # Validate + heartbeat in one data_received call
        combined = (
            b"\\validate\\resp\\end\\"
            b"heartbeat\\6500\\gamename\\tpbp\\GameName\\Combo"
            b"\\gamemode\\open\\NumPlayers\\1\\MaxPlayers\\4"
            b"\\Senario\\Map01\\Port\\6500\\ip_address\\10.0.0.1"
            b"\\ip_port\\6500\\end\\"
        )
        protocol.data_received(combined)
        assert protocol.ctx.state == ConnectionState.AUTHENTICATED
        assert len(registry.get_active_servers()) == 1

    def test_empty_data_does_not_crash(self) -> None:
        protocol = _make_protocol()
        _connect(protocol)
        protocol.data_received(b"")
        # Should be a no-op

    def test_buffer_overflow_closes_connection(self) -> None:
        config = Config()
        config.max_packet_size = 64
        protocol = _make_protocol(config=config)
        transport = _connect(protocol)

        # Send data exceeding 4x max_packet_size
        protocol.data_received(b"x" * (64 * 4 + 1))
        transport.close.assert_called()


# ---------------------------------------------------------------------------
# Test: Unauthenticated Messages
# ---------------------------------------------------------------------------


class TestUnauthenticatedMessages:
    """Packets sent before completing the handshake."""

    def test_heartbeat_before_validate_closes_connection(self) -> None:
        protocol = _make_protocol()
        transport = _connect(protocol)

        # Send a heartbeat without validating first
        _heartbeat(protocol, query_port=6500)

        # Should close because a non-validate packet was received
        transport.close.assert_called()

    def test_query_before_validate_closes_connection(self) -> None:
        protocol = _make_protocol()
        transport = _connect(protocol)

        _query(protocol)

        transport.close.assert_called()

    def test_non_validate_packet_rejected(self) -> None:
        registry = ServerRegistry(timeout=60.0)
        protocol = _make_protocol(registry=registry)
        transport = _connect(protocol)

        # Send a secure packet instead of validate
        protocol.data_received(b"\\secure\\fakekey\\end\\")

        transport.close.assert_called()
        assert len(registry.get_active_servers()) == 0


# ---------------------------------------------------------------------------
# Test: Stale Server Expiry
# ---------------------------------------------------------------------------


class TestStaleServerExpiry:
    """Server removal after heartbeat timeout."""

    def test_expired_server_purged(self) -> None:
        registry = ServerRegistry(timeout=0.1)
        protocol = _make_protocol(registry=registry)
        _connect(protocol, ip="10.0.0.1")
        _authenticate(protocol)
        _heartbeat(protocol, query_port=6500, hostname="Ephemeral")

        assert len(registry.get_active_servers()) == 1

        # Wait for expiry
        time.sleep(0.15)
        expired = registry.purge_expired()

        assert len(expired) > 0
        assert len(registry.get_active_servers()) == 0

    def test_heartbeat_refresh_prevents_expiry(self) -> None:
        registry = ServerRegistry(timeout=0.2)
        protocol = _make_protocol(registry=registry)
        _connect(protocol, ip="10.0.0.1")
        _authenticate(protocol)
        _heartbeat(protocol, query_port=6500, hostname="Persistent")

        time.sleep(0.1)
        # Refresh via second heartbeat
        _heartbeat(protocol, query_port=6500, hostname="Persistent")

        time.sleep(0.1)
        registry.purge_expired()

        # Should still be alive because the second heartbeat refreshed it
        assert len(registry.get_active_servers()) == 1

    def test_only_stale_servers_purged(self) -> None:
        registry = ServerRegistry(timeout=0.1)

        # Host A registers
        host_a = _make_protocol(registry=registry)
        _connect(host_a, ip="10.0.0.1", port=5000)
        _authenticate(host_a)
        _heartbeat(host_a, query_port=6500, hostname="Stale")

        time.sleep(0.15)

        # Host B registers (fresh)
        host_b = _make_protocol(registry=registry)
        _connect(host_b, ip="10.0.0.2", port=5001)
        _authenticate(host_b)
        _heartbeat(host_b, query_port=6500, hostname="Fresh")

        registry.purge_expired()

        servers = registry.get_active_servers()
        assert len(servers) == 1
        assert servers[0].hostname == "Fresh"
