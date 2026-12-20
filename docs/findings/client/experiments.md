# Client experiments

Experiment records for `docs/findings/client/` (ADR-0003, ADR-0015, ADR-0021).

## run:2026-12-20-fonts-emu

- **Question:** (plan 0077 Phase 2) Do `Game.exe`'s own bitmap-font lookup, pixel-width measurement, height calculation, allowed-character bitmap, `ÿc` colour-escape parser, word-break predicate, word wrapper, truncation helpers, and `default.map` lookup match the independent Python model in `tools/font_tbl.py` bit for bit under Ghidra's p-code emulator ([ADR-0015](../../adrs/0015-emulated-reproduction.md), [ADR-0021](../../adrs/0021-observed-boundaries-in-emulation.md))?
- **Setup:** Ghidra `12.1.2` (`Ghidra_12.1.2_build`) headless via `tools/ghidra.sh emuboundary` (`EmuBoundary.java`) on project copy `workspace/ghidra-r77p2` (`GHIDRA_HEADLESS_MAXMEM=3G`) over the pinned `Game.exe` (`631066c1…adaaf`, image base `0x00400000`). No code is patched or stubbed; fatal exit `0x00681E09` is guarded, and two downstream boundaries are observed (`observe 0x004F64B0` `GFX_DrawFont` for `FONT_DrawText`; `observe 0x0040B380` `FOG_Alloc` for `FONT_WrapText`).
  - **Tools:** `tools/font_tbl.py` (`3f81d5b2…650a`), `tools/fonts_emu.py` (`ca856256…279b`).
  - **Declared memory (`workspace/logs/r77p2/mem.spec`, `6c088c86…95d9`):** loads five real shipped `Woo!` `.tbl` files from `workspace/merged/data/local/font/latin/` (`font16.tbl`, `fontexocet8.tbl`, `font8.tbl`, `font42.tbl`, `font6.tbl`), two synthetic `Woo!` tables (`synth_bsearch.tbl` with distinct `glyph[0]`/`glyph[31]` widths and sparse high-Unicode codepoints `0x0410`, `0x3042`, `0xAC00`, `0xFFFE`; `synth_empty.tbl` with `count = 0`), and the parsed `pairs`/`indices` arrays of shipped `workspace/merged/data/local/font/latin/default.map`, plus `g_Fonts` descriptors, `g_wszColorEscape` (`L"c"`), `g_wszMonsterEscape` (`L"m"`), and `g_LangLoaded = 1`.
  - **Declared outside read set (ADR-0015 condition 2):** `41` unique read sites, `0` outside writes (`outside_writes=0`). Every outside read hits unmodified static image constants:
    - `0x006DC9B8..0x006DC9D7` (`.rdata`, 8 reads: `data:g_FontValidCharBitmap@0x006DC9B8`)
    - `0x006DCC48` (`.rdata`, 1 read: `"...\0"` literal)
    - `0x00730578..0x00730777` (`.data`, 9 read sites: `data:g_UnicodeToUpper@0x00730578`; all 15 image refs verified `movzx` read-only with 0 writers)
    - `0x0096DFE4` (`.bss` = `0`, C-locale unchanged flag), `0x0074AB98` (`_pctype` → `.rdata` `0x006F9280`), and `0x006F9280..0x006F947F` (`.rdata`, 21 reads: MSVC C-locale ctype table for `_isspace`).
- **Artefacts** (workspace, not in git; verified `sha256sum -c manifest.sha256` from `workspace/logs/r77p2/`):
  - `workspace/logs/r77p2/manifest.sha256` (11 hashed files, passing `sha256sum -c`)
  - `workspace/logs/r77p2/font-strings-scan.txt` (`b101aa84…410`), `woo-field-audit.txt` (`aef5a0d0…f5a`)
  - `workspace/logs/r77p2/mem.spec` (`6c088c86…5d9`), `cases.txt` (`0584e1bb…262`), `meta.json` (`fdbd37ab…7d4`)
  - `workspace/logs/r77p2/emu.out` (`f2ebfdee…8c5`), `check-fonts-emu.txt` (`49faec71…f07`)
