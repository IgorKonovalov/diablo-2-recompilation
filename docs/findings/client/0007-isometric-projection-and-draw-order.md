# 0007 — Isometric projection, viewport, perspective mode, room culling, painter's draw passes and unit sorting

> **Subsystem:** client/renderer
> **Question:** How does the 1.14d client select a graphics backend (`-w` vs fullscreen), project world subtile / 16.16 fixed-point coordinates to screen pixels (orthographic and perspective) and invert screen picks, shift the viewport for resolutions and UI panels, shake the camera, cull rooms, step animated lava tiles, decode DT1 `flags16` (`animated = 4`), and sort all world draw passes and units?
> **Date:** 2026-12-20   **Plan:** [0079](../../plans/0079-isometric-world-renderer-and-lighting.md) Phase 2   **Status:** answered (static reading + ADR-0015 p-code emulation; live client verification in Phase 3)

Static reading of the pinned `Game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`) plus ADR-0015 p-code emulation (`run:2026-12-20-renderer-emu`, `tools/renderer_model.py`, `386/386` cases, `0` mismatches, `0` untraced reads/writes, `11/11` single-rule negative mutation controls passing). Stops at the graphics driver vtable boundary per [ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md). Recovered struct definitions live in `re/types/client_renderer.h`. Wall/roof fade, subtile lighting and weather live in [client/0008](0008-wall-fade-and-lighting.md).

## Answer (summary)

- [I] **Backend selection (`-w` vs fullscreen) and active perspective mode in 1.14d.** `data:g_GfxDriverVtables@0x0072DA80` maps backend IDs `1 → GDI` (`0x0074C4A8`), `3 → DirectDraw` (`0x0072F6D0`), `4 → Glide` (`0x0072F178`), `5 → OpenGL` (`NULL`, removed), and `6 → Direct3D` (`0x0074BF28`). In `fn:sub_004064C0_GameMain@0x004064C0` (`0x004065A9`) + `fn:sub_00405C30_InitGame@0x00405C30` (`0x00405CB3`–`0x00405D3B`): `-3dfx` selects **Glide (`4`)**; `-w` selects **GDI (`1`)**; default fullscreen (neither `-3dfx` nor `-w`) forces `cfg+0x0D = 1` and selects **Direct3D (`6`)** (DirectDraw `3` is never selected by default from `GameMain`). Perspective projection is still compiled and live in 1.14d for backends `> 3` (`Glide` and `Direct3D`): `fn:sub_004F51D0_GfxIsPerspective@0x004F51D0` returns non-zero iff both user toggle `data:g_PerspectiveUser@0x0072DA48 != 0` and level flag `data:g_PerspectiveLevel@0x0072DA4C != 0` (`!Levels.NoPer`, updated on room change at `0x004655F9`). (tbl:Levels.txt:NoPer)
- [C] **Orthographic projection, 16.16 fixed-point path conversion, inverse pick, and 3D perspective projection (ADR-0015 I/O map).** Subtiles project via `(sx, sy) → ((sx − sy)·16, (sx + sy)·8)` (`fn:sub_00643260_SubtileToScreen@0x00643260`, `25/25`); dynamic 16.16 fixed-point path coordinates shift right unsigned by `11` (`1/32` subtile) before `fn:sub_00643290_SubtileToIso@0x00643290` (`((u − v) >> 1, (u + v) >> 2)`, `25/25`). Inverse screen pick (`fn:sub_0045AFF0_ScreenToWorldPick@0x0045AFF0`, `48/48`) optionally applies an integer perspective un-warp (`y += trunc(y / −40); x += trunc((40 − trunc(y/4))·(x − W/2) / (W/2))`), adds `(camX − panelShiftX, camY)`, and runs `fn:sub_00643510_IsoPxToSubtile@0x00643510` (`((2·py + px) >> 5, (2·py − px) >> 5)`, `24/24`). Macro-tile binning `fn:sub_00643340_IsoPxToMacroTile@0x00643340` (`40/40`) divides `(2·py ± px)` by `160` using C truncating division and subtracts `1` for any `< 0` dividend (even exact negative multiples of `160`; `floor_div` mutation fails `6` cases). Glide (`fn:sub_0050DD60_GlidePerspProject@0x0050DD60`) and Direct3D (`fn:sub_006B9860_D3dPerspProject@0x006B9860`, `25/25`, LUT `fn:sub_006B97D0_D3dPerspInit@0x006B97D0`) share the identical fixed-point 30°-pitch 3D projection (`cos 30° = 0x376/1024`, `sin 30° = 0x200/1024`, `1/√2 = 0x2D4/1024`, `zScale = 0x4CC/1024`, `8192`-entry reciprocal-Z LUT `0x2EE000 / (clamp(i, −2999, 2999) − 3000)`). (run:2026-12-20-renderer-emu)
- [I] **Resolution (`640×480` vs `800×600`), panel viewport shift, camera centering and screen shake.** `fn:sub_0044BA20_ClientSetResolution@0x0044BA20` sets `(W, H)` to `(640, 480)` (mode `0`, forced in Classic) or `(800, 600)` (mode `2`), with world viewport height `H − 40` (`440` or `560`) and tile clip bottom `H − 47`. `fn:sub_0045AEA0_ViewportSetPanelMode@0x0045AEA0` shifts `data:g_PanelShiftX@0x007A5214` by `0` (mode `0` none), `−W/4` (mode `1` right panel open), `+W/4` (mode `2` left panel open), or skips world drawing entirely (mode `3` both panels open). `fn:sub_0044C990_ClientRenderFrame@0x0044C990` centers `(camX, camY)` directly on the local player's `UnitGetIsoX/Y` minus half viewport size (no camera lag/lerp), then `fn:sub_00476D40_CameraShakeApply@0x00476D40` adds a trapezoidal (`rampUp / hold / rampDown`) screen-shake offset rolled by two `RNG_RangeOffset(&localPlr->seed, −amp, 2·amp)` draws. (struct:ViewContext+0x04)
- [I] **Eight-pass painter's draw pipeline over an `N × N` macro-tile grid (`3 000`-node pool).** `fn:sub_004DDB70_WorldDrawListBuild@0x004DDB70` culls `playerRoom->nearRooms` (`fn:sub_004DD7C0_WorldRoomCollect@0x004DD7C0`) and bins tiles and units into an `N × N` grid of `0x24`-byte `struct:DrawCell+0x00` buckets (`N = (viewW/160 + 11) + (viewH/80 + 11)`, capped at `3 000` `struct:DrawNode+0x00` entries). `fn:sub_00476BC0_WorldDraw@0x00476BC0` then executes in strict order: (0) Arcane Sanctuary (`74`) starfield or Arreat Summit (`120`) clouds; (1) **Lower walls** (`orientations 16..19`, `cell+0x20`, `fn:sub_004DF480_WorldDrawLowerWalls@0x004DF480`); (2) **Floors** (layers `1` then `2`, `Levels.FloorFilter`, `Levels.DrawEdges` at `800×600` panel mode `0`, `fn:sub_004DE730_WorldDrawFloors@0x004DE730`); (3) **Ground weather ripples/puddles** (`fn:sub_00473C00_WeatherGroundDraw@0x00473C00`); (4) **Shadows, flat units & layer-0 walls** (`cell+0x10` flat units + DT1 shadows `13` + projected unit shadows, then `cell+0x14` layer-0 walls, `fn:sub_004DF510_WorldDrawFlatAndShadows@0x004DF510`); (5) **Interleaved upper walls (`1..14`, incl. `10`/`11`) & standing units** diagonal scan (`local_y` outer, `local_x` inner: `cell+0x14` walls then `cell+0x18` units, with `Levels.LOSDraw` occlusion filter, `fn:sub_004DF1C0_WorldDrawWallsAndUnits@0x004DF1C0`); (6) **Roofs** (`orientation = 15`, layers `1..4`, shifted upward by unsigned `(u16)dt1.roof_height`, `fn:sub_004DEA70_WorldDrawRoofs@0x004DEA70`); (7) **Falling rain/snow & lightning** (`fn:sub_00473910_WeatherTick@0x00473910`) and black-fade rect (`fn:sub_004DC000_WorldFadeOverlayDraw@0x004DC000`).
- [C] **Single-pass bubble-sort quirk in `fn:sub_0064C0C0_RoomUnitsSortByIsoY@0x0064C0C0` (ADR-0015 I/O map) and multi-tile boss anchoring.** Before binning each room's units, `fn:sub_00619EA0_RoomGetSortedUnits@0x00619EA0` sorts `room->unitList (+0x74)` by ascending `UnitGetIsoY` (`fn:sub_006206B0_UnitGetIsoY@0x006206B0`), strictly `<` (preserving equal-`isoY` order). **Quirk (`0x0064C149`):** the outer `do-while` loop jumps back to `0x0064C0E2` (`test esi, esi; je ret`) without reloading `cur`/`next` from `*head`, so every call executes **at most one adjacent-swap pass per frame** (`25/25` emulated cases matched; `sort_multi_pass` mutation fails `12` cases, `sort_unstable_tie` fails `6`). (run:2026-12-20-renderer-emu) [I] Units — including `SizeX = 3` bosses — bin by their single center anchor `IsoPxToMacroTile(UnitGetIsoX, UnitGetIsoY)` with no `SizeX` footprint expansion, whereas wall and shadow tiles subtract `1` from `ty` (`0x004DD83E`, `0x004DD962`), placing a cell's walls behind units standing inside that same macro-tile.
- [C] **DT1 `flags16` (`+0x06` u16) decoded: `animated = 1` (`0x0100`) is self-lit animated lava; `animated = 4` (`0x0400`) is snow footstep material `5` (ADR-0015 I/O map).** `fn:sub_004CAD60_FloorTileMaterial@0x004CAD60` (`33/33` cases, `material_drop_snow_400` mutation fails `3`) reads `*(u16 *)(dt1 + 6)` and maps bits in strict priority `0x20 → 1`, `0x08 → 2`, `0x10 → 3`, `0x40 → 4`, `0x80 → 6`, **`0x400 → 5`** (fed into footstep sound slot selection `fn:sub_004CAEB0_UnitFootstepSoundSlot@0x004CAEB0`), resolving Phase 1's `snow.dt1`/`cliff.dt1` `animated = 4` anomaly. (run:2026-12-20-renderer-emu) [I] Bit `8` (`0x0100`, `animated = 1`, exclusively `act4/lava/floor.dt1`) both registers `struct:AnimTileNode+0x00` frames stepped every client tick by `fn:sub_0066D3B0_AnimTileStepRoom@0x0066D3B0` (`curFrameFp = (curFrameFp + 0x50) % (numFrames << 8)`, toggling entry bit `8`) and bypasses the light grid for full-bright `0xFF` in `fn:sub_004DE410_WorldDrawFloorTile@0x004DE410`.

