"""Tests for DirectPlay detection stub module."""

from __future__ import annotations

from src.protocol.directplay import (
    DIRECTPLAY4_ENUM_PREFIX,
    DIRECTPLAY_ENUM_SIGNATURE,
    handle_directplay_enum,
    is_directplay_packet,
)


class TestIsDirectplayPacket:
    """Tests for DirectPlay packet signature detection."""

    def test_detects_dp8_enum_signature(self) -> None:
        data = DIRECTPLAY_ENUM_SIGNATURE + b"\x00\x00"
        assert is_directplay_packet(data) is True

    def test_detects_dp4_enum_prefix(self) -> None:
        data = DIRECTPLAY4_ENUM_PREFIX + b"\x00\x00"
        assert is_directplay_packet(data) is True

    def test_rejects_short_data(self) -> None:
        assert is_directplay_packet(b"\x00") is False
        assert is_directplay_packet(b"\x00\x03") is False
        assert is_directplay_packet(b"") is False

    def test_rejects_non_directplay_data(self) -> None:
        assert is_directplay_packet(b"\x01\x02\x03\x04") is False
        assert is_directplay_packet(b"\xff\xff\xff\xff") is False

    def test_rejects_partial_dp4_prefix(self) -> None:
        assert is_directplay_packet(b"\xb5\xa2\xb0\x00") is False


class TestHandleDirectplayEnum:
    """Tests for the no-op DirectPlay handler."""

    def test_returns_none(self) -> None:
        data = DIRECTPLAY_ENUM_SIGNATURE + b"\x00\x00"
        result = handle_directplay_enum(data, ("192.168.1.1", 12345))
        assert result is None

    def test_returns_none_for_dp4(self) -> None:
        data = DIRECTPLAY4_ENUM_PREFIX + b"\x00\x00"
        result = handle_directplay_enum(data, ("10.0.0.1", 9999))
        assert result is None