- **Procedure:**
  ```
  python3 -I tools/fonts_emu.py build workspace/merged workspace/logs/r77p2
  GHIDRA_HEADLESS_MAXMEM=3G GHIDRA_PROJ_DIR=workspace/ghidra-r77p2 \
    tools/ghidra.sh emuboundary workspace/logs/r77p2/cases.txt workspace/logs/r77p2/mem.spec \
    > workspace/logs/r77p2/emu.out
  python3 -I tools/fonts_emu.py check workspace/merged workspace/logs/r77p2 workspace/logs/r77p2/emu.out \
    | tee workspace/logs/r77p2/check-fonts-emu.txt
  ```
- **Results (`check-fonts-emu.txt`):** `CHECK fonts_emu total=472 ok=472 mismatches=0 controls=8/8 outside_reads=41 outside_writes=0`.

  | Family | Entry address | Cases | Matches | Branches covered |
  |---|---|---:|---:|---|
  | `lookup_latin` | `0x00501650` | 16 | 16 | `<= 0xFF` direct index (`'W'`, zero-width `fontexocet8`), `> 0xFF` → glyph `0` |
  | `lookup_bsearch` | `0x00501690` | 22 | 22 | hit (lo/mid/hi/sparse Unicode), miss → glyph `31` (`+0x1B2`), `count = 0` → glyph `31` |
  | `width_n` | `0x00501730` | 19 | 19 | empty, `nChars` cap, `'\n'` skip, `ÿc0..ÿc6` skip iff `i+3 < nChars`, `ÿc7..ÿc<` & `ÿC` & `ÿm` measured, `'W'` `tbl.width`, zero-width, fallback |
  | `raw_width_n` / `raw_width` | `0x005017D0`, `0x00501820` | 14 | 14 | no `ÿc` stripping, `'\n'` skip, `'W'`, zero-width, fallback |
  | `text_width` / `line_width` | `0x00501840`, `0x00501910` | 34 | 34 | multi-line max, first-line stop, `ÿc*` 0 px, `ÿm`/`ÿM` + `'m'` width, `ÿx` 0 px, truncated trailing `ÿ`/`ÿc`/`ÿm`, fallback |
  | `text_height` / `font_height` | `0x005019C0`, `0x00501A40` | 16 | 16 | 0..3 newlines, 5 fonts, `LineHeightNum ∈ {13, 14, 15, 16, 17}` |
  | `valid_char` | `0x00502550` | 256 | 256 | exhaustive `0x00..0xFF` (192 allowed, 64 rejected incl. explicit `0xFF`) |
  | `draw_color` (obs `0x004F64B0`) | `0x00501A80` | 32 | 32 | all 13 codes `'0'..'<'`, overflow `>= 13 → 0`, negative `< '0'` passthrough, chained/truncated/non-`'c'`, centering `>> 1`, upward `'\n'` step |
  | `word_break` | `0x00526D30` | 25 | 25 | `idx=0`, Latin `_isspace` (`0x20`, `0x09`, `0x0A`), KOR (`lang=7`) Latin rule, JPN/SIN/CHI (`lang ∈ {6, 8, 9}`) all 9 kinsoku + ASCII/fullwidth alnum |
  | `wrap_text` (obs `0x0040B380`) | `0x00502970` | 10 | 10 | single-line fast path, word-break path (`FONT_WrapAllocLine`), hard-break unbroken token, `ÿc1..6` vs `ÿc8..9`, `'W'`, JPN kana break |
  | `trunc_width` / `trunc_ellipsis` | `0x004FBEE0`, `0x00503EC0` | 14 | 14 | fits, exact-width `>=` boundary, mid-word, `maxWidth=0`, `"..."` append |
  | `map_to_unicode` | `0x00527A50` | 14 | 14 | `< 0x20` passthrough, mapped ISO 8859-1 hits, `0x7F..0x9F` gaps → `-1`, `>= 0x100` → `-1` |
  | **Total** | | **472** | **472** | **0 mismatches** |

