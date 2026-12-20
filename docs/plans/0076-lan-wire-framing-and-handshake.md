# 0076 — LAN TCP/IP wire framing, Huffman stream compression and port-4000 pre-game handshake

> **Status:** in-progress (approved by owner, 2026-12-20; Phase 0 ADR-0042 accepted)
> **Created:** 2026-12-20
> **Owner skill(s):** human (Phase 0), archivist (Phase 1), reverser (Phases 2 and 3), spec-writer (Phase 4)
> **Related ADRs:** [0001-target-toolchain-evidence-sources](../adrs/0001-target-toolchain-evidence-sources.md), [0003-runtime-experiments](../adrs/0003-runtime-experiments.md), [0008-two-client-harness](../adrs/0008-two-client-harness.md), [0015-emulated-reproduction](../adrs/0015-emulated-reproduction.md), [0026-scope-in-game-message-layer](../adrs/0026-scope-in-game-message-layer.md), [0031-constants-of-the-code-image](../adrs/0031-constants-of-the-code-image.md), [0042-scope-lan-wire-framing-and-handshake](../adrs/0042-scope-lan-wire-framing-and-handshake.md)

## TL;DR

How are the in-game messages of [`net/messages`](../specs/net/messages.md) framed and Huffman-compressed over TCP port 4000 in an offline LAN TCP/IP game, and what pre-game handshake transfers the joining character's `.d2s` save and initialises the client before in-game opcode dispatch begins? Once [ADR-0042](../adrs/0042-scope-lan-wire-framing-and-handshake.md) is accepted, this plan extracts and surveys the static Huffman table under [ADR-0031](../adrs/0031-constants-of-the-code-image.md), traces and emulates the stream header, bit-level compressor/decompressor and TCP port-4000 pre-game join/save-transfer state machine in `Game.exe` (keeping Battle.net, realms, CD keys and auth strictly off-limits), verifies `0` unaccounted wire bytes on a two-client loopback capture ([ADR-0008](../adrs/0008-two-client-harness.md)), and delivers `docs/specs/net/framing.md` (row `net/framing`) plus an updated [`docs/wiki/messages.md`](../wiki/messages.md).

## Context

- **What already exists (`[C]`):**
  - [`net/messages`](../specs/net/messages.md) ([plan 0061](done/0061-message-catalogue.md)): all 103 C2S opcodes (`0x00..0x66`, `fn:sub_0054D750_SrvPacketDispatch@0x0054D750`) and 175 S2C opcodes (`0x00..0xAE`, `fn:sub_0045F7B0_CltPacketDispatch@0x0045F7B0`, `fn:sub_0052B920_CltPacketGetSize@0x0052B920`), plus `fn:sub_0053B280_ClientQueuePacket@0x0053B280` and `fn:sub_0052E320_ClientFlushPackets@0x0052E320`.
  - [`save/d2s`](../specs/save/d2s.md) ([plan 0013](done/0013-save-d2s-code.md)): `.d2s` layout, checksum, 8 KiB read cap and server join loader chain.
  - Two-client TCP/IP loopback harness ([ADR-0008](../adrs/0008-two-client-harness.md), [plan 0044](done/0044-multiplayer-branches.md)): host on slot 1, joiner on slot 2 over `127.0.0.1:4000` with port 4000 blocked on non-loopback interfaces.
- **Strict scope guard ([ADR-0042](../adrs/0042-scope-lan-wire-framing-and-handshake.md)):** local TCP/IP game hosting and joining only. Do **not** decompile or touch Battle.net (`gateways.txt`, `realms.bin`), CD-key checks, copy protection, account auth or Warden.
- **Research-map row & wiki owner:** adds row `net/framing` under Simulation in [`docs/specs/README.md`](../specs/README.md); wiki owner is [`docs/wiki/messages.md`](../wiki/messages.md).
- **Resources & budget:** Phases 1–2 need `0` harness slots (≤1 headless Ghidra `-Xmx3G` in Phase 2); Phase 3 uses slots 1 and 2 (`≤2` running games) for one short loopback join-and-leave session.

## Phases

### Phase 0 — Accept ADR-0042
- **Owner skill:** human
- **What:** owner accepts, amends or rejects [ADR-0042](../adrs/0042-scope-lan-wire-framing-and-handshake.md).
- **Done when:** ADR-0042 status is `accepted`.

### Phase 1 — Static Huffman table survey and stream codec scaffold
- **Owner skill:** archivist (after Phase 2 locates the table address if not yet in `re/symbols.csv`, or co-sequenced once the table symbol is named; no slot, no Ghidra)
- **What:** document `Game.exe`'s static network Huffman symbol table in `docs/tables/NetHuffmanTable.md` under [ADR-0031](../adrs/0031-constants-of-the-code-image.md) (with a gate survey verifying bit lengths, codewords and canonical tree properties against the pinned binary) and add stream framing / Huffman encode-decode commands and unit tests to `tools/netmsg.py`.
- **Outputs:** `docs/tables/NetHuffmanTable.md`, `docs/tables/README.md`, `tools/netmsg.py`, `tools/test_netmsg.py`, `tools/gate.py` + `tools/gate/baselines/` (if a new image-table survey is registered).
- **Done when:**
  - `NetHuffmanTable.md` documents all byte symbols' bit lengths and codewords (by exact rule where one holds, plus verified image table per ADR-0031) and passes a Tier A reader-lane review ([ADR-0027](../adrs/0027-archivist-reader-lanes-tier-a.md));
  - `tools/test_netmsg.py` round-trips arbitrary packet batches through the Python Huffman encoder/decoder and passes `tools/gate.py`.

