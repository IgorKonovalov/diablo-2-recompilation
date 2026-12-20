---
spec: client/overview
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [data/strings, net/messages]
consumed_by: []
tags: {C: 4, I: 3, L: 2}
updated: 2026-12-20
---

# Client presentation, text layout, rendering, UI and audio

## Purpose

The Client band specifies how `Game.exe` turns loaded game data, assets and server-to-client messages
([net/messages](../net/messages.md)) into bitmap text layout, layered unit visuals, isometric world draw lists,
UI panel states, tooltips, automap tiles, local movement prediction and audio/speech playback.

Scope is [ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md) and
[ADR-0041](../../adrs/0041-scope-audio-speech-and-fonts.md): every subsystem is specified up to the **engine
boundary** — positioned blit descriptors, palette-shift indices, raw input events and sound-buffer dispatch.
OS graphics and audio driver wrappers (Win32 windowing, GDI, DirectDraw, Direct3D, Glide, DirectSound),
`.wav` PCM/ADPCM codec internals, Bink/Smacker video streams (`d2video.mpq`, `d2xvideo.mpq`), wall-clock
vsync/sleep pacing, and Battle.net/realm/auth/Warden internals stay out of scope. This page is the band map;
each subsystem lives in its own spec file below.

## Files

| File | Status | Covers |
|---|---|---|
| [fonts.md](fonts.md) | reviewed | 14-font registry (`0..13`), language-to-charset dispatch, `Woo!` `.tbl` + `.dc6` loading, Latin vs binary-search glyph lookup and fallback, all four `ÿc` / `ÿm` escape parsers and `.pl2` text-shift mapping, pixel-width and height measurement, allowed-character bitmap, Latin and CJK word breaking, multi-line wrapping, truncation, tooltip auto-downsize (`Font16 → Font8 → Font6`), and `default.map` (`KAMAP`) |

