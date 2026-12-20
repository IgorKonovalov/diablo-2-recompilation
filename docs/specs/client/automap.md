---
spec: client/automap
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [rng, drlg/room-tiles, client/fonts, net/messages]
consumed_by: [client/ui]
tags: {C: 29, I: 22, L: 1}
updated: 2026-12-20
---

# Client automap: `AutoMap.txt` matching, AVL cell trees, `.map`/`.ma0`–`.ma3` persistence and markers

## Purpose

Given revealed room DT1 tiles, static objects/NPCs, live unit positions and the single-player map seeds from
`S2C 0x03` (`LoadAct`), the client automap matches tiles against `AutoMap.txt` using a dedicated static client RNG,
projects coordinates into automap space, stores and deduplicates cells in four per-layer balanced AVL trees
(`list0..list3`), persists and reloads explored layers in `<char>.map` and `<char>.ma0`–`.ma3`, polls player motion
against an octagonal reveal threshold, and renders explored cells, dynamic markers, zoom/scroll/fade and the top-right
HUD status overlay.

Scope is [ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md): specification covers matching, tree
storage, persistence, reveal triggers and draw-list submission up to the abstract graphics boundary.

## Entry points

| When | Function | Tag |
|---|---|---|
| Startup table load & cel-group / colour init | `fn:sub_0061FCF0_AutomapTxtLoad@0x0061FCF0`, `fn:AUTOMAP_ParseLevelName@0x0061FC10`, `fn:AUTOMAP_ParseTileName@0x0061FC80`, `fn:AUTOMAP_Init@0x0045A4C0`, `fn:AUTOMAP_InitColors@0x0045A620` | [C] `ParseLevelName`, `ParseTileName` (`run:2026-12-20-tooltips-automap-emu`); [I] `AutomapTxtLoad`, `Init`, `InitColors` (`0x0061FCF0`, `0x0045A4C0`, `0x0045A620`) |
| Tile lookup, projection, unit marker & AVL insertion | `fn:sub_0061FFF0_AutomapCellFind@0x0061FFF0`, `fn:sub_00457CF0_AutomapTileAdd@0x00457CF0`, `fn:AUTOMAP_AddUnitMarker@0x00457E80`, `fn:AUTOMAP_AllocCell@0x00457C30`, `fn:AUTOMAP_InsertCell@0x00457B00` | [C] `AutomapCellFind`, `AutomapTileAdd`, `InsertCell` (`run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`); [I] `AddUnitMarker`, `AllocCell` (`0x00457E80`, `0x00457C30`) |
| Per-tick exploration reveal | `fn:AUTOMAP_TickReveal@0x00459020`, `fn:sub_00458F40_AutomapRoomTilesAdd@0x00458F40` | [C] `TickReveal` octagonal distance (`run:2026-12-20-client-ui-live`); [I] `AutomapRoomTilesAdd` (`0x00458F40`) |
| `.map`/`.ma0`–`.ma3` open, save, load, layer switch & exit flush | `fn:AUTOMAP_OpenSlotFile@0x00457F40`, `fn:AUTOMAP_WriteLayerBlock@0x00458200`, `fn:AUTOMAP_MeasureUnsaved@0x00458440`, `fn:AUTOMAP_SerializeUnsaved@0x00458470`, `fn:AUTOMAP_SaveActiveLayer@0x004584C0`, `fn:AUTOMAP_LoadLayerFile@0x00458750`, `fn:AUTOMAP_SwitchLayer@0x00458D40`, `fn:AUTOMAP_Shutdown@0x0045A5C0` | [C] live `.map`/`.ma0` save/reload/switch (`run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`); [I] 4-slot eviction, chained `next_block_offset != 0` & `act_misc_seed` mismatch skip (`0x00457F40`, `0x00458200`, `0x00458750`) |
| Rendering, dynamic markers, zoom & HUD overlay | `fn:AUTOMAP_DrawCells@0x00459440`, `fn:AUTOMAP_DrawDynamicMarkers@0x00459BC0`, `fn:AUTOMAP_DrawCross@0x0045A860`, `fn:AUTOMAP_ToggleScale@0x0045A720`, `fn:AUTOMAP_DrawHudOverlay@0x0045AD60` | [I] (`0x00459440`, `0x00459BC0`, `0x0045A860`, `0x0045A720`, `0x0045AD60`) |

