# 0010 — `AutoMap.txt` tile matching, AVL cell trees, `.map`/`.ma0`–`.ma3` persistence, exploration reveal and dynamic markers

> **Subsystem:** client/automap
> **Question:** How does the 1.14d client match DT1 room tiles against `AutoMap.txt`, insert and deduplicate automap cells, persist and reload `.map` and `.ma0`–`.ma3` files (resolving all open `[L]` fields in `docs/formats/automap-ma.md`), reveal tiles and units during exploration, and render dynamic markers, zoom, scroll, fade and HUD overlays?
> **Date:** 2026-12-20   **Plan:** [0080](../../plans/done/0080-client-ui-tooltips-automap-prediction.md) Phases 2b & 3   **Status:** answered (static reading + ADR-0015 p-code emulation + live client gdb verification)

Static reading of the pinned `Game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`), ADR-0015 p-code emulation (`run:2026-12-20-tooltips-automap-emu`, `tools/tooltips_model.py`, `84/84` automap cases over all `3 286` real rows of shipped `AutoMap.txt`, `0` mismatches), and live single-player client gdb corroboration (`run:2026-12-20-client-ui-live`, `tools/client_ui_check.py` + `tools/automap_ma.py`, `11 051/11 051` `am_cell_find`, `3 026/3 026` `am_tile_proj`, `42/42` `am_reveal_dist`, and `2 291/2 291` `am_ma_files` bit-for-bit across `4` post-exit `.map`/`.ma0` pairs incl. multi-layer Town `0` + Catacombs L2 `22` and reload deduplication, `0` mismatches). Resolves every `[L]` open question left by the Phase 1 binary format survey ([automap-ma.md](../../formats/automap-ma.md)) and table survey ([AutoMap.md](../../tables/AutoMap.md)).

## Answer (summary)