- **Negative controls (`8/8` caught, single-branch perturbations):**
  - `bsearch_fallback0` (`lookup_bsearch`): `8` cases diverged (confirms glyph `31` `+0x1B2` fallback vs glyph `0`).
  - `width_n_no_bound` (`width_n`): `2` cases diverged (confirms strict `i + 3 < nChars` guard).
  - `width_n_all_colors` (`width_n`): `2` cases diverged (confirms `ÿc7..ÿc<` are not skipped by `FONT_GetTextWidthN`).
  - `width_dc6_W` (`width_n`): `1` case diverged (confirms `tbl.width = 16` wins over `dc6.width = 14` on `font16` `'W'`).
  - `ignore_m_escape` (`text_width`): `4` cases diverged (confirms `ÿm` / `ÿM` adds glyph `'m'` width).
  - `unsigned_color_clamp` (`draw_color`): `4` cases diverged (confirms signed `jl 0xD` lets negative colour indices pass through).
  - `wb_latin_only` (`word_break`): `1` case diverged (confirms JPN/SIN/CHI CJK break branch).
  - `trunc_gt` (`trunc_width`): `2` cases diverged (confirms `>=` rather than `>` boundary).
- **Branches not reached by emulation (stay `[I]`):** `FONT_Init` / `FONT_SetFont` file/heap loading (`FILE_LoadWhole`, DC6 loader, `GetTickCount` LRU eviction), `FONT_DrawTextClipped` / `FONT_DrawTextNoColor`, multi-line continuation of `FONT_WrapText` past the first `FOG_Alloc` boundary (including the `start <= len` trailing-empty-line iteration), and the 2D/3D renderer `DrawFont` bodies past `0x004F64B0`.
- **Evidence produced:** backs `[C]` claims in [client/0001](0001-fonts-and-text-layout.md) (`run:2026-12-20-fonts-emu`).

## run:2026-12-20-cof-palette-emu

- **Question:** Do `Game.exe`'s own unmodified COF direction-remap (`0x00600E20`), low-dir snap (`0x00600CB0`), direction-major COF layer-order pointer (`0x004DB110`), item colour-shift map/code functions (`0x00600C20`, `0x0062A250`, `0x005038D0`), and monster `palshift.dat`/`randtransforms.dat`/`greenblood` selector and boss roll (`0x00477530`, `0x00477620`) match our Python models bit-for-bit, including fatal-assert guards and negative controls?
- **Setup:**
  - Pinned `workspace/install/app/game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`).
  - Ghidra headless p-code emulator (`tools/ghidra.sh emuboundary`, `EmuBoundary.java`, `-Xmx3G`, project copy `workspace/ghidra-r78p2a`).
  - Harness & independent models: `tools/cof_palette_emu.py` (seed `7820`).
  - Declared memory spec: `workspace/logs/r78p2a/mem.spec` (exact `.rdata`/`.text` tables `0x006E55A0..0x006E5DA0`, `0x006E5DA0..0x006E5DD0`, `0x00477608..0x00477618` loaded `const`, synthetic `MonStats`/`MonStats2`/`PalShiftIndex`/`DataTables` for `0x00477530`, `observe 0x00408090` for fatal assertions).
  - Kept outputs and hashes: `workspace/logs/r78p2a/{cases.txt,check.txt,dir_remap.bin,dir_snap.bin,emu.out,mem.spec,meta.json,mon_palshift_jt.bin,monstats.bin,monstats2.bin,palshift_idx.bin}`, verified with `(cd workspace/logs/r78p2a && sha256sum -c manifest.sha256)` (`11/11 OK`). Development run before declaring the 16-byte switch table at `0x00477608` is kept untouched in `workspace/logs/r78p2a/dev/`.
- **Procedure:**
  1. `python3 -I tools/cof_palette_emu.py generate --out-dir workspace/logs/r78p2a`
  2. `GHIDRA_HEADLESS_MAXMEM=3G GHIDRA_PROJ_DIR=/home/igor/Work/recompilcation-project/workspace/ghidra-r78p2a tools/ghidra.sh emuboundary workspace/logs/r78p2a/cases.txt workspace/logs/r78p2a/mem.spec > workspace/logs/r78p2a/emu.out`
  3. `python3 -I tools/cof_palette_emu.py check --out-dir workspace/logs/r78p2a`
  4. `(cd workspace/logs/r78p2a && sha256sum -c manifest.sha256)`