## Inputs

### Tables and formats

| Anchor | Used for |
|---|---|
| `tbl:AutoMap.txt:LevelName`, `tbl:AutoMap.txt:TileName`, `tbl:AutoMap.txt:Style`, `tbl:AutoMap.txt:StartSequence`, `tbl:AutoMap.txt:EndSequence`, `tbl:AutoMap.txt:Cel1` | `3 286` rows mapping `(levelType, tileType, style, seq)` to `1..4` automap cel IDs (`0..1 498`) |
| `tbl:Levels.txt:Layer`, `tbl:Levels.txt:LevelType` | `100` automap layer slots (`0..99`) and `levelType` range index |
| `tbl:MonStats2.txt:Id`, `tbl:Objects.txt:Name` | Static unit/object automap icon cel IDs (`MonStats2+0x118`, `Objects+0x1BC`) |
| `fmt:automap-ma#char-map-24-bytes`, `fmt:automap-ma#char-ma0ma3` | `.map` 24-byte directory and `.ma0`–`.ma3` offset table + 32-byte chained layer headers + 6-byte cell lists |

### Runtime state

| State | Type | Source |
|---|---|---|
| Dedicated automap RNG seed (`*0x00744504`) | `Seed64` ([rng](../rng/README.md)) | Static client RNG initialized to seed `0` in `fn:sub_0061FCF0_AutomapTxtLoad@0x0061FCF0`; completely isolated from server/unit RNG streams |
| Compiled `AutoMap` rows (`0x0096CA28`) & per-`levelType` spans (`0x0096C8D0`) | `AutomapRow[3286]`, `{i32 start, i32 end}[]` | `32`-byte compiled records and `[startRow, endRow)` range lookup table |
| Cel-group dedup table (`0x007A3150`) | `i32[2048]` | Initialized to `-1`, populated with `49` `(cel, group)` pairs (`0x00711258..0x007113E0`, `18` wall/corner groups `0..17`) by `fn:AUTOMAP_Init@0x0045A4C0` |
| Slab pool (`0x007A5158`, count `0x007A515C`) & 4 AVL roots | `AutomapCell` slabs (`512 × 20 + 4 = 0x2804` B) | Active layer's four balanced AVL trees (`list0` Floors, `list1` Walls, `list2` Objects/NPCs, `list3` Town panorama extras) |
| `g_pAutomapSeeds[0..1]` | `u32[2]` | `seeds[0] = map_seed`, `seeds[1] = act_misc_seed` from `S2C 0x03` (`LoadAct` `+8`, [net/messages](../net/messages.md)) |
| Scale divisor (`0x00711254`), scroll offset, fade mode (`0..3`) | `i32` | `10` (full-screen overlay) vs `20` (corner mini-map), `±16` px arrow scroll, center-fade mode |

### Constants

| Name | Value | Anchor | Tag |
|---|---|---|---|
| `AutoMap.txt` `LevelName` / `TileName` tables | `36` `16`-byte level names (`0x006E7D50`), `20` `8`-byte tile names (`0x006E7F90`); `"0"` maps to `0` | `fn:AUTOMAP_ParseLevelName@0x0061FC10`, `fn:AUTOMAP_ParseTileName@0x0061FC80`, `run:2026-12-20-tooltips-automap-emu` | [C] |
| Wildcard `Style` / `StartSequence` | `0xFF` (`-1` stored as `u8`) matches any `style` or any `seq` | `fn:sub_0061FFF0_AutomapCellFind@0x0061FFF0`, `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live` | [C] |
| `.map` version & `.ma*` layer-offset table size | `version == 12` (`0x0C`), `4` slots (`.ma0`–`.ma3`), `100 × u32` (`400` B) offset table, `32` B block header, `6` B cell record `{u16 cel, i16 x, i16 y}` | `fn:AUTOMAP_OpenSlotFile@0x00457F40`, `fn:AUTOMAP_WriteLayerBlock@0x00458200`, `fn:AUTOMAP_LoadLayerFile@0x00458750`, `run:2026-12-20-client-ui-live` | [C] |
| Exploration reveal octagonal threshold | `d = (min(dx, dy) + 2 × max(dx, dy)) ÷ 2 > 79` (`≥ 80`) | `fn:AUTOMAP_TickReveal@0x00459020`, `run:2026-12-20-client-ui-live` | [C] |
| Center-fade octagonal radii | `< 150`, `< 100`, `< 50` px from screen center | `fn:AUTOMAP_DrawCells@0x00459440` | [I] |

