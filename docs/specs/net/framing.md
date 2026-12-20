---
spec: net/framing
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [net/messages, save/d2s]
consumed_by: [net/messages]
tags: {C: 97, I: 49, L: 0}
updated: 2026-12-20
---

# Offline LAN TCP/IP wire framing, static Huffman compression and port-4000 join handshake

## Purpose

Over an offline local TCP/IP connection on port `4000`, `Game.exe` wraps every server-to-client (S2C) batch from
[net/messages](messages.md) in a 1- or 2-byte outer length header and a fixed 256-symbol canonical Huffman stream
(after an initial uncompressed 2-byte `S2C 0xAF 0x01` handshake), while client-to-server (C2S) bytes travel raw with no
compression and no outer length framing. Before in-game opcode dispatch (`C2S 0x00..0x66`, `S2C 0x00..0xAE`) starts,
host and joiner complete a pre-game handshake over TCP port `4000` (`C2S 0x67..0x70`, `S2C 0xAF..0xB4`) that checks
reachability, negotiates compression, creates or joins the game, uploads the joining character's [`.d2s`](../save/d2s.md)
save in `<= 255`-byte chunks, transitions `client->state` through `0 → 1 → 2 → 3 → 4`, streams updated `.d2s` bytes back
during play and on exit, and closes the socket cleanly on `C2S 0x69`.

This specification covers strictly offline LAN TCP/IP port-4000 framing, static Huffman compression, and the pre-game
`.d2s` join/save-back handshake ([ADR-0042](../../adrs/0042-scope-lan-wire-framing-and-handshake.md)). No RNG draw occurs
anywhere in this subsystem.

## Overview

```mermaid
flowchart LR
  subgraph Server
    fl["ClientFlushPackets / direct senders"] --> ns["NetSendToClient (cap 516 B)"]
    ns -->|"NetIsLoopback (mode 1 or 2)"| lb["CltLoopbackFrame (raw)"]
    ns -->|"TCP raw: (flags==0 && b0==0xAF) || flags==2"| fsend["FogServerSend (TCP:4000)"]
    ns -->|"TCP compressed"| hc["HuffmanCompress + 1B/2B 0xF0 hdr"] --> fsend
  end
  fsend -->|"TCP port 4000 S2C"| rx["CltRecvThread"]
  rx -->|"comp == 0 (before 0xAF 0x01)"| csf["CltStreamFrame"]
  rx -->|"comp == 1 (after 0xAF 0x01)"| hd["1B/2B hdr + HuffmanDecompress"] --> csf
  csend["ClientSendMsg"] -->|"NetIsLoopback"| lq["Loopback push -> SrvPacketFrame"]
  csend -->|"TCP C2S (uncompressed raw)"| ts["CltTcpSend"] -->|"TCP port 4000 C2S"| fr["FogServerRecvFrame -> SrvPacketFrame"]
```

## Entry points

| When | Function | Tag |
|---|---|---|
| Startup Huffman init (`0x00405C76`) | `fn:sub_0040B0C0_HuffmanInit@0x0040B0C0` → `fn:sub_0040ADB0_HuffmanBuildTables@0x0040ADB0` | [C] I/O map (`0x0040B0C0`, `0x0040ADB0`, `run:2026-12-20-net-huffman-emu`), [I] live call site (`0x00405C76`) |
| Pre-compression byte telemetry | `fn:sub_0040B130_HuffmanRecordStats@0x0040B130` | [C] (`0x0040B130`, `run:2026-12-20-lan-wire`) |
| S2C Huffman compress / decompress | `fn:sub_0040B1B0_HuffmanCompress@0x0040B1B0`, `fn:sub_0040B260_HuffmanDecompress@0x0040B260` | [C] (`0x0040B1B0`, `0x0040B260`, `run:2026-12-20-net-huffman-emu`, `run:2026-12-20-lan-wire`) |
| Server S2C transport send & framing | `fn:sub_0052B330_NetSendToClient@0x0052B330` → `fn:sub_006C03A0_FogServerSend@0x006C03A0` | [C] (`0x0052B330`, `0x006C03A0`, `run:2026-12-20-net-huffman-emu`, `run:2026-12-20-lan-wire`) |
| Client TCP receive loop & S2C stream framer | `fn:sub_0052AB00_CltRecvThread@0x0052AB00` → `fn:sub_0052A8D0_CltStreamFrame@0x0052A8D0` | [C] (`0x0052AB00`, `0x0052A8D0`, `run:2026-12-20-net-huffman-emu`, `run:2026-12-20-lan-wire`) |
| Client raw C2S send | `fn:sub_0052AE50_ClientSendMsg@0x0052AE50` → `fn:sub_0052AE00_CltTcpSend@0x0052AE00` | [C] (`0x0052AE50`, `0x0052AE00`, `run:2026-12-20-lan-wire`) |
| Server raw C2S recv & frame | `fn:sub_006C3470_FogSelectServerThread@0x006C3470` → `fn:sub_006C08A0_FogServerRecvFrame@0x006C08A0` → `fn:sub_0052B100_SrvPacketFrame@0x0052B100` | [C] (`0x006C3470`, `0x006C08A0`, `0x0052B100`, `run:2026-12-20-lan-wire`) |
| Transport init (host listener & client connect) | `fn:sub_0044BC30_CltInitNetTransport@0x0044BC30`, `fn:sub_0052B7A0_NetServerInit@0x0052B7A0`, `fn:sub_006BF760_FogServerCreate@0x006BF760`, `fn:sub_006C3B50_FogSelectServerStart@0x006C3B50`, `fn:sub_0052A750_NetClientInit@0x0052A750`, `fn:sub_0052A680_CltConnectThread@0x0052A680` | [C] (`0x0044BC30`, `0x0052B7A0`, `0x006BF760`, `0x006C3B50`, `0x0052A750`, `0x0052A680`, `run:2026-12-20-lan-wire`) |
| TCP accept (`AF 01`) & disconnect (`Q0 0x70`) | `fn:sub_0052B720_SrvOnClientConnect@0x0052B720`, `fn:sub_0052B750_SrvOnClientDisconnect@0x0052B750` | [C] (`0x0052B720`, `0x0052B750`, `run:2026-12-20-lan-wire`) |
| Server queue-0 dispatch (`C2S 0x67..0x70`) | `fn:sub_0053F100_SrvClientMsgDispatch@0x0053F100` | [C] (`0x0053F100`, `run:2026-12-20-lan-wire`) |
| Client system S2C dispatch (`S2C 0xAF..0xB4`) | `fn:sub_0045C850_CltSysPacketDispatch@0x0045C850` | [C] (`0x0045C850`, `run:2026-12-20-lan-wire`) |
| Client `.d2s` upload (`0x6C`) & server save-back (`0xB3`) | `fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0`, `fn:sub_0052DB10_SrvHandleSaveUpload6C@0x0052DB10`, `fn:sub_0052E110_SendSaveStreamB3@0x0052E110`, `fn:sub_0045C620_CltRecvSaveChunkB3@0x0045C620` | [C] (`0x004781D0`, `0x0052DB10`, `0x0052E110`, `0x0045C620`, `run:2026-12-20-lan-wire`) |
| Client state transition & clean exit (`0x69`) | `fn:sub_005386D0_ClientSetState@0x005386D0`, `fn:sub_005303D0_SrvLeaveGame69@0x005303D0` | [C] (`0x005386D0`, `0x005303D0`, `run:2026-12-20-lan-wire`) |

## Inputs

### Tables

