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

## run:2026-12-20-renderer-emu

- **Question:** (plan 0079 Phase 2) Do `Game.exe`'s own unmodified isometric projection and inverse screen-to-world pick helpers (`0x00643260`, `0x00643290`, `0x00643310`, `0x00643340`, `0x006433C0`, `0x00643470`, `0x00643510`, `0x0045AFF0`), Direct3D perspective table builder and fixed-point warp (`0x006B97D0`, `0x006B9860`), per-room unit draw-list sorter (`0x0064C0C0`), floor tile material classifier (`0x004CAD60`), wall cutaway predicate (`0x004DD060`), and subtile light-grid octagonal distance, accumulation, circle stamp and sampler (`0x00474080`, `0x004747C0`, `0x004748D0`, `0x00475AA0`) match the independent Python models in `tools/renderer_model.py` bit for bit under Ghidra's p-code emulator ([ADR-0015](../../adrs/0015-emulated-reproduction.md))?
- **Setup:**
  - Pinned `workspace/install/app/game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`).
  - Ghidra headless p-code emulator (`tools/ghidra.sh emuboundary`, `EmuBoundary.java`, `GHIDRA_HEADLESS_MAXMEM=3G`, project copy `workspace/ghidra-r79p2`). No code is patched or stubbed; fatal asserts `0x00408090` and `0x00681E09` are guarded.
  - Harness & independent models: `tools/renderer_model.py` (`sha256: 5c589d480b5f33e3bbfc1949e9236724d3a27417b894e89115559204e4ecf6b6`, seed `7920`).
  - Declared memory spec: `workspace/logs/r79p2/mem.spec` (`2c52b6e6…46c64`):
    - Static `.data` globals verified `0`-writer in the binary (`g_UseRgbLight@0x00712B8C = 1`, `g_WallCutawayRegionMode@0x0072A968 = 1`).
    - Pre-computed `256`-entry `65536 // k` reciprocal table `g_LightRecip@0x007B0A68` (`workspace/logs/r79p2/light_recip.bin`, `8d216a17…36a150`, identical to `sub_00475B40_LightSystemInit@0x00475B40`).
    - Explicit per-case input globals (`g_ScreenWidth@0x0071146C`, `0x007C9138..0x007C913C`, `g_PerspectiveUser@0x0072DA48`, `g_PerspectiveLevel@0x0072DA4C`, `g_CamY@0x007A5208`, `g_CamX@0x007A520C`, `g_PanelShiftX@0x007A5214`, `g_ClientPlayer@0x007A6A70`, `g_PlayerTileX..g_PlayerTileY@0x007C8A08..0x007C8A10`, `g_LightMinX@0x007B0A54` and `0x007B0A58..0x007B0A60`, `g_LightGrid@0x007B0E68`, `g_D3dPerspRecipZ@0x00981748` and `0x00981740..0x00981744`, `0x00989748`).
  - Kept outputs and hashes: `workspace/logs/r79p2/{cases.txt,check.txt,emu.out,light_recip.bin,mem.spec,meta.json}`, verified with `(cd workspace/logs/r79p2 && sha256sum -c manifest.sha256)` (`6/6 OK`). The initial development run (which discovered the single-pass sort bug in `sub_0064C0C0_RoomUnitsSortByIsoY@0x0064C0C0` and fixed decimal byte lengths in `EmuBoundary.java` dump commands) is archived untouched under `workspace/logs/r79p2/dev/`.
- **Procedure:**
  1. `python3 -I tools/renderer_model.py generate --out-dir workspace/logs/r79p2`
  2. `GHIDRA_HEADLESS_MAXMEM=3G GHIDRA_PROJ_DIR=/home/igor/Work/recompilcation-project/workspace/ghidra-r79p2 tools/ghidra.sh emuboundary workspace/logs/r79p2/cases.txt workspace/logs/r79p2/mem.spec > workspace/logs/r79p2/emu.out`
  3. `python3 -I tools/renderer_model.py check --out-dir workspace/logs/r79p2 | tee workspace/logs/r79p2/check.txt`
  4. `(cd workspace/logs/r79p2 && sha256sum -c manifest.sha256)`
- **Observed** (copied from `workspace/logs/r79p2/check.txt`, `27c49e97…97f3`):
  ```text
  total_cases=386 checked=386 mismatches=0
  untraced_reads=0 untraced_writes=0
    family=d3d_persp_init         cases=  1 mismatches=0
    family=d3d_persp_project      cases= 25 mismatches=0
    family=floor_tile_material    cases= 33 mismatches=0
    family=iso_px_to_macro        cases= 40 mismatches=0
    family=iso_px_to_subtile      cases= 24 mismatches=0
    family=light_apply_circle     cases=  8 mismatches=0
    family=light_grid_accum       cases= 30 mismatches=0
    family=light_grid_sample      cases=  6 mismatches=0
    family=light_oct_dist         cases= 40 mismatches=0
    family=macro_to_iso_px        cases= 20 mismatches=0
    family=room_corner_to_iso     cases=  6 mismatches=0
    family=room_units_sort        cases= 25 mismatches=0
    family=screen_to_world_pick   cases= 48 mismatches=0
    family=subtile_to_iso         cases= 25 mismatches=0
    family=subtile_to_iso_off     cases=  6 mismatches=0
    family=subtile_to_iso_px      cases= 25 mismatches=0
    family=wall_cutaway           cases= 24 mismatches=0
  negative_controls:
    mutation=iso_macro_floor_div      mismatches=  6 (PASS)
    mutation=pick_skip_persp          mismatches= 15 (PASS)
    mutation=d3d_wrong_cos            mismatches= 16 (PASS)
    mutation=sort_multi_pass          mismatches= 12 (PASS)
    mutation=sort_unstable_tie        mismatches=  6 (PASS)
    mutation=cutaway_le_instead_lt    mismatches=  1 (PASS)
    mutation=material_drop_snow_400   mismatches=  3 (PASS)
    mutation=light_manhattan_dist     mismatches= 39 (PASS)
    mutation=light_unweighted_rgb     mismatches= 29 (PASS)
    mutation=light_no_clamp_i         mismatches= 16 (PASS)
    mutation=light_no_q0_cap          mismatches=  3 (PASS)
  ```
- **Branches not reached by emulation (stay `[I]`):** driver selection and Glide/DirectDraw/Direct3D/GDI vtable blit submission bodies past `data:g_pGfxVtable@0x007C8CC0`, camera lerp/screen-shake/automap integration, multi-room draw-pass orchestration (`sub_00476BC0_WorldDraw`), animated lava frame stepping (`sub_0066D3B0_AnimTileStepRoom`), roof/wall fade `GetTickCount()` timer ramps, `ActClockTables` day/night RGB interpolation, and weather particle simulation (`sub_00473910_WeatherTick`).
- **Conclusion:** Upgrades the I/O maps of `fn:sub_00643260_SubtileToScreen@0x00643260`, `fn:sub_00643290_SubtileToIso@0x00643290`, `fn:sub_00643310_MacroTileToIsoPx@0x00643310`, `fn:sub_00643340_IsoPxToMacroTile@0x00643340`, `fn:sub_006433C0_RoomCornerToIsoPx@0x006433C0`, `fn:sub_00643470_SubtileToIsoOffset@0x00643470`, `fn:sub_00643510_IsoPxToSubtile@0x00643510`, `fn:sub_0045AFF0_ScreenToWorldPick@0x0045AFF0`, `fn:sub_006B97D0_D3dPerspInit@0x006B97D0`, `fn:sub_006B9860_D3dPerspProject@0x006B9860`, `fn:sub_0064C0C0_RoomUnitsSortByIsoY@0x0064C0C0`, `fn:sub_004CAD60_FloorTileMaterial@0x004CAD60`, `fn:sub_004DD060_WallCutawayTest@0x004DD060`, `fn:sub_00474080_LightOctDist@0x00474080`, `fn:sub_004747C0_LightGridAccum@0x004747C0`, `fn:sub_004748D0_LightApplyCircle@0x004748D0`, and `fn:sub_00475AA0_LightGridSample@0x00475AA0` to `[C]` (`run:2026-12-20-renderer-emu`, ADR-0015 over declared inputs/memory; live caller wiring and per-frame runtime state remain `[I]` until Plan 0079 Phase 3) in [0007-isometric-projection-and-draw-order.md](0007-isometric-projection-and-draw-order.md) and [0008-wall-fade-and-lighting.md](0008-wall-fade-and-lighting.md). Per review rule 14, ADR-0015 scratch emulation does not raise `re/symbols.csv` confidence rows.

## run:2026-12-20-audio-emu

- **Date:** 2026-12-20   **Plan:** 0081 (Phase 2)   **Kind:** ADR-0015 / ADR-0021 Ghidra p-code emulation (`re/ghidra_scripts/EmuBoundary.java`)
- **Hypothesis:** A clean-room Python model (`tools/audio_model.py`, sha256 `54e9f26f75694bc3592581f80a5171b413fbd6d399c6651e680e17fd1539ae4c`, seed `8102`) reproduces bit-for-bit across `180` cases (`9` families) the I/O maps of `fn:sub_00482680_SoundGroupPick@0x00482680` (including all `7` overlapping `Group Size` runs in `Sounds.txt`), `fn:sub_004E0590_SoundVariantPick@0x004E0590`, `fn:sub_00482710_SoundBuildPath@0x00482710`, `fn:sub_00516830_Sound3DTo2DPanVol@0x00516830` (up to the CRT `log2` CALLOTHER boundaries `__CIlog@0x00687AC0` / `__CIpow@0x00687C10`), `fn:sub_004B98F0_SoundSetPos@0x004B98F0`, `fn:sub_004DFC20_SoundChannelUpdateSpatial@0x004DFC20` (up to the DirectSound buffer boundary `SoundBufSetVolume@0x005157B0` / `SoundBufSetPan@0x00515890`), `fn:sub_004B9DA0_SoundComparePriority@0x004B9DA0`, `fn:sub_004DFB50_SoundChannelAlloc@0x004DFB50`, and `fn:sub_004E0650_SpeechSoundFromTblKey@0x004E0650`, with `0` mismatches, `0` untraced reads/writes, and `16/16` single-rule negative controls failing as expected.
- **Setup:**
  - Binary: pinned 1.14d `workspace/install/app/game.exe` (sha256 `ab2d14e6…`), Ghidra project copy `workspace/ghidra-r81p2` (`GHIDRA_HEADLESS_MAXMEM=3G`).
  - Declared memory (`workspace/logs/r81p2/mem.spec`, sha256 `37e9237f…dc6c`):
    - Constant image slices from `Game.exe`: `mindist_jt.bin` (`0x004825FC`), `maxdist_jt.bin` (`0x00482664`), `npc_jt.bin` (`0x004E0468`), `speech_pairs.bin` (`0x0072B0E0..0x0072CBE0`, `864` pairs), `rdata_6cc.bin` (`0x006CC000`), `fp_falloff_const.bin` (`0x006CE000`), `crt_fp_const.bin` (`0x006FB000`), and CRT zero flags (`0x00994C88`, `0x0096D6C4`).
    - Runtime tables loaded from `workspace/merged/` / `Game.exe`: `sounds_table.bin` (post-processed `4 699 × 0x8E` B `g_SoundsTable` at `0x10000000`) and `npc_table.bin` (`29 × 0x18` B `g_NpcSpeechTable` at `0x0072AE28`).
    - Explicit per-case inputs: `g_SoundsTable@0x007BC9A0`, `g_SoundsCount@0x007BC9A4`, `g_ClientPlayer@0x007A6A70`, `g_ClientAct@0x007A0634`, `g_SoundMixer@0x007C8C78`, `g_SoundChannels@0x007C8A78`, `g_SoundMenuDuck@0x00727564`, `g_SoundSoloDuck@0x00727568`, `g_SoundMode@0x008817AC`, `g_SoundSfxVol@0x008817B0`, `g_SoundMusicVol@0x008817B4`, `g_Sound3DBias@0x008817B8`, `g_SpeechEnabled@0x0072AE24`, and synthetic player/node/channel buffers at `0x10100000..0x10103000`.
    - ADR-0021 observed boundaries: `0x00408090` (assertion abort for `len >= 80` path test), `0x00515890` (`SoundBufSetPan`), `0x005157B0` (`SoundBufSetVolume`), `0x00515950` (`SoundBufSet3DPos`), `0x005159B0` (`SoundBufGetPos`), `0x00515EE0` (`SoundBufStop`), `0x00687AC0` (`__CIlog`, x87 `FYL2X` CALLOTHER `log2`), `0x00687C10` (`__CIpow`, x87 `FYL2X` CALLOTHER `log2`).
  - Kept outputs and hashes: `workspace/logs/r81p2/{cases.txt,check.txt,crt_fp_const.bin,emu.out,fp_falloff_const.bin,maxdist_jt.bin,mem.spec,meta.json,mindist_jt.bin,npc_jt.bin,npc_table.bin,rdata_6cc.bin,sounds_table.bin,speech_pairs.bin}`, verified with `(cd workspace/logs/r81p2 && sha256sum -c manifest.sha256)` (`14/14 OK`). Earlier development runs (`dev/` which hit the Ghidra x87 `log2` CALLOTHER in `__CIlog`/`__CIpow`, `dev2/` which caught the strict `d < 2.0` vs `<= 2.0` boundary in `Sound3DTo2DPanVol` and added missing jump-table `const` declarations, and `dev3/` which switched the `Solo` ducking test case to a `Solo = 1` row `2961`) are archived untouched under `workspace/logs/r81p2/{dev,dev2,dev3}/`.
