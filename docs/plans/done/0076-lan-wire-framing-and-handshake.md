# 0076 — LAN TCP/IP wire framing, Huffman stream compression and port-4000 pre-game handshake

> **Status:** done (closed 2026-12-20; Tier A review of `lane/s76p4` accepted with 0 fixes)
> **Created:** 2026-12-20
> **Owner skill(s):** human (Phase 0), archivist (Phase 1), reverser (Phases 2 and 3), spec-writer (Phase 4)
> **Related ADRs:** [0001-target-toolchain-evidence-sources](../../adrs/0001-target-toolchain-evidence-sources.md), [0003-runtime-experiments](../../adrs/0003-runtime-experiments.md), [0008-two-client-harness](../../adrs/0008-two-client-harness.md), [0015-emulated-reproduction](../../adrs/0015-emulated-reproduction.md), [0026-scope-in-game-message-layer](../../adrs/0026-scope-in-game-message-layer.md), [0031-constants-of-the-code-image](../../adrs/0031-constants-of-the-code-image.md), [0042-scope-lan-wire-framing-and-handshake](../../adrs/0042-scope-lan-wire-framing-and-handshake.md)

## TL;DR

How are the in-game messages of [`net/messages`](../../specs/net/messages.md) framed and Huffman-compressed over TCP port 4000 in an offline LAN TCP/IP game, and what pre-game handshake transfers the joining character's `.d2s` save and initialises the client before in-game opcode dispatch begins? Once [ADR-0042](../../adrs/0042-scope-lan-wire-framing-and-handshake.md) is accepted, this plan extracts and surveys the static Huffman table under [ADR-0031](../../adrs/0031-constants-of-the-code-image.md), traces and emulates the stream header, bit-level compressor/decompressor and TCP port-4000 pre-game join/save-transfer state machine in `Game.exe` (keeping Battle.net, realms, CD keys and auth strictly off-limits), verifies `0` unaccounted wire bytes on a two-client loopback capture ([ADR-0008](../../adrs/0008-two-client-harness.md)), and delivers `docs/specs/net/framing.md` (row `net/framing`) plus an updated [`docs/wiki/messages.md`](../../wiki/messages.md).

## Context

- **What already exists (`[C]`):**
  - [`net/messages`](../../specs/net/messages.md) ([plan 0061](0061-message-catalogue.md)): all 103 C2S opcodes (`0x00..0x66`, `fn:sub_0054D750_SrvPacketDispatch@0x0054D750`) and 175 S2C opcodes (`0x00..0xAE`, `fn:sub_0045F7B0_CltPacketDispatch@0x0045F7B0`, `fn:sub_0052B920_CltPacketGetSize@0x0052B920`), plus `fn:sub_0053B280_ClientQueuePacket@0x0053B280` and `fn:sub_0052E320_ClientFlushPackets@0x0052E320`.
  - [`save/d2s`](../../specs/save/d2s.md) ([plan 0013](0013-save-d2s-code.md)): `.d2s` layout, checksum, 8 KiB read cap and server join loader chain.
  - Two-client TCP/IP loopback harness ([ADR-0008](../../adrs/0008-two-client-harness.md), [plan 0044](0044-multiplayer-branches.md)): host on slot 1, joiner on slot 2 over `127.0.0.1:4000` with port 4000 blocked on non-loopback interfaces.
- **Strict scope guard ([ADR-0042](../../adrs/0042-scope-lan-wire-framing-and-handshake.md)):** local TCP/IP game hosting and joining only. Do **not** decompile or touch Battle.net (`gateways.txt`, `realms.bin`), CD-key checks, copy protection, account auth or Warden.
- **Research-map row & wiki owner:** adds row `net/framing` under Simulation in [`docs/specs/README.md`](../../specs/README.md); wiki owner is [`docs/wiki/messages.md`](../../wiki/messages.md).
- **Resources & budget:** Phases 1–2 need `0` harness slots (≤1 headless Ghidra `-Xmx3G` in Phase 2); Phase 3 uses slots 1 and 2 (`≤2` running games) for one short loopback join-and-leave session.

