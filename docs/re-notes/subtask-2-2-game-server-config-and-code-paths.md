# Subtask 2-2: Game Server Config, Port 10111, and Internet vs LAN Code Paths

## Conclusion

**Port 10111 is the master/discovery server port** — used for GameSpy-style game matching
(server registration, server list queries, friend chat). It is NOT the game hosting port.
The game uses a **custom GameSpy-compatible protocol** via the `ImagineeringGameMatching`
3rd-party library. Internet and LAN code paths diverge based on the `IsLAN` flag, with
LAN using broadcast (255.255.255.255) and Internet using the configured master server.

## Evidence

### 1. "Game Server" Config String (Offset 3598228)

The string `"Game Server"` at binary offset 3598228 is the INI key used to read the
master server address from `AppSettings.ini`. The default value `"localhost:10111"` is
stored immediately before it at offset 3598200.

**AppSettings.ini (original shipping config):**
```ini
Game Server: tp.disney.go.com:10111
Game Port: -1 // -1 for auto
```

**Key finding:** `"Game Server"` points to the **master/matchmaking server** (originally
Disney's GameSpy-compatible server at `tp.disney.go.com`). `"Game Port"` at offset
3670840 is a separate config for the local game hosting port (with `-1` meaning auto-assign).

### 2. Port 10111 Usage — Master Server Discovery

Port 10111 is exclusively the master server port, confirmed by:

1. **Config separation**: `Game Server: tp.disney.go.com:10111` (master) vs `Game Port: -1` (local game hosting)
2. **Format string**: `"%s:%d"` at offset 3598988 — used to compose `address:port` for master server connection
3. **Default fallback**: `"localhost:10111"` hardcoded at offset 3598200 as the default when config is missing
4. **`"testkey"` at offset 3598220** — immediately after the default address, likely a development/test validation key

The master server handles:
- Server list queries from browsing clients
- Heartbeat registration from game hosts
- Friend system chat routing
- GameSpy-style challenge/validate handshake

### 3. GameHost_TP.cpp — Query Handler (Offsets 3597728-3597992)

The source file `CodeSource/TP/Network/GameHost_TP.cpp` contains the game hosting logic.
String analysis reveals the GameSpy query protocol implementation:

**Query types handled (standard GameSpy query protocol):**
| Offset | String | Purpose |
|--------|--------|---------|
| 3597728 | `" Got Other Query [%s]"` | Unknown/unhandled query fallback |
| 3597752 | `" Got Info Query "` | `\info\` query → basic server info |
| 3597772 | `" Got Rule Query "` | `\rules\` query → game rules/settings |
| 3597800 | `" Got PLayer Query "` | `\players\` query → player list |
| 3597896 | `"init"` | Initialization command |
| 3597904 | `"open"` | Open/available status |
| 3597924 | `"status"` | `\status\` query → combined info+rules+players |
| 3597932 | `"players"` | Players query identifier |
| 3597940 | `"rules"` | Rules query identifier |
| 3597948 | `"info"` | Info query identifier |
| 3597956 | `"basic"` | Basic query identifier |
| 3597964 | `"echo"` | Echo/ping command |

**Server properties reported to master server:**
| Offset | Key | Description |
|--------|-----|-------------|
| 3597820 | `heartbeat` | Heartbeat registration string |
| 3597832 | `gamemode` | Game mode (open, friends-only, etc.) |
| 3597844 | `gamever` | Game version string |
| 3597852 | `gamename` | Game name identifier |
| 3597916 | `port` | Local game port |
| 3597972 | `ip_address` | Host IP address |
| 3597984 | `ip_port` | Host IP port |
| 3598072 | `CompClass` | Competition class |
| 3598084 | `FriendsOnly` | Friends-only flag |
| 3598096 | `FleetSize` | Fleet size setting |
| 3598108 | `VicPts` | Victory points |
| 3598116 | `HostVersion` | Host game version |
| 3598128 | `HostCode` | Host's friend/buddy code |
| 3598140 | `NumPlayers` | Current player count |
| 3598152 | `MaxPlayers` | Maximum players |
| 3598168 | `Senario` | Scenario/map name (note: misspelled "Scenario") |
| 3598176 | `Port` | Game port |
| 3598188 | `GameName` | Display name of the game session |

### 4. Internet vs LAN Code Path Divergence

**`IsLAN` flag at offset 3597792:**

The `IsLAN` flag is the key divergence point between Internet and LAN code paths. It
appears in `GameHost_TP.cpp` right between the query handler debug strings and the
heartbeat/protocol strings, indicating it's checked within the game hosting initialization.

**LAN path indicators:**
- `" Received Lan BroadCast From %s   [%s]  Type[%d]"` (offset 3598324) — LAN uses UDP broadcast
- `"255.255.255.255"` (offset 3598972) — LAN broadcast address for server discovery
- `"Error No LAN Connection"` screen (offset 3609044) — LAN-specific error
- `"Multiplayer Lan Screen"` (offset 3607728) — LAN-only screen

**Internet path indicators:**
- `"Game Server: tp.disney.go.com:10111"` — connects to master server
- `"Error No Internet Connection"` screen (offset 3609068) — Internet-specific error
- `"Error Matching Server"` screen (offset 3609020) — master server connection failure
- `InternetGetConnectedState` (offsets 3978910, 4729170) — WinINet API to check connectivity
- `"Multiplayer Lan Internet Screen"` (offset 3607804) — combined LAN/Internet selection

**Code path flow:**
```
Multiplayer Menu
  ├── "Multiplayer Lan Internet Screen" (LAN/Internet selection)
  │     ├── LAN → "Multiplayer Lan Screen" → broadcast to 255.255.255.255
  │     └── Internet → InternetGetConnectedState check
  │           ├── No connection → "Error No Internet Connection"
  │           └── Connected → connect to Game Server (tp.disney.go.com:10111)
  │                 ├── Connection fails → "Error Matching Server"
  │                 └── Success → "Multiplayer Game Selection" (server browser)
  │
  ├── "Create Network Game Screen" (create/host game)
  │     └── If Internet: sends heartbeat to master server
  │
  └── "Multiplayer Game Selection" (browse/join)
        └── Queries master server for server list
```

### 5. GameSpy Protocol Implementation — ImagineeringGameMatching

The game uses a **3rd-party GameSpy-compatible library** called `ImagineeringGameMatching`
(source at `CodeSource/TP/3rdParty/ImagineeringGameMatching/gameclient/game_remotelist.h`,
offset 3598848). This is NOT the official GameSpy SDK but a compatible custom implementation.

**Protocol strings from the library:**

| Offset | String | Purpose |
|--------|--------|---------|
| 3598728 | `\gamemode\open\end\` | Heartbeat payload: gamemode=open, terminated by \end\ |
| 3598748 | `\query\0\gamename\` | Server list query with gamename filter |
| 3598768 | `\end\` | Packet terminator (NOT `\final\` like standard GameSpy!) |
| 3598776 | `\validate\` | Challenge-response validation |
| 3598788 | `\gamever\` | Game version field |
| 3598800 | `\gamename\` | Game name field |
| 3598812 | `secure` | Secure challenge key |
| 3598820 | `\secure\` | Secure validation field |
| 3598832 | `qAddress` | Query address tracking |

**CRITICAL FINDING: Packet terminator is `\end\` NOT `\final\`**

Unlike standard GameSpy protocol which uses `\final\` as the packet terminator, this
game's implementation uses `\end\` as the terminator. This is evident from:
- `\gamemode\open\end\` — heartbeat packet with `\end\` terminator
- `\end\` appearing standalone (offset 3598768)
- No `\final\` string found anywhere in the binary

### 6. Challenge/Validate Handshake

The presence of `\secure\` (offset 3598820) and `\validate\` (offset 3598776) confirms
the game implements a **GameSpy-style challenge/response authentication**:

1. Client connects to master server
2. Master sends `\secure\<challenge_key>\`
3. Client responds with `\validate\<response>\`
4. After validation, client can query server lists

The `"testkey"` string at offset 3598220 near the default server address may be a
development-time challenge key or API key.

### 7. Friend System — Uses Same Master Server Protocol

Friend chat uses the same GameSpy-style protocol on the master server:

| Offset | String | Purpose |
|--------|--------|---------|
| 3598628 | `\friend\chatbcast\who\` | Friend chat broadcast |
| 3598688 | `\friend\chat\who\` | Friend direct message |
| 3598588 | `\chatname\0\KEY\` | Chat name key |
| 3598548 | `\CHECK\` | Friend check command |
| 3598556 | `\QUERRY\` | Friend query (note: misspelled) |
| 3598568 | `\name\%s` | Name parameter |
| 3598580 | `\APPL\` | Application command |
| 3598672 | `\PORT\` | Port parameter |
| 3598680 | `\what\` | What parameter |
| 3598456 | `chatbcast` | Chat broadcast type |
| 3598468 | `app$resp` | Application response |
| 3598508 | `app$echo` | Application echo |

Source: `CodeSource/TP/Network/FriendChat_TP.cpp` (offset 3598240)

The friend system uses a combination of:
- **Buddy Code** / **Buddy Name** (offsets 3606284, 3606296) — stored in player profile
- **Player Code** / **Player Name** (offsets 3606308, 3606320)
- Master server routes friend chat messages between connected clients

### 8. Socket API Usage

The game imports from `ws2_32.dll` (Winsock2) for all networking. Key socket operations
are handled through the custom socket classes identified in subtask 2-1:
- `Socket_UDP_Incoming` — receives UDP data (server discovery, game data)
- `Socket_UDP_Outgoing` — sends UDP data (heartbeats, queries)
- `Socket_TCP` — TCP connections (likely used for master server persistent connection)
- `Socket_IP` — IP-level socket abstraction

The `" Setting Port = %d "` debug string (offset 3597864) in GameHost_TP.cpp indicates
the port is dynamically set during game hosting initialization.

### 9. Network Connection Flow

**Internet game hosting flow:**
1. Game reads `"Game Server"` from AppSettings.ini → gets `tp.disney.go.com:10111`
2. `InternetGetConnectedState` check → verify Internet connectivity
3. Resolves hostname, connects to master server on port 10111
4. Master sends `\secure\<key>\` challenge
5. Client responds with `\validate\<response>\`
6. Host sends heartbeat: `heartbeat` with game properties (GameName, NumPlayers, MaxPlayers, Senario, gamemode, etc.)
7. Heartbeat includes `\gamemode\open\end\` (or friends-only, etc.)
8. Periodic heartbeats maintain registration

**Internet game browsing flow:**
1. Client connects to master server (same `Game Server` config)
2. Challenge/validate handshake
3. Client sends query: `\query\0\gamename\<game_name>\`
4. Master responds with server list using `\key\value\` pairs terminated by `\end\`
5. Client can also query individual servers: `\info\`, `\rules\`, `\players\`, `\status\`

**LAN flow (for comparison):**
1. `IsLAN = true` — skips master server connection entirely
2. Broadcasts to `255.255.255.255` for server discovery
3. Direct peer-to-peer connection

### 10. Screen Navigation Map

```
Main Menu
  └── Multiplayer
        └── "Multiplayer Lan Internet Screen" (LAN/Internet choice)
              ├── LAN → "Multiplayer Lan Screen"
              │     └── "Multiplayer Game Selection" (browse LAN games)
              └── Internet → connectivity check
                    └── "Multiplayer Game Selection" (browse Internet games)
                          ├── Join → "Join Game Lobby" → "Ship Selection Screen"
                          └── Create → "Create Network Game Screen"
                                └── "Host Game Lobby" → "Waiting For Players Screen"
```

**Error screens:**
- `"Error No Internet Connection"` — no Internet detected
- `"Error No LAN Connection"` — no LAN detected
- `"Error Matching Server"` — master server unreachable
- `"Connection Failed Different Versions Screen"` — version mismatch
- `"Connection Failed Game Full Screen"` — game is full
- `"Connection Failed Private Game"` — friends-only/private
- `"Connection Failed Game Started"` — game already started
- `"Connection Failed Bad Game Data Screen"` — data mismatch
- `"Connection Lost Screen"` / `"Connection Lost Kicked Screen"` — disconnection

## Impact on Master Server Implementation

1. **Port 10111 is confirmed as master server** — Assumption #3 from spec VALIDATED
2. **Packet terminator is `\end\` not `\final\`** — CRITICAL difference from standard GameSpy
3. **Challenge/validate handshake is required** — master server must implement `\secure\`/`\validate\`
4. **Server properties are game-specific** — fields like `CompClass`, `FriendsOnly`, `FleetSize`, `VicPts`, `Senario` are custom
5. **Friend system uses the master server** — friend chat/presence must be handled
6. **`ImagineeringGameMatching` library** — custom GameSpy-compatible implementation, not official SDK
7. **LAN path is completely separate** — no master server interaction for LAN games
8. **Query types follow standard GameSpy** — `info`, `rules`, `players`, `status`, `basic`, `echo`

## Method

Analysis performed using:
- Binary string extraction with offset mapping (`grep -boa`)
- String clustering analysis (nearby strings share source file context)
- Cross-reference of config file keys to binary string offsets
- UI screen name analysis for flow mapping
- GameSpy protocol pattern matching against known protocol documentation
- Source file path analysis from debug strings in the binary