## Algorithm

### A. `AutoMap.txt` loading and tile-to-cel matching

```mermaid
flowchart LR
  T["DT1 TileInstance (flags & 0x20000)"] --> F{"flags & 0x40000?"}
  F -->|"yes"| SKIP["Skip"]
  F -->|"no"| SET["Set 0x40000; resolve LevelDef.levelType"]
  SET --> FIND["AutomapCellFind(lt, tt, style, seq)<br/>linear scan [startRow, endRow)"]
  FIND -->|"match"| RNG["RNG_RangeB(*0x00744504, row.nCels)<br/>(stepped even if nCels == 1)"]
  RNG --> PROJ["MacroTileToIsoPx / 10<br/>if orient >= 16: y += 24"]
  PROJ --> INS["AUTOMAP_InsertCell (AVL by y, x, celGroup)"]
```

```
A1. Name parsing and AutoMap.txt compilation:
  1. AUTOMAP_ParseLevelName(name) / AUTOMAP_ParseTileName(name):                          [C] (fn:AUTOMAP_ParseLevelName@0x0061FC10, fn:AUTOMAP_ParseTileName@0x0061FC80, run:2026-12-20-tooltips-automap-emu)
       if name[0] = '0' then return 0
       linearly compare against 36 16-byte level names at 0x006E7D50 ("None", "1 Town",
       ..., "5 Lava") or 20 8-byte tile names at 0x006E7F90 ("fl", "wl", ..., "fi");
       on miss, fatal_assert (0x00408090). (60/60 emulated cases.)
  2. sub_0061FCF0_AutomapTxtLoad initializes static RNG *0x00744504 to seed 0, compiles   [I] (fn:sub_0061FCF0_AutomapTxtLoad@0x0061FCF0, tbl:AutoMap.txt:LevelName)
     all 3 286 non-"Expansion" rows into 32-byte records at 0x0096CA28:
       {i32 levelType, i32 tileType, u8 style, u8 startSeq, u8 endSeq, u8 pad,
        i32 cel[4], i32 nCels}
     where nCels ∈ 1..4 counts leading cel[k] != -1 (asserts if 0), and records per-
     levelType [startRow, endRow) spans at 0x0096C8D0 (initialized to -1).

A2. sub_0061FFF0_AutomapCellFind(levelType: i32, tileType: i32, style: u8, seq: u8) -> i32: [C] (fn:sub_0061FFF0_AutomapCellFind@0x0061FFF0, fn:RNG_RangeB@0x0045C3E0, run:2026-12-20-tooltips-automap-emu, run:2026-12-20-client-ui-live)
  1. if levelType = 0 or span[levelType].start = -1 then return -1
  2. for i in span[levelType].start ..< span[levelType].end:
       r ← rows[i]
       if r.levelType = levelType and r.tileType = tileType
          and (r.style = 0xFF or r.style = style)
          and (r.startSeq = 0xFF or (r.startSeq ≤ seq and seq ≤ r.endSeq)) then:          ; INCLUSIVE endSeq (am_excl_end_seq fails 871 live)
         idx: u32 ← RNG_RangeB(*0x00744504, r.nCels)                                      ; draw#1 (steps LCG even when r.nCels = 1!)
         return r.cel[idx]
  3. return -1
     (12/12 emulated + 11 051/11 051 live calls across all 3 286 real AutoMap.txt rows.)
```

### B. Coordinate projection, AVL cell tree and cel-group deduplication

