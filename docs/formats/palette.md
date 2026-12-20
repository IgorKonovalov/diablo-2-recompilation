# Palettes (`pal.dat`, `pal.pl2`) and monster colour `.dat` tables

Owned by `archivist`. A palette maps the 8-bit colour indices of DT1, DC6 and DCC pixels to colours;
`.pl2` adds precomputed lighting, blend and tint index-to-index tables; the 72 monster colour `.dat`
files (`palshift.dat`, `randtransforms.dat`, `greenblood.dat`) are 256-byte palette-index remaps
used by the client's unit renderer (plan 0078, ADR-0040). Parser: `tools/palette.py` (`survey`,
`swatch`, `parse_pl2`, `monster_palshift_maps`, `randtransform_maps`, `greenblood_map`). PNG output:
`tools/png.py` (indexed PNG, stdlib `zlib` + `struct`).

A layout row is `[C]` when `palette.py survey` reads every file of the type and the data corroborates
the byte partition (evidence rules, data-format claims). Loader addresses cite
[data/0006 § 5](../findings/data/0006-loaded-tables-and-bundles.md#5-lutdn1-the-colour-dat-files-the-key-maps-gatewaystxt-the-npc-dialogue-files-plan-item-5)
as `[I]`. Runtime `.pl2` loading, blend-mode pairing, and monster colour-shift selection are documented in
[client/0002 §§ 4, 6](../findings/client/0002-cof-compositing-and-palettes.md#4-pl2-sub-table-loading-draw-modes-07-etherealshadow-overrides-and-pixel-blitter)
and [client/compositing §§ D, F](../specs/client/compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit),
and `.pl2` text-colour escapes in [client/0001 § 4](../findings/client/0001-fonts-and-text-layout.md#4-ÿc--ÿm-escape-parsing-and-pl2-palette-colour-mapping)
and [client/fonts § C](../specs/client/fonts.md#c-ÿc--ÿm-escape-parsing-and-pl2-colour-mapping).
Rendered images are not evidence.

## Files

- `[C]` **18** directories under `data/global/palette/` in `workspace/merged/`, each with a
  `pal.dat`: `act1`–`act5`, `endgame`, `endgame2`, `fechar`, `loading`, `menu0`–`menu4`, `sky`,
  `static`, `trademark`, `units`.
- `[C]` **16** of them also have a `pal.pl2`; `static` and `units` do not. 15 `pal.pl2` files are
  443 175 bytes; `loading/pal.pl2` is 442 916 bytes (total 7 090 541 bytes across all 16 files).
- `[C]` All 18 `pal.dat` files differ from one another (distinct sha256).
- `[C]` **72** monster colour `.dat` files under `data/global/monsters/` in `workspace/merged/`:
  - **70** `monsters/<token>/cof/palshift.dat` files, each 2 048 bytes (`8 × 256`); 65 distinct
    sha256 hashes (5 identical pairs: `23`/`fw`, `41`/`42`, `sb`/`sm`, `te`/`tn`, `xx`/`xy`).
  - **1** `monsters/randtransforms.dat`, 7 680 bytes (`30 × 256`).
  - **1** `monsters/greenblood.dat`, 256 bytes (`1 × 256`).

## `pal.dat` layout

| offset | size | type | name | meaning | tag |
|---|---|---|---|---|---|
| `0x000` | 768 | u8[256][3] | `entries` | 256 colours, 3 bytes each, stored **B, G, R** | size `[C]`, component order `[L]` |

- `[C]` Every `pal.dat` is exactly 768 bytes = 256 × 3, with no header.
- `[C]` In all 18, entry 0 is (0, 0, 0) and entry 255 is (255, 255, 255).
- `[C]` In each of the 16 directories that have both files, the first 1 024 bytes of `pal.pl2` are the
  same 256 colours as 4-byte entries with the three colour bytes in the **reverse** order of
  `pal.dat`, and the fourth byte 0 in every entry (`palette.py survey`, 16/16).
- `[L]` The order is B, G, R in `pal.dat` (so R, G, B, 0 in `pal.pl2`). Basis: the reversal above,
  plus the run of 3-byte triples at `0x6B600` in every `pal.pl2` that read as recognisable colours
  only in R, G, B order (`ff ff ff`, `ff 4d 4d`, `00 ff 00`, `69 69 ff`, `c7 b3 77`, …).
- `[L]` Index 0 is drawn as transparent. The renderers write it with alpha 0 (PNG `tRNS`).

## `pal.pl2` layout

Every byte of all 16 `pal.pl2` files is partitioned into a fixed 439 808-byte (`0x6B600`) prefix of
base palette and lookup tables followed by a tail of `N` RGB triples (`N × 3 B`) and `N` index
remaps (`N × 256 B`), where `N = 13` in 15 files (`443 175 B`) and `N = 12` in `loading/pal.pl2`
(`442 916 B`, 259 bytes shorter = `3 + 256`).

| offset | size | type | name | observed properties / runtime role | tag |
|---|---:|---|---|---|---|
| `0x00000` | 1 024 | `u8[256][4]` | `base_palette` | `pal.dat` colours reversed as `(R, G, B, 0)`; pad byte 0 on disk in 16/16 (`[C]`), overwritten in RAM with Win32 `PALETTEENTRY.peFlags = 0x05` (`PC_RESERVED \| PC_NOCOLLAPSE`) by `fn:PALETTE_LoadAct@0x004FB1E0` (`0x004FB350`, `run:2026-12-20-client-visuals`, [client/compositing § D1](../specs/client/compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit)) | `[C]` |
| `0x00400` | 8 192 | `u8[32][256]` | `light_levels` | 32 brightness remaps, monotonically increasing mean luminance 0→31 (16/16); row 31 is exact identity in 13/16 (`loading`, `menu0`, `menu2` map duplicate RGBs); indexed as `lightLevels[light >> 3]` on opaque `draw_mode 5` (`0x00512042`, [client/compositing § D2](../specs/client/compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit)) | layout/progression `[C]`, runtime role `[I]` |
| `0x02400` | 4 096 | `u8[16][256]` | `inv_color_vars` | 16 brightening remaps fading monotonically toward pure white `(255,255,255)` at row 15 (16/16); hit-flash / inv-colour steps (also reached out-of-bounds by negative font `ÿc` indices `-2..-17`, [client/fonts § C2](../specs/client/fonts.md#c-ÿc--ÿm-escape-parsing-and-pl2-colour-mapping)) | layout/progression `[C]`, runtime role `[L]` |
| `0x03400` | 256 | `u8[256]` | `selected_shift` | 1 brightened remap (mean luminance above base palette in 16/16); selected/highlighted unit shift (also reached out-of-bounds by `ÿc/` = `-1`, [client/fonts § C2](../specs/client/fonts.md#c-ÿc--ÿm-escape-parsing-and-pl2-colour-mapping)) | layout `[C]`, runtime role `[L]` |
| `0x03500` | 196 608 | `u8[3][256][256]` | `alpha_blends` | three 256×256 blend tables: `[0]` (`75%/25%`) = `draw_mode 2` (ethereal SH, projected shadows `0x005122E0`), `[1]` (`50%/50%`) = `draw_mode 1` (ethereal RH/LH, `fade` stat `181`, occluded units), `[2]` (`25%/75%`) = `draw_mode 0` (`fn:sub_00511D70_DdDrawModeTable@0x00511D70`, [client/compositing § D2](../specs/client/compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit)) | layout `[C]`, blend-mode pairing `[I]` |
| `0x33500` | 65 536 | `u8[256][256]` | `additive_blend` | 256×256 table approximating `min(255, a + b)`; 100% symmetric (`32 640 / 32 640` off-diagonal pairs equal in 16/16); `draw_mode 3` (`fn:sub_00511D70_DdDrawModeTable@0x00511D70`, [client/compositing § D2](../specs/client/compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit)) | layout/symmetry `[C]`, blend-mode pairing `[I]` |
| `0x43500` | 65 536 | `u8[256][256]` | `mult_blend` | 256×256 table approximating `(a * b) / 255`; 100% symmetric (`32 640 / 32 640` off-diagonal pairs equal in 16/16); `draw_mode 4` (`fn:sub_00511D70_DdDrawModeTable@0x00511D70`, [client/compositing § D2](../specs/client/compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit)) | layout/symmetry `[C]`, blend-mode pairing `[I]` |
| `0x53500` | 28 416 | `u8[111][256]` | `hue_vars` | 111 colour/hue remaps (`0..110`, row 98 all-zero in 16/16); copied with `red/green/blue_tones` (`111..113`) and `zero_pad_14` into `data:g_Pl2HueVars@0x007D6468` and indexed by `States.colorshift` via `fn:sub_004FB0C0_Pl2HueShiftGet@0x004FB0C0` ([client/compositing § D4](../specs/client/compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit)) | layout `[C]`, runtime role `[I]` |
| `0x5A400` | 256 | `u8[256]` | `red_tones` | 1 red-channel-dominant remap; `g_Pl2HueVars[111]` via `fn:sub_004FB0C0_Pl2HueShiftGet@0x004FB0C0` ([client/compositing § D4](../specs/client/compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit)) | layout `[C]`, runtime role `[I]` |
| `0x5A500` | 256 | `u8[256]` | `green_tones` | 1 green-channel-dominant remap; `g_Pl2HueVars[112]` via `fn:sub_004FB0C0_Pl2HueShiftGet@0x004FB0C0` ([client/compositing § D4](../specs/client/compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit)) | layout `[C]`, runtime role `[I]` |
| `0x5A600` | 256 | `u8[256]` | `blue_tones` | 1 blue-channel-dominant remap; `g_Pl2HueVars[113]` via `fn:sub_004FB0C0_Pl2HueShiftGet@0x004FB0C0` ([client/compositing § D4](../specs/client/compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit)) | layout `[C]`, runtime role `[I]` |
| `0x5A700` | 3 584 | `u8[14][256]` | `zero_pad_14` | 14 × 256 zero bytes in all 16/16 files (`palette.py survey`), copied as tail of `0x8000`-byte `g_Pl2HueVars` block | `[C]` |
| `0x5B500` | 65 536 | `u8[256][256]` | `extra_blend` | asymmetric 256×256 blend table; `draw_mode 6` (`fn:sub_00511D70_DdDrawModeTable@0x00511D70`, [client/compositing § D2](../specs/client/compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit)) | layout `[C]`, runtime role `[I]` |
| `0x6B500` | 256 | `u8[256]` | `darkened_shift` | 1 darkened remap (mean luminance below base palette in 16/16) | layout `[C]`, runtime role `[L]` |
| `0x6B600` | `3 × N` | `u8[N][3]` | `text_colors` | `N = 13` (39 B) in 15 files, `N = 12` (36 B) in `loading`; identical first 12 RGB triples in all 16/16 files, 15 files append `00 c8 00`; loaded into `data:g_Pl2TextColors@0x007D563C` (`ÿc0..ÿc<`, [client/fonts § C2](../specs/client/fonts.md#c-ÿc--ÿm-escape-parsing-and-pl2-colour-mapping)) | layout/values `[C]`, text-colour role `[I]` |
| `0x6B600 + 3×N` | `256 × N` | `u8[N][256]` | `text_shifts` | `N` remaps matching `text_colors` (`3 328 B` for `N = 13`, `3 072 B` for `N = 12`); rows 0 and 6 all-zero in 16/16; loaded into `data:g_Pl2TextShifts@0x007D5668` (`ÿc1..ÿc<`; slot `0` unshifted white in 2D `DDRAW_DrawFont`/`GDI_DrawFont`, [client/fonts § C2](../specs/client/fonts.md#c-ÿc--ÿm-escape-parsing-and-pl2-colour-mapping)) | layout/zero rows `[C]`, runtime role `[I]` |

- `[C]` Across `50/50` live loads covering 7 palettes (`act1`, `act3`, `act4`, `act5`, `fechar`, `loading`, `sky`),
  `fn:PALETTE_LoadAct@0x004FB1E0` copies every file-backed `.pl2` sub-table into RAM byte-for-byte while setting
  `peFlags = 0x05` (`0x004FB350`) on `base_palette` (`run:2026-12-20-client-visuals`); `fn:PALETTE_PushTables@0x004FB010`
  (`0x004FB010`) registers the 72-pointer `struct:Pl2TableSet+0x00` with the render driver, and both DirectDraw
  (`fn:sub_00511D70_DdDrawModeTable@0x00511D70`) and GDI (`fn:sub_006C8250_GdiDrawModeTable@0x006C8250`) map `draw_mode 0..7`
  identically (`[I]`, [client/compositing § D1–D2](../specs/client/compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit)).
- `[C]` The 13 shared `text_colors` triples at `0x6B600` (all 15 full files; `loading/pal.pl2` has
  entries `0..11` only): `ffffff`, `ff4d4d`, `00ff00`, `6969ff`, `c7b377`, `696969`, `000000`,
  `d0c27d`, `ffa800`, `ffff64`, `008000`, `ae00ff`, `00c800`.

## Monster colour `.dat` layouts

All 72 files under `data/global/monsters/` are flat arrays of 256-byte palette-index remaps with no
header (`palette.py survey`, `0` errors). In every map across all 72 files, index `0` maps to `0`
and index `255` maps to `255` (`[C]`).

### `monsters/<token>/cof/palshift.dat` (70 files)

| offset | size | type | name | meaning | tag |
|---|---:|---|---|---|---|
| `0x000` | 2 048 | `u8[8][256]` | `maps` | 8 palette-index remaps per monster token | layout `[C]` |

- `[C]` All 70 files are exactly 2 048 bytes (`560` maps total: `306` identity maps, `254`
  non-identity maps, `0` all-zero maps; changed bytes per map `0..186`).
- `[C]` Identity map counts by slot `0..7` across the 70 files: `[69, 69, 46, 7, 5, 23, 30, 57]`;
  only token `sk` has non-identity maps in slots 0 (68 changed bytes) and 1 (69 changed bytes).
- `[I]` `\Cof\palshift.dat` is appended to a monster's directory by `fn:sub_00477170_MonPalShiftLoad@0x00477170`
  (at `0x0047735B`; callers `0x0045F3F6` and four in `0x004774FF–0x0047751F`)
  ([data/0006 § 5](../findings/data/0006-loaded-tables-and-bundles.md#5-lutdn1-the-colour-dat-files-the-key-maps-gatewaystxt-the-npc-dialogue-files-plan-item-5)).
- `[C]` Slot selection (`0..7`): `fn:sub_00466360_ClientMonCreate@0x00466360` initializes `idx` from
  `MonStats.TransLvl < 8 ? TransLvl + 2 : 2` (so `TransLvl` `0..5` selects slots `2..7`), overrides on
  random boss, `MonStats2.Utrans[diff]`, and `SuperUniques.Utrans[diff]`, and clamps any `idx >= 30` to `2`
  (`palshift.dat` slot `2`). `fn:sub_00477530_MonPalShiftGet@0x00477530` serves slots `0..1` only for
  `necroskeleton` (`363`) and `necromage` (`364`) (`MonStats2.Utrans == 255`, `[I]`
  `fn:sub_004791B0_PetIsHostileToLocal@0x004791B0`), returning `NULL` for `0..1` on all other classes, and
  for `2..7` returns `greenMaps[idx]` when `g_LocalBloodFlag != 0` and `MonStats2.localBlood == 2`, else
  `rawMaps[idx]` (`run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals`,
  [client/compositing § F](../specs/client/compositing.md#f-monster-colour-shifts-palshiftdat-randtransformsdat-greenblooddat)).

### `monsters/randtransforms.dat` (1 file)

| offset | size | type | name | meaning | tag |
|---|---:|---|---|---|---|
| `0x0000` | 7 680 | `u8[30][256]` | `maps` | 30 palette-index remaps | layout `[C]` |

- `[C]` Exactly 7 680 bytes = `30 × 256`; all 30 maps are non-identity (`112..179` changed bytes per
  map).
- `[I]` Loaded once at client start-up by `fn:sub_00476EA0_ColorDatLoad@0x00476EA0` (string at `0x00476F00`,
  called from `0x0044E200` at `0x0044E2B9`)
  ([data/0006 § 5](../findings/data/0006-loaded-tables-and-bundles.md#5-lutdn1-the-colour-dat-files-the-key-maps-gatewaystxt-the-npc-dialogue-files-plan-item-5)).
- `[C]` Selected by `idx ∈ 8..37` (`randtransforms[idx - 8]`, fatal assert `(u32)(idx - 8) <= 29` at
  `0x00408090` line `0x160` in `fn:sub_00477530_MonPalShiftGet@0x00477530`). Random bosses (`MonsterData.flags & 0x08`
  and `!MonStats2.noUniqueShift` — plain champions `0x04` do not roll) call
  `fn:sub_00477620_MonRandTransformPick@0x00477620`, returning `(lo % 30) + 9` (`9..38`), before
  `fn:sub_00466360_ClientMonCreate@0x00466360` (`0x004666A3`) **clamps any `idx >= 30` (`0x1E`) to `2`**
  (`palshift.dat` slot `2`), silently discarding `randtransforms[22..29]` (`30..37`) on monster creation
  (`run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals`,
  [client/compositing § F](../specs/client/compositing.md#f-monster-colour-shifts-palshiftdat-randtransformsdat-greenblooddat)).

### `monsters/greenblood.dat` (1 file)

| offset | size | type | name | meaning | tag |
|---|---:|---|---|---|---|
| `0x000` | 256 | `u8[256]` | `map` | 1 palette-index remap | layout `[C]` |

- `[C]` Exactly 256 bytes; `26` indices differ from identity (`0` and `255` unchanged).
- `[I]` Loaded once at client start-up by `fn:sub_00476EA0_ColorDatLoad@0x00476EA0` (string at `0x00476F48`,
  called from `0x0044E200` at `0x0044E2B9`); a second loader `0x00476E30` has no static caller
  ([data/0006 § 5](../findings/data/0006-loaded-tables-and-bundles.md#5-lutdn1-the-colour-dat-files-the-key-maps-gatewaystxt-the-npc-dialogue-files-plan-item-5)).
- `[I]` Gated by `data:g_LocalBloodFlag@0x007A05FC == 1` (`Data\Local\Color.txt[0] == '1'` in
  `fn:sub_0044DBE0_LocalBloodInit@0x0044DBE0`; `0` in the stock English install): when active,
  `fn:sub_00477060_MonPalShiftApplyGreenBlood@0x00477060` merges non-zero entries of `greenblood.dat` onto
  `palshift.dat` `greenMaps` (`MonStats2.localBlood == 2`), `fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0`
  applies `greenblood.dat` on monster layer `S8` (`0x0F`, `MonStats2.localBlood != 0`), `UnitDraw`
  (`0x00472179`) applies it to missiles with `Missiles.LocalBlood != 0`, and overlays (`0x0046E514`) call
  `fn:sub_00477680_GetGreenBloodMap@0x00477680` when `Overlay.LocalBlood != 0` but discard its return value
  ([client/compositing § C2, § F3–F4](../specs/client/compositing.md#f-monster-colour-shifts-palshiftdat-randtransformsdat-greenblooddat)).

## Which palette an asset uses (renderer heuristic)

How the game picks a palette is code behaviour and stays `[L]`. The renderers use a documented
heuristic, `palette.palette_for_tiles()`, for DT1 and DS1 paths under `data/global/tiles/`:

| top directory | palette |
|---|---|
| `act1`, `act2`, `act3`, `act4` | same name |
| `expansion` | `act5` |
| `guild`, `arena`, anything else | `act1` |

## Tools

- `python3 -I tools/palette.py survey workspace/merged`: checks all 18 `pal.dat`, all 16 `pal.pl2`
  sub-table partitions (accounting for every byte), and all 72 monster colour `.dat` files; gate
  survey `palette` (`tools/gate/baselines/palette.txt`, `errors=0`).
- `python3 -I tools/palette.py swatch workspace/merged workspace/render/palette`: one 256×256 PNG
  per palette (16×16 swatches, index order row-major).
- `python3 -I -m unittest discover -s tools -p "test_palette.py"`: unit tests for `decode_dat`,
  `parse_pl2` and `decode_remap_table`.
