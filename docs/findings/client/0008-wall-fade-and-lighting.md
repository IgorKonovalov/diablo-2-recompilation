# 0008 — Wall and roof fade, subtile light grid, act ambient tint, `.pl2` vs RGB shading and weather particles

> **Subsystem:** client/renderer
> **Question:** How does the 1.14d client detect indoor enclosures to fade roofs, cut away occluding walls (`0x400` bit, alpha ramps, `.pl2` translucency), collect light sources and ambient act/level/quest tints, accumulate the `48×48` subtile light grid (falloff, LOS shadows, RGB mixing), choose `.pl2` 32-level shade vs 3D RGB vertex tinting, and tick/render rain, mud, lightning and snow particles (including `IsInside = 1, Rain = 1` level `121`)?
> **Date:** 2026-12-20   **Plan:** [0079](../../plans/done/0079-isometric-world-renderer-and-lighting.md) Phases 2 & 3   **Status:** answered (static reading + ADR-0015 p-code emulation + live client harness verification)

Static reading of the pinned `Game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`), ADR-0015 p-code emulation (`run:2026-12-20-renderer-emu`, `tools/renderer_model.py`, `386/386` cases, `0` mismatches, `0` untraced reads/writes, `11/11` negative controls), and live single-player `-w` client gdb capture on slot 2 (`run:2026-12-20-renderer-live`, `7` sessions across `7` levels `[1, 35, 40, 103, 109, 111, 117]`, `12 051/12 051` checks, `0` mismatches, `0` logger errors, `13/13` live negative controls). Companion to [client/0007](0007-isometric-projection-and-draw-order.md); builds on [client/0002](0002-cof-compositing-and-palettes.md), [client/0003](0003-overlays.md), [drlg/room-tiles](../../specs/drlg/room-tiles.md), and [sim/frame § G1](../../specs/sim/frame.md). Struct layouts live in `re/types/client_renderer.h` and `re/types/client_gfx.h`.

## Answer (summary)