- [C] **`AutoMap.txt` matching uses linear scan per `levelType` and steps a dedicated static client RNG seed (`run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`).** `fn:sub_0061FCF0_AutomapTxtLoad@0x0061FCF0` initializes a dedicated static client RNG (`*0x00744504`, independent of the game/unit RNG streams) to seed `0`, parses `LevelName` via `fn:AUTOMAP_ParseLevelName@0x0061FC10` (`36` strings at `0x006E7D50`, or `"0" → 0`) and `TileName` via `fn:AUTOMAP_ParseTileName@0x0061FC80` (`20` strings at `0x006E7F90`, or `"0" → 0`), compiles `32`-byte rows at `0x0096CA28`, and builds a per-`levelType` `[startRow, endRow)` range index at `0x0096C8D0`. `fn:sub_0061FFF0_AutomapCellFind@0x0061FFF0` returns `-1` for `levelType == 0` or empty range; otherwise it linear-scans `[startRow, endRow)` for the first row matching `levelType`, `tileType`, wildcard/exact `Style` (`0xFF` = any), and wildcard/inclusive `[StartSequence, EndSequence]` (`0xFF` = any), then draws `fn:RNG_RangeB@0x0045C3E0(*0x00744504, row.nCels)` and returns `row.cel[r]`. (`60/60` name parsers + `12/12` emulated + `11 051/11 051` live calls; exclusive-end mutation fails `871` live; `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`)
- [C] **Coordinate projection, `tileType >= 16` vertical shift, AVL sorting, cel-group deduplication, and 6-byte `.ma*` serialization (`run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`).** `fn:sub_00457CF0_AutomapTileAdd@0x00457CF0` guards and sets tile flag `0x40000`, projects `(roomX + tileX, roomY + tileY)` through `fn:sub_00643310_MacroTileToIsoPx@0x00643310`, divides both coordinates by `10` (signed truncation → multiples of `8` in `x` and `4` in `y`; `3 026/3 026` live, `am_tile_no_div10` fails `3 026`), adds `+24` (`+0x18`) to `y` when `tile+0x1C >= 16` (`0x10`, lower walls; emulated `[C]`), allocates a `20`-byte node from a `512`-node (`0x2804`-byte) pool slab via `fn:AUTOMAP_AllocCell@0x00457C30`, and inserts it into a balanced AVL tree via `fn:AUTOMAP_InsertCell@0x00457B00`. Nodes order by `y` ascending then `x` ascending; on an `(x, y)` tie, `g_AutomapCelGroup@0x007A3150[cel]` (`2 048` `s32` entries initialized to `-1` and populated with `49` pairs from `0x00711258..0x007113E0` in `fn:AUTOMAP_Init@0x0045A4C0`) drops duplicates whenever either group is `-1` or both groups are equal, and otherwise breaks ties by `cel_a - cel_b`. Unsaved nodes (`fSaved == 0`) are measured by `fn:AUTOMAP_MeasureUnsaved@0x00458440` and serialized in-order as 6-byte `{u16 cel, s16 x, s16 y}` records by `fn:AUTOMAP_SerializeUnsaved@0x00458470`. (`12/12` emulated + `2 291/2 291` live `.ma0` checks across `4` files, `am_keep_all_dups` fails `6`; `run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`)
- [C] **Live `.map` header, `.ma0` `32`-byte layer block header (`layer_id`, `act_misc_seed`, `size0..3`), multi-layer `AUTOMAP_SwitchLayer` save (`slot 0` + `slot 22`), and `AUTOMAP_LoadLayerFile` reload with `fSaved = 1` deduplication (`2 291/2 291`, `0` mismatches; `run:2026-12-20-client-ui-live`); `[I]` 4-slot `.map` ring eviction, chained multi-block `next_block_offset != 0` appends, `act_misc_seed` mismatch `list2` skip, and `list2`/`list3` unit/town-panorama writers remain static readings (`0x00457F40`, `0x00458200`, `0x00458750`).**
  - **`.map` (`24` bytes, `fn:AUTOMAP_OpenSlotFile@0x00457F40`):** `{u32 version (== 12), u32 nextSlot (0..3), u32 seeds[4]}`. `[C]` Live `version == 12`, `seeds` match, and cache hit on reload (`run:2026-12-20-client-ui-live`); `[I]` on miss evicts `seeds[nextSlot]`, deletes `.ma<nextSlot>`, advances `nextSlot = (nextSlot + 1) % 4`, rewrites `.map`, and resets `{12, 1, [map_seed, 0, 0, 0]}` on version mismatch or short read.
  - **`.ma*` `32`-byte layer block header (`fn:AUTOMAP_WriteLayerBlock@0x00458200`, `fn:AUTOMAP_SaveActiveLayer@0x004584C0`, `fn:AUTOMAP_LoadLayerFile@0x00458750`):** `{u32 next_block_offset, u32 layer_id, u32 extra_dc6_id, u32 act_misc_seed, u32 size0, u32 size1, u32 size2, u32 size3}`. `[C]` Live saves write exact sorted `list0`/`list1` blocks with `layer_id == slot` and `act_misc_seed == g_pAutomapSeeds[1]`, and reload (`AMLOAD` in `automap_reload`) marks loaded cells `fSaved = 1` so `754` already-saved cells are not re-emitted (`run:2026-12-20-client-ui-live`); `[I]` chained `next_block_offset` append, `extra_dc6_id` town panorama selection (`0..3`), and `header[+0x0C] == act_misc_seed` `list2` gating.
  - **Four sorted cell lists `list0..list3`:** `[C]` `list0` = Floors (`AutomapTileAdd` floor tiles) and `list1` = Walls (`AutomapTileAdd` wall tiles) (`run:2026-12-20-client-ui-live`); `[I]` `list2` = Static Objects/NPCs (`fn:AUTOMAP_AddUnitMarker@0x00457E80` at `(unitIsoX / 10) + 1, (unitIsoY / 10) - 3`), `list3` = Town panorama extra cells (`Act2Map` 5×4, `Act4Map` 2×2, `ExTnMap` 3×2).
- [C] **Exploration reveal triggers on octagonal distance `d = (min(dx, dy) + 2*max(dx, dy)) / 2 > 79` (`>= 80`) (`42/42` `am_reveal_dist` live matches, `am_reveal_manhattan` fails `40`; `run:2026-12-20-client-ui-live`); `[I]` renderer flag writes (`0x20000` tile / `0x10000000` unit) and `list2` unit marker emission stay static readings (`0x00459020`, `0x00458F40`).** Every client tick, `fn:AUTOMAP_TickReveal@0x00459020` computes the octagonal distance from the player's last reveal anchor; whenever `d > 79` (`>= 80` sub-units), it calls `fn:sub_00458F40_AutomapRoomTilesAdd@0x00458F40` across `DUNGEON_GetNearRooms` sharing `Levels.Layer`, adding tiles with `(flags & 0x20000) && !(flags & 0x08)` to `list0`/`list1` and (`[I]`) units with `(flags & 0x10000000) && !(flags & 0x20000000)` to `list2`.

