# Client missile `pCltDoFunc` and `pCltHitFunc` catalogue

> **Subsystem:** `client/effects`  **Plan:** [0078](../../plans/done/0078-client-visuals-cof-overlays-palettes.md) Phases 2c & 3  **Status:** complete  **Binary:** `Game.exe` 1.14d (`631066c1…adaaf`, image base `0x00400000`)

Companion documents:
- [0004-clt-skills-dispatch-and-start.md](0004-clt-skills-dispatch-and-start.md) — dispatchers, local unit ID & hash isolation (`run:2026-12-20-clt-effects-emu`), RNG isolation proof, and `cltstfunc` catalogue.
- [0005-clt-skill-do-and-prg.md](0005-clt-skill-do-and-prg.md) — `cltdofunc`, `cltprgfunc`, `ItemCltEffect`, and `States.cltactivefunc`/`clteventfunc` catalogue.

## Answer (summary)

- `[I]` **`data:g_CltMissileDoFuncs@0x0072A398`** (`data:g_CltMissileDoFuncsCount@0x0072A34C = 91`) holds **`68` non-null entries** (slots `1..68`, all distinct functions; slots `0` and `69..90` are `NULL`), covering all `65` stock `Missiles.pCltDoFunc` IDs ([clt_skills.txt](../../../tools/gate/baselines/clt_skills.txt): `ms_cltdo=65`, `ms_cltdo_rows=682`) plus `3` unused non-null slots (`12`, `14`, `67`). `[C]` `fn:sub_004D2C70_CltMissileDo@0x004D2C70` gates `0 < (s16)pCltDoFunc < 91` and dispatches via `jmp eax` **with no `NULL` check** (`8/8` emulated, `run:2026-12-20-clt-effects-emu`; `838/838` live dispatches across `6` `pCltDoFunc` handlers, all `flags & 0x200000 != 0` and `pGame == 0`, `run:2026-12-20-client-visuals`).
- `[I]` **`data:g_CltMissileHitFuncs@0x0072A508`** (`data:g_CltMissileHitFuncsCount@0x0072A504 = 81`) holds **`47` non-null entries** (all distinct functions), covering `45` non-null stock `Missiles.pCltHitFunc` IDs (`ms_clthit=46`, `ms_clthit_rows=115`) plus `2` unused non-null slots (`4`, `64`). `[C]` `fn:sub_004D2D70_CltMissileHit@0x004D2D70` tests `0 < (s16)pCltHitFunc < 81` and checks `!= NULL`, cleanly skipping both stock **`id = 11` (`desertfireball`, `NULL` slot)** and stock row `568` (`royalstrikechainlightning`, `*16` compiled as `-584`) (`7/7` emulated, `run:2026-12-20-clt-effects-emu`; `87/87` live dispatches across `5` `pCltHitFunc` handlers, all `pGame == 0`, `run:2026-12-20-client-visuals`).
- `[I]` **Formula & sub-missile quirks (`0x004D3460`, `0x004CF500`, `0x004CF250`, `0x004D0060`, `0x004CCD20`):**
  1. `Missiles.CltCalc1 (+0x84)` is read exclusively by `fn:sub_004D3460_CltMissDo03PoisonTrail@0x004D3460` (`poisonjav`, `trap poison ball right/left`).
  2. **`Missiles.CHitCalc1 (+0x8C)` has zero client readers:** `fn:sub_004CF500_CltMissHit12Immolation@0x004CF500` (`immolationarrow`, the sole stock row setting `CHitCalc1 = 100`) instead evaluates **`SHitCalc1 (+0x88)`** (`0x004CF5A0`)!
  3. `[C]` `fn:sub_004CF250_CltMissHit01Explode@0x004CF250` (`explodingarrow`, `fireball`, `vampirefireball`) gates on `CltHitSubMissile1 (+0x2C) >= 0`, then pushes hardcoded missile ID `0x109` (`265` `fireexplosion2`) (`2/2` live Fire Ball hits, `pGame == 0`, `run:2026-12-20-client-visuals`; static reading shows the table value is ignored).
  4. `fn:sub_004D0060_CltMissHit26FistHeavens@0x004D0060` (`fistoftheheavensdelay`) gates on server column `HitSubMissile1 (+0x24) >= 0` before spawning `CltHitSubMissile1 (+0x2C)`, and `fn:sub_004CCD20_CltMissHit46CatapultCharged@0x004CCD20` (`catapultchargedball`) spawns `HitSubMissile1 (+0x24)` directly.
- `[C]` **Emulated and live-verified representative hit handlers (`run:2026-12-20-clt-effects-emu` + `run:2026-12-20-client-visuals`):**
  - `fn:sub_004CFC80_CltMissHit19Blizzard@0x004CFC80` (`17/17` emulated; `61/61` live Blizzard shard hits, `blizz_excl_upper` fails `37`): when `CltHitSubMissile2 > CltHitSubMissile1 >= 0`, draws `CltHitSubMissile1 + RNG_RangeB(&missile->seed, CltHitSubMissile2 - CltHitSubMissile1 + 1)` (inclusive upper bound) on client `missile+0x20` only (`pGame == 0`).
  - `fn:sub_004CF640_CltMissHit14FreezingArrow@0x004CF640` (`13/13` emulated; `4/4` live Glacial Spike hits, `freez_1_step` fails `4`): advances client `missile+0x20` (`pGame == 0`) by **two** inline LCG steps (`pattern = seed1 % 3` into `data:g_FreezingShardPatterns@0x006DB008`, `rot = seed2 & 7` into `data:g_FreezingShardDx@0x006DAFC8` / `data:g_FreezingShardDy@0x006DAFE8`) to pick one of 3 shard geometries (`4`, `4`, or `3` shards of `CltHitSubMissile2`).
- `[I]` **RNG isolation (`data:g_CltMissileDoFuncs@0x0072A398`, `data:g_CltMissileHitFuncs@0x0072A508`):** Every RNG draw in `g_CltMissileDoFuncs` and `g_CltMissileHitFuncs` steps exclusively client `missile+0x20` (or an ephemeral stack seed initialized via `RNG_SeedInit` from `missile->initSeed` / `target->x`, e.g., `mdo[48, 50, 56, 58]` and `mhit[37, 62]`) — never any server seed (`workspace/logs/r78p2c/rng_callgraph.txt`).

