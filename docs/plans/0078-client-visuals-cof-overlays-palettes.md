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