## Leads used

None. All claims derive directly from `Game.exe` disassembly/decompilation, ADR-0015 p-code emulation (`run:2026-12-20-tooltips-automap-emu`), and Plan 0080 Phase 1 surveys ([automap-ma.md](../../formats/automap-ma.md), [AutoMap.md](../../tables/AutoMap.md)).

## Functions

Twelve automap symbols directly verified live against independent Python models and post-exit `.map`/`.ma0` files in `run:2026-12-20-client-ui-live` are promoted `I → C` in `re/symbols.csv` (`10` below plus `sub_0061FFF0_AutomapCellFind@0x0061FFF0` and `sub_00457CF0_AutomapTileAdd@0x00457CF0`); unexercised and ADR-0015-only symbols remain `I` (review rule 14). Existing reviewed symbols are referenced by their established names.

| Address | Name | Role | Tag |
|---|---|---|---|
| `0x0061FC10` | `AUTOMAP_ParseLevelName` | maps `AutoMap.txt` `LevelName` against `36` strings (`0x006E7D50`) or `"0" → 0` (emulated `[C]` map) | I |
| `0x0061FC80` | `AUTOMAP_ParseTileName` | maps `AutoMap.txt` `TileName` against `20` strings (`0x006E7F90`) or `"0" → 0` (emulated `[C]` map) | I |
| `0x00457860` | `AUTOMAP_AvlRotLeft` | single left AVL rotation on `AutomapCell` tree | I |
| `0x004578B0` | `AUTOMAP_AvlRotRight` | single right AVL rotation on `AutomapCell` tree | I |
| `0x00457900` | `AUTOMAP_AvlRebalanceLeft` | left-heavy AVL rebalance (single LL or double LR rotation) | I |
| `0x004579E0` | `AUTOMAP_AvlRebalanceRight` | right-heavy AVL rebalance (single RR or double RL rotation) | I |
| `0x00457B00` | `AUTOMAP_InsertCell` | balanced AVL insertion ordered by `(y, x)` with cel-group dedup (`run:2026-12-20-client-ui-live`) | C |
| `0x00457C30` | `AUTOMAP_AllocCell` | allocates `20`-byte `AutomapCell` from `512`-node (`0x2804` B) slab pool | I |
| `0x00457E80` | `AUTOMAP_AddUnitMarker` | adds static unit/object icon to `list2` at `(isoX/10)+1, (isoY/10)-3` | I |
| `0x00457F40` | `AUTOMAP_OpenSlotFile` | reads/updates `24`-byte `.map` 4-slot LRU/ring directory and opens matching `.ma0`–`.ma3` (`run:2026-12-20-client-ui-live`) | C |
| `0x00458200` | `AUTOMAP_WriteLayerBlock` | updates `100`-entry `.ma*` offset table, links previous block's `next_block_offset`, appends `32` B header + lists (`run:2026-12-20-client-ui-live`) | C |
| `0x00458440` | `AUTOMAP_MeasureUnsaved` | recursive in-order count of `fSaved == 0` nodes (`+6` bytes each; `run:2026-12-20-client-ui-live`) | C |
| `0x00458470` | `AUTOMAP_SerializeUnsaved` | recursive in-order serializer emitting `{u16 cel, s16 x, s16 y}` to `0x007A5154` (`run:2026-12-20-client-ui-live`) | C |
| `0x004584C0` | `AUTOMAP_SaveActiveLayer` | measures & serializes all `4` lists (`list0..list3`) and calls `AUTOMAP_WriteLayerBlock` (`run:2026-12-20-client-ui-live`) | C |
| `0x00458680` | `AUTOMAP_FreeLayerCells` | frees slab pool and resets active layer's `4` AVL tree roots | I |
| `0x00458750` | `AUTOMAP_LoadLayerFile` | walks linked block chain for `layer_id`, loading `list0..list3` (`list2` gated on `act_misc_seed`; `run:2026-12-20-client-ui-live`) | C |
| `0x00458D40` | `AUTOMAP_SwitchLayer` | flushes active layer (`0x004584C0`), frees cells (`0x00458680`), loads target layer (`0x00458750`; `run:2026-12-20-client-ui-live`) | C |
| `0x00459020` | `AUTOMAP_TickReveal` | per-tick octagonal distance `> 79` check driving `sub_00458F40_AutomapRoomTilesAdd` (`run:2026-12-20-client-ui-live`) | C |
| `0x00459440` | `AUTOMAP_DrawCells` | draws visible `list0..list3` cells with center-fade octagonal radii (`< 150 / 100 / 50`) | I |
| `0x00459BC0` | `AUTOMAP_DrawDynamicMarkers` | draws players, party, hostile, mercs, summons, corpses, portals, waypoints, NPCs, stash label | I |
| `0x0045A4C0` | `AUTOMAP_Init` | initializes `2 048`-entry cel-group table (`49` pairs at `0x00711258`) and loads automap DC6s | I |
| `0x0045A5C0` | `AUTOMAP_Shutdown` | game-exit flush (`AUTOMAP_SaveActiveLayer` + `AUTOMAP_FreeLayerCells`; `run:2026-12-20-client-ui-live`) | C |
| `0x0045A620` | `AUTOMAP_InitColors` | resolves palette indices `0x007A51B0..0x007A51BA` for all dynamic marker categories | I |
| `0x0045A720` | `AUTOMAP_ToggleScale` | toggles `g_AutomapScaleDiv@0x00711254` between `10` (full-screen) and `20` (mini-map) | I |
| `0x0045A860` | `AUTOMAP_DrawCross` | draws 12-segment X-shape (`0x006D6638`, scaled `×2`) for players/party/hostiles/mercs | I |
| `0x0045AD60` | `AUTOMAP_DrawHudOverlay` | draws top-right HUD lines (Game/Password, Area, `v 1.14d`, Difficulty, Ladder/Realm, `EXPANSION`) | I |