- **Procedure:**
  1. `python3 -I tools/audio_model.py generate --out-dir workspace/logs/r81p2`
  2. `GHIDRA_HEADLESS_MAXMEM=3G GHIDRA_PROJ_DIR=/home/igor/Work/recompilcation-project/workspace/ghidra-r81p2 tools/ghidra.sh emuboundary workspace/logs/r81p2/cases.txt workspace/logs/r81p2/mem.spec > workspace/logs/r81p2/emu.out`
  3. `python3 -I tools/audio_model.py check --out-dir workspace/logs/r81p2 | tee workspace/logs/r81p2/check.txt`
  4. `(cd workspace/logs/r81p2 && sha256sum -c manifest.sha256)`
- **Observed** (copied verbatim from `workspace/logs/r81p2/check.txt`, `08cffd4c…62d`):
  ```text
  CHECK audio_emu total=180 ok=180 mismatches=0 untraced_reads=0 untraced_writes=0
    family=group_pick     cases= 72 ok= 72 mismatches=  0
    family=variant_pick   cases= 27 ok= 27 mismatches=  0
    family=build_path     cases= 15 ok= 15 mismatches=  0
    family=pan_vol_2d     cases= 15 ok= 15 mismatches=  0
    family=set_pos        cases=  6 ok=  6 mismatches=  0
    family=spatial_vol    cases= 20 ok= 20 mismatches=  0
    family=prio_cmp       cases= 10 ok= 10 mismatches=  0
    family=chan_alloc     cases=  8 ok=  8 mismatches=  0
    family=speech_tbl     cases=  7 ok=  7 mismatches=  0
  negative_controls:
    mutation=group_no_shrink3     family=group_pick     mismatches= 11 (PASS)
    mutation=group_no_hist        family=group_pick     mismatches= 20 (PASS)
    mutation=var_no_retry         family=variant_pick   mismatches=  1 (PASS)
    mutation=var_tod_swap         family=variant_pick   mismatches=  4 (PASS)
    mutation=path_local_off1      family=build_path     mismatches=  1 (PASS)
    mutation=panvol_cap50         family=pan_vol_2d     mismatches=  2 (PASS)
    mutation=panvol_thr1          family=pan_vol_2d     mismatches=  2 (PASS)
    mutation=panvol_le2           family=pan_vol_2d     mismatches=  1 (PASS)
    mutation=setpos_clamp1500     family=set_pos        mismatches=  4 (PASS)
    mutation=spatial_no_falloff   family=spatial_vol    mismatches= 12 (PASS)
    mutation=spatial_duck_ui      family=spatial_vol    mismatches=  1 (PASS)
    mutation=spatial_duck_solo    family=spatial_vol    mismatches=  1 (PASS)
    mutation=prio_no_dist         family=prio_cmp       mismatches=  2 (PASS)
    mutation=prio_no_time         family=prio_cmp       mismatches=  1 (PASS)
    mutation=alloc_evict_dist     family=chan_alloc     mismatches=  1 (PASS)
    mutation=speech_ignore_en     family=speech_tbl     mismatches=  1 (PASS)
  controls_passed=16/16
  ```
- **Branches not reached by emulation (stay `[I]`):** DirectSound/EAX buffer bodies past `0x005157B0` / `0x00515890` / `0x00515950`, post-`__CIlog`/`__CIpow` 2D rolloff & pan tail of `fn:sub_00516830_Sound3DTo2DPanVol@0x00516830` (ADR-0021 boundary), `SoundTablesLoad` text parser, `SoundPlay` / `SoundListTick` lifecycle and local-player `Priority + 80` wrap, `MonSounds` triggers, `SoundEnvTick` / `MusicTick` state machines, and Bink `.bik` dispatch.
- **Conclusion:** Upgrades the I/O maps of `fn:sub_00482680_SoundGroupPick@0x00482680`, `fn:sub_004E0590_SoundVariantPick@0x004E0590`, `fn:sub_00482710_SoundBuildPath@0x00482710`, `fn:sub_004B98F0_SoundSetPos@0x004B98F0`, `fn:sub_004B9DA0_SoundComparePriority@0x004B9DA0`, `fn:sub_004DFB50_SoundChannelAlloc@0x004DFB50`, `fn:sub_004E0650_SpeechSoundFromTblKey@0x004E0650`, and (to their declared ADR-0021 observed boundaries) `fn:sub_004DFC20_SoundChannelUpdateSpatial@0x004DFC20` and `fn:sub_00516830_Sound3DTo2DPanVol@0x00516830` to `[C]` (`run:2026-12-20-audio-emu`, ADR-0015/0021 over declared inputs/memory; live caller wiring and post-boundary pan/rolloff remain `[I]` until Plan 0081 Phase 3) in [0013-sound-engine-and-spatial.md](0013-sound-engine-and-spatial.md) and [0014-monsounds-music-and-speech.md](0014-monsounds-music-and-speech.md). Per review rule 14, ADR-0015 scratch emulation does not raise `re/symbols.csv` confidence rows.

## run:2026-12-20-client-visuals

- **Question:** (plan 0078 Phase 3) In live single-player `Game.exe` sessions on the wine harness, do COF bundle vs loose `.cof` fallback (including players and Act V `cmncof_a6.d2`), direction remap/snap, COF layer-order walks, `.pl2` sub-table loads, item colour-shift maps, monster `palshift.dat`/`randtransforms.dat` & `ClientMonCreate` `idx >= 30 -> 2` clamp, overlay attachment/`PreDraw`/`OverlayCelFrames` vs `Overlay.Frames`/mode-6 `LoopWaitTime`/mode-8 50-tick rotation, and `Clt*` skill/missile dispatch & bit-21 local missile hash isolation match independent Python models with `0` mismatches?
- **Setup:**
  - Pinned `workspace/install/app/game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`) under wine on **slot 1** (`:8`, `workspace/wineprefix-1`), single-player Normal difficulty, fresh process per session (`stage=hr.NO_SHARING`, `MemoryMax=4G`).
  - **Logger (strictly read-only, zero memory/register writes, ADR-0003):** `tools/gdb/client-visuals.gdb` (`6410e67a9915…d45afc`) sourcing `tools/gdb/pilot.py` and `tools/gdb/client-visuals.py` (`782334cbbdc5…76dd81`; sessions `sor-a1`, `sor-a5`, `sor-a3` logged at rev 3, `bar-ov` and `sor-eldritch` at rev 4 after fixing `OVROT` entry argument registers `EAX`/`[esp+4]`).
  - **Runner & checker:** `tools/client_visuals_sessions.py` (`c773c8f791b7…52ee33`, built on `tools/harness_runner.py`), `tools/client_visuals_check.py` (`48b60132a463…bb230b`), and `tools/test_client_visuals_check.py` (`5/5 OK`).
  - **Characters (stock affixes/items, `tools/d2s.py build`):**
    - `CltVisSor.d2s` from `tools/d2s_recipes/cltvis-sor.json` (lv 80 Expansion Sorceress on `smpsor-l50.d2s`; coloured uniques `Harlequin Crest`, `Skin of the Vipermagi`, `Eschuta's temper`, `Lidless Wall`, `Ribcracker` on swap, `Rattlecage`/`Goldskin` + `tsc` in inventory; Teleport, Nova, Energy Shield, Shiver Armor, Thunder Storm, Blizzard, Glacial Spike, Fire Ball, Frozen Orb, Fire Wall on swap).
    - `CltVisBar.d2s` from `tools/d2s_recipes/cltvis-bar.json` (lv 80 Expansion Barbarian on `smpbar.d2s`; ethereal `Bloodletter` + ethereal `Steelclash`, dual-wield `Bloodletter`+`Ginther's Rift` on swap; Shout, Battle Orders, Battle Command, Battle Cry, Whirlwind, War Cry).
  - **Kept sessions (`5` logs, `0` failures):**
    - `r78p3-s1-78101-sor-a1.log` (seed `78101`, `CltVisSor`): Act IV town weapon swap (`1hs` ↔ `stf`), inventory shift inspect, scroll drop (`itemgleam` mode 6 `4 000 ms` cycle), Act I Cold Plains spells/overlays + explore.
    - `r78p3-s1-78102-sor-a5.log` (seed `78102`, `CltVisSor`): Act IV → Act V Frigid Highlands (`cmncof_a6.d2` vs loose `.cof` fallback + expansion monsters).
    - `r78p3-s1-78103-sor-a3.log` (seed `78103`, `CltVisSor`): Act IV → Act III Travincal (`act3/pal.pl2`, `cmncof_a3.d2`, random bosses hitting `>= 30 -> 2` clamp).
    - `r78p3-s1-78104-bar-ov.log` (seed `78104`, `CltVisBar`): Act IV town ethereal RH/SH (`draw_mode = 1/2`) ↔ dual-wield (`1ss`) swap → Cold Plains Shout/Battle Orders/Battle Command mode-9/mode-8 50-tick `OverlayRotateState` rotation + Battle Cry (`OV[149]`) + Whirlwind (`st[31]`/`do[45]`) + War Cry.
    - `r78p3-s1-78105-sor-eldritch.log` (seed `78105`, `CltVisSor`): Act IV → Act V Frigid Highlands north hop to Eldritch pack (`Glacial Spike` `CltMissHit14FreezingArrow` + `Fire Ball` `CltMissHit01Explode` + `Blizzard`).
  - **Artefacts:** `workspace/logs/r78p3/manifest.sha256` (`13` files, `13/13 OK` via `(cd workspace/logs/r78p3 && sha256sum -c manifest.sha256)`), including `check.txt` (`613b61f4c693…3132a`), the `5` kept `.log` files, `5` `.marks.tsv` files, and `2` `.status.json` files. Earlier smoke/dev logs (including rev-1/2/3/4 smokes and the rev-3 `bar-ov` run before fixing `OVROT` args) are kept untouched in `workspace/logs/r78p3/dev/`.
