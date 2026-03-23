# Subtask 2-4: Server Registration (Heartbeat) & Server List Query/Response Flows

## Overview

This document details the complete handshake sequences for server registration (heartbeat)
and server list querying in Treasure Planet: Battle at Procyon's master server protocol.
All communication occurs over TCP on port 10111 using the `ImagineeringGameMatching`
GameSpy-compatible library with `\end\` as the packet terminator.

---

## 1. Connection Establishment & Authentication Handshake

Both game hosts and browsing clients follow the same initial handshake before any
protocol-specific messages are exchanged.

```
┌──────────┐                          ┌───────────────┐
│  Client   │                          │ Master Server │
│ (or Host) │                          │  port 10111   │
└─────┬─────┘                          └───────┬───────┘
      │                                        │
      │  ──── TCP SYN ──────────────────────▶  │  Step 1: TCP connect
      │  ◀─── TCP SYN-ACK ─────────────────── │
      │  ──── TCP ACK ──────────────────────▶  │
      │                                        │
      │  ◀─── \secure\<challenge_key>\end\ ──  │  Step 2: Server sends challenge
      │                                        │
      │  ──── \validate\<response>\end\ ────▶  │  Step 3: Client sends validation
      │                                        │
      │        (authenticated session)         │  Step 4: Ready for queries/heartbeats
      │                                        │
```

### Challenge Details

| Field | Value | Notes |
|-------|-------|-------|
| Challenge key | Server-generated string | `"testkey"` found at binary offset 3598220 (dev key) |
| Validation response | Client-computed string | Deterministic function of challenge key |

**Implementation Note for Replacement Server**: The original validation algorithm is
compiled into the client binary. The simplest approach is to:
1. Send a fixed/known challenge key (e.g., `"testkey"`)
2. Accept any `\validate\` response (since we control the server)
3. OR reverse-engineer the validation function to verify properly

The client will always send `\validate\` after receiving `\secure\` — the handshake
is mandatory before the client sends any other messages.

---

## 2. Server Registration (Heartbeat) Flow

When a player creates an Internet game, the game host connects to the master server
and sends periodic heartbeat messages to maintain its listing.

### 2.1 Initial Registration Handshake

```
┌──────────┐                              ┌───────────────┐
│ Game Host │                              │ Master Server │
└─────┬─────┘                              └───────┬───────┘
      │                                            │
      │  (TCP connection + secure/validate done)   │
      │                                            │
      │  ── heartbeat\10111\gamename\tpbp\     ──▶ │  Step 1: Initial heartbeat
      │     GameName\Jim's Fleet\                  │          (registers server)
      │     NumPlayers\1\MaxPlayers\8\             │
      │     Senario\Procyon\gamemode\open\         │
      │     CompClass\Standard\FriendsOnly\0\      │
      │     FleetSize\5\VicPts\100\                │
      │     HostVersion\1.0\HostCode\ABC123\       │
      │     Port\2302\ip_address\192.168.1.10\     │
      │     ip_port\2302\end\                      │
      │                                            │
      │  (server now appears in server list)       │
      │                                            │