## Leads used

- [tools/clt_skills_survey.py](../../../tools/clt_skills_survey.py) and [clt_skills.txt](../../../tools/gate/baselines/clt_skills.txt).
- [docs/tables/Missiles.md](../../tables/Missiles.md) for verified `.bin` offsets (`+0x1E..+0x22 = CltSubMissile1..3`, `+0x24..+0x2A = HitSubMissile1..4`, `+0x2C..+0x32 = CltHitSubMissile1..4`, `+0x58..+0x68 = CltParam1..5`, `+0x6C..+0x74 = cHitPar1..3`, `+0x84 = CltCalc1`, `+0x88 = SHitCalc1`, `+0x8C = CHitCalc1`).
- [0004-clt-skills-dispatch-and-start.md](0004-clt-skills-dispatch-and-start.md) for dispatchers and RNG isolation proof.
- No external decompiled code used.

## Functions

All `68` non-null functions of `data:g_CltMissileDoFuncs@0x0072A398` (all `[I]` in `re/symbols.csv`, with `6` live-dispatched in `run:2026-12-20-client-visuals`) and all `47` non-null functions of `data:g_CltMissileHitFuncs@0x0072A508` (`44` `[I]`, plus `fn:sub_004CF250_CltMissHit01Explode@0x004CF250`, `fn:sub_004CF640_CltMissHit14FreezingArrow@0x004CF640`, and `fn:sub_004CFC80_CltMissHit19Blizzard@0x004CFC80` promoted `[C]` in `re/symbols.csv` by `run:2026-12-20-client-visuals`) are indexed below (`115` functions total).

## Walkthrough

### 1. `g_CltMissileDoFuncs` families (`68` non-null entries)

- `[I]` **Core motion, trails, clouds, and homing (`mdo[1..8, 11, 15..20, 43..47, 49, 52, 53, 57, 58, 68]`, `0x004D3070..0x004D63E0`):**
  - `mdo[1]` (`0x004D30C0`, `511` stock rows): standard linear/parabolic client missile stepper — advances animation (`AnimLen`, `LoopAnim`, `SubLoop`/`SubStart`/`SubStop`), skips `InitSteps`, tests client collision when `ClientCol != 0`, and triggers `sub_004D2D70_CltMissileHit` on collision or lifetime expiry. Nearly every specialized `CltMissDo*` delegates motion back to `mdo[1]`.
  - `mdo[2]` (`blood1..2`, `bigblood1..4`): falls under gravity and spawns decal on floor (`0x004D2D70`).
  - `mdo[3]` (`poisonjav`, `plaguejavelin`, `trap poison ball right/left`): calls `mdo[1]` + `0x004CE050` to trail `CltSubMissile1` using **`CltCalc1 (+0x84)`**.
  - `mdo[4]` (`poisonjavcloud` + 13 clouds) & `mdo[45]` (`distraction fog`): call `mdo[1]` + `0x004CE140` (`CltSubMissile1`, `CltParam2`, `CltParam3` puff spacing).
  - `mdo[5]` (`blaze`, `firewall`, `firesmall` + 16 fire rows): calls `mdo[1]` and loops animation frames `[SubStart, SubStop]` using `RNG_RangeB(&missile->seed, ...)`.
  - `mdo[6]` (`firewallmaker`, `vampirefirewallmaker`, `firestormmaker`, `impfireballmaker`) & `mdo[16]` (`diabwallmaker`): step along path spawning `CltSubMissile1..3` flame/wall segments via `RNG_Range(&missile->seed, ...)`; `mdo[47]` (`moltenboulder`) delegates to `mdo[6]` while playing `ProgSound`.
  - `mdo[7]` (`guidedarrow`, `bonespirit`, `monbonespirit`) & `mdo[53]` (`tigerfury`, delegates to `mdo[7]`): steer client path toward target GUID every `CltParam1` frames.
  - `mdo[8]` (`chainlightning`, `lightningbolt` + 14 bolts) & `mdo[46]` (`lightingtrailingjavalin`, `advlighttrailingjav`) & `mdo[18]` (`bonespear`, `viper_bonespear`) & `mdo[68]` (`sucfireball`): step `mdo[1]` and leave periodic `CltSubMissile1` trail nodes (`0x004CC870` adds vertical Z-jitter via `RNG_Range` on `CltParam2` for lightning segments).
  - `mdo[11]` (`corpseexplosion` + 15 static explosions): advances animation and hides/expires without moving.
  - `mdo[15]` (`fingermagespider`), `mdo[17]` (`cursecenter`, `mindblast center`), `mdo[19]` (`frozenorb`, spawns `CltSubMissile1` bolts at `CltParam1`/`CltParam2` cadence), `mdo[20]` (`frozenorbnova`), `mdo[43]` (`blade creeper` + 5 persistent ground-marker missiles), `mdo[44]` (`distraction`), `mdo[49]` (`vines`, `plague vines`), `mdo[52]` (`wake of destruction maker`, `baal cold maker`), `mdo[57]` (`blade shield attachment`, orbits owner), `mdo[58]` (`royalstrikechaosice`, stack-seeded inline LCG shard scatter).
- `[I]` **Weather, falling-sky, and area-controller emitters (`mdo[9, 10, 13, 48, 50, 51, 56, 60, 63]`, `0x004D39C0..0x004D8400`):**
  - `mdo[9]` (`meteorcenter`, `vampiremeteorcenter`, `royalstrikemeteorcenter`): delays `CltParam1..3`, plays `ProgSound`, drops `CltSubMissile1` (`meteor`) and `CltSubMissile2` target reticle.
  - `mdo[10]` (`monblizcenter`) & `mdo[13]` (`blizzardcenter`): call `0x004CE320`/`0x004CE420` stepping `RNG_RangeB(&missile->seed, ...)` to drop `CltSubMissile1..2` sky shards (`CltParam2`/`CltParam3` cadence & radius).
  - `mdo[48]` (`erruption center`), `mdo[50]` (`volcano`), and `mdo[56]` (`baal taunt control`): initialize an ephemeral seed (`RNG_SeedInit`) and step `RNG_RangeB`/`RNG_Range`/inline LCG to scatter `CltSubMissile1..2` (testing walkability via `COLL_CellTestAt` in `mdo[48]`).
  - `mdo[51]` (`recycler delay`, `vine recycler delay`): plays `ProgSound` and draws `RNG_Range(&missile->seed, ...)` to emit `CltSubMissile1..2` wisps toward caster.
  - `mdo[60]` (`hurricaneswoosh` + 5 Hurricane debris rows) & `mdo[63]` (`nehlithakswoosh` + 4 Nihlathak debris rows): orbit caster along circular client path.