## Phases

### Phase 0 — Accept ADR-0042
- **Owner skill:** human
- **What:** owner accepts, amends or rejects [ADR-0042](../../adrs/0042-scope-lan-wire-framing-and-handshake.md).
- **Done when:** ADR-0042 status is `accepted`.

### Phase 1 — Static Huffman table survey and stream codec scaffold
- **Owner skill:** archivist (after Phase 2 locates the table address if not yet in `re/symbols.csv`, or co-sequenced once the table symbol is named; no slot, no Ghidra)
- **What:** document `Game.exe`'s static network Huffman symbol table in `docs/tables/NetHuffmanTable.md` under [ADR-0031](../../adrs/0031-constants-of-the-code-image.md) (with a gate survey verifying bit lengths, codewords and canonical tree properties against the pinned binary) and add stream framing / Huffman encode-decode commands and unit tests to `tools/netmsg.py`.
- **Outputs:** `docs/tables/NetHuffmanTable.md`, `docs/tables/README.md`, `tools/netmsg.py`, `tools/test_netmsg.py`, `tools/gate.py` + `tools/gate/baselines/` (if a new image-table survey is registered).
- **Done when:**
  - `NetHuffmanTable.md` documents all byte symbols' bit lengths and codewords (by exact rule where one holds, plus verified image table per ADR-0031) and passes a Tier A reader-lane review ([ADR-0027](../../adrs/0027-archivist-reader-lanes-tier-a.md));
  - `tools/test_netmsg.py` round-trips arbitrary packet batches through the Python Huffman encoder/decoder and passes `tools/gate.py`.

### Phase 2 — Static reading and p-code emulation: wire header, Huffman codec and port-4000 join handshake
- **Owner skill:** reverser (static + p-code emulation under [ADR-0015](../../adrs/0015-emulated-reproduction.md); one `workspace/ghidra-<tag>` `-Xmx3G`, no slot)
- **What:** trace and anchor (a) the outer stream header (1- or 2-byte length prefix rule), Huffman encoder and decoder called below `ClientFlushPackets` and the network receive thread, and single-player loopback bypass; and (b) the offline TCP port-4000 pre-game handshake from TCP accept through character `.d2s` chunk upload/validation, initial handshake opcodes, and hand-off into in-game queue drain (plus periodic/exit `.d2s` save-back packets). Cross-check any registered community wire-framing docs in `docs/sources.md` ([ADR-0007](../../adrs/0007-fetched-leads-only.md)).
- **Outputs:** `docs/findings/net/0004-wire-framing-huffman.md`, `docs/findings/net/0005-lan-join-handshake.md`, `docs/findings/net/experiments.md` (emulated compressor/decompressor corpus matching `tools/netmsg.py` bit for bit), `re/symbols.csv`, `docs/sources.md` (if leads are fetched).
- **Done when:**
  - compressor, decompressor and header length encoder/decoder are named in `re/symbols.csv` and match `tools/netmsg.py` `[C]` under p-code emulation across edge lengths (0, 1, boundary `127`/`128` header switch, max `0x208` batch, all 256 byte values);
  - every pre-game TCP port-4000 opcode/chunk between connect, `.d2s` upload, join acceptance, in-game transition and save-back is catalogued `[I]` with validation and refusal branches, without touching any Battle.net or auth module;
  - `python3 -I tools/gate.py` is green.

