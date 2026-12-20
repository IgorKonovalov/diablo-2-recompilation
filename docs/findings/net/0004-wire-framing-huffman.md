# 0004 — LAN TCP/IP wire framing header and static Huffman stream codec

> **Subsystem:** net/framing
> **Question:** How does 1.14d `Game.exe` frame and Huffman-compress server-to-client (S2C) batches over local TCP port 4000, where does the static Huffman table live and how is it built, how does single-player loopback bypass compression, and is client-to-server (C2S) traffic ever compressed?
> **Date:** 2026-12-20   **Plan:** 0076   **Status:** answered

## Answer (summary)

- [C] **S2C outer length header (`0xF0` switch threshold, not `0x80`).** Over TCP/IP (`g_NetMode@0x00882D10` neither `1` nor `2`), `fn:sub_0052B330_NetSendToClient@0x0052B330` compresses each S2C buffer (`<= 0x204` = `516` B) via `fn:sub_0040B1B0_HuffmanCompress@0x0040B1B0` into a `0x408`-byte stack buffer and prepends a total-length header (`hdr_len + comp_len`, inclusive of the header itself): if `comp_len + 1 < 0xF0` (`comp_len <= 238`, wire total `2..239`), it emits a **1-byte header** `b0 = comp_len + 1`; if `comp_len + 1 >= 0xF0` (`comp_len >= 239`, wire total `241..1034`), it emits a **2-byte big-endian header** `b0 = ((total >> 8) | 0xF0)`, `b1 = total & 0xFF` where `total = comp_len + 2` (wire total `240` = `0xF0` is never emitted). `fn:sub_0052AB00_CltRecvThread@0x0052AB00` (`0x0052AC20..0x0052AC9C`) mirrors this rule, requiring `pending >= 2`, decoding `frame_len = b0` (`b0 < 0xF0`) or `((b0 & 0x0F) << 8) + b1` (`b0 >= 0xF0`), computing `hdr_len = 1` if `frame_len < 0xF0` else `2`, waiting when `pending < frame_len`, and decompressing `frame_len - hdr_len` bytes into `data:g_CltStreamBuf@0x00882B34`. Confirmed bit-for-bit as an input/output map across `16` framing/recv-loop emulation cases (`127`, `128`, `238`, `239`, `240`, `512`, `516` B and a 3-frame concatenated stream + partial tail). (fn:sub_0052B330_NetSendToClient@0x0052B330, fn:sub_0052AB00_CltRecvThread@0x0052AB00, run:2026-12-20-net-huffman-emu)
- [C] **Static 256-symbol canonical Huffman table (`0x007076C0`) — no EOS symbol `256`.** The pinned image stores only the 256 `uint8_t` bit lengths in `.data` at `data:g_NetHuffBitLens@0x007076C0` (`0x007076C0..0x007077BF`, `256` B, sha256 `409b652c5d606aff43b0930e26159fd141b6056398aadac2586b93b4e57ea369`; min `1`, max `11`, exact Kraft sum `1.0`), immediately followed by a 16-dword bitmask table `data:g_NetHuffBitMasks@0x007077C0` (`0x007077C0..0x007077FF`, `64` B, `(1 << k) - 1`, sha256 `27c36b8c06c0271a973e583417426e79ba840e2d887711b48754eecca5504698`). There is **no** 257th EOS symbol: `fn:sub_0040ADB0_HuffmanBuildTables@0x0040ADB0` (invoked once at startup via `fn:sub_0040B0C0_HuffmanInit@0x0040B0C0` from `0x00405C76`) sorts the 256 byte symbols by **descending** bit length (`15..1`, ties by ascending byte value `0x00..0xFF`), assigns canonical codewords starting at `code[0x2F] = 0` (`11` bits, `00000000000₂`) up to `code[0x00] = 1` (`1` bit, `1₂`) — every codeword fits in a `uint8_t` (`0x00..0x8B`) in `data:g_NetHuffCodes@0x0075B6A0` with implicit leading zero bits for `len > 8` — and builds a two-level 8-bit prefix decode table (`data:g_NetHuffDecPtrs@0x0075AFA0`, 256 pointers into `342` B of `data:g_NetHuffDecPool@0x0075B3A0`). Confirmed bit-for-bit across all 256 codes, 256 pointers, and 342 pool bytes under ADR-0015 emulation. (data:g_NetHuffBitLens@0x007076C0, data:g_NetHuffBitMasks@0x007077C0, fn:sub_0040ADB0_HuffmanBuildTables@0x0040ADB0, run:2026-12-20-net-huffman-emu)
- [C] **MSB-first bit order, zero-padded EOF termination, and overflow guards.** `fn:sub_0040B1B0_HuffmanCompress@0x0040B1B0` packs codewords **MSB-first** into bytes and pads the final partial byte's `1..7` low bits with `0`s (`0x0040B22E..0x0040B23E`); `fn:sub_0040B260_HuffmanDecompress@0x0040B260` maintains a 32-bit MSB-aligned bit accumulator (`edi`) with `free_bits` (`esi`, initially `32`), looks up the top 8 bits plus `0..3` extra bits, advances `free_bits += bit_len`, and stops without emitting when `(int32_t)free_bits > 32` (`0x0040B2D6..0x0040B2D9`). Because the all-zeros codeword (`0x2F`) is `11` bits (`> 7`), `1..7` trailing zero padding bits always push `free_bits` into `36..42 > 32`, terminating cleanly without an EOS symbol — while a corrupted trailing `1` bit decodes as an extra `0x00` byte (1-bit codeword `1₂`, verified in `corrupt_trailing_1bit`). Both functions return `0` on output-capacity exhaustion (`0x0040B24C`, `0x0040B308`), and `HuffmanCompress` returns `0` on `in_len == 0` (`NetSendToClient` fatally asserts `comp_len != 0` at `0x0052B3D5`). Confirmed bit-for-bit across `68` direct codec emulation cases (lengths `0`, `1`, all 8 bit-alignment residues, all `256` byte values asc/desc, boundaries, max `0x200`/`0x204` batches, and `5` overflow cases) with `0` errors and `0` unaccounted memory accesses. (fn:sub_0040B1B0_HuffmanCompress@0x0040B1B0, fn:sub_0040B260_HuffmanDecompress@0x0040B260, run:2026-12-20-net-huffman-emu)
- [C] **Directionality, loopback bypass, and `0xAF` compression activation.** Over local TCP/IP (`g_NetMode@0x00882D10 == 0`), only **S2C** traffic is length-header-framed and Huffman-compressed, and only **after** the initial raw 2-byte `S2C 0xAF 0x01` packet sent by `fn:sub_0052B720_SrvOnClientConnect@0x0052B720` (`flags == 0 && pkt[0] == 0xAF` bypasses compression at `0x0052B39D..0x0052B3A6`; confirmed live across `396/396` `NetSendToClient` → `FogServerSend` `send()` calls in `run:2026-12-20-lan-wire`: `3` raw `AF 01` frames, `376` 1-byte headers `< 0xF0`, `17` 2-byte headers `>= 0xF0`, `12,170` wire B → `18,307` uncompressed B, `0` framing/bit-remainder/unaccounted errors). On single-player loopback (`g_NetMode == 1`), `NetSendToClient` skips compression and header framing and calls `fn:sub_0052AEB0_CltLoopbackFrame@0x0052AEB0` directly (`run:2026-12-20-netmsg`, `run:2026-12-20-net-huffman-emu`). **C2S traffic is never compressed and never length-header-framed over TCP/IP:** `fn:sub_0052AE50_ClientSendMsg@0x0052AE50` calls `fn:sub_0052AE00_CltTcpSend@0x0052AE00` (`send(g_CltSocket, buf, len, 0)` raw bytes), and the server feeds raw `ws2_32!recv` bytes directly through `fn:sub_006C08A0_FogServerRecvFrame@0x006C08A0` → `fn:sub_0052B100_SrvPacketFrame@0x0052B100` (`3,854` raw C2S wire bytes / `99` packets decoded with `0` unaccounted bytes in `run:2026-12-20-lan-wire`). Unobserved in live TCP/IP play (`[I]`): the `flags == 2` raw bypass at `0x0052B3B5..0x0052B3B9` (used only by queue-2 host messages at `0x0052CCA6`/`0x0052CEB4`, map `[C]` in `run:2026-12-20-net-huffman-emu`) and `g_NetMode == 2` (500 ms simulated-lag loopback). (fn:sub_0052AE50_ClientSendMsg@0x0052AE50, fn:sub_0052AE00_CltTcpSend@0x0052AE00, fn:sub_0052B7E0_NetIsLoopback@0x0052B7E0, fn:sub_006C03A0_FogServerSend@0x006C03A0, fn:sub_006C08A0_FogServerRecvFrame@0x006C08A0, run:2026-12-20-lan-wire)
- [I] **Dead/unused `0xAF 0x81` custom-table branch quirk.** In `fn:sub_0052A8D0_CltStreamFrame@0x0052A8D0` (`0x0052A988..0x0052A9E8`), receiving `0xAF` with `pkt[1] != 0` sets the return flag that turns `CltRecvThread`'s decompressor on; if `pkt[1] == 0x81`, it unpacks 128 bytes into 256 4-bit nibbles (`nibble + 1`) and calls `HuffmanBuildTables@0x0040ADB0`, but reads from `pkt + 1` (`0x0052A991`, `0x0052A9A5`) instead of `pkt + 2` — an off-by-one bug that consumes the `0x81` flag byte itself and ignores byte `129`. Stock 1.14d servers never send `0xAF 0x81` (`SrvOnClientConnect@0x0052B720` always sends `{0xAF, 0x01}`). (fn:sub_0052A8D0_CltStreamFrame@0x0052A8D0, fn:sub_0052B720_SrvOnClientConnect@0x0052B720, 0x0052A991)

