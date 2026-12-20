---
spec: drlg/collision
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [drlg/overview, drlg/room-tiles, drlg/preset, drlg/warps, rng]
consumed_by: [monsters/spawn, objects, chain, path/overview, path/search]
tags: {C: 183, I: 72, L: 11}
updated: 2026-12-20
---

# Room collision grid, unit marks, logic regions and the spawn position tests

## Purpose

Every active room on the server owns a grid of u16 cells, one per subtile of its rectangle. The grid is
built once, when the room is activated, from the DT1 sub-tile bytes of the tiles that lie in the room. After
that, every unit that stands in the room marks its footprint into the grid and unmarks it when it moves or
leaves; a death is [§ F5](#f5-corpse-marks-by-copy-of-the-grid). This spec gives the build, the marks, the meaning of each bit as the spawn code reads it, and
the four position tests that the population pass of [monsters/spawn](../monsters/spawn.md) calls:
`CollisionTest`, `LogicRegionIdAt`, `SpawnClassCellTest` and `NearWarpTest`. It also gives the `spawnCol` 1
tile placement `SpawnPosOnTile` and the logic regions that `LogicRegionIdAt` reads. None of the tests draws,
except `NearWarpTest` in one case (§ I) and `SpawnPosOnTile`, which makes one room draw. Movement, pathing and
line of sight read the same grid. They are named here, not specified.

## Entry points

| When | Function | Tag |
|---|---|---|
| Active room created at the end of `DRLG_RoomActivate`: near list, then the grid build | fn:DUNGEON_RoomCreate@0x00619890 → fn:DUNGEON_NearRoomsBuild@0x00619800, fn:COLL_MapBuild@0x0064C900, run:2026-10-14-collision (1439 activation dumps) | [C] |
| A bit-2 merge re-picks or hides a tile of an active neighbour | fn:sub_0064C860_TileCollisionUpdate@0x0064C860 (from fn:sub_0066E740_Bit2TileMerge@0x0066E740) | [C] the call, with the active room (run:2026-10-27-sweep-collision, 37 calls); [I] its write into an active neighbour, § B (fn:sub_0064C860_TileCollisionUpdate@0x0064C860) |
| A unit is created with create flag bit 0: its path and its mark | fn:sub_00554850_SUnitPathCreate@0x00554850 → fn:PATH_DynamicCreate@0x00649D00, fn:UNIT_CollMarkRect@0x00620A70, run:2026-10-14-collision (410 monster creations) | [C] |
| A monster's post-create pattern refresh | fn:sub_005543B0_MonAlignSet@0x005543B0 → fn:sub_00554340_MonAlignPatternRefresh@0x00554340 → fn:sub_00649CA0_PathPatternRefresh@0x00649CA0, run:2026-10-14-collision (410 of 410 creations) | [C] |
| A monster dies (corpse mark), by copy of the grid: [§ F5](#f5-corpse-marks-by-copy-of-the-grid) | server: `MonDeathEvent` → `MonDeathCorpseMark` → `UnitCorpseColl` (fn:sub_005A6FF0_MonDeathEvent@0x005A6FF0, fn:sub_005A6520_MonDeathCorpseMark@0x005A6520, fn:sub_00649F70_UnitCorpseColl@0x00649F70, 0x005A65D9), 1 527 corpse-mark lines in the second path run (run:2026-11-04-path-2); client: the same callee from two sites, 408 `deadCol`-test lines in the collision run of the two tests before them, over 202 unit addresses, lines, not deaths (run:2026-10-14-collision, 0x004B05E3, 0x004B0A05, 0x004B05DB, 0x004B09FB) | [C] |
| A player dies (corpse mark), on the server | `UnitCorpseColl(unit, 1)` at 0x0057F367, which did not fire in the second path run (run:2026-11-04-path-2) | [I] |
| A preset room's logic regions, by `Logicals` | fn:sub_0066CCB0_LogicBoxSingle@0x0066CCB0, fn:sub_0066D110_LogicRegionsFromDs1@0x0066D110; the selection run:2026-10-13-drlg-preset, the flood run:2026-10-14-collision (378 floods) | [C] |
| Position tests of the population pass | fn:sub_0064D9B0_CollisionTest@0x0064D9B0, fn:sub_0061B130_LogicRegionIdAt@0x0061B130, fn:sub_005FD350_SpawnClassCellTest@0x005FD350, fn:sub_0054DB50_NearWarpTest@0x0054DB50, run:2026-10-14-collision (all calls of 360 pass rooms) | [C] |
| `spawnCol` 1 placement (the frog demons) | fn:sub_005B2700_SpawnPosOnTile@0x005B2700, run:2026-10-14-collision (195 calls) | [C] |

- [C] `COLL_MapBuild` has one caller, `DUNGEON_RoomCreate` (`0x00619946`), the last step of `DRLG_RoomActivate` after the
  DRLG room's tiles are built ([room-tiles](room-tiles.md)). The grid lives until `DUNGEON_RoomFree` frees it through
  `COLL_MapFree`. (fn:DUNGEON_RoomCreate@0x00619890, fn:DRLG_RoomActivate@0x006422A0, fn:DUNGEON_RoomFree@0x0061A840,
  fn:COLL_MapFree@0x0064CA10, run:2026-10-14-collision)
- [I] The client builds its own grids with the same code (`DUNGEON_RoomCreate` is shared), so the game holds a room's
  rectangle twice: in the seven logs of run:2026-10-14-collision, 357 of the 559 (level, rectangle) pairs are built under two
  DRLG rooms, exactly one of them with a pass-entry line, logged at the server's population pass (0x0054EC90). The objects logs were not recounted.
  (fn:DUNGEON_RoomCreate@0x00619890, `tools/corpse_copy.py`, run:2026-10-14-collision,
  [drlg/0005 § 11](../../findings/drlg/0005-collision.md#11-readers-only-named),
  [drlg/0005 § S4b, row 2's correction](../../findings/drlg/0005-collision.md#plan-0038-batch-s4b-2026-10-16))
- [I] Only the server grid, which the population pass reads, is in scope. The exception is [§ F5](#f5-corpse-marks-by-copy-of-the-grid), which states
  the corpse marks of both copies, because they differ and the first observations were read on the client's.
  (0x0054EC90, [path/0005](../../findings/path/0005-grid-rules.md))

## Inputs

### Tables

| Anchor | Used for |
|---|---|
| fmt:dt1#sub-tile-flags | the 25 sub-tile bytes of a tile record (`+0x28`), OR-ed into the grid (§ A) |
| tbl:MonStats2.txt:SizeX | s8 `+0x08`: a monster's footprint size, for its test (§ E) and its mark (§ F) |
| tbl:MonStats2.txt:spawnCol | u8 `+0x0A`: the spawn test mask (§ D) and the tile placement (§ J) |
| tbl:MonStats2.txt:deadCol | `+0x06` bit 3: whether a monster's corpse call runs, on either copy ([§ F5](#f5-corpse-marks-by-copy-of-the-grid)) |
| tbl:MonStats.txt:BaseId | `+0x02`: the five classes of `SpawnClassCellTest` (§ H), wraiths (38) at creation (§ F) |
| tbl:MonStats.txt:npc, tbl:MonStats.txt:interact, tbl:MonStats.txt:inTown | `+0x0D` bits 0, 1 and 2: the NPC footprint patterns 3 and 4 (§ F, F2) |
| tbl:MonStats.txt:flying, tbl:MonStats.txt:opendoors | `+0x0D` bit 6, `+0x0C` bit 3: the monster move mask (named only) |
| tbl:Levels.txt:WarpDist | `+0x0C`: the squared-distance limit of `NearWarpTest` (§ I) |
| tbl:Levels.txt:Position | leveldefs `+0x90`: the waypoint-point branch of `NearWarpTest` (§ I) |
| tbl:LvlPrest.txt:Logicals | which logic-region builder a preset room runs (§ G; the selection is in [preset.md](preset.md)) |
| Objects ([table doc](../../tables/Objects.md)): `SizeX` `+0xD0`, `SizeY` `+0xD4`, `HasCollision0..7` `+0x120 + mode`, `IsDoor` `+0x13A`, `BlocksVis` `+0x13B`, `SubClass` `+0x167`, `BlockMissile` `+0x1B6` | an object's mark rectangle and mask (§ F) |
| Missiles ([table doc](../../tables/Missiles.md)): `Collision` `+0x184`, `Size` `+0x18A`, `CollideType`, `CanDestroy` | a missile's mark and its collide mask (§ F) |

### Runtime state

| State | Type | Source |
|---|---|---|
| active room rectangle | i32 x0, y0, w, h at active room `+0x4C`, subtiles; the DRLG room's tile rectangle × 5 | [room-tiles](room-tiles.md), struct:DungeonRoom+0x4C |
| near list | active rooms, at active room `+0x00`, count `+0x24`, self included | § A step 1, struct:DungeonRoom+0x00 |
| collision map | `CollMap` at active room `+0x20`: `{x0, y0, w, h}` at `+0x00`, the tile rectangle at `+0x10`, `cells` (u16, `w·h`) at `+0x20` | § A, struct:CollMap+0x20 |
| tile entries | floor, wall and shadow arrays of the DRLG room's RoomTile, 0x30 bytes each: position `+0x08`/`+0x0C` (tiles, relative to the owning room), flags `+0x14`, tile `+0x18` | [room-tiles](room-tiles.md) step 8, struct:RoomTileEntry+0x14 |
| unit path | footprint pattern `+0x48`, mark mask `+0x4C`, move test mask `+0x50` | § F, struct:DynPathColl+0x48 |
| logic record | DRLG room `+0x64`: flags, box count, id grid `+0x08`, box grid `+0x1C`, box list `+0x30` | § G, struct:LogicRecord+0x1C |
| level region counter | i32 level `+0x1DC` | § G |
| level warp points | x[9] level `+0x1E0`, y[9] `+0x204`, count `+0x228` | § I |
| level seed | `Seed` at level `+0x1C4` | [rng/seeds](../rng/seeds.md) |

### Constants

| Name | Value | Anchor | Tag |
|---|---|---|---|
| `OUT_OF_ROOM` | `0x27` (bits 0, 1, 2, 5), returned unmasked for a footprint cell in no reachable room | fn:COLL_CellTest@0x0064D450, run:2026-10-14-collision (83 results exactly `0x27`) | [C] |
| `BAD_SIZE` | `0xFFFF`, `CollisionTest` with a size other than 0..3; no stock size reaches it (MonStats2 `SizeX` is 0–3 in all 609 rows) | fn:sub_0064D9B0_CollisionTest@0x0064D9B0 | [I] |
| `g_CollPatternBySize` | size 2 → pattern 1, 3 → 2 | data:g_CollPatternBySize@0x006EB3DC, run:2026-10-14-collision (pattern 1: 271, pattern 2: 135 creations) | [C] |
| `g_CollPatternBySize` | size 0 → pattern 0, 1 → 1; any other size → 1, which no stock input reaches on the server (players 2, MonStats2 `SizeX` 0–3, Missiles `+0x18A` 0–3) | data:g_CollPatternBySize@0x006EB3DC, fn:PATH_PatternFromSize@0x00648580, [drlg/0005 § Plan 0038 batch S4b](../../findings/drlg/0005-collision.md#plan-0038-batch-s4b-2026-10-16) | [I] |
| spawn mask by `spawnCol` | 0 and 4+: `0x3C01`; 2: `0x3F11` | fn:sub_005B2A00_MonSpawnTry@0x005B2A00, run:2026-10-14-collision (1754 and 10 calls) | [C] |
| spawn mask by `spawnCol` | 1: `0x01C0`; 3: `0` | fn:sub_005B2A00_MonSpawnTry@0x005B2A00, the 1 330 kept logs of the earlier runs and run:2026-10-27-sweep-collision (271 and 837 calls, counted at H5d; the 43 mask-0 tests of the sessions predicted) | [C] |
| `g_SpawnTileOffsets` | (0, −3), (3, 0), (0, 3), (−3, 0) | data:g_SpawnTileOffsets@0x006E2D50, run:2026-10-14-collision (195 `SpawnPosOnTile` calls) | [C] |
| `g_LogicFloodDirs` | (1, 0), (0, 1), (−1, 0), (0, −1) for d = 0..3 | data:g_LogicFloodDirs@0x006EEE14, fn:LOGIC_FloodFill@0x0066C3D0, run:2026-10-14-collision, run:2026-10-15-objects (1475 floods) | [C] |
| `g_LogicFloodOrientRow`, `g_LogicFloodRules` | step G3 | data:g_LogicFloodOrientRow@0x006EEEA0, data:g_LogicFloodRules@0x006EEE3C, run:2026-10-14-collision, run:2026-10-15-objects | [C] the entries the floods read; [I] the two entries and three rows G3's note names (data:g_LogicFloodRules@0x006EEE3C) |

- [C] The mask table is the one of [monsters/spawn § Constants](../monsters/spawn.md#constants). All four masks are
  exercised: over the 1 330 kept logs of the earlier runs and the nine sessions of run:2026-10-27-sweep-collision,
  `MonSpawnTry`'s `CollisionTest` carried `0x01C0` on all 271 calls of a `spawnCol` 1 class, `0` on all 837 of a `spawnCol` 3
  class (the barricades 432–435, 524, 525), `0x3F11` on all 236 of `spawnCol` 2 and `0x3C01` on all 172 925 others. The 43
  mask-0 tests of the sessions were all predicted and returned 0. (fn:sub_005B2A00_MonSpawnTry@0x005B2A00, run:2026-10-14-collision,
  run:2026-10-27-sweep-collision, [drlg/0005 § Plan 0038 batch H5d](../../findings/drlg/0005-collision.md#plan-0038-batch-h5d-run2026-10-27-sweep-collision))
- [C] Only classes 153 (`hellmeteor`) and 258–263 (the tentacles) reach the ring test with `0x01C0`: 0x005B2B7E tests
  `spawnCol` = 1, and 0x005B2B90–0x005B2BA6 send every other `spawnCol` 1 class, the frog demons 247–249, to `SpawnPosOnTile`
  (§ J; 1 777 tile-placement lines, no mask-test line). [I] Classes 260 and 263 were not met; the range test covers them.
  (fn:sub_005B2A00_MonSpawnTry@0x005B2A00, tbl:MonStats2.txt:spawnCol, run:2026-10-27-sweep-collision)

### Inputs and oracles

The reproduction (run:2026-10-14-collision) works at boundary B (plan 0017 Phase 1). The
tile half of the grid is modelled at activation and compared cell for cell. The marks made inside the population pass
and the predicates are modelled on a grid snapshot taken at pass entry. The rest comes from the log as a boundary input
([ADR-0004](../../adrs/0004-boundary-oracles-in-reproduction.md)). A reimplementation supplies each row from its
owner. Every `[C]` of this spec holds under these inputs. [C] (run:2026-10-14-collision,
[drlg/0005 § 13](../../findings/drlg/0005-collision.md#13-phase-2-reproduction-run2026-10-14-collision))

| Input | Kind | What it holds | Owner | Tag |
|---|---|---|---|---|
| grid snapshot at pass entry (`0x0054EC90`) | value oracle | the cells, rectangles and near lists of the pass room and of every room within two hops. It is the activation grid of § A plus every mark made before the pass: preset units and objects, players, monsters that walked in, items, the server's corpse marks ([§ F5](#f5-corpse-marks-by-copy-of-the-grid)). The non-gating R3 check: over 360 pass rooms the snapshot differs from the activation model in 1685 cells, 1620 of them explained by the logged preset and object marks; the 65 left in 15 rooms are unit bits (`0x80`, `0x1080`, `0x100`, `0x1100`), no tile bit. Still a value input of the composition (chain/0001 oracle 20): with every chain model in, the composed grid equals the snapshot in 4 723 of 4 883 pass rooms of run:2026-10-21-chain2, the residue unit bits only ([chain/0003 § 4](../../findings/chain/0003-end-to-end-run.md#4-oracle-20s-residue-by-bit)) | this spec (§ A, § F), `objects`, `drlg/preset`, runtime units | [C] (fn:sub_0054EC90_RoomPopulate@0x0054EC90, run:2026-10-14-collision, run:2026-10-21-chain2) |
| tile entries at activation: the tile of each entry and its entry flags | modelled, [drlg/room-tiles](room-tiles.md) | which DT1 tile each floor, wall and shadow entry holds (the rarity pick) and its flags `+0x14`. 5600 tile records were checked against their DT1 files, 0 differ. The flag word follows from the room's cells by [room-tiles step 9d](room-tiles.md#algorithm), which reproduces every entry of every activation dump (3 684 791 entries on the 40 logs with `OD0` and `LSUB` lines, 1 786 086 more on the objects run, 0 mismatches), so the flags are no longer a logged input of this spec | [drlg/room-tiles](room-tiles.md) | [C] (fn:COLL_StampTileList@0x0064C790, fn:sub_0066DB20_RoomTileSetFlags@0x0066DB20, run:2026-10-14-collision, run:2026-10-15-objects, [drlg/0002 § Entry flags](../../findings/drlg/0002-room-build-draws.md#entry-flags-in-full-and-the-entry-chains-plan-0027-phase-2-2026-10-15)) |
| near list at activation | runtime state | which near rooms were active when the room was activated (§ A step 1), so the activation order | [drlg/overview](README.md), [drlg/room-tiles](room-tiles.md), the game's room activation | [C] (fn:DUNGEON_NearRoomsBuild@0x00619800, run:2026-10-14-collision) |
| logic-box grids of the snapshot rooms | DRLG state | the box list and box grid that `LogicRegionIdAt` reads. The flood that builds them (§ G) is checked separately at its exit, 378 floods | this spec (§ G), [drlg/preset](preset.md) (`Logicals`) | [C] (fn:sub_0066CA50_LogicBoxesFromGrid@0x0066CA50, run:2026-10-14-collision) |
| barrier grid of the flood | input | the `(w+1)·(h+1)` barrier cells of `LOGIC_BarrierGridBuild` | this spec (§ G2; the rule reproduces every logged grid, but the checker still reads it from the log) | [C] (fn:LOGIC_BarrierGridBuild@0x0066C870, run:2026-10-14-collision) |
| level warp points | modelled, [drlg/warps § E](warps.md#e-warp-points) | the level's warp points (`level+0x1E0`, `+0x204`, count `+0x228`), predicted from the build's room flags at all 1646 `NearWarpTest` calls (levels 4, 29, 38, 44, 76, 77, 78, 106). At the 254 calls in levels 4 and 44 the outdoor room's point was logged until an earlier phase (plan 0026); it now follows from the out room's flags ([outdoor.md § B](outdoor.md#b-the-cell-grid-and-its-bits)) | [drlg/warps](warps.md); outdoor rooms' bits [drlg/outdoor](outdoor.md) | [C] (fn:sub_006423D0_LevelWarpPointsBuild@0x006423D0, fn:sub_0054DB50_NearWarpTest@0x0054DB50, run:2026-10-15-drlg-maze, run:2026-10-15-drlg-outdoor) |
| type-11 point | input | the level's waypoint point that `LevelPointFind` returns, logged at each `NearWarpTest` that reaches it | [drlg/warps § D](warps.md#d-room-flags-and-level-points-from-a-preset-instance) (the point list), `objects` (the waypoint fallback) | [C] (fn:sub_0054DB50_NearWarpTest@0x0054DB50, run:2026-10-14-collision) |
| object marks and `COLL_WHTest` at the object call sites | modelled, this spec (§ E6, § F) and [objects](../objects/README.md) | the object marks of the presets/objects window and the results of `COLL_WHTest` at the object placers' call sites. Both are predicted on the grid model: the objects model of [objects](../objects/README.md) gives each object's class, position and mode, § F makes its mark and § E6 answers its tests. On the objects run all 5859 tests (5767 placer tests with boxes `size + 2`, `+ 6`, `+ 7` and masks `0x3F11`, `0xC01`, plus 92 1×1 gold-pile tests; 4816 blocked, 1043 free) and all 1847 object marks (1835 inside a window, 12 under preset monsters) are predicted, 0 mismatches. The marks that stay logged there are the monsters' (checked by the population model); the gold drop's items (`0x200`) are modelled now ([chain/0002 § 9, plan 0048 Phase 1](../../findings/chain/0002-retirements.md#9-oracle-7-the-gold-piles-items)) | this spec, [objects](../objects/README.md) | [C] (fn:COLL_WHTest@0x0064D800, fn:UNIT_CollMarkRect@0x00620A70, fn:UNIT_GetCollMask@0x006209D0, run:2026-10-15-objects, [drlg/0005 § 14](../../findings/drlg/0005-collision.md#14-plan-0027-phase-2-the-objects-window-on-the-grid-model-2026-10-15)) |
| seed of another room at its first request in a pass | chain state (plan 0048 Phase 1; a seed oracle before) | a frog demon placed by `SpawnPosOnTile` on a near room's tile draws its group and minions from that room's seed: its predicted activation seed, or its seed after its last pass ([chain § Algorithm](../chain/README.md#algorithm) D6); both calls of the world logs predicted | [rng/seeds](../rng/seeds.md) (that room's seed), [chain](../chain/README.md) | [C] (fn:sub_005B2700_SpawnPosOnTile@0x005B2700, run:2026-10-14-collision, [chain/0002 § 8](../../findings/chain/0002-retirements.md#8-oracle-21-another-rooms-seed-in-a-pass)) |

- [C] The DT1 sub-tile bytes are not an input: the model reads them from the DT1 files ([fmt:dt1](../../formats/dt1.md)),
  and every logged tile record matched its file. (fmt:dt1#sub-tile-flags, run:2026-10-14-collision)
- [C] The logs of the spawn run hold no snapshot, warp points or box grids. On them the four tests stay
  value oracles, except the 3887 `SpawnClassCellTest` calls of classes that pass without a test. (plan 0014,
  run:2026-10-13-mon-spawn, run:2026-10-14-collision,
  [monsters/0002 § 9](../../findings/monsters/0002-room-population.md#9-boundary-decision-and-the-phase-2-logging-plan))

## Algorithm

```mermaid
flowchart TD
  act["DRLG_RoomActivate: tiles built (room-tiles)"] --> mrg["bit-2 merges into active neighbours:<br/>TileCollisionUpdate (B)"]
  act --> rc["DUNGEON_RoomCreate"]
  rc --> nl["DUNGEON_NearRoomsBuild (A1)"]
  nl --> mb["COLL_MapBuild: zero, stamp tiles of active near rooms (A2-A3)"]
  mb --> nru["server new-rooms walk: presets, objects<br/>each creation marks (F)"]
  nru --> pass["population pass (monsters/spawn)"]
  pass --> pp["SpawnPosPick: NearWarpTest (I),<br/>LogicRegionIdAt (G4)"]
  pass --> mst["MonSpawnTry per cell: LogicRegionIdAt,<br/>SpawnClassCellTest (H), CollisionTest (E)"]
  mst --> cr["SUnitCreate: marks, post-create refresh (F)"]
  cr --> mst
```

### A. The grid build at activation

```mermaid
flowchart LR
  e["tile entry of an active near room"] --> o{"top-left subtile<br/>inside this room?"}
  o -->|"no"| skip["not stamped here"]
  o -->|"yes"| st["OR the 25 sub-tile bytes,<br/>byte row 4 to map row 0"]
  st --> fl["OR entry-flag bits over the 5 x 5 block:<br/>0x02 to 0x10, 0x40 to 0x01, 0x80 to 0x04"]
```

```
A1. NearRoomsBuild(R):                                            [C] (fn:DUNGEON_NearRoomsBuild@0x00619800, run:2026-10-14-collision)
      R.near ← the DRLG room's near list (DRLG +0x08, count +0x2C), in order,
               keeping the entries whose active room (DRLG +0x30) exists
      ; the DRLG room's +0x30 is set before, so R is in its own list
      for each active neighbour N ≠ R in R.near:
        rebuild N.near the same way (it now holds R); N's grid is not touched

A2. MapBuild(R):                                                  [C] (fn:COLL_MapBuild@0x0064C900, struct:CollMap+0x20, run:2026-10-14-collision)
      (x0, y0, w, h): i32 ← R's subtile rectangle                  ; = the DRLG room's tile rectangle × 5
      cells: u16[w·h] ← 0                                          ; cell (x, y) at cells[(y − y0)·w + (x − x0)]
      for N in R.near:                                             ; near-list order; self included
        (tx, ty) ← N's tile origin (N's CollMap +0x10, +0x14)
        StampList(R, N.floors, tx, ty)
        StampList(R, N.walls, tx, ty)                              ; every orientation not floor or shadow, roofs (15) included
        StampList(R, N.shadows, tx, ty)                            ; orientation 13

A3. StampList(R, entries, tx, ty):                                [C] (fn:COLL_StampTileList@0x0064C790, fn:COLL_StampTile@0x0064C4C0, fn:COLL_OrTileBlock@0x0064C700, run:2026-10-14-collision)
      for e in entries:                                            ; up to the used count
        sx: i32 ← (e.x + tx)·5;  sy: i32 ← (e.y + ty)·5            ; the entry's top-left subtile
        if not (x0 ≤ sx < x0 + w and y0 ≤ sy < y0 + h): continue   ; half-open
        b: u8[25] ← e.tile's sub-tile bytes                        ; DT1 record +0x28
        for r in 0 ..< 5, c in 0 ..< 5:
          cells[(sy − y0 + r)·w + (sx − x0 + c)] |= b[(4 − r)·5 + c]    ; rows reversed
        v: u16 ← (e.flags & 0x02 ? 0x10 : 0) | (e.flags & 0x40 ? 0x01 : 0) | (e.flags & 0x80 ? 0x04 : 0)
        if v ≠ 0: OR v into the same 5 × 5 cells
```

Step notes:

A1. [C] Only the near list's **active** rooms take part, so the grid depends on which neighbours were active when R was
activated. (fn:DUNGEON_NearRoomsBuild@0x00619800, run:2026-10-14-collision)

A2. [C] There are no border cells: the grid is exactly the room's subtile rectangle. The allocation has `2·h` slack cells after
the grid, which no code read addresses. Nothing is skipped for its orientation or for the hidden flag `0x08`. Orientation
enters only through entry flag `0x02`. (fn:COLL_MapBuild@0x0064C900, fn:DUNGEON_GetWallTiles@0x006196A0,
fn:DUNGEON_GetFloorTiles@0x00619660, fn:DUNGEON_GetShadowTiles@0x006196E0, run:2026-10-14-collision)
[C] The overwrite form `COLL_SetTile` exists, but the build always passes 0 and takes the OR path. Each of the 5434
activation dumps whose tiles all have TL records equals the OR build; an overwrite build would differ in 3789 of them
(641 892 cells), so the logs tell the two forms apart. (fn:COLL_SetTile@0x0064C640, fn:COLL_MapBuild@0x0064C900,
fn:COLL_StampTile@0x0064C4C0, run:2026-10-14-collision, run:2026-10-15-objects,
[drlg/0005 § Plan 0038 batch S4a](../../findings/drlg/0005-collision.md#plan-0038-batch-s4a-2026-10-16))

A3. [C] An entry's position is relative to its **own** DRLG room, whose tile origin is read from that room's map. Rooms are
tile-aligned, so a tile whose top-left subtile is inside R lies wholly inside R, and the stamp needs no upper clip. The OR
order does not change the result. (fn:COLL_StampTileList@0x0064C790, struct:RoomTileEntry+0x08,
fn:sub_00619DF0_RectContainsPt@0x00619DF0, run:2026-10-14-collision) [C] The entry flags come from
`RoomTileSetFlags`: `0x02` for orientations 8–11 and for cell bit 28, `0x40` for cell bit 17, `0x80` for cell bit 16. The run
saw `0x40` (grid `0x01`) over 21 176 tiles and `0x02` (grid `0x10`) over 4962. (fn:sub_0066DB20_RoomTileSetFlags@0x0066DB20,
struct:RoomTileEntry+0x14, run:2026-10-14-collision) [C] `0x80` ORs `0x04` over the tile: in Harrogath (109) two kept logs hold
88 entries with the flag in 16 activation dumps, and 1 044 cells of those dumps match only with the `0x04` OR; every dump is
exact cell for cell. (fn:sub_0066DB20_RoomTileSetFlags@0x0066DB20, fn:COLL_MapBuild@0x0064C900, run:2026-10-19-h5b-objects,
run:2026-10-21-sweep-monsters-a, run:2026-10-27-sweep-collision)

**Activation order.** A DRLG room's cell grids are (w+1)×(h+1): column `w` and row `h` are the border tiles, built unless
`KillEdge` applies ([room-tiles](room-tiles.md)). Their top-left subtile lies in the right or bottom neighbour. So:

- [C] R's grid holds R's own tiles at columns 0..w−1 and rows 0..h−1, plus the border tiles of each left or top neighbour that is
  **already active** when R activates. (fn:COLL_MapBuild@0x0064C900, fn:sub_0066EC10_RoomCellsBuild@0x0066EC10, run:2026-10-14-collision)
- [C] A grid is never re-stamped when a neighbour activates later. If the right or bottom neighbour is already active when R
  activates, R's border tiles reach no grid at all: the run had 702 such rooms and 5970 border tiles stamped nowhere, 112 cells of
  the earlier rooms that those tiles would have changed. If that neighbour activates later, R's border tiles reach its grid when
  it builds. (fn:DUNGEON_NearRoomsBuild@0x00619800, run:2026-10-14-collision)
- [C] A cell on R's first column or row can therefore hold a tile from R and one from the neighbour (the same DS1 or maze cell,
  built by both rooms), OR-ed together. (fn:COLL_StampTileList@0x0064C790, run:2026-10-14-collision)

### B. Later tile writes

```
B1. TileCollisionUpdate(activeRoom, entry, newTile):              [I] (fn:sub_0064C860_TileCollisionUpdate@0x0064C860, fn:COLL_ClearTile@0x0064C580)
      r ← RoomAtSubtile(activeRoom, the entry's top-left subtile)  ; § C
      if r = none: return
      AND-NOT the 25 bytes of the entry's current tile (+0x18) into r's cells, rows reversed
      if newTile ≠ none: OR newTile's 25 bytes into the same cells
```

- [C] The only caller is `Bit2TileMerge`, at three call sites (0x0066E822, 0x0066E8B6 and 0x0066E916): two reference
  scans list the same three. (fn:sub_0066E740_Bit2TileMerge@0x0066E740,
  fn:sub_0064C860_TileCollisionUpdate@0x0064C860, [drlg/0005 § Plan 0038 batch S4b](../../findings/drlg/0005-collision.md#plan-0038-batch-s4b-2026-10-16))
- [I] It runs during a new room's tile build, and only for a neighbour that is active. The three
  call sites: an orientation-3 entry merged into another orientation, whose orientation-4 partner becomes hidden and is cleared
  with no re-stamp (`0x0066E822`); an entry turned into orientation 3, which gets `0xC008` and is cleared with no re-stamp, while the
  new orientation-3 tile goes to the building room (`0x0066E8B6`); a re-picked tile, cleared and re-stamped (`0x0066E916`).
  (fn:sub_0066E740_Bit2TileMerge@0x0066E740, fn:sub_0064C860_TileCollisionUpdate@0x0064C860)
- [I] The clear is a plain AND-NOT, so it also removes the same bits that another tile stamped into those cells (for example a
  floor's bit 0 under a wall). An entry that was already hidden when a later room stamps it is stamped in full.
  (fn:COLL_ClearTile@0x0064C580, fn:COLL_StampTileList@0x0064C790)
- [C] The function is called from `Bit2TileMerge` with the active room, the entry and its old and new tiles. The collision run
  had 4 calls, each with the tile's top-left in no active room. The collision sweep had 37 (22 in the Jail), every one
  returning to the re-pick site, and in each no room reachable from the hint held the entry's top-left subtile.
  None of the 41 wrote anything, so its clear and re-stamp are unreached (Open questions).
  (fn:sub_0064C860_TileCollisionUpdate@0x0064C860, fn:sub_0066E740_Bit2TileMerge@0x0066E740, 0x0066E91B, run:2026-10-14-collision,
  run:2026-10-27-sweep-collision)

### C. Cell access and the out-of-room values

```
C1. RoomAtSubtile(hint, x, y) → room | none:                      [C] (fn:sub_00463740_RoomAtSubtile@0x00463740, run:2026-10-14-collision)
      if hint holds (x, y) (half-open): return hint
      for n in hint.near: if n holds (x, y): return n              ; near-list order
      return none

C2. Cell(hint, x, y) → u16 | none:                                [C] (fn:DUNGEON_GetCollMap@0x0061A010, run:2026-10-14-collision)
      r ← RoomAtSubtile(hint, x, y)
      if r = none or r has no map or no cells: return none
      return r.cells[(y − r.y0)·r.w + (x − r.x0)]
```

- [C] A cell of an active room that is not in the hint's near list counts as "no room". (fn:sub_00463740_RoomAtSubtile@0x00463740,
  run:2026-10-14-collision)
- [C] When no cell is found, the one-cell test returns `0x27` **unmasked**, and so does the rectangle test for a piece whose
  top-left has no room. The plus test returns **the mask** when its centre has no room. Writes to a missing cell are
  dropped. (fn:COLL_CellTest@0x0064D450, fn:COLL_CellTestNb@0x0064CA50, fn:COLL_RectTest@0x0064CEB0, fn:COLL_PlusTest@0x0064D100,
  run:2026-10-14-collision)
- [C] Nothing writes `0x27` into a grid. It is only a return value. (fn:COLL_CellTest@0x0064D450, run:2026-10-14-collision)

### D. The u16 word, bit by bit

```mermaid
packet-beta
  title Collision cell (u16), bit 0 first
  0: "walk"
  1: "b1"
  2: "b2"
  3: "b3"
  4: "b4"
  5: "b5"
  6: "missile"
  7: "player"
  8: "monster"
  9: "item"
  10: "object"
  11: "door"
  12: "centre"
  13: "NPC ctr"
  14: "b14"
  15: "corpse"
```

Writers and readers, as the code read names them. The readers are the spawn masks (`0x3C01` for `spawnCol` 0 and 4+, `0x01C0`
for 1, `0x3F11` for 2, `0` for 3), the out-of-room value `0x27`, and the move masks of § F, which are named only.

| Bit | Mask | Writers | Readers | Tag |
|---:|---|---|---|---|
| 0 | `0x0001` | DT1 sub-tile bit 0; entry flag `0x40` over the tile | `0x3C01`, `0x3401`, `0x1C09`, `0x3F11`; in `0x27` | [C] (fn:COLL_StampTileList@0x0064C790, run:2026-10-14-collision: 956 rejections) |
| 1 | `0x0002` | DT1 sub-tile bit 1; doors with `BlocksVis` | no spawn mask; in `0x27`; the line test (named) | [C] the writers (fn:COLL_StampTileList@0x0064C790, fn:UNIT_GetCollMask@0x006209D0, run:2026-10-14-collision, run:2026-10-15-objects: 195 834 tile cells, 12 `0x806` door marks; [drlg/0005 § S4a](../../findings/drlg/0005-collision.md#plan-0038-batch-s4a-2026-10-16)) |
| 2 | `0x0004` | DT1 sub-tile bit 2; entry flag `0x80`; objects with `BlockMissile` | flying `0x1804`, wraith `0x804`; in `0x27` | [C] the writers (fn:COLL_StampTileList@0x0064C790, fn:UNIT_GetCollMask@0x006209D0, run:2026-10-14-collision, run:2026-10-15-objects: 1 446 257 tile cells, 21 `0x404` object marks; run:2026-10-19-h5b-objects, run:2026-10-21-sweep-monsters-a: entry flag `0x80`, counted at run:2026-10-27-sweep-collision, § A3) |
| 3 | `0x0008` | none: no stock DT1 sub-tile has bit 3 and no writer's mask holds it (below) | player `0x1C09` | [I] (fn:PATH_DynamicCreate@0x00649D00, fn:COLL_StampTile@0x0064C4C0, fn:UNIT_GetCollMask@0x006209D0) |
| 4 | `0x0010` | DT1 sub-tile bit 4 (`tombsteps.dt1` only); entry flag `0x02` over the tile | `0x3F11` | [C] (fn:COLL_StampTileList@0x0064C790, fn:sub_005B2A00_MonSpawnTry@0x005B2A00, run:2026-10-14-collision, run:2026-10-15-objects: 775 275 cells; [drlg/0005 § S4a](../../findings/drlg/0005-collision.md#plan-0038-batch-s4a-2026-10-16)) |
| 5 | `0x0020` | DT1 sub-tile bit 5 | no listed mask; in `0x27` | [C] (fn:COLL_StampTile@0x0064C4C0, run:2026-10-14-collision, run:2026-10-15-objects: 10 139 cells) |
| 6 | `0x0040` | missiles with Missiles `Collision` ≠ 0 | `0x01C0` | [C] (fn:PATH_SetMarkMask@0x00648C30, fn:sub_005B2A00_MonSpawnTry@0x005B2A00, run:2026-10-14-collision, run:2026-10-15-objects: 5850 mask changes, classes 69, 413, 423) |
| 7 | `0x0080` | players | `0x01C0` | [C] (fn:PATH_DynamicCreate@0x00649D00, fn:COLL_PatternMark@0x0064EA90, run:2026-10-14-collision, run:2026-10-15-objects: 1162 whole pluses in the pass-entry snapshots) |
| 8 | `0x0100` | live monsters; `deadCol` 1 corpses, which keep the live mark ([§ F5](#f5-corpse-marks-by-copy-of-the-grid)) | `0x01C0`, `0x3F11`, `SpawnPosOnTile`'s centre test | [C] live monsters (fn:COLL_PatternMark@0x0064EA90, fn:sub_005B2700_SpawnPosOnTile@0x005B2700, run:2026-10-14-collision); [C] `deadCol` 1 on the client's copy (0x004B05DB, 0x004B09FB, run:2026-10-14-collision: 12 `deadCol`-test lines) and on the server's for classes 403 and 404 (0x005A65CD, run:2026-11-04-path-2: 18 dead) |
| 9 | `0x0200` | ground items | `0x3F11` | [C] (fn:UNIT_GetCollMask@0x006209D0, fn:UNIT_CollMarkRect@0x00620A70, run:2026-10-27-sweep-collision: 271 item marks) |
| 10 | `0x0400` | objects (not portals) | `0x3C01`, `0x3401`, `0x1C09`, `0x3F11` | [C] (fn:UNIT_GetCollMask@0x006209D0, run:2026-10-14-collision: 12 rejections) |
| 11 | `0x0800` | doors with `BlocksVis` or `BlockMissile` | `0x3C01`, `0x1C09`, `0x1804`, `0x804`, `0x3F11`; not `0x3401` (`opendoors`) | [C] doors with `BlocksVis` (fn:UNIT_GetCollMask@0x006209D0, run:2026-10-15-objects: 12 `0x806` marks); [I] `BlockMissile` alone, which no stock door has (fn:UNIT_GetCollMask@0x006209D0, tbl:Objects.txt:BlockMissile) |
| 12 | `0x1000` | players and monsters, patterns 1 and 2 | `0x3C01`, `0x3401`, `0x1C09`, `0x1804`, `0x3F11` | [C] (fn:COLL_PatternMark@0x0064EA90, run:2026-10-14-collision: 306 rejections) |
| 13 | `0x2000` | patterns 3 and 4 (who takes them: F2, whose `MonIsNpc` parts carry their own tags) | `0x3C01`, `0x3401`, `0x3F11` | [C] (fn:COLL_PatternMark@0x0064EA90, run:2026-10-27-sweep-collision: 2 336 marks, 1 581 unmarks) |
| 14 | `0x4000` | none: outside a tile byte, and no writer's mask holds it (below) | none | [I] (fn:COLL_PatternMark@0x0064EA90, fn:COLL_StampTile@0x0064C4C0, fn:UNIT_GetCollMask@0x006209D0) |
| 15 | `0x8000` | corpses, by copy ([§ F5](#f5-corpse-marks-by-copy-of-the-grid)): on the client's, `deadCol` 0 monsters a plus; on the server's, `deadCol` 0 monsters and class 194 in mode 14 a 3×3, and a monster re-created dead the 3×3 then the plus; a monster relocated dead the plus and a dead player a 3×3, both the server's. Also portal objects | no listed mask | [C] the client's plus (0x004B05E3, 0x004B0A05, run:2026-10-14-collision, run:2026-11-04-path-2); [C] the server's 3×3 (0x005A65D9, 0x005CAF8E, fn:sub_00649F70_UnitCorpseColl@0x00649F70, run:2026-11-04-path-2); [C] the re-created sequence ([drlg/lifecycle § H5](lifecycle.md#h5-the-grid-marks-of-a-re-created-monster), run:2026-10-21-chain2); [C] portals (fn:UNIT_GetCollMask@0x006209D0, run:2026-10-15-objects: 2 marks); [I] the relocated and the player's (0x00554B78, 0x0057F367) |

- [C] For the spawn test this means: tiles block through bit 0 only, or bits 0 and 4 under `0x3F11`. Earlier monsters block a
  default-mask (`0x3C01`) spawn **only through their `0x1000` cells**: the centre of a size-1 or size-2 monster, the plus of a
  size-3 monster. The monster bit `0x100` is not in `0x3C01`, so the rest of a footprint does not block. The run accepted 67
  placements whose footprint held a cell of exactly `0x100`. (fn:sub_0064D9B0_CollisionTest@0x0064D9B0, fn:COLL_PatternMark@0x0064EA90,
  run:2026-10-14-collision)
- [C] Bits 1, 2 and 5 reach a spawn result only through the unmasked `0x27`: the run's 94 rejections with one of them were
  all from that value (83 results exactly `0x27`). (fn:COLL_CellTest@0x0064D450, run:2026-10-14-collision)
- [I] **Nothing writes bits 3 and 14 on stock data.** `COLL_StampTile` ORs the DT1 sub-tile byte unmasked, so bit 14 can never
  come from a tile, and bit 3 only from a sub-tile byte with bit 3, which no stock DT1 has (0 of 411 400 sub-tiles,
  [dt1.md § Sub-tile flags survey](../../formats/dt1.md#sub-tile-flags-survey-plan-0017-phase-0)); the entry-flag OR of
  `StampTileList` adds only `0x10`, `0x01` and `0x04`. None of the 103 call sites of the 16 grid writers passes a mask with
  bit 3 or 14, and `UNIT_GetCollMask` returns none (type 5 `0x1`, items `0x200`, objects `0x806`/`0x400`/`0x804`/`0x404`/`0x8000`,
  players, monsters and missiles the path's current mask, itself set by these calls). So the player move mask's bit 3 never
  meets a set cell, and bit 14 has neither writer nor reader. (0x0064C553, fn:COLL_StampTile@0x0064C4C0,
  fn:COLL_StampTileList@0x0064C790, fn:UNIT_GetCollMask@0x006209D0, fn:PATH_SetMarkMask@0x00648C30,
  [drlg/0005 § Plan 0039 batch P1a](../../findings/drlg/0005-collision.md#q6-no-writer-sets-grid-bits-3-0x0008-or-14-0x4000))
- [I] The names in the diagram are the writers' names. What bits 1, 2, 3, 5 and 14 mean to movement, missiles and line of sight
  is for the readers, which are not read. No admissible community source numbers the DT1 bits beyond bit 0.
  (fn:COLL_LineTest@0x0064E260, [drlg/0005 § Leads used](../../findings/drlg/0005-collision.md#leads-used))

### E. `CollisionTest` by size

```mermaid
flowchart TD
  s{"size"} -->|"0 or 1"| c1["CellTest: one cell"]
  s -->|"2"| c2["PlusTest: centre and 4 neighbours"]
  s -->|"3"| c3["RectTest: 3 x 3 square"]
  s -->|"other"| c4["0xFFFF"]
  c1 --> m{"cell found?"}
  m -->|"no"| r27["0x27 unmasked"]
  m -->|"yes"| rv["cell AND mask"]
```

```
E1. CollisionTest(hint, x, y, size, mask: u16) → u16:             [C] sizes 2 and 3 (fn:sub_0064D9B0_CollisionTest@0x0064D9B0, run:2026-10-14-collision)
      size 0, 1: return CellTest(hint, x, y, mask)                 ; [C] (fn:sub_0064D9B0_CollisionTest@0x0064D9B0, run:2026-10-27-sweep-collision: 36 tests)
      size 2:    return PlusTest(hint, x, y, mask)
      size 3:    return RectTest(hint, {x−1, y−1, x+1, y+1}, mask)
      other:     return 0xFFFF                                     ; [I] no stock size (fn:sub_0064D9B0_CollisionTest@0x0064D9B0)

E2. CellTest(hint, x, y, mask):                                   [C] (fn:COLL_CellTest@0x0064D450, fn:COLL_CellTestNb@0x0064CA50, run:2026-10-14-collision)
      v ← Cell(hint, x, y)                                         ; § C
      return 0x27 if v = none else v & mask

E3. PlusTest(hint, x, y, mask):                                   [C] (fn:COLL_PlusTest@0x0064D100, run:2026-10-14-collision)
      r ← RoomAtSubtile(hint, x, y)
      if r = none or r has no cells: return mask
      edge: u32 ← (x = r.x0) | (y = r.y0) << 1 | (x = r.x0 + r.w − 1) << 2 | (y = r.y0 + r.h − 1) << 3
      if edge ∈ {5, 7, 10, 11, 13, 14, 15}: return mask             ; a room one cell wide or high
      res ← 0
      for (dx, dy) in (0, 0), (−1, 0), (1, 0), (0, −1), (0, 1):
        if the edge bit for that side puts (x+dx, y+dy) outside r:  ; bit 1 left, 2 top, 4 right, 8 bottom
          res ← res | CellTest(r, x+dx, y+dy, mask)                 ; another room, or 0x27
        else:
          res ← res | (r.cells at (x+dx, y+dy)) & mask
      return res

E4. RectTest(hint, Q = {left, top, right, bottom} inclusive, mask):   [C] (fn:COLL_RectTest@0x0064CEB0, fn:COLL_RectSplit@0x0064CDF0, run:2026-10-14-collision)
      r ← RoomAtSubtile(hint, Q.left, Q.top)
      if r = none or r has no map: return 0x27                    ; [I] the map's cell pointer (0x0064CEDE) is not tested: with a null
                                                                  ; one fn:COLL_RectTestInMap@0x0064CC30 reads 0 + 2·index (0x0064CCA0),
                                                                  ; a fault in the game; whether a stock map has one is not read
                                                                  ; (run:2026-11-16-sweep2-s7e, family ffn)
      pieces ← RectSplit(Q, r);  if pieces is empty: return 0x27
      res ← OR over the cells of pieces[0] of (cell & mask)
      for k ≥ 1: res ← res | RectTest(r, pieces[k], mask)          ; recursive, hint = r
      return res

E5. RectSplit(Q, r):                                              [C] (fn:COLL_RectSplit@0x0064CDF0, run:2026-10-14-collision)
      if Q.top > Q.bottom or Q.left > Q.right: return []
      p0 ← Q
      if Q.right ≥ r.x0 + r.w:  p0.right ← r.x0 + r.w − 1;  add {r.x0 + r.w, Q.top, Q.right, Q.bottom}
      if Q.bottom ≥ r.y0 + r.h: p0.bottom ← r.y0 + r.h − 1;  add {p0.left, p0.bottom + 1, p0.right, Q.bottom}
      return [p0, the added pieces in that order]

E6. WHTest(hint, x, y, w, h, mask) → u16:                         [C] (fn:COLL_WHTest@0x0064D800, run:2026-10-15-objects)
      if w ≤ 1 and h ≤ 1:                                          ; signed compares
        return CellTest(hint, x, y, mask)                           ; E2, through COLL_CellTestNb
      l ← x − (w >> 1);  t ← y − (h >> 1)
      return RectTest(hint, {l, t, l + w − 1, t + h − 1}, mask)     ; E4
```

- [C] A non-zero result rejects the cell in `MonSpawnTry`
  ([monsters/spawn § H](../monsters/spawn.md#h-placement-spawnpospick-and-monspawntry), which also has the request flag `0x80` that skips the test). The run's 1764 calls were size 2 with
  `0x3C01` (1276), size 3 with `0x3C01` (478) and size 3 with `0x3F11` (10). (fn:sub_005B2A00_MonSpawnTry@0x005B2A00,
  run:2026-10-14-collision)
- [C] **Sizes 0 and 1 are one-cell tests.** In the presets window of run:2026-10-27-sweep-collision, 26 size-0 tests (classes 327,
  517 `catapultspotter2`, 545 `baaltaunt`; 17 results 0, 9 non-zero) and 10 size-1 tests (228 `sarcophagus`, 371; 9 and 1) were
  predicted by the one-cell test; in 4 size-0 cases and 1 size-1 case a plus test on the same cells would have given non-zero
  where the game gave 0. The pass's own sizes are 2 and 3. (fn:sub_0064D9B0_CollisionTest@0x0064D9B0,
  fn:sub_005B2A00_MonSpawnTry@0x005B2A00, run:2026-10-27-sweep-collision)
- [C] The pool's footprints: over the 365 MonStats classes that the Levels `mon`, `nmon` and `umon` columns name, MonStats2
  `SizeX` is 2 for 240, 3 for 124 and 0 for `baaltaunt`. (tbl:MonStats2.txt:SizeX, fn:sub_005B2A00_MonSpawnTry@0x005B2A00,
  [drlg/0005 § Plan 0038 batch S4b](../../findings/drlg/0005-collision.md#plan-0038-batch-s4b-2026-10-16)) [I] A size-0 monster
  marks nothing (pattern 0, F2). (fn:COLL_PatternMark@0x0064EA90)
- [C] `WHTest` is the object placers' test ([objects](../objects/README.md)). On the objects run it answered 5767
  placement tests (boxes `size + 2`, `+ 6`, `+ 7`; masks `0x3F11` and `0xC01`) and 92 1×1 gold-pile tests (`0x3F11`, the cell
  path) on the grid model, 4816 blocked and 1043 free, 0 mismatches. (fn:COLL_WHTest@0x0064D800, fn:COLL_RectTest@0x0064CEB0,
  fn:COLL_CellTestNb@0x0064CA50, run:2026-10-15-objects)
- [C] **A rectangle test with a footprint cell in no room reachable from the hint returns `0x27` unmasked** through `WHTest`
  too: a rectangle result with `(r & 0x27) = 0x27` and bits outside the mask. The objects run held 514 of them, at four call sites in
  levels 3–125, and the second objects run 734 more, all predicted
  by the piece logic of E4: the first piece's room by `RoomAtSubtile` from the hint, the right and bottom pieces from that room.
  (fn:COLL_RectTest@0x0064CEB0, fn:COLL_RectSplit@0x0064CDF0, fn:COLL_WHTest@0x0064D800, 0x005504B3, 0x0055062D, 0x00550B89,
  0x0055029E, run:2026-10-15-objects, run:2026-10-19-h5b-objects, [drlg/0005 § Plan 0038 batch H5b](../../findings/drlg/0005-collision.md#plan-0038-batch-h5b-run2026-10-19-h5b-objects))
- [I] Movement uses a second numbering, the pattern (path `+0x48`): `COLL_PatternTest` tests pattern 0 as one cell, 1, 3 and 5 as
  the plus, 2 and 4 as the 3×3 square, and returns `0xFFFF` for any other. `COLL_PatternTestBool` is its boolean form.
  (fn:COLL_PatternTest@0x0064D870, fn:COLL_PatternTestBool@0x0064D910)

### F. Unit marks

```mermaid
stateDiagram-v2
  direction LR
  created: created, pattern by size
  refreshed: pattern refreshed
  srvCorpse: server's copy, 3x3 of 0x8000, record pattern and mask kept
  cliCorpse: client's copy, pattern 5, plus of 0x8000
  kept: either copy, the live 0x100 mark kept
  srvRecreated: server's copy, 3x3 of 0x8000, then pattern 5, plus of 0x8000
  srvRelocated: server's copy, plus at the new place, old cells left
  [*] --> created: SUnitCreate, flag bit 0
  created --> refreshed: post-create refresh
  refreshed --> refreshed: move, unmark then mark
  refreshed --> srvCorpse: dies, deadCol 0
  refreshed --> srvCorpse: class 194, skill start 43, mode 14
  refreshed --> cliCorpse: dies, deadCol 0
  refreshed --> kept: dies, deadCol 1
  created --> srvRecreated: re-created dead, deadCol 0
  created --> kept: re-created dead, deadCol 1
  srvCorpse --> srvRelocated: relocated dead
```

```
F1. UNIT_CollMark(u):                                             [C] monsters (fn:UNIT_CollMark@0x00649400, run:2026-10-14-collision)
      player (0), monster (1): PatternMark(room(u), x, y, u.path.pattern, u.path.markMask)
      object (2):              RectOrWH(room(u), x, y, SizeX(u), SizeY(u), CollMask(u))      ; [C] (fn:UNIT_CollMarkRect@0x00620A70, run:2026-10-15-objects)
      types 3, 4, 5:           SizeMark(room(u), x, y, UNIT_GetSizeX(u), CollMask(u))        ; [C] missiles (fn:COLL_SizeMark@0x0064EA00, run:2026-10-14-collision); [I] types 4 and 5 (fn:COLL_SizeMark@0x0064EA00)

F2. PatternMark(r, x, y, p, m):                                   [C] patterns 1, 2, 5 (fn:COLL_PatternMark@0x0064EA90, run:2026-10-14-collision)
      0: nothing
      1: PlusOr(m);    if m ≠ 0: CellOr(x, y, 0x1000)
      2: Square3Or(m); if m ≠ 0: PlusOr(0x1000)
      3: PlusOr(m);    if m ≠ 0: CellOr(x, y, 0x2000)              ; [C] (fn:COLL_PatternMark@0x0064EA90, run:2026-10-27-sweep-collision: 2 330 marks)
      4: Square3Or(m); if m ≠ 0: PlusOr(0x2000)                    ; [C] (fn:COLL_PatternMark@0x0064EA90, run:2026-10-27-sweep-collision: 6 marks)
      5: PlusOr(m)

F3. SizeMark(r, x, y, s, m):                                      [C] sizes 1 and 2 (fn:COLL_SizeMark@0x0064EA00, run:2026-10-14-collision, run:2026-10-15-objects); [I] the others (fn:COLL_SizeMark@0x0064EA00)
      1: CellOr(m);  2: PlusOr(m);  3: Square3Or(m);  else nothing

F4. RectOrWH(r, x, y, w, h, m):                                   [C] (fn:COLL_RectOrWH@0x0064DE30, run:2026-10-15-objects)
      if w = 1 and h = 1: CellOr(x, y, m)
      else: l ← x − (w >> 1);  t ← y − (h >> 1)                    ; unsigned halving
            RectOr({l, t, l + w − 1, t + h − 1}, m)
```

Step notes:

F1. [C] **An item on the ground is not marked through the `SizeMark` branch at its creation.** Every logged item mark went
through `UNIT_CollMarkRect`'s `RectOrWH` call (0x00620ACA) with `w = h = 1` and mask `0x200`: 85 marks in the logged windows of
run:2026-10-14-collision and run:2026-10-15-objects, and 271 in run:2026-10-27-sweep-collision, whose before and after cells
show each setting `0x200` on its one cell only. The
`SizeMark` call of `UNIT_CollMark` (0x0064954C), the other item path, was not reached. (fn:UNIT_CollMarkRect@0x00620A70,
fn:COLL_RectOrWH@0x0064DE30, fn:UNIT_GetCollMask@0x006209D0, run:2026-10-14-collision, run:2026-10-15-objects,
run:2026-10-27-sweep-collision, [drlg/0005 § Plan 0038 batch H5d](../../findings/drlg/0005-collision.md#plan-0038-batch-h5d-run2026-10-27-sweep-collision))

F1. [C] Every OR and AND-NOT looks each cell's room up on its own through `RoomAtSubtile` with the unit's room as hint
(`PlusOr` makes five lookups; the rectangle forms split like § E5). A footprint therefore spans room edges, and its cells
outside every reachable room are dropped. Unmarking ORs nothing back: it is the same footprint with AND-NOT, and no bit is
reference-counted, so unmarking one unit clears a `0x1000` that an overlapping unit also set; [§ F7](#f7-no-bit-is-reference-counted-the-grid-is-the-result-of-its-operations-in-order) has the cases. (fn:COLL_PlusOr@0x0064DC80,
fn:COLL_PatternUnmark@0x0064EC10, fn:UNIT_CollUnmark@0x00649560, run:2026-10-14-collision)

F2. [C] **Pattern from size** (`PATH_PatternFromSize`, at path creation, at the refresh and at revival): `g_CollPatternBySize`
(Constants), except that a monster for which `MonIsNpc` holds and MonStats flag 9 (`interact`, `+0x0D` bit 1, through
`MONSTATS_FlagTest`) is clear takes 3 instead of 1 and 4 instead of 2. (fn:PATH_PatternFromSize@0x00648580,
data:g_CollPatternBySize@0x006EB3DC, fn:MONSTATS_FlagTest@0x00457490, run:2026-10-14-collision, run:2026-10-27-sweep-collision)
`MonIsNpc` holds when MonStats `+0x0D` bit 0 (`npc`) or bit 2 (`inTown`) is set, and otherwise when the unit's `+0xC4` bit 31
is set (0x0063E89A–0x0063E8BD). Its three parts carry their own tags:

- [C] **The `inTown` half.** On every creation mark of the 1 339 logs (38 338 marks, wraiths' pattern 5 apart), this rule gives
  0 mismatches; reading `npc` alone misses 254, among them `cow` (179, `inTown` only, size 3 → pattern 4), `act3hire` (359),
  `act5barb1` (522) and `injuredbarb1`–`3` (567–569, pattern 3). (fn:sub_0063E860_MonIsNpc@0x0063E860, fn:PATH_PatternFromSize@0x00648580,
  fn:MONSTATS_FlagTest@0x00457490, tbl:MonStats.txt:inTown, tbl:MonStats.txt:interact, run:2026-10-27-sweep-collision,
  [drlg/0005 § Plan 0038 batch H5d](../../findings/drlg/0005-collision.md#plan-0038-batch-h5d-run2026-10-27-sweep-collision))
- [I] **The `npc` half.** Every upgraded class met has `inTown`, and the five stock rows with `npc` and without `inTown` (406
  `izualghost`, 527 `drehyaiced`, 537–539 `ancientstatue1`–`3`) all have `interact`, so an `inTown`-only reading also scores 0
  mismatches; the `npc` test (bit 0 of `+0x0D`, at 0x0063E89E) rests on the code read. (fn:sub_0063E860_MonIsNpc@0x0063E860,
  tbl:MonStats.txt:npc)
- [I] **The unit's `+0xC4` bit 31 branch**: no creation separated it. (fn:sub_0063E860_MonIsNpc@0x0063E860)

**Footprints and masks by unit.** Sizes come from `UNIT_GetSizeX`: player 2, monster MonStats2 `SizeX` (s8), object Objects
`SizeX`, missile Missiles `+0x18A`, item 1, type 5 0; only objects read a Y size. [C] for every type but the player: monster
patterns by `SizeX` 0, 1 or 2 in 9213 compared creation marks, objects' `SizeX` × `SizeY` rectangles in the objects windows,
the missile path size equal to `+0x18A` in all 5850 mask changes, items 1 × 1, type 5 nothing (fn:UNIT_GetSizeX@0x00620510,
fn:UNIT_GetSizeY@0x006205A0, run:2026-10-14-collision, run:2026-10-15-objects). [I] The player's size 2: it cannot be told
from size 1, since both give pattern 1. (fn:UNIT_GetSizeX@0x00620510)

| Unit | Footprint | Mark mask | Move test mask (named) | Tag |
|---|---|---|---|---|
| player | pattern 1 (size 2) | `0x80` | `0x1C09` | [C] pattern and mark (fn:PATH_DynamicCreate@0x00649D00, fn:COLL_PatternMark@0x0064EA90, run:2026-10-14-collision, run:2026-10-15-objects: 1162 pluses); the move mask is named only |
| monster | pattern by `SizeX` (F2); a wraith (`BaseId` 38) pattern 5 at creation, pattern by `SizeX` after the post-create refresh | `0x100` | `flying` `0x1804`, `opendoors` `0x3401`, else `0x3C01`; wraith `0x804` | [C] marks (fn:PATH_DynamicCreate@0x00649D00, fn:sub_00649CA0_PathPatternRefresh@0x00649CA0, run:2026-10-14-collision); [I] move masks (fn:PATH_MonTestMask@0x00648480) |
| dead monster, MonStats2 `deadCol` 0, client's copy | pattern 5 (plus) | `0x8000` | — | [C] (fn:sub_00649F70_UnitCorpseColl@0x00649F70, 0x004B05E3, 0x004B0A05, run:2026-10-14-collision, run:2026-11-04-path-2) |
| dead monster, `deadCol` 0, server's copy | 3×3 square, `RectOrWH(x, y, 3, 3)`, from mode 0 on; the record's pattern and mask stay | `0x8000` in the cells; the record's mask stays `0x100` | — | [C] (0x005A65D9, 0x00649FD8, run:2026-11-04-path-2: 1 527 corpse-mark lines) |
| dead monster, `deadCol` 1, either copy | unchanged: the corpse call is skipped and the live mark stays | `0x100` | — | [C] on the client's copy (0x004B05DB, 0x004B09FB, run:2026-10-14-collision: 12 `deadCol`-test lines); [C] on the server's for classes 403 and 404 (0x005A65CD, run:2026-11-04-path-2: 18 dead); [I] class 273 on the server's (0x005A65CD) |
| monster re-created dead, `deadCol` 0, server's copy | the 3×3, then pattern 5 (plus); the record ends at pattern 5, mask `0x8000` | `0x8000` | — | [C] ([drlg/lifecycle § H5](lifecycle.md#h5-the-grid-marks-of-a-re-created-monster), 0x00649FD8, 0x0055546F, run:2026-10-21-chain2, run:2026-11-04-path-2) |
| monster relocated dead, server's copy, either `deadCol` | the plus alone at the new place, its old cells left | `0x8000` | — | [I] (fn:sub_00554A30_UnitRelocate@0x00554A30, 0x00554B78–0x00554B8E, [path/0008](../../findings/path/0008-corpse-remainders.md)) |
| class 194 (`maggotegg5`) in mode 14, server's copy | 3×3 square, the same call, so this row is not keyed on a mode | `0x8000` | — | [C] (0x005CAF8E, 0x00649FD8, run:2026-11-04-path-2: 35 corpse-mark lines) |
| dead player on the server's copy, or any other `UnitCorpseColl` call whose unit is not a monster | 3×3 square, `RectOrWH(x, y, 3, 3)` | `0x8000` | — | [I] (fn:sub_00649F70_UnitCorpseColl@0x00649F70, 0x00649F84, 0x0057F367) |
| missile | `SizeMark` by size `+0x18A` | 0 at creation; `0x40` set at once by `PATH_SetMarkMask` when Missiles `Collision` ≠ 0 | 0 | [C] (fn:PATH_SetMarkMask@0x00648C30, 0x004CD11D, 0x0059FD64, run:2026-10-14-collision) |
| item on the ground (mode 3; the cell is [items/inventory § J](../items/inventory.md#j-the-ground-drops-cell)) | one cell, `RectOrWH(x, y, 1, 1)` (F1's note) | `0x200` | — | [C] (fn:UNIT_GetCollMask@0x006209D0, fn:UNIT_CollMarkRect@0x00620A70, run:2026-10-27-sweep-collision: 271 marks) |
| object, `IsDoor` 0 | `SizeX`×`SizeY` (F4), when `HasCollision[mode]`: at creation here, later as *The mark follows the mode's byte* below | `SubClass` bit 2 (the two `Portal` rows, ids 59 and 60): `0x8000`; else `0x400`, plus `0x4` with `BlockMissile` | — | [C] (fn:UNIT_GetCollMask@0x006209D0, run:2026-10-15-objects: `0x400` 1813, `0x404` 13, `0x8000` 2 marks) |
| object, `IsDoor` 1 | `SizeX`×`SizeY` (F4), when `HasCollision[mode]`: at creation here, later as *The mark follows the mode's byte* below | `BlocksVis`: `0x806`; else `BlockMissile`: `0x804`; else `0x400` | — | [C] `0x806` (fn:UNIT_GetCollMask@0x006209D0, run:2026-10-15-objects: 7 marks); [C] the door `0x400` (fn:UNIT_GetCollMask@0x006209D0, run:2026-10-15-objects, run:2026-10-19-h5b-objects: 73 marks of classes 13 and 14); [I] `0x804`: of the 25 `IsDoor` records, the 7 with `BlocksVis` 0 all have `BlockMissile` 0, so no stock door takes it (fn:UNIT_GetCollMask@0x006209D0, tbl:Objects.txt:BlockMissile) |
| type 5 | size 0: nothing written | `0x01` | — | [C] (fn:UNIT_GetCollMask@0x006209D0, fn:sub_005557D0_PresetUnitDispatch@0x005557D0, run:2026-10-15-objects: 29 type-5 preset units, no mark call) |

- [C] **When a mark is made.** `SUnitCreate` with create flag bit 0 calls `SUnitPathCreate`: players, monsters and missiles mark
  through `PATH_DynamicCreate` as soon as the room is known; objects mark through `UNIT_CollMarkRect` when `HasCollision[mode]`
  is set; items mark only in mode 3. `MonSpawnTry` passes flags 1 or 3, and the object populators and the preset dispatch pass 1.
  So the objects of the preset units and of `RoomObjectsPopulate` are in the grid before the population pass, and every monster the
  pass creates marks before the next placement test. (fn:sub_00554850_SUnitPathCreate@0x00554850, fn:sub_00555230_SUnitCreate@0x00555230,
  fn:sub_005557D0_PresetUnitDispatch@0x005557D0, fn:sub_00552610_RoomObjectsPopulate@0x00552610, run:2026-10-14-collision)
- [C] **An object's mark.** `SUnitPathCreate` runs after `OBJ_ServerInit`, so the mode whose `HasCollision` byte
  (`+0x120 + mode`) is read is the mode after the object's InitFn and PreOperate. The mark is made only when that byte and both
  `SizeX` and `SizeY` are non-zero. All 1847 object marks of the objects run are predicted this way (1835 inside a
  window, 12 objects that preset monsters create under themselves, class 571 under the catapults), and the 742 creations whose
  mode has `HasCollision` 0 made none. (fn:sub_00554850_SUnitPathCreate@0x00554850, fn:UNIT_CollMarkRect@0x00620A70,
  fn:UNIT_GetCollMask@0x006209D0, run:2026-10-15-objects)
- [C] **The mark follows the mode's byte,** for the bits `0x400` and `0x800`. An object's rectangle is in the grid when
  `HasCollision[mode]` of its class is set: `SUnitPathCreate` and `UnitRelocate` test the byte before marking (0x0055494C,
  0x00554BB5), and `UNIT_CollUnmark` tests it through `UnitCollActive` (0x00649611), with an override when its second argument is not 0 (0x0064961A, [§ F5](#f5-corpse-marks-by-copy-of-the-grid)). Computed this way, the server's predicted
  grid has 0 cells different from the live one in `0x400` and `0x800` over the 154 780 rooms of the 15 663 plans of a run taken
  after the rule was frozen; with the rule off, 64 229 and 1 572. This covers those two bits only: `0x2` and `0x4` keep 626 and
  3 708 differing cells of unnamed source. (fn:sub_006219C0_UnitCollActive@0x006219C0, fn:sub_00554850_SUnitPathCreate@0x00554850,
  fn:sub_00554A30_UnitRelocate@0x00554A30, fn:UNIT_CollUnmark@0x00649560, tbl:Objects.txt:HasCollision0, run:2026-11-04-path-2,
  [path/0006](../../findings/path/0006-holdout.md))
- [I] **Who keeps it at a state change.** Each operate handler that changes the state calls `UNIT_CollMarkRect` or
  `UNIT_CollUnmarkRect` itself; the mode change does not. (fn:UNIT_CollMarkRect@0x00620A70, fn:UNIT_CollUnmarkRect@0x00623830,
  [path/0005](../../findings/path/0005-grid-rules.md))
- [C] **Classes with no mark in any mode.** Class 374 and the 16 waypoint rows (`SubClass` bit 6, 398 among them) have
  `HasCollision` 0 in all eight modes. (tbl:Objects.txt:HasCollision0, tbl:Objects.txt:SubClass, 0x0055494C, run:2026-11-04-path-2)
  [I] So bit 6 is not the cause: its only collision-related readers are the preset scan and 0x0066ADCE, and neither touches a
  mark. (0x0066ADCE, [path/0005](../../findings/path/0005-grid-rules.md))
- [C] **Portals mark early.** `OBJINIT_Portal` (InitFn 12) sets a portal in mode 0 to mode 1 and marks it at once, before
  `SUnitPathCreate` marks it again with `HasCollision1`; the second OR changes nothing. These are the two `0x8000` object marks
  of the run (class 60). (fn:OBJINIT_Portal@0x0054FE70, 0x0054FEA4, run:2026-10-15-objects)
- [C] An object whose `SizeX` or `SizeY` is 0 while `HasCollision[mode]` is set makes no mark: class 523 (0 × 0, `HasCollision` 1
  in every mode) in Harrogath and the fissure 399 in the City of the Damned were created in mode 0 inside a logged window, and
  no mark line followed either. (fn:sub_00554850_SUnitPathCreate@0x00554850, fn:UNIT_CollMarkRect@0x00620A70, tbl:Objects.txt:SizeX,
  run:2026-10-19-h5b-objects)
- [C] **The marks of one creation in the pass**, seen on all 410 creations of the run (run:2026-10-14-collision):
  1. inside `SUnitCreate`, `UNIT_CollMark` runs **twice**, with the same pattern and `0x100` (both calls return to one site, 0x006494D5);
  2. then, before the pass tests for minions (0x005B2EE4), the post-create alignment setter calls the refresh: `UNIT_CollUnmark` with the creation pattern,
     pattern ← `PATH_PatternFromSize(path +0x44)`, `UNIT_CollMark`.

  The double mark changes nothing, since OR is idempotent. `PATH_PatternFromSize` has no wraith case, so the refresh turns a wraith's
  pattern 5 into pattern 1 (4 of 4 `wraith2` creations). **A wraith the pass has created therefore blocks through its `0x1000`
  centre, like any size-1 or size-2 monster.** Only a size-0 monster blocks nothing. (fn:UNIT_CollMark@0x00649400,
  fn:sub_005543B0_MonAlignSet@0x005543B0, fn:sub_00554340_MonAlignPatternRefresh@0x00554340,
  fn:sub_00649CA0_PathPatternRefresh@0x00649CA0, fn:PATH_PatternFromSize@0x00648580, run:2026-10-14-collision)
- [I] **The two marks named.** The first `UNIT_CollMark` is `PATH_DynamicCreate`'s (0x00649E9A, when its room argument is
  non-null), reached through `SUnitPathCreate`'s monster case (0x005548F1); the second is `MonSetMode`'s (0x005A7CB1, when
  `0x005541B0` returns 0), reached through `MonInitMode` (0x005735FE), which the same case calls next (0x00554906). Both use
  the path's pattern and mask. (fn:PATH_DynamicCreate@0x00649D00, fn:sub_00554850_SUnitPathCreate@0x00554850,
  fn:sub_005A7C20_MonSetMode@0x005A7C20, fn:sub_005735A0_MonInitMode@0x005735A0, fn:UNIT_CollMark@0x00649400,
  [drlg/0005 § Plan 0039 batch P1a](../../findings/drlg/0005-collision.md#q7-monsters-created-dead-the-two-marks-in-sunitcreate-and-the-post-create-refresh))
- [I] **The refresh runs on every server monster creation**, not only in the pass. Of the 53 `SUnitCreate` calls, only
  `MonSpawnTry` (0x005B2E3D) and `MERC_Create` (0x0057762E) pass type 1; `PresetUnitDispatch` sends type 1 to its own branch
  (0x005557FC). `MonSpawnTry` calls `MonAlignSet` on each of its three alignment branches, and `MERC_Create` reaches it through
  `MERC_Init` (0x005732B3); every spawner of [monsters/spawn](../monsters/spawn.md) goes through `MonSpawnTry`. So the wraith
  pattern fix-up above applies to every server-created monster. (fn:sub_005B2A00_MonSpawnTry@0x005B2A00,
  fn:MERC_Create@0x005774F0, fn:MERC_Init@0x00573270, fn:sub_005543B0_MonAlignSet@0x005543B0,
  fn:sub_005557D0_PresetUnitDispatch@0x005557D0)
- [C] **A monster re-created by the revisit restore** marks the server's grid outside any window, through the same two marks
  and refresh when it comes back alive, and through the corpse sequence of [drlg/lifecycle § H5](lifecycle.md#h5-the-grid-marks-of-a-re-created-monster)
  when it comes back dead ([§ F5](#f5-corpse-marks-by-copy-of-the-grid)): 1 903 re-creations compared line for line in run:2026-10-21-chain2. (fn:UNIT_CollMark@0x00649400,
  run:2026-10-21-chain2)
- **Corpses** differ by copy of the grid: [§ F5](#f5-corpse-marks-by-copy-of-the-grid).
- [C] **Missiles.** Right after `PATH_DynamicCreate`, the missile creator tests Missiles `Collision` (`+0x184`) and calls
  `PATH_SetMarkMask(path, 0x40)` when it is set; that unmarks with mask 0 and marks with `0x40` by size. The run saw 5702
  `firewall` missiles (size 1) mark one cell each. 33 of 684 Missiles rows have `Collision` 1. (fn:PATH_SetMarkMask@0x00648C30,
  fn:PATH_DynamicCreate@0x00649D00, 0x004CD10A, 0x0059FD54, run:2026-10-14-collision)
- [I] **The missile side of `0x40`** (plan 0045 P1.2, input only; the placement masks stay as above). Missile do function 3
  (26 stock rows: the clouds, the blizzards, `plaguejavelin`) is a second writer: each frame its path is not moving, it ORs
  `0x40` into its own cell (`COLL_CellOrAt`). When a missile ends through `MISSILE_HitUnit` (an ending result with no pierce left, or the end of its
  life), it removes its mark by size with `COLL_SizeUnmark(…, 0x40)`; a missile that do function 1 frees without the hit
  function is not followed here. The only missile reader of the mark would be `CollideType` 7 (mask `0x40`, the target a
  missile whose row has `CanDestroy`), which no stock row uses. (fn:sub_005AE480_MissDo03CloudMark@0x005AE480,
  fn:COLL_CellOrAt@0x0064CB90, fn:MISSILE_HitUnit@0x005ADF10, fn:COLL_SizeUnmark@0x0064EBA0,
  data:g_MissileCollideTypes@0x0073C720, [skills/0002 §§ 4–5](../../findings/skills/0002-missiles.md#4-each-frame))
- [I] **Moves and removal.** A move unmarks the old footprint, tests the new one with the move mask, and marks the new one, or the old
  one again when the move is refused (`COLL_SizeMove`, `COLL_PatternMove`). A mask change unmarks and re-marks. A revival through
  `UnitReviveColl`, which acts only when the mask is `0x8000` (0x00649FF0) and whose only callers are the client's 0x004AEEDC and
  0x004AFFA8, marks `0x100` with the pattern by size (birds 157 and 158, the parrot 319 and wraiths get pattern 5). Room release goes through
  `DUNGEON_RoomFree`. None of these runs inside the population pass in the code read. (fn:COLL_PatternMove@0x0064EDA0,
  fn:COLL_SizeMove@0x0064ED20, fn:sub_00649FF0_UnitReviveColl@0x00649FF0, fn:DUNGEON_RoomFree@0x0061A840)

#### F5. Corpse marks, by copy of the grid

The game holds a room's grid twice, the server's and the client's (Entry points), and they take a corpse differently. A reimplementation of
the server needs the server's rows; the client's are stated because the first observations were read on that copy. Each statement
holds for the copy it names and the cases it counts.

```
F5a. UnitCorpseColl(u, arg):                                      [I] the steps in this order, read from the instructions; [C] each branch's cells, below (fn:sub_00649F70_UnitCorpseColl@0x00649F70)
      path ← u.path
      if arg = 0 and u.type = 1 (monster):                         ; 0x00649F7F, 0x00649F84
        UNIT_CollUnmark(u, 1)                                      ; 0x00649F89
        path.pattern ← 5                                           ; 0x00649F97
        PATH_SetMarkMask(path, 0x8000)                             ; 0x00649F9E: unmarks under the old mask, marks under the new
        UNIT_CollMark(u)                                           ; 0x00649FA4: the same OR again
      else:
        if path ≠ 0: UNIT_CollUnmark(u, 1)                         ; 0x00649FB5, 0x00649FBC
        RectOrWH(path.room, path.x, path.y, 3, 3, 0x8000)          ; 0x00649FD8: pattern and mask stay as they were
      PathSnapToTileCentre(path)                                   ; 0x00649FAA, 0x00649FDE: both branches; marks nothing, below
```

- [I] **F5a's last call marks nothing.** `PathSnapToTileCentre(path)` sets the point to the middle of its subtile (the path's whole coordinates are subtiles; the name's "tile" is loose), `x = (path.x & 0xFFFF0000) + 0x8000` and
  `y` likewise, through `PathSetPoint`. That stores the point, recomputes the `>> 11` fields `+0x08`, `+0x0C` (via `sub_00643290_SubtileToIso` at `0x0064FBDF`: `*x = (x - y) >> 1`, `*y = (x + y) >> 2` at `0x00643290`–`0x006432B1`, pure arithmetic with no grid access) and, when the path has its unit and flag 1, calls
  `PathRoomUpdate`, which does nothing while the point's whole coordinates are inside the current room's rectangle and otherwise looks the room up and
  relinks the unit. None of these calls a grid mark, unmark or clear; the "marked" of `RoomUnitAddMarked` is the frame's unit-list mark. So the call
  changes only the fraction of the corpse's position to one half and leaves the whole coordinates the cells were just written around: it moves no cell
  and, in practice, no room, since a room change needs a point outside the rectangle the unit was in. Not followed: the three room-list callees. No game ran. (fn:sub_00650590_PathSnapToTileCentre@0x00650590, fn:sub_0064FB90_PathSetPoint@0x0064FB90, fn:sub_00643290_SubtileToIso@0x00643290, fn:sub_0064FAD0_PathRoomUpdate@0x0064FAD0, 0x00643290–0x006432B1,
  [path/0008 item 3](../../findings/path/0008-corpse-remainders.md))

- [C] **Server's copy, a monster's death, `deadCol` 0.** `MonDeathEvent` sets mode 0 (`SUNIT_SetMode`) and calls
  `MonDeathCorpseMark`, which tests `deadCol` (`edx` = 0x13, `+0x06` bit 3) and, when it is 0, calls
  `UnitCorpseColl(unit, 1)`: the live mark off and a 3×3 of `0x8000`, the record's mask and pattern unchanged, from
  mode 0 on, not only at mode 12. The drop follows (`MonDeathDrop`). All 1 527 corpse-mark lines at that call
  hold the full 3×3 in the 5×5 at the callee's return, centre included (616 exactly those 9 cells, 911 with further corpse cells of
  neighbours), 1 505 in mode 0 and 22 in mode 12; none holds only the plus. These are lines, not deaths; the site reached 277 at
  most in a game, under the cap of 300. The record keeps its mask and pattern: all 1 527 lines at `0x005A65D9` hold mask `0x100` (`1 103` pattern 1, `423` pattern 2, `1` pattern 3; `tools/path.py check`), and
  section 13 of the second path run's check finds 1 474 distinct mode-12 monsters of the unit lists with the 3×3, mask `0x100` and pattern 1, 2 or 3. (0x005A700D, 0x005A7019, 0x005A65CD, 0x005A65D9, 0x005A7027, fn:sub_005A6FF0_MonDeathEvent@0x005A6FF0,
  fn:SUNIT_SetMode@0x00553570, fn:sub_005A6520_MonDeathCorpseMark@0x005A6520, fn:sub_005A6830_MonDeathDrop@0x005A6830, 0x00649FD8,
  tbl:MonStats2.txt:deadCol, run:2026-11-04-path-2, [path/0006](../../findings/path/0006-holdout.md))
- [I] **Server's copy, the second route to the same test.** The start of mode 12 calls `MonDeathCorpseMark` at 0x005A73A6 unless the
  unit is already in mode 0. That the 22 mode-12 lines came this way follows from the mode: a line does not hold the caller's return.
  (0x005A73A6, fn:sub_005A6520_MonDeathCorpseMark@0x005A6520, run:2026-11-04-path-2)
- [C] **Server's copy, `deadCol` 1, classes 403 and 404.** The `deadCol` test skips the call and the live mark stays: 18 distinct
  dead (`trappedsoul1` 8, `trappedsoul2` 10), each with no `0x8000` cell, the live mark kept and no line at the uncapped call.
  (0x005A65CD, 0x005A65D9, tbl:MonStats2.txt:deadCol, run:2026-11-04-path-2)
  [I] Class 273 (`gargoyletrap`) was not seen dead in that run, so its server arm is read only. Of the 13 MonStats2 rows with `deadCol` 1
  ([MonStats2 § Footprint and collision columns](../../tables/MonStats2.md#footprint-and-collision-columns-plan-0017-phase-0)), the two
  corpse runs met 273, 403 and 404, class 273 on the client's copy only; the other 10 are in neither, by the `deadCol`-test lines of
  the collision run and section 13 of the later run's check. [drlg/lifecycle § H5](lifecycle.md#h5-the-grid-marks-of-a-re-created-monster)'s
  re-created `deadCol` 1 cases are not split by class there. (0x005A65CD, tbl:MonStats2.txt:deadCol)
- [C] **Client's copy, `deadCol` 0.** The client's monster state code tests `deadCol` at two sites and calls
  `UnitCorpseColl(unit, 0)` (0x004B05E3, 0x004B0A05) only when it is clear: F5a's first branch, the plus of `0x8000` at pattern 5.
  First source: 396 of the 408 `deadCol`-test lines of the collision run, which are lines of the two tests over 202 unit addresses, not
  deaths (most units die once and hit both); all 408 sit on the copy with no pass-entry line whose other copy has one. That split says which
  copy the lines were read on, not each call's side. Second source: the side-tagged corpse-mark lines of the second path run at the two sites,
  3 419 (1 505 and 1 914), each with argument 0 and all holding the plus; 1 467 and 1 862 without a full 3×3, 38 and 52 with one, by
  a neighbour. (0x004B05DB, 0x004B09FB, fn:sub_00649F70_UnitCorpseColl@0x00649F70, tbl:MonStats2.txt:deadCol,
  run:2026-10-14-collision, run:2026-11-04-path-2)
- [C] **Client's copy, `deadCol` 1.** The call is skipped and the corpse keeps its live `0x100` mark, pattern and mask: the other 12 `deadCol`-test
  lines, of `gargoyletrap`, `trappedsoul1` and `trappedsoul2`. The later run has no break on the two tests and adds only a
  control: no corpse-mark line for class 273, 403 or 404 beside the 3 419 of other classes. (0x004B05DB, 0x004B09FB,
  tbl:MonStats2.txt:deadCol, run:2026-10-14-collision, run:2026-11-04-path-2)
- [C] **Server's copy, the seventh caller.** Skill start 43 calls `UnitCorpseColl(unit, 1)` at 0x005CAF8E on class 194 (`maggotegg5`)
  while it stays in mode 14: 35 lines, all of that class and mode, each with the full 3×3 in `after` (24 exactly those 9 cells). So the
  corpse cells cannot be predicted from a unit's mode. (fn:sub_005CAF80_SkillSt43MaggotEgg@0x005CAF80, 0x005CAF8E, tbl:MonStats.txt:Skill1,
  run:2026-11-04-path-2)
- [C] **Server's copy, a monster re-created dead.** [drlg/lifecycle § H5](lifecycle.md#h5-the-grid-marks-of-a-re-created-monster) gives the
  sequence in order: the one creation mark; with `deadCol` 0 the corpse call (unmark, the 3×3) and then `SUnitCreate`'s re-mark (unmark,
  pattern 5, mask `0x8000`, which unmarks under `0x100` and marks the plus); with `deadCol` 1 nothing more. Its cells are the 3×3 and its record
  pattern 5, mask `0x8000`. That is 134 `deadCol` 0 and 6 `deadCol` 1 cases compared line for line, and 3 distinct re-created units
  later hold that shape. (0x00649FD8, 0x0055546F, run:2026-10-21-chain2, run:2026-11-04-path-2)
- [I] **Server's copy, `SUnitCreate`'s re-mark in general.** A monster in a death mode (mode 0 or 12, `MonIsDeathMode`) with `deadCol` clear at
  the end of `SUnitCreate` takes that re-mark (the test at 0x00555481, the same bit); with `deadCol` set the live mark stays. H5 reaches it
  for record mode 12 only. A player created in mode 0 or 17 takes the same pattern-5 plus of `0x8000`, not the 3×3 of `UnitCorpseColl`'s other
  branch. (0x0055546F–0x005554A3, 0x005554B3–0x005554D8, fn:sub_00555230_SUnitCreate@0x00555230, fn:sub_004638A0_MonStats2FlagTest@0x004638A0,
  fn:sub_0063EA40_MonIsDeathMode@0x0063EA40, fn:sub_00649190_UnitSetCollPattern@0x00649190, tbl:MonStats2.txt:deadCol,
  [drlg/0005 § Plan 0039 batch P1a](../../findings/drlg/0005-collision.md#q7-monsters-created-dead-the-two-marks-in-sunitcreate-and-the-post-create-refresh))
- [I] **Server's copy, a monster relocated dead.** `UnitRelocate`'s monster arm tests the dead state only through `MonIsDeathMode` (mode 0 or 12), and when
  that holds calls `UNIT_CollUnmark(unit, 1)`, sets pattern 5 and mask `0x8000`: the plus alone at the new place, its old cells left. The arm does not test
  `deadCol`, unlike `SUnitCreate`'s: no `MonStats2FlagTest` call lies in it, and none of its ten direct callees holds one of the image's four direct `deadCol`
  tests. So a monster with `deadCol` 1 relocated dead takes the same plus as one with `deadCol` 0. Its callees' own callees are not followed, and no such case
  is logged. (0x00554B68, 0x00554B78–0x00554B8E, fn:sub_00554A30_UnitRelocate@0x00554A30, fn:sub_0063EA40_MonIsDeathMode@0x0063EA40,
  [path/0008 item 1](../../findings/path/0008-corpse-remainders.md))
- [I] **`UNIT_CollUnmark(unit, f)`: the second argument.** A non-zero `f` also unmarks a player or monster in its dead mode and an object whose `HasCollision` is
  0; the code tests the mode and `HasCollision`, not the state of any mark. It returns 1 when it unmarked and 0 when it did not. Direct calls: `f` = 0 at 4 of
  15, `PathPlan`'s two (0x00649B07, 0x00649B25) and `UnitsLineBlocked`'s two (0x00622BC1, 0x00622BD7); `f` = 1 at the other 11. So a plan that unmarks a dead player
  or monster leaves the cells alone, a corpse call, a creation and a relocation force the unmark, and an object a plan unmarks needs `HasCollision` set. Direct
  calls only: a call through a register or table is not seen. (fn:UNIT_CollUnmark@0x00649560, 0x00649611, 0x0064961A, tbl:Objects.txt:HasCollision0,
  [path/0008 item 2](../../findings/path/0008-corpse-remainders.md))

  | Unit type | `f` = 0 | `f` ≠ 0 |
  |---|---|---|
  | player (0), mode 0 or 17 | returns 0, nothing unmarked | unmarks |
  | monster (1), mode 0 or 12 | returns 0, nothing unmarked | unmarks |
  | player or monster, any other mode | unmarks | unmarks |
  | object (2), `HasCollision[mode]` set | unmarks | unmarks |
  | object (2), `HasCollision[mode]` 0 | returns 0, nothing unmarked | unmarks |
  | types 3 and above | `f` is not read | `f` is not read |
- [I] **Server's copy, a dead player.** Player death calls `UnitCorpseColl(unit, 1)` at 0x0057F367: F5a's second branch, the 3×3. The call did
  not fire in run:2026-11-04-path-2. (0x0057F367, fn:sub_00649F70_UnitCorpseColl@0x00649F70)
- [I] **Server's copy, clearing the 3×3 and server revival routes.** `UnitReviveColl` (`0x00649FF0`) acts only at path mask `0x8000` (`0x0064A037`) and has `2` direct callers, both client code (`0x004AEEDC`, `0x004AFFA8`), so a normal server corpse keeping mask `0x100` never meets it. Across the pinned image, every direct call to `COLL_PlusClear` (`0x0064DA40`, `6` sites), `COLL_CellClear` (`0x0064DB70`, `3` sites), and `COLL_Square3Clear` (`0x0064DBC0`, `3` sites) lies inside `COLL_SizeUnmark` (`0x0064EBA0`, `9` direct sites: `7` in `D2Common` using path/caller mask and `2` in `D2Game` pushing `0x40`) and `COLL_PatternUnmark` (`0x0064EC10`, `23` direct sites: `8` in `D2Common` using `path+0x4C`, `13` pushing `0x80`/`0x100`/`0x1000`, and **exactly `2` server sites pushing `0x8000`**); `COLL_RectClearWH` (`0x0064DC00`) has `2` direct sites (`0x006238B0`, `0x0064969A`, unit/object mask). Server revival routes therefore split into two groups (direct calls only; no server revival with its grid is logged). (0x00649FD8, 0x0064A037, fn:sub_00649FF0_UnitReviveColl@0x00649FF0, fn:COLL_PatternUnmark@0x0064EC10, fn:COLL_SizeUnmark@0x0064EBA0, fn:COLL_RectClearWH@0x0064DC00, [path/0008 item 4](../../findings/path/0008-corpse-remainders.md))
- [I] **Server revival routes that call `COLL_PatternUnmark(..., 0x8000)`:** (a) **`sub_005C07A0_SkillReviveDo`** (queued by `STATEVENT_Reanimate` `0x005C09E0` at `0x005C0A68` as event `0xD`) calls `COLL_PatternUnmark(room, x, y, UnitPathGet48(corpse), 0x8000)` at `0x005C0857` before spawning the replacement monster (`SpawnAtPos` `0x005C0872`, `MonAlignSet` `0x005C08FB`, `PathPatternRefresh` `0x005C0953`); and (b) **`sub_005C56C0_SkillDo58Revive`** (Necromancer Revive) calls **`sub_005C5430_Do58TargetOp`** (`0x005C5757`), which calls `COLL_PatternUnmark(room, x, y, UnitPathGet48(corpse), 0x8000)` at `0x005C54A5`, sets `+0xC4 |= 0x402000E` (`0x005C5533`), calls `sub_00573780_MonAiRequeueEvent` (`0x005C5541`), `MonSetMode` mode `1` (`0x005C5573`), `UnitTeleport` (`0x005C55B1`), and finishes with `SummonFinish` (`MonAlignSet`) and `PathPatternRefresh` (`0x005C5898`). Because `COLL_PatternUnmark` (`0x0064EC10`–`0x0064ECFA`) switches on the corpse's retained `path+0x48` pattern, on a `deadCol` 0 server corpse these two routes clear the **full 3×3 of `0x8000`** (plus `0x1000`/`0x2000` in the plus) for pattern `2` or `4` (size 3), clear only the **5-cell plus of `0x8000`** (leaving the 4 diagonal corners set) for pattern `1`, `3` (size 1/2), or `5` (re-created/relocated dead), and clear nothing for pattern `0`. (0x005C0857, 0x005C54A5, 0x0064EC10–0x0064ED00, fn:sub_005C07A0_SkillReviveDo@0x005C07A0, fn:STATEVENT_Reanimate@0x005C09E0, fn:sub_005C5430_Do58TargetOp@0x005C5430, fn:sub_005C56C0_SkillDo58Revive@0x005C56C0, [path/0008 item 4](../../findings/path/0008-corpse-remainders.md))
- [I] **Server revival routes that do not call `COLL_PatternUnmark(..., 0x8000)`:** (a) **`sub_005CC960_MonReviveInPlace`** (only `2` direct callers: `sub_005CCB10_SkillDo97Resurrect` at `0x005CCBF5` — Fallen Shaman / Greater Mummy / Fetish Shaman — and `sub_005D1BF0_SkillSt61SelfResurrect` at `0x005D1C04`) for a monster calls `sub_00573780_MonAiRequeueEvent` (`0x005CC9BD`), `sub_00547E90_MonRegionDeadDec` (`0x005CC9C5`), and `QUESTS_LevelHookMonster` (`0x005CC9CF`) — none touching collision marks — then `PATH_SetMarkMask(path, 0x100)` (`0x005CC9EA`), `PathPatternRefresh` (`0x005CC9F0`), and `COLL_PatternMark(room, x, y, path+0x48, 0x100)` (`0x005CCA68`) (the non-monster arm at `0x005CCA79` uses `0x80`). On a normal server corpse (mask `0x100`), all 9 cells of the 3×3 `0x8000` remain set; on a corpse at mask `0x8000` (pattern 5, re-created or relocated dead), `PATH_SetMarkMask` (`0x00648C30`–`0x00648C7D`) unmarks the 5-cell plus under the old mask (leaving a re-created monster's 4 corners). (b) **`MERC_Resurrect`** (`0x00579C00`) → **`sub_00579AA0_MercRevive`** (`0x00579CF0`) clears `+0xC4` bit 16 (`0x00579CC8`), sets mode `1` (`0x00579CD5`, `0x00579B16`), restores HP, and moves the hireling to its owner via `sub_00574CC0_PetMoveWithOwner` (`0x00574DC4`), which re-marks via `PATH_SetMarkMask(path, 0x100)` (`0x00574D80`) without clearing `0x8000` at the death spot. (c) **`sub_0054C0E0_Pkt41Resurrect`** (player resurrection, `0x0054C107`) calls `PlayerChangeLevel` (`0x0054C216`) and `PlayerModeCmd` mode `1` (`0x0054C229`), never clearing the dead player's 3×3 `0x8000`. Thus outside the two `0x8000`-clearing routes above, the 3×3 outlasts the corpse until the grid is rebuilt (the likely source of the 26 034 differing `0x8000` cells of the predicted grid on `run:2026-11-04-path-2`). (d) **`sub_005A7C20_MonSetMode`** is not a dead-to-alive re-mark route: `sub_005541B0_UnitIsDead` (`0x005A7CA7`) runs before the mode-start handler `call eax` (`0x005A7D67`, where `SUNIT_SetMode` → `UNIT_SetMode` writes `[unit+0x10]` at `0x006246BB`), so a monster still in mode `0` or `12` skips `UNIT_CollMark` (`0x005A7CB1`). (e) `sub_005F99A0_AiFetishReviveCb` (target-search callback feeding `MonAiUseSkill` → skill do 97) and `sub_005C3350_SkillSt21Revive` (validates target and unlinks an event at `0x005C3389`, leaving mark/unmark to `SkillDo58Revive`) touch no collision marks. (0x005CC960–0x005CCA90, 0x005A7CA7–0x005A7D67, 0x00579AA0–0x00579D00, 0x00574D80, 0x0054C107–0x0054C229, fn:sub_005CC960_MonReviveInPlace@0x005CC960, fn:sub_00573780_MonAiRequeueEvent@0x00573780, fn:sub_00547E90_MonRegionDeadDec@0x00547E90, fn:QUESTS_LevelHookMonster@0x00545CD0, fn:MERC_Resurrect@0x00579C00, fn:sub_00579AA0_MercRevive@0x00579AA0, fn:sub_00574CC0_PetMoveWithOwner@0x00574CC0, fn:sub_005A7C20_MonSetMode@0x005A7C20, fn:sub_005541B0_UnitIsDead@0x005541B0, fn:sub_005F99A0_AiFetishReviveCb@0x005F99A0, fn:sub_005C3350_SkillSt21Revive@0x005C3350, fn:sub_0054C0E0_Pkt41Resurrect@0x0054C0E0, [path/0008 item 4](../../findings/path/0008-corpse-remainders.md))
- [I] **What this changes for the population pass:** nothing as far as read. `0x8000` is in no spawn mask (§ D) and in no immediate move mask scanned: among the
  immediates that reach a path's move mask through `PathSetCollMask` (19 direct calls) or a store at `+0x50` (34, most in unrelated records), 0 of 53 hold it, nor do the
  monsters' masks `0x1804`, `0x3401`, `0x3C01`, `0x0804`. A mask built in a register or read from a table was not scanned. (0x00649FD8, fn:sub_005B2A00_MonSpawnTry@0x005B2A00,
  fn:PATH_MonTestMask@0x00648480, fn:sub_00648CE0_PathSetCollMask@0x00648CE0, [path/0008 item 6](../../findings/path/0008-corpse-remainders.md))

`UnitCorpseColl`'s seven callers. The copy is by the code's module and neighbours; the corpse-mark line counts are of the second path run,
where 0 of 4 981 lines came from an unlisted caller or went against this table. These are lines, not deaths.

| Call | Argument | Function | Copy | Corpse-mark lines | Tag |
|---|---:|---|---|---:|---|
| 0x00461018 | 0 | client room change | client | 0 | [I] |
| 0x004B05E3 | 0 | client monster state, after the `deadCol` test | client | 1 505 | [C] |
| 0x004B0A05 | 0 | client monster state, after the `deadCol` test | client | 1 914 | [C] |
| 0x004C8963 | 0 | client, after the test at 0x00464820 | client | 0 | [I] |
| 0x0057F367 | 1 | server player death | server | 0 | [I] |
| 0x005A65D9 | 1 | server monster death, after the `deadCol` test | server | 1 527 | [C] |
| 0x005CAF8E | 1 | skill start 43 (MaggotEgg), class 194, the unit in mode 14 | server | 35 | [C] |

#### F6. Marks around a plan, an act change and a reserved landing

```mermaid
flowchart LR
  a["PathPlan: own unmark"] --> b{"target, its size not 0, path flag 0x800"}
  b -->|"yes"| c["target unmark"]
  b -->|"no"| d["planner reads the live grid"]
  c --> d
  d --> e{"target unmark returned non-zero"}
  e -->|"yes"| f["target mark"]
  e -->|"no"| g["own mark, when a planner was reached"]
  f --> g
```

The first row decides what the planner reads. The others are where a unit's cells differ from what its position alone would give, with the level change inside an act as the act change's control.

| Case | Operations, in order | Tag |
|---|---|---|
| The plan's target, path flag `0x800` | `PathPlan` unmarks its own unit (0x00649B07). Then, when it has a target (0x00649B0C) whose `UNIT_GetSizeX` is not 0 (0x00649B10–0x00649B18) and the path has flag `0x800` (0x00649B1A), it unmarks the target, whatever its type (0x00649B25). The target's `HasCollision` state decides through `UNIT_CollUnmark`. At the tail, the target is marked again when that unmark returned non-zero (0x00649BD7), and then a plan that reached a planner marks its own unit (`UNIT_CollMark`, 0x00649BE0) | [C] a targeted object of size 1 or more: with the rule off, 274 `0x400` and 20 `0x800` cells differ and 35 more plans are wrong; with it on, 0 of those cells (0x00649B10, fn:sub_00649970_PathPlan@0x00649970, run:2026-11-04-path-2). [I] The size test's 0 branch, since every target of the kept logs has a size of 1 or more, and the other unit types as targets (0x00649B18, fn:UNIT_GetSizeX@0x00620510) |
| The player after arriving in another act: unmarked | `PlayerChangeAct` moves the player twice through the wrapper `PathTargetRoomXY`, whose one call is `PathMoveWithMark`: to room 0 at (0, 0) (0x0053ADEA), then to the arrival (0x0053AE19). The first unmarks at the old place (0x006509E5) and its room word goes to 0 (flag 1 at 0x00650A18, `PathRoomUpdate`'s store at 0x0064FB6D), which needs path flag `0x40000` clear: with it set, the store's guard returns before the room is touched (0x0064FB9F) and the second move would mark. The second reaches `COLL_PatternMoveAcross` with that old room, whose test at 0x0064EFA3 returns before both its unmark and its `COLL_PatternMark` (0x0064EFCA). The room and position are set and the cells hold no mark, until a later move through `PathMoveWithMark`, whose old room is now set, or the tail of a plan that reached a planner (0x00649BE0). No player's plan of the first path run has flag `0x40000` (0 of 1 486; run:2026-11-04-path) | [I] (fn:sub_0053ACC0_PlayerChangeAct@0x0053ACC0, fn:sub_00650910_PathMoveWithMark@0x00650910, fn:sub_0064EFA0_COLL_PatternMoveAcross@0x0064EFA0): 7 of 7 act changes unmarked at the first other unit's plan that sees the unmoved player, and the control below 3 of 3, both short of the floors of 10 (run:2026-11-04-path-2). Nothing else in `PlayerChangeAct` after the second move marks the player, by a walk of direct calls to depth 3 from its nine callees (the two paths found, both under one callee, are a pet's mask and `MonSetMode` through `PetUnitRelease`) (0x005754B0); indirect calls are not followed |
| A level change inside an act: the mark is kept (the control) | `PlayerChangeLevel` takes the act branch only when the acts differ (0x0053AF35). Otherwise it calls `UnitTeleport` (0x0053AF97), whose single move (0x00554F5C) has a non-zero old room: unmark there, mark here. The act change is the cause, not the waypoint | [I] (fn:sub_0053AEC0_PlayerChangeLevel@0x0053AEC0, fn:sub_00554EA0_UnitTeleport@0x00554EA0, 0x0053AF35) |
| A pet whose act differs | The same two moves (0x00574CF2, 0x00574D05), then `PATH_SetMarkMask(path, 0x100)` at 0x00574D80, which marks, when 0x0063EA40 returns 0 | [I] (fn:sub_00574CC0_PetMoveWithOwner@0x00574CC0, fn:PATH_SetMarkMask@0x00648C30). That callee's branch is not separated by the logs |
| A reserved landing | Four skill starts mark the landing point before the flight, with `COLL_PatternMark` and the unit's pattern, at the point in the skill record `+0x18`/`+0x1C`: Whirlwind (`0x80` for a player, else `0x100`), Leap (`0x80`), Leap Attack (`0x80`), Jump (`0x100`) (0x005D9123, 0x005D9EF8, 0x005DA5D5, 0x005CB902). The flight of Leap or Leap Attack, one helper both skills call, sets the path mask to 0 (0x005D9F9C). No such call was found in the starts of Whirlwind or Jump, whose ends restore it (0x005D94F2, 0x005CBA46). Landing unmarks the reserved cells (0x005DA1F3, 0x005DA269, 0x005D94E8, 0x005CBA3B) and sets the mask back | [C] the calls for a player at the first three sites: 128, 237 and 109 lines, all on the server's side, unit type 0 and mask `0x80`, with 474 `L1U` releases (fn:COLL_PatternMark@0x0064EA90, fn:sub_005D9D50_SkillSt40Leap@0x005D9D50, fn:sub_005DA120_LeapAttackLand@0x005DA120, fn:sub_005D9460_WhirlwindEnd@0x005D9460, run:2026-11-04-path-2). [I] That the reservation holds until its release (51 plans in the tie) (0x005DA1F3); Jump's site, which has no stock user (0x005CB902, tbl:Skills.txt); a monster's arm, which did not run, including Leap's constant `0x80` for a monster whose landing unmarks `0x100` (0x005D9EF8) |

#### F7. No bit is reference-counted: the grid is the result of its operations in order

The operations are § F's marks and unmarks as the game runs them: moves and mask changes, the corpse calls of § F5, and the plan, the act change
and the reserved landing of § F6. [path/overview § F](../path/README.md#f-the-grid-a-planner-reads) is what a planner takes from them.

- [C] **The grid at a planner call is the result of the marks and unmarks in order, not the union of the present holders.** An unmark is the same
  footprint with AND-NOT and nothing is counted, so it clears a shared bit that another holder also set (the F1 note). A reimplementation runs the
  operations. (fn:COLL_PatternUnmark@0x0064EC10, run:2026-10-14-collision)
- [C] The planners take the live grid: given the game's own cells at the planner call (`PLG`), 20 671 plans of the second path run reproduce with 0
  mismatches, each compared on its return, its first point words and its exit seed. Types 0, 1, 3, 11, 12 and 16 have no request in that run.
  (fn:sub_00649970_PathPlan@0x00649970, run:2026-11-04-path-2, [path/0006](../../findings/path/0006-holdout.md))
- [C] A prediction built as the union of the present holders is a different claim. With the rules frozen before that run (the object bits, the corpse
  calls in modes 0 and 12, the plan's target, the act change and the reserved landing; not the seventh caller, whose unit stays in mode 14), it is wrong
  in 11 of the 15 663 plans that have a built map, `0x1000` alone sufficing in all 11. The frozen test asked for 0 and failed by its terms; no rule was
  changed after it. (fn:sub_00649970_PathPlan@0x00649970, run:2026-11-04-path-2, [path/0006](../../findings/path/0006-holdout.md))
- [I] Eight of the 11 are cases of the first bullet, by the code read and the logged positions, chosen after the result and not tested on data they did
  not see. (fn:COLL_PatternUnmark@0x0064EC10, 0x00649B07, 0x00649B25, 0x00648C7D, [path/0006](../../findings/path/0006-holdout.md))

| Whose unmark | Takes | Decisive cell, predicted to live | Plans | Tag |
|---|---|---|---:|---|
| `PathPlan`'s own unmark, the planning unit standing there (one of the four by its pattern 2's plus) | a reservation's `0x1000` | `0x1080` to `0x0080` | 4 | [I] (0x00649B07) |
| a unit that left the cell after the reservation was made | a reservation's `0x1000` | `0x1180` to `0x0180` | 1 | [I] (fn:COLL_PatternUnmark@0x0064EC10) |
| `PathPlan`'s target unmark, flag `0x800`, on the player | the player's plus, a reservation's bits at the player's own cell with it | `0x9080` to `0x8000` | 1 | [I] (0x00649B25) |
| `PathPlan`'s target unmark, flag `0x800`, on the player | a neighbouring monster's `0x1000`, from its pattern 2 plus | `0x1100` to `0x0100` | 1 | [I] (0x00649B25) |
| the player's mask set to 0 at the flight of Leap or Leap Attack, which unmarks under the old mask | the same neighbour's `0x1000` | `0x1100` to `0x0100` | 1 | [I] (fn:PATH_SetMarkMask@0x00648C30, 0x00648C7D) |
| **Total** | | | **8** | [I] (0x00649B07, 0x00649B25, 0x00648C7D) |

- [I] In the five plans of the first two rows, the reservation's `0x80` is still in the live cell and only the centre bit is gone, so its
  release is not late. (0x005D9EF8, [path/0006](../../findings/path/0006-holdout.md))
- [I] The other 3 of the 11 are the seventh caller, not order: a class 194 unit in mode 14 that the prediction kept live, after
  the seventh caller's call had run (`0x1100` to `0x8000`), chosen after the result too. (0x005CAF8E, [path/0006](../../findings/path/0006-holdout.md))

### G. Logic regions

`PresetRoomTilesBuild` runs `LogicRegionsFromDs1` when the preset's `Logicals` is non-zero, and `LogicBoxSingle` otherwise;
type-1 (outdoor) rooms always run `LogicBoxSingle` ([preset.md](preset.md)). [C] (fn:sub_00666AC0_PresetRoomTilesBuild@0x00666AC0,
tbl:LvlPrest.txt:Logicals, run:2026-10-13-drlg-preset)

```mermaid
flowchart TD
  l{"Logicals"} -->|"0, or outdoor room"| one["LogicBoxSingle: level counter = 1,<br/>one box = room, id 1"]
  l -->|"1"| bar["barrier grid (input)"]
  bar --> fa["FloodAll: per unvisited tile, new id,<br/>FloodFill 4-way with barrier rules"]
  fa --> bx["BoxesFromGrid: greedy rectangles of equal id"]
  bx --> wb["LogicWallBoxes"]
  wb --> nm["NeighbourMerge: relabel across same-level neighbours"]
```

```
G1. LogicBoxSingle(R):                                            [C] (fn:sub_0066CCB0_LogicBoxSingle@0x0066CCB0, struct:LogicBox+0x28, run:2026-10-14-collision, run:2026-10-15-objects)
      record.flags |= 1
      level.+0x1DC ← 1                                             ; the level's region counter is reset
      one box: id ← level.+0x1DC (= 1), kind 0,
               both rectangles ← R's tile rectangle {x, y, x + w, y + h}

G2. LogicRegionsFromDs1(R, orient, floor, wall):                  [C] (fn:sub_0066D110_LogicRegionsFromDs1@0x0066D110, fn:LOGIC_FloodAll@0x0066C580, run:2026-10-14-collision)
      record.flags |= 2;  LogicWallGridFlag(R, wall)               ; wall cells of entries with flag 4 and no layer bits |= 8
      id: u32[(R.w+1)·(R.h+1)] ← 0                                 ; record +0x08
      if level.+0x1DC = 0: level.+0x1DC ← 1
      base: i32 ← level.+0x1DC;  next ← base
      barrier ← BarrierGridBuild(R)                                ; input (Inputs and oracles)
      for y in 0 ... R.h, x in 0 ... R.w:                          ; rows outer, border row and column included
        if id[x, y] & 0x10000000: continue
        next ← next + 1
        cur: u32 ← (next & 0x0FFFFFFF) | 0x10000000
        if (floor[x, y] & (0xF << 21 | 0xFF << 8)) = 0xF << 21 or floor[x, y] < 0 (as i32): cur ← cur | 0x20000000    ; kind 1
        FloodFill(x, y, −1)
      record.nBoxes ← next − base + 1
      level.+0x1DC ← level.+0x1DC + record.nBoxes
      record.+0x30 ← a zeroed array of nBoxes boxes
      BoxesFromGrid(R);  LogicWallBoxes(R);  NeighbourMerge(R)

G3. FloodFill(x, y, d):                    ; d = direction of arrival, −1 at a seed     [C] (fn:LOGIC_FloodFill@0x0066C3D0, run:2026-10-14-collision)
      loop:
        if (R.x + x, R.y + y) is outside R's tile rectangle, inclusive of x + w and y + h: return
        if id[x, y] & 0x10000000: return
        if barrier[x, y] = 0:
          id[x, y] |= cur
          for k in 0 ..< 4: FloodFill(x + DX[k], y + DY[k], k)     ; g_LogicFloodDirs
          return
        o ← orient[x, y] if the orientation grid exists else 0
        b: u32 ← RULES[5·ROW[o] + d]                               ; d = −1 … 3
        if b & 0x01: id[x, y] |= cur
        if b & 0x02 and d ≠ 2: FloodFill(x + 1, y, 0)
        if b & 0x04 and d ≠ 3: FloodFill(x, y + 1, 1)
        if b & 0x08 and d ≠ 0: FloodFill(x − 1, y, 2)
        if b & 0x10 and d ≠ 1: FloodFill(x, y − 1, 3)
        if b & 0x20 = 0: return
        x ← x + 1;  y ← y + 1;  d ← −1                              ; diagonal step, same loop

G4. LogicRegionIdAt(room, x, y) → i32:                            [C] (fn:sub_0061B130_LogicRegionIdAt@0x0061B130, fn:sub_0066CE30_LogicRegionIdAtTile@0x0066CE30, run:2026-10-14-collision)
      r ← RoomAtSubtile(room, x, y);  if r = none: return 0
      rec ← the logic record of r's DRLG room (+0x10 → +0x64)
      if rec.flags & 1: return rec's first box's id
      box ← rec.boxGrid[x ÷ 5 − tx, y ÷ 5 − ty]                     ; (tx, ty): the DRLG room's tile origin; ÷ truncates toward zero
      return box.id if box else −1
```

Step notes:

G1. [C] Because `LogicBoxSingle` resets the counter, a later flood room on the same level restarts its ids from 1. Following each
level's logic builds in tile-build order (a type-1 room or a `Logicals`-0 preset counts as a single box), the predicted flood base
is 1 after a single box or at the level's first build, else the previous flood's counter: it matches all 1475 flood entries,
76 of them right after a single box, and 74 single-box builds came after a flood. In the pass snapshots all 9333 single-box
records have first box id 1. (fn:sub_0066CCB0_LogicBoxSingle@0x0066CCB0, fn:sub_0066D110_LogicRegionsFromDs1@0x0066D110,
struct:LogicRecord+0x30, run:2026-10-14-collision, run:2026-10-15-objects, [drlg/0005 § Plan 0038 batch S4a](../../findings/drlg/0005-collision.md#plan-0038-batch-s4a-2026-10-16))

G3. [C] `ROW` (`g_LogicFloodOrientRow`, by orientation): 0 → −1, 1 → 0, 2 → 1, 3 → 2, 4 → 2, 5 → 0, 6 → 1, 7 → 3, 8 → 0, 9 → 1,
10 → 0, 11 → 1, 12 → 4, 13 → −1, 14 → 4, 15 and above → 0. `RULES` (`g_LogicFloodRules`) is indexed with d = −1 … 3, so each row reads
five dwords starting one before its base: row 0 `0x17, 0, 5, 0x15, 0x11`; row 1 `0xF, 3, 0, 9, 7`; row 2 `0x27, 0, 0, 5, 3`; rows 3
and 4 `0x1F` five times; row −1 reads the direction table before it, `0xFFFFFFFF, 0, 0, 0xFFFFFFFF, 0`, so every bit is set for
d = −1 and d = 2. The model reads the tables from the pinned `Game.exe`, and its flood reproduces all 1475 floods of
the collision run and the objects run (id grid, box count, level counter). The floods read all 30 `(row, d)`
entries (rows −1 … 4, d = −1 … 3) and met barrier tiles of 16 orientations (0–3, 5–12, 14, 16–18); flipping any one of bits 0–5
of an entry breaks a flood for 28 of the 30 entries, and moving any of the 16 orientations to another row breaks one too.
(data:g_LogicFloodOrientRow@0x006EEEA0, data:g_LogicFloodRules@0x006EEE3C, data:g_LogicFloodDirs@0x006EEE14,
fn:LOGIC_FloodFill@0x0066C3D0, run:2026-10-14-collision, run:2026-10-15-objects, [drlg/0005 § Plan 0038 batch S4a](../../findings/drlg/0005-collision.md#plan-0038-batch-s4a-2026-10-16))
[I] The two entries the floods did not exercise, (3, −1) and (4, −1) (rows 3 and 4 are all `0x1F`), and the rows of orientations 4, 13
and 15, which no barrier tile had, rest on the read. (data:g_LogicFloodRules@0x006EEE3C, data:g_LogicFloodOrientRow@0x006EEEA0)
[C] The flood that reads them is reproduced on 378 floods (id grid, box count, level counter, box list).
(fn:LOGIC_FloodFill@0x0066C3D0, run:2026-10-14-collision)

G2. [C] **Barriers** (`LOGIC_BarrierGridBuild`): a tile is a barrier when one of the room's own wall entries there has layer bits
`(flags & 0x1C000) = 0x4000` (wall layer 0), orientation ≠ 15 and no flag `0x800`, or when an entry of a near room's bit-2 merge
node (kind 0) does, inside this room's tile rectangle (inclusive). A wall's `0x800` can come from its tile's flags16 bit 2. The
reproduction's checker takes this grid as an input; applied to the room-tiles model's entries at each `Logicals`-1 build, the rule
reproduces all 1475 barrier grids of run:2026-10-14-collision and run:2026-10-15-objects. 611 grids get barrier tiles only from a
near room's bit-2 node (1578 tiles), and 641 walls are excluded only by their tile's flags16 bit 2.
(fn:LOGIC_BarrierGridBuild@0x0066C870, fn:sub_0066B9D0_RectContainsIncl@0x0066B9D0, run:2026-10-14-collision,
run:2026-10-15-objects, [drlg/0005 § Plan 0038 batch S4a](../../findings/drlg/0005-collision.md#plan-0038-batch-s4a-2026-10-16))

G2. [C] **Boxes** (`LogicBoxesFromGrid`): scan the id grid rows outer. At each cell with no box yet, extend right while the id is
equal and unboxed, then down while the whole run matches. Write the box into every covered cell of the box grid and prepend it
to the list. The box's id is `cell & 0x0FFFFFFF` and its kind is cell bit 29. `rect0` is the absolute tile rectangle (end-exclusive). `rect`
(`+0x10`, the one the population pass reads) is `rect0` clipped to `x + w`, `y + h`, or all zero when it starts at or past the room's
right or bottom edge. The zeroed array allocated in G2 stays at the list's tail as one box with id 0. (fn:sub_0066CA50_LogicBoxesFromGrid@0x0066CA50,
struct:LogicRecord+0x1C, struct:LogicBox+0x10, run:2026-10-14-collision)

G2. [C] **Neighbour merge** (`LOGIC_NeighbourMerge`): for each near DRLG room with a logic record and within one tile, `LOGIC_EdgeMerge`
runs twice per tile along the room's x and y spans. Where a tile lies in both rooms and both boxes have non-zero ids, the same level,
different ids and equal kinds, `LOGIC_RegionRelabel` renames every box with the other id, in same-level neighbours too,
recursively. (fn:LOGIC_NeighbourMerge@0x0066D040, fn:LOGIC_EdgeMerge@0x0066CF60, fn:LOGIC_RegionRelabel@0x0066C770,
run:2026-10-14-collision, run:2026-10-15-objects)
[C] The edge points are (x, R.y) and (x, R.y + R.h) for x = R.x … R.x + R.w, then (R.x, y) and (R.x + R.w, y) for
y = R.y … R.y + R.h, over near rooms N in R's near-list order (skipping R) that pass `RectGapTest(R, N, 1) = 0`. `EdgeMerge`
returns unless N's tile rectangle holds the point (inclusive); a single-box record contributes its first box and is never
renamed. A released room has no logic record (`RoomTilesRelease` frees it before `RoomTileFree`), so it is no merge partner until
its next tile build. Modelled this way, the merge reproduces the box ids after every one of the 1475 floods, 1349 of which
relabel the room, and every flood room's box grid in all 4478 snapshot records, renames by later rooms included; without the
release, 200 comparisons fail. (fn:LOGIC_NeighbourMerge@0x0066D040, fn:LOGIC_EdgeMerge@0x0066CF60,
fn:sub_0066B860_RectGapTest@0x0066B860, fn:sub_0066C6E0_LogicRecordFree@0x0066C6E0, fn:sub_0066F1A0_RoomTilesRelease@0x0066F1A0,
run:2026-10-14-collision, run:2026-10-15-objects, [drlg/0005 § Plan 0038 batch S4a](../../findings/drlg/0005-collision.md#plan-0038-batch-s4a-2026-10-16))

G4. [C] The run predicted 2665 `LogicRegionIdAt` calls, 1046 from `SpawnPosPick` and 1619 from the ring walk, on the logged box
grids. With no room it returns 0, and the pass never compares with a box of id 0 (it skips such boxes), so such a point always fails
the region test. (fn:sub_0061B130_LogicRegionIdAt@0x0061B130, fn:sub_0054EC90_RoomPopulate@0x0054EC90, run:2026-10-14-collision)

### H. `SpawnClassCellTest(class, room, x, y, flag)`

```
H1. SpawnClassCellTest(class, room, x, y, flag) → bool:           [C] (fn:sub_005FD350_SpawnClassCellTest@0x005FD350, run:2026-10-14-collision)
      b: i16 ← MonStats[class].BaseId, or −1 for an invalid class
      if b = 298 and flag ≠ 0: return true                         ; the pass always passes flag 1
      (dx, dy, mask) ← the row of b in the table below; none: return true
      r ← RoomAtSubtile(room, x + dx, y + dy);  if r = none: return false
      return CollisionTest(r, x + dx, y + dy, 2, mask) = 0
```

| `BaseId` | Class | Cell tested | Mask | Tag |
|---:|---|---|---|---|
| 206 | `crownest1` | (x, y + 3) | `0x3C01` | [C] (run:2026-10-14-collision: 28 tests) |
| 228 | `sarcophagus` | (x, y + 2) | `0x3C01` | [C] (fn:sub_005FD350_SpawnClassCellTest@0x005FD350, run:2026-10-27-sweep-collision: 6 calls, flag 1 and 0) |
| 298 | `vilemother1` | passes when `flag` ≠ 0; else (x, y) | `0x3C01` | [C] the pass-through (run:2026-10-14-collision: 71 calls); [C] the cell test (fn:sub_005FD350_SpawnClassCellTest@0x005FD350, run:2026-10-27-sweep-collision: 18 flag-0 calls) |
| 334 | `suckernest1` | (x − 2, y − 2) | `0x01C0` | [I] read only; no stock source creates a class of this `BaseId` (below) (fn:sub_005FD350_SpawnClassCellTest@0x005FD350) |
| 528 | `evilhut` | (x + 2, y + 4) | `0x3C01` | [C] (fn:sub_005FD350_SpawnClassCellTest@0x005FD350, run:2026-10-27-sweep-collision: 18 calls) |
| any other | — | none: passes | — | [C] (fn:sub_005FD350_SpawnClassCellTest@0x005FD350, run:2026-10-14-collision) |

- [C] The run predicted 1782 calls. The test makes no draw. (fn:sub_005FD350_SpawnClassCellTest@0x005FD350, run:2026-10-14-collision)
- [C] **228, 298 with flag 0, and 528.** From the 11 × 11 cells logged around each call, every result was predicted: 228 6 calls
  (flag 1 from `MonSpawnTry`, 4; flag 0 from the caller at 0x005F6AE5, 2), all true; 298 with flag 0 from the AI caller at
  0x005F9F9D, 18 calls, 3 false and 15 true; 528 18 calls (13 false and 4 true with flag 1, 1 with flag 0 from 0x005E62BC). The
  offsets and masks are separated: for 228 the unit's own cell would have given the other result in 4 cases and mask `0x01C0` in
  2; for 528 the own cell in 14; for 298 mask `0x01C0` in 3. (fn:sub_005FD350_SpawnClassCellTest@0x005FD350,
  run:2026-10-27-sweep-collision, [drlg/0005 § Plan 0038 batch H5d](../../findings/drlg/0005-collision.md#plan-0038-batch-h5d-run2026-10-27-sweep-collision))
- [I] **334 has no stock case.** No table names a class whose `BaseId` is 334 (classes 334–337) as a creation (Levels' class
  columns, MonStats `minion1`, `minion2` and `spawn`, MonPreset `Place`, SuperUniques `Class`, Skills `summon`), and none of the
  81 `.text` immediates 334–337 passes one to a creation. The one code path that passes 334 is the `MosquitoNest` AI
  (0x005E02E8–0x005E0322), which runs only on classes 334–337 and calls `SpawnClassCellTest` then `MonAiUseSkill`.
  (fn:sub_005FD350_SpawnClassCellTest@0x005FD350, fn:sub_0063EFA0_SpawnClassByBase@0x0063EFA0, tbl:MonStats.txt:BaseId)

### I. `NearWarpTest(game, room, x, y)` and its side effects

```mermaid
flowchart TD
  a{"room, and level not 0?"} -->|"no"| f0["false"]
  a -->|"yes"| w{"any level warp point<br/>with d2 below WarpDist?"}
  w -->|"yes"| t["true"]
  w -->|"no"| lp["LevelPointFind(act, level, 11)<br/>side effects: LevelInit, RoomActivateB,<br/>level-seed step if Position"]
  lp --> p{"point x, y both above 0<br/>and d2 below WarpDist?"}
  p -->|"yes"| t
  p -->|"no"| f0
```

```
I1. NearWarpTest(game, room, x, y) → bool:                        [C] (fn:sub_0054DB50_NearWarpTest@0x0054DB50, fn:sub_0061AC10_RoomLevelWarpPoints@0x0061AC10, run:2026-10-14-collision)
      if room = none or its level id = 0: return false
      L ← the level of room's DRLG room (+0x58);  D: i32 ← Levels[L.id].WarpDist
      for i in 0 ..< L.+0x228:                                     ; at most 9
        if (x − L.wx[i])² + (y − L.wy[i])² < D: return true        ; i32, subtiles
      (px, py) ← ActLevelPointFind(act, L.id, 11)                   ; tiles; I2
      if px > 0 and py > 0 and (x − 5·px)² + (y − 5·py)² < D: return true
      return false

I2. LevelPointFind(act, level, type 11) — the waypoint point:      [C] (fn:sub_0066B2B0_LevelPointFind@0x0066B2B0, fn:sub_0066AC40_LevelPointPick@0x0066AC40, fn:sub_0061B730_RoomActivateB@0x0061B730, run:2026-10-14-collision)
      ensure the level; if it is not initialised: LevelInit         ; drlg/overview
      if Levels[level].Position ≠ 0:
        n ← number of the level's points (+0x2C x, +0x30 y, +0x34 type; 12 bytes each, count +0x1D8)
            of type 11 or of the same group
        if n ≥ 1: r ← draw on the level seed (+0x1C4): mask for a power of two, else mod n
                  take match r + 1
        else: take entry 0
      else:
        find the waypoint object among the preset units of the level's rooms (Objects SubClass bit 6), with fallbacks
      RoomActivateB(the room that holds the point)                  ; builds and activates it if it is not active
      return the point
```

Step notes:

I1. [C] The warp points are **per level**, not per room. The run predicted 1645 calls, 543 of them near a warp point and 56 near the
type-11 point. (fn:sub_0054DB50_NearWarpTest@0x0054DB50, tbl:Levels.txt:WarpDist, run:2026-10-14-collision)
[C] They are built at the end of every `LevelInit` by `LevelWarpPointsBuild`, which walks the level's DRLG rooms and adds the centre
tile `(x + w/2, y + h/2)` × 5 of each room whose flags `+0x28` have bits `0x30000`, or one of `0x10..0x800` with a valid `LevelWarpId`.
The `0x30000` test is consumed per room; it does not carry to the next room (the earlier reading of drlg/0005 § 9 is corrected).
The rule and the room flags behind it are [drlg/warps § D–E](warps.md#e-warp-points). (fn:sub_006423D0_LevelWarpPointsBuild@0x006423D0,
fn:sub_006424A0_LevelInit@0x006424A0, fn:sub_0066AF30_LevelWarpId@0x0066AF30, run:2026-10-15-drlg-maze)

I2. **The two side effects.** `NearWarpTest` is not a pure test: when no warp point is near, its waypoint lookup runs inside the
population pass.

- [C] **It can activate a room.** In both branches the lookup calls `RoomActivateB` on the room that holds the point. If that room is not
  active, it is re-seeded, its tiles are built and its grid is built (§ A) inside the call, and it joins the near list of its active
  neighbours in the middle of the pass. In the run this happened 17 times, in levels 4, 44, 76 and 106, all `Position` 0, with the
  level seed unchanged; once the new room joined a snapshot room's near list. A reimplementation must activate the room at this
  point, with every seed draw the activation makes ([room-tiles](room-tiles.md)), or later rooms' activation order and their grids
  diverge. (fn:sub_0061B730_RoomActivateB@0x0061B730, fn:sub_0066B2B0_LevelPointFind@0x0066B2B0, fn:DUNGEON_NearRoomsBuild@0x00619800,
  run:2026-10-14-collision)
- [C] **It can step the level seed.** In a level with `Position` ≠ 0 and at least one matching point, each lookup draws once on the
  level seed `+0x1C4`. Tristram (38) stepped it exactly once on each of its 20 lookups. Around all 1646 calls the run asserted
  the level seed and the level's active rooms; nothing else changed. (fn:sub_0066AC40_LevelPointPick@0x0066AC40,
  tbl:Levels.txt:Position, run:2026-10-14-collision) [C] The same holds in three more `Position` levels: point and seed were
  predicted at 100 lookups in the Canyon of the Magi (46), 554 in the Arcane Sanctuary (74) and 1 in level 125, all type 11
  with one match. A lookup with no match takes entry 0 and makes no draw (9 lookups of type 0 in the Act IV town, 103).
  (fn:sub_0066AC40_LevelPointPick@0x0066AC40, tbl:Levels.txt:Position, run:2026-10-27-sweep-collision)
- [I] The draw's operand is the match count `n`: every lookup met had one match, so `n` ≥ 2 is not separated.
  (fn:sub_0066AC40_LevelPointPick@0x0066AC40, tbl:Levels.txt:Position)

### J. `SpawnPosOnTile(room)` (`spawnCol` 1)

```
J1. SpawnPosOnTile(room) → (x, y) | (0, 0):                       [C] (fn:sub_005B2700_SpawnPosOnTile@0x005B2700, data:g_SpawnTileOffsets@0x006E2D50, fn:COLL_CellTestAt@0x0064CB30, run:2026-10-14-collision)
      n: i32 ← number of room's floor entries
      i: i32 ← RangeB(room.seed, n);  if i = 0: i ← 1             ; one room draw
      for j ← i, i + 1, …, cyclically, stopping before entry i − 1   ; entry i − 1 is never tested
        e ← floor entry j
        if e has no tile or (DT1 flags16 of e's tile) & 0x02 = 0: continue
        (cx, cy) ← ((e.x + tx)·5 + 3, (e.y + ty)·5 + 3)             ; (tx, ty): the room's tile origin
        if CellTestAt(room, cx, cy, 0x100) ≠ 0: continue           ; a monster on the centre, or 0x27
        for (dx, dy) in g_SpawnTileOffsets:
          if CollisionTest(room, cx + dx, cy + dy, 2, 0x1C09) = 0: return (cx, cy)    ; the centre, not the offset cell
      return (0, 0)
```

- [C] Only the frog demons (`frogdemon1..3`, levels 77, 78, 93) reach this placement: `MonSpawnTry` excludes the other seven `spawnCol` 1
  classes by class number. The run predicted 195 calls in levels 77 and 78, with 15 creations. (tbl:MonStats2.txt:spawnCol,
  fn:sub_005B2A00_MonSpawnTry@0x005B2A00, run:2026-10-14-collision)
- [C] The returned point can lie in a near room. The group and minions of that monster then use that room as hint and draw from its
  seed (Inputs and oracles). (fn:sub_005B2700_SpawnPosOnTile@0x005B2700, run:2026-10-14-collision)
- [C] The DT1 flags16 is the tile record's `+0x06` read as a u16 ([fmt:dt1](../../formats/dt1.md)): in memory the u16 at `+0x06` of
  every logged tile record (24 035 TL records, 7111 distinct tiles of 150 DT1 files) equals the file's `sound` and `animated`
  bytes. (fn:TILE_GetFlags16@0x00604BC0, fmt:dt1#tile-headers, run:2026-10-14-collision, run:2026-10-15-objects)

### The predicate order in the population pass

```mermaid
flowchart TD
  sp["SpawnPosPick try: 2 room draws"] --> nw{"avoidWarp and NearWarpTest?"}
  nw -->|"yes"| sp
  nw -->|"no"| lr{"box and LogicRegionIdAt<br/>differs from box id?"}
  lr -->|"yes"| sp
  lr -->|"no"| pr["probe MonSpawnTry, radius -1"]
  ring["MonSpawnTry: next ring cell"] --> rect{"inside the box or room?"}
  rect -->|"no"| ring
  rect -->|"yes"| lr2{"box and LogicRegionIdAt<br/>differs from box id?"}
  lr2 -->|"yes"| ring
  lr2 -->|"no"| cc{"SpawnClassCellTest"}
  cc -->|"false"| ring
  cc -->|"true"| ct{"CollisionTest = 0?"}
  ct -->|"no"| ring
  ct -->|"yes"| found["found"]
```

- [C] Inside `SpawnPosPick` the order per try is `NearWarpTest` (when `avoidWarp`), then `LogicRegionIdAt` (with a box), then the probe.
  Inside `MonSpawnTry` the order per ring cell is the rectangle test (no call), `LogicRegionIdAt` (with a box), `SpawnClassCellTest`,
  then `CollisionTest`. A test that fails skips the later ones, so a reimplementation must not call them: `NearWarpTest`'s side
  effects (§ I) happen only for points that reach it. (fn:sub_0054DC40_SpawnPosPick@0x0054DC40, fn:sub_005B2A00_MonSpawnTry@0x005B2A00,
  run:2026-10-13-mon-spawn, run:2026-10-14-collision)

### Readers only named

- [I] The planners read this grid through `COLL_PatternTestBool`: [path/search § A1](../path/search.md#a1-a-cell-read-blocked), and [path/overview § F](../path/README.md#f-the-grid-a-planner-reads) for the live grid, the masks and the counted oracle. (fn:COLL_PatternTestBool@0x0064D910)
- [I] Movement (`COLL_SizeMove`, `COLL_PatternMove`, the step), the free-spot searches (`COLL_FindFreeNear`,
  `COLL_FindFreeSpiral`, which `SpecialMonPlace` uses) and the line walk (`COLL_LineTest`) read the same grid. They wait on a
  `monsters/ai` or `player/movement` row. (fn:COLL_FindFreeNear@0x0064DEA0, fn:COLL_FindFreeSpiral@0x0064E840,
  fn:sub_005A09E0_SpecialMonPlace@0x005A09E0, fn:COLL_LineTest@0x0064E260)

## Outputs

- Per active room: its `CollMap` (§ A), changed afterwards by every mark and unmark (§ F) and by `TileCollisionUpdate` (§ B). [C]
  (fn:COLL_MapBuild@0x0064C900, run:2026-10-14-collision)
- Per preset or outdoor DRLG room: the logic record (one box, or the flood's id grid, box grid and box list), and the level's
  region counter after it (§ G). [C] (fn:sub_0066D110_LogicRegionsFromDs1@0x0066D110, run:2026-10-14-collision)
- To [monsters/spawn](../monsters/spawn.md): the results of the four tests and of `SpawnPosOnTile`; the room draw of
  `SpawnPosOnTile`; and, through `NearWarpTest`, a possible room activation and level-seed draw (§ I). [C]
  (fn:sub_0054DB50_NearWarpTest@0x0054DB50, fn:sub_005B2700_SpawnPosOnTile@0x005B2700, run:2026-10-14-collision)

## Worked example

Source: the collision run, its session 7 (`-seed 2026`, Normal, expansion), level 4 *Stony
Field* (run:2026-10-14-collision). The active room is the one at tiles (1032, 1024), a type-2 DRLG room of LvlType 2. Its subtile rectangle is (5160, 5120), 40 × 40,
which is the tile rectangle (1032, 1024), 8 × 8. The cells, test results and room seeds below are logged values, which
our grid model predicts (the log passes with 0 mismatches); the draws between the room seeds were recomputed with
our reference model of the primitives. Positions are subtiles, cells are hex.

### 1. One room's grid from its tiles

At activation the near list holds five active rooms: those at tiles (1024, 1016), (1024, 1024), (1032, 1016) and
(1040, 1016), and the room itself. The right neighbour at (1040, 1024) is not
active yet, and no room below is. Of all the entries of these five rooms, 89 have their top-left subtile in the room: its own
64 floors and 25 walls. None of the neighbours contributes a tile. The finished grid has 1600 cells: 699 are `0000`, 570 `0001`,
192 `0010`, 131 `0005` and 8 `0011`.

Three entries cover the window x 5170 … 5189, y 5150 … 5159:

| Entry | Top-left | Flags | Tile | Sub-tile bytes, byte rows 0 … 4 |
|---|---|---|---|---|
| wall, orientation 1 | (5175, 5150) | `0x4005` | `Act1\Outdoors\stonewall.dt1` #48 | each row `05 05 00 00 00` |
| floor | (5185, 5155) | `0x4107` | `Act1\Outdoors\Stones.dt1` #29 | `00 00 00 00 00`, `00 00 00 00 00`, `01 01 00 00 00`, `01 01 01 00 00`, `01 01 01 00 00` |
| floors (three) | (5180, 5150), (5185, 5150), (5180, 5155) | `0x4103` | `Act1\Town\Floor.dt1` #44, #39, #40 | all zero |

- The wall's bytes are `05` in the first two columns of every row, so cells x 5175 and 5176, y 5150 … 5154 are `0005`. Its flags
  have none of `0x02`, `0x40`, `0x80`, so nothing more is OR-ed.
- The Stones floor's byte row 4 goes to map row 0 (y 5155), byte row 3 to y 5156, and byte row 2 to y 5157. So cells
  (5185 … 5187, 5155), (5185 … 5187, 5156) and (5185, 5186, 5157) get `01`. Its flags have `0x02`, so `0010` is OR-ed over the whole
  block, which gives those cells `0011` and the other cells of the block `0010`.
- The town floors have zero bytes, but their flags `0x4103` hold `0x02` as well, so their blocks are `0010`. The floors at x 5170
  and 5175 have flags `0x4001` and stay `0000`.

```text
y \ x  5170 5171 5172 5173 5174 5175 5176 5177 5178 5179 5180 … 5184 5185 5186 5187 5188 5189
5150   0000 0000 0000 0000 0000 0005 0005 0000 0000 0000 0010 … 0010 0010 0010 0010 0010 0010
5154   0000 0000 0000 0000 0000 0005 0005 0000 0000 0000 0010 … 0010 0010 0010 0010 0010 0010
5155   0000 0000 0000 0000 0000 0000 0000 0000 0000 0000 0010 … 0010 0011 0011 0011 0010 0010
5156   0000 0000 0000 0000 0000 0000 0000 0000 0000 0000 0010 … 0010 0011 0011 0011 0010 0010
5157   0000 0000 0000 0000 0000 0000 0000 0000 0000 0000 0010 … 0010 0011 0011 0010 0010 0010
5158   0000 0000 0000 0000 0000 0000 0000 0000 0000 0000 0010 … 0010 0010 0010 0010 0010 0010
5159   0000 0000 0000 0000 0000 0000 0000 0000 0000 0000 0010 … 0010 0010 0010 0010 0010 0010
```

Rows 5151 … 5153 equal row 5150. The dumped grid matches the model cell for cell.

### 2. A contested placement

At the start of this room's population pass the snapshot equals the activation grid here, except for one object
the presets and objects window marked (`0x400` at (5164, 5147)). The room's logic record is a single box with id 1, rectangle
(1032, 1024)–(1040, 1032), so the bounds are x 5160 … 5199 and y 5120 … 5159. The snapshot near list of the room is the five rooms
above plus the right neighbour at (1040, 1024), and no room in it holds a subtile with y ≥ 5160.

An attempt's class pick returns `foulcrow1` (class 15), the `spawn` class of the pool's `crownest1`. Its `SizeX` is 2 and its `spawnCol` 0,
so it tests size 2 with mask `0x3C01`. Its leader is created at (5181, 5158). That footprint is all `0010`, and `0010 & 3C01 = 0`, so bit 4 does not block. The
creation marks a plus of `0100` around (5181, 5158) and `1000` on the centre, twice, and the refresh unmarks and marks it again with
pattern 1. The group has two members, each placed with `MonSpawnTry{near the leader, box, class 15, radius 3}` around (5181, 5158).

**Member 1**, room seed `FD112001:20B4FEA2` at entry, ring s = 3:

| Draw | Room seed low | Result |
|---|---|---|
| 1 | `ABA92F67`, odd | dx = s = 3, dy = `Range(3)`, direction (0, 1) |
| `Range(3)` | `FD12CBDE` | dy = 0 |
| 2 | `3370F564`, even | dx stays +3 |
| 3 | `BCDB2A05`, odd | dy = −0 = 0 |

The walk starts at (5184, 5158) and moves before each test:

| Cell | Inside? | `CollisionTest(size 2, 0x3C01)` | Why |
|---|---|---|---|
| (5184, 5159) | yes | `0027` | the bottom row: the plus's lower cell (5184, 5160) is in no reachable room, `0x27` unmasked |
| (5184, 5160) … (5184, 5161) | no | — | below the box; at (5184, 5161) = (r, b) the walk turns to (−1, 0) |
| (5183 … 5178, 5161), (5178, 5160) | no | — | at (5178, 5161) = (l, b) the walk turns to (0, −1) |
| (5178, 5159) | yes | `0027` | the same out-of-room lower cell |
| (5178, 5158) | yes | `0000` | → created, room seed `BCDB2A05:1574AC10` |

**Member 2**, ring s = 3: draw 1 `439CD1E9` odd → dx = 3, `Range(3)` on `60BBD402` → dy = 2, then `018AA5FB` odd → dx = −3,
then `A389B7EA` even → dy = +2. The start is (5178, 5160) with direction (0, 1). It moves to (5178, 5161), turns at (l, b) to (0, −1), and
passes (5178, 5160), both outside. Member 1 now stands at (5178, 5158): cells (5177 … 5179, 5158), (5178, 5157) and (5178, 5159) hold
`0100`, and (5178, 5158) holds `1100`.

| Cell | `CollisionTest` | Footprint cells that count |
|---|---|---|
| (5178, 5159) | `1027` | (5178, 5158) `1100 & 3C01 = 1000`, plus `0x27` for (5178, 5160) |
| (5178, 5158) | `1000` | its own centre `1100` |
| (5178, 5157) | `1000` | the lower cell (5178, 5158) `1100` |
| (5178, 5156) | `0000` | the lower cell (5178, 5157) is `0100`, and `0100 & 3C01 = 0` → created, room seed `A389B7EA:00A49AD5` |

Member 2 is placed with one cell of member 1's footprint inside its own footprint. Only member 1's `1000` centre blocked it. Such
an acceptance, a footprint overlapping a placed member's, is one the run was set up to catch: it had 67 of them. The spawn spec's worked example in
[monsters/spawn](../monsters/spawn.md#worked-example) has the same shape: there (15559, 5615) = 39 = `0x27` and (15558, 5615) =
4096 = `0x1000`. Its log carries no snapshot, so it is not reproduced here.

## Reimplementation notes

- **`0x27` is not masked.** A footprint cell outside every reachable room makes the test return `0x27` or more, whatever the mask,
  so such a cell always rejects. This is what keeps monsters off the rows next to an inactive neighbour. [C]
  (fn:COLL_CellTest@0x0064D450, run:2026-10-14-collision)
- **But a plus whose centre is in no room returns the mask itself**, not `0x27`. A mask of 0 then accepts. [C]
  (fn:COLL_PlusTest@0x0064D100, run:2026-10-14-collision)
- **"Reachable" means the hint room or its near list.** A cell in an active room outside the hint's near list is "no room".
  [C] (fn:sub_00463740_RoomAtSubtile@0x00463740, run:2026-10-14-collision)
- **The grid depends on activation order.** Store, for each room, which near rooms were active at its activation. Never re-stamp
  a grid when a neighbour activates. Border tiles can end up in no grid at all. [C] (fn:COLL_MapBuild@0x0064C900, run:2026-10-14-collision)
- **Rows are reversed.** Byte row 4 of the DT1 sub-tile bytes is the top row of the 5 × 5 block. [C] (fn:COLL_StampTile@0x0064C4C0,
  run:2026-10-14-collision)
- **The monster bit does not block a default spawn.** Only the `0x1000` centre bits do. A reimplementation that tests a monster's
  whole footprint places fewer monsters. [C] (fn:COLL_PatternMark@0x0064EA90, run:2026-10-14-collision)
- **Wraiths: pattern 5 lasts only until the refresh.** Mark the creation pattern, then run the refresh before the next test. A
  model that keeps pattern 5 lets the next member stand on the wraith's centre. [C] (fn:sub_00649CA0_PathPatternRefresh@0x00649CA0,
  run:2026-10-14-collision)
- **Unmarks are not reference-counted.** Clearing one unit's footprint clears the shared bits of an overlapping unit. Run the
  marks and unmarks in the game's order; a union of the units present is not the grid ([§ F7](#f7-no-bit-is-reference-counted-the-grid-is-the-result-of-its-operations-in-order)). [C]
  (fn:COLL_PatternUnmark@0x0064EC10, run:2026-10-14-collision)
- **The two copies mark a corpse differently.** A server model takes the 3×3 at the death and keeps the record's pattern and mask;
  the plus at pattern 5 is the client's ([§ F5](#f5-corpse-marks-by-copy-of-the-grid)). [C] (0x005A65D9, 0x004B05E3, run:2026-11-04-path-2)
- **`NearWarpTest` has side effects.** It can activate a room (with all its seed draws and its grid) and step the level seed. Call
  it exactly where the game does, and only when the earlier tests let the point through. [C] (fn:sub_0066B2B0_LevelPointFind@0x0066B2B0,
  run:2026-10-14-collision)
- **`SpawnPosOnTile` never tests entry `i − 1`**, and `i = 0` becomes 1. It returns the tile centre, not the offset cell it tested.
  [C] (fn:sub_005B2700_SpawnPosOnTile@0x005B2700, run:2026-10-14-collision)
- **`LogicBoxSingle` resets the level's region counter.** Flood ids after a single-box room restart from 1. [C]
  (fn:sub_0066CCB0_LogicBoxSingle@0x0066CCB0, run:2026-10-14-collision, run:2026-10-15-objects)

## Evidence

- How the statements above were read: the three call sites of § B by Ghidra's references and a raw rel32 scan; the
  second path run's section 13 is `tools/path.py check` (`workspace/logs/path/2026-11-04-path-2-check.txt`); the
  client copy split of § F5 by `tools/corpse_copy.py`, the depth-3 walk of § F6 by `tools/path_reach.py`, the mask scan
  of § F5 by `tools/collmask_scan.py`. The worked example is the log `collision-s7-2026-normal-a1.log`, predicted by
  `tools/collision.py check` and recomputed with `tools/rng.py`: the active room is `0x035A5600` (DRLG room
  `0x02DCAB00`), its near rooms `0x035A7780`, `0x035A5580`, `0x035A7800`, `0x035A6100` and the right neighbour
  `0x035A5680`; activation is the `CB` line 8034, the pass starts at line 8304, members 1 and 2 at lines 8453 and 8482.
  The spawn spec's example is plan 0014's.
- [findings/path/0008-corpse-remainders.md](../../findings/path/0008-corpse-remainders.md): the relocated dead, `UNIT_CollUnmark`'s second argument, F5a's last call, a server revival, the immediate move masks.
- [findings/drlg/0005-collision.md](../../findings/drlg/0005-collision.md): the whole subsystem, §§ 1–13, with the Phase 1b
  corrections (C1 `deadCol`, C2 missiles) and the Phase 2 wraith correction; § 14, the objects window on the grid model
  (plan 0027 Phase 2: `COLL_WHTest` and the object marks predicted); § Plan 0039 batch P1a (bits 3 and 14, created-dead
  monsters, the two marks, the refresh on every creation); the plan 0038 sections that raised this spec's inferred statements
  (re-tagged 2026-10-27): S4a (the flood tables and the counter reset, the OR stamp, the tile and object writers of bits 1, 2,
  4, 5, 6, 7 and 11, `SizeMark` for missiles, sizes by unit type, type 5, the barrier grid and the neighbour merge, flags16),
  S4b (the one caller of `TileCollisionUpdate`, the pool footprint counts, the d-none sizes), H5b (the unmasked `0x27`
  rectangle result, the door `0x400`, the zero-size object) and H5d (the `spawnCol` 1 and 3 masks, entry flag `0x80`, ground
  items, `CollisionTest` sizes 0 and 1, patterns 3 and 4 with the `MonIsNpc` correction, `SpawnClassCellTest` 228, 298 and
  528, the `Position` levels).
- [findings/drlg/experiments.md § run:2026-10-27-sweep-collision](../../findings/drlg/experiments.md#run2026-10-27-sweep-collision):
  nine sessions with before and after cells around each call; [findings/objects/experiments.md § run:2026-10-19-h5b-objects](../../findings/objects/experiments.md#run2026-10-19-h5b-objects).
- [findings/objects/experiments.md § run:2026-10-15-objects](../../findings/objects/experiments.md#run2026-10-15-objects) and its
  2026-10-15 addendum: 5859 `COLL_WHTest` results and 1847 object marks predicted, 0 mismatches; the older collision and monspawn
  runs re-checked at 0.
- [findings/drlg/experiments.md § run:2026-10-14-collision](../../findings/drlg/experiments.md#run2026-10-14-collision): seven
  sessions, 1439 activation dumps over 12 LvlTypes, 378 floods, 75 756 population and 20 537 collision checks with 0 mismatches,
  the required cases, R1–R3, C1, C2 and the remaining oracles.
- [findings/monsters/0002 §§ 6 and 9](../../findings/monsters/0002-room-population.md#6-placement-monspawntry): the callers and
  which oracles are replaced.
- [findings/skills/0002-missiles.md §§ 4–5](../../findings/skills/0002-missiles.md#4-each-frame): the missile side of the `0x40`
  mark (do function 3, the unmark at the end, `CollideType` 7), plan 0045 P1.2.
- [findings/path/0005-grid-rules.md](../../findings/path/0005-grid-rules.md) and [0006-holdout.md](../../findings/path/0006-holdout.md),
  with [findings/path/experiments.md § run:2026-11-04-path-2](../../findings/path/experiments.md#run2026-11-04-path-2): the corpse
  copies, the object bits, the plan's target, the act change, the reserved landings and the cases of § F7 (plan 0054).
- `tools/collision.py check`: the model behind the confirmed tags and the worked example.
- Formats and tables: [fmt:dt1 § Sub-tile flags](../../formats/dt1.md#sub-tile-flags) and its survey,
  [MonStats2 § Footprint and collision columns](../../tables/MonStats2.md#footprint-and-collision-columns-plan-0017-phase-0),
  [MonStats](../../tables/MonStats.md), [Levels](../../tables/Levels.md), [LvlPrest](../../tables/LvlPrest.md).
- Types: `re/types/collision.h` (`CollMap`, `DungeonRoom`, `RoomTileEntry`, `DynPathColl`), `re/types/monspawn.h` (`LogicBox`,
  `LogicRecord`, `DrlgGrid`).
- Upstream: [drlg/overview](README.md), [drlg/room-tiles](room-tiles.md), [drlg/preset](preset.md), [rng](../rng/README.md).
  Downstream: [monsters/spawn](../monsters/spawn.md), [objects](../objects/README.md) (its placers call `COLL_WHTest`; its
  creations make the object marks of § F).

## Open questions

- [L] **C2's reader.** The `0x40` missile mark is reproduced, and the masks `0x01C0` and `0` are exercised (Constants: in the kept logs of
  the earlier runs, counted at run:2026-10-27-sweep-collision), but no `0x01C0` ring test was logged with a `Collision` missile in the room, so no
  rejection by bit 6 is seen. (`suckernest1`'s `0x01C0` cell test has no stock case, § H.) On the missile side the code has no
  stock reader (`CollideType` 7 is unused) and a second writer, do function 3 (§ F, plan 0045 P1.2).
- ~~**Entry flag `0x80`** (cell bit 16 → grid `0x04` over the tile) was never seen; which cells carry cell bits 16, 17 and 28
  stays with drlg/0002.~~ Answered (plan 0027 Phase 2): [drlg/room-tiles](room-tiles.md) step 9d now gives the full flag word per
  entry kind, `0x80` included (1164 entries carry it in the 40 logs), from
  [drlg/0002 § Entry flags](../../findings/drlg/0002-room-build-draws.md#entry-flags-in-full-and-the-entry-chains-plan-0027-phase-2-2026-10-15);
  its grid `0x04` is seen in Harrogath, in two kept logs counted at run:2026-10-27-sweep-collision (§ A3).
- [L] **`TileCollisionUpdate`'s clear and re-stamp** (§ B) were never reached: none of its 41 logged calls (4 in
  run:2026-10-14-collision, 37 in run:2026-10-27-sweep-collision) had the tile in a room it could reach. A level where a bit-2
  merge reaches an already active neighbour is still to find.
- ~~**`CollisionTest` sizes 0 and 1** as placement tests, and the `0xFFFF` value for another size, were not reached.~~ Answered:
  sizes 0 and 1 are one-cell tests (§ E, run:2026-10-27-sweep-collision); no stock size reaches `0xFFFF` (Constants).
- ~~**`SpawnClassCellTest` `BaseId`s 228 (`sarcophagus`), 334 (`suckernest1`) and 528 (`evilhut`)** were not reached.~~ Answered
  for 228 and 528 (§ H, run:2026-10-27-sweep-collision); 334 has no stock creation source, so its cell test has no observable.
- ~~**NPC patterns 3 and 4** (`0x2000` centre bits) were not reached.~~ Answered (§ F2, run:2026-10-27-sweep-collision), with the
  correction that the upgrade is for `npc` **or** `inTown`.
- [L] **`MonIsNpc`'s `npc` half and the unit `+0xC4` bit 31 branch** (§ F2). No stock row has `npc` without `inTown` and with
  `interact` clear, so only an edited MonStats row would separate the `npc` test from an `inTown`-only reading; no creation
  separated the `+0xC4` branch either.
- [L] **`flying`.** No `flying` test was seen in the spawn path; a flying class with `spawnCol` 0 placed on a bit-0 cell would show one.
  Not reached.
- ~~**Arcane Sanctuary (74) and Canyon of the Magi (46)**, the other `Position` levels with population: the level-seed step is
  still seen in Tristram only.~~ Answered: run:2026-10-27-sweep-collision logged both, and level 125, one step per lookup (§ I2).
  [L] **The operand with two or more matches**: every lookup met had one match, so the draw's operand (`n`) is not separated.
- [L] The object masks were not exercised as **spawn-test rejections** (the population pass), and the ground-item mark `0x200`
  of the items an object's drop creates is still applied from the log (their drop-spot search is not modelled,
  [chain/0002 § 10](../../findings/chain/0002-retirements.md#10-oracle-6-an-objects-drop)); the gold drop's items are
  modelled since plan 0048 Phase 1, their spot predicted in 69 of 71. Since plan 0027 Phase 2 the object marks
  and the object placers' `COLL_WHTest` results are predicted (§ E6, § F); the door `0x400` is reached (run:2026-10-15-objects and
  run:2026-10-19-h5b-objects, counted at H5b), and no stock door takes `0x804`.
  Spawn-test rejections on bits 4, 8, 9, 11 and 13 were not reached. Units that move between their room's activation and its
  objects window (players, wandering monsters) are not modelled, because their moves are not logged; none of the 5859 object
  tests needed one ([drlg/0005 § 14](../../findings/drlg/0005-collision.md#14-plan-0027-phase-2-the-objects-window-on-the-grid-model-2026-10-15)).
- ~~Which bit-2 nodes `LOGIC_BarrierGridBuild` reads from neighbours, and the edge coordinates of the two `LOGIC_EdgeMerge` calls per tile.~~
  Answered by [drlg/0005 § Plan 0038 batch S4a](../../findings/drlg/0005-collision.md#plan-0038-batch-s4a-2026-10-16) rows 43–44;
  § G2 states both (plan 0039 Phase 2).
- ~~No writer of bits 3 and 14 was found.~~ Answered: there is none on stock data (§ D, after the bit table;
  [drlg/0005 § Plan 0039 batch P1a](../../findings/drlg/0005-collision.md#plan-0039-batch-p1a-2026-10-16)).
- ~~Whether a monster created dead also honours `deadCol`; which callers make the two `UNIT_CollMark` calls inside `SUnitCreate`;
  whether the post-create refresh runs on every path that creates a monster.~~ Answered (§ F: the two marks named, the refresh on
  every server monster creation, a monster created dead;
  [drlg/0005 § Plan 0039 batch P1a](../../findings/drlg/0005-collision.md#plan-0039-batch-p1a-2026-10-16)).
- [L] **The player after an act change** (§ F6) beyond the hold-out's 7 and 3, short of the floors of 10; a waypoint hop needs the
  waypoint's position from the game. ([path/0006](../../findings/path/0006-holdout.md), [routed](../../backlog/archive/2026-11-04-architect-reverser-0054-grid-tie-operations-in-order-own-hold.md))
- [L] **The operations in order** (§ F7). Whether a model that applies the marks and unmarks in the game's order, with 0x005CAF8E as a
  corpse call, leaves 0 wrong plans: the 11's causes have not been tested on data they did not see, and the logger holds no
  marked-state field and no line per ordinary mark. ([path/0006](../../findings/path/0006-holdout.md), [routed](../../backlog/archive/2026-11-04-architect-reverser-0054-grid-tie-operations-in-order-own-hold.md))
- ~~A monster relocated dead with `deadCol` 1; `UNIT_CollUnmark`'s second argument; `UnitCorpseColl`'s last call; how a monster brought back on the server is marked
  again.~~ Read from the code, no game ran: [§ F5](#f5-corpse-marks-by-copy-of-the-grid), [path/0008](../../findings/path/0008-corpse-remainders.md).
- [L] **A relocated dead monster and a server revival, in a log.** Neither is logged with its grid, so § F5's readings of them stay code readings; the corpse-mark lines of a
  harness run would show both. ~~Whether the routes not followed there re-mark otherwise (`MERC_Resurrect`, `AiFetishReviveCb`, `Pkt41Resurrect`, `SkillSt21Revive`, a
  dead-to-alive `MonSetMode`) is not read.~~ Answered by code reading ([§ F5](#f5-corpse-marks-by-copy-of-the-grid), [path/0008 item 4](../../findings/path/0008-corpse-remainders.md)). ([path/0008 § Open questions](../../findings/path/0008-corpse-remainders.md#open-questions))
- [L] **What sets the `0x200` cells the units listed do not explain**: 92 597 differing cells on the hold-out, on which no plan
  depends, with no logged type-4 entry. ([path/0005](../../findings/path/0005-grid-rules.md), [path/0006](../../findings/path/0006-holdout.md), [routed](../../backlog/archive/2026-11-04-architect-reverser-scol-review-corpse-remainders.md))
- ~~The warp points of outdoor rooms (levels 4 and 44 in the run) still need drlg/outdoor~~: predicted since
  [drlg/outdoor](outdoor.md) (run:2026-10-15-drlg-outdoor). [L] The type-11 point is still taken from the log. The rest of
  the warp points is [drlg/warps](warps.md).
