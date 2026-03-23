# Treasure Planet: Battle at Procyon — Master Server Protocol Documentation

## Table of Contents

1. [Overview](#1-overview)
2. [Architecture](#2-architecture)
3. [Packet Format](#3-packet-format)
4. [Connection Handshake](#4-connection-handshake)
5. [Server Registration (Heartbeat)](#5-server-registration-heartbeat)
6. [Server List Query](#6-server-list-query)
7. [Direct Server Queries](#7-direct-server-queries)
8. [Friend System Protocol](#8-friend-system-protocol)
9. [NAT Traversal](#9-nat-traversal)
10. [Differences from Standard GameSpy](#10-differences-from-standard-gamespy)
11. [Implementation Reference](#11-implementation-reference)

---

## 1. Overview

Treasure Planet: Battle at Procyon (2002) uses a **custom GameSpy-compatible protocol**
for its Internet multiplayer master server. The protocol is implemented via a 3rd-party
library called `ImagineeringGameMatching` (source: `CodeSource/TP/3rdParty/ImagineeringGameMatching/`),
NOT the official GameSpy SDK.

The master server runs on **port 10111 over TCP** and handles:
- Server registration and heartbeat (game hosts)
- Server list queries (browsing clients)
- Friend system chat routing

The game does **NOT use Microsoft DirectPlay** (neither DP4 nor DP8). It implements a
custom P2P networking layer directly on Winsock2 (`ws2_32.dll`) with custom `Socket_TCP`,
`Socket_UDP_Incoming`, `Socket_UDP_Outgoing`, and `PeerImpl` classes.

### Original Server

The original master server was hosted at `tp.disney.go.com:10111` and is no longer active.
The game reads the server address from `AppSettings.ini`:

```ini
Game Server: tp.disney.go.com:10111
Game Port: -1
```

---

## 2. Architecture

### Network Topology

```
                    ┌───────────────────┐
                    │   Master Server   │
                    │   (port 10111)    │
                    │       TCP         │
                    └─────┬───┬─────────┘
               heartbeat/ │   │ \query
              register    │   │  server list
                    ┌─────┘   └─────┐
                    │               │
              ┌─────▼─────┐  ┌─────▼─────┐
              │  Game Host │  │  Browser   │
              │  (creates  │  │  Client    │
              │   game)    │  │  (joins)   │
              └─────┬──────┘  └─────┬──────┘
                    │               │
                    └───── P2P ─────┘
                    Custom Winsock2
                    (NOT DirectPlay)
```

### LAN vs Internet

| Aspect | LAN | Internet |
|--------|-----|----------|
| Discovery | UDP broadcast to `255.255.255.255` | TCP query to master server |
| Master server | Not used | Required (port 10111) |
| P2P transport | Custom Winsock2 | Custom Winsock2 |
| Code path flag | `IsLAN = true` | `IsLAN = false` |

The `IsLAN` flag in the binary controls which discovery path is taken. LAN mode
bypasses the master server entirely.

---

## 3. Packet Format

### General Structure

```
\key1\value1\key2\value2\...\end\
```

- **Delimiter**: Backslash `\` (0x5C)
- **Terminator**: `\end\` — **NOT** `\final\` as in standard GameSpy
- **Encoding**: ASCII
- **Empty values**: `\key\\` (two consecutive backslashes)
- **Key case**: Mixed — lowercase (`gamename`, `gamemode`) and PascalCase (`GameName`, `NumPlayers`)

### Parsing Rules

1. Split packet data on `\` (backslash character)
2. Discard empty strings from leading/trailing delimiters
3. Pair alternating tokens as key → value
4. Stop processing when `end` is encountered as a key
5. Keys are **case-sensitive**

### Special Case: Heartbeat Prefix

The heartbeat message uses a non-standard prefix format:

```
heartbeat\<port>\gamename\<name>\...\end\
```

The `heartbeat` keyword appears without a leading backslash, followed by the query port.
This matches the standard GameSpy heartbeat convention.

---

## 4. Connection Handshake

All connections (both game hosts and browsing clients) must complete a challenge/response
handshake before sending any protocol messages.

```
Client ──── TCP connect ─────────────▶ Master Server (port 10111)
Client ◀─── \secure\<challenge_key>\ ── Master Server
Client ──── \validate\<response>\ ───▶ Master Server
Client ──── (queries / heartbeats) ──▶ Master Server
```

| Step | Direction | Packet | Description |
|------|-----------|--------|-------------|
| 1 | S → C | `\secure\<key>\` | Server sends challenge key |
| 2 | C → S | `\validate\<response>\` | Client sends computed response |

### Implementation Notes

- The string `"testkey"` at binary offset 3598220 is likely a development challenge key
- The validation algorithm is compiled into the client binary and is deterministic
- **Recommended approach**: Send a fixed challenge key and accept any `\validate\` response
- The handshake is **mandatory** — the client will not send queries until it receives `\secure\`

---

## 5. Server Registration (Heartbeat)

When a player creates an Internet game, the host connects to the master server and sends
periodic heartbeat messages.

### 5.1 Heartbeat Packet

```
heartbeat\<query_port>\gamename\<game_id>\GameName\<display_name>\NumPlayers\<n>\MaxPlayers\<n>\Senario\<map>\gamemode\<mode>\...\end\
```

### 5.2 Heartbeat Fields

| Key | Type | Required | Description | Example |
|-----|------|----------|-------------|---------|
| `heartbeat` | int | Yes | Query port (prefix) | `10111` |
| `gamename` | string | Yes | Game identifier (constant) | `tpbp` |
| `GameName` | string | Yes | Session display name | `"Jim's Fleet Battle"` |
| `gamemode` | string | Yes | Access mode | `open`, `init` |
| `gamever` | string | No | Game version | `"1.0"` |
| `NumPlayers` | int | Yes | Current player count | `3` |
| `MaxPlayers` | int | Yes | Maximum players | `8` |
| `Senario` | string | Yes | Map name (**misspelled**) | `"Procyon"` |
| `CompClass` | string | No | Competition class | `"Standard"` |
| `FriendsOnly` | int | No | Friends-only flag | `0` or `1` |
| `FleetSize` | int | No | Fleet size setting | `5` |
| `VicPts` | int | No | Victory points | `100` |
| `HostVersion` | string | No | Host game version | `"1.0"` |
| `HostCode` | string | No | Host's buddy code | `"ABC123"` |
| `Port` | int | Yes | Game hosting port | `2302` |
| `ip_address` | string | Yes | Host's self-reported IP | `"192.168.1.10"` |
| `ip_port` | int | Yes | Host's self-reported port | `2302` |

> **CRITICAL**: The field `Senario` is intentionally misspelled in the game binary.
> The server MUST use this exact spelling.

### 5.3 Heartbeat Timing

| Parameter | Value | Notes |
|-----------|-------|-------|
| Heartbeat interval | ~30 seconds | Standard GameSpy maximum interval |
| Recommended timeout | 60 seconds | Allows 1 missed heartbeat before removal |
| Transport | Persistent TCP | Same connection used for entire hosting session |

### 5.4 Server Deregistration

No explicit deregistration packet exists. Servers are removed by:

1. **TCP disconnect** — Host closes connection → immediate removal
2. **Heartbeat timeout** — No heartbeat received within timeout → removal

### 5.5 Heartbeat Updates

Subsequent heartbeats update the existing server entry (keyed by TCP connection).
Changed fields (e.g., `NumPlayers` when a player joins) are reflected in the next
heartbeat without creating duplicate entries.

---

## 6. Server List Query

### 6.1 Query Packet

```
\query\0\gamename\tpbp\end\
```

| Field | Type | Description |
|-------|------|-------------|
| `query` | int | Query sequence number (observed: `0`) |
| `gamename` | string | Game name filter (always `tpbp`) |

### 6.2 Response Format

The master server responds with server entries in key-value format, each terminated by `\end\`:

```
\ip\<address>:<port>\hostname\<name>\NumPlayers\<n>\MaxPlayers\<n>\Senario\<map>\gamemode\<mode>\CompClass\<class>\FriendsOnly\<flag>\FleetSize\<size>\VicPts\<pts>\HostVersion\<ver>\HostCode\<code>\Port\<port>\ip_address\<ip>\ip_port\<port>\end\
```

### 6.3 Response Fields

| Key | Type | Required | UI Column | Description |
|-----|------|----------|-----------|-------------|
| `ip` | string | Yes | — | `ip:port` for connection routing |
| `hostname` | string | Yes | "Host" | Server display name |
| `NumPlayers` | int | Yes | "Players" | Current player count |
| `MaxPlayers` | int | Yes | "Players" | Max player slots |
| `Senario` | string | Yes | "Map" | Map name (misspelled) |
| `gamemode` | string | Yes | "Type" | Game mode |
| `CompClass` | string | No | — | Competition class |
| `FriendsOnly` | int | No | — | Friends-only flag |
| `FleetSize` | int | No | — | Fleet size |
| `VicPts` | int | No | — | Victory points |
| `HostVersion` | string | No | — | For version compatibility check |
| `HostCode` | string | No | — | Host's friend code |
| `Port` | int | Yes | — | P2P game port |
| `ip_address` | string | Yes | — | Host IP for P2P |
| `ip_port` | int | Yes | — | Host port for P2P |

### 6.4 Multiple Servers

Multiple server entries are sent sequentially on the same TCP connection, each
terminated by `\end\`:

```
\ip\1.2.3.4:2302\hostname\Server1\NumPlayers\2\...\end\
\ip\5.6.7.8:2302\hostname\Server2\NumPlayers\4\...\end\
```

An empty server list results in no response data (or a single `\end\`).

No `\queryid\` pagination was found in the binary — all servers are returned at once.

### 6.5 Refresh

Clicking "Refresh" in the server browser sends another `\query\` on the existing
TCP connection.

### 6.6 Server Browser UI Mapping

| UI Column | Protocol Key | String ID |
|-----------|-------------|-----------|
| Host | `hostname` / `GameName` | `IDGS_TPFRONTENDTEXT01_SERVER_HOSTNAME` |
| Type | `gamemode` | `IDGS_TPFRONTENDTEXT01_SERVER_GAME_TYPE` |
| Map | `Senario` | `IDGS_TPFRONTENDTEXT01_SERVER_MAPNAME` |
| Players | `NumPlayers`/`MaxPlayers` | `IDGS_TPFRONTENDTEXT01_SERVER_PLAYER_NUMBER` |
| Ping | (calculated client-side) | `IDGS_TPFRONTENDTEXT01_PING` |

---

## 7. Direct Server Queries

After receiving the server list, the client may query individual game hosts **directly**
(not through the master server) for detailed information:

| Query | Packet | Response Contains |
|-------|--------|-------------------|
| `info` | `\info\` | Basic server info (hostname, port, map, gametype, players) |
| `rules` | `\rules\` | Game settings (CompClass, FleetSize, VicPts, FriendsOnly) |
| `players` | `\players\` | Per-player data with `_N` suffix indexing |
| `status` | `\status\` | Combined info + rules + players |
| `basic` | `\basic\` | Minimal server info |
| `echo` | `\echo\` | Ping/latency measurement |

These queries are sent to `ip_address:ip_port` from the server list response using
the game's custom UDP socket layer.

---

## 8. Friend System Protocol

The friend/chat system routes through the **same master server TCP connection** on port 10111.

### 8.1 Friend Identity

Players are identified by:
- **Buddy Code** / **Player Code** — unique identifier
- **Buddy Name** / **Player Name** — display name
- Stored in player profile settings

### 8.2 Friend Messages

| Message Type | Packet Format | Description |
|-------------|---------------|-------------|
| Check status | `\CHECK\` | Check if a friend is online |
| Query friend | `\QUERRY\` | Query friend info (**misspelled**) |
| Direct chat | `\friend\chat\who\<target>\what\<message>\end\` | Send direct message to friend |
| Chat broadcast | `\friend\chatbcast\who\<target>\what\<message>\end\` | Broadcast chat message |
| Set chat name | `\chatname\0\KEY\` | Set chat identity |
| Name param | `\name\<player_name>` | Player name parameter |
| App request | `\APPL\` | Application-level friend request |
| Port param | `\PORT\<port>` | Port for direct connection |

### 8.3 Friend Chat Types

| Type String | Description |
|-------------|-------------|
| `chatbcast` | Chat broadcast |
| `app$resp` | Application response |
| `app$echo` | Application echo/ping |

### 8.4 Implementation Priority

The friend system is **secondary** to core server browsing. For the replacement server MVP:
- Route `\friend\chat\` and `\friend\chatbcast\` between connected clients
- Store online buddy codes for `\CHECK\` queries
- `\QUERRY\` and `\APPL\` can be deferred

> **Note**: The `HostCode` field in heartbeats connects the friend system to the
> server browser — friends-only games use this to verify friend relationships.

---

## 9. NAT Traversal

### 9.1 Original Game Approach

**The game has NO built-in NAT traversal.** Analysis of the binary reveals:

- ❌ No UPnP API calls (`IInternetGateway`, `IUPnPNAT`) found
- ❌ No STUN-like protocol patterns found
- ❌ No relay/proxy infrastructure
- ❌ No `dpnhpast.dll` (DirectPlay NAT Helper) — game doesn't use DirectPlay at all

The original game relied on:
1. Players being on public IPs (common in 2002)
2. Manual port forwarding by the host
3. The game sending its self-reported `ip_address` and `ip_port` in heartbeats

### 9.2 NAT-Aware Master Server

The replacement master server should be **NAT-aware**:

| Aspect | Approach |
|--------|----------|
| IP source | Use TCP source address (public/NAT IP), NOT self-reported `ip_address` |
| Port | Use self-reported `Port` (host must port-forward this) |
| `ip` response field | Populate with `<tcp_source_ip>:<reported_port>` |

This ensures that the server list contains routable IP addresses for hosts behind NAT,
provided the host has port-forwarded their game port.

### 9.3 Limitations

Without a relay or STUN server, players behind symmetric NAT or strict firewalls will
need to:
- Port-forward their game port (configured via `Game Port` in `AppSettings.ini`, or auto-assigned)
- Use VPN/Hamachi as a fallback (existing community workaround)

Future enhancements could add a UDP relay or TURN-like proxy, but this is out of scope
for the initial replacement server.

---

## 10. Differences from Standard GameSpy

| Feature | Standard GameSpy | Treasure Planet (ImagineeringGameMatching) |
|---------|-----------------|-------------------------------------------|
| Packet terminator | `\final\` | `\end\` |
| SDK | Official GameSpy SDK | 3rd-party compatible library |
| Scenario field | `mapname` | `Senario` (misspelled) |
| Friend query | Standard buddy system | `\QUERRY\` (misspelled) |
| Networking layer | DirectPlay or GameSpy transport | Custom Winsock2 P2P |
| Pagination | `\queryid\N.M\` | Not found in binary |
| Authentication | Full challenge/validate | Simplified `\secure\`/`\validate\` |

---

## 11. Implementation Reference

### 11.1 End-to-End Flow

```
Time  Game Host                    Master Server               Browser Client
──────────────────────────────────────────────────────────────────────────────
 T0   TCP connect ──────────────▶
 T1                 ◀── \secure\testkey\
 T2   \validate\resp\ ─────────▶
 T3   heartbeat\10111\gamename\
      tpbp\GameName\My Game\
      NumPlayers\1\...\end\ ───▶  (registers server)

 T4                                                    ◀── TCP connect
 T5                               \secure\testkey\ ───────▶
 T6                               ◀── \validate\resp\
 T7                               ◀── \query\0\gamename\tpbp\end\
 T8                               \ip\<host_ip>:<port>\  ──▶
                                  hostname\My Game\
                                  NumPlayers\1\...\end\

 T9                                                    (displays server list)
T10                                                    User clicks "Join"
                                                       → P2P to ip_address:Port

T11  heartbeat (NumPlayers\2) ─▶  (updates entry)
      ... ~30s intervals ...
T12  heartbeat\...\end\ ──────▶  (keepalive)
T13  TCP FIN ──────────────────▶  (removes server)
```

### 11.2 Replacement Server Requirements

#### Must Implement (MVP)

1. TCP listener on port 10111
2. `\secure\`/`\validate\` challenge handshake (fixed key acceptable)
3. `\query\` handler returning server list in `\key\value\end\` format
4. Heartbeat registration storing all game properties
5. Heartbeat timeout/expiry (60 seconds recommended)
6. NAT-aware IP recording (use TCP source address)
7. Server removal on TCP disconnect

#### Should Implement

8. Friend system message routing (`\friend\chat\`, `\friend\chatbcast\`)
9. `\echo\` for ping measurement
10. UDP listener on port 10111 (fallback)

#### Can Defer

11. Full friend presence system (`\CHECK\`, `\QUERRY\`, buddy codes)
12. Competition class filtering
13. Direct server query proxying (`\info\`, `\rules\`, `\players\`, `\status\`)

### 11.3 Binary String Offsets

Key string locations in `tp_win32.exe` for verification:

| Offset | String | Context |
|--------|--------|---------|
| 3597820 | `heartbeat` | Heartbeat keyword |
| 3598168 | `Senario` | Scenario field (misspelled) |
| 3598200 | `localhost:10111` | Default master server address |
| 3598220 | `testkey` | Development challenge key |
| 3598228 | `Game Server` | AppSettings.ini config key |
| 3598728 | `\gamemode\open\end\` | Heartbeat payload example |
| 3598748 | `\query\0\gamename\` | Server list query template |
| 3598768 | `\end\` | Packet terminator |
| 3598776 | `\validate\` | Challenge response |
| 3598820 | `\secure\` | Challenge packet |
| 3598848 | `game_remotelist.h` | ImagineeringGameMatching source |

### 11.4 Game UI Screen Flow

```
Main Menu
  └── Multiplayer
        └── LAN / Internet Selection
              ├── LAN → broadcast discovery (no master server)
              └── Internet → InternetGetConnectedState check
                    ├── No connection → "Error No Internet Connection"
                    └── Connected → TCP to master server
                          ├── Fails → "Error Matching Server"
                          └── Success → Server Browser
                                ├── Join → P2P connection
                                └── Create → heartbeat registration
```

### 11.5 Error Screens

| Screen | Trigger |
|--------|---------|
| Error No Internet Connection | `InternetGetConnectedState` returns false |
| Error Matching Server | Cannot connect to master server on port 10111 |
| Connection Failed Different Versions | `HostVersion` mismatch |
| Connection Failed Game Full | `NumPlayers >= MaxPlayers` |
| Connection Failed Private Game | `FriendsOnly = 1` and not friends |
| Connection Failed Game Started | Game already in progress |
| Connection Failed Bad Game Data | Data mismatch / corruption |
| Connection Lost | P2P connection dropped |
| Connection Lost Kicked | Kicked by host |