```
B1. Tile projection (sub_00457CF0_AutomapTileAdd):                                        [C] (fn:sub_00457CF0_AutomapTileAdd@0x00457CF0, fn:sub_00643310_MacroTileToIsoPx@0x00643310, run:2026-12-20-tooltips-automap-emu, run:2026-12-20-client-ui-live)
  1. if (tile.flags & 0x40000) ≠ 0 then return
     tile.flags |= 0x40000
  2. levelType ← LevelDef[room.room2.levelId].levelType (0x00642750)
     cel ← sub_0061FFF0_AutomapCellFind(levelType, tileType, style, seq)
     if cel < 0 then return
  3. (isoX, isoY) ← MacroTileToIsoPx(roomX + tileX, roomY + tileY)
       ; isoX = (mx - my) × 80, isoY = (mx + my) × 40
     x: i16 ← (i16)(isoX ÷ 10)                                                            ; C signed truncation -> multiples of 8
     y: i16 ← (i16)(isoY ÷ 10)                                                            ; C signed truncation -> multiples of 4 (3 026/3 026 live)
     if tile.orient >= 16 (0x10, lower wall at tile+0x1C) then:                           ; emulated [C] (`run:2026-12-20-tooltips-automap-emu`)
       y ← y + 24 (0x18)
  4. Allocate 20-byte AutomapCell via AUTOMAP_AllocCell@0x00457C30 ({u32 fSaved=0,        [C] (`fn:AUTOMAP_InsertCell@0x00457B00`, `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`); [I] slab alloc (`fn:AUTOMAP_AllocCell@0x00457C30`)
     i16 cel, i16 x, i16 y, i16 balance=0, left=NULL, right=NULL} from 512-node 0x2804 B
     slabs) and insert into list0 (floors) or list1 (walls) via AUTOMAP_InsertCell.

B2. Static unit/object marker offset (AUTOMAP_AddUnitMarker):                             [I] (fn:AUTOMAP_AddUnitMarker@0x00457E80)
  1. x: i16 ← (i16)(unitIsoX ÷ 10) + 1
     y: i16 ← (i16)(unitIsoY ÷ 10) - 3
  2. Insert into list2 (Objects/NPCs) via AUTOMAP_InsertCell (explaining why list2
     coordinates in .ma* files are not multiples of 8 or 4).

B3. AVL insertion and cel-group deduplication (AUTOMAP_InsertCell):                       [C] (fn:AUTOMAP_InsertCell@0x00457B00, run:2026-12-20-tooltips-automap-emu, run:2026-12-20-client-ui-live)
  1. Compare incoming node against cur:
       cmp ← (i32)node.y - (i32)cur.y
       if cmp = 0 then cmp ← (i32)node.x - (i32)cur.x
       if cmp = 0 then:
         ga ← g_AutomapCelGroup[node.cel]                                                 ; 0x007A3150 (2 048 i32 entries)
         gb ← g_AutomapCelGroup[cur.cel]
         if ga = -1 or gb = -1 or ga = gb then return 0 (drop duplicate; am_keep_all_dups fails 6 live)
         cmp ← (i32)node.cel - (i32)cur.cel                                               ; distinct wall groups coexist
  2. Recurse left (cmp < 0) or right (cmp > 0), rebalancing via AUTOMAP_AvlRebalanceLeft  [C] (`0x00457B00`, `run:2026-12-20-tooltips-automap-emu`); [I] helper addresses (`fn:AUTOMAP_AvlRebalanceLeft@0x00457900`, `fn:AUTOMAP_AvlRebalanceRight@0x004579E0`, `fn:AUTOMAP_AvlRotLeft@0x00457860`, `fn:AUTOMAP_AvlRotRight@0x004578B0`)
     / AUTOMAP_AvlRebalanceRight (LL/LR/RR/RL rotations); return 1 iff subtree height grew.
  3. Cel-group table initialization (AUTOMAP_Init@0x0045A4C0): fills 0x007A3150[0..2047]  [I] (fn:AUTOMAP_Init@0x0045A4C0, 0x00711258)
     with -1, then applies 49 (cel, group) pairs from 0x00711258..0x007113E0 across 18
     wall/corner groups (0..17, e.g., group 0 = {0,1,2,3}, group 1 = {6,7,8}, ...,
     group 17 = {533,534}).
```