## Leads used

- [L] `src:bnetdocs-protocol-headers`: D2GS compressed S2C chunks use a 1-byte length header when `< 0xF0` and a 2-byte big-endian length header (`(b0 & 0x0F) << 8 | b1`) when `>= 0xF0`, inclusive of header bytes. **held**
  Detail: Exact match with `fn:sub_0052B330_NetSendToClient@0x0052B330` (`0x0052B3E7..0x0052B441`) and `fn:sub_0052AB00_CltRecvThread@0x0052AB00` (`0x0052AC20..0x0052AC66`), confirmed under `run:2026-12-20-net-huffman-emu`.
- [L] `src:bnetdocs-d2gs-accept`: Claims the server replies with S2C opcode `0x5C` (`D2GS_(COMP)STARTGAME`, 2-byte chunk `02 5C`) after `C2S 0x68`. **contradicted** (already logged in [net/0003](0003-community-cross-check.md))
  Detail: `[0x02, 0x5C]` is the 1-byte-header (`0x02`) Huffman-compressed wire encoding of 1-byte `S2C 0x02` (`GameLogonSuccess`, 6-bit codeword `010111₂` + `00₂` zero padding = `0x5C`), queued by `fn:sub_0052FA50_SrvJoinGame68@0x0052FA50` (`0x0052FC0C`) and verified bit-for-bit in case `tcp_comp_1b_0x02_is_025c` of `run:2026-12-20-net-huffman-emu`.
