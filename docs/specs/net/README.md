---
spec: net/overview
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [sim/frame, save/d2s]
consumed_by: [sim/frame, skills/dispatch, items/inventory, items/use, items/trade, items/cube, items/vendors, items/economy, items/sockets-runewords, anim/movement, path/search, quests/progression, quests/travel, player/creation, player/party, hirelings, objects, drlg/lifecycle, drlg/warps]
tags: {C: 5, I: 3, L: 2}
updated: 2026-12-20
---

# Network layer: offline LAN wire framing and in-game messages

## Purpose

The network subsystem covers two layers: the offline LAN TCP/IP port-4000 wire framing, static Huffman compression, and
pre-game join / `.d2s` transfer handshake ([framing.md](framing.md), [ADR-0042](../../adrs/0042-scope-lan-wire-framing-and-handshake.md)),
and the decompressed **in-game message layer** ([messages.md](messages.md), [ADR-0026](../../adrs/0026-scope-in-game-message-layer.md)).
Once a client has joined a game, every player action reaches the server as a client-to-server (C2S) message in
`0x01..0x66` (`103` table slots `0x00..0x66` in `data:g_SrvPacketTable@0x006E0D18`), and every world, unit, item,
stat, state, quest, or roster update reaches the client as a server-to-client (S2C) message in `0x00..0xAE` (`175`
table slots in `data:g_ClientPktHandlers@0x007114D0`). The C2S table defines the server simulation's complete external
input surface between ticks ([sim/frame § C](../sim/frame.md#c-the-message-drain)); the S2C side defines the framing,
wire codecs, and two-stage dispatch that a compatible client or replay decoder (`tools/netmsg.py`) consumes.

Out of scope under [ADR-0001](../../adrs/0001-target-toolchain-evidence-sources.md),
[ADR-0026](../../adrs/0026-scope-in-game-message-layer.md) and
[ADR-0042](../../adrs/0042-scope-lan-wire-framing-and-handshake.md): online realm and lobby protocols, CD-key/account
auth, encryption, Warden payload internals (`C2S 0x66` and `S2C 0xAE`), wall-clock packet arrival order
([ADR-0022](../../adrs/0022-scope-server-frame.md)), and host-control queue-2 (`0xFF`) traffic. This page is the
subsystem map; the wire framing and handshake live in [framing.md](framing.md) and the full in-game catalogues live in
[messages.md](messages.md).

## Files

| File | Covers |
|---|---|
| [framing.md](framing.md) | Offline LAN TCP/IP port-4000 listener and joiner reachability probe; static 256-symbol canonical Huffman codec ([NetHuffmanTable](../../tables/NetHuffmanTable.md)); `0xF0`-threshold 1-/2-byte S2C outer framing, raw bypasses (`AF 01`, loopback, `flags == 2`) and raw uncompressed C2S; queue-0 C2S (`0x67..0x70`) and system S2C (`0xAF..0xB4`); `.d2s` upload (`0x6C`) and save-back (`0xB3`), `0xB4` refusal codes, `client->state` `0→1→2→3→4` hand-off and `C2S 0x69` clean leave |
| [messages.md](messages.md) | C2S sizing, framing, queue-1 drain and mode-gated dispatch (`0x00..0x66`, 103 slots); S2C `0x208`-byte batching, flushing, loopback/stream framing and two-stage `f0`/`f2` client dispatch (`0x00..0xAE`, 175 slots); bit-packed and variable-length wire codecs (`0x16`, `0x18`, `0x26`, `0x3E`, `0x4F`, `0x5B`, `0x94`, `0x95`, `0x96`, `0x9C`, `0x9D`, `0xA8`, `0xAA`, `0xAC`); worked examples and reimplementation notes |

Not covered here: what each server handler or client subsystem does after message dispatch (owned by the target specs
linked per opcode in [messages.md §§ B, D](messages.md#b-complete-c2s-message-catalogue-0x000x66-103-slots)), and
how the item bitstream inside `S2C 0x9C`/`0x9D` encodes individual item properties ([save/d2s § I](../save/d2s.md#i-one-item),
`items/properties`).

## Data flow

```mermaid
flowchart TD
  subgraph C2S ["Client to server (0x00..0x66)"]
    c_in["Client bytes"] --> s_fr["SrvPacketFrame + SrvPacketGetSize<br/>g_SrvPacketSizes, cap 516 B"]
    s_fr -->|"0x01..0x66"| q1["Server queue 1 (FIFO)"]
    q1 --> dr["SrvDrainMessages (between ticks, 512 B pop)<br/>-> SrvProcessClientMessage"]
    dr --> s_dp["SrvPacketDispatch: g_SrvPacketTable<br/>mode gate (85 alive, 5 exempt, 1 dead)"]
    s_dp --> s_own["Owning server specs"]
  end
  subgraph S2C ["Server to client (0x00..0xAE)"]
    s_bld["D2Game S2C builders"] --> bq["ClientQueuePacket<br/>0x208 B batch nodes (cap 0x200 B)"]
    bq --> fl["ClientFlushPackets -> NetSendToClient"]
    fl --> c_fr["CltLoopbackFrame / CltStreamFrame<br/>+ CltPacketGetSize (g_CltPacketSizes, cap 516 B)"]
    c_fr -->|"0x00..0xAE"| gq["g_CltGameQueueHead"]
    gq --> st1["Stage 1: CltPacketDispatch<br/>g_ClientPktHandlers[op].f0(pkt)"]
    st1 -->|"f2 != NULL (26 B slot stride)"| st2["Stage 2: CltDeferredUnitDispatch<br/>per-unit f2(unit, slot)"]
  end
```

- [C] **C2S sizing, framing and between-tick dispatch (`0x00..0x66`).** `fn:sub_0052B100_SrvPacketFrame@0x0052B100`
  sizes inbound messages with `fn:sub_0052BC20_SrvPacketGetSize@0x0052BC20` over `data:g_SrvPacketSizes@0x00730DC0`
  (`87` fixed byte counts, `3` variable `-1` rules, `13` disabled `0` entries across `0x00..0x66`) and routes
  `0x01..0x66` to server queue 1 (`178` in-game packets across `46` opcodes in `run:2026-12-20-netmsg`, `0` sizer
  mismatches) and `0x67..0x70` to pre-game queue 0 (`60` packets in `run:2026-12-20-netmsg`). Between server ticks,
  `fn:sub_0052CFE0_SrvDrainMessages@0x0052CFE0` and `fn:sub_0053F3D0_SrvProcessClientMessage@0x0053F3D0` lock the
  client's game and invoke `fn:sub_0054D750_SrvPacketDispatch@0x0054D750` on `data:g_SrvPacketTable@0x006E0D18` (`12`
  null slots and `91` distinct handlers: `85` alive-gated via `fn:sub_0057EEC0_PlayerModeAllowed@0x0057EEC0`, `5`
  mode-exempt `0x14`/`0x15`/`0x3C`/`0x43`/`0x66`, and `1` dead-only `0x41`). (run:2026-11-04-ground-emu,
  run:2026-12-20-netmsg; [messages.md § A](messages.md#a-client-to-server-sizing-framing-drain-and-dispatch))
- [I] **Unexercised C2S framing boundaries and dead table metadata.** Remote stream assembly (`0x006C0911`), the
  `> 516`-byte (`0x0204`) disconnect return (`4`), the `512`-byte drain pop buffer's `508`-byte payload truncation on
  overlong variable packets, dead-only `0x41` live dispatch, and `SrvProcessClientMessage` discarding non-zero handler
  return codes (`1..3`) were not reached in single-client capture; the second column `g_SrvPacketTable[op].flag`
  (`+0x04`) has zero readers anywhere in `Game.exe`. (fn:sub_0052B100_SrvPacketFrame@0x0052B100,
  fn:sub_0052CFE0_SrvDrainMessages@0x0052CFE0, data:g_SrvPacketTable@0x006E0D18;
  [messages.md § A](messages.md#a-client-to-server-sizing-framing-drain-and-dispatch))
- [C] **S2C batching, flushing and loopback framing (`0x00..0xAE`).** Server builders append packets via
  `fn:sub_0053B280_ClientQueuePacket@0x0053B280` (`EDI = client`) into `<= 0x200`-byte (`512`-byte) batches drained by
  `fn:sub_0052E320_ClientFlushPackets@0x0052E320` into `fn:sub_0052B330_NetSendToClient@0x0052B330` (`2,482` queue
  calls framing into `2,563` packets / `34,519` bytes across `88` opcodes, and `697` flushed batches in
  `run:2026-12-20-netmsg`). On local loopback, `fn:sub_0052AEB0_CltLoopbackFrame@0x0052AEB0` splits batches with
  `fn:sub_0052B920_CltPacketGetSize@0x0052B920` over `data:g_CltPacketSizes@0x00730AE8` (`126` fixed lengths, `12`
  variable `-1` rules, `37` disabled `0` entries across `0x00..0xAE`, agreeing `138/138` with
  `data:g_ClientPktHandlers@0x007114D0` on enabled slots) and queues `0x00..0xAE` onto
  `data:g_CltGameQueueHead@0x00882CE4`. (run:2026-12-20-netmsg;
  [messages.md § C](messages.md#c-server-to-client-batching-flushing-framing-and-two-stage-client-dispatch))
- [C] **Two-stage client S2C dispatch (`f0` immediate vs `f2` per-unit queue).** In Stage 1,
  `fn:sub_0045F7B0_CltPacketDispatch@0x0045F7B0` sizes each packet (`2,562` dispatches in `run:2026-12-20-netmsg`),
  pushes any `f2 != NULL` packet onto its target client unit's `26`-byte-stride queue
  (`fn:sub_0045F610_CltUnitQueueGrow@0x0045F610`, `fn:sub_0045F730_CltUnitQueuePush@0x0045F730`), and calls
  `row.f0(pkt)`. In Stage 2, during each client unit's tick, `fn:sub_0045FA40_CltDeferredUnitDispatch@0x0045FA40`
  drains queued unit packets through `row.f2(unit, slot)` (`469/469` deferred packets across `11` met `f2` opcodes in
  `run:2026-12-20-netmsg`, `0` mismatches). ([messages.md § C](messages.md#c-server-to-client-batching-flushing-framing-and-two-stage-client-dispatch))
- [I] **Local-server and open-server S2C symmetry.** Zero in-game S2C opcodes (`0x00..0xAE`) are built exclusively by
  the client-side local-server loop (`fn:sub_0044EFA0_ClientMainFrame@0x0044EFA0`, modes `0`/`1`) versus
  `fn:sub_0044CF20_OpenServerThread@0x0044CF20`: both run the identical drain–tick–flush sequence, zero S2C builders
  live in `D2Client`, and only pre-game/system save-stream `0xB3` (`fn:sub_0052E110_SendSaveStreamB3@0x0052E110`) and
  `ClientFlushPackets`'s `3`-batch per-flush cap (`struct:Game+0x6A` in `{1, 2}` vs unbounded in `0`) branch on game
  type, while networked mode swaps `CltLoopbackFrame` for Huffman compression and `fn:sub_0052A8D0_CltStreamFrame@0x0052A8D0`
  on `data:g_NetMode@0x00882D10`. ([messages.md § C](messages.md#c-server-to-client-batching-flushing-framing-and-two-stage-client-dispatch))
- [C] **Stream-critical wire padding in `S2C 0x3E`.** `fn:sub_0053D130_SendItemStat3E@0x0053D130`
  frames `pkt[1]` bytes (`7..16`) for its 5-field bitstream yet always pushes `34` bytes to `ClientQueuePacket`,
  emitting `34 - pkt[1]` trailing 1-byte `0x00` no-op packets (`3` calls + `81` trailing `0x00` packets in
  `run:2026-12-20-netmsg`). ([messages.md § E](messages.md#e-bit-packed-and-variable-length-wire-codecs))
- [C] **Offline LAN TCP/IP wire framing, static Huffman compression, and port-4000 handshake.** Over TCP port `4000`,
  `fn:sub_0052B330_NetSendToClient@0x0052B330` sends initial `{0xAF, 0x01}` raw and wraps every subsequent S2C batch in
  a 1-byte (`< 0xF0`, `2..239`) or 2-byte big-endian (`>= 0xF0`, `241..1034`; `240` never emitted) length header plus
  MSB-first static 256-symbol canonical Huffman compression (`data:g_NetHuffBitLens@0x007076C0`, no EOS symbol), while
  C2S travels raw (`396/396` S2C frames / `12,170` wire B and `99` C2S packets / `3,854` wire B decoded with `0` errors
  in `run:2026-12-20-lan-wire`). Pre-game queue-0 (`0x67..0x70`) and system S2C (`0xAF..0xB4`) handle the joiner's
  empty TCP reachability probe, game creation/join, `.d2s` chunk upload (`0x6C`) and save-back (`0xB3`), `client->state`
  `0→1→2→3→4` hand-off, and clean exit (`0x69`: `0xB3 → 0xB0 → 0x05 0x06 → DISC`). (run:2026-12-20-net-huffman-emu,
  run:2026-12-20-lan-wire; [framing.md](framing.md))
- [I] **Registry-gated `S2C 0x16` trailing pad.** When `"PlayerPos"` (`data:g_SrvSendPlayerPosFlag@0x00883D4C`) is
  enabled, `fn:sub_0053E130_SendUnitsCoords16@0x0053E130` sets `u16(pkt+1) = 9 × count + 13` (`0x0053E148`), embedding
  `9` zeroed trailing pad bytes inside the `0x16` frame itself. ([messages.md § E](messages.md#e-bit-packed-and-variable-length-wire-codecs))

## Glossary

Unit types (`0..5`), modes, storage pages, `ilvl`, `StatList`, and `.d2s` item bitstreams are defined in
[glossary.md](../../glossary.md).

## Open questions

- [L] **Unexercised multiplayer-only in-game opcodes in `net/messages`.** While `CltStreamFrame` and LAN TCP/IP framing
  are confirmed in [framing.md](framing.md) (`run:2026-12-20-lan-wire`), multiplayer-only in-game party, trade,
  hostility, corpse, and peer-motion opcodes in `net/messages` remain inferred on wire bytes
  ([messages.md § Open questions](messages.md#open-questions)).
- [L] **Online realm, authentication, encryption and Warden internals.** Excluded from project scope by
  [ADR-0001](../../adrs/0001-target-toolchain-evidence-sources.md),
  [ADR-0026](../../adrs/0026-scope-in-game-message-layer.md) and
  [ADR-0042](../../adrs/0042-scope-lan-wire-framing-and-handshake.md).
