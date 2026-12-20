# AutoMap (`data/global/excel/AutoMap.txt` → `automap.bin`)

> **Source archive:** `.txt` d2exp, `.bin` d2exp   **Rows:** 3286 `.bin` records (= `.txt` data rows)   **Record:** 44 B
> **sha256:** `.txt` `dfc3b99857c85fe60a11185b4522c7f60b46564afd383ddfac944f69ccedbed3`, `.bin` `1f39ba673bf40a58921e68f579591de54f8789a520379fe4873341848c362a80`
> **Doc status:** columns and `.bin` layout complete (plan 0068 Phase 1); client automap tile-rule survey complete (plan 0080 Phase 1, [ADR-0040](../adrs/0040-scope-client-presentation-rendering-ui.md))

## Purpose

3 286 rows that map a level and a tile name (`TileName`, a two-letter tile family such as `fl`) with a style and a sequence range to four automap cel numbers, for the client's automap drawing. No other table references it. Client presentation: out of scope under [ADR-0014](../adrs/0014-scope-game-simulation.md); it is documented so that the table directory is complete. Loader call site `0x0061FE62`, record 44, not `-txt`-only ([data/0001 § 4](../findings/data/0001-excel-loader.md#4-record-size-corroboration-all-88-bin-tables)). Leads: none.

## Row identity

- `[C]` No key: 3 286 rows, `LevelName` repeats (34 distinct names, e.g. `1 Town`); a row is a (level, tile family, style, sequence range) record addressed by position.
- `[C]` One `Expansion` marker row: 3 287 `.txt` rows, 3 286 `.bin` records.

## Columns

| Column | Observed type / range | `.bin` field | Meaning | References | Tag |
|---|---|---|---|---|---|
| `LevelName` | str, 34 distinct, len <= 12, 0 blank | +0x000 char[16] | level group name, 16-byte char array | — | [C] layout, [L] meaning |
| `TileName` | str, 14 distinct, len <= 4, 0 blank | +0x010 char[8] | tile family code, 8-byte char array | — | [C] layout, [L] meaning |
| `Style` | int, 0..49, 47 distinct, 0 blank | +0x018 u8 | tile style number `[L]` | — | [C] layout, [L] meaning |
| `StartSequence`, `EndSequence` | int, -1..63, 65 distinct, 0 blank | +0x019, +0x01A (u8) | first and last tile sequence of the row `[L]` | — | [C] layout, [L] meaning |
| cel types | str, 1230 distinct, len <= 27, 9243 blank | not compiled | cel type names (the `.txt` header repeats `Type2` for the third pair; the doc keys it `Type2#2`); not compiled | — | [C] shape |
| cel numbers | int, -1..1498, 1246 distinct, 0 blank | +0x01C, +0x020, +0x024, +0x028 (u32) | automap cel numbers `[L]`; blank is stored as −1 | — | [C] layout, [L] meaning |

## Tile-rule and cel distribution (plan 0080 Phase 1)

Surveyed across all **3 286** data rows by `python3 -I tools/ui_tables_survey.py workspace/merged/data/global/excel` (gate survey `ui_tables`, `[C]` as data; runtime matching rules are `[L]` pending [plan 0080](../plans/done/0080-client-ui-tooltips-automap-prediction.md) Phase 2b).

- `[C]` **`LevelName`:** **34** distinct level groups across Acts 1–5 (11 Act 1, 8 Act 2, 6 Act 3, 3 Act 4, 6 Act 5; largest `4 Lava` ×334, `5 Barricade` ×263, `3 Kurast` ×237, `3 Town` ×223, `2 Desert` ×211; smallest `2 Arcane` ×8). (tbl:AutoMap.txt:LevelName)
- `[C]` **`TileName`:** **14** distinct tile families: `fl` (1 691), `wr` (283), `wl` (281), `wtll` (145), `wbl` (134), `wtr` (131), `wbr` (118), `wtlr` (115), `wre` (90), `wrd` (87), `wld` (84), `wle` (62), `co` (51), `tr` (14). (tbl:AutoMap.txt:TileName)
- `[C]` **`Style`, `StartSequence`, `EndSequence`:** `Style` spans `0..49` (`47` distinct values); `StartSequence` spans `-1..63` (`624` rows with `-1`); `EndSequence` spans `-1..63` (`649` rows with `-1`). (tbl:AutoMap.txt:Style, tbl:AutoMap.txt:StartSequence)
- `[C]` **`Type1..4` and `Cel1..4`:** **3 901** non-`-1` cel cells across `1 245` distinct cel numbers in `0..1 498`:
  - `Cel1`: **3 286** non-`-1` (`0..1 498`, `1 209` distinct; `Type1` non-blank on all `3 286` rows, `1 200` distinct).
  - `Cel2`: **344** non-`-1` (`1..1 487`, `22` distinct; `Type2` non-blank on `344` rows, `22` distinct).
  - `Cel3`: **227** non-`-1` (`2..1 471`, `11` distinct; `Type2#2` non-blank on `227` rows, `11` distinct).
  - `Cel4`: **44** non-`-1` (`3..475`, `4` distinct; `Type4` non-blank on `44` rows, `4` distinct). (tbl:AutoMap.txt:Cel1)

## Interpretation notes

- `[C]` Layout: 16-byte level name, 8-byte tile name, three `u8`, one pad byte (0), four `u32` cel numbers (`python3 -I tools/excel_bin.py diff workspace/merged/data/global/excel automap`, 29 574 of 29 574 cells). The four type columns are text only.
- `[I]` Reader (plan 0068 Phase 2, [data/0006 § 3](../findings/data/0006-loaded-tables-and-bundles.md#3-composit-overlay-skilldesc-arena-plan-item-3-with-monsounds-and-automap)): `sub_0061FCF0_AutomapTxtLoad` copies the rows into the client's automap cells and `sub_0061FFF0_AutomapCellFind` picks a cell (a client automap tile pick); the server reads none: presentation.
- The record count is checked by the full-tier surveys: `excel` (`.bin` count against `.txt` data rows) and `excel_layout` (every `.bin` cell against its `.txt` cell, layout in `tools/excel_layouts.py`) (`python3 -I tools/gate.py --full`).

## Open questions

- None for the data; presentation (client only).
