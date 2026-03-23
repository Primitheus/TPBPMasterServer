"""TCP server core for Treasure Planet: Battle at Procyon master server.

Implements the asyncio-based TCP server with:
- Challenge/response handshake enforcement (\\secure\\/\\validate\\)
- Packet routing to heartbeat, server list, and session handlers
- Per-connection state tracking
- Periodic stale server purging
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from enum import Enum

from src.config import Config
from src.handlers.heartbeat import HeartbeatHandler
from src.handlers.server_list import ServerListHandler
from src.handlers.session import SessionHandler
from src.models.game_server import ServerRegistry
from src.protocol.constants import CHALLENGE_KEY, ENCODING
from src.protocol.gamespy import (
    GameSpyPacket,
    PacketError,
    PacketType,
    build_packet,
    parse_stream,
)

logger = logging.getLogger(__name__)


class ConnectionState(Enum):
    """State machine for a TCP connection."""

    AWAITING_VALIDATE = "awaiting_validate"
    AUTHENTICATED = "authenticated"
    CLOSED = "closed"


@dataclass
class ConnectionContext:
    """Per-connection state tracked by the protocol handler.

    Attributes:
        client_ip: Remote IP address.
        client_port: Remote port number.
        state: Current handshake/connection state.
        query_port: Query port from the most recent heartbeat (if any).
        buffer: Accumulated TCP stream bytes awaiting a complete packet.
    """

    client_ip: str = ""
    client_port: int = 0
    state: ConnectionState = ConnectionState.AWAITING_VALIDATE
    query_port: int | None = None
    buffer: bytes = b""


class MasterServerProtocol(asyncio.Protocol):
    """asyncio.Protocol implementation for the GameSpy-compatible master server.

    Handles a single TCP connection lifecycle:
    1. On connect: send \\secure\\<challenge_key>\\ challenge
    2. Await \\validate\\ response from client
    3. Route subsequent packets to appropriate handlers
    4. On disconnect: deregister any hosted server
    """

    def __init__(
        self,
        registry: ServerRegistry,
        heartbeat_handler: HeartbeatHandler,
        server_list_handler: ServerListHandler,
        session_handler: SessionHandler,
        config: Config,
    ) -> None:
        self.registry = registry
        self.heartbeat_handler = heartbeat_handler
        self.server_list_handler = server_list_handler
        self.session_handler = session_handler
        self.config = config
        self.transport: asyncio.Transport | None = None
        self.ctx = ConnectionContext()

    def connection_made(self, transport: asyncio.Transport) -> None:
        """Called when a new TCP connection is established."""
        self.transport = transport
        peername = transport.get_extra_info("peername")
        if peername:
            self.ctx.client_ip = peername[0]
            self.ctx.client_port = peername[1]

        logger.info(
            "Connection from %s:%d", self.ctx.client_ip, self.ctx.client_port
        )

        # Send challenge handshake
        challenge = build_packet({"secure": CHALLENGE_KEY})
        transport.write(challenge)

    def data_received(self, data: bytes) -> None:
        """Called when data is received on the TCP connection."""
        self.ctx.buffer += data

        # Guard against oversized buffers
        if len(self.ctx.buffer) > self.config.max_packet_size * 4:
            logger.warning(
                "Buffer overflow from %s:%d, closing",
                self.ctx.client_ip,
                self.ctx.client_port,
            )
            self._close()
            return

        packets = parse_stream(self.ctx.buffer)
        if not packets:
            return

        # Clear buffer after successful parse; incomplete trailing data
        # is dropped (parse_stream only returns complete packets)
        terminator = b"\\end\\"
        last_end = self.ctx.buffer.rfind(terminator)
        if last_end >= 0:
            self.ctx.buffer = self.ctx.buffer[last_end + len(terminator):]
        # If no terminator found, keep accumulating

        for packet in packets:
            self._handle_packet(packet)

    def connection_lost(self, exc: Exception | None) -> None:
        """Called when the TCP connection is closed."""
        logger.info(
            "Disconnected %s:%d", self.ctx.client_ip, self.ctx.client_port
        )

        # Deregister any server hosted on this connection
        if self.ctx.query_port is not None:
            self.heartbeat_handler.handle_disconnect(
                self.ctx.client_ip, self.ctx.query_port
            )
            self.session_handler.remove_session(
                (self.ctx.client_ip, self.ctx.query_port)
            )

        self.ctx.state = ConnectionState.CLOSED
        self.transport = None

    def _handle_packet(self, packet: GameSpyPacket) -> None:
        """Route a parsed packet based on connection state and packet type."""
        if self.ctx.state == ConnectionState.AWAITING_VALIDATE:
            self._handle_validate(packet)
            return

        if self.ctx.state != ConnectionState.AUTHENTICATED:
            return

        try:
            if packet.packet_type == PacketType.HEARTBEAT:
                self._handle_heartbeat(packet)
            elif packet.packet_type == PacketType.QUERY:
                self._handle_query(packet)
            else:
                logger.debug(
                    "Unhandled packet type %s from %s:%d",
                    packet.packet_type.value,
                    self.ctx.client_ip,
                    self.ctx.client_port,
                )
        except Exception:
            logger.exception(
                "Error handling packet from %s:%d",
                self.ctx.client_ip,
                self.ctx.client_port,
            )

    def _handle_validate(self, packet: GameSpyPacket) -> None:
        """Process the \\validate\\ handshake response."""
        if packet.packet_type != PacketType.VALIDATE:
            logger.warning(
                "Expected validate from %s:%d, got %s",
                self.ctx.client_ip,
                self.ctx.client_port,
                packet.packet_type.value,
            )
            self._close()
            return

        # Accept any validate response (per protocol.md recommendation)
        self.ctx.state = ConnectionState.AUTHENTICATED
        logger.info(
            "Client authenticated: %s:%d",
            self.ctx.client_ip,
            self.ctx.client_port,
        )

    def _handle_heartbeat(self, packet: GameSpyPacket) -> None:
        """Process a heartbeat packet from a game host."""
        # Build data dict including the heartbeat port prefix
        data: dict[str, str] = dict(packet.fields)
        if packet.raw_prefix is not None:
            data["heartbeat"] = packet.raw_prefix

        self.heartbeat_handler.handle(data, self.ctx.client_ip)

        # Track query port for disconnect cleanup
        if packet.raw_prefix is not None:
            try:
                self.ctx.query_port = int(packet.raw_prefix)
            except (ValueError, TypeError):
                pass

        # Update session
        if self.ctx.query_port is not None:
            key = (self.ctx.client_ip, self.ctx.query_port)
            server = self.registry.get(key)
            if server is not None:
                self.session_handler.update_session(server)

    def _handle_query(self, packet: GameSpyPacket) -> None:
        """Process a server list query from a browsing client."""
        response = self.server_list_handler.handle(packet.fields)
        if response and self.transport is not None:
            self.transport.write(response)

    def _close(self) -> None:
        """Close the transport."""
        if self.transport is not None:
            self.transport.close()


class MasterServer:
    """High-level master server managing the asyncio event loop and background tasks.

    Coordinates:
    - TCP server listening on the configured port
    - Periodic stale server purging
    - Graceful shutdown
    """

    def __init__(self, config: Config | None = None) -> None:
        self.config = config or Config()
        self.registry = ServerRegistry(timeout=self.config.heartbeat_timeout)
        self.heartbeat_handler = HeartbeatHandler(self.registry)
        self.server_list_handler = ServerListHandler(self.registry)
        self.session_handler = SessionHandler(self.registry)
        self._server: asyncio.AbstractServer | None = None
        self._purge_task: asyncio.Task[None] | None = None

    def _protocol_factory(self) -> MasterServerProtocol:
        """Create a new protocol instance for each incoming connection."""
        return MasterServerProtocol(
            registry=self.registry,
            heartbeat_handler=self.heartbeat_handler,
            server_list_handler=self.server_list_handler,
            session_handler=self.session_handler,
            config=self.config,
        )

    async def start(self) -> None:
        """Start the TCP server and background tasks."""
        loop = asyncio.get_running_loop()
        self._server = await loop.create_server(
            self._protocol_factory,
            host=self.config.bind_host,
            port=self.config.bind_port,
        )
        self._purge_task = asyncio.create_task(self._purge_stale_servers())

        logger.info(
            "Master server listening on %s:%d",
            self.config.bind_host,
            self.config.bind_port,
        )

    async def stop(self) -> None:
        """Gracefully shut down the server and cancel background tasks."""
        if self._purge_task is not None:
            self._purge_task.cancel()
            try:
                await self._purge_task
            except asyncio.CancelledError:
                pass
            self._purge_task = None

        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

        logger.info("Master server stopped")

    async def _purge_stale_servers(self) -> None:
        """Periodically remove servers that have exceeded heartbeat timeout."""
        while True:
            await asyncio.sleep(self.config.stale_check_interval)
            expired = self.registry.purge_expired()
            if expired:
                for key in expired:
                    self.session_handler.remove_session(key)
                logger.info("Purged %d stale server(s)", len(expired))
