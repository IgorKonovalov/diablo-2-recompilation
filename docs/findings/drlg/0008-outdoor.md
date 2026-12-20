# 0008 — The outdoor generators: level outline, borders, placements, act layouts and the border stamps

> **Subsystem:** drlg/outdoor
> **Question:** How does a `DrlgType` 3 level become its grid of outdoor cells: which act generator runs, how it lays the border, seams, cliffs, rivers and paths, where it puts the preset areas, and what it draws from the level seed, in which order?
> **Date:** 2026-10-14, Phase 2 and the § 16 tables 2026-10-15   **Plan:** 0026 (Phase 1, 1b, 2, Phase 3 follow-up)   **Status:** reproduced: `tools/drlg.py gen` models the window (run:2026-10-15-drlg-outdoor, § 15); level 39 reproduced in run:2026-10-15-cow-arcane (plan 0027 Phase 3, § 15); level 134 stays `[I]` (not reachable on the harness)

Phase 1 reads the outdoor window of [drlg/0003](0003-generator-dispatch.md) (`OD0`–`OD1`, the oracle of
[drlg/overview](../../specs/drlg/README.md) step 9) end to end. That is everything `sub_00675360_OutdoorLevelBuild` runs
between allocating the four cell grids and `sub_006750F0_OutdoorRoomsCreate`. It also reads Act III's jungle link layout,
which plan 0022 left to this plan ([drlg/0007 § Boundary](0007-warps.md#boundary-for-phase-2)). The reading is decompile plus
disassembly for the register arguments. `tools/outdoor_replay.py` (Acts I, II, IV, V) and `tools/jungle_replay.py` (Act III)
are reading checks like `tools/maze_replay.py`: they replay the 370 logged windows and compare the seed after the window and
every preset (and out room) the window leaves. § 13 lists what they cover.
The paths it covers are confirmed; the rest are inferred. Phase 2 (§ 15) moved the generators into `tools/drlg.py` (class
`Outdoor`, Act III's link layout `act_links_a3`), replaced the `OD0`–`OD1` oracle of `drlg.py gen`, and checked every level-seed
step of the window and the final grids cell for cell in run:2026-10-15-drlg-outdoor (29 levels, 0 mismatches).

## Answer (summary)

- [C] **Dispatch.** (Level 39 in run:2026-10-15-cow-arcane; level 134 `[I]`: no harness game reaches it, § 15.) `sub_00675360_OutdoorLevelBuild` sets the grid to `cw = L.w / 8` × `ch = L.h / 8` cells (signed, toward
  zero) and allocates four grids of that size. It builds the level outline (a vertex ring, § 3, no draw) and switches on the
  act index, except that level 134 takes Act II. Act I runs levels 2–7, 17 and 39, Act II 41–46 and 134, Act III 76–83,
  Act IV 104–106 and 108, Act V 110–112 and 117. No generator branches on difficulty, expansion or player count. Act III's
  jungle sizes come from `Levels` `SizeX/Y[difficulty]`, which are equal in all three difficulties.
  (fn:sub_00675360_OutdoorLevelBuild@0x00675360, fn:sub_006807F0_OutdoorAct1@0x006807F0,
  fn:sub_0067F980_OutdoorAct2@0x0067F980, fn:sub_0067F450_OutdoorAct3@0x0067F450, fn:sub_0067E890_OutdoorAct4@0x0067E890,
  fn:sub_0067E600_OutdoorAct5@0x0067E600, run:2026-10-12-drlg-gen, run:2026-10-15-drlg-outdoor, run:2026-10-15-cow-arcane)
- [C] **The cell grid is the generator's output.** Cell bit `0x200` marks a preset footprint, and bits 16–19 hold its file
  index. The def grid holds the preset `Def` at the anchor cell only. `0x100` marks a covered cell (no room), and `0x1` a
  border. `0x400` is a seam opening, `0x800` a waypoint, `0x1000` a shrine and `0x80` a road. grid0 becomes the out room's
  `+0x28` flags: warp slot `0x10<<k`, shrine `0x1000<<r`, waypoint `0x10000`/`0x20000`. § 2 has the full table. An out room's
  `+0x28` is its grid0 cell `| 0x80000` (`| 0x40000` on the client copy), checked at every logged warp-point build (§ 15).
  (fn:sub_006743C0_OutPresetPlace@0x006743C0, fn:sub_006750F0_OutdoorRoomsCreate@0x006750F0, fn:sub_0067D540_OutRoomCreate@0x0067D540,
  run:2026-10-12-drlg-gen, run:2026-10-15-drlg-outdoor)
- [C] **Every preset goes through one placer**, `sub_006743C0_OutPresetPlace(L, x, y, def, file, borderFlag)`. With
  `file = −1` the file comes from a per-`Def` rotation on the level's counter list (`L+0x1CC`, the list `MazePresetFile` uses).
  The first use of a `Def` in a build draws `RangeB(level seed, Files)`, including when `Files` is 1. Every use, the first
  included, then sets `c = (c + 1) % Files` (signed). That first-use draw is the commonest level-seed draw of the window.
  (fn:sub_00674320_OutPresetFileRotate@0x00674320, run:2026-10-12-drlg-gen)
- [C] **Random placement** (`sub_00674730_OutPresetPlaceRandom`) shuffles the `N = (cw−2)(ch−2)` interior cells with N swaps
  of two `Range(N)` draws each (always 2N draws). It then places the `Def` at the first cell whose footprint fits (in the grid,
  and `cell & 0x1B81 == 0` everywhere), or places nothing. A failure is silent unless the caller tests it.
  `PlaceNear` (next to a road cell) and `PlaceFar` (farthest from a rectangle) are variants (§ 5).
  (fn:sub_00674730_OutPresetPlaceRandom@0x00674730, fn:sub_00674230_OutPresetFits@0x00674230, run:2026-10-12-drlg-gen)
- [C] **Border pass** (Acts I, II, IV). Along the ring, every edge cell gets the act's edge piece (`Wild Border` 4–15,
  `Desert Border` 364–375, `Mesa Border` 799–810) and every turn a corner piece. The mid cell of a seam with an outdoor
  neighbour becomes the opening. Act V lays its own ring (cliff and ravine pieces 881–906 and 957–982). Act III lays
  Kurast rings from its own tables. (fn:sub_00675850_OutBorderBuild@0x00675850, fn:sub_0067DCF0_BarricadeBorderRing@0x0067DCF0,
  run:2026-10-12-drlg-gen)
- [C] **Per act**, on the logged levels (§ 13, § 15; level 39 in run:2026-10-15-cow-arcane; level 134 is `[I]`).
  - Act I: cliffs on the non-seam W/N edges, the river (26/27) with a bridge (28), caves, town transitions, roads (a
    deterministic path search plus draw-jittered vertices), the waypoint, shrines, and a per-level area list.
  § 16 writes out every table and sub-step named here.
  - Act II: one of 8 cliff layouts (one draw), the special area (tomb, lair or sewer, fatal if it fails), the waypoint,
    shrines, and fill lists.
  - Act III: the jungle `Def` arrays from the act-seed layout, the Kurast rings, sewers, temples and fills, the bridge, and
    Travincal.
  - Act IV: the Fortress transition, Mesa and Pits fills, and Chaos Sanctum's fixed 5×5 grid.
  - Act V: the Siege strips (no draw), or the Barricade ring, ravine, gates, caves, border stamps, prisons and table fills.

  (fn:sub_006807F0_OutdoorAct1@0x006807F0, fn:sub_0067F980_OutdoorAct2@0x0067F980, fn:sub_0067F450_OutdoorAct3@0x0067F450,
  fn:sub_0067E890_OutdoorAct4@0x0067E890, fn:sub_0067E600_OutdoorAct5@0x0067E600, run:2026-10-12-drlg-gen,
  run:2026-10-15-drlg-outdoor)
- **Plan 0026 Phase 0 questions** (§ 12):
  - [C] **(a)** Barricade 1/2 take their size from the Act V link pick, 64×160 or 160×64 by one act-seed bit. Level 117's
    `Levels` size is overwritten the same way. (fn:sub_0067D830_LinkPick@0x0067D830,
    fn:sub_0067D980_LinkPick@0x0067D980, fn:sub_0067D8E0_LinkPick@0x0067D8E0, run:2026-10-12-drlg-gen, run:2026-10-15-drlg-outdoor)
  - [C] **(b)** The five `tag_type` 2 records are border stamps. `sub_006752A0_OutBorderSubApply` applies every record of a
    `Type` to the outdoor grid with the level seed. `BordType` sets how many matches a record stamps, and `GridSize` sets the
    outdoor cells per group cell. (fn:sub_0066F990_BorderSubRecord@0x0066F990, tbl:LvlSub.txt:BordType, run:2026-10-12-drlg-gen)
  - [C] **(c)** Records 857–862 and 836 are placed by Act IV's level 108 grid. `[I]` 852–856 are never placed by outdoor code.
    (fn:sub_0067E840_OutA4DiabloGrid@0x0067E840, run:2026-10-12-drlg-gen)
  - [C] **(d)** Indices past `Files` come from the border pass's seam opening (3, or 4 on level 17), from explicit indices
    (rivers, bridge, cliffs, town transitions, clearings), and from the clearing permutation; § 12 tags each route.
    (fn:sub_00675850_OutBorderBuild@0x00675850, run:2026-10-12-drlg-gen)
- [C] **Act III's jungle layout** (`sub_00677880_JungleLayout`) steps the act seed itself, not the link builder's copy. It
  places three 64×192 jungles north of the town, walks one path per jungle on a 32-tile cell grid, and turns the exit masks
  into the `Jungle` records 530–572 and the clearings 575–604. It makes 119 act-seed steps for map seed 12345, the count
  [rng/0002](../rng/0002-seed-tree.md) measured. With `LevelSeamsByTouch(75, 83)` it also gives Act III's `LevelLinks` list,
  which `drlg.py gen` now predicts instead of reading it from the log. (fn:sub_00677880_JungleLayout@0x00677880,
  fn:sub_006789B0_ActLinkAct3@0x006789B0, run:2026-10-11-seed-tree, run:2026-10-12-drlg-gen, run:2026-10-15-drlg-outdoor)

## Leads used

Blind first: every claim above and below was written from the code before any community text was read (Phase 1b, § Phase
1b verdicts). No lead was used to locate code.

## Functions

Existing names are listed where this finding reads them further. Tags: `C` where § 13's replay or § 15's run covers the
function on the logged levels, else `I`; `L` where the arguments were not fully traced.

| Address | Name | Role | Tag |
|---|---|---|---|
| `0x00675360` | `sub_00675360_OutdoorLevelBuild` | grid size, 4 grids, ring, act switch (134 → Act II), `OutdoorRoomsCreate` | C |
| `0x006807F0` | `sub_006807F0_OutdoorAct1` | Act I driver (§ 8) | C |
| `0x0067F980` | `sub_0067F980_OutdoorAct2` | Act II driver (§ 9) | C |
| `0x0067F450` | `sub_0067F450_OutdoorAct3` | Act III driver: seam mark, jungle cells, Kurast level, Travincal (§ 10) | C |
| `0x0067E890` | `sub_0067E890_OutdoorAct4` | Act IV driver (§ 11) | C |
| `0x0067E600` | `sub_0067E600_OutdoorAct5` | Act V driver (§ 12) | C |
| `0x0066B6A0` | `sub_0066B6A0_LevelAdjLess` | adjacency-node order: side, then W ↑y, N ↓x, E ↓y, S ↑x | C |
| `0x0066B720` | `sub_0066B720_LevelAdjInsert` | sorted insert into a level's adjacency list | C |
| `0x0067D050` | `sub_0067D050_VertexRingBuild` | 4-corner ring of the level rect plus seam vertices, level-relative | C |
| `0x0067CE20` | `sub_0067CE20_VertexRingSeams` | insert seam vertices per adjacency node; seam flags | C |
| `0x0067CDD0` | `sub_0067CDD0_VertexAlloc` | zeroed 0x14-byte vertex, type from `DL` | C |
| `0x0067CE00` | `sub_0067CE00_VertexMarkSeam` | vertex flags `|= 1`, `|= 2` for a preset neighbour | C |
| `0x0067D1E0` | `sub_0067D1E0_VertexRingFree` | frees a ring | I |
| `0x0067D280` | `sub_0067D280_VertexDir` | `sign(next − v)` per axis | C |
| `0x00675080` | `sub_00675080_OutVertsToCells` | vertices `/ 8` (toward zero), merge equal neighbours | C |
| `0x00674040` | `sub_00674040_SeamWarpFlag` | warp-slot flag `0x10<<k` of the neighbour across a ring vertex | C |
| `0x00675770` | `sub_00675770_OutSeamMark` | seam segments → grid0 slot flag, cell bit 0 (and 1 for a typed vertex) | C |
| `0x00675850` | `sub_00675850_OutBorderBuild` | edge and corner pieces along the ring, seam openings, then `OutCornerFlood` | C |
| `0x00675670` | `sub_00675670_OutCornerFlood` | from each grid corner, `0x100` up to the border | C |
| `0x006755C0` | `sub_006755C0_BorderEdgeDef` | edge piece `Def` by direction and style | C |
| `0x00675600` | `sub_00675600_BorderCornerDef` | corner piece `Def` by turn and style | C |
| `0x006743C0` | `sub_006743C0_OutPresetPlace` | footprint cells `0x200`, `file<<16`, anchor `Def`; rotation for file −1 | C |
| `0x00674320` | `sub_00674320_OutPresetFileRotate` | per-`Def` counter on `L+0x1CC`; first use `RangeB(Files)` | C |
| `0x00674230` | `sub_00674230_OutPresetFits` | footprint (+pad on sides) in bounds and free (`0x1B81`) | C |
| `0x00674730` | `sub_00674730_OutPresetPlaceRandom` | shuffle interior cells (2N draws), first fit | C |
| `0x00674920` | `sub_00674920_OutPresetPlaceNear` | shuffle, the 8 neighbours of each road cell, else `PlaceRandom` | C |
| `0x006744F0` | `sub_006744F0_OutPresetPlaceFar` | 2 draws (scan offsets), the fitting cell farthest from a rect | C |
| `0x00674B70` | `sub_00674B70_OutWaypointPlace` | level 3 seam rule, else shuffle and first free cell | C |
| `0x00674E40` | `sub_00674E40_OutShrinesPlace` | 1 draw, shuffle, `count` shrines with rotating record | C |
| `0x00674120` | `sub_00674120_OutCellPresetDef` | the anchor `Def` of a cell, or 0 | C |
| `0x00674160` | `sub_00674160_OutCellClear` | def grid 0, cell 0 | C |
| `0x006741A0` | `sub_006741A0_OutCellCover` | def grid 0, cell `0x100` | C |
| `0x006741E0` | `sub_006741E0_OutCellNotOpening` | `!(cell & 0x400)` | C |
| `0x00674200` | `sub_00674200_OutCellFree` | `(cell & 0x1B81) == 0` | C |
| `0x006752A0` | `sub_006752A0_OutBorderSubApply` | `(L, Type, baseDef)`: context, then every LvlSub record of the `Type` | C |
| `0x00670750` | `sub_00670750_BorderSubApplyType` | load each record's DS1, apply it | C |
| `0x0066F990` | `sub_0066F990_BorderSubRecord` | the groups of one record; `BordType` | C |
| `0x0066F690` | `sub_0066F690_BorderSubGroup` | shuffle positions (2N draws), match, `Range(variants)`, stamp | C |
| `0x0066F3B0` | `sub_0066F3B0_BorderSubFits` | match a group's variant 0 against the def and cell grids | C |
| `0x0066F520` | `sub_0066F520_BorderSubStamp` | stamp a variant into the grids | C |
| `0x0066FA10` | `sub_0066FA10_LvlSubPresetUnits` | copy a group's preset units into a room (room-prepare stamp) | I |
| `0x00670630` | `sub_00670630_LvlSubUnloadDs1` | frees a record's DS1 and grids | I |
| `0x006754C0` | `sub_006754C0_OutdoorLevelFree` | frees grids and lists (keep mode, or everything) | I |
| `0x00675DE0` | `sub_00675DE0_RectBesideA` | rect beside a rect; no reference found | I |
| `0x00675EB0` | `sub_00675EB0_RectBesideB` | as above, other alignment; no reference found | I |
| `0x00675F80` | `sub_00675F80_RectBeside8` | 8-way variant; no reference found | I |
| `0x0067C480` | `sub_0067C480_GridValid` | grid and data non-null | C |
| `0x0067C4A0` | `sub_0067C4A0_GridInBounds` | `0 ≤ x < w && 0 ≤ y < h` | C |
| `0x0067C4D0` | `sub_0067C4D0_GridCellPtrA` | cell address (`EAX` grid) | I |
| `0x0067C4F0` | `sub_0067C4F0_GridCellOp` | `(grid, x, y, value, op)` through data:g_GridOps@0x00749BAC | C |
| `0x0067C520` | `sub_0067C520_GridCellOpPt` | the same with a point | I |
| `0x0067C550` | `sub_0067C550_GridCellPtr` | cell address (`ECX` grid) | C |
| `0x0067C6D0` | `sub_0067C6D0_GridEdgeOpBR` | op on the bottom row and the right column | I |
| `0x0067C760` | `sub_0067C760_GridSegmentOp` | op on the cells of an axis segment `v → v.next` | C |
| `0x0067C890` | `sub_0067C890_GridPointsOr` | `or` into the cell of every listed vertex | C |
| `0x0067C8E0` | `sub_0067C8E0_GridLineOp` | line `v → v.next`, n cells wide, clipped to a rect (§ 16.4) | C |
| `0x0067CD90` | `sub_0067CD90_GridFree` | frees a grid's row table | I |
| `0x00680070` | `sub_00680070_A1CliffMark` | Act I: cliff type on non-seam up/right vertex runs (rule: § Plan 0064 (a)) | C |
| `0x00680200` | `sub_00680200_A1RiverEastAndCave` | Act I: east river, cliff cave, corner cave | C |
| `0x006801A0` | `sub_006801A0_A1CliffCaveTry` | cave 25/24 on a cliff piece 16/17 | C |
| `0x006803D0` | `sub_006803D0_A1RiverMidTransCave` | Act I: middle river, town transitions, cave or Den entrance | C |
| `0x0067FC70` | `sub_0067FC70_A1RiverColumnClear` | no cliff bit in columns x, x+1 | C |
| `0x0067FE90` | `sub_0067FE90_A1RiverPlace` | river 26/27 down two columns, then the bridge | C |
| `0x0067FD20` | `sub_0067FD20_A1BridgePlace` | one `Range(ch−2)`, first fitting row, bridge 28 | C |
| `0x0067FB90` | `sub_0067FB90_A1BridgeFind` | first row with bridge `Def` 28 index 1 in a column | C |
| `0x0067FC20` | `sub_0067FC20_A1BridgeFindMid` | `BridgeFind` at `cw/2 − 1` | C |
| `0x006804E0` | `sub_006804E0_A1PlaceOneOrTwo` | 1 draw: two `PlaceNear` or one, optional Cottages 3 | C |
| `0x00680580` | `sub_00680580_A1Areas` | Act I per-level area list | C |
| `0x00681420` | `sub_00681420_A1Paths` | Act I roads: endpoints, hub, search, mark, jitter | C |
| `0x00680D70` | `sub_00680D70_A1PathEndpoints` | road endpoints (town, monastery, openings, caves, bridge) | C |
| `0x00681000` | `sub_00681000_A1PathHub` | per-endpoint hub: the bridge, or a free cell near the centroid | C |
| `0x00680CC0` | `sub_00680CC0_A1PathSnap` | snap a point to its cell edge by direction | C |
| `0x006817D0` | `sub_006817D0_A1PathSearch` | deterministic iterative-deepening path search | C |
| `0x00681630` | `sub_00681630_A1PathSearchStep` | depth-bounded expansion | C |
| `0x006815C0` | `sub_006815C0_A1PathCellOpen` | cell inside the grid, not a preset, not on the branch | C |
| `0x00681560` | `sub_00681560_A1PathBacktrack` | next branch or backtrack | C |
| `0x00681240` | `sub_00681240_A1PathJitter` | 1 + 2 per interior vertex draws; cells → points | C |
| `0x00678B80` | `sub_00678B80_DirOctantIndex` | `(dx, dy)` → index | C |
| `0x00678CF0` | `sub_00678CF0_DirFromDelta` | direction 0..7 from a delta | C |
| `0x00680C80` | `sub_00680C80_OutRoomRoadGrid` | room prepare: rasterise the roads, road tile codes (§ 16.4) | C |
| `0x00680A70` | `sub_00680A70_RoadRasterize` | `GridLineOp` per road segment | C |
| `0x00680B10` | `sub_00680B10_RoadCodes` | 3×3 neighbour mask → road tile code | C |
| `0x006809C0` | `sub_006809C0_Road3x3Load` | helper of `RoadCodes` | C |
| `0x0067F470` | `sub_0067F470_OutA2PlaceList` | `Range(n)` start, n `PlaceRandom` (or one per file) | C |
| `0x0067F560` | `sub_0067F560_OutA2TownTransition` | level 41: 362 or 363 by Lut Gholein's side | C |
| `0x0067F5C0` | `sub_0067F5C0_OutA2Cliff` | 1 draw `& 7`, one of 8 five-piece cliff layouts | C |
| `0x0067F630` | `sub_0067F630_OutA2BorderSubs` | border stamps of `Type` 2, 1, 3 from 364 | C |
| `0x0067F670` | `sub_0067F670_OutA2SpecialArea` | tomb / lair / sewer by level; fatal if it fails | C |
| `0x0067F6F0` | `sub_0067F6F0_OutA2FillsDesert1` | level 41 fills | C |
| `0x0067F740` | `sub_0067F740_OutA2FillsDesert2` | level 42 fills | C |
| `0x0067F7A0` | `sub_0067F7A0_OutA2OasisPair` | oasis pair list; no caller found | I |
| `0x0067F7D0` | `sub_0067F7D0_OutA2FillsDesert3` | level 43 fills | C |
| `0x0067F830` | `sub_0067F830_OutA2RuinsDesert4` | level 44 ruins | C |
| `0x0067F870` | `sub_0067F870_OutA2FillsDesert4` | level 44 fills | C |
| `0x0067F8D0` | `sub_0067F8D0_OutA2KingTombCliff` | level 46: fixed King Tomb cliff and warp 394 | C |
| `0x0067F920` | `sub_0067F920_OutA2FillsValley` | levels 46 and 134 fills | C |
| `0x00677880` | `sub_00677880_JungleLayout` | Act III link: jungles 76–78 on the act seed, their `Def` arrays | C |
| `0x006777D0` | `sub_006777D0_JungleRectRel` | a jungle's rect beside its parent, direction 0–4 | C |
| `0x00678910` | `sub_00678910_KurastStack` | rects of 79–83, stacked north of 78 (no draw) | C |
| `0x0061E470` | `sub_0061E470_LevelDefGet` | `leveldefs` row by id, 0 if out of range | C |
| `0x0067E910` | `sub_0067E910_OutJungleCells` | levels 76–78: jungle `Def`s, clearing files, Head and Tail | C |
| `0x0067F190` | `sub_0067F190_OutKurastLevel` | levels 79–82: ring, sewers, temples, waypoint, fills; 82 bridge | C |
| `0x0067EAD0` | `sub_0067EAD0_OutKurastRingSlums` | level 79 ring (605–614) | C |
| `0x0067EC30` | `sub_0067EC30_OutKurastRingBurbs` | level 80 ring (619–628) | C |
| `0x0067ED70` | `sub_0067ED70_OutKurastRingMetro` | level 81 ring (636–645) | C |
| `0x0067EED0` | `sub_0067EED0_OutFillRandom` | shuffle all cells, one `Def` draw per cell, place if it fits | C |
| `0x0067F3B0` | `sub_0067F3B0_OutTravincal` | level 83: six fixed blocks | C |
| `0x0067E660` | `sub_0067E660_OutA4FortressTransition` | 798 at (0,1) / (0,4) by the outdoor flags | C |
| `0x0067E6A0` | `sub_0067E6A0_OutA4MesaFills` | Mesa Warp, Mesa and Pits fills, Izual | C |
| `0x0067E840` | `sub_0067E840_OutA4DiabloGrid` | level 108: 5×5 fixed grid of 24×24 blocks | C |
| `0x0067E560` | `sub_0067E560_SiegeStrips` | level 110: 15 strips, index 0 | C |
| `0x0067DCE0` | `sub_0067DCE0_BarricadeBorderStyle` | `4 + (L.id == 117)`: dirt or snow | C |
| `0x0067DCF0` | `sub_0067DCF0_BarricadeBorderRing` | Act V ring: 2×2-cell edge and corner pieces, gate marks | C |
| `0x0067DEF0` | `sub_0067DEF0_BarricadeRavine` | east column and bottom row become ravine pieces | C |
| `0x0067DB50` | `sub_0067DB50_BarricadeGates` | first opening per edge → gate 907–910 | C |
| `0x0067DB00` | `sub_0067DB00_GateIfOpen` | single-cell gate test; no caller found | I |
| `0x0067DA70` | `sub_0067DA70_BarricadeCaveEntries` | cave entrances of 112 and 117, index 0 | C |
| `0x0067E4B0` | `sub_0067E4B0_BarricadeToSiege` | level 111: 880 and 896 | C |
| `0x0067E0E0` | `sub_0067E0E0_BarricadeLvlSub` | border stamps of `Type` 12 with Act V callbacks | C |
| `0x0067E000` | `sub_0067E000_BarricadeSubDefMap` | DS1 cell (main 48/49, sub) → `Def` | C |
| `0x0067E080` | `sub_0067E080_BarricadeSubMatch` | `Type` 12 match callback | C |
| `0x0067E240` | `sub_0067E240_BarricadePrisons` | level 111: three prisons over Barricade pieces | C |
| `0x0067E160` | `sub_0067E160_BarricadeTablePlace` | table of portals, waypoints, ruins, fills | C |

Data: `g_OutSideProbe` `0x006F05D8`, `g_OutNbrDy`/`g_OutNbrDx` `0x006F060C`/`0x006F0614`, `g_OutShrineFlag` `0x006F061C`,
`g_BorderDefs` `0x006F0620`, `g_BorderDefsA5` `0x006F06F0`, `g_BorderDirIdx` `0x006F0FD0`, `g_BorderCornerIdx` `0x006F1088`,
`g_A2SeamPairDefs` `0x006F112C` (all exercised by the replay, so `C` in `re/symbols.csv`). Act tables are cited where they are read;
§ 16 gives every table's contents and names them (`g_LinkOutdoorFlags`, `g_A1RiverIdx`, `g_A1HubDx/Dy`, `g_A1SearchTurns`,
`g_A1SearchDx/Dy`, `g_DirOctant`, `g_A1JitterDx/Dy`, `g_RoadCodes`, `g_A2CliffLayouts`, `g_A2KingTombCliff`, `g_JungleSideDefs`,
`g_JungleClearingDefs`, `g_JungleClearingOff`, `g_JungleClearingPerm`, `g_A4MesaBase`, `g_A4PitsBase`, `g_A4DiabloGrid`,
`g_A5RavineStep`, `g_A5CaveEntries`, `g_A5SubDefMap`, `g_A5PlaceTable`).

## Walkthrough

Notation: `L` the level, `O = L+0x14` its 0x268-byte outdoor record, `cw`/`ch` = `O+0x5C`/`O+0x60`. `step()` is one LCG
step of the level seed `L+0x1C4`. `Range(n)` is `RNG_Range` semantics: `n < 1` gives 0 with no draw, a power of two masks
`lo & (n−1)`, otherwise unsigned `lo % n`. `RangeB` is the same. `x` is the column and is always passed in `EDX`, and `y`
is the row, on the stack. `Place(x, y, def, file)` is `OutPresetPlace` with `borderFlag` 0 unless stated.

### 1. The window

```c
// fn:sub_00675360_OutdoorLevelBuild@0x00675360 (ECX = L; pool = act+0x478)
O.+0x54, O.+0x58 = 0; cw = L.w / 8; ch = L.h / 8                      // signed, toward zero
GridAlloc(O+0x04); GridAlloc(O+0x18); GridAlloc(O+0x2C); GridAlloc(O+0x40)   // cw × ch, zeroed
VertexRingBuild(pool, &O+0x64, &L.rect, type 0, O+0x264)              // § 3
OutVertsToCells(&O+0x64)
switch (L.id == 134 ? 1 : DRLG_ActFromLevelId(L.id)) { 0..4: OutdoorActN(L) }
OutdoorRoomsCreate(L)                                                 // drlg/0003
```

- [C] The level seed into the act generator is the re-seeded one (drlg/0003), and nothing before the switch draws:
  Act III's and level 108's replays start from the `OD0` seed and end on the `OD1` seed (§ 13).
  (fn:sub_00675360_OutdoorLevelBuild@0x00675360, run:2026-10-12-drlg-gen)
- [I] Every generator writes the grids in place: the def grid `O+0x04`, grid0 `O+0x18`, the cell grid `O+0x2C`. grid3
  `O+0x40` is not touched by any generator; `OutdoorRoomsCreate` passes it on. (fn:sub_006750F0_OutdoorRoomsCreate@0x006750F0)

```mermaid
flowchart TD
  b["OutdoorLevelBuild: cw x ch cells, 4 grids"] --> ring["vertex ring of the level rect + seams (no draw)"]
  ring --> sw{"act index (134: Act II)"}
  sw -->|0| a1["Act I: cliff mark, seams, border, stamps 0-3, rivers, caves, roads, waypoint, shrines, areas"]
  sw -->|1| a2["Act II: seams, border, cliff or town transition, stamps, special area, waypoint, shrines, fills"]
  sw -->|2| a3["Act III: seams, jungle cells / Kurast ring and fills / Travincal"]
  sw -->|3| a4["Act IV: seams, border, fortress transition, stamps, Mesa fills / level 108 grid"]
  sw -->|4| a5["Act V: Siege strips / Barricade ring, ravine, gates, caves, stamps, prisons, table"]
  a1 & a2 & a3 & a4 & a5 --> rc["OutdoorRoomsCreate: per cell an out room or an embedded preset"]
```

### 2. The outdoor record and the cell bits

| Offset | Content |
|---|---|
| `+0x00` | flags: inputs from the link builder (`0x4`–`0x400` Act I, § 8; `0x400000`/`0x800000` Act IV, § 11), `0x20`/`0x40` set by Act I |
| `+0x04` | def grid: the preset `Def` at its anchor cell, 0 elsewhere |
| `+0x18` | grid0: the out room's `+0x28` flags, the embedded preset's `flags` |
| `+0x2C` | cell grid |
| `+0x40` | grid3 (not written by the generators) |
| `+0x54` | a grid header used only for its size: `+0x5C` cw, `+0x60` ch |
| `+0x64` | the vertex ring (§ 3) |
| `+0x68..+0x7C` | six vertex lists: Act I's roads |
| `+0x80`, `+0xF8`, `+0x170`, `+0x1E8`, `+0x260` | Act I road endpoint arrays (0x14-byte entries) and their count |
| `+0x264` | the border-adjacency list (`LevelBorderAdj`, `LevelSeamsByTouch`) |

Cell grid bits:

| Bits | Meaning | Set by | Read by |
|---|---|---|---|
| `0x1` | border or seam cell | `OutSeamMark`, `OutBorderBuild`, `OutPresetPlace` with `borderFlag` for `Def` 4–15 and 364–375, Act V ring | `OutCornerFlood`, the occupied mask |
| `0x2` | typed (cliff) seam or border | `OutSeamMark`, `OutBorderBuild` | Act I river test |
| `0x80` | road | Act I roads (`GridPointsOr`) | `PlaceNear`, the occupied mask |
| `0x100` | covered: no room | `OutCellCover`, `OutCornerFlood` | `OutdoorRoomsCreate`, the occupied mask |
| `0x200` | preset footprint | `OutPresetPlace` | `OutdoorRoomsCreate`, the occupied mask |
| `0x400` | seam opening | `OutBorderBuild` (acts 0, 3, 4), Act V ring | `OutCellNotOpening`, Act V gates, `OutWaypointPlace` (level 3) |
| `0x800` | waypoint | `OutWaypointPlace` | the occupied mask |
| `0x1000` | shrine | `OutShrinesPlace` | the occupied mask |
| `0xF0000` | preset file index (bits 16–19) | `OutPresetPlace`, the seam opening | `OutdoorRoomsCreate` → `PresetSetFile` |

- [C] The occupied mask is `0x1B81` (bits 0, 7, 8, 9, 11, 12): a placement fits only on cells with none of them.
  (fn:sub_00674230_OutPresetFits@0x00674230, fn:sub_00674200_OutCellFree@0x00674200, run:2026-10-12-drlg-gen)
- [I] grid0 bits: `0x10<<k` warp slot *k* (`OutSeamMark`), `0x1000<<r` shrine record *r* (`OutShrinesPlace`),
  `0x10000`/`0x20000` waypoint record 0/1 (`OutWaypointPlace`). These are the room bits that drlg/0002's grid prepare
  turns into the `SubShrine` and `SubWaypoint` passes. (fn:sub_00675770_OutSeamMark@0x00675770,
  fn:sub_0067D2D0_OutRoomGridPrepare@0x0067D2D0)
- [I] **Warp slots 20–25.** No outdoor generator writes cell bits 20–25: the warp slot of an outdoor seam room is the grid0 flag
  `0x10<<k`, and a warp inside an embedded preset comes from its DS1 cells ([drlg/0007](0007-warps.md)).
  (fn:sub_00675770_OutSeamMark@0x00675770, fn:DRLG_PresetMapScan@0x00667970)

### 3. The level outline

```c
// fn:sub_00677680_LevelBorderAdj@0x00677680 → fn:sub_0066B790_LevelAdjAdd@0x0066B790 (per Vis slot with Vis ≠ 0 and Warp −1, § Plan 0064 (d))
node = { +0 nbr, +4 side = RectAdjDir(L.rect, nbr.rect) /*0 W, 1 N, 2 E, 3 S*/, +8 isPreset (nbr DrlgType 2),
         +0xC 0, +0x10 &nbr.rect, +0x14 next }
LevelAdjInsert(node, &O.+0x264)       // order: side ascending; W by y ascending, N by x descending, E by y descending, S by x ascending

// fn:sub_0067D050_VertexRingBuild@0x0067D050 (rect = L.rect, list = O+0x264)
rect.w--, rect.h--; each nbr.rect w--, h--                 // inclusive coordinates while building, restored after
ring = v0 (x, y+h) → v1 (x, y) → v2 (x+w, y) → v3 (x+w, y+h) → v0   // W side going up, then N, E, S
VertexRingSeams(ring, rect, list)
every vertex −= (L.x, L.y)
// then OutVertsToCells: v /= 8 (signed); a vertex v equal to its successor n keeps v, with v.flags |= n.flags and v.type = n.type (§ Plan 0073 Phase 2 (f))
```

```c
// fn:sub_0067CE20_VertexRingSeams@0x0067CE20, per adjacency node n in list order (r = n.rect):
side 0: start v0, edge y from v0.y to v1.y, c = −1, a = r.y + r.h, b = r.y
side 1: start v1, x from v1.x to v2.x,     c = +1, a = r.x,       b = r.x + r.w
side 2: start v2, y from v2.y to v3.y,     c = +1, a = r.y,       b = r.y + r.h
side 3: start v3, x from v3.x to v0.x,     c = −1, a = r.x + r.w, b = r.x
p = start
if (a·c ≤ s·c) { if (s·c > b·c) continue }          // the neighbour ends before the edge starts
else { if (a·c > e·c) continue; p = insert after p at a }
p.flags |= 1; if (n.isPreset) p.flags |= 2          // the segment from p is a seam
if (b·c < e·c) insert after p at b                  // the seam ends inside the edge
```

- [C] A vertex's flag bit 0 means the segment to the next vertex borders a walkable neighbour (a non-zero `Vis` slot with `Warp` −1).
  Bit 1 means that neighbour is a preset level (a town). `type` (byte `+8`) is 0 from this builder; Act I's cliff mark
  sets 1. (fn:sub_0067CE20_VertexRingSeams@0x0067CE20, fn:sub_00680070_A1CliffMark@0x00680070, run:2026-10-12-drlg-gen)

### 4. The common passes

```c
// fn:sub_00675770_OutSeamMark@0x00675770: for each ring vertex v with v.flags & 1
SegmentOp(grid0, v, SeamWarpFlag(L, v), or, withEnd)   // the slot flag of the neighbour, on every cell v..v.next
SegmentOp(cell,  v, v.type ? 3 : 1,      or, withEnd)
// SeamWarpFlag: side of v, a probe point 4 tiles outside the grid (g_OutSideProbe), the adjacency node of that side whose
// rect contains it, then 0x10 << (first k with Vis[k] == nbr.id) (node +0xC non-zero → 0; no writer of +0xC was found)
```

```c
// fn:sub_00675850_OutBorderBuild@0x00675850. act = DRLG_ActFromLevelId(L.id)
style(t) = { LevelType 2: t ? 0 : 1;  16: 2;  27: 3;  31: 4 + (L.id == 117);  else −1 }
for v in ring from the head, once each; n = v.next:
  d = dir(v → n); cv = v.type ? 3 : 1; e = edgeDef(d, style(v.type))
  if !(v.flags & 2): for each cell c from v + d to n inclusive: Place(c, e, −1); cell(c) |= cv
  if (v.flags & 1) && !(v.flags & 2):                                  // seam with an outdoor level
    m = min(v, n) + (len·|d|) / 2                                       // signed /2, the mid cell
    act 0 or 4: cell(m) = (cell(m) & ~0xF0000) | (L.id == 17 ? 0x40400 : 0x30400)
    act 3:      cell(m) = (cell(m) & ~0xF0000) | 0x30400
    act 1:      Place(m, pair[k].a, −1); Place(m + |d|, pair[k].b, −1)   // k = dx + 2dy + 2, g_A2SeamPairDefs
    act 2:      nothing
  t = v.type or n.type; if t: cv |= 2
  k = g_BorderCornerIdx[...turn of v → n → n.next, wider when a side is a preset seam...]
  if k ≠ −1 and (c = cornerDef(k, style(t))) ≠ 0: Place(n, c, −1); cell(n) |= cv
OutCornerFlood(L)                                                       // 0x100 from each corner up to a bit-0 cell
```

- [C] Its only level-seed draws are the rotation's first uses: one `RangeB(Files)` per distinct border `Def`, in first-use
  order along the ring from v0 (the bottom-left corner, going up the W side). Callers: Act I, Act II, and Act IV except
  level 108. Act V lays its own ring with `BorderEdgeDef`/`BorderCornerDef` (§ 12). (fn:sub_00675850_OutBorderBuild@0x00675850,
  run:2026-10-12-drlg-gen)
- [C] `g_BorderDefs` rows 1–12 hold the edge and corner pieces for the styles cliff, wild, desert and mesa (row 1 `0, 4, 364,
  799` … row 12 `0, 15, 375, 810`). Style 0 (cliff) has `Def` 0 on rows 1, 4, 8, 9, 11 and 12: the left and down edges
  have no cliff piece. `g_BorderDefsA5` row *r* holds `881+r, 957+r` (the snow column on level 117).
  (data:g_BorderDefs@0x006F0620, data:g_BorderDefsA5@0x006F06F0, run:2026-10-12-drlg-gen, run:2026-10-15-drlg-outdoor)
- [C] **The corner index.** `idx = (v.flags&2 ? e(dx) : e(2dx)) + 9·(n.flags&2 ? e(dx2)+dy2 : e(2dx2)+2dy2) + (v.flags&2 ? dy : 2dy)`
  with `e(z) = z ± 2` away from 0 and `e(0) = 0`, read from the 9×9 table `0x006F1088` (rows −4..4). A corner `Def` of 19
  becomes `19 + (n.type ≠ 1)` when `v.type` is 1, and 21 otherwise. (fn:sub_00675850_OutBorderBuild@0x00675850, run:2026-10-12-drlg-gen)

### 5. Placement

```c
// fn:sub_006743C0_OutPresetPlace@0x006743C0 (ECX L, EDX x, y, def, file, borderFlag)
w, h = LvlPrest[def].SizeX / 8, SizeY / 8                 // signed
if (file == −1) file = OutPresetFileRotate(def)            // before the cells are written
for yy in y..y+h−1: for xx in x..x+w−1:                    // rows outer
  cell = (cell & ~0xF0000) | file << 16 | 0x200
  if borderFlag && (4 ≤ def ≤ 15 || 364 ≤ def ≤ 375): cell |= 1
  defgrid = 0
defgrid(x, y) = def                                        // the anchor

// fn:sub_00674320_OutPresetFileRotate@0x00674320 (EAX def, EBX L): no Def-range test, every Def rotates
node = find(L.+0x1CC, def) or prepend { def, Files, c = RangeB(&L.seed, Files) }
node.c = (node.c + 1) % node.Files                         // signed idiv; Files 0 would divide by zero
```

```c
shuffle(N, W'): list[i] = (i % W', i / W') for i < N; N times: a = Range(N); b = Range(N); swap(list[a], list[b])

// fn:sub_00674730_OutPresetPlaceRandom@0x00674730 (ECX L, EDX def, file, pad, sides)
N = (cw−2)(ch−2); N == 0 → 0 (no draw); shuffle(N, cw−2)
first (x+1, y+1) with Fits(def, pad, sides) → Place(def, file), return 1; else 0

// fn:sub_00674920_OutPresetPlaceNear@0x00674920 (ECX L, EDX def, file)
N == 0 → 0; shuffle(N, cw−2)
for each (x+1, y+1) with cell & 0x80: for k in 0..7 (g_OutNbrDx/Dy: W, N, S, E, NW, SE, NE, SW):
  Fits(def, 0, 0xF) → Place(def, file), 1
return PlaceRandom(def, file, 0, 0xF)                      // a second shuffle

// fn:sub_006744F0_OutPresetPlaceFar@0x006744F0 (ECX L, EDX rect, def, file, pad, sides)
ox = Range(cw−2); oy = Range(ch−2)
for r in 0..ch−2: y = (r + oy) % (ch−2) + 1; for c in 0..cw−2: x = (c + ox) % (cw−2) + 1     // inclusive bounds
  if Fits: a = |8x + L.x + 4 − (rect.x + rect.w/2)|; b = |8y + L.y + 4 − (rect.y + rect.h/2)|
           d = (a > b ? b + 2a : a + 2b) / 2; keep the first strict maximum
found → Place(def, file), 1

// fn:sub_00674230_OutPresetFits@0x00674230: footprint (def 0: 1×1), grown by pad on the sides in `sides` (1 N, 2 E, 4 S, 8 W),
// every cell in bounds and (cell & 0x1B81) == 0
```

- [C] `PlaceRandom` draws `2N` even when nothing fits, then one rotation draw if a `Def` placed with file −1 is new. Act III's
  temples, waypoint and Kurast fills and level 108 run through these paths in the replay. (fn:sub_00674730_OutPresetPlaceRandom@0x00674730,
  run:2026-10-12-drlg-gen)
- [I] `PlaceFar` visits row `oy` and column `ox` twice (inclusive bounds), which only matters for ties, and the first strict
  maximum wins. (fn:sub_006744F0_OutPresetPlaceFar@0x006744F0)

### 6. Waypoint and shrines

```c
// fn:sub_00674B70_OutWaypointPlace@0x00674B70
if L.id == 3:                                              // Cold Plains: next to the Blood Moor opening, no draw
  f = 0x10 << (first k with Vis[k] == 2)
  first (x, y) rows outer with (grid0 & f) && (cell & 0x400): clamp into 1..cw−2 × 1..ch−2;
      grid0 |= 0x20000; cell |= 0x800; return              // waypoint record 1
N == 0 → return; shuffle(N, cw−2)
first free (x+1, y+1): grid0 |= 0x10000; cell |= 0x800     // waypoint record 0

// fn:sub_00674E40_OutShrinesPlace@0x00674E40 (EDX count, 5 at every call site)
r = step() & 3                                             // always, before the shuffle
N == 0 → return; shuffle(N, cw−2)
each free (x+1, y+1) while count: grid0 |= 0x1000 << r; cell |= 0x1000; r = (r+1) & 3; count--
```

- [I] Neither pass places a preset: they mark cells, and the out room created there runs the `SubWaypoint`/`SubShrine`
  `LvlSub` pass of drlg/0002 with the marked record. (fn:sub_00674B70_OutWaypointPlace@0x00674B70,
  fn:sub_00674E40_OutShrinesPlace@0x00674E40)

### 7. The border stamps (`LvlSub` `tag_type` 2)

```c
// fn:sub_006752A0_OutBorderSubApply@0x006752A0 (ECX L, EDX Type, baseDef). Context C:
C = { L, &O+0x54, &O+0x04, &O+0x2C, baseDef, wildcard −1, Type, OutCellNotOpening, OutPresetFits, extraFit 0, defMap 0,
      OutCellClear, OutCellCover, OutPresetPlace }
for rec = LVLSUB_GetRecordByType(Type); rec.Type == Type; rec++: LvlSubLoadDs1(rec); BorderSubRecord(rec, C)   // 0x00670750

// fn:sub_0066F990_BorderSubRecord@0x0066F990
if groups == 0 return; if C.wildcard == −1: C.wildcard = 62
s = rec.BordType == 0 ? RangeB(&L.seed, groups) : 0
for i in 0..groups−1: ok = BorderSubGroup(C, rec, G[(s + i) % groups]); if ok && rec.BordType == 0: return

// fn:sub_0066F690_BorderSubGroup@0x0066F690
GS = rec.GridSize; off = (Type == 1 && (O.flags & 0xC)) ? −1 : 1
nx = cw − g.w·GS + off; ny = ch − g.h·GS + 1; N = nx·ny; N == 0 → 0
skip22 = Type == 1 && 2 ≤ L.id ≤ 7 && nx < 6 && ny < 6
shuffle(N, nx)                                             // 2N draws
for (px, py) in list: if skip22 && (px, py) == (2, 2): continue
  if BorderSubFits(px, py, g, rec):
    v = Range(g.variants)                                  // g+0x14
    BorderSubStamp(px, py, C, g, rec, srcX = (g.w + 1)(v + 1))
    if rec.BordType ≤ 1: return 1                          // BordType 2: keep stamping
return 0
```

- [C] A group is a rewrite rule. Positions snap down to multiples of `GS`, and group cell `(gx, gy)` covers outdoor cell
  `(px + GS·gx, py + GS·gy)`. The match reads the group's variant 0: a wall cell with bit 0 names a border piece
  `baseDef + ((W >> 8) & 0xFF) − 1` (63 means any), which must be the cell's `Def` and must not be a seam opening; a floor
  cell with `F & 2` must be free. The stamp writes variant `v + 1`: wall pieces are placed with file 0 and `borderFlag` 1,
  floor cells with `F & 2` are cleared to open cells, and the others are covered (`0x100`). (fn:sub_0066F3B0_BorderSubFits@0x0066F3B0,
  fn:sub_0066F520_BorderSubStamp@0x0066F520, run:2026-10-12-drlg-gen)
- [C] Call sites, in order: Act I levels 2–7 `Type` 0, then the east river and caves, `Type` 1, 2, the middle river and caves,
  `Type` 3 (base 4); level 39 `Type` 0–3 (base 4); Act II `Type` 2, 1, 3 (base 364); Act IV 104–106 `Type` 1, 2, 3 (base 799);
  Act V `Type` 12 with its own context (§ 12). (fn:sub_006807F0_OutdoorAct1@0x006807F0, fn:sub_0067F630_OutA2BorderSubs@0x0067F630,
  fn:sub_0067E890_OutdoorAct4@0x0067E890, fn:sub_0067E0E0_BarricadeLvlSub@0x0067E0E0, run:2026-10-12-drlg-gen; level 39 in run:2026-10-15-cow-arcane)

### 8. Act I (levels 2–7, 17, 39)

```c
// fn:sub_006807F0_OutdoorAct1@0x006807F0 (ECX L)
if L.id ∉ {2, 3, 17}: A1CliffMark(L)                       // no draw; vertex type 1 on non-seam up/right runs; O.flags |= 0x20 (rule: § Plan 0064 (a))
OutSeamMark(L); OutBorderBuild(L)
if 2 ≤ id ≤ 7:
  OutBorderSubApply(L, 0, 4); A1RiverEastAndCave(L)
  OutBorderSubApply(L, 1, 4); OutBorderSubApply(L, 2, 4); A1RiverMidTransCave(L)
  OutBorderSubApply(L, 3, 4); A1Paths(L)
if id == 39: OutBorderSubApply(L, 0..3, 4)
if 3 ≤ id ≤ 6: OutWaypointPlace(L)
if 2 ≤ id ≤ 7: OutShrinesPlace(L, 5)
A1Areas(L)
```

- [C] **Inputs.** `O.flags` bits `0x4`, `0x8`, `0x10`, `0x80`, `0x100`, `0x200`, `0x400` are set at act creation by
  `sub_00677180_LinkOutdoorFlags` from table `0x006F1258`, matched against the link builder's sides (act-seed copy). They
  select the river columns (`0xC` east, `0x10` middle), the bridge (`0x14`), the corner cave, and level 2's town
  transitions. Blood Moor's grid is 7×12 or 12×7: its link pick sets 56×96 or 96×56, not `Levels`' 80×80.
  (fn:sub_00677180_LinkOutdoorFlags@0x00677180, fn:sub_00676650_LinkPick@0x00676650, run:2026-10-12-drlg-gen)

```c
// fn:sub_00680200_A1RiverEastAndCave@0x00680200 (not level 39)
if (O.flags & 0xC) && RiverColumnClear(cw−2): RiverPlace(cw−2)
if (O.flags & 0x20) && !(O.flags & 0x40):                  // a cave in a cliff piece
  r = step(); scan rows outer if !(r & 1), else columns outer (bounds cw/ch swapped, equal on square levels)
  first cell with def 16 → Place(25 Cave Left, −1), def 17 → Place(24 Cave Right, −1); O.flags |= 0x40; none → fatal
if (O.flags & 0x1C) && !(O.flags & 0x40):                  // a corner cave
  r = step() & 3; x = r & 1 ? 3 : cw − (O.flags & 0x10 ? 4 : 5); y = r >> 1 ? 3 : ch − 4
  Place(x, y, 51 + (L.id == 2), −1); O.flags |= 0x40       // no fit test; Den of Evil entrance on Blood Moor

// fn:sub_0067FE90_A1RiverPlace@0x0067FE90 (x): no draw except the bridge
for y in 0..ch−1, for (col, def, T) in ((x, 26, upper), (x+1, 27, lower)):
  p = defgrid(col, y); c = cell(col, y)
  idx = p == 0 ? (c & 0x100 ? 0 : 3) : (p == 7 && (c & 0xF0000) == 0x30000) ? 3 : T[p]   // table 0x006F2680 by border Def
  Place(col, y, def, idx)                                  // replaces the border piece in that cell
if (O.flags & 0x14): BridgePlace(x)
// fn:sub_0067FD20_A1BridgePlace@0x0067FD20: s = Range(ch−2); first y = (k + s) % (ch−2) + 1 with free cells beside it
// and file index 3 in both river cells: Place(x, y, 28, 1); Place(x+1, y, 28, 2 + ((O.flags & 4) ≠ 0))

// fn:sub_006803D0_A1RiverMidTransCave@0x006803D0 (not level 39)
if (O.flags & 0x10) && RiverColumnClear(cw/2 − 1): RiverPlace(cw/2 − 1)
O.flags 0x80: Place(0, 0, 3, 1); 0x100: Place(cw−7, 0, 3, 2); 0x200: Place(0, 1, 2, 1); 0x400: Place(0, ch−6, 2, 1)   // town transitions
if !(O.flags & 0x40):
  id == 2: ok = PlaceFar(rect of level 1, 52 DOE Entrance, −1, pad 1, sides 0xF)
  else:    ok = PlaceRandom(51 Cave Entrance, −1, pad 1, sides 0xF)
  !ok → fatal; O.flags |= 0x40
```

- [C] **Roads** (`A1Paths`). Endpoints: the town (level 1) and Monastery Gate (26) seams, the seam openings (`Def` 4–7 at
  index 3), the cliff caves (24, 25), the east bridge, and the caves (51, 52). Each endpoint's hub is the middle bridge, or
  the first free cell spiralling out of the endpoints' centroid. A deterministic iterative-deepening search (cost 2 straight,
  3 per turn, preset cells blocked) links endpoint and hub with no draw. A found path marks its cells `0x80`, then the jitter
  draws `r = step() & 3` and two bits per interior vertex (`1 + 2·(vertices − 2)` draws). Every move costs 2 (the code's
  `3` for a turn cannot occur with 4-neighbour moves; corrected 2026-10-15, § 16.3). The polylines go to `O+0x68`; the
  room prepare later draws road tiles from them (`OutRoomRoadGrid`, outside the level-seed window).
  (fn:sub_00681420_A1Paths@0x00681420, fn:sub_006817D0_A1PathSearch@0x006817D0, fn:sub_00681240_A1PathJitter@0x00681240,
  fn:sub_00680C80_OutRoomRoadGrid@0x00680C80, run:2026-10-12-drlg-gen; the road tiles: § 16.4, run:2026-10-15-drlg-outdoor)
