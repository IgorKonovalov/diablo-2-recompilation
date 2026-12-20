---
spec: client/compositing
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [anim/timing, items/properties]
consumed_by: [client/overlays, client/renderer]
tags: {C: 45, I: 53, L: 2}
updated: 2026-12-20
---

# COF layer compositing, direction mapping, `.pl2` blends and palette shifts

## Purpose

Given a client unit (player, monster, object or item), its effective display mode, weapon class, facing (`0..63`), equipped gear or monster variant array, active states and the active act palette, the compositing subsystem resolves the unit's `.cof` descriptor (from an act COF bundle or loose MPQ file), maps facing to a COF direction index, walks the 16 `Composit` layers back-to-front in direction-major order, resolves each layer's DCC component token and `.pl2` blend mode, applies item, state or monster palette-index remaps (`items/palette/*.dat`, `pal.pl2`, `palshift.dat`, `randtransforms.dat`, `greenblood.dat`), and submits positioned cel descriptors to the render driver.

Only client-local RNG seeds are touched: `fn:sub_00477620_MonRandTransformPick@0x00477620` re-seeds and steps a client monster's own `unit+0x20` seed once on creation. No server seed is read or stepped.

## Entry points

| When | Function | Tag |
|---|---|---|
| Client startup (zero COF caches, cache token tables) | `fn:sub_00470200_GfxCacheInit@0x00470200`, `fn:sub_004DA790_GfxTokenTablesInit@0x004DA790` | [I] (`0x00470200`, `0x004DA790`) |
| Client startup (load `items/palette/*.dat`, `randtransforms.dat`, `greenblood.dat`, `Color.txt`) | `fn:ITEMGFX_LoadShiftFilesA@0x00505550`, `fn:ITEMGFX_LoadShiftFilesB@0x00600B80`, `fn:sub_00476EA0_ColorDatLoad@0x00476EA0`, `fn:sub_0044DBE0_LocalBloodInit@0x0044DBE0` | [I] (`0x00505550`, `0x00600B80`, `0x00476EA0`, `0x0044DBE0`) |
| Act load / unload (COF bundle & `.pl2` palette) | `fn:sub_0046F310_CofBundleLoadAct@0x0046F310`, `fn:sub_0046F440_CofActUnload@0x0046F440`, `fn:PALETTE_LoadAct@0x004FB1E0`, `fn:PALETTE_PushTables@0x004FB010` | [C] load (`0x0046F310`, `0x004FB1E0`, `run:2026-12-20-client-visuals`), [I] unload/push (`0x0046F440`, `0x004FB010`) |
| Resolve unit COF (cache hit or loose MPQ fallback) | `fn:sub_0046FA80_UnitEnsureCof@0x0046FA80`, `fn:sub_0046E740_UnitCofLoad@0x0046E740`, `fn:sub_0046DC40_CofCacheFind@0x0046DC40`, `fn:sub_0046DCC0_CofCacheLoadLoose@0x0046DCC0` | [C] load/find/loose (`0x0046E740`, `0x0046DC40`, `0x0046DCC0`, `run:2026-12-20-client-visuals`), [I] dispatch (`0x0046FA80`) |
| Resolve facing `0..63` → COF direction index | `fn:sub_004DB2E0_UnitDirResolve@0x004DB2E0`, `fn:sub_00600CB0_DirSnap@0x00600CB0`, `fn:sub_00600E20_DirRemap@0x00600E20` | [C] remap/snap (`0x00600E20`, `0x00600CB0`, `run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals`), [I] caller (`0x004DB2E0`) |
| Pointer to direction-major COF layer order | `fn:sub_004DB110_CofOrderPtr@0x004DB110`, `fn:sub_005032B0_UiCofOrderPtr@0x005032B0` | [C] in-game (`0x004DB110`, `run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals`), [I] UI (`0x005032B0`) |
| Draw composite unit (pre-overlays, 16-layer walk, post-overlays) and shadow pass | `fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0`, `fn:sub_00471620_UnitShadowDraw@0x00471620`, `fn:sub_004DB7B0_GfxDescFromUnit@0x004DB7B0` | [C] composite draw (`0x00470EC0`, `run:2026-12-20-client-visuals`), [I] shadow/desc (`0x00471620`, `0x004DB7B0`) |
| Resolve 2D `.pl2` blend mode and pixel blitter | `fn:sub_00511D70_DdDrawModeTable@0x00511D70`, `fn:sub_00511FB0_DdDrawCel@0x00511FB0`, `fn:sub_006C8250_GdiDrawModeTable@0x006C8250`, `fn:sub_00608540_RleBlit@0x00608540` | [I] (`0x00511D70`, `0x00511FB0`, `0x006C8250`, `0x00608540`) |
| Item colour-shift lookup and packing | `fn:ITEMGFX_GetShiftMap@0x00600C20`, `fn:ITEMGFX_PackShiftCode@0x0062A250`, `fn:ITEMGFX_ShiftMapFromCode@0x005038D0`, `fn:ITEMGFX_GetItemShift@0x0062C100`, `fn:sub_004DB570_WornLayerShift@0x004DB570` | [C] map/pack/decode (`0x00600C20`, `0x0062A250`, `0x005038D0`, `run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals`), [I] caller (`0x0062C100`, `0x004DB570`) |
| Monster colour-shift assignment and lookup | `fn:sub_00466360_ClientMonCreate@0x00466360`, `fn:sub_00477620_MonRandTransformPick@0x00477620`, `fn:sub_00477530_MonPalShiftGet@0x00477530`, `fn:sub_00477170_MonPalShiftLoad@0x00477170` | [C] create/pick/get (`0x00466360`, `0x00477620`, `0x00477530`, `run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals`), [I] loader (`0x00477170`) |

## Inputs

### Formats and tables

| Anchor | Used for |
|---|---|
| `fmt:cof#layer-records`, `fmt:cof#layer-order` | 28-byte COF header (`L`, `F`, `D`, `box0..box3`), `L` × 9-byte layer records (`component`, `b1..b4`, `wclass`), `F` frame bytes, `D × F × L` direction-major order bytes |
| `fmt:cofbundle#files` | Act bundles `cmncof_a1..a4.d2`, `cmncof_a6.d2` (`0x18`-byte record header + embedded COF bytes) |
| `fmt:palette#palpl2-layout` | `pal.pl2` sub-tables (`base_palette`, `light_levels`, `inv_color_vars`, `selected_shift`, `alpha_blends`, `additive_blend`, `mult_blend`, `hue_vars`, `extra_blend`, `darkened_shift`, `text_colors`, `text_shifts`), `palshift.dat` (`8 × 256`), `randtransforms.dat` (`30 × 256`), `greenblood.dat` (`256`) |
| `fmt:item-palette#which-file-serves-which-item-and-view` | Eight `data/global/items/palette/*.dat` files (`21 × 256` B each) |
| `tbl:Composit.txt:Token`, `tbl:armtype.txt:Token`, `tbl:compcode.txt:code` | 16 layer directory tokens (`HD..S8`), 3 armour weights (`lit`, `med`, `hvy`), 115 monster component codes |
| `tbl:MonStats.txt:Code`, `tbl:MonStats.txt:TransLvl`, `tbl:MonStats.txt:MonStatsEx` | Monster token, base `palshift.dat` level (`+0x4D`), link to `MonStats2` (`+0x18`) |
| `tbl:MonStats2.txt:HDv`, `tbl:MonStats2.txt:dNU`, `tbl:MonStats2.txt:compositeDeath`, `tbl:MonStats2.txt:noUniqueShift`, `tbl:MonStats2.txt:localBlood`, `tbl:MonStats2.txt:Utrans`, `tbl:MonStats2.txt:Utrans(N)`, `tbl:MonStats2.txt:Utrans(H)` | Per-layer variant lists, per-mode direction counts, death compositing, unique-shift suppression, greenblood mode, per-difficulty transform override |
| `tbl:SuperUniques.txt:Utrans`, `tbl:SuperUniques.txt:Utrans(N)`, `tbl:SuperUniques.txt:Utrans(H)` | SuperUnique per-difficulty colour-shift override (`+0x28 + diff`) |
| `tbl:Armor.txt:Transform`, `tbl:Armor.txt:InvTrans`, `tbl:Armor.txt:component`, `tbl:Armor.txt:rArm`, `tbl:Weapons.txt:wclass`, `tbl:Weapons.txt:2handedwclass` | Item palette transform type (`+0x141`/`+0x142`), body-part armour weights (`+0x116..+0x11B`), weapon class tokens |
| `tbl:UniqueItems.txt:chrtransform`, `tbl:UniqueItems.txt:invtransform`, `tbl:SetItems.txt:invtransform`, `tbl:colors.txt:Code` | Unique/set colour row indices (`0..20`) into `colors.txt` |
| `tbl:States.txt:colorpri`, `tbl:States.txt:colorshift`, `tbl:Overlay.txt:NumDirections`, `tbl:Missiles.txt:LocalBlood` | State hue-shift priority/index, overlay direction count, missile greenblood flag |

