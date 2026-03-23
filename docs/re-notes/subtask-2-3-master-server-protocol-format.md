# Subtask 2-3: Complete Master Server Protocol Format

## Overview

Treasure Planet: Battle at Procyon uses a **custom GameSpy-compatible protocol** implemented
via the `ImagineeringGameMatching` 3rd-party library (NOT the official GameSpy SDK). The
protocol communicates over port 10111 using backslash-delimited key-value pairs with `\end\`
as the packet terminator.

---

## 1. Packet Format

### General Structure

```
\key1\value1\key2\value2\...\end\
```

- **Delimiter**: Backslash `\` (0x5C)
- **Key-value pairs**: Alternating keys and values separated by backslashes
- **Terminator**: `\end\` (NOT `\final\` as in standard GameSpy)
- **Encoding**: ASCII (game predates widespread Unicode in GameSpy implementations)
- **Empty values**: Represented as `\key\\` (two consecutive backslashes)

### Parsing Rules

1. Split on `\` (backslash)
2. Discard empty strings from leading/trailing delimiters
3. Pair up alternating tokens as key→value
4. Stop processing when `end` is encountered as a key
5. All keys are case-sensitive (mix of lowercase and PascalCase observed)

### Example Packets

```
# Heartbeat with game properties
\heartbeat\10111\gamename\tpbp\gamemode\open\end\

# Server list query
\query\0\gamename\tpbp\end\

# Challenge from master server
\secure\ABCDEF\end\

# Validation response from client
\validate\XYZRESPONSE\end\