- **Procedure:**
  1. `python3 -I tools/client_visuals_sessions.py run --slot 1` (plus `run-r4 --slot 1` after rev-4 `OVROT` arg fix)
  2. `python3 -I tools/slots.py stop 1 && python3 -I tools/saves.py --slot 1 restore r78p3`
  3. `python3 -I tools/client_visuals_check.py workspace/logs/r78p3/r78p3-s1-*.log | tee workspace/logs/r78p3/check.txt`
  4. `(cd workspace/logs/r78p3 && sha256sum -c manifest.sha256)`
- **Observed** (copied verbatim from `workspace/logs/r78p3/check.txt`, `613b61f4…132a`):
  ```text
  CHECK client_visuals logs=5 total=23179 ok=23179 mismatches=0 logerrs=0 controls=11/11
  Per-family checks:
    clt_hit01_expl        :      2 checked,    0 mismatches
    clt_hit14_freez       :      4 checked,    0 mismatches
    clt_hit19_blizz       :     61 checked,    0 mismatches
    clt_missile_do        :    838 checked,    0 mismatches
    clt_missile_hit       :     87 checked,    0 mismatches
    clt_skill_do          :     19 checked,    0 mismatches
    clt_skill_st          :      4 checked,    0 mismatches
    clt_state_act         :    385 checked,    0 mismatches
    cof_bundle            :     15 checked,    0 mismatches
    cof_load              :   1338 checked,    0 mismatches
    cof_order             :   1200 checked,    0 mismatches
    composite_draw        :   1444 checked,    0 mismatches
    dir_remap             :   1200 checked,    0 mismatches
    dir_snap              :    290 checked,    0 mismatches
    item_get_shift        :    218 checked,    0 mismatches
    item_pack_code        :    211 checked,    0 mismatches
    mon_create_pal        :    211 checked,    0 mismatches
    mon_palshift_get      :     16 checked,    0 mismatches
    mon_rand_pick         :      7 checked,    0 mismatches
    ov_cel_frames         :    108 checked,    0 mismatches
    ov_create             :    108 checked,    0 mismatches
    ov_draw               :   4696 checked,    0 mismatches
    ov_rotate             :      4 checked,    0 mismatches
    ov_tick               :   6542 checked,    0 mismatches
    pl2_load              :     50 checked,    0 mismatches
    unit_create_local     :   1300 checked,    0 mismatches
    unit_hash_insert      :   1953 checked,    0 mismatches
    unit_remove_local     :    868 checked,    0 mismatches
  Coverage highlights:
    acts_cof_bundles : [0, 2, 3, 4]
    pl2_palettes     : ['act1', 'act3', 'act4', 'act5', 'fechar', 'loading', 'sky']
    cofl_breakdown   : {('act1_bundle_hit', 'hit'): 743, ('act3_bundle_hit', 'hit'): 187, ('act4_bundle_hit', 'hit'): 205, ('act4_loose_fallback', 'loose'): 10, ('act5_bundle_hit', 'hit'): 1, ('act5_loose_fallback', 'hit'): 67, ('act5_loose_fallback', 'loose'): 66, ('player', 'hit'): 4, ('player', 'loose'): 55}
    cdraw_highlights : {'eth_shield_dm2': 159, 'eth_weapon_dm1': 179, 'plr_wc:1hs': 2772, 'plr_wc:1ss': 32, 'plr_wc:2hs': 8, 'plr_wc:hth': 8917, 'plr_wc:stf': 120, 'post_after_layers': 1056, 'post_ov': 2655, 'pre_before_layers': 326, 'pre_ov': 326}
    mcrp_clamp_ge30  : total=3 (boss=3, superunique=0)
    mpsg_breakdown   : total=16 palshift=5 rand=0 null=11
    ovcf_separating  : 21/108 (ov_ids=[33, 57, 58, 66, 68, 81, 149])
    cuhi_partition   : local(bit21=1)=1366 server(bit21=0)=587
    curm_local_miss  : ok=868 bad=0
    clt_funcs_seen   : st=[(151, 31), (181, 39), (330, 48)] do=[(48, 25), (51, 26), (59, 28), (64, 29), (138, 25), (146, 25), (149, 25), (151, 45), (155, 25), (330, 74)] mdo=6 mhit=5
  Negative controls (must fail >= 1 case each):
    dir_no_round          : fails=  130 [PASS]
    cof_frame_major       : fails=  328 [PASS]
    mon_plus_8            : fails=    7 [PASS]
    no_clamp_30           : fails=    3 [PASS]
    use_tbl_frames        : fails=   21 [PASS]
    ignore_bit21          : fails= 1366 [PASS]
    blizz_excl_upper      : fails=   37 [PASS]
    freez_1_step          : fails=    4 [PASS]
    ov_rot_reverse        : fails=    4 [PASS]
    item_wrong_col        : fails=  217 [PASS]
    pl2_no_peflags5       : fails=   50 [PASS]
  ```
- **Branches not exercised live (stay `[I]` or ADR-0015 `[C]` only):** `greenblood.dat` (`g_LocalBloodFlag == 0` in the stock English install, including `Overlay.LocalBlood` dead-result quirk), `MonPalShiftGet` `randtransforms.dat` live return (`rand = 0` live, I/O map `[C]` via `run:2026-12-20-cof-palette-emu`), SuperUnique `Utrans >= 30` live clamp (all `3` live clamps were random bosses rolling `33`, `36`, `38`), `necroskeleton`/`necromage` pet alliance (`0`/`1`), `ITEMGFX_ShiftMapFromCode` (`0` live hits after attach, I/O map `[C]` via `run:2026-12-20-cof-palette-emu`), `Pl2HueShiftGet` (`0` live hits), `RleBlit` pixel-level `light+blend` shift drop, `CompositeUnitDraw` `S7`/`S8`/hover-mode-7/stat-181 `fade`, overlay lifecycle modes `0`/`1`/`5`/`7`, `Overlay.1ofN > 1`, `ClientMissileFlicker` (`0` live hits, I/O map `[C]` via `run:2026-12-20-clt-effects-emu`), and unexercised `Clt*` skill/missile table entries beyond the `3` `cltstfunc`, `7` `g_CltSkillDoFuncs`, `6` `pCltDoFunc`, and `5` `pCltHitFunc` handlers logged above.
- **Conclusion:** Live corroboration (`run:2026-12-20-client-visuals`, `23 179/23 179`, `0` mismatches, `11/11` negative controls) resolves Plan 0078 Open Question #1 (player COFs and Act V unbundled COFs fall back cleanly to loose `.cof` reads in `data:g_CharCofCache@0x007A8100` / `data:g_ClientCofCache@0x007A78F0`), raises the live-verified claims in [0002-cof-compositing-and-palettes.md](0002-cof-compositing-and-palettes.md), [0003-overlays.md](0003-overlays.md), [0004-clt-skills-dispatch-and-start.md](0004-clt-skills-dispatch-and-start.md), [0005-clt-skill-do-and-prg.md](0005-clt-skill-do-and-prg.md), and [0006-clt-missile-do-and-hit.md](0006-clt-missile-do-and-hit.md) to `[C]`, and promotes `35` directly live-checked symbols (`30` functions + `5` data globals) `I → C` in `re/symbols.csv`.

## run:2026-12-20-tooltips-automap-emu

- **Date:** 2026-12-20
- **Goal:** Corroborate the Phase 2a (item tooltips, `ItemStatCost` `descpriority`/`dgrp`/stat eval/`UNICODE_Sprintf`/`STAT_ByTimeValue`, `SkillDesc` element/mana/duration/radius/`descline`+`CALC_Eval`/`descatt` dispatch) and Phase 2b (`AutoMap` name parsers, real `3 286`-row `AutoMap.txt` lookup + dedicated RNG, AVL LL/RR/LR/RL rotations, cel-group dedup vs tiebreak, `.ma*` 6-byte serialization, and end-to-end `AutomapTileAdd` with `y += 24`) algorithms in `Game.exe` via ADR-0015 / ADR-0021 Ghidra p-code emulation (`EmuBoundary.java`), paired with independent Python models and single-rule negative mutation controls in `tools/tooltips_model.py`.
- **Binary:** pinned `Game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`).
- **Command:**
  ```sh
  python3 -I tools/tooltips_model.py build workspace/merged workspace/install/app/game.exe workspace/logs/r80p2a
  GHIDRA_HEADLESS_MAXMEM=3G GHIDRA_PROJ_DIR=workspace/ghidra-r80p2a tools/ghidra.sh emuboundary \
    workspace/logs/r80p2a/cases.txt workspace/logs/r80p2a/mem.spec > workspace/logs/r80p2a/emu.out
  python3 -I tools/tooltips_model.py check workspace/merged workspace/logs/r80p2a workspace/logs/r80p2a/emu.out
  ```
- **Artefacts (`workspace/logs/r80p2a/`, `34` hashed files in `manifest.sha256` `sha256: 043a61e9ef7eda40a7cde441daa0d6cbfd0120f75288884bff530b40d037bbdc`, `sha256sum -c` `34/34` OK):**
  - `cases.txt`: `sha256: 778624181b91602fcabbccff707e953a267ecd80b19d506cdc79a462ced19db7`
  - `mem.spec`: `sha256: 92a22bafdf913948b1bd2510f6f9b5d2470e610ea9f5e5f273e2a849c760927c`
  - `meta.json`: `sha256: 7d14a4ba550e891892237c74eeef1f9081a7e3ecf72e539bdd48beef90259fe5`
  - `emu.out`: `sha256: cd6a55a8e5589218856f24d5b235dfd14041a11e4163ad5f4248608bb0d0ff96`
  - `check.txt`: `sha256: b6dc2bcc7d0d01eee7b83a131221034eef58848cab305fadb5cd02d55d54576e`
