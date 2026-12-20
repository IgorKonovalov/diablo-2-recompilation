---
spec: client/overview
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [data/strings, anim/timing, items/properties, stats/states, skills/dispatch, skills/missiles, net/messages]
consumed_by: []
tags: {C: 10, I: 7, L: 2}
updated: 2026-12-20
---

# Client presentation, text layout, rendering, UI and audio

## Purpose

The Client band specifies how `Game.exe` turns loaded game data, assets and server-to-client messages
([net/messages](../net/messages.md)) into bitmap text layout, layered unit visuals, overlays, client-only
skill/missile effects, isometric world draw lists, UI panel states, tooltips, automap tiles, local movement
prediction and audio/speech playback.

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
| [compositing.md](compositing.md) | reviewed | dual 512-bucket COF caches (`g_CharCofCache` loose-only vs `g_ClientCofCache` `cmncof_a1..a4/a6.d2` + loose fallback), `DirRemap` and `DirSnap`, direction-major `CofOrderPtr` 16-layer walk (`S7`/`S8`), `compcode`/equipment tokens, COF `b1..b4` and `box0..box3`, `.pl2` sub-tables (`peFlags = 0x05`) and draw modes `0..7`, `RleBlit`, item colour shifts (`types 3/4 NULL`, `type 8` wrap), and monster `palshift.dat`/`randtransforms.dat`/`greenblood.dat` (`ClientMonCreate` `>= 30 → 2` clamp) |
| [overlays.md](overlays.md) | reviewed | `0xA8`-byte `OverlayNode` on `UnitGfxData.overlayList`, all 10 lifecycle modes (`0..9`), `OverlayCelFrames` vs unused `Overlay.Frames`, `PreDraw` before/after split, `Height1..4` (`OverlayHeight == 0 → +75`), `LightNode` (`1..18 × 8`), mode-8 50-tick state rotation, client-only RNG separation, S2C `0xA7`–`0xAA` / `States.*` / `Missiles.ProgOverlay` / `itemgleam` triggers, and the `Overlay.LocalBlood` dead-result bug |
| [effects.md](effects.md) | reviewed | all 5 client dispatch tables (`g_CltSkillStFuncs` 70, `g_CltSkillDoFuncs` 130, `g_CltStateEventFuncs` 2, `g_CltMissileDoFuncs` 91, `g_CltMissileHitFuncs` 81), client-local unit ID sequence and bit-21 hash-table partition (`g_ClientLocalUnitHash` vs `g_ClientServerUnitHash`), complete RNG isolation from D2Game server seeds, and 100% stock-referenced `cltstfunc` (51), `cltdofunc`/`cltprgfunc`/`ItemCltEffect`/`States.cltactivefunc`/`clteventfunc` (93), `pCltDoFunc` (65) and `pCltHitFunc` (46) functions |
| [renderer.md](renderer.md) | reviewed | backend dispatch (`-3dfx` Glide, `-w` GDI, fullscreen D3D) and `g_pGfxVtable` blit boundary, orthographic and 30°-pitch 3D perspective projection, viewport/panel modes `0..3` (`pm == 3` skip), camera centering and screen shake, `N × N` `DrawGrid` binning (`ty − 1` on tiles), 8-pass `WorldDraw`, single-pass `RoomUnitsSortByIsoY` bug, DT1 `flags16` (`0x0400 → 5` snow), preset Pop roof fade and `WallCutawayTest` (`0x400`, 2D snap vs 3D 500 ms lerp), ambient hierarchy (`Levels` vs `ActClockTables`), `48×48` subtile light grid, and weather (incl. Level `121` blizzard) |
| [audio.md](audio.md) | reviewed | audio MPQ precedence (`d2Xtalk` > `d2speech`, `patch_d2` > `d2exp`/`d2sfx`), text-only `Sounds.txt` (`4 699 × 0x8E` B) & `SoundEnviron.txt` (`50 × 0x58` B) load (`sounds.bin` unread), hardcoded `SoundBuildPath` index bands, client-seed `SoundGroupPick` & 7 overlapping runs, `Priority + 80` u8 wrap (`255 → 79`), 16-channel mixer & eviction, `Falloff` + 2D `6 dB`/doubling rolloff + `±400` px pan + centibel boundary, `MonSounds` combat/footsteps, `SoundEnviron` ambient/event RNG & `75`-tick `MusicTick` hysteresis (`Block 1..3` resume, `introedit.wav`), C2S `0x3F`/S2C `0x2C`, and `g_NpcSpeechTable` / `g_SpeechTblPairs` (dead `a1npc..a5npc.txt`) |