### Runtime state

| State | Type | Source |
|---|---|---|
| `data:g_ClientCofCache@0x007A78F0` | `struct:CofCache+0x00` (`0x80C` B) | 512-bucket hash cache for monsters and objects; populated by act bundle (`cmncof_a1..a4/a6.d2`) plus loose `.cof` fallback (`0x0046F310`, `0x0046E740`) |
| `data:g_CharCofCache@0x007A8100` | `struct:CofCache+0x00` (`0x80C` B) | 512-bucket hash cache for players (`effectiveType = 0`); never bundle-populated (`0x0046E740`) |
| `unit+0x54` (`UnitGfxData*`) | `struct:UnitGfxData+0x00` | Per-unit `cofList (+0x28)`, `overlayList (+0x2C)`, `basePalShift (+0x34)`, `activePalShift (+0x38)` (`0x00463E10`) |
| `data:g_pPl2Tables@0x007C9150` | `struct:Pl2TableSet+0x00` (`72` ptrs) | Active `.pl2` pointer table pushed by `fn:PALETTE_PushTables@0x004FB010` |
| `data:g_Pl2HueVars@0x007D6468` | `u8[128][256]` | `0x8000` B copied from `pl2 + 0x53500` (`hue_vars[0..110]`, `red/green/blue_tones`, 14 zero rows) (`0x004FB1E0`) |
| `data:g_ItemShiftMapsA@0x00842710`, `data:g_ItemShiftMapsB@0x008ADBB8` | `u8[9][0x6900]` each | Two identical copies of the 8 `items/palette/*.dat` files in slots `1..8` (slot `0` unused) (`0x00505550`, `0x00600B80`) |
| `data:g_MonPalShiftIndex@0x007B9578`, `data:g_MonPalShiftList@0x007B957C` | `MonPalShiftRecord**`, linked list | Per-class `struct:MonPalShiftRecord+0x000` (`rawMaps` + `greenMaps`) (`0x00476EA0`, `0x00477170`) |
| `data:g_RandTransforms@0x007B9580`, `data:g_HasRandTransforms@0x007BB380` | `u8[30][256]`, `i32` | Loaded once at startup from `monsters\randtransforms.dat` (`0x00476EA0`) |
| `data:g_pGreenBlood@0x007BB384`, `data:g_LocalBloodFlag@0x007A05FC` | `u8[256]*`, `i32` | `monsters\greenblood.dat` and `Data\Local\Color.txt[0] == '1'` flag (`0x00476EA0`, `0x0044DBE0`) |
| `unit+0x20` (client monster seed) | `Seed64` ([rng](../rng/README.md)) | Re-seeded and stepped once by `fn:sub_00477620_MonRandTransformPick@0x00477620` |

### Constants

| Name | Value | Anchor | Tag |
|---|---|---|---|
| Act COF bundle names (`act 0..4`) | `cmncof_a1.d2`, `cmncof_a2.d2`, `cmncof_a3.d2`, `cmncof_a4.d2`, `cmncof_a6.d2` (`chars_cof.d2`, `cmncof_a5.d2`, `cmncof_a7.d2` unreferenced) | `fn:sub_0046F310_CofBundleLoadAct@0x0046F310`, `0x006D6C30`, `run:2026-12-20-client-visuals` (Acts I, III, IV, V) | [C] Acts I/III/IV/V (`run:2026-12-20-client-visuals`), [I] Act II (`0x006D6C30`) |
| `g_DirRemapTable` (`0x006E55A0`) | `((facing + 32 ÷ D) × D ÷ 64) mod D` for `D ∈ {1, 2, 4, 8, 16, 32, 64}`, `facing ∈ 0..63` | `fn:sub_00600E20_DirRemap@0x00600E20`, `data:g_DirRemapTable@0x006E55A0`, `run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals` | [C] |
| `g_DirSnapTables` (`0x006E5DA0`) | `8→4`: `{1,1,3,3,5,5,7,7}` (`flag=0`) / `{3,3,5,5,7,7,1,1}` (`flag≠0`); `16→8`: `{0,0,2,2,4,4,6,6,8,8,10,10,12,12,14,14}` (`flag=0`) / `{2,2,4,4,6,6,8,8,10,10,12,12,14,14,0,0}` (`flag≠0`) | `fn:sub_00600CB0_DirSnap@0x00600CB0`, `data:g_DirSnapTables@0x006E5DA0`, `run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals` | [C] |
| `PALETTEENTRY.peFlags` on `base_palette` | `0x05` (`PC_RESERVED \| PC_NOCOLLAPSE`) on every 4th byte of `base_palette` | `fn:PALETTE_LoadAct@0x004FB1E0`, `0x004FB350`, `run:2026-12-20-client-visuals` | [C] |
| `g_DdDrawModeKinds` / `g_GdiDrawModeKinds` | `{2, 2, 2, 1, 1, 0, 1, 0}` for `draw_mode 0..7` | `data:g_DdDrawModeKinds@0x0072F7D0`, `data:g_GdiDrawModeKinds@0x0074C5A0` | [I] |
| Item shift file slots `1..8` | `grey, grey2, gold, brown, greybrown, invgrey, invgrey2, invgreybrown` (slots `3` and `4` return `NULL`) | `fn:ITEMGFX_LoadShiftFilesB@0x00600B80`, `fn:ITEMGFX_GetShiftMap@0x00600C20`, `run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals` | [C] lookup (`0x00600C20`), [I] loader order (`0x00600B80`) |
| `ClientMonCreate` palshift upper clamp | `idx >= 30 (0x1E)` → `2` (`palshift.dat` slot `2`) | `fn:sub_00466360_ClientMonCreate@0x00466360`, `0x004666A3`, `run:2026-12-20-client-visuals` | [C] |

## Algorithm

### A. COF resolution: dual 512-bucket caches and loose `.cof` fallback

```mermaid
flowchart TD
  U["Unit (type, class, mode, wclass)"] --> T["UnitGfxType (shape-shift resolved)"]
  T --> P["UnitBuildCofPath -> COMPOSIT_BuildCofName"]
  P --> S{"Effective type == 0 (player)?"}
  S -->|yes| C1["g_CharCofCache (512 buckets, never bundled)"]
  S -->|no| C2["g_ClientCofCache (512 buckets, act bundle)"]
  C1 --> F["CofCacheFind (lowercase stem, 9-bit hash)"]
  C2 --> F
  F -->|hit| Link["Link entry into UnitGfxData.cofList (+0x28)"]
  F -->|miss| Loose["CofCacheLoadLoose (MPQ loose .COF, flags |= 1)"]
  Loose --> Link
```

```
A1. CofBundleLoadAct(act: i32):                                               [C] Acts I/III/IV/V (fn:sub_0046F310_CofBundleLoadAct@0x0046F310, run:2026-12-20-client-visuals); [I] Act II (0x006D6C30)
  1. Map act 0..4 → cmncof_a1.d2, cmncof_a2.d2, cmncof_a3.d2, cmncof_a4.d2, cmncof_a6.d2.
  2. Load file into g_ClientCofCache.bundleBuf, set loaded ← 1 and bundleSize.
  3. Walk 0x18-byte CofCacheEntry headers back-to-back (fmt:cofbundle#layout):
     clear flags ← 0, set cofData ← entry + 0x18, assert len(name) ≤ 7 and cof.directions ≤ 0x40,
     insert into g_ClientCofCache.buckets[CofHashName(name) & 0x1FF].
  4. g_CharCofCache is never bundle-populated (loaded = 0, bundleBuf = NULL, bundleSize = 0).

A2. UnitCofLoad(unit: Unit*, mode: i32, wclass: u32) → CofCacheEntry*:       [C] routing, hit/loose, headers (fn:sub_0046E740_UnitCofLoad@0x0046E740, fn:sub_0046DC40_CofCacheFind@0x0046DC40, fn:sub_0046DCC0_CofCacheLoadLoose@0x0046DCC0, run:2026-12-20-client-visuals)
  1. Resolve effective display type effType ← UnitGfxType(unit) (handles shape-shift) [I] (0x0046D9F0).
  2. Build COF path via UnitBuildCofPath → COMPOSIT_BuildCofName (A3).
  3. Select cache:
     cache ← (effType = 0) ? &g_CharCofCache : &g_ClientCofCache
  4. Extract 7-char stem between last '\' and '.', lowercase it, compute bucket ← CofHashName(stem) & 0x1FF.
  5. Search cache.buckets[bucket] via CofCacheFind:
     if found: return entry (flags & 1 = 0 if from act bundle; flags & 1 = 1 if cached loose).
  6. Else call CofCacheLoadLoose(cache, path, stem):
     read loose .COF from MPQ via FILE_LoadWhole, assert cof.directions ≤ 0x40,
     allocate 0x1C-byte CofCacheEntry with flags |= 1, link into cache.buckets[bucket], return entry.
  7. Link returned entry into UnitGfxData.cofList (+0x28) as a UnitCofNode (mode, wclass, entry). [I] (0x0046E5A0, 0x0046E740)
```

