---
based_on:
  - docs/specs/net/README.md 2026-12-20
  - docs/specs/net/messages.md 2026-12-20
  - docs/specs/net/framing.md 2026-12-20
---

# In-game messages: how client and server talk

Once a player has joined a game, every action they take — walking, casting a skill, moving an item, talking to a town
vendor, pressing a dialog button, taking a waypoint — reaches the server simulation as a **client-to-server** request in
`0x01` to `0x66` (`103` table slots `0x00` to `0x66`). Every update the server sends back — loading an
[act, level or room](../glossary.md), spawning or moving a unit, changing life, mana, stats, skills or states, dropping
or equipping an item, advancing a quest, updating the party roster — travels as a **server-to-client** message in
`0x00` to `0xAE` (`175` client table slots). Even single player runs both sides inside one process, passing messages
across an in-memory loopback queue between [the server frame](server-frame.md) and the client view.

This page explains how offline LAN TCP/IP connections on port `4000` frame, Huffman-compress, and complete the pre-game
join and [`.d2s`](saves.md) transfer handshake, how both in-game pipelines frame, batch, gate, and dispatch messages,
surveys every message family in both directions, and walks through the bit-packed payloads and wire quirks that a
compatible client or replay decoder must match. Everything here restates the reviewed
[network overview](../specs/net/README.md#purpose), [LAN wire framing specification](../specs/net/framing.md#purpose),
and [message catalogue specification](../specs/net/messages.md#purpose).

Only offline LAN TCP/IP port-4000 framing, static Huffman stream compression, pre-game/system queue-0 handshake packets
(`0x67` to `0x70` client-to-server and `0xAF` to `0xB4` server-to-client), and the decompressed **in-game message layer**
(`0x00` to `0x66` client-to-server and `0x00` to `0xAE` server-to-client) are covered. Online realm and lobby traffic,
account authentication, encryption, anti-cheat payload internals (`0x66` client-to-server and `0xAE` server-to-client),
wall-clock arrival timing, and host-control queue-2 packets (`0xFF`) are out of scope and appear only where the shared
sizers and framers branch on their opcode boundaries. What each server handler or client subsystem does after dispatch
lives on its own page:
[using items and the inventory](inventory.md), [other item paths](items-other-paths.md),
[prices, repair, gold and wear](economy.md), [skills and missiles](skills.md), [stats and states](stats-and-states.md),
[quests and travel](quests.md), [characters and hirelings](characters.md), [monsters](monsters.md),
[objects](objects.md), [levels](levels.md), [animation and timing](animation.md), [pathing](pathing.md), and
[saves](saves.md).

## How sure each statement is

This page names its ground using five phrases, matching the evidence behind
[messages.md § Entry points](../specs/net/messages.md#entry-points),
[§ Constants](../specs/net/messages.md#constants),
[§ B1](../specs/net/messages.md#b1-master-table-of-g_srvpackettable-and-g_srvpacketsizes-0x000x66), and
[§ D](../specs/net/messages.md#d-complete-s2c-message-catalogue-0x000xae-175-slots) (see [how we know](how-we-know.md)
for the general method):

| Phrase on this page | What stands behind it | Where it stops |
|---|---|---|
| **Captured in play** | Observed at read-only runtime breakpoints across three fresh single-player sessions (`238` client-to-server sizer calls with `0` mismatches, `2,482` server-to-client queue writes framing into `2,563` in-game packets across `88` distinct opcodes, `701` loopback framer calls, `2,562` Stage-1 dispatches, and `469` of `469` Stage-2 deferred unit dispatches, with `0` errors) plus a live two-client local TCP/IP loopback session on port `4000` (`396` of `396` server-to-client frames totaling `12,170` wire bytes decompressing to `18,307` bytes across `942` packets and `62` opcodes, `3,854` raw client-to-server bytes across `99` packets and `16` opcodes, `25` of `25` live client decompressions, joiner reachability probe, `0 → 1 → 2 → 3 → 4` client state transitions, and byte-for-byte `.d2s` upload and save-back parity, with `0` errors and `0` unaccounted bytes) — plus earlier single-player and two-client sessions noted on individual opcodes. | Holds only for the opcodes, builders, and branches those sessions reached. Unreached refusal returns (`1`, `2`, `3`, and `0xB4` refusal codes), nine secondary server builders, the client handler of post-exit `0x7A`, dead pre-game/system opcodes, and unexercised multiplayer-only in-game opcodes stay read from the code. |
| **Emulated** | The program's own machine instructions run in an emulator on chosen inputs and compared bit for bit with the spec's model: all `103` client-to-server dispatch-gate branches (`0x00` to `0x66`) up to the operating-system code-pointer check, the coordinate-distance check and four item-ownership helpers, the entry-to-callee refusal gates of `19` unit, item, and [mercenary](../glossary.md) opcodes (`7` not met in the three-session capture, giving `53` of `103` rows), the party action callee behind `0x5D` and `0x5E`, and `87` of `87` static Huffman table-build, compress, decompress, `0xF0` framing, loopback/raw bypass, and receive-loop framing cases (`0` errors, `0` unaccounted memory accesses). | Stops at each run's declared callee or operating-system boundary and does not show which messages a live client emits. |
| **Verified against the binary tables** | Every element of the four packet size/handler tables and both static Huffman tables checked byte for byte against the pinned program image: `113` client-to-server size entries (`0x00` to `0x70`), `103` client-to-server dispatch rows, `181` server-to-client size entries (`0x00` to `0xB4`), `175` client packet-handler rows (`138` of `138` enabled in-game server-to-client sizes matching), `256` Huffman bit lengths (`1` to `11`, Kraft sum `1.0`), and `16` Huffman bitmasks. | Confirms the numbers and pointers stored in the binary tables, not unreached function bodies or whether a function has callers elsewhere in the image. |
| **Read from the code** | Read from the machine instructions without runtime capture or emulation: `50` unexercised in-game client-to-server rows, `87` uncaptured in-game server-to-client rows (plus `0x7A`'s client handler and nine secondary server builders), unreached refusal arms (`0xB4` reasons `0x01` to `0x1A`, `8` KiB `.d2s` upload cap, zero-remainder `0x6C` trailing chunk, `0xB3` send-failure drop), the `3`-batch multiplayer flush cap and `5,000` ms keepalive, non-zero word-swapped `0x4F` parameters, Classic join `mode_const1`, dead opcodes (`0x6A`, `0x6E`, `0x6F`, `0xB1`, `0xB2`, `0xAF 0x81`), and static scan claims such as zero UDP sockets or unread table columns. | No runtime session or emulation has cross-checked these paths yet. |
| **Unknown or out of scope** | Listed under [What is not known yet](#what-is-not-known-yet) ([messages.md § Open questions](../specs/net/messages.md#open-questions)). | Outside single-client capture or excluded by project scope. |

**Counts.** All session and table counts match the spec versions dated in this page's front matter; if either spec moves
later, the spec wins.

## The two pipelines

Client requests and server updates travel through asymmetric pipelines ([net overview § Data flow](../specs/net/README.md#data-flow),
[messages.md § A](../specs/net/messages.md#a-client-to-server-sizing-framing-drain-and-dispatch),
[messages.md § C](../specs/net/messages.md#c-server-to-client-batching-flushing-framing-and-two-stage-client-dispatch)):
inbound requests are framed one message at a time and drained **between** server ticks under a single player-mode gate,
whereas outbound updates are packed into **`512`-byte batches**, flushed after the tick, split back into individual
messages on the client, and dispatched in **two stages** — immediately for game, stat, item, and quest state, or queued
onto the target client unit (`26`-byte slot stride) for unit movement, actions, and hits.

```mermaid
flowchart TD
  subgraph C2S ["Client to server (0x00 to 0x66)"]
    c_in["Inbound client bytes"] --> s_fr["Server framer and sizer<br/>(103 in-game slots, cap 516 B)"]
    s_fr -->|"0x01 to 0x66"| q1["Server queue 1 (FIFO)"]
    q1 --> dr["Between-tick drain (512 B pop:<br/>4 B client ID + at most 508 B payload)"]
    dr --> s_dp["Server packet dispatch<br/>(85 alive, 5 mode-exempt, 1 dead-only)"]
    s_dp --> s_own["Owning server subsystems"]
  end
  subgraph S2C ["Server to client (0x00 to 0xAE)"]
    s_bld["Server packet builders"] --> bq["Per-client batch nodes<br/>(520 B node, 512 B payload cap)"]
    bq --> fl["Per-frame or leave flush<br/>(all batches locally, 3-batch cap in multiplayer)"]
    fl --> c_fr["Client loopback or stream framer<br/>(175 in-game slots, cap 516 B)"]
    c_fr -->|"0x00 to 0xAE"| gq["Client in-game FIFO queue"]
    gq --> st1["Stage 1: immediate client handler"]
    st1 -->|"14 active unit opcodes (26 B slot stride)"| st2["Stage 2: per-unit tick handler"]
  end
```

### Client-to-server sizing, framing, drain and mode gate

Every inbound byte buffer passes four steps before reaching game logic
([messages.md § A](../specs/net/messages.md#a-client-to-server-sizing-framing-drain-and-dispatch),
[§ Constants](../specs/net/messages.md#constants)):

1. **Sizing (`103` in-game slots `0x00` to `0x66` inside a `113`-entry table `0x00` to `0x70`).** Verified against the
   binary tables, the `103` in-game size entries split into **`87` fixed byte counts** (taking values `1`, `3`, `5`,
   `6`, `7`, `9`, `13`, or `17` bytes), **`3` variable-length `-1` entries** (`0x14`, `0x15`, and `0x66`), and
   **`13` disabled `0` entries** (the `12` empty dispatch slots plus stub `0x2C`), followed by `10` pre-game entries
   `0x67` to `0x70` (`46, 37, 1, 1, 1, -1, 13, 1, 0, 1`). Captured in play, `238` sizer calls across fixed rules and
   `0x15` matched with `0` mismatches. Read from the code, the sizer also returns `16` bytes for host-control opcode
   `0xFF`, returns `(0, 0)` for any other opcode `0x71` or above and for `0`-sized slots, computes `0x14` and `0x15`
   lengths by scanning two NUL-terminated strings starting at byte `3` and adding a **signed** 8-bit `extra_len` byte
   (`L0 + L1 + 6 + extra`), sizes `0x66` as `3 + payload_len` after clamping any 16-bit `payload_len` above `509` down
   to `0` (`3` to `512` bytes), and sizes pre-game `0x6C` as `buf[1] + 7`.
2. **Framing and queue routing (`516`-byte frame cap).** Bytes arrive from a local push (captured in play) or from a
   remote network stream (read from the code). Captured in play, the framer routes `0x01` to `0x66` to **in-game server
   queue 1** (`178` packets) and `0x67` to `0x70` to **pre-game/system queue 0** (`60` packets). Read from the code, it
   routes `0xFF` to host queue 2 (code `0`), waits or drops when the sizer returns `0` or fewer bytes are available than
   the framed length (code `3`), and returns **disconnect code `4`** whenever the opcode exceeds `0x70` (other than
   `0xFF`) or the unsigned 16-bit framed length exceeds **`516` bytes** (`0x0204`) — including when a crafted negative
   `extra_len` on `0x14` or `0x15` drives the signed total below zero so its unsigned 16-bit truncation wraps into
   `0xFF80` to `0xFFFF` (a signed total of `0` instead returns `0` from the sizer, hitting code `3`).
3. **Between-tick queue-1 drain and the `508`-byte payload clip.** Between server frames
   ([the server frame](server-frame.md)), the drain empties queue 0, then queue 1, then queue 2; for each queue-1
   packet it locks the client's game, updates the client's last-message timestamp, looks up the player unit (unit type
   `0`), and calls the in-game dispatcher before unlocking the game (captured in play). Read from the code, if the
   client belongs to no game the packet is dropped, the drain pops each queue-1 node into a **`512`-byte stack buffer**
   (`4` bytes of `client_id` plus at most **`508` payload bytes**) while still passing the unclipped node length to the
   handler, and the wrapper discards the handler's `0` to `3` return code (unlike pre-game queue-0 dispatch). Because
   fixed requests are at most `17` bytes and `0x14` rejects lengths above `275`, only an overlong `0x15` (`509` to
   `516` bytes) or a `512`-byte `0x66` packet loses its trailing `1` to `8` bytes at byte `508` (read from the code).
4. **Mode-gated dispatch (`12` empty slots, `91` distinct handlers) and the unread table flag.** Verified against the
   binary tables, the `103`-row server dispatch table (`0x00` to `0x66`, storing `{handler, flag}` per slot) contains
   **`12` empty (`NULL`) slots** (`0x00`, `0x2B`, `0x4A`, `0x4E`, `0x55` to `0x57`, `0x5A` to `0x5C`, `0x64`, `0x65`)
   and **`91` distinct handler addresses** (`82` multi-instruction handlers, `5` two-instruction stubs returning `3`,
   and `4` two-instruction no-op stubs returning `0`; stub bodies read from the code). Emulated across all `103` slots
   up to the operating-system code-pointer check:
   - opcode `0x00`, any opcode `0x67` or above, and all `12` empty slots return `3`;
   - **`5` mode-exempt opcodes** (`0x14` overhead chat, `0x15` chat, `0x3C` skill select, `0x43` no-op stub, and `0x66`
     legacy client-reply stub) skip the player-mode check;
   - **`1` dead-only opcode** (`0x41` resurrect) runs only when the player is dead (`mode 0x11`), else returning `0`
     (live dispatch while dead stays read from the code);
   - the remaining **`85` alive-gated handlers** refuse with `0` — consuming **`0` random [draws](../glossary.md)** —
     whenever the player is dying (`mode 0`), dead (`mode 0x11`), or in town-portal transition state `54`.
   Captured in play, `46` distinct handlers were entered and returned `0` (including mode-exempt `0x15` and `0x3C`,
   plus `0x4F` in an earlier cube session). Read from the code, after the mode gate the dispatcher checks the handler
   address with the operating system (halting on a bad code pointer) and refreshes a performance counter when the game's
   dispatch count exceeds `1`, while the table's second 32-bit column (`flag`: `49` zeros and `54` ones) has **zero
   readers** anywhere in the program.

### Server-to-client batching, flushing, framing and two-stage client dispatch

Outbound updates cross five stages from a server subsystem to a client unit
([messages.md § C](../specs/net/messages.md#c-server-to-client-batching-flushing-framing-and-two-stage-client-dispatch),
[§ D](../specs/net/messages.md#d-complete-s2c-message-catalogue-0x000xae-175-slots)):

1. **`512`-byte batch packing.** Server builders append packets to a target client's batch chain (`2,482` live calls
   with `0` null-client writes across `79` builders, producing `697` flushed in-game batches of at most `512` bytes,
   captured in play). Read from the code, `130` call sites across `120` distinct server builder routines (covering
   `128` opcodes) pack bytes into `520`-byte (`0x208`) batch nodes (`4`-byte used count, `512`-byte payload array,
   `4`-byte `next` pointer), allocating a fresh node whenever `used + len` exceeds `512` bytes (or flushing above
   `510` bytes), with no guard if a single call ever passed `len > 512`.
2. **Flushing, batch limits, keepalive and direct sends.** At each per-frame flush or client-leave teardown, active
   clients (state `4`) send their completed batches and recycle the batch nodes: in single player (`gameType 0`), all
   queued batches drain without a per-tick cap (captured in play). Read from the code, before draining batches the flush
   first emits an optional `0x16` multi-unit coordinate packet when the `"PlayerPos"` registry flag is non-zero, next
   queues a 1-byte `0x02` keepalive when at least **`5,000` ms** (`0x1388`) have passed since the client's last flush,
   and in open or TCP/IP multiplayer (`gameType` `1` or `2`, when `forceAll` is `0`) stops after **`3` batches
   (`1,536` bytes)** per flush. System messages `0xAF` (`3` batches captured in play) and `0xB0` (`1` batch captured in
   play), together with abnormal-exit `0x06` and `0xB2` to `0xB4` (read from the code), send directly without batching.
3. **Loopback versus stream framing (`175` in-game slots `0x00` to `0xAE`).** Verified against the binary tables, the
   `175` in-game entries of the `181`-entry client sizer table (`0x00` to `0xB4`, where system `0xAF` to `0xB4` are
   `-1, 1, 0, 53, -1, 5`) split into **`126` fixed lengths** (`1` to `103` bytes), **`12` variable-length `-1` rules**
   (`0x16`, `0x26`, `0x3E`, `0x5B`, `0x94`, `0x9C`, `0x9D`, `0xA6`, `0xA8`, `0xAA`, `0xAC`, `0xAE`, plus system `0xAF`
   and `0xB3` in a 14-case switch), and **`37` disabled `0` entries**, agreeing **`138` for `138`** on every enabled
   in-game slot with the `175`-row client handler table (`2` disabled rows differ: `0x17` carries handler size `-1`
   with no sizer switch arm, and `0x80` carries `{NULL, 4, NULL}`; table values verified against the binary tables,
   unreachable status read from the code). Captured in play across `701` local loopback batches (`3,732` client sizer
   calls, `0` mismatches across `78` fixed and `10` variable opcodes; `0x16`, `0xA6`, `0xAE`, `0xB3`, false returns,
   remote stream framing, and the `> 516`-byte frame break stay read from the code), the framer slices each batch into
   `528`-byte queue nodes, routing `0x00` to `0xAE` onto the client in-game queue and `0xAF` to `0xB4` onto the client
   system queue.
4. **Two-stage client dispatch (Stage 1 immediate versus Stage 2 per-unit deferred).** Verified against the binary
   tables, the `175` client handler rows reference `127` distinct functions (`107` Stage-1 immediate handlers and `20`
   disjoint Stage-2 per-unit handlers). Across the `138` enabled slots, `121` are active server-sent opcodes (`106`
   Stage-1 immediate, **`14` Stage-2 deferred** — `0x0C` to `0x10`, `0x4C`, `0x4D`, and `0x67` to `0x6D`, all with a
   no-op Stage-1 slot — and `1` immediate `0x00` no-op), alongside `4` uncalled server-builder opcodes and `13` client
   no-op stubs (`8` immediate and `5` 1-byte deferred `0x6E` to `0x72`; uncalled and stub status read from the code).
   Captured in play across `2,562` Stage-1 dispatches and `469` of `469` Stage-2 dispatches (`11` deferred opcodes met,
   `0` mismatches):
   - **Stage 1 (client frame queue drain):** sizes each packet; when the row has a Stage-2 handler, extracts the target
     unit (`unit_type = 1` and 32-bit GUID at byte `1` for `0x67` to `0x6D`, or `u8` type at byte `1` and 32-bit GUID
     at byte `2` otherwise), looks up that client unit, and pushes a copy into the unit's deferred array (**`26`-byte
     slot stride**, computed as `max(deferred size) + 5 = 21 + 5` and grown by `5` slots at a time; skipping missing
     units, fatal size assertions, and a vestigial 4-case pre-switch on `0x0D`, `0x18`, `0x95`, `0x96` that writes
     unread locals are read from the code), then invokes the Stage-1 handler.
   - **Stage 2 (client unit tick):** during each active client unit's tick, walks its queued `26`-byte slots in order,
     invokes the Stage-2 handler `(unit, slot)`, zeroes the used slot bytes, and resets the unit's queue count to `0`.
5. **Local-server versus open-server symmetry.** Read from the code, **zero in-game server-to-client opcodes (`0x00` to
   `0xAE`) are built exclusively by the client-hosted local-server loop** (modes `0` and `1`) versus the open-server
   thread: both execute the same drain–tick–flush loop, zero server-to-client builders reside in the client module, and
   only system [`.d2s`](../glossary.md) save-stream `0xB3` (emitted in `gameType` `1` and `2`, while single player `0`
   saves directly to disk) and the `3`-batch flush cap branch on `gameType`, while networked play replaces local
   loopback framing with stream compression and the stream framer.

## Client-to-server requests (0x00 to 0x66)

The `103` slots of the client-to-server table (`46` captured in play, `7` emulated at their dispatch and entry gates,
and `50` read from the code; table entries verified against the binary tables) form the server simulation's entire
in-game input surface.
The table below groups all `103` slots into eight thematic families; for the complete 103-row opcode-by-opcode layout,
see [messages.md §§ B, B1](../specs/net/messages.md#b-complete-c2s-message-catalogue-0x000x66-103-slots) and
[§ B2](../specs/net/messages.md#b2-per-family-c2s-validation-refusal-rules-and-callee-hand-offs).

| Family | Opcodes (slots) | Sizes (bytes) | What it asks the server to do | Grounding |
|---|---|---|---|---|
| Movement and position sync | `0x01`–`0x04`, `0x53`, `0x54`, `0x5F` (`7`) | `1`, `5`, `9` | Walk or run to `(x, y)` or a unit (`0x01`–`0x04`), toggle walk/run mode (`0x53`, `0x54`), resync player position (`0x5F`) | `3` (`0x01`, `0x03`, `0x04`) captured in play; refusal arms and `4` (`0x02`, `0x53`, `0x54`, `0x5F`) read from the code |
| Skills, selection and hotkeys | `0x05`–`0x12`, `0x3C`, `0x51` (`16`) | `1`, `5`, `9` | Cast left/right skill at `(x, y)` or a unit with walk/hold variants (`0x05`–`0x11`), 1-byte no-op (`0x0B`), cancel Inferno channel (`0x12`), select hand skill (`0x3C`, mode-exempt), bind hotkey (`0x51`) | `6` (`0x05`, `0x07`, `0x0C`, `0x0F`, `0x3C`, `0x51`) captured in play; refusal arms and `10` others read from the code |
| World interaction, doors and containers | `0x13`, `0x16`, `0x3D`, `0x44` (`4`) | `5`, `9`, `13`, `17` | Interact with a unit (`0x13`), pick up a ground item to inventory or cursor (`0x16`), toggle a door (`0x3D`), place a quest item into an orifice/container (`0x44`) | `2` (`0x13`, `0x16`) captured in play and emulated at entry gates; `2` (`0x3D`, `0x44`) read from the code |
| Chat and voice phrases | `0x14`, `0x15`, `0x3F` (`3`) | `3`, `var` | Overhead chat bubble (`0x14`, mode-exempt, `4`–`275` B), room chat or whisper (`0x15`, mode-exempt, up to `516` B), character voice phrase `25`–`32` (`0x3F`) | `1` (`0x15` room chat) captured in play; whisper/refusal arms and `2` (`0x14`, `0x3F`) read from the code |
| Inventory, belt, equipment, item use, sockets and swap | `0x17`–`0x2A`, `0x60`, `0x63` (`22`) | `1`, `3`, `5`, `9`, `13`, `17` | Drop, place, pick, swap, stack, or belt-move items across [storage pages](../glossary.md) (`0x17`–`0x1F`, `0x21`–`0x25`, `0x63`), use inventory/belt/targeted items (`0x20`, `0x26`, `0x27`), socket (`0x28`), scroll-to-tome (`0x29`), item-to-cube (`0x2A`), swap weapons (`0x60`) | `16` captured in play (`12` also emulated at entry gates; refusal checks on `0x28`–`0x2A`, `0x60` read from the code); `6` (`0x1B`, `0x1E`, `0x22`, `0x23`, `0x27`, `0x63`) emulated at dispatch and entry gates |
| NPCs, vendors, repair, points, quests and travel | `0x2F`–`0x38`, `0x3A`, `0x3B`, `0x3E`, `0x40`, `0x41`, `0x48`, `0x49`, `0x4D`, `0x58`, `0x59` (`20`) | `1`, `3`, `5`, `9`, `13`, `17` | Start/cancel NPC talk (`0x2F`, `0x30`), quest speech (`0x31`), buy/sell/Cain/repair/hire/gamble/menu (`0x32`–`0x38`), spend stat/skill (`0x3A`, `0x3B`), quest item/data/seen (`0x3E`, `0x40`, `0x58`), resurrect (`0x41`, dead-only), act/waypoint/NPC travel & intro (`0x48`, `0x49`, `0x4D`, `0x59`) | `14` (`0x2F`–`0x33`, `0x35`, `0x37`, `0x38`, `0x3A`, `0x3B`, `0x40`, `0x49`, `0x58`, `0x59`) captured in play; refusal arms and `6` (`0x34`, `0x36`, `0x3E`, `0x41`, `0x48`, `0x4D`) read from the code |
| Hirelings, unit refresh, buttons, gold, party and dormant replace | `0x46`, `0x47`, `0x4B`, `0x4C`, `0x4F`, `0x50`, `0x5D`, `0x5E`, `0x61`, `0x62` (`10`) | `3`, `5`, `6`, `7`, `9`, `13` | Command or equip/feed/revive a mercenary (`0x46`, `0x47`, `0x61`, `0x62`), request unit resync (`0x4B`), dormant item transmogrify (`0x4C`), UI/trade/cube/stash button (`0x4F`), drop gold (`0x50`), party relation/button (`0x5D`, `0x5E`) | `4` (`0x4B`, `0x4F` button IDs, `0x50`, `0x61` also emulated) captured in play; `0x4F` word swap, `6` others, and refusals read from the code (`0x5D`/`0x5E` party callee emulated) |
| Empty slots and two-instruction stubs | `0x00`, `0x2B`–`0x2E`, `0x39`, `0x42`, `0x43`, `0x45`, `0x4A`, `0x4E`, `0x52`, `0x55`–`0x57`, `0x5A`–`0x5C`, `0x64`–`0x66` (`21`) | `0`, `1`, `3`, `5`, `9`, `var` | `12` null slots (`Len = 0`), `5` stubs returning `3` (`0x2C` with `Len = 0`, `0x2D`, `0x39`, `0x45`, `0x52`), and `4` no-op stubs returning `0` (`0x2E`, `0x42`, mode-exempt `0x43`, variable mode-exempt `0x66`) | All `21` table entries verified against the binary tables and emulated at the dispatch gate (`0x00` rejection emulated; `20` others unreached past the gate); `9` stub bodies and `0x66` length clamp read from the code |

### Shared validation checks and notable request quirks

Across the `82` multi-instruction handlers, common entry checks and several non-obvious wire layouts stand out
([messages.md §§ A5–A5a](../specs/net/messages.md#a-client-to-server-sizing-framing-drain-and-dispatch),
[§ B2](../specs/net/messages.md#b2-per-family-c2s-validation-refusal-rules-and-callee-hand-offs),
[§ E4](../specs/net/messages.md#e4-word-swapped-and-bit-packed-integer-fields-c2s-0x32-0x3a-0x3c-0x4f-0x51-and-s2c-0x7b),
[§ Reimplementation notes](../specs/net/messages.md#reimplementation-notes)):

- **Coordinate-distance, item-ownership, and `0..3` return-code convention.** Emulated as the code's map, the shared
  distance helper masks packet `x` and `y` to unsigned 16-bit integers, computes per-axis `|unitPos - coord|`, and
  flags coordinates beyond radius `10` (doors, NPC talk, ground/scroll reach) or `50` (movement, skills, unit lookups,
  NPC menus, containers); four shared item validators check cursor items (`mode 4`), stored inventory items (`mode 0`),
  owned inventory-or-cursor items, and belt items (`mode 2`). Read from the code, all `82` live handlers return `0`
  when handled or benignly ignored, `1` when a target unit is missing, unowned, or out of range, `2` on field-domain or
  state failure, and `3` on exact byte-length mismatch, disabled stub, Classic game (`bExpansion == 0`) on Expansion
  opcodes `0x60` to `0x62`, or active trade/party lock — and the queue-1 caller discards all four values. Note that
  `0x22` (`UnstackItem`, emulated at its entry gate) validates its stored item and then calls a stub returning `3`.
- **Chat two-string sizing, signed `extra_len`, and `0xFF` byte rejection (`0x14`, `0x15`).** Captured in play on `2`
  room-chat `0x15` packets (such as the 8-byte `"hi"` packet `15 01 00 68 69 00 00 00` in
  [messages.md § Example 4](../specs/net/messages.md#example-4-c2s-0x15-chatmessage-two-string--extra_len-sizing)),
  `0x15` ignores byte `1`, reads `style` at byte `2`, NUL-terminated `message` (`1` to `255` chars) at byte `3`,
  NUL-terminated `target` (`0` to `15` chars), and `extra_len` (`0` in stock play), broadcasting `S2C 0x26` when
  `target` is empty. Read from the code, `0x14` restricts total length to `4` to `275` bytes and arms overhead-chat
  timer event `6`, `0x15` sends whispers or `S2C 0x5A` absent/squelch banners when `target` is non-empty, the sizer
  sign-extends `extra_len` (wrapping negative totals into disconnect code `4`), and **both `0x14` and `0x15` reject any
  `0xFF` byte inside `message`** (`rc = 2`), so pre-1.10 `0xFF 0x63` overhead chat color escapes fail in 1.14d.
- **Narrow 1-byte equipment slot reads and unread trailing bytes (`0x1A`–`0x1E`, `0x26`, `0x31`, `0x33`, `0x35`,
  `0x49`).** Emulated on `0x1A` to `0x1E` and `0x26` (and captured in play on `0x1A`, `0x1C`, `0x1D`, `0x26`, `0x31`,
  `0x33`, `0x35`, `0x49`, accounting for all `70` unread client-to-server padding bytes in the three sessions): 9-byte
  `0x1A`, `0x1B`, `0x1D`, and `0x1E` read only a **single byte** (`u8 body_loc`, `1` to `10` or `4` to `5` on `0x1E`)
  at byte `5`, leaving bytes `6` to `8` unread, whereas 3-byte `0x1C` (`BodyToCursor`) reads a 16-bit `body_loc` at
  byte `1`. Likewise `0x26` leaves bytes `9` to `12` unread, and `0x31`, `0x33`, `0x35`, `0x49` (plus `0x36`, `0x44`,
  and `0x47`, read from the code) leave 2-byte or 4-byte padding slots unread.
- **Ignored unit-type dwords on NPC talk (`0x2F`, `0x30`).** Captured in play on 9-byte layout and `rc = 0` acceptance,
  and read from the code on the lookup call: both `NpcInit` (`0x2F`) and `NpcCancel` (`0x30`) ignore bytes `1` to `4`
  and hardcode monster unit type `1` when resolving `npc_guid` in the player's act.
- **Repair-all top bit at byte `13` and store tab word at byte `9` (`0x35`).** Captured in play, 17-byte `NpcRepair`
  carries the **repair-all flag in bit 31** (the top bit) of the 32-bit `repair_flags` field at byte `13` (`0` repairs
  one item; bit 31 set repairs all equipped items), rather than leaving byte `13` unused; read from the code, byte `9`
  is zero-extended as the 16-bit vendor `tab` (bytes `11` and `12` unread), not a repair-one boolean.
- **Swapped 16-bit parameter words on UI buttons (`0x4F`).** Captured in play for 7-byte cube
  [transmute](../glossary.md)/close (`0x17`, `0x18`) and player-trade buttons (`2, 3, 4, 7, 8` with zero parameter),
  `InteractButton` reads `u16 button_id` at byte `1`; **read from the code**, it builds its 32-bit `param` by shifting
  the 16-bit word at byte `3` into the **high** 16 bits and OR-ing the 16-bit word at byte `5` into the **low** 16 bits
  (`(u16_at_3 << 16) | u16_at_5`) — big-word order rather than a little-endian 32-bit integer — which governs non-zero
  trade gold offers (`button_id = 8`) and stash gold withdraw/deposit (`0x13`, `0x14`).
- **Bit-packed skill-hand, vendor-buy, and stat-spend fields (`0x32`, `0x3A`, `0x3C`, `0x51`).** Wire layouts captured
  in play, bit splits read from the code: `0x3C` packs `is_left` in bit 31 and `skill_id` in bits `0` to `30` of a
  32-bit word (with all 32 bits set in `owner_item_guid` for innate skills); `0x51` packs `is_left` in bit 15 and
  `skill_id` in bits `0` to `14` of a 16-bit word (`0x7FFF` unbinds, whereas `S2C 0x7B` masks `skill_id` with `0x0FFF`);
  `0x32` packs `fill_stack` in bit 31, `tab` in bits `16` to `30`, and `buy_mode` in bits `0` to `15`; and `0x3A` spends
  `pkt[2] + 1` stat points (`1` to `100`) in a loop.
- **Quest-log-seen bit `12` (`0x58`), dormant item replacement (`0x4C`), position-spam RNG draw (`0x5F`), and disabled
  `0x64`.** Captured in play (`56` packets across two runs; `quest_id >= 42` refusal read from the code), 3-byte `0x58`
  sets quest **bit `12`** ("seen in the quest log"), never bit `0` ("completed"). Read from the code, 5-byte `0x4C` is
  a dormant stored-item replacement handler driven by `Misc.txt` `Transmogrify` / `TMogType` columns (drawing once on
  the player's [seed](../glossary.md) and queuing `S2C 0x3F`), **not** Charsi imbue, Larzuk socket, or Anya personalize
  (all three route through `0x38` `NpcMenuAction` action `0`, captured in play); `0x5F` draws once on the player's seed
  in single player only when spammed past a rate table inside distance `15` to `45`; clean game exit uses queue-0
  `0x69` (`0x66` has zero client emitters, read from the code); and `0x64` is disabled (`size 0`, null handler,
  verified against the binary tables).

## Server-to-client updates (0x00 to 0xAE)

The `175` in-game slots of the client packet table (`87` captured in play end to end through client dispatch, `1` more
— `0x7A` — captured in play at its server builder with its client handler read from the code, and `87` read from the
code; all `175` table entries verified against the binary tables) cover every update the server sends an active client.
The ten thematic families below partition all `175` slots; for the complete 175-row catalogue, see
[messages.md § D](../specs/net/messages.md#d-complete-s2c-message-catalogue-0x000xae-175-slots).

| Family | Opcodes (slots) | Dispatch stage | What it updates on the client | Grounding |
|---|---|---|---|---|
| Session, act load, rooms and light clock | `0x00`–`0x08`, `0x0B`, `0x53`, `0x5F`, `0x7E` (`13`) | `12` Stage-1 immediate + `0x00` no-op | Join flags/handshake/clear (`0x00`–`0x02`, `0x0B`, `0x5F`, `0x7E`), act [map seed](../glossary.md) and town load/unload/exit (`0x03`–`0x06`), [near-list](../glossary.md) room add/remove (`0x07`, `0x08`), act light clock (`0x53`) | All `13` captured in play (`0x02` `5,000` ms keepalive and `0x06` direct-exit secondary builders read from the code) |
| World unit and monster assignment or removal | `0x09`–`0x0A`, `0x11`, `0x15`, `0x16`, `0x51`, `0x57`, `0x59`, `0x74`, `0x81`, `0x92`, `0xAC` (`12`) | Stage-1 immediate | Spawn/assign warps (`0x09`), objects (`0x51`), players (`0x59`), corpses (`0x74`), mercenaries (`0x81`), monsters (`0xAC`) and unique enchants (`0x57`); remove/kill/reassign/batch coords (`0x0A`, `0x11`, `0x15`, `0x16`, `0x92`) | `7` (`0x0A`, `0x11`, `0x15`, `0x51`, `0x59`, `0x81`, `0xAC`) captured in play; `5` (`0x09`, `0x16`, `0x57`, `0x74`, `0x92`) read from the code |
| Stage-2 deferred unit motion, actions and hits | `0x0C`–`0x10`, `0x4C`, `0x4D`, `0x67`–`0x6D` (`14`) | Stage-2 per-unit (`26` B slot stride) | Monster hit (`0x0C`), player stop/move (`0x0D`, `0x0F`, `0x10`), object state (`0x0E`), unit skill cast on unit or `(x, y)` (`0x4C`, `0x4D`), monster move/mode/action/attack/stop (`0x67`–`0x6D`) | `11` captured in play (`469` Stage-2 dispatches; secondary builders on `0x4D`, `0x67`, `0x68` read from the code); `3` (`0x0F`, `0x10`, `0x6A`) read from the code |
| Player life, mana, stamina and walk bitstreams | `0x18`, `0x95`, `0x96` (`3`) | Stage-1 immediate | Per-frame LSB-first bit-packed life, mana, stamina, regen, subtile `(x, y)`, and 8-bit `(vx, vy)` sync (`15`, `13`, and `9` bytes) | All `3` (`90` packets) captured in play on bit widths and framing; fixed-point stat writes and `+128` velocity sign boundary read from the code |
| Player and mercenary stats and skills | `0x19`–`0x23`, `0x7B`, `0x94`, `0x9B`, `0x9E`–`0xA2` (`19`) | Stage-1 immediate | Gold/experience/base-stat deltas and sets (`0x19`–`0x20`), unit/item/active/hotkey/base skills (`0x21`–`0x23`, `0x7B`, `0x94`), dead-merc revive info (`0x9B`), mercenary stat sets and deltas (`0x9E`–`0xA2`) | `16` captured in play (secondary builders on `0x1D`, `0x1E`, `0xA0` read from the code); `3` (`0x19`, `0x20`, `0x9B`) read from the code |
| States, auras, summons, procs and missiles | `0x73`, `0x7A`, `0x98`–`0x9A`, `0xA3`, `0xA5`, `0xA7`–`0xAB` (`12`) | Stage-1 immediate | Server missile spawn (`0x73`), summon/pet add or remove (`0x7A`), evil-urn state word (`0x98`), proc-triggered skills (`0x99`, `0x9A`), aura/charge visuals (`0xA3`, `0xA5`), delayed/set/end/full states (`0xA7`–`0xAA`), NPC heal (`0xAB`) | `7` (`0x7A` server builder/layout with client handler read from the code, plus `0xA3`, `0xA7`–`0xAB`) captured in play; `5` (`0x73`, `0x98`–`0x9A`, `0xA5`) read from the code |
| Items, cursor, weapon switch and item-stat updates | `0x3E`, `0x3F`, `0x42`, `0x47`, `0x48`, `0x76`, `0x7C`, `0x7D`, `0x97`, `0x9C`, `0x9D` (`11`) | Stage-1 immediate | Bit-packed item stat (`0x3E`), stackable cursor spell (`0x3F`), clear cursor (`0x42`), relators (`0x47`, `0x48`), overfull (`0x76`), special scroll (`0x7C`), item flags (`0x7D`), weapon switch (`0x97`), world/owned item bitstreams (`0x9C`, `0x9D`) | `10` captured in play; `1` (`0x7D`) read from the code |
| Quests, NPCs, vendors, UI panels, portals and waypoints | `0x27`–`0x2A`, `0x2C`, `0x4E`–`0x50`, `0x52`, `0x58`, `0x5D`, `0x5E`, `0x60`–`0x63`, `0x82`, `0x89`, `0x8A`, `0x91`, `0xA4` (`21`) | Stage-1 immediate | NPC speech/quest records/trade result/sound (`0x27`–`0x2A`, `0x2C`), merc hire list (`0x4E`, `0x4F`), quest messages/log/ui/availability/events (`0x50`, `0x52`, `0x58`, `0x5D`, `0x5E`, `0x89`, `0x8A`, `0x91`, `0xA4`), portals/act/targetable/waypoints (`0x60`–`0x63`, `0x82`) | `12` (`0x27`–`0x2A`, `0x2C`, `0x50`, `0x52`, `0x5E`, `0x60`, `0x63`, `0x82`, `0x8A`) captured in play; `9` others read from the code |
| Chat, event banners, party, trade, roster and ping | `0x26`, `0x5A`–`0x5C`, `0x65`, `0x75`, `0x77`–`0x79`, `0x7F`, `0x8B`–`0x90` (`16`) | Stage-1 immediate | Chat (`0x26`), event banners (`0x5A`), roster join/leave (`0x5B`, `0x5C`), kill count (`0x65`), party info/loc/status/relations/corpse/coords (`0x75`, `0x7F`, `0x8B`–`0x8E`, `0x90`), trade UI/open/gold (`0x77`–`0x79`), pong (`0x8F`) | `9` (`0x26`, `0x5A`, `0x5B` empty guild strings, `0x65`, `0x75`, `0x77`, `0x7F`, `0x8D` broadcast, `0x8F`) captured in play; `7` others and `0x8D` single-send read from the code |
| Disabled slots, client no-op stubs and uncalled builders | `37` disabled (`Len = 0`), `13` client no-op stubs, `4` uncalled builders `0x40`, `0x93`, `0xA6`, `0xAE` (`54`) | `37` disabled, `8` no-op, `5` deferred stubs, `4` immediate | Rejected at sizer (`37` slots, including `0x17`/`0x80` table mismatches and `0x83`/`0x84`/`0x88` uncalled builders), `13` client `ret` stubs (`0x12`–`0x14`, `0x24`, `0x25`, `0x45`, `0x54`, `0x66`, `0x6E`–`0x72`), `4` uncalled builders (`0x40`, `0x93`, `0xA6`, `0xAE`) | All `54` table entries verified against the binary tables; `0`-caller status, unreachable/stub bodies, and `0x6E`–`0x72` overread read from the code |

### Notable server updates and wire quirks

Several server-to-client messages depart from older community packet tables or carry subtle lifecycle rules
([messages.md § C](../specs/net/messages.md#c-server-to-client-batching-flushing-framing-and-two-stage-client-dispatch),
[§ D](../specs/net/messages.md#d-complete-s2c-message-catalogue-0x000xae-175-slots),
[§ Example 3](../specs/net/messages.md#example-3-s2c-0x0c-npcgethit-stage-1-enqueue--stage-2-cdu-per-unit-dispatch),
[§ Reimplementation notes](../specs/net/messages.md#reimplementation-notes)):

- **Stage-2 deferred monster hit and attack fields (`0x0C`, `0x6B`, `0x6C`).** Captured in play (`469` Stage-2
  dispatches), 9-byte `0x0C` (`NpcGetHit`, walked in
  [messages.md § Example 3](../specs/net/messages.md#example-3-s2c-0x0c-npcgethit-stage-1-enqueue--stage-2-cdu-per-unit-dispatch))
  queues onto monster `unit_guid` (`unit_type = 1`) in Stage 1 and unpacks three distinct bytes in Stage 2: `anim_mode`
  at byte `6`, `hit_class` at byte `7`, and `life_and_flag` at byte `8` (scaling monster life out of `128`). Similarly,
  16-byte `0x6B` (`NpcActionXY`) and `0x6C` (`NpcAttackTarget`) write and read live target coordinates or target
  `type`/`guid`, hit flag, and current `(x, y)` across bytes `5` to `15`, not padding.
- **Full experience overwrite versus additive deltas (`0x1A`, `0x1B`, `0x1C`) and 16-bit revive cost read (`0x9B`).**
  Captured in play, 2-byte `0x1A` (`u8`) and 3-byte `0x1B` (`u16`) **add** positive experience deltas to stat `13`,
  whereas 5-byte `0x1C` (`u32`) **overwrites** the player's total experience stat (`>= 65,536` gain, negative death
  loss, or initial join sync — treating `0x1C` as an additive delta doubles experience on resync). Read from the code,
  7-byte `0x9B` (`MercDeadInfo`) writes a 32-bit resurrection cost at byte `3` on the server while the client reads only
  the **low 16-bit word** (bytes `5` and `6` unread; stock revive costs cap at `50,000`).
- **Roster packet with legacy guild strings (`0x5B`), party location versus far automap coordinates (`0x7F`, `0x90`),
  and 32-byte zeroed pong (`0x8F`).** Captured in play (`3` 36-byte packets), variable-length `0x5B` (`PlayerInGame`,
  length `u16` at byte `1`) writes a 34-byte header ending with `u16 guild_flags` at byte `32`, followed at byte `34` by
  NUL-terminated `guild_tag` (at most `3` characters) and `guild_name` (at most `27` characters) copied from legacy
  client fields — both empty in single-player and TCP/IP games (non-empty guild strings read from the code). Periodic
  party sync emits 10-byte `0x7F` (`is_player`, `life_pct`, `unit_guid`, `level_id` when life percentage or level
  changes, captured in play) and, read from the code, 13-byte `0x90` (`unit_guid, x, y`) only for party players whose
  edge distance exceeds **`50` subtiles**. Captured in play (`53` packets), 33-byte `0x8F` (`Pong`) zeroes all **`32`
  payload bytes** in 1.14d, and `0xAD` is disabled (`size 0`, verified against the binary tables).
- **Mercenary teardown queued after the final exit flush (`0x7A`).** Captured in play on *Save and Exit*, the server
  queues `0x05` (`UnloadComplete`) and `0x06` (`GameExitSuccess`), sends direct system `0xB0`, flushes `0x05` and `0x06`
  to the client, and **after** that final flush destroys the player's active [mercenary](../glossary.md) pet — queuing
  one 13-byte `0x7A` (`SummonAction`) packet that sits unflushed in the client's batch buffer when the client structure
  is freed (`2,563` queued packets versus `2,562` Stage-1 dispatches; `0x7A`'s client handler stays read from the code).
- **Uninitialized server stack bytes in unread padding slots (`0x21`, `0x22`, `0x2A`, `0x7E`) and dormant builders
  (`0x40`, `0x62`, `0xA6`, `0x6E`–`0x72`).** Captured in play (`1,091` unread server-to-client bytes across the three
  sessions), `0x21` (bytes `10` to `11`), `0x22` (bytes `2` and `10`), `0x2A` (bytes `3` to `6`), and `0x7E` (bytes `1`
  to `4`) emit **live non-zero uninitialized server stack bytes** on the wire inside slots the client handler never
  reads; decoders must ignore declared unread bytes rather than asserting zero padding. Read from the code, `0x62` marks
  a quest monster (`unit_type == 1`) targetable (byte `6` unread); uncalled `0x40` (`0` callers in 1.14d, superseded by
  18-byte `0x7D`) sets item flags when its `set_flag` dword is non-zero and clears when zero (opposite to community
  `bRemove` labels); uncalled `0xA6` patches `288`-byte `Runes.txt` rows in memory; and if a 1-byte `0x6E` to `0x72`
  deferred stub packet ever arrived, Stage 1 would read bytes `1` to `5` past the 1-byte frame to look up a unit.

## Bit-packed messages and wire oddities

Nine active server-to-client messages (`0x18`, `0x3E`, `0x95`, `0x96`, `0x9C`, `0x9D`, `0xA8`, `0xAA`, `0xAC`) pack
fields at the bit level using the engine's **LSB-first** bit writer and unsigned bit reader
([messages.md § E](../specs/net/messages.md#e-bit-packed-and-variable-length-wire-codecs), captured in play): bit `0`
of each field sits at bit `(bitPos mod 8)` of byte `(bitPos ÷ 8)`, advancing `bitPos` by the field's bit width and
leaving unused high bits of the final byte zeroed.

### `0x3E` (`UpdateItemStat`): 7-to-16-byte bitstream inside a fixed 34-byte write

Captured in play (`3` calls in the three-session run; non-quantity add-versus-set `flag` handling and `stat_param > 0`
branches above `7` bytes read from the code), `0x3E` updates a single stat (such as stack quantity, durability, or
charges) on an owned item ([messages.md § E1](../specs/net/messages.md#e1-bitwritevaru32-and-s2c-0x3e-updateitemstat-34-byte-queue-write)):

```mermaid
flowchart LR
  hdr["Header (2 B):<br/>byte 0 = 0x3E<br/>byte 1 = pkt_len (7 to 16)"] --> bits["5 LSB-first bitfields at byte 2 (28 to 110 bits):<br/>1. item_guid (1+8, 2+16, or 2+32 b)<br/>2. flag (1 b)   3. stat_id (9 b)<br/>4. value (1+8, 2+16, or 2+32 b)<br/>5. stat_param (1+8 or 1+16 b)"]
  bits --> tail["Zero tail bytes pkt_len to 33:<br/>server always queues 34 B -> client frames<br/>(34 - pkt_len) trailing 1-byte 0x00 no-op packets"]
```

- **Variable-width unsigned integers (`1+8`, `2+16`, `2+32` bits).** `item_guid` and `value` use a 1- or 2-bit LSB-first
  width prefix: bit `0` promotes to an `8`-bit value (`9` bits total); bits `1` then `0` promote to a `16`-bit value
  (`18` bits total); bits `1` then `1` promote to a `32`-bit value (`34` bits total). Field `5` (`stat_param`) uses a
  1-bit prefix: `0` for `8` bits (`< 256`, `9` bits total) or `1` for `16` bits (`17` bits total).
- **Why one `0x3E` write produces `19` to `28` client packets.** After zeroing a `34`-byte (`0x22`) stack buffer and
  packing the `5` bitfields (`4` to `14` bytes), the server writes the true length `pkt_len = bit_bytes + 2` (`7` to
  `16`) into byte `1` — and then **always pushes all `34` bytes** to the client batch queue. Because the client sizer
  frames `pkt[1]` bytes (`7` to `16`) for `0x3E` and `1` byte for `0x00` (`GameLoading`, a Stage-1 no-op), the remaining
  `34 - pkt[1]` (`18` to `27`) zero bytes frame cleanly as **`18` to `27` separate 1-byte `0x00` no-op packets** (`3`
  7-byte `0x3E` writes produced `3` `0x3E` packets plus `81` = `3 × 27` trailing `0x00` packets in play). Framing `0x3E`
  as a fixed 34-byte message would swallow `18` to `27` bytes of real traffic from any sender that omits the zero tail,
  while stripping the 34-byte write changes local batch boundaries.

**Worked example — Tome of Identify quantity `10` to `11`** ([messages.md § Example 1](../specs/net/messages.md#example-1-s2c-0x3e-updateitemstat-34-byte-write--7-byte-packet--27-0x00-packets),
captured in play): after `0x29` (`ScrollToTome`) added a scroll to Tome GUID `10`, the server queued `34` bytes:
`3e 07 14 1a b1 00 00` followed by `27` `0x00` bytes. Byte `1` (`0x07`) frames `5` bitstream bytes (`40` bits) at byte
`2`:

| Bit range at byte `2` | LSB-first bits | Field | Decoded meaning |
|---|---|---|---|
| `0` | `0` | `item_guid` prefix | `0` -> 8-bit `item_guid` |
| `1..8` | `00001010` (`0x0A`) | `item_guid` | GUID `10` |
| `9` | `1` | `flag` | `1` |
| `10..18` | `001000110` (`0x046`) | `stat_id` (`9` bits) | stat `70` (`quantity`) |
| `19` | `0` | `value` prefix | `0` -> 8-bit `value` |
| `20..27` | `00001011` (`0x0B`) | `value` | quantity `11` |
| `28` | `0` | `stat_param` prefix | `0` -> 8-bit `stat_param` |
| `29..36` | `00000000` (`0x00`) | `stat_param` | `0` |
| `37..39` | `000` | byte-align pad | `0` (`7` framed bytes + `27` trailing `1`-byte `0x00` packets = `28` Stage-1 dispatches) |

### `0x18`, `0x95` and `0x96`: unaligned player-sync bitstreams and the `+128` velocity edge

Every frame that a player's life, mana, stamina, regeneration, or position needs syncing, the server picks one of three
fixed-size unaligned bitstreams ([messages.md § E2](../specs/net/messages.md#e2-player-life-mana-stamina-and-walk-verify-bitstreams-s2c-0x18-0x95-0x96)):
**`0x18`** (`15` bytes = `120` bits, full sync with 7-bit life and mana regen), **`0x95`** (`13` bytes = `104` bits,
omitting the two 7-bit regen fields when regen is unchanged), or **`0x96`** (`9` bytes = `72` bits, omitting life, mana,
and regen when only stamina and walk position need verification).

```mermaid
packet-beta
  0-7: "op = 0x18 (8b)"
  8-22: "life whole pts (15b)"
  23-37: "mana whole pts (15b)"
  38-52: "stamina whole pts (15b)"
  53-59: "hp_regen (7b)"
  60-66: "mp_regen (7b)"
  67-82: "x subtile (16b)"
  83-98: "y subtile (16b)"
  99-106: "vx_raw (8b)"
  107-114: "vy_raw (8b)"
  115-119: "pad = 0 (5b)"
```

Bit widths and live framing across `90` packets (`2` of `0x18`, `75` of `0x95`, `13` of `0x96`, leaving `5`, `3`, and
`1` trailing zero pad bits) are captured in play. Read from the code, the client shifts the 15-bit life, mana, and
stamina integers (`0` to `32,767` whole points) left by `8` into 24.8 fixed-point stats (`6`, `8`, and `10`), and
decodes 8-bit `vx_raw` and `vy_raw` with an **asymmetric sign boundary at `128` (`0x80`)**: values `0` through `128`
stay **`0` through `+128`** (`128` is `+128`, **not** `-128`!), while only `129` through `255` (`0x81` to `0xFF`)
subtract `256` to become `-127` through `-1`. Casting the raw byte to a signed two's-complement 8-bit integer flips the
sign at `128`.

**Worked example — 13-byte `0x95` (`PlayerLifeManaBits`)** ([messages.md § Example 2](../specs/net/messages.md#example-2-s2c-0x95-playerlifemanabits-104-bit-unpack-and-signed-velocity-decode),
raw bit unpack captured in play; fixed-point stat shifts and velocity sign rule read from the code): packet
`95 a0 0f fe 85 33 01 77 62 76 02 77 16` (`104` bits) unpacks as:

| Bit range | Width | Raw unsigned value | Decoded meaning |
|---|---:|---:|---|
| `0..7` | `8` | `0x95` | opcode `PlayerLifeManaBits` |
| `8..22` | `15` | `4,000` (`0x0FA0`) | whole life `4,000` (`4,000 << 8 = 1,024,000` fixed-point stat `6`) |
| `23..37` | `15` | `3,068` (`0x0BFC`) | whole mana `3,068` (`3,068 << 8 = 785,408` fixed-point stat `8`) |
| `38..52` | `15` | `1,230` (`0x04CE`) | whole stamina `1,230` (`1,230 << 8 = 314,880` fixed-point stat `10`) |
| `53..68` | `16` | `5,048` (`0x13B8`) | subtile `x = 5,048` |
| `69..84` | `16` | `5,043` (`0x13B3`) | subtile `y = 5,043` |
| `85..92` | `8` | `184` (`0xB8 > 0x80`) | `vx = 184 - 256 = -72` |
| `93..100` | `8` | `179` (`0xB3 > 0x80`) | `vy = 179 - 256 = -77` |
| `101..103` | `3` | `0` | trailing zero pad bits |

### Other variable-length payloads (`0x16`, `0x26`, `0x94`, `0x9C`, `0x9D`, `0xA8`, `0xAA`, `0xAC`)

The remaining variable-length server-to-client messages combine explicit byte-length headers or NUL scans with bit-packed
records ([messages.md § C3](../specs/net/messages.md#c-server-to-client-batching-flushing-framing-and-two-stage-client-dispatch),
[§ E3](../specs/net/messages.md#e3-variable-length-s2c-payloads-0x16-0x26-0x5b-0x94-0x9c-0x9d-0xa6-0xa8-0xaa-0xac-0xae)):

- **`0x16` (`MultipleUnitCoords`): `+13` length bias embedding `9` trailing zero pad bytes.** Read from the code, when
  the `"PlayerPos"` registry flag is non-zero, `0x16` packs `count` (`1` to `55`) 9-byte `{u8 unit_type, u32 unit_guid,
  u16 x, u16 y}` entries starting at byte `4` after `+1 u16 pkt_len` and `+3 u8 count`, yet computes **`pkt_len =
  9 × count + 13`** (`22` to `508` bytes) instead of `9 × count + 4` — embedding **`9` trailing zero pad bytes** inside
  every `0x16` frame. Because the client sizer advances by `u16` at byte `1` while the handler loops over `count`
  entries, omitting the `+9` bias desynchronizes the stream by `9` bytes.
- **`0x26` (`ChatMessage`) and `0x94` (`BaseSkillLevels`).** Captured in play, `0x26` (`2` packets of `23` and `37`
  bytes) carries a fixed 10-byte header followed at byte `10` by NUL-terminated `sender_name` and `message`
  (`12 + L0 + L1` bytes, with no `extra_len` tail), and `0x94` (`3` packets of `72` bytes = `22` skills) carries
  `+1 u8 count`, `+2 u32 player_guid`, and `count` 3-byte `{u16 skill_id, u8 base_level}` entries (`6 + 3 × count`
  bytes). Read from the code, the client sizer for `0x94` requires `avail >= 9` before returning `3 × (count + 2)`, so
  a 6-byte `0`-skill `0x94` packet sitting at the end of a buffer with fewer than `3` following bytes stalls framing.
- **`0x9C` (`WorldItemAction`) and `0x9D` (`OwnedItemAction`): item bitstreams shared with `.d2s` saves.** Captured in
  play (`244` `0x9C` packets of `20` to `40` bytes and `74` `0x9D` packets of `25` to `54` bytes), both store their
  total packet length in `u8` at byte `2`: `0x9C` places an 8-byte header (`action`, `pkt_len`, `category`, `item_guid`)
  before the item bitstream, and `0x9D` inserts `u8 owner_unit_type` + `u32 owner_unit_guid` for a 13-byte header. The
  trailing LSB-first item bitstream and its `511`-terminated (`0x1FF`) [property list](../glossary.md) use the same
  common and extended item serializer as [`.d2s` saves](saves.md) ([save/d2s § I](../specs/save/d2s.md#i-one-item)).
- **`0xA8` (`SetState`) and `0xAA` (`AddUnitStates`): `511`-terminated state stat lists.** Captured in play (`17` `0xA8`
  packets of `10` to `17` bytes and `67` `0xAA` packets of `10` to `12` bytes), both store total byte length in `u8` at
  byte `6` after `unit_type` and `unit_guid`. `0xA8` writes `u8 state_id` at byte `7` followed at byte `8` by an
  LSB-first stat list where each entry packs a `9`-bit `stat_id`, optional `Send Param Bits` parameter, and `Send Bits`
  value from `ItemStatCost.txt` ([game data](game-data.md)), terminated by `9`-bit sentinel **`511` (`0x1FF`)**; `0xAA`
  packs the unit's active-state bitmap and per-state `511`-terminated stat lists starting at byte `7` (multi-word state
  bitmaps and unexercised signed or parameterized stat rows stay read from the code).
- **`0xAC` (`AssignMonster`): spawn bitstream and 8-bit client name seed.** Captured in play (`64` packets of `14` to
  `25` bytes), `0xAC` writes a 13-byte header (`mon_guid`, `mon_class_id`, `x`, `y`, `life_pct_128`, and `u8 pkt_len` at
  byte `12`) followed at byte `13` by an LSB-first bitstream: a `4`-bit monster mode, optional `MonStats2.txt` component
  indices, and — when the monster carries special flags/modifiers or unit flag bit `9` — `1` bit each for boss flags
  `0x04`, `0x08`, `0x02`, `0x10`, `0x40`, a `16`-bit [superunique](../glossary.md) ID when `0x02` is set, the
  [unique mod](../glossary.md) IDs as bytes terminated by `0x00`, and the `16`-bit [name seed](../glossary.md) — of
  which the client keeps **only the low 8 bits**, seeding random unique monster names from `0` to `255` so at most `256`
  names can appear ([monsters](monsters.md); unexercised boss-flag and component branches stay read from the code).

## Offline LAN TCP/IP wire framing and port-4000 join handshake

When hosting or joining a local TCP/IP game on port `4000`, server-to-client batches pass through a static Huffman
compressor and a 1- or 2-byte outer length header, whereas client-to-server packets travel completely raw. Before
in-game message dispatch begins, host and joiner complete a pre-game handshake over TCP port `4000` that checks
reachability, enables compression, transfers the character's [`.d2s`](saves.md) file, and advances the client through
states `0` to `4` ([framing.md § Overview](../specs/net/framing.md#overview),
[§§ A–G](../specs/net/framing.md#a-static-huffman-table-construction-huffmaninit-and-huffmanbuildtables)).

### Server-to-client `0xF0` framing and static Huffman compression

Captured in play (`396` of `396` TCP frames, `12,170` wire bytes decompressing to `18,307` bytes, `0` errors) and
emulated (`87` of `87` cases):

- **Asymmetric wire transport.** On TCP port `4000`, only server-to-client traffic after the initial raw 2-byte
  `0xAF 0x01` handshake is length-framed and Huffman-compressed. Client-to-server traffic is never compressed and never
  length-framed (`3,854` raw client-to-server bytes across `99` packets captured in play). In single player, loopback
  mode bypasses both sockets and compression completely.
- **Outer length header switches at `0xF0` (`240`), not `0x80` (`128`).** Each compressed server-to-client batch (input
  at most `516` bytes) is prefixed with a total byte length inclusive of the header itself:
  - When `comp_len <= 238`, the server writes a **1-byte header** `comp_len + 1` (`2` to `239` wire bytes; `376` live
    frames captured in play).
  - When `comp_len >= 239`, the server writes a **2-byte big-endian header** `((total >> 8) | 0xF0), total & 0xFF`
    where `total = comp_len + 2` (`241` to `1,034` wire bytes; `17` live frames captured in play). Wire total `240` is
    never emitted.
- **Static 256-symbol canonical Huffman table (no EOS symbol).** Verified against the binary tables and emulated, the
  game stores `256` byte bit lengths (`1` to `11` bits, exact Kraft sum `1.0`) and `16` bitmasks `(1 << k) - 1`. At
  startup, the builder sorts all `256` symbols by descending bit length (breaking ties by ascending byte value) and
  assigns MSB-first canonical codewords starting at `0` for `0x2F` (`11` zero bits) up to `1` for `0x00` (`1` bit).
  There is **no** 257th end-of-stream symbol: the compressor zero-pads the final `1` to `7` low bits, and the
  decompressor terminates cleanly using the outer frame's byte length whenever adding the decoded symbol's length
  pushes its bit counter past `32` (`1` to `7` trailing zero bits align with `0x2F`'s 11-bit prefix and never emit a
  byte, whereas a corrupted trailing `1` bit emits a spurious `0x00`).
- **Why `02 5C` is `S2C 0x02`, not opcode `0x5C`.** Captured in play and emulated, 1-byte `S2C 0x02`
  (`GameLogonSuccess`) has the 6-bit codeword `010111` (`0x17`); zero-padded to one byte this is `0x5C`, and with its
  1-byte total-length header `0x02` the wire frame is `02 5C`.
- **Unreached edge paths (read from the code).** The `flags == 2` raw bypass (emulated as an I/O map), simulated-lag
  loopback mode `2`, malformed zero-length headers, and an unused `0xAF 0x81` custom-table client branch (which has an
  off-by-one bug reading nibbles from byte `1` instead of byte `2`) are never triggered by stock LAN TCP/IP play.

### Port-4000 listener, reachability probe, `.d2s` transfer and clean exit

Captured in play across host and joiner connections on `127.0.0.1:4000` (unreached refusal paths, dead opcodes, and
socket option flags read from the code):

1. **TCP port `4000` only and the joiner's empty reachability probe.** Read from the code, all five socket calls in the
   program create TCP sockets (zero UDP sockets) and the host listens on port `4000` with a backlog of `25` and a
   per-game cap of `8` clients. Captured in play, when a joiner enters the host IP and clicks OK, it opens an initial
   TCP connection to port `4000`, receives raw `0xAF 0x01`, sends **`0` bytes**, and immediately closes before showing
   character select; clicking OK on character select opens the actual join connection.
2. **Game creation (`0x67`), join (`0x68`), and immediate `.d2s` upload (`0x6C`).** After receiving raw `0xAF 0x01`
   (which turns on server-to-client Huffman decompression), the host sends 46-byte `C2S 0x67` (`CreateGame`, with LAN
   host `game_type = 2`) and a remote joiner sends 37-byte `C2S 0x68` (`JoinGame`, `game_token = 1`, `game_version =
   14`, Expansion `mode_const1 = 0xED5DCC50`, `mode_const2 = 0x91A519B6`; Classic `mode_const1 = 0x2185EDD6` read from
   the code). Immediately afterward — without waiting for `S2C 0x02` — both host and joiner upload their local `.d2s`
   file via `C2S 0x6C` in `255`-byte chunks plus a remainder chunk (for a `1,430`-byte save, six chunks
   `[255, 255, 255, 255, 255, 155]` matching the input `.d2s` files byte-for-byte in play). Each `0x6C` packet includes
   **1 trailing uninitialized stack pad byte** (`chunk_len + 7` bytes total); read from the code, a file whose length
   is an exact multiple of `255` still emits a trailing 7-byte packet with `chunk_len = 0`, and uploads of `8,192` bytes
   or larger are refused.
3. **Validation, `client->state` `0 → 1 → 2 → 3 → 4`, and `0xB4` refusals.** Accepting `0x67` or `0x68` creates the
   client (`state = 0`), queues `S2C 0x01` (`GameFlags`) and `0x00` (`GameLoading`), advances `state` to `1`, and
   queues `S2C 0x02` (`GameLogonSuccess`). On `0x02`, the client sends 1-byte `C2S 0x6B` (`EnterGame`); the server
   loads the uploaded `.d2s`, queues initial character state and `S2C 0x03` (`LoadAct`, `state = 2`), places the player
   and sends room/unit sync (`state = 3`), and on the next tick sends `S2C 0x04` (`LoadComplete`, `state = 4`),
   entering the in-game message loop. Read from the code, any pre-check or `.d2s` mismatch (bad token/version, full
   game, missing/corrupt save, Expansion/Classic or Hardcore/Softcore mismatch) replies with 5-byte `S2C 0xB4` carrying
   a refusal code (`1` to `26`, with code `22` unmapped and falling through to default error `9`) and closes the socket.
4. **Periodic and exit `.d2s` save-back (`0xB3`) and exact `0x69` leave wire order.** In LAN TCP/IP games, the host
   streams updated `.d2s` bytes back to each client via `S2C 0xB3` (`<= 255`-byte chunks, `chunk_len + 7` bytes):
   throttled during play (read from the code: 1 chunk per `6` flushes; `>= 3` send failures drop the client) and drained
   back-to-back on `C2S 0x69` (`LeaveGame`), matching both post-exit `.d2s` files byte-for-byte in play. Because
   `S2C 0x05` and `0x06` are buffered in the batch queue while `0xB3` and `0xB0` are sent directly before the final
   flush, the actual wire order on clean exit is **`S2C 0xB3` chunks → `S2C 0xB0` (`03 20 80`) → flushed `S2C 0x05 0x06`
   (`03 61 08`) → socket close** (captured in play; `100` ms pre-close delay and dead opcodes `0x6A`, `0x6E`, `0x6F`,
   `0xB1`, `0xB2` read from the code).

## What is not known yet

From [network overview § Open questions](../specs/net/README.md#open-questions) and
[messages.md § Open questions](../specs/net/messages.md#open-questions):

- **Unexercised multiplayer-only in-game messages.** While offline LAN TCP/IP stream framing, Huffman compression, and
  the port-4000 join/save-back handshake are captured in play, the `3`-batch per-flush multiplayer cap (`1,536`
  bytes/tick), the `5,000` ms `0x02` idle keepalive, non-zero word-swapped `0x4F` gold parameters on the wire, and
  unexercised multiplayer-only in-game resurrect, party, trade, hostility, corpse, and peer-motion wire packets (`0x41`,
  `0x5D`, `0x5E` client-to-server; `0x0F`, `0x10`, `0x20`, `0x74`, `0x78`, `0x79`, `0x8B`, `0x8C`, `0x8E`, `0x90`,
  `0x92` server-to-client) remain read from the code (alongside server-side trade sends observed in an earlier
  two-client trade session).
- **Two unreachable community forum threads.** Two community packet-documentation forum threads returned HTTP 403 during
  the 318-claim community cross-check and could not be read or compared.
- **Out-of-scope protocol layers.** Online realm and lobby protocols, account authentication, encryption, wall-clock
  arrival order, host-control queue-2 (`0xFF`), and anti-cheat payload internals (`0x66` client-to-server and `0xAE`
  server-to-client) lie outside project scope.