Planned siblings in the Client band (not yet written; tracked on the [research map](../README.md#client-and-media-adr-0040-adr-0041)):

- `client/compositing`, `client/overlays`, `client/effects` ([plan 0078](../../plans/0078-client-visuals-cof-overlays-palettes.md))
- `client/renderer` ([plan 0079](../../plans/0079-isometric-world-renderer-and-lighting.md))
- `client/ui`, `client/tooltips`, `client/automap`, `client/prediction` ([plan 0080](../../plans/0080-client-ui-tooltips-automap-prediction.md))
- `client/audio` ([plan 0081](../../plans/0081-audio-music-and-npc-speech.md))

## Data flow

```mermaid
flowchart LR
  str["data/strings<br/>UTF-16 text + language id"] --> fnt["client/fonts<br/>lookup, escapes, measure, wrap"]
  tbl["fmt:font-tbl<br/>Woo! .tbl + default.map"] --> fnt
  dc6["fmt:dc6<br/>14 font atlases + MonsterIndicators"] --> fnt
  pal["fmt:palette<br/>pal.pl2 text_shifts[0..12]"] --> fnt
  fnt --> blit["GFX_DrawFont<br/>(frame, x, y, color)"]
  fnt --> ui["Downstream UI,<br/>tooltips & automap"]
```

- [I] **Font registry, lazy loading and `Woo!` field surface.** `fn:FONT_Init@0x00502C60` selects the charset
  directory (`Latin\`, `JPN\`, `KOR\`, `CHI\`, `LATIN2\`, `CYR\`, or `LATIN\` with Korean chat override),
  line-height ratios and glyph-lookup routine from `fn:LNG_GetLanguageIndex@0x00525150`, and preloads font ID `1`
  (`Font16`); `fn:FONT_SetFont@0x00502EF0` lazy-loads any of the 14 stock fonts (`data:g_FontNames@0x006DC980`)
  and LRU-evicts idle `.dc6` atlases. Across the whole binary, `Game.exe` reads only five `Woo!` fields (header
  `count` and `height`; glyph `code`, `width` and `frame`) and never references the eight companion ASCII files
  (`default.tbl`, `fonter.tbl`, `readme.txt`, five `<font>.txt` lists). ([fonts.md § A](fonts.md#a-font-registry-language-dispatch-and-lazy-loading))
- [C] **Dual glyph lookup and `tbl.width` precedence.** `fn:FONT_LookupGlyphLatin@0x00501650` indexes `0..0xFF`
  directly and falls back to glyph `0` for `code > 0xFF`; `fn:FONT_LookupGlyphBSearch@0x00501690` binary-searches
  `count` records (up to `1 001` iterations) and falls back to glyph `31` (`+0x1B2`). Every measurement and draw
  routine advances by `Woo!` glyph `+0x03` (`tbl.width`), even where `tbl.width > dc6.width` (6 shipped glyphs) or
  `tbl.width == 0` (5 glyphs in `fontexocet8`). (`run:2026-12-20-fonts-emu`; [fonts.md § B](fonts.md#b-glyph-lookup-and-missing-glyph-fallback))
- [C] **Four distinct `ÿ` (`0x00FF`) escape parsers.** `fn:FONT_DrawText@0x00501A80` parses case-sensitive
  `ÿc<codeByte>` with a signed `< 13` test that passes negative colour indices (`< '0'`) straight to
  `fn:GFX_DrawFont@0x004F64B0`; `fn:FONT_GetTextWidth@0x00501840` and `fn:FONT_GetLineWidth@0x00501910` skip 3
  units on any `0x00FF` and add glyph `'m'` width on case-insensitive `ÿm`/`ÿM`; `fn:FONT_GetTextWidthN@0x00501730`
  strips only `ÿc0..ÿc6` when `i + 3 < nChars`; `fn:FONT_GetRawWidthN@0x005017D0` and
  `fn:FONT_GetRawWidth@0x00501820` strip nothing. (`run:2026-12-20-fonts-emu`; [fonts.md §§ C, D](fonts.md#c-ÿc--ÿm-escape-parsing-and-pl2-colour-mapping))
- [I] **2D `.pl2` text-shift indexing and tooltip auto-downsize.** In `fn:DDRAW_DrawFont@0x005120A0` and
  `fn:GDI_DrawFont@0x006C85A0`, `color == 0` draws unshifted white, `1..12` indexes `text_shifts[color]` at
  `D2GfxPaletteTables + 0xD0 + color * 4`, and negative `color` reads backward out of bounds into
  `selected_shift`/`inv_color_vars`/`light_levels`. `fn:FONT_DrawFramedPopup@0x00503000` steps
  `Font16 → Font8 → Font6` while `FONT_GetTextHeight > screen_h - 10`. ([fonts.md §§ C, E](fonts.md#e-tooltip-wrappers-and-auto-downsizing))
- [C] **Word breaking, wrapping, truncation and allowed-character bitmap.** `fn:UNICODE_IsWordBreak@0x00526D30`
  uses ASCII `_isspace` for Latin/KOR/POL/RUS and CJK kinsoku + alphanumeric rules for JPN/SIN/CHI (`lang ∈ {6, 8, 9}`);
  `fn:FONT_WrapText@0x00502970` wraps backward with `FONT_GetTextWidthN` and trims one leading space;
  `fn:TEXTBOX_TruncateToWidth@0x004FBEE0` and `fn:FONT_TruncateWithEllipsis@0x00503EC0` break at the first prefix
  with raw width `>= maxWidth`; `fn:FONT_IsValidChar@0x00502550` accepts 192 byte values and rejects 64 (`0xFF`
  explicitly). (`run:2026-12-20-fonts-emu`; [fonts.md §§ F, G](fonts.md#f-word-breaking-multi-line-wrapping-and-truncation))
- [C] **`default.map` (`KAMAP`) lookup.** `fn:UNICODE_MapToUnicode@0x00527A50` passes `< 0x20` through and
  binary-searches `pairs[indices[mid]].src` (`14/14` over shipped `latin/default.map`). (`run:2026-12-20-fonts-emu`;
  [fonts.md § H](fonts.md#h-defaultmap-kamap-loading-and-dead-converters))
- [I] **`default.map` dead converters.** In `Game.exe`, `D2WinFont.cpp` never reads `default.map`; only
  `fn:UNICODE_CharCount@0x00527D50` / `fn:UNICODE_IsWideByte@0x005276E0` call into it at runtime, while all four
  ANSI↔UTF-16 converters reading `pairs`/`indices` (`0x00527B00..0x00527CA0`) have zero callers. ([fonts.md § H](fonts.md#h-defaultmap-kamap-loading-and-dead-converters))

## Glossary

Font metric tables, `KAMAP` font maps, string tables and palette shift tables are defined in
[glossary.md](../../glossary.md) and the format docs ([font-tbl.md](../../formats/font-tbl.md),
[dc6.md](../../formats/dc6.md), [palette.md](../../formats/palette.md)).

## Open questions

- [L] **Hardware 3D font tinting and multi-line `FONT_WrapText` continuation.** Both remain open in
  [fonts.md § Open questions](fonts.md#open-questions) (Direct3D/Glide tinting deferred to
  [plan 0078](../../plans/0078-client-visuals-cof-overlays-palettes.md) Phase 2a; wrap continuation past the
  first `FOG_Alloc` heap boundary is statically read).
- [L] **Planned Client band siblings.** `client/compositing`, `client/overlays`, `client/effects`,
  `client/renderer`, `client/ui`, `client/tooltips`, `client/automap`, `client/prediction` and `client/audio`
  are tracked in [plans 0078–0081](../../plans/README.md) and not yet drafted.
