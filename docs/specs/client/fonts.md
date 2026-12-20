---
spec: client/fonts
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [data/strings]
consumed_by: [client/ui, client/tooltips, client/automap]
tags: {C: 81, I: 73, L: 3}
updated: 2026-12-20
---

# Bitmap fonts, glyph metrics, `ÿc` colour escapes and text layout

## Purpose

Diablo II renders all in-game text from 14 bitmap fonts (`IDs 0..13`), each backed by a `Woo!` glyph-metric
table (`.tbl`, [font-tbl.md](../../formats/font-tbl.md)) and a `1×256` sprite atlas (`.dc6`,
[dc6.md](../../formats/dc6.md)). Given a UTF-16LE string, an active font ID, and the language index from
[data/strings](../data/strings.md#h-language), the font subsystem resolves codepoints to glyph records,
parses `ÿc` colour and `ÿm` monster-icon escapes, computes pixel widths and heights, filters allowed input
bytes, wraps or truncates multi-line text, auto-downsizes tall hover tooltips, and emits positioned
`(frame, x, y, color)` calls into `fn:GFX_DrawFont@0x004F64B0`.

No RNG draw occurs anywhere in this subsystem. `FONT_Init` runs once at client startup; `FONT_SetFont`
lazy-loads fonts on demand; measurement, wrapping and draw routines run on every UI label, chat line,
scrolling NPC speech box and item/skill tooltip.

## Entry points

| When | Function | Tag |
|---|---|---|
| Client startup (select charset, preload `Font16`) | `fn:FONT_Init@0x00502C60` | [I] (`0x00502C60`) |
| Switch active font, lazy-load `.dc6`/`.tbl`, LRU sweep | `fn:FONT_SetFont@0x00502EF0` | [I] (`0x00502EF0`) |
| Shutdown (free all 14 fonts + `MonsterIndicators`) | `fn:FONT_UnloadAll@0x005015F0` | [I] (`0x005015F0`) |
| Direct Latin glyph lookup (`0..0xFF`, fallback glyph `0`) | `fn:FONT_LookupGlyphLatin@0x00501650` | [C] (`0x00501650`, `run:2026-12-20-fonts-emu`) |
| Non-Latin binary-search glyph lookup (fallback glyph `31`) | `fn:FONT_LookupGlyphBSearch@0x00501690` | [C] (`0x00501690`, `run:2026-12-20-fonts-emu`) |
| Prefix width (`nChars`, strips `ÿc0..ÿc6` iff `i + 3 < nChars`) | `fn:FONT_GetTextWidthN@0x00501730` | [C] (`0x00501730`, `run:2026-12-20-fonts-emu`) |
| Prefix width (`nChars`, no escape stripping) | `fn:FONT_GetRawWidthN@0x005017D0` | [C] (`0x005017D0`, `run:2026-12-20-fonts-emu`) |
| Full-string raw width (no escape stripping) | `fn:FONT_GetRawWidth@0x00501820` | [C] (`0x00501820`, `run:2026-12-20-fonts-emu`) |
| Multi-line max width (`0x00FF` skips 3, `ÿm`/`ÿM` adds `'m'`) | `fn:FONT_GetTextWidth@0x00501840` | [C] (`0x00501840`, `run:2026-12-20-fonts-emu`) |
| Single-line width up to `'\n'` (same `0x00FF`/`ÿm` rule) | `fn:FONT_GetLineWidth@0x00501910` | [C] (`0x00501910`, `run:2026-12-20-fonts-emu`) |
| Multi-line pixel height | `fn:FONT_GetTextHeight@0x005019C0` | [C] (`0x005019C0`, `run:2026-12-20-fonts-emu`) |
| Active font header height (`u8` `+0x0A`) | `fn:FONT_GetFontHeight@0x00501A40` | [C] (`0x00501A40`, `run:2026-12-20-fonts-emu`) |
| Combined width and height query | `fn:FONT_GetTextDimensions@0x00502520` | [I] (`0x00502520`) |
| Allowed-character byte predicate (`0x00..0xFF`) | `fn:FONT_IsValidChar@0x00502550` | [C] (`0x00502550`, `run:2026-12-20-fonts-emu`) |
| Core coloured UTF-16 draw (to `GFX_DrawFont` boundary) | `fn:FONT_DrawText@0x00501A80` | [C] (`0x00501A80`, `run:2026-12-20-fonts-emu`) |
| Coloured draw with caller draw mode and fixed `-16 / 10` step | `fn:FONT_DrawTextEx@0x00501C30` | [I] (`0x00501C30`) |
| Vertically clipped draw (NPC speech, draws `ÿm` icons) | `fn:FONT_DrawTextClipped@0x00501DF0` | [I] (`0x00501DF0`) |
| Horizontally clipped draw (text-box marquee) | `fn:FONT_DrawTextClippedX@0x00501FE0` | [I] (`0x00501FE0`) |
| Public draw entry (`box_w = GetTextWidth + 8` if centered) | `fn:FONT_DrawTextAt@0x00502320` | [I] (`0x00502320`) |
| Framed / hover / selected text boxes | `fn:FONT_DrawFramedText@0x005023B0`, `fn:FONT_DrawHoverBox@0x00502480`, `fn:FONT_DrawSelectedBox@0x005025C0` | [I] (`0x005023B0`, `0x00502480`, `0x005025C0`) |
| Hover tooltip popup with `Font16 → Font8 → Font6` auto-downsize | `fn:FONT_DrawFramedPopup@0x00503000` | [I] (`0x00503000`) |
| Word-break predicate (Latin `_isspace` + CJK kinsoku) | `fn:UNICODE_IsWordBreak@0x00526D30` | [C] (`0x00526D30`, `run:2026-12-20-fonts-emu`) |
| Greedy backward-scan multi-line word wrapper | `fn:FONT_WrapText@0x00502970` | [C] first line (`0x00502970`, `run:2026-12-20-fonts-emu`), [I] continuation (`0x00502A10..0x00502C39`) |
| Text-box space-only word wrapper | `fn:TEXTBOX_AddLine@0x004FC9B0`, `fn:TEXTBOX_WrapAndAddLine@0x004FCDA0` | [I] (`0x004FC9B0`, `0x004FCDA0`) |
| In-place width truncation (`>= maxWidth`) | `fn:TEXTBOX_TruncateToWidth@0x004FBEE0` | [C] (`0x004FBEE0`, `run:2026-12-20-fonts-emu`) |
| Width truncation with `"..."` ellipsis (`>= maxWidth`) | `fn:FONT_TruncateWithEllipsis@0x00503EC0` | [C] (`0x00503EC0`, `run:2026-12-20-fonts-emu`) |
| Load `default.map` (`KAMAP`) | `fn:UNICODE_LoadFontMap@0x00527790` | [I] (`0x00527790`) |
| Binary search `default.map` `pairs` by `src` (unreferenced) | `fn:UNICODE_MapToUnicode@0x00527A50` | [C] (`0x00527A50`, `run:2026-12-20-fonts-emu`) |

## Inputs

### Formats and tables

| Anchor | Used for |
|---|---|
| `fmt:font-tbl` (`Woo!` header `+0x08 u16 count`, `+0x0A u8 height`) | Glyph count for binary search (`FONT_LookupGlyphBSearch`) and font line height |
| `fmt:font-tbl` (`Woo!` glyph record `+0x00 u16 code`, `+0x03 u8 width`, `+0x08 u16 frame`) | Binary-search key, horizontal advance in pixels, and `.dc6` frame index |
| `fmt:font-tbl` (`KAMAP` `default.map`: `ranges`, `pairs`, `indices`) | Wide-byte classification (`UNICODE_IsWideByte`) and unreferenced ANSI↔UTF-16 converters |
| `fmt:dc6` (`data/local/font/latin/*.dc6`, `DATA\GLOBAL\UI\Font\MonsterIndicators`) | `1×256` glyph pixel atlases; monster-icon frames for `ÿm` in `FONT_DrawTextClipped` |
| `fmt:palette` (`pal.pl2 + 0x6B600` `text_colors` 39 B, `+ 0x6B627` `text_shifts` 3 328 B) | 13 RGB text colours and 13 × 256-byte 2D palette-shift tables for `ÿc0..ÿc<` |
| `fn:LNG_GetLanguageIndex@0x00525150` ([data/strings § H](../data/strings.md#h-language)) | Language index (`0..12`+) selecting charset directory, lookup routine, line ratios and word-break rules |

### Runtime state

| State | Type | Source |
|---|---|---|
| `data:g_Fonts@0x00841DA8` | `FontEntry[14]` (`20` B each) | `{+0x00 pDC6, +0x04 pTblRaw, +0x08 pTblHeader, +0x0C pTblGlyphs, +0x10 dwLastUseTick}` (`0x00501580`, `0x00502EF0`) |
| `data:g_CurrentFont@0x0072DFFC` | `i32` | Active font ID `0..13`; initialized to `1` (`Font16`) in `.data` (`0x00502C60`, `0x00502EF0`) |
| `data:g_pCurrentFontEntry@0x00841D88` | `FontEntry*` | Pointer to `&g_Fonts[g_CurrentFont]` (`0x00502C60`, `0x00502EF0`) |
| `data:g_FontCharsetDir@0x00841D8C` | `char[20]` | Charset subdirectory (`Latin\`, `JPN\`, `KOR\`, `CHI\`, `LATIN2\`, `CYR\`, `LATIN\`) set by `FONT_Init` (`0x00502C60`) |
| `data:g_bKoreanChatFontOverride@0x00841EC6` | `u8` | `1` iff language index is `12`; routes font ID `13` (`FontInGameChat`) to `KOR\` and `FONT_LookupGlyphBSearch` (`0x005013A0`, `0x00502C60`) |
| `data:g_pfnFontLookup@0x00841DA0` | `FontGlyph* (*)(u16)` | Active glyph lookup pointer (`FONT_LookupGlyphLatin` or `FONT_LookupGlyphBSearch`) (`0x00502C60`) |
| `data:g_FontLineSpacingNum@0x0072E000` | `i32` | Numerator of `/10` newline vertical step in `FONT_DrawText` (default `16`) (`0x00502C60`) |
| `data:g_FontLineHeightNum@0x0072E004` | `i32` | Numerator of `/10` line height in `FONT_GetTextHeight` (default `17`, set to `16` for Latin) (`0x00502C60`) |
| `data:g_FontBaselineOffsetNum@0x0072E008` | `i32` | Numerator of `/10` baseline offset (default `3`) (`0x00502C60`) |
| `data:g_wszColorEscape@0x008426E0`, `data:g_wszMonsterEscape@0x008426DC` | `u16[2]` each | UTF-16 `L"c"` and `L"m"` built in `FONT_Init` via `fn:UNICODE_Utf8ToUtf16@0x00526320` (`0x00502C60`) |
| `data:g_pMonsterIndicatorsDc6@0x00841DA4` | `DC6*` | `DATA\GLOBAL\UI\Font\MonsterIndicators` loaded by `FONT_Init` (`0x00502C60`) |
| `data:g_Pl2TextColors@0x007D563C`, `data:g_Pl2TextShifts@0x007D5668` | `u8[13][3]`, `u8[13][256]` | Loaded from active act's `.pl2` by `fn:PALETTE_LoadAct@0x004FB1E0`; pushed into `D2GfxPaletteTables + 0xD0` (`text_shifts` ptrs) and `+0x114` (`text_colors`) by `fn:PALETTE_PushTables@0x004FB010` |
| `data:g_FontMapPairCount@0x00882B20`, `data:g_FontMapRangeCount@0x00882B22`, `data:g_pFontMapPairs@0x00882B24`, `data:g_pFontMapRanges@0x00882B28`, `data:g_pFontMapTable@0x00882B2C` | `u16`, `u8`, arrays | Populated from `data\local\font\<charset>\default.map` by `fn:UNICODE_LoadFontMap@0x00527790` |

### Constants

#### Stock font registry (`data:g_FontNames@0x006DC980`)

Basenames `[I]` (`0x006DC980..0x006DC9B7`); shipped Latin `Woo!` `height` (`+0x0A`) `[C]` (`tools/font_tbl.py survey`).

| Font ID | Basename | Latin `Woo!` `height` (`+0x0A`) | Tag |
|---:|---|---:|---|
| `0` | `Font8` | `14` | [I] ID/name (`0x006DC978`), [C] height (`fmt:font-tbl`) |
| `1` | `Font16` | `10` | [I] ID/name (`0x006DC970`), [C] height (`fmt:font-tbl`) |
| `2` | `Font30` | `19` | [I] ID/name (`0x006DC968`), [C] height (`fmt:font-tbl`) |
| `3` | `Font42` | `27` | [I] ID/name (`0x006DC960`), [C] height (`fmt:font-tbl`) |
| `4` | `FontFormal10` | `15` | [I] ID/name (`0x006DC950`), [C] height (`fmt:font-tbl`) |
| `5` | `FontFormal12` | `20` | [I] ID/name (`0x006DC940`), [C] height (`fmt:font-tbl`) |
| `6` | `Font6` | `7` | [I] ID/name (`0x006DC938`), [C] height (`fmt:font-tbl`) |
| `7` | `Font24` | `15` | [I] ID/name (`0x006DC930`), [C] height (`fmt:font-tbl`) |
| `8` | `FontFormal11` | `16` | [I] ID/name (`0x006DC920`), [C] height (`fmt:font-tbl`) |
| `9` | `FontExocet10` | `10` | [I] ID/name (`0x006DC910`), [C] height (`fmt:font-tbl`) |
| `10` | `FontRidiculous` | `7` | [I] ID/name (`0x006DC900`), [C] height (`fmt:font-tbl`) |
| `11` | `FontExocet8` | `13` | [I] ID/name (`0x006DC8F4`), [C] height (`fmt:font-tbl`) |
| `12` | `ReallyTheLastSucker` | `7` | [I] ID/name (`0x006DC8E0`), [C] height (`fmt:font-tbl`) |
| `13` | `FontInGameChat` | `15` | [I] ID/name (`0x006DC8D0`), [C] height (`fmt:font-tbl`) |

#### Language-to-charset and vertical-ratio table (`fn:FONT_Init@0x00502C60`)

| `LNG_GetLanguageIndex` | `g_FontCharsetDir` | Lookup routine | `LineSpacingNum` | `LineHeightNum` | `BaselineOffsetNum` | Tag |
|---|---|---|---:|---:|---:|---|
| `0..5` (`ENG..ITA`) | `Latin\` | `FONT_LookupGlyphLatin` | `16` | `16` | `3` | [I] (`0x00502C60..0x00502EC5`) |
| `6` (`JPN`) | `JPN\` | `FONT_LookupGlyphBSearch` | `14` | `15` | `5` | [I] (`0x00502C60..0x00502EC5`) |
| `7` (`KOR`) | `KOR\` | `FONT_LookupGlyphBSearch` | `16` | `17` | `5` | [I] (`0x00502C60..0x00502EC5`) |
| `8, 9` (`SIN, CHI`) | `CHI\` | `FONT_LookupGlyphBSearch` | `14` | `14` | `2` | [I] (`0x00502C60..0x00502EC5`) |
| `10` (`POL`) | `LATIN2\` | `FONT_LookupGlyphBSearch` | `13` | `13` | `3` | [I] (`0x00502C60..0x00502EC5`) |
| `11` (`RUS`) | `CYR\` | `FONT_LookupGlyphBSearch` | `16` | `17` | `3` | [I] (`0x00502C60..0x00502EC5`) |
| `12` (`ENG/HAN`) | `LATIN\` (`KOR\` for ID `13`) | `Latin` (`0..12`), `BSearch` (`13`) | `16` | `17` | `3` | [I] (`0x00502C60..0x00502EC5`) |
| `default` (`≥ 13`) | `Latin\` | `FONT_LookupGlyphBSearch` | `16` | `17` | `3` | [I] (`0x00502C60..0x00502EC5`) |

#### Stock `.pl2` text colour defaults (`data:g_Pl2TextColorsDefault@0x007434D8`)

| Index | Escape | RGB | Common role | Tag |
|---:|---|---|---|---|
| `0` | `ÿc0` | `#FFFFFF` | White (normal; unshifted in 2D) | [I] (`0x007434D8`, `fn:PALETTE_BuildPl2@0x00606930`) |
| `1` | `ÿc1` | `#FF4D4D` | Red | [I] (`0x007434D8`, `fn:PALETTE_BuildPl2@0x00606930`) |
| `2` | `ÿc2` | `#00FF00` | Bright green (set) | [I] (`0x007434D8`, `fn:PALETTE_BuildPl2@0x00606930`) |
| `3` | `ÿc3` | `#6969FF` | Blue (magic) | [I] (`0x007434D8`, `fn:PALETTE_BuildPl2@0x00606930`) |
| `4` | `ÿc4` | `#C7B377` | Gold (unique) | [I] (`0x007434D8`, `fn:PALETTE_BuildPl2@0x00606930`) |
| `5` | `ÿc5` | `#696969` | Grey (socketed/ethereal) | [I] (`0x007434D8`, `fn:PALETTE_BuildPl2@0x00606930`) |
| `6` | `ÿc6` | `#000000` | Black (`text_shifts[6]` is all-zero) | [I] (`0x007434D8`, `fn:PALETTE_BuildPl2@0x00606930`) |
| `7` | `ÿc7` | `#D0C27D` | Tan / light gold | [I] (`0x007434D8`, `fn:PALETTE_BuildPl2@0x00606930`) |
| `8` | `ÿc8` | `#FFA800` | Orange (crafted) | [I] (`0x007434D8`, `fn:PALETTE_BuildPl2@0x00606930`) |
| `9` | `ÿc9` | `#FFFF64` | Yellow (rare) | [I] (`0x007434D8`, `fn:PALETTE_BuildPl2@0x00606930`) |
| `10` | `ÿc:` | `#008000` | Dark green | [I] (`0x007434D8`, `fn:PALETTE_BuildPl2@0x00606930`) |
| `11` | `ÿc;` | `#AE00FF` | Purple | [I] (`0x007434D8`, `fn:PALETTE_BuildPl2@0x00606930`) |
| `12` | `ÿc<` | `#00C800` | Medium green | [I] (`0x007434D8`, `fn:PALETTE_BuildPl2@0x00606930`) |

#### Other constants

| Name | Value | Anchor | Tag |
|---|---|---|---|
| `g_FontValidCharBitmap` | `u32[8]` = `{0x00000000, 0xFFFFFFFF, 0xFFFFFFFF, 0x7FFFFFFF, 0x00060000, 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF}` | `data:g_FontValidCharBitmap@0x006DC9B8`, `run:2026-12-20-fonts-emu` | [C] |
| CJK kinsoku forbidden-start set | `{U+2026, U+3001, U+3002, U+FF01, U+FF0C, U+FF0E, U+FF1F, U+FF61, U+FF64}` | `fn:UNICODE_IsWordBreak@0x00526D30`, `run:2026-12-20-fonts-emu` | [C] |
| `FONT_LookupGlyphBSearch` iteration cap | `1 001` iterations (`iters <= 1000` after increment) | `fn:FONT_LookupGlyphBSearch@0x00501690`, `run:2026-12-20-fonts-emu` | [C] |
| LRU sweep interval / idle eviction | `> 600` ticks (~614.4 s) / `> 240` ticks (~245.76 s), tick = `GetTickCount() >> 10` | `fn:FONT_SetFont@0x00502EF0` | [I] |

## Algorithm

### A. Font registry, language dispatch and lazy loading

```mermaid
flowchart TD
  Init["FONT_Init (0x00502C60)"] --> Lang["LNG_GetLanguageIndex (0x00525150)"]
  Lang -->|"0..5 (ENG..ITA)"| Lat["g_FontCharsetDir = Latin\\<br/>lookup = FONT_LookupGlyphLatin"]
  Lang -->|"6..11, default"| NonLat["charset dir per switch<br/>lookup = FONT_LookupGlyphBSearch"]
  Lang -->|"12 (ENG/HAN)"| KorChat["g_FontCharsetDir = LATIN\\, override = 1<br/>ID 13 uses KOR\\ + BSearch; 0..12 use Latin"]
  Set["FONT_SetFont (0x00502EF0)"] --> Lazy{"g_Fonts[id].pDC6 == NULL?"}
  Lazy -->|yes| Load["BuildDc6Path + LoadDC6<br/>FONT_LoadTbl (FILE_LoadWhole)<br/>pTblHeader = raw, pTblGlyphs = raw + 0x0C"]
  Lazy -->|no| Tick["Update dwLastUseTick"]
  Load --> Lru{"elapsed > 600 ticks?"}
  Tick --> Lru
  Lru -->|yes| Evict["Free pDC6 on non-active slots<br/>idle > 240 ticks"]
  Lru -->|no| Done["Return previous font ID"]
  Evict --> Done
```

```
A1. FONT_Init():                                                              [I] (fn:FONT_Init@0x00502C60, 0x00502C60..0x00502EC5)
  1. lang: u32 ← LNG_GetLanguageIndex()
  2. Set g_FontCharsetDir, g_bKoreanChatFontOverride, g_pfnFontLookup,
     g_FontLineSpacingNum, g_FontLineHeightNum, g_FontBaselineOffsetNum
     from the Language-to-charset table above.
  3. Preload font ID 1 (Font16) into g_Fonts[1] via BuildDc6Path + LoadDC6
     and FONT_LoadTbl; set g_CurrentFont ← 1, g_pCurrentFontEntry ← &g_Fonts[1].
  4. Load "DATA\GLOBAL\UI\Font\MonsterIndicators" into g_pMonsterIndicatorsDc6.
  5. Zero the 2 048-byte popup text buffer (0x00841EC8).
  6. Convert "c" → g_wszColorEscape (L"c") and "m" → g_wszMonsterEscape (L"m")
     via UNICODE_Utf8ToUtf16.

A2. FONT_SetFont(id: i32) → i32:                                              [I] (fn:FONT_SetFont@0x00502EF0, 0x00502EF0..0x00502FF8)
  1. prev: i32 ← g_CurrentFont
  2. now: u32 ← GetTickCount() >> 10                                          ; 1 024 ms ticks
  3. If g_Fonts[id].pDC6 = NULL:
     3a. pathDc6 ← FONT_BuildDc6Path(id)                                      ; "DATA\LOCAL\Font\" + charset + g_FontNames[id]
                                                                              ; (or "KOR\FontInGameChat" if override=1 and id=13)
     3b. g_Fonts[id].pDC6 ← LoadDC6(pathDc6)
     3c. FONT_LoadTbl(id):                                                    ; fn:FONT_LoadTbl@0x00501580
         free existing g_Fonts[id].pTblRaw if non-NULL
         raw ← FILE_LoadWhole(FONT_BuildTblPath(id))                          ; "...<FontName>.tbl"; no magic/version check
         g_Fonts[id].pTblRaw ← raw
         g_Fonts[id].pTblHeader ← raw
         g_Fonts[id].pTblGlyphs ← raw + 0x0C
  4. g_Fonts[id].dwLastUseTick ← now
  5. g_CurrentFont ← id; g_pCurrentFontEntry ← &g_Fonts[id]
  6. If g_bKoreanChatFontOverride ≠ 0:
     g_pfnFontLookup ← (id = 13) ? FONT_LookupGlyphBSearch : FONT_LookupGlyphLatin
  7. If now − g_LastSweepTick > 600:                                          ; 0x00841EC0
     g_LastSweepTick ← now
     for s in 0 ..< 14:
       if s ≠ id and g_Fonts[s].pDC6 ≠ NULL and (now − g_Fonts[s].dwLastUseTick > 240):
         FreeDC6(g_Fonts[s].pDC6); g_Fonts[s].pDC6 ← NULL                     ; pTblRaw stays until next FONT_LoadTbl
  8. return prev
```

- A3. **Only five `Woo!` fields are read by `Game.exe`; all eight companion ASCII files are unreferenced.**
  Across every image xref to `data:g_Fonts@0x00841DA8`, `0x00841DAC`, `0x00841DB0`, `0x00841DB4`,
  `data:g_pCurrentFontEntry@0x00841D88` and `data:g_pfnFontLookup@0x00841DA0`, `Game.exe` reads only header
  `+0x08` (`u16 count`, `0x005016AE`), header `+0x0A` (`u8 height`, 13 sites in `0x00501A16..0x0050316E`),
  glyph `+0x00` (`u16 code`, `0x005016D9`), glyph `+0x03` (`u8 width`, all 15 lookup call sites) and glyph
  `+0x08` (`u16 frame`, all 9 draw sites). Header `+0x00..+0x07` (`"Woo!"`, `version`), header `+0x0B`
  (`unk_0b`) and glyph `+0x02`, `+0x04` (`glyph.height`), `+0x05`, `+0x06..+0x07`, `+0x0A..+0x0D` are never
  read. Case-insensitive ASCII and UTF-16LE scans of `Game.exe` find zero references to `default.tbl`,
  `fonter.tbl`, `readme.txt` or any of the five `<font>.txt` width lists. [I] (`fn:FONT_LoadTbl@0x00501580`,
  `0x00501580..0x005031CF`, [client/0001 § 1](../../findings/client/0001-fonts-and-text-layout.md#1-font-registry-language-to-charset-dispatch-and-woo-tbl-loader))

### B. Glyph lookup and missing-glyph fallback

```
B1. FONT_LookupGlyphLatin(code: u16) → FontGlyph*:                            [C] (fn:FONT_LookupGlyphLatin@0x00501650, run:2026-12-20-fonts-emu)
  1. glyphs ← g_Fonts[g_CurrentFont].pTblGlyphs                               ; 14-byte record stride
  2. if code > 0x00FF: return &glyphs[0]                                      ; fallback glyph 0 (+0x00)
  3. return &glyphs[code]

B2. FONT_LookupGlyphBSearch(code: u16) → FontGlyph*:                          [C] (fn:FONT_LookupGlyphBSearch@0x00501690, run:2026-12-20-fonts-emu)
  1. f ← &g_Fonts[g_CurrentFont]
  2. lo: i32 ← 0; hi: i32 ← (i32) f.pTblHeader.count − 1; iters: i32 ← 0
  3. if hi ≥ 0:
     do:
       mid: i32 ← (lo + hi) ÷ 2                                               ; signed truncation toward 0
       cur: u16 ← f.pTblGlyphs[mid].code                                      ; +0x00
       iters ← iters + 1
       if code = cur: return &f.pTblGlyphs[mid]
       if code < cur: hi ← mid − 1
       else: lo ← mid + 1
     while iters ≤ 1000 and lo ≤ hi
  4. return &f.pTblGlyphs[31]                                                 ; fallback glyph 31 (+0x1B2)
```

- B3. **Bit-exact lookup verification.** `run:2026-12-20-fonts-emu` matches `B1` (`16/16` cases) and `B2`
  (`22/22` cases, including sparse high-Unicode tables and `count = 0`) with `0` mismatches; perturbing `B2`'s
  fallback from glyph `31` (`+0x1B2`) to glyph `0` fails on all 8 missing-glyph binary-search cases. [C]
  (`fn:FONT_LookupGlyphLatin@0x00501650`, `fn:FONT_LookupGlyphBSearch@0x00501690`, `run:2026-12-20-fonts-emu`)
- B4. **`tbl.width` always wins over `.dc6` frame width.** Every width and draw routine reads `Woo!` glyph
  `+0x03` (`tbl.width`). Across the 14 shipped Latin fonts, 6 glyphs have `tbl.width > dc6.width` (`'W'` in
  `font16`, `font24`, `font30`, `font42`, `fontexocet10`; `'w'` in `fontridiculous`), and 5 glyphs in
  `fontexocet8` (`0xAA`, `0xAC`, `0xB1`, `0xBA`, `0xF7`) have `tbl.width = 0`; the emulator negative control
  `width_dc6_W` confirms `font16` `'W'` advances by `16` px (`tbl.width`), not `14` px (`dc6.width`). [C]
  (`fmt:font-tbl`, `fn:FONT_GetTextWidthN@0x00501730`, `run:2026-12-20-fonts-emu`)

### C. `ÿc` / `ÿm` escape parsing and `.pl2` colour mapping

```mermaid
flowchart LR
  U["u = str[i]"] -->|"u != 0x00FF"| Norm["Draw glyph u with color<br/>x += glyph.width; i += 1"]
  U -->|"u == 0x00FF"| Cmp["UNICODE_Strncmp(str+i+1, L#quot;c#quot;, 1)"]
  Cmp -->|"!= 0 (next != 'c' and next != 0)"| Lit["Draw glyph 0x00FF literally<br/>x += glyph.width; i += 1"]
  Cmp -->|"== 0 (next == 'c' or 0)"| Rem{"i + 2 #lt; len?"}
  Rem -->|no| Reset["color = 0; i += 2 (loop ends)"]
  Rem -->|yes| Sub["c = (i32)str[i+2] - 0x30; i += 3<br/>if (c >= 13, signed) c = 0<br/>color = c"]
```

Four distinct `0x00FF` (`'ÿ'`) parsers exist across `D2WinFont.cpp`; a reimplementation must not share one
escape stripper across drawing, full-string measurement, prefix measurement and raw measurement:

| Path | Functions | `0x00FF` rule | Tag |
|---|---|---|---|
| Coloured draw | `FONT_DrawText` (`[C]`), `FONT_DrawTextEx` (`[I]`), `FONT_DrawTextClippedX` (`[I]`) | Case-sensitive `ÿc<d>`: `c = (i32)d − 0x30`, **signed** `if c ≥ 13: c ← 0` (negative `c < 0` passes through); trailing `ÿ`/`ÿc` sets `color ← 0` and stops; other `ÿ<x>` draws `0x00FF` literally | [C] (`fn:FONT_DrawText@0x00501A80`, `run:2026-12-20-fonts-emu`), [I] (`0x00501C30`, `0x00501FE0`) |
| Full / line width | `FONT_GetTextWidth`, `FONT_GetLineWidth` | Any `0x00FF` skips `3` units unconditionally; if `p[1]` is `'m'` or `'M'` (case-insensitive via `UNICODE_Strnicmp`), adds `lookup('m').width`, else `0` | [C] (`fn:FONT_GetTextWidth@0x00501840`, `fn:FONT_GetLineWidth@0x00501910`, `run:2026-12-20-fonts-emu`) |
| Prefix width (wrap) | `FONT_GetTextWidthN` | Skips `3` units **iff** `i + 3 < nChars` and `p[1] = 'c'` and `'0' ≤ p[2] ≤ '6'`; `ÿc7..ÿc<`, `ÿC`, `ÿm`, and slice-end escapes are measured as visible glyphs | [C] (`fn:FONT_GetTextWidthN@0x00501730`, `run:2026-12-20-fonts-emu`) |
| Raw width | `FONT_GetRawWidthN`, `FONT_GetRawWidth` | No escape stripping; skips `'\n'` only | [C] (`fn:FONT_GetRawWidthN@0x005017D0`, `fn:FONT_GetRawWidth@0x00501820`, `run:2026-12-20-fonts-emu`) |
| Clipped speech draw | `FONT_DrawTextClipped` | Skips `3` units on `ÿc<x>` (ignores colour); draws `MonsterIndicators` frame `lookup(x).frame` and steps `y += (height × 16) ÷ 10` on `ÿm<x>`; skips `2` units on any other `ÿ<y>` | [I] (`fn:FONT_DrawTextClipped@0x00501DF0`, `0x00501DF0..0x00501FD2`) |

```
C1. FONT_DrawText(str: u16*, x: i32, y: i32, box_w: i32, color: i32, centered: i32):
                                                                              [C] (fn:FONT_DrawText@0x00501A80, 0x00501AD5..0x00501C1A, run:2026-12-20-fonts-emu)
  1. len: i32 ← WStrLen(str); base_x: i32 ← x
  2. if centered ≠ 0:
       lw: i32 ← FONT_GetLineWidth(str)
       x ← base_x + ((box_w − lw) >> 1)                                       ; arithmetic shift (sar 1, 0x00501BE2)
  3. i: i32 ← 0
  4. while i < len:
       u: u16 ← str[i]
       if u = 0x00FF:
         ; UNICODE_Strncmp(&str[i+1], L"c", 1) returns 0 iff str[i+1] = 'c' or str[i+1] = 0
         if str[i + 1] = 0x0063 or str[i + 1] = 0x0000:
           if i + 2 < len:
             c: i32 ← (i32) str[i + 2] − 0x30
             if c ≥ 13: c ← 0                                                 ; signed cmp eax, 0xD; jl (0x00501B40)
             color ← c                                                        ; negative c (< 0) passes through
             i ← i + 3
           else:
             color ← 0
             i ← i + 2                                                        ; loop terminates without drawing
           continue
         g ← g_pfnFontLookup(0x00FF)
         GFX_DrawFont(g_pCurrentFontEntry.pDC6, g.frame, x, y, -1, 5, color)
         x ← x + (i32) g.width
         i ← i + 1
       else if u = 0x000A:                                                    ; '\n'
         i ← i + 1
         if centered ≠ 0:
           lw ← FONT_GetLineWidth(&str[i])
           x ← base_x + ((box_w − lw) >> 1)
         else:
           x ← base_x
         y ← y + (-( (i32) g_pCurrentFontEntry.pTblHeader.height × g_FontLineSpacingNum ) ÷ 10)
       else:
         g ← g_pfnFontLookup(u)
         GFX_DrawFont(g_pCurrentFontEntry.pDC6, g.frame, x, y, -1, 5, color)
         x ← x + (i32) g.width
         i ← i + 1
```

- C2. **2D renderer `.pl2` `text_shifts` indexing and negative-index out-of-bounds read.** `fn:PALETTE_LoadAct@0x004FB1E0`
  copies `pl2 + 0x6B600` (39 B) into `data:g_Pl2TextColors@0x007D563C` and `pl2 + 0x6B627` (`13 × 256` B) into
  `data:g_Pl2TextShifts@0x007D5668`; `fn:PALETTE_PushTables@0x004FB010` places the 13 `text_shifts` pointers at
  `D2GfxPaletteTables + 0xD0..+0x103`, immediately preceded at `+0x0C..+0xCF` by `32` `light_levels`, `16`
  `inv_color_vars` and `1` `selected_shift` pointer. In both 2D renderers (`fn:DDRAW_DrawFont@0x005120A0`,
  `fn:GDI_DrawFont@0x006C85A0`), `color = 0` passes a `NULL` shift table (unshifted white pixels); any `color ≠ 0`
  indexes `*(D2GfxPaletteTables + 0xD0 + color × 4)`, so `1..12` select `text_shifts[1..12]` while negative
  `color` values from `C1` read backward into `selected_shift` (`-1`, `ÿc/`), `inv_color_vars[15..0]`
  (`-2..-17`) and `light_levels[31..1]` (`-18..-48`). [I] (`fn:PALETTE_PushTables@0x004FB010`,
  `fn:PALETTE_LoadAct@0x004FB1E0`, `fn:DDRAW_DrawFont@0x005120A0`, `0x00512130..0x00512160`,
  `fn:GDI_DrawFont@0x006C85A0`, `0x006C8630..0x006C8660`)
- C3. **Draw variants and dead code.** `fn:FONT_DrawTextEx@0x00501C30` shares `C1`'s exact `ÿc` parser
  (`0x00501CC2..0x00501D0C`) but takes a caller-supplied draw mode (`param_4` instead of `5`) and steps `y` on
  `'\n'` by `-(height × 16) ÷ 10` (ignoring `g_FontLineSpacingNum`). `fn:FONT_DrawTextClippedX@0x00501FE0`
  shares `C1`'s `ÿc` parser (`0x00502077..0x005020C1`) with horizontal clipping. `fn:FONT_DrawTextNoColor@0x00502190`
  (called only by unreferenced `0x005023A0`) skips 3 units on `0x00FF` but contains an unconditional backward
  jump (`0x00502238`, `0x00502267`) that never terminates whenever `len > 0`. [I]
  (`fn:FONT_DrawTextEx@0x00501C30`, `fn:FONT_DrawTextClippedX@0x00501FE0`, `fn:FONT_DrawTextNoColor@0x00502190`)

### D. Pixel-width and height measurement

```
D1. FONT_GetTextWidthN(str: u16*, nChars: i32) → i32:                         [C] (fn:FONT_GetTextWidthN@0x00501730, run:2026-12-20-fonts-emu)
  1. w: i32 ← 0; i: i32 ← 0
  2. while i < nChars and str[i] ≠ 0:
       u: u16 ← str[i]
       if u = 0x000A: i ← i + 1; continue
       if i + 3 < nChars and u = 0x00FF and str[i + 1] = 0x0063
          and str[i + 2] ≥ 0x0030 and str[i + 2] < 0x0037:                    ; '0'..'6' only; strict i + 3 < nChars
         i ← i + 3; continue
       w ← w + (i32) g_pfnFontLookup(u).width
       i ← i + 1
  3. return w

D2. FONT_GetRawWidthN(str: u16*, nChars: i32) → i32:                          [C] (fn:FONT_GetRawWidthN@0x005017D0, run:2026-12-20-fonts-emu)
  1. w: i32 ← 0; i: i32 ← 0
  2. while i < nChars and str[i] ≠ 0:
       if str[i] ≠ 0x000A:
         w ← w + (i32) g_pfnFontLookup(str[i]).width
       i ← i + 1
  3. return w
  ; FONT_GetRawWidth(str) calls FONT_GetRawWidthN(str, WStrLen(str)).         [C] (fn:FONT_GetRawWidth@0x00501820, run:2026-12-20-fonts-emu)

D3. FONT_GetTextWidth(str: u16*) → i32:                                       [C] (fn:FONT_GetTextWidth@0x00501840, run:2026-12-20-fonts-emu)
  1. best: i32 ← 0; cur: i32 ← 0; i: i32 ← 0
  2. while str[i] ≠ 0:
       u: u16 ← str[i]
       if u = 0x000A:
         if cur > best: best ← cur
         cur ← 0; i ← i + 1
       else if u = 0x00FF:
         if UNICODE_Strnicmp(&str[i + 1], L"m", 1) = 0:                       ; 'm' (0x6D) or 'M' (0x4D)
           cur ← cur + (i32) g_pfnFontLookup(0x006D).width
         i ← i + 3                                                            ; stops cleanly if str[i+1]=0 or str[i+2]=0
       else:
         cur ← cur + (i32) g_pfnFontLookup(u).width
         i ← i + 1
  3. return max(best, cur)
  ; FONT_GetLineWidth(str) is identical except u = 0x000A returns cur at once.[C] (fn:FONT_GetLineWidth@0x00501910, run:2026-12-20-fonts-emu)

D4. FONT_GetFontHeight() → i32:                                               [C] (fn:FONT_GetFontHeight@0x00501A40, run:2026-12-20-fonts-emu)
  1. return (i32) g_pCurrentFontEntry.pTblHeader.height                       ; u8 header +0x0A

D5. FONT_GetTextHeight(str: u16*) → i32:                                      [C] (fn:FONT_GetTextHeight@0x005019C0, run:2026-12-20-fonts-emu)
  1. lines: i32 ← 1 + count of 0x000A units in str before NUL
  2. h: i32 ← (i32) g_pCurrentFontEntry.pTblHeader.height
  3. return (h × g_FontLineHeightNum × lines) ÷ 10                            ; signed truncation toward 0
```

- D6. **Negative-control confirmation of measurement quirks.** `run:2026-12-20-fonts-emu` confirms all five
  width functions (`19/19` `width_n`, `14/14` raw, `34/34` text/line) and both height functions (`16/16`)
  with `0` mismatches. Perturbing `D1`'s strict `i + 3 < nChars` guard (`width_n_no_bound`), extending `D1`
  to strip `ÿc7..ÿc<` (`width_n_all_colors`), or dropping `D3`'s `ÿm`/`ÿM` width addition (`ignore_m_escape`)
  diverges on 2, 2 and 4 cases respectively. [C] (`fn:FONT_GetTextWidthN@0x00501730`,
  `fn:FONT_GetTextWidth@0x00501840`, `run:2026-12-20-fonts-emu`)

### E. Tooltip wrappers and auto-downsizing

```
E1. FONT_DrawFramedPopup(buf: u16*, x: i32, y: i32, ...):                     [I] (fn:FONT_DrawFramedPopup@0x00503000, 0x00503000..0x005031CE)
  1. savedFont: i32 ← g_CurrentFont
  2. while FONT_GetTextHeight(buf) > screen_h − 10:
       if g_CurrentFont = 1:      FONT_SetFont(0)                             ; Font16 → Font8
       else if g_CurrentFont = 0: FONT_SetFont(6)                             ; Font8  → Font6
       else: break
  3. Clamp popup box to screen bounds, draw background frame and text.
  4. FONT_SetFont(savedFont)
```

- E2. **Public draw and box-metric wrappers.** `fn:FONT_DrawTextAt@0x00502320` (203 callers) passes
  `box_w ← (centered ≠ 0) ? (FONT_GetTextWidth(s) + 8) : 0` to `FONT_DrawText`. `fn:FONT_GetTextDimensions@0x00502520`
  writes `*outW ← FONT_GetTextWidth(s)` and `*outH ← FONT_GetTextHeight(s)`. `fn:FONT_DrawFramedText@0x005023B0`
  (centers text at `y − (height × 3) ÷ 10`), `fn:FONT_DrawHoverBox@0x00502480` (single-line box `y − height .. y`,
  text at `y − 2`) and `fn:FONT_DrawSelectedBox@0x005025C0` (highlighted left-aligned row) all size their boxes
  from `FONT_GetTextWidth` and `FONT_GetTextHeight`. [I] (`fn:FONT_DrawTextAt@0x00502320`,
  `fn:FONT_DrawFramedText@0x005023B0`, `fn:FONT_DrawHoverBox@0x00502480`, `fn:FONT_GetTextDimensions@0x00502520`,
  `fn:FONT_DrawSelectedBox@0x005025C0`)

### F. Word breaking, multi-line wrapping and truncation

```mermaid
flowchart TD
  Start["FONT_WrapText(str, maxWidth)"] --> Fast{"FONT_GetTextWidthN(str, len) #lt;= maxWidth?"}
  Fast -->|yes| One["Return 1-node list<br/>unmodified str"]
  Fast -->|no| Loop["start = 0; while start #lt;= len"]
  Loop --> Scan["end = len; decrement end while end > start<br/>and GetTextWidthN(str+start, end-start+1) > maxWidth"]
  Scan --> Retreat["While end > start and end != len<br/>and !UNICODE_IsWordBreak(str+start, end-start+1):<br/>end -= 1"]
  Retreat --> Hard{"end == start?"}
  Hard -->|yes| HardScan["Reset end = len; decrement end while end > start<br/>and GetTextWidthN(str+start, end-start+1) > maxWidth"]
  Hard -->|no| Alloc["FONT_WrapAllocLine: trim 1 leading _isspace<br/>append node; start = end + 1"]
  HardScan --> Alloc
  Alloc --> Loop
```

```
F1. UNICODE_IsWordBreak(str: u16*, idx: i32) → bool:                          [C] (fn:UNICODE_IsWordBreak@0x00526D30, 0x00526D30..0x00526E6F, run:2026-12-20-fonts-emu)
  1. if idx = 0: return true
  2. u: u16 ← str[idx]
  3. lang: u32 ← LNG_GetLanguageIndex()
  4. if lang ∈ {6 (JPN), 8 (SIN), 9 (CHI)}:
       if u ∈ {0x2026, 0x3001, 0x3002, 0xFF01, 0xFF0C, 0xFF0E, 0xFF1F, 0xFF61, 0xFF64}:
         return false                                                         ; CJK kinsoku forbidden at line start
       if (0x0030 ≤ u ≤ 0x0039) or (0xFF10 ≤ u ≤ 0xFF19): return false        ; ASCII / fullwidth digits
       if (0x0041 ≤ u ≤ 0x005A) or (0xFF21 ≤ u ≤ 0xFF3A): return false        ; ASCII / fullwidth uppercase
       if (0x0061 ≤ u ≤ 0x007A) or (0xFF41 ≤ u ≤ 0xFF5A): return false        ; ASCII / fullwidth lowercase
       return true
  5. ; Latin (0..5), KOR (7), POL (10), RUS (11) and all other language IDs:
     if C_IsSpace(u): return false                                            ; ASCII 0x09..0x0D or 0x20
     if C_IsSpace(str[idx − 1]): return true
     return false

F2. FONT_WrapText(str: u16*, outLines: i32*, maxWidth: i32) → WrapNode*:      [C] first line (fn:FONT_WrapText@0x00502970, run:2026-12-20-fonts-emu), [I] loop continuation (0x00502A10..0x00502C39)
  1. len: i32 ← WStrLen(str)
  2. if FONT_GetTextWidthN(str, len) ≤ maxWidth:
       *outLines ← 1; return single WrapNode holding unmodified str           ; 0x0050299B..0x005029FF
  3. head ← NULL; *outLines ← 0; start: i32 ← 0
  4. while start ≤ len:                                                       ; <= causes extra empty node if end == len - 1 [I] (0x00502B45, 0x00502C26)
       end: i32 ← len
       while end > start:
         if FONT_GetTextWidthN(&str[start], end − start + 1) ≤ maxWidth:
           while end > start and end ≠ len
                 and not UNICODE_IsWordBreak(&str[start], end − start + 1):
             end ← end − 1
           break
         end ← end − 1
       if end = start:                                                        ; unbroken overlong token (or start == len)
         end ← len
         while end > start and FONT_GetTextWidthN(&str[start], end − start + 1) > maxWidth:
           end ← end − 1
       ; Allocate slice str[start .. end] (FONT_WrapAllocLine@0x005028E0, inlined on hard-break):
       ; if slice starts with one ASCII _isspace char (0x09..0x0D, 0x20), drop that 1 char.
       append WrapNode(trimmed slice) to list
       *outLines ← *outLines + 1
       start ← end + 1
  5. return head                                                              ; freed by fn:FONT_FreeWrappedLines@0x005028A0
```

- F3. **Text-box word wrapper (`TEXTBOX_AddLine` / `TEXTBOX_WrapAndAddLine`).** Separate from `FONT_WrapText`,
  editable/scrollable text boxes walk forward with `FONT_GetRawWidthN` (no `ÿc` stripping), record the last
  literal `0x0020` space, and split when raw width `>= box_w − 2 × margin` (minus `5` spaces' width when
  continuation indent `param_2 = 2`), recursing on the head and tail. [I] (`fn:TEXTBOX_AddLine@0x004FC9B0`,
  `fn:TEXTBOX_WrapAndAddLine@0x004FCDA0`, `0x004FC9B0..0x004FCFB0`)

```
F4. TEXTBOX_TruncateToWidth(str: u16*, maxWidth: i32):                        [C] (fn:TEXTBOX_TruncateToWidth@0x004FBEE0, run:2026-12-20-fonts-emu)
  1. len: i32 ← WStrLen(str); keep: i32 ← 0
  2. for i in 0 ..< len:
       if FONT_GetRawWidthN(str, i + 1) ≥ maxWidth: break                     ; >= (not >), no ÿc stripping
       keep ← i + 1
  3. str[keep] ← 0x0000                                                       ; in-place NUL truncation

F5. FONT_TruncateWithEllipsis(str: u16*, maxWidth: i32) → i32:                [C] (fn:FONT_TruncateWithEllipsis@0x00503EC0, run:2026-12-20-fonts-emu)
  1. Narrow str to low bytes (at most 299 bytes, stopping at first 0x00 byte); n ← narrow length.
  2. keep: i32 ← 0; truncated: bool ← false
  3. for i in 0 ..< n:
       if FONT_GetRawWidthN(str, i + 1) ≥ maxWidth:
         truncated ← true; break
       keep ← i + 1
  4. Take narrow[0 ..< keep]; if truncated, append "..." (0x006DCC48).
  5. Widen back to UTF-16 in str (at most 298 units) and return keep.
```

### G. Allowed-character bitmap

```
G1. FONT_IsValidChar(b: u8) → bool:                                           [C] (fn:FONT_IsValidChar@0x00502550, run:2026-12-20-fonts-emu)
  1. if b = 0xFF: return false                                                ; explicit guard before bitmap
  2. word: u32 ← g_FontValidCharBitmap[b >> 5]                                ; 0x006DC9B8
  3. return ((word >> (b & 31)) & 1) ≠ 0
```

- G2. **Exhaustive `0x00..0xFF` partition (`256/256` in `run:2026-12-20-fonts-emu`).** `FONT_IsValidChar`
  accepts **192** byte values (`0x20..0x7E`, `0x91..0x92`, `0xA0..0xFE`) and rejects **64** (`0x00..0x1F`,
  `0x7F..0x90`, `0x93..0x9F`, `0xFF`). [C] (`fn:FONT_IsValidChar@0x00502550`, `data:g_FontValidCharBitmap@0x006DC9B8`,
  `run:2026-12-20-fonts-emu`)

### H. `default.map` (`KAMAP`) loading and dead converters

```
H1. UNICODE_LoadFontMap(charset: char*):                                      [I] (fn:UNICODE_LoadFontMap@0x00527790, 0x00527790..0x00527A1F)
  1. Open "data\local\font\<charset>\default.map" (KAMAP layout: fmt:font-tbl).
  2. Store g_FontMapPairCount ← count, g_FontMapRangeCount ← range_count.
  3. Allocate and copy g_pFontMapRanges (2 × range_count B) and g_pFontMapTable (2 × count B).
  4. Allocate g_pFontMapPairs (4 × count B); for each 4-byte pair in file:
       pair.src ← (u16) byte[0]; pair.dst ← (u16) byte[2]                     ; high bytes +1, +3 discarded (0x00527953..0x0052795E)

H2. UNICODE_MapToUnicode(code: u16) → i32:                                    [C] (fn:UNICODE_MapToUnicode@0x00527A50, run:2026-12-20-fonts-emu)
  1. if code < 0x0020: return (i32) code
  2. lo: i32 ← 0; hi: i32 ← (i32) g_FontMapPairCount − 1
  3. while lo ≤ hi:
       mid: i32 ← (lo + hi) ÷ 2
       entry ← g_pFontMapPairs[g_pFontMapTable[mid]]
       if code = entry.src: return (i32) entry.dst
       if code < entry.src: hi ← mid − 1
       else: lo ← mid + 1
  4. return -1                                                                ; 0xFFFFFFFF
```

- H3. **`default.map` is never read by `D2WinFont.cpp`; its four converters have zero callers.** Across all
  direct `CALL`/`JMP` instructions and 32-bit VA pointers in `Game.exe`, only `fn:UNICODE_LoadFontMap@0x00527790`
  (called by `0x00525AF5`), `fn:UNICODE_FreeFontMap@0x00527720` (called by `0x00524FC9`) and
  `fn:UNICODE_CharCount@0x00527D50` → `fn:UNICODE_IsWideByte@0x005276E0` (7 callers in `STRTABLE`) are live.
  `fn:UNICODE_AnsiToUnicode@0x00527B50` (sole caller of `H2`), `fn:UNICODE_UnicodeToMap@0x00527B00`,
  `fn:UNICODE_UnicodeToAnsi@0x00527BE0` and `fn:UNICODE_AnsiByteLen@0x00527CA0` have `0` callers anywhere in
  `Game.exe`. [I] (`0x005276E0..0x00527DB0`, [client/0001 § 2](../../findings/client/0001-fonts-and-text-layout.md#2-companion-ascii-files-and-defaultmap-kamap-callers))

## Outputs

- **Glyph lookup (`B1`, `B2`)**: pointer to a 14-byte `Woo!` glyph record (`+0x03 u8 width`, `+0x08 u16 frame`). [C] (`fn:FONT_LookupGlyphLatin@0x00501650`, `fn:FONT_LookupGlyphBSearch@0x00501690`, `run:2026-12-20-fonts-emu`)
- **Measurement (`D1..D5`)**: pixel width or height as `i32`. [C] (`fn:FONT_GetTextWidthN@0x00501730`, `fn:FONT_GetTextWidth@0x00501840`, `fn:FONT_GetTextHeight@0x005019C0`, `run:2026-12-20-fonts-emu`)
- **Coloured draw (`C1`)**: sequence of `fn:GFX_DrawFont@0x004F64B0(pDC6, frame, x, y, -1, 5, color)` calls where `color` is `i32` (`0..12`, or `< 0` on `p[2] < '0'`). [C] (`fn:FONT_DrawText@0x00501A80`, `run:2026-12-20-fonts-emu`)
- **Word wrap (`F2`)**: singly-linked list of UTF-16 line nodes (`WrapNode*`) and `*outLines: i32`. [C] first line (`fn:FONT_WrapText@0x00502970`, `run:2026-12-20-fonts-emu`), [I] list linkage (`0x00502A10..0x00502C39`)
- **Truncation (`F4`, `F5`)**: in-place NUL-terminated UTF-16 string (and `keep: i32` for `F5`). [C] (`fn:TEXTBOX_TruncateToWidth@0x004FBEE0`, `fn:FONT_TruncateWithEllipsis@0x00503EC0`, `run:2026-12-20-fonts-emu`)
- **Allowed-character check (`G1`)**: `bool` (`0` or `1`). [C] (`fn:FONT_IsValidChar@0x00502550`, `run:2026-12-20-fonts-emu`)

## Worked example

Using shipped `data/local/font/latin/font16.tbl` (`height = 10`, Latin language `0`: `g_FontLineSpacingNum = 16`,
`g_FontLineHeightNum = 16`, `FONT_LookupGlyphLatin`), where glyph widths are `'W'` = `16` (vs `.dc6` `14`),
`'A'` = `12`, `'ÿ'` = `10`, `'c'` = `8`, `'1'` = `5`, `'8'` = `7` (reproduced by `tools/font_tbl.py` and
corroborated by `run:2026-12-20-fonts-emu`):

1. **String `s = "ÿc1W\nÿc8A"` (`9` UTF-16 units) across all measurement functions:**
   - `FONT_GetTextWidth(s)` = **`16`** px: line 1 `"ÿc1W"` skips `ÿc1` → `'W'` = `16`; line 2 `"ÿc8A"` skips `ÿc8` → `'A'` = `12`; max = `16`. [C] (`fn:FONT_GetTextWidth@0x00501840`, `run:2026-12-20-fonts-emu`)
   - `FONT_GetLineWidth(s)` = **`16`** px (stops at `'\n'`). [C] (`fn:FONT_GetLineWidth@0x00501910`, `run:2026-12-20-fonts-emu`)
   - `FONT_GetTextWidthN(s, 9)` = **`53`** px: `ÿc1` is skipped (`0 + 3 < 9` and `'1' ∈ '0'..'6'`), `'W'` = `16`, `'\n'` = `0`, `ÿc8` is **not** skipped (`'8' > '6'`, `10 + 8 + 7 = 25`), `'A'` = `12`; total `16 + 25 + 12 = 53`. [C] (`fn:FONT_GetTextWidthN@0x00501730`, `run:2026-12-20-fonts-emu`)
   - `FONT_GetRawWidth(s)` = **`76`** px (`10 + 8 + 5 + 16 + 0 + 10 + 8 + 7 + 12 = 76`). [C] (`fn:FONT_GetRawWidth@0x00501820`, `run:2026-12-20-fonts-emu`)
   - `FONT_GetTextHeight(s)` = `(10 × 16 × 2) ÷ 10` = **`32`** px. [C] (`fn:FONT_GetTextHeight@0x005019C0`, `run:2026-12-20-fonts-emu`)
2. **Drawing `s = "ÿc1W\nÿc8A"` with `FONT_DrawText(s, x=100, y=200, box_w=40, color=0, centered=1)`:**
   - Line 1 starts at `x = 100 + ((40 − 16) >> 1) = 112`, `y = 200`; `ÿc1` sets `color = 1`; emits `GFX_DrawFont(frame=87, x=112, y=200, color=1)`.
   - On `'\n'`, line 2 re-centers at `x = 100 + ((40 − 12) >> 1) = 114` and steps `y` **upward** to `200 + (-(10 × 16) ÷ 10) = 184`.
   - `ÿc8` sets `color = 8`; emits `GFX_DrawFont(frame=65, x=114, y=184, color=8)`. [C] (`fn:FONT_DrawText@0x00501A80`, `run:2026-12-20-fonts-emu`)
3. **Negative colour index `"ÿc/A"` with `FONT_DrawText("ÿc/A", 0, 0, 0, 0, 0)`:**
   - `p[2] = '/'` (`0x2F`); `0x2F − 0x30 = −1`, which passes signed `< 13`; emits `GFX_DrawFont(frame=65, x=0, y=0, color=-1)`. [C] (`fn:FONT_DrawText@0x00501A80`, `0x00501B40`, `run:2026-12-20-fonts-emu`)

## Reimplementation notes

- **`FONT_LoadTbl` does not validate `"Woo!"` or `version`, and `Game.exe` reads only five `Woo!` fields.** Across every binary xref, only header `count` (`+0x08`), header `height` (`+0x0A`), glyph `code` (`+0x00`), glyph `width` (`+0x03`) and glyph `frame` (`+0x08`) are read; `unk_0b`, `glyph.height`, all padding bytes, and all eight companion ASCII files (`default.tbl`, `fonter.tbl`, `readme.txt`, five `<font>.txt`) are never referenced. [I] (`fn:FONT_LoadTbl@0x00501580`, `0x00501580..0x005031CF`)
- **Missing-glyph fallback splits by lookup mode.** `FONT_LookupGlyphLatin` returns glyph `0` (`+0`) for `code > 0xFF`, whereas `FONT_LookupGlyphBSearch` caps its binary search at `1 001` iterations and returns glyph `31` (`+0x1B2`) on miss or `count = 0`. [C] (`fn:FONT_LookupGlyphLatin@0x00501650`, `fn:FONT_LookupGlyphBSearch@0x00501690`, `run:2026-12-20-fonts-emu`)
- **Horizontal advance always uses `Woo!` `tbl.width`, never `.dc6` frame width.** Six shipped Latin glyphs have `tbl.width > dc6.width` (`'W'` in `font16`, `font24`, `font30`, `font42`, `fontexocet10`; `'w'` in `fontridiculous`), and five glyphs in `fontexocet8` have `tbl.width = 0`; measuring from `.dc6` dimensions breaks pixel widths. [C] (`fmt:font-tbl`, `fn:FONT_GetTextWidthN@0x00501730`, `run:2026-12-20-fonts-emu`)
- **`FONT_DrawText` compares `color = p[2] - 0x30` signed `< 13`.** Codes `'0'..'<'` map to `0..12` and `>= '='` clamps to `0`, but codes `< '0'` (`'/'` = `-1`, `'-'` = `-3`, etc.) pass negative colour indices unchanged to `GFX_DrawFont`. [C] (`fn:FONT_DrawText@0x00501A80`, `0x00501B40`, `run:2026-12-20-fonts-emu`)
- **Negative colour indices read backward out of `text_shifts` in 2D renderers.** In `DDRAW_DrawFont` and `GDI_DrawFont`, `color = 0` draws unshifted white, `1..12` indexes `*(D2GfxPaletteTables + 0xD0 + color × 4)`, and `color < 0` reads backward into `selected_shift` (`-1`), `inv_color_vars[15..0]` (`-2..-17`) and `light_levels[31..1]` (`-18..-48`). [I] (`fn:PALETTE_PushTables@0x004FB010`, `fn:DDRAW_DrawFont@0x005120A0`, `0x00512130`, `fn:GDI_DrawFont@0x006C85A0`, `0x006C8630`)
- **Trailing `ÿ` or `ÿc` resets `color = 0` and draws nothing; non-`'c'` draws `ÿ` literally.** Because `UNICODE_Strncmp` returns `0` immediately when `*s1 == 0`, both trailing `ÿ` and trailing `ÿc` enter the `i + 2 < len` check, reset `color = 0`, and end the loop; uppercase `ÿC` or any other non-NUL `p[1]` draws glyph `0x00FF` literally. [C] (`fn:FONT_DrawText@0x00501A80`, `fn:UNICODE_Strncmp@0x00526540`, `run:2026-12-20-fonts-emu`)
- **`FONT_GetTextWidth` and `FONT_GetLineWidth` strip any `0x00FF` + 2 units and add `'m'` width on `ÿm`/`ÿM`.** Unlike `FONT_DrawText`, they do not require `'c'` and check `p[1]` case-insensitively against `'m'` via `UNICODE_Strnicmp`, adding `lookup('m').width` on match and `0` otherwise. [C] (`fn:FONT_GetTextWidth@0x00501840`, `fn:FONT_GetLineWidth@0x00501910`, `fn:UNICODE_Strnicmp@0x00526610`, `run:2026-12-20-fonts-emu`)
- **`FONT_GetTextWidthN` (and therefore `FONT_WrapText`) strips only `ÿc0..ÿc6` when `i + 3 < nChars`.** Colours `ÿc7..ÿc<`, `ÿC`, `ÿm`, and any escape ending at the slice boundary (`i + 3 == nChars`) are measured as three visible glyphs during word wrapping. [C] (`fn:FONT_GetTextWidthN@0x00501730`, `fn:FONT_WrapText@0x00502970`, `run:2026-12-20-fonts-emu`)
- **`FONT_DrawText` advances `y` upward on `'\n'` and centers with arithmetic `>> 1`.** Each newline adds `(-(height × g_FontLineSpacingNum)) ÷ 10` to `y` (moving upward), and centered lines start at `base_x + ((box_w − line_w) >> 1)` (`sar 1`). [C] (`fn:FONT_DrawText@0x00501A80`, `0x00501BE2`, `0x00501C06`, `run:2026-12-20-fonts-emu`)
- **`FONT_WrapText` appends an extra empty trailing line when a break lands on `end == len - 1`.** Because the outer loop tests `start <= len`, reaching `start = len` runs one final iteration that allocates an empty line node. [I] (`fn:FONT_WrapText@0x00502970`, `0x00502B45`, `0x00502C26`)
- **Truncation breaks on `>= maxWidth` using raw (unstripped) widths.** Both `TEXTBOX_TruncateToWidth` and `FONT_TruncateWithEllipsis` measure with `FONT_GetRawWidthN` (no `ÿc` stripping) and stop at the first prefix `>= maxWidth` (not `>`), so an exact-width string is truncated. [C] (`fn:TEXTBOX_TruncateToWidth@0x004FBEE0`, `fn:FONT_TruncateWithEllipsis@0x00503EC0`, `run:2026-12-20-fonts-emu`)
- **`FONT_IsValidChar` explicitly rejects `0xFF` before checking `g_FontValidCharBitmap`.** The 256-bit table allows 192 byte values (`0x20..0x7E`, `0x91..0x92`, `0xA0..0xFE`) and rejects 64 (`0x00..0x1F`, `0x7F..0x90`, `0x93..0x9F`, `0xFF`). [C] (`fn:FONT_IsValidChar@0x00502550`, `data:g_FontValidCharBitmap@0x006DC9B8`, `run:2026-12-20-fonts-emu`)
- **`UNICODE_LoadFontMap` drops high bytes of `default.map` pairs, and the ANSI↔UTF-16 converters are dead.** `UNICODE_LoadFontMap` reads only bytes `+0` and `+2` of each 4-byte pair (`0x00527953..0x0052795E`); `D2WinFont.cpp` never reads `default.map`, and all four `pairs`/`indices` converters (`0x00527B00..0x00527CA0`) have zero callers in `Game.exe`. [I] (`fn:UNICODE_LoadFontMap@0x00527790`, `0x00527953`, `0x00527B00..0x00527CA0`)
- **`FONT_DrawTextEx` hard-codes `-16 / 10` newline spacing, and dead `FONT_DrawTextNoColor` loops forever.** `FONT_DrawTextEx` ignores `g_FontLineSpacingNum`; unreferenced `FONT_DrawTextNoColor` (called only by dead `0x005023A0`) never terminates when `len > 0`. [I] (`fn:FONT_DrawTextEx@0x00501C30`, `fn:FONT_DrawTextNoColor@0x00502190`, `0x00502238`, `0x00502267`)

## Evidence

- [client/0001 — Bitmap fonts, glyph metrics, `ÿc` colour escapes, pixel width and word wrapping](../../findings/client/0001-fonts-and-text-layout.md)
- [run:2026-12-20-fonts-emu](../../findings/client/experiments.md#run2026-12-20-fonts-emu) (`472/472` bit-exact p-code emulation cases, `0` mismatches, `8/8` single-branch negative controls caught, `41` static image reads, `0` outside writes)
- [docs/formats/font-tbl.md](../../formats/font-tbl.md) (`Woo!` `.tbl`, `KAMAP` `default.map` and companion files, `font_tbl` survey over all 37 files under `data/local/font/latin/`)
- [docs/formats/dc6.md](../../formats/dc6.md) (paired `1×256` font `.dc6` glyph atlases)
- [docs/formats/palette.md](../../formats/palette.md) (`pal.pl2` `text_colors` and `text_shifts`)
- [docs/specs/data/strings.md](../data/strings.md) (`LNG_GetLanguageIndex`, `default.map` startup load)
- Reference models and emulator harness: `tools/font_tbl.py`, `tools/test_font_tbl.py`, `tools/fonts_emu.py`

## Open questions

- [L] **Hardware 3D font tinting (Direct3D `0x0050B190`, Glide `0x006B6BF0`).** Both receive the same `color`
  index from `fn:GFX_DrawFont@0x004F64B0`; their internal RGB tint lookup (likely reading `g_Pl2TextColors` at
  `D2GfxPaletteTables + 0x114`) is deferred to [plan 0078](../../plans/done/0078-client-visuals-cof-overlays-palettes.md)
  Phase 2a ([client/0001 § Open questions](../../findings/client/0001-fonts-and-text-layout.md#open-questions)).
- [L] **Multi-line `FONT_WrapText` continuation past the first `FOG_Alloc` (`0x0040B380`) boundary.** The loop
  body past the first allocation — including the `start <= len` trailing-empty-line iteration (`n10`) — is
  statically read `[I]` and not emulated past the heap allocator boundary ([ADR-0021](../../adrs/0021-observed-boundaries-in-emulation.md),
  [client/0001 § Open questions](../../findings/client/0001-fonts-and-text-layout.md#open-questions)).
- [L] **Non-Latin font `.tbl` and `default.map` files.** The merged English 1.14b/1.14d reference tree ships
  `data/local/font/latin/` only; non-Latin (`JPN\`, `KOR\`, `CHI\`, `LATIN2\`, `CYR\`) `.tbl` and `default.map`
  contents are not present to survey, so only the code's path selection and binary-search lookup are specified.
