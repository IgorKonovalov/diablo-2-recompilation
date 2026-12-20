# 0079 — Isometric world renderer, camera projection, painter's draw order, wall fade and subtile lighting

> **Status:** done (closed 2026-12-20; Tier A review of `lane/s79p4` accepted with 0 fixes)
> **Created:** 2026-12-20
> **Owner skill(s):** human (Phase 0, covered by ADR-0040), archivist (Phase 1), reverser (Phases 2 and 3), spec-writer (Phase 4)
> **Related ADRs:** [0001-target-toolchain-evidence-sources](../../adrs/0001-target-toolchain-evidence-sources.md), [0003-runtime-experiments](../../adrs/0003-runtime-experiments.md), [0005-presentation-formats-tools-only](../../adrs/0005-presentation-formats-tools-only.md), [0015-emulated-reproduction](../../adrs/0015-emulated-reproduction.md), [0040-scope-client-presentation-rendering-ui](../../adrs/0040-scope-client-presentation-rendering-ui.md)

## TL;DR

Given active rooms of DT1 tiles and positioned units, items, missiles and overlays, how does the client project world subtile coordinates to screen pixels, walk visible rooms, sort floors, shadows, lower walls, units, upper walls and roofs so nothing clips in the wrong order, fade occluding walls and roofs around the player, accumulate subtile light radii with the act light clock, and emit positioned blits to the graphics backend? Under [ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md), this plan documents the remaining render-facing DT1/LvlTypes/Levels fields, decompiles and emulates the isometric projection, draw-list sorter, wall/roof fade and light-grid builders up to the driver blit boundary, corroborates draw order and light grids via client gdb capture, and delivers `docs/specs/client/renderer.md` (row `client/renderer`) plus the world-rendering half of `docs/wiki/visuals.md`.

## Context

- **What already exists:**
  - [`drlg/room-tiles`](../../specs/drlg/room-tiles.md) and [`drlg/overview`](../../specs/drlg/README.md): room tile grids, DT1 tile resolution, orientation codes (`0..19`), and bit `0x400` noted as the client wall-fade mark.
  - [`sim/frame`](../../specs/sim/frame.md) § G1 and [`ActClockTables.md`](../../tables/ActClockTables.md): the act ambient light clock's 3 image tables, server period and S2C broadcast.
  - [`dt1.md`](../../formats/dt1.md), [`ds1.md`](../../formats/ds1.md) and [`palette.md`](../../formats/palette.md): DT1 block pixel decoders (`tools/dt1.py`), tile/subtile headers and act palettes.
- **Recommended dependency:** run Phase 4 after (or alongside) [plan 0078](0078-client-visuals-cof-overlays-palettes.md) Phase 2a so unit sprite pivot offsets and `.pl2` shade rows link directly into `client/compositing`.
- **Engine boundary ([ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md)):** stops at the renderer's abstract blit submission table (GDI/DirectDraw/Glide function-pointer vtable), specifying screen `(x, y)`, source cel/block, clip rect, blend mode and `.pl2` light/tint row, not DirectDraw surface locking or Glide texture uploads.
- **Research-map row & wiki owner:** adds row `client/renderer` under the Client band in [`docs/specs/README.md`](../../specs/README.md); wiki owner is `docs/wiki/visuals.md`.
- **Resources & budget:** `0` slots in Phases 1–2 (`≤1` headless Ghidra `-Xmx3G` in Phase 2); `1` harness slot (`slot 1`) in Phase 3.

## Phases

### Phase 1 — Render-facing DT1, `Levels` and `LvlTypes` column survey
- **Owner skill:** archivist (no Ghidra, no slot)
- **What:** survey DT1 tile header fields used only by the client renderer (`RoofHeight`, orientation sort categories, isometric vs RLE block sub-grid coordinates, animated tile `Rarity`/frame fields) and client lighting/environment columns in [`Levels.md`](../../tables/Levels.md) (`Intensity`, `Red`, `Green`, `Blue`, `Portal`, `Vis`, `LOSDraw`, weather/rain columns) and [`LvlTypes.md`](../../tables/LvlTypes.md).
- **Outputs:** `docs/formats/dt1.md`, `docs/tables/Levels.md`, `docs/tables/LvlTypes.md`, `tools/dt1.py` (if new survey counters are added).
- **Done when:** every render-facing column of `Levels`, `LvlTypes` and the `DT1` tile header is tabulated with stock value ranges (`[C]`) and `python3 -I tools/gate.py` is green.

