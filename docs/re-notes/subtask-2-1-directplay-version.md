# Subtask 2-1: DirectPlay Version Identification

## Conclusion

**The game does NOT use Microsoft DirectPlay (neither DP4 nor DP8).** It uses a custom
networking layer built directly on Winsock2 (`ws2_32.dll`) with a GameSpy-style master
server protocol.

## Evidence

### 1. DLL Import Analysis

The PE import table contains **no DirectPlay DLLs**:

- ❌ `dplayx.dll` (DirectPlay 4) — NOT present
- ❌ `dpnet.dll` (DirectPlay 8) — NOT present
- ❌ `dpnaddr.dll` (DirectPlay 8 addressing) — NOT present
- ❌ `dpnhpast.dll` (DirectPlay NAT helper) — NOT present
- ❌ `dpvoice.dll` (DirectPlay Voice) — NOT present

**Networking-relevant imports found:**
- ✅ `ws2_32.dll` / `WS2_32.dll` — Winsock2 (raw socket API)
- ✅ `ole32.dll` — COM support (CoCreateInstance present, but NOT for DirectPlay)
- ✅ `wininet.dll` / `WININET.dll` — WinINet (InternetGetConnectedState for connectivity check)

### 2. COM CLSID Search

Binary byte-pattern search for known DirectPlay CLSIDs:

- ❌ `CLSID_DirectPlay` (DP4: `{0286FE17-...}`) — first DWORD `0x0286FE17` NOT found
- ❌ `CLSID_DirectPlay8Peer` (`{EBFE7BA0-...}`) — first DWORD `0xEBFE7BA0` NOT found
- ❌ `CLSID_DirectPlay8Client` (`{743F1DC6-...}`) — NOT found
- ❌ `CLSID_DirectPlay8Server` (`{DA825E40-...}`) — NOT found
- ❌ `CLSID_DirectPlay8Address` (`{349B2980-...}`) — NOT found

### 3. String Evidence

**DirectPlay-related strings found (misleading names — internal engine labels):**
- `DirectPlay:` — log/debug label prefix, NOT an API reference
- `DirectPlayFrameInfo` — RTTI: `.?AUDirectPlayFrameInfo@CompleteFrameInfo@StatisticsProfiler@Engine@@`
  - This is a statistics profiler struct in the engine, named "DirectPlay" as an internal
    term for their custom P2P protocol, not Microsoft's DirectPlay API

**No DirectPlay API function names found:**
- ❌ `DirectPlayCreate`, `DirectPlayLobbyCreate`
- ❌ `DirectPlay8Create`
- ❌ `EnumSessions`, `EnumServiceProviders`
- ❌ `DPN_`, `DPNID`, `DPL_`
- ❌ `IDirectPlay4`, `IDirectPlay8`

### 4. Custom Networking Classes (RTTI Evidence)

The game implements its own networking stack:
- `Socket_Address` — address abstraction
- `Socket_IP` — IP socket base
- `Socket_TCP` — TCP socket wrapper
- `Socket_UDP_Incoming` — UDP receive socket
- `Socket_UDP_Outgoing` — UDP send socket
- `PeerImpl@Engine` / `Peer@Engine` — custom P2P peer implementation

Source file paths confirm custom networking:
- `CodeSource/Engine/Network/Peer.cpp`
- `CodeSource/Engine/Network/Commands/CommandSystem.cpp`
- `CodeSource/Engine/Network/Commands/CommandFactory.cpp`
- `CodeSource/TP/Network/GameHost_TP.cpp`
- `CodeSource/TP/Network/FriendChat_TP.cpp`
- `CodeSource/TP/Network/CommandSystemSetup_TP.cpp`

### 5. Protocol Evidence — GameSpy-Style

The binary contains GameSpy master server protocol strings:
- `\query\0\gamename\` — standard GameSpy query format
- `\gamename\` — game name field
- `\gamemode\open\end\` — gamemode field with end delimiter
- `\end\` — response terminator
- `\friend\chatbcast\who\` — friend chat broadcast
- `\friend\chat\who\` — friend direct chat
- `\chatname\0\KEY\` — chat name key
- `heartbeat` — heartbeat string
- `gamename`, `GameName`, `NumPlayers`, `MaxPlayers`, `gamemode`

### 6. DirectX Version Context

The game uses DirectX 8 era components:
- `d3d8.dll` — Direct3D 8
- `dinput8.dll` — DirectInput 8
- `dsound.dll` — DirectSound
- `ddraw.dll` — DirectDraw

This is consistent with a 2002 release that would typically use DirectPlay 8, but the
developers chose a custom Winsock2+GameSpy approach instead.

## Impact on Master Server Implementation

1. **No DirectPlay protocol handling needed** — the master server does NOT need to
   implement any DirectPlay enumeration or session management
2. **Pure GameSpy-style protocol** — the master server communicates using backslash-delimited
   key-value pairs over UDP/TCP on port 10111
3. **Custom P2P** — game-to-game connections use the custom `Peer` system over raw
   Winsock2 sockets, separate from the master server protocol
4. **Friend/chat system** uses the same GameSpy-style backslash protocol

## Method

Analysis performed using:
- PE import table parsing via string extraction from binary
- ASCII string extraction with pattern matching
- Binary byte-pattern search for known DirectPlay COM CLSIDs
- RTTI class name analysis for networking-related classes
