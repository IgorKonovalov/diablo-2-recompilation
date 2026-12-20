---
spec: client/renderer
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [drlg/room-tiles, sim/frame, client/compositing, client/overlays, rng]
consumed_by: []
tags: {C: 77, I: 72, L: 2}
updated: 2026-12-20
---

# Isometric world renderer, projection, draw passes, wall fade, lighting and weather

## Purpose

Given active rooms of DT1 tiles ([drlg/room-tiles](../drlg/room-tiles.md)) and positioned client units, items,
missiles and overlays ([client/compositing](compositing.md), [client/overlays](overlays.md)), the world renderer
selects the active graphics backend, projects world subtile and 16.16 fixed-point coordinates to screen pixels (both
orthographic and 30°-pitch 3D perspective), inverts mouse screen picks, culls visible rooms into an `N × N` macro-tile
`DrawGrid`, executes all eight painter's draw passes, fades indoor roofs and occluding walls (`0x400`), rebuilds the
per-tick `48 × 48` subtile light grid from ambient and dynamic light sources, and ticks/draws client weather particles.

Scope stops at the renderer's abstract blit submission vtable (`data:g_pGfxVtable@0x007C8CC0`) per
[ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md): screen coordinates, source DT1/cel descriptors,
clip rectangles, blend/alpha parameters and `.pl2` shade or RGB vertex light values are specified, while Win32/GDI,
DirectDraw, Direct3D and Glide surface/texture wrappers stay out of scope. Every random draw in this spec (camera
shake, water splashes, champion light RGB, missile light flicker, weather) touches only client-local unit seeds and
never steps any server seed.

## Entry points

| When | Function | Tag |
|---|---|---|
| Startup backend selection (`-3dfx`, `-w`, fullscreen D3D) and driver vtable init | `fn:sub_004064C0_GameMain@0x004064C0`, `fn:sub_00405C30_InitGame@0x00405C30`, `GfxInitDriver` (`0x004F52E0`), `fn:sub_004776E0_RenderModeSetWindowed@0x004776E0` | [C] `-w` GDI (`run:2026-12-20-renderer-live`); [I] fullscreen/Glide/DDraw (`0x004065A9`, `0x00405CB3`–`0x00405D3B`, `0x004F52E0`) |
| Perspective mode toggle & per-level `Levels.NoPer` gate | `GfxSupportsPerspective` (`0x004F51C0`), `GfxSetPerspectiveLevel` (`0x004F5190`), `fn:sub_004F51D0_GfxIsPerspective@0x004F51D0`, `PerspectiveOptionSet` (`0x0047D130`) | [I] (`0x004F5190`, `0x004F51C0`, `0x004F51D0`, `0x0047D130`) |
| Orthographic coordinate transforms & inverse screen pick | `fn:sub_00643260_SubtileToScreen@0x00643260`, `fn:sub_00643290_SubtileToIso@0x00643290`, `fn:sub_00643310_MacroTileToIsoPx@0x00643310`, `fn:sub_00643340_IsoPxToMacroTile@0x00643340`, `fn:sub_006433C0_RoomCornerToIsoPx@0x006433C0`, `fn:sub_00643470_SubtileToIsoOffset@0x00643470`, `fn:sub_00643510_IsoPxToSubtile@0x00643510`, `fn:sub_0045AFF0_ScreenToWorldPick@0x0045AFF0` | [C] (`run:2026-12-20-renderer-emu`, `run:2026-12-20-renderer-live`) |
| 3D perspective LUT init & coordinate projection | `fn:sub_006B97D0_D3dPerspInit@0x006B97D0`, `fn:sub_006B9860_D3dPerspProject@0x006B9860`, `fn:sub_006B9910_D3dPerspProjectUnit@0x006B9910`, `fn:sub_0050DD60_GlidePerspProject@0x0050DD60`, `fn:sub_0050DE10_GlidePerspProjectUnit@0x0050DE10` | [C] D3D init/project (`run:2026-12-20-renderer-emu`); [I] unit scale & Glide (`0x006B9910`, `0x0050DD60`, `0x0050DE10`) |
| Resolution, panel shift, camera centering & screen shake | `fn:sub_0044BA20_ClientSetResolution@0x0044BA20`, `fn:sub_0045AEA0_ViewportSetPanelMode@0x0045AEA0`, `fn:sub_00476000_ViewCtxSetRect@0x00476000`, `fn:sub_0044C990_ClientRenderFrame@0x0044C990`, `fn:sub_00476A80_ClientScreenShake@0x00476A80`, `fn:sub_00476D40_CameraShakeApply@0x00476D40` | [C] `800×600`, panel modes `0..3`, camera (`run:2026-12-20-renderer-live`); [I] `640×480` & shake (`0x0044BA20`, `0x00476A80`, `0x00476D40`) |
| Per-frame `DrawGrid` build, room cull, unit sort & 8-pass `WorldDraw` | `fn:sub_004DDB70_WorldDrawListBuild@0x004DDB70`, `fn:sub_004DD7C0_WorldRoomCollect@0x004DD7C0`, `fn:sub_0064C0C0_RoomUnitsSortByIsoY@0x0064C0C0`, `fn:sub_00476BC0_WorldDraw@0x00476BC0` | [C] grid build, sort, 8-pass order (`run:2026-12-20-renderer-emu`, `run:2026-12-20-renderer-live`); [I] frustum cull & pool cap (`0x004DD7C0`) |
| Floor pass, animated lava & DT1 `flags16` material decoding | `fn:sub_004DE730_WorldDrawFloors@0x004DE730`, `fn:sub_004DE410_WorldDrawFloorTile@0x004DE410`, `fn:sub_0066D3B0_AnimTileStepRoom@0x0066D3B0`, `fn:sub_004CAD60_FloorTileMaterial@0x004CAD60` | [C] floor pass & `FloorTileMaterial` (`run:2026-12-20-renderer-emu`, `run:2026-12-20-renderer-live`); [I] lava step & `DrawEdges`/`FloorFilter` (`0x004DE410`, `0x0066D3B0`) |
| Indoor Pop fade, occluding wall cutaway & roof/wall draw passes | `fn:DRLG_PresetPopsUpdate@0x006671E0`, `fn:sub_00667060_PresetPopSet@0x00667060`, `fn:sub_004DD060_WallCutawayTest@0x004DD060`, `fn:sub_004DD180_DrawGridAddUpperWall@0x004DD180`, `fn:sub_004DEF80_DrawCellWallsFiltered@0x004DEF80`, `fn:sub_004DF1C0_WorldDrawWallsAndUnits@0x004DF1C0`, `fn:sub_004DEA70_WorldDrawRoofs@0x004DEA70` | [C] Pop trigger, cutaway test, 2D snaps (`run:2026-12-20-renderer-emu`, `run:2026-12-20-renderer-live`); [I] 3D `500 ms` lerp & `flags & 4` skip (`0x004DD180`, `0x004DEB3F`) |
| Ambient light, light sources, `48×48` subtile light grid & sampling | `fn:sub_00474550_RoomGetAmbientLight@0x00474550`, `fn:sub_00460930_UnitStatLightRadius@0x00460930`, `fn:sub_00475800_LightGridRebuild@0x00475800`, `fn:sub_00474080_LightOctDist@0x00474080`, `fn:sub_004748D0_LightApplyCircle@0x004748D0`, `fn:sub_004747C0_LightGridAccum@0x004747C0`, `fn:sub_00475AA0_LightGridSample@0x00475AA0` | [C] (`run:2026-12-20-renderer-emu`, `run:2026-12-20-renderer-live`); [I] quest ambient, LOS shadowcast & 2D/3D tile shading (`0x0046BDD0`, `0x00474D70`, `0x004DDEF0`, `0x006B9780`) |
| Client weather particles (rain, mud, lightning, Act V snow & blizzard) | `fn:sub_00473F50_WeatherUpdate@0x00473F50`, `fn:sub_004726F0_WeatherSelectActMode@0x004726F0`, `fn:sub_00472400_WeatherApplyLevelParams@0x00472400`, `fn:sub_00473C00_WeatherGroundDraw@0x00473C00`, `fn:sub_00473910_WeatherTick@0x00473910` | [C] Pass-3 call order (`0x00473C00`, `run:2026-12-20-renderer-live`); [I] weather selection & particle loops (`0x00472400`–`0x00473F50`) |

## Inputs

### Formats and tables