- **Results:**
  ```text
  CHECK total=203 families=14 mismatches=0 untraced_reads=0 untraced_writes=0
    family descpriority_cmp: 8 cases
    family stat_eval_val: 8 cases
    family dgrp_check: 7 cases
    family item_format_stat_pre: 9 cases
    family unicode_sprintf: 8 cases
    family stat_tod_unpack: 6 cases
    family sd_elem_tables: 15 cases
    family sd_mana_line: 9 cases
    family sd_duration_radius: 24 cases
    family sd_descline_dispatch: 17 cases
    family sd_descatt_dispatch: 8 cases
    family am_name_parsers: 60 cases
    family am_cell_find: 12 cases
    family am_avl_and_tile: 12 cases
  NEGATIVE_CONTROLS (14): PASS
    neg descpriority_cmp: 4 caught
    neg stat_eval_val: 1 caught
    neg dgrp_check: 4 caught
    neg item_format_stat_pre: 1 caught
    neg unicode_sprintf: 1 caught
    neg stat_tod_unpack: 6 caught
    neg sd_elem_tables: 2 caught
    neg sd_mana_line: 2 caught
    neg sd_duration_radius: 3 caught
    neg sd_descline_dispatch: 1 caught
    neg sd_descatt_dispatch: 1 caught
    neg am_name_parsers: 1 caught
    neg am_cell_find: 2 caught
    neg am_avl_and_tile: 1 caught
  ```
- **Observed boundaries (ADR-0021; post-boundary code stays `[I]`):** `0x00413A40` (`_vsnprintf` inside `ITEMDESC_FormatStat`), `0x00625480` / `0x00629BB0` (inside `ITEMDESC_EvalStatVal`), `0x00408090` (fatal assert on invalid `AutoMap.txt` names), `0x004E84F0`/`0x004E79E0`/`0x004E7B90`/`0x004E7A90`/`0x004E7C30`/`0x004E7E70`/`0x004E73E0`/`0x004E7430` and `call [wsprintfA]` sites `0x004E8321`/`0x004E8340`/`0x004E845F`/`0x004E847E` (inside `SkillDesc` helpers & `SKILLDESC_FormatDescLine`), and `g_DescattFuncs[1..5]` entries `0x004E9000`/`0x004E9510`/`0x004E9590`/`0x004E95C0`/`0x004E9040` (inside `SKILLDESC_CharScreenGetAR`).
- **Branches not reached by emulation (stay `[I]`):** post-`_vsnprintf` `descfunc 1..28` formatting arms (`0x004E4ED7..0x004E599F`), full multi-line item/skill tooltip concatenation (`0x0048DD90`, `0x004EEF00`, `0x004EF410`, `0x004EF990`), `descdam` `1..24` and `descatt` `1..5` handler bodies, `.map`/`.ma*` Win32 file I/O (`0x00457F40`, `0x00458200`, `0x004584C0`, `0x00458750`), per-tick reveal polling (`0x00459020`), and live automap drawing (`0x00459440`, `0x00459BC0`, `0x0045AD60`).
- **Conclusion:** Upgrades the I/O maps of `fn:ITEMSTATCOST_DescPriorityCmp@0x006379D0`, `fn:ITEMDESC_EvalStatVal@0x004E4C50`, `fn:ITEMDESC_CheckDescGroup@0x004E4CE0`, `fn:ITEMDESC_FormatStat@0x004E4D80` (up to `0x00413A40`), `fn:UNICODE_Sprintf@0x005269D0`, `fn:STAT_ByTimeValue@0x0065CA30`, `fn:SKILLDESC_GetElemStrId@0x004E6F60`, `fn:SKILLDESC_GetElemColor@0x004E6FB0`, `fn:SKILLDESC_FormatManaLine@0x004E85C0` (up to helper boundaries), `fn:SKILLDESC_FormatDuration@0x004EDB30` (up to `0x004E73E0`/`0x004E7430`), `fn:SKILLDESC_FormatRadiusFull@0x004E82A0` & `fn:SKILLDESC_FormatRadiusHalf@0x004E83E0` (up to `wsprintfA`), `fn:SKILLDESC_FormatDescLine@0x004EDEA0` (`CALC_Eval` + switch dispatch), `fn:SKILLDESC_CharScreenGetAR@0x004EDA80` (`descatt 1..5` dispatch), `fn:AUTOMAP_ParseLevelName@0x0061FC10`, `fn:AUTOMAP_ParseTileName@0x0061FC80`, `fn:sub_0061FFF0_AutomapCellFind@0x0061FFF0`, `fn:AUTOMAP_InsertCell@0x00457B00`, `fn:AUTOMAP_MeasureUnsaved@0x00458440`, `fn:AUTOMAP_SerializeUnsaved@0x00458470`, and `fn:sub_00457CF0_AutomapTileAdd@0x00457CF0` to `[C]` (`run:2026-12-20-tooltips-automap-emu`, ADR-0015 over declared inputs/memory) in [0009-item-and-skill-tooltips.md](0009-item-and-skill-tooltips.md) and [0010-automap.md](0010-automap.md). Per review rule 14, ADR-0015 scratch emulation does not raise `re/symbols.csv` confidence rows.

## run:2026-12-20-renderer-live