- [C] **Indoor enclosure roof & wall Pop fade is driven by preset Pop rects (`DRLG_PresetPopsUpdate` → `PresetPopSet`), NOT `Levels.IsInside`, and snaps instantly on 2D GDI (`g_RenderMode = 1`) toggling `flags & 0x400`.** Walking into and out of Act II Lut Gholein's Atma's Tavern (`main = 8`) and Act V Harrogath's `townWest.ds1` (`main = 12`) triggers `fn:sub_00667060_PresetPopSet@0x00667060` (`30/30` live enter `mode = 0` and exit `mode = 1` calls). On 2D GDI (`data:g_RenderMode@0x00712CCC = 1`), `fn:sub_004DEA70_WorldDrawRoofs@0x004DEA70` (`0x004DEB73..0x004DEB96`) snaps orientation-15 roofs immediately (`curAlpha = targetAlpha`, clearing `fadeState` bit `2`), setting `entry.flags |= 0x400` on `0xFF → 0x00` (`64/64` fade-outs; `live_roof_no_0x400` fails `64`) and clearing `0x400` on `0x00 → 0xFF` (`47/47` fade-ins, `111/111` total `roof_snap_2d`). Matching Pop walls snap identically (`52/52` wall Pop transitions, `0` mismatches). (run:2026-12-20-renderer-live) [I] The `500 ms` linear alpha interpolation branch (`g_RenderMode > 3`, Glide/Direct3D) and `500 ms` hide timer (`entry+0x24 & 4` on `flags & 0x200` interior tiles) were not exercised under `-w` GDI and stay `[I]`.
- [C] **Occluding wall cutaway uses region IDs (`g_WallCutawayRegionMode = 1` read-only) and snaps `0xFF ↔ 0x80` on 2D GDI (emulated + live).** `fn:sub_004DD060_WallCutawayTest@0x004DD060` (`24/24` emulated + `929/929` live calls: `875` `ret = 0`, `54` `ret = 1`; `cutaway_le_instead_lt` fails `1` emulated, `live_cutaway_le_or_same_reg` fails `23` live) checks `data:g_WallCutawayRegionMode@0x0072A968 = 1` (`0` writers in the binary, making the 20-subtile orientation switch at `0x004DD0B8`–`0x004DD15F` **dead code**) and returns `entry->logicRegion != NULL && region->regionId != g_PlayerRegionId && (g_PlayerTileX < region->x || g_PlayerTileY < region->y)`. On 2D GDI, walls snap instantaneously between `0xFF` (`DrvDrawWallOpaque`) and `0x80` (`DrvDrawWallAlpha(..., 0x80)`), with `fn:sub_004DEF80_DrawCellWallsFiltered@0x004DEF80` (Pass 4, `0x004DF048..0x004DF06A`) snapping `161` entries before Pass 5 (`0x004DF296..0x004DF2B8`, `3` entries): `91` engage (`0xFF → 0x80`), `21` release (`0x80 → 0xFF`), plus `52` Pop transitions (`164/164` `wall_snap_2d`, `0` mismatches). (run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live) [I] Smooth `500 ms` cutaway interpolation (`g_RenderMode > 3`) and the `entry.flags & 4` no-cutaway skip in `fn:sub_004DD180_DrawGridAddUpperWall@0x004DD180` remain `[I]`.
- [I] **2D `.pl2` alpha thresholds & 32-level shade vs 3D RGB vertex tint.** On 2D backends (`GDI`/`DirectDraw`, `data:g_TileBlit2dVtable@0x0072DA60`), `fn:sub_004F82D0_TileBlit2dShadow@0x004F82D0` and `fn:sub_004F84F0_TileBlit2dAlphaWall@0x004F84F0` bucket wall/shadow `alpha` into `.pl2` tables: `< 0x40` skipped, `0x40..0x7F → alpha25 (0x23500)`, `0x80..0xBF → alpha50 (0x13500)` (used for cut-away walls at `0x80`), `>= 0xC0 → alpha75 (0x03500)` (used for DT1 shadows at `0xC0`). Opaque 2D floors/walls (`fn:sub_004F8B80_TileBlit2dFloor@0x004F8B80`, `fn:sub_004F8120_TileBlit2dWall@0x004F8120`) use the 32-level `.pl2` shade table `light >> 3` (flat if `-lq` or corner spread `< 10`, else bilinearly interpolated per pixel; level `31` skips lookup). On 3D backends (`Glide`/`D3D`), `fn:sub_006B9780_D3dPackVertexLight@0x006B9780` multiplies `(R, G, B)` by intensity `I` via a `256×256` LUT (`0x00971740`) and packs `ARGB` directly into hardware vertex diffuse color.
- [C] **Ambient light hierarchy: `Levels` RGB/Intensity vs `ActClockTables` (live across 7 levels) and player `item_lightradius`.** `fn:sub_00474550_RoomGetAmbientLight@0x00474550` uses fixed `Levels.Intensity/Red/Green/Blue` whenever `(R | G | B) != 0` (`171/171` live checks on Act IV Town `103` `(140, 255, 255, 255)` and Act I Catacombs Level 2 `35` `(0, 255, 255, 255)`), and falls back to `ActClockTables` (`0x0061C0B0` / `0x0061C0E0`) whenever `Levels` RGB is `(0, 0, 0)` (`1 032/1 032` live checks across Act I Town `1`, Act II Town `40`, Act V Harrogath `109`, Frigid Highlands `111`, and Frozen Tundra `117`; `live_amb_ignore_clock` fails `1 032`). `fn:sub_00460930_UnitStatLightRadius@0x00460930` applies player stat `89` (`item_lightradius`) as `max(1, min(18, 13 + val)) * 8` (`49/49` live `LSTAT` checks, raising default `13 × 8 = 104` to `14 × 8 = 112` with `Lidless Wall` `+1`; `live_lstat_ignore_stat89` fails `28`). (tbl:Levels.txt:Intensity, tbl:Levels.txt:Red, run:2026-12-20-renderer-live) [I] Quest ambient overrides (`fn:sub_0046BDD0_QuestAmbientLight@0x0046BDD0`: Den of Evil `level 8` clearing ramp `0x0046BD50`, Chaos Sanctuary seals `107..108` `(0xA0, 0xFF, 0x40, 0x30)`, Act II Tainted Sun eclipse `0x007A7430..0x007A7436`), monster/object/missile/overlay light creation, and stat `90` (`item_lightcolor`) remain `[I]`.
- [C] **`48×48` subtile light grid, octagonal distance, intensity-weighted RGB accumulation, circle stamp and sampling (emulated + live).** Every client tick (`fn:sub_00475800_LightGridRebuild@0x00475800`, `146/146` live rebuilds), `data:g_LightGrid@0x007B0E68` centers on `[plrX − 24 .. plrX + 23] × [plrY − 24 .. plrY + 23]` (`data:g_LightMinX@0x007B0A54`, `g_UseRgbLight = 1`), fills per-room ambient light, and accumulates `struct:LightNode+0x00` entries from `data:g_LightListHead@0x007B5668`:
  - Octagonal distance `fn:sub_00474080_LightOctDist@0x00474080` (`40/40` emulated; `light_manhattan_dist` fails `39` emulated / `14` live `LCIRCLE`).
  - Falloff & accumulation `fn:sub_004748D0_LightApplyCircle@0x004748D0` (`8/8` emulated + `14/14` live full `48×48` grids = `32 256` cells, `0` mismatches) + `fn:sub_004747C0_LightGridAccum@0x004747C0` (`30/30` emulated + `1 650/1 650` live calls, `0` mismatches): `atten = ((r − d) · trunc((I << 16) / r)) >> 16`; `I_new = min(255, I_old + atten)`; `C_new = min(255, ((C_old·I_old + C_src·atten) · g_LightRecip[I_new]) >> 16)` where `g_LightRecip[k] = 65536 // k` (`light_unweighted_rgb` fails `29` emulated / `1 650` live, `light_no_clamp_i` fails `16` emulated). At low quality (`quality == 0`), remote players cap at `r <= 16`, monsters force `r = 8`, and missiles skip (`light_no_q0_cap` fails `3` emulated).
  - Lookup `fn:sub_00475AA0_LightGridSample@0x00475AA0` (`6/6` emulated + `575/575` live same-frame lookups, `0` mismatches): clamps `(x8 >> 3) − minX` and `(y8 >> 3) − minY` to `0..47`. (run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
- [I] **Weather particles (`Levels.Rain` / `Mud` / snow) ignore `Levels.IsInside` — level `121` (`Act 5 - Temple Entrance`) runs permanent 256-flake blizzard snow.** `fn:sub_00473F50_WeatherUpdate@0x00473F50` gates solely on `Levels.Rain` (`fn:sub_0061DBA0_LevelGetRain@0x0061DBA0`) and `Levels.Mud` (`fn:sub_0061DC20_LevelGetMud@0x0061DC20`), never reading `Levels.IsInside`. In Act V (`act == 4`), `fn:sub_004726F0_WeatherSelectActMode@0x004726F0` and `fn:sub_00472400_WeatherApplyLevelParams@0x00472400` switch directly on `levelId`: `109..112` roll a `75%` snow chance (`32..87` flakes); `117` snows `100%` (`32..143` flakes); **`120` (Arreat Summit) AND `121` (`0x79`, Temple Entrance, `IsInside = 1, Rain = 1`) both hardcode permanent blizzard snow** (`256` flakes, fixed wind angle `0x1C`, no clear phase!). Acts I & III (`Rain = 1`) run a 4-phase rain + lightning state machine (`0` clear → `1` ramp-up → `2` steady → `3` ramp-down) plus `Mud` ground ripples in Act III (`75..83`). (tbl:Levels.txt:Rain, tbl:Levels.txt:Mud, tbl:Levels.txt:IsInside)

## Leads used

None. All claims derive directly from `Game.exe` disassembly/decompilation, ADR-0015 p-code emulation (`run:2026-12-20-renderer-emu`), live client harness capture (`run:2026-12-20-renderer-live`), and Plan 0079 Phase 1 data surveys ([Levels.md](../../tables/Levels.md)).

## Functions

Symbols tagged `C` are promoted in `re/symbols.csv` from live client verification (`run:2026-12-20-renderer-live`); symbols verified only by static reading or ADR-0015 scratch emulation remain `I` (review rule 14).

| Address | Name | Role | Tag |
|---|---|---|---|
| `0x00460930` | `sub_00460930_UnitStatLightRadius` | applies stat `89` (`item_lightradius`): player `max(0, 13 + v)` (`49/49` live) | C |
| `0x004609A0` | `sub_004609A0_UnitStatLightColor` | applies stat `90` (`item_lightcolor`): `0 → white`, else `RGB = (v>>16, v>>8, v)` | I |
| `0x004609F0` | `sub_004609F0_ClientStatChangeCb` | client stat-change callback dispatching stats `0x59` (`89`) and `0x5A` (`90`) | I |
| `0x00460BF0` | `sub_00460BF0_ClientPlrAssign` | creates player's default radius-`13` white `LightNode` (`unit+0x64`) | I |
| `0x0046BD50` | `sub_0046BD50_DenOfEvilAmbientLight` | Den of Evil (`level 8`) quest-clearing ambient brighten ramp | I |
| `0x0046BDD0` | `sub_0046BDD0_QuestAmbientLight` | quest ambient light override (Den of Evil, Chaos Sanctuary seals, Tainted Sun) | I |
| `0x00472400` | `sub_00472400_WeatherApplyLevelParams` | sets snow flake counts & wind bounds per Act V level (`109..112`, `117`, `120`, `121`) | I |
| `0x004726F0` | `sub_004726F0_WeatherSelectActMode` | selects Act V snow/blizzard (`75%`/`100%`/permanent on `120` & `121`) vs Acts I/III rain | I |
| `0x00472C80` | `sub_00472C80_WeatherSplashesTick` | advances ground rain-splash particle pool (`0x007A89FC`) | I |
| `0x00472D10` | `sub_00472D10_WeatherMudTick` | advances Act III mud-ripple particle pool (`0x007A8A00`) | I |
| `0x00473090` | `sub_00473090_WeatherParticleSpawn` | spawns one `WeatherParticle` (rain streak or snowflake) on local player seed | I |
| `0x004732C0` | `sub_004732C0_WeatherParticlesTick` | updates positions, sine-wave snow sway, landing linger and screen wrap | I |
| `0x00473470` | `sub_00473470_WeatherParticlesDraw` | draws rain streaks or crossed snowflake lines (skipped under `-lq`) | I |
| `0x00473770` | `sub_00473770_WeatherIsMudLevel` | returns `Levels.Mud != 0` for local player's level | I |
| `0x004737B0` | `sub_004737B0_WeatherWindAndSpawnTick` | replenishes particle pool up to `targetCount`, updates wind angle & lightning timer | I |
| `0x00473A70` | `sub_00473A70_WeatherPoolDraw` | draws rain-splash or mud-ripple ground cel pool (mode 3 additive) | I |
| `0x00473C00` | `sub_00473C00_WeatherGroundDraw` | Pass 3: draws both rain-splash and mud-ripple ground pools (`63/63` live pass seq) | C |
| `0x00473D00` | `sub_00473D00_WeatherSetPhase` | transitions 4-phase rain/snow state machine (`0` clear, `1` ramp-up, `2` steady, `3` ramp-down) | I |
| `0x00473E50` | `sub_00473E50_WeatherPhaseTick` | decrements phase timer, linearly interpolates `targetCount`, forces phase `2` on blizzard | I |
| `0x00473F50` | `sub_00473F50_WeatherUpdate` | per-frame weather driver gated strictly by `Levels.Rain` and `Levels.Mud` | I |
| `0x00474080` | `sub_00474080_LightOctDist` | octagonal distance `(max*0x3D7 + min*0x197) >> 10` (emulated `[C]` map) | I |
| `0x004740D0` | `sub_004740D0_LightOctDistStack` | register/stack variant of `LightOctDist` called by `LightApplyCircle` | I |
| `0x004742D0` | `sub_004742D0_LightSetRadiusImmediate` | clamps radius `1..18` (`<= 0` ignored!), sets `cur = target = r * 8`, invalidates type-2 LOS cache | I |
| `0x00474390` | `sub_00474390_LightSetColor` | writes `(R, G, B)` into `LightNode+0x25..+0x27` | I |
| `0x004744B0` | `sub_004744B0_LightGridFillRect` | fills a sub-rectangle of `g_LightGrid` with `(blocked=0, I, R, G, B)` | I |
| `0x00474550` | `sub_00474550_RoomGetAmbientLight` | resolves room ambient light: `Levels` RGB/Intensity (`171/171`) vs `ActClockTables` (`1 032/1 032` live) | C |
| `0x00474610` | `sub_00474610_LightGridInitAmbient` | initializes `48×48` `g_LightGrid` across player room and visible `nearRooms` | I |
| `0x004747C0` | `sub_004747C0_LightGridAccum` | clamps `I` to `255` and mixes `(R,G,B)` via `g_LightRecip[I_new]` (`30/30` emu, `1 650/1 650` live) | C |
| `0x004748D0` | `sub_004748D0_LightApplyCircle` | circular falloff into `48×48` grid (`8/8` emu, `14/14` live = `32 256` cells) | C |
| `0x00474A70` | `sub_00474A70_LightLosCopyBlockers` | copies `48×48` `g_LightGrid.blocked` flags (`<< 4`) into `64×64` LOS work buffer `0x007ACA50` | I |
| `0x00474B50` | `sub_00474B50_LightLosStepSetup` | computes octant step signs and 8-bit slope `(minor << 8) / major` for LOS shadow propagation | I |
| `0x00474C00` | `sub_00474C00_LightLosPropagateCell` | propagates `0..16` occlusion score from 1 or 2 upstream cells into `0x007A8A50` | I |
| `0x00474D70` | `sub_00474D70_LightApplyDynamicLos` | expanding-ring LOS shadowcast + `(8 - (occ>>1)) >> 3` attenuated accumulation (`lightType 0`) | I |
| `0x004750F0` | `sub_004750F0_LightBuildStaticLos` | builds cached LOS occlusion buffer at `LightNode.extraBuf (+0x30)` (`lightType 2`) | I |
| `0x00475420` | `sub_00475420_LightApplyStaticLos` | applies cached `extraBuf` LOS occlusion + octagonal falloff (`lightType 2`) | I |
| `0x004755A0` | `sub_004755A0_LightUpdateAndApply` | tracks owner unit `(posX>>13)+4`, steps `curRadius` by `±8`, dispatches to circle/LOS applier | I |
| `0x004756D0` | `sub_004756D0_LightGridMarkBlockers` | populates `g_LightGrid[i].blocked` via `COLL_CellTestAt(room, x, y, 0x22)` | I |
| `0x00475780` | `sub_00475780_LightQualityLevel` | selects lighting quality `0..2` from `-lq` and frame rate (`0x007A04A8`) with `2 001` ms hysteresis | I |
| `0x00475800` | `sub_00475800_LightGridRebuild` | per-tick `48×48` subtile light-grid rebuild around local player (`146/146` live) | C |
| `0x00475930` | `sub_00475930_LightInvalidateStaticRoom` | room-change callback clearing `LightNode.losValid (+0x2C)` for nearby type-2 static lights | I |
| `0x00475AA0` | `sub_00475AA0_LightGridSample` | samples `(I, R, G, B)` from `g_LightGrid` with `0..47` clamp (`6/6` emu, `575/575` live) | C |
| `0x00475B40` | `sub_00475B40_LightSystemInit` | registers `LightInvalidateStaticRoom` and fills `g_LightRecip[k] = 65536 / k` (`k = 1..255`) | I |
| `0x004ACC70` | `sub_004ACC70_MonBossLightCreate` | gives boss/champion radius-`7` light (champions roll 3 client LCG draws for random RGB) | I |
| `0x004AE210` | `sub_004AE210_MonLightCreate` | creates monster light from `max(MonUModLight, MonStats2.light)` (or `3` in Den of Evil) | I |
| `0x004BC580` | `sub_004BC580_ObjLightUpdate` | creates/updates object light with radius `Objects.LightDiameter >> 1` and RGB | I |
| `0x004CD1C0` | `sub_004CD1C0_ClientMissileFlicker` | ticks missile light flicker: `RNG_RangeB(&missile->seed, Missiles.Flicker)` → `LightSetTargetRadius` | I |
| `0x004CD540` | `sub_004CD540_ClientMissileCreate` | spawns client missile and creates its `LightNode` from `Missiles.Light/Red/Green/Blue` | I |
| `0x004DD060` | `sub_004DD060_WallCutawayTest` | region-based occluding wall cutaway predicate (`24/24` emu, `929/929` live) | C |
| `0x004DD180` | `sub_004DD180_DrawGridAddUpperWall` | bins upper wall (`1..14`) and starts/reverses `0xFF ↔ 0x80` cutaway ramp via `WallCutawayTest` | I |
| `0x004DDEF0` | `sub_004DDEF0_TileLightGrid8x8` | fills 2D `8×8` floor/roof light buffer (from `LightGridSample` or act ambient for roofs) | I |
| `0x004DE070` | `sub_004DE070_TileLightGrid6x6Ortho` | fills 3D orthographic `6×6` floor/roof vertex light buffer (4 corners only if `-lq`) | I |
| `0x004DE260` | `sub_004DE260_TileLightGrid6x6Persp` | fills 3D perspective `6×6` floor/roof vertex light buffer via `DrvPerspProject` | I |
| `0x004DED20` | `sub_004DED20_WorldAmbientSync` | refreshes global ambient light `(0x007C8A6C..6F)` from act clock or player room `Levels` | I |
| `0x004DEF80` | `sub_004DEF80_DrawCellWallsFiltered` | Pass 4 wall filter & 2D alpha snap (`161/161` live Pass-4 snaps) | C |
| `0x004F8120` | `sub_004F8120_TileBlit2dWall` | 2D opaque wall block blitter: flat `.pl2` shade (`L>>3`) when spread `< 10` or `-lq`, else smooth | I |
| `0x004F82D0` | `sub_004F82D0_TileBlit2dShadow` | 2D shadow/alpha-only block blitter: `<0x40` skip, `0x40..0x7F` 25%, `0x80..0xBF` 50%, `>=0xC0` 75% | I |
| `0x004F84F0` | `sub_004F84F0_TileBlit2dAlphaWall` | 2D lit+alpha wall block blitter: `.pl2` 32-level shade then alpha table (`alpha25/50/75`) | I |
| `0x004F8B80` | `sub_004F8B80_TileBlit2dFloor` | 2D floor/roof blitter: `.pl2` 32-level shade (flat if `-lq` or spread `< 10`, else smooth) | I |
| `0x00512F90` | `sub_00512F90_DdDrawShadowTile` | DirectDraw vtable `+0xA4`: draws orientation-13 shadow tile at alpha `0xC0` (`alpha75`) | I |
| `0x005130A0` | `sub_005130A0_DdDrawWallAlpha` | DirectDraw vtable `+0xA0`: clips 32×32 wall blocks and calls `TileBlit2dAlphaWall` | I |
| `0x005131B0` | `sub_005131B0_DdDrawWallOpaque` | DirectDraw vtable `+0x9C`: clips 32×32 wall blocks and calls `TileBlit2dWall` | I |
| `0x005132C0` | `sub_005132C0_DdDrawFloorRoof` | DirectDraw vtable `+0x7C`: delegates floor/roof tile to `TileBlit2dFloor` | I |
| `0x00619D70` | `sub_00619D70_RoomGetLevelLight` | forwards room's level ID to `LevelDefGetAmbient` | I |
| `0x0061ACD0` | `sub_0061ACD0_RoomPopsUpdate` | wrapper calling `DRLG_PresetPopsUpdate` on player movement | I |
| `0x0061DBA0` | `sub_0061DBA0_LevelGetRain` | reads `Levels.Rain` (`+0x005` u8) | I |
| `0x0061DC20` | `sub_0061DC20_LevelGetMud` | reads `Levels.Mud` (`+0x006` u8) | I |
| `0x00667060` | `sub_00667060_PresetPopSet` | schedules indoor Pop roof/wall fade (`0xFF ↔ 0x00`) on enter/exit (`30/30` live) | C |
| `0x0066BFD0` | `sub_0066BFD0_LevelDefGetAmbient` | reads `LevelDefs.Intensity/Red/Green/Blue` (`+0x088..+0x08B`) | I |
| `0x006B9780` | `sub_006B9780_D3dPackVertexLight` | packs `(alpha, R*I, G*I, B*I)` via `0x00971740` 256×256 brightness LUT into D3D diffuse color | I |

Data globals (`C` in `re/symbols.csv` from `run:2026-12-20-renderer-live`): `data:g_UseRgbLight@0x00712B8C`, `data:g_WallCutawayRegionMode@0x0072A968`, `data:g_LightMinX@0x007B0A54`, `data:g_LightGrid@0x007B0E68`, `data:g_LightListHead@0x007B5668`, `data:g_PlayerTileX@0x007C8A08`, `data:g_PlayerRegionId@0x007C8A0C`, `data:g_PlayerTileY@0x007C8A10`. Remaining `I` globals: `data:g_TileBlit2dVtable@0x0072DA60`, `data:g_LightRecip@0x007B0A68`.

## Walkthrough

### 1. Indoor enclosure roof fade & occluding wall cutaway (`0x400` bit & 500 ms ramp)

```mermaid
flowchart TD
  M["ClientUnitSetPos (player move)"] --> P["DRLG_PresetPopsUpdate (0x006671E0)"]
  P -- "enter Pop rect" --> P0["PresetPopSet(mainIdx, 0): 0xFF -> 0x00 (500 ms), show flags&0x200"]
  P -- "leave Pop rect" --> P1["PresetPopSet(mainIdx, 1): 0x00 -> 0xFF (500 ms), hide flags&0x200 after 500 ms"]
  B["DrawGridAddUpperWall (0x004DD180)"] --> C{"flags & 4 (no-cutaway)?"}
  C -- "yes" --> K["Keep alpha = 0xFF"]
  C -- "no" --> W["WallCutawayTest (regionId != plrRegion && plrX < regX || plrY < regY)"]
  W -- "true" --> W1["Ramp alpha 0xFF -> 0x80 (500 ms, state |= 3)"]
  W -- "false" --> W0["Ramp alpha 0x80 -> 0xFF (500 ms, state = state&~1 | 2)"]
  P0 --> R["Draw pass (0x004DEA70 / 0x004DF1C0 / 0x004DEF80)"]
  P1 --> R
  W1 --> R
  W0 --> R
  R --> G{"g_RenderMode > 3 (3D)?"}
  G -- "no (GDI/DDraw)" --> SN["Snap curAlpha = targetAlpha immediately"]
  G -- "yes (Glide/D3D)" --> LR["Linear 500 ms ramp via GetTickCount()"]
  SN --> F4["curAlpha == 0 ? flags |= 0x400 : flags &= ~0x400; skip if flags & 0x408"]
  LR --> F4
```

- [C] **Indoor enclosure roof & wall Pop fade (`fn:DRLG_PresetPopsUpdate@0x006671E0` + `fn:sub_00667060_PresetPopSet@0x00667060`, `run:2026-12-20-renderer-live`).** Entering a preset Pop rect invokes `PresetPopSet(mainIdx, 0)` (`30/30` live enter/exit calls across Act II Lut Gholein `main = 8` and Act V Harrogath `main = 12`), scheduling `0xFF → 0x00` on enter and `0x00 → 0xFF` on exit, and clearing `flags & 8` on interior `flags & 0x200` walls. [I] Mid-ramp proportional `endMs` reversal (`((curAlpha − 0xFF) * 500) / 0xFF + endMs` or `endMs − (curAlpha * 500) / 0xFF`) and the `500 ms` `entry+0x24 |= 4` hide timer on `flags & 0x200` exit remain `[I]` (only 2D instant snap was exercised under `-w`).
- [C] **Occluding wall cutaway (`fn:sub_004DD060_WallCutawayTest@0x004DD060`, `24/24` emulated + `929/929` live calls).** `data:g_WallCutawayRegionMode@0x0072A968` is `1` in `.data` (`0` writers across `Game.exe`), so `WallCutawayTest` always evaluates:
  ```c
  // fn:sub_004DD060_WallCutawayTest@0x004DD060 (active branch, g_WallCutawayRegionMode == 1)
  LogicRegion *reg = entry->pLogicRegion;   // +0x10
  if (!reg || reg->regionId == g_PlayerRegionId) return false;
  return (g_PlayerTileX < reg->x) || (g_PlayerTileY < reg->y);
  ```
  The legacy 20-subtile orientation switch at `0x004DD0B8`–`0x004DD15F` (`0 < wx − px*5 < 20` on orientations `{1,4,5,7,8,10,12}` or `0 < wy − py*5 < 20` on `{2,3,6,7,9,11,12}`) is dead code in 1.14d. `cutaway_le_instead_lt` fails `1` emulated case, and `live_cutaway_le_or_same_reg` fails `23` live calls (`875` `ret = 0`, `54` `ret = 1`). (run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
- [C] **2D instant alpha snap, `0x400` mark, and Pass-4 vs Pass-5 snap order (`0x004DEF80`, `0x004DF1C0`, `0x004DEA70`, `run:2026-12-20-renderer-live`).**
  - On 2D GDI (`g_RenderMode = 1 <= 3`), any roof (`0x004DEB73..0x004DEB96`) or wall (`0x004DF048..0x004DF06A` in `DrawCellWallsFiltered`, Pass 4; `0x004DF296..0x004DF2B8` in `WorldDrawWallsAndUnits`, Pass 5) with `entry+0x24 & 2` snaps immediately to `curAlpha = targetAlpha (+0x2A)`, clears `fadeState` bit `2`, and updates `entry.flags`: `curAlpha == 0 ? flags |= 0x400 : flags &= ~0x400` (`111/111` `roof_snap_2d`: `64` fade-outs + `47` fade-ins; `164/164` `wall_snap_2d`: `91` cutaway engage `0xFF → 0x80`, `21` cutaway release `0x80 → 0xFF`, `52` wall Pop transitions; `live_roof_no_0x400` fails `64`). When Pass 4 executes (`passMask & 8`), `DrawCellWallsFiltered` runs its snap loop **before** Pass 5 (`161` Pass-4 snaps vs `3` Pass-5 snaps).
  - Opaque walls (`curAlpha == 0xFF`) submit via `DrvDrawWallOpaque`; cut-away walls (`curAlpha == 0x80`) submit via `DrvDrawWallAlpha(..., 0x80)` (`10/10` live `blit_diag_order` frames).
  - [I] On 3D backends (`g_RenderMode > 3`, Glide/D3D), mid-ramp interpolation `curAlpha = startAlpha + ((targetAlpha − startAlpha) * (now − endMs + 500)) / 500`, and on 2D backends `.pl2` blend-table bucketing (`< 0x40` skip, `0x40..0x7F → alpha25`, `0x80..0xBF → alpha50`, `>= 0xC0 → alpha75` in `0x004F82D0` / `0x004F84F0`) remain `[I]`.

### 2. Ambient tint, light-source collection, `48×48` subtile light grid & shading paths

```mermaid
flowchart TD
  T["LightGridRebuild (0x00475800, 1/tick)"] --> O["Grid origin: [plrX-24..plrX+23] x [plrY-24..plrY+23]"]
  O --> A["LightGridInitAmbient (0x00474610): Quest -> Levels RGB/I -> ActClock"]
  A --> B["LightGridMarkBlockers (0x004756D0): COLL_CellTestAt(0x22)"]
  B --> Q["LightQualityLevel (0x00475780): 0 (-lq/low FPS), 1 (mid), 2 (high)"]
  Q --> L["Walk g_LightListHead (0x007B5668): LightUpdateAndApply (0x004755A0)"]
  L --> D0{"lightType == 0 && quality >= 2?"}
  D0 -- "yes" --> LOS["LightApplyDynamicLos (64x64 ring raycast, occ 0..16)"]
  D0 -- "no, type != 2" --> CIR["LightApplyCircle (octagonal dist, quality=0 caps)"]
  D0 -- "type == 2" --> STA["LightBuildStaticLos (cached extraBuf) + LightApplyStaticLos"]
  LOS --> ACC["LightGridAccum (I clamp 255, g_LightRecip RGB blend)"]
  CIR --> ACC
  STA --> ACC
```

- [C] **Ambient light hierarchy: `Levels` RGB/Intensity vs `ActClockTables` (`fn:sub_00474550_RoomGetAmbientLight@0x00474550`, `run:2026-12-20-renderer-live`).**
  1. [I] **Quest override (`fn:sub_0046BDD0_QuestAmbientLight@0x0046BDD0`):** level `8` (Den of Evil) calls `fn:sub_0046BD50_DenOfEvilAmbientLight@0x0046BD50` (`(0x50, 0xFF, 0x40, 0x30)` or cosine-ramped brighten when clearing); levels `107..108` (River of Flame / Chaos Sanctuary) return `(0xA0, 0xFF, 0x40, 0x30)` when Diablo's seals have triggered (`0x007A7460 != 0 && 0x007129D0 == -1`); other levels return the global eclipse override `0x007A7430..0x007A7436` (Tainted Sun). Used whenever `(R | G | B) != 0`.
  2. [C] **Level fixed ambient (`fn:sub_00619D70_RoomGetLevelLight@0x00619D70` → `fn:sub_0066BFD0_LevelDefGetAmbient@0x0066BFD0`):** reads `LevelDefs.Intensity (+0x88)`, `Red (+0x89)`, `Green (+0x8A)`, `Blue (+0x8B)` and is selected whenever `(R | G | B) != 0` (`171/171` live checks on Act IV Town `103` `(140, 255, 255, 255)` and Catacombs Level 2 `35` `(0, 255, 255, 255)`).
  3. [C] **Act daylight clock (`0x0061C0B0`, `0x0061C0E0`):** selected when `Levels` RGB is `(0, 0, 0)`, reading `ActClockTables` (`1 032/1 032` live checks across Act I Town `1`, Act II Town `40`, Act V Harrogath `109`, Frigid Highlands `111`, and Frozen Tundra `117`; `live_amb_ignore_clock` fails `1 032`; [sim/frame § G1](../../specs/sim/frame.md)).
- [I] **Light-source collection (`struct:LightNode+0x00`, list `data:g_LightListHead@0x007B5668`, `fn:sub_00474160_LightCreate@0x00474160`).** Every `LightCreate` clamps `radius` to `1..18` (`< 1` returns `NULL`), stores `curRadius = targetRadius = radius * 8` (`8..144`), and tracks owner position `(posX_fp >> 13) + 4` (`subtile * 8 + 4`) each tick (`fn:sub_004755A0_LightUpdateAndApply@0x004755A0`, stepping `curRadius` by `±8` toward `targetRadius`, clamping `> 255` to `0xF8`):
  - [C] **Player `item_lightradius` (`fn:sub_00460930_UnitStatLightRadius@0x00460930`):** applies stat `89` as `max(1, min(18, 13 + stat89)) * 8` (`49/49` live `LSTAT` checks with `Lidless Wall` `+1` shifting `104 → 112`; `live_lstat_ignore_stat89` fails `28`). (run:2026-12-20-renderer-live) [I] `fn:sub_00460BF0_ClientPlrAssign@0x00460BF0` default creation, `r <= 0` ignore in `fn:sub_004742D0_LightSetRadiusImmediate@0x004742D0`, and stat `90` (`item_lightcolor`, `fn:sub_004609A0_UnitStatLightColor@0x004609A0` → `fn:sub_00474390_LightSetColor@0x00474390`) remain `[I]`.
  - **Monsters (`fn:sub_004AE210_MonLightCreate@0x004AE210`, `fn:sub_004ACC70_MonBossLightCreate@0x004ACC70`):** `r = max(MonUModLight(u), MonStats2.light (+0x11E))` (forced to `3` in Den of Evil when clearing quest active), RGB from `MonStats2.light-r/g/b (+0x11F..+0x121)`. Bosses/champions get radius `7` (`MonBossLightCreate`); champions (`flags & 4`) roll **3 client LCG draws** on `unit+0x20` for random `(R, G, B)`!
  - **Objects (`fn:sub_004BC580_ObjLightUpdate@0x004BC580`):** radius `Objects.LightDiameter >> 1`, RGB from `Objects.LightR/G/B`.
  - **Missiles (`fn:sub_004CD540_ClientMissileCreate@0x004CD540`, `fn:sub_004CD1C0_ClientMissileFlicker@0x004CD1C0`):** radius `Missiles.Light (+0x130)`, RGB from `+0x132..+0x134`; flicker calls `RNG_RangeB(&missile->seed, Missiles.Flicker (+0x131))` every 4th animation step to perturb `targetRadius`.
  - **Overlays:** `Overlay.InitRadius` → `Overlay.Radius` and RGB ([client/0003](0003-overlays.md)).
- [C] **Subtile light-falloff, RGB accumulation, quality-0 caps & sampling (emulated + live, `run:2026-12-20-renderer-emu`, `run:2026-12-20-renderer-live`).**
  - `fn:sub_00475800_LightGridRebuild@0x00475800` (`146/146` live rebuilds): centers `[g_LightMinX, g_LightMinY] = [plrX − 24, plrY − 24]` with `g_UseRgbLight = 1`.
  - `fn:sub_00474080_LightOctDist@0x00474080` (`40/40` emulated): `d = (max(|dx|,|dy|) * 0x3D7 + min(|dx|,|dy|) * 0x197) >> 10` (`983/1024 ≈ 0.960`, `407/1024 ≈ 0.397`; `light_manhattan_dist` fails `39` emulated / `14` live `LCIRCLE`).
  - `fn:sub_004748D0_LightApplyCircle@0x004748D0` (`8/8` emulated + `14/14` live full `48×48` grids = `32 256` cells): for `startX = (lx & ~7) − r`, `startY = (ly & ~7) − r`, `n = ((2·r) >> 3) + 1`, `slope = trunc((I << 16) / r)`, computes `atten = ((r − d) * slope) >> 16` at every `(startX + 8i, startY + 8j)` and calls `LightGridAccum` when `atten > 0`. When `quality == 0`, remote players (`type == 0, id != localPlr->id`) cap at `r <= 16`, monsters (`type == 1`) force `r = 8`, and missiles (`type == 3`) return immediately (`light_no_q0_cap` fails `3` emulated).
  - `fn:sub_004747C0_LightGridAccum@0x004747C0` (`30/30` emulated + `1 650/1 650` live calls): `I_new = min(255, I_old + atten)`, `inv = g_LightRecip[I_new]` (`0x10000 // I_new`, built by `fn:sub_00475B40_LightSystemInit@0x00475B40`), and since `data:g_UseRgbLight@0x00712B8C == 1` (read-only constant, `0` writers): `C_new = min(255, ((C_old * I_old + C_src * atten) * inv) >> 16)` for each of `R, G, B` (`light_unweighted_rgb` fails `29` emulated / `1 650` live, `light_no_clamp_i` fails `16` emulated).
  - `fn:sub_00475AA0_LightGridSample@0x00475AA0` (`6/6` emulated + `575/575` live same-frame lookups): clamps `gx = (x8 >> 3) − g_LightMinX` and `gy = (y8 >> 3) − g_LightMinY` to `0..47`, returning `(I, R, G, B)`. (run:2026-12-20-renderer-emu, run:2026-12-20-renderer-live)
- [I] **Dynamic & cached LOS shadowcasting (`0x00474D70`, `0x004750F0`, `0x00475420`, `0x00475780`).** `LightQualityLevel` returns `0` under `-lq` (unless `0x004CCF30() != 0`) or FPS `< 10`, `1` for FPS `10..15`, `2` for FPS `>= 16` (with `2 001` ms hysteresis). For `lightType == 0` at `quality >= 2` (`LightApplyDynamicLos`), or `lightType == 2` cached into `LightNode.extraBuf (+0x30)` (`LightBuildStaticLos` + `LightApplyStaticLos`, invalidated on room changes by `LightInvalidateStaticRoom`), `LightLosCopyBlockers` copies `COLL_CellTestAt(..., 0x22)` blockers (`0` or `16`) into `0x007ACA50`, then expands concentric square rings `2 .. r>>3` around `(32, 32)` propagating `occ ∈ 0..16` into `0x007A8A50` via `LightLosStepSetup` + `LightLosPropagateCell` (8-bit slope `(minor << 8) / major`). Any cell with `occ < 16` attenuates `atten` by `(8 − (occ >> 1)) >> 3` before `LightGridAccum`.
- [I] **2D `.pl2` 32-level shade vs 3D RGB vertex tint (`0x004DDEF0`, `0x004F8B80`, `0x004DE070`, `0x006B9780`).**
  - **2D (`g_RenderMode < 4`, GDI/DDraw):** floors/roofs fill an `8×8` grid via `fn:sub_004DDEF0_TileLightGrid8x8@0x004DDEF0` (`roof_height != 0` fills uniform act-clock ambient instead of sampling `g_LightGrid`!), and `fn:sub_004F8B80_TileBlit2dFloor@0x004F8B80` / `fn:sub_004F8120_TileBlit2dWall@0x004F8120` shade using the 32-level `.pl2` light table `L >> 3` (flat single level when `-lq` or 3-edge spread `< 10`, else smooth bilinear per-pixel light index; `(L & 0xF8) == 0xF8` skips lookup). RGB channels are ignored on 2D tiles.
  - **3D (`g_RenderMode >= 4`, Glide/D3D):** floors/roofs fill a `6×6` vertex grid (`fn:sub_004DE070_TileLightGrid6x6Ortho@0x004DE070` or `fn:sub_004DE260_TileLightGrid6x6Persp@0x004DE260`; 4 outer corners only when `-lq`), walls sample `data:g_WallLightPointCount@0x006DB9D8[dt1.direction]` (`6` points for `direction 1..9`), and `fn:sub_006B9780_D3dPackVertexLight@0x006B9780` multiplies each `(R, G, B)` channel by `I` through a `256×256` LUT (`0x00971740`) into 32-bit `ARGB` hardware vertex diffuse color.

### 3. Client weather particles (`Levels.Rain` / `Mud` / snow, and level `121`)

- [I] **Gating (`fn:sub_00473F50_WeatherUpdate@0x00473F50`, `fn:sub_00473910_WeatherTick@0x00473910`).** Both functions query ONLY `Levels.Rain` (`fn:sub_0061DBA0_LevelGetRain@0x0061DBA0`) and `Levels.Mud` (`fn:sub_0061DC20_LevelGetMud@0x0061DC20`) — **`Levels.IsInside` is never tested**. When entering a `Rain == 0` level, falling particles (`0x007A8A04`) and rain splashes (`0x007A89FC`) clear immediately; when `Mud == 0`, mud ripples (`0x007A8A00`) clear immediately.
- [I] **Act V snow & level `121` (`IsInside = 1, Rain = 1`) blizzard behaviour (`fn:sub_004726F0_WeatherSelectActMode@0x004726F0`, `fn:sub_00472400_WeatherApplyLevelParams@0x00472400`).** On entering an Act V level (`DRLG_ActFromLevelId == 4`):
  - **Levels `109..112` (`0x6D..0x70`, Harrogath / Foothills / Highlands / Plateau):** `75%` snow chance (`rand % 100 >= 25` on local player seed), `targetCount = RNG_RangeOffset(seed, 32, 56)` (`32..87`), wind angle `42..212`.
  - **Level `117` (`0x75`, Frozen Tundra):** `100%` snow chance (`iVar6 = 0`), larger flakes (`0x007A8A18 = 1`), `targetCount = RNG_RangeOffset(seed, 32, 112)` (`32..143`).
  - **Levels `120` (`0x78`, Arreat Summit) AND `121` (`0x79`, `Act 5 - Temple Entrance`, `IsInside = 1, Rain = 1`):** both match `case 0x78: case 0x79:`, setting permanent blizzard flag `0x007A8A1C = 1`, `0x007A8A18 = 1`, `targetCount = 256` (`0x100`), fixed wind angle `0x1C` (`28`), forcing phase `2` (steady) continuously (`0x00473E50` line 708). Because weather ignores `IsInside`, Nihlathak's Temple Entrance (`121`) gets full permanent blizzard snow identically to Arreat Summit.
  - **Level `136` (`0x88`, Uber Tristram, `Act = 4, Rain = 1`):** hits the default branch of `WeatherSelectActMode` (`iVar6 = 0`, `local_8 = 0`), enabling standard Act V snow with previous `targetCount`!
- [I] **Acts I & III rain, lightning and `Mud` (`0x00473D00`, `0x00473E50`, `0x004737B0`, `0x00473090`, `0x004732C0`, `0x00473470`).**
  - Four-phase cycle (`0` clear → `1` ramp-up `0 → maxCount` → `2` steady → `3` ramp-down `maxCount → 0`), each phase duration rolled via `RNG_RangeOffset(&localPlr->seed, ...)` in `WeatherPhaseTick`. Phase `1` sets `maxCount = RNG_RangeOffset(seed, 32, 224)` (`32..255`).
  - `WeatherParticleSpawn` allocates a `0x28`-byte `struct:WeatherParticle+0x00` on local player's client seed: `screenX ∈ [0, W)`, `groundY ∈ [40, H−47)`, `screenY ∈ [−20, groundY)`, `phase ∈ [0, 511]`. Rain streaks pick act-clock-dependent palette color (`0x7F` alpha at phase 0, `0xFF` otherwise) and linger `3` ticks after landing; snowflakes pick size `0..7` from `groundY` depth, sway horizontally by `sin((tick<<9)/25 + phase)`, wrap `screenX mod W`, and draw as two crossed line segments (`0x006D6E78` table, `WeatherParticlesDraw`, skipped entirely when `-lq` is active!).
  - Lightning (`0x00473910_WeatherTick` when `0x007A8A08 != 0`): flashes full-viewport white rect (`0x004F6300(..., 0xFF, 5)`) when `0x007BB390 > 9`, and plays thunder sound (`0x004B9A00` / `0x004B99A0`) with `RNG_RangeOffset` delay `500..1 999` ticks.
  - `WeatherGroundDraw` (Pass 3) renders rain splashes (`0x007A89FC`) and Act III `Mud` ripples (`0x007A8A00`, spawned on `flags16 & 2` floor tiles in Pass 2) via `WeatherPoolDraw` (`draw_mode = 3` additive).

## Data touched

- `tbl:Levels.txt:Intensity`, `tbl:Levels.txt:Red`, `tbl:Levels.txt:Green`, `tbl:Levels.txt:Blue`, `tbl:Levels.txt:Rain`, `tbl:Levels.txt:Mud`, `tbl:Levels.txt:IsInside`
- `tbl:MonStats2.txt:light`, `tbl:Objects.txt:LightDiameter`, `tbl:Missiles.txt:Light`, `tbl:Missiles.txt:Flicker`, `tbl:Overlay.txt:InitRadius`, `tbl:Overlay.txt:Radius`
- `tbl:ItemStatCost.txt:item_lightradius` (stat `89`), `tbl:ItemStatCost.txt:item_lightcolor` (stat `90`)
- `struct:LightNode+0x00`, `struct:LightGridCell+0x00`, `struct:WeatherParticle+0x00`, `struct:Pl2TableSet+0x00`

## Dead ends

- Expected `WallCutawayTest` (`0x004DD060`) to use its 20-subtile orientation switch; `g_WallCutawayRegionMode` (`0x0072A968`) is statically `1` with `0` writers in `Game.exe`, so only the `LogicRegion` branch executes in 1.14d.
- Expected `Levels.IsInside` to suppress snow on level `121` (`Act 5 - Temple Entrance`, `IsInside = 1, Rain = 1`); weather never reads `IsInside`, and both `WeatherSelectActMode` and `WeatherApplyLevelParams` explicitly list `case 0x79` (`121`) alongside `0x78` (`120`) for permanent 256-flake blizzard snow.

## Open questions

- 3D `500 ms` linear alpha interpolation (`g_RenderMode > 3`, `0x004DEB3F`), 2D `.pl2` bilinear vs flat shading internals (`fn:sub_004F8B80_TileBlit2dFloor@0x004F8B80`), quest ambient overrides (`fn:sub_0046BDD0_QuestAmbientLight@0x0046BDD0`), dynamic/static LOS shadowcasting internals (`0x00474D70`, `0x004750F0`), and weather particle simulation (`fn:sub_00473F50_WeatherUpdate@0x00473F50`) remain `[I]` (out of scope for `-w` GDI Phase 3 capture `run:2026-12-20-renderer-live`; ready for Phase 4 spec).