### Phase 3 — Two-client loopback wire capture and bit-exact verification
- **Owner skill:** reverser (harness, slots 1 and 2 under [ADR-0008](../../adrs/0008-two-client-harness.md))
- **What:** verify port 4000 is closed to non-loopback interfaces, host a local TCP/IP game on slot 1 and join from slot 2 over `127.0.0.1:4000`, capture raw TCP stream bytes (and boundary gdb lines) from connect through `.d2s` upload, 60 s of in-game play and clean save-and-exit, and decode 100 % of both TCP half-streams with `tools/netmsg.py`.
- **Outputs:** `docs/findings/net/0004-wire-framing-huffman.md` and `0005-lan-join-handshake.md` raises, `docs/findings/net/experiments.md` (`run:...` entry), `tools/netmsg.py` wire-stream checker.
- **Done when:** `tools/netmsg.py` decodes every byte of both directions (`C→S` and `S→C`) from first TCP byte to socket close with `0` framing errors, `0` Huffman bit-remainder mismatches and `0` unaccounted pre-game or in-game bytes (`[C]`), and slots 1 and 2 are cleanly stopped (`slots.py stop`).

### Phase 4 — Spec (`net/framing`), quirks harvest and wiki update
- **Owner skill:** spec-writer (no Ghidra, no slot)
- **What:** write `docs/specs/net/framing.md`, update [`docs/specs/net/README.md`](../../specs/net/README.md), [`docs/specs/quirks/README.md`](../../specs/quirks/README.md), [`docs/specs/README.md`](../../specs/README.md) and [`README.md`](../../../README.md), and add a plain-prose LAN framing & handshake section to [`docs/wiki/messages.md`](../../wiki/messages.md).
- **Outputs:** `docs/specs/net/framing.md`, `docs/specs/net/README.md`, `docs/specs/quirks/README.md`, `docs/specs/README.md`, `docs/wiki/messages.md`, `README.md`.
- **Done when:**
  - a reimplementer can encode/decode the port-4000 TCP byte stream and complete a LAN TCP/IP join and `.d2s` transfer from `docs/specs/net/framing.md` + `net/messages.md` + `save/d2s.md` alone;
  - `tools/quirks.py check` and `tools/gate.py` are green (`0` errors, `W4` `0` warnings), and a **Tier A review** accepts both the spec and wiki update.

## Open questions

- Whether local TCP/IP port 4000 also serves a UDP broadcast or TCP game-status probe when a client opens the TCP/IP join screen, or connects directly on TCP port 4000 only (settled in Phase 2).
- How trailing padding bits in the final byte of a Huffman-compressed TCP frame are disambiguated from a concatenated second packet in the same `recv` buffer (settled in Phase 2 and verified live in Phase 3).

## Implementation log

_(lanes append dated entries as phases land: what was found, the confidence reached, surprises)_

### 2026-12-20 — Phase 2: wire framing, Huffman codec emulation and port-4000 join handshake (`lane/r76p2`, `reverser`)

- **Delivered:** [net/0004](../../findings/net/0004-wire-framing-huffman.md) (wire framing & Huffman codec), [net/0005](../../findings/net/0005-lan-join-handshake.md) (offline TCP port-4000 LAN join handshake & `.d2s` transfer), `run:2026-12-20-net-huffman-emu` in [net/experiments.md](../../findings/net/experiments.md), `tools/net_huffman_emu.py`, and `56` new `I` symbols under `net/framing` in `re/symbols.csv`.
- **Static Huffman table for Phase 1 (`archivist`, ADR-0031):**
  - `data:g_NetHuffBitLens@0x007076C0` (`.data`, file offset `0x003076C0`, `256` B, `uint8_t[256]`, sha256 `409b652c5d606aff43b0930e26159fd141b6056398aadac2586b93b4e57ea369`): symbol bit lengths `1..11` (histogram `{1:1, 4:1, 6:5, 7:15, 8:14, 9:26, 10:86, 11:108}`, exact Kraft sum `1.0`). **Surprise:** there is **no 257th EOS/EOF symbol**; framing uses the outer length header (`in_len` bytes passed to `HuffmanDecompress`) to terminate decoding.
  - `data:g_NetHuffBitMasks@0x007077C0` (`.data`, file offset `0x003077C0`, `64` B, `uint32_t[16]`, sha256 `27c36b8c06c0271a973e583417426e79ba840e2d887711b48754eecca5504698`): `(1 << k) - 1`.
  - Startup builder `HuffmanInit@0x0040B0C0` → `HuffmanBuildTables@0x0040ADB0` populates `.bss` `g_NetHuffCodes@0x0075B6A0` (canonical descending-length codes, MSB-first; `0x00` = 1-bit `1₂`, `0x2F` = 11-bit `00000000000₂`, `0x02` = 6-bit `010111₂` → wire `02 5C`), `g_NetHuffDecPtrs@0x0075AFA0`, and 342-byte `g_NetHuffDecPool@0x0075B3A0`.
