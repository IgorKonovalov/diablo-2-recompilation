# 0079 — Isometric world renderer, camera projection, painter's draw order, wall fade and subtile lighting

> **Status:** in-progress (approved by owner, 2026-12-20; Phase 0 ADR-0040 accepted)
> **Created:** 2026-12-20
> **Owner skill(s):** human (Phase 0, covered by ADR-0040), archivist (Phase 1), reverser (Phases 2 and 3), spec-writer (Phase 4)
> **Related ADRs:** [0001-target-toolchain-evidence-sources](../adrs/0001-target-toolchain-evidence-sources.md), [0003-runtime-experiments](../adrs/0003-runtime-experiments.md), [0005-presentation-formats-tools-only](../adrs/0005-presentation-formats-tools-only.md), [0015-emulated-reproduction](../adrs/0015-emulated-reproduction.md), [0040-scope-client-presentation-rendering-ui](../adrs/0040-scope-client-presentation-rendering-ui.md)

## TL;DR

Given active rooms of DT1 tiles and positioned units, items, missiles and overlays, how does the client project world subtile coordinates to screen pixels, walk visible rooms, sort floors, shadows, lower walls, units, upper walls and roofs so nothing clips in the wrong order, fade occluding walls and roofs around the player, accumulate subtile light radii with the act light clock, and emit positioned blits to the graphics backend? Under [ADR-0040](../adrs/0040-scope-client-presentation-rendering-ui.md), this plan documents the remaining render-facing DT1/LvlTypes/Levels fields, decompiles and emulates the isometric projection, draw-list sorter, wall/roof fade and light-grid builders up to the driver blit boundary, corroborates draw order and light grids via client gdb capture, and delivers `docs/specs/client/renderer.md` (row `client/renderer`) plus the world-rendering half of `docs/wiki/visuals.md`.

## Context

- **What already exists:**
  - [`drlg/room-tiles`](../specs/drlg/room-tiles.md) and [`drlg/overview`](../specs/drlg/README.md): room tile grids, DT1 tile resolution, orientation codes (`0..19`), and bit `0x400` noted as the client wall-fade mark.
  - [`sim/frame`](../specs/sim/frame.md) § G1 and [`ActClockTables.md`](../tables/ActClockTables.md): the act ambient light clock's 3 image tables, server period and S2C broadcast.
  - [`dt1.md`](../formats/dt1.md), [`ds1.md`](../formats/ds1.md) and [`palette.md`](../formats/palette.md): DT1 block pixel decoders (`tools/dt1.py`), tile/subtile headers and act palettes.
- **Recommended dependency:** run Phase 4 after (or alongside) [plan 0078](0078-client-visuals-cof-overlays-palettes.md) Phase 2a so unit sprite pivot offsets and `.pl2` shade rows link directly into `client/compositing`.
- **Engine boundary ([ADR-0040](../adrs/0040-scope-client-presentation-rendering-ui.md)):** stops at the renderer's abstract blit submission table (GDI/DirectDraw/Glide function-pointer vtable), specifying screen `(x, y)`, source cel/block, clip rect, blend mode and `.pl2` light/tint row, not DirectDraw surface locking or Glide texture uploads.
- **Research-map row & wiki owner:** adds row `client/renderer` under the Client band in [`docs/specs/README.md`](../specs/README.md); wiki owner is `docs/wiki/visuals.md`.
- **Resources & budget:** `0` slots in Phases 1–2 (`≤1` headless Ghidra `-Xmx3G` in Phase 2); `1` harness slot (`slot 1`) in Phase 3.

## Phases

### Phase 1 — Render-facing DT1, `Levels` and `LvlTypes` column survey
- **Owner skill:** archivist (no Ghidra, no slot)
- **What:** survey DT1 tile header fields used only by the client renderer (`RoofHeight`, orientation sort categories, isometric vs RLE block sub-grid coordinates, animated tile `Rarity`/frame fields) and client lighting/environment columns in [`Levels.md`](../tables/Levels.md) (`Intensity`, `Red`, `Green`, `Blue`, `Portal`, `Vis`, `LOSDraw`, weather/rain columns) and [`LvlTypes.md`](../tables/LvlTypes.md).
- **Outputs:** `docs/formats/dt1.md`, `docs/tables/Levels.md`, `docs/tables/LvlTypes.md`, `tools/dt1.py` (if new survey counters are added).
- **Done when:** every render-facing column of `Levels`, `LvlTypes` and the `DT1` tile header is tabulated with stock value ranges (`[C]`) and `python3 -I tools/gate.py` is green.

