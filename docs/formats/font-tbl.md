# Font metric tables (`.tbl`) and font map (`default.map`)

Owned by `archivist`. Covers all **37** files under `data/local/font/` in `workspace/merged/` (all inside
`data/local/font/latin/`): **14** binary `Woo!` font metric `.tbl` files paired 1-to-1 with **14**
`.dc6` glyph atlases ([dc6.md](dc6.md)), **2** ASCII `.tbl` companion files (`default.tbl`, `fonter.tbl`),
**1** binary `KAMAP` character-range map (`default.map`), and **6** `.txt` companion files (`readme.txt`
and five `<font>.txt` metric lists). String tables under `data/local/lng/` use a different `.tbl` format
([tbl.md](tbl.md)).

**Sources:** no external lead; byte layouts were derived directly from the files in `workspace/merged/`.
Loader semantics for `default.map` (`KAMAP`) are taken from
[data/0003-string-tables.md § Text conversion](../findings/data/0003-string-tables.md#text-conversion),
and runtime use of the `Woo!` fields, `default.map` converters, and companion files is documented in
[client/0001 § 1–2](../findings/client/0001-fonts-and-text-layout.md#1-font-registry-language-to-charset-dispatch-and-woo-tbl-loader)
and [client/fonts](../specs/client/fonts.md).
Nothing is registered in [sources.md](../sources.md). Field names are ours.

**Scope of the tags.** `[C]` rows in the layout tables describe the **bytes** across all files in
`data/local/font/latin/` (`tools/font_tbl.py survey workspace/merged`, full-tier gate survey `font_tbl`,
baseline `tools/gate/baselines/font_tbl.txt`). Field widths and runtime usage come from
[client/0001 § 1–2](../findings/client/0001-fonts-and-text-layout.md#1-font-registry-language-to-charset-dispatch-and-woo-tbl-loader)
and [client/fonts](../specs/client/fonts.md) (`run:2026-12-20-fonts-emu`).

Parser: `tools/font_tbl.py` (`inspect`, `survey`; unit tests in `tools/test_font_tbl.py`). Survey line:
`SURVEY font_tbl woo_files=14 text_tbl_files=2 glyphs=3584 leftover_bytes=0 unk_anomalies=0 height_mismatches=0 zero_width=5 dc6_files=14 dc6_paired=14 dc6_frames=3584 dc6_oob=0 width_gt_dc6=6 map_files=1 map_ranges=2 map_entries=191 map_leftover=0 map_eq_default_tbl=1 txt_files=6 width_txt_files=5 width_txt_matches=1280 width_txt_mismatches=0 errors=0`
(exit 0).

## Files

- `[C]` **37 files** under `data/local/font/latin/` (`tools/font_tbl.py survey`):
  - **14 binary `Woo!` `.tbl` files**, each `3 596 B` (`12 B` header + `256 × 14 B` glyph records, `0`
    leftover bytes), paired by basename with **14 `.dc6` files** of `1 × 256 = 256` frames each.
  - **2 ASCII `.tbl` files**: `default.tbl` (`8 922 B`, 230 lines, 191 ISO 8859-1 to Unicode mapping rows)
    and `fonter.tbl` (`2 304 B`, 256 hex-pair lines).
  - **1 binary `KAMAP` `.map` file**: `default.map` (`1 168 B`, `0` leftover bytes).
  - **6 `.txt` files**: five 512-line metric lists (`font16.txt`, `font24.txt`, `font30.txt`, `font42.txt`,
    `reallythelastsucker.txt`) and `readme.txt` (`110 B`, 3 lines).
- `[C]` `font6.tbl` and `reallythelastsucker.tbl` are byte-for-byte identical (`3 596 B`). Their paired
  `.dc6` files are the same size (`23 069 B`) and frame dimensions (`9×11`), but differ in header/frame
  terminators (`0xEEEEEEEE` vs `0xCDCDCDCD`) and 4 stream bytes in frame 53 (`'5'`). (`tools/font_tbl.py`,
  `tools/dc6.py`)

## Binary font metric `.tbl` (`Woo!`)

Little-endian. Offsets from the start of the file.

```mermaid
flowchart LR
  H["header (12 B): Woo! + ver + count + height + unk_0b"] --> G0["glyph 0 (14 B)"] --> G1["glyph 1 (14 B)"] --> Gn["... glyph count-1 (14 B)"]
```

### Header (12 bytes)

| offset | size | type | name | observed | tag |
|---|---|---|---|---|---|
| `0x00` | 4 | char[4] | `magic` | `"Woo!"` (`57 6F 6F 21`) in all 14 files (`tools/font_tbl.py survey`); never read by `fn:FONT_LoadTbl@0x00501580` ([client/0001 § 1](../findings/client/0001-fonts-and-text-layout.md#1-font-registry-language-to-charset-dispatch-and-woo-tbl-loader)) | `[C]` bytes, `[I]` unread |
| `0x04` | 4 | u32 | `version` | `01 00 00 00` (`1`) in all 14 files; never read by `Game.exe` (`fn:FONT_LoadTbl@0x00501580`), so `u32` vs `u16 + u16` is unconfirmed by code (`tools/font_tbl.py survey`) | `[C]` bytes, `[I]` unread |
| `0x08` | 2 | u16 | `count` | `256` (`0x0100`) in all 14 files (`tools/font_tbl.py survey`); read as `u16` by `fn:FONT_LookupGlyphBSearch@0x00501690` (`0x005016AE`, `run:2026-12-20-fonts-emu`) | `[C]` |
| `0x0A` | 1 | u8 | `height` | `7..27`; equals every glyph `+0x04` (`tools/font_tbl.py survey`); read as `u8` at 13 sites (`fn:FONT_GetFontHeight@0x00501A40`, `fn:FONT_GetTextHeight@0x005019C0`, `run:2026-12-20-fonts-emu`) | `[C]` |
| `0x0B` | 1 | u8 | `unk_0b` | `1` (`fontformal11`), `8` (`font8`, `fontexocet8`), `9` (`fontformal10`, `fontingamechat`), `12` (`fontformal12`), `20` (remaining 8) (`tools/font_tbl.py survey`); never read by `Game.exe` (`0x00501580..0x005031CF`) | `[C]` bytes, `[I]` unread |

### Glyph record (14 bytes, at `0x0C + 14 × i` for `i = 0 .. count - 1`)

| offset | size | type | name | observed | tag |
|---|---|---|---|---|---|
| `+0x00` | 2 | u16 | `code` | equals `i` (`0..255`) in all 3 584 records (`tools/font_tbl.py survey`); read as `u16` by `fn:FONT_LookupGlyphBSearch@0x00501690` (`0x005016D9`, `run:2026-12-20-fonts-emu`) | `[C]` |
| `+0x02` | 1 | u8 | `unk_02` | `0x00` in all 3 584 records (`unk_anomalies=0`, `tools/font_tbl.py survey`); never read by `Game.exe` (`0x00501580..0x005031CF`) | `[C]` bytes, `[I]` unread |
| `+0x03` | 1 | u8 | `width` | `0..41`; matches odd lines of all 5 `<font>.txt` files (`tools/font_tbl.py survey`); read as `u8` at all 15 lookup call sites (`fn:FONT_GetTextWidthN@0x00501730`, `run:2026-12-20-fonts-emu`) | `[C]` |
| `+0x04` | 1 | u8 | `height` | `7..27`, constant per file (`tools/font_tbl.py survey`); never read by `Game.exe` (runtime line height reads header `+0x0A`, `0x00501580..0x005031CF`) | `[C]` bytes, `[I]` unread |
| `+0x05` | 1 | u8 | `unk_05` | `0x01` in all 3 584 records (`unk_anomalies=0`, `tools/font_tbl.py survey`); never read by `Game.exe` (`0x00501580..0x005031CF`) | `[C]` bytes, `[I]` unread |
| `+0x06` | 2 | u16 | `unk_06` | `0x0000` in all 3 584 records (`unk_anomalies=0`, `tools/font_tbl.py survey`); never read by `Game.exe` (`0x00501580..0x005031CF`) | `[C]` bytes, `[I]` unread |
| `+0x08` | 2 | u16 | `frame` | equals `i` (`0..255`) in all 3 584 records (`dc6_oob=0`, `tools/font_tbl.py survey`); read as `u16` at all 9 draw sites (`fn:FONT_DrawText@0x00501A80`, `run:2026-12-20-fonts-emu`) | `[C]` |
| `+0x0A` | 4 | u32 | `unk_0a` | `0x00000000` in all 3 584 records (`unk_anomalies=0`, `tools/font_tbl.py survey`); never read by `Game.exe` (`0x00501580..0x005031CF`) | `[C]` bytes, `[I]` unread |

- `[I]` **Runtime field audit:** `fn:FONT_LoadTbl@0x00501580` loads the `.tbl` without checking `"Woo!"` or `version`, and across every binary xref to `data:g_Fonts@0x00841DA8` / `data:g_pCurrentFontEntry@0x00841D88` / `data:g_pfnFontLookup@0x00841DA0`, `Game.exe` reads only those five fields (`header.count`, `header.height`, `glyph.code`, `glyph.width`, `glyph.frame`) ([client/0001 § 1](../findings/client/0001-fonts-and-text-layout.md#1-font-registry-language-to-charset-dispatch-and-woo-tbl-loader), [client/fonts § A3](../specs/client/fonts.md#a-font-registry-language-dispatch-and-lazy-loading)).
- `[C]` **Lookup and precedence over `.dc6` width:** Latin fonts (`ENG..ITA`) use direct indexing `glyphs[code]` with fallback glyph `0` (`fn:FONT_LookupGlyphLatin@0x00501650`), while non-Latin fonts binary-search `glyph.code` over `header.count` with fallback glyph `31` (`fn:FONT_LookupGlyphBSearch@0x00501690`); `glyph.width` always sets the advance even when `tbl.width > dc6.width` (`run:2026-12-20-fonts-emu`, [client/fonts § B](../specs/client/fonts.md#b-glyph-lookup-and-missing-glyph-fallback)).

### Pairing with `.dc6` glyph atlases

All counts `[C]` from `tools/font_tbl.py survey workspace/merged` (reusing `tools/dc6.py`). Every paired
`.dc6` has `directions = 1`, `frames_per_dir = 256`, uniform frame `width × height` across all 256 frames,
and `offset_x = 0`, `offset_y = 0`.

| font basename | `height` (`+0x0A`) | `unk_0b` (`+0x0B`) | `width` range | `.dc6` frame `W×H` | notes | tag |
|---|---:|---:|---|---|---|:-:|
| `font6` | 7 | 20 | `2..9` | `9×11` | `.tbl` byte-identical to `reallythelastsucker.tbl` | `[C]` |
| `font8` | 14 | 8 | `3..15` | `15×14` | `tbl.height == dc6.height` | `[C]` |
| `font16` | 10 | 20 | `3..16` | `14×16` | `'W'` (`0x57`) width 16 > dc6 14; paired `font16.txt` | `[C]` |
| `font24` | 15 | 20 | `4..24` | `22×26` | `'W'` (`0x57`) width 24 > dc6 22; paired `font24.txt` | `[C]` |
| `font30` | 19 | 20 | `6..31` | `29×30` | `'W'` (`0x57`) width 31 > dc6 29; paired `font30.txt` | `[C]` |
| `font42` | 27 | 20 | `6..41` | `39×41` | `'W'` (`0x57`) width 41 > dc6 39; paired `font42.txt` | `[C]` |
| `fontexocet8` | 13 | 8 | `0..13` | `13×13` | `tbl.height == dc6.height`; 5 zero-width glyphs (`0xAA`, `0xAC`, `0xB1`, `0xBA`, `0xF7`) | `[C]` |
| `fontexocet10` | 10 | 20 | `3..18` | `17×18` | `'W'` (`0x57`) width 18 > dc6 17 | `[C]` |
| `fontformal10` | 15 | 9 | `2..15` | `15×15` | `tbl.height == dc6.height` | `[C]` |
| `fontformal11` | 16 | 1 | `3..18` | `18×16` | `tbl.height == dc6.height` | `[C]` |
| `fontformal12` | 20 | 12 | `3..22` | `35×30` | — | `[C]` |
| `fontingamechat` | 15 | 9 | `3..16` | `16×15` | `tbl.height == dc6.height` | `[C]` |
| `fontridiculous` | 7 | 20 | `2..13` | `12×14` | `'w'` (`0x77`) width 13 > dc6 12 | `[C]` |
| `reallythelastsucker` | 7 | 20 | `2..9` | `9×11` | paired `reallythelastsucker.txt` | `[C]` |

- `[C]` Six glyphs across the 14 fonts have `tbl.width > dc6.width` (`width_gt_dc6=6`: `'W'` in `font16`,
  `font24`, `font30`, `font42`, `fontexocet10`; `'w'` in `fontridiculous`), and five glyphs have `width = 0`
  (`zero_width=5`, all in `fontexocet8`). (`tools/font_tbl.py survey`)

## Font map (`default.map`, `KAMAP`)

Little-endian. One file shipped: `data/local/font/latin/default.map` (`1 168 B`).

```mermaid
flowchart LR
  M["magic (6 B): KAMAP + LF"] --> N["name + 0x1A"] --> P["unk_pad (4 B) + count (u16) + r (u8)"] --> R["r byte ranges (2r B)"] --> T1["count u16 pairs (4n B)"] --> T2["count u16 indices (2n B)"]
```

| offset | size | type | name | observed | tag |
|---|---|---|---|---|---|
| `0x00` | 6 | char[6] | `magic` | `"KAMAP\n"` (`4B 41 4D 41 50 0A`) (`tools/font_tbl.py survey`) | `[C]` |
| `0x06` | var | bytes | `name` | `"ISO\n"` (`49 53 4F 0A`, 4 B), terminated by `0x1A` at `eom = 0x0A` (`tools/font_tbl.py survey`, [data/0003](../findings/data/0003-string-tables.md#text-conversion)) | `[C]` |
| `eom` (`0x0A`) | 1 | u8 | `eom` | `0x1A` (name terminator) (`tools/font_tbl.py survey`, [data/0003](../findings/data/0003-string-tables.md#text-conversion)) | `[C]` |
| `eom + 1` (`0x0B`) | 4 | u32 | `unk_pad` | `0x00000000`; `fn:UNICODE_LoadFontMap@0x00527790` reads `count` at `eom + 5`, skipping these 4 bytes ([data/0003](../findings/data/0003-string-tables.md#text-conversion)) | `[C]` bytes, `[I]` loader skip |
| `eom + 5` (`0x0F`) | 2 | u16 | `count` | `191` (`0x00BF`) (`tools/font_tbl.py survey`, [data/0003](../findings/data/0003-string-tables.md#text-conversion)) | `[C]` |
| `eom + 7` (`0x11`) | 1 | u8 | `range_count` | `2` (`tools/font_tbl.py survey`, [data/0003](../findings/data/0003-string-tables.md#text-conversion)) | `[C]` |
| `eom + 8` (`0x12`) | `2 × range_count` | `(u8, u8)[]` | `ranges` | `[(0x20, 0x7E), (0xA0, 0xFF)]` (`95 + 96 = 191 = count`); stored in `data:g_pFontMapRanges@0x00882B28` with count `data:g_FontMapRangeCount@0x00882B22` ([data/0003](../findings/data/0003-string-tables.md#text-conversion)) | `[C]` |
| `0x16` | `4 × count` | `(u16, u16)[]` | `pairs` | `191` pairs `(c, c)` in ascending order over `0x20..0x7E` and `0xA0..0xFF`; identical to `default.tbl` (`map_eq_default_tbl=1`, `tools/font_tbl.py survey`); `fn:UNICODE_LoadFontMap@0x00527790` reads only low bytes `+0` and `+2` (`0x00527953..0x0052795E`) | `[C]` bytes, `[I]` loader layout |
| `0x312` | `2 × count` | `u16[]` | `indices` | `191` values `0..190` (`0x0000..0x00BE`); ends at `0x490 = 1 168 B` (`map_leftover=0`, `tools/font_tbl.py survey`); copied into `data:g_pFontMapTable@0x00882B2C` | `[C]` bytes, `[I]` loader layout |

- `[I]` `fn:UNICODE_LoadFontMap@0x00527790` (called by `fn:STRTABLE_LoadAll@0x005259C0` before loading string
  tables) opens `data\local\font\<charset>\default.map` and populates `data:g_FontMapRangeCount@0x00882B22`,
  `data:g_pFontMapRanges@0x00882B28` and `data:g_pFontMapTable@0x00882B2C`, reading only low bytes `+0` and
  `+2` of each `pairs` entry (`0x00527953..0x0052795E`) into `data:g_pFontMapPairs@0x00882B24`
  ([data/0003](../findings/data/0003-string-tables.md#text-conversion),
  [client/0001 § 2](../findings/client/0001-fonts-and-text-layout.md#2-companion-ascii-files-and-defaultmap-kamap-callers)).
- `[C]` `fn:UNICODE_IsWideByte@0x005276E0` tests whether a byte `≥ 0x20` falls outside every `(lo, hi)`
  range in `ranges`: with `latin/default.map`, bytes `0x7F..0x9F` count as wide/two-byte
  ([data/0003](../findings/data/0003-string-tables.md#text-conversion),
  [run:2026-10-15-strings](../findings/data/experiments.md#run2026-10-15-strings)).
- `[I]` Beyond `UNICODE_IsWideByte` (called by `fn:UNICODE_CharCount@0x00527D50` after testing
  `g_pFontMapTable != NULL`), `D2WinFont.cpp` never reads `default.map`, and all four ANSI↔UTF-16 converters
  reading `pairs`/`indices` (`fn:UNICODE_UnicodeToMap@0x00527B00`, `fn:UNICODE_AnsiToUnicode@0x00527B50`,
  `fn:UNICODE_UnicodeToAnsi@0x00527BE0`, `fn:UNICODE_AnsiByteLen@0x00527CA0`) have **zero** callers or pointer
  references in `Game.exe`; `fn:UNICODE_MapToUnicode@0x00527A50` itself (called only by dead
  `UNICODE_AnsiToUnicode`) is `[C]` under `run:2026-12-20-fonts-emu`
  ([client/0001 § 2](../findings/client/0001-fonts-and-text-layout.md#2-companion-ascii-files-and-defaultmap-kamap-callers),
  [client/fonts](../specs/client/fonts.md)).

## Companion ASCII files (`.tbl` and `.txt`)

All counts `[C]` from `tools/font_tbl.py survey workspace/merged`:

- **`default.tbl`** (`8 922 B`, 230 lines, CRLF): Unicode Consortium *ISO 8859-1 (1987) to Unicode* Format A
  table (`#` header comments followed by `191` rows of `0xXX\t0xYYYY\t# <name>`). Its 191 `(src, dst)` pairs
  match `default.map`'s `pairs` array identically (`map_eq_default_tbl=1`).
- **`fonter.tbl`** (`2 304 B`, 256 lines, CRLF): `256` fixed-width lines of `<4-hex> <2-hex>` (`0000 00`
  through `00FF FF`). Every row is identity (`i -> i`) except line 17 (`0010 00`, index `0x10` mapped to
  `0x00`).
- **Five `<font>.txt` width lists** (`font16.txt`, `font24.txt`, `font30.txt`, `font42.txt`,
  `reallythelastsucker.txt`): each has `512` lines (`256` pairs of `<height>,\r\n` then `<width>,\r\n`).
  Every pair matches the corresponding `Woo!` `.tbl` record's `(height, width)` (`width_txt_matches=1280`,
  `width_txt_mismatches=0`).
- **`readme.txt`** (`110 B`, 3 lines): three short notes mapping font basenames to typeface sizes
  (`font8`, `font formal 10`, `font formal 11`).
- `[I]` **Runtime references:** exhaustive case-insensitive ASCII and UTF-16LE scans of `Game.exe` find
  **zero** references to `default.tbl`, `fonter.tbl`, `readme.txt`, or any of the five `<font>.txt` lists;
  all eight companion files are unreferenced build artifacts
  ([client/0001 § 2](../findings/client/0001-fonts-and-text-layout.md#2-companion-ascii-files-and-defaultmap-kamap-callers),
  [client/fonts § A3](../specs/client/fonts.md#a-font-registry-language-dispatch-and-lazy-loading)).

## Open questions

- Answered `[I]`/`[C]` in [client/0001 § 1](../findings/client/0001-fonts-and-text-layout.md#1-font-registry-language-to-charset-dispatch-and-woo-tbl-loader)
  and [client/fonts § A3, § B](../specs/client/fonts.md#a-font-registry-language-dispatch-and-lazy-loading):
  `Game.exe` reads only five `Woo!` fields (`header.count` `u16`, `header.height` `u8`, `glyph.code` `u16`,
  `glyph.width` `u8`, `glyph.frame` `u16`) and never reads `"Woo!"`, `version`, `unk_0b`, `glyph.height`, or
  `unk_02`/`unk_05`/`unk_06`/`unk_0a`.
- Answered `[I]`/`[C]` in [client/0001 § 2](../findings/client/0001-fonts-and-text-layout.md#2-companion-ascii-files-and-defaultmap-kamap-callers)
  and [client/fonts](../specs/client/fonts.md): `fn:UNICODE_LoadFontMap@0x00527790` reads only low bytes `+0`
  and `+2` of `default.map` `pairs`, all four ANSI↔UTF-16 converters (`0x00527B00..0x00527CA0`) have zero
  callers in `Game.exe`, and `fn:UNICODE_MapToUnicode@0x00527A50` is `[C]` under `run:2026-12-20-fonts-emu`.
- Answered `[I]` in [client/0001 § 2](../findings/client/0001-fonts-and-text-layout.md#2-companion-ascii-files-and-defaultmap-kamap-callers)
  and [client/fonts § A3](../specs/client/fonts.md#a-font-registry-language-dispatch-and-lazy-loading):
  all eight companion ASCII files (`default.tbl`, `fonter.tbl`, `readme.txt`, five `<font>.txt` lists) have
  zero references in `Game.exe`.