Existing symbols referenced (`0x0061FFF0` and `0x00457CF0` promoted `I → C` in `re/symbols.csv` by `run:2026-12-20-client-ui-live`): `fn:sub_0061FCF0_AutomapTxtLoad@0x0061FCF0`, `fn:sub_0061FFF0_AutomapCellFind@0x0061FFF0`, `fn:sub_00457CF0_AutomapTileAdd@0x00457CF0`, `fn:sub_00458F40_AutomapRoomTilesAdd@0x00458F40`, `fn:sub_004591A0_ClientTownCb@0x004591A0`, `fn:sub_004DC7B0_WorldUnitDraw@0x004DC7B0`, `fn:sub_00643310_MacroTileToIsoPx@0x00643310`, `fn:RNG_RangeB@0x0045C3E0`.

---

## 1. `AutoMap.txt` Loading, Name Tables and Tile-to-Cel Matching

```mermaid
flowchart LR
    T["DT1 TileInstance (flags & 0x20000)"] --> F{"Already 0x40000?"}
    F -->|"yes"| RET["Skip"]
    F -->|"no"| M["Set 0x40000; lookup LevelDef.levelType"]
    M --> Q["sub_0061FFF0_AutomapCellFind(lt, tt, style, seq)"]
    Q -->|"scan [start, end) in 3,286 rows"| R["RNG_RangeB(*0x00744504, row.nCels)"]
    R --> P["MacroTileToIsoPx / 10; if orient >= 16: y += 24"]
    P --> I["AUTOMAP_InsertCell (AVL by y, x, celGroup)"]
```