### C. `.map` 4-slot directory and `.ma0`–`.ma3` chained incremental persistence

```mermaid
flowchart TD
  O["AUTOMAP_OpenSlotFile (0x00457F40)"] --> R["Read 24 B .map: {version==12, nextSlot, seeds[4]}"]
  R --> H{"map_seed in seeds[0..3]?"}
  H -->|"yes (slot i)"| F1["Open .ma slot i"]
  H -->|"no"| EV["Overwrite seeds[nextSlot], delete slot, nextSlot=(nextSlot+1)&3, write .map"]
  EV --> F2["Open recycled .ma slot"]

  F1 --> L["AUTOMAP_LoadLayerFile (0x00458750)"]
  L --> TBL["Read 400 B u32[100] Levels.Layer offset table"]
  TBL --> WALK["Walk block chain via header[+0x00] next_block_offset"]
  WALK --> G2{"header[+0x0C] == act_misc_seed?"}
  G2 -->|"yes"| ALL["Insert list0, list1, list2, list3 (fSaved = 1)"]
  G2 -->|"no"| NOL2["Insert list0, list1, list3 (fSaved = 1); SKIP list2"]
```

```
C1. <char>.map 24-byte directory (AUTOMAP_OpenSlotFile):
  1. Layout: {u32 version (== 12), u32 nextSlot (0..3), u32 seeds[4]}.                    [C] live version=12, seeds match & reload hit (`fn:AUTOMAP_OpenSlotFile@0x00457F40`, `run:2026-12-20-client-ui-live`)
  2. Compare g_pAutomapSeeds[0] (map_seed from S2C 0x03) against seeds[0..3].
     On hit at slot i: open <char>.ma<i>.
  3. On miss: overwrite seeds[nextSlot] ← map_seed, delete <char>.ma<nextSlot>,           [I] (fn:AUTOMAP_OpenSlotFile@0x00457F40)
     nextSlot ← (nextSlot + 1) & 3, rewrite .map, and open the recycled slot.
     On missing file, short read (< 24 B), or version != 12: reset {12, 1, [map_seed,
     0, 0, 0]}, delete all four .ma0–.ma3, and open .ma0.

C2. <char>.ma0–.ma3 layout and 32-byte chained layer block header:
  1. File begins with a 400-byte (0x190) table of 100 u32 file offsets indexed by         [C] live write/reload of list0/list1, layer_id, act_misc_seed & fSaved=1 dedup (`fn:AUTOMAP_WriteLayerBlock@0x00458200`, `fn:AUTOMAP_SaveActiveLayer@0x004584C0`, `fn:AUTOMAP_LoadLayerFile@0x00458750`, `run:2026-12-20-client-ui-live`)
     Levels.Layer (0..99); 0 = layer absent.
  2. Each layer block starts with a 32-byte header (8 × u32) followed by back-to-back
     6-byte {u16 cel, i16 x, i16 y} arrays for list0..list3:
       +0x00 next_block_offset : 0 on tail; incremental save appends at EOF and patches   [I] chained append (`0x004582B0`–`0x004582F4`)
                                 previous tail block's +0x00 to the new block's offset
       +0x04 layer_id          : Levels.Layer (0..99)
       +0x08 extra_dc6_id      : 0 (MaxiMap), 1 (Act2Map lv 40), 2 (Act4Map lv 103),      [I] (`fn:sub_004591A0_ClientTownCb@0x004591A0`)
                                 3 (ExTnMap lv 109)
       +0x0C act_misc_seed     : g_pAutomapSeeds[1] (S2C 0x03 +8); on reload, list2 is    [I] mismatch skip (`fn:AUTOMAP_LoadLayerFile@0x00458750`)
                                 deserialized IFF header[+0x0C] == g_pAutomapSeeds[1]
       +0x10..+0x1C size0..3   : byte lengths (multiples of 6) of list0 (Floors),
                                 list1 (Walls), list2 (Objects/NPCs), list3 (Town extras:
                                 Act2Map 5×4, Act4Map 2×2, ExTnMap 3×2)

C3. Incremental measure, serialize, switch and shutdown:
  1. AUTOMAP_MeasureUnsaved / AUTOMAP_SerializeUnsaved perform in-order AVL traversal     [C] (fn:AUTOMAP_MeasureUnsaved@0x00458440, fn:AUTOMAP_SerializeUnsaved@0x00458470, run:2026-12-20-tooltips-automap-emu, run:2026-12-20-client-ui-live)
     (left recursive, current node if fSaved == 0, iterative right-child tail loop),
     adding +6 bytes / writing {u16 cel, i16 x, i16 y} via global cursor 0x007A5154.
     Cells loaded from disk have fSaved = 1 so subsequent saves never duplicate them.
  2. AUTOMAP_SwitchLayer and AUTOMAP_Shutdown flush via AUTOMAP_SaveActiveLayer, free     [C] (`fn:AUTOMAP_SwitchLayer@0x00458D40`, `fn:AUTOMAP_Shutdown@0x0045A5C0`, `run:2026-12-20-client-ui-live`); [I] free helper (`fn:AUTOMAP_FreeLayerCells@0x00458680`)
     slab pools via AUTOMAP_FreeLayerCells, and (on switch) call AUTOMAP_LoadLayerFile.
```