### Phase 2 — Static reading and emulation: projection, room/unit draw order, wall/roof fade and lighting
- **Owner skill:** reverser (static + p-code emulation under [ADR-0015](../../adrs/0015-emulated-reproduction.md); one `workspace/ghidra-<tag>` `-Xmx3G`, no slot)
- **What:** locate the renderer vtable boundary and trace:
  1. **Coordinate projection & viewport:** world subtile `(sx, sy)` and fractional path offset (`+0x00`/`+0x04` 16.16 fixed-point) to isometric screen `(px, py)`, resolution modes (`640×480` vs `800×600`), panel viewport shift when left/right UI panels open, and screen-shake offsets.
  2. **Visible-room frustum & painter's draw passes:** room culling, floor pass (including animated lava/water tile stepping), shadow pass (tile shadows + projected unit/object shadows), wall/unit interleaved diagonal scan (tie-breaking between lower walls, upper walls, special tiles, corpses, ground items, objects, monsters, players, missiles and `PreDraw`/post-draw overlays), and roof pass.
  3. **Wall and roof fade:** how the client marks and fades roofs when the player enters an indoor enclosure and fades occluding walls (`0x400` and alpha/translucency `.pl2` lookup).
  4. **Subtile light grid & act tint:** light-source collection (player `item_light` stat, monster/missile/object lights, act clock ambient intensity and RGB), per-subtile falloff/clamping math, `.pl2` shade-level vs RGB-tint mode (2D paletted vs tinted path), and client weather particles (rain/snow).
- **Outputs:** `docs/findings/client/0007-isometric-projection-and-draw-order.md`, `docs/findings/client/0008-wall-fade-and-lighting.md`, `docs/findings/client/experiments.md`, `re/symbols.csv`.
- **Done when:**
  - coordinate projection, diagonal draw-key comparison and subtile light-falloff accumulation are corroborated `[C]` under p-code emulation against `tools/renderer_model.py`;
  - every draw pass, tie-break rule, roof/wall fade transition and weather particle loop is anchored in `re/symbols.csv`;
  - `python3 -I tools/gate.py` is green.

### Phase 3 — Client harness draw-order and light-grid verification
- **Owner skill:** reverser (harness, slot 1)
- **What:** run short scripted client gdb captures on slot 1 (indoor roofed building in Act I town, doorway wall-fade crossing, dark dungeon with light-radius gear, and outdoor Act I daylight clock) logging the renderer's per-frame blit submission order, roof/wall fade flags and subtile light values around the player, and verify against `tools/renderer_model.py`.
- **Outputs:** raises in `docs/findings/client/0007` and `0008`, `docs/findings/client/experiments.md` (`run:...`), `tools/renderer_model.py`.
- **Done when:** `tools/renderer_model.py` reproduces logged world-to-screen coordinates, pass/sort order, roof/wall fade transitions and subtile light levels with `0` mismatches (`[C]`), and slot 1 is stopped and saves restored.

### Phase 4 — Spec (`client/renderer`), quirks harvest and wiki update
- **Owner skill:** spec-writer (no Ghidra, no slot)
- **What:** write `docs/specs/client/renderer.md`, update `docs/specs/client/README.md`, `docs/specs/quirks/README.md`, `docs/specs/README.md` and `README.md`, and add the World Rendering, Roofs/Wall Fade and Lighting sections to `docs/wiki/visuals.md`.
- **Outputs:** `docs/specs/client/renderer.md`, `docs/specs/client/README.md`, `docs/specs/quirks/README.md`, `docs/specs/README.md`, `docs/wiki/visuals.md`, `README.md`.
- **Done when:**
  - a reimplementer can project coordinates, sort every tile and unit pass, fade roofs/walls and shade subtiles identically to 1.14d from `client/renderer.md` + `client/compositing.md` + `dt1.md` + `palette.md` alone;
  - `tools/quirks.py check` and `tools/gate.py` are green (`0` errors, `W4` `0` warnings), and a **Tier A review** accepts it.

## Open questions

