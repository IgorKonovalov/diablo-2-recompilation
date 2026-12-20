# Client skill/missile dispatch, local missile ID isolation, and `cltstfunc` catalogue

> **Subsystem:** `client/effects`  **Plan:** [0078](../../plans/done/0078-client-visuals-cof-overlays-palettes.md) Phases 2c & 3  **Status:** complete  **Binary:** `Game.exe` 1.14d (`631066c1…adaaf`, image base `0x00400000`)

Companion catalogues for the remaining three dispatch tables:
- [0005-clt-skill-do-and-prg.md](0005-clt-skill-do-and-prg.md) — all `96` non-null `g_CltSkillDoFuncs` entries (`74` `cltdofunc`, `12` `cltprgfunc1..3`, `2` `ItemCltEffect`, `6` `States.cltactivefunc`, `3` unused) plus `g_CltStateEventFuncs[1]`.
- [0006-clt-missile-do-and-hit.md](0006-clt-missile-do-and-hit.md) — all `68` non-null `g_CltMissileDoFuncs` entries (`65` stock + `3` unused) and all `47` non-null `g_CltMissileHitFuncs` entries (`45` stock + `id=11` `NULL` quirk + `2` unused).

## Answer (summary)

- `[I]` **Five client effect dispatch tables** live in `.data` of `Game.exe`: `data:g_CltSkillStFuncs@0x00727A90` (bound `70` at `data:g_CltSkillStFuncsCount@0x00727A8C`, `53` non-null), `data:g_CltSkillDoFuncs@0x00727BA8` (bound `130` at `data:g_CltSkillDoFuncsCount@0x00727DB0`, `96` non-null), `data:g_CltStateEventFuncs@0x00727DB4` (immediate bound `< 2`, `1` non-null), `data:g_CltMissileDoFuncs@0x0072A398` (bound `91` at `data:g_CltMissileDoFuncsCount@0x0072A34C`, `68` non-null), and `data:g_CltMissileHitFuncs@0x0072A508` (bound `81` at `data:g_CltMissileHitFuncsCount@0x0072A504`, `47` non-null). Across all four main tables, all `264` non-null slots point to distinct functions (`0` shared pointers) (`0x004C6450`, `0x004C66CF`, `0x004C7C6B`, `0x004D2D4A`, `0x004D2F13`).
- `[C]` **Plan 0078 Open Question #2 resolved (client-only missile ID & hash isolation, ADR-0015 + live):** `fn:sub_00466730_ClientUnitCreateLocal@0x00466730` allocates client-local IDs by incrementing `data:g_ClientLocalUnitIdSeq@0x00711F30` (wrapping `0xFFFFFFFF → 0`) and setting `flags |= 0x600000` (`10/10` emulated; `1 300/1 300` live calls, `0` mismatches), and `fn:sub_00463A50_ClientUnitHashInsert@0x00463A50` partitions units by `unit->flags (+0xC4)` bit 21 (`0x200000`) between `data:g_ClientLocalUnitHash@0x007A5270` and `data:g_ClientServerUnitHash@0x007A5E70` (each `6 × 128 × 4 = 0xC00` B, buckets chained via `unit+0xE4` in strictly descending GUID order; `10/10` emulated; `1 953/1 953` live inserts — `1 366` local bit-21=1 + `587` server bit-21=0, `ignore_bit21` fails `1 366`). `fn:sub_00465F00_ClientUnitRemoveLocal@0x00465F00` removes every expired local client missile (`868/868` live local missile removals, `0` via `fn:sub_00465EE0_ClientUnitRemoveServer@0x00465EE0`). (run:2026-12-20-clt-effects-emu, run:2026-12-20-client-visuals) `[I]` `fn:sub_004CD540_ClientMissileCreate@0x004CD540` internal velocity/pierce setup remains a static reading.
- `[C]` **Core dispatchers verified by ADR-0015 emulation (`run:2026-12-20-clt-effects-emu`, `104/104`) and live client gdb sessions (`run:2026-12-20-client-visuals`, `0` mismatches, all dispatched units have `pGame == 0`):**
  - `fn:sub_004C6140_CltSkillStart@0x004C6140`: `4/4` live `g_CltSkillStFuncs` dispatches (`Whirlwind` `st[31]`, `Resurrect` `st[39]`, `Imp Teleport` `st[48]`).
  - `fn:sub_004C6680_CltSkillDo@0x004C6680`: `13/13` emulated (bounds `[0, 130)` and `isItemCast != 0 && ItemCltEffect > 1` override) + `19/19` live dispatches (`do[25, 26, 28, 29, 45, 74]`, including `Nova` `item_clt = 10` keeping `cltdofunc = 25` on non-item cast); `fn:sub_004C72F0_CltStateCltDoTick@0x004C72F0`: `385/385` live `States.cltactivefunc` dispatches (`shiverarmor` `do[87]`).
  - `fn:sub_004D2C70_CltMissileDo@0x004D2C70`: `8/8` emulated (`Town` bit, `0 < pCltDoFunc < 91`, `jmp eax` with no `NULL` check) + `838/838` live dispatches across `6` `pCltDoFunc` handlers (all `flags & 0x200000 != 0`).
  - `fn:sub_004D2D70_CltMissileHit@0x004D2D70`: `7/7` emulated (`0 < (s16)pCltHitFunc < 81`, `desertfireball` `NULL` slot `11`, bit-21 remove split) + `87/87` live dispatches across `5` `pCltHitFunc` handlers.
  - `fn:sub_004CD1C0_ClientMissileFlicker@0x004CD1C0` (`16/16` emulated, `0` live hits) and `fn:sub_004F23E0_CltSkillSt07Cloak@0x004F23E0` (`10/10` emulated, `0` live hits) remain `[C]` by ADR-0015 I/O map only.
