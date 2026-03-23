"""Unit tests for GameSpy packet parser and serializer."""

from __future__ import annotations

import pytest

from src.protocol.gamespy import (
    ENCODING,
    MAX_KEY_LENGTH,
    MAX_VALUE_LENGTH,
    GameSpyPacket,
    PacketError,
    PacketType,
    build_heartbeat,
    build_packet,
    parse_stream,
)


class TestParseStandard:
    """Tests for parsing standard backslash-delimited packets."""

    def test_simple_packet(self) -> None:
        packet = GameSpyPacket.parse("\\secure\\abc123\\end\\")
        assert packet.fields == {"secure": "abc123"}
        assert packet.packet_type == PacketType.SECURE

    def test_multiple_fields(self) -> None:
        packet = GameSpyPacket.parse("\\secure\\key1\\validate\\resp1\\end\\")
        assert packet.fields["secure"] == "key1"
        assert packet.fields["validate"] == "resp1"

    def test_bytes_input(self) -> None:
        data = b"\\secure\\testkey\\end\\"
        packet = GameSpyPacket.parse(data)
        assert packet.fields == {"secure": "testkey"}
        assert packet.packet_type == PacketType.SECURE

    def test_case_sensitive_keys(self) -> None:
        packet = GameSpyPacket.parse("\\GameName\\Test\\gamename\\tpbp\\end\\")
        assert packet.fields["GameName"] == "Test"
        assert packet.fields["gamename"] == "tpbp"

    def test_empty_value(self) -> None:
        # Key followed by terminator -> empty value
        packet = GameSpyPacket.parse("\\mykey\\end\\")
        assert packet.fields == {"mykey": ""}

    def test_key_without_value_odd_tokens(self) -> None:
        # Odd tokens: key with no value at end (no terminator)
        packet = GameSpyPacket.parse("\\key1\\val1\\lonely")
        assert packet.fields["key1"] == "val1"
        assert packet.fields["lonely"] == ""


class TestParseHeartbeat:
    """Tests for parsing heartbeat packets."""

    def test_basic_heartbeat(self) -> None:
        data = "heartbeat\\10111\\gamename\\tpbp\\GameName\\MyGame\\end\\"
        packet = GameSpyPacket.parse(data)
        assert packet.packet_type == PacketType.HEARTBEAT
        assert packet.raw_prefix == "10111"
        assert packet.fields["gamename"] == "tpbp"
        assert packet.fields["GameName"] == "MyGame"

    def test_heartbeat_bytes(self) -> None:
        data = b"heartbeat\\10111\\gamename\\tpbp\\end\\"
        packet = GameSpyPacket.parse(data)
        assert packet.packet_type == PacketType.HEARTBEAT
        assert packet.raw_prefix == "10111"

    def test_heartbeat_with_many_fields(self) -> None:
        data = (
            "heartbeat\\10111\\gamename\\tpbp\\NumPlayers\\3"
            "\\MaxPlayers\\8\\Senario\\Procyon\\end\\"
        )
        packet = GameSpyPacket.parse(data)
        assert packet.get_int("NumPlayers") == 3
        assert packet.get_int("MaxPlayers") == 8
        assert packet.get("Senario") == "Procyon"


class TestSerialize:
    """Tests for serializing packets back to wire format."""

    def test_standard_serialize(self) -> None:
        packet = GameSpyPacket(
            fields={"secure": "abc123"},
            packet_type=PacketType.SECURE,
        )
        result = packet.serialize()
        assert result == b"\\secure\\abc123\\end\\"

    def test_heartbeat_serialize(self) -> None:
        packet = GameSpyPacket(
            fields={"gamename": "tpbp"},
            packet_type=PacketType.HEARTBEAT,
            raw_prefix="10111",
        )
        result = packet.serialize()
        assert result == b"heartbeat\\10111\\gamename\\tpbp\\end\\"

    def test_multiple_fields_serialize(self) -> None:
        packet = GameSpyPacket(
            fields={"key1": "val1", "key2": "val2"},
            packet_type=PacketType.UNKNOWN,
        )
        result = packet.serialize()
        assert result == b"\\key1\\val1\\key2\\val2\\end\\"


