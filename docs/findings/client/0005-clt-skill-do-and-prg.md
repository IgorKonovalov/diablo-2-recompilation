# Client skill `cltdofunc`, `cltprgfunc`, `ItemCltEffect`, and `States.cltactivefunc` catalogue

> **Subsystem:** `client/effects`  **Plan:** [0078](../../plans/done/0078-client-visuals-cof-overlays-palettes.md) Phases 2c & 3  **Status:** complete  **Binary:** `Game.exe` 1.14d (`631066c1…adaaf`, image base `0x00400000`)

Companion documents:
- [0004-clt-skills-dispatch-and-start.md](0004-clt-skills-dispatch-and-start.md) — dispatchers, local unit ID & hash isolation (`[C]` via `run:2026-12-20-clt-effects-emu`), RNG isolation proof, and `cltstfunc` catalogue.
- [0006-clt-missile-do-and-hit.md](0006-clt-missile-do-and-hit.md) — `pCltDoFunc` and `pCltHitFunc` catalogues.

## Answer (summary)

- `[I]` `data:g_CltSkillDoFuncs@0x00727BA8` (`data:g_CltSkillDoFuncsCount@0x00727DB0 = 130`) contains **`96` non-null entries**, all pointing to distinct functions (`0` shared slots):
  - **`86` slots** referenced by `Skills.cltdofunc` (`74` distinct) ∪ `Skills.cltprgfunc1..3` (`12` distinct; disjoint from `cltdofunc`), matching gate baseline [clt_skills.txt](../../../tools/gate/baselines/clt_skills.txt) (`sk_cltdo=74`, `sk_cltprg=12`, `sk_do_union=86`).
  - **`2` slots** referenced by `Skills.ItemCltEffect`: slot `10` (`0x004F2E90`, shared with `Claws of Thunder[p2]`, used on `Frost Nova` and `Nova`) and slot `96` (`0x004E37C0`, item-only `Chain Lightning`), giving `87` distinct skill-referenced slots (`[C]` override gate `isItemCast != 0 && ItemCltEffect > 1` verified in `fn:sub_004C6680_CltSkillDo@0x004C6680`, `run:2026-12-20-clt-effects-emu`).
  - **`6` slots** (`85..90`) driven exclusively by `States.cltactivefunc (+0x34)` via `fn:sub_004C72F0_CltStateCltDoTick@0x004C72F0`: `openwounds` (`85`), `sanctuary` (`86`), `shiverarmor` (`87`), `attached` (`88`), `vine_beast` (`89`), and `hurricane` (`90`).
  - **`3` unused non-null slots** (`65`, `80`, `82`), including **`fn:sub_004F1430_CltSkillDo82BaalCorpseUnused@0x004F1430`** (`do[82]`), which hardcodes skill `285` (`Baal Corpse Explode`, `285 * 0x23C = 0x27CCC`) — proving that `Skills.txt` row `285` mistakenly placed `82` in `cltstfunc` (OOB `>= 70`) instead of `cltdofunc` (`0x004F1430..0x004F1460`).
- `[I]` In addition, `data:g_CltStateEventFuncs@0x00727DB4` (bound `< 2`) holds `1` non-null entry: `fn:sub_004E3D70_CltStateEvent01ChillingArmor@0x004E3D70` (`States.clteventfunc = 1`, `chillingarmor`, registered via `fn:sub_004C7C40_CltStateRegisterEvent@0x004C7C40`).
- `[C]` **Phase 3 live dispatch corroboration (`run:2026-12-20-client-visuals`):** `7` table slots were observed dispatched live through `fn:sub_004C6680_CltSkillDo@0x004C6680` (`19/19` calls: `do[25]` `0x004E34E0` for `Nova`/`Shout`/`Battle Cry`/`Battle Orders`/`Battle Command`, `do[26]` `0x004E3590` `Fire Wall`, `do[28]` `0x004E38E0` `Blizzard`, `do[29]` `0x004E3A00` `Frozen Orb`, `do[45]` `0x004C9730` `Whirlwind`, `do[74]` `0x004F02B0` `Imp Teleport`) and `fn:sub_004C72F0_CltStateCltDoTick@0x004C72F0` (`385/385` calls: `do[87]` `0x004E3EB0` `shiverarmor`), all on client units (`pGame == 0`). All internal handler bodies and the remaining `89 + 1` table slots stay `[I]`.
- `[I]` **RNG isolation:** Every RNG draw across all `96` entries + `0x004E3D70` steps only the client unit's `caster+0x20` seed (or an ephemeral stack seed / newly created local missile's `missile+0x20`), never any server game or unit seed (`workspace/logs/r78p2c/rng_callgraph.txt`).

## Leads used

- [tools/clt_skills_survey.py](../../../tools/clt_skills_survey.py) and [clt_skills.txt](../../../tools/gate/baselines/clt_skills.txt).
- [docs/tables/Skills.md](../../tables/Skills.md) and `workspace/merged/data/global/excel/{skills,states}.txt`.
- [0004-clt-skills-dispatch-and-start.md](0004-clt-skills-dispatch-and-start.md) for dispatchers and shared helpers.
- No external decompiled code used.

## Functions

