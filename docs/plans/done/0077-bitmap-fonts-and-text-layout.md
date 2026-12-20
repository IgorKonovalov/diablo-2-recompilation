# 0077 — Bitmap fonts, glyph metrics, `ÿc` colour escapes and text layout

> **Status:** done (closed 2026-12-20; Tier A review of `lane/s77p3` accepted with 1 wording fix in `README.md`)
> **Created:** 2026-12-20
> **Owner skill(s):** human (Phase 0), archivist (Phase 1), reverser (Phase 2), spec-writer (Phase 3)
> **Related ADRs:** [0001-target-toolchain-evidence-sources](../../adrs/0001-target-toolchain-evidence-sources.md), [0005-presentation-formats-tools-only](../../adrs/0005-presentation-formats-tools-only.md), [0006-docs-gate](../../adrs/0006-docs-gate.md), [0015-emulated-reproduction](../../adrs/0015-emulated-reproduction.md), [0041-scope-audio-speech-and-fonts](../../adrs/0041-scope-audio-speech-and-fonts.md)

## TL;DR

How are the 16 font metric `.tbl` files and `default.map` under `data/local/font/latin/` structured, how do they pair with the 14 font `.dc6` glyph atlases, and how does `Game.exe` map Unicode characters to glyph frames, parse `ÿc` colour escape codes, measure string pixel widths and wrap or clip multi-line text? Once [ADR-0041](../../adrs/0041-scope-audio-speech-and-fonts.md) is accepted, this plan decodes every byte of all 16 font `.tbl` files and `default.map` (`docs/formats/font-tbl.md`, `tools/font_tbl.py`), decompiles and emulates the client text-measurement and wrapping routines, and writes `docs/specs/client/fonts.md` (row `client/fonts`, prerequisite to [plan 0080](../0080-client-ui-tooltips-automap-prediction.md)'s tooltip and UI layout specs).

## Context

- **What already exists:**
  - [`docs/formats/README.md`](../../formats/README.md) inventories `16` `.tbl` files in `data/local/font/latin/`, `1` `default.map` (`1 168 B`), `14` `.dc6` files in `data/local/font/` (already decoded at the sprite level by `tools/dc6.py`, [`dc6.md`](../../formats/dc6.md)), and `6` `.txt` files in `data/local/font/` (shipped glyph-width lists and `readme.txt`).
  - [`data/strings`](../../specs/data/strings.md) and [`data/0003-string-tables.md`](../../findings/data/0003-string-tables.md) already name `fn:UNICODE_LoadFontMap@0x00527790` (`data:g_FontMapRangeCount@0x00882B22`, `data:g_pFontMapRanges@0x00882B28`, `data:g_pFontMapTable@0x00882B2C`) for `default.map`, while [`tbl.md`](../../formats/tbl.md) explicitly notes it covers `local/lng` string tables only and not `local/font/latin` metric `.tbl` files.
- **Why before UI ([plan 0080](../0080-client-ui-tooltips-automap-prediction.md)):** item tooltips, `SkillDesc` popups, NPC scrolling speech boxes and overhead chat compute box widths and line breaks from the active font's glyph metrics and `ÿc` escape stripping.
- **Research-map row & wiki owner:** adds row `client/fonts` under the new Client band in [`docs/specs/README.md`](../../specs/README.md) (plus `docs/specs/client/README.md` overview); wiki owner is [`docs/wiki/game-data.md`](../../wiki/game-data.md) (extended with fonts and text measurement, or linked from `docs/wiki/interface.md` when plan 0080 lands).
- **Resources & budget:** zero harness slots required if p-code emulation covers string measurement and wrapping (or one short slot-1 gdb check if an OS import boundary requires live corroboration); ≤1 headless Ghidra (`-Xmx3G`) in Phase 2.

## Phases

### Phase 0 — Accept ADR-0041
- **Owner skill:** human
- **What:** owner accepts, amends or rejects [ADR-0041](../../adrs/0041-scope-audio-speech-and-fonts.md).
- **Done when:** ADR-0041 status is `accepted`.

### Phase 1 — Font `.tbl` and `default.map` format doc, parser and gate survey
- **Owner skill:** archivist (no Ghidra, no slot)
- **What:** reverse-engineer the binary layout of all `16` `data/local/font/latin/*.tbl` files and `default.map`, cross-check every entry against its paired `data/local/font/*.dc6` frame count and dimensions (and against the 6 shipped `local/font/*.txt` files), write `tools/font_tbl.py` + `tools/test_font_tbl.py` and register a `font_tbl` survey in `tools/gate.py`, and document the formats in `docs/formats/font-tbl.md` (updating `docs/formats/README.md` Coverage).
- **Outputs:** `docs/formats/font-tbl.md`, `docs/formats/README.md`, `tools/font_tbl.py`, `tools/test_font_tbl.py`, `tools/gate.py`, `tools/gate/baselines/font_tbl.txt`.
- **Done when:**
  - `tools/font_tbl.py survey workspace/merged` parses all `16` font `.tbl` files and `default.map` with `0` unparsed trailing or unknown bytes (`[C]` byte layout) and reports exact glyph-frame pairing against all `14` font `.dc6` atlases;
  - `docs/formats/README.md` updates the `.tbl` (`local/font/latin`), `.map` and `local/font` `.txt` coverage rows from `out of scope` to `described: font-tbl.md`;
  - `python3 -I tools/gate.py --full=font_tbl` is green.

### Phase 2 — Static reading and emulation: font registry, glyph lookup, `ÿc` colour codes and word wrap
- **Owner skill:** reverser (static + p-code emulation under [ADR-0015](../../adrs/0015-emulated-reproduction.md); one `workspace/ghidra-<tag>` `-Xmx3G`, no slot)
- **What:** trace `Game.exe`'s font-table registry (font IDs 0..13, `.dc6`/`.tbl` pairing, line height and cap height), `default.map` codepoint translation (`fn:UNICODE_LoadFontMap@0x00527790` and its callers), missing-glyph fallback, `ÿc` colour-escape parsing (`0xFF 'c' <codeByte>`, valid colour digits/punctuation, palette tint index per code, behaviour on malformed escapes), pixel-width measurement, and multi-line word-wrap / truncation / centering functions; corroborate width and wrap functions `[C]` under p-code emulation against a Python model in `tools/font_tbl.py`.
- **Outputs:** `docs/findings/client/0001-fonts-and-text-layout.md`, `docs/findings/client/experiments.md`, `re/symbols.csv`, `tools/font_tbl.py` (`measure` / `wrap` model).
- **Done when:**
  - every stock font ID, its `.dc6` + `.tbl` basename, fallback glyph index, `ÿc` colour map, width accumulator and line-wrapper algorithm are anchored in `re/symbols.csv` and `client/0001`;
  - p-code emulation reproduces `measure` and `wrap` bit for bit (`0` mismatches) across ASCII, high-Latin / `default.map`-mapped codepoints, embedded/malformed `ÿc` sequences, spaces, explicit newlines and overlong unbroken tokens;
  - `python3 -I tools/gate.py` is green.

### Phase 3 — Spec (`client/fonts`), overview (`client/README`) and wiki update
- **Owner skill:** spec-writer (no Ghidra, no slot)
- **What:** write `docs/specs/client/README.md` (Client band overview) and `docs/specs/client/fonts.md`, fold any code-derived semantics back into `docs/formats/font-tbl.md` (via backlog if archivist-owned, or keep format byte-only and behaviour in `client/fonts.md`), update `docs/specs/quirks/README.md`, `docs/specs/README.md` and `README.md`, and add a plain-prose Fonts & Text Layout section to [`docs/wiki/game-data.md`](../../wiki/game-data.md).
- **Outputs:** `docs/specs/client/README.md`, `docs/specs/client/fonts.md`, `docs/specs/quirks/README.md`, `docs/specs/README.md`, `docs/wiki/game-data.md`, `README.md`.
- **Done when:**
  - a reimplementer can load all 14 fonts, resolve Unicode codepoints and `ÿc` colour changes, and compute exact pixel widths and wrapped lines from `client/fonts.md` + `font-tbl.md` + `dc6.md` alone;
  - `tools/quirks.py check` and `tools/gate.py` are green (`0` errors, `W4` `0` warnings), and a **Tier A review** accepts it.

## Open questions

- How non-Latin language IDs (`KOR`, `CHI`, `JPN`, `RUS`, `POL` in [`data/strings`](../../specs/data/strings.md)) switch font directories or glyph-mapping tables when `data/local/use` selects them, given the merged 1.14b reference tree ships `local/font/latin/` only (state the code's path pattern `[I]` and stock Latin files `[C]`).
- Which of the 6 `local/font/*.txt` files are dead developer build artifacts vs ever opened at runtime (checked by string scan in Phase 2).

## Implementation log

_(lanes append dated entries as phases land: what was found, the confidence reached, surprises)_

### 2026-12-20 — Phase 1: font .tbl and default.map format doc, parser and survey (lane/a77p1, archivist)

- **Produced:** [`docs/formats/font-tbl.md`](../../formats/font-tbl.md), [`docs/formats/README.md`](../../formats/README.md) (format index + Coverage rows for `local/font/latin` `.tbl`, `.map` and `local/font` `.txt`), `tools/font_tbl.py` (`inspect`, `survey`), `tools/test_font_tbl.py`, `tools/gate.py` (`Survey("font_tbl", ...)`), and `tools/gate/baselines/font_tbl.txt`.
- **Confidence reached:** `[C]` byte layouts across all 37 files under `data/local/font/latin/` (`0` leftover bytes, `0` errors, `0` DC6 frame OOBs); `default.map` loader anchors `[I]`/`[C]` cited from [data/0003](../../findings/data/0003-string-tables.md#text-conversion); `Woo!` multi-byte field widths where Latin high bytes are 0 (`version`, `code`, `frame`) tagged `[I]`, and runtime meanings (`unk_0b`, constant unknown record bytes, `default.map` `pairs`/`indices` use, whether companion ASCII files are opened) tagged `[L]` for Phase 2.
- **Surprises for Phase 2:**
  1. Only **14** of the 16 `local/font/latin/*.tbl` files are binary `Woo!` tables (`3 596 B` = `12 B` header + `256 × 14 B` records, paired 1-to-1 with the 14 `1×256` `.dc6` atlases). The other **2** are ASCII text: `default.tbl` (`8 922 B`, Unicode Consortium ISO 8859-1 table whose 191 rows match `default.map`'s `pairs` identically) and `fonter.tbl` (`2 304 B`, 256 hex pairs with one non-identity row `0010 00`).
  2. Header `+0x0B` (`unk_0b`) takes values `{1, 8, 9, 12, 20}` (`1` in `fontformal11` despite `height=16`), so it should be checked in `Game.exe` rather than assumed to be cap height.
  3. Six glyphs have `tbl.width > dc6.width` (`'W'` in `font16`, `font24`, `font30`, `font42`, `fontexocet10`; `'w'` in `fontridiculous`), and five glyphs in `fontexocet8` (`0xAA`, `0xAC`, `0xB1`, `0xBA`, `0xF7`) have `width = 0`.
  4. All five `<font>.txt` files (`font16`, `font24`, `font30`, `font42`, `reallythelastsucker`) hold 256 `(height, width)` pairs matching their `.tbl` 100% (`1 280 / 1 280`). `font6.tbl` and `reallythelastsucker.tbl` are byte-identical while their `.dc6` files differ in terminators (`0xEEEEEEEE` vs `0xCDCDCDCD`) and 4 bytes in frame 53 (`'5'`).

### 2026-12-20 — Phase 2: font registry, Woo! loader, ÿc escapes and text-layout emulation (lane/r77p2, reverser)

- **Produced:** [`docs/findings/client/0001-fonts-and-text-layout.md`](../../findings/client/0001-fonts-and-text-layout.md), [`docs/findings/client/experiments.md`](../../findings/client/experiments.md) (`run:2026-12-20-fonts-emu`), `re/symbols.csv` (+71 `client/fonts` symbols, all `I` per ADR-0015 / `review-fixes.md` rule 14), `tools/font_tbl.py` (added lookup, width/height measurement, `ÿc` draw parser, allowed-char bitmap, word-break, word-wrap, truncation, and `default.map` models), `tools/test_font_tbl.py` (8 passing unit tests), `tools/fonts_emu.py`, and hashed artefacts under `workspace/logs/r77p2/manifest.sha256`.
- **Confidence reached:** `[C]` bit-exact p-code emulation (`run:2026-12-20-fonts-emu`, `472/472`, `0` mismatches, `8/8` single-branch negative controls caught, `41` read-only static image reads, `0` outside writes) over `FONT_LookupGlyphLatin`, `FONT_LookupGlyphBSearch`, all five width functions, `FONT_GetTextHeight` / `FONT_GetFontHeight`, `FONT_IsValidChar` (all 256 bytes), `FONT_DrawText` (`ÿc` parser + centering + upward `'\n'` step, observed at `GFX_DrawFont`), `UNICODE_IsWordBreak` (Latin + CJK kinsoku), `FONT_WrapText` (observed at `FOG_Alloc`), `TEXTBOX_TruncateToWidth`, `FONT_TruncateWithEllipsis`, and `UNICODE_MapToUnicode`. Registry/loader/LRU/2D-renderer palette-shift indexing and companion-file / `Woo!`-field audits are `[I]`.
- **Answers to `font-tbl.md` Open Questions & Surprises for Phase 3:**
  1. **`Woo!` fields read vs ignored:** `FONT_LoadTbl` does not validate `"Woo!"` or `version`; across all binary xrefs, `Game.exe` reads only header `+0x08` (`u16 count`), header `+0x0A` (`u8 height`), and glyph `+0x00` (`u16 code`), `+0x03` (`u8 width`), `+0x08` (`u16 frame`). Header `+0x0B` (`unk_0b`), `magic`, `version`, and glyph `+0x02`/`+0x04`/`+0x05`/`+0x06`/`+0x0A` are never read.
  2. **Companion ASCII files & `default.map`:** `default.tbl`, `fonter.tbl`, `readme.txt`, and all five `<font>.txt` files have `0` references in `Game.exe`. `D2WinFont.cpp` never reads `default.map`; the four ANSI↔UTF-16 converters using `pairs`/`indices` (`0x00527B00..0x00527CA0`) have `0` callers in `Game.exe`, leaving `UNICODE_CharCount` / `UNICODE_IsWideByte` as the sole live consumers of `default.map`.
  3. **Four distinct `ÿ` escape behaviours:** `FONT_DrawText` parses case-sensitive `ÿc<codeByte>` with **signed** `< 13` (so `'0'..'<'` map to `.pl2` `text_shifts[0..12]`, `>= '='` clamps to `0`, and `< '0'` like `ÿc/` / `ÿc-` passes negative indices that index backward into `selected_shift`/`inv_color_vars`/`light_levels`); `FONT_GetTextWidth`/`FONT_GetLineWidth` strip any `0x00FF` + 2 units (adding width of `'m'` on case-insensitive `ÿm`/`ÿM`); `FONT_GetTextWidthN` (used by `FONT_WrapText`) strips `ÿc0..ÿc6` only when `i + 3 < nChars` (so `ÿc7..ÿc<` and slice-end escapes are measured as visible glyphs!); `FONT_GetRawWidth` strips nothing.
  4. **Missing-glyph fallback split:** Latin direct lookup (`0x00501650`) falls back to glyph `0` (`+0`) for `code > 0xFF`, whereas non-Latin binary search (`0x00501690`) falls back to glyph `31` (`+0x1B2`).
  5. **Tooltip auto-downsize & upward newlines:** `FONT_DrawText` moves `y` upward by `-(height * g_FontLineSpacingNum) / 10` on `'\n'`, and `FONT_DrawFramedPopup` auto-downsizes `Font16 → Font8 → Font6` when `FONT_GetTextHeight > screen_h - 10`.

### 2026-12-20 — Phase 3: Client overview, `client/fonts` spec, quirks and wiki update (lane/s77p3, spec-writer)

- **Produced:** [`docs/specs/client/README.md`](../../specs/client/README.md) (`client/overview`, C 4 / I 3 / L 2), [`docs/specs/client/fonts.md`](../../specs/client/fonts.md) (`client/fonts`, C 81 / I 73 / L 3), [`docs/specs/quirks/README.md`](../../specs/quirks/README.md) (`+14` entries `Q556..Q569`, Coverage `client/fonts` `14/14`, total `569` entries), [`docs/specs/README.md`](../../specs/README.md) (`client/fonts` and `quirks` rows), [`docs/wiki/game-data.md`](../../wiki/game-data.md) (plain-prose Bitmap fonts and text layout section + `based_on`), [`README.md`](../../../README.md) (Client and media status row + current-state scope/counts), and archivist backlog entry [`docs/backlog/2026-12-20-spec-writer-archivist-font-tbl-fold-phase2-semantics.md`](../../backlog/archive/2026-12-20-spec-writer-archivist-font-tbl-fold-phase2-semantics.md) to close the three answered `[L]` open questions in [`docs/formats/font-tbl.md`](../../formats/font-tbl.md).
- **Open questions (3 `[L]`):** hardware 3D font tinting (Direct3D/Glide, deferred to Plan 0078 Phase 2a), multi-line `FONT_WrapText` continuation past the first `FOG_Alloc` heap boundary (`[I]` static reading), and non-Latin `.tbl`/`default.map` files not shipped in the English install.
- **Next:** Tier A architect review accepted (`8323da1`); Plan 0077 closed 2026-12-20.