- **Observed** (copied from `workspace/logs/r78p2a/check.txt`):
  ```text
  total_cases=1417 checked=1417 mismatches=0
  untraced_reads=0 untraced_writes=0
    family=dir_remap        cases= 452 neg_assert=4 mismatches=0
    family=dir_snap         cases=  52 neg_assert=2 mismatches=0
    family=cof_order        cases=  25 neg_assert=0 mismatches=0
    family=item_get_shift   cases= 253 neg_assert=0 mismatches=0
    family=item_pack_code   cases= 230 neg_assert=0 mismatches=0
    family=item_from_code   cases= 256 neg_assert=0 mismatches=0
    family=mon_palshift     cases=  84 neg_assert=2 mismatches=0
    family=mon_rand_pick    cases=  65 neg_assert=0 mismatches=0
    mon_rand_pick_range=[9..38] distinct=30/30 outcomes_ge_30=18/64
  negative_controls:
    mutation=dir_no_round       mismatches=160 (PASS)
    mutation=cof_frame_major    mismatches=19 (PASS)
    mutation=item_allow_3_4     mismatches=84 (PASS)
    mutation=item_no_wrap8      mismatches=21 (PASS)
    mutation=mon_allow_01       mismatches=6 (PASS)
    mutation=mon_no_greenblood  mismatches=7 (PASS)
    mutation=mon_plus_8         mismatches=64 (PASS)
  ```
- **Conclusion:** Upgrades the I/O maps of `fn:sub_00600E20_DirRemap@0x00600E20`, `fn:sub_00600CB0_DirSnap@0x00600CB0`, `fn:sub_004DB110_CofOrderPtr@0x004DB110`, `fn:ITEMGFX_GetShiftMap@0x00600C20`, `fn:ITEMGFX_PackShiftCode@0x0062A250`, `fn:ITEMGFX_ShiftMapFromCode@0x005038D0`, `fn:sub_00477530_MonPalShiftGet@0x00477530`, and `fn:sub_00477620_MonRandTransformPick@0x00477620` to `[C]` (`run:2026-12-20-cof-palette-emu`, ADR-0015 over declared inputs/memory; caller wiring and live game state remain `[I]` until Plan 0078 Phase 3) in [0002-cof-compositing-and-palettes.md](0002-cof-compositing-and-palettes.md). Per review rule 14, ADR-0015 scratch emulation does not raise `re/symbols.csv` confidence rows.

## run:2026-12-20-clt-effects-emu

- **Question:** (plan 0078 Phase 2c) Do `Game.exe`'s own unmodified client-local unit ID allocator (`0x00466730`), unit hash-table inserter (`0x00463A50`), client skill/missile dispatchers (`0x004C6680`, `0x004D2C70`, `0x004D2D70`), missile light flicker (`0x004CD1C0`), and representative `Clt*` handlers (`0x004F23E0`, `0x004CFC80`, `0x004CF640`) match independent Python models bit-for-bit under Ghidra's p-code emulator ([ADR-0015](../../adrs/0015-emulated-reproduction.md), [ADR-0021](../../adrs/0021-observed-boundaries-in-emulation.md)), with `0` untraced reads/writes and single-branch negative controls?
- **Setup:**
  - Pinned `workspace/install/app/game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`).
  - Ghidra headless p-code emulator (`tools/ghidra.sh emuboundary`, `EmuBoundary.java`, `GHIDRA_HEADLESS_MAXMEM=3G`, project copy `workspace/ghidra-r78p2c`). No code is patched or stubbed; downstream boundaries outside each I/O map are declared with `observe`.
  - Harness & independent models: `tools/clt_effects_emu.py` (`f8062554…0ea`, seed `7823`).
  - Declared memory spec: `workspace/logs/r78p2c/emu/mem.spec` (`66a6e0b3…94`) loads exact `.rdata`/`.data` dispatch tables and constants (`0x00727BA8..0x00727DB4`, `0x0072A34C`, `0x0072A398..0x0072A504`, `0x0072A504..0x0072A64C`, `0x006CE268..0x006CE2E8`, `0x006DAFC8..0x006DB044`) `const`, synthetic `DataTables` / `Skills` / `Missiles` / unit / path / light / statlist buffers, and zeroed `g_ClientLocalUnitHash` (`0x007A5270`) and `g_ClientServerUnitHash` (`0x007A5E70`).
  - Kept outputs and hashes: `workspace/logs/r78p2c/manifest.sha256` (`17/17 OK` via `(cd workspace/logs/r78p2c && sha256sum -c manifest.sha256)`), covering `emu/{cases.txt,check.txt,mem.spec,meta.json,trace.out,*.bin}` and the binary-wide RNG reachability dump `rng_callgraph.txt` (`18af154b…2a`).