# Server info response
\hostname\MyGame\numplayers\4\maxplayers\8\Senario\Map01\gamemode\open\end\
```

---

## 2. Connection Handshake

The master server implements a challenge/response authentication before allowing queries:

```
Client ──TCP connect──▶ Master Server (port 10111)
Client ◀──\secure\<challenge_key>\──  Master Server
Client ──\validate\<response>\──▶     Master Server
Client ──(queries/heartbeats)──▶      Master Server
```

### Fields

| Step | Direction | Packet | Description |
|------|-----------|--------|-------------|
| 1 | S→C | `\secure\<key>\` | Master sends a challenge key string |
| 2 | C→S | `\validate\<response>\` | Client sends computed validation response |

**Note**: The `"testkey"` string found at offset 3598220 near the default server address
may be a development-time challenge key. For the replacement server, the challenge can
be simplified or use a fixed key since the original validation algorithm in the client
is deterministic.

---

## 3. Message Types

### 3.1 Heartbeat (Host → Master)

Sent by game hosts to register/maintain their server listing.

```
heartbeat\<port>\gamename\<game_name>\gamemode\<mode>\end\
```

**Note**: The heartbeat string may be sent as a raw prefix (not backslash-wrapped) followed
by the port number, then backslash-delimited properties. This matches the GameSpy heartbeat
convention: `heartbeat\<queryport>\...`

**Heartbeat Properties (from GameHost_TP.cpp):**

| Key | Type | Description | Example |
|-----|------|-------------|---------|
| `heartbeat` | int | Query port number (prefix) | `10111` |
| `gamename` | string | Game identifier | `tpbp` |
| `GameName` | string | Display name of the session | `"Jim's Fleet Battle"` |
| `gamemode` | string | Access mode | `open`, `init` |
| `gamever` | string | Game version string | `"1.0"` |
| `NumPlayers` | int | Current player count | `3` |
| `MaxPlayers` | int | Maximum players allowed | `8` |
| `Senario` | string | Map/scenario name (**misspelled**) | `"Procyon"` |
| `CompClass` | string | Competition class | TBD |
| `FriendsOnly` | bool/int | Friends-only flag | `0` or `1` |
| `FleetSize` | int | Fleet size setting | `5` |
| `VicPts` | int | Victory points to win | `100` |
| `HostVersion` | string | Host game version | `"1.0"` |
| `HostCode` | string | Host's friend/buddy code | `"ABC123"` |
| `Port` | int | Game hosting port | `2302` |
| `ip_address` | string | Host IP address | `"192.168.1.10"` |
| `ip_port` | int | Host IP port | `2302` |
| `port` | int | Local game port (lowercase) | `2302` |

**CRITICAL**: The field `Senario` is intentionally misspelled in the binary. The replacement
server MUST use this exact spelling.

### 3.2 Server List Query (Client → Master)

Sent by clients to request the list of available game servers.

```
\query\0\gamename\<game_name>\end\
```

| Key | Type | Description |
|-----|------|-------------|
| `query` | int | Query type/sequence (observed: `0`) |
| `gamename` | string | Game name filter |

### 3.3 Direct Server Queries (Client → Host)

Standard GameSpy query types for querying individual game servers directly:

| Query | Packet | Response Contains |
|-------|--------|-------------------|
| `info` | `\info\` | Basic server info: hostname, hostport, mapname, gametype, numplayers, maxplayers |
| `rules` | `\rules\` | Server rule settings: CompClass, FleetSize, VicPts, FriendsOnly |
| `players` | `\players\` | Per-player data with `_N` suffix indexing |
| `status` | `\status\` | Combined info + rules + players |
| `basic` | `\basic\` | Minimal server info |
| `echo` | `\echo\` | Echo/ping response for latency measurement |

### 3.4 Friend System Messages (Client ↔ Master)

The friend/chat system routes through the same master server connection:

| Message | Packet | Description |
|---------|--------|-------------|
| Friend check | `\CHECK\` | Check friend online status |
| Friend query | `\QUERRY\` | Query friend info (misspelled) |
| Direct chat | `\friend\chat\who\<target>\what\<message>\end\` | Send direct message |
| Chat broadcast | `\friend\chatbcast\who\<target>\what\<message>\end\` | Broadcast message |
| App request | `\APPL\` | Application-level friend request |
| Chat name | `\chatname\0\KEY\` | Set chat identity |

Additional friend fields:
- `\name\<player_name>` — Player name parameter
- `\PORT\<port>` — Port for direct connection
- `app$resp` — Application response type
- `app$echo` — Application echo type

---

## 4. Server List Response Format (Master → Client)

The master server responds to `\query\` requests with server entries in key-value format:

```
\ip\<ip>:<port>\hostname\<name>\numplayers\<n>\maxplayers\<n>\Senario\<map>\gamemode\<mode>\CompClass\<class>\FriendsOnly\<flag>\FleetSize\<size>\VicPts\<pts>\HostVersion\<ver>\HostCode\<code>\Port\<port>\ip_address\<ip>\ip_port\<port>\end\
```

For multiple servers, entries are concatenated or sent as separate response packets.

### Response Fields

| Key | Type | Required | Description |
|-----|------|----------|-------------|
| `ip` | string | Yes | Server address as `ip:port` (for client connection) |
| `hostname` / `GameName` | string | Yes | Display name shown in server browser "Host" column |
| `numplayers` / `NumPlayers` | int | Yes | Current players — "Players" column |
| `maxplayers` / `MaxPlayers` | int | Yes | Max player slots |
| `Senario` | string | Yes | Map name — "Map" column (misspelled) |
| `gamemode` | string | Yes | Game mode — "Type" column |
| `CompClass` | string | No | Competition class |
| `FriendsOnly` | int | No | 1 = friends only |
| `FleetSize` | int | No | Fleet size setting |
| `VicPts` | int | No | Victory points |
| `HostVersion` | string | No | Host game version (for version check) |
| `HostCode` | string | No | Host's buddy code (for friend system) |
| `Port` | int | Yes | Game hosting port for P2P connection |
| `ip_address` | string | Yes | Host IP for P2P connection |
| `ip_port` | int | Yes | Host port for P2P connection |

### Multi-Part Responses

Standard GameSpy uses `\queryid\N.M\` for pagination. This game MAY support it given the
GameSpy-compatible library, but no direct evidence of `\queryid\` was found in the binary.
The replacement server should support it defensively but may not need it for small server lists.

---

## 5. Transport Layer

### Protocol: TCP (primary for master server)

Based on evidence:
- `Socket_TCP` class exists in the binary alongside `Socket_UDP_Incoming`/`Socket_UDP_Outgoing`
- The challenge/validate handshake implies a persistent connection (TCP)
- Standard GameSpy master servers use TCP for client→master queries
- UDP is used for LAN broadcast (255.255.255.255) and game-to-game P2P traffic

**Recommended implementation**: TCP on port 10111 for master server, with UDP fallback if
TCP doesn't work with the client.

### Connection Lifecycle

```
1. Client opens TCP connection to master server on port 10111
2. Master sends \secure\<challenge>\ immediately
3. Client responds with \validate\<response>\
4. Client sends queries (\query\, friend commands, etc.)
5. Master responds to each query
6. Connection remains open for duration of browsing/hosting
7. Client closes connection on exit
```

### Heartbeat Transport

Game hosts likely use the same TCP connection for heartbeats, OR may use UDP heartbeats
as in standard GameSpy. The replacement server should listen on both TCP and UDP on port
10111 to handle either case.

---

## 6. Server Browser UI Field Mapping

From `English_GameStrings.txt` and binary string analysis:

| UI Column | Protocol Key | String ID |
|-----------|-------------|-----------|
| Host | `GameName` / `hostname` | `IDGS_TPFRONTENDTEXT01_SERVER_HOSTNAME` |
| Type | `gamemode` | `IDGS_TPFRONTENDTEXT01_SERVER_GAME_TYPE` |
| Map | `Senario` | `IDGS_TPFRONTENDTEXT01_SERVER_MAPNAME` |
| Players | `NumPlayers`/`MaxPlayers` | `IDGS_TPFRONTENDTEXT01_SERVER_PLAYER_NUMBER` |
| Ping | (calculated) | `IDGS_TPFRONTENDTEXT01_PING` |

---

## 7. Key Differences from Standard GameSpy

| Feature | Standard GameSpy | This Game |
|---------|-----------------|-----------|
| Packet terminator | `\final\` | `\end\` |
| SDK | Official GameSpy SDK | `ImagineeringGameMatching` (3rd-party compatible) |
| Scenario field | `mapname` | `Senario` (misspelled) |
| Friend query | N/A | `\QUERRY\` (misspelled) |
| Networking | DirectPlay or GameSpy transport | Custom Winsock2 (`ws2_32.dll`) |
| P2P | DirectPlay sessions | Custom `PeerImpl` over raw sockets |

---

## 8. Binary Offset Reference

Key string locations in `tp_win32.exe` for verification:

| Offset | String | Context |
|--------|--------|---------|
| 3598200 | `localhost:10111` | Default master server address |
| 3598220 | `testkey` | Development challenge key |
| 3598228 | `Game Server` | AppSettings.ini config key |
| 3598728 | `\gamemode\open\end\` | Heartbeat payload example |
| 3598748 | `\query\0\gamename\` | Server list query template |
| 3598768 | `\end\` | Packet terminator |
| 3598776 | `\validate\` | Challenge response |
| 3598812 | `secure` | Challenge keyword |
| 3598820 | `\secure\` | Challenge packet |
| 3597820 | `heartbeat` | Heartbeat keyword |
| 3598168 | `Senario` | Scenario field (misspelled) |
| 3598848 | `game_remotelist.h` | ImagineeringGameMatching source |

---

## 9. Implementation Priorities for Replacement Server

### Must Implement (MVP)
1. TCP listener on port 10111
2. `\secure\`/`\validate\` challenge handshake (can use fixed/simple key)
3. `\query\` handler returning server list in `\key\value\end\` format
4. Heartbeat registration storing all game properties
5. Heartbeat timeout/expiry (recommended: 60s)
6. NAT-aware IP recording (use TCP source address, not self-reported `ip_address`)

### Should Implement
7. UDP listener on port 10111 (fallback)
8. Friend system message routing (`\friend\chat\`, `\friend\chatbcast\`)
9. Individual server query proxying (`\info\`, `\rules\`, `\players\`, `\status\`)
10. `\echo\` for ping measurement

### Can Defer
11. `\queryid\` pagination (unlikely needed with small server counts)
12. Full friend presence system (`\CHECK\`, `\QUERRY\`, buddy codes)
13. Competition class filtering

## Method

Analysis synthesized from:
- Subtask 2-1: DLL import analysis, RTTI class analysis, COM CLSID search
- Subtask 2-2: String extraction with offset mapping, config flow tracing, screen navigation mapping
- GameSpy protocol documentation cross-reference
- ImagineeringGameMatching library string pattern analysis
