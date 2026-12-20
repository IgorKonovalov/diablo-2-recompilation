# 0002 — COF compositing, direction mapping, `.pl2` blends, item and monster palette transforms

> **Subsystem:** client/compositing
> **Question:** How does the 1.14d client resolve unit COFs (bundle cache vs loose fallback), map unit facing to COF directions, walk the 16 composite layers, select `compcode` / equipment tokens, map blend modes to `.pl2` sub-tables, and apply item colour shifts, monster `palshift.dat` / `randtransforms.dat` tints and `greenblood.dat`?
> **Date:** 2026-12-20   **Plan:** [0078](../../plans/0078-client-visuals-cof-overlays-palettes.md) Phase 2a   **Status:** answered (static reading + ADR-0015 p-code emulation; live client verification in Phase 3)

Static reading of the pinned `Game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`) plus ADR-0015 p-code emulation (`run:2026-12-20-cof-palette-emu`, `tools/cof_palette_emu.py`, `1 417` cases, `0` mismatches, `0` untraced reads/writes, `7/7` negative mutation controls failing as expected). Extends [items/0003](../items/0003-item-graphics.md) and [data/0006 §§ 4–5](../data/0006-loaded-tables-and-bundles.md#4-the-cof-bundles-plan-item-4). Struct layouts are recorded in `re/types/client_gfx.h`.

## Answer (summary)

- [I] **Two 512-bucket COF hash caches and loose `.cof` fallback (including Act V and players).** `fn:sub_0046E740_UnitCofLoad@0x0046E740` builds a loose path via `fn:sub_0064FA00_UnitBuildCofPath@0x0064FA00` → `fn:COMPOSIT_BuildCofName@0x0064F5B0`, then routes players (`type == 0`, via `fn:sub_0046D9F0_UnitGfxType@0x0046D9F0`) to `data:g_CharCofCache@0x007A8100` (which is never bundle-populated because `chars_cof.d2` is unreferenced) and monsters/objects (`type != 0`) to `data:g_ClientCofCache@0x007A78F0` (pre-populated per act by `fn:sub_0046F310_CofBundleLoadAct@0x0046F310` → `fn:sub_0046DDF0_CofBundleParse@0x0046DDF0` from `cmncof_a1..a4.d2` and `cmncof_a6.d2` for Act V). Lookup (`fn:sub_0046DC40_CofCacheFind@0x0046DC40`) strips the path to its lowercase stem and hashes it modulo 512 (`fn:sub_0046DB90_CofHashName@0x0046DB90`); any cache miss — all player COFs and every Act V monster/object COF absent from `cmncof_a6.d2` — falls back cleanly to `fn:sub_0046DCC0_CofCacheLoadLoose@0x0046DCC0`, loading the loose `%s\%s\COF\%s%s%s.COF` from MPQ (`flags |= 1`, freed on act unload by `fn:sub_0046F370_CofCacheFreeLoose@0x0046F370`). (struct:CofCache+0x0C, struct:CofCacheEntry+0x04)
- [C] **Direction-index remap and low-direction snap (ADR-0015 I/O map).** `fn:sub_00600E20_DirRemap@0x00600E20` maps a 64-step facing `dir ∈ 0..63` and any power-of-two direction count `D ∈ {1, 2, 4, 8, 16, 32, 64}` through `data:g_DirRemapTable@0x006E55A0` with exact nearest-bin rounding `((dir + 32 // D) * D // 64) % D` (`448/448` valid cases + `4/4` fatal-assert guards `0x1EC`/`0x1ED`/`0x1EE` at `0x00408090`). `fn:sub_00600CB0_DirSnap@0x00600CB0` snaps `8 → 4` and `16 → 8` through `data:g_DirSnapTables@0x006E5DA0` (`50/50` valid cases + `2/2` fatal-assert guards `0x1A0`). (run:2026-12-20-cof-palette-emu) [I] `fn:sub_004DB2E0_UnitDirResolve@0x004DB2E0` drives both for live units using `fn:sub_004DAF70_UnitDirCount@0x004DAF70` (`16` for local player unless low-dir, `8` for remote players, `MonStats2.d<mode>` for monsters, `Overlay.NumDirections` for overlays). (tbl:MonStats2.txt:dNU, tbl:Overlay.txt:NumDirections)
- [C] **Direction-major back-to-front COF layer walk (ADR-0015 I/O map).** `fn:sub_004DB110_CofOrderPtr@0x004DB110` indexes the COF order block at `0x1C + 9·L + F + (dir·F + frame)·L` (`25/25` cases, `0` mismatches, frame-major mutation fails `19/24`). (run:2026-12-20-cof-palette-emu, fmt:cof#layer-order) [I] `fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0` iterates `i = 0 .. L − 1` back-to-front over that group; COF layer bytes `+0x01..+0x04` (`b1..b4` in `fmt:cof#layer-records`) are confirmed by code reads as `shadow` (`fn:sub_004DB090_CofLayerShadow@0x004DB090`), `selectable` (`fn:sub_004DB0D0_CofLayerSelectable@0x004DB0D0`), `transparent` (`fn:sub_004DB050_CofLayerTransparent@0x004DB050`), and `trans_type` (`fn:sub_004DB140_CofLayerTransType@0x004DB140`), and header `box0..box3` (`+0x08..+0x14`) are screen-space `xmin, xmax, ymin, ymax` bounds read by culling (`fn:sub_004709A0_UnitScreenCull@0x004709A0`).
- [I] **Exact `.pl2` sub-table & draw-mode (`0..7`) mapping and pixel pipeline.** `fn:sub_004FB1E0_Pl2Load@0x004FB1E0` and `fn:sub_004FB010_Pl2BuildTableSet@0x004FB010` populate the 72-pointer `data:g_pPl2Tables@0x007C9150` from every `.pl2` sub-table offset in [palette.md](../../formats/palette.md), plus two runtime-synthesised 256-byte remaps (`1.70×` hover highlight at `0x007D6368` and `(R,0,0)` at `0x0081E568`). DirectDraw (`fn:sub_00511D70_DdDrawModeTable@0x00511D70`, `fn:sub_00511FB0_DdDrawCel@0x00511FB0`) and GDI (`fn:sub_006C8250_GdiDrawModeTable@0x006C8250`, `fn:sub_006C84B0_GdiDrawCel@0x006C84B0`) map `draw_mode` identically: `0 → 0x23500` (25% src alpha), `1 → 0x13500` (50% src alpha; also ethereal weapons & `fade`), `2 → 0x03500` (75% src alpha; also ethereal shields & projected shadows via `fn:sub_005122E0_DdDrawShadow@0x005122E0`), `3 → 0x33500` (additive), `4 → 0x43500` (multiplicative), `5 → NULL` (opaque), `6 → 0x5B500` (`extra_blend`), `7 → NULL` blend + `1.70×` hover-highlight light table. In the RLE blitter (`fn:sub_00608540_RleBlit@0x00608540`), literal pixel index `0` is remapped like any other literal byte (transparency is RLE skip runs), shift applies before light (`light[shift[px]]`) or blend (`blend[dst][shift[px]]`), and **when both `light` and `blend` are non-null, `shift` is ignored** (`0x00608780`–`0x006087B8`). (struct:Pl2TableSet+0x00)
- [C] **Item colour-shift map/code arithmetic (ADR-0015 I/O map).** `fn:ITEMGFX_GetShiftMap@0x00600C20` (`253/253` cases), `fn:ITEMGFX_PackShiftCode@0x0062A250` (`230/230` cases), and `fn:ITEMGFX_ShiftMapFromCode@0x005038D0` (`256/256` cases) are corroborated bit-for-bit: transform types `1, 2, 5, 6, 7, 8` map to `grey, grey2, greybrown, invgrey, invgrey2, invgreybrown` (row `c ∈ 0..20` at `+c·0x100`), while **`3` (`gold`) and `4` (`brown`) return `NULL`** in both copies (`allow_3_4` mutation fails `84` cases), and `type == 8` wraps `8·32 + c ≡ c (mod 256)` so `ShiftMapFromCode` decodes `code >> 5 == 0` as slot `8` (`no_wrap8` mutation fails `21` cases). (run:2026-12-20-cof-palette-emu, fmt:item-palette#which-file-serves-which-item-and-view)
- [C] **Monster `palshift.dat`, `randtransforms.dat`, and `greenblood.dat` selection (ADR-0015 I/O map + static quirk).** `fn:sub_00477530_MonPalShiftGet@0x00477530` (`84/84` cases + `2` fatal-assert guards `0x160`) maps `UnitGfxData.activePalShift` (`+0x38`): slots `0, 1` return `palshift.dat` only for `necroskeleton` (`363`) and `necroskelmage` (`364`), `NULL` for all other classes; slots `2..7` return the greenblood-overlaid `greenMaps` (`+0x804`) when `data:g_LocalBloodFlag@0x007A05FC != 0` and `MonStats2.localBlood == 2`, else `rawMaps` (`+0x004`); slots `8..37` return `data:g_RandTransforms@0x007B9580 + (idx − 8)·0x100` (fatal if `> 37`). `fn:sub_00477620_MonRandTransformPick@0x00477620` (`65/65` cases, all `30/30` residues covered) re-seeds the client monster's `unit+0x20` with `(nameSeed & 0xFFFF) + classId`, steps one LCG draw, and returns `(lo % 30) + 9` (`9..38`, never `8`). (run:2026-12-20-cof-palette-emu) [I] **Quirk (`0x004666A3`):** `fn:sub_00466360_ClientMonCreate@0x00466360` selects `idx` in priority order `MonStats.TransLvl + 2` → boss (`flags & 0x08`, `!noUniqueShift`) `MonRandTransformPick` → `MonStats2.Utrans[diff]` (`255` = pet alliance `0`/`1`) → `SuperUniques.Utrans[diff]`, and then **clamps any `idx >= 30` (`0x1E`) to `2`** (`palshift.dat` slot `2`), silently discarding `randtransforms.dat` slots `22..29` (`idx = 30..37`) for `9/30` (`30%`) of random boss rolls and for all `12` stock SuperUniques whose `Utrans ≥ 30` (including Radament `30`, Pitspawn `31`, Stormtree/Bonesaw `35`, Sarina/Ismail/Dac Farren/Baal Subject 3 `36`, Geleb/Thresh Socket `37`, Wyand/Anodized Elite `38`). (tbl:MonStats.txt:TransLvl, tbl:MonStats2.txt:Utrans, tbl:SuperUniques.txt:Utrans)

## Leads used

None. All claims derive directly from `Game.exe` disassembly/decompilation, ADR-0015 p-code emulation (`run:2026-12-20-cof-palette-emu`), and the local game data tables/files surveyed in Plan 0078 Phase 1. No community documentation or third-party source was consulted.

## Functions

All newly named symbols remain confidence `I` in `re/symbols.csv` (ADR-0015 scratch emulation confirms the I/O map, not live caller wiring; review rule 14).

| Address | Name | Role | Tag |
|---|---|---|---|
| `0x0044DBE0` | `sub_0044DBE0_LocalBloodInit` | opens `Data\Local\Color.txt`; if first byte is `'1'`, sets `g_LocalBloodFlag = 1` | I |
| `0x0044DC60` | `sub_0044DC60_GetLocalBloodFlag` | returns `g_LocalBloodFlag` (`0x007A05FC`) | I |
| `0x0044DCD0` | `sub_0044DCD0_ClientDifficulty` | returns client difficulty byte (`0..2`) | I |
| `0x00463E10` | `sub_00463E10_UnitGetGfxData` | returns `unit+0x54` (`UnitGfxData *`) or `NULL` | I |
| `0x00463E20` | `sub_00463E20_UnitSetBasePalShift` | wrapper calling `sub_0046F1C0_GfxSetBasePalShift` | I |
| `0x00463E80` | `sub_00463E80_UnitSetActivePalShift` | wrapper calling `sub_0046F220_GfxSetActivePalShift` | I |
| `0x00463EB0` | `sub_00463EB0_UnitGetActivePalShift` | wrapper calling `sub_0046F250_GfxGetActivePalShift` | I |
| `0x0046D9F0` | `sub_0046D9F0_UnitGfxType` | effective display unit type (resolves shape-shift via `UNIT_AnimTransform`) | I |
| `0x0046DA60` | `sub_0046DA60_UnitGfxMode` | effective display unit mode (resolves shape-shift) | I |
| `0x0046DB90` | `sub_0046DB90_CofHashName` | asserts `len <= 7`, returns 9-bit folded hash (`& 0x1FF`) of COF stem | I |
| `0x0046DBF0` | `sub_0046DBF0_CofExtractStem` | extracts stem between last `\` and `.` from a `.COF` path | I |
| `0x0046DC40` | `sub_0046DC40_CofCacheFind` | lowercases stem, hashes mod 512, searches `CofCache.buckets` | I |
| `0x0046DCC0` | `sub_0046DCC0_CofCacheLoadLoose` | loose `.cof` fallback via `FILE_LoadWhole`, asserts `dirs <= 0x40`, sets `flags |= 1` | I |
| `0x0046E570` | `sub_0046E570_UnitGetCofData` | finds mode in `UnitGfxData.cofList` and returns `entry->cofData` | I |
| `0x0046E5A0` | `sub_0046E5A0_UnitFindCofNode` | finds `(mode, wclass)` node in `UnitGfxData.cofList` | I |
| `0x0046E740` | `sub_0046E740_UnitCofLoad` | builds COF path, selects `g_CharCofCache` vs `g_ClientCofCache`, cache-hit or loose load | I |
| `0x0046E8D0` | `sub_0046E8D0_MonCofLoad` | monster COF loader (`MonModeAllowed` gate → `UnitCofLoad`) | I |
| `0x0046E980` | `sub_0046E980_ObjCofLoad` | object COF loader (`Objects.Mode[m]` gate → `UnitCofLoad`) | I |
| `0x0046F1C0` | `sub_0046F1C0_GfxSetBasePalShift` | stores `UnitGfxData.basePalShift` (`+0x34`) | I |
| `0x0046F220` | `sub_0046F220_GfxSetActivePalShift` | stores `UnitGfxData.activePalShift` (`+0x38`) | I |
| `0x0046F250` | `sub_0046F250_GfxGetActivePalShift` | reads `UnitGfxData.activePalShift` (`+0x38`) | I |
| `0x0046F370` | `sub_0046F370_CofCacheFreeLoose` | frees heap-allocated (`flags & 1`) loose entries across all 512 buckets | I |
| `0x0046F440` | `sub_0046F440_CofActUnload` | unloads `g_ClientCofCache` bundle buffer and loose entries on act change | I |
| `0x0046F490` | `sub_0046F490_MonBuildLooseCofPath` | builds `DATA\GLOBAL\MONSTERS\<tok>\COF\<tok><mode><wclass>.COF` for preload | I |
| `0x0046F650` | `sub_0046F650_MonPreloadCofCels` | preloads a monster mode's COF and per-layer DCC cels | I |
| `0x0046FA80` | `sub_0046FA80_UnitEnsureCof` | dispatches COF load by effective unit type (0 player, 1 monster, 2 object) | I |
| `0x00470200` | `sub_00470200_GfxCacheInit` | zeroes both COF caches, allocates monster dir-cache table, calls `GfxTokenTablesInit` | I |
| `0x004709A0` | `sub_004709A0_UnitScreenCull` | screen-bounds culling using COF header `box0..box3` (`+0x08..+0x14`) | I |
| `0x00470EC0` | `sub_00470EC0_CompositeUnitDraw` | main in-game composite unit draw: pre-overlays, layer order walk, blends, shifts, post-overlays | I |
| `0x00471620` | `sub_00471620_UnitShadowDraw` | composite shadow pass: skips `NOSHADOW`/`invis`, walks layers with COF `shadow` flag (`b1`) | I |
| `0x00477030` | `sub_00477030_MonPalShiftFind` | searches `g_MonPalShiftList` linked list by `classId` | I |
| `0x00477060` | `sub_00477060_MonPalShiftApplyGreenBlood` | builds `greenMaps` (`+0x804`) by composing `rawMaps` through non-zero entries of `g_pGreenBlood` | I |
| `0x00477530` | `sub_00477530_MonPalShiftGet` | resolves monster unit → `palshift.dat` raw/green map or `randtransforms.dat` map (emulated `[C]` map) | I |
| `0x00477620` | `sub_00477620_MonRandTransformPick` | re-seeds `unit+0x20` with `(nameSeed & 0xFFFF) + classId`, 1 LCG step, returns `(lo % 30) + 9` (emulated `[C]` map) | I |
| `0x00477680` | `sub_00477680_GetGreenBloodMap` | returns `g_pGreenBlood` (`0x007BB384`) | I |
| `0x004791B0` | `sub_004791B0_PetIsHostileToLocal` | checks pet owner alliance for `Utrans == 255` skeleton tint (`0` allied vs `1` hostile) | I |
| `0x004DA790` | `sub_004DA790_GfxTokenTablesInit` | caches 4-char tokens from `Composit`, `PlrMode`, `MonMode`, `ObjMode`, `ArmType` | I |
| `0x004DAD50` | `sub_004DAD50_OverlayNumDirs` | reads `Overlay.NumDirections` (`+0x80`), default `1` | I |
| `0x004DAD80` | `sub_004DAD80_PlrWeaponLayerOverride` | crossbow/bow dual-hand override (`xbw`/`bow`) and Holy Shield (`state 101`) `"hsh "` override on layer 7 | I |
| `0x004DAF70` | `sub_004DAF70_UnitDirCount` | returns active direction count for player (`16`/`8`), monster (`MonStats2.d<mode>`), missile, overlay | I |
| `0x004DB050` | `sub_004DB050_CofLayerTransparent` | reads COF layer record `+0x03` (`b3`: transparent flag) | I |
| `0x004DB090` | `sub_004DB090_CofLayerShadow` | reads COF layer record `+0x01` (`b1`: shadow flag) | I |
| `0x004DB0D0` | `sub_004DB0D0_CofLayerSelectable` | reads COF layer record `+0x02` (`b2`: selectable flag) | I |
| `0x004DB110` | `sub_004DB110_CofOrderPtr` | returns `&cof[0x1C + 9·L + F + (dir·F + frame)·L]` (emulated `[C]` map) | I |
| `0x004DB140` | `sub_004DB140_CofLayerTransType` | reads COF layer record `+0x04` (`b4`: blend mode `0..6`, default `5`) | I |
| `0x004DB180` | `sub_004DB180_UnitIsComposite` | true iff `unit != NULL` and `unit->type ∈ {0, 1, 2}` | I |
| `0x004DB290` | `sub_004DB290_UnitDirSnapLow` | calls `sub_00600CB0_DirSnap` when `8→4` or `16→8` low-dir snapping applies | I |
| `0x004DB2E0` | `sub_004DB2E0_UnitDirResolve` | resolves unit facing `0..63` → COF direction via `UnitDirCount`, `UnitDirSnapLow`, `DirRemap` | I |
| `0x004DB360` | `sub_004DB360_LayerBlendOverride` | overrides layer `draw_mode` for stat `181` (`fade`), item `Trans`/`TransTbl`, and ethereal (`0x400000`) | I |
| `0x004DB670` | `sub_004DB670_UnitLayerSelectable` | screen-cull + COF `selectable` flag check (`sub_004DB0D0_CofLayerSelectable`) | I |
| `0x004DBB50` | `sub_004DBB50_GfxDescBuild` | fills `GfxCelDesc` fields and calls `sub_004DB7B0_GfxDescFromUnit` | I |
| `0x004DBB80` | `sub_004DBB80_MonPreloadDescBuild` | fills `GfxCelDesc` for monster preload using `sub_00664930_MonStatsComponentCode` | I |
| `0x004F6450` | `sub_004F6450_DrvDrawCelPerspective` | indirect dispatch to active render driver vtable `+0x80` (perspective draw) | I |
| `0x004F6480` | `sub_004F6480_DrvDrawCel` | indirect dispatch to active render driver vtable `+0x84` (2D cel draw) | I |
| `0x004F6540` | `sub_004F6540_DrvDrawShadow` | indirect dispatch to active render driver vtable `+0x90` (shadow draw) | I |
| `0x004FB010` | `sub_004FB010_Pl2BuildTableSet` | builds the 72-pointer `Pl2TableSet` and registers it with the active render driver | I |
| `0x004FB0C0` | `sub_004FB0C0_Pl2HueShiftGet` | returns `&g_Pl2HueVars[idx * 0x100]` (`pl2 + 0x53500`, used for `States.colorshift`) | I |
| `0x004FB1E0` | `sub_004FB1E0_Pl2Load` | loads `pal.pl2`, splits every sub-table into static buffers, builds `1.70×` hover and red-only remaps | I |
| `0x005032B0` | `sub_005032B0_UiCofOrderPtr` | UI character-select copy of `CofOrderPtr` (`0x1C + 9·L + F + (dir·F + frame)·L`) | I |
| `0x00503920` | `sub_00503920_UiDirToFacing` | UI inverse direction lookup in `g_UiDirToFacingTable` (`0x006DCA60`) | I |
| `0x00511D70` | `sub_00511D70_DdDrawModeTable` | DirectDraw `draw_mode` (`0..7`) → `.pl2` blend table pointer and mode-kind word | I |
| `0x00511FB0` | `sub_00511FB0_DdDrawCel` | DirectDraw cel draw: selects `lightLevels[light>>3]` (or `hoverHighlight` for mode 7) and blend table | I |
| `0x005122E0` | `sub_005122E0_DdDrawShadow` | DirectDraw shadow projection using `Pl2TableSet.alpha75` (`pl2 + 0x03500`) when blended shadows enabled | I |
| `0x00600CB0` | `sub_00600CB0_DirSnap` | `8→4` and `16→8` direction-snap lookup in `g_DirSnapTables` (emulated `[C]` map) | I |
| `0x00600E20` | `sub_00600E20_DirRemap` | 64-facing → COF direction lookup in `g_DirRemapTable` (emulated `[C]` map) | I |
| `0x006014C0` | `sub_006014C0_CelBlitDispatch` | vertical clip and dispatch through `g_CelBlitTable` (`0x006E3688`) | I |
| `0x00608540` | `sub_00608540_RleBlit` | RLE pixel blitter applying `shift_map`, `light_table`, and 256×256 `blend_table` | I |
| `0x0064F380` | `sub_0064F380_UnitWeaponClass` | resolves unit weapon class (with shape-shift handling) via `COMPOSIT_WeaponClass` | I |
| `0x0064FA00` | `sub_0064FA00_UnitBuildCofPath` | resolves shape-shift and calls `COMPOSIT_BuildCofName` for a unit | I |
| `0x006C8250` | `sub_006C8250_GdiDrawModeTable` | GDI `draw_mode` (`0..7`) → `.pl2` blend table pointer (identical to DirectDraw) | I |
| `0x006C84B0` | `sub_006C84B0_GdiDrawCel` | GDI cel draw (same light/blend selection as DirectDraw) | I |

Data globals: `data:g_UiDirToFacingTable@0x006DCA60`, `data:g_CelBlitTable@0x006E3688`, `data:g_DirRemapTable@0x006E55A0`, `data:g_DirSnapTables@0x006E5DA0`, `data:g_DdDrawModeKinds@0x0072F7D0`, `data:g_GdiDrawModeKinds@0x0074C5A0`, `data:g_LocalBloodFlag@0x007A05FC`, `data:g_CharCofCache@0x007A8100`, `data:g_MonPalShiftIndex@0x007B9578`, `data:g_MonPalShiftList@0x007B957C`, `data:g_RandTransforms@0x007B9580`, `data:g_HasRandTransforms@0x007BB380`, `data:g_pGreenBlood@0x007BB384`, `data:g_pPl2Tables@0x007C9150`, `data:g_Pl2HueVars@0x007D6468`.

## Walkthrough

### 1. COF resolution: bundle cache vs loose `.cof` fallback (including Act V)

```mermaid
flowchart TD
  U["Unit (type, class, mode, wclass)"] --> T["UnitGfxType (shape-shift resolved)"]
  T --> P["UnitBuildCofPath -> COMPOSIT_BuildCofName"]
  P --> S{"Effective type == 0 (player)?"}
  S -- "yes" --> C1["g_CharCofCache (0x007A8100, never bundled)"]
  S -- "no" --> C2["g_ClientCofCache (0x007A78F0, act bundle)"]
  C1 --> F["CofCacheFind (stem, lower, hash mod 512)"]
  C2 --> F
  F -- "hit" --> R["Link into UnitGfxData.cofList (+0x28)"]
  F -- "miss" --> L["CofCacheLoadLoose (MPQ loose .COF, flags |= 1)"]
  L --> R
```

- [I] **Two separate 512-bucket hash caches (`0x80C` B each).** `fn:sub_00470200_GfxCacheInit@0x00470200` zeroes both `data:g_ClientCofCache@0x007A78F0` and `data:g_CharCofCache@0x007A8100` (`struct:CofCache+0x00`). On each act load, `fn:sub_0046F310_CofBundleLoadAct@0x0046F310` opens `DATA\GLOBAL\<g_CofBundleNames[act]>` (`cmncof_a1..a4.d2` for Acts I–IV, `cmncof_a6.d2` for Act V) and calls `fn:sub_0046DDF0_CofBundleParse@0x0046DDF0` into `data:g_ClientCofCache@0x007A78F0` only (`0x0046F310`–`0x0046F360`). On act unload, `fn:sub_0046F440_CofActUnload@0x0046F440` calls `fn:sub_0046F370_CofCacheFreeLoose@0x0046F370` to free heap-allocated loose entries (`flags & 1`), frees the bundle buffer, and zeroes `data:g_ClientCofCache@0x007A78F0`.
- [I] **Cache lookup and loose fallback.** `fn:sub_0046FA80_UnitEnsureCof@0x0046FA80` dispatches by effective display type (`0` → `fn:sub_0046E740_UnitCofLoad@0x0046E740`, `1` → `fn:sub_0046E8D0_MonCofLoad@0x0046E8D0`, `2` → `fn:sub_0046E980_ObjCofLoad@0x0046E980`). `UnitCofLoad` builds the full loose path `DATA\GLOBAL\{CHARS,MONSTERS,OBJECTS}\<tok>\COF\<tok><mode><wclass>.COF` via `fn:sub_0064FA00_UnitBuildCofPath@0x0064FA00` → `fn:COMPOSIT_BuildCofName@0x0064F5B0` (`param_8 = 1`), selects `data:g_CharCofCache@0x007A8100` when `fn:sub_0046D9F0_UnitGfxType@0x0046D9F0` is `0` else `data:g_ClientCofCache@0x007A78F0`, and calls `fn:sub_0046DC40_CofCacheFind@0x0046DC40`. `CofCacheFind` extracts the stem between the last `\` and `.` (`fn:sub_0046DBF0_CofExtractStem@0x0046DBF0`), lowercases it, hashes with `fn:sub_0046DB90_CofHashName@0x0046DB90` (asserting `len <= 7`, 9-bit fold of `0x00413CE0` `& 0x1FF`), and compares the 8-byte name word pair (`struct:CofCacheEntry+0x0C`). On miss, `fn:sub_0046DCC0_CofCacheLoadLoose@0x0046DCC0` loads the loose `.COF` from MPQ (`FILE_LoadWhole`), asserts `cof[2] <= 0x40`, marks `entry->flags |= 1`, and inserts it at the bucket head (`0x0046DCC0`–`0x0046DDE8`).
- [C] **What Act V actually gets from `cmncof_a6.d2` vs loose `.cof` (data check).** Surveying all eight bundles in `workspace/merged/data/global/` confirms `cmncof_a6.d2` holds `650` COF records including `64` expansion-monster COFs (versus `25` in the unreferenced `cmncof_a5.d2`, `789` records total; `401` names overlap, `249` unique to `a6`, `388` unique to `a5`). Every expansion monster/object COF absent from `cmncof_a6.d2` — and all `756` player `.cof` files since `chars_cof.d2` is never loaded into `data:g_CharCofCache@0x007A8100` — hits `fn:sub_0046DCC0_CofCacheLoadLoose@0x0046DCC0` cleanly on first draw. (fmt:cofbundle#files, fn:sub_0046F310_CofBundleLoadAct@0x0046F310)
- [I] **Mode token remaps in COF path building.** `fn:COMPOSIT_BuildCofName@0x0064F5B0` remaps player modes `18` (`KK`) and `19` (`SQ`) to `gh` (`0x00745900`, count `2` at `0x00745910`) and monster mode `13` (`KB`) to `gh` (`0x00745914`, count `1` at `0x0074591C`; duplicated in preload helper `fn:sub_0046F490_MonBuildLooseCofPath@0x0046F490` at `0x00712B04`). For player mode `11` (`S1`), any weapon class outside `{1hs, 1ht, 1js, 1jt, 1ss, 1st}` is forced to `hth` (`0x0064F6BA`–`0x0064F6EE`). Monster modes `0` (`DT`) and `12` (`DD`) force `hth` unless `MonStats2.compositeDeath` (`+0x006` bit 0) is set (`0x0064F7B0`, `0x0064F0C8`). (tbl:MonStats2.txt:compositeDeath)

### 2. Direction-index mapping (`0..63` → COF direction `1, 2, 4, 8, 16, 32, 64`)

```c
// fn:sub_00600E20_DirRemap@0x00600E20 (trimmed)
uint32_t DirRemap(uint32_t facing /*0..63*/, uint32_t num_dirs) {
    assert(facing < 0x40);                              // fatal line 0x1EC
    int log2 = BitIndex1Based(num_dirs);                // 0x00517ABB: 0 if 0, else ctz(num_dirs)+1
    assert(log2 < 8);                                   // fatal line 0x1ED
    assert(popcount(num_dirs) == 1);                    // fatal line 0x1EE
    return g_DirRemapTable[log2][facing];               // 0x006E55A0 + (log2*64 + facing)*4
}
```

- [C] **Exact direction-remap formula (ADR-0015 I/O map).** Across all `7 × 64 = 448` valid `(facing, D)` pairs (`D ∈ {1, 2, 4, 8, 16, 32, 64}`, `facing ∈ 0..63`), `fn:sub_00600E20_DirRemap@0x00600E20` returns the exact nearest-bin rounding formula `((facing + 32 // D) * D // 64) % D` (`448/448` matches, `0` mismatches; truncating without `+ 32 // D` fails `160` cases). Invalid inputs (`facing = 64`, `D = 0`, `D = 3`, `D = 128`) reach fatal assert `0x00408090` with lines `0x1EC`, `0x1EE`, `0x1EE`, `0x1ED` (`4/4` matches). (data:g_DirRemapTable@0x006E55A0, run:2026-12-20-cof-palette-emu)
- [C] **Low-direction facing snap (ADR-0015 I/O map).** `fn:sub_00600CB0_DirSnap@0x00600CB0` maps an `8`-dir index to `4` directions via `{1, 1, 3, 3, 5, 5, 7, 7}` (`flag = 0`, `0x006E5DA0`) or `{3, 3, 5, 5, 7, 7, 1, 1}` (`flag ≠ 0`, `0x006E5DB8`), and a `16`-dir index to `8` directions via `{0, 0, 2, 2, 4, 4, 6, 6, 8, 8, 10, 10, 12, 12, 14, 14}` (`flag = 0`, `0x006E5DA8`) or `{2, 2, 4, 4, 6, 6, 8, 8, 10, 10, 12, 12, 14, 14, 0, 0}` (`flag ≠ 0`, `0x006E5DC0`); all other `(from, to)` pairs return `0`, and `idx >= from` hits fatal assert `0x00408090` line `0x1A0` (`52/52` cases matched). (data:g_DirSnapTables@0x006E5DA0, run:2026-12-20-cof-palette-emu)
- [I] **Live unit direction resolution.** `fn:sub_004DB2E0_UnitDirResolve@0x004DB2E0` checks `facing < 64` (else `out_dirs = 1, out_cof_dir = 0`), queries `req_dirs = UnitDirCount(unit, mode)` (`fn:sub_004DAF70_UnitDirCount@0x004DAF70`: `16` for local player when `0x007A8928 == 0`, `8` for remote players, `MonStats2.d<mode>` (`+0xF4 + mode`) for monsters — halved `8 → 4` if the monster mode's dir-cache entry at `0x007A80FC` is 0, `Missiles+0x1A0` for missiles, `fn:sub_004DAD50_OverlayNumDirs@0x004DAD50` for overlays), optionally snaps `facing` when `cof_dirs == 8 && req_dirs == 4` or `cof_dirs == 16 && req_dirs == 8` via `fn:sub_004DB290_UnitDirSnapLow@0x004DB290`, and calls `fn:sub_00600E20_DirRemap@0x00600E20(facing, cof_dirs)`. The UI character-select renderer (`fn:sub_00503BA0_CompositeDraw@0x00503BA0`) instead maps a COF direction index back to a 64-facing via `fn:sub_00503920_UiDirToFacing@0x00503920` and `data:g_UiDirToFacingTable@0x006DCA60` (`dir * (64 / D)`).

### 3. 16-layer `Composit` priority walk, COF header/layer fields, and `compcode` token selection

- [C] **Direction-major layer order pointer (ADR-0015 I/O map).** `fn:sub_004DB110_CofOrderPtr@0x004DB110(cof, dir, frame)` returns `cof + 0x1C + 9·L + F + (dir·F + frame)·L` (`L = cof[0]`, `F = cof[1]`), or `0` for `cof == NULL` (`25/25` cases matched; frame-major mutation fails `19/24`). (run:2026-12-20-cof-palette-emu) [I] `fn:sub_005032B0_UiCofOrderPtr@0x005032B0` uses the identical expression for character-select rendering.
- [I] **Back-to-front draw walk and special components `S7`/`S8`.** `fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0` draws `PreDraw = 1` overlays first (`0x00470FDF`), loops `i = 0 .. L − 1` over `order[i]` (`0x00471190`–`0x004713FE`), and draws `PreDraw = 0` overlays afterwards (`0x0047141C`). Within the loop:
  - Layer `0x0E` (`S7`, index 14): does not draw a sprite; instead checks the unit's attached/linked unit (`0x004639D0`) and, if it is a missile or carries state `143` (`attached`), recursively renders that attached unit at this exact depth slot via `0x004DC7B0(1)` (`0x004711B5`–`0x004711D5`).
  - Layer `0x0F` (`S8`, index 15): clears the unit's monster/state palette shift (`shift = NULL`) and, for a monster with `MonStats2.localBlood != 0` and `g_LocalBloodFlag != 0`, substitutes `g_pGreenBlood` (`0x004711C2`–`0x004711E6`).
  - Every layer other than `0x0E` builds a `struct:GfxCelDesc+0x00` via `fn:sub_004DBB50_GfxDescBuild@0x004DBB50` → `fn:sub_004DB7B0_GfxDescFromUnit@0x004DB7B0`, resolves blend override (`fn:sub_004DB360_LayerBlendOverride@0x004DB360`), worn-item shift (`fn:sub_004DB570_WornLayerShift@0x004DB570`), and COF `transparent`/`trans_type`, and submits to `fn:sub_004F6480_DrvDrawCel@0x004F6480` (or `fn:sub_004F6450_DrvDrawCelPerspective@0x004F6450` for perspective wall-aligned objects).
- [I] **COF header and layer bytes resolved from code (`fmt:cof#layer-records`).**
  - Header `+0x08..+0x14` (`box0..box3`, `s32`): screen-space `xmin, xmax, ymin, ymax` relative to the unit's anchor point; read by screen culling `fn:sub_004709A0_UnitScreenCull@0x004709A0` and hit-box testing (`0x00470860`, padded by `±16` px).
  - Layer `+0x01` (`b1`): `shadow` flag — read only by `fn:sub_004DB090_CofLayerShadow@0x004DB090` from `fn:sub_00471620_UnitShadowDraw@0x00471620` (`0x004719B1`), which walks `order[0..L-1]` and projects every layer with `b1 != 0` through `fn:sub_004F6540_DrvDrawShadow@0x004F6540`.
  - Layer `+0x02` (`b2`): `selectable` flag — read by `fn:sub_004DB0D0_CofLayerSelectable@0x004DB0D0` from `fn:sub_004DB670_UnitLayerSelectable@0x004DB670` (`0x004DB7A3`).
  - Layer `+0x03` (`b3`): `transparent` flag — read by `fn:sub_004DB050_CofLayerTransparent@0x004DB050` in `fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0` (`0x00471266`). When non-zero (and not overridden by `LayerBlendOverride` or translucency parameter `param_2`), the layer's draw mode is taken from `b4`.
  - Layer `+0x04` (`b4`): `trans_type` (`0..6`, default `5`) — read by `fn:sub_004DB140_CofLayerTransType@0x004DB140` (`0x004712D0`).
  - Layer `+0x05..+0x08` (`wclass`): per-layer 3-char weapon class copied into `GfxCelDesc.wclassToken` (`+0x28`) by `fn:sub_004DB7B0_GfxDescFromUnit@0x004DB7B0` (`0x004DBA48`).
- [I] **`compcode` and equipment token resolution (`fn:sub_004DB7B0_GfxDescFromUnit@0x004DB7B0`).** Startup `fn:sub_004DA790_GfxTokenTablesInit@0x004DA790` caches the 4-char tokens of all 16 `Composit` rows (`0x007C8920`), 20 `PlrMode` (`0x007C88D0`), 16 `MonMode` (`0x007C8980`), 8 `ObjMode` (`0x007C8960`), and 3 `ArmType` (`0x007C89C0`: `lit`, `med`, `hvy`). For each layer `c ∈ 0..15`:
  - **Players (`type == 0`):** armour-part layers `{1 TR, 2 LG, 3 RA, 4 LA, 8 S1, 9 S2}` (`sub_0064F420_LayerIsArmorPart`) take `lit` in death/dead modes (`0`, `17`), else `ArmType[ArmorPartForLayer(c, torso_item->rArm..lSPad)]` (`0x004DB9F0`–`0x004DBA40`). Other layers first query `fn:sub_004DAD80_PlrWeaponLayerOverride@0x004DAD80`: if the player's weapon class (`fn:sub_0064F380_UnitWeaponClass@0x0064F380` → `fn:COMPOSIT_WeaponClass@0x0064F060`: Barbarian dual-wield produces `1js`/`1jt`/`1ts`/`1ss`, Assassin dual-claw produces `ht2`, two-handed vs one-handed selects `2handedwclass` vs `wclass`) is `xbw` on RH/LH (`5`/`6`), both hands draw the RH weapon's `alternategfx`/`code`; if `bow` on RH (`5`), RH draws `lit`; if layer `7` (`SH`) and state `101` (`holyshield`) is active with a shield equipped, layer `7` draws `"hsh "`. Otherwise the equipped item in that layer supplies `alternategfx` else `code` (`0x006285F0`), falling back to `"lit "` (`0x004DB9B0`–`0x004DB9EF`).
  - **Monsters (`type == 1`):** reads the monster's pre-rolled variant index `MonsterData+0x04 + c` (`0x004DA770`, chosen on the server by `sub_005739D0_MonComponentsPick` and transmitted in `sub_0045F190_ClientMonAssign`), then maps `(unit, c, variant)` via `fn:sub_00664860_MonComponentCode@0x00664860` (`MonStats2` count `+0x15+c`, `compcode` index `+0x26+12c+v` → `COMPCODE_GetCode`, with Act II hardcoded tables `0x007489A8`/`0x00748A18` when `0x00463900` returns `0` or `0xAA`). In modes `0` (`DT`) and `12` (`DD`), `MonComponentCode` is only queried if `MonStats2.compositeDeath` is set; otherwise `partToken` stays `"lit "` (`0x004DB910`–`0x004DB942`). Monster preload (`fn:sub_0046F650_MonPreloadCofCels@0x0046F650` → `fn:sub_004DBB80_MonPreloadDescBuild@0x004DBB80`) uses `fn:sub_00664930_MonStatsComponentCode@0x00664930` for each pre-rolled region variant set.
  - **Objects (`type == 2`):** `partToken` always stays `"lit "`, with mode token from `ObjMode` (`0x007C8960`) and `wclass` `"hth "` (`0x004DB948`–`0x004DB958`).

### 4. `.pl2` sub-table loading, draw modes `0..7`, ethereal/shadow overrides, and pixel blitter

- [I] **Complete `.pl2` partition loaded by `fn:sub_004FB1E0_Pl2Load@0x004FB1E0` and indexed by `fn:sub_004FB010_Pl2BuildTableSet@0x004FB010`.** Every single byte offset surveyed in [palette.md](../../formats/palette.md) is matched directly by `Pl2Load` and exposed through `data:g_pPl2Tables@0x007C9150` (`struct:Pl2TableSet+0x00`):

| `draw_mode` | `Pl2TableSet` slot | `.pl2` file offset | `g_DdDrawModeKinds` | Visual role (code + data) | Tag |
|---:|---|---|---|---|---|
| `0` | `[2]` (`+0x008`) | `0x23500` (`alpha_blends[2]`) | `2` | 25% src + 75% dst alpha blend | [I] (`0x00511D70`, `0x004FB010`) |
| `1` | `[1]` (`+0x004`) | `0x13500` (`alpha_blends[1]`) | `2` | 50% src + 50% dst alpha blend; ethereal RH/LH (`0x400000`), `fade` stat `181`, occluded unit (`param_2 != 0`) | [I] (`0x00511D70`, `0x004DB360`, `0x00471391`) |
| `2` | `[0]` (`+0x000`) | `0x03500` (`alpha_blends[0]`) | `2` | 75% src + 25% dst alpha blend; ethereal SH (`0x400000`); projected shadows (`0x005122E0`) | [I] (`0x00511D70`, `0x004DB360`, `0x00512359`) |
| `3` | `[65]` (`+0x104`) | `0x33500` (`additive_blend`) | `1` | additive / screen luminance (`min(255, src + dst)`); most `Overlay.txt` rows (`284/293`) | [I] (`0x00511D70`, `0x004FB010`) |
| `4` | `[66]` (`+0x108`) | `0x43500` (`mult_blend`) | `1` | multiplicative (`(src * dst) / 255`) | [I] (`0x00511D70`, `0x004FB010`) |
| `5` | `NULL` (`0`) | — | `0` | normal opaque draw (`lightLevels[light >> 3]` from `pl2 + 0x00400`) | [I] (`0x00511D70`, `0x00512042`) |
| `6` | `[67]` (`+0x10C`) | `0x5B500` (`extra_blend`) | `1` | asymmetric `extra_blend` (luminance-alpha / screen) | [I] (`0x00511D70`, `0x004FB010`) |
| `7` | `NULL` + `[70]` (`+0x118`) | runtime `0x007D6368` (`1.70×` RGB) | `0` | hovered/selected unit highlight (opaque, `light_table` overridden to `hoverHighlight`; light byte also doubled and clamped `0x40..0xFF` at `0x004712AB`) | [I] (`0x00512049`, `0x004FB370`) |

- [I] **DirectDraw and GDI agree identically; `draw_mode = 8` reads past the 8-entry mode-kind table.** `fn:sub_00511D70_DdDrawModeTable@0x00511D70` (`data:g_DdDrawModeKinds@0x0072F7D0`) and `fn:sub_006C8250_GdiDrawModeTable@0x006C8250` (`data:g_GdiDrawModeKinds@0x0074C5A0`) have identical switch bodies and identical first 8 mode-kind words `{2, 2, 2, 1, 1, 0, 1, 0}`. One stock overlay row (`Overlay[157]` `tentacleheadbloodripple`) sets `Trans = 8`: the switch hits `default` (`blend_table = NULL`, opaque), while `g_DdDrawModeKinds[8]` reads the adjacent constant `0x00FFFFFF` (which `fn:sub_00511FB0_DdDrawCel@0x00511FB0` overwrites locally at `[ebp+0x0C]` without passing it to `fn:sub_006014C0_CelBlitDispatch@0x006014C0`).
- [I] **Layer blend override priority (`fn:sub_004DB360_LayerBlendOverride@0x004DB360` + `fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0`).** For each non-`S7` layer:
  1. `LayerBlendOverride` first checks stat `181` (`fade`, `0xB5`): for players, any non-zero value sets `draw_mode = 1`; for monsters, `1..15` sets `draw_mode = 1`, while `>= 16` sets `draw_mode = 1` only if an item in the monster's inventory carries the ethereal flag `0x400000` (`0x004DB390`–`0x004DB41C`).
  2. Next, if the layer's item record has `Trans (+0x12C) != 0`, sets `draw_mode = TransTbl (+0x12D)` (`0x004DB422`–`0x004DB443`).
  3. Next, for players, if the equipped item on layer `5` (RH) or `6` (LH) has flag `0x400000` (ethereal), sets `draw_mode = 1` (50% alpha); if layer `7` (SH) has flag `0x400000`, sets `draw_mode = 2` (75% alpha) (`0x004DB485`–`0x004DB535`).
  4. Back in `CompositeUnitDraw`: occluded draw (`param_2 != 0`) forces `draw_mode = 1`; else if `LayerBlendOverride` returned `0` and COF `transparent (b3) != 0`, `draw_mode = CofLayerTransType (b4)`; else if hovered (`0x00464370 != 0`) and `b3 == 0`, `draw_mode = 7` (with light doubled and clamped `0x40..0xFF`); else `draw_mode = 5` (opaque).
- [I] **State hue shifts (`States.colorshift`).** `fn:sub_004FB1E0_Pl2Load@0x004FB1E0` copies `0x8000` bytes (`128 × 256` B = `hue_vars[0..110]` + `red/green/blue_tones` `111..113` + 14 zero rows) from `pl2 + 0x53500` into `data:g_Pl2HueVars@0x007D6468`. `fn:sub_004FB0C0_Pl2HueShiftGet@0x004FB0C0(idx)` returns `&g_Pl2HueVars[idx * 0x100]`. When `unit+0x6C` (`colorshift`, maintained by `0x004D97F0` from the active state with maximum `States.colorpri`) is non-zero, `CompositeUnitDraw` (`0x0047101C`) uses it in place of the monster `palshift.dat` / `randtransforms.dat` table.
- [I] **Per-pixel blitter order and pixel-0 handling (`fn:sub_00608540_RleBlit@0x00608540`).** `fn:sub_006014C0_CelBlitDispatch@0x006014C0` dispatches through `data:g_CelBlitTable@0x006E3688` (index `0` → `RleBlit` `0x00608540`, `2` → `0x00606B50`, `4` → `0x00606B00`). In `RleBlit`, bytes `>= 0x80` are RLE transparent skips (`0x80` = end of row), and bytes `< 0x80` are literal pixel counts. Every literal pixel byte `px` — **including a literal `0` byte if present** (no `px == 0` guard exists) — is transformed as:
  - `light == NULL, blend == NULL, shift != NULL`: `dst = shift[px]` (`0x006086D0`)
  - `light == NULL, blend != NULL, shift != NULL`: `dst = blend[dst * 256 + shift[px]]` (`0x006086F8`)
  - `light != NULL, blend == NULL, shift != NULL`: `dst = light[shift[px]]` (`0x00608762` — **shift before light**)
  - `light != NULL, blend != NULL`: `dst = blend[dst * 256 + light[px]]` (`0x00608795` — **`shift` is dropped** when both `light` and `blend` are non-null!)

### 5. Item colour shifts (`items/palette/*.dat`) — ADR-0015 corroboration

- [C] **Shift-map selection, type-3/4 rejection, and type-8 code wrap (ADR-0015 I/O map).** Emulating all three shift-table helpers from [items/0003](../items/0003-item-graphics.md) (`fn:ITEMGFX_GetShiftMap@0x00600C20` over `type ∈ 0..10 × colour ∈ 0..22` = `253` cases; `fn:ITEMGFX_PackShiftCode@0x0062A250` over `type ∈ 0..9 × colour ∈ 0..22` = `230` cases; `fn:ITEMGFX_ShiftMapFromCode@0x005038D0` over all `256` byte codes `0..255`) yields `739/739` exact matches (`0` mismatches, `0` untraced accesses):
  - `ITEMGFX_GetShiftMap(type, colour)` returns `g_ItemShiftMapsB (0x008ADBB8) + (type * 0x69 + colour) * 0x100` for `type ∈ {1, 2, 5, 6, 7, 8}` (`grey, grey2, greybrown, invgrey, invgrey2, invgreybrown`) and `colour ∈ 0..20` (`colors.txt` row index), and `0` (`NULL`) for `type ∈ {0, 3, 4}` (`none, gold, brown`), `type >= 9`, or `colour >= 21`. Note: the bounds checks (`0x00600C26` `cmp 9; jge`, `0x00600C2E` `cmp 0x15; jge`) are signed with no `< 0` guard; callers always supply non-negative `u8` transform types and non-negative colours (negative unique/set colour bytes return `0` earlier in `fn:ITEMGFX_GetItemShift@0x0062C100`).
  - `ITEMGFX_PackShiftCode(type, colour)` (`EAX = type`, `ECX = colour`) returns `((type << 5) + (colour & 0x1F)) & 0xFF` for unsigned `type ∈ 1..8`, `colour ∈ 0..20`, else `0`. For `type == 8`, `8 << 5 = 0x100` wraps mod 256 to `colour` (`code >> 5 == 0`), and `ITEMGFX_ShiftMapFromCode` decodes `code >> 5 == 0` back to slot `8` (`g_ItemShiftMapsA + (8 * 0x69 + colour) * 0x100`) while still rejecting `type ∈ {3, 4}` and `colour >= 21`.
  - Negative mutation controls: allowing types `3`/`4` fails `84` cases; removing the `type == 0 → 8` wrap fails `21` cases. (run:2026-12-20-cof-palette-emu)
- [I] **Worn layer shift priority in-game.** `fn:sub_004DB570_WornLayerShift@0x004DB570` runs inside `CompositeUnitDraw` when `unit` is a player (`!StateHidesItemShift || local_player && D3D/Glide`) and `unit->colorshift != 0x6C` (`108`, freeze/cold tint — frozen players suppress item colour shifts so the blue tint dominates, `0x00471250`). If the layer's item has `alternategfx`/`code == "lit "`, `WornLayerShift` returns `NULL`; otherwise it calls `ITEMGFX_GetItemShift(owner, item, &code, 0)` (using `Transform` × `chrtransform`), falling back to the unit's base shift if `NULL`.

### 6. Monster colour shifts (`palshift.dat`, `randtransforms.dat`, `greenblood.dat`)

```mermaid
flowchart TD
  S["ClientMonCreate (0x004665B7)"] --> B["idx = (TransLvl < 8) ? (TransLvl + 2) : 2"]
  B --> U{"boss (flags & 0x08) and !noUniqueShift?"}
  U -- "yes" --> R["idx = MonRandTransformPick(unit, nameSeed) -> 9..38"]
  U -- "no" --> M
  R --> M{"MonStats2.Utrans[diff] != 0?"}
  M -- "yes, == 255" --> P["idx = PetIsHostileToLocal(unit) ? 0 : 1"]
  M -- "yes, != 255" --> M2["idx = MonStats2.Utrans[diff]"]
  M -- "no" --> SU
  P --> SU
  M2 --> SU{"superunique (flags & 0x02) and SU.Utrans[diff] != 0?"}
  SU -- "yes" --> SU2["idx = SU.Utrans[diff]"]
  SU -- "no" --> C
  SU2 --> C{"idx >= 30 (0x1E)?"}
  C -- "yes (QUIRK)" --> C2["idx = 2 (palshift slot 2)"]
  C -- "no" --> W["UnitGfxData.basePalShift = activePalShift = idx"]
  C2 --> W
```

- [I] **Startup & per-class loading.** `fn:sub_00476EA0_ColorDatLoad@0x00476EA0` allocates the 8-byte-per-class table `data:g_MonPalShiftIndex@0x007B9578`, loads `monsters\randtransforms.dat` (`0x1E00` = `7 680` B = `30 × 256`) into `data:g_RandTransforms@0x007B9580` setting `data:g_HasRandTransforms@0x007BB380 = 1`, and loads `monsters\greenblood.dat` (`0x100` B) into `data:g_pGreenBlood@0x007BB384`. `fn:sub_0044DBE0_LocalBloodInit@0x0044DBE0` opens `Data\Local\Color.txt` and sets `data:g_LocalBloodFlag@0x007A05FC = 1` if its first byte is `'1'` (`0x0044DC1F`). When a monster is assigned (`fn:sub_0045F190_ClientMonAssign@0x0045F190`), `fn:sub_00477170_MonPalShiftLoad@0x00477170` checks `fn:sub_00477030_MonPalShiftFind@0x00477030`, reads `Data\Global\Monsters\<Code>\Cof\palshift.dat` (`0x800` B) into `struct:MonPalShiftRecord+0x004`, links it onto `data:g_MonPalShiftList@0x007B957C`, and calls `fn:sub_00477060_MonPalShiftApplyGreenBlood@0x00477060`: if `MonStats2.localBlood (+0x11C) == 2`, it copies the `8 × 256` maps to `greenMaps (+0x804)` and replaces every byte `b` whose `g_pGreenBlood[b] != 0` with `g_pGreenBlood[b]`.
- [I] **Index assignment in `fn:sub_00466360_ClientMonCreate@0x00466360` (`0x004665B7`–`0x004666C1`).** Four cascaded rules pick `edi`, followed by an off-by-8 clamp quirk:
  1. **Base (`0x004665BA`):** `al = MonStats[classId].TransLvl (+0x4D)`. If `(u8)al < 8`, `idx = al + 2` (`2..9`); else `idx = 2`. (Stock `TransLvl`: `0..4` → slots `2..6`, `5` → slot `7`, `6` → `8` (`randtransforms[0]`), `7` → `9` (`randtransforms[1]`).)
  2. **Boss random tint (`0x004665CC`):** if `MonsterData.flags & 0x08` (`boss`, checked by `0x004AE360` — note: `0x04` `champion` alone is NOT tested here!) and `!MonStats2FlagTest(classId, 15)` (`noUniqueShift`, `+0x005` bit 7), calls `fn:sub_00477620_MonRandTransformPick@0x00477620(unit, nameSeed)`.
  3. **`MonStats2.Utrans*` (`0x004665F3`):** reads `b = MonStats2[mon].Utrans[diff]` (`+0x122 + diff`, `diff = sub_0044DCD0_ClientDifficulty()`). If `b != 0`, `idx = (u8)b`; if `b == 0xFF` (`255`, stock `necroskeleton` `363` and `necromage` `364`), calls `fn:sub_004791B0_PetIsHostileToLocal@0x004791B0(unit)` and maps `nonzero → 0`, `0 → 1` (`neg edi; sbb edi, edi; add edi, 1`, `0x0046665E`–`0x00466664`; refreshed on party/hostility changes via `0x00478FA0` and `0x00479230` calling `fn:sub_00463E20_UnitSetBasePalShift@0x00463E20` / `fn:sub_00463E80_UnitSetActivePalShift@0x00463E80`).
  4. **`SuperUniques.Utrans*` (`0x00466665`):** if `MonsterData.flags & 0x02` (`superunique`) and `SuperUniques[suId].Utrans[diff] (+0x28 + diff) != 0`, `idx = (u8)Utrans[diff]`.
  5. **Clamp quirk (`0x004666A3`):** `cmp edi, 0x1E; jl; mov edi, 2` — any `idx >= 30` is replaced by `2` (`palshift.dat` slot 2) before storing into `UnitGfxData.basePalShift (+0x34)` (`fn:sub_0046F1C0_GfxSetBasePalShift@0x0046F1C0`) and `activePalShift (+0x38)` (`fn:sub_0046F220_GfxSetActivePalShift@0x0046F220`). Because `MonRandTransformPick` returns `9..38` and `SuperUniques.txt` uses values up to `38`, this clamp silently collapses `randtransforms.dat` slots `22..29` (`idx = 30..37`) and `idx = 38` back to `palshift.dat` slot `2` for `9/30` of all random unique rolls and `12/66` stock SuperUniques (`Pitspawn Fouldog`, `Radament`, `Stormtree`, `Sarina`, `Ismail Vilehand`, `Geleb Flamefinger`, `Wyand Voidfinger`, `Bonesaw Breaker`, `Dac Farren`, `Thresh Socket`, `Anodized Elite`, `Baal Subject 3`). (Note: monster class transform `0x004AEDD0` at `0x004AF11C`–`0x004AF196` separately applies `2/3/4` by difficulty to Act bosses `0x9C`/`0xD3`/`0xF2`/`0xF3` and `5` to `diabloclone` `0x14D`.)
- [C] **`fn:sub_00477620_MonRandTransformPick@0x00477620` (ADR-0015 I/O map).** For `unit == NULL`, returns `9`. Otherwise calls `RNG_SeedInit(unit + 0x20, (nameSeed & 0xFFFF) + unit->classId)` (`seed_hi = 666`), runs one 64-bit LCG step `seed = seed_lo * 0x6AC690C5 + seed_hi`, stores the updated 64-bit client monster seed at `unit + 0x20`, and returns `(u32)seed % 30 + 9` (`9..38`). Emulated across `65` cases (`1` null + `64` `(classId, nameSeed)` pairs covering all `30/30` distinct residues `9..38`, of which `18/64` satisfy `>= 30` and thus hit `ClientMonCreate`'s clamp; `plus_8` mutation fails `64/64`). (run:2026-12-20-cof-palette-emu)
- [C] **`fn:sub_00477530_MonPalShiftGet@0x00477530` (ADR-0015 I/O map).** Emulated across `84` cases (`0` mismatches, `0` untraced accesses):
  - Returns `NULL` if `unit == NULL`, `unit->type != 1`, or `g_MonPalShiftIndex[classId].ptr == NULL`.
  - Reads `idx = sub_00463EB0_UnitGetActivePalShift(unit)` (`fn:sub_0046F250_GfxGetActivePalShift@0x0046F250`, `struct:UnitGfxData+0x38`).
  - `idx ∈ {0, 1}`: returns `&rec->rawMaps[idx]` **only when `(u32)(classId - 0x16B) <= 1`** (`363` `necroskeleton`, `364` `necromage`), else `NULL` (`mon_allow_01` mutation fails `6` cases).
  - `idx ∈ 2..7`: returns `&rec->greenMaps[idx]` (`+0x804`) when `g_LocalBloodFlag != 0` and `MonStats2.localBlood == 2`, else `&rec->rawMaps[idx]` (`+0x004`) (`mon_no_greenblood` mutation fails `7` cases).
  - `idx ∉ 0..7`: if `g_HasRandTransforms != 0`, asserts `(u32)(idx - 8) <= 0x1D` (`8..37`; `idx = 38` and `idx = -1` both hit fatal assert `0x00408090` line `0x160`, `2/2` matched) and returns `&g_RandTransforms[(idx - 8) * 0x100]`; if `g_HasRandTransforms == 0`, falls through to the `2..7` branch. (run:2026-12-20-cof-palette-emu)
- [I] **`greenblood.dat` substitution sites (`fn:sub_00477680_GetGreenBloodMap@0x00477680`).** `g_pGreenBlood` has exactly `3` live call sites (plus `MonPalShiftApplyGreenBlood`'s load-time merge for `MonStats2.localBlood == 2`):
  1. Monster `S8` layer (`0x0F`) in `fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0` (`0x004711E1`) when `MonStats2.localBlood != 0` and `fn:sub_0044DC60_GetLocalBloodFlag@0x0044DC60() != 0`.
  2. Missiles in `fn:sub_00471EC0_UnitDraw@0x00471EC0` (`0x00472179`) when `Missiles.LocalBlood (+0x1A2) != 0` and `GetLocalBloodFlag() != 0`.
  3. Overlays in `0x0046E300` (`0x0046E514`) when `Overlay.LocalBlood (+0x81) != 0` and `GetLocalBloodFlag() != 0` — **bug/quirk:** the return value in `EAX` is immediately overwritten and `0` (`NULL`) is pushed to `DrvDrawCel` (detailed in [0003-overlays.md](0003-overlays.md)).

## Data touched

- `tbl:Composit.txt:Token`, `tbl:armtype.txt:Token`, `tbl:compcode.txt:code`, `tbl:colors.txt:Code`
- `tbl:MonStats.txt:Code`, `tbl:MonStats.txt:TransLvl` (`+0x4D`), `tbl:MonStats.txt:MonStatsEx` (`+0x18`)
- `tbl:MonStats2.txt:BaseW`, `tbl:MonStats2.txt:HDv`, `tbl:MonStats2.txt:dNU`, `tbl:MonStats2.txt:Shadow`, `tbl:MonStats2.txt:noUniqueShift`, `tbl:MonStats2.txt:compositeDeath`, `tbl:MonStats2.txt:localBlood`, `tbl:MonStats2.txt:Utrans`, `tbl:MonStats2.txt:Utrans(N)`, `tbl:MonStats2.txt:Utrans(H)`
- `tbl:SuperUniques.txt:Utrans`, `tbl:SuperUniques.txt:Utrans(N)`, `tbl:SuperUniques.txt:Utrans(H)`
- `tbl:Armor.txt:Transform`, `tbl:Armor.txt:InvTrans`, `tbl:Armor.txt:rArm`, `tbl:Armor.txt:component`, `tbl:Weapons.txt:wclass`, `tbl:Weapons.txt:2handedwclass`
- `tbl:States.txt:colorpri`, `tbl:States.txt:colorshift`, `tbl:Overlay.txt:NumDirections`, `tbl:Overlay.txt:LocalBlood`, `tbl:Missiles.txt:LocalBlood`
- `struct:CofCache+0x0C`, `struct:CofCacheEntry+0x04`, `struct:UnitCofNode+0x08`, `struct:UnitGfxData+0x38`, `struct:MonPalShiftRecord+0x804`, `struct:Pl2TableSet+0x00`, `struct:GfxCelDesc+0x20`
- `fmt:cof#layer-records`, `fmt:cof#layer-order`, `fmt:cofbundle#files`, `fmt:palette#palpl2-layout`, `fmt:item-palette#which-file-serves-which-item-and-view`

## Dead ends

- Expected `cmncof_a5.d2` to hold Act V COFs and `cmncof_a6.d2` to be unused; the opposite holds: `g_CofBundleNames[4]` (`0x006D6C30`) names `cmncof_a6.d2`, which holds `64` expansion-monster COFs vs `25` in `cmncof_a5.d2`.
- Expected `ClientMonCreate`'s boss clamp (`0x004666A3`) to be `< 38` (`8 + 30`); it is actually `cmp edi, 0x1E` (`< 30`), which explains why `Wyand Voidfinger` (`Utrans = 38`, out of range of `randtransforms.dat`'s `8..37`) does not crash `MonPalShiftGet`'s `0x160` assert.

## Open questions

- Live corroboration of COF bundle cache hits vs loose `.cof` fallbacks (especially in Act V and on players), resolved layer stacks across gear swaps, and observed `palshift.dat`/`randtransforms.dat` pointers in Plan 0078 Phase 3 (slot 1 client gdb run).
- Whether Glide (`0x0050B0D0`) and Direct3D (`0x006B6B40`) hardware blend paths differ visually from the DirectDraw/GDI `.pl2` software blend modes (`0..7`); hardware-API rasterizer details remain out of scope per Plan 0078/0079 unless needed for parity.
- In `items/0003` open question on the `+1` stored by `sub_0063E510_CompositeFromEquip` on `.d2s` preview colour bytes: `sub_00503BA0_CompositeDraw` passes `struct+0x28+layer` directly to `ITEMGFX_ShiftMapFromCode`; tracing the `.d2s`/BNet header deserializer that subtracts `1` (or stores `code` before `CompositeDraw`) belongs to character-select UI (`plan 0080`).