- **Question:** (plan 0079 Phase 3) On a live single-player `Game.exe` client under `-w` (GDI, `800×600`), do the active graphics backend, viewport/panel shifts (`0..3`, incl. `WorldDraw` skip on mode `3`), camera centering, orthographic world↔screen projections and picks, 8-pass `WorldDraw` order and `DrawGrid` macro-tile binning, Pass-5 diagonal scan and single-pass `RoomUnitsSortByIsoY`, indoor preset Pop roof/wall 2D snaps (`0x400`), `WallCutawayTest` (`0xFF ↔ 0x80`), `FloorTileMaterial` (incl. Act V snow `0x400 → 5`), `UnitStatLightRadius` (`13 + stat89`), ambient light hierarchy (`Levels` vs `ActClockTables`), and `48×48` subtile `g_LightGrid` accumulation/circle-stamp/sampling match `tools/renderer_model.py check-live` with `0` mismatches?
- **Setup:**
  - Pinned `workspace/runtime/game/game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`) under wine on harness **slot 2** (`:9`, `workspace/wineprefix-2`, `-w -ns`).
  - **Tools:** read-only gdb logger `tools/gdb/client-renderer.gdb` (`b4bf5497…0dd56`) + `tools/gdb/client-renderer.py` (`c612469d…1e0ca`, zero memory/register writes per [ADR-0003](../../adrs/0003-runtime-experiments.md)), runner `tools/r79p3_sessions.py` (`97c39e5a…2d9d`, on `tools/harness_runner.py`, `stage=NO_SHARING`), checker `tools/renderer_model.py` (`5a6d8df1…577c`, `check-live` subcommand).
  - **Characters:** built with `tools/d2s.py build` from `tools/d2s_recipes/specnova.json` on `workspace/samples/d2s-owner/smpsor-l50.d2s` (wearing `Lidless Wall`, `item_lightradius = +1`), spawning directly in Acts I/II/IV/V via difficulty byte `0x80 | act` (`SpecAct1.d2s`, `SpecAct2.d2s`, `SpecNova.d2s`, `SpecAct5.d2s`).
  - **Seven kept sessions (one fresh process per case, 7 levels `[1, 35, 40, 103, 109, 111, 117]`):**
    1. `r79p3-s2-7931-act4_panels.log` (Act IV Town `103`, `800×600`, panel modes `0→1→0→2→3→0` + `PM3` skip + clicks)
    2. `r79p3-s2-5501-act1_town.log` (Act I Rogue Encampment `1`, outdoor `ActClockTables` ambient + walks)
    3. `r79p3-s2-7933-act2_pops.log` (Act II Lut Gholein `40`, walk into & out of Atma's Tavern `main=8` orientation-15 roof Pop building)
    4. `r79p3-s2-5501-act1_catacombs_lem.log` (WP `1,9` `--wp-at 4884,5629` → Act I Catacombs Level 2 `35` dark indoor dungeon + Nova explore; note `--game-args="-lem"` tested `FILEIO/LOWEND` at `cfg+0x205`, leaving `g_LowQualityFlag = 0`)
    5. `r79p3-s2-7935-act5_pops.log` (Act V Harrogath `109`, walk into & out of `townWest.ds1` `main=12` Pop building)
    6. `r79p3-s2-5501-act5_frigid.log` (WP `5,2` → Act V Frigid Highlands `111`, outdoor Act V daylight clock + walks)
    7. `r79p3-s2-5501-act5_tundra.log` (WP `5,7` → Act V Frozen Tundra `117`, `snow.dt1` `flags16 = 0x0400 → 5` live footstep)
  - **Kept artefacts & manifest:** `workspace/logs/r79p3/{check-live.txt,r79p3-s2-*.log,r79p3-s2-*.marks.tsv,r79p3-s2.status.json}`, `16/16` files verified `OK` by `(cd workspace/logs/r79p3 && sha256sum -c manifest.sha256)`. Earlier development/smoke runs (logger v1, batch1/batch2/smoke2/smoke3) are preserved untouched under `workspace/logs/r79p3/dev/`.
- **Procedure:**
  1. `python3 -I tools/r79p3_sessions.py --slot 2`
  2. `python3 -I tools/renderer_model.py check-live --out workspace/logs/r79p3/check-live.txt workspace/logs/r79p3/r79p3-s2-*.log`
  3. `(cd workspace/logs/r79p3 && sha256sum -c manifest.sha256)`
  4. `python3 -I tools/slots.py stop 2 && python3 -I tools/saves.py --slot 2 restore r79p3`
- **Observed** (copied from `workspace/logs/r79p3/check-live.txt`, `sha256: ce3f4c95…eb19`):
  ```text
  logs=7 total_checked=12051 mismatches=0 logerr=0
  coverage: resolutions=[(800, 600)] levels=[1, 35, 40, 103, 109, 111, 117] panel_modes=[0, 1, 2, 3] pop_modes=[0, 1]
    roof_fade: out=64 in=47 | wall_cutaway: ret0=875 ret1=54 | wall_snap: cut_on=91 cut_off=21 pop=52
    sort: unsorted=77 ties=72 | snow_mat_0x400=1
    lighting: amb_clock=1032 amb_level=171 lcircle_cells=32256 (q0_plr=3 q0_mon=0) lsample_paired=575 lsample_unpaired=975
  per_family:
    family=blit_diag_order            checked=   10 mismatches=0
    family=blit_pass_order            checked=   10 mismatches=0
    family=floor_material             checked=  147 mismatches=0
    family=frame_passes               checked=   63 mismatches=0
    family=grid_tile_bin              checked= 3736 mismatches=0
    family=grid_unit_bin              checked= 1630 mismatches=0
    family=light_accum                checked= 1650 mismatches=0
    family=light_ambient_clock        checked= 1032 mismatches=0
    family=light_ambient_level        checked=  171 mismatches=0
    family=light_apply_circle         checked=   14 mismatches=0
    family=light_grid_sample          checked=  575 mismatches=0
    family=light_rebuild_hdr          checked=  146 mismatches=0
    family=light_stat_radius          checked=   49 mismatches=0
    family=panel                      checked=   26 mismatches=0
    family=pick                       checked=  420 mismatches=0
    family=pm3_skip                   checked=    6 mismatches=0
    family=popset                     checked=   30 mismatches=0
    family=proj_iso_px_to_macro       checked=  378 mismatches=0
    family=proj_room_corner_to_iso    checked=  378 mismatches=0
    family=proj_subtile_to_iso        checked=    6 mismatches=0
    family=proj_subtile_to_iso_px     checked=    6 mismatches=0
    family=roof_snap_2d               checked=  111 mismatches=0
    family=room_units_sort            checked=  301 mismatches=0
    family=rstate                     checked=   63 mismatches=0
    family=wall_cutaway               checked=  929 mismatches=0
    family=wall_snap_2d               checked=  164 mismatches=0
  negative_controls:
    mutation=live_cam_no_y16              mismatches=   63 (PASS)
    mutation=live_panel_zero_shift        mismatches=    6 (PASS)
    mutation=live_pick_no_cam             mismatches=  420 (PASS)
    mutation=live_grid_no_wall_ty_sub1    mismatches= 3736 (PASS)
    mutation=live_sort_multi_pass         mismatches=   44 (PASS)
    mutation=live_sort_unstable_tie       mismatches=   61 (PASS)
    mutation=live_cutaway_le_or_same_reg  mismatches=   23 (PASS)
    mutation=live_roof_no_0x400           mismatches=   64 (PASS)
    mutation=live_material_drop_snow_400  mismatches=    1 (PASS)
    mutation=live_lstat_ignore_stat89     mismatches=   28 (PASS)
    mutation=live_amb_ignore_clock        mismatches= 1032 (PASS)
    mutation=live_light_unweighted_rgb    mismatches= 1650 (PASS)
    mutation=live_light_manhattan_dist    mismatches=   14 (PASS)
  ```
- **Refinements discovered by live capture:**
  - `g_CamY` (`data:g_CamY@0x007A5208`, written by `0x0045B440`) equals `UnitGetIsoY(localPlr) − g_ScreenHeight / 2 + 16` (`vcamY − 4`, since `g_ViewHeight = g_ScreenHeight − 40`), whereas `ViewContext.camY` (`+0x28`, written in `0x0044C990`) equals `UnitGetIsoY(localPlr) − (viewBottom − viewTop) / 2` (`63/63` `RSTATE` frames; `live_cam_no_y16` fails `63`).
  - `fn:sub_0045AEA0_ViewportSetPanelMode@0x0045AEA0` passes exact `ViewContext` rects `[0, 0, W, H−40]` (modes `0`, `3`), `[−W/4, 0, W−W/4, H−40]` (mode `1`), and `[+W/4, 0, W+W/4, H−40]` (mode `2`), and `fn:sub_0044C990_ClientRenderFrame@0x0044C990` skips `WorldDraw` at `0x0044CAED` (`cmp eax, 3; je 0x0044CAFD`, `6/6` `PM3`).
  - When Pass 4 (`fn:sub_004DF510_WorldDrawFlatAndShadows@0x004DF510`) executes (`passMask & 8`), `fn:sub_004DEF80_DrawCellWallsFiltered@0x004DEF80` runs its 2D instant alpha snap (`0x004DF048..0x004DF06A`) **before** Pass 5 (`0x004DF296..0x004DF2B8`), clearing `fadeState` bit `2` on `161` of the `164` snapped wall entries (`3` snapped in Pass 5 when `passMask & 8 == 0`).
- **Branches not exercised live (stay `[I]`):** fullscreen Direct3D (`6`) / Glide (`4`) backend selection and live 3D perspective mode (`g_RenderMode > 3`), `500 ms` linear alpha interpolation (`g_RenderMode > 3`), `6×6` 3D vertex light grids, `640×480` live resolution mode (`0`), camera screen shake (`CameraShakeApply`), Pass-0 backgrounds (`74`/`120`), animated lava stepping (`AnimTileStepRoom`), `Levels.DrawEdges`/`FloorFilter`/`LOSDraw` branches, quest ambient overrides (Den of Evil `8`, Chaos Sanctuary seals `107..108`, Tainted Sun), dynamic/static LOS shadowcasting internals, `quality == 0` monster/remote-player/missile caps in the kept batch (corroborated `[C]` under ADR-0015 emulation in `run:2026-12-20-renderer-emu`), and weather particle simulation (`WeatherUpdate`/`WeatherTick`).
- **Conclusion:** Raises the live-verified claims in [0007-isometric-projection-and-draw-order.md](0007-isometric-projection-and-draw-order.md) and [0008-wall-fade-and-lighting.md](0008-wall-fade-and-lighting.md) to `[C]` (`run:2026-12-20-renderer-live`) and promotes `51` live-verified symbols (`31` functions + `20` data globals, plus adding `sub_004DEF80_DrawCellWallsFiltered@0x004DEF80` at `C`) to `C` in `re/symbols.csv` and the findings' Functions tables.

## run:2026-12-20-ui-prediction-emu

- **Date:** 2026-12-20   **Plan:** 0080 (Phase 2c)   **Kind:** ADR-0015 / ADR-0021 Ghidra p-code emulation (`re/ghidra_scripts/EmuBoundary.java`)
- **Hypothesis:** Clean-room Python models (`tools/ui_prediction_emu.py`, sha256 `bda068c777c720db99a9daa166db03e1df0ff36ee646d00f816e3e2d74941007`, seed `8023`) reproduce bit-for-bit across `320` cases (`17` families across two `EmuBoundary` specs: `304` main + `16` pkt96) the I/O maps of `fn:sub_00454880_UiGetWorldViewRect@0x00454880`, `fn:sub_00453910_UiCanOpenPanel@0x00453910`, `fn:sub_0045AEA0_ViewportSetPanelMode@0x0045AEA0`, `fn:sub_00496F80_HudDrawLifeOrb@0x00496F80`, `fn:sub_004975B0_HudDrawStaminaBar@0x004975B0`, `fn:sub_00498EA0_HudDrawXpBar@0x00498EA0`, `fn:sub_004987E0_BeltHitTest@0x004987E0`, `fn:sub_00469AA0_KeymapGetVk@0x00469AA0`, `fn:sub_00469AE0_KeymapIsBindableVk@0x00469AE0`, `fn:sub_00469C20_KeymapRebind@0x00469C20`, `fn:sub_004694A0_KeymapSyncMouseCodes@0x004694A0`, `fn:sub_0045D900_UnpackPkt18Bits@0x0045D900`, `fn:sub_0045DA90_UnpackPkt95Bits@0x0045DA90`, `fn:sub_0045DBE0_UnpackPkt96Bits@0x0045DBE0`, `fn:sub_0045DC50_CltPkt96WalkVerify@0x0045DC50`, `fn:sub_004804E0_ClientPosReconcile@0x004804E0`, and `fn:sub_0044CCA0_ClientSkipCapFromFps@0x0044CCA0`, with `0` mismatches, `0` untraced reads/writes, and `23/23` single-branch negative controls failing as expected.
- **Setup:**
  - Binary: pinned 1.14d `workspace/install/app/game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`), Ghidra project copy `workspace/ghidra-r80p2c` (`GHIDRA_HEADLESS_MAXMEM=3G`).
  - Declared memory specs (`workspace/logs/r80p2c/mem_main.spec`, `a0f767e3…fc2`; `workspace/logs/r80p2c/mem_pkt96.spec`, `221e4a90…2db`, split so `observe 0x004804E0` applies only to `pkt96_vel_decode` and not to `pos_reconcile` whose entry is `0x004804E0`):
    - Constant image slices from `Game.exe`: `ui_matrix_data.bin` (`0x0070FAA0..0x007111C8`), `ui_zero_rows.bin` (`0x007A28A0`, `3` `.bss` rows), `key_dispatch.bin` (`0x00712698`, `57 × 12` B), `default_keys.bin` (`0x00712220`, `114 × 10` B), `ctype_table.bin` (`0x006F9280`, `0x220` B), `bitmask_table.bin` (`0x006CE268`, `0x80` B), `bitstream_tbl.bin` (`0x006CE36C`, `0x28` B), and `.text` switch jump tables `jt_ui_can_open.bin`, `jt_viewport_pm.bin`, `jt_keymap_sync.bin`, `jt_keymap_vk.bin`, `jt_pos_reconcile.bin`, `jt_stat_postset.bin`.
    - Shipped Excel tables from `workspace/merged/data/global/excel/`: `isc.bin` (`itemstatcost.bin`, `359` rows), `exp.bin` (`experience.bin`, `101` rows), `belts.bin` (`14` rows), plus `stambarblue_mask.bin` (`DataTables->pStateMask[0x18]` with `States.txt` `stambarblue` bits `136` `shrine_stamina` and `180` `staminapot`).
    - ADR-0021 observed boundaries: `0x00455F20` (`UiSetState`), `0x004B3C20` (`NpcCancelInteract`), `0x00476000` (`ViewCtxSetRect`), `0x004F6480` (`DrvDrawCel`), `0x004F64E0` (`DrvDrawOrbFill`), `0x004F6380` (`DrvDrawLine`), `0x0046EFD0` (`HudFillRect`), `0x004804E0` (`ClientPosReconcile`, in `mem_pkt96.spec` only), `0x004785D0` (`SendC2S5WW`), `0x00463180` (`RemotePlayerSnap`), `0x00650C60` (`PathTeleport`), `0x004DBF20` (`UnitSpriteOnScreen`). Fatal asserts `0x00408090` and `0x00681E09` are guarded.
  - Kept outputs and hashes: `workspace/logs/r80p2c/manifest.sha256` (`26/26 OK` via `(cd workspace/logs/r80p2c && sha256sum -c manifest.sha256)`), covering `check.txt` (`43d05474…292`), `emu_main.out` (`6ec7af01…373`), `emu_pkt96.out` (`a81e55ab…573`), `cases_*.txt`, `mem_*.spec`, `meta_*.json`, and all `16` `.bin` slices. Earlier development iterations (identifying `UNIT_HasStateFlag(plr, 0x18)` `stambarblue` mask semantics and tuning the `0x0226B903` XP overflow & level-99 negative-control cases) are archived untouched under `workspace/logs/r80p2c/{dev,dev2,dev3}/` and `workspace/scratch/r80p2c/dev_emu1/`.
- **Procedure:**
  1. `python3 -I tools/ui_prediction_emu.py generate --out-dir workspace/logs/r80p2c`
  2. `GHIDRA_HEADLESS_MAXMEM=3G GHIDRA_PROJ_DIR=/home/igor/Work/recompilcation-project/workspace/ghidra-r80p2c tools/ghidra.sh emuboundary workspace/logs/r80p2c/cases_main.txt workspace/logs/r80p2c/mem_main.spec > workspace/logs/r80p2c/emu_main.out`
  3. `GHIDRA_HEADLESS_MAXMEM=3G GHIDRA_PROJ_DIR=/home/igor/Work/recompilcation-project/workspace/ghidra-r80p2c tools/ghidra.sh emuboundary workspace/logs/r80p2c/cases_pkt96.txt workspace/logs/r80p2c/mem_pkt96.spec > workspace/logs/r80p2c/emu_pkt96.out`
  4. `python3 -I tools/ui_prediction_emu.py check --out-dir workspace/logs/r80p2c | tee workspace/logs/r80p2c/check.txt`
  5. `(cd workspace/logs/r80p2c && sha256sum -c manifest.sha256)`