## Leads used

None. All claims derive directly from `Game.exe` disassembly/decompilation, ADR-0015 p-code emulation (`run:2026-12-20-renderer-emu`), and Plan 0079 Phase 1 data surveys ([dt1.md](../../formats/dt1.md), [Levels.md](../../tables/Levels.md)).

## Functions

All newly named symbols remain confidence `I` in `re/symbols.csv` (ADR-0015 scratch emulation confirms the I/O map, not live caller wiring; review rule 14). Existing reviewed symbols are referenced by their established names.

| Address | Name | Role | Tag |
|---|---|---|---|
| `0x0044BA20` | `sub_0044BA20_ClientSetResolution` | sets `640×480` (mode 0) or `800×600` (mode 2), viewport height `H − 40` | I |
| `0x0044C790` | `sub_0044C790_ClientTick` | per-frame client simulation tick; drives animated tile stepping (`0x0061AEF0`) | I |
| `0x0044C930` | `sub_0044C930_ClientSetRenderCb` | selects active render callback from `0x0070EF0C` into `0x007A0484` | I |
| `0x0044C990` | `sub_0044C990_ClientRenderFrame` | main in-game render frame: camera center, shake, draw-list rebuild, `WorldDraw`, HUD | I |
| `0x0045AE90` | `sub_0045AE90_ViewportGetPanelMode` | returns `g_PanelMode` (`0` none, `1` right, `2` left, `3` both) | I |
| `0x0045AEA0` | `sub_0045AEA0_ViewportSetPanelMode` | sets `g_PanelShiftX` (`0`, `−W/4`, `+W/4`) and updates `ViewContext` rect | I |
| `0x0045AFC0` | `sub_0045AFC0_CameraGetScreenX` | returns `g_CamX − g_PanelShiftX` | I |
| `0x0045AFD0` | `sub_0045AFD0_CameraGetScreenY` | returns `g_CamY − 8` | I |
| `0x0045AFF0` | `sub_0045AFF0_ScreenToWorldPick` | screen `(px, py)` → world subtile (ortho & perspective un-warp; emulated `[C]` map) | I |
| `0x004654C0` | `sub_004654C0_ClientUnitSetPos` | updates client unit position, triggers `PresetPopsUpdate`, `NoPer` & `Levels.Pal` switch | I |
| `0x00476000` | `sub_00476000_ViewCtxSetRect` | sets viewport rect and tile clip rect (`−80..W+80`, padded in perspective) | I |
| `0x00476070` | `sub_00476070_ViewCtxGetRect` | reads `(left, top, right, bottom)` from `ViewContext` | I |
| `0x004760A0` | `sub_004760A0_ViewCtxSetCam` | writes `ViewContext.camX/camY` and sets dirty bit 0 | I |
| `0x00476140` | `sub_00476140_ViewCtxUpdate` | calls `WorldDrawListBuild` when panel mode `!= 3` and clears dirty bit | I |
| `0x00476290` | `sub_00476290_ArcaneStarfieldDraw` | Level `74` (Arcane Sanctuary) 256-star scrolling background | I |
| `0x00476460` | `sub_00476460_ArreatCloudsDraw` | Level `120` (Arreat Summit) parallax mountain & 10 scrolling clouds | I |
| `0x00476A80` | `sub_00476A80_ClientScreenShake` | starts trapezoidal camera shake `(amp, rampUp, hold, rampDown)` | I |
| `0x00476AC0` | `sub_00476AC0_CameraShakeGet` | returns active `(shakeX, shakeY)` pixel offsets | I |
| `0x00476AF0` | `sub_00476AF0_CameraShakeStop` | clears active camera shake state | I |
| `0x00476B10` | `sub_00476B10_ViewCtxCreate` | allocates and initializes `ViewContext` | I |
| `0x00476BC0` | `sub_00476BC0_WorldDraw` | executes all 8 painter's draw passes from perspective setup to weather | I |
| `0x00476D40` | `sub_00476D40_CameraShakeApply` | evaluates trapezoidal shake envelope and rolls 2× `RNG_RangeOffset` on local player seed | I |
| `0x004776E0` | `sub_004776E0_RenderModeSetWindowed` | sets `g_RenderMode = 1` (GDI windowed) and `0x007BB38C = 1` | I |
| `0x00477730` | `sub_00477730_RenderModeGet` | returns `g_RenderMode` (`1` GDI, `3` DDraw, `4` Glide, `6` D3D) | I |
| `0x0047D130` | `sub_0047D130_PerspectiveOptionSet` | saves Perspective option to registry and calls `GfxSetPerspectiveUser` | I |
| `0x004CACE0` | `sub_004CACE0_RoomFloorTileAtSubtile` | finds room floor `RoomTileEntry*` at subtile `(sx, sy)` | I |
| `0x004CAD60` | `sub_004CAD60_FloorTileMaterial` | maps DT1 `u16 flags16` (`+0x06`) to footstep material `0..6` (incl. `0x400 → 5`; emulated `[C]` map) | I |
| `0x004CADB0` | `sub_004CADB0_UnitFloorMaterial` | resolves unit's floor tile across current & near rooms and calls `FloorTileMaterial` | I |
| `0x004CAEB0` | `sub_004CAEB0_UnitFootstepSoundSlot` | selects walk/run footstep sound slot from `UnitFloorMaterial` (`0..6`) | I |
| `0x004DC000` | `sub_004DC000_WorldFadeOverlayDraw` | 500 ms black fade-in rect after level/warp transitions (`0x007C89CC`) | I |
| `0x004DC710` | `sub_004DC710_UnitLosDrawCheck` | enforces `Levels.LOSDraw` line-of-sight hide on live units (`flags2 & 0x80`) | I |
| `0x004DC7B0` | `sub_004DC7B0_WorldUnitDraw` | projects unit (ortho or perspective), runs `UnitLosDrawCheck` and calls `UnitDraw` | I |
| `0x004DCE60` | `sub_004DCE60_DrawGridResize` | allocates `N × N` `DrawCell` array (`N = viewW/160 + 11 + viewH/80 + 11`) | I |
| `0x004DCF70` | `sub_004DCF70_MacroTileInGrid` | bounds-checks macro-tile `(tx, ty)` against `[gridOrigin, gridOrigin + N)` | I |
| `0x004DCFA0` | `sub_004DCFA0_DrawGridAddUnit` | appends standing unit node to `cell->unitList (+0x18)` | I |
| `0x004DD350` | `sub_004DD350_DrawGridAddLowerWall` | inserts lower wall (`16..19`) into `cell->lowerWallList (+0x20)` (sets `passMask |= 1`) | I |
| `0x004DD460` | `sub_004DD460_DrawGridAddRoof` | inserts roof (`15`) into `cell->roofList (+0x1C)` (sets `passMask |= 2`) | I |
| `0x004DD550` | `sub_004DD550_DrawGridAddShadowOrLayer0` | appends shadow (`13`) or layer-0 wall to `cell->flatAndShadowList (+0x10)` (`passMask |= 8`) | I |
| `0x004DD600` | `sub_004DD600_DrawGridAddFlatUnit` | appends flat unit (corpse/item/flat obj/missile) to `cell->flatAndShadowList (+0x10)` | I |
| `0x004DD6E0` | `sub_004DD6E0_DrawGridAddUnitShadow` | appends projected unit shadow (`kind = 2`) to `cell->flatAndShadowList (+0x10)` | I |
| `0x004DD7C0` | `sub_004DD7C0_WorldRoomCollect` | per-room frustum cull & binning of walls, shadows and sorted units into `DrawGrid` | I |
| `0x004DDB70` | `sub_004DDB70_WorldDrawListBuild` | resets `DrawGrid`, computes grid origin & player tile/region, walks `nearRooms` | I |
| `0x004DE410` | `sub_004DE410_WorldDrawFloorTile` | clips & submits one floor tile (`0x100` full-bright lava; `0x02` water splash RNG) | I |
| `0x004DE630` | `sub_004DE630_WorldDrawEdgeTile` | fetches act edge tile (`0x00619720`) and draws it via `WorldDrawFloorTile` | I |
| `0x004DE6C0` | `sub_004DE6C0_WorldDrawEdgeStrip` | draws 3-tile edge strip outside room boundary for `Levels.DrawEdges` | I |
| `0x004DE730` | `sub_004DE730_WorldDrawFloors` | Pass 2: walks `nearRooms` floor layers 1–2 (`FloorFilter`) + `DrawEdges` (`800×600` only) | I |
| `0x004DEA70` | `sub_004DEA70_WorldDrawRoofs` | Pass 6: draws `orientation 15` roofs across layers 1..4 with fade ramp & `roof_height` shift | I |
| `0x004DED10` | `sub_004DED10_WorldDrawFloorsThunk` | thin wrapper invoking `WorldDrawFloors` | I |
| `0x004DEDF0` | `sub_004DEDF0_DrawCellLowerWalls` | draws one cell's `lowerWallList (+0x20)` (`orientations 16..19`) | I |
| `0x004DEF80` | `sub_004DEF80_DrawCellWallsFiltered` | draws `cell->wallList (+0x14)` filtered by `(flags & 0x1C000) == 0` (`param_2 == 1`) | I |
| `0x004DF1C0` | `sub_004DF1C0_WorldDrawWallsAndUnits` | Pass 5: diagonal scan drawing `cell+0x14` upper walls then `cell+0x18` standing units | I |
| `0x004DF480` | `sub_004DF480_WorldDrawLowerWalls` | Pass 1: scans all cells calling `DrawCellLowerWalls` | I |
| `0x004DF510` | `sub_004DF510_WorldDrawFlatAndShadows` | Pass 4: scans all cells drawing flat units, DT1 shadows, unit shadows, and layer-0 walls | I |
| `0x004F5050` | `sub_004F5050_GfxShutdown` | shuts down active driver vtable and reports Errors 21–25 on init failure | I |
| `0x004F5140` | `sub_004F5140_GfxGetBackendId` | returns `g_GfxBackendId` (`0x007C8CB0`) | I |
| `0x004F5190` | `sub_004F5190_GfxSetPerspectiveLevel` | sets `g_PerspectiveLevel` (`0` if backend `< 4`) from `!Levels.NoPer` | I |
| `0x004F51C0` | `sub_004F51C0_GfxSupportsPerspective` | returns `g_GfxBackendId > 3` (Glide `4` or Direct3D `6`) | I |
| `0x004F51D0` | `sub_004F51D0_GfxIsPerspective` | returns `(g_PerspectiveLevel != 0) ? g_PerspectiveUser : 0` | I |
| `0x004F51E0` | `sub_004F51E0_GfxSetPerspectiveUser` | writes user perspective toggle `g_PerspectiveUser` (`0x0072DA48`) | I |
| `0x004F5210` | `sub_004F5210_GfxIsLowQuality` | returns `g_LowQualityFlag` (`0x0072DA50`, toggled by `-lq`) | I |
| `0x004F52E0` | `sub_004F52E0_GfxInitDriver` | binds `g_pGfxVtable = g_GfxDriverVtables[mode]` and initializes graphics backend | I |
| `0x004F54F0` | `sub_004F54F0_GfxToggleLowQuality` | toggles `g_LowQualityFlag` (`-lq` switch) | I |
| `0x004F6670` | `sub_004F6670_DrvPerspSetOrigin` | sets perspective camera origin (vtable `+0x60`) | I |
| `0x004F66E0` | `sub_004F66E0_DrvPerspInRange` | checks `|wx − ox| <= 0x320000 && |wy − oy| <= 0x320000` (`±50` subtiles) | I |
| `0x004F6760` | `sub_004F6760_DrvPerspProject` | projects 16.16 `(wx, wy, z)` to screen `(px, py)` (vtable `+0x64`) | I |
| `0x004F67C0` | `sub_004F67C0_DrvPerspProjectUnit` | projects unit anchor + sets per-unit perspective scale (vtable `+0x68`) | I |
| `0x004F6830` | `sub_004F6830_DrvPerspResetScale` | resets per-unit perspective scale after unit draw (vtable `+0x6C`) | I |
| `0x004F68E0` | `sub_004F68E0_DrvDrawFloorRoof` | vtable `+0x7C`: submits floor or roof DT1 tile with 8×8 (2D) or 6×6 (3D) light grid | I |
| `0x004F6920` | `sub_004F6920_DrvDrawWallOpaque` | vtable `+0x9C`: submits opaque wall DT1 tile with 6-point light array | I |
| `0x004F6950` | `sub_004F6950_DrvDrawWallAlpha` | vtable `+0xA0`: submits alpha-blended wall DT1 tile (`alpha < 0xFF`) | I |
| `0x004F6980` | `sub_004F6980_DrvDrawShadowTile` | vtable `+0xA4`: submits orientation-13 DT1 shadow tile | I |
| `0x0050DD60` | `sub_0050DD60_GlidePerspProject` | Glide vtable `+0x64` fixed-point 3D perspective projection (identical to D3D) | I |
| `0x0050DE10` | `sub_0050DE10_GlidePerspProjectUnit` | Glide vtable `+0x68` unit perspective projection + depth scale | I |
| `0x00619BD0` | `sub_00619BD0_RoomForEachNear` | invokes callback on every room in `room->nearRooms[0..n-1]` | I |
| `0x00619C40` | `sub_00619C40_RoomGetIsoBounds` | computes room isometric pixel bounding box via `RoomCornerToIsoPx` | I |
| `0x00619EA0` | `sub_00619EA0_RoomGetSortedUnits` | calls `RoomUnitsSortByIsoY` and returns `room->unitList (+0x74)` | I |
| `0x0061AEF0` | `sub_0061AEF0_RoomAnimTilesTick` | forwards active player room to `AnimTileStepNearRooms` | I |
| `0x0061DBE0` | `sub_0061DBE0_LevelGetNoPer` | reads `Levels.NoPer` (`+0x007` u8) | I |
| `0x006203B0` | `sub_006203B0_UnitGetPosXFp` | returns 16.16 world X (`Path+0x00` dynamic or `StaticPath+0x0C << 16`) | I |
| `0x00620410` | `sub_00620410_UnitGetPosYFp` | returns 16.16 world Y (`Path+0x04` dynamic or `StaticPath+0x10 << 16`) | I |
| `0x00620650` | `sub_00620650_UnitGetIsoX` | returns isometric screen X (`Path+0x08` dynamic or `StaticPath+0x04`) | I |
| `0x006206B0` | `sub_006206B0_UnitGetIsoY` | returns isometric screen Y (`Path+0x0C` dynamic or `StaticPath+0x08`) | I |
| `0x00642840` | `sub_00642840_LevelGetLosDraw` | reads `LevelDefs.LOSDraw` (`+0x098` u32) | I |
| `0x00643310` | `sub_00643310_MacroTileToIsoPx` | macro-tile `(tx, ty)` → `((tx − ty)·80, ((tx + ty)·80) >> 1)` (emulated `[C]` map) | I |
| `0x00643340` | `sub_00643340_IsoPxToMacroTile` | iso `(px, py)` → macro-tile `(tx, ty)` with neg trunc-div `-1` (emulated `[C]` map) | I |
| `0x006433C0` | `sub_006433C0_RoomCornerToIsoPx` | macro-tile corner → `((tx − ty)·80 − 80, (tx + ty)·40 + 80)` (emulated `[C]` map) | I |
| `0x00643470` | `sub_00643470_SubtileToIsoOffset` | subtile → `((sx − sy)·16 − 16, (sx + sy)·8 + 16)` (emulated `[C]` map) | I |
| `0x00643510` | `sub_00643510_IsoPxToSubtile` | iso `(px, py)` → `((2·py + px) >> 5, (2·py − px) >> 5)` (emulated `[C]` map) | I |
| `0x0064C0C0` | `sub_0064C0C0_RoomUnitsSortByIsoY` | single-pass stable bubble sort of `room->unitList` by `UnitGetIsoY` (emulated `[C]` map) | I |
| `0x0066D3B0` | `sub_0066D3B0_AnimTileStepRoom` | advances 8.8 fixed-point `AnimTileNode` frames and toggles entry hidden bit `8` | I |
| `0x0066D410` | `sub_0066D410_AnimTileStepNearRooms` | runs `AnimTileStepRoom` across `room->nearRooms` | I |
| `0x006B87A0` | `sub_006B87A0_D3dDrawWallOrtho` | D3D orthographic wall tile submission (quads per 32×32 block) | I |
| `0x006B8950` | `sub_006B8950_D3dDrawWallPersp` | D3D perspective wall tile submission (subdivided 3×5 mesh per block) | I |
| `0x006B8E90` | `sub_006B8E90_D3dDrawWallOpaque` | D3D vtable `+0x9C` dispatch between `D3dDrawWallPersp` and `D3dDrawWallOrtho` | I |
| `0x006B97D0` | `sub_006B97D0_D3dPerspInit` | initializes `8192`-entry reciprocal-Z LUT `g_D3dPerspRecipZ` (emulated `[C]` map) | I |
| `0x006B9860` | `sub_006B9860_D3dPerspProject` | D3D vtable `+0x64` fixed-point 3D perspective projection (emulated `[C]` map) | I |
| `0x006B9910` | `sub_006B9910_D3dPerspProjectUnit` | D3D vtable `+0x68` unit perspective projection + depth scale | I |

