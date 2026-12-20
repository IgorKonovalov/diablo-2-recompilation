# Inventory (`data/global/excel/inventory.txt` → `inventory.bin`)

> **Source archive:** `.txt` patch_d2, `.bin` d2exp (a mixed-archive pair, [README](README.md#source-and-shape): the `.bin` is the live one in a stock run; the two agree in every compiled cell)   **Rows:** 32 (33 data rows − 1 `Expansion` marker)   **Record:** 240 B (`0xF0`)
> **sha256:** `.txt` `45e9e49143b9f9c4fa5c8b4eef44b7113a2cd87ddd73a02b47a9503a1ca5524c`, `.bin` `1f294b790787957ef4e293e7a8dfddc0aa8200a5d29e06aa3e1232693024f049`
> **Doc status:** layout complete (plan 0060 Phase 0, `python3 -I tools/excel_bin.py diff`: 32 records × 72 fields = 2 304 cells, 0 mismatches; in the gate's `excel_layout` survey); which row a unit and page select, and which fields the server reads, are [items/0013](../findings/items/0013-grids-belts-stacks.md) (plan 0060 Phase 1.2), below

> **Specs:** The reviewed specs that use this table: [items/inventory](../specs/items/inventory.md) (the grids, the placement search and the pickup) and [items/use](../specs/items/use.md).

## Purpose

One row per inventory page: the character classes' inventory with its grid and equipment slots, the monster page,
the vendor pages, the stash pages, the Horadric Cube's grid, the hireling. A row gives the grid's size in cells
(`gridX`, `gridY`) and, for a class row, the body-slot rectangles. The server's use is the cell counts: the placement
search ([player/0001 § Placement](../findings/player/0001-creation.md)) and the cube's output search
([items/0008](../findings/items/0008-cube.md)) run on a grid of that size. Every rectangle and the box size are
screen pixels, which the client reads (ADR-0025: the UI is out of scope). Research-map row: `items/use` (plan 0060).

## Row identity

- `[C]` The `.bin` is a u32 count (32) and 32 records of 240 bytes ([excel-bin.md](../formats/excel-bin.md)); the
  `Expansion` marker row takes no record. The loader allocates 240-byte records
  ([data/0001 § 4](../findings/data/0001-excel-loader.md#4-record-size-corroboration-all-88-bin-tables), `0x0065C0F7`).
  The `class` cell is not compiled: a row is told apart by its position.
- `[C]` Rows (`.bin` index: `class` cell): 0 Amazon, 1 Sorceress, 2 Necromancer, 3 Paladin, 4 Barbarian, 5 Monster,
  6 Trade Page 1, 7 Trade Page 2, 8 Bank Page 1, 9 Transmogrify Box Page 1, 10 Guild Vault Page 1, 11 Trophy Case
  Page 1 (rows 0..11 stand before the marker), then, after it, 12 Big Bank Page 1, 13 Hireling, 14 Druid, 15
  Assassin, and 16..31 the same sixteen names with a `2` or `-2` suffix (`Amazon2` … `Assassin2`,
  `Trade Page 1-2`, `Bank Page2`, `Transmogrify Box2`, `Big Bank Page2`, `Hireling2`). Druid and Assassin
  (class ids 5, 6 by [CharStats](CharStats.md)) are rows 14 and 15, not 5 and 6, so a class id is not the row index
  for the expansion classes.
- `[C]` (data) Rows 16..31 repeat rows 0..15 on the other screen layout (e.g. `invLeft` 400 against 320). Their
  `gridX`, `gridY` equal the first set's for 15 of 16 pairs; the pair that differs is Hireling (row 13: 0 and 0;
  row 29: 255 and 255, from the blank cells `-1` stored in a byte), and the body slots are the same size. `[I]`
  **The server reads the first set, on this reading**: the record reader
  `sub_0065C1F0_InvRecordGrid(row, set, out)` copies 24 bytes (`gridX` to `gridBoxHeight`) from
  `base + (16 * set + row) * 0xF0 + 0x10` (`[C]` (ADR-0015)); all 10 of its calls at `0x0063xxxx` pass a literal set of 0,
  and the other 11, all in `0x4xxxxx`, take it from a register or `data:g_InvResSet@0x007A5218` (at `0x00483610`;
  subsequently settled in [client/ui § B](../specs/client/ui.md#b-hud-orbs-stamina-bar-xp-bar-belt-and-skill-speed-bar)
  as written by `fn:sub_0044BA20_ClientSetResolution@0x0044BA20`: `0` for `640×480` `[I]`, `1` for `800×600` `[C]`
  `run:2026-12-20-client-ui-live`). An index above the count (`0x0096D4F0`) reaches `0x00408090`; the count itself
  (32) is accepted and reads past the table `[C]` (ADR-0015). (fn:sub_0065C1F0_InvRecordGrid@0x0065C1F0,
  [items/0013 §§ Answer, 4](../findings/items/0013-grids-belts-stacks.md#answer-summary), run:2026-11-04-inventory-emu)

### Which row a unit and a page select (`InvRowForUnit`)

`[C]` (ADR-0015) `sub_00621050_InvRowForUnit(unit, page, expansion)`, run to its return (family `rowfor`) and read from the
table at `0x00744544` ([items/0013 § Answer](../findings/items/0013-grids-belts-stacks.md#answer-summary), fn:sub_00621050_InvRowForUnit@0x00621050):

| Unit | Page | Row |
|---|---|---|
| player | 1 | 6 (Trade Page 1) |
| player | 2 | 7 (Trade Page 2) |
| player | 3 | 9 (Transmogrify Box Page 1, the cube) |
| player | 4 | 12 (Big Bank Page 1) when `expansion` is non-zero, else 8 (Bank Page 1) |
| player | any other page | the class row (0..4, 14, 15) |
| type 1 (a monster, a hireling too) | any | 5 (Monster) |
| type 2, class `0x152` | any | 10 (Guild Vault Page 1) |
| type 2, class `0x153` | any | 11 (Trophy Case Page 1) |
| anything else | | -1 |

- `[C]` (ADR-0015) **The stash is 6 x 8 in an expansion game and 6 x 4 in a classic one**, by that row (`rowfor`'s `expansion`
  argument; control `stashsmall` fails 20 of 400). `[I]` Each server caller of the page's row that was read passes `game+0x70` as
  `expansion` where the page can be 4 (`0x00560297`, `0x00560598`, `0x0054D658`); callers not listed were not followed.
- `[I]` **Rows 13 and 29 (Hireling) are never returned**: a hireling is type 1, row 5. The literal `0x0D` at `0x00483705` is
  client code. `[I]` Types `0x152`, `0x153` for rows 10 and 11 are object classes; no path reaching them was read, and
  `inventory`'s page names are the only reason to give them those names (items/0013 § 4).
- `[C]` (ADR-0015) **`gridX` and `gridY` are read as bytes**: with the two bytes after them (`+0x12`, `+0x13`) declared `0x7F`, the control `wide` (a wider reading) fails 2 465 of
  4 000 `search` cases, and 397 of 800 `put` cases at the bound test (`put` ends at `InvItemRemove`, so that half is `[C]` (ADR-0021)). (fn:sub_0063ADD0_InvPageGet@0x0063ADD0, fn:sub_0063AFD0_InvGridPut@0x0063AFD0)

## Columns

`[C]` `python3 -I tools/excel_bin.py diff workspace/merged/data/global/excel inventory` (layout `LAYOUTS["inventory"]`, gate
survey `excel_layout`) decodes all 32 records; the 72 mapped fields (48 `u32` = 192 B and 24 `u8` = 24 B, 216 B total)
compare equal to the `.txt` in every cell (2 304 cells, 0 mismatches). The 12 two-byte alignment gaps (`+0x012..+0x013`
after `gridX`/`gridY`, `+0x026..+0x027` after `gridBoxWidth`/`gridBoxHeight`, and the ten slot tails `+0x03A..+0x03B`,
`+0x04E..+0x04F`, `+0x062..+0x063`, `+0x076..+0x077`, `+0x08A..+0x08B`, `+0x09E..+0x09F`, `+0x0B2..+0x0B3`,
`+0x0C6..+0x0C7`, `+0x0DA..+0x0DB`, `+0x0EE..+0x0EF`; 24 B total) are `0x00` in all 32 records (`excel_bin.py unknown`),
accounting for all 240 B × 32 records + 4 B count = 7 684 B. Rectangle widths are u32 (the stride from the probe, `[I]`),
the counts and sizes are bytes.

| Column | Observed type / range | `.bin` field | Meaning | Tag |
|---|---|---|---|---|
| `class` | str, 32 distinct | — (not compiled) | page name | [C] (no field) |
| `invLeft`, `invRight`, `invTop`, `invBottom` | int; 0, 80, 320, 400 / 321, 401, 640, 720 / 0, 60, 220, 280 / 219, 279, 441, 442, 501, 502; −1 on the 2 Hireling rows | `+0x000`, `+0x004`, `+0x008`, `+0x00C` u32 | the page's screen rectangle | [C] offset |
| `gridX`, `gridY` | int; `gridX` {10, 6, 3, 0, 255}, `gridY` {4, 10, 8, 0, 255} | `+0x010`, `+0x011` u8 | the grid's width and height in cells; see below | [C] offset; meaning `[I]` |
| `gridLeft`, `gridRight`, `gridTop`, `gridBottom` | int, −1 on the Hireling rows | `+0x014`, `+0x018`, `+0x01C`, `+0x020` u32 | the grid's screen rectangle | [C] offset |
| `gridBoxWidth`, `gridBoxHeight` | int, always 29 | `+0x024`, `+0x025` u8 | one cell's size in pixels | [C] offset |
| `rArm`, `torso`, `lArm`, `head`, `neck`, `rHand`, `lHand`, `belt`, `feet`, `gloves` × (`Left`, `Right`, `Top`, `Bottom`, `Width`, `Height`) | int; −1 (and 255 for the two sizes) where the page has no such slot | slot k (k = 0..9 in this order) at `+0x028 + 0x14·k`: `Left`, `Right`, `Top`, `Bottom` u32 at +0, +4, +8, +12; `Width`, `Height` u8 at +16, +17 | the body slot's screen rectangle and size | [C] offset |

Body slots (`[C]` data): the 14 class rows (0..4, 14, 15, 16..20, 30, 31) have all ten; the two Hireling rows
have `rArm`, `torso`, `lArm` and `head` only (the other six are −1); the other 16 rows have none. Slot sizes in
pixels are the same in every row that has them (`rArm`, `lArm` 55 × 112; `torso` 56 × 82; `head` 54 × 51;
`neck`, `rHand`, `lHand` 23 × 24; `belt` 52 × 25; `feet` 54 × 52; `gloves` 54 × 53).

### Mixed-archive diff (d2exp .bin vs patch_d2 .txt)

- `[C]` **What `patch_d2` changed in `inventory.txt`.** Comparing `d2exp`'s `inventory.txt` (8 849 B, sha256
  `47fea576b0e38694e2ae4f47bcb954ca4ac9f42d5171c0ac683d66f1720bfe67`) against `patch_d2`'s `inventory.txt` (8 843 B,
  sha256 `45e9e49143b9f9c4fa5c8b4eef44b7113a2cd87ddd73a02b47a9503a1ca5524c`) shows exactly one differing line: the
  header row renames column 5 `gridRows` → `gridX` and column 6 `gridCols` → `gridY` (−6 B). Every one of the 33 data
  rows (32 records + 1 `Expansion` marker row, all 73 columns) is byte-identical between `d2exp` and `patch_d2`.
  `patch_d2` ships no `inventory.bin`, leaving `d2exp`'s `inventory.bin` (7 684 B = 4 B count + 32 × 240 B) in the
  merged tree. (tbl:inventory.txt:gridX, tbl:inventory.txt:gridY)
- `[C]` **Cell-by-cell diff against `d2exp` `inventory.bin`.** `python3 -I tools/excel_bin.py diff
  workspace/merged/data/global/excel inventory` (gate survey `excel_layout`) compares all **32 records × 72 compiled
  columns = 2 304 cells** against `patch_d2`'s `inventory.txt` (and, because the data rows are byte-identical, equally
  against `d2exp`'s `inventory.txt`) with **0 unexplained mismatches and 0 explained mismatches**; `class` is the sole
  uncompiled `.txt` column. All 240 bytes per record are accounted for: 216 B across the 72 mapped fields plus 24 B
  across the 12 two-byte alignment gaps (`+0x012`, `+0x026`, `+0x03A`, `+0x04E`, `+0x062`, `+0x076`, `+0x08A`,
  `+0x09E`, `+0x0B2`, `+0x0C6`, `+0x0DA`, `+0x0EE`), every one `0x00` in all 32 records (`excel_bin.py unknown`).
- `[I]` **Stock `.bin` vs `-direct -txt`.** A stock run loads `d2exp`'s `inventory.bin`, whereas `-direct -txt`
  compiles `patch_d2`'s `inventory.txt` ([data/0001](../findings/data/0001-excel-loader.md#answer-summary),
  [data/0002](../findings/data/0002-mpq-precedence.md)). `[C]` Because no compiled cell differs between the two (and
  in the pinned game's `-direct -txt` compile, `run:2026-10-15-cube-saves`,
  [experiments.md § Addendum 2026-10-16](../formats/experiments.md#addendum-2026-10-16-the-whole-bin-set-the-compile-wrote-plan-0039-a3),
  the compiled `inventory.bin` is byte-identical to `d2exp`'s shipped file), both paths load identical records and
  either side may be cited for table content.

### Grid sizes (data)

`[C]` (data, first set, `gridX` × `gridY`): the five original class rows and Druid and Assassin 10 × 4 (the
inventory), Monster 10 × 10, Trade Page 1 and 2 10 × 4, Bank Page 1 6 × 4, Transmogrify Box Page 1 3 × 4,
Guild Vault Page 1 and Trophy Case Page 1 10 × 4, Big Bank Page 1 6 × 8, Hireling 0 × 0. `[C]` The cube's
output search ran on the Transmogrify Box row's 3 × 4 grid and the model reproduced every logged cell
([items/0008 § new check](../findings/items/0008-cube.md), 100 placements, 0 mismatches). `[I]` The inventory
grid is 10 × 4 for a player: the start-item placement (`Stock kits: tsc at (9, 3), isc at (9, 2)`) sits in column 9
of rows 2..3 ([player/0001](../findings/player/0001-creation.md)).

## Client UI resolution sets (plan 0080 Phase 1)

Surveyed by `python3 -I tools/ui_tables_survey.py workspace/merged/data/global/excel` (gate survey `ui_tables`, `[C]` as data). In the client ([client/ui § B](../specs/client/ui.md#b-hud-orbs-stamina-bar-xp-bar-belt-and-skill-speed-bar)), `fn:sub_0044BA20_ClientSetResolution@0x0044BA20` writes `data:g_InvResSet@0x007A5218` (`0` for `640×480` `[I]`, `1` for `800×600` `[C]` `run:2026-12-20-client-ui-live`), indexing `Inventory.bin` as `16 × g_InvResSet + pageId`.

- `[C]` **Two resolution sets (`0..15` vs `16..31`):** every non-`-1` rectangle (`inv*`, `grid*`, and all 10 body slots) in set `1` (`16..31`, `800×600` `[C]` `data:g_InvResSet@0x007A5218`, `run:2026-12-20-client-ui-live`) equals the paired row in set `0` (`0..15`, `640×480` `[I]` `fn:sub_0044BA20_ClientSetResolution@0x0044BA20`) shifted by exactly **`(+80, +60)`** pixels (`inv_shift_80_60_mismatches=0` across all `16 × 12 = 192` rectangle pairs). (tbl:Inventory.txt:invLeft, tbl:Inventory.txt:gridLeft)
- `[C]` **Class rows identical:** all 7 player-class rows (`0..4, 14, 15` in set `0`; `16..20, 30, 31` in set `1`) have identical coordinates and slot sizes in every compiled column (`inv_class_rows_equal=1`): `inv = (320, 0, 640, 441)` and `grid = (339, 255, 626, 368)` (`10×4`, `29×29` px cells) in set `0`, shifted `(+80, +60)` in set `1`.
- `[C]` **Panel and grid rectangles (set `0`, `Left, Top, Right, Bottom`; add `(+80, +60)` for set `1`):**
  - Player classes (`0..4, 14, 15`): `inv (320, 0, 640, 441)`, `grid (339, 255, 626, 368)` (`10×4`).
  - `Monster` (`5`): `inv (0, 0, 321, 442)`, `grid (16, 63, 305, 352)` (`10×10`).
  - `Trade Page 1` (`6`): `inv (0, 0, 321, 219)`, `grid (20, 41, 305, 148)` (`10×4`); `Trade Page 2` (`7`): `inv (0, 220, 321, 442)`, `grid (20, 255, 305, 368)` (`10×4`).
  - `Bank Page 1` (`8`): `inv (0, 220, 321, 442)`, `grid (74, 273, 244, 386)` (`6×4`); `Big Bank Page 1` (`12`): `inv (0, 220, 321, 442)`, `grid (74, 82, 244, 313)` (`6×8`).
  - `Transmogrify Box Page 1` (`9`): `inv (0, 220, 321, 442)`, `grid (118, 139, 205, 253)` (`3×4`).
  - `Guild Vault Page 1` (`10`) and `Trophy Case Page 1` (`11`): `inv (0, 220, 321, 442)`, `grid (16, 199, 303, 313)` (`10×4`).
  - `Hireling` (`13`): `inv` and `grid` all `-1`, `gridX/Y = 0×0` (`255×255` in row `29` from `-1` stored as `u8`), 4 body slots (`rArm (20, 47, 75, 159)`, `torso (133, 77, 189, 159)`, `lArm (251, 47, 306, 159)`, `head (135, 8, 189, 59)`).

## Interpretation notes

- `[I]` The server's reading of this table, by direct calls, is `gridX` and `gridY`: the placement search tests whether an
  item's cells fit inside the grid and are free (`sub_0063A8A0_InvGridFree`), scores spots by occupied or outside cells
  (`sub_0063B340_InvSpotScore`) and stores the item (`sub_0063AFD0_InvGridPut`). The rectangle readers
  `sub_0065C270_InvRecordSlotRect` (a body slot's rectangle, 20 direct calls), `sub_0065C180_InvRecordRect` (the page and grid
  rectangles, 10) are called only from `0x4xxxxx`, client code by the project's convention; `0x0065C140` has 0 direct calls
  and table pointers to it are unfollowed. So the findings name no server reader of a rectangle, a body-slot size or
  `gridBox*`: a scope note over direct calls, not a full cross-reference
  ([items/0013 § 4](../findings/items/0013-grids-belts-stacks.md#4-the-rows-the-tables-open-questions)).
  (fn:sub_0063A8A0_InvGridFree@0x0063A8A0, fn:sub_0063B340_InvSpotScore@0x0063B340,
  fn:sub_0063AFD0_InvGridPut@0x0063AFD0)
- `[C]` (ADR-0015) The stash is tied to a row: page 4 is `Big Bank Page 1` (6 x 8) in an expansion game and `Bank Page 1`
  (6 x 4) in a classic one (above). How the `Guild Vault` and `Trophy Case` pages are reached is unread (object classes
  `0x152`, `0x153`, `[I]`).

## Open questions

- Answered by [items/0013 § 4](../findings/items/0013-grids-belts-stacks.md#4-the-rows-the-tables-open-questions): the row function
  is `sub_00621050_InvRowForUnit` (above, `[C]`); the second set (rows 16..31) is not indexed by any server call read, `[I]` over
  direct calls; `gridX`/`gridY` are read as bytes (`[C]`).
- Answered by [client/0011 § 2.3](../findings/client/0011-ui-panels-and-input.md#23-belt-indexing-beltsbin-resolution-selector-and-keys-14)
  and [client/ui § B](../specs/client/ui.md#b-hud-orbs-stamina-bar-xp-bar-belt-and-skill-speed-bar):
  `data:g_InvResSet@0x007A5218` is written by `fn:sub_0044BA20_ClientSetResolution@0x0044BA20` (`0` for `640×480` `[I]`,
  `1` for `800×600` `[C]` `run:2026-12-20-client-ui-live`), indexing `Inventory.bin` as `16 × g_InvResSet + pageId`.
