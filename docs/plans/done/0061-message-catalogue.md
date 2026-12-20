# 0061 — Client–server message catalogue: every in-game message in both directions, its fields and its send condition

> **Status:** done (closed 2026-12-20); approved (owner, 2026-10-30: "approve all of them", every scoping question answered as recommended); drafted 2026-10-30 (architect, `lane/plans57`)
> **Created:** 2026-10-30
> **Owner skill(s):** reverser (phases 1, 2), spec-writer (phases 3, 4)
> **Related ADRs:** 0002-scope-creation-paths-and-enablers, 0008-two-client-harness, 0014-scope-game-simulation, 0022-scope-server-frame, 0026-scope-in-game-message-layer

## TL;DR

Which messages does a game client send the server and the server send a client, with which bytes, and when? The
client-to-server table is the server's whole input space: each handler is an entry point into specs we already have
(the skill request, the cube button, socket insertion, the move request). The server-to-client side is what a
compatible client or a replay tool must decode. When this plan is done, `docs/specs/net/messages.md` (row
`net/messages`) lists every in-game opcode in both directions with its length, its fields and their widths, its
handler or its send sites and condition, and the spec section that owns its effect.

## Context

- **Scope.** ADR-0002 and ADR-0014 list "the network protocol" as out of scope, and ADR-0022 keeps message arrival
  out. This plan needs a scope ADR that brings in the **in-game message layer** (opcodes, lengths, fields, handlers and
  send conditions) and keeps out the transport, compression and encryption, Battle.net and realm traffic, and the
  join handshake beyond the game's own messages (question 1).
- **Where the pieces live now:** the dispatch `sub_0054D750_SrvPacketDispatch` and `g_SrvPacketTable` (`0x006E0D18`,
  8-byte {handler, flag} entries, opcodes 1..0x66, `[C]` by H6a; items/0008); the `0x4F` button handler and `0x28`
  `SOCK_PacketInsert`; the skill request packet, skills/dispatch; the drain, its two queues and its place before
  `GameTick`, frame/0001 (plan 0055 P1.1, `[I]`); the send side `ClientQueuePacket` `0x0053B280`,
  `ClientFlushPackets` `0x0052E320`, the 6-byte unit packet `0x0053BDA0`, the act clock `0x53` `0x0053C900`, the room
  removals `0x0A` `0x0053A770`, `MonUnitPacketBuild` `0x0053E2E0` (all `[I]`, re/symbols.csv); the two-client harness
  (ADR-0008).
- **Dependencies:** 0055·P1 reviewed (the drain and the queues), so this plan's handler order agrees with the frame
  model. Recommended start after 0055·P3, when static lane B is free.

## Phases

### Phase 1 — Static, in three batches
- **Owner skill:** reverser (static; one headless Ghidra `-Xmx3G`)
- **What:** P1.1 the client-to-server table, every opcode 1..0x66: length rule (the table's flag, fixed or
  variable), field layout, validation and refusals, the handler and the spec section that owns its effect (or "none":
  a gap listed for a later plan); P1.2 the server-to-client builders: every caller of `ClientQueuePacket` and the
  unit-packet helpers, grouped by opcode, with layout and the condition that sends it (which pass, which event); P1.3
  the community message lists (fetched, registered leads) compared field by field, a verdict per message.
- **Outputs:** `docs/findings/net/0001-client-messages.md`, `0002-server-messages.md`; `re/symbols.csv`; a decoder
  `tools/netmsg.py` (layouts as data, no game bytes).
- **Done when:** every client opcode in the table and every server opcode with a send site has a layout `[I]` or
  better, and each P1.3 `contradicted` verdict is resolved or listed.

### Phase 2 — Capture check (one slot)
- **Owner skill:** reverser (harness, one of slots 1–2; gdb on `SrvPacketDispatch` and `ClientQueuePacket`)
- **What:** log the raw messages of a few short sessions (walking, skills, items, a waypoint, a two-client party if
  both slots are free) and decode them with `tools/netmsg.py`.