- [C] **Areas** (levels 2–7 and 17; 39 in run:2026-10-15-cow-arcane; fn:sub_00680580_A1Areas@0x00680580; the `Def` is in `EDX`; `Near` = `PlaceNear(d, −1)`, `Rand` = `PlaceRandom(d, −1, 0, 0xF)`,
  `OneOrTwo(d, s)` = `r = step(); if r & 3 == 0: Near(d); Near(d) else: Near(d); if s: if step() & 1: Near(49)`: the `s`
  step and `Near(49)` are in the else branch only; branch structure corrected 2026-11-10, § Plan 0064 (c)):

  | Level | Sequence |
  |---|---|
  | 2 Blood Moor | `Near(46)`, `OneOrTwo(47, 0)`, `Rand(29)`, `Rand(30)` |
  | 3 Cold Plains | `OneOrTwo(48, 1)`, `Rand(44)`, `Rand(29)`, `Rand(30)` |
  | 4 Stony Field | `Near(160)`, `Near(45)`, `Rand(162)`, `OneOrTwo(47, 1)`, `OneOrTwo(42, 0)`, `Rand(31)` |
  | 5 Dark Wood | `Rand(161)`, `Rand(41)`, `Rand(40)`, `OneOrTwo(48, 1)`, `OneOrTwo(43, 0)`, `Rand(29)`, `Rand(30)` |
  | 6 Black Marsh | `Rand(163)`, `Rand(38)`, `Rand(39)`, `OneOrTwo(47, 1)`, `OneOrTwo(42, 0)`, `Rand(29)`, `Rand(30)` |
  | 7 Tamoe Highland | `OneOrTwo(48, 1)`, `OneOrTwo(43, 0)`, `Rand(31)` |
  | 17 Graveyard | `Place(1, 1, 108, −1)`: no fit test, one rotation draw |
  | 39 Moo Moo Farm | `Rand(50)`, `Rand(46)`, `Rand(31)`, `Rand(38)`, `Rand(39)`, `Rand(29)`, `Rand(30)` |

  (fn:sub_00680580_A1Areas@0x00680580, fn:sub_006804E0_A1PlaceOneOrTwo@0x006804E0)