Planned siblings in the Client band (not yet written; tracked on the [research map](../README.md#client-and-media-adr-0040-adr-0041)):

- `client/ui`, `client/tooltips`, `client/automap`, `client/prediction` ([plan 0080](../../plans/0080-client-ui-tooltips-automap-prediction.md))

## Data flow

```mermaid
flowchart LR
  str["data/strings +<br/>Woo! .tbl / .dc6"] --> fnt["client/fonts<br/>lookup, escapes, measure, wrap"]
  fnt --> ui["Downstream UI,<br/>tooltips & automap"]
  net["net/messages<br/>S2C 0x4C/4D/73/99/9A/A7..AA"] --> eff["client/effects<br/>5 Clt* tables + bit-21 local hash"]
  net --> ovl["client/overlays<br/>OverlayNode modes 0..9 + LightNode"]
  eff --> ovl
  cof["fmt:cof / cofbundle<br/>pal.pl2 + colour .dat"] --> comp["client/compositing<br/>COF caches, DirRemap, 16-layer walk"]
  ovl --> comp
  dt1["drlg/room-tiles +<br/>sim/frame ActClock"] --> ren["client/renderer<br/>projection, 8-pass DrawGrid, fade, 48x48 light"]
  comp --> ren
  ren --> drv["Engine draw boundary<br/>g_pGfxVtable (0x007C8CC0)"]
  fnt --> drv
  net --> aud["client/audio<br/>Sounds.txt, 16-ch mixer, 2D spatial, music &amp; speech"]
  aud --> snd["ADR-0041 buffer boundary<br/>SetVolume / SetPan / Play"]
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
- [C] **Dual COF caches, direction-major layer compositing and palette transforms.** `fn:sub_0046E740_UnitCofLoad@0x0046E740` routes players to unbundled `data:g_CharCofCache@0x007A8100` (loose `.cof` only) and monsters/objects to `data:g_ClientCofCache@0x007A78F0` (`cmncof_a1..a4/a6.d2` + loose fallback); `fn:sub_00600E20_DirRemap@0x00600E20` rounds `((facing + 32 ÷ D) × D ÷ 64) mod D`; `fn:sub_004DB110_CofOrderPtr@0x004DB110` walks direction-major back-to-front; `fn:PALETTE_LoadAct@0x004FB1E0` writes `peFlags = 0x05` onto `base_palette`; `fn:ITEMGFX_GetShiftMap@0x00600C20` rejects `gold`/`brown` (`3`/`4`) and `fn:ITEMGFX_PackShiftCode@0x0062A250` wraps type `8` mod 256; and `fn:sub_00466360_ClientMonCreate@0x00466360` clamps monster palshifts `>= 30` to `2`. (`run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals`; [compositing.md §§ A–F](compositing.md#a-cof-resolution-dual-512-bucket-caches-and-loose-cof-fallback))
- [I] **Software `.pl2` blend modes `0..7` and `RleBlit` quirks.** DirectDraw (`0x00511D70`) and GDI (`0x006C8250`) map modes `0..7` identically to `Pl2TableSet`, while `fn:sub_00608540_RleBlit@0x00608540` remaps literal pixel `0` and drops `shift` whenever both `light` and `blend` are non-null. ([compositing.md § D](compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit))
- [C] **Unit-attached `OverlayNode` lifecycle, cel frame counts and 50-tick state rotation.** `fn:sub_00470390_OverlayCreate@0x00470390` attaches `0xA8`-byte nodes to `UnitGfxData.overlayList`, takes `maxFrameFp` from `fn:sub_004DBE20_OverlayCelFrames@0x004DBE20` (`celFrames << 8`, ignoring `Overlay.Frames`), splits rendering around unit layers by `PreDraw`, enforces mode-6 `LoopWaitTime`, and rotates concurrent mode-8 states strictly upward in `stateId` every `50` ticks via `fn:sub_0046DF40_OverlayRotateState@0x0046DF40`. (`run:2026-12-20-client-visuals`; [overlays.md §§ A–C](overlays.md#a-overlay-creation-gating-positioning-and-dynamic-light))
- [I] **`Overlay.LocalBlood` dead-result bug and S2C `0xA7`–`0xAA` triggers.** `fn:sub_0046E300_UnitOverlayDraw@0x0046E300` discards `GetGreenBloodMap`'s return in `EAX` (`0x0046E514..0x0046E523`) and pushes `NULL`; S2C `0xA7`–`0xAA`, `States.cltactivefunc`/`cltendfunc`, `Missiles.ProgOverlay`, skills, objects and `itemgleam` drive all overlay creation. ([overlays.md §§ C–D](overlays.md#d-triggers-s2c-state-packets-0xa70xaa-missiles-skills-objects-and-items))
- [C] **Five `Clt*` dispatch tables and bit-21 local unit hash isolation.** `fn:sub_00466730_ClientUnitCreateLocal@0x00466730` allocates monotonic client GUIDs (`g_ClientLocalUnitIdSeq`, wrapping `0xFFFFFFFF → 0`) with `flags |= 0x600000`, and `fn:sub_00463A50_ClientUnitHashInsert@0x00463A50` partitions bit-21 `1` into `data:g_ClientLocalUnitHash@0x007A5270` and `0` into `data:g_ClientServerUnitHash@0x007A5E70` so cosmetic client missiles never collide with server unit IDs; `CltSkillDo` (`ItemCltEffect > 1`), `CltMissileDo` (no `NULL` check), `CltMissileHit` (`NULL` slot `11` skipped), `CltMissHit19Blizzard` (inclusive), `CltMissHit14FreezingArrow` (2-step LCG) and `CltMissHit01Explode` (`0x109`) are corroborated. (`run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`; [effects.md §§ A–D](effects.md#b-client-local-unit-id-allocation-bit-21-hash-partition-and-missile-creation))
- [C] **Complete `Clt*` stock coverage and RNG isolation.** All `51` `cltstfunc`, `87` skill + `6` state `g_CltSkillDoFuncs`, `1` `States.clteventfunc`, `65` `pCltDoFunc` and `46` `pCltHitFunc` stock IDs are indexed; every live dispatched unit has `pGame = 0` (`run:2026-12-20-client-visuals`) and the binary-wide call graph reaches `0` functions in D2Game (`0x0052E000..0x005FE000`). ([effects.md §§ A, E–H](effects.md#a-client-dispatch-architecture-and-rng-seed-isolation))
- [C] **Isometric world projection, 8-pass `WorldDraw`, fade snaps and `48×48` subtile light grid.** All 7 orthographic transforms, `ScreenToWorldPick`, `D3dPerspInit`/`D3dPerspProject`, `800×600` panel modes `0..3` (`pm == 3` skips `WorldDraw`), `g_CamY = isoY − H/2 + 16`, `DrawGrid` `(tx, ty − 1)` tile binning, 8-pass `WorldDraw` order, the single-pass bubble-sort bug in `fn:sub_0064C0C0_RoomUnitsSortByIsoY@0x0064C0C0`, DT1 `0x0400 → 5` snow footstep material, preset Pop roof/wall 2D snaps (`0x400`), `WallCutawayTest` (`g_WallCutawayRegionMode = 1`, strict `<`), `Levels` vs `ActClockTables` ambient, `item_lightradius`, and `LightOctDist`/`LightApplyCircle`/`LightGridAccum`/`LightGridSample` are corroborated. (`run:2026-12-20-renderer-emu`, `run:2026-12-20-renderer-live`; [renderer.md §§ A–E](renderer.md#a-backend-selection-and-abstract-blit-submission-boundary))
- [I] **Fullscreen 3D backends, `500 ms` fade ramps, LOS lighting and weather particles.** Fullscreen Direct3D (`6`) / Glide (`4`) selection (DirectDraw `3` unreachable from `GameMain`, OpenGL `5` `NULL`, `0x004065A9`), `640×480` mode `0`, trapezoidal screen shake, `3 000`-node pool cap, `DrawGridAdd*` tail-skip insertion, `Levels.DrawEdges`/`FloorFilter`/`LOSDraw`, animated lava (`+= 0x50` mod `numFrames << 8`), 3D `500 ms` alpha lerp, quest ambient overrides, dynamic/static LOS shadowcasting, 2D roof uniform-ambient fill, and weather particles (ignoring `Levels.IsInside` so Level `121` runs permanent 256-flake blizzard snow, `fn:sub_00473F50_WeatherUpdate@0x00473F50`) are read from the code. ([renderer.md §§ A–F](renderer.md#a-backend-selection-and-abstract-blit-submission-boundary))
- [C] **Text-only audio tables, 16-channel 2D spatial mixer, `MonSounds`, `SoundEnviron` music and NPC speech.** `fn:sub_00481950_SoundTablesLoad@0x00481950` parses `Sounds.txt` (`4 699 × 0x8E` B) and `SoundEnviron.txt` (`50 × 0x58` B) into BSS heap pointers (`sounds.bin` unread); `fn:sub_00482710_SoundBuildPath@0x00482710` selects `.wav` directories by hardcoded index bands (`len ≥ 80` fatal assert); `fn:sub_00482680_SoundGroupPick@0x00482680` steps `[g_ClientPlayer + 0x20]` with `gs ≤ 3` history shrink and bleeds across all `7` overlapping runs; `fn:sub_004B9A00_SoundPlay@0x004B9A00` wraps local-player `Priority + 80` mod `256` (`255 → 79`); `fn:sub_004DFB50_SoundChannelAlloc@0x004DFB50` ignores distance/time at eviction; `fn:sub_004DFC20_SoundChannelUpdateSpatial@0x004DFC20`, `fn:sub_00516830_Sound3DTo2DPanVol@0x00516830` (strict `d < 2.0`, `6 dB`/doubling, `dx = ±400` px pan) and `fn:sub_005165F0_SoundLinearToDb@0x005165F0` compute DirectSound centibels; `fn:sub_004E42E0_SoundEnvTick@0x004E42E0`, `fn:sub_004DCAA0_MusicTick@0x004DCAA0` (`75`-tick hysteresis, `Block 1..3`), `MonSounds` cues/footsteps, C2S `0x3F`→S2C `0x2C`→`PlrVoiceEvent`, `fn:sub_004E0590_SoundVariantPick@0x004E0590` and `fn:sub_004E0650_SpeechSoundFromTblKey@0x004E0650` are corroborated. (`run:2026-12-20-audio-emu`, `run:2026-12-20-audio-live`; [audio.md §§ A–F](audio.md#a-audio-mpq-precedence-text-only-table-load-and-wav-path-resolution))
- [I] **Unexercised audio branches, gameplay hooks and `.bik` boundary.** `d2Xtalk` (`3000`) > `d2speech` (`1000`) overlap on `ama_act4_free_izual.wav` (`fn:MPQ_OpenGameArchives@0x004FAEC0`), `SoundCacheTick`/`Evict`, `Compound`/`Defer Inst`/`Stop Inst`/`Duration`/`Tracking`, 3D/EAX modes, `MonSkillSoundById` `UMonSound` bypass (`fn:sub_004F4F40_MonSkillSoundById@0x004F4F40`), `ItemGetUseSound` `dropsound > 0` guard (`fn:sub_004C17F0_ItemGetUseSound@0x004C17F0`), `250`-tick day↔night crossfades, rain `64`, quest stingers, `g_MenuMusicTableExp` (`introedit.wav`), dead `a1npc..a5npc.txt`, and `fn:sub_00482EF0_PlayCinematic@0x00482EF0` `.bik` dispatch are read from the code. ([audio.md §§ A–F](audio.md#a-audio-mpq-precedence-text-only-table-load-and-wav-path-resolution))

## Glossary

Font metric tables, `KAMAP` font maps, string tables, COF descriptors, COF bundles, overlays and palette shift tables
are defined in [glossary.md](../../glossary.md) and the format docs ([font-tbl.md](../../formats/font-tbl.md),
[dc6.md](../../formats/dc6.md), [dcc.md](../../formats/dcc.md), [cof.md](../../formats/cof.md),
[cofbundle.md](../../formats/cofbundle.md), [palette.md](../../formats/palette.md),
[item-palette.md](../../formats/item-palette.md)).

## Open questions

- [L] **Hardware 3D/audio driver parity and unexercised client branches.** Direct3D/Glide hardware tinting, surface/texture/blend wrappers, DirectSound/waveOut/EAX mixing and RIFF/Bink codecs stay out of scope per [ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md) and [ADR-0041](../../adrs/0041-scope-audio-speech-and-fonts.md); `FONT_WrapText` continuation, `1ofN > 1` live overlays, `Overlay.LocalBlood = 1` under `Color.txt == '1'`, `.d2s` preview colour `+1` offset, unexercised `Clt*` catalogue bodies, live fullscreen 3D / `640×480` / shake / lava / LOS lighting / weather branches, and unexercised audio branches (`g_SoundCacheLimit` caller, 3D/EAX modes, `Compound`/`Defer Inst`, stingers, skill/missile/item/state hooks) remain inferred from code readings in [fonts.md](fonts.md#open-questions), [compositing.md](compositing.md#open-questions), [overlays.md](overlays.md#open-questions), [effects.md](effects.md#open-questions), [renderer.md](renderer.md#open-questions) and [audio.md](audio.md#open-questions).
- [L] **Planned Client band siblings.** `client/ui`, `client/tooltips`, `client/automap` and `client/prediction` are tracked in [plan 0080](../../plans/0080-client-ui-tooltips-automap-prediction.md) and not yet drafted.