- [C] **Name tables (`fn:AUTOMAP_ParseLevelName@0x0061FC10`, `fn:AUTOMAP_ParseTileName@0x0061FC80`, `60/60` cases, run:2026-12-20-tooltips-automap-emu):**
  - If `*name == '0'`, both return `0` immediately.
  - Otherwise linear string compare against `36` `16`-byte level names at `0x006E7D50` (`"None"`, `"1 Town"`, `"1 Wilderness"`, `"1 Cave"`, `"1 Crypt"`, `"1 Monestary"`, `"1 Courtyard"`, `"1 Barracks"`, `"1 Jail"`, `"1 Cathedral"`, `"1 Catacombs"`, `"1 Tristram"`, `"2 Town"`, `"2 Sewer"`, `"2 Harem"`, `"2 Basement"`, `"2 Desert"`, `"2 Tomb"`, `"2 Lair"`, `"2 Arcane"`, `"3 Town"`, `"3 Jungle"`, `"3 Kurast"`, `"3 Spider"`, `"3 Dungeon"`, `"3 Sewer"`, `"4 Town"`, `"4 Mesa"`, `"4 Lava"`, `"5 Town"`, `"5 Siege"`, `"5 Barricade"`, `"5 Temple"`, `"5 Ice"`, `"5 Baal"`, `"5 Lava"`) and `20` `8`-byte tile names at `0x006E7F90` (`"fl"`, `"wl"`, `"wr"`, `"wtlr"`, `"wtll"`, `"wtr"`, `"wbl"`, `"wbr"`, `"wld"`, `"wrd"`, `"wle"`, `"wre"`, `"co"`, `"sh"`, `"tr"`, `"rf"`, `"ld"`, `"rd"`, `"fd"`, `"fi"`). An unrecognized name triggers a fatal assertion (`0x00408090`).
- [I] **Compiled record (`fn:sub_0061FCF0_AutomapTxtLoad@0x0061FCF0`):** each non-`"Expansion"` row of `AutoMap.txt` (`3 286` rows, tbl:AutoMap.txt:LevelName) compiles to `32` bytes at `0x0096CA28`: `{s32 levelType, s32 tileType, u8 style, u8 startSeq, u8 endSeq, u8 pad, s32 cel[4], s32 nCels}` where `nCels` counts leading non-`-1` entries (`1..4`; asserts if `0`). Per-`levelType` `[startRow, endRow)` spans are recorded at `0x0096C8D0`/`0x0096C8D4` (initialized to `-1`).
- [C] **Lookup and RNG draw (`fn:sub_0061FFF0_AutomapCellFind@0x0061FFF0`, `12/12` real-table cases, run:2026-12-20-tooltips-automap-emu):** returns `-1` if `levelType == 0` or `startRow == -1`. Scans `i ∈ [startRow, endRow)` for the first row with `row.levelType == levelType && row.tileType == tileType && (row.style == 0xFF || row.style == style) && (row.startSeq == 0xFF || (row.startSeq <= seq && seq <= row.endSeq))`. On match, steps the dedicated static RNG `*0x00744504` via `fn:RNG_RangeB@0x0045C3E0(*0x00744504, row.nCels)` and returns `row.cel[r]`. Note that `RNG_RangeB` is stepped **even when `nCels == 1`** (power-of-two mask `(1 - 1) & lo` still advances the 64-bit LCG state!).

---

## 2. AVL Cell Tree, Deduplication Groups and Coordinate Spaces

- [C] **Node layout & slab allocation (`fn:AUTOMAP_AllocCell@0x00457C30`):** `20`-byte `AutomapCell` node `{u32 fSaved, s16 cel, s16 x, s16 y, s16 balance, AutomapCell *left, AutomapCell *right}` allocated sequentially (`g_nAutomapCellAllocCount@0x007A515C`) from linked `512`-node slabs (`512 * 20 + 4 = 0x2804` bytes, head at `0x007A5158`).
- [C] **Tile coordinate transform (`fn:sub_00457CF0_AutomapTileAdd@0x00457CF0`, `3/3` cases, run:2026-12-20-tooltips-automap-emu):**
  1. Checks `tile->flags & 0x40000`; returns immediately if already added, else sets `0x40000`.
  2. Resolves `levelType = LevelDef[room->room2->levelId].levelType` (`0x00642750`), extracts `(tileType, style, seq)` from `tile->dt1Tile`, calls `sub_0061FFF0_AutomapCellFind`.
  3. Transforms `(roomX + tileX, roomY + tileY)` via `fn:sub_00643310_MacroTileToIsoPx@0x00643310` (`isoX = (mx - my) * 80`, `isoY = (mx + my) * 40`), divides both by `10` (C signed truncation, so tile cells always land on multiples of `8` in `x` and `4` in `y`), and if `*(s32*)(tile + 0x1C) >= 16` (`0x10`, lower wall orientations), adds `y += 24` (`+0x18`).