```

### 2.2 Heartbeat Packet Format

```
heartbeat\<query_port>\gamename\<game_id>\<properties...>\end\
```

**Note**: The `heartbeat` prefix follows the GameSpy convention where `heartbeat\<port>`
appears as a raw prefix (not wrapped in leading backslash), followed by standard
backslash-delimited key-value properties.

### 2.3 Heartbeat Properties (Complete)

| Key | Type | Required | Example | Description |
|-----|------|----------|---------|-------------|
| `heartbeat` | int | Yes | `10111` | Query port (prefix field) |
| `gamename` | string | Yes | `tpbp` | Game identifier (constant) |
| `GameName` | string | Yes | `"Jim's Fleet Battle"` | Display name in server browser |
| `gamemode` | string | Yes | `open` | `"open"` = public, `"init"` = initializing |
| `gamever` | string | No | `"1.0"` | Game version string |
| `NumPlayers` | int | Yes | `3` | Current player count |
| `MaxPlayers` | int | Yes | `8` | Maximum player slots |
| `Senario` | string | Yes | `"Procyon"` | Map name (**misspelled — must match exactly**) |
| `CompClass` | string | No | `"Standard"` | Competition class |
| `FriendsOnly` | int | No | `0` | 0 = public, 1 = friends only |
| `FleetSize` | int | No | `5` | Fleet size setting |
| `VicPts` | int | No | `100` | Victory points to win |
| `HostVersion` | string | No | `"1.0"` | Host's game version (for version check) |
| `HostCode` | string | No | `"ABC123"` | Host's buddy/friend code |
| `Port` | int | Yes | `2302` | Game hosting port for P2P connection |
| `port` | int | No | `2302` | Local game port (lowercase variant) |
| `ip_address` | string | Yes | `"192.168.1.10"` | Host's self-reported IP |
| `ip_port` | int | Yes | `2302` | Host's self-reported port |

### 2.4 Heartbeat Interval & Timeout

| Parameter | Value | Notes |
|-----------|-------|-------|
| Heartbeat interval | ~30 seconds (estimated) | Standard GameSpy maximum interval |
| Recommended timeout | 60 seconds | Allows 1 missed heartbeat before removal |
| Connection type | Persistent TCP | Same connection used throughout hosting session |

**No explicit heartbeat interval was found in the binary.** The standard GameSpy
convention is ≤30 seconds. The replacement server should use a 60-second timeout
(2× the expected interval) to allow for network jitter.

### 2.5 Server Deregistration

There are two deregistration mechanisms:

1. **Implicit (timeout-based)**: Host stops sending heartbeats → server times out
   after the configured timeout period → removed from server list.

2. **Implicit (TCP disconnect)**: Host closes TCP connection (game ended, player quit)
   → master server detects closed connection → immediately removes server from list.

**No explicit deregistration packet was found in the binary.** The game relies on
TCP connection closure and heartbeat timeout for cleanup.

### 2.6 Heartbeat Update Flow

Subsequent heartbeats update the existing server entry (not create duplicates):

```
┌──────────┐                              ┌───────────────┐
│ Game Host │                              │ Master Server │
└─────┬─────┘                              └───────┬───────┘
      │                                            │
      │  ── heartbeat\10111\gamename\tpbp\     ──▶ │  Update: player joined
      │     NumPlayers\2\MaxPlayers\8\...\end\     │  (NumPlayers changed 1→2)
      │                                            │
      │         ... ~30 seconds later ...          │
      │                                            │
      │  ── heartbeat\10111\gamename\tpbp\     ──▶ │  Update: map changed
      │     NumPlayers\2\Senario\NewMap\...\end\   │
      │                                            │
```

The master server identifies servers by their TCP connection (or by `ip:port` tuple)
and overwrites the existing entry on each heartbeat.

---

## 3. Server List Query/Response Flow

When a player opens the Internet server browser, the client queries the master server
for available games.

### 3.1 Query Handshake

```
┌──────────────┐                          ┌───────────────┐
│ Browser Client│                          │ Master Server │
└──────┬───────┘                          └───────┬───────┘
       │                                          │
       │  (TCP connection + secure/validate done)  │
       │                                          │
       │  ── \query\0\gamename\tpbp\end\ ──────▶  │  Step 1: Query request
       │                                          │
       │  ◀── \ip\1.2.3.4:2302\                ── │  Step 2: Server list response
       │      hostname\Jim's Fleet\                │          (one or more entries)
       │      NumPlayers\3\MaxPlayers\8\           │
       │      Senario\Procyon\gamemode\open\       │
       │      ...\end\                             │
       │                                          │
       │  (client populates server browser UI)     │
       │                                          │