- Plan 0076's Phase 2 prompt also mentioned checking for a `127`/`128` header-switch boundary and an EOS symbol `256` as exploratory leads; the binary uses `0xF0` (`240`) as the header switch (`0x0052B3EA`) and has no symbol `256` (`0x007076C0..0x007077BF`, `0x0040B2D6`).

## Functions

| Address | Name | Role | Tag |
|---|---|---|---|
| `0x0040ADB0` | `fn:sub_0040ADB0_HuffmanBuildTables@0x0040ADB0` | Builds canonical descending-length codewords (`g_NetHuffCodes`) and 2-level 8-bit prefix decode tables (`g_NetHuffDecPtrs`/`g_NetHuffDecPool`) from 256 bit lengths (map `[C]` `run:2026-12-20-net-huffman-emu`; live `.bss` outputs verified in `run:2026-12-20-lan-wire`) | I |
| `0x0040B0C0` | `fn:sub_0040B0C0_HuffmanInit@0x0040B0C0` | Startup init (`0x00405C76`): zeroes Huffman telemetry counters (`0x0075B7A0..0x0075BFB7`) and calls `HuffmanBuildTables(g_NetHuffBitLens)` (map `[C]` `run:2026-12-20-net-huffman-emu`) | I |
| `0x0040B130` | `fn:sub_0040B130_HuffmanRecordStats@0x0040B130` | Accumulates per-byte frequency and predicted compressed/header byte totals at `0x0075B7A0..0x0075BFB7` before TCP compression (`run:2026-12-20-lan-wire`) | C |
| `0x0040B1B0` | `fn:sub_0040B1B0_HuffmanCompress@0x0040B1B0` | MSB-first static Huffman encoder (`__fastcall(out, out_cap, in, in_len)`, `ret 8`), zero-pads final partial byte, returns `0` on `in_len==0` or overflow (`run:2026-12-20-net-huffman-emu`, `run:2026-12-20-lan-wire`) | C |
| `0x0040B260` | `fn:sub_0040B260_HuffmanDecompress@0x0040B260` | MSB-first 32-bit-buffer 2-level table Huffman decoder (`__fastcall(out, out_cap, in, in_len)`, `ret 8`), stops on `free_bits > 32`, returns `0` on overflow (`run:2026-12-20-net-huffman-emu`, `25/25` live `HDEC` in `run:2026-12-20-lan-wire`) | C |
| `0x0052A8D0` | `fn:sub_0052A8D0_CltStreamFrame@0x0052A8D0` | Network S2C stream framer over `g_CltStreamBuf`: detects `0xAF` (`pkt[1] != 0`) to enable compression, frames `< 0xAF` vs `0xAF..0xB4` queues (`run:2026-12-20-lan-wire`) | C |
| `0x0052AB00` | `fn:sub_0052AB00_CltRecvThread@0x0052AB00` | Client TCP receive loop (`select` 100 ms, `recv` up to `0x5B4` B): raw until `0xAF`, then decodes 1-/2-byte headers + `HuffmanDecompress` (`run:2026-12-20-net-huffman-emu`, `run:2026-12-20-lan-wire`) | C |
| `0x0052AE00` | `fn:sub_0052AE00_CltTcpSend@0x0052AE00` | Raw TCP `send(g_CltSocket, buf, len, 0)` for C2S packets (no compression, no outer length header; `run:2026-12-20-lan-wire`) | C |
| `0x0052AE50` | `fn:sub_0052AE50_ClientSendMsg@0x0052AE50` | Client C2S send dispatcher: loopback push (`0x0052B690`) when `NetIsLoopback() != 0`, else raw `CltTcpSend` (`run:2026-12-20-lan-wire`) | C |
| `0x0052AEB0` | `fn:sub_0052AEB0_CltLoopbackFrame@0x0052AEB0` | Single-player loopback S2C batch framer (bypasses compression and TCP framing) | C |
| `0x0052B0E0` | `fn:sub_0052B0E0_SrvOnLoopbackSend@0x0052B0E0` | Loopback callback registered into `NetCtx+0xBCC`: forwards `(buf, len)` to `CltLoopbackFrame` | I |
| `0x0052B330` | `fn:sub_0052B330_NetSendToClient@0x0052B330` | Server S2C transport send: enforces `len <= 0x204`, routes loopback vs raw (`0xAF`/`flags==2`) vs Huffman + 1-/2-byte header + `FogServerSend` (`run:2026-12-20-net-huffman-emu`, `run:2026-12-20-lan-wire`) | C |
| `0x0052B720` | `fn:sub_0052B720_SrvOnClientConnect@0x0052B720` | TCP accept callback (`NetCtx+0xBC4`): immediately sends raw 2-byte `{0xAF, 0x01}` via `NetSendToClient(0, cid, ...)` (`run:2026-12-20-lan-wire`) | C |
| `0x0052B780` | `fn:sub_0052B780_CltSendLoopbackInitAF@0x0052B780` | Single-player init helper: pushes `{0xAF, 0x00}` via `NetSendToClient(0, 0, ...)` into `CltLoopbackFrame` | I |
| `0x0052B7E0` | `fn:sub_0052B7E0_NetIsLoopback@0x0052B7E0` | Returns `1` iff `g_NetMode@0x00882D10` is `1` (single-player) or `2` (500 ms simulated-lag loopback), else `0` (TCP/IP; `run:2026-12-20-lan-wire`) | C |
| `0x006C03A0` | `fn:sub_006C03A0_FogServerSend@0x006C03A0` | Fog server per-client TCP send queue writer (`__stdcall(net_ctx, client_id, buf, len)`, dispatches `0x006C3410` → `ws2_32!send`; `396/396` sends in `run:2026-12-20-lan-wire`) | C |
| `0x007076C0` | `data:g_NetHuffBitLens@0x007076C0` | Static 256-byte `.data` Huffman bit-length table (`0x007076C0..0x007077BF`, `uint8_t[256]`, values `1..11`; `HUFFTBL` in `run:2026-12-20-lan-wire`) | C |
| `0x007077C0` | `data:g_NetHuffBitMasks@0x007077C0` | Static 16-dword `.data` bitmask table (`0x007077C0..0x007077FF`, `uint32_t[16]`, `(1 << k) - 1`; `HUFFTBL` in `run:2026-12-20-lan-wire`) | C |
| `0x0075AFA0` | `data:g_NetHuffDecPtrs@0x0075AFA0` | Runtime `.bss` 256-entry pointer table (`uint8_t *[256]`) indexed by top 8 bits of compressed stream (`HUFFTBL` in `run:2026-12-20-lan-wire`) | C |
| `0x0075B3A0` | `data:g_NetHuffDecPool@0x0075B3A0` | Runtime `.bss` subtable byte pool (`0x0075B3A0..0x0075B69F`, `768` B reserved; `342` B written for stock table; `HUFFTBL` in `run:2026-12-20-lan-wire`) | C |
| `0x0075B6A0` | `data:g_NetHuffCodes@0x0075B6A0` | Runtime `.bss` 256-byte canonical codeword table (`uint8_t[256]`, values `0x00..0x8B` for stock table; `HUFFTBL` in `run:2026-12-20-lan-wire`) | C |
| `0x00882B34` | `data:g_CltStreamBuf@0x00882B34` | Pointer to `0x7BC`-byte client S2C stream buffer (`u8 data[0x7B8]` + `u32 used` at `+0x7B8`; `CLTAF`/`HDEC` in `run:2026-12-20-lan-wire`) | C |