- How perspective mode (if still present in 1.14d's software/DirectDraw vs Glide vtable paths) warp-projects coordinates vs standard orthographic isometric projection, and which renderer backend `Game.exe` selects by default under `-w` vs fullscreen (`[I]`/`[C]` settled in Phase 2).
- How multi-tile units and large bosses (`SizeX = 3`) anchor their sort key relative to subtile boundaries so they do not pop through diagonal walls.

## Implementation log

_(lanes append dated entries as phases land: what was found, the confidence reached, surprises)_

### 2026-12-20 — Phase 1: render-facing DT1, Levels and LvlTypes survey (lane/a79p1, archivist)

- **Produced:**
  - Added non-breaking `render-survey` subcommand to `tools/dt1.py` (existing `survey`, `subtiles`, `render`, `dump`, `ds1keys` and `lvltypes` subcommands unchanged; `tools/gate.py` untouched).
  - Documented `[C]` render-facing DT1 tile header and block geometry statistics in [`docs/formats/dt1.md`](../../formats/dt1.md#render-facing-tile-header-survey-plan-0079-phase-1) (and corrected two earlier prose inaccuracies: orientation 15 roofs also have fixed `width = 160, height = −128`, and both floor `0` and roof `15` tiles use `0x0001`/`0x2005` blocks while `0x1001` occurs only on orientations `1..14` and `16..19`).
  - Documented `[C]` render, lighting and weather column distributions across all 137 rows of `Levels.txt`/`levels.bin`/`leveldefs.bin` (`0` `.txt`/`.bin` mismatches) in [`docs/tables/Levels.md`](../../tables/Levels.md#render-lighting-and-weather-columns-plan-0079-phase-1).
  - Documented `[C]` DT1 slot totals, per-type counts, gaps, sharing and unreferenced files across all 36 rows of `LvlTypes.txt`/`lvltypes.bin` (`0` mismatches, `0` missing files) in [`docs/tables/LvlTypes.md`](../../tables/LvlTypes.md#dt1-slot-and-sharing-survey-plan-0079-phase-1).
- **Confidence reached:** `[C]` for every stock data count, range, block bound and `.txt`/`.bin` parity check; unanchored client renderer semantics remain `[L]` (or `[I]` where already anchored by `drlg/0001` or `quests/0002`) for Phase 2.
- **Surprises / handoff notes for Phase 2:**
  - `DT1` `roof_height` is strictly positive (`80..240`) on all 638 `LvlTypes`-referenced orientation-15 roof tiles; both the 26 zero-height tiles (`expansion/town/buildings.dt1`) and the `−9160` outlier (`expansion/siege/temptile.dt1`) live in unreferenced DT1s.
  - `DT1` `animated = 1` (80 tiles) lives exclusively in `act4/lava/floor.dt1` as 8 keys × 10 tiles with contiguous `rarity` `0..9`; `animated = 4` (bit 2 of `+0x07` / bit 10 of u16 `+0x06`, 181 tiles) lives exclusively in `expansion/siege/snow.dt1` (135) and `expansion/siege/cliff.dt1` (46) with `rarity` in `{0, 1, 2, 4, 6}` — Phase 2 should check what bit 10 drives.
  - `DT1` lower-wall orientations `16..19` (144 tiles) are the only orientations whose `0x1001` blocks extend to positive `y` (`−96..864`) below the tile origin.
  - `Levels` `Red == Green == Blue` in every row: `(0, 0, 0)` on 37 outdoor levels (all `Intensity = 0`, `IsInside = 0`) and `(255, 255, 255)` on 100 levels (all 89 `IsInside = 1` levels plus 11 `IsInside = 0` Act IV / Act V Hell / Pandemonium levels that all carry non-zero `Intensity`). `Rain = 1` includes one `IsInside = 1` level (`121`, `Act 5 - Temple Entrance`).
  - `LvlTypes` type `21` (`Act 3 - Jungle`) duplicates `act3/docktown/bridge.dt1` at `File 1` and `File 9` (the only intra-type duplicate); 11 `.dt1` files are shared across acts (all between Act IV types `27`/`28` and Act V type `35`).

### 2026-12-20 — Phase 2: isometric projection, draw order, wall/roof fade, lighting and weather (lane/r79p2, reverser)

- **Produced:**
  - [`docs/findings/client/0007-isometric-projection-and-draw-order.md`](../../findings/client/0007-isometric-projection-and-draw-order.md): backend dispatch and abstract driver vtable boundary (`data:g_pGfxVtable@0x007C8CC0`), isometric coordinate projection & inverse pick (including active Glide/Direct3D 30° perspective warp), resolution/panel-shift/camera-lerp/screen-shake viewport math, visible-room culling and 4-pass painter's order (floors + animated lava + `animated = 4` material bit, shadows, interleaved lower-wall/unit/upper-wall scan with multi-tile/flat-unit rules, and roofs).
  - [`docs/findings/client/0008-wall-fade-and-lighting.md`](../../findings/client/0008-wall-fade-and-lighting.md): preset Pop indoor roof fade (`0xFF ↔ 0x00`), wall cutaway (`0x400` / `LogicRegion`, `0xFF ↔ 0x80`), 48×48 subtile light grid (octagonal distance, linear falloff, intensity-weighted RGB blending, `quality = 0` caps, ambient + `ActClockTables`, `.pl2` vs RGB-tint split), and client rain/snow weather particle loop.
  - `re/types/client_renderer.h`: recovered layouts (`D2ViewportState`, `D2DrawTile`, `D2LightNode`, `D2LightGridCell`, `D2WeatherParticle`, `D2GfxDrvVtable`, `D2RoomTileGrid`).
  - `tools/renderer_model.py` + `run:2026-12-20-renderer-emu` in [`docs/findings/client/experiments.md`](../../findings/client/experiments.md): ADR-0015 p-code emulation (`386/386` matches, `0` mismatches, `0` untraced reads/writes, `11/11` negative controls, `6/6` `manifest.sha256` OK).
  - `re/symbols.csv`: added `123` new `client/renderer` symbols (all at confidence `I`; 16 existing reviewed symbols preserved verbatim).
- **Confidence reached:** `[C]` (ADR-0015 p-code emulation) for all 7 isometric projection/inverse helpers, screen-to-world pick, D3D perspective table + warp, per-room unit draw-list sort, floor tile material classification, wall cutaway predicate, and subtile light octagonal distance/accumulation/circle-stamp/sampler; `[I]` for multi-room frame orchestration, timer ramps, `ActClockTables` live wiring, and weather loop (targets for Phase 3 harness capture).
- **Surprises / handoff notes for Phases 3 & 4:**
  - **Single-pass bubble-sort bug (`sub_0064C0C0_RoomUnitsSortByIsoY@0x0064C0C0`, `[C]`):** the outer `do-while` loop jumps back to `0x0064C0E2` without reloading `cur`/`next` from `*head` after `esi` reaches `NULL`, so each frame executes at most **one adjacent-swap pass** (an out-of-order unit drifts at most 1 slot per frame toward its sorted position; equal-`isoY` ties stay stable).
  - **`DT1` `animated = 4` (`0x0400` in `+0x06`, `[C]`):** not an animation flag — `+0x06` is a 16-bit tile material/attribute mask where bit 10 (`0x0400`, `snow.dt1`/`cliff.dt1`) selects **footstep material `5` (snow)** in `sub_004CAD60_FloorTileMaterial@0x004CAD60`, while bit 8 (`0x0100`, `animated = 1`) drives animated self-lit lava (`curFrameFp += 0x50` mod `numFrames << 8`, bypassing the light grid for `0xFF`).
  - **1.14d backend selection & live perspective mode:** `-3dfx` selects Glide (`4`), `-w` selects GDI (`1`), and default fullscreen forces **Direct3D (`6`)** (`GameMain` sets `-d3d = !windowed`; OpenGL `5` vtable is `NULL`; DirectDraw `3` is unreachable from `GameMain`). Perspective mode is active on Glide and D3D using identical 30°-pitch fixed-point projection (`cos 30° = 0x376 / 1024`, `8192`-entry reciprocal-Z LUT, `[C]`).
  - **Wall cutaway dead code & 2D fade snap:** `data:g_WallCutawayRegionMode@0x0072A968` is statically `1` with `0` writers, making the 20-subtile orientation switch at `0x004DD0B8..0x004DD15F` dead code (`sub_004DD060_WallCutawayTest@0x004DD060` uses strict `LogicRegion <`). Both wall cutaway (`0xFF ↔ 0x80`) and roof Pop fade (`0xFF ↔ 0x00`) interpolate over `500 ms` only on 3D backends (`g_RenderMode > 3`); GDI/DirectDraw snap instantaneously.
  - **Weather ignores `Levels.IsInside` (Level `121` blizzard):** `sub_004726F0_WeatherSelectActMode@0x004726F0` and `sub_00472400_WeatherApplyLevelParams@0x00472400` explicitly include `case 0x78: case 0x79:` (`120` Arreat Summit and `121` Temple Entrance) for permanent 256-flake blizzard snow, explaining Phase 1's `IsInside = 1, Rain = 1` finding.
  - **Multi-tile units (`SizeX = 3`):** do **not** use special multi-tile sort offsets — `sub_0064C0C0_RoomUnitsSortByIsoY@0x0064C0C0` sorts every unit strictly by its single center `isoY` (`path + 0x0C` / `subtileY`), relying on `sub_00464860_UnitFlatDrawTest@0x00464860` (`DrawUnder`/flat-corpse floor pass) and the diagonal tile-by-tile upper-wall interleave.

### 2026-12-20 — Phase 3: live client renderer, wall/roof fade and light-grid verification (lane/r79p3, reverser)

- **Produced:**
  - Read-only gdb logger `tools/gdb/client-renderer.gdb` + `tools/gdb/client-renderer.py` (strictly ADR-0003 read-only) and harness runner `tools/r79p3_sessions.py` (built on `tools/harness_runner.py`, `stage=NO_SHARING`, run on **slot 2** per parallel-lane slot assignment).
  - Extended `tools/renderer_model.py` with `check-live` (existing Phase 2 `generate`/`check` subcommands preserved and green) and recorded `run:2026-12-20-renderer-live` in [`docs/findings/client/experiments.md`](../../findings/client/experiments.md): `7` fresh single-player `-w` GDI sessions across `7` levels `[1, 35, 40, 103, 109, 111, 117]` (`12 051/12 051` checks across `26` families, `0` mismatches, `0` `LOGERR`, `13/13` single-rule live negative controls passing, `16/16` `workspace/logs/r79p3/manifest.sha256` OK).
  - Updated [`docs/findings/client/0007-isometric-projection-and-draw-order.md`](../../findings/client/0007-isometric-projection-and-draw-order.md) and [`docs/findings/client/0008-wall-fade-and-lighting.md`](../../findings/client/0008-wall-fade-and-lighting.md) raising all live-verified claims `[I]` → `[C]` (keeping unexercised fullscreen 3D/perspective, 500 ms lerp, `640×480`, screen shake, quest ambient, LOS shadowcast, and weather particle branches strictly `[I]`).
  - Updated `re/symbols.csv`: promoted `51` live-verified symbols `I → C` (`31` functions + `20` data globals) and added `sub_004DEF80_DrawCellWallsFiltered@0x004DEF80` at `C`.
- **Confidence reached:** `[C]` (live + ADR-0015) for `-w` GDI backend selection, `800×600` viewport and panel modes `0..3` (incl. `WorldDraw` skip at `0x0044CAED`), camera centering (`ViewContext.camX/Y` and `g_CamX/Y`), orthographic world↔screen projections and picks, 8-pass `WorldDraw` order and `DrawGrid` macro-tile binning (`ty − 1` on tiles vs exact on units), Pass-5 diagonal scan and walls-before-units order, live single-pass bubble-sort quirk (`44` separating rooms, `61` tie-stability rooms), preset Pop roof/wall 2D snaps (`111` roof snaps + `52` wall Pop snaps toggling `0x400`), `WallCutawayTest` (`929` calls, `91` engage / `21` release `0xFF ↔ 0x80`), `FloorTileMaterial` (`147` calls incl. live Act V Frozen Tundra `0x0400 → 5` snow), player `item_lightradius` (`49` calls, `+1` `Lidless Wall`), ambient hierarchy (`1 032` `ActClockTables` + `171` `Levels.txt`), and `48×48` `g_LightGrid` rebuild/accum/circle-stamp (`32 256` cells)/sampling (`575` calls).
- **Refinements / handoff notes for Phase 4:**
  - `data:g_CamY@0x007A5208` (written by `0x0045B440`) is `UnitGetIsoY(localPlr) − g_ScreenHeight / 2 + 16` (`vcamY − 4`), whereas `ViewContext.camY` (`0x0044C990`) is `UnitGetIsoY(localPlr) − (viewBottom − viewTop) / 2`.
  - `ViewportSetPanelMode` (`0x0045AEA0`) passes exact rects `[−W/4, 0, W−W/4, H−40]` (mode `1`) and `[+W/4, 0, W+W/4, H−40]` (mode `2`), and `ClientRenderFrame` skips `WorldDraw` on mode `3` at `0x0044CAED` (`cmp eax, 3; je 0x0044CAFD`).
  - When Pass 4 (`passMask & 8`) runs, `sub_004DEF80_DrawCellWallsFiltered@0x004DEF80` (`0x004DF048..0x004DF06A`) executes the 2D wall alpha snap and `0x400` update before Pass 5 (`0x004DF296..0x004DF2B8`).
  - Slot 2 stopped and saves restored (`slots.py status` shows `game: none, driver: none, saves: 0, aside: none`).

### 2026-12-20 — Phase 4: `client/renderer` spec, quirks harvest (`Q611`–`Q624`) and `docs/wiki/visuals.md` extension (lane/s79p4, spec-writer)

- **Produced:**
  - [`docs/specs/client/renderer.md`](../../specs/client/renderer.md) (`status: reviewed`, `tags: {C: 77, I: 72, L: 2}`, `2` open questions, `11` Reimplementation notes, `3` worked examples from `run:2026-12-20-renderer-live`, `5` Mermaid diagrams): backend selection (`-3dfx` Glide, `-w` GDI, fullscreen D3D, `NULL` OpenGL, unreachable DDraw) and `data:g_pGfxVtable@0x007C8CC0` blit boundary, all 7 orthographic transforms (incl. `IsoPxToMacroTile` `−160 → −2`), `ScreenToWorldPick`, 30°-pitch 3D perspective projection (`cos 30° = 0x376/1024`, `8192`-entry reciprocal-Z LUT), `800×600` vs `640×480` viewport and panel modes `0..3` (`pm == 3` `WorldDraw` skip), camera centering (`g_CamY = ViewContext.camY − 4`) and trapezoidal screen shake, `N × N` `DrawGrid` `(tx, ty − 1)` tile binning and `3 000`-node pool cap, 8-pass `WorldDraw` with `RoomUnitsSortByIsoY` single-pass bubble-sort bug and `DrawGridAdd*` tail-skip bug, DT1 `0x0400 → 5` snow footstep vs `0x0100` animated lava, preset Pop roof fade and `WallCutawayTest` (`g_WallCutawayRegionMode = 1`, dead 20-subtile switch, 2D instant snap vs 3D `500 ms` lerp, Pass-4 before Pass-5 snap), ambient hierarchy (`Quest → Levels → ActClockTables`), `48×48` subtile light grid (`LightOctDist`, `LightApplyCircle`, `LightGridAccum` `g_LightRecip` rounding, `LightGridSample`, LOS shadowcast, 2D roof uniform-ambient fill), and weather (ignoring `Levels.IsInside`, permanent Level `121` blizzard).
  - Updated [`docs/specs/client/README.md`](../../specs/client/README.md) (`tags: {C: 9, I: 6, L: 2}`), [`docs/specs/quirks/README.md`](../../specs/quirks/README.md) (`Q611`–`Q624`, `14` entries: `7 [C]`, `7 [I]`, total `624` entries across `65` specs, `tools/quirks.py check` `0` errors), [`docs/wiki/visuals.md`](../../wiki/visuals.md) (`based_on` + World Rendering, Roofs/Wall Fade, Subtile Lighting & Weather sections), [`docs/wiki/README.md`](../../wiki/README.md) (row 22 + scope summary), [`docs/specs/README.md`](../../specs/README.md) (`client/renderer`, `client/overview`, `quirks` rows; `#out-of-scope-adr-0002-adr-0005-adr-0014-adr-0025-adr-0026` untouched), and [`README.md`](../../../README.md) (`55` reviewed rows).
- **Verification:** `python3 -I tools/quirks.py check` (`0` errors) and `python3 -I tools/gate.py` (`0` errors, `0` new `W1`, `0` `W4`); ready for Tier A review. (Tier A review accepted `22db98e1`, 0 fixes; Plan 0079 closed 2026-12-20.)