### D. Exploration reveal, dynamic markers, zoom, scroll, fade and HUD overlay

```
D1. Exploration reveal (AUTOMAP_TickReveal & AutomapRoomTilesAdd):
  1. Renderer sets tile flag 0x20000 on drawn floor/wall tiles (0x004DDE80) and unit      [I] (0x004DDE80, fn:sub_004DC7B0_WorldUnitDraw@0x004DC7B0)
     flag 0x10000000 on drawn units (WorldUnitDraw).
  2. Every client tick (0x0044C790), AUTOMAP_TickReveal computes octagonal distance       [C] (fn:AUTOMAP_TickReveal@0x00459020, run:2026-12-20-client-ui-live)
     from the player's last reveal anchor:
       d: i32 ← (min(dx, dy) + 2 × max(dx, dy)) ÷ 2
     When d > 79 (i.e. d ≥ 80; am_reveal_manhattan fails 40 live, 42/42 matched), it
     updates the anchor and invokes sub_00458F40_AutomapRoomTilesAdd across all
     DUNGEON_GetNearRooms rooms matching the active Levels.Layer.
  3. sub_00458F40_AutomapRoomTilesAdd adds floor/wall tiles with (flags & 0x20000) &&     [I] (fn:sub_00458F40_AutomapRoomTilesAdd@0x00458F40)
     !(flags & 0x08) to list0/list1 via AutomapTileAdd, and units with (flags &
     0x10000000) && !(flags & 0x20000000) to list2 (setting 0x20000000) via
     AUTOMAP_AddUnitMarker (MonStats2+0x118 or Objects+0x1BC, special gates on stash
     0x10B and waypoint/shrine/quest objects 0x16E, 0x192).

D2. Dynamic markers, zoom, scroll, fade and HUD overlay:                                  [I] (fn:AUTOMAP_InitColors@0x0045A620, fn:AUTOMAP_DrawDynamicMarkers@0x00459BC0, fn:AUTOMAP_DrawCross@0x0045A860, fn:AUTOMAP_ToggleScale@0x0045A720, fn:AUTOMAP_DrawCells@0x00459440, fn:AUTOMAP_DrawHudOverlay@0x0045AD60)
  1. AUTOMAP_InitColors resolves palette indices 0x007A51B0..0x007A51BA: local player
     (blue), hostile player (red), player corpse (magenta), party member (green),
     mercenary/summon (teal/olive), town NPC (white), portals 0x3B/0x3C (yellow).
  2. AUTOMAP_DrawDynamicMarkers draws players/party/hostiles/mercs using AUTOMAP_DrawCross
     (12-segment X-shape at 0x006D6638 scaled ×2), party/corpse arrows and off-screen
     indicators (0x0045A7F0, 0x0045AB60), and stash 0x10B text label.
  3. AUTOMAP_ToggleScale toggles scale divisor 0x00711254 between 10 (full-screen) and
     20 (corner mini-map); arrow keys (0x004574D0..0x00457500) pan by ±16 px; 0x00457640
     recenters to (0, 0).
  4. Fade modes 0..3 (0x004576C0, 0x004576F0) control AUTOMAP_DrawCells transparency:
     center-fade dims cells inside octagonal distances < 150, < 100 and < 50 from screen
     center.
  5. AUTOMAP_DrawHudOverlay renders the top-right status lines: Game Name/Password
     (multiplayer), current Area Name, "v 1.14d", Difficulty (Nightmare/Hell),
     Ladder/Realm tag, and "EXPANSION".
```