- **Wire header & emulation `[C]` (`run:2026-12-20-net-huffman-emu`, ADR-0015):**
  - **Surprise:** the 1-byte / 2-byte S2C outer header threshold is **`0xF0` (`240`)**, NOT `0x80` (`128`): `comp_len + 1 < 0xF0` (`comp_len <= 238`) emits 1 byte `comp_len + 1` (`2..239`); `comp_len + 1 >= 0xF0` (`comp_len >= 239`) emits 2 big-endian bytes `((total >> 8) | 0xF0), total & 0xFF` where `total = comp_len + 2` (`241..1034`; `240` is never emitted). C2S is never compressed or length-framed; S2C raw bypasses cover loopback (`NetIsLoopback`), `flags == 0 && pkt[0] == 0xAF` (`AF 01`), and `flags == 2`.
  - P-code emulation (`Ghidra 12.1.2`, `EmuBoundary.java`, seed `7602`, `r2` cross-checked) passed **87/87 cases**, `0` errors, `4,055` traced reads / `2,112` writes (`0` unaccounted), with `3` negative controls (`lsb_first=17`, `hdr_0x80=3`, `swapped_bitlen=15` mismatches), promoting the table build, codec, header framer, raw bypasses, and receive-loop frame parser to `[C]`.
- **Port-4000 LAN join handshake (`[I]`):** traced `FogSelectServerStart@0x006C3B50` (`force_select = 1`, `INADDR_ANY:4000`, `TCP_NODELAY`/`SO_KEEPALIVE`/`SO_REUSEADDR`/`FIONBIO`, `listen(25)`, max `8` clients), `CltConnectThread@0x0052A680`, all queue-0 C2S opcodes (`0x67..0x70`), system S2C opcodes (`0xAF..0xB4`), `.d2s` upload (`0x6C`, 255 B chunks + 1 uninitialized pad byte + trailing `rem == 0` chunk, 8 KiB server cap, sent immediately after `0x67`/`0x68` before `0x02`) and save-back (`0xB3`, 1 chunk / 6 flushes during play, drained on `0x69`), all `0xB4` refusal codes & client error map (`1..26`), `client->state` `0 → 1 → 2 → 3 → 4` hand-off, and clean `0x69` exit (`0x05` / `0xB3` / `0x06` / `0xB0` / `Sleep(100)`).
- **Open questions settled:**
  1. **No UDP sockets / no LAN probe (`[I]`):** all 5 `socket()` calls in `Game.exe` are `SOCK_STREAM` TCP; `C2S 0x6A` has `0` client callers.
  2. **Trailing bit-padding vs concatenated packets (`[C]`):** outer frame length delimits each compressed frame strictly by byte length; inside `HuffmanDecompress`, trailing zero bits in the final byte cannot trigger a bogus `0x00` byte because `0x00` has codeword `1₂` (and the decoder halts once `in_len` bytes are exhausted, never spilling into the next frame). Phase 3 will verify this live over loopback TCP.

### 2026-12-20 — Phase 1: NetHuffmanTable.md (ADR-0031), netmsg.py stream codec and gate survey (lane/a76p1, archivist)

