---
spec: client/overview
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [data/strings, anim/timing, items/properties, stats/states, skills/dispatch, skills/missiles, net/messages]
consumed_by: []
tags: {C: 14, I: 11, L: 1}
updated: 2026-12-20
---

# Client presentation, text layout, rendering, UI and audio

## Purpose

The Client band specifies how `Game.exe` turns loaded game data, assets and server-to-client messages
([net/messages](../net/messages.md)) into bitmap text layout, layered unit visuals, overlays, client-only
skill/missile effects, isometric world draw lists, UI panel states, tooltips, automap tiles, local movement
prediction and audio/speech playback.

Every subsystem is specified up to the **engine boundary** — positioned blit descriptors, palette-shift indices, raw
input events and sound-buffer dispatch ([ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md),
[ADR-0041](../../adrs/0041-scope-audio-speech-and-fonts.md)).
OS graphics and audio driver wrappers (Win32 windowing, GDI, DirectDraw, Direct3D, Glide, DirectSound),
`.wav` PCM/ADPCM codec internals, Bink/Smacker video streams (`d2video.mpq`, `d2xvideo.mpq`), wall-clock
vsync/sleep pacing, and online realm, account authentication and anti-cheat internals stay out of scope. This page is the band map;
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
| [tooltips.md](tooltips.md) | reviewed | bottom-up item & `SkillDesc` tooltip assembly matching `FONT_DrawText`'s upward newline step, quality colours & hardcoded orange override (Runes/Essences/Organs/Keys), signed `i16` `descpriority` ascending sort, downward `dgrp` scan, all `28` `descfunc` arms (`10/21/25/26` unused, buggy `25/26` `neg edi`, `12` empty on `1`, `15` extra `0` for `%%`, `28` same-class `+3` cap), signed `i16` `Skills.lvlmana`, duration/radius helpers, all `75` `descline` arms (`62` stock + `13` unused), and character-screen `descdam` (`1..24`) / `descatt` (`1..5`) |
| [automap.md](automap.md) | reviewed | `AutoMap.txt` (`3 286` rows) linear scan per `levelType` with `0xFF` wildcards and dedicated static client RNG (0x00744504; stepped even when `nCels == 1`), `MacroTileToIsoPx / 10` (`orient >= 16` `y += 24`), static unit `(+1, -3)` offset, `20`-byte AVL tree with `49`-pair cel-group dedup, `.map` 4-slot ring & `.ma0`–`.ma3` `u32[100]` + `32` B chained headers (`list0..3`, `list2` gated on `act_misc_seed`), octagonal `> 79` reveal, dynamic markers, zoom/scroll/fade and HUD overlay |
| [ui.md](ui.md) | reviewed | all `38` panels (`0x00..0x25`, `5` dormant slots) & `38 × 38` mutual-exclusion matrix, `UiSetState` viewport shift & `UiCloseAll` (`UiOnPanelClose(0x21)` closing `0x15`), `g_InvResSet` (`640×480` vs `800×600`), HUD Life/Mana orbs, Stamina bar (`UNIT_HasStateFlag(0x18)` `stambarblue`), XP bar (`>> 7` at `0x0226B902`), belt hit-test & hotkeys `1..4` (`BeltClick`), inventory/click-to-C2S routing (`50/200` ms throttle), and `KeymapInit` rejecting MPQ v36 `default.key` for compiled-in v37 (`57` actions, mouse codes `0x0100..0x0104`, Classic Hotkey `9` quirk) |
| [prediction.md](prediction.md) | reviewed | `40` ms (`25` Hz) client tick loop & MP `ClientSkipCapFromFps`, single-player direct server-`Path` mirror (`ClientMirrorServerUnit`), shared `PathStep` (`g_CltStepFactor = 0`), no local stamina drain, local linear missile frame-1 double-step, `S2C 0x18`/`0x95`/`0x96` bit unpacking & asymmetric `DecodeVel8` (`0x80 → +128`), `ClientPosReconcile` (no smooth interpolation, ping-scaled Chebyshev thresholds, strict `distSq < 100` lookahead, local `C2S 0x5F`), and `S2C 0x15` unconditional hard teleport + `500` ms black fade-in |

