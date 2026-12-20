# Sounds (`data/global/excel/sounds.txt` → `sounds.bin`)

> **Source archive:** `.txt` patch_d2, `.bin` patch_d2   **Rows:** 4699 `.bin` records (= `.txt` data rows)   **Record:** 2 B
> **sha256:** `.txt` `6ab753bceb4a314d8e755eabcd4d3f084da76a5564f5ba6734dffd4cc9eedc58`, `.bin` `c1eec066a08f6b3c728c2e4decb1269d593ca13e4c9d24267a0186d4843b2bc7`
> **Doc status:** columns, `.bin` layout, `.wav` resolution and PE section check complete (plan 0068 Phase 1; plan 0081 Phase 1, [ADR-0041](../adrs/0041-scope-audio-speech-and-fonts.md)); runtime loading and playback semantics in Plan 0081 Phase 2

## Purpose

The sound catalogue: 4 699 rows (index 0..4698), each a named sound with a file name and playback parameters. The columns of other tables listed under References name a sound by `Sound` (or by numeric `Index` in [SoundEnviron](SoundEnviron.md)) and store its row index. In scope up to abstract buffer submission under [ADR-0041](../adrs/0041-scope-audio-speech-and-fonts.md). Leads: none.

## Row identity

- `[C]` Key column `Sound`: 4 699 rows, 4 699 distinct names, row 0 blank. The `Index` column equals the row index in every row (0..4698) (`python3 -I tools/excel_bin.py diff` over `sounds`, 4 699 of 4 699 cells).
- `[C]` No `Expansion` row; 4 699 `.txt` rows, 4 699 `.bin` records of 2 bytes.
- `[C]` The 2-byte `.bin` call at `0x00659C16` is `-txt`-only: the function at `0x00659BB0` skips it when `g_DataTblsCompileTxt` is 0 (`je` at `0x00659BC1`), and it is called only in the `-txt` runs ([data/0001 § Plan 0038 batch H3b](../findings/data/0001-excel-loader.md#plan-0038-batch-h3b-run2026-10-27-sweep-data-load), run:2026-10-27-sweep-data-load).
- `[I]` `sounds.txt` and `soundenviron.txt` are read as text by `sub_00481950_SoundTablesLoad`, which fills the client's sound records ([data/0001 § 3](../findings/data/0001-excel-loader.md#3-what-is-registered-datatbls_loadall-0x00619300), [archaeology/0003](../findings/archaeology/0003-sound-draws.md)). The same H3b entry's "the full `sounds` table loads in every run" is withdrawn: [data/0006 § 2.4](../findings/data/0006-loaded-tables-and-bundles.md#24-sounds) finds no call that loads `sounds.bin` in a stock run `[I]` (below).

## Columns

| Column | Observed type / range | `.bin` field | Meaning | References | Tag |
|---|---|---|---|---|---|
| `Sound` | str, 4698 distinct, len <= 35, 1 blank | not compiled | sound name; the key other tables use (blank in row 0) | [Armor](Armor.md)/[Weapons](Weapons.md)/[Misc](Misc.md) `dropsound`, `usesound`; [Missiles](Missiles.md) `TravelSound`, `HitSound`, `ProgSound`; [Skills](Skills.md) `stsound`, `stsoundclass`, `dosound`, `dosound a`, `dosound b`, `tgtsound`, `prgsound`, `ItemCastSound`; [States](States.md) `onsound`; MonSounds | [C] |
| `Index` | int, 0..4698, 4699 distinct, 0 blank | +0x000 u16 | the row index, written in the file | — | [C] |
| `FileName` | str, 4434 distinct, len <= 57, 0 blank | not compiled | wave file name under the sound archives | — | [C] shape, [L] meaning |
| playback columns | int, -1..7000000, 127 distinct, 0 blank | not compiled | playback flags and parameters named for the audio engine `[L]`; none compiled | — | [C] shape, [L] meaning |

## Interpretation notes

- `[C]` Layout: one `u16`, the `Index` (`python3 -I tools/excel_bin.py diff workspace/merged/data/global/excel sounds`). No other column is in the `.bin`.
- `[C]` References by name, set inclusion over every row (this phase): the columns in the `Sound` row above, plus `soundenviron:Song` holding values in 0..4684, inside the index range `[I]` (it holds numbers, not names).
- The record count is checked by the full-tier surveys: `excel` (`.bin` count against `.txt` data rows), `excel_layout` (every `.bin` cell against its `.txt` cell, layout in `tools/excel_layouts.py`) and `audio` (`tools/audio_survey.py`, `.wav` resolution and foreign keys) (`python3 -I tools/gate.py --full`).

## Phase 1 audio survey

Surveyed by `tools/audio_survey.py` and PE section inspection of `Game.exe` (Plan 0081 Phase 1, [ADR-0041](../adrs/0041-scope-audio-speech-and-fonts.md)):

- `[C]` **`data:g_SoundsTable@0x007BC9A0` is in `.data`'s zero-initialized (BSS) tail** (`objdump -h workspace/install/app/game.exe`, `tools/audio_survey.py --game-exe`): the `.data` section spans `VA 0x00705000..0x00994CA4` (`VirtualSize = 0x28FCA4`) with `SizeOfRawData = 0x048000` (initialized on-disk bytes end at `0x0074D000`). Both `0x007BC9A0` (`+0x6F9A0` past raw end) and `0x007BC9A8` (`+0x6F9A8` past raw end) hold `0` initialized bytes on disk, so `Game.exe` does not embed a static compiled copy of `Sounds.txt` there ([ADR-0031](../adrs/0031-constants-of-the-code-image.md) static-constant extraction does not apply). `sounds.bin` holds `4 699 × 2 B` (`0..4698` exact, `tools/audio_survey.py`). `[I]` `fn:sub_00481950_SoundTablesLoad@0x00481950` allocates and populates `0x007BC9A0` at runtime ([archaeology/0003](../findings/archaeology/0003-sound-draws.md)); exact text-loading and `-txt` behaviour are traced in Plan 0081 Phase 2.
- `[C]` **`.wav` path resolution across `merged/data/global/sfx/` and the five audio MPQs** (`tools/audio_survey.py`, `4 699` rows, `0` multi-prefix ambiguities):
  - **Resolved:** `4 508` rows — `2 777` under `data/global/sfx/` (`d2sfx` only `2 261`, `merged` only `515`, both `1` (`item\gem.wav`)), `1 689` under `data/local/sfx/` (`d2speech` only `1 224`, `d2xtalk` only `464`, both `1` (`act4\amazon\ama_act4_free_izual.wav`)), and `42` under `data/global/music/` (`d2music` `33`, `d2xmusic` `9`).
  - **Unresolved:** `191` rows — `157` placeholder `none.wav` (including row 0) and `34` missing `.wav` paths (4 `regurgitator_neutral_1..4`, 6 Act 2 assassin/druid lines, 18 Act 3 Q2 lines across 6 NPCs, `ormus_act3_gossip_1`, 3 Tyrael greeting lines, `wussie_cheer_4`, `monster_diablo_taunt_ex`).
  - **Unused archive `.wav` files:** `590` of `4 989` unique `.wav` paths across the six trees are not referenced by any `Sounds.txt` row (`merged` 64, `d2sfx` 164, `d2speech` 343, `d2music` 0, `d2xmusic` 1 (`introedit.wav`), `d2xtalk` 18).
- `[C]` **Observed ranges of the 22 playback columns** (`Sounds.txt`, 25 columns total; 1.14d has no `Channel` or `Vary` column):
  - `Volume` 0..255 (42 distinct), `Group Size` 0..8 (`698` rows > 0: size 1: 6, 2: 140, 3: 123, 4: 219, 5: 130, 6: 69, 7: 6, 8: 5; `0` extend past row 4698, `7` overlap a subsequent `Group Size > 0` row: rows 133→134, 134→138, 986→991, 1136→1139, 1198→1201, 1284→1288, 2061→2065), `Loop` 0/1 (187 set), `Fade In` 0..125 (11 distinct), `Fade Out` 0..125 (14 distinct), `Defer Inst` 0/1 (2 049 set), `Stop Inst` 0/1 (1 444 set), `Duration` 0..150 (9 nonzero), `Compound` −1..24 (10 distinct; 49 are −1, 541 > 0), `Reverb` 0..2, `Falloff` 0..4 (`0`: 62, `1`: 2 777, `2`: 132, `3`: 5, `4`: 1 723), `Cache` 0/1 (9 set), `Async Only` 0/1 (356 set), `Priority` 0..255 (7 distinct: 0, 20, 50, 80, 100, 200, 255), `Stream` 0/1 (1 765 set), `Stereo` 0/1 (44 set), `Tracking` 0/1 (4 208 set), `Solo` 0/1 (1 273 set), `Music Vol` 0/1 (30 set), `Block 1` −1..6381568 (90 ≠ −1), `Block 2` −1..7000000 (4 ≠ −1), `Block 3` −1 (all 4 699).

## Open questions

- Answered (plan 0068 Phase 2, from the finding): `[I]` the only call that loads `sounds.bin` is the `-txt`-only one at `0x00659C16` (the `sounds` string at `0x006ED50C` has the one reference `0x00659C11`); `[C]` in the four stock-mode H3b runs no file named `sounds.bin`, `sounds.txt` or `soundenviron.txt` is opened (`-ns` by default), under `-txt` `sounds.txt` and `sounds.bin` are. `[I]` A stock run with sound on reads `sounds.txt` as text by `sub_00481950_SoundTablesLoad` and never `sounds.bin`. ([data/0006 § 2.4](../findings/data/0006-loaded-tables-and-bundles.md#24-sounds))
- `[L]` Exact column parsing in `fn:sub_00481950_SoundTablesLoad@0x00481950` and runtime semantics of `Group Size` (including the 7 overlapping runs), `Falloff`, `Compound`, `Priority`, `Defer Inst` and `Block 1..3`: Plan 0081 Phase 2.