### Phase 2 — Static reading and emulation: projection, room/unit draw order, wall/roof fade and lighting
- **Owner skill:** reverser (static + p-code emulation under [ADR-0015](../adrs/0015-emulated-reproduction.md); one `workspace/ghidra-<tag>` `-Xmx3G`, no slot)
- **What:** locate the renderer vtable boundary and trace:
  1. **Coordinate projection & viewport:** world subtile `(sx, sy)` and fractional path offset (`+0x00`/`+0x04` 16.16 fixed-point) to isometric screen `(px, py)`, resolution modes (`640×480` vs `800×600`), panel viewport shift when left/right UI panels open, and screen-shake offsets.
  2. **Visible-room frustum & painter's draw passes:** room culling, floor pass (including animated lava/water tile stepping), shadow pass (tile shadows + projected unit/object shadows), wall/unit interleaved diagonal scan (tie-breaking between lower walls, upper walls, special tiles, corpses, ground items, objects, monsters, players, missiles and `PreDraw`/post-draw overlays), and roof pass.
  3. **Wall and roof fade:** how the client marks and fades roofs when the player enters an indoor enclosure and fades occluding walls (`0x400` and alpha/translucency `.pl2` lookup).
  4. **Subtile light grid & act tint:** light-source collection (player `item_light` stat, monster/missile/object lights, act clock ambient intensity and RGB), per-subtile falloff/clamping math, `.pl2` shade-level vs RGB-tint mode (2D paletted vs tinted path), and client weather particles (rain/snow).
- **Outputs:** `docs/findings/client/0005-isometric-projection-and-draw-order.md`, `docs/findings/client/0006-wall-fade-and-lighting.md`, `docs/findings/client/experiments.md`, `re/symbols.csv`.
- **Done when:**
  - coordinate projection, diagonal draw-key comparison and subtile light-falloff accumulation are corroborated `[C]` under p-code emulation against `tools/renderer_model.py`;
  - every draw pass, tie-break rule, roof/wall fade transition and weather particle loop is anchored in `re/symbols.csv`;
  - `python3 -I tools/gate.py` is green.

### Phase 3 — Client harness draw-order and light-grid verification
- **Owner skill:** reverser (harness, slot 1)
- **What:** run short scripted client gdb captures on slot 1 (indoor roofed building in Act I town, doorway wall-fade crossing, dark dungeon with light-radius gear, and outdoor Act I daylight clock) logging the renderer's per-frame blit submission order, roof/wall fade flags and subtile light values around the player, and verify against `tools/renderer_model.py`.
- **Outputs:** raises in `docs/findings/client/0005` and `0006`, `docs/findings/client/experiments.md` (`run:...`), `tools/renderer_model.py`.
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
  - Documented `[C]` render-facing DT1 tile header and block geometry statistics in [`docs/formats/dt1.md`](../formats/dt1.md#render-facing-tile-header-survey-plan-0079-phase-1) (and corrected two earlier prose inaccuracies: orientation 15 roofs also have fixed `width = 160, height = −128`, and both floor `0` and roof `15` tiles use `0x0001`/`0x2005` blocks while `0x1001` occurs only on orientations `1..14` and `16..19`).
  - Documented `[C]` render, lighting and weather column distributions across all 137 rows of `Levels.txt`/`levels.bin`/`leveldefs.bin` (`0` `.txt`/`.bin` mismatches) in [`docs/tables/Levels.md`](../tables/Levels.md#render-lighting-and-weather-columns-plan-0079-phase-1).
  - Documented `[C]` DT1 slot totals, per-type counts, gaps, sharing and unreferenced files across all 36 rows of `LvlTypes.txt`/`lvltypes.bin` (`0` mismatches, `0` missing files) in [`docs/tables/LvlTypes.md`](../tables/LvlTypes.md#dt1-slot-and-sharing-survey-plan-0079-phase-1).
- **Confidence reached:** `[C]` for every stock data count, range, block bound and `.txt`/`.bin` parity check; unanchored client renderer semantics remain `[L]` (or `[I]` where already anchored by `drlg/0001` or `quests/0002`) for Phase 2.
- **Surprises / handoff notes for Phase 2:**
  - `DT1` `roof_height` is strictly positive (`80..240`) on all 638 `LvlTypes`-referenced orientation-15 roof tiles; both the 26 zero-height tiles (`expansion/town/buildings.dt1`) and the `−9160` outlier (`expansion/siege/temptile.dt1`) live in unreferenced DT1s.
  - `DT1` `animated = 1` (80 tiles) lives exclusively in `act4/lava/floor.dt1` as 8 keys × 10 tiles with contiguous `rarity` `0..9`; `animated = 4` (bit 2 of `+0x07` / bit 10 of u16 `+0x06`, 181 tiles) lives exclusively in `expansion/siege/snow.dt1` (135) and `expansion/siege/cliff.dt1` (46) with `rarity` in `{0, 1, 2, 4, 6}` — Phase 2 should check what bit 10 drives.
  - `DT1` lower-wall orientations `16..19` (144 tiles) are the only orientations whose `0x1001` blocks extend to positive `y` (`−96..864`) below the tile origin.
  - `Levels` `Red == Green == Blue` in every row: `(0, 0, 0)` on 37 outdoor levels (all `Intensity = 0`, `IsInside = 0`) and `(255, 255, 255)` on 100 levels (all 89 `IsInside = 1` levels plus 11 `IsInside = 0` Act IV / Act V Hell / Pandemonium levels that all carry non-zero `Intensity`). `Rain = 1` includes one `IsInside = 1` level (`121`, `Act 5 - Temple Entrance`).
  - `LvlTypes` type `21` (`Act 3 - Jungle`) duplicates `act3/docktown/bridge.dt1` at `File 1` and `File 9` (the only intra-type duplicate); 11 `.dt1` files are shared across acts (all between Act IV types `27`/`28` and Act V type `35`).