## Data flow

```mermaid
flowchart LR
  str["data/strings +<br/>Woo! .tbl / .dc6"] --> fnt["client/fonts<br/>lookup, escapes, measure, wrap"]
  fnt --> tt["client/tooltips<br/>descfunc 1..28, SkillDesc 1..75"]
  fnt --> am["client/automap<br/>AutoMap.txt, AVL, .ma0-.ma3"]
  tt --> ui["client/ui<br/>38 panels, HUD, keymap, C2S"]
  am --> ui
  net["net/messages<br/>S2C 0x15/18/4C/4D/95/96/A7..AA"] --> pred["client/prediction<br/>25 Hz step, DecodeVel8, reconcile"]
  net --> eff["client/effects<br/>5 Clt* tables + bit-21 local hash"]
  net --> ovl["client/overlays<br/>OverlayNode modes 0..9 + LightNode"]
  eff --> ovl
  cof["COF / COF bundle<br/>pal.pl2 + colour .dat"] --> comp["client/compositing<br/>COF caches, DirRemap, 16-layer walk"]
  ovl --> comp
  dt1["drlg/room-tiles +<br/>sim/frame ActClock"] --> ren["client/renderer<br/>projection, 8-pass DrawGrid, fade, 48x48 light"]
  dt1 --> am
  pred --> ren
  comp --> ren
  ren --> drv["Engine draw boundary<br/>g_pGfxVtable"]
  ui --> drv
  fnt --> drv
  net --> aud["client/audio<br/>Sounds.txt, 16-ch mixer, 2D spatial, music &amp; speech"]
  aud --> snd["Audio buffer boundary<br/>SetVolume / SetPan / Play"]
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
  ANSI↔UTF-16 converters reading `pairs`/`indices` (0x00527B00..0x00527CA0) have zero callers. ([fonts.md § H](fonts.md#h-defaultmap-kamap-loading-and-dead-converters))
- [C] **Dual COF caches, direction-major layer compositing and palette transforms.** `fn:sub_0046E740_UnitCofLoad@0x0046E740` routes players to unbundled `data:g_CharCofCache@0x007A8100` (loose `.cof` only) and monsters/objects to `data:g_ClientCofCache@0x007A78F0` (`cmncof_a1..a4/a6.d2` + loose fallback); `fn:sub_00600E20_DirRemap@0x00600E20` rounds `((facing + 32 ÷ D) × D ÷ 64) mod D`; `fn:sub_004DB110_CofOrderPtr@0x004DB110` walks direction-major back-to-front; `fn:PALETTE_LoadAct@0x004FB1E0` writes `peFlags = 0x05` onto `base_palette`; `fn:ITEMGFX_GetShiftMap@0x00600C20` rejects `gold`/`brown` (`3`/`4`) and `fn:ITEMGFX_PackShiftCode@0x0062A250` wraps type `8` mod 256; and `fn:sub_00466360_ClientMonCreate@0x00466360` clamps monster palshifts `>= 30` to `2`. (`run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals`; [compositing.md §§ A–F](compositing.md#a-cof-resolution-dual-512-bucket-caches-and-loose-cof-fallback))
- [I] **Software `.pl2` blend modes `0..7` and `RleBlit` quirks.** DirectDraw (`0x00511D70`) and GDI (`0x006C8250`) map modes `0..7` identically to `Pl2TableSet`, while `fn:sub_00608540_RleBlit@0x00608540` remaps literal pixel `0` and drops `shift` whenever both `light` and `blend` are non-null. ([compositing.md § D](compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit))
- [C] **Unit-attached `OverlayNode` lifecycle, cel frame counts and 50-tick state rotation.** `fn:sub_00470390_OverlayCreate@0x00470390` attaches `0xA8`-byte nodes to `UnitGfxData.overlayList`, takes `maxFrameFp` from `fn:sub_004DBE20_OverlayCelFrames@0x004DBE20` (`celFrames << 8`, ignoring `Overlay.Frames`), splits rendering around unit layers by `PreDraw`, enforces mode-6 `LoopWaitTime`, and rotates concurrent mode-8 states strictly upward in `stateId` every `50` ticks via `fn:sub_0046DF40_OverlayRotateState@0x0046DF40`. (`run:2026-12-20-client-visuals`; [overlays.md §§ A–C](overlays.md#a-overlay-creation-gating-positioning-and-dynamic-light))
- [I] **`Overlay.LocalBlood` dead-result bug and S2C `0xA7`–`0xAA` triggers.** `fn:sub_0046E300_UnitOverlayDraw@0x0046E300` discards `GetGreenBloodMap`'s return in `EAX` (0x0046E514..0x0046E523) and pushes `NULL`; S2C `0xA7`–`0xAA`, `States.cltactivefunc`/`cltendfunc`, `Missiles.ProgOverlay`, skills, objects and `itemgleam` drive all overlay creation. ([overlays.md §§ C–D](overlays.md#d-triggers-s2c-state-packets-0xa70xaa-missiles-skills-objects-and-items))
- [C] **Five `Clt*` dispatch tables and bit-21 local unit hash isolation.** `fn:sub_00466730_ClientUnitCreateLocal@0x00466730` allocates monotonic client GUIDs (`g_ClientLocalUnitIdSeq`, wrapping `0xFFFFFFFF → 0`) with `flags` bits 21–22 set, and `fn:sub_00463A50_ClientUnitHashInsert@0x00463A50` partitions bit-21 `1` into `data:g_ClientLocalUnitHash@0x007A5270` and `0` into `data:g_ClientServerUnitHash@0x007A5E70` so cosmetic client missiles never collide with server unit IDs; `CltSkillDo` (`ItemCltEffect > 1`), `CltMissileDo` (no `NULL` check), `CltMissileHit` (`NULL` slot `11` skipped), `CltMissHit19Blizzard` (inclusive), `CltMissHit14FreezingArrow` (2-step LCG) and `CltMissHit01Explode` (`0x109`) are corroborated. (`run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`; [effects.md §§ A–D](effects.md#b-client-local-unit-id-allocation-bit-21-hash-partition-and-missile-creation))
- [C] **Complete `Clt*` stock coverage and RNG isolation.** All `51` `cltstfunc`, `87` skill + `6` state `g_CltSkillDoFuncs`, `1` `States.clteventfunc`, `65` `pCltDoFunc` and `46` `pCltHitFunc` stock IDs are indexed; every live dispatched unit has `pGame = 0` (`run:2026-12-20-client-visuals`) and the binary-wide call graph reaches `0` functions in D2Game (0x0052E000..0x005FE000). ([effects.md §§ A, E–H](effects.md#a-client-dispatch-architecture-and-rng-seed-isolation))
- [C] **Isometric world projection, 8-pass `WorldDraw`, fade snaps and `48×48` subtile light grid.** All 7 orthographic transforms, `ScreenToWorldPick`, `D3dPerspInit`/`D3dPerspProject`, `800×600` panel modes `0..3` (`pm == 3` skips `WorldDraw`), `g_CamY = isoY − H/2 + 16`, `DrawGrid` `(tx, ty − 1)` tile binning, 8-pass `WorldDraw` order, the single-pass bubble-sort bug in `fn:sub_0064C0C0_RoomUnitsSortByIsoY@0x0064C0C0`, DT1 `0x0400 → 5` snow footstep material, preset Pop roof/wall 2D snaps (`0x400`), `WallCutawayTest` (`g_WallCutawayRegionMode = 1`, strict `<`), `Levels` vs `ActClockTables` ambient, `item_lightradius`, and `LightOctDist`/`LightApplyCircle`/`LightGridAccum`/`LightGridSample` are corroborated. (`run:2026-12-20-renderer-emu`, `run:2026-12-20-renderer-live`; [renderer.md §§ A–E](renderer.md#a-backend-selection-and-abstract-blit-submission-boundary))
- [I] **Fullscreen 3D backends, `500 ms` fade ramps, LOS lighting and weather particles.** Fullscreen Direct3D (`6`) / Glide (`4`) selection (DirectDraw `3` unreachable from `GameMain`, OpenGL `5` `NULL`, `0x004065A9`), `640×480` mode `0`, trapezoidal screen shake, `3 000`-node pool cap, `DrawGridAdd*` tail-skip insertion, `Levels.DrawEdges`/`FloorFilter`/`LOSDraw`, animated lava (`+= 0x50` mod `numFrames << 8`), 3D `500 ms` alpha lerp, quest ambient overrides, dynamic/static LOS shadowcasting, 2D roof uniform-ambient fill, and weather particles (ignoring `Levels.IsInside` so Level `121` runs permanent 256-flake blizzard snow, `fn:sub_00473F50_WeatherUpdate@0x00473F50`) are read from the code. ([renderer.md §§ A–F](renderer.md#a-backend-selection-and-abstract-blit-submission-boundary))
- [C] **Text-only audio tables, 16-channel 2D spatial mixer, `MonSounds`, `SoundEnviron` music and NPC speech.** `fn:sub_00481950_SoundTablesLoad@0x00481950` parses `Sounds.txt` (`4 699 × 0x8E` B) and `SoundEnviron.txt` (`50 × 0x58` B) into BSS heap pointers (`sounds.bin` unread); `fn:sub_00482710_SoundBuildPath@0x00482710` selects `.wav` directories by hardcoded index bands (`len ≥ 80` fatal assert); `fn:sub_00482680_SoundGroupPick@0x00482680` steps `[g_ClientPlayer + 0x20]` with `gs ≤ 3` history shrink and bleeds across all `7` overlapping runs; `fn:sub_004B9A00_SoundPlay@0x004B9A00` wraps local-player `Priority + 80` mod `256` (`255 → 79`); `fn:sub_004DFB50_SoundChannelAlloc@0x004DFB50` ignores distance/time at eviction; `fn:sub_004DFC20_SoundChannelUpdateSpatial@0x004DFC20`, `fn:sub_00516830_Sound3DTo2DPanVol@0x00516830` (strict `d < 2.0`, `6 dB`/doubling, `dx = ±400` px pan) and `fn:sub_005165F0_SoundLinearToDb@0x005165F0` compute DirectSound centibels; `fn:sub_004E42E0_SoundEnvTick@0x004E42E0`, `fn:sub_004DCAA0_MusicTick@0x004DCAA0` (`75`-tick hysteresis, `Block 1..3`), `MonSounds` cues/footsteps, C2S `0x3F`→S2C `0x2C`→`PlrVoiceEvent`, `fn:sub_004E0590_SoundVariantPick@0x004E0590` and `fn:sub_004E0650_SpeechSoundFromTblKey@0x004E0650` are corroborated. (`run:2026-12-20-audio-emu`, `run:2026-12-20-audio-live`; [audio.md §§ A–F](audio.md#a-audio-mpq-precedence-text-only-table-load-and-wav-path-resolution))
- [I] **Unexercised audio branches, gameplay hooks and `.bik` boundary.** `d2Xtalk` (`3000`) > `d2speech` (`1000`) overlap on `ama_act4_free_izual.wav` (`fn:MPQ_OpenGameArchives@0x004FAEC0`), `SoundCacheTick`/`Evict`, `Compound`/`Defer Inst`/`Stop Inst`/`Duration`/`Tracking`, 3D/EAX modes, `MonSkillSoundById` `UMonSound` bypass (`fn:sub_004F4F40_MonSkillSoundById@0x004F4F40`), `ItemGetUseSound` `dropsound > 0` guard (`fn:sub_004C17F0_ItemGetUseSound@0x004C17F0`), `250`-tick day↔night crossfades, rain `64`, quest stingers, `g_MenuMusicTableExp` (`introedit.wav`), dead `a1npc..a5npc.txt`, and `fn:sub_00482EF0_PlayCinematic@0x00482EF0` `.bik` dispatch are read from the code. ([audio.md §§ A–F](audio.md#a-audio-mpq-precedence-text-only-table-load-and-wav-path-resolution))
- [C] **Bottom-up item & `SkillDesc` tooltips.** `fn:ITEMDESC_BuildHoverTooltip@0x0048DD90` and `fn:SKILLDESC_BuildTreeTooltip@0x004EEF00` append bottom-up; `fn:ITEMSTATCOST_DescPriorityCmp@0x006379D0` sorts signed `i16` ascending; `fn:ITEMDESC_CheckDescGroup@0x004E4CE0` scans downward; `10` `descfunc` arms (incl. `15` dummy `0` for `fn:UNICODE_Sprintf@0x005269D0` `%%`), `STAT_ByTimeValue` unpack, signed `i16` `Skills.lvlmana` (`Teleport = -1`), duration/radius helpers, `20` live `descline` IDs and `descatt` `1..5` dispatch are corroborated. (`run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`; [tooltips.md §§ A–E](tooltips.md#a-bottom-up-item-tooltip-assembly-and-quality-colours))
- [I] **Unexercised tooltip formatters and builders.** The `18` `descfunc` arms outside `{1, 2, 3, 4, 6, 13, 14, 15, 19, 24}` (incl. unused `10/21/25/26`, buggy `25/26` `neg edi`, `12` empty on `1`, `28` same-class `+3` cap in `fn:ITEMDESC_FormatStat@0x004E4D80`), hardcoded orange overrides (`0x0048E960`), gamble/speedbar builders (`fn:ITEMDESC_BuildGambleTooltip@0x0048DB80`, `fn:SKILLDESC_BuildSpeedbarTooltip@0x004EF410`), `56` unexercised `descline` bodies (`fn:SKILLDESC_FormatDescLine@0x004EDEA0`), and `descdam` `1..24` / `descatt` `1..5` bodies are read from the code. ([tooltips.md §§ A, C–E](tooltips.md#c-all-28-itemstatcost-descfunc-arms-128))
- [C] **`AutoMap.txt` matching, AVL trees, `.map`/`.ma0`–`.ma3` and octagonal reveal.** `fn:sub_0061FFF0_AutomapCellFind@0x0061FFF0` scans per `levelType` with `0xFF` wildcards and steps the dedicated static automap RNG (0x00744504) even when `nCels == 1`; `fn:sub_00457CF0_AutomapTileAdd@0x00457CF0` divides `MacroTileToIsoPx` by `10` (`orient >= 16` `y += 24`); `fn:AUTOMAP_InsertCell@0x00457B00` balances AVL trees with `49`-pair cel-group dedup; `2 291/2 291` `.ma0` persisted cells and `fn:AUTOMAP_TickReveal@0x00459020` octagonal `> 79` distance are corroborated. (`run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`; [automap.md §§ A–D](automap.md#a-automaptxt-loading-and-tile-to-cel-matching))
- [I] **Unexercised automap persistence and draw branches.** `fn:AUTOMAP_AddUnitMarker@0x00457E80` `list2` `(+1, -3)` offset, `.map` 4-slot eviction, chained `next_block_offset != 0` appends, `act_misc_seed` mismatch `list2` skip, town panorama `list3` extras, and live dynamic marker/fade/HUD rendering are read from the code. ([automap.md §§ B–D](automap.md#c-map-4-slot-directory-and-ma0ma3-chained-incremental-persistence))
- [C] **`38`-panel UI matrix, HUD gauges and v37 keymap.** `fn:sub_00453910_UiCanOpenPanel@0x00453910`, `fn:sub_00455F20_UiSetState@0x00455F20`, `fn:sub_0045AEA0_ViewportSetPanelMode@0x0045AEA0`, `fn:sub_00454880_UiGetWorldViewRect@0x00454880`, `fn:sub_00456300_UiCloseAll@0x00456300` (`UiOnPanelClose(0x21)` closing `0x15`), HUD Life/Mana/Stamina (`stambarblue` flag `0x18`)/XP (`>> 7` at `0x0226B902`), `fn:sub_004987E0_BeltHitTest@0x004987E0`, `fn:sub_00498A90_BeltClick@0x00498A90`, and `fn:sub_0046AAE0_KeymapInit@0x0046AAE0` (rejecting MPQ v36 `default.key` for compiled-in v37) are corroborated. (`run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`; [ui.md §§ A–D](ui.md#a-all-38-ui-panels-0x000x25-mutual-exclusion-matrix-and-viewport-shift))
- [I] **Unexercised UI and keymap branches.** `fn:sub_00496DD0_HudSmoothStat@0x00496DD0` smoothing, `640×480` set `0`, `100` ms ESC/Chat cooldown, cursor warp, `fn:sub_00478350_ClientSendPacket@0x00478350` `50`/`200` ms throttle, wheel right-hand-only cycling, and Classic Skill Hotkey `9` (`0x00468B20`) are read from the code. ([ui.md §§ A–D](ui.md#b-hud-orbs-stamina-bar-xp-bar-belt-and-skill-speed-bar))
- [C] **Client prediction, `DecodeVel8` and non-interpolated reconciliation.** `40` ms (`25` Hz) cadence, `fn:sub_0044CCA0_ClientSkipCapFromFps@0x0044CCA0`, single-player `fn:sub_00465070_ClientMirrorServerUnit@0x00465070`, `fn:sub_004D30C0_CltMissDo01Linear@0x004D30C0` frame-1 double-step, `S2C 0x18`/`0x95`/`0x96` unpacking (`DecodeVel8` `0x80 → +128`), `fn:sub_004804E0_ClientPosReconcile@0x004804E0` (no smooth interpolation, ping-scaled Chebyshev thresholds, strict `distSq < 100` lookahead, local `C2S 0x5F`), and `fn:sub_0045D160_CltPkt15Reassign@0x0045D160` hard teleport + `500` ms fade-in are corroborated. (`run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`; [prediction.md §§ A–C](prediction.md#a-25-hz-tick-loop-single-player-server-mirror-local-stepping-and-missiles))
- [I] **Unexercised client prediction branches.** `fn:sub_00463260_ClientCheckStaminaRun@0x00463260` (no local stamina drain), `fn:sub_00460F10_ClientPlayerUnstuck@0x00460F10`, live multiplayer `C2S 0x5F` / remote-snap / off-screen fallthrough, and `fn:sub_0044CCE0_ClientAdvanceTimer@0x0044CCE0` are read from the code. ([prediction.md §§ A, C](prediction.md#a-25-hz-tick-loop-single-player-server-mirror-local-stepping-and-missiles))

## Glossary

Font metric tables, `KAMAP` font maps, string tables, COF descriptors, COF bundles, overlays and palette shift tables
are defined in [glossary.md](../../glossary.md) and the format docs ([font-tbl.md](../../formats/font-tbl.md),
[dc6.md](../../formats/dc6.md), [dcc.md](../../formats/dcc.md), [cof.md](../../formats/cof.md),
[cofbundle.md](../../formats/cofbundle.md), [palette.md](../../formats/palette.md),
[item-palette.md](../../formats/item-palette.md)).

## Open questions

- [L] **Hardware 3D/audio driver parity and unexercised client branches.** Direct3D/Glide hardware tinting, surface/texture/blend wrappers, DirectSound/waveOut/EAX mixing and RIFF/Bink codecs stay out of scope per [ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md) and [ADR-0041](../../adrs/0041-scope-audio-speech-and-fonts.md); unexercised branches remain inferred from code readings in [fonts.md](fonts.md#open-questions), [compositing.md](compositing.md#open-questions), [overlays.md](overlays.md#open-questions), [effects.md](effects.md#open-questions), [renderer.md](renderer.md#open-questions), [audio.md](audio.md#open-questions), [tooltips.md](tooltips.md#open-questions), [automap.md](automap.md#open-questions), [ui.md](ui.md#open-questions) and [prediction.md](prediction.md#open-questions).
