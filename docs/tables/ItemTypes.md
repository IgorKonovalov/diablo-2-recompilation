# ItemTypes (`data/global/excel/itemtypes.txt`)

> **Source archive:** patch_d2 (`.txt` and `.bin`)   **Rows:** 103 (104 data rows − 1 `Expansion` marker at row 58)   **Record:** 228 B
> **sha256:** `.txt` `d399dc5d0f3a3e1a4f1eb611dabef8311b7025392c416f58dc26baff93af3550`, `.bin` `233068c5ff96101cd9c460ddf6b7274286e4bd7967dc8168ddda80c3908826b3`
> **Doc status:** columns listed, `.bin` layout complete; semantics documented for [Equiv1 and Equiv2](#equiv1-and-equiv2--the-equivalence-matrix-plan-0064), [quality roll](#fields-the-quality-roll-reads-plan-0010-phase-0), [TC resolver](#fields-the-tc-resolver-reads-items0001), [base-stat and auto-equip](#fields-the-base-stat-roll-reads-plan-0024-phase-1), and [repair and throwing](#repair-and-throwing-columns-plan-0043-phase-0) (remaining columns pending)

## Purpose

The item-type hierarchy: each row is a type code (`axe`, `weap`, `armo`…) with up to two parent
types (`Equiv1/2`), body locations, socket limits, the flag that makes it a TC-generating type, and
inventory graphics. Item rows (`weapons`/`armor`/`misc` `type`, `type2`) and affix rows (`itype*`,
`etype*`) point here. Read by `items/tc`, `items/quality`, `items/affixes`.

## Row identity

- `[C]` Key column `Code`, a 4-character code. Five rows have an **empty** code: rows 0 and 1
  (`None`) and rows 14, 17, 23 (`Not Used`). The other 98 codes are distinct.
- `[C]` References store the **record index** of the first row with that code (u16 in item, affix and
  rare-affix records; u16 for `Equiv1/2`, `Shoots`, `Quiver` here). A blank reference cell is looked
  up like any key and finds row 0 (`None`), so it stores **0**: `Equiv1/2`, `Shoots`, `Quiver` (11, 87, 100, 99
  blank cells, all 0) and `BodyLoc1/2` (62 each, all 0). **The three columns that point at `playerclass` and
  `storepage` are the exception: a blank stores `0xFF`** (`Class` 85 of 85 blank cells, `StaffMods` 94 of 94,
  `StorePage` 28 of 28; checked byte by byte over the 103 records of `itemtypes.bin`, `[C]`, 2026-11-10). Those
  are u8 columns whose target has no empty-key row (`playerclass` and `storepage` start with a real code; `bodylocs` row 0 is `None` with an empty code), so the lookup finds nothing and stores 0xFF `[I]`; a column missing from a `.txt`
  stores `0xFFFF`. Codes are cut to 4 characters before the lookup (`staff` → `staf`).
- `[C]` The `Expansion` marker after data row 57 takes no record: types after it are one lower.

## Columns

`[C]` layout tags are by data behaviour: `python3 -I tools/excel_bin.py diff <excel-dir> itemtypes` decodes every record and compares it with every mapped cell (blank cells and encoding rules as in [excel-bin.md](../formats/excel-bin.md#cell-encoding-rules)). A field is tagged `[C]` when the column's values pin its offset (a probe over every record finds no other offset that fits), `[I]` when the column is constant or identical to a sibling column, so its position comes from the neighbouring fields or the stride of its group. Widths are `[C]` with the same proviso; signedness is `[I]` (`s` where the column holds negative values). **Meaning:** no column semantics are claimed here; they come from reverser findings.

| Column | Observed type / range | `.bin` field | References | Layout tag |
|---|---|---|---|---|
| `ItemType` | str, 100 distinct, len ≤ 16 | — (display name for editors; not in the record (rows are addressed by Code / index)) | — | — |
| `Code` | str, 98 distinct, len ≤ 4, 5 blank | `+0x000` char[4] code | — | [C] |
| `Equiv1` | str, 25 distinct, len ≤ 4, 11 blank | `+0x004` u16 index (read as s16, [§ Equiv1 and Equiv2](#equiv1-and-equiv2--the-equivalence-matrix-plan-0064)) | `itemtypes:Code` | [C] |
| `Equiv2` | str, 13 distinct, len ≤ 4, 87 blank | `+0x006` u16 index (read as s16, [§ Equiv1 and Equiv2](#equiv1-and-equiv2--the-equivalence-matrix-plan-0064)) | `itemtypes:Code` | [C] |
| `Repair` | int 0..1 (2 distinct) | `+0x008` u8 | — | [C] |
| `Body` | int 0..1 (2 distinct) | `+0x009` u8 | — | [C] |
| `BodyLoc1` | str, 8 distinct, len ≤ 4, 62 blank | `+0x00A` u8 index | `bodylocs:Code` | [C] |
| `BodyLoc2` | str, 8 distinct, len ≤ 4, 62 blank | `+0x00B` u8 index | `bodylocs:Code` | [C] |
| `Shoots` | str, 2 distinct, len ≤ 4, 100 blank | `+0x00C` u16 index | `itemtypes:Code` | [C] |
| `Quiver` | str, 2 distinct, len ≤ 4, 99 blank | `+0x00E` u16 index | `itemtypes:Code` | [C] |
| `Throwable` | int 0..1 (2 distinct) | `+0x010` u8 | — | [C] |
| `Reload` | int 0..1 (2 distinct) | `+0x011` u8 | — | [C] |
| `ReEquip` | int 0..1 (2 distinct) | `+0x012` u8 | — | [C] |
| `AutoStack` | int 0..1 (2 distinct) | `+0x013` u8 | — | [C] |
| `Magic` | int, always 1, 94 blank | `+0x014` u8 | — | [C] |
| `Rare` | int, always 1, 45 blank | `+0x015` u8 | — | [C] |
| `Normal` | int 0..1 (2 distinct) | `+0x016` u8 | — | [C] |
| `Charm` | int 0..1 (2 distinct) | `+0x017` u8 | — | [C] |
| `Gem` | int 0..1 (2 distinct) | `+0x018` u8 | — | [C] |
| `Beltable` | int 0..1 (2 distinct) | `+0x019` u8 | — | [C] |
| `MaxSock1` | int 0..5 (6 distinct) | `+0x01A` u8 | — | [C] |
| `MaxSock25` | int 0..6 (6 distinct) | `+0x01B` u8 | — | [C] |
| `MaxSock40` | int 0..6 (6 distinct) | `+0x01C` u8 | — | [C] |
| `TreasureClass` | int 0..1 (2 distinct) | `+0x01D` u8 | — | [C] |
| `Rarity` | int 1..3 (3 distinct) | `+0x01E` u8 | — | [C] |
| `StaffMods` | str, 6 distinct, len ≤ 3, 94 blank | `+0x01F` u8 index | `playerclass:Code` | [C] |
| `CostFormula` | int 0..2 (3 distinct) | `+0x020` u8 | — | [C] |
| `Class` | str, 7 distinct, len ≤ 3, 85 blank | `+0x021` u8 index | `playerclass:Code` | [C] |
| `VarInvGfx` | int 0..6 (4 distinct) | `+0x023` u8 | — | [C] |
| `InvGfx1` | str, 6 distinct, len ≤ 7, 96 blank | `+0x024` char[32] | — | [C] |
| `InvGfx2` | str, 6 distinct, len ≤ 7, 96 blank | `+0x044` char[32] | — | [C] |
| `InvGfx3` | str, 6 distinct, len ≤ 7, 96 blank | `+0x064` char[32] | — | [C] |
| `InvGfx4` | str, 2 distinct, len ≤ 7, 101 blank | `+0x084` char[32] | — | [C] |
| `InvGfx5` | str, 2 distinct, len ≤ 7, 101 blank | `+0x0A4` char[32] | — | [C] |
| `InvGfx6` | str, always 'invjw6', 102 blank | `+0x0C4` char[32] | — | [C] |
| `StorePage` | str, 3 distinct, len ≤ 4, 28 blank | `+0x022` u8 index | `storepage:Code` | [C] |
| `*eol` | int, always 0 | — (comment / end-of-line column; not compiled) | — | — |

## Record layout (228 bytes)

`+0x00` `Code` · `+0x04` `Equiv1` · `+0x06` `Equiv2` · `+0x08`..`+0x09` `Repair`, `Body` ·
`+0x0A`/`+0x0B` `BodyLoc1/2` (u8 index into `bodylocs`) · `+0x0C` `Shoots` · `+0x0E` `Quiver` ·
`+0x10`..`+0x1E` one byte each, `Throwable` … `Rarity` · `+0x1F` `StaffMods`, `+0x21` `Class`
(u8 index into `playerclass`, blank → `0xFF`) · `+0x20` `CostFormula` · `+0x22` `StorePage`
(u8 index into `storepage`) · `+0x23` `VarInvGfx` · `+0x24 + 32·i` `InvGfx(i+1)` `char[32]`. No unknown bytes.

## Equiv1 and Equiv2 — the equivalence matrix (plan 0064)

From [items/0001 § Plan 0064](../findings/items/0001-tc-resolution.md#plan-0064-2026-11-10-the-item-type-test-and-its-equiv-matrix)
and [items/tc § K](../specs/items/tc.md#k-the-item-type-test--items_istype-and-items_unitistype); stock-table counts
verified over all 103 records of `itemtypes.bin` (`python3 -I tools/itypes_equiv.py`).

- `[C]` **Blank `Equiv` cells store record `0`.** The `.txt` compiler looks a blank cell up like any code key and finds
  row `0` (`None`, blank `Code`), storing `0` in all 11 blank `Equiv1` cells and all 87 blank `Equiv2` cells of the
  103 records (fn:EXCEL_AddCode@0x006BD230, 0x006BDD82,
  [data/0004 § Answer](../findings/data/0004-cell-converters.md#answer-summary), tbl:ItemTypes.txt:Equiv1,
  tbl:ItemTypes.txt:Equiv2).
- `[I]` **Built once at load into a bit matrix.** Neither `ITEMS_IsType` nor `ITEMS_UnitIsType` (nor the direct matrix
  reader `sub_00629B50_ItemTypeMatrixTest`) walks `Equiv1`/`Equiv2` when called. After loading the records and linking
  the codes, `ITEMS_LoadItemTypes` allocates `n × W` dwords (`n` = `g_nItemTypes`, row stride `W = (n + 31) ÷ 32`
  signed at `g_ItemTypeEquivStride`, matrix pointer at `g_pItemTypeEquivBits`) and sets bit `t` of row `i`
  (`0 ≤ i, t < n`) whenever `sub_00638CD0_ItemTypeIsOf(i, t)` returns `1` (fn:ITEMS_LoadItemTypes@0x00638D80,
  fn:sub_00638CD0_ItemTypeIsOf@0x00638CD0, fn:ITEMS_IsType@0x00629A90, fn:ITEMS_UnitIsType@0x00629BB0,
  fn:sub_00629B50_ItemTypeMatrixTest@0x00629B50, data:g_nItemTypes@0x0096C82C,
  data:g_ItemTypeEquivStride@0x0096C830, data:g_pItemTypeEquivBits@0x0096C834).
- `[I]` **Bit `0` is set in every row.** `ItemTypeIsOf(i, t)` tests `t ≤ 0` first (`0x00638CD9`) and returns `1` before
  testing `i`, so bit `0` is `1` in every row `0..n−1` (`ITEMS_IsType(item, 0)` and `ITEMS_UnitIsType(unit, 0)` return
  true for every item with a valid type); then `i ≤ 0` or `i ≥ n` (`0x00638CE6`, `0x00638CF5`) returns `0`, so row `0`
  holds bit `0` only (fn:sub_00638CD0_ItemTypeIsOf@0x00638CD0, fn:ITEMS_IsType@0x00629A90).
- `[I]` **Depth-first walk, `Equiv1 ≤ 0` skipping `Equiv2`, depth bound `124`, no visited set.** `ItemTypeIsOf` seeds an
  explicit 128-dword LIFO stack with `[i]` and keeps no visited set. Each iteration pops the top `x` (`0x00638D10`),
  returns `1` if `x == t` (`0x00638D1A`), returns `0` if `x ≥ n` (signed compare, `0x00638D1E`) or if more than `124`
  entries remain on the stack after the pop (`c > 124` at `0x00638D22`, the depth bound; at most two pushes per pop, so
  the 128-entry stack cannot overflow), and reads `e1 = (s16) rec[x].Equiv1` (`+0x04`, `0x00638D2D`): **only when
  `e1 > 0`** (`0x00638D34`) does it push `e1` and then read `e2 = (s16) rec[x].Equiv2` (`+0x06`), pushing `e2` when
  `e2 ≠ 0` (`0x00638D4A`). Thus **`Equiv1 ≤ 0` (including a blank `0` cell) ends that branch and skips that row's
  `Equiv2` as well**; `Equiv1` is pushed before `Equiv2`, so `Equiv2`'s branch is popped and walked first; and a
  negative `Equiv2` (with `Equiv1 > 0`) would be pushed and, on pop, pass the signed `x ≥ n` check to read below the
  record array. When the stack empties (`0x00638D5C`), `ItemTypeIsOf` returns `0`
  (fn:sub_00638CD0_ItemTypeIsOf@0x00638CD0).
- `[I]` **Cycles (edited data only).** With no visited set, unless `t` is met first: a cycle through one-parent rows
  never grows the stack, so the loop never ends and the loader hangs; at a two-parent row, `Equiv2` is popped first, so
  a cycle continuing through `Equiv2` leaves that row's `Equiv1` on the stack each turn until the `124` depth bound
  returns `0`, whereas a cycle continuing through `Equiv1` resumes once the `Equiv2` branch empties and hangs the loader
  with an unchanging stack (fn:sub_00638CD0_ItemTypeIsOf@0x00638CD0).
- `[C]` **Stock table: acyclic, longest chain `4`.** Over all 103 records of stock `itemtypes.bin` (`W = 4` dwords per
  row, `tools/itypes_equiv.py`): `0` rows have `Equiv1 ≤ 0` with `Equiv2 ≠ 0`, `0` rows have a negative `Equiv1` or
  `Equiv2` word, the `Equiv` graph has **no cycle**, and its longest chain is **`4` edges** (six 4-edge paths:
  `scep`/`wand`/`staf` → `rod` → `blun` → `mele` → `weap`, and `ajav` → `jave` → `spea` → `mele` → `weap` or
  `ajav` → `jave` → `comb` → `thro`/`mele` → `weap`) (tbl:ItemTypes.txt:Equiv1, tbl:ItemTypes.txt:Equiv2,
  [items/0001 § Plan 0064](../findings/items/0001-tc-resolution.md#plan-0064-2026-11-10-the-item-type-test-and-its-equiv-matrix)).
- `[I]` **Stock matrix and item-type readers.** On stock data the stack never holds more than `2` entries (`426` bits
  set across `103 × 103`), none of the depth bound, skipped-`Equiv2` or cycle cases is reached, and row `i` equals bit
  `0` plus the plain transitive closure over non-blank `Equiv1`/`Equiv2`. `ITEMS_IsType(item, t)` tests row `type`
  (`0 ≤ ty < n`) and then `(s16) type2` when `type2 ≠ 0` and `< n` (returning the masked dword on a `type2` hit);
  `ITEMS_UnitIsType(unit, t)` tests the base item's `type` (without a range test on `type`) and `(s16) type2` only when
  `type2 > 0` (`0x00629C3B`) and `< n` (`[C]` that its answers match the closure of `type` and `type2` on every type
  the affix and TC runs tested, `run:2026-10-14-affixes`, `run:2026-10-20-sweep-items-tc`; `[I]` for the matrix layout,
  guards and `type2` tests; fn:ITEMS_IsType@0x00629A90, fn:ITEMS_UnitIsType@0x00629BB0,
  [items/tc § K](../specs/items/tc.md#k-the-item-type-test--items_istype-and-items_unitistype)).

## Fields the quality roll reads (plan 0010 Phase 0)

The itemtypes offsets that [items/0002 §1](../findings/items/0002-quality-roll.md#1-arguments-and-early-returns-0x005586400x005586ce) and [§2](../findings/items/0002-quality-roll.md#2-row-selection--itemratio_select-0x00637910) read in `ITEMS_DropRollQuality`
(quality codes in [§ Answer](../findings/items/0002-quality-roll.md#answer-summary)), with the `.txt` column behind each. Layout tags are by
`excel_bin.py diff` (0 mismatches over the 103 records). "Items" counts the 659 records of
weapons, armor and misc whose own `type` (or `type2`) has the flag; following `Equiv1/2` changes only the
`Rare` count. The role column repeats what [items/0002](../findings/items/0002-quality-roll.md) reads in the
code (all `[I]` there); the finding owns it.

| Offset (items/0002) | `.txt` column | Data | Role in the drop roll (items/0002, `[I]`) | Layout tag |
|---|---|---|---|---|
| `+0x14` | `Magic` | 1 on 9 types: `ring`, `amul`, `char`, `jewl`, `scha`, `mcha`, `lcha`, `mboq`, `mxbq`; 7 items (`amu`, `vip`, `rin`, `cm1`..`cm3`, `jew`) | with the item's `quest`: no-draw return 7; otherwise the roll returns 4 (magic) when it reaches the magic test, so the item is magic at worst | [C] |
| `+0x15` | `Rare` | 1 on 58 types; 506 items directly (300 weapons, 202 armor, 4 misc), 632 when `Equiv` parents count (the misc root `misc` has `Rare` = 1) | the rare test runs only when it is set (no draw otherwise) | [C] |
| `+0x16` | `Normal` | 1 on 31 types (gold, potions, gems, runes, scrolls, books, keys, quivers, body parts…); 121 items (6 weapons: the throwing potions; 115 misc) | no-draw return 2 (normal), the first early return | [C] |
| `+0x21` (§2) | `Class` | 7 classes on 18 types; 111 items (51 weapons, 60 armor), the same with `Equiv` parents | `Class` < 7 on the item's own `type` makes the item class-specific for `ITEMRATIO_Select` (`ITEMS_IsClassSpecific` `0x00629F70`); blank is stored `0xFF` | [C] |

- `[C]` No type has both `Normal` and `Magic`, and no type has both `Normal` and `Rare`. `Magic` and
  `Rare` are both 1 on `ring`, `amul`, `jewl`, `mboq` and `mxbq`. (tbl:ItemTypes.txt:Magic, tbl:ItemTypes.txt:Normal)
- `[I]` The roll tests the item's own `type` only: not `type2`, not the `Equiv1/2` chain (for `Rare` the walk
  would have added 126 items). `StaffMods` is not read by the row selection.
  (fn:ITEMS_DropRollQuality@0x00558640, fn:ITEMS_IsClassSpecific@0x00629F70, tbl:ItemTypes.txt:Rare)

## Fields the TC resolver reads (items/0001)

- `[I]` `Throwable` (`+0x10`): in a classic game an item picked by a TC whose own `type` has
  `Throwable` set is re-picked; the first 10 throwables in one resolver call refund their pick, later
  ones become a Long Sword. Only the item's own `type` is tested
  (fn:ITEMTYPES_IsThrowable@0x00628860, tbl:ItemTypes.txt:Throwable;
  [items/0001 §8](../findings/items/0001-tc-resolution.md#8-item-pick-and-hand-off-0x0055ac5f0x0055af59)).
- `[I]` `Rarity` (`+0x1E`): the entry weight of an item in the auto item-type TCs (`weapN`, `armoN`, …)
  is `max(1, Rarity)` of the item's own `type` record. The 1..3 range of the data means the `max` never
  changes a stock weight (fn:TC_BuildAutoTCs@0x006541C0, tbl:ItemTypes.txt:Rarity;
  [items/0001 §9](../findings/items/0001-tc-resolution.md#9-auto-item-type-tcs-weapn-armon-bown-melen-abown)).

## Fields the base-stat roll reads (plan 0024 Phase 1)

From [items/0006 § 1, § 6](../findings/items/0006-properties.md#1-base-stats-sub_00557ab0_iteminitstats-0x00557ab0)
(static reading); the data counts are computed over `itemtypes.txt`.

- `[I]` **`Quiver`** (`+0x0E`): an item whose own type has a `Quiver` link takes the quiver branch of the base-stat
  roll (quantity from `minstack`/`maxstack`, no `spawnstack`, no durability). Four types have it: `bowq` and `mboq`
  (→ `bow`), `xboq` and `mxbq` (→ `xbow`). (fn:sub_0062E740_ItemTypeQuiver@0x0062E740, tbl:ItemTypes.txt:Quiver)
- `[I]` **The auto-equip search reads `Quiver`, `Shoots`, `BodyLoc1` and `BodyLoc2`** (plan 0060 Phase 1.3,
  [items/0014 § 5](../findings/items/0014-ground-items.md#5-what-p12-left)). `ItemAutoEquipSlot(user, item, &loc, skipReq)`, after
  its first half: `Quiver` of the item's type set (`+0xE`): a hand (locations 4, 5) must hold a weapon whose `Shoots` (`+0xC`)
  the item is, else 0. `BodyLoc1`, `BodyLoc2` (`+0xA`, `+0xB`) equal: that location if empty. Unequal: both empty gives
  `BodyLoc1`; one empty gives it when `EquipPairCompatible(item, the other)`; else 0. The pair is compatible for bow and bow
  quiver, crossbow and crossbow quiver (types 27, 5 and 35, 6), a one-handed weapon and a shield (45 without the two-handed
  test, 51), two one-handed weapons when both have flag 7 (a class-4 user, or class 6 and type 67), and two of type 10.
  `PickupToInv` then needs `BodyLocTest(user, loc, item, 0) == 1`. Types are `itemtypes` rows. The column readers the
  finding's function table names are `sub_0062FDF0_ItemTypeBodyByte` (`0x0062FDF0`), `sub_0062EA80_ItemBodyLocs`
  (`0x0062EA80`), `sub_0062E6F0_ItemTypeShoots` (`0x0062E6F0`) and `sub_00628480_ItemTypeQuiver` (`0x00628480`, a getter
  distinct from the base-stat roll's `0x0062E740` above); the finding states `ItemAutoEquipSlot`'s reads of the four
  columns and lists `Body` among the data touched, but gives no statement of which reader fetches which byte beyond the
  names, so the pairing is by name `[I]` and `Body`'s use is not stated. (fn:sub_0055D710_ItemAutoEquipSlot@0x0055D710,
  fn:sub_0062EA80_ItemBodyLocs@0x0062EA80, fn:sub_0062E6F0_ItemTypeShoots@0x0062E6F0, fn:sub_00628480_ItemTypeQuiver@0x00628480,
  fn:sub_0062FDF0_ItemTypeBodyByte@0x0062FDF0, tbl:ItemTypes.txt:Quiver, tbl:ItemTypes.txt:Shoots)
- `[I]` **`VarInvGfx`** (`+0x23`): when ≠ 0, the last base-stat draw is the picture variant
  `RangeOffset(unit seed, 0, VarInvGfx)`, so `[0, VarInvGfx − 1]`. Seven types have it: `ring` 5, `amul` 3, `char`,
  `scha`, `mcha`, `lcha` 3, `jewl` 6. (fn:sub_00628420_ItemSetInvGfxVariant@0x00628420, tbl:ItemTypes.txt:VarInvGfx)
- `[I]` **`MaxSock1`, `MaxSock25`, `MaxSock40`** (`+0x1A..+0x1C`): `ItemMaxSockets = min(gemsockets, MaxSock1 |
  MaxSock25 | MaxSock40)`, chosen by ilvl ≤ 25, ≤ 40, else. The socket roll (quality 2 or 3) caps it again at 3 / 4 / 6
  by difficulty and sockets the item with count `startSeed % cap + 1`; func 14 (`sock`) caps by
  `min(6, invwidth × invheight, ItemMaxSockets)` with no difficulty cap. (fn:sub_0062BC20_ItemMaxSockets@0x0062BC20,
  fn:ITEMS_SetSockets@0x0062BCB0, fn:PROP_Func14_Sockets@0x0065F590, tbl:ItemTypes.txt:MaxSock1)

## Repair and throwing columns (plan 0043 Phase 0)

The per-type columns the repair, price and wear code is expected to read. Offsets are [§ Columns](#columns) (`[C]`,
`excel_bin.py diff`); the rows come from `python3 -I tools/economy_survey.py types workspace/merged/data/global/excel`
(gate survey `economy`), `[C]` as data. The repair and price readers are read by plan 0043 Phase 1
([items/0011](../findings/items/0011-economy.md)); the meanings are `[L]` except where tagged. Item-side columns (`cost`, `durability`, stacks) are in [Weapons § Economy](Weapons.md#economy-plan-0043-phase-0).

| Column | Field | Rows with it | Meaning |
|---|---|---|---|
| `Repair` | `+0x008` u8 | 32: `shie`, `tors`, `boot`, `glov`, `belt`, `helm`, `circ`, `phlm`, `pelt`, `head`, `ashd`, `cloa`, `scep`, `wand`, `staf`, `orb`, `axe`, `club`, `swor`, `hamm`, `knif`, `spea`, `pole`, `mace`, `xbow`, `h2h`, `h2h2`, `aspe`, `tkni`, `taxe`, `jave`, `ajav` | `[I]` the repair test `ItemCanRepair` reads it on the item's **own** type, no `Equiv` walk ([items/0011 § 5](../findings/items/0011-economy.md#5-callers-buy-sell-repair-the-client-copy)) |
| `Throwable` | `+0x010` u8 | 7: `tpot`, `tkni`, `taxe`, `jave`, `ajav`, `thro`, `comb` | `[I]` the classic-game re-pick in the TC resolver ([items/0001](../findings/items/0001-tc-resolution.md), 0x0055AE6E) and the affix-count rule ([items/0005](../findings/items/0005-affixes.md), fn:sub_0062BA80_ItemTypeThrowable@0x0062BA80); quantity loss on a throw `[L]` |
| `Reload` | `+0x011` u8 | 9: `bowq`, `xboq`, `mboq`, `mxbq`, `tpot`, `tkni`, `taxe`, `jave`, `ajav` | a spent stack is refilled from the inventory `[L]` |
| `ReEquip` | `+0x012` u8 | 5: `tpot`, `tkni`, `taxe`, `jave`, `ajav` | a spent stack is replaced by a like item `[L]` |
| `AutoStack` | `+0x013` u8 | 8: `bowq`, `xboq`, `tpot`, `key`, `tkni`, `taxe`, `jave`, `ajav` | a picked-up item joins a stack `[L]` |
| `Shoots` | `+0x00C` u16 type row | 3: `bow` → `bowq`, `abow` → `bowq`, `xbow` → `xboq` | the ammunition a launcher uses (quantity loss per shot) `[L]`; `[I]` the auto-equip search checks a quiver's launcher against it ([above](#fields-the-base-stat-roll-reads-plan-0024-phase-1), items/0014 § 5) |
| `Quiver` | `+0x00E` u16 type row | 4: `bowq`, `mboq` → `bow`; `xboq`, `mxbq` → `xbow` | `[I]` the quiver branch of the base-stat roll (above); the auto-equip search (items/0014 § 5, [above](#fields-the-base-stat-roll-reads-plan-0024-phase-1)); the launcher a quiver feeds in play `[L]` |
| `CostFormula` | `+0x020` u8 | 1 on 7: `shie`, `tors`, `boot`, `glov`, `belt`, `helm`, `circ`; 2 on `body` (body parts) | price formula selector `[L]` |

- `[C]` `Throwable` and `ReEquip` go together: every `ReEquip` type is `Throwable`; `thro` and `comb` are `Throwable`
  but not `ReEquip`, and they are the parent types (no item has them as its own `type`). Four `Throwable` types
  also have `Repair` (`tkni`, `taxe`, `jave`, `ajav`); `tpot` has neither `Repair` nor durability.
- `[C]` `Reload` without `AutoStack`: `mboq` and `mxbq` (the magic quivers); every other `Reload` type also has
  `AutoStack`, and `key` is the one `AutoStack` type without `Reload`.
- `[C]` `CostFormula` 1 is on armour types only, every one of them a `Repair` type. The one 2 is on `body` (*Body
  Part*, `Equiv1` `misc`, no `Repair`): the 12 misc body parts (`hrt`, `brz`, `jaw`, `eyz`, `hrn`, `tal`, `flg`, `fng`,
  `qll`, `sol`, `scz`, `spe`, `cost` 32..100). No weapon type has a `CostFormula`.
- `[C]` **The item's own `type` against these flags** (the `Equiv` tree not walked): 270 of 306 weapons and all 202
  armors have a `Repair` type; the 36 weapons without one are `bow`, `abow` and `tpot` items, all `nodurability` 1;
  36 weapons have a `Throwable` type (the 30 throwing weapons and the 6 throwing potions, exactly the `stackable`
  weapons). `[I]` The repair test reads the item's own type ([items/0011 § 5](../findings/items/0011-economy.md#5-callers-buy-sell-repair-the-client-copy), 0x0062E6B2–0x0062E6C2); on stock
  data the closure would change no count: walking `Equiv1`/`Equiv2` to the root gives the same 270, 202 and 0 (misc), no item
  differing (survey keys `w_closure_repair` = 270, `a_closure_repair` = 202, `m_closure_repair` = 0 and
  `*_closure_repair_differs` = 0, `economy_survey.py types`).
- `[I]` **`ItemCanRepair`** (fn:sub_0062E660_ItemCanRepair@0x0062E660): an identified, non-ethereal item with missing
  charges can be repaired; otherwise its own type must have `Repair`, and then a repairable stack (throwable,
  stackable, not ethereal) or an item with durability can. So the 13 `nodurability` bases of a `Repair` type (12 crossbows and the Phase Blade `7cr`),
  bows and `tpot` are refused unless they have charges ([items/0011 § 5](../findings/items/0011-economy.md#5-callers-buy-sell-repair-the-client-copy)).
- `[I]` **`StaffMods`** (`+0x01F`) gates the price's staff-mod term: the term runs for every `item_singleskill`
  (stat 107) entry unless the type's byte is 7, which no stock type has (the bytes are 1..6 or 255)
  ([items/0011 § 3](../findings/items/0011-economy.md#3-the-value-terms), fn:sub_0062EDD0_PriceStaffModTerm@0x0062EDD0, tbl:ItemTypes.txt:StaffMods).
- `[I]` **`Class`** (`+0x021`) < 7 (a class-only type) quarters the sell value `S` (after the ethereal quartering,
  which stacks with it); the buy and repair values are untouched ([items/0011 § 3](../findings/items/0011-economy.md#3-the-value-terms) step 8, tbl:ItemTypes.txt:Class).

## Open questions

- ~~How `Equiv1/2` chains are walked (depth, cycles)~~: answered (`[I]` walk and matrix, `[C]` stock table) by
  [items/0001 § Plan 0064](../findings/items/0001-tc-resolution.md#plan-0064-2026-11-10-the-item-type-test-and-its-equiv-matrix)
  and [items/tc § K](../specs/items/tc.md#k-the-item-type-test--items_istype-and-items_unitistype) — see
  [§ Equiv1 and Equiv2 — the equivalence matrix](#equiv1-and-equiv2--the-equivalence-matrix-plan-0064) above
  ([backlog](../backlog/archive/2026-11-10-reverser-archivist-itemtypes-equiv-walk-lead-answered.md)).
- Answered `[I]`: each type with `TreasureClass` ≠ 0 (5 types: `bow`, `weap`, `mele`, `armo`, `abow`)
  gets 32 auto TCs named code + level (3, 6, …, 96), which fill TC indices 1–160
  ([data/0001 §7](../findings/data/0001-excel-loader.md#7-treasure-classes-at-load-time)). Item filters and naming details are with the
  reverser (plan 0004).
