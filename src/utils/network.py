"""Network utility functions for IP validation, address normalization, and NAT-aware extraction.

Provides helpers used by the TCP server to validate client addresses and extract
real IPs from asyncio transports, accounting for NAT scenarios where the game
client reports a different IP than the one observed by the server.
"""

import ipaddress
import logging
from asyncio import Transport
from typing import Optional

logger = logging.getLogger("tpbp.network")


def is_valid_ipv4(address: str) -> bool:
    """Check whether a string is a valid IPv4 address.

    Args:
        address: The string to validate.

    Returns:
        True if the string is a valid IPv4 address, False otherwise.
    """
    try:
        ipaddress.IPv4Address(address)
        return True
    except (ipaddress.AddressValueError, ValueError):
        return False


def normalize_address(host: str, port: int | str) -> tuple[str, int]:
    """Normalize a host/port pair into a consistent (ip_string, int_port) tuple.

    Strips whitespace, validates the IP, and coerces the port to int.

    Args:
        host: IPv4 address string.
        port: Port number (int or numeric string).

    Returns:
        Tuple of (normalized_ip, port_int).

    Raises:
        ValueError: If the host is not a valid IPv4 address or port is invalid.
    """
    host = host.strip()
    if not is_valid_ipv4(host):
        raise ValueError(f"Invalid IPv4 address: {host!r}")

    port_int = int(port)
    if not 0 < port_int <= 65535:
        raise ValueError(f"Port out of range: {port_int}")

    # Normalize the IP via the stdlib to collapse leading zeros, etc.
    normalized_ip = str(ipaddress.IPv4Address(host))
    return normalized_ip, port_int


def extract_client_ip(transport: Transport) -> Optional[str]:
    """Extract the remote IPv4 address from an asyncio Transport.

    This returns the IP as seen by the server (i.e. the NAT-external address),
    which may differ from the address the client reports in heartbeat packets.

    Args:
        transport: An asyncio Transport with a connected peer.

    Returns:
        The peer's IPv4 address string, or None if unavailable.
    """
    try:
        peername = transport.get_extra_info("peername")
        if peername is None:
            logger.warning("Transport has no peername info")
            return None

        host = peername[0]
        if is_valid_ipv4(host):
            return str(ipaddress.IPv4Address(host))

        logger.warning("Peername is not a valid IPv4 address: %s", host)
        return None
    except Exception:
        logger.exception("Failed to extract client IP from transport")
        return None


def is_private_ip(address: str) -> bool:
    """Check whether an IPv4 address is in a private/reserved range.

    Useful for detecting NAT situations where the client-reported IP is
    private but the transport-observed IP is public.

    Args:
        address: IPv4 address string.

    Returns:
        True if the address is private/reserved, False otherwise.
    """
    try:
        return ipaddress.IPv4Address(address).is_private
    except (ipaddress.AddressValueError, ValueError):
        return False


def resolve_client_ip(
    transport_ip: Optional[str],
    reported_ip: Optional[str],
) -> Optional[str]:
    """Determine the best IP to use for a game server, considering NAT.

    If the client reports a private IP but the transport shows a public IP,
    the transport (NAT-external) IP is preferred. Otherwise the reported IP
    is used when valid.

    Args:
        transport_ip: IP observed from the TCP transport (NAT-external).
        reported_ip: IP the client reported in its heartbeat packet.

    Returns:
        The resolved public-facing IP, or None if neither is usable.
    """
    if reported_ip and is_valid_ipv4(reported_ip) and not is_private_ip(reported_ip):
        return str(ipaddress.IPv4Address(reported_ip))

    if transport_ip and is_valid_ipv4(transport_ip):
        return str(ipaddress.IPv4Address(transport_ip))

    if reported_ip and is_valid_ipv4(reported_ip):
        return str(ipaddress.IPv4Address(reported_ip))

    return None