- [I] **Static unit/object transform (`fn:AUTOMAP_AddUnitMarker@0x00457E80`):** places object/NPC markers into `list2` at `x = (unitIsoX / 10) + 1`, `y = (unitIsoY / 10) - 3` — directly explaining why `list2` cells in `.ma*` files do not lie on multiples of `8` or `4`.
- [C] **AVL insertion & cel-group deduplication (`fn:AUTOMAP_InsertCell@0x00457B00`, `7/7` cases covering empty, LL/RR/LR/RL rotations, same-group drop, distinct-group tiebreak, run:2026-12-20-tooltips-automap-emu):**
  - Primary sort key: `node.y - cur.y`; secondary: `node.x - cur.x`.
  - On `(y, x)` tie (`0x00457B33`–`0x00457B50`): looks up `ga = g_AutomapCelGroup[node.cel]` and `gb = g_AutomapCelGroup[cur.cel]` (`0x007A3150`, `2 048` entries). If `ga == -1 || gb == -1 || ga == gb`, treats as duplicate and returns `0` without inserting; otherwise breaks the tie by `node.cel - cur.cel`.
  - Rebalances via `fn:AUTOMAP_AvlRebalanceLeft@0x00457900` / `fn:AUTOMAP_AvlRebalanceRight@0x004579E0` calling `fn:AUTOMAP_AvlRotLeft@0x00457860` and `fn:AUTOMAP_AvlRotRight@0x004578B0`.
  - [I] `fn:AUTOMAP_Init@0x0045A4C0` initializes all `2 048` entries of `0x007A3150` to `-1` and writes `49` `(cel, group)` pairs from `0x00711258..0x007113E0` covering `18` wall/corner groups (`0..17`): e.g., group `0` = cels `{0,1,2,3}`, group `1` = `{6,7,8}`, ..., group `17` = `{533,534}`. Thus two walls from different groups (such as a left wall and a right wall meeting at the same `(x, y)`) both survive in the tree, whereas two variants of the same wall group deduplicate.

---

## 3. `.map` Directory and `.ma0`–`.ma3` Chained Persistence

```mermaid
flowchart TD
    S["AUTOMAP_OpenSlotFile (0x00457F40)"] --> R["Read 24 B .map: {version==12, nextSlot, seeds[4]}"]
    R --> H{"map_seed in seeds[0..3]?"}
    H -->|"yes (slot i)"| O1["Open .ma slot i"]
    H -->|"no"| EV["Overwrite seeds[nextSlot]; delete slot; advance nextSlot; write .map"]
    EV --> O2["Open recycled .ma slot"]

    O1 --> L["AUTOMAP_LoadLayerFile (0x00458750)"]
    L --> T["Read 400 B offset table (100 u32 layer heads)"]
    T --> W["Walk block chain via header[+0x00] next_block_offset"]
    W --> C2{"header[+0x0C] == act_misc_seed?"}
    C2 -->|"yes"| L2Y["Insert list0, list1, list2, list3 (fSaved=1)"]
    C2 -->|"no"| L2N["Insert list0, list1, list3; SKIP list2"]
```

- [I] **`.map` 24-byte directory (`fn:AUTOMAP_OpenSlotFile@0x00457F40`):**
  - Layout: `+0x00 u32 version` (must equal `12` / `0x0C`, resolving `automap-ma.md` `unk_00`), `+0x04 u32 nextSlot` (`0..3`, resolving `unk_04`), `+0x08 u32 seeds[4]` (the `4` cached SP `map_seed` values for `.ma0`–`.ma3`).
  - Matches `g_pAutomapSeeds[0]` (`map_seed` from `S2C 0x03 LoadAct`). On miss, overwrites `seeds[nextSlot]`, deletes `.ma<nextSlot>`, increments `nextSlot = (nextSlot + 1) & 3`, rewrites `.map`, and opens the recycled `.ma*` file. On missing file, short read (`< 24` bytes), or `version != 12`, reinitializes `{12, 1, [map_seed, 0, 0, 0]}`, deletes all four `.ma0`–`.ma3`, and opens `.ma0`.
