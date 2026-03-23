"""DirectPlay compatibility stub for Treasure Planet: Battle at Procyon.

Treasure Planet does NOT use Microsoft DirectPlay (neither DP4 nor DP8).
The game implements a custom P2P networking layer directly on Winsock2
(ws2_32.dll) with custom Socket_TCP, Socket_UDP_Incoming, Socket_UDP_Outgoing,
and PeerImpl classes.

This module exists as documentation and to provide a no-op handler in case
any DirectPlay enumeration packets are received on the master server port.
DirectPlay enumeration uses a well-known UDP packet signature that can be
safely ignored.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

# DirectPlay enumeration packet signature (first 2 bytes of a DP8 enum request)
# Used only for detection/logging — the game does not send these.
DIRECTPLAY_ENUM_SIGNATURE = b"\x00\x03"

# DirectPlay 4 session enumeration GUID prefix
DIRECTPLAY4_ENUM_PREFIX = b"\xb5\xa2\xb0\x6e"


def is_directplay_packet(data: bytes) -> bool:
    """Check if raw UDP data looks like a DirectPlay enumeration packet.

    Args:
        data: Raw bytes received on the server port.

    Returns:
        True if the data matches a known DirectPlay packet signature.
    """
    if len(data) < 4:
        return False

    if data[:2] == DIRECTPLAY_ENUM_SIGNATURE:
        return True

    if data[:4] == DIRECTPLAY4_ENUM_PREFIX:
        return True

    return False


def handle_directplay_enum(data: bytes, addr: tuple[str, int]) -> bytes | None:
    """Handle a DirectPlay enumeration request by logging and ignoring it.

    Since Treasure Planet does not use DirectPlay, any such packets are
    unexpected and are simply logged for diagnostic purposes.

    Args:
        data: Raw DirectPlay packet bytes.
        addr: Source address tuple (host, port).

    Returns:
        None — no response is sent for DirectPlay packets.
    """
    logger.info(
        "Ignoring DirectPlay enumeration packet from %s:%d (%d bytes)",
        addr[0],
        addr[1],
        len(data),
    )
    return None