### 9. Act II (levels 41–46, 134)

```c
// fn:sub_0067F980_OutdoorAct2@0x0067F980: OutSeamMark; OutBorderBuild; then by level
41: TownTransition (362 at (cw−1, 0), or 363 at (0, ch−1) when Lut Gholein is on side 3); BorderSubs(2, 1, 3; 364);
    SpecialArea(388); Shrines(5); PlaceList({395, 411, 401, 402, 399, 398, 403}, 7, 0)
42, 43, 44: Cliff; BorderSubs; SpecialArea(42 → 388, 43 → 390, 44 → 412)
    42: Waypoint; Shrines(5); Fills2      43: PlaceList({396, 397}, 2, 0); Waypoint; Shrines(5); Fills3
    44: PlaceList({413, 408, 409, 410}, 4, 0); Waypoint; Shrines(5); Fills4
45: SpecialArea(389)                                        // nothing else
46: KingTombCliff (fixed indices) and Place(4, 4, 394, −1); BorderSubs; Shrines(5); FillsValley
134: Place(4, 4, 394, −1); BorderSubs; FillsValley; Shrines(5)     // fills before shrines here

// fn:sub_0067F470_OutA2PlaceList@0x0067F470 (EBX L; defs, n, perFile)
k = Range(n)                                                // drawn for n = 1 too
n times: perFile ? (for i in 0..Files−1: PlaceRandom(defs[k], i, 0, 0xF)) : PlaceRandom(defs[k], −1, 0, 0xF); k = (k+1) % n
// fn:sub_0067F5C0_OutA2Cliff@0x0067F5C0: k = step() & 7; 5 Place from layout k of table 0x006F2390 ({def, idx, x, y})
```

- [C] The fill lists: `Fills2` `{395, 411, 400, 398}` then `{404–407}` per file; `Fills3` `{411, 399, 398, 403}` then `{395}`
  per file twice; `Fills4` `{395, 400, 398, 404, 405}` then `{411}` per file twice; `FillsValley` `{401, 402, 406, 407, 403}`
  then `{392, 393}` per file. (fn:sub_0067F740_OutA2FillsDesert2@0x0067F740, fn:sub_0067F7D0_OutA2FillsDesert3@0x0067F7D0,
  fn:sub_0067F870_OutA2FillsDesert4@0x0067F870, fn:sub_0067F920_OutA2FillsValley@0x0067F920, run:2026-10-12-drlg-gen, run:2026-10-15-drlg-outdoor)
- [C] Cliff layouts (all eight, and the King Tomb cliff on level 46): k 0–2 a horizontal cliff on row 4 (`376` ends at indices 1 and 2, the path piece 378 at position 1, 2
  or 3, walls 377); k 3–4 an L with the 16×16 corner 382 at (4, 4); k 5–7 a vertical cliff on column 4 (`379` ends, path
  381). The King Tomb cliff (`0x006F2610`) is nine fixed pieces 383–387 with indices 0–2.
  (fn:sub_0067F5C0_OutA2Cliff@0x0067F5C0, fn:sub_0067F8D0_OutA2KingTombCliff@0x0067F8D0, run:2026-10-12-drlg-gen, run:2026-10-15-drlg-outdoor)
- [I] No waypoint pass runs on 41, 45, 46 or 134, and 45 has no shrine pass. A failed `SpecialArea` is fatal; every other
  failed placement is silent. (fn:sub_0067F670_OutA2SpecialArea@0x0067F670)

### 10. Act III (levels 76–83) and the jungle layout

```c
// fn:sub_006789B0_ActLinkAct3@0x006789B0 (act creation)
T = level 75 at its Levels offset; L78 = JungleLayout(T); KurastStack(L78); LevelSeamsByTouch(75, 83); LevelBorderAdj(75..83)

// fn:sub_00677880_JungleLayout@0x00677880 (EAX town). A = the act seed itself (act +0x000)
W, H = Levels[76].SizeX/Y[diff]; nx = W/32; ny = H/32                  // 64×192: 2×6
rec[0] = {T.x, T.y − H}
while n < 3: k = Range(A, n); d = step(A) % 5; R = JungleRectRel(rec[k], d)   // d: N, W/E up h/3, W/E up 2h/3
             if R overlaps any rec: retry; else rec[n++] = R (the parent's child)
on a grid of 32-tile cells with a 1-cell margin, per jungle k (restartable):
  entry column s = k == 0 ? step(A) & 1 : (R.dir odd)
  walk the path from the bottom row up: each row, unless first or last, step(A) % 3 == 0 moves one column across
  cells beside the path become dead-end candidates; retry the jungle while fewer than 2; trim to 3 with Range(A, cnt)
exit masks (W 1, E 2, S 4, N 8): the path, the links to the parent and the children, the level seams
clearings: one step(A) per cell (r = lo & 3), pairing each candidate with a path cell or a neighbour level's candidate,
  two more steps on the unpaired branch; a candidate with no path beside it restarts the whole grid
masks → Defs: 529 + mask (530–544), side bits through table 0x006F13F0 (545–572), clearings through 0x006F13BC (575–584)
sort the three by y descending: level 76 is the southernmost; L.+0x1BC = Def array, L.+0x1B8 = clearing count

// fn:sub_00678910_KurastStack@0x00678910: 79..83 stacked north of 78, each centred on it (no draw)
```

```c
// fn:sub_0067F450_OutdoorAct3@0x0067F450: OutSeamMark; OutJungleCells; OutKurastLevel; OutTravincal (each tests the id)
// fn:sub_0067E910_OutJungleCells@0x0067E910 (76..78)
r = Range(L.seed, L.clr == 3 ? 6 : 2)                      // always the first draw
for j in rows: 76 last row → Place(0, 4j, 573 Head, defs[last] == 0); 78 row 0 → Place(0, 0, 574 Tail, defs[1] == 0)
  else for i: d = defs[e++]; if d > 574: d += {76: 0, 77: 10, 78: 20}[id]; idx = PERM[k + 3r]; k++  // 0x006F2240, 0x006F2328
              if d: Place(4i, 4j, d, idx or −1)
// fn:sub_0067F190_OutKurastLevel@0x0067F190 (79..82)
79: RingSlums; PlaceRandom(631, 0); Fill(618, 618, 4); Fill(616, 617, 0); Fill(615, 615, 0)
80: RingBurbs; Place(3, 3, 629, 0); Place(cw−4, 3, 629, 1); PlaceRandom(630, 0); PlaceRandom(630, 1); PlaceRandom(631, 0); Fill(635, 635, 4); Fill(633, 634, 0); Fill(632, 632, 0)
81: RingMetro; Place(3, ch−4, 646, 0); Place(cw−4, ch−4, 646, 1); PlaceRandom(647, 0); PlaceRandom(647, 1); PlaceRandom(631, 0); Fill(651, 651, 4); Fill(649, 650, 0); Fill(648, 648, 0)
82: Place(0, 0, 652, 0)
// fn:sub_0067EED0_OutFillRandom@0x0067EED0 (lo, hi, max): shuffle all cw·ch cells (2n draws); per cell d = lo + Range(hi−lo+1)
//   (drawn also when hi == lo); Fits → Place(d, −1), stop after max placements when max > 0
// fn:sub_0067F3B0_OutTravincal@0x0067F3B0 (83): Place 653 (0,0), 654 (2,0), 655 (6,0), 656 (0,4), 657 (2,4), 658 (6,4), all −1
```

- [C] Jungle 1 is directly north of the town, and the other two attach to random existing jungles; the southernmost becomes
  level 76. A jungle can be a dead end, which is why Great Marsh is sometimes optional (§ Phase 1b verdicts). The act seed
  advances by the layout's own steps, 119 for map seed 12345 (rng/0002). (fn:sub_00677880_JungleLayout@0x00677880,
  run:2026-10-11-seed-tree, run:2026-10-12-drlg-gen)
- [C] Each clearing of a jungle level gets a distinct file of its 3 (`Files` 1 records) through the permutation row `r`.
  76 takes the Webby clearings 575–584, 77 Boggy 585–594 and 78 Pygmy 595–604. (fn:sub_0067E910_OutJungleCells@0x0067E910,
  run:2026-10-12-drlg-gen)
- [C] The Kurast ring gates depend on act `+0x474`, the Act III act-seed bit of rng/0002: 79's north gate is at `x = 1` or
  `cw − 2`; 80 and 81 swap their gate sides on it. `mid = (cw − 1) / 2` places the 16-wide south gate of 79 and north gate
  of 81. (fn:sub_0067EAD0_OutKurastRingSlums@0x0067EAD0, fn:sub_0067EC30_OutKurastRingBurbs@0x0067EC30,
  fn:sub_0067ED70_OutKurastRingMetro@0x0067ED70, fn:sub_0067F3B0_OutTravincal@0x0067F3B0, run:2026-10-12-drlg-gen, run:2026-10-15-drlg-outdoor)

### 11. Act IV (levels 104–106, 108)

```c
// fn:sub_0067E890_OutdoorAct4@0x0067E890
OutSeamMark(L); if L.id == 108: DiabloGrid(L); return
OutBorderBuild(L)
FortressTransition: O.flags 0x400000 → Place(0, 1, 798, −1); 0x800000 → Place(0, 4, 798, −1)
OutBorderSubApply(L, 1..3, 799)                            // order 1, 2, 3
MesaFills: if id == 106: PlaceRandom(811)
  a = {104: 812, 105: 817, 106: 823}[id]; p = {104: 828, 105: 832, 106: 832}[id]
  PlaceRandom(a); a+1 ×2; a+2 ×2; a+3 ×2; if id == 105: PlaceRandom(822); a+4 ×4
  PlaceRandom(p); p+1 ×2; p+2 ×2; p+3 ×4                    // all file −1, pad 0, sides 0xF; failures ignored
// fn:sub_0067E840_OutA4DiabloGrid@0x0067E840: i in 0..24: Place((i % 5)·3, (i / 5)·3, T[i], −1), T = 0x006F22C0
```

- [C] Level 108's grid is 836 everywhere except 861 (N arm, block (2, 1)), 858 (W, (1, 2)), 862 (heart, (2, 2)), 859 (E,
  (3, 2)), 860 (S, (2, 3)) and 857 (entry, (2, 4)). The window makes exactly the 7 first-use draws in grid order (836, 861,
  858, 862, 859, 860, 857). (fn:sub_0067E840_OutA4DiabloGrid@0x0067E840, run:2026-10-12-drlg-gen)

### 12. Act V (levels 110–112, 117) and the Phase 0 answers

```c
// fn:sub_0067E600_OutdoorAct5@0x0067E600 (EBX L)
if L.id == 110: SiegeStrips(L); return                     // Place(28 − 2k, 0, 865 + k, 0), k = 0..14: no draw
OutSeamMark(L); BarricadeBorderRing(L); BarricadeRavine(L); BarricadeGates(L); BarricadeCaveEntries(L)
if L.id == 111: BarricadeToSiege(L)                        // Place(cw−2, ch−4, 880, −1); Place(cw−2, ch−6, 896, −1)
BarricadeLvlSub(L); BarricadePrisons(L) /*111 only*/; BarricadeTablePlace(L)
```

- [C] Level 110 makes no level-seed draw in its window: `To Town` 865 is at the east end (column 28), `To Barricade` 879 at
  column 0, all with index 0. (fn:sub_0067E560_SiegeStrips@0x0067E560, run:2026-10-12-drlg-gen)
- [C] **Ring** (dirt, and snow on 117). Pieces are 16×16 (2×2 cells) on even cells: per ring segment, edge pieces 881–884 (+76 on snow) from the
  vertex to the next, then the corner 885–888 at the turn (the corner replaces the last edge piece; both count for the
  rotation). A seam segment marks `0x400` on two blocks 4 cells before its far end; level 111 also marks (cw−2, ch−4..ch−3).
  (fn:sub_0067DCF0_BarricadeBorderRing@0x0067DCF0, run:2026-10-12-drlg-gen)
- [C] **Ravine.** From the NE corner, following each piece's outgoing direction (table `0x006F1FD8`), every ring piece down
  the east column and along the bottom row becomes ravine piece 893 + k; then 906 at the NE end and 905 at the SW end.
  (fn:sub_0067DEF0_BarricadeRavine@0x0067DEF0, run:2026-10-12-drlg-gen)
- [C] **Gates, caves**. Each edge's first `0x400` cell gets one gate (909 top, 908 bottom, 910 left, 907 right; file −1).
  Caves (table `0x006F1F9C`, index 0, no draw): 112 gets 913/914 at its near short edge; 117 gets 983/984 at the far and
  985/986 at the near short edge. (fn:sub_0067DB50_BarricadeGates@0x0067DB50, fn:sub_0067DA70_BarricadeCaveEntries@0x0067DA70,
  run:2026-10-12-drlg-gen, run:2026-10-15-drlg-outdoor)
- [C] **Stamps.** `Type` 12 (`Barricade`, `BordType` 2, `GridSize` 2) through `0x00670750` with base 0, the match callback
  `0x0067E080` and the map `0x0067E000`: DS1 main index 48 names the border or ravine piece expected, 49 the Barricade piece
  915–930 (987–1002 snow) it becomes, sub 31 of main 48 is the wildcard −5. (fn:sub_0067E0E0_BarricadeLvlSub@0x0067E0E0,
  fn:sub_0067E000_BarricadeSubDefMap@0x0067E000, fn:sub_0067E080_BarricadeSubMatch@0x0067E080, run:2026-10-12-drlg-gen)
- [C] **Prisons (111)** (the fallback scan `[I]`). Up to 90 attempts while fewer than 3: `x = 2·Range(cw/2)`, `y = 2·Range(ch/2)`; a Barricade 1–8
  piece (915–922) becomes `Def + 16` (931–938, file −1). Then two more `Range` draws (always) start a full scan for the
  rest. Fewer than 3 is fatal. (fn:sub_0067E240_BarricadePrisons@0x0067E240, run:2026-10-12-drlg-gen)
- [C] **Table** (rows of 111, 112 and 117; `0x006F2100`, rows `{level, defTall, defWide, idx, -, count, required}` in table order, `count` × `PlaceRandom`):
  the Hell portal 955/956 (index 0 on 111 and 112, index 1 on 117), the waypoints 953 (112) and 954 (117), ruins 942–947
  (111), building and fillers 939–941 (112), snow lakes and treasure 948–951 (117). Only the last call of a `required` row
  is tested. (fn:sub_0067E160_BarricadeTablePlace@0x0067E160, run:2026-10-12-drlg-gen, run:2026-10-15-drlg-outdoor)

**The four Phase 0 questions** (backlog archivist → reverser 2026-10-14; architect ruling (3) in the plan 0026 log):

- [C] **(a) Barricade 1/2 size** (and 117's). `sub_006772C0_LevelLinkBuild` sets each entry's size from `Levels` `SizeX/Y[difficulty]`
  (−1 for 111 and 112). The pick callback then overwrites it, and the builder writes the rect into the level. 111
  (`sub_0067D830_LinkPick`): one act-seed-copy step, `b = lo & 1`, size 64×160 (b 0) or 160×64 (b 1), at `x = P.x − w`,
  `y = P.y + P.h − h − 16` against 110. 112 (`sub_0067D980_LinkPick`): `b` drawn on the first call and flipped on a retry,
  same sizes, at 111's rect plus `0x006F1F7C[b + 2·b111]`. 117 (`sub_0067D8E0_LinkPick`): one draw, same sizes, at its
  `Levels` offset, so its `Levels` 128×80 is overwritten too. Every Barricade-type level is 8×20 or 20×8 cells. The
  replay derives every logged 111 and 112 rect from the link model. (fn:sub_0067D830_LinkPick@0x0067D830,
  fn:sub_0067D980_LinkPick@0x0067D980, fn:sub_0067D8E0_LinkPick@0x0067D8E0, run:2026-10-12-drlg-gen, run:2026-10-15-drlg-outdoor)
- [C] **(b) The five `tag_type` 2 records** are the border stamps of § 7. `sub_006752A0_OutBorderSubApply` (and Act V's
  `sub_0067E0E0_BarricadeLvlSub`) applies every record of a `Type` to the outdoor grids, on the level seed, with no mask and
  no `Prob`, `Trials`, `Max` or `Dt1Mask`. That is why those columns are 0 and no level names the five `Type`s.
  (fn:sub_006752A0_OutBorderSubApply@0x006752A0, fn:sub_0067E0E0_BarricadeLvlSub@0x0067E0E0, tbl:LvlSub.txt:Type)
  - `BordType` (`+0x44`, read at `0x0066F955` and `0x0066F9BC`): 0 makes one `RangeB(groups)` draw for the start group and
    stops after the first stamp; 1 tries every group and stamps each at most once; 2 stamps every group at every matching
    position. Stock: Cliffs 1, Middle 0, Corner 1, Border 2, Barricade 2.
  - `GridSize` (`+0x4C`, read at `0x0066F3C1`, `0x0066F54B`, `0x0066F6F0`): outdoor cells per group cell; positions snap to
    its multiples. Stock: 1, and 2 for Barricade.
  - The room-prepare `LvlSub` paths of drlg/0002 read neither column.

  (fn:sub_0066F990_BorderSubRecord@0x0066F990, fn:sub_0066F690_BorderSubGroup@0x0066F690, tbl:LvlSub.txt:BordType,
  tbl:LvlSub.txt:GridSize, run:2026-10-12-drlg-gen)
- [C] **(c) Records 857–862 and 836, from the outdoor side.** `sub_0067E840_OutA4DiabloGrid` places Diablo Entry 857, the
  four Arms 858–861 and the Heart 862 on level 108 only, and Lava X 836 on its other 18 blocks. So 836 is placed by both the
  maze (level 107, drlg/0006) and the outdoor generator. [I] 852–856 are never placed by outdoor code: no immediate
  0x354–0x358 occurs in `0x00673FE0`–`0x00681A00`, and they are in none of the Act IV tables.
  (fn:sub_0067E840_OutA4DiabloGrid@0x0067E840, run:2026-10-12-drlg-gen)
- [C] **(d) Files beyond `Files`.** `OutBorderBuild` writes the seam opening into the mid cell of every seam with an outdoor
  neighbour: index 3 (`Bord1–4o`, `Border1–4o`), or 4 on level 17 (`Bord1oe`). Every logged `PIO` index 3 is on `Def` 4–7
  (levels 2–4) or 799–802 (104–106), and index 4 only on `Def` 4 of level 17. The other routes are explicit indices,
  replayed where logged: rivers 26/27 (0–3), bridge 28 (1–3), the town transitions 2 (1) and 3 (1 and 2), Act II's cliff
  ends 376/379 (1 and 2), the King Tomb pieces 383/385 (0–2), the Act V portal on 117 (1), and the jungle clearings'
  permutation (files 1–3 of `Files` 1 records). Every one is in run:2026-10-15-drlg-outdoor.
  (fn:sub_00675850_OutBorderBuild@0x00675850, fn:sub_0067FE90_A1RiverPlace@0x0067FE90, fn:sub_0067E910_OutJungleCells@0x0067E910,
  run:2026-10-12-drlg-gen, run:2026-10-15-drlg-outdoor)

### 13. Reading check: the logged windows

Two scripts replay the window from its logged `OD0` seed and compare it with what the logs show after `OD1`. Neither
reads a level rect, adjacency list or flag from the log; they model them.

- `tools/outdoor_replay.py` covers Acts I, II, IV and V. It models the act link builder on the act-seed copy
  ([drlg/0007](0007-warps.md)) for the level rects, links, adjacency lists and `O.flags`. It then runs the window: ring, seam
  mark, border pass, the border stamps (reading the LvlSub DS1s with `tools/ds1.py`), the placers, waypoint and shrines, and
  the act code. It compares the `OD1` seed, every preset anchor `OutdoorRoomsCreate` makes (`Def`, position, file index,
  grid0 flags), and every out room's rectangle, in creation order.
- `tools/jungle_replay.py` covers Act III. It models the jungle layout and the Kurast stack on the act seed from the map
  seed, then the window. It compares the `OD1` seed and every preset anchor (`Def`, position, file index).

```
python3 -I tools/outdoor_replay.py workspace/merged workspace/install/app/game.exe <63 logs>
windows 106, mismatches 0        (distinct builds; with -v all 294 windows, server and client copies)
per level: {2: 9, 3: 12, 4: 9, 5: 2, 6: 3, 7: 3, 17: 5, 41: 11, 42: 4, 43: 4, 44: 3, 45: 2, 104: 18, 105: 4, 106: 4,
            108: 3, 110: 4, 111: 3, 112: 3}
python3 -I tools/jungle_replay.py workspace/merged/data/global/excel workspace/install/app/game.exe <63 logs>
windows 76, mismatches 0         (levels 76 x9, 77 x7, 78 x7, 79 x4, distinct; 27 distinct builds over 9 map seeds)
```

- [C] The logs are every `workspace/logs/*.log` with an `OD0` line, from run:2026-10-12-drlg-gen, run:2026-10-13-drlg-preset,
  run:2026-10-13-mon-spawn, run:2026-10-14-mon-special and run:2026-10-14-collision: 370 windows in all, normal, nightmare and
  hell, expansion and classic games, 0 mismatches. The record is the 2026-10-14 addendum to run:2026-10-12-drlg-gen.
  (fn:sub_00675360_OutdoorLevelBuild@0x00675360, run:2026-10-12-drlg-gen)
- [C] Branches the replays reached include: link-check rejects 105; seams on all four sides; 292 seam openings and 82 Act II
  pairs; stamps of `Type` 0, 1, 2, 3 and 12 (40, 234, 458, 441, 40); 4436 rotation first uses; `PlaceRandom` 2264 placed and
  418 failed; `PlaceNear` 278 and 8 fallbacks; 54 waypoints (38 by the Blood Moor seam rule); 830 shrines; 16 cliff runs and
  cliff caves; 28 corner caves and rivers; 10 bridges; 358 roads with 2, 3 or 4 endpoints; Act II cliff layouts 0, 2, 3, 5,
  6, 7; the four Act V gates; jungle dead-end trims and every clearing branch. (fn:sub_00674730_OutPresetPlaceRandom@0x00674730,
  fn:sub_006817D0_A1PathSearch@0x006817D0, fn:sub_00677880_JungleLayout@0x00677880, run:2026-10-12-drlg-gen)
- [I] Not reached in Phase 1 (Phase 2 status in § 15; level 39 reached in run:2026-10-15-cow-arcane): levels 39, 46, 80–83, 117 and 134 (with the King Tomb cliff and the
  snow pieces); Act II cliff layouts 1 and 4; a link-builder backtrack; a vertex merge in `OutVertsToCells`; the prisons'
  fallback scan; a waypoint that finds no cell; roads with 5 or 6 endpoints, a failed search or an exhausted pool;
  `BridgeFind` on a non-square Blood Moor; the jungle restart and path retry. (fn:sub_00675360_OutdoorLevelBuild@0x00675360)
- [C] The `RL` line logs room `+0x28` before `OutRoomCreate` applies grid0; the `LWP` line of § 15 logs it after. The client
  copy of a level carries room bit `0x40000` on every out room, as drlg/0002's client flag. (fn:sub_0067D540_OutRoomCreate@0x0067D540,
  run:2026-10-15-drlg-outdoor)
- [I] Details settled while modelling, all now matched: the road search's bound (`h0 + h0/2`, +5 per pass, below `bound0 + 35`,
  at most 899 pool nodes), the root trying 4 directions and other nodes 3 (order rows `0x006F2840`), Act I check A's Rogue side
  table `0x006F1158`, and `LevelAdjInsert` comparing the head only while it is alone. (fn:sub_00681630_A1PathSearchStep@0x00681630,
  fn:sub_00676DD0_LinkCheckAct1A@0x00676DD0, fn:sub_0066B720_LevelAdjInsert@0x0066B720)

### 14. The room split

- [C] Nothing here changes drlg/0003's `OutdoorRoomsCreate`: rows outer, a `0x200` cell with a non-zero def-grid entry
  makes the embedded preset (its index overwritten by bits 16–19, its `flags` from grid0), another `0x200` or a `0x100` cell
  makes nothing, and any other cell makes one 8×8 out room with grid0 as its `+0x28` flags. So covered cells come from
  `OutCornerFlood` and the stamps, footprint cells from `OutPresetPlace`, and every free cell becomes an out room.
  (fn:sub_006750F0_OutdoorRoomsCreate@0x006750F0, run:2026-10-12-drlg-gen)

### 15. Phase 2 reproduction (run:2026-10-15-drlg-outdoor)

The generators now have one implementation, in `tools/drlg.py`: class `Outdoor` (the window of every act) and
`act_links_a3` (Act III's jungle layout and Kurast stack on the act seed, then `LevelSeamsByTouch(75, 83)` and
`LevelBorderAdj(75..83)`). `tools/outdoor_replay.py` and `tools/jungle_replay.py` are thin drivers over them. `drlg.py gen`
runs the model at every `OD0` and no longer reads anything from the window: the seed after it, every preset anchor (`Def`,
position, the file index the game takes from bits 16–19 at `PIO`, the grid0 flags at `PRC`), every out room (rect and
order) and every out room's `+0x28` at the warp-point build come from the model. With the logger
`tools/gdb/drlg-outdoor.gdb` it also checks each level-seed step of the window (`ODD`) and the final def grid, grid0 and cell
grid with the outdoor flags (`ODG`).

```
python3 -I tools/drlg.py gen <the 11 logs of run:2026-10-15-drlg-outdoor>
gen: 572211 checks, 0 mismatches
  522 outdoor windows, 29 levels; level-seed steps checked one by one 1443544; grid cells 55676 x 3
  preset anchors 22422 (Def, position, file index), out rooms 7376, out-room flags 6092 (shrine 1000, warp slot 150,
  waypoint 134); Act III LevelLinks lists 18
```

- [C] Every outdoor level the game builds on the harness, 29 of 31: levels 2–7, 17, 41–46, 76–83, 104–106, 108, 110–112 and
  117, each in 4 to 11 map seeds and in normal, nightmare and hell, and in classic and expansion games for every level of
  Acts I–IV. The window's level-seed steps, the final grids, the seed after the window, the preset list with file indices
  and the out rooms match the model in every window. (fn:sub_00675360_OutdoorLevelBuild@0x00675360, run:2026-10-15-drlg-outdoor)
- [C] Reached for the first time: levels 46 (King Tomb cliff, `FillsValley`), 80–83 (the Burbs and Metro rings, the bridge,
  Travincal) and 117 (snow ring, ravine, caves, table rows); Act II cliff layouts 1 and 4 (all eight now); the town
  transitions `Def` 3; out rooms with a warp-slot bit; the jungle restart and path retry in layouts whose Act III windows
  match. (fn:sub_0067F8D0_OutA2KingTombCliff@0x0067F8D0, fn:sub_0067F920_OutA2FillsValley@0x0067F920,
  fn:sub_0067EC30_OutKurastRingBurbs@0x0067EC30, fn:sub_0067ED70_OutKurastRingMetro@0x0067ED70,
  fn:sub_0067F3B0_OutTravincal@0x0067F3B0, run:2026-10-15-drlg-outdoor)
