# 0001 — Bitmap fonts, glyph metrics, `ÿc` colour escapes, pixel width and word wrapping

> **Subsystem:** client/fonts
> **Question:** How does `Game.exe` register and load the 14 bitmap fonts (`Woo!` `.tbl` + `.dc6`), use `default.map` and companion files, parse `ÿc` / `ÿm` escapes, measure string widths and heights, wrap multi-line text, and truncate strings?
> **Date:** 2026-12-20   **Plan:** 0077   **Status:** answered

## Answer (summary)

- [I] **Font registry (14 fonts, IDs `0..13`) and charset selection.** `data:g_FontNames@0x006DC980` maps font IDs `0..13` to `Font8`, `Font16`, `Font30`, `Font42`, `FontFormal10`, `FontFormal12`, `Font6`, `Font24`, `FontFormal11`, `FontExocet10`, `FontRidiculous`, `FontExocet8`, `ReallyTheLastSucker`, and `FontInGameChat`, loaded lazily on `fn:FONT_SetFont@0x00502EF0` into the 14-slot `20`-byte table `data:g_Fonts@0x00841DA8` (`Font16`, ID `1`, preloaded by `fn:FONT_Init@0x00502C60`). `fn:FONT_Init@0x00502C60` switches on `fn:LNG_GetLanguageIndex@0x00525150` to pick `data:g_FontCharsetDir@0x00841D8C` (`Latin\`, `JPN\`, `KOR\`, `CHI\`, `LATIN2\`, `CYR\`, `LATIN\` with `data:g_bKoreanChatFontOverride@0x00841EC6 = 1` for lang `12`), the line-spacing ratios (`data:g_FontLineSpacingNum@0x0072E000`, `data:g_FontLineHeightNum@0x0072E004`, `data:g_FontBaselineOffsetNum@0x0072E008`), and the lookup function pointer `data:g_pfnFontLookup@0x00841DA0`.
- [I] **`Woo!` `.tbl` fields read vs ignored (settles [`font-tbl.md`](../../formats/font-tbl.md) Open Question 1).** `fn:FONT_LoadTbl@0x00501580` loads the raw `.tbl` via `fn:FILE_LoadWhole@0x00517079` with no header validation and stores `pTblHeader = raw` and `pTblGlyphs = raw + 0x0C`. Across every binary xref to `data:g_Fonts@0x00841DA8`, `0x00841DB0`, `0x00841DB4`, and `data:g_pfnFontLookup@0x00841DA0` (`workspace/logs/r77p2/woo-field-audit.txt`), `Game.exe` reads **only five fields**: header `+0x08` (`u16 count`, `fn:FONT_LookupGlyphBSearch@0x00501690`), header `+0x0A` (`u8 height`, 13 read sites across `D2WinFont.cpp`), glyph `+0x00` (`u16 code`, `fn:FONT_LookupGlyphBSearch@0x00501690`), glyph `+0x03` (`u8 width`, all 15 lookup call sites), and glyph `+0x08` (`u16 frame`, 9 draw sites). Header `+0x00` (`"Woo!"`), `+0x04` (`version`), `+0x0B` (`unk_0b`), and glyph `+0x02`, `+0x04` (`glyph.height`), `+0x05`, `+0x06`, `+0x0A` are **never read**; the three `0x216F6F57` (`"Woo!"`) immediates in `.text` (`0x00532C0D`, `0x0056937E`, `0x0056A396`) belong to `.d2s` save headers, not fonts.
- [I] **Companion ASCII files and `default.map` callers (settles [`font-tbl.md`](../../formats/font-tbl.md) Open Questions 2–3).** Exhaustive case-insensitive ASCII and UTF-16LE string scans of `Game.exe` (`workspace/logs/r77p2/font-strings-scan.txt`) find **0** references to `default.tbl`, `fonter.tbl`, `readme.txt`, or any `<font>.txt` (`font16.txt`, `font24.txt`, `font30.txt`, `font42.txt`, `reallythelastsucker.txt`): all 8 companion files are unreferenced build artifacts. For `default.map`, `fn:UNICODE_LoadFontMap@0x00527790` reads only the low byte of each `u16` in `pairs` (`0x00527953..0x0052795E`) into `data:g_pFontMapPairs@0x00882B24` and copies `indices` into `data:g_pFontMapTable@0x00882B2C`; however, the four ANSI↔UTF-16 converters that read `pairs` and `indices` (`fn:UNICODE_AnsiToUnicode@0x00527B50` → `fn:UNICODE_MapToUnicode@0x00527A50`, `fn:UNICODE_UnicodeToMap@0x00527B00`, `fn:UNICODE_UnicodeToAnsi@0x00527BE0`, `fn:UNICODE_AnsiByteLen@0x00527CA0`) have **0** direct callers or pointer references anywhere in `Game.exe`, and `D2WinFont.cpp` never reads `default.map`.
- [C] **Dual glyph lookup & missing-glyph fallback.** Under p-code emulation (`run:2026-12-20-fonts-emu`, `16/16` Latin + `22/22` bsearch), `fn:FONT_LookupGlyphLatin@0x00501650` indexes `pTblGlyphs + 14 * code` for `code <= 0xFF` and falls back to glyph **`0`** (`pTblGlyphs + 0`) for `code > 0xFF`; `fn:FONT_LookupGlyphBSearch@0x00501690` binary-searches `u16 code` across `count` records (capped at `1 001` iterations) and falls back to glyph **`31`** (`pTblGlyphs + 0x1B2`) on miss or `count == 0`. Every width routine adds glyph `+0x03` (`tbl.width`), including glyphs where `tbl.width > dc6.width` (e.g. `'W'` in `font16.tbl` = `16` px vs `.dc6` `14` px) and `width = 0` (`fontexocet8.tbl`). (`0x00501650`, `0x00501690`, `run:2026-12-20-fonts-emu`)
- [C] **`ÿc` / `ÿm` escape semantics differ across four code paths.** Under emulation (`run:2026-12-20-fonts-emu`, `32/32` draw observed at `fn:GFX_DrawFont@0x004F64B0`, `19/19` `width_n`, `17/17` `text_width`, `17/17` `line_width`, `7/7` `raw_width_n`, `7/7` `raw_width`):
  - Coloured draw (`fn:FONT_DrawText@0x00501A80`, and same code in `fn:FONT_DrawTextEx@0x00501C30`, `fn:FONT_DrawTextClippedX@0x00501FE0`): on `0x00FF` followed by case-sensitive `'c'` (or NUL via `fn:UNICODE_Strncmp@0x00526540`), sets `color = p[2] - 0x30` with a **signed** `< 13` check (`cmp eax, 0xD; jl` at `0x00501B40`): `'0'..'<'` select indices `0..12` (matching the 13 `.pl2` `text_colors`/`text_shifts` slots copied by `fn:PALETTE_LoadAct@0x004FB1E0` and `fn:PALETTE_PushTables@0x004FB010`), `>= 13` clamps to `0`, truncated `ÿ` / `ÿc` resets `color = 0`, non-`'c'` draws `0x00FF` literally, and `< '0'` (`'/'` = `-1`, `'-'` = `-3`, etc.) passes a **negative** index straight to `fn:GFX_DrawFont@0x004F64B0` (which in `fn:DDRAW_DrawFont@0x005120A0` and `fn:GDI_DrawFont@0x006C85A0` indexes backward out of `text_shifts` into `selected_shift`/`inv_color_vars`/`light_levels` `[I]`).
  - `fn:FONT_GetTextWidth@0x00501840` (multi-line max) and `fn:FONT_GetLineWidth@0x00501910` (up to `'\n'`): on **any** `0x00FF`, calls `fn:UNICODE_Strnicmp@0x00526610(p+1, L"m", 1)` (case-insensitive `'m'`/`'M'`), adds width of glyph `'m'` (`0x006D`) on match or `0` otherwise, and unconditionally skips 3 units.
  - `fn:FONT_GetTextWidthN@0x00501730` (prefix width used by word wrap): skips `'\n'`, and skips `ÿc<d>` **only** when `i + 3 < nChars` (strictly `<`, so an escape at slice end is measured as 3 glyphs), `p[1] == 'c'`, and `'0' <= p[2] <= '6'` (codes `'7'..'<'` are **not** stripped!).
  - `fn:FONT_GetRawWidthN@0x005017D0` / `fn:FONT_GetRawWidth@0x00501820`: skip `'\n'` only, no escape stripping.
- [C] **Line height, word wrap, truncation and allowed-character bitmap.** Under emulation (`run:2026-12-20-fonts-emu`): `fn:FONT_GetTextHeight@0x005019C0` (`11/11`) returns `trunc_div(height * g_FontLineHeightNum * (1 + count('\n')), 10)`; `fn:FONT_DrawText@0x00501A80` steps `y` **upward** on `'\n'` by `trunc_div(-(height * g_FontLineSpacingNum), 10)` and centers lines by `(box_w - line_w) >> 1`; `fn:UNICODE_IsWordBreak@0x00526D30` (`25/25`) uses `_isspace` (`0x09..0x0D, 0x20`) for Latin/KOR/POL/RUS and CJK kinsoku/alphanumeric rules for JPN/SIN/CHI (`lang ∈ {6, 8, 9}`); `fn:FONT_WrapText@0x00502970` (`10/10` observed at `0x0040B380`) scans backward with `fn:FONT_GetTextWidthN@0x00501730`, retreats to a word break or hard-breaks unbroken tokens, and trims one leading space in `fn:FONT_WrapAllocLine@0x005028E0`; `fn:TEXTBOX_TruncateToWidth@0x004FBEE0` (`7/7`) and `fn:FONT_TruncateWithEllipsis@0x00503EC0` (`7/7`) break at first prefix `>= max_width`; `fn:FONT_IsValidChar@0x00502550` (`256/256`) accepts exactly 192 byte values (`0xFF` rejected explicitly). (`run:2026-12-20-fonts-emu`)

## Leads used

- None. All addresses, layouts, colour tables, and algorithms were recovered directly from `Game.exe` and `workspace/merged/data/local/font/latin/`.

## Functions

All new symbol rows remain `I` in `re/symbols.csv` per ADR-0015 / `review-fixes.md` rule 14 (emulation over a declared scratch image confirms the input→output map, not live in-game invocation). Existing `data/strings` symbols reused verbatim: `fn:LNG_GetLanguageIndex@0x00525150`, `fn:UNICODE_Utf8ToUtf16@0x00526320`, `fn:sub_005267E0_WStrCpy@0x005267E0`, `fn:sub_00526800_WStrLen@0x00526800`, `fn:UNICODE_IsWideByte@0x005276E0`, `fn:UNICODE_LoadFontMap@0x00527790`, `fn:UNICODE_CharCount@0x00527D50`, `fn:FILE_LoadWhole@0x00517079`.

| Address | Name | Role | Tag |
|---|---|---|---|
| `0x004F64B0` | `GFX_DrawFont` | Dispatches glyph draw to active renderer vtable `+0x88` (`color` in arg 6) | I |
| `0x004FB010` | `PALETTE_PushTables` | Builds `D2GfxPaletteTables` (`+0xD0` = 13 `text_shifts` ptrs, `+0x114` = `text_colors`) | I |
| `0x004FB1E0` | `PALETTE_LoadAct` | Copies `.pl2 + 0x6B600` (39 B) → `g_Pl2TextColors`, `+0x6B627` (3 328 B) → `g_Pl2TextShifts` | I |
| `0x004FBEE0` | `TEXTBOX_TruncateToWidth` | In-place UTF-16 NUL truncation at first prefix with `FONT_GetRawWidthN >= maxWidth` | I |
| `0x004FC9B0` | `TEXTBOX_AddLine` | Appends text-box line; delegates to `TEXTBOX_WrapAndAddLine` when raw width `>=` box width | I |
| `0x004FCDA0` | `TEXTBOX_WrapAndAddLine` | Splits text-box line on last `0x20` space before raw width `>=` box width (no `ÿc` strip) | I |
| `0x005013A0` | `FONT_BuildDc6Path` | Formats `DATA\LOCAL\Font\<charset><FontName>` (or `KOR\FontInGameChat` if override set) | I |
| `0x00501490` | `FONT_BuildTblPath` | Formats `DATA\LOCAL\Font\<charset><FontName>.tbl` | I |
| `0x00501580` | `FONT_LoadTbl` | Loads font `.tbl` via `FILE_LoadWhole`; sets `pTblRaw = pTblHeader = buf`, `pTblGlyphs = buf + 0x0C` | I |
| `0x005015F0` | `FONT_UnloadAll` | Frees all 14 cached `.dc6` / `.tbl` buffers and `g_pMonsterIndicatorsDc6` | I |
| `0x00501650` | `FONT_LookupGlyphLatin` | Direct index `pTblGlyphs + 14 * code` for `code <= 0xFF`; fallback glyph `0` (`+0`) | I |
| `0x00501690` | `FONT_LookupGlyphBSearch` | Binary search over `count` records by `u16 code` (max 1 001 steps); fallback glyph `31` (`+0x1B2`) | I |
| `0x00501730` | `FONT_GetTextWidthN` | Prefix width (`nChars`); skips `'\n'`, skips `ÿc0..ÿc6` only when `i + 3 < nChars` | I |
| `0x005017D0` | `FONT_GetRawWidthN` | Prefix width (`nChars`); skips `'\n'`, no `ÿc` stripping | I |
| `0x00501820` | `FONT_GetRawWidth` | Wrapper: `FONT_GetRawWidthN(str, WStrLen(str))` | I |
| `0x00501840` | `FONT_GetTextWidth` | Max width across `'\n'` lines; `0x00FF` skips 3 units (adds width `'m'` if `p[1]` is `'m'`/`'M'`) | I |
| `0x00501910` | `FONT_GetLineWidth` | Single-line width up to first `'\n'`; same `0x00FF` / `ÿm` rule as `FONT_GetTextWidth` | I |
| `0x005019C0` | `FONT_GetTextHeight` | Returns `(header.height * g_FontLineHeightNum * (1 + count('\n'))) / 10` | I |
| `0x00501A40` | `FONT_GetFontHeight` | Returns active font's `u8` header `+0x0A` (`height`) | I |
| `0x00501A80` | `FONT_DrawText` | Core UTF-16 renderer: `ÿc` colour parser, centering, upward `'\n'` step, calls `GFX_DrawFont` | I |
| `0x00501C30` | `FONT_DrawTextEx` | Like `FONT_DrawText` with caller-supplied draw mode (`param_4`) and fixed `-16 / 10` newline step | I |
| `0x00501DF0` | `FONT_DrawTextClipped` | Vertically clipped draw (scrolling NPC speech): skips `ÿc`, draws `ÿm` icon from `MonsterIndicators` | I |
| `0x00501FE0` | `FONT_DrawTextClippedX` | Horizontally clipped draw (scrolling text-box marquee): same `ÿc` parser as `FONT_DrawText` | I |
| `0x00502190` | `FONT_DrawTextNoColor` | Unreferenced/bugged loop (never terminates when `len > 0`); skips 3 units on `0x00FF` | I |
| `0x00502320` | `FONT_DrawTextAt` | Public entry (203 callers): optional box width (`GetTextWidth + 8`) then `FONT_DrawText` | I |
| `0x005023B0` | `FONT_DrawFramedText` | Draws screen-clamped background box + centered `FONT_DrawText` (`y - height * 3 / 10`) | I |
| `0x00502480` | `FONT_DrawHoverBox` | Single-line hover box (`y - height`..`y`) + centered `FONT_DrawText` (`y - 2`) | I |
| `0x00502520` | `FONT_GetTextDimensions` | Writes `*outW = FONT_GetTextWidth(s)` and `*outH = FONT_GetTextHeight(s)` | I |
| `0x00502550` | `FONT_IsValidChar` | Rejects `0xFF` explicitly, else tests bit `cl` in `g_FontValidCharBitmap` (192 allowed) | I |
| `0x005025C0` | `FONT_DrawSelectedBox` | Draws highlighted text-box row background + left-aligned `FONT_DrawText` | I |
| `0x005028A0` | `FONT_FreeWrappedLines` | Frees linked list returned by `FONT_WrapText` | I |
| `0x005028E0` | `FONT_WrapAllocLine` | Allocates wrapped line node; trims 1 leading ASCII `_isspace` char when `param_3 != 0` | I |
| `0x00502970` | `FONT_WrapText` | Greedy backward-scan word wrapper into singly-linked list (`FONT_GetTextWidthN` + `UNICODE_IsWordBreak`) | I |
| `0x00502C60` | `FONT_Init` | Selects charset dir, line ratios, lookup fn per language; preloads `Font16` + `MonsterIndicators` + `L"c"`/`L"m"` | I |
| `0x00502EF0` | `FONT_SetFont` | Switches active font ID, lazy-loads `.dc6`/`.tbl`, LRU-evicts stale `.dc6` (> 240 ticks every > 600 ticks) | I |
| `0x00503000` | `FONT_DrawFramedPopup` | Tooltip/hover popup renderer: auto-downsizes `Font16 → Font8 → Font6` if taller than screen − 10 | I |
| `0x00503EC0` | `FONT_TruncateWithEllipsis` | Narrows to ASCII, truncates at first prefix with `FONT_GetRawWidthN >= maxWidth`, appends `"..."` | I |
| `0x005120A0` | `DDRAW_DrawFont` | DirectDraw glyph blit: when `color != 0`, reads `text_shifts` at `g_pPalTables + 0xD0 + color * 4` | I |
| `0x00526540` | `UNICODE_Strncmp` | Case-sensitive UTF-16 prefix compare (`n` units); returns `0` immediately if `*s1 == 0` | I |
| `0x00526610` | `UNICODE_Strnicmp` | Case-insensitive UTF-16 prefix compare via `g_UnicodeToUpper` (`0x00..0xFF`) | I |
| `0x00526790` | `UNICODE_Strncpy` | Copies up to `n` UTF-16 units and zero-pads remainder | I |
| `0x00526D30` | `UNICODE_IsWordBreak` | Word-break predicate: `_isspace` for Latin/KOR/POL/RUS, CJK kinsoku/alnum for JPN/SIN/CHI | I |
| `0x00527720` | `UNICODE_FreeFontMap` | Frees `g_pFontMapRanges`, `g_pFontMapPairs`, `g_pFontMapTable` | I |
| `0x00527A50` | `UNICODE_MapToUnicode` | Binary search over `g_pFontMapPairs[g_pFontMapTable[mid]].src` → `.dst` (called only by dead `0x00527B50`) | I |
| `0x00527AE0` | `UNICODE_CompareMapDst` | `bsearch` comparator on `pair.dst` (`+2`) | I |
| `0x00527B00` | `UNICODE_UnicodeToMap` | `bsearch` over `g_pFontMapPairs[].dst` → `.src` (0 callers in `Game.exe`) | I |
| `0x00527B50` | `UNICODE_AnsiToUnicode` | Converts narrow/MBCS string via `UNICODE_IsWideByte` + `UNICODE_MapToUnicode` (0 callers) | I |
| `0x00527BE0` | `UNICODE_UnicodeToAnsi` | Converts UTF-16 string via `bsearch` + `UNICODE_IsWideByte` (0 callers) | I |
| `0x00527CA0` | `UNICODE_AnsiByteLen` | Measures narrow byte length via `bsearch` + `UNICODE_IsWideByte` (0 callers) | I |
| `0x00606930` | `PALETTE_BuildPl2` | Synthesizes a `.pl2` buffer, copying 39 B `g_Pl2TextColorsDefault` into `+0x6B600` | I |
| `0x006C85A0` | `GDI_DrawFont` | GDI glyph blit: identical `text_shifts` indexing (`+0xD0 + color * 4` when `color != 0`) to `DDRAW_DrawFont` | I |

## Walkthrough

### 1. Font registry, language-to-charset dispatch, and `Woo!` `.tbl` loader

```mermaid
flowchart TD
  Init["FONT_Init (0x00502C60)"] --> Lang["LNG_GetLanguageIndex (0x00525150)"]
  Lang -->|"0..5 (ENG..ITA)"| Lat["g_FontCharsetDir = Latin\\<br/>lookup = FONT_LookupGlyphLatin"]
  Lang -->|"6 (JPN), 7 (KOR), 8/9 (CHI), 10 (POL), 11 (RUS), default"| NonLat["charset dir per switch<br/>lookup = FONT_LookupGlyphBSearch"]
  Lang -->|"12 (ENG/HAN)"| KorChat["g_FontCharsetDir = LATIN\\, override=1<br/>ID 13 uses KOR\\ + BSearch; 0..12 use Latin"]
  Set["FONT_SetFont (0x00502EF0)"] --> Lazy{"g_Fonts[id].pDC6 == NULL?"}
  Lazy -->|yes| Load["BuildDc6Path + LoadDC6<br/>FONT_LoadTbl (FILE_LoadWhole)<br/>pTblHeader = raw, pTblGlyphs = raw + 0x0C"]
  Lazy -->|no| Tick["Update dwLastUseTick"]
```

- [I] **Font name table (`data:g_FontNames@0x006DC980`).** Fourteen 32-bit string pointers at `0x006DC980..0x006DC9B7` map every stock font ID `0..13` to its `.dc6` / `.tbl` basename (`fn:FONT_BuildDc6Path@0x005013A0`, `fn:FONT_BuildTblPath@0x00501490`):

  | Font ID | String ptr | Basename | `Woo!` `height` (`+0x0A`) | `unk_0b` (`+0x0B`, unread) |
  |---:|---|---|---:|---:|
  | `0` | `0x006DC978` | `Font8` | 14 | 8 |
  | `1` | `0x006DC970` | `Font16` | 10 | 20 |
  | `2` | `0x006DC968` | `Font30` | 19 | 20 |
  | `3` | `0x006DC960` | `Font42` | 27 | 20 |
  | `4` | `0x006DC950` | `FontFormal10` | 15 | 9 |
  | `5` | `0x006DC940` | `FontFormal12` | 20 | 12 |
  | `6` | `0x006DC938` | `Font6` | 7 | 20 |
  | `7` | `0x006DC930` | `Font24` | 15 | 20 |
  | `8` | `0x006DC920` | `FontFormal11` | 16 | 1 |
  | `9` | `0x006DC910` | `FontExocet10` | 10 | 20 |
  | `10` | `0x006DC900` | `FontRidiculous` | 7 | 20 |
  | `11` | `0x006DC8F4` | `FontExocet8` | 13 | 8 |
  | `12` | `0x006DC8E0` | `ReallyTheLastSucker` | 7 | 20 |
  | `13` | `0x006DC8D0` | `FontInGameChat` | 15 | 9 |

- [I] **Language-to-charset table (`fn:FONT_Init@0x00502C60`).** Calls `fn:LNG_GetLanguageIndex@0x00525150` (`data:g_LanguageTable@0x007303DC`) and initializes `data:g_FontCharsetDir@0x00841D8C`, `data:g_bKoreanChatFontOverride@0x00841EC6`, `data:g_pfnFontLookup@0x00841DA0`, and the three `/10` vertical metrics (`data:g_FontLineSpacingNum@0x0072E000` = `16`, `data:g_FontLineHeightNum@0x0072E004` = `17`, `data:g_FontBaselineOffsetNum@0x0072E008` = `3` defaults before the branch):

  | `LNG_GetLanguageIndex` | Table code / f1 | `g_FontCharsetDir` | Lookup fn | `LineSpacingNum` | `LineHeightNum` | `BaselineOffsetNum` |
  |---|---|---|---|---:|---:|---:|
  | `0..5` | `ENG/ESP/DEU/FRA/POR/ITA` | `Latin\` (`0x006DCA58`) | `FONT_LookupGlyphLatin` | 16 | 16 | 3 |
  | `6` | `ENG / JPN` | `JPN\` (`0x006DCA48`) | `FONT_LookupGlyphBSearch` | 14 | 15 | 5 |
  | `7` | `ENG / HAN` | `KOR\` (`0x006DC9D8`) | `FONT_LookupGlyphBSearch` | 16 | 17 | 5 |
  | `8, 9` | `ENG / SIN, CHI` | `CHI\` (`0x006DCA40`) | `FONT_LookupGlyphBSearch` | 14 | 14 | 2 |
  | `10` | `POL / POL` | `LATIN2\` (`0x006DCA38`) | `FONT_LookupGlyphBSearch` | 13 | 13 | 3 |
  | `11` | `RUS / RUS` | `CYR\` (`0x006DCA30`) | `FONT_LookupGlyphBSearch` | 16 | 17 | 3 |
  | `12` | `ENG / HAN` | `LATIN\` (`0x006DCA50`) + `KOR\` for ID `13` | `Latin` (`0..12`), `BSearch` (`13`) | 16 | 17 | 3 |
  | `default` (≥ 13) | — | `Latin\` (`0x006DCA58`) | `FONT_LookupGlyphBSearch` | 16 | 17 | 3 |

  Then `fn:FONT_Init@0x00502C60` preloads font ID `1` (`Font16`) into `g_Fonts[1]` (`0x00841DBC`), sets `data:g_pCurrentFontEntry@0x00841D88 = &g_Fonts[1]` (`data:g_CurrentFont@0x0072DFFC` starts at `1` in `.data`), loads `DATA\GLOBAL\UI\Font\MonsterIndicators` into `data:g_pMonsterIndicatorsDc6@0x00841DA4`, zeroes the 2 048-byte popup buffer at `0x00841EC8`, and converts `"c"` and `"m"` via `fn:UNICODE_Utf8ToUtf16@0x00526320` into `data:g_wszColorEscape@0x008426E0` (`L"c"`) and `data:g_wszMonsterEscape@0x008426DC` (`L"m"`). (`0x00502C60..0x00502EC5`)
- [I] **Font cache and LRU eviction (`fn:FONT_SetFont@0x00502EF0`, `fn:FONT_UnloadAll@0x005015F0`).** Each of the 14 slots in `data:g_Fonts@0x00841DA8` is `0x14` bytes: `{+0x00 pDC6, +0x04 pTblRaw, +0x08 pTblHeader, +0x0C pTblGlyphs, +0x10 dwLastUseTick}` (`GetTickCount() >> 10`, units of 1 024 ms). On font switch, if `g_Fonts[id].pDC6 == NULL`, it loads `.dc6` via `fn:FONT_BuildDc6Path@0x005013A0` (`DATA\LOCAL\Font\<charset><name>`) and `.tbl` via `fn:FONT_LoadTbl@0x00501580` (`DATA\LOCAL\Font\<charset><name>.tbl`), storing `pTblRaw = pTblHeader = buf` and `pTblGlyphs = buf + 0x0C`. Whenever more than `600` ticks (~614.4 s) have elapsed since the previous sweep (`0x00841EC0`), it frees `pDC6` (keeping `pTblRaw` until `FONT_LoadTbl` frees & reloads it on next demand) for any non-active slot idle `> 240` ticks (~245.76 s). (`0x00501580..0x00501647`, `0x00502EF0..0x00502FF8`)
- [I] **Exhaustive `Woo!` field audit (`workspace/logs/r77p2/woo-field-audit.txt`).** Scanning the entire `Game.exe` image for references to `0x00841DA8` (4 hits), `0x00841DAC` (3 hits), `0x00841DB0` (14 hits), `0x00841DB4` (3 hits), `data:g_pCurrentFontEntry@0x00841D88` (7 hits), and `data:g_pfnFontLookup@0x00841DA0` (20 hits) proves that every single dereference lies inside `D2WinFont.cpp` (`0x005013A0..0x005031CF`) and reads only:
  - Header `+0x08` (`u16 count`, `movzx esi, WORD PTR [ecx+0x8]` at `0x005016AE`)
  - Header `+0x0A` (`u8 height`, `movzx ..., BYTE PTR [hdr+0xA]` at 13 sites: `0x00501A16`, `0x00501A4F`, `0x00501BFB`, `0x00501DB2`, `0x00501F09`, `0x00501FAB`, `0x0050214E`, `0x00502244`, `0x00502450`, `0x005024A9`, `0x005025E7`, `0x00502864`, `0x0050316E`)
  - Glyph `+0x00` (`u16 code`, `movzx edx, WORD PTR [edx+ecx*2]` at `0x005016D9`)
  - Glyph `+0x03` (`u8 width`, `movzx ..., BYTE PTR [rec+0x3]` at all 15 lookup call sites)
  - Glyph `+0x08` (`u16 frame`, `movzx ..., WORD PTR [rec+0x8]` at all 9 draw sites)
  - Unread fields: header `+0x00..+0x07` (`magic`, `version`), header `+0x0B` (`unk_0b`), glyph `+0x02`, `+0x04` (`glyph.height`), `+0x05`, `+0x06..+0x07`, `+0x0A..+0x0D`. (`0x00501580..0x005031CF`)

### 2. Companion ASCII files and `default.map` (`KAMAP`) callers

- [I] **Zero references to companion ASCII files.** Case-insensitive ASCII and UTF-16LE byte scans of `Game.exe` (`workspace/logs/r77p2/font-strings-scan.txt`, compared against `data:g_FontNames@0x006DC980` and `0x006E02EB` `default.map`) return **0** hits for `default.tbl`, `fonter.tbl`, `fonter`, `readme.txt`, `font16.txt`, `font24.txt`, `font30.txt`, `font42.txt`, and `reallythelastsucker.txt`.
- [I] **`default.map` loading quirk and callers.** `fn:UNICODE_LoadFontMap@0x00527790` allocates `data:g_pFontMapRanges@0x00882B28` (`2 * range_count` B), `data:g_pFontMapPairs@0x00882B24` (`4 * count` B), and `data:g_pFontMapTable@0x00882B2C` (`2 * count` B), and stores `data:g_FontMapPairCount@0x00882B20 = count` and `data:g_FontMapRangeCount@0x00882B22 = range_count`. At `0x00527953..0x0052795E` it copies each 4-byte pair by reading **only the low bytes** (`movzx edx, BYTE PTR [esi]` → `pair.src`, `movzx edx, BYTE PTR [esi+2]` → `pair.dst`), discarding high bytes `+1` and `+3` (harmless for ISO 8859-1 `latin/default.map`, where both high bytes are `0x00`). (`0x00527790..0x00527A1F`)
- [I] **Caller audit of `default.map` functions (`0x005276E0..0x00527DB0`).** Across all direct `CALL`/`JMP` instructions and raw 32-bit VA pointers in `Game.exe`:
  - Live: `fn:UNICODE_LoadFontMap@0x00527790` (1 caller: `0x00525AF5`), `fn:UNICODE_FreeFontMap@0x00527720` (1 caller: `0x00524FC9`), `fn:UNICODE_CharCount@0x00527D50` (7 callers in `STRTABLE`, tests `g_pFontMapTable != NULL` and calls `fn:UNICODE_IsWideByte@0x005276E0`).
  - Unreferenced (0 callers, 0 VA pointers — leftover `D2Lang` exports after the 1.14d merge): `fn:UNICODE_AnsiToUnicode@0x00527B50` (sole caller of `fn:UNICODE_MapToUnicode@0x00527A50` at `0x00527BA8`), `fn:UNICODE_UnicodeToMap@0x00527B00`, `fn:UNICODE_UnicodeToAnsi@0x00527BE0`, and `fn:UNICODE_AnsiByteLen@0x00527CA0` (the last three `bsearch` `g_pFontMapPairs[].dst` with `fn:UNICODE_CompareMapDst@0x00527AE0`). (`0x005276E0..0x00527DB0`)
- [C] **`fn:UNICODE_MapToUnicode@0x00527A50` map.** For `code < 0x20`, returns `code`; otherwise binary-searches `g_pFontMapPairs[g_pFontMapTable[mid]].src` (`0..count-1`), returning `.dst` on match or `0xFFFFFFFF` on miss (`14/14` exact over shipped `latin/default.map` in `run:2026-12-20-fonts-emu`).

### 3. Glyph lookup (`0x00501650`, `0x00501690`)

```c
// fn:FONT_LookupGlyphLatin@0x00501650 (__fastcall, CX = u16 code)
FontGlyph* FONT_LookupGlyphLatin(uint16_t code) {
    FontGlyph* glyphs = g_Fonts[g_CurrentFont].pTblGlyphs;
    if (code > 0xFF) return &glyphs[0];
    return &glyphs[code]; // stride 14 B (7 * 2)
}

// fn:FONT_LookupGlyphBSearch@0x00501690 (__fastcall, CX = u16 code)
FontGlyph* FONT_LookupGlyphBSearch(uint16_t code) {
    FontEntry* f = &g_Fonts[g_CurrentFont];
    int hi = (int)f->pTblHeader->count - 1, lo = 0, iters = 0;
    if (hi >= 0) {
        do {
            int mid = (lo + hi) / 2; // signed trunc toward 0
            uint16_t cur = f->pTblGlyphs[mid].code;
            iters++;
            if (code == cur) return &f->pTblGlyphs[mid];
            if (code < cur) hi = mid - 1; else lo = mid + 1;
        } while (iters <= 1000 && lo <= hi);
    }
    return &f->pTblGlyphs[31]; // +0x1B2 = 31 * 14
}
```

- [C] Both lookup routines match the model bit-for-bit across Latin (`16/16`) and binary-search (`22/22`, including synthetic sparse high-Unicode and `count = 0` tables), and perturbing the binary-search fallback from glyph `31` (`+0x1B2`) to glyph `0` fails on all 8 missing-glyph bsearch cases (`0x00501650`, `0x00501690`, `run:2026-12-20-fonts-emu`).

### 4. `ÿc` / `ÿm` escape parsing and `.pl2` palette colour mapping

```mermaid
flowchart LR
  U["u = *p"] -->|"u != 0x00FF"| Norm["Draw glyph u with color<br/>x += glyph.width"]
  U -->|"u == 0x00FF"| Cmp["UNICODE_Strncmp(&p[1], L'c', 1)"]
  Cmp -->|"!= 0 (p[1] != 'c' && p[1] != 0)"| Lit["Rewind 1 unit<br/>Draw glyph 0x00FF literally"]
  Cmp -->|"== 0 (p[1] == 'c' or 0)"| Rem{"i + 2 < len?"}
  Rem -->|no| Reset["color = 0; i += 2 (loop ends)"]
  Rem -->|yes| Sub["c = (int)p[2] - 0x30; i += 3<br/>if (c >= 13, signed) c = 0<br/>color = c"]
```

- [C] **Coloured-draw `ÿc` parser (`fn:FONT_DrawText@0x00501A80`, observed at `fn:GFX_DrawFont@0x004F64B0`).** Reaches `32/32` exact `(x, y, -1, 5, color)` matches in `run:2026-12-20-fonts-emu` (`0x00501AD5..0x00501C1A`):
  - Only `0x00FF` followed by lowercase `'c'` (`0x0063`, case-sensitive via `fn:UNICODE_Strncmp@0x00526540` against `data:g_wszColorEscape@0x008426E0`) changes colour; `'C'` (`0x0043`) or any other non-NUL `p[1]` rewinds and draws `0x00FF` as a normal glyph.
  - Because `fn:UNICODE_Strncmp@0x00526540` returns `0` immediately when `*s1 == 0`, both trailing `ÿ` and trailing `ÿc` at end of string enter the `i + 2 < len` check, fail it, set `color = 0`, and terminate without drawing (`2/2` cases return `RET` with no draw call).
  - When `i + 2 < len`, `color = (int)(uint16_t)p[2] - 0x30`, followed by **signed** `cmp eax, 0xD; jl` (`0x00501B40..0x00501B4C`):
    - `'0'..'<'` (`0x30..0x3C`) produce colour indices `0..12` (`13/13` cases).
    - `>= '='` (`0x3D+`, `color >= 13`) clamps to `0` (`5/5` cases).
    - `< '0'` (`'/'` → `-1`, `'-'` → `-3`, `' '` → `-16`, `'\x01'` → `-47`) passes the **negative** integer through unchanged (`4/4` cases; negative control `unsigned_color_clamp` diverges on all 4).
  - The same exact `ÿc` code appears in `fn:FONT_DrawTextEx@0x00501C30` (`0x00501CC2..0x00501D0C`) and `fn:FONT_DrawTextClippedX@0x00501FE0` (`0x00502077..0x005020C1`). `[I]`
- [I] **Mapping colour index `0..12` (and `< 0`) to `.pl2` `text_colors` / `text_shifts`.** `fn:PALETTE_BuildPl2@0x00606930` copies 39 bytes (`13 × 3` RGB triples) from `data:g_Pl2TextColorsDefault@0x007434D8` into `pl2 + 0x6B600`; `fn:PALETTE_LoadAct@0x004FB1E0` loads `pl2 + 0x6B600` (39 B) into `data:g_Pl2TextColors@0x007D563C` and `pl2 + 0x6B627` (`13 × 256 = 3 328` B) into `data:g_Pl2TextShifts@0x007D5668`; `fn:PALETTE_PushTables@0x004FB010` places the 13 `text_shifts` pointers at `D2GfxPaletteTables + 0xD0..+0x103` (immediately preceded at `+0x0C..+0xCF` by 49 pointers: `32` `light_levels`, `16` `inv_color_vars`, and `1` `selected_shift`) and `g_Pl2TextColors` at `+0x114`. In both 2D renderers (`fn:DDRAW_DrawFont@0x005120A0`, `fn:GDI_DrawFont@0x006C85A0`):
  - `color == 0`: passes `NULL` shift table (unshifted white font pixels; `text_shifts[0]` is all-zero and unused).
  - `color` in `1..12`: indexes `*(D2GfxPaletteTables + 0xD0 + color * 4)` → `text_shifts[color]`:

  | Index | Escape | `g_Pl2TextColorsDefault` RGB | Common role |
  |---:|---|---|---|
  | `0` | `ÿc0` | `#FFFFFF` | White (normal; unshifted in 2D) |
  | `1` | `ÿc1` | `#FF4D4D` | Red |
  | `2` | `ÿc2` | `#00FF00` | Bright green (set) |
  | `3` | `ÿc3` | `#6969FF` | Blue (magic) |
  | `4` | `ÿc4` | `#C7B377` | Gold (unique) |
  | `5` | `ÿc5` | `#696969` | Grey (socketed/ethereal) |
  | `6` | `ÿc6` | `#000000` | Black (`text_shifts[6]` is all-zero) |
  | `7` | `ÿc7` | `#D0C27D` | Tan / light gold |
  | `8` | `ÿc8` | `#FFA800` | Orange (crafted) |
  | `9` | `ÿc9` | `#FFFF64` | Yellow (rare) |
  | `10` | `ÿc:` | `#008000` | Dark green |
  | `11` | `ÿc;` | `#AE00FF` | Purple |
  | `12` | `ÿc<` | `#00C800` | Medium green |

  - `color < 0`: `color != 0` is true, so `*(D2GfxPaletteTables + 0xD0 + color * 4)` reads **out-of-bounds backward** into `selected_shift` (`-1` = `ÿc/`), `inv_color_vars[15..0]` (`-2..-17`), and `light_levels[31..1]` (`-18..-48`). (`0x004FB010..0x004FB0B1`, `0x00512130..0x00512160`, `0x006C8630..0x006C8660`)
- [I] **Clipped draw (`fn:FONT_DrawTextClipped@0x00501DF0`) and dead `fn:FONT_DrawTextNoColor@0x00502190`.** `FONT_DrawTextClipped` (3 callers in `UI\text.cpp` scrolling NPC speech at `0x0049D799`, `0x0049D800`, `0x0049D881`) skips 3 units on `ÿc<x>` (ignoring colour), and on `ÿm<x>` (matching `data:g_wszMonsterEscape@0x008426DC`) draws `g_pMonsterIndicatorsDc6` frame `lookup(x)->frame` and steps `y += (height * 16) / 10`; for any other `ÿ<y>` it skips 2 units without drawing `ÿ`. `FONT_DrawTextNoColor` (called only by `0x005023A0`, which has 0 callers) has a live infinite-loop bug whenever `len > 0` (`0x00502238: jmp 0x5021D4`, `0x00502267: jmp 0x5021E0` never terminate). (`0x00501DF0..0x00501FD2`, `0x00502190..0x00502272`)

### 5. Pixel-width, height, centering, and newline stepping

- [C] **Comparison of all five pixel-width functions** (all corroborated `0` mismatches in `run:2026-12-20-fonts-emu`; every glyph uses `Woo!` record `+0x03` `tbl.width`, verified by negative control `width_dc6_W` on `font16`'s `'W'` = `16` px vs `.dc6` `14` px):

  | Function | Signature | `'\n'` (`0x000A`) | `0x00FF` escape rule | Cases |
  |---|---|---|---|---:|
  | `fn:FONT_GetTextWidthN@0x00501730` | `__fastcall(str, nChars)` | skipped (`0` px) | skips 3 units **iff** `i + 3 < nChars && p[1] == 'c' && '0' <= p[2] <= '6'`; `ÿc7..ÿc<`, `ÿC`, `ÿm`, and slice-end `ÿc0` (`i + 3 == nChars`) are measured as glyphs | `19/19` |
  | `fn:FONT_GetRawWidthN@0x005017D0` | `__fastcall(str, nChars)` | skipped (`0` px) | none (measures every code unit) | `7/7` |
  | `fn:FONT_GetRawWidth@0x00501820` | `__fastcall(str)` | skipped (`0` px) | none (calls `FONT_GetRawWidthN(str, WStrLen(str))`) | `7/7` |
  | `fn:FONT_GetTextWidth@0x00501840` | `eax = str` | max over lines | skips 3 units on **any** `0x00FF`; if `UNICODE_Strnicmp(p+1, L"m", 1) == 0` (`'m'`/`'M'`), adds `lookup('m')->width`, else `0` | `17/17` |
  | `fn:FONT_GetLineWidth@0x00501910` | `eax = str` | stops & returns | same as `FONT_GetTextWidth` | `17/17` |

- [C] **Height, centering, and upward newline stepping.** `fn:FONT_GetFontHeight@0x00501A40` (`5/5`) returns `u8 header.height` (`+0x0A`). `fn:FONT_GetTextHeight@0x005019C0` (`11/11`) counts `lines = 1 + count('\n')` and returns `trunc_div(height * g_FontLineHeightNum * lines, 10)`. In `fn:FONT_DrawText@0x00501A80` (`run:2026-12-20-fonts-emu`), when `centered != 0`, each line starts at `base_x + ((box_w - FONT_GetLineWidth(line)) >> 1)` (arithmetic right shift `sar esi, 1` at `0x00501BE2`), and each `'\n'` moves `y` **upward** by `trunc_div(-(height * g_FontLineSpacingNum), 10)` (`imul 0x99999999` at `0x00501C06`). (`0x005019C0..0x00501C1A`, `run:2026-12-20-fonts-emu`)
- [I] **Tooltip / popup wrappers and auto-downsizing.** `fn:FONT_DrawTextAt@0x00502320` (203 callers) passes `box_w = FONT_GetTextWidth(s) + 8` when `centered != 0` else `0`. `fn:FONT_DrawFramedText@0x005023B0`, `fn:FONT_DrawHoverBox@0x00502480`, `fn:FONT_DrawSelectedBox@0x005025C0`, and `fn:FONT_GetTextDimensions@0x00502520` compute box bounds from `FONT_GetTextWidth` and `FONT_GetTextHeight`. `fn:FONT_DrawFramedPopup@0x00503000` (hover tooltips) loops while `FONT_GetTextHeight(buf) > screen_h - 10`, stepping active font `1 (Font16) → 0 (Font8) → 6 (Font6)` before clamping the box to the screen and restoring the previous font. (`0x00502320..0x00502670`, `0x00503000..0x005031CE`)

### 6. Word wrapping, truncation, and allowed-character bitmap

- [C] **Word-break predicate (`fn:UNICODE_IsWordBreak@0x00526D30`, `25/25` in `run:2026-12-20-fonts-emu`).** Returns `1` when `idx == 0`. For `lang ∈ {6 (JPN), 8 (SIN), 9 (CHI)}`, returns `0` if `str[idx]` is a kinsoku character (`U+2026`, `U+3001`, `U+3002`, `U+FF01`, `U+FF0C`, `U+FF0E`, `U+FF1F`, `U+FF61`, `U+FF64`) or an ASCII / fullwidth letter or digit (`0x30..0x39`, `0x41..0x5A`, `0x61..0x7A`, `0xFF10..0xFF19`, `0xFF21..0xFF3A`, `0xFF41..0xFF5A`), and `1` otherwise. For all other languages (including `0..5` Latin, `7` KOR, `10` POL, `11` RUS), returns `0` if `str[idx]` is ASCII `_isspace` (`0x09..0x0D`, `0x20`), else `1` if `str[idx - 1]` is `_isspace`, else `0`. (`0x00526D30..0x00526E6F`, `run:2026-12-20-fonts-emu`)
- [C] **Multi-line word wrapper (`fn:FONT_WrapText@0x00502970`, `10/10` observed at `0x0040B380` in `run:2026-12-20-fonts-emu`).** Given `(str, &outLines, maxWidth)`:
  1. If `FONT_GetTextWidthN(str, len) <= maxWidth`, sets `*outLines = 1` and returns a single-node list with the unmodified string (`0x0050299B..0x005029FF`).
  2. Otherwise loops with `start = 0` while `start <= len`: sets `end = len`, decrements `end` while `end > start` and `FONT_GetTextWidthN(&str[start], end - start + 1) > maxWidth`. When a fit is found, while `end > start && end != len && !UNICODE_IsWordBreak(&str[start], end - start + 1)`, decrements `end`.
  3. If `end == start` (overlong unbroken token, or `start == len`), resets `end = len` and decrements while `end > start && FONT_GetTextWidthN(&str[start], end - start + 1) > maxWidth` (hard character break, at least 1 unit).
  4. Allocates the slice `[start .. end]` via `fn:FONT_WrapAllocLine@0x005028E0` (inlined on the hard-break path), trimming at most one leading ASCII `_isspace` unit (`0x0050290A..0x00502926`, `0x00502ACE..0x00502AEF`), appends to the singly-linked list (freed by `fn:FONT_FreeWrappedLines@0x005028A0`), increments `*outLines`, and advances `start = end + 1`. Because `FONT_WrapText` uses `FONT_GetTextWidthN`, `ÿc0..ÿc6` are stripped when measuring line fits while `ÿc7..ÿc<` are **counted as visible characters** (`run:2026-12-20-fonts-emu`).
  - [I] *Boundary quirk:* because the outer loop tests `start <= len` (`0x00502B45`, `0x00502C26`), if a break lands on `end == len - 1`, the loop runs one extra iteration with `start == len` and appends an extra empty trailing line node (`0x00502A10..0x00502B47`; after the `0x0040B380` boundary, so `[I]`).
- [I] **Text-box word wrap (`fn:TEXTBOX_AddLine@0x004FC9B0` / `fn:TEXTBOX_WrapAndAddLine@0x004FCDA0`).** Separate from `FONT_WrapText`: walks forward using `FONT_GetRawWidthN` (no `ÿc` stripping), records the last literal `0x20` space, and splits when raw width `>= box_w - 2 * margin` (minus `5` spaces' width for continuation indent `param_2 == 2`), recursing on the head and tail. (`0x004FC9B0..0x004FCFB0`)
- [C] **Truncation helpers (`fn:TEXTBOX_TruncateToWidth@0x004FBEE0`, `fn:FONT_TruncateWithEllipsis@0x00503EC0`).** Both scan prefixes `1..len` using `FONT_GetRawWidthN` (no `ÿc` stripping) and stop at the **first** prefix with width **`>= maxWidth`** (`7/7` each in `run:2026-12-20-fonts-emu`; negative control `trunc_gt` fails on the exact-width boundary). `TEXTBOX_TruncateToWidth` writes a UTF-16 NUL in place at `keep`; `FONT_TruncateWithEllipsis` (called by `0x00505A1B`) narrows to low bytes (max 299), appends `"..."` (`0x006DCC48`) when truncated, widens back to UTF-16 (max 298 units), and returns `keep`. (`0x004FBEE0..0x004FBF28`, `0x00503EC0..0x00503F6D`, `run:2026-12-20-fonts-emu`)
- [C] **Allowed-character bitmap (`fn:FONT_IsValidChar@0x00502550`, `256/256` in `run:2026-12-20-fonts-emu`).** Explicitly returns `0` for `0xFF`, then tests bit `(cl & 31)` of dword `cl >> 5` in `data:g_FontValidCharBitmap@0x006DC9B8` (`0x00000000, 0xFFFFFFFF, 0xFFFFFFFF, 0x7FFFFFFF, 0x00060000, 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF`): accepts **192** byte values (`0x20..0x7E`, `0x91..0x92`, `0xA0..0xFE`) and rejects **64** (`0x00..0x1F`, `0x7F..0x90`, `0x93..0x9F`, `0xFF`). (`0x00502550..0x005025B5`, `run:2026-12-20-fonts-emu`)

## Data touched

- `data:g_FontNames@0x006DC980` (`const char*[14]`), `data:g_FontValidCharBitmap@0x006DC9B8` (`u32[8]`), `data:g_CurrentFont@0x0072DFFC` (`i32`), `data:g_FontLineSpacingNum@0x0072E000` (`i32`), `data:g_FontLineHeightNum@0x0072E004` (`i32`), `data:g_FontBaselineOffsetNum@0x0072E008` (`i32`), `data:g_UnicodeToUpper@0x00730578` (`u16[256]`), `data:g_Pl2TextColorsDefault@0x007434D8` (`u8[13][3]`), `data:g_Pl2TextColors@0x007D563C` (`u8[13][3]`), `data:g_Pl2TextShifts@0x007D5668` (`u8[13][256]`), `data:g_pCurrentFontEntry@0x00841D88`, `data:g_FontCharsetDir@0x00841D8C` (`char[20]`), `data:g_pfnFontLookup@0x00841DA0`, `data:g_pMonsterIndicatorsDc6@0x00841DA4`, `data:g_Fonts@0x00841DA8` (`FontEntry[14]`), `data:g_bKoreanChatFontOverride@0x00841EC6` (`u8`), `data:g_wszMonsterEscape@0x008426DC` (`u16[2]`), `data:g_wszColorEscape@0x008426E0` (`u16[2]`), `data:g_FontMapPairCount@0x00882B20` (`u16`), `data:g_pFontMapPairs@0x00882B24`, `data:g_pFontMapRanges@0x00882B28`, `data:g_pFontMapTable@0x00882B2C`.
- Formats: [`docs/formats/font-tbl.md`](../../formats/font-tbl.md) (`Woo!` `.tbl` and `KAMAP` `default.map`), [`docs/formats/palette.md`](../../formats/palette.md) (`pal.pl2` `text_colors` / `text_shifts`), [`docs/formats/dc6.md`](../../formats/dc6.md) (font glyph atlases).

## Dead ends

- **Three `"Woo!"` (`0x216F6F57`) immediates in `.text` (`0x00532C0D`, `0x0056937E`, `0x0056A396`).** All three belong to `.d2s` save-file quest/waypoint headers (version `6`), not font loading; `FONT_LoadTbl` never checks the `"Woo!"` signature.
- **Assuming `ÿc` works identically in width measurement and drawing.** `FONT_DrawText` parses `ÿc0..ÿc<` (and passes negative indices for `< '0'`), `FONT_GetTextWidth` / `FONT_GetLineWidth` strip any `0x00FF` + 2 units (adding `'m'` width for `ÿm`/`ÿM`), `FONT_GetTextWidthN` strips only `ÿc0..ÿc6` when `i + 3 < nChars`, and `FONT_GetRawWidth` strips nothing.
- **Assuming `default.map` translates glyphs at draw time.** `D2WinFont.cpp` never reads `default.map`; only `UNICODE_CharCount` / `UNICODE_IsWideByte` are live callers of the loaded map, while the four ANSI↔UTF-16 converters that use `pairs`/`indices` are unreferenced in `Game.exe`.

## Open questions

- `[I]` Hardware 3D backends (`0x0050B190` Direct3D, `0x006B6BF0` Glide) receive the same `color` index from `fn:GFX_DrawFont@0x004F64B0`; their internal tint lookup (likely reading `g_Pl2TextColors` RGB triples at `+0x114`) is deferred to Plan 0078 Phase 2a's renderer reading.
- `[I]` Multi-line continuation inside `fn:FONT_WrapText@0x00502970` past the first `FOG_Alloc` (`0x0040B380`) boundary — including the trailing-empty-line loop condition `start <= len` — is statically read from disassembly (`0x00502A10..0x00502C39`) and not emulated past the heap allocator boundary (ADR-0021).
