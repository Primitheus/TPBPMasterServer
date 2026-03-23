# Treasure Planet: Battle at Procyon — Master Server Architecture

## Table of Contents

1. [System Overview](#1-system-overview)
2. [Module Responsibilities](#2-module-responsibilities)
3. [Data Flow](#3-data-flow)
4. [Configuration Reference](#4-configuration-reference)
5. [Deployment Guide](#5-deployment-guide)

---

## 1. System Overview

The TPBP Master Server is a Python asyncio-based TCP server that implements a custom
GameSpy-compatible protocol for Treasure Planet: Battle at Procyon (2002). It serves as
the central coordination point for Internet multiplayer, enabling game hosts to advertise
sessions and browsing clients to discover and join them.

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────┐
│                      main.py                            │
│         (entry point, signal handling, asyncio loop)    │
└──────────────────────┬──────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────┐
│                   MasterServer                          │
│                   (server.py)                           │
│                                                         │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────┐  │
│  │  TCP Server  │  │ Purge Task   │  │  Protocol     │  │
│  │  (asyncio)   │  │ (background) │  │  Factory      │  │
│  └──────┬──────┘  └──────────────┘  └───────┬───────┘  │
│         │                                    │          │
│         ▼                                    ▼          │
│  ┌─────────────────────────────────────────────────┐    │
│  │         MasterServerProtocol (per connection)   │    │
│  │                                                  │    │
│  │  ConnectionState: AWAITING_VALIDATE →            │    │
│  │                   AUTHENTICATED → CLOSED         │    │
│  └────────┬──────────┬──────────────┬──────────┘    │
│           │          │              │                │
│           ▼          ▼              ▼                │
│  ┌────────────┐ ┌──────────┐ ┌────────────┐        │
│  │ Heartbeat  │ │ Server   │ │  Session   │        │
│  │ Handler    │ │ List     │ │  Handler   │        │
│  │            │ │ Handler  │ │            │        │
│  └─────┬──────┘ └────┬─────┘ └─────┬──────┘        │
│        │             │              │               │
│        ▼             ▼              ▼               │
│  ┌─────────────────────────────────────────────┐    │
│  │           ServerRegistry (models)            │    │
│  │     dict[(ip, port) → GameServer]            │    │
│  └─────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────┘
```

### Technology Stack

| Component | Technology |
|-----------|-----------|
| Language | Python 3.10+ |
| Async framework | `asyncio` (stdlib) |
| Transport | TCP via `asyncio.Protocol` |
| Configuration | Dataclass with environment variable overrides |
| Logging | Python `logging` module |
| Testing | `pytest` with `pytest-asyncio` |

---

## 2. Module Responsibilities

### `src/main.py` — Entry Point

Bootstraps the server: loads `Config`, configures logging, registers OS signal handlers
(SIGINT/SIGTERM on Unix, SIGTERM + KeyboardInterrupt on Windows), creates `MasterServer`,
and runs the asyncio event loop. Handles graceful shutdown by awaiting a shutdown event.

### `src/server.py` — Server Core

Contains two classes:

- **`MasterServer`** — High-level orchestrator. Creates the asyncio TCP server, owns the
  shared `ServerRegistry`, instantiates all handlers, and runs a background task to
  periodically purge stale servers.

- **`MasterServerProtocol`** — Per-connection `asyncio.Protocol` implementation. Manages
  the connection state machine:
  1. On connect → send `\secure\<challenge>\` challenge
  2. Await `\validate\` response → authenticate
  3. Route authenticated packets to handlers by `PacketType`
  4. On disconnect → deregister hosted server and clean up session

  Includes TCP stream buffering with overflow protection (`max_packet_size * 4`).

### `src/config.py` — Configuration

`Config` dataclass with sensible defaults, overridable via `TPBP_`-prefixed environment
variables. Covers network binding, heartbeat timing, logging, and resource limits.

### `src/protocol/gamespy.py` — Packet Parser/Serializer

Implements the custom GameSpy-compatible wire format:
- `GameSpyPacket.parse()` — Parses raw bytes into structured packets
- `parse_stream()` — Splits a TCP buffer on `\end\` terminators for multi-packet streams
- `build_packet()` / `build_heartbeat()` — Serialize packets to wire format
- `PacketType` enum for type detection (heartbeat, query, validate, secure, friend chat)

Key protocol difference from standard GameSpy: terminator is `\end\` not `\final\`,
and heartbeat prefix omits the leading backslash.

### `src/protocol/constants.py` — Protocol Constants

Shared constants: `CHALLENGE_KEY`, `ENCODING` (ASCII), and other protocol literals.

### `src/handlers/heartbeat.py` — Heartbeat Handler

Processes heartbeat packets from game hosts. Maps protocol field names (e.g. `Senario`,
`GameName`) to `GameServer` model attributes. Registers new servers or updates existing
entries via the `ServerRegistry`. Handles disconnect deregistration.

### `src/handlers/server_list.py` — Server List Handler

Processes `\query\` packets from browsing clients. Retrieves active servers from the
registry, optionally filters by `gamename`, and formats the response as backslash-delimited
entries with `\ip\<addr>:<port>` routing information.

### `src/handlers/session.py` — Session Handler

Manages `Lobby` lifecycle alongside the `ServerRegistry`. Creates, updates, and removes
lobbies as servers come and go. Provides `get_connection_info()` for P2P connection
routing and tracks lobby state (WAITING → IN_PROGRESS → CLOSED).

### `src/models/game_server.py` — Data Models

- **`GameServer`** — Dataclass representing a registered game server. Keyed by `(ip, port)`
  tuple. Includes heartbeat timeout detection (`is_expired()`), serialization to protocol
  format (`to_dict()`), and timestamp tracking (`touch()`).

- **`ServerRegistry`** — In-memory dictionary-backed registry with O(1) lookup by key.
  Supports registration, field updates, explicit removal, and timeout-based expiry purging.

### `src/models/lobby.py` — Lobby Model

`Lobby` dataclass with `LobbyState` enum (WAITING, IN_PROGRESS, CLOSED). Provides
`update()` for field changes and `close()` for state transition.

### `src/utils/logging_config.py` — Logging Setup

Configures the root logger based on `Config` settings (level, format).

### `src/utils/network.py` — Network Utilities

Helper functions for network operations (IP validation, address formatting).

---

## 3. Data Flow

### 3.1 Game Host Registration

```
Game Host                    Master Server
    │                             │
    │──── TCP connect ───────────▶│
    │                             │ connection_made()
    │◀─── \secure\<key>\ ────────│   send challenge
    │                             │
    │──── \validate\<resp>\ ─────▶│ _handle_validate()
    │                             │   state → AUTHENTICATED
    │                             │
    │──── heartbeat\<port>\... ──▶│ _handle_heartbeat()
    │                             │   → HeartbeatHandler.handle()
    │                             │     → ServerRegistry.register()
    │                             │   → SessionHandler.update_session()
    │                             │     → Lobby created/updated
    │                             │
    │  (every ~30s)               │
    │──── heartbeat\<port>\... ──▶│ update existing entry
    │                             │   → GameServer.touch()
    │                             │
    │──── TCP disconnect ────────▶│ connection_lost()
    │                             │   → HeartbeatHandler.handle_disconnect()
    │                             │     → ServerRegistry.remove()
    │                             │   → SessionHandler.remove_session()
```

### 3.2 Client Server Browsing

```
Browser Client                Master Server
    │                             │
    │──── TCP connect ───────────▶│
    │◀─── \secure\<key>\ ────────│
    │──── \validate\<resp>\ ─────▶│
    │                             │
    │──── \query\0\gamename\... ─▶│ _handle_query()
    │                             │   → ServerListHandler.handle()
    │                             │     → ServerRegistry.get_active_servers()
    │                             │     → filter by gamename
    │                             │     → format response entries
    │◀─── \ip\<addr>:<port>\... ──│
    │     \hostname\<name>\...    │
    │     \end\                   │
    │                             │
    │──── TCP disconnect ────────▶│
```

### 3.3 Background Purge Cycle

```
MasterServer._purge_stale_servers()
    │
    │  (every stale_check_interval seconds)
    │
    ├──▶ ServerRegistry.purge_expired()
    │       for each server where (now - last_heartbeat) > timeout:
    │           remove from registry
    │
    └──▶ SessionHandler.remove_session()
            close corresponding Lobby
```

---

## 4. Configuration Reference

All settings are defined in `src/config.py` and can be overridden via environment
variables prefixed with `TPBP_`.

| Environment Variable | Default | Description |
|---------------------|---------|-------------|
| `TPBP_BIND_HOST` | `0.0.0.0` | IP address to bind the TCP listener |
| `TPBP_BIND_PORT` | `10111` | TCP port number (must match game client config) |
| `TPBP_HEARTBEAT_INTERVAL` | `30` | Expected heartbeat interval from hosts (seconds) |
| `TPBP_HEARTBEAT_TIMEOUT` | `60` | Seconds before an unresponsive server is removed |
| `TPBP_STALE_CHECK_INTERVAL` | `15` | How often the purge task runs (seconds) |
| `TPBP_LOG_LEVEL` | `INFO` | Python logging level (DEBUG, INFO, WARNING, ERROR) |
| `TPBP_LOG_FORMAT` | `%(asctime)s [%(levelname)s] %(name)s: %(message)s` | Log line format |
| `TPBP_MAX_SERVERS` | `1000` | Maximum number of registered servers |
| `TPBP_MAX_PACKET_SIZE` | `4096` | Maximum single packet size in bytes |

### Client-Side Configuration

The game client reads `AppSettings.ini` for the master server address:

```ini
Game Server: <your-server-ip>:10111
Game Port: -1
```

---

## 5. Deployment Guide

### Prerequisites

- Python 3.10 or later
- No external dependencies required (stdlib only for runtime)
- `pytest` and `pytest-asyncio` for testing

### Running Locally

```bash
# Clone and enter the project
git clone <repository-url>
cd tpbpmasterserver

# (Optional) Create a virtual environment
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
.venv\Scripts\activate     # Windows

# Install test dependencies
pip install -r requirements.txt

# Run the server
python -m src.main
```

### Running with Custom Configuration

```bash
TPBP_BIND_HOST=0.0.0.0 \
TPBP_BIND_PORT=10111 \
TPBP_LOG_LEVEL=DEBUG \
TPBP_HEARTBEAT_TIMEOUT=120 \
python -m src.main
```

### Running Tests

```bash
pytest tests/ -v
```

### Production Deployment

1. **Firewall**: Open TCP port 10111 (or your configured `TPBP_BIND_PORT`).

2. **systemd service** (Linux):

   ```ini
   [Unit]
   Description=TPBP Master Server
   After=network.target

   [Service]
   Type=simple
   User=tpbp
   WorkingDirectory=/opt/tpbp
   ExecStart=/opt/tpbp/.venv/bin/python -m src.main
   Restart=on-failure
   RestartSec=5
   Environment=TPBP_LOG_LEVEL=INFO

   [Install]
   WantedBy=multi-user.target
   ```

3. **Docker** (minimal):

   ```dockerfile
   FROM python:3.12-slim
   WORKDIR /app
   COPY src/ src/
   EXPOSE 10111
   CMD ["python", "-m", "src.main"]
   ```

4. **Monitoring**: The server logs all connections, registrations, and purge events
   to stdout via Python logging. Redirect to a file or log aggregator as needed.

5. **Scaling**: The server is single-process, single-threaded (asyncio). For the
   expected load of a retro game community, a single instance is sufficient. The
   in-memory `ServerRegistry` keeps all state — no external database is required.

### Connecting Game Clients

Update each client's `AppSettings.ini` to point to your server:

```ini
Game Server: your-server-ip:10111
Game Port: -1
```

The game will connect via TCP on startup when entering Internet multiplayer mode.
