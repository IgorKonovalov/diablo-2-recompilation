---
spec: net/messages
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [sim/frame, save/d2s]
consumed_by: [sim/frame, skills/dispatch, items/inventory, items/use, items/trade, items/cube, items/vendors, items/economy, items/sockets-runewords, anim/movement, path/search, quests/progression, quests/travel, player/creation, player/party, hirelings, objects, drlg/lifecycle, drlg/warps, monsters/spawn, monsters/special, monsters/stats, monsters/ai/machinery, combat/damage, combat/delivery, stats/aggregate, stats/states]
tags: {C: 238, I: 265, L: 3}
updated: 2026-12-20
---

# In-game message catalogue: framing, dispatch, wire codecs, C2S 0x00..0x66 and S2C 0x00..0xAE

## Purpose

This specification defines the complete in-game message layer of Diablo II: Lord of Destruction 1.14d in both
directions: how client-to-server (C2S) requests `0x00..0x66` (`103` slots of `data:g_SrvPacketTable@0x006E0D18`) are
sized, framed, queued, drained between server ticks, mode-gated, and validated; how server-to-client (S2C) updates
`0x00..0xAE` (`175` slots of `data:g_ClientPktHandlers@0x007114D0`) are packed into `0x208`-byte batches, flushed,
framed, and dispatched in two stages (`f0` immediate and `f2` per-unit deferred); and the exact bit-level wire layouts
of every variable-length and bit-packed message. Scope is [ADR-0026](../../adrs/0026-scope-in-game-message-layer.md):
TCP/UDP sockets, Huffman stream compression (`0x006C03A0`), encryption, Battle.net / MCP / realm traffic, Warden
payload internals (`C2S 0x66` and `S2C 0xAE`), wall-clock arrival timing ([ADR-0022](../../adrs/0022-scope-server-frame.md)),
and pre-game/system queue-0 (`C2S 0x67..0x70`, `S2C 0xAF..0xB4`) and host-control queue-2 (`0xFF`) packets are out of
scope and appear only where the sizers and framers branch on their opcode boundaries.

```mermaid
flowchart LR
  c_req["Client action"] --> s_fr["SrvPacketFrame + SrvPacketGetSize<br/>(<= 516 B, 0x01..0x66 -> queue 1)"]
  s_fr --> s_dr["SrvDrainMessages (512 B pop)<br/>-> SrvProcessClientMessage"]
  s_dr --> s_dp["SrvPacketDispatch<br/>(g_SrvPacketTable, mode gate)"]
  s_dp --> sim["Server subsystems & GameTick"]
  sim --> s_q["ClientQueuePacket<br/>(0x208 B batches, cap 512 B)"]
  s_q --> s_fl["ClientFlushPackets -> NetSendToClient"]
  s_fl --> c_fr["CltLoopbackFrame / CltStreamFrame<br/>+ CltPacketGetSize (<= 516 B)"]
  c_fr --> c_s1["Stage 1: CltPacketDispatch (f0)"]
  c_s1 -->|"f2 != NULL (stride 26 B)"| c_s2["Stage 2: CltDeferredUnitDispatch (f2)"]
```

## Entry points

