# 0078 — Client gameplay visuals: COF layer composition, palette shifts, overlays and client skill/missile functions

> **Status:** in-progress (approved by owner, 2026-12-20; Phase 0 ADR-0040 accepted)
> **Created:** 2026-12-20
> **Owner skill(s):** human (Phase 0), archivist (Phase 1), reverser (Phases 2 and 3), spec-writer (Phase 4)
> **Related ADRs:** [0001-target-toolchain-evidence-sources](../adrs/0001-target-toolchain-evidence-sources.md), [0003-runtime-experiments](../adrs/0003-runtime-experiments.md), [0005-presentation-formats-tools-only](../adrs/0005-presentation-formats-tools-only.md), [0015-emulated-reproduction](../adrs/0015-emulated-reproduction.md), [0020-skills-phase-in-two-plans](../adrs/0020-skills-phase-in-two-plans.md), [0040-scope-client-presentation-rendering-ui](../adrs/0040-scope-client-presentation-rendering-ui.md)

## TL;DR

How does the client assemble a unit's sprite layers from COF descriptors, COF bundles and DCC/DC6 animations, apply `.pl2`, `palshift.dat`, `randtransforms.dat`, `greenblood.dat` and item colour shifts, drive `Overlay.txt` effects, and execute the client-side skill (`CltStFunc`, `CltDoFunc`, `CltPrgFunc`) and missile (`CltDoFunc`, `CltHitFunc`) functions? Once [ADR-0040](../adrs/0040-scope-client-presentation-rendering-ui.md) is accepted, this plan completes byte-level format coverage of the 72 monster colour `.dat` files and `.pl2` blend sub-tables, indexes and reads every stock-referenced client skill/missile function, corroborates layer composition, colour transforms and overlay/effect creation in p-code emulation and short client gdb runs, and writes `docs/specs/client/{compositing,overlays,effects}.md` plus `docs/wiki/visuals.md`.

## Context

- **What already exists:**
  - Format decoders and docs (`[C]` byte layouts under [ADR-0005](../adrs/0005-presentation-formats-tools-only.md)): [`dc6.md`](../formats/dc6.md), [`dcc.md`](../formats/dcc.md), [`cof.md`](../formats/cof.md), [`cofbundle.md`](../formats/cofbundle.md) (`fn:sub_0046DDF0_CofBundleParse@0x0046DDF0`, `fn:sub_0046F310_CofBundleLoadAct@0x0046F310`, `data:g_ClientCofCache@0x007A78F0`), [`palette.md`](../formats/palette.md), [`item-palette.md`](../formats/item-palette.md) (carrying `[L]` pairings for transform types 3/4 and unique/set colour rows), and [`animdata.md`](../formats/animdata.md).
  - Findings: [`items/0003-item-graphics.md`](../findings/items/0003-item-graphics.md) (inventory icon and flippy selection `[I]`) and [`data/0006-loaded-tables-and-bundles.md`](../findings/data/0006-loaded-tables-and-bundles.md) (`fn:COMPOSIT_BuildCofName@0x0064F5B0`, `fn:sub_00664150_OverlayLoad@0x00664150`, `GreenBlood.dat` / `RandTransforms.dat` loader `0x00476EA0`, `palshift.dat` path builder `0x00477170`).
  - Server counterparts (`reviewed`): [`skills/dispatch`](../specs/skills/dispatch.md), [`skills/missiles`](../specs/skills/missiles.md), [`skills/catalogue`](../specs/skills/catalogue.md) and [`anim/timing`](../specs/anim/timing.md).
- **Research-map rows & wiki owner:** adds three rows under the Client band in [`docs/specs/README.md`](../specs/README.md) — `client/compositing`, `client/overlays` and `client/effects` — with wiki owner `docs/wiki/visuals.md` (created in Phase 4 and extended by [plan 0079](0079-isometric-world-renderer-and-lighting.md)).
- **Resources & budget:** Phase 1 uses `0` Ghidra / `0` slots; Phase 2 runs sequential static batches with `≤1`–`2` headless Ghidra (`-Xmx3G` each); Phase 3 uses `1` harness slot (`slot 1`).