- [C] **Out-room flags.** `OutRoomCreate` sets an out room's `+0x28` to its grid0 cell `| 0x80000`, with `| 0x40000` on the
  client copy: the shrine (`0x1000 << r`), waypoint (`0x10000`, `0x20000` on Cold Plains) and warp-slot bits of § 2 are room
  bits, and the warp points of a level with out rooms follow from the model. (fn:sub_0067D540_OutRoomCreate@0x0067D540,
  fn:sub_006423D0_LevelWarpPointsBuild@0x006423D0, run:2026-10-15-drlg-outdoor)
- [C] **Act III links.** `act_links_a3` gives the rects of 75–83, the `LevelLinks` override list (`LNKS`) and the adjacency
  lists; the 16 Act III lists of run:2026-10-15-drlg-maze and the 18 of this run match. The act inputs of
  `LevelBorderAdj`/`LinkOutdoorFlags` (the `O.flags` of every logged window, `ODG`) match too.
  (fn:sub_006789B0_ActLinkAct3@0x006789B0, fn:sub_00677680_LevelBorderAdj@0x00677680, fn:sub_0066B790_LevelAdjAdd@0x0066B790,
  fn:sub_00677180_LinkOutdoorFlags@0x00677180, run:2026-10-15-drlg-maze, run:2026-10-15-drlg-outdoor)
- [C] **Frigid Highlands' waypoint** (architect ruling on the archivist's sweep, plan 0026 log): on level 111 the `To Siege`
  preset (`Def` 880) carries the waypoint. `DS1_PresetMapScan` sets `0x30000` on the room of its waypoint unit, which is
  the level's one waypoint-flag room and its warp point, in every logged build. No outdoor generator code places it.
  (fn:DRLG_PresetMapScan@0x00667970, fn:sub_0067E4B0_BarricadeToSiege@0x0067E4B0, run:2026-10-15-drlg-outdoor)
- [C] Level 39 (Moo Moo Farm) is reached and reproduced: the cow portal opened from the cube in a single-player Normal
  game and `tools/drlg.py gen` predicts its outdoor window with 0 mismatches (run:2026-10-15-cow-arcane, plan 0027 Phase 3).
- [I] Not reached, so `[I]`: level 134 (Forgotten Sands, a named boundary: the cube's Pandemonium outputs are stubs in
  this `Game.exe`, save/0002 § 6, architect ruling 2026-10-15); a link-builder backtrack; a vertex merge in `OutVertsToCells`; the prisons' fallback
  scan; a waypoint that finds no cell; roads with 5 or 6 endpoints, a failed search or an exhausted pool; `BridgeFind` on a
  non-square Blood Moor. (fn:sub_00675360_OutdoorLevelBuild@0x00675360)

### 16. The tables and sub-steps in full (plan 0026 Phase 3 follow-up, 2026-10-15)

This section answers the spec-writer's entry of 2026-10-15 (backlog, blocking for drlg/outdoor `reviewed`): it writes out
every table the sections above name only by address, and the sub-steps they give only in outline. The values are code
constants of the pinned `Game.exe` (`.data`), read with `tools/drlg.py`'s own reader (`_lx_ints`), not game data files.
Each table and step was checked against `tools/drlg.py` (the Phase 2 model, `gen` 572211 checks, 0 mismatches on
run:2026-10-15-drlg-outdoor, rerun 2026-10-15) and against the code. A table is `[C]` when the model reads exactly these
values from the exe and the run reproduces with them; a step is `[C]` when the model's step is the code's and the run
reproduces. All arithmetic is signed 32-bit (`i32`) unless stated; `/` is C division toward zero (`cdq; idiv`, or the
`+7 >> 3` idiom for `/ 8`); `step()` is one LCG step and its value the new low word (`u32`). Cell coordinates are
`(x, y)`, x the column; "N" is −y.

#### 16.1 The border tables (Acts I, II, IV, V)

- [C] **`g_BorderDirIdx`** (`0x006F0FC0`–`0x006F0FE3`, `i32[3][3]`, read as `[0x006F0FD0 + 4·(dx + 3·dy)]`): the
  direction index `di` of a ring segment's unit step. `(−1, 0)` (moving W, the S side) → 0; `(0, −1)` (moving N, the W
  side) → 1; `(+1, 0)` (moving E, the N side) → 2; `(0, +1)` (moving S, the E side) → 3; the other five cells −1 (never
  read: ring segments are axis-aligned and non-empty). (data:g_BorderDirIdx@0x006F0FD0,
  fn:sub_006755C0_BorderEdgeDef@0x006755C0, run:2026-10-15-drlg-outdoor)
- [C] **`g_BorderDefs` and `g_BorderDefsA5`** as one table. `g_BorderDefs` is `i32[13][4]` at `0x006F0620`, columns style
  0–3; its row 0 (`0x006F0620`–`0x006F062F`: `0x2000, 0x4000, 0x8000, 0`) is the tail of `g_OutShrineFlag` and is never
  read as a `Def`. `g_BorderDefsA5` is `i32[12][2]` at `0x006F06F0`, columns style 4 (dirt) and 5 (snow, level 117); its
  row *r* is row *r* + 1 below. The edge piece of direction `di` is row `1 + di`; the corner piece of corner index `k` is
  row `k`. (data:g_BorderDefs@0x006F0620, data:g_BorderDefsA5@0x006F06F0, run:2026-10-15-drlg-outdoor)

  | Row | style 0 cliff | 1 wild | 2 desert | 3 mesa | 4 Barricade | 5 Barricade snow |
  |---|---|---|---|---|---|---|
  | 1 (edge W-moving) | 0 | 4 | 364 | 799 | 881 | 957 |
  | 2 (edge N-moving) | 16 | 5 | 365 | 800 | 882 | 958 |
  | 3 (edge E-moving) | 17 | 6 | 366 | 801 | 883 | 959 |
  | 4 (edge S-moving) | 0 | 7 | 367 | 802 | 884 | 960 |
  | 5 | 18 | 8 | 368 | 803 | 885 | 961 |
  | 6 | 19 | 9 | 369 | 804 | 886 | 962 |
  | 7 | 22 | 10 | 370 | 805 | 887 | 963 |
  | 8 | 0 | 11 | 371 | 806 | 888 | 964 |
  | 9 | 0 | 12 | 372 | 807 | 889 | 965 |
  | 10 | 23 | 13 | 373 | 808 | 890 | 966 |
  | 11 | 0 | 14 | 374 | 809 | 891 | 967 |
  | 12 | 0 | 15 | 375 | 810 | 892 | 968 |

  ```c
  // fn:sub_006755C0_BorderEdgeDef@0x006755C0 (ECX dx, EDX dy, style)
  di = g_BorderDirIdx[dx + 3*dy]
  return style >= 4 ? g_BorderDefsA5[2*di + style - 4] : g_BorderDefs[4*(di + 1) + style]
  // fn:sub_00675600_BorderCornerDef@0x00675600 (ECX a, EDX c, b, d, style)
  k = g_BorderCornerIdx[e(a) + c + 9*(e(b) + d)]          // e(z) = z − 2 if z < 0, z + 2 if z > 0, else 0
  if k == −1: return 0
  return style >= 4 ? g_BorderDefsA5[2*k + style − 6] : g_BorderDefs[4*k + style]
  ```
- [C] **`g_BorderCornerIdx`** (`0x006F0FE8`–`0x006F110B`, `i32[9][9]`, read as `[0x006F1088 + 4·(col + 9·row)]`, col
  and row −4..4). `col` is the code of the segment into the corner vertex `n`, `row` the code of the segment out of it. A
  direction's code is W −4, E +4, N −2, S +2 for a plain segment, and W −3, E +3, N −1, S +1 when the segment starts at a
  vertex with seam flag 2 (a preset neighbour): `OutBorderBuild` passes `(dx, dy)` instead of `(2dx, 2dy)` there, and
  Act V always passes the doubled form. `·` is −1 (no corner piece). (data:g_BorderCornerIdx@0x006F1088,
  fn:sub_00675850_OutBorderBuild@0x00675850, fn:sub_0067DCF0_BarricadeBorderRing@0x0067DCF0, run:2026-10-15-drlg-outdoor)

  | out \ in | −4 | −3 | −2 | −1 | 0 | +1 | +2 | +3 | +4 |
  |---|---|---|---|---|---|---|---|---|---|
  | −4 | 1 | 9 | 9 | · | · | 1 | 8 | · | · |
  | −3 | 12 | · | · | · | · | 12 | 4 | · | · |
  | −2 | 5 | 2 | 2 | 10 | · | · | · | · | 10 |
  | −1 | 1 | 9 | 9 | · | · | · | · | · | · |
  | 0 | · | · | · | · | · | · | · | · | · |
  | +1 | · | · | · | · | · | · | 11 | 11 | 3 |
  | +2 | 12 | · | · | · | · | 12 | 4 | 4 | 7 |
  | +3 | · | · | 2 | 10 | · | · | · | · | 10 |
  | +4 | · | · | 6 | 3 | · | · | 11 | 11 | 3 |

  The four corners of a plain rectangle are SW (in W −4, out N −2) → row 5, NW (in N −2, out E +4) → row 6, NE (in E
  +4, out S +2) → row 7, SE (in S +2, out W −4) → row 8. A vertex inserted mid-edge by a seam keeps the direction (in
  N, out N → row 2, the edge piece again). Rows 9–12 and the ±3/±1 cells serve the seam ends next to a preset (town)
  neighbour.
- [C] **The corner exceptions** (`OutBorderBuild`, after `BorderCornerDef`): a result of 0 places nothing and sets no
  cell bit. A result of 19 (cliff style, row 6) becomes 19 when both `v.type` and `n.type` are 1, 20 when `v.type` is 1
  and `n.type` is not, and 21 otherwise (`v.type` 0: the cliff style came from `n.type`). The corner is placed at `n` with
  file −1 and the cell gets `cv` (`1`, or `3` for a typed vertex, `| 2` when either vertex is typed).
  (fn:sub_00675850_OutBorderBuild@0x00675850, run:2026-10-15-drlg-outdoor)
- [C] **`g_A2SeamPairDefs`** (`0x006F112C`–`0x006F1153`, `i32[5][2]`, by `k = dx + 2·dy + 2` of the seam segment): k 0
  (moving N, the W side) `373, 372`; k 1 (moving W, the S side) `372, 375`; k 2 `0, 0` (never read); k 3 (moving E, the N
  side) `373, 374`; k 4 (moving S, the E side) `374, 375`. Act II places the first at the mid cell `m` and the second at
  `m + (|dx|, |dy|)`, both file −1. (data:g_A2SeamPairDefs@0x006F112C, fn:sub_00675850_OutBorderBuild@0x00675850,
  run:2026-10-15-drlg-outdoor)
- [C] **`g_OutSideProbe`** (`0x006F05D8`–`0x006F05F7`, `i32[4][2]` `{dx, dy}` by side): side 0 (W) `(−4, +4)`, 1 (N)
  `(+4, −4)`, 2 (E) `(+12, +4)`, 3 (S) `(+4, +12)`. `SeamWarpFlag` probes the tile `(8x + L.x + dx, 8y + L.y + dy)`,
  4 tiles outside the vertex cell. Its side: `x == 0` → 1 if `y == 0` else 0; else `y == 0` → 1 + (x == cw − 1); else
  `x == cw − 1` → 2 + (y == ch − 1); else `y == ch − 1` → 3; else no flag. (data:g_OutSideProbe@0x006F05D8,
  fn:sub_00674040_SeamWarpFlag@0x00674040, run:2026-10-15-drlg-outdoor)
- [C] **`g_OutShrineFlag`** (`0x006F061C`, `i32[4]`): `0x1000, 0x2000, 0x4000, 0x8000` (grid0 bit of shrine record r).
  **`g_OutNbrDy` / `g_OutNbrDx`** (`0x006F060C` / `0x006F0614`, `i8[8]` each): dy `0, −1, +1, 0, −1, +1, −1, +1`, dx
  `−1, 0, 0, +1, −1, +1, +1, −1`, the order W, N, S, E, NW, SE, NE, SW of § 5. (data:g_OutShrineFlag@0x006F061C,
  data:g_OutNbrDy@0x006F060C, data:g_OutNbrDx@0x006F0614, run:2026-10-15-drlg-outdoor)
- [C] **`VertexMarkSeam`** (`0x0067CE00`, `EAX` vertex, one stack argument `isPreset`): `v.flags |= 1`; if `isPreset`
  then `v.flags |= 2`. Its caller is `VertexRingSeams` (§ 3, "p.flags |= 1; if (n.isPreset) p.flags |= 2").
  (fn:sub_0067CE00_VertexMarkSeam@0x0067CE00, fn:sub_0067CE20_VertexRingSeams@0x0067CE20, run:2026-10-15-drlg-outdoor)

#### 16.2 `OutCornerFlood` (`0x00675670`)

- [C] Four passes, from a stack table of `{xFar, yFar, dx, dy}`: `(0, 0, +1, +1)`, `(1, 0, −1, +1)`, `(0, 1, +1, −1)`,
  `(1, 1, −1, −1)`, in that order (NW, NE, SW, SE corners). No bounds test: each pass stops on a bit-0 cell, which the
  ring guarantees. (fn:sub_00675670_OutCornerFlood@0x00675670, run:2026-10-15-drlg-outdoor)

  ```c
  for (xFar, yFar, dx, dy) in the four rows:
    x0 = xFar ? cw − 1 : 0;  y = yFar ? ch − 1 : 0
    while (!(cell(x0, y) & 1)):                  // rows from the corner inward
      x = x0
      while (!(cell(x, y) & 1)): cell(x, y) |= 0x100; x += dx
      y += dy
  ```
  (fn:sub_00675670_OutCornerFlood@0x00675670, run:2026-10-15-drlg-outdoor)

#### 16.3 Act I