| Anchor | Used for |
|---|---|
| `data:g_NetHuffBitLens@0x007076C0` ([NetHuffmanTable](../../tables/NetHuffmanTable.md)) | 256 `u8` bit lengths (`1..11`, Kraft sum `2048/2048 = 1.0`, no EOS symbol `256`) |
| `data:g_NetHuffBitMasks@0x007077C0` ([NetHuffmanTable](../../tables/NetHuffmanTable.md)) | 16 `u32` bitmasks `(1u << k) - 1` for `k = 0..15` |
| `data:g_SrvPacketSizes@0x00730DC0` ([net/messages § A1](messages.md#a-client-to-server-sizing-framing-drain-and-dispatch)) | Pre-game C2S sizes `0x67..0x70`: `[46, 37, 1, 1, 1, -1, 13, 1, 0, 1]` |
| `data:g_CltPacketSizes@0x00730AE8` ([net/messages § C3](messages.md#c-server-to-client-batching-flushing-framing-and-two-stage-client-dispatch)) | System S2C sizes `0xAF..0xB4`: `[-1, 1, 0, 53, -1, 5]` |

### Runtime state

| State | Type | Source |
|---|---|---|
| `data:g_NetHuffCodes@0x0075B6A0` | `u8[256]` | Runtime canonical codewords (`0x00..0x8B`), built by `HuffmanBuildTables` (`0x0040ADB0`) |
| `data:g_NetHuffDecPtrs@0x0075AFA0` | `u8*[256]` | 8-bit prefix pointers into `g_NetHuffDecPool` (`0x0040ADB0`) |
| `data:g_NetHuffDecPool@0x0075B3A0` | `u8[768]` | 2-level decode node pool (`342` B populated for stock table, `0x0040ADB0`) |
| `data:g_NetMode@0x00882D10` | `u32` | `0` = TCP/IP, `1` = single-player loopback, `2` = 500 ms simulated-lag loopback (`0x0052B7E0`) |
| `g_GameType` (`0x007A0610`) | `u32` | `0` = SP, `6`/`7` = Open host/join, `8` = LAN TCP/IP host, `9` = LAN TCP/IP joiner (`0x0044BC30`) |
| `data:g_CltStreamBuf@0x00882B34` | `StreamBuf*` | `0x7BC` B client S2C buffer (`u8 data[0x7B8]` + `u32 used` at `+0x7B8`, `0x0052AB00`) |
| `data:g_CltSocket@0x00730AE0` | `SOCKET` | Client TCP socket connected to host port `4000` (`0x0052A680`) |
| `data:g_CltConnected@0x00882D04` | `u32` | `1` while client TCP socket is connected, `0` after close/error (`0x0052B050`, `0x0052AD14`) |
| `client->state` (`client+0x04`) | `u32` | Server client handshake phase `0 → 1 → 2 → 3 → 4` (`0x005386D0`) |
| `game->game_type` (`game+0x6A`) | `u8` | `3` = SP, `1` = Open host, `2` = LAN TCP/IP host (`0x00477CB9`, `0x0052E110`) |

### Constants

| Name | Value | Anchor | Tag |
|---|---|---|---|
| TCP listener port | `4000` (`0x0FA0`) | `fn:sub_0052B7A0_NetServerInit@0x0052B7A0`, `fn:sub_006C3B50_FogSelectServerStart@0x006C3B50`, `run:2026-12-20-lan-wire` | [C] |
| S2C 1-byte / 2-byte header switch threshold | `0xF0` (`240`) | `fn:sub_0052B330_NetSendToClient@0x0052B330` (`0x0052B3EA`), `fn:sub_0052AB00_CltRecvThread@0x0052AB00` (`0x0052AC56`), `run:2026-12-20-net-huffman-emu`, `run:2026-12-20-lan-wire` | [C] |
| Max S2C input payload to `NetSendToClient` | `0x204` (`516` B) | `fn:sub_0052B330_NetSendToClient@0x0052B330` (`0x0052B34B`), `run:2026-12-20-net-huffman-emu` | [C] |
| S2C stack compression buffer capacity | `0x408` (`1 032` B) | `fn:sub_0052B330_NetSendToClient@0x0052B330` (`0x0052B3BF`), `run:2026-12-20-net-huffman-emu` | [C] |
| Max `.d2s` upload size (`C2S 0x6C`) | `< 0x2000` (`8 192` B) | `fn:sub_0053F100_SrvClientMsgDispatch@0x0053F100` (`0x0053F2F1`) | [I] |
| `.d2s` chunk payload cap (`C2S 0x6C`, `S2C 0xB3`) | `255` (`0xFF`) B | `fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0`, `fn:sub_0052E110_SendSaveStreamB3@0x0052E110`, `run:2026-12-20-lan-wire` | [C] |
| `C2S 0x68` 1.14d `game_version` | `0x0E` (`14`) | `fn:sub_0053EFF0_SrvJoinPreCheck@0x0053EFF0` (`0x0053F031`), `run:2026-12-20-lan-wire` | [C] |
| `C2S 0x68` `mode_const1` (Expansion / Classic) | `50 CC 5D ED` / `D6 ED 85 21` (LE `u32`) | `fn:sub_00477F70_CltSendJoinGame68@0x00477F70` (0x00477F8E..0x00477FA1), `run:2026-12-20-lan-wire` (Expansion [C]; Classic [I]) | [C]/[I] |
| `C2S 0x68` `mode_const2` | `B6 19 A5 91` (LE `u32`) | `fn:sub_00477F70_CltSendJoinGame68@0x00477F70` (0x00477FA4), `run:2026-12-20-lan-wire` | [C] |
| Max players per LAN game / `listen` backlog | `8` clients / `listen(25)` | `fn:sub_0044BC30_CltInitNetTransport@0x0044BC30`, `fn:sub_0053EFF0_SrvJoinPreCheck@0x0053EFF0` (`0x0053F051`), `fn:sub_006C3B50_FogSelectServerStart@0x006C3B50` | [I] |

## Algorithm

### A. Static Huffman table construction (`HuffmanInit` and `HuffmanBuildTables`)

At startup (0x00405C76), `fn:sub_0040B0C0_HuffmanInit@0x0040B0C0` zeroes the telemetry counters (0x0075B7A0..0x0075BFB7) and invokes `fn:sub_0040ADB0_HuffmanBuildTables@0x0040ADB0` on the 256-byte bit-length table `data:g_NetHuffBitLens@0x007076C0` ([NetHuffmanTable](../../tables/NetHuffmanTable.md)). There is **no** 257th EOS symbol.

```
HuffmanBuildTables(bit_lens: u8[256]) → bool:                                    [C] I/O map (0x0040ADB0, run:2026-12-20-net-huffman-emu)
  1. for s: u32 in 0 ..< 256:                                                    [C] (0x0040AE25..0x0040AE38, run:2026-12-20-net-huffman-emu)
       if bit_lens[s] = 0 or bit_lens[s] >= 16:
         return false
  2. Stable-sort symbols 0..255 by descending bit_lens[s] (15 down to 1),        [C] (0x0040AE55..0x0040AEE9, run:2026-12-20-net-huffman-emu)
     breaking ties by ascending symbol value (0x00..0xFF), into:
       sorted_sym[0..255]: u8, sorted_len[0..255]: u8
     Copy bit_lens[0..255] into g_NetHuffBitLens[0..255].
  3. g_NetHuffCodes[sorted_sym[0]] ← 0                                           [C] (0x0040AEEB..0x0040AF3A, run:2026-12-20-net-huffman-emu)
     for i: u32 in 0 ..< 255:
       shift: u8 ← sorted_len[i] - sorted_len[i + 1]   ; in 0..10
       g_NetHuffCodes[sorted_sym[i + 1]] ←
         (u8)((g_NetHuffCodes[sorted_sym[i]] + 1) >> shift)
  4. pool_pos: u32 ← 0                                                           [C] (0x0040AF3C..0x0040B09A, run:2026-12-20-net-huffman-emu)
     for idx: i32 from 255 down to 0:
       sym: u8 ← sorted_sym[idx]
       len: u8 ← sorted_len[idx]
       code: u8 ← g_NetHuffCodes[sym]
       if len <= 8:
         node_ptr ← &g_NetHuffDecPool[pool_pos]
         g_NetHuffDecPool[pool_pos] ← 0          ; extra = 0
         g_NetHuffDecPool[pool_pos + 1] ← sym
         pool_pos ← pool_pos + 2
         span: u32 ← 1 << (8 - len)
         base: u32 ← (u32)code << (8 - len)
         for k: u32 in 0 ..< span:
           g_NetHuffDecPtrs[base + k] ← node_ptr
       else:                                      ; len in 9..11 for stock table
         extra: u8 ← len - 8
         n: u32 ← 1 << extra
         if (code & (n - 1)) = 0:                 ; lowest codeword in this 8-bit prefix bucket
           node_ptr ← &g_NetHuffDecPool[pool_pos]
           g_NetHuffDecPool[pool_pos] ← extra
           pool_pos ← pool_pos + 1
           ; walk sorted_sym forward from idx, filling n sub-slots:
           ; each symbol s with length slen replicates 1 << (len - slen) times
           fill n bytes in g_NetHuffDecPool[pool_pos ..< pool_pos + n]
           pool_pos ← pool_pos + n
           g_NetHuffDecPtrs[code >> extra] ← node_ptr
  5. return true
```

- [C] **Stock table properties (`data:g_NetHuffBitLens@0x007076C0`).** All 256 symbols have lengths in `1..11` (histogram `{1:1, 4:1, 6:5, 7:15, 8:14, 9:26, 10:86, 11:108}`, Kraft sum `2048/2048 = 1.0`). Because the longest code starts at `0`, every canonical codeword fits in a `u8` (`0x00..0x8B`, max `139` at `0xF8`, length `10`) with `max(0, len - 8)` implicit leading zero bits: `sorted_sym[0] = 0x2F` has 11-bit codeword `00000000000₂`, and `sorted_sym[255] = 0x00` has 1-bit codeword `1₂`. The decode pool consumes exactly `342` bytes of the `768`-byte `g_NetHuffDecPool`. All `256` codes, `256` pointers, and `342` pool bytes matched bit-for-bit under emulation and live memory digests (data:g_NetHuffBitLens@0x007076C0, data:g_NetHuffCodes@0x0075B6A0, data:g_NetHuffDecPtrs@0x0075AFA0, data:g_NetHuffDecPool@0x0075B3A0, fn:sub_0040ADB0_HuffmanBuildTables@0x0040ADB0, run:2026-12-20-net-huffman-emu, run:2026-12-20-lan-wire).

### B. Huffman stream compression and decompression

Both codec routines pack and unpack bits **MSB-first** (0x0040B1B0, 0x0040B260).

```
HuffmanCompress(out: u8*, out_cap: u32, in: u8*, in_len: u32) → u32:             [C] (0x0040B1B0..0x0040B25A, run:2026-12-20-net-huffman-emu, run:2026-12-20-lan-wire)
  1. written: u32 ← 0, cur: u8 ← 0, free_bits: i32 ← 8
  2. for pos: u32 in 0 ..< in_len:
       sym: u8 ← in[pos]
       rem: i32 ← (i32)g_NetHuffBitLens[sym]      ; 1..11
       code: u32 ← (u32)g_NetHuffCodes[sym]       ; implicit leading 0s for rem > 8
       while rem >= free_bits:
         rem ← rem - free_bits
         if out_cap = 0: return 0                 ; output overflow
         out_cap ← out_cap - 1
         out[written] ← cur | (u8)(code >> rem)   ; MSB-first (0x0040B207 shr)
         written ← written + 1
         free_bits ← 8
         cur ← 0
       if rem > 0:
         free_bits ← free_bits - rem
         cur ← cur | (u8)(code << free_bits)      ; (0x0040B224 shl)
  3. if free_bits < 8:
       if out_cap = 0: return 0                   ; output overflow (0x0040B24C)
       out[written] ← cur                         ; trailing 1..7 LSBs are 0
       written ← written + 1
  4. return written                               ; returns 0 when in_len = 0

HuffmanDecompress(out: u8*, out_cap: u32, in: u8*, in_len: u32) → u32:           [C] (0x0040B260..0x0040B310, run:2026-12-20-net-huffman-emu, run:2026-12-20-lan-wire)
  1. written: u32 ← 0, pos: u32 ← 0
     acc: u32 ← 0, free_bits: i32 ← 32
  2. loop:
       while free_bits >= 8 and pos < in_len:
         free_bits ← free_bits - 8
         acc ← acc | ((u32)in[pos] << free_bits)  ; MSB-aligned (0x0040B290 shl)
         pos ← pos + 1
       node: u8* ← g_NetHuffDecPtrs[acc >> 24]    ; top 8 bits (0x0040B2AD)
       extra: u32 ← (u32)node[0]                  ; 0..3
       sub: u32 ← (acc >> (24 - extra)) & g_NetHuffBitMasks[extra]  ; (0x0040B2BD..0x0040B2C2)
       sym: u8 ← node[1 + sub]
       blen: u32 ← (u32)g_NetHuffBitLens[sym]     ; 1..11 (0x0040B2D0)
       free_bits ← free_bits + (i32)blen
       if free_bits > 32:                         ; (0x0040B2D6..0x0040B2D9)
         return written                           ; clean EOF on 0..7 trailing 0 bits
       if out_cap = 0: return 0                   ; output overflow (0x0040B308)
       out_cap ← out_cap - 1
       out[written] ← sym
       written ← written + 1
       acc ← acc << blen                          ; (0x0040B2F5 shl)
```

- [C] **Trailing zero-bit termination without an EOS symbol.** When all `in_len` input bytes have been consumed, `acc` holds only `0..7` trailing zero padding bits in its high positions, which match the all-zeros prefix of symbol `0x2F` (`blen = 11`). Adding `11` pushes `free_bits` from `25..32` to `36..43 > 32`, exiting without emitting a byte. Conversely, any non-zero `1` bit in the trailing padding matches symbol `0x00` (`1₂`, `blen = 1`) and emits a spurious `0x00` byte. Verified across all `8` bit-alignment residues (`mod 0..7`), `68` direct codec emulation cases (`run:2026-12-20-net-huffman-emu`), and `25/25` live `HDEC` client decompressions (`run:2026-12-20-lan-wire`). (fn:sub_0040B1B0_HuffmanCompress@0x0040B1B0, fn:sub_0040B260_HuffmanDecompress@0x0040B260, 0x0040B2D6, run:2026-12-20-net-huffman-emu, run:2026-12-20-lan-wire)

### C. S2C outer framing (`NetSendToClient`), client receive loop (`CltRecvThread`) and raw C2S

```
FrameS2C / NetSendToClient(flags: u8, client_id: u32, buf: u8*, len: u32) → u32:  [C] (0x0052B330..0x0052B46C, run:2026-12-20-net-huffman-emu, run:2026-12-20-lan-wire)
  1. Assert len <= 0x204 (516 B); fatal exit if exceeded.                        [C] (0x0052B34B..0x0052B375, run:2026-12-20-net-huffman-emu)
  2. if NetIsLoopback() != 0:                     ; g_NetMode in {1, 2}          [C] mode 1 (0x0052B383, run:2026-12-20-netmsg, run:2026-12-20-net-huffman-emu); [I] mode 2 live
       CltLoopbackFrame(buf, len)
       return len
  3. if flags = 0 and buf[0] = 0xAF:                                             [C] (0x0052B39D..0x0052B3A6, run:2026-12-20-net-huffman-emu, run:2026-12-20-lan-wire)
       ok ← FogServerSend(g_NetCtx, client_id, buf, len)   ; raw AF 01, no stats
       return ok ? len : 0
  4. HuffmanRecordStats(buf, len)                                                [C] (0x0052B3B0, run:2026-12-20-lan-wire)
  5. if flags = 2:                                ; queue-2 host msgs only       [C] I/O map (0x0052B3B5..0x0052B3B9, run:2026-12-20-net-huffman-emu); [I] live LAN
       ok ← FogServerSend(g_NetCtx, client_id, buf, len)   ; raw bypass
       return ok ? len : 0
  6. stack_buf: u8[0x40A]                         ; 2 B header headroom + 0x408 B [C] (0x0052B3BF..0x0052B3DC, run:2026-12-20-net-huffman-emu, run:2026-12-20-lan-wire)
     comp_len: u32 ← HuffmanCompress(&stack_buf[2], 0x408, buf, len)
     Assert comp_len != 0; fatal exit if 0.
  7. total: u32 ← comp_len + 1                                                   [C] (0x0052B3E1..0x0052B45C, run:2026-12-20-net-huffman-emu, run:2026-12-20-lan-wire)
     if total < 0xF0:                             ; comp_len <= 238, total in 2..239
       stack_buf[1] ← (u8)total
       ok ← FogServerSend(g_NetCtx, client_id, &stack_buf[1], total)
     else:                                        ; comp_len >= 239, total in 241..1034
       total ← total + 1                          ; total = comp_len + 2 (240 never emitted)
       stack_buf[0] ← (u8)((total >> 8) | 0xF0)
       stack_buf[1] ← (u8)(total & 0xFF)
       ok ← FogServerSend(g_NetCtx, client_id, &stack_buf[0], total)
     return ok ? total : 0
```

```
CltRecvThread_UnframeLoop(raw_buf: u8[0x9C0], pending: u32, comp_on: bool):      [C] (0x0052AB00..0x0052AD06, run:2026-12-20-net-huffman-emu, run:2026-12-20-lan-wire)
  1. When comp_on = false:                                                       [C] (0x0052ACD1..0x0052AD06, run:2026-12-20-lan-wire)
       recv raw bytes directly into g_CltStreamBuf.data + g_CltStreamBuf.used
       comp_on ← CltStreamFrame()                 ; returns true on 0xAF with pkt[1] != 0
  2. When comp_on = true:                                                        [C] (0x0052ABF0..0x0052ACCF, run:2026-12-20-net-huffman-emu, run:2026-12-20-lan-wire)
       recv raw TCP bytes into raw_buf + pending (up to 0x5B4 B per recv)
       pos: u32 ← 0
       while pending >= 2:
         b0: u8 ← raw_buf[pos]
         if b0 < 0xF0:
           frame_len: u32 ← (u32)b0
         else:
           frame_len ← (((u32)(b0 & 0x0F)) << 8) + (u32)raw_buf[pos + 1]
         if pending < frame_len:
           break                                  ; wait for more TCP bytes
         hdr_len: u32 ← (frame_len < 0xF0) ? 1 : 2      ; (0x0052AC56..0x0052AC5E)
         decomp_len: u32 ← HuffmanDecompress(
           &g_CltStreamBuf.data[g_CltStreamBuf.used],
           0x7B8 - g_CltStreamBuf.used,
           &raw_buf[pos + hdr_len],
           frame_len - hdr_len)
         g_CltStreamBuf.used ← g_CltStreamBuf.used + decomp_len
         pos ← pos + frame_len
         pending ← pending - frame_len
       CltStreamFrame()                           ; slices S2C 0x00..0xAE vs 0xAF..0xB4
       if pending > 0:
         memmove(&raw_buf[0], &raw_buf[pos], pending)
```

- [C] **Live S2C framing parity.** Across `396/396` `NetSendToClient` → `FogServerSend` TCP sends in `run:2026-12-20-lan-wire`, `3` raw `AF 01` frames, `376` 1-byte headers (`< 0xF0`), and `17` 2-byte headers (`>= 0xF0`, including `F0 F8` = 248 B, `F0 F9` = 249 B, `F0 FA` = 250 B, `F0 FF` = 255 B, `F1 00` = 256 B) compressed `18,307` uncompressed bytes into `12,170` wire bytes (`0.665` ratio) and decoded into `942` S2C packets across `62` opcodes with `0` framing, bit-remainder, or unaccounted-byte errors. (fn:sub_0052B330_NetSendToClient@0x0052B330, fn:sub_006C03A0_FogServerSend@0x006C03A0, fn:sub_0052AB00_CltRecvThread@0x0052AB00, run:2026-12-20-lan-wire)
- [C] **C2S TCP traffic is never compressed and never length-framed.** When `NetIsLoopback() == 0`, `fn:sub_0052AE50_ClientSendMsg@0x0052AE50` calls `fn:sub_0052AE00_CltTcpSend@0x0052AE00` (`send(g_CltSocket, buf, len, 0)` raw bytes), and the server feeds raw `ws2_32!recv` bytes straight through `fn:sub_006C08A0_FogServerRecvFrame@0x006C08A0` → `fn:sub_0052B100_SrvPacketFrame@0x0052B100` (`3,854` raw C2S wire bytes / `99` packets across `16` opcodes decoded with `0` unaccounted bytes in `run:2026-12-20-lan-wire`). (fn:sub_0052AE50_ClientSendMsg@0x0052AE50, fn:sub_0052AE00_CltTcpSend@0x0052AE00, fn:sub_006C08A0_FogServerRecvFrame@0x006C08A0, 0x006C0911, run:2026-12-20-lan-wire)
- [I] **Unexercised `CltRecvThread` and `CltStreamFrame` edge paths.** `CltRecvThread` polls with `select()` timeout `100,000` µs (`0x186A0`; 0x0052AB30..0x0052AB67) and clears `g_CltConnected = 0` under the client network critical section (0x00882CE8) on `recv <= 0` (0x0052AD14..0x0052AD9E). A malformed `b0 == 0` byte would pass `frame_len - hdr_len = 0 - 1 = 0xFFFFFFFF` to `HuffmanDecompress`, and a malformed 2-byte header encoding `frame_len < 0xF0` would compute `hdr_len = 1` (0x0052AC56..0x0052AC5E). In `CltStreamFrame` (0x0052A988..0x0052A9E8), if `S2C 0xAF` ever arrived with `pkt[1] == 0x81`, it attempts to unpack 128 bytes into 256 4-bit nibbles (`nibble + 1`) and rebuild the Huffman table via `HuffmanBuildTables`, but reads from `pkt + 1` (0x0052A991, 0x0052A9A5) instead of `pkt + 2` — consuming the `0x81` flag byte itself and dropping byte `129`; stock 1.14d servers always send `{0xAF, 0x01}`. (fn:sub_0052AB00_CltRecvThread@0x0052AB00, fn:sub_0052A8D0_CltStreamFrame@0x0052A8D0, 0x0052A991, 0x0052AC56)

### D. TCP port-4000 listener, client connect and reachability probe

```mermaid
sequenceDiagram
  participant C as Joining Client (TCP)
  participant S as Hosting Server (TCP:4000)
  Note over C,S: Phase A: IP-box OK reachability probe (cid=2)
  C->>S: TCP connect(host_ip, 4000)
  S-->>C: Raw S2C 0xAF 0x01 (2 B)
  C->>S: TCP close (0 C2S bytes -> server injects Q0 0x70)
  Note over C,S: Phase B: Character-select OK join connection (cid=3)
  C->>S: TCP connect(host_ip, 4000)
  S-->>C: Raw S2C 0xAF 0x01 (enables S2C Huffman)
  C->>S: C2S 0x68 (37 B) JoinGame [or Host: C2S 0x67 (46 B)]
  C->>S: C2S 0x6C (7 + chunk_len B, repeated) .d2s upload
  S-->>C: S2C 0x01 GameFlags, 0x00 GameLoading, 0x02 LoadSuccess (state = 1)
  C->>S: C2S 0x6B (1 B) EnterGame
  S-->>C: Initial player state + S2C 0x03 LoadAct (state = 2)
  S-->>C: Room and unit sync (state = 3)
  S-->>C: S2C 0x04 LoadComplete (state = 4 -> net/messages loop)
  loop In-game play (state == 4)
    C->>S: C2S 0x00..0x66 + C2S 0x6D Ping (13 B)
    S-->>C: S2C 0x00..0xAE + S2C 0x8F Pong (33 B) + throttled S2C 0xB3
  end
  C->>S: C2S 0x69 (1 B) LeaveGame
  S-->>C: S2C 0xB3 chunks -> S2C 0xB0 (03 20 80) -> flushed S2C 0x05 0x06 (03 61 08)
  Note over S: Sleep(100 ms) then close TCP socket (Q0 0x70)
```

1. **Transport init (`fn:sub_0044BC30_CltInitNetTransport@0x0044BC30`).**
   - [C] **LAN TCP/IP Host (`g_GameType == 8`):** calls `fn:sub_0052B7A0_NetServerInit@0x0052B7A0` (`net_mode = 0, force_select = 1`; 0x0044BC5E) and then starts the local host's own client socket to `127.0.0.1:4000` via `fn:sub_0052A750_NetClientInit@0x0052A750` (`net_mode = 0, host_ip`; 0x0044BD25). (fn:sub_0044BC30_CltInitNetTransport@0x0044BC30, fn:sub_0052B7A0_NetServerInit@0x0052B7A0, fn:sub_0052A750_NetClientInit@0x0052A750, run:2026-12-20-lan-wire)
   - [C] **LAN TCP/IP Joiner (`g_GameType == 9`):** skips `NetServerInit` and calls `NetClientInit(net_mode = 0, target_ip)` directly. (fn:sub_0044BC30_CltInitNetTransport@0x0044BC30, fn:sub_0052A750_NetClientInit@0x0052A750, run:2026-12-20-lan-wire)
   - [I] **Open modes (`g_GameType` `6`/`7`) and per-game cap:** Open host/join follow the same server/client branches; `CltInitNetTransport` sets the per-game client cap to `8` (0x0052B250). (fn:sub_0044BC30_CltInitNetTransport@0x0044BC30)
2. **Server listener (`FogServerCreate` → `FogSelectServerStart`).**
   - [C] `NetServerInit` calls `fn:sub_006BF760_FogServerCreate@0x006BF760` with `net_mode = 0`, `worker_count = 3`, `port = 4000` (`0x0FA0`), `force_select = 1`, and callbacks `SrvPacketFrame`, `SrvOnClientConnect`, `SrvOnClientDisconnect`, `SrvOnLoopbackSend`. Because `force_select == 1`, `NetCtx+0x00` (`use_iocp`) is forced to `0` (0x006BFA64..0x006BFA72) and `fn:sub_006C3B50_FogSelectServerStart@0x006C3B50` starts `fn:sub_006C3470_FogSelectServerThread@0x006C3470` (`SRVSTART port=4000 netmode=0` in `run:2026-12-20-lan-wire`). On `accept()`, `SrvOnClientConnect` immediately sends raw `{0xAF, 0x01}`; on `recv <= 0` / close, `SrvOnClientDisconnect` injects a synthetic 1-byte queue-0 packet `{0x70}` (`CONN`/`DISC` on `cid=1, 2, 3` in `run:2026-12-20-lan-wire`). (fn:sub_0052B7A0_NetServerInit@0x0052B7A0, fn:sub_006BF760_FogServerCreate@0x006BF760, fn:sub_006C3B50_FogSelectServerStart@0x006C3B50, fn:sub_0052B720_SrvOnClientConnect@0x0052B720, fn:sub_0052B750_SrvOnClientDisconnect@0x0052B750, run:2026-12-20-lan-wire)
   - [I] `FogSelectServerStart` creates `socket(AF_INET, SOCK_STREAM, 0)`, sets `TCP_NODELAY`, `SO_KEEPALIVE`, `SO_REUSEADDR`, and non-blocking `FIONBIO`, binds `INADDR_ANY:4000`, and calls `listen(s, 25)`. Across the entire `.text` section, all `5` genuine `ws2_32!socket` call sites (0x0051F417, 0x0051F759, 0x0052A6A2, 0x006C3173, 0x006C3B77) pass `SOCK_STREAM` (zero `SOCK_DGRAM` UDP sockets). (fn:sub_006C3B50_FogSelectServerStart@0x006C3B50, 0x0051F417, 0x0051F759, 0x0052A6A2, 0x006C3173, 0x006C3B77)
3. **Joiner TCP reachability probe (`cid=2`) and connect wait.**
   - [C] When a remote joiner enters the host IP and clicks OK, it opens an initial TCP connection (`cid=2`) to port `4000`, receives raw `AF 01` (`2` B), sends **`0` C2S bytes**, and immediately closes (`DISC`, synthetic `Q0 0x70`) before presenting character select; clicking OK on character select opens the actual join connection (`cid=3`). On each connection, `fn:sub_0052A680_CltConnectThread@0x0052A680` connects `g_CltSocket` to port `4000`, `fn:sub_0044BBB0_CltPollConnect@0x0044BBB0` → `fn:sub_0052B050_CltWaitConnectStartRecv@0x0052B050` sets `g_CltConnected = 1` and spawns `CltRecvThread`, and `fn:sub_0044BAD0_CltWaitInitAF@0x0044BAD0` pumps `CltSysQueuePop` → `CltSysPacketDispatch` until `S2C 0xAF` sets the client-initialized flag (0x007A0618) to `1` (`10,000` ms timeout `[I]`). (fn:sub_0052A680_CltConnectThread@0x0052A680, fn:sub_0044BBB0_CltPollConnect@0x0044BBB0, fn:sub_0052B050_CltWaitConnectStartRecv@0x0052B050, fn:sub_0044BAD0_CltWaitInitAF@0x0044BAD0, run:2026-12-20-lan-wire)

### E. Pre-game C2S (`0x67..0x70`) and system S2C (`0xAF..0xB4`) opcodes

#### E1. Pre-game C2S opcodes (queue 0, raw uncompressed TCP)

`fn:sub_0052B100_SrvPacketFrame@0x0052B100` routes C2S opcodes `0x67..0x70` to server queue 0, drained by `fn:sub_0052CFE0_SrvDrainMessages@0x0052CFE0` into `fn:sub_0053F100_SrvClientMsgDispatch@0x0053F100` (10-entry jump table at `0x0053F39C`).

| Opcode | Len (B) | Sender | Server handler | Semantics | Tag |
|---|---:|---|---|---|---|
| `0x67` | `46` | `fn:sub_00477CA0_ClientGameCreateMsg@0x00477CA0` | `fn:sub_0052C330_SrvValidateCreate67@0x0052C330`, `fn:sub_00530BF0_GameCreate@0x00530BF0` | **CreateGame** (host/SP). See § E2. | [C] (`0x00477CA0`, `0x00530BF0`, `run:2026-12-20-lan-wire`) |
| `0x68` | `37` | `fn:sub_00477F70_CltSendJoinGame68@0x00477F70` ([I]) | `fn:sub_0053EFF0_SrvJoinPreCheck@0x0053EFF0`, `fn:sub_0052C690_SrvValidateJoin68@0x0052C690`, `fn:sub_0052FA50_SrvJoinGame68@0x0052FA50` | **JoinGame** (remote joiner). See § E3. | [C] (`0x0052FA50`, `run:2026-12-20-lan-wire`) |
| `0x69` | `1` | `fn:sub_00477EE0_CltSendLeaveGame69@0x00477EE0` | `0x0052C8E0` (`state == 4`), `fn:sub_005303D0_SrvLeaveGame69@0x005303D0` | **LeaveGame** (Save and Exit). See § G3. | [C] (`0x005303D0`, `run:2026-12-20-lan-wire`) |
| `0x6A` | `1` | `fn:sub_00478010_CltSendGameListQuery6A@0x00478010` (`0` callers) | `fn:sub_0052E9B0_SrvHandleGameList6A@0x0052E9B0` → `fn:sub_0052E8E0_SrvSendGameListB2@0x0052E8E0` | **QueryGameList**: replies 53-byte `S2C 0xB2` per game + sentinel `game_id = 0xFFFF`. Dead in 1.14d client. | [I] (`0x00478010`, `0x0052E9B0`) |
| `0x6B` | `1` | `fn:sub_00477DA0_CltSendEnterGame6B@0x00477DA0` | `0x0052C550` (`state == 1`), `fn:sub_00530190_SrvJoinAct@0x00530190` | **EnterGame**: loads `.d2s`, spawns player (`state 1 → 2 → 3 → 4`). See § G1. | [C] (`0x00477DA0`, `0x00530190`, `run:2026-12-20-lan-wire`) |
| `0x6C` | `7 + pkt[1]` | `fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0` | `fn:sub_0052DB10_SrvHandleSaveUpload6C@0x0052DB10` → `fn:sub_00538CE0_ClientAppendSaveChunk@0x00538CE0` | **SaveUploadChunk**: `.d2s` upload in `<= 255` B chunks + 1 pad byte. See § F1. | [C] (`0x004781D0`, `0x0052DB10`, `run:2026-12-20-lan-wire`) |
| `0x6D` | `13` | `fn:sub_00477DD0_CltSendPing6D@0x00477DD0` | `0x0053F18F` → `0x0052C400` → `0x005389A0` | **Ping**: `+1 u32 tick`, `+5 u32 delay_div2`, `+9 u32 opaque_param`; server replies 33 B `S2C 0x8F` Pong (`45` pairs in `run:2026-12-20-lan-wire`). | [C] (`0x00477DD0`, `0x0053F18F`, `run:2026-12-20-lan-wire`) |
| `0x6E` | `1` | *(none)* | `fn:sub_00530270_SrvHandleDrop6E@0x00530270` → `0x0052CAF0` | **Drop/Timeout**: cleans up dropped client. | [I] (`0x00530270`) |
| `0x6F` | `0` | *(none)* | `0x0053F276` (no-op) | Disabled (`SrvPacketGetSize` returns `0`). | [I] (`0x0053F276`) |
| `0x70` | `1` | *(server-internal synthetic)* | `0x0053F369` | **DisconnectNotify**: injected locally into queue 0 by `SrvOnClientDisconnect` on socket close; never sent on wire (`cid=2, 3, 1` in `run:2026-12-20-lan-wire`). | [C] (`0x0052B750`, `0x0053F369`, `run:2026-12-20-lan-wire`) |

#### E2. `C2S 0x67` (`CreateGame`, 46 B) layout

- [C] **Wire layout (`fn:sub_00477CA0_ClientGameCreateMsg@0x00477CA0`).** Confirmed live on host `cid=1` (`name=''`, `type=2`, `class=1`, `char='MpNovaHost'`, `flags = (1 << 20) | (1 << 2)`, `locale=0`); refusal branches in `fn:sub_0052C330_SrvValidateCreate67@0x0052C330` stay `[I]`. (fn:sub_00477CA0_ClientGameCreateMsg@0x00477CA0, fn:sub_0052C330_SrvValidateCreate67@0x0052C330, run:2026-12-20-lan-wire)

| Offset | Size | Type | Field | Semantics |
|---:|---:|---|---|---|
| `+0` | 1 | `u8` | `opcode` | `0x67` |
| `+1` | 16 | `char[16]` | `game_name` | NUL-terminated (`""` for local TCP/IP host; server checks NUL within 16 B at `0x0052C330` `[I]`) |
| `+17` | 1 | `u8` | `game_type` | From `g_GameType` (0x00477CB9–0x00477CE3): `0` (SP) → `3`, `6` (Open Host) → `1` `[I]`, `8` (LAN Host) → `2` `[C]`, other → `0` `[I]`. Stored at `game+0x6A`. |
| `+18` | 1 | `u8` | `char_class` | `0..6` (server validates `< 7` at `0x0052C330` `[I]`) |
| `+19` | 1 | `u8` | `arena_template` | From client game-config struct `+0x20D` (0x007A0438) |
| `+20` | 1 | `u8` | `arena_unk_210` | From client game-config struct `+0x210` (0x007A0438) |
| `+21` | 16 | `char[16]` | `char_name` | NUL-terminated character name (server checks NUL within 16 B at `0x0052C330` `[I]`) |
| `+37` | 2 | `u16 LE` | `arena_flags` | From client game-config struct `+0x207` (0x007A0438) |
| `+39` | 4 | `u32 LE` | `game_flags` | Defaults to `(1 << 20) | (1 << 2)` (`1,048,580`) if `0`; server requires `(game_flags & 0x6) != 0` `[I]` (0x0052C330). Bit 11 (`0x800`) = Hardcore, bits 12..14 = difficulty (`0..2`), bit 20 (`0x100000`) = Expansion, bit 21 (`0x200000`) = Ladder. |
| `+43` | 1 | `u8` | `cfg_20e` | From client game-config struct `+0x20E` (0x007A0438) |
| `+44` | 1 | `u8` | `cfg_20f` | From client game-config struct `+0x20F` (0x007A0438) |
| `+45` | 1 | `u8` | `locale` | From `fn:LNG_GetLanguageIndex@0x00525150`; server validates `<= 0x0E` `[I]` |

#### E3. `C2S 0x68` (`JoinGame`, 37 B) layout and pre-checks

- [C] **Wire layout (`fn:sub_00477F70_CltSendJoinGame68@0x00477F70`).** Confirmed live on joiner `cid=3` (`token=1`, `ver=0x0E`, `mode_const1 = 50 CC 5D ED` LE, `mode_const2 = B6 19 A5 91` LE, `class=1`, `char='MpTankJoin'`, `locale=0`); Classic `mode_const1` (`D6 ED 85 21` LE), client sender `fn:sub_00477F70_CltSendJoinGame68@0x00477F70`, and server refusal branches stay `[I]`. (fn:sub_00477F70_CltSendJoinGame68@0x00477F70, fn:sub_0052FA50_SrvJoinGame68@0x0052FA50, run:2026-12-20-lan-wire)

| Offset | Size | Type | Field | Semantics |
|---:|---:|---|---|---|
| `+0` | 1 | `u8` | `opcode` | `0x68` |
| `+1` | 4 | `u32 LE` | `game_hash` | `0` in local LAN join |
| `+5` | 2 | `u16 LE` | `game_token` | Must be `1` for local LAN host (0x0053EFF9) |
| `+7` | 1 | `u8` | `char_class` | `0..6` |
| `+8` | 4 | `u32 LE` | `game_version` | `0x0E` (`14`) in 1.14d |
| `+12` | 4 | `u32 LE` | `mode_const1` | LE bytes `50 CC 5D ED` (`3 982 347 344`, Expansion `[C]`; Classic `562 425 302` plus `3 419 922 042` mod `2^32`); LE bytes `D6 ED 85 21` (`562 425 302`, Classic `[I]`) (0x00477F8E–0x00477FA1) |
| `+16` | 4 | `u32 LE` | `mode_const2` | Constant LE bytes `B6 19 A5 91` (`2 443 516 342`; 0x00477FA4) |
| `+20` | 1 | `u8` | `locale` | From `fn:LNG_GetLanguageIndex@0x00525150` (`0` observed live) |
| `+21` | 16 | `char[16]` | `char_name` | NUL-terminated character name (trailing bytes after NUL carry uninitialized client stack bytes, observed live) |

```
SrvHandleJoinGame68(cid: u32, pkt: u8[37]):
  1. Pre-check (SrvJoinPreCheck):                                                [I] (0x0053EFF0..0x0053F0F8)
       if pkt.game_token != 1 or no active game: reject(cid, 0x06); return
       if pkt.game_version != 0x0E:              reject(cid, 0x10); return
       if game.num_clients >= 8:                 reject(cid, 0x0F); return
       if pkt.char_name[0] = 0 or pkt.char_name[1] = 0
          or duplicate char_name in game:        reject(cid, 0x06); return
  2. Validate fields (SrvValidateJoin68):                                        [I] (0x0052C690..0x0052C750)
       verify NUL within 16 B, locale < 0x0E, char_class < 7, name alphabet (0x0052C5B0);
       on failure: reject and disconnect.
  3. Accept (SrvJoinGame68):                                                     [C] (0x0052FA50, 0x0052C260, 0x005386D0, run:2026-12-20-lan-wire)
       ClientCreate(cid)                          ; client.state = 0
       queue S2C 0x01 GameFlags (8 B)
       queue S2C 0x00 GameLoading (1 B)
       ClientSetState(client, 1)                  ; client.state = 1
       queue S2C 0x02 GameLogonSuccess (1 B)
```

#### E4. System S2C opcodes (`0xAF..0xB4`)

`fn:sub_0052A8D0_CltStreamFrame@0x0052A8D0` routes S2C opcodes `>= 0xAF` into the client system queue (`fn:sub_0052A8B0_CltSysQueuePop@0x0052A8B0` → `fn:sub_0045C850_CltSysPacketDispatch@0x0045C850`).

| Opcode | Len (B) | Server sender | Client handler | Semantics | Tag |
|---|---:|---|---|---|---|
| `0xAF` | `2` | `fn:sub_0052B720_SrvOnClientConnect@0x0052B720` (`{0xAF, 0x01}` raw on TCP `[C]`); `fn:sub_0052B780_CltSendLoopbackInitAF@0x0052B780` (`{0xAF, 0x00}` loopback `[I]`) | `0x0045C86A`: `dword [0x007A0618] = 1` | **CompressionNegotiate**: `pkt[1] != 0` enables TCP S2C Huffman decompression in `CltStreamFrame` (`3` live `AF 01` frames in `run:2026-12-20-lan-wire`). | [C] (`0x0052B720`, `0x0052A8D0`, `run:2026-12-20-lan-wire`) |
| `0xB0` | `1` | `fn:sub_0053B220_SendGameEndB0@0x0053B220` | `0x0045C878`: `dword [0x007A0618] = 0` | **GameEnd**: server disconnect signal (`2` live compressed frames `03 20 80` in `run:2026-12-20-lan-wire`). | [C] (`0x0053B220`, `0x0045C878`, `run:2026-12-20-lan-wire`) |
| `0xB1` | `0` | *(none)* | No-op | Disabled (`CltPacketGetSize` returns `0`). | [I] (`data:g_CltPacketSizes@0x00730AE8`) |
| `0xB2` | `53` | `fn:sub_0053B1B0_SendJoinInfoB2@0x0053B1B0` | `0x0045C850` default (`ret` — ignored) | **GameListEntry**: `+1 char[16] game_name`, `+17 u8[32] uninitialized stack`, `+49 u16 player_count`, `+51 u16 game_id` (`0xFFFF` end sentinel). Unused. | [I] (`0x0053B1B0`, `0x0045C850`) |
| `0xB3` | `7 + pkt[1]` | `fn:sub_0052E110_SendSaveStreamB3@0x0052E110` | `fn:sub_0045C620_CltRecvSaveChunkB3@0x0045C620` → `fn:sub_0045C520_CltWriteSavedD2S@0x0045C520` | **SaveStreamChunk**: `.d2s` save-back (`18` chunks / `3` complete save-backs in `run:2026-12-20-lan-wire`). See § F2. | [C] (`0x0052E110`, `0x0045C620`, `run:2026-12-20-lan-wire`) |
| `0xB4` | `5` | `fn:sub_0053B260_SendJoinRejectB4@0x0053B260` | `fn:sub_0045C6D0_CltHandleJoinRejectB4@0x0045C6D0` | **JoinReject**: `{0xB4, u32 LE reason}`. See § G2. | [I] (`0x0053B260`, `0x0045C6D0`) |

### F. Character `.d2s` upload (`C2S 0x6C`) and save-back (`S2C 0xB3`)

#### F1. Client `.d2s` upload (`C2S 0x6C`)

- [C] **Immediate send before `S2C 0x02`.** Immediately after transmitting `C2S 0x67` (0x0044F45E) or `C2S 0x68` (0x0044F4B0), before pumping `S2C 0x01`/`0x02`, the join launcher (0x0044E200, 0x0044E28C..0x0044E2AE) calls `fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0` with argument `1` whenever `g_GameType` is `8` or `9` (`6`/`7` Open modes `[I]`). Because TCP is FIFO and `C2S 0x6B` is sent only after `CltSendSaveUpload6C` returns and `S2C 0x02` is pumped, every `0x6C` chunk arrives before `0x6B` (interleaved `0x6D` pings may appear between chunks). (fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0, 0x0044E2AA, run:2026-12-20-lan-wire)

| Offset | Size | Type | Field | Notes |
|---:|---:|---|---|---|
| `+0` | 1 | `u8` | `opcode` | `0x6C` |
| `+1` | 1 | `u8` | `chunk_len` | `0xFF` (`255`) for each full chunk; final chunk has `total_size mod 255` |
| `+2` | 4 | `u32 LE` | `total_size` | Total `.d2s` byte length |
| `+6` | `chunk_len` | `u8[]` | `data` | Slice of `.d2s` bytes |
| `+6 + chunk_len` | 1 | `u8` | `pad` | **1 uninitialized stack pad byte** (`SrvPacketGetSize` and `CltSendSaveUpload6C` both use `chunk_len + 7`; live values `0xBA`/`0x67` observed) |

```
CltSendSaveUpload6C(d2s_bytes: u8*, total_size: u32):                            [C] non-zero rem (0x004781D0..0x00478340, run:2026-12-20-lan-wire); [I] rem == 0 trailing chunk
  1. full_chunks: u32 ← total_size ÷ 255
     rem: u32 ← total_size mod 255
  2. for i: u32 in 0 ..< full_chunks:
       send raw { 0x6C, 0xFF, u32_le(total_size), d2s_bytes[i*255 ..< (i+1)*255], pad_byte }
  3. send raw { 0x6C, (u8)rem, u32_le(total_size), d2s_bytes[full_chunks*255 ..< total_size], pad_byte }
     ; note: sends a 7-byte packet with chunk_len = 0 even when rem = 0 [I] (0x004781D0)

SrvHandleSaveUpload6C(client, pkt: u8*):
  1. if pkt.total_size >= 0x2000: fail assertion / reject upload                 [I] (0x0053F2F1)
  2. if client.upload_buf = NULL (client+0x17C):                                 [C] (0x00538CE0, run:2026-12-20-lan-wire)
       allocate client.upload_buf[pkt.total_size]
       client.upload_total (client+0x180) ← pkt.total_size
       client.upload_rcvd  (client+0x188) ← 0
  3. copy pkt[6 ..< 6 + pkt.chunk_len] to client.upload_buf[client.upload_rcvd]  [C] (0x00538CE0, run:2026-12-20-lan-wire)
     ; ignores trailing pad byte at pkt[6 + pkt.chunk_len]
     client.upload_rcvd ← client.upload_rcvd + pkt.chunk_len
     verify client.upload_rcvd <= client.upload_total
  4. if client.upload_rcvd = client.upload_total:                                [C] (0x00538CE0, run:2026-12-20-lan-wire)
       client.flags (client+0x3D4) ← client.flags | 0x08
       client.save_tag (client+0x18C) ← ComputeSaveHeaderTag(client.upload_buf)  ; 0x00531E30
```

#### F2. Server `.d2s` save-back (`S2C 0xB3`)

- [C] **Save-back wire layout (`fn:sub_0052E110_SendSaveStreamB3@0x0052E110`).** In LAN TCP/IP games (`game+0x6A == 2` `[C]`; Open `== 1` `[I]`), the server serializes updated `.d2s` bytes and sends them directly via `NetSendToClient(flags=0)` in `<= 255`-byte chunks (`chunk_len + 7` bytes total; `18` chunks / `3` complete save-backs matched `out-host.d2s` and `out-join.d2s` byte-for-byte in `run:2026-12-20-lan-wire`). (fn:sub_0052E110_SendSaveStreamB3@0x0052E110, fn:sub_0045C620_CltRecvSaveChunkB3@0x0045C620, fn:sub_0045C520_CltWriteSavedD2S@0x0045C520, run:2026-12-20-lan-wire)

| Offset | Size | Type | Field | Notes |
|---:|---:|---|---|---|
| `+0` | 1 | `u8` | `opcode` | `0xB3` |
| `+1` | 1 | `u8` | `chunk_len` | `min(255, remaining)` (`1..255`); total packet length = `chunk_len + 7` |
| `+2` | 1 | `u8` | `is_first` | `1` when `offset == 0`, else `0` |
| `+3` | 4 | `u32 LE` | `total_size` | Total `.d2s` byte length |
| `+7` | `chunk_len` | `u8[]` | `data` | Slice of serialized `.d2s` bytes |

- [C] **Throttled play streaming vs exit drain.** During play, `ClientFlushPackets` calls `SendSaveStreamB3` to interleave `<= 255`-byte chunks with game flushes (`6` chunks observed interleaved on host `cid=1` after joiner exit in `run:2026-12-20-lan-wire`; exact `client+0x184 = 5` 6-flush reload counter `[I]`). On `C2S 0x69` exit, the exit save-drain helper (0x0052E260, 0x0052E2A0; called at 0x00530481) drains all remaining `0xB3` chunks back-to-back (`6` chunks for `cid=3` and `6` for `cid=1` in `run:2026-12-20-lan-wire`). Client `fn:sub_0045C620_CltRecvSaveChunkB3@0x0045C620` resets its reassembly buffer when `is_first != 0`, appends `chunk_len` bytes, and on `offset == total_size` writes `<save_dir><char_name>.d2s` via `fn:sub_0045C520_CltWriteSavedD2S@0x0045C520` (`< 8` B / bad-magic refusal `[I]`). (fn:sub_0052E110_SendSaveStreamB3@0x0052E110, fn:sub_005303D0_SrvLeaveGame69@0x005303D0, fn:sub_0045C620_CltRecvSaveChunkB3@0x0045C620, fn:sub_0045C520_CltWriteSavedD2S@0x0045C520, run:2026-12-20-lan-wire)
- [I] **Send-failure client drop.** Consecutive `NetSendToClient` failures in `SendSaveStreamB3` increment `client+0x1C4`; reaching `>= 3` drops the client. (fn:sub_0052E110_SendSaveStreamB3@0x0052E110)

### G. `C2S 0x6B` validation, `S2C 0xB4` refusals, `client->state` hand-off and `C2S 0x69` leave

```mermaid
stateDiagram-v2
  [*] --> State0: C2S 0x67 or 0x68 accepted (ClientCreate)
  State0 --> State1: Queue S2C 0x01, 0x00 -> SetState(1) -> Queue S2C 0x02
  State1 --> State2: C2S 0x6B + .d2s valid -> Queue initial state + S2C 0x03 -> SetState(2)
  State1 --> Closed: C2S 0x6B validation fails -> S2C 0xB4 + disconnect
  State2 --> State3: PlayerPlaceInAct + room/unit sync -> SetState(3)
  State3 --> State4: Next tick ClientsRoomSync -> Queue S2C 0x04 -> SetState(4)
  State4 --> Closed: C2S 0x69 (B3 -> B0 -> 05 06 -> Sleep -> DISC) or socket drop (Q0 0x70)
  Closed --> [*]
```

#### G1. `C2S 0x6B` → `ClientAddPlayerToGame` and `client->state` `0 → 1 → 2 → 3 → 4`

```
CltOnS2C02_LoadSuccess():                                                        [C] (0x0045C910, 0x00477DA0, run:2026-12-20-lan-wire)
  1. CltPkt02LoadDone tail-jumps to CltSendEnterGame6B,
     sending 1-byte raw C2S 0x6B.

SrvHandleEnterGame6B(client):
  1. Verify client.state = 1 (0x0052C550).                                       [C] (0x0052C550, 0x00530190, run:2026-12-20-lan-wire)
  2. ClientAddPlayerToGame validation checks:                                    (0x00539760)
     2a. if game.is_expansion = 0 (game+0x70) and char_class >= 5:               [I] (0x005397AA..0x005397E5)
           return reject 0x18
     2b. Load uploaded .d2s via PlayerLoad → PlayerLoadFromClient → D2S_ReadSave:
         - Valid upload path (client+0x17C loaded into player unit).             [C] (0x005345A0, 0x00534520, run:2026-12-20-lan-wire)
         - If client+0x17C = NULL or incomplete → return 0x0E                    [I] (0x005397E8..0x00539845)
           if D2S_ReadSave returns err != 0 → return err
           on success in game_type 1/2, free client+0x17C (0x00538F10).
     2c. Check .d2s status word (client+0x0A):                                   [I] (0x00539846..0x005398E7)
         - (status & 0x20) != 0 and game.is_expansion = 0  → return 0x18
         - (status & 0x20) = 0  and game.is_expansion != 0 → return 0x17
         - (status & 0x04) != 0 and (status & 0x08) != 0   → return 0x15
         - (status & 0x04) != 0 and (game_flags & 0x800)=0 → return 0x14
         - (status & 0x04) = 0  and (game_flags & 0x800)!=0 → return 0x13
     2d. On any non-zero reason: SendJoinRejectB4(cid, reason), remove client,   [I] (0x00530190, 0x0053B260)
         close TCP socket; return.
  3. State progression to in-game net/messages loop (all 4 transitions observed  [C] (0x005386D0, 0x0052C210, 0x005394A0, 0x0052D440, run:2026-12-20-lan-wire)
     on both host cid=1 and joiner cid=3):
     3a. Queue initial character state (0x59/0x76/0x94/0x22/0x23/0x5E/0x28/0x29/
         0x0B/0x5F/0x1D..0x1F/0x9C/0x9D); SrvLoadClientAct queues
         12-byte S2C 0x03 LoadAct and sets client.state ← 2.
     3b. PlayerPlaceInAct places unit, queues map/unit sync
         (0x07/0x15/0x51/0x59/0x5B/...) and sets client.state ← 3.
     3c. Next tick: ClientsRoomSync queues 1-byte S2C 0x04
         LoadComplete and sets client.state ← 4 (enters net/messages loop).
```

#### G2. `S2C 0xB4` refusal codes and client error mapping

- [I] **Refusal code table (`fn:sub_0045C6D0_CltHandleJoinRejectB4@0x0045C6D0`).** `SendJoinRejectB4` sends 5 bytes `{0xB4, u32 LE reason}`. `CltHandleJoinRejectB4` maps `reason` via its jump table (`1..26`, default `0x09`; 0x0045C7E8, 0x0045C7DD) into client UI error screen IDs passed to the UI error-screen setter (0x0044E380). (fn:sub_0053B260_SendJoinRejectB4@0x0053B260, fn:sub_0045C6D0_CltHandleJoinRejectB4@0x0045C6D0, 0x0045C7E8)

| `0xB4` `reason` | Client error ID | Server trigger |
|---:|---:|---|
| `0x01..0x05` | `0x00..0x04` | `.d2s` loader error codes (0x00534330 / [save/d2s](../save/d2s.md)) |
| `0x06` | `0x05` | `SrvJoinPreCheck`: `game_token != 1`, no active game, bad/duplicate `char_name` |
| `0x07..0x0D` | `0x0A..0x10` | `.d2s` loader / server error codes |
| `0x0E` (`14`) | `0x11` | `PlayerLoadFromClient`: missing or incomplete `.d2s` upload buffer |
| `0x0F` (`15`) | `0x12` | `SrvJoinPreCheck`: game full (`num_clients >= 8`) |
| `0x10` (`16`) | `0x13` | `SrvJoinPreCheck`: `game_version != 0x0E` |
| `0x11..0x12` | `0x14..0x15` | `.d2s` / difficulty error codes |
| `0x13` (`19`) | `0x16` | `ClientAddPlayerToGame`: Softcore character in Hardcore game |
| `0x14` (`20`) | `0x17` | `ClientAddPlayerToGame`: Hardcore character in Softcore game |
| `0x15` (`21`) | `0x18` | `ClientAddPlayerToGame`: Dead Hardcore character |
| `0x16` (`22`) | `0x09` (default) | Unmapped slot in jump table (0x0045C7E8) → falls through to default `0x09` |
| `0x17` (`23`) | `0x19` | `ClientAddPlayerToGame`: Classic character in Expansion game |
| `0x18` (`24`) | `0x1A` | `ClientAddPlayerToGame`: Expansion character or class `>= 5` in Classic game |
| `0x19..0x1A` | `0x1B..0x1C` | Jump-table arms (0x0045C7D3, 0x0045C7C9; non-LAN / ladder / flag error) |
| `0` or `> 0x1A` | `0x09` (default) | Default handler (0x0045C7DD) |

#### G3. Clean game leave (`C2S 0x69`) and exact S2C wire order

```
SrvLeaveGame69(client):                                                          [C] (0x005303D0..0x0053058F, run:2026-12-20-lan-wire)
  1. Verify client.state = 4 (0x0052C8E0).
  2. Save all active clients (0x0052CA10), serializing updated .d2s buffers
     (also queuing throttled 0xB3 save-backs for remaining peers).
  3. ClientQueuePacket(client, { 0x05 })          ; UnloadComplete (buffered)
  4. if game.game_type in {1, 2}:                 ; == 2 [C] (run:2026-12-20-lan-wire), == 1 [I] (0x00530481)
       drain all remaining S2C 0xB3 chunks immediately via direct
       NetSendToClient(flags = 0) calls (0x00530481)
  5. ClientQueuePacket(client, { 0x06 })          ; GameExitSuccess (buffered behind 0x05)
  6. SendGameEndB0(cid)                           ; direct NetSendToClient(flags = 0):
                                                  ; compressed wire 03 20 80
  7. ClientFlushPackets(client, forceAll = 1)     ; flushes buffered {0x05, 0x06}:
                                                  ; compressed wire 03 61 08 (0x005304A6)
  8. Broadcast S2C 0x5C (PlayerLeftGame) and S2C 0x5A (EventMessage) to peers.
  9. Sleep(100 ms) (0x00530572) [I]; close TCP socket (0x0052B570) → DISC → Q0 0x70.
```

- [C] **Actual S2C wire order on `C2S 0x69`.** Because `0x05` and `0x06` are buffered in the client batch queue while `0xB3` and `0xB0` are transmitted directly via `NetSendToClient(flags=0)` prior to the final `ClientFlushPackets`, the actual S2C TCP wire sequence is **`S2C 0xB3` (all chunks) → `S2C 0xB0` (`03 20 80`) → flushed `S2C 0x05 0x06` (`03 61 08`) → `DISC` (`Q0 0x70`)**, confirmed on both joiner `cid=3` and host `cid=1` in `run:2026-12-20-lan-wire`. (fn:sub_005303D0_SrvLeaveGame69@0x005303D0, 0x00530481, 0x005304A6, fn:sub_0053B220_SendGameEndB0@0x0053B220, run:2026-12-20-lan-wire)

## Outputs

- **S2C TCP wire stream:** initial uncompressed 2-byte `{0xAF, 0x01}`, followed by concatenated 1-byte (`2..239`) or 2-byte (`0xF0F1..0xF40A`) length-prefixed MSB-first static Huffman frames carrying S2C batches (`0x00..0xAE`, `0xB0`, `0xB3`, `0xB4`). [C] (`fn:sub_0052B330_NetSendToClient@0x0052B330`, `run:2026-12-20-net-huffman-emu`, `run:2026-12-20-lan-wire`)
- **C2S TCP wire stream:** raw uncompressed, unframed C2S packets (`0x67`, `0x68`, `0x6C`, `0x6B`, `0x6D`, `0x69`, and in-game `0x01..0x66`). [C] (`fn:sub_0052AE00_CltTcpSend@0x0052AE00`, `fn:sub_006C08A0_FogServerRecvFrame@0x006C08A0`, `run:2026-12-20-lan-wire`)
- **Client/server session state:** validated `.d2s` player unit loaded into the act, `client->state == 4` hand-off into [net/messages](messages.md), and updated `<save_dir><char_name>.d2s` written on client from `S2C 0xB3`. [C] (`fn:sub_005386D0_ClientSetState@0x005386D0`, `fn:sub_0045C520_CltWriteSavedD2S@0x0045C520`, `run:2026-12-20-lan-wire`)

## Worked examples

### Example 1: `S2C 0x02` (`GameLogonSuccess`) → wire `02 5C`

Traced in both emulation (`tcp_comp_1b_0x02_is_025c`) and live LAN capture (run:2026-12-20-net-huffman-emu, run:2026-12-20-lan-wire).

1. Input batch: 1 byte `{ 0x02 }` (`S2C 0x02`, `GameLogonSuccess`). [C] (`run:2026-12-20-net-huffman-emu`)
2. `g_NetHuffBitLens[0x02] = 6`, `g_NetHuffCodes[0x02] = 0x17` (`010111₂`). Packing MSB-first into one byte and zero-padding the 2 trailing LSBs gives `01011100₂ = 0x5C` (`comp_len = 1`). [C] (`data:g_NetHuffBitLens@0x007076C0`, `fn:sub_0040B1B0_HuffmanCompress@0x0040B1B0`, `run:2026-12-20-net-huffman-emu`)
3. `total = comp_len + 1 = 2 < 0xF0` → 1-byte header `0x02`, producing the 2-byte TCP frame **`02 5C`** (refuting community claims that `0x5C` is an uncompressed `D2GS_STARTGAME` opcode). [C] (`fn:sub_0052B330_NetSendToClient@0x0052B330`, `run:2026-12-20-net-huffman-emu`)

### Example 2: `0xF0` header boundary and 2-byte big-endian frames

Traced in both emulation (`netsend_tcp`) and `17` live 2-byte headers (run:2026-12-20-net-huffman-emu, run:2026-12-20-lan-wire).

- `comp_len = 238` → `total = 239 < 0xF0` → 1-byte header `EF` (`239` wire bytes total). [C] (`fn:sub_0052B330_NetSendToClient@0x0052B330`, `run:2026-12-20-net-huffman-emu`)
- `comp_len = 239` → `comp_len + 1 = 240 >= 0xF0` → `total = 241` (`0x00F1`) → 2-byte header **`F0 F1`** (`241` wire bytes; `240` is never emitted). [C] (`fn:sub_0052B330_NetSendToClient@0x0052B330`, `run:2026-12-20-net-huffman-emu`)
- Live frames in `run:2026-12-20-lan-wire`: `F0 F8` (`total = 248` B), `F0 FF` (`total = 255` B), `F1 00` (`total = 256` B). [C] (`run:2026-12-20-lan-wire`)
- Worst-case max input `len = 516` (`0x204`) bytes of `0x2F` (`11` bits each): `comp_len = ceil(516 × 11 ÷ 8) = 710` (`0x2C6`) → `total = 712` (`0x2C8`) → 2-byte header **`F2 C8`**. [C] (`fn:sub_0052B330_NetSendToClient@0x0052B330`, `run:2026-12-20-net-huffman-emu`)

### Example 3: `1,430`-byte `.d2s` upload (`C2S 0x6C`) and save-back (`S2C 0xB3`)

Two `1,430`-byte character saves (`MpNovaHost.d2s`, `MpTankJoin.d2s`) traced across join and exit (run:2026-12-20-lan-wire).

1. `1,430 = 5 × 255 + 155`: `CltSendSaveUpload6C` emits `6` raw C2S `0x6C` packets with `chunk_len` values `[255, 255, 255, 255, 255, 155]` and wire lengths `[262, 262, 262, 262, 262, 162]` (`chunk_len + 7`, including the 1-byte uninitialized stack pad `0xBA`/`0x67`), totaling `1,472` C2S bytes. Reassembling `pkt[6 ..< 6 + chunk_len]` matches both `in-host.d2s` and `in-join.d2s` byte-for-byte. [C] (`fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0`, `fn:sub_00538CE0_ClientAppendSaveChunk@0x00538CE0`, `run:2026-12-20-lan-wire`)
2. On joiner `C2S 0x69` exit, the server saves both clients, drains `6` `S2C 0xB3` chunks `[255, 255, 255, 255, 255, 155]` directly to `cid=3` (followed by `03 20 80` = `0xB0` and `03 61 08` = `0x05 0x06`) matching `out-join.d2s` (`951fe6d0…`), and streams `6` throttled `S2C 0xB3` chunks to host `cid=1` during play (plus `6` more on host exit) matching `out-host.d2s` (`5ab1aca7…`) byte-for-byte. [C] (`fn:sub_0052E110_SendSaveStreamB3@0x0052E110`, `fn:sub_005303D0_SrvLeaveGame69@0x005303D0`, `run:2026-12-20-lan-wire`)

## Reimplementation notes

- [C] **S2C outer header switches at `0xF0` (`240`), not `0x80` (`128`), and `240` is never emitted.** `NetSendToClient` emits a 1-byte header `comp_len + 1` for `comp_len <= 238` (`total` in `2..239`) and a 2-byte big-endian header `((total >> 8) | 0xF0), total & 0xFF` with `total = comp_len + 2` for `comp_len >= 239` (`total` in `241..1034`). Using `0x80` breaks every S2C frame of `128..239` bytes. (`fn:sub_0052B330_NetSendToClient@0x0052B330`, `0x0052B3EA`, `fn:sub_0052AB00_CltRecvThread@0x0052AB00`, `0x0052AC56`, `run:2026-12-20-net-huffman-emu`, `run:2026-12-20-lan-wire`)
- [C] **No 257th EOS symbol; trailing zero-bit safety depends on `0x2F = 00000000000₂` and `0x00 = 1₂`.** `g_NetHuffBitLens` stores exactly `256` symbols (`1..11` bits, descending-length canonical codes). `HuffmanDecompress` stops on `free_bits > 32` using the outer frame byte length `in_len`: `1..7` trailing `0` pad bits match the 11-bit all-zeros prefix of `0x2F` (`free_bits` becomes `36..42 > 32`), whereas any trailing `1` bit decodes a spurious `0x00` byte. (`data:g_NetHuffBitLens@0x007076C0`, `fn:sub_0040ADB0_HuffmanBuildTables@0x0040ADB0`, `fn:sub_0040B260_HuffmanDecompress@0x0040B260`, `0x0040B2D6`, `run:2026-12-20-net-huffman-emu`)
- [C] **C2S TCP traffic is never compressed or length-framed, and S2C `AF 01` is sent raw.** Only S2C traffic after the initial uncompressed 2-byte `{0xAF, 0x01}` uses outer length headers and Huffman compression; C2S packets travel raw on TCP port `4000` (`3,854` B / `99` packets in `run:2026-12-20-lan-wire`). (`fn:sub_0052B330_NetSendToClient@0x0052B330`, `0x0052B39D`, `fn:sub_0052AE00_CltTcpSend@0x0052AE00`, `fn:sub_006C08A0_FogServerRecvFrame@0x006C08A0`, `run:2026-12-20-lan-wire`)
- [C] **Joiner IP-box OK opens an empty TCP reachability probe before character select.** On IP-box OK, a joining client connects to TCP port `4000`, receives raw `AF 01`, sends `0` C2S bytes, and disconnects (`Q0 0x70`); a compatible server must accept and cleanly discard empty probe connections without tearing down the game. (`fn:sub_0052B720_SrvOnClientConnect@0x0052B720`, `fn:sub_0052B750_SrvOnClientDisconnect@0x0052B750`, `run:2026-12-20-lan-wire`)
- [C] **`C2S 0x6C` appends 1 uninitialized stack pad byte (`chunk_len + 7`) and is sent before `S2C 0x02`.** Both `CltSendSaveUpload6C` and `SrvPacketGetSize` size `0x6C` as `pkt[1] + 7` instead of `pkt[1] + 6`, placing 1 unread pad byte after `data` (`0xBA`/`0x67` live); the client sends all `0x6C` chunks immediately after `0x67`/`0x68` without waiting for `S2C 0x02`. (`fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0`, `fn:sub_0052BC20_SrvPacketGetSize@0x0052BC20`, `0x0052BD10`, `fn:sub_00538CE0_ClientAppendSaveChunk@0x00538CE0`, `run:2026-12-20-lan-wire`)
- [I] **`C2S 0x6C` emits a 7-byte `chunk_len == 0` trailing packet when `total_size mod 255 == 0`.** Because `CltSendSaveUpload6C` always sends the remainder packet unconditionally after the `total_size ÷ 255` full chunks, an exact multiple of `255` bytes produces a trailing 7-byte packet with `chunk_len = 0` plus its 1 pad byte. (`fn:sub_004781D0_CltSendSaveUpload6C@0x004781D0`)
- [C] **On `C2S 0x69` exit, `S2C 0xB3` and `0xB0` arrive on the wire before `S2C 0x05 0x06`.** `SrvLeaveGame69` buffers `0x05` and `0x06` in the batch queue while sending `0xB3` and `0xB0` directly via `NetSendToClient(flags=0)` before the final `ClientFlushPackets`, so the wire order is `0xB3` → `0xB0` (`03 20 80`) → `0x05 0x06` (`03 61 08`) → `DISC`. (`fn:sub_005303D0_SrvLeaveGame69@0x005303D0`, `0x00530481`, `0x005304A6`, `fn:sub_0053B220_SendGameEndB0@0x0053B220`, `run:2026-12-20-lan-wire`)
- [I] **Dead `S2C 0xAF 0x81` custom-table branch has an off-by-one read at `pkt + 1`.** In `CltStreamFrame`, the unused `pkt[1] == 0x81` branch unpacks 128 nibble bytes from `pkt + 1` instead of `pkt + 2`, consuming the `0x81` flag byte as symbol `0`/`1` and ignoring byte `129`; stock 1.14d servers never send `0xAF 0x81`. (`fn:sub_0052A8D0_CltStreamFrame@0x0052A8D0`, `0x0052A991`, `0x0052A9A5`)
- [I] **Dead or server-only pre-game/system opcodes (`0x6A`, `0x6E`, `0x6F`, `0xB1`, `0xB2`) and unmapped `0xB4` reason `0x16`.** In 1.14d, `C2S 0x6A` (`CltSendGameListQuery6A`, `0` callers), `0x6E`, `0x6F` (size `0`), `S2C 0xB1` (size `0`), and `0xB2` (ignored by client, 32 B uninitialized stack) are unused; `S2C 0xB4` reason `0x16` (`22`) is unmapped in the rejection jump table (0x0045C7E8) and falls through to default UI error `0x09`. (`fn:sub_00478010_CltSendGameListQuery6A@0x00478010`, `fn:sub_00530270_SrvHandleDrop6E@0x00530270`, `fn:sub_0053B1B0_SendJoinInfoB2@0x0053B1B0`, `fn:sub_0045C6D0_CltHandleJoinRejectB4@0x0045C6D0`, `0x0045C7E8`)

## Evidence

- [net/0004](../../findings/net/0004-wire-framing-huffman.md): static Huffman tables, canonical builder, MSB-first codec, `0xF0` S2C outer header, raw bypasses, and `CltRecvThread` / `CltStreamFrame`.
- [net/0005](../../findings/net/0005-lan-join-handshake.md): TCP port-4000 listener, joiner reachability probe, queue-0 C2S `0x67..0x70`, system S2C `0xAF..0xB4`, `.d2s` upload (`0x6C`) and save-back (`0xB3`), `S2C 0xB4` refusal codes, `client->state` `0→1→2→3→4`, and `C2S 0x69` leave sequence.
- [net/experiments.md](../../findings/net/experiments.md#run2026-12-20-net-huffman-emu): `run:2026-12-20-net-huffman-emu` (`87/87` ADR-0015 emulation cases, `0` errors, `3` negative controls) and [run:2026-12-20-lan-wire](../../findings/net/experiments.md#run2026-12-20-lan-wire) (two-client loopback capture: `396` S2C frames / `12,170` B, `99` C2S packets / `3,854` B, `0` errors, byte-for-byte `.d2s` upload & save-back parity).
- [NetHuffmanTable](../../tables/NetHuffmanTable.md): ADR-0031 verified 256-symbol bit-length table and 16-dword bitmask rule (`tools/netmsg.py huffman-survey`, gate survey `net_huffman`).

## Open questions

- None within [ADR-0042](../../adrs/0042-scope-lan-wire-framing-and-handshake.md) scope; unreached refusal branches (`S2C 0xB4` reasons `0x01..0x1A`, `total_size >= 0x2000`, `total_size mod 255 == 0` trailing chunk, `>= 3` `0xB3` send-failure drop), Classic `mode_const1 = 0x2185EDD6`, `flags == 2` raw bypass, `g_NetMode == 2` simulated-lag loopback, and dead opcodes (`0x6A`, `0x6E`, `0x6F`, `0xB1`, `0xB2`, `0xAF 0x81`) remain inferred in their respective sections above.