- **Observed** (copied verbatim from `workspace/logs/r80p2c/check.txt`, `43d05474…292`):
  ```text
  total_cases=320 checked=320 mismatches=0
  untraced_reads=0 untraced_writes=0
    family=belt_hit_test        cases= 28 mismatches=0
    family=client_fps_skip      cases= 20 mismatches=0
    family=hud_life_orb         cases= 16 mismatches=0
    family=hud_stamina_bar      cases= 14 mismatches=0
    family=hud_xp_bar           cases= 18 mismatches=0
    family=keymap_lookup        cases= 20 mismatches=0
    family=keymap_rebind        cases= 18 mismatches=0
    family=keymap_sync_mouse    cases=  8 mismatches=0
    family=keymap_valid_vk      cases= 30 mismatches=0
    family=pkt96_vel_decode     cases= 16 mismatches=0
    family=pos_reconcile        cases= 44 mismatches=0
    family=ui_can_open          cases= 32 mismatches=0
    family=ui_world_rect        cases= 24 mismatches=0
    family=unpack_pkt18         cases=  8 mismatches=0
    family=unpack_pkt95         cases=  8 mismatches=0
    family=unpack_pkt96         cases=  8 mismatches=0
    family=viewport_panel_mode  cases=  8 mismatches=0
  negative_controls:
    mutation=world_rect_drop_1d         mismatches=  1 (PASS)
    mutation=can_open_no_modal_exempt   mismatches=  5 (PASS)
    mutation=can_open_rule3_allow       mismatches=  3 (PASS)
    mutation=vp_flip_shift_sign         mismatches=  4 (PASS)
    mutation=orb_no_alive_floor         mismatches=  3 (PASS)
    mutation=orb_ignore_poison          mismatches=  2 (PASS)
    mutation=stam_red_lt_24             mismatches=  2 (PASS)
    mutation=stam_ignore_stambarblue    mismatches=  2 (PASS)
    mutation=xp_no_overflow_shift       mismatches=  3 (PASS)
    mutation=xp_shift_at_904            mismatches=  1 (PASS)
    mutation=xp_max_lv_le               mismatches=  1 (PASS)
    mutation=belt_strict_lt             mismatches= 17 (PASS)
    mutation=keymap_ignore_slot         mismatches=  5 (PASS)
    mutation=vk_reject_synth            mismatches=  3 (PASS)
    mutation=rebind_allow_esc           mismatches=  1 (PASS)
    mutation=rebind_allow_wheel_hold    mismatches=  4 (PASS)
    mutation=sync_keep_wheel_hold       mismatches=  3 (PASS)
    mutation=unpack_95_16b_hp           mismatches=  5 (PASS)
    mutation=vel8_signed_0x80           mismatches=  2 (PASS)
    mutation=rec_no_ping_term           mismatches=  5 (PASS)
    mutation=rec_no_lookahead           mismatches=  2 (PASS)
    mutation=rec_lookahead_le_100       mismatches=  2 (PASS)
    mutation=skip_cap_30                mismatches=  2 (PASS)
  ```
- **Branches not reached by emulation (stay `[I]`):** `fn:sub_00455F20_UiSetState@0x00455F20` / `UiOnPanelOpen` / `UiOnPanelClose` / `UiCloseAll` / `UiDrawAll` side effects and cursor warp, `0x05`/`0x09` `100` ms `GetTickCount()` cooldown and dead-player respawn path in `UiCanOpenPanel`, `fn:sub_00496DD0_HudSmoothStat@0x00496DD0` x87 `CRT_ftol2` interpolation (`g_ClientFrame >= 2`), `fn:sub_00497110_HudDrawManaOrb@0x00497110`, inventory/vendor/belt/speed-bar click-to-C2S callers, `fn:sub_0046AAE0_KeymapInit@0x0046AAE0` file I/O (`<char>.key` / `default.key`), `fn:sub_0044EFA0_ClientMainFrame@0x0044EFA0` / `ClientRunTicks` / `ClientMirrorServerUnit` / `ClientPlayerStep` / `CltMissDo01Linear`, post-`UnitSpriteOnScreen` off-screen fallthrough in `ClientPosReconcile`, and `S2C 0x15` `fn:sub_004DBFE0_ScreenFadeIn500Ms@0x004DBFE0`.
- **Conclusion:** Upgrades the emulated I/O maps (up to declared observed boundaries) of all `17` tested functions to `[C]` (`run:2026-12-20-ui-prediction-emu`, ADR-0015 / ADR-0021) in [0011-ui-panels-and-input.md](0011-ui-panels-and-input.md) and [0012-client-prediction.md](0012-client-prediction.md). Per review rule 14, ADR-0015 scratch emulation does not raise `re/symbols.csv` confidence above `I`.

## run:2026-12-20-audio-live

- **Question:** (plan 0081 Phase 3) In live `--sound` single-player `Game.exe` sessions on the wine harness, do `SoundTablesLoad` (`g_SoundsTable` `4 699 × 0x8E` B + `g_SoundEnvTable` `50 × 0x58` B), `SoundMixerInit` (`4` stereo + `12` 2D slots), `SoundBuildPath`, `SoundGroupPick`, `SoundVariantPick`, `SpeechSoundFromTblKey`, `SoundPlay` (including the local-player `Priority + 80` unsigned byte wrap), `SoundChannelAlloc` (free / eviction / refusal), the post-`__CIlog`/`__CIpow` 2D rolloff & stereo pan tail of `Sound3DTo2DPanVol`, `SoundChannelUpdateSpatial` (ducking, `Music Vol`, `Falloff`), `SoundBufSetVolume` / `SoundBufSetPan` / `SoundLinearToDb`, `SoundChannelStart`, `SoundEnvTick` (ambient/pin transitions and random-event RNG), `MusicTick` (`75`-tick hysteresis and `Block 1..3` resume offsets), `MonSounds` cues (`Attack`/`Weapon`/`Hit`/`Death`/`Neutral` + `UnitFootstepSoundSlot`), and C2S `0x3F` → S2C `0x2C` → `PlrVoiceEvent` match `tools/audio_model.py` bit-for-bit with `0` mismatches?
- **Setup:**
  - Pinned `workspace/install/app/game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`) under wine on **slot 1** (`:8`, `workspace/wineprefix-1`) with `--sound` (routed to a silent PipeWire null sink `d2_null` via `PULSE_SINK=d2_null` so DirectSound stayed active while speakers stayed silent), single-player Normal difficulty, `800×600` (`Resolution = 1`), `Music Volume = 80` (`0x50` to separate the `musicVol` slider multiplier from `100`), fresh process per session (`stage=hr.NO_SHARING`, `MemoryMax=4G`).
  - **Logger (strictly read-only, zero memory/register writes, ADR-0003):** `tools/gdb/client-audio.gdb` (`5889996d…a687f`) sourcing `tools/gdb/pilot.py` and `tools/gdb/client-audio.py` (`f5a927dc…9a4f08`, `REV = 4`).
  - **Runner, model & unit tests:** `tools/audio_sessions.py` (`8db4b7ef…e458`, built on `tools/harness_runner.py`), `tools/audio_model.py` (`9db875bb…0e2b`, `check-live` subcommand), and `tools/test_audio_model.py` (`f4dcf6dd…af4b`, `7/7 OK`).
  - **Characters (stock affixes/items, `tools/d2s.py build` on `smpsor-l50.d2s`):**
    - `AudioSor.d2s` from `tools/d2s_recipes/audio-sor.json` (`146eb45d…0550`; lv 80 Expansion Sorceress starting in Act I Rogue Encampment `difficulty: [128, 128, 128]`, all waypoints, Teleport/Nova/Energy Shield/Shiver Armor/Fire Ball).
    - `AudioSorA.d2s` (same recipe with `difficulty: [131, 131, 131]` starting beside the Act IV Pandemonium Fortress waypoint).
  - **Kept sessions (`2` logs, `0` failures):**
    - `r81p3-s1-81101-act1-bm.log` (`e5e98c36…1d681`, seed `81101`, `AudioSor`): Act I Rogue Encampment (`Song 4673`, `Amb 70`), numpad C2S `0x3F` phrases (`0x19..0x20`), Warriv & Akara greeting/gossip/ambient speech (`SoundVariantPick` modes `0`/`1`, `SpeechSoundFromTblKey` keys `0` & `12`), walk out into Act I Wilderness (`Song 4673 → 4679` at `75` ticks, `DayEvt 192`), footsteps and Blood Moor / Cold Plains monster combat (`MonSounds` `Attack`/`Weapon`/`Hit`/`Death`/`Neutral`).
    - `r81p3-s1-81102-act45-combat.log` (`835bc2a4…69d7b`, seed `81102`, `AudioSorA`): Act IV Pandemonium Fortress (`Song 4676`, `Amb 62`), ESC pause menu toggle (`g_SoundMenuDuck` `100 → 0 → 100`), numpad phrases, waypoint to Act V Frigid Highlands (`Amb 62 → 70`, `Mat1=1, Mat2=5`, `Song 4676 → 4682` at `75` ticks, `DayEvt 72`), dense Eldritch pack combat (`36` live channel evictions, `60` refusals, full `0..255` stereo pan & rolloff).
  - **Artefacts:** `workspace/logs/r81p3/manifest.sha256` (`6` files, `6/6 OK` via `(cd workspace/logs/r81p3 && sha256sum -c manifest.sha256)`), covering `check.txt` (`70ed84da…55c59`), the `2` kept `.log` files, `2` `.marks.tsv` files, and `r81p3-s1.status.json` (`d0f3c64e…50005`). Earlier smoke and rev-3 development runs (which caught `Resolution = 0` 640×480 in slot 1, the `AUMUSBLK` dereference, and reading `G_EVT_DELAY` one instruction before its store at `0x004E45E3`) are kept untouched under `workspace/logs/r81p3/dev/`.
- **Procedure:**
  1. `python3 -I tools/audio_sessions.py run --slot 1`
  2. `python3 -I tools/slots.py stop 1 && python3 -I tools/saves.py --slot 1 restore r81p3`
  3. `python3 -I tools/audio_model.py check-live workspace/logs/r81p3/r81p3-s1-81101-act1-bm.log workspace/logs/r81p3/r81p3-s1-81102-act45-combat.log | tee workspace/logs/r81p3/check.txt`
  4. `(cd workspace/logs/r81p3 && sha256sum -c manifest.sha256)`