## Phases

### Phase 0 — Accept ADR-0040
- **Owner skill:** human
- **What:** owner accepts, amends or rejects [ADR-0040](../adrs/0040-scope-client-presentation-rendering-ui.md).
- **Done when:** ADR-0040 status is `accepted`.

### Phase 1 — Monster colour `.dat` formats, `.pl2` sub-table layout and client visual table index
- **Owner skill:** archivist (no Ghidra, no slot)
- **What:** survey and document the byte layouts of `monsters/*/cof/palshift.dat` (`70` files × `2 048 B`), `monsters/randtransforms.dat` (`7 680 B`), `monsters/greenblood.dat` (`256 B`) and all `.pl2` shade/alpha/blend sub-table offsets in [`palette.md`](../formats/palette.md) and [`docs/formats/README.md`](../formats/README.md) (`tools/palette.py` + gate survey), and build the stock function-ID index for `CltStFunc`, `CltDoFunc`, `CltPrgFunc`, `CltCalc1..3` in [`Skills.md`](../tables/Skills.md) and `CltDoFunc`, `CltHitFunc`, `CltSubMissile1..3` in [`Missiles.md`](../tables/Missiles.md) (plus client-read columns of [`Overlay.md`](../tables/Overlay.md), [`Composit.md`](../tables/Composit.md), [`compcode.md`](../tables/compcode.md) and [`MonStats2.md`](../tables/MonStats2.md)).
- **Outputs:** `docs/formats/palette.md`, `docs/formats/README.md`, `docs/tables/{Skills,Missiles,Overlay,Composit,compcode,MonStats2}.md`, `tools/palette.py`, `tools/clt_skills_survey.py`, `tools/gate.py` + `tools/gate/baselines/`.
- **Done when:**
  - every byte of all `72` monster colour `.dat` files and all `16` `.pl2` files is accounted for by `tools/palette.py survey` (`[C]`), updating `.dat` and `.pl2` rows in `docs/formats/README.md`;
  - `tools/clt_skills_survey.py` enumerates every distinct stock `Clt*` skill and missile function ID and the rows referencing it (`[C]`);
  - `python3 -I tools/gate.py --full=palette` is green.

### Phase 2 — Static readings and emulation (three batches: P2a compositing & palettes, P2b overlays, P2c `Clt*` catalogue)
- **Owner skill:** reverser (static + p-code emulation under [ADR-0015](../adrs/0015-emulated-reproduction.md); `≤2` headless Ghidra `-Xmx3G`, no slot)
- **What:**
  - **Batch P2a (compositing & palette transforms):** trace unit COF lookup (bundle cache vs loose `.cof`), direction rotation mapping (COF direction vs game facing `0..31` / `0..63`), 16-layer `Composit` draw-priority walk, equipment/monster `compcode` token resolution (`MonStats2` component columns, player armour `armtype` and `wclass`/`2handedwclass`), COF layer blend/shadow modes into `.pl2` sub-tables, item colour-shift resolution (answering the `[L]` transform-type and unique/set rules in [`item-palette.md`](../formats/item-palette.md)), monster `palshift.dat` index pick, champion/boss `randtransforms.dat` tint pick, and `greenblood.dat` substitution.
  - **Batch P2b (overlays):** trace `Overlay` attachment, `PreDraw`, `1ofN`, `Dir`, offset/height positioning, frame rate/loop expiry, and stat/state/packet (`0xA8`/`0xAA`/missile) overlay triggers.
  - **Batch P2c (`Clt*` skill & missile functions):** locate the client skill start/do/prg and client missile do/hit function tables, read every stock-referenced function ID (grouping shared families as in [plan 0046](done/0046-skills-function-catalogue.md)), record what client missiles, overlays and sound triggers each spawns and which client seed it steps, and verify static/emulated isolation from server game and unit seeds.