## Walkthrough

### 1. S2C vs C2S transport architecture and loopback bypass

```mermaid
flowchart LR
  subgraph Server
    fl["ClientFlushPackets (0x0052E320) / direct senders"] --> ns["NetSendToClient (0x0052B330)"]
    ns -->|"NetIsLoopback (1 or 2)"| lb["CltLoopbackFrame (0x0052AEB0)"]
    ns -->|"TCP raw: (flags==0 && b0==0xAF) || flags==2"| fsend["FogServerSend (0x006C03A0)"]
    ns -->|"TCP compressed"| hc["HuffmanCompress (0x0040B1B0) + 1B/2B hdr"] --> fsend
  end
  fsend -->|"TCP port 4000 S2C"| rx["CltRecvThread (0x0052AB00)"]
  rx -->|"comp==0 (before 0xAF 0x01)"| csf["CltStreamFrame (0x0052A8D0)"]
  rx -->|"comp==1 (after 0xAF 0x01)"| hd["1B/2B hdr + HuffmanDecompress (0x0040B260)"] --> csf
  csend["ClientSendMsg (0x0052AE50)"] -->|"NetIsLoopback"| lq["0x0052B690 -> SrvPacketFrame"]
  csend -->|"TCP C2S (uncompressed raw)"| ts["CltTcpSend (0x0052AE00)"] -->|"TCP port 4000 C2S"| fr["FogServerRecvFrame (0x006C08A0) -> SrvPacketFrame"]
```

