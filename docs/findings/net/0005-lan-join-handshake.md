# Net 0005 — Offline TCP Port-4000 LAN Join Handshake and `.d2s` Transfer

- **Status:** working (inferred from static disassembly across all TCP port-4000 listener/connect, pre-game opcode, `.d2s` upload/save-back, validation/refusal and in-game hand-off paths; Phase 3 live two-client loopback capture will promote to confirmed)
- **Plan:** [0076-lan-wire-framing-and-handshake](../../plans/0076-lan-wire-framing-and-handshake.md) (Phase 2)
- **Subsystem:** `net/framing`
- **Binary:** pinned `Game.exe` 1.14d (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`)
- **Scope guard ([ADR-0042](../../adrs/0042-scope-lan-wire-framing-and-handshake.md)):** strictly offline local TCP/IP game hosting and joining on TCP port `4000` (`0x0FA0`). Battle.net (`gateways.txt`, `realms.bin`, BNCS/MCP), CD-key checks, copy protection, account auth, encryption and Warden are excluded.

## TL;DR

1. **TCP port 4000 only — zero UDP sockets and no LAN discovery probe (`[I]`):** All five genuine `socket()` calls in `Game.exe` create `AF_INET` (`2`) `SOCK_STREAM` (`1`) TCP sockets (`0x0051F417`, `0x0051F759`, `0x0052A6A2`, `0x006C3173`, `0x006C3B77`) `[I]`. When hosting a LAN TCP/IP game (`g_GameType` `6` or `8`), `fn:sub_0044BC30_CltInitNetTransport@0x0044BC30` passes `force_select = 1` into `fn:sub_0052B7A0_NetServerInit@0x0052B7A0` → `fn:sub_006BF760_FogServerCreate@0x006BF760`, which always starts the `select()`-based listener `fn:sub_006C3B50_FogSelectServerStart@0x006C3B50` bound to `INADDR_ANY:4000` with `TCP_NODELAY`, `SO_KEEPALIVE`, `SO_REUSEADDR`, non-blocking `FIONBIO`, and `listen(s, 25)` (never the IOCP `listen(250)` path), caps concurrent clients at `8` (`0x0052B250`), and immediately opens a client TCP connection to the local host via `fn:sub_0052A750_NetClientInit@0x0052A750` `[I]`. Client-side `C2S 0x6A` (`fn:sub_00478010_CltSendGameListQuery6A@0x00478010`) has zero callers in 1.14d, although the server still handles `0x6A` → `S2C 0xB2` (`fn:sub_0052E9B0_SrvHandleGameList6A@0x0052E9B0`) `[I]`.
2. **Pre-game join handshake sequence (`[I]`):** On TCP accept, the server immediately sends uncompressed raw `AF 01` (`fn:sub_0052B720_SrvOnClientConnect@0x0052B720`), which enables client-side S2C Huffman decompression and unblocks `fn:sub_0044BAD0_CltWaitInitAF@0x0044BAD0` (10 s timeout) `[I]`. The host sends 46-byte `C2S 0x67` (`fn:sub_00477CA0_ClientGameCreateMsg@0x00477CA0`) while a remote joiner sends 37-byte `C2S 0x68` (`fn:sub_00477F70_CltSendJoinGame68@0x00477F70`, with `game_token = 1`, `version = 0x0E`, and mode constants `0x2185EDD6`/`0xED5CCC50` and `0x91A519B6`) `[I]`. Immediately after sending `0x67`/`0x68` (before waiting for `S2C 0x01`/`0x02`), both host and joiner upload their `.d2s` file via `C2S 0x6C` (`fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0`) in 255-byte chunks (each carrying a 1-byte uninitialized trailing pad byte, plus a final `total_size % 255` chunk even when `0`, capped at `< 0x2000` bytes on the server) `[I]`.
3. **Server state machine and hand-off to in-game `net/messages` (`[I]`):** Accepting `0x67` or `0x68` creates the client slot (`client->state = 0`), queues `S2C 0x01` (`GameFlags`, 8 B) and `S2C 0x00` (`GameLoading`, 1 B), advances `client->state` to `1` (`fn:sub_005386D0_ClientSetState@0x005386D0`), and queues `S2C 0x02` (`GameLogonSuccess`, 1 B, Huffman-compressed wire `02 5C`) `[I]`. Receiving `S2C 0x02` invokes `fn:sub_0045C910_CltPkt02LoadDone@0x0045C910` → `fn:sub_00477DA0_CltSendEnterGame6B@0x00477DA0` (`C2S 0x6B`, 1 B) `[I]`. On `0x6B`, the server runs `fn:sub_00530190_SrvJoinAct@0x00530190` → `fn:sub_00539760_ClientAddPlayerToGame@0x00539760`, loads and validates the `.d2s` (emitting 5-byte `S2C 0xB4` refusal codes and closing TCP on mismatch or corruption), sends initial player/act state (`S2C 0x5F`, `0x7B`, `0x23`, quests/waypoints/merc, `S2C 0x03` `LoadAct` at `state = 2`, `S2C 0x07`/`0x15`/world sync at `state = 3`), and on the next `fn:sub_0052D440_ClientsRoomSync@0x0052D440` queues `S2C 0x04` (`LoadDone`, 1 B) and sets `client->state = 4`, entering the in-game `net/messages` loop `[I]`.
4. **Periodic and exit `.d2s` save-back (`S2C 0xB3`) and clean leave (`C2S 0x69`) (`[I]`):** In open/LAN games (`game+0x6A` in `{1, 2}`), the host streams updated `.d2s` bytes back to each client via `S2C 0xB3` (`fn:sub_0052E110_SendSaveStreamB3@0x0052E110`), throttled to one `<= 255`-byte chunk every 6 flushes during play and drained completely during `C2S 0x69` (`fn:sub_005303D0_SrvLeaveGame69@0x005303D0`), followed by `S2C 0x05`, `S2C 0x06`, `S2C 0xB0`, a 100 ms sleep (`0x64`), and socket disconnect `[I]`.

## Handshake sequence overview

The diagram illustrates the LAN TCP/IP port-4000 connection, join, `.d2s` upload, in-game hand-off, periodic save-back, and clean leave sequence described in the text below.

```mermaid
sequenceDiagram
    participant C as Joining Client (TCP:ephemeral)
    participant S as Hosting Server (TCP:4000)
    C->>S: TCP connect(host_ip, 4000)
    S-->>C: Raw (uncompressed): S2C 0xAF 0x01 (enable S2C Huffman)
    Note over C,S: Subsequent S2C packets use length header + Huffman, C2S stays raw
    C->>S: C2S 0x68 (37 B) JoinGame [or Host: C2S 0x67 (46 B) CreateGame]
    C->>S: C2S 0x6C (7+chunk_len B, repeated) .d2s upload (<= 255 B chunks + final rem)
    alt Pre-check fails (bad token/version/full/name)
        S-->>C: S2C 0xB4 (5 B, reason 0x06/0x0F/0x10) + disconnect
    else Accepted (client->state = 1)
        S-->>C: S2C 0x01 GameFlags (8 B), S2C 0x00 GameLoading (1 B), S2C 0x02 LoadSuccess (1 B)
        C->>S: C2S 0x6B (1 B) EnterGame
        alt .d2s missing / corrupt / Exp-Classic or HC-SC mismatch
            S-->>C: S2C 0xB4 (5 B, reason 0x0E/0x13..0x18/d2s err) + disconnect
        else Validated
            S-->>C: Initial player state (0x5F/0x7B/0x23/...) + S2C 0x03 LoadAct (state = 2)
            S-->>C: S2C 0x07/0x15/world state (state = 3)
            S-->>C: S2C 0x04 LoadDone (1 B, state = 4 -> in-game net/messages loop)
            loop In-game play (state == 4)
                C->>S: C2S 0x00..0x66 + periodic C2S 0x6D Ping (13 B, every 5 s)
                S-->>C: S2C 0x00..0xAE + S2C 0x8F Pong (33 B) + throttled S2C 0xB3 .d2s chunks
            end
            C->>S: C2S 0x69 (1 B) LeaveGame
            S-->>C: S2C 0x05 UnloadDone + remaining S2C 0xB3 chunks + S2C 0x06 + S2C 0xB0
            Note over S: Sleep(100 ms) then close TCP socket
        end
    end
```

## 1. TCP port-4000 listener and client connect

### 1.1 Transport initialisation (`CltInitNetTransport`)

`fn:sub_0044BC30_CltInitNetTransport@0x0044BC30` switches on `g_GameType` (`0x007A0610`) to decide whether to start a local server and how to initialise the client transport (`0x0044BC30..0x0044BD5F`) `[I]`:

- **LAN TCP/IP Host (`g_GameType == 6` Open/TCP Host, or `8`):**
  1. Calls `fn:sub_0052B7A0_NetServerInit@0x0052B7A0(net_mode = 0, force_select = 1)` (`0x0044BC5E`) `[I]`.
  2. Sets the per-game client cap to `8` (`0x0052B250(8)`) `[I]`.
  3. Starts the local host's own client socket via `fn:sub_0052A750_NetClientInit@0x0052A750(net_mode = 0, host_ip)` (`0x0044BD25`) `[I]`.
- **LAN TCP/IP Joiner (`g_GameType == 7` or `9`):** skips `NetServerInit` and calls `fn:sub_0052A750_NetClientInit@0x0052A750(net_mode = 0, target_ip)` directly `[I]`.
- **Single-player (`g_GameType == 1` or `2`):** passes `net_mode = 1` or `2` so `fn:sub_0052B7E0_NetIsLoopback@0x0052B7E0` returns `1` and bypasses sockets and Huffman compression entirely (see [net/0004](0004-wire-framing-huffman.md) § 5) `[I]`.

### 1.2 Server listener (`FogServerCreate` → `FogSelectServerStart`)

`fn:sub_0052B7A0_NetServerInit@0x0052B7A0` calls `fn:sub_006BF760_FogServerCreate@0x006BF760` with the arguments `(net_mode = 0, worker_count = 3, port = 0x0FA0 /* 4000 */, force_select = 1, frame_cb = fn:sub_0052B100_SrvPacketFrame@0x0052B100, connect_cb = fn:sub_0052B720_SrvOnClientConnect@0x0052B720, disconnect_cb = fn:sub_0052B750_SrvOnClientDisconnect@0x0052B750, loopback_cb = fn:sub_0052B0E0_SrvOnLoopbackSend@0x0052B0E0)` (`0x0052B7A0..0x0052B7DF`) `[I]`.

Inside `fn:sub_006BF760_FogServerCreate@0x006BF760`:

- At `0x006BFA64..0x006BFA72`, because `force_select == 1`, `NetCtx+0x00` (`use_iocp`) is forced to `0`, bypassing the NT IOCP server path (`0x006C3173`/`0x006C321D` with `listen(250)`) and unconditionally calling `fn:sub_006C3B50_FogSelectServerStart@0x006C3B50` `[I]`.
- `fn:sub_006C3B50_FogSelectServerStart@0x006C3B50` performs (`0x006C3B50..0x006C3CC0`) `[I]`:
  1. `socket(AF_INET = 2, SOCK_STREAM = 1, protocol = 0)` (`0x006C3B77`).
  2. `setsockopt(s, IPPROTO_TCP = 6, TCP_NODELAY = 1, &one, 4)`.
  3. `setsockopt(s, SOL_SOCKET = 0xFFFF, SO_KEEPALIVE = 8, &one, 4)`.
  4. `setsockopt(s, SOL_SOCKET = 0xFFFF, SO_REUSEADDR = 4, &one, 4)`.
  5. `ioctlsocket(s, FIONBIO = 0x8004667E, &one)`.
  6. `bind(s, { AF_INET, htons(4000), INADDR_ANY = 0.0.0.0 }, 16)`.
  7. `listen(s, 25)` (`0x19`).
  8. Spawns `fn:sub_006C3470_FogSelectServerThread@0x006C3470`, which runs the `select()` accept/read/write loop:
     - On `accept()`, allocates a client slot, invokes `fn:sub_0052B720_SrvOnClientConnect@0x0052B720` (which immediately sends the 2-byte uncompressed `AF 01` via `fn:sub_0052B330_NetSendToClient@0x0052B330`), and enables non-blocking reads on the accepted socket `[I]`.
     - On readable client sockets, `recv()` appends raw bytes into the per-client stream buffer and passes the buffer to `fn:sub_006C08A0_FogServerRecvFrame@0x006C08A0` → `fn:sub_0052B100_SrvPacketFrame@0x0052B100`, which slices complete uncompressed C2S opcodes into server queue 0 (system/pre-game `0x67..0x70`) or queue 1 (in-game `0x00..0x66`) `[I]`.
     - On client disconnect / `recv <= 0`, invokes `fn:sub_0052B750_SrvOnClientDisconnect@0x0052B750`, which injects a synthetic 1-byte queue-0 packet `{ 0x70 }` for that client ID (`0x0052B750..0x0052B77F`) `[I]`.

### 1.3 Absence of UDP sockets or LAN discovery probes (settles Plan 0076 Open Question 1)

Inspecting every import-call site targeting `ws2_32!socket` across the entire `.text` section finds exactly **5** genuine calls (`0x0051F417`, `0x0051F759`, `0x0052A6A2`, `0x006C3173`, `0x006C3B77`), and every one passes `(AF_INET = 2, SOCK_STREAM = 1, 0)` `[I]`. There are zero `SOCK_DGRAM` (`UDP`) sockets anywhere in `Game.exe` `[I]`. Furthermore, the client-side TCP game-list query helper `fn:sub_00478010_CltSendGameListQuery6A@0x00478010` (`C2S 0x6A`) has zero callers in `Game.exe` 1.14d `[I]`. A LAN TCP/IP joiner therefore connects directly to TCP port `4000` on the user-supplied IP address with no prior UDP broadcast or TCP status probe `[I]`.

### 1.4 Client TCP connect and `S2C 0xAF` wait

1. `fn:sub_0052A750_NetClientInit@0x0052A750` copies the target IP string and starts background worker thread `fn:sub_0052A680_CltConnectThread@0x0052A680` (`0x0052A750..0x0052A820`) `[I]`.
2. `fn:sub_0052A680_CltConnectThread@0x0052A680` calls `WSAStartup(0x0101)`, creates a blocking TCP socket (`socket(2, 1, 0)` stored in `data:g_CltSocket@0x00730AE0`), resolves `host_ip` via `0x0040E0D0` + `inet_addr` with `htons(0x0FA0)` (port `4000`), and calls `connect()` (`0x0052A680..0x0052A74F`) `[I]`.
3. The UI/join loop polls connection completion via `fn:sub_0044BBB0_CltPollConnect@0x0044BBB0` → `fn:sub_0052B050_CltWaitConnectStartRecv@0x0052B050` (`0x0052B050..0x0052B0DF`): once `connect()` finishes, it sets `data:g_CltConnected@0x00882D04 = 1` and spawns `fn:sub_0052AB00_CltRecvThread@0x0052AB00` at thread priority `THREAD_PRIORITY_ABOVE_NORMAL` (`1`) `[I]`.
4. `fn:sub_0044BAD0_CltWaitInitAF@0x0044BAD0` pumps received system packets (`fn:sub_0052A8B0_CltSysQueuePop@0x0052A8B0` → `fn:sub_0045C850_CltSysPacketDispatch@0x0045C850`) for up to `10,000` ms (`0x2710`) waiting for `S2C 0xAF` to set `dword [0x007A0618] = 1` (`0x0044BAD0..0x0044BB9F`) `[I]`.

## 2. Pre-game C2S opcodes (`0x67..0x70`, queue 0)

Every C2S packet is sent raw (uncompressed, unframed) via `fn:sub_0052AE50_ClientSendMsg@0x0052AE50` → `fn:sub_0052AE00_CltTcpSend@0x0052AE00` (`[C]` in [net/0004](0004-wire-framing-huffman.md) § 6). On the server, `fn:sub_0052B100_SrvPacketFrame@0x0052B100` routes opcodes `>= 0x67` to queue 0; `fn:sub_0052CFE0_SrvDrainMessages@0x0052CFE0` drains queue 0 into `fn:sub_0053F100_SrvClientMsgDispatch@0x0053F100` (10-entry jump table at `0x0053F39C` covering `0x67..0x70`) `[I]`. Packet lengths come from `fn:sub_0052BC20_SrvPacketGetSize@0x0052BC20` (`[C]` in [net/0001](0001-client-messages.md)) `[I]`.

| Opcode | Wire len (B) | Client sender | Server dispatch target (`0x0053F39C`) & handler | Wire layout & semantics (`[I]`) |
|---|---:|---|---|---|
| `0x67` | `46` (`0x2E`) | `fn:sub_00477CA0_ClientGameCreateMsg@0x00477CA0` (called `0x0044F45E` for Host/SP) | `0x0053F130` → `fn:sub_0052C330_SrvValidateCreate67@0x0052C330`, `fn:sub_00530BF0_GameCreate@0x00530BF0` | **CreateGame** (host / SP). See § 2.1 for field layout. |
| `0x68` | `37` (`0x25`) | `fn:sub_00477F70_CltSendJoinGame68@0x00477F70` (called `0x0044F4B0` for Joiner) | `0x0053F1AF` → `fn:sub_0053EFF0_SrvJoinPreCheck@0x0053EFF0`, `fn:sub_0052C690_SrvValidateJoin68@0x0052C690`, `fn:sub_0052FA50_SrvJoinGame68@0x0052FA50` | **JoinGame** (remote joiner). See § 2.2 for field layout. |
| `0x69` | `1` | `fn:sub_00477EE0_CltSendLeaveGame69@0x00477EE0` | `0x0053F286` → `0x0052C8E0` (requires `client->state == 4`), `fn:sub_005303D0_SrvLeaveGame69@0x005303D0` | **LeaveGame**: saves character, sends `0x05`, drains `0xB3` save-back, sends `0x06` and `0xB0`, flushes, broadcasts `0x5A`, sleeps 100 ms, disconnects (§ 6). |
| `0x6A` | `1` | `fn:sub_00478010_CltSendGameListQuery6A@0x00478010` (`0` callers in 1.14d) | `0x0053F2AD` → `fn:sub_0052E9B0_SrvHandleGameList6A@0x0052E9B0` → `fn:sub_0052E8E0_SrvSendGameListB2@0x0052E8E0` | **QueryGameList**: server replies with one 53-byte `S2C 0xB2` per active game plus an end-of-list `0xB2` with `game_id = 0xFFFF`. Unused by 1.14d client. |
| `0x6B` | `1` | `fn:sub_00477DA0_CltSendEnterGame6B@0x00477DA0` (tail-jumped from `fn:sub_0045C910_CltPkt02LoadDone@0x0045C910`) | `0x0053F2CF` → `0x0052C550` (requires `client->state == 1`), `fn:sub_00530190_SrvJoinAct@0x00530190` | **EnterGame**: loads `.d2s`, validates char vs game rules, spawns player into act and transitions `state 1 → 2 → 3 → 4` (§ 4). |
| `0x6C` | `7 + chunk_len` | `fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0` (called `0x0044E2AA` for modes `6, 7, 8, 9`) | `0x0053F2F1` → `fn:sub_0052DB10_SrvHandleSaveUpload6C@0x0052DB10` → `fn:sub_00538CE0_ClientAppendSaveChunk@0x00538CE0` | **SaveUploadChunk**: uploads local `.d2s` file in `<= 255`-byte chunks before `0x6B` (§ 3.1). |
| `0x6D` | `13` (`0x0D`) | `fn:sub_00477DD0_CltSendPing6D@0x00477DD0` (every 5 s) | `0x0053F18F` → `0x0052C400` → `0x005389A0` | **Ping**: `+1..+4: u32 tick`, `+5..+8: u32 delay_div2`, `+9..+12: u32 opaque_param` (not analyzed beyond echo). Server replies 33-byte `S2C 0x8F` `Pong`. |
| `0x6E` | `1` | *(none)* | `0x0053F341` → `fn:sub_00530270_SrvHandleDrop6E@0x00530270` → `0x0052CAF0` | **Drop/Timeout**: removes/cleans up dropped client. |
| `0x6F` | `0` | *(none)* | `0x0053F276` (no-op) | Disabled (`SrvPacketGetSize` returns `0`). |
| `0x70` | `1` | *(local server-only synthetic)* | `0x0053F369` | **DisconnectNotify**: injected locally into queue 0 by `fn:sub_0052B750_SrvOnClientDisconnect@0x0052B750` when a client TCP socket closes; sets `client+0x504 = 1`. Never transmitted on the wire. |

### 2.1 `C2S 0x67` (`CreateGame`, 46 B) layout and validation

Built by `fn:sub_00477CA0_ClientGameCreateMsg@0x00477CA0` (`0x00477CA0..0x00477D9F`) and checked by `fn:sub_0052C330_SrvValidateCreate67@0x0052C330` (`0x0052C330..0x0052C3FF`) `[I]`:

| Offset | Size | Type | Field | Notes |
|---:|---:|---|---|---|
| `+0` | 1 | `u8` | `opcode` | `0x67`. |
| `+1` | 16 | `char[16]` | `game_name` | NUL-terminated game name (server verifies NUL within 16 B). |
| `+17` (`0x11`) | 1 | `u8` | `game_type` | `3` = SP (`g_GameType` `1`/`2`), `1` = TCP Host (`6`), `2` = mode `8`, `0` = other. Stored at `game+0x6A`. |
| `+18` (`0x12`) | 1 | `u8` | `char_class` | `0..6` (server validates `< 7`). |
| `+19` (`0x13`) | 1 | `u8` | `arena_template` | From `[0x007A0438]+0x20D`. |
| `+20` (`0x14`) | 1 | `u8` | `arena_unk_210` | From `[0x007A0438]+0x210`. |
| `+21` (`0x15`) | 16 | `char[16]` | `char_name` | NUL-terminated character name (server verifies NUL within 16 B). |
| `+37` (`0x25`) | 2 | `u16 LE` | `arena_flags` | From `[0x007A0438]+0x207`. |
| `+39` (`0x27`) | 4 | `u32 LE` | `game_flags` | From `[0x007A0438]+0x209`; defaults to `0x00100004` if `0`. Server requires `(game_flags & 0x6) != 0`. Bit 11 (`0x800`) = Hardcore, bits 12..14 = difficulty (`0` Normal / `1` Nightmare / `2` Hell), bit 20 (`0x100000`) = Expansion, bit 21 (`0x200000`) = Ladder. |
| `+43` (`0x2B`) | 1 | `u8` | `cfg_20e` | From `[0x007A0438]+0x20E`. |
| `+44` (`0x2C`) | 1 | `u8` | `cfg_20f` | From `[0x007A0438]+0x20F`. |
| `+45` (`0x2D`) | 1 | `u8` | `locale` | From `0x00525150()`; server validates `<= 0x0E`. |

On passing `SrvValidateCreate67`, `fn:sub_00530BF0_GameCreate@0x00530BF0` allocates game ID `1`, creates the host client record via `fn:sub_00539A30_ClientCreate@0x00539A30`, queues `S2C 0x01` (`fn:sub_0053B340_SendGameFlags01@0x0053B340`) and `S2C 0x00` (`fn:sub_0053B320_SendBytePacket@0x0053B320`), advances `client->state` to `1` via `fn:sub_005386D0_ClientSetState@0x005386D0`, and queues `S2C 0x02` (`GameLogonSuccess`) `[I]`.

### 2.2 `C2S 0x68` (`JoinGame`, 37 B) layout and validation

Built by `fn:sub_00477F70_CltSendJoinGame68@0x00477F70` (`0x00477F70..0x00478000`) `[I]`:

| Offset | Size | Type | Field | Notes |
|---:|---:|---|---|---|
| `+0` | 1 | `u8` | `opcode` | `0x68`. |
| `+1` | 4 | `u32 LE` | `game_hash` | From `dword [0x007A05C0]`. |
| `+5` | 2 | `u16 LE` | `game_token` | From `word [0x007A0520]`; must be `1` for local LAN host (`0x0053EFF9`). |
| `+7` | 1 | `u8` | `char_class` | `0..6` (from `0x0047AA20()` or `byte [0x007A0522]`). |
| `+8` | 4 | `u32 LE` | `game_version` | `0x0E` (`14`) in 1.14d (from `[0x0044D540() + 0x5C]()`). |
| `+12` (`0x0C`) | 4 | `u32 LE` | `mode_const1` | `0x2185EDD6` when `0x00408F20() == 0` (Classic); `0xED5CCC50` (`0x2185EDD6 + 0xCBD7DE7A mod 2^32`) when non-zero (Expansion) (`0x00477F8E..0x00477FA1`). |
| `+16` (`0x10`) | 4 | `u32 LE` | `mode_const2` | Constant `0x91A519B6` (`0x00477FA4`). |
| `+20` (`0x14`) | 1 | `u8` | `locale` | From `0x00525150()`. |
| `+21` (`0x15`) | 16 | `char[16]` | `char_name` | NUL-terminated character name copied from `0x007A05C4` (`0x00477FCF..0x00477FE1`). |

Server processing (`0x0053F1AF`) runs three stages in order `[I]`:

1. `fn:sub_0053EFF0_SrvJoinPreCheck@0x0053EFF0` (`0x0053EFF0..0x0053F0F8`):
   - `game_token != 1` or no active game found (`0x0052C060`/`0x0052E860`) → returns `0x06`.
   - `game_version != 0x0E` (`0x0053F031`) → returns `0x10`.
   - `game->num_clients >= 8` (`[ebx+0x8C] >= 8`, `0x0053F051`) → returns `0x0F`.
   - Empty / 1-char character name (`char_name[0] == 0 || char_name[1] == 0`) or duplicate character name already in the game → returns `0x06`.
   - Any non-zero return causes `0x0053F1AF` to call `fn:sub_0053B260_SendJoinRejectB4@0x0053B260(cid, reason)` and drop the client.
2. `fn:sub_0052C690_SrvValidateJoin68@0x0052C690` (`0x0052C690..0x0052C750`): checks `char_name` NUL-termination within 16 B, `locale < 0x0E`, `char_class < 7`, and character-name alphabet (`0x0052C5B0`); failure rejects and disconnects.
3. `fn:sub_0052FA50_SrvJoinGame68@0x0052FA50`: creates the client slot (`fn:sub_00539A30_ClientCreate@0x00539A30`), calls `fn:sub_0052C260_SrvSendInitialJoin0100@0x0052C260` (which queues `S2C 0x01` `GameFlags` and `S2C 0x00` `GameLoading` and sets `client->state = 1` via `fn:sub_005386D0_ClientSetState@0x005386D0`), and queues `S2C 0x02` (`GameLogonSuccess`, 1 B, Huffman-compressed on TCP as `02 5C`) `[I]`.

## 3. Character `.d2s` save transfer (`C2S 0x6C` upload and `S2C 0xB3` save-back)

### 3.1 Client `.d2s` upload (`C2S 0x6C`)

Immediately after `0x0044F45E` (`0x67`) or `0x0044F4B0` (`0x68`), the client calls `0x0044E200` (`0x0044F4E0`) before entering the main S2C packet pump (`0x0044F4E5+`) `[I]`. Inside `0x0044E200` (`0x0044E28C..0x0044E2AE`), whenever `g_GameType` is `6`, `7`, `8`, or `9` (all open/LAN TCP/IP host and join modes), the client calls `fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0(1)` **without waiting for `S2C 0x01` or `S2C 0x02`** `[I]`. Because TCP is FIFO and `0x6B` is only sent later when `S2C 0x02` is pumped, every `0x6C` chunk is guaranteed to arrive at the server before `C2S 0x6B` `[I]`.

`fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0` (`0x004781D0..0x00478340`) loads the local `.d2s` file into memory via `fn:sub_00478040_CltReadLocalD2S@0x00478040` and chunks it as follows `[I]`:

| Offset | Size | Type | Field | Notes |
|---:|---:|---|---|---|
| `+0` | 1 | `u8` | `opcode` | `0x6C`. |
| `+1` | 1 | `u8` | `chunk_len` | `0xFF` (`255`) for each of the `total_size // 255` full chunks; then one final chunk with `chunk_len = total_size % 255` (**even when `total_size % 255 == 0`**, sending a 7-byte trailing packet with `chunk_len = 0`). |
| `+2` | 4 | `u32 LE` | `total_size` | Total `.d2s` byte length. |
| `+6` | `chunk_len` | `u8[]` | `data` | Next `chunk_len` bytes of the `.d2s` file. |
| `+6 + chunk_len` | 1 | `u8` | `pad` | **1 uninitialized stack pad byte** included because both `CltSendSaveUpload6C` and `fn:sub_0052BC20_SrvPacketGetSize@0x0052BC20` (`0x0052BD10`) use length `pkt[1] + 7` instead of `pkt[1] + 6`. |

On the server (`0x0053F2F1` → `fn:sub_0052DB10_SrvHandleSaveUpload6C@0x0052DB10` → `fn:sub_00538CE0_ClientAppendSaveChunk@0x00538CE0`) `[I]`:

1. `0x0053F2F1` validates `total_size < 0x2000` (8,192 B, matching the 8 KiB cap in `save/d2s`); larger values fail the assertion / reject the upload `[I]`.
2. On the first chunk (`client+0x17C == NULL`), `fn:sub_00538CE0_ClientAppendSaveChunk@0x00538CE0` allocates a `total_size`-byte buffer at `client+0x17C`, records `client+0x180 = total_size`, and resets `client+0x188 = 0` (bytes received) `[I]`.
3. Each chunk copies `chunk_len` bytes from `pkt+6` into `buf + received` (ignoring the trailing pad byte at `pkt+6+chunk_len`), advances `received += chunk_len`, and checks `received <= total_size` (`0x00538CE0`) `[I]`.
4. When `received == total_size`, sets completion flag `client+0x3D4 |= 0x08` and computes/stores the save header tag at `client+0x18C` via `0x00531E30(buf)` `[I]`.

### 3.2 Server `.d2s` save-back (`S2C 0xB3`)

In open/LAN games (`game+0x6A` in `{1, 2}`), the server periodically serialises the player's updated `.d2s` and streams it back to the client using `S2C 0xB3` (`fn:sub_0052E110_SendSaveStreamB3@0x0052E110`, `0x0052E110..0x0052E31F`) `[I]`:

| Offset | Size | Type | Field | Notes |
|---:|---:|---|---|---|
| `+0` | 1 | `u8` | `opcode` | `0xB3`. |
| `+1` | 1 | `u8` | `chunk_len` | `min(255, remaining)` (`1..255`). Total packet length = `chunk_len + 7` (`fn:sub_0052B920_CltPacketGetSize@0x0052B920` returns `pkt[1] + 7`). |
| `+2` | 1 | `u8` | `is_first` | `1` when `offset == 0` (starts a new reassembly buffer on the client), `0` on continuation chunks. |
| `+3` | 4 | `u32 LE` | `total_size` | Total `.d2s` byte length. |
| `+7` | `chunk_len` | `u8[]` | `data` | Slice of serialized `.d2s` bytes. |

Throttling, retry, and client commit behaviour (`fn:sub_0052E110_SendSaveStreamB3@0x0052E110`, `fn:sub_0045C620_CltRecvSaveChunkB3@0x0045C620`) `[I]`:

- **Periodic throttle during gameplay:** `fn:sub_0052E320_ClientFlushPackets@0x0052E320` calls `SendSaveStreamB3` with a 6-flush cadence controlled by `client+0x184` (reloaded to `5` after each chunk is sent, decrementing once per flush so 1 chunk is emitted every 6 flushes) `[I]`.
- **Save-and-exit drain:** `0x0052E260` / `0x0052E2A0` (called from `fn:sub_005303D0_SrvLeaveGame69@0x005303D0` at `0x00530481`) loops until every remaining `0xB3` chunk has been transmitted `[I]`.
- **Send-failure drop:** consecutive send failures in `0x0052E110` increment `client+0x1C4`; reaching `>= 3` drops the client `[I]`.
- **Client reassembly & write:** `fn:sub_0045C850_CltSysPacketDispatch@0x0045C850` dispatches `0xB3` to `fn:sub_0045C620_CltRecvSaveChunkB3@0x0045C620` (`0x0045C620..0x0045C6CF`), which allocates/resets `0x007A5224` (buffer) and `0x007A5228` (total size) when `is_first != 0`, appends `chunk_len` bytes, and on `offset == total_size` invokes `fn:sub_0045C520_CltWriteSavedD2S@0x0045C520` (`0x0045C520..0x0045C61F`). `CltWriteSavedD2S` verifies `total_size >= 8` and magic `dword [buf] == 0xAA55AA55` before writing `<save_dir><char_name>.d2s` `[I]`.

## 4. `C2S 0x6B` validation, `S2C 0xB4` refusal codes, and hand-off to in-game loop

### 4.1 `C2S 0x6B` → `SrvJoinAct` → `ClientAddPlayerToGame`

When the client receives `S2C 0x02` (`GameLogonSuccess`), `fn:sub_0045C910_CltPkt02LoadDone@0x0045C910` tail-jumps directly to `fn:sub_00477DA0_CltSendEnterGame6B@0x00477DA0`, transmitting 1-byte `C2S 0x6B` `[I]`. The server checks `client->state == 1` (`0x0052C550`) and invokes `fn:sub_00530190_SrvJoinAct@0x00530190` → `fn:sub_00539760_ClientAddPlayerToGame@0x00539760` (`0x00539760..0x00539A2F`), which validates in strict order `[I]`:

1. **Classic game vs Expansion class (`0x005397AA..0x005397E5`):** if `game->is_expansion == 0` (`[game+0x70] == 0`) and `char_class >= 5` (Druid/Assassin) → returns `0x18`.
2. **`.d2s` load (`0x005397E8..0x00539845`):** calls `fn:sub_005345A0_PlayerLoad@0x005345A0` → `fn:sub_00534520_PlayerLoadFromClient@0x00534520` → `D2S_ReadSave` (`0x00534330`, documented in `save/d2s`). If no uploaded save is present (`client+0x17C == NULL` or incomplete), returns `0x0E`; if `D2S_ReadSave` fails (bad header, checksum, version, or corrupt section), its non-zero error code is returned directly. On success in game types `1`/`2`, the temporary upload buffer at `client+0x17C` is freed (`0x00538F10`).
3. **`.d2s` status-word rules (`[client+0x0A]`, `0x00539846..0x005398E7`):**
   - Expansion character (`status & 0x20`) joining Classic game (`game+0x70 == 0`) → `0x18`.
   - Classic character (`!(status & 0x20)`) joining Expansion game (`game+0x70 != 0`) → `0x17`.
   - Dead Hardcore character (`(status & 0x04) && (status & 0x08)`) → `0x15`.
   - Living Hardcore character (`status & 0x04`) joining Softcore game (`!(game_flags & 0x800)`) → `0x14`.
   - Softcore character (`!(status & 0x04)`) joining Hardcore game (`game_flags & 0x800`) → `0x13`.

If `ClientAddPlayerToGame` returns any non-zero `reason`, `SrvJoinAct` transmits 5-byte `S2C 0xB4` (`fn:sub_0053B260_SendJoinRejectB4@0x0053B260`), removes the client from the game, and closes the TCP socket `[I]`.

### 4.2 `S2C 0xB4` refusal codes and client error mapping

`fn:sub_0053B260_SendJoinRejectB4@0x0053B260` sends 5 bytes: `{ 0xB4, u32 LE reason }` `[I]`. On the client, `fn:sub_0045C850_CltSysPacketDispatch@0x0045C850` dispatches `0xB4` to `fn:sub_0045C6D0_CltHandleJoinRejectB4@0x0045C6D0`, which maps `reason` (`1..26` via jump table `0x0045C7E8`, default `0x09` at `0x0045C7DD`) into client UI error screen IDs passed to `0x0044E380(err_id)` `[I]`:

| `0xB4` `reason` | Client error ID (`0x0044E380`) | Observed LAN / `.d2s` server trigger (`[I]`) |
|---:|---:|---|
| `0x01..0x05` | `0x00..0x04` | `.d2s` loader error codes (`0x00534330` / `save/d2s`) |
| `0x06` | `0x05` | `SrvJoinPreCheck` (`0x0053EFF0`): `game_token != 1`, game not found, bad/duplicate `char_name` |
| `0x07..0x0D` | `0x0A..0x10` | `.d2s` loader / server error codes |
| `0x0E` (`14`) | `0x11` | `PlayerLoadFromClient` (`0x00534520`): missing / incomplete `.d2s` upload buffer |
| `0x0F` (`15`) | `0x12` | `SrvJoinPreCheck` (`0x0053F051`): game full (`num_clients >= 8`) |
| `0x10` (`16`) | `0x13` | `SrvJoinPreCheck` (`0x0053F031`): `game_version != 0x0E` |
| `0x11..0x12` | `0x14..0x15` | `.d2s` / difficulty error codes |
| `0x13` (`19`) | `0x16` | `ClientAddPlayerToGame` (`0x005398DC`): Softcore character in Hardcore game |
| `0x14` (`20`) | `0x17` | `ClientAddPlayerToGame` (`0x005398B6`): Hardcore character in Softcore game |
| `0x15` (`21`) | `0x18` | `ClientAddPlayerToGame` (`0x00539890`): Dead Hardcore character |
| `0x16` (`22`) | `0x09` (default) | Unmapped slot in jump table `0x0045C7E8` → falls through to default `0x09` |
| `0x17` (`23`) | `0x19` | `ClientAddPlayerToGame` (`0x00539874`): Classic character in Expansion game |
| `0x18` (`24`) | `0x1A` | `ClientAddPlayerToGame` (`0x005397DC` / `0x0053985B`): Expansion character or class `>= 5` in Classic game |
| `0x19` (`25`) | `0x1B` | Jump table `0x0045C7D3` (non-LAN / ladder / character flag error) |
| `0x1A` (`26`) | `0x1C` | Jump table `0x0045C7C9` (non-LAN / ladder / character flag error) |
| `0` or `> 0x1A` | `0x09` (default) | Default error handler `0x0045C7DD` |

### 4.3 `client->state` progression (`0 → 1 → 2 → 3 → 4`) and hand-off to `net/messages`

Every transition writes `client+0x04` via `fn:sub_005386D0_ClientSetState@0x005386D0` `[I]`:

1. **`state = 0` (created):** `fn:sub_00539A30_ClientCreate@0x00539A30` initialises the slot on `0x67`/`0x68` `[I]`.
2. **`state = 1` (awaiting `0x6B`):** set after queueing `S2C 0x01` (`GameFlags`) and `S2C 0x00` (`GameLoading`), immediately before queueing `S2C 0x02` (`GameLogonSuccess`) (`0x00530BF0` for host; `fn:sub_0052C260_SrvSendInitialJoin0100@0x0052C260` for joiner) `[I]`.
3. **`state = 2` (act loading):** on valid `C2S 0x6B`, after `ClientAddPlayerToGame` queues initial character state (`S2C 0x5F` `PlayerClear`, `0x7B` skill hotkeys, `0x23` active skills, quests, waypoints, items, mercenary), `fn:sub_0052C210_SrvLoadClientAct@0x0052C210` queues 12-byte `S2C 0x03` (`LoadAct`) and sets `client->state = 2` `[I]`.
4. **`state = 3` (act placed, pending room sync):** `fn:sub_005394A0_PlayerPlaceInAct@0x005394A0` places the player unit, queues initial map/unit packets (`S2C 0x07` `MapRevealRoom`, `0x15` `ReassignUnit`, `0x59`/`0x5B`, etc.), and sets `client->state = 3` `[I]`.
5. **`state = 4` (in-game):** on the next tick, `fn:sub_0052D440_ClientsRoomSync@0x0052D440` (`0x0052D510`/`0x0052D59E`) queues 1-byte `S2C 0x04` (`LoadComplete`) and sets `client->state = 4` `[I]`. On the client, `CltPkt04LoadActDone` (`0x0045C9A0`) sets `dword [0x007A061C] = 1`, dismissing the loading screen and entering the steady-state in-game loop (`net/messages` C2S `0x00..0x66` / S2C `0x00..0xAE`) `[I]`.

## 5. System S2C opcodes (`0xAF..0xB4`)

`fn:sub_0052A8D0_CltStreamFrame@0x0052A8D0` routes S2C opcodes `>= 0xAF` into the client system queue (`fn:sub_0052A8B0_CltSysQueuePop@0x0052A8B0` → `fn:sub_0045C850_CltSysPacketDispatch@0x0045C850`, `0x0045C850..0x0045C8AF`), while `0x00..0xAE` go to `fn:sub_0045F7B0_CltPacketDispatch@0x0045F7B0` `[I]`:

| Opcode | Wire len (B) | Server sender | Client handler (`CltSysPacketDispatch`) | Semantics |
|---|---:|---|---|---|
| `0xAF` | `2` | `fn:sub_0052B720_SrvOnClientConnect@0x0052B720` (`{0xAF, 0x01}` raw on TCP); `fn:sub_0052B780_CltSendLoopbackInitAF@0x0052B780` (`{0xAF, 0x00}` on loopback) | `0x0045C86A`: sets `dword [0x007A0618] = 1` | Compression negotiation / transport-ready handshake. `pkt[1] != 0` flips TCP S2C Huffman decompression on in `CltStreamFrame` (see [net/0004](0004-wire-framing-huffman.md) § 5.2). |
| `0xB0` | `1` | `fn:sub_0053B220_SendGameEndB0@0x0053B220` | `0x0045C878`: clears `dword [0x007A0618] = 0` | Game-end / server disconnect signal. |
| `0xB1` | `0` | *(none)* | No-op | Disabled (`CltPacketGetSize` returns `0`). |
| `0xB2` | `53` (`0x35`) | `fn:sub_0053B1B0_SendJoinInfoB2@0x0053B1B0` (from `fn:sub_0052E8E0_SrvSendGameListB2@0x0052E8E0`) | `0x0045C850` default (`ret` — ignored) | `+1..+16: char game_name[16]`, `+17..+48: 32 B uninitialized stack`, `+49..+50: u16 player_count`, `+51..+52: u16 game_id` (`0xFFFF` = end sentinel). |
| `0xB3` | `7 + pkt[1]` | `fn:sub_0052E110_SendSaveStreamB3@0x0052E110` | `fn:sub_0045C620_CltRecvSaveChunkB3@0x0045C620` → `fn:sub_0045C520_CltWriteSavedD2S@0x0045C520` | `.d2s` save-back chunk (§ 3.2). |
| `0xB4` | `5` | `fn:sub_0053B260_SendJoinRejectB4@0x0053B260` | `fn:sub_0045C6D0_CltHandleJoinRejectB4@0x0045C6D0` | Join / load refusal reason code (§ 4.2). |

## 6. Clean game leave (`C2S 0x69`)

When a player selects Save and Exit, `fn:sub_00477EE0_CltSendLeaveGame69@0x00477EE0` transmits 1-byte `C2S 0x69` `[I]`. On the server, `0x0053F286` verifies `client->state == 4` (`0x0052C8E0`) and invokes `fn:sub_005303D0_SrvLeaveGame69@0x005303D0` (`0x005303D0..0x0053058F`), which executes in order `[I]`:

1. Saves all clients (`0x0052CA10`), serialising the leaving client's updated `.d2s` into its outbound save buffer.
2. Queues 1-byte `S2C 0x05` (`UnloadComplete`).
3. If `game+0x6A` is `1` or `2` (open/LAN TCP/IP), drains every remaining `.d2s` chunk to the client via `fn:sub_0052E110_SendSaveStreamB3@0x0052E110` (`0x00530481`).
4. Queues 1-byte `S2C 0x06` (`GameExitSuccess`), sends 1-byte `S2C 0xB0` (`fn:sub_0053B220_SendGameEndB0@0x0053B220`), and flushes queued packets via `fn:sub_0052E320_ClientFlushPackets@0x0052E320` (`0x005304A6`; note `fn:sub_0053B240_SendDirectExit06@0x0053B240` is an alternative direct-exit helper for non-`0x69` teardown paths).
5. Broadcasts `S2C 0x5A` leave event to remaining players.
6. For `game+0x6A` in `{1, 2}`, calls `Sleep(100)` (`0x64` ms at `0x00530572`) so the client finishes reading the final `0xB3`/`0x06`/`0xB0` TCP segment before socket teardown, then disconnects the client (`0x0052B570`).

## Confidence & open questions

- **Confidence level:** all behavioural claims in this finding rest on direct static disassembly of pinned `Game.exe` 1.14d (`0x0044BC30..0x006C3CC0`) and remain inferred pending Plan 0076 Phase 3's two-client loopback capture over `127.0.0.1:4000` (slots 1 and 2, ADR-0008), which will capture both TCP half-streams from first byte to socket close and decode 100% of pre-game and in-game bytes.
- **Plan 0076 Open Question 1 — settled `[I]`:** local TCP/IP port 4000 uses direct TCP connect only; all five `socket()` calls in `Game.exe` (`0x0051F417`, `0x0051F759`, `0x0052A6A2`, `0x006C3173`, `0x006C3B77`) create `SOCK_STREAM` TCP sockets (zero UDP sockets), and `fn:sub_00478010_CltSendGameListQuery6A@0x00478010` (`C2S 0x6A`) has zero client callers.
- **Unobserved/non-LAN paths left out of scope:** `0x6D+9..12` is documented only as an opaque echoed `u32` (ADR-0042); `0xB4` reasons `0x19`/`0x1A` and Battle.net/MCP realm-join branches (`g_GameType` `3`/`4`/`5`) are outside ADR-0042 scope.

## Reproducing

All addresses and byte layouts above were verified directly against the pinned binary `workspace/runtime/game/game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`) via `objdump -d -M intel` and Python byte-table inspection of the jump tables at `0x0053F39C` (`C2S 0x67..0x70`) and `0x0045C7E8` (`S2C 0xB4` reasons `1..26`).