- A3. **Mode and weapon-class remaps in COF path building (`fn:COMPOSIT_BuildCofName@0x0064F5B0`).** Before forming `<token><mode><wclass>.cof`, player modes `18` (`KK`) and `19` (`SQ`) remap to `gh` (`0x00745900`, count `2` at `0x00745910`), and monster mode `13` (`KB`) remaps to `gh` (`0x00745914`, count `1` at `0x0074591C`, duplicated in `fn:sub_0046F490_MonBuildLooseCofPath@0x0046F490`). For player mode `11` (`S1`), any weapon class outside `{1hs, 1ht, 1js, 1jt, 1ss, 1st}` is forced to `hth` (`0x0064F6BA..0x0064F6EE`). Monster modes `0` (`DT`) and `12` (`DD`) force `hth` unless `tbl:MonStats2.txt:compositeDeath` (`+0x006` bit 0) is set (`0x0064F7B0`, `0x0064F0C8`). [I] (`fn:COMPOSIT_BuildCofName@0x0064F5B0`, `fn:sub_0046F490_MonBuildLooseCofPath@0x0046F490`, `tbl:MonStats2.txt:compositeDeath`)
- A4. **Act V and player loose fallback (live + bundle survey).** `cmncof_a6.d2` holds `650` records including `64` expansion-monster COFs (vs `25` of `789` in unreferenced `cmncof_a5.d2`). In `run:2026-12-20-client-visuals`, across `15/15` act bundle loads (`g_CharCofCache.loaded = 0` in all `15`) and `1 338/1 338` live `UnitCofLoad` calls: all `59` player loads (`55` fresh loose + `4` cached loose) routed to `g_CharCofCache` with `flags & 1 = 1`; non-player loads hit `g_ClientCofCache` bundles in Acts I (`743`), III (`187`), IV (`205`) and V (`1` `cmncof_a6.d2` hit) and fell back to loose `.cof` reads cleanly (`10` Act IV loose; `66` fresh + `67` cached loose in Act V). [C] (`fn:sub_0046F310_CofBundleLoadAct@0x0046F310`, `fn:sub_0046E740_UnitCofLoad@0x0046E740`, `fmt:cofbundle#files`, `run:2026-12-20-client-visuals`)
- A5. **Act unload.** On act change, `fn:sub_0046F440_CofActUnload@0x0046F440` frees `g_ClientCofCache.bundleBuf` and calls `fn:sub_0046F370_CofCacheFreeLoose@0x0046F370` to free every heap-allocated (`flags & 1 ≠ 0`) loose entry across all 512 buckets. [I] (`fn:sub_0046F440_CofActUnload@0x0046F440`, `fn:sub_0046F370_CofCacheFreeLoose@0x0046F370`, `struct:CofCache+0x0C`, `struct:CofCacheEntry+0x04`)

### B. Direction-index remap and low-direction snap

```
B1. DirRemap(facing: u32, num_dirs: u32) → u32:                               [C] (fn:sub_00600E20_DirRemap@0x00600E20, data:g_DirRemapTable@0x006E55A0, run:2026-12-20-cof-palette-emu, run:2026-12-20-client-visuals)
  1. Assert facing < 64 (fatal assert 0x00408090 line 0x1EC).
  2. log2: u32 ← (num_dirs = 0) ? 0 : (ctz(num_dirs) + 1)                     ; 0x00517ABB
  3. Assert log2 < 8 (line 0x1ED) and popcount(num_dirs) = 1 (line 0x1EE).    ; D ∈ {1,2,4,8,16,32,64}
  4. return g_DirRemapTable[log2][facing]
     ; exact closed form over all 448 valid (facing, D) pairs:
     ;   ((facing + (32 ÷ D)) × D ÷ 64) mod D

B2. DirSnap(idx: u32, from_dirs: u32, to_dirs: u32, flag: i32) → u32:         [C] (fn:sub_00600CB0_DirSnap@0x00600CB0, data:g_DirSnapTables@0x006E5DA0, run:2026-12-20-cof-palette-emu, run:2026-12-20-client-visuals)
  1. Assert idx < from_dirs (fatal assert 0x00408090 line 0x1A0).
  2. if from_dirs = 8 and to_dirs = 4:
       return (flag = 0) ? {1,1,3,3,5,5,7,7}[idx] : {3,3,5,5,7,7,1,1}[idx]
  3. if from_dirs = 16 and to_dirs = 8:
       return (flag = 0) ? {0,0,2,2,4,4,6,6,8,8,10,10,12,12,14,14}[idx]
                         : {2,2,4,4,6,6,8,8,10,10,12,12,14,14,0,0}[idx]
  4. return 0
```