Data globals: `data:g_WallLightPointCount@0x006DB9D8`, `data:g_ScreenWidth@0x0071146C`, `data:g_ScreenHeight@0x00711470`, `data:g_PerspectiveUser@0x0072DA48`, `data:g_PerspectiveLevel@0x0072DA4C`, `data:g_LowQualityFlag@0x0072DA50`, `data:g_GfxDriverVtables@0x0072DA80`, `data:g_GlideVtable@0x0072F178`, `data:g_DdVtable@0x0072F6D0`, `data:g_D3dVtable@0x0074BF28`, `data:g_GdiVtable@0x0074C4A8`, `data:g_CamY@0x007A5208`, `data:g_CamX@0x007A520C`, `data:g_PanelMode@0x007A5210`, `data:g_PanelShiftX@0x007A5214`, `data:g_ViewHeight@0x007A521C`, `data:g_ViewWidth@0x007A5220`, `data:g_GfxBackendId@0x007C8CB0`, `data:g_pGfxVtable@0x007C8CC0`, `data:g_D3dPerspRecipZ@0x00981748`.

## Walkthrough

### 1. Graphics backend selection & abstract blit vtable boundary ([ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md))

- [I] **Backend table and `-w` vs fullscreen selection (`0x004065A9`, `0x00405CB3`–`0x00405D3B`, `0x004F52E0`).** `fn:sub_004064C0_GameMain@0x004064C0` clears `cfg+0x0B` (`-opengl`) unconditionally and, whenever `cfg+0x0A` (`-3dfx`) is `0`, overwrites `cfg+0x0D` (`-d3d`) with `(cfg+0x08 == 0)` (`!windowed`). `fn:sub_00405C30_InitGame@0x00405C30` then chooses `mode`:
  1. `cfg+0x0A != 0` (`-3dfx`) → `mode = 4` (**Glide**, `data:g_GlideVtable@0x0072F178`).
  2. Else `cfg+0x08 != 0` (`-w`) → `mode = 1` (**GDI windowed**, `data:g_GdiVtable@0x0074C4A8`; `fn:sub_004776E0_RenderModeSetWindowed@0x004776E0` sets `data:g_RenderMode@0x00712CCC = 1`).
  3. Else `cfg+0x0D != 0` (always true on fullscreen without `-3dfx`) → `mode = 6` (**Direct3D**, `data:g_D3dVtable@0x0074BF28`).
  4. Else → `mode = 3` (**DirectDraw**, `data:g_DdVtable@0x0072F6D0`, unreachable via `GameMain` post-parse unless patched or bypassed).
  `data:g_GfxDriverVtables@0x0072DA80` holds `{NULL, 0x0074C4A8, NULL, 0x0072F6D0, 0x0072F178, NULL, 0x0074BF28, NULL}` — OpenGL (`5`) is `NULL` and prints `"Unsupported video mode - 5"` (`0x004F53C9`). `fn:sub_004F5050_GfxShutdown@0x004F5050` maps `1, 3, 4, 5, 6` to Critical Errors `21..25`.