- **Outputs:** `docs/findings/client/0002-cof-compositing-and-palettes.md`, `docs/findings/client/0003-overlays.md`, `docs/findings/client/0004-clt-skills-missiles.md` (split per family if >800 lines), `docs/findings/client/experiments.md`, `re/symbols.csv`, `re/types/client_gfx.h`.
- **Done when:**
  - COF layer selection, direction remap and palette-shift table resolution are emulated `[C]` against `tools/cof.py` / `tools/palette.py`;
  - `100 %` of stock-referenced `Clt*` skill and missile function IDs from Phase 1's index are named in `re/symbols.csv` and documented `[I]` (with core dispatch and representative families emulated `[C]`);
  - `python3 -I tools/gate.py` is green after each batch's Tier B check.

### Phase 3 — Client harness corroboration
- **Owner skill:** reverser (harness, slot 1)
- **What:** run scripted client gdb sessions on slot 1 logging (a) resolved COF descriptors, layer tokens and `.pl2`/`palshift`/item transform pointers across player gear swaps, monsters and bosses; (b) overlay spawns and frame lifecycles; and (c) client skill/missile `Clt*` dispatches and client-vs-server seed separation, checking all logged events against Python models.
- **Outputs:** raises in `docs/findings/client/0002`–`0004`, `docs/findings/client/experiments.md` (`run:...` records), `tools/client_visuals_check.py`.
- **Done when:** `tools/client_visuals_check.py` reproduces logged COF layer stacks, palette-map selections, overlay lifecycles and sampled `Clt*` dispatches with `0` mismatches (`[C]`), and slot 1 is stopped and saves restored.

### Phase 4 — Specs (`client/compositing`, `client/overlays`, `client/effects`), format sync and wiki page
- **Owner skill:** spec-writer (with an archivist backlog entry or reader-lane pass if `item-palette.md` updates `[L]` → `[C]`/`[I]`; no Ghidra, no slot)
- **What:** write `docs/specs/client/compositing.md`, `docs/specs/client/overlays.md` and `docs/specs/client/effects.md`, update `docs/specs/client/README.md`, `docs/specs/quirks/README.md`, `docs/specs/README.md` and `README.md`, and write `docs/wiki/visuals.md` (linked in `docs/wiki/README.md`).
- **Outputs:** `docs/specs/client/{compositing,overlays,effects,README}.md`, `docs/specs/quirks/README.md`, `docs/specs/README.md`, `docs/wiki/visuals.md`, `docs/wiki/README.md`, `README.md`.
- **Done when:**
  - every stock COF composition rule, palette transform, overlay lifecycle and `Clt*` skill/missile function is specified without `[L]` in spec bodies;
  - `tools/quirks.py check` and `tools/gate.py` are green (`0` errors, `W4` `0` warnings), and a **Tier A review** accepts the specs and wiki page.

## Open questions

- Which of the unreferenced COF bundles (`chars_cof.d2`, `cmncof_a5.d2`, `cmncof_a7.d2`, noted in [`data/0006`](../findings/data/0006-loaded-tables-and-bundles.md)) leave Act V players/monsters falling back entirely to loose `.cof` reads in `d2exp.mpq` / `d2char.mpq` (verified live in Phase 3).
- How client-only cosmetic missiles (such as corpse blood splatters, weather or aura sparks) allocate and step their client unit IDs without colliding with S2C-assigned server missile IDs.

## Implementation log

_(lanes append dated entries as phases land: what was found, the confidence reached, surprises)_

### 2026-12-20 — Phase 1: monster colour .dat files, .pl2 audit and Clt* function index (lane/a78p1, archivist)

- **Palettes & monster colour `.dat` files (`docs/formats/palette.md`, `docs/formats/README.md`, `tools/palette.py`, `tools/test_palette.py`):**
  - `[C]` Accounted for every byte of all `18` `pal.dat` (`768 B` each), all `16` `pal.pl2` (`7 090 541 B` total), and all `72` monster colour `.dat` files (`70` `monsters/*/cof/palshift.dat` × `2 048 B` = `8 × 256`, `65` distinct sha256, `306` identity / `254` non-identity maps; `1` `randtransforms.dat` `7 680 B` = `30 × 256`, all non-identity; `1` `greenblood.dat` `256 B`, `26` changed indices; index `0→0` and `255→255` in every map).
  - **Surprises:** (a) the previously unexplained 259-byte difference in `loading/pal.pl2` (`442 916 B` vs `443 175 B` in the other 15 files) is exact: `0x6B600` fixed prefix + `N × (3 + 256)` text-colour triples & shifts, with `N = 12` in `loading` and `N = 13` in the other 15 (appending `00 c8 00`); (b) `0x5A700..0x5B500` (`14 × 256 = 3 584 B`) is all-zero in 16/16 `.pl2` files, `0x33500` (additive) and `0x43500` (multiplicative) are 100% symmetric in 16/16, while `0x5B500` is asymmetric; (c) only monster token `sk` has non-identity `palshift.dat` maps in slots 0 and 1.