- B3. **Live unit direction resolution (`fn:sub_004DB2E0_UnitDirResolve@0x004DB2E0`).** If `facing >= 64`, outputs `out_dirs = 1, out_cof_dir = 0`. Otherwise queries `req_dirs ← UnitDirCount(unit, mode)` (`fn:sub_004DAF70_UnitDirCount@0x004DAF70`: `16` for local player when `0x007A8928 == 0`, `8` for remote players, `tbl:MonStats2.txt:dNU` (`+0xF4 + mode`) for monsters — halved `8 → 4` if the monster mode's dir-cache entry at `0x007A80FC` is `0`, `Missiles+0x1A0` for missiles, `fn:sub_004DAD50_OverlayNumDirs@0x004DAD50` for overlays). When `(cof_dirs, req_dirs)` is `(8, 4)` or `(16, 8)`, `fn:sub_004DB290_UnitDirSnapLow@0x004DB290` snaps through `B2`, then `B1` (`DirRemap(facing, cof_dirs)`) produces the final COF direction index. The UI character-select renderer (`fn:sub_00503BA0_CompositeDraw@0x00503BA0`) instead maps a COF direction back to a 64-facing via `fn:sub_00503920_UiDirToFacing@0x00503920` (`data:g_UiDirToFacingTable@0x006DCA60`: `dir × (64 ÷ D)`). [I] (`fn:sub_004DB2E0_UnitDirResolve@0x004DB2E0`, `fn:sub_004DAF70_UnitDirCount@0x004DAF70`, `fn:sub_004DB290_UnitDirSnapLow@0x004DB290`, `fn:sub_00503920_UiDirToFacing@0x00503920`, `data:g_UiDirToFacingTable@0x006DCA60`)

### C. 16-layer `Composit` draw-priority walk, COF layer bytes and `compcode` tokens

```mermaid
flowchart TD
  Draw["CompositeUnitDraw (0x00470EC0)"] --> Pre["UnitOverlayDraw(preDraw = 1)"]
  Pre --> Ord["order = CofOrderPtr(cof, dir, frame)"]
  Ord --> Loop["For i in 0 ..#lt; L: c = order[i]"]
  Loop -->|"c == 14 (S7)"| S7["If attached unit is missile or state 143:<br/>recursively draw attached unit"]
  Loop -->|"c == 15 (S8)"| S8["Clear shift; if monster localBlood != 0<br/>and LocalBloodFlag != 0: shift = g_pGreenBlood"]
  Loop -->|"c in 0..13"| Desc["GfxDescBuild -> GfxDescFromUnit<br/>(compcode / equipment / armtype token)"]
  S8 --> Desc
  Desc --> Blend["LayerBlendOverride + COF b3/b4 + occlusion/hover"]
  Blend --> Shift["WornLayerShift (players) or monster/state shift"]
  Shift --> Submit["DrvDrawCel / DrvDrawCelPerspective"]
  S7 --> Next["Next layer"]
  Submit --> Next
  Next -->|"done"| Post["UnitOverlayDraw(preDraw = 0)"]
```

```
C1. CofOrderPtr(cof: u8*, dir: i32, frame: i32) → u8*:                        [C] (fn:sub_004DB110_CofOrderPtr@0x004DB110, run:2026-12-20-cof-palette-emu, run:2026-12-20-client-visuals)
  1. if cof = NULL: return NULL
  2. L: u32 ← cof[0]; F: u32 ← cof[1]                                         ; layers, frames_per_dir
  3. return cof + 0x1C + 9 × L + F + (dir × F + frame) × L                    ; direction-major
```

- C2. **Composite draw order and special components `S7`/`S8`.** `fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0` renders `PreDraw = 1` overlays first (`0x00470FDF`), walks `i = 0 ..< L` over `order[i]` back-to-front (`0x00471190..0x004713FE`), and renders `PreDraw = 0` overlays afterwards (`0x0047141C`); across `1 444/1 444` live draws (`326` `PreDraw = 1`, `1 056` `PreDraw = 0`), every non-skipped layer matches `CofOrderPtr`'s exact subsequence order across weapon swaps (`1hs`, `1ss`, `2hs`, `hth`, `stf`), applying ethereal `draw_mode = 1` on RH/LH (`179` draws) and `draw_mode = 2` on SH (`159` draws). [C] (`fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0`, `run:2026-12-20-client-visuals`) Inside the loop, two special components alter the pass:
  - Layer `14` (`0x0E`, `S7`): draws no cel of its own; queries the unit's attached/linked unit (`0x004639D0`) and, if that unit is a missile or carries state `143` (`attached`), recursively draws it at this exact depth slot (`0x004DC7B0(1)`). [I] (`fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0`, `0x004711B5..0x004711D5`)
  - Layer `15` (`0x0F`, `S8`): clears the unit's monster/state palette shift (`shift ← NULL`) and, for a monster with `tbl:MonStats2.txt:localBlood` `≠ 0` and `data:g_LocalBloodFlag@0x007A05FC` `≠ 0`, substitutes `data:g_pGreenBlood@0x007BB384`. [I] (`fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0`, `0x004711C2..0x004711E6`, `tbl:MonStats2.txt:localBlood`)
- C3. **COF header `box0..box3` and layer bytes `b1..b4` (`fmt:cof#layer-records`).**
  - Header `+0x08..+0x14` (`box0..box3`, `i32[4]`): screen-space `xmin, xmax, ymin, ymax` relative to the unit anchor; read by `fn:sub_004709A0_UnitScreenCull@0x004709A0` and hit-box testing (`0x00470860`, padded `±16` px). [I] (`fn:sub_004709A0_UnitScreenCull@0x004709A0`, `fmt:cof#header-28-bytes`)
  - Layer `+0x01` (`b1`, `shadow`): read only by `fn:sub_004DB090_CofLayerShadow@0x004DB090` from `fn:sub_00471620_UnitShadowDraw@0x00471620` (`0x004719B1`), which skips `NOSHADOW`/invisible units and projects every layer with `b1 ≠ 0` through `fn:sub_004F6540_DrvDrawShadow@0x004F6540`. [I] (`fn:sub_004DB090_CofLayerShadow@0x004DB090`, `fn:sub_00471620_UnitShadowDraw@0x00471620`)
  - Layer `+0x02` (`b2`, `selectable`): read by `fn:sub_004DB0D0_CofLayerSelectable@0x004DB0D0` from `fn:sub_004DB670_UnitLayerSelectable@0x004DB670` (`0x004DB7A3`). [I] (`fn:sub_004DB0D0_CofLayerSelectable@0x004DB0D0`, `fn:sub_004DB670_UnitLayerSelectable@0x004DB670`)
  - Layer `+0x03` (`b3`, `transparent`) and `+0x04` (`b4`, `trans_type` `0..6`, default `5`): read by `fn:sub_004DB050_CofLayerTransparent@0x004DB050` (`0x00471266`) and `fn:sub_004DB140_CofLayerTransType@0x004DB140` (`0x004712D0`) in `CompositeUnitDraw`. [I] (`fn:sub_004DB050_CofLayerTransparent@0x004DB050`, `fn:sub_004DB140_CofLayerTransType@0x004DB140`)
  - Layer `+0x05..+0x08` (`wclass`): per-layer 3-char weapon class copied into `struct:GfxCelDesc+0x28` (`wclassToken`) by `fn:sub_004DB7B0_GfxDescFromUnit@0x004DB7B0` (`0x004DBA48`). [I] (`fn:sub_004DB7B0_GfxDescFromUnit@0x004DB7B0`, `struct:GfxCelDesc+0x28`)
- C4. **Equipment and monster `compcode` token selection (`fn:sub_004DB7B0_GfxDescFromUnit@0x004DB7B0`).** Startup `fn:sub_004DA790_GfxTokenTablesInit@0x004DA790` caches the 4-char tokens of `Composit` (`16`), `PlrMode` (`20`), `MonMode` (`16`), `ObjMode` (`8`), and `ArmType` (`3`: `lit`, `med`, `hvy`). For each layer `c ∈ 0..15`:
  - **Players (`effType = 0`):** armour-part layers `{1 TR, 2 LG, 3 RA, 4 LA, 8 S1, 9 S2}` (`fn:sub_0064F420_LayerIsArmorPart@0x0064F420`) take `lit` in modes `0` (`DT`) and `17` (`DD`), else `ArmType[ArmorPartForLayer(c, torso_item)]` (`TR ← Torso`, `LG ← Legs`, `RA ← rArm`, `LA ← lArm`, `S1 ← rSPad`, `S2 ← lSPad`, `0x004DB9F0..0x004DBA40`). Non-armour layers first run `fn:sub_004DAD80_PlrWeaponLayerOverride@0x004DAD80`: if weapon class (`fn:sub_0064F380_UnitWeaponClass@0x0064F380` → `fn:COMPOSIT_WeaponClass@0x0064F060`: Barbarian dual-wield `1js`/`1jt`/`1ts`/`1ss`, Assassin dual-claw `ht2`, two-handed vs one-handed `2handedwclass`/`wclass`) is `xbw` on RH/LH (`5`/`6`), both hands draw the RH weapon's `alternategfx`/`code`; if `bow` on RH (`5`), RH draws `lit`; if layer `7` (`SH`) and state `101` (`holyshield`) is active with a shield equipped, layer `7` draws `"hsh "`. Otherwise the item equipped on that layer supplies `alternategfx` else `code` (`0x006285F0`), falling back to `"lit "` (`0x004DB9B0..0x004DB9EF`). [I] (`fn:sub_004DB7B0_GfxDescFromUnit@0x004DB7B0`, `fn:sub_004DAD80_PlrWeaponLayerOverride@0x004DAD80`, `fn:sub_0064F500_ArmorPartForLayer@0x0064F500`, `tbl:Armor.txt:rArm`, `tbl:armtype.txt:Token`, `tbl:Weapons.txt:wclass`)
  - **Monsters (`effType = 1`):** reads the monster's pre-rolled variant byte `MonsterData+0x04 + c` (`0x004DA770`, transmitted by `fn:sub_0045F190_ClientMonAssign@0x0045F190`), and maps `(unit, c, variant)` via `fn:sub_00664860_MonComponentCode@0x00664860` (`MonStats2` count `+0x15 + c`, `compcode` index `+0x26 + 12·c + v` → `fn:COMPCODE_GetCode@0x006117D0`, with Act II hardcoded tables `0x007489A8`/`0x00748A18` when `0x00463900` returns `0` or `0xAA`). Modes `0` (`DT`) and `12` (`DD`) query `MonComponentCode` only when `tbl:MonStats2.txt:compositeDeath` is set; otherwise `partToken` stays `"lit "` (`0x004DB910..0x004DB942`). [I] (`fn:sub_004DB7B0_GfxDescFromUnit@0x004DB7B0`, `fn:sub_00664860_MonComponentCode@0x00664860`, `fn:COMPCODE_GetCode@0x006117D0`, `tbl:MonStats2.txt:HDv`, `tbl:compcode.txt:code`)
  - **Objects (`effType = 2`):** `partToken` stays `"lit "`, mode token comes from `ObjMode`, and `wclass` is `"hth "` (`0x004DB948..0x004DB958`). [I] (`fn:sub_004DB7B0_GfxDescFromUnit@0x004DB7B0`)

### D. `.pl2` sub-table loading, draw modes `0..7`, blend overrides and `RleBlit`

- D1. **`.pl2` RAM load and `peFlags = 0x05` (`fn:PALETTE_LoadAct@0x004FB1E0`).** Across `50/50` live palette loads covering `7` palettes (`act1`, `act3`, `act4`, `act5`, `fechar`, `loading`, `sky`), every file-backed `.pl2` sub-table copied into RAM (`base_palette`, `light_levels`, `inv_color_vars`, `selected_shift`, `alpha75`, `alpha50`, `alpha25`, `additive_blend`, `mult_blend`, `hue_vars_block` `0x8000` B at `pl2 + 0x53500`, `extra_blend`, `darkened_shift`, plus `text_colors` and `text_shifts` on 13-row palettes) matches `pal.pl2` byte-for-byte, with `0x004FB350` setting Win32 `PALETTEENTRY.peFlags = 0x05` (`PC_RESERVED | PC_NOCOLLAPSE`) on every 4th byte of `base_palette` (`0x0081E668`; omitting it fails `50/50`). [C] (`fn:PALETTE_LoadAct@0x004FB1E0`, `0x004FB350`, `fmt:palette#palpl2-layout`, `run:2026-12-20-client-visuals`) `PALETTE_LoadAct` also synthesises two runtime 256-byte remaps — `hoverHighlight` (`0x007D6368`, `1.70×` RGB brightness) and `redOnlyShift` (`0x0081E568`, `(R, 0, 0)`) — and `fn:PALETTE_PushTables@0x004FB010` registers the 72-pointer `struct:Pl2TableSet+0x00` with the active render driver (`data:g_pPl2Tables@0x007C9150`). [I] (`fn:PALETTE_LoadAct@0x004FB1E0`, `0x004FB370`, `fn:PALETTE_PushTables@0x004FB010`, `struct:Pl2TableSet+0x00`)
- D2. **Draw modes `0..7` in DirectDraw and GDI (and `draw_mode = 8` OOB read).** `fn:sub_00511D70_DdDrawModeTable@0x00511D70` and `fn:sub_006C8250_GdiDrawModeTable@0x006C8250` share an identical 8-case switch and mode-kind table (`{2, 2, 2, 1, 1, 0, 1, 0}`):

| `draw_mode` | `Pl2TableSet` slot | `.pl2` file offset | Mode kind | Role | Tag |
|---:|---|---|---|---|---|
| `0` | `[2]` (`+0x008`) | `0x23500` (`alpha_blends[2]`) | `2` | 25% src + 75% dst alpha blend | [I] (`0x00511D70`, `0x004FB010`) |
| `1` | `[1]` (`+0x004`) | `0x13500` (`alpha_blends[1]`) | `2` | 50% src + 50% dst alpha blend (ethereal RH/LH, `fade` stat `181`, occluded unit) | [I] (`0x00511D70`, `0x004DB360`, `0x00471391`) |
| `2` | `[0]` (`+0x000`) | `0x03500` (`alpha_blends[0]`) | `2` | 75% src + 25% dst alpha blend (ethereal SH; projected shadows via `0x005122E0`) | [I] (`0x00511D70`, `0x004DB360`, `0x00512359`) |
| `3` | `[65]` (`+0x104`) | `0x33500` (`additive_blend`) | `1` | additive luminance (`min(255, src + dst)`); `284/293` stock `Overlay.txt` rows | [I] (`0x00511D70`, `0x004FB010`) |
| `4` | `[66]` (`+0x108`) | `0x43500` (`mult_blend`) | `1` | multiplicative (`(src × dst) ÷ 255`) | [I] (`0x00511D70`, `0x004FB010`) |
| `5` | `NULL` | — | `0` | normal opaque draw (`lightLevels[light >> 3]` from `pl2 + 0x00400`) | [I] (`0x00511D70`, `0x00512042`) |
| `6` | `[67]` (`+0x10C`) | `0x5B500` (`extra_blend`) | `1` | asymmetric `extra_blend` | [I] (`0x00511D70`, `0x004FB010`) |
| `7` | `NULL` + `[70]` (`+0x118`) | runtime `hoverHighlight` (`0x007D6368`) | `0` | hovered/selected unit highlight (opaque, `light_table` overridden to `hoverHighlight`; light byte also doubled and clamped `0x40..0xFF` at `0x004712AB`) | [I] (`0x00512049`, `0x004FB370`, `0x004712AB`) |

  When `draw_mode = 8` (one stock overlay row: `Overlay[157]` `tentacleheadbloodripple` sets `Trans = 8`), the switch falls through `default` (`blend_table ← NULL`, opaque) while `g_DdDrawModeKinds[8]` reads the adjacent constant `0x00FFFFFF`, which `fn:sub_00511FB0_DdDrawCel@0x00511FB0` overwrites locally at `[ebp+0x0C]` without passing it to `fn:sub_006014C0_CelBlitDispatch@0x006014C0`. [I] (`fn:sub_00511D70_DdDrawModeTable@0x00511D70`, `fn:sub_00511FB0_DdDrawCel@0x00511FB0`, `fn:sub_006C8250_GdiDrawModeTable@0x006C8250`, `data:g_DdDrawModeKinds@0x0072F7D0`)

```
D3. LayerBlendResolve(unit: Unit*, layer: i32, cof: u8*, occluded: bool, hovered: bool) → u8:
                                                                              [I] (fn:sub_004DB360_LayerBlendOverride@0x004DB360, fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0, 0x004DB390..0x004DB535, 0x00471266..0x00471391)
  1. fade: i32 ← UnitGetStat(unit, 181)                                       ; stat 181 (fade)
     override: u8 ← 0; hasOverride: bool ← false
     if unit.type = 0 and fade ≠ 0:              override ← 1; hasOverride ← true
     else if unit.type = 1 and 1 ≤ fade ≤ 15:    override ← 1; hasOverride ← true
     else if unit.type = 1 and fade ≥ 16 and MonHasEtherealItem(unit):
                                                 override ← 1; hasOverride ← true
  2. if not hasOverride and layerItem ≠ NULL and layerItem.Trans ≠ 0:         ; +0x12C
       override ← layerItem.TransTbl; hasOverride ← true                      ; +0x12D
  3. if not hasOverride and unit.type = 0 and layerItem ≠ NULL and (layerItem.flags & 0x400000) ≠ 0:
       if layer ∈ {5 (RH), 6 (LH)}:              override ← 1; hasOverride ← true   ; [C] live (run:2026-12-20-client-visuals)
       else if layer = 7 (SH):                   override ← 2; hasOverride ← true   ; [C] live (run:2026-12-20-client-visuals)
  4. if occluded:                                return 1                     ; param_2 != 0
  5. if hasOverride:                             return override
  6. if CofLayerTransparent(cof, layer) ≠ 0:     return CofLayerTransType(cof, layer) ; b3 != 0 → b4
  7. if hovered:                                 return 7                     ; light ← clamp(light × 2, 0x40, 0xFF)
  8. return 5                                                                 ; opaque
```

- D4. **State hue shifts (`States.colorshift`).** `fn:sub_004FB0C0_Pl2HueShiftGet@0x004FB0C0(idx)` returns `&g_Pl2HueVars[idx × 0x100]` (`pl2 + 0x53500`, indexing `hue_vars[0..110]` and `red/green/blue_tones` `111..113`). When `unit+0x6C` (`colorshift`, maintained by `fn:sub_004D97F0_UnitUpdateStateColor@0x004D97F0` from the active state with maximum `tbl:States.txt:colorpri`) is non-zero, `CompositeUnitDraw` (`0x0047101C`) uses that hue table in place of the monster `palshift.dat` / `randtransforms.dat` table. [I] (`fn:sub_004FB0C0_Pl2HueShiftGet@0x004FB0C0`, `data:g_Pl2HueVars@0x007D6468`, `fn:sub_004D97F0_UnitUpdateStateColor@0x004D97F0`, `tbl:States.txt:colorshift`)
- D5. **Per-pixel blitter transform order and two quirks (`fn:sub_00608540_RleBlit@0x00608540`).** `fn:sub_006014C0_CelBlitDispatch@0x006014C0` dispatches through `data:g_CelBlitTable@0x006E3688` (index `0` → `RleBlit`). In `RleBlit`, RLE control bytes `>= 0x80` are transparent skips (`0x80` = end of row), while bytes `< 0x80` introduce literal pixel runs. Every literal pixel byte `px` — **including a literal `0` byte if present** (no `px == 0` guard exists) — is transformed by the four-way table combination:
  - `light = NULL, blend = NULL, shift ≠ NULL`: `dst ← shift[px]` (`0x006086D0`)
  - `light = NULL, blend ≠ NULL, shift ≠ NULL`: `dst ← blend[dst × 256 + shift[px]]` (`0x006086F8`)
  - `light ≠ NULL, blend = NULL, shift ≠ NULL`: `dst ← light[shift[px]]` (`0x00608762` — **shift before light**)
  - `light ≠ NULL, blend ≠ NULL`: `dst ← blend[dst × 256 + light[px]]` (`0x00608795` — **`shift` is dropped** when both `light` and `blend` are non-null) [I] (`fn:sub_00608540_RleBlit@0x00608540`, `fn:sub_006014C0_CelBlitDispatch@0x006014C0`, `data:g_CelBlitTable@0x006E3688`)

### E. Item colour shifts (`items/palette/*.dat`) and item cel selection

```
E1. ITEMGFX_GetShiftMap(type: i32, colour: i32) → u8*:                        [C] (fn:ITEMGFX_GetShiftMap@0x00600C20, run:2026-12-20-cof-palette-emu, run:2026-12-20-client-visuals)
  1. if type ≥ 9 or colour ≥ 21: return NULL                                  ; signed cmp (0x00600C26, 0x00600C2E)
  2. if type = 0 or type = 3 or type = 4: return NULL                         ; gold (3) and brown (4) rejected (0x00600C37..0x00600C3F)
  3. return g_ItemShiftMapsB + (type × 0x69 + colour) × 0x100                 ; 0x6900 = 21 × 5 × 256 stride

E2. ITEMGFX_PackShiftCode(type: u32, colour: u32) → u8:                       [C] (fn:ITEMGFX_PackShiftCode@0x0062A250, run:2026-12-20-cof-palette-emu, run:2026-12-20-client-visuals)
  1. if type = 0 or type > 8 or colour > 20: return 0
  2. return ((type << 5) + (colour & 0x1F)) & 0xFF                            ; type = 8 wraps mod 256 to colour (code >> 5 = 0)

E3. ITEMGFX_ShiftMapFromCode(code: u8) → u8*:                                 [C] (fn:ITEMGFX_ShiftMapFromCode@0x005038D0, run:2026-12-20-cof-palette-emu)
  1. type: u32 ← code >> 5; colour: u32 ← code & 0x1F
  2. if colour > 20: return NULL
  3. if type = 0: return g_ItemShiftMapsA + (8 × 0x69 + colour) × 0x100       ; decodes wrapped type 8 (invgreybrown)
  4. if type ≥ 9 or type = 3 or type = 4: return NULL                         ; rejects gold (3) and brown (4)
  5. return g_ItemShiftMapsA + (type × 0x69 + colour) × 0x100
```

- E4. **Two identical shift buffers; `gold` and `brown` loaded yet never served.** Both `fn:ITEMGFX_LoadShiftFilesA@0x00505550` (`g_ItemShiftMapsA`) and `fn:ITEMGFX_LoadShiftFilesB@0x00600B80` (`g_ItemShiftMapsB`) read `0x1500` bytes (`21 × 256`) of all eight files in order `1..8 = grey, grey2, gold, brown, greybrown, invgrey, invgrey2, invgreybrown` (slot `0` is never loaded), yet both `E1` and `E3` return `NULL` for types `3` (`gold`) and `4` (`brown`). [I] loaders (`fn:ITEMGFX_LoadShiftFilesA@0x00505550`, `fn:ITEMGFX_LoadShiftFilesB@0x00600B80`); [C] rejection (`fn:ITEMGFX_GetShiftMap@0x00600C20`, `fn:ITEMGFX_ShiftMapFromCode@0x005038D0`, `run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals`)
- E5. **Per-item colour selection (`fn:ITEMGFX_GetItemShift@0x0062C100`) and worn-layer suppression (`fn:sub_004DB570_WornLayerShift@0x004DB570`).** Given `(owner, item, &outCode, inv)`:
  1. If `owner ≠ NULL` and an active state on `owner` carries an item colour (`States+0x2C < 21`) matching `item`'s item type (`States+0x2A`), that colour wins first, always using base `Transform` (`+0x141`).
  2. Otherwise `type` is base `InvTrans` (`+0x142`) when `inv ≠ 0` (UI draw `fn:sub_0046EE80_ItemCelDrawUi@0x0046EE80`) and base `Transform` (`+0x141`) when `inv = 0` (ground draw `fn:sub_00471EC0_UnitDraw@0x00471EC0` and worn layers `WornLayerShift`).
  3. `colour` comes by quality: unique → `UniqueItems.invtransform`/`chrtransform` (`+0x39`/`+0x38`); set → `SetItems.invtransform`/`chrtransform` (`+0x41`/`+0x40`) — a blank (`< 0`) colour returns `NULL` with **no fallback** to an affix colour; magic/rare → first of suffixes 1–3 then prefixes 1–3 with `+0x56 ≠ 0xFF`, else automagic (`+0x36`); other qualities → first socketed gem's colour, else automagic.
  4. In `CompositeUnitDraw`, `WornLayerShift` runs for players only when `unit->colorshift ≠ 0x6C` (`108`, freeze/cold tint — frozen players suppress worn-item shifts so the blue state tint dominates, `0x00471250`), returning `NULL` if the layer item's `alternategfx`/`code` is `"lit "` and falling back to the unit's base shift when `ITEMGFX_GetItemShift` returns `NULL`. [I] (`fn:ITEMGFX_GetItemShift@0x0062C100`, `fn:sub_004DB570_WornLayerShift@0x004DB570`, `0x00471250`, `tbl:Armor.txt:Transform`, `tbl:Armor.txt:InvTrans`, `tbl:UniqueItems.txt:chrtransform`, `tbl:SetItems.txt:invtransform`)
- E6. **Item inventory and ground cel name (`fn:ITEMGFX_SelectCelName@0x004DABC0`).** Item modes `{0, 1, 2, 4, 6}` use inventory art (first non-empty of: identified set `SetItems.invfile` / base `setinvfile`; identified unique with file index `> 0` `UniqueItems.invfile` / base `uniqueinvfile`; `ItemTypes.VarInvGfx > 0` → `InvGfx[min(g, VarInvGfx − 1)]`; base `invfile`); modes `{3, 5}` use ground art (`UniqueItems.flippyfile` if unique with file index `≥ 0`, or `SetItems.flippyfile` if set, else base `flippyfile` — no identification test and no `VarInvGfx`). [I] (`fn:ITEMGFX_SelectCelName@0x004DABC0`, `fn:sub_004DAA70_ItemModeToArtSet@0x004DAA70`, `tbl:SetItems.txt:invfile`, `tbl:UniqueItems.txt:invfile`, `tbl:ItemTypes.txt:VarInvGfx`)

### F. Monster colour shifts (`palshift.dat`, `randtransforms.dat`, `greenblood.dat`)

```mermaid
flowchart TD
  Start["ClientMonCreate (0x004665B7)"] --> Base["idx = (TransLvl #lt; 8) ? (TransLvl + 2) : 2"]
  Base --> Boss{"boss (flags & 0x08)<br/>and !noUniqueShift?"}
  Boss -->|yes| Rand["idx = MonRandTransformPick(unit, nameSeed)<br/>returns 9..38"]
  Boss -->|no| MS2
  Rand --> MS2{"MonStats2.Utrans[diff] != 0?"}
  MS2 -->|"== 255"| Pet["idx = PetIsHostileToLocal(unit) ? 0 : 1"]
  MS2 -->|"!= 0, != 255"| MS2Val["idx = MonStats2.Utrans[diff]"]
  MS2 -->|"== 0"| SU
  Pet --> SU
  MS2Val --> SU{"superunique (flags & 0x02)<br/>and SU.Utrans[diff] != 0?"}
  SU -->|yes| SUVal["idx = SuperUniques.Utrans[diff]"]
  SU -->|no| Clamp
  SUVal --> Clamp{"idx >= 30 (0x1E)?"}
  Clamp -->|"yes (QUIRK)"| Clamped["idx = 2 (palshift slot 2)"]
  Clamp -->|no| Store["UnitGfxData.basePalShift = activePalShift = idx"]
  Clamped --> Store
```

```
F1. ClientMonCreate_AssignPalShift(unit: Unit*, classId: i32, monData: MonsterData*, diff: i32):
                                                                              [C] cascade & clamp on 211 live monsters, 3 boss clamps (fn:sub_00466360_ClientMonCreate@0x00466360, 0x004665B7..0x004666C1, run:2026-12-20-client-visuals)
  1. al: u8 ← MonStats[classId].TransLvl                                      ; +0x4D
     idx: i32 ← (al < 8) ? ((i32) al + 2) : 2                                 ; 2..9 (0x004665BA)
  2. if (monData.flags & 0x08) ≠ 0 and not MonStats2FlagTest(classId, 15):    ; boss (NOT champion 0x04!), !noUniqueShift
       idx ← MonRandTransformPick(unit, monData.nameSeed)                     ; 9..38 (F2)
  3. b: u8 ← MonStats2[mon].Utrans[diff]                                      ; +0x122 + diff (0x004665F3)
     if b ≠ 0:
       if b = 0xFF:                                                           ; stock: 363 necroskeleton, 364 necromage [I] (0x0046665E)
         idx ← (PetIsHostileToLocal(unit) ≠ 0) ? 0 : 1
       else:
         idx ← (i32) b
  4. if (monData.flags & 0x02) ≠ 0:                                           ; superunique (0x00466665)
       su: u8 ← SuperUniques[monData.suId].Utrans[diff]                       ; +0x28 + diff
       if su ≠ 0: idx ← (i32) su
  5. if idx ≥ 30:                                                             ; cmp edi, 0x1E (0x004666A3) — QUIRK!
       idx ← 2                                                                ; silently discards randtransforms[22..29]
  6. UnitGfxData.basePalShift ← idx; UnitGfxData.activePalShift ← idx

F2. MonRandTransformPick(unit: Unit*, nameSeed: u32) → i32:                   [C] (fn:sub_00477620_MonRandTransformPick@0x00477620, run:2026-12-20-cof-palette-emu, run:2026-12-20-client-visuals)
  1. if unit = NULL: return 9
  2. RNG_SeedInit(&unit.seed, (nameSeed & 0xFFFF) + unit.classId)             ; client unit+0x20, seed_hi ← 666
  3. seed: u64 ← (u64) unit.seed.lo × 0x6AC690C5 + (u64) unit.seed.hi         ; draw#1 (client unit+0x20 only)
     unit.seed ← seed
  4. return (i32) ((u32) seed mod 30) + 9                                     ; unsigned mod 30 → 9..38

F3. MonPalShiftGet(unit: Unit*) → u8*:                                        [C] I/O map 84/84 emu + 16/16 live (fn:sub_00477530_MonPalShiftGet@0x00477530, run:2026-12-20-cof-palette-emu, run:2026-12-20-client-visuals)
  1. if unit = NULL or unit.type ≠ 1: return NULL
  2. rec: MonPalShiftRecord* ← g_MonPalShiftIndex[unit.classId].ptr
     if rec = NULL: return NULL
  3. idx: i32 ← UnitGetActivePalShift(unit)                                   ; UnitGfxData+0x38
  4. if idx ∈ {0, 1}:
       if (u32)(unit.classId − 363) ≤ 1: return &rec.rawMaps[idx]             ; 363 necroskeleton, 364 necromage only
       return NULL
  5. if idx ∈ 2..7:
       if g_LocalBloodFlag ≠ 0 and MonStats2.localBlood = 2:
         return &rec.greenMaps[idx]                                           ; +0x804 greenblood-overlaid copy
       return &rec.rawMaps[idx]                                               ; +0x004
  6. ; idx ∉ 0..7:
     if g_HasRandTransforms ≠ 0:
       Assert (u32)(idx − 8) ≤ 29                                             ; 8..37; fatal assert 0x00408090 line 0x160
       return &g_RandTransforms[(idx − 8) × 0x100]
     ; fallback if g_HasRandTransforms = 0: falls through to step 5
```

- F4. **Startup loading and `greenblood.dat` composition.** At startup, `fn:sub_00476EA0_ColorDatLoad@0x00476EA0` loads `monsters\randtransforms.dat` (`30 × 256` B) into `data:g_RandTransforms@0x007B9580` (`g_HasRandTransforms ← 1`) and `monsters\greenblood.dat` (`256` B) into `data:g_pGreenBlood@0x007BB384`, while `fn:sub_0044DBE0_LocalBloodInit@0x0044DBE0` sets `data:g_LocalBloodFlag@0x007A05FC ← 1` iff `Data\Local\Color.txt`'s first byte is `'1'`. Per-class `palshift.dat` loading (`fn:sub_00477170_MonPalShiftLoad@0x00477170`) copies `8 × 256` B into `rawMaps` (`+0x004`) and, when `MonStats2.localBlood == 2`, calls `fn:sub_00477060_MonPalShiftApplyGreenBlood@0x00477060` to build `greenMaps` (`+0x804`) by replacing every byte `b` whose `g_pGreenBlood[b] ≠ 0` with `g_pGreenBlood[b]`. Beyond `F3` and monster layer `S8` (`C2`), `fn:sub_00477680_GetGreenBloodMap@0x00477680` has only two other call sites: missiles in `fn:sub_00471EC0_UnitDraw@0x00471EC0` (`0x00472179`, `tbl:Missiles.txt:LocalBlood` `≠ 0` and `g_LocalBloodFlag ≠ 0`) and overlays in `fn:sub_0046E300_UnitOverlayDraw@0x0046E300` (where the return value is discarded; see [overlays.md § C3](overlays.md#c-rendering-predraw-trans-and-hud-charge-icons)). [I] (`fn:sub_00476EA0_ColorDatLoad@0x00476EA0`, `fn:sub_0044DBE0_LocalBloodInit@0x0044DBE0`, `fn:sub_00477170_MonPalShiftLoad@0x00477170`, `fn:sub_00477060_MonPalShiftApplyGreenBlood@0x00477060`, `fn:sub_00477680_GetGreenBloodMap@0x00477680`, `0x00472179`)

## Outputs

- **Resolved COF entry (`A2`)**: `CofCacheEntry*` (`cofData` bytes, `flags & 1` distinguishing bundled vs loose) linked onto `UnitGfxData.cofList`. [C] (`fn:sub_0046E740_UnitCofLoad@0x0046E740`, `run:2026-12-20-client-visuals`)
- **COF direction and layer order (`B1`, `B2`, `C1`)**: direction index `0 ..< D` and `L`-byte back-to-front `Composit` draw order slice. [C] (`fn:sub_00600E20_DirRemap@0x00600E20`, `fn:sub_004DB110_CofOrderPtr@0x004DB110`, `run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals`)
- **Cel draw submissions (`C2`)**: sequence of `fn:sub_004F6480_DrvDrawCel@0x004F6480` / `fn:sub_004F6450_DrvDrawCelPerspective@0x004F6450` calls carrying `GfxCelDesc`, screen `(x, y)`, `light`, `draw_mode` (`0..7`), and optional 256-byte `shift_map`. [C] composite order & ethereal modes (`fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0`, `run:2026-12-20-client-visuals`), [I] driver boundary (`0x004F6480`, `0x004F6450`)
- **Monster & item shift pointers (`E1..E3`, `F1..F3`)**: 256-byte remap pointer (or `NULL`), plus `UnitGfxData.basePalShift`/`activePalShift` (`0..29`) and updated client `unit+0x20` seed on boss rolls. [C] (`fn:ITEMGFX_GetShiftMap@0x00600C20`, `fn:sub_00466360_ClientMonCreate@0x00466360`, `fn:sub_00477530_MonPalShiftGet@0x00477530`, `run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals`)

## Worked example

1. **Direction remap and COF order (`run:2026-12-20-cof-palette-emu`):**
   - `DirRemap(facing=5, D=8)`: `((5 + 32 ÷ 8) × 8 ÷ 64) mod 8 = (9 × 8 ÷ 64) mod 8 = 1` (truncating without `+ 4` gives `0` and fails `160` emulated / `130` live cases). [C] (`fn:sub_00600E20_DirRemap@0x00600E20`, `run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals`)
   - `CofOrderPtr(cof, dir=3, frame=2)` with `L=4, F=8`: offset `0x1C + 9×4 + 8 + (3×8 + 2)×4 = 28 + 36 + 8 + 104 = 176` (`0xB0`). [C] (`fn:sub_004DB110_CofOrderPtr@0x004DB110`, `run:2026-12-20-cof-palette-emu`)
2. **Item type-8 code wrap (`run:2026-12-20-cof-palette-emu`):**
   - `ITEMGFX_PackShiftCode(type=8, colour=12)`: `((8 << 5) + 12) & 0xFF = 0x10C & 0xFF = 0x0C` (`code >> 5 = 0`).
   - `ITEMGFX_ShiftMapFromCode(0x0C)`: sees `type = 0, colour = 12 ≤ 20` and returns `g_ItemShiftMapsA + (8 × 0x69 + 12) × 0x100` (`invgreybrown.dat` map `12`). By contrast, `ITEMGFX_GetShiftMap(3, 12)` (`gold`) and `ITEMGFX_GetShiftMap(4, 12)` (`brown`) both return `NULL`. [C] (`fn:ITEMGFX_PackShiftCode@0x0062A250`, `fn:ITEMGFX_ShiftMapFromCode@0x005038D0`, `fn:ITEMGFX_GetShiftMap@0x00600C20`, `run:2026-12-20-cof-palette-emu`)
3. **Boss tint roll clamped `>= 30 → 2` (`run:2026-12-20-client-visuals`):**
   - Three live random bosses created in Act III Travincal (`r78p3-s1-78103-sor-a3.log`) rolled `MonRandTransformPick` outcomes `33`, `36`, and `38`. In all three cases, `ClientMonCreate` (`0x004666A3`) clamped `idx >= 30` to `2` (`palshift.dat` slot `2`), whereas Act V Eldritch (`suid = 49`) kept `SuperUniques.Utrans[0] = 21` (`< 30`). [C] (`fn:sub_00466360_ClientMonCreate@0x00466360`, `fn:sub_00477620_MonRandTransformPick@0x00477620`, `run:2026-12-20-client-visuals`)

## Reimplementation notes

- **Act V loads `cmncof_a6.d2`, not `cmncof_a5.d2`, and players never use `chars_cof.d2`.** `g_CharCofCache` stays unbundled (`loaded = 0`) so all player COFs load as loose `.cof` files, while `cmncof_a5.d2`, `cmncof_a7.d2` and `chars_cof.d2` are never referenced anywhere in `Game.exe`; Act V expansion monsters absent from `cmncof_a6.d2` fall back to loose `.cof` files. [C] Acts I/III/IV/V & players (`fn:sub_0046F310_CofBundleLoadAct@0x0046F310`, `fn:sub_0046E740_UnitCofLoad@0x0046E740`, `run:2026-12-20-client-visuals`), [I] Act II (`0x006D6C30`)
- **`DirRemap` rounds to the nearest bin, not floor-truncates.** `((facing + 32 ÷ D) × D ÷ 64) mod D`; omitting `+ 32 ÷ D` diverges on `160/448` valid pairs (`130/1 200` live calls). [C] (`fn:sub_00600E20_DirRemap@0x00600E20`, `data:g_DirRemapTable@0x006E55A0`, `run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals`)
- **COF layer order is direction-major, not frame-major.** `CofOrderPtr` indexes `0x1C + 9·L + F + (dir·F + frame)·L`; frame-major indexing fails `19/24` emulated and `328/1 200` live calls. [C] (`fn:sub_004DB110_CofOrderPtr@0x004DB110`, `run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals`)
- **`PALETTE_LoadAct` overwrites every 4th byte of `base_palette` with `peFlags = 0x05`.** On-disk `pal.pl2` bytes `0x00003, 0x00007, …` are `0x00`, but the RAM copy carries Win32 `0x05` (`PC_RESERVED | PC_NOCOLLAPSE`). [C] (`fn:PALETTE_LoadAct@0x004FB1E0`, `0x004FB350`, `run:2026-12-20-client-visuals`)
- **`draw_mode = 8` (`Overlay[157]`) falls through to opaque and reads past `g_DdDrawModeKinds`.** The 8-entry mode-kind table covers `0..7`; `draw_mode = 8` selects `blend_table = NULL` (opaque) while reading adjacent `0x00FFFFFF` (harmlessly overwritten before blit). [I] (`fn:sub_00511D70_DdDrawModeTable@0x00511D70`, `fn:sub_00511FB0_DdDrawCel@0x00511FB0`, `data:g_DdDrawModeKinds@0x0072F7D0`)
- **`RleBlit` remaps literal pixel `0` and drops `shift` when both `light` and `blend` are non-null.** There is no `px == 0` transparency guard inside a literal pixel run; when `light ≠ NULL` and `blend = NULL`, `shift` runs before `light` (`light[shift[px]]`), but when both `light ≠ NULL` and `blend ≠ NULL`, `shift` is skipped completely (`blend[dst × 256 + light[px]]`). [I] (`fn:sub_00608540_RleBlit@0x00608540`, `0x00608762`, `0x00608795`)
- **Item shift types `3` (`gold`) and `4` (`brown`) always return `NULL`, and type `8` wraps mod 256.** Both `ITEMGFX_GetShiftMap` and `ITEMGFX_ShiftMapFromCode` reject `3` and `4` even though all eight `.dat` files are loaded; `ITEMGFX_PackShiftCode` wraps `8 << 5 = 0x100` to `code >> 5 = 0`, which `ITEMGFX_ShiftMapFromCode` decodes back to slot `8` (`invgreybrown`). [C] (`fn:ITEMGFX_GetShiftMap@0x00600C20`, `fn:ITEMGFX_PackShiftCode@0x0062A250`, `fn:ITEMGFX_ShiftMapFromCode@0x005038D0`, `run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals`)
- **Blank unique/set colours do not fall back to affix colours, and frozen players (`colorshift = 0x6C`) suppress worn item shifts.** [I] (`fn:ITEMGFX_GetItemShift@0x0062C100`, `fn:sub_004DB570_WornLayerShift@0x004DB570`, `0x00471250`)
- **`ClientMonCreate` clamps monster `palshift` indices `>= 30` (`0x1E`) to `2` instead of `38`, and skips random tints for plain champions.** `MonRandTransformPick` returns `9..38` (on `MonsterData.flags & 0x08` boss only, not `0x04` champion), and `0x004666A3` replaces any `idx >= 30` with `2` (`palshift.dat` slot `2`) — silently discarding `randtransforms.dat` slots `22..29` for `9/30` of boss rolls (`3` live bosses `33, 36, 38 → 2`) and all `12/66` stock SuperUniques with `Utrans >= 30` (preventing `Wyand Voidfinger`'s `Utrans = 38` from hitting `MonPalShiftGet`'s `idx - 8 <= 29` fatal assert). [C] boss clamp (`fn:sub_00466360_ClientMonCreate@0x00466360`, `0x004666A3`, `fn:sub_00477620_MonRandTransformPick@0x00477620`, `run:2026-12-20-client-visuals`), [I] SuperUnique `>= 30` live path (`0x00466665..0x004666A3`, `tbl:SuperUniques.txt:Utrans`)
- **`MonPalShiftGet` restricts `palshift.dat` slots `0` and `1` to `necroskeleton` (`363`) and `necromage` (`364`).** Every other monster class returns `NULL` for `idx ∈ {0, 1}`, and any `idx ∉ 0..7` outside `8..37` hits fatal assert `0x00408090` line `0x160` when `g_HasRandTransforms ≠ 0`. [C] (`fn:sub_00477530_MonPalShiftGet@0x00477530`, `run:2026-12-20-cof-palette-emu`)

## Evidence

- [docs/findings/client/0002-cof-compositing-and-palettes.md](../../findings/client/0002-cof-compositing-and-palettes.md)
- [docs/findings/items/0003-item-graphics.md](../../findings/items/0003-item-graphics.md)
- [docs/findings/data/0006-loaded-tables-and-bundles.md](../../findings/data/0006-loaded-tables-and-bundles.md)
- [docs/findings/client/experiments.md](../../findings/client/experiments.md) (`run:2026-12-20-cof-palette-emu`, `run:2026-12-20-client-visuals`)
- [docs/formats/cof.md](../../formats/cof.md), [docs/formats/cofbundle.md](../../formats/cofbundle.md), [docs/formats/palette.md](../../formats/palette.md), [docs/formats/item-palette.md](../../formats/item-palette.md)
- [docs/tables/Composit.md](../../tables/Composit.md), [docs/tables/compcode.md](../../tables/compcode.md), [docs/tables/MonStats2.md](../../tables/MonStats2.md), [docs/tables/colors.md](../../tables/colors.md)

## Open questions

- [L] **Hardware 3D blend parity (Direct3D `0x006B6B40` and Glide `0x0050B0D0`).** Software DirectDraw/GDI `.pl2` blend modes `0..7` are specified here; OS graphics driver wrappers stay out of scope per [ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md).
- [L] **`.d2s` character-select preview colour-byte `+1` offset.** `fn:sub_00503BA0_CompositeDraw@0x00503BA0` passes `struct+0x28+layer` straight to `ITEMGFX_ShiftMapFromCode`; tracing where the character-select preview deserializer subtracts `1` from the `+1`-encoded byte written by `fn:sub_0063E510_CompositeFromEquip@0x0063E510` belongs to [plan 0080](../../plans/done/0080-client-ui-tooltips-automap-prediction.md).