- **Delivered:** [NetHuffmanTable.md](../../tables/NetHuffmanTable.md) (registered in [docs/tables/README.md](../../tables/README.md)), static Huffman codec + S2C TCP framing + `huffman-survey` in `tools/netmsg.py`, no-game unit tests in `tools/test_netmsg.py`, and gate survey `net_huffman` in `tools/gate.py` + `tools/gate/baselines/net_huffman.txt`.
- **ADR-0031 compliance & verification (`[C]`):** `data:g_NetHuffBitLens@0x007076C0` (256 `uint8_t` bit lengths `1..11`, Kraft sum `2048/2048`, sha256 `409b652c5d606aff43b0930e26159fd141b6056398aadac2586b93b4e57ea369`) is listed as a compact 16×16 hex-indexed grid (no closed algebraic rule); `data:g_NetHuffBitMasks@0x007077C0` (16 `uint32_t`, sha256 `27c36b8c06c0271a973e583417426e79ba840e2d887711b48754eecca5504698`) is given by the exact rule `(1u << k) - 1` (`mask_rule_mismatches=0`); and `fn:sub_0040ADB0_HuffmanBuildTables@0x0040ADB0`'s descending-length canonical codeword rule reproduces all 256 codewords (`max_code=139` = `0x8B`, `dec_pool_bytes=342`). `python3 -I tools/netmsg.py huffman-survey workspace/install/app/game.exe` checks the binary, rule, canonical build, 256-symbol round-trip, and the 16×16 doc grid (`doc_missing=0`, `doc_mismatches=0`, `errors=0`).
- **Stream codec & tests:** `tools/netmsg.py` implements `build_huffman_tables`, `huffman_compress`, `huffman_decompress`, `frame_s2c_tcp`, `unframe_s2c_tcp`, and `S2CStreamUnframer` matching `tools/net_huffman_emu.py` and `run:2026-12-20-net-huffman-emu` bit-for-bit (`0xF0` switch threshold, raw `AF 01` / `flags == 2` bypasses, concatenated streams, partial tails, overflow guards). No surprises; ready for Phase 3 live wire capture.

### 2026-12-20 — Phase 3: two-client TCP/IP loopback wire capture (`lane/r76p3`, `reverser`)