- **Client skill/missile function index & visual table columns (`tools/clt_skills_survey.py`, `docs/tables/{Skills,Missiles,Overlay,Composit,compcode,MonStats2}.md`):**
  - `[C]` `Skills.txt` (`357` rows): `cltstfunc` `51` distinct (`106` rows), `cltdofunc` `74` distinct (`131` rows), `cltprgfunc1..3` `12` distinct (`21` refs; union with `cltdofunc` = `86`), `ItemCltEffect` `2` distinct (`10`, `96`, `3` rows), `cltcalc1..3` `18/6/4`.
  - `[C]` `Missiles.txt` (`684` rows): `pCltDoFunc` `65` distinct (`682` rows), `pCltHitFunc` `46` distinct (`115` rows; row 568 `royalstrikechainlightning` has commented `'*16'` → `0` in `.bin`), `CltSubMissile1..3` `102` and `CltHitSubMissile1..4` `112` (all `214` resolve, `0` unresolved), `CltCalc1` `3`, `CHitCalc1` `1`.
  - `[C]` `Overlay.txt` (`293` rows, `1` `Expansion` marker skipped), `Composit.txt` (`16` rows), `compcode.txt` (`115` rows), `MonStats2.txt` (`609` rows, `1` `Expansion` marker skipped; all `1 831` `HDv..S8v` variant cells resolve against `compcode.txt`).
- **Gate & tests:** registered `palette` and `clt_skills` in `tools/gate.py` with baselines in `tools/gate/baselines/{palette,clt_skills}.txt`; `tools/test_palette.py` (5/5 OK), `tools/gate.py` and `tools/gate.py --full=palette,clt_skills` green (`0` errors).

### 2026-12-20 — Phase 2a & 2b: COF compositing, palette transforms and Overlay lifecycle (lane/r78p2a, reverser)

- **Batch P2a — COF compositing & palette transforms (`docs/findings/client/0002-cof-compositing-and-palettes.md`, `re/types/client_gfx.h`, `tools/cof_palette_emu.py`):**
  - `[I]` Traced dual 512-bucket COF hash caches (`g_CharCofCache` `0x007A8100` for players, never bundle-populated; `g_ClientCofCache` `0x007A78F0` for monsters/objects, loaded from `cmncof_a1..a4.d2` and `cmncof_a6.d2` for Act V with `650` records / `64` expansion-monster COFs) and loose `.cof` MPQ fallback (`sub_0046DCC0_CofCacheLoadLoose`).
  - `[C]` ADR-0015 p-code emulation (`run:2026-12-20-cof-palette-emu`, `1 417` cases, `0` mismatches, `0` untraced reads/writes, `8/8` fatal-assert guards, `7/7` negative mutation controls) corroborated: `sub_00600E20_DirRemap` (`448/448` valid + `4` asserts, exact `((dir + 32 // D) * D // 64) % D`), `sub_00600CB0_DirSnap` (`50/50` + `2` asserts), `sub_004DB110_CofOrderPtr` (`25/25` direction-major `0x1C + 9·L + F + (dir·F + frame)·L`), `ITEMGFX_GetShiftMap`/`ITEMGFX_PackShiftCode`/`ITEMGFX_ShiftMapFromCode` (`739/739`, confirming types `3` `gold` and `4` `brown` return `NULL` and type `8` wraps mod 256 to `0 → 8`), `sub_00477530_MonPalShiftGet` (`82/82` + `2` asserts, confirming slots `0/1` are restricted to `necroskeleton`/`necromage` `363`/`364`, slots `2..7` switch to greenblood-overlaid `+0x804` when `Data\Local\Color.txt == '1'` and `MonStats2.localBlood == 2`, and slots `8..37` index `randtransforms.dat`), and `sub_00477620_MonRandTransformPick` (`65/65`, all `30/30` residues `9..38`, re-seeding client `unit+0x20` with `(nameSeed & 0xFFFF) + classId`).
  - `[I]` Mapped all `.pl2` sub-tables (`sub_004FB1E0_Pl2Load`, `sub_004FB010_Pl2BuildTableSet`) and draw modes `0..7` in DirectDraw (`0x00511D70`) and GDI (`0x006C8250`), resolved COF layer bytes `b1..b4` (`shadow`, `selectable`, `transparent`, `trans_type`) and header `box0..box3`, and read `sub_00608540_RleBlit` (literal pixel `0` is remapped; shift runs before light/blend, but is dropped when both `light` and `blend` are non-null).
  - **Surprises / quirks:** `sub_00466360_ClientMonCreate` (`0x004666A3`) clamps `idx >= 30` (`0x1E`) to `2` (`palshift.dat` slot 2) instead of `38`, silently discarding `randtransforms.dat` slots `22..29` for `9/30` of random boss rolls and all `12/66` stock SuperUniques with `Utrans >= 30`.