- [I] **Abstract blit vtable boundary (`data:g_pGfxVtable@0x007C8CC0`, 43 slots `+0x00..+0xA8`).** World rendering stops at these dispatchers:

| Vtable offset | Wrapper | GDI (`1`) | DDraw (`3`) | Glide (`4`) | D3D (`6`) | Role | Tag |
|---|---|---|---|---|---|---|---|
| `+0x60` | `fn:sub_004F6670_DrvPerspSetOrigin@0x004F6670` | stub | stub | `0x0050DD50` | `0x006B9850` | set 16.16 perspective origin | [I] (`0x004F6670`) |
| `+0x64` | `fn:sub_004F6760_DrvPerspProject@0x004F6760` | stub | stub | `0x0050DD60` | `0x006B9860` | project `(wx, wy, z)` → `(px, py)` | [I] (`0x004F6760`) |
| `+0x68` | `fn:sub_004F67C0_DrvPerspProjectUnit@0x004F67C0` | stub | stub | `0x0050DE10` | `0x006B9910` | project unit + set depth scale | [I] (`0x004F67C0`) |
| `+0x6C` | `fn:sub_004F6830_DrvPerspResetScale@0x004F6830` | stub | stub | `0x0050DF00` | `0x006B9A00` | reset per-unit perspective scale | [I] (`0x004F6830`) |
| `+0x7C` | `fn:sub_004F68E0_DrvDrawFloorRoof@0x004F68E0` | `0x006C95D0` | `0x005132C0` | `0x0050D6A0` | `0x006B9170` | draw floor/roof DT1 tile + light grid | [I] (`0x004F68E0`) |
| `+0x80` | `fn:sub_004F6450_DrvDrawCelPerspective@0x004F6450` | `0x006C8910` | `0x00512410` | `0x0050ACC0` | `0x006B6730` | perspective wall-aligned cel | [I] (`0x004F6450`) |
| `+0x84` | `fn:sub_004F6480_DrvDrawCel@0x004F6480` | `0x006C84B0` | `0x00511FB0` | `0x0050B0D0` | `0x006B6B40` | 2D sprite/overlay cel draw | [I] (`0x004F6480`) |
| `+0x90` | `fn:sub_004F6540_DrvDrawShadow@0x004F6540` | `0x006C87E0` | `0x005122E0` | `0x0050B690` | `0x006B7000` | projected unit shadow cel | [I] (`0x004F6540`) |
| `+0x9C` | `fn:sub_004F6920_DrvDrawWallOpaque@0x004F6920` | `0x006C94B0` | `0x005131B0` | `0x0050D4C0` | `0x006B8E90` | opaque wall DT1 tile | [I] (`0x004F6920`) |
| `+0xA0` | `fn:sub_004F6950_DrvDrawWallAlpha@0x004F6950` | `0x006C93A0` | `0x005130A0` | `0x0050D490` | `0x006B8E60` | alpha-blended wall DT1 tile | [I] (`0x004F6950`) |
| `+0xA4` | `fn:sub_004F6980_DrvDrawShadowTile@0x004F6980` | `0x006C9290` | `0x00512F90` | `0x0050CD40` | `0x006B86F0` | orientation-13 DT1 shadow tile | [I] (`0x004F6980`) |