- **Precondition (ADR-0008 port 4000):** confirmed existing block via `tools/ufwcheck.sh` against the owner's 2026-11-10 baseline (`workspace/logs/n67h/ufw-baseline.sha256`: `UFW-OK`, `DEFAULT_INPUT_POLICY="DROP"`, `ENABLED=yes`, all 8 rule/config files matching) before both dev smoke and kept runs (`workspace/logs/r76p3/ufw.log`).
- **Delivered:** read-only gdb wire-capture logger (`tools/gdb/net-lan-wire.gdb`, `tools/gdb/net-lan-wire.py`), `check-lan-wire` verifier + pre-game/system decoders in `tools/netmsg.py` (with unit tests + negative controls in `tools/test_netmsg.py`, `31` tests OK), `run:2026-12-20-lan-wire` in [net/experiments.md](../../findings/net/experiments.md#run2026-12-20-lan-wire), `[I] → [C]` raises in [net/0004](../../findings/net/0004-wire-framing-huffman.md) and [net/0005](../../findings/net/0005-lan-join-handshake.md), `51` symbol promotions (`I → C`) in `re/symbols.csv`, and kept capture/check artefacts + 16-line `manifest.sha256` under `workspace/logs/r76p3/` (plus 9-line `dev-manifest.sha256` for the smoke run in `dev/smoke/`).
- **Live wire verification (`workspace/logs/r76p3/check-lan-wire.txt`, `RESULT OK`, `0` errors):**
  - **S2C (`WTX` `send()`):** `396/396` `NetSendToClient` calls matched `frame_s2c_tcp` bit-for-bit (`3` raw `AF 01`, `376` 1-byte headers `< 0xF0`, `17` 2-byte headers `>= 0xF0`), `12,170` wire B → `18,307` uncompressed B (`0.665` ratio), `942` S2C packets across `62` distinct opcodes, `0` framing/Huffman/unaccounted errors; `25/25` live client `HuffmanDecompress` calls (`HDEC`) and all `5` live Huffman memory tables (`HUFFTBL`) matched bit-for-bit.
  - **C2S (`WRX` `recv()`):** `3,854` raw wire B (`1,963` B host `cid=1`, `0` B probe `cid=2`, `1,891` B joiner `cid=3`), `99` C2S packets across `16` distinct opcodes (`0x67`, `0x68`, `0x69`, `0x6B`, `0x6C`, `0x6D` + `10` in-game opcodes), `0` unaccounted bytes.
  - **`.d2s` upload & save-back parity:** reassembled `C2S 0x6C` upload chunks (`[255, 255, 255, 255, 255, 155]` = `1,430` B) matched `in-host.d2s` (`1a3e95eb…`) and `in-join.d2s` (`a3dc1446…`) byte-for-byte; reassembled `S2C 0xB3` save-back chunks matched post-exit `out-host.d2s` (`5ab1aca7…`, `2` save-backs) and `out-join.d2s` (`951fe6d0…`, `1` save-back) byte-for-byte. All `3` negative controls (`corrupt_s2c_comp_byte`, `hdr_0x80_threshold`, `corrupt_c2s_0x6c_byte`) caught.
- **Surprises & refinements carried into [net/0005](../../findings/net/0005-lan-join-handshake.md):**
  1. **Joiner TCP reachability probe (`cid=2`):** on IP-box OK, the joiner opens an initial TCP connection to port `4000`, receives raw `AF 01`, sends `0` C2S bytes, and disconnects (`Q0 0x70`) before character select; clicking OK on character select opens `cid=3` for the actual `0x68` join.
  2. **`C2S 0x68` Expansion `mode_const1` correction:** `(0x2185EDD6 + 0xCBD7DE7A) & 0xFFFFFFFF = 0xED5DCC50` (correcting Phase 2's carry typo `0xED5CCC50`).
  3. **`C2S 0x67` `game_type` correction:** local TCP/IP host uses `g_GameType = 8` → `game_type = 2` (`0x00477CB9..0x00477CE3`, matching ADR-0008 `game+0x6A == 2`).
  4. **Exact `C2S 0x69` exit wire order:** `S2C 0xB3` (drained directly) → `S2C 0xB0` (`03 20 80`, sent directly) → flushed `S2C 0x05 0x06` (`03 61 08`) → `DISC` (`Q0 0x70`).
- **Cleanup:** both slots 1 and 2 stopped (`slots.py stop 2`, `stop 1`) and restored (`saves.py --slot N restore r76p3`: `0` files, aside removed). Ready for Phase 4 (`spec-writer`).

### 2026-12-20 — Phase 4: `net/framing` spec, quirks harvest, research map and wiki update (`lane/s76p4`, `spec-writer`)

- **Delivered:** [docs/specs/net/framing.md](../../specs/net/framing.md) (`status: reviewed`, `C: 97 / I: 49 / L: 0`, `3` Mermaid diagrams, `3` worked examples, `9` reimplementation notes), updated [docs/specs/net/README.md](../../specs/net/README.md) (`C: 5 / I: 3 / L: 2`), harvested `9` quirks (`Q570`–`Q578`, `6` `[C]` / `3` `[I]`) into [docs/specs/quirks/README.md](../../specs/quirks/README.md) (`578` total entries across `61` specs), updated [docs/specs/README.md](../../specs/README.md) and [README.md](../../../README.md) (`51` reviewed rows), and added the offline LAN TCP/IP framing and handshake section to [docs/wiki/messages.md](../../wiki/messages.md) (`based_on` updated to include `docs/specs/net/framing.md 2026-12-20`).
- **Verification:** `python3 -I tools/quirks.py check` (`0` errors: `578` entries, `61` specs, `562` notes, `530` taken) and `python3 -I tools/gate.py` (`0` errors, `0` new `W1` warnings, `0` `W4` warnings). Ready for Tier A review. (Tier A review accepted `ed459a61`, 0 fixes; Plan 0076 closed 2026-12-20.)