- `[I]` **Quest, Act-boss death, and scripted cinematic controllers (`mdo[21..42, 54, 55, 59, 61, 62, 64..66]`, `0x004D2610..0x004D8260`):**
  - Act I: `mdo[21]` (`brdeathcontrol`, Blood Raven), `mdo[22]` (`brdeathlightningbolt`), `mdo[23]` (`denofevillight`), `mdo[24]` (`cairnstones`), `mdo[25]` (`towermist`, `orbmist`), `mdo[29]` (`andycontrol0`, Andariel death + screen shake `0x00476A80`), `mdo[30]` (`towerchestspawner`).
  - Act II: `mdo[31]` (`horadricstaff`, spawns hardcoded `0x153` `horadriclightning` / `0x154` `horadriclight` + screen shake), `mdo[32]` (`radamentdeath`, spawns `0x15C` `radamenthandofgod`), `mdo[33]` (`taintedsuncontrol`, spawns `0x15F` `taintedsunflash` / `0x160` `taintedsunball`), `mdo[34]` (`taintedsunball`), `mdo[35]` (`queendeathcenter`, spawns `0x162` `queendeathglob`), `mdo[36]` (`durieldeathcontrol`, spawns `0x16C` `durieldeathrock` + screen shake).
  - Act III–IV: `mdo[26]` (`mephistodeathcontrol`), `mdo[27]` (`mephistofirewallmaker`, `andyfirewallmaker`), `mdo[28]` (`mephistodonotdraw`), `mdo[37]` (`diablo appears`, screen shake + roar sound), `mdo[38..41]` (`hfcontrol`, `hffragment1..3`, `hfspirit1`, Hellforge smash), `mdo[42]` (`izual control`, spawns `0x17C` `izual mist loop` / `0x17E` `izual lightning`).
  - Act V: `mdo[54]` (`anya center`, spawns `0x255` `anyasteam1` + screen shake), `mdo[55]` (`ancient death center`, spawns `0x21E` `ancient death cloud`), `mdo[59]` (`world stone chip 1..4`), `mdo[61]` (`overseercontrol`, Shenk death), `mdo[62]` (`nehlithakcontrol`), `mdo[64]` (`baalfx control`, spawns `0x272` `baalfx spirit 1..5`), `mdo[65]` (`baalfx spirit 1..5`), `mdo[66]` (`worldstone shake`, screen shake + debris).
- `[I]` **Unused `g_CltMissileDoFuncs` slots (`mdo[12, 14, 67]`):** `mdo[12]` (`0x004D3D30`, screen shake on `CltParam1`/`CltParam2`), `mdo[14]` (`0x004D4040`, trail spawner `CltParam3`/`CltParam5`), `mdo[67]` (`0x004D3E00`, 3-submissile emitter `CltParam1..3`).

### 2. `g_CltMissileHitFuncs` families (`47` non-null entries + `id = 11` `NULL`)

- `[I]` **Explosion bursts, clouds, rings, and overlays (`mhit[1..3, 9, 10, 12, 18, 24, 28..32, 40, 44, 50..57, 60, 63]`, `0x004CC9A0..0x004D2C10`):**
  - `mhit[1]` (`explodingarrow`, `fireball`, `vampirefireball`): checks `CltHitSubMissile1 >= 0`, then hardcodes `0x109` (`265` `fireexplosion2`) radial burst (`cHitPar2`, `0x004CEF50`).
  - `mhit[2]` (`plaguejavelin` + 5 gas/potion rows) & `mhit[63]` (`baal taunt poison control`): spawn expanding ring of `CltHitSubMissile1` via `0x004CEFE0` (`cHitPar1..3`).
  - `mhit[3]` (`oilpotion`, `explosivepotion`, `fulminatingpotion`, `firepotion`): spawns `CltHitSubMissile1..3` debris using `sub_004CC790_RandRangeIncl` on `missile+0x20`.
  - `mhit[9]` (`holybolt`, `fistoftheheavensbolt`): distinguishes undead/ally target (`0x00464EC0`/`0x00464F70`), spawns `ProgOverlay` or `CltHitSubMissile1`.
  - `mhit[10]` (`chargedbolt`, `nova`, `lightninghit` + 20 rows): spawns `ProgOverlay (+0x36)` on struck unit (`0x00470390`).
  - `mhit[12]` (`immolationarrow`): reads `CltHitSubMissile1..3`, radius `cHitPar1` (fallback `Skills.calc1`), **duration from `SHitCalc1 (+0x88)` (NOT `CHitCalc1 +0x8C`!)**, and spawns fire patch disc (`0x004CDDB0`).
  - `mhit[18]` (`meteorcenter`, `vampiremeteorcenter`, `royalstrikemeteorcenter`): spawns `CltHitSubMissile1..4` impact flame ring + fires (`cHitPar1..3`) and flashes light (`0x004742D0`).
  - `mhit[24]` (`bonespear`, `viper_bonespear`), `mhit[28]` (`pantherpotgreen`), `mhit[29]` (`grimward*` 6 rows), `mhit[30]` (`frozenorb` nova burst), `mhit[31]` (`icebreaksmall/medium/large`, `catapult cold explosion`), `mhit[32]` (`firehead`, `ProgOverlay` + `CltHitSubMissile1..2`), `mhit[40]` (`healingbolt`), `mhit[44]` (`bomb in air`, `shock field in air`, `catapult spike in air` + 3), `mhit[50]` (`catapult meteor ball`), `mhit[51]` (`lightingtrailingjavalin`, `advlighttrailingjav`), `mhit[52]` (`moltenboulder` fracture `CltHitSubMissile1..3`), `mhit[53]` (`moltenboulderemerge`), `mhit[54]` (`vines trail`, `plague vines trail`), `mhit[55]` (`volcano debris 2`, `armageddonrock`, `diablogeddonrock`), `mhit[56]` (`recycler vine`), `mhit[57]` (`baal spawn monsters`), `mhit[60]` (`nihlithak1`).