- **Batch P2b — `Overlay` lifecycle (`docs/findings/client/0003-overlays.md`):**
  - `[I]` Documented the `0xA8`-byte `OverlayNode` attached to `UnitGfxData.overlayList (+0x2C)`, all `10` lifecycle modes (`0..9`) ticked by `sub_00470C30_OverlayTick` (with `GetTickCount()` same-ms guard), mode-8 state-overlay rotation (`50` ticks), `PreDraw` ordering, `Height1..4` (`+0x4B` for `OverlayHeight == 0`), `LightNode` (`InitRadius`/`Radius` clamped `1..18` × 8), client-only RNG seed separation (`unit+0x20` for `1ofN`, `localPlr+0x20` for mode-6/start/rate jitter), and triggers from S2C `0xA7`–`0xAA`, `States.overlay1..4`/`castoverlay`/`removerlay`/`pgsvoverlay`, `Missiles.ProgOverlay`, skills, objects, and ground items.
  - **Surprises / quirks:** (a) `Overlay.Frames (+0x44)` is unused at runtime (frame count comes from the cel header via `sub_004DBE20_OverlayCelFrames`); (b) `sub_0046E300_UnitOverlayDraw` (`0x0046E514`–`0x0046E523`) calls `sub_00477680_GetGreenBloodMap` for `Overlay.LocalBlood == 1` but immediately overwrites `EAX` and pushes `NULL`, so overlays never receive `greenblood.dat`.
- **Symbols & gate:** added `113` new `I` symbols (`98` functions, `15` data globals) to `re/symbols.csv`; `docs/findings/client/experiments.md` records `run:2026-12-20-cof-palette-emu` (manifest `workspace/logs/r78p2a/manifest.sha256`, `11/11 OK`).

### 2026-12-20 — Phase 2c: `Clt*` skill & missile function catalogue and local missile ID isolation (lane/r78p2c, reverser)

