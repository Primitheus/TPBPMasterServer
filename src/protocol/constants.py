"""Protocol constants and message types for Treasure Planet: Battle at Procyon.

Defines network constants, field names, and game-specific values derived from
reverse engineering the ImagineeringGameMatching library and tp_win32.exe binary.
"""

from __future__ import annotations

# --- Network defaults ---

DEFAULT_PORT = 10111
"""Default master server TCP port (from AppSettings.ini and binary offset 3598200)."""

DEFAULT_HOST = "0.0.0.0"
"""Default bind address for the master server."""

# --- Timing ---

HEARTBEAT_INTERVAL = 30
"""Expected heartbeat interval in seconds (~30s, standard GameSpy maximum)."""

HEARTBEAT_TIMEOUT = 60
"""Seconds before a server is considered stale (allows 1 missed heartbeat)."""

STALE_CHECK_INTERVAL = 15
"""Interval in seconds between stale server cleanup sweeps."""

# --- Protocol constants ---

GAME_NAME = "tpbp"
"""Game identifier used in heartbeat and query packets."""

CHALLENGE_KEY = "testkey"
"""Default challenge key for the \\secure\\ handshake (binary offset 3598220)."""

PACKET_DELIMITER = "\\"
"""Backslash delimiter separating keys and values in packets."""

PACKET_TERMINATOR = "end"
"""Packet termination key (\\end\\, NOT \\final\\ as in standard GameSpy)."""

ENCODING = "ascii"
"""Wire encoding for all protocol messages."""

MAX_PACKET_SIZE = 4096
"""Maximum expected packet size in bytes."""

MAX_KEY_LENGTH = 64
"""Maximum length for a single key in a packet."""

MAX_VALUE_LENGTH = 1024
"""Maximum length for a single value in a packet."""

# --- Heartbeat field names (case-sensitive, matching binary strings) ---

FIELD_HEARTBEAT = "heartbeat"
FIELD_GAMENAME = "gamename"
FIELD_GAME_NAME_DISPLAY = "GameName"
FIELD_GAMEMODE = "gamemode"
FIELD_GAMEVER = "gamever"
FIELD_NUM_PLAYERS = "NumPlayers"
FIELD_MAX_PLAYERS = "MaxPlayers"
FIELD_SENARIO = "Senario"  # Intentionally misspelled to match game binary
FIELD_COMP_CLASS = "CompClass"
FIELD_FRIENDS_ONLY = "FriendsOnly"
FIELD_FLEET_SIZE = "FleetSize"
FIELD_VIC_PTS = "VicPts"
FIELD_HOST_VERSION = "HostVersion"
FIELD_HOST_CODE = "HostCode"
FIELD_PORT = "Port"
FIELD_IP_ADDRESS = "ip_address"
FIELD_IP_PORT = "ip_port"

# --- Server list response fields ---

FIELD_IP = "ip"
FIELD_HOSTNAME = "hostname"

# --- Handshake fields ---

FIELD_SECURE = "secure"
FIELD_VALIDATE = "validate"

# --- Query fields ---

FIELD_QUERY = "query"

# --- Friend system fields ---

FIELD_FRIEND = "friend"
FIELD_WHO = "who"
FIELD_WHAT = "what"
FIELD_CHECK = "CHECK"
FIELD_QUERRY = "QUERRY"  # Intentionally misspelled to match game binary
FIELD_CHATNAME = "chatname"
FIELD_NAME = "name"
FIELD_APPL = "APPL"

# --- Friend chat types ---

CHAT_TYPE_CHAT = "chat"
CHAT_TYPE_CHATBCAST = "chatbcast"
CHAT_TYPE_APP_RESP = "app$resp"
CHAT_TYPE_APP_ECHO = "app$echo"

# --- Game mode values ---

GAMEMODE_OPEN = "open"
GAMEMODE_INIT = "init"

# --- Required heartbeat fields ---

REQUIRED_HEARTBEAT_FIELDS = frozenset({
    FIELD_GAMENAME,
    FIELD_GAME_NAME_DISPLAY,
    FIELD_GAMEMODE,
    FIELD_NUM_PLAYERS,
    FIELD_MAX_PLAYERS,
    FIELD_SENARIO,
    FIELD_PORT,
    FIELD_IP_ADDRESS,
    FIELD_IP_PORT,
})

# --- Required server list response fields ---

REQUIRED_SERVER_LIST_FIELDS = frozenset({
    FIELD_IP,
    FIELD_HOSTNAME,
    FIELD_NUM_PLAYERS,
    FIELD_MAX_PLAYERS,
    FIELD_SENARIO,
    FIELD_GAMEMODE,
    FIELD_PORT,
    FIELD_IP_ADDRESS,
    FIELD_IP_PORT,
})

# --- Direct query types ---

DIRECT_QUERY_INFO = "info"
DIRECT_QUERY_RULES = "rules"
DIRECT_QUERY_PLAYERS = "players"
DIRECT_QUERY_STATUS = "status"
DIRECT_QUERY_BASIC = "basic"
DIRECT_QUERY_ECHO = "echo"