- `[C]` **Ice shatter & shard scatter (`mhit[14, 19]`, emulated `run:2026-12-20-clt-effects-emu`):**
  - `fn:sub_004CF640_CltMissHit14FreezingArrow@0x004CF640` (`freezingarrow`, `glacialspike`, `monglacialspike`): spawns `CltHitSubMissile1` at impact if `>= 0`; then if `CltHitSubMissile2 >= 0`, advances `missile+0x20` twice (`pat = seed1 % 3`, `rot = seed2 & 7`), selecting from `data:g_FreezingShardPatterns@0x006DB008` (`[4: {0,1,4,5}]`, `[4: {0,2,4,6}]`, `[3: {0,3,5}]`) rotated by `rot` and offset by `data:g_FreezingShardDx@0x006DAFC8` / `data:g_FreezingShardDy@0x006DAFE8`.
  - `fn:sub_004CFC80_CltMissHit19Blizzard@0x004CFC80` (`monbliz1..3`, `blizzard1..4` + 4 rows): if `CltHitSubMissile1 >= 0`, picks `CltHitSubMissile1 + RNG_RangeB(&missile->seed, CltHitSubMissile2 - CltHitSubMissile1 + 1)` when `CltHitSubMissile2 > CltHitSubMissile1`, else `CltHitSubMissile1`, and spawns via `0x004CDBA0`.
- `[I]` **Chaining, homing-hit, and boss/quest hit triggers (`mhit[13, 16, 25, 26, 33, 34, 36..39, 41..43, 46..48, 61, 62]`, `0x004CCBE0..0x004D2AF0`):**
  - `mhit[13]` (`guidedarrow`, `bonespirit`, `monbonespirit`): clears homing target (`0x004CCB50`), spawns `CltHitSubMissile1`.
  - `mhit[16]` (`chainlightning`, `lightningstrike`, `chainlightning2`): applies `ProgOverlay` and chains next visual bolt (`cHitPar1`).
  - `mhit[25]` (`lightningfury`) & `mhit[26]` (`fistoftheheavensdelay`, checks server `HitSubMissile1 (+0x24) >= 0`): scan nearby units and spawn `CltHitSubMissile1` bolts (`cHitPar1`/`cHitPar2`).
  - `mhit[33]` (`mephistoflyingrocksbig`), `mhit[34]` (`mephistodonotdraw`), `mhit[36]` (`hellmeteordown`), `mhit[37]` (`radamenthandofgod`, stack-seeded inline LCG spawning `0x15D` `radamentholybolt`), `mhit[38]` (`taintedsunflash`), `mhit[39]` (`queendeathglob`), `mhit[41]` (`durieldeathrock`), `mhit[42]` (`hffragment1`), `mhit[43]` (`hffragment2`), `mhit[46]` (`catapultchargedball`, spawns server `HitSubMissile1`), `mhit[47]` (`catapult spike ball`), `mhit[48]` (`catapult cold ball`, inline LCG shards), `mhit[61]` (`worldstone shake`, calls `fn:sub_00476AF0_ClientScreenShakeStop@0x00476AF0`), `mhit[62]` (`baal taunt lightning control`, stack-seeded `RNG_Range`).
- `[I]` **Unused & `NULL` slots (`mhit[4, 11, 64]`):** `mhit[4]` (`0x004D05E0`) and `mhit[64]` (`0x004CF150`) are unreferenced `CltHitSubMissile1` radial spawners; **`mhit[11]` is `NULL` (`0x00000000`)** even though stock missile `283` (`desertfireball`) sets `pCltHitFunc = 11` (`[C]` safely skipped, `run:2026-12-20-clt-effects-emu`).

### 3. Complete `g_CltMissileDoFuncs` index (`68` non-null entries)