## Outputs

- Per-layer explored AVL trees (`list0..list3`) serialized bit-for-bit into `<char>.map` (`24` B) and `<char>.ma0`–`.ma3` (`400` B offset table + `32` B headers + `6` B sorted cell records) (`[C]` `run:2026-12-20-client-ui-live`).
- Positioned automap cel blits, dynamic markers and top-right HUD text submitted to the renderer/font engine (`[I]` `0x00459440`, `0x00459BC0`, `0x0045AD60`).

## Worked example

From `run:2026-12-20-client-ui-live` (seed `8031`, `UiTestSor` Act I Town `lid = 1`, `layer = 0`, `r80p3-s2-8031-ui_tooltips_automap.log` and `r80p3-s2-8031-automap_reload.log`):

1. **Tile lookup + RNG step + projection:** At `(mx, my) = (992, 864)`, `levelType = 1`, `tileType = 0`, `style = 2`, `seq = 1`, `AutomapCellFind` matches `AutoMap.txt`, steps `*0x00744504` from `(lo=0, hi=666)` to `(lo=666, hi=0)`, and returns `cel = 2`. `MacroTileToIsoPx(992, 864) = ((992 - 864) × 80, (992 + 864) × 40) = (10 240, 74 240)`, divided by `10` → `(x = 1 024, y = 7 424)` (`orient = 0 < 16`, no `+24` shift), inserted into `list0` (`ins = 1`). The next tile `(993, 864)` steps RNG to `(lo=3 365 183 618, hi=277)` → `cel = 4`, `(x = 1 032, y = 7 428)` (`[C]` `run:2026-12-20-client-ui-live`).
2. **Reveal trigger:** Player starts at anchor `(10 320, 72 816)` and walks to `(10 400, 72 798)`: `dx = 80`, `dy = 18`, octagonal distance `d = (18 + 2 × 80) ÷ 2 = 89 > 79`, firing `AutomapRoomTilesAdd` (`[C]` `run:2026-12-20-client-ui-live`).
3. **Save and reload deduplication:** Session 1 writes `UiTestSor.map` (`version = 12`, `seeds[0] = 8031`) and `UiTestSor.ma0` (`layer 0`: `size0 = 3 474` B = `579` floor cells, `size1 = 1 008` B = `168` wall cells, `act_misc_seed = 2 290 800 222`). Reloading in session 2 hits `AMLOAD` with the same header, marks all preloaded cells `fSaved = 1`, suppresses `754` already-known cells from re-insertion/re-serialization (`ins = 0` on `(992, 864)`), and matches `2 291/2 291` persisted cells across all `4` `.ma0` files bit-for-bit (`[C]` `run:2026-12-20-client-ui-live`).

## Reimplementation notes