### 2. Coordinate projection, inverse pick, perspective mode, viewport & camera shake

- [C] **Orthographic world ↔ isometric pixel transforms (ADR-0015 I/O map, `run:2026-12-20-renderer-emu`).** All integer arithmetic is 32-bit signed two's complement (`sar` for `>>`, x86 `idiv` truncating toward zero):
  - **Subtile → iso px (`fn:sub_00643260_SubtileToScreen@0x00643260`, `25/25`):** `px = (sx − sy) << 4`, `py = (sx + sy) << 3` (`32 × 16` px diamond per subtile, `160 × 80` px per `5×5` macro-tile).
  - **16.16 dynamic path → iso px (`fn:sub_0064FB90_PathSetPoint@0x0064FB90` + `fn:sub_00643290_SubtileToIso@0x00643290`, `25/25`):** `u = (u32)path.posX >> 11`, `v = (u32)path.posY >> 11`; `path.isoX = (u − v) >> 1`, `path.isoY = (u + v) >> 2`. Static units (`type ∈ {2, 4, 5}`) store integer `(sx, sy)` at `StaticPath+0x0C/+0x10` (`fn:sub_006203B0_UnitGetPosXFp@0x006203B0` returns `sx << 16`) and precomputed `(isoX, isoY)` at `+0x04/+0x08` (`fn:sub_00620650_UnitGetIsoX@0x00620650`, `fn:sub_006206B0_UnitGetIsoY@0x006206B0`).
  - **Macro-tile → iso px (`fn:sub_00643310_MacroTileToIsoPx@0x00643310`, `20/20`):** `px = (tx − ty) * 80`, `py = ((tx + ty) * 80) >> 1`. Room entries (`sub_0066DDE0_TileEntryInit`, `sub_0066DC50_RoomTileAdd`, `sub_0066DF40_RoomShadowAdd`) store tile pixel origin from `(tx, ty + 1)` plus `py += 40` (`0x28`), which shifts every tile's origin to its south-west bottom corner (`ty + 1`, explaining `ty -= 1` when binning!).
  - **Room corner → iso px (`fn:sub_006433C0_RoomCornerToIsoPx@0x006433C0`, `6/6`):** `px = (tx − ty) * 80 − 80`, `py = (tx + ty) * 40 + 80` (used by `fn:sub_00619C40_RoomGetIsoBounds@0x00619C40`). Subtile variant `fn:sub_00643470_SubtileToIsoOffset@0x00643470` (`6/6`): `px = (sx − sy) * 16 − 16`, `py = (sx + sy) * 8 + 16`.
  - **Iso px → subtile (`fn:sub_00643510_IsoPxToSubtile@0x00643510`, `24/24`):** `sx = (2·py + px) >> 5`, `sy = (2·py − px) >> 5`.
  - **Iso px → macro-tile (`fn:sub_00643340_IsoPxToMacroTile@0x00643340`, `40/40`):** `u = 2·py + px`, `v = 2·py − px`; `tx = (u < 0) ? trunc(u / 160) − 1 : trunc(u / 160)` (likewise `ty` from `v`). Note the off-by-one for exact negative multiples of `160` (`−160 → −2`, not `−1`; `iso_macro_floor_div` mutation fails `6` cases). (run:2026-12-20-renderer-emu)
