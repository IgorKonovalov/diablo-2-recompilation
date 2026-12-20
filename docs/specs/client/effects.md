---
spec: client/effects
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [skills/dispatch, skills/missiles, client/overlays, net/messages]
consumed_by: [client/renderer]
tags: {C: 43, I: 307, L: 1}
updated: 2026-12-20
---

# Client skill and missile effects (`Clt*` dispatch, local unit isolation and catalogue)

## Purpose

When the client receives a skill start (`S2C 0x4C`/`0x4D`), an item/proc skill trigger (`S2C 0x99`/`0x9A`), a server missile spawn (`S2C 0x73`), an animation action frame, or a per-frame client state/missile tick, it runs client-only visual effects — spawning cosmetic client missiles, overlays, dynamic lights, sounds and camera shakes without touching server game logic. This spec defines all five client dispatch tables (`g_CltSkillStFuncs`, `g_CltSkillDoFuncs`, `g_CltStateEventFuncs`, `g_CltMissileDoFuncs`, `g_CltMissileHitFuncs`), the client-local unit ID sequence and bit-21 hash-table partition that prevent client cosmetic missiles from colliding with server unit IDs, the complete RNG isolation from D2Game server seeds, and the grouped + per-slot specification of **100%** of stock-referenced client skill and missile functions.

## Entry points

| When | Function | Tag |
|---|---|---|
| S2C `0x4C`/`0x4D` skill-cast start notification | `fn:sub_00480C10_ClientSkillStartPacket@0x00480C10`, `fn:sub_004C6EB0_CltSkillStartTarget@0x004C6EB0`, `fn:sub_004C6F40_CltSkillStartXY@0x004C6F40`, `fn:sub_004C6140_CltSkillStart@0x004C6140` | [C] dispatch (`0x004C6140`, `run:2026-12-20-client-visuals`), [I] wrappers/checks (`0x00480C10`, `0x004C6EB0`, `0x004C6F40`) |
| Action frame or S2C `0x99`/`0x9A` skill/item do dispatch | `fn:sub_004C6680_CltSkillDo@0x004C6680`, `fn:sub_004CA060_CltSkillTrigger@0x004CA060`, `fn:sub_004CA200_CltSkillTriggerUnit@0x004CA200`, `fn:sub_004CA230_CltSkillTriggerXY@0x004CA230` | [C] bounds & `ItemCltEffect` (`0x004C6680`, `run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`), [I] trigger/sounds (`0x004CA060`, `0x004CA200`, `0x004CA230`) |
| Progressive charge-up & Assassin finisher client release | `fn:sub_004C6930_CltSkillPrgSingle@0x004C6930`, `fn:sub_004C6AC0_CltSkillPrgFinisher@0x004C6AC0` | [I] (`0x004C6930`, `0x004C6AC0`) |
| Per-frame active state effect tick & state event register | `fn:sub_004C72F0_CltStateCltDoTick@0x004C72F0`, `fn:sub_004C7C40_CltStateRegisterEvent@0x004C7C40` | [C] tick (`0x004C72F0`, `run:2026-12-20-client-visuals`), [I] register (`0x004C7C40`) |
| Allocate local client unit ID & partition into local/server hash | `fn:sub_00466730_ClientUnitCreateLocal@0x00466730`, `fn:sub_00463A50_ClientUnitHashInsert@0x00463A50`, `fn:sub_00465F00_ClientUnitRemoveLocal@0x00465F00`, `fn:sub_00465EE0_ClientUnitRemoveServer@0x00465EE0` | [C] local alloc/insert/remove (`0x00466730`, `0x00463A50`, `0x00465F00`, `run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`), [I] server remove (`0x00465EE0`) |
| Create client missile (direct, sub-missile, lobbed) & pierce prediction | `fn:sub_004CD540_ClientMissileCreate@0x004CD540`, `fn:sub_004CDBA0_ClientMissileCreateSub@0x004CDBA0`, `fn:sub_004CDC30_ClientMissileCreateLob@0x004CDC30`, `fn:sub_004CD420_ClientMissilePierceInit@0x004CD420`, `fn:sub_004CD1C0_ClientMissileFlicker@0x004CD1C0` | [C] flicker (`0x004CD1C0`, `run:2026-12-20-clt-effects-emu`), [I] create/pierce (`0x004CD540`, `0x004CDBA0`, `0x004CDC30`, `0x004CD420`) |
| Per-frame client missile tick and hit/end dispatch | `fn:sub_004D2C70_CltMissileDo@0x004D2C70`, `fn:sub_004D2D70_CltMissileHit@0x004D2D70`, `fn:sub_004CD390_ClientMissileDestroy@0x004CD390` | [C] do/hit dispatch (`0x004D2C70`, `0x004D2D70`, `run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`), [I] destroy (`0x004CD390`) |
| Client viewport screen shake start / stop | `fn:sub_00476A80_ClientScreenShake@0x00476A80`, `fn:sub_00476AF0_ClientScreenShakeStop@0x00476AF0` | [I] (`0x00476A80`, `0x00476AF0`) |

## Inputs

### Tables

| Anchor | Used for |
|---|---|
| `tbl:Skills.txt:cltstfunc`, `tbl:Skills.txt:cltdofunc`, `tbl:Skills.txt:cltprgfunc1`, `tbl:Skills.txt:ItemCltEffect` | Client start (`+0xF2`), do (`+0xF4`), progressive charge (`+0xF6..+0xFA`), and item-proc override (`+0x16C`) function indices |
| `tbl:Skills.txt:cltmissile`, `tbl:Skills.txt:cltmissilea`, `tbl:Skills.txt:cltcalc1`, `tbl:Skills.txt:LineOfSight`, `tbl:Skills.txt:stsound`, `tbl:Skills.txt:dosound`, `tbl:Skills.txt:castoverlay`, `tbl:Skills.txt:tgtoverlay`, `tbl:Skills.txt:ItemCastSound`, `tbl:Skills.txt:ItemCastOverlay` | Client skill missiles (`+0xE8..+0xF0`), client calc formulas (`+0x114..+0x11C`), LOS/town gates, sounds and overlays |
| `tbl:Missiles.txt:pCltDoFunc`, `tbl:Missiles.txt:pCltHitFunc`, `tbl:Missiles.txt:CltSubMissile1`, `tbl:Missiles.txt:CltHitSubMissile1`, `tbl:Missiles.txt:HitSubMissile1`, `tbl:Missiles.txt:CltParam1`, `tbl:Missiles.txt:cHitPar1`, `tbl:Missiles.txt:CltCalc1`, `tbl:Missiles.txt:SHitCalc1`, `tbl:Missiles.txt:ProgOverlay`, `tbl:Missiles.txt:Light`, `tbl:Missiles.txt:Flicker`, `tbl:Missiles.txt:Town`, `tbl:Missiles.txt:Pierce` | Client missile tick/hit function indices (`+0x08`, `+0x0A`), sub-missiles, parameters, calcs (`CHitCalc1` unread), light flicker, town/pierce flags |
| `tbl:States.txt:cltactivefunc`, `tbl:States.txt:clteventfunc` | Per-frame client state effects (`+0x34` → `g_CltSkillDoFuncs[85..90]`) and client hit event (`+0x36` → `g_CltStateEventFuncs[1]`) |

### Runtime state

| State | Type | Source |
|---|---|---|
| `data:g_ClientLocalUnitIdSeq@0x00711F30` | `u32` (init `1`) | Monotonic counter incremented by `fn:sub_00466730_ClientUnitCreateLocal@0x00466730` (wraps `0xFFFFFFFF → 0`) |
| `data:g_ClientLocalUnitHash@0x007A5270` | `Unit*[6][128]` (`0xC00` B) | Hash table for client-local units (`unit.flags & 0x200000 ≠ 0`); `+0xE4` descending-GUID chains (`0x00463A50`) |
| `data:g_ClientServerUnitHash@0x007A5E70` | `Unit*[6][128]` (`0xC00` B) | Hash table for server-synced client units (`unit.flags & 0x200000 = 0`); same geometry (`0x00463A50`) |
| Client seeds (`caster+0x20`, `missile+0x20`, `clientRoom+0x6C`, `localPlr+0x20`, ephemeral stack seeds) | `Seed64` ([rng](../rng/README.md)) | Completely isolated from D2Game server seeds (`0x0052E000..0x005FE000`) |

### Constants

#### Five client dispatch tables

| Table symbol | Base VA | Bound | Non-null | Stock IDs | Notable quirks | Tag |
|---|---|---:|---:|---:|---|---|
| `data:g_CltSkillStFuncs@0x00727A90` | `0x00727A90` | `70` (`0x00727A8C`) | `53` | `51` (`50` + `1` OOB) | Stock skill `285` (`Baal Corpse Explode`) has `cltstfunc = 82 ≥ 70` (skipped); unused `10, 16, 43` | [I] (`0x004C6450`, `data:g_CltSkillStFuncsCount@0x00727A8C`) |
| `data:g_CltSkillDoFuncs@0x00727BA8` | `0x00727BA8` | `130` (`0x00727DB0`) | `96` | `87` skill + `6` state | Shared by `cltdofunc` (`74`), `cltprgfunc1..3` (`12`), `ItemCltEffect` (`10, 96`), `States.cltactivefunc` (`85..90`); unused `65, 80, 82` (`82` = orphaned skill `285`) | [C] bounds (`0x004C66CF`, `run:2026-12-20-clt-effects-emu`), [I] full table (`data:g_CltSkillDoFuncsCount@0x00727DB0`) |
| `data:g_CltStateEventFuncs@0x00727DB4` | `0x00727DB4` | `2` (imm `< 2`) | `1` | `1` (`chillingarmor`) | Slot `1` = `fn:sub_004E3D70_CltStateEvent01ChillingArmor@0x004E3D70` | [I] (`0x004C7C6B`, `data:g_CltStateEventFuncs@0x00727DB4`) |
| `data:g_CltMissileDoFuncs@0x0072A398` | `0x0072A398` | `91` (`0x0072A34C`) | `68` | `65` | **No null check before `jmp eax`** (`0x004D2D5D`); slots `0` and `69..90` are `NULL`; unused `12, 14, 67` | [C] dispatch (`0x004D2D4A`, `run:2026-12-20-clt-effects-emu`), [I] full table (`data:g_CltMissileDoFuncsCount@0x0072A34C`) |
| `data:g_CltMissileHitFuncs@0x0072A508` | `0x0072A508` | `81` (`0x0072A504`) | `47` | `46` (`45` + `1` NULL) | Slot `11` (`desertfireball`) is `NULL` (safely skipped); row `568` `*16` (`-584`) rejected by `s16 > 0`; unused `4, 64` | [C] dispatch (`0x004D2F13`, `run:2026-12-20-clt-effects-emu`), [I] full table (`data:g_CltMissileHitFuncsCount@0x0072A504`) |

Across all four main tables, all `264` non-null entries point to distinct functions (`0` shared pointers). [I] (`data:g_CltSkillStFuncs@0x00727A90`, `data:g_CltSkillDoFuncs@0x00727BA8`, `data:g_CltMissileDoFuncs@0x0072A398`, `data:g_CltMissileHitFuncs@0x0072A508`)

#### Freezing Arrow / Glacial Spike shard tables

| Symbol | Value | Anchor | Tag |
|---|---|---|---|
| `data:g_FreezingShardDx@0x006DAFC8` | `i32[8] = {0, 1, 1, 1, 0, -1, -1, -1}` | `fn:sub_004CF640_CltMissHit14FreezingArrow@0x004CF640`, `run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals` | [C] |
| `data:g_FreezingShardDy@0x006DAFE8` | `i32[8] = {1, 1, 0, -1, -1, -1, 0, 1}` | `fn:sub_004CF640_CltMissHit14FreezingArrow@0x004CF640`, `run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals` | [C] |
| `data:g_FreezingShardPatterns@0x006DB008` | `3 × 20` B: `{4, {0,1,4,5}}`, `{4, {0,2,4,6}}`, `{3, {0,3,5}}` | `fn:sub_004CF640_CltMissHit14FreezingArrow@0x004CF640`, `run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals` | [C] |

## Algorithm

### A. Client dispatch architecture and RNG seed isolation

```mermaid
flowchart TD
  S2C4C["S2C 0x4C / 0x4D (0x00480C10)"] --> StWrap["CltSkillStartTarget / XY"]
  StWrap --> CltSt["CltSkillStart (0x004C6140)"]
  CltSt --> StTbl["g_CltSkillStFuncs (bound 70)"]
  Anim["Anim action frame"] --> CltDo["CltSkillDo (0x004C6680)"]
  S2C99["S2C 0x99 / 0x9A"] --> Trig["CltSkillTrigger (0x004CA060)"]
  Trig --> CltDo
  Prg["CltSkillPrgSingle / Finisher"] --> DoTbl["g_CltSkillDoFuncs (bound 130)"]
  StTick["CltStateCltDoTick (0x004C72F0)"] --> DoTbl
  CltDo --> DoTbl
  CltDo --> MissCreate["ClientMissileCreate (0x004CD540)"]
  S2C73["S2C 0x73 (MissileData)"] --> MissCreate
  MissCreate --> LocalAlloc["ClientUnitCreateLocal (seq 0x00711F30, flags |= 0x600000)"]
  LocalAlloc --> HashIns["ClientUnitHashInsert (0x00463A50)"]
  HashIns -->|"flags bit 21 == 1"| LocHash["g_ClientLocalUnitHash (0x007A5270)"]
  HashIns -->|"flags bit 21 == 0"| SrvHash["g_ClientServerUnitHash (0x007A5E70)"]
  MissTick["Client missile tick"] --> MDo["CltMissileDo (0x004D2C70)"]
  MDo --> MDoTbl["g_CltMissileDoFuncs (bound 91, no NULL check)"]
  MissEnd["Client missile hit / end"] --> MHit["CltMissileHit (0x004D2D70)"]
  MHit --> MHitTbl["g_CltMissileHitFuncs (bound 81, NULL checked)"]
```