- **Procedure:**
  1. `python3 -I tools/clt_effects_emu.py generate workspace/logs/r78p2c/emu`
  2. `GHIDRA_HEADLESS_MAXMEM=3G GHIDRA_PROJ_DIR=/home/igor/Work/recompilcation-project/workspace/ghidra-r78p2c tools/ghidra.sh emuboundary workspace/logs/r78p2c/emu/cases.txt workspace/logs/r78p2c/emu/mem.spec > workspace/logs/r78p2c/emu/trace.out`
  3. `python3 -I tools/clt_effects_emu.py check workspace/logs/r78p2c/emu`
  4. `(cd workspace/logs/r78p2c && sha256sum -c manifest.sha256)`
- **Observed** (copied from `workspace/logs/r78p2c/emu/check.txt`, `52fa083f…cd1`):
  ```text
  run:2026-12-20-clt-effects-emu  total=104  passed=104  mismatches=0
  untraced_reads=0  untraced_writes=0

  Per-family results:
    unit_create_local       10 /  10
    hash_insert             10 /  10
    clt_skill_do            13 /  13
    clt_missile_do           8 /   8
    clt_missile_hit          7 /   7
    flicker                 16 /  16
    skill_st07              10 /  10
    miss_hit19              17 /  17
    miss_hit14              13 /  13

  Negative controls (must fail >= 1 case each):
    unit_create_local: omit -1->0 wrap                      fails= 2  [OK]
    hash_insert: ignore bit-21 local partition              fails= 6  [OK]
    clt_skill_do: ItemCltEffect >= 1 instead of > 1         fails= 1  [OK]
    clt_missile_do: ignore Town bit (+0x05 bit 2)           fails= 1  [OK]
    clt_missile_hit: ignore bit-21 local remove split       fails= 4  [OK]
    flicker: mask 0x100 instead of 0x300                    fails= 1  [OK]
    skill_st07: invert hasState return                      fails= 6  [OK]
    miss_hit19: exclusive upper bound (sub2 - sub1)         fails= 9  [OK]
    miss_hit14: 1 LCG step instead of 2                     fails=12  [OK]
  ```
- **Conclusion:** Upgrades the I/O maps (up to their declared observed boundaries, or to `ret` for `0x00463A50` and `0x004F23E0`) of `fn:sub_00466730_ClientUnitCreateLocal@0x00466730`, `fn:sub_00463A50_ClientUnitHashInsert@0x00463A50`, `fn:sub_004C6680_CltSkillDo@0x004C6680`, `fn:sub_004D2C70_CltMissileDo@0x004D2C70`, `fn:sub_004D2D70_CltMissileHit@0x004D2D70`, `fn:sub_004CD1C0_ClientMissileFlicker@0x004CD1C0`, `fn:sub_004F23E0_CltSkillSt07Cloak@0x004F23E0`, `fn:sub_004CFC80_CltMissHit19Blizzard@0x004CFC80`, and `fn:sub_004CF640_CltMissHit14FreezingArrow@0x004CF640` to `[C]` (`run:2026-12-20-clt-effects-emu`, ADR-0015 / ADR-0021) in [0004-clt-skills-dispatch-and-start.md](0004-clt-skills-dispatch-and-start.md) and [0006-clt-missile-do-and-hit.md](0006-clt-missile-do-and-hit.md). Caller wiring, post-boundary effects, and live runtime behaviour stay `[I]`. Per review rule 14, ADR-0015 scratch emulation does not raise `re/symbols.csv` confidence above `I`.