- [C] **Screen-to-world mouse pick (`fn:sub_0045AFF0_ScreenToWorldPick@0x0045AFF0`, `48/48`).** Given screen `(x, y)`:
  1. If `GfxIsPerspective() != 0` (`g_PerspectiveUser != 0 && g_PerspectiveLevel != 0`):
     `y = y + trunc(y / −40)` (`0x0045B012` `imul 0x99999999; sar 4; add sign`);
     `halfW = trunc(g_ScreenWidth / 2)`;
     `x = x + trunc((40 − trunc(y / 4)) * (x − halfW) / halfW)`.
  2. `y += g_CamY`; `x += g_CamX − g_PanelShiftX`.
  3. Call `IsoPxToSubtile(&x, &y)`.
  (`pick_skip_persp` mutation fails `15` cases; `Levels.NoPer = 1` sets `g_PerspectiveLevel = 0`, disabling step 1 cleanly.) (run:2026-12-20-renderer-emu)
- [C] **3D perspective projection (`fn:sub_006B97D0_D3dPerspInit@0x006B97D0`, `fn:sub_006B9860_D3dPerspProject@0x006B9860`, `25/25`).** Identical fixed-point math in Glide (`fn:sub_0050DD60_GlidePerspProject@0x0050DD60`) and Direct3D:
  ```c
  // fn:sub_006B97D0_D3dPerspInit@0x006B97D0: 8192-entry reciprocal-Z LUT at 0x00981748
  for (int i = -4096; i < 4096; i++) {
      int k = (i < -2998) ? -2999 : ((i > 2998) ? 2999 : i);
      g_D3dPerspRecipZ[i + 4096] = 0x2EE000 / (k - 3000);   // 3072000 / (k - 3000)
  }
  // fn:sub_006B9860_D3dPerspProject@0x006B9860(wx_fp, wy_fp, z_px, &sx, &sy)
  int u = ((wx_fp - originX_fp) * 24) >> 16;                // 24 units/subtile
  int v = ((wy_fp - originY_fp) * 24) >> 16;
  int s = (u + v) * 0x2D4;                                  // 724/1024 ≈ 1/sqrt(2)
  int h = z_px * 0x4CC;                                     // 1228/1024 ≈ 1.2 vertical scale
  int idx = (((s * 0x376 + (h << 9)) >> 20) - 0x1000) & 0x1FFF; // 0x376=886 ≈ cos(30°)*1024
  int r = g_D3dPerspRecipZ[idx];
  *sx = (((v - u) * r * 0x2D4) >> 20) + screenW / 2;
  *sy = (((h * 0x376 - (s << 9)) >> 10) * r >> 20) + screenH / 2 - 32;
  ```
  `fn:sub_004F66E0_DrvPerspInRange@0x004F66E0` culls units whose `|wx − ox| > 0x320000` or `|wy − oy| > 0x320000` (`±50` subtiles from the perspective camera origin). `fn:sub_006B9910_D3dPerspProjectUnit@0x006B9910` (and `fn:sub_0050DE10_GlidePerspProjectUnit@0x0050DE10`) uses `sy = screenH/2 − 16 + ((s·−0x200 >> 10)·r >> 20)` and computes per-unit depth scale `deltaY * (isSpecialObj ? 0x4CC : 0x466) >> 10`, reset after `UnitDraw` by `fn:sub_004F6830_DrvPerspResetScale@0x004F6830`. (run:2026-12-20-renderer-emu)
- [I] **Resolutions, panel shift, camera centering and screen shake (`0x0044BA20`, `0x0045AEA0`, `0x0044C990`, `0x00476D40`).**
  - `fn:sub_0044BA20_ClientSetResolution@0x0044BA20`: mode `0 → (640, 480)`, mode `2 → (800, 600)`, `g_ViewWidth = W`, `g_ViewHeight = H − 40` (`440` or `560`). `InitGame` forces registry `Resolution = 0` when Classic (`!HasExpansionMpq`).
  - `fn:sub_0045AEA0_ViewportSetPanelMode@0x0045AEA0`: mode `0` (`g_PanelShiftX = 0`, viewport `[0, 0, W, H−40]`), mode `1` right panel (`g_PanelShiftX = −W/4`, viewport `[0, 0, W − W/4, H−40]`), mode `2` left panel (`g_PanelShiftX = +W/4`, viewport `[?, 0, W + W/4, H−40]`), mode `3` both panels (`g_PanelShiftX = 0`, `WorldDraw` skipped at `0x0044CB1E`). `fn:sub_0045AFC0_CameraGetScreenX@0x0045AFC0` returns `g_CamX − g_PanelShiftX`; `fn:sub_0045AFD0_CameraGetScreenY@0x0045AFD0` returns `g_CamY − 8`.
  - `fn:sub_00476000_ViewCtxSetRect@0x00476000`: tile clip rect is `[−80, −80, W + 80, H − 47]` in orthographic mode, widened to `[−125, −110, W + 110, H − 47]` when `GfxIsPerspective() != 0`.
  - `fn:sub_0044C990_ClientRenderFrame@0x0044C990`: sets `camX = UnitGetIsoX(localPlr) − viewW/2`, `camY = UnitGetIsoY(localPlr) − viewH/2` directly every frame (no smoothing/lerp), tracks per-frame scroll delta `(0x007A0678, 0x007A067C)` for weather particles, then calls `fn:sub_00476D40_CameraShakeApply@0x00476D40`.
  - `fn:sub_00476A80_ClientScreenShake@0x00476A80` / `CameraShakeApply`: trapezoidal amplitude over `t = GetTickCount() − startMs` with phases `rampUp (0x007B8D14)`, `hold (0x007B8D18)`, `rampDown (0x007B8D1C)`. When `amp != 0`, draws `shakeX = RNG_RangeOffset(&localPlr->seed, −amp, 2·amp)` and `shakeY = RNG_RangeOffset(&localPlr->seed, −amp, 2·amp)` (two client RNG draws!), adds `(shakeX, shakeY)` to `(camX, camY)`, and in perspective mode `WorldDraw` (`0x00476C0C`) converts `(shakeX << 16, shakeY << 16)` through `IsoPxToSubtile` and adds it to the perspective camera origin.

