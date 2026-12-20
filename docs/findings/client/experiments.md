# Client experiments

## run:2026-12-20-fonts-emu

- **Question:** (plan 0077 Phase 2) Do `Game.exe`'s own bitmap-font lookup, pixel-width measurement, height calculation, allowed-character bitmap, `ÿc` colour-escape parser, word-break predicate, word wrapper, truncation helpers, and `default.map` lookup match the independent Python model in `tools/font_tbl.py` bit for bit under Ghidra's p-code emulator ([ADR-0015](../../adrs/0015-emulated-reproduction.md), [ADR-0021](../../adrs/0021-observed-boundaries-in-emulation.md))?
- **Setup:** Ghidra `12.1.2` (`Ghidra_12.1.2_build`) headless via `tools/ghidra.sh emuboundary` (`EmuBoundary.java`) on project copy `workspace/ghidra-r77p2` (`GHIDRA_HEADLESS_MAXMEM=3G`) over the pinned `Game.exe` (`631066c1…adaaf`, image base `0x00400000`). No code is patched or stubbed; fatal exit `0x00681E09` is guarded, and two downstream boundaries are observed (`observe 0x004F64B0` `GFX_DrawFont` for `FONT_DrawText`; `observe 0x0040B380` `FOG_Alloc` for `FONT_WrapText`).
  - **Tools:** `tools/font_tbl.py` (`3f81d5b2…650a`), `tools/fonts_emu.py` (`ca856256…279b`).
  - **Declared memory (`workspace/logs/r77p2/mem.spec`, `6c088c86…95d9`):** loads five real shipped `Woo!` `.tbl` files from `workspace/merged/data/local/font/latin/` (`font16.tbl`, `fontexocet8.tbl`, `font8.tbl`, `font42.tbl`, `font6.tbl`), two synthetic `Woo!` tables (`synth_bsearch.tbl` with distinct `glyph[0]`/`glyph[31]` widths and sparse high-Unicode codepoints `0x0410`, `0x3042`, `0xAC00`, `0xFFFE`; `synth_empty.tbl` with `count = 0`), and the parsed `pairs`/`indices` arrays of shipped `workspace/merged/data/local/font/latin/default.map`, plus `g_Fonts` descriptors, `g_wszColorEscape` (`L"c"`), `g_wszMonsterEscape` (`L"m"`), and `g_LangLoaded = 1`.
  - **Declared outside read set (ADR-0015 condition 2):** `41` unique read sites, `0` outside writes (`outside_writes=0`). Every outside read hits unmodified static image constants:
    - `0x006DC9B8..0x006DC9D7` (`.rdata`, 8 reads: `data:g_FontValidCharBitmap@0x006DC9B8`)
    - `0x006DCC48` (`.rdata`, 1 read: `"...\0"` literal)
    - `0x00730578..0x00730777` (`.data`, 9 read sites: `data:g_UnicodeToUpper@0x00730578`; all 15 image refs verified `movzx` read-only with 0 writers)
    - `0x0096DFE4` (`.bss` = `0`, C-locale unchanged flag), `0x0074AB98` (`_pctype` → `.rdata` `0x006F9280`), and `0x006F9280..0x006F947F` (`.rdata`, 21 reads: MSVC C-locale ctype table for `_isspace`).
- **Artefacts** (workspace, not in git; verified `sha256sum -c manifest.sha256` from `workspace/logs/r77p2/`):
  - `workspace/logs/r77p2/manifest.sha256` (11 hashed files, passing `sha256sum -c`)
  - `workspace/logs/r77p2/font-strings-scan.txt` (`b101aa84…410`), `woo-field-audit.txt` (`aef5a0d0…f5a`)
  - `workspace/logs/r77p2/mem.spec` (`6c088c86…5d9`), `cases.txt` (`0584e1bb…262`), `meta.json` (`fdbd37ab…7d4`)
  - `workspace/logs/r77p2/emu.out` (`f2ebfdee…8c5`), `check-fonts-emu.txt` (`49faec71…f07`)
- **Procedure:**
  ```
  python3 -I tools/fonts_emu.py build workspace/merged workspace/logs/r77p2
  GHIDRA_HEADLESS_MAXMEM=3G GHIDRA_PROJ_DIR=workspace/ghidra-r77p2 \
    tools/ghidra.sh emuboundary workspace/logs/r77p2/cases.txt workspace/logs/r77p2/mem.spec \
    > workspace/logs/r77p2/emu.out
  python3 -I tools/fonts_emu.py check workspace/merged workspace/logs/r77p2 workspace/logs/r77p2/emu.out \
    | tee workspace/logs/r77p2/check-fonts-emu.txt
  ```