| ID | Address | Symbol | Stock missiles (`Missiles.txt`) | Key cols / RNG seed |
|---:|---|---|---|---|
| 1 | `0x004D30C0` | `sub_004D30C0_CltMissDo01Linear` | `arrow`, `javelin`, `bighead1` (+508) | `InitSteps`, `LoopAnim`, `SubLoop`, `ClientCol`; no RNG |
| 2 | `0x004D33E0` | `sub_004D33E0_CltMissDo02Blood` | `blood1`, `blood2`, `bigblood1` (+3) | gravity drop; no RNG |
| 3 | `0x004D3460` | `sub_004D3460_CltMissDo03PoisonTrail` | `poisonjav`, `plaguejavelin`, `trap poison ball` (+2) | `CltSubMissile1`, `CltCalc1 (+0x84)`; no direct RNG |
| 4 | `0x004D34E0` | `sub_004D34E0_CltMissDo04Cloud` | `poisonjavcloud`, `corpsepoisoncloud` (+12) | `CltSubMissile1`, `CltParam2/3`; no direct RNG |
| 5 | `0x004D3540` | `sub_004D3540_CltMissDo05FireLoop` | `blaze`, `firewall`, `firesmall` (+16) | `SubStart/Stop`; `RNG_RangeB(&missile->seed)` |
| 6 | `0x004D3630` | `sub_004D3630_CltMissDo06FireMaker` | `firewallmaker`, `vampirefirewallmaker`, `firestormmaker` (+1) | `CltSubMissile1..3`, `CltParam1`; `RNG_Range(&missile->seed)` |
| 7 | `0x004D37F0` | `sub_004D37F0_CltMissDo07Homing` | `guidedarrow`, `bonespirit`, `monbonespirit` | `CltParam1` re-aim cadence; no RNG |
| 8 | `0x004D38D0` | `sub_004D38D0_CltMissDo08LightTrail` | `chainlightning`, `lightningbolt` (+14) | `CltSubMissile1`, `CltParam1`; `0x004CC870` `RNG_Range` |
| 9 | `0x004D39C0` | `sub_004D39C0_CltMissDo09MeteorCenter` | `meteorcenter`, `vampiremeteorcenter`, `royalstrikemeteorcenter` | `CltSubMissile1/2`, `ProgSound`, `CltParam1..3`; no direct RNG |
| 10 | `0x004D3C40` | `sub_004D3C40_CltMissDo10MonBliz` | `monblizcenter` | `CltSubMissile1/2`, `CltParam2/3`; `RNG_RangeB(&missile->seed)` |
| 11 | `0x004D3D00` | `sub_004D3D00_CltMissDo11StaticExpl` | `corpseexplosion`, `poisoncorpseexplosion` (+14) | stationary animation; no RNG |
| 12 | `0x004D3D30` | `sub_004D3D30_CltMissDo12Unused` | *(unused)* | `CltParam1/2` screen shake; no RNG |
| 13 | `0x004D3F10` | `sub_004D3F10_CltMissDo13Blizzard` | `blizzardcenter` | `CltSubMissile1/2`; `RNG_RangeB(&missile->seed)` |
| 14 | `0x004D4040` | `sub_004D4040_CltMissDo14Unused` | *(unused)* | `CltParam3/5` trail; no direct RNG |
| 15 | `0x004D4180` | `sub_004D4180_CltMissDo15FingerSpider` | `fingermagespider` | `CltSubMissile1`, `CltParam1..3,5`; no direct RNG |
| 16 | `0x004D43A0` | `sub_004D43A0_CltMissDo16DiabWall` | `diabwallmaker` | `CltSubMissile1/2`; `RNG_Range(&missile->seed)` |
| 17 | `0x004D44B0` | `sub_004D44B0_CltMissDo17CurseCenter` | `cursecenter`, `mindblast center` | `CltSubMissile1`, `CltParam1`; no direct RNG |
| 18 | `0x004D4590` | `sub_004D4590_CltMissDo18BoneSpear` | `bonespear`, `viper_bonespear` | `CltSubMissile1`, `CltParam1`, `InitSteps`; no direct RNG |
| 19 | `0x004D46D0` | `sub_004D46D0_CltMissDo19FrozenOrb` | `frozenorb` | `CltSubMissile1`, `CltParam1/2` bolt emitter; no direct RNG |
| 20 | `0x004D47F0` | `sub_004D47F0_CltMissDo20OrbNova` | `frozenorbnova` | `CltParam1/2`; no direct RNG |
| 21 | `0x004D48B0` | `sub_004D48B0_CltMissDo21BrDeath` | `brdeathcontrol` | `CltSubMissile1/2`, `CltParam1`; `RNG_Range(&missile->seed)` |
| 22 | `0x004D49F0` | `sub_004D49F0_CltMissDo22BrBolt` | `brdeathlightningbolt` | `CltSubMissile1/2`, `CltParam1`; inline LCG on `missile+0x20` |
| 23 | `0x004D4B80` | `sub_004D4B80_CltMissDo23DenLight` | `denofevillight` | delegates to `mdo[1]`; no RNG |
| 24 | `0x004D4BB0` | `sub_004D4BB0_CltMissDo24CairnStones` | `cairnstones` | `CltSubMissile1/2`, `CltParam1/2`; `RNG_Range(&missile->seed)` |
| 25 | `0x004D4DC0` | `sub_004D4DC0_CltMissDo25TowerMist` | `towermist`, `orbmist` | `CltSubMissile1/2`, `CltParam1..3`; `RNG_RangeB(&missile->seed)` |
| 26 | `0x004D4F20` | `sub_004D4F20_CltMissDo26MephDeath` | `mephistodeathcontrol` | `CltSubMissile1/2`, `CltParam1..3`; `RNG_Range(&missile->seed)` |
| 27 | `0x004D5090` | `sub_004D5090_CltMissDo27BossWall` | `mephistofirewallmaker`, `andyfirewallmaker` | `CltSubMissile1/2`, `CltParam1`; inline LCG on `missile+0x20` |
| 28 | `0x004D5200` | `sub_004D5200_CltMissDo28MephNoDraw` | `mephistodonotdraw` | `CltSubMissile1`, `CltParam1`; no direct RNG |
| 29 | `0x004D5310` | `sub_004D5310_CltMissDo29AndyDeath` | `andycontrol0` | `CltSubMissile1..3`, `CltParam1/2`, screen shake; no direct RNG |
| 30 | `0x004D5470` | `sub_004D5470_CltMissDo30ChestSpawn` | `towerchestspawner` | `CltSubMissile1/2`, `CltParam1..3`; `RNG_RangeB(&missile->seed)` |
| 31 | `0x004D6820` | `sub_004D6820_CltMissDo31HoradricStaff` | `horadricstaff` | hardcoded `0x153/0x154`, shake; inline LCG on `missile+0x20` |
| 32 | `0x004D6C00` | `sub_004D6C00_CltMissDo32Radament` | `radamentdeath` | hardcoded `0x15C`; no direct RNG |
| 33 | `0x004D6D40` | `sub_004D6D40_CltMissDo33TaintedSun` | `taintedsuncontrol` | hardcoded `0x15F/0x160`; inline LCG on `missile+0x20` |
| 34 | `0x004D6FA0` | `sub_004D6FA0_CltMissDo34TaintedBall` | `taintedsunball` | Z-arc; `RNG_Range` + inline LCG on `missile+0x20` |
| 35 | `0x004D72C0` | `sub_004D72C0_CltMissDo35QueenDeath` | `queendeathcenter` | hardcoded `0x162`; inline LCG on `missile+0x20` |
| 36 | `0x004D7400` | `sub_004D7400_CltMissDo36DurielDeath` | `durieldeathcontrol` | hardcoded `0x16C`, shake; inline LCG on `missile+0x20` |
| 37 | `0x004D6540` | `sub_004D6540_CltMissDo37DiabloAppear` | `diablo appears` | screen shake (`0x00476A80`) + sound; no RNG |
| 38 | `0x004D6680` | `sub_004D6680_CltMissDo38Hellforge` | `hfcontrol` | shake + `0x004D19D0` fragments (`missile+0x20` inline LCG) |
| 39 | `0x004D6660` | `sub_004D6660_CltMissDo39HfFrag12` | `hffragment1`, `hffragment2` | delegates to `mdo[1]`; no RNG |
| 40 | `0x004D65E0` | `sub_004D65E0_CltMissDo40HfFrag3` | `hffragment3` | `0x004D16C0`; inline LCG on `missile+0x20` |
| 41 | `0x004D6590` | `sub_004D6590_CltMissDo41HfSpirit` | `hfspirit1` | upward Z-drift (`0x004DA250`); no RNG |
| 42 | `0x004D66E0` | `sub_004D66E0_CltMissDo42IzualDeath` | `izual control` | hardcoded `0x17C/0x17E`; `RNG_Range(&missile->seed)` |
| 43 | `0x004D3070` | `sub_004D3070_CltMissDo43GroundMark` | `blade creeper`, `catapult* on` (+4) | persistent owner-linked marker; no RNG |
| 44 | `0x004D55C0` | `sub_004D55C0_CltMissDo44Distraction` | `distraction` | `CltSubMissile1`; no direct RNG |
| 45 | `0x004D56B0` | `sub_004D56B0_CltMissDo45DistractFog` | `distraction fog` | `CltSubMissile1`, `CltParam2/3` (`0x004CE140`); no direct RNG |
| 46 | `0x004D5710` | `sub_004D5710_CltMissDo46LightJav` | `lightingtrailingjavalin`, `advlighttrailingjav` | `CltSubMissile1`, `CltParam1`; no direct RNG |
| 47 | `0x004D5950` | `sub_004D5950_CltMissDo47MoltenBould` | `moltenboulder` | `ProgSound` + delegates to `mdo[6]` |
| 48 | `0x004D59E0` | `sub_004D59E0_CltMissDo48Eruption` | `erruption center` | `CltSubMissile1/2`, `COLL_CellTestAt`; stack-seeded `RNG_RangeB` |
| 49 | `0x004D5BA0` | `sub_004D5BA0_CltMissDo49Vines` | `vines`, `plague vines` | `CltSubMissile1`, `CltParam1` (`0x004CED20`); no direct RNG |
| 50 | `0x004D5C10` | `sub_004D5C10_CltMissDo50Volcano` | `volcano` | `CltSubMissile1/2`, `CltParam1..3,5`; stack-seeded `RNG_Range` |
| 51 | `0x004D5DD0` | `sub_004D5DD0_CltMissDo51Recycler` | `recycler delay`, `vine recycler delay` | `CltSubMissile1/2`, `ProgSound`, `CltParam1..3`; `RNG_Range(&missile->seed)` |
| 52 | `0x004D5F80` | `sub_004D5F80_CltMissDo52WakeMaker` | `wake of destruction maker`, `baal cold maker` | `CltSubMissile1` row wave; no direct RNG |
| 53 | `0x004D6080` | `sub_004D6080_CltMissDo53TigerFury` | `tigerfury` | `CltSubMissile1` + delegates to `mdo[7]` |
| 54 | `0x004D8000` | `sub_004D8000_CltMissDo54AnyaCenter` | `anya center` | hardcoded `0x255`, shake; inline LCG on `missile+0x20` |
| 55 | `0x004D8260` | `sub_004D8260_CltMissDo55AncientDeath` | `ancient death center` | hardcoded `0x21E`; inline LCG on `missile+0x20` |
| 56 | `0x004D6130` | `sub_004D6130_CltMissDo56BaalTaunt` | `baal taunt control` | `CltSubMissile1`, `CltParam1/2`; stack-seeded inline LCG |
| 57 | `0x004D62B0` | `sub_004D62B0_CltMissDo57BladeShield` | `blade shield attachment` | `CltSubMissile1` owner orbit; no direct RNG |
| 58 | `0x004D63E0` | `sub_004D63E0_CltMissDo58ChaosIce` | `royalstrikechaosice` | stack-seeded inline LCG path scatter |
| 59 | `0x004D7FC0` | `sub_004D7FC0_CltMissDo59WsChip` | `world stone chip 1..4` | Z-gravity chip; no RNG |
| 60 | `0x004D8400` | `sub_004D8400_CltMissDo60HurricaneOrb` | `hurricaneswoosh`, `hurricanecart`, `hurricanerock` (+3) | circular orbit around owner; no RNG |
| 61 | `0x004D7690` | `sub_004D7690_CltMissDo61Overseer` | `overseercontrol` | `0x004D1FA0` Shenk bombardment; inline LCG on `missile+0x20` |
| 62 | `0x004D7710` | `sub_004D7710_CltMissDo62Nihlathak` | `nehlithakcontrol` | `0x004D2190`/`0x004D2400` death swirl; no direct RNG |
| 63 | `0x004D7880` | `sub_004D7880_CltMissDo63NihlOrbit` | `nehlithakswoosh`, `nehlithakdebris1..4` | circular orbit around Nihlathak; no RNG |
| 64 | `0x004D7930` | `sub_004D7930_CltMissDo64BaalFx` | `baalfx control` | hardcoded `0x272` spirits + `0x004D2520`/`0x004D2990`; inline LCG on `missile+0x20` |
| 65 | `0x004D7E00` | `sub_004D7E00_CltMissDo65BaalSpirit` | `baalfx spirit 1..5` | Z-arc; `RNG_Range` + inline LCG on `missile+0x20` |
| 66 | `0x004D2610` | `sub_004D2610_CltMissDo66WsShake` | `worldstone shake` | screen shake (`0x00476A80`) + chips; inline LCG on `missile+0x20` |
| 67 | `0x004D3E00` | `sub_004D3E00_CltMissDo67Unused` | *(unused)* | `CltSubMissile1..3`, `CltParam1..3`; no direct RNG |
| 68 | `0x004D5880` | `sub_004D5880_CltMissDo68SucFireball` | `sucfireball` | `CltSubMissile1`, `CltParam1`; no direct RNG |