### 3. Visible-room frustum, macro-tile binning and 8-pass painter's order

```mermaid
flowchart TD
  F["ClientRenderFrame (0x0044C990)"] --> U["ViewCtxUpdate -> WorldDrawListBuild (0x004DDB70)"]
  U --> C["RoomForEachNear -> WorldRoomCollect (0x004DD7C0)"]
  C --> G["N x N DrawCell grid (3000-node pool)"]
  G --> W["WorldDraw (0x00476BC0)"]
  W --> P0["Pass 0: Arcane starfield (74) / Arreat clouds (120)"]
  P0 --> P1["Pass 1 (mask&1): Lower walls 16..19 (cell+0x20)"]
  P1 --> P2["Pass 2: Floors layers 1-2 + DrawEdges (0x004DE730)"]
  P2 --> P3["Pass 3: Ground rain splashes & mud ripples (0x00473C00)"]
  P3 --> P4["Pass 4 (mask&8): Flat units, DT1 shadows (13), unit shadows (cell+0x10), layer-0 walls (cell+0x14)"]
  P4 --> P5["Pass 5: Diagonal scan cell+0x14 upper walls (1..14) then cell+0x18 standing units"]
  P5 --> P6["Pass 6 (mask&2): Roofs (15) layers 1..4 (cell+0x1C)"]
  P6 --> P7["Pass 7: Falling rain/snow & lightning (0x00473910) + fade rect (0x004DC000)"]
```

- [I] **Grid sizing & room/tile frustum culling (`fn:sub_004DCE60_DrawGridResize@0x004DCE60`, `fn:sub_004DDB70_WorldDrawListBuild@0x004DDB70`, `fn:sub_004DD7C0_WorldRoomCollect@0x004DD7C0`).**
  - Grid dimension `N = (viewW / 160 + 11) + (viewH / 80 + 11)` (`31` at `640×480` → `961` cells; `34` at `800×600` → `1 156` cells). Top-left macro-tile origin `(gridOriginX, gridOriginY) = IsoPxToMacroTile(camX, camY)` with `gridOriginX -= 3`, `gridOriginY -= (viewW / 160 + 11)`.
  - View frustum rect `viewBox = [camX, camY, camX + viewW, camY + viewH]`, expanded by `(−48, −48, +48, 0)` in perspective mode (`0x004DDBC6`).
  - `RoomForEachNear` visits `playerRoom->nearRooms` in array order. Each room's iso bounds `[rL, rT, rR, rB]` (`RoomGetIsoBounds`) are culled unless `rL <= viewR && rT <= viewB + 400 && viewL − 200 <= rR && viewT <= rB` (`0x004DD7F1`–`0x004DD810`).
  - Each wall tile (`DUNGEON_GetWallTiles`) computes `(tx, ty) = IsoPxToMacroTile(tile.x, tile.y)` with **`ty -= 1`**, clips with `tile.x <= viewR && viewL <= tile.x + 160 && yAdj + h <= viewB && viewT <= yAdj − h` (where `yAdj = tile.y − (u16)dt1.roof_height`, `h = *(s32*)(dt1 + 8)` is negative height), checks `MacroTileInGrid(tx, ty)`, and routes into one of four buckets:
    1. `(entry.flags & 0x1C000) == 0` → `DrawGridAddShadowOrLayer0` (`cell+0x10`? Note: `0x004DD550` appends to `cell+0x10` with `kind = 1` and sets `passMask |= 8`, while `0x004DEF80(cell, 1, ctx)` in Pass 4 also scans `cell+0x14` for `(flags & 0x1C000) == 0`).
    2. `orientation == 15` (roof) → `DrawGridAddRoof` (`cell+0x1C`, `passMask |= 2`).
    3. `orientation ∈ 16..19` (lower walls) → `DrawGridAddLowerWall` (`cell+0x20`, `passMask |= 1`).
    4. `orientation ∈ 1..14` (upper walls, including special tiles `10`/`11`) → `sub_004DD180_DrawGridAddUpperWall` (`cell+0x14`, also runs wall cutaway!).
  - Shadow tiles (`DUNGEON_GetShadowTiles`, orientation `13`) likewise do `ty -= 1` and append to `cell+0x10` (`kind = 1`, `passMask |= 8`).
  - **Layer-order insertion quirk (`0x004DD180`, `0x004DD350`, `0x004DD460`):** `cell+0x14`, `cell+0x20`, and `cell+0x1C` insert by ascending layer `(flags >> 14) & 7`, but the traversal condition `while (cur->next != NULL)` skips comparing against the tail node (so a 2-tile cell always appends the second tile after the first regardless of layer!).
  - **Node pool cap (`3 000`):** Every binning helper (`0x004DCFA0`, `0x004DD180`, `0x004DD350`, `0x004DD460`, `0x004DD550`, `0x004DD600`, `0x004DD6E0`) increments `ViewContext.nodeCount (+0xEA9C)` and silently drops any node once `>= 3 000`.