- [C] **Loopback switch (`fn:sub_0052B7E0_NetIsLoopback@0x0052B7E0`, raised in part).** `g_NetMode@0x00882D10` is `0` in local TCP/IP (`run:2026-12-20-lan-wire`, `NetIsLoopback` returns `0`) and `1` in single-player (`run:2026-12-20-netmsg`, `NetIsLoopback` returns `1`). Unexercised live (`[I]`): `g_NetMode == 2` (simulated-latency loopback; `0x0052B839..0x0052B853` delays client queue pops by `0x1F4` = `500` ms, map `[C]` in `run:2026-12-20-net-huffman-emu`). (fn:sub_0052B7E0_NetIsLoopback@0x0052B7E0, 0x0052B839, 0x0044BC85, run:2026-12-20-lan-wire)
- [C] **Server S2C framing (`fn:sub_0052B330_NetSendToClient@0x0052B330`).** Called as `__stdcall(uint8_t flags, uint32_t client_id, const uint8_t *buf, uint32_t len)` (`ret 0x10`, `11` `.text` call sites verified by `tools/xrefscan.py`; confirmed live across `396/396` TCP sends in `run:2026-12-20-lan-wire`):
  1. Asserts `len <= 0x204` (`516` B, `0x0052B34B..0x0052B375`); fatal exit if exceeded.
  2. If `NetIsLoopback() != 0`, calls `CltLoopbackFrame(buf, len)` (`0x0052B383`) and returns `len` (map `[C]` `loopback_mode1`/`loopback_mode2`, `run:2026-12-20-net-huffman-emu`; live `[C]` `run:2026-12-20-netmsg`).
  3. If `flags == 0 && buf[0] == 0xAF` (`0x0052B39D..0x0052B3A6`), jumps directly to raw `FogServerSend(g_NetCtx, client_id, buf, len)` at `0x0052B45F` (no telemetry call, no compression, no outer length header; `3/3` live `AF 01` frames in `run:2026-12-20-lan-wire`).
  4. Calls `HuffmanRecordStats(buf, len)` (`0x0052B3B0`).
  5. If `flags == 2` (`0x0052B3B5..0x0052B3B9`, used only by `SrvHostMessage@0x0052CC20` at `0x0052CCA6` and `0x0052CEB4`), jumps to raw `FogServerSend` at `0x0052B45F` (map `[C]` `tcp_raw_flags2_0xfb`, `run:2026-12-20-net-huffman-emu`; unreached in live TCP/IP play `[I]`).
  6. Otherwise (`flags == 1` from `ClientFlushPackets@0x0052E320` and `SendDirectExit06@0x0053B240`, or `flags == 0` with `buf[0] != 0xAF` from `SendSaveStreamB3@0x0052E110`, `SendJoinInfoB2@0x0053B1B0`, `SendGameEndB0@0x0053B220`, `SendJoinRejectB4@0x0053B260`): calls `comp_len = HuffmanCompress(stack_buf + 2, 0x408, buf, len)` (`0x0052B3BF..0x0052B3CC`); asserts `comp_len != 0` (`0x0052B3D3..0x0052B3DC`).
  7. Encodes the outer frame length header and calls `FogServerSend` (`0x0052B3E1..0x0052B45C`, `9` emulation cases in `run:2026-12-20-net-huffman-emu` and `393` live compressed TCP frames in `run:2026-12-20-lan-wire`: `376` 1-byte headers and `17` 2-byte headers including `F0 F8` = 248 B, `F0 F9` = 249 B, `F0 FA` = 250 B, `F0 FF` = 255 B, `F1 00` = 256 B):
     - `total = comp_len + 1`.
     - If `total < 0xF0` (`comp_len <= 238`, `total <= 239`): writes `stack_buf[1] = (uint8_t)total` and sends `total` bytes starting at `stack_buf + 1`.
     - Else (`comp_len >= 239`): increments `total += 1` (`total = comp_len + 2 >= 241`), writes `stack_buf[0] = (uint8_t)((total >> 8) | 0xF0)` and `stack_buf[1] = (uint8_t)(total & 0xFF)`, and sends `total` bytes starting at `stack_buf`.
     - Returns `send_ok ? total : 0` (`neg eax; sbb eax, eax; and eax, ebx`).
  8. **Maximum compressed size bound:** the worst-case `len = 0x204` (`516` B) payload of all 11-bit symbols (`0x2F`) produces `ceil(516 * 11 / 8) = 710` (`0x2C6`) compressed bytes, fitting inside the `0x408` (`1032`) B stack buffer with `total = 712` (`0x2C8`), header `F2 C8` (`tcp_comp_max516_worst`, `run:2026-12-20-net-huffman-emu`). Even `comp_len = 0x408` produces `total = 0x40A` (`1034`), well below the 12-bit 2-byte header maximum `0x0FFF` (`4095`). (fn:sub_0052B330_NetSendToClient@0x0052B330, 0x0052B3BF, 0x0052B3EA, run:2026-12-20-net-huffman-emu, run:2026-12-20-lan-wire)
- [C] **C2S TCP traffic is strictly uncompressed (`fn:sub_0052AE50_ClientSendMsg@0x0052AE50`).** When `NetIsLoopback() == 0`, `ClientSendMsg` (`0x0052AEA0..0x0052AEAC`) calls `fn:sub_0052AE00_CltTcpSend@0x0052AE00`, which invokes `send(g_CltSocket, buf, len, 0)` (`0x0052AE0B`) directly with zero compression and zero outer length header. On the host side, `fn:sub_006C3470_FogSelectServerThread@0x006C3470` (`ws2_32!recv` at `0x006C3A63`) passes raw TCP bytes straight to `fn:sub_006C08A0_FogServerRecvFrame@0x006C08A0` → `fn:sub_0052B100_SrvPacketFrame@0x0052B100` (`0x006C0911`). Confirmed live across all `3,854` raw C2S `recv()` bytes (`99` packets across `16` pre-game and in-game opcodes, `0` unaccounted bytes) in `run:2026-12-20-lan-wire`. (fn:sub_0052AE50_ClientSendMsg@0x0052AE50, fn:sub_0052AE00_CltTcpSend@0x0052AE00, fn:sub_006C08A0_FogServerRecvFrame@0x006C08A0, 0x006C0911, run:2026-12-20-lan-wire)