- [C] **`LinkOutdoorFlags`' table** (`0x006F1258`–`0x006F13BF`, 15 rows of `i32[6]` `{level, not1, not2, dirI,
  dirNext, flag}`). For each Act I link entry `i` whose level `L` has `DrlgType` 3 (`L+0x00 == 3`), every row with
  (`level == L.id` or `level == 0`) and `L.id ≠ not1` and `L.id ≠ not2` and `B.dir[i] == dirI` and `B.dir[i+1] ==
  dirNext` ORs `flag` into `O.flags`. No draw. (data:g_LinkOutdoorFlags@0x006F1258,
  fn:sub_00677180_LinkOutdoorFlags@0x00677180, run:2026-10-15-drlg-outdoor: the `O.flags` of every `ODG` window match)

  | Rows | level | not1, not2 | (dirI, dirNext) → flag |
  |---|---|---|---|
  | 0–1 | any | 2, 3 | (1, 0), (2, 3) → `0x4` |
  | 2–3 | any | 3, 17 | (2, 1), (3, 0) → `0x8` |
  | 4–5 | any | 3, 17 | (1, 1), (3, 3) → `0x10` |
  | 6–9 | 2 | 0, 0 | (0, 0), (2, 2), (3, 0), (3, 2) → `0x8` |
  | 10–11 | 2 | 0, 0 | (0, 1), (1, 1) → `0x400` |
  | 12 | 2 | 0, 0 | (2, 1) → `0x200` |
  | 13 | 2 | 0, 0 | (2, 2) → `0x80` |
  | 14 | 2 | 0, 0 | (3, 2) → `0x100` |

  The last row's `flag` (`0x006F13BC`, 256) is also entry 0 of the clearing table (16.6), which is never read.
- [C] **The river index table** (read as `[0x006F2680 + 8·p]` for the 26 piece and `[0x006F2684 + 8·p]` for the 27
  piece, `p` the border `Def` in the cell; the rows used, `p` 4–15, are `0x006F26A0`–`0x006F26FF`, `i32[12][2]`). Rows
  `p` 0–3 would overlap the King Tomb table and are never read: `p == 0` takes the covered rule, and no river column holds
  `Def` 1–3. (data:g_A1RiverIdx@0x006F2680, fn:sub_0067FE90_A1RiverPlace@0x0067FE90, run:2026-10-15-drlg-outdoor)

  | border `Def` p | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 |
  |---|---|---|---|---|---|---|---|---|---|---|---|---|
  | 26 (upper column) | 2 | 0 | 1 | 3 | 0 | 0 | 1 | 2 | 2 | 1 | 3 | 3 |
  | 27 (lower column) | 2 | 3 | 1 | 0 | 2 | 1 | 0 | 0 | 3 | 3 | 1 | 2 |

  Before the table: `p == 0` → 0 if the cell is covered (`0x100`) else 3; `p == 7` with file bits `0x30000` (the seam
  opening) → 3 for both pieces (the 26 path computes it as `p − 4`). A `Def` above 15 would read past the table into the
  road-code bytes; the river column test (`RiverColumnClear`, no bit 2) keeps cliff pieces out, and no log had one.
- [C] **Road endpoints** (`A1PathEndpoints`, `0x00680D70`). Arrays of 0x14-byte entries `{x, y, dir(u8 at +8)}` in
  level tiles: `A` (`O+0x80`) raw, `Bp` (`O+0xF8`) snapped, `C` (`O+0x170`) the snapped hub, `D` (`O+0x1E8`) the raw hub;
  the count at `O+0x260` (no bound check: 6 entries fit before `O+0xF8`).

  ```c
  n = 0
  for node in O.+0x264 (adjacency list order):                 // § 3
    if node.nbr.id == 1:                                       // Rogue Encampment, r = its rect
      A[n] = side 0: (r.x+59, r.y+19) | 1: (r.x+29, r.y+35) | 2: (r.x+4, r.y+22) | 3: (r.x+29, r.y+3); A[n].dir = side; n++
    else if node.nbr.id == 26:                                 // Monastery Gate
      A[n] = (r.x+27, r.y+13), dir 1; n++
  for x in 0..cw−1: for y in 0..ch−1:                          // columns outer
    d = defgrid(x, y); f = (cell(x, y) >> 16) & 0xF; dir = 4
    d 4 & f 3 → 3;  d 5 & f 3 → 0;  d 6 & f 3 → 1;  d 7 & f 3 → 2      // the seam openings
    d 24 → 1;  d 25 → 0;  d 28 & f 1 & x == cw − 2 → 2;  d 51 or 52 → (f ≠ 0)
    if dir ≠ 4: A[n++] = (L.x + 3 + 8x, L.y + 3 + 8y, dir)
  for i < n: Bp[i] = Snap(A[i])
  // fn:sub_00680CC0_A1PathSnap@0x00680CC0: rx = p.x − L.x, ry = p.y − L.y (i32)
  //   dir 0: rx = (rx/8)·8 + 11;  1: ry = (ry/8)·8 + 11;  2: rx = (rx/8)·8 − 5;  3: ry = (ry/8)·8 − 5;  4: unchanged
  //   result (rx + L.x, ry + L.y, dir)
  ```
  (fn:sub_00680D70_A1PathEndpoints@0x00680D70, fn:sub_00680CC0_A1PathSnap@0x00680CC0, run:2026-10-15-drlg-outdoor)
- [C] **The hub** (`A1PathHub`, `0x00681000`).

  ```c
  (bx, by) = (O.flags & 0x10) ? BridgeFind(cw/2 − 1) : (−1, −1)   // first y in 1..cw−2 with def 28 and file 1
  if bx ≠ −1:
    X = L.x + 3 + 8·bx
    for i < n: D[i] = A[i].x > X ? (X + 8, L.y + 3 + 8·by, 0) : (X, L.y + 3 + 8·by, 2)
  else if n > 0:
    if n == 1: (cx, cy) = (cw/2, ch/2)
    else: cx = Σ(A[i].x − L.x) / (8n); cy = Σ(A[i].y − L.y) / (8n)        // i32 sums, one division
    for r in 0..7: for j in 0..3:                                          // r outer
      (hx, hy) = (cx + g_A1HubDx[j]·r, cy + g_A1HubDy[j]·r)               // j: W, S, N, E
      if 0 ≤ hx < cw and 0 ≤ hy < ch and OutCellFree(hx, hy): stop both loops
    // not found: (hx, hy) keep the last tried, r = 7, j = 3
    D[0] = (L.x + 3 + 8hx, L.y + 3 + 8hy, 4); D[i] = D[0] for every i > 0
  for i < n: C[i] = Snap(D[i])
  ```
  `g_A1HubDy` (`0x006F2800`, `i32[4]`) `0, +1, −1, 0`; `g_A1HubDx` (`0x006F2810`) `−1, 0, 0, +1`.
  (fn:sub_00681000_A1PathHub@0x00681000, fn:sub_0067FB90_A1BridgeFind@0x0067FB90, data:g_A1HubDy@0x006F2800,
  data:g_A1HubDx@0x006F2810, run:2026-10-15-drlg-outdoor)
- [C] **The search** (`A1PathSearch` `0x006817D0`, step `0x00681630`, backtrack `0x00681560`, open test `0x006815C0`;
  no draw). Start `s = Bp[i]` and target `t = C[i]`, both as cells `((p − L) / 8)`. `h(x, y) = min(a, b) + 2·max(a, b)`
  with `a = |x − t.x|`, `b = |y − t.y|`. Moves are 4-neighbour by `dir` (`g_A1SearchDx` `0x006F2854` `+1, 0, −1, 0`,
  `g_A1SearchDy` `0x006F2850` `0, +1, 0, −1`, `i8[4]`: dir 0 E, 1 S, 2 W, 3 N; **corrected 2026-11-10**: this line said
  `−1, 0, +1, 0` and "dir 0 W … 2 E", where the bytes are `01 00 FF 00`, § Plan 0064 (b)), and a move costs 2: the code's
  `x == nx || y == ny ? 2 : 3` cannot take 3 with these steps.

  ```c
  if |s.x − t.x| + |s.y − t.y| ≤ 1: path = [s, t]; return 1
  DirOf(p) = g_DirOctant[3·(5·dx' + dy' + 12)] / 2 & 3      // (dx, dy) = t − p; fn:sub_00678CF0_DirFromDelta@0x00678CF0:
  //   if |dx| ≥ 2|dy|: dy = dy < 0 ? −1 : dy & 1;  else if |dy| ≥ 2|dx|: dx = dx < 0 ? −1 : dx & 1
  //   then clamp each to −2..2 (dx = −1 from the second rule skips the clamp; it is in range)
  h0 = h(s); bound = h0 + h0/2; top = bound + 35
  do:
    pool = 1 node: root {f = h0, h = h0, g = 0, pos = s, tried = −1, row = 0, ptr = 0, dir = DirOf(s), parent 0, child 0}
    node = Step(root, bound); bound += 5
    if pool count > 899: return 0                              // exhausted: no road
    if node: path = node, node.parent, …, root; return 1      // head = target end
  while bound < top
  return 0

  Step: loop
    if node.pos == t: return node
    np = node.pos + step(node.dir)
    open = np == t || (np in 0..cw−1 × 0..ch−1 && !(cell(np) & 0x200) && np not on node's parent chain)
    if open && (f = h(np) + node.g + 2) ≤ bound:
      c = node.child, or a new pool node (900 → return 0) linked as node.child, c.parent = node
      td = DirOf(np); c.row = (node.dir − td) & 3; c.ptr = 0
      c = {f, h(np), node.g + 2, np, tried 0, dir = (g_A1SearchTurns[4·c.row] + td) & 3}; node = c; continue
    node = Backtrack(node); if node == 0: return 0
  Backtrack(n):
    if n.tried < 4: n.ptr++; n.dir = (g_A1SearchTurns[4·n.row + n.ptr] + n.dir) & 3
    n.tried++
    while n.tried == 3:
      if n == root: return 0
      n = n.parent; n.ptr++; n.dir = (g_A1SearchTurns[4·n.row + n.ptr] + n.dir) & 3; n.tried++
    return n
  ```
  `g_A1SearchTurns` (`0x006F2840`, `u8[4][4]`, increments added to `dir`): row 0 `0 1 2 3`, row 1 `0 1 1 1`, row 2 `3 2 1
  2`, row 3 `0 3 2 1`. So the root (tried −1) tries `d, d+1, d+3, d+2`, and a child of row r tries three directions:
  row 0 `td, td+1, td+3`; row 1 `td, td+1, td+2`; row 2 `td+3, td+1, td+2`; row 3 `td, td+3, td+1` (mod 4). The root's
  `ptr` reaches 4 only after its last try. `g_DirOctant` (`0x006F1518`, `i32[25][3]`; only column 0 is read here) by
  `5·dx' + dy' + 12` = 0…24: `5 4 4 4 3 | 6 5 4 3 2 | 6 6 6 2 2 | 6 7 0 1 2 | 7 0 0 0 1` (rows dx' −2…+2, dy' −2…+2
  within). The road marks every cell of the path `0x80` (`GridPointsOr`, cells in the grid only).
  (fn:sub_006817D0_A1PathSearch@0x006817D0, fn:sub_00681630_A1PathSearchStep@0x00681630,
  fn:sub_00681560_A1PathBacktrack@0x00681560, fn:sub_006815C0_A1PathCellOpen@0x006815C0,
  fn:sub_00678CF0_DirFromDelta@0x00678CF0, fn:sub_00678B80_DirOctantIndex@0x00678B80, data:g_A1SearchTurns@0x006F2840,
  data:g_A1SearchDx@0x006F2854, data:g_A1SearchDy@0x006F2850, data:g_DirOctant@0x006F1518, run:2026-10-15-drlg-outdoor: every road cell of every Act I window matches, `ODG`)
- [C] **The jitter** (`A1PathJitter`, `0x00681240`, after a found path). Its level-seed draws: 1 + 2 per interior vertex,
  checked one by one (`ODD`). The point values, read only by the room prepare (16.4), are reproduced through the road
  tiles of every logged Act I out room (the 2026-10-15 addendum to run:2026-10-15-drlg-outdoor).

  ```c
  r = step() & 3                                            // always, before the list test
  P = the path list (head = target end, cells), or none → return
  if D[i].dir ≠ 4: prepend a vertex at (D[i].x, D[i].y)    // a bridge hub: its raw point
  head (the target cell) = (C[i].x, C[i].y)
  for each vertex v after the head that has a successor:     // the interior cells, target → start
    s1 = step(); s2 = step()
    v.x = L.x + 8·v.x + 3 + ((s1 & 1) + 2)·g_A1JitterDx[r]
    v.y = L.y + 8·v.y + 3 + ((s2 & 1) + 2)·g_A1JitterDy[r]
    r = (r + 1) & 3
  last vertex = (Bp[i].x, Bp[i].y); append a vertex at (A[i].x, A[i].y)
  ```
  `g_A1JitterDx` (`0x006F2820`, `i32[4]`) `+1, 0, −1, 0`; `g_A1JitterDy` (`0x006F2830`) `0, +1, 0, −1`: each interior point
  moves 2 or 3 tiles along one axis, the axis rotating E, S, W, N. The trivial path `[s, t]` has no interior vertex. The
  polyline (level tiles) is stored at `O+0x68 + 4i`. (fn:sub_00681240_A1PathJitter@0x00681240,
  fn:sub_00681420_A1Paths@0x00681420, data:g_A1JitterDx@0x006F2820, data:g_A1JitterDy@0x006F2830, run:2026-10-15-drlg-outdoor)

#### 16.4 Room prepare of an out room (`0x0067D2D0`) and the road tiles

- [C] **The grids before the first `LvlSub` pass.** For room `R` (tile rect `R+0x34..+0x40`, `w = h = 8`) and its
  OutRoom `OR = R+0x20` (fn:sub_0067D2D0_OutRoomGridPrepare@0x0067D2D0):

  ```c
  // fn:sub_0067D2D0_OutRoomGridPrepare@0x0067D2D0, up to 0x0067D3BC (no draw)
  GridAlloc(OR+0x00, w+1, h+1); GridAlloc(OR+0x14, w+1, h+1); GridAlloc(OR+0x28, w+1, h+1)   // orientation, wall, floor: zeroed u32
  for y in 0..7: for x in 0..7: floor(x, y) = 0x40002          // GridCellOp op 3 (set); row 8 and column 8 stay 0
  if DRLG_ActFromLevelId(L.id) == 0: OutRoomRoadGrid(L, R)
  // then RoomTileAlloc, the SubWaypoint / SubShrine / SubType passes and the theme fill of drlg/0002
  ```
  `g_GridOps` (`0x00749BAC`): op 0 or, 1 and, 2 xor, 3 set, 4 no-op, 5 and-not. The theme fill skips cells with
  `& 0x3F0FF80`, so it adds its value to the `0x40002` cells and to row/column 8, not to road cells (`0x80`).
  (fn:sub_0067D2D0_OutRoomGridPrepare@0x0067D2D0, fn:sub_0067CB80_GridAlloc@0x0067CB80, data:g_GridOps@0x00749BAC, run:2026-10-15-drlg-outdoor)
- [C] **`OutRoomRoadGrid`** (`0x00680C80`, `ECX` level, `EDX` room).

  ```c
  G = GridAlloc(OR+0x3C, w+3, h+3)                              // zeroed; G(X, Y) ↔ tile (R.x − 1 + X, R.y − 1 + Y)
  // fn:sub_00680A70_RoadRasterize@0x00680A70: rect = {R.x − 1, R.y − 1, w + 3, h + 3}
  for i in 0..O.+0x260 − 1: for each segment p → p.next of polyline i: GridLineOp(G, p, rect, value 1, op or, width 2)
  // fn:sub_00680B10_RoadCodes@0x00680B10
  for X in 1..w+1: for Y in h+1 down to 1:                      // columns outer, rows bottom-up (a sliding 3×3 window)
    if G(X, Y) == 0: continue
    m = [G(X+1,Y−1)]<<7 | [G(X+1,Y)]<<6 | [G(X+1,Y+1)]<<5 | [G(X,Y−1)]<<4 | [G(X,Y+1)]<<3 | [G(X−1,Y−1)]<<2 | [G(X−1,Y)]<<1 | [G(X−1,Y+1)]
    if m ≠ 0 and (b = g_RoadCodes[m]) ≠ 0: floor(X − 1, Y − 1) = b << 8 | 0x82      // op 3 (set)
  ```
  `[ ]` is 1 for a non-zero cell. Bits, as the neighbour of the centre: 7 NE, 6 E, 5 SE, 4 N, 3 S, 2 NW, 1 W, 0 SW.
  (fn:sub_00680C80_OutRoomRoadGrid@0x00680C80, fn:sub_00680A70_RoadRasterize@0x00680A70,
  fn:sub_00680B10_RoadCodes@0x00680B10, fn:sub_006809C0_Road3x3Load@0x006809C0, run:2026-10-15-drlg-outdoor)
- [C] **`GridLineOp`** (`0x0067C8E0`; `ECX` grid, `EDX` vertex `p` (the segment is `p → p.next`), stack: rect, value, op,
  width `n`). It settles the arguments § Open questions left open.

  ```c
  (x, y) = p; dx = p.next.x − x; dy = p.next.y − y; sx = dx < 0 ? −1 : 1; sy = dy < 0 ? −1 : 1
  ax = |dx|; ay = |dy|; err = 0
  Put(px, py) = if px ≥ rect.x && py ≥ rect.y && px < rect.x + rect.w && py < rect.y + rect.h: op(G(px − rect.x, py − rect.y), value)
  if ax < ay:                                                  // y-major: the width runs along +x
    for k < n: Put(x + k, y)
    repeat ay: y += sy; err += ax; if err > ay: { x += sx; err −= ay }; for k < n: Put(x + k, y)
  else:                                                        // x-major: the width runs along +y
    for k < n: Put(x, y + k)
    repeat ax: x += sx; err += ay; if err > ax: { y += sy; err −= ax }; for k < n: Put(x, y + k)
  ```
  Both ends are drawn; the minor step happens when the error exceeds the major length (not half of it).
  (fn:sub_0067C8E0_GridLineOp@0x0067C8E0, fn:sub_0066B980_RectContains@0x0066B980, run:2026-10-15-drlg-outdoor)
- [C] **`g_RoadCodes`** (`0x006F2700`, `u8[256]`, by the mask `m`; 0 writes nothing):

  | m | codes |
  |---|---|
  | 0–15 | 0 0 16 16 0 0 16 16 14 14 6 19 14 14 6 19 |
  | 16–31 | 15 15 5 5 15 15 21 21 8 8 10 38 8 8 40 20 |
  | 32–47 | as 0–15 |
  | 48–63 | as 16–31 |
  | 64–79 | 13 13 7 7 13 13 13 7 4 4 11 37 4 4 11 43 |
  | 80–95 | 3 3 12 12 3 3 39 39 9 9 2 43 9 9 44 26 |
  | 96–111 | 13 13 7 7 13 13 13 7 23 23 41 17 23 23 41 17 |
  | 112–127 | 3 3 12 12 3 3 39 39 42 42 46 42 42 42 33 31 |
  | 128–143 | as 0–15 |
  | 144–159 | 15 15 5 5 15 15 21 21 8 8 10 38 8 8 35 20 |
  | 160–175 | as 0–15 |
  | 176–191 | as 16–31 |
  | 192–207 | 13 13 7 7 13 13 13 7 4 4 11 37 4 4 11 37 |
  | 208–223 | 18 18 35 35 18 18 22 22 36 36 45 34 36 36 28 29 |
  | 224–239 | as 96–111 |
  | 240–255 | 18 18 35 35 18 18 22 22 24 24 25 32 24 24 30 1 |

  (data:g_RoadCodes@0x006F2700, fn:sub_00680B10_RoadCodes@0x00680B10, run:2026-10-15-drlg-outdoor)
- [C] **The check** (architect ruling 2026-10-15; the 2026-10-15 addendum to run:2026-10-15-drlg-outdoor): `drlg.py gen` keeps
  each road's jittered polyline and, in the 38 logs under `workspace/logs/` that carry both an `OD0` line and roomk `LSUB`
  lines (`collision-*`, `monspawn-*`, `monspecial-*`, `monstats-*`, `objects-*`), predicts the three grids above for the
  first `LvlSub` pass of every type-1 room from the latest outdoor model of its level. All 2712 rooms (Acts I, II, III and
  V; 744 with road tiles) match cell for cell: 352204 checks, 0 mismatches.
  (fn:sub_0067D2D0_OutRoomGridPrepare@0x0067D2D0, fn:sub_00680C80_OutRoomRoadGrid@0x00680C80)

#### 16.5 Act II

- [C] **Town transition** (`0x0067F560`, level 41): the first adjacency node whose neighbour is level 40 (Lut Gholein);
  side 3 → `Place(0, ch − 1, 363, −1)`, any other side → `Place(cw − 1, 0, 362, −1)`; no node → nothing. Pad and sides do
  not apply (a direct `OutPresetPlace`, no fit test). (fn:sub_0067F560_OutA2TownTransition@0x0067F560,
  run:2026-10-15-drlg-outdoor)
- [C] **Special area** (`0x0067F670`): `Def` by level, 41 and 42 → 388, 43 → 390, 44 → 412, 45 → 389 (jump table
  `0x0067F6D0`), then `PlaceRandom(Def, file −1, pad 0, sides 0xF)`. Any other level, or a failed placement, raises error
  string 0xAA and exits (`0x00681E09(−1)`). (fn:sub_0067F670_OutA2SpecialArea@0x0067F670, run:2026-10-15-drlg-outdoor)
- [C] **Cliff layouts** (`g_A2CliffLayouts`, `0x006F2390`–`0x006F260F`, `i32[8][5][4]` `{Def, file, x, y}`, 0x50 bytes per
  layout): `k = step() & 7`, then the five pieces in row order, each `Place(x, y, Def, file)` (no fit test); file −1 (shown
  as `·`) takes the rotation. Entry `Def/file@(x, y)`:

  | k | pieces in placing order |
  |---|---|
  | 0 | 376/1@(0,4), 378/·@(2,4), 377/·@(4,4), 377/·@(6,4), 376/2@(8,4) |
  | 1 | 376/1@(0,4), 377/·@(2,4), 378/·@(4,4), 377/·@(6,4), 376/2@(8,4) |
  | 2 | 376/1@(0,4), 377/·@(2,4), 377/·@(4,4), 378/·@(6,4), 376/2@(8,4) |
  | 3 | 376/2@(8,4), 377/·@(6,4), 382/·@(4,4), 381/·@(4,6), 379/2@(4,8) |
  | 4 | 376/2@(8,4), 378/·@(6,4), 382/·@(4,4), 380/·@(4,6), 379/2@(4,8) |
  | 5 | 379/1@(4,0), 381/·@(4,2), 380/·@(4,4), 380/·@(4,6), 379/2@(4,8) |
  | 6 | 379/1@(4,0), 380/·@(4,2), 381/·@(4,4), 380/·@(4,6), 379/2@(4,8) |
  | 7 | 379/1@(4,0), 380/·@(4,2), 380/·@(4,4), 381/·@(4,6), 379/2@(4,8) |

  (data:g_A2CliffLayouts@0x006F2390, fn:sub_0067F5C0_OutA2Cliff@0x0067F5C0, run:2026-10-15-drlg-outdoor: all eight)
- [C] **King Tomb cliff** (`g_A2KingTombCliff`, `0x006F2610`–`0x006F269F`, `i32[9][4]`, same layout): `384/0@(8,0)`,
  `383/2@(6,0)`, `383/1@(4,0)`, `383/0@(2,0)`, `387/0@(0,0)`, `385/0@(0,2)`, `385/1@(0,4)`, `385/2@(0,6)`, `386/0@(0,8)`;
  then `Place(4, 4, 394, −1)`. No entry passes −1, so the cliff makes no draw; 394's first use draws one.
  (data:g_A2KingTombCliff@0x006F2610, fn:sub_0067F8D0_OutA2KingTombCliff@0x0067F8D0, run:2026-10-15-drlg-outdoor)

#### 16.6 Act III

- [C] **`JungleRectRel`** (`0x006777D0`; `ESI` h, `EDI` w, parent rect, direction d; out `{x, y, w, h, d}` at `EBX`):
  `(dx, dy)` = d 0: `(0, −h)`; d 1: `(−w, q1)`; d 2: `(+w, q1)`; d 3: `(−w, q2)`; d 4: `(+w, q2)`, with
  `q1 = ((hi32(h·0x55555555) − h) >> 1)` plus its sign bit (the code's `−h/3`), and `q2 = (−2h)/3` (signed, magic
  `0x55555556`). For the one size used, h = 192 (`Levels` 76 `SizeY` in every difficulty): `q1 = −64`, `q2 = −128`. The
  rect is the parent's plus `(dx, dy)`. (fn:sub_006777D0_JungleRectRel@0x006777D0, run:2026-10-15-drlg-outdoor)
- [C] **The jungle layout** (`0x00677880`, on the act seed `A`; `W, H` = `Levels` 76 `SizeX/Y[diff]` = 64, 192;
  `nx = W/32 = 2`, `ny = H/32 = 6`; town `T` = level 75's rect).

  ```c
  rec[0] = {T.x, T.y − H, W, H, d 0, no parent}; n = 1
  minx = T.x; miny = T.y − H; maxx = T.x + W; maxy = T.y
  while n < 3:
    k = Range(A, n); d = step(A) % 5 (u32)                    // 0x00677966, 0x0067799A
    R = JungleRectRel(rec[k], W, H, d)
    if R overlaps any rec (RectGapTest(·, R, 0) == 0): continue // both gaps negative; new k and d
    rec[k].kids += R (more than 3 → fatal 0x63E); rec[n++] = R
    minx = min(minx, R.x); miny = min(miny, R.y); maxx = max(maxx, R.x + R.w)
  (maxx − minx) % 32 or (maxy − miny) % 32 → fatal 0x64D / 0x64E
  gw = (maxx − minx)/32 + 2; gh = (maxy − miny)/32 + 2        // 32-tile cells with a 1-cell margin
  restart:                                                      // also the target of the clearing test below
  owner, order, marks, res = 0 on all gw × gh cells
  for j in 0..2 (creation order): R = rec[j]
    cx0 = (R.x − minx)/32 + 1; cy0 = (R.y − miny)/32 + 1; bottom = cy0 + ny − 1
    s = j == 0 ? step(A) & 1 : (R.d odd ? 1 : 0)              // 0x00677C43: the entry column, 0 left 1 right
    retry:
      R's nx × ny cells: owner = j + 1, order = marks = res = 0
      col = cx0 + s                                             // s as the previous try left it
      if j ≠ 0: marks(col, bottom) = 1; marks(col + (s ? −1 : +1), bottom) = 2
      for K in R.kids (attach order): marks = 1 at d 0 (cx0, cy0), 1 (cx0, cy0+3), 2 (cx0+1, cy0+3), 3 (cx0, cy0+1), 4 (cx0+1, cy0+1)
      cnt = (j ≠ 0); run = 0; row = bottom; num = 100·(j + 1)
      while row ≥ cy0:
        order(col, row) = num++
        if run ≠ 0 and row ≠ cy0 and step(A) % 3 == 0:       // 0x00677E4F; no draw on the first and the top row
          run = 0; col += s ? −1 : +1; s ^= 1                    // a sideways move, same row
        else:
          run++; o = (col + (s ? −1 : +1), row)                  // the other column
          if run > 1 and row > 1 and marks(o) == 0: marks(o) = 2; cnt++   // a dead-end candidate (row is absolute)
          row−−
      if cnt < 2: goto retry
    while cnt > 3:                                               // trim
      t = Range(A, cnt)                                          // 0x00677F1C
      the t-th (0-based) cell of R with marks 2, rows outer then columns: marks = 0; cnt−−
  // exit masks: W 1, E 2, S 4, N 8; neighbour order U (N), D (S), Rt (E), Lf (W)
  for every cell c, rows outer, columns inner:
    m = 0
    if marks(c) == 1:                                            // a link to a child or the parent
      best = INT_MAX
      U: order ≠ 0, order < best, same owner → m = 8, best = order;  D: … → m = 4, best;  Rt: … → m = 2, best;  Lf: … → m = 1
      the chosen neighbour gets the opposite bit in res (8 → U |= 4, 4 → D |= 8, 2 → Rt |= 1, 1 → Lf |= 2)
      each neighbour with marks 1 and another owner: m |= its bit
    if order(c) ≠ 0: each neighbour with |order(c) − order(n)| == 1: m |= its bit
    res(c) |= m
  // clearings: one draw per grid cell, margin included
  for every cell c, rows outer, columns inner:
    r = step(A) & 3                                              // 0x006782AA
    v = res(c); zero = v == 0
    if marks(c) == 2:
      nb = (U, D, Rt, Lf), bit = (0x80, 0x40, 0x20, 0x10)
      first q in (i + r) & 3, i = 0..3, with owner(nb[q]) == owner(c) and 0 < res(nb[q]) < 15: v |= bit[q]
      if v == 0: goto restart                                    // a candidate with no path cell beside it
      if zero:
        first q (same rotation) with owner(nb[q]) ≠ owner(c) and marks(nb[q]) == 2: v |= bit[q]; found
        third = (step(A) & 1) and not found                      // 0x006784AE, drawn always here
        r = step(A) & 3                                          // 0x006784D9, drawn always here
        if third: first q in (i + r) & 3 with 0 < res(nb[q]) < 15 and !(v & bit[q]): v |= bit[q]
      v & 0x80 → res(U) |= 0x40; 0x40 → res(D) |= 0x80; 0x20 → res(Rt) |= 0x10; 0x10 → res(Lf) |= 0x20
      marks(c) = 0
    res(c) |= v
  // Defs (0x00678660…)
  for every cell: v = res; low = v & 15
    low == 0: Def = v ≥ 16 ? g_JungleClearingDefs[v >> 4] : 0 (0 for v ≥ 16 → fatal 0x799)
    low ≠ 0 and v < 16: Def = 529 + low                          // 530–544
    low ≠ 0 and v ≥ 16: d = low; for (b, col) in (0x10, 0), (0x20, 1), (0x40, 2), (0x80, 3): if v & b: d = g_JungleSideDefs[4d + col]
                        d == 0 → fatal 0x78C; Def = d
  R.defs = R's cells, rows outer (nx·ny); R.clr = count of Defs > 574
  bubble-sort rec by y descending (stable) → levels 76, 77, 78; L.+0x1BC = defs, L.+0x1B8 = clr
  ```
  The side lookup has no bound: a second side bit would index row `d` ≥ 545. The model stops on that case as fatal; it
  never happened (every `LNKS` list and Act III window of the run matches). (fn:sub_00677880_JungleLayout@0x00677880,
  data:g_JungleSideDefs@0x006F13F0, data:g_JungleClearingDefs@0x006F13BC, run:2026-10-11-seed-tree,
  run:2026-10-15-drlg-outdoor)
- [C] **`g_JungleSideDefs`** (`0x006F13F0`–`0x006F14EF`, `i32[16][4]`, row = path exit mask, column = the clearing side
  W 0x10, E 0x20, S 0x40, N 0x80):

  | mask | W | E | S | N | | mask | W | E | S | N |
  |---|---|---|---|---|---|---|---|---|---|---|
  | 1 W | 0 | 545 | 546 | 547 | | 8 N | 561 | 562 | 563 | 0 |
  | 2 E | 548 | 0 | 549 | 550 | | 9 N+W | 0 | 564 | 565 | 0 |
  | 3 E+W | 0 | 0 | 551 | 552 | | 10 N+E | 566 | 0 | 567 | 0 |
  | 4 S | 553 | 554 | 0 | 555 | | 11 N+E+W | 0 | 0 | 568 | 0 |
  | 5 S+W | 0 | 556 | 0 | 557 | | 12 N+S | 569 | 570 | 0 | 0 |
  | 6 S+E | 558 | 0 | 0 | 559 | | 13 N+S+W | 0 | 571 | 0 | 0 |
  | 7 S+E+W | 0 | 0 | 0 | 560 | | 14 N+S+E | 572 | 0 | 0 | 0 |

  Rows 0 and 15 are all 0. (data:g_JungleSideDefs@0x006F13F0, run:2026-10-15-drlg-outdoor)
- [C] **`g_JungleClearingDefs`** (read as `[0x006F13BC + 4·(v >> 4)]`, `i32`; `v >> 4` is the clearing's own sides, W 1,
  E 2, S 4, N 8): 1 → 575, 2 → 576, 3 → 577, 4 → 578, 5 → 579, 6 → 580, 7 → 0, 8 → 581, 9 → 582, 10 → 583, 11 → 0,
  12 → 584. Entry 0 is `LinkOutdoorFlags`' last flag (never read: `v ≥ 16`), and entries 13–15 are `g_JungleSideDefs`
  row 0. Entries 7, 11 and 13–15 are 0, so a clearing with three or four sides is fatal (0x799). (data:g_JungleClearingDefs@0x006F13BC, run:2026-10-15-drlg-outdoor)
- [C] **`OutJungleCells`' tables** (§ 10): the clearing family offset is read as `[0x006F2240 + 4·L.id]`, so its data are
  `0x006F2370`–`0x006F237B`, `i32[3]` by level 76, 77, 78: `0, 10, 20`. The permutation `g_JungleClearingPerm`
  (`0x006F2328`–`0x006F236F`, `i32[6][3]`, read as `[k + 3r]`): `0 1 2`, `1 0 2`, `0 2 1`, `1 2 0`, `2 0 1`, `2 1 0`;
  `r = Range(L.seed, clr == 3 ? 6 : 2)` picks the row and `k` counts the clearings in placing order (more than 3 → fatal
  0x47). Head 573 on level 76's last row takes file `defs[nx·ny − 1] == 0` (1 if the last cell is empty), Tail 574 on
  level 78's row 0 takes `defs[1] == 0`; each skips two `defs` entries. (data:g_JungleClearingOff@0x006F2370,
  data:g_JungleClearingPerm@0x006F2328, fn:sub_0067E910_OutJungleCells@0x0067E910, run:2026-10-15-drlg-outdoor)
- [C] **`KurastStack`** (`0x00678910`, `param` = level 78, no draw): `acc = 0`; for id 79, 80, 81, 82, 83: `(w, h)` =
  `Levels[id]` `SizeX/SizeY[diff]`; `acc −= h`; rect = `(L78.x + L78.w/2 − w/2, L78.y + acc, w, h)` (each `/2` signed).
  (fn:sub_00678910_KurastStack@0x00678910, run:2026-10-15-drlg-outdoor)
- [C] **The Kurast rings** (all pieces file −1, no fit test; `b` = act `+0x474`; `mid = (cw − 1)/2`;
  fn:sub_0067EAD0_OutKurastRingSlums@0x0067EAD0, fn:sub_0067EC30_OutKurastRingBurbs@0x0067EC30,
  fn:sub_0067ED70_OutKurastRingMetro@0x0067ED70, run:2026-10-15-drlg-outdoor):

  ```c
  // 79 fn:sub_0067EAD0_OutKurastRingSlums@0x0067EAD0: gate = b ? 1 : cw − 2
  for x in 1..cw−2: Place(x, 0, 605 + 8·(x == gate))                        // north row, 613 = gate
  x = 1; while x < cw − 1: Place(x, ch − 1, 606 + 8·(x == mid)); x += 1 + (x == mid)   // 614 = 16-wide south gate
  for y in 1..ch−2: Place(cw − 1, y, 607); Place(0, y, 608)
  Place(0, 0, 610); Place(cw − 1, 0, 609); Place(0, ch − 1, 612); Place(cw − 1, ch − 1, 611)
  // 80 fn:sub_0067EC30_OutKurastRingBurbs@0x0067EC30: (ng, sg) = b ? (cw − 2, 1) : (1, cw − 2)
  for x in 1..cw−2: Place(x, 0, 619 + 8·(x == ng)); Place(x, ch − 1, 620 + 8·(x == sg))
  for y in 1..ch−2: Place(cw − 1, y, 621); Place(0, y, 622)
  Place(0, 0, 624); Place(cw − 1, 0, 623); Place(0, ch − 1, 626); Place(cw − 1, ch − 1, 625)
  // 81 fn:sub_0067ED70_OutKurastRingMetro@0x0067ED70: sg = b ? cw − 2 : 1
  x = 1; while x < cw − 1: Place(x, 0, 636 + 8·(x == mid)); x += 1 + (x == mid)
  for x in 1..cw−2: Place(x, ch − 1, 637 + 8·(x == sg))
  for y in 1..ch−2: Place(cw − 1, y, 638); Place(0, y, 639)
  Place(0, 0, 641); Place(cw − 1, 0, 640); Place(0, ch − 1, 643); Place(cw − 1, ch − 1, 642)
  ```
  Every first use of a ring `Def` draws its rotation, in this order. Level 82 has no ring. The rest of
  `OutKurastLevel` is § 10. (run:2026-10-15-drlg-outdoor)

#### 16.7 Act IV

- [C] **Mesa fills** (`0x0067E6A0`): `a = [0x006F22B0 + 4·(L.id − 104)]` and `p = [0x006F22A4 + 4·(L.id − 104)]`;
  `g_A4MesaBase` (`0x006F22B0`, `i32[3]`) `812, 817, 823` and `g_A4PitsBase` (`0x006F22A4`, `i32[3]`) `828, 832, 832` for
  levels 104, 105, 106 (the sequence is § 11). (data:g_A4MesaBase@0x006F22B0, data:g_A4PitsBase@0x006F22A4,
  fn:sub_0067E6A0_OutA4MesaFills@0x0067E6A0, run:2026-10-15-drlg-outdoor)
- [C] **Level 108's grid** (`g_A4DiabloGrid`, `0x006F22C0`–`0x006F2323`, `i32[25]`, `i` = 5·row + column, block
  `(3·column, 3·row)`): every entry is 836 except 861 at i 7, 858 at 11, 862 at 12, 859 at 13, 860 at 17 and 857 at 22.
  (data:g_A4DiabloGrid@0x006F22C0, fn:sub_0067E840_OutA4DiabloGrid@0x0067E840, run:2026-10-15-drlg-outdoor)

#### 16.8 Act V

- [C] **The Barricade ring** (`0x0067DCF0`; `s = 4 + (L.id == 117)`; all `& ~1` clear bit 0):

  ```c
  for v in the ring from its head, n = v.next: (dx, dy) = VertexDir(v); (dx2, dy2) = VertexDir(n)
    e = BorderEdgeDef(dx, dy, s)
    if !(v.flags & 2):
      (x, y) = (v.x & ~1, v.y & ~1)
      while (x, y) ≠ (n.x & ~1, n.y & ~1): x += 2dx; y += 2dy; Place(x, y, e, −1); cell(x, y) |= 1   // the anchor cell only
    if v.flags & 1:                                                  // any seam, preset or not
      gx = (max(v.x, n.x) − 4|dx|) & ~1; gy = (max(v.y, n.y) − 4|dy|) & ~1
      cell(gx, gy) |= 0x400; cell(gx + 2|dx|, gy + 2|dy|) |= 0x400    // two blocks, 4 cells before the far end
    c = BorderCornerDef(2dx, 2dy, 2dx2, 2dy2, s)
    if c: Place(n.x & ~1, n.y & ~1, c, −1); cell |= 1
  if L.id == 111: cell(cw − 2, ch − 4) |= 0x400; cell(cw − 2, ch − 3) |= 0x400
  ```
  (fn:sub_0067DCF0_BarricadeBorderRing@0x0067DCF0, fn:sub_0067D280_VertexDir@0x0067D280, run:2026-10-15-drlg-outdoor)
- [C] **The ravine** (`0x0067DEF0`; `o = 76` on level 117, else 0): from `(x, y) = (cw − 2, 0)` until `(x, y) == (0,
  ch − 2)`: `k = defgrid(x, y) − (881 + o)` (a ring piece, 0–11), `Place(x, y, 893 + o + k, −1)`, then `x += 2·dx[k]`,
  `y += 2·dy[k]` from `g_A5RavineStep`; then `Place(cw − 2, 0, 906 + o, −1)` and `Place(0, ch − 2, 905 + o, −1)`.
  `g_A5RavineStep` (`0x006F1FD8`–`0x006F2037`, `i32[12][2]` `{dx, dy}`, k = row of 16.1 minus 1): k 0 `(−1, 0)`, 1
  `(0, −1)`, 2 `(+1, 0)`, 3 `(0, +1)`, 4 `(0, −1)`, 5 `(+1, 0)`, 6 `(0, +1)`, 7 `(−1, 0)`, 8 `(−1, 0)`, 9 `(0, −1)`, 10
  `(+1, 0)`, 11 `(0, +1)`: each piece's outgoing direction. (data:g_A5RavineStep@0x006F1FD8,
  fn:sub_0067DEF0_BarricadeRavine@0x0067DEF0, run:2026-10-15-drlg-outdoor)
- [C] **Cave entrances** (`g_A5CaveEntries`, `0x006F1F9C`–`0x006F1FD7`, `i32[3][5]` `{level, file, far, defTall,
  defWide}`): `(112, 0, 0, 913, 914)`, `(117, 0, 1, 983, 984)`, `(117, 0, 0, 985, 986)`. For each row of the level: a wide
  level (`L.h < L.w`) gets `Place(far ? cw − 2 : 0, 2, defWide, file)`, a tall one `Place(2, far ? ch − 2 : 0, defTall,
  file)`; no fit test, no draw. (data:g_A5CaveEntries@0x006F1F9C, fn:sub_0067DA70_BarricadeCaveEntries@0x0067DA70,
  run:2026-10-15-drlg-outdoor)
- [C] **The stamp `Def` map** (`g_A5SubDefMap`, `0x006F2038`–`0x006F20FF`, `i32[10][5]` `{main, subLo, subHi, defDirt,
  defSnow}`): for a DS1 wall cell `(main = (W >> 20) & 0x3F, sub = (W >> 8) & 0xFF)` with main 48 or 49, the first row with
  `main` and `subLo ≤ sub ≤ subHi` gives `(L.id == 117 ? defSnow : defDirt) − subLo + sub`; no row, or another main,
  raises a fatal error. Rows: `49, 1–16 → 915` (915–930), `49, 31–46 → 915`, `48, 1 → 883`, `48, 2–3 → 881` (881–882),
  `48, 4 → 884`, `48, 5 → 895`, `48, 6–7 → 893` (893–894), `48, 8 → 896`, `48, 30 → 0`, `48, 31 → −5` (the wildcard);
  the snow column is the dirt one + 72 for main 49 and + 76 for main 48 (`987, 987, 959, 957, 960, 971, 969, 972, 0, −5`).
  (data:g_A5SubDefMap@0x006F2038, fn:sub_0067E000_BarricadeSubDefMap@0x0067E000, run:2026-10-15-drlg-outdoor)
- [C] **The placement table** (`g_A5PlaceTable`, `0x006F2100`–`0x006F22A3`, `i32[15][7]` `{level, defTall, defWide,
  file, unused, count, required}`; column 4 is not read by `0x0067E160`). For each row of the level, in table order:
  `Def = L.w < L.h ? defTall : defWide`; `count` × `PlaceRandom(Def, file, pad 0, sides 0xF)`; if `count ≤ 0` or the last
  call failed, and `required`, error 0x219 and exit.

  | Level | rows `defTall/defWide file ×count` (required ✓) |
  |---|---|
  | 111 | 955/956 0 ×1 ✓; 944/947 · ×1; 942/945 · ×4; 943/946 · ×4 |
  | 112 | 955/956 0 ×1 ✓; 953/953 · ×1 ✓; 941 · ×1; 939 · ×1; 940 · ×5 |
  | 117 | 955/956 1 ×1 ✓; 954/954 · ×1 ✓; 948 · ×4; 949 · ×4; 950 · ×4; 951 · ×3 |

  Table order is 111, 112, 117 portals (rows 0–2), the waypoints of 112 and 117 (3–4), then 111, 112 and 117 fills (5–14);
  `·` is file −1. The unused column holds 25, 25, 25, 25, 25, 10, 20, 20, 10, 8, 15, 9, 9, 9, 5.
  (data:g_A5PlaceTable@0x006F2100, fn:sub_0067E160_BarricadeTablePlace@0x0067E160, run:2026-10-15-drlg-outdoor)

#### 16.9 Checked against the model

- [C] Every value above that `tools/drlg.py` reads equals the table it reads (`load_outdoor`, `load_links`), and every step
  above that the model runs is the model's step; `gen` on the 11 logs of run:2026-10-15-drlg-outdoor still gives 572211
  checks, 0 mismatches. No model edit was needed. (run:2026-10-15-drlg-outdoor)
- Differences between this reading and the model, none of which changes a modelled result:
  - The road search's cost is always 2 (§ 8 said "3 per turn"; corrected there). The model keeps the code's dead `3`.
  - The model hard-codes the Mesa bases, the Kurast ring `Def`s, the Act II fill lists and Travincal; they equal the code's
    immediates and tables.
  - The model reads the clearing offset table at `0x006F2240` with the level id as index, as the code does; the data are
    the three entries at `0x006F2370`.
  - The model raises `Fatal` on a second jungle side bit, where the code would read past `g_JungleSideDefs`; and in
    `outdoor_flags` it passes −1 for `B.dir[i + 1]` past entry 14, where the code reads the next slot. Neither case
    occurs on the stock tables.
  - The jitter points and the room-prepare grids (16.3, 16.4) were added to the model on 2026-10-15 (architect ruling);
    every earlier count is unchanged.

## Phase 1b verdicts

Compared on 2026-10-14, after the blind reading above was written. Sources are in `docs/sources.md`
(`maxroll-d2r-map-reading`, `fandom-d2-act-areas`); the searches made are listed there. Both sources describe Diablo II:
Resurrected and give observations of play, not mechanics. No source covers the generator's draws, the border stamps or the
cell grid. One source category was excluded: a search result named a code repository (a modern DRLG reimplementation),
which ADR-0001 rules out, and it was not opened.

- [L] src:maxroll-d2r-map-reading: Spider Forest (and Great Marsh) use "a 2x6 Map tile grid". **held**
  Detail: each jungle is `Levels` 76's 64×192, a 2×6 grid of 32×32 `Jungle` records (§ 10).
- [L] src:maxroll-d2r-map-reading: in the jungles "a River connects all Map tiles"; Flayer Jungle's exit is "on Map tile
  grid 6". **held with refinement**
  Detail: the jungle layout walks one path per jungle from the bottom row to the top (§ 10). The exit masks follow that path,
  and level 78's `Tail` 574 sits on its top row. The path's graphics (a river) are DS1 content, not checked.
- [L] src:maxroll-d2r-map-reading: in Stony Field the Cairn Stones are "always located next to the path". **held**
  Detail: `Near(160)` is `PlaceNear`, which tries the 8 neighbours of road cells (`0x80`) first (§ 5, § 8).
- [L] src:maxroll-d2r-map-reading: in Dark Wood "a path directly connects the Entrance with the Exit". **held with refinement**
  Detail: Act I roads join every endpoint (seam openings, caves, the town) to a shared hub near their centroid, or to the
  middle bridge; with two endpoints that is one road from entrance to exit (§ 8).
- [L] src:maxroll-d2r-map-reading: Dry Hills and Far Oasis are split by "a rock face with a staircase". **held**
  Detail: one of 8 cliff layouts, each with one path piece (378 or 381), runs across the level (§ 9).
- [L] src:maxroll-d2r-map-reading: Blood Moor has "a rectangular border". **held with refinement**
  Detail: Blood Moor is 56×96 or 96×56 by its link pick, not square like the other Act I levels (§ 8).
- [L] src:maxroll-d2r-map-reading: the edges of entrances and exits (Cold Plains, Black Marsh, Tamoe Highland, Rocky Waste,
  Lost City). **not covered**
  Detail: they follow from the act link builder's sides ([drlg/0007](0007-warps.md)), not from the outdoor generators.
- [L] src:fandom-d2-act-areas: Bloody Foothills "have the same layout every time, and are a very linear area". **held**
  Detail: level 110 is 15 fixed strips with index 0 and no draw (§ 12).
- [L] src:fandom-d2-act-areas: Frigid Highlands holds "three groups of imprisoned" Barbarians. **held**
  Detail: `BarricadePrisons` places exactly 3 prisons, or stops the game (§ 12).
- [L] src:fandom-d2-act-areas: Frigid Highlands' waypoint is "right next to the area's entrance". **not covered**
  Detail: no outdoor code places a waypoint on level 111. The lead points at the `To Siege` preset (880) at the entrance;
  open question, backlog to the archivist.
- [L] src:fandom-d2-act-areas: Arreat Plateau has a waypoint and a portal to the Pit of Acheron. **held**
  Detail: the Act V table places the waypoint 953 and the Hell portal 955/956 on 112, both required (§ 12).
- [L] src:fandom-d2-act-areas: Spider Forest may connect to Great Marsh, Flayer Jungle or both; Great Marsh is sometimes the
  only route, sometimes a detour, sometimes a dead end. **held**
  Detail: jungles 2 and 3 each attach to a random existing jungle, so the three form a chain or a fork (§ 10).
- [L] src:fandom-d2-act-areas: Plains of Despair connects to the Outer Steppes "through a staircase". **not covered**
  Detail: the Mesa seam opening is index 3 of the border piece; what its DS1 shows is data.

## Boundary for Phase 2

- [I] The recommendation (model the whole outdoor window, `OD0`–`OD1` oracle removed) is done (§ 15). What stays outside:
  level 134 (not reachable, § 15; level 39 is reproduced in run:2026-10-15-cow-arcane). The road tiles (`OutRoomRoadGrid`) are made at the room prepare of drlg/0002,
  outside this window and with no draw; § 16.4 models them. (fn:sub_00675360_OutdoorLevelBuild@0x00675360, fn:sub_00680C80_OutRoomRoadGrid@0x00680C80)

## Plan 0038 batch S4a (2026-10-16)

Static batch S4a of [plan 0038](../../plans/done/0038-inferred-claims-sweep.md) (Phase 1), rows of
[inventory drlg-outdoor](../../plans/0038-inventory/drlg-outdoor.md). No new session. `tools/drlg.py gen` was re-run,
with counters added by `python3 -I tools/sweep_s4a.py <check>` (no checker changed), over the 11 logs of
run:2026-10-15-drlg-outdoor (522 outdoor windows, 0 mismatches), together with the gen-family logs of
run:2026-10-12-drlg-gen, run:2026-10-15-drlg-maze and run:2026-10-15-acts-3-5 where a row needs them. The addendum is
the 2026-10-16 entry under run:2026-10-15-drlg-outdoor in [experiments](experiments.md#run2026-10-15-drlg-outdoor).

Where a statement above is tagged inferred and this section raises it, the tag and the second source given here
are the current ones; the wording above is unchanged.

- [C] **Row 1 (`OutdoorLevelCreate`, no draw).** In all 2500 outdoor-level creations logged by LC0/LC1, the level seed
  after the create dispatch equals `Init(base + id)`. The record's size (0x268 bytes) rests on the read.
  `sweep_s4a.py lc1`. (fn:sub_00675320_OutdoorLevelCreate@0x00675320, run:2026-10-12-drlg-gen, run:2026-10-15-drlg-outdoor)
- [C] **Row 6 (no generator writes cell bits 20–25).** The final cell grid (ODG, `O+0x2C`) of all 528 windows logged with
  it (30 levels, 56 204 cells) has bits 20–25 clear, while 5772 grid0 cells carry a warp-slot bit `0x10 << k`. `sweep_s4a.py
  odg`. (fn:sub_00675770_OutSeamMark@0x00675770, run:2026-10-15-drlg-outdoor)
- [C] **Row 16 (no waypoint pass on 41, 45 and 46).** The model makes no waypoint pass on levels 41, 45 and 46, and it
  reproduces all 52 of their windows (20, 24 and 8), every level-seed step of the 44 that carry ODD lines included. A
  waypoint pass would draw. Level 134 and the fatal `SpecialArea` branch have no stock case (the inventory route
  splits them off). `sweep_s4a.py outroom`. (fn:sub_0067F980_OutdoorAct2@0x0067F980, fn:sub_0067F670_OutA2SpecialArea@0x0067F670,
  run:2026-10-15-drlg-outdoor)

Not raised:

- **Row 8 (`LevelAdjInsert` compares the head only while the list holds one node): shortfall.** The act link model makes
  177 inserts; 19 of them are into lists of two or more nodes. In 5 of those the new node sorts before the head, which the
  quirk skips. In all 5 the head lies on another side, and `ring_build` reads the list's order only within a side. The
  same run with a full compare instead gives 0 mismatches too, so no logged window tells the two readings apart. The
  claim stays `[I]`. `sweep_s4a.py adj`. (fn:sub_0066B720_LevelAdjInsert@0x0066B720)
- **Row 10 (`PlaceFar` visits row `oy` and column `ox` twice): reclassified to d-none.** The double visit is the first
  row and column seen again at the end of the scan, and the best cell is replaced only on a strictly greater distance.
  So the second visit can never change the result, ties included. Run with exclusive bounds, the 4 `PlaceFar` calls
  (level 2's cave) give 0 mismatches as well. Phase 3 may drop "which only matters for ties". (fn:sub_006744F0_OutPresetPlaceFar@0x006744F0)

## Plan 0038 batch S4b (2026-10-16)

Static batch S4b of [plan 0038](../../plans/done/0038-inferred-claims-sweep.md) (Phase 1), rows of [inventory drlg-outdoor](../../plans/0038-inventory/drlg-outdoor.md). No session was played. The second tool next to Ghidra is GNU objdump 2.47, walked by `tools/sweep_s4b.py` (recursive descent; see its docstring). The checks are rerunnable with `python3 -I tools/sweep_s4b.py <check>`. Where a statement above is tagged inferred and this section raises it, the tag and the second source given here are the current ones, and the wording above is unchanged.

- **Row 3** (spec L53) **raised.** [C] All 12 call sites of `PortalObjectCreate` (Ghidra and the raw scan agree) were
  traced to the level they pass (the 4th stack argument, tested at 0x0056D181). Seven pass constants: 1, 1, 38, 39, 46,
  121 and 121. Two pass the act's town (`0x0061AB70`), one passes 40, and `0x0054B830` is called only with 40, 75, 103,
  109 and 109. `0x005A9930` passes Missiles `+0x44` (`Param4`, [Missiles](../../tables/Missiles.md), noted 2026-10-20) from two missile functions, and that column holds 0, 38 or 128 in all
  684 records. None is in 133–136 (`sweep_s4b.py portal`). (fn:sub_0056D130_PortalObjectCreate@0x0056D130)
- **Row 5** (spec L194) **raised.** [C] Under `OutdoorLevelBuild` (543 functions, `OutdoorRoomsCreate` excluded), every
  operand at `+0x40` or `add reg, 0x40` is one of these: grid3's allocation before the act switch (0x006753E1), a
  LvlPrest `Files` read (0x00674380, 0x00674386, 0x00667490, 0x0067F502), or C runtime code. `OutdoorRoomsCreate` reads
  grid3 through the grid getter (0x00675201) and passes it on (`sweep_s4b.py grid3`). The def grid, grid0 and the cell
  grid are the ones the outdoor run reproduced. (fn:sub_00675360_OutdoorLevelBuild@0x00675360,
  fn:sub_006750F0_OutdoorRoomsCreate@0x006750F0, run:2026-10-15-drlg-outdoor)
- **Row 19** (spec L1290) **raised.** [C] There is no immediate 852–856 in the 543 functions under the generators. No
  16-bit value 852–856 lies within 0x800 bytes of any of the 342 data addresses they name, and the five records have
  `LevelId` 0, so no by-level lookup finds them. The `defs` grids of all 532 logged outdoor windows (30 levels, level 108
  20 times) hold none (`sweep_s4b.py defs`). Level 107, whose presets 852–854 are, is a maze. (fn:sub_0067E840_OutA4DiabloGrid@0x0067E840,
  run:2026-10-15-drlg-outdoor)

## Plan 0039 batch P1a (2026-10-16)

Row Q9 of [plan 0039](../../plans/done/0039-backlog-sweep-4.md).

- [I] **Adjacency node `+0xC` is written once, to 0.** The border-adjacency nodes (`O+0x264` lists) are made only by
  `sub_0066B790_LevelAdjAdd`, called from `LevelBorderAdj` (0x00677671, 0x0067770F). It allocates 0x18 bytes and writes
  `+0x00` the neighbour level, `+0x04` the side, `+0x08` the flag its caller computes (`neighbour+0x00 == 2`, the
  neighbour level's `DrlgType` is preset, 0x00677661), `+0x0C` = 0 (0x0066B7D5), `+0x10` = &neighbour rect (`+0x1C`) and
  `+0x14` the link, then inserts the node (`0x0066B720`). None of the list's readers (`SeamWarpFlag` 0x006740AE,
  0x006753FA, 0x0067558E, 0x0067F563, 0x00680D7D) or the insert writes `+0x0C`. So `SeamWarpFlag`'s `+0x0C` test
  (0x006740FB) always passes, as the model assumes. (fn:sub_0066B790_LevelAdjAdd@0x0066B790,
  fn:sub_00677680_LevelBorderAdj@0x00677680, fn:sub_00674040_SeamWarpFlag@0x00674040)
- [I] **The five functions with no caller are dead code.** `0x0067F7A0`, `0x0067DB00`, `0x00675DE0`, `0x00675EB0` and
  `0x00675F80` have no reference in Ghidra, no `call`/`jmp`/`jcc` to them in a linear disassembly of the whole `.text`,
  and their addresses do not occur as a 32-bit value anywhere in the file (so no pointer table holds them).
  (fn:sub_0067F7A0_OutA2OasisPair@0x0067F7A0, fn:sub_0067DB00_GateIfOpen@0x0067DB00,
  fn:sub_00675DE0_RectBesideA@0x00675DE0, fn:sub_00675EB0_RectBesideB@0x00675EB0, fn:sub_00675F80_RectBeside8@0x00675F80)

## Plan 0038 batch H5e (run:2026-10-16-sweep-mazes)

Batch H5e, record [experiments.md § run:2026-10-16-sweep-mazes](experiments.md#run2026-10-16-sweep-mazes); `python3 -I tools/sweep_h5e.py logs` (`tools/drlg.py gen` with counters; 153 567 checks, 0 mismatches over the six logs). Map seeds chosen offline with the outdoor model
(`python3 -I tools/sweep_h5e.py scan`, which runs `Act`, `act_links` and `Outdoor` with no log).

- [C] **`BridgeFind` on a non-square Blood Moor.** Every Blood Moor is 12×7 or 7×12 cells, and the ones with flag
  `0x10` are 12×7, so the row bound `cw − 1` = 11 runs past the 7 rows: the bridge (`Def` 28, file 1) always stands in a
  row the loop reaches first. Map seed 45: two windows (server and client copies), bridge hub and every road draw
  matched. The offline scan (map seeds 1–600, three difficulties): flag `0x10` in 564 of 1 800 Blood Moor windows, all 12×7. (fn:sub_0067FC20_A1BridgeFindMid@0x0067FC20,
  fn:sub_0067FB90_A1BridgeFind@0x0067FB90, run:2026-10-16-sweep-mazes)
- [C] **The cliff-cave scan, columns outer** (`r & 1` = 1): 6 windows on square 10×10 levels, rows outer 2, all matched.
  [I] Its swapped bounds would differ from the plain scan only on a non-square level. Among the Act I wilderness levels
  2–7 only the Blood Moor is non-square in cells (12×7 or 7×12 from the act layout, although its Levels `SizeX/Y` is
  80 like the others); 3–7 are 10×10 in every seed. The scan ran the cliff-cave scan 3 264 times, every time on a 10×10
  level, and flag `0x20` (a cliff run in the outline) was set only on levels 4, 5 and 6, never on the Blood Moor
  (1 800 windows here, and none in the development loop's seeds 1–2 999). That half has no stock observable (d-none),
  on this evidence; whether the Blood Moor's outline can set `0x20` at all is filed with the static reachability
  question (H5e review). If it can, the half returns to a-run. (fn:sub_00680200_A1RiverEastAndCave@0x00680200,
  run:2026-10-16-sweep-mazes)
- [C] **A failed road search.** Map seed 45, Black Marsh: one road whose IDA search returns none (2 windows); the
  remaining roads and their jitter draws match. (fn:sub_006817D0_A1PathSearch@0x006817D0, run:2026-10-16-sweep-mazes)
- [C] **The prisons' fallback scan** places prisons in Frigid Highlands for map seed 312 (2 windows, 2 prisons by
  scan in each), every draw matched. (fn:sub_0067E240_BarricadePrisons@0x0067E240, run:2026-10-16-sweep-mazes)
- Shortfall, still `[I]`: a vertex merge in `OutVertsToCells`, a waypoint pass with no free cell, roads with 5 or 6
  endpoints and an exhausted search pool. None in the six logs, and none in the offline scan of every outdoor level
  of all five acts (52 200 windows, map seeds 1–600 × three difficulties: 0 of each). They may be unreachable on stock data; that needs a static argument, not
  more seeds. (fn:sub_00675080_OutVertsToCells@0x00675080, run:2026-10-16-sweep-mazes)

### H5e review: static reachability (2026-10-17, `lane/rbs`)

The H5e review asked, for each branch the sweep never met, for a static argument that stock data cannot take it or the
condition a map seed must meet. Three of the five are answered here; (b) and (c) are not (backlog entry left open).

- [I] **(e) Flag `0x20` is never set on the Blood Moor.** `OutdoorAct1` skips `A1CliffMark` for levels 2, 3 and 17
  (`cmp $0x2` / `$0x3` / `$0x11` on `L+0x1D0`, 0x006807F3–0x00680806, then `call 0x00680070` at 0x0068080A only when
  none matched). `A1CliffMark`'s `orl $0x20,(%ecx)` at 0x00680170 is the only instruction in 0x00660000–0x0068FFFF
  that ORs the immediate `0x20` into a dword through a bare register (`objdump -d --no-show-raw-insn -j .text game.exe
  | grep -E '^\s+6[6-8][0-9a-f]{4}:\s+or[lbw]?\s+\$0x20,\(%e[a-z]{2}\)$'`: three lines; eight in all of `.text`. The
  other two in the range are word ORs, `orw $0x20,(%eax)` at 0x006689BC and 0x00668FC8, in the cube parsers
  `sub_00668600_CubeParseInput` and `CUBEMAIN_OutputTypeParse` on a cube record, not on `O`. *Corrected at the
  `lane/rbs` review:* the lane's pattern `or[lb]?` missed them and gave "one line; six". Not covered by the pattern:
  an OR with a displacement (11 with `$0x20` in the range, such as `orl $0x20,-0x4(%ecx)` at 0x006785FF on a grid
  cell) or from a register.) `LinkOutdoorFlags` ORs only `g_LinkOutdoorFlags` values (`0x4`, `0x8`, `0x10`, `0x80`,
  `0x100`, `0x200`, `0x400`; § 16). Between the skip and the test at 0x0068023B, `OutSeamMark`, `OutBorderBuild` and
  `OutBorderSubApply(0)` reach `O` only through its vertex list (`+0x64`) and grids (`+0x04`, `+0x2C`, `+0x54`) in
  their Ghidra C; their callees `OutPresetPlace`, `GridCellOp`, `GridSegmentOp`, `OutCornerFlood` and
  `BorderSubApplyType` are not followed (5). So the cliff-cave scan's non-square half has no stock case: **d-none**.
  (fn:sub_006807F0_OutdoorAct1@0x006807F0, fn:sub_00680070_A1CliffMark@0x00680070,
  fn:sub_00680200_A1RiverEastAndCave@0x00680200, data:g_LinkOutdoorFlags@0x006F1258)
- [I] **(d) The road search pool cannot be exhausted on stock levels.** A new pool node is taken only when the current
  node has no child yet (`piVar7[9] == 0` in `A1PathSearchStep`, 0x00681630; the count is `pool[0x2329]`, 900 → none),
  and a child is reused on every later visit, so the nodes in use are one chain: at most (depth reached + 1) per
  bound. A child costs `g + 2` and is kept only when `h + g ≤ bound`, so depth ≤ bound / 2. `A1PathSearch` runs the
  bounds `1.5·h0` (integer) up to `1.5·h0 + 30` in steps of 5 (stop when `bound ≥ h0 + h0/2 + 35`), with
  `h0 = min(a, b) + 2·max(a, b)` ≤ 3·max(a, b). `A1PathSearch` has one caller, `A1Paths` (0x00681454), and
  `A1Paths` one, `OutdoorAct1` at 0x0068086F under `2 ≤ id ≤ 7`, whose grids are at most 12 cells a side (10×10, or
  12×7 / 7×12 on the Blood Moor, H5e scan above), so `a, b ≤ 13` with the snapped endpoints, `h0 ≤ 39`, depth ≤ 44 and
  at most 45 nodes, against 900. The branch needs `h0` above about 1 170, i.e. a grid over 390 cells a side.
  **d-none.** (fn:sub_00681630_A1PathSearchStep@0x00681630, fn:sub_006817D0_A1PathSearch@0x006817D0,
  fn:sub_00681420_A1Paths@0x00681420)
- [I] **(a) A vertex merge in `OutVertsToCells` needs a seam exactly one cell long** (or a rect off the 8-tile grid).
  From § 3's ring build (inclusive coordinates), when every level and neighbour rect has `x`, `y`, `w`, `h` ≡ 0 mod 8,
  each vertex coordinate along an edge is a low bound (≡ 0 mod 8: `L.x`, `r.x`, …) or an inclusive high bound
  (≡ 7: `L.x + w − 1`, `r.x + r.w − 1`, …). Two values of the same class are equal or at least 8 apart, and a 7-class
  value followed by a 0-class one above it (one seam's end, the next seam's start) starts a new cell. Inserted points
  lie strictly inside the edge (`a·c > s·c`, `b·c < e·c`), so `/ 8` makes two consecutive vertices equal only when a
  seam's low and high bound are 7 apart: an adjacency overlap of **exactly 8 tiles** along an edge (the seam from the
  edge start `s`, or from an inserted `a`, to `b`).
  **Scan condition** for `sweep_h5e.py scan`: an outdoor level with a Vis/`Warp` −1 neighbour whose overlap with one of
  its edges is 8 tiles, or any level rect value not a multiple of 8. Not shown here that no stock layout meets it.
  (fn:sub_0067D050_VertexRingBuild@0x0067D050, fn:sub_0067CE20_VertexRingSeams@0x0067CE20,
  fn:sub_00675080_OutVertsToCells@0x00675080)
- [I] **(a) The scan condition is met by no window of the scan** (`lane/rbs3`, H5e (a) scan condition). `sweep_h5e.py
  scan` (sha256 `3fc33bc8…14855b0`) now tests it per window before the model runs. The grid half is refined:
  `OutVertsToCells` moves the ring to the level's origin before the division by 8 (0x00675080). So the test reads the
  level's width and height and, per seam, the neighbour's origin relative to the level's and its extent along that
  edge. Absolute origins such as Act I's y 1114 (≡ 2 mod 8) do not matter.
  - `scan 1 601`: 52 200 windows, 0 model errors. The condition is met in **0** of them, and the model's ring-merge
    count is 0.
  - The smallest overlap per seam is a multiple of 8 on all 125 seams seen, between 24 and 80 tiles. 24 is the smallest
    (5 seams).

  The scan covers map seeds 1–600 at the three difficulties; other seeds are not shown. (0x00675080,
  `workspace/logs/sweep-h5e-scan-rbs3-2026-10-17.txt`, `4c0a07bf…0ccb23`;
  fn:sub_00675080_OutVertsToCells@0x00675080)
- Tool addendum (H5e review tool follow-ups, 2026-10-17): `sweep_h5e.py` (sha256 `d46a3838…d641426`) now keys the
  cliff-cave scan by level and prints flags `0x10`/`0x20` by level and grid shape. `scan 1 601`
  (`workspace/logs/sweep-h5e-scan-rbs-2026-10-17.txt`, `53e96744…a6c2c1`): 52 200 windows, 0 errors; `0x20` set on
  level 4 (1 353), 5 (1 341) and 6 (570), and clear in all 1 800 Blood Moor windows (900 of 12×7, 900 of 7×12), as (e)
  says it must be. `logs` (`sweep-h5e-logs-rbs-2026-10-17.txt`, `ba403a96…a7163a`): 153 567 checks, 0 mismatches; of
  the 8 rebuilds, the 3 of level 28 are the ones whose previous placement differs from the act rect.
- Not answered in this sweep: **(b)** a waypoint pass with no free cell (`OutWaypointPlace` not read) and **(c)** an
  Act I road set with 5 or 6 endpoints (needs, per level 2–7, the bound on seam openings and cave cells that
  `A1PathEndpoints` counts, from `OutBorderBuild` and the cave placement). *Answered in the second pass below.*

### H5e reachability, second pass (2026-10-17, `lane/rbs2`)

The three items the first pass left: (e′) the callees (e) did not follow, (b) and (c). Kept outputs (manifest
`workspace/logs/sweep-rbs2-manifest.txt`): `callee-writes-h5e-e-rbs2-2026-10-17.txt` (`f778470f…eba894f`) and
`callee-writes-h5e-e-all-rbs2-2026-10-17.txt` (`15b51a4b…b59463`) from the new `tools/callee_writes.py`;
`sweep-h5e-scan-rbs2-2026-10-17.txt` (`b2a15531…88e564`) and `sweep-h5e-stampdefs-rbs2-2026-10-17.txt` (`a45d047f…42cb7e`)
from `tools/sweep_h5e.py` (sha256 `40e0a4f6…220dff3`).

- [I] **(e′) Nothing between the cliff-mark skip and the test at 0x0068023B writes `O+0x00`.** `callee_writes.py` walks
  the callee closure of `OutSeamMark`, `OutBorderBuild`, `OutBorderSubApply` and `A1RiverEastAndCave` up to 0x0068023B.
  That closure takes in `A1RiverColumnClear` and `A1RiverPlace` → `A1BridgePlace`, which the first pass did not list.
  The walk also follows the targets of the indirect calls, resolved by hand: the six `g_GridOps` stubs
  (`0x0067C420`–`0x0067C470`, the dwords at 0x00749BAC) and the five context callbacks that `OutBorderSubApply` stores
  (`OutCellNotOpening`, `OutPresetFits`, `OutCellClear`, `OutCellCover`, `OutPresetPlace`). The context's `+0x24` and
  `+0x28` slots are zero from its `memset`, and both are null-tested. It follows OutBorderBuild's three switch tables
  (5, 10 and 5 entries).
  - *Totals:* 46 functions, 2 532 instructions and 12 indirect-call sites, all of them the `g_GridOps` or callback calls
    above.
  - *Stopped calls (13):* the allocator `0x0040B430`; the fatal trio `0x00408090`, `0x00408A60` and `0x00681E09`;
    `memset` `0x00681EF0` on the stack context; and `DS1_LoadCached`. `DS1_LoadCached` is passed the LvlSub record's
    `+0x50` slot, its `+0x04` name and the act's pool `act+0x464`, never `O`.
  - *The 21 writes through a bare base register*, read one by one:
    - the level seed (`RNG_RangeB`, `ECX = &L+0x1C4`);
    - the shuffle swap in `BorderSubGroup`'s stack array (0x0066F858, 0x0066F863);
    - the new rotation node in `OutPresetFileRotate` (0x00674371, 0x0067437E), taken from the allocator;
    - `GridView`'s view header and row table in the LvlSub record (`EDX` = record `+0x54`…, `+0xF4`, `+0x108`) and its
      allocation;
    - `VertexDir`'s two out-parameters (caller stack slots);
    - the six grid-op stubs. They write `cells + 4·(rows[y] + x)` of the grid in `ECX`, which is in the cell arrays and
      never in the grid header.
  - *The 183 writes with a displacement* (in the `--all-writes` list) hit the stack, the level (`+0x1C4`/`+0x1C8` seed,
    `+0x1CC` rotation list), the BorderSub context (`+0x14` wildcard) or the same allocations.

  That leaves one way to reach `O+0x00`: a grid op whose out-of-range cell index lands on `O`. No bound check rules it
  out, because the grid ops take their indices unchecked, but nothing in this path computes such an index. Together
  with (e), the Blood Moor's `0x20` stays clear: **d-none**, at `[I]`. (fn:sub_00675770_OutSeamMark@0x00675770,
  fn:sub_00675850_OutBorderBuild@0x00675850, fn:sub_006752A0_OutBorderSubApply@0x006752A0,
  fn:sub_00670750_BorderSubApplyType@0x00670750, fn:sub_006743C0_OutPresetPlace@0x006743C0,
  fn:sub_0067C4F0_GridCellOp@0x0067C4F0, fn:sub_0067C760_GridSegmentOp@0x0067C760,
  fn:sub_00675670_OutCornerFlood@0x00675670, fn:sub_0067FE90_A1RiverPlace@0x0067FE90, data:g_GridOps@0x00749BAC)
- [I] **(c) An Act I road set has at most 4 endpoints on every stock level: 5 and 6 are d-none.** `A1PathEndpoints`
  counts, in this order: one entry per adjacency node whose neighbour is level 1 or 26 (the `default` side still counts),
  then one per cell with Def 4–7 at file index 3, Def 24 or 25, Def 28 at index 1 in column `cw − 2`, or Def 51 or 52
  (fn:sub_00680D70_A1PathEndpoints@0x00680D70). Per source:
  - *nodes*: `LevelBorderAdj` makes one node per `Vis` slot with `Vis` ≠ 0 and `Warp` −1 (§ 3). For levels 2–7 only the Act I link
    tables fill those slots. `Levels` gives 0 in slots 0–2 and 7 and warps in 3–6, and level 6's slot 2 has warp 10.
    The tables give 2 {1, 3}, 3 {2, 4, 17}, 4 {3}, 5 {6}, 6 {5, 7}, 7 {6, 26} (data:g_ActLinkTables@0x006F0750, drlg/0007).
  - *openings*: levels 1 and 26 are presets (`DrlgType` 2), so their seam vertex has flag 2 and no opening.
    `VertexRingSeams` sets bit 0 on one vertex per node, and `OutBorderBuild` marks one mid cell per such vertex
    (`0x30400`). A river or a stamp's covered cell can only remove an opening. A stamp places its pieces with file 0
    (index 0), so it never makes one. `OutBorderBuild`'s own border pieces go in with file −1 (0x00675987,
    0x00675B28, 0x00675B45, 0x00675D19), so `OutPresetFileRotate` picks their index as `(c + 1) mod Files`. For
    Defs 4–7 `Files` (record `+0x40`) is 3, so a rotated border piece takes index 0, 1 or 2 and never 3. Every
    explicit index on the Act I path before `A1Paths` is on another Def: rivers 26/27, bridge 28, the town
    transitions 2/3, and the caves at −1. So town + monastery + openings ≤ nodes. *Added at the `lane/rbs2` review.*
    (fn:sub_00674320_OutPresetFileRotate@0x00674320, tbl:LvlPrest.txt:Files)
  - *caves*: each of the three cave placements is gated on `O.flags & 0x40` and sets it (or is fatal), so one cave
    `Def` is written. No other writer before `A1Paths` writes 24, 25, 51 or 52:
    - the border tables give ≤ 23 for styles 0 and 1 (§ 16.1);
    - the rivers write 26 and 27, the bridge 28, and the town transitions 2 and 3;
    - `stampdefs 4 0 1 2 3` lists the Defs every Act I stamp can place as 4–23 (types 0–3, one record each).

    So caves ≤ 1.
  - *bridge*: `A1BridgePlace` places once. Def 28 at index 1 lands in column `cw − 2` only from the east river: the
    middle river is at `cw/2 − 1`, which equals `cw − 2` only for `cw = 2`. Level 3 has no river at all, because
    `g_LinkOutdoorFlags` rows 0–5 exclude level 3 and rows 6–14 are level 2's, so `O.flags & 0x1C` is 0 there. So
    bridge ≤ 1, and 0 on level 3.

  Bound: 4 on level 3 (3 + 1 + 0), 4 on levels 2, 6 and 7 (2 + 1 + 1), and 3 on levels 4 and 5. The scan agrees and is
  tighter (1 800 windows a level, seeds 1–600, three difficulties). It gives totals of 3, 4, 2, 2, 3 and 3 for levels
  2–7. The bridge shows only on level 6 (270 windows), each time with one opening, never with two.
  (fn:sub_00680D70_A1PathEndpoints@0x00680D70, fn:sub_0066B790_LevelAdjAdd@0x0066B790,
  fn:sub_0067CE20_VertexRingSeams@0x0067CE20, fn:sub_00680200_A1RiverEastAndCave@0x00680200,
  fn:sub_006803D0_A1RiverMidTransCave@0x006803D0, fn:sub_0067FD20_A1BridgePlace@0x0067FD20,
  data:g_LinkOutdoorFlags@0x006F1258)
- [I] **(b) The waypoint pass fails only if every interior cell is taken. No static bound is shown here.** Level 3's
  seam rule returns only once it has marked a cell. After it, `OutWaypointPlace` shuffles the `(cw − 2)(ch − 2)`
  interior cells (`2N` level-seed draws) and takes the first with no `0x1B81` bit. It returns with nothing marked only
  when every interior cell carries one. Rivers, caves, stamps, roads and the earlier presets all mark interior cells,
  and the stamps' covered cells are not bounded here, so the remainder is not d-none. **Scan condition** for
  `sweep_h5e.py scan` (now printed): the fewest free interior cells at the pass, per level. Over 52 200 windows the
  minimum, out of 64, is 12 on levels 3 and 6, 19 on levels 4 and 5, and 33, 25 and 21 on Act II's 42, 43 and 44. A
  seed meets the branch only at 0. (fn:sub_00674B70_OutWaypointPlace@0x00674B70)

### H5e reachability (a), the layout bound (2026-10-17, `lane/rbs4`)

- [I] **No layout the act link builder can produce in Acts I, II, IV or V meets the vertex-merge condition.**
  (fn:sub_006772C0_LevelLinkBuild@0x006772C0) The enumeration is `sweep_rbs4.py layouts`; output `workspace/logs/sweep-rbs4-layouts-2026-10-17.txt`, manifest
  `sweep-rbs4-manifest.txt`.
  - *Method.* The tool runs `drlg.act_links`, the model of `LevelLinkBuild` that § 5 of drlg/0007 checks against 196
    builds, with the act seed replaced by a scripted one.
  - *Why the draws can be enumerated.* Every draw the builder makes is used only through its low bits: `& 7`
    (`LinkPick`, `0x00676AE0`), `& 3` and `& 1` (`0x00676150`, `0x00676450`, `0x00676650`, `0x0067D980`),
    `(v & 1) + 1` (`0x006769A0`), `lo & 1` (`0x00676C00`, `0x0067D830`, `0x0067D8E0`), and level 27's `v & 1` /
    `~v & 1` (0x006774F9). So the tool enumerates each draw over the values of its masked bits, independently of the
    other draws. A draw used any other way stops the run, and none did.
  - *Why it bounds every seed.* The enumeration covers every layout the LCG can reach and more: the real draws are not
    independent, and both Act I tables start from the same act seed. So a condition met nowhere here is met by no seed.
  - *Result.* Per difficulty: Act I 28 672 layouts (at most 9 draws), Act II 8 192, Act IV 32, Act V 8. The
    condition holds for 0 outdoor levels in any of them:
    - no seam overlap of exactly 8 tiles;
    - no level size off the 8 grid;
    - no neighbour off the level's 8 grid along its seam.
  - *Overlaps.* Over the 288 (level, side, neighbour, difficulty) seams the enumeration meets, the smallest overlap
    is 24 tiles (15 seams). The next values are 32, 40, 48, 56 and 64. This is the minimum the 600-seed scan found.

  So the ring merge of `OutVertsToCells` (H5e (a)) is **d-none in Acts I, II, IV and V** on stock data, at `[I]` (the
  link model is `[C]` by its run, the merge rule is a code reading). (fn:sub_00675080_OutVertsToCells@0x00675080)
- **Act III is not covered.** Its jungle layout (`act_links_a3`) takes ranged draws and restarts, so it cannot be
  enumerated this way. Its levels 76–83 keep the 600-seed scan above (0 of 52 200 windows), a sample and not a bound.
  (fn:sub_006772C0_LevelLinkBuild@0x006772C0, fn:sub_00678AD0_ActLinkInit@0x00678AD0,
  fn:sub_00675080_OutVertsToCells@0x00675080, data:g_ActLinkTables@0x006F0750)

## Plan 0064 statements (2026-11-10)

`lane/n64r`, from the backlog entry of the plan 0064 P3 triage (S4 rows 6, 13–16). Static: r2 disassembly of the pinned
`Game.exe`. The second source is the project model `tools/drlg.py` (class `Outdoor`) and its kept-log check
run:2026-10-15-drlg-outdoor (`drlg.py gen`, 572 211 checks, 0 mismatches on the 11 logs), plus the plan 0064 addendum of
that record ([experiments](experiments.md#run2026-10-15-drlg-outdoor)): `tools/cliff_cover.py` runs the same check with
`A1CliffMark` replaced by a transcription of this section's code reading, with a counter per branch, and a `Vis ≠ 0`
control.

### (a) `A1CliffMark` (0x00680070)

The vertex record is the ring's: `+0 x`, `+4 y`, `+8 type` (byte), `+0xC flags` (bit 0: the segment to `next` is a seam,
§ 3), `+0x10 next`. `EAX` = the level `L`, `O = [L + 0x14]`, the ring head is `[O + 0x64]` (§ 3's `v0`).

```c
// fn:sub_00680070_A1CliffMark@0x00680070. No draw.
head = O.ring; p = head; while (p.next != head) p = p.next          // 0x00680082–0x00680099: p = the vertex before head
v = head; done = 0
loop:                                                               // 0x006800A3
  n0 = v.next; w = v
  A = v.x < n0.x && p.y > v.y && !(v.flags & 1) && !(p.flags & 1)  // 0x006800A3–0x006800BC: arrived going up, leaves right
  B = v.y > n0.y && p.x > v.x && !(v.flags & 1) && !(p.flags & 1)  // 0x006800BE–0x006800DE: arrived going left, leaves up
  if (A || B):                                                      // a run starts at v
    last = 0                                                        // 0x006800E4
    loop:                                                           // 0x006800F0
      if (w == head) done = 1                                       // 0x006800F5, before the exit tests
      n = w.next
      if (w.y < n.y || w.x > n.x || (w.flags & 1) || (n.flags & 1)) break   // 0x00680101–0x00680111: down, left, a seam
      nn = n.next
      if ((w.x < n.x && n.y < nn.y && !(n.flags & 1))               // 0x00680115–0x0068012C: right, then down at n
       || (n.y < w.y && n.x < nn.x && !(n.flags & 1)))              // 0x0068012E–0x0068013F: up, then right at n
        last = w                                                    // 0x00680141
      w = n                                                         // 0x00680147
      if (w == v) break                                             // 0x0068014C
    if (last):                                                      // 0x0068014E
      for (q = v; q != last; q = q.next) q.type = 1                 // 0x00680160
      last.type = 1; O.flags |= 0x20                                // 0x0068016A, 0x00680170
  v = w.next                                                        // 0x00680179: w = v when no run started
  if (done) return                                                  // 0x0068017C
  p = w
  if (v == O.ring) return                                           // 0x00680184 (the head re-read from O + 0x64)
```

- [C] **The rule.** A run starts at a vertex `v` where the ring turns from going up into going right (`A`) or from going
  left into going up (`B`), with neither the segment into `v` nor the segment out of it a seam. It follows the ring while
  each segment goes neither down nor left and neither of its ends starts a seam segment, and stops back at `v` at the
  latest (the left-going and back-at-start exits are the code's; no log takes them, `[I]`, *Exits no log takes* below).
  `last` is the latest run vertex `w` whose next vertex `n` is a non-seam corner turning right-then-down or
  up-then-right. When there is one, every vertex from `v` to `last` inclusive gets `type` 1 and `O.flags` gets `0x20`;
  a run with no such corner marks nothing. The walk then resumes at the vertex after the one where the run stopped,
  so that vertex is never tested as a start. It ends when it is back at the head, or after any run that passed through
  the head (`done` is set before the exit tests, so a run that starts at the head ends the walk). The comparisons are
  signed (`jge`, `jle`, `jl`, `jg` on the `i32` coordinates).
  (fn:sub_00680070_A1CliffMark@0x00680070; second source `tools/drlg.py` `Outdoor.a1_cliff_mark`, the same rule;
  run:2026-10-15-drlg-outdoor: `O.flags` compared whole at `ODG`, and the cell and def grids that `type` feeds through
  `OutSeamMark` and `OutBorderBuild`, 0 mismatches; the plan 0064 addendum's transcription of this block scores the same
  572 211 checks, 0 mismatches.) Branches the 80 Act I walks took (levels 4–7, 20 windows each, the addendum's
  `cliff-cover.txt`): starts `B` 56 and `A` 14; a run starting at the head and ending the walk 56, walks ending back at
  the head 24; `last` set at an up-then-right corner 24 and at a right-then-down corner 22; runs marked 38, runs with no
  corner 32; runs stopped by a seam at `n` 48 and by a down segment 22.
- [C] **Separation.** The clean-room S4 implementation (plan 0064) failed 22 Act I cases with its own cliff mark and
  passed all 1 820 with a port of the model's (plan 0064 P3 log), so the logged grids separate this rule from at least
  that other reading. (fn:sub_00680070_A1CliffMark@0x00680070, run:2026-10-15-drlg-outdoor)
- [I] **Exits no log takes.** No run stopped on a left-going segment or back at its own start, and the `w`-seam test
  never fired (all 0 in `cliff-cover.txt`). The `w`-seam test cannot fire: `w` is either `v`, whose seam bit the start
  test excluded, or the previous iteration's `n`, which passed the `n`-seam test. On § 3's ring (a rectangle walked W
  side up, N side right, E side down, S side left, with seam vertices only on its sides) the only start vertices are
  `v0` (`B`) and `v1` (`A`), the qualifying corners are `v1` and `v2`, and a run meets the E side's down segment before
  any left one, so the other two exits need a ring shape this builder does not make.
  (fn:sub_00680070_A1CliffMark@0x00680070, fn:sub_0067D050_VertexRingBuild@0x0067D050)

### (b) `g_A1SearchDx` (0x006F2854)

- [C] The bytes at 0x006F2854 are `01 00 FF 00`: `g_A1SearchDx` is `i8[4]` `+1, 0, −1, 0`, read sign-extended by the
  search step (`movsx edi, byte [eax + 0x6F2854]`, 0x00681668; `g_A1SearchDy` by `movsx ebx, byte [eax + 0x6F2850]`,
  0x0068166F, bytes `00 01 00 FF`, `0, +1, 0, −1`). So dir 0 is E, 1 S, 2 W, 3 N, the order `g_DirOctant` gives
  (`(+1, 0)` → 0). § 16.3 printed `−1, 0, +1, 0` and "dir 0 W"; corrected in place. The model reads these four bytes
  from the exe (`tools/drlg.py` `DX4`), and every road cell of every Act I window matches.
  (data:g_A1SearchDx@0x006F2854, data:g_A1SearchDy@0x006F2850, fn:sub_00681630_A1PathSearchStep@0x00681630,
  run:2026-10-15-drlg-outdoor)

### (c) `A1PlaceOneOrTwo` (0x006804E0)

```c
// fn:sub_006804E0_A1PlaceOneOrTwo@0x006804E0. EAX = def d, ESI = the record holding the level seed, arg s
r = step()                                         // 0x006804E7–0x00680508: [ESI+0x1C4]·0x6AC690C5 + [ESI+0x1C8]
if ((r & 3) == 0):                                 // 0x00680500 test al, 3; je 0x0068055B
  PlaceNear(d, −1); PlaceNear(d, −1)               // 0x0068055B, 0x00680566; return
else:
  PlaceNear(d, −1)                                 // 0x00680516
  if (s == 0) return                               // 0x0068051B: no draw
  if (step() & 1) PlaceNear(49, −1)                // 0x00680520–0x00680550 (lea edx, [ebx + 0x31])
```

- [C] The `s` step and `Near(49)` (Cottages 3) belong to the else branch only: the `(r & 3) = 0` branch places `d` twice
  and returns with no further draw. § 8's one-line definition read as if the `s` step followed both branches; it is
  rewritten in place. The model's `one_or_two` has this structure and the window's level-seed steps match one by one
  (`ODD`, every window of levels 2–7). A reading with the `s` step in both branches adds one step to every
  `(r & 3) = 0` call with `s` = 1. Levels 3–7 make 100 such `s` = 1 calls in the run (20 windows each), and **26** of
  them took the `(r & 3) = 0` branch (74 the else branch, 34 of those placing `Near(49)`; counted by
  `tools/cliff_cover.py --count-one-or-two`, output `one-or-two-count.txt` of the addendum), so `ODD` separates the two
  readings at 26 calls. (fn:sub_006804E0_A1PlaceOneOrTwo@0x006804E0, fn:sub_00674920_OutPresetPlaceNear@0x00674920,
  run:2026-10-15-drlg-outdoor)

### (d) `LevelBorderAdj` (0x00677680)

```c
// fn:sub_00677680_LevelBorderAdj@0x00677680. EAX = lo, args act, hi
for id in lo..hi:                                                    // 0x00677697–0x00677732, signed (jg / jle)
  L = LevelEnsure(act, id); if (L.drlgType /*+0*/ != 3) continue     // 0x0067769C, 0x006776A3
  vis = LevelVisIds(act, id); warp = LevelWarpIds(act, id)            // 0x006776B0, 0x006776BC
  for k in 0..7:                                                     // 0x006776CD: 8 slots
    if (vis[k] == 0) continue                                        // 0x006776D6 test eax, eax; je
    if (warp[k] != −1) continue                                      // 0x006776DA
    N = LevelEnsure([L + 0x1B4], vis[k])                             // 0x006776EB
    side = RectAdjDir(&L.rect /*+0x1C*/, &N.rect)                    // 0x006776F8
    LevelAdjAdd(&O(L).+0x264, N, side, N.drlgType == 2)              // 0x0067770F, O(L) = [L + 0x14]
```

- [C] A node is made only for a slot with `Vis ≠ 0` **and** `Warp` −1. An empty slot (`Vis` 0, `Warp` −1, the state
  `LevelLinkSet` looks for when it adds a link) makes none. The model's `border_adj` has the same test and the run
  matches with 0 mismatches; the addendum's control, the same model without the `Vis ≠ 0` test, makes 948 extra nodes
  for empty slots and scores 22 600 mismatches of 513 215 checks, so the logs separate the readings.
  (fn:sub_00677680_LevelBorderAdj@0x00677680, fn:sub_0066C040_LevelVisIds@0x0066C040,
  fn:sub_0066AEC0_LevelWarpIds@0x0066AEC0, fn:sub_0066B790_LevelAdjAdd@0x0066B790,
  fn:sub_00642920_LevelLinkSet@0x00642920, run:2026-10-15-drlg-outdoor)


## Plan 0073 Phase 2: clean-room S4 unstated steps (2026-12-19)

Static readings for items `(a)`–`(k)` and `(m)` of the [plan 0064](../../plans/done/0064-clean-room-test.md) S4
backlog entry under [plan 0073](../../plans/done/0073-cleanroom-and-static-sweep.md) Phase 2 (item `(l)` is in
[drlg/0007 § Plan 0073 Phase 2](0007-warps.md#plan-0073-phase-2-linkanchor-dir-and-outer-steppes-flag-overwrite-2026-12-19)).
Every code reading below is checked in both Ghidra's decompile and `objdump` / `r2` on the pinned `Game.exe`; single-branch
separations over the 522 outdoor windows of [run:2026-10-15-drlg-outdoor](experiments.md#run2026-10-15-drlg-outdoor) (2026-12-19
addendum) are from `tools/outdoor_s4_controls.py` (`workspace/logs/r73p2/s4-controls.txt`).

### (a) and (i) Border-stamp layers, wildcards, precedence, and `N ≤ 0` (`0x0066F3B0`, `0x0066F520`, `0x0066F690`)

```c
// fn:sub_0066F3B0_BorderSubFits@0x0066F3B0 (px, py, C = EDI, g, rec). Variant 0:
W = rec.nWalls  ? GridCellGet(&rec.wall0  /*rec+0xA4*/, gx + g.x, gy + g.y) : 0;   // 0x0066F40F..0x0066F42E
F = rec.nFloors ? GridCellGet(&rec.floor0 /*rec+0xF4*/, gx + g.x, gy + g.y) : 0;   // 0x0066F435..0x0066F454
D = GridCellGet(C.defs, X, Y);
if (C.extraFit) {                                                                  // 0x0066F47D: Act V -> BarricadeSubMatch
  if (!C.extraFit(C.L, X, Y, D, F, W)) return 0;
} else if (W & 1) {                                                                // 0x0066F492..0x0066F4B4 (jumps over F & 2)
  o = ((W >> 8) & 0xFF) - 1;
  if (o != C.wildcard /*62*/ && C.baseDef + o != D) return 0;                      // 0x0066F49C..0x0066F4A8
  if (!C.notOpening(C.L, X, Y)) return 0;                                          // 0x0066F4B2: OutCellNotOpening on wildcards too
} else if (F & 2) {                                                                // 0x0066F4B6..0x0066F4CA
  if (!C.fits(C.L, X, Y, 0, 0, 0)) return 0;
}

// fn:sub_0066F520_BorderSubStamp@0x0066F520 (px, py, C, g, rec, srcX = (g.w + 1)*(v + 1)):
W = rec.nWalls  ? GridCellGet(&rec.wall0  /*rec+0xA4*/, gx + g.x + srcX, gy + g.y) : 0;  // 0x0066F584..0x0066F5A8
F = rec.nFloors ? GridCellGet(&rec.floor0 /*rec+0xF4*/, gx + g.x + srcX, gy + g.y) : 0;  // 0x0066F5AB..0x0066F5CF
if (W & 1) {                                                                       // 0x0066F5E3
  main = (W >> 20) & 0x3F;  sub = (W >> 8) & 0xFF;  o = sub - 1;
  d = C.defMap ? C.defMap(C.L, main, sub) : C.baseDef + o;                         // 0x0066F5FA..0x0066F621
  if (d != -5 && o != C.wildcard /*62*/) C.place(C.L, X, Y, d, 0, 1);              // 0x0066F623..0x0066F63B; else no-op
} else if (F & 2) {                                                                // 0x0066F674..0x0066F682
  C.clear(C.L, X, Y);                                                              // OutCellClear: def = 0, cell = 0
} else {                                                                           // 0x0066F684..0x0066F689
  C.cover(C.L, X, Y);                                                              // OutCellCover: def = 0, cell = 0x100
}
```

- [C] **Layers read.** `sub_006704E0_LvlSubLoadDs1` builds `DrlgGrid` views of each DS1 wall layer `k` (`[ds1+0x2C+4k]`)
  at `rec+0xA4+0x14k` (`0x00670546`–`0x006705A1`) and floor layer 0 (`[ds1+0x3C]`) at `rec+0xF4` when `ds1->nFloors ≠ 0`
  (`0x006705DF`–`0x006705FC`). Both `BorderSubFits` (`0x0066F40F`–`0x0066F454`) and `BorderSubStamp`
  (`0x0066F584`–`0x0066F5CF`) read **only wall tile layer 0** (`rec+0xA4`, or `0` if `ds1->nWalls == 0`) and **floor
  layer 0** (`rec+0xF4`, or `0` if `ds1->nFloors == 0`). All five stock `tag_type` 2 DS1s have `nWalls = 1`; `Types` 0–3
  have `nFloors = 1` and `Type` 12 (`4x3barricade_rules.ds1`) has `nFloors = 0`.
  (fn:sub_006704E0_LvlSubLoadDs1@0x006704E0, fn:sub_0066F3B0_BorderSubFits@0x0066F3B0,
  fn:sub_0066F520_BorderSubStamp@0x0066F520, run:2026-10-15-drlg-outdoor)
- [C] **Item `(i)`: precedence when variant 0 has both `W & 1` and `F & 2`.** When `C.extraFit` is null (Acts I, II and
  IV), `BorderSubFits` is an `if (W & 1) … else if (F & 2)` chain: the `W & 1` branch ends with `jmp 0x0066F4CC`
  (`0x0066F4B4`), skipping the `F & 2` free-cell check at `0x0066F4B6`. The 52 variant-0 cells of `Type` 3
  (`BorderBorder.ds1`) that carry both `W & 1` and `F & 2` therefore take the **wall rule only**; cells with neither
  `W & 1` nor `F & 2` match unconditionally (`0x0066F4BA`). Testing `F & 2` in addition to `W & 1` separates `236 / 522`
  windows across 14 levels (`s4-controls.txt`, `(i)`). (fn:sub_0066F3B0_BorderSubFits@0x0066F3B0, 0x0066F492, 0x0066F4B4,
  run:2026-10-15-drlg-outdoor)
- [C] **Wildcard match in G4.** `BorderSubRecord` initializes `C.wildcard` (`[C+0x14]`) from `−1` to `62` (`0x0066F9AF`–`0x0066F9B5`).
  On `W & 1`, `BorderSubFits` tests `o == C.wildcard` (sub-index `63`, equivalently `baseDef + o == baseDef + 62`) at
  `0x0066F49C`–`0x0066F49F` **before** testing `C.baseDef + o == D` (`0x0066F4A1`), so sub-index `63` matches **any**
  `Def` in `defgrid(X, Y)`, `Def 0` included (`(a3)` rejecting `Def 0` separates `18 / 522` windows on levels 41 and 104).
  The wildcard jump lands at `0x0066F4AA` right before `C.notOpening(C.L, X, Y)` (`0x0066F4B2`), so
  `OutCellNotOpening` (`!(cell & 0x400)`) **still applies** to wildcard cells in Acts I, II and IV (`(a4)` skipping it
  separates `94 / 522` windows). (fn:sub_0066F990_BorderSubRecord@0x0066F990, fn:sub_0066F3B0_BorderSubFits@0x0066F3B0,
  fn:sub_006741E0_OutCellNotOpening@0x006741E0, run:2026-10-15-drlg-outdoor)
- [C] **Replacement sub-index `63` and "the others are covered".** In `BorderSubStamp`, a `W & 1` cell with `d == −5`
  (`0x0066F623`) or `o == C.wildcard` (`62`, sub-index `63`, `0x0066F628`–`0x0066F62B`; 192 replacement cells across
  `Types` 0, 2 and 3) jumps directly to `0x0066F63D` and **writes nothing**, leaving `defgrid(X, Y)` and `cell(X, Y)` as
  they were (`(a1)` clearing those cells separates `260 / 522` windows). Only cells with `!(W & 1)` reach `else if (F & 2)`
  (`OutCellClear`: `defgrid = 0`, `cell = 0` at `0x0066F674`–`0x0066F682`) and `else` (`OutCellCover`: `defgrid = 0`,
  `cell = 0x100` at `0x0066F684`–`0x0066F689`, which is what § 7's "the others are covered" means; `(a2)` leaving them
  untouched separates `254 / 522` windows). (fn:sub_0066F520_BorderSubStamp@0x0066F520,
  fn:sub_00674160_OutCellClear@0x00674160, fn:sub_006741A0_OutCellCover@0x006741A0, run:2026-10-15-drlg-outdoor)
- [I] **`BorderSubGroup` on `N ≤ 0`.** `BorderSubGroup` computes `N = ny * nx` (`ebx`, signed `imul` at `0x0066F70F`).
  `N == 0` returns `0` immediately (`test ebx, ebx; je 0x0066F972` at `0x0066F714`–`0x0066F719`). When `N < 0`
  (one of `nx`, `ny` negative and the other positive), both the list-fill/shuffle block (`test ebx, ebx; jle 0x0066F86E`
  at `0x0066F745`–`0x0066F747`) and the match loop (`test ebx, ebx; …; jle 0x0066F972` at `0x0066F870`–`0x0066F875`) are
  skipped and the function returns `0` with no draw (`nx < 0` and `ny < 0` together would make `N > 0`). On stock level
  sizes and `tag_type` 2 groups, `nx ≥ 0` and `ny ≥ 1` everywhere, so `N < 0` is unreached.
  (fn:sub_0066F690_BorderSubGroup@0x0066F690, 0x0066F70F, 0x0066F745, 0x0066F870)

### (b) and (j) Act V `BarricadeSubMatch` and `g_A5SubDefMap` (`0x0067E080`, `0x0067E000`)

```c
// fn:sub_0067E080_BarricadeSubMatch@0x0067E080 (ECX = L, EDX = X; Y, D, F, W on stack; F unread)
m = BarricadeSubDefMap(L, (W >> 20) & 0x3F, (W >> 8) & 0xFF);   // 0x0067E087..0x0067E096
if (m == -5) return 1;                                          // 0x0067E09B..0x0067E0A8: no OutCellNotOpening check
if (m != D)  return 0;                                          // 0x0067E0AB..0x0067E0B5
return OutCellNotOpening(L, X, Y);                              // 0x0067E0C0: !(cell(X, Y) & 0x400)
```

- [C] **Item `(b)`, wildcard half.** `BarricadeLvlSub` sets `C.extraFit = BarricadeSubMatch` (`0x0067E11B`), so
  `BorderSubFits` calls `BarricadeSubMatch` on every variant-0 cell (`F` is ignored; `4x3barricade_rules.ds1` has no floor
  layer). When `BarricadeSubDefMap` returns `−5` (main `48` sub `31`, the 4 corner cells of each group),
  `BarricadeSubMatch` returns `1` immediately (`0x0067E09B`–`0x0067E0A8`) **without** calling `OutCellNotOpening` —
  unlike G4 (`0x0066F49C`–`0x0066F4B2`). Applying `OutCellNotOpening` to wildcard `−5` cells (`(b1)`) separates
  `10 / 522` windows on levels 111 and 112, including `od-s1-3101-normal.log` level 111 (map seed 3101: a corner wildcard
  overlaps `To Siege` `880`'s `0x400` mark at `(6, 16)`, dropping the window from the logged `2 376` draws and seed
  `E645993C:40AF44A9` to `2 361` draws and `425553F9:40541193`). (fn:sub_0067E0E0_BarricadeLvlSub@0x0067E0E0,
  fn:sub_0067E080_BarricadeSubMatch@0x0067E080, fn:sub_0067E000_BarricadeSubDefMap@0x0067E000,
  run:2026-10-15-drlg-outdoor)
- [I] **Item `(b)`, non-wildcard half.** When `m ≠ −5` and `m == D`, `BarricadeSubMatch` **does** call
  `OutCellNotOpening(L, X, Y)` (`call 0x006741E0` at `0x0067E0C0`), rejecting any non-wildcard match cell with `0x400`
  set. Dropping that call (`(b2)`) separates `0 / 522` and `0 / 91` windows because `BarricadeGates` and
  `BarricadeToSiege` already replace the border `Defs` at `0x400` cells before `BarricadeLvlSub` runs, so `m == D`
  already fails there on stock data. (fn:sub_0067E080_BarricadeSubMatch@0x0067E080,
  fn:sub_006741E0_OutCellNotOpening@0x006741E0, 0x0067E0C0)
- [C] **Item `(j)`: main `48` `sub 30` (`Def 0`) and `sub 31` (`−5`) in replacement variants.** Every cell of every
  replacement variant (`1..8`) in `4x3barricade_rules.ds1` has `W & 1 == 1`. On `(48, 31)`, `BarricadeSubDefMap` returns
  `−5` and `BorderSubStamp` skips the cell (`cmp eax, −5; je 0x0066F63D` at `0x0066F623`–`0x0066F626`), leaving `defgrid`
  and `cell` untouched. On `(48, 30)`, `BarricadeSubDefMap` returns `0`; because `0 ≠ −5` and `sub − 1 = 29 ≠ C.wildcard`
  (`62`), `BorderSubStamp` calls `OutPresetPlace(L, X, Y, 0, 0, 1)` (`0x0066F62D`–`0x0066F63B`). In `OutPresetPlace`
  (`0x006743C0`), `LvlPrest` row `0` (`Null`) has `SizeX = SizeY = 0` (`w = h = 0`, `0x006743D9`–`0x006743F8`) and
  `file = 0 ≠ −1` (no rotation draw), so the footprint loop (`0x00674415`–`0x006744C4`) executes `0` iterations — leaving
  `cell(X, Y)` untouched — and `0x006744CA`–`0x006744D7` writes `defgrid(X, Y) = 0` (already `0` from variant 0's match).
  Thus both `(48, 30)` and `(48, 31)` preserve the existing cell instead of falling into `OutCellCover` (`0x100`);
  covering either (`(j1)`, `(j2)`) separates all `36 / 522` Act V windows (`111`, `112`, `117`).
  (fn:sub_0066F520_BorderSubStamp@0x0066F520, fn:sub_0067E000_BarricadeSubDefMap@0x0067E000,
  fn:sub_006743C0_OutPresetPlace@0x006743C0, data:g_A5SubDefMap@0x006F2038, run:2026-10-15-drlg-outdoor)

### (c) `BarricadeGates` (`0x0067DB50`) and `BarricadePrisons` (`0x0067E240`)

- [C] **`BarricadeGates` edge indices and scan directions (`0x0067DB50`–`0x0067DC98`).** Four edges in fixed order, each
  scanned in ascending coordinate order (`step +1`), placing at the first cell with `(cell(x, y) & 0x400) ≠ 0` (`file = −1`
  on reached levels `111, 112, 117`; `borderFlag = 0`) and breaking to the next edge:
  1. Top edge: row `y = 0`, `x = 0 .. cw − 1` → `Def 909` (`0x0067DB5C`–`0x0067DBA1`).
  2. Bottom edge: row `y = ch − 2`, `x = 0 .. cw − 1` → `Def 908` (`0x0067DBA6`–`0x0067DBED`).
  3. Left edge: column `x = 0`, `y = 0 .. ch − 1` → `Def 910` (`0x0067DBF2`–`0x0067DC39`).
  4. Right edge: column `x = cw − 2`, `y = 0 .. ch − 1` → `Def 907` (`0x0067DC3E`–`0x0067DC94`).

  Because `BarricadeBorderRing` marks two adjacent `2 × 2` blocks (`g` and `g + 2`) with `0x400` on every seam, scanning
  even coordinates in descending order (`(c1)`) anchors the `4`-cell gate two cells too high and separates `24 / 522`
  windows (`111` and `112`). (`file = (L.id == 110) ? 1 : −1` at `0x0067DB54`–`0x0067DB5A` is `[I]` on the `L.id == 110`
  arm, since level 110 returns before `BarricadeGates`.) (fn:sub_0067DB50_BarricadeGates@0x0067DB50,
  run:2026-10-15-drlg-outdoor)
- [C] **`BarricadePrisons` fallback draws and scan (`0x0067E2FA`–`0x0067E47D`).** After the `≤ 90` random tries,
  `BarricadePrisons` unconditionally draws `ox = Range(L.seed, cw / 2)` (`0x0067E2FA`–`0x0067E372`) and
  `oy = Range(L.seed, ch / 2)` (`0x0067E372`–`0x0067E3EA`, signed `/ 2`), then runs the fallback loop when `n ≤ 2`
  (reached on map seed 312 in [run:2026-10-16-sweep-mazes](experiments.md#run2026-10-16-sweep-mazes)).
  (fn:sub_0067E240_BarricadePrisons@0x0067E240, run:2026-10-15-drlg-outdoor, run:2026-10-16-sweep-mazes)
- [I] **`BarricadePrisons` fallback loop order and step.** The fallback scans **rows outer `r = 0 .. ch − 1` (`step +1`),
  columns inner `c = 0 .. cw − 1` (`step +1`)**, breaking out of both loops as soon as `n > 2` (`0x0067E400`,
  `0x0067E418`), computing `x = (c + 2·ox) % cw` and `y = (r + 2·oy) % ch` (`idiv` at `0x0067E41E`–`0x0067E43B`), reading
  `d = OutCellPresetDef(L, x, y)` (`0x00674120`, non-zero only on even anchor cells with `0x200`), and calling
  `OutPresetPlace(L, x, y, d + 16, −1, 0)` when `915 ≤ d ≤ 922` (`0x0067E445`–`0x0067E462`). Columns-outer (`(c2)`)
  separates `0 / 91` windows on `run:2026-10-16-sweep-mazes` (seed 312 had one qualifying `915..922` piece left), so the
  row-outer vs column-outer tie-break stays `[I]`. (fn:sub_0067E240_BarricadePrisons@0x0067E240,
  fn:sub_00674120_OutCellPresetDef@0x00674120, 0x0067E3EC, 0x0067E41E)

### (d) Kurast `OutKurastLevel`, `OutFillRandom`, and `OutPresetPlaceRandom` (`0x0067F190`, `0x0067EED0`, `0x00674730`)

- [C] **Pushed arguments in `OutKurastLevel` (`0x0067F1F8`–`0x0067F395`) and `OutFillRandom` (`0x0067EED0`–`0x0067F181`).**
  - Every `OutPresetPlaceRandom(L, def, file, pad, sides)` call on levels 79 (`(631, 0)`), 80 (`(630, 0)`, `(630, 1)`,
    `(631, 0)`), and 81 (`(647, 0)`, `(647, 1)`, `(631, 0)`) pushes **`pad = 0, sides = 0xF`** (`(d2)` `pad = 1`
    separates `48 / 522` windows across levels 79–81).
  - `OutFillRandom(ECX = L, EDX = lo, hi, max)` receives:
    - Level 79: `(618, 618, 4)`, `(616, 617, 0)`, `(615, 615, 0)` (`0x0067F210`–`0x0067F244`).
    - Level 80: `(635, 635, 4)`, `(633, 634, 0)`, `(632, 632, 0)` (`0x0067F2A8`–`0x0067F2DC`).
    - Level 81: `(651, 651, 4)`, `(649, 650, 0)`, `(648, 648, 0)` (`0x0067F344`–`0x0067F378`).
  - `OutFillRandom` builds `list[i] = (i % cw, i / cw)` over all **`N = cw · ch` unshifted cells at shuffle width `cw`**
    (`[O+0x5C]`, `0x0067EEF2`–`0x0067EF59`), shuffles `N` swaps (`2N` draws), draws `d = lo + Range(L.seed, hi − lo + 1)`
    per cell, and tests **`OutPresetFits(L, x, y, d, pad = 0, sides = 0xF)`** (`0x0067F121`–`0x0067F131`), placing
    `OutPresetPlace(L, x, y, d, −1, 0)` on fit and returning once `max > 0 && placed ≥ max` (`0x0067F150`–`0x0067F15E`).
    Shuffling only interior cells `(cw − 2) · (ch − 2)` (`(d1)`) separates all `56 / 522` Kurast windows. (`sides = 0xF`
    is unread inside `OutPresetFits` when `pad == 0`, `0x0067427C`, `[I]`.)
    (fn:sub_0067F190_OutKurastLevel@0x0067F190, fn:sub_0067EED0_OutFillRandom@0x0067EED0,
    fn:sub_00674730_OutPresetPlaceRandom@0x00674730, fn:sub_00674230_OutPresetFits@0x00674230,
    run:2026-10-15-drlg-outdoor)

### (e) and (k) Act I `A1BridgePlace` (`0x0067FD20`) and `A1BridgeFind` (`0x0067FB90`)

- [C] **Item `(e)`: `A1BridgePlace` skips `(x + 2, y)` when `O.flags & 4` is set.** For each candidate row `y` in
  `1 .. ch − 2`, `A1BridgePlace` (`0x0067FD20`–`0x0067FE76`) branches on `O.flags & 4` (`0x0067FD2F`,
  `0x0067FDD9`–`0x0067FDF2`) before testing `(cell(x, y) & 0xF0000) == 0x30000` and
  `(cell(x + 1, y) & 0xF0000) == 0x30000`: when `(O.flags & 4) ≠ 0` (the east-edge river at `x = cw − 2`, where column
  `x + 2 = cw` lies outside the level and wraps to `(0, y + 1)` in the flat `GridAlloc` buffer), it skips `(x + 2, y)` and
  tests only `(x − 1, y)`. Testing `(x + 2, y)` when `O.flags & 4 ≠ 0` (`(e2)`) separates `2 / 522` windows on level 6
  (`od-s10-3110-classic-normal.log`) under flat-grid wrap (and rejects every east-river bridge under a bounds-checked
  grid). (fn:sub_0067FD20_A1BridgePlace@0x0067FD20, fn:sub_00674200_OutCellFree@0x00674200, run:2026-10-15-drlg-outdoor)
- [I] **Item `(e)`: exact bank coordinates tested.** `OutCellFree` (`0x00674200`) performs no bounds check. When
  `(O.flags & 4) == 0`, `A1BridgePlace` requires **`OutCellFree(L, x − 1, y)` and `OutCellFree(L, x + 2, y)`**
  (`0x0067FDE0`, `0x0067FDF2`); when `(O.flags & 4) ≠ 0`, it requires **`OutCellFree(L, x − 1, y)`** only (`0x0067FDF2`).
  Omitting `OutCellFree` altogether (`(e1)`) separates `0 / 522` and `0 / 91` windows because every logged `0x30000` river
  pair already had free adjacent bank cells. (fn:sub_0067FD20_A1BridgePlace@0x0067FD20,
  fn:sub_00674200_OutCellFree@0x00674200, 0x0067FDD9, 0x0067FDF2)
- [I] **Item `(k)`: `A1BridgeFind` when `y ≥ ch`.** `A1BridgeFind` (`0x0067FB90`–`0x0067FC12`) loops `y = 1 .. cw − 2`
  (`cmp esi, [O+0x5C] − 1; jl` at `0x0067FB97`–`0x0067FBA8`, `0x0067FBF4`–`0x0067FBFF`) with **no `y < ch` check**,
  calling `sub_0067C570_GridCellGet(&O.defs, x, y)` and `GridCellGet(&O.cells, x, y)`. `GridCellGet` (`0x0067C570`) also
  has no bounds check: `sub_0067CB80_GridAlloc` (`0x0067CB80`–`0x0067CBC4`) places `pRowOffs[0 .. ch − 1]` and
  `pCells[0 .. ch·cw − 1]` back to back in one `4·ch·(cw + 1)`-byte allocation (`pCells = pRowOffs + ch`), so `y = ch + k`
  (`k ≥ 0`) reads `pRowOffs[ch + k] = pCells[k]` (row-0 cell `(k, 0)`) as the row offset and indexes
  `pCells[grid(k, 0) + x]`. Unreached on stock data: levels `3..7` are `10 × 10` (`cw == ch`), and on a `12 × 7` Blood
  Moor (`O.flags & 0x10`), `A1BridgePlace(5)` places in `y ∈ 1..5 < ch = 7`, so the ascending scan returns before `y = 7`.
  (fn:sub_0067FB90_A1BridgeFind@0x0067FB90, fn:sub_0067C570_GridCellGet@0x0067C570, fn:sub_0067CB80_GridAlloc@0x0067CB80)

### (f) `OutVertsToCells` duplicate-vertex merge (`0x00675080`)

- [I] After dividing every vertex's `x` and `y` by `8` (signed, toward zero), `OutVertsToCells` (`0x00675080`–`0x006750EA`)
  walks the ring; whenever `v->x == n->x && v->y == n->y` (`n = v->pNext`, `0x006750A6`–`0x006750B5`), the **earlier
  vertex `v` survives** in place (if `n == *pRing`, `*pRing` is updated to `v` at `0x006750BB`), `v->pNext = n->pNext`
  (`0x006750C0`), **`v->flags |= n->flags`** (`0x006750C6`), **`v->type = n->type`** (overwritten from the successor `n`
  at `0x006750C9`, `0x006750DA`; all vertices carry `type = 0` when `OutVertsToCells` runs), `n` is freed (`0x006750DD`),
  and the walk advances `v = v->pNext` (`0x006750E2`). Unreached on stock level rectangles (H5e (a)).
  (fn:sub_00675080_OutVertsToCells@0x00675080, 0x006750B7, 0x006750DA)

### (g) `g_LinkOutdoorFlags` zero `not1`/`not2` fields (`0x006F1258`)

- [C] Rows 6–14 of `g_LinkOutdoorFlags` (`0x006F1258`–`0x006F13BF`) store `not1 = 0, not2 = 0` in the image (`{2, 0, 0,
  dirI, dirNext, flag}`, verified with `r2` `pxw 360 @ 0x006F1258`); § 16.3's table now prints `0, 0` in place of `—`.
  (data:g_LinkOutdoorFlags@0x006F1258, fn:sub_00677180_LinkOutdoorFlags@0x00677180, run:2026-10-15-drlg-outdoor)

### (h) `LevelAdjInsert` with two or more nodes (`0x0066B720`)

- [I] In `sub_0066B720_LevelAdjInsert` (`0x0066B720`–`0x0066B785`, `ECX = newNode`, `EDX = pHead`):
  - Empty list (`*pHead == NULL`, `0x0066B72A`): `*pHead = newNode` (`newNode->pNext` is already `0` from `LevelAdjAdd`).
  - Single-node list (`head->pNext == NULL`, `0x0066B73B`–`0x0066B742` not taken): calls `LevelAdjLess(newNode, head)`
    (`0x0066B746`); if non-zero, prepends `newNode->pNext = head; *pHead = newNode` (`0x0066B752`–`0x0066B756`); otherwise
    appends `head->pNext = newNode; newNode->pNext = NULL`.
  - Two or more nodes (`head->pNext ≠ NULL`, `jne 0x0066B760` at `0x0066B742`): **`head` is never compared and `*pHead` is
    never updated**. The loop starts at `prev = head, cur = head->pNext` (`0x0066B760`–`0x0066B773`) and stops at the first
    `cur` (from the second node onward) with `LevelAdjLess(newNode, cur) ≠ 0`, setting `newNode->pNext = cur;
    prev->pNext = newNode` (`0x0066B777`–`0x0066B77E`, immediately after `head` when `cur` is the second node), or appends
    `prev->pNext = newNode; newNode->pNext = NULL` at the tail (`0x0066B780`–`0x0066B782`). Unseparated in kept logs
    (§ Plan 0038 batch S4a). (fn:sub_0066B720_LevelAdjInsert@0x0066B720, fn:sub_0066B6A0_LevelAdjLess@0x0066B6A0)

### (m) Jungle exit-mask and clearing grid margin (`0x00677880`)

- [C] `JungleLayout` allocates `owner`, `order`, `marks` and `res` as four flat `int32[gh · gw]` buffers with
  `gw = (maxx − minx) / 32 + 2` and `gh = (maxy − miny) / 32 + 2`, zeroed with `memset` (`0x00677AF8`–`0x00677BAB`), and
  places every jungle's cells inside `1 .. gw − 2 × 1 .. gh − 2` (`cx0 = (R.x − minx) / 32 + 1`,
  `cy0 = (R.y − miny) / 32 + 1`). Every cell of the 1-cell outer margin (`row ∈ {0, gh − 1}` or `col ∈ {0, gw − 1}`)
  therefore holds **`owner = 0`, `order = 0`, `marks = 0`, `res = 0`** throughout. In the exit-mask pass, 4-neighbour
  reads (`c ± 1`, `c ± gw`) run only inside `if (marks[c] == 1)` (`0x0067804D`–`0x0067805C`) and `if (order[c] ≠ 0)`
  (`0x006781AE`–`0x006781B3`); in the clearing pass, after the per-cell `r = step(A) & 3` draw (`0x006782AA`), neighbour
  reads/writes run only inside `if (marks[c] == 2)` (`0x006782D1`–`0x006782DD`). Thus margin cells never access neighbours,
  and an interior cell's out-of-jungle neighbour always lands in the zeroed 1-cell margin and reads `0` for all four
  arrays (`[I]` that no explicit bounds check exists on the flat `c ± 1` / `c ± gw` offsets).
  (fn:sub_00677880_JungleLayout@0x00677880, 0x00677AF8, 0x0067804D, 0x006782D1, run:2026-10-15-drlg-outdoor)


## Data touched

- tbl:LvlPrest.txt:Files (the rotation's operand), tbl:LvlPrest.txt:SizeX / tbl:LvlPrest.txt:SizeY (footprints, `/ 8`).
- tbl:LvlSub.txt:Type, tbl:LvlSub.txt:File, tbl:LvlSub.txt:BordType (`+0x44`), tbl:LvlSub.txt:GridSize (`+0x4C`).
- tbl:Levels.txt:SizeX / tbl:Levels.txt:SizeY (the link sizes, level 76's for the jungles, 79–83 for the stack),
  tbl:Levels.txt:OffsetX / tbl:Levels.txt:OffsetY (75, 117), tbl:Levels.txt:Vis0 (seams, slot flags), tbl:Levels.txt:LevelType
  (border style).
- Level `+0x1C4` seed, `+0x1CC` counter list, `+0x1B8` clearing count, `+0x1BC` jungle `Def` array, `+0x1C` rect;
  act `+0x000` seed (jungle layout), `+0x474` (Kurast gates), `+0x450` difficulty, `+0x478` pool.
- Tables in `Game.exe`: `0x006F0620`, `0x006F06F0`, `0x006F0FD0`, `0x006F1088`, `0x006F112C`, `0x006F1258`, `0x006F13BC`,
  `0x006F13F0`, `0x006F1518`, `0x006F1F7C`, `0x006F1F9C`, `0x006F1FD8`, `0x006F2038`, `0x006F2100`, `0x006F2240` (data at
  `0x006F2370`), `0x006F22A4`, `0x006F22B0`, `0x006F22C0`, `0x006F2328`, `0x006F2390`, `0x006F2610`, `0x006F2680`, `0x006F2700`,
  `0x006F2800`–`0x006F2857`, `0x00749BAC`; contents in § 16.
- struct:OutdoorData+0x2C (cells), struct:OutdoorData+0x264 (adjacency), struct:OutdoorVertex+0x0C (seam flags).

## Dead ends

- The Ghidra decompile of `A1Areas` shows `PlaceNear(-1)` everywhere: the `Def` is in `EDX`, which the decompile drops.
  Every register-argument helper here needs the disassembly.
- The `0x30400` opening looked like a rotation index past `Files`. It is a direct cell write after the piece is placed.

## Open questions

- Level 134 and the branches § 15 lists as unreached stay inferred (no log reaches them); ~~level 39~~ reproduced in
  run:2026-10-15-cow-arcane (§ 15). Level 134 cannot
  be reached through the cube in this `Game.exe`: the Pandemonium portal outputs are stubs that return 0
  ([save/0002](../save/0002-quest-words.md) § 6, plan 0027 Phase 2); only a forced path could reach it.
- Who writes adjacency node `+0xC` (no writer found, so `SeamWarpFlag` always returns the slot flag). (`0x0067C8E0`'s
  arguments are settled in § 16.4.)
- ~~The room-tiles model (`drlg.py roomk`) still takes the type-1 grids from the first `LSUB` line: its logs have no `OD0`
  line, so the § 16.4 prediction cannot feed it yet (backlog reverser → architect, 2026-10-15).~~ Done at plan 0027
  Phase 2: `drlg.py gen` runs the roomk passes on the § 16.4 grids in every log with `OD0` and `LSUB` lines
  ([drlg/0002](0002-room-build-draws.md) § Entry flags; the 2026-10-15 addenda of the runs whose logs it reads).
- Act I quirks still untested: the cliff-cave scan with swapped bounds (harmless on square levels), `BridgeFind`'s row
  bound `cw − 1` on a non-square Blood Moor with flag `0x10`, and 6-entry road arrays with no bound check.
- `0x0067F7A0`, `0x0067DB00`, `0x00675DE0`, `0x00675EB0`, `0x00675F80` have no caller found.