- **Results (`check-fonts-emu.txt`):** `CHECK fonts_emu total=472 ok=472 mismatches=0 controls=8/8 outside_reads=41 outside_writes=0`.

  | Family | Entry address | Cases | Matches | Branches covered |
  |---|---|---:|---:|---|
  | `lookup_latin` | `0x00501650` | 16 | 16 | `<= 0xFF` direct index (`'W'`, zero-width `fontexocet8`), `> 0xFF` → glyph `0` |
  | `lookup_bsearch` | `0x00501690` | 22 | 22 | hit (lo/mid/hi/sparse Unicode), miss → glyph `31` (`+0x1B2`), `count = 0` → glyph `31` |
  | `width_n` | `0x00501730` | 19 | 19 | empty, `nChars` cap, `'\n'` skip, `ÿc0..ÿc6` skip iff `i+3 < nChars`, `ÿc7..ÿc<` & `ÿC` & `ÿm` measured, `'W'` `tbl.width`, zero-width, fallback |
  | `raw_width_n` / `raw_width` | `0x005017D0`, `0x00501820` | 14 | 14 | no `ÿc` stripping, `'\n'` skip, `'W'`, zero-width, fallback |
  | `text_width` / `line_width` | `0x00501840`, `0x00501910` | 34 | 34 | multi-line max, first-line stop, `ÿc*` 0 px, `ÿm`/`ÿM` + `'m'` width, `ÿx` 0 px, truncated trailing `ÿ`/`ÿc`/`ÿm`, fallback |
  | `text_height` / `font_height` | `0x005019C0`, `0x00501A40` | 16 | 16 | 0..3 newlines, 5 fonts, `LineHeightNum ∈ {13, 14, 15, 16, 17}` |
  | `valid_char` | `0x00502550` | 256 | 256 | exhaustive `0x00..0xFF` (192 allowed, 64 rejected incl. explicit `0xFF`) |
  | `draw_color` (obs `0x004F64B0`) | `0x00501A80` | 32 | 32 | all 13 codes `'0'..'<'`, overflow `>= 13 → 0`, negative `< '0'` passthrough, chained/truncated/non-`'c'`, centering `>> 1`, upward `'\n'` step |
  | `word_break` | `0x00526D30` | 25 | 25 | `idx=0`, Latin `_isspace` (`0x20`, `0x09`, `0x0A`), KOR (`lang=7`) Latin rule, JPN/SIN/CHI (`lang ∈ {6, 8, 9}`) all 9 kinsoku + ASCII/fullwidth alnum |
  | `wrap_text` (obs `0x0040B380`) | `0x00502970` | 10 | 10 | single-line fast path, word-break path (`FONT_WrapAllocLine`), hard-break unbroken token, `ÿc1..6` vs `ÿc8..9`, `'W'`, JPN kana break |
  | `trunc_width` / `trunc_ellipsis` | `0x004FBEE0`, `0x00503EC0` | 14 | 14 | fits, exact-width `>=` boundary, mid-word, `maxWidth=0`, `"..."` append |
  | `map_to_unicode` | `0x00527A50` | 14 | 14 | `< 0x20` passthrough, mapped ISO 8859-1 hits, `0x7F..0x9F` gaps → `-1`, `>= 0x100` → `-1` |
  | **Total** | | **472** | **472** | **0 mismatches** |

- **Negative controls (`8/8` caught, single-branch perturbations):**
  - `bsearch_fallback0` (`lookup_bsearch`): `8` cases diverged (confirms glyph `31` `+0x1B2` fallback vs glyph `0`).
  - `width_n_no_bound` (`width_n`): `2` cases diverged (confirms strict `i + 3 < nChars` guard).
  - `width_n_all_colors` (`width_n`): `2` cases diverged (confirms `ÿc7..ÿc<` are not skipped by `FONT_GetTextWidthN`).
  - `width_dc6_W` (`width_n`): `1` case diverged (confirms `tbl.width = 16` wins over `dc6.width = 14` on `font16` `'W'`).
  - `ignore_m_escape` (`text_width`): `4` cases diverged (confirms `ÿm` / `ÿM` adds glyph `'m'` width).
  - `unsigned_color_clamp` (`draw_color`): `4` cases diverged (confirms signed `jl 0xD` lets negative colour indices pass through).
  - `wb_latin_only` (`word_break`): `1` case diverged (confirms JPN/SIN/CHI CJK break branch).
  - `trunc_gt` (`trunc_width`): `2` cases diverged (confirms `>=` rather than `>` boundary).
- **Branches not reached by emulation (stay `[I]`):** `FONT_Init` / `FONT_SetFont` file/heap loading (`FILE_LoadWhole`, DC6 loader, `GetTickCount` LRU eviction), `FONT_DrawTextClipped` / `FONT_DrawTextNoColor`, multi-line continuation of `FONT_WrapText` past the first `FOG_Alloc` boundary (including the `start <= len` trailing-empty-line iteration), and the 2D/3D renderer `DrawFont` bodies past `0x004F64B0`.
- **Evidence produced:** backs `[C]` claims in [client/0001](0001-fonts-and-text-layout.md) (`run:2026-12-20-fonts-emu`).