- `[I]` **Complete RNG seed isolation:** A binary-wide `RngCallGraph` trace across all `264` table entries + `11` dispatchers/creators (`workspace/logs/r78p2c/rng_callgraph.txt`, `2 233` reachable functions, `97` RNG-stepping functions) reaches **`0`** functions in the D2Game server range (`0x0052E000..0x005FE000`). Every client RNG draw steps only a client unit's own `+0x20` seed, the client room seed (`room+0x6C` via `sub_00465FD0_UnitInit`), the local player's client `+0x20` seed (for overlay/sound selection), or an ephemeral stack seed (e.g., `fn:sub_004CD420_ClientMissilePierceInit@0x004CD420` predicts pierce count `0..4` on a local stack seed from base stat `328` without mutating any unit seed).
- `[I]` **Notable `cltstfunc` quirk:** Stock skill `285` (`Baal Corpse Explode`) has `cltstfunc = 82`, which exceeds `g_CltSkillStFuncsCount = 70` (`0x004C6450`) and is silently skipped; meanwhile `g_CltSkillDoFuncs[82]` (`0x004F1430`) is an orphaned corpse-explosion client do-function ([0005](0005-clt-skill-do-and-prg.md#7-unused-and-orphaned-slots-do65-80-82)).

## Leads used

- [tools/clt_skills_survey.py](../../../tools/clt_skills_survey.py) and gate baseline [clt_skills.txt](../../../tools/gate/baselines/clt_skills.txt) (`sk_cltst=51`, `sk_cltdo=74`, `sk_cltprg=12`, `sk_do_union=86`, `sk_itemclt=2`, `ms_cltdo=65`, `ms_clthit=46`).
- [skills/dispatch.md](../../specs/skills/dispatch.md) and [skills/missiles.md](../../specs/skills/missiles.md) for server-side counterpart conventions (`SKILLS_SrvStart`, `SKILLS_SrvDo`, `MISSILE_Create`).
- [net/0002-server-messages.md](../net/0002-server-messages.md) for S2C handlers `sub_0045DE80_CltPkt99SkillTrigUnit`, `sub_0045DEC0_CltPkt9ASkillTrigXY`, `sub_0045E6D0_CltPkt73MissileData`.
- [docs/tables/Skills.md](../../tables/Skills.md) and [docs/tables/Missiles.md](../../tables/Missiles.md) for verified `.bin` record offsets.
- No external decompiled code used.

## Functions

### Dispatchers, unit-hash machinery, and shared client helpers (`33` new functions)

| Address | Symbol | Role | Tag |
|---|---|---|---|
| `0x00463940` | `sub_00463940_ClientUnitHashLookup` | Searches bucket `(guid & 0x7F)` in a client unit hash table (`+0xE4` next chain) | `[C]` in `0x00463A50` (`run:2026-12-20-clt-effects-emu`); callers `[I]` |
| `0x00463990` | `sub_00463990_ClientUnitFindByGuid` | Looks up `(type, guid)` in `g_ClientServerUnitHash` (`0x007A5E70`) | `[I]` |
| `0x004639B0` | `sub_004639B0_ClientUnitFindLocal` | Looks up `(type, guid)` in `g_ClientLocalUnitHash` (`0x007A5270`) | `[I]` |
| `0x004639D0` | `sub_004639D0_ClientUnitFindOwner` | Resolves `unit+0x94/0x98` owner (type `3` → local hash `0x007A5870`; else server hash) when `flagsEx (+0xC8)` bit 10 set | `[C]` empty-owner path (`run:2026-12-20-clt-effects-emu`); lookup `[I]` |
| `0x00463A50` | `sub_00463A50_ClientUnitHashInsert` | Inserts unit into local (`flags & 0x200000`) or server hash in descending GUID order; returns `0` on duplicate (`10/10` emu; `1 953/1 953` live) | `[C]` (`run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`) |
| `0x00465EE0` | `sub_00465EE0_ClientUnitRemoveServer` | Removes a server-synced unit from `g_ClientServerUnitHash` and frees it | `[I]` |
| `0x00465F00` | `sub_00465F00_ClientUnitRemoveLocal` | Removes a client-local unit from `g_ClientLocalUnitHash` and frees it (`868/868` live local missile removals) | `[C]` (`run:2026-12-20-client-visuals`) |
| `0x00465F20` | `sub_00465F20_ClientUnitRegister` | Calls `sub_00463A50_ClientUnitHashInsert`, updates spatial room list and display lists | `[I]` |
| `0x00466730` | `sub_00466730_ClientUnitCreateLocal` | Increments `g_ClientLocalUnitIdSeq` (wrapping `-1 → 0`), sets `flags |= 0x600000`, creates local client unit (`10/10` emu; `1 300/1 300` live) | `[C]` (`run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`) |
| `0x00476A80` | `sub_00476A80_ClientScreenShake` | Sets client viewport camera shake amplitude and duration (used by Stomp, Horadric Staff, Anya, Duriel, Diablo, Worldstone) | `[I]` |
| `0x00476AF0` | `sub_00476AF0_ClientScreenShakeStop` | Clears active camera shake (`CltMissHit61` `worldstone shake`) | `[I]` |
| `0x00480C10` | `sub_00480C10_ClientSkillStartPacket` | Handles S2C `0x4C`/`0x4D` skill-cast start notification; invokes `0x004C6EB0`/`0x004C6F40` | `[I]` |
| `0x004C57B0` | `sub_004C57B0_CltSkillCreateMissile` | Creates `Skills.cltmissile` (or `cltmissilea..d`) aimed at target unit or `(x, y)` via `0x004CD540` | `[I]` |
| `0x004C6140` | `sub_004C6140_CltSkillStart` | Client skill start dispatcher: LOS/town checks, `g_CltSkillStFuncs[id]` (`0 <= id < 70`), start sounds, `castoverlay`, pre-cast light (`4/4` live dispatches) | `[C]` dispatch (`run:2026-12-20-client-visuals`); LOS/sound `[I]` |
| `0x004C6680` | `sub_004C6680_CltSkillDo` | Client skill do dispatcher: `cltmissile` spawn, `ItemCltEffect > 1` override, `g_CltSkillDoFuncs[id]` (`0 <= id < 130`), sounds/overlay (`13/13` emu; `19/19` live) | `[C]` dispatch & override (`run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`); rest `[I]` |
| `0x004C6930` | `sub_004C6930_CltSkillPrgSingle` | Dispatches `Skills.cltprgfunc1 (+0xF6)` via `g_CltSkillDoFuncs` (`< 130`) with temporary target/XY/`initSeed` | `[I]` |
| `0x004C6AC0` | `sub_004C6AC0_CltSkillPrgFinisher` | Dispatches Assassin progressive charges `cltprgfunc1..3` (`prgstack` loop omits `< 130` check at `0x004C6C1B`) | `[I]` |
| `0x004C6EB0` | `sub_004C6EB0_CltSkillStartTarget` | Sets unit target GUID/type and invokes `sub_004C6140_CltSkillStart` | `[I]` |
| `0x004C6F40` | `sub_004C6F40_CltSkillStartXY` | Sets target `(x, y)` and invokes `sub_004C6140_CltSkillStart` | `[I]` |
| `0x004C72F0` | `sub_004C72F0_CltStateCltDoTick` | Per-frame client state tick: iterates `DataTables+0x184` and dispatches `States.cltactivefunc (+0x34)` via `g_CltSkillDoFuncs` (`385/385` live) | `[C]` (`run:2026-12-20-client-visuals`) |
| `0x004C7C40` | `sub_004C7C40_CltStateRegisterEvent` | Registers `g_CltStateEventFuncs[States.clteventfunc]` (`< 2`) onto client unit event list (`+0x90`) | `[I]` |
| `0x004CA060` | `sub_004CA060_CltSkillTrigger` | Item/proc client effect runner (S2C `0x99`/`0x9A`): plays `ItemCastSound`/`ItemCastOverlay`, calls `sub_004C6680_CltSkillDo(..., isItemCast)` | `[I]` |
| `0x004CA200` | `sub_004CA200_CltSkillTriggerUnit` | Wrapper called by `sub_0045DE80_CltPkt99SkillTrigUnit` → `sub_004CA060_CltSkillTrigger` | `[I]` |
| `0x004CA230` | `sub_004CA230_CltSkillTriggerXY` | Wrapper called by `sub_0045DEC0_CltPkt9ASkillTrigXY` → `sub_004CA060_CltSkillTrigger` | `[I]` |
| `0x004CD1C0` | `sub_004CD1C0_ClientMissileFlicker` | Modulates missile light radius by `Light + RNG_RangeB(&missile->seed, Flicker)` every 4 frames (`frameFp & 0x300 == 0`) | `[C]` up to `0x00474290` (`run:2026-12-20-clt-effects-emu`) |
| `0x004CD310` | `sub_004CD310_ClientMissilePierceConsume` | Decrements client missile stat `328` (`pierce_idx`) on unit hit; suppresses local destroy while `> 0` | `[I]` |
| `0x004CD390` | `sub_004CD390_ClientMissileDestroy` | Stops `TravelSound`, frees light, removes missile from local (`0x00465F00`) or server (`0x00465EE0`) hash by `flags & 0x200000` | `[I]` |
| `0x004CD420` | `sub_004CD420_ClientMissilePierceInit` | Predicts pierce count `0..4` on an ephemeral stack seed initialized from caster base stat `328` (`0` for remote players) | `[I]` |
| `0x004CD540` | `sub_004CD540_ClientMissileCreate` | Master client missile creator: `0x00466730`, velocity `× 75 / 100` after Slow Missiles, `0x004CD420` pierce, light/sound, optional `RNG_Range(&m->seed, 64)` dir | `[I]` |
| `0x004CDBA0` | `sub_004CDBA0_ClientMissileCreateSub` | Spawns a child client missile at parent missile's `(x, y)` inheriting owner/skill/level via `0x004CD540` | `[I]` |
| `0x004CDC30` | `sub_004CDC30_ClientMissileCreateLob` | Spawns a lobbed parabolic client missile (sets Z height & velocity) via `0x004CD540` | `[I]` |
| `0x004D2C70` | `sub_004D2C70_CltMissileDo` | Per-frame client missile dispatcher: `Flicker`, `Town` check, `g_CltMissileDoFuncs[pCltDoFunc]` (`0 < id < 91`, no null check; `8/8` emu; `838/838` live) | `[C]` (`run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`) |
| `0x004D2D70` | `sub_004D2D70_CltMissileHit` | Client missile hit/end dispatcher: `NextHit` state `86`, pierce, `g_CltMissileHitFuncs[id]` (`0 < id < 81`, null-checked), `HitSound`, `ExplosionMissile`, bit-21 remove (`7/7` emu; `87/87` live) | `[C]` dispatch & bit-21 remove (`run:2026-12-20-clt-effects-emu`, `run:2026-12-20-client-visuals`); `NextHit`/pierce `[I]` |

### `g_CltSkillStFuncs` entries (`53` non-null functions; `50` in-bounds stock + `3` unused)

All `53` non-null functions of `data:g_CltSkillStFuncs@0x00727A90` are catalogued in [§ 5](#5-catalogue-of-all-51-stock-cltstfunc-ids-and-3-unused-slots) below (every entry `[I]` except `fn:sub_004F23E0_CltSkillSt07Cloak@0x004F23E0`, whose I/O map is `[C]` under `run:2026-12-20-clt-effects-emu`).

## Walkthrough

### 1. Client dispatch architecture and S2C entry points

```mermaid
flowchart TD
    S2C4C["S2C 0x4C/0x4D (0x00480C10)"] --> StWrap["CltSkillStartTarget/XY (0x004C6EB0/0x004C6F40)"]
    StWrap --> CltSt["CltSkillStart (0x004C6140)"]
    CltSt --> StTbl["g_CltSkillStFuncs (0x00727A90, bound 70)"]
    Anim["Anim action frame"] --> CltDo["CltSkillDo (0x004C6680)"]
    S2C99["S2C 0x99/0x9A (0x0045DE80/0x0045DEC0)"] --> Trig["CltSkillTrigger (0x004CA060)"]
    Trig --> CltDo
    Prg["CltSkillPrgSingle/Finisher (0x004C6930/0x004C6AC0)"] --> DoTbl["g_CltSkillDoFuncs (0x00727BA8, bound 130)"]
    StTick["CltStateCltDoTick (0x004C72F0)"] --> DoTbl
    CltDo --> DoTbl
    CltDo --> MissCreate["ClientMissileCreate (0x004CD540)"]
    S2C73["S2C 0x73 (0x0045E6D0)"] --> MissCreate
    MissCreate --> LocalAlloc["ClientUnitCreateLocal (0x00466730, seq 0x00711F30)"]
    LocalAlloc --> HashIns["ClientUnitHashInsert (0x00463A50)"]
    HashIns -->|"flags bit 21 = 1"| LocHash["g_ClientLocalUnitHash (0x007A5270)"]
    HashIns -->|"flags bit 21 = 0"| SrvHash["g_ClientServerUnitHash (0x007A5E70)"]
    MissTick["Client missile tick"] --> MDo["CltMissileDo (0x004D2C70)"]
    MDo --> MDoTbl["g_CltMissileDoFuncs (0x0072A398, bound 91)"]
    MissEnd["Client missile hit/end"] --> MHit["CltMissileHit (0x004D2D70)"]
    MHit --> MHitTbl["g_CltMissileHitFuncs (0x0072A508, bound 81)"]
```

- `[I]` **Table summary (`0x004C6450`, `0x004C66CF`, `0x004C7C6B`, `0x004D2D4A`, `0x004D2F13`):**

  | Table symbol | Base VA | Bound global / imm | Bound | Non-null | Stock IDs | Notable table quirks |
  |---|---|---|---:|---:|---:|---|
  | `data:g_CltSkillStFuncs@0x00727A90` | `0x00727A90` | `0x00727A8C` | `70` | `53` | `51` (`50` + `1` OOB) | Stock skill `285` (`Baal Corpse Explode`) has `cltstfunc = 82 >= 70` (skipped); unused `10, 16, 43` |
  | `data:g_CltSkillDoFuncs@0x00727BA8` | `0x00727BA8` | `0x00727DB0` | `130` | `96` | `87` skill + `6` state | Shared by `cltdofunc` (`74`), `cltprgfunc1..3` (`12`), `ItemCltEffect` (`10, 96`), `States.cltactivefunc` (`85..90`); unused `65, 80, 82` |
  | `data:g_CltStateEventFuncs@0x00727DB4` | `0x00727DB4` | imm `< 2` | `2` | `1` | `1` (`chillingarmor`) | Slot `1` = `0x004E3D70` (`States.clteventfunc = 1`) |
  | `data:g_CltMissileDoFuncs@0x0072A398` | `0x0072A398` | `0x0072A34C` | `91` | `68` | `65` | **No null check before `jmp eax`** (`0x004D2D5D`); slots `69..90` are `NULL`; unused `12, 14, 67` |
  | `data:g_CltMissileHitFuncs@0x0072A508` | `0x0072A508` | `0x0072A504` | `81` | `47` | `46` (`45` + `1` NULL) | Slot `11` (`desertfireball`) is `NULL` (safely skipped); row `568` `*16` (`-584`) rejected by `s16 > 0`; unused `4, 64` |

- `[I]` **`fn:sub_004C6140_CltSkillStart@0x004C6140`:** Validates `skillId` in `[0, SkillsCount)`. If `LineOfSight (+0x18F)` is `1..5`, runs a collision line test (`0x00645950`); any other non-zero value rejects. Checks town legality (`InTown` `+0x05` bit 0). Sets animation mode/sequence (`0x004C58A0`), clears prior skill state, then tests `0 <= (s16)cltstfunc (+0xF2) < g_CltSkillStFuncsCount (70)` and non-null (`0x004C643A..0x004C646B`). If `g_CltSkillStFuncs[id]` returns `0`, clears the unit's used skill (`0x00620210`) and aborts if `stsuccessonly` (`+0x05` bit 4) is set. Plays `stsound (+0xFC)` (or `ItemCastSound +0x122` when `itemGuid != -1`), optional `weaponsnd` (`+0x05` bit 6), `stsoundclass (+0xFE)`, spawns `castoverlay (+0x106)` (or `ItemCastOverlay +0x124`) mode `2`, and attaches pre-cast light from `cltmissile (+0xE8)` via `0x004C5680`.
- `[C]` **`fn:sub_004C6680_CltSkillDo@0x004C6680` (bounds & `ItemCltEffect` override, `run:2026-12-20-clt-effects-emu`):** Entry checks `0 <= skillId < SkillsCount` and `0 <= (s16)cltdofunc (+0xF4) < 130` (`0x004C66C0..0x004C66D5`), returning `0` immediately on failure. `[I]` If `(s16)cltmissile (+0xE8) > 0`, spawns it via `fn:sub_004CDC30_ClientMissileCreateLob@0x004CDC30` (`lob` `+0x04` bit 1) or `fn:sub_004C57B0_CltSkillCreateMissile@0x004C57B0` and sets `caster->flags (+0xC4) |= 0x40`. `[C]` It then chooses `idx = (isItemCast != 0 && (s16)ItemCltEffect (+0x16C) > 1) ? ItemCltEffect : cltdofunc`; if `0 <= idx < 130` and `g_CltSkillDoFuncs[idx] != NULL`, it calls `g_CltSkillDoFuncs[idx](caster, skillId, level)`, otherwise it sets `caster->flags |= 0x40` and proceeds to clear pre-cast light (`0x00643A00`). `[I]` Post-dispatch plays `dosound (+0x100)`, `tgtsound (+0x10A)`, spawns `tgtoverlay (+0x108)` mode `2`, and applies local-player cast delay when `EvalCalc(rec+0x190) > 0`.
- `[I]` **`fn:sub_004C6930_CltSkillPrgSingle@0x004C6930` & `fn:sub_004C6AC0_CltSkillPrgFinisher@0x004C6AC0`:** `0x004C6930` dispatches `cltprgfunc1 (+0xF6)` through `g_CltSkillDoFuncs` (`< 130`). `0x004C6AC0` releases Assassin progressive charges (`cltprgfunc1..3` at `+0xF6..+0xFA`); when `prgstack` (`+0x04` bit 7) is set, its loop `i = 0..charges-2` (`0x004C6C1B..0x004C6C4C`) checks `g_CltSkillDoFuncs[idx] != NULL` **without checking `idx < 130`**, then dispatches the final charge `cltprgfunc[charges-1]` with the full `[0, 130)` check, `cltmissile`, sounds, and overlays.
- `[I]` **`fn:sub_004CA060_CltSkillTrigger@0x004CA060`:** Called by `sub_0045DE80_CltPkt99SkillTrigUnit` (`0x004CA200`) and `sub_0045DEC0_CltPkt9ASkillTrigXY` (`0x004CA230`) on server-triggered item/proc casts; plays `ItemCastSound (+0x122)` and `ItemCastOverlay (+0x124)` mode `2`, then calls `sub_004C6680_CltSkillDo(..., isItemCast)`.

### 2. Client-only missile creation, ID isolation, and pierce prediction (Plan 0078 Open Question #2)

- `[C]` **Monotonic local ID allocator (`fn:sub_00466730_ClientUnitCreateLocal@0x00466730`, `run:2026-12-20-clt-effects-emu`):** Increments `data:g_ClientLocalUnitIdSeq@0x00711F30` (`.data`, initialized to `1`), wrapping `0xFFFFFFFF → 0`, then dispatches `unitType == 1` (client-local monster) to `0x00466360` and all other types (including `unitType == 3`, missiles) to `0x00620290` (`UNIT_Alloc`). `[I]` `0x004667A4..0x00466810` sets `unit->flags (+0xC4) |= 0x600000` (bit 21 = client-local, bit 22 = client-only cosmetic), initializes the unit via `sub_00465FD0_UnitInit` (seeding `unit+0x20` from the **client** room seed `clientRoom+0x6C`), and registers it via `fn:sub_00465F20_ClientUnitRegister@0x00465F20`.
- `[C]` **Strict hash-table partition (`fn:sub_00463A50_ClientUnitHashInsert@0x00463A50`, `run:2026-12-20-clt-effects-emu`):** Tests `(unit->flags (+0xC4) >> 21) & 1`:
  - `1` → `data:g_ClientLocalUnitHash@0x007A5270` (`6 types × 128 buckets × 4 B = 0xC00 B`, bucket `type * 0x200 + (guid & 0x7F) * 4`).
  - `0` → `data:g_ClientServerUnitHash@0x007A5E70` (`0xC00 B`, same geometry).
  - Bucket chains link via `unit+0xE4` in strictly descending GUID order; `fn:sub_00463940_ClientUnitHashLookup@0x00463940` rejects a duplicate GUID in the same table by returning `0`.
  - `[I]` Consequently, client-local missiles (both local skill creations and S2C `0x73` `sub_0045E6D0_CltPkt73MissileData` spawns) live exclusively in `0x007A5270` and **cannot collide** with S2C server unit IDs in `0x007A5E70`. `fn:sub_004639D0_ClientUnitFindOwner@0x004639D0` similarly routes `ownerType == 3` to `0x007A5870` (`0x007A5270 + 3*0x200`) and all other owner types to `0x007A5E70`.
- `[I]` **Master client missile creator (`fn:sub_004CD540_ClientMissileCreate@0x004CD540`):**
  1. Allocates the client missile via `0x00466730`, attaches owner (`+0x94/+0x98`, `flagsEx |= 0x400`), skill/level (`missileData+0x0A/+0x0C`), and lifetime `LevRange * level + Range` (or caller override).
  2. Computes velocity `((VelLev * level) / 8 + Vel) << 8`, scales by Slow Missiles (state `87` stat `161`) if `CanSlow`, and multiplies by **`75 / 100`** (`0x004CD7BC`, matching the server `× 75 / 100` factor).
  3. Calls `fn:sub_004CD420_ClientMissilePierceInit@0x004CD420`: if `Missiles.Pierce` (`+0x04` bit 2) is set and owner is player/monster, sums caster stats `166` (`skill_pierce`) and `156` (`item_pierce`), initializes a **stack-local seed** via `RNG_SeedInit(&localSeed, baseStat328)` (where stat `328` = `pierce_idx`, forced to `0` for remote players at `0x004CD4B1`), rolls up to 4 times (`RNG_Range(&localSeed, 100) < chance`), and stores the count in the missile's stat `328` — mutating **zero** unit or game seeds.
  4. Attaches light (`Light`, `Red`, `Green`, `Blue`), starts `TravelSound`, and if creation flag `0x2000` is set draws `RNG_Range(&missile->seed, 64)` for a random initial direction. (S2C `0x73` `sub_0045E6D0_CltPkt73MissileData` additionally draws `RNG_RangeB(&missile->seed, maxFrameFp >> 8)` to randomize start frame.)

### 3. Binary-wide RNG seed isolation audit

- `[I]` `tools/ghidra.sh rngcallgraph` traced from all `264` non-null table functions + `11` dispatchers/creators (`workspace/logs/r78p2c/rng_callgraph.txt`, `sha256: 18af154b…2a`; roots at `data:g_CltSkillStFuncs@0x00727A90`, `data:g_CltSkillDoFuncs@0x00727BA8`, `data:g_CltMissileDoFuncs@0x0072A398`, `data:g_CltMissileHitFuncs@0x0072A508`) visits `2 233` reachable functions and finds `97` RNG-stepping functions (direct LCG `0x6AC690C5` or calls to `RNG_Range` / `RNG_RangeB` / `RNG_SeedInit`):
  - **`0` functions** in the D2Game server address range (`0x0052E000..0x005FE000`) are reachable (the `19` functions in `0x005FE1F0..0x005FFFA0` are D2Cmp sprite-cel loaders reached through `0x006001F0`).
  - Every RNG draw inside client skills/missiles steps exclusively: (a) client `caster+0x20`, (b) client `missile+0x20`, (c) client `room+0x6C` (inside `sub_00465FD0_UnitInit`), (d) local player client `localPlr+0x20` (inside overlay/sound pickers), or (e) ephemeral stack seeds initialized from deterministic values (`caster->initSeed`, `caster->guid + target->guid`, `target->x`, or `pierce_idx`).

### 4. ADR-0015 emulation summary (`run:2026-12-20-clt-effects-emu`)

- `[C]` Emulated `104` cases across `9` unmodified `Game.exe` functions via `tools/clt_effects_emu.py` + `tools/ghidra.sh emuboundary` (`workspace/logs/r78p2c/emu/check.txt`, `104/104` pass, `0` mismatches, `0` untraced reads, `0` untraced writes, `9/9` single-branch negative controls tripping cleanly; see [experiments.md](experiments.md#run2026-12-20-clt-effects-emu)). Scope of `[C]` is the I/O map over declared inputs/memory up to each observed boundary (`0x00463A50` and `0x004F23E0` run to `ret`); caller wiring and post-boundary state remain `[I]`.

### 5. Catalogue of all `51` stock `cltstfunc` IDs (and `3` unused slots)

All `53` non-null entries of `data:g_CltSkillStFuncs@0x00727A90` plus stock OOB `id = 82` (`[I]`, except `st[7]` I/O map `[C]`, `run:2026-12-20-clt-effects-emu`). No `cltstfunc` steps any server seed; only `st[42]` (`Mosquito`) steps RNG directly (on a stack seed initialized from `caster->guid + target->guid`).

#### Family A — Melee, weapon/ammo, and multi-hit start gates (`st[1, 2, 4, 6, 9, 11, 12, 13, 14, 27, 53]`)

- `[I]` **Weapon-swing & throw sound/range setup:** `st[1]` (`Attack`) and `st[2]` (`Throw`, `Left Hand Throw`) call `0x004C54F0` to prime weapon swing/ammo animations (`st[1]` checks melee weapon; `st[2]` checks thrown weapon). `st[4]` (`Left Hand Swing`) sets off-hand swing state. `st[11]` (shared by `19` Amazon bow/javelin skills) validates ranged/javelin weapon via `0x004C54F0`. `st[12]` (`Jab`) validates spear/javelin melee. `st[9]` (`Dragon Tail`) and `st[27]` (`Double Swing`) attach a temporary attack-rate statlist (`stat 68`) via `0x004C7BE0` (`st[27]` reads `cltcalc1 (+0x114)`).
- `[I]` **Multi-hit sequence counters:** `st[6]` (`Dragon Talon`) evaluates `calc1 (+0x138)` for kick count and stores it on the used-skill node. `st[13]` (`Strafe`) evaluates `calc1` + `calc3` for arrow count and primes `0x004C54F0`. `st[14]` (`Fend`) and `st[53]` (`Zeal`, `Fury`) evaluate `calc1`, collect nearby targets (`0x004C5EB0` / `0x004C7BD0`), and store hit count on the skill node.

#### Family B — Target, corpse, state, and cell-placement validation (`st[3, 5, 7, 17, 20, 21, 22, 23, 24, 26, 28, 39, 50, 51]`)

- `[I]` **Corpse/target gates:** `st[3]` (`Unsummon`) checks target is caster's own pet (`0x00479150`/`0x00479180`). `st[5]` (`Psychic Hammer`, `Dragon Flight`) checks valid target unit & room. `st[20]` (`Raise Skeleton`, `Raise Skeletal Mage`), `st[21]` (`Corpse Explosion`, `Poison Explosion`, `NihlathakCorpseExplosion`), `st[26]` (`Find Potion`, `Grim Ward`), `st[28]` (`Find Item`), `st[39]` (`Resurrect`, `Resurrect2`), `st[50]` (`mon death sentry`), and `st[51]` (`fenris rage`) verify a valid target corpse (or monster unit for `st[39]`) and store target coordinates on the used-skill node. `st[23]` (`IronGolem`) verifies a metallic item target in caster's room. `st[24]` (`Revive`) checks revivable corpse and spawns `cltmissilea..c` (`+0xEA..+0xEE`) visual particles via `0x004CD540`.
- `[C]` **State gate:** `fn:sub_004F23E0_CltSkillSt07Cloak@0x004F23E0` (`st[7]`, `Cloak of Shadows`) refuses cast (returns `0`) if `Skills.aurastate (+0x80)` is already active on caster (`run:2026-12-20-clt-effects-emu`).
- `[I]` **Open-cell checks:** `st[17]` (`0x004E39A0`, `Hydra`) and `st[22]` (`0x004F3EB0`, `Bone Wall`, `Bone Prison`) check target subtile room (`sub_00463740_RoomAtSubtile`) and walkability before allowing start.

#### Family C — Movement, charge, leap, burrow, and transformation (`st[25, 29, 30, 31, 32, 33, 35, 36, 37, 38, 41, 45, 48]`)

- `[I]` **Barbarian / Paladin motion (`0x004C9B40`, `0x004C83C0`, `0x004C8D90`, `0x004C9120`):** `st[25]` (`Charge`, `SerpentCharge`) configures charge path, plays `dosound a (+0x102)`, and locks movement flags. `st[29]` (`Leap`), `st[30]` (`Leap Attack`), and `st[31]` (`Whirlwind`) mark landing/path cells (`COLL_PatternMark`), configure client jump/spin velocity, and (`st[31]`) start looping `dosound (+0x100)`.
- `[I]` **Monster burrow/spawn/move (`0x004E0A40`, `0x004E0BD0`, `0x004E0EB0`, `0x004E0FD0`, `0x004E12D0`, `0x004E1720`, `0x004E1E30`):** `st[32]` (`MagottUp`) marks collision and spawns `cltmissilea` burst; `st[33]` (`MagottDown`) unmarks collision (`COLL_PatternUnmark`); `st[36]` (`Nest`, `EvilHutSpawner`) marks spawn cell; `st[35]` (`Swarm Move`) and `st[41]` (`DiabRun`) configure client dash paths; `st[37]` (`Submerge`) and `st[38]` (`Emerge`, `Self-resurrect`) toggle monster draw/mode flags.
- `[I]` **Shapeshift & teleport pre-effects:** `st[45]` (`Wearwolf`, `Wearbear`, `Delerium Change`) checks `aurastate (+0x80)` and spawns `cltoverlaya (+0x110)` (transform) or `cltoverlayb (+0x112)` (undo) via `0x00470390`. `st[48]` (`Teleport 2`, `Baal Teleport`, `Imp Teleport`, `Baal Clone Teleport`) spawns departure `cltmissilea (+0xEA)` at caster.

#### Family D — Channeled streams, pre-cast missiles, overlays, and boss starts (`st[8, 15, 18, 19, 34, 40, 42, 44, 46, 47, 49, 52]`)

- `[I]` **Channeled & pre-cast visuals:** `st[8]` (`Blade Fury`) primes wind-up state (`0x004F2450`). `st[15]` (`Inferno`, `Arctic Blast`) spawns `prgoverlay (+0x10C)` and plays `prgsound (+0x10E)`. `st[18]` (all `13` Necromancer/monster curses) spawns `cltmissilec (+0xEE)` at target/caster via `0x004C5420`. `st[19]` (`Teeth`, `Bone Spear`) spawns `cltmissilec (+0xEE)` hand-glow via `0x004F3680`. `st[34]` (`AndrialSpray`) stores aim vector. `st[40]` (`DiabLight`) evaluates `cltcalc1 (+0x114)` for beam duration/frame count. `st[42]` (`Mosquito`) evaluates `calc1`/`calc2` and draws `RNG_RangeB` on an ephemeral stack seed (`RNG_SeedInit(caster->guid + target->guid)`) for suck-blood frame offset. `st[44]` (`HellMeteor`) spawns falling meteor preamble missiles with Z-motion (`0x004DA1D0`/`0x004DA200`). `st[46]` (`Baal Taunt`) spawns `cltmissile` control and plays `prgsound (+0x10E)`. `st[47]` (all `5` Catapult skills) spawns arcing missile with `cltcalc1 (+0x114)` initial Z-height (`0x004DA1D0..0x004DA350`). `st[49]` (`Vine Attack`, `CorpseCycler`, `VineCycler`) spawns `cltmissilea`/`cltmissileb` using `cltcalc1` (`0x004F04F0`/`0x004F0590`). `st[52]` (`mon inferno sentry`) evaluates `calc2` for stream duration.

#### Family E — Unused slots (`st[10, 16, 43]`) and OOB `id = 82`

- `[I]` `st[10]` (`0x004F2870`): unreferenced Assassin target-check stub. `st[16]` (`0x004E3350`): unreferenced Sorceress target-room/range validator. `st[43]` (`0x004E24D0`): unreferenced monster start spawning `cltmissilea` via `0x004C5420`.
- `[I]` Stock skill `285` (`Baal Corpse Explode`) has `cltstfunc = 82 >= 70` (`g_CltSkillStFuncsCount`) → skipped by `0x004C6450`.

#### Complete `g_CltSkillStFuncs` slot index (`53` non-null + `id = 82` OOB)

| ID | Address | Symbol | Stock skills (`Skills.txt`) | Key cols / RNG |
|---:|---|---|---|---|
| 1 | `0x004C5F30` | `sub_004C5F30_CltSkillSt01Attack` | `Attack` | weapon check (`0x004C54F0`); no RNG |
| 2 | `0x004C5F70` | `sub_004C5F70_CltSkillSt02Throw` | `Throw`, `Left Hand Throw` | throw weapon (`0x004C54F0`); no RNG |
| 3 | `0x004C5FA0` | `sub_004C5FA0_CltSkillSt03Unsummon` | `Unsummon` | pet owner check; no RNG |
| 4 | `0x004C6020` | `sub_004C6020_CltSkillSt04LeftSwing` | `Left Hand Swing` | off-hand flag; no RNG |
| 5 | `0x004F2010` | `sub_004F2010_CltSkillSt05PsychicFlight` | `Psychic Hammer`, `Dragon Flight` | target + room check; no RNG |
| 6 | `0x004F20C0` | `sub_004F20C0_CltSkillSt06DragonTalon` | `Dragon Talon` | `calc1` kick count; no RNG |
| 7 | `0x004F23E0` | `sub_004F23E0_CltSkillSt07Cloak` | `Cloak of Shadows` | `aurastate` gate (`[C]`, `run:2026-12-20-clt-effects-emu`); no RNG |
| 8 | `0x004F2590` | `sub_004F2590_CltSkillSt08BladeFury` | `Blade Fury` | wind-up state (`0x004F2450`); no RNG |
| 9 | `0x004F26D0` | `sub_004F26D0_CltSkillSt09DragonTail` | `Dragon Tail` | stat `68` attack rate (`0x004C7BE0`); no RNG |
| 10 | `0x004F2870` | `sub_004F2870_CltSkillSt10Unused` | *(unused)* | target check; no RNG |
| 11 | `0x004F4140` | `sub_004F4140_CltSkillSt11RangedAmmo` | `Fire Arrow`, `Cold Arrow`, `Multiple Shot` (+16 ama) | ranged ammo (`0x004C54F0`); no RNG |
| 12 | `0x004F4150` | `sub_004F4150_CltSkillSt12Jab` | `Jab` | melee weapon check; no RNG |
| 13 | `0x004F4170` | `sub_004F4170_CltSkillSt13Strafe` | `Strafe` | `calc1`, `calc3`, `0x004C54F0`; no RNG |
| 14 | `0x004F42E0` | `sub_004F42E0_CltSkillSt14Fend` | `Fend` | `calc1`, target list; no RNG |
| 15 | `0x004E3060` | `sub_004E3060_CltSkillSt15Inferno` | `Inferno`, `Arctic Blast` | `prgoverlay`, `prgsound`; no RNG |
| 16 | `0x004E3350` | `sub_004E3350_CltSkillSt16Unused` | *(unused)* | target/room gate; no RNG |
| 17 | `0x004E39A0` | `sub_004E39A0_CltSkillSt17Hydra` | `Hydra` | target cell/room check; no RNG |
| 18 | `0x004F34D0` | `sub_004F34D0_CltSkillSt18Curse` | `Amplify Damage`, `Dim Vision`, `Weaken` (+10 curses) | `cltmissilec`; no RNG |
| 19 | `0x004F3810` | `sub_004F3810_CltSkillSt19BoneCast` | `Teeth`, `Bone Spear` | `cltmissilec`; no RNG |
| 20 | `0x004F3870` | `sub_004F3870_CltSkillSt20RaiseSkel` | `Raise Skeleton`, `Raise Skeletal Mage` | corpse target check; no RNG |
| 21 | `0x004F39A0` | `sub_004F39A0_CltSkillSt21CorpseExpl` | `Corpse Explosion`, `Poison Explosion`, `NihlathakCorpseExplosion` | corpse target check; no RNG |
| 22 | `0x004F3EB0` | `sub_004F3EB0_CltSkillSt22BoneWall` | `Bone Wall`, `Bone Prison` | target cell/room check; no RNG |
| 23 | `0x004F3F50` | `sub_004F3F50_CltSkillSt23IronGolem` | `IronGolem` | metal item target check; no RNG |
| 24 | `0x004F4000` | `sub_004F4000_CltSkillSt24Revive` | `Revive` | `cltmissilea..c` via `0x004CD540`; no direct RNG |
| 25 | `0x004C9B40` | `sub_004C9B40_CltSkillSt25Charge` | `Charge`, `SerpentCharge` | `dosound a`, charge path; no RNG |
| 26 | `0x004C7C90` | `sub_004C7C90_CltSkillSt26CorpseBarb` | `Find Potion`, `Grim Ward` | corpse target check; no RNG |
| 27 | `0x004C7CF0` | `sub_004C7CF0_CltSkillSt27DoubleSwing` | `Double Swing` | `cltcalc1` → stat `68` (`0x004C7BE0`); no RNG |
| 28 | `0x004C7EE0` | `sub_004C7EE0_CltSkillSt28FindItem` | `Find Item` | corpse target check; no RNG |
| 29 | `0x004C83C0` | `sub_004C83C0_CltSkillSt29Leap` | `Leap` | `COLL_PatternMark`, leap arc; no RNG |
| 30 | `0x004C8D90` | `sub_004C8D90_CltSkillSt30LeapAttack` | `Leap Attack` | `COLL_PatternMark`, leap target; no RNG |
| 31 | `0x004C9120` | `sub_004C9120_CltSkillSt31Whirlwind` | `Whirlwind` | `dosound`, `COLL_PatternMark`; no RNG |
| 32 | `0x004E0A40` | `sub_004E0A40_CltSkillSt32MagottUp` | `MagottUp` | `cltmissilea`, `COLL_PatternMark`; no direct RNG |
| 33 | `0x004E0BD0` | `sub_004E0BD0_CltSkillSt33MagottDown` | `MagottDown` | `COLL_PatternUnmark`; no RNG |
| 34 | `0x004E0C90` | `sub_004E0C90_CltSkillSt34AndarialSpray` | `AndrialSpray` | aim vector save; no RNG |
| 35 | `0x004E0EB0` | `sub_004E0EB0_CltSkillSt35SwarmMove` | `Swarm Move` | swarm path init; no RNG |
| 36 | `0x004E0FD0` | `sub_004E0FD0_CltSkillSt36NestSpawn` | `Nest`, `EvilHutSpawner` | `COLL_PatternMark`; no RNG |
| 37 | `0x004E12D0` | `sub_004E12D0_CltSkillSt37Submerge` | `Submerge` | submerge draw flag; no RNG |
| 38 | `0x004E1720` | `sub_004E1720_CltSkillSt38Emerge` | `Emerge`, `Self-resurrect` | emerge draw flag; no RNG |
| 39 | `0x004E1740` | `sub_004E1740_CltSkillSt39Resurrect` | `Resurrect`, `Resurrect2` | target check; no RNG |
| 40 | `0x004E18F0` | `sub_004E18F0_CltSkillSt40DiabLight` | `DiabLight` | `cltcalc1` beam frame count; no RNG |
| 41 | `0x004E1E30` | `sub_004E1E30_CltSkillSt41DiabRun` | `DiabRun` | dash path init; no RNG |
| 42 | `0x004E2320` | `sub_004E2320_CltSkillSt42Mosquito` | `Mosquito` | `calc1`, `calc2`; `RNG_RangeB` on stack seed (`caster+target guid`) |
| 43 | `0x004E24D0` | `sub_004E24D0_CltSkillSt43Unused` | *(unused)* | `cltmissilea`; no RNG |
| 44 | `0x004E27C0` | `sub_004E27C0_CltSkillSt44HellMeteor` | `HellMeteor` | falling meteor Z-setup; no direct RNG |
| 45 | `0x004F1640` | `sub_004F1640_CltSkillSt45Shapeshift` | `Wearwolf`, `Wearbear`, `Delerium Change` | `aurastate`, `cltoverlaya`, `cltoverlayb`; no RNG |
| 46 | `0x004F0160` | `sub_004F0160_CltSkillSt46BaalTaunt` | `Baal Taunt` | `prgsound`, `cltmissile`; no RNG |
| 47 | `0x004F01F0` | `sub_004F01F0_CltSkillSt47Catapult` | `Catapult Charged/Spike/Blizzard/Plague/Meteor` (5) | `cltcalc1` Z-height; no direct RNG |
| 48 | `0x004F0350` | `sub_004F0350_CltSkillSt48Teleport2` | `Teleport 2`, `Baal Teleport`, `Imp Teleport`, `Baal Clone Teleport` | `cltmissilea` departure burst; no direct RNG |
| 49 | `0x004F0650` | `sub_004F0650_CltSkillSt49Vines` | `Vine Attack`, `CorpseCycler`, `VineCycler` | `cltmissilea`, `cltmissileb`, `cltcalc1`; no direct RNG |
| 50 | `0x004F0C20` | `sub_004F0C20_CltSkillSt50MonDeathSentry` | `mon death sentry` | corpse target check; no RNG |
| 51 | `0x004F0DD0` | `sub_004F0DD0_CltSkillSt51FenrisRage` | `fenris rage` | corpse target check; no RNG |
| 52 | `0x004F0AB0` | `sub_004F0AB0_CltSkillSt52MonInfernoSentry` | `mon inferno sentry` | `calc2` duration; no RNG |
| 53 | `0x004F4450` | `sub_004F4450_CltSkillSt53ZealFury` | `Zeal`, `Fury` | `calc1`, target list; no RNG |
| *(82)* | *(OOB `>= 70`)* | *(none — skipped by `0x004C6450`)* | `Baal Corpse Explode` (`id=285`) | OOB quirk; see `g_CltSkillDoFuncs[82]` in [0005](0005-clt-skill-do-and-prg.md) |

## Data touched

- `data:g_ClientLocalUnitIdSeq@0x00711F30` (`.data` u32, init `1`): monotonic local client unit ID counter (`[C]`, `run:2026-12-20-clt-effects-emu`).
- `data:g_ClientLocalUnitHash@0x007A5270` and `data:g_ClientServerUnitHash@0x007A5E70` (`.bss`, `6 × 128 × 4 = 0xC00` B each): partitioned client unit hash tables (`[C]`, `run:2026-12-20-clt-effects-emu`).
- `data:g_CltSkillStFuncsCount@0x00727A8C` (`70`), `data:g_CltSkillStFuncs@0x00727A90` (`70 × 4` B), `data:g_CltSkillDoFuncs@0x00727BA8` (`130 × 4` B), `data:g_CltSkillDoFuncsCount@0x00727DB0` (`130`), `data:g_CltStateEventFuncs@0x00727DB4` (`2 × 4` B), `data:g_CltMissileDoFuncsCount@0x0072A34C` (`91`), `data:g_CltMissileDoFuncs@0x0072A398` (`91 × 4` B), `data:g_CltMissileHitFuncsCount@0x0072A504` (`81`), `data:g_CltMissileHitFuncs@0x0072A508` (`81 × 4` B).
- `tbl:Skills.txt` (`DataTables+0xB98`, stride `0x23C`): `cltmissile` (`+0xE8`), `cltmissilea..d` (`+0xEA..+0xF0`), `cltstfunc` (`+0xF2`), `cltdofunc` (`+0xF4`), `cltprgfunc1..3` (`+0xF6..+0xFA`), `stsound`/`stsoundclass`/`dosound`/`tgtoverlay`/`tgtsound`/`prgoverlay`/`prgsound`/`castoverlay`/`cltoverlaya`/`cltoverlayb` (`+0xFC..+0x112`), `cltcalc1..3` (`+0x114..+0x11C`), `ItemCastSound`/`ItemCastOverlay` (`+0x122..+0x124`), `ItemCltEffect` (`+0x16C`), `LineOfSight` (`+0x18F`), `delay` (`+0x190`).
- `tbl:Missiles.txt` (`DataTables+0xB64`, stride `0x1A4`): `pCltDoFunc` (`+0x08`), `pCltHitFunc` (`+0x0A`), `TravelSound`/`HitSound`/`ExplosionMissile` (`+0x12..+0x16`), `Light`/`Flicker` (`+0x130..+0x131`), `Town` (`+0x05` bit 2), `Pierce` (`+0x04` bit 2).

## Dead ends

- Initial Ghidra auto-analysis had not created functions at `18` indirect-table-only `Clt*` targets; seeding all `264` table entries via `ImportSymbols.java` on `workspace/ghidra-r78p2c` resolved all `18` cleanly so `0` functions were missed.

## Open questions

- Runtime harness confirmation of live S2C `0x4C`/`0x4D`/`0x73`/`0x99`/`0x9A` skill/missile visual dispatch and `g_ClientLocalUnitIdSeq` progression is deferred to Plan 0078 Phase 3 (live client visuals verification).
