# SoundEnviron (`data/global/excel/SoundEnviron.txt`)

> **Source archive:** `.txt` patch_d2   **Rows:** 50 `.txt` data rows
> **sha256:** `.txt` `d69131977215f8d3ac91326ffa708fad24eeddb61efae3965cf4b4d9d41de90c`
> **Doc status:** columns and sound-ID cross-check complete (plan 0068 Phase 1; plan 0081 Phase 1, [ADR-0041](../adrs/0041-scope-audio-speech-and-fonts.md)); text-read by the client sound code, no table loader; runtime semantics in Plan 0081 Phase 2

## Purpose

50 sound environments (`ESOUNDENVIRON_NONE`, `ESOUNDENVIRON_TOWN_1`, `ESOUNDENVIRON_TRISTRAM`, ...): a song, day and night ambience and event sounds, material codes and EAX reverb parameters. Shipped as `.txt` only. In scope for client audio under [ADR-0041](../adrs/0041-scope-audio-speech-and-fonts.md). Leads: none.

## Row identity

- `[C]` Key column `Handle`: 50 rows, 50 distinct; the `Index` column holds a number per row.
- `[I]` No table loader; `soundenviron.txt` is read as text by the client sound code at `0x00481950` ([data/0001 § 3](../findings/data/0001-excel-loader.md#3-what-is-registered-datatbls_loadall-0x00619300)).

## Columns

| Column | Observed type / range | `.bin` field | Meaning | References | Tag |
|---|---|---|---|---|---|
| `Handle` | str, 50 distinct, len <= 29, 0 blank | none (no `.bin`) | environment handle name | — | [C] shape |
| `Index` | int, 0..49, 50 distinct, 0 blank | none (no `.bin`) | environment number | — | [C] shape, [L] meaning |
| `Song` | int, 0..4684, 28 distinct, 0 blank | none (no `.bin`) | by name a song; the values fall in the `sounds` index range (0..4684 of 0..4698) `[I]` | [Sounds](Sounds.md) `Index` | [I] |
| ambience and events | int, 0..800, 54 distinct, 0 blank | none (no `.bin`) | ambient and event sounds, event delay, indoor flag, material codes `[L]` | — | [C] shape, [L] meaning |
| EAX parameters | int, -10000..100000, 86 distinct, 0 blank | none (no `.bin`) | reverb parameters named for the EAX audio API `[L]` | — | [C] shape, [L] meaning |

## Interpretation notes

- The record count is checked by the full-tier surveys: `excel` (the `.txt` data row count; there is no `.bin`, so no layout) and `audio` (`tools/audio_survey.py`, sound-ID foreign keys and `.wav` resolution) (`python3 -I tools/gate.py --full`).

## Phase 1 audio survey

- `[C]` **Sound-ID foreign keys and `.wav` resolution** (`tools/audio_survey.py`, Plan 0081 Phase 1): across all `50` rows (`Index` 0..49; row 0 `ESOUNDENVIRON_NONE` has all five sound IDs equal to `0`), every nonzero value in the five sound-ID columns falls within `Sounds.txt` (`0..4698`, `0` out-of-range) and resolves to an existing `.wav` file (`0` `none.wav`, `0` missing `.wav`):
  - `Song`: `49` nonzero (`27` distinct, range `0..4684`), `1` zero;
  - `Day Ambience`: `49` nonzero (`14` distinct, range `0..70`), `1` zero;
  - `Night Ambience`: `49` nonzero (`14` distinct, range `0..71`), `1` zero;
  - `Day Event`: `44` nonzero (`16` distinct, range `0..192`), `6` zero;
  - `Night Event`: `44` nonzero (`16` distinct, range `0..197`), `6` zero.
- `[C]` **References from `Levels.txt`** (`Levels.txt` `SoundEnv` column): `137` of `138` rows are non-blank, holding `48` distinct values in `0..49` (every value within `SoundEnviron.txt`'s `Index` range).

## Open questions

- `[L]` Runtime parsing of `SoundEnviron.txt` in `fn:sub_00481950_SoundTablesLoad@0x00481950` and day/night/indoor transition logic in `fn:sub_004E42E0_SoundEnvTick@0x004E42E0`: Plan 0081 Phase 2.