class TestRoundTrip:
    """Tests for parse -> serialize -> parse round-trips."""

    def test_standard_round_trip(self) -> None:
        original = b"\\secure\\testkey\\end\\"
        packet = GameSpyPacket.parse(original)
        serialized = packet.serialize()
        reparsed = GameSpyPacket.parse(serialized)
        assert reparsed.fields == packet.fields
        assert reparsed.packet_type == packet.packet_type

    def test_heartbeat_round_trip(self) -> None:
        original = b"heartbeat\\10111\\gamename\\tpbp\\GameName\\Test\\end\\"
        packet = GameSpyPacket.parse(original)
        serialized = packet.serialize()
        assert serialized == original
        reparsed = GameSpyPacket.parse(serialized)
        assert reparsed.fields == packet.fields
        assert reparsed.raw_prefix == packet.raw_prefix

    def test_multi_field_round_trip(self) -> None:
        original = b"\\query\\gamename\\tpbp\\end\\"
        packet = GameSpyPacket.parse(original)
        serialized = packet.serialize()
        reparsed = GameSpyPacket.parse(serialized)
        assert reparsed.fields == packet.fields


class TestMalformedInput:
    """Tests for malformed and invalid input handling."""

    def test_empty_string(self) -> None:
        with pytest.raises(PacketError, match="Empty packet"):
            GameSpyPacket.parse("")

    def test_empty_bytes(self) -> None:
        with pytest.raises(PacketError, match="Empty packet"):
            GameSpyPacket.parse(b"")

    def test_non_ascii_bytes(self) -> None:
        with pytest.raises(PacketError, match="Failed to decode"):
            GameSpyPacket.parse(b"\xff\xfe\xfd")

    def test_only_delimiters(self) -> None:
        with pytest.raises(PacketError, match="no fields"):
            GameSpyPacket.parse("\\\\\\\\")

    def test_key_too_long(self) -> None:
        long_key = "x" * (MAX_KEY_LENGTH + 1)
        with pytest.raises(PacketError, match="Key exceeds maximum length"):
            GameSpyPacket.parse(f"\\{long_key}\\value\\end\\")

    def test_value_too_long(self) -> None:
        long_value = "v" * (MAX_VALUE_LENGTH + 1)
        with pytest.raises(PacketError, match="exceeds maximum length"):
            GameSpyPacket.parse(f"\\key\\{long_value}\\end\\")

    def test_heartbeat_key_too_long(self) -> None:
        long_key = "x" * (MAX_KEY_LENGTH + 1)
        with pytest.raises(PacketError, match="Key exceeds maximum length"):
            GameSpyPacket.parse(f"heartbeat\\10111\\{long_key}\\value\\end\\")

    def test_heartbeat_value_too_long(self) -> None:
        long_value = "v" * (MAX_VALUE_LENGTH + 1)
        with pytest.raises(PacketError, match="exceeds maximum length"):
            GameSpyPacket.parse(f"heartbeat\\10111\\key\\{long_value}\\end\\")


class TestEmptyValues:
    """Tests for packets with empty values."""

    def test_key_before_terminator(self) -> None:
        packet = GameSpyPacket.parse("\\mykey\\end\\")
        assert packet.fields["mykey"] == ""

    def test_get_missing_key(self) -> None:
        packet = GameSpyPacket.parse("\\key\\val\\end\\")
        assert packet.get("missing") is None
        assert packet.get("missing", "default") == "default"

    def test_get_int_missing(self) -> None:
        packet = GameSpyPacket.parse("\\key\\val\\end\\")
        assert packet.get_int("missing") == 0
        assert packet.get_int("missing", 42) == 42

    def test_get_int_non_numeric(self) -> None:
        packet = GameSpyPacket.parse("\\key\\notanumber\\end\\")
        assert packet.get_int("key") == 0
        assert packet.get_int("key", -1) == -1