- **Done when:** every logged message decodes with no unread byte, each opcode met is counted, and the layouts met
  are `[C]`.

### Phase 3 — Spec
- **Owner skill:** spec-writer (Opus)
- **Outputs:** `docs/specs/net/messages.md`, `docs/specs/net/README.md`; row `net/messages`.
- **Done when:** a Tier A review accepts it.

### Phase 4 — Wiki
- **Owner skill:** spec-writer (wiki; Sonnet)
- **Done when:** a wiki page or section over the spec, no claims of its own.

## Resources and limits

- Static lane B after 0055 and 0054, or lane A after 0052's catalogue; one Ghidra. One harness slot for one short
  lane run (two if the two-client part runs).
- **Estimate:** P1 three reverser runs (about 100 client and 150–180 server opcodes); P2 one; P3 one or two; P4 one.

## Owner questions (recommendations)

1. **Scope ADR.** *Recommendation: bring in the in-game message layer only* (opcodes, fields, handlers, send
   conditions); transport, compression, encryption, Battle.net, realm and the pre-game handshake stay out.
2. **Both directions?** *Recommendation: yes*, client-to-server first (it is the server's input and touches the specs),
   server-to-client after.
3. **When.** *Recommendation: after 0055·P3*, so the drain's order is reviewed and lane B is free.
4. **Capture.** *Recommendation: gdb breakpoints in a short session* (no injected logger; ADR-0022's logger triggers
   are not met by this).

## Open questions

- ~~Whether some server messages are built only by the client-side local server path (game modes 0 and 1) and never by
  the open server: answered in P1.2 from the two loops frame/0001 names.~~ **Answered (2026-12-19, P1.2, [net/0002](../../findings/net/0002-server-messages.md) § 1):** zero in-game S2C opcodes (`0x00..0xAE`) are built exclusively by the local-server path — both `ClientMainFrame` (`0x0044EFA0`, modes `0`/`1`) and `OpenServerThread` (`0x0044CF20`) run `SrvDrainMessages -> ServerGamesFrame(1) -> ServerGamesFlush`, zero S2C builders exist in `D2Client`, and across `Game+0x6A` (`gameType`) checks in `D2Game` only pre-game/system save-stream opcode `0xB3` (`0x0052E110`, sent in types `1`/`2` only) and `ClientFlushPackets`'s 3-batch cap (`types 1/2` vs unbounded in `0`) vary by game type.

## Implementation log

_(lanes append dated entries as phases land: what was found, the confidence reached, surprises)_

- **2026-10-30 — Drafted (architect, `lane/plans57`).** Status `draft`; rank 5 (needs a scope ADR; after 0055·P3);
  four owner questions.
- **2026-10-30 — Approved (owner; recorded by the architect, `lane/appr2`).** "Approve all of them": all four questions as recommended: the scope ADR is [ADR-0026](../../adrs/0026-scope-in-game-message-layer.md) (accepted with this approval: the in-game message layer only; transport, compression, encryption, Battle.net, realm and the handshake out); both directions, client to server first; P1 after 0055·P3; gdb capture, no injected logger. Status `approved`.
- **2026-12-19 — Owner rulings before kickoff (recorded by the architect, `lane/p73`).** Phase 2 capture runs on a single client (slot 1 gdb capture only; party-only opcodes stay `[I]` from Phase 1's static reading). Once Phase 4 (wiki) closes, [plan 0073](../0073-cleanroom-and-static-sweep.md) Phase 5 trials `net/messages` (wiki + spec) for the final public export cut.

### 2026-12-19 — Phase 1.1: client-to-server packet table (lane/r61p1a, reverser)

- Decoded the complete C2S framing, sizing, queueing, and dispatch pipeline in [net/0001](../../findings/net/0001-client-messages.md): `data:g_SrvPacketSizes@0x00730DC0` (113 `int32` entries for `0x00..0x70`), `fn:sub_0052BC20_SrvPacketGetSize@0x0052BC20` (including the two-string + signed-`extra_len` formula for `0x14`/`0x15` and the `u16 <= 509` clamp for `0x66`), `fn:sub_0052B100_SrvPacketFrame@0x0052B100` (`<= 516`-byte cap, routing `0x01..0x66` to queue 1), `fn:sub_0052CFE0_SrvDrainMessages@0x0052CFE0` (`512`-byte pop buffer), `fn:sub_0053F3D0_SrvProcessClientMessage@0x0053F3D0`, and `fn:sub_0054D750_SrvPacketDispatch@0x0054D750`.
- Catalogued all **103 slots (`0x00..0x66`)** of `data:g_SrvPacketTable@0x006E0D18`: **12 null slots** (`0x00`, `0x2B`, `0x4A`, `0x4E`, `0x55..0x57`, `0x5A..0x5C`, `0x64..0x65`) and **91 distinct non-null handler functions**, comprising **82 live multi-instruction handlers**, **5 two-instruction `ret 3` stubs** (`0x2C`, `0x2D`, `0x39`, `0x45`, `0x52`; `0x2C` also has `g_SrvPacketSizes[0x2C] == 0`), and **4 two-instruction `ret 0` stubs** (`0x2E`, `0x42`, `0x43`, `0x66`). Mode-gate split across the 91 non-null slots: **85 alive-gated** (`PlayerModeAllowed`), **5 mode-exempt** (`0x14`, `0x15`, `0x3C`, `0x43`, `0x66`), and **1 dead-only** (`0x41`, `dwMode == 0x11`). The `+0x04` `flag` dword (49 zeros, 54 ones) has zero readers in `Game.exe`.
- Notable static findings: `0x4F` (`fn:sub_0054C7C0_Pkt4FButton@0x0054C7C0`) word-swaps its 32-bit button parameter (`(u16(+3) << 16) | u16(+5)`); `0x1A`, `0x1B`, `0x1D`, `0x1E` are 9-byte packets reading only `u8` at `+5` (`+6..8` unread); `0x2F` and `0x30` ignore `+1..4` and hardcode monster type `1`; `0x4C` (`fn:sub_0054C760_Pkt4CTransmogrifyItem@0x0054C760` -> `0x00563FE0`) is a dormant `ItemsTxt.Transmogrify`/`TMogType` replacement handler rather than Charsi/Larzuk/Anya (which dispatch through `0x38` `fn:NPC_MenuAction@0x00579D60` action `0`).
- Added **51 symbols** to `re/symbols.csv` (`4609 -> 4660` rows: `g_SrvPacketSizes`, `SrvPacketFrame`, `SrvPacketGetSize`, and all 48 previously unnamed `g_SrvPacketTable` handlers).
- Implemented `tools/netmsg.py` (`C2S_OPCODES`, `srv_packet_get_size`, `c2s_packet_length`, `decode_c2s`, `S2C_OPCODES` placeholder, and binary/symbol verifiers) and `tools/test_netmsg.py` (**9/9 unit tests passing** under `python3 -I tools/test_netmsg.py` and `python3 -I -m unittest discover -s tools -p 'test_netmsg.py'`; `python3 -I tools/netmsg.py verify-c2s` passes all 103 entries against `game.exe` and `re/symbols.csv`).

### 2026-12-19 — Phase 1.2: server-to-client packet builders (lane/r61p1b, reverser)

- Decoded the complete S2C queueing, flushing, framing, sizing, and two-stage client dispatch pipeline in [net/0002](../../findings/net/0002-server-messages.md): `fn:sub_0053B280_ClientQueuePacket@0x0053B280` (`EDI = client, [esp+4] = pkt, [esp+8] = len, ret 8`, `130` `.text` call sites, all inside `0x0053B320..0x0053EF30`, packing `0x208`-byte batch nodes up to `0x200` bytes), `fn:sub_0052E320_ClientFlushPackets@0x0052E320` (`3` callers; `<= 3` batches per flush in game types `1`/`2` vs unbounded in `0`, `5000` ms `0x02` keepalive `0x0052D980`, and `PlayerPos`-registry-gated `0x16` batch `0x0052DA00` -> `0x0053E130`), `fn:sub_0052B330_NetSendToClient@0x0052B330` (`11` callers), `data:g_CltPacketSizes@0x00730AE8` (`181` `int32` entries for `0x00..0xB4`), `fn:sub_0052B920_CltPacketGetSize@0x0052B920` (returning boolean `1` on success across fixed rules and the 14-case variable switch `0x0052BB44`), `fn:sub_0052AEB0_CltLoopbackFrame@0x0052AEB0` / `fn:sub_0052A8D0_CltStreamFrame@0x0052A8D0` (`<= 516`-byte cap, routing `0x00..0xAE` to `0x00882CE4` and `0xAF..0xB4` to `0x00882CDC`), Stage-1 `fn:sub_0045F7B0_CltPacketDispatch@0x0045F7B0`, and Stage-2 per-unit `fn:sub_0045FA40_CltDeferredUnitDispatch@0x0045FA40` (`26`-byte deferred slot stride).
- Catalogued all **175 in-game slots (`0x00..0xAE`)** of `data:g_ClientPktHandlers@0x007114D0` (`127` distinct non-null client handlers: `107` `f0` and `20` disjoint `f2`; `120` distinct `D2Game` server builders across `128` opcodes):
  - **37 sizer-disabled slots (`g_CltPacketSizes[op] == 0`)**, comprising `35` `{0x0045C900, 0, NULL}` rows (`3` of which — `0x83`, `0x84`, `0x88` — retain uncalled `D2Game` builders) and `2` table-discrepancy rows (`0x17` `{0x0045C900, -1, 0x0045D260}` with no sizer switch case, and `0x80` `{NULL, 4, NULL}`);
  - **138 framing-enabled slots (`126` fixed + `12` variable-length, 138/138 agreeing with `g_ClientPktHandlers[op].size` `[C]`)**, splitting into **121 active server-sent opcodes** (`106` immediate `f0`, `14` deferred per-unit `f2` `0x0C..0x10`, `0x4C..0x4D`, `0x67..0x6D`, and `1` immediate `0x00` no-op), **4 uncalled server-builder opcodes** (`0` callers/xrefs in 1.14d: `0x40` `0x0053D270` superseded by `0x7D`, `0x93` `0x0053C6F0`, `0xA6` `0x0053E1C0`, and out-of-scope Warden `0xAE` `0x0053E840`), **13 client no-op `ret` stubs** (`0` server builders: `8` immediate `0x12..0x14`, `0x24..0x25`, `0x45`, `0x54`, `0x66` + `5` deferred `0x6E..0x72`), and **0** framing-enabled non-trivial client handlers without a server builder.
- Notable wire quirks: `0x3E` (`0x0053D130`) encodes **5** LSB-first bitfields (`item_guid`, `1b flag`, `9b stat_id`, `value`, `stat_param`) with `pkt[1] = bitbuf_bytes + 2` (`7..16`), yet always pushes fixed `34` (`0x22`) bytes to `ClientQueuePacket` (`0x0053D1F5`), causing the client framer to consume `34 - pkt[1]` trailing `0x00` no-op packets; `0x16` (`0x0053E130`) sets `u16(pkt+1) = 9 * count + 13`, embedding `9` trailing zero pad bytes inside every `0x16` frame; `0x18`/`0x95`/`0x96` decode 8-bit `vx`/`vy` with `v > 0x80 ? v - 0x100 : v` (`0x80` stays `+128`); `0x9B` writes `u32` resurrection cost at `+3` while client `0x0045EAC0` reads only low `u16`; and answered the open question confirming zero local-server-only in-game S2C opcodes.
- Added **266 symbols** to `re/symbols.csv` (`4660 -> 4926` rows: `g_CltPacketSizes`, queue/mode globals, framing/dispatch helpers, all `125` previously unnamed `g_ClientPktHandlers` functions, and all previously unnamed `D2Game` S2C builders).
- Extended `tools/netmsg.py` (`S2C_OPCODES`, `clt_packet_get_size`, `s2c_packet_length`, `decode_s2c`, `decode_s2c_stream`, `verify-s2c`, `decode-s2c`, updated `summary`) and `tools/test_netmsg.py` (**18/18 unit tests passing**; `verify-c2s` and `verify-s2c` both green against `game.exe` and `re/symbols.csv`).

### 2026-12-20 — Phase 1.3: community cross-check (lane/r61p1c, reverser)

- Fetched, keyword-scanned (`scan_keywords.py`, ADR-0001 / ADR-0007), and registered **10 source entries** in [docs/sources.md](../../sources.md): **7 clean sources compared** (`src:bnetdocs-protocol-headers`, `src:bnetdocs-d2gs-accept`, `src:bnetdocs-d2gs-buffers`, `src:bnetdocs-d2gs-skills`, `src:bnetdocs-d2gs-packets` covering 66 in-game packet pages, `src:mephistools-d2-packets` covering 102 C2S and 175 S2C rows, and `src:bh-d2packets-114d` covering 82 C2S and 126 S2C 1.14d rows), **2 rejected on the keyword scan** (`src:bnetdocs-pkt245-compression`, `src:d2bot-packet-doc-thread`), and **1 unread HTTP 403 entry** (`src:pk-packet-threads`, 2 URLs).
- Cross-checked **318 comparable claims** across all **277 sourced in-game opcodes** (`102` C2S `0x01..0x66` + `175` S2C `0x00..0xAE`, with unsourced `C2S 0x00` documented without verdict) and **7 framing/buffer/position/entity/skill claims (`F01`–`F07`)** in [net/0003](../../findings/net/0003-community-cross-check.md): **`192` `held`**, **`79` `held with refinement`**, **`46` `contradicted`** (`18` C2S + `28` S2C), and **`1` `not covered`** (`F02`, transport Huffman chunk header outside ADR-0026). No confidence tag was promoted by agreement.
- Verified all **46 contradictions** directly against 1.14d `Game.exe` via `objdump` and existing runtime/emulation records (**0 open contradictions requiring a new experiment**), including C2S `0x14` `0xFF` chat-color rejection (`0x0054A323`), `0x1A`/`0x1B` cursor/mercenary claims (`0x0054ADB6`, `0x0054AE30`), `0x23` linear `u32 belt_slot`, `0x2D`/`0x2E`/`0x42`/`0x43` non-zero `g_SrvPacketSizes`, `0x35` `+13` `0x80000000` repair-all flag (`0x0054BB76`, `0x005780EF`), `0x49` 9-byte waypoint travel, `0x4C` type-4 item `Transmogrify` (`0x0054C782`), `0x4F` word-swapped button param (`0x0054C7D6`), `0x53`/`0x54` live walk/run handlers, `0x58` quest-log-seen bit `12`, `0x5E` 6-byte party button, `0x64` removal in 1.14d, `0x66` 16-bit `u16 <= 509` length (`0x0052BCE5`), and S2C `0x09` 11-byte warp order, `0x0C` split `u8` fields, `0x16` `+1 u16 pkt_len = 9*count + 13` with 9 trailing pad bytes (`0x0052B97D`, `0x0053E148`), `0x1C` `STATS_SetUnitStat` overwrite (`0x0045D823`), `0x26` chat header, `0x3E` variable `-1` `buf[1]` framing + `34 - buf[1]` trailing `0x00` packets (`0x0052B9FF`, `0x0053D1F5`), `0x40` `bSet` polarity (`0x006280E6`), `0x53` act light clock, `0x54..0x58` off-by-one table shift, `0x5B` variable `u16(buf+1)`, `0x5C`/`0x7A` Huffman logon chunk misidentifications, `0x6B`/`0x6C` live monster target/attack bytes (`0x0053BB1A`, `0x0053BABD`), `0x8F` 32 zeroed pong bytes in 1.14d (`0x0053E026`), `0x95`/`0x96` unaligned LSB-first bitstreams, `0xA1`/`0xA2` `+1 u8 stat_id`, and disabled `0xAD`.
- Surfaced and `objdump`-confirmed **4 S2C human field-label refinements** on [net/0002](../../findings/net/0002-server-messages.md) with zero wire-size or field-width changes (`0x0C` `+7 hit_class` vs `+8 life_and_flag`; `0x5B` `+32/+34` legacy guild flags/tag/name from `client+0x45E..+0x464`; `0x62` unit targetability via `0x004B5320`; `0xA6` dormant `Runes.txt` row patcher via `0x00639CC0`), routed alongside the 46 resolved contradictions in [backlog entry](../../backlog/archive/2026-12-20-reverser-reverser+spec-writer-plan-0061-p1-3-cross-check-contradictions.md) so parallel sibling lane `lane/r61p2` merges conflict-free.

### 2026-12-20 — Phase 2: runtime packet capture and decode check (lane/r61p2, reverser)

- Built pure read-only gdb packet capture logger `tools/gdb/netmsg.gdb` + `tools/gdb/netmsg.py` (ADR-0003: `0` memory/register writes, `RDY` on attach, logging `SrvPacketGetSize` `CSZ`, `SrvPacketDispatch` `C2S`/`C2SR`, `ClientQueuePacket` `S2C`, `CltLoopbackFrame` `CLF`, `CltPacketDispatch` `CPD`, and `CltDeferredUnitDispatch` `CDU`), deterministic stock character recipe `tools/d2s_recipes/netmsg-sor.json` (`NetMsgSor.d2s`, Expansion clvl 80 Sorceress), and single-client Slot 1 runner `tools/netmsg_sessions.py` (`NO_SHARING`, 3 fresh processes: `6101-town_inv`, `6102-npc_wp`, `6103-combat_exit`). Recorded `run:2026-12-20-netmsg` in [net/experiments](../../findings/net/experiments.md) (`workspace/logs/r61p2/manifest.txt`, 18 lines passing `sha256sum -c`; Slot 1 stopped and saves restored).
- Added `check-log` CLI subcommand and byte-accounting verifier (`packet_byte_accounting`, `check_capture_logs`) to `tools/netmsg.py` + 3 new test suites in `tools/test_netmsg.py` (**21/21 unit tests passing**). Verified `workspace/logs/r61p2/check-netmsg.txt` (`RESULT OK`):
  - **C2S:** `238` `SrvPacketGetSize` calls (`0` mismatches; `178` queue-1 in-game + `60` queue-0 system `0x67`/`0x69`/`0x6B`/`0x6D`) and **`178` in-game C2S packets (`1,372` bytes) across `46` distinct opcodes** (`100%` returning `rc = 0`), with **`0` decode errors** and **`0` unaccounted payload bytes** (`70` bytes inside declared `read_by_handler=False` padding slots).
  - **S2C:** **`2,482` `ClientQueuePacket` calls (`0` null-client calls) framing into `2,563` S2C packets (`34,519` bytes) across `88` distinct opcodes** (`79` server builders, `67` client `f0` handlers, `11` client `f2` deferred handlers), **`701` `CltLoopbackFrame` batches** (`697` `ClientFlushPackets` batches `<= 512` B = `34,506` B -> `2,562` `CPD` dispatches with `0` mismatches, plus `4` system batches `3` `0xAF` + `1` `0xB0`), and **`469/469` Stage-2 deferred `CDU` dispatches** (`stride = 26`, `0` mismatches), with **`0` framing/decode errors** and **`0` unaccounted payload bytes** (`1,091` bytes inside declared `read_by_handler=False` padding slots).
- Notable runtime confirmations: `S2C 0x3E` (`SendItemStat3E`, `3` 7-byte quantity updates) pushed fixed `34` bytes per call to `ClientQueuePacket`, framing into `3` `0x3E` packets + `81` (`3 * 27`) trailing 1-byte `0x00` no-op packets (`84` total `0x00` packets with `3` standalone join `0x00` packets); on `6103-combat_exit`'s Save and Exit, `SrvLeaveGame` flushed `0x05`/`0x06` (`0x005304A6`) and *after* that final flush tore down the active mercenary pet (`SendSummonChange7A`), leaving `1` 13-byte `0x7A` packet unflushed (`unflushed_tail = 13`, so `SendSummonChange7A` rises to `C` while client `CltPkt7ASummonChange` stays `I`); `S2C 0x21`, `0x22`, `0x2A`, and `0x7E` carried live non-zero uninitialized server stack bytes in their declared unread padding slots; and clean game exit sent queue-0 `0x69` (`C2S 0x66` has `0` emitters in `D2Client`).
- Updated [net/0001](../../findings/net/0001-client-messages.md) (`53` `[C]` / `50` `[I]` master-table rows) and [net/0002](../../findings/net/0002-server-messages.md) (`88` `[C]` / `87` `[I]` master-table rows, including the 4 P1.3 S2C field-label refinements on `0x0C`, `0x5B`, `0x62`, `0xA6` folded in during Tier A audit), raised **`215` symbols** (`212` functions and `3` tables) from `I` to `C` in `re/symbols.csv`, and synced `## Functions` tables across all 12 cross-referenced findings.

### 2026-12-20 — Phase 3: net/messages specification (lane/s61p3, spec-writer)

- Authored [docs/specs/net/README.md](../../specs/net/README.md) (`spec: net/overview`, `status: reviewed`, `tags: {C: 4, I: 3, L: 2}`, `updated: 2026-12-20`) and [docs/specs/net/messages.md](../../specs/net/messages.md) (`spec: net/messages`, `status: reviewed`, `tags: {C: 238, I: 265, L: 3}`, `updated: 2026-12-20`), covering:
  - C2S sizing (`SrvPacketGetSize`), framing (`SrvPacketFrame`), queue-1 drain (`SrvDrainMessages` -> `SrvProcessClientMessage`), mode-gated dispatch (`SrvPacketDispatch`), validation/refusal rules, and the complete **103-slot `0x00..0x66` catalogue** (`53` `[C]` / `50` `[I]`, distinguishing read fields from declared unread padding bytes);
  - S2C `0x208`-byte batch queueing (`ClientQueuePacket`), flushing (`ClientFlushPackets` -> `NetSendToClient`), loopback and stream framing (`CltLoopbackFrame` / `CltStreamFrame` + `CltPacketGetSize`), two-stage client dispatch (Stage-1 `CltPacketDispatch` `f0` and Stage-2 per-unit `CltDeferredUnitDispatch` `f2` at `26`-byte slot stride), local-vs-open server S2C symmetry, and the complete **175-slot `0x00..0xAE` catalogue** (`88` `[C]` / `87` `[I]`, incorporating the 4 P1.3 field-label refinements on `0x0C`, `0x5B`, `0x62`, `0xA6`, post-final-flush `0x7A` client `[I]`, and secondary unexercised builder `([I])` markers);
  - Exact integer and bit-level wire codecs (`BitWriteVarU32`, `S2C 0x3E` 5-field bitstream + fixed `34`-byte push emitting `34 - pkt[1]` trailing `0x00` packets, `S2C 0x18`/`0x95`/`0x96` bitstreams with `v > 0x80 ? v - 0x100 : v` velocity sign boundary, `S2C 0x16` `+13` 9-byte pad, `S2C 0x26`/`0x5B`/`0x94`/`0x9C`/`0x9D`, `S2C 0xA8`/`0xAA` 9-bit `0x1FF` stat-list bitstreams, `S2C 0xAC` `MonUnitPacketBuild`, and `C2S 0x4F` word-swapped `param`), 4 worked examples from `run:2026-12-20-netmsg`, 17 reimplementation notes (`n1..n17`), and 3 `[L]` open questions.
- Synced [docs/specs/quirks/README.md](../../specs/quirks/README.md) (`Q539`–`Q555`, `17` entries: `8` `[C]` / `9` `[I]`, bringing the catalogue to `555` entries across `59` specs, `quirks.py check` 0 errors) and [docs/wiki/quirks.md](../../wiki/quirks.md) (`based_on: docs/specs/quirks/README.md 2026-12-20`).
- Closed the Phase 1.3 cross-check [backlog entry](../../backlog/archive/2026-12-20-reverser-reverser+spec-writer-plan-0061-p1-3-cross-check-contradictions.md) and promoted `net/messages` to **`reviewed`** in [docs/specs/README.md](../../specs/README.md) and [README.md](../../../README.md) (`49/49` research-map rows reviewed).

### 2026-12-20 — Phase 4: human-readable wiki page (lane/w61p4, spec-writer)

- Authored [docs/wiki/messages.md](../../wiki/messages.md) (`492` lines, `based_on:` `docs/specs/net/README.md 2026-12-20` and `docs/specs/net/messages.md 2026-12-20`), explaining the inbound C2S sizing/framing/between-tick drain/mode-gate pipeline (`103` slots `0x00..0x66`) and outbound S2C `512`-byte batching/flushing/framing/two-stage `f0`+`f2` client dispatch pipeline (`175` slots `0x00..0xAE`, including local-vs-open server symmetry), partitioning all `103` C2S and `175` S2C slots across 8-row and 10-row thematic family tables, walking LSB-first bit packing and worked examples (`S2C 0x3E` `34`-byte push emitting `34 - pkt[1]` trailing `0x00` packets, `S2C 0x18`/`0x95`/`0x96` with the `+128` velocity sign boundary, `S2C 0x16`'s `+13` length bias and `9` pad bytes, `S2C 0x9C`/`0x9D`, `S2C 0xA8`/`0xAA`, `S2C 0xAC`'s low-byte client name seed, `C2S 0x14`/`0x15` `extra_len` and `0xFF` rejection, `C2S 0x35` bit 31 repair-all, `C2S 0x4F` word swap, `C2S 0x58` bit 12, and post-final-flush `S2C 0x7A`), and restating the 3 open questions under `## What is not known yet` with public-export-clean prose (`0` prose hits on `export_check.py` `X1`–`X9`, all tables `<= 10` rows).
- Linked [In-game messages](../../wiki/messages.md) in [docs/wiki/README.md](../../wiki/README.md) (reading-order row `21`, renumbering [Quirks](../../wiki/quirks.md) to `22`, and coverage summary) and updated the `net/messages` research-map row in [docs/specs/README.md](../../specs/README.md) (`Phases 1–4 done`).

- **2026-12-20 — Closed (architect, `lane/close61`).** All four phases accepted and merged: Phase 1 static catalogues and 318-claim community cross-check ([net/0001](../../findings/net/0001-client-messages.md)–[0003](../../findings/net/0003-community-cross-check.md), `tools/netmsg.py`), Phase 2 Slot 1 runtime capture (`run:2026-12-20-netmsg`, 178 C2S + 2,563 S2C packets, 0 errors, 1-in-5 Tier A audit clean), Phase 3 Tier A specification ([net/messages](../../specs/net/messages.md), [net/README](../../specs/net/README.md), `Q539`–`Q555` in [quirks](../../specs/quirks/README.md), completing 49/49 reviewed research-map rows), and Phase 4 Tier A wiki page ([messages.md](../../wiki/messages.md)). Status `done`.
