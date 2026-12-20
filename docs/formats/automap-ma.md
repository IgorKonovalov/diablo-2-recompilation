# Saved automap files (`.map` and `.ma0`–`.ma3`)

Owned by `archivist`. Covers the single-player automap persistence files written by the client alongside
`<char>.d2s` ([d2s.md](d2s.md)): the 24-byte `<char>.map` seed index and the per-slot explored-map
files `<char>.ma0` through `<char>.ma3`.

**Sources:** no external lead; byte layouts were derived directly from the harness save files under
`workspace/`. Runtime read/write triggers, `.map` slot selection, and cell-list roles are left to
[plan 0080](../plans/done/0080-client-ui-tooltips-automap-prediction.md) Phase 2b. Nothing is registered in
[sources.md](../sources.md). Field names are ours.

**Scope of the tags.** `[C]` rows describe the **bytes** across the 3 observed `.map` files and 6
observed `.ma0`–`.ma3` files (`tools/automap_ma.py survey`, `0` leftover bytes, `0` errors). Because
these files live in mutable harness save directories rather than `workspace/merged/`, `automap_ma` is
not registered as a fixed `workspace/merged/` gate survey; synthetic format tests live in
`tools/test_automap_ma.py`.

Parser: `tools/automap_ma.py` (`inspect`, `survey`; unit tests in `tools/test_automap_ma.py`). Survey
line over the 3 observed save sets (`workspace/samples/d2s-owner/played/`, `workspace/wineprefix/`,
`workspace/wineprefix2/`):
`SURVEY automap_ma map_files=3 ma_files=6 empty_ma=3 layers=6 cells=3869 list0_cells=1828 list1_cells=2032 list2_cells=9 list3_cells=0 unsorted_lists=0 bad_signatures=0 bad_layer_ids=0 overlaps=0 leftover_bytes=0 errors=0`
(exit 0).

## Observed files

- `[C]` **3 `.map` files** (each `24 B`, `0` leftover bytes):
  - `played/smpsor.map` and `wineprefix2/.../smpsor.map`: `unk_00 = 12`, `unk_04 = 1`,
    `seeds = [0x00000001, 0, 0, 0]` (`smpsor.d2s` has `map_seed = 1` at `+0xAB`).
  - `wineprefix/.../seedtest.map`: `unk_00 = 12`, `unk_04 = 3`,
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
  H["header (8 B): unk_00 u32 + unk_04 u32"] --> S["seeds (16 B): u32[4] for .ma0 .. .ma3"]
```

| offset | size | type | name | observed | tag |
|---|---|---|---|---|---|
| `0x00` | 4 | u32 | `unk_00` | `12` (`0x0000000C`) in all 3 `.map` files; upper 3 bytes `0x00` (`tools/automap_ma.py survey`) | `[C]` bytes, `[L]` meaning |
| `0x04` | 4 | u32 | `unk_04` | `1` when 1 seed is non-zero (`smpsor.map`), `3` when 4 seeds are non-zero (`seedtest.map`); upper 3 bytes `0x00` | `[C]` bytes, `[L]` active/next slot index |
| `0x08` | 16 | u32[4] | `seeds` | four `u32` map seeds: `[1, 0, 0, 0]` (`smpsor.map`, matching `smpsor.d2s` `map_seed=1`) and `[1, 12345, 777, 0x30805685]` (`seedtest.map`) | `[C]` bytes, `[L]` pairing with `.ma0`–`.ma3` |

## `<char>.ma0`–`.ma3`

Little-endian. A `.ma<n>` file may be `0 B` (empty, no explored layers saved). Otherwise it begins with
a 400-byte offset table followed by back-to-back variable-length layer blocks.

```mermaid
flowchart LR
  T["layer_offsets (400 B): u32[100]"] --> B0["layer block: 32 B header + 4 cell lists"] --> Bn["... next populated layer block"]