### 4. Complete `g_CltMissileHitFuncs` index (`47` non-null entries + `id = 11` `NULL`)

| ID | Address | Symbol | Stock missiles (`Missiles.txt`) | Key cols / RNG seed |
|---:|---|---|---|---|
| 1 | `0x004CF250` | `sub_004CF250_CltMissHit01Explode` | `explodingarrow`, `fireball`, `vampirefireball` | gates `CltHitSubMissile1 >= 0`, hardcodes `0x109` (`fireexplosion2`), `cHitPar2` |
| 2 | `0x004CF2B0` | `sub_004CF2B0_CltMissHit02GasRing` | `plaguejavelin`, `rancidgasepotion`, `chokinggaspoition` (+3) | `CltHitSubMissile1`, `cHitPar1..3` (`0x004CEFE0`); no direct RNG |
| 3 | `0x004CF300` | `sub_004CF300_CltMissHit03FirePot` | `oilpotion`, `explosivepotion`, `fulminatingpotion` (+1) | `CltHitSubMissile1..3`; `sub_004CC790_RandRangeIncl(&missile->seed)` |
| 4 | `0x004D05E0` | `sub_004D05E0_CltMissHit04Unused` | *(unused)* | `CltHitSubMissile1`, `cHitPar1`; no direct RNG |
| 9 | `0x004CF3C0` | `sub_004CF3C0_CltMissHit09HolyBolt` | `holybolt`, `fistoftheheavensbolt` | `CltHitSubMissile1`, `ProgOverlay`, `cHitPar1/2`; no RNG |
| 10 | `0x004CC9A0` | `sub_004CC9A0_CltMissHit10ProgOvl` | `chargedbolt`, `nova`, `lightninghit` (+20) | `ProgOverlay` on target; no RNG |
| *(11)* | `0x00000000` | *(NULL slot — skipped by `0x004D2F22`)* | `desertfireball` (`id=283`) | `[C]` NULL-slot skip (`run:2026-12-20-clt-effects-emu`) |
| 12 | `0x004CF500` | `sub_004CF500_CltMissHit12Immolation` | `immolationarrow` | `CltHitSubMissile1..3`, `cHitPar1/2`, reads **`SHitCalc1 (+0x88)`** (not `CHitCalc1`) |
| 13 | `0x004CCBE0` | `sub_004CCBE0_CltMissHit13Homing` | `guidedarrow`, `bonespirit`, `monbonespirit` | `CltHitSubMissile1`, clears homing target; no RNG |
| 14 | `0x004CF640` | `sub_004CF640_CltMissHit14FreezingArrow` | `freezingarrow`, `glacialspike`, `monglacialspike` | `CltHitSubMissile1/2`; `[C]` 2-step inline LCG on `missile+0x20` (`run:2026-12-20-clt-effects-emu`) |
| 16 | `0x004CF800` | `sub_004CF800_CltMissHit16ChainLight` | `chainlightning`, `lightningstrike`, `chainlightning2` | `ProgOverlay`, `cHitPar1` bounce; no direct RNG |
| 18 | `0x004CF9B0` | `sub_004CF9B0_CltMissHit18Meteor` | `meteorcenter`, `vampiremeteorcenter`, `royalstrikemeteorcenter` | `CltHitSubMissile1..4`, `cHitPar1..3`, flash light; no direct RNG |
| 19 | `0x004CFC80` | `sub_004CFC80_CltMissHit19Blizzard` | `monbliz1..3`, `blizzard1..4` (+4) | `CltHitSubMissile1..2`; `[C]` inclusive `RNG_RangeB(&missile->seed)` (`run:2026-12-20-clt-effects-emu`) |
| 24 | `0x004CFD00` | `sub_004CFD00_CltMissHit24BoneSpear` | `bonespear`, `viper_bonespear` | `CltHitSubMissile1`; no direct RNG |
| 25 | `0x004CFE30` | `sub_004CFE30_CltMissHit25LightFury` | `lightningfury` | `CltHitSubMissile1`, `cHitPar1/2` nearby-unit bolts; no direct RNG |
| 26 | `0x004D0060` | `sub_004D0060_CltMissHit26FistHeavens` | `fistoftheheavensdelay` | gates `HitSubMissile1 (+0x24) >= 0`, spawns `CltHitSubMissile1`, `cHitPar1/2` |
| 28 | `0x004D02E0` | `sub_004D02E0_CltMissHit28PantherPot` | `pantherpotgreen` | `CltHitSubMissile1`, `cHitPar1` (`0x004D01D0`); no direct RNG |
| 29 | `0x004D0380` | `sub_004D0380_CltMissHit29GrimWard` | `grimwardsmall/medium/large*` (6) | `CltHitSubMissile1`, `cHitPar1`; no direct RNG |
| 30 | `0x004D04D0` | `sub_004D04D0_CltMissHit30FrozenOrb` | `frozenorb` | `CltHitSubMissile1`, `cHitPar1` radial nova; no direct RNG |
| 31 | `0x004D14A0` | `sub_004D14A0_CltMissHit31IceBreak` | `icebreaksmall/medium/large`, `catapult cold explosion` | `CltHitSubMissile1`; no direct RNG |
| 32 | `0x004D06F0` | `sub_004D06F0_CltMissHit32Firehead` | `firehead` | `CltHitSubMissile1/2`, `ProgOverlay`, `cHitPar2`; no direct RNG |
| 33 | `0x004D07E0` | `sub_004D07E0_CltMissHit33MephRock` | `mephistoflyingrocksbig` | `CltHitSubMissile1`, `cHitPar1`; `RNG_Range` + inline LCG on `missile+0x20` |
| 34 | `0x004CCCA0` | `sub_004CCCA0_CltMissHit34MephNoDraw` | `mephistodonotdraw` | owner cleanup; no RNG |
| 36 | `0x004D0920` | `sub_004D0920_CltMissHit36HellMeteor` | `hellmeteordown` | fire disc (`0x004CDDB0`); no direct RNG |
| 37 | `0x004D1BD0` | `sub_004D1BD0_CltMissHit37Radament` | `radamenthandofgod` | hardcoded `0x15D`; stack-seeded inline LCG |
| 38 | `0x004D1D70` | `sub_004D1D70_CltMissHit38TaintedSun` | `taintedsunflash` | local unit lookup (`0x004639B0`) + burst; no direct RNG |
| 39 | `0x004D1EC0` | `sub_004D1EC0_CltMissHit39QueenGlob` | `queendeathglob` | `CltHitSubMissile1`; inline LCG on `missile+0x20` |
| 40 | `0x004CD240` | `sub_004CD240_CltMissHit40HealBolt` | `healingbolt` | ally heal check (`0x00479150`); no RNG |
| 41 | `0x004D1F50` | `sub_004D1F50_CltMissHit41DurielRock` | `durieldeathrock` | impact debris (`0x004C7700`); no direct RNG |
| 42 | `0x004D1820` | `sub_004D1820_CltMissHit42HfFrag1` | `hffragment1` | hardcoded `0x177` (`hffragment2`); no direct RNG |
| 43 | `0x004D1890` | `sub_004D1890_CltMissHit43HfFrag2` | `hffragment2` | hardcoded `0x178` (`hffragment3`); inline LCG on `missile+0x20` |
| 44 | `0x004D09E0` | `sub_004D09E0_CltMissHit44AirLob` | `bomb in air`, `shock field in air`, `catapult spike in air` (+3) | `CltHitSubMissile1` on landing; no direct RNG |
| 46 | `0x004CCD20` | `sub_004CCD20_CltMissHit46CatapultCharged` | `catapultchargedball` | spawns **`HitSubMissile1 (+0x24)`**, `cHitPar1/2`; no direct RNG |
| 47 | `0x004D0A80` | `sub_004D0A80_CltMissHit47CatapultSpike` | `catapult spike ball` | `CltHitSubMissile1/2`, `cHitPar1/2`; no direct RNG |
| 48 | `0x004D2760` | `sub_004D2760_CltMissHit48CatapultCold` | `catapult cold ball` | `CltHitSubMissile1`; inline LCG on `missile+0x20` |
| 50 | `0x004D0DB0` | `sub_004D0DB0_CltMissHit50CatapultMeteor` | `catapult meteor ball` | `CltHitSubMissile1/2`, `cHitPar1/2` (`0x004D0B90`); no direct RNG |
| 51 | `0x004CCE40` | `sub_004CCE40_CltMissHit51LightJav` | `lightingtrailingjavalin`, `advlighttrailingjav` | `CltHitSubMissile1`, `cHitPar1/2` (`0x004C71F0`); no direct RNG |
| 52 | `0x004D0E00` | `sub_004D0E00_CltMissHit52MoltenBould` | `moltenboulder` | `CltHitSubMissile1..3`, `cHitPar1/2`; no direct RNG |
| 53 | `0x004D0EB0` | `sub_004D0EB0_CltMissHit53MoltenEmerge` | `moltenboulderemerge` | `CltHitSubMissile1`, `cHitPar1..3` Z-launch; no direct RNG |
| 54 | `0x004D0FF0` | `sub_004D0FF0_CltMissHit54VinesTrail` | `vines trail`, `plague vines trail` | `CltHitSubMissile1` (`0x004CED20`); no direct RNG |
| 55 | `0x004D1040` | `sub_004D1040_CltMissHit55VolcanoRock` | `volcano debris 2`, `armageddonrock`, `diablogeddonrock` | `CltHitSubMissile1..3`; no direct RNG |
| 56 | `0x004D1110` | `sub_004D1110_CltMissHit56RecyclerVine` | `recycler vine` | `CltHitSubMissile1`; no direct RNG |
| 57 | `0x004D11D0` | `sub_004D11D0_CltMissHit57BaalSpawn` | `baal spawn monsters` | `CltHitSubMissile1`, `cHitPar2` (`0x004CEF50`); no direct RNG |
| 60 | `0x004D1240` | `sub_004D1240_CltMissHit60Nihl1` | `nihlithak1` | `CltHitSubMissile1/2`, `cHitPar1`; no direct RNG |
| 61 | `0x004CCF00` | `sub_004CCF00_CltMissHit61WsShakeStop` | `worldstone shake` | calls `fn:sub_00476AF0_ClientScreenShakeStop@0x00476AF0`; no RNG |
| 62 | `0x004D2AF0` | `sub_004D2AF0_CltMissHit62BaalLight` | `baal taunt lightning control` | `CltHitSubMissile1`, `cHitPar1`; stack-seeded `RNG_Range` |
| 63 | `0x004D2C10` | `sub_004D2C10_CltMissHit63BaalPoison` | `baal taunt poison control` | `CltHitSubMissile1`, `cHitPar1` (`0x004CEFE0`); no direct RNG |
| 64 | `0x004CF150` | `sub_004CF150_CltMissHit64Unused` | *(unused)* | `CltHitSubMissile1`, `cHitPar1`; no direct RNG |