### Phase 2 — Static reading and p-code emulation: wire header, Huffman codec and port-4000 join handshake
- **Owner skill:** reverser (static + p-code emulation under [ADR-0015](../adrs/0015-emulated-reproduction.md); one `workspace/ghidra-<tag>` `-Xmx3G`, no slot)
- **What:** trace and anchor (a) the outer stream header (1- or 2-byte length prefix rule), Huffman encoder and decoder called below `ClientFlushPackets` and the network receive thread, and single-player loopback bypass; and (b) the offline TCP port-4000 pre-game handshake from TCP accept through character `.d2s` chunk upload/validation, initial handshake opcodes, and hand-off into in-game queue drain (plus periodic/exit `.d2s` save-back packets). Cross-check any registered community wire-framing docs in `docs/sources.md` ([ADR-0007](../adrs/0007-fetched-leads-only.md)).
- **Outputs:** `docs/findings/net/0004-wire-framing-huffman.md`, `docs/findings/net/0005-lan-join-handshake.md`, `docs/findings/net/experiments.md` (emulated compressor/decompressor corpus matching `tools/netmsg.py` bit for bit), `re/symbols.csv`, `docs/sources.md` (if leads are fetched).
- **Done when:**
  - compressor, decompressor and header length encoder/decoder are named in `re/symbols.csv` and match `tools/netmsg.py` `[C]` under p-code emulation across edge lengths (0, 1, boundary `127`/`128` header switch, max `0x208` batch, all 256 byte values);
  - every pre-game TCP port-4000 opcode/chunk between connect, `.d2s` upload, join acceptance, in-game transition and save-back is catalogued `[I]` with validation and refusal branches, without touching any Battle.net or auth module;
  - `python3 -I tools/gate.py` is green.

### Phase 3 — Two-client loopback wire capture and bit-exact verification
- **Owner skill:** reverser (harness, slots 1 and 2 under [ADR-0008](../adrs/0008-two-client-harness.md))
- **What:** verify port 4000 is closed to non-loopback interfaces, host a local TCP/IP game on slot 1 and join from slot 2 over `127.0.0.1:4000`, capture raw TCP stream bytes (and boundary gdb lines) from connect through `.d2s` upload, 60 s of in-game play and clean save-and-exit, and decode 100 % of both TCP half-streams with `tools/netmsg.py`.
- **Outputs:** `docs/findings/net/0004-wire-framing-huffman.md` and `0005-lan-join-handshake.md` raises, `docs/findings/net/experiments.md` (`run:...` entry), `tools/netmsg.py` wire-stream checker.
- **Done when:** `tools/netmsg.py` decodes every byte of both directions (`C→S` and `S→C`) from first TCP byte to socket close with `0` framing errors, `0` Huffman bit-remainder mismatches and `0` unaccounted pre-game or in-game bytes (`[C]`), and slots 1 and 2 are cleanly stopped (`slots.py stop`).

### Phase 4 — Spec (`net/framing`), quirks harvest and wiki update
- **Owner skill:** spec-writer (no Ghidra, no slot)
- **What:** write `docs/specs/net/framing.md`, update [`docs/specs/net/README.md`](../specs/net/README.md), [`docs/specs/quirks/README.md`](../specs/quirks/README.md), [`docs/specs/README.md`](../specs/README.md) and [`README.md`](../../README.md), and add a plain-prose LAN framing & handshake section to [`docs/wiki/messages.md`](../wiki/messages.md).
- **Outputs:** `docs/specs/net/framing.md`, `docs/specs/net/README.md`, `docs/specs/quirks/README.md`, `docs/specs/README.md`, `docs/wiki/messages.md`, `README.md`.
- **Done when:**
  - a reimplementer can encode/decode the port-4000 TCP byte stream and complete a LAN TCP/IP join and `.d2s` transfer from `docs/specs/net/framing.md` + `net/messages.md` + `save/d2s.md` alone;
  - `tools/quirks.py check` and `tools/gate.py` are green (`0` errors, `W4` `0` warnings), and a **Tier A review** accepts both the spec and wiki update.

## Open questions

- Whether local TCP/IP port 4000 also serves a UDP broadcast or TCP game-status probe when a client opens the TCP/IP join screen, or connects directly on TCP port 4000 only (settled in Phase 2).
- How trailing padding bits in the final byte of a Huffman-compressed TCP frame are disambiguated from a concatenated second packet in the same `recv` buffer (settled in Phase 2 and verified live in Phase 3).

## Implementation log

_(lanes append dated entries as phases land: what was found, the confidence reached, surprises)_