- **Observed** (copied verbatim from `workspace/logs/r81p3/check.txt`, `70ed84da…55c59`):
  ```text
  CHECK audio_live logs=2 total=11111 ok=11111 mismatches=0 logerrs=0 controls=16/16
  Per-family checks:
    build_path       :   362 checked,    0 mismatches
    chan_alloc       :   655 checked,    0 mismatches
    chan_start       :   595 checked,    0 mismatches
    env_event_rng    :    10 checked,    0 mismatches
    env_music        :    11 checked,    0 mismatches
    footstep_slot    :   400 checked,    0 mismatches
    group_pick       :   849 checked,    0 mismatches
    linear_to_db     :  1200 checked,    0 mismatches
    mixer_init       :     2 checked,    0 mismatches
    monsounds        :    26 checked,    0 mismatches
    music_blocks     :    54 checked,    0 mismatches
    net_voice        :    20 checked,    0 mismatches
    pan_vol_2d       :  2394 checked,    0 mismatches
    play_prio_pos    :  2126 checked,    0 mismatches
    spatial_vol      :  2400 checked,    0 mismatches
    speech_tbl       :     2 checked,    0 mismatches
    table_load       :     2 checked,    0 mismatches
    variant_pick     :     3 checked,    0 mismatches
  Coverage highlights:
    wrap80_cases     : 15 (sids=[3249, 3251, 3253, 3255, 3259, 3261, 3263, 3482, 3500, 4320, 4325, 4336])
    alloc_kinds      : {'free': 559, 'evict': 36, 'refused': 60}
    pan_vol_2d       : pan=[0..255] (248 distinct), atten=[100..255] (141 distinct), d>=2=2374, d<2=20
    ducking          : menu_duck=21 vals ([0..100]), solo_duck=16 vals ([70..100]), music_vols=[80]
    env_music        : songs=[4673, 4676, 4679, 4682], hyst_deltas=[75, 75], amb_switches=[(1, 0, 70), (103, 0, 62), (111, 62, 70)], evt_init=2, evt_fire=8
    monsounds        : att=5, wea=5, hit=1, death=4, neu=11
    footstep_mats    : [(0, 1, 1), (0, 2, 1), (1, 1, 0), (1, 2, 0), (1, 3, 0)]
    npc_and_voice    : var_modes={1: 1, 0: 2}, speech_keys=[(0, 4336), (12, 3500)], pkt3f=[25, 26, 27, 31, 32, 25, 28, 30, 31, 32]
    stream_paths     : ['DATA\\GLOBAL\\MUSIC\\act1\\town1.wav', 'DATA\\GLOBAL\\MUSIC\\act1\\wild.wav', 'DATA\\GLOBAL\\MUSIC\\act4\\town4.wav', 'DATA\\GLOBAL\\MUSIC\\act5\\siege.wav', 'DATA\\LOCAL\\SFX\\act1\\akara\\aka_act1_intro_sor.wav', 'DATA\\LOCAL\\SFX\\act1\\akara\\aka_yes.wav', 'DATA\\LOCAL\\SFX\\act1\\warriv\\war_act1_intro.wav', 'DATA\\LOCAL\\SFX\\common\\sorceress\\sor_bye.wav', 'DATA\\LOCAL\\SFX\\common\\sorceress\\sor_comeon.wav', 'DATA\\LOCAL\\SFX\\common\\sorceress\\sor_die.wav', 'DATA\\LOCAL\\SFX\\common\\sorceress\\sor_help.wav', 'DATA\\LOCAL\\SFX\\common\\sorceress\\sor_helpme.wav', 'DATA\\LOCAL\\SFX\\common\\sorceress\\sor_retreat.wav', 'DATA\\LOCAL\\SFX\\common\\sorceress\\sor_run.wav', 'DATA\\LOCAL\\SFX\\common\\sorceress\\sor_thanks.wav', 'DATA\\LOCAL\\SFX\\common\\sorceress\\sor_thisforyou.wav', 'DATA\\LOCAL\\SFX\\common\\warriv\\war_goodday.wav', 'DATA\\LOCAL\\SFX\\common\\warriv\\war_yes.wav']
  Negative controls (must fail >= 1 event each):
    panvol_3db             (pan_vol_2d    ) : fails= 2180 [PASS]
    panvol_div15           (pan_vol_2d    ) : fails= 2007 [PASS]
    play_no_wrap80         (play_prio_pos ) : fails=   15 [PASS]
    spatial_no_falloff     (spatial_vol   ) : fails= 1459 [PASS]
    spatial_no_music_vol   (spatial_vol   ) : fails=  312 [PASS]
    spatial_duck_ui        (spatial_vol   ) : fails=   11 [PASS]
    spatial_duck_solo      (spatial_vol   ) : fails=    8 [PASS]
    group_no_hist          (group_pick    ) : fails=  244 [PASS]
    path_no_local          (build_path    ) : fails=   15 [PASS]
    path_no_music          (build_path    ) : fails=    4 [PASS]
    alloc_evict_dist       (chan_alloc    ) : fails=   48 [PASS]
    db_1000_coeff          (linear_to_db  ) : fails=  680 [PASS]
    fstep_no_run24         (footstep_slot ) : fails=   69 [PASS]
    env_evt_wrong_lo       (env_event_rng ) : fails=    8 [PASS]
    mus_blk_drop_b1        (music_blocks  ) : fails=   54 [PASS]
    speech_key_off1        (speech_tbl    ) : fails=    2 [PASS]
  ```
- **Branches not exercised live (stay `[I]` or ADR-0015 `[C]` only):** MPQ overlap resolution on `ama_act4_free_izual.wav` and `gem.wav` (not played in this run), `SoundCacheTick` / `SoundCacheEvict` / `SoundLoadSample` async path & `g_SoundCacheLimit` (`0` at `AUTBL`), `SoundPlay` `Compound` merge and `SoundListTick` `Defer Inst` / `Stop Inst` / `Duration` / `Tracking` occlusion slew, `Block 1 * 2` non-streamed PCM loop start, `SoundChannelStart` 2-tick dedup, 3D/EAX `g_SoundMode ∈ {1, 2}` and `g_Sound3DBias != 50` (I/O map `[C]` via `run:2026-12-20-audio-emu`), `SoundStart` VxD workarounds, `MonSounds` `SuperUnique` vs `UMonSound` precedence separation / `CvtMo` / `Skill1..4` / `SQ` / `Init` / `Taunt` / `Flee` / `hitClass` / `0x2E9` follow-up / `FootstepLayer` / object table `0x007295F8`, `UnitFootstepSoundSlot` materials `4..6` (`1..3` verified live), `SoundEnvTick` 250-tick day↔night crossfade & rain loop `64` & EAX, `MusicTick` stingers (`MusicStingerStart`/`Update`) & `AreaEnterVoiceCheck` & menu playlists, `SoundVariantPick` mode `2` goodbye (`[C]` via `run:2026-12-20-audio-emu`), `g_SpeechEnabled == 0` live gate (`[C]` via emulation), `QuestSpeechOpen`, CJK captions, `PlrVoiceEvent` refusal/quest ranges, skill/missile/item/state hooks, and `.bik` cinematic dispatch.
- **Conclusion:** Live `--sound` corroboration (`run:2026-12-20-audio-live`, `11 111/11 111` across `18` families, `0` mismatches, `0` log errors, `16/16` single-rule negative controls) confirms the post-`__CIlog`/`__CIpow` 2D rolloff & stereo pan tail of `fn:sub_00516830_Sound3DTo2DPanVol@0x00516830`, the local-player `Priority + 80` unsigned byte wrap in `fn:sub_004B9A00_SoundPlay@0x004B9A00`, full live RAM parity of `g_SoundsTable` (`4 699` rows) and `g_SoundEnvTable` (`50` rows), `SoundBufSetVolume` / `SoundBufSetPan` / `SoundLinearToDb`, `SoundEnvTick` / `MusicTick` transitions & RNG, `MonSounds` cues & footsteps, and C2S `0x3F` → S2C `0x2C` → `PlrVoiceEvent` / NPC speech in [0013-sound-engine-and-spatial.md](0013-sound-engine-and-spatial.md) and [0014-monsounds-music-and-speech.md](0014-monsounds-music-and-speech.md), promoting `49` directly live-checked symbols (`29` functions + `20` data globals) `I → C` in `re/symbols.csv`.

## run:2026-12-20-client-ui-live

