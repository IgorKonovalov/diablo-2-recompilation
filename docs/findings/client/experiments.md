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
