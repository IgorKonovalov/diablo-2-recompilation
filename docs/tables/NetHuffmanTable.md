# NetHuffmanTable: the static network Huffman tables (`Game.exe` image)

> **Source:** the pinned `Game.exe` image (no excel file)   **Tables:** 2, 272 elements: 256 listed, 16 by rule   **Records:** 256 `uint8_t` bit lengths + 16 `uint32_t` bitmasks
> **Doc status:** address, file offset, checksums and readers of both tables; the 256 bit lengths listed compactly (no exact algebraic rule), the 16 bitmasks given by an exact rule, and the canonical descending-length codeword derivation checked against the pinned image ([ADR-0031](../adrs/0031-constants-of-the-code-image.md)); semantics and tags taken from [net/0004](../findings/net/0004-wire-framing-huffman.md) (plan 0076 Phase 1)

## Purpose

Over TCP/IP (port 4000), `Game.exe` compresses server-to-client (S2C) batches with a fixed 256-symbol canonical Huffman code (`fn:sub_0040B1B0_HuffmanCompress@0x0040B1B0`, `fn:sub_0040B260_HuffmanDecompress@0x0040B260`). No MPQ file holds the Huffman tables and they are not an excel table: they are constants of the code image, so this doc sits beside [PathTypes](PathTypes.md), [PathDirTables](PathDirTables.md), and [ActClockTables](ActClockTables.md) under `docs/tables/`. The binary analysis and p-code emulation are in [net/0004](../findings/net/0004-wire-framing-huffman.md) (`run:2026-12-20-net-huffman-emu`). Checked against the pinned image and this document by `python3 -I tools/netmsg.py huffman-survey <game.exe>` (gate survey `net_huffman`).

## Layout

| Table | Address | File offset | Elements | Stored as | Size (B) | SHA-256 | Values |
|---|---|---|---:|---|---:|---|---|
| `data:g_NetHuffBitLens@0x007076C0` | `0x007076C0` | `0x003076C0` | 256 | `uint8_t[256]` | 256 | `409b652c5d606aff43b0930e26159fd141b6056398aadac2586b93b4e57ea369` | listed below (16×16 grid) |
| `data:g_NetHuffBitMasks@0x007077C0` | `0x007077C0` | `0x003077C0` | 16 | `uint32_t[16]` | 64 | `27c36b8c06c0271a973e583417426e79ba840e2d887711b48754eecca5504698` | by rule: `(1u << k) - 1` |