### 2. Static Huffman table in `Game.exe` (ADR-0031 handoff to Phase 1 archivist)

- [C] **Binary image layout and reference audit (ADR-0015 condition 2).** Exhaustive 4-byte VA scan across `.text`, `.rdata`, and `.data` confirms all references to the Huffman tables lie exclusively inside `0x0040ADB0..0x0040B310`:
  - `data:g_NetHuffBitLens@0x007076C0` (`.data`, file offset `0x003076C0`, size `256` B, `0x007076C0..0x007077BF`, sha256 `409b652c5d606aff43b0930e26159fd141b6056398aadac2586b93b4e57ea369`): `uint8_t[256]` bit length for each byte symbol `0x00..0xFF`. Histogram: `{1: 1, 4: 1, 6: 5, 7: 15, 8: 14, 9: 26, 10: 86, 11: 108}` (256 symbols total, Kraft sum `1/2 + 1/16 + 5/64 + 15/128 + 14/256 + 26/512 + 86/1024 + 108/2048 = 2048/2048 = 1.0`). Only 7 `.text` refs (`0x0040AEB1`, `0x0040AED7`, `0x0040AEDD`, `0x0040B0FF`, `0x0040B157`, `0x0040B1E5`, `0x0040B2D0`); written only by `HuffmanBuildTables@0x0040ADB0` (startup copies the array onto itself; the only other caller is the dead `0xAF 0x81` client branch at `0x0052A9D7`).
  - `data:g_NetHuffBitMasks@0x007077C0` (`.data`, file offset `0x003077C0`, size `64` B, `0x007077C0..0x007077FF`, sha256 `27c36b8c06c0271a973e583417426e79ba840e2d887711b48754eecca5504698`): `uint32_t[16]` holding `(1u << k) - 1` (`0x0, 0x1, 0x3, ..., 0x7FFF`), immediately preceding `g_SineTable@0x00707800`. Only 1 `.text` ref (`0x0040B2C2` read in `HuffmanDecompress`), zero writers.
  - Runtime `.bss` tables built by `HuffmanBuildTables@0x0040ADB0`:
    - `data:g_NetHuffDecPtrs@0x0075AFA0` (`256` `uint8_t*` = `1024` B, `0x0075AFA0..0x0075B39F`): 4 `.text` refs (`0x0040AF89`, `0x0040B015`, `0x0040B063`, `0x0040B2AD`).
    - `data:g_NetHuffDecPool@0x0075B3A0` (`768` B reserved, `0x0075B3A0..0x0075B69F`, **`342` B** populated for stock table): 1 `.text` ref (`0x0040AF3F`).
    - `data:g_NetHuffCodes@0x0075B6A0` (`256` `uint8_t`, `0x0075B6A0..0x0075B79F`): 6 `.text` refs (`0x0040AEF4`, `0x0040AF0B`, `0x0040AF36`, `0x0040AF6B`, `0x0040AFD5`, `0x0040B1EE`).
    - Telemetry counters `0x0075B7A0..0x0075BFB7` (`256` `uint64_t` byte frequencies + three `uint64_t` totals: uncompressed bytes, compressed+header bytes, header bytes), zeroed by `HuffmanInit` (`0x0040B0C0`) and incremented by `HuffmanRecordStats` (`0x0040B130`). (data:g_NetHuffBitLens@0x007076C0, data:g_NetHuffBitMasks@0x007077C0, fn:sub_0040ADB0_HuffmanBuildTables@0x0040ADB0, run:2026-12-20-net-huffman-emu)

### 3. Canonical table builder (`sub_0040ADB0_HuffmanBuildTables`)