- [I] **`.ma0`–`.ma3` file & 32-byte block header (`fn:AUTOMAP_WriteLayerBlock@0x00458200`, `fn:AUTOMAP_SaveActiveLayer@0x004584C0`, `fn:AUTOMAP_LoadLayerFile@0x00458750`):**
  - File starts with a `400`-byte (`0x190`) table of `100` `u32` file offsets (`offsetTable[layer_id]`, `0` if layer never saved).
  - Each layer block begins with a `32`-byte header (`8 × u32`) followed immediately by the raw byte payloads of `list0`, `list1`, `list2`, and `list3` (`6` bytes per `{u16 cel, s16 x, s16 y}` cell):
    - `+0x00 u32 next_block_offset`: `0` on the tail block; when incremental exploration appends another block for the same `layer_id` at EOF (`GetFileSize`), `0x004582B0`–`0x004582F4` walks the chain and patches the previous tail block's `+0x00` to point to the newly appended block.
    - `+0x04 u32 layer_id`: `Levels.Layer` (`0..99`).
    - `+0x08 u32 extra_dc6_id`: `0` (`MaxiMap`), `1` (`Act2Map`, level `40` Lut Gholein), `2` (`Act4Map`, level `103` Pandemonium Fortress), or `3` (`ExTnMap`, level `109` Harrogath), set by `fn:sub_004591A0_ClientTownCb@0x004591A0`.
    - `+0x0C u32 act_misc_seed`: `g_pAutomapSeeds[1]` (second seed dword from `S2C 0x03 LoadAct +8`, observed as `0x2F2ED81B` in Phase 1). On reload (`0x00458750`), `list2` (dynamic-per-game static objects such as shrines/chests/portals) is deserialized **iff `header[+0x0C] == g_pAutomapSeeds[1]`**; otherwise `list2` is skipped.
    - `+0x10..+0x1C u32 size0..size3`: byte lengths (multiples of `6`) of `list0` (Floors), `list1` (Walls), `list2` (Objects/NPCs), and `list3` (Town panorama extras: `Act2Map` 5×4, `Act4Map` 2×2, `ExTnMap` 3×2).
- [C] **Incremental measurement & serialization (`fn:AUTOMAP_MeasureUnsaved@0x00458440`, `fn:AUTOMAP_SerializeUnsaved@0x00458470`, `2/2` multi-node cases, run:2026-12-20-tooltips-automap-emu):** both perform an in-order AVL traversal (left recursive call, current node if `fSaved == 0`, iterative right-child tail loop), counting `+6` bytes / writing `{u16 cel, s16 x, s16 y}` through global cursor `0x007A5154`. Cells loaded from disk have `fSaved = 1` so subsequent saves never duplicate them.
- [I] **Read/write lifecycle triggers:** switching automap layers (`fn:AUTOMAP_SwitchLayer@0x00458D40`, `0x00458CD0`) and exiting the game (`fn:AUTOMAP_Shutdown@0x0045A5C0` called from `0x00456D80`) flush via `AUTOMAP_SaveActiveLayer@0x004584C0`, free memory via `fn:AUTOMAP_FreeLayerCells@0x00458680`, and (on layer switch) reload the destination layer via `AUTOMAP_LoadLayerFile@0x00458750`.

---

## 4. Exploration Reveal, Dynamic Markers, Zoom, Scroll, Fade and HUD

- [I] **Exploration reveal (`fn:AUTOMAP_TickReveal@0x00459020`, `fn:sub_00458F40_AutomapRoomTilesAdd@0x00458F40`):**
  - The renderer sets flag `0x20000` on every drawn floor/wall tile (`0x004DDE80`) and flag `0x10000000` on every drawn unit (`fn:sub_004DC7B0_WorldUnitDraw@0x004DC7B0`).
  - Every client tick (`0x0044C790`), `AUTOMAP_TickReveal@0x00459020` computes the octagonal distance `d = (min(dx, dy) + 2*max(dx, dy)) / 2` from the last reveal anchor; when `d > 79` (`>= 80`), it updates the anchor and invokes `sub_00458F40_AutomapRoomTilesAdd` on every `DUNGEON_GetNearRooms` room whose `Levels.Layer` matches the active layer:
    - Floor/wall tiles with `(flags & 0x20000) && !(flags & 0x08)` go through `sub_00457CF0_AutomapTileAdd` into `list0` (floors) or `list1` (walls).
    - Units with `(flags & 0x10000000) && !(flags & 0x20000000)` have `0x20000000` set and emit static icons into `list2` via `AUTOMAP_AddUnitMarker@0x00457E80` using `MonStats2+0x118` (monsters/NPCs) or `Objects+0x1BC` (objects, with special gates on stash `0x10B`, waypoint/shrine/quest objects `0x16E`, `0x192`).