- **Dispatch tables, local missile ID isolation, and `cltstfunc` (`docs/findings/client/0004-clt-skills-dispatch-and-start.md`, `tools/clt_effects_emu.py`):**
  - `[I]` Located all five client dispatch tables and bounds: `g_CltSkillStFuncs` (`0x00727A90`, bound `70`, `53` non-null), `g_CltSkillDoFuncs` (`0x00727BA8`, bound `130`, `96` non-null), `g_CltStateEventFuncs` (`0x00727DB4`, bound `2`, `1` non-null), `g_CltMissileDoFuncs` (`0x0072A398`, bound `91`, `68` non-null), and `g_CltMissileHitFuncs` (`0x0072A508`, bound `81`, `47` non-null); all `264` main-table slots point to distinct functions (`0` shared pointers).
  - `[C]` **Resolved Open Question #2 (client-only missile ID & hash isolation, `run:2026-12-20-clt-effects-emu`):** `sub_00466730_ClientUnitCreateLocal` increments `g_ClientLocalUnitIdSeq` (`0x00711F30`, wrapping `0xFFFFFFFF → 0`), and `sub_00463A50_ClientUnitHashInsert` partitions units by `flags (+0xC4)` bit 21 (`0x200000`) between `g_ClientLocalUnitHash` (`0x007A5270`) and `g_ClientServerUnitHash` (`0x007A5E70`) (each `6 × 128 × 4 = 0xC00` B, `+0xE4` descending-GUID chains), with `sub_004D2D70_CltMissileHit` splitting removal (`0x00465F00` vs `0x00465EE0`) on the same bit.
  - `[C]` ADR-0015 p-code emulation (`run:2026-12-20-clt-effects-emu`, `104/104` cases, `0` mismatches, `0` untraced reads/writes, `9/9` single-branch negative controls) confirmed `0x00466730`, `0x00463A50`, `sub_004C6680_CltSkillDo` (`ItemCltEffect > 1` override), `sub_004D2C70_CltMissileDo`, `sub_004D2D70_CltMissileHit` (including `desertfireball` `NULL` slot `11` and row `568` `*16` `-584` rejection), `sub_004CD1C0_ClientMissileFlicker`, `sub_004F23E0_CltSkillSt07Cloak`, `sub_004CFC80_CltMissHit19Blizzard`, and `sub_004CF640_CltMissHit14FreezingArrow`.
  - `[I]` Binary-wide `RngCallGraph` (`workspace/logs/r78p2c/rng_callgraph.txt`, `2 233` reachable functions, `97` RNG-stepping) reaches `0` functions in D2Game (`0x0052E000..0x005FE000`); all client draws step client unit/room/local-player or ephemeral stack seeds only.
- **Complete `Clt*` catalogues (`docs/findings/client/{0004,0005,0006}-*.md`):**
  - `[I]` Catalogued 100% of stock-referenced IDs: `51` `cltstfunc` (`50` in-bounds + `id=82` OOB + `3` unused), `87` skill `g_CltSkillDoFuncs` (`74` `cltdofunc`, `12` `cltprgfunc1..3`, `2` `ItemCltEffect` `{10, 96}`) + `6` `States.cltactivefunc` (`85..90`) + `1` `States.clteventfunc` (`0x004E3D70`) + `3` unused (`65, 80, 82`), `65` `pCltDoFunc` (+ `3` unused `12, 14, 67`), and `46` `pCltHitFunc` (`45` non-null + `id=11` `NULL` + `2` unused `4, 64`).
  - **Surprises / quirks:** (a) `Baal Corpse Explode` (`id=285`) sets `cltstfunc = 82 >= 70` (OOB, skipped), while `g_CltSkillDoFuncs[82]` (`0x004F1430`) is its orphaned do-function hardcoding skill `285`; (b) `desertfireball` has `pCltHitFunc = 11` (`NULL` in `g_CltMissileHitFuncs[11]`, safely skipped); (c) `CltMissileDo` (`0x004D2D5D`) jumps via `jmp eax` with no null check (`slots 69..90` are `NULL`); (d) `CltSkillPrgFinisher` (`0x004C6C1B`) omits `< 130` inside its `prgstack` loop; (e) `Missiles.CHitCalc1 (+0x8C)` has `0` client readers — `CltMissHit12` (`immolationarrow`) evaluates `SHitCalc1 (+0x88)` instead; (f) `CltMissHit01` checks `CltHitSubMissile1 >= 0` then hardcodes `0x109` (`fireexplosion2`); (g) `0x004C70D0` toggles `0x4000` (no-light) on every alternate spoke of `0xB0` (`diabfire`).
- **Symbols & gate:** added `313` new `I` symbols (`298` functions, `15` data globals) to `re/symbols.csv`; `docs/findings/client/experiments.md` records `run:2026-12-20-clt-effects-emu` (manifest `workspace/logs/r78p2c/manifest.sha256`, `17/17 OK`).
