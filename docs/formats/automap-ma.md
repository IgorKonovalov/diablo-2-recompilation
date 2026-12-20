# Saved automap files (`.map` and `.ma0`–`.ma3`)

Owned by `archivist`. Covers the single-player automap persistence files written by the client alongside
`<char>.d2s` ([d2s.md](d2s.md)): the 24-byte `<char>.map` seed index and the per-slot explored-map
files `<char>.ma0` through `<char>.ma3`.

**Sources:** no external lead; byte layouts were derived directly from the harness save files under
`workspace/`. Runtime read/write triggers, `.map` slot eviction, block chaining, cell-list roles,
and coordinate transforms are documented in
[client/0010 §§ 2–3](../findings/client/0010-automap.md#2-avl-cell-tree-deduplication-groups-and-coordinate-spaces)
and [client/automap §§ B–C](../specs/client/automap.md#b-coordinate-projection-avl-cell-tree-and-cel-group-deduplication).
Nothing is registered in [sources.md](../sources.md). Field names follow the recovered client code.

**Scope of the tags.** `[C]` rows describe the **bytes** across the 3 observed `.map` files and 6
observed `.ma0`–`.ma3` files (`tools/automap_ma.py survey`, `0` leftover bytes, `0` errors) plus
runtime persistence, tile projection, and AVL serialization corroborated by ADR-0015 emulation
(`run:2026-12-20-tooltips-automap-emu`) and live gdb/save checks (`run:2026-12-20-client-ui-live`).
Unexercised live branches (`4`-slot `.map` ring eviction, chained `next_block_offset != 0` appends,
`act_misc_seed` mismatch `list2` skip, `list2` unit/object `(+1, -3)` offset, and town panorama
`list3`) remain `[I]`. Because saved files live in mutable harness save directories rather than
`workspace/merged/`, `automap_ma` is not registered as a fixed `workspace/merged/` gate survey;
synthetic format tests live in `tools/test_automap_ma.py`.

Parser: `tools/automap_ma.py` (`inspect`, `survey`; unit tests in `tools/test_automap_ma.py`). Survey
line over the 3 observed save sets (`workspace/samples/d2s-owner/played/`, `workspace/wineprefix/`,
`workspace/wineprefix2/`):
`SURVEY automap_ma map_files=3 ma_files=6 empty_ma=3 layers=6 cells=3869 list0_cells=1828 list1_cells=2032 list2_cells=9 list3_cells=0 unsorted_lists=0 bad_signatures=0 bad_layer_ids=0 overlaps=0 leftover_bytes=0 errors=0`
(exit 0).

## Observed files

- `[C]` **3 `.map` files** (each `24 B`, `0` leftover bytes):
  - `played/smpsor.map` and `wineprefix2/.../smpsor.map`: `version = 12`, `nextSlot = 1`,
    `seeds = [0x00000001, 0, 0, 0]` (`smpsor.d2s` has `map_seed = 1` at `+0xAB`).
  - `wineprefix/.../seedtest.map`: `version = 12`, `nextSlot = 3`,
    `seeds = [0x00000001, 0x00003039, 0x00000309, 0x30805685]` (four seeds across `.ma0`–`.ma3`).
- `[C]` **6 `.ma0`–`.ma3` files** (`0` leftover bytes, `0` overlaps):
  - `played/smpsor.ma0` (`12 990 B`): 4 populated layers — slots `0`, `22`, `23`, `24` (in
    [Levels.txt](../tables/Levels.md), `Layer 0` is Act 1 outdoor, `22` Catacombs 2, `23` Catacombs 3,
    `24` Catacombs 4; `Levels.txt` has exactly `100` distinct `Layer` values `0..99`).
  - `wineprefix/.../seedtest.ma0` (`6 600 B`): 1 populated layer — slot `0` (`682 + 339 + 7 + 0 = 1 028` cells).
  - `wineprefix2/.../smpsor.ma0` (`5 016 B`): 1 populated layer — slot `0` (`581 + 183 + 0 + 0 = 764` cells).
  - `wineprefix/.../seedtest.ma1`, `.ma2`, `.ma3`: `0 B` each (empty files).

## `<char>.map` (24 bytes)

Little-endian. Offsets from the start of the file.

```mermaid
flowchart LR
  H["header (8 B): version u32 (== 12) + nextSlot u32 (0..3)"] --> S["seeds (16 B): u32[4] for .ma0 .. .ma3"]
```

| offset | size | type | name | observed / semantics | tag |
|---|---|---|---|---|---|
| `0x00` | 4 | u32 | `version` | `12` (`0x0000000C`) in all 3 `.map` files (`tools/automap_ma.py survey`); `fn:AUTOMAP_OpenSlotFile@0x00457F40` requires `version == 12` (`run:2026-12-20-client-ui-live`) | `[C]` |
| `0x04` | 4 | u32 | `nextSlot` | `0..3` ring cursor (`1` in `smpsor.map`, `3` in `seedtest.map`); next `.ma0`–`.ma3` slot to recycle on `map_seed` miss (`(nextSlot + 1) & 3`; reset to `1` on new `.map`) (`fn:AUTOMAP_OpenSlotFile@0x00457F40`) | `[C]` bytes, `[I]` eviction/reset |
| `0x08` | 16 | u32[4] | `seeds` | four `u32` single-player `map_seed` values (`g_pAutomapSeeds[0]` from `S2C 0x03 LoadAct`), pairing slots `0..3` with `<char>.ma0`–`<char>.ma3` (`fn:AUTOMAP_OpenSlotFile@0x00457F40`, `run:2026-12-20-client-ui-live`) | `[C]` hit/match, `[I]` eviction overwrite |

- `[C]` On open, `fn:AUTOMAP_OpenSlotFile@0x00457F40` reads `.map` and scans `seeds[0..3]` for `map_seed` (`g_pAutomapSeeds[0]`), opening `<char>.ma<i>` on hit (`run:2026-12-20-client-ui-live`).
- `[I]` **4-slot ring eviction:** on `map_seed` miss, `AUTOMAP_OpenSlotFile` overwrites `seeds[nextSlot] ← map_seed`, deletes `<char>.ma<nextSlot>`, sets `nextSlot ← (nextSlot + 1) & 3`, rewrites `.map`, and opens the recycled slot; on missing file, `< 24` B read, or `version != 12`, it resets `{12, 1, [map_seed, 0, 0, 0]}`, deletes `.ma0`–`.ma3`, and opens `.ma0` (`fn:AUTOMAP_OpenSlotFile@0x00457F40`).

## `<char>.ma0`–`.ma3`

Little-endian. A `.ma<n>` file may be `0 B` (empty, no explored layers saved). Otherwise it begins with
a 400-byte offset table followed by back-to-back variable-length layer blocks.

```mermaid
flowchart LR
  T["layer_offsets (400 B): u32[100]"] --> B0["layer block: 32 B header + 4 cell lists"] --> Bn["... next populated layer block"]
```

### Layer offset table (400 bytes, `0x000..0x18F`)

| offset | size | type | name | observed / semantics | tag |
|---|---|---|---|---|---|
| `0x000` | 400 | u32[100] | `layer_offsets` | 100 `u32` file offsets indexed by `Levels.txt` `Layer` (`0..99`); `0` = layer absent; first non-zero offset is `0x00000190` (`400`) in all 3 non-empty surveyed files (`fn:AUTOMAP_WriteLayerBlock@0x00458200`, `fn:AUTOMAP_LoadLayerFile@0x00458750`, `tbl:Levels.txt:Layer`, `run:2026-12-20-client-ui-live`) | `[C]` |

### Layer block header (32 bytes, at each non-zero `layer_offsets[slot]` and along `next_block_offset`)

| offset | size | type | name | observed / semantics | tag |
|---|---|---|---|---|---|
| `+0x00` | 4 | u32 | `next_block_offset` | `0` on tail block (`0x00000000` in all 6 single-block files); incremental saves append at EOF (`GetFileSize`) and patch the previous tail block's `+0x00` to the new offset (`fn:AUTOMAP_WriteLayerBlock@0x00458200` at `0x004582B0`–`0x004582F4`, `fn:AUTOMAP_LoadLayerFile@0x00458750`) | `[C]` tail `0` (`run:2026-12-20-client-ui-live`), `[I]` chained `!= 0` append/walk |
| `+0x04` | 4 | u32 | `layer_id` | `Levels.Layer` (`0..99`); equals the offset-table slot index (`bad_layer_ids=0`; `fn:AUTOMAP_WriteLayerBlock@0x00458200`, `run:2026-12-20-client-ui-live`) | `[C]` |
| `+0x08` | 4 | u32 | `extra_dc6_id` | town panorama DC6 selector set by `fn:sub_004591A0_ClientTownCb@0x004591A0`: `0` (`MaxiMap`), `1` (`Act2Map`, lv 40), `2` (`Act4Map`, lv 103), `3` (`ExTnMap`, lv 109) (`0` in all 6 surveyed blocks) | `[C]` bytes, `[I]` town panorama ID (`0x004591A0`) |
| `+0x0C` | 4 | u32 | `act_misc_seed` | `g_pAutomapSeeds[1]` (`S2C 0x03 LoadAct` `+8`; observed as `0x2F2ED81B` in all 6 surveyed blocks from one session); on reload (`fn:AUTOMAP_LoadLayerFile@0x00458750`), `list2` is deserialized iff `header[+0x0C] == g_pAutomapSeeds[1]` (`fn:AUTOMAP_WriteLayerBlock@0x00458200`, `run:2026-12-20-client-ui-live`) | `[C]` written/matched, `[I]` mismatch `list2` skip |
| `+0x10` | 4 | u32 | `size0` | byte length of `list0` (**Floors**, multiple of 6; `0..4 092` B, `1 828` cells in surveyed blocks; `fn:AUTOMAP_SaveActiveLayer@0x004584C0`, `run:2026-12-20-client-ui-live`) | `[C]` |
| `+0x14` | 4 | u32 | `size1` | byte length of `list1` (**Walls**, multiple of 6; `606..3 750` B, `2 032` cells in surveyed blocks; `fn:AUTOMAP_SaveActiveLayer@0x004584C0`, `run:2026-12-20-client-ui-live`) | `[C]` |
| `+0x18` | 4 | u32 | `size2` | byte length of `list2` (**Objects/NPCs**, multiple of 6; `0..42` B, `9` cells in surveyed blocks) | `[C]` bytes, `[I]` `list2` role (`fn:AUTOMAP_AddUnitMarker@0x00457E80`) |
| `+0x1C` | 4 | u32 | `size3` | byte length of `list3` (**Town panorama extras**: `Act2Map` `5×4`, `Act4Map` `2×2`, `ExTnMap` `3×2`, multiple of 6; `0` in all 6 surveyed blocks) | `[C]` bytes, `[I]` `list3` role (`0x004584C0`, `0x00458750`) |

### Cell record (6 bytes, repeated `(size0 + size1 + size2 + size3) / 6` times from `+0x20`)

The four cell lists follow the 32-byte layer header back-to-back (`list0` Floors, `list1` Walls, `list2`
Objects/NPCs, `list3` Town panorama extras), covering every byte of every observed file
(`leftover_bytes=0`, `overlaps=0`). Every non-empty list in all 6 blocks is sorted in non-decreasing
`(y, x)` order (`unsorted_lists=0`), serialized by in-order traversal of each list's AVL tree
(`fn:AUTOMAP_MeasureUnsaved@0x00458440`, `fn:AUTOMAP_SerializeUnsaved@0x00458470`,
`run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`), with loaded cells marked
`fSaved = 1` to suppress re-serialization on subsequent saves (`[C]` `run:2026-12-20-client-ui-live`).

| offset | size | type | name | observed / semantics | tag |
|---|---|---|---|---|---|
| `+0x00` | 2 | u16 | `cel` | `0..427` across all `3 869` surveyed cells; `AutoMap.txt` `Cel1..4` index (`0..1 498`) for `list0`/`list1` (`fn:sub_0061FFF0_AutomapCellFind@0x0061FFF0`, `tbl:AutoMap.txt:Cel1`, `run:2026-12-20-client-ui-live`), or `MonStats2+0x118` / `Objects+0x1BC` / town panorama cel for `list2`/`list3` | `[C]` `list0`/`list1` & bytes, `[I]` `list2`/`list3` |
| `+0x02` | 2 | s16 | `x` | signed automap X coordinate (`-472..26 240`); for `list0`/`list1` tiles, `(isoX ÷ 10)` from `fn:sub_00643310_MacroTileToIsoPx@0x00643310` with C signed truncation (multiples of `8`); for `list2` static units/objects, `(unitIsoX ÷ 10) + 1` | `[C]` `list0`/`list1` (`run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`), `[I]` `list2` (`fn:AUTOMAP_AddUnitMarker@0x00457E80`) |
| `+0x04` | 2 | s16 | `y` | signed automap Y coordinate (`8 252..25 812`); for `list0`/`list1` tiles, `(isoY ÷ 10)` (multiples of `4`) plus `+24` (`+0x18`) when `tile.orient >= 16` (`tile+0x1C >= 0x10`, lower wall); for `list2` static units/objects, `(unitIsoY ÷ 10) - 3` | `[C]` `list0`/`list1` (`run:2026-12-20-tooltips-automap-emu`, `run:2026-12-20-client-ui-live`), `[I]` `list2` (`fn:AUTOMAP_AddUnitMarker@0x00457E80`) |

## Open questions

- None (`[L]` field names and open questions retired and settled by [client/0010 §§ 2–3](../findings/client/0010-automap.md#2-avl-cell-tree-deduplication-groups-and-coordinate-spaces) and [client/automap §§ B–C](../specs/client/automap.md#b-coordinate-projection-avl-cell-tree-and-cel-group-deduplication)). Unexercised live branches that remain `[I]` in the spec: `.map` `4`-slot ring eviction (`0x00457F40`), chained multi-block `next_block_offset != 0` appends (`0x004582B0`–`0x004582F4`), `act_misc_seed` mismatch `list2` skip (`0x00458750`), `list2` unit/object `(+1, -3)` offset (`0x00457E80`), and town panorama `list3` extra cells (`0x004584C0`, `0x00458750`).