| When | Function | Tag |
|---|---|---|
| Inbound C2S bytes pushed locally (`0x006BF3AB`) or assembled from a network stream (`0x006C0911`) | `fn:sub_0052B100_SrvPacketFrame@0x0052B100` → `fn:sub_0052BC20_SrvPacketGetSize@0x0052BC20` | [C] local push (`238` `CSZ` calls, `0` mismatches, `run:2026-12-20-netmsg`); [I] remote stream caller (`0x006C0911`) |
| Each host loop pass before `ServerGamesFrame`, or inside `ClientWaitDrain` ([sim/frame § C](../sim/frame.md#c-the-message-drain)) | `fn:sub_0052CFE0_SrvDrainMessages@0x0052CFE0` → `fn:sub_0053F3D0_SrvProcessClientMessage@0x0053F3D0` → `fn:sub_0054D750_SrvPacketDispatch@0x0054D750` | [C] queue-1 unpack, game lock and dispatch (`178` in-game packets across `46` opcodes, `run:2026-12-20-netmsg`, `run:2026-11-04-ground-emu`); [I] `512` B stack pop truncation (`0x0052D049`) |
| Any `D2Game` S2C builder queues an in-game update (`130` `.text` call sites in `0x0053B320..0x0053EF30`) | `fn:sub_0053B280_ClientQueuePacket@0x0053B280` (`EDI = client`), `fn:sub_0053EF30_QueueRawPacket@0x0053EF30` | [C] (`2,482` live calls across `79` builders, `run:2026-12-20-netmsg`); [I] `130`-site image scan (`0x0053B280`) |
| Per-frame `ServerGamesFlush` (`0x0052FE29`) or client-leave teardown (`0x005304A6`) | `fn:sub_0052E320_ClientFlushPackets@0x0052E320` → `fn:sub_0052B330_NetSendToClient@0x0052B330` | [C] (`697` flushed batches, `34,506` B, `run:2026-12-20-netmsg`); [I] `3`-batch cap in game types `1`/`2`, `5000` ms keepalive `fn:sub_0052D980_SendKeepalive02@0x0052D980`, and `"PlayerPos"` `0x16` flush `fn:sub_0052DA00_FlushSendPlayerPos16@0x0052DA00` |
| Direct unbatched server send (`0x06` abnormal exit or system `0xAF..0xB4`) | `fn:sub_0053B240_SendDirectExit06@0x0053B240`, `fn:sub_0053B220_SendGameEndB0@0x0053B220` → `fn:sub_0052B330_NetSendToClient@0x0052B330` | [C] `0xAF` (`0x0052B79B`, `3` batches) and `SendGameEndB0` (`1` batch, `run:2026-12-20-netmsg`); [I] `SendDirectExit06` and `0xB2..0xB4` |
| Inbound S2C batch on local loopback or decompressed network stream | `fn:sub_0052AEB0_CltLoopbackFrame@0x0052AEB0` (`local`) / `fn:sub_0052A8D0_CltStreamFrame@0x0052A8D0` (`stream`) → `fn:sub_0052B920_CltPacketGetSize@0x0052B920` | [C] `CltLoopbackFrame` (`701` batches, `run:2026-12-20-netmsg`); [I] `CltStreamFrame` (`0x0052A8D0`) |
| Client frame Stage-1 drain of `g_CltGameQueueHead` (`0x0044C710..0x0044C745`) | `fn:sub_0052A890_CltGameQueuePop@0x0052A890` → `fn:sub_0045F7B0_CltPacketDispatch@0x0045F7B0` | [C] `CltPacketDispatch` (`2,562` dispatches across `67` `f0` handlers, `0` mismatches, `run:2026-12-20-netmsg`); [I] `CltGameQueuePop` (`0x0052A890`) |
| Client unit tick Stage-2 per-unit queue drain (`0x00480912`) | `fn:sub_0045FA40_CltDeferredUnitDispatch@0x0045FA40` | [C] (`469/469` deferred unit dispatches across `11` `f2` handlers, `stride = 26`, `run:2026-12-20-netmsg`) |

## Inputs

### Tables

The framing, sizing, batching, and dispatch loops read no Excel table of their own; individual handlers and bitstream
codecs read the columns below (full semantics belong to each opcode's owning spec). [I] (fn:sub_0052BC20_SrvPacketGetSize@0x0052BC20, fn:sub_0052B920_CltPacketGetSize@0x0052B920)

| Anchor | Used for |
|---|---|
| `tbl:Skills.txt` | `g_pDataTables->nSkills` (`+0xBA0`) skill ID bound on `C2S 0x3C`, `0x3B`, `0x51` and `S2C 0x21..0x23`, `0x7B`, `0x94` |
| `tbl:ItemStatCost.txt` | `Send Bits` (`+0x008`) and `Send Param Bits` (`+0x009`) bit widths in `S2C 0xA8` and `0xAA` state stat-list bitstreams; item bitstream widths in `S2C 0x9C`/`0x9D` ([save/d2s](../save/d2s.md)) |
| `tbl:BodyLocs.txt` | Equipment slot indices `1..10` (`C2S 0x1A..0x1E`) and alternate swap slots `11..12` (`S2C 0x9C`/`0x9D`) |
| `tbl:MonStats.txt`, `tbl:MonStats2.txt`, `tbl:MonUMod.txt` | NPC interaction flags (`+0x0D`) and class count (`+0xA80`) in `C2S 0x4D`, `0x59`; optional component bytes and boss `umod` byte list in `S2C 0xAC` (`fn:sub_0053E2E0_MonUnitPacketBuild@0x0053E2E0`) |
| `tbl:Misc.txt:Transmogrify` | `Transmogrify` (`+0x139`), `TMogType` (`+0xC8`), `TMogMin` (`+0x13A`), `TMogMax` (`+0x13B`) in dormant `C2S 0x4C` (`0x00563FE0`) |
| `tbl:Runes.txt` | `288`-byte (`0x120`) record array (`0x0096CA9C`) patched by uncalled `S2C 0xA6` client handler (`0x00639CC0`) |

### Runtime state

| State | Type | Owner / address | Role |
|---|---|---|---|
| game type & expansion flag | `u8`, `u32` | `struct:Game+0x6A`, `struct:Game+0x70` | `gameType` (`0` single-player, `1`/`2` open/TCP) caps `ClientFlushPackets` at `3` batches; `bExpansion == 0` refuses `C2S 0x60..0x62` |
| frame counter & party lock | `i32`, ptr | `struct:Game+0xA8`, `struct:Game+0x1D28` | Tick stamp read by between-tick C2S handlers ([sim/frame § B](../sim/frame.md#b-gametick)); `(+0x1D28)+8` bit `16` locks `C2S 0x5D`/`0x5E` |
| client message & flush stamps | `u32`, `u32` | `struct:Client+0x3D8`, `struct:Client+0x1B8` | `GetTickCount()` of last drained C2S packet and last S2C batch flush (`>= 5000` ms triggers `0x02` keepalive) |
| client S2C batch chain & free list | ptrs | `struct:Client+0x1C0` | Active and recycled `0x208`-byte S2C batch nodes (`+0x00 u32 used`, `+0x04 u8 payload[0x200]`, `+0x204 next`) |
| client `0x16` unit-coord ring | `55 × 9` B | `struct:Client+0x1CC..+0x3BC` | Queued `{u8 type, u32 guid, u16 x, u16 y}` entries flushed by `SendUnitsCoords16` when `g_SrvSendPlayerPosFlag != 0` |
| client legacy guild metadata | `u16`, `char[4]`, `char[28]` | `struct:Client+0x45E..+0x464` | `guild_flags`, `guild_tag`, and `guild_name` copied into `S2C 0x5B` `+32..` (empty strings in single-player/TCP) |
| player unit mode, flags & seed | `u32`, `u32`, `Seed64` | `struct:Unit+0x10`, `+0xC4`/`+0xC8`, `+0x20` | `dwMode` (`0` dying, `0x11` dead) for `SrvPacketDispatch` mode gate; `seed` drawn only by owning handlers (and dormant `0x4C` / type-0 `0x5F` spam penalty) |
| player interaction & cooldown words | fields | `struct:PlayerData+0x4C`, `+0x60`, `+0x6C`, `+0x94` | Act-change busy flag (`0x48`), NPC intro bits (`0x4D`), last gambled GUID (`0x37`), last waypoint tick (`0x49`, `10,000` ms) |
| transport mode & `PlayerPos` flag | `u32`, `u32` | `data:g_NetMode@0x00882D10`, `data:g_SrvSendPlayerPosFlag@0x00883D4C` | Selects `CltLoopbackFrame` vs Huffman socket send in `NetSendToClient`; registry `"Diablo II"\"PlayerPos"` (default `0`) gates `S2C 0x16` |
| client inbound packet queues | ptr, ptr | `data:g_CltGameQueueHead@0x00882CE4`, `data:g_CltSysQueueHead@0x00882CDC` | FIFO lists of `0x210`-byte framed S2C nodes for in-game (`0x00..0xAE`) and system (`0xAF..0xB4`) packets |
| client deferred slot stride & last op | `u32`, `u32` | `0x007A5230`, `0x007A5234` | Lazy-computed `26`-byte per-unit deferred packet stride (`max(f2 size) + 5`); last Stage-1 opcode dispatched |

### Constants

Under [ADR-0031](../../adrs/0031-constants-of-the-code-image.md), the four code-image dispatch and size tables below have
no closed-form arithmetic rule; every in-game element of all four tables is specified across the `103`-row C2S catalogue
(§ B) and `175`-row S2C catalogue (§ D) and verified element-for-element against the pinned `Game.exe` by
`python3 -I tools/netmsg.py verify-c2s` and `verify-s2c`. [C] (data:g_SrvPacketSizes@0x00730DC0, data:g_SrvPacketTable@0x006E0D18, data:g_CltPacketSizes@0x00730AE8, data:g_ClientPktHandlers@0x007114D0)

| Name | Value | Anchor | Tag |
|---|---|---|---|
| `g_SrvPacketSizes` | `113 × i32` (`0x00..0x70`, `452` B): `0x00..0x66` in § B (`87` fixed, `3` `-1`, `13` `0`); pre-game `0x67..0x70` = `46, 37, 1, 1, 1, -1, 13, 1, 0, 1` | `data:g_SrvPacketSizes@0x00730DC0` | [C] (`verify-c2s`, `238` `CSZ` calls in `run:2026-12-20-netmsg`) |
| `g_SrvPacketTable` | `103 × {u32 handler, u32 flag}` (`0x00..0x66`, `824` B): `12` null + `91` distinct handlers; `+0x04` `flag` (`49` zeros, `54` ones) has `0` readers | `data:g_SrvPacketTable@0x006E0D18` | [C] handlers (`verify-c2s`, `run:2026-11-04-ground-emu`, `run:2026-12-20-netmsg`); [I] `+0x04` `0` readers (`0x0054D775`) |
| `g_CltPacketSizes` | `181 × i32` (`0x00..0xB4`, `724` B): `0x00..0xAE` in § D (`126` fixed, `12` `-1`, `37` `0`); system `0xAF..0xB4` = `-1, 1, 0, 53, -1, 5` | `data:g_CltPacketSizes@0x00730AE8` | [C] (`verify-s2c`, `run:2026-12-20-netmsg`) |
| `g_ClientPktHandlers` | `175 × {u32 f0, i32 size, u32 f2}` (`0x00..0xAE`, `2,100` B): `138/138` enabled `size` fields equal `g_CltPacketSizes`; `2` disabled discrepancies (`0x17` `-1`, `0x80` `4`) | `data:g_ClientPktHandlers@0x007114D0` | [C] table & `138/138` agreement (`verify-s2c`, `run:2026-12-20-netmsg`); [I] `0x17`/`0x80` dead discrepancies |
| framer packet cap | `0x0204` (`516` B) maximum framed message size in both directions | `0x0052B15D`, `0x0052A930`, `0x0052AEF0` | [I] |
| `0x66` / `0xAE` payload cap | `0x01FD` (`509` B); `u16(buf+1) > 509` clamps payload length to `0` (`3..512` B total) | `0x0052BCE5`, `0x0052BA93` | [I] |
| server queue-1 node & pop buffer | `0x5C0`-byte node (`+0x00 u32 client_id`, `+0x04` payload, `+0x5B4 u32 len`); `SrvDrainMessages` pops into `0x200` (`512` B = `4 + 508` B) stack buffer | `0x0052D049`, `fn:sub_006BEAD0_NetQueuePop@0x006BEAD0` | [I] |
| S2C batch node & payload cap | `0x208` B (`+0x00 u32 used`, `+0x04 u8 data[0x200]`, `+0x204 next`); `0x200` (`512` B) payload cap | `fn:sub_0053B280_ClientQueuePacket@0x0053B280`, `fn:sub_005392E0_ClientEnsureBatchSpace@0x005392E0` | [C] `<= 512` B flushed batches (`run:2026-12-20-netmsg`); [I] `0x208` node layout (`0x0053B2D1`) |
| S2C flush batch limit & keepalive | `3` batches (`1,536` B) per `ClientFlushPackets` call in `gameType ∈ {1, 2}` (unbounded in `0`); `5000` ms (`0x1388`) idle `0x02` keepalive | `fn:sub_0052E320_ClientFlushPackets@0x0052E320`, `fn:sub_0052D980_SendKeepalive02@0x0052D980` | [C] unbounded drain in type `0` (`run:2026-12-20-netmsg`); [I] `3`-batch cap & `5000` ms keepalive |
| client deferred unit slot stride | `26` B (`max(f2 row.size) + 5 = 21 + 5`), grown by `+5` slots per reallocation | `fn:sub_0045F610_CltUnitQueueGrow@0x0045F610`, `0x007A5230` | [C] (`469` `CDU` events, `run:2026-12-20-netmsg`) |
| `S2C 0x3E` fixed queue push | `0x22` (`34` B) zeroed stack buffer pushed to `ClientQueuePacket` regardless of `pkt[1] ∈ 7..16` | `fn:sub_0053D130_SendItemStat3E@0x0053D130`, `0x0053D1F5` | [C] (`3` calls -> `3` `0x3E` + `81` `0x00` pkts, `run:2026-12-20-netmsg`) |
| `S2C 0x16` frame length bias | `+13` (`u16(pkt+1) = 9 × count + 13` for `4 + 9 × count` active bytes, leaving `9` zero pad bytes) | `fn:sub_0053E130_SendUnitsCoords16@0x0053E130`, `0x0053E148` | [I] |

## Algorithm

### A. Client-to-server sizing, framing, drain and dispatch

```mermaid
flowchart TD
  in["Inbound client buffer (buf, avail)"] --> sz["A1. SrvPacketGetSize(buf, avail)<br/>via g_SrvPacketSizes[op]"]
  sz --> c1{"op > 0x70 and op != 0xFF,<br/>or u16(outSize) > 516?"}
  c1 -->|yes| d4["Return 4: disconnect client"]
  c1 -->|no| c2{"ret == 0 or<br/>i32(u16(outSize)) > i32(avail)?"}
  c2 -->|yes| d3["Return 3: wait / drop"]
  c2 -->|no| route{"Opcode range"}
  route -->|"0x01..0x66"| q1["Return 1 -> Server queue 1"]
  route -->|"0x67..0x70"| q0["Return 2 -> Pre-game queue 0"]
  route -->|"0xFF"| q2["Return 0 -> Host queue 2"]
  q1 --> pop["A3. SrvDrainMessages: 512 B pop (client_id + <=508 B)<br/>-> SrvProcessClientMessage (lock game, resolve player)"]
  pop --> gate{"A4. SrvPacketDispatch mode gate"}
  gate -->|"0x14, 0x15, 0x3C, 0x43, 0x66"| hdl["g_SrvPacketTable[op].handler(game, player, pkt, len)"]
  gate -->|"0x41: player.dwMode == 0x11"| hdl
  gate -->|"other 85 handlers: PlayerModeAllowed != 0"| hdl
  gate -->|"refused"| r0["Return 0 (0 RNG draws)"]
```

```
A1. SrvPacketGetSize(buf: u8[], avail: u32) → (ret: i32, outSize: i32):   [C] fixed rules & 0x15 (238 CSZ calls, 0 mismatches, run:2026-12-20-netmsg); [I] 0x14, 0x66, 0x6C, 0xFF, negative extra & 0-returns (fn:sub_0052BC20_SrvPacketGetSize@0x0052BC20)
      if avail < 1: return (0, 0)                                         ; *out_size untouched
      op: u8 ← buf[0]
      if op = 0xFF: return (1, 16)                                        ; [I] host control packet (0x0052BC29)
      if op ≥ 0x71: return (0, 0)                                         ; [I] out-of-range opcode (0x0052BC3A)
      sz: i32 ← g_SrvPacketSizes[op]                                      ; data:g_SrvPacketSizes@0x00730DC0
      outSize ← sz
      if sz = 0: return (0, 0)                                            ; [I] 13 disabled slots in 0x00..0x66 + 0x6F (data:g_SrvPacketSizes@0x00730DC0)
      if sz > 0: return (sz, sz)                                          ; [C] 87 fixed C2S sizes in {1,3,5,6,7,9,13,17} (data:g_SrvPacketSizes@0x00730DC0, run:2026-12-20-netmsg)
      switch op:                                                          ; sz = -1 (0x0052BD30 / 0x0052BD40)
        case 0x14, 0x15:                                                  ; 0x0052BC8C..0x0052BCDD
          if (i32) avail < 3: return (0, sz)
          L0: i32 ← SStrLen(buf + 3)                                      ; unbounded scan to first NUL (0x00413750)
          if (i32) avail < L0 + 4: return (0, sz)
          L1: i32 ← SStrLen(buf + 4 + L0)
          if (i32) avail < L0 + L1 + 5: return (0, sz)
          extra: i32 ← (i8) buf[5 + L0 + L1]                              ; [I] signed movsx at 0x0052BCC5 (0 in stock play)
          total: i32 ← L0 + L1 + 6 + extra
          if (i32) avail < total: return (0, sz)
          return (total, total)
        case 0x66:                                                        ; [I] 0x0052BCE0..0x0052BCFF
          if avail < 3 (unsigned): return (0, sz)
          payLen: u16 ← u16_le(buf + 1)
          if payLen > 0x01FD: payLen ← 0                                  ; > 509 clamped to 0 -> 3..512 B
          total: i32 ← (i32) payLen + 3
          return (total, total)
        case 0x6C:                                                        ; [I] pre-game character save chunk, queue 0 (0x0052BD00)
          if avail < 6 (unsigned): return (0, sz)
          total: i32 ← (i32) buf[1] + 7
          return (total, total)

A2. SrvPacketFrame(buf: u8[], avail: u32) → (code: u32, framedLen: u16):  [C] codes 1 & 2 (178 queue-1 + 60 queue-0 pkts, run:2026-12-20-netmsg); [I] codes 0, 3, 4 (fn:sub_0052B100_SrvPacketFrame@0x0052B100)
      (ret, outSize) ← SrvPacketGetSize(buf, avail)
      framedLen ← (u16) outSize
      op: u8 ← buf[0]                                                     ; when avail ≥ 1
      if (op > 0x70 and op ≠ 0xFF) or framedLen > 0x0204: return (4, framedLen)   ; [I] > 516 B or negative-extra wrap -> disconnect (0x0052B12B)
      if ret = 0 or (i32) framedLen > (i32) avail: return (3, framedLen)  ; [I] incomplete or size_rule = 0 -> wait / drop (0x0052B137)
      if op = 0xFF: return (0, 16)                                        ; [I] queue 2 (0x0052B149)
      if op < 0x67: return (1, framedLen)                                 ; [C] 0x01..0x66 -> in-game queue 1 (0x0052B158, run:2026-12-20-netmsg)
      return (2, framedLen)                                               ; [C] 0x67..0x70 -> pre-game/system queue 0 (0x0052B17A, run:2026-12-20-netmsg)

A3. SrvDrainMessages() → SrvProcessClientMessage(raw: u8[], unclippedLen: u32):   [C] queue-1 lock & dispatch (run:2026-12-20-netmsg); [I] 512 B pop clip & discarded rc (fn:sub_0052CFE0_SrvDrainMessages@0x0052CFE0, fn:sub_0053F3D0_SrvProcessClientMessage@0x0053F3D0)
      ; Queue-0 drain runs first, then queue 1, then queue 2 (sim/frame § C1)
      while NetQueuePop(queue: 1, stackBuf512, maxBytes: 0x200) → (ok, unclippedLen):
        ; stackBuf512 holds u32 client_id (+0..3) and min(unclippedLen, 508) payload bytes (+4..511)  [I] (0x0052D049)
        clientId: u32 ← u32_le(stackBuf512 + 0)
        pkt: u8[] ← stackBuf512 + 4
        game ← LockClientGame(clientId)                                   ; 0x0052FEE0; dropped if client in no game [I]
        client.lastMsgTick ← GetTickCount()                               ; struct:Client+0x3D8
        player ← ClientGetPlayer(client, 0)                               ; fn:sub_00537860_ClientGetPlayer@0x00537860
        if player ≠ NULL and player.dwUnitType = 0:
          _ ← SrvPacketDispatch(game, player, pkt, unclippedLen)          ; return code 0..3 discarded at 0x0053F438 [I]
        UnlockGame(game)                                                  ; 0x0052DA90

A4. SrvPacketDispatch(game, player, pkt: u8[], len: u32) → u32:           [C] bounds, mode gate & 46 live handlers (run:2026-11-04-ground-emu, run:2026-12-20-netmsg); [I] remaining 45 handlers, IsBadCodePtr & +0x1DC4 refresh (fn:sub_0054D750_SrvPacketDispatch@0x0054D750)
      op: u8 ← pkt[0]
      if op = 0 or op ≥ 0x67: return 3
      fn ← g_SrvPacketTable[op].handler                                   ; data:g_SrvPacketTable@0x006E0D18 (+0x04 flag unread)
      if fn = NULL: return 3
      if op ∈ {0x14, 0x15, 0x3C, 0x43, 0x66}:
        pass                                                              ; 5 mode-exempt opcodes
      else if op = 0x41:
        if player = NULL or player.dwMode ≠ 0x11: return 0                ; dead-only gate (0x0054D7AE)
      else:
        if PlayerModeAllowed(game, player, 1, 0, 0) = 0: return 0         ; 85 alive-gated opcodes (0 RNG draws on refusal)
      if IsBadCodePtr(fn) ≠ 0: FatalError()                               ; [I] 0x00408090
      if game.dispatchCount > 1: RefreshPerfCounter()                     ; [I] struct:Game+0x1DC4, 0x00410A80 at 0x0054D7E3
      return fn(game /*ECX*/, player /*EDX*/, pkt, len)                   ; __fastcall, ret 8
```

- A1–A2. [I] **Negative `extra_len` wrap on `0x14`/`0x15`.** Because `SrvPacketGetSize` sign-extends `buf[5 + L0 + L1]`
  (`movsx` at `0x0052BCC5`), a crafted negative `extra` that reduces `total` to `<= 0` passes `(i32) avail >= total`:
  `total == 0` returns `ret == 0` (code `3`), while `total < 0` truncates to `framedLen = (u16) total` in `0xFF80..0xFFFF`
  (`> 0x0204`), causing `SrvPacketFrame` (`0x0052B15D`) to return disconnect code `4`. (fn:sub_0052BC20_SrvPacketGetSize@0x0052BC20, 0x0052BCC5, fn:sub_0052B100_SrvPacketFrame@0x0052B100)
- A3. [I] **`516`-byte frame cap vs `508`-byte drain payload buffer.** `SrvPacketFrame` admits packets up to `516` bytes,
  whereas `SrvDrainMessages` (`0x0052D049`) pops queue-1 nodes into a `512`-byte stack buffer (`4` B `client_id` + `508` B
  payload) while forwarding the unclipped `[node+0x5B4]` length in `EDX`. Fixed C2S packets are `<= 17` B and `0x14` is
  capped at `275` B (`0x0054A2A0`), so only an overlong `0x15` (`509..516` B) or `512`-byte `0x66` stub packet loses its
  trailing `1..8` bytes at byte `508`. (fn:sub_0052CFE0_SrvDrainMessages@0x0052CFE0, 0x0052D049, fn:sub_006BEAD0_NetQueuePop@0x006BEAD0)
- A4. [C] **Mode-gate verification.** Emulation (`run:2026-11-04-ground-emu`, ADR-0021) confirmed all `103` `0x00..0x66`
  dispatch branches of `fn:sub_0054D750_SrvPacketDispatch@0x0054D750` (including `0x00` and null-slot `rc = 3`, the `5`
  exempt opcodes, `0x41`'s `dwMode == 0x11` check as the code's map, and `fn:sub_0057EEC0_PlayerModeAllowed@0x0057EEC0`
  refusing modes `0` `DT`, `0x11` `DD`, and town-portal state `54` with `0` RNG steps) up to the `IsBadCodePtr` boundary;
  live single-client capture (`run:2026-12-20-netmsg`) confirmed full handler entry and `rc = 0` return across `46`
  distinct handlers (`178` packets, including mode-exempt `0x15` and `0x3C`, plus `0x4F` in `run:2026-10-27-sweep-cube`).
  Live separation of `0x41` while dead and `SrvProcessClientMessage`'s handling of `rc ∈ {1, 2, 3}` remain `[I]`. (0x0054D7AE, 0x0053F438)
- A5. [C] **Emulated coordinate and item-ownership predicates.** Under `run:2026-11-16-sweep2-s4e-emu` (ADR-0015 / ADR-0021),
  `fn:sub_00548EF0_PktPosFar@0x00548EF0(unit, pktX, pktY, bound)` masks `pktX` and `pktY` to `u16`, computes per-axis
  `|unitPos - (i32) coord|`, and returns `1` when either axis exceeds `bound` (`10` or `50`); four `PlrMsg.cpp` item
  validators are likewise confirmed as the code's map: `fn:sub_005490E0_PktIsCursorItem@0x005490E0` (mode `4` and equals
  player's cursor item), `fn:sub_00549150_PktInvItemBad@0x00549150` (returns non-zero unless mode `0` stored and
  `ItemData+0x5C == player.pInventory`), `fn:sub_00549220_PktOwnedItemBad@0x00549220` (in `player.pInventory` or cursor),
  and `fn:sub_005492F0_PktBeltItemBad@0x005492F0` (mode `2` belt and `ItemData+0x5C == player.pInventory`). (0x00548F4D)
- A5a. [I] **Internal unit/XY wrappers and handler return-code convention (`0..3`).** `fn:sub_005496F0_PktReadXY@0x005496F0`
  (`len == 5`, unpacks `+1 u16 x, +3 u16 y`, `PktPosFar(50)`), `fn:sub_00549830_PktReadUnit@0x00549830` (`len == 9`,
  `+1 u32 type <= 5, +5 u32 guid`, same-act lookup within radius `50`), `fn:sub_005491B0_PktIsOwnStoredItem@0x005491B0`
  (mode `0` or `1` in `player.pInventory`), `0x00548F80` (same-act typed unit within `PktPosFar`), `0x00549350` (owned/cursor
  or mode-`3` ground item within radius `10`), and `0x00549520` (container object within radius `50` and `state ∈ {2, 3}`)
  were not separated on refusal in `run:2026-12-20-netmsg`. Across all `82` multi-instruction handlers, return codes follow
  one convention (all discarded by `SrvProcessClientMessage` at `0x0053F438`, unlike `rc == 3` in `SrvClientMsgDispatch` on
  pre-game queue 0): `0` handled or benignly ignored, `1` target unit missing / wrong owner / out of range, `2` field domain
  or state failure, `3` exact `len` mismatch, disabled stub, Classic game on an Expansion opcode (`Game+0x70 == 0`), or
  trade/party lock refusal (`0x005497E3`, `0x0054CE82`).

### B. Complete C2S message catalogue (0x00..0x66, 103 slots)

#### B1. Master table of `g_SrvPacketTable` and `g_SrvPacketSizes` (`0x00..0x66`)

Across the `103` slots `0x00..0x66` (`data:g_SrvPacketTable@0x006E0D18`, `data:g_SrvPacketSizes@0x00730DC0`):
- **By handler kind:** `12` null slots (`0x00`, `0x2B`, `0x4A`, `0x4E`, `0x55..0x57`, `0x5A..0x5C`, `0x64..0x65`, all with `Len = 0`), `5` two-instruction `mov eax, 3; ret 8` stubs (`0x2C`, `0x2D`, `0x39`, `0x45`, `0x52`, where `0x2C` also has `Len = 0` and is unreachable past framing), `4` two-instruction `xor eax, eax; ret 8` no-op stubs (`0x2E`, `0x42`, `0x43`, `0x66`), and `82` multi-instruction handlers (`91` distinct non-null function addresses). [C] (`verify-c2s`, `run:2026-11-04-ground-emu`); [I] stub bodies not reached live (`0x0054B810`, `0x0054D740`).
- **By `Len` (`g_SrvPacketSizes[op]`):** `0` (`13`), `var` = `-1` (`3`: `0x14`, `0x15`, `0x66`), `1` (`11`), `3` (`8`), `5` (`20`), `6` (`1`: `0x5E`), `7` (`2`: `0x4F`, `0x5D`), `9` (`32`), `13` (`6`), `17` (`7`). [C] (`data:g_SrvPacketSizes@0x00730DC0`, `run:2026-12-20-netmsg`)
- **Row tags (`53` `[C]` / `50` `[I]`):** `[C]` on the `46` opcodes captured live in `run:2026-12-20-netmsg` (`178` packets, `1,372` B, `0` unaccounted payload bytes, all `rc = 0`) covers `g_SrvPacketSizes[op]`, `SrvPacketDispatch` handler entry and `rc = 0` acceptance, and wire field layout (`0x13`, `0x16..0x21`, `0x24..0x26`, `0x61` also have their entry-to-callee refusal gates `[C]` under `run:2026-11-16-sweep2-s4e-emu`); `[C]` on the `7` emulation-only slots (`0x00` in `run:2026-11-04-ground-emu`; `0x1B`, `0x1E`, `0x22`, `0x23`, `0x27`, `0x63` in `run:2026-11-16-sweep2-s4e-emu`) covers their emulated dispatch and entry-to-callee gates. Unexercised refusal arms (`rc ∈ {1, 2, 3}`), `0x4F`'s non-zero `param` word-swap order, and `50` unexercised slots carry `[I]` (§ B2). [C] (`run:2026-11-04-ground-emu`, `run:2026-11-16-sweep2-s4e-emu`, `run:2026-12-20-netmsg`)

| Op | Name | Len | Flag | Gate | Handler | Wire fields after `u8 op` (little-endian) | Owning spec | Tag |
|---|---|---:|---:|---|---|---|---|---|
| `0x00` | `C2S_0x00_NULL` | 0 | 0 | `none` | `NULL` (`data:g_SrvPacketTable@0x006E0D18`) | — (rejected by `data:g_SrvPacketSizes@0x00730DC0` and `op == 0` check) | none (null slot) | [C] |
| `0x01` | `WalkXY` | 5 | 0 | `alive` | `fn:sub_005497E0_Pkt01WalkXY@0x005497E0` | `+1 u16 x, +3 u16 y` | [anim/movement](../anim/movement.md), [path/search](../path/search.md) | [C] |
| `0x02` | `WalkToUnit` | 9 | 0 | `alive` | `fn:sub_00549890_Pkt02WalkToUnit@0x00549890` | `+1 u32 unit_type, +5 u32 unit_guid` | [anim/movement](../anim/movement.md), [path/search](../path/search.md) | [I] |
| `0x03` | `RunXY` | 5 | 0 | `alive` | `fn:sub_005498D0_Pkt03RunXY@0x005498D0` | `+1 u16 x, +3 u16 y` | [anim/movement](../anim/movement.md), [path/search](../path/search.md) | [C] |
| `0x04` | `RunToUnit` | 9 | 0 | `alive` | `fn:sub_00549920_Pkt04RunToUnit@0x00549920` | `+1 u32 unit_type, +5 u32 unit_guid` | [anim/movement](../anim/movement.md), [path/search](../path/search.md) | [C] |
| `0x05` | `LeftSkillXY` | 5 | 0 | `alive` | `fn:sub_00549D00_Pkt05LeftSkillXY@0x00549D00` | `+1 u16 x, +3 u16 y` | [skills/dispatch](../skills/dispatch.md) | [C] |
| `0x06` | `LeftSkillUnit` | 9 | 0 | `alive` | `fn:sub_00549D80_Pkt06LeftSkillUnit@0x00549D80` | `+1 u32 unit_type, +5 u32 unit_guid` | [skills/dispatch](../skills/dispatch.md) | [I] |
| `0x07` | `LeftSkillUnitNoWalk` | 9 | 0 | `alive` | `fn:sub_00549E00_Pkt07LeftSkillUnitNoWalk@0x00549E00` | `+1 u32 unit_type, +5 u32 unit_guid` | [skills/dispatch](../skills/dispatch.md) | [C] |
| `0x08` | `LeftSkillXYHold` | 5 | 0 | `alive` | `fn:sub_00549E80_Pkt08LeftSkillXYAlt@0x00549E80` | `+1 u16 x, +3 u16 y` | [skills/dispatch](../skills/dispatch.md) | [I] |
| `0x09` | `LeftSkillUnitHold` | 9 | 0 | `alive` | `fn:sub_00549EE0_Pkt09LeftSkillUnitAlt@0x00549EE0` | `+1 u32 unit_type, +5 u32 unit_guid` | [skills/dispatch](../skills/dispatch.md) | [I] |
| `0x0A` | `LeftSkillUnitNoWalkHold` | 9 | 0 | `alive` | `fn:sub_00549F40_Pkt0ALeftSkillUnitAlt2@0x00549F40` | `+1 u32 unit_type, +5 u32 unit_guid` | [skills/dispatch](../skills/dispatch.md) | [I] |
| `0x0B` | `SkillUnknown0BNoop` | 1 | 0 | `alive` | `fn:sub_00549FA0_Pkt0BNoop@0x00549FA0` | (none) | [skills/dispatch](../skills/dispatch.md) | [I] |
| `0x0C` | `RightSkillXY` | 5 | 0 | `alive` | `fn:sub_00549FC0_Pkt0CRightSkillXY@0x00549FC0` | `+1 u16 x, +3 u16 y` | [skills/dispatch](../skills/dispatch.md) | [C] |
| `0x0D` | `RightSkillUnit` | 9 | 0 | `alive` | `fn:sub_0054A040_Pkt0DRightSkillUnit@0x0054A040` | `+1 u32 unit_type, +5 u32 unit_guid` | [skills/dispatch](../skills/dispatch.md) | [I] |
| `0x0E` | `RightSkillUnitNoWalk` | 9 | 0 | `alive` | `fn:sub_0054A0C0_Pkt0ERightSkillUnitNoWalk@0x0054A0C0` | `+1 u32 unit_type, +5 u32 unit_guid` | [skills/dispatch](../skills/dispatch.md) | [I] |
| `0x0F` | `RightSkillXYHold` | 5 | 0 | `alive` | `fn:sub_0054A140_Pkt0FRightSkillXYAlt@0x0054A140` | `+1 u16 x, +3 u16 y` | [skills/dispatch](../skills/dispatch.md) | [C] |
| `0x10` | `RightSkillUnitHold` | 9 | 0 | `alive` | `fn:sub_0054A1A0_Pkt10RightSkillUnitAlt@0x0054A1A0` | `+1 u32 unit_type, +5 u32 unit_guid` | [skills/dispatch](../skills/dispatch.md) | [I] |
| `0x11` | `RightSkillUnitNoWalkHold` | 9 | 0 | `alive` | `fn:sub_0054A200_Pkt11RightSkillUnitAlt2@0x0054A200` | `+1 u32 unit_type, +5 u32 unit_guid` | [skills/dispatch](../skills/dispatch.md) | [I] |
| `0x12` | `ClearInfernoState` | 1 | 0 | `alive` | `fn:sub_0054A260_Pkt12ClearInfernoState@0x0054A260` | (none) | [stats/states](../stats/states.md), [skills/dispatch](../skills/dispatch.md) | [I] |
| `0x13` | `UnitInteract` | 9 | 1 | `alive` | `fn:sub_0054AA90_Pkt13UnitInteract@0x0054AA90` | `+1 u32 unit_type, +5 u32 unit_guid` | [items/inventory](../items/inventory.md), [items/trade](../items/trade.md), [items/vendors](../items/vendors.md), [objects](../objects/README.md), [drlg/warps](../drlg/warps.md), [player/creation](../player/creation.md) | [C] |
| `0x14` | `OverheadChat` | var | 0 | `exempt` | `fn:sub_0054A290_SrvPkt14OverheadChat@0x0054A290` | `+1 u8 unused, +2 u8 style, +3 zstr msg (<=255), zstr unused_target, i8 extra_len, u8[extra_len]` (`len` `4..275`) | [sim/frame](../sim/frame.md) (timer event 6; chat text UI out of scope) | [I] |
| `0x15` | `ChatMessage` | var | 0 | `exempt` | `fn:sub_0054A5D0_Pkt15ChatMessage@0x0054A5D0` | `+1 u8 unused, +2 u8 style, +3 zstr msg (<=255), zstr target (<=15), i8 extra_len, u8[extra_len]` (`len <= 516`) | none (in-game chat/whisper UI; squelch test touches [player/party](../player/party.md)) | [C] |
| `0x16` | `UnitActionPickup` | 13 | 1 | `alive` | `fn:sub_0054AAD0_Pkt16UnitAction@0x0054AAD0` | `+1 u32 unit_type, +5 u32 unit_guid, +9 u32 pickup_to_cursor` | [items/inventory](../items/inventory.md), [items/trade](../items/trade.md), [items/vendors](../items/vendors.md), [objects](../objects/README.md), [drlg/warps](../drlg/warps.md), [player/creation](../player/creation.md) | [C] |
| `0x17` | `CursorDrop` | 5 | 1 | `alive` | `fn:sub_0054AB40_Pkt17CursorDrop@0x0054AB40` | `+1 u32 item_guid` | [items/inventory](../items/inventory.md) | [C] |
| `0x18` | `CursorToPage` | 17 | 1 | `alive` | `fn:sub_0054ABB0_Pkt18CursorToPage@0x0054ABB0` | `+1 u32 item_guid, +5 u32 x, +9 u32 y, +13 u32 page` | [items/inventory](../items/inventory.md), [items/trade](../items/trade.md), [items/cube](../items/cube.md) | [C] |
| `0x19` | `PageToCursor` | 5 | 1 | `alive` | `fn:sub_0054ACD0_Pkt19PageToCursor@0x0054ACD0` | `+1 u32 item_guid` | [items/inventory](../items/inventory.md), [items/trade](../items/trade.md), [items/cube](../items/cube.md) | [C] |
| `0x1A` | `EquipCursor` | 9 | 1 | `alive` | `fn:sub_0054AD90_Pkt1AEquip@0x0054AD90` | `+1 u32 item_guid, +5 u8 body_loc, +6 u8[3] unused` | [items/inventory](../items/inventory.md), [stats/aggregate](../stats/aggregate.md) | [C] |
| `0x1B` | `EquipSlotCursor` | 9 | 1 | `alive` | `fn:sub_0054AE30_Pkt1BEquipSlotCursor@0x0054AE30` | `+1 u32 item_guid, +5 u8 body_loc, +6 u8[3] unused` | [items/inventory](../items/inventory.md), [stats/aggregate](../stats/aggregate.md) | [C] |
| `0x1C` | `BodyToCursor` | 3 | 1 | `alive` | `fn:sub_0054AEC0_Pkt1CBodyToCursor@0x0054AEC0` | `+1 u16 body_loc` | [items/inventory](../items/inventory.md), [items/trade](../items/trade.md), [stats/aggregate](../stats/aggregate.md) | [C] |
| `0x1D` | `BodySwap` | 9 | 1 | `alive` | `fn:sub_0054AF50_Pkt1DBodySwap@0x0054AF50` | `+1 u32 item_guid, +5 u8 body_loc, +6 u8[3] unused` | [items/inventory](../items/inventory.md), [items/trade](../items/trade.md), [stats/aggregate](../stats/aggregate.md) | [C] |
| `0x1E` | `BodySwapTwoHand` | 9 | 1 | `alive` | `fn:sub_0054B030_Pkt1EBodySwap2@0x0054B030` | `+1 u32 item_guid, +5 u8 body_loc, +6 u8[3] unused` | [items/inventory](../items/inventory.md), [items/trade](../items/trade.md), [stats/aggregate](../stats/aggregate.md) | [C] |
| `0x1F` | `PageSwap` | 17 | 1 | `alive` | `fn:sub_0054B0F0_Pkt1FPageSwap@0x0054B0F0` | `+1 u32 cursor_item_guid, +5 u32 page_item_guid, +9 u32 x, +13 u32 y` | [items/inventory](../items/inventory.md), [items/cube](../items/cube.md) | [C] |
| `0x20` | `UseInvItem` | 13 | 1 | `alive` | `fn:sub_0054B1E0_Pkt20UseInvItem@0x0054B1E0` | `+1 u32 item_guid, +5 u32 x, +9 u32 y` | [items/use](../items/use.md) | [C] |
| `0x21` | `StackItems` | 9 | 1 | `alive` | `fn:sub_0054B300_Pkt21Stack@0x0054B300` | `+1 u32 src_item_guid, +5 u32 dst_item_guid` | [items/inventory](../items/inventory.md) | [C] |
| `0x22` | `UnstackItem` | 5 | 1 | `alive` | `fn:sub_0054B380_Pkt22Unstack@0x0054B380` | `+1 u32 item_guid` | [items/inventory](../items/inventory.md) | [C] |
| `0x23` | `CursorToBelt` | 9 | 1 | `alive` | `fn:sub_0054B3E0_Pkt23CursorToBelt@0x0054B3E0` | `+1 u32 item_guid, +5 u32 belt_slot` | [items/inventory](../items/inventory.md) | [C] |
| `0x24` | `BeltToCursor` | 5 | 1 | `alive` | `fn:sub_0054B450_Pkt24BeltToCursor@0x0054B450` | `+1 u32 item_guid` | [items/inventory](../items/inventory.md), [items/trade](../items/trade.md) | [C] |
| `0x25` | `BeltSwap` | 9 | 1 | `alive` | `fn:sub_0054B4E0_Pkt25BeltSwap@0x0054B4E0` | `+1 u32 cursor_item_guid, +5 u32 belt_item_guid` | [items/inventory](../items/inventory.md) | [C] |
| `0x26` | `UseBeltItem` | 13 | 1 | `alive` | `fn:sub_0054B560_Pkt26UseBeltItem@0x0054B560` | `+1 u32 item_guid, +5 u32 shift_to_merc, +9 u8[4] unused` | [items/use](../items/use.md), [hirelings](../hirelings/README.md) | [C] |
| `0x27` | `ItemOnItem` | 9 | 1 | `alive` | `fn:sub_0054B280_Pkt27ItemOnItem@0x0054B280` | `+1 u32 target_item_guid, +5 u32 used_item_guid` | [items/use](../items/use.md) | [C] |
| `0x28` | `SocketInsert` | 9 | 1 | `alive` | `fn:SOCK_PacketInsert@0x0054B650` | `+1 u32 plug_item_guid, +5 u32 host_item_guid` (9 B layout & dispatch confirmed by `run:2026-10-15-sockets`, `run:2026-12-20-netmsg`; refusal guards `[I]`) | [items/sockets-runewords](../items/sockets-runewords.md) | [C] |
| `0x29` | `ScrollToTome` | 9 | 1 | `alive` | `fn:sub_0054B710_Pkt29ScrollToTome@0x0054B710` | `+1 u32 scroll_item_guid, +5 u32 tome_item_guid` | [items/inventory](../items/inventory.md), [items/use](../items/use.md) | [C] |
| `0x2A` | `ItemToCube` | 9 | 1 | `alive` | `fn:sub_0054B790_Pkt2AItemToCube@0x0054B790` | `+1 u32 item_guid, +5 u32 cube_item_guid` | [items/inventory](../items/inventory.md), [items/cube](../items/cube.md) | [C] |
| `0x2B` | `C2S_0x2B_NULL` | 0 | 0 | `none` | `NULL` (`data:g_SrvPacketTable@0x006E0D18`) | — (rejected by `data:g_SrvPacketSizes@0x00730DC0`) | none (null slot) | [I] |
| `0x2C` | `Stub2C` | 0 | 0 | `alive` | `fn:sub_0054B810_Pkt2CStub@0x0054B810` | — (`size == 0` in `data:g_SrvPacketSizes@0x00730DC0`; 2-insn stub returning `3`) | none (stub) | [I] |
| `0x2D` | `Stub2D` | 1 | 0 | `alive` | `fn:sub_0054B820_Pkt2DStub@0x0054B820` | (none; 2-insn stub returning `3`) | none (stub) | [I] |
| `0x2E` | `Noop2E` | 3 | 1 | `alive` | `fn:sub_0054B920_Pkt2ENoop@0x0054B920` | `+1 u8[2] unused` (2-insn stub returning `0`) | none (stub) | [I] |
| `0x2F` | `NpcInit` | 9 | 1 | `alive` | `fn:sub_0054B930_Pkt2FNpcInit@0x0054B930` | `+1 u32 unused_unit_type, +5 u32 npc_guid` | [items/vendors](../items/vendors.md), [quests/progression](../quests/progression.md) | [C] |
| `0x30` | `NpcCancel` | 9 | 0 | `alive` | `fn:sub_0054B9F0_Pkt30NpcCancel@0x0054B9F0` | `+1 u32 unused_unit_type, +5 u32 npc_guid` | [items/vendors](../items/vendors.md) | [C] |
| `0x31` | `NpcQuestMessage` | 9 | 0 | `alive` | `fn:sub_0054BA90_Pkt31NpcMessage@0x0054BA90` | `+1 u32 npc_guid, +5 u16 msg_id, +7 u8[2] unused` | [quests/progression](../quests/progression.md) | [C] |
| `0x32` | `NpcBuy` | 17 | 1 | `alive` | `fn:sub_0054BAC0_Pkt32NpcBuy@0x0054BAC0` | `+1 u32 npc_guid, +5 u32 item_guid, +9 u32 tab_and_flags, +13 u32 cost` | [items/vendors](../items/vendors.md), [items/economy](../items/economy.md) | [C] |
| `0x33` | `NpcSell` | 17 | 1 | `alive` | `fn:sub_0054BB20_Pkt33NpcSell@0x0054BB20` | `+1 u32 npc_guid, +5 u32 item_guid, +9 u16 sell_mode, +11 u8[2] unused, +13 u32 cost` | [items/economy](../items/economy.md), [items/vendors](../items/vendors.md) | [C] |
| `0x34` | `CainIdentify` | 5 | 1 | `alive` | `fn:sub_0054BBA0_Pkt34CainIdentify@0x0054BBA0` | `+1 u32 npc_guid` | [items/economy](../items/economy.md), [quests/progression](../quests/progression.md) | [I] |
| `0x35` | `NpcRepair` | 17 | 1 | `alive` | `fn:sub_0054BB60_Pkt35NpcRepair@0x0054BB60` | `+1 u32 npc_guid, +5 u32 item_guid, +9 u16 tab, +11 u8[2] unused, +13 u32 repair_flags` | [items/economy](../items/economy.md) | [C] |
| `0x36` | `NpcHireMerc` | 9 | 1 | `alive` | `fn:sub_0054BBD0_Pkt36NpcHire@0x0054BBD0` | `+1 u32 npc_guid, +5 u16 merc_slot, +7 u8[2] unused` | [hirelings](../hirelings/README.md), [items/economy](../items/economy.md) | [I] |
| `0x37` | `GambleIdentify` | 5 | 1 | `alive` | `fn:sub_0054BC30_Pkt37GambleIdentify@0x0054BC30` | `+1 u32 item_guid` | [items/vendors](../items/vendors.md) | [C] |
| `0x38` | `NpcMenuAction` | 13 | 1 | `alive` | `fn:sub_0054BCA0_Pkt38NpcMenuAction@0x0054BCA0` | `+1 u32 action, +5 u32 npc_guid, +9 u32 arg` | [items/vendors](../items/vendors.md), [hirelings](../hirelings/README.md), [quests/travel](../quests/travel.md), [quests/progression](../quests/progression.md), [items/quality](../items/quality.md), [items/sockets-runewords](../items/sockets-runewords.md) | [C] |
| `0x39` | `Stub39` | 5 | 0 | `alive` | `fn:sub_0054BD00_Pkt39Stub@0x0054BD00` | `+1 u8[4] unused` (2-insn stub returning `3`) | none (stub) | [I] |
| `0x3A` | `SpendStatPoint` | 3 | 0 | `alive` | `fn:sub_0054BD10_Pkt3ASpendStat@0x0054BD10` | `+1 u8 stat_id, +2 u8 count_minus_1` | [player/creation](../player/creation.md) | [C] |
| `0x3B` | `SpendSkillPoint` | 3 | 0 | `alive` | `fn:sub_0054BD90_Pkt3BSpendSkill@0x0054BD90` | `+1 u16 skill_id` | [player/creation](../player/creation.md), [skills/dispatch](../skills/dispatch.md) | [C] |
| `0x3C` | `SelectSkill` | 9 | 0 | `exempt` | `fn:sub_0054BE70_Pkt3CSelectSkill@0x0054BE70` | `+1 u32 skill_and_hand, +5 u32 owner_item_guid` | [skills/dispatch](../skills/dispatch.md), [player/creation](../player/creation.md) | [C] |
| `0x3D` | `ToggleDoor` | 5 | 1 | `alive` | `fn:sub_0054BF10_Pkt3DToggleDoor@0x0054BF10` | `+1 u32 object_guid` | [objects](../objects/README.md), [drlg/collision](../drlg/collision.md) | [I] |
| `0x3E` | `ActivateQuestItem` | 5 | 0 | `alive` | `fn:sub_0054BF60_Pkt3EActivateQuestItem@0x0054BF60` | `+1 u32 item_guid` | [quests/progression](../quests/progression.md) | [I] |
| `0x3F` | `SoundPhrase` | 3 | 0 | `alive` | `fn:sub_0054C070_Pkt3FSoundPhrase@0x0054C070` | `+1 u16 phrase_id` | none (voice/taunt audio UI) | [I] |
| `0x40` | `RequestQuestData` | 1 | 0 | `alive` | `fn:sub_0054C0C0_Pkt40RequestQuestData@0x0054C0C0` | (none) | [quests/progression](../quests/progression.md) | [C] |
| `0x41` | `Resurrect` | 1 | 1 | `dead` | `fn:sub_0054C0E0_Pkt41Resurrect@0x0054C0E0` | (none) | [quests/travel](../quests/travel.md), [player/creation](../player/creation.md) | [I] |
| `0x42` | `Noop42` | 1 | 1 | `alive` | `fn:sub_0054C360_Pkt42Noop@0x0054C360` | (none; 2-insn stub returning `0`) | none (stub) | [I] |
| `0x43` | `Noop43` | 1 | 1 | `exempt` | `fn:sub_0054C370_Pkt43Noop@0x0054C370` | (none; mode-exempt 2-insn stub returning `0`) | none (stub) | [I] |
| `0x44` | `StaffOrificeItem` | 17 | 1 | `alive` | `fn:sub_0054C380_Pkt44StaffOrificeItem@0x0054C380` | `+1 u32 unused_unit_type, +5 u32 object_guid, +9 u32 item_guid, +13 u16 state, +15 u8[2] unused` | [quests/progression](../quests/progression.md), [objects](../objects/README.md) | [I] |
| `0x45` | `Stub45` | 9 | 1 | `alive` | `fn:sub_0054C420_Pkt45Stub@0x0054C420` | `+1 u8[8] unused` (2-insn stub returning `3`) | none (stub) | [I] |
| `0x46` | `MercInteract` | 13 | 0 | `alive` | `fn:sub_0054C4B0_Pkt46MercInteract@0x0054C4B0` | `+1 u32 merc_guid, +5 u32 target_guid, +9 u32 target_unit_type` | [hirelings](../hirelings/README.md), [monsters/ai/machinery](../monsters/ai/machinery.md) | [I] |
| `0x47` | `MercMove` | 13 | 0 | `alive` | `fn:sub_0054C520_Pkt47MercMove@0x0054C520` | `+1 u32 merc_guid, +5 u16 x, +7 u8[2] unused, +9 u16 y, +11 u8[2] unused` | [hirelings](../hirelings/README.md), [monsters/ai/machinery](../monsters/ai/machinery.md) | [I] |
| `0x48` | `ActChangeClear` | 1 | 1 | `alive` | `fn:sub_0054C590_Pkt48ActChangeClear@0x0054C590` | (none) | [quests/travel](../quests/travel.md) | [I] |
| `0x49` | `WaypointTravel` | 9 | 0 | `alive` | `fn:sub_0054C5D0_Pkt49WaypointTravel@0x0054C5D0` | `+1 u32 waypoint_obj_guid, +5 u16 dest_level_id, +7 u8[2] unused` | [quests/travel](../quests/travel.md) | [C] |
| `0x4A` | `C2S_0x4A_NULL` | 0 | 1 | `none` | `NULL` (`data:g_SrvPacketTable@0x006E0D18`) | — (rejected by `data:g_SrvPacketSizes@0x00730DC0`) | none (null slot) | [I] |
| `0x4B` | `RequestUnitUpdate` | 9 | 0 | `alive` | `fn:sub_0054C6D0_Pkt4BRequestUnitUpdate@0x0054C6D0` | `+1 u32 unit_type, +5 u32 unit_guid` | [sim/frame](../sim/frame.md) | [C] |
| `0x4C` | `TransmogrifyItem` | 5 | 1 | `alive` | `fn:sub_0054C760_Pkt4CTransmogrifyItem@0x0054C760` | `+1 u32 item_guid` | none (dormant `Transmogrify`/`TMogType` item replacement) | [I] |
| `0x4D` | `ClearNpcIntro` | 3 | 0 | `alive` | `fn:sub_0054C690_Pkt4DClearNpcIntro@0x0054C690` | `+1 u16 npc_class_id` | [save/d2s](../save/d2s.md) | [I] |
| `0x4E` | `C2S_0x4E_NULL` | 0 | 1 | `none` | `NULL` (`data:g_SrvPacketTable@0x006E0D18`) | — (rejected by `data:g_SrvPacketSizes@0x00730DC0`) | none (null slot) | [I] |
| `0x4F` | `InteractButton` | 7 | 1 | `alive` | `fn:sub_0054C7C0_Pkt4FButton@0x0054C7C0` | `+1 u16 button_id` (7 B, `0x17` & `0x18` confirmed by `run:2026-10-27-sweep-cube`, `run:2026-12-20-netmsg`), `+3 u16 param_hi, +5 u16 param_lo` (`0x0054C7DB`, big-word swap `[I]`) | [items/trade](../items/trade.md), [items/cube](../items/cube.md), [items/economy](../items/economy.md) | [C] |
| `0x50` | `DropGold` | 9 | 1 | `alive` | `fn:sub_0054C800_Pkt50DropGold@0x0054C800` | `+1 u32 player_guid, +5 u32 gold_amount` | [items/economy](../items/economy.md) | [C] |
| `0x51` | `BindHotkey` | 9 | 0 | `alive` | `fn:sub_0054C870_Pkt51BindHotkey@0x0054C870` | `+1 u16 skill_and_hand, +3 u16 hotkey_slot, +5 u32 owner_item_guid` | [save/d2s](../save/d2s.md) | [C] |
| `0x52` | `Stub52` | 5 | 1 | `alive` | `fn:sub_0054C930_Pkt52Stub@0x0054C930` | `+1 u8[4] unused` (2-insn stub returning `3`) | none (stub) | [I] |
| `0x53` | `WalkToRun` | 1 | 0 | `alive` | `fn:sub_0054C940_Pkt53WalkToRun@0x0054C940` | (none) | [anim/movement](../anim/movement.md) | [I] |
| `0x54` | `RunToWalk` | 1 | 0 | `alive` | `fn:sub_0054C990_Pkt54RunToWalk@0x0054C990` | (none) | [anim/movement](../anim/movement.md) | [I] |
| `0x55` | `C2S_0x55_NULL` | 0 | 1 | `none` | `NULL` (`data:g_SrvPacketTable@0x006E0D18`) | — (rejected by `data:g_SrvPacketSizes@0x00730DC0`) | none (null slot) | [I] |
| `0x56` | `C2S_0x56_NULL` | 0 | 1 | `none` | `NULL` (`data:g_SrvPacketTable@0x006E0D18`) | — (rejected by `data:g_SrvPacketSizes@0x00730DC0`) | none (null slot) | [I] |
| `0x57` | `C2S_0x57_NULL` | 0 | 1 | `none` | `NULL` (`data:g_SrvPacketTable@0x006E0D18`) | — (rejected by `data:g_SrvPacketSizes@0x00730DC0`) | none (null slot) | [I] |
| `0x58` | `QuestLogSeen` | 3 | 0 | `alive` | `fn:sub_0054C9C0_Pkt58QuestSeen@0x0054C9C0` | `+1 u16 quest_id` | [quests/progression](../quests/progression.md), [save/d2s](../save/d2s.md) | [C] |
| `0x59` | `AttractTownNpc` | 17 | 0 | `alive` | `fn:sub_0054CA10_Pkt59AttractTownNpc@0x0054CA10` | `+1 u32 unit_type, +5 u32 unit_guid, +9 u32 x, +13 u32 y` | [monsters/ai/machinery](../monsters/ai/machinery.md), [items/vendors](../items/vendors.md) | [C] |
| `0x5A` | `C2S_0x5A_NULL` | 0 | 1 | `none` | `NULL` (`data:g_SrvPacketTable@0x006E0D18`) | — (rejected by `data:g_SrvPacketSizes@0x00730DC0`) | none (null slot) | [I] |
| `0x5B` | `C2S_0x5B_NULL` | 0 | 1 | `none` | `NULL` (`data:g_SrvPacketTable@0x006E0D18`) | — (rejected by `data:g_SrvPacketSizes@0x00730DC0`) | none (null slot) | [I] |
| `0x5C` | `C2S_0x5C_NULL` | 0 | 1 | `none` | `NULL` (`data:g_SrvPacketTable@0x006E0D18`) | — (rejected by `data:g_SrvPacketSizes@0x00730DC0`) | none (null slot) | [I] |
| `0x5D` | `PlayerRelation` | 7 | 0 | `alive` | `fn:sub_0054C2A0_Pkt5DPlayerRelation@0x0054C2A0` | `+1 u8 action, +2 u8 toggle, +3 u32 target_player_guid` | [player/party](../player/party.md) | [I] |
| `0x5E` | `PartyButton` | 6 | 0 | `alive` | `fn:sub_0054C300_Pkt5EPartyButton@0x0054C300` | `+1 u8 action, +2 u32 target_player_guid` | [player/party](../player/party.md) | [I] |
| `0x5F` | `UpdatePlayerPos` | 5 | 0 | `alive` | `fn:sub_0054CD50_SrvPkt5FPlayerPos@0x0054CD50` | `+1 u16 x, +3 u16 y` | [path/search](../path/search.md), [anim/movement](../anim/movement.md) | [I] |
| `0x60` | `SwapWeapons` | 1 | 1 | `alive` | `fn:sub_0054CE70_SwapWeaponsReq@0x0054CE70` | (none) | [items/inventory](../items/inventory.md), [stats/aggregate](../stats/aggregate.md) | [C] |
| `0x61` | `MercEquipOrFeed` | 3 | 1 | `alive` | `fn:sub_0054D430_Pkt61MercItem@0x0054D430` | `+1 u16 merc_body_loc` | [items/use](../items/use.md), [hirelings](../hirelings/README.md) | [C] |
| `0x62` | `ResurrectMerc` | 5 | 1 | `alive` | `fn:sub_0054BC00_Pkt62ResurrectMerc@0x0054BC00` | `+1 u32 npc_guid` | [hirelings](../hirelings/README.md), [items/economy](../items/economy.md) | [I] |
| `0x63` | `ShiftItemToBelt` | 5 | 1 | `alive` | `fn:sub_0054D520_SrvPacket63Handler@0x0054D520` | `+1 u32 item_guid` | [items/inventory](../items/inventory.md) | [C] |
| `0x64` | `C2S_0x64_NULL` | 0 | 0 | `none` | `NULL` (`data:g_SrvPacketTable@0x006E0D18`) | — (rejected by `data:g_SrvPacketSizes@0x00730DC0`) | none (null slot) | [I] |
| `0x65` | `C2S_0x65_NULL` | 0 | 0 | `none` | `NULL` (`data:g_SrvPacketTable@0x006E0D18`) | — (rejected by `data:g_SrvPacketSizes@0x00730DC0`) | none (null slot) | [I] |
| `0x66` | `LegacyClientReplyNoop` | var | 0 | `exempt` | `fn:sub_0054D740_Pkt66Noop@0x0054D740` | `+1 u16 payload_len (<=509 else clamped to 0), +3 u8[payload_len] unused` (`3..512` B; 2-insn stub returning `0`) | none (legacy client-reply no-op stub) | [I] |

#### B2. Per-family C2S validation, refusal rules and callee hand-offs

- **Movement and position resync (`0x01..0x04`, `0x53`, `0x54`, `0x5F`).** `0x01` (`WalkXY`, mode `2`) and `0x03` (`RunXY`, mode `3`) require `len == 5` (else `3`) and `!PktPosFar(player, x, y, 50)` via `PktReadXY` (else `1`) before `PlayerModeCmd` (`0x0057FA50`); `0x02` (`WalkToUnit`, mode `2`) and `0x04` (`RunToUnit`, mode `3`) require `len == 9` (else `3`), `unit_type <= 5` (else `2`), and same-act target within `PktPosFar(50)` via `PktReadUnit` (else `1`) before `PLAYER_ModeCmdUnit` (`0x0057FC10`). `0x53` (`WalkToRun`) and `0x54` (`RunToWalk`) require `len == 1` (else `3`) and flip `dwMode` `2 -> 3` (if `stat 10 stamina != 0`) or `3 -> 2`, else returning `0`. `0x5F` (`PlayerPosSync`, `len == 5` else `3`) returns `0` unless alive, `!PlayerIsBusy`, neutral mode, and `UnitDistance >= 5`; at distance `[15, 45]` without state `0x6C`, `fn:sub_0054CB10_PlrReachTest@0x0054CB10` either teleports to `(x, y)` (`0x0054CC40`, drawing once on `player.seed` in `gameType == 0` when spamming above rate table `0x006E1064`) or emits `S2C 0x15` reassign (`0x00548010`), and outside `[15, 45]` issues `PlayerModeCmd`. [I] (`0x01`, `0x03`, `0x04` wire layout & `rc = 0` dispatch `[C]` in `run:2026-12-20-netmsg`; refusal arms, `0x02`, `0x53`, `0x54`, `0x5F` `[I]`, fn:sub_005497E0_Pkt01WalkXY@0x005497E0, fn:sub_0054C940_Pkt53WalkToRun@0x0054C940, fn:sub_0054CD50_SrvPkt5FPlayerPos@0x0054CD50; [anim/movement](../anim/movement.md), [path/search](../path/search.md))
- **Skills, channel cancel, active skill and hotkeys (`0x05..0x12`, `0x3C`, `0x51`).** `0x05`/`0x08` (`LeftSkillXY`/Hold) and `0x0C`/`0x0F` (`RightSkillXY`/Hold) validate `PktReadXY` (`len == 5`, radius `50`) and call `fn:PLRMSG_SkillAtXY@0x00549AD0` (incrementing stat `328` on non-hold `0x05`/`0x0C`); `0x06`/`0x09` (`walk = 1`), `0x07`/`0x0A` (`walk = 0`), `0x0D`/`0x10` (`walk = 1`), and `0x0E`/`0x11` (`walk = 0`) validate `PktReadUnit` (`len == 9`, `unit_type <= 5`, radius `50`) and call `fn:PLRMSG_SkillAtUnit@0x00549BA0`. `0x0B` checks `len == 1` (else `3`) and returns `0`; `0x12` checks `len == 1` (else `3`) and clears state `12` (`STATE_Set(player, 12, 0)` at `0x00637830`). Mode-exempt `0x3C` (`len == 9` else `3`) unpacks `skill_id = u32(pkt+1) & 0x7FFFFFFF` (`< nSkills` and `SKILLS_GetSkillLevel(player, sk, 1) > 0`, else `3`), `is_left = u32(pkt+1) >> 31`, and `+5 u32 owner_item_guid` (`0xFFFFFFFF` innate) for `PlayerSetSkill` (`0x0053D560`). `0x51` (`len == 9` else `3`) unpacks `slot = u16(pkt+3)` (`<= 15`, else `3`), `is_left = (u16(pkt+1) >> 15) & 1`, and `skill_id = u16(pkt+1) & 0x7FFF` (`0x7FFF` clears slot; missing `SkillFindByOwner` returns `2`). [I] (`0x05`, `0x07`, `0x0C`, `0x0F`, `0x3C`, `0x51` wire layout & `rc = 0` `[C]` in `run:2026-12-20-netmsg`; refusal arms and remaining skill opcodes `[I]`, fn:sub_00549FA0_Pkt0BNoop@0x00549FA0, fn:sub_0054A260_Pkt12ClearInfernoState@0x0054A260, fn:sub_0054BE70_Pkt3CSelectSkill@0x0054BE70, fn:sub_0054C870_Pkt51BindHotkey@0x0054C870; [skills/dispatch](../skills/dispatch.md), [save/d2s](../save/d2s.md))
- **Unit interaction, doors and container quest items (`0x13`, `0x16`, `0x3D`, `0x44`).** `0x13` (`len == 9` else `3`, `unit_type < 6` else `2`) calls `fn:sub_00548B00_UnitInteract@0x00548B00(guid, action: 0, game)`; `0x16` (`len == 13` else `3`, `unit_type < 6` else `2`, self-player `unit_type == 0 and guid == player.dwUnitId` -> `3`) forwards `action = pickup_to_cursor` (`[C]` entry-to-callee gates and type-`4` ground-item `0` -> `PickupToInv` / non-zero -> `PickupToCursor` / `5..50` `InteractWalkTo`, `run:2026-11-16-sweep2-s4e-emu`, `run:2026-12-20-netmsg`). `0x3D` (`len == 5` else `3`) finds a same-act type-`2` door within `PktPosFar(10)` (`0x00548F80`, else `1`) and calls `0x005845D0` (`0x8180` collision re-test, flipping blocked door modes `2 <-> 5`, `[I]`). `0x44` (`len == 17` else `3`, trade-busy -> `3`, `+1..4` and `+15..16` unread) validates an object within `PktPosFar(50)` and `state ∈ {2, 3}` (`0x00549520`, plus `PktIsCursorItem(item_guid)` when `state == 3`) and calls `0x005852E0` (`state == 2` closes UI; `state == 3` consumes `'hst '` in Orifice `152` or scroll/key object, `[I]`). (fn:sub_0054AA90_Pkt13UnitInteract@0x0054AA90, fn:sub_0054AAD0_Pkt16UnitAction@0x0054AAD0, fn:sub_0054BF10_Pkt3DToggleDoor@0x0054BF10, fn:sub_0054C380_Pkt44StaffOrificeItem@0x0054C380)
- **Chat and audio phrases (`0x14`, `0x15`, `0x3F`).** Mode-exempt `0x14` requires `4 <= len <= 275` (`(u32)(len - 4) <= 0x10F`, else `3`), checks `L0 = SStrLen(pkt + 3)` (`L0 <= 0` -> `0`; `L0 >= 256` -> `2`), rejects any `0xFF` byte in `msg` via `0x00413490` (`rc = 2`), ignores `pkt[1]`, `unused_target`, and `extra_len`, attaches an overhead chat record at `player+0xA4` with style `pkt[2]`, sets `dwFlags1 |= 0x100`, and arms timer event `6` (`0x0063A170`, `[I]`). Mode-exempt `0x15` (`[C]` room-chat layout & `S2C 0x26` broadcast on `2` packets in `run:2026-12-20-netmsg`; refusal/whisper arms `[I]`) checks `1 <= L0 <= 255`, `L0 + 4 < len`, no `0xFF` byte, and `strlen(target) <= 15` (else `2`), broadcasting `S2C 0x26` (`chat_kind = 1`) when `target` is empty or whispering (`chat_kind = 2` + echo `6`, or `S2C 0x5A` event `0x0D`/`0x04` when absent/squelched). `0x3F` (`len == 3` else `3`) requires `25 <= phrase_id <= 32` (else `2`) and `((player.dwFlags1 >> 10) & 1) == 0` (else `1`), calling `UnitSetEvent(player, phrase_id, 0)` (`0x0063A3E0`, `[I]`). (fn:sub_0054A290_SrvPkt14OverheadChat@0x0054A290, fn:sub_0054A5D0_Pkt15ChatMessage@0x0054A5D0, fn:sub_0054C070_Pkt3FSoundPhrase@0x0054C070)
- **Inventory, equipment, belt, item use, sockets and weapon swap (`0x17..0x2A`, `0x60`, `0x63`).** Entry-to-callee gates on `0x17..0x27` and `0x63` (`len` check -> `3`, trade-busy checks, item predicates `PktIsCursorItem` / `PktInvItemBad` / `PktOwnedItemBad` / `PktBeltItemBad`, `body_loc ∈ 1..10` at `u8 pkt[5]` on 9-byte `0x1A`/`0x1B`/`0x1D` and `4..5` on `0x1E` vs `u16 pkt[1]` on 3-byte `0x1C`, `page ∈ {0, 2, 3, 4}` on `0x18`, `belt_slot ∈ 0..15` on `0x23`, and unread `+9..12` on `0x26`) are `[C]` under `run:2026-11-16-sweep2-s4e-emu` (and live `rc = 0` on `0x17..0x1A`, `0x1C..0x21`, `0x24..0x26` in `run:2026-12-20-netmsg`); note `0x22` validates `PktInvItemBad` and calls `fn:sub_0055E9A0_UnstackStub@0x0055E9A0` (returning `3`, discarded). `0x28` (`fn:SOCK_PacketInsert@0x0054B650`, `[C]` 9 B layout & dispatch in `run:2026-10-15-sockets`, `run:2026-12-20-netmsg`; refusal guards `[I]` `0x0054B656..0x0054B6F4`: `len != 9` -> `3`, `PktIsCursorItem(plug)`, `PktIsOwnStoredItem(host)`, silent `0` return during player trade), `0x29` (`ScrollToTome`, `[C]` live `rc = 0`; `0x00549350` radius-`10` / `PktInvItemBad` refusals `[I]`), `0x2A` (`ItemToCube`, `[C]` live `rc = 0`; `PktIsCursorItem` / `PktInvItemBad` / `'box '` refusals `[I]`), and `0x60` (`SwapWeapons`, `[C]` live `rc = 0` -> `S2C 0x97`; `len != 1` or `Game+0x70 == 0` -> `3` `[I]`) hand off to [items/inventory](../items/inventory.md), [items/use](../items/use.md), [items/sockets-runewords](../items/sockets-runewords.md), and [items/cube](../items/cube.md).
- **NPC interaction, vendor transactions, points and quests (`0x2F..0x38`, `0x3A..0x3B`, `0x3E`, `0x40..0x41`, `0x48..0x49`, `0x4D`, `0x58..0x59`).** `0x2F` (`NpcInit`) and `0x30` (`NpcCancel`) require `len == 9` (else `3`), ignore `+1..4`, hardcode `unit_type = 1` in `fn:sub_00552F60_GameFindUnit@0x00552F60` (`0x0054B956`, `0x0054BA14`), and require `MonsterData+0x30 != 0` in the same act (`0x2F` also checking `PktPosFar(10)`, `[I]`; live `rc = 0` `[C]` in `run:2026-12-20-netmsg`). `0x31` (`+7..8` unread), `0x32` (`fill_stack = bit 31`, `tab = bits 30..16`, `buy_mode = bits 15..0`), `0x33` (`+11..12` unread), `0x35` (`+9 u16 tab`, `+11..12` unread, `+13 u32 repair_flags` bit `31` repair-all), `0x37` (`PlayerData+0x6C` match), and `0x38` (`fn:NPC_MenuAction@0x00579D60`, `PktPosFar(50)`) are `[C]` on wire layout and `rc = 0` (`run:2026-12-20-netmsg`, `0x35` bit 31 also `run:2026-10-17-economy`, `0x38` also `run:2026-10-15-vendors`), while `0x34` (`CainIdentify`, `len == 5`), `0x36` (`NpcHireMerc`, `len == 9`, `+7..8` unread), `0x4D` (`ClearNpcIntro`, `npc_class_id < nMonStats`), and refusal branches remain `[I]`. `0x3A` (`SpendStatPoint`, `[C]` single-point `rc = 0`; `[I]` `stat_id < 16` and `count_minus_1 < 100` else `3`, looping `count_minus_1 + 1` spends) and `0x3B` (`SpendSkillPoint`, `[C]` `rc = 0`; `[I]` `0x00549490` prereq check) hand off to [player/creation](../player/creation.md). `0x3E` (`ActivateQuestItem`, `len == 5`, `PktPosFar(10)` if unowned -> `fn:sub_00544840_QuestsItemUseCode@0x00544840`, `[I]`), `0x40` (`RequestQuestData`, `[C]` 1 B -> `S2C 0x28`/`0x50`/`0x52`), `0x41` (`Resurrect`, dead-only `dwMode == 0x11`, hardcore `(client+0x0A) & 4` disconnect, `[I]`), `0x48` (`ActChangeClear`, `len == 1` -> `fn:sub_005350B0_PlayerActChangeClear@0x005350B0`, `[I]`), `0x49` (`WaypointTravel`, `[C]` 9 B `+7..8` unread, `dest_level_id == 0` close & travel dispatch; `[I]` `10,000` ms `PlayerData+0x94` cooldown & `fn:sub_00549570_WaypointTravelCheck@0x00549570`), `0x58` (`QuestLogSeen`, `[C]` `quest_id < 42` sets quest bit `12` in `run:2026-10-17-quests`, `run:2026-12-20-netmsg`; `>= 42 -> 2` `[I]`), and `0x59` (`AttractTownNpc`, `[C]` 17 B `rc = 0`; `[I]` `unit_type <= 5` & radius `50`) hand off to [quests/progression](../quests/progression.md) and [quests/travel](../quests/travel.md).
- **Hirelings, unit resync, dormant transmogrify, UI buttons, gold drop and party (`0x46..0x47`, `0x4B..0x4C`, `0x4F..0x50`, `0x5D..0x5E`, `0x61..0x62`).** `0x46` (`MercInteract`, `len == 13`, `target_unit_type <= 5`, `PktPosFar(50)`, AI cmd `12`) and `0x47` (`MercMove`, `len == 13`, `+7..8` and `+11..12` unread, `PktPosFar(50)`, AI cmd `13`) verify active pet-type-`7` ownership via `0x0054C430` (`[I]`). `0x61` (`MercEquipOrFeed`, `[C]` `len == 3`, `Game+0x70 != 0`, no trade, alive pet-type-`7` merc in near room -> `0x0054D130` unequip or `fn:sub_0054D230_MercGiveCursorItem@0x0054D230`, `run:2026-11-16-sweep2-s4e-emu`, `run:2026-12-20-netmsg`) and `0x62` (`ResurrectMerc`, `len == 5 && Game+0x70 != 0` -> `0x005781E0`, `[I]`) hand off to [hirelings](../hirelings/README.md) and [items/use](../items/use.md). `0x4B` (`RequestUnitUpdate`, `[C]` 9 B `rc = 0`; `[I]` `unit_type <= 5`, self-only on type `0`, near-room `0x0065A590` -> `UnitMarkUpdated` + `dwFlags2 |= 0x10000`) touches [sim/frame](../sim/frame.md). `0x4C` (`TransmogrifyItem`, `len == 5` else `3`, `[I]`) resolves `+1 u32 item_guid` (`0xFFFFFFFF` -> `NULL`, else live type-`4` item or `1`) into `0x0056C6A0` -> `0x00563FE0` (requiring stored mode `0`, `tbl:Misc.txt:Transmogrify` `!= 0`, valid `TMogType`; replacing item with quantity `TMogMin + RollRng(&player.seed, TMogMax - TMogMin)` in stat `70` and queuing `S2C 0x3F`). `0x4F` (`InteractButton`, `[C]` 7 B cube `0x17`/`0x18` and trade `{2,3,4,7,8}` from `fn:sub_00568060_PktInteractButton@0x00568060`, `run:2026-10-27-sweep-cube`, `run:2026-11-10-trade`, `run:2026-12-20-netmsg`) word-swaps `param = ((u32) u16(pkt+3) << 16) | (u32) u16(pkt+5)` (`0x0054C7D6..0x0054C7EC`, `[I]`) and routes bank buttons `0x12..0x14` (`0x00564D50`, `[I]`: `0x12` close stash, `0x13` withdraw `min(param, stat 15, PLAYER_GoldCap - stat 14)`, `0x14` deposit `min(param, stat 14, BankGoldCap - stat 15)`). `0x50` (`DropGold`, `[C]` 9 B `rc = 0` -> `fn:sub_00535510_PlayerDropGold@0x00535510`; trade-busy/bounds refusals `[I]`) hands off to [items/economy](../items/economy.md). `0x5D` (`7` B, `toggle = pkt[2]`) and `0x5E` (`6` B, `toggle = 0`) check party-lock `0x0053FD10(game) == 0` (else `3`) and `action <= 10` (else `2`, `[I]`) before `fn:sub_005A6000_PartyActionDispatch@0x005A6000` (`[C]` `run:2026-11-03-party-emu`, [player/party](../player/party.md)).

### C. Server-to-client batching, flushing, framing and two-stage client dispatch

```mermaid
flowchart TD
  b["D2Game S2C builders"] --> q["C1. ClientQueuePacket (EDI = client)<br/>0x208 B batch nodes (cap 0x200 B)"]
  q --> fl["C2. ClientFlushPackets<br/>opt 0x16 + 5000 ms 0x02 + <=3 batches (types 1/2) or all (type 0)"]
  dir["Direct sends: 0x06 + system 0xAF..0xB4"] --> ns["NetSendToClient on g_NetMode"]
  fl --> ns
  ns -->|"local"| lf["C4. CltLoopbackFrame + CltPacketGetSize"]
  ns -->|"remote"| sf["C4. CltStreamFrame + CltPacketGetSize"]
  lf --> gq["g_CltGameQueueHead (0x00..0xAE) / g_CltSysQueueHead (0xAF..0xB4)"]
  sf --> gq
  gq --> s1["C5. Stage 1: CltPacketDispatch<br/>if f2 != NULL: CltUnitQueuePush (26 B stride)<br/>call f0(pkt)"]
  s1 --> s2["C5. Stage 2: CltDeferredUnitDispatch<br/>per-unit tick: f2(unit, slot), zero & reset"]
```

```
C1. ClientQueuePacket(client /*EDI*/, pkt: u8[], len: u32):               [C] live batch packing (2,482 calls, 0 null, 697 batches <= 512 B, run:2026-12-20-netmsg); [I] 0x208 node internals & >512 B absence of guard (fn:sub_0053B280_ClientQueuePacket@0x0053B280, fn:sub_005392E0_ClientEnsureBatchSpace@0x005392E0)
      if client = NULL: return
      batch ← ClientEnsureBatchSpace(client, len)                         ; pops/allocs 0x208 B node when batch.used + len > 0x200 (or > 510 B overflow flush) [I] (fn:sub_005392E0_ClientEnsureBatchSpace@0x005392E0)
      copy pkt[0 ..< len] into batch.payload[batch.used ..< batch.used + len]
      batch.used ← batch.used + len

C2. ClientFlushPackets(client, forceAll: u32):                            [C] unbounded drain in gameType 0 & leave flush 0x005304A6 (697 batches, run:2026-12-20-netmsg); [I] steps 1, 2 & 3-batch cap (fn:sub_0052E320_ClientFlushPackets@0x0052E320, fn:sub_0052B330_NetSendToClient@0x0052B330)
      if client.state ≠ 4: return
  1   if g_SrvSendPlayerPosFlag ≠ 0: FlushSendPlayerPos16(client)         ; [I] data:g_SrvSendPlayerPosFlag@0x00883D4C -> 0x0052DA00 -> 0x0053E130
  2   if GetTickCount() − client.lastFlushTick ≥ 0x1388 (unsigned):
        SendKeepalive02(client)                                           ; [I] 5000 ms idle -> 1-byte 0x02 (fn:sub_0052D980_SendKeepalive02@0x0052D980)
  3   sentCount: u32 ← 0
      while (batch ← PopCompletedBatch(client)) ≠ NULL:                   ; 0x00539250
        NetSendToClient(queue: 1, client.id, batch.payload, batch.used)   ; CltLoopbackFrame locally, Huffman + socket remotely
        client.lastFlushTick ← GetTickCount()                             ; struct:Client+0x1B8
        RecycleBatchNode(client, batch)                                   ; struct:Client+0x1C0
        sentCount ← sentCount + 1
        if forceAll = 0 and game.gameType ∈ {1, 2} and sentCount ≥ 3: break   ; [I] 1,536 B/tick cap in types 1/2 (0x0052E3BE)

C3. CltPacketGetSize(buf: u8[], avail: u32) → (ok: bool, outSize: i32):   [C] boolean 1 return, 78 fixed + 10 variable cases (3,732 calls, 0 mismatches, run:2026-12-20-netmsg); [I] 0x16, 0xA6, 0xAE, 0xB3 & false returns (fn:sub_0052B920_CltPacketGetSize@0x0052B920)
      if avail < 1 or buf[0] ≥ 0xB5: return (false, 0)
      sz: i32 ← g_CltPacketSizes[buf[0]]                                  ; data:g_CltPacketSizes@0x00730AE8
      outSize ← sz
      if sz = 0: return (false, 0)                                        ; 37 disabled in-game slots + 0xB1
      if sz > 0: return (true, sz)                                        ; 126 fixed in-game slots + 0xB0, 0xB2, 0xB4
      switch buf[0]:                                                      ; 14-case jump table at 0x0052BB44
        case 0x16: if avail < 13: return (false, sz);  return (true, (i32) u16_le(buf + 1))                 ; [I] (0x0052B97D)
        case 0x26:                                                        ; signed (i32) avail checks!
          if (i32) avail < 10: return (false, sz)
          L0: i32 ← SStrLen(buf + 10);  if (i32) avail < L0 + 11: return (false, sz)
          L1: i32 ← SStrLen(buf + 11 + L0);  total: i32 ← L0 + L1 + 12
          if (i32) avail < total: return (false, sz);  return (true, total)
        case 0x3E: if avail < 2:  return (false, sz);  return (true, (i32) buf[1])
        case 0x5B: if avail < 34: return (false, sz);  return (true, (i32) u16_le(buf + 1))
        case 0x94: if avail < 9:  return (false, sz);  return (true, 3 × ((i32) buf[1] + 2))
        case 0x9C, 0x9D: if avail < 3: return (false, sz);  return (true, (i32) buf[2])
        case 0xA6: if avail < 4:  return (false, sz);  return (true, (i32) u16_le(buf + 2))                 ; [I] (0x0052BA80)
        case 0xA8, 0xAA: if avail < 7: return (false, sz);  return (true, (i32) buf[6])
        case 0xAC: if avail < 13: return (false, sz);  return (true, (i32) buf[12])
        case 0xAE:                                                        ; [I] (0x0052BAD4)
          if avail < 3: return (false, sz)
          pay: u16 ← u16_le(buf + 1);  if pay > 0x01FD: pay ← 0
          return (true, (i32) pay + 3)
        case 0xAF: if avail < 2:  return (false, sz);  return (true, buf[1] = 0 ? 2 : (i32) buf[1] + 1)
        case 0xB3: if avail < 8:  return (false, sz);  return (true, (i32) buf[1] + 7)                      ; [I] (0x0052BB1E)

C4. CltLoopbackFrame / CltStreamFrame(buf: u8[], avail: u32):             [C] CltLoopbackFrame (701 batches, run:2026-12-20-netmsg); [I] CltStreamFrame & >516 B rejection (fn:sub_0052AEB0_CltLoopbackFrame@0x0052AEB0, fn:sub_0052A8D0_CltStreamFrame@0x0052A8D0)
      pos: u32 ← 0
      while pos < avail:
        (ok, sz) ← CltPacketGetSize(buf + pos, avail − pos)
        if not ok or sz > 0x0204 or (u32) sz > avail − pos: break         ; stream waits for more bytes or rejects > 516 B [I] (0x0052A918)
        node ← AllocCltQueueNode(buf[pos ..< pos + sz], (u32) sz, GetTickCount())   ; 0x210 B node
        if buf[pos] < 0xAF: AppendFIFO(g_CltGameQueueHead, node)          ; data:g_CltGameQueueHead@0x00882CE4
        else:               AppendFIFO(g_CltSysQueueHead, node)           ; data:g_CltSysQueueHead@0x00882CDC (0xAF..0xB4)
        pos ← pos + (u32) sz

C5. CltPacketDispatch(batchBuf: u8[], batchLen: u32) & CltDeferredUnitDispatch(unit):   [C] 2,562 Stage-1 CPD & 469/469 Stage-2 CDU dispatches (run:2026-12-20-netmsg); [I] missing-unit drop & fatal asserts (fn:sub_0045F7B0_CltPacketDispatch@0x0045F7B0, fn:sub_0045FA40_CltDeferredUnitDispatch@0x0045FA40)
      ; Stage 1 — per popped g_CltGameQueueHead node:
      pkt ← batchBuf;  rem ← batchLen
      while rem > 0:
        (ok, sz) ← CltPacketGetSize(pkt, rem)
        op: u8 ← pkt[0];  row ← g_ClientPktHandlers[op]                   ; data:g_ClientPktHandlers@0x007114D0
        assert ok and op < 0xAF and (row.size = −1 or (u16) sz = row.size)
        if row.f2 ≠ NULL:
          if 0x67 ≤ op ≤ 0x6D: (uType, uGuid) ← (1, u32_le(pkt + 1))
          else:                (uType, uGuid) ← (pkt[1], u32_le(pkt + 2))
          u ← ClientFindUnit(uGuid, uType)                                ; 0x00463990
          if u ≠ NULL: CltUnitQueuePush(u, pkt, (u16) sz)                 ; stride 26 B (fn:sub_0045F610_CltUnitQueueGrow@0x0045F610, fn:sub_0045F730_CltUnitQueuePush@0x0045F730)
        ; vestigial 4-case pre-switch on {0x0D, 0x18, 0x95, 0x96} at 0x0045F88F writes unread locals
        if row.f0 ≠ NULL: row.f0(pkt /*ECX*/)
        g_LastCltOpcode ← op                                              ; 0x007A5234
        pkt ← pkt + (u16) sz;  rem ← rem − (u16) sz

      ; Stage 2 — per active client unit tick (0x00480912):
      for i in 0 ..< unit.pktQueue.count:
        slot ← unit.pktQueue.buf + 26 × i
        (ok, sz) ← CltPacketGetSize(slot, 26)
        row ← g_ClientPktHandlers[slot[0]]
        row.f2(unit /*ECX*/, slot /*EDX*/)
      ZeroMemory(unit.pktQueue.buf, 26 × unit.pktQueue.count)
      unit.pktQueue.count ← 0
```

- C2. [I] **Local-server vs open-server S2C symmetry (Plan 0061 open question).** Both `fn:sub_0044EFA0_ClientMainFrame@0x0044EFA0`
  (modes `0`/`1`) and `fn:sub_0044CF20_OpenServerThread@0x0044CF20` run `SrvDrainMessages -> ServerGamesFrame(1) -> ServerGamesFlush`;
  zero S2C builders exist in `D2Client`, and no in-game S2C opcode (`0x00..0xAE`) is gated on `struct:Game+0x6A` (`gameType`).
  Only pre-game/system `.d2s` stream `0xB3` (`fn:sub_0052E110_SendSaveStreamB3@0x0052E110` at `0x00530469`, sent in types
  `1`/`2` while type `0` saves to disk directly) and `ClientFlushPackets`'s `3`-batch per-flush limit branch on `gameType`.
- C2a. [C] **Post-final-flush `0x7A` on client leave.** During `SrvLeaveGame` (`6103-combat_exit` frame `1412` in
  `run:2026-12-20-netmsg`), the server queues `0x05` (1 B) and `0x06` (1 B), sends direct `0xB0` (1 B), flushes `05 06`
  via `ClientFlushPackets` (`0x005304A6`), and *after* that final flush destroys the player's active mercenary pet
  (`0x0057443D` -> `fn:sub_0053CB30_SendSummonChange7A@0x0053CB30`), leaving one 13-byte `0x7A` packet unflushed in
  `client`'s batch node when `client` is freed (`2,563` queued packets vs `2,562` `CPD` dispatches).
- C3. [I] **`0x94` 9-byte sizer threshold vs 6-byte 0-skill packet.** `CltPacketGetSize` (`0x0052BA20`) requires
  `avail >= 9` on `0x94` before returning `3 × (buf[1] + 2)`, even though `count == 0` is `6` bytes; a 0-skill `0x94`
  alone at the end of a buffer with `< 3` trailing bytes waits in `CltStreamFrame` or halts `CltLoopbackFrame`.
  (fn:sub_0052B920_CltPacketGetSize@0x0052B920)
- C5. [I] **Deferred 1-byte stubs `0x6E..0x72`.** Rows `0x6E..0x72` carry `size = 1` and non-null `f2` `ret` stubs
  (`0x0045D0A0..0x0045D0E0`, `0` active server callers; paired with uncalled `ret 8` server stubs `0x0053BBC0..0x0053BC00`);
  if a 1-byte `0x6E..0x72` packet ever arrived, `CltPacketDispatch` (`0x0045F86D`) would read `pkt[1]` and `u32(pkt+2)`
  past the 1-byte frame to look up a target unit. (data:g_ClientPktHandlers@0x007114D0)

### D. Complete S2C message catalogue (0x00..0xAE, 175 slots)

Across the `175` in-game slots `0x00..0xAE` (`data:g_ClientPktHandlers@0x007114D0`, `data:g_CltPacketSizes@0x00730AE8`,
`127` distinct client handlers = `107` `f0` + `20` disjoint `f2`, and `120` distinct `D2Game` builders across `128` opcodes):
- **`37` sizer-disabled slots (`Len = 0`, `Stage = disabled`):** `35` `{CltPktNoop, 0, NULL}` rows (three of which — `0x83`, `0x84`, `0x88` — retain uncalled `D2Game` builders `fn:sub_0053DC20_SendDisabled83@0x0053DC20`, `fn:sub_0053DCC0_SendDisabled84@0x0053DCC0`, `fn:sub_0053DD20_SendDisabled88@0x0053DD20`) plus `2` table-discrepancy rows (`0x17` `{CltPktNoop, -1, CltPkt17Unreachable}` omitted from `CltPacketGetSize`'s switch, and `0x80` `{NULL, 4, NULL}`). [C] table values (`verify-s2c`); [I] uncalled builders & `0x17` unreachable handler (`fn:sub_0045D260_CltPkt17Unreachable@0x0045D260`).
- **`138` framing-enabled slots (`126` fixed lengths in `1..103` + `12` `var` = `-1`, agreeing `138/138` with `g_ClientPktHandlers[op].size` `[C]`, `data:g_CltPacketSizes@0x00730AE8`, `data:g_ClientPktHandlers@0x007114D0`):**
  - `121` active server-sent opcodes: `106` `immediate` (`f0`), `14` `deferred_unit` (`f2`: `0x0C..0x10`, `0x4C..0x4D`, `0x67..0x6D`, all with `f0 = CltPktNoop`), and `1` `noop` (`0x00`, `f0 = CltPktNoop`);
  - `4` uncalled-builder opcodes (`0` callers/xrefs in 1.14d `[I]`, `0x0053D270`, `0x0053C6F0`, `0x0053E1C0`, `0x0053E840`): `0x40` (superseded by `0x7D`), `0x93`, `0xA6` (dormant `Runes.txt` patcher), and out-of-scope Warden `0xAE`;
  - `13` client no-op `ret` stubs (`0` server builders `[I]`): `8` `noop` (`0x12..0x14`, `0x24..0x25`, `0x45`, `0x54`, `0x66`) and `5` 1-byte `deferred_unit` (`0x6E..0x72`). (data:g_ClientPktHandlers@0x007114D0, data:g_CltPacketSizes@0x00730AE8)
- **Row tags (`88` `[C]` / `87` `[I]`):** `[C]` on `87` of the `88` opcodes captured in `run:2026-12-20-netmsg` (`2,482` queue writes -> `2,563` packets / `34,519` B, `0` unaccounted payload bytes) covers server builder output, framed byte length, wire field layout, and client Stage-1 `f0` / Stage-2 `f2` dispatch; on `0x7A` (`1` post-final-flush packet), `[C]` covers `SendSummonChange7A` output and 13-byte wire layout while `CltPkt7ASummonChange` (`0` `CPD` calls) is marked `[I]` inline. Secondary builders not triggered in `run:2026-12-20-netmsg` (`0x02`, `0x06`, `0x1D`, `0x1E`, `0x4D`, `0x67`, `0x68`, `0x8D`, `0xA0`) are likewise marked `[I]` inline; the `87` uncaptured slots carry `[I]`. [C] (`run:2026-12-20-netmsg`)

| Op | Name | Len | Stage | Server builder(s) | Client handler | Wire fields after `u8 op` (little-endian) | Send condition | Owning spec | Tag |
|---|---|---:|---|---|---|---|---|---|---|
| `0x00` | `GameLoading` | 1 | `noop` | `fn:sub_0053B320_SendBytePacket@0x0053B320` | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | (none) | Join init after `0x01`, and `34 - pkt_len` trailing zero bytes queued by `0x3E` (`0x0053D130`) | [sim/frame](../sim/frame.md) | [C] |
| `0x01` | `GameFlags` | 8 | `immediate` | `fn:sub_0053B340_SendGameFlags01@0x0053B340` | `f0`: `fn:sub_0045C8B0_CltPkt01GameFlags@0x0045C8B0` | `+1 u8 difficulty`, `+2 u32 arena_flags`, `+6 u8 is_expansion`, `+7 u8 is_ladder` | Client join/enter game (`0x0052C265`, `0x00530DFD`) | [player/creation](../player/creation.md), [sim/frame](../sim/frame.md) | [C] |
| `0x02` | `LoadSuccessful` | 1 | `immediate` | `fn:sub_0053B320_SendBytePacket@0x0053B320`, `fn:sub_0052D980_SendKeepalive02@0x0052D980` (`[I]`) | `f0`: `fn:sub_0045C910_CltPkt02LoadDone@0x0045C910` | (none) | Join load completion (`0x0052FC0C`, `0x00530805`, `0x00530E91`) and `>= 5000` ms flush keepalive (`0x0052D980`) | [sim/frame](../sim/frame.md) | [C] |
| `0x03` | `LoadAct` | 12 | `immediate` | `fn:sub_0053B390_SendLoadAct03@0x0053B390` | `f0`: `fn:sub_0045C8E0_PktLoadAct@0x0045C8E0` | `+1 u8 act`, `+2 u32 map_seed`, `+6 u16 town_level_id`, `+8 u32 act_misc_seed` | Act DRLG attach on join and act transition (`0x0053AC22`; dispatch to `ClientActLoad` `[C]` `run:2026-10-11-seed-tree-p1`) | [rng/seeds](../rng/seeds.md), [drlg/lifecycle](../drlg/lifecycle.md), [quests/travel](../quests/travel.md) | [C] |
| `0x04` | `LoadComplete` | 1 | `immediate` | `fn:sub_0053B320_SendBytePacket@0x0053B320` | `f0`: `fn:sub_0045C9A0_CltPkt04LoadActDone@0x0045C9A0` | (none) | `ClientsRoomSync` (`0x0052D514`, `0x0052D5A2`) when initial act room load completes | [drlg/lifecycle](../drlg/lifecycle.md), [sim/frame](../sim/frame.md) | [C] |
| `0x05` | `UnloadComplete` | 1 | `immediate` | `fn:sub_0053B320_SendBytePacket@0x0053B320` | `f0`: `fn:sub_0045CA30_CltPkt05UnloadDone@0x0045CA30` | (none) | Act change (`PlayerChangeAct` `0x0053AE39`) and client leave/disconnect (`0x00530464`) | [drlg/lifecycle](../drlg/lifecycle.md), [quests/travel](../quests/travel.md) | [C] |
| `0x06` | `GameExitSuccess` | 1 | `immediate` | `fn:sub_0053B240_SendDirectExit06@0x0053B240` (`[I]`), `fn:sub_0053B320_SendBytePacket@0x0053B320` | `f0`: `fn:sub_0045CA60_CltPkt06GameExit@0x0045CA60` | (none) | Client leave teardown (`0x00530495` after optional `0xB3` save stream) or direct disconnect (`0x0053B240`) | [sim/frame](../sim/frame.md), [save/d2s](../save/d2s.md) | [C] |
| `0x07` | `MapRevealRoom` | 6 | `immediate` | `fn:sub_0053BC50_SendRoomLoad07@0x0053BC50` | `f0`: `fn:sub_0045CAB0_CltPkt07MapAdd@0x0045CAB0` | `+1 u16 room_x`, `+3 u16 room_y`, `+5 u8 level_id` | `RoomClientEnter` (`0x0053A8E0`) when a DRLG room enters client's near-room window | [drlg/lifecycle](../drlg/lifecycle.md) | [C] |
| `0x08` | `MapHideRoom` | 6 | `immediate` | `fn:sub_0053BC90_SendRoomUnload08@0x0053BC90` | `f0`: `fn:sub_0045CB20_CltPkt08MapRemove@0x0045CB20` | `+1 u16 room_x`, `+3 u16 room_y`, `+5 u8 level_id` | `RoomClientLeave` (`0x0053A9B0`) when a DRLG room leaves client's near-room window | [drlg/lifecycle](../drlg/lifecycle.md) | [C] |
| `0x09` | `AssignLevelWarp` | 11 | `immediate` | `fn:sub_0053BCD0_SendAssignWarp09@0x0053BCD0` | `f0`: `fn:sub_0045CB90_CltPkt09AssignWarp@0x0045CB90` | `+1 u8 unit_type`, `+2 u32 warp_guid`, `+6 u8 warp_id`, `+7 u16 x`, `+9 u16 y` | Room unit sync / `RoomClientEnter` for type-5 warp units in near rooms | [drlg/warps](../drlg/warps.md), [drlg/lifecycle](../drlg/lifecycle.md) | [I] |
| `0x0A` | `RemoveGroundUnit` | 6 | `immediate` | `fn:sub_0053BDA0_ClientSendUnitPacket6@0x0053BDA0`, `fn:sub_0053A770_ClientSendRoomRemovals@0x0053A770` | `f0`: `fn:sub_0045CC10_CltPkt0ARemoveUnit@0x0045CC10` | `+1 u8 unit_type`, `+2 u32 unit_guid` | `ClientsRoomSync` -> `ClientSendRoomRemovals` (`0x0053A770`) per room removal note and explicit unit removal (type `3` skipped) | [drlg/lifecycle](../drlg/lifecycle.md), [sim/frame](../sim/frame.md) | [C] |
| `0x0B` | `GameHandshake` | 6 | `immediate` | `fn:sub_0053B3D0_SendUnitPacket6@0x0053B3D0` | `f0`: `fn:sub_0045CC50_CltPkt0BHandshake@0x0045CC50` | `+1 u8 unit_type`, `+2 u32 unit_guid` | `ClientAddPlayerToGame` (`0x00539760` -> `0x00537946`) binding client's player unit | [player/creation](../player/creation.md), [sim/frame](../sim/frame.md) | [C] |
| `0x0C` | `NpcGetHit` | 9 | `deferred_unit` | `fn:sub_0053B430_SendNpcHit0C@0x0053B430` | `f2`: `fn:sub_0045CC70_CltPkt0CNpcHit@0x0045CC70` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | `+1 u8 unit_type`, `+2 u32 unit_guid`, `+6 u8 anim_mode`, `+7 u8 hit_class`, `+8 u8 life_and_flag` | Monster hit-recovery / knockback / death mode broadcast (`0x00597D56`) | [combat/damage](../combat/damage.md), [monsters/stats](../monsters/stats.md), [anim/timing](../anim/timing.md) | [C] |
| `0x0D` | `PlayerStop` | 13 | `deferred_unit` | `fn:sub_0053B4B0_SendPlayerStop0D@0x0053B4B0` | `f2`: `fn:sub_0045CCC0_CltPkt0DPlayerStop@0x0045CCC0` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | `+1 u8 unit_type`, `+2 u32 unit_guid`, `+6 u8 mode_or_hit`, `+7 u16 x`, `+9 u16 y`, `+11 u8 hit_class`, `+12 u8 life_pct` | Player mode stop / hit / death / resync broadcast (`6` callers in `0x00547F00..0x00580000`) | [anim/movement](../anim/movement.md), [combat/damage](../combat/damage.md) | [C] |
| `0x0E` | `SetObjectState` | 12 | `deferred_unit` | `fn:sub_0053B470_SendObjectState0E@0x0053B470` | `f2`: `fn:sub_0045CD10_CltPkt0EObjectState@0x0045CD10` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | `+1 u8 unit_type`, `+2 u32 object_guid`, `+6 u8 cmd_kind`, `+7 u8 portal_or_back_flag`, `+8 u32 target_mode` | Object mode change / door / chest / shrine operation (`0x00581A52`) | [objects](../objects/README.md), [drlg/collision](../drlg/collision.md) | [C] |
| `0x0F` | `PlayerMove` | 16 | `deferred_unit` | `fn:sub_0053B570_SendPlayerMove0F@0x0053B570` | `f2`: `fn:sub_0045CD40_CltPkt0FPlayerMove@0x0045CD40` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | `+1 u8 unit_type`, `+2 u32 player_guid`, `+6 u8 move_mode`, `+7 u16 target_x`, `+9 u16 target_y`, `+11 u8 unused_11`, `+12 u16 cur_x`, `+14 u16 cur_y` | Player walk/run ground-target broadcast (`PlayerModeCmd`) | [anim/movement](../anim/movement.md), [path/search](../path/search.md) | [I] |
| `0x10` | `PlayerMoveToTarget` | 16 | `deferred_unit` | `fn:sub_0053B520_SendPlayerToTarget10@0x0053B520` | `f2`: `fn:sub_0045CD90_CltPkt10PlayerToTarget@0x0045CD90` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | `+1 u8 unit_type`, `+2 u32 player_guid`, `+6 u8 move_mode`, `+7 u8 target_type`, `+8 u32 target_guid`, `+12 u16 cur_x`, `+14 u16 cur_y` | Player walk/run unit-target pursuit broadcast (`PLAYER_ModeCmdUnit`) | [anim/movement](../anim/movement.md), [path/search](../path/search.md) | [I] |
| `0x11` | `ReportKill` | 8 | `immediate` | `fn:sub_0053D850_SendReportKill11@0x0053D850` | `f0`: `fn:sub_0045D0F0_CltPkt11ReportKill@0x0045D0F0` | `+1 u8 unit_type`, `+2 u32 unit_guid`, `+6 u16 anim_mode` | Unit death/corpse mode report to nearby clients | [combat/damage](../combat/damage.md), [anim/timing](../anim/timing.md) | [C] |
| `0x12` | `S2C_0x12_ClientNoop` | 26 | `noop` | none (`0` builders) | `f0`: `fn:sub_0045D130_CltPkt12Noop@0x0045D130` | `+1 u8[25] unused_1` | Never sent (`0` server builders in `Game.exe`; client no-op `ret` stub) | none (client stub) | [I] |
| `0x13` | `S2C_0x13_ClientNoop` | 14 | `noop` | none (`0` builders) | `f0`: `fn:sub_0045D140_CltPkt13Noop@0x0045D140` | `+1 u8[13] unused_1` | Never sent (`0` server builders in `Game.exe`; client no-op `ret` stub) | none (client stub) | [I] |
| `0x14` | `S2C_0x14_ClientNoop` | 18 | `noop` | none (`0` builders) | `f0`: `fn:sub_0045D150_CltPkt14Noop@0x0045D150` | `+1 u8[17] unused_1` | Never sent (`0` server builders in `Game.exe`; client no-op `ret` stub) | none (client stub) | [I] |
| `0x15` | `ReassignUnit` | 11 | `immediate` | `fn:sub_0053BC10_SendReassign15@0x0053BC10` | `f0`: `fn:sub_0045D160_CltPkt15Reassign@0x0045D160` | `+1 u8 unit_type`, `+2 u32 unit_guid`, `+6 u16 x`, `+8 u16 y`, `+10 u8 snap_mode` | Teleport, warp, knockback, town respawn, or failed C2S `0x5F` reach test (`0x00548010`) | [anim/movement](../anim/movement.md), [path/search](../path/search.md), [quests/travel](../quests/travel.md) | [C] |
| `0x16` | `MultipleUnitCoords` | var | `immediate` | `fn:sub_0053E130_SendUnitsCoords16@0x0053E130`, `fn:sub_0052DA00_FlushSendPlayerPos16@0x0052DA00` | `f0`: `fn:sub_0045D2E0_CltPkt16UnitsCoords@0x0045D2E0` | `+1 u16 pkt_len`, `+3 u8 count`, `+4 u8[...] entries_raw`, `u8[...] trailing_pad` (unread on client) | `ClientFlushPackets` -> `0x0052DA00` -> `0x0053E130` only when `g_SrvSendPlayerPosFlag` (`0x00883D4C`, `PlayerPos` reg key) `!= 0` and `count > 0` | [sim/frame](../sim/frame.md), [anim/movement](../anim/movement.md) | [I] |
| `0x17` | `S2C_0x17_DISABLED` | 0 | `disabled` | none (`0` builders) | `f2`: `fn:sub_0045D260_CltPkt17Unreachable@0x0045D260` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | — (`g_CltPacketSizes[0x17] == 0`, `g_ClientPktHandlers[0x17].size == -1`, omitted from `CltPacketGetSize` switch) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x18` | `PlayerLifeManaStamBits` | 15 | `immediate` | `fn:sub_0053C230_SendLifeManaStam18@0x0053C230` | `f0`: `fn:sub_0045D9B0_CltPkt18LifeManaStam@0x0045D9B0` | `+1 u8[14] packed_bits` | Per-frame player stat/position sync when life/mana/stamina/regen and position all require full 15 B update | [stats/aggregate](../stats/aggregate.md), [anim/movement](../anim/movement.md), [sim/frame](../sim/frame.md) | [C] |
| `0x19` | `GoldToInvByte` | 2 | `immediate` | `fn:sub_0053E9B0_SendByteOrGoldStat@0x0053E9B0` | `f0`: `fn:sub_0045D780_CltPkt191FPlayerStat@0x0045D780` | `+1 u8 gold_delta` | Inventory gold (stat `14`) positive delta `< 256` (`0x0053E9B0`) | [items/economy](../items/economy.md), [stats/aggregate](../stats/aggregate.md) | [I] |
| `0x1A` | `AddExpByte` | 2 | `immediate` | `fn:sub_0053BDD0_SendExpGain1A1C@0x0053BDD0` | `f0`: `fn:sub_0045D780_CltPkt191FPlayerStat@0x0045D780` | `+1 u8 exp_delta` | Player experience (stat `13`) positive delta `< 256` (`0x0053BDD0`) | [player/creation](../player/creation.md), [stats/aggregate](../stats/aggregate.md) | [C] |
| `0x1B` | `AddExpWord` | 3 | `immediate` | `fn:sub_0053BDD0_SendExpGain1A1C@0x0053BDD0` | `f0`: `fn:sub_0045D780_CltPkt191FPlayerStat@0x0045D780` | `+1 u16 exp_delta` | Player experience (stat `13`) positive delta `256..65535` (`0x0053BDD0`) | [player/creation](../player/creation.md), [stats/aggregate](../stats/aggregate.md) | [C] |
| `0x1C` | `SetExpDword` | 5 | `immediate` | `fn:sub_0053BDD0_SendExpGain1A1C@0x0053BDD0` | `f0`: `fn:sub_0045D780_CltPkt191FPlayerStat@0x0045D780` | `+1 u32 experience` | Player experience (stat `13`) full set when delta `>= 65536`, `< 0` (death loss), or initial sync (`0x0053BDD0`) | [player/creation](../player/creation.md), [stats/aggregate](../stats/aggregate.md) | [C] |
| `0x1D` | `BaseAttributeByte` | 3 | `immediate` | `fn:sub_0053BE40_SendBaseAttr1D1F@0x0053BE40`, `fn:sub_0053E9B0_SendByteOrGoldStat@0x0053E9B0` (`[I]`) | `f0`: `fn:sub_0045D780_CltPkt191FPlayerStat@0x0045D780` | `+1 u8 stat_id`, `+2 u8 value` | Local player base stat sync when unsigned value `< 256` (`0x0053BE40`, `0x0053E9B0`) | [stats/aggregate](../stats/aggregate.md), [player/creation](../player/creation.md) | [C] |
| `0x1E` | `BaseAttributeWord` | 4 | `immediate` | `fn:sub_0053BE40_SendBaseAttr1D1F@0x0053BE40`, `fn:sub_0053E9B0_SendByteOrGoldStat@0x0053E9B0` (`[I]`) | `f0`: `fn:sub_0045D780_CltPkt191FPlayerStat@0x0045D780` | `+1 u8 stat_id`, `+2 u16 value` | Local player base stat sync when unsigned value `256..65535` (`0x0053BE40`, `0x0053E9B0`) | [stats/aggregate](../stats/aggregate.md), [player/creation](../player/creation.md) | [C] |
| `0x1F` | `BaseAttributeDword` | 6 | `immediate` | `fn:sub_0053BE40_SendBaseAttr1D1F@0x0053BE40`, `fn:sub_0053E9B0_SendByteOrGoldStat@0x0053E9B0` | `f0`: `fn:sub_0045D780_CltPkt191FPlayerStat@0x0045D780` | `+1 u8 stat_id`, `+2 u32 value` | Local player base stat sync when value `>= 65536` or negative, and bank/inv gold full sync (`0x0053BE40`, `0x0053E9B0`) | [stats/aggregate](../stats/aggregate.md), [player/creation](../player/creation.md), [items/economy](../items/economy.md) | [C] |
| `0x20` | `PlayerAttributeNotification` | 10 | `immediate` | `fn:sub_0053C1D0_SendPlayerAttrDelta20@0x0053C1D0` | `f0`: `fn:sub_0045D880_CltPkt20AttrDelta@0x0045D880` | `+1 u32 player_guid`, `+5 u8 stat_id`, `+6 u32 value` | Player attribute / level-up (stat `12`) broadcast to near-room clients (`0x0053C1D0`) | [stats/aggregate](../stats/aggregate.md), [player/creation](../player/creation.md) | [I] |
| `0x21` | `UpdateUnitSkill` | 12 | `immediate` | `fn:sub_0053C4A0_SendUnitSkill21@0x0053C4A0` | `f0`: `fn:sub_0045DCD0_CltPkt21UnitSkill@0x0045DCD0` | `+1 u8 unit_type`, `+2 u8 grant_flag`, `+3 u32 unit_guid`, `+7 u16 skill_id`, `+9 u8 base_level`, `+10 u8 unused_bonus` (unread on client), `+11 u8[1] uninit_11` (unread on client) | Single skill level grant or update on unit (`0x0053C4A0`) | [skills/dispatch](../skills/dispatch.md), [player/creation](../player/creation.md) | [C] |
| `0x22` | `UpdatePlayerItemSkillCount` | 12 | `immediate` | `fn:sub_0053C520_SendItemSkillCount22@0x0053C520` | `f0`: `fn:sub_0045DDB0_CltPkt22ItemSkillCount@0x0045DDB0` | `+1 u8 unit_type` (unread on client), `+2 u8[1] uninit_2` (unread on client), `+3 u32 player_guid`, `+7 u16 skill_id`, `+9 u8 amount`, `+10 u8[1] uninit_10` (unread on client), `+11 u8 skip_flag` | Item-provided / tome / scroll skill quantity change on player (`0x0053C520`) | [items/use](../items/use.md), [skills/dispatch](../skills/dispatch.md) | [C] |
| `0x23` | `AssignActiveSkill` | 13 | `immediate` | `fn:sub_0053C590_SendSetSkill23@0x0053C590` | `f0`: `fn:sub_0045DE10_CltPkt23SetSkill@0x0045DE10` | `+1 u8 unit_type` (unread on client), `+2 u32 player_guid`, `+6 u8 is_left`, `+7 u16 skill_id`, `+9 u32 owner_item_guid` | Active left/right hand skill selection on join, C2S `0x3C`, weapon swap, or equip (`0x0053C590`) | [skills/dispatch](../skills/dispatch.md), [player/creation](../player/creation.md) | [C] |
| `0x24` | `S2C_0x24_ClientNoop` | 90 | `noop` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | `+1 u8[89] unused_1` | Never sent (`0` server builders in `Game.exe`; client no-op `ret` stub) | none (client stub) | [I] |
| `0x25` | `S2C_0x25_ClientNoop` | 90 | `noop` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | `+1 u8[89] unused_1` | Never sent (`0` server builders in `Game.exe`; client no-op `ret` stub) | none (client stub) | [I] |
| `0x26` | `ChatMessage` | var | `immediate` | `fn:sub_0053C750_SendChatMsg26@0x0053C750` | `f0`: `fn:sub_0045DFC0_CltPkt26ChatMsg@0x0045DFC0` | `+1 u8 chat_kind`, `+2 u8 lang_id`, `+3 u8 unit_type`, `+4 u32 unit_guid`, `+8 u8 color`, `+9 u8 sub_type`, `+10 zstr sender_name`, `zstr message` | C2S `0x15` room chat / whisper / echo (`0x0054A470`, `0x0054A510`) and C2S `0x14` overhead bubble broadcast | [sim/frame](../sim/frame.md) | [C] |
| `0x27` | `NpcSpeechInfo` | 40 | `immediate` | `fn:sub_0053C8D0_SendNpcInfo27@0x0053C8D0` | `f0`: `fn:sub_0045E0A0_CltPkt27NpcInfo@0x0045E0A0` | `+1 u8 unit_type`, `+2 u32 unit_guid`, `+6 u8 count`, `+7 u8 unused_7` (unread on client), `+8 u8[32] entries` | NPC dialogue greeting / quest speech menu or monster countdown overhead (`0x0053C8D0`) | [quests/progression](../quests/progression.md) | [C] |
| `0x28` | `UpdateQuestInfo` | 103 | `immediate` | `fn:sub_0053D670_SendQuestRecord@0x0053D670` | `f0`: `fn:sub_0045D370_CltPkt28NpcQuestRecord@0x0045D370` | `+1 u8 sync_kind`, `+2 u32 npc_guid`, `+6 u8 timer_ticks`, `+7 u8[96] quest_flags` | NPC interaction quest sync, C2S `0x40` quest request, and quest state transitions (`0x0053D670`) | [quests/progression](../quests/progression.md), [save/d2s](../save/d2s.md) | [C] |
| `0x29` | `UpdateGameQuestLog` | 97 | `immediate` | `fn:sub_0053D700_SendGameQuestInfo29@0x0053D700` | `f0`: `fn:sub_0045D3A0_CltPkt29GameQuestInfo@0x0045D3A0` | `+1 u8[96] game_quest_flags` | Initial game-level quest history sync on join (`0x0053D700`) | [quests/progression](../quests/progression.md) | [C] |
| `0x2A` | `NpcTransactionResult` | 15 | `immediate` | `fn:sub_0053D740_SendNpcTransact2A@0x0053D740` | `f0`: `fn:sub_0045E0D0_CltPkt2ANpcTransact@0x0045E0D0` | `+1 u8 trade_type`, `+2 u8 result_code`, `+3 u8[4] uninit_3` (unread on client), `+7 u32 npc_guid`, `+11 u32 player_gold` | Completion or refusal of vendor buy, sell, repair, Cain identify, gamble, or merc hire/resurrect (`16` callers) | [items/vendors](../items/vendors.md), [items/economy](../items/economy.md), [hirelings](../hirelings/README.md) | [C] |
| `0x2B` | `S2C_0x2B_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x2C` | `PlayUnitSound` | 8 | `immediate` | `fn:sub_0053D780_SendPlaySound2C@0x0053D780` | `f0`: `fn:sub_0045E110_CltPkt2CPlaySound@0x0045E110` | `+1 u8 unit_type`, `+2 u32 unit_guid`, `+6 u16 sound_id` | Server-triggered unit voice/quest sound (`0x0057177C` -> `0x0053D780`) | none (audio UI out of scope) | [C] |
| `0x2D` | `S2C_0x2D_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x2E` | `S2C_0x2E_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x2F` | `S2C_0x2F_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x30` | `S2C_0x30_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x31` | `S2C_0x31_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x32` | `S2C_0x32_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x33` | `S2C_0x33_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x34` | `S2C_0x34_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x35` | `S2C_0x35_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x36` | `S2C_0x36_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x37` | `S2C_0x37_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x38` | `S2C_0x38_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x39` | `S2C_0x39_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x3A` | `S2C_0x3A_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x3B` | `S2C_0x3B_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x3C` | `S2C_0x3C_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x3D` | `S2C_0x3D_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x3E` | `UpdateItemStat` | var | `immediate` | `fn:sub_0053D130_SendItemStat3E@0x0053D130` | `f0`: `fn:sub_0045E130_CltPkt3EItemStat@0x0045E130` | `+1 u8 pkt_len`, `+2 u8[...] bitstream` | Single item stat mutation (stack quantity, durability, charges) queued to owner client (`0x0053D130`, padded to 34 B) | [items/inventory](../items/inventory.md), [items/use](../items/use.md), [items/economy](../items/economy.md) | [C] |
| `0x3F` | `UseStackableItem` | 8 | `immediate` | `fn:sub_0053D220_SendUseStackable3F@0x0053D220` | `f0`: `fn:sub_0045E220_CltPkt3FUseStackable@0x0045E220` | `+1 u8 cursor_spell_icon`, `+2 u32 item_guid`, `+6 u16 skill_id` | Targetable scroll/tome identify or dormant transmogrify cursor spell arm/cancel (`0x0053D220`) | [items/use](../items/use.md) | [C] |
| `0x40` | `SetItemFlagsLegacy` | 13 | `immediate` | `fn:sub_0053D270_SendItemFlags40@0x0053D270` (uncalled) | `f0`: `fn:sub_0045E240_CltPkt40ItemFlags@0x0045E240` | `+1 u32 item_guid`, `+5 u32 flags_mask`, `+9 u32 set_flag` | Never sent in 1.14d (`0` callers/xrefs to `0x0053D270`; superseded by `0x7D`) | [items/inventory](../items/inventory.md) | [I] |
| `0x41` | `S2C_0x41_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x42` | `ClearCursor` | 6 | `immediate` | `fn:sub_0053D2E0_SendClearCursor42@0x0053D2E0` | `f0`: `fn:sub_0045E270_CltPkt42ClearCursor@0x0045E270` | `+1 u8 unit_type`, `+2 u32 unit_guid` | Server clears/consumes player cursor item (`0x0053D2E0`) | [items/inventory](../items/inventory.md), [items/trade](../items/trade.md) | [C] |
| `0x43` | `S2C_0x43_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x44` | `S2C_0x44_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x45` | `S2C_0x45_ClientNoop` | 13 | `noop` | none (`0` builders) | `f0`: `fn:sub_0045E290_CltPkt45Noop@0x0045E290` | `+1 u8[12] unused_1` | Never sent (`0` server builders in `Game.exe`; client no-op `ret` stub) | none (client stub) | [I] |
| `0x46` | `S2C_0x46_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x47` | `Relator1` | 11 | `immediate` | `fn:sub_0053D370_SendRelator1_47@0x0053D370` | `f0`: `fn:sub_0045E2A0_CltPkt47Relator1@0x0045E2A0` | `+1 u8 unit_type`, `+2 u8[1] zero_2` (unread on client), `+3 u32 unit_guid`, `+7 u8[4] zero_7` (unread on client) | Unit inventory/equipment relator refresh (`0x0053D370`) | [stats/aggregate](../stats/aggregate.md), [items/inventory](../items/inventory.md) | [C] |
| `0x48` | `Relator2` | 11 | `immediate` | `fn:sub_0053D3C0_SendRelator2_48@0x0053D3C0` | `f0`: `fn:sub_0045E2D0_CltPkt48Relator2@0x0045E2D0` | `+1 u8 unit_type`, `+2 u8 param_flag` (unread on client), `+3 u32 unit_guid`, `+7 u8[4] zero_7` (unread on client) | Parameterized unit relator refresh (`0x0053D3C0`) | [stats/aggregate](../stats/aggregate.md), [items/inventory](../items/inventory.md) | [C] |
| `0x49` | `S2C_0x49_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x4A` | `S2C_0x4A_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x4B` | `S2C_0x4B_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x4C` | `UnitSkillOnTarget` | 16 | `deferred_unit` | `fn:sub_0053D530_SendSkillCastUnit4C99@0x0053D530` | `f2`: `fn:sub_0045DF00_CltPkt4CSkillCastUnit@0x0045DF00` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | `+1 u8 unit_type`, `+2 u32 caster_guid`, `+6 u16 skill_id`, `+8 u8 skill_level`, `+9 u8 target_type`, `+10 u32 target_guid`, `+14 u16 flags_or_zero` (unread on client) | Unit skill cast on target unit when `triggered == 0` (`0x0053D530`) | [skills/dispatch](../skills/dispatch.md), [anim/timing](../anim/timing.md) | [C] |
| `0x4D` | `UnitCastSkillXY` | 17 | `deferred_unit` | `fn:sub_0053D4D0_SendSkillCastXY4D9A@0x0053D4D0`, `fn:sub_0053D530_SendSkillCastUnit4C99@0x0053D530` (`[I]`) | `f2`: `fn:sub_0045DF60_CltPkt4DSkillCastXY@0x0045DF60` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | `+1 u8 unit_type`, `+2 u32 caster_guid`, `+6 u32 skill_id`, `+10 u8 skill_level`, `+11 u16 x`, `+13 u16 y`, `+15 u16 flags_or_zero` (unread on client) | Unit skill cast at `(x, y)` when `triggered == 0` (`0x0053D4D0`, or `0x0053D530` with null target) | [skills/dispatch](../skills/dispatch.md), [anim/timing](../anim/timing.md) | [C] |
| `0x4E` | `MercForHire` | 7 | `immediate` | `fn:sub_0053D7B0_SendMercForHire4E@0x0053D7B0` | `f0`: `fn:sub_0045E3D0_CltPkt4EMercForHire@0x0045E3D0` | `+1 u16 merc_slot_id`, `+3 u32 merc_seed` | Hireling vendor roster entry stream during C2S `0x38` hire menu (`0x00576872` -> `0x0053D7B0`) | [hirelings](../hirelings/README.md) | [I] |
| `0x4F` | `MercForHireListStart` | 1 | `immediate` | `fn:sub_0053B320_SendBytePacket@0x0053B320` | `f0`: `fn:sub_0045E3C0_CltPkt4FMercListDone@0x0045E3C0` | (none) | Hireling vendor roster reset header before `0x4E` loop for NPC classes `150`, `198`, `252`, `515` (`0x005767B2`) | [hirelings](../hirelings/README.md) | [I] |
| `0x50` | `QuestMessage` | 15 | `immediate` | `fn:sub_0053D7E0_SendQuestMessage50@0x0053D7E0` | `f0`: `fn:sub_0045E370_CltPkt50QuestMsg@0x0045E370` | `+1 u16 msg_type`, `+3 u16 arg0`, `+5 u16 arg1`, `+7 u16 arg2`, `+9 u16 arg3`, `+11 u16 arg4`, `+13 u16 arg5` | Quest progress/counter update (`6` quest callbacks + C2S `0x40` via `0x0054624E`) | [quests/progression](../quests/progression.md) | [C] |
| `0x51` | `AssignObject` | 14 | `immediate` | `fn:sub_0053BD10_SendAssignObject51@0x0053BD10` | `f0`: `fn:sub_0045CBD0_CltPkt51AssignObject@0x0045CBD0` | `+1 u8 unit_type`, `+2 u32 object_guid`, `+6 u16 object_class_id`, `+8 u16 x`, `+10 u16 y`, `+12 u8 object_mode`, `+13 u8 interact_type` | Room unit sync / object creation for type-2 world objects in near rooms (`0x0053BD10`) | [objects](../objects/README.md), [drlg/lifecycle](../drlg/lifecycle.md), [quests/travel](../quests/travel.md) | [C] |
| `0x52` | `QuestLogInfo` | 42 | `immediate` | `fn:sub_0053D840_SendQuestLogInfo52@0x0053D840` | `f0`: `fn:sub_0045CC00_CltPkt52QuestLog@0x0045CC00` | `+1 u8[41] quest_log_bytes` | C2S `0x40` quest-log open (`QUESTS_SendPlayerQuestInfo` `0x00546259` -> `0x0053D840`) | [quests/progression](../quests/progression.md) | [C] |
| `0x53` | `ActLightClock` | 10 | `immediate` | `fn:sub_0053C900_ClientSendActClock@0x0053C900` | `f0`: `fn:sub_0045E300_CltPkt53ActClock@0x0045E300` | `+1 u32 period_index`, `+5 u32 tick_in_period`, `+9 u8 eclipse_flag` | `ActsClockPass` (`0x0052D7B0`) on act light period change, eclipse transition, and act entry (`0x0053C900`) | [sim/frame](../sim/frame.md), [quests/progression](../quests/progression.md) | [C] |
| `0x54` | `S2C_0x54_ClientNoop` | 3 | `noop` | none (`0` builders) | `f0`: `fn:sub_0045E3B0_CltPkt54Noop@0x0045E3B0` | `+1 u8[2] unused_1` | Never sent (`0` server builders in `Game.exe`; client no-op `ret` stub) | none (client stub) | [I] |
| `0x55` | `S2C_0x55_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x56` | `S2C_0x56_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x57` | `MonsterUniqueEnchants` | 14 | `immediate` | `fn:sub_0053D880_SendUniqueEnchants57@0x0053D880` | `f0`: `fn:sub_0045E400_CltPkt57UniqueEnchants@0x0045E400` | `+1 u32 mon_guid`, `+5 u8 mon_flag_type`, `+6 u16 name_seed`, `+8 u8 umod_0`, `+9 u8 umod_1`, `+10 u16 umod_2`, `+12 u16 minion_or_champ_flag` | Boss/unique monster enchant sync in near rooms (`0x0053D880`) | [monsters/special](../monsters/special.md) | [I] |
| `0x58` | `OpenUiPanel` | 7 | `immediate` | `fn:sub_0053D8D0_SendOpenUi58@0x0053D8D0` | `f0`: `fn:sub_0045E490_CltPkt58OpenUi@0x0045E490` | `+1 u32 target_guid`, `+5 u8 ui_id`, `+6 u8 param` | Open stash, Horadric Cube, Charsi imbue, Larzuk socket, Anya personalize, or orifice UI (`14` callers) | [items/cube](../items/cube.md), [items/vendors](../items/vendors.md), [items/quality](../items/quality.md), [items/sockets-runewords](../items/sockets-runewords.md), [objects](../objects/README.md) | [I] |
| `0x59` | `AssignPlayer` | 26 | `immediate` | `fn:sub_0053E8F0_SendAssignPlayer59@0x0053E8F0` | `f0`: `fn:sub_0045E4C0_CltPkt59AssignPlayer@0x0045E4C0` | `+1 u32 player_guid`, `+5 u8 char_class`, `+6 u8[16] char_name`, `+22 u16 x`, `+24 u16 y` | Assign local or remote player unit into client world on join or near-room entry (`0x0053E8F0`) | [player/creation](../player/creation.md), [drlg/lifecycle](../drlg/lifecycle.md) | [C] |
| `0x5A` | `EventMessage` | 40 | `immediate` | `fn:sub_0053C850_SendEvent5A@0x0053C850` | `f0`: `fn:sub_0045E070_CltPkt5AEventMsg@0x0045E070` | `+1 u8 event_type`, `+2 u8 color`, `+3 u32 arg`, `+7 u8 arg_type`, `+8 u8[16] name1`, `+24 u8[16] name2` | Join/drop/hostility/party/squelch/trade/quest event banners (`0x0053C850`; trade sends logged in `run:2026-11-10-trade`) | [player/party](../player/party.md), [items/trade](../items/trade.md), [quests/progression](../quests/progression.md) | [C] |
| `0x5B` | `PlayerInGame` | var | `immediate` | `fn:sub_0053C940_SendPlayerInGame5B@0x0053C940` | `f0`: `fn:sub_0045E4E0_CltPkt5BPlayerInGame@0x0045E4E0` | `+1 u16 pkt_len`, `+3 u32 player_guid`, `+7 u8 char_class`, `+8 u8[16] char_name_fixed`, `+24 u16 char_level`, `+26 u16 party_id`, `+28 u16 unused_28`, `+30 u16 unused_30`, `+32 u16 guild_flags`, `+34 zstr guild_tag_zstr`, `zstr guild_name_zstr` | Player join broadcast and existing-roster dump to joining client (`0x0053C940`) | [player/party](../player/party.md), [player/creation](../player/creation.md) | [C] |
| `0x5C` | `PlayerLeftGame` | 5 | `immediate` | `fn:sub_0053CA90_SendPlayerLeft5C@0x0053CA90` | `f0`: `fn:sub_0045E530_CltPkt5CPlayerLeft@0x0045E530` | `+1 u32 player_guid` | Player leave/disconnect broadcast to remaining clients (`0x0053CA90`) | [player/party](../player/party.md) | [I] |
| `0x5D` | `QuestItemState` | 6 | `immediate` | `fn:sub_0053D710_SendQuestStatus5D@0x0053D710` | `f0`: `fn:sub_0045E540_CltPkt5DQuestStatus@0x0045E540` | `+1 u8 quest_id`, `+2 u8 alert_flags`, `+3 u8 filter_status`, `+4 u16 extra_count` | Quest state filter / remaining-monster counter / quest icon update (`18` quest callers -> `0x0053D710`) | [quests/progression](../quests/progression.md) | [I] |
| `0x5E` | `GameQuestAvailability` | 38 | `immediate` | `fn:sub_0053D830_SendGameQuestAvail5E@0x0053D830` | `f0`: `fn:sub_0045E570_CltPkt5EGameQuestAvail@0x0045E570` | `+1 u8[37] quest_avail_bytes` | Join quest availability summary (`0x005465FE` -> `0x0053D830`) | [quests/progression](../quests/progression.md) | [C] |
| `0x5F` | `PlayerClear` | 5 | `immediate` | `fn:sub_0053B400_SendDwordPacket@0x0053B400` | `f0`: `fn:sub_0045E5D0_CltPkt5FPlayerClear@0x0045E5D0` | `+1 u32 value` | `ClientAddPlayerToGame` (`0x005398FF` -> `0x0053B400`) player-data word sync | [player/creation](../player/creation.md) | [C] |
| `0x60` | `TownPortalState` | 7 | `immediate` | `fn:sub_0053D900_SendTownPortalState60@0x0053D900` | `f0`: `fn:sub_0045E610_CltPkt60TownPortalState@0x0045E610` | `+1 u8 state_flags`, `+2 u8 dest_level_id`, `+3 u32 portal_obj_guid` | Town-portal object creation / destination level state update (`0x0053D900`) | [quests/travel](../quests/travel.md), [objects](../objects/README.md) | [C] |
| `0x61` | `CanGoToAct` | 2 | `immediate` | `fn:sub_0053D940_SendCanGoAct61@0x0053D940` | `f0`: `fn:sub_0045E660_CltPkt61CanGoAct@0x0045E660` | `+1 u8 max_act` | Act-transition eligibility unlock on quest completion / join (`0x0053D940`) | [quests/travel](../quests/travel.md), [quests/progression](../quests/progression.md) | [I] |
| `0x62` | `MakeUnitTargetable` | 7 | `immediate` | `fn:sub_0053D6D0_SendQuestIntroFlag62@0x0053D6D0` | `f0`: `fn:sub_0045D390_CltPkt62QuestIntroFlag@0x0045D390` | `+1 u8 unit_type`, `+2 u32 unit_guid`, `+6 u8[1] zero_6` (unread on client) | Quest monster targetable flag (sets bit `0x2` on `unit->dwFlags1` when `unit_type == 1` via `0x004B5320`; `0x0053D6D0`) | [quests/progression](../quests/progression.md), [monsters/ai/machinery](../monsters/ai/machinery.md) | [I] |
| `0x63` | `OpenWaypointMenu` | 21 | `immediate` | `fn:sub_0053D960_SendWaypointMenu63@0x0053D960` | `f0`: `fn:sub_0045E670_CltPkt63WaypointMenu@0x0045E670` | `+1 u32 waypoint_guid`, `+5 u8[16] waypoint_bitmask` | Operating a waypoint object (`0x00584F1C` -> `0x0053D960`) | [quests/travel](../quests/travel.md), [save/d2s](../save/d2s.md), [objects](../objects/README.md) | [C] |
| `0x64` | `S2C_0x64_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x65` | `PlayerKillCount` | 7 | `immediate` | `fn:sub_0053D9C0_SendPlayerKillCount65@0x0053D9C0` | `f0`: `fn:sub_0045E6B0_CltPkt65PlayerKillCount@0x0045E6B0` | `+1 u32 player_guid`, `+5 u16 kill_count` | Player kill-counter increment in arena mode (`0x0053D9C0`) | [combat/damage](../combat/damage.md) | [C] |
| `0x66` | `S2C_0x66_ClientNoop` | 7 | `noop` | none (`0` builders) | `f0`: `fn:sub_0045E6C0_CltPkt66Noop@0x0045E6C0` | `+1 u8[6] unused_1` | Never sent (`0` server builders in `Game.exe`; client no-op `ret` stub) | none (client stub) | [I] |
| `0x67` | `NpcMove` | 16 | `deferred_unit` | `fn:sub_0053B710_SendMonMove67@0x0053B710`, `fn:sub_0053B910_SendMonMoveXY67@0x0053B910` (`[I]`) | `f2`: `fn:sub_0045CDE0_CltPkt67MonMove@0x0045CDE0` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | `+1 u32 mon_guid`, `+5 u8 move_type`, `+6 u16 x`, `+8 u16 y`, `+10 u8 anim_param`, `+11 u8 dir_or_flag`, `+12 u8 vel_mode`, `+13 i16 vel_override`, `+15 u8 extra_flag` | Monster walk/run to `(x, y)` broadcast (`0x0053B710`, `0x0053B910`) | [monsters/ai/machinery](../monsters/ai/machinery.md), [anim/movement](../anim/movement.md), [path/search](../path/search.md) | [C] |
| `0x68` | `NpcMoveToTarget` | 21 | `deferred_unit` | `fn:sub_0053B5F0_SendMonMoveTarget68@0x0053B5F0`, `fn:sub_0053B7F0_SendMonMoveTargetXY68@0x0053B7F0` (`[I]`) | `f2`: `fn:sub_0045CE30_CltPkt68MonMoveTarget@0x0045CE30` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | `+1 u32 mon_guid`, `+5 u8 move_type`, `+6 u16 cur_x`, `+8 u16 cur_y`, `+10 u8 target_type`, `+11 u32 target_guid`, `+15 u8 anim_param`, `+16 u8 dir_or_flag`, `+17 u8 vel_mode`, `+18 i16 vel_override`, `+20 u8 extra_flag` | Monster walk/run toward target unit broadcast (`0x0053B5F0`, `0x0053B7F0`) | [monsters/ai/machinery](../monsters/ai/machinery.md), [anim/movement](../anim/movement.md), [path/search](../path/search.md) | [C] |
| `0x69` | `SetNpcMode` | 12 | `deferred_unit` | `fn:sub_0053BA40_SendMonState69@0x0053BA40` | `f2`: `fn:sub_0045CEA0_CltPkt69MonState@0x0045CEA0` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | `+1 u32 mon_guid`, `+5 u8 mon_mode`, `+6 u16 x`, `+8 u16 y`, `+10 u8 life_pct_128`, `+11 u8 anim_param` | Monster mode change (neutral, death, corpse, knockback, revive) broadcast (`0x0053BA40`) | [monsters/ai/machinery](../monsters/ai/machinery.md), [anim/timing](../anim/timing.md), [monsters/stats](../monsters/stats.md) | [C] |
| `0x6A` | `NpcModeTarget` | 12 | `deferred_unit` | `fn:sub_0053B9F0_SendMonStateUnk6A@0x0053B9F0` | `f2`: `fn:sub_0045CEF0_CltPkt6AMonStateUnk@0x0045CEF0` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | `+1 u32 mon_guid`, `+5 u8 mon_mode`, `+6 u8 target_type`, `+7 u32 target_guid`, `+11 u8 anim_param` | Monster targeted mode transition broadcast (`0x0053B9F0`) | [monsters/ai/machinery](../monsters/ai/machinery.md), [anim/timing](../anim/timing.md) | [I] |
| `0x6B` | `NpcActionXY` | 16 | `deferred_unit` | `fn:sub_0053BB00_SendMonActionXY6B@0x0053BB00` | `f2`: `fn:sub_0045CF40_CltPkt6BMonActionXY@0x0045CF40` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | `+1 u32 mon_guid`, `+5 u8 action_mode`, `+6 u16 target_x`, `+8 u16 target_y`, `+10 u8 hit_or_flag`, `+11 u8 anim_param`, `+12 u16 cur_x`, `+14 u16 cur_y` | Monster attack/skill action at `(x, y)` broadcast (`0x0053BB00`) | [monsters/ai/machinery](../monsters/ai/machinery.md), [combat/delivery](../combat/delivery.md), [anim/timing](../anim/timing.md) | [C] |
| `0x6C` | `NpcAttackTarget` | 16 | `deferred_unit` | `fn:sub_0053BAA0_SendMonAttackUnit6C@0x0053BAA0` | `f2`: `fn:sub_0045CFB0_CltPkt6CMonAttackUnit@0x0045CFB0` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | `+1 u32 mon_guid`, `+5 u8 attack_mode`, `+6 u8 target_type`, `+7 u32 target_guid`, `+11 u8 hit_or_flag`, `+12 u16 cur_x`, `+14 u16 cur_y` | Monster attack/skill action on target unit broadcast (`0x0053BAA0`) | [monsters/ai/machinery](../monsters/ai/machinery.md), [combat/delivery](../combat/delivery.md), [anim/timing](../anim/timing.md) | [C] |
| `0x6D` | `NpcStop` | 10 | `deferred_unit` | `fn:sub_0053BB70_SendMonStop6D@0x0053BB70` | `f2`: `fn:sub_0045D010_CltPkt6DMonStop@0x0045D010` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | `+1 u32 mon_guid`, `+5 u16 x`, `+7 u16 y`, `+9 u8 life_pct_128` | Monster stop / position resync broadcast (`0x0053BB70`) | [monsters/ai/machinery](../monsters/ai/machinery.md), [anim/movement](../anim/movement.md), [monsters/stats](../monsters/stats.md) | [C] |
| `0x6E` | `S2C_0x6E_DeferredStub` | 1 | `deferred_unit` | none (`0` builders) | `f2`: `fn:sub_0045D0A0_CltPkt6ENoop@0x0045D0A0` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | (none) | Never sent (`0` server builders in `Game.exe`; client no-op `ret` stub) | none (client stub) | [I] |
| `0x6F` | `S2C_0x6F_DeferredStub` | 1 | `deferred_unit` | none (`0` builders) | `f2`: `fn:sub_0045D0B0_CltPkt6FNoop@0x0045D0B0` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | (none) | Never sent (`0` server builders in `Game.exe`; client no-op `ret` stub) | none (client stub) | [I] |
| `0x70` | `S2C_0x70_DeferredStub` | 1 | `deferred_unit` | none (`0` builders) | `f2`: `fn:sub_0045D0C0_CltPkt70Noop@0x0045D0C0` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | (none) | Never sent (`0` server builders in `Game.exe`; client no-op `ret` stub) | none (client stub) | [I] |
| `0x71` | `S2C_0x71_DeferredStub` | 1 | `deferred_unit` | none (`0` builders) | `f2`: `fn:sub_0045D0D0_CltPkt71Noop@0x0045D0D0` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | (none) | Never sent (`0` server builders in `Game.exe`; client no-op `ret` stub) | none (client stub) | [I] |
| `0x72` | `S2C_0x72_DeferredStub` | 1 | `deferred_unit` | none (`0` builders) | `f2`: `fn:sub_0045D0E0_CltPkt72Noop@0x0045D0E0` (`f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900`) | (none) | Never sent (`0` server builders in `Game.exe`; client no-op `ret` stub) | none (client stub) | [I] |
| `0x73` | `SpawnServerMissile` | 32 | `immediate` | `fn:sub_0053DA10_SendMissileData73@0x0053DA10` | `f0`: `fn:sub_0045E6D0_CltPkt73MissileData@0x0045E6D0` | `+1 u32 unused_1` (unread on client), `+5 u16 missile_class_id`, `+7 u32 x`, `+11 u32 y`, `+15 u32 target_x`, `+19 u32 target_y`, `+23 u16 start_frame`, `+25 u8 owner_type`, `+26 u32 owner_guid`, `+30 u8 skill_level`, `+31 u8 pierce_idx` | Server-authoritative missile spawn notification (`0x0059FFE1` -> `0x0053DA10`) | [skills/missiles](../skills/missiles.md) | [I] |
| `0x74` | `PlayerCorpseAssign` | 10 | `immediate` | `fn:sub_0053DA40_SendCorpseAssign74@0x0053DA40` | `f0`: `fn:sub_0045E7B0_CltPkt74CorpseAssign@0x0045E7B0` | `+1 u8 assign_flag`, `+2 u32 owner_player_guid`, `+6 u32 corpse_guid` | Player corpse unit creation / cleanup link to owner player (`0x0053DA40`) | [player/creation](../player/creation.md), [items/inventory](../items/inventory.md) | [I] |
| `0x75` | `PartyPlayerInfo` | 13 | `immediate` | `fn:sub_0053DA90_SendPartyPlayerInfo75@0x0053DA90` | `f0`: `fn:sub_0045E7E0_CltPkt75PartyPlayerInfo@0x0045E7E0` | `+1 u32 player_guid`, `+5 u16 party_id`, `+7 u16 char_level`, `+9 u16 relation_flags`, `+11 u16 in_my_party` | Periodic / event party roster level & flags update (`0x0053DA90`) | [player/party](../player/party.md) | [C] |
| `0x76` | `PlayerInProximity` | 6 | `immediate` | `fn:sub_0053B3D0_SendUnitPacket6@0x0053B3D0` | `f0`: `fn:sub_0045E050_CltPkt76PlayerOverfull@0x0045E050` | `+1 u8 unit_type`, `+2 u32 unit_guid` | Inventory overfull / drop notification (`0x0053B3D0` with `DL = 0x76`) | [items/inventory](../items/inventory.md) | [C] |
| `0x77` | `TradeButtonAction` | 2 | `immediate` | `fn:sub_0053CAB0_SendTrade77@0x0053CAB0` | `f0`: `fn:sub_0045E800_CltPkt77TradeUi@0x0045E800` | `+1 u8 trade_action` | Player trade / cube / stash UI state action (`0x0053CAB0`; trade actions logged in `run:2026-11-10-trade`) | [items/trade](../items/trade.md), [items/cube](../items/cube.md) | [C] |
| `0x78` | `StartPlayerTrade` | 21 | `immediate` | `fn:sub_0053CAD0_SendTrade78@0x0053CAD0` | `f0`: `fn:sub_0045E810_CltPkt78TradeOpen@0x0045E810` | `+1 u8[16] partner_name`, `+17 u32 partner_guid` | Open player-to-player trade window (`0x0053CAD0`) | [items/trade](../items/trade.md) | [I] |
| `0x79` | `GoldInTrade` | 6 | `immediate` | `fn:sub_0053CBE0_SendGold79@0x0053CBE0` | `f0`: `fn:sub_0045E850_CltPkt79GoldInTrade@0x0045E850` | `+1 u8 is_my_gold`, `+2 u32 gold_amount` | Update gold offer on trade screen (`0x0053CBE0`; logged in `run:2026-11-10-trade`) | [items/trade](../items/trade.md) | [I] |
| `0x7A` | `SummonAction` | 13 | `immediate` | `fn:sub_0053CB30_SendSummonChange7A@0x0053CB30` | `f0`: `fn:sub_0045E860_CltPkt7ASummonChange@0x0045E860` (`[I]`, post-final-flush) | `+1 u8 is_add`, `+2 u8 skill_tree_or_pet_type`, `+3 u16 pet_class_id`, `+5 u32 player_guid`, `+9 u32 pet_guid` | Pet / minion / summon added or removed on player (`0x0053CB30`) | [skills/catalogue](../skills/catalogue.md), [hirelings](../hirelings/README.md) | [C] |
| `0x7B` | `AssignSkillHotkey` | 8 | `immediate` | `fn:sub_0053DB20_SendAssignHotkey7B@0x0053DB20` | `f0`: `fn:sub_0045E8D0_CltPkt7BAssignHotkey@0x0045E8D0` | `+1 u8 hotkey_slot`, `+2 u16 skill_and_hand`, `+4 u32 owner_item_guid` | Initial hotkey table dump on join (`0x0053DB20`) | [save/d2s](../save/d2s.md), [skills/dispatch](../skills/dispatch.md) | [C] |
| `0x7C` | `UseSpecialScroll` | 6 | `immediate` | `fn:sub_0053B3D0_SendUnitPacket6@0x0053B3D0` | `f0`: `fn:sub_0045E910_CltPkt7CUseSpecialItem@0x0045E910` | `+1 u8 scroll_kind`, `+2 u32 item_guid` | Using Scroll of Inifuss / Malah's Potion (`0x0053B3D0` with `DL = 0x7C`) | [quests/progression](../quests/progression.md), [items/use](../items/use.md) | [C] |
| `0x7D` | `SetItemFlags` | 18 | `immediate` | `fn:sub_0053D440_SendSetItemFlags7D@0x0053D440` | `f0`: `fn:sub_0045E930_CltPkt7DSetItemFlags@0x0045E930` | `+1 u8 owner_unit_type`, `+2 u32 owner_unit_guid`, `+6 u32 item_guid`, `+10 u32 flags_mask`, `+14 u32 set_flag` | Item flag mutation (identify, break, repair, socket, personalize, runeword; `0x0053D440`) | [items/inventory](../items/inventory.md), [items/economy](../items/economy.md), [items/sockets-runewords](../items/sockets-runewords.md), [items/quality](../items/quality.md) | [I] |
| `0x7E` | `CMncfLogonCheck` | 5 | `immediate` | `fn:sub_0053DB70_SendLogonCheck7E@0x0053DB70` | `f0`: `fn:sub_0045E970_CltPkt7ELogonCheck@0x0045E970` | `+1 u8[4] uninit_1` (unread on client) | Initial logon check during client join (`0x0053DB70`) | [sim/frame](../sim/frame.md) | [C] |
| `0x7F` | `PartyMemberLoc` | 10 | `immediate` | `fn:sub_0053CDF0_ClientSendPartyUnit@0x0053CDF0` | `f0`: `fn:sub_0045E990_CltPkt7FPartyMemberLoc@0x0045E990` | `+1 u8 is_player`, `+2 u16 life_pct`, `+4 u32 unit_guid`, `+8 u16 level_id` | Periodic `ClientSendPartyUnit` (`0x0053CDF0`) when cached life percent or level ID changed (`0x0053CD80`) | [player/party](../player/party.md), [sim/frame](../sim/frame.md) | [C] |
| `0x80` | `S2C_0x80_DISABLED` | 0 | `disabled` | none (`0` builders) | `NULL` (`data:g_ClientPktHandlers@0x007114D0`) | — (`g_CltPacketSizes[0x80] == 0`, `g_ClientPktHandlers[0x80] = {NULL, 4, NULL}`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x81` | `AssignMerc` | 20 | `immediate` | `fn:sub_0053CB80_SendMercAssign81@0x0053CB80` | `f0`: `fn:sub_0045E890_CltPkt81MercAssign@0x0045E890` | `+1 u8 merc_kind`, `+2 u16 merc_class_id`, `+4 u32 owner_player_guid`, `+8 u32 merc_guid`, `+12 u32 merc_seed`, `+16 u32 name_or_wseed` | Hireling creation, load, resurrection, or owner rebind (`0x0053CB80`) | [hirelings](../hirelings/README.md) | [C] |
| `0x82` | `PortalOwnership` | 29 | `immediate` | `fn:sub_0053DB90_SendPortalOwner82@0x0053DB90` | `f0`: `fn:sub_0045E9D0_CltPkt82PortalOwner@0x0045E9D0` | `+1 u32 owner_guid`, `+5 u8[16] owner_name`, `+21 u32 local_portal_guid`, `+25 u32 remote_portal_guid` | Town portal spawn/link ownership broadcast (`0x0053DB90`) | [quests/travel](../quests/travel.md), [objects](../objects/README.md), [player/party](../player/party.md) | [C] |
| `0x83` | `S2C_0x83_DISABLED` | 0 | `disabled` | `fn:sub_0053DC20_SendDisabled83@0x0053DC20` (uncalled) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`); uncalled builder has `0` callers in 1.14d | none (disabled) | [I] |
| `0x84` | `S2C_0x84_DISABLED` | 0 | `disabled` | `fn:sub_0053DCC0_SendDisabled84@0x0053DCC0` (uncalled) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`); uncalled builder has `0` callers in 1.14d | none (disabled) | [I] |
| `0x85` | `S2C_0x85_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x86` | `S2C_0x86_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x87` | `S2C_0x87_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0x88` | `S2C_0x88_DISABLED` | 0 | `disabled` | `fn:sub_0053DD20_SendDisabled88@0x0053DD20` (uncalled) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`); uncalled builder has `0` callers in 1.14d | none (disabled) | [I] |
| `0x89` | `SpecialQuestEvent` | 2 | `immediate` | `fn:sub_0053DFE0_SendSpecialQuest89@0x0053DFE0` | `f0`: `fn:sub_0045EA30_CltPkt89SpecialQuest@0x0045EA30` | `+1 u8 event_id` | Quest special cinematic/weather/sound trigger (`0x0054574F`, `0x0054668F` -> `0x0053DFE0`) | [quests/progression](../quests/progression.md) | [I] |
| `0x8A` | `NpcWantsToInteract` | 6 | `immediate` | `fn:sub_0053DFF0_SendNpcWantsInteract8A@0x0053DFF0` | `f0`: `fn:sub_0045EA40_CltPkt8ANpcWantsInteract@0x0045EA40` | `+1 u8 unit_type`, `+2 u32 unit_guid` | Quest NPC wants-to-interact exclamation update (`0x00544700`, `0x005EE5A6` -> `0x0053DFF0`) | [quests/progression](../quests/progression.md) | [C] |
| `0x8B` | `PlayerPartyStatus` | 6 | `immediate` | `fn:sub_0053DDC0_SendPartyStatus8B@0x0053DDC0` | `f0`: `fn:sub_0045EA60_CltPkt8BPartyStatus@0x0045EA60` | `+1 u32 player_guid`, `+5 u8 party_status` | Party invitation / membership status change (`0x0053DDC0`) | [player/party](../player/party.md) | [I] |
| `0x8C` | `PlayerRelationship` | 11 | `immediate` | `fn:sub_0053DDF0_SendPlayerRelation8C@0x0053DDF0`, `fn:sub_0053DE50_BroadcastRelation8C@0x0053DE50` | `f0`: `fn:sub_0045EA70_CltPkt8CPlayerRelation@0x0045EA70` | `+1 u32 subject_player_guid`, `+5 u32 object_player_guid`, `+9 u16 relation_mask` | Pairwise player relation change (hostility, corpse loot, squelch, party; `0x0053DDF0`, `0x0053DE50`) | [player/party](../player/party.md) | [I] |
| `0x8D` | `AssignPlayerToParty` | 7 | `immediate` | `fn:sub_0053DE90_SendPlayerParty8D@0x0053DE90` (`[I]`), `fn:sub_0053DF00_BroadcastParty8D@0x0053DF00` | `f0`: `fn:sub_0045EA90_CltPkt8DPlayerParty@0x0045EA90` | `+1 u32 player_guid`, `+5 u16 party_id` | Party join / leave assignment (`0x0053DE90`, `0x0053DF00`) | [player/party](../player/party.md) | [C] |
| `0x8E` | `AssignCorpseToPlayer` | 10 | `immediate` | `fn:sub_0053DF50_SendCorpseRelation8E@0x0053DF50`, `fn:sub_0053DFB0_BroadcastCorpseRel8E@0x0053DFB0` | `f0`: `fn:sub_0045EAA0_CltPkt8ECorpseRelation@0x0045EAA0` | `+1 u8 assign_flag`, `+2 u32 player_guid`, `+6 u32 corpse_guid` | Corpse ownership / loot relation update (`0x0053DF50`, `0x0053DFB0`) | [player/party](../player/party.md), [player/creation](../player/creation.md) | [I] |
| `0x8F` | `Pong` | 33 | `immediate` | `fn:sub_0053E020_SendPong8F@0x0053E020` | `f0`: `fn:sub_0045EB00_CltPkt8FPong@0x0045EB00` | `+1 u8[32] zero_echo` | Pong reply from queue-0 `0x6D` ping handler (`0x00538A63`, `0x00538B39` -> `0x0053E020`) | [sim/frame](../sim/frame.md) | [C] |
| `0x90` | `PartyMemberCoords` | 13 | `immediate` | `fn:sub_0053CDF0_ClientSendPartyUnit@0x0053CDF0` | `f0`: `fn:sub_0045E9C0_CltPkt90PartyMemberXY@0x0045E9C0` | `+1 u32 unit_guid`, `+5 u32 x`, `+9 u32 y` | Periodic `ClientSendPartyUnit` (`0x0053CDF0`) automap `(x, y)` for a player member with `UnitEdgeDistance > 50` subtiles (`0x0053CEA4`) | [player/party](../player/party.md), [sim/frame](../sim/frame.md) | [I] |
| `0x91` | `NpcGossipList` | 26 | `immediate` | `fn:sub_0053E060_SendNpcGossipList91@0x0053E060` | `f0`: `fn:sub_0045E580_CltPkt91NpcGossipList@0x0045E580` | `+1 u8 act`, `+2 u8[24] npc_monstats_ids` | Act entry quest NPC gossip roster (`0x00545183` -> `0x0053E060`) | [quests/progression](../quests/progression.md) | [I] |
| `0x92` | `RemoveUnitDisplay` | 6 | `immediate` | `fn:sub_0053B3D0_SendUnitPacket6@0x0053B3D0` | `f0`: `fn:sub_0045E5B0_CltPkt92RemoveTradeObj@0x0045E5B0` | `+1 u8 unit_type`, `+2 u32 unit_guid` | Trade container unit display clear (`0x0053B3D0` with `DL = 0x92`) | [items/trade](../items/trade.md), [items/inventory](../items/inventory.md) | [I] |
| `0x93` | `UnknownPlayerAction93` | 8 | `immediate` | `fn:sub_0053C6F0_SendUnknown93@0x0053C6F0` (uncalled) | `f0`: `fn:sub_0045DD10_CltPkt93Unknown@0x0045DD10` | `+1 u32 player_guid`, `+5 u8 signed_arg`, `+6 u8 arg2`, `+7 u8 arg3` | Never sent in 1.14d (`0` callers/xrefs to `0x0053C6F0`) | none (uncalled in 1.14d) | [I] |
| `0x94` | `BaseSkillLevels` | var | `immediate` | `fn:sub_0053C5D0_SendBaseSkills94@0x0053C5D0` | `f0`: `fn:sub_0045DD60_CltPkt94BaseSkills@0x0045DD60` | `+1 u8 count`, `+2 u32 player_guid`, `+6 u8[...] skills_raw` | Full learned base-skill array dump on join / skill reset (`0x0053C5D0`) | [player/creation](../player/creation.md), [skills/dispatch](../skills/dispatch.md), [save/d2s](../save/d2s.md) | [C] |
| `0x95` | `PlayerLifeManaBits` | 13 | `immediate` | `fn:sub_0053C320_SendLifeMana95@0x0053C320` | `f0`: `fn:sub_0045DB20_CltPkt95LifeMana@0x0045DB20` | `+1 u8[12] packed_bits` | Per-frame player life, mana, stamina and position sync when regen rates are unchanged (`0x0053C320`) | [stats/aggregate](../stats/aggregate.md), [anim/movement](../anim/movement.md), [sim/frame](../sim/frame.md) | [C] |
| `0x96` | `WalkVerifyBits` | 9 | `immediate` | `fn:sub_0053C3F0_SendWalkVerify96@0x0053C3F0` | `f0`: `fn:sub_0045DC50_CltPkt96WalkVerify@0x0045DC50` | `+1 u8[8] packed_bits` | Per-frame player walk/run stamina and position verification when life/mana are unchanged (`0x0053C3F0`) | [anim/movement](../anim/movement.md), [stats/aggregate](../stats/aggregate.md), [sim/frame](../sim/frame.md) | [C] |
| `0x97` | `WeaponSwitch` | 1 | `immediate` | `fn:sub_0053E110_SendWeaponSwitch97@0x0053E110` | `f0`: `fn:sub_0045EAD0_CltPkt97WeaponSwitch@0x0045EAD0` | (none) | Weapon-set swap confirmation during C2S `0x60` `PlayerSwapWeapons` (`0x0053E110`) | [items/inventory](../items/inventory.md), [stats/aggregate](../stats/aggregate.md) | [C] |
| `0x98` | `UpdateEvilUrnValue` | 7 | `immediate` | `fn:sub_0053E0A0_SendEvilUrnState98@0x0053E0A0` | `f0`: `fn:sub_0045DE50_CltPkt98EvilUrnState@0x0045DE50` | `+1 u32 mon_guid`, `+5 u16 value` | Monster `MonsterData+0x40` state word sync (Evil Urn / monster link; `0x0053E0A0`) | [monsters/ai/catalogue](../monsters/ai/catalogue.md) | [I] |
| `0x99` | `SkillTriggeredOnUnit` | 16 | `immediate` | `fn:sub_0053D530_SendSkillCastUnit4C99@0x0053D530` | `f0`: `fn:sub_0045DE80_CltPkt99SkillTrigUnit@0x0045DE80` | `+1 u8 caster_type`, `+2 u32 caster_guid`, `+6 u16 skill_id`, `+8 u8 skill_level`, `+9 u8 target_type`, `+10 u32 target_guid`, `+14 u16 flags` | Item/proc-triggered skill on target unit (`triggered != 0` branch of `0x0053D530`) | [skills/dispatch](../skills/dispatch.md), [combat/delivery](../combat/delivery.md) | [I] |
| `0x9A` | `SkillTriggeredAtXY` | 17 | `immediate` | `fn:sub_0053D4D0_SendSkillCastXY4D9A@0x0053D4D0`, `fn:sub_0053D530_SendSkillCastUnit4C99@0x0053D530` | `f0`: `fn:sub_0045DEC0_CltPkt9ASkillTrigXY@0x0045DEC0` | `+1 u8 caster_type`, `+2 u32 caster_guid`, `+6 u16 skill_id`, `+8 u8[2] zero_8` (unread on client), `+10 u8 skill_level`, `+11 u16 x`, `+13 u16 y`, `+15 u16 flags` | Item/proc-triggered skill at `(x, y)` (`triggered != 0` branch of `0x0053D4D0` / `0x0053D530`) | [skills/dispatch](../skills/dispatch.md), [combat/delivery](../combat/delivery.md) | [I] |
| `0x9B` | `MercDeadInfo` | 7 | `immediate` | `fn:sub_0053E0E0_SendMercDeadInfo9B@0x0053E0E0` | `f0`: `fn:sub_0045EAC0_CltPkt9BMercDeadInfo@0x0045EAC0` | `+1 u16 merc_name_id`, `+3 u32 revive_cost` (client `0x0045EAC0` reads low `u16` at `+3`; `+5..6` unread) | Dead mercenary name ID and resurrection cost sync on join or merc death (`0x0053E0E0`) | [hirelings](../hirelings/README.md), [items/economy](../items/economy.md) | [I] |
| `0x9C` | `WorldItemAction` | var | `immediate` | `fn:sub_0053EAE0_SendWorldItemAction9C@0x0053EAE0` | `f0`: `fn:sub_0045EB10_CltPkt9CWorldItem@0x0045EB10` | `+1 u8 action`, `+2 u8 pkt_len`, `+3 u8 category`, `+4 u32 item_guid`, `+8 u8[...] item_bitstream` | Ground, inventory, belt, stash, cube, or vendor item spawn/move/remove bitstream (`0x0053EAE0`) | [items/inventory](../items/inventory.md), [items/quality](../items/quality.md), [items/affixes](../items/affixes.md), [items/uniques-sets](../items/uniques-sets.md), [items/properties](../items/properties.md), [items/sockets-runewords](../items/sockets-runewords.md), [items/vendors](../items/vendors.md), [save/d2s](../save/d2s.md) | [C] |
| `0x9D` | `OwnedItemAction` | var | `immediate` | `fn:sub_0053CEF0_SendOwnedItemAction9D@0x0053CEF0` | `f0`: `fn:sub_0045EC70_CltPkt9DOwnedItem@0x0045EC70` | `+1 u8 action`, `+2 u8 pkt_len`, `+3 u8 category`, `+4 u32 item_guid`, `+8 u8 owner_unit_type`, `+9 u32 owner_unit_guid`, `+13 u8[...] item_bitstream` | Body-equipped, socketed, mercenary, or trade-slot owned item bitstream (`0x0053CEF0`) | [items/inventory](../items/inventory.md), [items/sockets-runewords](../items/sockets-runewords.md), [items/trade](../items/trade.md), [hirelings](../hirelings/README.md), [save/d2s](../save/d2s.md) | [C] |
| `0x9E` | `MercStatByte` | 7 | `immediate` | `fn:sub_0053BEE0_SendMercStat9EA0@0x0053BEE0` | `f0`: `fn:sub_0045D540_CltPkt9EA2MercStat@0x0045D540` | `+1 u8 stat_id`, `+2 u32 merc_guid`, `+6 u8 value` | Mercenary/pet base stat set when unsigned value `< 256` (`0x0053BEE0`) | [hirelings](../hirelings/README.md), [stats/aggregate](../stats/aggregate.md) | [C] |
| `0x9F` | `MercStatWord` | 8 | `immediate` | `fn:sub_0053BEE0_SendMercStat9EA0@0x0053BEE0` | `f0`: `fn:sub_0045D540_CltPkt9EA2MercStat@0x0045D540` | `+1 u8 stat_id`, `+2 u32 merc_guid`, `+6 u16 value` | Mercenary/pet base stat set when unsigned value `256..65535` (`0x0053BEE0`) | [hirelings](../hirelings/README.md), [stats/aggregate](../stats/aggregate.md) | [C] |
| `0xA0` | `MercStatDword` | 10 | `immediate` | `fn:sub_0053BEE0_SendMercStat9EA0@0x0053BEE0`, `fn:sub_0053BFD0_SendMercStatDeltaA0A2@0x0053BFD0` (`[I]`) | `f0`: `fn:sub_0045D540_CltPkt9EA2MercStat@0x0045D540` | `+1 u8 stat_id`, `+2 u32 merc_guid`, `+6 u32 value` | Mercenary/pet base stat set (`>= 65536` or `< 0`) or large delta fallback (`0x0053BEE0`, `0x0053BFD0`) | [hirelings](../hirelings/README.md), [stats/aggregate](../stats/aggregate.md) | [C] |
| `0xA1` | `MercStatAddByte` | 7 | `immediate` | `fn:sub_0053BFD0_SendMercStatDeltaA0A2@0x0053BFD0` | `f0`: `fn:sub_0045D540_CltPkt9EA2MercStat@0x0045D540` | `+1 u8 stat_id`, `+2 u32 merc_guid`, `+6 u8 delta` | Mercenary/pet base stat positive delta `< 256` (`0x0053BFD0`) | [hirelings](../hirelings/README.md), [stats/aggregate](../stats/aggregate.md) | [C] |
| `0xA2` | `MercStatAddWord` | 8 | `immediate` | `fn:sub_0053BFD0_SendMercStatDeltaA0A2@0x0053BFD0` | `f0`: `fn:sub_0045D540_CltPkt9EA2MercStat@0x0045D540` | `+1 u8 stat_id`, `+2 u32 merc_guid`, `+6 u16 delta` | Mercenary/pet base stat positive delta `256..65535` (`0x0053BFD0`) | [hirelings](../hirelings/README.md), [stats/aggregate](../stats/aggregate.md) | [C] |
| `0xA3` | `AuraStatEffect` | 24 | `immediate` | `fn:sub_0053C0E0_SendAuraSkillA3@0x0053C0E0` | `f0`: `fn:sub_0045D5E0_CltPktA3AuraSkill@0x0045D5E0` | `+1 u8 aura_state_idx`, `+2 i16 skill_id`, `+4 i16 skill_level`, `+6 u8 unit_type`, `+7 u32 unit_guid`, `+11 u8 target_type`, `+12 u32 target_guid`, `+16 u32 target_x`, `+20 u32 target_y` | Aura, curse, or client-side skill visual trigger (`0x0053C0E0`) | [skills/catalogue](../skills/catalogue.md), [stats/states](../stats/states.md) | [C] |
| `0xA4` | `MonsterSpecialKill` | 3 | `immediate` | `fn:sub_0053E1A0_SendMonSpecialKillA4@0x0053E1A0` | `f0`: `fn:sub_0045D760_CltPktA4MonSpecialKill@0x0045D760` | `+1 u16 mon_class_id` | Quest/special monster class kill broadcast (`0x0053E1A0`) | [quests/progression](../quests/progression.md), [monsters/special](../monsters/special.md) | [I] |
| `0xA5` | `StateSkillCharge` | 8 | `immediate` | `fn:sub_0053C190_SendChargeSkillStateA5@0x0053C190` | `f0`: `fn:sub_0045D6A0_CltPktA5ChargeSkillState@0x0045D6A0` | `+1 u8 unit_type`, `+2 u32 unit_guid`, `+6 u16 skill_id` | Progressive charge-up skill visual state on unit (`0x0053C190`) | [skills/catalogue](../skills/catalogue.md), [stats/states](../stats/states.md) | [I] |
| `0xA6` | `RunesTxtPatchDormant` | var | `immediate` | `fn:sub_0053E1C0_SendUnknownA6@0x0053E1C0` (uncalled) | `f0`: `fn:sub_0045EDC0_CltPktA6Unknown@0x0045EDC0` | `+1 u8 must_be_zero`, `+2 u16 pkt_len`, `+4 u16 runes_txt_size`, `+6 u8[...] runes_payload` | Never sent in 1.14d (`0` callers/xrefs to `0x0053E1C0`; dormant `Runes.txt` row patcher `0x00639CC0`) | none (uncalled in 1.14d) | [I] |
| `0xA7` | `DelayedState` | 7 | `immediate` | `fn:sub_0053E260_SendDelayedStateA7@0x0053E260` | `f0`: `fn:sub_0045EDE0_CltPktA7DelayedState@0x0045EDE0` | `+1 u8 unit_type`, `+2 u32 unit_guid`, `+6 u8 state_id` | Single state bit set without stat list (e.g. `SKILLS_SetDelayState`; `0x0053E260`) | [stats/states](../stats/states.md), [skills/dispatch](../skills/dispatch.md) | [C] |
| `0xA8` | `SetState` | var | `immediate` | `fn:sub_005712A0_BuildSetStateA8@0x005712A0`, `fn:sub_0053E8D0_SendStatePacketRaw@0x0053E8D0` | `f0`: `fn:sub_0045EE20_CltPktA8SetState@0x0045EE20` | `+1 u8 unit_type`, `+2 u32 unit_guid`, `+6 u8 pkt_len`, `+7 u8 state_id`, `+8 u8[...] stat_bitstream` | Active state + bit-packed state `StatList` delta on unit (`0x005712A0` -> `0x0053E8D0`) | [stats/states](../stats/states.md), [stats/aggregate](../stats/aggregate.md) | [C] |
| `0xA9` | `EndState` | 7 | `immediate` | `fn:sub_0053E290_SendEndStateA9@0x0053E290` | `f0`: `fn:sub_0045EF60_CltPktA9EndState@0x0045EF60` | `+1 u8 unit_type`, `+2 u32 unit_guid`, `+6 u8 state_id` | Active state clear on unit (`0x0053E290`) | [stats/states](../stats/states.md) | [C] |
| `0xAA` | `AddUnitStates` | var | `immediate` | `fn:sub_00570E30_BuildStateListAA@0x00570E30`, `fn:sub_0053E8D0_SendStatePacketRaw@0x0053E8D0` | `f0`: `fn:sub_0045EFA0_CltPktAAStateList@0x0045EFA0` | `+1 u8 unit_type`, `+2 u32 unit_guid`, `+6 u8 pkt_len`, `+7 u8[...] state_bitstream` | Full unit active-state bitmap + state `StatList` bitstream on near-room sync (`0x00570E30` -> `0x0053E8D0`) | [stats/states](../stats/states.md), [stats/aggregate](../stats/aggregate.md), [drlg/lifecycle](../drlg/lifecycle.md) | [C] |
| `0xAB` | `NpcHeal` | 7 | `immediate` | `fn:sub_0053C150_SendNpcHealAB@0x0053C150` | `f0`: `fn:sub_0045F120_CltPktABNpcHeal@0x0045F120` | `+1 u8 unit_type`, `+2 u32 unit_guid`, `+6 u8 life_pct_128` | NPC / town healer unit life refill (`0x0053C150`) | [monsters/stats](../monsters/stats.md), [items/vendors](../items/vendors.md) | [C] |
| `0xAC` | `AssignMonster` | var | `immediate` | `fn:sub_0053E2E0_MonUnitPacketBuild@0x0053E2E0` | `f0`: `fn:sub_0045F190_ClientMonAssign@0x0045F190` | `+1 u32 mon_guid`, `+5 u16 mon_class_id`, `+7 u16 x`, `+9 u16 y`, `+11 u8 life_pct_128`, `+12 u8 pkt_len`, `+13 u8[...] mon_bitstream` | Room unit sync / monster spawn in near rooms (`0x0053E2E0`; client name-seed low-byte roll `[C]` `run:2026-10-14-mon-special`, `run:2026-10-15-mon-stats`) | [monsters/spawn](../monsters/spawn.md), [monsters/special](../monsters/special.md), [monsters/stats](../monsters/stats.md), [drlg/lifecycle](../drlg/lifecycle.md) | [C] |
| `0xAD` | `S2C_0xAD_DISABLED` | 0 | `disabled` | none (`0` builders) | `f0`: `fn:sub_0045C900_CltPktNoop@0x0045C900` | — (rejected by `data:g_CltPacketSizes@0x00730AE8`) | Disabled (`g_CltPacketSizes == 0`) | none (disabled) | [I] |
| `0xAE` | `WardenRequest` | var | `immediate` | `fn:sub_0053E840_SendWardenAE@0x0053E840` (uncalled) | `f0`: `fn:sub_0045F5F0_CltPktAEWardenGate@0x0045F5F0` | `+1 u16 payload_len`, `+3 u8[...] payload` (unread on client) | Never sent in 1.14d (`0` callers/xrefs to `0x0053E840`; out-of-scope Warden gate `0x0045F5F0`, ADR-0026) | none (Warden out of scope, ADR-0026) | [I] |

### E. Bit-packed and variable-length wire codecs

All bit-packed S2C payloads (`0x18`, `0x3E`, `0x95`, `0x96`, `0x9C`, `0x9D`, `0xA8`, `0xAA`, `0xAC`) use the engine's
little-endian LSB-first bit writer `fn:BITBUF_Write@0x00410EB0` and unsigned bit reader
`fn:BITBUF_ReadUnsigned@0x00411020`: bit `0` of a field comes from bit `(bitPos mod 8)` of byte `(bitPos ÷ 8)`, advancing
`bitPos` by `nBits`, with unused high bits of the final byte zeroed. [C] (fn:BITBUF_Write@0x00410EB0, fn:BITBUF_ReadUnsigned@0x00411020, run:2026-12-20-netmsg)

#### E1. `BitWriteVarU32` and `S2C 0x3E` (`UpdateItemStat`) 34-byte queue write

```mermaid
flowchart LR
  h["u8 op = 0x3E<br/>u8 pkt_len = bitBytes + 2 (7..16)"] --> b["5 LSB-first bitfields at +2 (28..112 bits):<br/>1. item_guid (VarU32: 1+8 / 2+16 / 2+32)<br/>2. flag (1b)   3. stat_id (9b)<br/>4. value (VarU32)   5. stat_param (1+8 / 1+16)"]
  b --> pad["Zero tail bytes +pkt_len .. +33<br/>ClientQueuePacket(34 B fixed) -> (34 - pkt_len) x 0x00 no-op pkts"]
```

```
E1. BitReadVarU32(br) → u32:                                              [C] writer & reader match + 3 live 0x3E pkts (fn:sub_0053B0E0_BitWriteVarU32@0x0053B0E0, fn:sub_0045E130_CltPkt3EItemStat@0x0045E130, run:2026-12-20-netmsg)
      if br.ReadUnsigned(1) = 0: return br.ReadUnsigned(8)                ; prefix 0 -> 8-bit unsigned (9 bits)
      if br.ReadUnsigned(1) = 0: return br.ReadUnsigned(16)               ; prefix 0b01 (read LSB-first: 1 then 0) -> 16-bit (18 bits)
      return br.ReadUnsigned(32)                                          ; prefix 0b11 (1 then 1) -> 32-bit (34 bits)

E2. SendItemStat3E / CltPkt3EItemStat:                                    [C] 5-field codec, pkt[1] = 7..16 & 34 B write -> 34 - pkt[1] trailing 0x00 pkts (fn:sub_0053D130_SendItemStat3E@0x0053D130, 0x0053D1F5, run:2026-12-20-netmsg)
      buf[0 ..< 34] ← 0                                                   ; 0x22-byte zeroed stack buffer
      bw ← LsbBitWriter(buf + 2)
  1   BitWriteVarU32(bw, itemGuid)
  2   bw.Write(flagBit, 1)
  3   bw.Write(statId, 9)
  4   BitWriteVarU32(bw, value)
  5   if statParam < 256: bw.Write(0, 1);  bw.Write(statParam, 8)         ; 9 bits
      else:               bw.Write(1, 1);  bw.Write(statParam, 16)        ; 17 bits
      bitBytes: u8 ← (u8) ((bw.bitPos + 7) ÷ 8)                           ; 28..110 bits -> 4..14 B (with header: 7..16 B)
      buf[0] ← 0x3E;  buf[1] ← bitBytes + 2
      ClientQueuePacket(client, buf, len: 34)                             ; ALWAYS pushes 34 B (0x0053D1F5)!
```

- E2. [C] Because `CltPacketGetSize` (`0x0052B9FF`) frames `buf[1]` (`7..16`) bytes for `0x3E` and `g_CltPacketSizes[0x00] == 1`,
  the remaining `34 − buf[1]` (`18..27`) zero bytes in the batch node frame as `34 − buf[1]` individual 1-byte `0x00`
  packets (`CltPktNoop`), verified across `3` 7-byte `0x3E` calls + `81` (`3 × 27`) trailing `0x00` packets in
  `run:2026-12-20-netmsg`. Non-quantity `flagBit` add-vs-set and `statParam > 0` branches for `buf[1] > 7` remain `[I]`.
  (fn:sub_0053D130_SendItemStat3E@0x0053D130, fn:sub_0045E130_CltPkt3EItemStat@0x0045E130)

#### E2. Player life, mana, stamina and walk-verify bitstreams (`S2C 0x18`, `0x95`, `0x96`)

```mermaid
packet-beta
  0-7: "op = 0x18 (8b)"
  8-22: "hp >> 8 (15b)"
  23-37: "mp >> 8 (15b)"
  38-52: "stamina >> 8 (15b)"
  53-59: "hp_regen (7b)"
  60-66: "mp_regen (7b)"
  67-82: "x (16b)"
  83-98: "y (16b)"
  99-106: "vx_raw (8b)"
  107-114: "vy_raw (8b)"
  115-119: "pad = 0 (5b)"
```

```
E3. DecodeVel8(v: u8) → i32:                                              [I] asymmetric 0x80 sign boundary (0x0045DA2A, 0x0045DB7C, 0x0045DC82)
      if v > 0x80: return (i32) v − 0x100                                 ; 0x81..0xFF -> -127..-1
      return (i32) v                                                      ; 0x00..0x80 -> 0..+128 (0x80 stays +128!)

E4. Unpack 0x18 (15 B = 120 bits), 0x95 (13 B = 104 bits), 0x96 (9 B = 72 bits):   [C] bit widths & live decode across 2 + 75 + 13 = 90 pkts (run:2026-12-20-netmsg); [I] Q8 stat writes & DecodeVel8 (fn:sub_0045D900_UnpackPkt18Bits@0x0045D900, fn:sub_0045DA90_UnpackPkt95Bits@0x0045DA90, fn:sub_0045DBE0_UnpackPkt96Bits@0x0045DBE0)
      br ← LsbBitReader(pkt)
      op: u8 ← (u8) br.ReadUnsigned(8)
      if op ∈ {0x18, 0x95}:
        hp: u32 ← br.ReadUnsigned(15) << 8                                ; stat 6 (Q8 fixed-point, 0..32767 whole points)
        mp: u32 ← br.ReadUnsigned(15) << 8                                ; stat 8
      stam: u32 ← br.ReadUnsigned(15) << 8                                ; stat 10
      if op = 0x18:
        hpRegen: u32 ← br.ReadUnsigned(7)                                 ; stat 74 (0x4A)
        mpRegen: u32 ← br.ReadUnsigned(7)                                 ; stat 26 (0x1A)
      x: u16 ← (u16) br.ReadUnsigned(16)
      y: u16 ← (u16) br.ReadUnsigned(16)
      vx: i32 ← DecodeVel8((u8) br.ReadUnsigned(8))
      vy: i32 ← DecodeVel8((u8) br.ReadUnsigned(8))
      ; trailing zero pad bits: 5 bits (0x18), 3 bits (0x95), 1 bit (0x96)
```

#### E3. Variable-length S2C payloads (`0x16`, `0x26`, `0x5B`, `0x94`, `0x9C`, `0x9D`, `0xA6`, `0xA8`, `0xAA`, `0xAC`, `0xAE`)

- **`0x16` (`MultipleUnitCoords`, `22..508` B).** [I] `fn:sub_0053E130_SendUnitsCoords16@0x0053E130` packs `count ∈ 1..55`
  9-byte `{+0 u8 unit_type, +1 u32 unit_guid, +5 u16 x, +7 u16 y}` entries at `+4 ..< 4 + 9 × count`, writes `+3 u8 count`,
  and computes `+1 u16 pkt_len = 9 × count + 13` (`lea eax, [ebx+ebx*8+0xd]` at `0x0053E148`), appending **`9` trailing
  zero pad bytes** at `+4 + 9 × count ..< pkt_len` inside the frame (`CltPacketGetSize` reads `u16(pkt+1)` at `0x0052B97D`;
  `fn:sub_0045D2E0_CltPkt16UnitsCoords@0x0045D2E0` iterates `count` entries and ignores the `9` pad bytes).
- **`0x26` (`ChatMessage`, `>= 12` B).** [C] Fixed 10-byte header (`+1 u8 chat_kind`, `+2 u8 lang_id`, `+3 u8 unit_type`,
  `+4 u32 unit_guid`, `+8 u8 color`, `+9 u8 sub_type`) followed at `+10` by NUL-terminated `sender_name` (`L0 + 1` B) and
  NUL-terminated `message` (`L1 + 1` B), total `12 + L0 + L1` B with no `extra_len` byte (`2` packets of `23` and `37` B
  in `run:2026-12-20-netmsg`). (fn:sub_0053C750_SendChatMsg26@0x0053C750, fn:sub_0045DFC0_CltPkt26ChatMsg@0x0045DFC0)
- **`0x5B` (`PlayerInGame`, `>= 36` B).** [C] `+1 u16 pkt_len`, `+3 u32 player_guid`, `+7 u8 char_class`, `+8 u8[16] char_name`
  (fixed 16 B NUL-padded), `+24 u16 char_level`, `+26 u16 party_id`, `+28 u16 unused_28`, `+30 u16 unused_30`, `+32 u16 guild_flags`,
  followed at `+34` by NUL-terminated `guild_tag` (`<= 3` chars + NUL) and `guild_name` (`<= 27` chars + NUL) copied from
  `client+0x45E..+0x464` (`0x00539110`, `0x00532948`; both `""` in stock single-player/TCP games, giving `36` B across `3`
  packets in `run:2026-12-20-netmsg`; non-empty guild strings `[I]`). (fn:sub_0053C940_SendPlayerInGame5B@0x0053C940, fn:sub_0045E4E0_CltPkt5BPlayerInGame@0x0045E4E0)
- **`0x94` (`BaseSkillLevels`, `6 + 3 × count` B).** [C] `+1 u8 count`, `+2 u32 player_guid`, followed at `+6` by `count`
  3-byte `{+0 u16 skill_id, +2 u8 base_level}` records (`3` packets of `72` B = `22` skills in `run:2026-12-20-netmsg`).
  (fn:sub_0053C5D0_SendBaseSkills94@0x0053C5D0, fn:sub_0045DD60_CltPkt94BaseSkills@0x0045DD60)
- **`0x9C` (`WorldItemAction`, `>= 8` B) and `0x9D` (`OwnedItemAction`, `>= 13` B).** [C] Both store total byte length in
  `+2 u8 pkt_len` (`<= 252` / `255` B): `0x9C` carries `+1 u8 action, +2 u8 pkt_len, +3 u8 category, +4 u32 item_guid`
  and `+8 u8[pkt_len - 8]` item bitstream (`244` packets of `20..40` B in `run:2026-12-20-netmsg`); `0x9D` adds
  `+8 u8 owner_unit_type, +9 u32 owner_unit_guid` before `+13 u8[pkt_len - 13]` item bitstream (`74` packets of `25..54` B
  in `run:2026-12-20-netmsg`). The trailing LSB-first item bitstream is produced by `ITEMS_Serialize` using the common and
  extended item bit layout specified in [save/d2s § I](../save/d2s.md#i-one-item). (fn:sub_0053EAE0_SendWorldItemAction9C@0x0053EAE0, fn:sub_0053CEF0_SendOwnedItemAction9D@0x0053CEF0, fn:sub_0045EB10_CltPkt9CWorldItem@0x0045EB10, fn:sub_0045EC70_CltPkt9DOwnedItem@0x0045EC70)
- **`0xA8` (`SetState`, `>= 8` B) and `0xAA` (`AddUnitStates`, `>= 7` B).** [C] Both store total byte length in
  `+6 u8 pkt_len` after `+1 u8 unit_type, +2 u32 unit_guid` (`17` `0xA8` packets of `10..17` B and `67` `0xAA` packets of
  `10..12` B in `run:2026-12-20-netmsg`). `0xA8` writes `+7 u8 state_id` followed at `+8` by an LSB-first stat list where
  each entry packs a `9`-bit `stat_id`, optional `Send Param Bits` parameter, and `Send Bits` value from
  `tbl:ItemStatCost.txt`, terminated by `9`-bit sentinel `0x1FF` (`511`); `0xAA` packs the unit's active-state bitmap and
  per-state `0x1FF`-terminated stat lists starting at `+7` (`[I]` on unexercised multi-word state bitmaps and signed/param
  stat rows). (fn:sub_005712A0_BuildSetStateA8@0x005712A0, fn:sub_00570E30_BuildStateListAA@0x00570E30, fn:sub_0053E8D0_SendStatePacketRaw@0x0053E8D0, fn:sub_0045EE20_CltPktA8SetState@0x0045EE20, fn:sub_0045EFA0_CltPktAAStateList@0x0045EFA0)
- **`0xAC` (`AssignMonster`, `>= 13` B).** [C] `fn:sub_0053E2E0_MonUnitPacketBuild@0x0053E2E0` writes a 13-byte header
  (`+1 u32 mon_guid, +5 u16 mon_class_id, +7 u16 x, +9 u16 y, +11 u8 life_pct_128, +12 u8 pkt_len`) followed at `+13` by
  an LSB-first bitstream unpacked by `fn:sub_0045F190_ClientMonAssign@0x0045F190` (`64` packets of `14..25` B in
  `run:2026-12-20-netmsg`): `4`-bit monster mode, optional `tbl:MonStats2.txt` component indices, and (when the monster has
  special flags/mods or `Unit+0xC4` bit `9`) `1` bit each for boss flags `0x04`, `0x08`, `0x02`, `0x10`, `0x40`, a `16`-bit
  superunique ID when `0x02` is set, the `tbl:MonUMod.txt` IDs as bytes terminated by `0x00`, and the `16`-bit `nameSeed`
  — of which `ClientMonAssign` keeps only the **low 8 bits** (`movzx cx, al` at `0x0045F387`, seeding client unique names
  from `Init(nameSeed & 0xFF)`, `[C]` `run:2026-10-14-mon-special`, `run:2026-10-15-mon-stats`; unexercised flag/component
  branches `[I]`, [monsters/special § I](../monsters/special.md#i-names)).
- **`0xA6` (`RunesTxtPatch`, uncalled) and `0xAE` (`WardenRequest`, uncalled).** [I] `0xA6` frames `u16_le(pkt + 2)` bytes
  (`0` server callers; `0x0045EDC0 -> 0x00639CC0` patches `tbl:Runes.txt`); `0xAE` frames `(u16_le(pkt + 1) <= 509 ? u16_le(pkt + 1) : 0) + 3`
  bytes (`0` server callers in `Game.exe`; Warden internals out of scope per [ADR-0026](../../adrs/0026-scope-in-game-message-layer.md)).
  (fn:sub_0053E1C0_SendUnknownA6@0x0053E1C0, fn:sub_0053E840_SendWardenAE@0x0053E840)

#### E4. Word-swapped and bit-packed integer fields (`C2S 0x32`, `0x3A`, `0x3C`, `0x4F`, `0x51` and `S2C 0x7B`)

```
E5. UnpackPkt4F(pkt: u8[7]) → (buttonId: u16, param: u32):                [C] 7 B header & buttonId (run:2026-10-27-sweep-cube, run:2026-12-20-netmsg); [I] big-word swap on non-zero param (fn:sub_0054C7C0_Pkt4FButton@0x0054C7C0, 0x0054C7D6, 0x0054C7E9)
      buttonId ← u16_le(pkt + 1)
      paramHi: u32 ← (u32) u16_le(pkt + 3)
      paramLo: u32 ← (u32) u16_le(pkt + 5)
      param ← (paramHi << 16) | paramLo                                   ; big-word order, NOT u32_le(pkt + 3)!
```

- E5a. [I] **Skill-hand bit masks across `C2S 0x3C`, `C2S 0x51` and `S2C 0x7B`.** `C2S 0x3C` packs `u32 skill_and_hand`
  at `+1` (`bit 31` `is_left`, `bits 30..0` `skill_id`); `C2S 0x51` packs `u16 skill_and_hand` at `+1` (`bit 15` `is_left`,
  `bits 14..0` `skill_id`, `0x7FFF` = unbound); and `S2C 0x7B` packs `u16 skill_and_hand` at `+2` (`bit 15` `is_left`,
  `bits 11..0` `skill_id` masked with `0x0FFF`, `0x0FFF` = unbound). `C2S 0x32` packs `+9 u32 tab_and_flags` (`bit 31`
  `fill_stack`, `bits 30..16` `tab`, `bits 15..0` `buy_mode`), and `C2S 0x3A` encodes `spend_count = pkt[2] + 1` (`1..100`).
  (fn:sub_0054BE70_Pkt3CSelectSkill@0x0054BE70, fn:sub_0054C870_Pkt51BindHotkey@0x0054C870, fn:sub_0045E8D0_CltPkt7BAssignHotkey@0x0045E8D0, fn:sub_0054BAC0_Pkt32NpcBuy@0x0054BAC0, fn:sub_0054BD10_Pkt3ASpendStat@0x0054BD10)

## Outputs

- **C2S (`SrvDrainMessages` → `SrvPacketDispatch`):** between server ticks, each valid queue-1 packet stamps
  `client+0x3D8 = GetTickCount()` and invokes `g_SrvPacketTable[op].handler(game, player, pkt, len)`, mutating server
  simulation state in place before tick `N + 1` runs ([sim/frame § C4](../sim/frame.md#c-the-message-drain)) and discarding
  the handler's `0..3` return value (`178/178` packets decoded with `0` unaccounted bytes and `rc = 0` in
  `run:2026-12-20-netmsg`). [C] (fn:sub_0053F3D0_SrvProcessClientMessage@0x0053F3D0, fn:sub_0054D750_SrvPacketDispatch@0x0054D750, run:2026-12-20-netmsg)
- **S2C (`ClientQueuePacket` → `ClientFlushPackets` → `CltPacketDispatch` / `CltDeferredUnitDispatch`):** contiguous
  `<= 512`-byte batch payloads delivered to `CltLoopbackFrame` (or Huffman socket send + `CltStreamFrame`), framed with
  `0` unread bytes into `g_CltGameQueueHead`, and executed in Stage 1 (`f0(pkt)`) and Stage 2 (`f2(unit, slot)`,
  `26`-byte slot stride) (`2,482` queue writes -> `2,563` packets / `34,519` B, `2,562` `CPD` and `469/469` `CDU`
  dispatches in `run:2026-12-20-netmsg`). [C] (fn:sub_0053B280_ClientQueuePacket@0x0053B280, fn:sub_0045F7B0_CltPacketDispatch@0x0045F7B0, fn:sub_0045FA40_CltDeferredUnitDispatch@0x0045FA40, run:2026-12-20-netmsg)

## Worked examples

All four vectors below are recorded packets from `run:2026-12-20-netmsg` ([net/experiments](../../findings/net/experiments.md#run2026-12-20-netmsg),
verified by `tools/netmsg.py check-log`).

### Example 1: `S2C 0x3E` (`UpdateItemStat`) 34-byte write → 7-byte packet + 27 `0x00` packets

`6101-town_inv.log`, frame `914`, `S2C 474` (after `C2S 0x29` `ScrollToTome` raised Tome of Identify GUID `10` quantity to `11`):
`SendItemStat3E` (`0x0053D205`) passed `34` bytes `3e 07 14 1a b1 00 00` + `27 × 00` to `ClientQueuePacket`. [C] (fn:sub_0053D130_SendItemStat3E@0x0053D130, fn:sub_0045E130_CltPkt3EItemStat@0x0045E130, run:2026-12-20-netmsg)

| Bit range (at `+2`) | Raw bits (LSB-first) | Field | Decoded value |
|---|---|---|---|
| `0` | `0` | `item_guid` width prefix | `0` → 8-bit `item_guid` |
| `1..8` | `00001010` (`0x0A`) | `item_guid` | `10` |
| `9` | `1` | `flag_bit` | `1` |
| `10..18` | `001000110` (`0x046`) | `stat_id` (9b) | `70` (`quantity`) |
| `19` | `0` | `value` width prefix | `0` → 8-bit `value` |
| `20..27` | `00001011` (`0x0B`) | `value` | `11` |
| `28` | `0` | `stat_param` width prefix | `0` → 8-bit `stat_param` |
| `29..36` | `00000000` (`0x00`) | `stat_param` | `0` |
| `37..39` | `000` | byte-align pad | `0` (`5` bitstream B + `2` header B = `pkt[1] = 7` B) |

`CltLoopbackFrame` and `CltPacketDispatch` framed bytes `0..6` as one 7-byte `0x3E` packet and bytes `7..33` as **`27`
consecutive 1-byte `0x00` (`CltPktNoop`) packets** (`28` `CPD` dispatches from `1` `ClientQueuePacket` call, `0` unread bytes). [C] (run:2026-12-20-netmsg)

### Example 2: `S2C 0x95` (`PlayerLifeManaBits`) 104-bit unpack and signed velocity decode

`6103-combat_exit.log`, frame `14`, `S2C 224`: `95 a0 0f fe 85 33 01 77 62 76 02 77 16` (`13` bytes = `104` bits). [C] (fn:sub_0053C320_SendLifeMana95@0x0053C320, fn:sub_0045DB20_CltPkt95LifeMana@0x0045DB20, run:2026-12-20-netmsg)

| Bit range | Width | Raw unsigned | Decoded effect |
|---|---:|---:|---|
| `0..7` | `8` | `0x95` | opcode `PlayerLifeManaBits` |
| `8..22` | `15` | `4000` (`0x0FA0`) | `hp_q8 = 4000 << 8 = 1,024,000` (stat `6`) |
| `23..37` | `15` | `3068` (`0x0BFC`) | `mp_q8 = 3068 << 8 = 785,408` (stat `8`) |
| `38..52` | `15` | `1230` (`0x04CE`) | `stamina_q8 = 1230 << 8 = 314,880` (stat `10`) |
| `53..68` | `16` | `5048` (`0x13B8`) | subtile `x = 5048` |
| `69..84` | `16` | `5043` (`0x13B3`) | subtile `y = 5043` |
| `85..92` | `8` | `184` (`0xB8 > 0x80`) | `vx = 184 − 256 = −72` |
| `93..100` | `8` | `179` (`0xB3 > 0x80`) | `vy = 179 − 256 = −77` |
| `101..103` | `3` | `0` | zero pad bits |

### Example 3: `S2C 0x0C` (`NpcGetHit`) Stage-1 enqueue → Stage-2 `CDU` per-unit dispatch

`6103-combat_exit.log`, frame `406`, `S2C 520` → `CPD 520` → `CDU 110`: `0c 01 01 00 00 00 13 2d 7e` (`9` bytes).
In Stage 1 (`CltPacketDispatch`), `row.f2 != NULL` (`op = 0x0C` outside `0x67..0x6D`) extracted `unit_type = pkt[1] = 1`
(monster) and `unit_guid = u32_le(pkt+2) = 1`, pushed the `9`-byte frame into monster `1`'s `26`-byte-stride slot (`[0x007A5230] = 26`),
and ran `row.f0 = CltPktNoop`. In Stage 2 (`CltDeferredUnitDispatch`, `CDU 110`), `CltPkt0CNpcHit` unpacked `+6 u8 anim_mode = 0x13` (`19`),
`+7 u8 hit_class = 0x2D` (`45`), and `+8 u8 life_and_flag = 0x7E` (`flag = 0`, `life_pct_128 = 126` out of `128`). [C] (fn:sub_0053B430_SendNpcHit0C@0x0053B430, fn:sub_0045CC70_CltPkt0CNpcHit@0x0045CC70, fn:sub_0045FA40_CltDeferredUnitDispatch@0x0045FA40, run:2026-12-20-netmsg)

### Example 4: `C2S 0x15` (`ChatMessage`) two-string + `extra_len` sizing

`6101-town_inv.log`, frame `346`, `CSZ 10` → `C2S 5`: `15 01 00 68 69 00 00 00` (`8` bytes).
`SrvPacketGetSize` found `g_SrvPacketSizes[0x15] == -1`, scanned `L0 = SStrLen("hi") = 2` at `+3..5`, scanned
`L1 = SStrLen("") = 0` at `+6`, sign-extended `extra = (i8) pkt[7] = 0`, and returned `total = 2 + 0 + 6 + 0 = 8` B;
mode-exempt `Pkt15ChatMessage` ignored `pkt[1] = 0x01`, read `style = 0`, broadcast `S2C 0x26` (`23` B, `sender = "NetMsgSor"`,
`message = "hi"`), and returned `rc = 0`. [C] (fn:sub_0052BC20_SrvPacketGetSize@0x0052BC20, fn:sub_0054A5D0_Pkt15ChatMessage@0x0054A5D0, run:2026-12-20-netmsg)

## Reimplementation notes

- **`S2C 0x3E` (`UpdateItemStat`) is variable-length (`pkt[1]` = `7..16` B) yet always pushes `34` bytes to `ClientQueuePacket`, emitting `34 − pkt[1]` trailing `0x00` 1-byte no-op packets.** Do not frame `0x3E` as a fixed 34-byte packet (a remote server or tool emitting only `pkt[1]` bytes would otherwise consume the next `34 − pkt[1]` stream bytes), and do not strip the `34`-byte server write if matching stock loopback batch boundaries (`3` 7-byte `0x3E` calls + `81` trailing `0x00` packets in `run:2026-12-20-netmsg`). [C] (fn:sub_0053D130_SendItemStat3E@0x0053D130, 0x0053D1F5, fn:sub_0052B920_CltPacketGetSize@0x0052B920, 0x0052B9FF, run:2026-12-20-netmsg)
- **`S2C 0x16` (`MultipleUnitCoords`) writes `u16(pkt+1) = 9 × count + 13`, embedding `9` trailing zero pad bytes inside every frame.** `CltPacketGetSize` (`0x0052B97D`) advances by `u16(pkt+1)` (`22..508` B), not `4 + 9 × count`, so omitting the `+9` bias desynchronizes the S2C stream by `9` bytes whenever `"PlayerPos"` (`g_SrvSendPlayerPosFlag`) is non-zero. [I] (fn:sub_0053E130_SendUnitsCoords16@0x0053E130, 0x0053E148, fn:sub_0052B920_CltPacketGetSize@0x0052B920, 0x0052B97D, fn:sub_0045D2E0_CltPkt16UnitsCoords@0x0045D2E0)
- **`S2C 0x18`, `0x95` and `0x96` decode 8-bit `vx`/`vy` with `v > 0x80 ? v − 0x100 : v`, so `0x80` is `+128`, not `−128`.** Casting `vx_raw` or `vy_raw` to two's-complement `i8` flips the sign at `0x80`. [I] (fn:sub_0045D9B0_CltPkt18LifeManaStam@0x0045D9B0, 0x0045DA2A, fn:sub_0045DB20_CltPkt95LifeMana@0x0045DB20, 0x0045DB7C, fn:sub_0045DC50_CltPkt96WalkVerify@0x0045DC50, 0x0045DC82)
- **`C2S 0x4F` (`InteractButton`) word-swaps its 32-bit parameter: `param = ((u32) u16(pkt+3) << 16) | (u32) u16(pkt+5)`.** Reading `+3` as a standard little-endian `u32` (or community `(u32, u16)` layout) swaps the high and low 16-bit words of trade gold offers (`button_id = 8`) and stash gold transfers (`0x13`/`0x14`) whenever `param >= 65536` or `param != 0`. [I] (fn:sub_0054C7C0_Pkt4FButton@0x0054C7C0, 0x0054C7D6, 0x0054C7E9)
- **`C2S 0x14` and `0x15` sign-extend `extra_len` in `SrvPacketGetSize` and reject `0xFF` bytes in `message`.** `SrvPacketGetSize` (`0x0052BCC5`) adds `(i8) buf[5 + L0 + L1]` to `L0 + L1 + 6` (wrapping negative totals through `(u16) outSize > 516` into `SrvPacketFrame`'s disconnect return `4`), and `SrvPkt14OverheadChat` (`0x0054A323`) and `Pkt15ChatMessage` drop any message containing `0xFF` (`rc = 2`), so pre-1.10 `0xFF 0x63` overhead chat color escapes fail in 1.14d. [I] (fn:sub_0052BC20_SrvPacketGetSize@0x0052BC20, 0x0052BCC5, fn:sub_0052B100_SrvPacketFrame@0x0052B100, fn:sub_0054A290_SrvPkt14OverheadChat@0x0054A290, 0x0054A323, fn:sub_0054A5D0_Pkt15ChatMessage@0x0054A5D0)
- **`SrvPacketFrame` admits `516`-byte C2S frames, whereas `SrvDrainMessages` copies at most `508` payload bytes.** `NetQueuePop` (`0x0052D049`) writes into a `512`-byte stack buffer (`4`-byte `client_id` + `508` payload bytes) while passing the unclipped `[node+0x5B4]` length to `SrvProcessClientMessage`, truncating bytes `508..515` of an overlong `509..516`-byte `0x15` or `512`-byte `0x66` packet. [I] (fn:sub_0052B100_SrvPacketFrame@0x0052B100, 0x0052B15D, fn:sub_0052CFE0_SrvDrainMessages@0x0052CFE0, 0x0052D049, fn:sub_006BEAD0_NetQueuePop@0x006BEAD0)
- **`C2S 0x35` (`NpcRepair`) carries the repair-all flag in bit 31 (`0x80000000`) of `+13 u32 repair_flags`, not in `+9`.** `NpcRepair` branches on `repair_flags & 0x80000000` (`0` single item vs `0x80000000` repair-all; `35 16000000 00000000 0000 0000 00000080` captured live in `run:2026-12-20-netmsg`), contradicting community schemas that mark `+13` unused. [C] (fn:sub_0054BB60_Pkt35NpcRepair@0x0054BB60, fn:sub_00578050_NpcRepair@0x00578050, 0x005780EF, run:2026-10-17-economy, run:2026-10-19-economy2, run:2026-12-20-netmsg)
- **`C2S 0x35` (`NpcRepair`) reads `+9` as `u16 tab` (ignoring `+11..12`), not as a `bRepairOne` boolean.** `Pkt35NpcRepair` (`0x0054BB76`) zero-extends the 16-bit store tab word at `+9` and forwards it to `NpcRepair`. [I] (fn:sub_0054BB60_Pkt35NpcRepair@0x0054BB60, 0x0054BB76, fn:sub_00578050_NpcRepair@0x00578050)
- **`C2S 0x4C` (`TransmogrifyItem`) targets a type-`4` item (`UNIT_ITEM` or `0xFFFFFFFF` cancel) for dormant `Misc.txt:Transmogrify`, not an object or quest reward.** Charsi imbue, Larzuk socket, and Anya personalize all enter through `C2S 0x38` (`NPC_MenuAction` action `0`), not `0x4C`. [I] (fn:sub_0054C760_Pkt4CTransmogrifyItem@0x0054C760, 0x0054C782, 0x00563FE0, tbl:Misc.txt:Transmogrify, fn:NPC_MenuAction@0x00579D60)
- **`C2S 0x58` (`QuestLogSeen`) sets quest bit `12` ("seen in the log"), not bit `0` ("completed").** Across `53` logged packets in `run:2026-10-17-quests` and `3` in `run:2026-12-20-netmsg`, `Pkt58QuestSeen` sets bit `12` of `quest_id`; treating `0x58` as a quest-completion message grants quests when the quest log is opened. [C] (fn:sub_0054C9C0_Pkt58QuestSeen@0x0054C9C0, 0x0054C9EB, run:2026-10-17-quests, run:2026-12-20-netmsg)
- **`C2S 0x64` and `S2C 0xAD` are disabled (`size == 0`) in 1.14d, and `S2C 0x8F` (`Pong`) zeroes all `32` payload bytes.** Unlike pre-1.14d tables listing a 9-byte `0x64`/`0xAD` packet and tick/Warden pong fields in `0x8F`, 1.14d rejects `0x64` and `0xAD` at the sizer and zeroes `0x8F +1..32` (`rep stosd` at `0x0053E026`, `53` all-zero pongs in `run:2026-12-20-netmsg`). [C] (data:g_SrvPacketSizes@0x00730DC0, data:g_SrvPacketTable@0x006E0D18, data:g_CltPacketSizes@0x00730AE8, fn:sub_0053E020_SendPong8F@0x0053E020, 0x0053E026, run:2026-12-20-netmsg)
- **`S2C 0x1C` (`SetExpDword`) carries and sets the full `u32` experience (stat `13`) via `STATS_SetUnitStat`, whereas `0x1A` (`u8`) and `0x1B` (`u16`) add positive deltas.** Both `SendExpGain1A1C` (`3` initial-sync packets in `run:2026-12-20-netmsg`) and `CltPkt191FPlayerStat` (`0x0045D823`) treat `0x1C +1` as the absolute stat-`13` value rather than an additive `u32` delta. [C] (fn:sub_0053BDD0_SendExpGain1A1C@0x0053BDD0, fn:sub_0045D780_CltPkt191FPlayerStat@0x0045D780, 0x0045D823, run:2026-12-20-netmsg)
- **`S2C 0x40` (`ItemFlags`, uncalled in 1.14d) sets flags when `+9 u32 set_flag != 0` and clears when `0`.** `SendItemFlags40` has `0` callers in 1.14d (superseded by 18-byte `0x7D`), and `CltPkt40ItemFlags -> ITEMS_SetFlag` (`0x006280E6`) uses non-zero-means-set polarity, opposite to community `bRemove` documentation. [I] (fn:sub_0053D270_SendItemFlags40@0x0053D270, fn:sub_0045E240_CltPkt40ItemFlags@0x0045E240, fn:ITEMS_SetFlag@0x006280D0, 0x006280E6, fn:sub_0053D440_SendSetItemFlags7D@0x0053D440)
- **`S2C 0x6B` (`NpcActionXY`) and `0x6C` (`NpcAttackTarget`) carry live target coordinates, GUIDs and attack modes across `+5..11`, not padding.** Both builders and Stage-2 `f2` handlers actively write and read `+6 u16 target_x, +8 u16 target_y, +10 u8 hit_or_flag, +11 u8 anim_param` in `0x6B` and `+5 u8 attack_mode, +6 u8 target_type, +7 u32 target_guid, +11 u8 hit_or_flag` in `0x6C`. [C] (fn:sub_0053BB00_SendMonActionXY6B@0x0053BB00, 0x0053BB1A, fn:sub_0045CF40_CltPkt6BMonActionXY@0x0045CF40, fn:sub_0053BAA0_SendMonAttackUnit6C@0x0053BAA0, 0x0053BABD, fn:sub_0045CFB0_CltPkt6CMonAttackUnit@0x0045CFB0, run:2026-12-20-netmsg)
- **`SrvLeaveGame` queues pet-teardown `S2C 0x7A` (`SendSummonChange7A`) after its final `ClientFlushPackets` call.** On client exit, `0x05` and `0x06` flush at `0x005304A6` before mercenary cleanup (`0x0057443D`) queues `0x7A`, leaving `13` unflushed bytes in `client`'s batch buffer when `client` is freed (`1` unflushed `0x7A` packet in `run:2026-12-20-netmsg`). [C] (fn:sub_0052E320_ClientFlushPackets@0x0052E320, 0x005304A6, 0x0057443D, fn:sub_0053CB30_SendSummonChange7A@0x0053CB30, run:2026-12-20-netmsg)
- **Unread wire padding slots carry live uninitialized server stack bytes (`S2C 0x21`, `0x22`, `0x2A`, `0x7E`) and narrow handler reads (`C2S 0x1A..0x1E`).** `SendUnitSkill21` (`+10..11`), `SendItemSkillCount22` (`+2`, `+10`), `SendNpcTransact2A` (`+3..6`), and `SendLogonCheck7E` (`+1..4`) emit non-zero stack bytes on the wire (`run:2026-12-20-netmsg`), and 9-byte `C2S 0x1A`/`0x1B`/`0x1D`/`0x1E` read only `u8` at `+5` (`+6..8` unread); decoders must ignore unread slots rather than asserting zero padding. [C] (fn:sub_0053C4A0_SendUnitSkill21@0x0053C4A0, fn:sub_0053C520_SendItemSkillCount22@0x0053C520, fn:sub_0053D740_SendNpcTransact2A@0x0053D740, fn:sub_0053DB70_SendLogonCheck7E@0x0053DB70, fn:sub_0054AD90_Pkt1AEquip@0x0054AD90, run:2026-11-16-sweep2-s4e-emu, run:2026-12-20-netmsg)
- **`S2C 0x9B` (`MercDeadInfo`) writes `+3 u32 revive_cost` on the server while the client reads only the low `u16` at `+3`.** `CltPkt9BMercDeadInfo` executes `movzx edx, word ptr [ecx+3]` (leaving `+5..6` unread), so any resurrection cost above `65,535` truncates mod `65,536` on the client UI (stock revive cost caps at `50,000`). [I] (fn:sub_0053E0E0_SendMercDeadInfo9B@0x0053E0E0, fn:sub_0045EAC0_CltPkt9BMercDeadInfo@0x0045EAC0)

## Evidence

- [net/0001-client-messages.md](../../findings/net/0001-client-messages.md): C2S sizer, framer, queue-1 drain, `SrvPacketDispatch` mode gate, and all `103` `g_SrvPacketTable` slots (`0x00..0x66`).
- [net/0002-server-messages.md](../../findings/net/0002-server-messages.md): S2C `0x208`-byte batching, `ClientFlushPackets`, `CltPacketGetSize`, loopback/stream framers, two-stage `f0`/`f2` client dispatch, local-vs-open server symmetry, and all `175` `g_ClientPktHandlers` slots (`0x00..0xAE`).
- [net/0003-community-cross-check.md](../../findings/net/0003-community-cross-check.md): `318` community protocol claims compared across `277` sourced opcodes and `7` framing docs (`192` `held`, `79` `held with refinement`, `46` `contradicted` — all `46` resolved against 1.14d `Game.exe` — and `1` `not covered`), plus the `4` S2C field-label refinements (`0x0C`, `0x5B`, `0x62`, `0xA6`).
- [net/experiments.md § run:2026-12-20-netmsg](../../findings/net/experiments.md#run2026-12-20-netmsg): read-only Slot 1 gdb capture across three fresh processes (`178` C2S packets / `1,372` B across `46` opcodes; `2,482` `ClientQueuePacket` writes -> `2,563` S2C packets / `34,519` B across `88` opcodes; `701` `CLF` batches, `2,562` `CPD`, `469/469` `CDU`, `0` errors and `0` unaccounted bytes), checked by `tools/netmsg.py` and `tools/test_netmsg.py` (`21/21` unit tests).
- Cross-referenced findings and run records: [frame/0001](../../findings/frame/0001-tick-and-messages.md), [items/0007](../../findings/items/0007-sockets-runewords.md) (`run:2026-10-15-sockets`), [items/0008](../../findings/items/0008-cube.md) (`run:2026-10-27-sweep-cube`), [items/0009](../../findings/items/0009-vendors.md) (`run:2026-10-15-vendors`), [items/0011](../../findings/items/0011-economy.md) (`run:2026-10-17-economy`, `run:2026-10-19-economy2`), [items/0012](../../findings/items/0012-use-inventory.md) (`run:2026-11-16-sweep2-s4e-emu`), [items/0014](../../findings/items/0014-ground-items.md) (`run:2026-11-04-ground-emu`), [monsters/0003](../../findings/monsters/0003-special-monsters.md) (`run:2026-10-14-mon-special`), [multiplayer/0003](../../findings/multiplayer/0003-trade.md) (`run:2026-11-10-trade`), [player/0002](../../findings/player/0002-party.md) (`run:2026-11-03-party-emu`), [quests/0001](../../findings/quests/0001-progression.md) (`run:2026-10-17-quests`), [rng/0002](../../findings/rng/0002-seed-tree.md) (`run:2026-10-11-seed-tree-p1`), [ADR-0026](../../adrs/0026-scope-in-game-message-layer.md), and [ADR-0031](../../adrs/0031-constants-of-the-code-image.md).

## Open questions

- [L] **Two-client TCP/IP runtime wire capture (`CltStreamFrame` and multiplayer-only opcodes).** Under the 2026-12-19
  owner scope ruling ([plan 0061](../../plans/done/0061-message-catalogue.md)), Phase 2 captured single-client Slot 1 play
  only, leaving network stream framing (`CltStreamFrame` `0x0052A8D0`), `ClientFlushPackets`'s `3`-batch cap and
  `5000` ms `0x02` keepalive, `C2S 0x4F` non-zero `param` word-swap order on the wire, and multiplayer-only party,
  trade, hostility, corpse, and peer-motion opcodes (`C2S 0x41`, `0x5D`, `0x5E`; `S2C 0x0F`, `0x10`, `0x20`, `0x5C`,
  `0x74`, `0x78`, `0x79`, `0x8B`, `0x8C`, `0x8E`, `0x90`, `0x92`) at `[I]` from static disassembly (alongside
  `run:2026-11-10-trade`'s server-side trade breakpoints).
- [L] **Unread Phrozen Keep forum threads (`src:pk-packet-threads`).** `d2mods.info/forum/viewtopic.php?t=47809` and
  `t=62821` returned HTTP 403 during the Phase 1.3 cross-check ([net/0003](../../findings/net/0003-community-cross-check.md)).
- [L] **Transport, Huffman compression, Battle.net/MCP/realm, pre-game handshake (`C2S 0x67..0x70`, `S2C 0xAF..0xB4`) and Warden (`C2S 0x66`, `S2C 0xAE`) internals.** Out of scope under [ADR-0001](../../adrs/0001-target-toolchain-evidence-sources.md) and [ADR-0026](../../adrs/0026-scope-in-game-message-layer.md).
