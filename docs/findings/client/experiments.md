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