- [I] **Floors, animated lava, `FloorFilter`, `DrawEdges`, and DT1 `flags16` (`0x004DE730`, `0x004DE410`, `0x0066D3B0`, `0x004CAD60`).**
  - Pass 2 (`WorldDrawFloors`) walks `nearRooms` directly (not via `DrawGrid`), drawing layer `1` then layer `2` (`(entry.flags >> 14) & 7`). `Levels.FloorFilter (+0x214)` passes `filterFlag = (FloorFilter != 0 && layer == 1)` into `DrvDrawFloorRoof`. `Levels.DrawEdges (+0x09)` activates **only when `DrawEdges != 0`, `panelMode == 0`, and resolution is `800×600` (`mode == 2`)** (`0x004DE798`), drawing 3-tile border strips via `WorldDrawEdgeStrip` whenever the player is within `30`/`33` (NW) or `23`/`25` (SE) subtiles of the rendered floor min/max bounds.
  - **Animated lava (`animated = 1`, `flags16 & 0x0100`):** `sub_0066D440_AnimTilesBuild` builds an `AnimTileNode` ordered by `rarity = 0..N-1` (marking frames `1..N-1` hidden with `entry.flags |= 8`). Every client tick (`sub_0044C790_ClientTick → 0x0061AEF0 → 0x0066D410 → sub_0066D3B0_AnimTileStepRoom@0x0066D3B0`), each `AnimTileNode` sets `flags |= 8` on `frames[curFrameFp >> 8]`, advances `curFrameFp = (curFrameFp + 0x50) % (numFrames << 8)`, and clears `flags &= ~8` on the new frame (`0x50/256 = 0.3125` frames/tick → `10` frames in `32` ticks). In `WorldDrawFloorTile`, `flags16 & 0x0100` also skips the light grid and fills full-bright `(0xFF, 0xFF, 0xFF, 0xFF)`.
  - **Water splashes (`flags16 & 0x0002`):** In `WorldDrawFloorTile` (`0x004DE5BA`), tiles with `flags16 & 2` roll `RNG_RangeOffset(&localPlr->seed, 0, 1000)` on floor-splash / mud-ripple intervals (`> 3` ticks for rain, `> 25` ticks for `Levels.Mud`) and spawn splash/ripple effects (`0x00472DA0` / `0x00472EC0`).
  - [C] **`animated = 4` (`flags16 & 0x0400`) & complete DT1 `u16 +0x06` bitmask (`fn:sub_004CAD60_FloorTileMaterial@0x004CAD60`, `33/33` emulated cases):** Phase 1 found `animated = 4` exclusively on 181 tiles of `expansion/siege/snow.dt1` and `cliff.dt1`. `FloorTileMaterial` proves `+0x06` is a single 16-bit attribute/material mask: `0x0001` no-cutaway (`flags |= 4`), `0x0002` water/liquid, `0x0004` wall-box (`flags |= 0x800`), `0x0100` self-lit animated lava, and footstep material priority `0x0020 → 1`, `0x0008 → 2`, `0x0010 → 3`, `0x0040 → 4`, `0x0080 → 6`, **`0x0400 → 5` (snow footsteps)** (`0x004CAEB0`). (run:2026-12-20-renderer-emu)
- [I] **Unit classification (flat vs standing), diagonal scan, `LOSDraw`, overlays, and `SizeX = 3` bosses (`0x004DDA58`, `0x00464860`, `0x004DC7B0`).**
  - In `WorldRoomCollect` (`0x004DDA58`–`0x004DDB48`), every unit in `RoomGetSortedUnits(room)` computes `(tx, ty) = IsoPxToMacroTile(UnitGetIsoX(u), UnitGetIsoY(u))` (NO `ty -= 1`!).
  - Flat units — tested by `fn:sub_00464860_UnitFlatDrawTest@0x00464860` (dead player `mode 17`; dead monster `mode 12` unless `MonStats2.unflatDead`; objects with `Objects+0x1B7 & 2` or `mode 2 && Objects+0x1B7 & 1`; missiles with `flags1 & 0x10000`; ground items `mode 3`) OR `unit->flags1 & 0x100000` — append to `cell+0x10` (`Pass 4`, drawn BEFORE upper walls and standing units).
  - Standing units append to `cell+0x18` (`Pass 5`, drawn AFTER `cell+0x14` upper walls of the same macro-tile cell), and when `unit->flags2 & 0x80` (LOS-visible last frame), also append a projected shadow node (`kind = 2`) to `cell+0x10` (`Pass 4` → `fn:sub_00471620_UnitShadowDraw@0x00471620`).
  - [C] **Inter-unit sort & single-pass bubble-sort quirk (`fn:sub_0064C0C0_RoomUnitsSortByIsoY@0x0064C0C0`, `25/25` emulated cases):** Sorts `room->unitList` by ascending `UnitGetIsoY(u)` (`<`, stable on ties), but because `0x0064C149` jumps back to `0x0064C0E2` while `ESI == 0`, each call executes only **one bubble pass per frame** (`sort_multi_pass` fails `12` cases, `sort_unstable_tie` fails `6`). Units from multiple overlapping rooms in the same `DrawCell` append in `nearRooms` order. **Multi-tile bosses (`SizeX = 3`):** binned and sorted solely by their single center anchor (`UnitGetIsoX/Y`); no footprint splitting occurs. (run:2026-12-20-renderer-emu)
  - Inside `fn:sub_004DC7B0_WorldUnitDraw@0x004DC7B0`: skips hidden (`flags2 & 0x40000`), dead player without state `7` (`shrink`/corpse?), attached units (`state 143` / `146`, which instead render recursively inside their host's COF layer `0x0E` `S7` per [client/0002](0002-cof-compositing-and-palettes.md)); enforces `Levels.LOSDraw` via `fn:sub_004DC710_UnitLosDrawCheck@0x004DC710` (hides live monsters, other players, missiles, and ground items failing `COLL_LineOfSight(localPlr, unit, 2)`); then calls `fn:sub_00471EC0_UnitDraw@0x00471EC0` → `CompositeUnitDraw` (`PreDraw = 1` overlays → COF layers `0..L-1` → `PreDraw = 0` overlays) or non-composite missile/item draw + `PreDraw = 0` overlays.
- [I] **Pass 0 backgrounds & Pass 6 roofs (`0x00476D80`, `0x00476F60`, `0x004DEA70`).** Level `74` (`ArcaneStarfieldDraw`) draws 256 drifting stars; Level `120` (`ArreatCloudsDraw`) blits `summit01` parallax tiles + 10 drifting `cloud01` sprites. Pass 6 (`WorldDrawRoofs`) scans layers `1..4` across all `cell+0x1C` roof lists, shifts `screenY` upward by unsigned `*(uint16_t *)(dt1 + 4)` (`roof_height`), clips against `ViewContext.clipRect`, and calls `DrvDrawFloorRoof`.

## Data touched

- `tbl:Levels.txt:NoPer`, `tbl:Levels.txt:Pal`, `tbl:Levels.txt:DrawEdges`, `tbl:Levels.txt:LOSDraw`, `tbl:Levels.txt:FloorFilter`, `tbl:Levels.txt:BlankScreen`, `tbl:Levels.txt:Mud`
- `tbl:Objects.txt:DrawUnder` (`Objects+0x1B7`), `tbl:MonStats2.txt:unflatDead`
- `fmt:dt1` (`+0x04` `roof_height` u16, `+0x06` `flags16` u16, `+0x08` `height` s32, `+0x20` `rarity` s32)
- `struct:ViewContext+0x00`, `struct:DrawCell+0x00`, `struct:DrawNode+0x00`, `struct:AnimTileNode+0x00`

## Dead ends

- Expected `RoomUnitsSortByIsoY` (`0x0064C0C0`) to perform a complete multi-pass bubble sort per frame; ADR-0015 emulation caught that `0x0064C149` jumps back to `test esi, esi` (`0x0064C0E2`) without resetting `cur/next`, making it a single-pass bubble sort per frame.
- Expected DT1 `animated = 4` (bit 10 of `+0x06`) to be a tile animation flag; following the 5th caller of `DUNGEON_GetFloorTiles` (`0x004CACE0` → `0x004CAD60`) proved it is Act V snow footstep material `5`.
- Expected `Levels.Layer` or `Levels.Portal` to be read by the client world renderer; neither has a reader in `0x00476BC0` or `0x004DC700`–`0x004DF600`.

## Open questions

- Live client harness verification (Plan 0079 Phase 3, slot 1) of world-to-screen coordinates, macro-tile diagonal pass order, and unit draw order against `tools/renderer_model.py`.