| Anchor | Used for |
|---|---|
| [dt1.md](../../formats/dt1.md#render-facing-tile-header-survey-plan-0079-phase-1) (fmt:dt1) | DT1 tile header `+0x04` `roof_height` (`u16` runtime shift, `80..240` on all `638` `LvlTypes`-referenced orientation-15 roofs), `+0x06` `flags16` (`u16` attribute/material bitmask), `+0x08` `height` (`i32`), `+0x20` `rarity` (`i32`, `0..9` frame order on animated lava); orientations `0` (floor), `1..14` (upper walls / `13` shadow), `15` (roof), `16..19` (lower walls) |
| `tbl:Levels.txt:NoPer`, `tbl:Levels.txt:Pal`, `tbl:Levels.txt:DrawEdges`, `tbl:Levels.txt:LOSDraw`, `tbl:Levels.txt:FloorFilter`, `tbl:Levels.txt:BlankScreen` | Perspective disable (`5` levels), act palette override (`7` Act V exceptions), `800×600` edge strip (`22` levels), live-unit LOS hide (`83` levels), floor layer-1 filter (`131` levels) |
| `tbl:Levels.txt:Intensity`, `tbl:Levels.txt:Red`, `tbl:Levels.txt:Green`, `tbl:Levels.txt:Blue` | Fixed level ambient light (`100` levels with `RGB = (255, 255, 255)` vs `37` outdoor levels with `(0, 0, 0)` falling back to `ActClockTables`) |
| `tbl:Levels.txt:Rain`, `tbl:Levels.txt:Mud`, `tbl:Levels.txt:IsInside` | Weather particle gating (`27` `Rain = 1` levels including `IsInside = 1` level `121`, `9` Act III `Mud = 1` levels; `IsInside` is unread by weather and roof fade) |
| `tbl:ActClockTables.md` | Per-act daylight cycle intensity and RGB ambient light ([sim/frame § G1](../sim/frame.md)) |
| `tbl:Objects.txt:DrawUnder`, `tbl:Objects.txt:LightDiameter`, `tbl:MonStats2.txt:unflatDead`, `tbl:MonStats2.txt:light`, `tbl:Missiles.txt:Light`, `tbl:Missiles.txt:Flicker` | Flat-unit Pass-4 classification and monster/object/missile dynamic light sources |
| `tbl:ItemStatCost.txt:item_lightradius`, `tbl:ItemStatCost.txt:item_lightcolor` | Player light radius modifier (stat `89`) and light RGB tint (stat `90`) |
| [palette.md](../../formats/palette.md#palpl2-layout) (fmt:palette) | 2D `.pl2` 32-level shade table (`light >> 3`) and `alpha25`/`alpha50`/`alpha75` blend tables |

### Runtime state

| State | Type | Source |
|---|---|---|
| `data:g_RenderMode@0x00712CCC`, `data:g_GfxBackendId@0x007C8CB0`, `data:g_pGfxVtable@0x007C8CC0` | `i32`, `i32`, `D2GfxDrvVtable*` | Active backend (`1` GDI, `3` DDraw, `4` Glide, `6` D3D) and 43-slot driver vtable (`0x004F52E0`, `0x004776E0`) |
| `data:g_PerspectiveUser@0x0072DA48`, `data:g_PerspectiveLevel@0x0072DA4C`, `data:g_LowQualityFlag@0x0072DA50` | `i32`, `i32`, `i32` | User perspective option, per-level `!Levels.NoPer` gate (`0` when backend `< 4`), and `-lq` low-quality flag |
| `data:g_ScreenWidth@0x0071146C`, `data:g_ScreenHeight@0x00711470`, `data:g_ViewWidth@0x007A5220`, `data:g_ViewHeight@0x007A521C` | `i32` | Active resolution (`640×480` or `800×600`) and viewport size (`W × (H − 40)`) |
| `data:g_PanelMode@0x007A5210`, `data:g_PanelShiftX@0x007A5214`, `data:g_CamX@0x007A520C`, `data:g_CamY@0x007A5208` | `i32` | Open side-panel mode (`0..3`), horizontal viewport shift (`0`, `−W/4`, `+W/4`), and camera pixel origin |
| `struct:ViewContext+0x00` | `ViewContext` | Viewport rect (`+0x04..+0x10`), tile clip rect (`+0x14..+0x20`), `camX/Y` (`+0x24/+0x28`), `passMask` (`+0x38`), `nodePool[3000]` (`+0x3C`), `nodeCount` (`+0xEA9C`), `gridOriginX/Y`, `N × N` `struct:DrawCell+0x00` array |
| `data:g_PlayerTileX@0x007C8A08`, `data:g_PlayerRegionId@0x007C8A0C`, `data:g_PlayerTileY@0x007C8A10` | `i32` | Local player's macro-tile and `LogicRegion` ID refreshed in `WorldDrawListBuild` |
| `data:g_LightMinX@0x007B0A54`, `data:g_LightGrid@0x007B0E68`, `data:g_LightListHead@0x007B5668`, `data:g_LightRecip@0x007B0A68` | `i32`, `LightGridCell[48][48]`, `LightNode*`, `u32[256]` | Centered `48×48` subtile light grid (`0x08` B/cell), active `LightNode` linked list, and `65536 ÷ k` reciprocal LUT |
| `data:g_D3dPerspRecipZ@0x00981748` | `i32[8192]` | Fixed-point reciprocal-Z LUT for 3D perspective projection (`0x006B97D0`) |
| `localPlr->seed`, `unit+0x20`, `missile->seed` | `Seed64` ([rng](../rng/README.md)) | Client-local seeds for camera shake, water splashes, weather, champion light RGB and missile flicker |

### Constants

| Name | Value | Anchor | Tag |
|---|---|---|---|
| `data:g_GfxDriverVtables@0x0072DA80` | `{NULL, g_GdiVtable, NULL, g_DdVtable, g_GlideVtable, NULL, g_D3dVtable, NULL}` (0x0074C4A8, 0x0072F6D0, 0x0072F178, 0x0074BF28) | `data:g_GfxDriverVtables@0x0072DA80`, `0x004F52E0` | [C] slot `1` (`run:2026-12-20-renderer-live`); [I] slots `3..6` (`0x0072DA80`) |
| 3D perspective fixed-point constants | `cos 30° = 0x376/1024`, `sin 30° = 0x200/1024`, `1/√2 = 0x2D4/1024`, `zScale = 0x4CC/1024`, `recipNum = 3 072 000` (`3 000 << 10`), `zOrigin = 3 000`, `clamp = ±2 999` | `fn:sub_006B97D0_D3dPerspInit@0x006B97D0`, `fn:sub_006B9860_D3dPerspProject@0x006B9860`, `run:2026-12-20-renderer-emu` | [C] |
| `ViewContext.nodePool` capacity | `3 000` `struct:DrawNode+0x00` entries (`0x14` B each, `60 000` B total) | `struct:ViewContext+0x3C`, `0x004DCFA0` | [I] |
| `data:g_WallCutawayRegionMode@0x0072A968` | `1` (static `.data` constant, `0` writers in `Game.exe`) | `data:g_WallCutawayRegionMode@0x0072A968`, `fn:sub_004DD060_WallCutawayTest@0x004DD060`, `run:2026-12-20-renderer-live` | [C] |
| `data:g_UseRgbLight@0x00712B8C` | `1` (static `.data` constant, `0` writers in `Game.exe`) | `data:g_UseRgbLight@0x00712B8C`, `fn:sub_004747C0_LightGridAccum@0x004747C0`, `run:2026-12-20-renderer-live` | [C] |
| `LightOctDist` coefficients | `0x3D7` (`983/1024 ≈ 0.960`) × `max`, `0x197` (`407/1024 ≈ 0.397`) × `min`, `>> 10` | `fn:sub_00474080_LightOctDist@0x00474080`, `run:2026-12-20-renderer-emu`, `run:2026-12-20-renderer-live` | [C] |
| `AnimTileNode` default speed | `0x50` (`80/256 = 0.3125` frames/tick; `10` lava frames in `32` ticks) | `fn:sub_0066D3B0_AnimTileStepRoom@0x0066D3B0` | [I] |
| Wall/roof fade ramp duration (`3D`) | `500 ms` (`0x1F4`); `0xFF ↔ 0x80` (cutaway), `0xFF ↔ 0x00` (Pop) | `fn:sub_00667060_PresetPopSet@0x00667060`, `fn:sub_004DD180_DrawGridAddUpperWall@0x004DD180`, `0x004DEB3F` | [I] (`3D` lerp); [C] (`2D` instant snap, `run:2026-12-20-renderer-live`) |

## Algorithm

### A. Backend selection and abstract blit submission boundary

```mermaid
flowchart LR
  CLI["CLI / config flags<br/>(-3dfx, -w)"] --> GM["GameMain / InitGame"]
  GM -->|"-3dfx"| M4["mode 4: Glide<br/>(g_GlideVtable)"]
  GM -->|"-w"| M1["mode 1: GDI<br/>(g_GdiVtable)"]
  GM -->|"fullscreen default"| M6["mode 6: Direct3D<br/>(g_D3dVtable)"]
  M4 --> VT["g_pGfxVtable<br/>43-slot driver boundary"]
  M1 --> VT
  M6 --> VT
```

```
A1. BackendSelect(cfg):                                                               [I] (0x004065A9, 0x00405CB3..0x00405D3B, 0x004F52E0)
  1. cfg.opengl (cfg+0x0B) ← 0                                                        ; OpenGL (mode 5) slot is NULL
  2. if cfg.glide (cfg+0x0A) = 0 then
       cfg.d3d (cfg+0x0D) ← (cfg.windowed (cfg+0x08) = 0) ? 1 : 0                     ; forces D3D on fullscreen
  3. if cfg.glide ≠ 0 then mode ← 4 (Glide, data:g_GlideVtable@0x0072F178)
     else if cfg.windowed ≠ 0 then                                                    [C] (fn:sub_004776E0_RenderModeSetWindowed@0x004776E0, run:2026-12-20-renderer-live)
       mode ← 1 (GDI, data:g_GdiVtable@0x0074C4A8); g_RenderMode ← 1
     else if cfg.d3d ≠ 0 then mode ← 6 (Direct3D, data:g_D3dVtable@0x0074BF28)        [I] (0x00405D10)
     else mode ← 3 (DirectDraw, data:g_DdVtable@0x0072F6D0)                           ; unreachable from GameMain
  4. g_GfxBackendId ← mode; g_pGfxVtable ← g_GfxDriverVtables[mode]                   [C] mode 1 (run:2026-12-20-renderer-live); [I] modes 3..6 (0x004F52E0)

A2. GfxIsPerspective() → bool:                                                        [I] (0x004F51C0, 0x004F5190, fn:sub_004F51D0_GfxIsPerspective@0x004F51D0)
  1. On room/level enter (0x004655F9):
       g_PerspectiveLevel ← (g_GfxBackendId > 3 and Levels[levelId].NoPer = 0) ? 1 : 0
  2. return (g_PerspectiveLevel ≠ 0) ? g_PerspectiveUser : 0                          [C] 0 under -w (run:2026-12-20-renderer-live)
```

World rendering stops at the following `data:g_pGfxVtable@0x007C8CC0` boundary slots ([ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md)):

| Offset | Wrapper | Role | Tag |
|---|---|---|---|
| `+0x60` | `fn:sub_004F6670_DrvPerspSetOrigin@0x004F6670` | Set 16.16 perspective origin (stub on GDI/DDraw) | [I] (`0x004F6670`) |
| `+0x64` | `fn:sub_004F6760_DrvPerspProject@0x004F6760` | Project 16.16 `(wx, wy, z)` → screen `(px, py)` | [I] (`0x004F6760`) |
| `+0x68` | `fn:sub_004F67C0_DrvPerspProjectUnit@0x004F67C0` | Project unit anchor + set per-unit depth scale | [I] (`0x004F67C0`) |
| `+0x6C` | `fn:sub_004F6830_DrvPerspResetScale@0x004F6830` | Reset per-unit perspective scale after `UnitDraw` | [I] (`0x004F6830`) |
| `+0x7C` | `fn:sub_004F68E0_DrvDrawFloorRoof@0x004F68E0` | Submit floor or roof DT1 tile with light grid | [C] (`run:2026-12-20-renderer-live`) |
| `+0x80` | `fn:sub_004F6450_DrvDrawCelPerspective@0x004F6450` | Submit perspective wall-aligned cel | [I] (`0x004F6450`) |
| `+0x84` | `fn:sub_004F6480_DrvDrawCel@0x004F6480` | Submit 2D sprite/overlay cel ([client/compositing](compositing.md)) | [I] (`0x004F6480`) |
| `+0x90` | `fn:sub_004F6540_DrvDrawShadow@0x004F6540` | Submit projected unit shadow cel | [I] (`0x004F6540`) |
| `+0x9C` | `fn:sub_004F6920_DrvDrawWallOpaque@0x004F6920` | Submit opaque wall DT1 tile (`alpha = 0xFF`) | [C] (`run:2026-12-20-renderer-live`) |
| `+0xA0` | `fn:sub_004F6950_DrvDrawWallAlpha@0x004F6950` | Submit alpha-blended wall DT1 tile (`alpha = 0x80`) | [C] (`run:2026-12-20-renderer-live`) |
| `+0xA4` | `fn:sub_004F6980_DrvDrawShadowTile@0x004F6980` | Submit orientation-13 DT1 shadow tile | [I] (`0x004F6980`) |

### B. Coordinate projection, viewport, camera, screen pick and 3D perspective

```mermaid
flowchart LR
  Sub["Subtile (sx, sy)<br/>or 16.16 Path"] --> Iso["Iso px (px, py)<br/>32x16 / subtile, 160x80 / macro-tile"]
  Iso -->|"subtract cam + panelShift"| Scr["Screen (x, y)<br/>640x480 or 800x600"]
  Sub -->|"GfxIsPerspective = 1"| Persp["3D PerspProject<br/>cos 30, 8192 recip-Z LUT"]
  Persp --> Scr
  Scr -->|"ScreenToWorldPick"| Inv["Optional persp un-warp<br/>+ cam - panelShift -> IsoPxToSubtile"]
```

All arithmetic below is 32-bit signed two's complement (`>>` arithmetic `sar`, `÷` truncating toward zero) unless
explicitly cast `(u32)`.

```
B1. Orthographic transforms (all 7 helpers):                                          [C] (run:2026-12-20-renderer-emu)
  1. SubtileToScreen(sx: i32, sy: i32) → (px: i32, py: i32):                          [C] (fn:sub_00643260_SubtileToScreen@0x00643260, run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
       px ← (sx − sy) << 4;  py ← (sx + sy) << 3
  2. SubtileToIso(posX_fp: i32, posY_fp: i32) → (isoX: i32, isoY: i32):               [C] (fn:sub_00643290_SubtileToIso@0x00643290, run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
       u: i32 ← (u32)posX_fp >> 11;  v: i32 ← (u32)posY_fp >> 11                      ; 1/32-subtile units (fn:sub_0064FB90_PathSetPoint@0x0064FB90)
       isoX ← (u − v) >> 1;  isoY ← (u + v) >> 2
     ; Static units (type ∈ {2, 4, 5}) store integer (sx, sy) at StaticPath+0x0C/+0x10 [I] (fn:sub_006203B0_UnitGetPosXFp@0x006203B0, fn:sub_00620650_UnitGetIsoX@0x00620650)
     ; and precomputed (isoX, isoY) at StaticPath+0x04/+0x08.
  3. MacroTileToIsoPx(tx: i32, ty: i32) → (px: i32, py: i32):                         [C] (fn:sub_00643310_MacroTileToIsoPx@0x00643310, run:2026-12-20-renderer-emu)
       px ← (tx − ty) × 80;  py ← ((tx + ty) × 80) >> 1
     ; Room tile entries store origin from (tx, ty + 1) plus py += 40 (SW corner).    [I] (0x0066DDE0, 0x0066DC50, 0x0066DF40)
  4. IsoPxToMacroTile(px: i32, py: i32) → (tx: i32, ty: i32):                         [C] (fn:sub_00643340_IsoPxToMacroTile@0x00643340, run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
       u: i32 ← 2 × py + px;  v: i32 ← 2 × py − px
       tx ← (u < 0) ? (u ÷ 160) − 1 : (u ÷ 160)                                       ; off-by-one at exact negative multiples (-160 → -2)
       ty ← (v < 0) ? (v ÷ 160) − 1 : (v ÷ 160)
  5. RoomCornerToIsoPx(tx: i32, ty: i32) → (px: i32, py: i32):                        [C] (fn:sub_006433C0_RoomCornerToIsoPx@0x006433C0, run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
       px ← (tx − ty) × 80 − 80;  py ← (tx + ty) × 40 + 80
  6. SubtileToIsoOffset(sx: i32, sy: i32) → (px: i32, py: i32):                       [C] (fn:sub_00643470_SubtileToIsoOffset@0x00643470, run:2026-12-20-renderer-emu)
       px ← (sx − sy) × 16 − 16;  py ← (sx + sy) × 8 + 16
  7. IsoPxToSubtile(px: i32, py: i32) → (sx: i32, sy: i32):                           [C] (fn:sub_00643510_IsoPxToSubtile@0x00643510, run:2026-12-20-renderer-emu)
       sx ← (2 × py + px) >> 5;  sy ← (2 × py − px) >> 5

B2. ScreenToWorldPick(x: i32, y: i32) → (sx: i32, sy: i32):                           [C] (fn:sub_0045AFF0_ScreenToWorldPick@0x0045AFF0, run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
  1. if GfxIsPerspective() ≠ 0 then                                                   ; 48/48 emu (incl. persp), 420/420 live ortho
       y ← y + (y ÷ −40)
       halfW: i32 ← g_ScreenWidth ÷ 2
       x ← x + ((40 − (y ÷ 4)) × (x − halfW)) ÷ halfW
  2. y ← y + g_CamY;  x ← x + g_CamX − g_PanelShiftX
  3. return IsoPxToSubtile(x, y)

B3. D3dPerspInit() and D3dPerspProject(wx_fp, wy_fp, z_px):                           [C] (fn:sub_006B97D0_D3dPerspInit@0x006B97D0, fn:sub_006B9860_D3dPerspProject@0x006B9860, run:2026-12-20-renderer-emu)
  ; Identical fixed-point math in GlidePerspProject.                                  [I] (fn:sub_0050DD60_GlidePerspProject@0x0050DD60)
  1. For i in −4096 ..< 4096:
       k: i32 ← clamp(i, −2999, 2999)
       g_D3dPerspRecipZ[i + 4096] ← (3000 << 10) ÷ (k − 3000)                         ; 3 072 000 ÷ (k − 3 000)
  2. u: i32 ← ((wx_fp − originX_fp) × 24) >> 16
     v: i32 ← ((wy_fp − originY_fp) × 24) >> 16
     s: i32 ← (u + v) × 0x2D4                                                         ; 724/1024 ≈ 1/√2
     h: i32 ← z_px × 0x4CC                                                            ; 1228/1024 ≈ 1.2
     idx: i32 ← (((s × 0x376 + (h << 9)) >> 20) − 0x1000) & 0x1FFF                    ; 0x376 = 886 ≈ cos(30°) × 1024
     r: i32 ← g_D3dPerspRecipZ[idx]
     sx ← (((v − u) × r × 0x2D4) >> 20) + (g_ScreenWidth ÷ 2)
     sy ← ((((h × 0x376 − (s << 9)) >> 10) × r) >> 20) + (g_ScreenHeight ÷ 2) − 32
  3. DrvPerspInRange culls units with |wx_fp − ox| > (50 << 16) or |wy_fp − oy| > (50 << 16). [I] (fn:sub_004F66E0_DrvPerspInRange@0x004F66E0)
     D3dPerspProjectUnit / GlidePerspProjectUnit uses sy offset −16 (not −32) and sets depth scale        [I] (fn:sub_006B9910_D3dPerspProjectUnit@0x006B9910, fn:sub_0050DE10_GlidePerspProjectUnit@0x0050DE10)
     deltaY × (isSpecialObj ? 0x4CC : 0x466) >> 10, reset by DrvPerspResetScale after UnitDraw.

B4. Viewport, panel modes 0..3, camera centering and screen shake:
  1. Resolution: mode 2 = 800×600 (g_ViewWidth = 800, g_ViewHeight = 560 = H − 40);   [C] 800×600 (run:2026-12-20-renderer-live); [I] 640×480 (fn:sub_0044BA20_ClientSetResolution@0x0044BA20)
     mode 0 = 640×480 (g_ViewHeight = 440, forced when !HasExpansionMpq).
     ViewCtxSetRect sets ortho clipRect = [−80, −80, W + 80, H − 47]                  [C] ortho (fn:sub_00476000_ViewCtxSetRect@0x00476000, run:2026-12-20-renderer-live); [I] persp
     (perspective clipRect = [−125, −110, W + 110, H − 47]).
  2. ViewportSetPanelMode(pm: i32):                                                   [C] (fn:sub_0045AEA0_ViewportSetPanelMode@0x0045AEA0, run:2026-12-20-renderer-live)
       pm = 0 (none):  g_PanelShiftX ← 0;      viewRect ← [0, 0, W, H − 40]
       pm = 1 (right): g_PanelShiftX ← −W ÷ 4; viewRect ← [−W ÷ 4, 0, W − W ÷ 4, H − 40]
       pm = 2 (left):  g_PanelShiftX ← +W ÷ 4; viewRect ← [+W ÷ 4, 0, W + W ÷ 4, H − 40]
       pm = 3 (both):  g_PanelShiftX ← 0;      viewRect ← [0, 0, W, H − 40]
     In ClientRenderFrame (0x0044CAED), when g_PanelMode = 3, WorldDraw is skipped.   [C] (fn:sub_0044C990_ClientRenderFrame@0x0044C990, run:2026-12-20-renderer-live)
  3. Camera centering (direct every frame, no camera lag/lerp):                       [C] (fn:sub_0044C990_ClientRenderFrame@0x0044C990, 0x0045B440, run:2026-12-20-renderer-live)
       ViewContext.camX ← UnitGetIsoX(localPlr) − (viewRight − viewLeft) ÷ 2
       ViewContext.camY ← UnitGetIsoY(localPlr) − (viewBottom − viewTop) ÷ 2
       g_CamX ← UnitGetIsoX(localPlr) − g_ScreenWidth ÷ 2
       g_CamY ← UnitGetIsoY(localPlr) − g_ScreenHeight ÷ 2 + 16                       ; equals ViewContext.camY − 4
  4. CameraShakeApply (trapezoidal envelope over t = GetTickCount() − startMs):       [I] (fn:sub_00476A80_ClientScreenShake@0x00476A80, fn:sub_00476D40_CameraShakeApply@0x00476D40)
       Evaluates ramp-up / hold / ramp-down amplitude amp, then rolls:
       shakeX ← RNG_RangeOffset(&localPlr.seed, −amp, 2 × amp)                        ; draw#1 (client seed)
       shakeY ← RNG_RangeOffset(&localPlr.seed, −amp, 2 × amp)                        ; draw#2 (client seed)
       Adds (shakeX << 16, shakeY << 16) via IsoPxToSubtile to perspective origin (0x00476C0C).
```

### C. Visible-room frustum, macro-tile binning and 8-pass painter's order

```mermaid
flowchart TD
  F["ClientRenderFrame"] --> U["ViewCtxUpdate -> WorldDrawListBuild"]
  U --> C["RoomForEachNear -> WorldRoomCollect"]
  C --> S["RoomUnitsSortByIsoY<br/>single-pass bubble sort"]
  S --> G["N x N DrawCell grid (3000-node pool)<br/>tiles at (tx, ty-1), units at (tx, ty)"]
  G --> W["WorldDraw"]
  W --> P0["Pass 0: Arcane starfield (74) / Arreat clouds (120)"]
  P0 --> P1["Pass 1 (mask & 1): Lower walls 16..19 (cell+0x20)"]
  P1 --> P2["Pass 2: Floors layers 1-2 + DrawEdges"]
  P2 --> P3["Pass 3: Ground rain splashes & mud ripples"]
  P3 --> P4["Pass 4 (mask & 8): Flat units, DT1 shadows (13), unit shadows (cell+0x10),<br/>layer-0 walls via DrawCellWallsFiltered (cell+0x14)"]
  P4 --> P5["Pass 5: Diagonal (ty, tx) scan: cell+0x14 upper walls (1..14)<br/>strictly before cell+0x18 standing units"]
  P5 --> P6["Pass 6 (mask & 2): Roofs (15) layers 1..4 (cell+0x1C)"]
  P6 --> P7["Pass 7: WeatherTick + fade rect"]
```

```
C1. WorldDrawListBuild & DrawGrid sizing:                                             [C] (fn:sub_004DDB70_WorldDrawListBuild@0x004DDB70, run:2026-12-20-renderer-live)
  1. N: i32 ← (viewW ÷ 160 + 11) + (viewH ÷ 80 + 11)                                  ; 34 at 800×600 [C]; 31 at 640×480 [I] (fn:sub_004DCE60_DrawGridResize@0x004DCE60)
     gridOffsetY ← viewW ÷ 160 + 11;  gridSpanY ← viewH ÷ 80 + 12
     (camTx, camTy) ← IsoPxToMacroTile(ViewContext.camX, ViewContext.camY)
     gridOriginX ← camTx − 3;  gridOriginY ← camTy − gridOffsetY
  2. Reset nodeCount ← 0, passMask ← 0, clear N × N DrawCells, refresh
     (g_PlayerTileX, g_PlayerTileY, g_PlayerRegionId) from localPlr.
  3. Walk room.nearRooms via RoomForEachNear → WorldRoomCollect:                      [I] (0x00619BD0, fn:sub_004DD7C0_WorldRoomCollect@0x004DD7C0)
     a. Frustum cull: keep room iff rL ≤ viewR and rT ≤ viewB + 400 and
        viewL − 200 ≤ rR and viewT ≤ rB (0x004DD7F1..0x004DD810; perspective expands
        viewport by (−48, −48, +48, 0) at 0x004DDBC6).
     b. Tile binning: compute (tx, ty) ← IsoPxToMacroTile(tile.isoX, tile.isoY)       [C] (run:2026-12-20-renderer-live)
        and bin wall (1..14), roof (15), and lower-wall (16..19) tiles at (tx, ty − 1).
        Drop any DrawNode once ViewContext.nodeCount ≥ 3000.                          [I] (0x004DCFA0..0x004DD6E0)
        Quirk: DrawGridAddUpperWall / AddLowerWall / AddRoof traverse existing cell   [I] (0x004DD180, 0x004DD350, 0x004DD460)
        lists with while (cur.next ≠ NULL), skipping comparison against the tail node.
     c. Call RoomGetSortedUnits → RoomUnitsSortByIsoY(room.unitList), then bin:       [C] (fn:sub_0064C0C0_RoomUnitsSortByIsoY@0x0064C0C0, run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
        - Standing units bin at exact (tx, ty) ← IsoPxToMacroTile(UnitGetIsoX, UnitGetIsoY) (no ty − 1).
        - Flat units (UnitFlatDrawTest(u) ≠ 0 or u.flags1 & 0x100000) append to       [I] (fn:sub_00464860_UnitFlatDrawTest@0x00464860, 0x004DD600)
          cell.flatAndShadowList (+0x10, Pass 4). Standing units with flags2 & 0x80
          also append a projected shadow node (kind = 2) to cell+0x10.
        - Multi-tile units (SizeX = 3) bin and sort solely by center anchor isoY.     [I] (0x004DDA58)

C2. RoomUnitsSortByIsoY(head: Unit**):                                                [C] (fn:sub_0064C0C0_RoomUnitsSortByIsoY@0x0064C0C0, run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
  1. Walks room.unitList once from *head; swaps adjacent (cur, next) iff
     UnitGetIsoY(next) < UnitGetIsoY(cur) (strict < preserves equal-isoY order).
  2. Quirk: the outer do-while jumps back to the loop test without reloading          ; 0x0064C149 → 0x0064C0E2
     cur ← *head, so each call executes AT MOST ONE bubble pass per frame
     (an out-of-order unit drifts at most 1 slot toward sorted order).

C3. WorldDraw(ctx: ViewContext*) — 8 painter's passes:                                [C] (fn:sub_00476BC0_WorldDraw@0x00476BC0, run:2026-12-20-renderer-live)
  Pass 0: Level 74 → ArcaneStarfieldDraw (256 stars); Level 120 → ArreatCloudsDraw.   [I] (0x00476290, 0x00476460)
  Pass 1: if passMask & 1 → WorldDrawLowerWalls (orientations 16..19, cell+0x20).     [C] (fn:sub_004DF480_WorldDrawLowerWalls@0x004DF480, run:2026-12-20-renderer-live)
  Pass 2: WorldDrawFloors (walks nearRooms directly, layers 1 then 2):                [C] pass order (fn:sub_004DE730_WorldDrawFloors@0x004DE730, run:2026-12-20-renderer-live)
          - filterFlag ← (Levels.FloorFilter ≠ 0 and layer = 1).                      [I] (0x004DE730)
          - Levels.DrawEdges runs ONLY when DrawEdges ≠ 0, panelMode = 0, and         [I] (0x004DE798, 0x004DE6C0)
            resolution = 800×600 (mode 2), drawing 3-tile border strips within
            30/33 (NW) or 23/25 (SE) subtiles of rendered floor bounds.
          - Animated lava (DT1 flags16 & 0x0100): AnimTileStepRoom advances           [I] (fn:sub_0066D3B0_AnimTileStepRoom@0x0066D3B0, fn:sub_004DE410_WorldDrawFloorTile@0x004DE410)
            curFrameFp ← (curFrameFp + 0x50) mod (numFrames << 8), toggling hidden
            bit 8; WorldDrawFloorTile bypasses the light grid for full-bright 0xFF.
          - Water splash (flags16 & 0x0002): rolls RNG_RangeOffset(&localPlr.seed,    [I] (0x004DE5BA)
            0, 1000) on rain (> 3 ticks) or Levels.Mud (> 25 ticks) intervals.
  Pass 3: WeatherGroundDraw (rain splashes & Act III mud ripples, additive mode 3).   [C] pass order (fn:sub_00473C00_WeatherGroundDraw@0x00473C00, run:2026-12-20-renderer-live)
  Pass 4: if passMask & 8 → WorldDrawFlatAndShadows (cell+0x10 flat units, DT1        [C] pass order & Pass-4 snap (fn:sub_004DF510_WorldDrawFlatAndShadows@0x004DF510, fn:sub_004DEF80_DrawCellWallsFiltered@0x004DEF80, run:2026-12-20-renderer-live)
          shadows orientation 13, unit shadows kind 2; cell+0x14 layer-0 walls via
          DrawCellWallsFiltered, which executes 2D wall alpha snaps before Pass 5).
  Pass 5: WorldDrawWallsAndUnits: diagonal scan over (ty, tx) in non-decreasing       [C] (fn:sub_004DF1C0_WorldDrawWallsAndUnits@0x004DF1C0, fn:sub_004DC7B0_WorldUnitDraw@0x004DC7B0, run:2026-12-20-renderer-live)
          order, submitting cell+0x14 upper walls (orientations 1..14, opaque/alpha)
          STRICTLY BEFORE cell+0x18 standing units via WorldUnitDraw.
          WorldUnitDraw skips hidden (flags2 & 0x40000), dead players without state   [I] (0x004DC7B0, fn:sub_004DC710_UnitLosDrawCheck@0x004DC710)
          7, and attached units (state 143/146, drawn in host COF S7); enforces
          Levels.LOSDraw via COLL_LineOfSight(localPlr, unit, 2); delegates to
          UnitDraw → CompositeUnitDraw (client/compositing).
  Pass 6: if passMask & 2 → WorldDrawRoofs (orientation 15, layers 1..4, cell+0x1C):  [C] pass order & 2D snap (fn:sub_004DEA70_WorldDrawRoofs@0x004DEA70, run:2026-12-20-renderer-live)
          shifts screenY upward by unsigned (u16)dt1.roof_height, clips, submits via DrvDrawFloorRoof.
  Pass 7: WeatherTick (falling rain/snow & lightning) + WorldFadeOverlayDraw.         [C] pass order (fn:sub_004DC000_WorldFadeOverlayDraw@0x004DC000, run:2026-12-20-renderer-live)

C4. FloorTileMaterial(dt1) → u32 (DT1 flags16 at +0x06):                              [C] (fn:sub_004CAD60_FloorTileMaterial@0x004CAD60, run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
  1. Read f: u16 ← dt1.flags16 (dt1+0x06).
     (Bits 0x0001 = no-cutaway flags |= 4; 0x0002 = water; 0x0004 = wall-box          [I] (drlg/0001, 0x004DE5BA)
      flags |= 0x800; 0x0100 = animated self-lit lava.)
  2. Strict footstep material priority (fed to UnitFootstepSoundSlot):                [C] (fn:sub_004CAEB0_UnitFootstepSoundSlot@0x004CAEB0, run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
       if f & 0x0020 → 1;  else if f & 0x0008 → 2;  else if f & 0x0010 → 3;
       else if f & 0x0040 → 4;  else if f & 0x0080 → 6;  else if f & 0x0400 → 5 (snow);
       else → 0.
```

### D. Wall cutaway and indoor roof Pop fade

```mermaid
flowchart TD
  M["ClientUnitSetPos (player move)"] --> P["DRLG_PresetPopsUpdate"]
  P -->|"enter Pop rect"| P0["PresetPopSet(main, 0): 0xFF -> 0x00"]
  P -->|"leave Pop rect"| P1["PresetPopSet(main, 1): 0x00 -> 0xFF"]
  B["DrawGridAddUpperWall"] --> C{"flags & 4 (no-cutaway)?"}
  C -->|"yes"| K["Keep alpha = 0xFF"]
  C -->|"no"| W["WallCutawayTest<br/>regionId != plrReg && (plrX < regX || plrY < regY)"]
  W -->|"true"| W1["Target alpha = 0x80 (fadeState |= 3)"]
  W -->|"false"| W0["Target alpha = 0xFF (fadeState = (st & ~1) | 2)"]
  P0 --> R["Draw pass (Pass 4 / Pass 5 / Pass 6)"]
  P1 --> R
  W1 --> R
  W0 --> R
  R --> G{"g_RenderMode > 3 (3D)?"}
  G -->|"no (GDI / DDraw)"| SN["Instant snap: curAlpha = targetAlpha"]
  G -->|"yes (Glide / D3D)"| LR["Linear 500 ms lerp via GetTickCount()"]
  SN --> F4["curAlpha == 0 ? flags |= 0x400 : flags &= ~0x400"]
  LR --> F4
```

```
D1. Indoor enclosure Pop fade (DRLG_PresetPopsUpdate → PresetPopSet):                 [C] (fn:DRLG_PresetPopsUpdate@0x006671E0, fn:sub_00667060_PresetPopSet@0x00667060, run:2026-12-20-renderer-live)
  1. Triggered strictly by preset Pop rects on player movement (NOT Levels.IsInside).
  2. Enter Pop rect → PresetPopSet(mainIdx, 0): schedules roof/Pop-wall fade
     0xFF → 0x00 and clears hidden bit 8 on interior (flags & 0x200) tiles.
  3. Exit Pop rect → PresetPopSet(mainIdx, 1): schedules 0x00 → 0xFF; on 3D backends  [I] (0x00667060)
     also arms a 500 ms hide timer (entry+0x24 |= 4) on flags & 0x200 tiles and
     reverses mid-ramp endMs proportionally.

D2. WallCutawayTest(entry) → bool:                                                    [C] (fn:sub_004DD060_WallCutawayTest@0x004DD060, run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
  1. g_WallCutawayRegionMode is statically 1 with 0 writers in Game.exe;              ; 0x0072A968
     the legacy 20-subtile orientation switch is dead code.                           ; 0x004DD0B8..0x004DD15F
  2. reg ← entry.pLogicRegion (+0x10)
     if reg = NULL or reg.regionId = g_PlayerRegionId then return false
     return (g_PlayerTileX < reg.x) or (g_PlayerTileY < reg.y)                        ; strict <
  3. In DrawGridAddUpperWall (0x004DD180): tiles with entry.flags & 4 (DT1 bit 0)     [I] (fn:sub_004DD180_DrawGridAddUpperWall@0x004DD180)
     skip cutaway; otherwise true targets 0x80 (fadeState |= 3), false targets 0xFF.

D3. Alpha update, 0x400 mark and 2D vs 3D backends:
  1. On 2D backends (g_RenderMode ≤ 3, GDI/DDraw), whenever entry.fadeState & 2:      [C] (fn:sub_004DEF80_DrawCellWallsFiltered@0x004DEF80, fn:sub_004DF1C0_WorldDrawWallsAndUnits@0x004DF1C0, fn:sub_004DEA70_WorldDrawRoofs@0x004DEA70, run:2026-12-20-renderer-live)
       curAlpha ← targetAlpha (+0x2A);  fadeState ← fadeState & ~2
       if curAlpha = 0 then entry.flags |= 0x400 else entry.flags &= ~0x400
     When Pass 4 runs (passMask & 8), DrawCellWallsFiltered (0x004DF048..0x004DF06A)
     executes this snap for walls BEFORE Pass 5 (0x004DF296..0x004DF2B8).
     Tiles with entry.flags & 0x408 are skipped; walls submit via DrvDrawWallOpaque
     (0xFF) or DrvDrawWallAlpha (0x80).
  2. On 3D backends (g_RenderMode > 3, Glide/D3D):                                    [I] (0x004DEB3F, 0x004DF048, 0x004DF296)
       curAlpha ← startAlpha + ((targetAlpha − startAlpha) × (now − endMs + 500)) ÷ 500
     clamped at endMs, then updates flags & 0x400 identically.
  3. 2D .pl2 alpha bucketing (TileBlit2dShadow / TileBlit2dAlphaWall):                [I] (fn:sub_004F82D0_TileBlit2dShadow@0x004F82D0, fn:sub_004F84F0_TileBlit2dAlphaWall@0x004F84F0)
       alpha < 0x40 → skip; 0x40..0x7F → alpha25 (0x23500);
       0x80..0xBF → alpha50 (0x13500, cutaway walls); ≥ 0xC0 → alpha75 (0x03500, DT1 shadows).
```

### E. Subtile light grid, ambient tint hierarchy and shading paths

```mermaid
flowchart TD
  T["LightGridRebuild (1/tick)"] --> O["Origin: [plrX-24..plrX+23] x [plrY-24..plrY+23]"]
  O --> A["RoomGetAmbientLight: Quest -> Levels RGB/I -> ActClockTables"]
  A --> B["LightGridMarkBlockers: COLL_CellTestAt(0x22)"]
  B --> Q["LightQualityLevel: 0 (-lq/low FPS), 1, 2"]
  Q --> L["Walk g_LightListHead: LightUpdateAndApply"]
  L --> D0{"lightType == 0 && quality >= 2?"}
  D0 -->|"yes"| LOS["LightApplyDynamicLos (64x64 ring, occ 0..16)"]
  D0 -->|"no, type != 2"| CIR["LightApplyCircle (octagonal dist, q=0 caps)"]
  D0 -->|"type == 2"| STA["LightBuildStaticLos + LightApplyStaticLos"]
  LOS --> ACC["LightGridAccum (I clamp 255, g_LightRecip RGB blend)"]
  CIR --> ACC
  STA --> ACC
```

```
E1. RoomGetAmbientLight(room) → (I, R, G, B):                                         [C] levels & clock (fn:sub_00474550_RoomGetAmbientLight@0x00474550, run:2026-12-20-renderer-live)
  1. Quest override (QuestAmbientLight):                                              [I] (fn:sub_0046BDD0_QuestAmbientLight@0x0046BDD0, fn:sub_0046BD50_DenOfEvilAmbientLight@0x0046BD50)
     - Level 8 (Den of Evil): (0x50, 0xFF, 0x40, 0x30) or cosine-ramped clearing brighten.
     - Levels 107..108 (River of Flame / Chaos Sanctuary): (0xA0, 0xFF, 0x40, 0x30)
       when Diablo's seals triggered (seal flag ≠ 0 and timer = −1).                  ; 0x007A7460, 0x007129D0
     - Other levels: global Tainted Sun eclipse override.                             ; 0x007A7430..0x007A7436
     If (R | G | B) ≠ 0, return it.
  2. Fixed level ambient (RoomGetLevelLight → LevelDefGetAmbient):                    [C] (fn:sub_00619D70_RoomGetLevelLight@0x00619D70, fn:sub_0066BFD0_LevelDefGetAmbient@0x0066BFD0, run:2026-12-20-renderer-live)
     Read LevelDefs (Intensity, Red, Green, Blue); if (R | G | B) ≠ 0, return it.
  3. Daylight clock fallback: return ActClockTables RGB/I for current act tick        [C] (0x0061C0B0, 0x0061C0E0, run:2026-12-20-renderer-live)
     (sim/frame § G1).

E2. Light-source collection (g_LightListHead):                                        [I] (data:g_LightListHead@0x007B5668, fn:sub_00474160_LightCreate@0x00474160, fn:sub_004755A0_LightUpdateAndApply@0x004755A0)
  1. LightCreate clamps radius to 1..18 (< 1 returns NULL) and sets
     curRadius ← targetRadius ← radius × 8 (8..144). LightSetRadiusImmediate ignores  [I] (fn:sub_004742D0_LightSetRadiusImmediate@0x004742D0)
     any radius ≤ 0 silently. Each tick LightUpdateAndApply tracks owner position
     (posX_fp >> 13) + 4 and steps curRadius by ±8 toward targetRadius (cap 0xF8).
  2. Player item_lightradius (stat 89, UnitStatLightRadius):                          [C] (fn:sub_00460930_UnitStatLightRadius@0x00460930, run:2026-12-20-renderer-live)
       radius ← clamp(13 + stat89, 1, 18) × 8                                         ; stat 90 item_lightcolor → RGB (0 = white) [I] (0x004609A0)
  3. Monsters: max(MonUModLight, MonStats2.light) (forced 3 in Den of Evil clearing), [I] (fn:sub_004AE210_MonLightCreate@0x004AE210, fn:sub_004ACC70_MonBossLightCreate@0x004ACC70)
     RGB from MonStats2; bosses/champions get radius 7, and champions (flags & 4)
     roll 3 client LCG draws on unit+0x20 for random (R, G, B).
  4. Objects: radius = Objects.LightDiameter >> 1, RGB from Objects.                  [I] (fn:sub_004BC580_ObjLightUpdate@0x004BC580)
  5. Missiles: Missiles.Light/Red/Green/Blue; ClientMissileFlicker rolls              [I] (fn:sub_004CD540_ClientMissileCreate@0x004CD540, fn:sub_004CD1C0_ClientMissileFlicker@0x004CD1C0)
     RNG_RangeB(&missile.seed, Missiles.Flicker) every 4th frame.
  6. Overlays: Overlay.InitRadius → Overlay.Radius and RGB (client/overlays).

E3. 48×48 light grid rebuild, octagonal distance, accumulation and sampling:          [C] (run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
  1. LightGridRebuild (1/tick): g_LightMinX ← plrX − 24; g_LightMinY ← plrY − 24;     [C] (fn:sub_00475800_LightGridRebuild@0x00475800, run:2026-12-20-renderer-live)
     fill per-room ambient across visible nearRooms; mark blockers via COLL_CellTestAt(0x22) [I] (0x004756D0).
  2. LightOctDist(dx: i32, dy: i32) → i32:                                            [C] (fn:sub_00474080_LightOctDist@0x00474080, run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
       a ← |dx|; b ← |dy|;  return (max(a, b) × 0x3D7 + min(a, b) × 0x197) >> 10
  3. LightApplyCircle(node, quality):                                                 [C] (fn:sub_004748D0_LightApplyCircle@0x004748D0, run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
     - If quality = 0: remote players (type 0, id ≠ localPlr.id) cap r ← min(r, 16);  [C] (run:2026-12-20-renderer-emu)
       monsters (type 1) force r ← 8; missiles (type 3) return immediately.
     - startX ← (lx & ~7) − r;  startY ← (ly & ~7) − r;  n ← ((2 × r) >> 3) + 1
     - slope ← (I << 16) ÷ r
     - For each (startX + 8i, startY + 8j) in [0..47]²:
         d ← LightOctDist(gx − lx, gy − ly)
         if d < r then atten ← ((r − d) × slope) >> 16; if atten > 0 → LightGridAccum
  4. LightGridAccum(cell, atten, R_src, G_src, B_src):                                [C] (fn:sub_004747C0_LightGridAccum@0x004747C0, run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
       I_old ← cell.I;  I_new ← min(255, I_old + atten);  cell.I ← I_new
       inv ← g_LightRecip[I_new]                                                      ; 65536 ÷ I_new (0x00475B40)
       ; g_UseRgbLight (0x00712B8C) is statically 1 (0 writers):
       For C in (R, G, B):
         cell.C ← min(255, ((cell.C × I_old + C_src × atten) × inv) >> 16)
  5. LightGridSample(x8: i32, y8: i32) → (I, R, G, B):                                [C] (fn:sub_00475AA0_LightGridSample@0x00475AA0, run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
       gx ← clamp((x8 >> 3) − g_LightMinX, 0, 47)
       gy ← clamp((y8 >> 3) − g_LightMinY, 0, 47)
       return g_LightGrid[gy][gx]

E4. LOS shadowcasting and 2D vs 3D tile shading:                                      [I] (0x00474D70, 0x004750F0, 0x00475780, 0x004DDEF0, 0x006B9780)
  1. LightQualityLevel returns 0 under -lq or FPS < 10, 1 for FPS 10..15, 2 for
     FPS ≥ 16 (2 001 ms hysteresis). For lightType 0 at quality ≥ 2 (LightApplyDynamicLos)
     or cached lightType 2 (LightBuildStaticLos / LightApplyStaticLos, invalidated on
     room changes), copies blockers (0 or 16) into a 64×64 buffer, expands square rings
     2 .. r >> 3 propagating occlusion occ ∈ 0..16, and scales atten by (8 − (occ >> 1)) >> 3.
  2. 2D backends (g_RenderMode < 4): TileLightGrid8x8 fills an 8×8 grid — QUIRK:
     when dt1.roof_height ≠ 0 (roofs), it fills UNIFORM act-clock ambient instead of
     sampling g_LightGrid. TileBlit2dFloor / TileBlit2dWall index .pl2 32-level shade
     (L >> 3), using flat shading when -lq or 3-edge spread < 10 (skipping lookup at
     (L & 0xF8) = 0xF8) and ignoring RGB channels.
  3. 3D backends (g_RenderMode ≥ 4): floors/roofs fill a 6×6 vertex grid (4 corners
     only under -lq; TileLightGrid6x6Ortho / Persp), walls sample
     g_WallLightPointCount[dt1.direction], and D3dPackVertexLight packs
     (alpha, R × I, G × I, B × I) via a 256×256 brightness LUT (0x00971740).
```

### F. Client weather particles (rain, mud, lightning and snow)

```
F1. WeatherUpdate & WeatherSelectActMode:                                             [I] (fn:sub_00473F50_WeatherUpdate@0x00473F50, fn:sub_004726F0_WeatherSelectActMode@0x004726F0, fn:sub_00472400_WeatherApplyLevelParams@0x00472400)
  1. Gated strictly by Levels.Rain (0x0061DBA0) and Levels.Mud (0x0061DC20);
     Levels.IsInside is NEVER tested. Entering Rain = 0 clears falling particles and
     splashes immediately; Mud = 0 clears mud ripples immediately.
  2. In Act V (act = 4), switches directly on levelId:
     - 109..112 (Harrogath..Arreat Plateau): 75% snow chance (client seed mod 100 ≥ 25),
       targetCount ← RNG_RangeOffset(seed, 32, 56) (32..87), wind 42..212.
     - 117 (Frozen Tundra): 100% snow, large flakes, targetCount ← RNG_RangeOffset(seed, 32, 112) (32..143).
     - 120 (Arreat Summit) AND 121 (Temple Entrance, IsInside = 1, Rain = 1):
       permanent blizzard flag = 1, large flakes, targetCount = 256, fixed wind 0x1C,
       forcing phase 2 (steady) continuously (0x00473E50).
     - 136 (Uber Tristram, Act = 4, Rain = 1): hits default branch, enabling standard
       Act V snow with previous targetCount.
  3. Acts I & III (Rain = 1): 4-phase state machine (0 clear → 1 ramp-up 0..maxCount
     [32..255] → 2 steady → 3 ramp-down) with RNG_RangeOffset phase durations on
     localPlr.seed, plus lightning white-rect flash + thunder sound (500..1 999 ticks)
     and Act III Mud ground ripples (Pass 3).
  4. WeatherParticleSpawn allocates 0x28-byte WeatherParticle on localPlr.seed        [I] (0x00473090, 0x004732C0, 0x00473470)
     (screenX ∈ [0, W), groundY ∈ [40, H − 47), screenY ∈ [−20, groundY), phase ∈ [0, 511]).
     Snowflakes sway horizontally by sin((tick << 9) / 25 + phase), wrap screenX mod W,
     and draw as crossed lines; WeatherParticlesDraw is skipped entirely when -lq is active.
```

## Outputs

- **Positioned blit descriptors** submitted to `data:g_pGfxVtable@0x007C8CC0` across Passes `0..7`: DT1 floor/roof/wall/shadow tiles (`DrvDrawFloorRoof`, `DrvDrawWallOpaque`, `DrvDrawWallAlpha`, `DrvDrawShadowTile`), unit/overlay cels (`DrvDrawCel`, `DrvDrawCelPerspective`, `DrvDrawShadow`), weather streaks/lines/splashes and transition fade rects `[C]` (`run:2026-12-20-renderer-live`) / `[I]`.
- **Updated tile fade state** (`RoomTileEntry.curAlpha`, `fadeState`, `flags & 0x400`) `[C]` 2D snap (`run:2026-12-20-renderer-live`), `[I]` 3D ramp.
- **Per-tick `48×48` subtile light grid** (`data:g_LightGrid@0x007B0E68`, `(blocked, I, R, G, B)` per subtile) `[C]` (`run:2026-12-20-renderer-emu`, `run:2026-12-20-renderer-live`).
- **World subtile pick** `(sx, sy)` from mouse screen coordinates `(x, y)` `[C]` (`run:2026-12-20-renderer-emu`, `run:2026-12-20-renderer-live`).

## Worked example

1. **Viewport, camera & orthographic pick (`run:2026-12-20-renderer-live`, `r79p3-s2-7931-act4_panels.log`, Act IV Town `level 103`, `800×600`, `-w` GDI):**
   - Local player at `(x_fp, y_fp) = (330 858 496, 330 530 816)` → `(sx, sy) = (5 048, 5 043)`.
   - `SubtileToIso`: `u = 330 858 496 >> 11 = 161 552`, `v = 330 530 816 >> 11 = 161 392` → `(isoX, isoY) = ((161 552 − 161 392) >> 1, (161 552 + 161 392) >> 2) = (80, 80 736)`.
   - Panel mode `0`: `viewRect = [0, 0, 800, 560]`, `clipRect = [−80, −80, 880, 553]`, `ViewContext.cam = (80 − 400, 80 736 − 280) = (−320, 80 456)`, while `g_Cam = (80 − 400, 80 736 − 300 + 16) = (−320, 80 452)` (`vcamY − 4`).
   - `DrawGrid`: `N = (800 ÷ 160 + 11) + (560 ÷ 80 + 11) = 16 + 18 = 34`; `IsoPxToMacroTile(−320, 80 456) = (1 003, 1 007)` → `gridOrigin = (1 003 − 3, 1 007 − 16) = (1 000, 991)`.
   - Screen pick at `(350, 250)`: `x = 350 + (−320) − 0 = 30`, `y = 250 + 80 452 = 80 702` → `IsoPxToSubtile(30, 80 702) = ((161 404 + 30) >> 5, (161 404 − 30) >> 5) = (5 044, 5 042)`.
   - Opening the right panel (`pm = 1`) shifts `g_PanelShiftX = −200` and `viewRect = [−200, 0, 600, 560]`.
2. **Single-pass bubble-sort bug (`run:2026-12-20-renderer-live`, `r79p3-s2-7933-act2_pops.log`):**
   - Input `room->unitList` `(id, type, isoY)`: `[(7,1,82384), (6,1,82128), (5,1,82184), (6,2,82392), (7,2,81968), (2,1,82312)]`.
   - One pass swaps `7 (82384)` past `6 (82128)` and `5 (82184)`, stops before `6 (82392)`, then swaps `6 (82392)` past `7 (81968)` and `2 (82312)` to the tail.
   - Output: `[(6,1,82128), (5,1,82184), (7,1,82384), (7,2,81968), (2,1,82312), (6,2,82392)]` — still unsorted because `0x0064C149` never restarts from `*head`.
3. **Weighted RGB light accumulation truncation (`run:2026-12-20-renderer-live`, `r79p3-s2-7931-act4_panels.log`):**
   - Cell starts at Act IV Town fixed ambient `(I, R, G, B) = (140, 255, 255, 255)` and receives white player light `atten = 5` (`(255, 255, 255)`).
   - `I_new = min(255, 140 + 5) = 145`; `g_LightRecip[145] = 65 536 ÷ 145 = 451`.
   - `C_new = ((255 × 140 + 255 × 5) × 451) >> 16 = 16 675 725 >> 16 = 254` → `(145, 254, 254, 254)` (white + white rounds down by `1` due to `g_LightRecip` truncation).

## Reimplementation notes

- **`IsoPxToMacroTile` off-by-one on exact negative multiples of `160`.** Any negative dividend (`u < 0` or `v < 0`) subtracts `1` after C truncating division by `160`, so `−160` maps to `−2` rather than `−1` (`[C]`, `fn:sub_00643340_IsoPxToMacroTile@0x00643340`, `run:2026-12-20-renderer-emu`, `run:2026-12-20-renderer-live`).
- **Backend selection forces Direct3D in fullscreen and drops OpenGL/DirectDraw.** `GameMain` clears `-opengl` (slot `5` is `NULL`) and sets `-d3d = !windowed` whenever `-3dfx` is absent, making DirectDraw (`3`) unreachable from `GameMain`; `-w` selects GDI (`1`) (`[C]` `-w` GDI, `run:2026-12-20-renderer-live`; `[I]` fullscreen/Glide/DDraw, `0x004065A9`, `0x00405CB3`–`0x00405D3B`, `0x004F52E0`).
- **`g_CamY` differs from `ViewContext.camY` by `−4` px, and `panelMode = 3` skips `WorldDraw`.** `g_CamY` is `UnitGetIsoY − g_ScreenHeight ÷ 2 + 16` (`ViewContext.camY − 4`), used by `ScreenToWorldPick`, while `ViewContext.camY` uses `viewHeight ÷ 2`; when both side panels are open (`panelMode = 3`), `ClientRenderFrame` skips `WorldDraw` (`[C]`, `fn:sub_0044C990_ClientRenderFrame@0x0044C990`, `0x0045B440`, `0x0044CAED`, `run:2026-12-20-renderer-live`).
- **Wall/roof/lower-wall tiles bin at `(tx, ty − 1)` while standing units bin at `(tx, ty)`.** Because room tiles store their south-west corner `(tx, ty + 1)`, `WorldRoomCollect` subtracts `1` from `ty` on tiles so a cell's upper walls draw behind units standing inside that macro-tile (`[C]`, `fn:sub_004DDB70_WorldDrawListBuild@0x004DDB70`, `run:2026-12-20-renderer-live`).
- **`RoomUnitsSortByIsoY` executes at most one bubble-sort pass per frame.** The outer `do-while` (0x0064C149) jumps back to the loop test (0x0064C0E2) without reloading `cur` from `*head`, so an out-of-order unit drifts at most one slot per frame toward sorted order; equal-`isoY` ties remain stable (`<`), and multi-tile units (`SizeX = 3`) sort solely by center `isoY` (`[C]` single-pass & stability, `fn:sub_0064C0C0_RoomUnitsSortByIsoY@0x0064C0C0`, `0x0064C149`, `run:2026-12-20-renderer-emu`, `run:2026-12-20-renderer-live`; `[I]` no `SizeX = 3` footprint split, `0x004DDA58`).
- **`DrawGridAdd*` tail-skip insertion bug and `3 000`-node pool cap.** `DrawGridAddUpperWall`, `DrawGridAddLowerWall` and `DrawGridAddRoof` scan cell lists with `while (cur->next != NULL)`, never comparing against the tail node; once `ViewContext.nodeCount >= 3 000`, further nodes in that frame are silently dropped (`[I]`, `fn:sub_004DD180_DrawGridAddUpperWall@0x004DD180`, `0x004DD350`, `0x004DD460`, `struct:ViewContext+0x3C`).
- **`Levels.DrawEdges` activates only at `800×600` with `panelMode = 0`.** Edge strips are never drawn at `640×480` or while any side panel is open (`[I]`, `fn:sub_004DE730_WorldDrawFloors@0x004DE730`, `0x004DE798`, `tbl:Levels.txt:DrawEdges`).
- **DT1 `animated = 4` (`0x0400` in `+0x06`) is snow footstep material `5`, not an animation flag.** Only bit 8 (`0x0100`, `animated = 1`) animates (`act4/lava/floor.dt1`, self-lit `0xFF`, `+= 0x50` mod `numFrames << 8`); bit 10 (`0x0400`) maps to snow footstep material `5` in `FloorTileMaterial` (`[C]` `FloorTileMaterial`, `fn:sub_004CAD60_FloorTileMaterial@0x004CAD60`, `run:2026-12-20-renderer-emu`, `run:2026-12-20-renderer-live`; `[I]` lava step, `fn:sub_0066D3B0_AnimTileStepRoom@0x0066D3B0`).
- **Dead 20-subtile cutaway switch, 2D instant alpha snap, and Pass-4 before Pass-5 snap order.** `g_WallCutawayRegionMode` (0x0072A968) is statically `1` with `0` writers, making the legacy 20-subtile orientation switch (0x004DD0B8..0x004DD15F) dead code; `WallCutawayTest` uses strict `LogicRegion <`. On 2D backends (`g_RenderMode <= 3`), roof Pop (`0xFF ↔ 0x00`) and wall cutaway (`0xFF ↔ 0x80`) snap instantaneously (toggling `flags & 0x400`) instead of lerping over `500 ms`, with Pass-4 `DrawCellWallsFiltered` snapping walls before Pass 5 (`[C]`, `data:g_WallCutawayRegionMode@0x0072A968`, `fn:sub_004DD060_WallCutawayTest@0x004DD060`, `fn:sub_004DEF80_DrawCellWallsFiltered@0x004DEF80`, `fn:sub_004DEA70_WorldDrawRoofs@0x004DEA70`, `run:2026-12-20-renderer-emu`, `run:2026-12-20-renderer-live`).
- **Light-grid arithmetic quirks: `LightSetRadiusImmediate` ignores `<= 0`, `g_LightRecip` rounds white down to `254`, and 2D roofs ignore `g_LightGrid`.** `LightSetRadiusImmediate` silently ignores radii `<= 0` (`[I]`, `fn:sub_004742D0_LightSetRadiusImmediate@0x004742D0`); `LightGridAccum` multiplies `(C_old·I_old + C_src·atten)` by integer `g_LightRecip[I_new] = 65536 ÷ I_new` (`[C]`, `fn:sub_004747C0_LightGridAccum@0x004747C0`, `run:2026-12-20-renderer-emu`, `run:2026-12-20-renderer-live`); and on 2D backends (`g_RenderMode < 4`), `TileLightGrid8x8` fills any tile with `roof_height != 0` using uniform act-clock ambient rather than sampling `g_LightGrid` (`[I]`, `fn:sub_004DDEF0_TileLightGrid8x8@0x004DDEF0`).
- **Weather ignores `Levels.IsInside`, giving Level `121` (Temple Entrance) permanent 256-flake blizzard snow.** `WeatherUpdate` and `WeatherSelectActMode` never read `Levels.IsInside` and explicitly include `case 0x79` (`121`) alongside `0x78` (`120` Arreat Summit) for permanent 256-flake blizzard snow; `WeatherParticlesDraw` is skipped entirely when `-lq` is active (`[I]`, `fn:sub_00473F50_WeatherUpdate@0x00473F50`, `fn:sub_004726F0_WeatherSelectActMode@0x004726F0`, `0x00473470`, `tbl:Levels.txt:Rain`, `tbl:Levels.txt:IsInside`).

## Evidence

- [docs/findings/client/0007-isometric-projection-and-draw-order.md](../../findings/client/0007-isometric-projection-and-draw-order.md) — backend dispatch, vtable boundary, orthographic/perspective projection, viewport, room culling, 8-pass `WorldDraw`, `RoomUnitsSortByIsoY`, animated lava, DT1 `flags16`
- [docs/findings/client/0008-wall-fade-and-lighting.md](../../findings/client/0008-wall-fade-and-lighting.md) — preset Pop roof fade, `WallCutawayTest`, 2D snap vs 3D 500 ms lerp, ambient hierarchy, `48×48` subtile light grid, LOS shadowcasting, 2D `.pl2` vs 3D RGB shading, weather particles
- [docs/findings/client/experiments.md](../../findings/client/experiments.md) — `run:2026-12-20-renderer-emu` (`386/386` p-code emulated cases, `11/11` negative controls) and `run:2026-12-20-renderer-live` (`7` live `-w` GDI sessions across `7` levels, `12 051/12 051` checks, `13/13` live negative controls)
- [docs/formats/dt1.md](../../formats/dt1.md#render-facing-tile-header-survey-plan-0079-phase-1), [docs/tables/Levels.md](../../tables/Levels.md#render-lighting-and-weather-columns-plan-0079-phase-1), [docs/tables/LvlTypes.md](../../tables/LvlTypes.md#dt1-slot-and-sharing-survey-plan-0079-phase-1) — Plan 0079 Phase 1 data surveys

## Open questions

- [L] **Live fullscreen 3D (`Direct3D`/`Glide`) and unexercised `-w` branches.** Live harness capture (`run:2026-12-20-renderer-live`) ran under `-w` GDI at `800×600`, so fullscreen Direct3D (`6`) / Glide (`4`) backend selection, live 3D perspective mode, `500 ms` linear alpha interpolation (`g_RenderMode > 3`), `6×6` 3D vertex light grids, `640×480` mode `0`, camera screen shake, Pass-0 backgrounds (`74`/`120`), animated lava stepping, `Levels.DrawEdges`/`FloorFilter`/`LOSDraw`, quest ambient overrides (Den of Evil `8`, Chaos Sanctuary `107..108`, Tainted Sun), dynamic/static LOS shadowcasting, and weather particle loops remain `[I]` from static reading (and ADR-0015 emulation where noted).
- [L] **OS graphics driver internals below `g_pGfxVtable`.** DirectDraw/GDI surface locking, Direct3D/Glide texture upload/caching and Win32 windowing stay out of scope per [ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md).