- `[C]` **Contiguous `.data` layout (`0x007076C0..0x007077FF`).** Both tables sit back-to-back in `.data` (`320` bytes total, immediately preceding `g_SineTable@0x00707800`). `g_NetHuffBitLens[s]` is the codeword bit length for byte symbol `s` (`0x00..0xFF`); `g_NetHuffBitMasks[k]` is the `k`-bit little-endian `uint32_t` mask for `k = 0..15`. (data:g_NetHuffBitLens@0x007076C0, data:g_NetHuffBitMasks@0x007077C0, [net/0004 § 2](../findings/net/0004-wire-framing-huffman.md#2-static-huffman-table-in-gameexe-adr-0031-handoff-to-phase-1-archivist))
- `[C]` **No 257th EOS/EOF symbol; exact Kraft sum `1.0`.** `g_NetHuffBitLens` stores exactly `256` byte symbols (`0x00..0xFF`) with bit lengths in `1..11` (histogram `{1: 1, 4: 1, 6: 5, 7: 15, 8: 14, 9: 26, 10: 86, 11: 108}`). Its Kraft sum is `1/2 + 1/16 + 5/64 + 15/128 + 14/256 + 26/512 + 86/1024 + 108/2048 = 2048/2048 = 1.0` (`kraft_num=2048`, `kraft_den=2048`). Frame termination relies on the outer TCP frame byte length (`in_len` passed to `HuffmanDecompress`), not an EOS symbol. (data:g_NetHuffBitLens@0x007076C0, [net/0004 § 2](../findings/net/0004-wire-framing-huffman.md#2-static-huffman-table-in-gameexe-adr-0031-handoff-to-phase-1-archivist), run:2026-12-20-net-huffman-emu)
- `[C]` **Reference audit and readers.** An exhaustive 4-byte VA scan across `.text`, `.rdata`, and `.data` confirms every reference to both tables lies in `0x0040ADB0..0x0040B310` ([net/0004 § 2](../findings/net/0004-wire-framing-huffman.md#2-static-huffman-table-in-gameexe-adr-0031-handoff-to-phase-1-archivist)):
  - `g_NetHuffBitLens@0x007076C0` has `7` `.text` references (`0x0040AEB1`, `0x0040AED7`, `0x0040AEDD`, `0x0040B0FF`, `0x0040B157`, `0x0040B1E5`, `0x0040B2D0`): passed by `fn:sub_0040B0C0_HuffmanInit@0x0040B0C0` into `fn:sub_0040ADB0_HuffmanBuildTables@0x0040ADB0` (which copies the array onto itself at startup), and read by `fn:sub_0040B130_HuffmanRecordStats@0x0040B130`, `fn:sub_0040B1B0_HuffmanCompress@0x0040B1B0`, and `fn:sub_0040B260_HuffmanDecompress@0x0040B260`. The only other caller of `HuffmanBuildTables` is the unused `0xAF 0x81` branch in `fn:sub_0052A8D0_CltStreamFrame@0x0052A8D0` (`0x0052A9D7`).
  - `g_NetHuffBitMasks@0x007077C0` has `1` `.text` reference (`0x0040B2C2`, read in `fn:sub_0040B260_HuffmanDecompress@0x0040B260`) and `0` writers.
- `[C]` **Runtime `.bss` tables derived at startup.** `fn:sub_0040B0C0_HuffmanInit@0x0040B0C0` (called once at `0x00405C76`) calls `HuffmanBuildTables(g_NetHuffBitLens)` to populate three `.bss` tables: `data:g_NetHuffCodes@0x0075B6A0` (`uint8_t[256]`, values `0x00..0x8B`), `data:g_NetHuffDecPtrs@0x0075AFA0` (`uint8_t*[256]`, `1024` B), and `data:g_NetHuffDecPool@0x0075B3A0` (`768` B reserved, `342` B written for the stock table). (fn:sub_0040B0C0_HuffmanInit@0x0040B0C0, fn:sub_0040ADB0_HuffmanBuildTables@0x0040ADB0, run:2026-12-20-net-huffman-emu)

## Values

### `g_NetHuffBitLens` (`0x007076C0`, 256 `uint8_t` values listed)

No exact closed algebraic rule reproduces these empirical byte-frequency bit lengths, so under [ADR-0031](../adrs/0031-constants-of-the-code-image.md) all 256 `uint8_t` values are listed below, indexed by high nibble (row) and low nibble (column). `tools/netmsg.py huffman-survey` parses this grid and compares every byte against the pinned image (`doc_missing=0`, `doc_mismatches=0`).

| `hi \ lo` | `_0` | `_1` | `_2` | `_3` | `_4` | `_5` | `_6` | `_7` | `_8` | `_9` | `_A` | `_B` | `_C` | `_D` | `_E` | `_F` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `0x0_` | 1 | 4 | 6 | 7 | 7 | 6 | 7 | 7 | 7 | 8 | 7 | 8 | 8 | 7 | 9 | 8 |
| `0x1_` | 8 | 8 | 7 | 6 | 6 | 7 | 8 | 8 | 8 | 9 | 9 | 10 | 10 | 8 | 7 | 8 |
| `0x2_` | 8 | 10 | 10 | 10 | 10 | 9 | 10 | 10 | 9 | 10 | 10 | 10 | 10 | 10 | 10 | 11 |
| `0x3_` | 9 | 9 | 10 | 10 | 10 | 10 | 10 | 10 | 10 | 10 | 10 | 9 | 10 | 10 | 10 | 10 |
| `0x4_` | 9 | 10 | 10 | 9 | 10 | 9 | 10 | 10 | 10 | 10 | 10 | 10 | 9 | 9 | 10 | 11 |
| `0x5_` | 9 | 8 | 9 | 10 | 11 | 9 | 9 | 10 | 9 | 10 | 10 | 10 | 11 | 10 | 10 | 10 |
| `0x6_` | 10 | 10 | 9 | 9 | 9 | 10 | 10 | 7 | 7 | 7 | 10 | 9 | 8 | 7 | 10 | 10 |
| `0x7_` | 10 | 11 | 10 | 10 | 10 | 10 | 10 | 10 | 10 | 10 | 10 | 11 | 10 | 10 | 10 | 10 |
| `0x8_` | 7 | 10 | 10 | 10 | 11 | 11 | 11 | 11 | 11 | 10 | 10 | 11 | 11 | 11 | 11 | 10 |
| `0x9_` | 9 | 11 | 11 | 10 | 11 | 9 | 9 | 9 | 10 | 11 | 11 | 11 | 11 | 11 | 11 | 11 |
| `0xA_` | 10 | 11 | 10 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 |
| `0xB_` | 10 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 10 | 11 | 11 | 11 | 11 | 11 | 11 | 11 |
| `0xC_` | 10 | 11 | 10 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 10 | 11 |
| `0xD_` | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 11 |
| `0xE_` | 10 | 11 | 10 | 11 | 11 | 11 | 11 | 11 | 10 | 11 | 11 | 11 | 11 | 11 | 11 | 11 |
| `0xF_` | 10 | 11 | 11 | 11 | 11 | 11 | 11 | 11 | 10 | 11 | 11 | 11 | 11 | 11 | 11 | 6 |

### `g_NetHuffBitMasks` (`0x007077C0`, 16 `uint32_t` values by rule)

- `[C]` **Rule (`uint32_t`, little-endian):** `g_NetHuffBitMasks[k] = (1u << k) - 1` for `k = 0..15` (`0x00000000`, `0x00000001`, `0x00000003`, …, `0x00007FFF`). Checked element-by-element against the pinned image (`mask_rule_mismatches=0`); an equality on the pinned image's elements, not a claim about how the table was generated. (data:g_NetHuffBitMasks@0x007077C0, [ADR-0031](../adrs/0031-constants-of-the-code-image.md))

## Canonical codeword derivation

- `[C]` **Descending-length MSB-first rule (`fn:sub_0040ADB0_HuffmanBuildTables@0x0040ADB0`).** All 256 canonical codewords in `data:g_NetHuffCodes@0x0075B6A0` are uniquely determined by `g_NetHuffBitLens` ([net/0004 § 3](../findings/net/0004-wire-framing-huffman.md#3-canonical-table-builder-sub_0040adb0_huffmanbuildtables), `run:2026-12-20-net-huffman-emu`):
  1. Reject any table where any `bit_lens[s] == 0` or `bit_lens[s] >= 16` (returns `0`).
  2. Stable-sort byte symbols `0x00..0xFF` by **descending** bit length (`15` down to `1`), breaking equal-length ties by **ascending** symbol value (`0x00..0xFF`), producing `sorted_sym[0..255]` and `sorted_len[0..255]`.
  3. Set `code[sorted_sym[0]] = 0`, and for `i = 0..254`:
     `code[sorted_sym[i + 1]] = (code[sorted_sym[i]] + 1) >> (sorted_len[i] - sorted_len[i + 1])` (non-negative integer right shift; `sorted_len[i] >= sorted_len[i + 1]`).
  4. Every resulting codeword fits in a single `uint8_t` (`0x00..0x8B`, maximum `139` at symbol `0xF8`, length `10`), with `max(0, len - 8)` implicit leading `0` bits when emitted MSB-first by `HuffmanCompress`.
- `[C]` **Two-level 8-bit prefix decode table.** Walking `idx = 255` down to `0`, symbols with `len <= 8` emit a 2-byte node `{0, sym}` in `g_NetHuffDecPool` referenced by `1 << (8 - len)` contiguous slots of `g_NetHuffDecPtrs` starting at `code << (8 - len)`; symbols with `len > 8` (`extra = len - 8` in `1..3`) emit a `(1 + (1 << extra))`-byte node `{extra, sym_0, ...}` when `(code & ((1 << extra) - 1)) == 0`, totalling `342` pool bytes for the stock table (`dec_pool_bytes=342`). (fn:sub_0040ADB0_HuffmanBuildTables@0x0040ADB0, run:2026-12-20-net-huffman-emu)

Illustrative codewords produced by this rule (verified by `tools/netmsg.py huffman-survey` and `run:2026-12-20-net-huffman-emu`):

| Symbol | Bit length | Stored `uint8_t` | MSB-first bit string | Note |
|---|---:|---:|---|---|
| `0x2F` | 11 | `0x00` | `00000000000₂` | First sorted symbol (all-zeros codeword; prevents `1..7` trailing `0` pad bits from decoding a bogus byte) |
| `0xF8` | 10 | `0x8B` | `0010001011₂` | Largest numeric codeword (`139`) |
| `0x09` | 8 | `0x30` | `00110000₂` | Exact 8-bit (1:1 byte-length) symbol |
| `0x02` | 6 | `0x17` | `010111₂` | `S2C 0x02` (`GameLogonSuccess`) → zero-padded `0x5C` (wire `02 5C`) |
| `0xFF` | 6 | `0x1B` | `011011₂` | Common `0xFF` fill byte |
| `0x01` | 4 | `0x07` | `0111₂` | Second shortest codeword |
| `0x00` | 1 | `0x01` | `1₂` | Last sorted symbol (most frequent byte `0x00`) |

## Survey

`python3 -I tools/netmsg.py huffman-survey workspace/install/app/game.exe` verifies the pinned `Game.exe` sha256, checks `g_NetHuffBitLens@0x007076C0` (256 bytes, sha256, Kraft sum `2048/2048`, histogram, canonical codeword table, 342-byte decode pool, and 256-symbol round-trip), checks `g_NetHuffBitMasks@0x007077C0` against `(1u << k) - 1` (`mask_rule_mismatches=0`), and parses the 16×16 grid above against the binary (`doc_missing=0`, `doc_mismatches=0`). It prints `SURVEY net_huffman ... errors=0`, exits `1` on any mismatch, and is baselined in `tools/gate/baselines/net_huffman.txt`.

## Open questions

- None at the table level; live two-client loopback wire verification of the codec and outer TCP framing is tracked in [net/0004](../findings/net/0004-wire-framing-huffman.md#open-questions) (plan 0076 Phase 3).
