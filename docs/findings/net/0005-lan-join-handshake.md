# Net 0005 — Offline TCP Port-4000 LAN Join Handshake and `.d2s` Transfer

- **Status:** confirmed (live two-client loopback wire capture `run:2026-12-20-lan-wire`; unreached refusal codes, edge caps, and unused opcodes `0x6A`/`0x6E`/`0x6F`/`0xB1`/`0xB2`/`0xB4` kept `[I]`)
- **Plan:** [0076-lan-wire-framing-and-handshake](../../plans/done/0076-lan-wire-framing-and-handshake.md) (Phases 2 and 3)
- **Subsystem:** `net/framing`
- **Binary:** pinned `Game.exe` 1.14d (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`)
- **Scope guard ([ADR-0042](../../adrs/0042-scope-lan-wire-framing-and-handshake.md)):** strictly offline local TCP/IP game hosting and joining on TCP port `4000` (`0x0FA0`). Battle.net (`gateways.txt`, `realms.bin`, BNCS/MCP), CD-key checks, copy protection, account auth, encryption and Warden are excluded.

## TL;DR

1. **TCP port 4000 only — zero UDP sockets, empty TCP reachability probe before character select (`[C]`, raised in part):** When hosting a local TCP/IP game (`g_GameType == 8`), `fn:sub_0044BC30_CltInitNetTransport@0x0044BC30` calls `fn:sub_0052B7A0_NetServerInit@0x0052B7A0` → `fn:sub_006BF760_FogServerCreate@0x006BF760` → `fn:sub_006C3B50_FogSelectServerStart@0x006C3B50` (`port = 4000`, `netmode = 0`, `select()` loop `fn:sub_006C3470_FogSelectServerThread@0x006C3470`) and connects the local host client over `127.0.0.1:4000` via `fn:sub_0052A750_NetClientInit@0x0052A750` (`run:2026-12-20-lan-wire`) `[C]`. When a remote joiner enters `127.0.0.1` and clicks OK, it first opens an **empty TCP reachability probe** (`cid=2`) to port `4000`, receives raw `AF 01`, sends `0` bytes, and immediately closes (`DISC`, synthetic `Q0 0x70`) before showing the character-select screen; clicking OK on character select opens the actual join connection (`cid=3`) (`run:2026-12-20-lan-wire`) `[C]`. Static-only `[I]`: all five genuine `socket()` calls in `Game.exe` create `AF_INET` `SOCK_STREAM` TCP sockets (`0x0051F417`, `0x0051F759`, `0x0052A6A2`, `0x006C3173`, `0x006C3B77`), the `listen(25)` / `8`-client cap and `setsockopt` flags, and unused `C2S 0x6A` → `S2C 0xB2` (`fn:sub_00478010_CltSendGameListQuery6A@0x00478010`, zero callers).
2. **Pre-game join handshake sequence (`[C]`, raised in part):** On TCP accept, the server immediately sends uncompressed raw `AF 01` (`fn:sub_0052B720_SrvOnClientConnect@0x0052B720`), which enables client-side S2C Huffman decompression (`CLTAF comp=1`) and unblocks `fn:sub_0044BAD0_CltWaitInitAF@0x0044BAD0` (`run:2026-12-20-lan-wire`) `[C]`. The host sends 46-byte `C2S 0x67` (`fn:sub_00477CA0_ClientGameCreateMsg@0x00477CA0`, `game_type = 2` for local TCP/IP host) while a remote joiner sends 37-byte `C2S 0x68` (`game_token = 1`, `version = 0x0E`, Expansion `mode_const1 = 0xED5DCC50`, `mode_const2 = 0x91A519B6`; Classic `0x2185EDD6` and client sender `fn:sub_00477F70_CltSendJoinGame68@0x00477F70` `[I]`) (`run:2026-12-20-lan-wire`) `[C]`. Immediately after sending `0x67`/`0x68`, both host and joiner upload their `.d2s` file via `C2S 0x6C` (`fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0`, `255`-byte chunks + 1-byte trailing uninitialized stack pad + remainder chunk, reassembled byte-for-byte against `in-host.d2s` and `in-join.d2s` in `run:2026-12-20-lan-wire`; `total_size % 255 == 0` empty trailing chunk and `>= 0x2000` refusal cap `[I]`) `[C]`.
3. **Server state machine and hand-off to in-game `net/messages` (`[C]`, raised in part):** Accepting `0x67` or `0x68` creates the client slot (`client->state = 0`), queues `S2C 0x01` (`GameFlags`, 8 B) and `S2C 0x00` (`GameLoading`, 1 B), advances `client->state` to `1` (`fn:sub_005386D0_ClientSetState@0x005386D0`), and queues `S2C 0x02` (`GameLogonSuccess`, 1 B) (`run:2026-12-20-lan-wire`) `[C]`. After finishing `0x6C` upload and pumping `S2C 0x02`, the client transmits `C2S 0x6B` (`fn:sub_00477DA0_CltSendEnterGame6B@0x00477DA0`, 1 B); the server loads the uploaded `.d2s`, sends initial player/act state + `S2C 0x03` (`state = 2`), world/room sync (`state = 3`), and `S2C 0x04` (`LoadComplete`, `state = 4`), entering the in-game `net/messages` loop (`0 → 1 → 2 → 3 → 4` confirmed for both host and joiner in `run:2026-12-20-lan-wire`; `S2C 0xB4` refusal branches stay `[I]`) `[C]`.
4. **Periodic and exit `.d2s` save-back (`S2C 0xB3`) and clean leave (`C2S 0x69`) (`[C]`, raised in part):** In TCP/IP games (`game+0x6A == 2`), the host streams updated `.d2s` bytes back to each client via `S2C 0xB3` (`fn:sub_0052E110_SendSaveStreamB3@0x0052E110`, throttled during play on `cid=1` after joiner exit and drained completely on `C2S 0x69` via `fn:sub_005303D0_SrvLeaveGame69@0x005303D0` for both `cid=3` and `cid=1`, matching `out-join.d2s` and `out-host.d2s` byte-for-byte in `run:2026-12-20-lan-wire`) `[C]`. On `C2S 0x69`, because `0x05` and `0x06` are queued into the batch buffer while `0xB3` and `0xB0` are sent directly via `NetSendToClient(flags=0)` before the final `ClientFlushPackets`, the actual S2C wire sequence is `S2C 0xB3` (all remaining chunks) → `S2C 0xB0` (`03 20 80`) → flushed `S2C 0x05 0x06` (`03 61 08`) → socket close (`DISC`, `Q0 0x70`) (`run:2026-12-20-lan-wire`; `Sleep(100)` delay and `>= 3` send-failure drop `[I]`) `[C]`.

## Handshake sequence overview

The diagram illustrates the LAN TCP/IP port-4000 reachability probe, join, `.d2s` upload, in-game hand-off, periodic save-back, and clean leave sequence described in the text below.

```mermaid
sequenceDiagram
    participant C as Joining Client (TCP:ephemeral)
    participant S as Hosting Server (TCP:4000)
    Note over C,S: Phase A: IP-box OK reachability probe (cid=2)
    C->>S: TCP connect(host_ip, 4000)
    S-->>C: Raw (uncompressed): S2C 0xAF 0x01
    C->>S: TCP close (0 C2S bytes -> server injects Q0 0x70)
    Note over C,S: Phase B: Character-select OK join connection (cid=3)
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
            S-->>C: S2C 0x04 LoadComplete (1 B, state = 4 -> in-game net/messages loop)
            loop In-game play (state == 4)
                C->>S: C2S 0x00..0x66 + periodic C2S 0x6D Ping (13 B, every 5 s)
                S-->>C: S2C 0x00..0xAE + S2C 0x8F Pong (33 B) + throttled S2C 0xB3 .d2s chunks
            end
            C->>S: C2S 0x69 (1 B) LeaveGame
            S-->>C: S2C 0xB3 chunks -> S2C 0xB0 (03 20 80) -> flushed S2C 0x05 0x06 (03 61 08)
            Note over S: Sleep(100 ms) then close TCP socket (server injects Q0 0x70)
        end
    end
```

## 1. TCP port-4000 listener and client connect

### 1.1 Transport initialisation (`CltInitNetTransport`)

`fn:sub_0044BC30_CltInitNetTransport@0x0044BC30` switches on `g_GameType` (`0x007A0610`) to decide whether to start a local server and how to initialise the client transport (`0x0044BC30..0x0044BD5F`, local TCP/IP Host and Joiner path `[C]` in `run:2026-12-20-lan-wire`; Open Battle.net `g_GameType` `6`/`7` and simulated-lag loopback `2` `[I]`):

- **LAN TCP/IP Host (`g_GameType == 8`; Open Host `6` `[I]`):** `[C]` (`run:2026-12-20-lan-wire`)
  1. Calls `fn:sub_0052B7A0_NetServerInit@0x0052B7A0(net_mode = 0, force_select = 1)` (`0x0044BC5E`).
  2. Sets the per-game client cap to `8` (`0x0052B250(8)` `[I]`).
  3. Starts the local host's own client socket via `fn:sub_0052A750_NetClientInit@0x0052A750(net_mode = 0, host_ip)` (`0x0044BD25`).
- **LAN TCP/IP Joiner (`g_GameType == 9`; Open Joiner `7` `[I]`):** skips `NetServerInit` and calls `fn:sub_0052A750_NetClientInit@0x0052A750(net_mode = 0, target_ip)` directly (`run:2026-12-20-lan-wire`) `[C]`.
- **Single-player (`g_GameType == 0` -> `net_mode = 1` `[C]` in `run:2026-12-20-netmsg`; simulated-lag `net_mode = 2` `[I]`):** `fn:sub_0052B7E0_NetIsLoopback@0x0052B7E0` returns `1` and bypasses sockets and Huffman compression entirely (see [net/0004](0004-wire-framing-huffman.md) § 1).

### 1.2 Server listener (`FogServerCreate` → `FogSelectServerStart`)

`fn:sub_0052B7A0_NetServerInit@0x0052B7A0` calls `fn:sub_006BF760_FogServerCreate@0x006BF760` with `(net_mode = 0, worker_count = 3, port = 0x0FA0 /* 4000 */, force_select = 1, frame_cb = fn:sub_0052B100_SrvPacketFrame@0x0052B100, connect_cb = fn:sub_0052B720_SrvOnClientConnect@0x0052B720, disconnect_cb = fn:sub_0052B750_SrvOnClientDisconnect@0x0052B750, loopback_cb = fn:sub_0052B0E0_SrvOnLoopbackSend@0x0052B0E0)` (`0x0052B7A0..0x0052B7DF`, live server startup and callbacks `[C]` in `run:2026-12-20-lan-wire`; IOCP bypass branch and `setsockopt` / `listen(25)` parameters `[I]`).

Inside `fn:sub_006BF760_FogServerCreate@0x006BF760`:

- At `0x006BFA64..0x006BFA72`, because `force_select == 1`, `NetCtx+0x00` (`use_iocp`) is forced to `0`, bypassing the NT IOCP server path (`0x006C3173`/`0x006C321D` with `listen(250)`) and calling `fn:sub_006C3B50_FogSelectServerStart@0x006C3B50` (`SRVSTART port=4000 netmode=0` in `run:2026-12-20-lan-wire`) `[C]`.
- `fn:sub_006C3B50_FogSelectServerStart@0x006C3B50` creates and binds the TCP port-4000 listener (`socket(AF_INET, SOCK_STREAM, 0)`, `TCP_NODELAY`, `SO_KEEPALIVE`, `SO_REUSEADDR`, `FIONBIO`, `bind(INADDR_ANY:4000)`, `listen(s, 25)` `[I]`) and spawns `fn:sub_006C3470_FogSelectServerThread@0x006C3470` (`[C]` `run:2026-12-20-lan-wire`):
  - On `accept()`, allocates a client slot and invokes `fn:sub_0052B720_SrvOnClientConnect@0x0052B720`, which immediately sends raw 2-byte `AF 01` via `fn:sub_0052B330_NetSendToClient@0x0052B330` (`CONN` `cid=1, 2, 3` → `WTX af01` in `run:2026-12-20-lan-wire`) `[C]`.
  - On readable client sockets, `ws2_32!recv` (`0x006C3A63`) appends raw bytes into `[slot+0xB0]` and passes the buffer to `fn:sub_006C08A0_FogServerRecvFrame@0x006C08A0` → `fn:sub_0052B100_SrvPacketFrame@0x0052B100`, which slices complete uncompressed C2S opcodes into queue 0 (`0x67..0x70`) or queue 1 (`0x00..0x66`) (`3,854` raw `WRX` bytes / `99` packets in `run:2026-12-20-lan-wire`) `[C]`.
  - On client disconnect / `recv <= 0`, invokes `fn:sub_0052B750_SrvOnClientDisconnect@0x0052B750`, injecting a synthetic 1-byte queue-0 packet `{ 0x70 }` for that client ID (`DISC` `cid=2, 3, 1` → `Q0 op=0x70` in `run:2026-12-20-lan-wire`) `[C]`.

### 1.3 Absence of UDP sockets and presence of empty TCP reachability probe (Plan 0076 Open Question 1)

Inspecting every import-call site targeting `ws2_32!socket` across the entire `.text` section finds `5` genuine calls (`0x0051F417`, `0x0051F759`, `0x0052A6A2`, `0x006C3173`, `0x006C3B77`), each passing `(AF_INET = 2, SOCK_STREAM = 1, 0)` (zero `SOCK_DGRAM` UDP sockets), and `fn:sub_00478010_CltSendGameListQuery6A@0x00478010` (`C2S 0x6A`) has zero callers in `Game.exe` 1.14d `[I]`. Live capture (`run:2026-12-20-lan-wire`) reveals that when a remote joiner enters the host IP and clicks OK in the Join Game dialog, it **does** perform an **empty TCP reachability probe** on port `4000` (`cid=2`): it completes the TCP handshake, receives the server's raw `AF 01` (`2` B), sends **`0` C2S bytes**, and immediately closes the socket (`WRX n=0`, `DISC cid=2`, `Q0 op=0x70`) before presenting the character-select screen; selecting a character and clicking OK then opens a fresh TCP connection (`cid=3`) that performs the actual `0x68` join handshake (`fn:sub_0052B720_SrvOnClientConnect@0x0052B720`, `fn:sub_0052B750_SrvOnClientDisconnect@0x0052B750`, `run:2026-12-20-lan-wire`) `[C]`.

### 1.4 Client TCP connect and `S2C 0xAF` wait

1. `fn:sub_0052A750_NetClientInit@0x0052A750` copies the target IP string and starts background worker thread `fn:sub_0052A680_CltConnectThread@0x0052A680` (`run:2026-12-20-lan-wire`) `[C]`.
2. `fn:sub_0052A680_CltConnectThread@0x0052A680` creates the TCP socket (`data:g_CltSocket@0x00730AE0`) and connects to port `4000` (`0x0052A680..0x0052A74F`, `run:2026-12-20-lan-wire`) `[C]`.
3. `fn:sub_0044BBB0_CltPollConnect@0x0044BBB0` → `fn:sub_0052B050_CltWaitConnectStartRecv@0x0052B050` sets `data:g_CltConnected@0x00882D04 = 1` and spawns `fn:sub_0052AB00_CltRecvThread@0x0052AB00` (`CLTAF conn=1 sock=1312` in `run:2026-12-20-lan-wire`; `THREAD_PRIORITY_ABOVE_NORMAL` detail `[I]`) `[C]`.
4. `fn:sub_0044BAD0_CltWaitInitAF@0x0044BAD0` pumps received system packets (`fn:sub_0052A8B0_CltSysQueuePop@0x0052A8B0` → `fn:sub_0045C850_CltSysPacketDispatch@0x0045C850`) waiting for `S2C 0xAF` (`run:2026-12-20-lan-wire`; `10,000` ms timeout branch `[I]`) `[C]`.

## 2. Pre-game C2S opcodes (`0x67..0x70`, queue 0)

Every C2S packet is sent raw (uncompressed, unframed) via `fn:sub_0052AE50_ClientSendMsg@0x0052AE50` → `fn:sub_0052AE00_CltTcpSend@0x0052AE00` (`[C]` in [net/0004](0004-wire-framing-huffman.md) § 1, `run:2026-12-20-lan-wire`). On the server, `fn:sub_0052B100_SrvPacketFrame@0x0052B100` routes opcodes `>= 0x67` to queue 0; `fn:sub_0052CFE0_SrvDrainMessages@0x0052CFE0` drains queue 0 into `fn:sub_0053F100_SrvClientMsgDispatch@0x0053F100` (10-entry jump table at `0x0053F39C` covering `0x67..0x70`) using lengths from `fn:sub_0052BC20_SrvPacketGetSize@0x0052BC20` (`[C]` for observed `0x67`, `0x68`, `0x69`, `0x6B`, `0x6C`, `0x6D`, `0x70` in `run:2026-12-20-lan-wire`; `[I]` for unobserved `0x6A`, `0x6E`, `0x6F`).

| Opcode | Wire len (B) | Client sender | Server dispatch target (`0x0053F39C`) & handler | Wire layout & semantics | Tag |
|---|---:|---|---|---|---|
| `0x67` | `46` (`0x2E`) | `fn:sub_00477CA0_ClientGameCreateMsg@0x00477CA0` (called `0x0044F45E` for Host/SP) | `0x0053F130` → `fn:sub_0052C330_SrvValidateCreate67@0x0052C330`, `fn:sub_00530BF0_GameCreate@0x00530BF0` | **CreateGame** (host / SP). See § 2.1 (`run:2026-12-20-lan-wire`). | C |
| `0x68` | `37` (`0x25`) | `fn:sub_00477F70_CltSendJoinGame68@0x00477F70` (unattached on slot 2 `[I]`) | `0x0053F1AF` → `fn:sub_0053EFF0_SrvJoinPreCheck@0x0053EFF0`, `fn:sub_0052C690_SrvValidateJoin68@0x0052C690`, `fn:sub_0052FA50_SrvJoinGame68@0x0052FA50` | **JoinGame** (remote joiner). See § 2.2 (`run:2026-12-20-lan-wire`). | C |
| `0x69` | `1` | `fn:sub_00477EE0_CltSendLeaveGame69@0x00477EE0` | `0x0053F286` → `0x0052C8E0` (`client->state == 4`), `fn:sub_005303D0_SrvLeaveGame69@0x005303D0` | **LeaveGame**: saves all clients, drains `0xB3`, sends `0xB0`, flushes `0x05 0x06`, broadcasts `0x5C`/`0x5A`, disconnects (§ 6, `run:2026-12-20-lan-wire`). | C |
| `0x6A` | `1` | `fn:sub_00478010_CltSendGameListQuery6A@0x00478010` (`0` callers in 1.14d) | `0x0053F2AD` → `fn:sub_0052E9B0_SrvHandleGameList6A@0x0052E9B0` → `fn:sub_0052E8E0_SrvSendGameListB2@0x0052E8E0` | **QueryGameList**: server replies with one 53-byte `S2C 0xB2` per active game plus an end-of-list `0xB2` with `game_id = 0xFFFF`. Unused by 1.14d client. | I |
| `0x6B` | `1` | `fn:sub_00477DA0_CltSendEnterGame6B@0x00477DA0` (tail-jumped from `fn:sub_0045C910_CltPkt02LoadDone@0x0045C910`) | `0x0053F2CF` → `0x0052C550` (`client->state == 1`), `fn:sub_00530190_SrvJoinAct@0x00530190` | **EnterGame**: loads uploaded `.d2s`, spawns player into act and transitions `state 1 → 2 → 3 → 4` (§ 4, `run:2026-12-20-lan-wire`). | C |
| `0x6C` | `7 + chunk_len` | `fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0` (called `0x0044E2AA` for modes `6, 7, 8, 9`) | `0x0053F2F1` → `fn:sub_0052DB10_SrvHandleSaveUpload6C@0x0052DB10` → `fn:sub_00538CE0_ClientAppendSaveChunk@0x00538CE0` | **SaveUploadChunk**: uploads local `.d2s` file in `<= 255`-byte chunks + 1 uninitialized pad byte before `0x6B` (§ 3.1, `run:2026-12-20-lan-wire`). | C |
| `0x6D` | `13` (`0x0D`) | `fn:sub_00477DD0_CltSendPing6D@0x00477DD0` (every ~5 s) | `0x0053F18F` → `0x0052C400` → `0x005389A0` | **Ping**: `+1..+4: u32 tick`, `+5..+8: u32 delay_div2`, `+9..+12: u32 opaque_param`. Server replies 33-byte `S2C 0x8F` `Pong` (`45` pairs in `run:2026-12-20-lan-wire`). | C |
| `0x6E` | `1` | *(none)* | `0x0053F341` → `fn:sub_00530270_SrvHandleDrop6E@0x00530270` → `0x0052CAF0` | **Drop/Timeout**: removes/cleans up dropped client. | I |
| `0x6F` | `0` | *(none)* | `0x0053F276` (no-op) | Disabled (`SrvPacketGetSize` returns `0`). | I |
| `0x70` | `1` | *(local server-only synthetic)* | `0x0053F369` | **DisconnectNotify**: injected locally into queue 0 by `fn:sub_0052B750_SrvOnClientDisconnect@0x0052B750` when a client TCP socket closes (`Q0 op=0x70` on `cid=2, 3, 1` in `run:2026-12-20-lan-wire`); never transmitted on the wire. | C |

### 2.1 `C2S 0x67` (`CreateGame`, 46 B) layout and validation

Built by `fn:sub_00477CA0_ClientGameCreateMsg@0x00477CA0` (`0x00477CA0..0x00477D9F`) and checked by `fn:sub_0052C330_SrvValidateCreate67@0x0052C330` (`0x0052C330..0x0052C3FF`, live wire layout confirmed in `run:2026-12-20-lan-wire`: `name=''`, `type=2`, `class=1`, `char='MpNovaHost'`, `flags=0x00100004`, `locale=0`; validation refusal branches `[I]`) `[C]`:

| Offset | Size | Type | Field | Notes |
|---:|---:|---|---|---|
| `+0` | 1 | `u8` | `opcode` | `0x67`. |
| `+1` | 16 | `char[16]` | `game_name` | NUL-terminated game name (empty `""` for local TCP/IP host; server verifies NUL within 16 B). |
| `+17` (`0x11`) | 1 | `u8` | `game_type` | `0x00477CB9..0x00477CE3` switches on `g_GameType@0x007A0610`: `0` (SP) → `3`, `6` (Open Host) → `1`, `8` (Local TCP/IP Host) → `2` (`type=2` confirmed live in `run:2026-12-20-lan-wire`, matching ADR-0008 `game+0x6A == 2`), other → `0`. Stored at `game+0x6A`. |
| `+18` (`0x12`) | 1 | `u8` | `char_class` | `0..6` (server validates `< 7`). |
| `+19` (`0x13`) | 1 | `u8` | `arena_template` | From `[0x007A0438]+0x20D`. |
| `+20` (`0x14`) | 1 | `u8` | `arena_unk_210` | From `[0x007A0438]+0x210`. |
| `+21` (`0x15`) | 16 | `char[16]` | `char_name` | NUL-terminated character name (server verifies NUL within 16 B). |
| `+37` (`0x25`) | 2 | `u16 LE` | `arena_flags` | From `[0x007A0438]+0x207`. |
| `+39` (`0x27`) | 4 | `u32 LE` | `game_flags` | From `[0x007A0438]+0x209`; defaults to `0x00100004` if `0` (`0x00100004` observed live). Server requires `(game_flags & 0x6) != 0`. Bit 11 (`0x800`) = Hardcore, bits 12..14 = difficulty (`0` Normal / `1` Nightmare / `2` Hell), bit 20 (`0x100000`) = Expansion, bit 21 (`0x200000`) = Ladder. |
| `+43` (`0x2B`) | 1 | `u8` | `cfg_20e` | From `[0x007A0438]+0x20E`. |
| `+44` (`0x2C`) | 1 | `u8` | `cfg_20f` | From `[0x007A0438]+0x20F`. |
| `+45` (`0x2D`) | 1 | `u8` | `locale` | From `0x00525150()`; server validates `<= 0x0E`. |

On passing `SrvValidateCreate67`, `fn:sub_00530BF0_GameCreate@0x00530BF0` allocates game ID `1`, creates the host client record via `fn:sub_00539A30_ClientCreate@0x00539A30`, queues `S2C 0x01` (`fn:sub_0053B340_SendGameFlags01@0x0053B340`) and `S2C 0x00` (`fn:sub_0053B320_SendBytePacket@0x0053B320`), advances `client->state` to `1` via `fn:sub_005386D0_ClientSetState@0x005386D0`, and queues `S2C 0x02` (`GameLogonSuccess`) (`run:2026-12-20-lan-wire`) `[C]`.

### 2.2 `C2S 0x68` (`JoinGame`, 37 B) layout and validation

Built by `fn:sub_00477F70_CltSendJoinGame68@0x00477F70` (`0x00477F70..0x00478000`; wire layout `[C]` in `run:2026-12-20-lan-wire`: `token=1`, `ver=0x0E`, `c1=0xED5DCC50`, `c2=0x91A519B6`, `class=1`, `char='MpTankJoin'`, `locale=0`; Classic `mode_const1 = 0x2185EDD6` and client sender function `[I]`):

| Offset | Size | Type | Field | Notes |
|---:|---:|---|---|---|
| `+0` | 1 | `u8` | `opcode` | `0x68`. |
| `+1` | 4 | `u32 LE` | `game_hash` | From `dword [0x007A05C0]` (`0` in local LAN join). |
| `+5` | 2 | `u16 LE` | `game_token` | From `word [0x007A0520]`; must be `1` for local LAN host (`0x0053EFF9`, `1` observed live). |
| `+7` | 1 | `u8` | `char_class` | `0..6` (from `0x0047AA20()` or `byte [0x007A0522]`). |
| `+8` | 4 | `u32 LE` | `game_version` | `0x0E` (`14`) in 1.14d (from `[0x0044D540() + 0x5C]()`, `0x0E` observed live). |
| `+12` (`0x0C`) | 4 | `u32 LE` | `mode_const1` | `0x2185EDD6` when `0x00408F20() == 0` (Classic `[I]`); **`0xED5DCC50`** (`(0x2185EDD6 + 0xCBD7DE7A) & 0xFFFFFFFF`, correcting Phase 2's carry typo `0xED5CCC50`) when non-zero (Expansion, `0x00477F8E..0x00477FA1`, `0xED5DCC50` observed live in `run:2026-12-20-lan-wire`). |
| `+16` (`0x10`) | 4 | `u32 LE` | `mode_const2` | Constant `0x91A519B6` (`0x00477FA4`, observed live). |
| `+20` (`0x14`) | 1 | `u8` | `locale` | From `0x00525150()` (`0` observed live). |
| `+21` (`0x15`) | 16 | `char[16]` | `char_name` | NUL-terminated character name copied from `0x007A05C4` (`0x00477FCF..0x00477FE1`; trailing bytes after the NUL hold uninitialized client stack bytes, observed live). |

Server processing (`0x0053F1AF`) runs three stages in order (accept path `[C]` in `run:2026-12-20-lan-wire`; refusal return codes `0x06`/`0x0F`/`0x10` and `SrvValidateJoin68` failure branches stay `[I]`):

1. `fn:sub_0053EFF0_SrvJoinPreCheck@0x0053EFF0` (`0x0053EFF0..0x0053F0F8`):
   - `game_token != 1` or no active game found (`0x0052C060`/`0x0052E860`) → returns `0x06` `[I]`.
   - `game_version != 0x0E` (`0x0053F031`) → returns `0x10` `[I]`.
   - `game->num_clients >= 8` (`[ebx+0x8C] >= 8`, `0x0053F051`) → returns `0x0F` `[I]`.
   - Empty / 1-char character name (`char_name[0] == 0 || char_name[1] == 0`) or duplicate character name already in the game (`fn:sub_0053EFF0_SrvJoinPreCheck@0x0053EFF0`, `0x0053F060..0x0053F0F8`) → returns `0x06` `[I]`.
   - Any non-zero return causes `0x0053F1AF` to call `fn:sub_0053B260_SendJoinRejectB4@0x0053B260(cid, reason)` and drop the client `[I]`.
2. `fn:sub_0052C690_SrvValidateJoin68@0x0052C690` (`0x0052C690..0x0052C750`): checks `char_name` NUL-termination within 16 B, `locale < 0x0E`, `char_class < 7`, and character-name alphabet (`0x0052C5B0`); failure rejects and disconnects `[I]`.
3. `fn:sub_0052FA50_SrvJoinGame68@0x0052FA50`: creates the client slot (`fn:sub_00539A30_ClientCreate@0x00539A30`), calls `fn:sub_0052C260_SrvSendInitialJoin0100@0x0052C260` (which queues `S2C 0x01` `GameFlags` and `S2C 0x00` `GameLoading` and sets `client->state = 1` via `fn:sub_005386D0_ClientSetState@0x005386D0`), and queues `S2C 0x02` (`GameLogonSuccess`, 1 B; bundled with `0x01`/`0x00`/`0x8F` in the first compressed flush in `run:2026-12-20-lan-wire`) `[C]`.

## 3. Character `.d2s` save transfer (`C2S 0x6C` upload and `S2C 0xB3` save-back)

### 3.1 Client `.d2s` upload (`C2S 0x6C`)

Immediately after `0x0044F45E` (`0x67`) or `0x0044F4B0` (`0x68`), the client calls `0x0044E200` (`0x0044F4E0`) before entering the main S2C packet pump (`0x0044F4E5+`) (`run:2026-12-20-lan-wire`) `[C]`. Inside `0x0044E200` (`0x0044E28C..0x0044E2AE`), whenever `g_GameType` is `8` or `9` (local TCP/IP host/join `[C]`; `6`/`7` Open modes `[I]`), the client calls `fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0(1)` without waiting for `S2C 0x01` or `S2C 0x02` (interleaved `0x6D` pings may appear between `0x6C` chunks). Because TCP is FIFO and `0x6B` is only sent after `CltSendSaveUpload6C` returns and `S2C 0x02` is pumped, every `0x6C` chunk arrives at the server before `C2S 0x6B` (`run:2026-12-20-lan-wire`) `[C]`.

`fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0` (`0x004781D0..0x00478340`) loads the local `.d2s` file into memory via `fn:sub_00478040_CltReadLocalD2S@0x00478040` and chunks it as follows (`[C]` for non-zero remainder `[255, 255, 255, 255, 255, 155]` = `1,430` B verified byte-for-byte for both host and joiner in `run:2026-12-20-lan-wire`; zero-remainder `total_size % 255 == 0` empty trailing chunk `[I]`):

| Offset | Size | Type | Field | Notes |
|---:|---:|---|---|---|
| `+0` | 1 | `u8` | `opcode` | `0x6C`. |
| `+1` | 1 | `u8` | `chunk_len` | `0xFF` (`255`) for each of the `total_size // 255` full chunks; then one final chunk with `chunk_len = total_size % 255` (`fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0` sends a 7-byte trailing packet even when `total_size % 255 == 0` `[I]`). |
| `+2` | 4 | `u32 LE` | `total_size` | Total `.d2s` byte length. |
| `+6` | `chunk_len` | `u8[]` | `data` | Next `chunk_len` bytes of the `.d2s` file. |
| `+6 + chunk_len` | 1 | `u8` | `pad` | **1 uninitialized stack pad byte** included because both `CltSendSaveUpload6C` and `fn:sub_0052BC20_SrvPacketGetSize@0x0052BC20` (`0x0052BD10`) use length `pkt[1] + 7` instead of `pkt[1] + 6` (live values `0xBA` on full chunks and `0x67` on final chunk observed in `run:2026-12-20-lan-wire`). |

On the server (`0x0053F2F1` → `fn:sub_0052DB10_SrvHandleSaveUpload6C@0x0052DB10` → `fn:sub_00538CE0_ClientAppendSaveChunk@0x00538CE0`, normal upload path `[C]` in `run:2026-12-20-lan-wire`; `>= 0x2000` assertion / rejection `[I]`):

1. `0x0053F2F1` validates `total_size < 0x2000` (8,192 B, matching the 8 KiB cap in `save/d2s`); larger values fail the assertion / reject the upload `[I]`.
2. On the first chunk (`client+0x17C == NULL`), `fn:sub_00538CE0_ClientAppendSaveChunk@0x00538CE0` allocates a `total_size`-byte buffer at `client+0x17C`, records `client+0x180 = total_size`, and resets `client+0x188 = 0` (bytes received) `[C]`.
3. Each chunk copies `chunk_len` bytes from `pkt+6` into `buf + received` (ignoring the trailing pad byte at `pkt+6+chunk_len`), advances `received += chunk_len`, and checks `received <= total_size` (`0x00538CE0`) `[C]`.
4. When `received == total_size`, sets completion flag `client+0x3D4 |= 0x08` and computes/stores the save header tag at `client+0x18C` via `0x00531E30(buf)` (`run:2026-12-20-lan-wire`) `[C]`.

### 3.2 Server `.d2s` save-back (`S2C 0xB3`)

In open/LAN games (`game+0x6A == 2` `[C]` in `run:2026-12-20-lan-wire`; `game+0x6A == 1` `[I]`), the server serialises the player's updated `.d2s` and streams it back to the client using `S2C 0xB3` (`fn:sub_0052E110_SendSaveStreamB3@0x0052E110`, `0x0052E110..0x0052E31F`) `[C]`:

| Offset | Size | Type | Field | Notes |
|---:|---:|---|---|---|
| `+0` | 1 | `u8` | `opcode` | `0xB3`. |
| `+1` | 1 | `u8` | `chunk_len` | `min(255, remaining)` (`1..255`). Total packet length = `chunk_len + 7` (`fn:sub_0052B920_CltPacketGetSize@0x0052B920` returns `pkt[1] + 7`). |
| `+2` | 1 | `u8` | `is_first` | `1` when `offset == 0` (starts a new reassembly buffer on the client), `0` on continuation chunks. |
| `+3` | 4 | `u32 LE` | `total_size` | Total `.d2s` byte length. |
| `+7` | `chunk_len` | `u8[]` | `data` | Slice of serialized `.d2s` bytes. |

Throttling, retry, and client commit behaviour (`fn:sub_0052E110_SendSaveStreamB3@0x0052E110`, `fn:sub_0045C620_CltRecvSaveChunkB3@0x0045C620`):

- **Throttled streaming during gameplay (`[C]`, raised in part):** `fn:sub_0052E320_ClientFlushPackets@0x0052E320` calls `SendSaveStreamB3` while the player remains in game, emitting one `<= 255`-byte chunk interleaved with normal game flushes (observed live on `cid=1` after joiner exit saved all clients: 6 chunks `[255, 255, 255, 255, 255, 155]` interleaved with game flushes in `run:2026-12-20-lan-wire`; exact `client+0x184 = 5` 6-flush reload counter `[I]`).
- **Save-and-exit drain (`[C]`):** `0x0052E260` / `0x0052E2A0` (called from `fn:sub_005303D0_SrvLeaveGame69@0x005303D0` at `0x00530481`) loops until every remaining `0xB3` chunk has been transmitted back-to-back (`6` chunks drained for `cid=3` and `6` for `cid=1` in `run:2026-12-20-lan-wire`).
- **Send-failure drop (`[I]`):** consecutive send failures in `0x0052E110` increment `client+0x1C4`; reaching `>= 3` drops the client.
- **Client reassembly & write (`[C]`):** `fn:sub_0045C850_CltSysPacketDispatch@0x0045C850` dispatches `0xB3` to `fn:sub_0045C620_CltRecvSaveChunkB3@0x0045C620` (`0x0045C620..0x0045C6CF`), which resets `0x007A5224`/`0x007A5228` when `is_first != 0`, appends `chunk_len` bytes, and on `offset == total_size` invokes `fn:sub_0045C520_CltWriteSavedD2S@0x0045C520` (`0x0045C520..0x0045C61F`) to write `<save_dir><char_name>.d2s` (both `out-host.d2s` and `out-join.d2s` matched the reassembled `0xB3` wire streams byte-for-byte in `run:2026-12-20-lan-wire`; `< 8` B / bad-magic refusal branch `[I]`).

## 4. `C2S 0x6B` validation, `S2C 0xB4` refusal codes, and hand-off to in-game loop

### 4.1 `C2S 0x6B` → `SrvJoinAct` → `ClientAddPlayerToGame`

When the client receives `S2C 0x02` (`GameLogonSuccess`), `fn:sub_0045C910_CltPkt02LoadDone@0x0045C910` tail-jumps directly to `fn:sub_00477DA0_CltSendEnterGame6B@0x00477DA0`, transmitting 1-byte `C2S 0x6B` (`run:2026-12-20-lan-wire`) `[C]`. The server checks `client->state == 1` (`0x0052C550`) and invokes `fn:sub_00530190_SrvJoinAct@0x00530190` → `fn:sub_00539760_ClientAddPlayerToGame@0x00539760` (`0x00539760..0x00539A2F`), which loads the uploaded `.d2s` (`fn:sub_005345A0_PlayerLoad@0x005345A0` → `fn:sub_00534520_PlayerLoadFromClient@0x00534520` → `D2S_ReadSave`) on the valid path (`[C]` `run:2026-12-20-lan-wire`) and validates the following refusal rules in order (`[I]`, unreached on valid saves):

1. **Classic game vs Expansion class (`0x005397AA..0x005397E5`):** if `game->is_expansion == 0` (`[game+0x70] == 0`) and `char_class >= 5` (Druid/Assassin) → returns `0x18` `[I]`.
2. **`.d2s` load (`0x005397E8..0x00539845`):** if no uploaded save is present (`client+0x17C == NULL` or incomplete), returns `0x0E`; if `D2S_ReadSave` fails (bad header, checksum, version, or corrupt section), its non-zero error code is returned directly `[I]`. On success in game types `1`/`2`, the temporary upload buffer at `client+0x17C` is freed (`0x00538F10`) `[I]`.
3. **`.d2s` status-word rules (`[client+0x0A]`, `0x00539846..0x005398E7`):** `[I]`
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

Every transition writes `client+0x04` via `fn:sub_005386D0_ClientSetState@0x005386D0`, observed in exact sequence `[(0, 1), (1, 2), (2, 3), (3, 4)]` on both host (`cid=1`) and joiner (`cid=3`) in `run:2026-12-20-lan-wire` `[C]`:

1. **`state = 0` (created):** `fn:sub_00539A30_ClientCreate@0x00539A30` initialises the slot on `0x67`/`0x68` `[C]`.
2. **`state = 1` (awaiting `0x6B`):** set after queueing `S2C 0x01` (`GameFlags`) and `S2C 0x00` (`GameLoading`), immediately before queueing `S2C 0x02` (`GameLogonSuccess`) (`0x00530E17` for host; `0x0052FB90` via `fn:sub_0052C260_SrvSendInitialJoin0100@0x0052C260` for joiner) `[C]`.
3. **`state = 2` (act loading):** on valid `C2S 0x6B`, after `ClientAddPlayerToGame` queues initial character state (`S2C 0x59`/`0x76`/`0x94`/`0x22`/`0x23`/`0x5E`/`0x28`/`0x29`/`0x0B`/`0x5F`/`0x1D..0x1F`/`0x9C`/`0x9D`), `fn:sub_0052C210_SrvLoadClientAct@0x0052C210` queues 12-byte `S2C 0x03` (`LoadAct`) and sets `client->state = 2` (`ret=0x00530224`) `[C]`.
4. **`state = 3` (act placed, pending room sync):** `fn:sub_005394A0_PlayerPlaceInAct@0x005394A0` places the player unit, queues initial map/unit packets (`S2C 0x07` `MapRevealRoom`, `0x15` `ReassignUnit`, `0x51`/`0x59`/`0x5B`, etc.), and sets `client->state = 3` (`ret=0x00530248`) `[C]`.
5. **`state = 4` (in-game):** on the next tick, `fn:sub_0052D440_ClientsRoomSync@0x0052D440` (`ret=0x0052D5B3`) queues 1-byte `S2C 0x04` (`LoadComplete`) and sets `client->state = 4`, entering the steady-state in-game loop (`net/messages` C2S `0x00..0x66` / S2C `0x00..0xAE`) `[C]`.

## 5. System S2C opcodes (`0xAF..0xB4`)

`fn:sub_0052A8D0_CltStreamFrame@0x0052A8D0` routes S2C opcodes `>= 0xAF` into the client system queue (`fn:sub_0052A8B0_CltSysQueuePop@0x0052A8B0` → `fn:sub_0045C850_CltSysPacketDispatch@0x0045C850`, `0x0045C850..0x0045C8AF`), while `0x00..0xAE` go to `fn:sub_0045F7B0_CltPacketDispatch@0x0045F7B0` (`[C]` for observed `0xAF`, `0xB0`, `0xB3` in `run:2026-12-20-lan-wire`; `[I]` for unobserved `0xB1`, `0xB2`, `0xB4`):

| Opcode | Wire len (B) | Server sender | Client handler (`CltSysPacketDispatch`) | Semantics | Tag |
|---|---:|---|---|---|---|
| `0xAF` | `2` | `fn:sub_0052B720_SrvOnClientConnect@0x0052B720` (`{0xAF, 0x01}` raw on TCP `[C]`); `fn:sub_0052B780_CltSendLoopbackInitAF@0x0052B780` (`{0xAF, 0x00}` on loopback `[I]`) | `0x0045C86A`: sets `dword [0x007A0618] = 1` | Compression negotiation / transport-ready handshake. `pkt[1] != 0` flips TCP S2C Huffman decompression on in `CltStreamFrame` (`3` live `AF 01` frames + `CLTAF comp=1` in `run:2026-12-20-lan-wire`; see [net/0004](0004-wire-framing-huffman.md) § 5). | C |
| `0xB0` | `1` | `fn:sub_0053B220_SendGameEndB0@0x0053B220` | `0x0045C878`: clears `dword [0x007A0618] = 0` | Game-end / server disconnect signal (`2` live compressed frames `03 20 80` in `run:2026-12-20-lan-wire`). | C |
| `0xB1` | `0` | *(none)* | No-op | Disabled (`CltPacketGetSize` returns `0`). | I |
| `0xB2` | `53` (`0x35`) | `fn:sub_0053B1B0_SendJoinInfoB2@0x0053B1B0` (from `fn:sub_0052E8E0_SrvSendGameListB2@0x0052E8E0`) | `0x0045C850` default (`ret` — ignored) | `+1..+16: char game_name[16]`, `+17..+48: 32 B uninitialized stack`, `+49..+50: u16 player_count`, `+51..+52: u16 game_id` (`0xFFFF` = end sentinel). | I |
| `0xB3` | `7 + pkt[1]` | `fn:sub_0052E110_SendSaveStreamB3@0x0052E110` | `fn:sub_0045C620_CltRecvSaveChunkB3@0x0045C620` → `fn:sub_0045C520_CltWriteSavedD2S@0x0045C520` | `.d2s` save-back chunk (§ 3.2, `18` chunks / `3` complete save-backs in `run:2026-12-20-lan-wire`). | C |
| `0xB4` | `5` | `fn:sub_0053B260_SendJoinRejectB4@0x0053B260` | `fn:sub_0045C6D0_CltHandleJoinRejectB4@0x0045C6D0` | Join / load refusal reason code (§ 4.2). | I |

## 6. Clean game leave (`C2S 0x69`)

When a player selects Save and Exit, `fn:sub_00477EE0_CltSendLeaveGame69@0x00477EE0` transmits 1-byte `C2S 0x69` (`run:2026-12-20-lan-wire`) `[C]`. On the server, `0x0053F286` verifies `client->state == 4` (`0x0052C8E0`) and invokes `fn:sub_005303D0_SrvLeaveGame69@0x005303D0` (`0x005303D0..0x0053058F`), which executes in order (confirmed live on both joiner `cid=3` and host `cid=1` in `run:2026-12-20-lan-wire`; `Sleep(100)` duration and non-`0x69` `SendDirectExit06` path `[I]`) `[C]`:

1. Saves all clients (`0x0052CA10`), serialising every active client's updated `.d2s` into its outbound save buffer (also triggering throttled `0xB3` streaming for remaining clients such as host `cid=1` when joiner `cid=3` exits).
2. Queues 1-byte `S2C 0x05` (`UnloadComplete`) into the client's batch queue.
3. For `game+0x6A == 2` (local TCP/IP; `== 1` `[I]`), drains every remaining `.d2s` chunk immediately via direct `NetSendToClient(flags=0)` calls inside `fn:sub_0052E110_SendSaveStreamB3@0x0052E110` (`0x00530481`).
4. Queues 1-byte `S2C 0x06` (`GameExitSuccess`) into the batch queue (right behind `0x05`), sends 1-byte `S2C 0xB0` immediately via direct `NetSendToClient(flags=0)` (`fn:sub_0053B220_SendGameEndB0@0x0053B220`, wire `03 20 80`), and THEN flushes the queued `05 06` batch via `fn:sub_0052E320_ClientFlushPackets@0x0052E320` (`0x005304A6`, wire `03 61 08`). Thus the **actual S2C TCP wire order** on `C2S 0x69` is `S2C 0xB3` (all chunks) → `S2C 0xB0` → `S2C 0x05 0x06` (`run:2026-12-20-lan-wire`).
5. Broadcasts `S2C 0x5C` (`PlayerLeftGame`) and `S2C 0x5A` (`EventMessage`) leave events to remaining players (observed on `cid=1` when `cid=3` exited).
6. Calls `Sleep(100)` (`0x64` ms at `0x00530572` `[I]`) and disconnects the client (`0x0052B570`), firing `DISC` → synthetic `Q0 0x70`.

## Confidence & open questions

- **Confidence level:** live two-client TCP/IP loopback capture (`run:2026-12-20-lan-wire`, `tools/netmsg.py check-lan-wire`, `workspace/logs/r76p3/check-lan-wire.txt`) confirmed the end-to-end port-4000 listener, `cid=2` reachability probe, `C2S 0x67`/`0x68`/`0x6C`/`0x6B`/`0x6D`/`0x69`/`0x70`, `S2C 0xAF`/`0x01`/`0x00`/`0x02`/`0x03`/`0x04`/`0xB3`/`0xB0`/`0x05`/`0x06`, `client->state` `0 → 1 → 2 → 3 → 4`, and byte-for-byte `.d2s` upload & save-back parity (`0` errors, `0` unaccounted bytes, `51` symbols raised `I → C` in `re/symbols.csv`). Unreached refusal paths (`S2C 0xB4` reasons `0x01..0x1A`, `>= 0x2000` cap, `total_size % 255 == 0` empty trailing chunk, `>= 3` `0xB3` send-failure drop), Classic `mode_const1 = 0x2185EDD6`, `CltSendJoinGame68` (ran on unattached slot 2), and dead/unused opcodes (`0x6A`/`0x6E`/`0x6F`/`0xB1`/`0xB2`) remain honestly `[I]`.
- **Plan 0076 Open Question 1 — settled (`[C]` / `[I]`):** static audit (`[I]`) shows zero UDP sockets (`5/5` `socket()` calls are `SOCK_STREAM` TCP) and zero callers of `C2S 0x6A`; live capture (`[C]`, `run:2026-12-20-lan-wire`) reveals the client opens an empty TCP reachability probe (`cid=2`, receives `AF 01`, sends `0` bytes, disconnects) on IP-box OK before opening the actual join TCP connection (`cid=3`) on character-select OK.
- **Unobserved/non-LAN paths left out of scope:** `0x6D+9..12` is documented only as an opaque echoed `u32` (ADR-0042); `0xB4` reasons `0x19`/`0x1A` and Battle.net/MCP realm-join branches (`g_GameType` `3`/`4`/`5`) are outside ADR-0042 scope.

## Reproducing

- Static disassembly & jump tables (`0x0053F39C`, `0x0045C7E8`): verified against pinned `workspace/runtime/game/game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`).
- Live two-client loopback wire capture & verification: `run:2026-12-20-lan-wire` in [net/experiments.md](experiments.md#run2026-12-20-lan-wire) (`tools/gdb/net-lan-wire.gdb`, `tools/netmsg.py check-lan-wire`, `workspace/logs/r76p3/check-lan-wire.txt`, 16-line `workspace/logs/r76p3/manifest.sha256`).