## Data touched

- `data:g_CltMissileDoFuncsCount@0x0072A34C` (`91`), `data:g_CltMissileDoFuncs@0x0072A398` (`91 × 4` B), `data:g_CltMissileHitFuncsCount@0x0072A504` (`81`), `data:g_CltMissileHitFuncs@0x0072A508` (`81 × 4` B).
- `data:g_FreezingShardDx@0x006DAFC8` (`int[8]`: `{0, 1, 1, 1, 0, -1, -1, -1}`), `data:g_FreezingShardDy@0x006DAFE8` (`int[8]`: `{1, 1, 0, -1, -1, -1, 0, 1}`), `data:g_FreezingShardPatterns@0x006DB008` (`3 × 20` B: `{4, {0,1,4,5}}`, `{4, {0,2,4,6}}`, `{3, {0,3,5}}`; `[C]` read in `run:2026-12-20-clt-effects-emu`).
- `tbl:Missiles.txt` (`DataTables+0xB64`, stride `0x1A4`): `pCltDoFunc` (`+0x08`), `pCltHitFunc` (`+0x0A`), `CltSubMissile1..3` (`+0x1E..+0x22`), `HitSubMissile1` (`+0x24`), `CltHitSubMissile1..4` (`+0x2C..+0x32`), `ProgSound`/`ProgOverlay` (`+0x34..+0x36`), `CltParam1..5` (`+0x58..+0x68`), `cHitPar1..3` (`+0x6C..+0x74`), `CltCalc1` (`+0x84`), `SHitCalc1` (`+0x88`).

## Dead ends

- None; all `68` non-null `g_CltMissileDoFuncs` and `47` non-null `g_CltMissileHitFuncs` decompiled cleanly with `0` misses.

## Open questions

- None for static structure; live visual confirmation of representative missile do/hit families and `desertfireball` (`pCltHitFunc = 11` `NULL`) falls under Plan 0078 Phase 3.