- [C] **Descending-length canonical codeword rule (`0x0040ADB0..0x0040B0B5`).** Given `const uint8_t bit_lens[256]` (`ECX`):
  1. Rejects any `bit_lens[s] == 0` or `bit_lens[s] >= 16` (`0x0040AE25..0x0040AE38`, returning `0`).
  2. Stable-sorts `0..255` by **descending** bit length (`15` down to `1`), breaking equal-length ties by ascending symbol value `0x00..0xFF`, producing `sorted_sym[0..255]` and `sorted_len[0..255]` (`0x0040AE55..0x0040AEE9`), and copies `bit_lens` into `g_NetHuffBitLens`.
  3. Assigns canonical codewords (`0x0040AEEB..0x0040AF3A`):
     - `g_NetHuffCodes[sorted_sym[0]] = 0` (`sym 0x2F`, length `11`, codeword `00000000000₂`).
     - For `i = 0..254`: `g_NetHuffCodes[sorted_sym[i+1]] = (uint8_t)((g_NetHuffCodes[sorted_sym[i]] + 1) >> (sorted_len[i] - sorted_len[i+1]))` (arithmetic right shift `sar edx, cl` at `0x0040AF24`, `cl` in `0..10`, `edx` non-negative `<= 140`).
     - Because the longest codes start at `0` and there are at most `255` non-zero steps, the maximum numeric codeword is **`0x8B` (`139`, well below `256`)**, so every 1..11-bit codeword fits in one `uint8_t` with `max(0, len - 8)` implicit leading zero bits (`0x00` is the final symbol: length `1`, codeword `1₂`; `0x01` is length `4`, `0111₂`; `0x02` is length `6`, `010111₂`).
  4. Builds the 2-level decode lookup table by walking `idx = 255` down to `0` (`0x0040AF3C..0x0040B09A`):
     - If `len <= 8`: writes 2-byte node `{0, sym}` into `g_NetHuffDecPool` and points `1 << (8 - len)` contiguous slots of `g_NetHuffDecPtrs` starting at `code << (8 - len)` to that node.
     - If `len > 8`: sets `extra = len - 8` (`1..3`), `prefix = code >> extra`, `n = 1 << extra`. Only when `(code & (n - 1)) == 0` (the lowest-codeword, maximum-length entry of that 8-bit prefix bucket), writes `{extra}` followed by `n` symbol bytes into `g_NetHuffDecPool` (walking `sorted_sym` forward from `idx` and replicating each symbol `1 << (max_len - sym_len)` times) and stores the node pointer in `g_NetHuffDecPtrs[prefix]`.
  5. Verified byte-for-byte in Case 1 (`huff_init`) of `run:2026-12-20-net-huffman-emu` (`256/256` codes, `256/256` pointers, `342/342` pool bytes; r2 confirms `rep movsd` at `0x0040B0DD` in `HuffmanInit`). (fn:sub_0040ADB0_HuffmanBuildTables@0x0040ADB0, fn:sub_0040B0C0_HuffmanInit@0x0040B0C0, run:2026-12-20-net-huffman-emu)

### 4. Compressor (`sub_0040B1B0_HuffmanCompress`) and Decompressor (`sub_0040B260_HuffmanDecompress`)

```c
// fn:sub_0040B1B0_HuffmanCompress@0x0040B1B0 (trimmed)
uint32_t __fastcall HuffmanCompress(uint8_t *out, uint32_t out_cap, const uint8_t *in, uint32_t in_len) {
    uint8_t *start = out, cur = 0;
    int32_t free_bits = 8;
    while (in_len != 0) {
        uint8_t sym = *in++; in_len--;
        int32_t rem = g_NetHuffBitLens[sym];
        uint32_t code = g_NetHuffCodes[sym];
        while (rem >= free_bits) {
            rem -= free_bits;
            if (out_cap-- == 0) return 0;
            *out++ = cur | (uint8_t)(code >> rem);  // MSB-first (r2: 0x0040B207 shr ebx, cl; cl in 0..10)
            free_bits = 8; cur = 0;
        }
        if (rem > 0) {
            free_bits -= rem;
            cur |= (uint8_t)(code << free_bits);    // r2: 0x0040B224 shl al, cl; cl in 1..7
        }
    }
    if (free_bits < 8) {
        if (out_cap == 0) return 0;
        *out++ = cur;                               // trailing 1..7 LSBs are 0
    }
    return (uint32_t)(out - start);
}

// fn:sub_0040B260_HuffmanDecompress@0x0040B260 (trimmed)
uint32_t __fastcall HuffmanDecompress(uint8_t *out, uint32_t out_cap, const uint8_t *in, uint32_t in_len) {
    uint8_t *start = out;
    uint32_t acc = 0;
    int32_t free_bits = 32;
    for (;;) {
        while (free_bits >= 8 && in_len > 0) {
            free_bits -= 8;
            acc |= (uint32_t)(*in++) << free_bits;  // r2: 0x0040B290 shl ebx, cl; cl in {24,16,8,0}
            in_len--;
        }
        uint8_t *node = g_NetHuffDecPtrs[acc >> 24];
        uint32_t extra = node[0];
        uint32_t sub = (acc >> (24 - extra)) & g_NetHuffBitMasks[extra]; // r2: 0x0040B2BD shr edx, cl
        uint8_t sym = node[1 + sub];
        uint32_t blen = g_NetHuffBitLens[sym];
        free_bits += blen;
        if (free_bits > 32) return (uint32_t)(out - start); // terminates on 0..7 trailing 0 bits (0x2F has blen=11)
        if (out_cap-- == 0) return 0;
        *out++ = sym;
        acc <<= blen;                               // r2: 0x0040B2F5 shl edi, cl; cl in 1..11
    }
}
```

- [C] **Zero-padding disambiguation (Plan 0076 Open Question 2).** Trailing padding bits in the final byte of a compressed TCP frame are never ambiguous with a concatenated second TCP frame because: (a) each TCP frame carries an explicit outer byte length (`frame_len`, `1` or `2` header bytes) in `CltRecvThread@0x0052AB00` (`0x0052AC20..0x0052AC86`), so `HuffmanDecompress` is only handed the exact `frame_len - hdr_len` bytes of one frame, and `pos += frame_len` jumps directly to the next frame's outer header; and (b) inside a single frame, the `1..7` trailing zero padding bits align with the prefix of `sym 0x2F` (codeword `00000000000₂`, length `11 > 7`), forcing `free_bits = (25..31) + 11 = 36..42 > 32` so `HuffmanDecompress` stops cleanly without emitting an extra byte. Verified across all 8 bit-alignment residues (`mod 0..7`) and across a 3-frame concatenated stream + partial tail in `run:2026-12-20-net-huffman-emu` (r2 independently confirmed every shift instruction `0x0040B207`, `0x0040B290`, `0x0040B2BD`, `0x0040B2F5` and the `cmp esi, 0xF0; sbb eax, eax; add eax, 2` header-width calculation at `0x0052AC56..0x0052AC5E`). (fn:sub_0040B1B0_HuffmanCompress@0x0040B1B0, fn:sub_0040B260_HuffmanDecompress@0x0040B260, fn:sub_0052AB00_CltRecvThread@0x0052AB00, run:2026-12-20-net-huffman-emu)

