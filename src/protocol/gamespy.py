"""GameSpy-style packet parser and serializer for Treasure Planet: Battle at Procyon.

Handles the custom GameSpy-compatible protocol used by the ImagineeringGameMatching
library. Key differences from standard GameSpy:
- Packet terminator is \\end\\ (not \\final\\)
- Heartbeat prefix has no leading backslash
- Field names are case-sensitive with mixed casing (e.g. Senario, GameName)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)

DELIMITER = "\\"
TERMINATOR_KEY = "end"
ENCODING = "ascii"
MAX_KEY_LENGTH = 64
MAX_VALUE_LENGTH = 1024


class PacketType(Enum):
    """Known packet types in the protocol."""

    HEARTBEAT = "heartbeat"
    QUERY = "query"
    SECURE = "secure"
    VALIDATE = "validate"
    FRIEND_CHAT = "friend_chat"
    FRIEND_CHATBCAST = "friend_chatbcast"
    UNKNOWN = "unknown"


class PacketError(Exception):
    """Raised when a packet cannot be parsed."""


@dataclass
class GameSpyPacket:
    """Represents a parsed GameSpy-style key-value packet.

    Attributes:
        fields: Ordered dict of key-value pairs from the packet.
        packet_type: Detected packet type.
        raw_prefix: For heartbeat packets, the raw prefix before key-value pairs.
    """

    fields: dict[str, str] = field(default_factory=dict)
    packet_type: PacketType = PacketType.UNKNOWN
    raw_prefix: str | None = None

    @staticmethod
    def parse(data: bytes | str) -> GameSpyPacket:
        """Parse raw packet data into a GameSpyPacket.

        Args:
            data: Raw packet bytes or string in GameSpy key-value format.

        Returns:
            Parsed GameSpyPacket instance.

        Raises:
            PacketError: If the packet is malformed or cannot be decoded.
        """
        if isinstance(data, bytes):
            try:
                text = data.decode(ENCODING)
            except (UnicodeDecodeError, ValueError) as exc:
                raise PacketError(f"Failed to decode packet as {ENCODING}: {exc}") from exc
        else:
            text = data

        if not text:
            raise PacketError("Empty packet")

        # Detect heartbeat prefix: starts with "heartbeat\" without leading backslash
        if text.startswith("heartbeat\\"):
            return _parse_heartbeat(text)

        return _parse_standard(text)

    def serialize(self) -> bytes:
        """Serialize packet back to wire format.

        Returns:
            Encoded packet bytes with backslash-delimited key-value pairs.
        """
        if self.packet_type == PacketType.HEARTBEAT and self.raw_prefix is not None:
            # Heartbeat uses non-standard prefix without leading backslash
            parts = [f"heartbeat\\{self.raw_prefix}"]
            for key, value in self.fields.items():
                parts.append(f"{key}\\{value}")
            return ("\\".join(parts) + "\\end\\").encode(ENCODING)

        parts: list[str] = []
        for key, value in self.fields.items():
            parts.append(f"\\{key}\\{value}")
        result = "".join(parts) + "\\end\\"
        return result.encode(ENCODING)

    def get(self, key: str, default: str | None = None) -> str | None:
        """Get a field value by key (case-sensitive)."""
        return self.fields.get(key, default)

    def get_int(self, key: str, default: int = 0) -> int:
        """Get a field value as an integer."""
        value = self.fields.get(key)
        if value is None:
            return default
        try:
            return int(value)
        except ValueError:
            return default


def _parse_heartbeat(text: str) -> GameSpyPacket:
    """Parse a heartbeat packet with non-standard prefix format.

    Format: heartbeat\\<port>\\key1\\value1\\...\\end\\
    """
    # Strip "heartbeat\\" prefix
    remainder = text[len("heartbeat\\"):]
    tokens = remainder.split(DELIMITER)

    if not tokens:
        raise PacketError("Heartbeat packet missing port value")

    port_value = tokens[0]
    fields: dict[str, str] = {}

    i = 1
    while i < len(tokens):
        key = tokens[i]
        if not key:
            i += 1
            continue
        if key == TERMINATOR_KEY:
            break
        if len(key) > MAX_KEY_LENGTH:
            raise PacketError(f"Key exceeds maximum length ({MAX_KEY_LENGTH}): {key[:32]}...")
        if i + 1 >= len(tokens):
            break
        value = tokens[i + 1]
        if len(value) > MAX_VALUE_LENGTH:
            raise PacketError(f"Value for '{key}' exceeds maximum length ({MAX_VALUE_LENGTH})")
        fields[key] = value
        i += 2

    packet = GameSpyPacket(
        fields=fields,
        packet_type=PacketType.HEARTBEAT,
        raw_prefix=port_value,
    )
    return packet


def _parse_standard(text: str) -> GameSpyPacket:
    """Parse a standard backslash-delimited packet.

    Format: \\key1\\value1\\key2\\value2\\...\\end\\
    """
    tokens = text.split(DELIMITER)
    # Filter empty strings from leading/trailing delimiters
    tokens = [t for t in tokens if t]

    if not tokens:
        raise PacketError("Packet contains no fields")

    fields: dict[str, str] = {}
    i = 0
    while i < len(tokens):
        key = tokens[i]
        if key == TERMINATOR_KEY:
            break
        if len(key) > MAX_KEY_LENGTH:
            raise PacketError(f"Key exceeds maximum length ({MAX_KEY_LENGTH}): {key[:32]}...")
        if i + 1 >= len(tokens):
            # Odd number of tokens — key without value
            fields[key] = ""
            break
        value = tokens[i + 1]
        if value == TERMINATOR_KEY:
            # Value position holds terminator — treat as key with empty value
            fields[key] = ""
            break
        if len(value) > MAX_VALUE_LENGTH:
            raise PacketError(f"Value for '{key}' exceeds maximum length ({MAX_VALUE_LENGTH})")
        fields[key] = value
        i += 2

    packet_type = _detect_type(fields)
    return GameSpyPacket(fields=fields, packet_type=packet_type)


def _detect_type(fields: dict[str, str]) -> PacketType:
    """Detect the packet type from its fields."""
    if "secure" in fields:
        return PacketType.SECURE
    if "validate" in fields:
        return PacketType.VALIDATE
    if "query" in fields:
        return PacketType.QUERY
    if "friend" in fields:
        chat_type = fields.get("friend", "")
        if chat_type == "chatbcast":
            return PacketType.FRIEND_CHATBCAST
        return PacketType.FRIEND_CHAT
    return PacketType.UNKNOWN


def parse_stream(data: bytes) -> list[GameSpyPacket]:
    """Parse multiple packets from a TCP stream buffer.

    Splits on \\end\\ terminators and parses each segment independently.
    Incomplete packets (without \\end\\) are silently dropped.

    Args:
        data: Raw bytes from a TCP stream that may contain multiple packets.

    Returns:
        List of successfully parsed packets.
    """
    try:
        text = data.decode(ENCODING)
    except (UnicodeDecodeError, ValueError) as exc:
        logger.warning("Failed to decode stream data: %s", exc)
        return []

    packets: list[GameSpyPacket] = []
    terminator = f"\\{TERMINATOR_KEY}\\"

    segments = text.split(terminator)
    for segment in segments:
        segment = segment.strip()
        if not segment:
            continue
        # Re-add terminator for parsing
        try:
            packet = GameSpyPacket.parse(segment + terminator)
            packets.append(packet)
        except PacketError as exc:
            logger.warning("Skipping malformed packet segment: %s", exc)

    return packets


def build_packet(fields: dict[str, str]) -> bytes:
    """Build a standard GameSpy packet from a dict of fields.

    Args:
        fields: Key-value pairs to include in the packet.

    Returns:
        Encoded packet bytes.
    """
    packet = GameSpyPacket(fields=fields, packet_type=_detect_type(fields))
    return packet.serialize()


def build_heartbeat(port: int | str, fields: dict[str, str]) -> bytes:
    """Build a heartbeat packet with the non-standard prefix.

    Args:
        port: Query port number for the heartbeat prefix.
        fields: Key-value pairs for the heartbeat body.

    Returns:
        Encoded heartbeat packet bytes.
    """
    packet = GameSpyPacket(
        fields=fields,
        packet_type=PacketType.HEARTBEAT,
        raw_prefix=str(port),
    )
    return packet.serialize()