- `[C]` **`AutoMap.txt` lookup steps its dedicated static RNG (`*0x00744504`) even when `nCels == 1`.** `RNG_RangeB` still advances the 64-bit LCG state on a 1-cel row; skipping the draw desynchronizes every subsequent multi-cel wall/floor variant (`fn:sub_0061FFF0_AutomapCellFind@0x0061FFF0`, `fn:RNG_RangeB@0x0045C3E0`, `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`).
- `[C]` **`AutoMap.txt` `StartSequence..EndSequence` matching is inclusive on both ends, with `0xFF` wildcards.** Changing `seq <= endSeq` to `<` mismatches `871` of `11 051` live tile lookups (`fn:sub_0061FFF0_AutomapCellFind@0x0061FFF0`, `run:2026-12-20-client-ui-live`).
- `[C]` **Lower-wall orientations (`tile+0x1C >= 16`) add `+24` (`+0x18`) to automap `y` after `/ 10`.** Tile coordinates project via `MacroTileToIsoPx / 10` (C signed truncation, multiples of `8` in `x` and `4` in `y`) and then shift `y += 24` when `orient >= 16` (`fn:sub_00457CF0_AutomapTileAdd@0x00457CF0`, `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`).
- `[I]` **Static unit markers (`list2`) shift by `(+1, -3)` after `/ 10`.** `AUTOMAP_AddUnitMarker` computes `(unitIsoX ÷ 10) + 1` and `(unitIsoY ÷ 10) - 3`, which is why `list2` cells do not lie on multiples of `8` or `4` (`fn:AUTOMAP_AddUnitMarker@0x00457E80`).
- `[C]` **AVL `(y, x)` ties drop duplicates unless both cels belong to different non-`-1` cel groups.** Looking up `0x007A3150[cel]` (`49` pairs across `18` groups), ties with `ga == -1 || gb == -1 || ga == gb` are dropped, whereas two distinct wall groups at the same `(x, y)` coexist ordered by `cel_a - cel_b` (`fn:AUTOMAP_InsertCell@0x00457B00`, `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`).
- `[I]` **`.ma*` `list2` reload is gated on `header[+0x0C] == act_misc_seed`.** When a single-player game starts a new session on the same `map_seed` (new `S2C 0x03 +8` `act_misc_seed`), `AUTOMAP_LoadLayerFile` restores explored floors/walls/town extras (`list0`, `list1`, `list3`) but skips stale per-game shrines/chests/objects (`list2`) (`fn:AUTOMAP_LoadLayerFile@0x00458750`).
- `[C]` **Exploration reveal uses octagonal distance `(min(dx, dy) + 2 × max(dx, dy)) ÷ 2 > 79`, not Manhattan or Euclidean.** Using Manhattan distance mismatches `40` of `42` live reveal triggers (`fn:AUTOMAP_TickReveal@0x00459020`, `run:2026-12-20-client-ui-live`).

## Evidence

- [client/0010](../../findings/client/0010-automap.md) — static decompilation, `AutoMap.txt` compilation & RNG, AVL tree & `49`-pair cel-group table, `.map`/`.ma0`–`.ma3` headers, reveal & dynamic markers.
- `run:2026-12-20-tooltips-automap-emu` ([experiments.md](../../findings/client/experiments.md#run2026-12-20-tooltips-automap-emu)) — `84/84` automap ADR-0015 p-code emulation cases across `3` families (over all `3 286` real rows of `AutoMap.txt`), `0` mismatches, `3/3` negative controls.
- `run:2026-12-20-client-ui-live` ([experiments.md](../../findings/client/experiments.md#run2026-12-20-client-ui-live)) — live gdb capture (`11 051/11 051` `am_cell_find`, `3 026/3 026` `am_tile_proj`, `42/42` `am_reveal_dist`, `2 291/2 291` `am_ma_files` across `4` `.map`/`.ma0` saves including multi-layer switch and reload `fSaved = 1` dedup, `0` mismatches, `4/4` automap negative controls).
- Format & table docs: [automap-ma.md](../../formats/automap-ma.md), [AutoMap.md](../../tables/AutoMap.md).

## Open questions

- [L] **Unexercised live automap persistence and drawing branches.** `AUTOMAP_AddUnitMarker` (`0x00457E80`, `list2` `(isoX/10)+1, (isoY/10)-3` offset), `.map` 4-slot ring eviction, chained multi-block `next_block_offset != 0` appends, `act_misc_seed` mismatch `list2` skip, town panorama `list3` extra cells (`Act2Map`/`Act4Map`/`ExTnMap`), and live rendering of dynamic markers/fade/HUD (`0x00459440`, `0x00459BC0`, `0x0045AD60`) remain inferred from static disassembly.