### 5. Client TCP receive loop (`sub_0052AB00_CltRecvThread`)

- [C] **Socket receive, framing loop, and `0xAF` mode flip (`0x0052AB00..0x0052ADB0`, raised in part).** `CltRecvThread` allocates a `0x9C0`-byte raw stack buffer (`[ebp-0x9C4]`), initializes `compression_enabled = 0` (`[ebp-0x9CC]`), and loops while `0x00882D00 == 0`:
  1. When `compression_enabled == 0` (`0x0052ACD1..0x0052AD06`): receives raw bytes into `g_CltStreamBuf->data + used`, calls `CltStreamFrame@0x0052A8D0()`, and stores its return value (`1` once raw `AF 01` has been framed) into `compression_enabled` (observed live at `0x0052AD01`: `CLTAF comp=1 sock=1312 conn=1 sbuf=0x03b9e19c` in `run:2026-12-20-lan-wire`).
  2. When `compression_enabled != 0` (`0x0052ABF0..0x0052ACD0`): receives raw TCP bytes into `raw_buf + pending` and runs the header-decode + decompress loop (`0x0052AC20..0x0052ACA9`, map `[C]` in `run:2026-12-20-net-huffman-emu` and verified live across `25/25` `HDEC` samples and `393` compressed frames in `run:2026-12-20-lan-wire`): while `pending >= 2`, decodes `frame_len`, breaks if `pending < frame_len`, computes `hdr_len = (frame_len < 0xF0) ? 1 : 2` (`0x0052AC56..0x0052AC5E`), calls `HuffmanDecompress(g_CltStreamBuf->data + used, 0x7B8 - used, raw_buf + pos + hdr_len, frame_len - hdr_len)`, advances `pending -= frame_len` and `pos += frame_len`, and adds `decomp_len` to `g_CltStreamBuf->used` before calling `CltStreamFrame@0x0052A8D0()`. Any unconsumed partial-frame tail is `memmove`d to `raw_buf[0]` (`0x0052ACAF..0x0052ACCF`).
  3. Unexercised error/edge branches (`[I]`): `select` `100,000` µs (`0x186A0`) timeout polling (`0x0052AB30..0x0052AB67`), malformed headers (a 2-byte header encoding `frame_len < 0xF0` would compute `hdr_len = 1`, and a malformed `b0 == 0` would underflow `edx = 0 - 1 = 0xFFFFFFFF`), and `recv <= 0` clearing `g_CltConnected@0x00882D04 = 0` under critical section `0x00882CE8` (`0x0052AD14..0x0052AD9E`). (fn:sub_0052AB00_CltRecvThread@0x0052AB00, fn:sub_0052A8D0_CltStreamFrame@0x0052A8D0, 0x0052AC56, 0x0052AD01, run:2026-12-20-net-huffman-emu, run:2026-12-20-lan-wire)

## Data touched

- `data:g_NetHuffBitLens@0x007076C0` (`.data`, `256` B): static 256-symbol Huffman bit lengths (`1..11`).
- `data:g_NetHuffBitMasks@0x007077C0` (`.data`, `64` B): static 16-dword bitmask table `(1 << k) - 1`.
- `data:g_NetHuffDecPtrs@0x0075AFA0`, `data:g_NetHuffDecPool@0x0075B3A0`, `data:g_NetHuffCodes@0x0075B6A0` (`.bss`): runtime Huffman encode/decode tables.
- `data:g_NetMode@0x00882D10`, `data:g_NetCtx@0x00882D08`, `data:g_CltStreamBuf@0x00882B34`, `data:g_CltSocket@0x00730AE0`, `data:g_CltConnected@0x00882D04`.

## Dead ends

- **No EOS symbol `256` and no `127`/`128` header switch.** Unlike some community descriptions of other Blizzard protocols, 1.14d `Game.exe` stores exactly 256 bit lengths (`0x007076C0..0x007077BF`), has no 257th EOS symbol, and switches from 1-byte to 2-byte framing at `0xF0` (`240`), not `0x80` (`128`).

## Open questions

- **Resolved by `run:2026-12-20-lan-wire` (Plan 0076 Phase 3):** live TCP wire sequencing (`AF 01` raw handshake followed by 1-/2-byte Huffman-compressed S2C frames and raw C2S packets) and live symbol promotions (`I → C` in `re/symbols.csv`) are confirmed across `396` S2C frames (`12,170` wire B) and `99` C2S packets (`3,854` wire B) with `0` errors. Remaining `[I]` edge paths (`0xAF 0x81` dead custom-table quirk, `flags == 2` queue-2 raw bypass, `g_NetMode == 2` simulated-lag loopback, and malformed `b0 == 0` headers) are unreached on stock LAN TCP/IP clients.