```

### Layer offset table (400 bytes, `0x000..0x18F`)

| offset | size | type | name | observed | tag |
|---|---|---|---|---|---|
| `0x000` | 400 | u32[100] | `layer_offsets` | 100 `u32` file offsets (indices `0..99`, matching the 100 distinct `Levels.txt` `Layer` IDs `0..99`); `0` = layer absent; first non-zero offset is `0x00000190` (`400`) in all 3 non-empty files (`tools/automap_ma.py survey`) | `[C]` bytes, `[L]` `Levels.Layer` indexing |

### Layer block header (32 bytes, at each non-zero `layer_offsets[slot]`)

| offset | size | type | name | observed | tag |
|---|---|---|---|---|---|
| `+0x00` | 4 | u32 | `unk_00` | `0x00000000` in all 6 layer blocks (`tools/automap_ma.py survey`) | `[C]` bytes, `[L]` meaning |
| `+0x04` | 4 | u32 | `layer_id` | equals the offset-table slot index (`0`, `22`, `23`, `24`; `bad_layer_ids=0`) | `[C]` |
| `+0x08` | 4 | u32 | `unk_08` | `0x00000000` in all 6 layer blocks (`tools/automap_ma.py survey`) | `[C]` bytes, `[L]` meaning |
| `+0x0C` | 4 | u32 | `signature` | `0x2F2ED81B` (`1B D8 2E 2F`) in all 6 layer blocks (`bad_signatures=0`) | `[C]` bytes, `[L]` meaning |
| `+0x10` | 4 | u32 | `size0` | byte length of cell list 0 (`0..4 092`, always a multiple of 6; `1 828` cells total across 6 blocks) | `[C]` |
| `+0x14` | 4 | u32 | `size1` | byte length of cell list 1 (`606..3 750`, always a multiple of 6; `2 032` cells total across 6 blocks) | `[C]` |
| `+0x18` | 4 | u32 | `size2` | byte length of cell list 2 (`0..42`, always a multiple of 6; `9` cells total across 6 blocks) | `[C]` |
| `+0x1C` | 4 | u32 | `size3` | byte length of cell list 3 (`0` in all 6 observed blocks) | `[C]` bytes, `[L]` meaning |

### Cell record (6 bytes, repeated `(size0 + size1 + size2 + size3) / 6` times from `+0x20`)

The four cell lists follow the 32-byte layer header back-to-back (`list0`, `list1`, `list2`, `list3`),
covering every byte of every observed file (`leftover_bytes=0`, `overlaps=0`). Every non-empty list in
all 6 blocks is sorted in non-decreasing `(y, x)` order (`unsorted_lists=0`).

| offset | size | type | name | observed | tag |
|---|---|---|---|---|---|
| `+0x00` | 2 | u16 | `cel` | `0..427` across all `3 869` cells (within `AutoMap.txt` `Cel1..4` range `0..1 498`) | `[C]` bytes, `[L]` `AutoMap` cel index |
| `+0x02` | 2 | s16 | `x` | signed automap X coordinate (`-472..26 240`); multiples of 8 in `list0`/`list1`, arbitrary integer values in `list2` | `[C]` |
| `+0x04` | 2 | s16 | `y` | signed automap Y coordinate (`8 252..25 812`); multiples of 4 in `list0`/`list1`, arbitrary integer values in `list2` | `[C]` |

## Open questions

- `[L]` Meaning of `.map` `+0x00` (`12`) and `+0x04` (`1` vs `3`), and how the client selects, rotates,
  or clears `.ma0`–`.ma3` across difficulties or map-seed changes ([plan 0080](../plans/done/0080-client-ui-tooltips-automap-prediction.md) Phase 2b).
- `[L]` Meaning of layer header `+0x00`, `+0x08` (always `0` in observed files), `+0x0C` (`0x2F2ED81B`),
  and the exact runtime role of each of the four cell lists (`list0` floors, `list1` walls, `list2`
  objects, `list3` extras — unexercised in the 6 observed blocks; Phase 2b).
- `[L]` Exact coordinate transform between world tiles/subtiles and the signed `(x, y)` stored in each
  6-byte cell record (Phase 2b).