- **Question:** (plan 0080 Phase 3) On a live single-player `Game.exe` client under `-w` (`800×600`), do item & `SkillDesc` hover tooltips (`ITEMDESC_FormatStat` post-`_vsnprintf` formatting, `dgrp` merging, live Runeword/Set/Book/Magic/Rare/Unique assembly, `SkillDesc` multi-synergy tree/HUD tooltips & `descline` lines), `AutoMap.txt` cell matching + dedicated RNG + tile projection + octagonal reveal + `.map`/`.ma0` persistence & reload, UI panel mutual exclusion + `UiSetState`/`UiCloseAll` + HUD orbs/stamina(`stambarblue`)/XP(shifted & unshifted)/belt hit-testing + `<char>.key`/`default.key` (v37), and client prediction (`ClientMirrorServerUnit`, `ClientPlayerStep`, `CltMissDo01Linear` frame-1 double-step, S2C `0x18`/`0x95`/`0x96`/`0x15` & `ClientPosReconcile`) match independent Python models in `tools/client_ui_check.py` and `tools/automap_ma.py` with `0` mismatches?
- **Setup:**
  - Pinned `workspace/runtime/game/game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`) under wine on harness **slot 2** (`:9`, `workspace/wineprefix-2`, `-w -ns`), single-player Normal difficulty, fresh process per session (`stage=hr.NO_SHARING`, `MemoryMax=4G`).
  - **Tools (strictly read-only gdb logging, zero memory/register writes, [ADR-0003](../../adrs/0003-runtime-experiments.md)):**
    - `tools/gdb/client-ui.gdb` (`d0727c90…5ad`) sourcing `tools/gdb/pilot.py` and `tools/gdb/client-ui.py` (`98bcc25a…cc0`; first 3 sessions at logger `v: 2`, 4th session `act1_catacombs_combat` at `v: 3` adding `0x00497634` `UNIT_HasStateFlag(plr, 0x18)` capture).
    - Runner `tools/r80p3_sessions.py` (`f532c0cd…fda`, on `tools/harness_runner.py`), checker `tools/client_ui_check.py` (`96b748fe…f8`) and `tools/automap_ma.py` (`126a04df…09`, extended with chained-block parsing and `check` mode).
  - **Characters (stock items/affixes built with `tools/d2s.py build` on `workspace/samples/d2s-owner/smpsor-l50.d2s`):**
    - `UiTestSor.d2s` (`tools/d2s_recipes/r80p3-ui.json`, lv 80 Expansion Sorceress, `experience = 735 000 000` triggering `gained >= 0x0226B902` `>> 7` XP overflow guard; equipped Uniques `Harlequin Crest`, `Skin of the Vipermagi`, `Mara's Kaleidoscope`, `Eschuta's temper`, `Lidless Wall`, `Arachnid Mesh`, `Magefist`, `Wartraveler`, `The Stone of Jordan` ×2; inventory socketed `qui` with `r07` Tal + loose `r05` Eth inserted live via `C2S 0x28` to form `Stealth` runeword, Magic `cm2` `descfunc 14`, Rare `rin`, Magic `cap` `descfunc 15`, Tome `tbk`, Gem `gpw`, Set `Sigon's Visor`, Potions `vps`/`hp5`/`mp5`/`rvl`; multi-synergy Fire/Lightning/Cold skills).
    - `UiSetSor.d2s` (`tools/d2s_recipes/r80p3-set.json`, lv 30 Expansion Sorceress, `experience = 5 100 000` unshifted XP bar; wearing full 3-piece `Civerb's Vestments` + partial 2-of-3 `Hsarus' Defense`).
  - **Four kept sessions (`0` failures, `0` `LOGERR`):**
    1. `r80p3-s2-8031-ui_tooltips_automap.log` (seed `8031`, `UiTestSor`): live Runeword `Stealth` formation + all item/set/book/gem/potion/magic/rare/unique tooltips, `12` Skill Tree + `5` HUD skill tooltips, panel mutual exclusion (`i`/`c`/`t`/`q`/`h`/`i`-blocked/`Escape`/`s`), belt hit-test + belt keys `1`–`3`, weapon swap, Automap `Tab` + Act I Town walk, Save & Exit writing `UiTestSor.{map,ma0,key}`.
    2. `r80p3-s2-8031-automap_reload.log` (seed `8031`, `UiTestSor` preloaded with session 1's `.map`/`.ma0`/`.key`): `KeymapLoadCharFile` v37 load (`char_ok=1288`), `AUTOMAP_OpenSlotFile` cache hit, `AUTOMAP_LoadLayerFile` reload (`AMLOAD` header `[0, 0, 0, 2290800222, 3474, 1008, 0, 0]`, `754` preloaded `fSaved=1` cells suppressed from re-serialization), Save & Exit.
    3. `r80p3-s2-8032-set_full_partial_xp30.log` (seed `8032`, `UiSetSor`): lv 30 unshifted XP bar (`fill=62`), Set item tooltips (`Hsarus' Iron Stay`, `Hsarus' Iron Heel`, green/red member list & partial set bonuses), Act I Town walk, Save & Exit.
    4. `r80p3-s2-5501-act1_catacombs_combat.log` (seed `5501`, `UiTestSor`): live `stambarblue` (`sblue=1 → color 151` BLUE after drinking `vps`), WP `1,9` (`--wp-at 4884,5629`) → Catacombs Level 2 (`lid=35`, `AMSWITCH 0 → 22`, `FADEIN500` on `S2C 0x15 snap=1`), `12` local Fire Ball linear missiles hitting `CltMissDo01Linear` frame-1 double-step, Teleport `S2C 0x15` → `ClientUnitSetPos`, multi-layer `.ma0` (`slot 0` + `slot 22`), Save & Exit.
  - **Kept artefacts & manifest:** `workspace/logs/r80p3/manifest.sha256` (`e810503a…98`, `23/23 OK` via `(cd workspace/logs/r80p3 && sha256sum -c manifest.sha256)`), covering `check-live.txt` (`67d25c50…ee`), the `4` kept `.log` files, `4` `.marks.tsv` files, `2` `.status.json` files, and `12` saved `.map`/`.ma0`/`.key` files under `save_files/`. Earlier rev-1/rev-2 smoke runs are preserved untouched under `workspace/logs/r80p3/dev/`.
- **Procedure:**
  1. `python3 -I tools/r80p3_sessions.py --slot 2 --only ui_tooltips_automap automap_reload set_full_partial_xp30`
  2. `python3 -I tools/r80p3_sessions.py --slot 2 --only act1_catacombs_combat`
  3. `python3 -I tools/slots.py stop 2 && python3 -I tools/saves.py --slot 2 restore r80p3`
  4. `python3 -I tools/client_ui_check.py --out workspace/logs/r80p3/check-live.txt workspace/logs/r80p3`
  5. `(cd workspace/logs/r80p3 && sha256sum -c manifest.sha256)`
- **Observed** (copied verbatim from `workspace/logs/r80p3/check-live.txt`, `67d25c50…ee`):
  ```text
  CHECK client_ui_live logs=4 total_checked=19338 mismatches=0 logerr=0 controls=22/22
  per_family:
    family=am_cell_find           checked= 11051 mismatches=   0
    family=am_ma_files            checked=  2291 mismatches=   0
    family=am_reveal_dist         checked=    42 mismatches=   0
    family=am_tile_proj           checked=  3026 mismatches=   0
    family=belt_hit_test          checked=     3 mismatches=   0
    family=hud_life_orb           checked=    74 mismatches=   0
    family=hud_mana_orb           checked=   221 mismatches=   0
    family=hud_stamina_bar        checked=     6 mismatches=   0
    family=hud_xp_bar             checked=     4 mismatches=   0
    family=item_eval_stat         checked=    69 mismatches=   0
    family=item_format_stat       checked=    69 mismatches=   0
    family=item_tooltip_struct    checked=    18 mismatches=   0
    family=keymap_files           checked=     5 mismatches=   0
    family=keymap_init_lookup     checked=    35 mismatches=   0
    family=pos_reconcile          checked=  1186 mismatches=   0
    family=s2c15_setpos           checked=     8 mismatches=   0
    family=s2c_unpack_18          checked=     2 mismatches=   0
    family=s2c_unpack_95          checked=    86 mismatches=   0
    family=s2c_unpack_96          checked=     6 mismatches=   0
    family=sd_descline_fmt        checked=    56 mismatches=   0
    family=sd_descline_tbl        checked=   284 mismatches=   0
    family=sd_helpers             checked=    32 mismatches=   0
    family=sd_tooltip_struct      checked=    17 mismatches=   0
    family=sp_mirror_and_miss     checked=   433 mismatches=   0
    family=ui_can_open            checked=   151 mismatches=   0
    family=ui_close_all           checked=    42 mismatches=   0
    family=ui_set_state_vp        checked=   118 mismatches=   0
    family=ui_world_rect          checked=     3 mismatches=   0
  negative_controls:
    mutation=stat_no_valshift         family=item_eval_stat     mismatches=    6 (PASS)
    mutation=stat_no_op_scale         family=item_eval_stat     mismatches=    4 (PASS)
    mutation=item_emit_all_dgrp       family=item_format_stat   mismatches=    9 (PASS)
    mutation=item_ctc_no_pct_adv      family=item_format_stat   mismatches=    1 (PASS)
    mutation=item_no_descstr2         family=item_format_stat   mismatches=    4 (PASS)
    mutation=sd_lvlmana_unsigned      family=sd_descline_fmt    mismatches=    2 (PASS)
    mutation=sd_rad_half_wrong        family=sd_descline_fmt    mismatches=    3 (PASS)
    mutation=am_excl_end_seq          family=am_cell_find       mismatches=  871 (PASS)
    mutation=am_tile_no_div10         family=am_tile_proj       mismatches= 3026 (PASS)
    mutation=am_keep_all_dups         family=am_ma_files        mismatches=    6 (PASS)
    mutation=am_reveal_manhattan      family=am_reveal_dist     mismatches=   40 (PASS)
    mutation=ui_allow_rule2           family=ui_can_open        mismatches=    1 (PASS)
    mutation=vp_flip_shift_sign       family=ui_set_state_vp    mismatches=    7 (PASS)
    mutation=ui_close_ignore_flags    family=ui_close_all       mismatches=    7 (PASS)
    mutation=ui_close_no_help_mini    family=ui_close_all       mismatches=   29 (PASS)
    mutation=hud_life_off1            family=hud_life_orb       mismatches=   74 (PASS)
    mutation=stam_ignore_stambarblue  family=hud_stamina_bar    mismatches=    1 (PASS)
    mutation=xp_no_overflow_shift     family=hud_xp_bar         mismatches=    3 (PASS)
    mutation=keymap_no_mouse_cb       family=keymap_init_lookup mismatches=    4 (PASS)
    mutation=unpack_95_16b_hp         family=s2c_unpack_95      mismatches=   54 (PASS)
    mutation=rec_force_zero_thresh    family=pos_reconcile      mismatches=    8 (PASS)
    mutation=miss_no_double_step      family=sp_mirror_and_miss mismatches=   12 (PASS)
  ```
- **Refinements and corrections discovered by live capture:**
  - `UiOnPanelClose(0x21)` (`Help Screen`) closes `0x15` (`Mini-Panel`) as a side effect inside `fn:sub_00456300_UiCloseAll@0x00456300` even though `g_UiPanelCloseFlags[0x15] == 0` (`29/29` observed cases; `ui_close_no_help_mini` fails `29`).
  - `Skills.bin` `lvlmana` (`+0x18C`) is signed `s16` (`Teleport` has `lvlmana = -1`, giving `Mana Cost: 3` at lv 22 and `Mana Cost: 2` at lv 23; `sd_lvlmana_unsigned` fails `2`).
  - Corrected two static address typos: `S2C 0x15` (`ReassignUnit`) handler is `fn:sub_0045D160_CltPkt15Reassign@0x0045D160` (not `0x0045EC50`, which is inside `CltPkt9CWorldItem`'s jump table), and belt hotkeys `1..4` (`0x00498C50`) invoke `fn:sub_00498A90_BeltClick@0x00498A90` (whereas `fn:sub_00499040_HudDrawBeltIcons@0x00499040` is the per-frame HUD belt icon renderer).
- **Branches not exercised live (stay `[I]` or ADR-0015 `[C]` only):** `ITEMDESC_FormatStat` `descfunc` arms outside the `10` live-verified IDs (`{1, 2, 3, 4, 6, 13, 14, 15, 19, 24}`, i.e. `5, 7..12, 16..18, 20..23, 25..28`), `ITEMDESC_BuildGambleTooltip` (`0x0048DB80`), `SKILLDESC_BuildSpeedbarTooltip` (`0x004EF410`), `SKILLDESC_FormatRadiusHalf` (`0x004E83E0`, `[C]` via ADR-0015), `SkillDesc` `descline` bodies outside the `20` live-exercised IDs (`{0, 1, 2, 3, 7, 8, 9, 10, 11, 12, 18, 19, 22, 23, 27, 28, 29, 30, 40, 63}`), `descdam` `1..24` / `descatt` `1..5` full bodies, `AUTOMAP_AddUnitMarker` (`0x00457E80`, `0` live hits in town/Catacombs L2), `.ma*` chained `next_block_offset != 0` multi-block append & `act_misc_seed` mismatch `list2` skip, `.map` 4-slot eviction, `orient >= 16` `+24` live tile shift (corroborated `[C]` via ADR-0015 in `run:2026-12-20-tooltips-automap-emu`), `640×480` live `g_InvResSet == 0`, `UiCanOpenPanel` modal-box lock / `100` ms ESC cooldown / dead-player respawn / rule `3` & `4` live paths (emulated `[C]` in `run:2026-12-20-ui-prediction-emu`), `KeymapRebind` live UI rebinding, `ClientSendPacket` duplicate drop timing, `ClientSkipCapFromFps` (`DAT_007A0610 >= 2` multiplayer), `ClientCheckStaminaRun` `0`-stamina downgrade, and multiplayer `ClientPosReconcile` desync (`C2S 0x5F` / remote snap / monster snap, emulated `[C]` in `run:2026-12-20-ui-prediction-emu`).
- **Conclusion:** Raises the live-verified claims in [0009-item-and-skill-tooltips.md](0009-item-and-skill-tooltips.md), [0010-automap.md](0010-automap.md), [0011-ui-panels-and-input.md](0011-ui-panels-and-input.md), and [0012-client-prediction.md](0012-client-prediction.md) to `[C]` (`run:2026-12-20-client-ui-live`) and promotes `62` live-verified symbols (`50` functions + `12` data globals) `I → C` in `re/symbols.csv` and the findings' Functions tables.