class TestParseStream:
    """Tests for parsing multiple packets from a TCP stream."""

    def test_single_packet_stream(self) -> None:
        data = b"\\secure\\testkey\\end\\"
        packets = parse_stream(data)
        assert len(packets) == 1
        assert packets[0].fields == {"secure": "testkey"}

    def test_multiple_packets_stream(self) -> None:
        data = b"\\secure\\key1\\end\\\\validate\\resp1\\end\\"
        packets = parse_stream(data)
        assert len(packets) == 2
        assert packets[0].packet_type == PacketType.SECURE
        assert packets[1].packet_type == PacketType.VALIDATE

    def test_empty_stream(self) -> None:
        packets = parse_stream(b"")
        assert packets == []

    def test_non_ascii_stream(self) -> None:
        packets = parse_stream(b"\xff\xfe")
        assert packets == []

    def test_incomplete_packet_parsed_with_terminator(self) -> None:
        # parse_stream re-adds \end\ to each segment, so data without
        # an explicit \end\ terminator is silently dropped (empty split result).
        # Data that does contain \end\ but is otherwise partial still parses.
        data = b"\\key\\value\\end\\"
        packets = parse_stream(data)
        assert len(packets) == 1
        assert packets[0].fields == {"key": "value"}

    def test_mixed_valid_invalid(self) -> None:
        data = b"\\secure\\key1\\end\\" + b"garbage" + b"\\end\\"
        packets = parse_stream(data)
        assert len(packets) >= 1
        assert packets[0].fields == {"secure": "key1"}


class TestPacketTypeDetection:
    """Tests for automatic packet type detection."""

    def test_secure_type(self) -> None:
        packet = GameSpyPacket.parse("\\secure\\abc\\end\\")
        assert packet.packet_type == PacketType.SECURE

    def test_validate_type(self) -> None:
        packet = GameSpyPacket.parse("\\validate\\resp\\end\\")
        assert packet.packet_type == PacketType.VALIDATE

    def test_query_type(self) -> None:
        packet = GameSpyPacket.parse("\\query\\gamename\\tpbp\\end\\")
        assert packet.packet_type == PacketType.QUERY

    def test_heartbeat_type(self) -> None:
        packet = GameSpyPacket.parse("heartbeat\\10111\\gamename\\tpbp\\end\\")
        assert packet.packet_type == PacketType.HEARTBEAT

    def test_unknown_type(self) -> None:
        packet = GameSpyPacket.parse("\\foo\\bar\\end\\")
        assert packet.packet_type == PacketType.UNKNOWN

    def test_friend_chat_type(self) -> None:
        packet = GameSpyPacket.parse("\\friend\\chat\\end\\")
        assert packet.packet_type == PacketType.FRIEND_CHAT

    def test_friend_chatbcast_type(self) -> None:
        packet = GameSpyPacket.parse("\\friend\\chatbcast\\end\\")
        assert packet.packet_type == PacketType.FRIEND_CHATBCAST


class TestBuildPacket:
    """Tests for the build_packet helper function."""

    def test_build_simple(self) -> None:
        result = build_packet({"secure": "mykey"})
        assert result == b"\\secure\\mykey\\end\\"

    def test_build_multiple_fields(self) -> None:
        result = build_packet({"key1": "val1", "key2": "val2"})
        assert result == b"\\key1\\val1\\key2\\val2\\end\\"

    def test_build_empty_fields(self) -> None:
        result = build_packet({})
        assert result == b"\\end\\"

    def test_build_detects_type(self) -> None:
        result = build_packet({"secure": "challenge"})
        packet = GameSpyPacket.parse(result)
        assert packet.packet_type == PacketType.SECURE


class TestBuildHeartbeat:
    """Tests for the build_heartbeat helper function."""

    def test_build_heartbeat(self) -> None:
        result = build_heartbeat(10111, {"gamename": "tpbp"})
        assert result == b"heartbeat\\10111\\gamename\\tpbp\\end\\"

    def test_build_heartbeat_string_port(self) -> None:
        result = build_heartbeat("10111", {"gamename": "tpbp"})
        assert result == b"heartbeat\\10111\\gamename\\tpbp\\end\\"

    def test_build_heartbeat_round_trip(self) -> None:
        data = build_heartbeat(10111, {"gamename": "tpbp", "GameName": "Test"})
        packet = GameSpyPacket.parse(data)
        assert packet.packet_type == PacketType.HEARTBEAT
        assert packet.raw_prefix == "10111"
        assert packet.fields["gamename"] == "tpbp"
        assert packet.fields["GameName"] == "Test"