- A1. **Complete RNG isolation from D2Game server seeds.** Tracing the binary-wide call graph from all `264` non-null table functions plus `11` dispatchers and creators visits `2 233` reachable functions and `97` RNG-stepping functions, reaching **`0`** functions inside the D2Game server range (`0x0052E000..0x005FE000`). Every client RNG draw steps only (a) client `caster+0x20`, (b) client `missile+0x20`, (c) client `clientRoom+0x6C`, (d) client `localPlr+0x20`, or (e) an ephemeral stack seed initialized from a deterministic value (`caster.initSeed`, `caster.guid + target.guid`, `target.x`, or `pierce_idx`). [I] (`data:g_CltSkillStFuncs@0x00727A90`, `data:g_CltSkillDoFuncs@0x00727BA8`, `data:g_CltMissileDoFuncs@0x0072A398`, `data:g_CltMissileHitFuncs@0x0072A508`, [client/0004 § 3](../../findings/client/0004-clt-skills-dispatch-and-start.md#3-binary-wide-rng-seed-isolation-audit)) Across all live `run:2026-12-20-client-visuals` skill and missile dispatches (`4` `CltSkillStart`, `19` `CltSkillDo`, `385` `CltStateCltDoTick`, `838` `CltMissileDo`, `87` `CltMissileHit`), every dispatched unit had `pGame = 0`. [C] (`fn:sub_004C6140_CltSkillStart@0x004C6140`, `fn:sub_004C6680_CltSkillDo@0x004C6680`, `fn:sub_004C72F0_CltStateCltDoTick@0x004C72F0`, `fn:sub_004D2C70_CltMissileDo@0x004D2C70`, `fn:sub_004D2D70_CltMissileHit@0x004D2D70`, `run:2026-12-20-client-visuals`)

### B. Client-local unit ID allocation, bit-21 hash partition and missile creation

```
B1. ClientUnitCreateLocal(unitType: i32, classId: i32, x: i32, y: i32, ...) → Unit*:
                                                                              [C] ID seq, wrap, flags (fn:sub_00466730_ClientUnitCreateLocal@0x00466730, data:g_ClientLocalUnitIdSeq@0x00711F30, run:2026-12-20-clt-effects-emu, run:2026-12-20-client-visuals); [I] init/register (0x004667A4..0x00466810)
  1. g_ClientLocalUnitIdSeq ← g_ClientLocalUnitIdSeq + 1                      ; u32 wrap: 0xFFFFFFFF → 0
     guid: u32 ← g_ClientLocalUnitIdSeq
  2. Allocate unit (0x00466360 for unitType = 1, else UNIT_Alloc@0x00620290).
  3. unit.flags ← unit.flags | 0x600000                                       ; bit 21 = client-local, bit 22 = client-only cosmetic
  4. Initialize via sub_00465FD0_UnitInit (seeds unit+0x20 from clientRoom+0x6C)
     and register via fn:sub_00465F20_ClientUnitRegister@0x00465F20 → B2.

B2. ClientUnitHashInsert(unit: Unit*) → i32:                                  [C] (fn:sub_00463A50_ClientUnitHashInsert@0x00463A50, data:g_ClientLocalUnitHash@0x007A5270, data:g_ClientServerUnitHash@0x007A5E70, run:2026-12-20-clt-effects-emu, run:2026-12-20-client-visuals)
  1. tbl ← ((unit.flags >> 21) & 1) ≠ 0 ? g_ClientLocalUnitHash : g_ClientServerUnitHash
  2. head ← &tbl[unit.type][unit.guid & 0x7F]                                 ; 6 types × 128 buckets × 4 B = 0xC00 B
  3. Search chain via unit+0xE4 (ClientUnitHashLookup): if unit.guid already present, return 0.
  4. Insert unit into chain in strictly descending unit.guid order; return 1.
```

- B3. **Owner lookup and removal mirror bit 21.** `fn:sub_004639D0_ClientUnitFindOwner@0x004639D0` looks up `ownerType = 3` (missiles) in `g_ClientLocalUnitHash[3]` (`0x007A5870`) and all other owner types in `g_ClientServerUnitHash` (`0x007A5E70`). On missile destruction (`fn:sub_004D2D70_CltMissileHit@0x004D2D70` / `fn:sub_004CD390_ClientMissileDestroy@0x004CD390`), `(unit.flags >> 21) & 1 ≠ 0` routes to `fn:sub_00465F00_ClientUnitRemoveLocal@0x00465F00` (`868/868` live local missile removals, `0` server removals) and `0` routes to `fn:sub_00465EE0_ClientUnitRemoveServer@0x00465EE0`. [C] local removal split (`fn:sub_004D2D70_CltMissileHit@0x004D2D70`, `fn:sub_00465F00_ClientUnitRemoveLocal@0x00465F00`, `run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`), [I] owner lookup & destroy helper (`fn:sub_004639D0_ClientUnitFindOwner@0x004639D0`, `fn:sub_004CD390_ClientMissileDestroy@0x004CD390`)
- B4. **Master client missile creation (`fn:sub_004CD540_ClientMissileCreate@0x004CD540`), pierce prediction and light flicker.**
  1. Calls `B1` (`0x00466730`), attaches owner (`+0x94/+0x98`, `flagsEx |= 0x400`), skill/level (`missileData+0x0A/+0x0C`), and lifetime `LevRange × level + Range` (or caller override).
  2. Velocity is `((VelLev × level) ÷ 8 + Vel) << 8`, scaled by Slow Missiles (state `87` stat `161`) if `CanSlow`, then multiplied by **`75 ÷ 100`** (`0x004CD7BC`, matching the server `× 75 ÷ 100` factor).
  3. Calls `fn:sub_004CD420_ClientMissilePierceInit@0x004CD420`: if `tbl:Missiles.txt:Pierce` (`+0x04` bit 2) is set and owner is a player or monster, sums caster stats `166` (`skill_pierce`) and `156` (`item_pierce`), initializes an **ephemeral stack seed** via `RNG_SeedInit(&localSeed, baseStat328)` (where stat `328` `pierce_idx` is forced to `0` for remote players at `0x004CD4B1`), rolls up to `4` times (`RNG_Range(&localSeed, 100) < chance`), and stores the predicted count in missile stat `328` without mutating any unit or game seed. On hit, `fn:sub_004CD310_ClientMissilePierceConsume@0x004CD310` decrements missile stat `328` and suppresses local destroy while `> 0`.
  4. Attaches light (`Light`, `Red`, `Green`, `Blue`), starts `TravelSound`, and if creation flag `0x2000` is set draws `RNG_Range(&missile.seed, 64)` for a random initial direction. (`S2C 0x73` `sub_0045E6D0_CltPkt73MissileData` additionally draws `RNG_RangeB(&missile.seed, maxFrameFp >> 8)` to randomize start frame.) [I] (`fn:sub_004CD540_ClientMissileCreate@0x004CD540`, `fn:sub_004CD420_ClientMissilePierceInit@0x004CD420`, `fn:sub_004CD310_ClientMissilePierceConsume@0x004CD310`, `0x004CD7BC`, `0x004CD4B1`)
  5. **`fn:sub_004CD1C0_ClientMissileFlicker@0x004CD1C0`:** whenever `missile.light ≠ NULL`, `rec.Flicker > 0`, and `(missile.frameFp & 0x300) = 0` (every 4th animation frame), updates light target radius via `LightSetTargetRadius(missile.light, rec.Light + RNG_RangeB(&missile.seed, rec.Flicker))` (`16/16` emulated; mask `0x100` mutation fails `1`). [C] up to `LightSetTargetRadius` (`fn:sub_004CD1C0_ClientMissileFlicker@0x004CD1C0`, `run:2026-12-20-clt-effects-emu`)

### C. Skill and missile dispatchers (`CltSkillStart`, `CltSkillDo`, `CltMissileDo`, `CltMissileHit`)

```
C1. CltSkillStart(caster: Unit*, skillId: i32, level: i32, ...) → i32:        [C] dispatch (fn:sub_004C6140_CltSkillStart@0x004C6140, run:2026-12-20-client-visuals); [I] LOS/town/sounds (0x004C6140..0x004C646B)
  1. Validate 0 ≤ skillId < SkillsCount.
  2. If LineOfSight (+0x18F) ∈ 1..5: run collision line test (0x00645950); any other non-zero value rejects.
  3. Check town legality (InTown +0x05 bit 0); set animation mode/sequence (0x004C58A0); clear prior skill state.
  4. stIdx: i32 ← (i16) Skills[skillId].cltstfunc                             ; +0xF2
     if 0 ≤ stIdx < g_CltSkillStFuncsCount (70) and g_CltSkillStFuncs[stIdx] ≠ NULL:
       ok ← g_CltSkillStFuncs[stIdx](caster, skillId, level)
       if ok = 0: clear used skill (0x00620210); if stsuccessonly (+0x05 bit 4), return 0.
  5. Play stsound (or ItemCastSound if itemGuid ≠ -1), optional weaponsnd, stsoundclass;
     spawn castoverlay (or ItemCastOverlay) mode 2; attach pre-cast light from cltmissile (0x004C5680).

C2. CltSkillDo(caster: Unit*, skillId: i32, level: i32, isItemCast: i32) → i32:
                                                                              [C] bounds & ItemCltEffect override (fn:sub_004C6680_CltSkillDo@0x004C6680, run:2026-12-20-clt-effects-emu, run:2026-12-20-client-visuals); [I] cltmissile/sounds/delay (0x004C6680..0x004C6920)
  1. if skillId < 0 or skillId ≥ SkillsCount: return 0
  2. doIdx: i32 ← (i16) Skills[skillId].cltdofunc                             ; +0xF4
     if doIdx < 0 or doIdx ≥ g_CltSkillDoFuncsCount (130): return 0           ; 0x004C66C0..0x004C66D5
  3. if (i16) Skills[skillId].cltmissile > 0:                                 ; +0xE8
       spawn via ClientMissileCreateLob (if lob +0x04 bit 1) else CltSkillCreateMissile
       caster.flags ← caster.flags | 0x40
  4. itemEff: i32 ← (i16) Skills[skillId].ItemCltEffect                       ; +0x16C
     idx: i32 ← (isItemCast ≠ 0 and itemEff > 1) ? itemEff : doIdx            ; strict > 1 (not >= 1!)
  5. if 0 ≤ idx < 130 and g_CltSkillDoFuncs[idx] ≠ NULL:
       g_CltSkillDoFuncs[idx](caster, skillId, level)
     else:
       caster.flags ← caster.flags | 0x40
  6. Clear pre-cast light (0x00643A00); play dosound, tgtsound; spawn tgtoverlay mode 2;
     apply local-player cast delay when EvalCalc(rec.delay) > 0.

C3. CltSkillPrgSingle / CltSkillPrgFinisher:                                  [I] (fn:sub_004C6930_CltSkillPrgSingle@0x004C6930, fn:sub_004C6AC0_CltSkillPrgFinisher@0x004C6AC0, 0x004C6C1B..0x004C6C4C)
  1. CltSkillPrgSingle dispatches cltprgfunc1 (+0xF6) through g_CltSkillDoFuncs (< 130).
  2. CltSkillPrgFinisher releases Assassin progressive charges cltprgfunc1..3 (+0xF6..+0xFA):
     when prgstack (+0x04 bit 7) is set, the loop i = 0 ..< charges − 1 checks
     g_CltSkillDoFuncs[idx] ≠ NULL WITHOUT checking idx < 130 (0x004C6C1B);
     the final charge cltprgfunc[charges − 1] runs the full [0, 130) check plus cltmissile, sounds and overlays.

C4. CltMissileDo(missile: Unit*) → i32:                                       [C] (fn:sub_004D2C70_CltMissileDo@0x004D2C70, run:2026-12-20-clt-effects-emu, run:2026-12-20-client-visuals)
  1. ClientMissileFlicker(missile)
  2. if missile is in town and (Missiles[classId].flags & Town) = 0:          ; +0x05 bit 2
       CltMissileHit(missile, NULL); return 1                                 ; expire immediately in town
  3. id: i32 ← (i16) Missiles[classId].pCltDoFunc                             ; +0x08
  4. if id ≤ 0 or id ≥ g_CltMissileDoFuncsCount (91): return 0
  5. tail-jump g_CltMissileDoFuncs[id](missile)                               ; jmp eax (0x004D2D5D) — NO NULL CHECK!

C5. CltMissileHit(missile: Unit*, hitUnit: Unit*) → i32:                      [C] dispatch & bit-21 remove (fn:sub_004D2D70_CltMissileHit@0x004D2D70, run:2026-12-20-clt-effects-emu, run:2026-12-20-client-visuals); [I] NextHit/pierce/sound (0x004D2D70..0x004D2FA0)
  1. Check NextHit (state 86) and ClientMissilePierceConsume (suppresses destroy if pierce count > 0).
  2. id: i32 ← (i16) Missiles[classId].pCltHitFunc                            ; +0x0A (row 568 '*16' = -584 rejected)
  3. if 0 < id < g_CltMissileHitFuncsCount (81) and g_CltMissileHitFuncs[id] ≠ NULL:
       g_CltMissileHitFuncs[id](missile, hitUnit)                             ; desertfireball id = 11 is NULL → skipped
  4. Play HitSound, spawn ExplosionMissile if configured, and remove missile via:
     ((missile.flags >> 21) & 1 ≠ 0) ? ClientUnitRemoveLocal(missile) : ClientUnitRemoveServer(missile)
```

### D. Emulated and live-verified representative handlers (`st[7]`, `mhit[1, 14, 19]`)

```
D1. CltSkillSt07Cloak(caster: Unit*, skillId: i32, level: i32) → i32:         [C] (fn:sub_004F23E0_CltSkillSt07Cloak@0x004F23E0, run:2026-12-20-clt-effects-emu)
  1. stateId: i32 ← Skills[skillId].aurastate                                 ; +0x80
  2. if UNIT_HasState(caster, stateId) ≠ 0: return 0                          ; refuse if already active
  3. return 1

D2. CltMissHit01Explode(missile: Unit*, hitUnit: Unit*):                      [C] hardcoded 0x109 live (fn:sub_004CF250_CltMissHit01Explode@0x004CF250, run:2026-12-20-client-visuals); [I] table value ignored (0x004CF250)
  1. if (i16) Missiles[missile.classId].CltHitSubMissile1 < 0: return         ; +0x2C gate only
  2. Spawn radial burst via 0x004CEF50 using HARDCODED missile ID 0x109 (265 fireexplosion2) and cHitPar2.

D3. CltMissHit14FreezingArrow(missile: Unit*, hitUnit: Unit*):                [C] (fn:sub_004CF640_CltMissHit14FreezingArrow@0x004CF640, data:g_FreezingShardPatterns@0x006DB008, run:2026-12-20-clt-effects-emu, run:2026-12-20-client-visuals)
  1. if CltHitSubMissile1 ≥ 0: spawn CltHitSubMissile1 at impact.
  2. if CltHitSubMissile2 < 0: return
  3. seed1 ← LCG_Step(&missile.seed); pat: u32 ← (u32) seed1 mod 3            ; draw#1 (client missile+0x20, inline LCG)
  4. seed2 ← LCG_Step(&missile.seed); rot: u32 ← (u32) seed2 & 7              ; draw#2 (client missile+0x20, inline LCG)
  5. Let count, dirs[] ← g_FreezingShardPatterns[pat]                         ; 4, 4, or 3 shards
  6. For k in 0 ..< count:
       d ← (dirs[k] + rot) & 7
       spawn CltHitSubMissile2 at (x + g_FreezingShardDx[d], y + g_FreezingShardDy[d])

D4. CltMissHit19Blizzard(missile: Unit*, hitUnit: Unit*):                     [C] (fn:sub_004CFC80_CltMissHit19Blizzard@0x004CFC80, run:2026-12-20-clt-effects-emu, run:2026-12-20-client-visuals)
  1. sub1: i32 ← (i16) rec.CltHitSubMissile1; sub2: i32 ← (i16) rec.CltHitSubMissile2
  2. if sub1 < 0: return
  3. if sub2 > sub1:
       pick: i32 ← sub1 + RNG_RangeB(&missile.seed, sub2 − sub1 + 1)          ; draw#1 (client missile+0x20, inclusive upper!)
     else:
       pick ← sub1
  4. ClientMissileCreateSub(missile, pick, ...)
```

### E. Complete `g_CltSkillStFuncs` catalogue (`51` stock + `3` unused)

All `53` non-null slots of `data:g_CltSkillStFuncs@0x00727A90` plus stock OOB `id = 82` (`[I]` except `st[7]` I/O map `[C]` under `run:2026-12-20-clt-effects-emu`, and live dispatch of `st[31, 39, 48]` under `run:2026-12-20-client-visuals`). No `cltstfunc` steps any server seed; only `st[42]` (`Mosquito`) steps RNG directly (on a stack seed initialized from `caster.guid + target.guid`).

- **Family A — Melee, weapon/ammo and multi-hit gates (`st[1, 2, 4, 6, 9, 11, 12, 13, 14, 27, 53]`):** `st[1, 2, 11, 12]` validate melee/thrown/ranged weapon via `0x004C54F0`; `st[4]` sets off-hand swing; `st[9, 27]` attach temporary attack-rate stat `68` (`0x004C7BE0`; `st[27]` uses `cltcalc1`); `st[6, 13, 14, 53]` evaluate `calc1` (`+ calc3` in `st[13]`) and store hit/target queues (`0x004C5EB0`, `0x004C7BD0`). [I] (`0x004C5F30`, `0x004C5F70`, `0x004C6020`, `0x004F20C0`, `0x004F26D0`, `0x004F4140..0x004F4450`, `0x004C7CF0`)
- **Family B — Target, corpse, state and open-cell gates (`st[3, 5, 7, 17, 20, 21, 22, 23, 24, 26, 28, 39, 50, 51]`):** `st[3]` verifies caster's own pet; `st[5]` validates target unit & room; `st[7]` checks `!HasState(aurastate)` (`D1`); `st[17, 22]` check open cell & room (`sub_00463740_RoomAtSubtile`); `st[20, 21, 26, 28, 39, 50, 51]` verify corpse (or monster for `st[39]`) target; `st[23]` verifies metallic item; `st[24]` verifies revivable corpse and spawns `cltmissilea..c`. [I] (`0x004C5FA0`, `0x004F2010`, `0x004E39A0`, `0x004F3870..0x004F4000`, `0x004C7C90`, `0x004C7EE0`, `0x004E1740`, `0x004F0C20`, `0x004F0DD0`)
- **Family C — Movement, leap, burrow, shapeshift and teleport (`st[25, 29, 30, 31, 32, 33, 35, 36, 37, 38, 41, 45, 48]`):** `st[25, 29, 30, 31]` set up Charge / Leap / Leap Attack / Whirlwind paths, `COLL_PatternMark`, and `dosound`; `st[32, 33, 35, 36, 37, 38, 41]` handle Maggot/Nest/Swarm/Submerge/Emerge/DiabRun collision & draw flags; `st[45]` spawns `cltoverlaya`/`cltoverlayb` by `aurastate`; `st[48]` spawns departure `cltmissilea`. [I] (`0x004C9B40`, `0x004C83C0`, `0x004C8D90`, `0x004C9120`, `0x004E0A40..0x004E1E30`, `0x004F1640`, `0x004F0350`)
- **Family D — Channeled streams, pre-cast visuals and boss starts (`st[8, 15, 18, 19, 34, 40, 42, 44, 46, 47, 49, 52]`):** `st[8]` primes Blade Fury wind-up; `st[15]` spawns `prgoverlay` + `prgsound`; `st[18, 19]` spawn `cltmissilec`; `st[34]` saves aim vector; `st[40, 52]` evaluate beam duration (`cltcalc1` / `calc2`); `st[42]` draws `RNG_RangeB` on stack seed (`caster.guid + target.guid`); `st[44, 47]` set up Z-height falling/arcing missiles; `st[46]` plays `prgsound` + spawns `cltmissile`; `st[49]` spawns `cltmissilea`/`b` (`cltcalc1`). [I] (`0x004F2590`, `0x004E3060`, `0x004F34D0`, `0x004F3810`, `0x004E0C90`, `0x004E18F0`, `0x004E2320`, `0x004E27C0`, `0x004F0160`, `0x004F01F0`, `0x004F0650`, `0x004F0AB0`)
- **Family E — Unused slots (`st[10, 16, 43]`) and OOB `id = 82`:** `st[10]` (`0x004F2870`), `st[16]` (`0x004E3350`), `st[43]` (`0x004E24D0`) have no stock caller; stock skill `285` (`Baal Corpse Explode`) sets `cltstfunc = 82 ≥ 70` and is skipped at `0x004C6450`. [I] (`0x004F2870`, `0x004E3350`, `0x004E24D0`, `0x004C6450`)

| ID | Function | Stock skills (`Skills.txt`) | Key cols / RNG | Tag |
|---:|---|---|---|---|
| 1 | `fn:sub_004C5F30_CltSkillSt01Attack@0x004C5F30` | `Attack` | weapon (`0x004C54F0`); no RNG | [I] |
| 2 | `fn:sub_004C5F70_CltSkillSt02Throw@0x004C5F70` | `Throw`, `Left Hand Throw` | throw weapon; no RNG | [I] |
| 3 | `fn:sub_004C5FA0_CltSkillSt03Unsummon@0x004C5FA0` | `Unsummon` | pet owner check; no RNG | [I] |
| 4 | `fn:sub_004C6020_CltSkillSt04LeftSwing@0x004C6020` | `Left Hand Swing` | off-hand flag; no RNG | [I] |
| 5 | `fn:sub_004F2010_CltSkillSt05PsychicFlight@0x004F2010` | `Psychic Hammer`, `Dragon Flight` | target + room check; no RNG | [I] |
| 6 | `fn:sub_004F20C0_CltSkillSt06DragonTalon@0x004F20C0` | `Dragon Talon` | `calc1` kick count; no RNG | [I] |
| 7 | `fn:sub_004F23E0_CltSkillSt07Cloak@0x004F23E0` | `Cloak of Shadows` | `aurastate` gate (`run:2026-12-20-clt-effects-emu`); no RNG | [C] |
| 8 | `fn:sub_004F2590_CltSkillSt08BladeFury@0x004F2590` | `Blade Fury` | wind-up state; no RNG | [I] |
| 9 | `fn:sub_004F26D0_CltSkillSt09DragonTail@0x004F26D0` | `Dragon Tail` | stat `68` rate; no RNG | [I] |
| 10 | `fn:sub_004F2870_CltSkillSt10Unused@0x004F2870` | *(unused)* | target check; no RNG | [I] |
| 11 | `fn:sub_004F4140_CltSkillSt11RangedAmmo@0x004F4140` | `Fire Arrow`, `Cold Arrow`, `Multiple Shot` (+16 ama) | ranged ammo; no RNG | [I] |
| 12 | `fn:sub_004F4150_CltSkillSt12Jab@0x004F4150` | `Jab` | melee weapon; no RNG | [I] |
| 13 | `fn:sub_004F4170_CltSkillSt13Strafe@0x004F4170` | `Strafe` | `calc1`, `calc3`, ammo; no RNG | [I] |
| 14 | `fn:sub_004F42E0_CltSkillSt14Fend@0x004F42E0` | `Fend` | `calc1`, target list; no RNG | [I] |
| 15 | `fn:sub_004E3060_CltSkillSt15Inferno@0x004E3060` | `Inferno`, `Arctic Blast` | `prgoverlay`, `prgsound`; no RNG | [I] |
| 16 | `fn:sub_004E3350_CltSkillSt16Unused@0x004E3350` | *(unused)* | target/room gate; no RNG | [I] |
| 17 | `fn:sub_004E39A0_CltSkillSt17Hydra@0x004E39A0` | `Hydra` | cell/room check; no RNG | [I] |
| 18 | `fn:sub_004F34D0_CltSkillSt18Curse@0x004F34D0` | `Amplify Damage`, `Dim Vision`, `Weaken` (+10 curses) | `cltmissilec`; no RNG | [I] |
| 19 | `fn:sub_004F3810_CltSkillSt19BoneCast@0x004F3810` | `Teeth`, `Bone Spear` | `cltmissilec`; no RNG | [I] |
| 20 | `fn:sub_004F3870_CltSkillSt20RaiseSkel@0x004F3870` | `Raise Skeleton`, `Raise Skeletal Mage` | corpse target check; no RNG | [I] |
| 21 | `fn:sub_004F39A0_CltSkillSt21CorpseExpl@0x004F39A0` | `Corpse Explosion`, `Poison Explosion`, `NihlathakCorpseExplosion` | corpse target check; no RNG | [I] |
| 22 | `fn:sub_004F3EB0_CltSkillSt22BoneWall@0x004F3EB0` | `Bone Wall`, `Bone Prison` | cell/room check; no RNG | [I] |
| 23 | `fn:sub_004F3F50_CltSkillSt23IronGolem@0x004F3F50` | `IronGolem` | metal item target; no RNG | [I] |
| 24 | `fn:sub_004F4000_CltSkillSt24Revive@0x004F4000` | `Revive` | `cltmissilea..c`; no direct RNG | [I] |
| 25 | `fn:sub_004C9B40_CltSkillSt25Charge@0x004C9B40` | `Charge`, `SerpentCharge` | `dosound a`, charge path; no RNG | [I] |
| 26 | `fn:sub_004C7C90_CltSkillSt26CorpseBarb@0x004C7C90` | `Find Potion`, `Grim Ward` | corpse target check; no RNG | [I] |
| 27 | `fn:sub_004C7CF0_CltSkillSt27DoubleSwing@0x004C7CF0` | `Double Swing` | `cltcalc1` → stat `68`; no RNG | [I] |
| 28 | `fn:sub_004C7EE0_CltSkillSt28FindItem@0x004C7EE0` | `Find Item` | corpse target check; no RNG | [I] |
| 29 | `fn:sub_004C83C0_CltSkillSt29Leap@0x004C83C0` | `Leap` | `COLL_PatternMark`, leap arc; no RNG | [I] |
| 30 | `fn:sub_004C8D90_CltSkillSt30LeapAttack@0x004C8D90` | `Leap Attack` | `COLL_PatternMark`, leap target; no RNG | [I] |
| 31 | `fn:sub_004C9120_CltSkillSt31Whirlwind@0x004C9120` | `Whirlwind` | `dosound`, `COLL_PatternMark`; no RNG | [I] |
| 32 | `fn:sub_004E0A40_CltSkillSt32MagottUp@0x004E0A40` | `MagottUp` | `cltmissilea`, `COLL_PatternMark`; no direct RNG | [I] |
| 33 | `fn:sub_004E0BD0_CltSkillSt33MagottDown@0x004E0BD0` | `MagottDown` | `COLL_PatternUnmark`; no RNG | [I] |
| 34 | `fn:sub_004E0C90_CltSkillSt34AndarialSpray@0x004E0C90` | `AndrialSpray` | aim vector save; no RNG | [I] |
| 35 | `fn:sub_004E0EB0_CltSkillSt35SwarmMove@0x004E0EB0` | `Swarm Move` | swarm path init; no RNG | [I] |
| 36 | `fn:sub_004E0FD0_CltSkillSt36NestSpawn@0x004E0FD0` | `Nest`, `EvilHutSpawner` | `COLL_PatternMark`; no RNG | [I] |
| 37 | `fn:sub_004E12D0_CltSkillSt37Submerge@0x004E12D0` | `Submerge` | submerge draw flag; no RNG | [I] |
| 38 | `fn:sub_004E1720_CltSkillSt38Emerge@0x004E1720` | `Emerge`, `Self-resurrect` | emerge draw flag; no RNG | [I] |
| 39 | `fn:sub_004E1740_CltSkillSt39Resurrect@0x004E1740` | `Resurrect`, `Resurrect2` | target check; no RNG | [I] |
| 40 | `fn:sub_004E18F0_CltSkillSt40DiabLight@0x004E18F0` | `DiabLight` | `cltcalc1` beam frame count; no RNG | [I] |
| 41 | `fn:sub_004E1E30_CltSkillSt41DiabRun@0x004E1E30` | `DiabRun` | dash path init; no RNG | [I] |
| 42 | `fn:sub_004E2320_CltSkillSt42Mosquito@0x004E2320` | `Mosquito` | `calc1`, `calc2`; `RNG_RangeB` on stack seed (`caster+target guid`) | [I] |
| 43 | `fn:sub_004E24D0_CltSkillSt43Unused@0x004E24D0` | *(unused)* | `cltmissilea`; no RNG | [I] |
| 44 | `fn:sub_004E27C0_CltSkillSt44HellMeteor@0x004E27C0` | `HellMeteor` | falling meteor Z-setup; no direct RNG | [I] |
| 45 | `fn:sub_004F1640_CltSkillSt45Shapeshift@0x004F1640` | `Wearwolf`, `Wearbear`, `Delerium Change` | `aurastate`, `cltoverlaya`, `cltoverlayb`; no RNG | [I] |
| 46 | `fn:sub_004F0160_CltSkillSt46BaalTaunt@0x004F0160` | `Baal Taunt` | `prgsound`, `cltmissile`; no RNG | [I] |
| 47 | `fn:sub_004F01F0_CltSkillSt47Catapult@0x004F01F0` | `Catapult Charged/Spike/Blizzard/Plague/Meteor` (5) | `cltcalc1` Z-height; no direct RNG | [I] |
| 48 | `fn:sub_004F0350_CltSkillSt48Teleport2@0x004F0350` | `Teleport 2`, `Baal Teleport`, `Imp Teleport`, `Baal Clone Teleport` | `cltmissilea` departure burst; no direct RNG | [I] |
| 49 | `fn:sub_004F0650_CltSkillSt49Vines@0x004F0650` | `Vine Attack`, `CorpseCycler`, `VineCycler` | `cltmissilea`, `cltmissileb`, `cltcalc1`; no direct RNG | [I] |
| 50 | `fn:sub_004F0C20_CltSkillSt50MonDeathSentry@0x004F0C20` | `mon death sentry` | corpse target check; no RNG | [I] |
| 51 | `fn:sub_004F0DD0_CltSkillSt51FenrisRage@0x004F0DD0` | `fenris rage` | corpse target check; no RNG | [I] |
| 52 | `fn:sub_004F0AB0_CltSkillSt52MonInfernoSentry@0x004F0AB0` | `mon inferno sentry` | `calc2` duration; no RNG | [I] |
| 53 | `fn:sub_004F4450_CltSkillSt53ZealFury@0x004F4450` | `Zeal`, `Fury` | `calc1`, target list; no RNG | [I] |
| *(82)* | *(OOB `≥ 70`, skipped at `0x004C6450`)* | `Baal Corpse Explode` (`id = 285`) | OOB quirk; see orphaned `do[82]` in § F | [I] |

### F. Complete `g_CltSkillDoFuncs` and `g_CltStateEventFuncs` catalogue (`96 + 1` entries)

Covers all `74` `cltdofunc`, `12` `cltprgfunc1..3`, `2` `ItemCltEffect` (`10`, `96`), `6` `States.cltactivefunc` (`85..90`), `3` unused (`65`, `80`, `82`), and `1` `States.clteventfunc` (`0x004E3D70`). All internal handler bodies are `[I]`; live dispatch of `do[25, 26, 28, 29, 45, 74]` (`19/19`) and `do[87]` (`385/385`) on `pGame = 0` client units is `[C]` (`run:2026-12-20-client-visuals`).

- **Melee, throw and movement finishers (`do[1, 2, 4, 16, 20, 21, 34, 37, 39, 42..45]`):** `do[1, 2, 16, 39, 42]` deliver melee/throw hits and sounds; `do[4, 20, 21]` step multi-hit sequences; `do[34]` (`Sacrifice`) draws two `RNG_Range(&caster.seed, ...)` offsets (`cltcalc1`) for blood splatters; `do[37, 43, 44, 45]` advance Charge / Leap / Leap Attack / Whirlwind motion, collision unmark and looping sound stop. [I] (`0x004C6030..0x004C9DB0`, `0x004F2160`, `0x004F4590..0x004F4C20`)
- **Assassin Martial Arts, Traps and progressive releases (`do[3, 5..15, 70, 83]`):** direct casts `do[3, 5..8, 70]` plus `cltprgfunc1..3` releases `do[9..15, 83]` (`do[10]` is shared with `ItemCltEffect = 10` for `Frost Nova`/`Nova`, calling `0x004C70D0` 64-spoke nova). [I] (`0x004F2060..0x004F3430`, `0x004EFCF0`)
- **Amazon, Necromancer, Paladin, Barbarian (`do[17..19, 22, 30..33, 35, 36, 38, 40, 41]`):** fan/homing/chain projectiles (`do[17..19, 22]`), curses & corpse skills (`do[30..33]`), Blessed Hammer / Fist of the Heavens / Find Potion / Find Item / Grim Ward (`do[35, 36, 38, 40, 41]`). [I] (`0x004F4610..0x004F4D90`, `0x004F3530..0x004F3E50`, `0x004C95E0`, `0x004C96D0`, `0x004C7CB0..0x004C7F50`)
- **Sorceress, Druid and shared elemental (`do[23..29, 67..69, 84, 91..93, 96]`):** `do[25]` (`14` skills) calls `0x004C70D0` (`64`-spoke nova): when `missileId = 0xB0` (`176` `diabfire`), it **XORs flag `0x4000` (suppress light) on every alternate spoke**, and when `cltmissileb ≠ −1` in `0x004C7000`, each spoke steps an inline LCG on `caster+0x20` (`mod 6 = 0`) to substitute `cltmissileb`. `do[96]` is item-proc `Chain Lightning` starting from target unit. [I] (`0x004E2F40..0x004E3C50`, `0x004C70D0`, `0x004C7000`, `0x004F1120`, `0x004F1850..0x004F1F20`)
- **Monster & Act-Boss casts (`do[46..64, 66, 71..79, 81, 94, 95]`):** mode/burrow/stomp (`do[75]` calls `ClientScreenShake`) and streams/sprays (`do[54, 71]` step inline LCG on `caster+0x20`). [I] (`0x004E0A30..0x004E2C20`, `0x004EFDF0..0x004F1370`)
- **`States.cltactivefunc` (`do[85..90]`) & `States.clteventfunc` (`ev[1]`):** ticked per frame by `CltStateCltDoTick` (`do[86, 87, 89]` step `caster+0x20`); `ev[1]` (`0x004E3D70`) fires on missile hit under `chillingarmor`. [I] (`0x004CA030`, `0x004C97C0`, `0x004E3EB0`, `0x004F0EF0`, `0x004F0F30`, `0x004F1C80`, `0x004E3D70`)
- **Unused/orphaned (`do[65, 80, 82]`):** `do[82]` (`0x004F1430`) hardcodes skill `285` (`Baal Corpse Explode`, `285 × 0x23C = 0x27CCC`) and steps an inline LCG on `caster+0x20`, proving row `285` put `82` in `cltstfunc` by mistake. [I] (`0x004E26C0`, `0x004F11D0`, `0x004F1430`)

| ID | Function | Stock callers (`Skills.txt` / `States.txt`) | Key cols / RNG seed | Tag |
|---:|---|---|---|---|
| 1 | `fn:sub_004C6030_CltSkillDo01Attack@0x004C6030` | `Attack`, `Left Hand Swing` | melee delivery (`0x004E4050`); no RNG | [I] |
| 2 | `fn:sub_004C60A0_CltSkillDo02Throw@0x004C60A0` | `Throw`, `Left Hand Throw` | weapon missile (`0x004CDC30`); no RNG | [I] |
| 3 | `fn:sub_004F2060_CltSkillDo03PsychicHammer@0x004F2060` | `Psychic Hammer` | target/room visual; no RNG | [I] |
| 4 | `fn:sub_004F2160_CltSkillDo04DragonTalon@0x004F2160` | `Dragon Talon` | anim rate scale (`0x004C76D0`); no RNG | [I] |
| 5 | `fn:sub_004F2340_CltSkillDo05ShockField@0x004F2340` | `Shock Field` | `cltmissilea` lob (`0x004F2260`); no direct RNG | [I] |
| 6 | `fn:sub_004F25A0_CltSkillDo06BladeFury@0x004F25A0` | `Blade Fury` | `cltmissilea` + Z-height; no direct RNG | [I] |
| 7 | `fn:sub_004F2720_CltSkillDo07DragonTail@0x004F2720` | `Dragon Tail` | `cltmissilea` at target; no direct RNG | [I] |
| 8 | `fn:sub_004F2790_CltSkillDo08MindBlast@0x004F2790` | `Mind Blast` | `cltmissilea`, `cltmissileb`; no direct RNG | [I] |
| 9 | `fn:sub_004F29F0_CltSkillDo09ElemCharge@0x004F29F0` | `Fists of Fire[p2,p3]`, `Blades of Ice[p2,p3]` | charge-indexed missile at target; no direct RNG | [I] |
| 10 | `fn:sub_004F2E90_CltSkillDo10TargetNova@0x004F2E90` | `Claws of Thunder[p2]`, `ItemCltEffect`: `Frost Nova`, `Nova` | 64-spoke nova (`0x004C70D0`); no direct RNG | [I] |
| 11 | `fn:sub_004F2F20_CltSkillDo11ClawsBolts@0x004F2F20` | `Claws of Thunder[p3]` | 8-way `cltmissileb` burst; no direct RNG | [I] |
| 12 | `fn:sub_004F30A0_CltSkillDo12TigerStrike@0x004F30A0` | `Tiger Strike[p1..p3]` | `aurastate`, overlay + sound; no RNG | [I] |
| 13 | `fn:sub_004F31A0_CltSkillDo13CobraStrike@0x004F31A0` | `Cobra Strike[p1..p3]` | `aurastate`, overlay + sound; no RNG | [I] |
| 14 | `fn:sub_004F33B0_CltSkillDo14RoyalMeteor@0x004F33B0` | `Royal Strike[p1]` | `cltmissilea` meteor center; no direct RNG | [I] |
| 15 | `fn:sub_004F3430_CltSkillDo15RoyalChaosIce@0x004F3430` | `Royal Strike[p3]` | 16-way `cltmissilec` (`0x004F3290`); no direct RNG | [I] |
| 16 | `fn:sub_004F4590_CltSkillDo16Jab@0x004F4590` | `Jab` | `dosound a`, `dosound b`; no RNG | [I] |
| 17 | `fn:sub_004F4610_CltSkillDo17MultiShotFan@0x004F4610` | `Multiple Shot`, `Teeth`, `PrimePoisonball`, `BaalNova` | `cltmissilea/b`, `calc1`, `calc2`; no direct RNG | [I] |
| 18 | `fn:sub_004F47B0_CltSkillDo18GuidedMissile@0x004F47B0` | `Guided Arrow`, `Bone Spirit`, `MonBoneSpirit` | homing `cltmissilea`; no direct RNG | [I] |
| 19 | `fn:sub_004F48F0_CltSkillDo19ChargedStrike@0x004F48F0` | `Charged Strike` | `calc1`, radial bolts; no direct RNG | [I] |
| 20 | `fn:sub_004F4A30_CltSkillDo20Strafe@0x004F4A30` | `Strafe` | `cltmissilea`, `cltmissileb`, target GUIDs; no direct RNG | [I] |
| 21 | `fn:sub_004F4C20_CltSkillDo21MultiMelee@0x004F4C20` | `Fend`, `Zeal`, `Fury` | queued target GUIDs + hit sound; no RNG | [I] |
| 22 | `fn:sub_004F4D90_CltSkillDo22LightStrike@0x004F4D90` | `Lightning Strike` | `calc1`, `calc2`, chain bolt; no direct RNG | [I] |
| 23 | `fn:sub_004E2F40_CltSkillDo23ChargedBolt@0x004E2F40` | `Charged Bolt`, `PrimeBolt`, `BoltSentry`, `TrapNova` | `calc1` bolt count; no direct RNG | [I] |
| 24 | `fn:sub_004E3330_CltSkillDo24Inferno@0x004E3330` | `Inferno`, `Arctic Blast` | stream emitter (`0x004E31C0`); no direct RNG | [I] |
| 25 | `fn:sub_004E34E0_CltSkillDo25SelfNova@0x004E34E0` | `Frost Nova`, `Nova`, `Poison Nova`, `DiabFire` (+10) | `cltcalc1`, `0x004C70D0` (`0xB0` light toggle); `caster+0x20` if `cltmissileb` | [I] |
| 26 | `fn:sub_004E3590_CltSkillDo26FireWall@0x004E3590` | `Fire Wall`, `VampireFirewall`, `PrimeFirewall`, `Immolation` | `cltmissilea`, cell check (`0x004C7B20`); no direct RNG | [I] |
| 27 | `fn:sub_004E3720_CltSkillDo27ChainLight@0x004E3720` | `Chain Lightning` | `calc1` bounces; no direct RNG | [I] |
| 28 | `fn:sub_004E3910_CltSkillDo28MeteorBliz@0x004E3910` | `Meteor`, `Blizzard`, `VampireMeteor`, `MonBlizzard`, `CatapultBlizzard` | `cltmissilea` at cell (`0x004C7B20`); no direct RNG | [I] |
| 29 | `fn:sub_004E3A30_CltSkillDo29FrozenOrb@0x004E3A30` | `Frozen Orb` | `cltmissilea` orb; no direct RNG | [I] |
| 30 | `fn:sub_004F3530_CltSkillDo30Curse@0x004F3530` | `Amplify Damage`, `Dim Vision`, `Weaken` (+10 curses) | `cltmissilea` + light radius; no direct RNG | [I] |
| 31 | `fn:sub_004F38D0_CltSkillDo31RaiseSkel@0x004F38D0` | `Raise Skeleton`, `Raise Skeletal Mage` | `cltmissilea` rise flash; no direct RNG | [I] |
| 32 | `fn:sub_004F3C80_CltSkillDo32CorpseExpl@0x004F3C80` | `Corpse Explosion`, `NihlathakCorpseExplosion` | `0x004F3A60` corpse burst; no direct RNG | [I] |
| 33 | `fn:sub_004F3E50_CltSkillDo33PoisonExpl@0x004F3E50` | `Poison Explosion` | `0x004F3CE0` poison burst; no direct RNG | [I] |
| 34 | `fn:sub_004C9490_CltSkillDo34Sacrifice@0x004C9490` | `Sacrifice` | `cltmissilea`, `cltcalc1`; `RNG_Range(&caster.seed)` | [I] |
| 35 | `fn:sub_004C95E0_CltSkillDo35BlessedHammer@0x004C95E0` | `Blessed Hammer` | spiral `cltmissilea`; no direct RNG | [I] |
| 36 | `fn:sub_004C96D0_CltSkillDo36FistHeavens@0x004C96D0` | `Fist of the Heavens` | `cltmissilea` at target; no direct RNG | [I] |
| 37 | `fn:sub_004C9DB0_CltSkillDo37Charge@0x004C9DB0` | `Charge`, `SerpentCharge` | charge movement & hit; no RNG | [I] |
| 38 | `fn:sub_004C7CB0_CltSkillDo38FindPotion@0x004C7CB0` | `Find Potion` | mark corpse searched (`0x004AF890`); no RNG | [I] |
| 39 | `fn:sub_004C7D50_CltSkillDo39DoubleSwing@0x004C7D50` | `Double Swing`, `Frenzy` | dual-hand melee sound/hit; no RNG | [I] |
| 40 | `fn:sub_004C7F00_CltSkillDo40FindItem@0x004C7F00` | `Find Item` | mark corpse searched (`0x004AF890`); no RNG | [I] |
| 41 | `fn:sub_004C7F50_CltSkillDo41GrimWard@0x004C7F50` | `Grim Ward` | `cltmissilea..c` by corpse size; no direct RNG | [I] |
| 42 | `fn:sub_004C7E10_CltSkillDo42DoubleThrow@0x004C7E10` | `Double Throw` | dual thrown weapons (`0x004CDC30`); no RNG | [I] |
| 43 | `fn:sub_004C8C60_CltSkillDo43Leap@0x004C8C60` | `Leap` | leap arc tick; no RNG | [I] |
| 44 | `fn:sub_004C8ED0_CltSkillDo44LeapAttack@0x004C8ED0` | `Leap Attack` | leap attack landing & sound; no RNG | [I] |
| 45 | `fn:sub_004C9320_CltSkillDo45Whirlwind@0x004C9320` | `Whirlwind` | `dosound` stop, `COLL_PatternUnmark`; no RNG | [I] |
| 46 | `fn:sub_004E0A30_CltSkillDo46MaggotEgg@0x004E0A30` | `MaggotEgg` | mode transition; no RNG | [I] |
| 47 | `fn:sub_004E0C60_CltSkillDo47MagottDown@0x004E0C60` | `MagottDown` | burrow state flag; no RNG | [I] |
| 48 | `fn:sub_004E0D40_CltSkillDo48AndarialSpray@0x004E0D40` | `AndrialSpray` | `cltmissilea` fan spray; no direct RNG | [I] |
| 49 | `fn:sub_004E0F40_CltSkillDo49SwarmMove@0x004E0F40` | `Swarm Move` | `calc1`, `calc2` velocity; no RNG | [I] |
| 50 | `fn:sub_004E1090_CltSkillDo50NestSpawn@0x004E1090` | `Nest`, `EvilHutSpawner` | `COLL_PatternUnmark`; no RNG | [I] |
| 51 | `fn:sub_004E1120_CltSkillDo51GargoyleTrap@0x004E1120` | `GargoyleTrap` | `cltmissilea` bolt; no direct RNG | [I] |
| 52 | `fn:sub_004E12F0_CltSkillDo52Submerge@0x004E12F0` | `Submerge` | submerge state flag; no RNG | [I] |
| 53 | `fn:sub_004E1320_CltSkillDo53FetishAura@0x004E1320` | `FetishAura` | `cltmissilea`, `cltcalc1`; no direct RNG | [I] |
| 54 | `fn:sub_004E1620_CltSkillDo54MonInferno@0x004E1620` | `FetishInferno`, `Baal Inferno`, `MegademonInferno`, `DiabFire` | `cltmissilea/b` (`0x004E14D0`); inline LCG on `caster+0x20` | [I] |
| 55 | `fn:sub_004E1770_CltSkillDo55PrimePoisonNova@0x004E1770` | `PrimePoisonNova` | `cltmissilea`, `calc1`, `calc2` two-ring nova; no direct RNG | [I] |
| 56 | `fn:sub_004E1A20_CltSkillDo56DiabLight@0x004E1A20` | `DiabLight` | `cltmissilea`, `cltcalc1`; no direct RNG | [I] |
| 57 | `fn:sub_004E1B10_CltSkillDo57FingerSpider@0x004E1B10` | `FingerMageSpider` | `cltmissilea`, `calc1`; no direct RNG | [I] |
| 58 | `fn:sub_004E1D30_CltSkillDo58DiabWall@0x004E1D30` | `DiabWall` | `cltmissilea`, `calc1`; no direct RNG | [I] |
| 59 | `fn:sub_004E1E50_CltSkillDo59DiabRun@0x004E1E50` | `DiabRun` | `calc1`, `Param1..6` speed; no RNG | [I] |
| 60 | `fn:sub_004E1FF0_CltSkillDo60DesertTurret@0x004E1FF0` | `DesertTurret` | `cltmissilea`, `calc1`; no direct RNG | [I] |
| 61 | `fn:sub_004E21D0_CltSkillDo61ArcaneTower@0x004E21D0` | `ArcaneTower` | `cltmissilea`; no direct RNG | [I] |
| 62 | `fn:sub_004E2410_CltSkillDo62Mosquito@0x004E2410` | `Mosquito` | `dosound`, `Param1`; no RNG | [I] |
| 63 | `fn:sub_004E2530_CltSkillDo63RegurgEat@0x004E2530` | `RegurgitatorEat` | `cltmissilea`, `cltmissileb` (`0x004C7480`); no direct RNG | [I] |
| 64 | `fn:sub_004E2630_CltSkillDo64QueenDeath@0x004E2630` | `QueenDeath` | visual state clear; no RNG | [I] |
| 65 | `fn:sub_004E26C0_CltSkillDo65Unused@0x004E26C0` | *(unused)* | `cltmissileb` at target `(x, y)`; no direct RNG | [I] |
| 66 | `fn:sub_004E2C20_CltSkillDo66MonMissile@0x004E2C20` | `MissileSkill1`, `HireableMissile`, `RogueMissile` | `cltmissilea` (or lob); no direct RNG | [I] |
| 67 | `fn:sub_004F1850_CltSkillDo67Firestorm@0x004F1850` | `Firestorm` | `calc1` (`0x004F16F0`); no direct RNG | [I] |
| 68 | `fn:sub_004F18F0_CltSkillDo68Twister@0x004F18F0` | `Twister` | `calc1` (`0x004F16F0`); no direct RNG | [I] |
| 69 | `fn:sub_004F1990_CltSkillDo69Tornado@0x004F1990` | `Tornado` | `calc1` (`0x004F16F0`); no direct RNG | [I] |
| 70 | `fn:sub_004EFCF0_CltSkillDo70WakeSentry@0x004EFCF0` | `Wake Of Destruction Sentry` | `cltmissilea` wake maker; no direct RNG | [I] |
| 71 | `fn:sub_004EFDF0_CltSkillDo71ImpInferno@0x004EFDF0` | `Imp Inferno` | `cltmissilea/b`, `cltcalc1/2`; `RNG_Range` + inline LCG on `caster+0x20` | [I] |
| 72 | `fn:sub_004F0050_CltSkillDo72ImpFireball@0x004F0050` | `Imp Fireball` | `cltcalc2` Z-offset (`0x004CDD10`); no direct RNG | [I] |
| 73 | `fn:sub_004F03C0_CltSkillDo73Teleport2@0x004F03C0` | `Teleport 2`, `Baal Teleport`, `Baal Clone Teleport` | `cltmissileb` arrival flash; no direct RNG | [I] |
| 74 | `fn:sub_004F0430_CltSkillDo74ImpTeleport@0x004F0430` | `Imp Teleport` | `cltmissileb` + overlay detach; no direct RNG | [I] |
| 75 | `fn:sub_004F0710_CltSkillDo75SiegeStomp@0x004F0710` | `Siege Beast Stomp` | `Param3`, `Param4` → `ClientScreenShake`; no RNG | [I] |
| 76 | `fn:sub_004F0830_CltSkillDo76DeathMaul@0x004F0830` | `DeathMaul` | `cltmissilea`, `cltmissileb`, `calc1`; no direct RNG | [I] |
| 77 | `fn:sub_004F0B50_CltSkillDo77MonInfSentry@0x004F0B50` | `mon inferno sentry` | `cltcalc1`, Z-height (`0x004DA1D0`); no direct RNG | [I] |
| 78 | `fn:sub_004F0CD0_CltSkillDo78MonDeathSentry@0x004F0CD0` | `mon death sentry` | `cltmissilea`, `cltmissileb`, `prgsound`; no direct RNG | [I] |
| 79 | `fn:sub_004F0E30_CltSkillDo79FenrisRage@0x004F0E30` | `fenris rage` | `cltmissilea` at corpse; no direct RNG | [I] |
| 80 | `fn:sub_004F11D0_CltSkillDo80Unused@0x004F11D0` | *(unused)* | `calc1`, `calc2` fan (`0x004C5390`); no direct RNG | [I] |
| 81 | `fn:sub_004F1370_CltSkillDo81BaalCold@0x004F1370` | `Baal Cold Missiles` | `cltmissile` wedge (`0x004C5420`); no direct RNG | [I] |
| 82 | `fn:sub_004F1430_CltSkillDo82BaalCorpseUnused@0x004F1430` | *(unused — orphaned `Baal Corpse Explode` `id = 285`)* | hardcodes skill `285` `Param3/4`; inline LCG on `caster+0x20` | [I] |
| 83 | `fn:sub_004F2FE0_CltSkillDo83RoyalChain@0x004F2FE0` | `Royal Strike[p2]` | `cltmissileb` chain lightning; no direct RNG | [I] |
| 84 | `fn:sub_004E3C50_CltSkillDo84ThunderStorm@0x004E3C50` | `Thunder Storm[p1]` | `cltmissilea`, `prgoverlay`; no direct RNG | [I] |
| 85 | `fn:sub_004CA030_CltSkillDo85StateOpenWounds@0x004CA030` | `States`: `openwounds` (`62`) | periodic blood decal (`0x004AF890`); no RNG | [I] |
| 86 | `fn:sub_004C97C0_CltSkillDo86StateSanctuary@0x004C97C0` | `States`: `sanctuary` (`47`) | aura sparkles; `RNG_RangeB` + `RNG_Range` on `caster+0x20` | [I] |
| 87 | `fn:sub_004E3EB0_CltSkillDo87StateShiverArmor@0x004E3EB0` | `States`: `shiverarmor` (`88`) | `cltcalc1..3` ice sparkles; `RNG_Range` on `caster+0x20` | [I] |
| 88 | `fn:sub_004F0EF0_CltSkillDo88StateAttached@0x004F0EF0` | `States`: `attached` (`143`) | syncs attached imp to tower (`0x004639D0`); no RNG | [I] |
| 89 | `fn:sub_004F0F30_CltSkillDo89StateVineBeast@0x004F0F30` | `States`: `vine_beast` (`150`) | `cltmissilec`, `cltmissiled`, `cltcalc2`; `RNG_Range` on `caster+0x20` | [I] |
| 90 | `fn:sub_004F1C80_CltSkillDo90StateHurricane@0x004F1C80` | `States`: `hurricane` (`144`) | `prgsound`, `cltcalc1`, debris (`0x004F1A30`); no direct RNG | [I] |
| 91 | `fn:sub_004F1F20_CltSkillDo91Volcano@0x004F1F20` | `Volcano[p1]` | `cltmissilea`, `cltmissileb`; no direct RNG | [I] |
| 92 | `fn:sub_004F1D80_CltSkillDo92Armageddon@0x004F1D80` | `Armageddon[p1]`, `Diablogeddon[p1]` | `cltmissilea/b`, `cltcalc1..3` Z-motion; no direct RNG | [I] |
| 93 | `fn:sub_004F1120_CltSkillDo93Cycler@0x004F1120` | `CorpseCycler[p1]`, `VineCycler[p1]` | `cltmissileb`, corpse mark (`0x004AF890`); no direct RNG | [I] |
| 94 | `fn:sub_004E2A40_CltSkillDo94DoomKnightMiss@0x004E2A40` | `DoomKnightMissile` | `cltmissilea` (or lob); no direct RNG | [I] |
| 95 | `fn:sub_004E2B30_CltSkillDo95NecromageMiss@0x004E2B30` | `NecromageMissile` | `cltmissilea` (or lob); no direct RNG | [I] |
| 96 | `fn:sub_004E37C0_CltSkillDo96ItemChainLight@0x004E37C0` | `ItemCltEffect`: `Chain Lightning` | `calc1`, item-proc chain bolt from target; no direct RNG | [I] |
| ev[1] | `fn:sub_004E3D70_CltStateEvent01ChillingArmor@0x004E3D70` | `States.clteventfunc = 1`: `chillingarmor` (`20`) | spawns visual return `cltmissilea` bolt on missile hit; no direct RNG | [I] |

### G. Complete `g_CltMissileDoFuncs` catalogue (`65` stock + `3` unused)

All `68` non-null slots (`1..68`) of `data:g_CltMissileDoFuncs@0x0072A398` (slots `0` and `69..90` are `NULL`). `mdo[1]` (`0x004D30C0`, `511` stock rows) is the standard linear/parabolic stepper delegated to by most specialized handlers; `mdo[3]` (`0x004D3460`) is the **sole reader** of `tbl:Missiles.txt:CltCalc1` (`+0x84`). All handler bodies are `[I]`; live dispatch of `6` `pCltDoFunc` handlers across `838/838` calls (`flags & 0x200000 ≠ 0`, `pGame = 0`) is `[C]` (`run:2026-12-20-client-visuals`).

| ID | Function | Stock missiles (`Missiles.txt`) | Key cols / RNG seed | Tag |
|---:|---|---|---|---|
| 1 | `fn:sub_004D30C0_CltMissDo01Linear@0x004D30C0` | `arrow`, `javelin`, `bighead1` (+508) | `InitSteps`, `LoopAnim`, `SubLoop`, `ClientCol`; no RNG | [I] |
| 2 | `fn:sub_004D33E0_CltMissDo02Blood@0x004D33E0` | `blood1`, `blood2`, `bigblood1` (+3) | gravity drop; no RNG | [I] |
| 3 | `fn:sub_004D3460_CltMissDo03PoisonTrail@0x004D3460` | `poisonjav`, `plaguejavelin`, `trap poison ball` (+2) | `CltSubMissile1`, `CltCalc1 (+0x84)` (sole reader); no direct RNG | [I] |
| 4 | `fn:sub_004D34E0_CltMissDo04Cloud@0x004D34E0` | `poisonjavcloud`, `corpsepoisoncloud` (+12) | `CltSubMissile1`, `CltParam2/3`; no direct RNG | [I] |
| 5 | `fn:sub_004D3540_CltMissDo05FireLoop@0x004D3540` | `blaze`, `firewall`, `firesmall` (+16) | `SubStart/Stop`; `RNG_RangeB(&missile.seed)` | [I] |
| 6 | `fn:sub_004D3630_CltMissDo06FireMaker@0x004D3630` | `firewallmaker`, `vampirefirewallmaker`, `firestormmaker` (+1) | `CltSubMissile1..3`, `CltParam1`; `RNG_Range(&missile.seed)` | [I] |
| 7 | `fn:sub_004D37F0_CltMissDo07Homing@0x004D37F0` | `guidedarrow`, `bonespirit`, `monbonespirit` | `CltParam1` re-aim cadence; no RNG | [I] |
| 8 | `fn:sub_004D38D0_CltMissDo08LightTrail@0x004D38D0` | `chainlightning`, `lightningbolt` (+14) | `CltSubMissile1`, `CltParam1`; `0x004CC870` `RNG_Range` | [I] |
| 9 | `fn:sub_004D39C0_CltMissDo09MeteorCenter@0x004D39C0` | `meteorcenter`, `vampiremeteorcenter`, `royalstrikemeteorcenter` | `CltSubMissile1/2`, `ProgSound`, `CltParam1..3`; no direct RNG | [I] |
| 10 | `fn:sub_004D3C40_CltMissDo10MonBliz@0x004D3C40` | `monblizcenter` | `CltSubMissile1/2`, `CltParam2/3`; `RNG_RangeB(&missile.seed)` | [I] |
| 11 | `fn:sub_004D3D00_CltMissDo11StaticExpl@0x004D3D00` | `corpseexplosion`, `poisoncorpseexplosion` (+14) | stationary animation; no RNG | [I] |
| 12 | `fn:sub_004D3D30_CltMissDo12Unused@0x004D3D30` | *(unused)* | `CltParam1/2` screen shake; no RNG | [I] |
| 13 | `fn:sub_004D3F10_CltMissDo13Blizzard@0x004D3F10` | `blizzardcenter` | `CltSubMissile1/2`; `RNG_RangeB(&missile.seed)` | [I] |
| 14 | `fn:sub_004D4040_CltMissDo14Unused@0x004D4040` | *(unused)* | `CltParam3/5` trail; no direct RNG | [I] |
| 15 | `fn:sub_004D4180_CltMissDo15FingerSpider@0x004D4180` | `fingermagespider` | `CltSubMissile1`, `CltParam1..3,5`; no direct RNG | [I] |
| 16 | `fn:sub_004D43A0_CltMissDo16DiabWall@0x004D43A0` | `diabwallmaker` | `CltSubMissile1/2`; `RNG_Range(&missile.seed)` | [I] |
| 17 | `fn:sub_004D44B0_CltMissDo17CurseCenter@0x004D44B0` | `cursecenter`, `mindblast center` | `CltSubMissile1`, `CltParam1`; no direct RNG | [I] |
| 18 | `fn:sub_004D4590_CltMissDo18BoneSpear@0x004D4590` | `bonespear`, `viper_bonespear` | `CltSubMissile1`, `CltParam1`, `InitSteps`; no direct RNG | [I] |
| 19 | `fn:sub_004D46D0_CltMissDo19FrozenOrb@0x004D46D0` | `frozenorb` | `CltSubMissile1`, `CltParam1/2` bolt emitter; no direct RNG | [I] |
| 20 | `fn:sub_004D47F0_CltMissDo20OrbNova@0x004D47F0` | `frozenorbnova` | `CltParam1/2`; no direct RNG | [I] |
| 21 | `fn:sub_004D48B0_CltMissDo21BrDeath@0x004D48B0` | `brdeathcontrol` | `CltSubMissile1/2`, `CltParam1`; `RNG_Range(&missile.seed)` | [I] |
| 22 | `fn:sub_004D49F0_CltMissDo22BrBolt@0x004D49F0` | `brdeathlightningbolt` | `CltSubMissile1/2`, `CltParam1`; inline LCG on `missile+0x20` | [I] |
| 23 | `fn:sub_004D4B80_CltMissDo23DenLight@0x004D4B80` | `denofevillight` | delegates to `mdo[1]`; no RNG | [I] |
| 24 | `fn:sub_004D4BB0_CltMissDo24CairnStones@0x004D4BB0` | `cairnstones` | `CltSubMissile1/2`, `CltParam1/2`; `RNG_Range(&missile.seed)` | [I] |
| 25 | `fn:sub_004D4DC0_CltMissDo25TowerMist@0x004D4DC0` | `towermist`, `orbmist` | `CltSubMissile1/2`, `CltParam1..3`; `RNG_RangeB(&missile.seed)` | [I] |
| 26 | `fn:sub_004D4F20_CltMissDo26MephDeath@0x004D4F20` | `mephistodeathcontrol` | `CltSubMissile1/2`, `CltParam1..3`; `RNG_Range(&missile.seed)` | [I] |
| 27 | `fn:sub_004D5090_CltMissDo27BossWall@0x004D5090` | `mephistofirewallmaker`, `andyfirewallmaker` | `CltSubMissile1/2`, `CltParam1`; inline LCG on `missile+0x20` | [I] |
| 28 | `fn:sub_004D5200_CltMissDo28MephNoDraw@0x004D5200` | `mephistodonotdraw` | `CltSubMissile1`, `CltParam1`; no direct RNG | [I] |
| 29 | `fn:sub_004D5310_CltMissDo29AndyDeath@0x004D5310` | `andycontrol0` | `CltSubMissile1..3`, `CltParam1/2`, shake; no direct RNG | [I] |
| 30 | `fn:sub_004D5470_CltMissDo30ChestSpawn@0x004D5470` | `towerchestspawner` | `CltSubMissile1/2`, `CltParam1..3`; `RNG_RangeB(&missile.seed)` | [I] |
| 31 | `fn:sub_004D6820_CltMissDo31HoradricStaff@0x004D6820` | `horadricstaff` | hardcoded `0x153/0x154`, shake; inline LCG on `missile+0x20` | [I] |
| 32 | `fn:sub_004D6C00_CltMissDo32Radament@0x004D6C00` | `radamentdeath` | hardcoded `0x15C`; no direct RNG | [I] |
| 33 | `fn:sub_004D6D40_CltMissDo33TaintedSun@0x004D6D40` | `taintedsuncontrol` | hardcoded `0x15F/0x160`; inline LCG on `missile+0x20` | [I] |
| 34 | `fn:sub_004D6FA0_CltMissDo34TaintedBall@0x004D6FA0` | `taintedsunball` | Z-arc; `RNG_Range` + inline LCG on `missile+0x20` | [I] |
| 35 | `fn:sub_004D72C0_CltMissDo35QueenDeath@0x004D72C0` | `queendeathcenter` | hardcoded `0x162`; inline LCG on `missile+0x20` | [I] |
| 36 | `fn:sub_004D7400_CltMissDo36DurielDeath@0x004D7400` | `durieldeathcontrol` | hardcoded `0x16C`, shake; inline LCG on `missile+0x20` | [I] |
| 37 | `fn:sub_004D6540_CltMissDo37DiabloAppear@0x004D6540` | `diablo appears` | `ClientScreenShake` + sound; no RNG | [I] |
| 38 | `fn:sub_004D6680_CltMissDo38Hellforge@0x004D6680` | `hfcontrol` | shake + `0x004D19D0` fragments (`missile+0x20` inline LCG) | [I] |
| 39 | `fn:sub_004D6660_CltMissDo39HfFrag12@0x004D6660` | `hffragment1`, `hffragment2` | delegates to `mdo[1]`; no RNG | [I] |
| 40 | `fn:sub_004D65E0_CltMissDo40HfFrag3@0x004D65E0` | `hffragment3` | `0x004D16C0`; inline LCG on `missile+0x20` | [I] |
| 41 | `fn:sub_004D6590_CltMissDo41HfSpirit@0x004D6590` | `hfspirit1` | upward Z-drift (`0x004DA250`); no RNG | [I] |
| 42 | `fn:sub_004D66E0_CltMissDo42IzualDeath@0x004D66E0` | `izual control` | hardcoded `0x17C/0x17E`; `RNG_Range(&missile.seed)` | [I] |
| 43 | `fn:sub_004D3070_CltMissDo43GroundMark@0x004D3070` | `blade creeper`, `catapult* on` (+4) | persistent owner-linked marker; no RNG | [I] |
| 44 | `fn:sub_004D55C0_CltMissDo44Distraction@0x004D55C0` | `distraction` | `CltSubMissile1`; no direct RNG | [I] |
| 45 | `fn:sub_004D56B0_CltMissDo45DistractFog@0x004D56B0` | `distraction fog` | `CltSubMissile1`, `CltParam2/3` (`0x004CE140`); no direct RNG | [I] |
| 46 | `fn:sub_004D5710_CltMissDo46LightJav@0x004D5710` | `lightingtrailingjavalin`, `advlighttrailingjav` | `CltSubMissile1`, `CltParam1`; no direct RNG | [I] |
| 47 | `fn:sub_004D5950_CltMissDo47MoltenBould@0x004D5950` | `moltenboulder` | `ProgSound` + delegates to `mdo[6]` | [I] |
| 48 | `fn:sub_004D59E0_CltMissDo48Eruption@0x004D59E0` | `erruption center` | `CltSubMissile1/2`, `COLL_CellTestAt`; stack-seeded `RNG_RangeB` | [I] |
| 49 | `fn:sub_004D5BA0_CltMissDo49Vines@0x004D5BA0` | `vines`, `plague vines` | `CltSubMissile1`, `CltParam1` (`0x004CED20`); no direct RNG | [I] |
| 50 | `fn:sub_004D5C10_CltMissDo50Volcano@0x004D5C10` | `volcano` | `CltSubMissile1/2`, `CltParam1..3,5`; stack-seeded `RNG_Range` | [I] |
| 51 | `fn:sub_004D5DD0_CltMissDo51Recycler@0x004D5DD0` | `recycler delay`, `vine recycler delay` | `CltSubMissile1/2`, `ProgSound`, `CltParam1..3`; `RNG_Range(&missile.seed)` | [I] |
| 52 | `fn:sub_004D5F80_CltMissDo52WakeMaker@0x004D5F80` | `wake of destruction maker`, `baal cold maker` | `CltSubMissile1` row wave; no direct RNG | [I] |
| 53 | `fn:sub_004D6080_CltMissDo53TigerFury@0x004D6080` | `tigerfury` | `CltSubMissile1` + delegates to `mdo[7]` | [I] |
| 54 | `fn:sub_004D8000_CltMissDo54AnyaCenter@0x004D8000` | `anya center` | hardcoded `0x255`, shake; inline LCG on `missile+0x20` | [I] |
| 55 | `fn:sub_004D8260_CltMissDo55AncientDeath@0x004D8260` | `ancient death center` | hardcoded `0x21E`; inline LCG on `missile+0x20` | [I] |
| 56 | `fn:sub_004D6130_CltMissDo56BaalTaunt@0x004D6130` | `baal taunt control` | `CltSubMissile1`, `CltParam1/2`; stack-seeded inline LCG | [I] |
| 57 | `fn:sub_004D62B0_CltMissDo57BladeShield@0x004D62B0` | `blade shield attachment` | `CltSubMissile1` owner orbit; no direct RNG | [I] |
| 58 | `fn:sub_004D63E0_CltMissDo58ChaosIce@0x004D63E0` | `royalstrikechaosice` | stack-seeded inline LCG path scatter | [I] |
| 59 | `fn:sub_004D7FC0_CltMissDo59WsChip@0x004D7FC0` | `world stone chip 1..4` | Z-gravity chip; no RNG | [I] |
| 60 | `fn:sub_004D8400_CltMissDo60HurricaneOrb@0x004D8400` | `hurricaneswoosh`, `hurricanecart`, `hurricanerock` (+3) | circular orbit around owner; no RNG | [I] |
| 61 | `fn:sub_004D7690_CltMissDo61Overseer@0x004D7690` | `overseercontrol` | `0x004D1FA0` Shenk bombardment; inline LCG on `missile+0x20` | [I] |
| 62 | `fn:sub_004D7710_CltMissDo62Nihlathak@0x004D7710` | `nehlithakcontrol` | `0x004D2190`/`0x004D2400` death swirl; no direct RNG | [I] |
| 63 | `fn:sub_004D7880_CltMissDo63NihlOrbit@0x004D7880` | `nehlithakswoosh`, `nehlithakdebris1..4` | circular orbit around Nihlathak; no RNG | [I] |
| 64 | `fn:sub_004D7930_CltMissDo64BaalFx@0x004D7930` | `baalfx control` | hardcoded `0x272` spirits + `0x004D2520`/`0x004D2990`; inline LCG on `missile+0x20` | [I] |
| 65 | `fn:sub_004D7E00_CltMissDo65BaalSpirit@0x004D7E00` | `baalfx spirit 1..5` | Z-arc; `RNG_Range` + inline LCG on `missile+0x20` | [I] |
| 66 | `fn:sub_004D2610_CltMissDo66WsShake@0x004D2610` | `worldstone shake` | `ClientScreenShake` + chips; inline LCG on `missile+0x20` | [I] |
| 67 | `fn:sub_004D3E00_CltMissDo67Unused@0x004D3E00` | *(unused)* | `CltSubMissile1..3`, `CltParam1..3`; no direct RNG | [I] |
| 68 | `fn:sub_004D5880_CltMissDo68SucFireball@0x004D5880` | `sucfireball` | `CltSubMissile1`, `CltParam1`; no direct RNG | [I] |

### H. Complete `g_CltMissileHitFuncs` catalogue (`46` stock + `2` unused)

All `47` non-null slots of `data:g_CltMissileHitFuncs@0x0072A508` plus stock `NULL` slot `11` (`desertfireball`). Note: `Missiles.CHitCalc1 (+0x8C)` has **zero** client readers (`mhit[12]` evaluates `SHitCalc1 (+0x88)` instead); `mhit[26]` gates on server `HitSubMissile1 (+0x24) ≥ 0` before spawning `CltHitSubMissile1`; `mhit[46]` spawns server `HitSubMissile1 (+0x24)` directly.

| ID | Function | Stock missiles (`Missiles.txt`) | Key cols / RNG seed | Tag |
|---:|---|---|---|---|
| 1 | `fn:sub_004CF250_CltMissHit01Explode@0x004CF250` | `explodingarrow`, `fireball`, `vampirefireball` | gates `CltHitSubMissile1 ≥ 0`, hardcodes `0x109` (`fireexplosion2`), `cHitPar2` (`run:2026-12-20-client-visuals`) | [C] |
| 2 | `fn:sub_004CF2B0_CltMissHit02GasRing@0x004CF2B0` | `plaguejavelin`, `rancidgasepotion`, `chokinggaspoition` (+3) | `CltHitSubMissile1`, `cHitPar1..3` (`0x004CEFE0`); no direct RNG | [I] |
| 3 | `fn:sub_004CF300_CltMissHit03FirePot@0x004CF300` | `oilpotion`, `explosivepotion`, `fulminatingpotion` (+1) | `CltHitSubMissile1..3`; `sub_004CC790_RandRangeIncl(&missile.seed)` | [I] |
| 4 | `fn:sub_004D05E0_CltMissHit04Unused@0x004D05E0` | *(unused)* | `CltHitSubMissile1`, `cHitPar1`; no direct RNG | [I] |
| 9 | `fn:sub_004CF3C0_CltMissHit09HolyBolt@0x004CF3C0` | `holybolt`, `fistoftheheavensbolt` | `CltHitSubMissile1`, `ProgOverlay`, `cHitPar1/2`; no RNG | [I] |
| 10 | `fn:sub_004CC9A0_CltMissHit10ProgOvl@0x004CC9A0` | `chargedbolt`, `nova`, `lightninghit` (+20) | `ProgOverlay` on target; no RNG | [I] |
| *(11)* | *(NULL slot — skipped at `0x004D2F22`)* | `desertfireball` (`id = 283`) | NULL-slot skip (`run:2026-12-20-clt-effects-emu`) | [C] |
| 12 | `fn:sub_004CF500_CltMissHit12Immolation@0x004CF500` | `immolationarrow` | `CltHitSubMissile1..3`, `cHitPar1/2`, reads **`SHitCalc1 (+0x88)`** (not `CHitCalc1`) | [I] |
| 13 | `fn:sub_004CCBE0_CltMissHit13Homing@0x004CCBE0` | `guidedarrow`, `bonespirit`, `monbonespirit` | `CltHitSubMissile1`, clears homing target; no RNG | [I] |
| 14 | `fn:sub_004CF640_CltMissHit14FreezingArrow@0x004CF640` | `freezingarrow`, `glacialspike`, `monglacialspike` | `CltHitSubMissile1/2`; 2-step inline LCG on `missile+0x20` (`run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`) | [C] |
| 16 | `fn:sub_004CF800_CltMissHit16ChainLight@0x004CF800` | `chainlightning`, `lightningstrike`, `chainlightning2` | `ProgOverlay`, `cHitPar1` bounce; no direct RNG | [I] |
| 18 | `fn:sub_004CF9B0_CltMissHit18Meteor@0x004CF9B0` | `meteorcenter`, `vampiremeteorcenter`, `royalstrikemeteorcenter` | `CltHitSubMissile1..4`, `cHitPar1..3`, flash light; no direct RNG | [I] |
| 19 | `fn:sub_004CFC80_CltMissHit19Blizzard@0x004CFC80` | `monbliz1..3`, `blizzard1..4` (+4) | `CltHitSubMissile1..2`; inclusive `RNG_RangeB(&missile.seed)` (`run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`) | [C] |
| 24 | `fn:sub_004CFD00_CltMissHit24BoneSpear@0x004CFD00` | `bonespear`, `viper_bonespear` | `CltHitSubMissile1`; no direct RNG | [I] |
| 25 | `fn:sub_004CFE30_CltMissHit25LightFury@0x004CFE30` | `lightningfury` | `CltHitSubMissile1`, `cHitPar1/2` nearby-unit bolts; no direct RNG | [I] |
| 26 | `fn:sub_004D0060_CltMissHit26FistHeavens@0x004D0060` | `fistoftheheavensdelay` | gates `HitSubMissile1 (+0x24) ≥ 0`, spawns `CltHitSubMissile1`, `cHitPar1/2` | [I] |
| 28 | `fn:sub_004D02E0_CltMissHit28PantherPot@0x004D02E0` | `pantherpotgreen` | `CltHitSubMissile1`, `cHitPar1` (`0x004D01D0`); no direct RNG | [I] |
| 29 | `fn:sub_004D0380_CltMissHit29GrimWard@0x004D0380` | `grimwardsmall/medium/large*` (6) | `CltHitSubMissile1`, `cHitPar1`; no direct RNG | [I] |
| 30 | `fn:sub_004D04D0_CltMissHit30FrozenOrb@0x004D04D0` | `frozenorb` | `CltHitSubMissile1`, `cHitPar1` radial nova; no direct RNG | [I] |
| 31 | `fn:sub_004D14A0_CltMissHit31IceBreak@0x004D14A0` | `icebreaksmall/medium/large`, `catapult cold explosion` | `CltHitSubMissile1`; no direct RNG | [I] |
| 32 | `fn:sub_004D06F0_CltMissHit32Firehead@0x004D06F0` | `firehead` | `CltHitSubMissile1/2`, `ProgOverlay`, `cHitPar2`; no direct RNG | [I] |
| 33 | `fn:sub_004D07E0_CltMissHit33MephRock@0x004D07E0` | `mephistoflyingrocksbig` | `CltHitSubMissile1`, `cHitPar1`; `RNG_Range` + inline LCG on `missile+0x20` | [I] |
| 34 | `fn:sub_004CCCA0_CltMissHit34MephNoDraw@0x004CCCA0` | `mephistodonotdraw` | owner cleanup; no RNG | [I] |
| 36 | `fn:sub_004D0920_CltMissHit36HellMeteor@0x004D0920` | `hellmeteordown` | fire disc (`0x004CDDB0`); no direct RNG | [I] |
| 37 | `fn:sub_004D1BD0_CltMissHit37Radament@0x004D1BD0` | `radamenthandofgod` | hardcoded `0x15D`; stack-seeded inline LCG | [I] |
| 38 | `fn:sub_004D1D70_CltMissHit38TaintedSun@0x004D1D70` | `taintedsunflash` | local unit lookup (`0x004639B0`) + burst; no direct RNG | [I] |
| 39 | `fn:sub_004D1EC0_CltMissHit39QueenGlob@0x004D1EC0` | `queendeathglob` | `CltHitSubMissile1`; inline LCG on `missile+0x20` | [I] |
| 40 | `fn:sub_004CD240_CltMissHit40HealBolt@0x004CD240` | `healingbolt` | ally heal check (`0x00479150`); no RNG | [I] |
| 41 | `fn:sub_004D1F50_CltMissHit41DurielRock@0x004D1F50` | `durieldeathrock` | impact debris (`0x004C7700`); no direct RNG | [I] |
| 42 | `fn:sub_004D1820_CltMissHit42HfFrag1@0x004D1820` | `hffragment1` | hardcoded `0x177` (`hffragment2`); no direct RNG | [I] |
| 43 | `fn:sub_004D1890_CltMissHit43HfFrag2@0x004D1890` | `hffragment2` | hardcoded `0x178` (`hffragment3`); inline LCG on `missile+0x20` | [I] |
| 44 | `fn:sub_004D09E0_CltMissHit44AirLob@0x004D09E0` | `bomb in air`, `shock field in air`, `catapult spike in air` (+3) | `CltHitSubMissile1` on landing; no direct RNG | [I] |
| 46 | `fn:sub_004CCD20_CltMissHit46CatapultCharged@0x004CCD20` | `catapultchargedball` | spawns **`HitSubMissile1 (+0x24)`**, `cHitPar1/2`; no direct RNG | [I] |
| 47 | `fn:sub_004D0A80_CltMissHit47CatapultSpike@0x004D0A80` | `catapult spike ball` | `CltHitSubMissile1/2`, `cHitPar1/2`; no direct RNG | [I] |
| 48 | `fn:sub_004D2760_CltMissHit48CatapultCold@0x004D2760` | `catapult cold ball` | `CltHitSubMissile1`; inline LCG on `missile+0x20` | [I] |
| 50 | `fn:sub_004D0DB0_CltMissHit50CatapultMeteor@0x004D0DB0` | `catapult meteor ball` | `CltHitSubMissile1/2`, `cHitPar1/2` (`0x004D0B90`); no direct RNG | [I] |
| 51 | `fn:sub_004CCE40_CltMissHit51LightJav@0x004CCE40` | `lightingtrailingjavalin`, `advlighttrailingjav` | `CltHitSubMissile1`, `cHitPar1/2` (`0x004C71F0`); no direct RNG | [I] |
| 52 | `fn:sub_004D0E00_CltMissHit52MoltenBould@0x004D0E00` | `moltenboulder` | `CltHitSubMissile1..3`, `cHitPar1/2`; no direct RNG | [I] |
| 53 | `fn:sub_004D0EB0_CltMissHit53MoltenEmerge@0x004D0EB0` | `moltenboulderemerge` | `CltHitSubMissile1`, `cHitPar1..3` Z-launch; no direct RNG | [I] |
| 54 | `fn:sub_004D0FF0_CltMissHit54VinesTrail@0x004D0FF0` | `vines trail`, `plague vines trail` | `CltHitSubMissile1` (`0x004CED20`); no direct RNG | [I] |
| 55 | `fn:sub_004D1040_CltMissHit55VolcanoRock@0x004D1040` | `volcano debris 2`, `armageddonrock`, `diablogeddonrock` | `CltHitSubMissile1..3`; no direct RNG | [I] |
| 56 | `fn:sub_004D1110_CltMissHit56RecyclerVine@0x004D1110` | `recycler vine` | `CltHitSubMissile1`; no direct RNG | [I] |
| 57 | `fn:sub_004D11D0_CltMissHit57BaalSpawn@0x004D11D0` | `baal spawn monsters` | `CltHitSubMissile1`, `cHitPar2` (`0x004CEF50`); no direct RNG | [I] |
| 60 | `fn:sub_004D1240_CltMissHit60Nihl1@0x004D1240` | `nihlithak1` | `CltHitSubMissile1/2`, `cHitPar1`; no direct RNG | [I] |
| 61 | `fn:sub_004CCF00_CltMissHit61WsShakeStop@0x004CCF00` | `worldstone shake` | calls `fn:sub_00476AF0_ClientScreenShakeStop@0x00476AF0`; no RNG | [I] |
| 62 | `fn:sub_004D2AF0_CltMissHit62BaalLight@0x004D2AF0` | `baal taunt lightning control` | `CltHitSubMissile1`, `cHitPar1`; stack-seeded `RNG_Range` | [I] |
| 63 | `fn:sub_004D2C10_CltMissHit63BaalPoison@0x004D2C10` | `baal taunt poison control` | `CltHitSubMissile1`, `cHitPar1` (`0x004CEFE0`); no direct RNG | [I] |
| 64 | `fn:sub_004CF150_CltMissHit64Unused@0x004CF150` | *(unused)* | `CltHitSubMissile1`, `cHitPar1`; no direct RNG | [I] |

## Outputs

- **Client-local unit entries (`B1`, `B2`)**: monotonic GUIDs (`g_ClientLocalUnitIdSeq`) with `flags |= 0x600000` partitioned into `g_ClientLocalUnitHash` (`0x007A5270`), never colliding with server unit IDs in `g_ClientServerUnitHash` (`0x007A5E70`). [C] (`fn:sub_00466730_ClientUnitCreateLocal@0x00466730`, `fn:sub_00463A50_ClientUnitHashInsert@0x00463A50`, `run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`)
- **Client visual side effects (`C1..C5`, `E..H`)**: spawned local client missiles, attached unit overlays, dynamic light radius updates, sound playback requests, and viewport camera shake — with zero writes to any server game or unit seed. [C] dispatchers & verified handlers (`run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`), [I] remaining catalogue bodies (`0x004C5F30..0x004F4D90`)

## Worked example

1. **Bit-21 local vs server unit hash partition (`run:2026-12-20-client-visuals` & `run:2026-12-20-clt-effects-emu`):**
   - When `CltVisSor` casts `Blizzard` and `Frozen Orb`, `ClientUnitCreateLocal` increments `g_ClientLocalUnitIdSeq` (`1 300/1 300` live calls) and sets `flags |= 0x600000`. `ClientUnitHashInsert` routes all `1 366` `bit-21 = 1` units to `g_ClientLocalUnitHash` (`0x007A5270`) and all `587` `bit-21 = 0` S2C server units to `g_ClientServerUnitHash` (`0x007A5E70`); on missile hit/expiry, `CltMissileHit` removes all `868` expired local missiles via `ClientUnitRemoveLocal` (`0x00465F00`). Ignoring bit 21 fails all `1 366` live inserts (`6` emulated inserts). [C] (`fn:sub_00466730_ClientUnitCreateLocal@0x00466730`, `fn:sub_00463A50_ClientUnitHashInsert@0x00463A50`, `fn:sub_00465F00_ClientUnitRemoveLocal@0x00465F00`, `run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`)
2. **Blizzard inclusive shard pick and Glacial Spike 2-step shard scatter (`run:2026-12-20-client-visuals`, `r78p3-s1-78105-sor-eldritch.log`):**
   - Across `61/61` live Blizzard shard hits, `CltMissHit19Blizzard` draws `sub1 + RNG_RangeB(&missile.seed, sub2 − sub1 + 1)` on client `missile+0x20` (`pGame = 0`); dropping `+ 1` fails `37/61` live hits (`9/17` emulated).
   - Across `4/4` live Glacial Spike hits against Eldritch's pack, `CltMissHit14FreezingArrow` steps `missile+0x20` twice (`pat = seed1 mod 3`, `rot = seed2 & 7`) into `g_FreezingShardPatterns`; a 1-step mutation fails `4/4` live hits (`12/13` emulated).
   - Across `2/2` live Fire Ball hits, `CltMissHit01Explode` spawns hardcoded missile ID `0x109` (`265` `fireexplosion2`). [C] (`fn:sub_004CFC80_CltMissHit19Blizzard@0x004CFC80`, `fn:sub_004CF640_CltMissHit14FreezingArrow@0x004CF640`, `fn:sub_004CF250_CltMissHit01Explode@0x004CF250`, `run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`)

## Reimplementation notes

- **Client-local units are partitioned from server units by `flags (+0xC4)` bit 21 (`0x200000`), and `g_ClientLocalUnitIdSeq` wraps `0xFFFFFFFF → 0`.** `ClientUnitHashInsert` splits bit-21 `1` into `g_ClientLocalUnitHash` (`0x007A5270`) and `0` into `g_ClientServerUnitHash` (`0x007A5E70`) with descending-GUID chains (`+0xE4`), and `CltMissileHit` splits removal on the same bit. [C] (`fn:sub_00466730_ClientUnitCreateLocal@0x00466730`, `fn:sub_00463A50_ClientUnitHashInsert@0x00463A50`, `fn:sub_004D2D70_CltMissileHit@0x004D2D70`, `run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`)
- **`Baal Corpse Explode` (`id = 285`) has `cltstfunc = 82` (OOB `≥ 70`, skipped), while `g_CltSkillDoFuncs[82]` (`0x004F1430`) is its unreachable do-function.** `0x004F1430` hardcodes skill `285`'s record offset (`0x27CCC`), proving row `285` placed `82` in `cltstfunc` instead of `cltdofunc`. [I] (`0x004C6450`, `fn:sub_004F1430_CltSkillDo82BaalCorpseUnused@0x004F1430`)
- **`CltSkillDo` overrides `cltdofunc` with `ItemCltEffect` strictly when `isItemCast ≠ 0` and `ItemCltEffect > 1` (not `≥ 1`), and `CltSkillPrgFinisher` omits `< 130` inside its `prgstack` loop.** [C] `ItemCltEffect > 1` (`fn:sub_004C6680_CltSkillDo@0x004C6680`, `run:2026-12-20-clt-effects-emu`), [I] `prgstack` missing `< 130` (`fn:sub_004C6AC0_CltSkillPrgFinisher@0x004C6AC0`, `0x004C6C1B`)
- **`CltMissileDo` dispatches via `jmp eax` with no `NULL` check (`slots 69..90` are `NULL`), whereas `CltMissileHit` checks `≠ NULL` and safely skips `desertfireball` (`pCltHitFunc = 11`) and row `568` (`*16` = `-584`).** [C] (`fn:sub_004D2C70_CltMissileDo@0x004D2C70`, `0x004D2D5D`, `fn:sub_004D2D70_CltMissileHit@0x004D2D70`, `0x004D2F22`, `run:2026-12-20-clt-effects-emu`)
- **`Missiles.CHitCalc1` (`+0x8C`) has zero client readers.** `CltMissHit12Immolation` (`immolationarrow`, the sole stock row setting `CHitCalc1`) instead evaluates `SHitCalc1` (`+0x88`). [I] (`fn:sub_004CF500_CltMissHit12Immolation@0x004CF500`, `0x004CF5A0`, `tbl:Missiles.txt:SHitCalc1`)
- **`CltMissHit01Explode` hardcodes `0x109` (`fireexplosion2`), and `mhit[26]`/`mhit[46]` read server `HitSubMissile1` (`+0x24`).** `CltMissHit01Explode` checks `CltHitSubMissile1 ≥ 0` only as a boolean gate and pushes `0x109` (`265`); `CltMissHit26FistHeavens` gates on server `HitSubMissile1 ≥ 0` before spawning `CltHitSubMissile1`, and `CltMissHit46CatapultCharged` spawns `HitSubMissile1` directly. [C] hardcoded `0x109` (`fn:sub_004CF250_CltMissHit01Explode@0x004CF250`, `run:2026-12-20-client-visuals`), [I] `HitSubMissile1` reads (`fn:sub_004D0060_CltMissHit26FistHeavens@0x004D0060`, `fn:sub_004CCD20_CltMissHit46CatapultCharged@0x004CCD20`)
- **64-spoke nova helper `0x004C70D0` XORs flag `0x4000` (suppress light) on every alternate spoke of `0xB0` (`diabfire`), and `0x004C7000` steps an inline LCG (`mod 6 = 0`) on `caster+0x20` when `cltmissileb ≠ −1`.** [I] (`0x004C70D0`, `0x004C7000`, `fn:sub_004E34E0_CltSkillDo25SelfNova@0x004E34E0`)
- **`ClientMissileFlicker` updates light radius only when `(frameFp & 0x300) = 0` (every 4 frames), and `ClientMissilePierceInit` predicts pierce on an ephemeral stack seed (forced `0` for remote players).** [C] flicker mask `0x300` (`fn:sub_004CD1C0_ClientMissileFlicker@0x004CD1C0`, `run:2026-12-20-clt-effects-emu`), [I] stack-seed pierce (`fn:sub_004CD420_ClientMissilePierceInit@0x004CD420`, `0x004CD4B1`)
- **`CltMissHit19Blizzard` draws an inclusive range `[CltHitSubMissile1, CltHitSubMissile2]`, and `CltMissHit14FreezingArrow` advances `missile+0x20` by two inline LCG steps (`seed1 mod 3`, `seed2 & 7`).** [C] (`fn:sub_004CFC80_CltMissHit19Blizzard@0x004CFC80`, `fn:sub_004CF640_CltMissHit14FreezingArrow@0x004CF640`, `run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`)

## Evidence

- [docs/findings/client/0004-clt-skills-dispatch-and-start.md](../../findings/client/0004-clt-skills-dispatch-and-start.md)
- [docs/findings/client/0005-clt-skill-do-and-prg.md](../../findings/client/0005-clt-skill-do-and-prg.md)
- [docs/findings/client/0006-clt-missile-do-and-hit.md](../../findings/client/0006-clt-missile-do-and-hit.md)
- [docs/findings/client/experiments.md](../../findings/client/experiments.md) (`run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`)
- [docs/tables/Skills.md](../../tables/Skills.md), [docs/tables/Missiles.md](../../tables/Missiles.md), [docs/tables/States.md](../../tables/States.md)
- [tools/clt_skills_survey.py](../../../tools/clt_skills_survey.py) (`tools/gate/baselines/clt_skills.txt`)

## Open questions

- [L] **Live harness execution of unexercised `Clt*` catalogue bodies.** Core dispatchers, bit-21 local unit hash isolation, `ItemCltEffect`, `st[7]`, `mhit[1, 14, 19]`, and `21` representative live handlers are confirmed; the remaining `243` catalogue bodies are statically read and verified for RNG isolation (`0` D2Game server reachability).