```

### 3.2 Query Packet Format

```
\query\<sequence>\gamename\<game_id>\end\
```

| Field | Type | Description |
|-------|------|-------------|
| `query` | int | Query sequence number (observed: `0`) |
| `gamename` | string | Game name filter (always `tpbp`) |

**Binary evidence**: `\query\0\gamename\` at offset 3598748.

### 3.3 Server List Response Format

The master server responds with server entries in key-value format:

```
\ip\<address>:<port>\hostname\<name>\NumPlayers\<n>\MaxPlayers\<n>\Senario\<map>\gamemode\<mode>\CompClass\<class>\FriendsOnly\<flag>\FleetSize\<size>\VicPts\<pts>\HostVersion\<ver>\HostCode\<code>\Port\<port>\ip_address\<ip>\ip_port\<port>\end\
```

### 3.4 Response Fields

| Key | Type | Required | Maps to UI | Description |
|-----|------|----------|------------|-------------|
| `ip` | string | Yes | — | `ip:port` for connection routing |
| `hostname` / `GameName` | string | Yes | "Host" column | Server display name |
| `NumPlayers` | int | Yes | "Players" column | Current player count |
| `MaxPlayers` | int | Yes | "Players" column | Max player slots |
| `Senario` | string | Yes | "Map" column | Map name (misspelled) |
| `gamemode` | string | Yes | "Type" column | Game mode |
| `CompClass` | string | No | — | Competition class |
| `FriendsOnly` | int | No | — | Friends-only flag |
| `FleetSize` | int | No | — | Fleet size |
| `VicPts` | int | No | — | Victory points |
| `HostVersion` | string | No | — | For version compatibility check |
| `HostCode` | string | No | — | Host's friend code |
| `Port` | int | Yes | — | P2P game port |
| `ip_address` | string | Yes | — | Host IP for P2P |
| `ip_port` | int | Yes | — | Host port for P2P |

### 3.5 Multiple Server Responses

For multiple servers, entries are sent sequentially on the same TCP connection.
Each entry is terminated by `\end\`. No `\queryid\` pagination was found in the binary.

```
# Two servers in response:
\ip\1.2.3.4:2302\hostname\Server1\NumPlayers\2\...\end\
\ip\5.6.7.8:2302\hostname\Server2\NumPlayers\4\...\end\
```

An empty server list likely results in no response data (or a single `\end\`).

### 3.6 Refresh Flow

When the player clicks "Refresh" in the server browser, the client sends another
`\query\` on the existing TCP connection:

```
Client ── \query\0\gamename\tpbp\end\ ──▶ Master Server
Client ◀── (updated server list)        ── Master Server
```

---

## 4. Direct Server Queries (Client → Game Host)

After receiving the server list, the client may query individual game hosts directly
for detailed info (ping measurement, detailed player lists, etc.):

| Query | Packet | Response |
|-------|--------|----------|
| `info` | `\info\` | Basic server info |
| `rules` | `\rules\` | Game rule settings |
| `players` | `\players\` | Per-player data with `_N` indexing |
| `status` | `\status\` | Combined info + rules + players |
| `basic` | `\basic\` | Minimal server info |
| `echo` | `\echo\` | Ping/latency measurement |

These queries go **directly to the game host** (using the `ip_address`:`ip_port` from
the server list response), NOT through the master server. The master server only
provides the initial server list.

---

## 5. NAT Considerations

| Aspect | Detail |
|--------|--------|
| Self-reported IP | Host sends `ip_address` and `ip_port` in heartbeat |
| Actual IP | Master server sees TCP source address |
| Recommendation | Use TCP source address as the canonical `ip` field in responses |
| Why | Hosts behind NAT will report private IPs (192.168.x.x) |

The replacement master server should populate the `ip` field in server list responses
with the TCP source address (the host's public/NAT IP), not the self-reported
`ip_address` field.

---

## 6. Complete End-to-End Flow: Host + Browse + Join

```
Time  Game Host                    Master Server               Browser Client
─────────────────────────────────────────────────────────────────────────────
 T0   TCP connect ──────────────▶
 T1                 ◀── \secure\testkey\end\
 T2   \validate\resp\end\ ─────▶
 T3   heartbeat\10111\gamename\  (registers server)
      tpbp\GameName\My Game\
      NumPlayers\1\...\end\ ──▶

 T4                                                    ◀── TCP connect
 T5                               \secure\testkey\end\ ──▶
 T6                               ◀── \validate\resp\end\
 T7                               ◀── \query\0\gamename\tpbp\end\
 T8                               \ip\<host_ip>:<port>\  ──▶  (receives list)
                                  hostname\My Game\
                                  NumPlayers\1\...\end\

 T9                                                    Client displays server
                                                       in browser UI

T10                                                    User clicks "Join"
                                                       → P2P connection to
                                                       host via ip_address:Port

T11  (heartbeat update)
     NumPlayers\2\...\end\ ────▶  (updates entry)

     ... ~30s intervals ...

T12  heartbeat\...\end\ ────────▶  (keepalive)

T13  (game ends, host quits)
     TCP FIN ───────────────────▶  (removes server)
```

---

## 7. Summary of Key Implementation Requirements

### For the Replacement Master Server:

1. **TCP listener on port 10111**
2. **On new connection**: immediately send `\secure\<key>\end\`
3. **Expect**: `\validate\<response>\end\` from client
4. **Handle `heartbeat\...\end\`**: register/update server entry keyed by connection
5. **Handle `\query\...\end\`**: respond with all registered servers in key-value format
6. **On TCP disconnect**: remove associated server entry (if host)
7. **Heartbeat timeout**: remove servers after 60s of no heartbeat
8. **NAT-aware IP**: use TCP source address for `ip` field, not self-reported `ip_address`
9. **Packet terminator**: `\end\` (NOT `\final\`)
10. **Field spelling**: `Senario` (NOT `Scenario`), `QUERRY` (NOT `QUERY` for friend system)

### What's NOT Needed:

- No DirectPlay handling (game uses custom Winsock2 P2P)
- No UDP master server listener (TCP is primary; UDP only for LAN broadcast)
- No explicit deregistration packet (TCP close + timeout suffice)
- No `\queryid\` pagination (not found in binary)

## Method

Analysis synthesized from:
- Subtask 2-1: Confirmed no DirectPlay, custom Winsock2 networking
- Subtask 2-2: Mapped Internet vs LAN code paths, identified all heartbeat properties
- Subtask 2-3: Documented complete protocol format, challenge/validate handshake
- Binary string offsets: heartbeat (3597820), query template (3598748), secure (3598820)
- GameSpy protocol conventions for heartbeat interval/timeout estimation
- TCP connection lifecycle analysis from Socket_TCP class in binary