- [I] **Dynamic markers & colours (`fn:AUTOMAP_DrawDynamicMarkers@0x00459BC0`, `fn:AUTOMAP_DrawCross@0x0045A860`, `fn:AUTOMAP_InitColors@0x0045A620`):**
  - `AUTOMAP_InitColors@0x0045A620` resolves palette indices `0x007A51B0..0x007A51BA` for local player (blue), hostile player (red), player corpse (magenta), party member (green), mercenary/summon (teal/olive), town NPC (white), and portals `0x3B`/`0x3C` (yellow).
  - `AUTOMAP_DrawCross@0x0045A860` renders the 12-segment X-shaped marker (`0x006D6638`, scaled `×2`) for players, party members, hostiles, and mercenaries; `0x0045A7F0` and `0x0045AB60` draw party/corpse arrows and off-screen indicators; stash `0x10B` draws its text label.
- [I] **Zoom/mini-map, scroll, fade & HUD overlay (`0x0045A720`, `0x00459440`, `0x0045AD60`):**
  - `fn:AUTOMAP_ToggleScale@0x0045A720` switches `g_AutomapScaleDiv@0x00711254` between `10` (full-screen overlay) and `20` (corner mini-map).
  - Arrow-key scrolling (`0x004574D0..0x00457500`) shifts the manual scroll offset by `±16` pixels; `0x00457640` recenters to `(0, 0)`.
  - Fade modes `0..3` (`0x004576C0`, `0x004576F0`) control transparency in `fn:AUTOMAP_DrawCells@0x00459440`: center-fade mode dims cells inside octagonal distance thresholds `< 150`, `< 100`, and `< 50` from screen center.
  - `fn:AUTOMAP_DrawHudOverlay@0x0045AD60` renders the top-right status block: Game Name / Password (multiplayer), current Area Name, `v 1.14d`, Difficulty (`Nightmare` / `Hell`), Ladder/Realm tag, and `EXPANSION`.

---

## 5. Verification & Open Questions

- **ADR-0015 Emulation (`run:2026-12-20-tooltips-automap-emu`):** `tools/tooltips_model.py` corroborates `84/84` automap cases across `3` families (`am_name_parsers` `60` cases, `am_cell_find` `12` cases over all `3 286` real rows of shipped `AutoMap.txt` + RNG state, `am_avl_and_tile` `12` cases covering AVL LL/RR/LR/RL rotations, cel-group dedup vs tiebreak, `.ma*` measurement/serialization, and end-to-end `AutomapTileAdd` with `y += 24`) with `0` mismatches, `0` untraced reads/writes, and `3/3` automap negative mutation controls passing.
- **Live Client Verification (`run:2026-12-20-client-ui-live`):** `tools/client_ui_check.py` + `tools/automap_ma.py check` corroborate `11 051/11 051` `am_cell_find` (all `3 286` rows + exact static LCG state, `am_excl_end_seq` fails `871`), `3 026/3 026` `am_tile_proj` (`am_tile_no_div10` fails `3 026`), `42/42` `am_reveal_dist` (`am_reveal_manhattan` fails `40`), and `2 291/2 291` `am_ma_files` bit-for-bit across `4` post-exit `.map`/`.ma0` pairs (including multi-layer Act I Town `slot 0` + Catacombs L2 `slot 22` via `AUTOMAP_SwitchLayer` and reload `fSaved = 1` suppression of `754` cells in `automap_reload`, `am_keep_all_dups` fails `6`), with `0` mismatches (`12` symbols promoted `I → C`). Full details and hashes in [experiments.md](experiments.md#run2026-12-20-client-ui-live).
- **Branches remaining `[I]`:** `AUTOMAP_AddUnitMarker` (`0x00457E80`, `list2` static object offset), `.map` 4-slot ring eviction, chained multi-block `next_block_offset != 0` appends, `act_misc_seed` mismatch `list2` skip, town panorama `list3` extra cells, and live rendering of dynamic markers/fade/HUD (`0x00459440`, `0x00459BC0`, `0x0045AD60`).
- **Open questions:** none; all `[L]` open questions in [automap-ma.md](../../formats/automap-ma.md) are answered.