All `96` non-null functions of `data:g_CltSkillDoFuncs@0x00727BA8` plus `fn:sub_004E3D70_CltStateEvent01ChillingArmor@0x004E3D70` (`97` functions total, all `[I]`) are indexed with exact addresses, stock rows, columns, and RNG seeds in [§ 8](#8-complete-g_cltskilldofuncs-and-g_cltstateeventfuncs-index-96--1-entries).

## Walkthrough

### 1. Melee, weapon-throw, and multi-hit sequence handlers (`do[1, 2, 4, 16, 20, 21, 34, 37, 39, 42, 43, 44, 45]`)

- `[I]` **Basic melee & throw (`do[1, 2, 16, 39, 42]`):** `do[1]` (`Attack`, `Left Hand Swing`) delivers client melee hit feedback (`0x004E4050`, optional `cltmissile` via `0x004C5420`). `do[2]` (`Throw`, `Left Hand Throw`) and `do[42]` (`Double Throw`) resolve thrown weapon missile type (`0x004C5420` / `sub_00625500_UnitGetStat`) and launch via `fn:sub_004CDC30_ClientMissileCreateLob@0x004CDC30` or `0x004CD540`. `do[16]` (`Jab`) alternates `dosound a (+0x102)` / `dosound b (+0x104)` per poke. `do[39]` (`Double Swing`, `Frenzy`) swings both hands sequentially with hit sound feedback.
- `[I]` **Multi-target melee/ranged sequences (`do[4, 20, 21]`):** `do[4]` (`Dragon Talon`) advances the kick counter and scales frame rate (`0x004C76D0`). `do[20]` (`Strafe`) iterates stored target GUIDs (`0x00463990`) and fires `cltmissilea`/`cltmissileb` per shot. `do[21]` (`Fend`, `Zeal`, `Fury`) steps through queued target GUIDs (`0x00463990`), playing hit sounds per strike.
- `[I]` **Sacrifice (`do[34]`, `0x004C9490`):** Checks `cltmissilea (+0xEA)` in bounds, sets `caster->flags |= 0x40`, draws **two `RNG_Range(&caster->seed, ...)`** offsets using `cltcalc1 (+0x114)`, and spawns blood-splatter missiles around the target.
- `[I]` **Movement finishers (`do[37, 43, 44, 45]`):** `do[37]` (`Charge`, `SerpentCharge`) advances charge motion and resolves end-of-charge collision/sound; `do[43]` (`Leap`) and `do[44]` (`Leap Attack`) step the parabolic client jump (`0x004C85B0..0x004C8970`), triggering landing sound/hit on touchdown; `do[45]` (`Whirlwind`) steps spin frames, unmarks cells (`COLL_PatternUnmark`), and stops looping `dosound (+0x100)` (`0x004BA840`/`0x004CA900`) on end.

### 2. Assassin Martial Arts, Traps, and progressive charge releases (`do[3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 70, 83]`)

- `[I]` **Direct Assassin casts (`do[3, 5, 6, 7, 8, 70]`):** `do[3]` (`Psychic Hammer`) validates target/room and sets local knockback visual. `do[5]` (`Shock Field`) spawns `cltmissilea` lobbed trap projectiles via `0x004F2260`/`0x004C7700`. `do[6]` (`Blade Fury`) launches spinning blade `cltmissilea` with fixed Z-height (`0x004DA1D0`). `do[7]` (`Dragon Tail`) spawns explosive `cltmissilea` at target (`0x004C5470`). `do[8]` (`Mind Blast`) spawns `cltmissilea` (stun ring) and `cltmissileb` (`mindblast center`) at target `(x, y)`. `do[70]` (`Wake Of Destruction Sentry`) spawns `cltmissilea` (`wake of destruction maker`) along aim direction.
- `[I]` **Progressive charge-up & finisher releases (`cltprgfunc1..3` → `do[9..15, 83]`, `0x004F29F0..0x004F3430`, `0x004F2FE0`):**
  - `do[9]` (`Fists of Fire[p2,p3]`, `Blades of Ice[p2,p3]`): spawns `cltmissilea`/`cltmissileb` explosion at target `(x, y)` (charge-indexed via `0x004F21B0`).
  - `do[10]` (`0x004F2E90`, `Claws of Thunder[p2]` **and** `ItemCltEffect = 10` for `Frost Nova` / `Nova`): spawns a 64-spoke client nova ring of `cltmissilea` centered on the target unit via `0x004C70D0` (`[C]` item dispatch verified in `run:2026-12-20-clt-effects-emu`).
  - `do[11]` (`Claws of Thunder[p3]`): spawns 8-direction charged bolts (`cltmissileb`) from target unit.
  - `do[12]` (`Tiger Strike[p1..p3]`) & `do[13]` (`Cobra Strike[p1..p3]`): check `aurastate (+0x80)` and spawn progressive hit overlay (`0x00470390`) + sound (`0x004B9A00`) on target/caster.
  - `do[14]` (`Royal Strike[p1]`): spawns `cltmissilea` (`royalstrikemeteorcenter`) at target `(x, y)`.
  - `do[83]` (`Royal Strike[p2]`): spawns `cltmissileb` (`royalstrikechainlightning`) from target unit.
  - `do[15]` (`Royal Strike[p3]`): spawns `cltmissilec` (`royalstrikechaosice`) 16-way burst via `0x004F3290`.

### 3. Amazon, Necromancer, Paladin, and Barbarian class casts (`do[17, 18, 19, 22, 30, 31, 32, 33, 35, 36, 38, 40, 41]`)

- `[I]` **Fan & tracking projectiles (`do[17, 18, 19, 22]`):** `do[17]` (`Multiple Shot`, `Teeth`, `PrimePoisonball`, `BaalNova`) evaluates `calc1` (count) and `calc2` (spread), computing perpendicular fan vectors (`0x004C5390`) to spawn `cltmissilea` (or `cltmissileb` for outer arrows). `do[18]` (`Guided Arrow`, `Bone Spirit`, `MonBoneSpirit`) spawns homing `cltmissilea` aimed at target GUID/XY. `do[19]` (`Charged Strike`) evaluates `calc1` and spawns radial `cltmissilea` bolts around the struck target. `do[22]` (`Lightning Strike`) evaluates `calc1`/`calc2` and starts client chain-lightning bolt `cltmissilea` from target.
- `[I]` **Necromancer curses & corpse skills (`do[30, 31, 32, 33]`):** `do[30]` (all `13` curses) creates `cltmissilea` (`cursecenter`) at target `(x, y)` and attaches light radius (`0x00474160`/`0x00474290`). `do[31]` (`Raise Skeleton`, `Raise Skeletal Mage`) spawns `cltmissilea` rise flash at target corpse. `do[32]` (`Corpse Explosion`, `NihlathakCorpseExplosion`) and `do[33]` (`Poison Explosion`) spawn `cltmissilea` (`corpseexplosion`/`poisoncorpseexplosion`) via `0x004F3A60`/`0x004F3CE0` and hide the consumed corpse.
- `[I]` **Paladin & Barbarian specials (`do[35, 36, 38, 40, 41]`):** `do[35]` (`Blessed Hammer`) spawns `cltmissilea` spiral hammer at caster. `do[36]` (`Fist of the Heavens`) spawns `cltmissilea` (`fistoftheheavensdelay`) at target. `do[38]` (`Find Potion`) and `do[40]` (`Find Item`) mark the corpse searched (`0x004AF890`). `do[41]` (`Grim Ward`) spawns `cltmissilea..c` (size-selected ward start missile) at target corpse.

### 4. Sorceress, Druid, and shared elemental casts (`do[23, 24, 25, 26, 27, 28, 29, 67, 68, 69, 84, 91, 92, 93, 96]`)

- `[I]` **Nova rings (`do[25]`, `0x004E34E0`, shared by `14` skills incl. `Frost Nova`, `Nova`, `Poison Nova`, `DiabFire`, `War Cry`, `Howl`, `Battle Orders`):** Evaluates `cltcalc1 (+0x114)` for velocity override and calls `0x004C70D0` (`64`-spoke ring via `0x006DACC0`/`0x006DABC0`). **Quirk (`0x004C70D0`/`0x004C7000`):** when `missileId == 0xB0` (`176` `diabfire`), it XORs creation flag `0x4000` (suppress dynamic light) on every alternate spoke, halving dynamic light sources; when `cltmissileb != -1` in `0x004C7000`, each spoke steps an inline LCG on `caster+0x20` (`% 6 == 0`) to substitute `cltmissileb` on 1/6 of spokes.
- `[I]` **Sorceress casts (`do[23, 24, 26, 27, 28, 29, 84, 96]`):** `do[23]` (`Charged Bolt`, `PrimeBolt`, `BoltSentry`, `TrapNova`) evaluates `calc1` and spawns `N` staggered `cltmissilea` bolts. `do[24]` (`Inferno`, `Arctic Blast`) calls `0x004E31C0` to emit stream `cltmissilea` every frame while channeling. `do[26]` (`Fire Wall`, `VampireFirewall`, `PrimeFirewall`, `Immolation`) checks target cell (`0x004C7B20`) and spawns perpendicular `cltmissilea` firewall makers. `do[27]` (`Chain Lightning`) and **`do[96]` (`0x004E37C0`, `ItemCltEffect = 96` item-proc Chain Lightning)** evaluate `calc1` (bounce count) and launch `cltmissilea` (`do[96]` starts from target unit when triggered from an item). `do[28]` (`Meteor`, `Blizzard`, `VampireMeteor`, `MonBlizzard`, `CatapultBlizzard`) checks open cell (`0x004C7B20`) and spawns `cltmissilea` center controller (`meteorcenter`/`blizzardcenter`). `do[29]` (`Frozen Orb`) launches `cltmissilea` (`frozenorb`). `do[84]` (`Thunder Storm[p1]`) spawns `cltmissilea` bolt + `prgoverlay (+0x10C)` on target.
- `[I]` **Druid casts (`do[67, 68, 69, 91, 92, 93]`):** `do[67]` (`Firestorm`), `do[68]` (`Twister`), and `do[69]` (`Tornado`) share `0x004F16F0` (evaluating `calc1` and launching `cltmissilea` with class-specific trail offsets). `do[91]` (`Volcano[p1]`) spawns `cltmissilea` (`volcano`) and `cltmissileb` crack ring. `do[92]` (`Armageddon[p1]`, `Diablogeddon[p1]`) spawns `cltmissilea`/`cltmissileb` falling rocks with Z-height/velocity (`0x004DA1D0`/`0x004DA200`) parameterized by `cltcalc1..3`. `do[93]` (`CorpseCycler[p1]`, `VineCycler[p1]`) marks corpse (`0x004AF890`) and spawns `cltmissileb` (`recycler delay`).

### 5. Monster and Act-Boss casts (`do[46..64, 66, 71..79, 81, 94, 95]`)

- `[I]` **Burrow/mode/stateless monster actions (`do[46, 47, 49, 50, 52, 59, 62, 64, 75]`):** `do[46]` (`MaggotEgg`), `do[47]` (`MagottDown`), `do[52]` (`Submerge`) update client mode/draw flags; `do[49]` (`Swarm Move`, `calc1`/`calc2`) updates swarm velocity; `do[50]` (`Nest`, `EvilHutSpawner`) unmarks spawn cell (`COLL_PatternUnmark`); `do[59]` (`DiabRun`) scales run speed via `sub_00483360_MulDiv` (`calc1`, `Param1..6`); `do[62]` (`Mosquito`) plays `dosound` at `Param1` cadence; `do[64]` (`QueenDeath`) clears visual state (`0x00464810`/`0x00480E70`); `do[75]` (`Siege Beast Stomp`) triggers `fn:sub_00476A80_ClientScreenShake@0x00476A80` with `Param3`/`Param4`.
- `[I]` **Monster missile & stream casts (`do[48, 51, 53..58, 60, 61, 63, 66, 71..74, 76..79, 81, 94, 95]`, `0x004E0D40..0x004E2C20`, `0x004EFDF0..0x004F1370`):**
  - `do[48]` (`AndrialSpray`): spawns `cltmissilea` fan spray. `do[51]` (`GargoyleTrap`): spawns `cltmissilea` bolt from trap. `do[53]` (`FetishAura`): emits `cltmissilea` using `cltcalc1` (`0x004CED60`).
  - `do[54]` (`FetishInferno`, `Baal Inferno`, `MegademonInferno`, `DiabFire`) and `do[56]` (`DiabLight`): share stream helper `0x004E14D0` (`do[54]` steps inline LCG on `caster+0x20` to pick `cltmissilea`/`cltmissileb`; `do[56]` evaluates `cltcalc1` and adjusts monster animation speed via `0x004E1970`).
  - `do[55]` (`PrimePoisonNova`): two-ring nova (`calc1`, `calc2`) of `cltmissilea`. `do[57]` (`FingerMageSpider`): spawns `cltmissilea` (`calc1`). `do[58]` (`DiabWall`): spawns `cltmissilea` (`diabwallmaker`, `calc1`). `do[60]` (`DesertTurret`) & `do[61]` (`ArcaneTower`): spawn turret `cltmissilea` (`calc1` on `do[60]`). `do[63]` (`RegurgitatorEat`): spawns `cltmissilea`/`cltmissileb` corpse-eat gore (`0x004C7480`).
  - `do[66]` (`MissileSkill1`, `HireableMissile`, `RogueMissile`), `do[94]` (`DoomKnightMissile`), and `do[95]` (`NecromageMissile`): resolve row missile via `0x0046ACE0` and launch `cltmissilea` (lobbing via `0x004CDC30` if `lob` set).
  - `do[71]` (`Imp Inferno`): steps `RNG_Range` + inline LCG on `caster+0x20` to spawn `cltmissilea`/`cltmissileb` flame puffs using `cltcalc1`/`cltcalc2`. `do[72]` (`Imp Fireball`): launches arcing `cltmissile` with `cltcalc2` Z-offset (`0x004CDD10`). `do[73]` (`Teleport 2`, `Baal Teleport`, `Baal Clone Teleport`) & `do[74]` (`Imp Teleport`): spawn arrival `cltmissileb` (`do[74]` also detaches imp overlay `0x004706E0`). `do[76]` (`DeathMaul`): spawns `cltmissilea`/`cltmissileb` ground spikes (`calc1`). `do[77]` (`mon inferno sentry`): emits stream using `cltcalc1` and Z-offset (`0x004DA1D0`). `do[78]` (`mon death sentry`): plays `prgsound` and spawns `cltmissilea`/`cltmissileb` corpse explosion. `do[79]` (`fenris rage`): spawns `cltmissilea` gore at corpse. `do[81]` (`Baal Cold Missiles`): spawns `cltmissile` (`baal cold maker`) wedge.

### 6. `States.cltactivefunc` (`do[85..90]`) and `States.clteventfunc = 1` (`0x004E3D70`)

- `[I]` Dispatched every frame by `fn:sub_004C72F0_CltStateCltDoTick@0x004C72F0` for every unit carrying an active state with `cltactivefunc > 0`:
  - `do[85]` (`0x004CA030`, state `62` `openwounds`): periodically spawns client blood decal (`0x004AF890`).
  - `do[86]` (`0x004C97C0`, state `47` `sanctuary`): steps `RNG_RangeB` and `RNG_Range` on `caster+0x20` to spawn sparkling aura missiles via `0x004CD540`.
  - `do[87]` (`0x004E3EB0`, state `88` `shiverarmor`): steps `RNG_Range` on `caster+0x20` using `cltcalc1..3` to spawn orbiting ice sparkles via `0x004CDC30`.
  - `do[88]` (`0x004F0EF0`, state `143` `attached`): keeps attached imp synced to host tower (`fn:sub_004639D0_ClientUnitFindOwner@0x004639D0`).
  - `do[89]` (`0x004F0F30`, state `150` `vine_beast`): steps `RNG_Range` on `caster+0x20` using `cltcalc2` to spawn `cltmissilec` / `cltmissiled` (`vine beast neutral`) underground vine ripples (`0x004F0590`).
  - `do[90]` (`0x004F1C80`, state `144` `hurricane`): plays/manages looping `prgsound` (`0x004B9A00`/`0x004BA790`) and spawns swirling wind/debris missiles (`0x004F1A30`, `cltcalc1`).
- `[I]` **`fn:sub_004E3D70_CltStateEvent01ChillingArmor@0x004E3D70`** (`g_CltStateEventFuncs[1]`, `States.clteventfunc = 1`, state `20` `chillingarmor`): fires when a unit with Chilling Armor is hit by a missile on the client, spawning a visual return ice bolt (`cltmissilea`) toward the attacker.

### 7. Unused and orphaned slots (`do[65, 80, 82]`)

- `[I]` `do[65]` (`0x004E26C0`): unreferenced monster skill spawning `cltmissileb` at target `(x, y)` via `0x004CD540`.
- `[I]` `do[80]` (`0x004F11D0`): unreferenced fan-shot skill evaluating `calc1`/`calc2` with perpendicular vector (`0x004C5390`).
- `[I]` `do[82]` (`0x004F1430`): **orphaned `Baal Corpse Explode` (`id=285`) client do-function** — hardcodes skill `285` record offset (`0x27CCC = 285 * 0x23C`), reads its `Param3`/`Param4` (`+0x27E24/+0x27E28`), searches nearby corpses, and steps an inline LCG on `caster+0x20` to spawn staggered corpse-explosion visuals (`0x004CDB40`). Unreachable in stock data because row `285` placed `82` in `cltstfunc` instead of `cltdofunc` ([0004 § 5](0004-clt-skills-dispatch-and-start.md#family-e--unused-slots-st10-16-43-and-oob-id--82)).

### 8. Complete `g_CltSkillDoFuncs` and `g_CltStateEventFuncs` index (`96 + 1` entries)

| ID | Address | Symbol | Stock callers (`Skills.txt` / `States.txt`) | Key cols / RNG seed |
|---:|---|---|---|---|
| 1 | `0x004C6030` | `sub_004C6030_CltSkillDo01Attack` | `Attack`, `Left Hand Swing` | melee delivery (`0x004E4050`); no RNG |
| 2 | `0x004C60A0` | `sub_004C60A0_CltSkillDo02Throw` | `Throw`, `Left Hand Throw` | weapon missile (`0x004CDC30`); no RNG |
| 3 | `0x004F2060` | `sub_004F2060_CltSkillDo03PsychicHammer` | `Psychic Hammer` | target/room visual; no RNG |
| 4 | `0x004F2160` | `sub_004F2160_CltSkillDo04DragonTalon` | `Dragon Talon` | anim rate scale (`0x004C76D0`); no RNG |
| 5 | `0x004F2340` | `sub_004F2340_CltSkillDo05ShockField` | `Shock Field` | `cltmissilea` lob (`0x004F2260`); no direct RNG |
| 6 | `0x004F25A0` | `sub_004F25A0_CltSkillDo06BladeFury` | `Blade Fury` | `cltmissilea` + Z-height; no direct RNG |
| 7 | `0x004F2720` | `sub_004F2720_CltSkillDo07DragonTail` | `Dragon Tail` | `cltmissilea` at target; no direct RNG |
| 8 | `0x004F2790` | `sub_004F2790_CltSkillDo08MindBlast` | `Mind Blast` | `cltmissilea`, `cltmissileb`; no direct RNG |
| 9 | `0x004F29F0` | `sub_004F29F0_CltSkillDo09ElemCharge` | `Fists of Fire[p2,p3]`, `Blades of Ice[p2,p3]` | charge-indexed missile at target; no direct RNG |
| 10 | `0x004F2E90` | `sub_004F2E90_CltSkillDo10TargetNova` | `Claws of Thunder[p2]`, `ItemCltEffect`: `Frost Nova`, `Nova` | 64-spoke nova (`0x004C70D0`); no direct RNG |
| 11 | `0x004F2F20` | `sub_004F2F20_CltSkillDo11ClawsBolts` | `Claws of Thunder[p3]` | 8-way `cltmissileb` burst; no direct RNG |
| 12 | `0x004F30A0` | `sub_004F30A0_CltSkillDo12TigerStrike` | `Tiger Strike[p1..p3]` | `aurastate`, overlay + sound; no RNG |
| 13 | `0x004F31A0` | `sub_004F31A0_CltSkillDo13CobraStrike` | `Cobra Strike[p1..p3]` | `aurastate`, overlay + sound; no RNG |
| 14 | `0x004F33B0` | `sub_004F33B0_CltSkillDo14RoyalMeteor` | `Royal Strike[p1]` | `cltmissilea` meteor center; no direct RNG |
| 15 | `0x004F3430` | `sub_004F3430_CltSkillDo15RoyalChaosIce` | `Royal Strike[p3]` | 16-way `cltmissilec` (`0x004F3290`); no direct RNG |
| 16 | `0x004F4590` | `sub_004F4590_CltSkillDo16Jab` | `Jab` | `dosound a`, `dosound b`; no RNG |
| 17 | `0x004F4610` | `sub_004F4610_CltSkillDo17MultiShotFan` | `Multiple Shot`, `Teeth`, `PrimePoisonball`, `BaalNova` | `cltmissilea/b`, `calc1`, `calc2`; no direct RNG |
| 18 | `0x004F47B0` | `sub_004F47B0_CltSkillDo18GuidedMissile` | `Guided Arrow`, `Bone Spirit`, `MonBoneSpirit` | homing `cltmissilea`; no direct RNG |
| 19 | `0x004F48F0` | `sub_004F48F0_CltSkillDo19ChargedStrike` | `Charged Strike` | `calc1`, radial bolts; no direct RNG |
| 20 | `0x004F4A30` | `sub_004F4A30_CltSkillDo20Strafe` | `Strafe` | `cltmissilea`, `cltmissileb`, target GUIDs; no direct RNG |
| 21 | `0x004F4C20` | `sub_004F4C20_CltSkillDo21MultiMelee` | `Fend`, `Zeal`, `Fury` | queued target GUIDs + hit sound; no RNG |
| 22 | `0x004F4D90` | `sub_004F4D90_CltSkillDo22LightStrike` | `Lightning Strike` | `calc1`, `calc2`, chain bolt; no direct RNG |
| 23 | `0x004E2F40` | `sub_004E2F40_CltSkillDo23ChargedBolt` | `Charged Bolt`, `PrimeBolt`, `BoltSentry`, `TrapNova` | `calc1` bolt count; no direct RNG |
| 24 | `0x004E3330` | `sub_004E3330_CltSkillDo24Inferno` | `Inferno`, `Arctic Blast` | stream emitter (`0x004E31C0`); no direct RNG |
| 25 | `0x004E34E0` | `sub_004E34E0_CltSkillDo25SelfNova` | `Frost Nova`, `Nova`, `Poison Nova`, `DiabFire` (+10) | `cltcalc1`, `0x004C70D0` (`0xB0` light toggle); `caster+0x20` if `cltmissileb` |
| 26 | `0x004E3590` | `sub_004E3590_CltSkillDo26FireWall` | `Fire Wall`, `VampireFirewall`, `PrimeFirewall`, `Immolation` | `cltmissilea`, `0x004C7B20` cell check; no direct RNG |
| 27 | `0x004E3720` | `sub_004E3720_CltSkillDo27ChainLight` | `Chain Lightning` | `calc1` bounces; no direct RNG |
| 28 | `0x004E3910` | `sub_004E3910_CltSkillDo28MeteorBliz` | `Meteor`, `Blizzard`, `VampireMeteor`, `MonBlizzard`, `CatapultBlizzard` | `cltmissilea` at cell (`0x004C7B20`); no direct RNG |
| 29 | `0x004E3A30` | `sub_004E3A30_CltSkillDo29FrozenOrb` | `Frozen Orb` | `cltmissilea` orb; no direct RNG |
| 30 | `0x004F3530` | `sub_004F3530_CltSkillDo30Curse` | `Amplify Damage`, `Dim Vision`, `Weaken` (+10 curses) | `cltmissilea` + light radius; no direct RNG |
| 31 | `0x004F38D0` | `sub_004F38D0_CltSkillDo31RaiseSkel` | `Raise Skeleton`, `Raise Skeletal Mage` | `cltmissilea` rise flash; no direct RNG |
| 32 | `0x004F3C80` | `sub_004F3C80_CltSkillDo32CorpseExpl` | `Corpse Explosion`, `NihlathakCorpseExplosion` | `0x004F3A60` corpse burst; no direct RNG |
| 33 | `0x004F3E50` | `sub_004F3E50_CltSkillDo33PoisonExpl` | `Poison Explosion` | `0x004F3CE0` poison burst; no direct RNG |
| 34 | `0x004C9490` | `sub_004C9490_CltSkillDo34Sacrifice` | `Sacrifice` | `cltmissilea`, `cltcalc1`; `RNG_Range(&caster->seed)` |
| 35 | `0x004C95E0` | `sub_004C95E0_CltSkillDo35BlessedHammer` | `Blessed Hammer` | spiral `cltmissilea`; no direct RNG |
| 36 | `0x004C96D0` | `sub_004C96D0_CltSkillDo36FistHeavens` | `Fist of the Heavens` | `cltmissilea` at target; no direct RNG |
| 37 | `0x004C9DB0` | `sub_004C9DB0_CltSkillDo37Charge` | `Charge`, `SerpentCharge` | charge movement & hit; no RNG |
| 38 | `0x004C7CB0` | `sub_004C7CB0_CltSkillDo38FindPotion` | `Find Potion` | mark corpse searched (`0x004AF890`); no RNG |
| 39 | `0x004C7D50` | `sub_004C7D50_CltSkillDo39DoubleSwing` | `Double Swing`, `Frenzy` | dual-hand melee sound/hit; no RNG |
| 40 | `0x004C7F00` | `sub_004C7F00_CltSkillDo40FindItem` | `Find Item` | mark corpse searched (`0x004AF890`); no RNG |
| 41 | `0x004C7F50` | `sub_004C7F50_CltSkillDo41GrimWard` | `Grim Ward` | `cltmissilea..c` by corpse size; no direct RNG |
| 42 | `0x004C7E10` | `sub_004C7E10_CltSkillDo42DoubleThrow` | `Double Throw` | dual thrown weapons (`0x004CDC30`); no RNG |
| 43 | `0x004C8C60` | `sub_004C8C60_CltSkillDo43Leap` | `Leap` | leap arc tick (`0x004C85B0..0x004C8970`); no RNG |
| 44 | `0x004C8ED0` | `sub_004C8ED0_CltSkillDo44LeapAttack` | `Leap Attack` | leap attack landing & sound; no RNG |
| 45 | `0x004C9320` | `sub_004C9320_CltSkillDo45Whirlwind` | `Whirlwind` | `dosound` stop, `COLL_PatternUnmark`; no RNG |
| 46 | `0x004E0A30` | `sub_004E0A30_CltSkillDo46MaggotEgg` | `MaggotEgg` | mode transition; no RNG |
| 47 | `0x004E0C60` | `sub_004E0C60_CltSkillDo47MagottDown` | `MagottDown` | burrow state flag; no RNG |
| 48 | `0x004E0D40` | `sub_004E0D40_CltSkillDo48AndarialSpray` | `AndrialSpray` | `cltmissilea` fan spray; no direct RNG |
| 49 | `0x004E0F40` | `sub_004E0F40_CltSkillDo49SwarmMove` | `Swarm Move` | `calc1`, `calc2` velocity; no RNG |
| 50 | `0x004E1090` | `sub_004E1090_CltSkillDo50NestSpawn` | `Nest`, `EvilHutSpawner` | `COLL_PatternUnmark`; no RNG |
| 51 | `0x004E1120` | `sub_004E1120_CltSkillDo51GargoyleTrap` | `GargoyleTrap` | `cltmissilea` bolt; no direct RNG |
| 52 | `0x004E12F0` | `sub_004E12F0_CltSkillDo52Submerge` | `Submerge` | submerge state flag; no RNG |
| 53 | `0x004E1320` | `sub_004E1320_CltSkillDo53FetishAura` | `FetishAura` | `cltmissilea`, `cltcalc1`; no direct RNG |
| 54 | `0x004E1620` | `sub_004E1620_CltSkillDo54MonInferno` | `FetishInferno`, `Baal Inferno`, `MegademonInferno`, `DiabFire` | `cltmissilea/b` (`0x004E14D0`); inline LCG on `caster+0x20` |
| 55 | `0x004E1770` | `sub_004E1770_CltSkillDo55PrimePoisonNova` | `PrimePoisonNova` | `cltmissilea`, `calc1`, `calc2` two-ring nova; no direct RNG |
| 56 | `0x004E1A20` | `sub_004E1A20_CltSkillDo56DiabLight` | `DiabLight` | `cltmissilea`, `cltcalc1`, `0x004E14D0`/`0x004E1970`; no direct RNG |
| 57 | `0x004E1B10` | `sub_004E1B10_CltSkillDo57FingerSpider` | `FingerMageSpider` | `cltmissilea`, `calc1`; no direct RNG |
| 58 | `0x004E1D30` | `sub_004E1D30_CltSkillDo58DiabWall` | `DiabWall` | `cltmissilea`, `calc1`; no direct RNG |
| 59 | `0x004E1E50` | `sub_004E1E50_CltSkillDo59DiabRun` | `DiabRun` | `calc1`, `Param1..6` speed; no RNG |
| 60 | `0x004E1FF0` | `sub_004E1FF0_CltSkillDo60DesertTurret` | `DesertTurret` | `cltmissilea`, `calc1`; no direct RNG |
| 61 | `0x004E21D0` | `sub_004E21D0_CltSkillDo61ArcaneTower` | `ArcaneTower` | `cltmissilea`; no direct RNG |
| 62 | `0x004E2410` | `sub_004E2410_CltSkillDo62Mosquito` | `Mosquito` | `dosound`, `Param1`; no RNG |
| 63 | `0x004E2530` | `sub_004E2530_CltSkillDo63RegurgEat` | `RegurgitatorEat` | `cltmissilea`, `cltmissileb` (`0x004C7480`); no direct RNG |
| 64 | `0x004E2630` | `sub_004E2630_CltSkillDo64QueenDeath` | `QueenDeath` | visual state clear; no RNG |
| 65 | `0x004E26C0` | `sub_004E26C0_CltSkillDo65Unused` | *(unused)* | `cltmissileb` at target `(x, y)`; no direct RNG |
| 66 | `0x004E2C20` | `sub_004E2C20_CltSkillDo66MonMissile` | `MissileSkill1`, `HireableMissile`, `RogueMissile` | `cltmissilea` (or lob); no direct RNG |
| 67 | `0x004F1850` | `sub_004F1850_CltSkillDo67Firestorm` | `Firestorm` | `calc1` (`0x004F16F0`); no direct RNG |
| 68 | `0x004F18F0` | `sub_004F18F0_CltSkillDo68Twister` | `Twister` | `calc1` (`0x004F16F0`); no direct RNG |
| 69 | `0x004F1990` | `sub_004F1990_CltSkillDo69Tornado` | `Tornado` | `calc1` (`0x004F16F0`); no direct RNG |
| 70 | `0x004EFCF0` | `sub_004EFCF0_CltSkillDo70WakeSentry` | `Wake Of Destruction Sentry` | `cltmissilea` wake maker; no direct RNG |
| 71 | `0x004EFDF0` | `sub_004EFDF0_CltSkillDo71ImpInferno` | `Imp Inferno` | `cltmissilea/b`, `cltcalc1/2`; `RNG_Range` + inline LCG on `caster+0x20` |
| 72 | `0x004F0050` | `sub_004F0050_CltSkillDo72ImpFireball` | `Imp Fireball` | `cltcalc2` Z-offset (`0x004CDD10`); no direct RNG |
| 73 | `0x004F03C0` | `sub_004F03C0_CltSkillDo73Teleport2` | `Teleport 2`, `Baal Teleport`, `Baal Clone Teleport` | `cltmissileb` arrival flash; no direct RNG |
| 74 | `0x004F0430` | `sub_004F0430_CltSkillDo74ImpTeleport` | `Imp Teleport` | `cltmissileb` + overlay detach; no direct RNG |
| 75 | `0x004F0710` | `sub_004F0710_CltSkillDo75SiegeStomp` | `Siege Beast Stomp` | `Param3`, `Param4` → `0x00476A80` screen shake; no RNG |
| 76 | `0x004F0830` | `sub_004F0830_CltSkillDo76DeathMaul` | `DeathMaul` | `cltmissilea`, `cltmissileb`, `calc1`; no direct RNG |
| 77 | `0x004F0B50` | `sub_004F0B50_CltSkillDo77MonInfSentry` | `mon inferno sentry` | `cltcalc1`, Z-height (`0x004DA1D0`); no direct RNG |
| 78 | `0x004F0CD0` | `sub_004F0CD0_CltSkillDo78MonDeathSentry` | `mon death sentry` | `cltmissilea`, `cltmissileb`, `prgsound`; no direct RNG |
| 79 | `0x004F0E30` | `sub_004F0E30_CltSkillDo79FenrisRage` | `fenris rage` | `cltmissilea` at corpse; no direct RNG |
| 80 | `0x004F11D0` | `sub_004F11D0_CltSkillDo80Unused` | *(unused)* | `calc1`, `calc2` fan (`0x004C5390`); no direct RNG |
| 81 | `0x004F1370` | `sub_004F1370_CltSkillDo81BaalCold` | `Baal Cold Missiles` | `cltmissile` wedge (`0x004C5420`); no direct RNG |
| 82 | `0x004F1430` | `sub_004F1430_CltSkillDo82BaalCorpseUnused` | *(unused — orphaned `Baal Corpse Explode` `id=285`)* | hardcodes skill `285` `Param3/4`; inline LCG on `caster+0x20` |
| 83 | `0x004F2FE0` | `sub_004F2FE0_CltSkillDo83RoyalChain` | `Royal Strike[p2]` | `cltmissileb` chain lightning; no direct RNG |
| 84 | `0x004E3C50` | `sub_004E3C50_CltSkillDo84ThunderStorm` | `Thunder Storm[p1]` | `cltmissilea`, `prgoverlay`; no direct RNG |
| 85 | `0x004CA030` | `sub_004CA030_CltSkillDo85StateOpenWounds` | `States`: `openwounds` (`62`) | periodic blood decal (`0x004AF890`); no RNG |
| 86 | `0x004C97C0` | `sub_004C97C0_CltSkillDo86StateSanctuary` | `States`: `sanctuary` (`47`) | aura sparkles; `RNG_RangeB` + `RNG_Range` on `caster+0x20` |
| 87 | `0x004E3EB0` | `sub_004E3EB0_CltSkillDo87StateShiverArmor` | `States`: `shiverarmor` (`88`) | `cltcalc1..3` ice sparkles; `RNG_Range` on `caster+0x20` |
| 88 | `0x004F0EF0` | `sub_004F0EF0_CltSkillDo88StateAttached` | `States`: `attached` (`143`) | syncs attached imp to tower (`0x004639D0`); no RNG |
| 89 | `0x004F0F30` | `sub_004F0F30_CltSkillDo89StateVineBeast` | `States`: `vine_beast` (`150`) | `cltmissilec`, `cltmissiled`, `cltcalc2`; `RNG_Range` on `caster+0x20` |
| 90 | `0x004F1C80` | `sub_004F1C80_CltSkillDo90StateHurricane` | `States`: `hurricane` (`144`) | `prgsound`, `cltcalc1`, debris (`0x004F1A30`); no direct RNG |
| 91 | `0x004F1F20` | `sub_004F1F20_CltSkillDo91Volcano` | `Volcano[p1]` | `cltmissilea`, `cltmissileb`; no direct RNG |
| 92 | `0x004F1D80` | `sub_004F1D80_CltSkillDo92Armageddon` | `Armageddon[p1]`, `Diablogeddon[p1]` | `cltmissilea/b`, `cltcalc1..3` Z-motion; no direct RNG |
| 93 | `0x004F1120` | `sub_004F1120_CltSkillDo93Cycler` | `CorpseCycler[p1]`, `VineCycler[p1]` | `cltmissileb`, corpse mark (`0x004AF890`); no direct RNG |
| 94 | `0x004E2A40` | `sub_004E2A40_CltSkillDo94DoomKnightMiss` | `DoomKnightMissile` | `cltmissilea` (or lob); no direct RNG |
| 95 | `0x004E2B30` | `sub_004E2B30_CltSkillDo95NecromageMiss` | `NecromageMissile` | `cltmissilea` (or lob); no direct RNG |
| 96 | `0x004E37C0` | `sub_004E37C0_CltSkillDo96ItemChainLight` | `ItemCltEffect`: `Chain Lightning` | `calc1`, item-proc chain bolt from target; no direct RNG |
| ev[1] | `0x004E3D70` | `sub_004E3D70_CltStateEvent01ChillingArmor` | `States.clteventfunc = 1`: `chillingarmor` (`20`) | spawns visual return `cltmissilea` bolt on missile hit; no direct RNG |

## Data touched

- `data:g_CltSkillDoFuncs@0x00727BA8` (`130 × 4` B), `data:g_CltSkillDoFuncsCount@0x00727DB0` (`130`), `data:g_CltStateEventFuncs@0x00727DB4` (`2 × 4` B).
- `tbl:Skills.txt` (`DataTables+0xB98`, stride `0x23C`): `cltmissile..cltmissiled` (`+0xE8..+0xF0`), `cltdofunc` (`+0xF4`), `cltprgfunc1..3` (`+0xF6..+0xFA`), `dosound`/`dosound a`/`dosound b` (`+0x100..+0x104`), `prgoverlay`/`prgsound` (`+0x10C..+0x10E`), `cltcalc1..3` (`+0x114..+0x11C`), `calc1..4` (`+0x138..+0x144`), `Param1..6` (`+0x148..+0x15C`), `ItemCltEffect` (`+0x16C`).
- `tbl:States.txt` (`DataTables+0x184` active-state index): `cltactivefunc` (`+0x34`), `clteventfunc` (`+0x36`).

## Dead ends

- None; all `96` non-null `g_CltSkillDoFuncs` slots and `g_CltStateEventFuncs[1]` decompiled cleanly with `0` misses.

## Open questions

- None for static structure; live visual verification of representative `ItemCltEffect` (`10`, `96`), `States.cltactivefunc` (`85..90`), and `cltprgfunc` chains is covered by Plan 0078 Phase 3.
